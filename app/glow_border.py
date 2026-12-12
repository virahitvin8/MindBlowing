#!/usr/bin/env python3
"""MindBlowing Glow Screen — Dark 3D Full-Screen Beat Physics, Evergreen HUD & Word/Line Synced Lyrics."""

import argparse
import colorsys
import json
import math
import random
import re
import shutil
import struct
import subprocess
import threading
import time
import urllib.parse
import urllib.request
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402
import cairo  # noqa: E402


STYLE_CONFIGS = {
    "sleep": {
        "hue_base": 0.68, "hue_span": 0.14, "sat": 0.52, "dark_alpha": 0.34, "flash_gain": 0.0,
        "spot_gain": 0.16, "max_atoms": 55, "speed": 0.55, "size_mul": 0.75, "fps_ms": 40,
    },
    "study": {
        "hue_base": 0.54, "hue_span": 0.16, "sat": 0.55, "dark_alpha": 0.28, "flash_gain": 0.04,
        "spot_gain": 0.22, "max_atoms": 65, "speed": 0.70, "size_mul": 0.80, "fps_ms": 36,
    },
    "chill": {
        "hue_base": 0.78, "hue_span": 0.30, "sat": 0.66, "dark_alpha": 0.38, "flash_gain": 0.22,
        "spot_gain": 0.45, "max_atoms": 95, "speed": 0.90, "size_mul": 0.90, "fps_ms": 33,
    },
    "party": {
        "hue_base": 0.0, "hue_span": 1.0, "sat": 0.85, "dark_alpha": 0.32, "flash_gain": 0.80,
        "spot_gain": 0.90, "max_atoms": 120, "speed": 1.25, "size_mul": 1.00, "fps_ms": 30,
    },
    "all": {
        # Dark Evergreen Futuristic: emerald-cyan + deep violet
        "hue_base": 0.44, "hue_span": 0.36, "sat": 0.68, "dark_alpha": 0.36, "flash_gain": 0.34,
        "spot_gain": 0.55, "max_atoms": 100, "speed": 0.95, "size_mul": 0.90, "fps_ms": 33,
    },
}

LRC_LINE_RE = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]\s*(.*)")
LIVE_CHANNEL_RE = re.compile(r"^(music\s*box\s*(hits|dance|classic|sexy|brazil|polska).*|live\s*tv|iptv.*)$", re.I)


def parse_lrc(lrc_text: str):
    lines = []
    for raw in lrc_text.splitlines():
        m = LRC_LINE_RE.match(raw.strip())
        if m:
            sec = int(m.group(1)) * 60.0 + float(m.group(2))
            txt = re.sub(r"<\d+:\d+(?:\.\d+)?>", "", m.group(3)).strip()
            if txt:
                lines.append((sec, txt))
    lines.sort(key=lambda item: item[0])
    return lines


def fetch_lyrics(query: str):
    """Fetch synced (or plain) lyrics from lrclib.net for real song tracks."""
    clean = re.sub(r"\(.*?\)|\[.*?\]|official\s*(music\s*)?video|lyrics|hd|4k", "", query, flags=re.I).strip()
    if not clean or len(clean) < 3 or LIVE_CHANNEL_RE.match(clean):
        return [], []
    url = "https://lrclib.net/api/search?" + urllib.parse.urlencode({"q": clean})
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "MindBlowing/3.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            items = json.loads(resp.read().decode("utf-8", errors="replace"))
        for item in items:
            synced = item.get("syncedLyrics") or ""
            if synced:
                parsed = parse_lrc(synced)
                if parsed:
                    return parsed, []
        for item in items:
            plain = (item.get("plainLyrics") or "").strip()
            if plain:
                return [], [ln.strip() for ln in plain.splitlines() if ln.strip()]
    except Exception:
        pass
    return [], []


class GlowBorderWindow(Gtk.Window):
    def __init__(self, style: str = "all"):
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

        self.track_title = ""
        self.synced_lyrics = []
        self.plain_lyrics = []
        self.current_lyric = ""
        self.next_lyric = ""
        self.word_progress = 1.0  # 0.0 -> 1.0 across words in current_lyric
        self.lyric_alpha = 0.0

        # Smoothed live Ambilight mirror colors for [left, right, top, bottom] borders
        self.edge_colors = [[0.05, 0.12, 0.14] for _ in range(4)]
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
        threading.Thread(target=self._mpris_lyrics_loop, daemon=True).start()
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

    def _list_mpris_services(self):
        try:
            out = subprocess.check_output(
                [
                    "dbus-send", "--session", "--dest=org.freedesktop.DBus",
                    "--type=method_call", "--print-reply",
                    "/org/freedesktop/DBus", "org.freedesktop.DBus.ListNames",
                ],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=1.5,
            )
            services = re.findall(r'"(org\.mpris\.MediaPlayer2\.[^"]+)"', out)
            services.sort(key=lambda s: (0 if "vlc" in s else 1, s))
            return services
        except Exception:
            return ["org.mpris.MediaPlayer2.vlc"]

    def _query_mpris_player(self, dest: str):
        try:
            meta = subprocess.check_output(
                [
                    "dbus-send", "--print-reply", f"--dest={dest}",
                    "/org/mpris/MediaPlayer2",
                    "org.freedesktop.DBus.Properties.Get",
                    "string:org.mpris.MediaPlayer2.Player", "string:Metadata",
                ],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=1.2,
            )
            pos_out = subprocess.check_output(
                [
                    "dbus-send", "--print-reply", f"--dest={dest}",
                    "/org/mpris/MediaPlayer2",
                    "org.freedesktop.DBus.Properties.Get",
                    "string:org.mpris.MediaPlayer2.Player", "string:Position",
                ],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=1.2,
            )
        except Exception:
            return None, None, 0.0

        m_now = re.search(r'"vlc:nowPlaying"\s+variant\s+string\s+"([^"]+)"', meta)
        m_title = re.search(r'"xesam:title"\s+variant\s+string\s+"([^"]+)"', meta)
        m_artist = re.search(r'"xesam:artist"\s+variant\s+array\s+\[\s*string\s+"([^"]+)"', meta)
        m_pos = re.search(r"int64\s+(\d+)", pos_out)

        title = (m_now.group(1) if m_now else (m_title.group(1) if m_title else "")).strip()
        artist = m_artist.group(1).strip() if m_artist else ""
        pos_sec = int(m_pos.group(1)) / 1_000_000.0 if m_pos else 0.0
        return title, artist, pos_sec

    def _mpris_lyrics_loop(self):
        if not shutil.which("dbus-send"):
            return
        last_query = ""
        plain_idx = 0
        last_plain_step = time.time()

        while not self._stop:
            title = ""
            artist = ""
            pos_sec = 0.0
            for svc in self._list_mpris_services():
                t, a, p = self._query_mpris_player(svc)
                if t:
                    title, artist, pos_sec = t, a, p
                    break

            query = f"{artist} {title}".strip() if artist and artist.lower() not in title.lower() else title
            if query and query != last_query:
                last_query = query
                self.track_title = query
                self.synced_lyrics, self.plain_lyrics = fetch_lyrics(query)
                plain_idx = 0
                last_plain_step = time.time()
                if not self.synced_lyrics and not self.plain_lyrics:
                    self.current_lyric = f"♪  {query}"
                    self.next_lyric = ""
                    self.word_progress = 1.0
                    self.lyric_alpha = 1.0

            if self.synced_lyrics:
                cur_line = ""
                nxt_line = ""
                cur_ts = 0.0
                nxt_ts = 0.0
                for idx, (ts, txt) in enumerate(self.synced_lyrics):
                    if ts <= pos_sec + 0.30:
                        cur_line = txt
                        cur_ts = ts
                        if idx + 1 < len(self.synced_lyrics):
                            nxt_ts, nxt_line = self.synced_lyrics[idx + 1]
                        else:
                            nxt_ts, nxt_line = cur_ts + 4.0, ""
                    else:
                        break
                if cur_line:
                    dur = max(0.8, nxt_ts - cur_ts)
                    self.word_progress = max(0.0, min(1.0, (pos_sec + 0.30 - cur_ts) / dur))
                    if cur_line != self.current_lyric:
                        self.current_lyric = cur_line
                        self.next_lyric = nxt_line
                        self.lyric_alpha = 1.0
                        self._spawn_lyric_dust()
            elif self.plain_lyrics:
                now = time.time()
                elapsed = now - last_plain_step
                self.word_progress = max(0.0, min(1.0, elapsed / 4.0))
                if elapsed >= 4.0 or not self.current_lyric:
                    last_plain_step = now
                    self.current_lyric = self.plain_lyrics[plain_idx % len(self.plain_lyrics)]
                    self.next_lyric = self.plain_lyrics[(plain_idx + 1) % len(self.plain_lyrics)]
                    plain_idx += 1
                    self.lyric_alpha = 1.0
                    self._spawn_lyric_dust()

            for _ in range(3):
                if self._stop:
                    return
                time.sleep(0.08)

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
                    self.audio_level = self.audio_level * 0.36 + target * 0.64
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

        self._mirror_tick += 1
        if self._mirror_tick >= 3:
            self._mirror_tick = 0
            self._sample_video_borders()

        self.bass_flash *= 0.78
        if not self.synced_lyrics and not self.plain_lyrics and self.lyric_alpha > 0.0:
            self.lyric_alpha = max(0.0, self.lyric_alpha - 0.006)
            if 0.0 < self.lyric_alpha < 0.4 and random.random() < 0.6:
                self._spawn_lyric_dust()

        if self.audio_level > 0.012:
            spd = self.cfg["speed"]
            self.hue = (self.hue + (0.002 + self.audio_level * 0.018) * spd) % 1.0
            self.phase = (self.phase + (0.045 + self.audio_level * 0.22) * spd) % (math.tau * 8)
            self.avg_level = self.avg_level * 0.88 + self.audio_level * 0.12
            beat = self.audio_level > max(0.065, self.avg_level * 1.20)
            if beat:
                self.bass_flash = min(1.0, self.bass_flash + 0.58 + self.audio_level * 0.42)
            self._spawn_sparkles(beat)

        had_visuals = bool(self.particles or self.dust or self.lyric_alpha > 0.02 or self.bass_flash > 0.02)
        self._step_physics()

        if self.particles or self.dust or self.lyric_alpha > 0.02 or self.bass_flash > 0.02:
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

    def _spawn_lyric_dust(self):
        alloc = self.get_allocation()
        w, h = max(1, alloc.width), max(1, alloc.height)
        for _ in range(7):
            if len(self.dust) >= 220:
                break
            cx = w * 0.5 + random.uniform(-240.0, 240.0)
            cy = h - 92.0 + random.uniform(-16.0, 16.0)
            self.dust.append([
                cx, cy,
                random.uniform(1.5, 4.5), random.uniform(-1.5, 0.8),
                random.uniform(1.0, 2.2), self._pick_hue(),
                24.0, 24.0,
            ])

    def _spawn_sparkles(self, beat: bool):
        alloc = self.get_allocation()
        w, h = max(1, alloc.width), max(1, alloc.height)
        if len(self.particles) > self.cfg["max_atoms"]:
            return
        count = int((5 + self.audio_level * 10) * self.cfg["speed"]) if beat else int(1 + self.audio_level * 3)
        for _ in range(max(1, count)):
            # Cover whole screen on beats + edge drift for continuous 3D depth
            if beat or random.random() < 0.55:
                x = random.uniform(20.0, w - 20.0)
                y = random.uniform(20.0, h - 20.0)
                ang = random.uniform(0.0, math.tau)
                spd = (1.8 + self.audio_level * 6.5) * self.cfg["speed"]
                vx, vy = math.cos(ang) * spd, math.sin(ang) * spd
            else:
                edge = random.randint(0, 3)
                pos = random.random()
                spd = (2.8 + self.audio_level * 8.5) * self.cfg["speed"]
                tang = random.uniform(-1.0, 1.0) * 3.0
                if edge == 0:
                    x, y, vx, vy = pos * w, 4.0, tang, spd
                elif edge == 1:
                    x, y, vx, vy = w - 4.0, pos * h, -spd, tang
                elif edge == 2:
                    x, y, vx, vy = pos * w, h - 4.0, tang, -spd
                else:
                    x, y, vx, vy = 4.0, pos * h, spd, tang
            z = random.uniform(0.35, 1.75)
            vz = random.uniform(-0.018, 0.018)
            sz = random.uniform(1.0, 2.4) * self.cfg["size_mul"] * (1.20 if beat else 0.90)
            life = random.uniform(42.0, 80.0)
            self.particles.append([x, y, z, vx, vy, vz, sz, self._pick_hue(), life, life])

    def _step_physics(self):
        n = len(self.particles)
        interact_r2 = 110.0 * 110.0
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
                    if d < 32.0:
                        f = (32.0 - d) * 0.042
                        pi[3] -= nx * f
                        pi[4] -= ny * f
                        pj[3] += nx * f
                        pj[4] += ny * f
                    else:
                        f = 0.055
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
            p[2] = max(0.30, min(1.80, p[2] + p[5]))
            p[8] -= 1.0
            if p[8] > 0:
                if p[8] < 12.0 and len(self.dust) < 220 and random.random() < 0.45:
                    self.dust.append([
                        p[0], p[1],
                        p[3] * 0.7 + random.uniform(-1.5, 2.5),
                        p[4] * 0.7 + random.uniform(-1.5, 1.5),
                        max(0.8, p[6] * 0.5), p[7], 20.0, 20.0,
                    ])
                alive_p.append(p)
        self.particles = alive_p

        alive_d = []
        for d in self.dust:
            d[2] += math.sin(self.phase + d[1] * 0.02) * 0.16 + 0.12
            d[3] += math.cos(self.phase + d[0] * 0.02) * 0.12 - 0.08
            d[0] += d[2]
            d[1] += d[3]
            d[2] *= 0.96
            d[3] *= 0.96
            d[6] -= 1.0
            if d[6] > 0:
                alive_d.append(d)
        self.dust = alive_d

    def _sample_video_borders(self):
        """Sample live colors from the inner video area to mirror onto screen borders."""
        try:
            root = Gdk.get_default_root_window()
            if root is None:
                return
            alloc = self.get_allocation()
            w, h = max(320, alloc.width), max(240, alloc.height)
            # Sample inside the central video region (avoids outer black bars)
            regions = [
                (int(w * 0.24), int(h * 0.35), 24, 48),   # left of video
                (int(w * 0.74), int(h * 0.35), 24, 48),   # right of video
                (int(w * 0.45), int(h * 0.12), 48, 24),   # top of video
                (int(w * 0.45), int(h * 0.84), 48, 24),   # bottom of video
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
                    tr = (r_sum / cnt) / 255.0
                    tg = (g_sum / cnt) / 255.0
                    tb = (b_sum / cnt) / 255.0
                    cur = self.edge_colors[idx]
                    cur[0] = cur[0] * 0.68 + tr * 0.32
                    cur[1] = cur[1] * 0.68 + tg * 0.32
                    cur[2] = cur[2] * 0.68 + tb * 0.32
        except Exception:
            pass

    def _draw_sparkle(self, cr: cairo.Context, x: float, y: float, arm: float, r: float, g: float, b: float, alpha: float):
        cr.set_source_rgba(r, g, b, alpha)
        cr.set_line_width(max(0.7, arm * 0.22))
        cr.move_to(x - arm, y)
        cr.line_to(x + arm, y)
        cr.move_to(x, y - arm)
        cr.line_to(x, y + arm)
        cr.stroke()

        diag = arm * 0.48
        cr.set_line_width(max(0.5, arm * 0.14))
        cr.move_to(x - diag, y - diag)
        cr.line_to(x + diag, y + diag)
        cr.move_to(x - diag, y + diag)
        cr.line_to(x + diag, y - diag)
        cr.stroke()

    def on_draw(self, _widget, cr: cairo.Context):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()

        if not (self.particles or self.dust or self.lyric_alpha > 0.02 or self.bass_flash > 0.02):
            return

        alloc = self.get_allocation()
        w, h = max(1, alloc.width), max(1, alloc.height)
        sat = self.cfg.get("sat", 0.68)
        cr.set_operator(cairo.OPERATOR_OVER)

        # Live Video Border Mirror (Ambilight gradient filling outer borders around center video)
        mirror_a = min(0.68, 0.34 + self.audio_level * 0.25 + self.bass_flash * 0.14)
        bw = w * 0.24
        bh = h * 0.16
        # Left border mirror
        lr, lg, lb = self.edge_colors[0]
        pat_l = cairo.LinearGradient(0, 0, bw, 0)
        pat_l.add_color_stop_rgba(0.0, lr, lg, lb, mirror_a)
        pat_l.add_color_stop_rgba(1.0, lr, lg, lb, 0.0)
        cr.set_source(pat_l)
        cr.rectangle(0, 0, bw, h)
        cr.fill()
        # Right border mirror
        rr, rg, rb = self.edge_colors[1]
        pat_r = cairo.LinearGradient(w, 0, w - bw, 0)
        pat_r.add_color_stop_rgba(0.0, rr, rg, rb, mirror_a)
        pat_r.add_color_stop_rgba(1.0, rr, rg, rb, 0.0)
        cr.set_source(pat_r)
        cr.rectangle(w - bw, 0, bw, h)
        cr.fill()
        # Top border mirror
        tr_c, tg_c, tb_c = self.edge_colors[2]
        pat_t = cairo.LinearGradient(0, 0, 0, bh)
        pat_t.add_color_stop_rgba(0.0, tr_c, tg_c, tb_c, mirror_a * 0.75)
        pat_t.add_color_stop_rgba(1.0, tr_c, tg_c, tb_c, 0.0)
        cr.set_source(pat_t)
        cr.rectangle(0, 0, w, bh)
        cr.fill()
        # Bottom border mirror
        br, bg, bb = self.edge_colors[3]
        pat_b = cairo.LinearGradient(0, h, 0, h - bh)
        pat_b.add_color_stop_rgba(0.0, br, bg, bb, mirror_a * 0.75)
        pat_b.add_color_stop_rgba(1.0, br, bg, bb, 0.0)
        cr.set_source(pat_b)
        cr.rectangle(0, h - bh, w, bh)
        cr.fill()

        # Dark moody beat-reactive full-screen depth wash
        dark_a = self.cfg.get("dark_alpha", 0.34) * (0.45 + 0.55 * min(1.0, self.audio_level + self.bass_flash * 0.6))
        if dark_a > 0.02:
            cr.set_source_rgba(0.01, 0.015, 0.03, dark_a)
            cr.rectangle(0, 0, w, h)
            cr.fill()

        # Soft Blunt Diffused Focus Lights & Beat Edge Glow (RadialGradient — zero sharp edges)
        if self.bass_flash > 0.02 or self.audio_level > 0.02:
            fr, fg, fb = colorsys.hsv_to_rgb(self.hue, sat, 0.95)
            flash_a = self.bass_flash * 0.18 * self.cfg["flash_gain"]
            if flash_a > 0.005:
                # Soft feathered inner-border glow instead of a hard rectangle
                gw = min(w, h) * (0.08 + self.bass_flash * 0.06)
                for x0, y0, x1, y1, rx, ry, rw, rh in (
                    (0, 0, gw, 0, 0, 0, gw, h),
                    (w, 0, w - gw, 0, w - gw, 0, gw, h),
                    (0, 0, 0, gw, 0, 0, w, gw),
                    (0, h, 0, h - gw, 0, h - gw, w, gw),
                ):
                    gpat = cairo.LinearGradient(x0, y0, x1, y1)
                    gpat.add_color_stop_rgba(0.0, fr, fg, fb, flash_a)
                    gpat.add_color_stop_rgba(1.0, fr, fg, fb, 0.0)
                    cr.set_source(gpat)
                    cr.rectangle(rx, ry, rw, rh)
                    cr.fill()

            spot_a = (0.06 + self.bass_flash * 0.20 + self.audio_level * 0.10) * self.cfg["spot_gain"]
            if spot_a > 0.005:
                rad = max(w, h) * (0.34 + self.bass_flash * 0.18)
                for idx, (cx, cy) in enumerate(((0, 0), (w, 0), (0, h), (w, h))):
                    sr, sg, sb = colorsys.hsv_to_rgb((self.hue + idx * 0.12) % 1.0, sat, 0.98)
                    rpat = cairo.RadialGradient(cx, cy, 4.0, cx, cy, rad)
                    rpat.add_color_stop_rgba(0.0, sr, sg, sb, spot_a)
                    rpat.add_color_stop_rgba(0.45, sr, sg, sb, spot_a * 0.35)
                    rpat.add_color_stop_rgba(1.0, sr, sg, sb, 0.0)
                    cr.set_source(rpat)
                    cr.rectangle(max(0, cx - rad), max(0, cy - rad), rad * 2, rad * 2)
                    cr.fill()

        # Evergreen Futuristic Corner Brackets & Side Spectrum Ticks
        hr, hg, hb = colorsys.hsv_to_rgb(self.hue, sat * 0.85, 1.0)
        hud_a = 0.22 + min(0.55, self.audio_level * 0.65 + self.bass_flash * 0.25)
        brk = 34.0 + self.bass_flash * 14.0
        pad = 16.0
        cr.set_source_rgba(hr, hg, hb, hud_a)
        cr.set_line_width(1.6 + self.bass_flash * 1.2)
        for cx, cy, sx, sy in ((pad, pad, 1, 1), (w - pad, pad, -1, 1), (pad, h - pad, 1, -1), (w - pad, h - pad, -1, -1)):
            cr.move_to(cx + sx * brk, cy)
            cr.line_to(cx, cy)
            cr.line_to(cx, cy + sy * brk)
        cr.stroke()

        if self.audio_level > 0.015:
            cr.set_line_width(1.4)
            for idx in range(12):
                ty = h * (0.20 + idx * 0.055)
                wave = 0.35 + 0.65 * abs(math.sin(self.phase * 1.8 + idx * 0.55))
                tick_len = 6.0 + self.audio_level * 26.0 * wave
                tr, tg, tb = colorsys.hsv_to_rgb((self.hue + idx * 0.025) % 1.0, sat, 1.0)
                cr.set_source_rgba(tr, tg, tb, 0.25 + self.audio_level * 0.50)
                cr.move_to(6.0, ty)
                cr.line_to(6.0 + tick_len, ty)
                cr.move_to(w - 6.0, ty)
                cr.line_to(w - 6.0 - tick_len, ty)
                cr.stroke()

        # 3D Constellation energy filaments across the whole screen
        n = len(self.particles)
        link_r2 = 110.0 * 110.0
        cr.set_line_width(0.95)
        for i in range(n):
            pi = self.particles[i]
            for j in range(i + 1, n):
                pj = self.particles[j]
                dx = pj[0] - pi[0]
                dy = pj[1] - pi[1]
                d2 = dx * dx + dy * dy
                if d2 < link_r2:
                    strength = (1.0 - d2 / link_r2) * min(pi[8] / pi[9], pj[8] / pj[9])
                    lr, lg, lb = colorsys.hsv_to_rgb(pi[7], sat, 0.95)
                    cr.set_source_rgba(lr, lg, lb, strength * 0.32)
                    cr.move_to(pi[0], pi[1])
                    cr.line_to(pj[0], pj[1])
                    cr.stroke()

        # 3D Physics Light Blooms (soft diffused glows) + Moody Sparkles
        for idx, (x, y, z, _vx, _vy, _vz, sz, p_hue, life, max_life) in enumerate(self.particles):
            frac = life / max_life
            twinkle = 0.55 + 0.45 * math.sin(self.phase * 3.1 + x * 0.04 + y * 0.03)
            alpha = min(1.0, frac * 1.1) * twinkle * (0.55 + 0.40 * min(1.2, z))
            pr, pg, pb = colorsys.hsv_to_rgb(p_hue, sat, 0.95)

            # Soft diffused physics light bloom on every 3rd particle (no hard circle edge)
            if idx % 3 == 0:
                bloom_r = max(12.0, sz * z * 10.0)
                bpat = cairo.RadialGradient(x, y, 0.5, x, y, bloom_r)
                bpat.add_color_stop_rgba(0.0, pr, pg, pb, alpha * 0.24)
                bpat.add_color_stop_rgba(1.0, pr, pg, pb, 0.0)
                cr.set_source(bpat)
                cr.rectangle(x - bloom_r, y - bloom_r, bloom_r * 2, bloom_r * 2)
                cr.fill()

            self._draw_sparkle(
                cr, x, y, sz * z * 2.4,
                min(1.0, pr + 0.30), min(1.0, pg + 0.30), min(1.0, pb + 0.30), alpha * 0.92,
            )

        # Wind-of-dust twinkling micro-sparkles
        for dx, dy, _dvx, _dvy, dsz, d_hue, life, max_life in self.dust:
            frac = life / max_life
            tw = 0.5 + 0.5 * math.sin(self.phase * 4.0 + dx * 0.07)
            dr, dg, db = colorsys.hsv_to_rgb(d_hue, sat, 0.95)
            self._draw_sparkle(cr, dx, dy, max(1.2, dsz * 1.8), dr, dg, db, frac * tw * 0.80)

        # Auto Word-by-Word / Line-by-Line Synced Lyrics HUD
        if self.lyric_alpha > 0.02 and self.current_lyric:
            la = min(1.0, self.lyric_alpha)
            tr, tg, tb = colorsys.hsv_to_rgb(self.hue, sat * 0.80, 1.0)
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(24.0)
            ext = cr.text_extents(self.current_lyric)
            tx = (w - ext.width) * 0.5
            ty = h - 92.0

            wing = 28.0 + self.audio_level * 24.0
            cr.set_line_width(1.4)
            cr.set_source_rgba(tr, tg, tb, la * 0.55)
            cr.move_to(tx - 16.0 - wing, ty - 7.0)
            cr.line_to(tx - 14.0, ty - 7.0)
            cr.move_to(tx + ext.width + 14.0, ty - 7.0)
            cr.line_to(tx + ext.width + 16.0 + wing, ty - 7.0)
            cr.stroke()

            words = self.current_lyric.split(" ")
            active_count = max(1, int(math.ceil(len(words) * self.word_progress)))
            cur_x = tx
            space_w = cr.text_extents(" ").x_advance
            for idx, word in enumerate(words):
                cr.set_source_rgba(0.0, 0.0, 0.0, la * 0.65)
                cr.move_to(cur_x + 2, ty + 2)
                cr.show_text(word)
                if idx < active_count:
                    cr.set_source_rgba(min(1.0, tr + 0.45), min(1.0, tg + 0.45), min(1.0, tb + 0.45), la * 0.98)
                else:
                    cr.set_source_rgba(0.75, 0.78, 0.85, la * 0.45)
                cr.move_to(cur_x, ty)
                cr.show_text(word)
                cur_x += cr.text_extents(word).x_advance + space_w

            if self.next_lyric:
                cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
                cr.set_font_size(16.0)
                ext2 = cr.text_extents(self.next_lyric)
                tx2 = (w - ext2.width) * 0.5
                ty2 = h - 62.0
                cr.set_source_rgba(0.0, 0.0, 0.0, la * 0.45)
                cr.move_to(tx2 + 1.5, ty2 + 1.5)
                cr.show_text(self.next_lyric)
                cr.set_source_rgba(0.85, 0.85, 0.92, la * 0.55)
                cr.move_to(tx2, ty2)
                cr.show_text(self.next_lyric)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--style", default="all", choices=list(STYLE_CONFIGS.keys()))
    args = parser.parse_args()
    win = GlowBorderWindow(style=args.style)
    win.show_all()
    Gtk.main()
