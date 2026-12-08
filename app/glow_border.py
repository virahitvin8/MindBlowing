#!/usr/bin/env python3
"""MindBlowing Glow Screen — Music-gated RGB Sand / Sound-Bark Particle Dispersion from all 4 sides."""

import colorsys
import math
import random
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
        self.avg_level = 0.0
        self.particles = []  # [x, y, vx, vy, size, hue, life, max_life]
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
                target = 0.0 if rms < 0.004 else min(1.0, (rms - 0.004) * 6.5)
                if target > self.audio_level:
                    self.audio_level = self.audio_level * 0.42 + target * 0.58
                else:
                    self.audio_level = self.audio_level * 0.85 + target * 0.15
            proc.terminate()
        except Exception:
            pass

    def _tick(self):
        if self._stop:
            return False
        if self.audio_level > 0.015:
            # RGB cycle speed & motion scale directly with sound
            self.hue = (self.hue + 0.002 + self.audio_level * 0.025) % 1.0
            self.phase = (self.phase + 0.04 + self.audio_level * 0.24) % (math.tau * 4)
            self.avg_level = self.avg_level * 0.88 + self.audio_level * 0.12
            beat = self.audio_level > max(0.07, self.avg_level * 1.22)
            self._spawn_sand(beat)
        self._update_sand()
        self.queue_draw()
        return True

    def _spawn_sand(self, beat: bool):
        alloc = self.get_allocation()
        w, h = max(1, alloc.width), max(1, alloc.height)
        count = int(10 + self.audio_level * 28) if beat else int(1 + self.audio_level * 6)
        if len(self.particles) > 260:
            return
        for _ in range(count):
            edge = random.randint(0, 3)
            pos = random.random()
            spd = (2.2 + self.audio_level * 9.0) * (1.55 if beat else 0.85)
            spread = random.uniform(-1.0, 1.0) * (2.5 + self.audio_level * 5.0)
            if edge == 0:
                x, y, vx, vy = pos * w, 2.0, spread, spd
            elif edge == 1:
                x, y, vx, vy = w - 2.0, pos * h, -spd, spread
            elif edge == 2:
                x, y, vx, vy = pos * w, h - 2.0, spread, -spd
            else:
                x, y, vx, vy = 2.0, pos * h, spd, spread
            sz = random.uniform(1.2, 2.8) * (1.25 if beat else 0.9)
            life = random.uniform(18.0, 40.0)
            p_hue = (self.hue + random.uniform(0.0, 0.38)) % 1.0
            self.particles.append([x, y, vx, vy, sz, p_hue, life, life])

    def _update_sand(self):
        alive = []
        for p in self.particles:
            p[0] += p[2]
            p[1] += p[3]
            p[2] *= 0.96
            p[3] *= 0.96
            p[6] -= 1.0
            if p[6] > 0:
                alive.append(p)
        self.particles = alive

    def on_draw(self, _widget, cr: cairo.Context):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()

        if not self.particles:
            return

        cr.set_operator(cairo.OPERATOR_OVER)
        for x, y, _vx, _vy, sz, p_hue, life, max_life in self.particles:
            frac = life / max_life
            twinkle = 0.65 + 0.35 * math.sin(self.phase * 2.2 + x * 0.05)
            pa = frac * twinkle * 0.95
            pr, pg, pb = colorsys.hsv_to_rgb(p_hue, 0.9, 1.0)
            cr.set_source_rgba(pr, pg, pb, pa * 0.28)
            cr.arc(x, y, sz * 2.4, 0, math.tau)
            cr.fill()
            cr.set_source_rgba(min(1.0, pr + 0.35), min(1.0, pg + 0.35), min(1.0, pb + 0.35), pa)
            cr.arc(x, y, sz, 0, math.tau)
            cr.fill()


if __name__ == "__main__":
    win = GlowBorderWindow()
    win.show_all()
    Gtk.main()
