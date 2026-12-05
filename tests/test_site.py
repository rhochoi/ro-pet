"""판매 사이트(site/, docs/SITE-PLAN.md P4): 정적 페이지가 서로 잘 이어지고, 외부 요청 없이 뜨고, 결제 링크가 비면 버튼이 꺼져 있다."""
import functools
import http.server
import re
import shutil
import subprocess
import sys
import threading
import unittest
from html.parser import HTMLParser
from pathlib import Path

from tests._pet_browser import launch_chromium

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # 선택 의존성
    sync_playwright = None

SITE = Path(__file__).resolve().parent.parent / "site"
PAGES = ["index.html", "pro/index.html", "thanks/index.html", "license/index.html",
         "privacy/index.html", "terms/index.html", "refund/index.html"]
# 홈은 다크 전용 한 쪽을 영어(/)와 한국어(/ko/)로 둔다(2026-12-02 개편). 돌아다니는 ro-roam은 홈 밖 쪽에만 붙는다
HOME_PAGES = ["index.html", "ko/index.html", "docs/index.html", "ko/docs/index.html"]
ALL_PAGES = PAGES + HOME_PAGES[1:]
ROAM_PAGES = [p for p in PAGES if p not in HOME_PAGES]
# 사이트 밖으로 거는 링크는 여기만(비공개 ro.bot 저장소 링크는 방문자에게 404, 기획서 '위험')
EXTERNAL_OK = ("https://github.com/rhochoi/ro-pet/", "https://polar.sh/")


class _Refs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = []  # (tag, attr, value)

    def handle_starttag(self, tag, attrs):
        for k, v in attrs:
            if k in ("href", "src") and v is not None:
                self.refs.append((tag, k, v))


def refs(page):
    p = _Refs()
    p.feed((SITE / page).read_text(encoding="utf-8"))
    return p.refs


class SiteStaticTest(unittest.TestCase):
    def test_pages_exist_with_title_and_viewport(self):
        for page in ALL_PAGES:
            html = (SITE / page).read_text(encoding="utf-8")
            self.assertRegex(html, r"<title>[^<]+</title>", page)
            self.assertIn('name="viewport"', html, page)
            self.assertIn('<html lang="ko">' if page.startswith("ko/") else '<html lang="en">', html, page)

    def test_local_links_resolve(self):
        for page in ALL_PAGES:
            base = (SITE / page).parent
            for tag, attr, value in refs(page):
                if value.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                target = (base / value.split("#")[0]).resolve()
                if value == "" or value.endswith("/"):
                    target = target / "index.html"
                self.assertTrue(target.exists(), f"{page}: {tag} {attr}={value!r}")
                self.assertTrue(SITE.resolve() in target.parents or target.parent == SITE.resolve(), value)

    def test_no_external_resources_and_only_known_links(self):
        for page in ALL_PAGES:
            for tag, attr, value in refs(page):
                if tag in ("script", "link", "img"):  # 방문자 IP가 다른 곳으로 가지 않는다(폰트·분석 없음)
                    self.assertFalse(value.startswith(("http:", "https:", "//")), f"{page}: {value}")
                elif value.startswith(("http:", "https:")):
                    self.assertTrue(value.startswith(EXTERNAL_OK), f"{page}: {value}")
            self.assertNotIn("rhochoi/ro.bot", (SITE / page).read_text(encoding="utf-8"))

    def test_prices_and_promises_match_the_plan(self):
        pro = (SITE / "pro/index.html").read_text(encoding="utf-8")
        for text in ("Pro isn't for sale right now", "Apple Silicon", "macOS 13", "86–90%", "90–92%", "2026-10-30"):
            self.assertIn(text, pro)
        for page in ("terms/index.html", "refund/index.html"):
            html = (SITE / page).read_text(encoding="utf-8")
            self.assertIn("14 days", html)
            self.assertIn("keeps working until", html)  # 확인된 결제는 환불·해지 뒤에도 기한까지 유효

    def test_one_mac_is_said_everywhere_before_paying(self):
        for page in PAGES:
            html = (SITE / page).read_text(encoding="utf-8")
            self.assertNotRegex(html, r"all the Macs|All the Macs|Macs you personally", page)
        roam = (SITE / "assets/ro-roam/ro-roam.js").read_text(encoding="utf-8")
        self.assertNotIn("All the Macs", roam)
        for where in ("pro/index.html", "terms/index.html"):
            self.assertRegex((SITE / where).read_text(encoding="utf-8"), r"can't be moved to another Mac", where)

    @unittest.skip("Free 상태창에서 결제 화면을 뺐다(2026-12-01). 사이트 pro 안내 문구를 고치면 이 검사를 새 경로로 바꾼다")
    def test_check_button_path_matches_the_app(self):
        app = (SITE.parent / "ro/pet_ui/pet.html").read_text(encoding="utf-8")
        for page in ("pro/index.html", "thanks/index.html"):
            # mini는 패널을 열면 바로 설정 화면이다(pet.js showScene). 따로 누를 "Settings" 버튼이 없다
            self.assertIn("click ro to open its panel, then Upgrade to Pro → Check activation now",
                          (SITE / page).read_text(encoding="utf-8").replace("Click ro", "click ro"))
        for name in ("Upgrade to Pro", "Check activation now"):
            self.assertIn(f">{name}</button>", app)

    def test_unfilled_checkout_keeps_buttons_off(self):
        cfg = (SITE / "site-config.js").read_text(encoding="utf-8")
        for name in ("yearly", "monthly"):
            value = re.search(rf'{name}: "([^"]*)"', cfg).group(1)
            self.assertTrue(value == "" or value.startswith("https://"), name)
            self.assertEqual(value, "", name)   # 사이트 결제는 설치 토큰이 없어 자동 활성화가 안 된다 → 앱의 Get pro…로만
        pro = (SITE / "pro/index.html").read_text(encoding="utf-8")
        self.assertNotIn("data-checkout", pro)
        self.assertNotIn("buy.polar.sh", pro)
        self.assertNotIn('href="#get">Buy ', pro)   # 결제를 닫았다(2026-12-02): 사이트에 구매 버튼이 없다
        self.assertIn("ro-pet.dmg", pro)

    def test_legal_pages_are_finalized(self):
        for page in ("privacy/index.html", "terms/index.html", "refund/index.html"):
            self.assertNotIn("Nothing is for sale yet", (SITE / page).read_text(encoding="utf-8"), page)


def _lum(hexcolor):
    c = [int(hexcolor.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast(a, b):
    hi, lo = sorted([_lum(a), _lum(b)], reverse=True)
    return (hi + 0.05) / (lo + 0.05)


class SiteDesignTest(unittest.TestCase):
    """브랜드 약속을 화면 규칙으로 고정한다: 읽히는 대비, 움직임을 멈출 수 있음, 데모도 외부로 보내지 않음."""

    def tokens(self):
        css = (SITE / "assets/site.css").read_text(encoding="utf-8")
        light = dict(re.findall(r"--([a-z-]+):\s*(#[0-9A-Fa-f]{6})", css.split("@media (prefers-color-scheme: dark)")[0]))
        dark_block = css.split("@media (prefers-color-scheme: dark)")[1].split("}\n}")[0]
        dark = {**light, **dict(re.findall(r"--([a-z-]+):\s*(#[0-9A-Fa-f]{6})", dark_block))}
        return light, dark

    def test_text_contrast_meets_wcag_aa(self):
        for name, t in zip(("light", "dark"), self.tokens()):
            for fg, bg in (("ink", "paper"), ("muted", "paper"), ("muted", "card"), ("notice", "paper")):
                self.assertGreaterEqual(contrast(t[fg], t[bg]), 4.5, f"{name}: {fg} on {bg}")
            self.assertGreaterEqual(contrast(t["paper"], t["ink"]), 4.5, f"{name}: button")

    def test_ro_follows_the_brand_mark(self):
        # "ro pet viz": ro는 먹 층(다크에선 크림), 왼쪽 정렬. 사이트에 주황은 없다
        css = (SITE / "assets/site.css").read_text(encoding="utf-8")
        demo = (SITE / "demo-src/ro-hero.css").read_text(encoding="utf-8")
        for text in (css, demo):
            self.assertNotIn("F3874E", text.upper())
        self.assertIn(".ro-mark .ro-b { fill: var(--ink); }", css)       # 다크 모드면 토큰이 뒤집혀 크림 ro
        self.assertIn("align-items: flex-start", demo)                  # 층은 왼쪽에 맞춘다
        for page in ALL_PAGES:
            self.assertIn('class="ro-mark', (SITE / page).read_text(encoding="utf-8"), page)
        fav = (SITE / "assets/icon.svg").read_text(encoding="utf-8")
        self.assertEqual(fav, (SITE.parent / "assets/icon/ro.svg").read_text(encoding="utf-8"))  # 파비콘은 앱 아이콘 그대로

    def test_demo_is_static_pausable_and_described(self):
        js = (SITE / "assets/ro-hero/ro-hero.js").read_text(encoding="utf-8")
        for call in ("fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon"):
            self.assertNotIn(call, js)
        main = (SITE / "demo-src/main.tsx").read_text(encoding="utf-8")
        self.assertIn('role="img" aria-label={LABEL}', main)
        self.assertIn("Pause animation", main)            # WCAG 2.2.2: 5초 넘게 움직이면 멈출 수 있어야
        self.assertIn("prefers-reduced-motion", main)     # OS가 동작 줄이기면 처음부터 정지 화면
        pro = (SITE / "pro/index.html").read_text(encoding="utf-8")
        self.assertRegex(pro, r'<div id="ro-hero" class="demo-stage">\s*<svg')  # JS 없이도 그림이 남는다
        css = (SITE / "assets/site.css").read_text(encoding="utf-8")
        self.assertIn("aspect-ratio: 720 / 380", css)     # 스크립트가 늦게 와도 아래가 밀리지 않게 자리를 잡아 둔다
        self.assertIn("aspect-ratio: 358 / 520", css)
        self.assertTrue((SITE / "demo-src/kit/LICENSE").exists())


class SiteRoamStaticTest(unittest.TestCase):
    """사이트를 돌아다니는 ro(site/assets/ro-roam): 모든 쪽에 붙고, 요청을 보내지 않고, 먼저 말하지 않는다."""
    JS = SITE / "assets/ro-roam/ro-roam.js"
    CSS = SITE / "assets/ro-roam/ro-roam.css"

    def test_every_page_loads_ro_from_its_own_origin(self):
        for page in ROAM_PAGES:
            html = (SITE / page).read_text(encoding="utf-8")
            self.assertIn('<script src="../assets/ro-roam/ro-roam.js"', html, page)
            self.assertIn('href="../assets/ro-roam/ro-roam.css"', html, page)
        for page in HOME_PAGES:   # 홈·문서에는 ro-home 하나만 돌아다닌다(ro-roam의 pro 문답을 싣지 않는다)
            html = (SITE / page).read_text(encoding="utf-8")
            self.assertNotIn("ro-roam", html, page)
            self.assertIn("assets/ro-home.js", html, page)
        self.assertIn('data-page="pro"', (SITE / "pro/index.html").read_text(encoding="utf-8"))

    def test_roam_sends_nothing_and_stores_little(self):
        js = self.JS.read_text(encoding="utf-8")
        for call in ("fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon", "localStorage", "document.cookie", "new Image"):
            self.assertNotIn(call, js)
        self.assertIn("sessionStorage", js)                  # 서 있던 자리와 쉬기 선택만, 탭을 닫으면 사라진다

    def test_roam_respects_motion_and_brand(self):
        js, css = self.JS.read_text(encoding="utf-8"), self.CSS.read_text(encoding="utf-8")
        self.assertIn("prefers-reduced-motion", js)          # 동작 줄이기면 돌아다니지 않는다
        self.assertIn("Let ro rest", js)                     # WCAG 2.2.2: 움직임을 멈출 수 있다
        self.assertIn("Alt+R", js)                           # 앱과 같은 ⌥R
        for text in (js, css):
            self.assertNotIn("F3874E", text.upper())          # 사이트에 주황은 없다
        self.assertIn('class: "ro-mark rr-svg"', js)         # 같은 ro 마크(먹 층, 다크에선 반전)

    def test_roam_never_speaks_first(self):
        js = self.JS.read_text(encoding="utf-8")
        # 말풍선은 사용자의 행동(클릭·단축키·질문)에서만 열린다. 타이머가 openPanel/respond를 부르지 않는다
        for line in js.splitlines():
            if "setInterval" in line or "setTimeout" in line:
                self.assertNotIn("openPanel()", line)
        self.assertNotIn("setInterval(openPanel", js)


class SiteTruthTest(unittest.TestCase):
    """2026-11-20 리뷰에서 나온 것: 사이트 문구가 실제 앱·빌드·발급 메일과 같아야 한다."""
    ROOT = SITE.parent

    def read(self, rel):
        return (self.ROOT / rel).read_text(encoding="utf-8")

    def test_demo_ro_stays_visible_in_dark_mode(self):
        css = self.read("site/demo-src/ro-hero.css")
        # 넓은 화면에서 ro는 흰 창 위에 있으니 먹 그대로, 페이지 위에 있는 compact에서만 반전
        self.assertIn('.ss-stage[data-layout="compact"] .rh-pet { --pill: #F4F0E8', css)
        self.assertNotIn("@media (prefers-color-scheme: dark) { .rh-pet {", css)

    def test_sentences_read_whole_without_the_portal_link(self):
        for page in ("site/refund/index.html",):
            html = self.read(page)
            self.assertNotRegex(html, r"the <a data-portal|Use the <a data-portal")
            self.assertRegex(html, r"<p><a data-portal hidden>[^<]+</a></p>")  # 링크는 따로 한 줄

    def test_privacy_says_what_the_updater_does(self):
        build = self.read("scripts/build-app.sh")
        privacy = self.read("site/privacy/index.html")
        if "<key>SUAutomaticallyUpdate</key><true/>" in build:
            self.assertIn("installs it automatically", privacy)
            self.assertNotIn("if you agree", privacy)

    def test_no_license_key_wording_for_visitors(self):
        # 2026-11-23: 라이선스 키는 사용자에게서 없앴다. 결제하면 앱이 설치 토큰으로 스스로 pro가 된다
        for page in ALL_PAGES:
            html = (SITE / page).read_text(encoding="utf-8")
            self.assertNotRegex(html, r"RO1\.|Save key|[Pp]aste the key|License…|License help", page)
        self.assertIn("../pro/#help", (SITE / "license/index.html").read_text(encoding="utf-8"))  # 옛 링크는 /pro로

    def test_demo_uses_the_apps_own_words(self):
        demo = self.read("site/demo-src/RoHero.tsx")
        i18n = self.read("ro/pet_ui/i18n.js")
        placeholder = re.search(r'placeholder="([^"]+)"', demo).group(1)
        self.assertIn(f'"{placeholder}"', i18n)
        for why in re.findall(r'why: "([^"]+)"', demo):
            self.assertRegex(why, r"^(Name starts with|Name contains|Whole name matches) '")
            self.assertIn(why.split(" '")[0], i18n)

    def test_promises_admit_the_license_pickup(self):
        # ro/licensenet.py가 있는 한, "아무것도 안 나간다"고 쓰지 않고 무엇을 언제 보내는지 적는다
        if not (self.ROOT / "ro/licensenet.py").exists():
            return
        privacy, pro, readme = self.read("site/privacy/index.html"), self.read("site/pro/index.html"), self.read("README.md")
        self.assertIn("random install ID", privacy)
        self.assertIn("once a day while pro is on", privacy)
        self.assertIn("turn this off", privacy)
        self.assertNotIn("Nothing leaves your Mac", pro)
        self.assertNotIn("keeps no database", privacy)
        self.assertIn("ro/licensenet.py", readme)
        self.assertNotIn("인터넷은 직접 `ro update`를 실행할 때만", readme)

    def test_name_is_lowercase_ro(self):
        css = self.read("site/assets/site.css")
        self.assertNotIn("text-transform: uppercase", css)
        self.assertNotIn("the pet's", self.read("site/pro/index.html"))


class SiteInteractiveSandboxTest(unittest.TestCase):
    """Track B: 살아 있는 인터랙티브 웹 펫(site/index.html)과 로컬 샌드박스 체험판(site/pro/index.html) 검증."""

    def test_interactive_scripts_have_zero_network_calls(self):
        for rel in ("assets/ro-sandbox.js",):
            js = (SITE / rel).read_text(encoding="utf-8")
            for call in ("fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon", "http://", "https://"):
                self.assertNotIn(call, js, f"{rel} contains network primitive {call!r}")

    def test_home_hero_has_one_ro_and_pro_sandbox_markup_present(self):
        css = (SITE / "assets/home.css").read_text(encoding="utf-8")
        for rel in ("assets/home.js", "assets/ro-home.js"):
            js = (SITE / rel).read_text(encoding="utf-8").replace('"http://www.w3.org/2000/svg"', "")   # SVG 이름공간은 요청이 아니다
            for call in ("fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon", "localStorage", "sessionStorage", "document.cookie", "http://", "https://"):
                self.assertNotIn(call, js, rel)
        roh = (SITE / "assets/ro-home.js").read_text(encoding="utf-8")
        self.assertIn("TYPING_MS = 2500", roh)                    # 앱과 같은 기준(IdleTracker.typingBelow = 2.5)
        self.assertIn("typingBelow = 2.5", (SITE.parent / "ro/pet_mac.swift").read_text(encoding="utf-8"))
        self.assertIn("> 75000", (SITE.parent / "ro/pet_ui/pet.js").read_text(encoding="utf-8"))   # 문서의 '75초'
        self.assertIn("color-scheme: dark", css)                  # 다크 전용
        self.assertNotIn("prefers-color-scheme", css)
        self.assertIn("prefers-reduced-motion", css)
        for bad in ("box-shadow", "gradient", "F3874E", "text-transform: uppercase"):
            self.assertNotIn(bad, css)
        for page in ("index.html", "ko/index.html"):
            html = (SITE / page).read_text(encoding="utf-8")
            self.assertEqual(html.count('data-try="'), 6, page)  # 찾을 반응 여섯
            self.assertIn("ro-pet.dmg", html, page)
            self.assertIn("data-copy", html, page)                 # 폰: 받기 대신 Mac에서 열 주소 복사
            self.assertIn('href="docs/"', html, page)
            for gone in ("pro/", "Polar", "$", "₩"):              # 홈은 무료 펫만 말한다
                self.assertNotIn(f'href="{gone}', html, page)
        self.assertFalse((SITE / "assets/web-pet.js").exists())
        pro = (SITE / "pro/index.html").read_text(encoding="utf-8")
        for marker in ('id="pro-sandbox"', 'id="sandboxTabSearch"', 'id="sandboxTabTidy"', 'id="sandboxSearchInput"',
                       'id="sandboxResults"', 'id="sandboxPreview"', 'id="sandboxApproveBtn"', 'id="sandboxUndoBtn"',
                       'id="sandboxTidyList"'):
            self.assertIn(marker, pro)

    def test_pro_sandbox_search_and_tidy_apply_undo_under_100ms(self):
        import json
        import shutil
        import subprocess
        if not shutil.which("node"):
            self.skipTest("node 필요")
        sandbox_js = (SITE / "assets/ro-sandbox.js").read_text(encoding="utf-8")
        script = r"""
const assert = require('node:assert/strict');
function makeEl(id = '') {
  return {
    id, value: '', textContent: '', innerHTML: '', hidden: false, disabled: false,
    classList: { toggle() {}, add() {}, remove() {} },
    setAttribute() {}, getAttribute() { return null; }, addEventListener() {}, appendChild() {}, querySelector() { return null; }
  };
}
const els = {
  '#sandboxTabSearch': makeEl('sandboxTabSearch'),
  '#sandboxTabTidy': makeEl('sandboxTabTidy'),
  '#sandboxSearchView': makeEl('sandboxSearchView'),
  '#sandboxTidyView': makeEl('sandboxTidyView'),
  '#sandboxSearchInput': makeEl('sandboxSearchInput'),
  '#sandboxResults': makeEl('sandboxResults'),
  '#sandboxPreview': makeEl('sandboxPreview'),
  '#sandboxSearchMeta': makeEl('sandboxSearchMeta'),
  '#sandboxTidyList': makeEl('sandboxTidyList'),
  '#sandboxTidyStatus': makeEl('sandboxTidyStatus'),
  '#sandboxApproveBtn': makeEl('sandboxApproveBtn'),
  '#sandboxUndoBtn': makeEl('sandboxUndoBtn'),
  '#sandboxResetBtn': makeEl('sandboxResetBtn'),
  '#sandboxPet': makeEl('sandboxPet'),
};
const root = {
  querySelector(s) { return els[s] || null; },
  querySelectorAll() { return []; }
};
global.window = { addEventListener() {} };
global.document = {
  readyState: 'complete',
  getElementById: () => root,
  createElement: () => makeEl()
};
""" + sandbox_js + r"""
const sb = window.RoProSandbox;
assert.ok(sb, 'RoProSandbox initialized');
const allFiles = sb.getFiles();
assert.ok(allFiles.length >= 15 && allFiles.length <= 25, '15~25 virtual files');
const latencies = [];

// 1. Search by kind & time
const r1 = sb.search('contract pdf last month');
latencies.push(sb.state.lastLatencyMs);
assert.ok(r1.length >= 2);
assert.equal(r1[0].name, 'contract_final_v2.pdf');

// 2. Search by OCR / document content
const r2 = sb.search('whiteboard OCR TactGate');
latencies.push(sb.state.lastLatencyMs);
assert.ok(r2.some(x => x.name === 'IMG_4092_whiteboard_scan.png'));

// 3. Tidy preview -> approve apply -> 1-click undo -> 100% restored
const before = JSON.stringify(sb.getFiles());
sb.setMode('tidy');
latencies.push(sb.state.lastLatencyMs);
const batch = sb.applyTidy();
latencies.push(sb.state.lastLatencyMs);
assert.ok(batch && batch.movedCount >= 5 && batch.heldCount >= 4);
const afterApply = JSON.stringify(sb.getFiles());
assert.notEqual(afterApply, before, 'applyTidy moves approved files');

const restoredCount = sb.undoTidy();
latencies.push(sb.state.lastLatencyMs);
assert.equal(restoredCount, batch.movedCount + batch.heldCount);
const afterUndo = JSON.stringify(sb.getFiles());
assert.equal(afterUndo, before, '1-click undo restores 100% of files to original folder and name');

console.log(JSON.stringify({
  ok: true,
  fileCount: allFiles.length,
  maxLatencyMs: Math.max(...latencies),
  moved: batch.movedCount,
  held: batch.heldCount,
  restored: restoredCount
}));
"""
        r = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout.strip())
        self.assertTrue(out["ok"])
        self.assertGreaterEqual(out["fileCount"], 15)
        self.assertLessEqual(out["fileCount"], 25)
        self.assertLessEqual(out["maxLatencyMs"], 100.0)
        self.assertEqual(out["restored"], out["moved"] + out["held"])

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("swift"), "macOS swift/WKWebView 필요")
    def test_webkit_zero_horizontal_scroll_and_live_dom_interactions(self):
        swift_code = r'''
import AppKit
import Foundation
import WebKit

final class NavDel: NSObject, WKNavigationDelegate {
    var done = false
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) { done = true }
}

let app = NSApplication.shared
app.setActivationPolicy(.prohibited)
let siteDir = URL(fileURLWithPath: CommandLine.arguments[1])
let pages = ["index.html", "ko/index.html", "docs/index.html", "ko/docs/index.html", "pro/index.html", "thanks/index.html", "license/index.html", "privacy/index.html", "terms/index.html", "refund/index.html"]
let widths: [CGFloat] = [375, 1280]
var failures: [String] = []

for page in pages {
    for w in widths {
        let wv = WKWebView(frame: NSRect(x: 0, y: 0, width: w, height: 900))
        let del = NavDel()
        wv.navigationDelegate = del
        wv.loadFileURL(siteDir.appendingPathComponent(page), allowingReadAccessTo: siteDir)
        let deadline = Date().addingTimeInterval(6.0)
        while !del.done && Date() < deadline {
            RunLoop.current.run(mode: .default, before: Date().addingTimeInterval(0.015))
        }
        let settle = Date().addingTimeInterval(0.08)
        while Date() < settle {
            RunLoop.current.run(mode: .default, before: Date().addingTimeInterval(0.015))
        }
        var evalDone = false
        var jsScript = "({ overflow: Math.max(0, document.documentElement.scrollWidth - document.documentElement.clientWidth) })"
        if page == "pro/index.html" && w == 1280 {
            jsScript = """
            (() => {
              const inp = document.getElementById('sandboxSearchInput');
              inp.value = 'whiteboard OCR';
              inp.dispatchEvent(new Event('input', { bubbles: true }));
              const resText = document.getElementById('sandboxResults').textContent;
              document.getElementById('sandboxTabTidy').click();
              document.getElementById('sandboxApproveBtn').click();
              const afterApprove = document.getElementById('sandboxTidyStatus').textContent;
              document.getElementById('sandboxUndoBtn').click();
              const afterUndo = document.getElementById('sandboxTidyStatus').textContent;
              return {
                overflow: Math.max(0, document.documentElement.scrollWidth - document.documentElement.clientWidth),
                hasOcrHit: resText.includes('IMG_4092_whiteboard_scan.png'),
                committed: afterApprove.includes('Journal V2 committed'),
                undone: afterUndo.includes('Undone')
              };
            })()
            """
        }
        wv.evaluateJavaScript(jsScript) { res, err in
            if let dict = res as? [String: Any] {
                let ov = (dict["overflow"] as? Int) ?? 999
                if ov > 0 { failures.append("\(page)@\(Int(w))px overflow=\(ov)") }
                if page == "pro/index.html" && w == 1280 {
                    if (dict["hasOcrHit"] as? Bool) != true || (dict["committed"] as? Bool) != true || (dict["undone"] as? Bool) != true {
                        failures.append("pro/index.html sandbox mismatch: \(dict)")
                    }
                }
            } else {
                failures.append("\(page)@\(Int(w))px eval error: \(String(describing: err))")
            }
            evalDone = true
        }
        let evDeadline = Date().addingTimeInterval(3.0)
        while !evalDone && Date() < evDeadline {
            RunLoop.current.run(mode: .default, before: Date().addingTimeInterval(0.015))
        }
    }
}
if failures.isEmpty {
    print("WEBKIT_OK")
} else {
    print("WEBKIT_FAIL: " + failures.joined(separator: "; "))
    exit(1)
}
'''
        r = subprocess.run(["swift", "-e", swift_code, str(SITE)], capture_output=True, text=True, timeout=45)
        self.assertEqual(r.returncode, 0, f"WebKit validation failed:\nstdout={r.stdout}\nstderr={r.stderr}")
        self.assertIn("WEBKIT_OK", r.stdout)


@unittest.skipUnless(sync_playwright, "playwright 필요")
class SiteBrowserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        handler = functools.partial(_QuietHandler, directory=str(SITE))
        cls.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.httpd.server_close)
        cls.addClassCleanup(cls.httpd.shutdown)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}/"
        cls.pw = sync_playwright().start()
        cls.addClassCleanup(cls.pw.stop)
        cls.browser = launch_chromium(cls.pw)
        cls.addClassCleanup(cls.browser.close)

    def open(self, path, width):
        ctx = self.browser.new_context(viewport={"width": width, "height": 900})
        self.addCleanup(ctx.close)
        page = ctx.new_page()
        requests = []
        page.on("request", lambda r: requests.append(r.url))
        page.goto(self.base + path)
        return page, requests

    def test_no_horizontal_scroll_and_same_origin_only(self):
        for path in ("", "ko/", "docs/", "ko/docs/", "pro/", "thanks/", "license/", "privacy/", "terms/", "refund/"):
            for width in (375, 1280):
                page, requests = self.open(path, width)
                if path == "license/":
                    page.wait_for_url("**/pro/**")   # 옛 주소는 /pro로 넘어간다. 넘어간 쪽을 잰다
                overflow = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
                self.assertLessEqual(overflow, 0, f"{path} @ {width}px")
                self.assertTrue(all(u.startswith(self.base) for u in requests), requests)

    def test_ro_walks_the_page_and_answers_from_the_page(self):
        page, requests = self.open("pro/", 1280)
        page.wait_for_selector("#rr-root .rr-body")
        self.assertIn("rr-live", page.get_attribute("html", "class"))
        page.keyboard.press("Alt+r")
        page.wait_for_selector(".rr-panel", state="visible", timeout=5000)
        page.fill("#rr-q", "how much is pro")
        page.keyboard.press("Enter")
        page.wait_for_function("document.querySelector('.rr-say').textContent.includes('Prices are in USD')", timeout=5000)
        self.assertIn("$3 a month", page.text_content(".rr-say"))
        page.fill("#rr-q", "weather forecast tomorrow")
        page.keyboard.press("Enter")
        page.wait_for_function("document.querySelector('.rr-say').textContent.includes('or the download')", timeout=5000)
        page.keyboard.press("Escape")
        self.assertTrue(page.is_hidden(".rr-panel"))
        self.assertTrue(all(u.startswith(self.base) for u in requests), requests)

    def test_ro_rests_and_reduced_motion_keeps_it_home(self):
        page, _ = self.open("pro/", 1280)
        page.wait_for_selector(".rr-toggle")
        page.click(".rr-toggle")
        self.assertEqual(page.get_attribute(".rr-toggle", "aria-pressed"), "true")
        self.assertTrue(page.evaluate("RO_ROAM.state().rest"))
        ctx = self.browser.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
        self.addCleanup(ctx.close)
        calm = ctx.new_page()
        calm.goto(self.base + "pro/")
        calm.wait_for_selector("#rr-root .rr-body")
        before = calm.evaluate("RO_ROAM.state().perch")
        calm.wait_for_timeout(3500)
        self.assertEqual(calm.evaluate("RO_ROAM.state().perch"), before)    # 동작 줄이기: 앉은 자리에서 돌아다니지 않는다
        self.assertTrue(calm.is_hidden(".rr-toggle"))

    def test_ro_can_be_petted(self):
        page, _ = self.open("pro/", 1280)
        page.wait_for_selector("#rr-root .rr-body")
        page.click(".rr-toggle")                             # 쉬게 해서 제자리에 둔 뒤 쓰다듬는다(홈 밖에서는 계속 돌아다닌다)
        page.wait_for_function("RO_ROAM.state().st === 'idle'", timeout=5000)
        page.wait_for_timeout(800)
        x, y, w, h = page.eval_on_selector(".rr-body", "e => { const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; }")
        cx, cy = x + w / 2, y + h * 0.35
        page.mouse.move(cx - 60, cy)
        for i in range(14):                                  # 가만히 얹은 손은 쓰다듬기가 아니다. 왔다 갔다 해야 한다
            page.mouse.move(cx + 60 if i % 2 == 0 else cx - 60, cy, steps=6)
        page.wait_for_function("RO_ROAM.state().petting", timeout=3000)
        self.assertEqual(page.evaluate("RO_ROAM.state().feeling"), "relief")

    def test_ro_fits_small_screens_on_every_page(self):
        for path in ("pro/", "privacy/"):
            page, _ = self.open(path, 375)
            page.wait_for_selector("#rr-root .rr-body")
            page.keyboard.press("Alt+r")
            page.wait_for_selector(".rr-panel", state="visible")
            box = page.eval_on_selector(".rr-panel", "e => { const r = e.getBoundingClientRect(); return [r.left, r.right]; }")
            self.assertGreaterEqual(box[0], 0, path)
            self.assertLessEqual(box[1], 375, path)

    def test_support_and_portal_links_follow_config(self):
        page, _ = self.open("thanks/", 1280)
        page.evaluate("() => { RO_SITE.support = 'help@example.test'; RO_SITE.portal = 'https://portal.example.test/x'; RO_SITE_APPLY(); }")
        self.assertEqual(page.get_attribute("[data-support]", "href"), "mailto:help@example.test")
        self.assertEqual(page.get_attribute("[data-portal]", "href"), "https://portal.example.test/x")
        self.assertTrue(page.is_visible("[data-portal]"))  # 포털은 https 주소가 설정돼 있을 때만 보인다
        page.evaluate("() => { RO_SITE.portal = 'javascript:alert(1)'; RO_SITE_APPLY(); }")
        self.assertEqual(page.get_attribute("[data-portal]", "href"), "https://portal.example.test/x")  # https가 아니면 바뀌지 않는다

    def test_home_hero_and_sandbox_in_browser(self):
        for path in ("", "ko/"):
            page, reqs = self.open(path, 1280)
            page.wait_for_function("window.RO_HOME && RO_HOME.state().perch", timeout=5000)
            self.assertEqual(page.locator("#roh").count(), 1)          # 페이지 위에 ro 하나
            page.click("#try-type")
            page.keyboard.type("hello")                               # 치는 동안 멈추고 집중 표정
            st = page.evaluate("RO_HOME.state()")
            self.assertTrue(st["typing"]); self.assertEqual(st["face"], "focus")
            page.click("[data-act=app]")
            page.eval_on_selector("[data-act=cpu]", "e => { e.value = 90; e.dispatchEvent(new Event('input')); }")
            found = page.evaluate("RO_HOME.state().found")
            for key in ("type", "app", "busy"):
                self.assertIn(key, found)
            self.assertEqual(page.text_content("[data-count]"), "3")
            self.assertTrue(page.is_visible("[data-unlock]"))          # 셋을 찾으면 '데려가기'가 열린다
            self.assertIn("done", page.get_attribute('[data-try="type"]', "class"))
            page.wait_for_function("!RO_HOME.state().typing", timeout=4000)   # 2.5초 뒤 다시 걷는다
            page.evaluate("window.scrollTo(0, 0)")
            page.wait_for_function("(() => { const r = document.getElementById('roh').getBoundingClientRect(); const m = RO_HOME.state().mode; return (m === 'idle' || m === 'walk') && r.top > 0 && r.bottom < innerHeight; })()", timeout=8000)
            box = page.eval_on_selector("#roh", "e => { const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }")
            page.mouse.move(*box); page.mouse.down()
            self.assertEqual(page.evaluate("RO_HOME.state().mode"), "drag")   # 들면 따라온다
            page.mouse.move(box[0] + 60, box[1] + 40, steps=5); page.mouse.up()
            self.assertIn("carry", page.evaluate("RO_HOME.state().found"))
            self.assertTrue(all(u.startswith(self.base) for u in reqs), reqs)
        calm = self.browser.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
        self.addCleanup(calm.close)
        still = calm.new_page()
        still.goto(self.base)
        still.wait_for_function("window.RO_HOME && RO_HOME.state().perch", timeout=5000)
        first = still.evaluate("RO_HOME.state().perch")
        still.wait_for_timeout(3000)
        self.assertEqual(still.evaluate("RO_HOME.state()")["perch"], first)   # 동작 줄이기: 제자리
        self.assertEqual(still.evaluate("RO_HOME.state().mode"), "idle")
        phone = self.browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        self.addCleanup(phone.close)
        tap = phone.new_page()
        tap.goto(self.base + "ko/")
        self.assertTrue(tap.is_visible(".hero .dl-phone"))            # 폰: 받기 대신 Mac에서 열 주소 복사
        self.assertTrue(tap.is_hidden(".hero .dl-mac"))
        for path in ("docs/", "ko/docs/"):
            doc_page, doc_reqs = self.open(path, 1280)
            doc_page.wait_for_function("window.RO_HOME && RO_HOME.state().perch", timeout=5000)
            self.assertTrue(all(u.startswith(self.base) for u in doc_reqs), doc_reqs)

        page2, reqs2 = self.open("pro/", 1280)
        page2.fill("#sandboxSearchInput", "whiteboard OCR")
        self.assertIn("IMG_4092_whiteboard_scan.png", page2.inner_text("#sandboxResults"))
        page2.click("#sandboxTabTidy")
        page2.click("#sandboxApproveBtn")
        self.assertIn("Journal V2 committed", page2.inner_text("#sandboxTidyStatus"))
        page2.click("#sandboxUndoBtn")
        self.assertIn("Undone", page2.inner_text("#sandboxTidyStatus"))
        self.assertTrue(all(u.startswith(self.base) for u in reqs2))


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


if __name__ == "__main__":
    unittest.main()
