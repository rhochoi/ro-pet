// Values that come from outside accounts. Empty value = the link stays hidden instead of broken.
// 결제는 앱의 옷장에서만 시작한다(설치 토큰이 있어야 산 Mac에 코스튬이 온다). 사이트에는 결제 링크를 두지 않는다
(function () {
  const host = typeof location === "object" ? location.hostname : "";
  const proto = typeof location === "object" ? location.protocol : "";
  // 운영 도메인(HTTPS, getropet.com)에서만 익명 일별 카운트 엔드포인트를 켠다.
  // 로컬 개발(localhost/127.0.0.1/file:) 및 테스트에서는 외부 요청 0건을 유지한다.
  const isProdSite = proto === "https:" && (host === "getropet.com" || host === "www.getropet.com");

  window.RO_SITE = {
    portal: "https://polar.sh/robot/portal",
    metricsEndpoint: isProdSite ? "https://license.getropet.com" : "",
  };

  const cfg = window.RO_SITE;
  const ok = (u) => typeof u === "string" && /^https:\/\//.test(u);
  function apply() {
    document.querySelectorAll("[data-portal]").forEach((el) => {
      if (ok(cfg.portal)) { el.href = cfg.portal; el.hidden = false; }
    });
  }
  window.RO_SITE_APPLY = apply;   // tests fill the config and call this again
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", apply);
  else apply();
})();
