/**
 * Browse page – main orchestrator.
 *
 * Bootstraps filters, fetches data with AbortController-based
 * cancellation, renders results with facets, and manages
 * loading / empty / error states.
 */

import { initBrowseFilters, getFilterState, updateFacets, setFullTagList } from "./browse-script-filter.js";
import { loadMediacardTemplate, createMediacardElement }    from "../mediacard/mediacard-script.js";

const PAGE_SIZE = 20;

let offset   = 0;
let finished = false;
let loading  = false;
let abortCtrl = null;

const grid        = document.getElementById("browseGrid");
const sentinel    = document.getElementById("scrollSentinel");
const loadingEl   = document.getElementById("browseLoading");
const emptyEl     = document.getElementById("browseEmpty");
const errorEl     = document.getElementById("browseError");
const loadMoreBtn = document.getElementById("browseLoadMore");
const resultCount = document.getElementById("browseResultCount");

/* ── bootstrap ────────────────────────────────────────────── */

(async function bootstrap() {
  await loadMediacardTemplate();
  initBrowseFilters(resetAndLoad);

  // Load ALL tags for the filter drawer (MangaDex-style dense grid)
  try {
    const tagResp = await fetch("/api/tags?limit=200");
    if (tagResp.ok) {
      const tagData = await tagResp.json();
      setFullTagList(tagData.tags || []);
    }
  } catch (_) { /* tags will just be empty */ }

  // Populate hero stats from /api/stats
  try {
    const statsResp = await fetch("/api/stats");
    if (statsResp.ok) {
      const s = await statsResp.json();
      const el = (id, v) => { const e = document.getElementById(id); if (e) e.textContent = v; };
      el("statItems", (s.total_items || 0).toLocaleString());
      el("statHours", Math.round((s.total_duration_seconds || 0) / 3600).toLocaleString());
      el("statTags", (s.total_tags || 0).toLocaleString());
    }
  } catch (_) {}

  // Infinite scroll via Intersection Observer
  if (sentinel) {
    new IntersectionObserver(
      entries => { if (entries[0].isIntersecting) loadNextBatch(); },
      { rootMargin: "200px", threshold: 0 },
    ).observe(sentinel);
  }

  // Manual "Load more" fallback
  if (loadMoreBtn) loadMoreBtn.addEventListener("click", loadNextBatch);

  // Error retry
  const retry = document.getElementById("browseErrorRetry");
  if (retry) retry.addEventListener("click", resetAndLoad);

  // Grid / list view toggle
  _initViewToggle();

  resetAndLoad();
})();

/* ── core data flow ───────────────────────────────────────── */

function resetAndLoad() {
  offset   = 0;
  finished = false;
  grid.innerHTML = "";
  _hideStates();
  loadNextBatch(true);
}

async function loadNextBatch(isReset = false) {
  if (loading || finished) return;
  loading = true;

  // Cancel any in-flight request
  if (abortCtrl) abortCtrl.abort();
  abortCtrl = new AbortController();

  _showLoading(isReset ? 8 : 4);
  if (loadMoreBtn) loadMoreBtn.hidden = true;

  const state = getFilterState();
  const params = _buildParams(state);

  try {
    const res = await fetch(`/api/browse?${params}`, { signal: abortCtrl.signal });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();

    _hideLoading();

    // Facets
    if (data.facets) updateFacets(data.facets);

    // Result count
    if (resultCount) {
      resultCount.textContent = `${data.total.toLocaleString()} result${data.total !== 1 ? "s" : ""}`;
    }

    // Render cards (or show empty)
    if (isReset && data.results.length === 0) {
      _showEmpty();
    } else {
      for (const item of data.results) {
        const el = createMediacardElement(item);
        if (el) grid.appendChild(el);
      }
      offset  += data.results.length;
      finished = offset >= data.total;
      if (loadMoreBtn) loadMoreBtn.hidden = finished;
    }
  } catch (err) {
    if (err.name === "AbortError") return; // Intentional cancellation
    console.error("Browse fetch error:", err);
    _hideLoading();
    if (isReset) _showError();
  } finally {
    loading = false;
  }
}

/* ── param builder ────────────────────────────────────────── */

const TYPE_MAP = {
  all:         "streams,vods,clips",
  streams:     "streams",
  livestreams: "streams",
  vods:        "vods",
  videos:      "vods",
  clips:       "clips",
};

function _buildParams(state) {
  const p = new URLSearchParams();
  p.set("type",   TYPE_MAP[state.type] || "streams,vods,clips");
  p.set("limit",  PAGE_SIZE);
  p.set("offset", offset);
  if (state.q)            p.set("q",            state.q);
  if (state.sort && state.sort !== "newest")
                          p.set("sort",         state.sort);
  if (state.tags)         p.set("tags",         state.tags);
  if (state.exclude_tags) p.set("exclude_tags", state.exclude_tags);
  if (state.date_from)    p.set("date_from",    state.date_from);
  if (state.date_to)      p.set("date_to",      state.date_to);
  if (state.duration_min) p.set("duration_min",  state.duration_min);
  if (state.duration_max) p.set("duration_max",  state.duration_max);
  if (state.platform)     p.set("platform",     state.platform);
  if (state.has_chat)     p.set("has_chat",     state.has_chat);
  return p;
}

/* ── state display helpers ────────────────────────────────── */

function _showLoading(n) {
  if (!loadingEl) return;
  loadingEl.innerHTML = Array.from({ length: n }, () =>
    '<div class="skeleton-card">'
    + '<div class="skeleton-thumb"></div>'
    + '<div class="skeleton-line skeleton-title"></div>'
    + '<div class="skeleton-line skeleton-meta"></div>'
    + '</div>'
  ).join("");
  loadingEl.hidden = false;
}

function _hideLoading() {
  if (loadingEl) { loadingEl.hidden = true; loadingEl.innerHTML = ""; }
}

function _showEmpty() { if (emptyEl) emptyEl.hidden = false; }
function _showError() { if (errorEl) errorEl.hidden = false; }

function _hideStates() {
  _hideLoading();
  if (emptyEl)     emptyEl.hidden = true;
  if (errorEl)     errorEl.hidden = true;
  if (loadMoreBtn) loadMoreBtn.hidden = true;
}

/* ── grid / list view toggle ──────────────────────────────── */

const VIEW_KEY = "browse-view-mode";

function _initViewToggle() {
  const saved = localStorage.getItem(VIEW_KEY) || "grid";
  _applyView(saved);

  for (const btn of document.querySelectorAll(".view-toggle-btn")) {
    btn.addEventListener("click", () => {
      const mode = btn.dataset.view;
      localStorage.setItem(VIEW_KEY, mode);
      _applyView(mode);
    });
  }
}

function _applyView(mode) {
  if (grid) grid.classList.toggle("list-view", mode === "list");
  for (const btn of document.querySelectorAll(".view-toggle-btn")) {
    const on = btn.dataset.view === mode;
    btn.classList.toggle("active", on);
    btn.setAttribute("aria-pressed", on);
  }
}
