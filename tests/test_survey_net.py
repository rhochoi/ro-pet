"""말풍선 질문 답 전송: 앱 레코드(bubbleq) → licensenet.send_survey → 발급기 /survey(issuer/worker.js, D1).
Worker는 node에서 돌려 앱이 만든 레코드를 받아들이고, 모양이 어긋난 것·식별값이 섞인 것은 버리는지 본다."""
import copy
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from ro import bubbleq, harden, licensenet
from ro import qcatalog as qc

ROOT = Path(__file__).resolve().parent.parent
WORKER = ROOT / "issuer" / "worker.js"

HARNESS = r"""
const worker = await import(process.argv[1]);
const cases = JSON.parse(process.argv[2]);
const out = [];
for (const c of cases) {
  const rows = [];
  const env = c.noDb ? {} : { SURVEY: { prepare(sql) { return { bind(...a) { return { async run() { rows.push({ sql, a }); } }; } }; } } };
  const body = typeof c.body === "string" ? c.body : JSON.stringify(c.body);
  const res = await worker.default.fetch(new Request("https://issuer.example/survey", { method: "POST", body }), env);
  out.push({ status: res.status, rows });
}
console.log(JSON.stringify(out));
"""


def good_record(choice=0):
    q = qc.QUESTIONS[0]
    codes = [c["code"] for c in q["choices"]]
    return {"schema_version": qc.SCHEMA_VERSION, "question_id": q["id"], "choice_code": codes[choice],
            "choice_order": list(reversed(codes)), "latency_ms": 2400, "dismissed": False, "free_text": None,
            "context": {"edition": "mini", "days_since_install": 4, "display_mode": "desktop", "wander_enabled": True,
                        "customized_ever": False, "time_bucket": "evening"}}


def run_worker(cases):
    out = subprocess.run(["node", "--input-type=module", "-e", HARNESS, str(WORKER), json.dumps(cases)],
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


class SendSurvey(unittest.TestCase):
    def test_sends_one_record_to_the_survey_path_without_install_token(self):
        calls = []
        rec = bubbleq.validate_record(good_record())
        ok = licensenet.send_survey(rec, post=lambda url, body, timeout: (calls.append((url, body)) or (200, b"{}")))
        self.assertTrue(ok)
        self.assertEqual(calls, [(licensenet.ISSUER + "/survey", rec)])
        self.assertNotIn('"install"', json.dumps(calls))

    def test_failure_is_not_reported_as_sent(self):
        for status in (None, 400, 404, 500):
            self.assertFalse(licensenet.send_survey(good_record(), post=lambda *a, s=status: (s, b"")))

    def test_http_address_is_never_used(self):
        with mock.patch.dict("os.environ", {"RO_LICENSE_ISSUER": "http://evil.example"}):
            self.assertTrue(licensenet._issuer().startswith("https://license.getropet.com"))

    def test_live_sender_refuses_bad_records_before_any_contact(self):
        bad = good_record()
        bad["context"]["path"] = "/Users/x"
        with mock.patch.object(licensenet, "_post", side_effect=AssertionError("contacted")):
            with self.assertRaises(ValueError):
                bubbleq.LiveSender().send(bad)

    def test_live_sender_is_available_only_with_an_issuer(self):
        self.assertTrue(bubbleq.LiveSender().available())
        with mock.patch.object(licensenet, "_issuer", return_value=""):
            self.assertFalse(bubbleq.LiveSender().available())

    def test_network_guards_still_hold(self):
        self.assertEqual(harden.network_offenders(), [])
        self.assertEqual(harden.license_net_scoped(), [])


@unittest.skipUnless(shutil.which("node"), "node 필요")
class SurveyWorker(unittest.TestCase):
    def test_accepts_every_catalog_question_as_the_app_builds_it(self):
        recs = []
        for q in qc.QUESTIONS:
            codes = [c["code"] for c in q["choices"]]
            pick = sorted(qc.codes(q["id"]) - {qc.TEXT_CODE})[0]   # 글 문항은 '건너뛰기'
            r = good_record()
            r.update(question_id=q["id"], choice_code=pick, choice_order=codes)
            recs.append(r)
            d = copy.deepcopy(r)
            d.update(choice_code=None, dismissed=True)
            recs.append(d)
        for r in recs:
            bubbleq.validate_record(r)   # 앱이 먼저 받아들이는 모양이어야 의미가 있다
        res = run_worker([{"body": r} for r in recs])
        self.assertTrue(all(x["status"] == 200 and len(x["rows"]) == 1 for x in res), [x["status"] for x in res])

    def test_row_has_only_answer_fields_and_a_date(self):
        row = run_worker([{"body": good_record()}])[0]["rows"][0]
        self.assertIn("survey_answers", row["sql"])
        self.assertRegex(row["a"][0], r"^\d{4}-\d{2}-\d{2}$")
        cols = row["sql"].split("(")[1].split(")")[0].replace(" ", "").split(",")
        self.assertEqual(cols, ["received_on", "question_id", "choice_code", "choice_order", "latency_ms", "dismissed",
                                "free_text", "display_mode", "days_since_install", "wander_enabled", "customized_ever", "time_bucket"])

    def test_rejects_malformed_or_identifying_records(self):
        def mut(f):
            r = good_record()
            f(r)
            return r
        bad = [
            mut(lambda r: r.update(install="a" * 43)),
            mut(lambda r: r["context"].update(ip="1.2.3.4")),
            mut(lambda r: r.update(schema_version=2)),
            mut(lambda r: r.update(question_id="drop table")),
            mut(lambda r: r.update(choice_code="x" * 40)),
            mut(lambda r: r.update(latency_ms=5)),
            mut(lambda r: r.update(dismissed=True)),                       # 닫았는데 답이 있음
            mut(lambda r: r.update(free_text="a" * 81)),
            mut(lambda r: r.update(free_text="줄\n바꿈")),
            mut(lambda r: r["context"].update(edition="pro")),
            mut(lambda r: r["context"].update(time_bucket="noon")),
            mut(lambda r: r.update(choice_order=["a"] * 13)),
            "not json", "[]", "null",
        ]
        res = run_worker([{"body": b} for b in bad])
        self.assertEqual([x["status"] for x in res], [400] * len(bad))
        self.assertTrue(all(not x["rows"] for x in res))

    def test_too_large_body_and_missing_database(self):
        res = run_worker([{"body": "x" * 5000}, {"body": good_record(), "noDb": True}])
        self.assertEqual([x["status"] for x in res], [413, 404])


if __name__ == "__main__":
    unittest.main()
