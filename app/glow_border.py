#!/usr/bin/env python3
"""MindBlowing Glow Screen — Unified 3D Futuristic Physics, Beat/Bass Focus Lights, RGB Flash & Wind-of-Dust Dispersion."""

import argparse
import colorsys
import math
import random
import re
import shutil
import struct
import subprocess
import threading
import time
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402
import cairo  # noqa: E402


STYLE_CONFIGS = {
    "sleep": {
        "hue_base": 0.68, "hue_span": 0.14, "sat": 0.55, "flash_gain": 0.0, "spot_gain": 0.14,
        "ring_gain": 0.12, "max_atoms": 45, "speed": 0.50, "size_mul": 0.70, "fps_ms": 40,
    },
    "study": {
        "hue_base": 0.56, "hue_span": 0.16, "sat": 0.58, "flash_gain": 0.03, "spot_gain": 0.22,
        "ring_gain": 0.18, "max_atoms": 55, "speed": 0.65, "size_mul": 0.75, "fps_ms": 36,
    },
    "chill": {
        "hue_base": 0.78, "hue_span": 0.28, "sat": 0.68, "flash_gain": 0.18, "spot_gain": 0.45,
        "ring_gain": 0.55, "max_atoms": 85, "speed": 0.85, "size_mul": 0.85, "fps_ms": 33,
    },
    "party": {
        "hue_base": 0.0, "hue_span": 1.0, "sat": 0.88, "flash_gain": 0.75, "spot_gain": 0.90,
        "ring_gain": 0.95, "max_atoms": 105, "speed": 1.25, "size_mul": 0.95, "fps_ms": 30,
    },
    "all": {
        # Moody lo-fi palette: warm amber/magenta/violet/indigo sparkles
        "hue_base": 0.76, "hue_span": 0.34, "sat": 0.65, "flash_gain": 0.30, "spot_gain": 0.48,
        "ring_gain": 0.55, "max_atoms": 85, "speed": 0.85, "size_mul": 0.80, "fps_ms": 33,
    },
}


class GlowBorderWindow(Gtk.Window):
    def __init__(self, style: str = "all"):
        # Gtk.WindowType.POPUP sets X11 override_redirect=True from birth so KWin
        # keeps it above fullscreen VLC while empty input shape lets clicks pass through.
        super().__init__(type=Gtk.WindowType.POPUP)
        self.style = style if style in STYLE_CONFIGS else "all"
        self.cfg = STYLE_CONFIGS[self.style]
        self.hue = self.cfg["hue_base"]
        self.phase = 0.0
        self.audio_level = 0.0
        self.avg_level = 0.0
        self.bass_flash = 0.0
        self.particles = []   # [x, y, z, vx, vy, vz, size, hue, life, max_life]
        self.dust = []        # [x, y, vx, vy, size, hue, life, max_life]
        self.rings = []       # [x, y, radius, max_radius, hue, life, max_life]
        self.track_title = ""
        self.title_timer = 0.0
        self._stop = False
        self._needs_clear = False
        self._raise_counter = 0

        self.set_title("MindBlowing Glow Screen")
        self.set_decorated(False)
        self.set_app_paintable(True)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_accept_focus(False)
        self.set_focus_on_map(False)

        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual is not None and screen.is_composited():
            self.set_visual(visual)

        mon = Gdk.Display.get_default().get_primary_monitor() or Gdk.Display.get_default().get_monitor(0)
        geom = mon.get_geometry()
        self.move(geom.x, geom.y)
        self.resize(geom.width, geom.height)

        self.connect("draw", self.on_draw)
        self.connect("realize", self._apply_pass_through)
        self.connect("map-event", self._apply_pass_through)
        self.connect("size-allocate", self._apply_pass_through)
        self.connect("destroy", self.on_destroy)

        threading.Thread(target=self._audio_loop, daemon=True).start()
        threading.Thread(target=self._mpris_loop, daemon=True).start()
        GLib.timeout_add(self.cfg["fps_ms"], self._tick)

    def _apply_pass_through(self, *_args):
        empty = cairo.Region()
        self.input_shape_combine_region(empty)
        win = self.get_window()
        if win is not None:
            win.set_override_redirect(True)
            if hasattr(win, "set_pass_through"):
                win.set_pass_through(True)
            win.input_shape_combine_region(empty, 0, 0)
            win.raise_()
        return False

    def on_destroy(self, *_args):
        self._stop = True
        Gtk.main_quit()

    def _mpris_loop(self):
        if not shutil.which("dbus-send"):
            return
        last_title = ""
        while not self._stop:
            try:
                out = subprocess.check_output(
                    [
                        "dbus-send", "--print-reply",
                        "--dest=org.mpris.MediaPlayer2.vlc",
                        "/org/mpris/MediaPlayer2",
                        "org.freedesktop.DBus.Properties.Get",
                        "string:org.mpris.MediaPlayer2.Player",
                        "string:Metadata",
                    ],
                    stderr=subprocess.DEVNULL,
                    text=True,
                    timeout=1.5,
                )
                m = re.search(r'"xesam:title"\s+variant\s+string\s+"([^"]+)"', out)
                if m:
                    title = m.group(1).strip()
                    if title and title != last_title:
                        last_title = title
                        self.track_title = title
                        self.title_timer = 1.0
            except Exception:
                pass
            for _ in range(30):
                if self._stop:
                    return
                time.sleep(0.1)

    def _audio_loop(self):
        if shutil.which("parec"):
            cmd = ["parec", "-d", "@DEFAULT_MONITOR@", "--rate=16000", "--channels=1", "--format=s16le", "--latency-msec=40"]
        elif shutil.which("pw-cat"):
            cmd = ["pw-cat", "--record", "--rate=16000", "--channels=1", "--format=s16", "-"]
        else:
            return
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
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
                target = 0.0 if rms < 0.003 else min(1.0, (rms - 0.003) * 7.5)
                if target > self.audio_level:
                    self.audio_level = self.audio_level * 0.38 + target * 0.62
                else:
                    self.audio_level = self.audio_level * 0.84 + target * 0.16
            proc.terminate()
        except Exception:
            pass

    def _tick(self):
        if self._stop:
            return False

        self._raise_counter += 1
        if self._raise_counter >= 15:
            self._raise_counter = 0
            win = self.get_window()
            if win is not None:
                win.raise_()

        self.bass_flash *= 0.80
        if self.title_timer > 0:
            self.title_timer = max(0.0, self.title_timer - 0.008)
            if 0.0 < self.title_timer < 0.38 and random.random() < 0.75:
                self._spawn_title_dust()

        if self.audio_level > 0.012:
            spd = self.cfg["speed"]
            self.hue = (self.hue + (0.0025 + self.audio_level * 0.022) * spd) % 1.0
            self.phase = (self.phase + (0.045 + self.audio_level * 0.24) * spd) % (math.tau * 8)
            self.avg_level = self.avg_level * 0.88 + self.audio_level * 0.12
            beat = self.audio_level > max(0.065, self.avg_level * 1.22)
            if beat:
                self.bass_flash = min(1.0, self.bass_flash + 0.55 + self.audio_level * 0.45)
            self._spawn_atoms(beat)
            if beat and len(self.rings) < 6 and self.cfg["ring_gain"] > 0.1:
                self._spawn_ring()

        had_visuals = bool(self.particles or self.dust or self.rings or self.title_timer > 0 or self.bass_flash > 0.02)
        self._step_physics()

        if self.particles or self.dust or self.rings or self.title_timer > 0 or self.bass_flash > 0.02:
            self._needs_clear = True
            self.queue_draw()
        elif had_visuals or self._needs_clear:
            self._needs_clear = False
            self.queue_draw()
        return True

    def _pick_hue(self) -> float:
        span = self.cfg["hue_span"]
        if span >= 0.99:
            return (self.hue + random.uniform(-0.25, 0.45)) % 1.0
        return (self.cfg["hue_base"] + ((self.hue * 0.4 + random.random() * span) % span)) % 1.0

    def _spawn_ring(self):
        alloc = self.get_allocation()
        w, h = max(1, alloc.width), max(1, alloc.height)
        corner = random.randint(0, 3)
        rx = 14.0 if corner in (0, 2) else w - 14.0
        ry = 14.0 if corner in (0, 1) else h - 14.0
        self.rings.append([rx, ry, 10.0, (200.0 + self.audio_level * 260.0) * self.cfg["ring_gain"], self._pick_hue(), 28.0, 28.0])

    def _spawn_title_dust(self):
        alloc = self.get_allocation()
        w = max(1, alloc.width)
        cx = w * 0.5 + random.uniform(-160.0, 160.0)
        cy = 58.0 + random.uniform(-14.0, 14.0)
        self.dust.append([
            cx, cy,
            random.uniform(1.8, 5.5), random.uniform(-1.6, 1.2),
            random.uniform(1.4, 3.2), self._pick_hue(),
            26.0, 26.0,
        ])

    def _spawn_atoms(self, beat: bool):
        alloc = self.get_allocation()
        w, h = max(1, alloc.width), max(1, alloc.height)
        if len(self.particles) > self.cfg["max_atoms"]:
            return
        count = int((4 + self.audio_level * 10) * self.cfg["speed"]) if beat else int(1 + self.audio_level * 2.5)
        for _ in range(max(1, count)):
            edge = random.randint(0, 3)
            pos = random.random()
            spd = (3.0 + self.audio_level * 9.5) * self.cfg["speed"] * (1.4 if beat else 0.9)
            tang = random.uniform(-1.0, 1.0) * (2.8 + self.audio_level * 4.0)
            if edge == 0:
                x, y, vx, vy = pos * w, 4.0, tang, spd
            elif edge == 1:
                x, y, vx, vy = w - 4.0, pos * h, -spd, tang
            elif edge == 2:
                x, y, vx, vy = pos * w, h - 4.0, tang, -spd
            else:
                x, y, vx, vy = 4.0, pos * h, spd, tang
            z = random.uniform(0.50, 1.35)
            vz = random.uniform(-0.012, 0.012)
            sz = random.uniform(1.1, 2.4) * self.cfg["size_mul"] * (1.18 if beat else 0.92)
            life = random.uniform(42.0, 78.0)
            self.particles.append([x, y, z, vx, vy, vz, sz, self._pick_hue(), life, life])

    def _step_physics(self):
        alive_rings = []
        for r in self.rings:
            r[2] += (r[3] - r[2]) * 0.14
            r[5] -= 1.0
            if r[5] > 0:
                alive_rings.append(r)
        self.rings = alive_rings

        n = len(self.particles)
        interact_r2 = 95.0 * 95.0
        for i in range(n):
            pi = self.particles[i]
            for j in range(i + 1, n):
                pj = self.particles[j]
                dx = pj[0] - pi[0]
                dy = pj[1] - pi[1]
                d2 = dx * dx + dy * dy
                if 4.0 < d2 < interact_r2:
                    d = math.sqrt(d2)
                    nx, ny = dx / d, dy / d
                    if d < 34.0:
                        f = (34.0 - d) * 0.045
                        pi[3] -= nx * f
                        pi[4] -= ny * f
                        pj[3] += nx * f
                        pj[4] += ny * f
                    else:
                        f = 0.06
                        pi[3] += (nx * f - ny * 0.04)
                        pi[4] += (ny * f + nx * 0.04)
                        pj[3] -= (nx * f - ny * 0.04)
                        pj[4] -= (ny * f + nx * 0.04)

        alive_p = []
        for p in self.particles:
            wind_x = math.sin(self.phase * 0.8 + p[1] * 0.012) * (0.28 + self.audio_level * 0.6)
            wind_y = math.cos(self.phase * 0.7 + p[0] * 0.012) * (0.22 + self.audio_level * 0.5)
            p[3] = (p[3] + wind_x) * 0.965
            p[4] = (p[4] + wind_y) * 0.965
            p[0] += p[3] * p[2]
            p[1] += p[4] * p[2]
            p[2] = max(0.35, min(1.85, p[2] + p[5]))
            p[8] -= 1.0
            if p[8] > 0:
                if p[8] < 12.0 and len(self.dust) < 220 and random.random() < 0.45:
                    self.dust.append([
                        p[0], p[1],
                        p[3] * 0.7 + random.uniform(-1.5, 2.5),
                        p[4] * 0.7 + random.uniform(-1.5, 1.5),
                        max(1.0, p[6] * 0.35), p[7], 20.0, 20.0,
                    ])
                alive_p.append(p)
        self.particles = alive_p

        alive_d = []
        for d in self.dust:
            d[2] += math.sin(self.phase + d[1] * 0.02) * 0.18 + 0.12
            d[3] += math.cos(self.phase + d[0] * 0.02) * 0.14 - 0.08
            d[0] += d[2]
            d[1] += d[3]
            d[2] *= 0.96
            d[3] *= 0.96
            d[6] -= 1.0
            if d[6] > 0:
                alive_d.append(d)
        self.dust = alive_d

    def on_draw(self, _widget, cr: cairo.Context):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()

        if not (self.particles or self.dust or self.rings or self.title_timer > 0 or self.bass_flash > 0.02):
            return

        alloc = self.get_allocation()
        w, h = max(1, alloc.width), max(1, alloc.height)
        cr.set_operator(cairo.OPERATOR_OVER)

        # Beat/Bass-reactive RGB Focus Lights & Edge Flash
        if self.bass_flash > 0.02:
            fr, fg, fb = colorsys.hsv_to_rgb(self._pick_hue() if self.cfg["flash_gain"] > 0.5 else self.hue, 0.92, 1.0)
            flash_a = self.bass_flash * 0.16 * self.cfg["flash_gain"]
            if flash_a > 0.005:
                cr.set_line_width(14.0 + self.bass_flash * 22.0)
                cr.set_source_rgba(fr, fg, fb, flash_a)
                cr.rectangle(0, 0, w, h)
                cr.stroke()

            spot_a = (0.06 + self.bass_flash * 0.22) * self.cfg["spot_gain"]
            if spot_a > 0.005:
                beam_len = min(w, h) * (0.28 + self.bass_flash * 0.22)
                for cx, cy, a0 in ((0, 0, 0.35), (w, 0, math.pi - 0.35), (0, h, -0.35), (w, h, -math.pi + 0.35)):
                    sr, sg, sb = colorsys.hsv_to_rgb((self.hue + cx * 0.0002 + cy * 0.0002) % 1.0, 0.9, 1.0)
                    cr.set_source_rgba(sr, sg, sb, spot_a)
                    cr.move_to(cx, cy)
                    cr.line_to(cx + math.cos(a0 - 0.22) * beam_len, cy + math.sin(a0 - 0.22) * beam_len)
                    cr.line_to(cx + math.cos(a0 + 0.22) * beam_len, cy + math.sin(a0 + 0.22) * beam_len)
                    cr.close_path()
                    cr.fill()

        # Expanding futuristic 3D shockwave rings
        for rx, ry, rad, _mrad, r_hue, life, max_life in self.rings:
            frac = life / max_life
            rr, rg, rb = colorsys.hsv_to_rgb(r_hue, 0.9, 1.0)
            cr.set_source_rgba(rr, rg, rb, frac * 0.55)
            cr.set_line_width(2.5 + frac * 3.0)
            cr.arc(rx, ry, rad, 0, math.tau)
            cr.stroke()

        # Energy filaments between reacting atoms
        n = len(self.particles)
        link_r2 = 90.0 * 90.0
        cr.set_line_width(1.3)
        for i in range(n):
            pi = self.particles[i]
            for j in range(i + 1, n):
                pj = self.particles[j]
                dx = pj[0] - pi[0]
                dy = pj[1] - pi[1]
                d2 = dx * dx + dy * dy
                if d2 < link_r2:
                    strength = (1.0 - d2 / link_r2) * min(pi[8] / pi[9], pj[8] / pj[9])
                    lr, lg, lb = colorsys.hsv_to_rgb(pi[7], 0.85, 1.0)
                    cr.set_source_rgba(lr, lg, lb, strength * 0.42)
                    cr.move_to(pi[0], pi[1])
                    cr.line_to(pj[0], pj[1])
                    cr.stroke()

        # 3D micro-atoms + moody lo-fi 4-point sparkles
        sat = self.cfg.get("sat", 0.65)
        for x, y, z, _vx, _vy, _vz, sz, p_hue, life, max_life in self.particles:
            frac = life / max_life
            rsz = sz * z
            twinkle = 0.55 + 0.45 * math.sin(self.phase * 3.1 + x * 0.04 + y * 0.03)
            alpha = min(1.0, frac * 1.1) * twinkle * (0.50 + 0.40 * min(1.2, z))
            pr, pg, pb = colorsys.hsv_to_rgb(p_hue, sat, 0.95)

            # Soft moody halo
            cr.set_source_rgba(pr, pg, pb, alpha * 0.18)
            cr.arc(x, y, rsz * 2.0, 0, math.tau)
            cr.fill()

            # Crisp 4-point star sparkle
            arm = rsz * 2.4
            cr.set_source_rgba(min(1.0, pr + 0.35), min(1.0, pg + 0.35), min(1.0, pb + 0.35), alpha * 0.85)
            cr.set_line_width(max(0.7, rsz * 0.45))
            cr.move_to(x - arm, y)
            cr.line_to(x + arm, y)
            cr.move_to(x, y - arm)
            cr.line_to(x, y + arm)
            cr.stroke()

            # Tiny bright core
            cr.set_source_rgba(1.0, 0.96, 0.92, alpha * 0.92)
            cr.arc(x, y, max(0.7, rsz * 0.55), 0, math.tau)
            cr.fill()

        # Wind-of-dust twinkling micro-sparkles
        for dx, dy, _dvx, _dvy, dsz, d_hue, life, max_life in self.dust:
            frac = life / max_life
            tw = 0.5 + 0.5 * math.sin(self.phase * 4.0 + dx * 0.07)
            dr, dg, db = colorsys.hsv_to_rgb(d_hue, sat, 0.95)
            cr.set_source_rgba(dr, dg, db, frac * tw * 0.72)
            cr.arc(dx, dy, max(0.6, dsz * 0.75), 0, math.tau)
            cr.fill()

        # Dissolving Now-Playing banner
        if self.title_timer > 0 and self.track_title:
            t_alpha = min(1.0, self.title_timer * 2.2)
            tr, tg, tb = colorsys.hsv_to_rgb(self.hue, 0.65, 1.0)
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(22.0)
            label = f"♪  {self.track_title}"
            ext = cr.text_extents(label)
            tx = (w - ext.width) * 0.5
            ty = 56.0
            cr.set_source_rgba(0.0, 0.0, 0.0, t_alpha * 0.45)
            cr.move_to(tx + 2, ty + 2)
            cr.show_text(label)
            cr.set_source_rgba(min(1.0, tr + 0.3), min(1.0, tg + 0.3), min(1.0, tb + 0.3), t_alpha * 0.92)
            cr.move_to(tx, ty)
            cr.show_text(label)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--style", default="all", choices=list(STYLE_CONFIGS.keys()))
    args = parser.parse_args()
    win = GlowBorderWindow(style=args.style)
    win.show_all()
    Gtk.main()
