/**
 * Browse URL state utilities.
 *
 * Default values are omitted from the URL so `/browse` = "all, newest, no filters".
 */

export const DEFAULTS = Object.freeze({
  type:         "all",
  q:            "",
  sort:         "newest",
  tags:         "",
  exclude_tags: "",
  date_from:    "",
  date_to:      "",
  duration_min: "",
  duration_max: "",
  platform:     "",
  has_chat:     "",
});

/** Read current URL search params into a plain object. */
export function getQuery() {
  return Object.fromEntries(new URLSearchParams(location.search));
}

/** Push URL state, stripping keys that match DEFAULTS or are empty. */
export function setQuery(q) {
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(q)) {
    if (v != null && v !== "" && v !== DEFAULTS[k]) {
      params.set(k, v);
    }
  }
  const qs = params.toString();
  history.pushState(null, "", qs ? `?${qs}` : location.pathname);
}
