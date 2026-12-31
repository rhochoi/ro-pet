# ro Release & Deployment Checklist

This checklist covers everything required to ship **ro** (free desktop pet with optional one-time costume sets) to users.

## 1. Local Code & Security Gate (Automated)

Run the preflight script:

```bash
./scripts/release-preflight.sh
```

Before going live, run in strict mode (every check must be `[PASS]`):

```bash
./scripts/release-preflight.sh --strict
```

## 2. Payment Provider & Costume Issuer Setup (External Accounts)

### 2.1 Polar (Merchant of Record)
1. Create a Polar organization and complete identity/payout verification.
2. Create the one-time costume product in Sandbox first, then Production:
   - **ro Winter Set**: `$4.99` one-time purchase
3. Create an organization access token (`checkouts:write`) and a Webhook endpoint pointing to:
   `https://<your-issuer-domain>/polar/webhook` (subscribe to `order.paid` and `order.refunded`).

### 2.2 Cloudflare Worker (`issuer/`)
1. Ensure your Ed25519 private seed matches `ro/license.py` `PUBLIC_KEYS["ro1"]` (never commit or log the private seed).
2. Create/verify the KV namespace (`LICENSES`) and D1 databases (`SURVEY`, `HUB_DB`).
3. Verify `issuer/wrangler.toml`:
   - `POLAR_API = "https://api.polar.sh"` (use `https://sandbox-api.polar.sh` while testing)
   - `POLAR_PRODUCT_COSTUME_WINTER`, `SUCCESS_URL`, `LICENSE_KID`
   - `[[kv_namespaces]]` and `[[d1_databases]]` bindings
4. Store secrets in Cloudflare (never in git):
   ```bash
   npx wrangler secret put POLAR_WEBHOOK_SECRET
   npx wrangler secret put POLAR_ACCESS_TOKEN
   npx wrangler secret put LICENSE_SEED_HEX
   npx wrangler secret put HUB_ADMIN_TOKEN
   ```
5. Deploy Worker and bind custom domain (`https://license.getropet.com`):
   ```bash
   npx wrangler deploy
   ```

## 3. Website & Legal Finalization (`site/`)

1. Verify `site/site-config.js`:
   - Checkout starts inside ro's Wardrobe so the purchase carries the per-Mac install ID; keep direct checkout links off the site.
   - `portal`: Polar customer portal URL (`https://...`)
   - `metricsEndpoint`: production issuer endpoint (`https://license.getropet.com`)
2. Confirm seller/entity details and refund terms in `site/terms/index.html`, `site/refund/index.html`, and `site/privacy/index.html`.
3. Deploy `site/` via GitHub Pages (`.github/workflows/pages.yml`).

## 4. App Wiring, Signing, Notarization & Sparkle Release

1. Wire the production issuer URL either in `ro/licensenet.py` (`ISSUER`) or via `RO_LICENSE_ISSUER` at DMG build time.
2. Confirm Apple Developer ID certificate and notarytool keychain profile exist on the build Mac:
   ```bash
   security find-identity -v -p codesigning
   xcrun notarytool store-credentials "ro-notary" --apple-id "<APPLE_ID>" --team-id "<TEAM_ID>" --password "<APP_SPECIFIC_PASSWORD>"
   ```
3. Build, sign, notarize, and staple the DMG:
   ```bash
   APP_VERSION=<version> \
     SIGN_IDENTITY="Developer ID Application: youngrok choi (RX7H5VV65U)" \
     NOTARY_PROFILE=ro-notary \
     RO_LICENSE_ISSUER="https://license.getropet.com" \
     ./scripts/build-dmg.sh
   ```
4. Generate the Sparkle `appcast.xml` (do not modify the DMG afterward):
   ```bash
   ./scripts/make-appcast.sh build/ro-pet-<version>.dmg
   ```
5. Verify Gatekeeper acceptance:
   ```bash
   spctl --assess --type open --context context:primary-signature -v build/ro-pet-<version>.dmg
   ```
6. Publish the GitHub Release. The versioned DMG has to stay public because Sparkle updates download it. Add the same file as `ro-pet.dmg` too: the home page's trial button downloads `releases/latest/download/ro-pet.dmg`, so leaving it out breaks the button:
   ```bash
   cp build/ro-pet-<version>.dmg build/ro-pet.dmg
   gh release create v<version> build/ro-pet-<version>.dmg build/ro-pet.dmg build/appcast.xml \
     --repo rhochoi/ro-pet --title "ro pet v<version>" \
     --notes "Apple Silicon (macOS 13+). Quiet desktop pet for macOS."
   ```

## 5. End-to-End Smoke Test Before Public Announcement

1. Download `ro-pet-<version>.dmg` on a clean Mac (or separate user account) and open without Gatekeeper errors.
2. Confirm the pet wanders smoothly, stops when you type, dances to music, and saves markdown notes locally.
3. Run a Polar sandbox costume purchase from Wardrobe → verify browser opens checkout → webhook issues `RO1.` costume key → ro unlocks the set automatically on that Mac.
