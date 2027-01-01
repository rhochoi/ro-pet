"""판매 사이트(site/, docs/SITE-PLAN.md P4): 정적 페이지가 서로 잘 이어지고, 외부 요청 없이 뜨고, 결제 링크가 비면 버튼이 꺼져 있다."""
import functools
import gzip
import hashlib
import http.server
import json
import re
import shutil
import struct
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
# 홈은 영어(/)와 한국어(/ko/) 한 쪽씩이고 앱 저장소의 site-src/에서 굽는다(2027-01-01 개편). 돌아다니는 ro-roam은 홈·문서 밖 쪽에만 붙는다
HOME_PAGES = ["index.html", "ko/index.html", "docs/index.html", "ko/docs/index.html"]
POLICY_PAGES = ["privacy/index.html", "terms/index.html", "refund/index.html"]
DETAIL_PAGES = POLICY_PAGES + ["thanks/index.html"]
ROAM_PAGES = DETAIL_PAGES + ["ko/" + page for page in DETAIL_PAGES]
ALL_PAGES = HOME_PAGES + ROAM_PAGES
# 사이트 밖으로 거는 링크는 여기만(비공개 ro.bot 저장소 링크는 방문자에게 404, 기획서 '위험')
BUY = "https://license.getropet.com/buy?plan=ro"
DMG = "https://github.com/rhochoi/ro-pet/releases/latest/download/ro-pet.dmg"
PRICE = "$9.99"   # Polar 상품 "ro for Mac"의 가격과 같아야 한다(2026-12-29)
EXTERNAL_OK = ("https://github.com/rhochoi/ro-pet/", "https://polar.sh/", BUY)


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


def png_size(path):
    return struct.unpack(">II", path.read_bytes()[16:24])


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
                path = value.split("#")[0]
                target = (base / path).resolve()
                if path == "" or path.endswith("/"):
                    target = target / "index.html"
                self.assertTrue(target.exists(), f"{page}: {tag} {attr}={value!r}")
                self.assertTrue(SITE.resolve() in target.parents or target.parent == SITE.resolve(), value)

    def test_korean_navigation_and_language_switches(self):
        # 언어 전환을 제외한 내부 링크는 한국어에 머문다. 동의 안내 등 본문 위치까지 확인한다.
        for page in (p for p in ALL_PAGES if p.startswith("ko/")):
            other = page.removeprefix("ko/")
            for source, target in [(page, other), (other, page)]:
                base = (SITE / source).parent
                linked = set()
                for tag, _, url in refs(source):
                    if tag != "a" or url.startswith(("https:", "mailto:")):
                        continue
                    path, _, anchor = url.partition("#")
                    dest = (base / path).resolve() if path else SITE / source
                    if dest.is_dir():
                        dest = dest / "index.html"
                    if anchor:
                        self.assertIn(f'id="{anchor}"', dest.read_text(encoding="utf-8"), (source, url))
                    linked.add(dest.relative_to(SITE).as_posix())
                self.assertIn(target, linked, source)
                if source == page:
                    self.assertEqual({q for q in linked if not q.startswith("ko/")}, {other}, page)
                    self.assertTrue({"ko/" + p for p in POLICY_PAGES} <= linked, page)

    def test_korean_policy_and_purchase_details(self):
        for slug in ("terms", "privacy", "refund"):
            html = (SITE / "ko" / slug / "index.html").read_text(encoding="utf-8")
            en = _plain(f"{slug}/index.html")
            date = re.search(r"Last updated (\d{4}-\d{2}-\d{2})", en)[1]
            self.assertIn(f'datetime="{date}"', html)
            self.assertIn(f"https://getropet.com/ko/{slug}/</loc>", (SITE / "sitemap.xml").read_text())
        for slug, words in {
            "terms": (PRICE, "20일", "21일째", "14일", "Mac 5대", "기존 메모"),
            "privacy": ("보내도 돼", "보내지 마", "ro가 보내는 것", "내 답 지우기…", "일별 기록", "15초마다", "일주일", "Mac 5대"),
            "refund": ("14일", "전액 환불", "Polar 고객 포털", "support@getropet.com", "겨울 세트", "~/.ro/notes.md"),
            "thanks": ("데려가기…", "이미 샀어", "이메일", "Mac 5대"),
        }.items():
            text = _plain(f"ko/{slug}/index.html")
            for word in words:
                self.assertIn(word, text, slug)

    def test_korean_font_and_site_copy(self):
        font = SITE / "assets/fonts/ro-ko.woff2"
        self.assertEqual(font.read_bytes()[:4], b"wOF2")
        self.assertLess(font.stat().st_size, 160_000)   # 한글 전체 파일로 바뀌지 않게 한다
        self.assertIn("SIL OPEN FONT LICENSE", (font.parent / "OFL.txt").read_text(encoding="utf-8"))
        css = (SITE / "assets/ko.css").read_text(encoding="utf-8")
        self.assertIn('url("fonts/ro-ko.woff2")', css)
        self.assertNotRegex(css, r"https?:|@import")
        for page in ALL_PAGES:
            html = (SITE / page).read_text(encoding="utf-8")
            ko = page.startswith("ko/")
            self.assertEqual("assets/ko.css" in html, ko, page)
            self.assertEqual("assets/fonts/ro-ko.woff2" in html, ko, page)
            if ko:
                self.assertNotRegex(_plain(page), r"당신|(?:습니다|합니다|됩니다|하십시오)[.!?]|다운로드하기|클릭하기", page)
        self.assertIn("자동으로 결제하지 않아요", _plain("ko/terms/index.html"))
        self.assertIn("만든 사람에게 보내기", _plain("ko/privacy/index.html"))
        self.assertNotIn("Fonts come from your own device", _plain("privacy/index.html"))

    def test_no_external_resources_and_only_known_links(self):
        for page in ALL_PAGES:
            for tag, _attr, value in refs(page):
                if tag == "link" and value.startswith("https://getropet.com/"):   # canonical·hreflang: 검색 엔진용 주소라 브라우저가 부르지 않는다
                    continue
                if tag in ("script", "link", "img"):  # 글꼴을 포함해 페이지를 읽을 때 외부로 요청하지 않는다
                    self.assertFalse(value.startswith(("http:", "https:", "//")), f"{page}: {value}")
                elif value.startswith(("http:", "https:")):
                    self.assertTrue(value.startswith(EXTERNAL_OK), f"{page}: {value}")
            self.assertNotIn("rhochoi/ro.bot", (SITE / page).read_text(encoding="utf-8"))

    def test_prices_and_promises_match_the_plan(self):
        self.assertFalse((SITE / "pro").exists())
        self.assertFalse((SITE / "license").exists())
        for page in ("terms/index.html", "refund/index.html"):
            self.assertIn("14 days", (SITE / page).read_text(encoding="utf-8"))
        for path in SITE.rglob("*.html"):
            self.assertNotRegex(path.read_text(encoding="utf-8"), r"ro pro|\b[Pp]ro (is|keeps|payment)|subscription ends", path)

    def test_pages_do_not_describe_how_ro_looks(self):
        # 생김새는 그림이 말한다. 글로 설명하지 않는다(감사 2026-12-11 #6)
        words = re.compile(r"rounded layers|three layers|two eyes|no mouth|둥근 층|층 세 개|눈 두 개|입이 없", re.I)
        for path in SITE.rglob("*.html"):
            text = re.sub(r"<!--.*?-->|<[^>]+>", " ", path.read_text(encoding="utf-8"), flags=re.S)
            self.assertIsNone(words.search(text), path)

    def test_docs_show_the_way_to_the_wardrobe(self):
        # 문서에서는 옷장 가는 길을 앱 메뉴 글자 그대로 알려 준다
        swift = (SITE.parent / "ro" / "pet_mac.swift").read_text(encoding="utf-8")
        self.assertIn('L("Wardrobe…")', swift)
        self.assertIn('"Wardrobe…": "옷장…"', swift)
        self.assertIn("Right-click ro → Wardrobe…", (SITE / "docs" / "index.html").read_text(encoding="utf-8"))
        self.assertIn("ro 우클릭 → 옷장…", (SITE / "ko" / "docs" / "index.html").read_text(encoding="utf-8"))

    def test_one_support_address_written_in_the_page(self):
        # 스크립트가 돌기 전에도, 어느 페이지에서도 같은 주소 하나만 보인다
        import re
        found = set()
        for path in SITE.rglob("*.html"):
            html = path.read_text(encoding="utf-8")
            self.assertNotIn("coming soon", html.lower(), path)
            self.assertNotIn("data-support", html, path)
            found |= set(re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", html))
        self.assertEqual(found, {"support@getropet.com"})

    def test_legal_pages_describe_what_is_sold(self):
        # ro 한 번 결제·코스튬 포함·만료 없음·본인 Mac 5대까지·이미 받은 사람은 그대로(2026-12-29)
        terms, refund, privacy = (_plain(f"{p}/index.html") for p in ("terms", "refund", "privacy"))
        for text in (PRICE, "paid once", "doesn't expire", "Santa hat", "Scarf", "Rudolph", "up to 5 of your own Macs",
                     "tax may be added at checkout",     # 가격은 세금 별도: 사는 곳에 따라 결제 화면에서 더해진다(2026-12-12)
                     "you don't need to buy it"):
            self.assertIn(text, terms)
        self.assertNotIn("one Mac at a time", terms + (SITE / "assets/ro-roam/ro-roam.js").read_text(encoding="utf-8"))
        self.assertIn("you keep ro and the costumes", refund)          # 겨울 세트를 산 사람에게 한 약속은 그대로다
        self.assertIn("every 15 seconds for up to 2 hours, then once an hour for up to a week", privacy)
        self.assertIn("We don’t save or log that email", privacy)      # '이미 샀어'

    def test_trial_is_told_before_the_download(self):
        """7일 조용, 21일째부터 잠금, 2027-01-01 전에 쓰던 사람은 무료. 앱 코드와 맞는지는 앱을 만드는 저장소의 시험이 본다."""
        terms = _plain("terms/index.html")
        for text in ("free for 20 days", "After 7 days", "After 20 days", "every 10 minutes", "You can still read and copy your notes", "before 2027-01-01"):
            self.assertIn(text, terms)
        for page, words in (("index.html", ("Try ro free for 20 days", "What happens after 20 days?")), ("ko/index.html", ("20일 무료로 써 보기", "20일이 지나면 어떻게 돼요?"))):
            for w in words:
                self.assertIn(w, _plain(page), page)
        self.assertIn("(For 7 days.)", _plain("index.html"))
        self.assertIn("(7일 동안은)", _plain("ko/index.html"))

    def test_nothing_still_says_ro_is_free(self):
        """체험은 무료지만 ro가 무료는 아니다."""
        for path in (*SITE.rglob("*.html"), SITE / "assets/ro-roam/ro-roam.js", SITE / "assets/live.js"):
            text = path.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"(?i)\$4\.99|ro는 무료|ro 무료로 받기|get ro, free|download free|ro is free(?! for \d+ days)|i'm free|it's free(?! for \d+ days)|\bfree ·|a free notepad", path)
        share = (SITE.parent / "scripts/build-site-share.py").read_text(encoding="utf-8")
        self.assertNotRegex(share, r"Free\.|무료")

    def test_download_buttons_are_counted_and_buying_goes_through_our_server(self):
        """받기 버튼은 모두 최신 설치 파일 하나를 받고 허브가 센다. 결제 링크는 우리 서버를 지난다."""
        for page in ("index.html", "ko/index.html", "docs/index.html", "ko/docs/index.html"):
            html = (SITE / page).read_text(encoding="utf-8")
            links = re.findall(r"<a [^>]*>", html)
            self.assertGreaterEqual(len([a for a in links if DMG in a]), 2, page)
            buy = [a for a in links if BUY in a]
            self.assertEqual(len(buy), 0 if "docs" in page else 1, page)
            self.assertTrue(all('rel="nofollow"' in a and "data-dl" not in a for a in buy), page)   # 결제는 서버가 센다
            body = re.sub(r"<noscript>.*?</noscript>", "", html, flags=re.S)
            self.assertTrue(all("data-dl" in a for a in re.findall(r"<a [^>]*>", body) if DMG in a), page)   # 허브가 세는 표시
            self.assertIn(PRICE, _plain(page), page)
        for path in (*SITE.rglob("*.html"), *SITE.rglob("*.js")):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("buy.polar.sh", text, path)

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
        return dict(re.findall(r"--([a-z-]+):\s*(#[0-9A-Fa-f]{6})\b", css))

    def test_text_contrast_meets_wcag_aa(self):
        t = self.tokens()   # 홈의 색(live.css)은 앱을 만드는 저장소의 시험이 본다
        for fg, bg in (("ink", "paper"), ("reading", "paper"), ("reading", "soft"), ("muted", "paper"), ("muted", "card"), ("muted", "soft"), ("paper", "ink")):
            self.assertGreaterEqual(contrast(t[fg], t[bg]), 4.5, f"{fg} on {bg}")

    def test_nothing_on_the_site_looks_yellow(self):
        """사이트가 내보내는 색은 모두 기운이 없거나 찬 쪽이다(사용자 결정 2027-01-01). 따뜻한 색은 앱과 같은 옷 물감 둘(모자의 빨강, 뿔의 갈색)뿐이다."""
        css = "".join((SITE / f"assets/{f}").read_text(encoding="utf-8") for f in ("live.css", "site.css", "ro-roam/ro-roam.css", "icon.svg"))
        found = {h.upper() if len(h) == 6 else "".join(c * 2 for c in h).upper() for h in re.findall(r"#([0-9A-Fa-f]{6}|[0-9A-Fa-f]{3})(?![0-9A-Za-z])", css)}
        self.assertGreater(len(found), 10)
        self.assertEqual({h for h in found if int(h[:2], 16) > int(h[4:], 16)}, {"D8483C", "9A6846"})
        self.assertNotRegex(css, r"rgba\((?!\s*(\d+),\s*\1,\s*\1\b|5, ?54, ?89|223, ?226, ?229)")

    def test_ro_follows_the_brand_mark(self):
        # "ro pet viz": ro는 먹 층(검은 판에선 흰 잉크), 왼쪽 정렬. 사이트에 주황은 없다
        css = (SITE / "assets/site.css").read_text(encoding="utf-8")
        self.assertNotIn("F3874E", css.upper())
        self.assertIn(".ro-mark .ro-b { fill: var(--ink); }", css)
        for page in ALL_PAGES:
            self.assertIn('class="ro-mark', (SITE / page).read_text(encoding="utf-8"), page)

    def test_icon_fills_the_circle_google_cuts(self):
        """검색 결과는 아이콘을 원으로 자른다. 앱 아이콘처럼 둘레가 비어 있으면 그 자리가 하얗게 보였다(2026-12-23)."""
        for page in ALL_PAGES:
            links = [v for tag, _a, v in refs(page) if tag == "link"]
            for name in ("favicon.ico", "assets/icon.svg", "assets/icon-192.png", "assets/icon-180.png"):   # Google 문서의 지원 형식에 SVG가 없다
                self.assertTrue(any(v.endswith(name) for v in links), f"{page}: {name}")
        svg = (SITE / "assets/icon.svg").read_text(encoding="utf-8")
        self.assertRegex(svg, r'<rect width="1024" height="1024" rx="\d+" fill="url\(#bg\)"/>')     # 바탕이 끝까지 찬다
        app = (SITE.parent / "assets/icon/ro.svg").read_text(encoding="utf-8")
        self.assertEqual(svg.split("<!-- head")[1], app.split("<!-- head")[1])       # 얼굴은 앱 아이콘과 같다
        for face in (svg, app):     # 아이콘에도 누런 기가 없다(사용자 결정 2027-01-01)
            for c in re.findall(r"#([0-9A-F]{6})", face):
                self.assertGreaterEqual(int(c[4:], 16), int(c[:2], 16), c)
        self.assertEqual([png_size(SITE / f"assets/icon-{n}.png") for n in (192, 180)], [(192, 192), (180, 180)])
        ico = (SITE / "favicon.ico").read_bytes()
        self.assertEqual({ico[6 + 16 * i] for i in range(struct.unpack("<H", ico[4:6])[0])}, {16, 32, 48})

    def test_shared_links_show_a_sharp_picture_and_point_home(self):
        origin = "https://getropet.com/"
        for page, lang in (("index.html", "en"), ("ko/index.html", "ko"), ("docs/index.html", "en"), ("ko/docs/index.html", "ko")):
            html = (SITE / page).read_text(encoding="utf-8")
            meta = dict(re.findall(r'<meta (?:property|name)="([\w:]+)" content="([^"]*)"', html))
            url = origin + page.removesuffix("index.html")
            self.assertEqual(meta["og:url"], url)
            self.assertIn(f'<link rel="canonical" href="{url}">', html)
            self.assertEqual((meta["og:title"], meta["og:description"]), (re.search("<title>(.*?)</title>", html)[1], meta["description"]))
            self.assertEqual((meta["og:site_name"], meta["twitter:card"]), ("ro", "summary_large_image"))
            picture = SITE / meta["og:image"].removeprefix(origin)
            self.assertEqual(picture.name, f"share-{lang}.png")
            self.assertEqual(png_size(picture), (int(meta["og:image:width"]), int(meta["og:image:height"])))
            self.assertEqual(png_size(picture), (2400, 1260))
            self.assertLess(picture.stat().st_size, 600_000)
            base = page.removesuffix("index.html").removeprefix("ko/")
            self.assertEqual(re.findall(r'<link rel="alternate" hreflang="([\w-]+)" href="([^"]+)"', html),
                             [("en", origin + base), ("ko", origin + "ko/" + base), ("x-default", origin + base)])
        site = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', (SITE / "index.html").read_text(encoding="utf-8"))[1])
        self.assertEqual((site["@type"], site["name"], site["url"]), ("WebSite", "ro", origin))

class SiteAxeRegressionTest(unittest.TestCase):
    """2026-12-09 axe-core 4.10.2 감사에서 나온 위반이 돌아오지 않게 고정한다."""

    def test_axe_findings_stay_fixed(self):
        self.assertIn('(doc.querySelector("main") || doc.body).appendChild(box)',
                      (SITE / "assets/ro-home.js").read_text(encoding="utf-8"))   # 랜드마크 밖 내용 없음


class SiteRoamStaticTest(unittest.TestCase):
    """사이트를 돌아다니는 ro(site/assets/ro-roam): 모든 쪽에 붙고, 요청을 보내지 않고, 먼저 말하지 않는다."""
    JS = SITE / "assets/ro-roam/ro-roam.js"
    CSS = SITE / "assets/ro-roam/ro-roam.css"

    def test_every_page_loads_ro_from_its_own_origin(self):
        for page in ROAM_PAGES:
            html = (SITE / page).read_text(encoding="utf-8")
            up = "../" * page.count("/")
            self.assertIn(f'<script src="{up}assets/ro-roam/ro-roam.js"', html, page)
            self.assertIn(f'href="{up}assets/ro-roam/ro-roam.css"', html, page)
        for page in HOME_PAGES:   # 홈·문서에는 ro가 하나씩만 있다(ro-roam의 문답을 싣지 않는다)
            html = (SITE / page).read_text(encoding="utf-8")
            self.assertNotIn("ro-roam", html, page)
            self.assertIn("assets/ro-home.js" if "docs/" in page else "assets/live.js", html, page)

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
        # 2026-11-23: 라이선스 키는 사용자에게서 없앴다. 결제하면 앱이 설치 토큰으로 스스로 받아 온다
        for page in ALL_PAGES:
            html = (SITE / page).read_text(encoding="utf-8")
            self.assertNotRegex(html, r"RO1\.|Save key|[Pp]aste the key|License…|License help", page)

    def test_promises_admit_the_license_pickup(self):
        # ro/licensenet.py가 있는 한, "아무것도 안 나간다"고 쓰지 않고 무엇을 언제 보내는지 적는다
        if not (self.ROOT / "ro/licensenet.py").exists():
            return
        privacy, readme = self.read("site/privacy/index.html"), self.read("README.md")
        self.assertIn("random install ID", privacy)
        self.assertNotIn("keeps no database", privacy)
        self.assertIn("ro/licensenet.py", readme)
        self.assertNotIn("인터넷은 직접 `ro update`를 실행할 때만", readme)

    def test_name_is_lowercase_ro(self):
        css = self.read("site/assets/site.css")
        self.assertNotIn("text-transform: uppercase", css)


def _plain(path):
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>|<!--.*?-->", " ", (SITE / path).read_text(encoding="utf-8"), flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text)).replace("&amp;", "&").replace("&rsquo;", "\u2019")


def _copy(path):
    """홈 쪽이 live.js에 건네는 말"""
    return json.loads(re.search(r'<script type="application/json" id="copy">(.*?)</script>', (SITE / path).read_text(encoding="utf-8"), re.S)[1])


class SiteMatchesAppTest(unittest.TestCase):
    """앱에 기능이 생기면 사이트 문서에도 적혀야 한다(2026-12-19 감사: 기능 PR이 사이트를 건드리지 않아 문서가 낡았다).

    새 메뉴 항목이 생기면 이 시험이 깨진다. 문서(site/docs, site/ko/docs)에 적거나,
    적지 않을 이유를 EXEMPT에 남긴다."""

    # 문서에 적지 않는 메뉴 항목과 이유
    EXEMPT = {
        "Preview expressions & motion": "개발용: 배포 앱(ro.app)에는 없다",
        "Ask me things sometimes": "ro's questions 하위 항목: 부모 항목을 적었다",
        "Send feedback…": "0.12.0에서 '기능 제안하기…'로 바뀌었다(이 저장소의 ro/는 0.11.0 코드)",
        "Quit ro": "문서에는 Quit으로 적는다",
    }
    ALIAS = {"Quit ro": "Quit"}  # 문서가 줄여 쓰는 이름
    # 이 저장소의 ro/는 0.11.0 코드이고 배포되는 앱은 0.12.0이다. 그사이 한국어 이름이 바뀐 항목
    RENAMED_KO = {"Open panel": "창 열기", "Close panel": "창 닫기", "Notice my pauses": "쉴 때 말 걸기"}

    @classmethod
    def setUpClass(cls):
        cls.swift = (SITE.parent / "ro" / "pet_mac.swift").read_text(encoding="utf-8")
        cls.en = _plain("docs/index.html")
        cls.ko = _plain("ko/docs/index.html")

    def menu_titles(self):
        titles = set()
        for m in re.finditer(r"NSMenuItem\(title: L\(([^)]*)\)", self.swift):
            titles.update(re.findall(r'"([^"]+)"', m.group(1)))
        return titles

    def korean(self, title):
        m = re.search(r'"%s": "([^"]+)"' % re.escape(title), self.swift)
        return m.group(1) if m else None

    def test_every_menu_item_is_named_in_the_english_docs(self):
        titles = self.menu_titles()
        self.assertGreaterEqual(len(titles), 10, "메뉴 항목을 못 찾았다. 추출 정규식을 확인")
        missing = [t for t in sorted(titles) if t not in self.EXEMPT and t.rstrip("…") not in self.en]
        self.assertEqual(missing, [], "앱 메뉴에 있는데 site/docs에 안 적힌 항목. 문서에 적거나 EXEMPT에 이유를 남긴다")

    def test_every_menu_item_is_named_in_the_korean_docs(self):
        missing = []
        for t in sorted(self.menu_titles()):
            ko = self.RENAMED_KO.get(t) or self.korean(t)
            if t in self.EXEMPT or ko is None:
                continue  # 번역 사전에 없는 항목은 영어 시험이 잡는다
            if ko.rstrip("…") not in self.ko:
                missing.append((t, ko))
        self.assertEqual(missing, [], "앱 메뉴 번역이 site/ko/docs에 안 적힌 항목")

    def test_docs_describe_the_features_the_window_has(self):
        html = (SITE.parent / "ro" / "pet_ui" / "pet.html").read_text(encoding="utf-8")
        look = [w for w in ("Light", "Dark", "Clay", "Glass", "Small", "Medium", "Big", "Walking") if w in html]
        self.assertEqual(len(look), 8, "상태창 Look 항목이 바뀌었다. 문서의 Look 설명도 바꾼다")
        for word in look:
            self.assertIn(word, self.en, f"site/docs에 Look 항목 {word} 없음")
        for word in ("note", "music", "Reduce Motion", "Wardrobe", "menu bar"):
            self.assertIn(word.lower(), self.en.lower(), f"site/docs에 {word} 설명 없음")
        for word in ("메모", "음악", "동작 줄이기", "옷장", "메뉴 막대", "라이트", "다크", "클레이", "글래스"):
            self.assertIn(word, self.ko, f"site/ko/docs에 {word} 설명 없음")

    def test_home_note_is_the_apps_own_editor(self):
        # 홈의 편집기는 앱 0.12.0의 편집기 코드 그대로다. 앱 코드와 맞는지는 앱을 만드는 저장소의 시험이 본다.
        # 이 저장소의 ro/는 0.11.0이라 견줄 수 없으므로, 여기서는 옮긴 파일을 손으로 고치지 않았는지만 본다
        digest = hashlib.sha256((SITE / "assets/note.js").read_bytes()).hexdigest()
        self.assertEqual(digest, "5df3a7a591bab403e4ef3a1fa5fa933251b8daf7434f0efde58095461104d3b9")

    def test_home_facts_match_the_app_and_refund_page(self):
        for page, days in (("index.html", "14 days"), ("ko/index.html", "14일")):
            text = _plain(page)
            for fact in (PRICE, days, "~/.ro/notes.md", "Apple", "macOS 13"):
                self.assertIn(fact, text, page)
        self.assertIn("I won’t bother you.", _plain("index.html"))   # 슬로건은 바꾸지 않는다
        self.assertIn("귀찮게 안 할게.", _plain("ko/index.html"))

    def test_home_is_the_one_built_in_the_app_repository(self):
        # 홈은 앱을 만드는 저장소의 site-src/에서 굽는다. 여기서는 옮긴 파일을 손으로 고치지 않았는지만 본다
        for name, want in (("live.js", "aedfe1ae422ed4cded57eb6fc6833525a9b9f5ba01d7b27fd09b6a2b50f1e2ac"),
                           ("live.css", "fc7b14604f16b59e603f360f498f0ebbcab1c87e5a0dbf88686c843c774e4823")):
            self.assertEqual(hashlib.sha256((SITE / "assets" / name).read_bytes()).hexdigest(), want, name)

    def test_home_stays_light(self):
        """홈의 HTML·CSS·JS는 압축해서 30KB 안쪽이다. 한국어 글꼴의 크기는 따로 확인한다."""
        for page in ("index.html", "ko/index.html"):
            files = [page, "assets/live.css", "assets/live.js"]
            if page.startswith("ko/"):
                files.append("assets/ko.css")
            self.assertLess(sum(len(gzip.compress((SITE / f).read_bytes())) for f in files), 30_000, page)


class SiteInteractiveTest(unittest.TestCase):
    """살아 있는 인터랙티브 웹 펫(site/index.html) 검증."""

    def test_home_and_docs_scripts_send_nothing(self):
        for rel in ("assets/live.js", "assets/ro-home.js"):
            js = (SITE / rel).read_text(encoding="utf-8").replace('"http://www.w3.org/2000/svg"', "")   # SVG 이름공간은 요청이 아니다
            for call in ("fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon", "document.cookie", "http://", "https://"):
                self.assertNotIn(call, js, rel)
        for store in ("localStorage", "sessionStorage", "indexedDB"):       # 홈에 쓴 글은 그 쪽 안에만 있다
            self.assertNotIn(store, (SITE / "assets/live.js").read_text(encoding="utf-8"))
        self.assertIn("TYPING_MS = 2500", (SITE / "assets/ro-home.js").read_text(encoding="utf-8"))   # 앱과 같은 기준(IdleTracker.typingBelow = 2.5)
        self.assertIn("typingBelow = 2.5", (SITE.parent / "ro/pet_mac.swift").read_text(encoding="utf-8"))
        self.assertIn("> 75000", (SITE.parent / "ro/pet_ui/pet.js").read_text(encoding="utf-8"))   # 홈·문서의 '75초'
        # 앱 편집기는 닫힐 때 /api/notes로 보낸다. 홈에서는 그 fetch를 쪽 안의 변수로 바꿔 끼운다
        self.assertIn("function makeRoNote(bubble, apiPost, TOKEN, fetch, habit = () => {}) {", (SITE / "assets/note.js").read_text(encoding="utf-8"))
        css = (SITE / "assets/live.css").read_text(encoding="utf-8")
        self.assertIn("prefers-reduced-motion", css)
        for bad in ("F3874E", "text-transform:uppercase", "url("):
            self.assertNotIn(bad, css)
        for page in ("index.html", "ko/index.html"):
            html = (SITE / page).read_text(encoding="utf-8")
            self.assertIn(BUY, html, page)
            self.assertIn('href="docs/"', html, page)
            self.assertNotIn('href="pro/', html, page)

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
let pages = Array(CommandLine.arguments.dropFirst(2))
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
        let jsScript = "({ overflow: Math.max(0, document.documentElement.scrollWidth - document.documentElement.clientWidth) })"
        wv.evaluateJavaScript(jsScript) { res, err in
            if let dict = res as? [String: Any] {
                let ov = (dict["overflow"] as? Int) ?? 999
                if ov > 0 { failures.append("\(page)@\(Int(w))px overflow=\(ov)") }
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
        r = subprocess.run(["swift", "-e", swift_code, str(SITE), *ALL_PAGES], capture_output=True, text=True, timeout=45)
        self.assertEqual(r.returncode, 0, f"WebKit validation failed:\nstdout={r.stdout}\nstderr={r.stderr}")
        self.assertIn("WEBKIT_OK", r.stdout)


@unittest.skipUnless(sync_playwright, "playwright 필요")
class SiteBrowserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        handler = functools.partial(_QuietHandler, directory=str(SITE))
        cls.httpd = _SiteServer(("127.0.0.1", 0), handler)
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
        for file in ALL_PAGES:
            path = file.removesuffix("index.html")
            for width in (375, 1280):
                page, requests = self.open(path, width)
                overflow = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
                self.assertLessEqual(overflow, 0, f"{path} @ {width}px")
                self.assertTrue(all(u.startswith(self.base) for u in requests), requests)

    def test_ro_walks_the_page_and_answers_from_the_page(self):
        page, requests = self.open("privacy/", 1280)
        page.wait_for_selector("#rr-root .rr-body")
        self.assertIn("rr-live", page.get_attribute("html", "class"))
        page.keyboard.press("Alt+r")
        page.wait_for_selector(".rr-panel", state="visible", timeout=5000)
        page.fill("#rr-q", "how much is it")
        page.keyboard.press("Enter")
        page.wait_for_function("document.querySelector('.rr-say').textContent.includes('paid once')", timeout=5000)
        self.assertIn(PRICE, page.text_content(".rr-say"))
        page.fill("#rr-q", "weather forecast tomorrow")
        page.keyboard.press("Enter")
        page.wait_for_function("document.querySelector('.rr-say').textContent.includes('or the download')", timeout=5000)
        page.keyboard.press("Escape")
        self.assertTrue(page.is_hidden(".rr-panel"))
        self.assertTrue(all(u.startswith(self.base) for u in requests), requests)

    def test_korean_policy_dialog_and_portal(self):
        page, requests = self.open("ko/refund/", 320)
        page.emulate_media(reduced_motion="reduce")
        # 작은 화면의 ro가 글이나 환불 링크를 가리지 않는다. 눌러서 질문할 수도 있다.
        ro_button = page.locator(".rr-body")
        for at in (0, 320):
            page.evaluate("y => scrollTo({top:y, behavior:'instant'})", at)
            self.assertLessEqual(ro_button.bounding_box()["y"] + ro_button.bounding_box()["height"], 45)
        self.assertEqual(page.get_attribute("[data-portal]", "href"), page.evaluate("RO_SITE.portal"))
        self.assertTrue(page.is_visible("[data-portal]"))
        for button in page.locator(".cta a").all():
            # 이메일 주소의 줄바꿈 규칙이 신청 버튼의 글자를 왼쪽 위로 밀지 않는다.
            offset = button.evaluate("""a => {
                const r = document.createRange();
                r.selectNodeContents(a);
                const label = r.getBoundingClientRect(), box = a.getBoundingClientRect();
                return Math.max(Math.abs(label.x + label.width/2 - box.x - box.width/2),
                                Math.abs(label.y + label.height/2 - box.y - box.height/2));
            }""")
            self.assertLess(offset, 3)
        ro_button.click()
        page.get_by_role("button", name="내 정보도 보내?").click()
        page.locator(".rr-links a").first.click()
        page.wait_for_url(self.base + "ko/privacy/#consent")
        page.keyboard.press("Alt+r")
        page.fill("#rr-q", "환불은 어떻게 신청하나요?")
        page.keyboard.press("Enter")
        page.wait_for_function("document.querySelector('.rr-say').textContent.includes('14일')")
        self.assertEqual(page.locator(".rr-links a").first.evaluate("a => a.href"), self.base + "ko/refund/")
        page.keyboard.press("Escape")
        self.assertTrue(page.is_hidden(".rr-panel"))
        page.locator(".brand").click(timeout=3000)  # 질문 버튼과 홈 링크는 별개의 터치 영역이다
        page.wait_for_url(self.base + "ko/")
        self.assertTrue(all(u.startswith(self.base) for u in requests), requests)

    def test_korean_headings_and_body_use_local_font(self):
        for file in (name for name in ALL_PAGES if name.startswith("ko/")):
            page, requests = self.open(file.removesuffix("index.html"), 390)
            styles = page.evaluate("""async () => {
                await document.fonts.ready;
                const title = getComputedStyle(document.querySelector("h1"));
                const copy = getComputedStyle(document.querySelector(".hero-words > span, p.lede"));
                return [Array.from(document.fonts).some(f => f.family.includes("ro Korean") && f.status === "loaded"),
                        title.fontFamily, copy.fontFamily, Number(title.fontWeight), Number(copy.fontWeight),
                        parseFloat(copy.lineHeight) / parseFloat(copy.fontSize)];
            }""")
            self.assertTrue(styles[0], file)
            self.assertTrue(all("ro Korean" in s.split(",")[0] for s in styles[1:3]), file)
            self.assertGreaterEqual(styles[3] - styles[4], 200, file)
            self.assertGreaterEqual(styles[5], 1.5, file)
            self.assertEqual([u for u in requests if u.endswith(".woff2")], [self.base + "assets/fonts/ro-ko.woff2"])

    def test_korean_letter_fits_short_phone_even_without_the_font(self):
        for fallback in (False, True):
            ctx = self.browser.new_context(viewport={"width": 320, "height": 640}, has_touch=True,
                                           is_mobile=True, reduced_motion="reduce")
            self.addCleanup(ctx.close)
            page = ctx.new_page()
            if fallback:
                page.route("**/*.woff2", lambda route: route.abort())
            page.goto(self.base + "ko/")
            page.evaluate("document.fonts.ready")
            letter = page.locator(".letter-page")
            self.assertIn(_copy("ko/index.html")["letter"][-1], letter.inner_text())
            self.assertLessEqual(letter.evaluate("e => e.scrollHeight - e.clientHeight"), 1, fallback)
            card = page.locator(".letter").bounding_box()
            self.assertLessEqual(card["y"] + card["height"], page.locator(".desk .ro").bounding_box()["y"])

    def test_korean_menu_labels_stay_with_their_particles(self):
        page, _ = self.open("ko/terms/", 320)
        page.evaluate("document.fonts.ready")
        label = page.get_by_text("쉴 때 말 걸기", exact=False)
        self.assertTrue(label.evaluate("""el => {
            const t = el.firstChild, end = t.textContent.indexOf("걸기’") + 3;
            const next = t.textContent.indexOf("를", end);
            const range = document.createRange();
            range.setStart(t, end - 1);
            range.setEnd(t, next + 1);
            return range.getClientRects().length === 1;
        }"""))

    def test_korean_copy_wraps_without_forced_line_breaks(self):
        page, _ = self.open("ko/", 320)
        month = _copy("ko/index.html")["month"]
        for width in (320, 390, 640, 768, 1280):
            page.set_viewport_size({"width": width, "height": 844})
            for day, *_ in month:
                page.eval_on_selector(".month-days input", "(r,d) => { r.value = d; r.dispatchEvent(new Event('input')); }", day)
                failures = page.evaluate("""() => {
                  const clipped = [...document.querySelectorAll('.menubar, .hero-words, .two, .month-line, .month-fact, .more a')]
                    .filter(e => e.scrollWidth > e.clientWidth + 1 || e.getBoundingClientRect().right > innerWidth + 1)
                    .map(e => e.textContent);
                  const line = getComputedStyle(document.querySelector('.month-line'));
                  if (line.whiteSpace !== 'normal' || line.wordBreak !== 'keep-all') clipped.push('trial quote');
                  return clipped;
                }""")
                self.assertFalse(failures, (width, day, failures))

    def test_ro_rests_and_reduced_motion_keeps_it_home(self):
        page, _ = self.open("privacy/", 1280)
        page.wait_for_selector(".rr-toggle")
        page.click(".rr-toggle")
        self.assertEqual(page.get_attribute(".rr-toggle", "aria-pressed"), "true")
        self.assertTrue(page.evaluate("RO_ROAM.state().rest"))
        ctx = self.browser.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
        self.addCleanup(ctx.close)
        calm = ctx.new_page()
        calm.goto(self.base + "privacy/")
        calm.wait_for_selector("#rr-root .rr-body")
        before = calm.evaluate("RO_ROAM.state().perch")
        calm.wait_for_timeout(3500)
        self.assertEqual(calm.evaluate("RO_ROAM.state().perch"), before)    # 동작 줄이기: 앉은 자리에서 돌아다니지 않는다
        self.assertTrue(calm.is_hidden(".rr-toggle"))

    def test_ro_can_be_petted(self):
        page, _ = self.open("privacy/", 1280)
        page.wait_for_selector("#rr-root .rr-body")
        page.click(".rr-toggle")                             # 쉬게 해서 제자리에 둔 뒤 쓰다듬는다(홈 밖에서는 계속 돌아다닌다)
        page.wait_for_function("RO_ROAM.state().st === 'idle'", timeout=5000)
        page.wait_for_timeout(800)
        x, y, w, h = page.eval_on_selector(".rr-body", "e => { const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; }")
        cx, cy, a = x + w / 2, y + h * 0.35, w * 0.4          # 몸 안에서만 쓰다듬는다: 몸을 벗어나면 한 번의 쓰다듬기가 끊긴다
        page.mouse.move(cx - a, cy)
        for i in range(14):                                  # 가만히 얹은 손은 쓰다듬기가 아니다. 왔다 갔다 해야 한다
            page.mouse.move(cx + a if i % 2 == 0 else cx - a, cy, steps=6)
        page.wait_for_function("RO_ROAM.state().petting", timeout=3000)
        self.assertEqual(page.evaluate("RO_ROAM.state().feeling"), "relief")

    def test_ro_fits_small_screens_on_every_page(self):
        for path in ("terms/", "privacy/"):
            page, _ = self.open(path, 375)
            page.wait_for_selector("#rr-root .rr-body")
            page.keyboard.press("Alt+r")
            page.wait_for_selector(".rr-panel", state="visible")
            box = page.eval_on_selector(".rr-panel", "e => { const r = e.getBoundingClientRect(); return [r.left, r.right]; }")
            self.assertGreaterEqual(box[0], 0, path)
            self.assertLessEqual(box[1], 375, path)

    def test_portal_link_follows_config(self):
        page, _ = self.open("refund/", 1280)
        page.evaluate("() => { RO_SITE.portal = 'https://portal.example.test/x'; RO_SITE_APPLY(); }")
        self.assertEqual(page.get_attribute("[data-portal]", "href"), "https://portal.example.test/x")
        self.assertTrue(page.is_visible("[data-portal]"))  # 포털은 https 주소가 설정돼 있을 때만 보인다
        page.evaluate("() => { RO_SITE.portal = 'javascript:alert(1)'; RO_SITE_APPLY(); }")
        self.assertEqual(page.get_attribute("[data-portal]", "href"), "https://portal.example.test/x")  # https가 아니면 바뀌지 않는다

    def test_thanks_title_breaks_between_sentences(self):
        lines_js = """() => { const e = document.querySelector('h1'), r = document.createRange(), lines = {};
          const tw = document.createTreeWalker(e, NodeFilter.SHOW_TEXT); let n;
          while ((n = tw.nextNode())) for (let i = 0; i < n.length; i++) { r.setStart(n, i); r.setEnd(n, i + 1);
            const b = r.getClientRects()[0]; if (b) { const k = Math.round(b.top); lines[k] = (lines[k] || '') + n.data[i]; } }
          return Object.keys(lines).sort((a, b) => a - b).map(k => lines[k].replace(/\\u00a0/g, ' ').trim()); }"""
        # 글꼴(CI의 Linux 등)에 따라 좁은 폭에서는 셋째 줄이 생길 수 있다. 문장 사이에서 꺾이고 ro와 is가 붙어 있는지만 본다
        for width in (320, 360, 390, 768, 1280):
            page, _ = self.open("thanks/", width)
            lines = page.evaluate(lines_js)
            self.assertEqual(lines[0], "Thank you.", width)
            self.assertTrue(lines[1].startswith("ro is"), (width, lines))       # 이름과 동사가 갈리지 않는다

    def test_note_toolbar_both_languages(self):
        expected = {
            "": ("Formatting", [
                ("h1", "#", "Title", "Title (# + Space)"),
                ("li", "-", "List", "List (- + Space)"),
                ("todo", "[]", "To-do", "To-do ([] + Space)"),
                ("quote", ">", "Quote", "Quote (> + Space)"),
                ("code", "```", "Code block", "Code block (``` + Space)"),
                ("bold", "**", "Bold", "Bold (**text** or ⌘B)"),
            ]),
            "ko/": ("서식", [
                ("h1", "#", "제목", "제목 (# + 스페이스)"),
                ("li", "-", "목록", "목록 (- + 스페이스)"),
                ("todo", "[]", "할 일", "할 일 ([] + 스페이스)"),
                ("quote", ">", "인용", "인용 (> + 스페이스)"),
                ("code", "```", "코드 블록", "코드 블록 (``` + 스페이스)"),
                ("bold", "**", "굵게", "굵게 (**글자** 또는 ⌘B)"),
            ]),
        }
        for path, (label, spec) in expected.items():
            page, _ = self.open(path, 1280)
            self.open_note(page)
            self.assertEqual(page.get_attribute("#noteHints", "aria-label"), label)
            got = page.evaluate("""() => [...noteHints.children].map(b => [
                b.dataset.f, b.textContent, b.getAttribute('aria-label'), b.getAttribute('title')
            ])""")
            self.assertEqual([tuple(x) for x in got], spec)
            page.keyboard.type("abc")
            page.evaluate("""() => {
                const t = noteEditor.lastElementChild.lastChild;
                getSelection().setBaseAndExtent(t,t.length-3,t,t.length)
            }""")
            for kind in ("h1", "li", "todo", "quote", "code", "bold"):
                button = page.locator(f"#noteHints [data-f={kind}]")
                for on in (True, False):
                    button.click()
                    self.assertEqual(page.evaluate("getSelection().toString()"), "abc")
                    self.assertEqual(page.evaluate("""k => {
                        const b = noteEditor.lastElementChild;
                        return k === 'bold' ? !!b.querySelector('b,strong') : b.dataset.t===k
                    }""", kind), on)
            mobile, _ = self.open(path, 360)
            self.open_note(mobile)
            self.assertTrue(mobile.evaluate("""() => {
                const boxes = [...noteHints.children].map(b => b.getBoundingClientRect());
                const pane = paneNotes.getBoundingClientRect();
                return boxes.length === 6 && boxes.every(b => b.top === boxes[0].top) && boxes.at(-1).right <= pane.right + 1;
            }"""))

    def test_equal_toolbar_buttons(self):
        for width in (320, 360, 1280):
            page, _ = self.open("", width)
            self.open_note(page)
            boxes = page.evaluate("""() => {
                const pane = paneNotes.getBoundingClientRect();
                return [...noteHints.children].map(b => {
                    const r = b.getBoundingClientRect();
                    return [r.width, r.top, r.left-pane.left, pane.right-r.right, b.scrollWidth-b.clientWidth];
                });
            }""")
            self.assertEqual(len(boxes), 6)
            self.assertTrue(all(w > 0 and abs(w-boxes[0][0]) < .1 and top == boxes[0][1]
                                and min(left, right) >= -.1 and overflow <= 0
                                for w, top, left, right, overflow in boxes), boxes)

    def open_note(self, page, scene="hero"):
        """무대의 ro를 진짜 마우스로 누른다. 걷고 있을 수 있어 누르기 직전에 자리를 잰다"""
        ro = f"[data-scene={scene}] .ro"
        page.wait_for_selector(ro, state="attached")
        page.evaluate("s => document.querySelector(s).scrollIntoView({block: 'center', behavior: 'instant'})", ro)
        page.wait_for_timeout(200)
        box = page.eval_on_selector(ro, "e => { const r = e.getBoundingClientRect(); return [r.x + r.width * .4, r.y + r.height * .6]; }")
        page.mouse.click(*box)
        page.wait_for_selector(f"[data-scene={scene}] .note:not(.hidden)")
        page.wait_for_timeout(500)                                                       # 펼쳐지는 동안은 자리가 움직인다

    def test_home_note_stays_on_the_page(self):
        for path in ("", "ko/"):
            page, reqs = self.open(path, 1280)
            self.open_note(page)
            self.assertEqual(page.evaluate("document.activeElement.id"), "noteEditor")    # 열면 바로 쓴다
            page.keyboard.type("# ")
            page.keyboard.type("milk")
            self.assertEqual(page.evaluate("noteEditor.lastElementChild.dataset.t"), "h1")   # 앱처럼 #이 제목이 된다
            self.assertIn("home_memo_typed", page.evaluate("RO_FUNNEL.events().map(e => e.event)"))
            self.assertNotIn("milk", page.evaluate("JSON.stringify([{...localStorage}, {...sessionStorage}, document.cookie, RO_FUNNEL.events()])"))
            page.keyboard.press("Escape")
            page.wait_for_selector(".note", state="hidden")
            self.assertTrue(page.evaluate("document.activeElement.classList.contains('ro')"))   # 키보드로도 다시 열 수 있다
            self.open_note(page, "note")                                                 # 아래 칸의 ro를 눌러도 같은 메모다
            self.assertIn("milk", page.inner_text("#noteEditor"))
            self.assertEqual(page.evaluate("getComputedStyle(noteHints.children[2]).backgroundColor"), "rgb(244, 245, 248)")   # 검은 판 위에서도 흰 종이 그대로다
            page.mouse.click(5, 5)                                                       # 딴 데를 누르면 닫힌다
            page.wait_for_selector(".note", state="hidden")
            page.reload()
            self.open_note(page)
            self.assertNotIn("milk", page.inner_text("#noteEditor"))                     # 새로 열면 없다
            self.assertFalse([u for u in reqs if "api" in u or not u.startswith(self.base)], reqs)

    def test_home_note_writes_itself_until_you_touch_it(self):
        page, _ = self.open("", 1280)
        page.evaluate("document.querySelector('[data-scene=note]').scrollIntoView({block: 'center', behavior: 'instant'})")
        title = _copy("index.html")["jots"][0]
        page.wait_for_function("t => window.noteEditor && noteEditor.firstElementChild?.dataset.t === 'h1' && noteEditor.textContent.includes(t)", arg=title, timeout=15000)
        page.click("#noteEditor")
        page.keyboard.press("Meta+ArrowDown")
        page.keyboard.type("mine")
        text = page.inner_text("#noteEditor")
        page.wait_for_timeout(2500)
        self.assertEqual(page.inner_text("#noteEditor"), text)                           # 손대면 시연이 물러난다

    def see(self, page, scene):
        page.evaluate("s => document.querySelector(`[data-scene=${s}]`).scrollIntoView({block: 'center', behavior: 'instant'})", scene)
        page.wait_for_timeout(150)

    def test_home_scenes_answer_what_you_do(self):
        page, _ = self.open("", 1280)
        left = "s => document.querySelector(`[data-scene=${s}] .ro`).getBoundingClientRect().left"
        self.see(page, "type")
        page.click("[data-scene=type] input")
        self.assertEqual(page.input_value("[data-scene=type] input"), "")                # 시연하던 글은 비켜 준다
        page.keyboard.type("hello")
        page.wait_for_timeout(300)
        x = page.evaluate(left, "type")
        page.wait_for_timeout(1500)
        self.assertAlmostEqual(page.evaluate(left, "type"), x, delta=3)                   # 치면 멈춘다
        page.wait_for_function("x => Math.abs(document.querySelector('[data-scene=type] .ro').getBoundingClientRect().left - x) > 12", arg=x, timeout=9000)   # 2.5초 뒤 다시 걷는다
        self.see(page, "music")
        button, words = page.locator(".t-music button:not(.ro)"), []
        for _ in range(2):                                                               # 시연이 먼저 틀었을 수 있어 두 번 눌러 둘 다 나오는지 본다
            button.click()
            words.append(button.inner_text())
        self.assertCountEqual(words, _copy("index.html")["music"])
        self.see(page, "bar")
        page.click(".t-bar .switch")
        self.assertTrue(page.is_checked(".t-bar input"))
        self.see(page, "month")
        month = _copy("index.html")["month"]
        for day, line, fact in month:
            page.evaluate("d => { const r = document.querySelector('.month-days input'); r.value = d; r.dispatchEvent(new Event('input', {bubbles: true})); }", day)
            self.assertEqual(page.text_content(".month-line"), line)
            self.assertIn(fact, page.text_content(".month-fact"))
            self.assertEqual(page.get_attribute("[data-scene=month]", "data-theme"), "dark" if day > 20 else "light")   # 잠기는 날부터 검은 판
        self.assertEqual(page.get_attribute(".month-days input", "aria-valuetext"), "Day 30")
        page.focus(".month-days input")
        page.keyboard.press("Home")
        self.assertEqual(page.text_content(".month-line"), month[0][1])                  # 키보드로도 넘긴다
        page.click(".ask:nth-of-type(2) summary")
        self.assertTrue(page.evaluate("document.querySelectorAll('.ask')[1].open"))
        self.see(page, "slogan")
        self.assertEqual(page.get_attribute(".slogan", "aria-label").split(), "I won’t bother you.".split())   # 글자로 나눠도 한 문장으로 읽힌다

    def test_home_shows_play_without_a_single_error(self):
        """모든 무대를 지나가며 시연이 도는 동안 오류가 하나도 없다. 음악을 틀면 ro가 정말 흔들린다."""
        for path in ("", "ko/"):
            page, _ = self.open(path, 1280)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.reload()
            for scene in ("note", "type", "throw", "music", "sleep", "duck", "bar", "wear", "peek", "month", "slogan"):
                self.see(page, scene)
                page.wait_for_timeout(450)
            self.see(page, "music")
            page.wait_for_function("t => document.querySelector('.t-music button:not(.ro)').innerText === t", arg=_copy(path + "index.html")["music"][1], timeout=6000)
            head = "() => document.querySelector('[data-scene=music] .ro .p:nth-of-type(2), [data-scene=music] .ro g.p').getAttribute('transform')"
            self.assertGreater(len({page.evaluate(head) for _ in range(4) if page.wait_for_timeout(120) is None}), 2)
            self.assertEqual(errors, [], path)

    def test_home_fits_every_width(self):
        for width in (320, 360, 768, 820, 1920):
            for path in ("", "ko/"):
                p, _ = self.open(path, width)
                self.assertLessEqual(p.evaluate("document.documentElement.scrollWidth - innerWidth"), 0, (path, width))
                p.add_style_tag(content="* { letter-spacing: .02em !important }")          # 글자 폭이 넓은 글꼴(Noto 등)을 흉내 낸다
                self.assertLessEqual(p.evaluate("document.documentElement.scrollWidth - innerWidth"), 0, (path, width, "넓은 글꼴"))

    def test_home_holds_still_when_asked(self):
        calm = self.browser.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
        self.addCleanup(calm.close)
        still = calm.new_page()
        still.goto(self.base)
        still.wait_for_selector("[data-scene=slogan] .ro", state="attached")
        self.see(still, "note")
        still.wait_for_function("t => window.noteEditor && noteEditor.textContent.includes(t)", arg=_copy("index.html")["jots"][-1])   # 다 쓴 메모를 바로 보여 준다
        still.wait_for_timeout(300)
        look = """() => [...document.querySelectorAll('.ro')].map(e => e.style.transform.match(/translate\\([^)]*\\)/)[0])"""
        before = still.evaluate(look)
        for scene in ("hero", "type", "throw", "music", "bar", "wear", "slogan"):
            self.see(still, scene)
            still.wait_for_timeout(700)
        self.assertEqual(still.evaluate(look), before)                                   # 동작 줄이기: 모두 제자리

    def test_home_on_a_phone_copies_the_link_for_the_mac(self):
        phone = self.browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, permissions=["clipboard-read", "clipboard-write"])
        self.addCleanup(phone.close)
        tap = phone.new_page()
        tap.goto(self.base + "ko/")
        tap.wait_for_selector("[data-scene=hero] .ro", state="attached")
        self.assertEqual(tap.inner_text("#dl"), "Mac에서 열 링크 복사")                    # 폰: 받기 대신 Mac에서 열 주소 복사
        self.assertEqual(tap.locator(f"a[href='{DMG}']").count(), 0)
        tap.tap("#dl")
        tap.wait_for_function("RO_FUNNEL.events().some((e) => e.event === 'link_copy')")
        self.assertEqual(tap.evaluate("navigator.clipboard.readText()"), self.base + "ko/?from=phone")
        self.assertFalse([e for e in tap.evaluate("RO_FUNNEL.events().map((e) => e.event)") if e.startswith("dmg_click")])   # 복사는 받기로 세지 않는다

    def test_docs_ro_lives_on_the_docs(self):
        for path in ("docs/", "ko/docs/"):
            doc_page, doc_reqs = self.open(path, 1280)
            doc_page.wait_for_function("window.RO_HOME && RO_HOME.state().perch", timeout=5000)
            self.assertTrue(all(u.startswith(self.base) for u in doc_reqs), doc_reqs)

    def test_home_without_scripts_still_says_everything(self):
        ctx = self.browser.new_context(java_script_enabled=False, viewport={"width": 1280, "height": 900})
        self.addCleanup(ctx.close)
        page = ctx.new_page()
        for path, slogan in (("", "I won’t bother you."), ("ko/", "귀찮게 안 할게.")):
            page.goto(self.base + path)
            self.assertTrue(page.is_visible("#dl"))
            self.assertEqual(page.get_attribute("#dl", "href"), DMG)
            self.assertEqual(page.text_content(".slogan").split(), slogan.split())


class _SiteServer(http.server.ThreadingHTTPServer):
    # 한글 글꼴과 스타일, 스크립트를 동시에 요청해도 로컬 서버가 연결을 끊지 않게 한다.
    request_queue_size = 32


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class SiteSearchTest(unittest.TestCase):
    def test_sitemap_lists_only_indexable_pages_that_exist(self):
        urls = re.findall(r"<loc>([^<]+)</loc>", (SITE / "sitemap.xml").read_text(encoding="utf-8"))
        self.assertTrue(urls)
        self.assertEqual(len(urls), len(set(urls)))
        for url in urls:
            self.assertTrue(url.startswith("https://getropet.com/"), url)
            page = SITE / url.removeprefix("https://getropet.com/") / "index.html"
            self.assertTrue(page.is_file(), url)
            self.assertNotIn("noindex", page.read_text(encoding="utf-8"), url)
        self.assertIn("Sitemap: https://getropet.com/sitemap.xml", (SITE / "robots.txt").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
