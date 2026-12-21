"""사용성 점검 회귀 테스트: 로그 요약·설정 저장·문구 일관성·오버레이 크기."""
import os

os.environ.setdefault("RO_LANG", "source")  # 화면 문구는 번역 전 원문으로 검사한다
import tempfile
import time
import unittest
from pathlib import Path

from ro import log, pet
from tests._pet_browser import launch_chromium

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # 선택 의존성
    sync_playwright = None


class LogSummaryTest(unittest.TestCase):
    def test_log_summary_says_what_was_cut(self):
        with tempfile.TemporaryDirectory() as d:
            for i in range(14):
                log.append("note", f"기록 {i}", log_dir=d)
            out = log.summarize(time.strftime("%Y-%m-%d"), d)
        self.assertIn("앞의 4개는 생략", out)


class PrefsTest(unittest.TestCase):
    def test_prefs_survive_restart(self):
        with tempfile.TemporaryDirectory() as d:
            rt = pet.PetRuntime(home=d, log_dir=d)
            self.assertTrue(rt.set_prefs({"material": "glass", "color": "dark"})["ok"])
            self.assertFalse(rt.set_prefs({"material": "gold"})["ok"])
            rt.set_focus(True)
            again = pet.PetRuntime(home=d, log_dir=d)
            self.assertEqual(again.snapshot()["prefs"], {"material": "glass", "color": "dark", "focus": True})
            self.assertTrue(again.focus_on)


class CopyTest(unittest.TestCase):
    def test_one_name_per_feature_and_no_internal_terms(self):
        html = pet.PET_HTML
        swift = (Path(pet.__file__).parent / "pet_mac.swift").read_text(encoding="utf-8")
        for word in ("방랑", "산책", "리퀴드", "12종", "(Breathing)", "쓰기 작업 직전 승인", 'id="moodPill"'):
            self.assertFalse(word in html + swift, word)
        self.assertNotIn('L("Wander")', swift)
        self.assertNotIn('runRecall("오늘 뭐 했지?") }) : null', html)


@unittest.skipUnless(sync_playwright, "playwright 필요")
class OverlayFitTest(unittest.TestCase):
    def test_top_bar_and_toast_stay_visible(self):
        with tempfile.TemporaryDirectory() as d:
            for i in range(6):
                log.append("note", f"기록 {i}", log_dir=d)
            rt = pet.PetRuntime(home=d, log_dir=d)
            server = pet.start_server(rt)
            try:
                with sync_playwright() as pw:
                    browser = launch_chromium(pw)
                    try:
                        ctx = browser.new_context(viewport={"width": 360, "height": 530}, reduced_motion="reduce")
                        try:
                            page = ctx.new_page()
                            page.goto("http://127.0.0.1:%d/" % server.server_address[1])
                            page.evaluate("setBubbleOpen(true)")
                            page.click("#lookBtn")
                            page.wait_for_selector("#paneSettings", state="visible")
                            top = page.evaluate("document.getElementById('bubbleTop').getBoundingClientRect().top")
                            self.assertGreaterEqual(top, 0)
                            fit = page.evaluate("""(() => {
                        const bub = document.getElementById('bubble').getBoundingClientRect();
                        return [bub.top >= 0, bub.bottom <= innerHeight, bub.right <= innerWidth]; })()""")
                            self.assertEqual(fit, [True, True, True])
                        finally:
                            ctx.close()
                    finally:
                        browser.close()
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
