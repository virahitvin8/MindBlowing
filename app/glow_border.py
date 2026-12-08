#!/usr/bin/env python3
"""MindBlowing Glow Screen — Transparent-center, click-through, audio-reactive Neural/PCB circuit tendrils."""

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
        self.audio_level = 0.25
        self._stop = False
        self.tendrils = self._build_tendrils()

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

    def _build_tendrils(self):
        rng = random.Random(42)
        items = []
        # 36 neural/PCB root tendrils distributed across all 4 edges
        for i in range(36):
            edge = i % 4  # 0=top, 1=right, 2=bottom, 3=left
            pos = (i // 4 + 0.35 + rng.uniform(-0.2, 0.2)) / 9.0
            pos = max(0.04, min(0.96, pos))
            bend = rng.choice([-1, 1]) * rng.uniform(0.35, 0.75)
            branch_dir = rng.choice([-1, 1])
            items.append((edge, pos, bend, branch_dir, rng.uniform(0.0, math.tau)))
        return items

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
                target = min(1.0, max(0.12, rms * 5.2))
                self.audio_level = self.audio_level * 0.62 + target * 0.38
            proc.terminate()
        except Exception:
            pass

    def _tick(self):
        if self._stop:
            return False
        self.hue = (self.hue + 0.004 + self.audio_level * 0.012) % 1.0
        self.phase = (self.phase + 0.08 + self.audio_level * 0.14) % math.tau
        self.queue_draw()
        return True

    def _stroke_glow(self, cr: cairo.Context, pts, r, g, b, alpha, width):
        cr.new_path()
        cr.move_to(*pts[0])
        for px, py in pts[1:]:
            cr.line_to(px, py)
        # Outer halo
        cr.set_source_rgba(r, g, b, alpha * 0.28)
        cr.set_line_width(width * 3.4)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.stroke_preserve()
        # Bright inner core
        cr.set_source_rgba(r, g, b, min(1.0, alpha * 0.92))
        cr.set_line_width(width)
        cr.stroke()
        # Glowing via/synapse node at tip
        tx, ty = pts[-1]
        cr.arc(tx, ty, width * 1.6, 0, math.tau)
        cr.set_source_rgba(r, g, b, min(1.0, alpha))
        cr.fill()

    def on_draw(self, _widget, cr: cairo.Context):
        alloc = self.get_allocation()
        w, h = alloc.width, alloc.height

        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()

        cr.set_operator(cairo.OPERATOR_OVER)
        base_reach = min(w, h) * (0.045 + self.audio_level * 0.13)

        for idx, (edge, pos, bend, bdir, offset) in enumerate(self.tendrils):
            pulse = 0.55 + 0.45 * math.sin(self.phase + offset)
            reach = base_reach * pulse
            if reach < 8:
                continue

            h_val = (self.hue + idx * 0.028) % 1.0
            r, g, b = colorsys.hsv_to_rgb(h_val, 1.0, 1.0)
            alpha = 0.35 + self.audio_level * 0.58 * pulse

            if edge == 0:  # Top -> Down
                sx, sy, nx, ny, tx, ty = pos * w, 0.0, 0.0, 1.0, 1.0, 0.0
            elif edge == 1:  # Right -> Left
                sx, sy, nx, ny, tx, ty = float(w), pos * h, -1.0, 0.0, 0.0, 1.0
            elif edge == 2:  # Bottom -> Up
                sx, sy, nx, ny, tx, ty = pos * w, float(h), 0.0, -1.0, -1.0, 0.0
            else:  # Left -> Right
                sx, sy, nx, ny, tx, ty = 0.0, pos * h, 1.0, 0.0, 0.0, -1.0

            # PCB-trace + organic root segments
            p0 = (sx, sy)
            p1 = (sx + nx * reach * 0.35, sy + ny * reach * 0.35)
            p2 = (p1[0] + (nx * 0.35 + tx * bend * 0.3) * reach, p1[1] + (ny * 0.35 + ty * bend * 0.3) * reach)
            p3 = (p2[0] + nx * reach * 0.30, p2[1] + ny * reach * 0.30)
            self._stroke_glow(cr, [p0, p1, p2, p3], r, g, b, alpha, 2.6 + self.audio_level * 1.8)

            # Secondary branching root from p1
            b1 = (p1[0] + (nx * 0.32 - tx * bdir * 0.38) * reach, p1[1] + (ny * 0.32 - ty * bdir * 0.38) * reach)
            b2 = (b1[0] + nx * reach * 0.22, b1[1] + ny * reach * 0.22)
            r2, g2, b2c = colorsys.hsv_to_rgb((h_val + 0.14) % 1.0, 1.0, 1.0)
            self._stroke_glow(cr, [p1, b1, b2], r2, g2, b2c, alpha * 0.85, 1.8 + self.audio_level * 1.2)


if __name__ == "__main__":
    win = GlowBorderWindow()
    win.show_all()
    Gtk.main()
