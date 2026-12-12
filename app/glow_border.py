#!/usr/bin/env python3
"""MindBlowing Glow Screen — 3D 4-Side Sound Bars, Ambilight Mirror, 3D Glow Stylus Lyrics & Atom-Wave Dispersion."""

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
        "hue_base": 0.65, "hue_span": 0.14, "sat": 0.50, "flash_gain": 0.0, "spot_gain": 0.16,
        "max_atoms": 36, "speed": 0.50, "fps_ms": 40,
    },
    "study": {
        "hue_base": 0.54, "hue_span": 0.16, "sat": 0.54, "flash_gain": 0.05, "spot_gain": 0.24,
        "max_atoms": 42, "speed": 0.60, "fps_ms": 36,
    },
    "chill": {
        "hue_base": 0.74, "hue_span": 0.26, "sat": 0.64, "flash_gain": 0.18, "spot_gain": 0.40,
        "max_atoms": 56, "speed": 0.78, "fps_ms": 33,
    },
    "party": {
        "hue_base": 0.0, "hue_span": 1.0, "sat": 0.82, "flash_gain": 0.60, "spot_gain": 0.72,
        "max_atoms": 72, "speed": 1.05, "fps_ms": 30,
    },
    "all": {
        "hue_base": 0.84, "hue_span": 0.44, "sat": 0.72, "flash_gain": 0.34, "spot_gain": 0.50,
        "max_atoms": 64, "speed": 0.85, "fps_ms": 33,
    },
}

LRC_LINE_RE = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]\s*(.*)")
LIVE_CHANNEL_RE = re.compile(r"^(music\s*box\s*(hits|dance|classic|sexy|brazil|polska).*|live\s*tv|iptv.*)$", re.I)

# 16 target frequencies (Hz) for Goertzel 16-band spectrum analyzer @ 16kHz sample rate
BAND_FREQS = [60, 100, 150, 220, 320, 460, 650, 920, 1300, 1800, 2500, 3400, 4500, 5600, 6800, 7600]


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
        self.bands = [0.0] * 16
        self.particles = []   # atom-wave dispersion particles: [x, y, vx, vy, size, hue, life, max_life]

        self.track_title = ""
        self.synced_lyrics = []
        self.plain_lyrics = []
        self.current_lyric = ""
        self.next_lyric = ""
        self.word_progress = 1.0
        self.lyric_alpha = 0.0
        self.lyric_anim = 0.0  # 1.0 -> 0.0 slide/scale transition on new line

        self._pcm_ring = collections.deque(maxlen=160)  # ~5.12s @ 16kHz mono s16le
        self._shazam_end_offset = 0.0
        self._shazam_clip_end_ts = 0.0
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

            effective_pos = (
                self._shazam_end_offset + (time.time() - self._shazam_clip_end_ts)
                if self._shazam_active
                else pos_sec
            )

            if self.synced_lyrics:
                cur_line = ""
                nxt_line = ""
                cur_ts = 0.0
                nxt_ts = 0.0
                for idx, (ts, txt) in enumerate(self.synced_lyrics):
                    if ts <= effective_pos + 0.15:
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
                    self.word_progress = max(0.0, min(1.0, (effective_pos + 0.15 - cur_ts) / dur))
                    if cur_line != self.current_lyric:
                        self.current_lyric = cur_line
                        self.next_lyric = nxt_line
                        self.lyric_alpha = 1.0
                        self.lyric_anim = 1.0
                        self._spawn_lyric_wave()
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
                    self.lyric_anim = 1.0
                    self._spawn_lyric_wave()

            for _ in range(2):
                if self._stop:
                    return
                time.sleep(0.08)

    def _songrec_loop(self):
        if not shutil.which("flatpak"):
            return
        last_recognized = ""
        while not self._stop:
            for _ in range(80):
                if self._stop:
                    return
                time.sleep(0.1)
            if self.audio_level < 0.02 or len(self._pcm_ring) < 80:
                continue
            if self.track_title and not LIVE_CHANNEL_RE.match(self.track_title) and (self.synced_lyrics or self.plain_lyrics):
                continue
            tmp_path = ""
            try:
                pcm_chunks = list(self._pcm_ring)
                clip_end_ts = time.time()
                pcm_bytes = b"".join(pcm_chunks)
                clip_dur = len(pcm_bytes) / (16000.0 * 2.0)

                fd, tmp_path = tempfile.mkstemp(prefix="mb_clip_", suffix=".wav", dir="/tmp")
                os.close(fd)
                with wave.open(tmp_path, "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(16000)
                    wf.writeframes(pcm_bytes)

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
                    # offset is at clip START, so at clip_end_ts playback is at offset + clip_dur
                    self._shazam_end_offset = offset + clip_dur
                    self._shazam_clip_end_ts = clip_end_ts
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
                            self.lyric_anim = 1.0
            except Exception:
                pass
            finally:
                if tmp_path and os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except Exception:
                        pass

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
            val = min(1.0, mag * 3.8)
            if val > self.bands[idx]:
                self.bands[idx] = self.bands[idx] * 0.45 + val * 0.55
            else:
                self.bands[idx] = self.bands[idx] * 0.78 + val * 0.22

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
        self.lyric_anim = max(0.0, self.lyric_anim - 0.08)

        if self.audio_level > 0.012:
            spd = self.cfg["speed"]
            self.hue = (self.hue + (0.0018 + self.audio_level * 0.015) * spd) % 1.0
            self.phase = (self.phase + (0.045 + self.audio_level * 0.20) * spd) % (math.tau * 8)
            self.avg_level = self.avg_level * 0.88 + self.audio_level * 0.12
            beat = self.audio_level > max(0.065, self.avg_level * 1.20)
            if beat:
                self.bass_flash = min(1.0, self.bass_flash + 0.58 + self.audio_level * 0.40)
            self._spawn_border_atoms(beat)

        had_visuals = bool(self.particles or self.lyric_alpha > 0.02 or self.bass_flash > 0.02)
        self._step_atoms()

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

    def _spawn_lyric_wave(self):
        """Atom-wave dispersion bursting gently from the lyric HUD."""
        alloc = self.get_allocation()
        w, h = max(320, alloc.width), max(240, alloc.height)
        for _ in range(14):
            if len(self.particles) >= self.cfg["max_atoms"]:
                break
            x = w * 0.5 + random.uniform(-220.0, 220.0)
            y = h - 78.0 + random.uniform(-12.0, 12.0)
            vx = random.uniform(-2.8, 2.8)
            vy = random.uniform(-1.6, 0.8)
            self.particles.append([x, y, vx, vy, random.uniform(1.1, 2.2), self._pick_hue(), 28.0, 28.0])

    def _spawn_border_atoms(self, beat: bool):
        alloc = self.get_allocation()
        w, h = max(320, alloc.width), max(240, alloc.height)
        if len(self.particles) > self.cfg["max_atoms"]:
            return
        border_w = min(115.0, w * 0.085)
        border_h = min(68.0, h * 0.065)
        count = int(2 + self.audio_level * 4) if beat else 1
        for _ in range(count):
            edge = random.randint(0, 3)
            if edge == 0:
                x, y = random.uniform(12.0, w - 12.0), random.uniform(4.0, border_h)
                vx, vy = random.uniform(-1.0, 1.0), random.uniform(-0.4, 0.5)
            elif edge == 1:
                x, y = random.uniform(12.0, w - 12.0), random.uniform(h - border_h, h - 4.0)
                vx, vy = random.uniform(-1.0, 1.0), random.uniform(-0.5, 0.4)
            elif edge == 2:
                x, y = random.uniform(4.0, border_w), random.uniform(12.0, h - 12.0)
                vx, vy = random.uniform(-0.4, 0.5), random.uniform(-1.0, 1.0)
            else:
                x, y = random.uniform(w - border_w, w - 4.0), random.uniform(12.0, h - 12.0)
                vx, vy = random.uniform(-0.5, 0.4), random.uniform(-1.0, 1.0)
            sz = random.uniform(1.0, 2.2) * (1.20 if beat else 0.90)
            life = random.uniform(26.0, 48.0)
            self.particles.append([x, y, vx, vy, sz, self._pick_hue(), life, life])

    def _step_atoms(self):
        alive = []
        for p in self.particles:
            p[0] += p[2] + math.sin(self.phase + p[1] * 0.03) * 0.45
            p[1] += p[3] + math.cos(self.phase + p[0] * 0.03) * 0.35
            p[2] *= 0.96
            p[3] *= 0.96
            p[6] -= 1.0
            if p[6] > 0:
                alive.append(p)
        self.particles = alive

    def _draw_sparkle(self, cr: cairo.Context, x: float, y: float, arm: float, r: float, g: float, b: float, alpha: float):
        cr.set_source_rgba(r, g, b, alpha)
        cr.set_line_width(max(0.6, arm * 0.22))
        cr.move_to(x - arm, y)
        cr.line_to(x + arm, y)
        cr.move_to(x, y - arm)
        cr.line_to(x, y + arm)
        cr.stroke()

    def _draw_3d_bar(self, cr: cairo.Context, x: float, y: float, bw: float, bh: float, r: float, g: float, b: float, alpha: float):
        # 3D extruded shadow face
        cr.set_source_rgba(r * 0.32, g * 0.32, b * 0.32, alpha * 0.72)
        cr.rectangle(x + 3.0, y + 3.0, bw, bh)
        cr.fill()
        # Main glowing bar body
        cr.set_source_rgba(r, g, b, alpha)
        cr.rectangle(x, y, bw, bh)
        cr.fill()

    def on_draw(self, _widget, cr: cairo.Context):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()

        if not (self.particles or self.lyric_alpha > 0.02 or self.bass_flash > 0.02 or self.audio_level > 0.01):
            return

        alloc = self.get_allocation()
        w, h = max(1, alloc.width), max(1, alloc.height)
        sat = self.cfg.get("sat", 0.70)
        cr.set_operator(cairo.OPERATOR_OVER)

        # 1) Live Ambilight Border Mirror
        mirror_a = min(0.64, 0.30 + self.audio_level * 0.24 + self.bass_flash * 0.14)
        bw = w * 0.22
        bh = h * 0.14
        for (x0, y0, x1, y1, rx, ry, rw, rh, ec, mult) in (
            (0, 0, bw, 0, 0, 0, bw, h, self.edge_colors[0], 1.0),
            (w, 0, w - bw, 0, w - bw, 0, bw, h, self.edge_colors[1], 1.0),
            (0, 0, 0, bh, 0, 0, w, bh, self.edge_colors[2], 0.72),
            (0, h, 0, h - bh, 0, h - bh, w, bh, self.edge_colors[3], 0.72),
        ):
            pat = cairo.LinearGradient(x0, y0, x1, y1)
            pat.add_color_stop_rgba(0.0, ec[0], ec[1], ec[2], mirror_a * mult)
            pat.add_color_stop_rgba(1.0, ec[0], ec[1], ec[2], 0.0)
            cr.set_source(pat)
            cr.rectangle(rx, ry, rw, rh)
            cr.fill()

        # 2) Whole-screen 3D Perspective Corner Depth Rays + Blunt Beat Focus Glows
        if self.bass_flash > 0.02 or self.audio_level > 0.02:
            spot_a = (0.05 + self.bass_flash * 0.18 + self.audio_level * 0.08) * self.cfg["spot_gain"]
            rad = min(w, h) * (0.30 + self.bass_flash * 0.14)
            for idx, (cx, cy) in enumerate(((0, 0), (w, 0), (0, h), (w, h))):
                sr, sg, sb = colorsys.hsv_to_rgb((self.hue + idx * 0.10) % 1.0, sat, 0.96)
                rpat = cairo.RadialGradient(cx, cy, 2.0, cx, cy, rad)
                rpat.add_color_stop_rgba(0.0, sr, sg, sb, spot_a)
                rpat.add_color_stop_rgba(0.5, sr, sg, sb, spot_a * 0.30)
                rpat.add_color_stop_rgba(1.0, sr, sg, sb, 0.0)
                cr.set_source(rpat)
                cr.rectangle(max(0, cx - rad), max(0, cy - rad), rad * 2, rad * 2)
                cr.fill()

        # 3) All-4-Border 3D Sound Bars (Left, Right, Top, Bottom)
        if self.audio_level > 0.01:
            n_bars = 16
            bar_thick = 5.0
            max_len_lr = 44.0
            max_len_tb = 30.0
            # Left & Right vertical-edge 3D sound bars
            for i in range(n_bars):
                bval = min(1.0, self.bands[i] + self.audio_level * 0.25)
                blen = 4.0 + bval * max_len_lr
                ty = h * (0.14 + (i / n_bars) * 0.72)
                br, bg, bb = colorsys.hsv_to_rgb((self.hue + i * 0.025) % 1.0, sat, 1.0)
                a = 0.40 + bval * 0.52
                self._draw_3d_bar(cr, 6.0, ty, blen, bar_thick, br, bg, bb, a)
                self._draw_3d_bar(cr, w - 6.0 - blen, ty, blen, bar_thick, br, bg, bb, a)
            # Top & Bottom horizontal-edge 3D sound bars
            for i in range(n_bars):
                bval = min(1.0, self.bands[(n_bars - 1) - i] + self.audio_level * 0.25)
                blen = 4.0 + bval * max_len_tb
                tx = w * (0.14 + (i / n_bars) * 0.72)
                br, bg, bb = colorsys.hsv_to_rgb((self.hue + 0.15 + i * 0.025) % 1.0, sat, 1.0)
                a = 0.36 + bval * 0.48
                self._draw_3d_bar(cr, tx, 6.0, bar_thick, blen, br, bg, bb, a)
                self._draw_3d_bar(cr, tx, h - 6.0 - blen, bar_thick, blen, br, bg, bb, a)

        # 4) Luxury Champagne-Gold Corner Frame
        gr, gg, gb = (0.96, 0.82, 0.48)
        hud_a = 0.30 + min(0.55, self.audio_level * 0.50 + self.bass_flash * 0.25)
        brk = 32.0 + self.bass_flash * 12.0
        pad = 12.0
        cr.set_source_rgba(gr, gg, gb, hud_a)
        cr.set_line_width(1.6)
        for cx, cy, sx, sy in ((pad, pad, 1, 1), (w - pad, pad, -1, 1), (pad, h - pad, 1, -1), (w - pad, h - pad, -1, -1)):
            cr.move_to(cx + sx * brk, cy)
            cr.line_to(cx, cy)
            cr.line_to(cx, cy + sy * brk)
        cr.stroke()

        # 5) Border & Lyric Atom-Wave Dispersion Sparkles
        for x, y, _vx, _vy, sz, p_hue, life, max_life in self.particles:
            frac = life / max_life
            twinkle = 0.55 + 0.45 * math.sin(self.phase * 3.0 + x * 0.05)
            pr, pg, pb = colorsys.hsv_to_rgb(p_hue, sat, 0.95)
            self._draw_sparkle(cr, x, y, sz * 2.2, min(1.0, pr + 0.35), min(1.0, pg + 0.35), min(1.0, pb + 0.35), frac * twinkle * 0.88)

        # 6) 3D-Glow Stylish Italic Lyrics HUD with Beat Animation & Transition
        if self.lyric_alpha > 0.02 and self.current_lyric:
            la = min(1.0, self.lyric_alpha)
            tr, tg, tb = colorsys.hsv_to_rgb(self.hue, sat * 0.82, 1.0)
            beat_scale = 24.0 + self.bass_flash * 3.5
            slide_y = self.lyric_anim * 10.0

            cr.select_font_face("Serif", cairo.FONT_SLANT_ITALIC, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(beat_scale)
            ext = cr.text_extents(self.current_lyric)
            tx = (w - ext.width) * 0.5
            ty = h - 76.0 + slide_y

            box_w = max(ext.width + 64.0, 280.0)
            box_h = 66.0 if self.next_lyric else 44.0
            bx = (w - box_w) * 0.5
            by = ty - 30.0
            cr.set_source_rgba(0.03, 0.04, 0.08, la * 0.65)
            cr.rectangle(bx, by, box_w, box_h)
            cr.fill()
            cr.set_source_rgba(0.96, 0.82, 0.48, la * (0.42 + self.bass_flash * 0.35))
            cr.set_line_width(1.2)
            cr.rectangle(bx, by, box_w, box_h)
            cr.stroke()

            words = self.current_lyric.split(" ")
            active_count = max(1, int(math.ceil(len(words) * self.word_progress)))
            cur_x = tx
            space_w = cr.text_extents(" ").x_advance
            for idx, word in enumerate(words):
                # 3D extruded depth + soft neon glow layers
                cr.set_source_rgba(0.0, 0.0, 0.0, la * 0.72)
                cr.move_to(cur_x + 3.0, ty + 3.0)
                cr.show_text(word)
                if idx < active_count:
                    cr.set_source_rgba(tr, tg, tb, la * 0.45)
                    cr.move_to(cur_x + 1.4, ty + 1.4)
                    cr.show_text(word)
                    cr.set_source_rgba(min(1.0, tr + 0.50), min(1.0, tg + 0.50), min(1.0, tb + 0.50), la * 0.98)
                else:
                    cr.set_source_rgba(0.82, 0.85, 0.92, la * 0.50)
                cr.move_to(cur_x, ty)
                cr.show_text(word)
                cur_x += cr.text_extents(word).x_advance + space_w

            if self.next_lyric:
                cr.select_font_face("Serif", cairo.FONT_SLANT_ITALIC, cairo.FONT_WEIGHT_NORMAL)
                cr.set_font_size(15.5)
                ext2 = cr.text_extents(self.next_lyric)
                tx2 = (w - ext2.width) * 0.5
                ty2 = ty + 26.0
                cr.set_source_rgba(0.0, 0.0, 0.0, la * 0.50)
                cr.move_to(tx2 + 1.5, ty2 + 1.5)
                cr.show_text(self.next_lyric)
                cr.set_source_rgba(0.86, 0.88, 0.94, la * 0.58)
                cr.move_to(tx2, ty2)
                cr.show_text(self.next_lyric)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--style", default="all", choices=list(STYLE_CONFIGS.keys()))
    args = parser.parse_args()
    win = GlowBorderWindow(style=args.style)
    win.show_all()
    Gtk.main()
