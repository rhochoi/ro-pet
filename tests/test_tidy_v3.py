"""PR 2 (claude/feat-tidy-v3) 합격 지표(T1~T4, E1) 및 무료 에디션 정리 UX v3 회귀 테스트.

검증 지표 (docs/PIVOT-FREE.md 4절·5절·6절):
- T1: 중복 판정 정밀도 100% (크기 1차 필터 후 바이트 SHA-256 일치만 duplicate 확정, 비슷한 사진은 제안만·1클릭 제외)
- T2: 1클릭 정리 뒤 7일 안 되돌림 비율 로컬 journal 계측(<= 10%) 및 초과 시 MIN_CONFIDENCE 자동 상향
- T3: 되돌림 복원 100%, 모든 파일 원위치·SHA-256 해시 100% 일치 + 폴더 전체 지도(트리맵) 제공·경로 비노출
- T4: 2초 꾹 누르기(hold_ms >= 2000) 없이 앱에서 영구 삭제되는 경로 = 0건
- E1: 확실한 대상 >= 10개 + 작업 경계에서만 하루 1회 알림, 30건 이상 노출에서 수락률 < 10% 또는 끄기 >= 20% 시 자동 강등
"""
from __future__ import annotations

import io
import json
import os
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

from ro import activity, detect, moment, ocr, organize, pet, profile, tact


def _render_similar_photo_pair(dest_dir: Path) -> bool:
    """바이트 해시는 다르지만 시각적으로 거의 같은 사진 쌍과 전혀 다른 사진 1장을 생성한다."""
    if not shutil.which("swift"):
        return False
    script = r"""
import AppKit
import Foundation

let outDir = URL(fileURLWithPath: CommandLine.arguments[1])
func save(_ name: String, shift: CGFloat, sky: Bool) throws {
    let w = 240, h = 180
    let rep = NSBitmapImageRep(
        bitmapDataPlanes: nil, pixelsWide: w, pixelsHigh: h,
        bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
        colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0
    )!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    let ctx = NSGraphicsContext.current!.cgContext
    if sky {
        ctx.setFillColor(NSColor(calibratedRed: 0.18, green: 0.52, blue: 0.94, alpha: 1).cgColor)
        ctx.fill(CGRect(x: 0, y: 0, width: w, height: h))
        ctx.setFillColor(NSColor.white.cgColor)
        ctx.fillEllipse(in: CGRect(x: 40 + shift, y: 100, width: 90, height: 36))
    } else {
        ctx.setFillColor(NSColor(calibratedRed: 0.12, green: 0.12, blue: 0.12, alpha: 1).cgColor)
        ctx.fill(CGRect(x: 0, y: 0, width: w, height: h))
        ctx.setFillColor(NSColor.systemOrange.cgColor)
        ctx.fill(CGRect(x: 20, y: 20, width: 200, height: 30))
    }
    NSGraphicsContext.restoreGraphicsState()
    try rep.representation(using: .png, properties: [:])!.write(to: outDir.appendingPathComponent(name))
}
try save("burst_1.png", shift: 0, sky: true)
try save("burst_2.png", shift: 2, sky: true)
try save("dark_card.png", shift: 0, sky: false)
"""
    r = subprocess.run(["swift", "-e", script, str(dest_dir)], capture_output=True, text=True, timeout=45)
    return r.returncode == 0


class TidyV3MetricsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name).resolve()
        self.home_patch = mock.patch("pathlib.Path.home", return_value=self.base)
        self.env_patch = mock.patch.dict(os.environ, {"HOME": str(self.base)})
        self.home_patch.start()
        self.env_patch.start()

        self.ro = self.base / ".ro"
        self.logs = self.base / "logs"
        self.dl = self.base / "Downloads"
        self.docs = self.base / "Desktop"   # 배운 폴더는 Documents가 아니라 Desktop·Downloads에서 찾는다
        self.dest = self.docs / "정리됨"
        self.dl.mkdir(parents=True)
        self.docs.mkdir(parents=True)

    def tearDown(self) -> None:
        activity.SENSOR.clear()
        self.env_patch.stop()
        self.home_patch.stop()
        self.tmp.cleanup()

    def _old_utime(self, p: Path, offset: int = 0) -> None:
        ts = 1_750_000_000 + offset
        os.utime(p, (ts, ts))

    def test_metric_T1_exact_duplicate_precision_100pct_and_similar_photos_suggestion_only(self) -> None:
        """T1: 바이트 동일(SHA-256 일치)만 duplicate 확정, 1바이트 차이·유사 사진은 1클릭 자동 정리에서 제외."""
        # 1) 완전 동일 바이트 쌍 -> duplicate 1건 확정
        (self.dl / "spec_orig.pdf").write_bytes(b"SAME-EXACT-BYTES-0001" * 50)
        (self.dl / "spec_orig (1).pdf").write_bytes(b"SAME-EXACT-BYTES-0001" * 50)
        # 2) 파일 크기는 똑같지만 마지막 1바이트가 다른 파일 -> 절대 duplicate 아님!
        (self.dl / "data_a.bin").write_bytes(b"A" * 1024 + b"1")
        (self.dl / "data_b.bin").write_bytes(b"A" * 1024 + b"2")

        has_vision = _render_similar_photo_pair(self.dl) and ocr.available(home=str(self.ro))
        for idx, p in enumerate(sorted(self.dl.iterdir())):
            if p.is_file():
                self._old_utime(p, idx * 10)

        plan = organize.scan(self.dl, self.dest, now=1_760_000_000, home=str(self.ro))
        organize.save_plan(plan, str(self.ro))

        dups = [i for i in plan["items"] if i.get("kind") == "duplicate"]
        self.assertEqual(len(dups), 1)
        for d in dups:
            self.assertEqual(detect.sha256(Path(d["path"])), detect.sha256(Path(d["keep"])))

        # 크기가 같고 1바이트만 다른 data_a.bin / data_b.bin은 duplicate가 아니다
        bin_kinds = {Path(i["path"]).name: i.get("kind") for i in plan["items"] if Path(i["path"]).suffix == ".bin"}
        self.assertNotIn("duplicate", bin_kinds.values())

        if has_vision:
            self.assertNotEqual(detect.sha256(self.dl / "burst_1.png"), detect.sha256(self.dl / "burst_2.png"))
            sim_items = [i for i in plan["items"] if i.get("kind") == "similar_photo"]
            self.assertEqual(len(sim_items), 1)
            self.assertTrue(sim_items[0]["review"])  # 제안 전용: 1클릭 자동 실행에서는 제외!

            rt = pet.PetRuntime(home=str(self.ro), log_dir=str(self.logs), edition="mini")
            rt.organize_root, rt.organize_dest = self.dl, self.dest
            summary = rt.organize_summary()
            self.assertEqual(len(summary["similar_items"]), 1)
            # 기본 1클릭 정리 시 burst_1.png / burst_2.png 둘 다 다운로드 폴더에 그대로 남아야 한다
            applied = rt.organize_apply_confident(approve=True)
            self.assertTrue(applied["ok"])
            self.assertTrue((self.dl / "burst_1.png").exists() or (self.dl / "burst_2.png").exists())
            # 제안된 유사 사진은 기본 1클릭에서 격리되지 않음
            self.assertTrue(Path(sim_items[0]["path"]).exists())
            # 되돌려서 원본(keep 쪽)이 폴더에 남아 있는 상태를 복원한 뒤, 사용자가 직접 체크(include_similar=True)했을 때만 격리됨을 확인
            self.assertTrue(rt.organize_undo_direct(approve=True)["ok"])
            picked_sim = rt.organize_apply_confident(ids=[sim_items[0]["id"]], approve=True, include_similar=True)
            self.assertTrue(picked_sim["ok"])
            self.assertFalse(Path(sim_items[0]["path"]).exists())

    def test_metric_T2_seven_day_undo_rate_measurement_and_confidence_ratchet(self) -> None:
        """T2: 로컬 저널에서 7일 안 되돌림 비율을 계산하고 10% 초과 시 확신도 임계치를 자동 상향."""
        # 10개 배치 중 1개만 되돌림(10.0%) -> 합격(pass_T2=True), 기본 임계치 0.6 유지
        cleanup = self.ro / "cleanup"
        cleanup.mkdir(parents=True)
        jpath = cleanup / "journal.jsonl"
        now = 1_800_000_000.0
        rows = []
        for idx in range(10):
            b = f"20270110-1200{idx:02d}-aa{idx:04d}"
            ts_move = time.strftime("%Y-%m-%dT%H:%M:%S+0900", time.localtime(now - 3 * 86400 + idx * 60))
            rows.append({"op": "move", "batch": b, "id": f"i{idx}", "src": f"/x/{idx}", "dst": f"/y/{idx}",
                         "sha": "s", "root": "/x", "ts": ts_move})
            if idx == 0:
                ts_undo = time.strftime("%Y-%m-%dT%H:%M:%S+0900", time.localtime(now - 2 * 86400))
                rows.append({"op": "restore", "batch": b, "id": f"i{idx}", "src": f"/x/{idx}", "dst": f"/y/{idx}",
                             "ts": ts_undo})
        jpath.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

        m_ok = organize.undo_metrics_7d(str(self.ro), now=now)
        self.assertEqual(m_ok["batches"], 10)
        self.assertEqual(m_ok["undone_7d"], 1)
        self.assertLessEqual(m_ok["undo_7d_rate"], 0.10)
        self.assertTrue(m_ok["pass_T2"])
        self.assertEqual(organize.effective_min_confidence(str(self.ro), now=now), organize.MIN_CONFIDENCE)

        # 되돌림이 2건(20% > 10%)으로 늘어나면 확신도 임계치가 자동으로 높아진다
        ts_undo2 = time.strftime("%Y-%m-%dT%H:%M:%S+0900", time.localtime(now - 86400))
        with jpath.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"op": "restore", "batch": "20270110-120001-aa0001", "id": "i1",
                                "src": "/x/1", "dst": "/y/1", "ts": ts_undo2}) + "\n")
        m_high = organize.undo_metrics_7d(str(self.ro), now=now)
        self.assertFalse(m_high["pass_T2"])
        self.assertGreater(organize.effective_min_confidence(str(self.ro), now=now), organize.MIN_CONFIDENCE)

    def test_metric_T3_and_T4_free_edition_treemap_100pct_hash_undo_and_2s_hold_purge(self) -> None:
        """T3(100% 해시 일치 복원) · T4(hold_ms < 2000 영구 삭제 0건) · 무료(mini) 에디션 폴더 전체 지도."""
        tax_dir = self.docs / "세금보관"
        tax_dir.mkdir()
        sub_folder = self.dl / "압축폴더"
        sub_folder.mkdir()
        (sub_folder / "readme.txt").write_bytes(b"SUBFOLDER-BYTES" * 100)

        (self.dl / "영수증_2026.pdf").write_bytes(b"PDF-RECEIPT-CONTENT-999")
        (self.dl / "dup_a.txt").write_bytes(b"DUPLICATE-BODY-XYZ")
        (self.dl / "dup_a (1).txt").write_bytes(b"DUPLICATE-BODY-XYZ")
        (self.dl / "arc.png").write_bytes(b"PNG-RAW-DATA")
        with zipfile.ZipFile(self.dl / "arc.zip", "w") as zf:
            zf.writestr("arc.png", b"PNG-RAW-DATA")
        (self.dl / "ambiguous.weird").write_bytes(b"DO-NOT-MOVE-ME")

        for idx, p in enumerate(sorted(self.dl.rglob("*"))):
            if p.is_file():
                self._old_utime(p, idx * 5)

        before_hashes = {
            p.name: detect.sha256(p)
            for p in self.dl.iterdir()
            if p.is_file()
        }

        # 무료(mini) 에디션 + 때 찾기 엔진 동의로 배운 폴더(세금보관)까지 동작 확인
        with mock.patch.dict(os.environ, {"RO_EDITION": "mini"}):
            moment.answer(True, str(self.ro), str(self.logs))
            now_learn = time.time()
            for d in range(4):
                profile.observe("ext_home", ".pdf", tax_dir, home=str(self.ro), now=now_learn - (4 - d) * 86400)

            rt = pet.PetRuntime(home=str(self.ro), log_dir=str(self.logs), map_path=str(self.ro / "map.json"), edition="mini")
            rt.organize_root, rt.organize_dest = self.dl, self.dest
            srv = pet.start_server(rt)
            self.addCleanup(srv.server_close)
            self.addCleanup(srv.shutdown)
            url = f"http://127.0.0.1:{srv.server_address[1]}"

            def post(path: str, body: dict):
                req = Request(
                    f"{url}{path}",
                    data=json.dumps(body).encode("utf-8"),
                    headers={"X-Ro-Token": rt.token, "Content-Type": "application/json"},
                    method="POST",
                )
                return json.loads(urlopen(req, timeout=5).read())

            def post_err(path: str, body: dict) -> tuple[int, dict]:
                req = Request(
                    f"{url}{path}",
                    data=json.dumps(body).encode("utf-8"),
                    headers={"X-Ro-Token": rt.token, "Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(HTTPError) as ctx:
                    urlopen(req, timeout=5)
                return ctx.exception.code, json.loads(ctx.exception.read())

            # 1) 무료 에디션 자동 스캔 + 폴더 전체 지도(트리맵) 검증 (절대 경로 0건)
            scanned = post("/api/organize/scan", {})
            self.assertTrue(scanned["ok"])
            org = scanned["organize"]
            tmap = org["treemap"]
            self.assertGreater(tmap["total_bytes"], 0)
            self.assertGreaterEqual(len(tmap["tiles"]), 2)
            self.assertNotIn(str(self.base), json.dumps(tmap, ensure_ascii=False))

            # 2) 1클릭 치우기 -> 헷갈리는 파일(ambiguous.weird)은 그대로, 배운 폴더(세금보관) 이동 포함
            applied = post("/api/organize/apply_confident", {"approve": True})
            self.assertTrue(applied["ok"], applied)
            self.assertTrue((self.dl / "ambiguous.weird").exists())
            self.assertTrue(any(p.suffix == ".pdf" for p in tax_dir.iterdir()))

            # 3) T3: 1클릭 되돌리기 -> 원래 파일 전체 100% 원위치 + SHA-256 바이트 100% 일치!
            undone = post("/api/organize/undo_direct", {"approve": True})
            self.assertTrue(undone["ok"], undone)
            after_hashes = {
                p.name: detect.sha256(p)
                for p in self.dl.iterdir()
                if p.is_file()
            }
            self.assertEqual(after_hashes, before_hashes)

            # 4) T4: 2초 미만 누름·잘못된 타입·승인 없음은 서버가 100% 거부하고 파일을 절대 지우지 않는다
            post("/api/organize/scan", {})
            q_ids = [it["id"] for it in rt.organize_summary()["quarantine_items"]]
            self.assertTrue(post("/api/organize/apply_confident", {"ids": q_ids, "approve": True})["ok"])

            jpath = self.ro / "cleanup" / "journal.jsonl"
            jrows = [json.loads(l) for l in jpath.read_text(encoding="utf-8").splitlines() if l.strip()]
            q_entries = [r for r in jrows if r.get("op") in ("intent", "quarantine") and r.get("batch") == jrows[-1]["batch"]]
            held_paths = [Path(r["dst"]) for r in q_entries if r.get("op") == "quarantine"]
            self.assertTrue(all(p.is_file() for p in held_paths))

            old_ts = time.strftime("%Y-%m-%dT%H:%M:%S+0900", time.localtime(time.time() - 8 * 86400))
            for r in jrows:
                if r.get("batch") == q_entries[0]["batch"]:
                    r["ts"] = old_ts
            jpath.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in jrows) + "\n", encoding="utf-8")

            for bad_payload in (
                {"approve": True, "hold_ms": 0},
                {"approve": True, "hold_ms": 1999},
                {"approve": True, "hold_ms": True},
                {"approve": True, "hold_ms": "3000"},
                {"approve": False, "hold_ms": 2500},
            ):
                code, err = post_err("/api/organize/purge_holding", bad_payload)
                self.assertEqual(code, 400, bad_payload)
                self.assertFalse(err["ok"])
            self.assertTrue(all(p.is_file() for p in held_paths))  # 단 1개도 삭제되지 않음 (T4 = 0)

            # 정확히 2초 이상(hold_ms >= 2000) 누른 요청만 통과
            purged = post("/api/organize/purge_holding", {"approve": True, "hold_ms": 2150})
            self.assertTrue(purged["ok"])
            self.assertTrue(all(not p.exists() for p in held_paths))

    def test_metric_E1_tidy_moment_signal_only_at_pause_with_10plus_and_auto_demote(self) -> None:
        """E1: 확실한 대상 >= 10개 + 작업 경계에서만 하루 1회 알림, 저수락/고끄기 비율 시 1단계 강등."""
        rt = pet.PetRuntime(home=str(self.ro), log_dir=str(self.logs), map_path=str(self.ro / "map.json"), edition="mini")
        rt.organize_root, rt.organize_dest = self.dl, self.dest
        pipe = io.StringIO()
        rt.attach_host(pipe)
        rt.learned_api({"op": "first_run", "on": True})
        pipe.truncate(0)
        pipe.seek(0)

        now = 1_800_000_000.0
        # 5개(< 10개)만 있을 때는 유휴 상태여도 알림 0건
        for idx in range(5):
            p = self.dl / f"doc_{idx}.pdf"
            p.write_bytes(b"PDF-DATA-" + str(idx).encode())
            self._old_utime(p, idx)
        rt.organize_scan()
        rt.on_host_line(json.dumps({"type": "idle", "seconds": 60, "t": now}))
        self.assertEqual(rt.check_tidy_moment(now=now)[0], "quiet")

        # 11개(>= 10개)가 쌓였어도 타이핑 중(idle < 2.5s)에는 LEVEL2 토스트 0건
        for idx in range(5, 11):
            p = self.dl / f"doc_{idx}.pdf"
            p.write_bytes(b"PDF-DATA-" + str(idx).encode())
            self._old_utime(p, idx)
        rt.organize_scan()
        rt.on_host_line(json.dumps({"type": "idle", "seconds": 0.4, "t": now + 10}))
        dec_busy, nid_busy = rt.check_tidy_moment(now=now + 10)
        self.assertNotEqual(dec_busy, tact.LEVEL2)
        self.assertIsNone(nid_busy)

        # 작업이 멈춘 틈(idle >= 30s)으로 바뀌는 순간 런타임이 스스로 점검해 하루 딱 1번 LEVEL2 토스트를 보낸다(P1-4 배선)
        with mock.patch.object(rt, "check_tidy_moment", wraps=rt.check_tidy_moment) as chk:
            rt.on_host_line(json.dumps({"type": "idle", "seconds": 45.0, "t": now + 50}))
        self.assertEqual(chk.call_count, 1)
        sent = [json.loads(l) for l in pipe.getvalue().splitlines() if l.strip()]
        self.assertEqual([m["trigger"] for m in sent if m.get("cmd") == "toast"], ["tidy_ready"])
        # 같은 날 두 번째 호출은 상한에 걸려 추가 토스트 없음
        self.assertNotEqual(rt.check_tidy_moment(now=now + 120)[0], tact.LEVEL2)

        # 30건 이상 노출(최근 30일 창 안)에서 수락률 < 10% (예: 31노출 중 수락 1건 = 3.2%)이면 E1 규칙에 따라 1단계로 자동 강등
        for step in range(1, 32):
            ts = now + step * 36000  # 10시간 간격(총 ~13일, 30일 창 안)
            rt.tact.record("tidy_ready", "shown", level=2, now=ts)
            if step == 1:
                rt.tact.record("tidy_ready", "accepted", level=2, now=ts + 1)
        dec_demoted, _ = rt.tact.decide("tidy_ready", now=now + 15 * 86400)
        self.assertEqual(dec_demoted, tact.LEVEL1)


if __name__ == "__main__":
    unittest.main()
