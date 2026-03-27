/**
 * Fetch with a 5-second timeout. Returns the Response on success, null on failure.
 * On failure, retries once with a fresh AbortController before giving up.
 */
async function fetchWithRetry(url) {
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), 5000);
      const response = await fetch(url, { signal: controller.signal });
      clearTimeout(timeoutId);

      if (response.ok) {
        return await response.text();
      }
      console.error(`Attempt ${attempt + 1} failed for ${url}: ${response.statusText}`);
    } catch (err) {
      console.error(`Attempt ${attempt + 1} failed for ${url}:`, err.message);
    }
  }
  return null;
}

const NAV_FALLBACK = `<nav style="display:flex;align-items:center;gap:1rem;padding:0.75rem 2%;background:var(--primary-0,#191521);border-bottom:1px solid rgba(255,255,255,0.08)">
  <a href="/" style="color:var(--text-color,#e0e0e0);text-decoration:none;font-weight:600">Home</a>
  <a href="/browse" style="color:var(--text-color,#e0e0e0);text-decoration:none">Browse</a>
</nav>`;

document.addEventListener('DOMContentLoaded', async () => {
  const headerContainer = document.getElementById('header-container');
  const footerContainer = document.getElementById('footer-container');

  if (partialUrls.nav && headerContainer) {
    const html = await fetchWithRetry(partialUrls.nav);
    headerContainer.innerHTML = html !== null ? html : NAV_FALLBACK;
  }

  if (partialUrls.footer && footerContainer) {
    const html = await fetchWithRetry(partialUrls.footer);
    if (html !== null) {
      footerContainer.innerHTML = html;
    }
    // Footer is non-critical — leave container empty on failure.
  }
});
