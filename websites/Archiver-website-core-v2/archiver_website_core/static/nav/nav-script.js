/* =================================================================
   BOOTSTRAP
   ================================================================= */
document.addEventListener("DOMContentLoaded", () => {
  waitForHeaderAndInit();
  handleBreakpoint();
  window.addEventListener("resize", debounce(handleBreakpoint, 120));
});

function waitForHeaderAndInit() {
  if (!document.getElementById("site-header")) {
    setTimeout(waitForHeaderAndInit, 50);
    return;
  }
  initNavVisibility();
  initBurger();
  initThemeToggle();
  initDropdowns();
  initNavSearch();
  syncNavAvatar();

  // Use config-store events instead of polling
  document.addEventListener("archiver:config-ready", () => {
    syncNavAvatar();
    if (window.themes)                    initThemesMenu();
    if (window.config?.streamer?.socials) initSocialsMenu();
    if (window.config?.resources)         initResourcesMenu();
  });
  document.addEventListener("archiver:themes-updated", () => {
    if (window.themes) initThemesMenu();
  });

  // If config already loaded before nav init, populate menus now
  syncNavAvatar();
  if (window.themes?.length)              initThemesMenu();
  if (window.config?.streamer?.socials)   initSocialsMenu();
  if (window.config?.resources)           initResourcesMenu();
}

function syncNavAvatar() {
  const navPfp = document.getElementById("nav-pfp-home");
  const pfpUrl = window.config?.streamer?.pfp_url;
  if (!navPfp || !pfpUrl) return;

  navPfp.src = pfpUrl;
  navPfp.alt = window.config?.streamer?.name
    ? `${window.config.streamer.name} home`
    : "Home";
}

/* =================================================================
   BURGER / MOBILE PANEL
   ================================================================= */
function initBurger() {
  const btn = document.getElementById("burgerBtn");
  const pnl = document.getElementById("navPanel");
  if (!btn || !pnl) return;

  btn.addEventListener("click", () => {
    const isOpen = pnl.classList.toggle("mobile-open");
    btn.setAttribute("aria-expanded", isOpen);
    btn.setAttribute("aria-label", isOpen ? "Close menu" : "Open menu");
    document.body.style.overflow = isOpen ? "hidden" : "";
  });
  pnl.addEventListener("click", (e) => {
    if (e.target.closest("a")) {
      closeMobilePanel();
    }
  });
}

function closeMobilePanel() {
  const pnl = document.getElementById("navPanel");
  const btn = document.getElementById("burgerBtn");
  if (!pnl) return;
  pnl.classList.remove("mobile-open");
  document.body.style.overflow = "";
  if (btn) {
    btn.setAttribute("aria-expanded", "false");
    btn.setAttribute("aria-label", "Open menu");
  }
  pnl.querySelectorAll(".dropdown.open").forEach(d =>
    d.classList.remove("open")
  );
}

/* =================================================================
   THEME TOGGLE
   ================================================================= */
function initThemeToggle() {
  const t = document.getElementById("themeToggle");
  if (!t) return;
  t.onclick = () => {
    window.toggleDarkLight?.();
    const pressed = t.getAttribute("aria-pressed") === "true";
    t.setAttribute("aria-pressed", !pressed);
    t.classList.toggle("toggled");
  };
}

/* =================================================================
   BREAKPOINT HELPERS
   ================================================================= */
function handleBreakpoint() {
  const isMobile = window.innerWidth <= 980;
  document.body.classList.toggle("breakpoint", isMobile);
  if (!isMobile) closeMobilePanel();
}
function debounce(fn, ms) { let t; return () => { clearTimeout(t); t = setTimeout(fn, ms); }; }

/* =================================================================
   MAIN NAV-VISIBILITY CONTROLLER
   ================================================================= */
const NEAR_TOP = 20;
const TOP_ZONE = 0.10;
const GRACE_MS = 0;

function initNavVisibility() {
  const hdr = document.getElementById("site-header");
  const hero = document.getElementById("hero");
  const optIn = document.body.classList.contains("nav-hide-on-load");
  if (!hdr) return;

  hdr.classList.add("pfp-active");
  let heroH = hero ? hero.offsetHeight : 0;
  if (hero) window.addEventListener("resize",
    () => { heroH = hero.offsetHeight; }, { passive: true });

  let pointerInZone = false;
  let navHover = false;
  let hideTimer = null;

  function needVisible() {
    if (!optIn) return true;
    return (window.scrollY > NEAR_TOP) || pointerInZone || navHover;
  }

  function update() {
    const belowHero = hero ? window.scrollY > heroH : true;
    hdr.classList.toggle("pfp-active", belowHero);

    if (needVisible()) {
      clearTimeout(hideTimer);
      hideTimer = null;
      hdr.classList.add("visible");
    } else if (!hideTimer) {
      hideTimer = setTimeout(() => hdr.classList.remove("visible"), GRACE_MS);
    }
  }

  window.addEventListener("scroll", update, { passive: true });
  window.addEventListener("mousemove", e => {
    pointerInZone = e.clientY <= window.innerHeight * TOP_ZONE;
    update();
  }, { passive: true });

  hdr.addEventListener("mouseenter", () => { navHover = true; update(); });
  hdr.addEventListener("mouseleave", () => { navHover = false; update(); });

  update();
}

/* =================================================================
   DROPDOWN MENUS (click-to-toggle + keyboard nav)
   ================================================================= */
function initDropdowns() {
  document.querySelectorAll(".dropdown").forEach(dd => {
    const trigger = dd.querySelector(".dropdown-toggle");
    const menu = dd.querySelector(".dropdown-menu");
    if (!trigger || !menu) return;

    // Click to toggle
    trigger.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      const isOpen = dd.classList.toggle("open");
      trigger.setAttribute("aria-expanded", isOpen);

      // Close sibling dropdowns
      if (isOpen) {
        dd.closest(".nav-inline, .nav-panel-list")
          ?.querySelectorAll(".dropdown.open")
          .forEach(other => {
            if (other !== dd) {
              other.classList.remove("open");
              other.querySelector(".dropdown-toggle")
                ?.setAttribute("aria-expanded", "false");
            }
          });
      }
    });

    // Keyboard navigation within menu
    trigger.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown" || e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        dd.classList.add("open");
        trigger.setAttribute("aria-expanded", "true");
        const first = menu.querySelector("a, button");
        first?.focus();
      }
    });

    menu.addEventListener("keydown", (e) => {
      const items = [...menu.querySelectorAll("a, button")];
      if (!items.length) return;
      const idx = items.indexOf(document.activeElement);

      switch (e.key) {
        case "ArrowDown":
          e.preventDefault();
          items[(idx + 1) % items.length]?.focus();
          break;
        case "ArrowUp":
          e.preventDefault();
          items[(idx - 1 + items.length) % items.length]?.focus();
          break;
        case "Escape":
          e.preventDefault();
          dd.classList.remove("open");
          trigger.setAttribute("aria-expanded", "false");
          trigger.focus();
          break;
        case "Tab":
          dd.classList.remove("open");
          trigger.setAttribute("aria-expanded", "false");
          break;
      }
    });

    // Hover behavior for desktop (keep for mouse users)
    let hoverTimer = null;
    dd.addEventListener("mouseenter", () => {
      clearTimeout(hoverTimer);
      dd.classList.add("forced-open");
    });
    dd.addEventListener("mouseleave", () => {
      hoverTimer = setTimeout(() => dd.classList.remove("forced-open"), 100);
    });
  });

  // Close dropdowns on outside click
  document.addEventListener("click", (e) => {
    if (!e.target.closest(".dropdown")) {
      document.querySelectorAll(".dropdown.open").forEach(dd => {
        dd.classList.remove("open");
        dd.querySelector(".dropdown-toggle")?.setAttribute("aria-expanded", "false");
      });
    }
  });
}

/* =================================================================
   NAV SEARCH
   ================================================================= */
function initNavSearch() {
  const inputs = [
    document.getElementById("navSearchInput"),
    document.getElementById("navSearchInputMobile")
  ].filter(Boolean);

  inputs.forEach(input => {
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        const query = input.value.trim();
        if (!query) return;
        // If on browse page, dispatch event; otherwise navigate
        if (window.location.pathname.includes("browse")) {
          document.dispatchEvent(
            new CustomEvent("archiver:search", { detail: { query } })
          );
        } else {
          window.location.href = `/browse?q=${encodeURIComponent(query)}`;
        }
      }
    });
  });
}

/* =================================================================
   MENU FILLERS  (themes / socials / resources)
   ================================================================= */
function fillBoth(dID, mID, html) {
  const d = document.getElementById(dID);
  const m = document.getElementById(mID);
  if (d) d.innerHTML = html;
  if (m) m.innerHTML = html;
}

/* Themes */
function initThemesMenu() {
  const list = window.themes || [];
  const html = list.map((t, i) =>
    `<li class="dropdown-item" role="none"><a href="#" role="menuitem" data-idx="${i}">${t.name}` +
    (i === window.currentThemeIndex ? " ✓" : "") +
    `</a></li>`
  ).join("");
  fillBoth("themes-desktop", "themes-mobile", html || '<li role="none">No themes</li>');

  document.querySelectorAll("[data-idx]").forEach(a => {
    a.onclick = e => {
      e.preventDefault();
      window.applyThemeIndex?.(+a.dataset.idx);
      initThemesMenu();
    };
  });
}

/* Socials */
function initSocialsMenu() {
  const soc = window.config?.streamer?.socials || {};
  const arr = [];
  const add = (l, u) => u && arr.push({ l, u });
  add("Twitch", soc.twitch);
  add("Twitter", soc.twitter);
  add("Bluesky", soc.bluesky);
  add("Mastodon", soc.mastodon);
  if (typeof soc.youtube === "object") add("YouTube", soc.youtube.url_name || soc.youtube.url_id);
  add("Discord", soc.discord);
  add("TikTok", soc.tiktok);

  const html = arr.length
    ? arr.map(i => `<li class="dropdown-item" role="none"><a href="${i.u}" target="_blank" role="menuitem">${i.l}</a></li>`).join("")
    : '<li class="dropdown-item" role="none">No socials</li>';
  fillBoth("socials-desktop", "socials-mobile", html);
}

/* Resources */
function initResourcesMenu() {
  const res = window.config?.resources || {};
  const arr = [];
  for (const [k, v] of Object.entries(res)) {
    const o = typeof v === "object" ? v : { url: v };
    if (!o.url) continue;
    arr.push({ l: o.label || k.replace(/_/g, " "), u: o.url, t: o.target ?? "_blank" });
  }
  const html = arr.length
    ? arr.map(i => `<li class="dropdown-item" role="none"><a href="${i.u}" target="${i.t}" role="menuitem">${i.l}</a></li>`).join("")
    : '<li class="dropdown-item" role="none">No resources</li>';
  fillBoth("resources-desktop", "resources-mobile", html);
}
