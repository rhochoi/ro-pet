"""펫 UI 접근성·모션 측정 (개발용, 선택 설치).

실행: pip install playwright && playwright install chromium
      RO_AXE_JS=<axe.min.js 경로> python -m unittest tests.test_pet_ui
playwright 또는 RO_AXE_JS가 없으면 건너뛴다. 배포물에는 아무것도 추가하지 않는다.
"""
import os

os.environ.setdefault("RO_LANG", "source")  # 화면 문구는 번역 전 원문으로 검사한다
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ro import log, mapper, pet
from tests._pet_browser import launch_chromium

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # 선택 의존성
    sync_playwright = None

AXE_JS = os.environ.get("RO_AXE_JS", "")


@unittest.skipUnless(sync_playwright and Path(AXE_JS).is_file(), "playwright/RO_AXE_JS 필요")
class PetUiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        for i in range(3):
            log.append("note", f"샘플 기록 {i}", log_dir=cls.tmp.name)
        log.append("note", "ro.bot 팔레트 작업", log_dir=cls.tmp.name)
        log.append("note", "ro.bot 와 shader 둘 다 봄", log_dir=cls.tmp.name)
        mp = str(Path(cls.tmp.name) / "map.json")
        mapper.save_map({"projects": [{"name": "ro.bot", "path": cls.tmp.name, "languages": [], "git": None},
                                      {"name": "shader", "path": cls.tmp.name, "languages": [], "git": None}],
                         "tools": {}}, mp)
        rt = pet.PetRuntime(home=cls.tmp.name, log_dir=cls.tmp.name, map_path=mp)
        cls.fs = tempfile.TemporaryDirectory()                          # 정리 대상은 ~/.ro(감사 대상) 밖에 둔다
        cls.org_root = Path(cls.fs.name).resolve() / "downloads"
        cls.org_root.mkdir()
        (cls.org_root / "pic.png").write_text("IMG")
        os.utime(cls.org_root / "pic.png", (1, 1))                       # 오래된 파일만 정리 대상이다
        rt.organize_root = str(cls.org_root.resolve())
        rt.organize_dest = str(Path(cls.fs.name).resolve() / "sorted")
        cls.addClassCleanup(cls.fs.cleanup)
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.rt = rt
        cls.server = pet.start_server(rt)
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.server.shutdown)
        cls.url = "http://127.0.0.1:%d/" % cls.server.server_address[1]
        cls.pw = sync_playwright().start()
        cls.addClassCleanup(cls.pw.stop)
        cls.browser = launch_chromium(cls.pw)
        cls.addClassCleanup(cls.browser.close)

    def open_page(self, **ctx):
        page = self.browser.new_context(viewport={"width": 900, "height": 760}, **ctx).new_page()
        page.goto(self.url)
        page.wait_for_selector("#stage")
        page.evaluate("setBubbleOpen(true)")
        return page

    def axe_violations(self, page):
        page.add_script_tag(content=Path(AXE_JS).read_text())
        return page.evaluate("axe.run().then(r => r.violations.map(v => v.id + ':' + v.nodes.length))")

    def test_axe_clean_on_every_scene_and_theme(self):
        # reduced_motion으로 전환 중간색 오탐을 없애 결정적으로 측정한다
        for theme in ("ink", "chalk"):
            for scene in ("settings",):   # 상태창은 한 화면이다(2026-12-01)
                with self.subTest(theme=theme, scene=scene):
                    page = self.open_page(reduced_motion="reduce")
                    page.evaluate(f"document.body.classList.toggle('theme-chalk', {str(theme == 'chalk').lower()})")
                    page.evaluate(f"showScene('{scene}')")
                    self.assertEqual(self.axe_violations(page), [])

    def test_landmark_and_heading(self):
        page = self.open_page()
        self.assertEqual(page.locator("main").count(), 1)
        self.assertEqual(page.locator("h1").count(), 1)

    def test_reduced_motion_disables_animation_and_transition(self):
        page = self.open_page(reduced_motion="reduce")
        page.evaluate("setBubbleOpen(true)")
        result = page.evaluate(
            """() => [...document.querySelectorAll('body *')].filter(el => {
                const s = getComputedStyle(el);
                const anim = s.animationName !== 'none' && parseFloat(s.animationDuration) > 0.001;
                const trans = s.transitionProperty !== 'none' && s.transitionDuration.split(',').some(d => parseFloat(d) > 0.001);
                return anim || trans;
            }).length"""
        )
        self.assertEqual(result, 0)

    def test_default_motion_is_kept(self):
        page = self.open_page()
        has_anim = page.evaluate(
            "[...document.querySelectorAll('body *')].some(el => getComputedStyle(el).transitionDuration !== '0s')"
        )
        self.assertTrue(has_anim)

    # --- A~E 기능 ---------------------------------------------------------

    def test_layers_keep_construction_size_and_focus_mode(self):
        page = self.open_page(reduced_motion="reduce")
        size = "[layerHead, layerBody, layerBase].map(e => [Math.round(e.offsetWidth / 3.8 * 4) / 4, Math.round(e.offsetHeight / 3.8 * 4) / 4])"
        self.assertEqual(page.evaluate(size), [[19, 8], [15, 6], [23, 6]])
        for mood in ("recording", "focus", "resolved", "discovery", "anxious"):
            page.evaluate(f"setMoodPreview('{mood}', 8000)")
            self.assertEqual(page.evaluate(size), [[19, 8], [15, 6], [23, 6]], mood)
        page.evaluate("setMoodPreview('idle', 1)")
        page.evaluate("toggleFocusState()")  # 설정에서 집중 모드 버튼을 뺐다(2026-12-01)
        page.wait_for_function("document.querySelector('#petWrap').classList.contains('focus-mode')")
        self.assertEqual(page.inner_text("#petCaption"), "집중 모드")

if __name__ == "__main__":
    unittest.main()
