"""Stream USB pen events to the local ONLYOFFICE plugin."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import contextlib
import os
import json
import queue
import secrets
import select
import threading
import time
from .strokes import Decoder, sample_events, DEMO_HEADER
from . import usb, office, output
import subprocess

HOST, PORT = "127.0.0.1", 38471


class Channel:
    def __init__(self, key=None):
        self.pin = key or f"{secrets.randbelow(100_000_000):08d}"
        self.lock = threading.Lock()
        self.connected = threading.Event()
        self.pending = None
        self.status = "Waiting for the reader…"
        self.failures = 0
        self.blocked_until = 0
        self.drawing = False
        self.from_start = False

    def join_panel(self, code):
        with self.lock:
            if self.failures >= 20:
                if time.monotonic() < self.blocked_until:
                    return 429, None
                self.failures = 0
            if (
                len(code) != len(self.pin)
                or not code.isascii()
                or not secrets.compare_digest(code, self.pin)
            ):
                self.failures += 1
                if self.failures >= 20:
                    self.blocked_until = time.monotonic() + 60
                return 403, None
            self.failures = 0
            if self.pending is not None:
                return 409, None
            self.pending = queue.Queue(1200)
            self.from_start = not self.drawing
            self.pending.put_nowait({"estado": self.status})
            self.connected.set()
            return 200, self.pending

    def leave_panel(self, pending):
        with self.lock:
            if self.pending is pending:
                self.pending = None
                self.connected.clear()

    def send(self, value):
        with self.lock:
            if "estado" in value:
                self.status = value["estado"]
            if "p" in value or "goma" in value:
                self.drawing = True
                if not self.from_start:
                    return
            if "up" in value:
                self.drawing = False
                self.from_start = True
            if self.pending is None:
                return
            try:
                self.pending.put_nowait(value)
            except queue.Full:
                # Stop the current stroke if the editor falls behind. Avoid replaying
                # old coordinates over a new document.
                while True:
                    try:
                        self.pending.get_nowait()
                    except queue.Empty:
                        break
                self.pending.put_nowait({"fin": "Receiver overloaded. Pause and reconnect."})
                self.pending = None
                self.connected.clear()

    def point(self, p):
        if p is None:
            self.send({"up": 1})
        elif p.tool == 2:
            self.send({"goma": [round(p.x, 6), round(p.y, 6)]})
        else:
            self.send(
                {
                    "p": [round(p.x, 6), round(p.y, 6)],
                    "presion": round(p.p, 4),
                    "marcar": p.tool == 3,
                }
            )


def frame_bytes(value):
    return (
        b"data: "
        + json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode("ascii")
        + b"\n\n"
    )


class EventHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True

    def log_message(self, *_):
        pass  # The URL contains a private credential.

    def allowed(self):
        origin = self.headers.get("Origin", "")
        return self.headers.get("Host") == f"{HOST}:{PORT}" and (
            origin in ("", "null", "file://")
            or origin.startswith(("ascdesktop://", "onlyoffice://"))
        )

    def send_headers(self, code, mime="text/event-stream; charset=utf-8"):
        self.send_response(code)
        self.send_header("Cache-Control", "no-store, no-transform")
        self.send_header("Content-Type", mime)
        self.send_header("Connection", "close")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Access-Control-Allow-Origin", self.headers.get("Origin") or "null")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS, POST")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header(
            "Access-Control-Allow-Headers",
            "Cache-Control, Last-Event-ID, Content-Type, X-TintaKobo",
        )
        self.end_headers()
        self.close_connection = True

    def do_OPTIONS(self):
        if not self.allowed():
            self.send_error(403)
            return
        self.send_headers(204)

    def respond(self, code, data):
        self.send_headers(code, "application/json; charset=utf-8")
        self.wfile.write(json.dumps(data).encode("utf-8"))

    def do_POST(self):
        if not self.allowed() or self.path not in ("/svg", "/png", "/texto", "/formula"):
            self.send_error(403)
            return
        key = self.headers.get("X-TintaKobo", "")
        channel = self.server.channel
        if (
            len(channel.pin) != 64
            or not key.isascii()
            or not secrets.compare_digest(key, channel.pin)
        ):
            self.respond(403, {"error": "Run python3 tinta.py update and restart ONLYOFFICE."})
            return
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 < n <= output.MAX_BYTES or self.headers.get("Transfer-Encoding"):
                raise ValueError("Invalid drawing size.")
            data = json.loads(self.rfile.read(n))
            kind = self.path[1:]
            if kind in ("svg", "png"):
                res = {"ruta": output.export_file(kind, data)}
            else:
                res = {"texto": output.recognize(kind, data)}
        except (RuntimeError, ValueError, OSError, RecursionError) as e:
            self.respond(400, {"error": str(e)[:250]})
            return
        self.respond(200, res)

    def do_GET(self):
        if not self.allowed() or not self.path.startswith("/lapiz/"):
            self.send_error(403)
            return
        channel = self.server.channel
        code, pending = channel.join_panel(self.path[len("/lapiz/") :])
        if code != 200:
            self.send_headers(code)
            return
        try:
            self.connection.settimeout(3)
            self.send_headers(200)
            print("Panel connected. Click Pause before switching documents.", flush=True)
            while True:
                try:
                    event = pending.get(timeout=0.4)
                except queue.Empty:
                    if select.select([self.connection], [], [], 0)[0]:
                        break
                    self.wfile.write(b": heartbeat\n\n")
                    continue
                self.wfile.write(frame_bytes(event))
                if "fin" in event:
                    break
        except (OSError, ValueError):
            pass
        finally:
            channel.leave_panel(pending)


class Local(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def get_request(self):
        sock, peer = super().get_request()
        sock.settimeout(5)
        return sock, peer


@contextlib.contextmanager
def serve(channel):
    try:
        h = Local((HOST, PORT), EventHandler)
    except OSError as e:
        raise RuntimeError(
            f"Could not start the local receiver at {HOST}:{PORT}. Close any other Kopendraw session. {e}"
        ) from e
    h.channel = channel
    thread = threading.Thread(target=h.serve_forever, args=(0.5,), daemon=True)
    thread.start()
    try:
        if len(channel.pin) > 8:
            print(
                "Receiver ready. Click Connect in Plugins → Kopendraw. No code required.",
                flush=True,
            )
        else:
            print(
                f"In Plugins → Kopendraw, enter code {channel.pin} and click Connect.", flush=True
            )
        print("Press Ctrl+C in this terminal to stop. Screen sharing is unnecessary.", flush=True)
        yield
    finally:
        channel.send({"fin": "Receiver stopped."})
        h.shutdown()
        h.server_close()
        thread.join(timeout=1)


def demo():
    channel = Channel(office.credential())
    channel.status = "Test pen · waiting…"
    with serve(channel):
        print(
            "Demo without a reader. Place the cursor in an empty paragraph before connecting.",
            flush=True,
        )
        while not channel.connected.wait(0.4):
            pass
        time.sleep(0.5)
        channel.send({"estado": "Receiving two test strokes…"})
        decoder = Decoder(DEMO_HEADER, channel.point)
        for e in sample_events():
            if not channel.connected.is_set():
                break
            decoder.feed(e)
            time.sleep(0.017)
        decoder.release()
        time.sleep(0.6)
        channel.send({"fin": "Receiver demo complete."})
        time.sleep(0.3)


def run_receiver(slot=None, ignore_pressure=False):
    credential = office.credential()
    if not credential and os.environ.get("KOPENDRAW_USER_SERVICE") == "1":
        raise RuntimeError("Missing private panel credential. Run python3 tinta.py update.")
    channel = Channel(credential)

    def status(msg):
        print(msg, flush=True)
        channel.send({"estado": msg})

    usb.read_key()
    with serve(channel):
        while True:
            try:
                usb_session(channel, status, slot, ignore_pressure)
                status("USB disconnected. Choose Start USB again in NickelMenu.")
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
                status("USB · " + str(exc) + " · Retrying in 5 seconds.")
                time.sleep(5)
            time.sleep(1)


def usb_session(channel, status, slot, ignore_pressure):
    with usb.connect(status, timeout=None) as (sock, header):
        l = Decoder(header, channel.point)
        l.ignore_pressure = ignore_pressure
        l.learned_slot = slot
        status("USB ready. Write in a basic notebook.")
        print(
            "Digitizer", l.x1 - l.x0, "×", l.y1 - l.y0, "·", ("MT" if l.mt else "ABS"), flush=True
        )
        previous = set()
        try:
            while True:
                if not select.select([sock], [], [], 3)[0]:
                    raise ConnectionError("The USB connection stopped responding.")
                try:
                    data = sock.recv(16384)
                except BlockingIOError:
                    continue
                if not data:
                    break
                l.feed(data)
                if l.seen != previous:
                    new_contacts = l.seen - previous
                    for slot, tool in sorted(new_contacts):
                        print("Contact detected · slot", slot, "· tool", tool, flush=True)
                    previous = l.seen.copy()
        finally:
            l.release()
