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
  start3dSoundView();
  loadLibrary();
}

let activeAudioPreset = "LoudnessCrystalEqualizer";
function start3dSoundView() {
  const c3d = document.getElementById("sound3d");
  if (!c3d) return;
  const ctx = c3d.getContext("2d");
  let phase = 0;
  function draw() {
    const w = c3d.width, h = c3d.height, cx = w / 2, cy = h / 2;
    ctx.fillStyle = "#07090f";
    ctx.fillRect(0, 0, w, h);
    phase += activeAudioPreset.includes("Theater") || activeAudioPreset.includes("Atmos") ? 0.045 : 0.02;
    for (let r = 16; r <= 48; r += 16) {
      ctx.strokeStyle = "rgba(0, 245, 212, 0.22)";
      ctx.beginPath();
      ctx.ellipse(cx, cy, r * 2.4, r * 0.85, 0, 0, Math.PI * 2);
      ctx.stroke();
    }
    ["L", "R", "SL", "SR", "SUB", "C"].forEach((lbl, i) => {
      const ang = phase + (i * Math.PI * 2) / 6;
      const x = cx + Math.cos(ang) * 120;
      const y = cy + Math.sin(ang) * 38;
      ctx.fillStyle = i % 2 === 0 ? "#00f5d4" : "#f15bb5";
      ctx.beginPath();
      ctx.arc(x, y, 5, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#eef2ff";
      ctx.font = "10px sans-serif";
      ctx.fillText(lbl, x + 7, y + 3);
    });
    requestAnimationFrame(draw);
  }
  requestAnimationFrame(draw);
}

let libraryData = { accounts: [], tracks: [] };
let libraryView = "all";

async function loadLibrary() {
  const res = await fetch("/api/accounts").catch(() => null);
  if (!res || !res.ok) return;
  const d = await res.json();
  if (d.ok) { libraryData = d.data; renderLibrary(); }
}

function renderLibrary() {
  const accBox = document.getElementById("gmail-accounts");
  accBox.innerHTML = libraryData.accounts.map((a) =>
    `<span class="mode-chip">${a.email} <button onclick="removeGmail('${a.email}')" style="background:none;border:none;color:#fca5a5;cursor:pointer;">&times;</button></span>`
  ).join("");

  const list = document.getElementById("library-list");
  if (!libraryData.tracks.length) {
    list.innerHTML = `<li style="color:var(--muted);">No tracks synced yet. Add up to 5 Gmail IDs + playlist URLs and click Sync All.</li>`;
    return;
  }
  if (libraryView === "all") {
    list.innerHTML = libraryData.tracks.map((t) =>
      `<li style="cursor:pointer;" onclick="playTrack('${t.url}')"><strong>${t.title}</strong> — <span style="color:var(--muted);">${t.album} (${t.email})</span></li>`
    ).join("");
  } else {
    const key = libraryView === "album" ? "album" : "email";
    const groups = {};
    libraryData.tracks.forEach((t) => { (groups[t[key]] = groups[t[key]] || []).push(t); });
    list.innerHTML = Object.entries(groups).map(([g, items]) =>
      `<li><strong>${g} (${items.length})</strong><br/>` +
      items.map((t) => `<span style="cursor:pointer;color:var(--accent);display:block;margin-top:3px;" onclick="playTrack('${t.url}')">▶ ${t.title}</span>`).join("") +
      `</li>`
    ).join("");
  }
}

window.removeGmail = async (email) => {
  const res = await fetch("/api/accounts/remove", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email }) });
  const d = await res.json();
  if (d.ok) { libraryData = d.data; renderLibrary(); }
};

window.playTrack = (url) => {
  document.getElementById("media-target").value = url;
  triggerPlayOrSwitch(false);
};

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
      activeAudioPreset = chip.dataset.preset;
      const res = await fetch("/api/apply-preset", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ preset: chip.dataset.preset })
      });
      const data = await res.json();
      showStudioStatus(data.ok ? data.message : `Error: ${data.error}`);
    });
  });

  let surroundOn = false;
  const surBtn = document.getElementById("surround71-btn");
  surBtn.addEventListener("click", async () => {
    surroundOn = !surroundOn;
    const res = await fetch("/api/toggle-surround", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled: surroundOn })
    });
    const d = await res.json();
    surBtn.textContent = surroundOn ? "7.1 Virtual Surround: ON" : "7.1 Virtual Surround: OFF";
    showStudioStatus(d.ok ? d.message : `Error: ${d.error}`);
  });

  document.getElementById("health-btn").addEventListener("click", async () => {
    const res = await fetch("/api/health");
    const d = await res.json();
    showStudioStatus(d.ok ? d.report.replace(/\n/g, " | ") : `Error: ${d.error}`);
  });

  let glowOn = false;
  const glowBtn = document.getElementById("glow-screen-btn");
  glowBtn.addEventListener("click", async () => {
    glowOn = !glowOn;
    const res = await fetch("/api/glow-screen", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled: glowOn })
    });
    const data = await res.json();
    glowBtn.classList.toggle("active", glowOn);
    glowBtn.textContent = glowOn ? "RGB / Full-Color Glow Screen: ON" : "RGB / Full-Color Glow Screen: OFF";
    showStudioStatus(data.ok ? data.message : `Error: ${data.error}`);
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

  document.getElementById("gmail-add-btn").addEventListener("click", async () => {
    const email = document.getElementById("gmail-email").value.trim();
    const playlist_url = document.getElementById("gmail-url").value.trim();
    const chrome_profile = document.getElementById("gmail-profile").value.trim() || "Default";
    const res = await fetch("/api/accounts/add", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, playlist_url, chrome_profile })
    });
    const d = await res.json();
    if (d.ok) { libraryData = d.data; renderLibrary(); showStudioStatus(`Added ${email}. Click Sync All to pull songs.`); }
    else showStudioStatus(`Error: ${d.error}`);
  });

  document.getElementById("gmail-sync-btn").addEventListener("click", async () => {
    showStudioStatus("Syncing YouTube playlists across all Gmail accounts...");
    const res = await fetch("/api/accounts/sync", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    const d = await res.json();
    if (d.ok) {
      libraryData = d.data;
      renderLibrary();
      showStudioStatus(`Synced ${libraryData.tracks.length} songs${d.errors && d.errors.length ? " (Warnings: " + d.errors.join("; ") + ")" : ""}.`);
    } else showStudioStatus(`Error: ${d.error}`);
  });

  document.querySelectorAll("#library-view-tabs .mode-chip").forEach((tab) => {
    tab.addEventListener("click", () => {
      document.querySelectorAll("#library-view-tabs .mode-chip").forEach((t) => t.classList.remove("active"));
      tab.classList.add("active");
      libraryView = tab.dataset.lview;
      renderLibrary();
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
