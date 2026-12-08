#!/usr/bin/env python3
"""MindBlowing Studio — Local backend for media enhancement, playback, downloads, and hardware suitability."""

import argparse
import http.server
import json
import os
import platform
import shutil
import socket
import socketserver
import subprocess
import threading
import time
import urllib.parse
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "web"
CATALOG_PATH = WEB_DIR / "catalog.json"
DOWNLOAD_DIR = Path.home() / "Videos" / "MindBlowing"

DOWNLOAD_JOBS: dict[str, dict] = {}
JOBS_LOCK = threading.Lock()

SHADER_PRESETS = {
    "youtube": [
        "~~/shaders/CAS-scaled.glsl",
        "~~/shaders/noise_static_luma.hook",
    ],
    "anime": [
        "~~/shaders/ArtCNN_C4F16.glsl",
    ],
    "liveaction": [
        "~~/shaders/FSRCNNX_x2_8-0-4-1.glsl",
    ],
    "fsr": [
        "~~/shaders/FSR.glsl",
        "~~/shaders/CAS-scaled.glsl",
    ],
    "anime4k_fast": [
        "~~/shaders/Anime4K_Clamp_Highlights.glsl",
        "~~/shaders/Anime4K_Restore_CNN_S.glsl",
        "~~/shaders/Anime4K_Upscale_CNN_x2_S.glsl",
    ],
    "none": [],
}


def detect_system() -> dict:
    """Detect OS, display server, GPU, kernel, and installed MindBlowing tools."""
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

    has_easyeffects = False
    if has_cmd("easyeffects"):
        has_easyeffects = True
    elif has_cmd("flatpak"):
        try:
            out = subprocess.check_output(["flatpak", "list", "--app"], text=True, stderr=subprocess.DEVNULL)
            has_easyeffects = "com.github.wwmm.easyeffects" in out
        except Exception:
            pass

    ytdlp_path = shutil.which("yt-dlp") or ""
    return {
        "os": platform.platform(),
        "kernel": kernel,
        "display_server": session,
        "desktop": desktop,
        "gpu_info": gpu_info,
        "gpu_tier": gpu_tier,
        "tools": {
            "mpv": has_cmd("mpv"),
            "yt-dlp": bool(ytdlp_path),
            "yt-dlp_path": ytdlp_path,
            "yt-dlp_outside_apt": bool(ytdlp_path and not ytdlp_path.startswith("/usr/bin/")),
            "easyeffects": has_easyeffects,
            "cava": has_cmd("cava"),
            "qpwgraph": has_cmd("qpwgraph"),
            "pipewire": has_cmd("pipewire"),
            "flatpak": has_cmd("flatpak"),
        },
        "download_dir": str(DOWNLOAD_DIR),
    }


def open_file_dialog() -> str:
    """Open native Linux file picker via kdialog or zenity."""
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


def launch_mpv(target: str, shader_key: str, use_visualizer: bool, use_eq: bool) -> dict:
    """Launch mpv with selected GLSL shaders and Lua scripts."""
    if not target:
        return {"ok": False, "error": "Please enter a URL or choose a local file."}
    if not shutil.which("mpv"):
        return {"ok": False, "error": "mpv is not installed."}

    shaders = SHADER_PRESETS.get(shader_key, [])
    cmd = ["mpv", "--force-window=yes", "--vo=gpu-next", "--profile=fast", "--ao=pipewire"]
    if shaders:
        cmd.append(f"--glsl-shaders={':'.join(shaders)}")
    else:
        cmd.append("--glsl-shaders=")

    scripts_dir = Path.home() / ".config" / "mpv" / "scripts"
    if use_visualizer and (scripts_dir / "visualizer.lua").exists():
        cmd.append(f"--script={scripts_dir / 'visualizer.lua'}")
    if use_eq and (ROOT_DIR / "repos" / "mfcc64-mpv-scripts" / "firequalizer15.lua").exists():
        cmd.append(f"--script={ROOT_DIR / 'repos' / 'mfcc64-mpv-scripts' / 'firequalizer15.lua'}")

    cmd.append(target)
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return {"ok": True, "command": " ".join(cmd)}


def start_download(url: str) -> dict:
    """Download video/audio via yt-dlp into ~/Videos/MindBlowing."""
    if not url:
        return {"ok": False, "error": "No URL provided."}
    ytdlp = shutil.which("yt-dlp")
    if not ytdlp:
        return {"ok": False, "error": "yt-dlp not found in PATH."}

    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    job_id = str(int(time.time() * 1000))
    with JOBS_LOCK:
        DOWNLOAD_JOBS[job_id] = {"id": job_id, "url": url, "status": "downloading", "progress": "Starting...", "file": ""}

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
                if rc != 0:
                    DOWNLOAD_JOBS[job_id]["progress"] = f"Failed (exit {rc}): {last_line}"
                else:
                    DOWNLOAD_JOBS[job_id]["progress"] = f"Saved to {DOWNLOAD_DIR}"
        except Exception as exc:
            with JOBS_LOCK:
                DOWNLOAD_JOBS[job_id]["status"] = "error"
                DOWNLOAD_JOBS[job_id]["progress"] = str(exc)

    threading.Thread(target=worker, daemon=True).start()
    return {"ok": True, "job_id": job_id}


def launch_tool(tool: str) -> dict:
    """Launch a MindBlowing companion tool."""
    if tool == "easyeffects":
        if shutil.which("easyeffects"):
            subprocess.Popen(["easyeffects"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            return {"ok": True}
        if shutil.which("flatpak"):
            subprocess.Popen(["flatpak", "run", "com.github.wwmm.easyeffects"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            return {"ok": True}
        return {"ok": False, "error": "EasyEffects is not installed."}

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
        return {"ok": False, "error": "No terminal emulator found to launch cava."}

    if tool == "hydra":
        subprocess.Popen(["xdg-open", "https://hydra.ojack.xyz/"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return {"ok": True}

    if tool == "downloads_dir":
        DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
        subprocess.Popen(["xdg-open", str(DOWNLOAD_DIR)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return {"ok": True}

    return {"ok": False, "error": f"Unknown tool: {tool}"}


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
        return super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        payload = self._read_json()
        if parsed.path == "/api/browse":
            return self._send_json({"path": open_file_dialog()})
        if parsed.path == "/api/play":
            res = launch_mpv(
                payload.get("target", "").strip(),
                payload.get("shader", "youtube"),
                bool(payload.get("visualizer", False)),
                bool(payload.get("eq", False)),
            )
            return self._send_json(res)
        if parsed.path == "/api/download":
            return self._send_json(start_download(payload.get("url", "").strip()))
        if parsed.path == "/api/launch-tool":
            return self._send_json(launch_tool(payload.get("tool", "")))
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
    actual_port = httpd.server_address[1]
    url = f"http://127.0.0.1:{actual_port}"
    print(f"MindBlowing Studio running at {url}", flush=True)

    if not args.no_browser:
        if shutil.which("google-chrome"):
            subprocess.Popen(["google-chrome", f"--app={url}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        else:
            subprocess.Popen(["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
