"""Keep one frame from the GNOME portal in memory while the user selects an area."""

import os
import time
import cairo
import gi

gi.require_version("Gst", "1.0")
gi.require_version("GstApp", "1.0")
gi.require_version("GstVideo", "1.0")
from gi.repository import Gst, GstVideo, GLib
from gi.repository import GstApp  # noqa: F401 - register appsink methods

Gst.init(None)


def surface(sample):
    video = GstVideo.VideoInfo.new_from_caps(sample.get_caps())
    w, h = video.width, video.height
    buf = sample.get_buffer()
    meta = GstVideo.buffer_get_video_meta(buf)
    stride = meta.stride[0] if meta else video.stride[0]
    offset = meta.offset[0] if meta else video.offset[0]
    if not (
        64 <= w <= 16384
        and 64 <= h <= 16384
        and 4 * w <= stride
        and stride * h <= 256 * 1024 * 1024
        and offset + stride * h <= buf.get_size()
    ):
        raise ValueError("Unexpected frame size")
    raw = bytearray(buf.extract_dup(offset, stride * h))
    return cairo.ImageSurface.create_for_data(raw, cairo.FORMAT_RGB24, w, h, stride)


class ScreenFrame:
    def __init__(self, session, node, serial, cb, test_source=None):
        self.fd = -1
        self.pipeline = None
        self.timer = 0
        self.cb = cb
        self.deadline = time.monotonic() + 3.5
        try:
            if test_source is None:
                self.fd = session.open_pipewire_remote()
                if self.fd < 0:
                    raise RuntimeError("Could not access the selected display.")
                destination = (
                    ("target-object=" + str(int(serial))) if serial else ("path=" + str(int(node)))
                )
                source = f"pipewiresrc fd={self.fd} {destination} do-timestamp=true"
            else:
                source = test_source
            self.pipeline = Gst.parse_launch(
                source
                + " ! videoconvert ! video/x-raw,format=BGRx ! appsink name=solo sync=false max-buffers=1 drop=true"
            )
            self.sink = self.pipeline.get_by_name("solo")
            if self.pipeline.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
                raise RuntimeError("PipeWire could not start the area selector.")
            self.timer = GLib.timeout_add(45, self.read)
        except Exception:
            self.close()
            raise

    def read(self):
        try:
            error = self.pipeline.get_bus().pop_filtered(Gst.MessageType.ERROR)
            if error:
                raise RuntimeError(error.parse_error()[0].message)
            sample = self.sink.try_pull_sample(0)
            if sample is None:
                if time.monotonic() < self.deadline:
                    return True
                raise RuntimeError("GNOME did not provide a frame from the monitor.")
            image = surface(sample)
            err = None
        except Exception as e:
            image = None
            err = str(e)
        self.timer = 0
        self.close()
        self.cb(image, err)
        return False

    def close(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        if self.pipeline is not None:
            self.pipeline.set_state(Gst.State.NULL)
            self.pipeline = None
            self.sink = None
        if self.fd >= 0:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = -1
