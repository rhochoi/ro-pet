"""코스튬: 결제가 닫힌 동안은 전부 가진 것, 열린 뒤에는 가진 것만 저장·표시. 옷장은 상태창의 두 번째 페이지(2026-12-14 별도 창에서 합침)."""
import json
import re
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from ro import config, pet

UI = Path(pet.__file__).parent / "pet_ui"
SWIFT = (Path(pet.__file__).parent / "pet_mac.swift").read_text(encoding="utf-8")


class CostumeRuntimeTest(unittest.TestCase):
    def runtime(self, d):
        return pet.PetRuntime(home=d, log_dir=d, map_path=str(Path(d) / "map.json"))

    def test_sales_are_open(self):
        self.assertTrue(pet.COSTUME_PURCHASES_OPEN)

    def test_everything_is_owned_while_payment_is_closed(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pet, "COSTUME_PURCHASES_OPEN", False):
            rt = self.runtime(d)
            self.assertEqual(rt.costumes_state(), {"owned": ["hat", "scarf", "rudolph"], "worn": "none", "open": False,
                                                   "price": "$4.99", "pending": False})
            for cid in ("hat", "scarf", "rudolph"):
                self.assertTrue(rt.set_prefs({"costume": cid})["ok"])
                self.assertEqual(rt.prefs()["costume"], cid)

    def test_once_payment_opens_only_kept_costumes_are_owned(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pet, "COSTUME_PURCHASES_OPEN", True):
            rt = self.runtime(d)
            self.assertEqual(rt.costumes_state(), {"owned": [], "worn": "none", "open": True, "price": "$4.99", "pending": False})
            res = rt.set_prefs({"costume": "hat"})
            self.assertFalse(res["ok"])
            self.assertIn("not yours yet", res["error"])
            self.assertEqual(rt.prefs().get("costume"), None)

    def test_a_costume_worn_while_payment_is_closed_stays_owned_after_it_opens(self):
        """무료 기간에 입던 코스튬을 결제를 열면서 빼앗지 않는다(원칙 4, 사용자 승인 2026-12-11)."""
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pet, "COSTUME_PURCHASES_OPEN", False):
            config.update(d, costumes={"owned": ["bogus"], "note": "keep me"})
            rt = self.runtime(d)
            self.assertTrue(rt.set_prefs({"costume": "hat"})["ok"])
            self.assertTrue(rt.set_prefs({"costume": "none"})["ok"])
            self.assertTrue(rt.set_prefs({"costume": "hat"})["ok"])
            saved = config.load(d)["costumes"]
            self.assertEqual(saved["owned"], ["hat"])          # 한 번만, 모르는 id는 걸러진다
            self.assertEqual(saved["note"], "keep me")          # 같은 항목의 다른 값은 그대로
            with mock.patch.object(pet, "COSTUME_PURCHASES_OPEN", True):
                self.assertEqual(rt.owned_costumes(), ["hat"])
                self.assertEqual(rt.prefs()["costume"], "hat")  # 입던 그대로 입고 있다
                self.assertFalse(rt.set_prefs({"costume": "scarf"})["ok"])

    def test_only_saving_records_ownership_not_trying_on_or_taking_off(self):
        with tempfile.TemporaryDirectory() as d:
            rt = self.runtime(d)
            rt.set_prefs({"costume": "none"})
            rt.set_prefs({"color": "dark"})
            self.assertNotIn("costumes", config.load(d))
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pet, "COSTUME_PURCHASES_OPEN", True):
            config.update(d, costumes={"owned": ["scarf"]})
            rt = self.runtime(d)
            rt.set_prefs({"costume": "scarf"})
            self.assertEqual(config.load(d)["costumes"], {"owned": ["scarf"]})   # 결제가 열린 뒤에는 서버가 더하지 않는다

    def test_none_can_always_be_saved(self):
        with tempfile.TemporaryDirectory() as d:
            rt = self.runtime(d)
            self.assertTrue(rt.set_prefs({"costume": "none"})["ok"])
            self.assertEqual(rt.prefs()["costume"], "none")

    def test_owned_costume_is_saved_and_shown(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pet, "COSTUME_PURCHASES_OPEN", True):
            config.update(d, costumes={"owned": ["rudolph", "bogus"]})
            rt = self.runtime(d)
            self.assertEqual(rt.owned_costumes(), ["rudolph"])
            self.assertTrue(rt.set_prefs({"costume": "rudolph"})["ok"])
            self.assertEqual(rt.costumes_state()["worn"], "rudolph")
            html = pet.render_html("t", rt.prefs())
            self.assertIn('"costume": "rudolph"', html)

    def test_a_saved_costume_that_is_not_owned_is_not_worn(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pet, "COSTUME_PURCHASES_OPEN", True):
            config.update(d, pet={"costume": "hat"})   # 손으로 고쳤거나 예전 값
            rt = self.runtime(d)
            self.assertNotIn("costume", rt.prefs())
            self.assertEqual(rt.costumes_state()["worn"], "none")

    def test_only_fixed_choices_reach_the_page(self):
        html = pet.render_html("t", {"costume": "</script>"})
        self.assertNotIn("costume", re.search(r"const INITIAL_PREFS = (.*);", html)[1])

    def test_keeping_needs_nothing_while_payment_is_closed_and_is_refused_after(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pet, "COSTUME_PURCHASES_OPEN", False):
            rt = self.runtime(d)
            self.assertEqual(rt.costume_keep("hat"), {"ok": True, "owned": True})
            self.assertFalse(rt.costume_keep("nope")["ok"])
            with mock.patch.object(pet, "COSTUME_PURCHASES_OPEN", True):
                res = rt.costume_keep("hat")
                self.assertFalse(res["ok"])
                config.update(d, costumes={"owned": ["hat"]})
                self.assertEqual(rt.costume_keep("hat"), {"ok": True, "owned": True})

HTML = (UI / "pet.html").read_text(encoding="utf-8")
JS = (UI / "pet.js").read_text(encoding="utf-8")
CSS = (UI / "pet.css").read_text(encoding="utf-8")
WARD = HTML[HTML.index('<section id="paneWardrobe"'):HTML.index("</section>", HTML.index('<section id="paneWardrobe"'))]
WARD_CSS = CSS[CSS.index("/* ===== 상태창 두 페이지"):]


class WardrobePageTest(unittest.TestCase):
    """옷장은 상태창 안의 두 번째 페이지다. 같은 창이 넘어가고, 바로 아래 ro가 거울이다."""

    def test_the_separate_window_is_gone(self):
        self.assertFalse((UI / "costume.html").exists())
        self.assertFalse(hasattr(pet, "render_costume_html"))
        self.assertNotIn("CostumePanel", SWIFT)
        self.assertNotIn('relativeTo: base)?.absoluteURL {\n            costumeWeb', SWIFT)

    def test_both_pages_share_one_cell_so_the_window_keeps_its_height(self):
        pages = HTML[HTML.index('<div class="pages">'):]
        self.assertLess(pages.index('id="paneNotes"'), pages.index('id="paneSettings"'))   # 메모가 첫 페이지(2026-12-15)
        self.assertLess(pages.index('id="paneSettings"'), pages.index('id="paneWardrobe"'))
        self.assertIn(".bubble .pages { display: grid; }", WARD_CSS)
        self.assertIn("grid-area: 1 / 1;", WARD_CSS)
        self.assertIn("pane.inert = name !== page;", JS)      # 보이지 않는 페이지에는 키보드가 들어가지 않는다

    def test_one_click_puts_on_and_takes_off_and_only_kept_costumes_are_saved(self):
        self.assertIn('wardWear(k === "none" || W.worn === k ? null : k);', JS)
        self.assertIn('window.setCostume(id || "none", !id || W.owned.has(id));', JS)

    def test_leaving_the_wardrobe_any_way_puts_a_try_on_back(self):
        leave = JS[JS.index("function leaveWardrobe()"):JS.index("async function openWardrobe()")]
        self.assertIn("window.costumePreviewEnd()", leave)
        self.assertIn('if (bubble.dataset.page !== "notes") setPage("notes");', JS)   # 상태창이 닫혀도(×·Esc·바깥 클릭)
        self.assertIn('if (page !== "wardrobe" && bubble.dataset.page === "wardrobe") leaveWardrobe();', JS)
        self.assertIn('setPage("notes");', JS[JS.index('getElementById("pageBack")'):][:300])

    def test_a_purchase_finished_in_the_browser_puts_the_costume_on(self):
        reload = JS[JS.index("async function reloadOwned()"):JS.index("function renderWardrobe()")]
        self.assertIn("[W.worn, W.pendingWear].find((k) => k && W.owned.has(k))", reload)
        self.assertIn("window.setCostume(want, true)", reload)
        self.assertIn('notifyHost({ type: "costume", action: "open", url: r.url })', JS)

    def test_the_shelf_lets_the_object_lead(self):
        self.assertEqual(WARD.count('class="obj"'), 4)
        self.assertNotIn('.obj[aria-pressed="true"] { background', WARD_CSS)   # 칸 전체 반전 없음
        self.assertIn('.wardrobe .obj[aria-pressed="true"]::after', WARD_CSS)
        self.assertIn(".wardrobe .art { height: 80px;", WARD_CSS)
        self.assertIn("mine = k !== \"none\" && W.open && W.owned.has(k)", JS)   # 전부 무료인 동안 모든 칸에 체크가 붙지 않는다
        self.assertIn('", yours"', JS)

    def test_shelf_hat_stays_inside_its_box(self):
        # 감사(2026-12-14): 방울(cx 142, r 10, 선 3)이 viewBox 오른쪽 끝(150)을 넘어 잘렸다
        hat = WARD[WARD.index('data-k="hat"'):]
        x, _, w, _ = map(float, re.search(r'viewBox="([-\d.]+) ([-\d.]+) ([-\d.]+) ([-\d.]+)"', hat).groups())
        self.assertIn('<circle cx="142" cy="6" r="10" class="w-st w-bg"/>', hat[:900])
        self.assertGreaterEqual(x + w, 142 + 10 + 1.5)

    def test_the_wardrobe_says_what_closing_does_and_never_pushes(self):
        for line in ("Pick something to try on.", "Trying it on. Closing puts it back.", "ro is wearing it."):
            self.assertIn(line, WARD)
        self.assertIn("One-time. All three, on this Mac. No account.", JS)
        for banned in ("Unlock", "Locked", "Limited", "Only today", "🔒", "[price]"):
            self.assertNotIn(banned, WARD + JS)
        self.assertNotIn("FF4B1F", WARD_CSS.upper())
        i18n = (UI / "i18n.js").read_text(encoding="utf-8")
        for line in ("Trying it on. Closing puts it back.", "ro is wearing it.", "One-time. All three, on this Mac. No account.", "Back to look"):
            self.assertIn(f'"{line}":', i18n)

    def test_wardrobe_uses_only_the_design_system_sizes_and_radii(self):
        block = WARD_CSS[WARD_CSS.index("/* 옷장: 물건이 주인공"):WARD_CSS.index("@media (prefers-reduced-motion")]
        self.assertLessEqual(set(re.findall(r"font(?:-size)?:\s*(?:600 )?(\d+)px", block)), {"12", "13"})
        self.assertLessEqual(set(re.findall(r"border-radius:\s*([\w%]+)", block)), {"12px", "999px", "50%"})

    def test_page_motion_is_off_for_reduced_motion(self):
        tail = WARD_CSS[WARD_CSS.index("@media (prefers-reduced-motion: reduce)"):]
        self.assertIn(".bubble .pages > .tab-pane, .ward-sub span, .wardrobe .obj { transition: none; }", tail)


class CostumeOnThePetTest(unittest.TestCase):
    def test_layers_live_inside_the_pills_and_let_clicks_through(self):
        html = (UI / "pet.html").read_text(encoding="utf-8")
        head = html[html.index('id="layerHead"'):html.index('id="layerBody"')]
        body = html[html.index('id="layerBody"'):html.index('id="layerBase"')]
        self.assertIn("cos-hat", head)
        self.assertIn("cos-rudolph", head)
        self.assertIn("cos-scarf", body)
        css = (UI / "pet.css").read_text(encoding="utf-8")
        self.assertRegex(css, r"\.cos \{[^}]*pointer-events: none")
        self.assertIn('.pet-wrap[data-costume="hat"] .cos-hat', css)

    def test_costume_motion_is_off_for_reduced_motion(self):
        css = (UI / "pet.css").read_text(encoding="utf-8")
        i = css.index("@keyframes cosIn")
        self.assertIn("prefers-reduced-motion: reduce", css[i:i + 300])

    def test_costume_outline_follows_the_body_so_nothing_floats_on_a_matching_background(self):
        css = (UI / "pet.css").read_text(encoding="utf-8")
        self.assertIn("--cos-out: var(--bot-fill)", css)
        self.assertIn(".wardrobe .w-st { stroke: var(--panel-fg);", css)   # 선반 그림 윤곽은 창 글자색을 따른다

    def test_costume_colors_do_not_leak_into_the_tokens(self):
        css = (UI / "pet.css").read_text(encoding="utf-8")
        root = css[css.index(":root {"):css.index("}", css.index(":root {"))]
        self.assertNotIn("C8372D", root)

    def test_pet_page_exposes_the_host_hooks(self):
        js = (UI / "pet.js").read_text(encoding="utf-8")
        self.assertIn("window.setCostume = function(id, persist)", js)
        self.assertIn("window.costumePreviewEnd", js)
        self.assertIn('const COSTUME_CHOICES = ["none", "hat", "scarf", "rudolph"];', js)


class CostumeMotionTest(unittest.TestCase):
    """모션 랩에서 옮긴 코스튬 동작: 숨쉬기 + 가끔 나오는 행동 2개씩. 쉬는 중일 때만, 동작 줄이기면 끈다."""

    PARTS = {"hat": ["hatall", "pom"], "scarf": ["band", "tail", "knot"],
             "rudolph": ["antl", "antr", "holly", "berry", "halo"]}

    def test_every_animated_part_exists_in_the_markup(self):
        html = (UI / "pet.html").read_text(encoding="utf-8")
        for parts in self.PARTS.values():
            for part in parts:
                self.assertIn(f"cp-{part}", html)
        self.assertIn("cp-nose", html)
        self.assertNotIn("cp-core", html)

    def test_each_costume_has_breathing_and_one_quiet_beat(self):
        """눈을 끄는 행동(모자 끄덕임·목도리 풀림·루돌프 번쩍)은 뺐다. 코스튬마다 짧은 행동 하나만 남는다."""
        css = (UI / "pet.css").read_text(encoding="utf-8")
        kept = {"hat": "a", "scarf": "b", "rudolph": "a"}
        for costume, beat in kept.items():
            self.assertIn(f'.pet-wrap[data-costume="{costume}"][data-cos-beat="{beat}"]', css)
            other = "b" if beat == "a" else "a"
            self.assertNotIn(f'.pet-wrap[data-costume="{costume}"][data-cos-beat="{other}"]', css)
        for name in ("cosHatBreath", "cosPomDroop", "cosTailGust", "cosCoreWarm"):
            self.assertIn(f"@keyframes {name}", css)
        for name in ("cosHatNod", "cosTailUnravel", "cosKnotUnravel", "cosCoreFlash", "cosHaloFlash", "cosBerryWobble"):
            self.assertNotIn(name, css)
        js = (UI / "pet.js").read_text(encoding="utf-8")
        self.assertIn('const COS_BEATS = { hat: ["a", 2600], scarf: ["b", 1400], rudolph: ["a", 4000] };', js)

    def test_quiet_beats_stay_small(self):
        """가끔 행동의 진폭: 방울 6° 이하, 목도리 꼬리 8° 이하. 루돌프는 코 안에서만 바뀐다(링 없음)."""
        css = (UI / "pet.css").read_text(encoding="utf-8")
        def degs(name):
            block = css[css.index(f"@keyframes {name} {{"):]
            block = block[:block.index("\n  }\n")]
            return [abs(float(x)) for x in re.findall(r"rotate\((-?[\d.]+)deg\)", block)]
        self.assertLessEqual(max(degs("cosPomDroop")), 6)
        self.assertLessEqual(max(degs("cosTailGust")), 8)
        self.assertLessEqual(max(degs("cosPomPoke")), 14)
        warm = css[css.index('[data-cos-beat="a"] .cp-nose'):]
        self.assertTrue(warm.startswith('[data-cos-beat="a"] .cp-nose { animation: cosCoreWarm 4s both; }'))

    def test_beats_ride_on_top_of_breathing_instead_of_snapping_it(self):
        css = (UI / "pet.css").read_text(encoding="utf-8")
        self.assertIn("animation-composition: replace, add", css)

    def test_all_costume_motion_is_off_for_reduced_motion(self):
        css = (UI / "pet.css").read_text(encoding="utf-8")
        self.assertIn("@media (prefers-reduced-motion: reduce) { .cp { animation: none !important; } }", css)
        js = (UI / "pet.js").read_text(encoding="utf-8")
        self.assertIn('matchMedia("(prefers-reduced-motion: reduce)")', js[js.index("function costumeBeatAllowed"):])

    def test_a_beat_only_starts_when_the_pet_is_resting_and_stops_on_touch(self):
        js = (UI / "pet.js").read_text(encoding="utf-8")
        gate = js[js.index("function costumeBeatAllowed"):js.index("function scheduleCostumeBeat")]
        for cond in ("document.hidden", "hostAmbient.typing", 'currentMood === "idle"', "!currentAction",
                     "!isDrowsy", "!isPetHover", "!RoMotion.busy()"):
            self.assertIn(cond, gate)
        sched = js[js.index("function scheduleCostumeBeat"):js.index("scheduleCostumeBeat();\ndocument")]
        self.assertNotIn("Math.random", sched)   # 언제 나올지 모르는 간격은 쓰지 않는다
        drag = js[js.index("function beginDrag"):]
        self.assertLess(drag.index("cancelCostumeBeat()"), drag.index("RoMotion.down("))
        self.assertIn("function cancelCostumeBeat", js)
        self.assertIn("cancelCostumeBeat();\n  petWrap.dataset.costume = id;", js)


class CostumeReactionTest(unittest.TestCase):
    """붙어 있는 느낌을 줄이는 모션: 쓰다듬기·클릭·깨어남 반응, 걸음, 졸린 자세, 끌릴 때 따라 흔들림."""

    def test_each_costume_reacts_to_petting_poking_and_waking(self):
        css = (UI / "pet.css").read_text(encoding="utf-8")
        for costume in ("hat", "scarf", "rudolph"):
            for kind in ("hover", "poke", "wake"):
                self.assertIn(f'.pet-wrap[data-costume="{costume}"][data-cos-beat="{kind}"]', css)
        for name in ("cosPomNudge", "cosPomPoke", "cosTailFlick", "cosAntLPerk", "cosHatWake", "cosStepPom"):
            self.assertIn(f"@keyframes {name}", css)

    def test_walking_and_sleeping_have_their_own_costume_pose(self):
        css = (UI / "pet.css").read_text(encoding="utf-8")
        self.assertIn('.pet-wrap[data-costume="hat"].action-walk .cp-pom', css)
        self.assertIn("@property --cos-pose", css)
        self.assertIn(".pet-wrap.action-drowsy .cos { --cos-pose: 1; }", css)
        # 자세·흔들림은 rotate/translate/scale 속성이라 숨쉬기(transform)와 겹치지 않는다
        self.assertRegex(css, r"\.cp-pom \{ rotate: calc\(var\(--cos-sw, 0\) \* 1\.6deg")

    def test_js_wires_reactions_to_the_right_moments(self):
        js = (UI / "pet.js").read_text(encoding="utf-8")
        self.assertIn('costumeReact("hover")', js)
        self.assertEqual(js.count('if (!isDrowsy) costumeReact("poke");'), 2)
        self.assertIn('if (currentAction === "drowsy" && name !== "drowsy") costumeReact("wake");', js)
        self.assertIn("costumeSway(S.vx || 0, now());", js)
        self.assertIn("costumeSway(null);", js)   # 움직임이 끝나면 흔들림을 걷는다

    def test_reactions_respect_reduced_motion_and_rate_limits(self):
        js = (UI / "pet.js").read_text(encoding="utf-8")
        react = js[js.index("function costumeReact"):js.index("const cosSway")]
        self.assertIn("cosReduced()", react)
        self.assertIn("3500", react)
        sway = js[js.index("function costumeSway"):]
        self.assertIn("cosReduced()", sway[:300])


class BodyAnswerTest(unittest.TestCase):
    """상태창에서 값을 바꾸면 ro가 몸으로 한 번 받는다(시안 2026-12-14)."""

    def test_each_setting_has_one_answer_and_it_is_off_for_reduced_motion(self):
        self.assertIn("const ANSWER_MS = { stretch: 420, settle: 360, hop: 360 };", JS)
        self.assertIn('answerWithBody("stretch")', JS)
        self.assertIn('answerWithBody(enabled ? "hop" : "settle")', JS)
        self.assertEqual(JS.count('answerWithBody("blink")'), 2)   # 색·재질
        self.assertIn('if (cosReduced() || isDrowsy || currentAction === "drowsy" || RoMotion.busy()) return false;', JS)
        self.assertIn(".pet-wrap[data-answer] .ro-bot, .pet-wrap[data-answer] .pill-head { animation: none; }", CSS)

    def test_the_panel_leaves_room_for_headwear_and_the_answers(self):
        # 실측 2026-12-14: 상태창이 위에 열리면 쉬는 중에도 모자 꼭대기가 창 모서리에서 1~2px, 기지개·한 발짝이면 6px 겹쳤다
        self.assertIn("body:not(.place-top) .bubble { margin-bottom: calc(8px + 14px * var(--pet-scale, 1)); }", CSS)
        self.assertIn("compactSize.height + 440 + gap", SWIFT)   # 늘어난 틈만큼 앱 창도 키운다


class CostumeHostTest(unittest.TestCase):
    def test_menu_wardrobe_opens_the_panel_on_the_wardrobe_page(self):
        self.assertEqual(SWIFT.count('NSMenuItem(title: L("Wardrobe…"), action: #selector(openCostumes)'), 2)   # 메뉴 막대 메뉴 + 펫 오른쪽 클릭 메뉴
        body = SWIFT[SWIFT.index("@objc private func openCostumes()"):][:700]
        self.assertIn("bringPanelForward()", body)
        self.assertIn("window.openWardrobeFromHost", body)
        self.assertIn("window.openWardrobeFromHost = () => { openWardrobe(); };", JS)

    def test_status_window_has_a_wardrobe_icon_that_flips_the_same_window(self):
        top = HTML[HTML.index('class="top-right"'):HTML.index('id="closeBtn"')]
        self.assertIn('id="wardrobeBtn"', top)                                   # 머리줄, 닫기 X 바로 앞
        self.assertIn('aria-label="Open wardrobe"', top)
        self.assertIn('getElementById("wardrobeBtn").addEventListener("click", (e) => { e.stopPropagation(); openWardrobe(); });', JS)
        # 꾸미기(16px)·옷걸이(16px)·뒤로(16px)·X(14px)는 화면에 그려지는 선 굵기가 같다: 선 굵기 × 크기 ÷ viewBox 16
        head = HTML[HTML.index('id="bubbleTop"'):HTML.index('id="staleBanner"')]
        icons = re.findall(r'<svg viewBox="0 0 16 16" width="(\d+)" height="\d+" fill="none" stroke="currentColor" stroke-width="([\d.]+)"', head)
        self.assertEqual(len(icons), 4)
        self.assertEqual({round(float(w) * float(sw) / 16, 2) for w, sw in icons}, {1.75})

    def test_host_only_opens_the_checkout_address(self):
        body = SWIFT[SWIFT.index("private func handleCostumeMessage"):][:600]
        self.assertIn('url.scheme == "https", url.path == "/buy"', body)
        for gone in ('case "wear":', 'case "size":', 'case "moveBy":', 'case "close":'):
            self.assertNotIn(gone, body)


if __name__ == "__main__":
    unittest.main()


class CostumeRedesignTest(unittest.TestCase):
    """2026-12-11 재설계(docs/COSTUME-BEHAVIOR-DESIGN.md): ro가 코스튬을 알아챈다, 쉼에 묶인 행동, 물건이 주인공인 선반."""

    def test_layers_keep_a_centered_origin_outside_the_scarf_snug(self):
        """RoMotion.apply()는 층 기준점이 가운데라고 보고 위치를 보정한다. 평소 규칙이 기준점을 바꾸면 흔들 때 층이 겹친다
        (CI의 test_layers_do_not_overlap_while_shaking. 로컬은 Chromium이 없으면 그 테스트를 건너뛰므로 여기서도 막는다)."""
        css = (UI / "pet.css").read_text(encoding="utf-8")
        for sel in (".pill", ".pill-head", ".pill-body", ".pill-base"):
            for m in re.finditer(r"(?m)^\s*" + re.escape(sel) + r"\s*\{([^}]*)\}", css):
                self.assertNotIn("transform-origin", m.group(1), sel)
        self.assertIn('.pet-wrap[data-cos-in="scarf"] .pill-body { transform-origin: 50% 100%; }', css)

    def test_beats_follow_the_persons_pause_not_a_random_clock(self):
        js = (UI / "pet.js").read_text(encoding="utf-8")
        self.assertIn("const COS_BEAT_AFTER_MS = 45000;", js)
        self.assertIn("const COS_BEAT_CAP = { count: 3, windowMs: 600000 };", js)
        sched = js[js.index("function scheduleCostumeBeat"):js.index("function costumeTypingChanged")]
        self.assertIn("if (cosBeatSpent) return;", sched)
        self.assertIn("cosBeatSpent = true;", sched)
        changed = js[js.index("function costumeTypingChanged"):]
        self.assertIn("cosBeatSpent = false;", changed[:300])
        amb = js[js.index("window.onHostAmbient"):]
        self.assertIn("if (was !== hostAmbient.typing) costumeTypingChanged(hostAmbient.typing);", amb[:600])

    def test_putting_on_moves_the_eyes_and_layers_too(self):
        css = (UI / "pet.css").read_text(encoding="utf-8")
        for costume in ("hat", "scarf", "rudolph"):
            self.assertIn(f'.pet-wrap[data-cos-in="{costume}"] .eyes', css)
            self.assertIn(f'.pet-wrap[data-cos-out="{costume}"]', css)
        self.assertIn("var(--cos-dx, 0px)", css)
        self.assertIn("var(--cos-dy, 0px)", css)
        for prop in ("--cos-hx", "--cos-hy", "--cos-bx", "--cos-bs"):
            self.assertIn(f"@property {prop} ", css)
        # 눈 이동 ±3px, 층 이동 ±2px 안
        for v in re.findall(r"translate: (-?[\d.]+)p?x? (-?[\d.]+)px", css[css.index("@keyframes cosEyeUp"):css.index("@keyframes cosOutHat")]):
            self.assertLessEqual(max(abs(float(v[0])), abs(float(v[1]))), 3)
        for v in re.findall(r"--cos-[hb][xy]: (-?[\d.]+)px", css):
            self.assertLessEqual(abs(float(v)), 2)
        js = (UI / "pet.js").read_text(encoding="utf-8")
        self.assertIn("const COS_IN_MS = { hat: 520, scarf: 520, rudolph: 600 };", js)
        self.assertIn("const COS_OUT_MS = 200;", js)

    def test_rudolph_nose_ring_only_for_moments_the_person_made(self):
        css = (UI / "pet.css").read_text(encoding="utf-8")
        self.assertIn('.pet-wrap[data-cos-ring="big"] .cp-halo { animation: cosNoseRing .6s both; }', css)
        self.assertIn('.pet-wrap[data-cos-ring="small"] .cp-halo', css)
        self.assertIn("#cosHalo stop { stop-color: var(--cos-red); }", css)
        self.assertNotIn("FF7A66", css.upper())
        js = (UI / "pet.js").read_text(encoding="utf-8")
        self.assertIn("if (t - cosRingAt < 2000) return;", js)
        react = js[js.index("function costumeReact"):js.index("const cosSway")]
        self.assertIn('costumeRing(kind === "poke" ? "big" : "small")', react)
        sched = js[js.index("function scheduleCostumeBeat"):js.index("function costumeTypingChanged")]
        self.assertNotIn("cosRing", sched)

    def test_new_motion_is_off_for_reduced_motion(self):
        css = (UI / "pet.css").read_text(encoding="utf-8")
        block = css[css.index("@media (prefers-reduced-motion: reduce) {\n    .pet-wrap.cos-putting"):]
        for sel in (".pet-wrap[data-cos-in] .eyes", ".pet-wrap[data-cos-ring] .cp-halo", ".pet-wrap[data-cos-out] .ro-bot"):
            self.assertIn(sel, block[:600])
        js = (UI / "pet.js").read_text(encoding="utf-8")
        self.assertIn("const moving = animate && !cosReduced();", js)
