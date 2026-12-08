const state = {
  system: null,
  activeShader: "psychedelic"
};

async function init() {
  const sysRes = await fetch("/api/system").catch(() => null);
  if (sysRes && sysRes.ok) {
    state.system = await sysRes.json();
    renderHardwareProfile();
    checkUpdatesQuietly();
  } else {
    document.getElementById("hw-badge").textContent = "Launch MindBlowing AppImage for live controls";
  }
  bindStudio();
}

function renderHardwareProfile() {
  const s = state.system;
  document.getElementById("hw-badge").textContent =
    `v${s.version} • ${s.display_server.toUpperCase()} • ${s.bluetooth_active ? "Bluetooth Audio" : "PipeWire Audio"}`;

  const items = [
    `Audio Output: ${s.bluetooth_active ? "Bluetooth Speaker" : "PipeWire Sink"} (${s.default_sink || "default"})`,
    `GPU: ${s.gpu_info} [${s.gpu_tier}]`,
    `Display: ${s.display_server} (${s.desktop}) • Kernel ${s.kernel}`,
    `mpv: ${s.tools.mpv ? "Ready" : "Missing"} | yt-dlp: ${s.tools["yt-dlp"] ? "Ready" : "Missing"} | EasyEffects: ${s.tools.easyeffects ? "Ready" : "Missing"} | cava: ${s.tools.cava ? "Ready" : "Missing"}`
  ];
  document.getElementById("hw-list").innerHTML = items.map((i) => `<li>${i}</li>`).join("");
}

async function checkUpdatesQuietly() {
  const btn = document.getElementById("update-btn");
  const res = await fetch("/api/check-update").catch(() => null);
  if (!res || !res.ok) return;
  const data = await res.json();
  if (data.update_available) {
    btn.textContent = `Update to v${data.latest_version} Available!`;
    btn.style.borderColor = "#f59e0b";
    btn.style.color = "#fcd34d";
  } else if (data.latest_version) {
    btn.textContent = `Up to date (v${data.current_version})`;
  }
}

function showStudioStatus(msg) {
  const el = document.getElementById("studio-status");
  el.textContent = msg;
  el.classList.remove("hidden");
}

async function triggerPlayOrSwitch(liveOnly = false) {
  const target = document.getElementById("media-target").value.trim();
  const visualizer = document.getElementById("opt-visualizer").checked;
  const eq = document.getElementById("opt-eq").checked;
  const vr360 = document.getElementById("opt-360").checked;

  const res = await fetch("/api/play", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ target, shader: state.activeShader, visualizer, eq, vr360, live_only: liveOnly })
  });
  const data = await res.json();
  showStudioStatus(data.ok ? data.message : `Error: ${data.error}`);
}

function bindStudio() {
  const volSlider = document.getElementById("volume-slider");
  const volVal = document.getElementById("volume-val");
  volSlider.addEventListener("input", () => {
    volVal.textContent = `${volSlider.value}%`;
  });
  volSlider.addEventListener("change", async () => {
    const res = await fetch("/api/set-volume", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ percent: parseInt(volSlider.value, 10) })
    });
    const data = await res.json();
    showStudioStatus(data.ok ? data.message : `Error: ${data.error}`);
  });

  document.getElementById("stop-engine-btn").addEventListener("click", async () => {
    await fetch("/api/stop-engine", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }).catch(() => null);
    showStudioStatus("Background engine stopped. You can close this window.");
  });

  document.getElementById("update-btn").addEventListener("click", async () => {
    const btn = document.getElementById("update-btn");
    btn.textContent = "Updating...";
    const res = await fetch("/api/self-update", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    const data = await res.json();
    showStudioStatus(data.ok ? data.message : `Update check: ${data.error}`);
    btn.textContent = data.ok ? "Updated (Relaunch)" : "Check Updates";
  });

  document.getElementById("browse-btn").addEventListener("click", async () => {
    const res = await fetch("/api/browse", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    const data = await res.json();
    if (data.path) {
      document.getElementById("media-target").value = data.path;
      triggerPlayOrSwitch(false);
    }
  });

  document.getElementById("play-btn").addEventListener("click", () => triggerPlayOrSwitch(false));

  document.querySelectorAll("#shader-chips .mode-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      document.querySelectorAll("#shader-chips .mode-chip").forEach((c) => c.classList.remove("active"));
      chip.classList.add("active");
      state.activeShader = chip.dataset.shader;
      triggerPlayOrSwitch(true);
    });
  });

  document.querySelectorAll(".preset-btn").forEach((chip) => {
    chip.addEventListener("click", async () => {
      document.querySelectorAll(".preset-btn").forEach((c) => c.classList.remove("active"));
      chip.classList.add("active");
      const res = await fetch("/api/apply-preset", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ preset: chip.dataset.preset })
      });
      const data = await res.json();
      showStudioStatus(data.ok ? data.message : `Error: ${data.error}`);
    });
  });

  document.querySelectorAll(".video-mode-btn").forEach((chip) => {
    chip.addEventListener("click", async () => {
      document.querySelectorAll(".video-mode-btn").forEach((c) => c.classList.remove("active"));
      chip.classList.add("active");
      const res = await fetch("/api/apply-video-mode", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode: chip.dataset.vmode })
      });
      const data = await res.json();
      showStudioStatus(data.ok ? data.message : `Error: ${data.error}`);
    });
  });

  document.getElementById("download-btn").addEventListener("click", async () => {
    const url = document.getElementById("media-target").value.trim();
    const res = await fetch("/api/download", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url })
    });
    const data = await res.json();
    if (data.ok) {
      showStudioStatus("Download started in background...");
      pollDownloads();
    } else {
      showStudioStatus(`Error: ${data.error}`);
    }
  });

  document.querySelectorAll(".tool-launch").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const res = await fetch("/api/launch-tool", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tool: btn.dataset.tool })
      });
      const data = await res.json();
      showStudioStatus(data.ok ? (data.message || `Launched ${btn.dataset.tool}.`) : `Error: ${data.error}`);
    });
  });
}

let pollTimer = null;
async function pollDownloads() {
  const res = await fetch("/api/downloads");
  const data = await res.json();
  const panel = document.getElementById("downloads-panel");
  const list = document.getElementById("downloads-list");
  if (data.jobs.length > 0) panel.classList.remove("hidden");
  list.innerHTML = data.jobs.map((j) => `<li><strong>[${j.status}]</strong> ${j.url} — ${j.progress}</li>`).join("");
  if (data.jobs.some((j) => j.status === "downloading")) {
    clearTimeout(pollTimer);
    pollTimer = setTimeout(pollDownloads, 1500);
  }
}

init();
