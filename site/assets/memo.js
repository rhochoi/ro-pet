// The home page: one note you can really write in, and ro. Sends nothing. The note stays in this browser.
(() => {
"use strict";
/* ================= what the app's editor expects around it ================= */
const bubble = document.getElementById("bubble");
const $ = (s) => document.querySelector(s), $$ = (s) => [...document.querySelectorAll(s)];
const calm = matchMedia("(prefers-reduced-motion:reduce)").matches, SPRING = getComputedStyle(document.documentElement).getPropertyValue("--spring");
const store = { get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }, set(k, v) { try { v === null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch (e) {} } };
const KO = document.documentElement.lang === "ko";
const KEY = "ro-home-note";
const START = { en: "# I won’t bother you.\n\nI’m just a notepad and a tiny pet for your Mac.\n\n- [ ] <br>\n", ko: "# 귀찮게 안 할게.\n\nMac에서 쓰는 메모장이에요. 작은 펫도 같이 살아요.\n\n- [ ] <br>\n" };
const FIRST = KO ? START.ko : START.en;
let ghost = false;   // the opening line is being typed for the visitor: nothing of it is saved
async function apiPost(path, b) {
  if (b.op === "set") { if (!ghost && b.text !== START.en && b.text !== START.ko) store.set(KEY, b.text); return { ok: true, rev: "r" }; }
  return { ok: true, rev: "r", text: store.get(KEY) || FIRST, past: [] };
}
// the app's editor also posts once when the page closes: that goes to the same place, this browser's storage
const RoNote = makeRoNote(bubble, apiPost, "", (path, o) => apiPost(path, JSON.parse(o.body)));

const ed = $("#noteEditor"), lerp = (a, b, t) => a + (b - a) * t, clamp = (v, a, b) => Math.min(b, Math.max(a, v)), wait = (ms) => new Promise((r) => setTimeout(r, ms));
const bare = (n) => n.textContent.replace(/\u200B/g, "");

/* ================= words ================= */
const TITLES = { look: ["Look", "꾸미기"], ward: ["Wardrobe", "옷장"] };
const REACT = {
  type: ["Stops.", "멈춰요.", "It stays put until you’ve stopped typing for 2.5 seconds.", "마지막 글자를 치고 2.5초가 지나면 다시 걸어요."],
  pet: ["Smiles.", "웃어요.", "Pet ro and it stops to smile.", "쓰다듬으면 멈춰 서서 웃어요."],
  app: ["Perks up.", "쳐다봐요.", "It can tell which app you opened, but not what’s in it.", "어떤 앱을 열었는지만 알아요. 안에 있는 내용은 몰라요."],
  music: ["Dances.", "춤춰요.", "It can tell music is playing, but not what song.", "음악이 나오는 것만 알아요. 무슨 노래인지는 몰라요."],
  sleep: ["Nods off.", "졸아요.", "Give it 75 seconds of nothing and it’s out.", "75초 동안 그냥 두면 꾸벅꾸벅 졸아요."],
  busy: ["Speeds up.", "빨라져요.", "Up in the menu bar, the harder your Mac works, the faster it walks.", "메뉴 막대에 있을 때는 Mac이 바쁠수록 빨리 걸어요."] };
let page = "notes", react = "";
ed.style.setProperty("--hint", JSON.stringify(KO ? "여기에 아무거나 적어 보세요." : "Go ahead, type something."));
const freshen = () => ed.classList.toggle("fresh", !ghost && [START.en, START.ko].includes(RoNote.serialize()));
function setNote(md) { getSelection()?.removeAllRanges(); ed.replaceChildren(...RoNote.parse(md.replace(/\n$/, ""))); ed.dispatchEvent(new InputEvent("input")); freshen(); }
$("#clear").onclick = () => { store.set(KEY, null); setNote(FIRST); store.set(KEY, null); pins(); };

/* drops of ink thrown from a point, in difference like ro */
function ink(x, y, n = 12, r = 90, size = 14) {
  if (calm) return;
  for (let i = 0; i < n; i++) {
    const d = document.createElement("i"), a = i / n * 6.283 + Math.random() * .5, l = r * (.55 + Math.random() * .7), s = size * (.4 + Math.random() * .9);
    d.className = "drop"; d.style.width = d.style.height = s + "px"; document.body.append(d);
    d.animate([{ transform: `translate(${x - s / 2}px,${y - s / 2}px) scale(.3)` }, { transform: `translate(${x + Math.cos(a) * l - s / 2}px,${y + Math.sin(a) * l * .8 - s / 2}px) scale(1)`, offset: .55 }, { transform: `translate(${x + Math.cos(a) * l * 1.1 - s / 2}px,${y + Math.sin(a) * l * .8 + 34}px) scale(0)` }], { duration: 620 + Math.random() * 240, easing: "cubic-bezier(.16,1,.3,1)" }).onfinish = () => d.remove();
  }
}
const mid = (el) => { const r = el.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; };

/* ================= the note: symbols become shapes, and you can see it happen ================= */
function swell(b, from) {
  if (calm || !b?.isConnected) return;
  const big = +bubble.style.getPropertyValue("--big") || 0;
  if (b.dataset.t === "h1") b.animate([{ transform: `scale(${from || lerp(.86, .3, big)})`, transformOrigin: "0 60%" }, { transform: "none", transformOrigin: "0 60%" }], { duration: 720, easing: SPRING });
  if (b.dataset.t === "todo") b.querySelector(".nb-check")?.animate([{ transform: "translateX(240%) rotate(300deg) scale(.2)" }, { transform: "none" }], { duration: 640, easing: SPRING });
  if (b.dataset.t === "li") b.animate([{ scale: "0" }, { scale: "1" }], { duration: 520, easing: SPRING, pseudoElement: "::before" });
}
new MutationObserver((list) => {
  if (ghost) return;
  for (const m of list) {
    const b = m.target; if (!b.classList?.contains("nb")) continue;
    if (m.attributeName === "data-t" && m.oldValue !== b.dataset.t) swell(b);
    if (m.attributeName === "data-done" && b.hasAttribute("data-done") && m.oldValue === null) { const c = b.querySelector(".nb-check"); if (c && noteOpen()) { ink(...mid(c), 12, lerp(34, 110, +bubble.style.getPropertyValue("--big") || 0), lerp(6, 16, +bubble.style.getPropertyValue("--big") || 0)); c.animate([{ transform: "scale(.6)" }, { transform: "none" }], { duration: calm ? 0 : 520, easing: SPRING }); } cheer(); }
  }
}).observe(ed, { subtree: true, attributes: true, attributeOldValue: true, attributeFilter: ["data-t", "data-done"] });

let ghostRun = 0;
function skipGhost() { if (!ghost) return; ghostRun++; ghost = false; ed.classList.remove("ghost"); setNote(FIRST); }
async function opening() {   // "# I won’t bother you." is there from the first frame; the space is pressed and it swells
  const id = ++ghostRun, S = FIRST.split("\n\n"), raw = S[0].slice(2), line = S[1], live = () => id === ghostRun;
  ghost = true; ed.classList.add("ghost"); setNote("\\# " + raw);
  await wait(620); if (!live()) return;
  setNote("# " + raw); swell(ed.firstElementChild, .17); squash = -3;
  await wait(720);
  for (let i = 1; i <= line.length; i++) { if (!live()) return; setNote("# " + raw + "\n\n" + line.slice(0, i)); await wait(line[i - 1] === " " ? 34 : 21); }
  await wait(160); if (!live()) return;
  ghost = false; ed.classList.remove("ghost"); setNote(FIRST); swell(ed.lastElementChild);
}
/* type anywhere: the first letter already lands in the note */
addEventListener("keydown", (e) => {
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  if (document.activeElement !== document.body) { if (ed.contains(document.activeElement)) skipGhost(); return; }
  const k = $("#keys").getBoundingClientRect();
  if (k.top < innerHeight * .5 && k.bottom > innerHeight * .5) { const c = $$(".kc").find((b) => b.dataset.key[0] === e.key); if (c) { e.preventDefault(); press(c, true); return; } }
  if (e.key.length === 1 && e.key !== " " || e.keyCode === 229) { skipGhost(); if (!noteOpen()) open(); RoNote.focusEnd(); }
}, true);
bubble.addEventListener("pointerdown", skipGhost);
$$("#noteHints button").forEach((b) => b.onclick = () => {
  RoNote.focusEnd();
  if (bare(ed.lastElementChild)) ed.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true }));
  const line = getSelection().anchorNode?.parentElement.closest(".nb") || ed.lastElementChild;
  if (line.dataset.t !== "p") ed.dispatchEvent(new KeyboardEvent("keydown", { key: "Backspace", bubbles: true, cancelable: true }));
  for (const c of b.dataset.k.trim()) document.execCommand("insertText", false, c);
  ed.dispatchEvent(new KeyboardEvent("keydown", { key: " ", bubbles: true, cancelable: true }));
});

/* ---- pages of the little window ---- */
const PANES = { notes: $("#paneNotes"), look: $("#paneLook"), ward: $("#paneWard") };
function go(p) {
  page = p; bubble.dataset.page = p;
  for (const k in PANES) { PANES[k].classList.toggle("active", k === p); PANES[k].inert = k !== p; }
  const sub = p !== "notes"; $("#back").hidden = $("#title").hidden = !sub; $("#look").hidden = $("#ward").hidden = sub; $("#notesBrand").style.display = sub ? "none" : "";
  if (sub) $("#title").textContent = TITLES[p][+KO];
}
$("#look").onclick = () => go("look"); $("#ward").onclick = () => { go("ward"); count("home_wardrobe_open"); }; $("#back").onclick = () => go("notes");
let size = 1, walks = true;
$$("[data-set] button").forEach((b) => b.onclick = () => {
  for (const x of b.parentNode.children) x.setAttribute("aria-pressed", x === b);
  const k = b.parentNode.dataset.set, v = b.dataset.v;
  if (k === "color") document.documentElement.classList.toggle("flip", v === "dark");
  if (k === "size") { size = +v; squash = -3; }
  if (k === "walk") { walks = !!v; if (walks) rest = 0; }
});
/* a costume falls from above and lands on ro; taken off, it flies back up */
let hatY = 0, hatV = 0, hatOn = "", hatUp = "";
$$("[data-c]").forEach((b) => b.onclick = () => {
  $$("[data-c]").forEach((x) => x.setAttribute("aria-pressed", x.dataset.c === b.dataset.c));
  const c = b.dataset.c; if (c === hatOn) return; hatOn = c; if (docked) send(false);
  if (!c) { hatUp = 1; hatV = -900; return; }
  hatUp = ""; C.dataset.k = c; hatY = calm ? 0 : -Math.min(620, y - 40); hatV = 0;
});

/* ================= the scene: the sheet shrinks into a window on a Mac, then a cursor shows the app ================= */
const scene = $("#scene"), hero = $("#spotHero"), mac = $("#mac"), cur = $("#cur"), foot = $("#foot");
const C0 = { x: 0, y: 0, p: 0, on: false };
let popped = false, act = "", act0 = "", openTo = 1, openAt = 1, anchor = "ro", token = 0, carry = false, G0 = {};
function measure() {
  const W = innerWidth, H = $(".stage").clientHeight, phone = W <= 820, g = G0;
  g.W = W; g.H = H; g.phone = phone; g.mw = phone ? W - 16 : Math.min(W - 88, 1340); g.mx = (W - g.mw) / 2; g.my = phone ? 178 : clamp(H * .235, 166, 220); g.mh = H - g.my;
  Object.assign(mac.style, { left: g.mx + "px", top: g.my + "px", width: g.mw + "px", height: g.mh + "px" });
  g.ww = Math.min(332, g.mw - 40); g.wh = clamp(g.mh - 206, 240, 410);
  g.ax = phone ? g.mx + g.mw - g.ww - 20 : g.mx + g.mw - g.ww - Math.max(48, g.mw * .07); g.ay = g.my + 52;
  Object.assign($("#caps").style, { left: (phone ? 20 : g.mx + 6) + "px", width: (phone ? W - 40 : g.mw - 12) + "px", top: (phone ? 64 : 66) + "px", height: g.my - 70 + "px" });
  for (const s of $$("[data-spot]")) s.k = s.dataset.k === "big" ? clamp(Math.min(W * .3, H * .44), 190, 460) / 92 : (+s.dataset.k || 0) * (phone && s.dataset.still !== undefined ? .72 : 1);
  fitWord(); last = ""; 
}
let last = "";
function layout(dt = 0) {
  const g = G0, W = g.W, H = g.H, q = scrollY / H; let t = clamp((q - .06) / .95, 0, 1); if (calm) t = t > .5 ? 1 : 0;
  const e = popped ? 1 : t * t * (3 - 2 * t), gap = g.phone ? 8 : 12, s = bubble.style;
  openAt = popped ? 1 : calm || Math.abs(openTo - openAt) < .002 ? openTo : openAt + (openTo - openAt) * (1 - Math.exp(-dt * 13));
  const bar = anchor === "bar" && !popped, mi = $("#macro").getBoundingClientRect();
  const x1 = bar ? clamp(mi.left + 12 - g.ww / 2, g.mx + 12, g.mx + g.mw - g.ww - 16) : g.ax, y1 = bar ? g.my + 46 : g.ay;
  const key = [e, openAt, anchor, popped, W, H, openAt < 1 && x, openAt < 1 && y].join(); if (key !== last) { last = key;
    const w = lerp(W - 2 * gap, g.ww, e), h = lerp(H - 52 - gap, g.wh, e), l = popped ? 14 : lerp(gap, x1, e), top = popped ? 58 : lerp(52, y1, e);
    s.left = l + "px"; s.top = top + "px"; s.width = w + "px"; s.height = (popped ? Math.min(424, innerHeight - 80) : h) + "px";
    s.borderRadius = lerp(g.phone ? 20 : 30, 26, e) + "px"; s.padding = lerp(g.phone ? 18 : clamp(W * .045, 28, 68), 24, e) + "px";
    s.setProperty("--f", lerp(g.phone ? 20 : Math.min(32, 12 + W * .0125), 13, e) + "px"); s.setProperty("--h", lerp(g.phone ? W * .145 : Math.min(W * .113, H * .24, 210), 15, e) + "px");
    s.setProperty("--big", 1 - e); s.setProperty("--ui", Math.max(0, (e - .75) * 4));
    $("#bubble .top").style.cssText = e < .75 ? "height:0;margin:0;visibility:hidden" : "";
    const shut = openAt < .999; s.transform = shut ? `scale(${lerp(.04, 1, openAt)})` : ""; s.transformOrigin = shut ? (bar ? `${mi.left + 12 - l}px ${mi.top + 12 - top}px` : `${x - l}px ${y - 60 - top}px`) : ""; s.opacity = shut ? Math.min(1, openAt * 4) : ""; s.visibility = openAt < .02 ? "hidden" : ""; bubble.inert = openAt < .5;
    bubble.classList.toggle("on", popped);
    mac.style.transform = `scale(${lerp(1.22, 1, e)})`; mac.style.visibility = e ? "" : "hidden";
    const f = clamp(1 - t * 5, 0, 1); foot.style.opacity = f; foot.style.visibility = f ? "" : "hidden"; foot.style.left = (g.phone ? 26 : gap + clamp(W * .045, 28, 68)) + "px"; foot.style.bottom = (g.phone ? 26 : 12 + clamp(W * .03, 24, 44)) + "px";
  }
  // where ro walks: the sheet's floor, then under the window, then the Mac's desktop
  const A = !act || act === "hero" || act === "A", fl = H - (g.phone ? 30 : 34);
  const to = A ? [lerp(W * (g.phone ? .5 : .56), g.ax + 24, e), lerp(W * (g.phone ? .36 : .34), g.ww - 60, e), lerp(H - gap - (g.phone ? 88 : 34), Math.min(fl, g.ay + g.wh + 118), e)] : [g.mx + g.mw * (g.phone ? .1 : .6), g.mw * (g.phone ? .74 : .31), fl];
  const z = e > .98 && dt && !calm ? 1 - Math.exp(-dt * 7) : 1; floor = floor.map((v, i) => v + (to[i] - v) * z);
  hero.style.left = floor[0] + "px"; hero.style.width = floor[1] + "px"; hero.style.top = floor[2] + "px"; hero.k = lerp(g.phone ? 1.25 : clamp(H / 480, 1.3, 2.1), 1.05, e);
  const n = q < .78 ? "hero" : q < 1.75 ? "A" : q < 2.6 ? "B" : q < 3.45 ? "C" : q < 4.35 ? "D" : q < 5.6 ? "E" : "out"; if (n !== act && !popped) setAct(n);
}
let floor = [0, 100, 600];
const noteOpen = () => popped || ["hero", "A", "E"].includes(act) && openTo;
function open() { popped = true; last = ""; bubble.classList.add("pop"); document.body.append(bubble); layout(); go("notes"); }
function shut() { if (!popped) return; popped = false; last = ""; go("notes"); bubble.classList.remove("pop"); $(".stage").insertBefore(bubble, foot); openAt = openTo; layout(); pins(); }
$("#dock").onclick = () => { if (popped) return shut(); if (act === "hero") return RoNote.focusEnd(); open(); RoNote.focusEnd(); };
$("#close").onclick = shut;
addEventListener("pointerdown", (e) => { if (popped && !bubble.contains(e.target) && !$("#dock").contains(e.target) && e.target.id !== "grab") shut(); });
addEventListener("keydown", (e) => { if (e.key === "Escape") { if (page !== "notes") go("notes"); else if (popped) { shut(); $("#dock").focus(); } else document.activeElement.blur(); } });

const LETTER = { en: "Thanks for saving me the window seat. I’ll be on the 9:40 to Boston, and I’m bringing the good snacks.", ko: "창가 자리 맡아 줘서 고마워. 9시 40분 기차로 부산에 갈게. 맛있는 귤도 챙겨 갈게." };
let mv = null;
function setAct(n) {
  const was = act, order = "hero A B C D E out".split(" "); act = n; const id = ++token, back = order.indexOf(n) < order.indexOf(was);
  $$(".cap").forEach((c) => { c.classList.toggle("on", c.dataset.a === n); c.classList.toggle("gone", order.indexOf(c.dataset.a) < order.indexOf(n)); });
  carry = false; C0.p = 0; mv = null; C0.on = "BCDE".includes(n); if (docked === "mac" && n !== "E") { docked = false; if (n !== "out") { spot = hero; hop = null; mode = "stand"; } }
  const w = async (ms) => { if (!calm) await wait(ms); if (id !== token) throw 0; };
  const mvTo = async (f, ms = 620) => { if (calm) { [C0.x, C0.y] = f(); return w(0); } mv = { x: C0.x, y: C0.y, f, t: 0, ms }; await w(ms + 30); };
  const tap = async () => { C0.p = 1; await w(110); C0.p = 0; };
  const g = G0, doc = () => [g.mx + g.mw * (g.phone ? .5 : .34), g.my + g.mh * .62], tx = $("#tx"), say = LETTER[KO ? "ko" : "en"];
  const run = { hero() { openTo = 1; anchor = "ro"; }, A() { openTo = 1; anchor = "ro"; }, out() { C0.on = false; },
    async B() { if (back) { openTo = 0; return; } tx.textContent = ""; anchor = "ro"; openTo = 1; C0.x = g.ax - 60; C0.y = g.H * .9; await w(200); await mvTo(doc, 760); await tap(); openTo = 0; squash = -4; await w(300); rest = 0; aim = u > .5 ? .05 : .95; },
    async C() { openTo = 0; tx.textContent = ""; aim = u > .5 ? 0 : 1; mode = "walk"; await mvTo(doc, 400); await w(350); C0.on = false; for (let i = 1; i <= say.length; i++) { tx.textContent = say.slice(0, i); typed = performance.now() + 1600; await w(34); } },
    async D() { openTo = 0; tx.textContent = say; typed = 0; if (back) return; await w(120); await mvTo(() => [x + 6, y - 46 * k], 620); if (calm) { docked = "mac"; return; } C0.p = 1; touched = performance.now() + 5000; await w(160); carry = true; await mvTo(() => { const r = $("#macro").getBoundingClientRect(); return [r.left + 14, r.top + 22]; }, 980); C0.p = 0; carry = false; docked = "mac"; touched = performance.now() + 500; ink(...mid($("#macro")), 10, 60, 8); },
    async E() { tx.textContent = say; docked = "mac"; carry = false; openTo = 0; openAt = 0; anchor = "bar"; last = ""; await mvTo(() => { const r = $("#macro").getBoundingClientRect(); return [r.left + 16, r.top + 16]; }, 420); await tap(); openTo = 1; await w(500); await mvTo(() => [g.mx + g.mw * .5, g.my + g.mh * .74], 700); C0.on = false; } };
  Promise.resolve(run[n]()).catch((er) => { if (er) throw er; });
  pins();
}
function cursor(dt) {
  if (mv) { mv.t = Math.min(1, mv.t + dt * 1000 / mv.ms); const t = mv.t, s = t < .5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2, [a, b] = mv.f(); C0.x = lerp(mv.x, a, s); C0.y = lerp(mv.y, b, s) - Math.sin(Math.PI * s) * 26; if (t === 1) mv = null; }
  cur.style.opacity = C0.on ? 1 : 0; cur.style.transform = `translate(${C0.x - 6}px,${C0.y - 3}px) scale(${C0.p ? .82 : 1})`;
}

/* your first unfinished to-do follows you, like it does at the top of the app's window */
const pin = $("#todo"); let pinT = 0;
const firstOpen = () => [...ed.children].find((b) => b.dataset.t === "todo" && !b.hasAttribute("data-done") && bare(b).trim());
function pins() {
  if (pinT) return;
  const b = act === "out" && !popped && firstOpen(), was = pin.hidden; pin.hidden = !b;
  if (b) { pin.lastElementChild.textContent = bare(b); if (was) { pin.classList.remove("in"); void pin.offsetWidth; pin.classList.add("in"); } }
}
pin.onclick = () => { const b = firstOpen(); if (!b || pinT) return; b.querySelector(".nb-check").dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true })); pin.classList.add("done"); ink(...mid(pin.firstElementChild), 10, 44, 8); pinT = setTimeout(() => { pinT = 0; pin.classList.remove("done"); pins(); }, 450); };
async function copy(text) { return navigator.clipboard.writeText(text).then(() => 1, () => 0); }
const flash = (el, en, ko) => { const was = el.dataset.was ||= el.textContent; el.textContent = KO ? ko : en; setTimeout(() => el.textContent = was, 2600); };
$("#copy").onclick = async (e) => { const ok = await copy(RoNote.serialize()); ok ? flash(e.target, "Copied. Now paste it into ro.", "복사했어요. ro에 붙여 넣어 주세요.") : flash(e.target, "That didn’t copy. Select the note and press ⌘C.", "복사하지 못했어요. 메모를 선택하고 ⌘C를 눌러 주세요."); };
/* ro is a Mac app: on a phone the button is the address to open on a Mac, not a download, so it isn't counted as one */
if (matchMedia("(pointer:coarse) and (max-width:820px)").matches) $$("[data-dl]").forEach((a) => { const short = a.closest(".bar"); a.textContent = KO ? short ? "링크 복사" : "Mac에서 받을 링크 복사" : short ? "Copy link" : "Copy link for your Mac"; a.removeAttribute("data-dl"); a.href = location.origin + location.pathname + "?from=phone"; a.onclick = async (e) => { e.preventDefault(); if (await copy(a.href)) { count("link_copy"); flash(a, "Copied", "복사했어요"); } else flash(a, "getropet.com", "getropet.com"); }; });

/* ================= four keys ================= */
const line = $("#line"), wd = $("#wd"), sym = $("#sym"), MODE = { "#": "h", "-": "li", "[]": "todo", "**": "b" };
let keyRun = 0, keysMine = false, sinceKey = 0;
const down = (b, ms = 120) => { b.classList.add("dn"); setTimeout(() => b.classList.remove("dn"), ms); };
async function press(b, mine) {
  if (mine) keysMine = true; const k = b.dataset.key, id = ++keyRun; sinceKey = performance.now(); down(b);
  if (k === " ") { launch(1); return; }
  line.classList.remove("done"); line.dataset.m = ""; sym.textContent = k; sym.style.width = "auto"; const w = sym.offsetWidth; sym.style.width = "";
  if (!calm) sym.animate([{ width: 0, opacity: 0 }, { width: w + "px", opacity: 1 }], { duration: 170, easing: "ease-out", fill: "forwards" });
  await wait(calm ? 0 : 460); if (id !== keyRun) return;
  down($("#kspace"), 150); launch(1.15);
  if (!calm) sym.animate([{ width: w + "px", opacity: 1 }, { width: 0, opacity: 0 }], { duration: 200, easing: "ease-in", fill: "forwards" });
  line.dataset.m = MODE[k]; const r = line.getBoundingClientRect(); ink(r.left + 20, r.top + r.height / 2, 9, 70, 12);
}
$$(".kc").forEach((b) => b.onclick = () => press(b, true));
const tick = () => { if (line.dataset.m !== "todo") return; line.classList.toggle("done"); keysMine = true; $("#mk").setAttribute("aria-checked", line.classList.contains("done")); if (line.classList.contains("done")) { ink(...mid($("#mk")), 14, 130, 20); cheer(); } };
$("#mk").onclick = tick; $("#mk").onkeydown = (e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); tick(); } };
wd.addEventListener("input", () => { wd.dataset.mine = 1; keysMine = true; if (wd.textContent.length > 14) { wd.textContent = wd.textContent.slice(0, 14); getSelection().selectAllChildren(wd); getSelection().collapseToEnd(); } typed = performance.now() + 2500; });
wd.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); wd.blur(); } });
wd.addEventListener("paste", (e) => { e.preventDefault(); document.execCommand("insertText", false, e.clipboardData.getData("text/plain").replace(/\s+/g, " ").slice(0, 14)); });

/* ================= one word, one move ================= */
const word = $("#word"), winEl = $("#win"), eq = $("#eq"), ORDER = Object.keys(REACT);
eq.append(...Array.from({ length: 26 }, () => document.createElement("i")));
let reactMine = false, sinceReact = 0;
function fitWord() {   // the word fills the width, but stays between the heading and ro's head at any window height
  const s = word.lastElementChild, sp = $("#react .spot"); if (!s || !sp.k) return;
  const headTop = sp.offsetTop - sp.k * 92 * .81, c = KO ? .49 : .42; s.style.fontSize = "100px";
  const fs = Math.min(95 * innerWidth / s.offsetWidth, (headTop - 84) / (KO ? .92 : .78)); s.style.fontSize = fs + "px";
  word.style.top = Math.max(124 + fs * c, headTop + 30 - fs * .36) + "px";
}
function say(k, still) {
  react = k; const s = document.createElement("span"), old = still ? [] : [...word.children]; if (still) word.replaceChildren();
  s.textContent = REACT[k][+KO]; word.append(s); fitWord(); $("#why").textContent = REACT[k][2 + KO];
  if (!still && !calm) { const E = { duration: 780, easing: "cubic-bezier(.16,1,.3,1)" }; s.animate([{ transform: "translateX(112vw) skewX(-14deg)" }, { transform: "none" }], E); old.forEach((o) => { o.animate([{ transform: "none" }, { transform: "translateX(-112vw) skewX(-14deg)" }], { ...E, fill: "forwards" }).onfinish = () => o.remove(); }); } else old.forEach((o) => o.remove());
}
function perform(k) {
  if (docked) send(false); sinceReact = performance.now(); const n = sinceReact; say(k); $$("#acts button").forEach((q) => q.setAttribute("aria-pressed", q.dataset.a === k));
  music = fast = typed = faceT = touched = 0; winEl.classList.remove("on"); eq.classList.remove("on"); aim = .5; look = null;
  if (k === "type") { aim = u > .5 ? .2 : .8; setTimeout(() => { if (react === k) typed = performance.now() + 2600; }, 520); }
  if (k === "pet") touched = n + 3200; if (k === "app") { winEl.classList.add("on"); feel("find", 3000); look = winEl; squash = -2.5; }
  if (k === "music") { music = n + 1e7; eq.classList.add("on"); } if (k === "sleep") feel("sleep", 1e7); if (k === "busy") { fast = n + 1e7; aim = u < .5 ? 1 : 0; }
}
$$("#acts button").forEach((b) => b.onclick = () => { reactMine = true; perform(b.dataset.a); });

/* ================= snow, the secret, the folder ================= */
const snow = $("#snow"), sx = snow.getContext("2d"); let flakes = [];
function snowing(dt) {
  const r = snow.getBoundingClientRect(); if (r.bottom < 0 || r.top > innerHeight) return;
  const d = Math.min(2, devicePixelRatio || 1); if (snow.width !== Math.round(r.width * d) || snow.height !== Math.round(r.height * d)) { snow.width = Math.round(r.width * d); snow.height = Math.round(r.height * d); flakes = Array.from({ length: r.width < 820 ? 60 : 130 }, () => ({ x: Math.random(), y: Math.random(), z: .25 + Math.random() ** 2, p: Math.random() * 6 })); }
  sx.setTransform(d, 0, 0, d, 0, 0); sx.clearRect(0, 0, r.width, r.height); sx.fillStyle = getComputedStyle(document.documentElement).getPropertyValue("--ink");
  for (const f of flakes) { if (!calm) { f.y += dt * (.05 + f.z * .11); f.p += dt; if (f.y > 1.03) { f.y = -.03; f.x = Math.random(); } } let fx = f.x * r.width + Math.sin(f.p) * 14 * f.z, fy = f.y * r.height;
    if (ptr && mouse) { const a = fx - ptr[0], b = fy - (ptr[1] - r.top), q = Math.hypot(a, b); if (q < 130) { fx += a / (q || 1) * (130 - q) * .7; fy += b / (q || 1) * (130 - q) * .7; } }
    if (fx > x - 44 * k && fx < x + 62 * k && fy + r.top > y - 78 * k && fy + r.top < y) continue;
    sx.globalAlpha = (.3 + f.z * .55) * (r.width > 820 && f.x < .5 ? .4 : 1); sx.beginPath(); sx.arc(fx, fy, 1.2 + f.z * 4.2, 0, 7); sx.fill(); }
}
$("#secret").addEventListener("input", () => { typed = secretT = performance.now() + 2500; }); let secretT = 0;
const folder = $("#folder"), overFolder = (px, py) => { const r = folder.getBoundingClientRect(); return px > r.left - 30 && px < r.right + 30 && py > r.top - 40 && py < r.bottom + 40; };
function swallow() {
  ink(...mid(folder), 18, 150, 22); folder.animate([{ scale: ".8 1.2" }, { scale: "1.2 .8", offset: .3 }, { scale: "1" }], { duration: calm ? 0 : 700, easing: "ease-out" }); gone = performance.now() + 1500; spot = null;
  $("#dragtip").textContent = KO ? "설치도 이렇게만 하면 돼요. 곧 파일을 받기 시작해요." : "That’s all there is to installing it. Your download should start any second."; $("#dl").click();
}

/* ================= ro ================= */
const R = $("#ro"), C = $("#cos"), G = $("#grab"), head = $("#head"), bod = $("#body"), base = $("#base"), parts = [...C.querySelectorAll("svg>g")];
const F = { calm: [0,0,0,0,145.67,[57,11,12.7,25.3],[82.3,14.2,11,20.6]], focus: [0,0,0,0,145.67,[52.2,20.6,22.2,7.9],[79.2,21.4,17.4,7.1]], sleep: [0,4,0,2,145.67,[52.2,25,22.2,3.4],[79.2,25.8,17.4,3.2]], blink: [0,0,0,0,145.67,[57,22,12.7,3],[82.3,23,11,3]],
  find: [0,-8,0,0,145.67,[52.2,4.8,20.6,20.6],[79.2,8,15.8,15.8]], relief: [0,0,0,0,167.8,[57,17,12.7,12],[82.3,18.5,11,10]] };
let x = innerWidth * .8, y = -60, mode = "stand", spot = null, u = .78, aim = .78, rest = 2.5, hop = null, squash = 0, squashP = 0, eye = [0, 0], face = "", faceT = 0, typed = 0, idle = performance.now(), music = 0, fast = 0, docked = false, vx = 0, k = 1.6, cur5 = F.calm.flat(), ptr = null, blinkT = 3, look = null, gone = 0, grab = null, touched = 0, smile = 0, mouse = false, air = 0;
function feel(f, ms) { face = f; faceT = performance.now() + ms; }
const spots = $$("[data-spot]"), at = (el, t) => { const r = el.getBoundingClientRect(); return [r.left + r.width * t, r.top]; };
function pick() { let best = null, d = 1e9; for (const s of spots) { const r = s.getBoundingClientRect(), v = (r.top > 90 && r.top < innerHeight + 4 ? 0 : 1e6) + Math.abs(r.top - innerHeight * .72); if (v < d) d = v, best = s; } return best; }
function jump(s, t, h) { if (!s) return; const r = s.getBoundingClientRect(); const to = t ?? clamp((x - r.left) / r.width, 0, 1); spot = s; u = aim = to; hop = { x, y, t: 0, d: .68, h: h ?? Math.min(190, 40 + Math.hypot(x - at(s, to)[0], y - at(s, to)[1]) * .28) }; mode = "hop"; rest = 2; if (calm) hop.t = 1; }
const cheer = () => { if (!docked && !grab && !carry && mode !== "hop" && spot && !calm) { jump(spot, u, 70 + 40 * k); hop.d = .6; touched = performance.now() + 900; } };
const launch = (f) => { if (spot && mode !== "hop" && !calm && !grab && spot.closest("#keys")) { squash = 5; jump(spot, clamp(u + (Math.random() - .5) * .5, .1, .9), 190 * f); hop.d = .82; hop.spin = Math.random() < .35 ? 1 : 0; } };
function send(on) { docked = on ? "page" : false; if (on) { mode = "stand"; } else { spot = null; jump(pick(), .5); } }
const count = (name) => window.RO_FUNNEL && window.RO_FUNNEL.track(name);   // 한 방문에 한 번, 이름만. 쓴 글은 어디에도 가지 않는다
ed.addEventListener("input", (e) => { if (!ghost) typed = performance.now() + 2500; if (e.isTrusted && !ghost) count("home_memo_typed"); freshen(); pins(); });
addEventListener("pointermove", (e) => { mouse = e.pointerType === "mouse"; ptr = [e.clientX, e.clientY]; idle = performance.now(); }, { passive: true });
document.documentElement.addEventListener("pointerleave", () => mouse = false);
addEventListener("keydown", () => idle = performance.now()); addEventListener("scroll", () => idle = performance.now(), { passive: true }); addEventListener("resize", measure);
G.onpointerdown = (e) => { e.preventDefault(); G.setPointerCapture(e.pointerId); touched = performance.now() + 1400; grab = { x: e.clientX, y: e.clientY, moved: false, ox: x - e.clientX, oy: y - e.clientY }; };
G.onpointermove = (e) => {
  if (!grab || !grab.moved && Math.hypot(e.clientX - grab.x, e.clientY - grab.y) < 5) return;
  if (!grab.moved && docked) { docked = false; grab.ox = 0; grab.oy = 30; } grab.moved = true; mode = "held"; vx = vx * .7 + e.movementX * .3; x = e.clientX + grab.ox; y = e.clientY + grab.oy; folder.classList.toggle("over", overFolder(e.clientX, e.clientY));
};
G.onpointerup = G.onpointercancel = (e) => { const g = grab; grab = null; folder.classList.remove("over"); if (!g) return;
  if (!g.moved) { if (docked) $("#dock").click(); else { squash = -5; if (k < 2.3 && act === "out" && !spot?.dataset.sleep) { popped ? shut() : open(); RoNote.focusEnd(); } } return; }
  if (e.type === "pointerup" && overFolder(e.clientX, e.clientY)) return swallow();
  if (e.clientY < 60) return send(true); spot = null; jump(pick(), null); };
G.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); touched = performance.now() + 1600; } };
const onRo = () => { if (grab) return true; if (!mouse || !ptr || act !== "out" && act !== "hero" && act !== "A") return false; const r = G.getBoundingClientRect(); return ptr[0] > r.left && ptr[0] < r.right && ptr[1] > r.top && ptr[1] < r.bottom; };
const hole = (a, gx, gy) => { const [X, Y, w, h] = [a[0] + gx, a[1] + gy, a[2], Math.max(2, a[3])], r = Math.min(w, h) / 2; return `M${X + r} ${Y}h${w - 2 * r}a${r} ${r} 0 0 1 ${r} ${r}v${h - 2 * r}a${r} ${r} 0 0 1-${r} ${r}h-${w - 2 * r}a${r} ${r} 0 0 1-${r}-${r}v-${h - 2 * r}a${r} ${r} 0 0 1 ${r}-${r}Z`; };
const arch = (cx, Y, r, s) => { const q = r * .48, c = (r - q) / 2; return `M${cx - r} ${Y}a${r} ${r * s} 0 0 1 ${2 * r} 0a${c} ${c} 0 0 1-${2 * c} 0a${q} ${q * s} 0 0 0-${2 * q} 0a${c} ${c} 0 0 1-${2 * c} 0Z`; };
let then = performance.now(), blinked = 0;
const seen = (el, f = .5) => { const r = el.getBoundingClientRect(); return r.top < innerHeight * (1 - f) && r.bottom > innerHeight * f; };
function frame(n) {
  const dt = Math.min(.04, (n - then) / 1000); then = n;
  if (popped || scrollY < scene.offsetHeight) layout(dt); else if (act !== "out") setAct("out");
  cursor(dt); snowing(dt);
  const ks = seen($("#keys"), .4), rs = seen($("#react"), .4);
  if (ks && !keysMine && !calm && n - sinceKey > 2700) { const seq = ["#", "-", "[]", "**"], i = seq.findIndex((s) => MODE[s] === line.dataset.m); press($$(".kc").find((b) => b.dataset.key === seq[(i + 1) % 4])); }
  if (rs && (!react || !reactMine && !calm && n - sinceReact > 3000)) perform(ORDER[(ORDER.indexOf(react) + 1) % 6]); if (!rs && react && (music > 1e6 || face === "sleep" || fast)) { music = fast = faceT = 0; look = null; }
  if (eq.classList.contains("on") && !calm) [...eq.children].forEach((b, i) => b.style.transform = `scaleY(${.14 + .8 * Math.abs(Math.sin(n / 500 * Math.PI + i * .9) * Math.cos(i * 1.7 + n / 900))})`);
  $("#sees").classList.toggle("t", n < secretT);

  if (onRo()) { if (n > touched && !docked) squash = -2; touched = Math.max(touched, n + 700); idle = n; }
  const near = pick(); if (docked === "page" && near?.dataset.need !== undefined && near !== spot && act === "out") { docked = false; }
  if (!docked && !grab && !carry && n > gone && mode !== "hop" && near !== spot) { if (!spot) { if (gone) { [x, y] = mid(folder); gone = 0; k = .2; } jump(near, near.dataset.still !== undefined ? .5 : near.id === "spotHero" ? .78 : .5); } else jump(near, near.dataset.k === "big" || near.dataset.still !== undefined ? .5 : Math.random() * .5 + .25); }
  const dozing = spot?.dataset.sleep !== undefined && mode !== "hop" && n > touched, touch = n < touched || carry, typing = n < typed, dancing = n < music && !calm && !touch, rush = n < fast ? 5.5 : 1, small = !spot?.dataset.k;
  let K = (spot?.k || 1) * (small ? size : 1);
  if (docked) { const r = (docked === "mac" ? $("#macro") : $("#dock")).getBoundingClientRect(), s = 1 - Math.exp(-dt * 16); K = docked === "mac" ? .21 : .28; x += (r.left + (docked === "mac" ? 12 : 13) - x) * s; y += (r.top + (docked === "mac" ? 22 : 35) - y) * s; }
  else if (carry) { x = C0.x - 6; y = C0.y + 46 * k; K = lerp(1.05, .5, clamp(1 - (y - G0.my) / 260, 0, 1)); }
  else if (mode === "hop") { hop.t = Math.min(1, hop.t + dt / hop.d); const [a, b] = at(spot, u), t = hop.t; x = lerp(hop.x, a, t); y = lerp(hop.y, b, t) - 4 * t * (1 - t) * hop.h; if (t === 1) { mode = "stand"; squash = -4 - Math.min(5, hop.h / 60); if (k > 2.5) thud(); } }
  else if (mode !== "held" && spot) {
    const big = spot.dataset.k === "big", still = spot.dataset.still !== undefined || big && !(spot.closest("#react") && (react === "busy" || react === "type")), asleep = face === "sleep" && n < faceT || dozing || n - idle > 20000;
    if (big && still) aim = .5;
    if (!touch && !typing && !asleep && !calm && (walks || big) && Math.abs(aim - u) > .004) { const w = spot.getBoundingClientRect().width; u += Math.sign(aim - u) * Math.min(Math.abs(aim - u), (big ? 150 : 56) * rush * dt / w); mode = "walk"; }
    else { mode = "stand"; if (rush > 1 && Math.abs(aim - u) < .01) aim = u < .5 ? 1 : 0; else if (!still && !big && !asleep && !typing && !touch) { rest -= dt; if (rest < 0) { aim = Math.random(); rest = 1.2 + Math.random() * 3; } } }
    [x, y] = at(spot, u);
  }
  k += (K - k) * (1 - Math.exp(-dt * (docked || carry ? 9 : 7))); squash += (-190 * squashP - 13 * squash) * dt; squashP += squash * dt; vx *= .9;
  blinkT -= dt; if (blinkT < -.11) { blinkT = !blinked && Math.random() < .22 ? .17 : 2.2 + Math.random() * 2.6; blinked = blinkT < 1; }
  const f = touch ? "calm" : n < faceT ? face : dozing || n - idle > 20000 ? "sleep" : typing ? "focus" : blinkT < 0 ? "blink" : "calm", goal = F[f].flat(), q = 1 - Math.exp(-dt * (f === "blink" ? 60 : 20));
  cur5 = cur5.map((v, i) => v + (goal[i] - v) * q);
  let gx = 0, gy = 0; const c = k * 92;
  if (f !== "sleep") { let p = ptr; if (look) p = mid(look); else if (C0.on && act !== "out") p = [C0.x, C0.y]; else if (typing && document.activeElement === ed) { const s = getSelection(), r = s.rangeCount && s.getRangeAt(0).getClientRects()[0]; if (r) p = [r.left, r.top]; } if (p) { const a = p[0] - x, b = p[1] - y + c * .6, d = Math.hypot(a, b) || 1, m = Math.min(1, d / (60 + c * .6)); gx = a / d * 7 * m; gy = b / d * 5 * m; } }
  eye[0] += (gx - eye[0]) * (1 - Math.exp(-dt * 12)); eye[1] += (gy - eye[1]) * (1 - Math.exp(-dt * 12));
  smile += ((touch ? 1 : 0) - smile) * (1 - Math.exp(-dt * 22)); const lid = Math.max(.1, 1 - smile * 2);
  const ph = n / 500 * Math.PI * 2, dh = dancing ? Math.sin(ph) * 13 : 0, db = dancing ? Math.sin(ph - .8) * 6.5 : 0, dy = dancing ? -Math.abs(Math.cos(ph)) * 6 : 0, walk = mode === "walk" && !calm, wb = walk ? Math.sin(n / (130 / Math.sqrt(rush))) : 0, hx = cur5[0] + dh + wb * 2.2, hy = cur5[1] + dy;
  const E = (i) => [cur5[i] + hx, cur5[i + 1] + hy + cur5[i + 3] * (1 - lid) / 2, cur5[i + 2], cur5[i + 3] * lid];
  head.setAttribute("d", `M${25.33 + hx} ${hy}h69.670a25.330 25.330 0 0 1 0 50.670h-69.670a25.330 25.330 0 0 1 0-50.670Z` + (smile > .5 ? arch(63 + hx + eye[0] * .5, 30 + hy, 10.5, smile) + arch(89 + hx + eye[0] * .5, 30 + hy, 9, smile) : hole(E(5), ...eye) + hole(E(9), ...eye)));
  bod.setAttribute("x", cur5[2] + db + wb); bod.setAttribute("y", 57 + cur5[3]); base.setAttribute("width", cur5[4]);
  if (hatUp) { hatV -= 2600 * dt; hatY += hatV * dt; if (hatY < -900 || calm) { hatUp = ""; C.dataset.k = ""; hatY = hatV = 0; } }
  else if (hatY < 0) { hatV += 2900 * dt; hatY += hatV * dt; if (hatY >= 0) { hatY = 0; squash = -7; touched = n + 1500; ink(x, y - 70 * k, 12, 60 + 30 * k, 10 + 3 * k); } }
  for (const g of parts) g.setAttribute("transform", g.className.baseVal === "scarf" ? `translate(${cur5[2] + db} ${cur5[3]})` : `translate(${hx} ${hy})`);
  const h = 92 * 156 / 186, bob = walk ? -Math.abs(Math.sin(n / (130 / Math.sqrt(rush)))) * 3 * k : 0, br = calm || grab ? 0 : Math.sin(n / (f === "sleep" ? 1100 : 620)) * (f === "sleep" ? .028 : .016), sp = clamp(squashP, -.4, .35), hide = n < gone, spin = mode === "hop" && hop.spin ? hop.t * 360 : 0;
  const lean = clamp(-vx, -14, 14) + (walk && rush > 1 ? Math.sign(aim - u) * 9 : 0), w = Math.max(1, Math.round(184 * k) / 2), z = hide ? 0 : 92 * k / w, tr = (dY) => `translate(${x - w * .42}px,${y - h * w / 92 * .97 + bob + dY}px) scale(${z * (1 - sp * .6)},${z * (1 + br + sp)}) rotate(${lean + spin}deg)`;
  // Grow by laying ro out bigger, not with scale(): scaling stretches the 92px picture and shows its pixels.
  R.style.width = C.style.width = w + "px";
  R.style.transform = tr(0); C.style.transform = tr(hatY);
  $("#dock svg").style.visibility = docked === "page" ? "hidden" : "";
  const gw = Math.max(44, 84 * k), gh = Math.max(44, 78 * k); G.style.cssText = `width:${gw}px;height:${gh}px;transform:translate(${x - 40 * k - (docked ? 9 : 0)}px,${y - gh + (docked ? 4 : 0)}px);${hide || docked === "mac" || carry ? "visibility:hidden" : ""}`;
  requestAnimationFrame(frame);
}
/* a big ro lands: the page feels it */
function thud() { if (calm) return; const s = spot?.closest("section"); s?.querySelectorAll(".word,.seg6,.rack button,h2").forEach((e, i) => e.animate([{ translate: "0 0" }, { translate: `0 ${9 + i % 3 * 3}px` }, { translate: "0 -3px" }, { translate: "0 0" }], { duration: 380, delay: i * 14, easing: "ease-out" })); ink(x, y, 10, 150, 12); }

measure(); layout(); requestAnimationFrame(frame);
document.fonts?.ready.then(measure);
wait(0).then(() => { if (!store.get(KEY)) { if (calm || scrollY > 40) setNote(FIRST); else opening(); } freshen(); });
window.RO = { state: () => ({ x, y, k, mode, act, docked, popped, openAt, smiling: smile > .5, typing: performance.now() < typed, react, ghost, walking: mode === "walk" }) };
})();
