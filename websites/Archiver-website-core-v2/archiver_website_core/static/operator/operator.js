/* ── helpers ──────────────────────────────────────────────────────── */

function fmtRelative(dateStr) {
  if (!dateStr) return "";
  try {
    const d = new Date(dateStr);
    if (isNaN(d)) return dateStr;
    const diff = (Date.now() - d.getTime()) / 1000;
    if (diff < 60) return "just now";
    if (diff < 3600) return Math.floor(diff / 60) + "m ago";
    if (diff < 86400) return Math.floor(diff / 3600) + "h ago";
    return Math.floor(diff / 86400) + "d ago";
  } catch { return dateStr; }
}

function updateCount(id, count) {
  const el = document.getElementById(id);
  if (el) el.textContent = count > 0 ? "(" + count + ")" : "";
}

function escHtml(s) {
  const d = document.createElement("div");
  d.textContent = s;
  return d.innerHTML;
}

const API_BASE = window.location.pathname.replace(/\/$/, "") + "/api";

/* ── tab switching ────────────────────────────────────────────────── */

const tabs = document.querySelectorAll(".operator-tab");
const panels = document.querySelectorAll(".operator-panel");

tabs.forEach(tab => {
  tab.addEventListener("click", () => {
    tabs.forEach(t => { t.classList.remove("active"); t.setAttribute("aria-selected", "false"); });
    panels.forEach(p => { p.classList.remove("active"); p.hidden = true; });
    tab.classList.add("active");
    tab.setAttribute("aria-selected", "true");
    const panel = document.getElementById("panel-" + tab.dataset.tab);
    if (panel) { panel.classList.add("active"); panel.hidden = false; }

    // Load tab-specific data
    if (tab.dataset.tab === "logs") loadLogs();
    if (tab.dataset.tab === "settings") loadSettings();
    if (tab.dataset.tab === "overview") loadState();
    if (tab.dataset.tab === "queue") loadState();
  });
});

/* ── overview + queue state loading ───────────────────────────────── */

async function loadState() {
  try {
    const response = await fetch(API_BASE + "/state");
    const payload = await response.json();

    const renderList = (id, items, formatter) => {
      const root = document.getElementById(id);
      if (!root) return;
      root.innerHTML = "";
      if (!items.length) {
        root.innerHTML = '<div class="operator-item"><strong>Nothing here yet</strong></div>';
        return;
      }
      for (const item of items) {
        const card = document.createElement("div");
        card.className = "operator-item";
        card.innerHTML = formatter(item);
        root.appendChild(card);
      }
    };

    const queue = payload.queue || [];
    const runs = payload.runs || [];
    const errors = payload.errors || [];
    const media = payload.media_items || [];

    renderList("queue-list", queue, item =>
      '<div style="display:flex;justify-content:space-between;align-items:center">' +
      '<div><strong>' + escHtml(item.job_type) + '</strong><div class="timestamp">' + escHtml(item.status) + ' · ' + escHtml(item.job_id) + '</div></div>' +
      '<div style="display:flex;gap:4px">' +
      '<button class="operator-btn" style="font-size:0.7rem;padding:0.2rem 0.5rem" onclick="runJob(\'' + item.job_id + '\')">Run</button>' +
      '<button class="operator-btn operator-btn-outline" style="font-size:0.7rem;padding:0.2rem 0.5rem" onclick="deleteJob(\'' + item.job_id + '\')">Delete</button>' +
      '</div></div>'
    );
    renderList("run-list", runs, item =>
      '<strong>' + escHtml(item.job_type) + '</strong><div>' + escHtml(item.status) + '</div><div class="timestamp">' + fmtRelative(item.started_at) + '</div>'
    );
    renderList("error-list", errors, item =>
      '<strong>' + escHtml(item.job_type) + '</strong><div style="color:var(--color-exclude,#e57373)">' + escHtml(item.error) + '</div><div class="timestamp">' + fmtRelative(item.at) + '</div>'
    );
    renderList("media-list", media, item =>
      '<strong>' + escHtml(item.title) + '</strong><div>' + escHtml(item.media_key) + '</div><div class="timestamp">' + escHtml(item.platform) + ' · ' + escHtml(item.kind) + '</div>'
    );

    updateCount("queue-count", queue.length);
    updateCount("run-count", runs.length);
    updateCount("error-count", errors.length);
    updateCount("media-count", media.length);

    const liveEl = document.getElementById("live-monitor-state");
    if (liveEl) liveEl.textContent = JSON.stringify(payload.live_monitor || {}, null, 2);
    renderLiveSessions(payload.live_sessions || {});
  } catch (err) {
    console.error("loadState failed:", err);
  }
}

/* ── queue actions ────────────────────────────────────────────────── */

async function runJob(jobId) {
  try {
    await fetch(API_BASE + "/queue/" + jobId + "/run", { method: "POST" });
    loadState();
  } catch (err) { console.error(err); }
}

async function deleteJob(jobId) {
  if (!confirm("Remove this job from the queue?")) return;
  try {
    await fetch(API_BASE + "/queue/" + jobId, { method: "DELETE" });
    loadState();
  } catch (err) { console.error(err); }
}

document.getElementById("refresh-queue")?.addEventListener("click", () => loadState());

/* ── live monitor controls ────────────────────────────────────────── */

document.getElementById("live-start-btn")?.addEventListener("click", async () => {
  const channels = (document.getElementById("live-channels")?.value || "").split(",").map(s => s.trim()).filter(Boolean);
  if (!channels.length) { alert("Enter at least one channel"); return; }
  try {
    await fetch(API_BASE + "/live-monitor/start", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ channels }),
    });
    loadState();
  } catch (err) { alert("Error: " + err.message); }
});

document.getElementById("live-stop-btn")?.addEventListener("click", async () => {
  try {
    await fetch(API_BASE + "/live-monitor/stop", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    loadState();
  } catch (err) { alert("Error: " + err.message); }
});

document.getElementById("live-reconcile-btn")?.addEventListener("click", async () => {
  const channels = (document.getElementById("live-channels")?.value || "").split(",").map(s => s.trim()).filter(Boolean);
  try {
    const resp = await fetch(API_BASE + "/live-monitor/reconcile", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ channels: channels.length ? channels : undefined }),
    });
    const data = await resp.json();
    alert("Reconciled: " + JSON.stringify(data));
    loadState();
  } catch (err) { alert("Error: " + err.message); }
});

/* ── logs tab ─────────────────────────────────────────────────────── */

async function loadLogs() {
  const list = document.getElementById("log-list");
  if (!list) return;
  try {
    const resp = await fetch(API_BASE + "/logs");
    const data = await resp.json();
    const logs = data.logs || [];
    if (!logs.length) {
      list.innerHTML = '<div class="operator-item"><strong>No activity logged yet</strong></div>';
      return;
    }
    list.innerHTML = logs.map(entry => {
      const badgeClass = entry.type === "error" ? "log-badge-error" : "log-badge-run";
      return '<div class="log-entry">' +
        '<span class="log-time">' + fmtRelative(entry.at) + '</span>' +
        '<span class="log-badge ' + badgeClass + '">' + escHtml(entry.type) + '</span>' +
        '<div class="log-body"><span class="log-job-type">' + escHtml(entry.job_type) + '</span>' +
        ' <span style="color:var(--secondary-0)">' + escHtml(entry.status) + '</span>' +
        (entry.message ? '<div class="log-message">' + escHtml(entry.message) + '</div>' : '') +
        '</div></div>';
    }).join("");
  } catch (err) {
    list.innerHTML = '<div class="operator-item"><strong>Failed to load logs</strong></div>';
  }
}

document.getElementById("refresh-logs")?.addEventListener("click", loadLogs);

/* ── settings tab ─────────────────────────────────────────────────── */

async function loadSettings() {
  try {
    const resp = await fetch(API_BASE + "/settings");
    const s = await resp.json();

    const localhostCb = document.getElementById("setting-localhost-only");
    if (localhostCb) localhostCb.checked = !!s.localhost_only;

    const clientEl = document.getElementById("setting-twitch-client");
    if (clientEl) {
      clientEl.textContent = s.twitch_client_id_set ? "Configured" : "Not set";
      clientEl.className = "setting-status " + (s.twitch_client_id_set ? "setting-status-ok" : "setting-status-missing");
    }
    const tokenEl = document.getElementById("setting-twitch-token");
    if (tokenEl) {
      tokenEl.textContent = s.twitch_token_set ? "Configured" : "Not set";
      tokenEl.className = "setting-status " + (s.twitch_token_set ? "setting-status-ok" : "setting-status-missing");
    }

    const el = (id, v) => { const e = document.getElementById(id); if (e) e.textContent = v || "—"; };
    el("setting-streamer-slug", s.streamer_slug);
    el("setting-streamer-root", s.streamer_root);
    el("setting-persons-root", s.persons_root);
  } catch (err) {
    console.error("loadSettings failed:", err);
  }
}

document.getElementById("setting-localhost-only")?.addEventListener("change", async (e) => {
  try {
    await fetch(API_BASE + "/settings", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ localhost_only: e.target.checked }),
    });
  } catch (err) { console.error(err); }
});

/* index management */
document.getElementById("btn-index-rebuild")?.addEventListener("click", async () => {
  const el = document.getElementById("index-result");
  if (el) { el.textContent = "Rebuilding..."; el.hidden = false; }
  try {
    const resp = await fetch(API_BASE + "/index/rebuild", { method: "POST" });
    const data = await resp.json();
    if (el) el.textContent = data.error ? "Error: " + data.error : "Rebuild complete: " + (data.result || "OK");
  } catch (err) {
    if (el) el.textContent = "Error: " + err.message;
  }
});

document.getElementById("btn-index-validate")?.addEventListener("click", async () => {
  const el = document.getElementById("index-result");
  if (el) { el.textContent = "Validating..."; el.hidden = false; }
  try {
    const resp = await fetch(API_BASE + "/index/validate", { method: "POST" });
    const data = await resp.json();
    if (el) el.textContent = data.error ? "Error: " + data.error : "Validation result: " + (data.result || "OK");
  } catch (err) {
    if (el) el.textContent = "Error: " + err.message;
  }
});

/* ── discover tab (same as before) ────────────────────────────────── */

const discoverBtn = document.getElementById("discover-btn");
const discoverInput = document.getElementById("discover-channel");
const discoverResults = document.getElementById("discover-results");
const discoverError = document.getElementById("discover-error");

async function runDiscover() {
  const channel = discoverInput?.value.trim();
  if (!channel) return;
  discoverError.hidden = true;
  discoverResults.innerHTML = '<div class="operator-item"><strong>Searching...</strong></div>';
  try {
    const resp = await fetch(API_BASE + "/discover", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ platform: "twitch", channel, limit: 30 }),
    });
    const data = await resp.json();
    if (!resp.ok) {
      discoverError.textContent = data.error || "Discovery failed";
      discoverError.hidden = false;
      discoverResults.innerHTML = "";
      return;
    }
    discoverResults.innerHTML = "";
    if (!data.results || !data.results.length) {
      discoverResults.innerHTML = '<div class="operator-item"><strong>No VODs found</strong></div>';
      return;
    }
    for (const vod of data.results) {
      const card = document.createElement("div");
      card.className = "operator-item";
      card.style.cssText = "display:flex;align-items:center;gap:0.75rem";
      const thumb = vod.thumbnail_url ? '<img src="' + vod.thumbnail_url + '" style="width:120px;height:68px;object-fit:cover;border-radius:4px;flex-shrink:0" alt="">' : "";
      const status = vod.archived
        ? '<span style="color:var(--color-include,#81c784);font-size:0.78rem">\u2713 Archived</span>'
        : '<button class="operator-btn" style="font-size:0.75rem;padding:0.2rem 0.6rem" onclick="queueVod(\'' + vod.id + '\',\'' + (vod.title||"").replace(/'/g, "\\'") + '\')">Queue</button>';
      card.innerHTML = thumb + '<div style="flex:1;min-width:0"><strong style="display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' + escHtml(vod.title || "Untitled") + '</strong><div style="font-size:0.78rem;color:var(--secondary-0)">' + (vod.created_at ? vod.created_at.substring(0,10) : "") + " \u00b7 " + (vod.duration || "") + " \u00b7 " + (vod.view_count||0).toLocaleString() + " views</div>" + status + "</div>";
      discoverResults.appendChild(card);
    }
  } catch (err) {
    discoverError.textContent = "Network error: " + err.message;
    discoverError.hidden = false;
    discoverResults.innerHTML = "";
  }
}

async function queueVod(vodId, title) {
  try {
    const resp = await fetch(API_BASE + "/queue", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ job_type: "twitch_vod_ingest", payload: { vod_id: vodId } }),
    });
    if (resp.ok) { runDiscover(); loadState(); }
  } catch (err) { console.error("Queue failed:", err); }
}

discoverBtn?.addEventListener("click", runDiscover);
discoverInput?.addEventListener("keydown", (e) => { if (e.key === "Enter") runDiscover(); });

/* coverage sync */
async function syncCoverage() {
  const channel = discoverInput?.value.trim();
  if (!channel) { alert("Enter a channel name first"); return; }
  try {
    const resp = await fetch(API_BASE + "/sync-coverage", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ channel }),
    });
    const data = await resp.json();
    if (resp.ok) alert("Coverage synced: " + data.added + " new entries (" + data.total + " total)");
    else alert("Sync failed: " + (data.error || "Unknown error"));
  } catch (err) { alert("Network error: " + err.message); }
}

document.getElementById("sync-coverage-btn")?.addEventListener("click", syncCoverage);

/* ── live session controls ────────────────────────────────────────── */

function renderLiveSessions(sessions) {
  const list = document.getElementById("live-sessions-list");
  if (!list) return;
  const entries = Object.entries(sessions || {});
  if (!entries.length) {
    list.innerHTML = '<div class="operator-item"><strong>No active sessions</strong></div>';
    return;
  }
  list.innerHTML = entries.map(([id, s]) => {
    return '<div class="operator-item" style="display:flex;justify-content:space-between;align-items:center">' +
      '<div><strong>' + escHtml(s.channel_display_name || s.channel_login || id) + '</strong>' +
      '<div class="timestamp">' + escHtml(s.title || "") + '</div>' +
      '<div class="timestamp">Stream ID: ' + escHtml(id) + ' · Started: ' + fmtRelative(s.started_at) + '</div></div>' +
      '<button class="operator-btn operator-btn-outline" style="font-size:0.7rem;padding:0.2rem 0.5rem;flex-shrink:0" ' +
      'onclick="stopSession(\'' + escHtml(id) + '\')">Stop & Finalize</button></div>';
  }).join("");
}

async function stopSession(streamId) {
  if (!confirm("Stop and finalize this recording?")) return;
  try {
    const resp = await fetch(API_BASE + "/live-session/" + streamId + "/stop", { method: "POST" });
    const data = await resp.json();
    if (resp.ok) {
      alert("Session finalized");
      loadState();
    } else {
      alert("Error: " + (data.error || "Unknown"));
    }
  } catch (err) { alert("Error: " + err.message); }
}

/* ── emote refresh ────────────────────────────────────────────────── */

async function refreshEmotes(source) {
  const el = document.getElementById("emote-result");
  if (el) { el.textContent = "Refreshing..."; el.hidden = false; }
  try {
    const resp = await fetch(API_BASE + "/emotes/refresh", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ source }),
    });
    const data = await resp.json();
    if (el) el.textContent = data.error ? "Error: " + data.error : "Done: " + JSON.stringify(data.result || data);
  } catch (err) {
    if (el) el.textContent = "Error: " + err.message;
  }
}

document.getElementById("emote-refresh-both")?.addEventListener("click", () => refreshEmotes("both"));
document.getElementById("emote-refresh-twitch")?.addEventListener("click", () => refreshEmotes("twitch"));
document.getElementById("emote-refresh-7tv")?.addEventListener("click", () => refreshEmotes("7tv"));

/* ── youtube discovery ────────────────────────────────────────────── */

const ytDiscoverBtn = document.getElementById("yt-discover-btn");
const ytDiscoverInput = document.getElementById("yt-discover-url");
const ytDiscoverResults = document.getElementById("yt-discover-results");
const ytDiscoverError = document.getElementById("yt-discover-error");

async function runYtDiscover() {
  const url = ytDiscoverInput?.value.trim();
  if (!url) return;
  ytDiscoverError.hidden = true;
  ytDiscoverResults.innerHTML = '<div class="operator-item"><strong>Searching...</strong></div>';
  try {
    const resp = await fetch(API_BASE + "/discover/youtube", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url, limit: 30 }),
    });
    const data = await resp.json();
    if (!resp.ok) {
      ytDiscoverError.textContent = data.error || "Discovery failed";
      ytDiscoverError.hidden = false;
      ytDiscoverResults.innerHTML = "";
      return;
    }
    ytDiscoverResults.innerHTML = "";
    if (!data.results || !data.results.length) {
      ytDiscoverResults.innerHTML = '<div class="operator-item"><strong>No videos found</strong></div>';
      return;
    }
    for (const vid of data.results) {
      const card = document.createElement("div");
      card.className = "operator-item";
      card.style.cssText = "display:flex;align-items:center;gap:0.75rem";
      const thumb = vid.thumbnail_url ? '<img src="' + vid.thumbnail_url + '" style="width:120px;height:68px;object-fit:cover;border-radius:4px;flex-shrink:0" alt="">' : "";
      const status = vid.archived
        ? '<span style="color:var(--color-include,#81c784);font-size:0.78rem">\u2713 Archived</span>'
        : '<button class="operator-btn" style="font-size:0.75rem;padding:0.2rem 0.6rem" onclick="queueYt(\'' + escHtml(vid.id) + '\')">Queue</button>';
      card.innerHTML = thumb + '<div style="flex:1;min-width:0"><strong style="display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' + escHtml(vid.title || "Untitled") + '</strong><div style="font-size:0.78rem;color:var(--secondary-0)">' + escHtml(vid.published_at || "") + " \u00b7 " + escHtml(vid.duration || "") + '</div>' + status + '</div>';
      ytDiscoverResults.appendChild(card);
    }
  } catch (err) {
    ytDiscoverError.textContent = "Network error: " + err.message;
    ytDiscoverError.hidden = false;
    ytDiscoverResults.innerHTML = "";
  }
}

async function queueYt(videoId) {
  try {
    const resp = await fetch(API_BASE + "/quick-job", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ job_type: "youtube_ingest", url: videoId }),
    });
    if (resp.ok) { runYtDiscover(); loadState(); }
  } catch (err) { console.error(err); }
}

ytDiscoverBtn?.addEventListener("click", runYtDiscover);
ytDiscoverInput?.addEventListener("keydown", (e) => { if (e.key === "Enter") runYtDiscover(); });

/* ── quick add job ────────────────────────────────────────────────── */

const quickJobType = document.getElementById("quick-job-type");
const quickJobParam = document.getElementById("quick-job-param");
const quickJobLabel = document.getElementById("quick-job-param-label");
const quickJobBtn = document.getElementById("quick-job-btn");
const quickJobResult = document.getElementById("quick-job-result");

const paramConfig = {
  twitch_vod_ingest: { label: "VOD ID", placeholder: "e.g. 2125456565" },
  youtube_ingest: { label: "Video URL or ID", placeholder: "e.g. https://youtube.com/watch?v=..." },
  youtube_batch_ingest: { label: "Channel/Playlist URL", placeholder: "e.g. https://youtube.com/@channel" },
  emote_refresh: { label: "Source", placeholder: "both, twitch, or 7tv" },
};

quickJobType?.addEventListener("change", () => {
  const cfg = paramConfig[quickJobType.value] || { label: "Parameter", placeholder: "" };
  if (quickJobLabel) quickJobLabel.textContent = cfg.label;
  if (quickJobParam) quickJobParam.placeholder = cfg.placeholder;
});

quickJobBtn?.addEventListener("click", async () => {
  const jobType = quickJobType?.value;
  const param = quickJobParam?.value.trim();
  if (!param) return;

  const body = { job_type: jobType };
  if (jobType === "twitch_vod_ingest") body.vod_id = param;
  else if (jobType === "youtube_ingest") body.url = param;
  else if (jobType === "youtube_batch_ingest") body.url = param;
  else if (jobType === "emote_refresh") body.source = param;

  try {
    const resp = await fetch(API_BASE + "/quick-job", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await resp.json();
    if (quickJobResult) {
      quickJobResult.textContent = resp.ok ? "Queued: " + (data.job_id || "OK") : "Error: " + (data.error || "Failed");
      quickJobResult.style.color = resp.ok ? "var(--color-include,#81c784)" : "var(--color-exclude,#e57373)";
      quickJobResult.hidden = false;
    }
    if (resp.ok) { loadState(); quickJobParam.value = ""; }
  } catch (err) {
    if (quickJobResult) { quickJobResult.textContent = "Error: " + err.message; quickJobResult.hidden = false; }
  }
});

/* ── init ─────────────────────────────────────────────────────────── */
loadState().catch(err => console.error(err));
