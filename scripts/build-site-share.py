#!/usr/bin/env python3
"""사이트의 아이콘과 링크 미리보기 그림을 만든다: icon.svg, favicon.ico, icon-192.png, icon-180.png, share-en.png, share-ko.png.

    python3 scripts/build-site-share.py                          # 아이콘만
    python3 scripts/build-site-share.py <Pretendard woff2 폴더>   # 아이콘과 미리보기

- 아이콘: 앱 아이콘(assets/icon/ro.svg)은 macOS 규격이라 둘레 10%가 비어 있다. 검색 결과는 아이콘을 원으로 잘라 그 자리가
  하얗게 보이므로, 사이트는 얼굴은 그대로 두고 그 여백만 먹색으로 채운 그림을 쓴다.
- 미리보기: 홈 첫 화면과 같은 모습이다. 1200x630을 두 배로 그린다. 글꼴은 Pretendard(OFL) Bold·Medium."""
import base64
import io
import re
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tests._pet_browser import launch_chromium  # noqa: E402

SITE = ROOT / "site"
SHARE = {"en": ("I won’t bother you.", "(For 7 days.)", "The Mac notepad with a tiny pet."),
         "ko": ("귀찮게 안 할게.", "(7일 동안은)", "작은 펫이 사는 Mac 메모장이에요.")}


def icon(radius):
    """앱 아이콘 그림 그대로, 둘레의 빈 자리만 같은 먹색으로 채운다. radius는 1024 기준이다."""
    svg, n = re.subn(r'<!-- macOS icon grid.*?-->\s*<rect x="100" .*?/>\s*<rect x="100\.5" .*?/>',
                     f'<!-- web: the ink fills the 100px margin too. Built by scripts/build-site-share.py -->\n  <rect width="1024" height="1024" rx="{radius}" fill="url(#bg)"/>',
                     (ROOT / "assets/icon/ro.svg").read_text(encoding="utf-8"), flags=re.S)
    assert n == 1, "assets/icon/ro.svg의 바탕을 못 찾았다"
    return re.sub(r'\s*<filter id="tile".*?</filter>', "", svg, flags=re.S)


def small(n):
    """탭에 쓰는 16·32px. 줄이기만 하면 눈이 번져서 픽셀에 맞춰 따로 그린다."""
    pill, eyes = {16: ((2, 5, 12, 6), ((7, 7, 2, 2), (10, 7, 2, 2))), 32: ((5, 11, 22, 10), ((15, 14, 3, 4), (20, 14, 3, 4)))}[n]
    box = lambda x, y, w, h, c: f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{min(w, h) / 2}" fill="{c}"/>'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}"><rect width="{n}" height="{n}" rx="{n * 7 // 32}" fill="#000000"/>'
            + box(*pill, "#FFFFFF") + "".join(box(*e, "#000000") for e in eyes) + "</svg>")


def share(lang, fonts):
    big, catch, small = SHARE[lang]
    face = "".join(f"@font-face{{font-family:P;font-weight:{w};src:url(data:font/woff2;base64,"
                   f"{base64.b64encode((fonts / f'Pretendard-{n}.woff2').read_bytes()).decode()})}}" for n, w in (("Bold", 700), ("Medium", 500)))
    size, track = (136, "-.055em") if lang == "en" else (164, "-.05em")
    return f"""<!doctype html><html lang="{lang}"><meta charset="utf-8"><style>{face}
*{{margin:0;box-sizing:border-box}} body{{width:1200px;height:630px;background:#000;padding:16px;font-family:P;color:#000;-webkit-font-smoothing:antialiased}}
main{{position:relative;width:100%;height:100%;background:#fff;border-radius:48px}}
h1{{position:absolute;left:66px;top:78px;font-size:{size}px;line-height:1.1;letter-spacing:{track};font-weight:700;white-space:nowrap}}
p{{position:absolute;left:72px;top:{262 if lang == "en" else 288}px;font-size:44px;font-weight:500;letter-spacing:-.02em;white-space:nowrap;display:flex;align-items:center}}
p+p{{margin-top:62px}}
i{{width:3px;height:52px;background:#000;margin-left:6px}}
svg{{position:absolute;right:53px;bottom:62px;width:226px}}
</style><main><h1>{big}</h1><p>{catch}</p><p>{small}<i></i></p><svg viewBox="0 0 145.67 139.33"><rect width="120.33" height="50.67" rx="25.33"/><rect y="57" width="95" height="38" rx="19"/>
<rect y="101.33" width="145.67" height="38" rx="19"/><g fill="#fff"><rect x="57" y="11.08" width="12.67" height="25.33" rx="6.33"/><rect x="82.33" y="14.25" width="11.08" height="20.58" rx="5.54"/></g></svg></main></html>"""


def main(fonts):
    (SITE / "assets/icon.svg").write_text(icon(224), encoding="utf-8")
    with sync_playwright() as p:
        browser = launch_chromium(p)

        def shot(html, w, h, scale=1):
            page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=scale)
            page.set_content(html)
            page.evaluate("document.fonts.ready")
            png = page.screenshot(omit_background=True)
            page.close()
            return Image.open(io.BytesIO(png))

        draw = lambda svg, n: shot(f"<style>*{{margin:0}}svg{{display:block;width:{n}px;height:{n}px}}</style>{svg}", n, n)
        tile = lambda n, r: draw(icon(r), n)
        tile(192, 224).save(SITE / "assets/icon-192.png", optimize=True)
        tile(180, 0).convert("RGB").save(SITE / "assets/icon-180.png", optimize=True)      # iOS가 모서리를 깎는다
        sizes = [draw(small(16), 16), draw(small(32), 32), tile(48, 224)]
        sizes[-1].save(SITE / "favicon.ico", sizes=[(n, n) for n in (16, 32, 48)], append_images=sizes[:-1])
        for lang in SHARE if fonts else ():
            shot(share(lang, fonts), 1200, 630, 2).convert("RGB").save(SITE / f"assets/share-{lang}.png", optimize=True)
        browser.close()


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else None)
