// Self-contained, zero-CDN, zero-cookie realtime dashboard HTML for ro.bot Hub (/hub).
// Follows ro.bot Cream + Ink design tokens (docs/DESIGN-SYSTEM.md, site/assets/site.css).

export function renderHubHtml(initialData = null, options = {}) {
  const mode = options.mode || (initialData ? "preview" : "live");
  const initialJson = initialData
    ? JSON.stringify(initialData).replace(/</g, "\\u003c").replace(/>/g, "\\u003e")
    : "null";

  return `<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ro · 실시간 비즈니스 허브</title>
<meta name="robots" content="noindex, nofollow">
<meta name="referrer" content="no-referrer">
<style>
:root {
  --ink: #1A1917;
  --paper: #F5F2EB;
  --paper-soft: #EFE9DC;
  --card: #FFFFFF;
  --line: #E2DCCD;
  --muted: #4F4A42;
  --subtle: #6E695F;
  --accent: #FF4B1F;
  --accent-text: #9E250A;
  --bar-bg: #E7E1D3;
  --sans: -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Pretendard", "SF Pro Text", sans-serif;
  --mono: ui-monospace, "SF Mono", Menlo, monospace;
  color-scheme: light dark;
}
@media (prefers-color-scheme: dark) {
  :root {
    --ink: #F5F2EB;
    --paper: #1A1917;
    --paper-soft: #2E2C29;
    --card: #232220;
    --line: #363430;
    --muted: #DDD8CD;
    --subtle: #A7A196;
    --accent: #FF4B1F;
    --accent-text: #FFB199;
    --bar-bg: #363430;
  }
}
* { box-sizing: border-box; }
[hidden] { display: none !important; }
html, body { margin: 0; padding: 0; background: var(--paper); color: var(--ink); font: 14px/1.55 var(--sans); -webkit-font-smoothing: antialiased; }
.wrap { max-width: 1120px; margin: 0 auto; padding: 24px 20px 56px; }
.num { font-variant-numeric: tabular-nums; }
.mono { font-family: var(--mono); }

.topbar { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 14px; padding-bottom: 18px; border-bottom: 1px solid var(--line); }
.brand { display: flex; align-items: center; gap: 12px; }
.brand svg { width: 28px; height: auto; flex-shrink: 0; }
.brand .ro-b { fill: var(--ink); }
.brand .ro-e { fill: var(--paper); }
.brand-title { font-size: 18px; font-weight: 800; letter-spacing: -0.02em; line-height: 1.2; }
.brand-sub { font-size: 12px; color: var(--muted); }
.controls { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }

.live-pill {
  display: inline-flex; align-items: center; gap: 7px; padding: 5px 11px; border-radius: 999px;
  background: var(--paper-soft); border: 1px solid var(--line); font-size: 12px; font-weight: 600; color: var(--ink);
}
.live-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--accent); display: inline-block; }
.live-dot.paused { background: var(--subtle); }
@media (prefers-reduced-motion: no-preference) {
  .live-dot.active { animation: pulse 2.2s ease-in-out infinite; }
  @keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.35; } }
}

.seg { display: inline-flex; background: var(--paper-soft); padding: 3px; border-radius: 999px; border: 1px solid var(--line); }
.seg button {
  border: 0; background: transparent; color: var(--muted); font: 600 12px/1 var(--sans);
  padding: 6px 11px; border-radius: 999px; cursor: pointer; min-height: 28px;
}
.seg button[aria-pressed="true"] { background: var(--ink); color: var(--paper); }
.btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 6px;
  min-height: 32px; padding: 0 13px; border-radius: 999px; border: 1px solid var(--line);
  background: var(--card); color: var(--ink); font: 600 12px/1 var(--sans); cursor: pointer;
}
.btn:hover { background: var(--paper-soft); }
.btn.primary { background: var(--ink); color: var(--paper); border-color: var(--ink); }
.btn.primary:hover { opacity: 0.88; }
button:focus-visible, input:focus-visible { outline: 2px solid var(--ink); outline-offset: 2px; }

.auth-card {
  max-width: 460px; margin: 64px auto; background: var(--card); border: 1px solid var(--line);
  border-radius: 12px; padding: 28px;
}
.auth-card h1 { font-size: 20px; font-weight: 800; margin: 0 0 8px; letter-spacing: -0.02em; }
.auth-card p { margin: 0 0 18px; color: var(--muted); font-size: 13px; }
.auth-row { display: flex; gap: 8px; }
.auth-row input {
  flex: 1; min-height: 38px; padding: 0 12px; border-radius: 8px; border: 1px solid var(--line);
  background: var(--paper); color: var(--ink); font: 13px/1 var(--mono);
}
.auth-err { margin-top: 10px; font-size: 12px; color: var(--accent-text); font-weight: 600; min-height: 18px; }

.meta-bar {
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px;
  margin-top: 16px; padding: 10px 14px; border-radius: 12px; background: var(--paper-soft); font-size: 12px; color: var(--muted);
}
.meta-tags { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.tag {
  display: inline-flex; align-items: center; gap: 5px; padding: 3px 8px; border-radius: 6px;
  background: var(--card); border: 1px solid var(--line); font-size: 12px; font-weight: 600; color: var(--ink);
}
.tag.alert { color: var(--accent-text); }

.kpi-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-top: 16px; }
.kpi {
  background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 16px 18px;
  display: flex; flex-direction: column; gap: 4px;
}
.kpi-label { font-size: 12px; font-weight: 600; color: var(--muted); }
.kpi-val { font-size: 28px; font-weight: 800; letter-spacing: -0.03em; line-height: 1.15; }
.kpi-sub { font-size: 12px; color: var(--subtle); }

.grid-2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; margin-top: 14px; }
.card { background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 18px 20px; }
.card.full { grid-column: 1 / -1; }
.card-head { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; margin-bottom: 14px; }
.card-title { font-size: 15px; font-weight: 700; letter-spacing: -0.015em; margin: 0; }
.card-hint { font-size: 12px; color: var(--muted); }

.chart-wrap { width: 100%; overflow: hidden; }
.chart-svg { width: 100%; height: 205px; display: block; }
.chart-legend { display: flex; flex-wrap: wrap; gap: 14px; margin-top: 8px; font-size: 12px; color: var(--muted); }
.leg-item { display: inline-flex; align-items: center; gap: 6px; }
.leg-sw { width: 10px; height: 10px; border-radius: 3px; display: inline-block; }

.tbl { width: 100%; border-collapse: collapse; font-size: 13px; }
.tbl th { text-align: left; font-size: 12px; font-weight: 600; color: var(--muted); padding: 0 6px 8px 0; border-bottom: 1px solid var(--line); }
.tbl td { padding: 9px 6px 9px 0; border-bottom: 1px solid var(--line); vertical-align: middle; }
.tbl tr:last-child td { border-bottom: 0; }
.tbl .r { text-align: right; }
.bar-track { height: 7px; border-radius: 999px; background: var(--bar-bg); overflow: hidden; min-width: 72px; }
.bar-fill { height: 100%; border-radius: 999px; background: var(--ink); transition: width 180ms ease; }
.bar-fill.muted { background: var(--subtle); }
.win-badge {
  display: inline-block; margin-left: 6px; padding: 2px 7px; border-radius: 999px;
  background: var(--ink); color: var(--paper); font-size: 11px; font-weight: 700;
}

.stat-list { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.stat-box { background: var(--paper-soft); border-radius: 10px; padding: 12px 14px; }
.stat-box .k { font-size: 12px; color: var(--muted); font-weight: 600; }
.stat-box .v { font-size: 20px; font-weight: 800; margin-top: 2px; letter-spacing: -0.02em; }
.stat-box .s { font-size: 12px; color: var(--subtle); margin-top: 2px; }

.survey-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.q-block { background: var(--paper-soft); border-radius: 10px; padding: 12px 14px; }
.q-head { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; margin-bottom: 8px; }
.q-title { font-size: 13px; font-weight: 700; }
.q-n { font-size: 12px; color: var(--muted); }
.choice-row { display: grid; grid-template-columns: 1fr 74px 44px; align-items: center; gap: 8px; font-size: 12px; margin: 5px 0; }
.quote-list { display: flex; flex-direction: column; gap: 8px; max-height: 280px; overflow-y: auto; }
.quote-item { background: var(--paper-soft); border-radius: 10px; padding: 10px 12px; display: flex; flex-direction: column; gap: 4px; }
.quote-text { font-size: 13px; font-weight: 600; color: var(--ink); }
.quote-meta { font-size: 12px; color: var(--muted); display: flex; gap: 8px; }
.empty { color: var(--muted); font-size: 13px; padding: 14px 0; }

@media (max-width: 680px) {
  .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .grid-2, .survey-grid { grid-template-columns: 1fr; }
}
@media (max-width: 520px) {
  .kpi-grid, .stat-list { grid-template-columns: 1fr; }
}
</style>
</head>
<body>
<div class="wrap">
  <header class="topbar">
    <div class="brand">
      <svg viewBox="0 0 145.67 139.33" aria-hidden="true">
        <rect class="ro-b" width="120.33" height="50.67" rx="25.33"/>
        <rect class="ro-b" y="57" width="95" height="38" rx="19"/>
        <rect class="ro-b" y="101.33" width="145.67" height="38" rx="19"/>
        <rect class="ro-e" x="57" y="11.08" width="12.67" height="25.33" rx="6.33"/>
        <rect class="ro-e" x="82.33" y="14.25" width="11.08" height="20.58" rx="5.54"/>
      </svg>
      <div>
        <div class="brand-title">ro.bot 실시간 비즈니스 허브</div>
        <div class="brand-sub">웹 유입 · 코스튬(Polar) 결제 · 인앱 말풍선 설문(ro-survey) 통합 뷰 (PII 0건)</div>
      </div>
    </div>
    <div class="controls" id="controls" hidden>
      <span class="live-pill" id="livePill"><span class="live-dot active" id="liveDot"></span><span id="liveText">실시간 · 15초</span></span>
      <div class="seg" role="group" aria-label="조회 기간" id="periodSeg">
        <button type="button" data-days="7" aria-pressed="false">7일</button>
        <button type="button" data-days="14" aria-pressed="true">14일</button>
        <button type="button" data-days="30" aria-pressed="false">30일</button>
        <button type="button" data-days="all" aria-pressed="false">전체</button>
      </div>
      <button type="button" class="btn" id="pauseBtn">일시정지</button>
      <button type="button" class="btn" id="refreshBtn">새로고침</button>
      <button type="button" class="btn" id="exportBtn">JSON 저장</button>
      <button type="button" class="btn" id="lockBtn">잠그기</button>
    </div>
  </header>

  <section class="auth-card" id="authCard" hidden>
    <h1>관리자 토큰으로 열기</h1>
    <p>허브 API는 <code>HUB_ADMIN_TOKEN</code>(Bearer)으로 보호됩니다. 토큰은 이 탭의 <code>sessionStorage</code>에만 임시 보관되며 쿠키나 URL에 남기지 않습니다.</p>
    <form class="auth-row" id="authForm">
      <input type="password" id="tokenInput" autocomplete="off" placeholder="HUB_ADMIN_TOKEN 입력" required>
      <button type="submit" class="btn primary">열기</button>
    </form>
    <div class="auth-err" id="authErr" role="alert"></div>
  </section>

  <main id="dash" hidden>
    <div class="meta-bar">
      <div class="meta-tags" id="metaTags"></div>
      <div id="updatedAt" class="num"></div>
    </div>

    <section class="kpi-grid" aria-label="핵심 지표" id="kpiGrid"></section>

    <section class="grid-2">
      <article class="card full">
        <div class="card-head">
          <h2 class="card-title">일별 퍼널 추이</h2>
          <span class="card-hint">방문 · DMG 클릭 · 코스튬 결제완료</span>
        </div>
        <div class="chart-wrap" id="trendChart"></div>
        <div class="chart-legend">
          <span class="leg-item"><span class="leg-sw" style="background:var(--bar-bg);border:1px solid var(--subtle)"></span>랜딩 방문</span>
          <span class="leg-item"><span class="leg-sw" style="background:var(--ink)"></span>DMG 다운로드 클릭</span>
          <span class="leg-item"><span class="leg-sw" style="background:var(--accent)"></span>코스튬 결제 완료</span>
        </div>
      </article>

      <article class="card">
        <div class="card-head">
          <h2 class="card-title">유입 훅별 전환 퍼널 (?h=)</h2>
          <span class="card-hint" id="topHookHint">데이터 대기 중</span>
        </div>
        <div id="hookTable"></div>
      </article>

      <article class="card">
        <div class="card-head">
          <h2 class="card-title">코스튬 결제 · 환불 원장 (Polar 익명)</h2>
          <span class="card-hint">이메일·카드정보 미저장</span>
        </div>
        <div id="commerceBox"></div>
      </article>

      <article class="card">
        <div class="card-head">
          <h2 class="card-title">인앱 말풍선 설문 응답 (ro-survey)</h2>
          <span class="card-hint" id="surveyHint"></span>
        </div>
        <div class="survey-grid" id="surveyGrid"></div>
      </article>

      <article class="card">
        <div class="card-head">
          <h2 class="card-title">고객 원문 피드 (Opt-in 자유 발화)</h2>
          <span class="card-hint">서버 자동 PII 마스킹 적용</span>
        </div>
        <div id="quotesBox"></div>
      </article>
    </section>
  </main>
</div>

<script>
(() => {
  "use strict";
  const MODE = ${JSON.stringify(mode)};
  const INITIAL = ${initialJson};
  const TOKEN_KEY = "ro_hub_admin_token";

  const HOOK_LABEL = { tact: "tact (눈치·눈 감기)", form: "form (3층 문진)", motion: "motion (탄성·움직임)", face: "face (표정)", none: "직접 유입 (none)" };
  const QUESTION_META = {
    Q01: { title: "Q01 · 절대 빼면 안 되는 1축", labels: { keep_tact: "눈치·비켜앉기", keep_form: "3단 모양·색감", keep_motion: "통통 움직임", keep_face: "표정 변화" } },
    Q02: { title: "Q02 · 눈치 반응 직후 감정", labels: { tact_delight: "센스 있네", tact_neutral: "별생각 없음", tact_annoy: "방해됐음" } },
    Q11: { title: "Q11 · 다음 업데이트 1순위", labels: { next_reactions: "눈치 반응 확장", next_cosmetic: "새 재질·색깔", next_motions: "표정·동작 추가", next_perch: "창 위 올라타기" } },
    Q19: { title: "Q19 · 7일 차 유통기한 진단", labels: { d7_grow: "더 정들었어", d7_fade: "이제 무덤덤", d7_churn: "꺼둘까 고민" } },
  };

  let currentDays = "14";
  let paused = false;
  let timer = null;
  let lastData = null;

  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmtInt = (n) => Number(n || 0).toLocaleString("ko-KR");
  const fmtMoney = (cents, cur = "USD") => {
    const val = (Number(cents || 0) / 100);
    return cur === "KRW" ? "₩" + Math.round(val).toLocaleString("ko-KR") : "$" + val.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  };

  function renderMeta(d) {
    const modeLabel = MODE === "preview" ? "미리보기 데이터" : "실시간 연결";
    const en = d.lang && d.lang.en ? d.lang.en.landing_view : 0;
    const ko = d.lang && d.lang.ko ? d.lang.ko.landing_view : 0;
    $("metaTags").innerHTML =
      '<span class="tag">' + esc(modeLabel) + '</span>' +
      '<span class="tag">저장소: ' + esc(d.storage) + '</span>' +
      '<span class="tag">PII 저장: 0건 · 쿠키 0개</span>' +
      (en + ko > 0 ? '<span class="tag">EN ' + fmtInt(en) + ' · KO ' + fmtInt(ko) + '</span>' : '') +
      (d.commerce.refunds > 0 ? '<span class="tag alert">환불 ' + fmtInt(d.commerce.refunds) + '</span>' : '');
    const t = new Date(d.generated_at);
    const ts = Number.isNaN(t.getTime()) ? d.generated_at : t.toLocaleString("ko-KR", { hour12: false });
    $("updatedAt").textContent = "기준일 " + d.cutoff_day + "~ · 마지막 갱신 " + ts;
  }

  function renderKpis(d) {
    const k = d.kpis;
    const cards = [
      { label: "랜딩 방문", val: fmtInt(k.landing_view), sub: "EN " + fmtInt(d.lang && d.lang.en ? d.lang.en.landing_view : 0) + " · KO " + fmtInt(d.lang && d.lang.ko ? d.lang.ko.landing_view : 0) },
      { label: "DMG 다운로드 전환", val: k.dmg_rate + "%", sub: "클릭 " + fmtInt(k.dmg_click) + "건 / 방문 " + fmtInt(k.landing_view) + "건" },
      { label: "옷장 결제창 → 완료", val: k.checkout_rate + "%", sub: "결제 " + fmtInt(k.orders_paid) + "건 / 진입 " + fmtInt(k.buy_clicks) + "건" },
      { label: "기간 순매출 (코스튬)", val: fmtMoney(k.net_cents, k.currency), sub: "말풍선 설문 " + fmtInt(k.survey_answered) + "건 (" + k.survey_completion_rate + "%)" },
    ];
    $("kpiGrid").innerHTML = cards.map((c) =>
      '<div class="kpi"><div class="kpi-label">' + esc(c.label) + '</div><div class="kpi-val num">' + esc(c.val) + '</div><div class="kpi-sub num">' + esc(c.sub) + '</div></div>'
    ).join("");
  }

  function renderTrend(daily) {
    if (!daily || !daily.length) {
      $("trendChart").innerHTML = '<div class="empty">선택한 기간에 아직 수집된 일별 이벤트가 없습니다.</div>';
      return;
    }
    const W = 960, H = 200, padL = 38, padR = 16, padT = 16, padB = 28;
    const plotW = W - padL - padR, plotH = H - padT - padB;
    const maxY = Math.max(4, ...daily.map((d) => Math.max(d.landing_view, d.dmg_click, d.order_paid)));
    const xAt = (i) => daily.length === 1 ? padL + plotW / 2 : padL + (i / (daily.length - 1)) * plotW;
    const yAt = (v) => padT + plotH - (v / maxY) * plotH;

    const landPts = daily.map((d, i) => xAt(i).toFixed(1) + "," + yAt(d.landing_view).toFixed(1));
    const dmgPts = daily.map((d, i) => xAt(i).toFixed(1) + "," + yAt(d.dmg_click).toFixed(1));
    const areaPath = "M " + xAt(0).toFixed(1) + "," + (padT + plotH) + " L " + landPts.join(" L ") + " L " + xAt(daily.length - 1).toFixed(1) + "," + (padT + plotH) + " Z";
    const gridLines = [0, 0.5, 1].map((r) => {
      const y = (padT + plotH * (1 - r)).toFixed(1);
      const v = Math.round(maxY * r);
      return '<line x1="' + padL + '" y1="' + y + '" x2="' + (W - padR) + '" y2="' + y + '" stroke="var(--line)" stroke-dasharray="3 3"/>' +
        '<text x="' + (padL - 8) + '" y="' + (Number(y) + 4) + '" text-anchor="end" font-size="11" fill="var(--subtle)">' + v + '</text>';
    }).join("");

    const step = Math.max(1, Math.ceil(daily.length / 7));
    const xLabels = daily.map((d, i) => {
      if (i % step !== 0 && i !== daily.length - 1) return "";
      return '<text x="' + xAt(i).toFixed(1) + '" y="' + (H - 8) + '" text-anchor="middle" font-size="11" fill="var(--subtle)">' + esc(d.day.slice(5)) + '</text>';
    }).join("");

    const paidDots = daily.map((d, i) => d.order_paid > 0
      ? '<circle cx="' + xAt(i).toFixed(1) + '" cy="' + yAt(d.order_paid).toFixed(1) + '" r="4.5" fill="var(--accent)"><title>' + esc(d.day) + ': 결제 ' + d.order_paid + '건</title></circle>'
      : ''
    ).join("");

    $("trendChart").innerHTML =
      '<svg class="chart-svg" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="일별 방문·다운로드·결제 추이">' +
      gridLines +
      '<path d="' + areaPath + '" fill="var(--bar-bg)" opacity="0.55"/>' +
      '<polyline fill="none" stroke="var(--subtle)" stroke-width="1.5" points="' + landPts.join(" ") + '"/>' +
      '<polyline fill="none" stroke="var(--ink)" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round" points="' + dmgPts.join(" ") + '"/>' +
      paidDots + xLabels +
      '</svg>';
  }

  function renderHooks(d) {
    const top = d.top_hook;
    $("topHookHint").textContent = top ? ("1위: " + top.hook + " (" + top.dmg_rate + "%)") : "데이터 대기 중";
    const rows = d.hooks.slice().sort((a, b) => b.dmg_rate - a.dmg_rate || b.landing_view - a.landing_view);
    const maxRate = Math.max(10, ...rows.map((r) => r.dmg_rate));
    $("hookTable").innerHTML =
      '<table class="tbl"><thead><tr><th>훅</th><th class="r">방문</th><th class="r">DMG</th><th class="r">전환율</th><th style="width:88px"></th></tr></thead><tbody>' +
      rows.map((r) => {
        const isTop = top && r.hook === top.hook;
        const w = Math.round((r.dmg_rate / maxRate) * 100);
        return '<tr><td>' + esc(HOOK_LABEL[r.hook] || r.hook) + (isTop ? '<span class="win-badge">1위</span>' : '') + '</td>' +
          '<td class="r num">' + fmtInt(r.landing_view) + '</td>' +
          '<td class="r num">' + fmtInt(r.dmg_click) + '</td>' +
          '<td class="r num"><strong>' + r.dmg_rate + '%</strong></td>' +
          '<td><div class="bar-track"><div class="bar-fill' + (r.hook === "none" ? " muted" : "") + '" style="width:' + w + '%"></div></div></td></tr>';
      }).join("") + '</tbody></table>';
  }

  function renderCommerce(d) {
    const c = d.commerce;
    const planPairs = Object.entries(c.paid_by_plan || {});
    const planText = planPairs.length ? planPairs.map(([k, v]) => k + " " + v + "건").join(" · ") : "결제 대기 중";
    const buyPairs = Object.entries(c.buy_by_plan || {});
    const buyText = buyPairs.length ? buyPairs.map(([k, v]) => k + " " + v + "건").join(" · ") : "진입 기록 없음";
    $("commerceBox").innerHTML =
      '<div class="stat-list">' +
      '<div class="stat-box"><div class="k">옷장 결제 진입 (/buy)</div><div class="v num">' + fmtInt(c.buy_clicks) + '건</div><div class="s">' + esc(buyText) + '</div></div>' +
      '<div class="stat-box"><div class="k">결제 완료 (order.paid)</div><div class="v num">' + fmtInt(c.orders_paid) + '건</div><div class="s">' + esc(planText) + '</div></div>' +
      '<div class="stat-box"><div class="k">순매출 (총액 − 환불)</div><div class="v num">' + fmtMoney(c.net_cents, c.currency) + '</div><div class="s">총액 ' + fmtMoney(c.gross_cents, c.currency) + ' · 환불 ' + fmtMoney(c.refund_cents, c.currency) + '</div></div>' +
      '<div class="stat-box"><div class="k">환불 · 앱 키 수령</div><div class="v num">' + fmtInt(c.refunds) + ' / ' + fmtInt(c.costume_fetches) + '</div><div class="s">해지 ' + fmtInt(c.cancellations) + '건</div></div>' +
      '</div>';
  }

  function renderQuotes(d) {
    const list = d.survey.quotes || [];
    if (!list.length) {
      $("quotesBox").innerHTML = '<div class="empty">아직 Opt-in 자유 응답이 없습니다.</div>';
      return;
    }
    $("quotesBox").innerHTML = '<div class="quote-list">' + list.map((q) =>
      '<div class="quote-item"><div class="quote-text">“' + esc(q.quote) + '”</div>' +
      '<div class="quote-meta"><span class="mono">' + esc(q.question_id) + '</span><span>' + esc(q.display_mode || "desktop") + ' · Day ' + fmtInt(q.days_since_install) + '</span><span>' + esc(q.day) + '</span></div></div>'
    ).join("") + '</div>';
  }

  function renderSurvey(d) {
    const sv = d.survey;
    $("surveyHint").textContent = "응답 " + fmtInt(sv.answered) + "건 · 닫기 " + fmtInt(sv.dismissed) + "건 · 평균 " + fmtInt(sv.avg_latency_ms) + "ms";
    const dynamicQids = Object.keys(sv.by_question || {}).sort();
    const keys = dynamicQids.length ? dynamicQids.slice(0, 6) : Object.keys(QUESTION_META);
    $("surveyGrid").innerHTML = keys.map((qid) => {
      const meta = QUESTION_META[qid] || { title: qid, labels: {} };
      const rec = sv.by_question[qid] || { answered: 0, dismissed: 0, choices: {} };
      const total = rec.answered || 0;
      const entries = Object.keys(meta.labels).length
        ? Object.entries(meta.labels)
        : Object.keys(rec.choices || {}).map((c) => [c, c]);
      const rows = entries.map(([code, label]) => {
        const cnt = (rec.choices && rec.choices[code]) || 0;
        const pct = total > 0 ? Math.round((cnt / total) * 100) : 0;
        return '<div class="choice-row"><span>' + esc(label) + '</span><div class="bar-track"><div class="bar-fill" style="width:' + pct + '%"></div></div><span class="num" style="text-align:right">' + pct + '%</span></div>';
      }).join("");
      return '<div class="q-block"><div class="q-head"><span class="q-title">' + esc(meta.title) + '</span><span class="q-n num">n=' + fmtInt(total) + '</span></div>' + rows + '</div>';
    }).join("");
  }

  function renderAll(data) {
    lastData = data;
    $("authCard").hidden = true;
    $("dash").hidden = false;
    $("controls").hidden = false;
    renderMeta(data);
    renderKpis(data);
    renderTrend(data.daily);
    renderHooks(data);
    renderCommerce(data);
    renderQuotes(data);
    renderSurvey(data);
  }

  function showAuth(msg = "") {
    $("dash").hidden = true;
    $("controls").hidden = true;
    $("authCard").hidden = false;
    $("authErr").textContent = msg;
    if (timer) { clearInterval(timer); timer = null; }
  }

  async function fetchLive() {
    if (MODE === "preview") return;
    const token = sessionStorage.getItem(TOKEN_KEY) || "";
    if (!token) { showAuth(); return; }
    try {
      const res = await fetch("/hub/api/summary?days=" + encodeURIComponent(currentDays), {
        headers: { Authorization: "Bearer " + token },
        credentials: "omit",
        cache: "no-store",
      });
      if (res.status === 401) {
        sessionStorage.removeItem(TOKEN_KEY);
        showAuth("토큰이 일치하지 않습니다. HUB_ADMIN_TOKEN을 다시 확인해 주세요.");
        return;
      }
      if (res.status === 503) {
        showAuth("서버에 HUB_ADMIN_TOKEN이 아직 설정되지 않았습니다.");
        return;
      }
      if (!res.ok) throw new Error("HTTP " + res.status);
      renderAll(await res.json());
    } catch {
      $("liveText").textContent = "연결 재시도 중";
    }
  }

  function startLoop() {
    if (timer) clearInterval(timer);
    if (MODE === "preview" || paused) return;
    timer = setInterval(fetchLive, 15000);
  }

  $("authForm").addEventListener("submit", (e) => {
    e.preventDefault();
    const val = $("tokenInput").value.trim();
    if (!val) return;
    sessionStorage.setItem(TOKEN_KEY, val);
    $("tokenInput").value = "";
    fetchLive().then(startLoop);
  });

  $("periodSeg").addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-days]");
    if (!btn) return;
    currentDays = btn.dataset.days;
    $("periodSeg").querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b === btn)));
    if (MODE === "live") fetchLive();
  });

  $("pauseBtn").addEventListener("click", () => {
    paused = !paused;
    $("pauseBtn").textContent = paused ? "재개" : "일시정지";
    $("liveDot").className = "live-dot " + (paused ? "paused" : "active");
    $("liveText").textContent = paused ? "일시정지됨" : (MODE === "preview" ? "미리보기 모드" : "실시간 · 15초");
    if (paused && timer) { clearInterval(timer); timer = null; }
    else startLoop();
  });

  $("refreshBtn").addEventListener("click", () => { if (MODE === "live") fetchLive(); });
  $("exportBtn").addEventListener("click", () => {
    if (!lastData) return;
    const blob = new Blob([JSON.stringify(lastData, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "ro-hub-" + (lastData.generated_at || "").slice(0, 10) + ".json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  });
  $("lockBtn").addEventListener("click", () => {
    sessionStorage.removeItem(TOKEN_KEY);
    if (MODE === "preview") return;
    showAuth("잠금 완료.");
  });

  if (MODE === "preview" && INITIAL) {
    $("liveText").textContent = "샘플 미리보기";
    $("liveDot").className = "live-dot paused";
    $("lockBtn").hidden = true;
    renderAll(INITIAL);
  } else if (sessionStorage.getItem(TOKEN_KEY)) {
    fetchLive().then(startLoop);
  } else {
    showAuth();
  }
})();
</script>
</body>
</html>`;
}
