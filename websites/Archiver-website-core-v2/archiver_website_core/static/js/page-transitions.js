(function () {
  const LAST_PAGE_KEY = "archiver:last-page";
  let flyOutActive = false;
  let flyOutBound = false;

  function currentPage() {
    const path = window.location.pathname;
    if (path === "/") return "landing";
    if (path.startsWith("/browse")) return "browse";
    if (path.startsWith("/player")) return "player";
    if (/^\/(themes|socials|about|resources|mika-melatika)(\/|$)/.test(path)) return "info";
    return path;
  }

  function readLastPage() {
    try {
      return window.sessionStorage?.getItem(LAST_PAGE_KEY) || "";
    } catch {
      return "";
    }
  }

  function markPage(page) {
    try {
      if (page) window.sessionStorage?.setItem(LAST_PAGE_KEY, page);
    } catch {}
  }

  function runTransition(baseClass, readyClass) {
    const body = document.body;
    if (!body) return;

    body.classList.remove(baseClass, readyClass);
    body.classList.add(baseClass);
    requestAnimationFrame(() => {
      requestAnimationFrame(() => body.classList.add(readyClass));
    });
    window.setTimeout(() => {
      body.classList.remove(baseClass, readyClass);
    }, 520);
  }

  /** Reset PFP to clean state — removes all animation classes and inline styles. */
  function resetPfp() {
    const pfp = document.getElementById("streamer-pfp");
    if (!pfp) return null;
    pfp.classList.remove("pfp-fly-in", "pfp-fly-out");
    pfp.style.removeProperty("opacity");
    pfp.style.removeProperty("transform");
    return pfp;
  }

  function applyTransitions() {
    document.body.classList.remove("theatre", "landing-navigating");
    flyOutActive = false;

    const page = currentPage();
    const previous = readLastPage();

    if (page === "browse" && previous === "landing") {
      runTransition("browse-enter", "browse-enter-ready");
    }

    // Returning to landing from any other page: clean up and fly PFP in
    if (page === "landing") {
      const pfp = resetPfp();
      if (pfp && previous && previous !== "landing") {
        // Force a reflow so the browser registers the clean state before animating
        void pfp.offsetWidth;
        pfp.classList.add("pfp-fly-in");
        pfp.addEventListener("animationend", () => {
          pfp.classList.remove("pfp-fly-in");
        }, { once: true });
      }

      // Bind fly-out handler (only once)
      if (!flyOutBound) {
        flyOutBound = true;
        setupFlyOut();
      }
    }

    markPage(page);
  }

  function setupFlyOut() {
    document.addEventListener("click", (e) => {
      if (flyOutActive) return;
      if (currentPage() !== "landing") return;

      const link = e.target.closest("a[href]");
      if (!link) return;

      const href = link.getAttribute("href");
      if (!href || href === "/" || href === "#" || href.startsWith("http") || href.startsWith("mailto")) return;
      if (e.ctrlKey || e.metaKey || e.shiftKey || link.target === "_blank") return;

      const pfp = document.getElementById("streamer-pfp");
      if (!pfp) return;

      e.preventDefault();
      flyOutActive = true;

      pfp.classList.remove("pfp-fly-in");
      pfp.classList.add("pfp-fly-out");
      pfp.addEventListener("animationend", () => {
        window.location.href = href;
      }, { once: true });

      setTimeout(() => {
        if (flyOutActive) window.location.href = href;
      }, 500);
    });
  }

  document.addEventListener("DOMContentLoaded", applyTransitions);
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) {
      applyTransitions();
    }
  });

  window.ArchiverPageTransitions = {
    markPage,
  };
})();
