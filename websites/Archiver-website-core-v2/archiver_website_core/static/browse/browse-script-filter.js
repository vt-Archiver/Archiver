/**
 * Browse filter state manager.
 *
 * Owns the full filter state, binds to all filter UI controls,
 * keeps the URL in sync, and calls `onChange` whenever the user
 * changes any filter.
 *
 * Tags use a MangaDex-style tri-state model:
 *   neutral → included (+) → excluded (−) → neutral
 */

import { DEFAULTS, getQuery, setQuery } from "./browse-script-utils.js";

/* ── module state ─────────────────────────────────────────── */
let _state = { ...DEFAULTS };
let _onChange = null;
let _debounce = null;
let _allTags = [];          // full tag list from /api/tags
let _facetCounts = {};      // tag → count from latest facets

/* ── public API ───────────────────────────────────────────── */

export function initBrowseFilters(onChange) {
  _onChange = onChange;
  _hydrateFromURL();
  _bindTypeChips();
  _bindSearch();
  _bindSort();
  _bindFilterDrawer();
  _bindDurationPresets();
  _bindPlatformToggles();
  _bindChatToggles();
  _bindDateInputs();
  _bindActiveFilters();
  _bindTagChips();
  _bindNavSearch();

  window.addEventListener("popstate", () => {
    _hydrateFromURL();
    _syncUI();
    _onChange();
  });

  // First-visit hint: pulse the Filters button once
  if (!localStorage.getItem("browse-filters-seen")) {
    const toggle = document.getElementById("browseFiltersToggle");
    if (toggle) {
      toggle.classList.add("filter-hint-pulse");
      setTimeout(() => toggle.classList.remove("filter-hint-pulse"), 3000);
    }
    localStorage.setItem("browse-filters-seen", "1");
  }
}

/** Return a shallow copy of the current filter state. */
export function getFilterState() {
  return { ..._state };
}

/** Load the full tag list and render once. Called at startup. */
export function setFullTagList(tags) {
  _allTags = tags;
  _renderAllTags();
}

/** Called after each API response to refresh facet-driven UI. */
export function updateFacets(facets) {
  _renderTypeCounts(facets.types || {});
  // Update tag counts from facets
  _facetCounts = {};
  for (const t of (facets.tags || [])) _facetCounts[t.tag] = t.count;
  _updateTagCounts();
}

/* ── state helpers ────────────────────────────────────────── */

function _commit(partial) {
  Object.assign(_state, partial);
  setQuery(_state);
  _renderActiveFilters();
}

function _resetAll() {
  _state = { ...DEFAULTS };
  setQuery(_state);
  _syncUI();
  _onChange();
}

function _hydrateFromURL() {
  const q = getQuery();
  _state = { ...DEFAULTS };
  for (const key of Object.keys(DEFAULTS)) {
    if (q[key] != null && q[key] !== "") _state[key] = q[key];
  }
  if (!_state.q && q.include) _state.q = q.include;
  _syncUI();
}

function _syncUI() {
  // type chips
  document.querySelectorAll(".browse-type-chip").forEach(b => {
    const on = b.dataset.type === _state.type;
    b.classList.toggle("active", on);
    b.setAttribute("aria-pressed", on);
  });

  // search input
  const search = document.getElementById("browseSearch");
  if (search) { search.value = _state.q; _toggleClear(); }

  // sort
  const sort = document.getElementById("browseSort");
  if (sort) sort.value = _state.sort;

  // dates
  const df = document.getElementById("filterDateFrom");
  const dt = document.getElementById("filterDateTo");
  if (df) df.value = _state.date_from;
  if (dt) dt.value = _state.date_to;

  // duration presets
  document.querySelectorAll(".duration-preset").forEach(b => {
    b.classList.toggle("active",
      (b.dataset.min || "") === _state.duration_min &&
      (b.dataset.max || "") === _state.duration_max);
  });

  // platform
  document.querySelectorAll(".platform-toggle").forEach(b => {
    b.classList.toggle("active", (b.dataset.platform || "") === _state.platform);
  });

  // chat
  document.querySelectorAll(".chat-toggle").forEach(b => {
    b.classList.toggle("active", (b.dataset.chat || "") === _state.has_chat);
  });

  // tag chip states
  _syncTagChipStates();
  _renderActiveFilters();
}

/* ── tag helpers ──────────────────────────────────────────── */

function _includedTags() {
  return _state.tags ? _state.tags.split(",").filter(Boolean) : [];
}

function _excludedTags() {
  return _state.exclude_tags ? _state.exclude_tags.split(",").filter(Boolean) : [];
}

/** Tri-state cycle: neutral → included → excluded → neutral */
function _cycleTag(tag) {
  const inc = _includedTags();
  const exc = _excludedTags();
  const inIdx = inc.indexOf(tag);
  const exIdx = exc.indexOf(tag);

  if (inIdx >= 0) {
    // included → excluded
    inc.splice(inIdx, 1);
    exc.push(tag);
  } else if (exIdx >= 0) {
    // excluded → neutral
    exc.splice(exIdx, 1);
  } else {
    // neutral → included
    inc.push(tag);
  }

  _commit({ tags: inc.join(","), exclude_tags: exc.join(",") });
  _syncTagChipStates();
  _onChange();
}

function _syncTagChipStates() {
  const inc = new Set(_includedTags());
  const exc = new Set(_excludedTags());
  for (const btn of document.querySelectorAll(".browse-tag-chip")) {
    const tag = btn.dataset.tag;
    btn.classList.remove("included", "excluded");
    if (inc.has(tag)) {
      btn.classList.add("included");
    } else if (exc.has(tag)) {
      btn.classList.add("excluded");
    }
  }
}

/* ── UI bindings ──────────────────────────────────────────── */

function _bindTypeChips() {
  for (const btn of document.querySelectorAll(".browse-type-chip")) {
    btn.addEventListener("click", () => {
      _commit({ type: btn.dataset.type });
      _syncUI();
      _onChange();
    });
  }
}

function _bindSearch() {
  const input = document.getElementById("browseSearch");
  const clear = document.getElementById("browseSearchClear");
  if (!input) return;

  input.addEventListener("input", () => {
    _toggleClear();
    clearTimeout(_debounce);
    _debounce = setTimeout(() => {
      _commit({ q: input.value.trim() });
      _onChange();
    }, 300);
  });

  input.addEventListener("keydown", e => {
    if (e.key === "Escape") {
      input.value = "";
      _toggleClear();
      _commit({ q: "" });
      _onChange();
    }
  });

  if (clear) {
    clear.addEventListener("click", () => {
      input.value = "";
      input.focus();
      _toggleClear();
      _commit({ q: "" });
      _onChange();
    });
  }
}

function _toggleClear() {
  const input = document.getElementById("browseSearch");
  const clear = document.getElementById("browseSearchClear");
  if (clear) clear.hidden = !input?.value;
}

function _bindSort() {
  const el = document.getElementById("browseSort");
  if (!el) return;
  el.addEventListener("change", () => {
    _commit({ sort: el.value });
    _onChange();
  });
}

function _bindFilterDrawer() {
  const toggle = document.getElementById("browseFiltersToggle");
  const drawer = document.getElementById("browseFilterDrawer");
  if (!toggle || !drawer) return;
  toggle.addEventListener("click", () => {
    const opening = drawer.classList.contains("drawer-closed");
    drawer.classList.toggle("drawer-closed", !opening);
    toggle.setAttribute("aria-expanded", opening);
    toggle.classList.toggle("active", opening);
  });
}

function _bindDurationPresets() {
  for (const btn of document.querySelectorAll(".duration-preset")) {
    btn.addEventListener("click", () => {
      const on = btn.classList.contains("active");
      _commit({
        duration_min: on ? "" : (btn.dataset.min || ""),
        duration_max: on ? "" : (btn.dataset.max || ""),
      });
      _syncUI();
      _onChange();
    });
  }
}

function _bindPlatformToggles() {
  for (const btn of document.querySelectorAll(".platform-toggle")) {
    btn.addEventListener("click", () => {
      _commit({ platform: btn.dataset.platform || "" });
      _syncUI();
      _onChange();
    });
  }
}

function _bindChatToggles() {
  for (const btn of document.querySelectorAll(".chat-toggle")) {
    btn.addEventListener("click", () => {
      _commit({ has_chat: btn.dataset.chat || "" });
      _syncUI();
      _onChange();
    });
  }
}

function _bindDateInputs() {
  const df = document.getElementById("filterDateFrom");
  const dt = document.getElementById("filterDateTo");
  if (df) df.addEventListener("change", () => { _commit({ date_from: df.value }); _onChange(); });
  if (dt) dt.addEventListener("change", () => { _commit({ date_to: dt.value }); _onChange(); });
}

function _bindActiveFilters() {
  for (const id of ["clearAllFilters", "browseEmptyClear"]) {
    const btn = document.getElementById(id);
    if (btn) btn.addEventListener("click", _resetAll);
  }

  const container = document.getElementById("activeFilterChips");
  if (!container) return;
  container.addEventListener("click", e => {
    const chip = e.target.closest("[data-filter-key]");
    if (!chip) return;
    const key = chip.dataset.filterKey;
    if (key === "tags") {
      const tags = _includedTags().filter(t => t !== chip.dataset.filterValue);
      _commit({ tags: tags.join(",") });
    } else if (key === "exclude_tags") {
      const tags = _excludedTags().filter(t => t !== chip.dataset.filterValue);
      _commit({ exclude_tags: tags.join(",") });
    } else if (key === "duration") {
      _commit({ duration_min: "", duration_max: "" });
    } else {
      _commit({ [key]: DEFAULTS[key] ?? "" });
    }
    _syncUI();
    _onChange();
  });
}

function _bindTagChips() {
  const bar = document.getElementById("browseTagBar");
  if (!bar) return;
  bar.addEventListener("click", e => {
    const chip = e.target.closest(".browse-tag-chip");
    if (!chip) return;
    _cycleTag(chip.dataset.tag);
  });
}

function _bindNavSearch() {
  document.addEventListener("archiver:search", e => {
    const q = e.detail?.query || "";
    const input = document.getElementById("browseSearch");
    if (input) input.value = q;
    _toggleClear();
    _commit({ q });
    _onChange();
  });
}

/* ── rendering ────────────────────────────────────────────── */

function _renderTypeCounts(types) {
  const grouped = { all: 0, streams: 0, vods: 0, clips: 0 };
  for (const [kind, n] of Object.entries(types)) {
    grouped.all += n;
    if (kind === "livestream")  grouped.streams += n;
    else if (kind === "clip")  grouped.clips += n;
    else                       grouped.vods += n;
  }
  for (const btn of document.querySelectorAll(".browse-type-chip")) {
    const span = btn.querySelector(".chip-count");
    const c = grouped[btn.dataset.type];
    if (span && c != null) span.textContent = c.toLocaleString();
  }
}

/** Render the full tag list once (stable layout). */
function _renderAllTags() {
  const bar = document.getElementById("browseTagBar");
  if (!bar || !_allTags.length) return;

  // Sort alphabetically for stable, scannable layout
  const sorted = [..._allTags].sort((a, b) => a.tag.localeCompare(b.tag));

  bar.innerHTML = sorted.map(t =>
    `<button class="browse-tag-chip" data-tag="${_esc(t.tag)}">`
    + `<span class="tag-indicator"></span>`
    + `${_esc(t.tag)}`
    + `<span class="chip-count" data-tag-count="${_esc(t.tag)}">${t.count}</span>`
    + `</button>`
  ).join("");

  _syncTagChipStates();
}

/** Update counts on existing tag chips (no re-render). */
function _updateTagCounts() {
  for (const span of document.querySelectorAll("[data-tag-count]")) {
    const tag = span.dataset.tagCount;
    const count = _facetCounts[tag];
    span.textContent = count != null ? count : "";
    // Dim tags with no matches
    const btn = span.closest(".browse-tag-chip");
    if (btn) btn.classList.toggle("dimmed", count != null && count === 0);
  }
}

/* ── active filter chip labels ────────────────────────────── */

const _LABELS = {
  type:     v => v === "all" ? null : ({ streams: "Streams", vods: "Videos", clips: "Clips" })[v] || v,
  q:        v => v ? `"${v}"` : null,
  sort:     v => v === "newest" ? null : ({ oldest: "Oldest first", longest: "Longest first", shortest: "Shortest first" })[v] || v,
  date_from: v => v ? `From ${v}` : null,
  date_to:   v => v ? `Until ${v}` : null,
  platform:  v => v ? v.charAt(0).toUpperCase() + v.slice(1) : null,
  has_chat:  v => v === "1" ? "Has chat" : v === "0" ? "No chat" : null,
};

function _renderActiveFilters() {
  const wrap = document.getElementById("activeFilterChips");
  const section = document.getElementById("browseActiveFilters");
  if (!wrap || !section) return;

  const chips = [];

  for (const [key, fn] of Object.entries(_LABELS)) {
    const val = _state[key];
    if (!val) continue;
    const label = fn(val);
    if (!label) continue;
    chips.push(_chipHTML(key, label));
  }

  if (_state.duration_min || _state.duration_max) {
    chips.push(_chipHTML("duration", _durationLabel(_state.duration_min, _state.duration_max)));
  }

  // Included tags
  for (const tag of _includedTags()) {
    chips.push(
      `<button class="active-filter-chip active-filter-chip--include" data-filter-key="tags" data-filter-value="${_esc(tag)}" `
      + `aria-label="Remove included tag: ${_esc(tag)}">+ ${_esc(tag)} &times;</button>`
    );
  }

  // Excluded tags
  for (const tag of _excludedTags()) {
    chips.push(
      `<button class="active-filter-chip active-filter-chip--exclude" data-filter-key="exclude_tags" data-filter-value="${_esc(tag)}" `
      + `aria-label="Remove excluded tag: ${_esc(tag)}">&minus; ${_esc(tag)} &times;</button>`
    );
  }

  wrap.innerHTML = chips.join("");
  section.hidden = chips.length === 0;
}

function _chipHTML(key, label) {
  return `<button class="active-filter-chip" data-filter-key="${key}" `
       + `aria-label="Remove filter: ${_esc(label)}">${_esc(label)} &times;</button>`;
}

function _durationLabel(min, max) {
  const fmt = s => +s >= 3600 ? `${+s / 3600} hr` : `${+s / 60} min`;
  if (min && max) return `${fmt(min)} – ${fmt(max)}`;
  if (min) return `Over ${fmt(min)}`;
  if (max) return `Under ${fmt(max)}`;
  return "";
}

function _esc(s) {
  const d = document.createElement("div");
  d.textContent = s;
  return d.innerHTML;
}
