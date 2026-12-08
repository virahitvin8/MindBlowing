#!/usr/bin/env python3
"""
MindBlowing — One-Click Audio/Video Enhancement App
Works with: local files, YouTube URLs, network streams, any player output
Auto-detects laptop → installs compatible stack → click to enhance anything
"""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import subprocess
import threading
import json
import os
import sys
import shutil
import urllib.request
import re
from pathlib import Path
from datetime import datetime

APP_DIR = Path(__file__).parent
CONFIG_DIR = Path.home() / ".config" / "mindblowing"
CONFIG_DIR.mkdir(parents=True, exist_ok=True)
STATE_FILE = CONFIG_DIR / "state.json"
LOG_FILE = CONFIG_DIR / "mindblowing.log"

# ──────────────────────────────────────────────────────────────────────────────
# HARDWARE DETECTION & CATALOG MATCHING
# ──────────────────────────────────────────────────────────────────────────────

def detect_hardware():
    """Detect GPU, display server, OS, kernel"""
    hw = {}
    # GPU
    try:
        out = subprocess.check_output(["lspci", "-nn"], text=True)
        vga = [l for l in out.splitlines() if "VGA" in l or "3D" in l][0]
        hw["gpu_raw"] = vga
        if "NVIDIA" in vga and ("RTX 30" in vga or "RTX 40" in vga or "RTX 50" in vga):
            hw["gpu_tier"] = "rtx3060"
        elif "NVIDIA" in vga or "AMD" in vga or "Radeon" in vga:
            hw["gpu_tier"] = "midrange"
        else:
            hw["gpu_tier"] = "integrated"
    except Exception:
        hw["gpu_tier"] = "integrated"
        hw["gpu_raw"] = "Unknown"

    # Display server
    hw["display"] = os.environ.get("XDG_SESSION_TYPE", "x11").lower()
    if hw["display"] not in ("x11", "wayland"):
        hw["display"] = "x11"

    # OS / Kernel
    try:
        with open("/etc/os-release") as f:
            for line in f:
                if line.startswith("VERSION_ID="):
                    hw["os_version"] = line.split("=")[1].strip().strip('"')
                if line.startswith("ID="):
                    hw["os_id"] = line.split("=")[1].strip().strip('"')
    except Exception:
        hw["os_version"] = "24.04"
        hw["os_id"] = "ubuntu"

    try:
        hw["kernel"] = subprocess.check_output(["uname", "-r"], text=True).strip()
        hw["kernel_major"] = int(hw["kernel"].split(".")[0])
    except Exception:
        hw["kernel"] = "6.x"
        hw["kernel_major"] = 6

    # Bluetooth check
    try:
        bt = subprocess.check_output(["pactl", "list", "sinks", "short"], text=True)
        hw["has_bluetooth"] = "bluez" in bt.lower() or "bluetooth" in bt.lower()
    except Exception:
        hw["has_bluetooth"] = False

    return hw


CATALOG = [
    # PILLAR 1: Audio DSP & Spatial
    {"id": "easyeffects", "name": "EasyEffects (Flatpak)", "pillar": 1, "role": "pipewire-dsp",
     "gpu": "none", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "flatpak install -y flathub com.github.wwmm.easyeffects",
     "check": "flatpak list --app | grep -q com.github.wwmm.easyeffects",
     "summary": "Full modular PipeWire DSP rack: EQ, Compressor, Convolver, Bass Enhancer, Crystalizer"},
    {"id": "jdsp4linux", "name": "JDSP4Linux", "pillar": 1, "role": "pipewire-dsp",
     "gpu": "none", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "flatpak install -y flathub io.github.Audio4Linux.JDSP4Linux",
     "check": "flatpak list --app | grep -q JDSP4Linux",
     "summary": "All-in-one JamesDSP: Auto Bass, Soundstage, Partitioned Convolver, AutoEQ"},
    {"id": "camilladsp", "name": "CamillaDSP", "pillar": 1, "role": "pipewire-dsp",
     "gpu": "none", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "cargo install --locked camilladsp 2>/dev/null || echo 'Install Rust first'",
     "check": "command -v camilladsp",
     "summary": "Audiophile IIR+FIR convolution for room correction, crossovers, multi-channel"},
    {"id": "virtual-surround", "name": "Virtual Surround Manager", "pillar": 1, "role": "virtual-surround",
     "gpu": "none", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "flatpak install -y flathub com.github.Berny23.VirtualSurroundManager",
     "check": "flatpak list --app | grep -q VirtualSurroundManager",
     "summary": "HeSuVi HRIR virtual 5.1/7.1 surround sink chaining into EasyEffects"},
    {"id": "pipewire-immersive", "name": "PipeWire Immersive", "pillar": 1, "role": "virtual-surround",
     "gpu": "none", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "git clone https://github.com/EvanSunde/pipewire-immersive ~/.config/pipewire/pipewire-immersive && ln -sf ~/.config/pipewire/pipewire-immersive ~/.config/pipewire/pipewire.conf.d/immersive.conf",
     "check": "test -f ~/.config/pipewire/pipewire.conf.d/immersive.conf",
     "summary": "Lightweight 7.1 surround configs with SADIE II HRIR (<1ms overhead)"},
    {"id": "qpwgraph", "name": "qpwgraph (Patchbay)", "pillar": 1, "role": "routing",
     "gpu": "none", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "sudo apt-get install -y qpwgraph",
     "check": "command -v qpwgraph",
     "summary": "Qt PipeWire patchbay with persistent profiles auto-reconnecting apps/DSPs/visualizers"},
    {"id": "coppwr", "name": "coppwr (Control Center)", "pillar": 1, "role": "routing",
     "gpu": "none", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "cargo install --locked coppwr 2>/dev/null || echo 'Install Rust first'",
     "check": "command -v coppwr",
     "summary": "Low-level Rust/egui PipeWire node inspector & latency profiler"},

    # PILLAR 2: Psychedelic & Audio-Reactive Visuals
    {"id": "projectm", "name": "projectM (Qt)", "pillar": 2, "role": "visualizer",
     "gpu": "integrated", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "sudo apt-get install -y projectm-pulseaudio projectm-qt",
     "check": "command -v projectM-qt",
     "summary": "MilkDrop-compatible visualizer with native PipeWire backend & preset playlists"},
    {"id": "projectm-presets", "name": "projectM Presets (Cream)", "pillar": 2, "role": "visualizer-presets",
     "gpu": "integrated", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "git clone https://github.com/projectM-visualizer/presets-cream-of-the-crop ~/.local/share/projectM/presets",
     "check": "test -d ~/.local/share/projectM/presets",
     "summary": "Curated MilkDrop presets: Fractal, Hypnotic, Supernova, Geometric, Particles"},
    {"id": "radiance", "name": "Radiance (VJ Engine)", "pillar": 2, "role": "vj-engine",
     "gpu": "midrange", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "cargo install --locked radiance 2>/dev/null || echo 'Install Rust + midrange GPU needed'",
     "check": "command -v radiance",
     "summary": "Live VJ engine: loads YouTube/local clips, 150+ WGSL shaders synced to beat detection"},
    {"id": "hydra", "name": "Hydra (WebGL Live Coding)", "pillar": 2, "role": "vj-engine",
     "gpu": "integrated", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "npm create hydra-synth@latest ~/hydra-studio 2>/dev/null || echo 'Node.js needed'",
     "check": "test -d ~/hydra-studio",
     "summary": "Live-codable WebGL video synth with a.fft[] audio reactivity"},
    {"id": "vgalizer", "name": "vgalizer", "pillar": 2, "role": "visualizer",
     "gpu": "integrated", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "cargo install --locked vgalizer 2>/dev/null || echo 'Install Rust first'",
     "check": "command -v vgalizer",
     "summary": "Lightweight DJ visualizer: 25 WGSL effects, beat tracking, terminal editor (~60 FPS on iGPU)"},
    {"id": "cava", "name": "Cava (Terminal Bars)", "pillar": 2, "role": "visualizer",
     "gpu": "none", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "sudo apt-get install -y cava",
     "check": "command -v cava",
     "summary": "Lightweight frequency bar visualizer for terminal/SDL2; works X11 & Wayland"},
    {"id": "obs", "name": "OBS Studio", "pillar": 2, "role": "compositor",
     "gpu": "midrange", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "flatpak install -y flathub com.obsproject.Studio",
     "check": "flatpak list --app | grep -q com.obsproject.Studio",
     "summary": "Real-time video compositor & fullscreen projector with PipeWire capture"},

    # PILLAR 3: Video Shaders, Browser & AI 3D
    {"id": "mpv", "name": "mpv (GPU Player)", "pillar": 3, "role": "video-player",
     "gpu": "integrated", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "sudo apt-get install -y mpv",
     "check": "command -v mpv",
     "summary": "GPU-accelerated player for local files, YouTube, libplacebo GLSL shaders (vo=gpu-next)"},
    {"id": "yt-dlp", "name": "yt-dlp (Stream Extractor)", "pillar": 3, "role": "stream-extractor",
     "gpu": "none", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "pipx install 'yt-dlp[default,curl-cffi]'",
     "check": "command -v yt-dlp",
     "summary": "Powers mpv YouTube playback. Install via pipx (outside apt)"},
    {"id": "iwalton3-shaders", "name": "Default Shader Pack", "pillar": 3, "role": "mpv-shaders",
     "gpu": "integrated", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "git clone https://github.com/iwalton3/default-shader-pack.git ~/.config/mpv/shaders",
     "check": "test -d ~/.config/mpv/shaders && ls ~/.config/mpv/shaders/*.hook >/dev/null 2>&1",
     "summary": "Curated mpv shaders: ArtCNN, FSRCNNX, Anime4K, NNEDI3, AMD FSR, CAS, KrigBilateral"},
    {"id": "artcnn", "name": "ArtCNN Shaders", "pillar": 3, "role": "mpv-shaders",
     "gpu": "midrange", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "git clone https://github.com/Artoriuz/ArtCNN ~/.config/mpv/shaders/ArtCNN",
     "check": "test -d ~/.config/mpv/shaders/ArtCNN",
     "summary": "Modern CNN luma/chroma doublers (C4F16/C4F32) for animated/stylized content"},
    {"id": "mpv-scripts", "name": "mpv Scripts (Visualizer)", "pillar": 3, "role": "mpv-scripts",
     "gpu": "none", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "git clone https://github.com/mfcc64/mpv-scripts ~/.config/mpv/scripts",
     "check": "test -f ~/.config/mpv/scripts/visualizer.lua",
     "summary": "Drop-in Lua scripts: visualizer.lua (showcqt/spectrum), firequalizer15.lua"},
    {"id": "shaderamp", "name": "ShaderAmp (Browser Ext)", "pillar": 3, "role": "browser-ext",
     "gpu": "integrated", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "git clone https://github.com/ArthurTent/ShaderAmp ~/ShaderAmp && echo 'Load unpacked in Chrome/Firefox from ~/ShaderAmp'",
     "check": "test -d ~/ShaderAmp",
     "summary": "Shadertoy-style audio-reactive visualizer for YouTube/Spotify/SoundCloud in browser"},
    {"id": "youtube-ambilight", "name": "YouTube Ambilight (Browser Ext)", "pillar": 3, "role": "browser-ext",
     "gpu": "midrange", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "git clone https://github.com/WesselKroos/youtube-ambilight ~/youtube-ambilight && echo 'Load unpacked in Chrome/Firefox'",
     "check": "test -d ~/youtube-ambilight",
     "summary": "Real-time ambient glow projection around YouTube videos"},
    {"id": "nunif", "name": "nunif (AI 2D→3D)", "pillar": 3, "role": "ai-3d",
     "gpu": "rtx3060", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "pip install nunif 2>/dev/null || echo 'Needs RTX 3060+ for iw3/iw3-desktop'",
     "check": "command -v iw3",
     "summary": "AI 2D-to-stereoscopic-3D: Red/Cyan Anaglyph or Full/Half SBS output"},
    {"id": "depthflow", "name": "DepthFlow (2.5D Parallax)", "pillar": 3, "role": "ai-3d",
     "gpu": "rtx3060", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "pip install depthflow 2>/dev/null || echo 'Needs RTX 3060+'",
     "check": "command -v depthflow",
     "summary": "Ray-marching GLSL converting 2D→seamless 2.5D/3D parallax videos"},

    # PILLAR 4: Reactive & Ambient Lighting
    {"id": "ledfx", "name": "LedFx (Audio→LED)", "pillar": 4, "role": "lighting",
     "gpu": "none", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "pipx install ledfx 2>/dev/null || pip install ledfx",
     "check": "command -v ledfx",
     "summary": "Real-time network audio-to-LED driving WLED/ESP32 strips over Wi-Fi from system audio"},
    {"id": "wled", "name": "WLED (ESP Firmware)", "pillar": 4, "role": "led-firmware",
     "gpu": "none", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "echo 'Flash ESP32/ESP8266 via https://install.wled.me'",
     "check": "echo 'Hardware firmware - check ESP device'",
     "summary": "Official Wi-Fi firmware for ESP32/ESP8266 addressable LEDs with 200+ effects"},
    {"id": "wled-mm", "name": "WLED-MM (Sound Sync Fork)", "pillar": 4, "role": "led-firmware",
     "gpu": "none", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "echo 'Community fork with low-latency UDP sound sync - flash via web installer'",
     "check": "echo 'Hardware firmware'",
     "summary": "Low-latency UDP sound sync & higher effect FPS for sound-reactive setups"},
    {"id": "hyperhdr", "name": "HyperHDR (Ambilight)", "pillar": 4, "role": "lighting",
     "gpu": "none", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "flatpak install -y flathub org.hyperhdr.HyperHDR 2>/dev/null || echo 'Check Flathub'",
     "check": "flatpak list --app | grep -q org.hyperhdr.HyperHDR",
     "summary": "SDR/HDR screen-capture ambient lighting with built-in PipeWire audio spectrum visualizer"},
    {"id": "openrgb", "name": "OpenRGB (RGB Control)", "pillar": 4, "role": "lighting",
     "gpu": "none", "display": "both", "os": "ready", "kernel_ok": True,
     "install": "flatpak install -y flathub org.openrgb.OpenRGB",
     "check": "flatpak list --app | grep -q org.openrgb.OpenRGB",
     "summary": "Vendor-free controller for RGB keyboards, mice, RAM, fans, motherboard LEDs"},
]


def filter_compatible(hw):
    """Return catalog items compatible with detected hardware"""
    gpu_rank = {"none": 0, "integrated": 1, "midrange": 2, "rtx3060": 3}
    user_gpu = gpu_rank.get(hw["gpu_tier"], 1)
    compat = []
    for item in CATALOG:
        # GPU check
        if gpu_rank.get(item["gpu"], 0) > user_gpu:
            continue
        # Display check
        if item["display"] != "both" and item["display"] != hw["display"]:
            continue
        # OS check (simplified)
        if item["os"] == "incompatible":
            continue
        if item["os"] == "avoid":
            continue
        # Kernel check for v4l2loopback (not in this filtered list but keep logic)
        if not item["kernel_ok"] and hw["kernel_major"] >= 7:
            continue
        compat.append(item)
    return compat


# ──────────────────────────────────────────────────────────────────────────────
# INSTALLATION ENGINE
# ──────────────────────────────────────────────────────────────────────────────

class InstallEngine:
    def __init__(self, log_callback, progress_callback):
        self.log = log_callback
        self.progress = progress_callback
        self.running = False

    def run_cmd(self, cmd, shell=True, cwd=None):
        self.log(f"$ {cmd}")
        try:
            result = subprocess.run(cmd, shell=shell, cwd=cwd, capture_output=True, text=True, timeout=300)
            if result.stdout:
                self.log(result.stdout.strip())
            if result.stderr:
                self.log(f"[stderr] {result.stderr.strip()}")
            return result.returncode == 0
        except subprocess.TimeoutExpired:
            self.log("[ERROR] Command timed out")
            return False
        except Exception as e:
            self.log(f"[ERROR] {e}")
            return False

    def install_item(self, item):
        self.log(f"\n=== Installing {item['name']} ===")
        self.log(item["summary"])
        ok = self.run_cmd(item["install"])
        if ok:
            # Verify
            self.log(f"Verifying {item['id']}...")
            verify_ok = self.run_cmd(item["check"])
            if verify_ok:
                self.log(f"✓ {item['name']} installed & verified")
            else:
                self.log(f"⚠ {item['name']} installed but verification unclear")
        else:
            self.log(f"✗ {item['name']} installation failed")
        return ok

    def install_selected(self, items):
        self.running = True
        total = len(items)
        for i, item in enumerate(items, 1):
            if not self.running:
                break
            self.progress(i, total, item["name"])
            self.install_item(item)
        self.progress(total, total, "Done")
        self.running = False

    def stop(self):
        self.running = False


# ──────────────────────────────────────────────────────────────────────────────
# PLAYBACK ENGINE — launches mpv with shaders + audio routing + visualizers
# ──────────────────────────────────────────────────────────────────────────────

class PlaybackEngine:
    def __init__(self, log_callback):
        self.log = log_callback
        self.mpv_process = None
        self.visualizer_processes = []
        self.mpv_socket = "/tmp/mpv-mindblowing-socket"

    def ensure_configs(self):
        """Deploy mpv configs, shaders, scripts, cava config"""
        mpv_dir = Path.home() / ".config" / "mpv"
        mpv_dir.mkdir(parents=True, exist_ok=True)
        (mpv_dir / "shaders").mkdir(exist_ok=True)
        (mpv_dir / "scripts").mkdir(exist_ok=True)

        # mpv.conf optimized for Intel UHD + gpu-next
        mpv_conf = mpv_dir / "mpv.conf"
        mpv_conf.write_text("""# MindBlowing mpv config — optimized for Intel UHD (TGL) + gpu-next
vo=gpu-next
gpu-context=wayland,x11
profile=gpu-hq
profile=fast

# Hardware decoding
hwdec=vaapi
vaapi-device=/dev/dri/renderD128

# Shader chain (toggle with Ctrl+Y / Ctrl+A / Ctrl+F / Ctrl+C / Ctrl+0)
glsl-shader="~~/shaders/SSimDownscaler.glsl"
glsl-shader="~~/shaders/FSRCNNX_x2_56.glsl"
glsl-shader="~~/shaders/Anime4K_Denoise_Bilateral_Mode.glsl"
glsl-shader="~~/shaders/KrigBilateral.glsl"
glsl-shader="~~/shaders/CAS.glsl"

# Audio output → PipeWire (routes through EasyEffects if running)
ao=pulse
audio-device=auto

# Network / yt-dlp
ytdl-format=bestvideo[height<=?1080]+bestaudio/best
ytdl-raw-options-append=cookies-from-browser=chrome

# Performance
vd-lavc-threads=4
opengl-pbo=yes
fbo-format=rgba16hf

# Screenshot / keybinds
screenshot-template=~/Pictures/mpv-%F-%{estimated-frame-number}
""")

        # input.conf with single-key shader toggles
        input_conf = mpv_dir / "input.conf"
        input_conf.write_text("""# MindBlowing keybinds — single key shader toggles
# Video shaders
Ctrl+y cycle-values glsl-shaders "~~/shaders/SSimDownscaler.glsl;~~/shaders/FSRCNNX_x2_56.glsl;~~/shaders/Anime4K_Denoise_Bilateral_Mode.glsl;~~/shaders/KrigBilateral.glsl;~~/shaders/CAS.glsl" ""
Ctrl+a cycle-values glsl-shaders "" "~~/shaders/SSimDownscaler.glsl;~~/shaders/FSRCNNX_x2_56.glsl;~~/shaders/Anime4K_Denoise_Bilateral_Mode.glsl;~~/shaders/KrigBilateral.glsl;~~/shaders/CAS.glsl"
Ctrl+f cycle-values glsl-shaders "~~/shaders/ArtCNN/C4F16.glsl" ""
Ctrl+c cycle-values glsl-shaders "~~/shaders/Anime4K_Upscale_CNN_M_x2_Deblur.glsl" ""
Ctrl+0 set glsl-shaders ""

# Audio visualizer (built-in mpv scripts)
v cycle-values script-opts visualizer-enable yes no
V cycle-values script-opts visualizer-mode spectrum waveform

# Playback
SPACE cycle pause
LEFT seek -10
RIGHT seek 10
UP volume 5
DOWN volume -5
f cycle fullscreen
q quit

# Screenshot
s screenshot
S screenshot video
""")

        # Deploy shaders from submodule if exists
        shader_src = APP_DIR / "repos" / "iwalton3-default-shader-pack" / "shaders"
        if shader_src.exists():
            for f in shader_src.glob("*"):
                shutil.copy2(f, mpv_dir / "shaders" / f.name)

        # Deploy mpv scripts from submodule
        script_src = APP_DIR / "repos" / "mfcc64-mpv-scripts"
        if script_src.exists():
            for f in script_src.glob("*.lua"):
                shutil.copy2(f, mpv_dir / "scripts" / f.name)

        # cava config
        cava_dir = Path.home() / ".config" / "cava"
        cava_dir.mkdir(parents=True, exist_ok=True)
        cava_config = cava_dir / "config"
        cava_config.write_text("""[general]
framerate = 60
autosens = 1
overshoot = 20
integral = 50
gravity = 10
lower_cut_off = 50
upper_cut_off = 15000

[input]
method = pipewire
source = auto

[output]
method = raw
channels = stereo
data_format = ascii
ascii_max_range = 20
bar_delimiter = 59
bar_width = 4
bar_spacing = 1
gradient = 1
gradient_count = 8
gradient_color_1 = '#ff0066'
gradient_color_2 = '#ff3300'
gradient_color_3 = '#ffcc00'
gradient_color_4 = '#33ff33'
gradient_color_5 = '#00ffff'
gradient_color_6 = '#0066ff'
gradient_color_7 = '#cc00ff'
gradient_color_8 = '#ff0099'

[eq]
1 = 1.0
2 = 1.0
3 = 1.0
4 = 1.0
5 = 1.0
6 = 1.0
7 = 1.0
8 = 1.0
""")

        self.log("✓ Configs deployed (mpv, cava)")

    def play(self, source):
        """Play source (file path or URL) with full enhancement stack"""
        self.ensure_configs()

        # Start EasyEffects if not running (for audio DSP)
        self.start_easyeffects()

        # Start cava in a terminal for audio visualization
        self.start_cava()

        # Launch mpv with IPC socket for control
        self.log(f"\n▶ Playing: {source}")
        cmd = [
            "mpv",
            f"--input-ipc-server={self.mpv_socket}",
            "--force-window=immediate",
            "--keep-open=yes",
            source
        ]
        try:
            self.mpv_process = subprocess.Popen(cmd)
            self.log(f"✓ mpv started (PID: {self.mpv_process.pid})")
        except Exception as e:
            self.log(f"✗ Failed to start mpv: {e}")

    def start_easyeffects(self):
        """Launch EasyEffects in background if not running"""
        try:
            result = subprocess.run(["pgrep", "-x", "easyeffects"], capture_output=True)
            if result.returncode != 0:
                subprocess.Popen(["flatpak", "run", "com.github.wwmm.easyeffects", "--gapplication-service"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.log("✓ EasyEffects started")
            else:
                self.log("✓ EasyEffects already running")
        except Exception as e:
            self.log(f"⚠ EasyEffects start failed: {e}")

    def start_cava(self):
        """Start cava in a new terminal window for audio bars"""
        try:
            # Try to open in a terminal
            for term in ["gnome-terminal", "konsole", "xfce4-terminal", "tilix", "alacritty", "kitty", "xterm"]:
                if shutil.which(term):
                    if term == "xterm":
                        subprocess.Popen([term, "-e", "cava"])
                    else:
                        subprocess.Popen([term, "--", "cava"])
                    self.log(f"✓ cava started in {term}")
                    return
            self.log("⚠ No terminal found for cava (run 'cava' manually)")
        except Exception as e:
            self.log(f"⚠ cava start failed: {e}")

    def stop_all(self):
        """Stop mpv and visualizers"""
        if self.mpv_process:
            self.mpv_process.terminate()
            self.mpv_process = None
            self.log("■ mpv stopped")
        for p in self.visualizer_processes:
            try:
                p.terminate()
            except Exception:
                pass
        self.visualizer_processes.clear()

    def send_mpv_cmd(self, cmd):
        """Send JSON IPC command to mpv"""
        import socket
        try:
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            sock.connect(self.mpv_socket)
            sock.send((json.dumps(cmd) + "\n").encode())
            sock.close()
        except Exception as e:
            self.log(f"IPC error: {e}")


# ──────────────────────────────────────────────────────────────────────────────
# MAIN GUI APPLICATION
# ──────────────────────────────────────────────────────────────────────────────

class MindBlowingApp:
    def __init__(self, root):
        self.root = root
        self.root.title("MindBlowing — Audio/Video Enhancement Stack")
        self.root.geometry("1100x750")
        self.root.minsize(900, 600)

        self.hw = detect_hardware()
        self.compat = filter_compatible(self.hw)
        self.install_engine = None
        self.playback_engine = PlaybackEngine(self.log)
        self.selected_items = set()
        self.recent_files = self.load_recent()

        self.build_ui()
        self.refresh_compat_list()
        self.log(f"MindBlowing started on {self.hw['os_id'].title()} {self.hw['os_version']} | GPU: {self.hw['gpu_tier']} ({self.hw['gpu_raw']}) | Display: {self.hw['display'].upper()} | Kernel: {self.hw['kernel']}")

    def build_ui(self):
        # Menu bar
        menubar = tk.Menu(self.root)
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Open File...", command=self.open_file)
        file_menu.add_command(label="Open URL...", command=self.open_url_dialog)
        file_menu.add_separator()
        file_menu.add_command(label="Recent Files", command=self.show_recent)
        file_menu.add_separator()
        file_menu.add_command(label="Quit", command=self.root.quit)
        menubar.add_cascade(label="File", menu=file_menu)

        tools_menu = tk.Menu(menubar, tearoff=0)
        tools_menu.add_command(label="Run Conflict Check", command=self.run_conflict_check)
        tools_menu.add_command(label="Open qpwgraph (Patchbay)", command=lambda: self.run_cmd("qpwgraph"))
        tools_menu.add_command(label="Open EasyEffects", command=lambda: self.run_cmd("flatpak run com.github.wwmm.easyeffects"))
        tools_menu.add_command(label="Open ShaderAmp Folder", command=lambda: self.run_cmd("xdg-open ~/ShaderAmp"))
        menubar.add_cascade(label="Tools", menu=tools_menu)

        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label="Keyboard Shortcuts", command=self.show_shortcuts)
        help_menu.add_command(label="About", command=self.show_about)
        menubar.add_cascade(label="Help", menu=help_menu)
        self.root.config(menu=menubar)

        # Main paned window
        main_pane = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        main_pane.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        # LEFT: Component Catalog
        left_frame = ttk.Frame(main_pane)
        main_pane.add(left_frame, weight=2)

        # Hardware info bar
        hw_frame = ttk.LabelFrame(left_frame, text="Detected Hardware", padding=8)
        hw_frame.pack(fill=tk.X, pady=(0, 8))
        hw_text = f"GPU: {self.hw['gpu_tier'].title()} ({self.hw['gpu_raw'][:60]})  |  Display: {self.hw['display'].upper()}  |  OS: {self.hw['os_id'].title()} {self.hw['os_version']}  |  Kernel: {self.hw['kernel']}  |  Bluetooth: {'Yes' if self.hw['has_bluetooth'] else 'No'}"
        ttk.Label(hw_frame, text=hw_text, font=("Monospace", 9)).pack(anchor=tk.W)

        # Filter controls
        filter_frame = ttk.Frame(left_frame)
        filter_frame.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(filter_frame, text="Pillar:").pack(side=tk.LEFT)
        self.pillar_var = tk.StringVar(value="all")
        pillar_combo = ttk.Combobox(filter_frame, textvariable=self.pillar_var, width=12, state="readonly",
                                     values=["all", "1: Audio DSP", "2: Visuals", "3: Video/AI", "4: Lighting"])
        pillar_combo.pack(side=tk.LEFT, padx=4)
        pillar_combo.bind("<<ComboboxSelected>>", lambda e: self.refresh_compat_list())

        ttk.Label(filter_frame, text="Search:").pack(side=tk.LEFT, padx=(12, 0))
        self.search_var = tk.StringVar()
        search_entry = ttk.Entry(filter_frame, textvariable=self.search_var, width=20)
        search_entry.pack(side=tk.LEFT, padx=4)
        search_entry.bind("<KeyRelease>", lambda e: self.refresh_compat_list())

        ttk.Button(filter_frame, text="Select All Visible", command=self.select_all_visible).pack(side=tk.LEFT, padx=8)
        ttk.Button(filter_frame, text="Clear Selection", command=self.clear_selection).pack(side=tk.LEFT)

        # Component list with checkboxes
        list_frame = ttk.LabelFrame(left_frame, text=f"Compatible Components ({len(self.compat)} shown)", padding=4)
        list_frame.pack(fill=tk.BOTH, expand=True)

        self.canvas = tk.Canvas(list_frame, borderwidth=0, highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.canvas.yview)
        self.scrollable_frame = ttk.Frame(self.canvas)

        self.scrollable_frame.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Install button
        install_frame = ttk.Frame(left_frame)
        install_frame.pack(fill=tk.X, pady=8)
        self.install_btn = ttk.Button(install_frame, text="🚀 Install Selected Components", command=self.start_install, style="Accent.TButton")
        self.install_btn.pack(fill=tk.X, ipady=8)

        # RIGHT: Playback & Logs
        right_frame = ttk.Frame(main_pane)
        main_pane.add(right_frame, weight=1)

        # Playback controls
        play_frame = ttk.LabelFrame(right_frame, text="Play Anything", padding=8)
        play_frame.pack(fill=tk.X, pady=(0, 8))

        ttk.Label(play_frame, text="File / YouTube URL / Network Stream:").pack(anchor=tk.W)
        input_frame = ttk.Frame(play_frame)
        input_frame.pack(fill=tk.X, pady=4)
        self.url_var = tk.StringVar()
        url_entry = ttk.Entry(input_frame, textvariable=self.url_var, font=("Monospace", 10))
        url_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))
        url_entry.bind("<Return>", lambda e: self.play_source())
        ttk.Button(input_frame, text="Browse", command=self.open_file).pack(side=tk.LEFT, padx=2)
        ttk.Button(input_frame, text="Play", command=self.play_source, style="Accent.TButton").pack(side=tk.LEFT)

        # Quick actions
        quick_frame = ttk.Frame(play_frame)
        quick_frame.pack(fill=tk.X, pady=8)
        ttk.Button(quick_frame, text="🎬 Open Video File", command=self.open_file).pack(side=tk.LEFT, padx=2, fill=tk.X, expand=True)
        ttk.Button(quick_frame, text="🔗 Paste & Play URL", command=self.open_url_dialog).pack(side=tk.LEFT, padx=2, fill=tk.X, expand=True)
        ttk.Button(quick_frame, text="⏹ Stop All", command=self.stop_playback).pack(side=tk.LEFT, padx=2, fill=tk.X, expand=True)

        # Shader toggles
        shader_frame = ttk.LabelFrame(right_frame, text="Shader Quick Toggles (mpv keys)", padding=8)
        shader_frame.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(shader_frame, text="Ctrl+Y=Cycle Shaders  |  Ctrl+A=All On/Off  |  Ctrl+F=ArtCNN  |  Ctrl+C=Anime4K  |  Ctrl+0=Off").pack(anchor=tk.W)
        btn_frame = ttk.Frame(shader_frame)
        btn_frame.pack(fill=tk.X, pady=4)
        for label, cmd in [("Cycle Shaders", '["set", "glsl-shaders", ""]'), ("ArtCNN", '["set", "glsl-shaders", "~~/shaders/ArtCNN/C4F16.glsl"]'), ("Anime4K", '["set", "glsl-shaders", "~~/shaders/Anime4K_Upscale_CNN_M_x2_Deblur.glsl"]'), ("Off", '["set", "glsl-shaders", ""]')]:
            ttk.Button(btn_frame, text=label, command=lambda c=cmd: self.playback_engine.send_mpv_cmd(json.loads(c))).pack(side=tk.LEFT, padx=2, fill=tk.X, expand=True)

        # Audio routing
        audio_frame = ttk.LabelFrame(right_frame, text="Audio Routing", padding=8)
        audio_frame.pack(fill=tk.X, pady=(0, 8))
        ttk.Button(audio_frame, text="🔀 Open qpwgraph (Patchbay)", command=lambda: self.run_cmd("qpwgraph")).pack(fill=tk.X, pady=2)
        ttk.Button(audio_frame, text="🎛 Open EasyEffects", command=lambda: self.run_cmd("flatpak run com.github.wwmm.easyeffects")).pack(fill=tk.X, pady=2)
        ttk.Button(audio_frame, text="📊 Start cava (Terminal Bars)", command=self.playback_engine.start_cava).pack(fill=tk.X, pady=2)

        # Log console
        log_frame = ttk.LabelFrame(right_frame, text="Log Console", padding=4)
        log_frame.pack(fill=tk.BOTH, expand=True)
        self.log_text = scrolledtext.ScrolledText(log_frame, height=12, font=("Monospace", 9), bg="#1e1e1e", fg="#d4d4d4", insertbackground="white")
        self.log_text.pack(fill=tk.BOTH, expand=True)
        self.log_text.config(state=tk.DISABLED)

        # Status bar
        self.status_var = tk.StringVar(value="Ready")
        status_bar = ttk.Label(self.root, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W, padding=4)
        status_bar.pack(fill=tk.X, side=tk.BOTTOM)

        # Style
        style = ttk.Style()
        style.configure("Accent.TButton", font=("TkDefaultFont", 10, "bold"))

        # Bind mousewheel to canvas
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

    def _on_mousewheel(self, event):
        self.canvas.yview_scroll(int(-1*(event.delta/120)), "units")

    def log(self, msg):
        self.log_text.config(state=tk.NORMAL)
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.insert(tk.END, f"[{timestamp}] {msg}\n")
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)
        # Also write to file
        try:
            with open(LOG_FILE, "a") as f:
                f.write(f"[{timestamp}] {msg}\n")
        except Exception:
            pass

    def refresh_compat_list(self):
        for widget in self.scrollable_frame.winfo_children():
            widget.destroy()

        pillar_filter = self.pillar_var.get()
        search = self.search_var.get().lower()

        shown = 0
        for item in self.compat:
            if pillar_filter != "all":
                pillar_num = pillar_filter.split(":")[0]
                if str(item["pillar"]) != pillar_num:
                    continue
            if search and search not in item["name"].lower() and search not in item["summary"].lower() and search not in item["id"].lower():
                continue

            shown += 1
            row = ttk.Frame(self.scrollable_frame)
            row.pack(fill=tk.X, pady=2, padx=4)

            var = tk.BooleanVar(value=item["id"] in self.selected_items)
            cb = ttk.Checkbutton(row, variable=var, command=lambda i=item, v=var: self.toggle_select(i, v))
            cb.pack(side=tk.LEFT)

            info_frame = ttk.Frame(row)
            info_frame.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=8)

            pillar_colors = {1: "#4CAF50", 2: "#2196F3", 3: "#FF9800", 4: "#E91E63"}
            color = pillar_colors.get(item["pillar"], "#666")
            pillar_label = tk.Label(info_frame, text=f"P{item['pillar']}", bg=color, fg="white", font=("TkDefaultFont", 7, "bold"), padx=4, pady=1)
            pillar_label.pack(side=tk.LEFT)

            name_label = tk.Label(info_frame, text=item["name"], font=("TkDefaultFont", 9, "bold"))
            name_label.pack(side=tk.LEFT, padx=6)

            summary_label = tk.Label(info_frame, text=item["summary"][:80] + ("..." if len(item["summary"]) > 80 else ""), fg="#666", font=("TkDefaultFont", 8))
            summary_label.pack(side=tk.LEFT)

            # Install status indicator
            try:
                result = subprocess.run(item["check"], shell=True, capture_output=True)
                status = "✓ Installed" if result.returncode == 0 else "○ Not installed"
                status_color = "#4CAF50" if result.returncode == 0 else "#FF9800"
            except Exception:
                status = "? Unknown"
                status_color = "#666"
            status_label = tk.Label(row, text=status, fg=status_color, font=("TkDefaultFont", 8))
            status_label.pack(side=tk.RIGHT, padx=8)

        # Update list frame title
        for widget in self.scrollable_frame.master.master.winfo_children():
            if isinstance(widget, ttk.LabelFrame) and "Compatible Components" in widget.cget("text"):
                widget.config(text=f"Compatible Components ({shown} shown)")

    def toggle_select(self, item, var):
        if var.get():
            self.selected_items.add(item["id"])
        else:
            self.selected_items.discard(item["id"])
        self.update_install_button()

    def select_all_visible(self):
        pillar_filter = self.pillar_var.get()
        search = self.search_var.get().lower()
        for item in self.compat:
            if pillar_filter != "all":
                pillar_num = pillar_filter.split(":")[0]
                if str(item["pillar"]) != pillar_num:
                    continue
            if search and search not in item["name"].lower() and search not in item["summary"].lower() and search not in item["id"].lower():
                continue
            self.selected_items.add(item["id"])
        self.refresh_compat_list()

    def clear_selection(self):
        self.selected_items.clear()
        self.refresh_compat_list()

    def update_install_button(self):
        count = len(self.selected_items)
        self.install_btn.config(text=f"🚀 Install {count} Selected Component{'s' if count != 1 else ''}")

    def start_install(self):
        if not self.selected_items:
            messagebox.showinfo("Nothing Selected", "Select components to install first.")
            return

        items_to_install = [item for item in self.compat if item["id"] in self.selected_items]
        self.install_btn.config(state=tk.DISABLED)
        self.status_var.set("Installing...")

        def progress(current, total, name):
            self.root.after(0, lambda: self.status_var.set(f"Installing {current}/{total}: {name}"))

        self.install_engine = InstallEngine(self.log, progress)
        thread = threading.Thread(target=self.install_engine.install_selected, args=(items_to_install,), daemon=True)
        thread.start()

        def check_done():
            if thread.is_alive():
                self.root.after(500, check_done)
            else:
                self.install_btn.config(state=tk.NORMAL)
                self.status_var.set("Installation complete")
                self.refresh_compat_list()
        check_done()

    def open_file(self):
        path = filedialog.askopenfilename(
            title="Open Video/Audio File",
            filetypes=[("Media Files", "*.mp4 *.mkv *.webm *.avi *.mov *.flv *.mp3 *.flac *.wav *.m4a *.opus"),
                       ("All Files", "*.*")]
        )
        if path:
            self.add_recent(path)
            self.url_var.set(path)
            self.play_source()

    def open_url_dialog(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Paste URL")
        dialog.geometry("500x120")
        dialog.transient(self.root)
        dialog.grab_set()
        ttk.Label(dialog, text="YouTube / Twitch / Vimeo / Direct Stream URL:").pack(pady=8)
        url_var = tk.StringVar()
        entry = ttk.Entry(dialog, textvariable=url_var, width=60, font=("Monospace", 10))
        entry.pack(pady=4, padx=12)
        entry.focus()
        def on_ok():
            url = url_var.get().strip()
            if url:
                self.url_var.set(url)
                self.play_source()
            dialog.destroy()
        ttk.Button(dialog, text="Play", command=on_ok).pack(pady=4)
        entry.bind("<Return>", lambda e: on_ok())

    def play_source(self):
        source = self.url_var.get().strip()
        if not source:
            messagebox.showinfo("No Source", "Enter a file path or URL first.")
            return
        if os.path.exists(source):
            self.add_recent(source)
        self.playback_engine.play(source)
        self.status_var.set(f"Playing: {source[:60]}...")

    def stop_playback(self):
        self.playback_engine.stop_all()
        self.status_var.set("Stopped")

    def add_recent(self, path):
        if path in self.recent_files:
            self.recent_files.remove(path)
        self.recent_files.insert(0, path)
        self.recent_files = self.recent_files[:20]
        self.save_recent()

    def show_recent(self):
        if not self.recent_files:
            messagebox.showinfo("Recent Files", "No recent files.")
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("Recent Files")
        dialog.geometry("600x400")
        dialog.transient(self.root)
        listbox = tk.Listbox(dialog, font=("Monospace", 10))
        listbox.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)
        for f in self.recent_files:
            listbox.insert(tk.END, f)
        def on_double(event):
            sel = listbox.curselection()
            if sel:
                path = self.recent_files[sel[0]]
                self.url_var.set(path)
                self.play_source()
                dialog.destroy()
        listbox.bind("<Double-Button-1>", on_double)

    def run_conflict_check(self):
        script = APP_DIR / "scripts" / "check-conflicts.sh"
        if script.exists():
            def run():
                self.log("\n=== Running Conflict Check ===")
                try:
                    result = subprocess.run(["bash", str(script)], capture_output=True, text=True, timeout=30)
                    self.log(result.stdout)
                    if result.stderr:
                        self.log(f"[stderr] {result.stderr}")
                except Exception as e:
                    self.log(f"Error: {e}")
            threading.Thread(target=run, daemon=True).start()
        else:
            messagebox.showerror("Not Found", "check-conflicts.sh not found in scripts/")

    def run_cmd(self, cmd):
        try:
            subprocess.Popen(cmd, shell=True)
            self.log(f"Launched: {cmd}")
        except Exception as e:
            self.log(f"Failed to launch {cmd}: {e}")

    def show_shortcuts(self):
        msg = """MindBlowing Keyboard Shortcuts (in mpv window):

Video Shaders:
  Ctrl+Y    Cycle through shader chain
  Ctrl+A    Toggle all shaders on/off
  Ctrl+F    ArtCNN (CNN upscaler)
  Ctrl+C    Anime4K (anime upscaler)
  Ctrl+0    Disable all shaders

Audio Visualizer (mpv scripts):
  V         Toggle visualizer on/off
  Shift+V   Cycle visualizer mode (spectrum/waveform)

Playback:
  Space     Pause/Play
  ←/→       Seek -10s / +10s
  ↑/↓       Volume +5% / -5%
  F         Toggle fullscreen
  Q         Quit
  S         Screenshot
  Shift+S   Screenshot (video frame)

This App:
  Ctrl+O    Open file
  Ctrl+U    Open URL
  Escape    Stop playback"""
        messagebox.showinfo("Keyboard Shortcuts", msg)

    def show_about(self):
        msg = f"""MindBlowing — Audio/Video Enhancement Stack
Version: 1.0 (Blueprint 1 + Full Catalog)

Detected Hardware:
  GPU: {self.hw['gpu_tier'].title()} ({self.hw['gpu_raw'][:50]})
  Display: {self.hw['display'].upper()}
  OS: {self.hw['os_id'].title()} {self.hw['os_version']}
  Kernel: {self.hw['kernel']}
  Bluetooth: {'Available' if self.hw['has_bluetooth'] else 'Not detected'}

Compatible Components: {len(self.compat)} of {len(CATALOG)} catalog items

Built for: Intel UHD (TGL) / X11 / Winux (Ubuntu 24.04 base)
Stack: PipeWire + EasyEffects + mpv + shaders + visualizers

Repo: https://github.com/virahitvin8/MindBlowing"""
        messagebox.showinfo("About MindBlowing", msg)

    def load_recent(self):
        try:
            with open(STATE_FILE) as f:
                data = json.load(f)
                return data.get("recent", [])
        except Exception:
            return []

    def save_recent(self):
        try:
            with open(STATE_FILE, "w") as f:
                json.dump({"recent": self.recent_files}, f)
        except Exception:
            pass

    def on_close(self):
        self.playback_engine.stop_all()
        if self.install_engine:
            self.install_engine.stop()
        self.root.destroy()


def main():
    root = tk.Tk()
    app = MindBlowingApp(root)
    root.protocol("WM_DELETE_WINDOW", app.on_close)
    root.mainloop()


if __name__ == "__main__":
    main()