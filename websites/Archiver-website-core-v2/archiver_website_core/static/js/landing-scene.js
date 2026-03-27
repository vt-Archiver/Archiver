(function () {
  const DEFAULT_MARKS = [
    { top: "12%", left: "10%", delay_ms: 0 },
    { top: "18%", right: "12%", delay_ms: 850 },
    { top: "56%", left: "4%", delay_ms: 1400 },
    { top: "42%", right: "6%", delay_ms: 2100 },
    { bottom: "18%", left: "14%", delay_ms: 2800 },
    { bottom: "12%", right: "8%", delay_ms: 3400 },
  ];

  const DEFAULT_BADGE_LABELS = ["Streams", "VODs", "Clips"];
  const DEFAULT_META_BITS = [];
  const BADGE_SLOT_CLASSES = [
    "hero-badge-slot-a",
    "hero-badge-slot-b",
    "hero-badge-slot-c",
    "hero-badge-slot-d",
  ];

  function textList(value) {
    if (!Array.isArray(value)) return [];
    return value
      .map((item) => (typeof item === "string" ? item.trim() : ""))
      .filter(Boolean);
  }

  function delayValue(value, fallbackMs) {
    if (typeof value === "number" && Number.isFinite(value)) return `${value}ms`;
    if (typeof value === "string" && value.trim()) return value.trim();
    return `${fallbackMs}ms`;
  }

  function fillMarks(root, marks, defaultCharacter) {
    if (!root) return;
    root.innerHTML = "";

    const activeMarks = Array.isArray(marks) && marks.length ? marks : DEFAULT_MARKS;
    activeMarks.slice(0, 8).forEach((mark, index) => {
      const node = document.createElement("span");
      node.className = "hero-mark";
      node.textContent =
        typeof mark?.char === "string" && mark.char.trim()
          ? mark.char.trim()
          : defaultCharacter;

      for (const key of ["top", "right", "bottom", "left"]) {
        if (typeof mark?.[key] === "string" && mark[key].trim()) {
          node.style[key] = mark[key].trim();
        }
      }

      node.style.setProperty("--hero-mark-delay", delayValue(mark?.delay_ms, index * 700));
      node.style.setProperty("--hero-mark-duration", delayValue(mark?.duration_ms, 7200 + index * 250));
      root.appendChild(node);
    });
  }

  function fillBadges(root, labels) {
    if (!root) return;
    root.innerHTML = "";

    const activeLabels = textList(labels);
    const displayLabels = activeLabels.length ? activeLabels : DEFAULT_BADGE_LABELS;

    displayLabels.slice(0, BADGE_SLOT_CLASSES.length).forEach((label, index) => {
      const node = document.createElement("span");
      node.className = `hero-badge ${BADGE_SLOT_CLASSES[index]}`;
      node.style.setProperty("--hero-badge-delay", `${index * 650}ms`);
      node.textContent = label;
      root.appendChild(node);
    });
  }

  function fillMeta(root, bits) {
    if (!root) return;
    root.innerHTML = "";

    const activeBits = textList(bits);
    const displayBits = activeBits.length ? activeBits : DEFAULT_META_BITS;

    if (!displayBits.length) {
      root.hidden = true;
      return;
    }

    displayBits.forEach((bit) => {
      const item = document.createElement("span");
      item.className = "hero-meta-item";
      item.textContent = bit;
      item.dataset.metaIndex = String(root.children.length);
      root.appendChild(item);
    });

    root.hidden = false;
  }

  function fillKicker(node, value) {
    if (!node) return;
    const text = typeof value === "string" ? value.trim() : "";
    node.textContent = text;
    node.hidden = !text;
  }

  function fillAsset(landing) {
    const shell = document.getElementById("hero-asset-shell");
    const asset = document.getElementById("hero-asset");
    if (!shell || !asset) return;

    const assetUrl = typeof landing?.asset_url === "string" ? landing.asset_url.trim() : "";
    if (!assetUrl) {
      shell.hidden = true;
      asset.removeAttribute("src");
      asset.alt = "";
      return;
    }

    asset.src = assetUrl;
    asset.alt = typeof landing?.asset_alt === "string" ? landing.asset_alt.trim() : "";
    shell.hidden = false;
  }

  function applyTitleLink(landing) {
    const title = document.getElementById("hero-title");
    if (!title) return;

    const baseTitle = title.dataset.baseTitle || title.textContent || "";
    title.dataset.baseTitle = baseTitle;

    const titleLink =
      landing && typeof landing.title_link === "object" && landing.title_link
        ? landing.title_link
        : null;
    if (!titleLink) {
      title.textContent = baseTitle;
      return;
    }

    const matchText =
      typeof titleLink.match_text === "string" && titleLink.match_text.trim()
        ? titleLink.match_text.trim()
        : "";
    const href =
      typeof titleLink.href === "string" && titleLink.href.trim()
        ? titleLink.href.trim()
        : "";
    if (!matchText || !href || !baseTitle.includes(matchText)) {
      title.textContent = baseTitle;
      return;
    }

    const before = baseTitle.slice(0, baseTitle.indexOf(matchText));
    const after = baseTitle.slice(baseTitle.indexOf(matchText) + matchText.length);

    title.replaceChildren();
    if (before) {
      title.appendChild(document.createTextNode(before));
    }

    const link = document.createElement("a");
    link.className = "hero-title-link";
    link.href = href;
    link.textContent = matchText;
    if (typeof titleLink.hover_label === "string" && titleLink.hover_label.trim()) {
      link.dataset.hoverLabel = titleLink.hover_label.trim();
    }
    if (typeof titleLink.title === "string" && titleLink.title.trim()) {
      link.title = titleLink.title.trim();
      link.setAttribute("aria-label", titleLink.title.trim());
    }
    title.appendChild(link);

    if (after) {
      title.appendChild(document.createTextNode(after));
    }
  }

  function initLandingBrowseJump() {
    const main = document.getElementById("main-content");
    if (!main || main.dataset.browseJumpBound === "1") return;

    main.dataset.browseJumpBound = "1";
    main.addEventListener("click", (event) => {
      if (document.body.classList.contains("landing-navigating")) return;
      const source = event.target instanceof Element ? event.target : null;
      if (
        source?.closest("a, button, input, textarea, select, .hero-meta-item-trigger")
      ) {
        return;
      }
      if (window.getSelection?.().toString()) return;

      document.body.classList.add("landing-navigating");
      window.ArchiverPageTransitions?.markPage("landing");
      window.setTimeout(() => {
        window.location.assign("/browse");
      }, 360);
    });
  }

  function bindEasterEgg(root, easterEgg) {
    document.body.classList.remove("landing-easter-egg-active");
    if (!root || !easterEgg || typeof easterEgg !== "object") return;

    const altText =
      typeof easterEgg.alt_text === "string" && easterEgg.alt_text.trim()
        ? easterEgg.alt_text.trim()
        : "";
    if (!altText) return;

    const targetIndex = Number.isInteger(easterEgg.target_index) ? easterEgg.target_index : 0;
    const activationClicks =
      Number.isInteger(easterEgg.activation_clicks) && easterEgg.activation_clicks > 0
        ? easterEgg.activation_clicks
        : 3;
    const target = root.querySelector(`[data-meta-index="${targetIndex}"]`);
    if (!target) return;

    const baseText =
      typeof easterEgg.base_text === "string" && easterEgg.base_text.trim()
        ? easterEgg.base_text.trim()
        : target.textContent?.trim() || "";
    const typedTrigger =
      typeof easterEgg.typed_trigger === "string" && easterEgg.typed_trigger.trim()
        ? easterEgg.typed_trigger.trim().toLowerCase()
        : "";
    const unlockThemeName =
      typeof easterEgg.unlock_theme === "string" && easterEgg.unlock_theme.trim()
        ? easterEgg.unlock_theme.trim()
        : "";
    let typedBuffer = "";
    const pfp = document.getElementById("streamer-pfp");
    const configuredBasePfp =
      typeof window.config?.streamer?.pfp_url === "string" && window.config.streamer.pfp_url.trim()
        ? window.config.streamer.pfp_url.trim()
        : "";
    const basePfp =
      pfp?.dataset.baseSrc ||
      configuredBasePfp ||
      pfp?.getAttribute("src") ||
      pfp?.currentSrc ||
      "";
    const easterPfp =
      typeof easterEgg.pfp_url === "string" && easterEgg.pfp_url.trim()
        ? easterEgg.pfp_url.trim()
        : "";
    if (pfp) {
      pfp.dataset.baseSrc = basePfp;
    }

    const applyState = (active) => {
      document.body.classList.toggle("landing-easter-egg-active", active);
      target.textContent = active ? altText : baseText;
      if (pfp && pfp.dataset.baseSrc) {
        pfp.src = active && easterPfp ? easterPfp : pfp.dataset.baseSrc;
      }
      if (active && unlockThemeName) {
        window.unlockHiddenTheme?.(unlockThemeName, { activate: true });
      }
    };

    const toggleState = () => {
      applyState(!document.body.classList.contains("landing-easter-egg-active"));
    };

    applyState(false);

    const nail = document.getElementById("hero-nail");
    const nailArt = document.getElementById("hero-nail-art");
    const nailAssetUrl =
      typeof easterEgg.nail_asset_url === "string" && easterEgg.nail_asset_url.trim()
        ? easterEgg.nail_asset_url.trim()
        : "";
    if (nail && nailArt) {
      if (nailAssetUrl) {
        nailArt.src = nailAssetUrl;
        nail.hidden = false;
      } else {
        nailArt.removeAttribute("src");
        nail.hidden = true;
      }
    }

    target.classList.add("hero-meta-item-trigger");
    target.textContent = baseText;
    target.title = typedTrigger
      ? `Click ${activationClicks} times or type ${typedTrigger}`
      : `Click ${activationClicks} times`;

    target.addEventListener("click", (event) => {
      if (event.detail < activationClicks) return;
      toggleState();
    });

    if (typedTrigger) {
      window.addEventListener("keydown", (event) => {
        if (event.ctrlKey || event.metaKey || event.altKey) return;
        if (event.key === "Escape") {
          typedBuffer = "";
          return;
        }
        if (event.key === "Backspace") {
          typedBuffer = typedBuffer.slice(0, -1);
          return;
        }
        if (event.key.length !== 1) return;

        typedBuffer = (typedBuffer + event.key.toLowerCase()).slice(-typedTrigger.length);
        if (typedBuffer === typedTrigger) {
          typedBuffer = "";
          toggleState();
        }
      });
    }
  }

  function applyLandingScene(config) {
    if (!document.getElementById("hero")) return;
    const visual = document.getElementById("hero-visual");
    if (visual) visual.classList.remove("hero-visual-static");

    const branding =
      config && typeof config.branding === "object" && config.branding
        ? config.branding
        : {};
    const landing =
      branding && typeof branding.landing === "object" && branding.landing
        ? branding.landing
        : {};

    if (landing.enabled === false) {
      if (visual) visual.classList.add("hero-visual-static");
      const marks = document.getElementById("hero-mark-layer");
      const badges = document.getElementById("hero-badge-layer");
      if (marks) marks.innerHTML = "";
      if (badges) badges.innerHTML = "";
      fillMeta(document.getElementById("hero-meta"), []);
      fillKicker(document.getElementById("hero-kicker"), "");
      fillAsset({});
      return;
    }

    fillMarks(
      document.getElementById("hero-mark-layer"),
      landing.marks,
      typeof landing.mark_character === "string" && landing.mark_character.trim()
        ? landing.mark_character.trim()
        : "+"
    );
    fillBadges(document.getElementById("hero-badge-layer"), landing.badge_labels);
    fillMeta(document.getElementById("hero-meta"), landing.meta_bits);
    fillKicker(document.getElementById("hero-kicker"), landing.kicker);
    fillAsset(landing);
    applyTitleLink(landing);
    initLandingBrowseJump();
    bindEasterEgg(document.getElementById("hero-meta"), landing.easter_egg);

    // "Browse the archive" CTA button
    const heroCopy = document.querySelector(".hero-copy");
    if (heroCopy && !heroCopy.querySelector(".hero-cta")) {
      const cta = document.createElement("a");
      cta.href = "/browse";
      cta.className = "hero-cta";
      cta.textContent = "Browse the archive \u2192";
      heroCopy.appendChild(cta);
    }
  }

  document.addEventListener("archiver:config-ready", function () {
    applyLandingScene(window.config || {});
  });

  if (window.config) {
    applyLandingScene(window.config);
  }
})();
