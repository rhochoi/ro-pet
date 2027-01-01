#!/usr/bin/env python3
"""앱 아이콘을 만든다: assets/icon/ro.svg → ro-16.png … ro-1024.png, ro.icns (macOS에서만: sips, iconutil).

    python3 scripts/build-app-icon.py

qlmanage로 그리면 모서리가 하얗게 나와서(2027-01-01 확인) 브라우저로 투명하게 그린다. 줄이기는 sips로 한다. Pillow로 줄이면
16px 테두리가 두꺼워진다."""
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tests._pet_browser import launch_chromium  # noqa: E402

ICON = ROOT / "assets/icon"


def main():
    with sync_playwright() as p:
        browser = launch_chromium(p)
        page = browser.new_page(viewport={"width": 1024, "height": 1024})
        page.set_content("<style>*{margin:0}svg{display:block}</style>" + (ICON / "ro.svg").read_text(encoding="utf-8"))
        page.screenshot(path=ICON / "ro-1024.png", omit_background=True)
        browser.close()
    for n in (16, 32, 64, 128, 256, 512):
        subprocess.run(["sips", "-z", str(n), str(n), str(ICON / "ro-1024.png"), "--out", str(ICON / f"ro-{n}.png")], check=True, capture_output=True)
    with tempfile.TemporaryDirectory() as tmp:
        box = Path(tmp) / "ro.iconset"
        box.mkdir()
        for n in (16, 32, 128, 256, 512):
            for k, tail in ((1, ""), (2, "@2x")):
                (box / f"icon_{n}x{n}{tail}.png").write_bytes((ICON / f"ro-{n * k}.png").read_bytes())
        subprocess.run(["iconutil", "-c", "icns", str(box), "-o", str(ICON / "ro.icns")], check=True)


if __name__ == "__main__":
    main()
