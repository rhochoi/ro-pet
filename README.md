# ro

A quiet, local-first desktop pet for macOS made of three layers and two eyes.

- **Desktop pet**: **Clay** and **Glass** materials (native macOS refraction), 4 body colors, 3 sizes, 6 expressions, 14 motions, screen-bottom wandering, typing/caret awareness, music dance, and menu bar mode.
- **Markdown notes & clipboard**: Quick local scratchpad right inside ro's popover and opt-in clipboard history — stored only on your Mac (`~/.ro`).
- **Wardrobe**: Santa hat, scarf, and Rudolph, all included.

ro is $9.99, paid once, at [getropet.com](https://getropet.com). If you downloaded ro while it was free, you don't need to buy it: it updates itself, and every costume opens.

## Privacy & Network Scope

All notes, clipboard items, preferences, and logs stay strictly on your Mac (`~/.ro`).

- **App updates**: The packaged macOS app checks GitHub Releases once a day via Sparkle (`appcast.xml`). Nothing about you is sent.
- **Costume pickup & opt-in survey (`ro/licensenet.py`)**: The **only** file in `ro/` allowed to make outbound requests (verified automatically by `ro/harden.py`).
  - In versions up to 0.11.2, which sold costumes in Wardrobe, buying the set sends **only** a random per-Mac install ID to receive the offline-signed costume key for that Mac — never files, paths, names, or email.
  - Bubble survey answers are sent only when you explicitly click send on an individual answer, using a strict whitelist with no install ID or personal data.

## Install (macOS App — Recommended)

1. Buy ro at [getropet.com](https://getropet.com). The download is on the page after checkout. Open the file.
2. Drag **ro** onto **Applications**, then open it from Applications. It runs in the menu bar (no Dock icon).

Apple Silicon (M1 or later) and macOS 13+ required. The packaged app bundles a standalone Python runtime, the precompiled Swift pet host, and Sparkle auto-updates — no Python or Xcode needed.

## Run from Source

Requires Python 3.11+ (macOS needs Xcode Command Line Tools for `swiftc` when running from source):

```bash
python3 -m ro             # Desktop pet + menu bar overlay (macOS)
python3 -m ro --browser   # Browser mode (any OS)
python3 -m ro_pet         # Compatibility alias
```

## Build & Release (macOS, Apple Silicon)

Needs `swiftc`, `clang`, and [`uv`](https://astral.sh/uv).

```bash
# 1. Run preflight checks (tests, network guard, release config)
./scripts/release-preflight.sh

# 2. Local verification DMG (ad-hoc signed, this Mac only)
./scripts/build-dmg.sh

# 3. Signed & notarized DMG + Sparkle appcast
APP_VERSION=0.11.0 \
  SIGN_IDENTITY="Developer ID Application: Name (TEAMID)" \
  NOTARY_PROFILE=ro-notary \
  RO_LICENSE_ISSUER="https://license.getropet.com" \
  ./scripts/build-dmg.sh
./scripts/make-appcast.sh build/ro-pet-0.11.0.dmg
```

See [docs/RELEASE-CHECKLIST.md](docs/RELEASE-CHECKLIST.md) for the end-to-end release checklist (Polar costume checkout, Cloudflare Worker issuer, Apple notarization, Sparkle updates, and GitHub Pages).

## Test

```bash
pytest -q
```

## Layout

| Path | What |
|---|---|
| `ro/` | Desktop pet runtime (`pet.py`, `pet_mac.swift`, `pet_ui/`, `launcher_mac.c`), markdown notes (`notes.py`), clipboard (`clipboard.py`), companion & bubble questions (`companion.py`, `bubbleq.py`, `qcatalog.py`), tact & consent (`tact.py`, `moment.py`, `activity.py`), offline Ed25519 costume verification (`license.py`, `_ed25519.py`), scoped network client (`licensenet.py`), security guards (`harden.py`) |
| `ro_pet/` | Thin compatibility entry point (`python3 -m ro_pet`) forwarding to `ro.__main__` |
| `site/` | Zero-tracker static website (`/`, `/ko/`, `/docs/`, `/ko/docs/`, `/thanks/`, `/privacy/`, `/terms/`, `/refund/`) |
| `issuer/` | Cloudflare Worker costume issuer, anonymous survey/metrics intake, and hub dashboard |
| `scripts/` | `build-app.sh`, `build-dmg.sh`, `make-appcast.sh`, `release-preflight.sh`, `test-fast.py`, `git-tidy.sh` |
| `identity/` | Core local-first principles |
| `tests/` | Unit, security, site, issuer, costume, and UI test suite |
