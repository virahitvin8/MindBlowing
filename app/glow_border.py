#!/usr/bin/env python3
"""MindBlowing Glow Screen — Music-gated, audio-reactive Liquid Neon Aurora Waves around all screen edges."""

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
        self.phase = 0.0
        self.audio_level = 0.0
        self.peak_level = 0.0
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
        GLib.timeout_add(25, self._tick)

    def on_realize(self, *_args):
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
            while not self._stop:
                data = proc.stdout.read(1024)
                if not data:
                    break
                count = len(data) // 2
                if count == 0:
                    continue
                samples = struct.unpack(f"<{count}h", data[: count * 2])
                rms = math.sqrt(sum(s * s for s in samples) / count) / 32768.0
                # Silence gate: only react when music is actually playing
                if rms < 0.004:
                    target = 0.0
                else:
                    target = min(1.0, (rms - 0.004) * 6.5)
                # Fast attack, smooth natural decay
                if target > self.audio_level:
                    self.audio_level = self.audio_level * 0.45 + target * 0.55
                else:
                    self.audio_level = self.audio_level * 0.86 + target * 0.14
                self.peak_level = max(self.audio_level, self.peak_level * 0.92)
            proc.terminate()
        except Exception:
            pass

    def _tick(self):
        if self._stop:
            return False
        # Move & shift colors ONLY when music is playing
        if self.audio_level > 0.015:
            self.hue = (self.hue + 0.002 + self.audio_level * 0.014) % 1.0
            self.phase = (self.phase + 0.04 + self.audio_level * 0.18) % (math.tau * 4)
        self.queue_draw()
        return True

    def _draw_wave_edge(self, cr: cairo.Context, pts, r, g, b, alpha, width):
        if len(pts) < 2:
            return
        cr.new_path()
        cr.move_to(*pts[0])
        for px, py in pts[1:]:
            cr.line_to(px, py)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)

        # 1. Wide soft neon aura
        cr.set_source_rgba(r, g, b, alpha * 0.22)
        cr.set_line_width(width * 4.5)
        cr.stroke_preserve()

        # 2. Vibrant mid-glow
        cr.set_source_rgba(r, g, b, alpha * 0.55)
        cr.set_line_width(width * 2.0)
        cr.stroke_preserve()

        # 3. Crisp bright core (slightly lifted toward white on loud peaks)
        lift = self.audio_level * 0.45
        cr.set_source_rgba(min(1.0, r + lift), min(1.0, g + lift), min(1.0, b + lift), min(1.0, alpha * 0.95))
        cr.set_line_width(width)
        cr.stroke()

    def on_draw(self, _widget, cr: cairo.Context):
        alloc = self.get_allocation()
        w, h = alloc.width, alloc.height

        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()

        # Nothing drawn when music is silent/paused
        if self.audio_level <= 0.015:
            return

        cr.set_operator(cairo.OPERATOR_OVER)
        lvl = self.audio_level
        max_depth = min(w, h) * (0.018 + lvl * 0.095)
        alpha = min(0.95, 0.20 + lvl * 0.80)
        steps = 48

        # Draw 2 layered harmonic liquid neon waves per edge
        for layer in range(2):
            freq = 3.0 + layer * 2.5
            spd = 1.0 + layer * 0.6
            l_hue = (self.hue + layer * 0.28) % 1.0
            r, g, b = colorsys.hsv_to_rgb(l_hue, 1.0, 1.0)
            l_alpha = alpha * (1.0 if layer == 0 else 0.65)
            l_width = (2.2 + lvl * 2.4) * (1.0 if layer == 0 else 0.7)

            # Top edge wave
            top_pts = []
            bot_pts = []
            for i in range(steps + 1):
                t = i / steps
                x = t * w
                env = math.sin(t * math.pi) * 0.35 + 0.65
                amp1 = max_depth * env * (0.5 + 0.5 * math.sin(t * math.tau * freq + self.phase * spd + layer))
                amp2 = max_depth * env * (0.5 + 0.5 * math.cos(t * math.tau * freq - self.phase * spd + layer))
                top_pts.append((x, amp1))
                bot_pts.append((x, h - amp2))

            self._draw_wave_edge(cr, top_pts, r, g, b, l_alpha, l_width)
            r2, g2, b2 = colorsys.hsv_to_rgb((l_hue + 0.45) % 1.0, 1.0, 1.0)
            self._draw_wave_edge(cr, bot_pts, r2, g2, b2, l_alpha, l_width)

            # Left & Right edge waves
            left_pts = []
            right_pts = []
            for i in range(steps + 1):
                t = i / steps
                y = t * h
                env = math.sin(t * math.pi) * 0.35 + 0.65
                amp1 = max_depth * env * (0.5 + 0.5 * math.sin(t * math.tau * (freq - 1.0) - self.phase * spd + layer))
                amp2 = max_depth * env * (0.5 + 0.5 * math.cos(t * math.tau * (freq - 1.0) + self.phase * spd + layer))
                left_pts.append((amp1, y))
                right_pts.append((w - amp2, y))

            r3, g3, b3 = colorsys.hsv_to_rgb((l_hue + 0.22) % 1.0, 1.0, 1.0)
            r4, g4, b4 = colorsys.hsv_to_rgb((l_hue + 0.68) % 1.0, 1.0, 1.0)
            self._draw_wave_edge(cr, left_pts, r3, g3, b3, l_alpha, l_width)
            self._draw_wave_edge(cr, right_pts, r4, g4, b4, l_alpha, l_width)


if __name__ == "__main__":
    win = GlowBorderWindow()
    win.show_all()
    Gtk.main()
