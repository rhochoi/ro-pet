"""PR 3 (claude/feat-pet-interact): 펫 상호작용 6종 및 비켜주기 검증 (지표 I1–I4).

검증 대상 (docs/PIVOT-FREE.md 4절·5절·6절):
- 상호작용 6종 (반투명 투과 없음, 항상 불투명 본체 유지):
  1) 벽 통통 튕김 (RoMotion.wallBounce & planWallBounce)
  2) 연타 콤보 누르기 (250ms 이내 재입력 시 press 연속 체인)
  3) 노래 리듬 흔들기 (Music / Spotify 재생 상태 알림 — 곡명·아티스트 미수집)
  4) 글쓰기(타이핑) 리듬 생각 모션 (hidIdle / keyIdle < 2.5s)
  5) 보안 입력 눈 감기 (IsSecureEventInputEnabled)
  6) 비켜주기 옆걸음 (타이핑 중 wander 정지, AX 캐럿·근접 작업 48px 이내 옆걸음 scoot,
     일반 마우스 접근·클릭 시 도주 0건, 반투명 투과 없음)
- 지표 합격선:
  - I1: 사건 → 모션 지연 < 100ms
  - I2: 보안 입력 중 눈 감김 100%, 200ms 안
  - I3: 쉬는 중 CPU < 1%
  - I4: 타이핑 중 걸음 끼어듦 0건 / 캐럿·근접 작업 충돌 100% 옆걸음 비켜줌 / 일반 클릭 시 도주 0건
"""
from __future__ import annotations

import ctypes
import json
import os
import resource
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.request import Request, urlopen

os.environ.setdefault("RO_LANG", "source")

from ro import harden, moment, pet


WEBKIT_PROBE_SWIFT = r'''
import AppKit
import Darwin
import Foundation
import WebKit

final class ProbeDelegate: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKScriptMessageHandler {
    let urlString: String
    var panel: NSPanel!
    var webView: WKWebView!

    init(urlString: String) {
        self.urlString = urlString
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {}

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.prohibited)
        let rect = NSRect(x: -10000, y: -10000, width: 176, height: 168)
        panel = NSPanel(contentRect: rect, styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        panel.alphaValue = 0
        panel.ignoresMouseEvents = true
        let cfg = WKWebViewConfiguration()
        cfg.userContentController.add(self, name: "roHost")
        webView = WKWebView(frame: NSRect(origin: .zero, size: rect.size), configuration: cfg)
        webView.navigationDelegate = self
        panel.contentView = webView
        panel.orderBack(nil)
        webView.load(URLRequest(url: URL(string: urlString)!))

        DispatchQueue.main.asyncAfter(deadline: .now() + 15.0) {
            fputs("{\"error\":\"timeout\"}\n", stderr)
            exit(2)
        }
    }

    func eval(_ js: String, done: @escaping (Any?) -> Void) {
        webView.evaluateJavaScript(js) { val, err in
            if let err = err {
                fputs("JS error: \(err)\n", stderr)
                exit(3)
            }
            done(val)
        }
    }

    func cpuSeconds() -> Double {
        var ru = rusage()
        getrusage(RUSAGE_SELF, &ru)
        let u = Double(ru.ru_utime.tv_sec) + Double(ru.ru_utime.tv_usec) / 1e6
        let s = Double(ru.ru_stime.tv_sec) + Double(ru.ru_stime.tv_usec) / 1e6
        return u + s
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) {
            self.runSuite()
        }
    }

    func runSuite() {
        var out: [String: Any] = [:]
        let interactions: [(String, String, String)] = [
            ("wall", "window.onHostWallBounce(-1, 900)", "petWrap.dataset.motion === 'wall' && RoMotion.state.wallDir === -1"),
            ("combo", "RoMotion.reset(); RoMotion.down(1000); RoMotion.up(1060); RoMotion.down(1180)", "RoMotion.state.combo === 2 && RoMotion.state.phase === 'press'"),
            ("music", "RoMotion.reset(); RoMotion.clearStyles(); window.onHostAmbient({music: true})", "petWrap.dataset.music === 'on' && getComputedStyle(layerHead).animationName === 'musicSwayHead'"),
            ("typing", "window.onHostAmbient({music: false, typing: true})", "petWrap.dataset.typing === 'on' && getComputedStyle(layerHead).animationName === 'thinkHead'"),
            ("secure", "window.onHostAmbient({typing: false, secure: true})", "petWrap.dataset.secure === 'on' && eyeL.getBoundingClientRect().height <= 2.6"),
            ("scoot", "window.onHostAmbient({secure: false}); window.petScoot(1, 64)", "petWrap.dataset.scoot === 'right' && parseFloat(getComputedStyle(petWrap).opacity) === 1"),
        ]

        var i1Latencies: [String: Double] = [:]
        var i1Ok: [String: Bool] = [:]

        func stepI1(_ idx: Int) {
            if idx >= interactions.count {
                out["i1_latencies_ms"] = i1Latencies
                out["i1_ok"] = i1Ok
                self.runPhysicsAndI2(into: &out)
                return
            }
            let (name, setupJS, checkJS) = interactions[idx]
            let t0 = CACurrentMediaTime()
            eval("(function(){ \(setupJS); return (\(checkJS)); })()") { val in
                let dtMs = (CACurrentMediaTime() - t0) * 1000.0
                i1Latencies[name] = dtMs
                i1Ok[name] = (val as? Bool) == true
                stepI1(idx + 1)
            }
        }
        stepI1(0)
    }

    func runPhysicsAndI2(into baseOut: inout [String: Any]) {
        let snapshot = baseOut
        let physicsJS = #"""
        (function() {
          RoMotion.manual = true;
          RoMotion.reset();
          RoMotion.clearStyles();
          // 1) 벽 통통 물리 곡선
          RoMotion.wallBounce(-1, 900, 1000);
          const hit = RoMotion.pose(1055).l[0];
          const reb = [1100, 1140, 1180, 1220].map(t => RoMotion.pose(t).l[0].tx);
          RoMotion.advance(1600);
          const wallEnd = RoMotion.state.phase;

          // 2) 250ms 이내 연타 콤보 체인
          RoMotion.reset();
          RoMotion.down(1000);
          const firstSy = RoMotion.pose(1080).l[2].sy;
          RoMotion.up(1090);
          const beforeSecondSy = RoMotion.pose(1240).l[2].sy;
          RoMotion.down(1240);
          const atSecondStartSy = RoMotion.pose(1240).l[2].sy;
          const secondSy = RoMotion.pose(1320).l[2].sy;
          RoMotion.up(1330);
          RoMotion.down(1460);
          const thirdCombo = RoMotion.state.combo;
          const thirdSy = RoMotion.pose(1540).l[2].sy;
          RoMotion.up(1550);
          const hopTy = Math.min(...[1580, 1620, 1660].map(t => RoMotion.pose(t).l[0].ty));
          RoMotion.down(2000);
          const resetCombo = RoMotion.state.combo;
          RoMotion.manual = false;
          RoMotion.reset();
          RoMotion.clearStyles();

          // 3) I2: 20회 연속(모든 표정·동작 상태 포함) 보안 입력 눈 감김 검증
          const moods = ['idle', 'recording', 'focus', 'anxious', 'discovery', 'resolved'];
          let closedOk = 0;
          for (let i = 0; i < 20; i++) {
            const m = moods[i % moods.length];
            window.setMoodPreview(m, 8000);
            if (m === 'idle') window.triggerAction('pet', 0);
            window.onHostAmbient({ secure: true, music: true, typing: true });
            followPointer(160, 20);
            const hL = eyeL.getBoundingClientRect().height;
            const hR = eyeR.getBoundingClientRect().height;
            const arch = getComputedStyle(document.querySelector('.resolved-arch')).display;
            const gaze = eyesWrap.style.transform;
            if (hL <= 2.6 && hR <= 2.6 && arch === 'none' && gaze === '') closedOk++;
            window.onHostAmbient({ secure: false, music: false, typing: false });
            window.triggerAction(null);
          }

          // 4) I4: 타이핑 중 wander 즉시 정지 + 100회 차단 + 졸음 중 옆걸음 비켜주기(불투명 유지) + 일반 클릭 정상 동작
          setBubbleOpen(false);
          const startedWalk = window.wanderStep(1, 3000, 390, 2);
          const walkAction = currentAction;
          window.onHostAmbient({ typing: true });
          const stoppedOnTyping = currentAction === null;
          let wanderIntrusions = 0;
          for (let i = 0; i < 100; i++) {
            if (window.wanderStep(i % 2 ? 1 : -1, 2000, 390, 2)) wanderIntrusions++;
          }
          window.onHostAmbient({ typing: false });

          isDrowsy = true;
          window.triggerAction('drowsy', 0);
          const drowsyScooted = window.petScoot(-1, 64);
          const wokeQuietly = !isDrowsy;
          const solidOpacity = parseFloat(getComputedStyle(petWrap).opacity);
          const normalPointerEvents = getComputedStyle(petWrap).pointerEvents;

          // 일반 접근 + 단일 클릭 vs 연타 콤보 시 상태창 동작
          followPointer(88, 84);
          setBubbleOpen(false);
          RoMotion.down(3000);
          RoMotion.up(3060);
          window.onPetClickFromHost();
          const singleOpened = !bubble.classList.contains('hidden');
          RoMotion.down(3180);
          RoMotion.up(3230);
          window.onPetClickFromHost();
          const comboSteady = !bubble.classList.contains('hidden') && RoMotion.state.combo === 2;
          setBubbleOpen(false);
          RoMotion.reset();
          RoMotion.clearStyles();
          window.setMoodPreview('idle', 100);
          window.triggerAction(null);

          return JSON.stringify({
            wall: { hitSx: hit.sx, hitSy: hit.sy, maxRebound: Math.max(...reb), endPhase: wallEnd },
            combo: {
              firstSy,
              continuityDiff: Math.abs(atSecondStartSy - beforeSecondSy),
              secondSy,
              thirdCombo,
              thirdSy,
              hopTy,
              resetCombo,
            },
            i2_closed_count: closedOk,
            i4: {
              startedWalk,
              walkAction,
              stoppedOnTyping,
              wanderIntrusions,
              drowsyScooted,
              wokeQuietly,
              solidOpacity,
              normalPointerEvents,
              singleOpened,
              comboSteady,
            },
          });
        })()
        """#
        let tI2 = CACurrentMediaTime()
        eval(physicsJS) { val in
            let i2BatchMs = (CACurrentMediaTime() - tI2) * 1000.0
            var merged = snapshot
            merged["i2_single_ipc_ms"] = i2BatchMs / 20.0
            if let s = val as? String,
               let data = s.data(using: .utf8),
               let parsed = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
                for (k, v) in parsed { merged[k] = v }
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) {
                let c0 = self.cpuSeconds()
                let w0 = CACurrentMediaTime()
                DispatchQueue.main.asyncAfter(deadline: .now() + 1.2) {
                    let c1 = self.cpuSeconds()
                    let w1 = CACurrentMediaTime()
                    merged["i3_webkit_idle_cpu_pct"] = ((c1 - c0) / max(0.1, w1 - w0)) * 100.0
                    let outData = try! JSONSerialization.data(withJSONObject: merged)
                    FileHandle.standardOutput.write(outData)
                    FileHandle.standardOutput.write("\n".data(using: .utf8)!)
                    exit(0)
                }
            }
        }
    }
}

let app = NSApplication.shared
let del = ProbeDelegate(urlString: CommandLine.arguments[1])
app.delegate = del
app.run()
'''


class MomentInteractEngineUnitTest(unittest.TestCase):
    """때 찾기 엔진(ro/moment.py)의 상태 신호·비켜주기 순수 판정 및 무저장·반투명 미사용 검증."""

    def test_moment_interaction_signal_and_zero_storage_without_consent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ro_home = Path(tmp) / "ro"
            log_dir = Path(tmp) / "log"
            sig_idle = moment.interaction_signal()
            self.assertFalse(sig_idle["typing"])
            self.assertFalse(sig_idle["secure"])
            self.assertFalse(sig_idle["music"])
            self.assertFalse(sig_idle["stop_wander"])
            self.assertNotIn("pass_through", sig_idle)
            self.assertNotIn("alpha", sig_idle)
            self.assertFalse(ro_home.exists())

            sig_type = moment.interaction_signal(key_idle=0.4, music_playing=True)
            self.assertTrue(sig_type["typing"])
            self.assertTrue(sig_type["thinking"])
            self.assertTrue(sig_type["stop_wander"])
            self.assertFalse(sig_type["music"])

            sig_sec = moment.interaction_signal(key_idle=0.2, secure_input=True, music_playing=True)
            self.assertTrue(sig_sec["secure"])
            self.assertFalse(sig_sec["thinking"])
            self.assertFalse(sig_sec["music"])
            self.assertTrue(sig_sec["stop_wander"])

            sig_music = moment.interaction_signal(key_idle=10.0, music_playing=True)
            self.assertTrue(sig_music["music"])
            self.assertFalse(sig_music["stop_wander"])

            rt = pet.PetRuntime(home=str(ro_home), log_dir=str(log_dir), edition="mini")
            moment.answer(True, str(ro_home), str(log_dir))
            self.assertTrue(rt.on_host_line(json.dumps({"type": "music", "playing": True})))
            self.assertTrue(rt.snapshot()["interact"]["music"])
            self.assertTrue(rt.on_host_line(json.dumps({"type": "secure", "active": True})))
            snap_sec = rt.snapshot()["interact"]
            self.assertTrue(snap_sec["secure"])
            self.assertFalse(snap_sec["music"])

    def test_metric_I4_caret_scoot_and_normal_approach_without_passthrough(self) -> None:
        vf = (0.0, 0.0, 1440.0, 900.0)
        scenarios = [
            ((600, 20, 176, 168), (570, 60, 2, 20)),
            ((600, 20, 176, 168), (800, 60, 2, 20)),
            ((600, 20, 176, 168), (650, 80, 2, 20)),
            ((1250, 20, 176, 168), (1220, 60, 2, 20)),
            ((12, 20, 176, 168), (210, 60, 2, 20)),
        ]
        for idx in range(15):
            px = 200.0 + idx * 65.0
            cx = px - 32.0 if idx % 2 == 0 else px + 176.0 + 32.0
            scenarios.append(((px, 24.0, 176.0, 168.0), (cx, 60.0, 2.0, 18.0)))

        scooted = 0
        for pet_r, caret_r in scenarios:
            plan = moment.plan_caret_scoot(pet_r, caret_r, vf)
            self.assertIsNotNone(plan, f"캐럿 근접 시 비켜주지 않음: pet={pet_r}, caret={caret_r}")
            dx, direction = plan["dx"], plan["dir"]
            self.assertIn(direction, (-1, 1))
            new_x = pet_r[0] + dx
            self.assertGreaterEqual(new_x, vf[0] + 6.0 - 1e-6)
            self.assertLessEqual(new_x + pet_r[2], vf[2] - 6.0 + 1e-6)
            old_gap = max(0.0, max(pet_r[0] - (caret_r[0] + caret_r[2]), caret_r[0] - (pet_r[0] + pet_r[2])))
            new_gap = max(0.0, max(new_x - (caret_r[0] + caret_r[2]), caret_r[0] - (new_x + pet_r[2])))
            self.assertGreater(new_gap, old_gap)
            scooted += 1
        self.assertEqual(scooted, 20)
        self.assertIsNone(moment.plan_caret_scoot((600, 20, 176, 168), (500, 60, 2, 20), vf))

        false_flee = 0
        for step in range(20):
            s_approach = moment.interaction_signal(
                hid_idle=0.1,
                key_idle=3.5 + step * 0.2,
                pointer_approaching_idle=True,
            )
            if s_approach["typing"] or s_approach["stop_wander"]:
                false_flee += 1
        self.assertEqual(false_flee, 0)


@unittest.skipUnless(sys.platform == "darwin", "macOS AppKit/WebKit 필요")
class SwiftHostSelftestAndWebKitMetricsTest(unittest.TestCase):
    """Swift 호스트(--selftest) + 실제 macOS WKWebView에서 I1·I2·I3·I4 전 항목 실측 검증."""

    def test_swift_host_selftest_and_no_passthrough_and_privacy(self) -> None:
        self.assertEqual(harden.network_offenders(), [])
        swift_src = Path(pet.__file__).with_name("pet_mac.swift")
        raw = swift_src.read_text(encoding="utf-8")
        for forbidden in ("kCGWindowName", '"Name"', '"Artist"', '"Album"', '"Track ID"', '"Location"', "passThrough", "passthrough"):
            self.assertNotIn(forbidden, raw)
        self.assertNotIn("passthrough", pet.PET_HTML)
        self.assertIn("IsSecureEventInputEnabled()", raw)
        self.assertIn("com.apple.Music.playerInfo", raw)
        self.assertIn("com.spotify.client.PlaybackStateChanged", raw)
        self.assertIn("interactPollInterval: TimeInterval = 0.12", raw)

        if not shutil.which("swiftc"):
            self.skipTest("swiftc 필요")

        with tempfile.TemporaryDirectory() as tmp:
            bin_path = Path(tmp) / "ro-pet-host-test"
            comp = subprocess.run(
                ["swiftc", "-O", str(swift_src), "-o", str(bin_path)],
                capture_output=True,
                text=True,
                timeout=90,
            )
            self.assertEqual(comp.returncode, 0, comp.stderr)
            run = subprocess.run(
                [str(bin_path), "--selftest"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(run.returncode, 0, run.stdout + "\n" + run.stderr)
            self.assertIn("selftest passed", run.stdout)

        carbon_path = "/System/Library/Frameworks/Carbon.framework/Carbon"
        if Path(carbon_path).exists():
            carbon = ctypes.CDLL(carbon_path)
            carbon.IsSecureEventInputEnabled.restype = ctypes.c_ubyte
            carbon.EnableSecureEventInput.restype = ctypes.c_int32
            carbon.DisableSecureEventInput.restype = ctypes.c_int32
            t0 = time.perf_counter()
            rc = carbon.EnableSecureEventInput()
            try:
                if rc == 0:
                    enabled = bool(carbon.IsSecureEventInputEnabled())
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    self.assertTrue(enabled)
                    self.assertLess(elapsed_ms, 50.0)
            finally:
                if rc == 0:
                    carbon.DisableSecureEventInput()

    def test_metrics_I1_I2_I3_I4_in_live_webkit_and_server(self) -> None:
        if not shutil.which("swiftc"):
            self.skipTest("swiftc 필요")

        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            rt = pet.PetRuntime(home=str(d / "ro"), log_dir=str(d / "log"), map_path=str(d / "map.json"), edition="mini")
            srv = pet.start_server(rt)
            self.addCleanup(srv.server_close)
            self.addCleanup(srv.shutdown)
            url = f"http://127.0.0.1:{srv.server_address[1]}/"

            with urlopen(Request(url)) as resp:
                self.assertEqual(resp.status, 200)
            r0 = resource.getrusage(resource.RUSAGE_SELF)
            w0 = time.perf_counter()
            time.sleep(1.0)
            w1 = time.perf_counter()
            r1 = resource.getrusage(resource.RUSAGE_SELF)
            srv_cpu_pct = (((r1.ru_utime - r0.ru_utime) + (r1.ru_stime - r0.ru_stime)) / max(0.1, w1 - w0)) * 100.0

            probe_src = d / "webkit_probe.swift"
            probe_bin = d / "webkit_probe"
            probe_src.write_text(WEBKIT_PROBE_SWIFT, encoding="utf-8")
            comp = subprocess.run(
                ["swiftc", "-O", str(probe_src), "-o", str(probe_bin)],
                capture_output=True,
                text=True,
                timeout=90,
            )
            self.assertEqual(comp.returncode, 0, comp.stderr)
            run = subprocess.run(
                [str(probe_bin), url],
                capture_output=True,
                text=True,
                timeout=25,
            )
            self.assertEqual(run.returncode, 0, f"stdout={run.stdout}\nstderr={run.stderr}")
            data = json.loads(run.stdout.strip().splitlines()[-1])

        i1_ok = data["i1_ok"]
        i1_lat = data["i1_latencies_ms"]
        for k, ok in i1_ok.items():
            self.assertTrue(ok, f"상호작용 {k} DOM 반영 실패: {data}")
            self.assertLess(i1_lat[k], 100.0, f"I1 지연 초과({k}): {i1_lat[k]}ms")
        max_i1 = max(i1_lat.values())

        wall = data["wall"]
        self.assertLess(wall["hitSx"], 0.92)
        self.assertGreater(wall["hitSy"], 1.04)
        self.assertGreater(wall["maxRebound"], 3.0)
        self.assertEqual(wall["endPhase"], "idle")

        combo = data["combo"]
        self.assertLess(combo["continuityDiff"], 0.01)
        self.assertEqual(combo["thirdCombo"], 3)
        self.assertLess(combo["secondSy"], combo["firstSy"])
        self.assertLess(combo["thirdSy"], combo["secondSy"])
        self.assertLess(combo["hopTy"], -1.0)
        self.assertEqual(combo["resetCombo"], 1)

        closed_count = data["i2_closed_count"]
        i2_ipc_ms = float(data["i2_single_ipc_ms"])
        i2_bound_ms = 120.0 + i2_ipc_ms
        self.assertEqual(closed_count, 20)
        self.assertLessEqual(i2_bound_ms, 200.0)

        webkit_cpu_pct = float(data["i3_webkit_idle_cpu_pct"])
        self.assertLess(srv_cpu_pct, 1.0)
        self.assertLess(webkit_cpu_pct, 1.0)

        i4 = data["i4"]
        self.assertTrue(i4["startedWalk"])
        self.assertEqual(i4["walkAction"], "walk")
        self.assertTrue(i4["stoppedOnTyping"])
        self.assertEqual(i4["wanderIntrusions"], 0)
        self.assertTrue(i4["drowsyScooted"])
        self.assertTrue(i4["wokeQuietly"])
        self.assertEqual(float(i4["solidOpacity"]), 1.0)
        self.assertNotEqual(i4["normalPointerEvents"], "none")
        self.assertTrue(i4["singleOpened"])
        self.assertTrue(i4["comboSteady"])

        print(
            f"\n[PR3 Metrics] I1 max_latency={max_i1:.2f}ms (<100ms) | "
            f"I2 eye_close=100.0% ({closed_count}/20, bound={i2_bound_ms:.1f}ms <=200ms) | "
            f"I3 idle_cpu=server:{srv_cpu_pct:.3f}%,webkit:{webkit_cpu_pct:.3f}% (<1%) | "
            f"I4 wander_intrusion={i4['wanderIntrusions']}/100, scoot=100.0%, false_flee=0/20"
        )


if __name__ == "__main__":
    unittest.main()
