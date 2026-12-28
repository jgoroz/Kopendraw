import unittest
from pc.pointer_ui import cairo, draw_overlay
from pc.strokes import Decoder, Pointer, Sequencer, DEMO_HEADER, sample_events, Point
from pc.capture import GLib, ScreenFrame
from tinta import area_arg
from argparse import ArgumentTypeError


class Selector(unittest.TestCase):
    def test_fixed_area(self):
        self.assertEqual(area_arg("8,30,30,55"), (8, 30, 30, 55))
        for s in ("0,0,110,40", "1,2", "-1,2,60,30", "2,30,0,99", "0,0,nan,80"):
            with self.assertRaises(ArgumentTypeError):
                area_arg(s)

    def test_transient_snapshot(self):
        results = []
        loop = GLib.MainLoop()

        def end(img, err):
            results.extend([img, err])
            loop.quit()

        f = ScreenFrame(
            None,
            None,
            None,
            end,
            "videotestsrc pattern=white num-buffers=2 ! video/x-raw,width=1200,height=900",
        )
        loop.run()
        img, err = results
        self.assertIsNone(err)
        self.assertIsNone(f.pipeline)
        self.assertFalse(f.timer)
        es = cairo.ImageSurface(cairo.FORMAT_ARGB32, 800, 600)
        draw_overlay(cairo.Context(es), img, 800, 600, (100, 100), (500, 400))
        pixel = lambda x, y: es.get_data()[es.get_stride() * y + x * 4]
        self.assertEqual(pixel(300, 220), 255)
        self.assertGreater(pixel(50, 220), 100)
        self.assertLess(pixel(50, 220), pixel(300, 220))


class TimingTests(unittest.TestCase):
    def setUp(self):
        self.q = {}
        self.t = 0
        self.order = []

        def schedule(ms, cb):
            self.q[self.t + ms] = cb
            return self.t + ms

        def position(x, y):
            self.order.append((self.t, "mover", x, y))

        def button(si):
            self.order.append((self.t, "pulsar" if si else "soltar"))

        self.s = Sequencer(Pointer((5, 5, 500, 700), position, button), schedule, self.q.pop, True)

    def complete(self):
        while self.q:
            self.t = min(self.q)
            self.q.pop(self.t)()

    def test_timing(self):
        receiver = Decoder(DEMO_HEADER, self.s)
        for e in sample_events():
            receiver.feed(e)
            self.complete()
        actions = [e[1] for e in self.order if e[1] != "mover"]
        self.assertEqual(actions, ["pulsar", "soltar", "pulsar", "soltar"])
        self.assertEqual(len(self.order), 226)
        self.assertEqual(self.order[0][1], "mover")
        self.assertGreater(self.order[1][0], self.order[0][0])
        for i, e in enumerate(self.order[:-1]):
            if e[1] == "soltar":
                self.assertEqual(self.order[i + 1][1], "mover")
                self.assertGreater(self.order[i + 1][0] - e[0], 100)

    def test_burst(self):
        r = Decoder(DEMO_HEADER, self.s)
        r.feed(b"".join(sample_events()))
        self.complete()
        self.assertEqual([x[1] for x in self.order if x[1] != "mover"], ["pulsar", "soltar"] * 2)

    def test_cancel_during_wait(self):
        self.s(Point(0, 0, 0.2))
        self.s.release()
        self.complete()
        self.assertEqual(len(self.order), 1)
        self.assertFalse(self.s.pointer.down)

    def test_cancel_while_pressed(self):
        self.s(Point(0.5, 0.2, 0.4))
        self.complete()
        self.s.release()
        self.s.release()
        self.assertEqual(self.order[-1][1], "soltar")
        self.assertEqual(len(self.order), 3)
