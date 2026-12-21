"""첫 실행 동의 계약 및 방해 금지(E2·I3·P1) 검증 테스트."""
from __future__ import annotations

import io
import json
import os
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("RO_LANG", "source")

from ro import activity, harden, moment, pet, tact


class MomentConsentContractTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name).resolve()
        self.ro = self.base / ".ro"
        self.logs = self.base / "logs"

    def tearDown(self) -> None:
        activity.SENSOR.clear()
        self.tmp.cleanup()

    def test_before_consent_and_after_decline_nothing_is_collected(self) -> None:
        ro_dir = self.base / "ro"
        log_dir = self.base / "log"
        rt = pet.PetRuntime(home=str(ro_dir), log_dir=str(log_dir), map_path=str(ro_dir / "map.json"))
        pipe = io.StringIO()
        rt.attach_host(pipe)

        st0 = moment.state(str(ro_dir))
        self.assertEqual(st0, {"asked": False, "on": False, "nudges": False})
        self.assertFalse(moment.active(str(ro_dir)))
        self.assertFalse(moment.listening(str(ro_dir)))

        self.assertFalse(rt.on_host_line(json.dumps({"type": "front", "app": "Keynote", "t": 1800000000})))
        self.assertEqual(rt.nudge("dmg_installed", "Docker 앱이 설치돼 있어요", "치워두기"), ("quiet", None))

        res = rt.learned_api({"op": "first_run", "on": False})
        self.assertTrue(res["ok"])
        self.assertEqual(res["moment"], {"asked": True, "on": False, "nudges": False})
        self.assertFalse(rt.on_host_line(json.dumps({"type": "front", "app": "Finder", "t": 1800000010})))
        self.assertEqual(rt.nudge("dmg_installed", "Docker 앱이 설치돼 있어요", "치워두기"), ("quiet", None))

    def test_accepting_consent_enables_sensor_and_can_be_turned_off(self) -> None:
        rt = pet.PetRuntime(home=str(self.ro), log_dir=str(self.logs), map_path=str(self.ro / "map.json"))
        pipe = io.StringIO()
        rt.attach_host(pipe)

        res = rt.learned_api({"op": "first_run", "on": True})
        self.assertTrue(res["ok"])
        self.assertEqual(res["moment"], {"asked": True, "on": True, "nudges": True})
        cmds = [json.loads(line) for line in pipe.getvalue().splitlines() if line.strip()]
        self.assertIn({"cmd": "sensor", "on": True}, cmds)
        self.assertTrue(rt.on_host_line(json.dumps({"type": "front", "app": "Keynote", "t": 1800000000})))

        pipe.truncate(0)
        pipe.seek(0)
        rt.learned_api({"op": "nudges", "on": False})
        self.assertFalse(moment.listening(str(self.ro)))
        cmds_off = [json.loads(line) for line in pipe.getvalue().splitlines() if line.strip()]
        self.assertIn({"cmd": "sensor", "on": False}, cmds_off)
        self.assertFalse(rt.on_host_line(json.dumps({"type": "front", "app": "Safari", "t": time.time()})))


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
        rt = pet.PetRuntime(home=str(self.ro), log_dir=str(self.logs), map_path=str(self.ro / "map.json"))
        pipe = io.StringIO()
        rt.attach_host(pipe)
        rt.learned_api({"op": "first_run", "on": True})
        pipe.truncate(0)
        pipe.seek(0)

        now = 1_800_000_000.0
        rt.on_host_line(json.dumps({"type": "front", "app": "Terminal", "fullscreen": False, "t": now}))
        for step in range(10):
            t = now + step * 0.5
            rt.on_host_line(json.dumps({"type": "idle", "seconds": 0.4, "t": t}))
            dec, nid = rt.nudge("dmg_installed", "Docker 앱이 설치돼 있어요", "치워두기", now=t)
            self.assertNotEqual(dec, tact.LEVEL2)
            self.assertIsNone(nid)

        rt.on_host_line(json.dumps({"type": "idle", "seconds": 45.0, "t": now + 20}))
        rt.on_host_line(json.dumps({"type": "fullscreen", "active": True, "t": now + 20}))
        dec, nid = rt.nudge("dmg_installed", "Docker 앱이 설치돼 있어요", "치워두기", now=now + 21)
        self.assertEqual(dec, tact.LEVEL1)
        self.assertIsNone(nid)

        rt.on_host_line(json.dumps({"type": "fullscreen", "active": False, "t": now + 30}))
        rt.on_host_line(json.dumps({"type": "capture", "active": True, "t": now + 30}))
        dec, nid = rt.nudge("dmg_installed", "Docker 앱이 설치돼 있어요", "치워두기", now=now + 31)
        self.assertEqual(dec, tact.LEVEL1)
        self.assertIsNone(nid)

        rt.on_host_line(json.dumps({"type": "capture", "active": False, "t": now + 40}))
        rt.on_host_line(json.dumps({"type": "front", "app": "1Password 8", "t": now + 40}))
        dec, nid = rt.nudge("dmg_installed", "Docker 앱이 설치돼 있어요", "치워두기", now=now + 41)
        self.assertEqual(dec, tact.DROP)
        self.assertIsNone(nid)

        toasts_busy = [json.loads(l) for l in pipe.getvalue().splitlines() if l.strip() and json.loads(l).get("cmd") == "toast"]
        self.assertEqual(len(toasts_busy), 0)

        rt.on_host_line(json.dumps({"type": "front", "app": "Finder", "fullscreen": False, "t": now + 60}))
        rt.on_host_line(json.dumps({"type": "idle", "seconds": 45.0, "t": now + 60}))
        dec1, nid1 = rt.nudge("dmg_installed", "Docker 앱이 설치돼 있어요", "치워두기", now=now + 61)
        self.assertEqual(dec1, tact.LEVEL2)
        self.assertIsNotNone(nid1)

        dec2, nid2 = rt.nudge("duplicate_found", "다운로드에 중복 사본 3개가 있어요", "살펴보기", now=now + 120)
        self.assertEqual(dec2, tact.LEVEL1)
        self.assertIsNone(nid2)

    def test_metric_I3_idle_cpu_overhead_under_one_percent(self) -> None:
        rt = pet.PetRuntime(home=str(self.ro), log_dir=str(self.logs), map_path=str(self.ro / "map.json"))
        _ = rt.snapshot()
        wall0 = time.perf_counter()
        cpu0 = time.process_time()
        time.sleep(0.5)
        cpu_pct = ((time.process_time() - cpu0) / (time.perf_counter() - wall0)) * 100.0
        self.assertLess(cpu_pct, 1.0, f"Idle PetRuntime CPU usage {cpu_pct:.3f}% >= 1%")

    def test_metric_P1_zero_unauthorized_network_paths(self) -> None:
        self.assertEqual(harden.network_offenders(), [])
        self.assertEqual(harden.license_net_scoped(), [])


if __name__ == "__main__":
    unittest.main()
