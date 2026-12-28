"""Preview and select a drawing area using one local frame from the GNOME portal."""

import signal
import time
from collections import deque
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Xdp", "1.0")
gi.require_foreign("cairo")
import cairo
from gi.repository import Gtk, Gdk, GLib, Xdp
from .strokes import Decoder, Pointer, Sequencer, sample_events, DEMO_HEADER

# GLib shipped these bindings under a single namespace on older desktops.
try:
    from gi.repository import GLibUnix
except ImportError:
    from types import SimpleNamespace

    GLibUnix = SimpleNamespace(fd_add_full=GLib.unix_fd_add_full, signal_add=GLib.unix_signal_add)

CSS = b"""
#tkmain {background: #f3f5f7; color:#13273b;}
#tkmain label {color:#13273b;}
#tkmain label.sub {color:#4d6376; font-size: 13px;}
#tkmain label.title {font-size:23px; font-weight:800; letter-spacing:-.4px;}
#tkmain label.eyebrow {color:#007361; font-size:11px; font-weight:800; letter-spacing:1px;}
#tkmain label.info {color:#255e58; font-weight:600; font-size:13px;}
#tkmain button {border-radius:8px; padding:7px 10px; background:#fff; border:1px solid #d5dee6;
               color:#14283d; text-shadow:none; box-shadow:none; font-size:13px;}
#tkmain button:hover {background:#e8eef3;}
#tkmain button.primary {background:#006b5d; color:#fff; border:1px solid #006b5d; font-weight:700; padding:11px;}
#tkmain button.primary:hover {background:#00574c;}
#tkmain button:disabled {background:#dadee4; color:#586b7c; border-color:#dadee4;}
#tkmain checkbutton {color:#152e43; font-size:13px;}
"""


def label(text, css_class="sub", width=35):
    w = Gtk.Label(label=text, xalign=0)
    w.set_line_wrap(True)
    w.set_max_width_chars(width)
    w.get_style_context().add_class(css_class)
    return w


def button(text, cb, primary=False):
    w = Gtk.Button(label=text)
    w.connect("clicked", lambda *_: cb())
    if primary:
        w.get_style_context().add_class("primary")
    return w


def map_monitor(streams, monitors):
    if not streams or len(streams) != 1:
        raise ValueError("Share just one monitor.")
    node, data = streams[0]
    if data.get("source_type", 1) != 1:
        raise ValueError("Select an entire monitor instead of a window.")
    size = data.get("logical_size") or data.get("size")
    pos = data.get("position")
    candidates = [
        j
        for j, (x, y, w, h) in enumerate(monitors)
        if (not size or tuple(size) == (w, h)) and (not pos or tuple(pos) == (x, y))
    ]
    if len(candidates) != 1:
        if len(monitors) == 1 and (not size or tuple(size) == tuple(monitors[0][2:])):
            candidates = [0]
        else:
            raise ValueError("Could not identify the display. Try connecting a single monitor.")
    j = candidates[0]
    return node, j, monitors[j][2], monitors[j][3]


def bounds(a, b, w, h):
    x = sorted((max(0, min(w, a[0])), max(0, min(w, b[0]))))
    y = sorted((max(0, min(h, a[1])), max(0, min(h, b[1]))))
    return (x[0], y[0], x[1] - x[0], y[1] - y[0])


def draw_canvas(c, w, h, lines, rotation):
    c.set_source_rgb(0.953, 0.961, 0.969)
    c.paint()
    ratio = 4 / 3 if rotation % 2 else 3 / 4
    pw, ph = min(w - 6, (h - 6) * ratio), min(h - 6, (w - 6) / ratio)
    if pw < 1 or ph < 1:
        return
    c.save()
    c.translate((w - pw) * 0.5, (h - ph) * 0.5)
    c.rectangle(0, 0, pw, ph)
    c.set_source_rgb(1, 1, 1)
    c.fill_preserve()
    c.set_line_width(1)
    c.set_source_rgb(0.82, 0.86, 0.89)
    c.stroke()
    c.rectangle(0, 0, pw, ph)
    c.clip()
    c.set_source_rgb(0.8, 0.85, 0.86)
    for x in range(14, int(pw), 18):
        for y in range(14, int(ph), 18):
            c.rectangle(x, y, 1.3, 1.3)
    c.fill()
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    for a, b in lines:
        if b.tool == 2:
            c.set_source_rgb(0.77, 0.33, 0.2)
        else:
            c.set_source_rgb(0.01, 0.26, 0.38)
        c.set_line_width(1 + 2 * b.p)
        c.move_to(a.x * pw, a.y * ph)
        c.line_to(b.x * pw, b.y * ph)
        c.stroke()
    c.restore()


def draw_overlay(c, background, w, h, a=None, b=None):
    c.save()
    c.scale(w / background.get_width(), h / background.get_height())
    c.set_source_surface(background, 0, 0)
    c.paint()
    c.restore()
    c.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
    c.rectangle(0, 0, w, h)
    if a and b:
        c.rectangle(*bounds(a, b, w, h))
    c.set_source_rgba(0.025, 0.075, 0.14, 0.26)
    c.fill()
    if a and b:
        c.rectangle(*bounds(a, b, w, h))
        c.set_line_width(3)
        c.set_source_rgb(0.01, 0.65, 0.56)
        c.stroke()
    else:
        msg = "Drag across the page     ·     Esc to cancel"
        c.set_font_size(16)
        tw = c.text_extents(msg).width
        x = (w - tw) / 2
        c.set_source_rgba(0.01, 0.13, 0.19, 0.95)
        c.rectangle(x - 20, 28, tw + 40, 48)
        c.fill()
        c.set_source_rgb(1, 1, 1)
        c.move_to(x, 58)
        c.show_text(msg)


class Selector(Gtk.Window):
    """Keep a still frame for selection even when Mutter dims the display."""

    def __init__(self, j, w, h, finish, background):
        super().__init__(title="Kopendraw · Select the page")
        self.finish = finish
        self.background = background
        self.a = self.b = None
        self.wh = w, h
        self.set_decorated(False)
        self.set_app_paintable(True)
        self.set_keep_above(True)
        screen = self.get_screen()
        self.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
            | Gdk.EventMask.KEY_PRESS_MASK
        )
        self.connect("draw", self.draw)
        self.connect("button-press-event", self.press)
        self.connect("motion-notify-event", self.move)
        self.connect("button-release-event", self.release)
        self.connect("key-press-event", self.key_press)
        self.connect("delete-event", self.cancel)
        self.fullscreen_on_monitor(screen, j)
        self.show_all()
        self.present()
        cursor = Gdk.Cursor.new_from_name(screen.get_display(), "crosshair")
        self.get_window().set_cursor(cursor)

    def draw(self, _w, c):
        if self.background:
            draw_overlay(
                c,
                self.background,
                self.get_allocated_width(),
                self.get_allocated_height(),
                self.a,
                self.b,
            )
        return True

    def discard(self):
        self.background = None
        self.destroy()

    def press(self, _w, e):
        if e.button == 1:
            self.a = self.b = (e.x, e.y)
        else:
            self.finish(None)
        return True

    def move(self, _w, e):
        if self.a:
            self.b = (e.x, e.y)
            self.queue_draw()
        return True

    def release(self, _w, e):
        if self.a and e.button == 1:
            w, h = self.wh
            if (self.get_allocated_width(), self.get_allocated_height()) != self.wh:
                self.finish(None, "The screen size changed. Select the area again.")
                return True
            box = bounds(self.a, (e.x, e.y), w, h)
            if min(box[2:]) >= 60:
                self.finish(box)
            else:
                self.a = self.b = None
                self.queue_draw()
        return True

    def cancel(self, *_):
        self.finish(None)
        return True

    def key_press(self, _w, e):
        if e.keyval == Gdk.KEY_Escape:
            return self.cancel()
        return False


class PointerWindow:
    def __init__(self, sock=None, header=DEMO_HEADER, fixed_area=None):
        self.fixed_area = fixed_area
        self.capture_frame = None
        self.demo = sock is None
        self.socket = sock
        self.lines = deque(maxlen=4000)
        self.prev = None
        self.portal = self.session = self.selector = self.mouse = None
        self.sharing = self.finished = False
        self.sequence = None
        self.last_packet = time.monotonic()
        self.decoder = Decoder(header, self.stroke)
        self.revision = 0
        self.wait_for_lift = False
        self.points = 0
        self.window()
        if self.demo:
            self.sample()
        else:
            self.events = GLibUnix.fd_add_full(
                GLib.PRIORITY_DEFAULT,
                sock.fileno(),
                GLib.IO_IN | GLib.IO_ERR | GLib.IO_HUP | GLib.IO_NVAL,
                self.read,
            )
        GLib.timeout_add(250, self.check_health)
        GLibUnix.signal_add(GLib.PRIORITY_HIGH, signal.SIGINT, self.close)
        GLibUnix.signal_add(GLib.PRIORITY_HIGH, signal.SIGTERM, self.close)

    def window(self):
        self.win = Gtk.Window(title="Kopendraw · ONLYOFFICE pointer")
        self.win.set_name("tkmain")
        self.win.set_icon_name("input-tablet")
        self.win.set_border_width(21)
        self.win.set_default_size(710, 490)
        self.win.set_position(Gtk.WindowPosition.CENTER)
        self.win.connect("delete-event", self.close)
        self.win.connect("focus-in-event", self.refocus)
        self.win.get_screen().connect("monitors-changed", self.display_changed)
        css = Gtk.CssProvider()
        css.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(
            self.win.get_screen(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=22)
        self.win.add(row)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
        self.area = Gtk.DrawingArea()
        self.area.set_size_request(265, 340)
        self.area.connect("draw", self.draw)
        left.pack_start(self.area, True, True, 0)
        self.metrics = label(" ", width=43)
        left.pack_start(self.metrics, False, False, 0)
        row.pack_start(left, True, True, 0)
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        panel.set_size_request(304, -1)
        row.pack_start(panel, False, False, 0)

        def add(widget, expand=False):
            panel.pack_start(widget, expand, expand, 0)

        add(
            label(
                "KOPENDRAW    /    " + ("LOCAL TEST" if self.demo else "USB CONNECTED"), "eyebrow"
            )
        )
        add(label("Drawing area", "title"))
        self.note = label(
            "The sample appears in the preview only."
            if self.demo
            else "Open an empty basic notebook and try the pen.",
            "info",
            39,
        )
        add(self.note)
        self.settings = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        add(self.settings)
        tools = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        tools.pack_start(button("Rotate 90°", self.rotate), True, True, 0)
        tools.pack_start(button("Mirror", self.mirror), True, True, 0)
        tools.pack_start(button("Clear preview", self.clear), True, True, 0)
        self.settings.pack_start(tools, False, False, 0)
        if self.demo:
            self.settings.pack_start(button("Replay sample", self.sample), False, False, 0)
        else:
            self.settings.pack_start(
                button("Tap once to detect the pen", self.learn), False, False, 0
            )
            p = Gtk.CheckButton(label="Accept contact without pressure")
            p.connect("toggled", self.pressure)
            self.settings.pack_start(p, False, False, 0)
        add(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        add(label("1   Open a document in ONLYOFFICE and choose Draw → Pen.", width=39))
        add(
            label(
                "2   Choose a monitor in GNOME. Mark the page on a local snapshot. The snapshot is discarded after selection."
                if not self.fixed_area
                else "2   Choose a monitor in GNOME. Your fixed area will be used without taking a snapshot.",
                width=39,
            )
        )
        add(
            label(
                "Keep the mouse still while the demo draws a wave and a line."
                if self.demo
                else "The pen moves the pointer. Keep the page visible. Press Alt+Tab to return here and pause.",
                width=39,
            ),
            True,
        )
        self.start_button = button(
            "Test drawing in ONLYOFFICE" if self.demo else "Select an area in ONLYOFFICE",
            self.select_area,
            True,
        )
        add(self.start_button)
        self.leave_panel = button(
            "Close demo" if self.demo else "Finish and disconnect", self.close
        )
        add(self.leave_panel)
        self.win.show_all()

    def draw(self, w, c):
        draw_canvas(
            c, w.get_allocated_width(), w.get_allocated_height(), self.lines, self.decoder.rotation
        )
        return True

    def clear(self):
        self.lines.clear()
        self.prev = None
        self.area.queue_draw()

    def rotate(self):
        self.decoder.rotation = (self.decoder.rotation + 1) % 4
        self.clear()
        if self.demo:
            self.sample()

    def mirror(self):
        self.decoder.mirror = not self.decoder.mirror
        self.clear()
        if self.demo:
            self.sample()

    def pressure(self, w):
        self.decoder.ignore_pressure = w.get_active()
        self.clear()

    def learn(self):
        self.decoder.learn()
        self.note.set_text(
            "Lift your hand and tap once with the pen tip. Check that your palm leaves no marks."
        )

    def sample(self):
        self.decoder.reset()
        self.points = 0
        self.clear()
        self.sequence = iter(sample_events())
        if not getattr(self, "timer", 0):
            self.timer = GLib.timeout_add(16 if self.mouse else 12, self.advance)

    def advance(self):
        if self.finished:
            return False
        if self.mouse and self.mouse.timer is not None:
            return True
        event = next(self.sequence, None)
        if event is None:
            self.timer = 0
            if self.mouse:
                GLib.timeout_add(350, self.end_demo, self.revision)
            return False
        self.decoder.feed(event)
        return True

    def end_demo(self, rev):
        if rev == self.revision:
            self.pause("Sample sent. Check the wave and line on the page.")
        return False

    def read(self, _fd, cond, *_):
        try:
            if cond & (GLib.IO_HUP | GLib.IO_NVAL | GLib.IO_ERR):
                raise ConnectionError
            b = self.socket.recv(16384)
            if not b:
                raise ConnectionError
            self.last_packet = time.monotonic()
            was_learning = self.decoder.learning
            self.decoder.feed(b)
            if was_learning and not self.decoder.learning:
                self.note.set_text("Contact detected. Check the strokes and palm rejection.")
            return True
        except BlockingIOError:
            return True
        except (OSError, ValueError, GLib.Error) as e:
            self.lost("USB connection closed. " + str(e))
            return False

    def lost(self, msg):
        if self.finished:
            return
        self.finished = True
        self.pause(msg)
        self.start_button.set_sensitive(False)
        self.settings.set_sensitive(False)
        self.leave_panel.set_label("Close")

    def check_health(self):
        if self.finished:
            return False
        if not self.demo and time.monotonic() - self.last_packet > 3:
            self.lost("The Kobo stopped responding. Start USB again.")
            return False
        l = self.decoder
        if self.points:
            txt = f"{self.points} points  ·  rotation {90 * l.rotation}°" + (
                "  ·  mirrored" if l.mirror else ""
            )
        else:
            txt = (
                f"{l.frames} reports  ·  "
                + ("MT" if l.mt else "ABS")
                + f"  ·  {l.x1 - l.x0} × {l.y1 - l.y0}"
            )
        self.metrics.set_text(txt)
        self.start_button.set_sensitive(bool(self.points) and not l.learning and not self.sharing)
        return True

    def stroke(self, p):
        if p:
            self.points += 1
            self.lines.append((self.prev or p, p))
            if not self.mouse:
                self.area.queue_draw()
        self.prev = p
        if self.mouse:
            if self.wait_for_lift:
                if p is None:
                    self.wait_for_lift = False
            else:
                self.mouse(p)

    def select_area(self):
        if self.sharing or self.finished:
            return
        self.sharing = True
        self.revision += 1
        self.start_button.set_sensitive(False)
        self.settings.set_sensitive(False)
        self.note.set_text("Select the ONLYOFFICE monitor and keep the mouse still while drawing.")
        if self.demo and getattr(self, "timer", 0):
            GLib.source_remove(self.timer)
            self.timer = 0
            self.decoder.reset()
        try:
            self.portal = Xdp.Portal.new()
            self.portal.create_remote_desktop_session(
                Xdp.DeviceType.POINTER,
                Xdp.OutputType.MONITOR,
                Xdp.RemoteDesktopFlags.NONE,
                Xdp.CursorMode.HIDDEN,
                None,
                self.created,
                self.revision,
            )
        except Exception as e:
            self.pause("The desktop portal is unavailable. " + str(e))

    def created(self, portal, result, rev):
        try:
            session = portal.create_remote_desktop_session_finish(result)
            if rev != self.revision:
                session.close()
                return
            self.session = session
            session.connect("closed", self.session_closed)
            session.start(None, None, self.ready, rev)
        except Exception as e:
            if rev == self.revision:
                self.pause("Could not start the session. " + str(e))

    def session_closed(self, session, *_):
        if self.session is session:
            self.session = None
            self.pause("Pointer session closed.")

    def ready(self, session, result, rev):
        if rev != self.revision:
            return
        try:
            if (
                not session.start_finish(result)
                or not session.get_devices() & Xdp.DeviceType.POINTER
            ):
                raise ValueError("Pointer control was denied.")
            disp = self.win.get_display()
            mon = []
            for j in range(disp.get_n_monitors()):
                r = disp.get_monitor(j).get_geometry()
                mon.append((r.x, r.y, r.width, r.height))
            streams = session.get_streams().unpack()
            self.node, i, w, h = map_monitor(streams, mon)
            self.win.iconify()
            serial = streams[0][1].get("pipewire-serial")
            GLib.timeout_add(750, self.load_background, rev, i, w, h, serial)
        except Exception as e:
            self.pause(str(e))

    def load_background(self, rev, i, w, h, serial):
        if rev != self.revision:
            return False
        if self.fixed_area:
            x, y, an, al = self.fixed_area
            self.area_arg((w * x / 100, h * y / 100, w * an / 100, h * al / 100))
            return False
        try:
            from .capture import ScreenFrame

            on_ready = lambda image, error: self.show_selector(rev, i, w, h, image, error)
            self.capture_frame = ScreenFrame(self.session, self.node, serial, on_ready)
        except Exception as e:
            self.pause(str(e) + " · Try --area.")
        return False

    def show_selector(self, rev, i, w, h, image, error):
        self.capture_frame = None
        if rev != self.revision:
            return
        if error or image is None:
            self.pause((error or "No preview available") + " · Try --area.")
            return
        try:
            self.selector = Selector(i, w, h, self.area_arg, image)
        except Exception as e:
            self.pause(str(e))

    def area_arg(self, box, message="Selection canceled."):
        if self.selector:
            self.selector.discard()
            self.selector = None
        if not box:
            self.pause(message)
            return
        self.note.set_text("Pointer active. Return here to pause.")
        GLib.timeout_add(1000 if self.demo else 750, self.arm, self.revision, box)

    def arm(self, rev, box):
        if rev != self.revision or not self.session or self.finished:
            return False
        if self.win.is_active():
            self.pause("Leave ONLYOFFICE open behind Kopendraw and select the area again.")
            return False
        self.mouse = Sequencer(
            Pointer(box, self.move, self.button), GLib.timeout_add, GLib.source_remove, self.demo
        )
        self.wait_for_lift = self.decoder.last is not None
        if self.demo:
            self.sample()
        return False

    def move(self, x, y):
        if self.session:
            self.session.pointer_position(self.node, x, y)

    def button(self, down):
        if self.session:
            self.session.pointer_button(
                272, Xdp.ButtonState.PRESSED if down else Xdp.ButtonState.RELEASED
            )

    def display_changed(self, *_):
        if self.sharing:
            self.pause("Display changed. Select the area again.")

    def refocus(self, *_):
        if self.mouse:
            self.pause("Pointer paused. You can select a different area.")
        return False

    def pause(self, text, show=True):
        self.revision += 1
        if self.mouse:
            self.mouse.release()
            self.mouse = None
        if self.selector:
            self.selector.discard()
            self.selector = None
        if getattr(self, "capture_frame", None):
            self.capture_frame.close()
            self.capture_frame = None
        if self.session:
            s, self.session = self.session, None
            s.close()
        self.sharing = False
        self.settings.set_sensitive(not self.finished)
        self.start_button.set_sensitive(not self.finished)
        if show:
            self.note.set_text(text)
            self.win.deiconify()
            self.win.present()
            self.area.queue_draw()

    def close(self, *_):
        self.finished = True
        self.pause("", False)
        Gtk.main_quit()
        return False


def check_display():
    if not Gtk.init_check()[0]:
        raise RuntimeError(
            "Run this option from a terminal in your GNOME desktop session as your regular user."
        )


def show(*args, **kwargs):
    check_display()
    GLib.set_application_name("Kopendraw")
    app = PointerWindow(*args, **kwargs)
    try:
        Gtk.main()
    finally:
        app.pause("", False)
