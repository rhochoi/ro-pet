"""전체 기능 감사(2026-11-29) 결함 11건 회귀 테스트. 기준 origin/main da8de78에서는 모두 실패해야 한다.

결함 id는 감사 보고서의 것을 그대로 쓴다(P0-1 … P2-3). 합성 폴더·임시 홈만 쓰고 실제 open·Spotlight는 부르지 않는다.
"""
import os

os.environ.setdefault("RO_LANG", "source")
import gc
import io
import json
import re
import tempfile
import threading
import time
import unittest
import warnings
from pathlib import Path
from unittest import mock

from ro import clipboard, config, findui, fsguard, log, organize, pet

ROOT = Path(__file__).resolve().parents[1]
SWIFT = (ROOT / "ro" / "pet_mac.swift").read_text(encoding="utf-8")
PET_JS = (ROOT / "ro" / "pet_ui" / "pet.js").read_text(encoding="utf-8")


def _fn(src, head):
    """Swift 함수 본문(다음 4칸 들여쓴 닫는 괄호까지)."""
    return src.split(head)[1].split("\n    }\n")[0]


# ---------------- 묶음 1: 데이터·보안·동시성 ----------------
class Bundle1Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name).resolve()
        self.docs = base / "Documents"
        self.docs.mkdir()
        self.home = str(base / "state")

    def tearDown(self):
        self.tmp.cleanup()

    def test_P0_3_fid_table_is_lru_capped(self):
        sess = findui.FindSession(self.home, spotlight=False)
        fids = [sess._fid_for(self.docs / f"f{i}.txt", [self.docs]) for i in range(findui.FID_MAX + 20)]
        self.assertEqual(len(sess._fids), findui.FID_MAX)
        self.assertNotIn(fids[0], sess._fids)
        self.assertIn(fids[-1], sess._fids)

    def test_P1_1_copy_bundle_masks_identity_and_webhook_stub_is_dropped(self):
        """카드·주민번호가 복사 묶음에 평문으로 남지 않고, 스킴만 남은 [REDACTED] 링크는 저장하지 않는다(M7)."""
        (self.docs / "메모.txt").write_text("x", encoding="utf-8")
        config.update(self.home, find_roots=[str(self.docs)])
        sess = findui.FindSession(self.home, spotlight=False, opener=lambda a: True)
        card, rrn = "4111 1111 1111 1111", "900101-1234567"
        out = sess.copy_bundle([], notes=[f"카드 {card}", f"주민 {rrn}"])
        self.assertTrue(out["ok"])
        self.assertNotIn(card, out["text"])
        self.assertNotIn(rrn, out["text"])
        hook = "https://hooks.sla" + "ck.com/services/T0000/B0000/" + "X" * 24
        self.assertEqual(log.redact(hook), "https://[REDACTED]")
        self.assertEqual(clipboard._sanitize_text(hook), (None, "secret"))
        self.assertEqual(clipboard._sanitize_text("https://example.com/a")[1], None)  # 평범한 링크는 남긴다

    def test_P1_2_clear_and_push_are_serialized(self):
        """push가 읽고 쓰는 사이에 clear가 끼어들어도 지운 항목이 되살아나지 않는다."""
        home = Path(self.home)
        clipboard.push("옛 항목", home=home, require_enabled=False, now=1000.0)
        real_load = clipboard._load_raw
        cleared = threading.Event()

        def slow_load(h=config.HOME):
            items = real_load(h)
            if threading.current_thread() is pusher:
                threading.Thread(target=lambda: (clipboard.clear(home=home), cleared.set()), daemon=True).start()
                cleared.wait(0.3)   # 잠금이 있으면 clear는 push가 끝날 때까지 기다린다
            return items

        with mock.patch.object(clipboard, "_load_raw", side_effect=slow_load):
            pusher = threading.Thread(target=lambda: clipboard.push("새 항목", home=home, require_enabled=False, now=1001.0))
            pusher.start()
            pusher.join(5)
            self.assertTrue(cleared.wait(5))
        self.assertEqual(clipboard._load_raw(home), [])

    def test_P2_1_reserve_closes_scandir_on_collision(self):
        (self.docs / "Report.pdf").touch()
        with warnings.catch_warnings(record=True) as got:
            warnings.simplefilter("always", ResourceWarning)
            with self.assertRaises(FileExistsError):
                fsguard.reserve(self.docs / "report.pdf")
            gc.collect()
        self.assertEqual([w for w in got if issubclass(w.category, ResourceWarning)], [])


# ---------------- 묶음 2: 런타임·성능·정리 ----------------
class Bundle2Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name).resolve()
        self.ro = self.base / "ro"
        self.logs = self.base / "logs"
        self.dl = self.base / "Downloads"
        self.dl.mkdir()
        self.env = mock.patch.dict(os.environ, {"HOME": str(self.base)})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def _rt(self, edition="mini"):
        rt = pet.PetRuntime(home=str(self.ro), log_dir=str(self.logs), map_path=str(self.ro / "map.json"), edition=edition)
        rt.organize_root, rt.organize_dest = self.dl, self.base / "Sorted"
        return rt

    def _old(self, p, n=0):
        t = time.time() - 40 * 86400 - n
        os.utime(p, (t, t))

    def test_P0_1_mini_snapshot_shares_disk_state(self):
        log.append("note", "오늘 남긴 메모", log_dir=str(self.logs))
        rt = self._rt("mini")
        with mock.patch.object(pet.harden, "audit", return_value=(["권한 과다: 예시"], None)):
            snap = rt.snapshot()
        self.assertEqual(snap["counts"]["today_records"], 1)
        self.assertEqual([r["summary"] for r in snap["recent_logs"]], ["오늘 남긴 메모"])
        self.assertEqual(snap["audit_findings"], ["권한 과다: 예시"])
        self.assertTrue(snap["attention_items"])
        self.assertEqual((snap["timeline"], snap["project_names"], snap.get("pro")), ([], [], None))  # pro 전용만 비운다

    def test_P1_3_polling_hits_cache_until_files_change(self):
        for i in range(3):
            (self.dl / f"a{i}.pdf").write_bytes(b"x" * (i + 1))
        rt = self._rt("mini")
        rt.organize_scan()
        rt._io_cache.clear()   # scan이 채운 요약은 버리고 폴링만 센다
        with mock.patch.object(pet.organize, "folder_map", wraps=organize.folder_map) as fm, \
                mock.patch.object(rt.finder, "recent_files", wraps=rt.finder.recent_files) as rf:
            rt.snapshot()
            rt.snapshot()
            rt.snapshot()
            self.assertEqual((fm.call_count, rf.call_count), (1, 1))
            time.sleep(0.01)
            (self.dl / "new.pdf").write_bytes(b"new")   # 루트가 바뀌면 바로 다시 본다
            rt.snapshot()
            self.assertEqual(fm.call_count, 2)
            rt.organize_scan()                            # 정리안이 바뀌어도 바로 다시 본다
            rt.snapshot()
            self.assertEqual(fm.call_count, 3)

    def test_P1_4_tidy_moment_is_wired_and_missing_files_are_dropped(self):
        for i in range(11):
            p = self.dl / f"doc_{i}.pdf"
            p.write_bytes(b"PDF-" + str(i).encode())
            self._old(p, i)
        rt = self._rt("mini")
        pipe = io.StringIO()
        rt.attach_host(pipe)
        rt.learned_api({"op": "first_run", "on": True})
        rt.organize_scan()
        # 수락하면 정리 화면을 연다
        self.assertIn("tidy_ready", rt.nudge_handlers)
        with mock.patch.object(rt, "send_host", return_value=True) as sh:
            rt.nudge_handlers["tidy_ready"]({"count": 11}, False)
            sh.assert_called_with({"cmd": "open_scene", "scene": "tidy"})
        # 입력하다 멈추면(유휴 전환) 하루 한 번만 점검한다
        now = 1_800_000_000.0
        with mock.patch.object(rt, "check_tidy_moment", return_value=("quiet", None)) as chk:
            rt.on_host_line(json.dumps({"type": "idle", "seconds": 0.5, "t": now}))
            rt.on_host_line(json.dumps({"type": "idle", "seconds": 45, "t": now + 45}))
            rt.on_host_line(json.dumps({"type": "idle", "seconds": 0.5, "t": now + 60}))
            rt.on_host_line(json.dumps({"type": "idle", "seconds": 45, "t": now + 120}))
            self.assertEqual(chk.call_count, 1)
        # 사라진 파일은 정리 후보에서 빠지고, 하나도 못 치웠으면 0개가 아니라 다시 살펴보기를 안내한다
        for p in self.dl.glob("doc_*.pdf"):
            p.unlink()
        rt._io_cache.clear()
        s = rt.organize_summary()
        self.assertEqual((s["confident_count"], s["move_items"], s["quarantine_items"]), (0, [], []))
        out = rt.organize_apply_confident(approve=True)
        self.assertFalse(out["ok"])
        self.assertNotIn("0개", out["output"])
        self.assertIn("다시", out["output"])

    def test_P1_5_indexed_files_reads_the_real_index_path(self):
        idx = self.ro / "search-index" / "index.db"
        idx.parent.mkdir(parents=True)
        idx.write_bytes(b"")
        rt = self._rt("pro")
        with mock.patch("ro.findindex.Index") as Index:
            Index.return_value.__enter__.return_value.status.return_value = {"files": 7}
            self.assertEqual(rt.snapshot()["counts"]["indexed_files"], 7)
            rt.snapshot()
            self.assertEqual(Index.call_count, 1)   # 폴링마다 DB를 열지 않는다(_disk_state 캐시)


# ---------------- 묶음 3: 네이티브·UI·번역 ----------------
class Bundle3Test(unittest.TestCase):
    def test_P0_2_panel_forward_is_one_path(self):
        fn = _fn(SWIFT, "private func bringPanelForward()")
        self.assertNotIn("miniEdition", fn)
        self.assertNotIn("orderFrontRegardless", fn)
        self.assertIn("NSApp.activate(ignoringOtherApps: true)", fn)
        self.assertIn("panel.makeKeyAndOrderFront(nil)", fn)
        # ⌥R 메뉴와 바깥 클릭 닫기도 에디션과 상관없이 같다(닫기는 window.blur 규칙 하나)
        self.assertNotIn("if !miniEdition {\n            let paletteItem", SWIFT)
        self.assertNotIn("guard self.miniEdition, self.bubbleOpen", SWIFT)

    def test_P2_2_drag_scoot_waits_16pt_and_probe_only_on_user_toggle(self):
        watch = _fn(SWIFT, "private func setupPointerWatch()")
        self.assertIn("externalMouseDownPoint", watch)
        self.assertRegex(watch, r"hypot\([^)]*\)\s*>=\s*16")
        cmd = _fn(SWIFT, "private func handleProCommand(")
        self.assertIn('cmd["probe"] as? Bool', cmd)
        watching = _fn(SWIFT, "private func setClipboardWatching(")
        self.assertRegex(watching, r"if probe \{[^\n]*\n\s*pasteboardGate\.armInitialProbe\(\)")
        # 서버: 사용자가 스위치를 켤 때만 probe=true, 시작할 때 복원은 false
        rt = pet.PetRuntime(home=tempfile.mkdtemp(), log_dir=tempfile.mkdtemp(), edition="mini")
        with mock.patch.object(rt, "send_host", return_value=True) as sh:
            rt.sync_clipboard_host()
            self.assertIs(sh.call_args[0][0]["probe"], False)
            rt.clipboard_api({"op": "toggle", "on": True})
            self.assertEqual(sh.call_args[0][0], {"cmd": "clipboard", "on": True, "probe": True})

    def test_P2_3_missing_strings_translate(self):
        from tests.test_pet_i18n import run_text
        self.assertEqual(run_text("ko", ["Space cleanup candidates"]), ["용량 정리 후보"])
        got = run_text("en", ["받은 출처 'example.com'", "사진 내용: 고양이 · 강아지", "이때 같이 본 파일",
                               "IMG_0001.jpg 와 비슷함"])
        self.assertEqual(got, ["Downloaded from 'example.com'", "Photo content: 고양이 · 강아지",
                               "Viewed around the same time", "Similar to IMG_0001.jpg"])


if __name__ == "__main__":
    unittest.main()
