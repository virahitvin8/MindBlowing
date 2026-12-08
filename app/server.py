#!/usr/bin/env python3
"""MindBlowing Studio — Local backend with live mpv IPC, PipeWire presets, Pillar 1-3 tools, and GitHub AppImage auto-updater."""

import argparse
import http.server
import json
import os
import platform
import shutil
import socket
import socketserver
import subprocess
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "web"
VERSION_FILE = ROOT_DIR / "VERSION"
APP_VERSION = VERSION_FILE.read_text().strip() if VERSION_FILE.exists() else "1.3.0"
GITHUB_REPO = "virahitvin8/MindBlowing"
DOWNLOAD_DIR = Path.home() / "Videos" / "MindBlowing"
ACCOUNTS_FILE = Path.home() / ".config" / "mindblowing" / "accounts.json"
MPV_IPC_SOCK = "/tmp/mindblowing-mpv.sock"

# Ensure ~/.local/bin (pipx yt-dlp) is always ahead of /usr/bin in PATH
LOCAL_BIN = str(Path.home() / ".local" / "bin")
if LOCAL_BIN not in os.environ.get("PATH", "").split(os.pathsep):
    os.environ["PATH"] = f"{LOCAL_BIN}{os.pathsep}{os.environ.get('PATH', '')}"

DOWNLOAD_JOBS: dict[str, dict] = {}
JOBS_LOCK = threading.Lock()
VIDEO_MODE_STOP = threading.Event()
ACTIVE_VIDEO_MODE = "normal"
ACTIVE_AUDIO_MODE = "LoudnessCrystalEqualizer"
GLOW_PROC = None


def build_shader_presets() -> dict[str, list[str]]:
    pack_dir = ROOT_DIR / "repos" / "iwalton3-default-shader-pack" / "shaders"
    a4k_ultra = ROOT_DIR / "repos" / "Th-Underscore-Anime4K-Ultra"
    custom_dir = ROOT_DIR / "configs" / "mpv" / "shaders"

    def pack(name: str) -> str:
        p = pack_dir / name
        return str(p) if p.exists() else f"~~/shaders/{name}"

    ultra_list = []
    if a4k_ultra.exists():
        for name in ("Anime4K-Ultra_DbL.glsl", "FSR.glsl"):
            p = a4k_ultra / name
            if p.exists():
                ultra_list.append(str(p))
    if not ultra_list:
        ultra_list = [pack("FSR.glsl"), pack("Anime4K_Thin_Fast.glsl")]

    return {
        "youtube": [pack("CAS-scaled.glsl"), pack("noise_static_luma.hook")],
        "anime": [pack("ArtCNN_C4F16.glsl")],
        "anime_ultra": ultra_list,
        "liveaction": [pack("FSRCNNX_x2_8-0-4-1.glsl")],
        "fsr": [pack("FSR.glsl"), pack("CAS-scaled.glsl")],
        "anime4k_fast": [
            pack("Anime4K_Clamp_Highlights.glsl"),
            pack("Anime4K_Restore_CNN_S.glsl"),
            pack("Anime4K_Upscale_CNN_x2_S.glsl"),
        ],
        "psychedelic": [str(custom_dir / "psychedelic-kaleido.glsl")],
        "kaleidoscope": [str(custom_dir / "psychedelic-mirror.glsl")],
        "neonvhs": [str(custom_dir / "neon-vhs.glsl")],
        "anaglyph3d": [str(custom_dir / "anaglyph-depth-3d.glsl")],
        "imax": [str(custom_dir / "imax-film-grade.glsl")],
        "none": [],
    }


def mpv_ipc_send(command: list) -> bool:
    """Send a JSON IPC command to a running mpv instance if active."""
    if not os.path.exists(MPV_IPC_SOCK):
        return False
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(1.0)
            sock.connect(MPV_IPC_SOCK)
            payload = (json.dumps({"command": command}) + "\n").encode("utf-8")
            sock.sendall(payload)
            return True
    except Exception:
        return False


def detect_system() -> dict:
    session = os.environ.get("XDG_SESSION_TYPE", "unknown").lower()
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "unknown")
    kernel = platform.release()
    gpu_info = "Unknown GPU"
    gpu_tier = "integrated"
    try:
        lspci = subprocess.check_output(["lspci"], text=True, stderr=subprocess.DEVNULL)
        for line in lspci.splitlines():
            if any(k in line.lower() for k in ("vga", "3d", "display")):
                gpu_info = line.split(":", 2)[-1].strip()
                low = gpu_info.lower()
                if "rtx" in low:
                    gpu_tier = "rtx3060"
                elif "nvidia" in low or "radeon rx" in low:
                    gpu_tier = "midrange"
                break
    except Exception:
        pass

    def has_cmd(name: str) -> bool:
        return shutil.which(name) is not None

    has_easyeffects = has_cmd("easyeffects")
    if not has_easyeffects and has_cmd("flatpak"):
        try:
            out = subprocess.check_output(["flatpak", "list", "--app"], text=True, stderr=subprocess.DEVNULL)
            has_easyeffects = "com.github.wwmm.easyeffects" in out
        except Exception:
            pass

    ytdlp_path = shutil.which("yt-dlp") or ""
    default_sink = ""
    bluetooth_active = False
    if has_cmd("pactl"):
        try:
            default_sink = subprocess.check_output(["pactl", "get-default-sink"], text=True, stderr=subprocess.DEVNULL).strip()
            bluetooth_active = "bluez" in default_sink.lower()
        except Exception:
            pass

    return {
        "version": APP_VERSION,
        "running_appimage": bool(os.environ.get("APPIMAGE")),
        "appimage_path": os.environ.get("APPIMAGE", ""),
        "os": platform.platform(),
        "kernel": kernel,
        "display_server": session,
        "desktop": desktop,
        "gpu_info": gpu_info,
        "gpu_tier": gpu_tier,
        "default_sink": default_sink,
        "bluetooth_active": bluetooth_active,
        "mpv_active": mpv_ipc_send(["get_property", "pid"]),
        "tools": {
            "mpv": has_cmd("mpv"),
            "yt-dlp": bool(ytdlp_path),
            "yt-dlp_outside_apt": bool(ytdlp_path and not ytdlp_path.startswith("/usr/bin/")),
            "easyeffects": has_easyeffects,
            "cava": has_cmd("cava"),
            "qpwgraph": has_cmd("qpwgraph"),
            "glava": has_cmd("glava"),
            "obs": has_cmd("obs"),
            "pipewire": has_cmd("pipewire"),
        },
        "download_dir": str(DOWNLOAD_DIR),
    }


def open_file_dialog() -> str:
    start_dir = str(Path.home() / "Videos")
    if shutil.which("kdialog"):
        proc = subprocess.run(
            ["kdialog", "--getopenfilename", start_dir, "Media Files (*.mp4 *.mkv *.webm *.avi *.mp3 *.flac *.wav *.m4a)"],
            capture_output=True,
            text=True,
        )
        return proc.stdout.strip() if proc.returncode == 0 else ""
    if shutil.which("zenity"):
        proc = subprocess.run(
            ["zenity", "--file-selection", f"--filename={start_dir}/"],
            capture_output=True,
            text=True,
        )
        return proc.stdout.strip() if proc.returncode == 0 else ""
    return ""


def play_or_switch(target: str, shader_key: str, use_visualizer: bool, use_eq: bool, use_360: bool, live_only: bool = False) -> dict:
    """Launch mpv or live-update the currently playing mpv instance via IPC."""
    if not shutil.which("mpv"):
        return {"ok": False, "error": "mpv is not installed."}

    presets = build_shader_presets()
    shaders = list(presets.get(shader_key, []))
    if use_360:
        mpv360_shader = ROOT_DIR / "repos" / "kasper93-mpv360" / "360.glsl"
        if mpv360_shader.exists():
            shaders.append(str(mpv360_shader))

    # If mpv is already running, update shaders/media live!
    if mpv_ipc_send(["get_property", "pid"]):
        mpv_ipc_send(["set_property", "glsl-shaders", shaders])
        mpv_ipc_send(["show-text", f"MindBlowing Shader: {shader_key}", 2000])
        if target and not live_only:
            mpv_ipc_send(["loadfile", target, "replace"])
            return {"ok": True, "mode": "live-ipc", "message": f"Switched playing video & applied '{shader_key}' live."}
        return {"ok": True, "mode": "live-ipc", "message": f"Updated active video to '{shader_key}' live!"}

    if not target:
        return {"ok": False, "error": "Please paste a YouTube/video URL or browse a local file."}

    ytdlp_path = shutil.which("yt-dlp") or "yt-dlp"
    cmd = [
        "mpv",
        f"--input-ipc-server={MPV_IPC_SOCK}",
        "--force-window=yes",
        "--vo=gpu-next",
        "--profile=fast",
        "--ao=pipewire",
        f"--script-opts=ytdl_hook-ytdl_path={ytdlp_path}",
        "--ytdl-format=bestvideo[height<=?1080][fps<=?60]+bestaudio/best",
        f"--glsl-shaders={':'.join(shaders)}",
    ]

    scripts_dir = ROOT_DIR / "repos" / "mfcc64-mpv-scripts"
    if not scripts_dir.exists():
        scripts_dir = Path.home() / ".config" / "mpv" / "scripts"
    if use_visualizer and (scripts_dir / "visualizer.lua").exists():
        cmd.append(f"--script={scripts_dir / 'visualizer.lua'}")
    if use_eq and (scripts_dir / "firequalizer15.lua").exists():
        cmd.append(f"--script={scripts_dir / 'firequalizer15.lua'}")
    if use_360 and (ROOT_DIR / "repos" / "kasper93-mpv360" / "360.lua").exists():
        cmd.append(f"--script={ROOT_DIR / 'repos' / 'kasper93-mpv360' / '360.lua'}")

    cmd.append(target)
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return {"ok": True, "mode": "launched", "message": f"Launched mpv with '{shader_key}'."}


def ensure_presets_deployed():
    """Ensure all EasyEffects 8.0+ presets and IRs are deployed so every Audio Mode works."""
    targets = [
        Path.home() / ".var" / "app" / "com.github.wwmm.easyeffects" / "data" / "easyeffects",
        Path.home() / ".local" / "share" / "easyeffects",
    ]
    sources = [
        ROOT_DIR / "repos" / "Digitalone1-EasyEffects-Presets",
        ROOT_DIR / "repos" / "JackHack96-EasyEffects-Presets",
        ROOT_DIR / "repos" / "M0Rf30-easyeffects-presets",
    ]
    for base in targets:
        out_dir = base / "output"
        irs_dir = base / "irs"
        out_dir.mkdir(parents=True, exist_ok=True)
        irs_dir.mkdir(parents=True, exist_ok=True)
        for src in sources:
            if not src.exists():
                continue
            for js in src.glob("*.json"):
                dest = out_dir / js.name
                if not dest.exists():
                    shutil.copy2(js, dest)
            if (src / "irs").is_dir():
                for ir in (src / "irs").iterdir():
                    if ir.is_file():
                        dest_ir = irs_dir / ir.name
                        if not dest_ir.exists():
                            shutil.copy2(ir, dest_ir)


def load_accounts_data() -> dict:
    if ACCOUNTS_FILE.exists():
        try:
            return json.loads(ACCOUNTS_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"accounts": [], "tracks": []}


def save_accounts_data(data: dict):
    ACCOUNTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    ACCOUNTS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def detect_chrome_profiles() -> list[dict]:
    profiles = []
    for base in (Path.home() / ".config" / "google-chrome", Path.home() / ".config" / "chromium"):
        ls_file = base / "Local State"
        if not ls_file.exists():
            continue
        try:
            d = json.loads(ls_file.read_text(encoding="utf-8"))
            cache = d.get("profile", {}).get("info_cache", {})
            for prof_dir, info in cache.items():
                email = info.get("user_name") or info.get("gaia_name") or info.get("name") or ""
                if email:
                    profiles.append({"profile": prof_dir, "email": email, "browser": base.name})
        except Exception:
            pass
    return profiles


def add_gmail_account(email: str, playlist_url: str, chrome_profile: str) -> dict:
    data = load_accounts_data()
    if len(data["accounts"]) >= 3 and not any(a["email"].lower() == email.lower() for a in data["accounts"]):
        return {"ok": False, "error": "Maximum of 3 Gmail accounts reached."}
    if not email or "@" not in email:
        return {"ok": False, "error": "Enter a valid Gmail address."}
    data["accounts"] = [a for a in data["accounts"] if a["email"].lower() != email.lower()]
    data["accounts"].append({
        "email": email.strip(),
        "playlist_url": playlist_url.strip() or "https://music.youtube.com/library/playlists",
        "chrome_profile": chrome_profile.strip() or "Default",
    })
    save_accounts_data(data)
    return {"ok": True, "data": data}


def remove_gmail_account(email: str) -> dict:
    data = load_accounts_data()
    data["accounts"] = [a for a in data["accounts"] if a["email"].lower() != email.lower()]
    data["tracks"] = [t for t in data["tracks"] if t.get("email", "").lower() != email.lower()]
    save_accounts_data(data)
    return {"ok": True, "data": data}


def sync_gmail_playlists() -> dict:
    data = load_accounts_data()
    ytdlp = shutil.which("yt-dlp")
    if not ytdlp:
        return {"ok": False, "error": "yt-dlp not found."}
    all_tracks = []
    errors = []
    for acc in data["accounts"]:
        url = acc["playlist_url"]
        prof = acc.get("chrome_profile", "Default")
        cmd = [ytdlp, "--flat-playlist", "--dump-single-json", "--no-warnings"]
        if "music.youtube.com" in url or "WL" in url or "LM" in url:
            cmd.extend(["--cookies-from-browser", f"chrome:{prof}"])
        cmd.append(url)
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=25)
            if proc.returncode == 0 and proc.stdout.strip():
                info = json.loads(proc.stdout)
                album_title = info.get("title") or "YouTube Playlist"
                for entry in info.get("entries", [])[:150]:
                    if not entry:
                        continue
                    vid = entry.get("id") or ""
                    track_url = entry.get("url") or (f"https://www.youtube.com/watch?v={vid}" if vid else "")
                    if not track_url.startswith("http") and vid:
                        track_url = f"https://www.youtube.com/watch?v={vid}"
                    all_tracks.append({
                        "email": acc["email"],
                        "album": entry.get("playlist_title") or album_title,
                        "title": entry.get("title") or vid or "Untitled",
                        "artist": entry.get("uploader") or entry.get("channel") or "",
                        "url": track_url,
                    })
            else:
                errors.append(f"{acc['email']}: {proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else 'Sync failed'}")
        except Exception as exc:
            errors.append(f"{acc['email']}: {exc}")

    data["tracks"] = all_tracks
    save_accounts_data(data)
    return {"ok": True, "data": data, "errors": errors}


def apply_easyeffects_preset(preset_name: str) -> dict:
    global ACTIVE_AUDIO_MODE
    if not preset_name:
        return {"ok": False, "error": "No preset specified."}
    ACTIVE_AUDIO_MODE = preset_name
    if preset_name == "__bypass__":
        if shutil.which("easyeffects"):
            subprocess.Popen(["easyeffects", "-b", "1"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            return {"ok": True, "message": "Bypassed system-wide audio enhancement."}
        if shutil.which("flatpak"):
            subprocess.Popen(["flatpak", "run", "com.github.wwmm.easyeffects", "-b", "1"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            return {"ok": True, "message": "Bypassed system-wide audio enhancement."}
    if shutil.which("easyeffects"):
        subprocess.Popen(["easyeffects", "--gapplication-service"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        subprocess.Popen(["easyeffects", "-b", "2"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        subprocess.Popen(["easyeffects", "-l", preset_name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return {"ok": True, "message": f"Background PipeWire Audio Active: {preset_name} (enhancing Chrome, YouTube, VLC & Bluetooth)"}
    if shutil.which("flatpak"):
        subprocess.Popen(["flatpak", "run", "com.github.wwmm.easyeffects", "--gapplication-service"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        subprocess.Popen(["flatpak", "run", "com.github.wwmm.easyeffects", "-b", "2"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        subprocess.Popen(["flatpak", "run", "com.github.wwmm.easyeffects", "-l", preset_name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return {"ok": True, "message": f"Background PipeWire Audio Active: {preset_name} (enhancing Chrome, YouTube, VLC & Bluetooth)"}
    return {"ok": False, "error": "EasyEffects is not installed."}


def get_primary_x11_output() -> str:
    if not shutil.which("xrandr"):
        return ""
    try:
        out = subprocess.check_output(["xrandr", "--query"], text=True, stderr=subprocess.DEVNULL)
        for line in out.splitlines():
            if " connected" in line:
                return line.split()[0]
    except Exception:
        pass
    return ""


def set_xrandr_gamma(gamma: str, brightness: str = "1.0"):
    out = get_primary_x11_output()
    if out:
        subprocess.run(
            ["xrandr", "--output", out, "--gamma", gamma, "--brightness", brightness],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


def apply_system_video_mode(mode: str) -> dict:
    global ACTIVE_VIDEO_MODE
    VIDEO_MODE_STOP.set()
    time.sleep(0.05)
    VIDEO_MODE_STOP.clear()
    ACTIVE_VIDEO_MODE = mode

    shader_map = {
        "psychedelic": "psychedelic",
        "neon": "neonvhs",
        "anaglyph3d": "anaglyph3d",
        "cinema": "youtube",
        "crisp": "fsr",
        "normal": "none",
    }
    if mpv_ipc_send(["get_property", "pid"]):
        presets = build_shader_presets()
        mpv_ipc_send(["set_property", "glsl-shaders", presets.get(shader_map.get(mode, "none"), [])])

    if mode == "normal":
        set_xrandr_gamma("1.0:1.0:1.0", "1.0")
    elif mode == "neon":
        set_xrandr_gamma("0.92:1.12:1.22", "1.02")
    elif mode == "anaglyph3d":
        set_xrandr_gamma("1.20:0.88:1.12", "1.0")
    elif mode == "cinema":
        set_xrandr_gamma("1.14:0.96:0.78", "0.95")
    elif mode == "crisp":
        set_xrandr_gamma("0.96:1.04:1.14", "1.06")
    elif mode == "psychedelic":
        def cycle():
            import math
            t = 0.0
            while not VIDEO_MODE_STOP.is_set():
                r = 1.0 + 0.16 * math.sin(t)
                g = 1.0 + 0.16 * math.sin(t + 2.094)
                b = 1.0 + 0.16 * math.sin(t + 4.188)
                set_xrandr_gamma(f"{r:.2f}:{g:.2f}:{b:.2f}", "1.02")
                t += 0.18
                VIDEO_MODE_STOP.wait(0.18)

        threading.Thread(target=cycle, daemon=True).start()

    return {
        "ok": True,
        "message": f"Audio: {ACTIVE_AUDIO_MODE} | Video: {mode.upper()} (active across Chrome, YouTube, VLC & screen)",
    }


def set_system_volume(percent: int) -> dict:
    # Map 100..200% UI boost safely to 100..125% post-limiter sink gain so small/Bluetooth speakers never crackle
    raw_pct = max(20, min(200, int(percent)))
    safe_pct = raw_pct if raw_pct <= 100 else round(100 + (raw_pct - 100) * 0.25)
    if not shutil.which("pactl"):
        return {"ok": False, "error": "pactl not found."}
    proc = subprocess.run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{safe_pct}%"], capture_output=True, text=True)
    if proc.returncode == 0:
        return {"ok": True, "message": f"Boost: {raw_pct}% (Safe Anti-Crackle Limiter Active, sink {safe_pct}%)"}
    return {"ok": False, "error": proc.stderr.strip() or "Failed to set volume."}


def toggle_virtual_surround(enable: bool) -> dict:
    """Install or remove EvanSunde/pipewire-immersive 7.1 Virtual Surround sink."""
    pw_conf_d = Path.home() / ".config" / "pipewire" / "pipewire.conf.d"
    dest_conf = pw_conf_d / "99-mindblowing-immersive-71.conf"
    src_repo = ROOT_DIR / "repos" / "EvanSunde-pipewire-immersive"

    if not enable:
        if dest_conf.exists():
            dest_conf.unlink()
            subprocess.run(["systemctl", "--user", "restart", "pipewire"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"ok": True, "enabled": False, "message": "7.1 Virtual Surround sink disabled."}

    pw_conf_d.mkdir(parents=True, exist_ok=True)
    conf_files = list(src_repo.glob("*.conf")) if src_repo.exists() else []
    if conf_files:
        shutil.copy2(conf_files[0], dest_conf)
        subprocess.run(["systemctl", "--user", "restart", "pipewire"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"ok": True, "enabled": True, "message": "7.1 Virtual Surround (pipewire-immersive) enabled in PipeWire!"}
    return {"ok": False, "error": "pipewire-immersive config not found."}


def run_conflict_health_check() -> dict:
    script = ROOT_DIR / "scripts" / "check-conflicts.sh"
    if not script.exists():
        return {"ok": False, "error": "check-conflicts.sh not found."}
    proc = subprocess.run(["bash", str(script)], capture_output=True, text=True)
    return {"ok": True, "report": proc.stdout.strip()}


def toggle_glow_screen(enabled: bool) -> dict:
    global GLOW_PROC
    if GLOW_PROC is not None:
        try:
            GLOW_PROC.terminate()
            GLOW_PROC.wait(timeout=1.5)
        except Exception:
            pass
        GLOW_PROC = None

    if enabled:
        py = "/usr/bin/python3" if os.path.exists("/usr/bin/python3") else "python3"
        script = ROOT_DIR / "app" / "glow_border.py"
        if not script.exists():
            return {"ok": False, "error": "glow_border.py not found."}
        GLOW_PROC = subprocess.Popen([py, str(script)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return {"ok": True, "enabled": True, "message": "RGB / Full-Color Glow Screen ON (reacts to music across YouTube, Chrome & VLC)"}

    return {"ok": True, "enabled": False, "message": "Glow Screen OFF"}


def stop_background_engine():
    global GLOW_PROC
    VIDEO_MODE_STOP.set()
    set_xrandr_gamma("1.0:1.0:1.0", "1.0")
    if GLOW_PROC is not None:
        try:
            GLOW_PROC.terminate()
        except Exception:
            pass
        GLOW_PROC = None
    if shutil.which("pactl"):
        subprocess.run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", "100%"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if shutil.which("easyeffects"):
        subprocess.run(["easyeffects", "-q"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif shutil.which("flatpak"):
        subprocess.run(["flatpak", "run", "com.github.wwmm.easyeffects", "-q"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def start_download(url: str) -> dict:
    if not url:
        return {"ok": False, "error": "No URL provided."}
    ytdlp = shutil.which("yt-dlp")
    if not ytdlp:
        return {"ok": False, "error": "yt-dlp not found in PATH."}

    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    job_id = str(int(time.time() * 1000))
    with JOBS_LOCK:
        DOWNLOAD_JOBS[job_id] = {"id": job_id, "url": url, "status": "downloading", "progress": "Starting..."}

    def worker():
        cmd = [
            ytdlp,
            "-f", "bestvideo[height<=1080]+bestaudio/best[height<=1080]",
            "--merge-output-format", "mp4",
            "-o", str(DOWNLOAD_DIR / "%(title)s.%(ext)s"),
            "--newline",
            url,
        ]
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            last_line = ""
            assert proc.stdout is not None
            for line in proc.stdout:
                line = line.strip()
                if line:
                    last_line = line
                    with JOBS_LOCK:
                        DOWNLOAD_JOBS[job_id]["progress"] = line[-120:]
            rc = proc.wait()
            with JOBS_LOCK:
                DOWNLOAD_JOBS[job_id]["status"] = "done" if rc == 0 else "error"
                DOWNLOAD_JOBS[job_id]["progress"] = f"Saved to {DOWNLOAD_DIR}" if rc == 0 else f"Failed ({rc}): {last_line}"
        except Exception as exc:
            with JOBS_LOCK:
                DOWNLOAD_JOBS[job_id]["status"] = "error"
                DOWNLOAD_JOBS[job_id]["progress"] = str(exc)

    threading.Thread(target=worker, daemon=True).start()
    return {"ok": True, "job_id": job_id}


def launch_tool(tool: str) -> dict:
    if tool == "easyeffects":
        return apply_easyeffects_preset("LoudnessCrystalEqualizer")
    if tool == "qpwgraph":
        if shutil.which("qpwgraph"):
            subprocess.Popen(["qpwgraph"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            return {"ok": True}
        return {"ok": False, "error": "qpwgraph is not installed."}
    if tool == "cava":
        if not shutil.which("cava"):
            return {"ok": False, "error": "cava is not installed."}
        for term in ("konsole", "gnome-terminal", "x-terminal-emulator", "xterm"):
            if shutil.which(term):
                subprocess.Popen([term, "-e", "cava"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                return {"ok": True}
        return {"ok": False, "error": "No terminal emulator found."}
    if tool == "glava":
        if shutil.which("glava"):
            subprocess.Popen(["glava", "--desktop"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            return {"ok": True}
        return {"ok": False, "error": "glava is not installed (apt/source on X11)."}
    if tool == "obs":
        if shutil.which("obs"):
            subprocess.Popen(["obs"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            return {"ok": True}
        return {"ok": False, "error": "OBS Studio is not installed."}
    if tool == "hydra":
        subprocess.Popen(["xdg-open", "https://hydra.ojack.xyz/"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return {"ok": True}
    if tool == "butterchurn":
        subprocess.Popen(["xdg-open", "https://butterchurnviz.com/"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return {"ok": True}
    if tool == "shaderamp":
        ext_dir = ROOT_DIR / "repos" / "ArthurTent-ShaderAmp"
        subprocess.Popen(["xdg-open", str(ext_dir)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return {"ok": True, "message": f"Load unpacked Chrome/Firefox extension from: {ext_dir}"}
    if tool == "ambilight":
        ext_dir = ROOT_DIR / "repos" / "WesselKroos-youtube-ambilight"
        subprocess.Popen(["xdg-open", str(ext_dir)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return {"ok": True, "message": f"Load unpacked YouTube Ambilight extension from: {ext_dir}"}
    if tool == "autoeq":
        subprocess.Popen(["xdg-open", "https://autoeq.app/"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return {"ok": True, "message": "Opened AutoEq Headphone Calibration (export EasyEffects/JamesDSP curves)."}
    if tool == "cables":
        subprocess.Popen(["xdg-open", "https://cables.gl/"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return {"ok": True}
    if tool == "astrofox":
        subprocess.Popen(["xdg-open", "https://astrofox.io/"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return {"ok": True}
    if tool == "downloads_dir":
        DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
        subprocess.Popen(["xdg-open", str(DOWNLOAD_DIR)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return {"ok": True}
    return {"ok": False, "error": f"Unknown tool: {tool}"}


def check_github_update() -> dict:
    ver_url = f"https://raw.githubusercontent.com/{GITHUB_REPO}/main/VERSION"
    req = urllib.request.Request(ver_url, headers={"User-Agent": "MindBlowing"})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            latest_tag = resp.read().decode("utf-8").strip().lstrip("v")
        appimage_url = f"https://github.com/{GITHUB_REPO}/releases/download/v{latest_tag}/MindBlowing-Studio-x86_64.AppImage"
        return {
            "ok": True,
            "current_version": APP_VERSION,
            "latest_version": latest_tag,
            "update_available": bool(latest_tag and latest_tag != APP_VERSION),
            "appimage_url": appimage_url,
            "release_url": f"https://github.com/{GITHUB_REPO}/releases/tag/v{latest_tag}",
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc), "current_version": APP_VERSION}


def perform_self_update() -> dict:
    info = check_github_update()
    if not info.get("ok"):
        return info

    appimage_path = os.environ.get("APPIMAGE")
    if appimage_path and info.get("appimage_url"):
        try:
            fd, tmp_path = tempfile.mkstemp(suffix=".AppImage", dir=str(Path(appimage_path).parent))
            os.close(fd)
            req = urllib.request.Request(info["appimage_url"], headers={"User-Agent": "MindBlowing-Studio"})
            with urllib.request.urlopen(req, timeout=60) as resp, open(tmp_path, "wb") as out:
                shutil.copyfileobj(resp, out)
            os.chmod(tmp_path, 0o755)
            os.replace(tmp_path, appimage_path)
            return {"ok": True, "message": f"Updated AppImage to v{info['latest_version']}. Relaunch to apply."}
        except Exception as exc:
            return {"ok": False, "error": f"AppImage update failed: {exc}"}

    if (ROOT_DIR / ".git").exists():
        proc = subprocess.run(["git", "-C", str(ROOT_DIR), "pull", "--rebase", "--recurse-submodules"], capture_output=True, text=True)
        if proc.returncode == 0:
            return {"ok": True, "message": f"Git repo updated: {proc.stdout.strip() or 'Already up to date.'}"}
        return {"ok": False, "error": proc.stderr.strip()}

    return {"ok": False, "error": "No AppImage asset or git repo found to update."}


class StudioHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB_DIR), **kwargs)

    def log_message(self, format, *args):
        pass

    def _send_json(self, data: dict, status: int = 200):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/system":
            return self._send_json(detect_system())
        if parsed.path == "/api/downloads":
            with JOBS_LOCK:
                return self._send_json({"jobs": list(DOWNLOAD_JOBS.values())})
        if parsed.path == "/api/accounts":
            return self._send_json({"ok": True, "data": load_accounts_data()})
        if parsed.path == "/api/chrome-profiles":
            return self._send_json({"ok": True, "profiles": detect_chrome_profiles()})
        if parsed.path == "/api/health":
            return self._send_json(run_conflict_health_check())
        if parsed.path == "/api/check-update":
            return self._send_json(check_github_update())
        return super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        payload = self._read_json()
        if parsed.path == "/api/browse":
            return self._send_json({"path": open_file_dialog()})
        if parsed.path == "/api/play":
            return self._send_json(
                play_or_switch(
                    payload.get("target", "").strip(),
                    payload.get("shader", "youtube"),
                    bool(payload.get("visualizer", False)),
                    bool(payload.get("eq", False)),
                    bool(payload.get("vr360", False)),
                    bool(payload.get("live_only", False)),
                )
            )
        if parsed.path == "/api/apply-preset":
            return self._send_json(apply_easyeffects_preset(payload.get("preset", "")))
        if parsed.path == "/api/apply-video-mode":
            return self._send_json(apply_system_video_mode(payload.get("mode", "normal")))
        if parsed.path == "/api/glow-screen":
            return self._send_json(toggle_glow_screen(bool(payload.get("enabled", False))))
        if parsed.path == "/api/toggle-surround":
            return self._send_json(toggle_virtual_surround(bool(payload.get("enabled", False))))
        if parsed.path == "/api/set-volume":
            return self._send_json(set_system_volume(int(payload.get("percent", 100))))
        if parsed.path == "/api/accounts/add":
            return self._send_json(add_gmail_account(payload.get("email", ""), payload.get("playlist_url", ""), payload.get("chrome_profile", "Default")))
        if parsed.path == "/api/accounts/remove":
            return self._send_json(remove_gmail_account(payload.get("email", "")))
        if parsed.path == "/api/accounts/sync":
            return self._send_json(sync_gmail_playlists())
        if parsed.path == "/api/download":
            return self._send_json(start_download(payload.get("url", "").strip()))
        if parsed.path == "/api/launch-tool":
            return self._send_json(launch_tool(payload.get("tool", "")))
        if parsed.path == "/api/self-update":
            return self._send_json(perform_self_update())
        if parsed.path == "/api/stop-engine":
            stop_background_engine()
            threading.Timer(0.3, lambda: os._exit(0)).start()
            return self._send_json({"ok": True, "message": "Stopped background PipeWire engine."})
        return self._send_json({"ok": False, "error": "Not found"}, status=404)


def find_free_port(preferred: int = 8765) -> int:
    for port in range(preferred, preferred + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return 0


def main():
    parser = argparse.ArgumentParser(description="MindBlowing Studio Server")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    port = find_free_port(args.port)
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", port), StudioHandler)
    url = f"http://127.0.0.1:{httpd.server_address[1]}"
    print(f"MindBlowing Studio v{APP_VERSION} running at {url}", flush=True)

    # Auto-deploy all presets & start PipeWire background audio enhancement
    ensure_presets_deployed()
    if not args.no_browser:
        apply_easyeffects_preset("LoudnessCrystalEqualizer")
        if shutil.which("google-chrome"):
            subprocess.Popen(["google-chrome", f"--app={url}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        else:
            subprocess.Popen(["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if not args.no_browser:
            stop_background_engine()
        httpd.server_close()


if __name__ == "__main__":
    main()
