# MindBlowing — Linux Audio, Psychedelic Visuals, Video Enhancement & Reactive Lighting

An open-source Linux multimedia rig built from verified Git repositories across four PipeWire-compatible pillars, featuring **Blueprint 1 (Fast Daily Mint / Ubuntu Laptop Stack)** as git submodules + turnkey configs, a 7-point **Conflict-Avoidance Checker**, and an interactive **Master Stack Builder & Compatibility Matrix** web app.

## What's Inside

- **`repos/` (Git Submodules — Blueprint 1 Core)**
  - `Digitalone1-EasyEffects-Presets` — EasyEffects 8.0+ `LoudnessCrystalEqualizer.json` & `LoudnessEqualizer.json` for small laptop speakers
  - `M0Rf30-easyeffects-presets` — 41 HeSuVi true-stereo `.irs` presets, LibreAtmos, EFOtech crossfeed, and GentleDynamics
  - `iwalton3-default-shader-pack` — Curated `mpv` GLSL shaders (ArtCNN, FSRCNNX, Anime4K, NNEDI3, AMD FSR, CAS, KrigBilateral, SSimDownscaler)
  - `mfcc64-mpv-scripts` — `visualizer.lua` and `firequalizer15.lua` for audio-only `mpv` playback
  - `karlstav-cava` — Lightweight PipeWire frequency bar visualizer (X11 & Wayland)
  - `ArthurTent-ShaderAmp` — Shadertoy-style browser audio-reactive visualizer for YouTube, Spotify, and SoundCloud
- **`configs/`**
  - `mpv/mpv.conf` & `mpv/input.conf` — Tuned for `vo=gpu-next` / `profile=fast` on integrated laptop GPUs with single-key shader toggles (`Ctrl+Y`, `Ctrl+A`, `Ctrl+F`, `Ctrl+C`, `Ctrl+0`, `v`)
  - `cava/config` — Native PipeWire (`method = pipewire`) with psychedelic gradient colors
- **`scripts/`**
  - `install-blueprint1.sh` — Installs/verifies `mpv`, `yt-dlp` (via `pipx`, outside apt), `easyeffects` (Flatpak), `cava`, `qpwgraph`, and deploys all presets, shaders, scripts, and configs (`--dry-run` supported)
  - `check-conflicts.sh` — Runs the 7-point Ubuntu 24.04 / Linux Mint 22+ Conflict-Avoidance Checklist
- **`web/`**
  - Interactive **Master Stack Builder & Compatibility Matrix** (`index.html`, `app.js`, `styles.css`, `catalog.json`) covering all 4 pillars, 3 blueprints, X11/Wayland filtering, GPU tier checks, live conflict alerts, and clone-script/JSON export

## Quick Start (Ubuntu 24.04+ / Linux Mint 22+ / Winux)

```bash
git clone --recurse-submodules https://github.com/virahitvin8/MindBlowing.git
cd MindBlowing

# Preview changes first
./scripts/install-blueprint1.sh --dry-run

# Deploy Blueprint 1
./scripts/install-blueprint1.sh

# Verify no PipeWire or display-server conflicts
./scripts/check-conflicts.sh
```

## Launch the MindBlowing Studio Desktop App

Click **MindBlowing Studio** on your Desktop / App Menu, or run:

```bash
./app/launch.sh
```

This opens a standalone **MindBlowing Studio** window where you can:
- **Paste any YouTube / movie URL or browse a local file**, pick an Intel-UHD-tuned **GLSL shader** (`CAS + Grain`, `ArtCNN C4F16`, `FSRCNNX`, `AMD FSR`, `Anime4K`), toggle `visualizer.lua` / `firequalizer15.lua`, and click **Play & Enhance Now** (or **Download Video** to `~/Videos/MindBlowing`).
- **One-click launch** EasyEffects DSP, `cava` spectrum, `qpwgraph` routing, or Hydra WebGL Synth.
- **Inspect Laptop Suitability (44 Catalogs)** evaluated against your live GPU, X11/Wayland session, and kernel.

## 7-Point Conflict-Avoidance Rules

1. **Run only one system-wide PipeWire DSP at a time** (EasyEffects, JamesDSP, SauceFX, FxLinux, Resona, or CamillaDSP).
2. **Never set EasyEffects' virtual sink as your default OS output** — keep your hardware speaker/headphone sink as default.
3. **Match preset directories to EasyEffects 8.0+** (`~/.var/app/com.github.wwmm.easyeffects/data/easyeffects/output`).
4. **Check PipeWire quantum / DeepFilterNet** if YouTube audio stutters.
5. **Install `yt-dlp` outside `apt`** (`pipx install "yt-dlp[default,curl-cffi]"` or `~/.local/bin/yt-dlp_linux`).
6. **Respect display-server boundaries** (`glava` = X11 only; `vibe` = Wayland `wlr-layer-shell` only; `cava`, `vgalizer`, `frontend-qt` = both).
7. **Compile `v4l2loopback` 0.15.4+ from GitHub** on HWE kernel 7.0+ instead of apt `0.12.7`.
