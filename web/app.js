const state = {
  catalog: { blueprints: [], repos: [] },
  selected: new Set(),
  display: "x11",
  gpu: "integrated",
  pillar: "all",
  search: ""
};

const GPU_RANK = { none: 0, integrated: 1, midrange: 2, rtx3060: 3 };

async function init() {
  const res = await fetch("catalog.json");
  state.catalog = await res.json();

  // Default to Blueprint 1
  loadBlueprint("blueprint-1");
  renderBlueprints();
  bindEvents();
  render();
}

function bindEvents() {
  document.getElementById("display-select").addEventListener("change", (e) => {
    state.display = e.target.value;
    render();
  });
  document.getElementById("gpu-select").addEventListener("change", (e) => {
    state.gpu = e.target.value;
    render();
  });
  document.getElementById("pillar-select").addEventListener("change", (e) => {
    state.pillar = e.target.value;
    render();
  });
  document.getElementById("search-input").addEventListener("input", (e) => {
    state.search = e.target.value.trim().toLowerCase();
    render();
  });
  document.getElementById("clear-btn").addEventListener("click", () => {
    state.selected.clear();
    render();
  });
  document.getElementById("copy-clone-btn").addEventListener("click", copyCloneScript);
  document.getElementById("download-json-btn").addEventListener("click", downloadJson);
}

function loadBlueprint(id) {
  const bp = state.catalog.blueprints.find((b) => b.id === id);
  if (!bp) return;
  state.selected = new Set(bp.repos);
}

function renderBlueprints() {
  const container = document.getElementById("blueprint-buttons");
  container.innerHTML = "";
  state.catalog.blueprints.forEach((bp) => {
    const btn = document.createElement("button");
    btn.className = "btn";
    btn.textContent = bp.name;
    btn.title = bp.hardware;
    btn.addEventListener("click", () => {
      loadBlueprint(bp.id);
      render();
    });
    container.appendChild(btn);
  });
}

function getCompatibilityTag(repo) {
  if (repo.ubuntu24 === "incompatible") return { cls: "err", label: "Ubuntu 24.04 Incompatible" };
  if (repo.ubuntu24 === "avoid") return { cls: "err", label: "Legacy / Avoid on PipeWire" };
  if (repo.display === "x11" && state.display === "wayland") return { cls: "err", label: "X11 Only (Mismatch)" };
  if (repo.display === "wayland" && state.display === "x11") return { cls: "err", label: "Wayland Only (Mismatch)" };
  if (GPU_RANK[repo.gpu] > GPU_RANK[state.gpu]) return { cls: "warn", label: `Needs ${repo.gpu} GPU` };
  if (repo.ubuntu24 === "kernel-caveat") return { cls: "warn", label: "HWE 7.0+: Build 0.15.4+" };
  return { cls: "ok", label: "Ready" };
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
    li.querySelector("button").addEventListener("click", () => {
      state.selected.delete(repo.id);
      render();
    });
    list.appendChild(li);
  });

  renderAlerts(selectedRepos);
}

function renderAlerts(selectedRepos) {
  const alerts = [];
  const dsps = selectedRepos.filter((r) => r.role === "pipewire-dsp");
  if (dsps.length > 1) {
    alerts.push({
      cls: "err",
      text: `Multiple PipeWire DSPs selected (${dsps.map((d) => d.id).join(", ")}). Run only ONE system-wide DSP at a time.`
    });
  }

  selectedRepos.forEach((r) => {
    if (r.ubuntu24 === "incompatible") {
      alerts.push({ cls: "err", text: `${r.id} is incompatible with Ubuntu 24.04 / Mint 22 (needs gir1.2-adw-1 >= 1.7).` });
    }
    if (r.ubuntu24 === "avoid") {
      alerts.push({ cls: "err", text: `${r.id} is legacy/choppy on PipeWire. Use JDSP4Linux or EasyEffects instead.` });
    }
    if (r.display === "x11" && state.display === "wayland") {
      alerts.push({ cls: "err", text: `${r.id} is X11-only and breaks on Wayland. Use cava, vgalizer, or vibe instead.` });
    }
    if (r.display === "wayland" && state.display === "x11") {
      alerts.push({ cls: "err", text: `${r.id} requires a wlr-layer-shell Wayland compositor and will not run on X11.` });
    }
    if (GPU_RANK[r.gpu] > GPU_RANK[state.gpu]) {
      alerts.push({ cls: "warn", text: `${r.id} targets ${r.gpu} GPUs; performance may be limited on ${state.gpu}.` });
    }
    if (r.ubuntu24 === "kernel-caveat") {
      alerts.push({ cls: "warn", text: `${r.id}: On Ubuntu 24.04 HWE kernel 7.0+, compile 0.15.4+ from GitHub instead of apt 0.12.7.` });
    }
  });

  if (alerts.length === 0) {
    alerts.push({ cls: "ok", text: "No compatibility conflicts detected for your selected stack." });
  }

  const box = document.getElementById("alerts-box");
  box.innerHTML = alerts.map((a) => `<div class="alert ${a.cls}">${a.text}</div>`).join("");
}

function copyCloneScript() {
  const selectedRepos = state.catalog.repos.filter((r) => state.selected.has(r.id));
  const lines = [
    "#!/usr/bin/env bash",
    "set -euo pipefail",
    "mkdir -p mindblowing-repos && cd mindblowing-repos",
    ...selectedRepos.map((r) => `git clone --depth 1 ${r.url}.git`)
  ];
  navigator.clipboard.writeText(lines.join("\n"));
  const btn = document.getElementById("copy-clone-btn");
  btn.textContent = "Copied!";
  setTimeout(() => (btn.textContent = "Copy Git Clone Script"), 1500);
}

function downloadJson() {
  const selectedRepos = state.catalog.repos.filter((r) => state.selected.has(r.id));
  const payload = {
    display: state.display,
    gpu: state.gpu,
    repos: selectedRepos.map((r) => ({ id: r.id, url: r.url, pillar: r.pillar, role: r.role }))
  };
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "mindblowing-stack.json";
  a.click();
}

init();
