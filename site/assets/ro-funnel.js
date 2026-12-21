/* Anonymous daily web funnel counter (?h=form|motion|tact|face, en/ko).
   Zero cookies, zero persistent browser storage, zero PII.
   Sends counts ONLY when RO_SITE.metricsEndpoint is configured (production getropet.com);
   stays 100% silent locally and in tests. */
(() => {
  "use strict";
  if (window.RO_FUNNEL) return;

  const HOOKS = new Set(["form", "motion", "tact", "face"]);
  const EVENTS = new Set([
    "landing_view",
    "landing_view:en",
    "landing_view:ko",
    "dmg_click",
    "dmg_click:en",
    "dmg_click:ko",
    "pet_interact:form",
    "pet_interact:motion",
    "pet_interact:tact",
    "pet_interact:face",
  ]);

  function parseHook(search) {
    try {
      const h = (new URLSearchParams(search || "").get("h") || "").toLowerCase().trim();
      return HOOKS.has(h) ? h : "none";
    } catch {
      return "none";
    }
  }

  const script = document.currentScript || [...document.scripts].find((s) => /ro-funnel\.js/.test(s.src)) || {};
  const PAGE = (script.dataset && script.dataset.page) || "home";
  const LANG = (script.dataset && script.dataset.lang) || ((document.documentElement && document.documentElement.lang) === "ko" ? "ko" : "en");
  const hook = parseHook(window.location.search);
  const sent = new Set();
  const log = [];

  function endpoint() {
    const cfg = window.RO_SITE || {};
    const ep = typeof cfg.metricsEndpoint === "string" ? cfg.metricsEndpoint.trim().replace(/\/$/, "") : "";
    return ep && (/^https:\/\//.test(ep) || ep.startsWith("/")) ? ep : "";
  }

  function track(event) {
    if (!EVENTS.has(event)) return false;
    if (sent.has(event)) return false;
    sent.add(event);
    const payload = { hook, event };
    log.push(payload);
    const ep = endpoint();
    if (!ep) return true;
    try {
      fetch(`${ep}/metrics`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        keepalive: true,
        credentials: "omit",
      }).catch(() => {});
    } catch { /* ignore */ }
    return true;
  }

  function wire() {
    if (PAGE === "home") track(LANG === "ko" ? "landing_view:ko" : "landing_view:en");

    document.addEventListener("click", (e) => {
      const a = e.target && e.target.closest ? e.target.closest('a[data-dl], a[href*="ro-pet.dmg"], a[data-download]') : null;
      if (a) track(LANG === "ko" ? "dmg_click:ko" : "dmg_click:en");
    });
  }

  window.RO_FUNNEL = {
    hook: () => hook,
    lang: () => LANG,
    events: () => log.slice(),
    track,
    parseHook,
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", wire);
  else wire();
})();
