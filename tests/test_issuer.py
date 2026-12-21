"""P3 발급기(issuer/worker.js)를 node에서 돌려, 웹훅 서명 검사와 'JS가 만든 키를 앱(Python)이 받아들이는지'를 본다."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from ro import _ed25519, license

ROOT = Path(__file__).resolve().parent.parent
WORKER = ROOT / "issuer" / "worker.js"
SEED = bytes(range(32))
PUB = _ed25519.public_key(SEED).hex()
NOW = 1_800_000_000

HARNESS = r"""
import { createHmac } from "node:crypto";
const worker = await import(process.argv[2]);
const cases = JSON.parse(process.argv[3]);
const out = [];
for (const c of cases) {
  const mails = [], store = {};
  globalThis.fetch = async (url) => { mails.push(String(url)); return new Response("{}", { status: 200 }); };   // 웹훅은 어디로도 보내지 않아야 한다
  if (!c.noKv) c.env.LICENSES = {
    async get(k) { return store[k] ?? null; },
    async put(k, v) { if (c.kvFails) throw new Error("kv down"); store[k] = v; },
  };
  const logs = [];
  console.log = (s) => logs.push(s);
  const body = JSON.stringify(c.event);
  const secretKey = Buffer.from(c.secret.slice(6), "base64");
  const ts = String(c.ts);
  const sig = createHmac("sha256", c.signWith ? Buffer.from(c.signWith.slice(6), "base64") : secretKey)
    .update(`msg_1.${ts}.${c.tamper ? body + " " : body}`).digest("base64");
  const req = new Request("https://issuer.example/" + (c.path || "polar/webhook"), {
    method: c.method || "POST", body: c.method === "GET" ? undefined : body,
    headers: { "webhook-id": "msg_1", "webhook-timestamp": ts, "webhook-signature": `v1a,xx v1,${sig}` },
  });
  let status;
  try { status = (await worker.default.fetch(req, c.env)).status; } catch (e) { status = "throw:" + e.message; }
  out.push({ status, mails, logs, store });
}
process.stdout.write(JSON.stringify(out));
"""

SECRET = "whsec_" + "c2VjcmV0LWtleS1mb3ItdGVzdHMtb25seS0xMjM0NTY="
OTHER_SECRET = "whsec_" + "b3RoZXItc2VjcmV0LWtleS1mb3ItdGVzdHMtMTIzNDU="
ENV = {"POLAR_WEBHOOK_SECRET": SECRET, "LICENSE_SEED_HEX": SEED.hex(), "LICENSE_KID": "t1",
       "POLAR_PRODUCT_COSTUME_WINTER": "prod_cos"}
MAC = "ab" * 32   # 산 Mac의 설치 토큰 해시(시험용)


def order(**over):
    data = {"id": "ord_1", "status": "paid", "billing_reason": "purchase", "product_id": "prod_cos",
            "subscription_id": None, "created_at": "2027-01-15T00:00:00Z",
            "customer": {"email": "buyer@example.test"}, "metadata": {"ro_install": MAC}}
    data.update(over)
    return {"type": "order.paid", "timestamp": "2027-01-15T00:00:01Z", "data": data}


@unittest.skipUnless(shutil.which("node"), "node 필요")
class IssuerTest(unittest.TestCase):
    def run_cases(self, cases):
        import time
        for c in cases:
            c.setdefault("secret", SECRET)
            c.setdefault("ts", int(time.time()))
            c.setdefault("env", ENV)
        with tempfile.TemporaryDirectory() as d:
            h = Path(d) / "harness.mjs"
            h.write_text(HARNESS)
            r = subprocess.run(["node", str(h), WORKER.as_uri(), json.dumps(cases)],
                               capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_paid_order_makes_a_key_only_that_mac_accepts_and_mails_nothing(self):
        (res,) = self.run_cases([{"event": order()}])
        self.assertEqual((res["status"], res["mails"]), (202, []))
        self.assertEqual(sorted(res["store"]), [f"cos:{MAC}"])
        key = json.loads(res["store"][f"cos:{MAC}"])["ord_1"]
        want = {"v": 1, "kid": "t1", "id": "ord_1", "plan": "costume-winter", "iat": 1799971200, "exp": license.MAX_EXP, "i": MAC}
        self.assertEqual(license.parse(key, now=NOW, keys={"t1": PUB}), want)
        # 같은 payload면 Python 발급 도구와 바이트까지 같은 키(재전송해도 같은 키)
        self.assertEqual(key, license.encode(want, SEED))
        for secret in ("buyer@example.test", key.split(".")[2], MAC):
            self.assertNotIn(secret, json.dumps(res["logs"]))          # 로그에 이메일·키·Mac 없음
        self.assertNotIn("buyer@example.test", json.dumps(res["store"]))

    def test_paid_without_mac_gives_no_key_and_says_so(self):
        for meta in ({}, None, {"ro_install": "nope"}, {"ro_install": 5}):
            (res,) = self.run_cases([{"event": order(metadata=meta)}])
            self.assertEqual((res["status"], res["store"], res["mails"]), (202, {}, []), meta)
            self.assertIn("PAID WITHOUT MAC", res["logs"][0])

    def test_rejects_bad_signatures(self):
        import time
        old = int(time.time()) - 3600
        res = self.run_cases([{"event": order(), "tamper": True}, {"event": order(), "signWith": OTHER_SECRET},
                              {"event": order(), "ts": old}, {"event": order(), "env": {**ENV, "POLAR_WEBHOOK_SECRET": ""}}])
        self.assertEqual([r["status"] for r in res], [401, 401, 401, 401])
        self.assertFalse(any(r["store"] for r in res))

    def test_skips_without_a_key_but_acknowledges(self):
        sub = order(product_id="prod_pro", subscription_id="sub_1",
                    subscription={"id": "sub_1", "current_period_end": "2028-01-15T00:00:00Z"})
        res = self.run_cases([
            {"event": {**order(), "type": "order.refunded"}},
            {"event": sub},            # 없앤 pro 구독 주문은 받아도 아무것도 켜지 않는다
            {"event": order(id=None)},
        ])
        self.assertEqual([r["status"] for r in res], [202] * 3)
        self.assertFalse(any(r["store"] for r in res))
        self.assertIn("other product", res[1]["logs"][0])

    def test_routing_and_failures_surface_for_retry(self):
        res = self.run_cases([
            {"event": order(), "path": "other"},
            {"event": order(), "method": "GET"},
            {"event": order(), "kvFails": True},
            {"event": order(), "env": {**ENV, "LICENSE_SEED_HEX": "abcd"}},
            {"event": order(), "noKv": True, "env": {**ENV}},
        ])
        self.assertEqual(res[0]["status"], 404)
        self.assertEqual(res[1]["status"], 404)
        self.assertEqual(res[2]["status"], "throw:kv down")      # Workers에서는 500 → Polar 재전송
        self.assertTrue(str(res[3]["status"]).startswith("throw:issuer is not configured"))
        self.assertTrue(str(res[4]["status"]).startswith("throw:issuer is not configured"))   # 저장할 곳이 없으면 조용히 넘기지 않는다
        self.assertFalse(res[3]["store"])

    def test_no_secrets_in_repo_config(self):
        toml = (ROOT / "issuer" / "wrangler.toml").read_text()
        for name in ("POLAR_WEBHOOK_SECRET", "LICENSE_SEED_HEX", "RESEND", "MAIL_FROM"):
            self.assertNotIn(name, toml)


FLOW = r"""
import { createHmac, createHash } from "node:crypto";
const worker = await import(process.argv[2]);
const { env, steps } = JSON.parse(process.argv[3]);
const store = new Map();
env.LICENSES = {
  async get(k) { return store.has(k) ? store.get(k).v : null; },
  async put(k, v, o) { store.set(k, { v, exp: o && o.expiration }); },
};
const polar = [], mails = [];
globalThis.fetch = async (url, init) => {
  if (String(url).includes("/v1/checkouts/")) {
    polar.push({ url, auth: init.headers.Authorization, body: JSON.parse(init.body) });
    return new Response(JSON.stringify({ url: "https://sandbox.polar.sh/checkout/abc" }), { status: 201 });
  }
  mails.push(JSON.parse(init.body));
  return new Response("{}", { status: 200 });
};
console.log = () => {};
const out = [];
for (const s of steps) {
  let req;
  if (s.webhook) {
    const body = JSON.stringify(s.webhook), ts = String(Math.floor(Date.now() / 1000));
    const sig = createHmac("sha256", Buffer.from(env.POLAR_WEBHOOK_SECRET.slice(6), "base64")).update(`m.${ts}.${body}`).digest("base64");
    req = new Request("https://issuer.example/polar/webhook", { method: "POST", body,
      headers: { "webhook-id": "m", "webhook-timestamp": ts, "webhook-signature": `v1,${sig}` } });
  } else {
    req = new Request("https://issuer.example" + s.path, { method: s.method || "GET", body: s.body });
  }
  const res = await worker.default.fetch(req, env);
  out.push({ status: res.status, location: res.headers.get("Location"), body: await res.text() });
}
const hash = (t) => createHash("sha256").update(t).digest("hex");
process.stdout.write(JSON.stringify({ out, polar, mails: mails.length, keys: [...store.keys()],
  stored: Object.fromEntries([...store].map(([k, v]) => [k, v.exp])), hash: hash(steps.find((x) => x.token)?.token || "") }));
"""

TOKEN = "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789-_AbCdE"  # 43자 base64url(시험용)


@unittest.skipUnless(shutil.which("node"), "node 필요")
class CostumeIssuerTest(unittest.TestCase):
    """코스튬 겨울 세트(1회 결제): 앱이 연 결제에 설치 토큰 해시를 붙이고, 결제 뒤 산 Mac만 키를 받아 간다. 만료 없음."""

    def flow(self, steps, **env_over):
        import hashlib
        env = {**ENV, "POLAR_ACCESS_TOKEN": "test-not-real", "POLAR_API": "https://sandbox-api.polar.sh/",
               "SUCCESS_URL": "https://site.test/thanks/?checkout_id={CHECKOUT_ID}", **env_over}
        with tempfile.TemporaryDirectory() as d:
            h = Path(d) / "flow.mjs"
            h.write_text(FLOW)
            r = subprocess.run(["node", str(h), WORKER.as_uri(), json.dumps({"env": env, "steps": steps})],
                               capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        res = json.loads(r.stdout)
        res["H"] = hashlib.sha256(TOKEN.encode()).hexdigest()
        return res

    def test_cannot_pay_without_a_mac(self):
        res = self.flow([{"path": "/buy?plan=winter"}, {"path": "/buy?plan=winter&i="}])
        self.assertEqual([o["status"] for o in res["out"]], [400, 400])   # 켤 Mac을 모르면 돈을 받지 않는다
        self.assertEqual(res["polar"], [])

    def test_rejects_bad_requests(self):
        res = self.flow([
            {"path": f"/buy?plan=yearly&i={MAC}"},    # 없앤 pro 구독은 결제를 열지 않는다
            {"path": f"/buy?plan=monthly&i={MAC}"},
            {"path": "/buy?plan=winter&i=not-a-hash"},
            {"path": "/costumes", "method": "POST", "body": "nope"},
            {"path": "/costumes", "method": "POST", "body": json.dumps({"install": "short"})},
            {"path": "/costumes", "method": "GET"},
            {"path": "/costumes", "method": "POST", "body": json.dumps({"install": TOKEN + "x" * 2000})},
            {"path": "/license", "method": "POST", "body": json.dumps({"install": TOKEN})},
        ])
        self.assertEqual([o["status"] for o in res["out"]], [400, 400, 400, 400, 400, 404, 413, 404])
        self.assertEqual(res["polar"], [])
        res = self.flow([{"path": f"/buy?plan=winter&i={MAC}"}], POLAR_ACCESS_TOKEN="")
        self.assertEqual(res["out"][0]["status"], 503)


    def test_buy_then_app_picks_up_a_forever_costume_key(self):
        H = __import__("hashlib").sha256(TOKEN.encode()).hexdigest()
        res = self.flow([
            {"path": "/costumes", "method": "POST", "body": json.dumps({"install": TOKEN}), "token": TOKEN},
            {"path": f"/buy?plan=winter&i={H}"},
            {"webhook": order(metadata={"ro_install": H})},
            {"webhook": order(metadata={"ro_install": H})},   # 같은 주문을 다시 받아도 한 번만
            {"path": "/costumes", "method": "POST", "body": json.dumps({"install": TOKEN})},
        ])
        s = res["out"]
        self.assertEqual([s[0]["status"], s[1]["status"], s[2]["status"], s[3]["status"]], [404, 302, 202, 202])
        self.assertEqual(res["polar"][0]["body"]["products"], ["prod_cos"])
        self.assertEqual(res["polar"][0]["body"]["metadata"], {"ro_install": H})
        keys = json.loads(s[4]["body"])["keys"]
        self.assertEqual(len(keys), 1)
        p = license.parse(keys[0], now=NOW, keys={"t1": PUB}, plans=("costume-winter",))
        self.assertEqual((p["plan"], p["i"], p["exp"], p["id"]), ("costume-winter", H, 253402300799, "ord_1"))
        self.assertEqual(res["mails"], 0)
        self.assertNotIn(TOKEN, json.dumps([res["polar"], res["keys"]]))   # Polar와 KV에는 해시만
        self.assertEqual(sorted(res["keys"]), [f"cos:{H}"])
        self.assertIsNone(res["stored"].get(f"cos:{H}"))                # 만료 없이 보관(expiration 없음)

    def test_costume_needs_a_configured_product_and_a_mac(self):
        res = self.flow([{"path": f"/buy?plan=winter&i={MAC}"}], POLAR_PRODUCT_COSTUME_WINTER="")       # 상품 id가 비어 있으면 결제를 열지 않는다
        self.assertEqual(res["out"][0]["status"], 400)
        res = self.flow([{"webhook": order(metadata={})}, {"webhook": order(id=None)}])
        self.assertEqual([o["status"] for o in res["out"]], [202, 202])
        self.assertEqual(res["keys"], [])


if __name__ == "__main__":
    unittest.main()
