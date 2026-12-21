"""388×760 펫 패널 회귀 검사. playwright/chromium이 없으면 건너뛴다."""
import os

os.environ.setdefault("RO_LANG", "source")  # 화면 문구는 번역 전 원문으로 검사한다
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from ro import log, pet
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
        cls.rt = pet.PetRuntime(home=cls.tmp.name, log_dir=cls.tmp.name)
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
        page.wait_for_selector("#paneNotes", state="visible")   # 메모가 첫 페이지, 꾸미기는 아이콘으로 연다
        page.click("#lookBtn")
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

    def test_under_the_menu_bar_only_the_window_shows_and_ro_comes_for_the_wardrobe(self):
        ctx = self.browser.new_context(viewport={"width": 344, "height": 676}, reduced_motion="reduce")   # 호스트의 크게 크기 창
        self.addCleanup(ctx.close)
        page = ctx.new_page()
        page.goto(self.url)
        page.wait_for_selector("#stage")
        page.evaluate("setPetSize('big'); setBubbleOpen(true); setBubblePlacement(false, false, true)")
        page.wait_for_timeout(300)
        self.assertFalse(page.is_visible("#roBot"))       # ro는 이미 메뉴 막대에 있다
        page.click("#wardrobeBtn"); page.wait_for_timeout(400)
        self.assertTrue(page.is_visible("#roBot"))        # 옷장에서는 입어 보는 거울
        b, r = page.evaluate("[bubble, document.getElementById('roBot')].map(e => { const r = e.getBoundingClientRect(); return [r.top, r.bottom, r.left, r.right]; })")
        self.assertAlmostEqual(b[0], 6, delta=1)          # 메뉴 막대 바로 밑
        self.assertGreater(r[0], b[1])                    # ro는 창에 가리지 않고 그 아래
        self.assertLessEqual(r[1], 676)
        self.assertGreaterEqual(b[2], 0); self.assertLessEqual(b[3], 344)
        page.evaluate("setBubblePlacement(false, false)")
        self.assertFalse(page.evaluate("document.body.classList.contains('under-bar')"))
        page.click("#pageBack")
        self.assertTrue(page.is_visible("#roBot"))        # 데스크톱에서는 늘 보인다

    def test_wardrobe_flips_the_same_window_and_leaving_puts_a_try_on_back(self):
        page = self.open_page()
        page.route("**/api/costume/state", lambda route: route.fulfill(status=200, content_type="application/json",
            body='{"ok": true, "owned": [], "worn": "none", "open": true, "price": "$4.99", "pending": false}'))
        before = page.evaluate("bubble.getBoundingClientRect().height")
        page.click("#pageBack")
        page.click("#wardrobeBtn")
        page.wait_for_function("document.getElementById('wardFact').textContent.length > 0")
        self.assertEqual(page.evaluate("bubble.dataset.page"), "wardrobe")
        self.assertAlmostEqual(page.evaluate("bubble.getBoundingClientRect().height"), before, delta=0.5)   # 창 높이가 그대로
        page.click('#paneWardrobe .obj[data-k="hat"]')
        self.assertEqual(page.evaluate("petWrap.dataset.costume"), "hat")                 # 바로 아래 ro가 입는다
        self.assertTrue(page.is_visible("#wardKeep"))
        self.assertIn("$4.99", page.inner_text("#wardKeep"))
        page.click("#pageBack")                                                             # 떠나면 입어 보기가 풀린다
        self.assertEqual(page.evaluate("bubble.dataset.page"), "notes")
        page.wait_for_function("petWrap.dataset.costume === 'none'")

    def test_changing_a_setting_gets_one_answer_from_the_body(self):
        # 몸으로 답하기: 값이 바뀔 때만 한 번. 같은 값을 다시 누르면 아무것도 하지 않는다
        ctx = self.browser.new_context(viewport={"width": 388, "height": 760}, reduced_motion="no-preference")
        self.addCleanup(ctx.close)
        page = ctx.new_page()
        page.goto(self.url)
        page.wait_for_selector("#stage")
        page.evaluate("setBubbleOpen(true)")
        page.click("#lookBtn")
        page.wait_for_function("getComputedStyle(paneSettings).opacity === '1'")   # 페이지가 다 넘어온 뒤에 누른다
        # 반응은 0.4초만 남는다. 부하가 큰 기계에서도 놓치지 않게 붙는 순간을 기록해 본다
        page.evaluate("""window.__ans = []; new MutationObserver(() => { if (petWrap.dataset.answer) __ans.push(petWrap.dataset.answer);
                           if (window.__blink && eyeL.classList.contains('blink')) __ans.push('blink'); })
                         .observe(document.body, {subtree: true, attributes: true, attributeFilter: ['data-answer', 'class']})""")
        answers = lambda: page.evaluate("[...new Set(__ans.splice(0))]")
        page.click('[data-size="big"]')
        page.wait_for_function("!petWrap.dataset.answer")
        self.assertEqual(answers(), ["stretch"])
        page.click('[data-size="big"]')
        self.assertEqual(answers(), [])                     # 같은 값을 다시 누르면 아무것도 하지 않는다
        page.click('[data-walk="off"]')
        page.wait_for_function("!petWrap.dataset.answer")
        self.assertEqual(answers(), ["settle"])
        page.click('[data-walk="on"]')
        page.wait_for_function("!petWrap.dataset.answer")
        self.assertEqual(answers(), ["hop"])
        page.evaluate("window.__blink = true")   # 저절로 하는 눈 깜박임과 섞이지 않게 여기서부터만 본다
        page.click('[data-mat="glass"]')
        page.wait_for_function("__ans.includes('blink')")

    def test_no_body_answer_under_reduced_motion(self):
        page = self.open_page()   # reduced_motion="reduce"
        page.click('[data-size="big"]')
        self.assertIsNone(page.evaluate("petWrap.dataset.answer || null"))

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
              insets: groups.map(g => { const r = g.getBoundingClientRect(); return [r.left - b.left, b.right - r.right]; }),
              titles: [...new Set([...document.querySelectorAll('#paneSettings .block-title')]
                .map(t => { const r = t.getBoundingClientRect(), g = t.nextElementSibling.getBoundingClientRect();
                            return [Math.round(r.left - b.left), r.bottom <= g.top + 0.5]; }).map(String))],   // 네 줄 모두 이름이 위, 같은 왼쪽
              groupHeights: [...new Set(groups.map(g => Math.round(g.getBoundingClientRect().height)))],
              count: groups.length,
            };
        }""")
        self.assertEqual(got["count"], 4)          # Color · Material · Size · Walking
        for left, right in got["insets"]:
            self.assertAlmostEqual(left, right, delta=1)
        self.assertEqual(len(got["groupHeights"]), 1)
        self.assertEqual(len(got["titles"]), 1, got["titles"])
        self.assertIn("true", got["titles"][0])

    def test_style_pane_uses_only_the_spacing_scale(self):
        # 간격은 4·8·16·24px만: 창 안쪽 24, 머리줄 아래 16, 줄 사이 24, 이름과 컨트롤 사이 8. 머리줄 버튼은 줄 안에 든다
        page = self.open_page()
        got = page.evaluate("""() => {
            const b = bubble.getBoundingClientRect(), bw = parseFloat(getComputedStyle(bubble).borderTopWidth);
            const top = bubbleTop.getBoundingClientRect();
            const titles = [...document.querySelectorAll('#paneSettings .block-title')].map(t => t.getBoundingClientRect());
            const groups = [...document.querySelectorAll('#paneSettings .segmented')].map(g => g.getBoundingClientRect());
            return {
              inset: [top.top - b.top - bw, top.left - b.left - bw, b.bottom - groups.at(-1).bottom - bw],
              underHeader: titles[0].top - top.bottom,
              titleToGroup: titles.map((t, i) => groups[i].top - t.bottom),
              betweenRows: groups.slice(0, -1).map((g, i) => titles[i + 1].top - g.bottom),
              btnsInside: [...document.querySelectorAll('.top-right button')].filter(x => x.offsetParent).every(x => {
                const r = x.getBoundingClientRect(); return r.top >= top.top - 0.5 && r.bottom <= top.bottom + 0.5; }),
            };
        }""")
        self.assertEqual([round(v) for v in got["inset"]], [24, 24, 24])
        self.assertEqual(round(got["underHeader"]), 16)
        self.assertEqual({round(v) for v in got["titleToGroup"]}, {8})
        self.assertEqual({round(v) for v in got["betweenRows"]}, {24})
        self.assertTrue(got["btnsInside"])


@unittest.skipUnless(shutil.which("node"), "JS blur 단위 검사에 node 필요")
class PetBlurTest(unittest.TestCase):
    def test_blur_preserves_work_and_opening_grace(self):
        # 실제 이벤트 핸들러와 열기 함수를 실행한다. 서버/네이티브 펫은 띄우지 않는다.
        source = pet.PET_HTML.split("let bubbleOpenedAt = 0;", 1)[1].split("window.toggleBubbleFromHost", 1)[0]
        script = r"""
const assert = require('node:assert/strict');
let now = 1000, hidden = true, blur;
const performance = {now: () => now};
const bubble = {dataset: {page: 'look'}, classList: {contains: () => hidden, toggle: (_, v) => {hidden = v;}}};
const window = {addEventListener: (name, fn) => {assert.equal(name, 'blur'); blur = fn;}};
const askInput = {value: ''};
const writeCard = {style: {display: 'none'}};
const ambient = {focus: false}, palette = {hidden: true};
const connWin = {hidden: true};
const document = {getElementById: (id) => ({connWin, palette})[id], querySelectorAll: () => []};
const isNativeHost = true, notifyHost = () => {};
const syncPanelGlass = () => {};
const latestState = null;
const setPage = () => {}, RoNote = {flush() {}, focusEnd() {}, load() {}};   // 메모장(2026-12-15): 닫을 때 저장·첫 페이지로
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
