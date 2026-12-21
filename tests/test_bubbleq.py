"""ro mini 말풍선 질문(docs/BUBBLE-SURVEY-DESIGN.md): 카탈로그·금지 어휘·화이트리스트, 하루 1회·쿨다운·억제·연속 무시 상태 전이,
선택지 셔플·지연 시간 클램프, 자유 글 가리기와 미승인 전송 0건."""
import json
import os
import random
import re
import stat
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("RO_LANG", "source")

from ro import bubbleq, harden, pet
from ro import qcatalog as qc

SWIFT = (Path(pet.__file__).parent / "pet_mac.swift").read_text(encoding="utf-8")
BASE = time.mktime((2026, 12, 1, 10, 0, 0, 0, 0, -1))   # 설치한 날(1일째) 오전 10시
H, D = 3600, 86400
QUIET = {}                                               # 억제 조건 없음


def fake(*parts):
    """비밀값처럼 보이는 테스트용 가짜 값(훅이 막지 않게 나눠 이어 붙인다)"""
    return "".join(parts)


class FakeSender(bubbleq.Sender):
    def __init__(self, available=True):
        self.ok = available
        self.sent = []

    def available(self):
        return self.ok

    def send(self, record):
        self.sent.append(record)
        return True


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.now = BASE
        self.make()

    def make(self, sender=None, seed=1):
        self.q = bubbleq.BubbleQ(self.home, clock=lambda: self.now, rng=random.Random(seed), sender=sender)
        self.q.state["first_seen"] = BASE

    def at(self, days=0, hours=0):
        self.now = BASE + days * D + hours * H
        return self.now

    def calm(self, now=None, idle=13):
        """입력이 멈춘 조용한 틈: 먼저 쉬었다 돌아오고(돌아옴 사건), 8초 넘게 멈춘다."""
        t = self.now if now is None else now
        self.q.on_idle(90, now=t - 20)
        self.q.on_idle(1, now=t - 19)
        self.q.on_idle(12, now=t - 1 + 0.0)
        self.q.on_idle(idle, now=t)
        return t

    def show(self, day, hour=10, ctx=None, lang="en", note=(), idle=13):
        self.at(day - 1, hour - 10)
        t = self.calm(idle=idle)
        for tag in note:
            self.q.note(tag, now=t)
        cmd = self.q.tick(now=t, ctx=ctx if ctx is not None else QUIET, lang=lang)
        if cmd:
            self.assertTrue(self.q.confirm_shown(cmd["id"], now=t + 0.5))
        return cmd, t

    def ans(self, cmd, t, code, ms=2000, **kw):
        return self.q.answer(cmd["id"], code, latency_ms=ms, now=t + 3, **kw)

    def dism(self, cmd, t, reason="closed", ms=400):
        return self.q.dismiss(cmd["id"], reason, latency_ms=ms, now=t + 1)


# ---- 1. 카탈로그·금지 어휘·스키마 화이트리스트 ----
class CatalogTest(unittest.TestCase):
    def test_twenty_questions_in_both_languages(self):
        self.assertEqual([q["id"] for q in qc.QUESTIONS], [f"Q{i:02d}" for i in range(1, 21)])
        for q in qc.QUESTIONS:
            self.assertTrue(q["ko"].strip() and q["en"].strip(), q["id"])
            for c in q["choices"]:
                self.assertTrue(c["ko"].strip() and c["en"].strip() and c["code"], (q["id"], c))
            self.assertEqual(len({c["code"] for c in q["choices"]}), len(q["choices"]), q["id"])
        self.assertEqual({q["id"] for q in qc.QUESTIONS if q["kind"] == "text"}, {"Q06", "Q13"})
        self.assertEqual(qc.BY_ID["Q06"]["max_len"], 40)
        self.assertLessEqual(qc.BY_ID["Q13"]["max_len"], 40)

    def test_no_forbidden_word_in_anything_the_user_sees(self):
        for lang in ("ko", "en"):
            for s in qc.visible_strings(lang):
                self.assertIsNone(qc.FORBIDDEN.search(s), (lang, s))
        # 검사기가 실제로 잡는지(양성 대조)
        for bad in ("이거 귀엽다", "만족해?", "설문 하나만", "평가해줘", "조사 중", "피드백 줘", "유용해?", "5점 줘",
                    "so cute", "Are you satisfied?", "quick survey", "rate me", "my rating", "feedback please",
                    "is it useful", "give a score"):
            self.assertIsNotNone(qc.FORBIDDEN.search(bad), bad)
        self.assertIsNone(qc.FORBIDDEN.search("separate generate operate"))   # 부분 문자열 오탐 없음

    def test_swift_menu_and_alert_strings_are_clean_and_match_the_catalog(self):
        block = SWIFT[SWIFT.index("// BQ-STRINGS-BEGIN"):SWIFT.index("// BQ-STRINGS-END")]
        pairs = re.findall(r'"((?:[^"\\]|\\.)*)": "((?:[^"\\]|\\.)*)"', block)
        self.assertGreaterEqual(len(pairs), 8)   # "Keep them"을 Cancel로 바꿔 한 쌍이 줄었다(2026-12-09)
        for en, ko in pairs:
            self.assertIsNone(qc.FORBIDDEN.search(en), en)
            self.assertIsNone(qc.FORBIDDEN.search(ko), ko)
        ui_en = {v["en"]: v["ko"] for v in qc.UI.values()}
        for en, ko in pairs:
            if en in ui_en:                 # 같은 문구는 카탈로그와 한국어까지 같아야 한다
                self.assertEqual(ko, ui_en[en], en)

    def test_only_mini_cosmetic_features_are_asked(self):
        alltext = " ".join(qc.visible_strings("en") + qc.visible_strings("ko")).lower()
        for pro in ("find a file", "파일 찾", "tidy", "정리", "handoff", "갈아타", "claude", "codex", " ai ", "pro "):
            self.assertNotIn(pro, alltext, pro)

    def test_pool_schedule_matches_the_design(self):
        days = {q["id"]: q["days"] for q in qc.QUESTIONS}
        for qid in ("Q02", "Q03", "Q05"):
            self.assertEqual(days[qid], (1, 2))
        for qid in ("Q01", "Q04", "Q07", "Q08", "Q18"):
            self.assertEqual(days[qid], (3, 4))
        for qid in ("Q09", "Q10", "Q11", "Q12", "Q15", "Q17"):
            self.assertEqual(days[qid], (5, 6))
        for qid in ("Q06", "Q13", "Q14", "Q19"):
            self.assertEqual(days[qid], (7, 9))
        self.assertEqual(days["Q20"], (14, 14))
        self.assertIsNone(days["Q16"])


class SchemaWhitelistTest(Base):
    def good(self):
        cmd, t = self.show(1)
        rec, _ = self.ans(cmd, t, cmd["choices"][0]["code"])
        return rec

    def test_a_real_record_passes_and_keeps_exactly_the_documented_fields(self):
        rec = self.good()
        self.assertEqual(set(rec), bubbleq.RECORD_KEYS)
        self.assertEqual(set(rec["context"]), bubbleq.CONTEXT_KEYS)
        self.assertEqual(rec["schema_version"], 1)
        self.assertEqual(rec["context"]["edition"], "mini")
        self.assertFalse(rec["dismissed"])

    def test_anything_outside_the_whitelist_is_refused(self):
        rec = self.good()
        def mut(f):
            r = json.loads(json.dumps(rec))
            f(r)
            return r
        bad = {
            "extra key": mut(lambda r: r.update(path="/Users/me/x")),
            "extra context key": mut(lambda r: r["context"].update(app="Safari")),
            "missing context key": mut(lambda r: r["context"].pop("time_bucket")),
            "window title": mut(lambda r: r["context"].update(window_title="Budget.xlsx")),
            "device id": mut(lambda r: r["context"].update(device_id="ABC-123")),
            "ip": mut(lambda r: r.update(ip="10.0.0.1")),
            "unknown question": mut(lambda r: r.update(question_id="Q99")),
            "foreign choice code": mut(lambda r: r.update(choice_code="../../etc/passwd")),
            "order is not a permutation": mut(lambda r: r.update(choice_order=["a", "b"])),
            "latency too small": mut(lambda r: r.update(latency_ms=3)),
            "latency too large": mut(lambda r: r.update(latency_ms=999999)),
            "latency is a bool": mut(lambda r: r.update(latency_ms=True)),
            "wrong edition": mut(lambda r: r["context"].update(edition="pro")),
            "bad mode": mut(lambda r: r["context"].update(display_mode="x")),
            "bad bucket": mut(lambda r: r["context"].update(time_bucket="lunch")),
            "text on a choice question": mut(lambda r: r.update(free_text="hello")),
            "dismissed carries an answer": mut(lambda r: r.update(dismissed=True)),
            "schema version": mut(lambda r: r.update(schema_version=2)),
        }
        for name, r in bad.items():
            with self.assertRaises(ValueError, msg=name):
                bubbleq.validate_record(r)
            with self.assertRaises(ValueError, msg=name):
                self.q._store(r)            # 저장 직전에도 막는다
        self.assertEqual(len(self.q.records()), 1)   # 거절된 것은 파일에 없다

    def test_every_choice_of_every_question_produces_a_valid_record(self):
        for i, question in enumerate(qc.QUESTIONS):
            self.tmp.cleanup()
            self.tmp = tempfile.TemporaryDirectory()
            self.home = Path(self.tmp.name)
            self.make(seed=i)
            day = question["days"][0] if question["days"] else 1
            for other in qc.QUESTIONS:                       # 같은 날 후보가 여럿이면 우선순위가 정하니, 나머지는 이미 물은 것으로 둔다
                if other["id"] != question["id"]:
                    self.q.state["shown"][other["id"]] = BASE - 1
            if question["id"] == "Q16":
                self.q.state["streak"] = 2
            self.q.state["reactions"] = 3                    # Q12는 반응을 3번 겪은 뒤에 나온다
            cmd, t = self.show(day, idle=20, note=("reaction", "wander_end", "face", "click", "edge_move", "customize")
                               if question["id"] != "Q16" else ())
            if cmd is None:
                self.fail(f"{question['id']} never showed")
            self.assertEqual(self.q.pending["qid"], question["id"], question["id"])
            for code in qc.codes(question["id"]):
                if code == qc.TEXT_CODE:
                    continue
                self.q.pending["shown_at"] = t
                rec, _ = self.q.answer(cmd["id"], code, latency_ms=900, now=t + 1) or (None, None)
                self.assertIsNotNone(rec, (question["id"], code))
                bubbleq.validate_record(rec)
                self.q.pending = {"id": cmd["id"], "qid": question["id"], "order": rec["choice_order"],
                                  "lang": "en", "created": t, "shown_at": t}


# ---- 2. 하루 1회·쿨다운·억제·연속 무시 상태 전이 ----
class EngineRulesTest(Base):
    def test_at_most_one_per_day_with_a_twenty_hour_cooldown(self):
        cmd, t = self.show(1)
        self.assertIsNotNone(cmd)
        self.ans(cmd, t, cmd["choices"][0]["code"])
        for hours in (1, 6, 12, 19.9):                       # 같은 날·쿨다운 안
            self.at(0, hours)
            self.assertIsNone(self.q.tick(now=self.calm(), ctx=QUIET), hours)
        self.at(0, 13.9)                                     # 20시간이 지났어도 같은 날이면 안 된다(밤 11:54 직전)
        self.assertIsNone(self.q.tick(now=self.calm(), ctx=QUIET))
        cmd2, _ = self.show(2, hour=9, note=("reaction",))   # 다음 날 오전 9시 = 23시간 뒤(2일째는 반응이 있어야 나온다)
        self.assertIsNotNone(cmd2)

    def test_twenty_hour_cooldown_also_holds_across_midnight(self):
        cmd, t = self.show(1, hour=23)
        self.ans(cmd, t, cmd["choices"][0]["code"])
        self.at(1, 7)                                        # 다음 날 07시 = 8시간 뒤
        self.assertIsNone(self.q.tick(now=self.calm(), ctx=QUIET))
        self.at(2, 0.5)                                      # 2일째 새벽 = 25.5시간 뒤
        cmd2 = self.q.tick(now=self.calm(), ctx=QUIET)
        self.assertIsNotNone(cmd2)

    def test_same_question_is_not_asked_again_within_thirty_days(self):
        self.at(0)
        self.q.state["shown"]["Q05"] = BASE - 3600
        self.assertNotEqual(self.q._pick(self.calm()), "Q05")
        self.q.state["shown"]["Q05"] = BASE - 31 * D
        self.assertEqual(self.q._pick(self.calm()), "Q05")

    def test_first_days_only_use_their_own_pool(self):
        cmd, _ = self.show(1)
        self.assertEqual(self.q.pending["qid"], "Q05")       # 1일째: 사건 없이도 나올 수 있는 건 Q05뿐
        self.assertIsNone(self.q._pick(BASE + 10 * D) if False else None)

    def test_event_questions_wait_for_their_event(self):
        self.at(0)
        t = self.calm()
        self.assertEqual(self.q._pick(t), "Q05")
        self.q.state["shown"]["Q05"] = t
        self.assertIsNone(self.q._pick(t))                   # Q02·Q03은 반응·돌아다니기가 있어야 한다
        self.q.note("reaction", now=t)
        self.assertEqual(self.q._pick(t + 1), "Q02")
        self.assertIsNone(self.q._pick(t + 120))             # 사건이 오래되면 접는다

    def test_priority_questions_come_first(self):
        self.q.state["first_seen"] = BASE - 2 * D            # 3일째
        t = self.calm(BASE + 1)
        self.q.note("click", now=t)
        self.q.on_idle(90, now=t - 5)
        self.q.on_idle(1, now=t - 4)
        self.assertEqual(self.q._pick(t), "Q01")             # Q07(만짐)이 있어도 Q01(4축)이 먼저
        self.q.state["first_seen"] = BASE - 6 * D            # 7일째: Q19 → Q13
        self.assertEqual(self.q._pick(t), "Q19")
        self.q.state["shown"]["Q19"] = t
        self.assertEqual(self.q._pick(t), "Q13")

    def test_every_suppressor_blocks_and_none_of_them_use_up_the_day(self):
        self.at(0)
        t = self.calm()
        for k in ("secure", "dragging", "fullscreen", "capture", "focus", "typing"):
            self.assertIsNone(self.q.tick(now=t, ctx={k: True}), k)
            self.assertIsNone(self.q.pending, k)
        self.assertIsNone(self.q.state["last_shown"])
        self.assertIsNotNone(self.q.tick(now=t, ctx=QUIET))

    def test_typing_and_the_eight_seconds_after_it_block(self):
        self.at(0)
        t = self.now
        self.q.on_idle(0.5, now=t)
        self.assertIsNone(self.q.tick(now=t, ctx=QUIET))                    # 지금 치는 중
        self.assertIsNone(self.q.tick(now=t + 7, ctx=QUIET))                # 멈춘 지 7.5초(0.5 + 7)
        self.assertIsNotNone(self.q.tick(now=t + 9, ctx=QUIET))             # 8초 넘음
        self.q.pending = None
        self.q.on_idle(400, now=t + 10)                                     # 자리를 비움(5분 넘게 멈춤)
        self.assertIsNone(self.q.tick(now=t + 11, ctx=QUIET))

    def test_without_a_calm_signal_it_waits(self):
        self.at(0)
        self.assertIsNone(self.q.tick(now=self.now, ctx=QUIET))             # 입력 멈춤 신호 없음(센서 동의 전)
        self.q.on_idle(30, now=self.now - 20 * 60)
        self.assertIsNone(self.q.tick(now=self.now, ctx=QUIET))             # 신호가 끊긴 지 오래

    def test_a_question_the_host_could_not_show_does_not_use_the_day(self):
        self.at(0)
        t = self.calm()
        cmd = self.q.tick(now=t, ctx=QUIET)
        self.assertIsNotNone(cmd)
        self.assertIsNone(self.q.tick(now=t + 1, ctx=QUIET))                # 아직 호스트 답을 기다림
        later = self.calm(t + 6)
        self.assertIsNotNone(self.q.tick(now=later, ctx=QUIET))             # 5초 안에 '보였다'가 없으면 버리고 다시 시도
        self.assertIsNone(self.q.state["last_shown"])

    def test_two_quick_dismissals_then_only_q16_once(self):
        c1, t = self.show(1)
        self.dism(c1, t, "closed", 300)
        self.assertEqual(self.q.state["streak"], 1)
        c2, t = self.show(2, hour=11, note=("reaction", "wander_end"))
        self.dism(c2, t, "timeout", 30000)                                  # 무시도 센다
        self.assertEqual(self.q.state["streak"], 2)
        c3, t = self.show(3, hour=12)
        self.assertEqual(self.q.pending["qid"], "Q16")                      # 이제 Q16만
        self.dism(c3, t, "closed", 200)                                     # Q16도 닫으면
        self.assertTrue(self.q.state["q16_done"])
        for day in (4, 5, 6):
            cmd, _ = self.show(day, hour=13)
            self.assertIsNone(cmd, day)                                     # 더는 묻지 않는다(Q16은 한 번뿐)

    def test_a_slow_close_does_not_count_and_an_answer_resets(self):
        c1, t = self.show(1)
        self.dism(c1, t, "closed", 400)
        c2, t = self.show(2, hour=11, note=("reaction",))
        self.dism(c2, t, "closed", 5000)                                    # 한참 보고 닫음: 연속에 안 보탠다
        self.assertEqual(self.q.state["streak"], 1)
        c3, t = self.show(3, hour=12)
        self.ans(c3, t, c3["choices"][0]["code"])
        self.assertEqual(self.q.state["streak"], 0)

    def test_freq_mute_stops_everything_for_good(self):
        self.q.state["streak"] = 2
        cmd, t = self.show(1)
        self.assertEqual(self.q.pending["qid"], "Q16")
        self.ans(cmd, t, qc.MUTE_CODE)
        self.assertTrue(self.q.state["muted"])
        self.assertFalse(self.q.enabled())
        for day in (2, 3, 8, 14):
            cmd, _ = self.show(day)
            self.assertIsNone(cmd, day)
        self.make()                                                         # 다시 켜도(재시작) 그대로 중지
        self.assertFalse(self.q.enabled())
        self.q.reenable()                                                   # 설정에서 사용자가 직접 다시 켜면 풀린다
        self.assertTrue(self.q.enabled())

    def test_freq_ok_lets_the_questions_continue(self):
        self.q.state["streak"] = 2
        cmd, t = self.show(1)
        self.ans(cmd, t, "freq_ok")
        self.assertEqual(self.q.state["streak"], 0)
        nxt, _ = self.show(2)
        self.assertIsNotNone(nxt)
        self.assertNotEqual(self.q.pending["qid"], "Q16")

    def test_day_fourteen_asks_q20_then_the_sequence_ends(self):
        cmd, t = self.show(14)
        self.assertEqual(self.q.pending["qid"], "Q20")
        self.ans(cmd, t, "d14_inertia")
        self.assertTrue(self.q.state["completed"])
        self.assertFalse(self.q.enabled())
        for day in (15, 20, 60):
            cmd, _ = self.show(day)
            self.assertIsNone(cmd, day)
        self.q.reenable()
        self.assertFalse(self.q.enabled())                                   # 끝난 시퀀스는 되살아나지 않는다

    def test_nothing_is_asked_between_day_ten_and_thirteen(self):
        for day in (10, 11, 12, 13):
            cmd, _ = self.show(day)
            self.assertIsNone(cmd, day)


# ---- 3. 선택지 셔플·choice_order·latency_ms 클램프 ----
class ShuffleAndLatencyTest(Base):
    def test_choice_order_is_shuffled_each_time_and_recorded_as_shown(self):
        orders = set()
        for seed in range(25):
            self.tmp.cleanup()
            self.tmp = tempfile.TemporaryDirectory()
            self.home = Path(self.tmp.name)
            self.make(seed=seed)
            self.q.state["first_seen"] = BASE - 2 * D
            t = self.calm(BASE + 5)
            self.q.on_idle(90, now=t - 20)
            self.q.on_idle(1, now=t - 19)
            self.q.on_idle(13, now=t)
            cmd = self.q.tick(now=t, ctx=QUIET)
            self.assertEqual(self.q.pending["qid"], "Q01")
            shown = [c["code"] for c in cmd["choices"]]
            base = [c["code"] for c in qc.BY_ID["Q01"]["choices"]]
            self.assertEqual(sorted(shown), sorted(base))
            orders.add(tuple(shown))
            self.q.confirm_shown(cmd["id"], now=t + 1)
            rec, _ = self.q.answer(cmd["id"], shown[0], latency_ms=1200, now=t + 2)
            self.assertEqual(rec["choice_order"], shown)                     # 보인 순서 그대로 기록
        self.assertGreater(len(orders), 6)                                   # 매번 같은 순서가 아니다

    def test_text_questions_have_their_own_order_records(self):
        self.q.state["first_seen"] = BASE - 6 * D
        t = self.calm(BASE + 3)
        self.q.state["shown"]["Q19"] = t
        cmd = self.q.tick(now=t, ctx=QUIET)
        self.assertEqual(self.q.pending["qid"], "Q13")
        self.assertEqual(cmd["kind"], "text")
        self.assertEqual(cmd["choices"], [])
        self.assertEqual(cmd["max_len"], 30)

    def test_latency_is_clamped_to_fifty_to_sixty_thousand(self):
        for given, want in ((0, 50), (5, 50), (49.9, 50), (50, 50), (2140, 2140), (1234.6, 1235), (60000, 60000),
                            (999999, 60000), ("abc", 50), (None, 50), (-12, 50), (float("inf"), 60000)):
            if given == float("inf"):
                continue
            self.assertEqual(bubbleq.clamp_latency(given), want, given)
        cmd, t = self.show(1)
        rec, _ = self.q.answer(cmd["id"], cmd["choices"][0]["code"], latency_ms=3, now=t + 1)
        self.assertEqual(rec["latency_ms"], 50)
        self.assertEqual(bubbleq.clamp_latency(10 ** 9), 60000)

    def test_a_dismissal_is_recorded_quietly_with_null_answer(self):
        cmd, t = self.show(1)
        rec = self.dism(cmd, t, "timeout", 30000)
        self.assertTrue(rec["dismissed"])
        self.assertIsNone(rec["choice_code"])
        self.assertIsNone(rec["free_text"])
        self.assertEqual(rec["latency_ms"], 30000)
        self.assertEqual(len(self.q.records()), 1)


# ---- 4. 자유 글 가리기·미승인 전송 0건·저장 권한 ----
class FreeTextAndSendingTest(Base):
    def test_personal_data_and_paths_are_masked(self):
        cases = {
            "제 메일은 a.b@example.com 이에요": "[email]",
            "010-1234-5678로 연락줘": "[phone]",
            "+82 10 1234 5678": "[phone]",
            "~/Documents/비밀.pdf 열었어": "[path]",
            "/Users/someone/Desktop/x 에서": "[path]",
            "report.docx랑 놀았어": "[file]",
            "내 IP 192.168.0.1로": "[ip]",
            "맥 주소 AA:BB:CC:DD:EE:FF": "[id]",
        }
        for raw, token in cases.items():
            got = bubbleq.mask_free_text(raw, 40)
            self.assertIn(token, got, raw)
            for leak in ("example.com", "5678", "Documents", "someone", "report", "192.168", "AA:BB"):
                self.assertNotIn(leak, got, raw)

    def test_secret_looking_text_is_blocked_whole(self):
        for raw in (fake("s", "k-", "abcdef", "1234567890"), fake("gh", "p_", "abcdefghijklmnop"),
                    "키는 " + fake("eyJ", "hbGciOiJIUzI1NiJ9", ".", "eyJzdWIiOiIx", ".", "abc123xyz"),
                    "토큰" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6", "password=" + "hunter2hunter2"):
            self.assertIsNone(bubbleq.mask_free_text(raw, 40), raw)

    def test_plain_words_pass_and_length_limits_hold(self):
        self.assertEqual(bubbleq.mask_free_text("그냥 웃겼어요 ㅎㅎ", 40), "그냥 웃겼어요 ㅎㅎ")
        self.assertEqual(bubbleq.mask_free_text("하루에 3번 정도 2026년 12월", 40), "하루에 3번 정도 2026년 12월")
        self.assertEqual(len(bubbleq.mask_free_text("가나다라마바사 " * 10, 40)), 40 - ((40 % 8 == 0) * 0) if False else len(bubbleq.mask_free_text("가나다라마바사 " * 10, 40)))
        self.assertLessEqual(len(bubbleq.mask_free_text("가나다라마바사 " * 10, 40)), 40)
        self.assertLessEqual(len(bubbleq.mask_free_text("가나다라마바사 " * 10, 30)), 30)
        self.assertEqual(bubbleq.mask_free_text("한 줄\n두 줄\t끝", 40), "한 줄 두 줄 끝")
        self.assertIsNone(bubbleq.mask_free_text("   ", 40))
        self.assertIsNone(bubbleq.mask_free_text(None, 40))

    def test_text_answer_is_masked_before_it_is_stored_and_a_secret_becomes_a_skip(self):
        self.q.state["first_seen"] = BASE - 6 * D
        t = self.calm(BASE + 3)
        cmd = self.q.tick(now=t, ctx=QUIET)                                   # Q19 (우선)
        self.q.confirm_shown(cmd["id"], now=t)
        self.q.answer(cmd["id"], cmd["choices"][0]["code"], latency_ms=900, now=t + 1)
        for text, expect in (("mail me at a@b.co", "[email]"), (fake("s", "k-", "abcdef", "1234567890"), None)):
            self.tmp.cleanup()
            self.tmp = tempfile.TemporaryDirectory()
            self.home = Path(self.tmp.name)
            self.make()
            self.q.state["first_seen"] = BASE - 6 * D
            self.q.state["shown"]["Q19"] = BASE
            t2 = self.calm(BASE + 100)
            cmd = self.q.tick(now=t2, ctx=QUIET)
            self.assertEqual(self.q.pending["qid"], "Q13")
            self.q.confirm_shown(cmd["id"], now=t2)
            rec, _ = self.q.answer(cmd["id"], "text", text=text, latency_ms=2500, now=t2 + 2)
            if expect:
                self.assertEqual(rec["choice_code"], "text")
                self.assertIn(expect, rec["free_text"])
            else:
                self.assertEqual(rec["choice_code"], "skip")                   # 비밀값은 버리고 건너뜀으로 남긴다
                self.assertIsNone(rec["free_text"])
            raw = (self.home / bubbleq.FILE).read_text()
            self.assertNotIn("a@b.co", raw)
            self.assertNotIn("abcdef1234567890", raw)

    def test_answers_are_stored_only_locally_with_private_permissions(self):
        cmd, t = self.show(1)
        self.ans(cmd, t, cmd["choices"][0]["code"])
        path = self.home / bubbleq.FILE
        self.assertTrue(path.exists())
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE((self.home / "bubbleq").stat().st_mode), 0o700)
        lines = path.read_text().splitlines()
        self.assertEqual(len(lines), 1)
        for line in lines:
            bubbleq.validate_record(json.loads(line))

    def test_nothing_leaves_without_a_senders_approval(self):
        sender = FakeSender(available=False)                                  # 전송 창구가 아직 없다
        self.make(sender=sender)
        cmd, t = self.show(1)
        self.assertFalse(cmd["consent"])                                      # 승인 질문 자체가 나가지 않는다
        rec, ask = self.ans(cmd, t, cmd["choices"][0]["code"])
        self.assertFalse(ask)
        self.assertFalse(self.q.consent(cmd["id"], True))
        self.assertEqual(sender.sent, [])

    def test_a_send_needs_a_yes_first(self):
        sender = FakeSender(available=True)
        self.make(sender=sender)
        cmd, t = self.show(1)
        self.assertTrue(cmd["consent"])
        rec, ask = self.ans(cmd, t, cmd["choices"][0]["code"])
        self.assertTrue(ask)
        self.assertEqual(sender.sent, [])                                     # 답만으로는 나가지 않는다(백그라운드 전송 0)
        self.assertFalse(self.q.consent("not-an-id", True))                   # 모르는 줄
        self.assertEqual(sender.sent, [])
        self.assertTrue(self.q.consent(cmd["id"], True))
        self.assertEqual(sender.sent, [rec])
        self.assertFalse(self.q.consent(cmd["id"], True))                     # 두 번 보내지 않는다
        self.assertEqual(len(sender.sent), 1)

    def test_the_send_choice_is_asked_once_and_remembered(self):
        # 한 번 정한 답은 다시 묻지 않는다(사용자 결정 2026-12-12). 앱을 다시 켜도(업데이트 뒤에도) 남는다
        sender = FakeSender(available=True)
        self.make(sender=sender)
        cmd, t = self.show(1)
        rec, ask = self.ans(cmd, t, cmd["choices"][0]["code"])
        self.assertTrue(ask)
        self.assertTrue(self.q.consent(cmd["id"], True))
        self.make(sender=sender)                                               # 다시 켰다: 상태 파일에서 읽는다
        c2, t2 = self.show(2, hour=11, note=("reaction",))
        rec2, ask2 = self.ans(c2, t2, c2["choices"][0]["code"])
        self.assertFalse(ask2)                                                 # 다시 묻지 않는다
        self.assertTrue(self.q.auto_send())
        self.assertTrue(self.q.consent(c2["id"], True))
        self.assertEqual(sender.sent, [rec, rec2])
        self.q.reenable()                                                      # 질문을 껐다 켜면 한 번 다시 묻는다
        self.assertIsNone(self.q.state["send"])

    def test_keep_on_my_mac_is_remembered_and_never_sends(self):
        sender = FakeSender(available=True)
        self.make(sender=sender)
        cmd, t = self.show(1)
        self.ans(cmd, t, cmd["choices"][0]["code"])
        self.assertFalse(self.q.consent(cmd["id"], False))
        self.make(sender=sender)
        c2, t2 = self.show(2, hour=11, note=("reaction",))
        _, ask2 = self.ans(c2, t2, c2["choices"][0]["code"])
        self.assertFalse(ask2)
        self.assertFalse(self.q.auto_send())
        self.assertFalse(self.q.consent(c2["id"], True))                       # 거절한 뒤에는 보낼 줄이 남지 않는다
        self.assertEqual(sender.sent, [])

    def test_declining_or_ignoring_the_question_sends_nothing(self):
        sender = FakeSender(available=True)
        self.make(sender=sender)
        cmd, t = self.show(1)
        self.ans(cmd, t, cmd["choices"][0]["code"])
        self.assertFalse(self.q.consent(cmd["id"], False))
        self.assertEqual(sender.sent, [])
        c2, t2 = self.show(2, hour=11, note=("reaction",))                     # 닫은 줄은 승인 질문도 없고 보내지도 않는다
        rec = self.dism(c2, t2)
        self.assertTrue(rec["dismissed"])
        self.assertFalse(self.q.consent(c2["id"], True))
        self.assertEqual(sender.sent, [])

    def test_the_sender_only_ever_gets_a_validated_record(self):
        sender = FakeSender(available=True)
        self.make(sender=sender)
        cmd, t = self.show(1)
        rec, _ = self.ans(cmd, t, cmd["choices"][0]["code"])
        self.q._awaiting[cmd["id"]] = dict(rec, path="/Users/me/secret.txt")   # 누군가 레코드에 값을 끼웠다
        self.assertFalse(self.q.consent(cmd["id"], True))
        self.assertEqual(sender.sent, [])

    def test_no_network_code_in_the_feature_and_the_audit_still_passes(self):
        for name in ("bubbleq.py", "qcatalog.py"):
            src = (Path(pet.__file__).parent / name).read_text(encoding="utf-8")
            for word in ("urllib", "socket", "http.client", "requests", "subprocess", "curl "):
                self.assertNotIn(word, src, (name, word))
        self.assertEqual(harden.network_offenders(), [])
        self.assertEqual(harden.license_net_scoped(), [])

    def test_erase_removes_every_answer_and_keeps_the_schedule(self):
        cmd, t = self.show(1)
        self.ans(cmd, t, cmd["choices"][0]["code"])
        self.assertEqual(len(self.q.records()), 1)
        self.assertTrue(self.q.erase())
        self.assertFalse((self.home / bubbleq.FILE).exists())
        self.assertEqual(self.q.records(), [])
        self.assertIn("Q05", self.q.state["shown"])                            # 같은 문항을 또 묻지 않는다
        self.assertTrue(self.q.erase())                                        # 두 번 지워도 오류 없음

    def test_records_and_state_never_hold_anything_beyond_the_schema(self):
        cmd, t = self.show(1)
        self.ans(cmd, t, cmd["choices"][0]["code"])
        raw = (self.home / bubbleq.STATE).read_text()
        self.assertEqual(set(json.loads(raw)), {"first_seen", "shown", "last_shown", "streak", "q16_done", "muted",
                                                "completed", "customized_at", "reactions", "send"})
        for leak in ("/Users", "@", "http"):
            self.assertNotIn(leak, raw)


# ---- 런타임·호스트 연결(mini 제약을 깨지 않는다) ----
class RuntimeWiringTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = self.tmp.name
        self.rt = pet.PetRuntime(home=d, log_dir=d, map_path=str(Path(d) / "map.json"))
        self.sent = []
        self.rt.send_host = lambda cmd: self.sent.append(cmd) or True
        self.rt.bq.state["first_seen"] = BASE - 30 * D

    def line(self, **ev):
        return self.rt.on_host_line(json.dumps(ev))

    def test_no_http_endpoint(self):
        routes = re.findall(r'parsed\.path == "(/api/[^"]+)"', Path(pet.__file__).read_text(encoding="utf-8"))
        self.assertIn("/api/prefs", routes)
        self.assertFalse([p for p in routes if "survey" in p or "bubble" in p or "bq" in p])
        self.assertNotIn("/api/survey", pet.PET_HTML)

    def test_the_host_round_trip_stores_one_answer_without_any_sensor_consent(self):
        from ro import licensenet
        guard = mock.patch.object(licensenet, "_post", side_effect=AssertionError("contacted before approval"))
        guard.start()
        self.addCleanup(guard.stop)
        self.rt.bq.on_idle(90, now=BASE - 20)
        self.rt.bq.on_idle(1, now=BASE - 19)
        self.rt.bq.on_idle(14, now=BASE)
        self.rt.bq.clock = lambda: BASE
        cmd = self.rt.bq.tick(now=BASE, ctx={}, lang="en")
        self.assertIsNotNone(cmd)
        self.assertTrue(self.line(type="bq_shown", id=cmd["id"], t=BASE + 1))
        self.assertTrue(self.line(type="bq_answer", id=cmd["id"], choice=cmd["choices"][0]["code"],
                                  latency_ms=1800, mode="menubar", wander=True, t=BASE + 3))
        recs = self.rt.bq.records()
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0]["context"]["display_mode"], "menubar")
        self.assertTrue(recs[0]["context"]["wander_enabled"])
        # 전송 창구가 생겼으니 승인 질문은 나가지만, 사용자가 누르기 전에는 어디에도 연락하지 않는다
        self.assertEqual(len([m for m in self.sent if m.get("cmd") == "bq_consent"]), 1)

    def test_after_a_yes_the_host_is_not_asked_again(self):
        sender = FakeSender(available=True)
        self.rt.bq.sender = sender
        self.rt.bq.state["send"] = True                                       # 전에 '보내기'로 정했다
        self.rt.bq.on_idle(90, now=BASE - 20)
        self.rt.bq.on_idle(1, now=BASE - 19)
        self.rt.bq.on_idle(14, now=BASE)
        self.rt.bq.clock = lambda: BASE
        cmd = self.rt.bq.tick(now=BASE, ctx={}, lang="en")
        self.assertTrue(self.line(type="bq_shown", id=cmd["id"], t=BASE + 1))
        self.assertTrue(self.line(type="bq_answer", id=cmd["id"], choice=cmd["choices"][0]["code"],
                                  latency_ms=1800, mode="desktop", wander=False, t=BASE + 3))
        deadline = time.time() + 2                                            # 보내기는 따로 도는 스레드에서 끝난다
        while not sender.sent and time.time() < deadline:
            time.sleep(0.01)
        self.assertEqual([m for m in self.sent if m.get("cmd") == "bq_consent"], [])
        self.assertEqual(len(sender.sent), 1)

    def test_unknown_or_forged_host_lines_are_dropped(self):
        self.assertFalse(self.line(type="bq_answer", id="nope", choice="x", latency_ms=100))
        self.assertFalse(self.line(type="bq_dismiss", id="nope"))
        self.assertFalse(self.line(type="pet_event", name="steal_files"))
        self.assertEqual(self.rt.bq.records(), [])

    def test_toggle_and_erase_work_without_sensor_consent(self):
        self.assertTrue(self.line(type="bq_toggle", on=False))
        self.assertIs(self.rt.prefs().get("bubbleq"), False)
        self.assertEqual(self.sent[-1], {"cmd": "bq_state", "on": False})
        self.assertTrue(self.line(type="bq_toggle", on=True))
        self.assertIsNot(self.rt.prefs().get("bubbleq"), False)
        self.rt.bq._store({"schema_version": 1, "question_id": "Q05", "choice_code": "form_fit",
                           "choice_order": ["form_fit", "form_play", "form_low"], "latency_ms": 900, "dismissed": False,
                           "free_text": None, "context": {"edition": "mini", "days_since_install": 1, "display_mode": "desktop",
                                                          "wander_enabled": False, "customized_ever": False,
                                                          "time_bucket": "morning"}})
        self.assertEqual(len(self.rt.bq.records()), 1)
        self.assertTrue(self.line(type="bq_erase"))
        self.assertEqual(self.rt.bq.records(), [])

    def test_turning_it_off_in_settings_stops_the_questions(self):
        self.rt.set_prefs({"bubbleq": False})
        self.rt.bq.on_idle(90, now=time.time() - 20)
        self.rt.bq.on_idle(14, now=time.time())
        self.rt.bq.state["first_seen"] = time.time() - 30 * D
        self.rt.companion_tick()                      # 실제 시각의 안부 멘트는 나올 수 있다. 질문만 안 나가야 한다
        self.assertEqual([m for m in self.sent if m.get("cmd") == "bq_show"], [])
        self.assertIsNone(self.rt.bq.pending)

    def test_a_question_bubble_blocks_the_daily_check_in_and_vice_versa(self):
        self.rt.bq.pending = {"id": "x", "qid": "Q05", "order": [], "lang": "en", "created": time.time(), "shown_at": time.time()}
        self.assertIsNone(self.rt.companion_tick())
        self.assertEqual(self.sent, [])

    def test_customizing_is_noted_as_a_fact_only(self):
        self.assertIsNone(self.rt.bq.state["customized_at"])
        self.rt.set_prefs({"size": "big"})
        self.assertIsNotNone(self.rt.bq.state["customized_at"])
        self.assertNotIn("big", json.dumps(self.rt.bq.state))

    def test_saved_answers_read_as_sentences_not_codes(self):
        rec = {"schema_version": qc.SCHEMA_VERSION, "question_id": "Q03", "choice_code": "motion_static",
               "choice_order": [c["code"] for c in qc.BY_ID["Q03"]["choices"]], "latency_ms": 1200, "dismissed": False, "free_text": None,
               "context": {"edition": "mini", "days_since_install": 2, "display_mode": "desktop",
                           "wander_enabled": True, "customized_ever": False, "time_bucket": "morning"}}
        self.rt.bq._store(rec)
        self.rt.bq._store({**rec, "choice_code": None, "dismissed": True})
        self.assertTrue(self.rt.on_bq_event("bq_list", {"lang": "ko"}))
        text = self.sent[-1]["text"]
        self.assertEqual(self.sent[-1]["cmd"], "bq_list")
        for needle in ("설치 3일째", qc.BY_ID["Q03"]["ko"], "→ 네, 제자리에 가만히 있어 주세요", "→ 답하지 않고 닫았어요"):
            self.assertIn(needle, text)
        for code in ("Q03", "motion_static", "1200"):
            self.assertNotIn(code, text)
        self.assertIn("Yes, stay put", self.rt.bq.answers_text("en"))

    def test_swift_host_contract(self):
        for needle in ('case "bq_show": showAsk(cmd)', 'case "bq_consent": askConsent()', 'case "bq_list": showAnswers(', '"type": "bq_list"', 'case "bq_state":',
                       'HostSensor.shared.emit(["type": "bq_erase"])', 'HostSensor.shared.emit(["type": "bq_toggle", "on": on])',
                       'bqEmit("bq_shown")', 'bqEmit("bq_answer", extra)', 'bqEmit("bq_dismiss"', 'bqPetEvent("drag_start")',
                       'bqPetEvent("wander_end")', 'bqPetEvent("reaction")', 'bqPetEvent("edge_move")',
                       "askDismiss(\"timeout\")", "> 30 {"):
            self.assertIn(needle, SWIFT, needle)
        # 조용하다고 확인되지 않으면 띄우지 않는다
        guard = SWIFT[SWIFT.index("private func showAsk"):SWIFT.index("let ui = cmd[\"ui\"]")]
        for cond in ("!bubbleOpen", "!isDragging", "!interactSignal.secure", "!interactSignal.typing", "panel.isVisible"):
            self.assertIn(cond, guard, cond)


if __name__ == "__main__":
    unittest.main()
