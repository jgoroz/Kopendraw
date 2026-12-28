"""TTK1 binary evdev stream decoder, independent of the UI."""

import math
import struct
from dataclasses import dataclass

HEADER = struct.Struct("<4s6i")
EV = struct.Struct("<HHi")
SYN, KEY, ABS, HEARTBEAT = 0, 1, 3, 65535
X, Y, PRES, DIST = 0, 1, 24, 25
SLOT, MX, MY, TOOL, TRACK, MP, MD = 47, 53, 54, 55, 57, 58, 59
PEN, RUBBER, TOUCH, BUTTON1, BUTTON2 = 320, 321, 330, 331, 332
DEMO_HEADER = HEADER.pack(b"TTK1", 0, 1872, 0, 1404, 4095, 7)


@dataclass(frozen=True)
class Point:
    x: float
    y: float
    p: float
    tool: int = 1


def normal(v, lo, hi):
    return min(1.0, max(0.0, (v - lo) / (hi - lo)))


def orient(x, y, rotation=0, mirror=False):
    # Condor / N605 swaps axes and inverts the new vertical axis.
    u, v = y, 1 - x
    for _ in range(rotation % 4):
        u, v = 1 - v, u
    return (1 - u if mirror else u), v


@dataclass
class Contact:
    id: int = -1
    x: int | None = None
    y: int | None = None
    tool: int = 0
    p: int | None = None
    distance: int = 0


class Decoder:
    """Type B events report changes only. Publish the frame at SYN_REPORT."""

    def __init__(self, header, emit):
        magic, self.x0, self.x1, self.y0, self.y1, self.pressure, self.flags = HEADER.unpack(header)
        if (
            magic != b"TTK1"
            or not 1 <= self.x1 - self.x0 <= 1000000
            or not 1 <= self.y1 - self.y0 <= 1000000
            or not 0 <= self.pressure <= 1000000
            or not 0 <= self.flags <= 7
        ):
            raise ValueError("Invalid digitizer header")
        self.mt = bool(self.flags & 1)
        self.emit = emit
        self.learned_slot = None
        self.learning = False
        self.rotation = 0
        self.mirror = False
        self.ignore_pressure = False
        self.buffer = bytearray()
        self.last = None
        self.active = None
        self.frames = 0
        self.reset()

    def reset(self):
        self.release()
        self.slot = 0
        self.contacts = [Contact() for _ in range(32)]
        self.keys = set()
        self.dropping = False
        self.seen = set()

    def release(self):
        if self.last is not None:
            self.emit(None)
        self.last = None
        self.active = None

    def learn(self):
        self.release()
        self.learned_slot = None
        self.learning = True

    def feed(self, data):
        self.buffer.extend(data)
        end = len(self.buffer) // EV.size * EV.size
        for pos in range(0, end, EV.size):
            self.event(*EV.unpack_from(self.buffer, pos))
        del self.buffer[:end]

    def event(self, t, c, v):
        if t == HEARTBEAT:
            return
        if t == SYN:
            if c == 3:
                self.reset()
                self.dropping = True
            elif c == 0:
                if not self.dropping:
                    self.report()
                self.dropping = False
            return
        if self.dropping:
            return
        if t == KEY:
            if c not in (PEN, RUBBER, TOUCH, BUTTON1, BUTTON2):
                return
            if v:
                self.keys.add(c)
            else:
                self.keys.discard(c)
            if not self.mt:
                if c == TOUCH:
                    self.contacts[0].id = 0 if v else -1
                if c in (PEN, RUBBER) and v:
                    self.contacts[0].tool = 1 if c == PEN else 2
            return
        if t != ABS:
            return
        if self.mt and c == SLOT:
            self.slot = v if 0 <= v < len(self.contacts) else -1
            return
        if self.slot < 0:
            return
        z = self.contacts[self.slot]
        if self.mt and c == TRACK:
            # An unchanged position is not repeated when the contact ID changes.
            if v != z.id and self.active is not None and self.active[0] == self.slot:
                self.release()
            z.id = v
        elif c == (MX if self.mt else X):
            z.x = v
        elif c == (MY if self.mt else Y):
            z.y = v
        elif self.mt and c == TOOL:
            z.tool = v
        elif c == (MP if self.mt else PRES):
            z.p = v
        elif c == (MD if self.mt else DIST):
            z.distance = v

    def report(self):
        self.frames += 1
        candidates = []
        for i, z in enumerate(self.contacts):
            if z.id < 0 or z.x is None or z.y is None:
                continue
            self.seen.add((i, z.tool))
            if z.distance > 0:
                continue
            if z.p is not None and z.p <= 0 and not self.ignore_pressure:
                continue
            candidates.append((i, z))
        if self.learning:
            if len(candidates) == 1:
                i, z = candidates[0]
                self.learned_slot = i
                self.learning = False
            else:
                return
        selected = None
        for i, z in candidates:
            # Elan uses the tool type to distinguish the pen. Fall back to
            # slot 4 only when the device lacks ABS_MT_TOOL_TYPE.
            if self.learned_slot is not None:
                matches = i == self.learned_slot
            else:
                matches = (
                    z.tool in (1, 2, 3)
                    or (not self.mt and (PEN in self.keys or RUBBER in self.keys))
                    or (self.mt and i == 4 and not self.flags & 4)
                )
            if matches:
                selected = (i, z)
                break
        if selected is None:
            self.release()
            return
        i, z = selected
        ident = (i, z.id)
        if self.active != ident:
            self.release()
        self.active = ident
        u, v = orient(
            normal(z.x, self.x0, self.x1), normal(z.y, self.y0, self.y1), self.rotation, self.mirror
        )
        pres = normal(z.p, 0, self.pressure) if z.p and self.pressure else 0.5
        tool = (
            2
            if BUTTON1 in self.keys or RUBBER in self.keys
            else (3 if BUTTON2 in self.keys else z.tool or 1)
        )
        point = Point(u, v, pres, tool)
        if point != self.last:
            self.emit(point)
            self.last = point


class Pointer:
    """The rectangle uses monitor-local logical coordinates."""

    def __init__(self, area_arg, move, button):
        x, y, w, h = area_arg
        if not (x >= 0 and y >= 0 and w >= 20 and h >= 20):
            raise ValueError("Drawing area too small")
        self.area_arg = area_arg
        self.move = move
        self.button = button
        self.down = False

    def __call__(self, p):
        if p is None or p.tool == 2:
            self.release()
            return
        x, y, w, h = self.area_arg
        if not (0 <= p.x <= 1 and 0 <= p.y <= 1):
            self.release()
            return
        self.move(x + p.x * (w - 1), y + p.y * (h - 1))
        if not self.down:
            self.button(True)
            self.down = True

    def release(self):
        if self.down:
            self.down = False
            self.button(False)


def sample_events():
    """Generate a sample using the same binary format as the Kobo."""
    for ident, f in enumerate(
        (
            lambda t: (0.1 + 0.8 * t, 0.46 - 0.13 * math.sin(4 * math.pi * t)),
            lambda t: (0.1 + 0.8 * t, 0.73 - 0.095 * t),
        ),
        1,
    ):
        for i in range(111):
            t = i / 110
            x, y = f(t)
            events = [(ABS, SLOT, 4)]
            if not i:
                events.extend([(ABS, TRACK, ident), (ABS, TOOL, 1)])
            events.extend(
                [
                    (ABS, MX, round(1872 * (1 - y))),
                    (ABS, MY, round(1404 * x)),
                    (ABS, MP, int(1050 + 2600 * math.sin(math.pi * t))),
                    (SYN, 0, 0),
                ]
            )
            yield b"".join(EV.pack(*a) for a in events)
        yield EV.pack(ABS, TRACK, -1) + EV.pack(SYN, 0, 0)


class Sequencer:
    """Separate motion, press and release across GNOME compositor frames. Continuous motion runs without blocking the UI thread."""

    def __init__(self, pointer, schedule, remove_existing, demo=False):
        from collections import deque

        self.pointer = pointer
        self.add_timer, self.remove_existing = schedule, remove_existing
        self.demo = demo
        self.pending = deque()
        self.timer = None
        self.active = True
        self.first = True
        self.prepared = False

    def __call__(self, p):
        if not self.active:
            return
        if p and p.tool == 2:
            p = None
        if p is not None and not (0 <= p.x <= 1 and 0 <= p.y <= 1):
            p = None
        if len(self.pending) > 500:
            self.release()
            return
        self.pending.append(p)
        if self.timer is None:
            self.step()

    def schedule(self, ms):
        self.timer = self.add_timer(ms, self.step)
        return False

    def step(self):
        self.timer = None
        if not self.active:
            return False
        while self.pending:
            p = self.pending[0]
            if p is None:
                self.pending.popleft()
                self.prepared = False
                if self.pointer.down:
                    self.pointer.release()
                    return self.schedule(250 if self.demo else 16)
                continue
            if not self.pointer.down:
                if not self.prepared:
                    x, y, w, h = self.pointer.area_arg
                    self.pointer.move(x + p.x * (w - 1), y + p.y * (h - 1))
                    self.prepared = True
                    return self.schedule(180 if self.demo else (45 if self.first else 16))
                self.prepared = False
                self.first = False
                self.pending.popleft()
                self.pointer.button(True)
                self.pointer.down = True
                return self.schedule(32 if self.demo else 10)
            self.pointer(self.pending.popleft())
            # Keep only the samples received during the transition.
            if self.pending:
                return self.schedule(3 if len(self.pending) > 3 else 6)
        return False

    def release(self):
        self.active = False
        if self.timer is not None:
            self.remove_existing(self.timer)
            self.timer = None
        self.pending.clear()
        self.pointer.release()
