"""코스튬 겨울 세트 결제($4.99, 1회): 키 검사·저장, 구매 대기 동안만 받아 오기, 펫 서버·옷장 창·호스트 연결.
발급기 쪽(웹훅·/costumes)은 tests/test_issuer.py가 node로 본다."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ro import _ed25519, config, license, licensenet, pet

ROOT = Path(__file__).resolve().parent.parent
UI = ROOT / "ro" / "pet_ui"
SEED = bytes(range(32))
PUB = _ed25519.public_key(SEED).hex()
NOW = 1_800_000_000
MAX_EXP = 253402300799


def costume_key(home, plan="costume-winter", with_mac=True, **over):
    payload = {"v": 1, "kid": "t1", "id": "ord_1", "plan": plan, "iat": NOW, "exp": MAX_EXP}
    if with_mac:
        payload["i"] = hashlib.sha256(license.make_token(home).encode()).hexdigest()
    payload.update(over)
    return license.encode(payload, SEED)


class CostumeKeyTest(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(license, "PUBLIC_KEYS", {"t1": PUB})
        p.start()
        self.addCleanup(p.stop)

    def test_a_costume_key_for_this_mac_is_saved_once_and_names_the_set(self):
        with tempfile.TemporaryDirectory() as d:
            k = costume_key(d)
            self.assertTrue(license.save_costume(k, d, NOW))
            self.assertFalse(license.save_costume(k, d, NOW))   # 같은 키는 한 번
            self.assertEqual(license.costume_sets(d, NOW), {"winter"})
            self.assertEqual(oct((Path(d) / "costume-keys").stat().st_mode & 0o777), "0o600")

    def test_old_pro_keys_are_not_costumes(self):
        with tempfile.TemporaryDirectory() as d:
            pro = license.encode({"v": 1, "kid": "t1", "id": "s", "plan": "pro", "iat": NOW, "exp": NOW + 86400,
                                  "i": hashlib.sha256(license.make_token(d).encode()).hexdigest()}, SEED)
            with self.assertRaises(license.LicenseError):
                license.save_costume(pro, d, NOW)

    def test_another_macs_key_or_a_key_without_a_mac_or_a_hand_edited_line_gives_nothing(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as other:
            for bad in (costume_key(other), costume_key(d, with_mac=False), costume_key(d, plan="costume-summer")):
                with self.assertRaises(license.LicenseError):
                    license.save_costume(bad, d, NOW)
            (Path(d) / "costume-keys").write_text(costume_key(other) + "\nRO1.garbage.x\n")
            self.assertEqual(license.costume_sets(d, NOW), set())


class CostumeNetTest(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(license, "PUBLIC_KEYS", {"t1": PUB})
        p.start()
        self.addCleanup(p.stop)

    def test_buy_url_carries_only_the_install_hash_and_starts_waiting(self):
        with tempfile.TemporaryDirectory() as d:
            url = licensenet.costume_buy_url("winter", d, now=NOW)
            self.assertEqual(url, f"https://license.getropet.com/buy?plan=winter&i={licensenet.install_hash(d)}")
            self.assertNotIn(licensenet.token(d), url)
            self.assertTrue(licensenet.costume_pending(d, NOW + 60))
            self.assertFalse(licensenet.costume_pending(d, NOW + licensenet.PENDING_SECONDS + 1))
            with self.assertRaises(ValueError):
                licensenet.costume_buy_url("summer", d)

    def test_it_only_calls_while_waiting(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(licensenet.costume_due(d, NOW))                 # 산 적 없으면 연락하지 않는다
            licensenet.costume_buy_url("winter", d, now=NOW)
            self.assertTrue(licensenet.costume_due(d, NOW + 1))
            licensenet.costume_sync(d, NOW + 1, fetch=lambda home: [])
            self.assertFalse(licensenet.costume_due(d, NOW + 5))             # 15초에 한 번
            self.assertTrue(licensenet.costume_due(d, NOW + 20))
            (Path(d) / "license-auto-off").write_text("off\n")               # 없앤 pro의 자동 받기 끄기가 남아 있어도 산 코스튬은 받는다
            self.assertTrue(licensenet.costume_due(d, NOW + 40))
            self.assertFalse(licensenet.costume_due(d, NOW + licensenet.PENDING_SECONDS + 1))

    def test_sync_saves_valid_keys_and_ends_waiting(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as other:
            licensenet.costume_buy_url("winter", d, now=NOW)
            self.assertFalse(licensenet.costume_sync(d, NOW + 1, fetch=lambda home: [costume_key(other), "junk"]))
            self.assertTrue(licensenet.costume_pending(d, NOW + 2))
            self.assertTrue(licensenet.costume_sync(d, NOW + 20, fetch=lambda home: [costume_key(d)]))
            self.assertFalse(licensenet.costume_pending(d, NOW + 21))
            self.assertEqual(license.costume_sets(d, NOW), {"winter"})

    def test_fetch_sends_only_the_install_token(self):
        with tempfile.TemporaryDirectory() as d:
            calls = []
            def post(url, body, timeout):
                calls.append((url, body))
                return 200, json.dumps({"keys": ["a", 5, "b"]}).encode()
            self.assertEqual(licensenet.fetch_costumes(d, post=post), ["a", "b"])
            self.assertEqual(calls, [("https://license.getropet.com/costumes", {"install": licensenet.token(d)})])
            self.assertEqual(licensenet.fetch_costumes(d, post=lambda *a: (404, b"")), [])


class CostumeShopTest(unittest.TestCase):
    def setUp(self):
        for p in (mock.patch.object(license, "PUBLIC_KEYS", {"t1": PUB}), mock.patch.object(pet, "COSTUME_PURCHASES_OPEN", True),
                  mock.patch.object(licensenet, "fetch_costumes", lambda home, *a, **k: [])):   # 시험은 밖으로 연락하지 않는다
            p.start()
            self.addCleanup(p.stop)

    def runtime(self, d):
        return pet.PetRuntime(home=d, log_dir=d, map_path=str(Path(d) / "map.json"))

    def test_price_is_four_ninety_nine_for_all_three(self):
        self.assertEqual(pet.COSTUME_PRICE, "$4.99")
        self.assertEqual(pet.COSTUME_SETS, {"winter": ("hat", "scarf", "rudolph")})
        with tempfile.TemporaryDirectory() as d:
            st = self.runtime(d).costumes_state()
            self.assertEqual((st["price"], st["pending"], st["owned"], st["open"]), ("$4.99", False, [], True))

    def test_buy_then_tick_makes_all_three_yours_and_keeps_free_period_ones(self):
        with tempfile.TemporaryDirectory() as d:
            config.update(d, costumes={"owned": ["scarf"]})
            rt = self.runtime(d)
            res = rt.costume_buy()
            self.assertTrue(res["ok"])
            self.assertTrue(res["url"].startswith("https://license.getropet.com/buy?plan=winter&i="))
            self.assertTrue(rt.costumes_state()["pending"])
            self.assertFalse(rt.costume_tick(fetch=lambda home: []))
            self.assertEqual(rt.owned_costumes(), ["scarf"])
            with mock.patch("time.time", return_value=__import__("time").time() + 20):
                self.assertTrue(rt.costume_tick(fetch=lambda home: [costume_key(d)]))
            self.assertEqual(rt.owned_costumes(), ["hat", "scarf", "rudolph"])
            self.assertTrue(rt.set_prefs({"costume": "rudolph"})["ok"])
            self.assertEqual(rt.costume_buy(), {"ok": True, "owned": True})   # 다 가졌으면 다시 결제로 보내지 않는다

    def test_a_past_payment_is_picked_up_before_sending_to_checkout_again(self):
        """결제했는데 대기 시간 안에 못 받았던 Mac이 다시 누르면, 결제창 대신 받아 온 키로 끝난다(두 번 결제 방지)."""
        with tempfile.TemporaryDirectory() as d:
            rt = self.runtime(d)
            license.make_token(d)                      # 예전에 이 Mac에서 결제를 시작했다
            self.assertEqual(rt.costume_buy(fetch=lambda home: [costume_key(d)]), {"ok": True, "owned": True})
            self.assertEqual(rt.owned_costumes(), ["hat", "scarf", "rudolph"])
        with tempfile.TemporaryDirectory() as d:
            calls = []
            rt = self.runtime(d)
            rt.costume_buy(fetch=lambda home: calls.append(1) or [])
            self.assertEqual(calls, [])                # 결제를 시작한 적 없는 Mac은 연락하지 않는다

    def test_buying_is_refused_while_payment_is_closed(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pet, "COSTUME_PURCHASES_OPEN", False):
            self.assertFalse(self.runtime(d).costume_buy()["ok"])
            self.assertFalse((Path(d) / "costume-pending").exists())

    def test_the_watcher_picks_up_the_purchase(self):
        src = (ROOT / "ro" / "pet.py").read_text(encoding="utf-8")
        self.assertIn("runtime.costume_tick()", src[src.index("def _costume_watch"):])


class CostumeShopWindowTest(unittest.TestCase):
    """결제는 상태창의 옷장 페이지에서 시작한다(2026-12-14 별도 창에서 합침)."""
    JS = (UI / "pet.js").read_text(encoding="utf-8")

    def test_price_lives_in_the_button_with_an_honest_line_and_no_pressure(self):
        src = self.JS[self.JS.index("function renderWardrobe()"):self.JS.index('paneWardrobe.querySelectorAll(".obj").forEach((b) => b.addEventListener')]
        self.assertIn("Get all 3 · ${W.price}", src)
        i18n = (UI / "i18n.js").read_text(encoding="utf-8")
        self.assertIn('[/^Get all 3 · (\\$\\d+(?:\\.\\d\\d)?)$/, "3개 모두 갖기 · $1"]', i18n)   # 한국어 창에서 영어로 남지 않는다
        self.assertIn("One-time. All three, on this Mac. No account.", src)
        self.assertIn("Finish in your browser. ro picks it up by itself.", src)
        for banned in ("Limited", "Only today", "left", "Hurry", "miss"):
            self.assertNotIn(banned, src)

    def test_page_opens_the_checkout_through_the_host_and_wears_what_was_tried_on(self):
        self.assertIn('notifyHost({ type: "costume", action: "open", url: r.url })', self.JS)
        self.assertIn('apiPost("/api/costume/state", {})', self.JS)
        self.assertIn("[W.worn, W.pendingWear].find((k) => k && W.owned.has(k))", self.JS)
        swift = (ROOT / "ro" / "pet_mac.swift").read_text(encoding="utf-8")
        self.assertIn('url.scheme == "https", url.path == "/buy"', swift)

    def test_page_gets_price_and_pending_from_the_server(self):
        with tempfile.TemporaryDirectory() as d:
            rt = pet.PetRuntime(home=d, log_dir=d, map_path=str(Path(d) / "map.json"))
            st = rt.costumes_state()
        self.assertEqual(st["price"], pet.COSTUME_PRICE)
        self.assertIn("pending", st)
        self.assertIn("W.price = typeof st.price === \"string\" ? st.price : \"\"; W.waiting = !!st.pending;", self.JS)


class ThanksPageTest(unittest.TestCase):
    """결제 뒤 돌아오는 사이트 감사 페이지(SUCCESS_URL)가 지금 파는 것과 앱이 실제로 하는 일을 말한다."""

    def test_thanks_page_matches_the_costume_flow_in_the_app(self):
        page = (ROOT / "site" / "thanks" / "index.html").read_text(encoding="utf-8")
        self.assertIn("Thank&nbsp;you.<br>ro&nbsp;is picking it&nbsp;up.", page)
        for gone in ("pro is turning on", "Get pro…", "Upgrade to Pro", 'href="../pro/"'):
            self.assertNotIn(gone, page)                      # pro는 없앴다
        self.assertIn("for two hours after you start checkout", page)
        self.assertEqual(licensenet.PENDING_SECONDS, 2 * 3600)
        self.assertIn("choose Wardrobe…", page)
        swift = (ROOT / "ro" / "pet_mac.swift").read_text(encoding="utf-8")
        self.assertIn('L("Wardrobe…")', swift)                # 페이지가 가리키는 메뉴가 앱에 있다
        self.assertIn("looks for your purchase before it opens checkout", page)
        src = (ROOT / "ro" / "pet.py").read_text(encoding="utf-8")
        buy = src[src.index("def costume_buy"):src.index("def costume_tick")]
        self.assertLess(buy.index("licensenet.costume_sync"), buy.index("licensenet.costume_buy_url"))   # 문구대로 먼저 찾아본다
        toml = (ROOT / "issuer" / "wrangler.toml").read_text(encoding="utf-8")
        self.assertIn('SUCCESS_URL = "https://getropet.com/thanks/', toml)


if __name__ == "__main__":
    unittest.main()
