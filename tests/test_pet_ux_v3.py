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
import re
import shutil
import subprocess
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

os.environ.setdefault("RO_LANG", "source")

from ro import cli, config, organize, pet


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
            cli.main(["pet"])
            self.assertIs(m_launch.call_args.kwargs["wander"], True)
            self.assertIs(m_launch.call_args.kwargs["no_kill"], False)
            cli.main(["pet", "--no-wander", "--no-kill"])
            self.assertIs(m_launch.call_args.kwargs["wander"], False)
            self.assertIs(m_launch.call_args.kwargs["no_kill"], True)

    def test_pet_right_click_menu_has_four_focused_items_and_wide_resize_bridge(self) -> None:
        swift = PET_SWIFT.read_text(encoding="utf-8")
        self.assertIn("private func buildPetContextMenu()", swift)
        block = swift[swift.index("private func buildPetContextMenu()"):swift.index("@objc private func toggleFocusFromMenu()")]
        for item in ('"Open panel"', '"Close panel"', '"Send to menu bar"', '"Stop walking"', '"Walk again"', '"Turn on focus mode"', '"Quit ro pet"'):
            self.assertIn(item, block)
        # 언어(EN / KO)는 이 메뉴에도 있다. 선택은 설정 메뉴와 같은 selectLook 길로 저장한다
        self.assertIn('L("Language")', block)
        self.assertIn('representedObject = ["lang", value]', block)
        for ko in ("열어보기", "메뉴 막대에 올려두기", "걷기 멈추기", "다시 걷기", "방해 금지 켜기", "방해 금지 끄기", "ro 종료"):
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


class UxV3MapAndTidyHttpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base_dir = Path(self.tmp.name).resolve()
        self.home_patch = mock.patch.dict(os.environ, {"HOME": str(self.base_dir)})
        self.home_patch.start()

        self.docs = self.base_dir / "Documents"
        self.dl = self.base_dir / "Downloads"
        self.sorted_dest = self.docs / "정리됨"
        self.docs.mkdir(parents=True)
        self.dl.mkdir(parents=True)

        # 검색용 파일(같은 가족 판본 형제 파일 + 민감 토큰 포함)
        p_v1 = self.docs / "견적서 1.pdf"
        p_v2 = self.docs / "견적서 최종.pdf"
        p_v1.write_text("Acme 견적 초안 500만원", encoding="utf-8")
        p_v2.write_text("Acme 최종 합계 · 키 ghp_1234567890abcdefghijklmnopqrstuv", encoding="utf-8")
        os.utime(p_v1, (100, 100))
        os.utime(p_v2, (200, 200))

        # 다운로드 정리용 파일: 확실한 이동 1개 + 확실한 풀린 압축 1개 + 헷갈리는 미분류(review=True) 1개
        (self.dl / "photo.png").write_text("IMGDATA", encoding="utf-8")
        with zipfile.ZipFile(self.dl / "photo.zip", "w") as zf:
            zf.writestr("photo.png", "IMGDATA")
        (self.dl / "unknown_weird.xyz").write_text("leave me alone", encoding="utf-8")
        for idx, p in enumerate(sorted(self.dl.iterdir())):
            os.utime(p, (10 + idx, 10 + idx))

        self.ro_home = self.base_dir / ".ro"
        self.rt = pet.PetRuntime(
            home=str(self.ro_home),
            log_dir=str(self.ro_home / "log"),
            map_path=str(self.ro_home / "map.json"),
        )
        config.update(str(self.ro_home), find_roots=[str(self.docs)])
        self.rt.finder.spotlight = False
        self.opened: list[list[str]] = []
        self.rt.finder.opener = lambda args: self.opened.append(args) or True
        self.rt.organize_root = self.dl
        self.rt.organize_dest = self.sorted_dest

        self.server = pet.start_server(self.rt)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.home_patch.stop()
        self.tmp.cleanup()

    def get_state(self) -> dict:
        req = Request(f"{self.url}/api/state", headers={"X-Ro-Token": self.rt.token})
        return json.loads(urlopen(req, timeout=5).read())

    def post(self, path: str, body: dict) -> dict:
        req = Request(
            f"{self.url}{path}",
            data=json.dumps(body).encode("utf-8"),
            headers={"X-Ro-Token": self.rt.token, "Content-Type": "application/json"},
            method="POST",
        )
        return json.loads(urlopen(req, timeout=5).read())

    def post_expect_error(self, path: str, body: dict) -> tuple[int, dict]:
        req = Request(
            f"{self.url}{path}",
            data=json.dumps(body).encode("utf-8"),
            headers={"X-Ro-Token": self.rt.token, "Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(HTTPError) as ctx:
            urlopen(req, timeout=5)
        return ctx.exception.code, json.loads(ctx.exception.read())

    def test_wide_context_search_siblings_and_redacted_copy_without_focus_steal(self) -> None:
        st = self.get_state()
        self.assertGreaterEqual(len(st["recent_files"]), 2)
        self.assertNotIn(str(self.base_dir), json.dumps(st["recent_files"], ensure_ascii=False))

        r = self.post("/api/find", {"question": "견적서", "wide": True})
        self.assertTrue(r["ok"])
        top = r["items"][0]
        self.assertEqual(top["name"], "견적서 최종.pdf")
        self.assertEqual(top["facet"], "doc")
        self.assertIn("modified", top)
        # 같은 가족의 견적서 1.pdf가 형제 파일로 묶이고 번호만으로 열 수 있다
        sib_names = [s["name"] for s in top.get("siblings", [])]
        self.assertIn("견적서 1.pdf", sib_names)
        sib_rank = top["siblings"][0]["rank"]
        self.assertTrue(self.post("/api/find/open", {"rank": sib_rank})["ok"])
        self.assertEqual(len(self.opened), 1)

        # 다중 복사(/api/find/copy): 비밀 토큰을 마스킹하고 외부 앱을 절대 열지 않는다
        self.opened.clear()
        copied = self.post("/api/find/copy", {"ranks": [top["rank"]], "notes": ["내 메모 sk-1234567890abcdefghijklmnop"]})
        self.assertTrue(copied["ok"])
        self.assertEqual(copied["count"], 2)
        self.assertNotIn("ghp_1234567890", copied["text"])
        self.assertNotIn("sk-1234567890", copied["text"])
        self.assertEqual(self.opened, [])

        code, err = self.post_expect_error("/api/find/copy", {"ranks": "not-a-list"})
        self.assertEqual(code, 400)
        self.assertFalse(err["ok"])

    def test_confident_tidy_leaves_ambiguous_files_untouched_and_supports_one_click_undo(self) -> None:
        # 1. 읽기 전용 자동 미리보기 준비: 아무 파일도 아직 움직이지 않는다
        auto = self.post("/api/organize/auto", {"force": True})
        self.assertTrue(auto["ok"])
        org = auto["organize"]
        self.assertEqual(org["confident_count"], 2)  # photo.png(이동) + photo.zip(보관함)
        self.assertEqual(org["review"], 1)           # unknown_weird.xyz는 건드리지 않음
        self.assertNotIn(str(self.base_dir), json.dumps(org, ensure_ascii=False))
        self.assertTrue((self.dl / "photo.png").exists())
        self.assertTrue((self.dl / "photo.zip").exists())
        self.assertTrue((self.dl / "unknown_weird.xyz").exists())

        # approve=True 없이는 거절
        code, _ = self.post_expect_error("/api/organize/apply_confident", {"approve": False})
        self.assertEqual(code, 400)

        # 2. 1클릭 정리 실행: 확실한 2개만 치우고, 헷갈리는 파일은 다운로드 폴더에 그대로 둔다
        applied = self.post("/api/organize/apply_confident", {"approve": True})
        self.assertTrue(applied["ok"], applied)
        self.assertEqual(applied["done"], 2)
        self.assertFalse((self.dl / "photo.png").exists())
        self.assertFalse((self.dl / "photo.zip").exists())
        self.assertTrue((self.dl / "unknown_weird.xyz").exists())
        self.assertIsNotNone(applied["organize"]["undo"])

        # 3. 1클릭 원래대로 되돌리기: 이동 + 보관함 격리 모두 제자리로 복원
        undone = self.post("/api/organize/undo_direct", {"approve": True})
        self.assertTrue(undone["ok"], undone)
        self.assertTrue((self.dl / "photo.png").exists())
        self.assertTrue((self.dl / "photo.zip").exists())
        self.assertTrue((self.dl / "unknown_weird.xyz").exists())

    def test_two_second_press_and_hold_microboundary_purges_only_old_holding_batches(self) -> None:
        # 먼저 압축 파일을 임시 보관함으로 치운다
        self.post("/api/organize/auto", {"force": True})
        q_ids = [it["id"] for it in self.rt.organize_summary()["quarantine_items"]]
        self.assertEqual(len(q_ids), 1)
        self.assertTrue(self.post("/api/organize/apply_confident", {"ids": q_ids, "approve": True})["ok"])

        # 방금 넣은 배치(<7일)는 2초를 눌러도 비워지지 않고 400(none_due)을 돌려준다
        due0 = self.rt.organize_summary()["holding_due"]
        self.assertEqual(due0["batches"], 0)
        code_none, err_none = self.post_expect_error("/api/organize/purge_holding", {"approve": True, "hold_ms": 2300})
        self.assertEqual(code_none, 400)
        self.assertEqual(err_none["reason"], "none_due")

        # 배치를 8일 전 시각으로 바꾼 뒤: 2초 미만 누름은 서버가 400(hold_short)으로 거부한다
        journal_path = self.ro_home / "cleanup" / "journal.jsonl"
        rows = [json.loads(line) for line in journal_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        held_file = Path(rows[0]["dst"])
        self.assertTrue(held_file.is_file())
        eight_days_ago_ts = time.strftime("%Y-%m-%dT%H:%M:%S+0900", time.localtime(time.time() - 8 * 86400))
        for row in rows:
            row["ts"] = eight_days_ago_ts
        journal_path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")

        due1 = self.rt.organize_summary()["holding_due"]
        self.assertEqual((due1["batches"], due1["files"]), (1, 1))

        code_short, err_short = self.post_expect_error(
            "/api/organize/purge_holding", {"approve": True, "hold_ms": 1450}
        )
        self.assertEqual(code_short, 400)
        self.assertEqual(err_short["reason"], "hold_short")
        self.assertTrue(held_file.is_file())

        # 정확히 2초 이상 누르면 비로소 7일 지난 배치만 비워진다
        purged = self.post("/api/organize/purge_holding", {"approve": True, "hold_ms": 2100})
        self.assertTrue(purged["ok"], purged)
        self.assertEqual(purged["purged"], 1)
        self.assertFalse(held_file.exists())


if __name__ == "__main__":
    unittest.main()
