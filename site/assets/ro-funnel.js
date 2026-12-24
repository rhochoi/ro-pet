/* Anonymous daily web funnel counter (?from=instagram|ph|x|reddit|threads, ?h=, en/ko).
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
    "home_memo_typed",
    "home_wardrobe_open",
    "dmg_click_after_memo",
    "dmg_click_cold",
    "link_copy",
  ]);
  const FROM = ["instagram", "ph", "x", "reddit", "threads", "search", "phone", "other"];   // phone: 폰에서 복사한 링크로 열었다
  FROM.forEach((f) => EVENTS.add(`landing_from:${f}`));

  /* 온 길: 우리가 단 ?from= 표시가 먼저, 없으면 브라우저가 알려 준 이전 사이트를 정한 갈래로만 나눈다. 주소는 보내지 않는다.
     인스타그램 앱 안 브라우저는 이전 사이트를 안 알려 줄 때가 있어 앱 이름도 본다(앱 이름은 보내지 않는다) */
  function parseFrom(search, referrer, here, agent) {
    const tag = (new URLSearchParams(search || "").get("from") || "").toLowerCase().trim();
    if (tag) return FROM.includes(tag) ? tag : "other";
    let host = "";
    try { host = new URL(referrer).hostname.replace(/^www\./, ""); } catch { /* 이전 사이트를 모른다 */ }
    if (host && host === String(here || "").replace(/^www\./, "")) return "";
    const is = (...names) => names.some((n) => host === n || host.endsWith(`.${n}`));
    if (is("producthunt.com")) return "ph";
    if (is("x.com", "twitter.com", "t.co")) return "x";
    if (is("reddit.com")) return "reddit";
    if (is("threads.net", "threads.com")) return "threads";
    if (/(^|\.)(google|bing|duckduckgo|naver|daum|yahoo|ecosia|kagi)\./.test(host)) return "search";
    if (is("instagram.com") || /\bInstagram\b/.test(agent || "")) return "instagram";
    return host ? "other" : "";
  }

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
    if (typeof navigator !== "undefined" && navigator.webdriver) return "";   // 자동 브라우저(검사·수집기)는 방문이 아니다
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
    if (PAGE === "home") {
      track(LANG === "ko" ? "landing_view:ko" : "landing_view:en");
      const from = parseFrom(window.location.search, document.referrer, window.location.hostname, typeof navigator === "undefined" ? "" : navigator.userAgent);
      if (from) track(`landing_from:${from}`);
    }

    document.addEventListener("click", (e) => {
      const a = e.target && e.target.closest ? e.target.closest('a[data-dl], a[href*="ro-pet.dmg"], a[data-download]') : null;
      if (!a) return;
      const first = track(LANG === "ko" ? "dmg_click:ko" : "dmg_click:en");
      if (first && PAGE === "home") track(sent.has("home_memo_typed") ? "dmg_click_after_memo" : "dmg_click_cold");
    });
  }

  window.RO_FUNNEL = {
    hook: () => hook,
    lang: () => LANG,
    events: () => log.slice(),
    track,
    parseHook,
    parseFrom,
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", wire);
  else wire();
})();
