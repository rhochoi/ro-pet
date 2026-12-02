"""모션이 끊기지 않게 하는 약속의 회귀 검사(소스 계약). 실제 부드러움은 앱에서 눈으로 본다."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SWIFT = (ROOT / "ro/pet_mac.swift").read_text(encoding="utf-8")
JS = (ROOT / "ro/pet_ui/pet.js").read_text(encoding="utf-8")


class SmoothMotionContract(unittest.TestCase):
    def test_window_motion_runs_on_the_display_clock_not_timers(self):
        # 걷기·점프·낙하는 60Hz Timer(이벤트 추적 중 멈추고 박자가 흔들림)가 아니라 FrameDriver로 간다
        self.assertIn("final class FrameDriver", SWIFT)
        self.assertIn("CVDisplayLinkCreateWithActiveCGDisplays", SWIFT)
        for name in ("wanderDriver", "jumpDriver", "fallDriver"):
            self.assertRegex(SWIFT, rf"{name}\.start\s*\{{", name)
        self.assertNotRegex(SWIFT, r"Timer\.scheduledTimer\(withTimeInterval: 1\.0 / (60|120)\.0")

    def test_walk_follows_the_plan_by_real_time_and_brakes_instead_of_freezing(self):
        body = SWIFT[SWIFT.index("private func walkWindow"):SWIFT.index("// MARK: 상호작용 6종 감시")]
        self.assertNotIn("Int((CACurrentMediaTime() - t0) * 60)", body)   # 60Hz 칸으로 끊어 읽지 않는다
        self.assertIn("brake", body)                                      # 끼어들면 감속해 선다
        self.assertIn("snapped(", body)                                   # 화면 픽셀에 맞춘다

    def test_jump_squash_and_arc_share_one_start(self):
        body = SWIFT[SWIFT.index("jumpDriver.stop()"):SWIFT.index("private func queryCaretAndScoot")]
        self.assertIn("petScoot", body)
        self.assertRegex(body, r"evaluateJavaScript\([^\n]*petScoot[^\n]*\)\s*\{")   # 웹이 웅크린 시각을 기준으로 시작
        self.assertNotIn("asyncAfter", body)

    def test_drag_samples_carry_the_host_time(self):
        self.assertRegex(SWIFT, r"onHostDragMove\(\\\(clamped\.x\), \\\(-clamped\.y\), ")
        self.assertRegex(JS, r"window\.onHostDragMove = function\(x, y, hostMs\)")
        self.assertIn("dragClockOff", JS)


class StdinLockContract(unittest.TestCase):
    def test_host_never_reads_stdin_through_stdio(self):
        # readLine()/fgets는 읽는 내내 stdin의 flockfile 잠금을 쥔다. Sparkle의 XQuery(appcast 해석)가 같은 잠금을
        # 메인 스레드에서 기다려 '업데이트 확인 중'에서 앱이 영영 멈췄다(macOS 27.2에서 재현). read(2)로만 읽는다.
        code = "\n".join(line.split("//")[0] for line in SWIFT.splitlines())   # 주석 속 이름은 세지 않는다
        self.assertNotRegex(code, r"\breadLine\(|\bfgets\(|\bgetline\(")
        self.assertIn("Darwin.read(0,", SWIFT)


if __name__ == "__main__":
    unittest.main()
