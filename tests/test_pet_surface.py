"""펫 서버가 여는 길: 꾸미기·메모·클립보드·집중만 있고, 파일·기록·연결 기능은 없다."""
import os

os.environ.setdefault("RO_LANG", "source")  # 화면 문구는 번역 전 원문으로 검사한다
import json
import tempfile
import unittest
import urllib.error
import urllib.request

from ro import pet


def _post(server, token, path, body):
    req = urllib.request.Request(
        f"http://127.0.0.1:{server.server_address[1]}{path}", data=json.dumps(body).encode(),
        headers={"X-Ro-Token": token, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


class PetSurfaceTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp(prefix="ro-edition-")
        self.rt = pet.PetRuntime(home=d, log_dir=d)
        self.server = pet.start_server(self.rt)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def test_function_endpoints_do_not_exist(self):
        for path in ("/api/engines", "/api/handoff/plan",
                     "/api/write_gate", "/api/activity", "/api/recall", "/api/records/plan", "/api/stage", "/api/license"):
            status, body = _post(self.server, self.rt.token, path, {})
            self.assertEqual(status, 404, path)
            self.assertFalse(body["ok"])

    def test_look_and_motion_endpoints_stay_open(self):
        self.assertEqual(_post(self.server, self.rt.token, "/api/prefs", {"material": "glass"})[0], 200)
        self.assertEqual(_post(self.server, self.rt.token, "/api/action", {"action": "breathe"})[0], 200)
        self.assertEqual(_post(self.server, self.rt.token, "/api/focus", {"on": True})[0], 200)
        self.assertEqual(_post(self.server, self.rt.token, "/api/notes", {"op": "get"})[0], 200)
        self.assertEqual(_post(self.server, self.rt.token, "/api/capture", {"kind": "text", "name": "메모", "text": "메모", "size": 2})[0], 404)
        self.assertEqual(_post(self.server, self.rt.token, "/api/organize/auto", {})[0], 404)   # 정리는 펫에서 뺐다

    def test_page_has_no_edition(self):
        self.assertNotRegex(pet.render_html("t", {}), r"edition-|__RO_EDITION__|pro-only|mini-only")

    def test_visible_design_copy_is_english(self):
        html = pet.render_html("t", {})
        for label in ("Material", "Color", "Size", "Clay", "Glass"):
            self.assertIn(label, html)
        # 꾸미기 화면(상단 바 + 스타일 탭)에는 한글이 남지 않는다. 기능 탭(V2)은 숨겨 둔 채 아직 한글이다.
        import re
        top = html[html.index('id="bubbleTop"'):html.index('id="paneSettings"')]
        style = html[html.index('id="paneSettings"'):html.index('id="toast"')]
        pet_ui = html[html.index('id="petWrap"'):html.index("<script>")]
        for part in (top, style, pet_ui):
            self.assertIsNone(re.search("[가-힣]", re.sub(r"<!--.*?-->", "", part, flags=re.S)))


if __name__ == "__main__":
    unittest.main()
