let mediacardTemplate = "";

/* -------------------------------------------------- load HTML partial */
export async function loadMediacardTemplate(retry = 2) {
  try {
    const resp = await fetch("/partials/mediacard");
    if (!resp.ok) throw new Error(resp.status);
    mediacardTemplate = await resp.text();
  } catch (err) {
    if (retry) {
      await new Promise(r => setTimeout(r, 600));
      return loadMediacardTemplate(retry - 1);
    }
    console.error("Failed to load mediacard partial:", err);
    mediacardTemplate = `<article class="card-item">{{title}}</article>`;
  }
}

const FALLBACK_THUMB = "/static/assets/placeholder.thumbnail.png";

const TYPE_LABELS = { stream: "STREAM", vod: "VOD", clip: "CLIP" };

const MAX_CARD_TAGS = 3;

/* --------------------------------------------------- format duration */
function formatDuration(seconds) {
  const s = Math.floor(Number(seconds) || 0);
  if (s <= 0) return "";
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  if (h > 0) return `${h}:${String(m).padStart(2, "0")}:${String(sec).padStart(2, "0")}`;
  return `${m}:${String(sec).padStart(2, "0")}`;
}

/* --------------------------------------------------- build element */
export function createMediacardElement(item, orientation = "vertical") {
  if (!mediacardTemplate) {
    const el = document.createElement("article");
    el.className = "card-item";
    el.textContent = item.title || "Untitled";
    return el;
  }

  const durationFmt = formatDuration(item.duration);
  const typeLabel = TYPE_LABELS[item.type] || "";

  let html = mediacardTemplate
    .replaceAll("{{id}}", item.id || "")
    .replaceAll("{{type}}", item.type || "")
    .replaceAll("{{type_label}}", typeLabel)
    .replaceAll("{{title}}", item.title || "Untitled")
    .replaceAll("{{platform_label}}", item.platform_label || item.platform || "")
    .replaceAll("{{thumbnail}}", item.thumbnail || FALLBACK_THUMB)
    .replaceAll("{{view_count}}", (item.view_count ?? 0).toString())
    .replaceAll("{{duration_fmt}}", durationFmt)
    .replaceAll("{{date}}", item.date || "")
    .replaceAll("{{description}}", item.description || "");

  const wrap = document.createElement("div");
  wrap.innerHTML = html.trim();
  const el = wrap.firstElementChild;

  if (orientation === "horizontal") el.classList.add("horizontal");

  // Hide duration badge if empty
  if (!durationFmt) {
    const badge = el.querySelector(".card-duration");
    if (badge) badge.style.display = "none";
  }

  // Hide type badge if empty
  if (!typeLabel) {
    const badge = el.querySelector(".card-type-badge");
    if (badge) badge.style.display = "none";
  }

  // Chat badge: show only when item has chat
  const chatBadge = el.querySelector(".card-chat-badge");
  if (chatBadge) {
    chatBadge.style.display = item.has_chat ? "" : "none";
  }

  // Tag chips (max 3, with "+N" overflow)
  const tagsContainer = el.querySelector(".card-tags");
  if (tagsContainer && item.tags && item.tags.length > 0) {
    const visible = item.tags.slice(0, MAX_CARD_TAGS);
    const overflow = item.tags.length - MAX_CARD_TAGS;
    let tagsHTML = visible
      .map(t => `<span class="card-tag">${_esc(t)}</span>`)
      .join("");
    if (overflow > 0) {
      tagsHTML += `<span class="card-tag card-tag-more">+${overflow}</span>`;
    }
    tagsContainer.innerHTML = tagsHTML;
  }

  // Image fallback
  const img = el.querySelector(".card-thumb");
  if (img) {
    img.onerror = function () {
      if (this.dataset.fallbackApplied) return;
      this.dataset.fallbackApplied = "1";
      this.src = FALLBACK_THUMB;
    };
  }

  // Click handler — navigate to player
  el.addEventListener("click", (ev) => {
    if (ev.target.closest(".card-menu-btn") || ev.target.closest(".card-menu-dropdown"))
      return;
    const lookup = item.media_key || item.id;
    if (!item.type || !lookup) return;
    window.location.href =
      `/player.html?type=${encodeURIComponent(item.type)}&id=${encodeURIComponent(lookup)}`;
  });

  // Keyboard activation
  el.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" || ev.key === " ") {
      ev.preventDefault();
      el.click();
    }
  });

  return el;
}

function _esc(s) {
  const d = document.createElement("div");
  d.textContent = s;
  return d.innerHTML;
}
