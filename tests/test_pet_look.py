"""임시 런타임과 웹 브리지로 색 설정 검증. 네이티브 펫은 실행하지 않는다."""
import os

os.environ.setdefault("RO_LANG", "source")  # 화면 문구는 번역 전 원문으로 검사한다
import json
import re
import tempfile
import unittest
from pathlib import Path

from ro import pet
from tests._pet_browser import launch_chromium

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


def initial_prefs(html):
    return json.loads(re.search(r"const INITIAL_PREFS = (.*);", html)[1])


class ColorPrefsTest(unittest.TestCase):
    def runtime(self, d):
        return pet.PetRuntime(home=d, log_dir=d, map_path=str(Path(d) / "map.json"))

    def test_only_system_light_dark_are_offered(self):
        self.assertEqual(pet.PREF_CHOICES["color"], ("auto", "light", "dark"))
        self.assertEqual(pet.PREF_CHOICES["panel"], ("auto", "light", "dark"))
        for old in ("tint", "glass", "theme"):
            self.assertNotIn(old, pet.PREF_CHOICES)
        html = pet.render_html("t")
        # 설정 화면은 Light·Dark 두 칸만 연다(2026-12-01 시안 A). auto는 저장값으로만 남는다
        self.assertEqual(re.findall(r'class="opt-btn theme-opt" type="button" data-value="(\w+)"', html),
                         ["light", "dark"])
        for gone in ("Sage", "Sky", "Lilac", "#8FB39A", "#8EBBE0", "#B7A4E0"):
            self.assertNotIn(gone, html)

    def test_first_appearance_follows_the_system(self):
        self.assertEqual(initial_prefs(pet.render_html("t")), {})
        self.assertIn('let colorMode = COLOR_CHOICES.includes(INITIAL_PREFS.color) ? INITIAL_PREFS.color : "auto";',
                      pet.PET_HTML)

    def test_ro_color_is_plain_text_without_swatches_or_settings(self):
        html = pet.render_html("t", {})
        style = html[html.index('id="paneSettings"'):html.index('id="toast"')]
        self.assertIn('>Color<', style)
        labels = re.findall(r'theme-opt" type="button" data-value="\w+">([^<]+)</button>', style)
        self.assertEqual(labels, ["Light", "Dark"])
        for gone in ('swatch', 'id="prefsBtn"', 'id="panePrefs"', 'data-key="panel"', 'switchTab("prefs")'):
            self.assertNotIn(gone, html)

    def test_panel_follows_ro_color_without_its_own_menu(self):
        # 감사 2026-12-11 #4: 상태창 색을 따로 고르면 Color 줄 선택 표시가 ro 색과 어긋났다
        src = (Path(pet.__file__).parent / "pet_mac.swift").read_text(encoding="utf-8")
        js = (Path(pet.__file__).parent / "pet_ui" / "pet.js").read_text(encoding="utf-8")
        self.assertNotIn('L("Panel color")', src)
        self.assertRegex(js, r"function panelIsDark\(\) \{\n  return glassIsDark\(\);\n\}")

    def test_menu_bar_menu_has_no_duplicates_of_the_panel(self):
        # 감사 2026-12-11 #7: 색·재질·크기·걷기는 상태창에만. 미리보기는 배포 앱에 없다
        src = (Path(pet.__file__).parent / "pet_mac.swift").read_text(encoding="utf-8")
        for gone in ('L("Material")', 'L("Size")', 'L("Wander")', "selectMaterial", "selectSize"):
            self.assertNotIn(gone, src)
        self.assertIn('if Bundle.main.bundleURL.pathExtension != "app" { menu.addItem(previewRoot) }', src)
        for kept in ('L("Notice my pauses")', 'L("ro\'s questions")', 'L("Reactions")', 'L("Call to bottom right")'):
            self.assertIn(kept, src)   # 다른 곳에서 끌 수 없는 동의·알림 설정과 길 잃은 ro 부르기는 남긴다

    def test_saved_old_colors_no_longer_paint_ro(self):
        with tempfile.TemporaryDirectory() as d:
            rt = self.runtime(d)
            pet.config.update(d, pet={"material": "glass", "theme": "chalk", "glass": "auto", "tint": "sage"})
            self.assertEqual(rt.prefs(), {"material": "glass"})
            self.assertEqual(initial_prefs(pet.render_html("t", rt.prefs())), {"material": "glass"})

    def test_saving_drops_old_color_keys_and_rejects_others(self):
        with tempfile.TemporaryDirectory() as d:
            rt = self.runtime(d)
            pet.config.update(d, pet={"tint": "sage", "focus": True})
            for value in pet.PREF_CHOICES["color"]:
                self.assertTrue(rt.set_prefs({"color": value})["ok"])
            self.assertEqual(pet.config.load(d)["pet"], {"focus": True, "color": "dark"})
            for value in ("sage", "orange", "</script>", None, {}, [], True):
                self.assertFalse(rt.set_prefs({"color": value})["ok"])
            self.assertEqual(self.runtime(d).prefs()["color"], "dark")

    def test_saves_at_the_same_time_keep_both(self):
        """상태창 Color는 상태창 색과 ro 색을 거의 동시에 저장한다. 하나가 다른 하나를 지우면 안 된다(감사 2026-12-11)."""
        import threading
        with tempfile.TemporaryDirectory() as d:
            rt = self.runtime(d)
            for value in ("dark", "light") * 10:
                go = threading.Barrier(2)
                def save(key):
                    go.wait()
                    rt.set_prefs({key: value})
                ts = [threading.Thread(target=save, args=(k,)) for k in ("panel", "color")]
                for t in ts:
                    t.start()
                for t in ts:
                    t.join()
                self.assertEqual({k: rt.prefs().get(k) for k in ("panel", "color")}, {"panel": value, "color": value})

    def test_color_row_saves_both_in_one_request(self):
        js = (Path(pet.__file__).parent / "pet_ui" / "pet.js").read_text(encoding="utf-8")
        start = js.index('document.querySelectorAll(".theme-opt").forEach(btn => {\n  btn.addEventListener("click"')
        handler = js[start:js.index("});\n});", start) + 7]
        self.assertIn("setLookPrefs({ panel: btn.dataset.value, color: btn.dataset.value })", handler)
        self.assertNotRegex(handler, r"setLookPref\(")

    def test_invalid_value_renders_as_no_choice(self):
        self.assertEqual(initial_prefs(pet.render_html("t", {"color": "</script>", "panel": "sage", "focus": True})), {})

    def test_a_color_saved_by_an_older_version_falls_back_to_the_system(self):
        # 예전 버전이 저장한 "orange"는 더 이상 고를 수 없는 값이라 화면에 그리지 않는다
        self.assertEqual(initial_prefs(pet.render_html("t", {"color": "orange"})), {})


@unittest.skipUnless(sync_playwright, "playwright 필요")
class ColorWebTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        d = cls.tmp.name
        cls.rt = pet.PetRuntime(home=d, log_dir=d, map_path=str(Path(d) / "map.json"))
        cls.server = pet.start_server(cls.rt)
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.server.shutdown)
        cls.url = "http://127.0.0.1:%d/" % cls.server.server_address[1]
        cls.pw = sync_playwright().start()
        cls.addClassCleanup(cls.pw.stop)
        cls.browser = launch_chromium(cls.pw)
        cls.addClassCleanup(cls.browser.close)

    def page(self, prefs, native=False, scheme="light"):
        pet.config.update(self.tmp.name, pet=prefs)
        ctx = self.browser.new_context(viewport={"width": 420, "height": 800}, reduced_motion="reduce",
                                       color_scheme=scheme)
        self.addCleanup(ctx.close)
        if native:
            ctx.add_init_script("""window.hostMessages = [];
                window.webkit = {messageHandlers: {roHost: {postMessage: m => hostMessages.push(m)}}};""")
        page = ctx.new_page()
        page.goto(self.url)
        page.wait_for_function("typeof window.setLookPref === 'function'")
        return page

    FILL = "getComputedStyle(document.querySelector('#roBot')).getPropertyValue('--bot-fill').trim()"
    EYE = "getComputedStyle(document.querySelector('#roBot')).getPropertyValue('--bot-eye').trim()"
    PANEL_DARK = "document.body.classList.contains('theme-chalk')"

    def test_system_default_follows_the_os_for_both(self):
        for scheme, dark in (("light", False), ("dark", True)):
            with self.subTest(scheme=scheme):
                page = self.page({"material": "clay"}, scheme=scheme)
                self.assertEqual(page.evaluate(self.PANEL_DARK), dark)
                self.assertEqual(page.evaluate("document.body.classList.contains('glass-dark')"), dark)
                self.assertEqual(page.evaluate(self.EYE), "#FFFFFF" if dark else "#000000")

    def test_panel_follows_ro_color_even_with_an_old_panel_value(self):
        page = self.page({"material": "clay", "panel": "dark"})   # 예전 Panel color 메뉴로 저장한 값
        self.assertFalse(page.evaluate(self.PANEL_DARK))
        page.evaluate("setLookPref('color', 'dark')")
        self.assertEqual(page.evaluate(self.EYE), "#FFFFFF")
        self.assertTrue(page.evaluate(self.PANEL_DARK))
        page.evaluate("setLookPref('color', 'light')")
        self.assertEqual(page.evaluate(self.EYE), "#000000")
        self.assertFalse(page.evaluate(self.PANEL_DARK))

    def test_glass_host_is_never_tinted_by_the_body_color(self):
        page = self.page({"material": "glass"}, native=True)
        page.evaluate("setNativeGlass('liquid')")
        page.wait_for_function("hostMessages.some(m => m.type === 'glass' && m.on)")
        last = "hostMessages.filter(m => m.type === 'glass' && m.on).at(-1)"
        self.assertNotIn("tint", page.evaluate(last))
        page.evaluate("setLookPref('color', 'dark')")
        page.wait_for_function(f"{last}.dark === true")
        self.assertNotIn("tint", page.evaluate(last))
        self.assertEqual(page.evaluate("hostMessages.filter(m => m.type === 'look').at(-1)"),
                         {"type": "look", "color": "dark", "panel": "auto"})

    def test_invalid_choice_and_failed_save_restore(self):
        page = self.page({"material": "clay", "color": "dark"}, native=True)
        page.evaluate("setLookPref('color', '__proto__'); setLookPref('tint', 'sage')")
        self.assertEqual(self.rt.prefs()["color"], "dark")
        page.route("**/api/prefs", lambda route: route.fulfill(status=200, content_type="application/json", body='{"ok":false}'))
        page.evaluate("setLookPref('color', 'light')")
        page.wait_for_function("hostMessages.filter(m => m.type === 'look').at(-1).color === 'dark'")
        self.assertEqual(page.evaluate(self.EYE), "#FFFFFF")
        self.assertEqual(self.rt.prefs()["color"], "dark")
        self.assertIn("reverted", page.locator("#toast").inner_text())


if __name__ == "__main__":
    unittest.main()
