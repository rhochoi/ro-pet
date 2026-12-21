"""첫 실행 동의 화면(2026-12-09 시안 승인): 한 번 묻고, 두 버튼은 같은 무게, 답하면 꾸미기 화면으로 돌아간다."""
import tempfile
import unittest

from ro import moment, pet
from tests._pet_browser import launch_chromium

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover
    sync_playwright = None


@unittest.skipUnless(sync_playwright, "playwright 필요")
class ConsentPaneTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.rt = pet.PetRuntime(home=self.tmp.name, log_dir=self.tmp.name, map_path=self.tmp.name + "/m.json")
        self.server = pet.start_server(self.rt)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.pw = sync_playwright().start()
        self.addCleanup(self.pw.stop)
        self.browser = launch_chromium(self.pw)
        self.addCleanup(self.browser.close)

    def open(self):
        pg = self.browser.new_page()
        pg.goto("http://127.0.0.1:%d/#consent" % self.server.server_address[1])
        pg.wait_for_selector("#paneConsent.active", timeout=5000)
        return pg

    def test_asks_once_with_equal_buttons_and_records_the_answer(self):
        pg = self.open()
        self.assertFalse(pg.locator("#bubble.hidden").count())                     # 처음에는 열려서 묻는다
        self.assertFalse(pg.is_visible("#paneNotes"))
        style = "(id)=>{const s=getComputedStyle(document.getElementById(id));return [s.backgroundColor,s.color,s.width,s.height,s.fontWeight].join()}"
        self.assertEqual(pg.evaluate(style, "consentYes"), pg.evaluate(style, "consentNo"))   # 허락 쪽으로 기울이지 않는다
        self.assertEqual(pg.evaluate("document.activeElement.id"), "")             # 어느 버튼에도 미리 포커스를 두지 않는다
        pg.click("#consentYes")
        pg.wait_for_selector("#paneNotes.active", timeout=5000)   # 답하면 메모(첫 페이지)로
        self.assertTrue(moment.listening(self.tmp.name))
        pg.goto(pg.url); pg.wait_for_timeout(800)
        self.assertFalse(pg.locator("#paneConsent.active").count())               # 다시 묻지 않는다

    def test_not_now_is_an_answer_too(self):
        pg = self.open()
        pg.click("#consentNo")
        pg.wait_for_selector("#paneNotes.active", timeout=5000)
        self.assertTrue(moment.state(self.tmp.name)["asked"])
        self.assertFalse(moment.listening(self.tmp.name))

    def test_browser_mode_without_hash_keeps_the_first_page(self):
        pg = self.browser.new_page()
        pg.goto("http://127.0.0.1:%d/" % self.server.server_address[1]); pg.wait_for_timeout(800)
        self.assertTrue(pg.is_visible("#paneNotes"))
