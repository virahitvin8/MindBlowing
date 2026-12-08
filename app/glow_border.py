#!/usr/bin/env python3
"""MindBlowing Glow Screen — Transparent-center, click-through, audio-reactive full-color border overlay."""

import colorsys
import math
import shutil
import struct
import subprocess
import threading
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402
import cairo  # noqa: E402


class GlowBorderWindow(Gtk.Window):
    def __init__(self):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.hue = 0.0
        self.audio_level = 0.25
        self._stop = False

        self.set_title("MindBlowing Glow Screen")
        self.set_decorated(False)
        self.set_app_paintable(True)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_accept_focus(False)

        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual is not None:
            self.set_visual(visual)

        mon = Gdk.Display.get_default().get_primary_monitor() or Gdk.Display.get_default().get_monitor(0)
        geom = mon.get_geometry()
        self.move(geom.x, geom.y)
        self.resize(geom.width, geom.height)

        self.connect("draw", self.on_draw)
        self.connect("realize", self.on_realize)
        self.connect("destroy", self.on_destroy)

        threading.Thread(target=self._audio_loop, daemon=True).start()
        GLib.timeout_add(33, self._tick)

    def on_realize(self, *_args):
        # Empty input region => 100% click-through to YouTube, Chrome, VLC underneath
        win = self.get_window()
        if win is not None:
            win.input_shape_combine_region(cairo.Region(), 0, 0)

    def on_destroy(self, *_args):
        self._stop = True
        Gtk.main_quit()

    def _audio_loop(self):
        if not shutil.which("pw-cat"):
            return
        try:
            proc = subprocess.Popen(
                ["pw-cat", "--record", "--rate=16000", "--channels=1", "--format=s16", "-"],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
            assert proc.stdout is not None
            chunk_bytes = 1024
            while not self._stop:
                data = proc.stdout.read(chunk_bytes)
                if not data:
                    break
                count = len(data) // 2
                if count == 0:
                    continue
                samples = struct.unpack(f"<{count}h", data[: count * 2])
                rms = math.sqrt(sum(s * s for s in samples) / count) / 32768.0
                target = min(1.0, max(0.15, rms * 5.0))
                self.audio_level = self.audio_level * 0.65 + target * 0.35
            proc.terminate()
        except Exception:
            pass

    def _tick(self):
        if self._stop:
            return False
        self.hue = (self.hue + 0.004 + self.audio_level * 0.012) % 1.0
        self.queue_draw()
        return True

    def on_draw(self, _widget, cr: cairo.Context):
        alloc = self.get_allocation()
        w, h = alloc.width, alloc.height

        # Clear center completely transparent
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()

        cr.set_operator(cairo.OPERATOR_OVER)
        thickness = int(14 + self.audio_level * 26)
        alpha = 0.42 + self.audio_level * 0.45

        r1, g1, b1 = colorsys.hsv_to_rgb(self.hue, 1.0, 1.0)
        r2, g2, b2 = colorsys.hsv_to_rgb((self.hue + 0.33) % 1.0, 1.0, 1.0)
        r3, g3, b3 = colorsys.hsv_to_rgb((self.hue + 0.66) % 1.0, 1.0, 1.0)

        # Top edge glow
        pat_t = cairo.LinearGradient(0, 0, w, thickness)
        pat_t.add_color_stop_rgba(0.0, r1, g1, b1, alpha)
        pat_t.add_color_stop_rgba(0.5, r2, g2, b2, alpha)
        pat_t.add_color_stop_rgba(1.0, r3, g3, b3, alpha)
        cr.set_source(pat_t)
        cr.rectangle(0, 0, w, thickness)
        cr.fill()

        # Bottom edge glow
        pat_b = cairo.LinearGradient(w, h, 0, h - thickness)
        pat_b.add_color_stop_rgba(0.0, r1, g1, b1, alpha)
        pat_b.add_color_stop_rgba(0.5, r3, g3, b3, alpha)
        pat_b.add_color_stop_rgba(1.0, r2, g2, b2, alpha)
        cr.set_source(pat_b)
        cr.rectangle(0, h - thickness, w, thickness)
        cr.fill()

        # Left & Right edges
        pat_l = cairo.LinearGradient(0, 0, thickness, h)
        pat_l.add_color_stop_rgba(0.0, r1, g1, b1, alpha)
        pat_l.add_color_stop_rgba(1.0, r2, g2, b2, alpha)
        cr.set_source(pat_l)
        cr.rectangle(0, thickness, thickness, max(0, h - 2 * thickness))
        cr.fill()

        pat_r = cairo.LinearGradient(w, h, w - thickness, 0)
        pat_r.add_color_stop_rgba(0.0, r3, g3, b3, alpha)
        pat_r.add_color_stop_rgba(1.0, r1, g1, b1, alpha)
        cr.set_source(pat_r)
        cr.rectangle(w - thickness, thickness, thickness, max(0, h - 2 * thickness))
        cr.fill()


if __name__ == "__main__":
    win = GlowBorderWindow()
    win.show_all()
    Gtk.main()
