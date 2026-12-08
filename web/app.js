const state = {
  catalog: { blueprints: [], repos: [] },
  system: null,
  selected: new Set(),
  activeShader: "youtube",
  display: "x11",
  gpu: "integrated",
  pillar: "all",
  search: ""
};

const GPU_RANK = { none: 0, integrated: 1, midrange: 2, rtx3060: 3 };

async function init() {
  const [catRes, sysRes] = await Promise.all([
    fetch("catalog.json"),
    fetch("/api/system").catch(() => null)
  ]);
  state.catalog = await catRes.json();

  if (sysRes && sysRes.ok) {
    state.system = await sysRes.json();
    if (state.system.display_server === "wayland") state.display = "wayland";
    state.gpu = state.system.gpu_tier || "integrated";
    document.getElementById("display-select").value = state.display;
    document.getElementById("gpu-select").value = state.gpu;
    renderHardwareProfile();
    checkUpdatesQuietly();
  } else {
    document.getElementById("hw-badge").textContent = "Static Preview (launch AppImage for live controls)";
  }

  loadBlueprint("blueprint-1");
  renderBlueprints();
  bindTabs();
  bindStudio();
  bindBuilderEvents();
  render();
  renderSuitability();
}

function bindTabs() {
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
    });
  });
}

function renderHardwareProfile() {
  const s = state.system;
  document.getElementById("hw-badge").textContent =
    `v${s.version} • ${s.display_server.toUpperCase()} • ${s.gpu_info}`;

  const items = [
    `Display: ${s.display_server} (${s.desktop})`,
    `GPU: ${s.gpu_info} [${s.gpu_tier}]`,
    `Audio Output: ${s.bluetooth_active ? "Bluetooth Speaker" : "PipeWire Sink"} (${s.default_sink || "default"})`,
    `Kernel: ${s.kernel}`,
    `mpv: ${s.tools.mpv ? "Ready" : "Missing"} | yt-dlp: ${s.tools["yt-dlp"] ? "Ready" : "Missing"}`,
    `EasyEffects: ${s.tools.easyeffects ? "Ready" : "Missing"} | cava: ${s.tools.cava ? "Ready" : "Missing"}`,
    `GLava: ${s.tools.glava ? "Ready" : "Optional"} | OBS: ${s.tools.obs ? "Ready" : "Optional"}`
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
  if (data.ok) showStudioStatus(data.message);
  else showStudioStatus(`Error: ${data.error}`);
}

function bindStudio() {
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

  // Click any shader chip -> convert & apply immediately (live on playing video or launch)
  document.querySelectorAll("#shader-chips .mode-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      document.querySelectorAll("#shader-chips .mode-chip").forEach((c) => c.classList.remove("active"));
      chip.classList.add("active");
      state.activeShader = chip.dataset.shader;
      triggerPlayOrSwitch(true);
    });
  });

  // Click any EasyEffects preset chip -> apply immediately on PipeWire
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

function getCompatibilityTag(repo, disp = state.display, gpu = state.gpu) {
  if (repo.ubuntu24 === "incompatible") return { cls: "err", label: "Ubuntu 24.04 Incompatible" };
  if (repo.ubuntu24 === "avoid") return { cls: "err", label: "Legacy / Avoid on PipeWire" };
  if (repo.display === "x11" && disp === "wayland") return { cls: "err", label: "X11 Only (Mismatch)" };
  if (repo.display === "wayland" && disp === "x11") return { cls: "err", label: "Wayland Only (Mismatch)" };
  if (GPU_RANK[repo.gpu] > GPU_RANK[gpu]) return { cls: "warn", label: `Heavy (Needs ${repo.gpu} GPU)` };
  if (repo.ubuntu24 === "kernel-caveat") return { cls: "warn", label: "HWE 7.0+: Build 0.15.4+" };
  return { cls: "ok", label: "Suitable for Laptop" };
}

function renderSuitability() {
  const disp = state.system ? state.system.display_server : state.display;
  const gpu = state.system ? state.system.gpu_tier : state.gpu;
  let okCount = 0, warnCount = 0, errCount = 0;

  const grid = document.getElementById("suitability-grid");
  grid.innerHTML = "";
  state.catalog.repos.forEach((repo) => {
    const compat = getCompatibilityTag(repo, disp, gpu);
    if (compat.cls === "ok") okCount++;
    else if (compat.cls === "warn") warnCount++;
    else errCount++;

    const card = document.createElement("article");
    card.className = "repo-card";
    card.innerHTML = `
      <div class="repo-top"><a class="repo-title" href="${repo.url}" target="_blank" rel="noopener">${repo.id}</a></div>
      <div class="repo-meta"><span class="tag">Pillar ${repo.pillar}</span><span class="tag ${compat.cls}">${compat.label}</span></div>
      <p class="repo-summary">${repo.summary}</p>
    `;
    grid.appendChild(card);
  });

  document.getElementById("suitability-stats").innerHTML = `
    <span class="tag ok">${okCount} Suitable</span>
    <span class="tag warn">${warnCount} Heavy / Caveat</span>
    <span class="tag err">${errCount} Incompatible</span>
  `;
}

function bindBuilderEvents() {
  document.getElementById("display-select").addEventListener("change", (e) => { state.display = e.target.value; render(); });
  document.getElementById("gpu-select").addEventListener("change", (e) => { state.gpu = e.target.value; render(); });
  document.getElementById("pillar-select").addEventListener("change", (e) => { state.pillar = e.target.value; render(); });
  document.getElementById("search-input").addEventListener("input", (e) => { state.search = e.target.value.trim().toLowerCase(); render(); });
  document.getElementById("clear-btn").addEventListener("click", () => { state.selected.clear(); render(); });
  document.getElementById("copy-clone-btn").addEventListener("click", copyCloneScript);
  document.getElementById("download-json-btn").addEventListener("click", downloadJson);
}

function loadBlueprint(id) {
  const bp = state.catalog.blueprints.find((b) => b.id === id);
  if (bp) state.selected = new Set(bp.repos);
}

function renderBlueprints() {
  const container = document.getElementById("blueprint-buttons");
  container.innerHTML = "";
  state.catalog.blueprints.forEach((bp) => {
    const btn = document.createElement("button");
    btn.className = "btn";
    btn.textContent = bp.name;
    btn.title = bp.hardware;
    btn.addEventListener("click", () => { loadBlueprint(bp.id); render(); });
    container.appendChild(btn);
  });
}

function render() {
  const filtered = state.catalog.repos.filter((repo) => {
    if (state.pillar !== "all" && String(repo.pillar) !== state.pillar) return false;
    if (state.search) {
      const hay = `${repo.id} ${repo.role} ${repo.summary} ${repo.status}`.toLowerCase();
      if (!hay.includes(state.search)) return false;
    }
    return true;
  });

  document.getElementById("repo-count").textContent = String(filtered.length);
  const grid = document.getElementById("repo-grid");
  grid.innerHTML = "";

  filtered.forEach((repo) => {
    const isSelected = state.selected.has(repo.id);
    const compat = getCompatibilityTag(repo);
    const card = document.createElement("article");
    card.className = `repo-card${isSelected ? " selected" : ""}`;
    card.innerHTML = `
      <div class="repo-top">
        <a class="repo-title" href="${repo.url}" target="_blank" rel="noopener">${repo.id}</a>
        <button class="btn ${isSelected ? "btn-secondary" : ""}">${isSelected ? "Selected" : "+ Add"}</button>
      </div>
      <div class="repo-meta">
        <span class="tag">Pillar ${repo.pillar}</span>
        <span class="tag">${repo.status}</span>
        <span class="tag ${compat.cls}">${compat.label}</span>
      </div>
      <p class="repo-summary">${repo.summary}</p>
    `;
    card.querySelector("button").addEventListener("click", () => {
      if (state.selected.has(repo.id)) state.selected.delete(repo.id);
      else state.selected.add(repo.id);
      render();
    });
    grid.appendChild(card);
  });

  renderShortlist();
}

function renderShortlist() {
  const selectedRepos = state.catalog.repos.filter((r) => state.selected.has(r.id));
  document.getElementById("shortlist-count").textContent = String(selectedRepos.length);
  const list = document.getElementById("shortlist-items");
  list.innerHTML = "";
  selectedRepos.forEach((repo) => {
    const li = document.createElement("li");
    li.innerHTML = `<span>${repo.id}</span><button class="remove-btn" title="Remove">&times;</button>`;
    li.querySelector("button").addEventListener("click", () => { state.selected.delete(repo.id); render(); });
    list.appendChild(li);
  });
  renderAlerts(selectedRepos);
}

function renderAlerts(selectedRepos) {
  const alerts = [];
  const dsps = selectedRepos.filter((r) => r.role === "pipewire-dsp");
  if (dsps.length > 1) alerts.push({ cls: "err", text: `Multiple PipeWire DSPs selected (${dsps.map((d) => d.id).join(", ")}). Run only ONE at a time.` });
  selectedRepos.forEach((r) => {
    if (r.ubuntu24 === "incompatible") alerts.push({ cls: "err", text: `${r.id} is incompatible with Ubuntu 24.04 / Mint 22.` });
    if (r.ubuntu24 === "avoid") alerts.push({ cls: "err", text: `${r.id} is legacy/choppy on PipeWire.` });
    if (r.display === "x11" && state.display === "wayland") alerts.push({ cls: "err", text: `${r.id} is X11-only and breaks on Wayland.` });
    if (r.display === "wayland" && state.display === "x11") alerts.push({ cls: "err", text: `${r.id} requires Wayland wlr-layer-shell.` });
    if (GPU_RANK[r.gpu] > GPU_RANK[state.gpu]) alerts.push({ cls: "warn", text: `${r.id} targets ${r.gpu} GPUs.` });
    if (r.ubuntu24 === "kernel-caveat") alerts.push({ cls: "warn", text: `${r.id}: Compile 0.15.4+ from GitHub on HWE 7.0+.` });
  });
  if (alerts.length === 0) alerts.push({ cls: "ok", text: "No compatibility conflicts detected for your selected stack." });
  document.getElementById("alerts-box").innerHTML = alerts.map((a) => `<div class="alert ${a.cls}">${a.text}</div>`).join("");
}

function copyCloneScript() {
  const selectedRepos = state.catalog.repos.filter((r) => state.selected.has(r.id));
  const lines = ["#!/usr/bin/env bash", "set -euo pipefail", "mkdir -p mindblowing-repos && cd mindblowing-repos", ...selectedRepos.map((r) => `git clone --depth 1 ${r.url}.git`)];
  navigator.clipboard.writeText(lines.join("\n"));
  const btn = document.getElementById("copy-clone-btn");
  btn.textContent = "Copied!";
  setTimeout(() => (btn.textContent = "Copy Git Clone Script"), 1500);
}

function downloadJson() {
  const selectedRepos = state.catalog.repos.filter((r) => state.selected.has(r.id));
  const blob = new Blob([JSON.stringify({ display: state.display, gpu: state.gpu, repos: selectedRepos }, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "mindblowing-stack.json";
  a.click();
}

init();
