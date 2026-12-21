"""UX v3 통합 회귀 검사:
- 문진표 기본 정지(wander=False) · 4항목 우클릭 메뉴
- 상단 탭·3열 통계·의도 되묻기·AI 연결/인수인계 제거
- 단일 입력창 결정성(Enter=메모, ↓=후보) · 388↔660 제자리 맥락 지도 · 비밀 마스킹 다중 복사(외부 앱 비전환)
- 다운로드 확실한 항목 1클릭 정리·되돌리기(헷갈리는 파일 현상 유지) · 2초 꾹 누르기 비우기 마이크로바운더리
- 토스식 다정한 한국어 카피라이팅 & i18n 양방향 무결성
"""
from __future__ import annotations

import inspect
import json
import os
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

os.environ.setdefault("RO_LANG", "source")

from ro import __main__ as ro_main, config, pet


ROOT = Path(__file__).resolve().parents[1]
PET_HTML = ROOT / "ro" / "pet_ui" / "pet.html"
PET_JS = ROOT / "ro" / "pet_ui" / "pet.js"
PET_I18N = ROOT / "ro" / "pet_ui" / "i18n.js"
PET_SWIFT = ROOT / "ro" / "pet_mac.swift"


class UxV3ArchitectureAndIdleTests(unittest.TestCase):
    def test_walking_is_the_default_and_cli_can_turn_it_off(self) -> None:
        # 2026-12-01 사용자 결정: 펫이 제품이라 걷기가 기본이다(예전 "제자리 문진" 기본값을 뒤집는다)
        sig = inspect.signature(pet.launch)
        self.assertIs(sig.parameters["wander"].default, True)

        swift = PET_SWIFT.read_text(encoding="utf-8")
        self.assertIn("var wanderArg = true", swift)
        self.assertIn('args[i] == "--no-wander"', swift)
        # 인자 루프는 분기마다 i를 올려야 한다. 빠지면 호스트가 무한 루프로 CPU를 100% 쓴다(2026-12-02 사고)
        self.assertRegex(swift, r'args\[i\] == "--no-wander" \{\s*wanderArg = false\s*i \+= 1')
        self.assertIn('"ro.wander.v2"', swift)        # 옛 저장값(꺼짐)을 버리고 새 키를 쓴다

        with mock.patch.object(pet, "launch", return_value=0) as m_launch:
            ro_main.main(["pet"])
            self.assertIs(m_launch.call_args.kwargs["wander"], True)
            self.assertIs(m_launch.call_args.kwargs["no_kill"], False)
            ro_main.main(["pet", "--no-wander", "--no-kill"])
            self.assertIs(m_launch.call_args.kwargs["wander"], False)
            self.assertIs(m_launch.call_args.kwargs["no_kill"], True)

    def test_pet_right_click_menu_has_four_focused_items_and_wide_resize_bridge(self) -> None:
        swift = PET_SWIFT.read_text(encoding="utf-8")
        self.assertIn("private func buildPetContextMenu()", swift)
        block = swift[swift.index("private func buildPetContextMenu()"):swift.index("// 메뉴 첫 줄: 이름과 지금 CPU")]
        for item in ('"Open panel"', '"Close panel"', '"Send to menu bar"', '"Stop walking"', '"Walk again"', '"Wardrobe…"', '"Quit ro"'):
            self.assertIn(item, block)
        # 언어(EN / KO)는 이 메뉴에도 있다. 선택은 설정 메뉴와 같은 selectLook 길로 저장한다
        self.assertIn('L("Language")', block)
        self.assertIn('representedObject = ["lang", value]', block)
        for ko in ("열어보기", "메뉴 막대에 올려두기", "걷기 멈추기", "다시 걷기", "ro 종료"):
            self.assertIn(ko, swift)
        self.assertIn('} else if type == "panelWidth" {', swift)
        self.assertIn("min(660, vf.width - edgeMargin * 2)", swift)

    def test_v2_bureaucracy_handoff_and_connect_ui_are_completely_removed(self) -> None:
        html = PET_HTML.read_text(encoding="utf-8")
        js = PET_JS.read_text(encoding="utf-8")
        for removed in (
            'id="connWin"',
            'id="slashPop"',
            'id="sendCard"',
            'id="palette"',
            'id="tabBtnTimeline"',
            'id="tabBtnOrganize"',
            'id="orgScanBtn"',
            'class="nav-tabs"',
            'class="metrics-box"',
            "relayPlan",
            "/이어가기",
            "/갈아타기",
            "/연결",
        ):
            self.assertNotIn(removed, html)
            self.assertNotIn(removed, js)



if __name__ == "__main__":
    unittest.main()
