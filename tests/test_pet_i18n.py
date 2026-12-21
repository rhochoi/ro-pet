"""화면 언어: 기본은 영어, 설정(⋯ 메뉴의 Language)에서 한국어로 바꾼다. 원문은 그대로 두고 보일 때 번역한다."""
import os

os.environ.setdefault("RO_LANG", "source")  # 화면 문구는 번역 전 원문으로 검사한다
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ro import pet

I18N = (Path(pet.__file__).with_name("pet_ui") / "i18n.js").read_text(encoding="utf-8")
SWIFT = Path(pet.__file__).with_name("pet_mac.swift").read_text(encoding="utf-8")


def run_text(lang, samples):
    """i18n.js의 번역 함수만 node에서 돌린다(DOM은 빈 껍데기)."""
    script = """
const document = {documentElement: {}, body: {nodeType: 1, tagName: 'BODY', matches: () => false,
  getAttribute: () => null, childNodes: []}};
class MutationObserver { observe() {} }
SOURCE
console.log(JSON.stringify(SAMPLES.map(s => RoI18n.text(s))));
""".replace("SOURCE", I18N.replace("__RO_LANG__", lang)).replace("SAMPLES", json.dumps(samples, ensure_ascii=False))
    result = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


class LangPrefTest(unittest.TestCase):
    def test_default_is_english_and_env_can_pin_source(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("RO_LANG", None)
            self.assertEqual(pet.default_lang(), "en")
            self.assertIn('const RO_LANG = "en";', pet.render_html("t", {}))
        with mock.patch.dict(os.environ, {"RO_LANG": "source"}):
            self.assertIn('const RO_LANG = "source";', pet.render_html("t", {}))
        with mock.patch.dict(os.environ, {"RO_LANG": "nonsense"}):
            self.assertEqual(pet.default_lang(), "en")

    def test_saved_language_wins_and_only_known_values_save(self):
        with tempfile.TemporaryDirectory() as d:
            rt = pet.PetRuntime(home=d, log_dir=d, map_path=str(Path(d) / "map.json"))
            self.assertTrue(rt.set_prefs({"lang": "ko"})["ok"])
            self.assertIn('const RO_LANG = "ko";', pet.render_html(rt.token, rt.prefs()))
            self.assertFalse(rt.set_prefs({"lang": "source"})["ok"])   # 원문 모드는 설정으로 고를 수 없다
            self.assertEqual(rt.prefs()["lang"], "ko")

    def test_language_is_chosen_from_the_host_menu_not_the_panel(self):
        self.assertIn('for (label, value) in [("EN", "en"), ("KO", "ko")]', SWIFT)
        self.assertIn('item.representedObject = ["lang", value]', SWIFT)
        self.assertIn('if (key === "lang") {', pet.PET_HTML)
        html = (Path(pet.__file__).with_name("pet_ui") / "pet.html").read_text(encoding="utf-8")
        self.assertNotIn("Language", html)   # 상태창 본문에는 언어 고르기를 두지 않는다


@unittest.skipUnless(shutil.which("node"), "node 필요")
class TranslateTest(unittest.TestCase):
    def test_korean_source_reads_in_english(self):
        got = run_text("en", ["확인할 일", "  오늘 3건 기록했어요.  ", "문서 2개", "문서 2 · 보관함 1", "되돌리기 · 11/11 15:50 3개",
                              "파일 정리: 문서 2건을 ~/Documents/정리됨/문서로 옮기고 이름을 바꿉니다.", "Settings, 연결할 항목 2개"])
        self.assertEqual(got, ["To review", "  3 logged today.  ", "Docs · 2", "Docs 2 · Holding 1", "Undo · 11/11 15:50 (3)",
                               "Tidy: move 2 in Docs to ~/Documents/정리됨/문서 and rename them.", "Settings, 2 to connect"])

    def test_what_the_user_wrote_is_left_alone(self):
        # 표에 없는 말, 모르는 이름이 낀 '개' 문장은 사용자가 쓴 글일 수 있다
        samples = ["회의록 정리 끝냄", "보고서 3개", "스케치 안 확정함"]
        self.assertEqual(run_text("en", samples), samples)

    def test_english_source_reads_in_korean_and_source_mode_changes_nothing(self):
        self.assertEqual(run_text("ko", ["Settings", "Turn on focus mode", "확인할 일", "Evening · 2"]),
                         ["설정", "집중 모드 켜기", "확인할 일", "저녁 · 2"])
        samples = ["Settings", "확인할 일"]
        self.assertEqual(run_text("source", samples), samples)


class HostTest(unittest.TestCase):
    def test_panel_takes_focus_the_same_way_in_every_edition(self):
        """P0-2(2026-11-29): mini도 상태창을 키 창으로 연다. 입력이 바로 먹고, 닫기는 window.blur 규칙 하나다.
        2026-12-09: ro를 눌러도 쓰던 앱을 비활성으로 만들지 않는다(그 앱의 떠 있는 창이 그대로 남는다)."""
        fn = SWIFT.split("private func bringPanelForward()")[1].split("\n    }\n")[0]
        self.assertNotIn("miniEdition", fn)
        self.assertNotIn("NSApp.activate(", fn)
        self.assertIn("panel.makeKeyAndOrderFront(nil)", fn)
        palette = SWIFT.split("@objc private func openPalette()")[1].split("\n    }\n")[0]
        self.assertNotIn("NSApp.activate(", palette)
        self.assertIn("panel = FloatingPetPanel(\n            contentRect: rect,\n            styleMask: [.borderless, .nonactivatingPanel],", SWIFT)   # 앱 활성화 없이 키 창이 되는 전제

    def test_open_at_login_only_inside_the_app_bundle(self):
        self.assertIn("import ServiceManagement", SWIFT)
        self.assertIn('if #available(macOS 13.0, *), Bundle.main.bundleURL.pathExtension == "app" {', SWIFT)
        self.assertIn("try SMAppService.mainApp.register()", SWIFT)

    def test_transparent_margin_lets_clicks_through_only_after_the_page_reports(self):
        fn = SWIFT.split("private func updateClickThrough()")[1].split("\n    }\n")[0]
        self.assertIn("guard hitReady, !isDragging, panel.isVisible else {", fn)   # 자리를 모르면 클릭을 버리지 않는다
        self.assertIn('notifyHost({ type: "hit"', pet.PET_HTML)


if __name__ == "__main__":
    unittest.main()
