/* ro, walking around the site.
   One small script, no requests, no dependencies. ro stands on the tops of cards and headings, hops between them,
   follows your cursor with its eyes, and answers questions about this site from what is written here.
   It never speaks first: every word it says is a reaction to something you did.
   Source of truth for the look: "ro pet viz" (ink layers, left aligned, feelings only through eyes and layers). */
(() => {
  "use strict";
  if (window.RO_ROAM) return;

  const doc = document, root = doc.documentElement;
  const script = doc.currentScript || [...doc.scripts].find((s) => /ro-roam\.js/.test(s.src)) || {};
  const KO = root.lang === "ko";
  const askLabel = KO ? "ro에게 물어보기" : "Ask ro about this site";
  const BASE = (script.dataset && script.dataset.root) || "";          // "" on /, "../" one folder down
  const PAGE = (script.dataset && script.dataset.page) || "doc";        // home | doc
  const $ = (s, r = doc) => r.querySelector(s);
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  const lerp = (a, b, u) => a + (b - a) * u;
  const rand = (a, b) => a + Math.random() * (b - a);
  const ease = (u) => (u < 0.5 ? 2 * u * u : 1 - Math.pow(-2 * u + 2, 2) / 2);
  const store = {
    get() { try { return JSON.parse(sessionStorage.getItem("ro-roam") || "{}") || {}; } catch (e) { return {}; } },
    set(o) { try { sessionStorage.setItem("ro-roam", JSON.stringify(o)); } catch (e) { /* private mode: fine */ } },
  };
  const motionQuery = matchMedia("(prefers-reduced-motion: reduce)");
  let reduced = motionQuery.matches;
  const touchy = matchMedia("(hover: none)").matches;

  /* ---------- the figure ---------- */
  const NS = "http://www.w3.org/2000/svg";
  const mk = (n, a, p) => { const e = doc.createElementNS(NS, n); for (const k in a) e.setAttribute(k, a[k]); if (p) p.appendChild(e); return e; };
  const ART = 145.67 / 176;           // the mark's width as a share of the element (viewBox is padded for lifted heads and wide bases)
  const PIVOT_X = 0.448, PIVOT_Y = 0.97;

  // feelings, in the mark's own units (head 120.33 x 50.67 at 0,0). Eyes sit in absolute head coordinates.
  const base = { hx: 0, hy: 0, hr: 0, bx: 0, by: 57, bw: 95, sw: 145.67, ra: 1, aa: 0, sa: 0,
    e1x: 57, e1y: 11.08, e1w: 12.67, e1h: 25.33, e1r: 6.33, e2x: 82.33, e2y: 14.25, e2w: 11.08, e2h: 20.58, e2r: 5.54 };
  const X = {
    calm: base,
    focus: { ...base, e1x: 52.25, e1y: 20.58, e1w: 22.17, e1h: 7.92, e1r: 3.96, e2x: 79.17, e2y: 21.38, e2w: 17.42, e2h: 7.13, e2r: 3.56 },
    sleep: { ...base, e1x: 52.25, e1y: 24.5, e1w: 22.17, e1h: 3.4, e1r: 1.7, e2x: 79.17, e2y: 25.3, e2w: 17.42, e2h: 3.2, e2r: 1.6, hy: 3, by: 59 },
    find: { ...base, hy: -6.33, e1x: 52.25, e1y: 4.75, e1w: 20.58, e1h: 20.58, e1r: 10.29, e2x: 79.17, e2y: 7.92, e2w: 15.83, e2h: 15.83, e2r: 7.92 },
    relief: { ...base, sw: 167.83, ra: 0, aa: 1 },
    uneasy: { ...base, hx: -6.33, bx: 7.92, e1x: 38, e1y: 17.42, e1w: 8.71, e1h: 14.25, e1r: 4.35, e2x: 55.42, e2y: 19.79, e2w: 7.92, e2h: 11.08, e2r: 3.96 },
    sulk: { ...base, hy: 0.67, hr: 5, by: 60.34, ra: 0, sa: 1 },
    record: { ...base, bw: 114, e1y: 23.75, e1h: 15.83, e2y: 25.33, e2h: 12.67 },
  };

  const root$ = doc.createElement("div");
  root$.id = "rr-root";
  const ro = doc.createElement("div");
  ro.className = "rr";
  const fig = doc.createElement("div");
  fig.className = "rr-fig";
  const svg = mk("svg", { class: "ro-mark rr-svg", viewBox: "-6 -10 176 154", "aria-hidden": "true", focusable: "false" });
  const gBase = mk("g", {}, svg), gBody = mk("g", {}, svg), gHead = mk("g", {}, svg);
  const rBase = mk("rect", { class: "ro-b", x: 0, y: 101.33, width: 145.67, height: 38, rx: 19 }, gBase);
  const rBody = mk("rect", { class: "ro-b", x: 0, y: 57, width: 95, height: 38, rx: 19 }, gBody);
  const rHead = mk("rect", { class: "ro-b", x: 0, y: 0, width: 120.33, height: 50.67, rx: 25.33 }, gHead);
  const gEyes = mk("g", {}, gHead);
  const gRect = mk("g", {}, gEyes), gArc = mk("g", {}, gEyes), gSulk = mk("g", {}, gEyes);
  const e1 = mk("rect", { class: "ro-e" }, gRect), e2 = mk("rect", { class: "ro-e" }, gRect);
  mk("path", { class: "ro-e", transform: "translate(50.667 15.833)", d: "M25.333 12.667c0-6.996-5.671-12.667-12.666-12.667-6.996 0-12.667 5.671-12.667 12.667h6.333c0-3.498 2.836-6.334 6.334-6.334 3.497 0 6.333 2.836 6.333 6.334z" }, gArc);
  mk("path", { class: "ro-e", transform: "translate(76.79 19)", d: "M22.167 11.083c0-6.121-4.963-11.083-11.084-11.083-6.121 0-11.083 4.962-11.083 11.083h5.542c0-3.06 2.481-5.541 5.541-5.541 3.061 0 5.542 2.481 5.542 5.541z" }, gArc);
  mk("path", { class: "ro-e", transform: "matrix(.996195 .087156 -.087156 .996195 48.2333 32.9667)", d: "M0 4.67v-3.17q0-.298 .114-.574 .114-.276 .325-.487 .211-.211 .487-.325 .276-.114 .574-.114h9.67q.298 0 .574 .114 .276 .114 .487 .325 .211 .211 .325 .487 .114 .276 .114 .574v3.17q0 1.259-.482 2.422-.482 1.164-1.372 2.054-.89 .89-2.054 1.372-1.163 .482-2.422 .482h-.01q-1.259 0-2.422-.482-1.164-.482-2.054-1.372-.89-.89-1.372-2.054-.482-1.163-.482-2.422z" }, gSulk);
  mk("path", { class: "ro-e", transform: "matrix(.996195 .087156 -.087156 .996195 72.4333 36.5667)", d: "M0 3.96v-2.46q0-.298 .114-.574 .114-.276 .325-.487 .211-.211 .487-.325 .276-.114 .574-.114h8.08q.298 0 .574 .114 .276 .114 .487 .325 .211 .211 .325 .487 .114 .276 .114 .574v2.46q0 1.102-.422 2.12-.421 1.018-1.201 1.797-.779 .78-1.797 1.201-1.018 .422-2.12 .422-1.102 0-2.12-.422-1.018-.421-1.797-1.201-.78-.779-1.201-1.797-.422-1.018-.422-2.12z" }, gSulk);

  const body = doc.createElement("button");
  body.type = "button";
  body.className = "rr-body";
  body.setAttribute("aria-label", KO ? askLabel : "ro. Press to ask me about this site.");
  body.setAttribute("aria-haspopup", "dialog");
  body.setAttribute("aria-expanded", "false");
  body.setAttribute("aria-keyshortcuts", "Alt+R");
  fig.append(svg);
  ro.append(fig, body);

  const murmur = doc.createElement("div");
  murmur.className = "rr-murmur";
  murmur.setAttribute("aria-hidden", "true");

  const panel = doc.createElement("div");
  panel.className = "rr-panel";
  panel.hidden = true;
  panel.setAttribute("role", "dialog");
  panel.setAttribute("aria-label", KO ? askLabel : "Ask ro");
  panel.innerHTML =
    '<p class="rr-say" aria-hidden="true"></p><p class="rr-sr" aria-live="polite"></p>' +
    '<div class="rr-chips"></div><div class="rr-links"></div>' +
    '<form class="rr-ask" autocomplete="off"><label class="rr-sr" for="rr-q">' + askLabel + '</label>' +
    '<input id="rr-q" name="q" type="text" maxlength="120" placeholder="' + askLabel + '" enterkeyhint="send">' +
    '<button type="submit" aria-label="' + (KO ? "물어보기" : "Ask") + '">↵</button></form>' +
    '<div class="rr-foot"><button type="button" data-rr="rest"></button><span>⌥R · esc</span></div>';
  const sayEl = $(".rr-say", panel), liveEl = $(".rr-sr", panel), chipsEl = $(".rr-chips", panel), linksEl = $(".rr-links", panel);
  const form = $("form", panel), input = $("input", panel), restBtn = $('[data-rr="rest"]', panel);
  root$.append(ro, murmur, panel);

  /* ---------- state ---------- */
  let W = 64, H = 56, vw = 1280, vh = 800;
  const FLOOR = 10;
  // 좁은 안내 페이지에서는 본문과 링크를 가리지 않도록 상단 로고 자리에 앉는다.
  const logo = KO && $(".top .brand .ro-mark");
  const inHeader = () => logo && vw <= 700;
  const saved = store.get();
  let rest = !!saved.rest;
  let st = "idle";                      // idle | walk | crouch | hop | fall | drag
  let perch = { kind: "floor" }, tt = 0.85;
  let x = 0, y = 0, s = 1, vy = 0;
  let timer = 2.5, walkTo = 0, walkSpeed = 70, dir = 1, phase = 0, sq = 0, sqv = 0, sqT = 0, hp = null;
  let wv = 0, px = 0, py = 0, vxs = 0, vys = 0, tilt = 0, dragTX = 0, dragTY = 0, plx = null, ply = null;
  const spr = { hx: [0, 0], hy: [0, 0], bx: [0, 0], by: [0, 0], sx: [0, 0] };   // follow-through: [position, velocity]
  let ambient = "calm", temp = null, tempUntil = 0;
  let lookX = 0.35, lookY = 0, lookTX = 0.35, lookTY = 0, lookTimer = 2;
  let blink = 0, blinkTimer = 3;
  let asleep = false, lastActive = 0, open = false, hovering = false;
  let ptr = { x: -999, y: -999, t: -99 };
  let now = 0, last = 0, raf = 0, murmurTill = 0, lastMurmur = -99;
  let petMeter = 0, petting = false, petHold = false, petT = 0, petStep = 0, holdT = 0, lastSX = null, petEnd = 0;
  let stageHover = false, overStage = false, drag = null, homeEl = null, stage = null, away = false, pendingOpen = false;
  const cur = { ...base };
  let moving = false;

  let drawnW = 0;                        // the width ro is actually laid out at (W × s), see render()
  const measure = () => {
    vw = root.clientWidth; vh = innerHeight;
    ro.style.width = ""; drawnW = 0;     // read the base size from CSS, not the enlarged one
    W = ro.offsetWidth || 64; H = ro.offsetHeight || 56;
  };

  /* ---------- surfaces ---------- */
  function surf(p, t) {
    if (inHeader()) {
      const r = logo.getBoundingClientRect();
      return { x: r.left + r.width / 2, y: r.top + r.height / 2 + H * (PIVOT_Y - 0.5), s: 1, ok: true, w: 0 };
    }
    if (p.kind === "floor") return { x: t * vw, y: vh - FLOOR, s: 1, ok: true, w: vw };
    const r = p.el.getBoundingClientRect();
    if (p.kind === "home") return { x: r.left + r.width / 2, y: r.bottom, s: r.width / (ART * W), ok: r.width > 0 && r.bottom > H * 0.6 && r.top < vh - 40, w: r.width };
    return { x: r.left + t * r.width, y: r.top, s: 1, ok: p.el.isConnected && r.width > 0 && r.top > H + 22 && r.top < vh - 18, w: r.width };
  }
  const PERCH_SEL = "main h2, .card, .price, .table-card, .demo-stage, .term, .hero-stage, footer.foot";
  function candidates(skip) {
    const out = [];
    doc.querySelectorAll(PERCH_SEL).forEach((el) => {
      if ((skip && perch.el === el) || el === stage) return;
      const r = el.getBoundingClientRect();
      if (r.width < 90 || r.top <= H + 22 || r.top >= vh - 18 || r.left > vw - 60 || r.right < 60) return;
      out.push({ p: { kind: "el", el }, r });
    });
    return out;
  }
  const pickT = (el) => (el.matches("h2") ? rand(0.04, 0.96) : el.matches(".card, .price, .table-card") ? rand(0.55, 0.92) : rand(0.12, 0.88));
  const inStage = (cx, cy) => { if (!stage) return false; const r = stage.getBoundingClientRect(); return cx > r.left && cx < r.right && cy > r.top && cy < r.bottom; };
  const floorT = () => clamp(x / vw, 0.04, 0.96);

  /* ---------- petting ---------- */
  function startPet(hold) { petting = true; petHold = !!hold; petT = 0; petStep = 0; wake(false); kick(); }
  function endPet() { petting = false; petHold = false; petMeter = 0; emote("relief", 1300); }
  function petFor(ms) { startPet(true); petEnd = now + ms / 1000; }

  /* ---------- feelings ---------- */
  function emote(name, ms) { temp = name; tempUntil = now + ms / 1000; kick(); }
  const feeling = () => (petting ? "relief" : open && !temp ? (input.value ? "focus" : ambient) : temp && now < tempUntil ? temp : asleep ? "sleep" : ambient);

  /* ---------- movement ---------- */
  function hop(dest, destT, then, quiet) {
    if (reduced) { const f = surf(dest, destT); x = f.x; y = f.y; s = f.s; hp = { then }; land(dest, destT, false); sq = 0; kick(); return; }
    st = "crouch"; wv = 0; timer = quiet ? 0.05 : 0.18; hp = { dest, t: destT, then }; kick();
  }
  function startHop() {
    const f = surf(hp.dest, hp.t);
    const dist = Math.hypot(f.x - x, f.y - y);
    hp.from = { x, y, s }; hp.t0 = now; hp.dur = clamp(0.46 + dist / 1250, 0.5, 1.1); hp.arc = clamp(30 + dist * 0.15, 30, 140);
    dir = f.x >= x ? 1 : -1; st = "hop";
    emote("find", hp.dur * 1000 + 150);
  }
  function land(dest, destT, hard) {
    perch = dest; tt = destT; st = "idle"; timer = rand(2.2, 5); sq = hard ? 1 : 0.7; sqv = 0; vy = 0; wv = 0;
    if (perch.kind === "home") { away = false; stage && stage.classList.remove("is-away"); emote("relief", 1600); }
    const cb = hp && hp.then; hp = null; if (cb) cb();
    if (pendingOpen && perch.kind !== "home") { pendingOpen = false; openPanel(); }
  }
  function walkTo_(target, speed) { walkTo = clamp(target, -0.2, 1.2); walkSpeed = speed || 70; st = "walk"; kick(); }
  function fallToFloor() { perch = { kind: "floor" }; tt = clamp(x / vw, 0.04, 0.96); st = "fall"; vy = 0; }
  function leaveHome() {
    if (perch.kind !== "home" && !(st === "hop" && hp && hp.dest.kind === "home")) return;
    const c = candidates(true);
    const pick = c.length ? c[Math.floor(rand(0, Math.min(c.length, 4)))] : null;
    away = true; stage && stage.classList.add("is-away");
    if (pick) hop(pick.p, pickT(pick.p.el)); else hop({ kind: "floor" }, rand(0.3, 0.8));
  }
  function goHome() {
    if (!homeEl) return false;
    const r = homeEl.getBoundingClientRect();
    const go = () => hop({ kind: "home", el: homeEl }, 0.5);
    if (r.top < 40 || r.bottom > vh - 20) {
      scrollToEl(stage || homeEl, 0.45); setTimeout(go, reduced ? 0 : 650);
    } else go();
    return true;
  }
  function scrollToEl(el, at) {
    const r = el.getBoundingClientRect();
    scrollBy({ top: r.top - vh * (at || 0.4), behavior: reduced ? "auto" : "smooth" });
  }

  function think() {
    if (rest || reduced || open || hovering || asleep || st !== "idle" || drag || inHeader()) return;
    timer = rand(2.4, 6);
    const r = Math.random(), c = candidates(true);
    const f = surf(perch, tt);
    if (r < 0.42 && f.w > 200) {
      const span = perch.kind === "floor" ? 0.3 : 0.5;
      let to = tt + rand(-span, span);
      if (Math.abs(to - tt) * f.w < 80) to = tt + (Math.random() < 0.5 ? -1 : 1) * 80 / f.w;
      walkTo_(clamp(to, 0.05, 0.95), rand(55, 90));
    } else if (r < 0.88 && (c.length || perch.kind !== "floor")) {
      if (perch.kind !== "floor" && (!c.length || Math.random() < 0.25)) hop({ kind: "floor" }, rand(0.1, 0.9));
      else {
        c.sort((a, b) => Math.hypot(a.r.left - x, a.r.top - y) - Math.hypot(b.r.left - x, b.r.top - y));
        const pick = c[Math.floor(rand(0, Math.min(c.length, 5)))];
        hop(pick.p, pickT(pick.p.el));
      }
    } else { lookTX = rand(-0.9, 1); lookTY = rand(-0.5, 0.4); }
  }

  /* ---------- per frame ---------- */
  function update(dt) {
    if (st !== "hop") sqT = st === "crouch" ? 0.85 : petting && !reduced ? 0.12 + 0.1 * Math.sin(now * 13) : 0;
    for (let n = Math.max(1, Math.ceil(dt / 0.008)), h = dt / n; n--;) { sqv += ((sqT - sq) * 300 - sqv * 17) * h; sq += sqv * h; }   // a little overshoot when it lands
    if (st === "idle" || st === "walk") {
      if (st === "walk") {
        // speed ramps up and eases off before the stop, so it never starts or halts on a dime
        const w0 = Math.max(surf(perch, tt).w, 1), remain = (walkTo - tt) * w0;
        dir = remain >= 0 ? 1 : -1;
        const want = dir * Math.min(walkSpeed, Math.sqrt(2 * 240 * Math.abs(remain)) + 6);
        wv += clamp(want - wv, -480 * dt, 480 * dt);
        phase += Math.abs(wv) * dt * 0.105;
        tt += (wv * dt) / w0;
        if (Math.abs(walkTo - tt) * w0 < 1.5 && Math.abs(wv) < 16) { tt = walkTo; wv = 0; st = "idle"; timer = rand(2, 5); }
      } else wv = 0;
      const f = surf(perch, tt);
      if (!f.ok) { fallToFloor(); }
      else {
        x = f.x; y = f.y; s += (f.s - s) * (1 - Math.exp(-dt * 12)); if (Math.abs(s - f.s) < 0.002) s = f.s;
        if (st === "idle") {
          timer -= dt;
          if (hovering || open || (perch.kind === "home" && stageHover)) timer = Math.max(timer, 2);   // while you look at it at home, it stays
          if (timer <= 0) { if (perch.kind === "home" && !away && !rest && !reduced) leaveHome(); else think(); }
        }
      }
    }
    if (st === "crouch") {
      sq = Math.max(sq, 0.85); timer -= dt;
      if (timer <= 0) startHop();
    }
    if (st === "hop") {
      const u = clamp((now - hp.t0) / hp.dur, 0, 1), f = surf(hp.dest, hp.t);
      if (!f.ok && hp.dest.kind === "el") { hp.dest = { kind: "floor" }; hp.t = clamp(x / vw, 0.05, 0.95); }
      const e = ease(u), ex = e * 0.6 + u * 0.4;          // sideways keeps most of its speed; height and size ease
      x = lerp(hp.from.x, f.x, ex); y = lerp(hp.from.y, f.y, e) - hp.arc * 4 * u * (1 - u); s = lerp(hp.from.s, f.s, e);
      sqT = -0.5 * Math.sin(Math.PI * u);
      if (u >= 1) land(hp.dest, hp.t, false);
    }
    if (st === "fall") {
      vy += 2600 * dt; y += vy * dt; s += (1 - s) * (1 - Math.exp(-dt * 8));
      const f = surf(perch, tt);
      if (!f.ok) { perch = { kind: "floor" }; tt = clamp(x / vw, 0.04, 0.96); }
      else {
        x += (f.x - x) * (1 - Math.exp(-dt * 14));
        if (y >= f.y) { y = f.y; land(perch, tt, true); const k = perch.kind; if (k !== "home") murmurSay(k === "floor" ? "thanks." : "good view."); }
      }
    }
    if (st === "drag") {
      s += ((overStage ? Math.min(2.6, surf({ kind: "home", el: homeEl }, 0.5).s) : 1) - s) * (1 - Math.exp(-dt * 9));   // over its home it starts to grow
      const kd = 1 - Math.exp(-dt * 22);                  // it hangs from the pointer on a short elastic, not glued to it
      x += (dragTX - x) * kd; y += (dragTY - y) * kd;
    }
    // how fast ro itself is moving (not the page under it): drives lean and follow-through
    if (st === "walk" || st === "hop" || st === "fall" || st === "drag") {
      const kv = 1 - Math.exp(-dt * 18);
      vxs += (clamp((x - px) / Math.max(dt, 0.001), -1400, 1400) - vxs) * kv;
      vys += (clamp((y - py) / Math.max(dt, 0.001), -1800, 1800) - vys) * kv;
    } else { const kv = 1 - Math.exp(-dt * 10); vxs -= vxs * kv; vys -= vys * kv; }
    px = x; py = y;
    const tiltT = petting ? clamp((ptr.x - x) / 9, -7, 7) : clamp(vxs / 38, -13, 13) * (st === "drag" ? -1 : 1);
    tilt += (tiltT - tilt) * (1 - Math.exp(-dt * 11));

    // petting: moving the pointer back and forth over ro (or holding a finger on it) is a stroke
    petMeter = Math.max(0, petMeter - dt * 170);
    if (!petting && petMeter > 150 && st === "idle" && !drag) startPet();
    if (petting) {
      petT += dt;
      if (petHold ? now > petEnd && !drag : petMeter < 25) endPet();
      else if (petStep < 1 && petT > 0.25) { petStep = 1; lastMurmur = -99; murmurSay("mm."); }
      else if (petStep < 2 && petT > 3.5) { petStep = 2; lastMurmur = -99; murmurSay("ro.", 2200); }
      else if (petStep < 3 && petT > 8) { petStep = 3; lastMurmur = -99; murmurSay("that\u2019s nice.", 2400); }
    }
    // eyes
    const centered = st === "walk" || st === "hop";
    if (centered) { lookTX = dir * 0.9; lookTY = st === "hop" ? -0.3 : 0; }
    else if (!reduced && now - ptr.t < 4 && !asleep) {
      const cx = x, cy = y - H * s * 0.72;
      lookTX = clamp((ptr.x - cx) / 240, -1, 1); lookTY = clamp((ptr.y - cy) / 240, -1, 1);
    } else if (!reduced) {
      lookTimer -= dt;
      if (lookTimer <= 0 && st === "idle" && !asleep) { lookTimer = rand(2.5, 5); if (Math.random() < 0.4) { lookTX = rand(-0.5, 1); lookTY = rand(-0.4, 0.3); } }
    }
    const k = 1 - Math.exp(-dt * 9);
    lookX += (lookTX - lookX) * k; lookY += (lookTY - lookY) * k;
    blinkTimer -= dt;
    if (blinkTimer <= 0 && !reduced) { blink = 1; blinkTimer = rand(2.8, 6.5); }
    blink = Math.max(0, blink - dt * 7);
    if (asleep && !reduced && Math.random() < 0.0) blink = 0;
  }

  function render(dt) {
    // expression: ease every number toward its target
    const tgt = X[feeling()] || base, kk = 1 - Math.exp(-dt * 16);
    moving = false;
    for (const key in tgt) { const d = tgt[key] - cur[key]; if (Math.abs(d) > 0.01) { cur[key] += reduced ? d : d * kk; moving = true; } else cur[key] = tgt[key]; }
    // body language
    const t = now, walking = st === "walk", dragging = st === "drag";
    const wk = walking ? clamp(Math.abs(wv) / 55, 0, 1) : 0;           // steps grow with speed
    const bob = (o, a) => (walking ? -Math.abs(Math.sin(phase - o)) * a * wk : 0);
    const tg = (kx, ky, g, gy) => { for (let n = Math.max(1, Math.ceil(dt / 0.008)), h = dt / n; n--;) {
      spr[kx][1] += ((clamp(-vxs * g, -9, 9) - spr[kx][0]) * 230 - spr[kx][1] * 15) * h; spr[kx][0] += spr[kx][1] * h;
      if (ky) { spr[ky][1] += ((clamp(-vys * gy, -7, 7) - spr[ky][0]) * 230 - spr[ky][1] * 15) * h; spr[ky][0] += spr[ky][1] * h; } } };
    if (dt > 0) { tg("hx", "hy", 0.0155, 0.007); tg("bx", "by", 0.009, 0.004); tg("sx", null, 0.0035, 0); }
    const breath = Math.sin(t * (asleep ? 1.1 : 1.7)) * (asleep ? 1.6 : 0.7);
    let hdx = dir * 1.6 * wk + spr.hx[0], bdx = dir * 0.8 * wk + spr.bx[0], sdx = spr.sx[0];
    let hdy = bob(0, 4) + (reduced ? 0 : breath) + spr.hy[0], bdy = bob(0.55, 3) + (reduced ? 0 : breath * 0.5) + spr.by[0], sdy = bob(1.1, 1.6);
    if (dragging) { hdx += Math.sin(t * 7 + 2) * 1.6; bdx += Math.sin(t * 7 + 1) * 2.2; sdx += Math.sin(t * 7) * 1.6; }
    gHead.setAttribute("transform", `translate(${hdx.toFixed(2)} ${hdy.toFixed(2)})`);
    gBody.setAttribute("transform", `translate(${bdx.toFixed(2)} ${bdy.toFixed(2)})`);
    gBase.setAttribute("transform", `translate(${sdx.toFixed(2)} ${sdy.toFixed(2)})`);
    rHead.setAttribute("transform", `translate(${cur.hx.toFixed(2)} ${cur.hy.toFixed(2)}) rotate(${cur.hr.toFixed(2)})`);
    rBody.setAttribute("x", cur.bx.toFixed(2)); rBody.setAttribute("y", cur.by.toFixed(2)); rBody.setAttribute("width", cur.bw.toFixed(2));
    rBase.setAttribute("width", cur.sw.toFixed(2));
    const bl = 1 - 0.92 * blink;
    for (const [e, n] of [[e1, "e1"], [e2, "e2"]]) {
      const h = cur[n + "h"] * bl, cy = cur[n + "y"] + (cur[n + "h"] - h) / 2;
      e.setAttribute("x", cur[n + "x"].toFixed(2)); e.setAttribute("y", cy.toFixed(2));
      e.setAttribute("width", cur[n + "w"].toFixed(2)); e.setAttribute("height", h.toFixed(2));
      e.setAttribute("rx", Math.min(cur[n + "r"], h / 2, cur[n + "w"] / 2).toFixed(2)); e.setAttribute("ry", Math.min(cur[n + "r"], h / 2, cur[n + "w"] / 2).toFixed(2));
    }
    gRect.setAttribute("opacity", cur.ra.toFixed(2)); gArc.setAttribute("opacity", cur.aa.toFixed(2)); gSulk.setAttribute("opacity", cur.sa.toFixed(2));
    gEyes.setAttribute("transform", `translate(${(lookX * 5.5).toFixed(2)} ${(lookY * 3).toFixed(2)})`);
    // placement
    // Grow by laying ro out bigger, not with scale(): a scaled layer is a stretched 64px picture and looks blurry
    // in the hero box (s≈6). At its real size the SVG is drawn sharp.
    const dw = Math.round(W * s * 2) / 2;
    if (dw !== drawnW) { ro.style.width = dw + "px"; drawnW = dw; }
    const k = dw / W, ox = PIVOT_X * W * k, oy = PIVOT_Y * H * k;
    ro.style.transform = `translate(${(x - ox).toFixed(1)}px, ${(y - oy).toFixed(1)}px)`;
    fig.style.transform = `skewX(${(-tilt).toFixed(2)}deg) scale(${(1 + 0.1 * sq).toFixed(3)}, ${(1 - 0.12 * sq).toFixed(3)})`;
    ro.classList.toggle("is-drag", dragging);
    // bubble and murmur follow ro
    const roH = H * s * PIVOT_Y;
    if (open) {
      const bw = panel.offsetWidth, bh = panel.offsetHeight;
      let top = y - roH - bh - 12, side = "above";
      if (top < 8) { top = y + 14; side = "below"; if (top + bh > vh - 8) top = Math.max(8, vh - 8 - bh); }
      const left = clamp(x - bw / 2, 8, Math.max(8, vw - bw - 8));
      if (plx === null || reduced) { plx = left; ply = top; }
      else { const kp = 1 - Math.exp(-dt * 16); plx += (left - plx) * kp; ply += (top - ply) * kp; }   // the bubble glides after ro
      panel.style.transform = `translate(${plx.toFixed(1)}px, ${ply.toFixed(1)}px)`;
      panel.dataset.side = side;
      panel.style.setProperty("--tail", clamp(x - plx, 24, bw - 24).toFixed(1) + "px");
    }
    const mon = (asleep && !open) || now < murmurTill;
    murmur.classList.toggle("is-on", mon && !open);
    if (mon && !open) {
      const mw = murmur.offsetWidth;
      murmur.style.transform = `translate(${clamp(x - mw / 2, 8, vw - mw - 8).toFixed(1)}px, ${(inHeader() ? y + 10 : Math.max(6, y - roH - 34)).toFixed(1)}px)`;
    }
  }

  function frame(ts) {
    raf = 0;
    const dt = clamp((ts - last) / 1000, 0, 0.05); last = ts; now = ts / 1000;
    measure();
    if (!asleep && !open && !rest && !reduced && st === "idle" && now - lastActive > 50) { asleep = true; murmur.textContent = "z z z"; }
    update(dt); render(dt);
    const settled = (rest || reduced) && st === "idle" && !moving && !open && Math.abs(sq) < 0.01 && Math.abs(sqv) < 0.05 && Math.abs(tilt) < 0.05 && now >= murmurTill && !hovering && now >= tempUntil;
    if (!doc.hidden && !settled) raf = requestAnimationFrame(frame);
  }
  function kick() { if (!raf && !doc.hidden) { last = performance.now(); raf = requestAnimationFrame(frame); } }

  /* ---------- murmurs (reactions only) ---------- */
  const koMurmurs = {
    "thanks.": "고마워요.", "good view.": "잘 보여요.", "mm.": "음.", "ro.": "저예요.", "that’s nice.": "좋아요.",
    "oh. hi.": "아, 오셨네요.", "oh.": "오.", "home.": "다 왔어요.", "hi.": "안녕하세요!", "mm?": "네?", "whoa.": "우와.",
  };
  function murmurSay(text, ms) {
    if (open || now - lastMurmur < 0.8) return;
    lastMurmur = now; murmur.textContent = KO ? (koMurmurs[text] || text) : text; murmurTill = now + (ms || 1700) / 1000; kick();
  }
  function wake(msg) {
    lastActive = now;
    if (asleep) { asleep = false; emote("find", 700); if (msg !== false) murmurSay("oh. hi."); }
  }

  /* ---------- talking ---------- */
  const GITHUB = "https://github.com/rhochoi/ro-pet/releases";
  const L = (label, href) => ({ label, href });
  const koTopics = ["환불받고 싶어", "내 정보도 보내?", "얼마야?", "이미 샀어"];
  const INTENTS = KO ? [
    { re: /환불|구매 취소|결제 취소|refund|money back/, say: "결제 후 14일 안에 신청하면 전액 돌려드려요. Polar 고객 포털과 이메일 중 편한 쪽을 골라 주세요.", links: [L("환불 신청 방법", "refund/")] },
    { re: /쿠키|추적|방문 기록|cookie|track/, say: "이 사이트는 쿠키를 쓰지 않아요. 방문 횟수는 하루 합계만 남겨요. 메모에 쓴 글은 보내지 않아요.", links: [L("웹사이트에 남는 정보", "privacy/#site")] },
    { re: /개인|동의|철회|보내|전송|기록|수집|privacy|data/, say: "메모는 내 Mac에만 남아요. 답변과 앱 사용 횟수는 동의할 때만 보내요. ‘설정 → ro가 보내는 것’에서 언제든 끌 수 있어요.", links: [L("동의와 철회 방법", "privacy/#consent"), L("보내는 정보", "privacy/#sharing")] },
    { re: /등록|구매한|이미 샀|결제했|복원|다른 맥|맥을 바|새 맥|기기|몇 대|몇대|이메일|email|order|devices/, say: "앱에서 결제했다면 따로 등록할 필요가 없어요. 웹에서 샀거나 Mac을 바꿨다면 ‘데려가기…’ → ‘이미 샀어’를 누르고 결제할 때 쓴 이메일 주소를 입력해 주세요.", links: [L("구매한 ro 사용하기", "thanks/")] },
    { re: /약관|얼마|가격|비용|결제|구매|구독|유료|price|cost|how much|buy|pay|terms|pro\b/, say: "20일 동안 무료로 써 보세요. $9.99로 한 번 구매하면 내 Mac 5대까지 쓸 수 있어요. 지역에 따라 세금이 더 붙을 수 있어요.", links: [L("이용약관", "terms/")], chips: ["체험이 끝나면?", "환불받고 싶어"] },
    { re: /무료|체험|잠기|제한|20일|21일|trial|free/, say: "20일이 지나도 자동으로 결제하지 않아요. 21일째부터 메모 쓰기와 꾸미기 등이 잠겨요. 써 둔 메모는 계속 읽고 복사할 수 있어요.", links: [L("날짜별 안내", "docs/#home")] },
    { re: /설치|다운로드|받기|맥|인텔|윈도|mac|intel|windows|download|install/, say: "macOS 13 이상을 설치한 Apple Silicon Mac에서 쓸 수 있어요.", links: [L("설치 방법", "docs/#install")] },
    { re: /오프라인|인터넷|offline|wi-?fi/, say: "인터넷 없이도 메모할 수 있어요. 새 버전과 구매 내역을 확인하거나 답변, 사용 기록, 기능 제안을 보낼 때는 인터넷이 필요해요.", links: [L("개인정보 처리방침", "privacy/")] },
    { re: /문의|고객|오류|문제|연락|도움|help|support|contact/, say: "support@getropet.com으로 어떤 점이 불편했는지 알려 주세요.", links: [L("문의처", "privacy/#contact")] },
    { re: /옷장|코스튬|옷 입|모자|목도리|루돌프|wardrobe|costume/, say: "Mac에서 저를 우클릭하고 ‘옷장…’을 열어 보세요. 산타 모자와 목도리, 루돌프 옷이 있어요.", links: [L("꾸미는 법", "docs/#controls")] },
    { re: /메모|사용법|기능|뭐 해|뭐야|누구|^ro$|note|feature|what can|what are/, say: "Mac에서 저를 톡 누르면 메모장이 열려요. 설정을 바꾸고 싶을 땐 우클릭해 보세요.", links: [L("사용법", "docs/")] },
    { re: /업데이트|새 버전|release|github/, links: [L("업데이트 소식(영어)", GITHUB)], say: "새 버전 소식은 GitHub에서 볼 수 있어요." },
    { re: /쓰다듬|쓰담|pet you/, act: "pet", say: "마우스로 살살 쓰다듬어 주세요. 휴대폰이라면 꾹 눌러 보세요." },
    { re: /쉬어|가만히|멈춰|그만|rest|stop/, act: "rest", say: "여기서 쉴게요." },
    { re: /일어나|깨워|걸어|wake|walk/, act: "wake", say: "다시 걸을게요." },
    { re: /처음|홈|home/, links: [L("홈으로", "")], say: "홈에서 저를 눌러 보세요. 메모장이 열려요." },
    { re: /뛰어|점프|춤|jump|dance/, act: "hop", say: "폴짝!" },
    { re: /잘 가|닫아|bye/, act: "close", say: "또 봐요." },
    { re: /안녕|반가|고마|귀여|hello|hi|thank/, say: "반가워요! 뭐가 궁금하세요?", chips: koTopics },
  ] : [
    { re: /can i (pet|pat|stroke|hug|cuddle)|\b(pet|pat|stroke|cuddle|hug|scratch) (you|ro|me)\b/, act: "pet", x: "relief", say: "Yes. Gently. Move your cursor back and forth over me, or hold a finger on me.", chips: ["What are you?", "How much are you?"] },
    { re: /what can i do|how do i (use|play)|interact|play with (you|ro)|\btricks?\b/, x: "find", say: "Poke me to ask a question. Pick me up and put me down somewhere nice. Pet me, if you're gentle. Or just read; I'll keep walking.", chips: ["Can I pet you?", "What are you?"] },
    { re: /costume|santa|scarf|rudolph|\bhat\b|wardrobe|dress|outfit/, x: "find",
      say: "Right-click me on your Mac and choose Wardrobe…. The Santa hat, the scarf and Rudolph all come with me.", chips: ["Can I get a refund?", "How much are you?"] },
    { re: /price|pricing|cost|how much|\$|\bpay\b|\bbuy|cheap|\bfree\b/, x: "relief",
      say: "Free for 20 days, then $9.99, paid once, plus tax where it applies. The costumes come with me.", links: [L("Read the terms", "terms/")], chips: ["Do you have costumes?", "Can I get a refund?"] },
    { re: /feature|what can (you|ro)|what does it/, x: "find", go: L("See how I work", "docs/"),
      say: "I wander your desktop, stop when you type, and look up when you open an app. If you allow it, I say a few short lines a day.", chips: ["How much are you?", "Is my data safe?"] },
    { re: /download|install|get (it|ro)|where.*(get|grab)|try (it|ro)|app store/, x: "find", at: { home: ".hero-actions .btn" }, go: L("Go to the download", ""),
      say: "It's the button on the front page. No account, no card. I'm a Mac app: Apple Silicon, macOS 13 or later, notarized by Apple, and I update myself.", chips: ["Does it run on Intel?", "Is my data safe?"] },
    { re: /intel|windows|linux|iphone|android|requirement|macos|apple silicon|\bm[1-4]\b|which mac/, x: "sulk", at: { home: ".hero-actions + p" }, go: L("Back to the front page", ""),
      say: "Apple Silicon Macs with macOS 13 or later. No Intel, no Windows. I'm sorry.", chips: ["Where do I download?"] },
    { re: /offline|wi-?fi|without internet/, x: "relief", links: [L("Read the privacy page", "privacy/")],
      say: "Yes. I live on your Mac. I go online to check for updates, to check your purchase when you take me home, and to send your answers and daily counts if you said I may.", chips: ["Is my data safe?"] },
    { re: /privacy|private|safe|secure|data|track|cookie|analytic|spy|upload|cloud|internet|network|local|secret/, x: "relief", links: [L("Read the privacy page", "privacy/")],
      say: "Your files stay on your Mac. I never see what you type or what is on your screen. This site counts visits and actions without cookies. It remembers my position and rest setting until you close the tab.", chips: ["Does it work offline?", "What can you do?"] },
    { re: /\btrial\b|\b20 days\b|\block(ed|s)?\b/, x: "uneasy", links: [L("Read the terms", "terms/")],
      say: "Everything is free for 20 days. From day 8 I ask you to take me home. After day 20 your note goes read-only until you do.", chips: ["How much are you?", "Can I get a refund?"] },
    { re: /refund|cancel|money back|unsubscribe|guarantee/, x: "relief", links: [L("Refund policy", "refund/")],
      say: "Yes, a full refund within 14 days of paying.", chips: ["How much are you?"] },
    { re: /how many (macs|devices|computers)|multiple macs|devices|share/, x: "relief", links: [L("Read the terms", "terms/")],
      say: "Up to 5 of your own Macs. On each one, choose I already bought ro and type the email you used.", chips: ["Do you have costumes?"] },
    { re: /support|contact|help|email|bug|broken|didn'?t (turn on|show up|arrive)|not working|order|invoice/, x: "uneasy",
      say: "If you paid and I'm still asking, choose I already bought ro and type the email you used. Still nothing? Write to support@getropet.com.", links: [L("Open the customer portal", "https://polar.sh/robot/portal")], chips: ["Can I get a refund?"] },
    { re: /who (made|built|created)|team|company|author|github|open source|release notes?|changelog/, x: "calm", links: [L("Release notes", GITHUB)],
      say: "Release notes live on GitHub.", chips: ["What are you?"] },
    { re: /\brest\b|sleep|shh+|shush|quiet|stay (here|put|still)|go away|leave me|calm down|settle|enough|freeze|be still|stop/, act: "rest", x: "sulk",
      say: "Okay. I'll sit still. Click me when you want me." },
    { re: /\b(wake|walk|wander|roam|move|come out|run around|explore|unrest|play outside)\b/, act: "wake", x: "find", say: "Back on my feet." },
    { re: /\bhome\b|go back|where do you live|house|your place/, act: "home", x: "relief", say: PAGE === "home" ? "Home is the big card at the top. It's nice there. I like to go out." : "Home is on the front page. I'll walk there if you click.", go: PAGE === "home" ? null : L("Walk me home", "") },
    { re: /dance|jump|hop|play|trick|flip|spin|wave|show me something|do something/, act: "hop", x: "find", say: "Once. I'm not a toy." },
    { re: /thank|thx|\bty\b|cheers|great|nice|cool|love|cute|awesome|good (boy|girl|ro)|best/, x: "relief", say: "Anytime. Quietly.", chips: ["What are you?", "How much are you?"] },
    { re: /^(hi|hello|hey|yo|hiya|howdy|sup)\b|good (morning|evening|afternoon)/, x: "relief", say: "Hi. I won't bother you. I'm just taking a walk. Ask me something if you like.", chips: ["What are you?", "How much are you?", "Is my data safe?"] },
    { re: /\b(bye|goodbye|see ya|see you|later|cya)\b/, act: "close", x: "relief", say: "Bye. I'll be around." },
    { re: /what (are|is) (you|ro|this)|who (are|is) (you|ro)|about (you|ro)|^ro\??$|tell me about|what do you do|what does ro do/, x: "relief", at: { home: "@home" }, go: L("Meet me on the front page", ""),
      say: "I'm ro. I live on your Mac, wander your desktop, notice what you're doing, and keep quiet. Right now I'm doing the same thing on this page.", chips: ["How much are you?", "What can you do?"] },
    { re: /[ㄱ-힝]/, x: "relief", say: "한국어 페이지로 가면 제가 한국어로 답해요.", links: [L("한국어로 보기", $('a[hreflang="ko"]')?.href || "ko/")] },
  ];
  const FALLBACK = KO ? { say: "그건 아직 잘 모르겠어요. 아래 내용은 바로 알려 드릴 수 있어요.", chips: koTopics } : { x: "sulk", say: "I only know what's written on this site, and I'd rather not guess. Try asking about the price, privacy, or the download.", chips: ["How much are you?", "Is my data safe?", "Where do I download?"] };
  const FIRST = KO ? { say: "ro에 대해 뭐가 궁금하세요?", chips: koTopics } : { say: "Ask me about this site. I only know what's written here.", chips: ["What are you?", "How much are you?", "Is my data safe?", "Can I pet you?"] };

  let typing = 0;
  function say(res) {
    clearInterval(typing);
    const text = (res.say || "").replace(/’(?=[가-힣])/g, "’\u2060");
    liveEl.textContent = text; chipsEl.textContent = ""; linksEl.textContent = ""; sayEl.textContent = "";
    const finish = () => {
      sayEl.textContent = text;
      (res.chips || []).forEach((c) => { const b = doc.createElement("button"); b.type = "button"; b.className = "rr-chip"; b.textContent = c; chipsEl.append(b); });
      (res.links || []).forEach((l) => { const a = doc.createElement("a"); a.href = BASE + l.href; a.textContent = l.label + (/^https:/.test(l.href) ? " ↗" : " →"); if (/^https:/.test(l.href)) { a.href = l.href; a.rel = "noopener"; } linksEl.append(a); });
    };
    if (reduced || !text) return finish();
    let i = 0;
    typing = setInterval(() => { i += 2; sayEl.textContent = text.slice(0, i); if (i >= text.length) { clearInterval(typing); finish(); } }, 16);
  }

  function respond(q) {
    const norm = q.toLowerCase().replace(/[^\p{L}\p{N}\s\/$⌥\-']/gu, " ").replace(/\s+/g, " ").trim();
    const it = INTENTS.find((i) => i.re.test(norm)) || FALLBACK;
    const res = { say: it.say, chips: it.chips, links: [...(it.links || [])] };
    const sel = it.at && it.at[PAGE];
    const target = sel === "@home" ? homeEl : sel && $(sel);
    if (it.go && !target) res.links.unshift(it.go);
    emote(it.x || "relief", 2200);
    say(res);
    if (target) showEl(sel);
    if (it.act === "rest") setRest(true);
    if (it.act === "wake") setRest(false);
    if (it.act === "home") { if (homeEl) { closePanelSoon(); goHome(); } }
    if (it.act === "hop") { if (!reduced && st === "idle") { hop(perch, tt, null, true); } }
    if (it.act === "close") closePanelSoon(1100);
    if (it.act === "pet") petFor(3000);
  }

  function showEl(sel) {
    if (sel === "@home") { closePanelSoon(1800); return goHome(); }
    const el = $(sel);
    if (!el) return;
    const r = el.getBoundingClientRect();
    const need = r.top < H + 90 || r.top > vh * 0.62;
    if (need) scrollToEl(el, 0.46);
    setTimeout(() => {
      if (st === "drag") return;
      hop({ kind: "el", el }, el.matches("h2, .btn") ? 0.5 : 0.8);
    }, need && !reduced ? 650 : 0);
  }

  let closeT = 0;
  function closePanelSoon(ms) { clearTimeout(closeT); closeT = setTimeout(closePanel, ms || 1400); }

  function openPanel() {
    if (open) { input.focus(); return; }
    if (s > 1.6) { pendingOpen = true; leaveHome(); return; }      // from the big hero card, step out first
    open = true; plx = null; panel.hidden = false; body.setAttribute("aria-expanded", "true");
    wake(false); clearTimeout(closeT);
    if (!sayEl.textContent && !liveEl.textContent) say(FIRST);
    emote("find", 900);
    input.focus({ preventScroll: true }); kick();
  }
  function closePanel() {
    if (!open) return;
    open = false; panel.hidden = true; body.setAttribute("aria-expanded", "false");
    if (panel.contains(doc.activeElement)) body.focus({ preventScroll: true });
    timer = Math.max(timer, 3); kick();
  }
  const toggle = () => (open ? closePanel() : openPanel());

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const q = input.value.trim(); if (!q) return;
    input.value = ""; clearTimeout(closeT);
    emote("record", 420);
    setTimeout(() => respond(q), reduced ? 0 : 380);
  });
  input.addEventListener("input", () => kick());
  chipsEl.addEventListener("click", (e) => { const b = e.target.closest(".rr-chip"); if (b) { input.value = ""; emote("record", 420); setTimeout(() => respond(b.textContent), reduced ? 0 : 380); } });
  linksEl.addEventListener("click", (e) => {
    const a = e.target.closest("a");
    if (!a || e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || a.origin !== location.origin) return;
    e.preventDefault(); leaveTo(a.href);
  });
  restBtn.addEventListener("click", () => setRest(!rest));

  // walk off the side, then change page. The next page has ro walking in.
  function leaveTo(href) {
    closePanel();
    const sv = store.get(); sv.enter = "left"; store.set(sv);
    if (reduced || inHeader()) { location.href = href; return; }
    if (perch.kind !== "floor") { perch = { kind: "floor" }; tt = clamp(x / vw, 0.04, 0.96); st = "fall"; vy = 0; }
    walkTo_(1.15, 150);
    setTimeout(() => { location.href = href; }, 900);
  }

  /* ---------- rest ---------- */
  const footBtn = doc.createElement("button");
  footBtn.type = "button"; footBtn.className = "rr-toggle"; footBtn.setAttribute("aria-pressed", String(rest));
  const restLabel = () => KO ? (rest ? "ro 깨우기" : "ro 쉬게 하기") : (rest ? "Wake ro" : "Let ro rest");
  function setRest(v) {
    rest = !!v; const sv = store.get(); sv.rest = rest; store.set(sv);
    restBtn.textContent = restLabel();
    footBtn.textContent = restLabel(); footBtn.setAttribute("aria-pressed", String(rest));
    if (rest && !inHeader()) {
      if (homeEl && PAGE === "home") goHome(); else if (perch.kind !== "floor" || st !== "idle") hop({ kind: "floor" }, (vw - 50) / vw); else walkTo_((vw - 50) / vw, 80);
    } else { timer = 0.4; }
    kick();
  }

  /* ---------- input ---------- */
  body.addEventListener("pointerdown", (e) => {
    if (e.button) return;
    drag = { id: e.pointerId, sx: e.clientX, sy: e.clientY, moved: false };
    body.setPointerCapture(e.pointerId); wake(false);
    if (e.pointerType === "touch") { clearTimeout(holdT); holdT = setTimeout(() => { if (drag && !drag.moved) { drag.pet = true; startPet(true); petEnd = 9e9; } }, 450); }
  });
  body.addEventListener("pointermove", (e) => {
    if (!drag || e.pointerId !== drag.id) return;
    if (!drag.moved && Math.hypot(e.clientX - drag.sx, e.clientY - drag.sy) > 6) {
      drag.moved = true; clearTimeout(holdT); if (petting) endPet(); if (open) closePanel(); st = "drag"; hp = null; pendingOpen = false;
      if (perch.kind === "home") { away = true; stage && stage.classList.add("is-away"); }
      dragTX = e.clientX; dragTY = e.clientY + H * s * 0.5; wv = 0;
      emote("uneasy", 99999); murmurSay("oh.");
    }
    if (drag.moved) {
      dragTX = e.clientX; dragTY = e.clientY + H * s * 0.5;
      const over = !!homeEl && inStage(e.clientX, e.clientY);
      if (over !== overStage) { overStage = over; stage.classList.toggle("is-drop", over); if (over) emote("find", 99999); else emote("uneasy", 99999); }
      kick();
    }
  });
  const endDrag = (e) => {
    if (!drag || e.pointerId !== drag.id) return;
    const d = drag; drag = null; clearTimeout(holdT);
    if (d.pet) { endPet(); return; }                     // a held finger pets, it does not open the bubble
    try { body.releasePointerCapture(e.pointerId); } catch (err) { /* already released */ }
    if (d.moved) {
      temp = null; tempUntil = 0;
      const toHome = !!homeEl && inStage(e.clientX, e.clientY);
      if (stage) stage.classList.remove("is-drop");
      overStage = false;
      if (toHome) { hop({ kind: "home", el: homeEl }, 0.5, () => { timer = 25; murmurSay("home."); }, true); return; }
      if (inHeader()) { hop({ kind: "floor" }, tt, null, true); return; }
      const c = candidates(false).filter((c) => x > c.r.left + 10 && x < c.r.right - 10 && c.r.top >= y - 10 && c.r.top - y < 700).sort((a, b) => a.r.top - b.r.top)[0];
      if (c) { perch = c.p; tt = clamp((x - c.r.left) / c.r.width, 0.04, 0.96); } else { perch = { kind: "floor" }; tt = clamp(x / vw, 0.04, 0.96); }
      st = "fall"; vy = 0; sq = -0.4; kick();
    } else if (e.type === "pointerup") toggle();
  };
  body.addEventListener("pointerup", endDrag);
  body.addEventListener("pointercancel", endDrag);
  body.addEventListener("click", (e) => { if (e.detail === 0) toggle(); });          // keyboard: Enter / Space
  body.addEventListener("pointermove", (e) => {
    if (drag || e.pointerType === "touch" || e.buttons) { lastSX = null; return; }
    if (lastSX !== null) petMeter = Math.min(420, petMeter + Math.abs(e.clientX - lastSX) + Math.abs(e.movementY || 0) * 0.5);
    lastSX = e.clientX; kick();
  });
  body.addEventListener("pointerleave", () => { lastSX = null; });
  body.addEventListener("pointerenter", (e) => {
    if (e.pointerType === "touch" || drag) return;
    hovering = true; wake(false);
    if (!open) { emote("find", 900); murmurSay(lastMurmur < 0 ? "hi." : "mm?"); }
    kick();
  });
  body.addEventListener("pointerleave", () => { hovering = false; kick(); });

  doc.addEventListener("pointermove", (e) => { ptr = { x: e.clientX, y: e.clientY, t: now || performance.now() / 1000 }; if (asleep) wake(); else lastActive = now; kick(); }, { passive: true });
  doc.addEventListener("keydown", (e) => {
    if (e.code === "KeyR" && e.altKey && !e.ctrlKey && !e.metaKey) { e.preventDefault(); toggle(); return; }
    if (e.key === "Escape" && open) { closePanel(); return; }
    lastActive = now;
  });
  doc.addEventListener("pointerdown", (e) => { lastActive = now; if (open && !panel.contains(e.target) && !ro.contains(e.target)) closePanel(); }, true);
  let sy = scrollY, st0 = performance.now();
  addEventListener("scroll", () => {
    const t = performance.now(), v = Math.abs(scrollY - sy) / Math.max(1, t - st0) * 1000;
    sy = scrollY; st0 = t; lastActive = now;
    if (asleep) wake(false);
    if ((st === "idle" || st === "walk") && !drag) { const f = surf(perch, tt); if (f.ok) { x = f.x; y = f.y; px = x; py = y; render(0); } }   // ride the page without a frame of lag
    if (v > 3200 && !reduced && !drag && st === "idle" && now - lastMurmur > 12) { emote("uneasy", 800); murmurSay("whoa."); }
    kick();
  }, { passive: true });
  addEventListener("resize", () => { measure(); kick(); });
  doc.addEventListener("visibilitychange", () => { if (!doc.hidden) { lastActive = performance.now() / 1000; kick(); } });
  addEventListener("pagehide", () => { const sv = store.get(); sv.x = perch.kind === "floor" ? clamp(tt, 0.05, 0.95) : clamp(x / vw, 0.05, 0.95); store.set(sv); });
  motionQuery.addEventListener("change", () => { reduced = motionQuery.matches; footBtn.hidden = reduced; kick(); });

  /* ---------- start ---------- */
  function init() {
    measure();
    stage = $(".hero-stage");
    homeEl = stage && $(".hero-art", stage);
    if (stage && homeEl) {
      const away$ = doc.createElement("div");
      away$.className = "rr-away";
      away$.innerHTML = "<strong>ro stepped out.</strong><span>It’s somewhere on this page. " + (touchy ? "Tap it to ask something." : "Click it to ask something, or press ⌥R.") + "</span>";
      const call = doc.createElement("button"); call.type = "button"; call.textContent = "Call ro back";
      call.addEventListener("click", () => { goHome(); });
      away$.append(call); stage.append(away$);
      stage.addEventListener("pointerenter", () => { stageHover = true; });
      stage.addEventListener("pointerleave", () => { stageHover = false; });
    }
    const foot = $("footer.foot nav");
    if (foot) { footBtn.textContent = restLabel(); footBtn.hidden = reduced; footBtn.addEventListener("click", () => setRest(!rest)); foot.append(footBtn); }
    restBtn.textContent = restLabel();
    doc.body.append(root$);
    measure();
    root.classList.add("rr-live");
    lastActive = now = performance.now() / 1000;

    const sv = store.get(), fromLink = sv.enter === "left";
    if (fromLink) { delete sv.enter; store.set(sv); }
    if (PAGE === "home" && homeEl && !fromLink) {
      perch = { kind: "home", el: homeEl }; tt = 0.5;
      const f = surf(perch, tt); x = f.x; y = f.y; s = f.s; away = false;
      if (rest || reduced) { timer = 9e9; } else timer = 7;       // long enough to see it big before it heads out
    } else {
      const to = clamp(sv.x ?? (rest ? (vw - 50) / vw : 0.82), 0.05, 0.95);
      perch = { kind: "floor" }; tt = to; if (rest || reduced) { tt = (vw - 50) / vw; }
      const f = surf(perch, tt); x = f.x; y = f.y; s = 1;
      if (PAGE === "home") { away = true; stage && stage.classList.add("is-away"); }
      if (!rest && !reduced && !inHeader()) { tt = fromLink ? -70 / vw : (vw + 70) / vw; walkTo = to; walkSpeed = 110; dir = fromLink ? 1 : -1; st = "walk"; }
    }
    render(0);                       // draw ro where it stands right away, even if the first frame is late
    kick();
  }

  window.RO_ROAM = {
    state: () => ({ st, perch: perch.kind, x: Math.round(x), y: Math.round(y), s: +s.toFixed(2), rest, open, away, petting, feeling: feeling() }),
    open: openPanel, close: closePanel, pet: () => petFor(3000), rest: setRest, ask: (q) => { openPanel(); respond(q); },
  };
  if (doc.readyState === "loading") doc.addEventListener("DOMContentLoaded", init); else init();
})();
