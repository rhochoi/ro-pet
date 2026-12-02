"""2026-11-25 전체 기능 감사(docs/AUDIT-2026-11-25.md)의 회귀 시험. eval 검사로 묶이지 않은 결함을 여기서 막는다."""
import contextlib
import io
import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ro import cards, cli, detect, engines, find, findui, harden, handoff, log, organize, pet, scenarios


class AuditTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name).resolve()

    def out(self, fn, *a, **k):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                code = fn(*a, **k)
            except SystemExit as e:
                code = e.code
        return code, buf.getvalue()

    def test_audit_exit_code_is_not_fooled_by_the_word_permission(self):
        # 파일 이름에 '권한'이 든 다른 문제, 고치지 못한 권한을 정상(0)으로 끝냈다
        for findings, fixed, want in ((["비밀 패턴 발견(수동 확인 필요): /x/권한.json"], [], 1),
                                      (["권한 과다 0o644: /x/a", "권한 수정 실패(x): /x/a"], [], 1),
                                      (["권한 과다 0o644: /x/a"], ["/x/a"], 0), ([], [], 0)):
            with mock.patch.object(harden, "audit", return_value=(findings, fixed)), mock.patch.object(log, "append"):
                self.assertEqual(self.out(cli.main, ["audit", "--fix"])[0] or 0, want, findings)

    def test_audit_reads_handoff_documents(self):
        d = self.home / ".ro" / "handoff"
        d.mkdir(parents=True)
        os.chmod(self.home / ".ro", 0o700), os.chmod(d, 0o700)
        (d / "x.md").write_text("키 " + "sk-" + "A" * 24)
        os.chmod(d / "x.md", 0o600)
        self.assertTrue(any("비밀 패턴" in f for f in harden.audit(self.home / ".ro")[0]))

    def test_log_survives_lines_that_are_not_events(self):
        d = self.home / "log"
        log.append("note", "정상", log_dir=d)
        day = next(d.glob("*.jsonl"))
        with open(day, "a") as f:
            f.write('5\n"x"\n{"ts": 1}\n{"kind": "a"}\n')
        self.assertEqual(len(log.read(day.stem, d)), 1)
        self.assertIn("정상", log.summarize(day.stem, d))

    def test_log_summary_hint_points_to_the_same_day(self):
        d = self.home / "log"
        for i in range(12):
            log.append("note", f"n{i}", log_dir=d, at=1_700_000_000)
        day = next(d.glob("*.jsonl")).stem
        self.assertIn(f"--date {day}", log.summarize(day, d))
        with mock.patch.object(log, "read", lambda x, *a: [{"ts": "t", "kind": "k", "summary": x}]):
            self.assertIn(day, self.out(cli.main, ["log", "tail", "--date", day])[1])

    def test_no_command_shows_help_in_korean_not_an_error(self):
        code, text = self.out(cli.main, [])
        self.assertIn(code, (0, None))
        self.assertIn("파일", text)
        self.assertNotIn("required", text)

    def test_connect_does_not_claim_everything_is_connected(self):
        plan = {"ok": True, "id": "x", "items": [], "notes": ["공통 규칙 원본이 정해지지 않아"], "source": None}
        st = [{"id": "claude", "app": "Claude.app", "cli": False, "rules": False, "hook": True, "relay": True}]
        with mock.patch.object(engines, "connect_plan", return_value=plan):
            for s, word in ((st, "모두 연결된 것은 아니에요"), ([], "이 Mac에 없어요"),
                            ([{**st[0], "rules": True}], "모두 연결돼 있어요")):
                with mock.patch.object(engines, "status", return_value=s):
                    self.assertIn(word, self.out(engines.connect_cli)[1])

    def test_one_letter_and_symbols_are_not_typos(self):
        self.assertIsNone(find._match("%", "a.png", "a"))
        self.assertIsNone(find._match("키", "a.png", "a"))
        self.assertIsNone(find._match("env", "invoice_1.pdf", "invoice_1"))
        self.assertIsNotNone(find._match("겨약서", "계약서.txt", "계약서"))
        for q in ("%", "../..", "*"):
            self.assertEqual(find.parse_query(q)["terms"], [])

    def test_find_is_quiet_but_never_hides_what_it_did_not_see(self):
        notes = ["후보 40개 중 19개 본문 확인(OCR 0개), 미지원 21개 (…)", "지원 범위: …", "OCR 불가: …", "이름에 없어 본문까지 확인: …",
                 "확인한 본문에서 일치 없음; 미확인 파일 존재"]
        short = findui.short_notes(notes)
        self.assertEqual(len(short), 2)
        self.assertIn("21개", short[0])
        self.assertEqual(findui.short_notes(["후보 5개 중 5개 본문 확인(OCR 0개)"]), [])

    def test_identity_papers_are_never_quarantined_as_duplicates(self):
        dl = self.home / "Downloads"
        dl.mkdir()
        for n in ("여권.jpg", "복사.jpg", "신분증 사본.jpg"):
            (dl / n).write_text("같은 그림")
            os.utime(dl / n, (1 if n == "복사.jpg" else 2,) * 2)
        with mock.patch("pathlib.Path.home", return_value=self.home):
            items = {Path(i["path"]).name: i for i in organize.scan(dl, self.home / "D", extractor=lambda p: {})["items"]}
            self.assertTrue(items["여권.jpg"]["review"] and items["신분증 사본.jpg"]["review"])
            self.assertEqual([d for d in scenarios.duplicate_downloads(dl) if "여권" in d["path"] or "신분증" in d["path"]], [])

    def test_final_and_numbered_names_keep_the_newest(self):
        for n, t in (("report_v1", 1), ("report_v2", 2), ("report_final", 3)):
            (self.home / f"{n}.txt").write_text(n)
            os.utime(self.home / f"{n}.txt", (t, t))
        (keeper, _), olds = detect.version_groups([(p, p.stat()) for p in self.home.glob("*.txt")])[0]
        self.assertEqual(keeper.name, "report_final.txt")
        self.assertEqual(len(olds), 2)

    def test_cross_volume_copy_is_checked_by_content(self):
        a, b = self.home / "a", self.home / "b"
        a.write_text("원본")
        with mock.patch.object(organize.os, "replace", side_effect=OSError(18, "EXDEV")), \
                mock.patch.object(organize.shutil, "copy2", lambda s, d: Path(d).write_bytes(b"\0" * Path(s).stat().st_size)):
            with self.assertRaises(OSError):
                organize._move_into(a, b)
        self.assertEqual(a.read_text(), "원본")   # 크기만 같은 깨진 복사본을 믿고 원본을 지우지 않는다

    def test_pkill_targets_the_exact_process_name(self):
        calls = []
        with mock.patch.object(pet.sys, "platform", "darwin"), \
                mock.patch.object(pet.subprocess, "run", lambda a, **k: calls.append(a)):
            pet.stop_existing_pets(home=self.home)
        self.assertIn("-x", calls[-1])
        self.assertNotIn("-f", calls[-1])

    def test_bundled_mini_does_not_record_activity(self):
        src = Path(pet.__file__).read_text(encoding="utf-8")
        self.assertRegex(src, r'if runtime\.edition == "pro" or os\.environ\.get\("RO_EDITION_SOURCE"\) != "license":\s+activity\.Recorder')

    def test_nudges_follow_the_screen_language(self):
        rt = pet.PetRuntime(home=str(self.home / ".ro"), log_dir=str(self.home / "log"), edition="pro")
        with mock.patch.dict(os.environ, {"RO_LANG": "en"}):
            self.assertEqual(rt.pro._say("한국어", "English"), "English")
            rt.set_prefs({"lang": "ko"})
            self.assertEqual(rt.pro._say("한국어", "English"), "한국어")
        src = (Path(pet.__file__).parent / "prowatch.py").read_text(encoding="utf-8")
        for en in re.findall(r'_say\(.*?,\s*f?"([^"가-힣]+)"', src, re.S):
            self.assertIsNone(pet.PetRuntime.NUDGE_BANNED.search(en), en)

    def test_summary_without_a_plan_still_offers_undo(self):
        from ro import staging
        dl = self.home / "Downloads"
        dl.mkdir()
        f = dl / "a.dmg"
        f.write_text("x")
        os.utime(f, (1_700_000_000,) * 2)
        with mock.patch("pathlib.Path.home", return_value=self.home):
            rt = pet.PetRuntime(home=str(self.home / ".ro"), log_dir=str(self.home / "log"), edition="pro")
            self.assertIsNone(rt.organize_summary())
            cid = rt.pro.stage.open("x", "x", [staging.item("quarantine", f, 0.95, "x")], [dl], "x")
            rt.pro.stage.apply(cid, [1], approve=True)
            rt = pet.PetRuntime(home=str(self.home / ".ro"), log_dir=str(self.home / "log"), edition="pro")   # 다시 켬
            s = rt.organize_summary()
            self.assertEqual((s["plan"], s["undo"]["count"]), (False, 1))
            rt.queue_organize_undo()
            self.assertTrue(rt.resolve_write_approval(True, rt.write_pending["id"])["ok"])
        self.assertTrue(f.exists())

    def test_trash_can_empty_card_batches_including_build_folders(self):
        from ro import journal
        proj, ro = self.home / "proj", self.home / ".ro"
        (proj / ".venv").mkdir(parents=True)
        (proj / ".venv" / "x").write_text("x" * 100)
        trash = ro / "cleanup" / "trash"
        trash.mkdir(parents=True)
        with mock.patch("pathlib.Path.home", return_value=self.home):
            with journal.Batch("stage-disk", [proj, trash], ro, protect_trees=False) as b:
                b.mkdir(trash / b.id)
                b.move(proj / ".venv", trash / b.id / "1-.venv")
            g = organize.trash_batches(ro)
            self.assertEqual((len(g), g[0]["present"], g[0]["bytes"]), (1, 1, 100))
            n, size, skipped = organize.purge(g, ro, str(self.home / "log"))
            self.assertEqual((n, size, skipped), (1, 100, []))
            self.assertEqual(organize.trash_batches(ro), [])
            with self.assertRaises(ValueError):
                organize.undo(home=ro, log_dir=str(self.home / "log"))

    def test_app_name_has_no_body_description(self):
        # 제품 이름은 ro, 생김새 설명 문구는 쓰지 않는다(사용자 결정 2026-11-20)
        root = Path(pet.__file__).parent
        for f in ("pet_ui/pet.html", "pet_mac.swift"):
            self.assertNotIn("three layers", (root / f).read_text(encoding="utf-8"), f)
        self.assertIn("<title>ro</title>", pet.PET_HTML)

    def test_server_reasons_are_english_on_english_screens(self):
        # 건너뜀·거절 이유가 영어 화면에 한국어로 나오던 것. node가 있을 때만 화면 코드로 확인한다
        import shutil
        if not shutil.which("node"):
            self.skipTest("node 없음")
        js = (Path(pet.__file__).parent / "pet_ui" / "i18n.js").read_text(encoding="utf-8")
        js = js.replace("__RO_LANG__", "en").replace("RoI18n.start();", "")
        says = ["방금 바뀜", "편집 중", "열려 있음", "카드를 연 뒤 파일이 바뀜", "계획 이후 파일이 바뀜", "원래 자리에 다른 것이 생김",
                "넘겨줄 기록이나 받을 AI 도구를 이 Mac에서 찾지 못했어요.", "Codex 대화 기록을 이 Mac에서 찾지 못했어요.",
                "입력을 복사했어요 · ⌘V로 붙여 넣으세요 · 비밀값으로 보이는 부분은 가렸어요", "오타 1자 허용",
                "초성 일치 · 마지막 열람 2026-08-17", "자동 선택 · 받을 도구: 맨 앞에 열린 Cursor", "확장자 .txt", "a.txt 와 내용 동일",
                "옮김 3건 · 사본 내보냄 0건 · 건너뜀 2건: 방금 바뀜, 카드를 연 뒤 파일이 바뀜", "원래 도구: 가장 최근에 작업한 Codex", "오늘 3건 기록 · 프로젝트 2개"]
        r = subprocess.run(["node", "-e", js + f"\nconsole.log(JSON.stringify({json.dumps(says, ensure_ascii=False)}.map(RoI18n.text)))"],
                           capture_output=True, text=True, timeout=30)
        for ko, en in zip(says, json.loads(r.stdout)):
            self.assertNotRegex(en, "[가-힣]", ko)

    def test_cards_prints_a_sentence(self):
        self.assertIn("파일 3개", cards._summary({"files": 3, "new": 3, "stopped": None, "seconds": 0.1}))
        self.assertIn("배터리", cards._summary({"skipped": "배터리"}))

    def test_handoff_masked_flag_is_honest(self):
        self.assertFalse(handoff._masked("", f"# 제목\n{handoff.MASK_NOTE}\n평범한 글"))
        self.assertTrue(handoff._masked("", f"{handoff.MASK_NOTE}\n키 {log.MASK}"))
        self.assertTrue(handoff._masked("", f"{handoff.MASK_NOTE}\n[전화번호]"))

    # ---- 2차(같은 날): 1차 수정과 1차에서 보지 않은 곳 ----
    def test_undo_list_stays_fast_with_many_batches(self):
        from ro import journal
        ro, dl = self.home / ".ro", self.home / "Downloads"
        dl.mkdir()
        with mock.patch("pathlib.Path.home", return_value=self.home):
            for i in range(60):
                with journal.Batch("p", [dl], ro):
                    pass
            reads = []
            real = journal.read
            with mock.patch.object(journal, "read", lambda h: reads.append(1) or real(h)):
                journal.live(ro)
        self.assertEqual(len(reads), 1)   # 배치마다 기록 전체를 다시 읽지 않는다(펫이 2초마다 묻는다)

    def test_vanished_source_is_not_recorded_as_moved(self):
        dl = self.home / "Downloads"
        dl.mkdir()
        (dl / "메모.txt").write_text("x")
        os.utime(dl / "메모.txt", (1, 1))
        ro = self.home / ".ro"
        with mock.patch("pathlib.Path.home", return_value=self.home):
            organize.save_plan(organize.scan(dl, self.home / "D", extractor=lambda p: {}), ro)
            ids = [i["id"] for i in organize.load_plan(ro)["items"]]

            def stolen(src, dst):
                os.unlink(src)   # 자리를 잡은 뒤 다른 앱이 원본을 가져갔다
                raise FileNotFoundError(2, "없음")
            with mock.patch.object(organize, "_move_into", stolen):
                _, done, skipped = organize.apply(ids, home=ro, log_dir=str(self.home / "l"))
            self.assertEqual((len(done), len(skipped)), (0, 1))
            self.assertEqual(organize.pending(ro), [])
            self.assertEqual([p for p in (self.home / "D").rglob("*") if p.is_file()], [])

    def test_card_quarantines_before_moving_the_copy_to_keep(self):
        from ro import staging
        dl, dest = self.home / "Downloads", self.home / "Documents"
        dl.mkdir(), dest.mkdir()
        for n in ("원본.txt", "사본.txt"):
            (dl / n).write_text("같은 내용")
            os.utime(dl / n, (1_700_000_000,) * 2)
        sha = detect.sha256(dl / "원본.txt")
        with mock.patch("pathlib.Path.home", return_value=self.home):
            st = staging.Stage(self.home / ".ro", str(self.home / "l"), runner=lambda *a, **k: None)
            items = [staging.item("move", dl / "원본.txt", 0.95, "x", dest=dest),
                     staging.item("quarantine", dl / "사본.txt", 0.95, "x", kind="duplicate", keep=dl / "원본.txt", sha=sha)]
            cid = st.open("organize", "manual", items, [dl, dest], "t", proactive=False)
            res = st.apply(cid, [1, 2], approve=True)
        self.assertEqual((sorted(res["moved"]), res["skipped"]), ([1, 2], []))

    def test_license_survives_clock_jumps_huge_expiry_and_plain_http(self):
        from ro import license, licensenet
        ro = self.home / ".ro"
        ro.mkdir()
        for last in ("nan", "inf", str(2e9 + 9e8)):
            (ro / "license-checked").write_text(last)
            with mock.patch.object(license, "last_exp", return_value=2e9 + 9):
                self.assertTrue(licensenet.due(ro, 2e9), last)
        (ro / "license-checked").write_text(str(2e9 - 10))
        with mock.patch.object(license, "last_exp", return_value=2e9 + 9):
            self.assertFalse(licensenet.due(ro, 2e9))
        for env, want in (("http:" + "//x.example", licensenet.ISSUER), ("https:" + "//x.example/", "https:" + "//x.example"), ("", licensenet.ISSUER)):
            with mock.patch.dict(os.environ, {"RO_LICENSE_ISSUER": env}):
                self.assertEqual(licensenet._issuer(), want)
        with mock.patch.object(license._ed25519, "verify", return_value=True):
            body = json.dumps({"v": 1, "kid": "ro1", "id": "x", "plan": "pro", "exp": 10 ** 18}).encode()
            with self.assertRaises(license.LicenseError):
                license.parse("RO1." + license._b64e(body) + "." + license._b64e(b"x" * 64))

    def test_cards_can_be_cleared(self):
        db = cards.db_path(self.home)
        cards.connect(self.home).close()
        self.assertTrue(db.exists())
        with mock.patch.dict(os.environ, {"RO_EDITION": "pro"}), mock.patch.object(cards, "_under_home", lambda p, *a, **k: p):
            self.assertIn("--yes", self.out(cards.main, ["--home", str(self.home), "clear"])[1])
            self.assertTrue(db.exists())
            self.out(cards.main, ["--home", str(self.home), "clear", "--yes"])
        self.assertFalse(db.exists())

    def test_activity_just_turned_on_is_not_stalled(self):
        from ro import activity
        with mock.patch.object(engines, "HOME", str(self.home)):
            activity.turn_on()
            self.assertFalse(activity.report()["stalled"])
            import time
            self.assertTrue(activity.report(time.time() + 3600)["stalled"])

    def test_two_processes_can_create_the_same_folder(self):
        from ro import fsutil
        target, real = self.home / "a" / "b", Path.mkdir
        with mock.patch.object(Path, "mkdir", lambda p, *a, **k: (real(p, exist_ok=True), real(p, *a, **k))[1]):
            fsutil.ensure_dir(target)
        self.assertTrue(target.is_dir())

    def test_handoff_screen_shows_home_as_tilde(self):
        plan = {"ok": True, "doc": "x", "cwd": str(Path.home() / "proj"), "session": "s"}
        with mock.patch.object(handoff, "choose", return_value=("claude", "codex", [])), \
                mock.patch.object(handoff, "build", return_value=plan), mock.patch.object(handoff, "sessions", return_value=[]), \
                mock.patch.object(handoff.activity, "summary", return_value={"web": []}):
            self.assertEqual(handoff.plan_for_pet()["cwd"], "~/proj")
        self.assertEqual(plan["cwd"], str(Path.home() / "proj"))   # 넘길 때 쓰는 원래 경로는 그대로

    def test_every_eval_check_belongs_to_a_principle(self):
        names = [n for n, _ in harden._checks()]
        groups = harden.by_principle([(n, True) for n in names])
        self.assertEqual(sum(len(r) for _, r in groups), len(names))
        self.assertNotIn("그 밖", [t for t, _ in groups])
        self.assertEqual(len(groups), 6)   # 원칙 1~6 모두 적어도 하나의 검사로 증명한다


if __name__ == "__main__":
    unittest.main()
