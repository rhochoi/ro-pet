import os

os.environ.setdefault("RO_LANG", "source")  # 화면 문구는 번역 전 원문으로 검사한다
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from ro import config, log, pet


class AmbientTest(unittest.TestCase):
    def test_body_size_never_follows_record_count(self):
        self.assertNotIn("base_px", pet.ambient_state(500, 20))
        self.assertNotIn("--base-px", pet.PET_HTML)

    def test_time_band_focus_and_attention(self):
        self.assertEqual(pet.ambient_state(0, 9)["label"], "Morning · 0")
        self.assertEqual(pet.ambient_state(12, 14)["band"], "Afternoon")
        self.assertEqual(pet.ambient_state(26, 21)["band"], "Evening")
        a = pet.ambient_state(3, 10, focus=True, held=7, attention=True)
        self.assertEqual((a["focus"], a["held"], a["attention"]), (True, 7, True))
        self.assertEqual(pet.ambient_state(3, 10, focus=False, held=7)["held"], 0)


class StateWaitTest(unittest.TestCase):
    def setUp(self):
        self.rt = mock.Mock(token="test-token", snapshot=mock.Mock(return_value={"mood": "idle"}),
                            state_signal=pet.StateSignal())

    def request_state(self, query="", token=True, host="127.0.0.1:12345"):
        # 실제 GET 핸들러를 호출하되 소켓만 생략한다.
        handler_class = pet.make_handler(self.rt)
        handler = handler_class.__new__(handler_class)
        handler.path = "/api/state" + query
        handler.headers = {"Host": host, "X-Ro-Token": self.rt.token if token else ""}
        handler.server = SimpleNamespace(server_address=("127.0.0.1", 12345))
        handler._send_json = mock.Mock()
        handler.do_GET()
        return handler._send_json.call_args.args

    def get_state(self, query=""):
        status, state = self.request_state(query)
        self.assertEqual(status, 200)
        return state

    def test_state_version_and_immediate_responses(self):
        with mock.patch.object(self.rt, "snapshot", return_value={"mood": "idle", "counts": {}}), \
                mock.patch("ro.pet.time.sleep") as sleep:
            first = self.get_state()
            self.assertEqual(len(first["version"]), 16)
            self.assertEqual(self.get_state("?wait=old"), first)
            # 삽입 순서가 달라도 정렬한 snapshot의 버전은 같다.
            self.rt.snapshot.return_value = {"counts": {}, "mood": "idle"}
            self.assertEqual(self.get_state(), first)
            sleep.assert_not_called()
        self.assertTrue(pet.ThreadingHTTPServer.daemon_threads)

    def test_state_wait_returns_changed_snapshot(self):
        with mock.patch.object(self.rt, "snapshot", return_value={"mood": "idle"}) as snapshot, \
                mock.patch.object(pet, "STATE_WAIT_INTERVAL", 0.02), \
                mock.patch.object(pet, "STATE_WAIT_TIMEOUT", 1.0):
            first = self.get_state()
            timer = threading.Timer(0.08, lambda: setattr(snapshot, "return_value", {"mood": "recording"}))
            start = time.monotonic()
            timer.start()
            try:
                changed = self.get_state("?wait=" + first["version"])
            finally:
                timer.join()
            self.assertLess(time.monotonic() - start, 0.7)
            self.assertGreaterEqual(snapshot.call_count, 3)
            self.assertEqual(changed["mood"], "recording")
            self.assertNotEqual(changed["version"], first["version"])

    def test_state_wait_wakes_on_signal_without_waiting_for_the_interval(self):
        """POST·호스트 줄이 신호를 보내면 2초 간격을 기다리지 않고 바로 새 상태를 돌려준다(AUD-05)."""
        with mock.patch.object(self.rt, "snapshot", return_value={"mood": "idle"}) as snapshot, \
                mock.patch.object(pet, "STATE_WAIT_INTERVAL", 5.0), \
                mock.patch.object(pet, "STATE_WAIT_TIMEOUT", 10.0):
            first = self.get_state()

            def change():
                snapshot.return_value = {"mood": "recording"}
                self.rt.state_signal.notify()
            timer = threading.Timer(0.1, change)
            start = time.monotonic()
            timer.start()
            try:
                changed = self.get_state("?wait=" + first["version"])
            finally:
                timer.join()
            self.assertLess(time.monotonic() - start, 1.0)   # 간격(5초)이 아니라 신호로 깼다
            self.assertEqual(changed["mood"], "recording")
            self.assertLessEqual(snapshot.call_count, 3)    # 첫 GET 1 + 대기 중 2(처음·깬 뒤)

    def test_signal_wait_returns_on_timeout_and_misses_nothing_before_it(self):
        sig = pet.StateSignal()
        gen = sig.gen
        sig.notify()                       # 기다리기 전에 온 신호도 놓치지 않는다
        self.assertTrue(sig.wait(gen, 5.0))
        start = time.monotonic()
        self.assertFalse(sig.wait(sig.gen, 0.05))
        self.assertGreaterEqual(time.monotonic() - start, 0.05)

    def test_state_wait_timeout_returns_current_snapshot(self):
        with mock.patch.object(self.rt, "snapshot", return_value={"mood": "idle"}), \
                mock.patch.object(pet, "STATE_WAIT_INTERVAL", 0.02), \
                mock.patch.object(pet, "STATE_WAIT_TIMEOUT", 0.12):
            first = self.get_state()
            start = time.monotonic()
            self.assertEqual(self.get_state("?wait=" + first["version"]), first)
            elapsed = time.monotonic() - start
            self.assertGreaterEqual(elapsed, 0.12)
            self.assertLess(elapsed, 0.7)

    def test_cancelled_state_response_does_not_log_an_error(self):
        with mock.patch("ro.pet.log.append") as append:
            handler_class = pet.make_handler(self.rt)
            handler = handler_class.__new__(handler_class)
            handler.path = "/api/state"
            handler.headers = {"Host": "127.0.0.1:12345", "X-Ro-Token": self.rt.token}
            handler.server = SimpleNamespace(server_address=("127.0.0.1", 12345))
            for error in (BrokenPipeError, ConnectionResetError):
                handler._send_json = mock.Mock(side_effect=error)
                handler.do_GET()
            append.assert_not_called()

    def test_state_wait_still_requires_token_and_host(self):
        first = self.get_state()
        with mock.patch.object(self.rt, "snapshot") as snapshot:
            query = "?wait=" + first["version"]
            self.assertEqual(self.request_state(query, token=False)[0], 403)
            self.assertEqual(self.request_state(query, host="evil.example")[0], 403)
            snapshot.assert_not_called()


class ApiFlowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        self.rt = pet.PetRuntime(home=d, log_dir=d)
        self.server = pet.start_server(self.rt)
        self.base = "http://127.0.0.1:%d" % self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def post(self, path, body=None, token=None):
        req = Request(self.base + path, data=json.dumps(body or {}).encode(),
                      headers={"X-Ro-Token": token or self.rt.token, "Content-Type": "application/json"})
        return json.loads(urlopen(req).read())

    def test_removed_ask_endpoints_are_404(self):
        for path in ("/api/ask/preview", "/api/ask", "/api/ask/cancel", "/api/feedback", "/api/learn", "/api/clear"):
            req = Request(self.base + path, data=json.dumps({"question": "q"}).encode(),
                          headers={"X-Ro-Token": self.rt.token, "Content-Type": "application/json"})
            with self.assertRaises(HTTPError) as ctx:
                urlopen(req)
            self.assertEqual(ctx.exception.code, 404, path)

    def test_stats_counts_today_kinds(self):
        log.append("note", "메모 하나", log_dir=self.tmp.name)
        log.append("note", "메모 둘", log_dir=self.tmp.name)
        log.append("pet", "펫 시작", log_dir=self.tmp.name)
        self.assertEqual([list(r) for r in self.rt.snapshot()["stats"]], [["note", 2], ["pet", 1]])

    def test_audit_findings_alarm_the_pet(self):
        """P0-1(2026-11-29): 감사 경고가 있으면 표정과 '살펴볼 일'로 알린다."""
        os.chmod(self.tmp.name, 0o755)
        self.rt._disk_cache = None
        st = self.rt.snapshot()
        self.assertEqual((st["mood"], st["ambient"]["attention"]), ("anxious", True))
        self.assertTrue(st["attention_items"])

    def test_focus_flow(self):
        self.assertTrue(self.post("/api/focus", {"on": True})["focus"])
        log.append("note", "집중 중 기록", log_dir=self.tmp.name)
        amb = self.rt.snapshot()["ambient"]
        self.assertEqual((amb["focus"], amb["held"]), (True, 1))

    def test_notes_rejects_bad_token(self):
        r = self.post("/api/notes", {"op": "get"})
        self.assertTrue(r["ok"])
        with self.assertRaises(HTTPError):
            self.post("/api/notes", {"op": "get"}, token="wrong")


if __name__ == "__main__":
    unittest.main()
