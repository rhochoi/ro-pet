# App icon

- `ro.svg`: the source (1024 canvas, macOS grid). The white face of ro (a pill head and two eyes) on an ink ground. The proportions match the pet itself.
- `ro.icns`: built from `ro.svg`. `scripts/build-app.sh` copies it to `Contents/Resources/ro.icns`.

After editing the SVG, rebuild the PNGs and the icns, then the site icons:

```bash
python3 scripts/build-app-icon.py
python3 scripts/build-site-share.py
```
