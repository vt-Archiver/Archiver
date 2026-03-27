/**
 * script.js — Bootstrap entry point.
 * Delegates all state management to config-store.js.
 * Kept as a non-module <script> for backward compat with pages
 * that load it via a regular script tag.
 */
(async function () {
  // Resolve config-store URL: prefer data attribute, fall back to relative path
  const selfScript = document.currentScript
    || document.querySelector('script[src*="script.js"]');
  const base = selfScript?.src?.replace(/\/[^/]+$/, "/") || "/static/js/";
  const storeUrl = base + "config-store.js";
  const fetchData = document.body?.dataset.archiverFetchData !== "false";

  const store = await import(storeUrl);
  await store.init({ fetchData });
})();
