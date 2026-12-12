const state = {
  system: null,
  activeShader: "psychedelic",
  masterBoostPct: 0,
  currentTrackIndex: -1
};

async function init() {
  const sysRes = await fetch("/api/system").catch(() => null);
  if (sysRes && sysRes.ok) {
    state.system = await sysRes.json();
    renderHardwareProfile();
    checkUpdatesQuietly();
  } else {
    document.getElementById("hw-badge").textContent = "Launch MindBlowing for live controls";
  }
  bindStudio();
  loadLibrary();
}

let libraryData = { accounts: [], tracks: [], sections: [] };
let libraryView = "sections";

async function loadLibrary() {
  const [accRes, profRes] = await Promise.all([
    fetch("/api/accounts").catch(() => null),
    fetch("/api/chrome-profiles").catch(() => null)
  ]);
  if (accRes && accRes.ok) {
    const d = await accRes.json();
    if (d.ok) { libraryData = d.data; renderLibrary(); }
  }
  if (profRes && profRes.ok) {
    const p = await profRes.json();
    const box = document.getElementById("chrome-detected");
    if (box && p.ok && p.profiles.length) {
      box.innerHTML = "";
      p.profiles.forEach((pr) => {
        const btn = document.createElement("button");
        btn.className = "mode-chip";
        btn.textContent = `+ ${pr.email} (${pr.label || pr.profile})`;
        btn.addEventListener("click", () => quickAddChrome(pr.email, pr.profile, pr.browser || "chrome"));
        box.appendChild(btn);
      });
    }
  }
}

async function syncAllAccounts() {
  showStudioStatus("Syncing YouTube Music sections & playlists across added Gmail accounts...");
  const res = await fetch("/api/accounts/sync", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
  const d = await res.json();
  if (d.ok) {
    libraryData = d.data;
    renderLibrary();
    const warn = d.errors && d.errors.length ? ` (Note: ${d.errors.join("; ")})` : "";
    showStudioStatus(`Synced ${libraryData.tracks.length} ad-free tracks across ${libraryData.accounts.length} Gmail account(s)${warn}.`);
  } else {
    showStudioStatus(`Error: ${d.error}`);
  }
}

async function quickAddChrome(email, profile, browser = "chrome") {
  const res = await fetch("/api/accounts/add", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, playlist_url: "", chrome_profile: profile, browser })
  });
  const d = await res.json();
  if (d.ok) {
    libraryData = d.data;
    renderLibrary();
    await syncAllAccounts();
  } else {
    showStudioStatus(`Error: ${d.error}`);
  }
}

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function renderTrackRow(t, idx) {
  return `<li style="cursor:pointer;display:flex;justify-content:space-between;align-items:center;gap:8px;" onclick="playTrackIndex(${idx})">
    <span>▶ <strong>${escapeHtml(t.title)}</strong> <span style="color:var(--muted);">— ${escapeHtml(t.artist || t.album)} (${escapeHtml(t.email)})</span></span>
  </li>`;
}

function renderLibrary() {
  const accBox = document.getElementById("gmail-accounts");
  accBox.innerHTML = "";
  libraryData.accounts.forEach((a) => {
    const chip = document.createElement("span");
    chip.className = "mode-chip";
    chip.textContent = `${a.email} `;
    const rm = document.createElement("button");
    rm.textContent = "×";
    rm.style.cssText = "background:none;border:none;color:#fca5a5;cursor:pointer;";
    rm.addEventListener("click", () => removeGmail(a.email));
    chip.appendChild(rm);
    accBox.appendChild(chip);
  });

  const list = document.getElementById("library-list");
  const tracks = libraryData.tracks || [];
  if (!tracks.length) {
    list.innerHTML = `<li style="color:var(--muted);">No tracks synced yet. Click a detected Gmail above or add up to 5 Gmail IDs to view playlists &amp; music sections.</li>`;
    return;
  }

  const indexByKey = new Map();
  tracks.forEach((t, i) => indexByKey.set(`${t.email}::${t.id || t.url}`, i));

  if (libraryView === "sections" && Array.isArray(libraryData.sections) && libraryData.sections.length) {
    list.innerHTML = libraryData.sections.map((sec) => {
      const rows = (sec.items || []).map((t) => {
        const idx = indexByKey.get(`${t.email}::${t.id || t.url}`);
        const clickIdx = idx !== undefined ? idx : 0;
        return `<span style="cursor:pointer;color:var(--accent);display:block;margin-top:3px;" onclick="playTrackIndex(${clickIdx})">▶ ${escapeHtml(t.title)} ${t.artist ? `<small style='color:var(--muted)'>(${escapeHtml(t.artist)})</small>` : ""}</span>`;
      }).join("");
      return `<li><strong>${escapeHtml(sec.title)} (${(sec.items || []).length})</strong>${rows}</li>`;
    }).join("");
  } else if (libraryView === "all" || libraryView === "sections") {
    list.innerHTML = tracks.map((t, i) => renderTrackRow(t, i)).join("");
  } else {
    const key = libraryView === "album" ? "album" : "email";
    const groups = {};
    tracks.forEach((t, i) => { (groups[t[key] || "Library"] = groups[t[key] || "Library"] || []).push({ t, i }); });
    list.innerHTML = Object.entries(groups).map(([g, items]) =>
      `<li><strong>${escapeHtml(g)} (${items.length})</strong><br/>` +
      items.map(({ t, i }) => `<span style="cursor:pointer;color:var(--accent);display:block;margin-top:3px;" onclick="playTrackIndex(${i})">▶ ${escapeHtml(t.title)}</span>`).join("") +
      `</li>`
    ).join("");
  }
}

async function removeGmail(email) {
  const res = await fetch("/api/accounts/remove", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email }) });
  const d = await res.json();
  if (d.ok) { libraryData = d.data; renderLibrary(); }
}

window.playTrackIndex = (idx) => {
  const tracks = libraryData.tracks || [];
  const t = tracks[idx];
  if (!t) return;
  state.currentTrackIndex = idx;
  const bar = document.getElementById("adfree-player-bar");
  const audio = document.getElementById("adfree-audio");
  const titleEl = document.getElementById("now-playing-title");
  const vid = t.id || (t.url.match(/[?&]v=([A-Za-z0-9_-]{11})/) || [])[1] || "";
  if (vid && audio && bar) {
    bar.classList.remove("hidden");
    titleEl.textContent = `Ad-Free: ${t.title}${t.artist ? " — " + t.artist : ""}`;
    audio.src = `/api/stream?id=${encodeURIComponent(vid)}`;
    audio.play().catch(() => {});
    showStudioStatus(`Playing Ad-Free: ${t.title}`);
  } else {
    playInMpv(t.url);
  }
};

async function playInMpv(url) {
  const res = await fetch("/api/play", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ target: url, shader: state.activeShader, visualizer: true, eq: false, vr360: false, live_only: false })
  });
  const data = await res.json();
  showStudioStatus(data.ok ? data.message : `Error: ${data.error}`);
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
    btn.textContent = `Update v${data.latest_version} Available!`;
    btn.style.borderColor = "#f59e0b";
    btn.style.color = "#fcd34d";
    showStudioStatus(`New MindBlowing v${data.latest_version} available on GitHub (includes YTXTube updates) — click Check Updates to apply.`);
  } else if (data.latest_version) {
    btn.textContent = `Up to date (v${data.current_version})`;
  }
}

function showStudioStatus(msg) {
  const el = document.getElementById("studio-status");
  el.textContent = msg;
  el.classList.remove("hidden");
}

function bindStudio() {
  const volSlider = document.getElementById("volume-slider");
  const volVal = document.getElementById("volume-val");
  volSlider.addEventListener("input", () => {
    state.masterBoostPct = parseInt(volSlider.value, 10);
    volVal.textContent = `+${state.masterBoostPct}%`;
  });
  volSlider.addEventListener("change", async () => {
    state.masterBoostPct = parseInt(volSlider.value, 10);
    const res = await fetch("/api/set-volume", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ percent: 100 + state.masterBoostPct })
    });
    const data = await res.json();
    showStudioStatus(data.ok ? data.message : `Error: ${data.error}`);
  });

  document.getElementById("stop-engine-btn").addEventListener("click", async () => {
    await fetch("/api/stop-engine", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }).catch(() => null);
    showStudioStatus("Background engine stopped. Song quality is untouched.");
  });

  document.getElementById("update-btn").addEventListener("click", async () => {
    const btn = document.getElementById("update-btn");
    btn.textContent = "Updating...";
    const res = await fetch("/api/self-update", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    const data = await res.json();
    showStudioStatus(data.ok ? data.message : `Update check: ${data.error}`);
    btn.textContent = data.ok ? "Updated (Relaunch)" : "Check Updates";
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
      const boostNote = ` (Master Boost: +${state.masterBoostPct}%)`;
      showStudioStatus(data.ok ? `${data.message}${boostNote}` : `Error: ${data.error}`);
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
      body: JSON.stringify({ enabled: glowOn, style: "all" })
    });
    const data = await res.json();
    glowBtn.classList.toggle("active", glowOn);
    glowBtn.textContent = glowOn ? "RGB / Full-Color Glow Screen: ON" : "RGB / Full-Color Glow Screen: OFF";
    showStudioStatus(data.ok ? data.message : `Error: ${data.error}`);
  });

  document.querySelectorAll(".vibe-mode-btn").forEach((chip) => {
    chip.addEventListener("click", async () => {
      document.querySelectorAll(".vibe-mode-btn").forEach((b) => b.classList.remove("active"));
      chip.classList.add("active");
      const vibe = chip.dataset.vibe;
      const res = await fetch("/api/vibe-mode", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ vibe })
      });
      const data = await res.json();
      glowOn = Boolean(data.glow_enabled);
      glowBtn.classList.toggle("active", glowOn);
      glowBtn.textContent = glowOn ? "RGB / Full-Color Glow Screen: ON" : "RGB / Full-Color Glow Screen: OFF";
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
    if (d.ok) {
      libraryData = d.data;
      renderLibrary();
      await syncAllAccounts();
    } else {
      showStudioStatus(`Error: ${d.error}`);
    }
  });

  document.getElementById("gmail-sync-btn").addEventListener("click", syncAllAccounts);

  const audioEl = document.getElementById("adfree-audio");
  if (audioEl) {
    audioEl.addEventListener("ended", () => {
      const tracks = libraryData.tracks || [];
      if (tracks.length && state.currentTrackIndex >= 0) {
        window.playTrackIndex((state.currentTrackIndex + 1) % tracks.length);
      }
    });
  }
  document.getElementById("prev-track-btn")?.addEventListener("click", () => {
    const tracks = libraryData.tracks || [];
    if (tracks.length) window.playTrackIndex((state.currentTrackIndex - 1 + tracks.length) % tracks.length);
  });
  document.getElementById("next-track-btn")?.addEventListener("click", () => {
    const tracks = libraryData.tracks || [];
    if (tracks.length) window.playTrackIndex((state.currentTrackIndex + 1) % tracks.length);
  });
  document.getElementById("mpv-track-btn")?.addEventListener("click", () => {
    const t = (libraryData.tracks || [])[state.currentTrackIndex];
    if (t) playInMpv(t.url);
  });

  document.getElementById("export-sync-btn")?.addEventListener("click", async () => {
    const res = await fetch("/api/sync-bundle");
    const d = await res.json();
    const jsonStr = JSON.stringify(d.data || libraryData);
    try {
      await navigator.clipboard.writeText(jsonStr);
      showStudioStatus("Copied Sync JSON to clipboard! Paste into Android MindBlowing -> Import Sync JSON (or run server with --lan).");
    } catch {
      const blob = new Blob([jsonStr], { type: "application/json" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "mindblowing-sync.json";
      a.click();
      showStudioStatus("Downloaded mindblowing-sync.json for Android MindBlowing.");
    }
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

init();
