"""PR 0 (claude/feat-moment-engine) 합격 지표 및 첫 실행 동의 계약 테스트.

검증 대상 (docs/PIVOT-FREE.md 5절·6절·7절 결정 2):
- 원칙 6 첫 실행 동의: 에디션(mini/pro) 무관, 동의 전·거절 뒤 무저장·무수집, 수락 뒤 동작, 설정에서 언제든 끄고 삭제
- E2: 작업 중간(타이핑 중·전체 화면·캡처 중·비밀 앱)에 끼어든 2단계 알림 = 0건, 하루 상한 1회 엄수
- E4: memory.db 원시 바이트 덤프 내 실제 경로·폴더명·파일명 = 0건
- I3: 쉬는 중 CPU 오버헤드 < 1% (유휴 런타임 CPU 시간 비율 및 호스트 --selftest)
- P1: 업데이트·라이선스 외 외부 네트워크 연결 코드 = 0건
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
from pathlib import Path
from unittest import mock

os.environ.setdefault("RO_LANG", "source")

from ro import activity, harden, journal, moment, pet, profile, tact


class MomentConsentContractTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name).resolve()
        self.ro = self.base / ".ro"
        self.logs = self.base / "logs"
        self.docs = self.base / "Documents" / "연봉계약"
        self.dl = self.base / "Downloads"
        self.docs.mkdir(parents=True)
        self.dl.mkdir(parents=True)

    def tearDown(self) -> None:
        activity.SENSOR.clear()
        self.tmp.cleanup()

    def test_before_consent_and_after_decline_nothing_is_collected_or_saved(self) -> None:
        for edition in ("mini", "pro"):
            ro_dir = self.base / f"ro-{edition}"
            log_dir = self.base / f"log-{edition}"
            rt = pet.PetRuntime(home=str(ro_dir), log_dir=str(log_dir), map_path=str(ro_dir / "map.json"), edition=edition)
            pipe = io.StringIO()
            rt.attach_host(pipe)

            # 1) 첫 실행: 아직 묻지 않음(asked=False), 학습·알림 모두 꺼짐
            st0 = moment.state(str(ro_dir))
            self.assertEqual(st0, {"asked": False, "on": False, "nudges": False})
            self.assertFalse(moment.active(str(ro_dir)))
            self.assertFalse(moment.listening(str(ro_dir)))

            # 동의 전: 무료 에디션은 호스트 센서 줄 자체를 받지 않고, 어떤 에디션도 memory.db를 만들지 않는다
            if edition == "mini":
                self.assertFalse(rt.on_host_line(json.dumps({"type": "front", "app": "Keynote", "t": 1800000000})))
            self.assertFalse(profile.observe_quiet("ext_home", ".pdf", self.docs, home=str(ro_dir)))
            self.assertEqual(rt.nudge("dmg_installed", "Docker 앱이 설치돼 있어요", "치워두기"), ("quiet", None))
            self.assertFalse(profile.db_path(str(ro_dir)).exists())

            # 2) 거절(on=False): asked=True가 되어 다시 묻지 않으며 여전히 아무것도 저장하지 않는다
            res = rt.learned_api({"op": "first_run", "on": False})
            self.assertTrue(res["ok"])
            self.assertEqual(res["moment"], {"asked": True, "on": False, "nudges": False})
            if edition == "mini":
                self.assertFalse(rt.on_host_line(json.dumps({"type": "front", "app": "Finder", "t": 1800000010})))
            self.assertFalse(profile.observe_quiet("ext_home", ".pdf", self.docs, home=str(ro_dir)))
            self.assertEqual(rt.nudge("dmg_installed", "Docker 앱이 설치돼 있어요", "치워두기"), ("quiet", None))
            self.assertFalse(profile.db_path(str(ro_dir)).exists())

    def test_accepting_consent_enables_engine_in_mini_and_allows_granular_toggle_and_wipe(self) -> None:
        with mock.patch.dict(os.environ, {"RO_EDITION": "mini"}):
            rt = pet.PetRuntime(home=str(self.ro), log_dir=str(self.logs), map_path=str(self.ro / "map.json"), edition="mini")
            pipe = io.StringIO()
            rt.attach_host(pipe)

            # 수락 즉시 두 스위치(profile_learning, pro_nudges)가 켜지고 호스트 센서에 활성화 명령이 전달된다
            res = rt.learned_api({"op": "first_run", "on": True})
            self.assertTrue(res["ok"])
            self.assertEqual(res["moment"], {"asked": True, "on": True, "nudges": True})
            cmds = [json.loads(line) for line in pipe.getvalue().splitlines() if line.strip()]
            self.assertIn({"cmd": "sensor", "on": True}, cmds)

            # 무료(mini) 에디션에서도 앞 앱·승인된 파일 이동 패턴을 학습한다
            self.assertTrue(rt.on_host_line(json.dumps({"type": "front", "app": "Keynote", "t": 1800000000})))
            f = self.dl / "세금계산서.pdf"
            f.write_text("x", encoding="utf-8")
            with mock.patch("pathlib.Path.home", return_value=self.base):
                with journal.Batch("test", [self.dl, self.docs], str(self.ro), learn=True) as b:
                    b.move(f, self.docs / f.name)
                items = profile.learned(str(self.ro), roots=[self.base / "Documents"])
            self.assertEqual(len(items), 2)

            # 학습만 끄고(consent=False) 먼저 알림(nudges=True)은 남겨 두면:
            # memory.db에는 새 관측이 쌓이지 않지만, 입력 멈춤·전체 화면 센서(listening)는 계속 받아 E2를 지킨다
            rt.learned_api({"op": "consent", "on": False})
            self.assertFalse(moment.active(str(self.ro)))
            self.assertTrue(moment.listening(str(self.ro)))
            self.assertTrue(rt.on_host_line(json.dumps({"type": "idle", "seconds": 0.4, "t": time.time()})))
            self.assertFalse(profile.observe_quiet("ext_home", ".xlsx", self.docs, home=str(self.ro)))

            # 알림까지 모두 끄면 호스트 센서도 멈추고 새 센서 줄도 받지 않는다
            pipe.truncate(0)
            pipe.seek(0)
            rt.learned_api({"op": "nudges", "on": False})
            self.assertFalse(moment.listening(str(self.ro)))
            cmds_off = [json.loads(line) for line in pipe.getvalue().splitlines() if line.strip()]
            self.assertIn({"cmd": "sensor", "on": False}, cmds_off)
            self.assertFalse(rt.on_host_line(json.dumps({"type": "front", "app": "Safari", "t": time.time()})))

            # wipe로 배운 것과 소금을 완전히 지울 수 있다
            self.assertTrue(rt.learned_api({"op": "wipe", "approve": True})["ok"])
            self.assertFalse(profile.db_path(str(self.ro)).exists())


class MomentMetricsVerificationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name).resolve()
        self.ro = self.base / ".ro"
        self.logs = self.base / "logs"

    def tearDown(self) -> None:
        activity.SENSOR.clear()
        self.tmp.cleanup()

    def test_metric_E2_zero_mid_task_interruptions_and_daily_cap_one(self) -> None:
        """E2: 입력 중·전체 화면·카메라/마이크·비밀 앱 중 2단계 토스트 끼어듦 = 0건."""
        rt = pet.PetRuntime(home=str(self.ro), log_dir=str(self.logs), map_path=str(self.ro / "map.json"), edition="mini")
        pipe = io.StringIO()
        rt.attach_host(pipe)
        rt.learned_api({"op": "first_run", "on": True})
        pipe.truncate(0)
        pipe.seek(0)

        now = 1_800_000_000.0
        # 1) 타이핑 중 (hid_idle < 2.5s)
        rt.on_host_line(json.dumps({"type": "front", "app": "Terminal", "fullscreen": False, "t": now}))
        for step in range(10):
            t = now + step * 0.5
            rt.on_host_line(json.dumps({"type": "idle", "seconds": 0.4, "t": t}))
            dec, nid = rt.nudge("dmg_installed", "Docker 앱이 설치돼 있어요", "치워두기", now=t)
            self.assertNotEqual(dec, tact.LEVEL2)
            self.assertIsNone(nid)

        # 2) 전체 화면 (fullscreen=True, 유휴 상태여도 2단계 토스트 금지)
        rt.on_host_line(json.dumps({"type": "idle", "seconds": 45.0, "t": now + 20}))
        rt.on_host_line(json.dumps({"type": "fullscreen", "active": True, "t": now + 20}))
        dec, nid = rt.nudge("dmg_installed", "Docker 앱이 설치돼 있어요", "치워두기", now=now + 21)
        self.assertEqual(dec, tact.LEVEL1)
        self.assertIsNone(nid)

        # 3) 카메라·마이크 사용 중 (capture=True)
        rt.on_host_line(json.dumps({"type": "fullscreen", "active": False, "t": now + 30}))
        rt.on_host_line(json.dumps({"type": "capture", "active": True, "t": now + 30}))
        dec, nid = rt.nudge("dmg_installed", "Docker 앱이 설치돼 있어요", "치워두기", now=now + 31)
        self.assertEqual(dec, tact.LEVEL1)
        self.assertIsNone(nid)

        # 4) 비밀 앱 (1Password)
        rt.on_host_line(json.dumps({"type": "capture", "active": False, "t": now + 40}))
        rt.on_host_line(json.dumps({"type": "front", "app": "1Password 8", "t": now + 40}))
        dec, nid = rt.nudge("dmg_installed", "Docker 앱이 설치돼 있어요", "치워두기", now=now + 41)
        self.assertEqual(dec, tact.DROP)
        self.assertIsNone(nid)

        # 여기까지 호스트로 나간 토스트 명령은 정확히 0건이어야 한다 (E2 = 0)
        toasts_busy = [json.loads(l) for l in pipe.getvalue().splitlines() if l.strip() and json.loads(l).get("cmd") == "toast"]
        self.assertEqual(len(toasts_busy), 0)

        # 5) 작업 경계(일반 창 + 유휴 45초)에서만 하루 딱 1번 나가고, 두 번째는 LEVEL1로 막힌다
        rt.on_host_line(json.dumps({"type": "front", "app": "Finder", "fullscreen": False, "t": now + 60}))
        rt.on_host_line(json.dumps({"type": "idle", "seconds": 45.0, "t": now + 60}))
        dec1, nid1 = rt.nudge("dmg_installed", "Docker 앱이 설치돼 있어요", "치워두기", now=now + 61)
        self.assertEqual(dec1, tact.LEVEL2)
        self.assertIsNotNone(nid1)

        dec2, nid2 = rt.nudge("duplicate_found", "다운로드에 중복 사본 3개가 있어요", "살펴보기", now=now + 120)
        self.assertEqual(dec2, tact.LEVEL1)
        self.assertIsNone(nid2)

    def test_metric_E4_zero_paths_or_filenames_in_memory_db(self) -> None:
        """E4: memory.db(및 WAL/SHM) 덤프 안에 실제 경로·사용자명·폴더명·파일명 문자열 = 0건."""
        secret_user = "choeyeongrog_secret_user"
        secret_folder = "연봉계약_기밀프로젝트_2026"
        secret_file = "김철수_최종급여명세서_v3.pdf"
        folder = self.base / secret_user / "Documents" / secret_folder
        dl = self.base / secret_user / "Downloads"
        folder.mkdir(parents=True)
        dl.mkdir(parents=True)

        moment.answer(True, str(self.ro), str(self.logs))
        for day in range(4):
            ts = 1_800_000_000 + day * 86400
            profile.observe("ext_home", ".pdf", folder, home=str(self.ro), now=ts)
            profile.observe("pick_folder", "문서", folder, home=str(self.ro), now=ts)
            profile.observe("app_band", profile.band(ts), "Preview", home=str(self.ro), now=ts)

        src_file = dl / secret_file
        src_file.write_text("급여 기밀 본문", encoding="utf-8")
        with mock.patch("pathlib.Path.home", return_value=self.base / secret_user):
            with journal.Batch("test", [dl, folder], str(self.ro), learn=True) as b:
                b.move(src_file, folder / secret_file)

        db_files = list(self.ro.glob("memory.db*"))
        self.assertTrue(db_files)
        raw_blob = b"".join(p.read_bytes() for p in db_files)
        for forbidden in (
            secret_user,
            secret_folder,
            secret_file,
            "김철수",
            "최종급여명세서",
            str(folder),
            str(self.base),
        ):
            self.assertNotIn(forbidden.encode("utf-8"), raw_blob, f"memory.db leaked {forbidden!r}")

    def test_metric_I3_idle_cpu_overhead_under_one_percent(self) -> None:
        """I3: 쉬는 중 런타임 CPU 시간 점유율 < 1%."""
        rt = pet.PetRuntime(home=str(self.ro), log_dir=str(self.logs), map_path=str(self.ro / "map.json"), edition="mini")
        _ = rt.snapshot()
        wall0 = time.perf_counter()
        cpu0 = time.process_time()
        time.sleep(0.5)
        cpu_pct = ((time.process_time() - cpu0) / (time.perf_counter() - wall0)) * 100.0
        self.assertLess(cpu_pct, 1.0, f"Idle PetRuntime CPU usage {cpu_pct:.3f}% >= 1%")

    def test_metric_P1_zero_unauthorized_network_paths(self) -> None:
        """P1: 업데이트·라이선스 외 외부 연결 코드 = 0건."""
        self.assertEqual(harden.network_offenders(), [])
        self.assertEqual(harden.license_net_scoped(), [])

if __name__ == "__main__":
    unittest.main()
