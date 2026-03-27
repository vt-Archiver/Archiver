import {
  loadMediacardTemplate,
  createMediacardElement
} from "../mediacard/mediacard-script.js";
import { fmtTime, escapeHtml } from "./player-script-utils.js";


/* ------------------------------------------------------------------ main  */

async function initSuggest({ apiBase, mediaId, mediaType, item }) {

  const metaTitle = document.getElementById("meta-title");
  const metaTags  = document.getElementById("meta-tags");
  const metaPlat  = document.getElementById("meta-platform");
  const metaDate  = document.getElementById("meta-date");
  const metaDur   = document.getElementById("meta-duration");
  const metaViews = document.getElementById("meta-views");
  const descWrap  = document.getElementById("meta-description-wrap");
  const descEl    = document.getElementById("meta-description");
  const descToggle = document.getElementById("btn-desc-toggle");
  const sugScroll = document.getElementById("sug-scroll");

  /* ------------- fill info section ---------------------------------- */
  if (metaTitle) metaTitle.textContent = item.title || "(untitled)";

  // Hide skeleton once real content loads
  const skeleton = document.getElementById("info-skeleton");
  if (skeleton) skeleton.remove();

  // Tags — clickable, navigate to browse with that tag
  if (metaTags && item.tags && item.tags.length > 0) {
    metaTags.innerHTML = item.tags.map(tag =>
      `<a class="info-tag" href="/browse?tags=${encodeURIComponent(tag)}">${escapeHtml(tag)}</a>`
    ).join("");
  }

  // Stats
  if (metaPlat) metaPlat.textContent = item.platform_label || item.platform || "";
  if (metaDate) metaDate.textContent = item.date || "";
  if (metaDur && item.duration) metaDur.textContent = fmtTime(item.duration);
  if (metaViews) {
    metaViews.textContent = item.view_count != null
      ? `${item.view_count.toLocaleString()} views` : "";
  }

  // Description — expandable
  if (descWrap && descEl && item.description) {
    descEl.textContent = item.description;
    descWrap.hidden = false;

    // After render, check if clamped — show toggle only if content overflows
    requestAnimationFrame(() => {
      if (descEl.scrollHeight > descEl.clientHeight + 2) {
        descToggle.hidden = false;
      }
    });

    if (descToggle) {
      descToggle.addEventListener("click", () => {
        const collapsed = descEl.classList.toggle("collapsed");
        descToggle.textContent = collapsed ? "Show more" : "Show less";
      });
    }
  }

  /* ------------- action buttons ------------------------------------- */
  document.getElementById("btn-share")
    ?.addEventListener("click", () => {
      navigator.clipboard.writeText(location.href);
      const toast = document.createElement("div");
      toast.className = "share-toast";
      toast.textContent = "Copied!";
      const btn = document.getElementById("btn-share");
      btn.style.position = "relative";
      btn.appendChild(toast);
      setTimeout(() => toast.remove(), 2000);
    });

  document.getElementById("btn-download")
    ?.addEventListener("click", () => {
      window.open(item.download_url || `${apiBase}/media/${mediaType}/${mediaId}?download=true`);
    });

  // Source link — only show if source_url exists
  const srcBtn = document.getElementById("btn-source");
  if (srcBtn && item.source_url) {
    srcBtn.href = item.source_url;
    srcBtn.hidden = false;
  }

  /* ------------- back link ------------------------------------------ */
  const backLink = document.getElementById("back-to-results");
  if (backLink && document.referrer && new URL(document.referrer).pathname === "/browse") {
    backLink.href = document.referrer;
  }

  /* ------------- suggestions rail ----------------------------------- */
  await loadMediacardTemplate();

  try {
    const response = await fetch(`${apiBase}/suggestions/${encodeURIComponent(mediaId)}?limit=10`);
    if (response.ok) {
      const payload = await response.json();
      (payload.results || []).forEach(o =>
        sugScroll.appendChild(createMediacardElement(o))
      );
    }
  } catch (err) {
    console.warn("suggestions fetch failed:", err);
  }
}

/* ------------------------------------------------------------------ */
export default initSuggest;
