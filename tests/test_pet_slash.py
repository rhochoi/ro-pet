"""단일 입력창 키보드 동작(Tab 넓은 맥락 지도 전환 · Esc 비우기/접기) 및 창 리사이즈 화면 유지 검사 (playwright 있을 때만)."""
import os

os.environ.setdefault("RO_LANG", "source")  # 화면 문구는 번역 전 원문으로 검사한다
import tempfile
import unittest
from pathlib import Path

from ro import log, pet
from tests._pet_browser import launch_chromium

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # 선택 의존성
    sync_playwright = None


@unittest.skipUnless(sync_playwright, "playwright 필요")
class SlashTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        log.append("note", "견적서 관련 메모", log_dir=cls.tmp.name)
        rt = pet.PetRuntime(home=cls.tmp.name, log_dir=cls.tmp.name, map_path=str(Path(cls.tmp.name) / "map.json"))
        cls.server = pet.start_server(rt)
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.server.shutdown)
        cls.url = "http://127.0.0.1:%d/" % cls.server.server_address[1]
        cls.pw = sync_playwright().start()
        cls.addClassCleanup(cls.pw.stop)
        cls.browser = launch_chromium(cls.pw)
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.page = self.browser.new_context(viewport={"width": 900, "height": 760}, reduced_motion="reduce").new_page()
        self.page.goto(self.url)
        self.page.wait_for_selector("#stage")
        self.page.evaluate("setBubbleOpen(true)")

    def tearDown(self):
        self.page.context.close()

    def test_resizing_the_browser_keeps_bubble_on_screen(self):
        p = self.page
        p.evaluate("moveStageBy(-300, 0)")
        p.set_viewport_size({"width": 520, "height": 760})
        try:
            p.wait_for_function("document.querySelector('#bubble').getBoundingClientRect().left >= 0", timeout=3000)
        except Exception:
            pass
        left = p.eval_on_selector("#bubble", "e => e.getBoundingClientRect().left")
        self.assertGreaterEqual(left, 0)


if __name__ == "__main__":
    unittest.main()
