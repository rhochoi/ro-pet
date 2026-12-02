"""2026-11-25 2차 감사: 고친 덩어리를 하나씩 되돌렸을 때 아무 시험도 실패하지 않던 것(놓친 변이)을 잡는다."""
import ast
import contextlib
import importlib.util
import io
import json
import os
import tempfile
import time
import unittest
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from unittest import mock

from ro import (activity, cards, cli, engines, find, findeval, findsignals, handoff, harden, journal, log, organize, pet,
                prowatch, scenarios, staging)

ROOT = Path(pet.__file__).parent
OLD = (1_700_000_000,) * 2


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name).resolve()
        self.ro, self.dl, self.logs = self.home / ".ro", self.home / "Downloads", str(self.home / "logs")
        self.dl.mkdir()
        p = mock.patch("pathlib.Path.home", return_value=self.home)
        p.start()
        self.addCleanup(p.stop)

    def put(self, name, text="x", when=OLD):
        f = self.dl / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        os.utime(f, when)
        return f

    def out(self, fn, *a, **k):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                fn(*a, **k)
            except SystemExit:
                pass
        return buf.getvalue()

    def runtime(self):
        rt = pet.PetRuntime(home=str(self.ro), log_dir=self.logs, edition="pro")
        rt.organize_root, rt.organize_dest = self.dl, self.home / "Documents" / "정리됨"
        return rt


class CliTest(Base):
    def test_status_is_the_default_action(self):
        with mock.patch.object(findsignals, "enabled", return_value=False), mock.patch.object(findsignals, "_events", return_value=[]):
            self.assertIn("검색 신호: 꺼짐", self.out(cli.main, ["find-signals"]))
        with mock.patch("ro.config.HOME", str(self.ro)):
            self.assertIn("색인 파일", self.out(cli.main, ["find-index"]))

    def _find(self, *flags):
        res = {"parsed": {}, "relaxed": [], "notes": ["지원 범위: 형식", "후보 3개 중 1개 본문 확인(…)"],
               "results": [{"path": self.dl / "a.txt", "reasons": ["까닭\x1b[31m"], "flags": [], "snippet": "조각\x1b[2J"}]}
        with mock.patch.object(find, "search", return_value=res), mock.patch.object(findsignals, "enabled", return_value=False):
            return self.out(cli.main, ["find", "x", *flags])

    def test_find_prints_no_control_characters_and_stays_short(self):
        short, long = self._find(), self._find("--verbose")
        self.assertNotIn("\x1b", short)
        self.assertNotIn("지원 범위", short)
        self.assertIn("못 본 파일 2개", short)
        self.assertIn("지원 범위", long)

    def test_find_works_even_if_past_picks_cannot_be_read(self):
        a, b = self.put("견적서.txt"), self.put("가/견적서.txt")
        with mock.patch.dict(os.environ, {"RO_EDITION": "pro"}), mock.patch.object(findsignals, "prior", side_effect=PermissionError):
            rows = find.search("견적서", roots=[self.dl], spotlight=False, body=False, home=self.ro)["results"]
        self.assertEqual({r["path"] for r in rows}, {a, b})

    def test_empty_eval_set_is_said(self):
        with mock.patch.object(findeval, "gen", return_value=[]):
            self.assertIn("만들 파일이 없습니다", self.out(cli.main, ["find-eval", "gen"]))

    def test_audit_points_to_fix_only_for_permissions(self):
        for f, want in ((["권한 과다 0o644: /x"], True), (["손상된 줄 1개: /x"], False)):
            with mock.patch.object(harden, "audit", return_value=(f, [])), mock.patch.object(log, "append"):
                self.assertEqual("ro audit --fix" in self.out(cli.main, ["audit"]), want)

    def test_eval_is_grouped_by_principle(self):
        with mock.patch.object(harden, "evaluate", return_value=[("비밀 마스킹", True), ("기기 밖으로", False)]), mock.patch.object(log, "append"):
            text = self.out(cli.main, ["eval"])
        self.assertIn("[원칙 2", text)
        self.assertIn("1/2 통과", text)

    def test_pet_status_never_recovers(self):
        with mock.patch.object(pet, "PetRuntime") as rt:
            rt.return_value.snapshot.return_value = {}
            self.out(cli.main, ["pet", "--status"])
        self.assertIs(rt.call_args.kwargs.get("recover"), False)

    def test_help_does_not_name_other_products(self):
        self.assertNotIn("코덱스 펫", self.out(cli.main, ["--help"]))

    def test_cards_commands_print_sentences(self):
        with mock.patch.object(cards, "_is_pro", return_value=True), mock.patch.object(cards, "_under_home", lambda p, *a, **k: p), \
                mock.patch.object(cards, "scan", return_value={"files": 2}), mock.patch.object(cards, "periodic", return_value={"skipped": "배터리"}):
            self.assertIn("파일 2개", self.out(cards.main, ["scan"]))
            self.assertIn("이번에는 건너뜀(배터리)", self.out(cards.main, ["periodic"]))

    def test_handoff_cli_shows_tilde_paths(self):
        plan = {"ok": True, "src": "claude", "dst": "codex", "session": "abcdefgh", "updated": "t", "cwd": str(self.home / "proj"),
                "counts": dict.fromkeys(("todos", "requests", "files", "commands", "artifacts"), 0), "doc": "", "masked": False, "notes": []}
        with mock.patch.object(handoff, "choose", return_value=("claude", "codex", [])), mock.patch.object(handoff, "build", return_value=plan):
            self.assertIn("~/proj", self.out(handoff.cli))
        row = {"id": "abcdefgh", "updated": "t", "title": "x", "cwd": str(self.home / "proj")}
        with mock.patch.object(handoff, "sessions", return_value=[row]):
            self.assertIn("(~/proj)", self.out(handoff.cli, list_only=True))


class ActivityTest(Base):
    def test_unknown_window_kind_is_the_default(self):
        self.assertIn('set m to "unknown"', Path(activity.__file__).read_text(encoding="utf-8"))

    def test_looking_at_status_forgets_old_days(self):
        with mock.patch.object(engines, "HOME", str(self.home)):
            d = self.ro / "activity"
            d.mkdir(parents=True)
            old = d / (time.strftime("%Y-%m-%d", time.localtime(time.time() - 9 * 86400)) + ".jsonl")
            old.write_text("{}\n")
            self.out(activity.cli, "status")
            self.assertFalse(old.exists())
            self.assertIn("펫이 떠 있을 때", self.out(activity.cli, "off"))


class HandoffTest(Base):
    SECRET = "900101-1234567"

    def _doc(self, **over):
        st = {**handoff._blank(), "users": ["목표"], "ai": ["답"], "lines": 3, "goal": "목표", **over}
        f = self.home / "s.jsonl"
        f.write_text("x")
        with mock.patch.object(handoff, "find_session", return_value=f), mock.patch.object(handoff, "parse", return_value=st), \
                mock.patch.object(handoff, "workspace", return_value=None), mock.patch.object(activity, "section", return_value=[]), \
                mock.patch.object(engines, "rules_state", return_value=None):
            return handoff.build("claude", "codex")["doc"]

    def test_every_section_masks_before_cutting(self):
        def edge(n):   # 자르는 자리가 주민번호 한가운데
            return "가" * (n - 8) + " " + self.SECRET
        art = self.home / "a.md"
        art.write_text(edge(2500))
        cases = {"할 일": {"todos": [["pending", edge(200)]]}, "계획": {"plan": edge(1500)}, "목표": {"goal": edge(1200)},
                 "요청": {"users": ["목표", edge(500)]}, "응답": {"ai": [edge(2000)]}, "명령": {"commands": [edge(200)]},
                 "산출물": {"artifacts": [art]}}
        for name, over in cases.items():
            doc = self._doc(**over)
            self.assertNotIn("900101", doc, name)


class GuardTest(unittest.TestCase):
    def test_remaining_shapes(self):
        spec = importlib.util.spec_from_file_location("g", ROOT / "hooks" / "ro_guard.py")
        g = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(g)
        for c in ("rm -rf /Users/a/build", "rm -rf /Users/a/dist", "git clean --force -d", 'find ~ -exec sh -c "rm {}" ;',
                  "chmod -R 0777 .", "chmod -R +rwx ."):
            self.assertTrue(g._scan(c), c)
        for c in ("git clean -nfd", "git clean --force --dry-run", "rm -rf /Users/a/node_modules", "rm -rf /tmp/x",
                  'find ~ -exec sh -c "echo {}" ;', "chmod -R 755 ."):
            self.assertFalse(g._scan(c), c)


class JournalTest(Base):
    def test_viewing_a_dead_batch_keeps_its_placeholder(self):
        self.put("a")
        b = journal.Batch("t", [self.dl], self.ro).__enter__()
        journal._write(self.ro, {"batch": b.id, "seq": 1, "op": "move", "src": str(self.dl / "a"), "dst": str(self.dl / "b"), "state": "intent"})
        (self.dl / "b").touch()
        journal._ACTIVE.discard(b.id)   # 죽은 배치
        journal.live(self.ro), journal.moves(b.id, self.ro)
        self.assertTrue((self.dl / "b").exists())
        journal.recover(self.ro)        # 되돌릴 때는 치운다
        self.assertFalse((self.dl / "b").exists())

    def test_half_undone_batch_can_be_finished_later(self):
        for n in ("a", "b"):
            self.put(n, n)
        box = self.dl / "box"
        with journal.Batch("t", [self.dl], self.ro) as b:
            b.mkdir(box)
            b.move(self.dl / "a", box / "a")
            b.move(self.dl / "b", box / "b")
        (self.dl / "a").write_text("막음")
        _, n, skipped = journal.undo(b.id, self.ro)
        self.assertEqual((n, len(skipped)), (1, 2))   # b만 돌아오고, a와 안 빈 폴더는 남음
        (self.dl / "a").unlink()
        _, n, skipped = journal.undo(b.id, self.ro)
        self.assertEqual(((self.dl / "a").read_text(), (self.dl / "b").read_text(), box.exists(), skipped), ("a", "b", False, []))

    def test_undo_retry_tolerates_already_removed_folder(self):
        self.put("a", "a")
        box = self.dl / "box"
        with journal.Batch("t", [self.dl], self.ro) as b:
            b.mkdir(box)
            b.move(self.dl / "a", box / "a")
        os.rename(box / "a", self.dl / "a")   # 사용자가 손으로 돌려놓고 폴더도 지움
        box.rmdir()
        self.assertEqual(journal.undo(b.id, self.ro)[2], [])

    def test_purged_batch_is_closed(self):
        with journal.Batch("t", [self.dl], self.ro) as b:
            pass
        journal.mark_purged(b.id, self.ro)
        v = journal.batches(self.ro)[b.id]
        self.assertTrue(v["purged"] and v["undone"])


class OrganizeTest(Base):
    def test_compact_month(self):
        import datetime
        day, why = organize.pick_date(Path("202611 정산.txt"), os.stat(__file__), "문서", today=datetime.date(2026, 11, 25))
        self.assertEqual((day.isoformat(), why), ("2026-11-01", "이름(월)"))

    def test_apply_undo_and_purge_wait_for_each_other(self):
        from ro import fsutil
        calls = []
        real = fsutil.locked
        with mock.patch.object(organize.fsutil, "locked", lambda p: calls.append(Path(p).name) or real(p)):
            for fn, a in ((organize.apply, (["x"],)), (organize.undo, ()), (organize.purge, ([],))):
                calls.clear()
                with contextlib.suppress(ValueError):
                    fn(*a, home=self.ro)
                self.assertIn("apply.lock", calls, fn.__name__)

    def _card_batch(self):
        f = self.put("a.dmg")
        st = staging.Stage(self.ro, self.logs, runner=lambda *a, **k: None)
        cid = st.open("x", "x", [staging.item("quarantine", f, 0.95, "x")], [self.dl], "t")
        return f, st.apply(cid, [1], approve=True)["batch"], st, cid

    def test_trash_names_card_batches_and_closes_them_when_emptied(self):
        _, b, _, _ = self._card_batch()
        self.assertIn("(확인 카드)", self.out(organize.trash_cli, home=self.ro, log_dir=self.logs))
        organize.purge(organize.trash_batches(self.ro), self.ro, self.logs)
        self.assertTrue(journal.batches(self.ro)[b]["undone"])

    def test_names_are_printable_everywhere(self):
        bad = "a\x1b[31m.txt"
        it = {"id": "1", "path": f"/x/{bad}", "dest": f"/y/{bad}", "size": 1, "category": "재무", "review": False, "edited": False,
              "confidence": 1, "reasons": [bad], "tags": [], "action": "keep", "kind": "important"}
        self.assertNotIn("\x1b", organize.show({"items": [it], "dest_root": "/y"}))
        with mock.patch.object(organize, "apply", return_value=("b", [{**it, "action": "move"}], [])):
            self.assertNotIn("\x1b", self.out(organize.main, ["apply", "1"]))

    def test_pet_offers_undo_for_card_batches_next_to_a_plan(self):
        f, b, _, _ = self._card_batch()
        self.put("메모.txt")
        rt = self.runtime()
        rt.organize_scan()
        self.assertEqual(rt.organize_summary()["undo"]["batch"], b)

    def test_card_stays_undoable_when_undo_was_blocked(self):
        f, _, st, cid = self._card_batch()
        f.write_text("막음")
        self.assertEqual(st.undo(cid)["files"], 1)   # 원래 자리에 무언가 있음(막은 파일)
        f.unlink()
        self.assertEqual(st.undo(cid)["restored"] >= 1, True)
        self.assertEqual(f.read_text(), "x")


class ProTest(Base):
    def test_all_nudges_go_through_the_screen_language(self):
        tree = ast.parse(Path(prowatch.__file__).read_text(encoding="utf-8"))
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "nudge"]
        self.assertEqual(len(calls), 8)
        for c in calls:
            for arg in c.args[1:3]:
                self.assertEqual(getattr(getattr(arg, "func", None), "attr", ""), "_say", ast.unparse(arg)[:80])

    def test_off_label_follows_default_language(self):
        rt = self.runtime()
        sent = []
        rt.send_host = lambda m: sent.append(m) or True
        for lang, want in (("en", "Turn off this type"), ("ko", "이 유형 끄기")):
            with mock.patch.dict(os.environ, {"RO_LANG": lang}), mock.patch.object(rt.tact, "decide", return_value=("level2", "")):
                rt.nudge("disk_low", "fact", "verb")
            self.assertEqual(sent[-1]["off"], want)

    def _pick_all(self, rt):
        view = rt.pro.stage.view(rt.pro.show)
        return rt.pro.stage.apply(rt.pro.show, [i["id"] for i in view["items"]], approve=True)

    def test_duplicate_card_needs_the_copy_to_keep(self):
        a, b = self.put("원본.bin", "같음", (1_600_000_000,) * 2), self.put("사본.bin", "같음")
        rt = self.runtime()
        rt.pro._on_duplicate({"items": scenarios.duplicate_downloads(self.dl)})
        a.unlink()
        res = self._pick_all(rt)
        self.assertEqual((res["moved"], b.exists()), ([], True))

    def test_archive_card_needs_the_unpacked_files(self):
        with zipfile.ZipFile(self.dl / "묶음파일.zip", "w") as zf:
            zf.writestr("a.txt", "A")
        os.utime(self.dl / "묶음파일.zip", OLD)
        inner = self.put("묶음파일/a.txt", "A")
        rt = self.runtime()
        rt.pro._on_archive(scenarios.unpacked_archives(self.dl)[0])
        inner.unlink()
        self.assertEqual(self._pick_all(rt)["moved"], [])
        self.assertTrue((self.dl / "묶음파일.zip").exists())

    def test_organize_card_needs_the_copy_to_keep(self):
        a, b = self.put("원본.bin", "같음", (1_600_000_000,) * 2), self.put("사본.bin", "같음")
        rt = self.runtime()
        rt.pro.show = rt.pro._build_organize_card()
        a.unlink()
        items = rt.pro.stage.cards[rt.pro.show]["items"]
        q = [i["id"] for i in items if i["op"] == "quarantine"]
        self.assertTrue(q)
        self.assertEqual(rt.pro.stage.apply(rt.pro.show, q, approve=True)["moved"], [])
        self.assertTrue(b.exists())

    def test_organize_card_works_without_a_documents_folder(self):
        # ~/Documents가 없는 Mac: 카드만 열면 아무 폴더도 안 만들고, 승인하면 옮기고, 되돌리면 제자리
        f = self.put("메모.txt")
        rt = self.runtime()
        rt.pro.show = rt.pro._build_organize_card()
        self.assertFalse((self.home / "Documents").exists())
        r = rt.pro.api({"op": "apply", "id": rt.pro.show, "picks": [1], "approve": True})
        self.assertEqual((r["ok"], r["moved"], f.exists()), (True, 1, False))
        self.assertTrue(rt.pro.api({"op": "undo", "id": rt.pro.show})["ok"])
        self.assertTrue(f.exists())
        with mock.patch.object(rt.pro.stage, "apply", side_effect=journal.JournalError("x")):   # 저널 거절도 500이 아니라 이유로
            self.assertEqual(rt.pro.api({"op": "apply", "id": "x"})["error"], "x")

    def test_background_duplicates_skip_secret_names(self):
        self.put("vault.kdbx", "같음", (1_600_000_000,) * 2), self.put("사본.bin", "같음")
        self.assertEqual(scenarios.duplicate_downloads(self.dl), [])

    def test_installer_scan_survives_vanishing_files(self):
        class Gone:
            name, path = "a.dmg", str(self.dl / "a.dmg")

            def stat(self, **k):
                raise FileNotFoundError
        with mock.patch.object(scenarios.os, "scandir", lambda p: [Gone()]):
            self.assertEqual(scenarios.installed_installers(self.dl, app_dirs=()), [])


class ServerTest(Base):
    def test_too_large_body_is_called_that(self):
        rt = pet.PetRuntime(home=str(self.ro), log_dir=self.logs, edition="mini")
        s = pet.start_server(rt)
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{s.server_address[1]}/api/prefs", data=b"x" * 40000,
                                         headers={"X-Ro-Token": rt.token})
            try:
                urllib.request.urlopen(req, timeout=10)
                self.fail("거절하지 않음")
            except urllib.error.HTTPError as e:
                self.assertEqual(e.code, 413)
            except (urllib.error.URLError, ConnectionError):
                pass   # 본문을 다 보내기 전에 끊겨도 거절이다
        finally:
            s.shutdown()
            s.server_close()

    def test_names_on_every_surface(self):
        html, js, swift = ((ROOT / f).read_text(encoding="utf-8") for f in ("pet_ui/pet.html", "pet_ui/pet.js", "pet_mac.swift"))
        self.assertIn('<h1 class="sr-only">ro</h1>', html)
        self.assertNotIn('"ro.bot"', swift)


class LogTest(Base):
    def test_append_masks_identity_numbers_in_summary_and_data(self):
        e = log.append("note", "주민 900101-1234567", {"x": ["카드 4111-1111-1111-1111"]}, log_dir=self.logs)
        self.assertNotIn("900101", json.dumps(e))
        self.assertNotIn("4111", json.dumps(e))

    def test_connect_fills_null_event_lists(self):
        with mock.patch.object(engines, "HOME", str(self.home)):
            f = self.home / ".claude" / "settings.json"
            f.parent.mkdir()
            f.write_text('{"hooks": {"SessionStart": null, "PreToolUse": null}}')
            (self.home / "Apps" / "Claude.app").mkdir(parents=True)
            kw = {"which": lambda c: None, "app_dirs": (str(self.home / "Apps"),)}
            self.assertTrue(engines.connect_apply(engines.connect_plan(**kw)["id"], **kw)["ok"])
            hooks = json.loads(f.read_text())["hooks"]
            self.assertEqual((len(hooks["PreToolUse"]), len(hooks["SessionStart"])), (2, 1))


if __name__ == "__main__":
    unittest.main()
