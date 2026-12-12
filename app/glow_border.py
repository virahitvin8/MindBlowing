#!/usr/bin/env python3
"""MindBlowing Glow Screen — Korean Pro Live Music Broadcast Theme (No Lyrics): 3D 4-Side Peak-Hold Sound Bars, Ambilight Mirror & Beat Lighting."""

import argparse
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


STYLE_CONFIGS = {
    "sleep": {
        "hue_base": 0.66, "hue_span": 0.12, "sat": 0.34, "dim_alpha": 0.42, "elem_alpha": 0.45,
        "flash_gain": 0.0, "spot_gain": 0.10, "max_atoms": 20, "speed": 0.40, "fps_ms": 40,
    },
    "study": {
        "hue_base": 0.54, "hue_span": 0.16, "sat": 0.52, "flash_gain": 0.05, "spot_gain": 0.24,
        "max_atoms": 34, "speed": 0.60, "fps_ms": 36,
    },
    "chill": {
        "hue_base": 0.78, "hue_span": 0.26, "sat": 0.62, "flash_gain": 0.20, "spot_gain": 0.42,
        "max_atoms": 48, "speed": 0.78, "fps_ms": 33,
    },
    "party": {
        "hue_base": 0.0, "hue_span": 1.0, "sat": 0.80, "flash_gain": 0.62, "spot_gain": 0.75,
        "max_atoms": 64, "speed": 1.05, "fps_ms": 30,
    },
    "all": {
        # Korean Pro Broadcast Palette: pastel rose-gold, mint-cyan, lilac & studio white
        "hue_base": 0.88, "hue_span": 0.42, "sat": 0.64, "flash_gain": 0.32, "spot_gain": 0.52,
        "max_atoms": 52, "speed": 0.85, "fps_ms": 33,
    },
}

# 24 target frequencies (Hz) for Goertzel 24-band high-detail spectrum analyzer @ 16kHz
BAND_FREQS = [
    50, 75, 100, 135, 180, 240, 320, 420, 560, 740, 960, 1250,
    1600, 2050, 2600, 3250, 4000, 4800, 5600, 6300, 6900, 7300, 7600, 7850,
]


class GlowBorderWindow(Gtk.Window):
    def __init__(self, style: str = "all"):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.style = style if style in STYLE_CONFIGS else "all"
        self.cfg = STYLE_CONFIGS[self.style]
        self.hue = self.cfg["hue_base"]
        self.phase = 0.0
        self.audio_level = 0.0
        self.bass_level = 0.0
        self.avg_level = 0.0
        self.bass_flash = 0.0
        self.bands = [0.0] * 24
        self.peaks = [0.0] * 24
        self.mid_level = 0.0
        self.high_level = 0.0
        self.particles = []   # border-only stardust: [x, y, vx, vy, size, hue, life, max_life]

        self.edge_colors = [[0.06, 0.10, 0.14] for _ in range(4)]
        self._mirror_tick = 0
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

    def _compute_bands(self, samples):
        n = min(192, len(samples))
        if n < 32:
            return
        sub = samples[:n]
        for idx, freq in enumerate(BAND_FREQS):
            omega = 2.0 * math.pi * freq / 16000.0
            coeff = 2.0 * math.cos(omega)
            q1 = q2 = 0.0
            for s in sub:
                q0 = coeff * q1 - q2 + (s / 32768.0)
                q2 = q1
                q1 = q0
            mag = math.sqrt(max(0.0, q1 * q1 + q2 * q2 - q1 * q2 * coeff)) / (n * 0.5)
            val = min(1.0, mag * 4.0)
            if val > self.bands[idx]:
                self.bands[idx] = self.bands[idx] * 0.42 + val * 0.58
            else:
                self.bands[idx] = self.bands[idx] * 0.78 + val * 0.22
            if self.bands[idx] > self.peaks[idx]:
                self.peaks[idx] = self.bands[idx]
        self.bass_level = sum(self.bands[:6]) / 6.0
        self.mid_level = sum(self.bands[6:16]) / 10.0
        self.high_level = sum(self.bands[16:]) / 8.0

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
                self._compute_bands(samples)
                rms = math.sqrt(sum(s * s for s in samples) / count) / 32768.0
                target = 0.0 if rms < 0.003 else min(1.0, (rms - 0.003) * 7.5)
                if target > self.audio_level:
                    self.audio_level = self.audio_level * 0.36 + target * 0.64
                else:
                    self.audio_level = self.audio_level * 0.84 + target * 0.16
            proc.terminate()
        except Exception:
            pass

    def _sample_video_borders(self):
        try:
            root = Gdk.get_default_root_window()
            if root is None:
                return
            alloc = self.get_allocation()
            w, h = max(320, alloc.width), max(240, alloc.height)
            regions = [
                (int(w * 0.24), int(h * 0.35), 24, 48),
                (int(w * 0.74), int(h * 0.35), 24, 48),
                (int(w * 0.45), int(h * 0.12), 48, 24),
                (int(w * 0.45), int(h * 0.84), 48, 24),
            ]
            for idx, (rx, ry, rw, rh) in enumerate(regions):
                pb = Gdk.pixbuf_get_from_window(root, rx, ry, rw, rh)
                if pb is None:
                    continue
                pixels = pb.get_pixels()
                nc = pb.get_n_channels()
                rs = pb.get_rowstride()
                r_sum = g_sum = b_sum = cnt = 0
                for py in range(0, rh, 4):
                    row_off = py * rs
                    for px in range(0, rw, 4):
                        off = row_off + px * nc
                        r_sum += pixels[off]
                        g_sum += pixels[off + 1]
                        b_sum += pixels[off + 2]
                        cnt += 1
                if cnt > 0:
                    cur = self.edge_colors[idx]
                    r_v = min(1.0, ((r_sum / cnt) / 255.0) * 1.30)
                    g_v = min(1.0, ((g_sum / cnt) / 255.0) * 1.30)
                    b_v = min(1.0, ((b_sum / cnt) / 255.0) * 1.30)
                    cur[0] = cur[0] * 0.65 + r_v * 0.35
                    cur[1] = cur[1] * 0.65 + g_v * 0.35
                    cur[2] = cur[2] * 0.65 + b_v * 0.35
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

        self._mirror_tick += 1
        if self._mirror_tick >= 3:
            self._mirror_tick = 0
            self._sample_video_borders()

        self.bass_flash *= 0.78
        for i in range(24):
            self.peaks[i] = max(0.0, self.peaks[i] - 0.014)

        if self.audio_level > 0.012:
            spd = self.cfg["speed"]
            self.hue = (self.hue + (0.0018 + self.audio_level * 0.015) * spd) % 1.0
            self.phase = (self.phase + (0.045 + self.audio_level * 0.20) * spd) % (math.tau * 8)
            self.avg_level = self.avg_level * 0.88 + self.audio_level * 0.12
            beat = max(self.audio_level, self.bass_level) > max(0.065, self.avg_level * 1.18)
            if beat:
                self.bass_flash = min(1.0, self.bass_flash + 0.56 + self.bass_level * 0.42)
            self._spawn_border_sparkles(beat)

        had_visuals = bool(self.particles or self.bass_flash > 0.02 or self.audio_level > 0.01)
        self._step_sparkles()

        if self.particles or self.bass_flash > 0.02 or self.audio_level > 0.01:
            self._needs_clear = True
            self.queue_draw()
        elif had_visuals or self._needs_clear:
            self._needs_clear = False
            self.queue_draw()
        return True

    def _pick_hue(self) -> float:
        span = self.cfg["hue_span"]
        if span >= 0.99:
            return (self.hue + random.uniform(-0.20, 0.35)) % 1.0
        return (self.cfg["hue_base"] + ((self.hue * 0.35 + random.random() * span) % span)) % 1.0

    def _spawn_border_sparkles(self, beat: bool):
        alloc = self.get_allocation()
        w, h = max(320, alloc.width), max(240, alloc.height)
        if len(self.particles) > self.cfg["max_atoms"]:
            return
        border_w = min(155.0, w * 0.12)
        border_h = min(90.0, h * 0.09)
        count = int(2 + self.audio_level * 3) if beat else 1
        for _ in range(count):
            edge = random.randint(0, 3)
            if edge == 0:
                x, y = random.uniform(12.0, w - 12.0), random.uniform(4.0, border_h)
                vx, vy = random.uniform(-0.8, 0.8), random.uniform(-0.3, 0.4)
            elif edge == 1:
                x, y = random.uniform(12.0, w - 12.0), random.uniform(h - border_h, h - 4.0)
                vx, vy = random.uniform(-0.8, 0.8), random.uniform(-0.4, 0.3)
            elif edge == 2:
                x, y = random.uniform(4.0, border_w), random.uniform(12.0, h - 12.0)
                vx, vy = random.uniform(-0.3, 0.4), random.uniform(-0.8, 0.8)
            else:
                x, y = random.uniform(w - border_w, w - 4.0), random.uniform(12.0, h - 12.0)
                vx, vy = random.uniform(-0.4, 0.3), random.uniform(-0.8, 0.8)
            sz = random.uniform(1.0, 2.0) * (1.15 if beat else 0.90)
            life = random.uniform(24.0, 44.0)
            self.particles.append([x, y, vx, vy, sz, self._pick_hue(), life, life])

    def _step_sparkles(self):
        alloc = self.get_allocation()
        w, h = max(320, alloc.width), max(240, alloc.height)
        border_w = min(165.0, w * 0.125)
        border_h = min(96.0, h * 0.095)
        alive = []
        for p in self.particles:
            p[0] += p[2]
            p[1] += p[3]
            p[2] *= 0.96
            p[3] *= 0.96
            p[6] -= 1.0
            if p[6] > 0 and (p[0] < border_w or p[0] > w - border_w or p[1] < border_h or p[1] > h - border_h):
                alive.append(p)
        self.particles = alive

    def _draw_sparkle(self, cr: cairo.Context, x: float, y: float, arm: float, r: float, g: float, b: float, alpha: float):
        cr.set_source_rgba(r, g, b, alpha)
        cr.set_line_width(max(0.6, arm * 0.20))
        cr.move_to(x - arm, y)
        cr.line_to(x + arm, y)
        cr.move_to(x, y - arm)
        cr.line_to(x, y + arm)
        cr.stroke()

    def _draw_3d_bar(self, cr: cairo.Context, x: float, y: float, bw: float, bh: float, r: float, g: float, b: float, alpha: float):
        cr.set_source_rgba(r * 0.28, g * 0.28, b * 0.28, alpha * 0.72)
        cr.rectangle(x + 3.5, y + 3.5, bw, bh)
        cr.fill()
        cr.set_source_rgba(r, g, b, alpha)
        cr.rectangle(x, y, bw, bh)
        cr.fill()

    def on_draw(self, _widget, cr: cairo.Context):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()

        dim_alpha = self.cfg.get("dim_alpha", 0.0)
        if not (self.particles or self.bass_flash > 0.02 or self.audio_level > 0.01 or dim_alpha > 0.01):
            return

        alloc = self.get_allocation()
        w, h = max(1, alloc.width), max(1, alloc.height)
        sat = self.cfg.get("sat", 0.64)
        ea = self.cfg.get("elem_alpha", 1.0)
        cr.set_operator(cairo.OPERATOR_OVER)

        # Moody dull night-screen dim overlay (for sleepy/dull mode)
        if dim_alpha > 0.01:
            cr.set_source_rgba(0.02, 0.025, 0.045, dim_alpha)
            cr.rectangle(0, 0, w, h)
            cr.fill()

        # 1) Live Ambilight Border Mirror (synced to video colors & beat intensity)
        mirror_a = min(0.70, 0.34 + self.audio_level * 0.26 + self.bass_flash * 0.14) * ea
        bw = w * 0.28
        bh = h * 0.20
        for (x0, y0, x1, y1, rx, ry, rw, rh, ec, mult) in (
            (0, 0, bw, 0, 0, 0, bw, h, self.edge_colors[0], 1.0),
            (w, 0, w - bw, 0, w - bw, 0, bw, h, self.edge_colors[1], 1.0),
            (0, 0, 0, bh, 0, 0, w, bh, self.edge_colors[2], 0.75),
            (0, h, 0, h - bh, 0, h - bh, w, bh, self.edge_colors[3], 0.75),
        ):
            pat = cairo.LinearGradient(x0, y0, x1, y1)
            pat.add_color_stop_rgba(0.0, ec[0], ec[1], ec[2], mirror_a * mult)
            pat.add_color_stop_rgba(1.0, ec[0], ec[1], ec[2], 0.0)
            cr.set_source(pat)
            cr.rectangle(rx, ry, rw, rh)
            cr.fill()

        # 2) Blunt Studio Corner Spotlights + Bass Beat Border Glow
        if self.bass_flash > 0.02 or self.audio_level > 0.02:
            spot_a = (0.05 + self.bass_flash * 0.18 + self.bass_level * 0.10) * self.cfg["spot_gain"]
            rad = min(w, h) * (0.28 + self.bass_flash * 0.14)
            for idx, (cx, cy) in enumerate(((0, 0), (w, 0), (0, h), (w, h))):
                sr, sg, sb = colorsys.hsv_to_rgb((self.hue + idx * 0.08) % 1.0, sat, 0.96)
                rpat = cairo.RadialGradient(cx, cy, 2.0, cx, cy, rad)
                rpat.add_color_stop_rgba(0.0, sr, sg, sb, spot_a)
                rpat.add_color_stop_rgba(0.5, sr, sg, sb, spot_a * 0.28)
                rpat.add_color_stop_rgba(1.0, sr, sg, sb, 0.0)
                cr.set_source(rpat)
                cr.rectangle(max(0, cx - rad), max(0, cy - rad), rad * 2, rad * 2)
                cr.fill()

        # 3) Korean Pro Broadcast 24-Band 3D Sound Bars + Peak-Hold Caps on all 4 borders
        if self.audio_level > 0.01:
            n_bars = 24
            bar_thick = 7.0
            max_len_lr = 78.0
            max_len_tb = 48.0
            for i in range(n_bars):
                bval = min(1.0, self.bands[i] + self.audio_level * 0.20)
                pval = min(1.0, self.peaks[i] + self.audio_level * 0.20)
                blen = 4.0 + bval * max_len_lr
                plen = 4.0 + pval * max_len_lr
                ty = h * (0.12 + (i / n_bars) * 0.76)
                br, bg, bb = colorsys.hsv_to_rgb((self.hue + i * 0.016) % 1.0, sat, 1.0)
                a = (0.44 + bval * 0.50) * ea
                self._draw_3d_bar(cr, 8.0, ty, blen, bar_thick, br, bg, bb, a)
                self._draw_3d_bar(cr, w - 8.0 - blen, ty, blen, bar_thick, br, bg, bb, a)
                cr.set_source_rgba(1.0, 0.96, 0.98, 0.78 * ea)
                cr.rectangle(8.0 + plen + 2.0, ty, 2.0, bar_thick)
                cr.rectangle(w - 8.0 - plen - 4.0, ty, 2.0, bar_thick)
                cr.fill()

            for i in range(n_bars):
                bval = min(1.0, self.bands[(n_bars - 1) - i] + self.audio_level * 0.20)
                pval = min(1.0, self.peaks[(n_bars - 1) - i] + self.audio_level * 0.20)
                blen = 4.0 + bval * max_len_tb
                plen = 4.0 + pval * max_len_tb
                tx = w * (0.12 + (i / n_bars) * 0.76)
                br, bg, bb = colorsys.hsv_to_rgb((self.hue + 0.14 + i * 0.016) % 1.0, sat, 1.0)
                a = (0.38 + bval * 0.46) * ea
                self._draw_3d_bar(cr, tx, 8.0, bar_thick, blen, br, bg, bb, a)
                self._draw_3d_bar(cr, tx, h - 8.0 - blen, bar_thick, blen, br, bg, bb, a)
                cr.set_source_rgba(1.0, 0.96, 0.98, 0.72 * ea)
                cr.rectangle(tx, 8.0 + plen + 2.0, bar_thick, 2.0)
                cr.rectangle(tx, h - 8.0 - plen - 4.0, bar_thick, 2.0)
                cr.fill()

        # 4) Korean Broadcast Precision Outer Frame + Beat-Synced Crop Marks + Studio Badges
        hud_a = (0.28 + min(0.50, self.audio_level * 0.45 + self.bass_flash * 0.25)) * ea
        cr.set_source_rgba(0.95, 0.96, 1.0, hud_a * 0.45)
        cr.set_line_width(1.0)
        cr.rectangle(10.0, 10.0, w - 20.0, h - 20.0)
        cr.stroke()

        hr, hg, hb = colorsys.hsv_to_rgb(self.hue, sat * 0.75, 1.0)
        brk = 42.0 + self.bass_flash * 16.0
        pad = 10.0
        cr.set_source_rgba(hr, hg, hb, hud_a)
        cr.set_line_width(3.0)
        for cx, cy, sx, sy in ((pad, pad, 1, 1), (w - pad, pad, -1, 1), (pad, h - pad, 1, -1), (w - pad, h - pad, -1, -1)):
            cr.move_to(cx + sx * brk, cy)
            cr.line_to(cx, cy)
            cr.line_to(cx, cy + sy * brk)
        cr.stroke()

        # Top-left minimal "LIVE" broadcast badge + bottom-right 3-band studio meter (BASS / MID / HIGH)
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(10.5)
        cr.set_source_rgba(1.0, 0.28, 0.42, 0.55 + self.bass_flash * 0.42)
        cr.rectangle(22.0, 21.0, 6.0, 6.0)
        cr.fill()
        cr.set_source_rgba(0.96, 0.97, 1.0, 0.50 + self.audio_level * 0.35)
        cr.move_to(32.0, 28.0)
        cr.show_text("LIVE")

        for b_idx, (lbl, val) in enumerate((("B", self.bass_level), ("M", self.mid_level), ("H", self.high_level))):
            bx = w - 96.0
            by = h - 48.0 + b_idx * 11.0
            cr.set_source_rgba(0.90, 0.92, 0.96, 0.45)
            cr.move_to(bx, by + 7.0)
            cr.show_text(lbl)
            cr.set_source_rgba(hr, hg, hb, 0.55 + val * 0.40)
            cr.rectangle(bx + 14.0, by + 1.0, 6.0 + min(1.0, val) * 48.0, 5.0)
            cr.fill()

        # 5) Subtle Border-Only Sparkles
        for x, y, _vx, _vy, sz, p_hue, life, max_life in self.particles:
            frac = life / max_life
            twinkle = 0.55 + 0.45 * math.sin(self.phase * 3.0 + x * 0.05)
            pr, pg, pb = colorsys.hsv_to_rgb(p_hue, sat, 0.95)
            self._draw_sparkle(cr, x, y, sz * 2.0, min(1.0, pr + 0.35), min(1.0, pg + 0.35), min(1.0, pb + 0.35), frac * twinkle * 0.85)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--style", default="all", choices=list(STYLE_CONFIGS.keys()))
    args = parser.parse_args()
    win = GlowBorderWindow(style=args.style)
    win.show_all()
    Gtk.main()
