// ro.bot Realtime Business Hub — zero-PII aggregation and authenticated summary API.
// Combines HUB_DB (ro-hub: daily_metrics, daily_study, daily_funnel) + SURVEY (ro-survey: survey_answers).

const enc = (s) => new TextEncoder().encode(s);

export const HOOK_LIST = ["form", "motion", "tact", "face", "none"];
export const METRIC_HOOKS = new Set(HOOK_LIST);
export const METRIC_EVENTS = new Set([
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
export const STUDY_PAIR_AXES = {
  P1_form_ablation: ["form", "ablation"],
  P2_motion_ablation: ["motion", "ablation"],
  P3_tact_ablation: ["tact", "ablation"],
  P4_face_ablation: ["face", "ablation"],
  P5_form_vs_motion: ["form", "motion"],
  P6_tact_vs_face: ["tact", "face"],
  P7_motion_vs_tact: ["motion", "tact"],
  P8_form_vs_face: ["form", "face"],
};

export function todayUTC(now = new Date()) {
  return now.toISOString().slice(0, 10);
}

export function cutoffDayUTC(days, now = new Date()) {
  if (!Number.isFinite(days) || days <= 0) return "1970-01-01";
  const d = new Date(now.getTime() - (Math.floor(days) - 1) * 86400 * 1000);
  return d.toISOString().slice(0, 10);
}

/** Server-side PII scrubber when exposing free_text quotes to the hub UI. */
export function scrubFreeText(raw) {
  if (typeof raw !== "string") return null;
  let text = raw.replace(/[\r\n\t]+/g, " ").replace(/\s{2,}/g, " ").trim();
  if (!text) return null;
  text = text
    .replace(/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g, "[redacted]")
    .replace(/https?:\/\/\S+/gi, "[redacted]")
    .replace(/(?:\/Users\/|\/home\/|~\/|[A-Za-z]:\\)\S*/g, "[redacted]")
    .replace(/\b(?:sk|pk|whsec|ghp|gho|RO1)[_-][A-Za-z0-9._-]{6,}\b/g, "[redacted]")
    .replace(/(?:\+?\d[\d\s-]{6,}\d)/g, "[redacted]")
    .replace(/\b[0-9a-fA-F]{24,}\b/g, "[redacted]");
  if (text.length > 80) text = text.slice(0, 80).trim();
  return text || null;
}

export function hubCorsHeaders(env, methods = "POST, OPTIONS") {
  return {
    "Access-Control-Allow-Origin": (env && env.METRICS_ORIGIN) || "*",
    "Access-Control-Allow-Methods": methods,
    "Access-Control-Allow-Headers": "Content-Type",
    "Cache-Control": "no-store",
  };
}

/** Constant-time token check via SHA-256 digest comparison (WebCrypto). */
async function timingSafeTokenEqual(a, b) {
  if (typeof a !== "string" || typeof b !== "string" || !a || !b) return false;
  const [da, db] = await Promise.all([
    crypto.subtle.digest("SHA-256", enc(a)),
    crypto.subtle.digest("SHA-256", enc(b)),
  ]);
  const ba = new Uint8Array(da);
  const bb = new Uint8Array(db);
  let diff = 0;
  for (let i = 0; i < ba.length; i++) diff |= ba[i] ^ bb[i];
  return diff === 0;
}

/** Fail-closed Bearer auth check for /hub/api/* endpoints. */
export async function authorizeHub(request, env) {
  const expected = env && typeof env.HUB_ADMIN_TOKEN === "string" ? env.HUB_ADMIN_TOKEN.trim() : "";
  if (!expected) {
    return { ok: false, status: 503, error: "hub admin token is not configured" };
  }
  const auth = request.headers.get("Authorization") || "";
  if (!auth.startsWith("Bearer ")) {
    return { ok: false, status: 401, error: "missing bearer token" };
  }
  const supplied = auth.slice(7).trim();
  if (!(await timingSafeTokenEqual(supplied, expected))) {
    return { ok: false, status: 401, error: "invalid token" };
  }
  return { ok: true };
}

/** POST /metrics — anonymous daily landing/download/interaction counter. */
export async function recordMetric(request, env) {
  const headers = { ...hubCorsHeaders(env), "Content-Type": "application/json" };
  const raw = await request.text();
  if (raw.length > 512) return new Response("{}", { status: 413, headers });
  let body;
  try { body = JSON.parse(raw); } catch { return new Response("{}", { status: 400, headers }); }
  const hook = body && typeof body.hook === "string" ? body.hook : "";
  const event = body && typeof body.event === "string" ? body.event : "";
  if (!METRIC_HOOKS.has(hook) || !METRIC_EVENTS.has(event)) return new Response("{}", { status: 400, headers });

  const day = todayUTC();
  if (env && env.HUB_DB) {
    await env.HUB_DB.prepare(
      `INSERT INTO daily_metrics (day, hook, event, count) VALUES (?1, ?2, ?3, 1)
       ON CONFLICT(day, hook, event) DO UPDATE SET count = count + 1, updated_at = datetime('now')`
    ).bind(day, hook, event).run();
    return new Response(JSON.stringify({ ok: true }), { status: 202, headers });
  }
  if (env && env.METRICS) {
    const key = `m:${day}:${hook}:${event}`;
    const prev = parseInt((await env.METRICS.get(key)) || "0", 10);
    await env.METRICS.put(key, String((Number.isFinite(prev) ? prev : 0) + 1));
    return new Response(JSON.stringify({ ok: true }), { status: 202, headers });
  }
  return new Response("{}", { status: 503, headers });
}

/** POST /study — anonymous 60-second pairwise study counter. */
export async function recordStudy(request, env) {
  const headers = { ...hubCorsHeaders(env), "Content-Type": "application/json" };
  const raw = await request.text();
  if (raw.length > 512) return new Response("{}", { status: 413, headers });
  let body;
  try { body = JSON.parse(raw); } catch { return new Response("{}", { status: 400, headers }); }
  const pairId = body && typeof body.pair_id === "string" ? body.pair_id : "";
  const side = body && typeof body.chosen_side === "string" ? body.chosen_side : "";
  const isMac = body && typeof body.is_mac === "boolean" ? body.is_mac : null;
  const rxRaw = body && typeof body.reaction_ms === "number" ? body.reaction_ms : NaN;
  if (!Object.hasOwn(STUDY_PAIR_AXES, pairId) || (side !== "A" && side !== "B") || isMac === null || !Number.isFinite(rxRaw)) {
    return new Response("{}", { status: 400, headers });
  }
  const reactionMs = Math.max(50, Math.min(60000, Math.round(rxRaw)));
  const day = todayUTC();

  if (env && env.HUB_DB) {
    await env.HUB_DB.prepare(
      `INSERT INTO daily_study (day, pair_id, side, is_mac, count, sum_ms) VALUES (?1, ?2, ?3, ?4, 1, ?5)
       ON CONFLICT(day, pair_id, side, is_mac) DO UPDATE SET
         count = count + 1,
         sum_ms = sum_ms + ?5,
         updated_at = datetime('now')`
    ).bind(day, pairId, side, isMac ? 1 : 0, reactionMs).run();
    return new Response(JSON.stringify({ ok: true }), { status: 202, headers });
  }
  if (env && env.METRICS) {
    const key = `s:${day}:${pairId}:${side}:${isMac ? "mac" : "other"}`;
    const prevRaw = await env.METRICS.get(key);
    let agg = { count: 0, sum_ms: 0 };
    if (prevRaw) {
      try { agg = JSON.parse(prevRaw); } catch { agg = { count: 0, sum_ms: 0 }; }
    }
    agg.count = (Number.isFinite(agg.count) ? agg.count : 0) + 1;
    agg.sum_ms = (Number.isFinite(agg.sum_ms) ? agg.sum_ms : 0) + reactionMs;
    await env.METRICS.put(key, JSON.stringify(agg));
    return new Response(JSON.stringify({ ok: true }), { status: 202, headers });
  }
  return new Response("{}", { status: 503, headers });
}

/**
 * Record anonymous commerce/app funnel event (buy_click, order_paid, order_refunded, subscription_canceled, costume_fetch).
 * Never writes to env.LICENSES so license KV isolation stays strictly untouched.
 */
export async function recordFunnelEvent(env, { day = todayUTC(), stage, detail = "", amountCents = 0, currency = "USD" }) {
  if (!env || !stage) return false;
  const safeDetail = String(detail || "").slice(0, 40);
  const safeCurrency = String(currency || "USD").toUpperCase().slice(0, 8);
  const safeAmount = Number.isFinite(amountCents) ? Math.max(0, Math.round(amountCents)) : 0;

  if (env.HUB_DB) {
    await env.HUB_DB.prepare(
      `INSERT INTO daily_funnel (day, stage, detail, count, amount_cents, currency) VALUES (?1, ?2, ?3, 1, ?4, ?5)
       ON CONFLICT(day, stage, detail, currency) DO UPDATE SET
         count = count + 1,
         amount_cents = amount_cents + ?4,
         updated_at = datetime('now')`
    ).bind(day, stage, safeDetail, safeAmount, safeCurrency).run();
    return true;
  }
  if (env.METRICS) {
    const key = `f:${day}:${stage}:${safeDetail}:${safeCurrency}`;
    const prevRaw = await env.METRICS.get(key);
    let agg = { count: 0, amount_cents: 0 };
    if (prevRaw) {
      try { agg = JSON.parse(prevRaw); } catch { agg = { count: 0, amount_cents: 0 }; }
    }
    agg.count = (Number.isFinite(agg.count) ? agg.count : 0) + 1;
    agg.amount_cents = (Number.isFinite(agg.amount_cents) ? agg.amount_cents : 0) + safeAmount;
    await env.METRICS.put(key, JSON.stringify(agg));
    return true;
  }
  return false;
}

/** Extract anonymous costume commerce metrics from Polar webhook events (zero email/customer info). */
export function extractCommerceSignal(event, env = {}, costumeSets = { winter: "costume-winter" }) {
  if (!event || typeof event.type !== "string" || !event.data || typeof event.data !== "object") return null;
  const o = event.data;
  const productId = o.product_id ?? (o.product && o.product.id) ?? null;

  let plan = null;
  for (const set of Object.keys(costumeSets)) {
    const expectedId = env[`POLAR_PRODUCT_COSTUME_${set.toUpperCase()}`] || "";
    if (expectedId && productId === expectedId) {
      plan = set;
      break;
    }
  }
  // Ignore unrelated products when costume product IDs are configured.
  const hasConfiguredProducts = Object.keys(costumeSets).some((set) => Boolean(env[`POLAR_PRODUCT_COSTUME_${set.toUpperCase()}`]));
  if (hasConfiguredProducts && productId && !plan) return null;
  plan = plan || "other";

  const rawAmount = typeof o.net_amount === "number" ? o.net_amount
    : typeof o.total_amount === "number" ? o.total_amount
    : typeof o.amount === "number" ? o.amount
    : 0;
  const currency = typeof o.currency === "string" && o.currency ? o.currency.toUpperCase() : "USD";

  if (event.type === "order.paid") {
    return { stage: "order_paid", detail: plan, amountCents: Math.max(0, Math.round(rawAmount)), currency };
  }
  if (event.type === "order.refunded") {
    return { stage: "order_refunded", detail: plan, amountCents: Math.max(0, Math.round(rawAmount)), currency };
  }
  if (event.type === "subscription.canceled" || event.type === "subscription.revoked") {
    return { stage: "subscription_canceled", detail: plan, amountCents: 0, currency };
  }
  return null;
}

async function listKVPrefix(kv, prefix, maxKeys = 2000) {
  if (!kv || typeof kv.list !== "function") return [];
  const rows = [];
  let cursor;
  while (rows.length < maxKeys) {
    const page = await kv.list({ prefix, cursor, limit: Math.min(1000, maxKeys - rows.length) });
    const keys = (page && page.keys) || [];
    for (const k of keys) {
      const val = await kv.get(k.name);
      if (val !== null && val !== undefined) rows.push({ key: k.name, val });
    }
    if (!page || page.list_complete || !page.cursor) break;
    cursor = page.cursor;
  }
  return rows;
}

/** Pure aggregator turning normalized row arrays into the dashboard summary JSON. */
export function aggregateSummary({ days, cutoff, storage, metricRows, studyRows, funnelRows, surveyRows, quotes, now = new Date() }) {
  const hookMap = Object.fromEntries(
    HOOK_LIST.map((h) => [h, {
      hook: h,
      landing_view: 0,
      dmg_click: 0,
      interactions: 0,
      dmg_rate: 0,
    }])
  );
  const langStats = { en: { landing_view: 0, dmg_click: 0 }, ko: { landing_view: 0, dmg_click: 0 } };
  const dailyMap = new Map();
  const ensureDay = (d) => {
    if (!dailyMap.has(d)) {
      dailyMap.set(d, {
        day: d,
        landing_view: 0,
        dmg_click: 0,
        buy_click: 0,
        order_paid: 0,
        order_refunded: 0,
        subscription_canceled: 0,
        survey_responses: 0,
      });
    }
    return dailyMap.get(d);
  };

  let totalLanding = 0;
  let totalDmg = 0;
  let totalInteractions = 0;

  for (const r of metricRows) {
    if (r.day < cutoff) continue;
    const count = Number(r.count) || 0;
    const h = hookMap[r.hook] || hookMap.none;
    const d = ensureDay(r.day);
    const ev = String(r.event || "");
    if (ev === "landing_view" || ev === "landing_view:en" || ev === "landing_view:ko") {
      h.landing_view += count;
      d.landing_view += count;
      totalLanding += count;
      if (ev.endsWith(":en")) langStats.en.landing_view += count;
      if (ev.endsWith(":ko")) langStats.ko.landing_view += count;
    } else if (ev === "dmg_click" || ev === "dmg_click:en" || ev === "dmg_click:ko") {
      h.dmg_click += count;
      d.dmg_click += count;
      totalDmg += count;
      if (ev.endsWith(":en")) langStats.en.dmg_click += count;
      if (ev.endsWith(":ko")) langStats.ko.dmg_click += count;
    } else if (ev.startsWith("pet_interact:")) {
      h.interactions += count;
      totalInteractions += count;
    }
  }

  let topHook = null;
  for (const h of Object.values(hookMap)) {
    h.dmg_rate = h.landing_view > 0 ? +(h.dmg_click / h.landing_view * 100).toFixed(1) : 0;
    if (h.hook !== "none" && h.landing_view > 0) {
      if (!topHook || h.dmg_rate > topHook.dmg_rate || (h.dmg_rate === topHook.dmg_rate && h.dmg_click > topHook.dmg_click)) {
        topHook = { hook: h.hook, dmg_rate: h.dmg_rate, dmg_click: h.dmg_click, landing_view: h.landing_view };
      }
    }
  }

  // Pairwise study aggregation
  const studyAxis = {
    form: { wins: 0, total: 0, win_rate: 0 },
    motion: { wins: 0, total: 0, win_rate: 0 },
    tact: { wins: 0, total: 0, win_rate: 0 },
    face: { wins: 0, total: 0, win_rate: 0 },
  };
  let studyJudgments = 0;
  let studyMacJudgments = 0;
  let studySumMs = 0;

  for (const r of studyRows) {
    if (r.day < cutoff) continue;
    const spec = STUDY_PAIR_AXES[r.pair_id];
    if (!spec) continue;
    const count = Number(r.count) || 0;
    const sumMs = Number(r.sum_ms) || 0;
    studyJudgments += count;
    studySumMs += sumMs;
    if (r.is_mac) studyMacJudgments += count;

    const [axisA, axisB] = spec;
    if (studyAxis[axisA]) {
      studyAxis[axisA].total += count;
      if (r.side === "A") studyAxis[axisA].wins += count;
    }
    if (studyAxis[axisB]) {
      studyAxis[axisB].total += count;
      if (r.side === "B") studyAxis[axisB].wins += count;
    }
  }
  let topStudyAxis = null;
  for (const [axis, stat] of Object.entries(studyAxis)) {
    stat.win_rate = stat.total > 0 ? +(stat.wins / stat.total * 100).toFixed(1) : 0;
    if (stat.total > 0 && (!topStudyAxis || stat.win_rate > topStudyAxis.win_rate)) {
      topStudyAxis = { axis, win_rate: stat.win_rate, wins: stat.wins, total: stat.total };
    }
  }

  // Commerce & app funnel
  const commerce = {
    buy_clicks: 0,
    buy_by_plan: {},
    orders_paid: 0,
    paid_by_plan: {},
    gross_cents: 0,
    refunds: 0,
    refund_cents: 0,
    cancellations: 0,
    costume_fetches: 0,
    currency: "USD",
  };
  for (const r of funnelRows) {
    if (r.day < cutoff) continue;
    const count = Number(r.count) || 0;
    const amount = Number(r.amount_cents) || 0;
    const detail = r.detail || "other";
    const d = ensureDay(r.day);
    if (r.currency) commerce.currency = r.currency;
    if (r.stage === "buy_click") {
      commerce.buy_clicks += count;
      commerce.buy_by_plan[detail] = (commerce.buy_by_plan[detail] || 0) + count;
      d.buy_click += count;
    } else if (r.stage === "order_paid") {
      commerce.orders_paid += count;
      commerce.gross_cents += amount;
      commerce.paid_by_plan[detail] = (commerce.paid_by_plan[detail] || 0) + count;
      d.order_paid += count;
    } else if (r.stage === "order_refunded") {
      commerce.refunds += count;
      commerce.refund_cents += amount;
      d.order_refunded += count;
    } else if (r.stage === "subscription_canceled") {
      commerce.cancellations += count;
      d.subscription_canceled += count;
    } else if (r.stage === "costume_fetch") {
      commerce.costume_fetches += count;
    }
  }
  commerce.net_cents = Math.max(0, commerce.gross_cents - commerce.refund_cents);
  commerce.checkout_conversion_rate = commerce.buy_clicks > 0
    ? +(commerce.orders_paid / commerce.buy_clicks * 100).toFixed(1)
    : 0;

  // In-app bubble survey (from ro-survey survey_answers table)
  const surveyByQuestion = {};
  let surveyAnswered = 0;
  let surveyDismissed = 0;
  let surveyLatencySum = 0;

  for (const r of surveyRows) {
    const day = r.day || r.received_on;
    if (!day || day < cutoff) continue;
    const count = Number(r.count) || 0;
    const sumMs = Number(r.sum_latency_ms) || 0;
    const d = ensureDay(day);
    if (!surveyByQuestion[r.question_id]) {
      surveyByQuestion[r.question_id] = { question_id: r.question_id, answered: 0, dismissed: 0, choices: {} };
    }
    const q = surveyByQuestion[r.question_id];
    if (r.dismissed) {
      q.dismissed += count;
      surveyDismissed += count;
    } else {
      const code = r.choice_code || "other";
      q.answered += count;
      q.choices[code] = (q.choices[code] || 0) + count;
      surveyAnswered += count;
      surveyLatencySum += sumMs;
      d.survey_responses += count;
    }
  }

  const daily = [...dailyMap.values()].sort((a, b) => a.day.localeCompare(b.day));
  const filteredQuotes = (quotes || [])
    .filter((q) => (q.day || q.received_on || "") >= cutoff)
    .map((q) => ({
      day: q.day || q.received_on,
      question_id: q.question_id,
      display_mode: q.display_mode || "desktop",
      days_since_install: Number(q.days_since_install) || 0,
      quote: scrubFreeText(q.quote ?? q.free_text) || "",
    }))
    .filter((q) => q.quote)
    .slice(0, 30);

  return {
    generated_at: now.toISOString(),
    period_days: days,
    cutoff_day: cutoff,
    storage,
    privacy: { pii_stored: 0, cookies: 0, local_first: true },
    kpis: {
      landing_view: totalLanding,
      dmg_click: totalDmg,
      dmg_rate: totalLanding > 0 ? +(totalDmg / totalLanding * 100).toFixed(1) : 0,
      pet_interactions: totalInteractions,
      buy_clicks: commerce.buy_clicks,
      orders_paid: commerce.orders_paid,
      checkout_rate: commerce.checkout_conversion_rate,
      net_cents: commerce.net_cents,
      currency: commerce.currency,
      survey_answered: surveyAnswered,
      survey_completion_rate: (surveyAnswered + surveyDismissed) > 0
        ? +(surveyAnswered / (surveyAnswered + surveyDismissed) * 100).toFixed(1)
        : 0,
    },
    lang: langStats,
    hooks: Object.values(hookMap),
    top_hook: topHook,
    study: {
      total_judgments: studyJudgments,
      mac_share: studyJudgments > 0 ? +(studyMacJudgments / studyJudgments * 100).toFixed(1) : 0,
      avg_reaction_ms: studyJudgments > 0 ? Math.round(studySumMs / studyJudgments) : 0,
      axes: studyAxis,
      top_axis: topStudyAxis,
    },
    commerce,
    survey: {
      answered: surveyAnswered,
      dismissed: surveyDismissed,
      avg_latency_ms: surveyAnswered > 0 ? Math.round(surveyLatencySum / surveyAnswered) : 0,
      by_question: surveyByQuestion,
      quotes: filteredQuotes,
    },
    daily,
  };
}

/** GET /hub/api/summary?days=14 — authenticated real-time hub summary. */
export async function getHubSummary(request, env) {
  const headers = {
    "Content-Type": "application/json",
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Robots-Tag": "noindex, nofollow",
  };
  const auth = await authorizeHub(request, env);
  if (!auth.ok) {
    return new Response(JSON.stringify({ error: auth.error }), { status: auth.status, headers });
  }

  const url = new URL(request.url);
  const rawDays = url.searchParams.get("days");
  const days = rawDays === "all" ? 0 : Math.max(1, Math.min(365, parseInt(rawDays || "14", 10) || 14));
  const cutoff = cutoffDayUTC(days);

  let metricRows = [];
  let studyRows = [];
  let funnelRows = [];
  let surveyRows = [];
  let quotes = [];
  const storageParts = [];

  if (env && env.HUB_DB) {
    storageParts.push("d1:ro-hub");
    const [mRes, sRes, fRes] = await Promise.all([
      env.HUB_DB.prepare("SELECT day, hook, event, count FROM daily_metrics WHERE day >= ?1").bind(cutoff).all(),
      env.HUB_DB.prepare("SELECT day, pair_id, side, is_mac, count, sum_ms FROM daily_study WHERE day >= ?1").bind(cutoff).all(),
      env.HUB_DB.prepare("SELECT day, stage, detail, count, amount_cents, currency FROM daily_funnel WHERE day >= ?1").bind(cutoff).all(),
    ]);
    metricRows = (mRes && mRes.results) || [];
    studyRows = (sRes && sRes.results) || [];
    funnelRows = (fRes && fRes.results) || [];
  } else if (env && env.METRICS) {
    storageParts.push("kv:metrics");
    const [mKV, sKV, fKV] = await Promise.all([
      listKVPrefix(env.METRICS, "m:"),
      listKVPrefix(env.METRICS, "s:"),
      listKVPrefix(env.METRICS, "f:"),
    ]);
    for (const { key, val } of mKV) {
      const p = key.split(":");
      if (p.length >= 4) metricRows.push({ day: p[1], hook: p[2], event: p.slice(3).join(":"), count: parseInt(val, 10) || 0 });
    }
    for (const { key, val } of sKV) {
      const p = key.split(":");
      if (p.length === 5) {
        try {
          const parsed = JSON.parse(val);
          studyRows.push({ day: p[1], pair_id: p[2], side: p[3], is_mac: p[4] === "mac" ? 1 : 0, count: parsed.count || 0, sum_ms: parsed.sum_ms || 0 });
        } catch { /* skip */ }
      }
    }
    for (const { key, val } of fKV) {
      const p = key.split(":");
      if (p.length >= 5) {
        try {
          const parsed = JSON.parse(val);
          funnelRows.push({ day: p[1], stage: p[2], detail: p[3], currency: p[4], count: parsed.count || 0, amount_cents: parsed.amount_cents || 0 });
        } catch { /* skip */ }
      }
    }
  }

  // Pull real in-app bubble survey answers directly from existing production D1 SURVEY (ro-survey)
  if (env && env.SURVEY) {
    storageParts.push("d1:ro-survey");
    const [qRes, qtRes] = await Promise.all([
      env.SURVEY.prepare(
        `SELECT received_on AS day, question_id, COALESCE(choice_code, '__dismissed__') AS choice_code,
                dismissed, COUNT(*) AS count, COALESCE(SUM(latency_ms), 0) AS sum_latency_ms
         FROM survey_answers
         WHERE received_on >= ?1
         GROUP BY received_on, question_id, choice_code, dismissed`
      ).bind(cutoff).all(),
      env.SURVEY.prepare(
        `SELECT received_on AS day, question_id, display_mode, days_since_install, free_text AS quote
         FROM survey_answers
         WHERE received_on >= ?1 AND dismissed = 0 AND free_text IS NOT NULL AND TRIM(free_text) != ''
         ORDER BY id DESC LIMIT 30`
      ).bind(cutoff).all(),
    ]);
    surveyRows = (qRes && qRes.results) || [];
    quotes = (qtRes && qtRes.results) || [];
  }

  if (!storageParts.length) {
    return new Response(JSON.stringify({ error: "no storage bound" }), { status: 503, headers });
  }

  const summary = aggregateSummary({
    days,
    cutoff,
    storage: storageParts.join(" + "),
    metricRows,
    studyRows,
    funnelRows,
    surveyRows,
    quotes,
  });
  return new Response(JSON.stringify(summary), { status: 200, headers });
}
