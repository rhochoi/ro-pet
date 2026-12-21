import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ro import _ed25519, harden, license

ROOT = Path(__file__).resolve().parent.parent
SEED = bytes(range(32))
OTHER = bytes(range(1, 33))
PUB = _ed25519.public_key(SEED).hex()
NOW = 1_800_000_000


def make(seed=SEED, **over):
    payload = {"v": 1, "kid": "t1", "id": "lic_1", "plan": "costume-winter", "iat": NOW, "exp": NOW + 86400}
    payload.update(over)
    return license.encode(payload, seed)


def mac_key(home, **over):
    """이 home(=Mac)에서 산 키."""
    from ro import licensenet
    licensenet.token(home)
    return make(i=license.this_mac(home), **over)


class Ed25519Test(unittest.TestCase):
    def test_rfc8032_vectors(self):
        # RFC 8032 7.1 TEST 1·2
        for seed, pub, msg, sig in [
            ("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60",
             "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a", "",
             "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"),
            ("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb",
             "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c", "72",
             "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00"),
        ]:
            s, m = bytes.fromhex(seed), bytes.fromhex(msg)
            self.assertEqual(_ed25519.public_key(s).hex(), pub)
            self.assertEqual(_ed25519.sign(s, m).hex(), sig)
            self.assertTrue(_ed25519.verify(bytes.fromhex(pub), m, bytes.fromhex(sig)))
            self.assertFalse(_ed25519.verify(bytes.fromhex(pub), m + b"x", bytes.fromhex(sig)))

    def test_malformed_inputs_are_false_not_errors(self):
        for pub, sig in [(b"", b""), (b"\x00" * 32, b"\x00" * 64), (b"\xff" * 32, b"\xff" * 64), ("x", b"")]:
            self.assertFalse(_ed25519.verify(pub, b"m", sig))


class LicenseParseTest(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(license, "PUBLIC_KEYS", {"t1": PUB})
        p.start()
        self.addCleanup(p.stop)

    def test_valid_key(self):
        self.assertEqual(license.parse(make(), now=NOW)["id"], "lic_1")
        self.assertEqual(license.parse("  " + make() + "\n", now=NOW)["plan"], "costume-winter")

    def test_rejections(self):
        good = make()
        head, body, sig = good.split(".")
        forged = license._b64e(b'{"v":1,"kid":"t1","plan":"pro","exp":9999999999}')
        cases = {
            "expired": (make(exp=NOW - 1), "기한"),
            "expires now": (make(exp=NOW), "기한"),
            "other signer": (make(seed=OTHER), "(서명)"),
            "unknown kid": (make(kid="zz"), "(서명 키)"),
            "tampered body": (f"{head}.{forged}.{sig}", "(서명)"),
            "wrong plan": (make(plan="team"), "(내용)"),
            "old pro key": (make(plan="pro"), "(내용)"),
            "bool exp": (make(exp=True), "(내용)"),
            "string exp": (make(exp="9999999999"), "(내용)"),
            "version": (make(v=2), "(버전)"),
            "prefix": ("RO2." + body + "." + sig, "(종류)"),
            "parts": ("RO1." + body, "(종류)"),
            "empty": ("", "비어"),
            "garbage b64": ("RO1.!!!.???", "(형식)"),
            "not json": (f"RO1.{license._b64e(b'nope')}.{sig}", "(형식)"),
            "too long": ("RO1." + "a" * 3000 + ".b", "(길이)"),
        }
        for name, (key, word) in cases.items():
            with self.subTest(name), self.assertRaises(license.LicenseError) as ctx:
                license.parse(key, now=NOW)
            self.assertIn(word, str(ctx.exception), name)

    def test_no_public_keys_means_nothing_validates(self):
        with self.assertRaises(license.LicenseError):
            license.parse(make(), now=NOW, keys={})


class LicenseStoreTest(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(license, "PUBLIC_KEYS", {"t1": PUB})
        p.start()
        self.addCleanup(p.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = tmp.name

    def test_save_is_private_and_invalid_keys_leave_the_old_one(self):
        self.assertEqual(license.costume_sets(self.home, NOW), set())
        license.save_costume(mac_key(self.home), self.home, now=NOW)
        path = Path(self.home) / "costume-keys"
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        with self.assertRaises(license.LicenseError):
            license.save_costume(mac_key(self.home, seed=OTHER), self.home, now=NOW)
        self.assertEqual(license.costume_sets(self.home, NOW), {"winter"})

    def test_corrupt_file_gives_nothing(self):
        (Path(self.home) / "costume-keys").write_bytes(b"\xff\xfe garbage")
        self.assertEqual(license.costume_sets(self.home, NOW), set())


class NoProTest(unittest.TestCase):
    """pro 구독은 없앴다(사용자 결정 2026-12-16). 예전 키나 환경 변수가 남아 있어도 달라지는 것이 없다."""

    def test_nothing_can_be_bought_or_turned_on(self):
        from ro import licensenet, pet
        for gone in ("PLANS", "buy_url", "fetch", "sync", "auto"):
            self.assertFalse(hasattr(licensenet, gone), gone)
        for gone in ("edition", "status", "save", "apply_edition_from_license"):
            self.assertFalse(hasattr(license, gone), gone)
        for gone in ("EDITIONS", "MINI_API", "PURCHASES_OPEN"):
            self.assertFalse(hasattr(pet, gone), gone)
        swift = (ROOT / "ro/pet_mac.swift").read_text(encoding="utf-8")
        for gone in ("Get ro pro", "miniEdition", "openCheckout", "restartLicense", "/api/license"):
            self.assertNotIn(gone, swift)
        self.assertNotIn("RO_EDITION", (ROOT / "scripts/build-app.sh").read_text())

    def test_a_home_with_an_old_pro_key_opens_like_any_other(self):
        from ro import pet
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"RO_EDITION": "pro"}):
            for name, text in (("license", make(plan="pro") + "\n"), ("license-pending", f"{NOW}\n"), ("license-auto-off", "off\n")):
                (Path(home) / name).write_text(text)
            rt = pet.PetRuntime(home=home, log_dir=home, map_path=str(Path(home) / "map.json"))
            self.assertNotIn("pro", rt.snapshot())
            self.assertEqual(license.costume_sets(home), set())
            self.assertEqual((Path(home) / "license-pending").read_text(), f"{NOW}\n")

    def test_app_process_stays_ro_app_not_python(self):
        # 실행 파일은 C 실행기다. 스크립트가 exec로 Python이 되면 macOS 권한이 python3 쪽에 붙을 수 있었다(2026-12-12)
        text = (ROOT / "scripts/build-app.sh").read_text()
        self.assertIn('"$ROOT/ro/launcher_mac.c" -o "$APP/Contents/MacOS/ro"', text)
        self.assertIn("cat > \"$APP/Contents/Resources/ro-launch.sh\" <<'LAUNCH'", text)
        self.assertNotIn("cat > \"$APP/Contents/MacOS/ro\"", text)
        src = (ROOT / "ro/launcher_mac.c").read_text()
        self.assertIn("../Resources/ro-launch.sh", src)
        self.assertIn("posix_spawn(", src)                  # 자식으로 띄우고 기다린다(exec로 바뀌지 않는다)
        self.assertNotIn("execv", src)
        if shutil.which("clang") and sys.platform == "darwin":
            with tempfile.TemporaryDirectory() as d:
                app = Path(d) / "ro.app/Contents"
                (app / "MacOS").mkdir(parents=True); (app / "Resources").mkdir()
                r = subprocess.run(["clang", "-O2", "-Wall", "-Werror", str(ROOT / "ro/launcher_mac.c"), "-o", str(app / "MacOS/ro")],
                                   capture_output=True, text=True, timeout=60)
                self.assertEqual(r.returncode, 0, r.stderr)
                (app / "Resources/ro-launch.sh").write_text('#!/bin/bash\necho "$(cd "$(dirname "$0")/.." && pwd)"\nexit 3\n')
                out = subprocess.run([str(app / "MacOS/ro")], capture_output=True, text=True, timeout=10)
                self.assertEqual(out.returncode, 3)              # 스크립트의 종료 코드를 그대로 돌려준다
                self.assertEqual(Path(out.stdout.strip()).resolve(), app.resolve())

    def test_license_module_has_no_network(self):
        self.assertFalse([o for o in harden.network_offenders() if "license" in o or "_ed25519" in o])


class OneMacTest(unittest.TestCase):
    """코스튬은 산 Mac에서만: 파일을 통째로 복사해도 다른 Mac에서는 켜지지 않는다."""

    def setUp(self):
        from ro import licensenet
        self.net = licensenet
        self.home = tempfile.mkdtemp()
        p = mock.patch.object(license, "PUBLIC_KEYS", {"t1": PUB})
        p.start()
        self.addCleanup(p.stop)

    def other_mac(self):
        return mock.patch.object(license, "_host", lambda: b"another-mac-hardware")

    def test_copied_home_does_not_turn_on_and_original_still_works(self):
        license.save_costume(mac_key(self.home), self.home, now=NOW)
        self.assertEqual(license.costume_sets(self.home, NOW), {"winter"})
        before = {f: (Path(self.home) / f).read_bytes() for f in ("costume-keys", "install-token")}
        with self.other_mac():
            self.assertEqual(license.costume_sets(self.home, NOW), set())
            self.assertIsNone(license.this_mac(self.home))
            self.assertFalse(self.net.costume_due(self.home, NOW))    # 산 Mac의 설치 ID로 연락하지도 않는다
        self.assertEqual(before, {f: (Path(self.home) / f).read_bytes() for f in before})   # 보는 것만으로 바꾸지 않는다
        self.assertEqual(license.costume_sets(self.home, NOW), {"winter"})

    def test_other_macs_key_is_not_saved(self):
        with tempfile.TemporaryDirectory() as other:
            self.net.token(self.home)
            key = mac_key(other)
            with self.assertRaisesRegex(license.LicenseError, "다른 Mac"):
                license.save_costume(key, self.home, now=NOW)
            self.assertFalse(self.net.costume_sync(self.home, NOW, fetch=lambda h: [key]))
            self.assertFalse((Path(self.home) / "costume-keys").exists())

    def test_buying_again_on_the_other_mac_gets_a_new_token(self):
        t = self.net.token(self.home)
        self.assertEqual(self.net.token(self.home), t)
        with self.other_mac():
            self.assertNotEqual(self.net.token(self.home), t)

    def test_hardware_id_is_neither_stored_nor_sent(self):
        with mock.patch.object(license, "_host", lambda: b"HWSECRETHWSECRET"):
            url, sent = self.net.costume_buy_url("winter", self.home), []
            self.net.fetch_costumes(self.home, post=lambda u, b, t: sent.append((u, b)) or (404, b""))
            blob = url + repr(sent) + "".join(p.read_text() for p in Path(self.home).iterdir())
        self.assertNotIn("HWSECRET", blob)
        self.assertNotIn(b"HWSECRET".hex(), blob)
        self.assertNotIn(license._mac_tag(self.net.token(self.home)), url + repr(sent))   # 확인용 꼬리표도 보내지 않는다

    def test_tokens_from_before_are_bound_to_this_mac(self):
        old = "A" * 43
        (Path(self.home) / "install-token").write_text(old + "\n")   # 꼬리표 없는 예전 설치 토큰
        self.assertEqual(self.net.token(self.home), old)                # 같은 토큰을 이 Mac에 묶는다
        with self.other_mac():
            self.assertIsNone(license.install_token(self.home))

    def test_damaged_token_is_not_trusted(self):
        for bad in ("", "short", "A" * 43 + "\nforged\n"):
            (Path(self.home) / "install-token").write_text(bad)
            self.assertIsNone(license.this_mac(self.home), bad)


class NoUserKeyUiTest(unittest.TestCase):
    def test_no_user_facing_key_commands(self):
        self.assertFalse(hasattr(license, "main"))
        r = subprocess.run([sys.executable, "-m", "ro", "license", "set", "x"], capture_output=True, text=True, cwd=ROOT)
        self.assertNotEqual(r.returncode, 0)
        swift = (ROOT / "ro/pet_mac.swift").read_text(encoding="utf-8")
        for gone in ("openLicense", "showLicenseDialog", "Save key", "Paste the key", "RO1.…"):
            self.assertNotIn(gone, swift)


class PetScreensTest(unittest.TestCase):
    def test_screens_never_mention_a_license_key(self):
        """2026-11-25 사용자 결정: 라이선스 키는 사용자 눈앞에 없다."""
        html, js, i18n = ((ROOT / "ro/pet_ui" / f).read_text(encoding="utf-8") for f in ("pet.html", "pet.js", "i18n.js"))
        for text in (html, js, i18n):
            self.assertNotRegex(text, r"[Ll]icense key|Paste (the |a )?key|Save key|Remove key|>License<|Manage license|my key|All your personal Macs|Upgrade to Pro")
        swift = (ROOT / "ro/pet_mac.swift").read_text(encoding="utf-8")
        panel = swift.split("final class FloatingPetPanel", 1)[1].split("\n}", 1)[0]
        self.assertIn('"v": "paste:"', panel)   # 편집 메뉴가 없어 이 이음이 없으면 모든 입력칸에서 ⌘V가 안 된다
        self.assertIn("super.performKeyEquivalent(with: event) { return true }", panel)


class ProductionKeyTest(unittest.TestCase):
    def test_production_keys_are_valid_points_and_match_the_issuer(self):
        import re
        self.assertTrue(license.PUBLIC_KEYS)  # 비면 아무 키도 통과하지 못한다
        for kid, pub in license.PUBLIC_KEYS.items():
            raw = bytes.fromhex(pub)
            self.assertEqual(len(raw), 32, kid)
            self.assertIsNotNone(_ed25519._decompress(raw), kid)  # 곡선 위의 점(오타가 아님)
        kid = re.search(r'^LICENSE_KID = "([^"]*)"', (ROOT / "issuer/wrangler.toml").read_text(), re.M).group(1)
        self.assertIn(kid, license.PUBLIC_KEYS)  # 발급기가 서명하는 kid를 앱이 안다

    def test_unknown_signer_is_still_rejected(self):
        with self.assertRaises(license.LicenseError):
            license.parse(make(kid="ro1"), now=NOW)  # 시험 시드로 서명한 ro1 키는 운영 공개 키와 맞지 않는다


class LicenseNetTest(unittest.TestCase):
    """발급기 연락(ro/licensenet.py). 구매 대기·받기·저장은 test_costume_purchase가 본다."""

    def setUp(self):
        from ro import licensenet
        self.net = licensenet
        for p in (mock.patch.object(license, "PUBLIC_KEYS", {"t1": PUB}),
                  mock.patch.dict(os.environ, {"RO_LICENSE_ISSUER": "https://issuer.test/"})):
            p.start()
            self.addCleanup(p.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = tmp.name

    def test_shipped_issuer_is_set(self):
        # 발급기 주소가 비면 옷장이 결제창을 못 연다(0.5.2 사고). 소스에는 운영 주소가 들어 있어야 한다.
        self.assertRegex(self.net.ISSUER, r"^https://[^\s\"']+$")

    def test_token_is_private_and_stays_the_same(self):
        t = self.net.token(self.home)
        self.assertEqual((len(t), self.net.token(self.home)), (43, t))   # 한 번 만들면 그대로
        self.assertEqual(stat.S_IMODE((Path(self.home) / "install-token").stat().st_mode), 0o600)

    def test_network_check_allows_only_the_scoped_license_file(self):
        self.assertEqual(harden.network_offenders(), [])
        self.assertEqual(harden.license_net_scoped(), [])
        with tempfile.TemporaryDirectory() as d:
            bad = Path(d) / "licensenet.py"
            bad.write_text("import socket\nimport urllib.request\nA = 'https://a.example'\nB = 'https://b.example'\n"
                           "def send(t, e):\n    return urllib.request.urlopen('x', data={'install': t, 'email': e})\n")
            reasons = " ".join(harden.license_net_scoped(bad))
            for word in ("원격 주소 2개", "import socket", "다른 값", "_post"):
                self.assertIn(word, reasons)
            sub = Path(d) / "sub"
            sub.mkdir()
            (sub / "licensenet.py").write_text("import socket\n")   # 허용은 ro 바로 아래 그 파일 하나뿐
            self.assertTrue(harden.network_offenders(d))


if __name__ == "__main__":
    unittest.main()
