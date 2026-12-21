import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("RO_LANG", "source")

from ro import companion, pet


def at(h, m=0, day=3):
    return time.mktime((2026, 12, day, h, m, 0, 0, 0, -1))


class CompanionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.c = companion.Companion(self.home)

    def tearDown(self):
        self.tmp.cleanup()

    def tick(self, c, now, **kw):
        """동의 뒤의 흐름: 센서가 '방금 입력이 멈췄다'를 알린 다음 말할지 본다."""
        c.on_idle(companion.PAUSE_MIN + 2, now=now)
        return c.tick(now=now, **kw)

    def offer(self, c, *a, now, **kw):
        c.on_idle(companion.PAUSE_MIN + 2, now=now)
        return c.offer(*a, now=now, **kw)

    def work(self, start, minutes):
        """start부터 minutes분 쉬지 않고 일한 센서 흐름. 마지막 시각을 돌려준다."""
        t = start
        self.c.on_idle(0.5, now=t)
        while t < start + minutes * 60:
            t += 60
            self.c.on_idle(1.0, now=t)
        t += companion.PAUSE_MIN + 2          # 말은 입력이 잠깐 멈춘 틈에만 나간다
        self.c.on_idle(companion.PAUSE_MIN + 2, now=t)
        return t

    def test_morning_greets_once_and_only_in_the_morning(self):
        line = self.tick(self.c, now=at(9), lang="ko")
        self.assertEqual(line["slot"], "morning")
        self.assertIn("잘 잤어요", line["text"])
        self.assertIsNone(self.tick(self.c, now=at(9, 5), lang="ko"))
        self.assertIsNone(self.tick(companion.Companion(self.home), now=at(9, 10), lang="ko"))  # 다시 켜도 이어 간다
        self.assertIsNone(companion.Companion(Path(tempfile.mkdtemp())).tick(now=at(15), lang="ko"))

    def test_weather_is_never_assumed(self):
        self.assertEqual(self.tick(self.c, now=at(8), lang="ko")["slot"], "morning")
        c2 = companion.Companion(Path(tempfile.mkdtemp()))
        self.assertEqual(self.tick(c2, now=at(8), ctx={"weather": "chilly"}, lang="ko")["slot"], "chilly")

    def test_lunch_once_and_not_asked_again(self):
        self.assertEqual(self.tick(self.c, now=at(12), lang="ko")["slot"], "lunch")
        self.assertIsNone(self.tick(self.c, now=at(13, 30), lang="ko"))

    def test_break_needs_sensor_and_an_hour_of_steady_work(self):
        self.assertIsNone(self.c.tick(now=at(15), lang="ko"))  # 센서 없음: 시간 모름
        end = self.work(at(14), 59)
        self.assertIsNone(self.c.tick(now=end, lang="ko"))
        end = self.work(end, 2)
        line = self.c.tick(now=end, lang="ko")
        self.assertEqual(line["slot"], "break")
        self.assertIn("1시간", line["text"])
        self.assertNotIn("{", line["text"])

    def test_break_not_offered_while_away_and_gap_resets_work(self):
        end = self.work(at(14), 50)
        self.c.on_idle(400, now=end + 400)          # 자리 비움
        self.assertIsNone(self.c.work_seconds(end + 400))
        end = self.work(end + 500, 30)
        self.assertIsNone(self.c.tick(now=end, lang="ko"))   # 연속 구간이 끊겼다

    def test_no_repeat_after_ignored_break_and_cap(self):
        end = self.work(at(14), 61)
        self.assertEqual(self.c.tick(now=end, lang="ko")["kind"], "break")
        self.assertIsNone(self.c.tick(now=end + 600, lang="ko"))          # 간격
        end = self.work(end, 61)
        second = self.c.tick(now=end, lang="ko")
        self.assertEqual(second["kind"], "break")
        end = self.work(end, 61)
        self.assertIsNone(self.c.tick(now=end, lang="ko"))                # 하루 휴식 2번 상한

    def test_total_cap_and_evening_is_reserved(self):
        self.assertEqual(self.tick(self.c, now=at(9), lang="ko")["slot"], "morning")
        self.assertEqual(self.tick(self.c, now=at(12), lang="ko")["slot"], "lunch")
        end = self.work(at(14), 61)
        self.assertEqual(self.tick(self.c, now=end, lang="ko")["kind"], "break")   # 3번째. 마무리 자리 1개를 남긴다
        end = self.work(end, 125)
        self.assertEqual(at(16, 10) < end < at(18), True)
        self.assertIsNone(self.tick(self.c, now=end, lang="ko"))                  # 두 번째 휴식은 마무리 자리를 먹지 못한다
        end = self.work(at(18, 30), 25)
        self.assertEqual(self.tick(self.c, now=end, lang="ko")["kind"], "wrap")
        self.assertEqual(len(self.c._counted()), companion.CAP)

    def test_return_greeting_only_after_a_break_offer(self):
        end = self.work(at(14), 61)
        self.assertEqual(self.c.tick(now=end, lang="ko")["kind"], "break")
        self.c.on_idle(400, now=end + 400)
        self.c.on_idle(0.5, now=end + 1200)         # 15분쯤 뒤 돌아옴
        back = self.c.tick(now=end + 1200, lang="ko")
        self.assertEqual(back["kind"], "back")
        self.assertIn("다녀왔어요", back["text"])
        self.assertIsNone(self.c.tick(now=end + 1260, lang="ko"))
        # 제안 없이 자리를 비웠다 와도 말하지 않는다
        c2 = companion.Companion(Path(tempfile.mkdtemp()))
        c2.on_idle(0.5, now=at(14)); c2.on_idle(400, now=at(14, 10)); c2.on_idle(0.5, now=at(14, 30))
        self.assertIsNone(c2.tick(now=at(14, 30), lang="ko"))

    def test_quiet_states_say_nothing(self):
        for ctx in ({"quiet": True}, {"focus": True}, {"fullscreen": True}, {"capture": True}, {"secure": True}):
            self.assertIsNone(self.tick(self.c, now=at(9), ctx=ctx, lang="ko"), ctx)
        self.assertIsNotNone(self.tick(self.c, now=at(9), lang="ko"))   # 조용하던 동안 기회를 쓰지 않았다

    def test_sleep_gap_ends_the_work_stretch(self):
        end = self.work(at(14), 30)
        self.c.on_idle(1.0, now=end + 3 * 3600)    # 센서가 3시간 끊겼다가 돌아옴(잠자기)
        self.assertLess(self.c.work_seconds(end + 3 * 3600), 5)

    def test_late_evening_lines_and_english(self):
        end = self.work(at(23, 10), 25)
        line = self.c.tick(now=end, lang="en")
        self.assertEqual(line["slot"], "late")
        self.assertIn("overtime", line["text"])

    def test_every_line_has_both_languages_and_no_pressure(self):
        for key, (ko, en) in companion.LINES.items():
            self.assertTrue(ko and en, key)
            self.assertNotIn("\n", ko + en)
            self.assertFalse(any(b in ko for b in ("빨리", "미안", "왜 ")), key)

    def test_lines_follow_the_voice_rules(self):
        # 감사 2026-12-11 #5: 이름은 소문자, 생김새 이야기 없음, 1인칭 하나, 명령형 휴식 지시 없음
        for key, (ko, en) in companion.LINES.items():
            self.assertNotRegex(ko + " " + en, r"\bRo\b", key)
            self.assertNotRegex(ko, r"입이|눈이|귀가|둥글|Ro는", key)
            self.assertNotRegex(en, r"(?i)\bmouth|\bears?\b|\btwo eyes|\bround\b|shoulders are", key)
            self.assertNotRegex(en, r"^(Look|Stretch|Check|Go|Loosen)\b|\. (Look|Stretch|Check|Go|Loosen)\b", key)
            self.assertNotIn("저는 눈", ko, key)
        for key in ("tea", "water", "eyes", "stretch", "walk", "hands", "sleepy"):
            for text in companion.LINES[key]:
                self.assertEqual(text.count("?"), 1, key)   # 휴식 제안은 의문형 하나

    def test_state_file_holds_only_counts_and_times(self):
        self.tick(self.c, now=at(9), lang="ko")
        data = json.loads((self.home / "companion" / "state.json").read_text())
        self.assertEqual(set(data), {"day", "shown", "patience"})
        self.assertEqual(set(data["shown"][0]), {"slot", "at", "kind"})

    def test_waits_while_typing_and_speaks_in_a_pause(self):
        self.c.on_idle(0.5, now=at(15))
        for m in range(1, 62):
            self.c.on_idle(1.0, now=at(15) + m * 60)
        t = at(15) + 61 * 60
        self.assertIsNone(self.c.tick(now=t, lang="ko"))               # 방금 입력함: 말 걸지 않는다
        self.c.on_idle(companion.PAUSE_MIN + 1, now=t + companion.PAUSE_MIN + 1)
        self.assertEqual(self.c.tick(now=t + companion.PAUSE_MIN + 1, lang="ko")["kind"], "break")

    def test_ignored_lines_stretch_the_gap_and_accepted_ones_shrink_it(self):
        self.offer(self.c, "a", "한 문장 제안이에요", now=at(10))
        self.assertEqual(self.c.patience, 1.0)
        self.tick(self.c, now=at(10, 10))                                     # 줄이 만료되면 '무시됨'으로 배운다
        self.assertEqual(self.c.patience, 1.5)
        c2 = companion.Companion(Path(tempfile.mkdtemp()))
        line2 = self.offer(c2, "b", "한 문장 제안이에요", now=at(10))
        c2.respond(line2["id"], "accepted")
        self.assertAlmostEqual(c2.patience, 0.8)
        c3 = companion.Companion(Path(tempfile.mkdtemp()))
        l3 = self.offer(c3, "c", "한 문장 제안이에요", now=at(10))
        c3.respond(l3["id"], "dismissed")
        self.assertEqual(c3.patience, 2.0)
        self.assertIsNone(self.offer(c3, "d", "다른 제안이에요", now=at(10, 30)))   # 간격 20분 × 2 = 40분 안
        self.assertIsNotNone(self.offer(c3, "d", "다른 제안이에요", now=at(10, 45)))

    def test_patience_is_bounded_and_fades_overnight(self):
        for _ in range(10):
            self.c._learn("dismissed")
        self.assertEqual(self.c.patience, companion.PATIENCE_MAX)
        self.tick(self.c, now=at(9, day=4))
        self.assertAlmostEqual(self.c.patience, 3.5)

    def test_offer_seam_obeys_same_gates_and_accept_calls_handler(self):
        hit = mock.Mock()
        line = self.offer(self.c, "tidy", {"ko": "받은 파일이 쌓였어요. 정리해볼까요?", "en": "Files piled up. Tidy them?"},
                            now=at(10), handler=hit)
        self.assertEqual(line["kind"], "offer")
        self.assertTrue(self.c.respond(line["id"], "accepted"))
        hit.assert_called_once()
        self.assertIsNone(self.offer(self.c, "tidy", "또", now=at(11)))                 # 같은 제안은 하루 한 번
        self.assertIsNone(self.offer(self.c, "other", "다른 것", now=at(10, 5)))        # 간격 안
        self.assertIsNone(self.offer(self.c, "q", "다른 것", now=at(10, 5), ctx={"focus": True}))
        with self.assertRaises(ValueError):
            self.offer(self.c, "x", "왜 아직도 안 쉬어요", now=at(12))
        self.assertFalse(self.c.respond("nope", "accepted"))
        self.assertFalse(self.c.respond(line["id"], "bogus"))

    def test_runtime_sends_say_to_host_and_respects_quiet_pref(self):
        rt = pet.PetRuntime(home=self.home, log_dir=self.home / "log")
        rt.send_host = mock.Mock(return_value=True)
        from ro import moment
        moment.answer(True, home=self.home, log_dir=self.home / "log")   # 첫 실행 동의 뒤
        rt.companion.on_idle(companion.PAUSE_MIN + 2, now=at(9))
        rt.set_prefs({"companion": False})
        self.assertIsNone(rt.companion_tick(now=at(9)))
        rt.send_host.assert_not_called()
        rt.set_prefs({"companion": True})
        line = rt.companion_tick(now=at(9))
        msg = rt.send_host.call_args[0][0]
        self.assertEqual((msg["cmd"], msg["id"], msg["text"]), ("say", line["id"], line["text"]))
        self.assertEqual(rt.snapshot(now=at(9))["companion"]["today"], 1)
        self.assertEqual(rt.companion_api({"id": line["id"], "outcome": "ignored"}), {"ok": True})
        self.assertFalse(rt.companion_api({"id": "x", "outcome": "ignored"})["ok"])

    def test_silent_all_day_without_sensor_consent(self):
        # 사용자 결정(2026-12-09): 첫 실행 동의가 없으면 말하지 않는다. 동의 전에는 센서(입력 멈춤)가 오지 않는다
        said = [self.c.tick(now=at(h, m), lang="en") for h in range(5, 24) for m in range(0, 60, 5)]
        self.assertEqual([s for s in said if s], [])

    def test_runtime_says_nothing_until_first_run_consent(self):
        from ro import moment
        rt = pet.PetRuntime(home=self.home, log_dir=self.home / "log")
        rt.send_host = mock.Mock(return_value=True)
        rt.companion.on_idle(companion.PAUSE_MIN + 2, now=at(9))   # 센서 줄이 어떻게든 들어와도
        self.assertIsNone(rt.companion_tick(now=at(9)))
        rt.send_host.assert_not_called()
        moment.answer(False, home=self.home, log_dir=self.home / "log")   # 거절해도 조용하다
        self.assertIsNone(rt.companion_tick(now=at(9, 1)))
        rt.send_host.assert_not_called()

    def test_menu_line_turns_noticing_on_and_off(self):
        # 원칙 6: 한 번 허락한 것을 메뉴 한 줄로 언제든 끈다(2026-12-09 사용자 결정). 켜고 끄는 길은 첫 실행 질문과 같다
        root = Path(pet.__file__).parent
        swift = (root / "pet_mac.swift").read_text(encoding="utf-8")
        js = (root / "pet_ui" / "pet.js").read_text(encoding="utf-8")
        self.assertIn('NSMenuItem(title: L("Notice my pauses"), action: #selector(toggleNoticing), keyEquivalent: "")', swift)
        self.assertIn('"Notice my pauses": "쉬는 틈 알아채기"', swift)
        self.assertIn('if let l = dict["listening"] as? Bool { noticingOn = l }', swift)
        self.assertIn('window.consentFromHost = (on) => apiPost("/api/memory", { op: "first_run", on: !!on })', js)
        self.assertIn("listening: !!(st.moment && (st.moment.on || st.moment.nudges))", js)
        from ro import moment
        rt = pet.PetRuntime(home=self.home, log_dir=self.home / "log")
        self.assertTrue(rt.learned_api({"op": "first_run", "on": True})["ok"])
        self.assertTrue(moment.listening(self.home))
        self.assertTrue(rt.learned_api({"op": "first_run", "on": False})["ok"])
        self.assertFalse(moment.listening(self.home))


if __name__ == "__main__":
    unittest.main()
