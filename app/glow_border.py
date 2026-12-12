#!/usr/bin/env python3
"""MindBlowing Glow Screen — Clean Professional Border-Only Ambilight, Blunt Beat Glows, Edge Sparkles & Synced Lyrics."""

import argparse
import collections
import colorsys
import json
import math
import os
import random
import re
import shutil
import struct
import subprocess
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import wave
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402
import cairo  # noqa: E402


STYLE_CONFIGS = {
    "sleep": {
        "hue_base": 0.65, "hue_span": 0.12, "sat": 0.48, "flash_gain": 0.0, "spot_gain": 0.14,
        "max_atoms": 28, "speed": 0.45, "fps_ms": 40,
    },
    "study": {
        "hue_base": 0.54, "hue_span": 0.14, "sat": 0.52, "flash_gain": 0.04, "spot_gain": 0.22,
        "max_atoms": 34, "speed": 0.55, "fps_ms": 36,
    },
    "chill": {
        "hue_base": 0.74, "hue_span": 0.24, "sat": 0.60, "flash_gain": 0.16, "spot_gain": 0.36,
        "max_atoms": 46, "speed": 0.70, "fps_ms": 33,
    },
    "party": {
        "hue_base": 0.0, "hue_span": 1.0, "sat": 0.78, "flash_gain": 0.55, "spot_gain": 0.65,
        "max_atoms": 60, "speed": 0.95, "fps_ms": 30,
    },
    "all": {
        # Luxury + Gen-Z: champagne gold, electric rose, cyan & emerald
        "hue_base": 0.84, "hue_span": 0.44, "sat": 0.72, "flash_gain": 0.30, "spot_gain": 0.48,
        "max_atoms": 56, "speed": 0.80, "fps_ms": 33,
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
        self.particles = []   # border-only sparkles: [x, y, vx, vy, size, hue, life, max_life]

        self.track_title = ""
        self.synced_lyrics = []
        self.plain_lyrics = []
        self.current_lyric = ""
        self.next_lyric = ""
        self.word_progress = 1.0
        self.lyric_alpha = 0.0
        self._pcm_ring = collections.deque(maxlen=160)  # ~5.1s @ 16kHz mono s16le
        self._shazam_offset = 0.0
        self._shazam_ts = 0.0
        self._shazam_active = False

        self.edge_colors = [[0.04, 0.10, 0.12] for _ in range(4)]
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
        threading.Thread(target=self._songrec_loop, daemon=True).start()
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
            is_live_tv = bool(not query or LIVE_CHANNEL_RE.match(query))
            if query and query != last_query and not is_live_tv:
                last_query = query
                self._shazam_active = False
                self.track_title = query
                self.synced_lyrics, self.plain_lyrics = fetch_lyrics(query)
                plain_idx = 0
                last_plain_step = time.time()
                if not self.synced_lyrics and not self.plain_lyrics:
                    self.current_lyric = ""
                    self.next_lyric = ""
                    self.word_progress = 1.0
                    self.lyric_alpha = 0.0

            effective_pos = (self._shazam_offset + (time.time() - self._shazam_ts)) if self._shazam_active else pos_sec

            if self.synced_lyrics:
                cur_line = ""
                nxt_line = ""
                cur_ts = 0.0
                nxt_ts = 0.0
                for idx, (ts, txt) in enumerate(self.synced_lyrics):
                    if ts <= effective_pos + 0.30:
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
                    self.word_progress = max(0.0, min(1.0, (effective_pos + 0.30 - cur_ts) / dur))
                    if cur_line != self.current_lyric:
                        self.current_lyric = cur_line
                        self.next_lyric = nxt_line
                        self.lyric_alpha = 1.0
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

            for _ in range(3):
                if self._stop:
                    return
                time.sleep(0.08)

    def _songrec_loop(self):
        """Recognize live TV / untagged audio via SongRec (Shazam) and sync lyrics."""
        if not shutil.which("flatpak"):
            return
        last_recognized = ""
        while not self._stop:
            for _ in range(100):
                if self._stop:
                    return
                time.sleep(0.1)
            # Only run Shazam when audio is playing and MPRIS has no real song title
            if self.audio_level < 0.02 or len(self._pcm_ring) < 80:
                continue
            if self.track_title and not LIVE_CHANNEL_RE.match(self.track_title) and (self.synced_lyrics or self.plain_lyrics):
                continue
            tmp_path = ""
            try:
                pcm_bytes = b"".join(list(self._pcm_ring))
                fd, tmp_path = tempfile.mkstemp(prefix="mb_clip_", suffix=".wav", dir="/tmp")
                os.close(fd)
                with wave.open(tmp_path, "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(16000)
                    wf.writeframes(pcm_bytes)
                rec_done = time.time()
                out = subprocess.check_output(
                    ["flatpak", "run", "--filesystem=/tmp", "re.fossplant.songrec", "audio-file-to-recognized-song", tmp_path],
                    stderr=subprocess.DEVNULL,
                    text=True,
                    timeout=12,
                )
                data = json.loads(out)
                track = data.get("track") or {}
                s_title = (track.get("title") or "").strip()
                s_artist = (track.get("subtitle") or "").strip()
                if s_title:
                    song_q = f"{s_artist} {s_title}".strip()
                    matches = data.get("matches") or []
                    offset = float(matches[0].get("offset", 0.0)) if matches else 0.0
                    self._shazam_offset = offset + 2.5
                    self._shazam_ts = rec_done
                    self._shazam_active = True
                    if song_q != last_recognized:
                        last_recognized = song_q
                        synced, plain = fetch_lyrics(song_q)
                        self.synced_lyrics = synced
                        self.plain_lyrics = plain
                        if not synced and not plain:
                            self.current_lyric = f"♪  {s_artist} — {s_title}" if s_artist else f"♪  {s_title}"
                            self.next_lyric = ""
                            self.lyric_alpha = 1.0
            except Exception:
                pass
            finally:
                if tmp_path and os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except Exception:
                        pass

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
                self._pcm_ring.append(data)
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
                    r_v = min(1.0, ((r_sum / cnt) / 255.0) * 1.28)
                    g_v = min(1.0, ((g_sum / cnt) / 255.0) * 1.28)
                    b_v = min(1.0, ((b_sum / cnt) / 255.0) * 1.28)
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
        if self.audio_level > 0.012:
            spd = self.cfg["speed"]
            self.hue = (self.hue + (0.0015 + self.audio_level * 0.014) * spd) % 1.0
            self.phase = (self.phase + (0.04 + self.audio_level * 0.18) * spd) % (math.tau * 8)
            self.avg_level = self.avg_level * 0.88 + self.audio_level * 0.12
            beat = self.audio_level > max(0.065, self.avg_level * 1.20)
            if beat:
                self.bass_flash = min(1.0, self.bass_flash + 0.55 + self.audio_level * 0.40)
            self._spawn_border_sparkles(beat)

        had_visuals = bool(self.particles or self.lyric_alpha > 0.02 or self.bass_flash > 0.02)
        self._step_border_sparkles()

        if self.particles or self.lyric_alpha > 0.02 or self.bass_flash > 0.02 or self.audio_level > 0.01:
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
        """Spawn subtle sparkles strictly in the outer screen border (never in the center video)."""
        alloc = self.get_allocation()
        w, h = max(320, alloc.width), max(240, alloc.height)
        if len(self.particles) > self.cfg["max_atoms"]:
            return
        border_w = min(110.0, w * 0.08)
        border_h = min(64.0, h * 0.06)
        count = int(2 + self.audio_level * 4) if beat else 1
        for _ in range(count):
            edge = random.randint(0, 3)
            if edge == 0:  # top border strip
                x = random.uniform(12.0, w - 12.0)
                y = random.uniform(4.0, border_h)
                vx, vy = random.uniform(-0.8, 0.8), random.uniform(-0.4, 0.3)
            elif edge == 1:  # bottom border strip
                x = random.uniform(12.0, w - 12.0)
                y = random.uniform(h - border_h, h - 4.0)
                vx, vy = random.uniform(-0.8, 0.8), random.uniform(-0.3, 0.4)
            elif edge == 2:  # left border strip
                x = random.uniform(4.0, border_w)
                y = random.uniform(12.0, h - 12.0)
                vx, vy = random.uniform(-0.4, 0.3), random.uniform(-0.8, 0.8)
            else:  # right border strip
                x = random.uniform(w - border_w, w - 4.0)
                y = random.uniform(12.0, h - 12.0)
                vx, vy = random.uniform(-0.3, 0.4), random.uniform(-0.8, 0.8)
            sz = random.uniform(1.0, 2.0) * (1.15 if beat else 0.90)
            life = random.uniform(26.0, 48.0)
            self.particles.append([x, y, vx, vy, sz, self._pick_hue(), life, life])

    def _step_border_sparkles(self):
        alloc = self.get_allocation()
        w, h = max(320, alloc.width), max(240, alloc.height)
        border_w = min(120.0, w * 0.09)
        border_h = min(70.0, h * 0.07)
        alive = []
        for p in self.particles:
            p[0] += p[2]
            p[1] += p[3]
            p[2] *= 0.96
            p[3] *= 0.96
            p[6] -= 1.0
            in_border = (p[0] < border_w or p[0] > w - border_w or p[1] < border_h or p[1] > h - border_h)
            if p[6] > 0 and in_border:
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

    def on_draw(self, _widget, cr: cairo.Context):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()

        if not (self.particles or self.lyric_alpha > 0.02 or self.bass_flash > 0.02 or self.audio_level > 0.01):
            return

        alloc = self.get_allocation()
        w, h = max(1, alloc.width), max(1, alloc.height)
        sat = self.cfg.get("sat", 0.60)
        cr.set_operator(cairo.OPERATOR_OVER)

        # 1) Live Video Border Mirror (Ambilight along outer edges — center stays 100% clear)
        mirror_a = min(0.62, 0.30 + self.audio_level * 0.24 + self.bass_flash * 0.12)
        bw = w * 0.22
        bh = h * 0.14
        lr, lg, lb = self.edge_colors[0]
        pat_l = cairo.LinearGradient(0, 0, bw, 0)
        pat_l.add_color_stop_rgba(0.0, lr, lg, lb, mirror_a)
        pat_l.add_color_stop_rgba(1.0, lr, lg, lb, 0.0)
        cr.set_source(pat_l)
        cr.rectangle(0, 0, bw, h)
        cr.fill()

        rr, rg, rb = self.edge_colors[1]
        pat_r = cairo.LinearGradient(w, 0, w - bw, 0)
        pat_r.add_color_stop_rgba(0.0, rr, rg, rb, mirror_a)
        pat_r.add_color_stop_rgba(1.0, rr, rg, rb, 0.0)
        cr.set_source(pat_r)
        cr.rectangle(w - bw, 0, bw, h)
        cr.fill()

        tr_c, tg_c, tb_c = self.edge_colors[2]
        pat_t = cairo.LinearGradient(0, 0, 0, bh)
        pat_t.add_color_stop_rgba(0.0, tr_c, tg_c, tb_c, mirror_a * 0.72)
        pat_t.add_color_stop_rgba(1.0, tr_c, tg_c, tb_c, 0.0)
        cr.set_source(pat_t)
        cr.rectangle(0, 0, w, bh)
        cr.fill()

        br, bg, bb = self.edge_colors[3]
        pat_b = cairo.LinearGradient(0, h, 0, h - bh)
        pat_b.add_color_stop_rgba(0.0, br, bg, bb, mirror_a * 0.72)
        pat_b.add_color_stop_rgba(1.0, br, bg, bb, 0.0)
        cr.set_source(pat_b)
        cr.rectangle(0, h - bh, w, bh)
        cr.fill()

        # 2) Soft Blunt Beat-Reactive Edge Glow & Corner Focus Lights (outer borders only)
        if self.bass_flash > 0.02 or self.audio_level > 0.02:
            fr, fg, fb = colorsys.hsv_to_rgb(self.hue, sat, 0.95)
            flash_a = self.bass_flash * 0.16 * self.cfg["flash_gain"]
            if flash_a > 0.005:
                gw = min(w, h) * (0.06 + self.bass_flash * 0.04)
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

            spot_a = (0.05 + self.bass_flash * 0.16 + self.audio_level * 0.08) * self.cfg["spot_gain"]
            if spot_a > 0.005:
                rad = min(w, h) * (0.28 + self.bass_flash * 0.12)
                for idx, (cx, cy) in enumerate(((0, 0), (w, 0), (0, h), (w, h))):
                    sr, sg, sb = colorsys.hsv_to_rgb((self.hue + idx * 0.08) % 1.0, sat, 0.95)
                    rpat = cairo.RadialGradient(cx, cy, 2.0, cx, cy, rad)
                    rpat.add_color_stop_rgba(0.0, sr, sg, sb, spot_a)
                    rpat.add_color_stop_rgba(0.5, sr, sg, sb, spot_a * 0.30)
                    rpat.add_color_stop_rgba(1.0, sr, sg, sb, 0.0)
                    cr.set_source(rpat)
                    cr.rectangle(max(0, cx - rad), max(0, cy - rad), rad * 2, rad * 2)
                    cr.fill()

        # 3) Luxury Double-Line Frame + Diamond Corner Accents + Gen-Z Side Equalizer
        hr, hg, hb = colorsys.hsv_to_rgb(self.hue, sat * 0.85, 1.0)
        gr, gg, gb = (0.96, 0.82, 0.48)  # Champagne gold accent
        hud_a = 0.28 + min(0.55, self.audio_level * 0.55 + self.bass_flash * 0.25)
        brk = 34.0 + self.bass_flash * 12.0
        pad = 12.0
        cr.set_source_rgba(hr, hg, hb, hud_a)
        cr.set_line_width(1.8)
        for cx, cy, sx, sy in ((pad, pad, 1, 1), (w - pad, pad, -1, 1), (pad, h - pad, 1, -1), (w - pad, h - pad, -1, -1)):
            cr.move_to(cx + sx * brk, cy)
            cr.line_to(cx, cy)
            cr.line_to(cx, cy + sy * brk)
        cr.stroke()

        # Inner champagne-gold luxury hairline + corner diamond glints
        pad2 = 18.0
        brk2 = 18.0 + self.bass_flash * 6.0
        cr.set_source_rgba(gr, gg, gb, hud_a * 0.72)
        cr.set_line_width(1.0)
        for cx, cy, sx, sy in ((pad2, pad2, 1, 1), (w - pad2, pad2, -1, 1), (pad2, h - pad2, 1, -1), (w - pad2, h - pad2, -1, -1)):
            cr.move_to(cx + sx * brk2, cy)
            cr.line_to(cx, cy)
            cr.line_to(cx, cy + sy * brk2)
        cr.stroke()

        if self.audio_level > 0.015:
            cr.set_line_width(1.8)
            for idx in range(14):
                ty = h * (0.18 + idx * 0.048)
                wave = 0.30 + 0.70 * abs(math.sin(self.phase * 1.8 + idx * 0.52))
                tick_len = 6.0 + self.audio_level * 28.0 * wave
                tr, tg, tb = colorsys.hsv_to_rgb((self.hue + idx * 0.03) % 1.0, sat, 1.0)
                cr.set_source_rgba(tr, tg, tb, 0.34 + self.audio_level * 0.50)
                cr.move_to(6.0, ty)
                cr.line_to(6.0 + tick_len, ty)
                cr.move_to(w - 6.0, ty)
                cr.line_to(w - 6.0 - tick_len, ty)
                cr.stroke()

        # 4) Subtle Border-Only Sparkles
        for x, y, _vx, _vy, sz, p_hue, life, max_life in self.particles:
            frac = life / max_life
            twinkle = 0.55 + 0.45 * math.sin(self.phase * 3.0 + x * 0.05)
            pr, pg, pb = colorsys.hsv_to_rgb(p_hue, sat, 0.95)
            self._draw_sparkle(cr, x, y, sz * 2.2, min(1.0, pr + 0.3), min(1.0, pg + 0.3), min(1.0, pb + 0.3), frac * twinkle * 0.85)

        # 5) Luxury Gen-Z Glassmorphic Synced Lyrics HUD (Bottom-Center)
        if self.lyric_alpha > 0.02 and self.current_lyric:
            la = min(1.0, self.lyric_alpha)
            tr, tg, tb = colorsys.hsv_to_rgb(self.hue, sat * 0.78, 1.0)
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(23.0)
            ext = cr.text_extents(self.current_lyric)
            tx = (w - ext.width) * 0.5
            ty = h - 78.0

            box_w = max(ext.width + 56.0, 260.0)
            box_h = 62.0 if self.next_lyric else 40.0
            bx = (w - box_w) * 0.5
            by = ty - 28.0
            cr.set_source_rgba(0.03, 0.04, 0.08, la * 0.62)
            cr.rectangle(bx, by, box_w, box_h)
            cr.fill()
            cr.set_source_rgba(0.96, 0.82, 0.48, la * 0.45)
            cr.set_line_width(1.0)
            cr.rectangle(bx, by, box_w, box_h)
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
                    cr.set_source_rgba(min(1.0, tr + 0.45), min(1.0, tg + 0.45), min(1.0, tb + 0.45), la * 0.96)
                else:
                    cr.set_source_rgba(0.80, 0.84, 0.90, la * 0.48)
                cr.move_to(cur_x, ty)
                cr.show_text(word)
                cur_x += cr.text_extents(word).x_advance + space_w

            if self.next_lyric:
                cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
                cr.set_font_size(15.0)
                ext2 = cr.text_extents(self.next_lyric)
                tx2 = (w - ext2.width) * 0.5
                ty2 = h - 50.0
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
