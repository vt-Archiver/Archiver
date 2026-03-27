(function () {
  let initialized = false;

  function setActiveTab(tabId) {
    const tabs = document.querySelectorAll(".about-tab");
    const panels = document.querySelectorAll(".about-panel");

    tabs.forEach((tab) => {
      const active = tab.dataset.tab === tabId;
      tab.classList.toggle("active", active);
      tab.setAttribute("aria-selected", active ? "true" : "false");
      tab.tabIndex = active ? 0 : -1;
    });

    panels.forEach((panel) => {
      const active = panel.dataset.panel === tabId;
      panel.classList.toggle("active", active);
      panel.hidden = !active;
    });
  }

  function initialTabId() {
    const hash = window.location.hash.replace(/^#/, "");
    if (hash && document.querySelector(`[data-panel="${hash}"]`)) {
      return hash;
    }

    const first = document.querySelector(".about-tab");
    return first?.dataset.tab || "";
  }

  function initAboutTabs() {
    if (initialized) return;
    const tabList = document.querySelector(".about-tablist");
    if (!tabList) return;
    initialized = true;

    setActiveTab(initialTabId());

    tabList.addEventListener("click", (event) => {
      const tab = event.target instanceof Element ? event.target.closest(".about-tab") : null;
      if (!tab) return;

      const tabId = tab.dataset.tab || "";
      if (!tabId) return;
      setActiveTab(tabId);
      window.history.replaceState(null, "", `#${tabId}`);
    });

    tabList.addEventListener("keydown", (event) => {
      const tabs = [...document.querySelectorAll(".about-tab")];
      const currentIndex = tabs.indexOf(document.activeElement);
      if (currentIndex < 0) return;

      let nextIndex = currentIndex;
      if (event.key === "ArrowRight") nextIndex = (currentIndex + 1) % tabs.length;
      if (event.key === "ArrowLeft") nextIndex = (currentIndex - 1 + tabs.length) % tabs.length;
      if (nextIndex === currentIndex) return;

      event.preventDefault();
      const nextTab = tabs[nextIndex];
      const tabId = nextTab.dataset.tab || "";
      setActiveTab(tabId);
      nextTab.focus();
      window.history.replaceState(null, "", `#${tabId}`);
    });

    window.addEventListener("hashchange", () => {
      const tabId = initialTabId();
      if (tabId) setActiveTab(tabId);
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initAboutTabs);
  } else {
    initAboutTabs();
  }

  window.addEventListener("pageshow", initAboutTabs);
})();
