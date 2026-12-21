"""실시간 비즈니스 허브(issuer/hub.js, issuer/hub_ui.js, issuer/worker.js, site-config, ro-funnel, scripts/hub_report.py) 테스트."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKER = ROOT / "issuer" / "worker.js"
REPORT_SCRIPT = ROOT / "scripts" / "hub_report.py"

SECRET = "whsec_" + "c2VjcmV0LWtleS1mb3ItdGVzdHMtb25seS0xMjM0NTY="
SEED_HEX = bytes(range(32)).hex()
ADMIN_TOKEN = "hub_test_token_32bytes_minimum_value_01"
MAC = "ab" * 32

HARNESS = r"""
import { createHmac } from "node:crypto";
const worker = await import(process.argv[2]);
const SECRET = process.argv[3];
const SEED_HEX = process.argv[4];
const ADMIN_TOKEN = process.argv[5];
const MAC = process.argv[6];

function makeMockHubDB() {
  const daily_metrics = new Map();
  const daily_study = new Map();
  const daily_funnel = new Map();
  return {
    prepare(sql) {
      let args = [];
      const stmt = {
        bind(...v) { args = v; return stmt; },
        async run() {
          if (sql.includes("INSERT INTO daily_metrics")) {
            const [day, hook, event] = args;
            const k = `${day}|${hook}|${event}`;
            const cur = daily_metrics.get(k) || { day, hook, event, count: 0 };
            cur.count += 1;
            daily_metrics.set(k, cur);
          } else if (sql.includes("INSERT INTO daily_study")) {
            const [day, pair_id, side, is_mac, ms] = args;
            const k = `${day}|${pair_id}|${side}|${is_mac}`;
            const cur = daily_study.get(k) || { day, pair_id, side, is_mac, count: 0, sum_ms: 0 };
            cur.count += 1;
            cur.sum_ms += ms;
            daily_study.set(k, cur);
          } else if (sql.includes("INSERT INTO daily_funnel")) {
            const [day, stage, detail, amount_cents, currency] = args;
            const k = `${day}|${stage}|${detail}|${currency}`;
            const cur = daily_funnel.get(k) || { day, stage, detail, count: 0, amount_cents: 0, currency };
            cur.count += 1;
            cur.amount_cents += amount_cents;
            daily_funnel.set(k, cur);
          }
          return { success: true };
        },
        async all() {
          const cutoff = args[0] || "1970-01-01";
          if (sql.includes("FROM daily_metrics")) return { results: [...daily_metrics.values()].filter((r) => r.day >= cutoff) };
          if (sql.includes("FROM daily_study")) return { results: [...daily_study.values()].filter((r) => r.day >= cutoff) };
          if (sql.includes("FROM daily_funnel")) return { results: [...daily_funnel.values()].filter((r) => r.day >= cutoff) };
          return { results: [] };
        },
      };
      return stmt;
    },
  };
}

function makeMockSurveyDB() {
  const rows = [];
  let seq = 0;
  return {
    prepare(sql) {
      let args = [];
      const stmt = {
        bind(...v) { args = v; return stmt; },
        async run() {
          if (sql.includes("INSERT INTO survey_answers")) {
            const [received_on, question_id, choice_code, choice_order, latency_ms, dismissed, free_text, display_mode, days_since_install] = args;
            rows.push({
              id: ++seq, received_on, question_id, choice_code, choice_order,
              latency_ms, dismissed, free_text, display_mode, days_since_install,
            });
          }
          return { success: true };
        },
        async all() {
          const cutoff = args[0] || "1970-01-01";
          const filtered = rows.filter((r) => r.received_on >= cutoff);
          if (sql.includes("GROUP BY")) {
            const grp = new Map();
            for (const r of filtered) {
              const cc = r.choice_code ?? "__dismissed__";
              const k = `${r.received_on}|${r.question_id}|${cc}|${r.dismissed}`;
              const cur = grp.get(k) || { day: r.received_on, question_id: r.question_id, choice_code: cc, dismissed: r.dismissed, count: 0, sum_latency_ms: 0 };
              cur.count += 1;
              cur.sum_latency_ms += r.latency_ms;
              grp.set(k, cur);
            }
            return { results: [...grp.values()] };
          }
          if (sql.includes("free_text IS NOT NULL")) {
            return {
              results: filtered
                .filter((r) => !r.dismissed && r.free_text && r.free_text.trim())
                .sort((a, b) => b.id - a.id)
                .map((r) => ({ day: r.received_on, question_id: r.question_id, display_mode: r.display_mode, days_since_install: r.days_since_install, quote: r.free_text })),
            };
          }
          return { results: [] };
        },
      };
      return stmt;
    },
  };
}

const licensesMap = new Map();
const env = {
  POLAR_WEBHOOK_SECRET: SECRET,
  POLAR_ACCESS_TOKEN: "test-tok",
  POLAR_API: "https://sandbox-api.polar.sh",
  POLAR_PRODUCT_COSTUME_WINTER: "prod_winter",
  SUCCESS_URL: "https://getropet.com/thanks/",
  LICENSE_SEED_HEX: SEED_HEX,
  LICENSE_KID: "t1",
  HUB_ADMIN_TOKEN: ADMIN_TOKEN,
  LICENSES: {
    async get(k) { return licensesMap.has(k) ? licensesMap.get(k) : null; },
    async put(k, v) { licensesMap.set(k, v); },
  },
  HUB_DB: makeMockHubDB(),
  SURVEY: makeMockSurveyDB(),
};

globalThis.fetch = async (url) => {
  if (String(url).includes("/v1/checkouts/")) {
    return new Response(JSON.stringify({ url: "https://sandbox.polar.sh/c/1" }), { status: 201 });
  }
  return new Response("{}", { status: 200 });
};
console.log = () => {};

async function postJson(path, body) {
  return worker.default.fetch(new Request("https://license.getropet.com" + path, {
    method: "POST",
    body: JSON.stringify(body),
    headers: { "Content-Type": "application/json" },
  }), env);
}

async function sendWebhook(event) {
  const body = JSON.stringify(event);
  const ts = String(Math.floor(Date.now() / 1000));
  const sig = createHmac("sha256", Buffer.from(SECRET.slice(6), "base64")).update(`w1.${ts}.${body}`).digest("base64");
  return worker.default.fetch(new Request("https://license.getropet.com/polar/webhook", {
    method: "POST",
    body,
    headers: { "webhook-id": "w1", "webhook-timestamp": ts, "webhook-signature": `v1,${sig}` },
  }), env);
}

// 1. Web metrics & study
await postJson("/metrics", { hook: "tact", event: "landing_view:en" });
await postJson("/metrics", { hook: "tact", event: "landing_view:ko" });
await postJson("/metrics", { hook: "tact", event: "dmg_click:ko" });
await postJson("/metrics", { hook: "form", event: "landing_view:en" });
await postJson("/study", { pair_id: "P3_tact_ablation", chosen_side: "A", reaction_ms: 1400, is_mac: true });

// 2. Costume buy click + Polar order.paid + order.refunded
await worker.default.fetch(new Request(`https://license.getropet.com/buy?plan=winter&i=${MAC}`), env);
await sendWebhook({
  type: "order.paid",
  timestamp: "2027-01-15T00:00:01Z",
  data: {
    id: "ord_1", product_id: "prod_winter", net_amount: 499, currency: "usd",
    created_at: "2027-01-15T00:00:00Z",
    customer: { email: "secret-buyer@example.com" },
    metadata: { ro_install: MAC },
  },
});
await sendWebhook({
  type: "order.refunded",
  timestamp: "2027-01-16T00:00:01Z",
  data: { id: "ord_1", product_id: "prod_winter", net_amount: 100, currency: "usd", customer: { email: "secret-buyer@example.com" } },
});

// 3. Real production POST /survey schema (ro/bubbleq.py -> SURVEY D1)
const s1 = await postJson("/survey", {
  schema_version: 1, question_id: "Q01", choice_code: "keep_tact",
  choice_order: ["keep_form", "keep_tact"], latency_ms: 1900, dismissed: false, free_text: null,
  context: { edition: "mini", days_since_install: 3, display_mode: "desktop", wander_enabled: true, customized_ever: false, time_bucket: "afternoon" },
});
const s2 = await postJson("/survey", {
  schema_version: 1, question_id: "Q06", choice_code: "free_text",
  choice_order: ["none"], latency_ms: 3200, dismissed: false,
  free_text: "비밀번호 눈감기 test@evil.com /Users/kim/a.txt",
  context: { edition: "mini", days_since_install: 6, display_mode: "menubar", wander_enabled: false, customized_ever: true, time_bucket: "evening" },
});

// 4. Auth checks on /hub/api/summary
const unauth = await worker.default.fetch(new Request("https://license.getropet.com/hub/api/summary"), env);
const wrong = await worker.default.fetch(new Request("https://license.getropet.com/hub/api/summary", {
  headers: { Authorization: "Bearer wrong-token" },
}), env);
const failClosed = await worker.default.fetch(new Request("https://license.getropet.com/hub/api/summary", {
  headers: { Authorization: "Bearer " + ADMIN_TOKEN },
}), { ...env, HUB_ADMIN_TOKEN: "" });
const okRes = await worker.default.fetch(new Request("https://license.getropet.com/hub/api/summary?days=14", {
  headers: { Authorization: "Bearer " + ADMIN_TOKEN },
}), env);
const hubPage = await worker.default.fetch(new Request("https://license.getropet.com/hub"), env);

process.stdout.write(JSON.stringify({
  surveyStatuses: [s1.status, s2.status],
  authStatuses: [unauth.status, wrong.status, failClosed.status, okRes.status],
  hubPage: {
    status: hubPage.status,
    robots: hubPage.headers.get("X-Robots-Tag"),
    cache: hubPage.headers.get("Cache-Control"),
    htmlLen: (await hubPage.text()).length,
  },
  licensesKeys: [...licensesMap.keys()],
  summary: await okRes.json(),
}));
"""


@unittest.skipUnless(shutil.which("node"), "node 필요")
class HubIntegrationTest(unittest.TestCase):
    def test_hub_combines_ro_hub_and_ro_survey_end_to_end(self):
        with tempfile.TemporaryDirectory() as d:
            h = Path(d) / "hub_harness.mjs"
            h.write_text(HARNESS, encoding="utf-8")
            r = subprocess.run(
                ["node", str(h), WORKER.as_uri(), SECRET, SEED_HEX, ADMIN_TOKEN, MAC],
                capture_output=True, text=True, timeout=30,
            )
        self.assertEqual(r.returncode, 0, r.stderr)
        res = json.loads(r.stdout)

        self.assertEqual(res["surveyStatuses"], [200, 200])
        self.assertEqual(res["authStatuses"], [401, 401, 503, 200])
        self.assertEqual(res["hubPage"]["status"], 200)
        self.assertEqual(res["hubPage"]["robots"], "noindex, nofollow")
        self.assertEqual(res["hubPage"]["cache"], "no-store")
        self.assertGreater(res["hubPage"]["htmlLen"], 5000)
        self.assertEqual(res["licensesKeys"], [f"cos:{MAC}"])

        s = res["summary"]
        self.assertEqual(s["storage"], "d1:ro-hub + d1:ro-survey")
        self.assertEqual(s["kpis"]["landing_view"], 3)
        self.assertEqual(s["kpis"]["dmg_click"], 1)
        self.assertEqual(s["lang"]["en"]["landing_view"], 2)
        self.assertEqual(s["lang"]["ko"]["landing_view"], 1)
        self.assertEqual(s["lang"]["ko"]["dmg_click"], 1)
        self.assertEqual(s["top_hook"]["hook"], "tact")
        self.assertEqual(s["commerce"]["buy_clicks"], 1)
        self.assertEqual(s["commerce"]["orders_paid"], 1)
        self.assertEqual(s["commerce"]["gross_cents"], 499)
        self.assertEqual(s["commerce"]["refunds"], 1)
        self.assertEqual(s["commerce"]["net_cents"], 399)
        self.assertEqual(s["survey"]["answered"], 2)

        serialized = json.dumps(s, ensure_ascii=False)
        for forbidden in ("secret-buyer@example.com", "test@evil.com", "/Users/kim", MAC):
            self.assertNotIn(forbidden, serialized)
        self.assertEqual(len(s["survey"]["quotes"]), 1)
        self.assertIn("[redacted]", s["survey"]["quotes"][0]["quote"])

    def test_site_config_enables_metrics_only_on_prod_and_privacy_matches(self):
        cfg_js = (ROOT / "site" / "site-config.js").read_text(encoding="utf-8")
        script = r"""
const vm = require('node:vm');
const src = process.argv[1];
function evalAt(protocol, hostname) {
  const ctx = {
    location: { protocol, hostname },
    window: {},
    document: { readyState: 'complete', querySelectorAll: () => [], addEventListener() {} },
  };
  ctx.window.location = ctx.location;
  vm.runInNewContext(src, ctx);
  return ctx.window.RO_SITE.metricsEndpoint;
}
console.log(JSON.stringify({
  prod: evalAt('https:', 'getropet.com'),
  www: evalAt('https:', 'www.getropet.com'),
  localHttp: evalAt('http:', '127.0.0.1'),
  localhost: evalAt('https:', 'localhost'),
  file: evalAt('file:', ''),
}));
"""
        r = subprocess.run(["node", "-e", script, cfg_js], capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 0, r.stderr)
        res = json.loads(r.stdout.strip())
        self.assertEqual(res["prod"], "https://license.getropet.com")
        self.assertEqual(res["www"], "https://license.getropet.com")
        self.assertEqual(res["localHttp"], "")
        self.assertEqual(res["localhost"], "")
        self.assertEqual(res["file"], "")

        privacy = (ROOT / "site" / "privacy" / "index.html").read_text(encoding="utf-8")
        self.assertIn("Anonymous daily counts", privacy)
        self.assertIn("license.getropet.com", privacy)
        self.assertIn("anonymous daily totals", privacy)
        self.assertNotIn("no analytics, and no requests to other sites", privacy)

    def test_funnel_script_stays_silent_locally_and_tracks_data_dl(self):
        funnel_js = (ROOT / "site" / "assets" / "ro-funnel.js").read_text(encoding="utf-8")
        script = r"""
const assert = require('node:assert/strict');
let fetched = 0;
global.fetch = () => { fetched++; return Promise.resolve({}); };
global.window = { location: { search: '?h=tact' }, RO_SITE: { metricsEndpoint: '' } };
global.document = {
  readyState: 'complete',
  documentElement: { lang: 'ko' },
  scripts: [],
  currentScript: { dataset: { page: 'home', lang: 'ko' } },
  addEventListener() {},
};
""" + funnel_js + r"""
assert.equal(window.RO_FUNNEL.hook(), 'tact');
assert.equal(window.RO_FUNNEL.lang(), 'ko');
assert.equal(window.RO_FUNNEL.track('dmg_click:ko'), true);
assert.equal(window.RO_FUNNEL.track('dmg_click:ko'), false);
assert.equal(fetched, 0);
console.log(JSON.stringify(window.RO_FUNNEL.events()));
"""
        r = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout.strip()), [
            {"hook": "tact", "event": "landing_view:ko"},
            {"hook": "tact", "event": "dmg_click:ko"},
        ])

    def test_cli_demo_report_and_html_preview(self):
        r_md = subprocess.run(
            [sys.executable, str(REPORT_SCRIPT), "--demo", "--format", "md"],
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(r_md.returncode, 0, r_md.stderr)
        self.assertIn("# ro.bot 비즈니스 허브 요약", r_md.stdout)

        with tempfile.TemporaryDirectory() as d:
            out_html = Path(d) / "preview.html"
            r_html = subprocess.run(
                [sys.executable, str(REPORT_SCRIPT), "--demo", "--render-html", str(out_html)],
                capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(r_html.returncode, 0, r_html.stderr)
            self.assertIn("ro.bot 실시간 비즈니스 허브", out_html.read_text(encoding="utf-8"))

    def test_no_secrets_and_no_cookies(self):
        toml = (ROOT / "issuer" / "wrangler.toml").read_text(encoding="utf-8")
        ui = (ROOT / "issuer" / "hub_ui.js").read_text(encoding="utf-8")
        self.assertNotIn("HUB_ADMIN_TOKEN =", toml)
        self.assertNotIn("document.cookie", ui)
        self.assertNotIn("https://cdn", ui)


if __name__ == "__main__":
    unittest.main()
