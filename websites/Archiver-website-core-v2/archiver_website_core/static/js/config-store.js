/**
 * config-store.js — Central state module for Archiver v2.
 *
 * Replaces scattered window.* globals with a single ES module.
 * Backward-compat shim: still sets window.config, window.themes, etc.
 * Dispatches CustomEvents so consumers can stop polling.
 */

let _config = null;
let _themes = [];
let _allThemes = [];
let _themeIndex = 0;
let _mode = "dark";
let _data = { streams: [], vods: [], clips: [] };
const _loadedFontStylesheets = new Set();
const _hiddenThemeStoragePrefix = "archiver:hidden-themes:";
const _selectedThemeStoragePrefix = "archiver:selected-theme:";
const _modeStoragePrefix = "archiver:mode:";

/* ── helpers ──────────────────────────────────────────────────────── */

function clearColorVars(prefix, max) {
  for (let i = 0; i < max; i++)
    document.documentElement.style.removeProperty(`--${prefix}-${i}`);
}

function applyColorArray(prefix, arr, max) {
  clearColorVars(prefix, max);
  arr.forEach((c, i) => {
    if (i < max) document.documentElement.style.setProperty(`--${prefix}-${i}`, c);
  });
}

function applyThemeWithMode(theme, mode) {
  if (!theme) return;
  const colors = theme[mode] || theme.dark;
  if (!colors) return;

  if (colors.primary)   applyColorArray("primary",   colors.primary,   4);
  if (colors.secondary) applyColorArray("secondary", colors.secondary, 4);
  if (colors.highlight) applyColorArray("highlight", colors.highlight, 4);

  const textColor = colors.highlight?.[0] ?? "#ffffff";
  document.documentElement.style.setProperty("--text-color", textColor);

  const icon = document.getElementById("themeIcon");
  if (icon) icon.textContent = _mode === "dark" ? "☀" : "🌙";
}

function ensureFontStylesheet(href) {
  if (typeof href !== "string") return;
  const value = href.trim();
  if (!value) return;

  const key = encodeURIComponent(value);
  if (
    _loadedFontStylesheets.has(value) ||
    document.head.querySelector(`link[data-archiver-font-href="${key}"]`)
  ) {
    return;
  }

  const link = document.createElement("link");
  link.rel = "stylesheet";
  link.href = value;
  link.dataset.archiverFontHref = key;
  document.head.appendChild(link);
  _loadedFontStylesheets.add(value);
}

function applyBranding(config) {
  const branding = config?.branding;
  const fonts = branding?.fonts;
  if (!fonts || typeof fonts !== "object") return;

  const stylesheets = Array.isArray(fonts.stylesheets) ? fonts.stylesheets : [];
  stylesheets.forEach(ensureFontStylesheet);

  if (typeof fonts.body === "string" && fonts.body.trim()) {
    document.documentElement.style.setProperty("--font-family", fonts.body.trim());
  }

  if (typeof fonts.display === "string" && fonts.display.trim()) {
    document.documentElement.style.setProperty("--font-family-display", fonts.display.trim());
  }

  if (typeof fonts.mono === "string" && fonts.mono.trim()) {
    document.documentElement.style.setProperty("--font-family-mono", fonts.mono.trim());
  }
}

function pickActiveThemeByDate() {
  if (!_themes.length) return 0;
  const now = Math.floor(Date.now() / 1000);
  let chosen = 0;
  _themes.forEach((t, i) => { if (t.start_time <= now) chosen = i; });
  return chosen;
}

function hiddenThemeStorageKey() {
  return `${_hiddenThemeStoragePrefix}${_config?.streamer_slug || "site"}`;
}

function selectedThemeStorageKey() {
  return `${_selectedThemeStoragePrefix}${_config?.streamer_slug || "site"}`;
}

function modeStorageKey() {
  return `${_modeStoragePrefix}${_config?.streamer_slug || "site"}`;
}

function readUnlockedHiddenThemes() {
  try {
    const raw = window.localStorage?.getItem(hiddenThemeStorageKey());
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed.map((item) => String(item)) : [];
  } catch {
    return [];
  }
}

function writeUnlockedHiddenThemes(names) {
  try {
    window.localStorage?.setItem(hiddenThemeStorageKey(), JSON.stringify(names));
  } catch {
    // If storage fails, unlock is session-only.
  }
}

function readStoredThemeName() {
  try {
    const value = window.localStorage?.getItem(selectedThemeStorageKey());
    return typeof value === "string" && value.trim() ? value.trim() : null;
  } catch {
    return null;
  }
}

function writeStoredThemeName(themeName) {
  try {
    if (themeName) {
      window.localStorage?.setItem(selectedThemeStorageKey(), String(themeName));
    }
  } catch {
    // Ignore storage failures; the theme choice just becomes page-local.
  }
}

function readStoredMode() {
  try {
    const value = window.localStorage?.getItem(modeStorageKey());
    return value === "light" || value === "dark" ? value : null;
  } catch {
    return null;
  }
}

function writeStoredMode(mode) {
  try {
    window.localStorage?.setItem(modeStorageKey(), mode);
  } catch {
    // Ignore storage failures; the mode choice just becomes page-local.
  }
}

function visibleThemes(allThemes) {
  const unlocked = new Set(readUnlockedHiddenThemes());
  return allThemes.filter((theme) => !theme?.hidden || unlocked.has(String(theme.name || "")));
}

function refreshThemeList() {
  _themes = visibleThemes(_allThemes);
  if (!_themes.length) {
    syncToWindow();
    document.dispatchEvent(new CustomEvent("archiver:themes-updated"));
    return;
  }

  const storedThemeName = readStoredThemeName();
  const storedThemeIndex = storedThemeName
    ? _themes.findIndex((theme) => String(theme?.name || "") === storedThemeName)
    : -1;

  if (storedThemeIndex >= 0) {
    _themeIndex = storedThemeIndex;
  } else if (_themeIndex < 0 || _themeIndex >= _themes.length) {
    _themeIndex = pickActiveThemeByDate();
  }
  applyThemeWithMode(_themes[_themeIndex], _mode);
  syncToWindow();
  document.dispatchEvent(new CustomEvent("archiver:themes-updated"));
}

function syncToWindow() {
  window.config             = _config;
  window.themes             = _themes;
  window.allThemes          = _allThemes;
  window.currentThemeIndex  = _themeIndex;
  window.currentMode        = _mode;
  window.allArchivedData    = _data;
  window.toggleDarkLight    = toggleMode;
  window.applyThemeIndex    = setThemeIndex;
  window.unlockHiddenTheme  = unlockHiddenTheme;
}

/* ── public API ───────────────────────────────────────────────────── */

export function getConfig()            { return _config; }
export function getThemes()            { return _themes; }
export function getAllThemes()         { return _allThemes; }
export function getCurrentThemeIndex() { return _themeIndex; }
export function getCurrentMode()       { return _mode; }
export function getArchivedData()      { return _data; }

export function setThemeIndex(i) {
  if (!_themes || i < 0 || i >= _themes.length) return;
  _themeIndex = i;
  writeStoredThemeName(_themes[i]?.name);
  applyThemeWithMode(_themes[i], _mode);
  syncToWindow();
}

export function toggleMode() {
  _mode = _mode === "dark" ? "light" : "dark";
  writeStoredMode(_mode);
  applyThemeWithMode(_themes[_themeIndex], _mode);
  syncToWindow();
}

export function applyTheme() {
  applyThemeWithMode(_themes[_themeIndex], _mode);
}

export function unlockHiddenTheme(themeName, { activate = false } = {}) {
  if (typeof themeName !== "string" || !themeName.trim()) return false;

  const unlocked = new Set(readUnlockedHiddenThemes());
  unlocked.add(themeName.trim());
  writeUnlockedHiddenThemes([...unlocked]);
  refreshThemeList();

  if (activate) {
    const unlockedIndex = _themes.findIndex((theme) => theme?.name === themeName.trim());
    if (unlockedIndex >= 0) {
      setThemeIndex(unlockedIndex);
    }
  }

  return true;
}

export async function loadConfig() {
  try {
    const resp = await fetch("config.json");
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    _config = await resp.json();
    applyBranding(_config);
    if (_config?.themes) _allThemes = _config.themes;
  } catch (err) {
    console.error("Failed to load config.json:", err);
  }

  const storedMode = readStoredMode();
  if (storedMode) {
    _mode = storedMode;
  }

  if (_allThemes.length) {
    refreshThemeList();
  }

  syncToWindow();
  document.dispatchEvent(new CustomEvent("archiver:config-ready"));
}

export async function fetchArchivedData() {
  const baseUrl = _config?.api_base_url || "/api";
  const url = `${baseUrl}/browse?type=streams,vods,clips&limit=20`;

  try {
    const resp = await fetch(url);
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const json = await resp.json();
    const all = json.results || [];
    _data.streams = all.filter(i => i.type === "stream");
    _data.vods    = all.filter(i => i.type === "vod");
    _data.clips   = all.filter(i => i.type === "clip");
  } catch (err) {
    console.error("Error fetching archived data:", err);
  }

  syncToWindow();
  document.dispatchEvent(new CustomEvent("archiver:data-ready"));
}

/* ── bootstrap (called by script.js) ──────────────────────────── */

export async function init({ fetchData = true } = {}) {
  syncToWindow();        // set initial window.* values
  await loadConfig();

  // populate hero elements if present
  if (_config?.streamer) {
    const st = _config.streamer;
    const pfp = document.getElementById("streamer-pfp");
    if (pfp && st.pfp_url) { pfp.src = st.pfp_url; pfp.alt = st.name ? `${st.name} PFP` : "PFP"; }
    const title = document.getElementById("hero-title");
    if (title && st.name) title.textContent = `Welcome to ${st.name}'s Archive`;
    const navPfp = document.getElementById("nav-pfp-home");
    if (navPfp && st.pfp_url) { navPfp.src = st.pfp_url; navPfp.alt = "Home"; }
  }

  if (fetchData) {
    await fetchArchivedData();
  }
}
