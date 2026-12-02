"""388×760 펫 패널 회귀 검사. playwright/chromium이 없으면 건너뛴다."""
import os

os.environ.setdefault("RO_LANG", "source")  # 화면 문구는 번역 전 원문으로 검사한다
import os
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit

from ro import log, mapper, pet
from tests._pet_browser import launch_chromium

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # 선택 의존성
    sync_playwright = None


@unittest.skipUnless(sync_playwright, "playwright/chromium 필요")
class PetLayoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.addClassCleanup(cls.pw.stop)
        cls.browser = launch_chromium(cls.pw)
        cls.addClassCleanup(cls.browser.close)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        for i in range(3):
            log.append("note", f"ro.bot 샘플 기록 {i}", log_dir=cls.tmp.name)
        mp = str(Path(cls.tmp.name) / "map.json")
        mapper.save_map({"projects": [{"name": "ro.bot", "path": cls.tmp.name, "languages": [], "git": None}],
                         "tools": {}}, mp)
        cls.rt = pet.PetRuntime(home=cls.tmp.name, log_dir=cls.tmp.name, map_path=mp)
        cls.fs = tempfile.TemporaryDirectory()  # 정리 대상은 감사 대상 밖에 둔다
        cls.addClassCleanup(cls.fs.cleanup)
        cls.org_root = Path(cls.fs.name).resolve() / "downloads"
        cls.org_root.mkdir()
        (cls.org_root / "pic.png").write_text("IMG")
        os.utime(cls.org_root / "pic.png", (1, 1))
        cls.rt.organize_root = str(cls.org_root)
        cls.rt.organize_dest = str(Path(cls.fs.name).resolve() / "sorted")
        cls.server = pet.start_server(cls.rt)
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.server.shutdown)
        cls.url = "http://127.0.0.1:%d/" % cls.server.server_address[1]

    def open_page(self):
        ctx = self.browser.new_context(viewport={"width": 388, "height": 760}, reduced_motion="reduce")
        self.addCleanup(ctx.close)
        page = ctx.new_page()
        page.goto(self.url)
        page.wait_for_selector("#stage")
        page.evaluate("setBubbleOpen(true)")
        page.wait_for_selector("#paneSettings", state="visible")
        return page

    def test_failed_prefs_save_reverts_the_screen(self):
        page = self.open_page()
        before = page.evaluate("document.body.className")
        page.route("**/api/prefs", lambda route: route.fulfill(status=200, body='{"ok":false}',
                                                               content_type="application/json"))
        page.click('[data-mat="glass"]')
        page.wait_for_function("document.querySelector('#toast').innerText.includes('reverted')")
        self.assertEqual(set(page.evaluate("document.body.className").split()), set(before.split()))

    def test_reopened_panel_stays_inside_after_dragging_pet(self):
        page = self.open_page()
        page.click("#closeBtn")
        bb = page.locator(".ro-bot").bounding_box()
        page.mouse.move(bb["x"] + 20, bb["y"] + 10)
        page.mouse.down()
        page.mouse.move(10, bb["y"] + 10, steps=15)
        page.mouse.up()
        page.wait_for_timeout(600)
        page.evaluate("setBubbleOpen(true)")
        left, right = page.evaluate("(() => { const r = bubble.getBoundingClientRect(); return [r.left, r.right]; })()")
        self.assertGreaterEqual(left, -0.5)
        self.assertLessEqual(right, 388.5)

    def test_glass_eyes_have_no_box_outline_and_stay_visible_in_dark_mode(self):
        page = self.open_page()
        page.evaluate("materialMode = 'glass'; updateMaterialUI(); colorMode = 'light'; updateLookUI();")
        for shape in ("squint", "happy", "swirl"):
            page.evaluate(f"document.getElementById('petWrap').dataset.eyes = '{shape}'")
            self.assertEqual(page.evaluate("getComputedStyle(eyeL).boxShadow"), "none", shape)
        lum = "(c => { const [r, g, b] = c.match(/\\d+/g).map(Number); return (0.2126*r + 0.7152*g + 0.0722*b) / 255; })"
        dark_eye = page.evaluate(f"{lum}(getComputedStyle(document.body).getPropertyValue('--bot-eye').trim().replace('#','').match(/../g).map(h => parseInt(h,16)).join(','))")
        page.evaluate("colorMode = 'dark'; updateLookUI();")
        light_eye = page.evaluate(f"{lum}(getComputedStyle(document.body).getPropertyValue('--bot-eye').trim().replace('#','').match(/../g).map(h => parseInt(h,16)).join(','))")
        self.assertLess(dark_eye, 0.2)
        self.assertGreater(light_eye, 0.8)
        page.evaluate("delete document.getElementById('petWrap').dataset.eyes; materialMode = 'clay'; updateMaterialUI(); colorMode = 'auto'; updateLookUI();")

    def test_style_pane_follows_the_alignment_rules(self):
        # 상태창은 색·재질·크기·걷기 네 줄뿐이다. 분절 컨트롤은 좌우 여백이 같고 높이가 하나로 모인다
        page = self.open_page()
        got = page.evaluate("""() => {
            const b = bubble.getBoundingClientRect();
            const visible = el => el.checkVisibility() && el.getBoundingClientRect().width > 0;
            const groups = [...document.querySelectorAll('#paneSettings .segmented')].filter(visible);
            return {
              insets: groups.filter(g => g.closest('.setting-inline') === null)   // Walking은 한 줄에 라벨과 나란히 오른쪽에 붙는다
                .map(g => { const r = g.getBoundingClientRect(); return [r.left - b.left, b.right - r.right]; }),
              groupHeights: [...new Set(groups.map(g => Math.round(g.getBoundingClientRect().height)))],
              count: groups.length,
            };
        }""")
        self.assertEqual(got["count"], 4)          # Color · Material · Size · Walking
        for left, right in got["insets"]:
            self.assertAlmostEqual(left, right, delta=1)
        self.assertEqual(len(got["groupHeights"]), 1)


@unittest.skipUnless(shutil.which("node"), "JS blur 단위 검사에 node 필요")
class PetBlurTest(unittest.TestCase):
    def test_blur_preserves_work_and_opening_grace(self):
        # 실제 이벤트 핸들러와 열기 함수를 실행한다. 서버/네이티브 펫은 띄우지 않는다.
        source = pet.PET_HTML.split("let bubbleOpenedAt = 0;", 1)[1].split("window.toggleBubbleFromHost", 1)[0]
        script = r"""
const assert = require('node:assert/strict');
let now = 1000, hidden = true, blur;
const performance = {now: () => now};
const bubble = {classList: {contains: () => hidden, toggle: (_, v) => {hidden = v;}}};
const window = {addEventListener: (name, fn) => {assert.equal(name, 'blur'); blur = fn;}};
const askInput = {value: ''};
const writeCard = {style: {display: 'none'}};
const ambient = {focus: false}, palette = {hidden: true};
const connWin = {hidden: true};
const document = {getElementById: (id) => ({connWin, palette})[id], querySelectorAll: () => []};
const isNativeHost = true, notifyHost = () => {};
const syncPanelGlass = () => {};
const latestState = null;
let bubbleOpenedAt = 0;
SOURCE
function reset() {
  hidden = true; askInput.value = '';
  writeCard.style.display = 'none'; ambient.focus = false; palette.hidden = true;
  setBubbleOpen(true); now += 301;
}
for (const [name, protect] of [
  ['focus', () => {ambient.focus = true;}],
]) {reset(); protect(); blur(); assert.equal(hidden, false, name);}
reset(); blur(); assert.equal(hidden, true, 'empty input closes');
reset(); now = bubbleOpenedAt + 299; blur(); assert.equal(hidden, false, 'opening grace');
now = bubbleOpenedAt + 300; blur(); assert.equal(hidden, true, 'grace ends');
reset(); setBubbleOpen(true); blur(); assert.equal(hidden, true, 'already open does not renew grace');
// 패널이 닫히면 안의 모달도 닫힌다. 안 닫으면 다시 열 때 떠 있다
reset(); connWin.hidden = false; palette.hidden = false; setBubbleOpen(false);
assert.equal(connWin.hidden, true, 'conn closes with panel');
assert.equal(palette.hidden, true, 'palette closes with panel');
""".replace("SOURCE", source)
        result = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_polling_serializes_requests_and_ignores_old_generation(self):
        source = "let pollGeneration" + pet.PET_HTML.split("let pollGeneration", 1)[1].split("/* ===== 모션 엔진", 1)[0]
        script = r"""
const assert = require('node:assert/strict');
let hidden = true, timerId = 0;
const window = {}, TOKEN = 'test', requests = [], applied = [], timers = new Map();
const bubble = {classList: {contains: () => hidden}};
const staleBanner = {hidden: true};
const applyState = st => applied.push(st.version);
const setTimeout = (fn, delay) => {timers.set(++timerId, {fn, delay}); return timerId;};
const clearTimeout = id => timers.delete(id);
const fetch = (url, options) => new Promise((resolve, reject) => requests.push({url, options, resolve, reject}));
const respond = (index, version) => requests[index].resolve({ok: true, json: async () => ({version})});
SOURCE
(async () => {
  const first = setPollRate(false);
  assert.equal(requests.length, 1);
  assert.equal(requests[0].url, '/api/state');
  respond(0, 'v1'); await first;
  assert.equal(timers.get(window._poll).delay, 0);
  const waiting = timers.get(window._poll).fn();
  assert.equal(requests[1].url, '/api/state?wait=v1');
  assert.equal(timers.size, 0, 'no second request while waiting');

  hidden = false;
  const opened = setPollRate(true);
  assert.equal(requests[1].options.signal.aborted, true);
  assert.equal(requests[2].url, '/api/state', 'opening immediately fetches without wait');
  respond(2, 'v2'); await opened;
  assert.equal(timers.get(window._poll).delay, 2000);
  respond(1, 'old'); await waiting;
  assert.deepEqual(applied, ['v1', 'v2'], 'late response cannot overwrite new state');
  assert.equal(timers.size, 1, 'old loop cannot schedule another request');

  hidden = true;
  const closed = setPollRate(false);
  assert.equal(requests[3].url, '/api/state?wait=v2');
  requests[3].reject(new Error('offline')); await closed;
  assert.equal(timers.get(window._poll).delay, 2000);
  assert.equal(staleBanner.hidden, false);
  const retry = timers.get(window._poll).fn();
  respond(4, 'v3'); await retry;
  assert.equal(staleBanner.hidden, true);
  assert.equal(timers.size, 1);
  assert.equal(timers.get(window._poll).delay, 0);
})().catch(err => {console.error(err); process.exitCode = 1;});
""".replace("SOURCE", source)
        result = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_embedded_script_parses(self):
        script = re.search(r"<script>(.*?)</script>", pet.PET_HTML, re.S).group(1)
        # 인자로 넘기면 Linux에서 "Argument list too long"(인자 하나 128KB 한도) → stdin으로 넘긴다
        result = subprocess.run(["node", "-e", "new (require('node:vm').Script)(require('node:fs').readFileSync(0, 'utf8'))"],
                                input=script, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
