(async function () {
  try {
    const resp = await fetch("/api/coverage");
    if (!resp.ok) throw new Error(resp.status);
    const data = await resp.json();
    renderStats(data);
    renderTimeline(data.months);
    if (data.has_history && data.missing.length > 0) {
      renderMissing(data.missing);
    }
  } catch (err) {
    console.error("Coverage fetch failed:", err);
  }
})();

function renderStats(data) {
  const el = (id, v) => { const e = document.getElementById(id); if (e) e.textContent = v; };
  el("statArchived", data.total_archived.toLocaleString());

  if (data.has_history && data.total_known > 0) {
    el("statKnown", data.total_known.toLocaleString());
    document.getElementById("statKnownWrap").hidden = false;

    el("statCoverage", data.coverage_pct + "%");
    document.getElementById("statCoverageWrap").hidden = false;

    if (data.total_missing > 0) {
      el("statMissing", data.total_missing.toLocaleString());
      document.getElementById("statMissingWrap").hidden = false;
    }
  }
}

function renderTimeline(months) {
  const container = document.getElementById("coverageTimeline");
  if (!container || !months.length) return;

  // Find max count for scaling bar heights
  const maxCount = Math.max(...months.map(m => m.count));

  // Build full month range from first to last
  const first = months[0].month;
  const last = months[months.length - 1].month;
  const lookup = Object.fromEntries(months.map(m => [m.month, m]));

  const allMonths = [];
  let [y, m] = first.split("-").map(Number);
  const [ly, lm] = last.split("-").map(Number);
  while (y < ly || (y === ly && m <= lm)) {
    const key = `${y}-${String(m).padStart(2, "0")}`;
    allMonths.push({ key, data: lookup[key] || null });
    m++;
    if (m > 12) { m = 1; y++; }
  }

  container.innerHTML = allMonths.map(({ key, data }) => {
    const count = data ? data.count : 0;
    const height = count > 0 ? Math.max(8, Math.round((count / maxCount) * 80)) : 4;
    const hours = data ? Math.round(data.duration / 3600) : 0;
    const hasItems = count > 0 ? " has-items" : "";
    const label = key.length >= 7 ? key.substring(0, 7) : key;
    const tooltip = count > 0
      ? `${label}: ${count} item${count !== 1 ? "s" : ""}, ${hours}h`
      : `${label}: no items`;

    return `<div class="coverage-month" style="position:relative">
      <div class="coverage-month-bar${hasItems}" style="height:${height}px"></div>
      <span class="coverage-month-label">${label}</span>
      <div class="coverage-month-tooltip">${tooltip}</div>
    </div>`;
  }).join("");
}

function renderMissing(missing) {
  const section = document.getElementById("coverageMissing");
  const list = document.getElementById("missingList");
  if (!section || !list) return;

  list.innerHTML = missing.map(s => {
    const date = s.started_at ? s.started_at.substring(0, 10) : "Unknown";
    const dur = s.duration_seconds
      ? `${Math.round(s.duration_seconds / 3600)}h ${Math.round((s.duration_seconds % 3600) / 60)}m`
      : "";
    const title = s.title || `Stream ${s.source_id}`;
    return `<div class="coverage-missing-item">
      <span class="coverage-missing-date">${date}</span>
      <span class="coverage-missing-title">${escapeHtml(title)}</span>
      <span class="coverage-missing-duration">${dur}</span>
    </div>`;
  }).join("");

  section.hidden = false;
}

function escapeHtml(s) {
  const d = document.createElement("div");
  d.textContent = s;
  return d.innerHTML;
}
