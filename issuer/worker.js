// ro 코스튬 발급기 + 실시간 비즈니스 허브(Cloudflare Workers).
//   POST /polar/webhook  Polar 웹훅 → 서명 검사 → 코스튬 키 발급(KV) + 익명 결제/환불 집계(HUB_DB)
//   GET  /buy            ?plan=winter&i=<설치 토큰의 SHA-256 hex> → Polar 결제 세션 + 익명 퍼널 집계
//   POST /costumes       {"install": <설치 토큰>} → 그 Mac이 산 코스튬 세트 키 목록(없으면 404)
//   POST /survey         사용자가 "이 답만 보내기"를 누른 말풍선 질문 답 한 건 → D1 SURVEY(ro-survey)
//   POST /metrics        익명 일별 웹 방문·다운로드·훅 집계 → D1 HUB_DB(ro-hub)
//   POST /study          익명 60초 블라인드 쌍대비교 집계 → D1 HUB_DB(ro-hub)
//   GET  /hub            실시간 비즈니스 허브 대시보드 UI (noindex, 쿠키 0)
//   GET  /hub/api/summary  Bearer HUB_ADMIN_TOKEN 인증 실시간 집계 JSON(HUB_DB + SURVEY 통합)
//
// 비밀값(wrangler secret put, 저장소·로그 금지):
//   POLAR_WEBHOOK_SECRET  Polar 웹훅 비밀(whsec_…, 2026-09-08 이후 만든 Standard Webhooks 방식)
//   POLAR_ACCESS_TOKEN    Polar 조직 액세스 토큰(checkouts:write)
//   LICENSE_SEED_HEX      Ed25519 개인 시드(hex 64자)
//   HUB_ADMIN_TOKEN       실시간 허브(/hub/api/summary) 관리자 Bearer 토큰
// 일반 설정(wrangler.toml [vars]): LICENSE_KID, POLAR_API, POLAR_PRODUCT_COSTUME_WINTER(코스튬 겨울 세트, 1회 결제 $4.99),
//   SUCCESS_URL. KV 바인딩: LICENSES(필수). D1 바인딩: SURVEY(ro-survey), HUB_DB(ro-hub)
//
// 설치 토큰 원본은 /costumes 요청 본문에만 온다(URL·로그·Polar에 안 남김). KV와 Polar에는 SHA-256만 둔다.
// 로그에는 웹훅 id·이벤트 종류·결과만 남긴다. 키·토큰은 남기지 않고, 이메일 주소는 읽지도 않는다(원칙 2).

import {
  extractCommerceSignal,
  getHubSummary,
  hubCorsHeaders,
  recordFunnelEvent,
  recordMetric,
  recordStudy,
} from "./hub.js";
import { renderHubHtml } from "./hub_ui.js";

const DOMAIN = new TextEncoder().encode("ro-license-v1\n");
const TOLERANCE_SECONDS = 5 * 60;   // Standard Webhooks 권장 시각 허용 범위
const MAX_BODY = 256 * 1024;
const PKCS8_ED25519_PREFIX = "302e020100300506032b657004220420";
const HASH_RE = /^[0-9a-f]{64}$/;
const TOKEN_RE = /^[A-Za-z0-9_-]{43}$/;     // 32바이트 base64url(패딩 없음)
const MAX_EXP = 253402300799;               // 9999-12-31(ro/license.py MAX_EXP). 코스튬은 한 번 사면 끝나지 않는다
// 코스튬 세트: /buy의 plan → 키의 plan. 상품 id는 env.POLAR_PRODUCT_COSTUME_<세트 대문자>
const COSTUME_SETS = { winter: "costume-winter" };
const costumeProduct = (env, set) => env[`POLAR_PRODUCT_COSTUME_${set.toUpperCase()}`] || "";

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "OPTIONS" && (url.pathname === "/metrics" || url.pathname === "/study")) {
      return new Response(null, { status: 204, headers: hubCorsHeaders(env) });
    }
    if (request.method === "POST" && url.pathname === "/polar/webhook") return webhook(request, env);
    if (request.method === "GET" && url.pathname === "/buy") return buy(url, env);
    if (request.method === "POST" && url.pathname === "/costumes") return fetchCostumes(request, env);
    if (request.method === "POST" && url.pathname === "/survey") return survey(request, env);
    if (request.method === "POST" && url.pathname === "/metrics") return recordMetric(request, env);
    if (request.method === "POST" && url.pathname === "/study") return recordStudy(request, env);
    if (request.method === "GET" && (url.pathname === "/hub" || url.pathname === "/hub/")) {
      return new Response(renderHubHtml(), {
        status: 200,
        headers: {
          "Content-Type": "text/html; charset=utf-8",
          "Cache-Control": "no-store",
          "Referrer-Policy": "no-referrer",
          "X-Robots-Tag": "noindex, nofollow",
          "X-Content-Type-Options": "nosniff",
        },
      });
    }
    if (request.method === "GET" && url.pathname === "/hub/api/summary") return getHubSummary(request, env);
    return new Response("not found", { status: 404 });
  },
};

async function webhook(request, env) {
    const body = await request.text();
    if (body.length > MAX_BODY) return new Response("too large", { status: 413 });
    const hookId = request.headers.get("webhook-id") || "";
    if (!(await verifyWebhook(request.headers, body, env.POLAR_WEBHOOK_SECRET))) {
      log(hookId, "-", "bad signature");
      return new Response("bad signature", { status: 401 });
    }
    let event;
    try { event = JSON.parse(body); } catch { return new Response("bad json", { status: 400 }); }
    const commerce = extractCommerceSignal(event, env, COSTUME_SETS);
    if (commerce && commerce.stage !== "order_paid") {
      try { await recordFunnelEvent(env, commerce); } catch { /* analytics must never block webhooks */ }
    }
    const grant = extractGrant(event, env);
    if (!grant.ok) {
      // 다시 보내도 결과가 같으므로 2xx로 받는다(Polar는 실패 10번 연속이면 엔드포인트를 끈다).
      log(hookId, event && event.type, grant.reason);
      return new Response(null, { status: 202 });
    }
    // 코스튬은 결제 세션에 붙인 Mac에만 준다. /buy가 막으므로 정상 경로에선 Mac이 늘 있다. 로그를 보고 환불하거나 수동 처리한다
    if (!grant.install) { log(hookId, event.type, "PAID WITHOUT MAC"); return new Response(null, { status: 202 }); }
    await keepCostume(env, grant, await issueKey(grant, grant.install, env));   // 실패하면 예외 → 500 → Polar가 다시 보낸다(같은 주문이면 같은 키)
    if (commerce && commerce.stage === "order_paid") {
      try { await recordFunnelEvent(env, commerce); } catch { /* analytics must never block costume issuance */ }
    }
    log(hookId, event.type, "costume issued");
    return new Response(null, { status: 202 });
}

async function sha256Hex(text) {
  const d = new Uint8Array(await crypto.subtle.digest("SHA-256", enc(text)));
  return [...d].map((b) => b.toString(16).padStart(2, "0")).join("");
}

/** 코스튬 키를 그 Mac 몫으로 영구 보관한다. 주문 id로 묶어 같은 주문을 다시 받아도 한 번만 남는다. */
async function keepCostume(env, grant, key) {
  if (!env.LICENSES) throw new Error("issuer is not configured");
  const k = `cos:${grant.install}`;
  const kept = JSON.parse((await env.LICENSES.get(k)) || "{}");
  kept[grant.id] = key;
  await env.LICENSES.put(k, JSON.stringify(kept));
}

/** 앱이 이 Mac이 산 코스튬 세트 키를 받아 간다. 토큰 원본은 본문으로만 받고 해시로 찾는다. */
export async function fetchCostumes(request, env) {
  const headers = { "Content-Type": "application/json", "Cache-Control": "no-store" };
  const raw = await request.text();
  if (raw.length > 1024) return new Response("{}", { status: 413, headers });
  let install;
  try { install = JSON.parse(raw).install; } catch { return new Response("{}", { status: 400, headers }); }
  if (typeof install !== "string" || !TOKEN_RE.test(install)) return new Response("{}", { status: 400, headers });
  if (!env.LICENSES) return new Response("{}", { status: 404, headers });
  const kept = await env.LICENSES.get(`cos:${await sha256Hex(install)}`);
  if (!kept) return new Response("{}", { status: 404, headers });
  try { await recordFunnelEvent(env, { stage: "costume_fetch", detail: "active" }); } catch { /* non-blocking */ }
  return new Response(JSON.stringify({ keys: Object.values(JSON.parse(kept)) }), { status: 200, headers });
}

/** 앱(또는 사이트 버튼)에서 온 구매 시작: 설치 토큰 해시를 붙인 Polar 결제 세션을 만들어 그리로 보낸다. */
export async function buy(url, env) {
  const plan = url.searchParams.get("plan");
  const product = Object.hasOwn(COSTUME_SETS, plan || "") ? costumeProduct(env, plan) : "";
  if (!product) return new Response("unknown plan", { status: 400 });
  const install = url.searchParams.get("i");
  if (install === null || !HASH_RE.test(install)) return new Response("bad install", { status: 400 });
  if (!env.POLAR_ACCESS_TOKEN || !env.POLAR_API || !env.SUCCESS_URL) return new Response("not configured", { status: 503 });
  const body = { products: [product], success_url: env.SUCCESS_URL, allow_discount_codes: true, metadata: { ro_install: install } };
  const res = await fetch(`${env.POLAR_API.replace(/\/$/, "")}/v1/checkouts/`, {
    method: "POST",
    headers: { Authorization: `Bearer ${env.POLAR_ACCESS_TOKEN}`, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) { log("-", "buy", `polar ${res.status}`); return new Response("checkout unavailable", { status: 502 }); }
  const checkout = await res.json();
  if (typeof checkout.url !== "string" || !checkout.url.startsWith("https://")) return new Response("checkout unavailable", { status: 502 });
  try { await recordFunnelEvent(env, { stage: "buy_click", detail: plan }); } catch { /* non-blocking */ }
  return new Response(null, { status: 302, headers: { Location: checkout.url, "Cache-Control": "no-store" } });
}

function log(hookId, type, result) {
  console.log(JSON.stringify({ webhook: String(hookId).slice(0, 64), type: String(type).slice(0, 40), result }));
}

const enc = (s) => new TextEncoder().encode(s);

function b64decode(s) {
  return Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
}

function b64url(bytes) {
  let s = "";
  for (const b of bytes) s += String.fromCharCode(b);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function hexToBytes(hex) {
  if (typeof hex !== "string" || !/^[0-9a-fA-F]*$/.test(hex) || hex.length % 2) throw new Error("bad hex");
  return Uint8Array.from(hex.match(/../g) || [], (h) => parseInt(h, 16));
}

/** Standard Webhooks: HMAC-SHA256(base64(secret 뒷부분), "id.timestamp.body"), 헤더 "v1,<base64>"(공백으로 여러 개) */
export async function verifyWebhook(headers, body, secret, now = Date.now() / 1000) {
  const id = headers.get("webhook-id"), ts = headers.get("webhook-timestamp"), sigs = headers.get("webhook-signature");
  if (!id || !ts || !sigs || typeof secret !== "string" || !secret) return false;
  if (!/^\d{1,12}$/.test(ts) || Math.abs(now - Number(ts)) > TOLERANCE_SECONDS) return false;
  let keyBytes;
  try { keyBytes = b64decode(secret.startsWith("whsec_") ? secret.slice(6) : secret); } catch { return false; }
  if (!keyBytes.length) return false;
  const key = await crypto.subtle.importKey("raw", keyBytes, { name: "HMAC", hash: "SHA-256" }, false, ["verify"]);
  const data = enc(`${id}.${ts}.${body}`);
  for (const part of sigs.split(" ")) {
    const comma = part.indexOf(",");
    if (comma < 0 || part.slice(0, comma) !== "v1") continue;
    let sig;
    try { sig = b64decode(part.slice(comma + 1)); } catch { continue; }
    if (await crypto.subtle.verify("HMAC", key, sig, data)) return true;   // 비교는 WebCrypto가 상수 시간으로
  }
  return false;
}

const toSeconds = (iso) => {
  const ms = Date.parse(iso);
  return Number.isFinite(ms) ? Math.floor(ms / 1000) : null;
};

/** order.paid 웹훅에서 발급에 필요한 값만 뽑는다. 코스튬 세트: 1회 결제, 만료 없음. 그 밖의 상품은 무시한다. */
export function extractGrant(event, env = {}) {
  if (!event || event.type !== "order.paid" || !event.data || typeof event.data !== "object") {
    return { ok: false, reason: "ignored event" };
  }
  const o = event.data;
  const productId = o.product_id ?? (o.product && o.product.id);
  const set = Object.keys(COSTUME_SETS).find((x) => costumeProduct(env, x) && productId === costumeProduct(env, x));
  if (!set) return { ok: false, reason: "other product" };
  if (!o.id) return { ok: false, reason: "no order id" };
  const tag = o.metadata && o.metadata.ro_install;
  const iat = toSeconds(o.created_at) ?? toSeconds(event.timestamp) ?? Math.floor(Date.now() / 1000);
  // iat·exp가 주문에서 정해지므로 같은 주문을 다시 받아도 같은 키가 나온다(Ed25519는 결정적 서명)
  return { ok: true, plan: COSTUME_SETS[set], id: String(o.id).slice(0, 128),
    install: typeof tag === "string" && HASH_RE.test(tag) ? tag : null, iat, exp: MAX_EXP };
}

/** ro/license.py encode와 같은 바이트: 키 정렬·공백 없는 JSON, 서명 = Ed25519(DOMAIN + payload) */
export async function issueKey({ id, iat, exp, plan }, i, env) {
  const kid = env.LICENSE_KID;
  const seed = hexToBytes(env.LICENSE_SEED_HEX || "");
  if (!kid || seed.length !== 32) throw new Error("issuer is not configured");
  const payload = { exp, i, iat, id, kid, plan, v: 1 };   // 알파벳 순서(Python sort_keys와 같게)
  const body = enc(JSON.stringify(payload));
  const msg = new Uint8Array(DOMAIN.length + body.length);
  msg.set(DOMAIN);
  msg.set(body, DOMAIN.length);
  const pkcs8 = new Uint8Array([...hexToBytes(PKCS8_ED25519_PREFIX), ...seed]);
  const priv = await crypto.subtle.importKey("pkcs8", pkcs8, { name: "Ed25519" }, true, ["sign"]);
  const sig = new Uint8Array(await crypto.subtle.sign("Ed25519", priv, msg));
  // 자기 검사: 개인 키에서 공개 키를 꺼내 방금 서명을 확인한다(시드 형식 실수로 틀린 키를 내주지 않게)
  const { x } = await crypto.subtle.exportKey("jwk", priv);
  const pub = await crypto.subtle.importKey("jwk", { kty: "OKP", crv: "Ed25519", x }, { name: "Ed25519" }, false, ["verify"]);
  if (!(await crypto.subtle.verify("Ed25519", pub, sig, msg))) throw new Error("self-check failed");
  return `RO1.${b64url(body)}.${b64url(sig)}`;
}

// ---- 말풍선 질문 답(익명) ----
// 앱(ro/bubbleq.py validate_record)과 같은 모양만 받는다. 모르는 키·값이 하나라도 있으면 400으로 버린다.
// 저장: 받은 날(UTC 날짜)과 답뿐이다. 요청 헤더(IP 등)는 읽지 않고 로그에는 결과 코드만 남긴다.
const SURVEY_MAX_BODY = 4096;
const CODE_RE = /^[a-z0-9_]{1,24}$/;
const RECORD_KEYS = ["schema_version", "question_id", "choice_code", "choice_order", "latency_ms", "dismissed", "free_text", "context"];
const CONTEXT_KEYS = ["edition", "days_since_install", "display_mode", "wander_enabled", "customized_ever", "time_bucket"];
const sameKeys = (o, keys) => o && typeof o === "object" && !Array.isArray(o) && Object.keys(o).length === keys.length && keys.every((k) => k in o);

export function checkSurveyRecord(r) {
  if (!sameKeys(r, RECORD_KEYS)) return null;
  const c = r.context;
  if (r.schema_version !== 1 || typeof r.question_id !== "string" || !/^Q\d{2}$/.test(r.question_id)) return null;
  if (typeof r.dismissed !== "boolean") return null;
  if (!Number.isInteger(r.latency_ms) || r.latency_ms < 50 || r.latency_ms > 60000) return null;
  if (!Array.isArray(r.choice_order) || r.choice_order.length > 12 || !r.choice_order.every((x) => typeof x === "string" && CODE_RE.test(x))) return null;
  if (r.dismissed) {
    if (r.choice_code !== null || r.free_text !== null) return null;
  } else {
    if (typeof r.choice_code !== "string" || !CODE_RE.test(r.choice_code)) return null;
    if (r.free_text !== null && (typeof r.free_text !== "string" || r.free_text.length > 80 || /[\x00-\x1f\x7f]/.test(r.free_text))) return null;
  }
  if (!sameKeys(c, CONTEXT_KEYS)) return null;
  if (c.edition !== "mini" || !Number.isInteger(c.days_since_install) || c.days_since_install < 0 || c.days_since_install > 3650) return null;
  if (!["desktop", "menubar"].includes(c.display_mode) || typeof c.wander_enabled !== "boolean" || typeof c.customized_ever !== "boolean") return null;
  if (!["night", "morning", "afternoon", "evening"].includes(c.time_bucket)) return null;
  return r;
}

export async function survey(request, env) {
  const headers = { "Content-Type": "application/json", "Cache-Control": "no-store" };
  const raw = await request.text();
  if (raw.length > SURVEY_MAX_BODY) return new Response("{}", { status: 413, headers });
  let r;
  try { r = checkSurveyRecord(JSON.parse(raw)); } catch { r = null; }
  if (!r) return new Response("{}", { status: 400, headers });
  if (!env.SURVEY) return new Response("{}", { status: 404, headers });
  const c = r.context;
  await env.SURVEY.prepare(
    "INSERT INTO survey_answers (received_on, question_id, choice_code, choice_order, latency_ms, dismissed, free_text, display_mode, days_since_install, wander_enabled, customized_ever, time_bucket) VALUES (?1,?2,?3,?4,?5,?6,?7,?8,?9,?10,?11,?12)",
  ).bind(new Date().toISOString().slice(0, 10), r.question_id, r.choice_code, r.choice_order.join(","), r.latency_ms, r.dismissed ? 1 : 0,
    r.free_text, c.display_mode, c.days_since_install, c.wander_enabled ? 1 : 0, c.customized_ever ? 1 : 0, c.time_bucket).run();
  return new Response('{"ok":true}', { status: 200, headers });
}
