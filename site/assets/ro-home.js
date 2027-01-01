/* ro on the home and docs pages: it walks along headings and cards, hops between them, follows your cursor,
   and reacts the way the app does: stops while you type, relaxes when petted, gets uneasy when carried,
   looks up when an app opens, dozes when left alone, walks faster when the Mac is busy.
   No requests, no storage. Every word it says is a reaction to something you did.
   Look: "ro pet viz" (layers, left aligned, feelings only through eyes and layers), inverted for the dark page. */
(() => {
  "use strict";
  if (window.RO_HOME) return;
  const doc = document, W = window;
  const KO = (doc.documentElement.lang || "").startsWith("ko");
  const T = KO
    ? { hi: "안녕하세요!", mm: "음.", ro: "저예요.", nice: "기분 좋아요.", whoa: "앗!", thanks: "고마워요.", oh: "오!", ohhi: "아, 오셨네요.", busy: "바쁘네요.", label: "사용법을 따라 걷는 ro" }
    : { hi: "hi.", mm: "mm.", ro: "ro.", nice: "that's nice.", whoa: "whoa.", thanks: "thanks.", oh: "oh.", ohhi: "oh. hi.", busy: "busy.", label: "ro, walking around this page" };
  const reduced = W.matchMedia("(prefers-reduced-motion: reduce)").matches;
  // Same thresholds as the app where it has one: typing counts until 2.5 s after the last key (IdleTracker.typingBelow).
  // The app dozes after 75 s untouched (pet.js); a page visit is shorter, so here it is 20 s.
  const TYPING_MS = 2500, SLEEP_MS = 20000;

  /* ---------- the figure (mark units: head 120.33 x 50.67) ---------- */
  const NS = "http://www.w3.org/2000/svg";
  const mk = (n, a, p) => { const e = doc.createElementNS(NS, n); for (const k in a) e.setAttribute(k, a[k]); if (p) p.appendChild(e); return e; };
  const BASE = { hx: 0, hy: 0, bx: 0, by: 57, sw: 145.67,
    e1: [57, 11.08, 12.67, 25.33, 6.33], e2: [82.33, 14.25, 11.08, 20.58, 5.54] };
  const FACE = {
    calm: BASE,
    focus: { ...BASE, e1: [52.25, 20.58, 22.17, 7.92, 3.96], e2: [79.17, 21.38, 17.42, 7.13, 3.56] },
    sleep: { ...BASE, hy: 3, by: 59, e1: [52.25, 24.5, 22.17, 3.4, 1.7], e2: [79.17, 25.3, 17.42, 3.2, 1.6] },
    find: { ...BASE, hy: -6.33, e1: [52.25, 4.75, 20.58, 20.58, 10.29], e2: [79.17, 7.92, 15.83, 15.83, 7.92] },
    relief: { ...BASE, sw: 167.83, e1: [57, 17, 12.67, 12, 6], e2: [82.33, 18.5, 11.08, 10, 5] },
    uneasy: { ...BASE, hx: -6.33, bx: 7.92, e1: [38, 17.42, 8.71, 14.25, 4.35], e2: [55.42, 19.79, 7.92, 11.08, 3.96] },
  };
  const box = doc.createElement("div");
  box.id = "roh";
  box.setAttribute("role", "img");
  box.setAttribute("aria-label", T.label);
  const svg = mk("svg", { class: "ro-mark", viewBox: "-8 -12 186 156", "aria-hidden": "true", focusable: "false" }, box);
  const rBase = mk("rect", { class: "ro-b", x: 0, y: 101.33, width: 145.67, height: 38, rx: 19 }, svg);
  const rBody = mk("rect", { class: "ro-b", x: 0, y: 57, width: 95, height: 38, rx: 19 }, svg);
  const gHead = mk("g", {}, svg);
  mk("rect", { class: "ro-b", x: 0, y: 0, width: 120.33, height: 50.67, rx: 25.33 }, gHead);
  const eye1 = mk("rect", { class: "ro-e" }, gHead), eye2 = mk("rect", { class: "ro-e" }, gHead);
  const say = doc.createElement("div");
  say.className = "roh-say";
  say.setAttribute("aria-live", "polite");
  box.appendChild(say);
  (doc.querySelector("main") || doc.body).appendChild(box);   // 랜드마크 안에 둔다(axe region). main에는 위치 지정이 없어 자리는 그대로다

  /* ---------- state ---------- */
  const SIZE = () => (W.innerWidth < 700 ? 58 : 76);           // px width of the figure
  let x = 0, y = 0, perch = null, t = 0.5, mode = "idle";      // idle | walk | hop | drag | fall
  let face = "calm", tempFace = null, tempUntil = 0;
  let target = 0.5, timer = 1.5, hopFrom = null, hopTo = null, hopT = 0;
  let typingUntil = 0, lastInput = performance.now(), asleep = false, held = false, speed = 1;
  let sc = 1, gaze = [0, 0], ptr = null, petStrokes = [], blink = 0, blinkAt = 2;
  const found = new Set();

  const perches = () => [...doc.querySelectorAll("[data-perch]")].filter((el) => el.offsetParent !== null);
  const rectOf = (el) => { const r = el.getBoundingClientRect(); return { l: r.left + W.scrollX, r: r.right + W.scrollX, top: r.top + W.scrollY, w: r.width, vt: r.top, vb: r.bottom }; };
  const inView = (el) => { const r = el.getBoundingClientRect(); return r.top > 70 && r.top < W.innerHeight - 40 && r.width > 120; };
  const spot = (el, u) => { const r = rectOf(el), m = Math.min(70, r.w * 0.1); return [r.l + m + (r.w - 2 * m) * u, r.top]; };
  const discover = (key) => { if (found.has(key)) return; found.add(key); doc.dispatchEvent(new CustomEvent("ro:found", { detail: { key, count: found.size } })); };
  const murmur = (text, ms) => { say.textContent = text; say.classList.add("on"); clearTimeout(say._t); say._t = setTimeout(() => say.classList.remove("on"), ms || 1600); };
  const feel = (name, ms) => { tempFace = name; tempUntil = performance.now() + ms; };

  function land(el, u) { perch = el; t = u; [x, y] = spot(el, u); mode = "idle"; timer = 1 + Math.random() * 2.5; }
  function hopToEl(el, u) {
    if (reduced) { land(el, u); return; }
    hopFrom = [x, y]; hopTo = { el, u }; hopT = 0; mode = "hop";
  }
  function choose() {
    const list = perches().filter(inView);
    if (!list.length) return;
    if (!perch || !inView(perch)) {               // the reader scrolled away: come along
      const el = list[Math.floor(Math.random() * list.length)];
      if (!perch) { land(el, 0.2 + Math.random() * 0.6); return; }
      [x, y] = [x, W.scrollY + (perch && rectOf(perch).vt < 0 ? 40 : W.innerHeight - 40)];
      hopToEl(el, 0.2 + Math.random() * 0.6); return;
    }
    if (Math.random() < 0.6 || list.length < 2) { target = Math.random(); mode = "walk"; }
    else { const others = list.filter((e) => e !== perch); hopToEl(others[Math.floor(Math.random() * others.length)], Math.random()); }
  }

  /* ---------- what you do ---------- */
  const wake = () => {
    lastInput = performance.now();
    if (asleep) { asleep = false; feel("find", 900); murmur(T.ohhi); discover("sleep"); }
  };
  doc.addEventListener("keydown", (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey || e.key === "Tab" || e.key === "Shift") return;
    wake();
    typingUntil = performance.now() + TYPING_MS;
    if (mode === "walk") mode = "idle";
    discover("type");
  }, true);
  doc.addEventListener("pointermove", (e) => {
    wake();
    ptr = [e.pageX, e.pageY];
    if (mode === "drag") { x = e.pageX; y = e.pageY + SIZE() * 0.45; return; }
    const r = box.getBoundingClientRect();
    if (e.clientX > r.left && e.clientX < r.right && e.clientY > r.top && e.clientY < r.bottom) {
      const now = performance.now();
      petStrokes = petStrokes.filter((s) => now - s.at < 1500);
      const dir = Math.sign(e.movementX || 0);
      if (dir && (!petStrokes.length || petStrokes[petStrokes.length - 1].dir !== dir)) petStrokes.push({ dir, at: now });
      if (petStrokes.length >= 4) { petStrokes = []; feel("relief", 2200); murmur(found.has("pet") ? T.mm : T.nice); discover("pet"); if (mode === "walk") mode = "idle"; }
    }
  }, { passive: true });
  doc.addEventListener("scroll", wake, { passive: true });
  box.addEventListener("pointerdown", (e) => {
    e.preventDefault(); wake();
    held = true; mode = "drag"; box.setPointerCapture(e.pointerId); box.classList.add("held");
    feel("uneasy", 99999); murmur(T.whoa);
  });
  const drop = (e) => {
    if (!held) return;
    held = false; box.classList.remove("held"); tempFace = null;
    // fall onto whatever is under the drop point
    const under = perches().map((el) => ({ el, r: rectOf(el) })).filter((p) => x > p.r.l && x < p.r.r && p.r.top >= y - 40).sort((a, b) => a.r.top - b.r.top)[0];
    if (under) { hopFrom = [x, y]; hopTo = { el: under.el, u: (x - under.r.l) / under.r.w }; hopT = 0.5; mode = "hop"; }
    else { const list = perches().filter(inView); if (list[0]) hopToEl(list[0], 0.5); }
    murmur(T.thanks); discover("carry");
  };
  box.addEventListener("pointerup", drop);
  box.addEventListener("pointercancel", drop);

  /* hooks the page can call (buttons in the "try it" cards) */
  const api = {
    appOpened() { wake(); feel("find", 1800); murmur(T.oh); if (mode === "walk") mode = "idle"; discover("app"); },
    setBusy(p) { wake(); speed = 1 + Math.max(0, Math.min(100, p)) / 50; if (p >= 85) { feel("uneasy", 1600); murmur(T.busy); } if (p >= 60) discover("busy"); },
    state: () => ({ mode, face: currentFace(), typing: performance.now() < typingUntil, asleep, found: [...found], perch: perch && (perch.id || perch.dataset.perch || perch.tagName) }),
    found: () => found.size,
  };
  W.RO_HOME = api;

  /* ---------- loop ---------- */
  function currentFace() {
    const now = performance.now();
    if (held) return "uneasy";
    if (tempFace && now < tempUntil) return tempFace;
    if (asleep) return "sleep";
    if (now < typingUntil) return "focus";
    return "calm";
  }
  let last = performance.now();
  function frame(now) {
    const dt = Math.min(0.05, (now - last) / 1000); last = now;
    const typing = now < typingUntil;
    if (!asleep && !held && now - lastInput > SLEEP_MS) { asleep = true; if (mode === "walk") mode = "idle"; }

    if (mode === "hop") {
      hopT = Math.min(1, hopT + dt / 0.7);
      const [tx, ty] = spot(hopTo.el, hopTo.u);
      const u = hopT, arc = Math.sin(Math.PI * u) * 120;
      x = hopFrom[0] + (tx - hopFrom[0]) * u; y = hopFrom[1] + (ty - hopFrom[1]) * u - arc;
      if (hopT >= 1) land(hopTo.el, hopTo.u);
    } else if (mode === "walk" && perch) {
      const r = rectOf(perch), step = (55 * speed * dt) / Math.max(200, r.w);
      t += Math.sign(target - t) * Math.min(step, Math.abs(target - t));
      [x, y] = spot(perch, t);
      if (Math.abs(target - t) < 0.001) { mode = "idle"; timer = 1 + Math.random() * 3; }
    } else if (mode === "idle") {
      if (perch) [x, y] = spot(perch, t);
      if (!typing && !asleep && !held && !reduced) { timer -= dt * speed; if (timer <= 0) choose(); }
      else if (!perch) choose();
      if (perch && !inView(perch) && !reduced && !held) { timer = 0; }
    }

    // face, eyes follow the pointer, blink, breath
    const f = FACE[currentFace()] || BASE;
    if (ptr && !asleep) { const dx = ptr[0] - x, dy = ptr[1] - (y - SIZE() * 0.7); const d = Math.hypot(dx, dy) || 1; gaze = [dx / d * 4, dy / d * 3]; }
    blinkAt -= dt; if (blinkAt < 0) { blink = 0.12; blinkAt = 2.5 + Math.random() * 4; } blink = Math.max(0, blink - dt);
    const shut = blink > 0 && f !== FACE.sleep ? 0.15 : 1;
    const g = f === FACE.focus || f === FACE.sleep ? [gaze[0] * 0.5, 0] : gaze;
    const setEye = (el, e) => { el.setAttribute("x", e[0] + g[0]); el.setAttribute("y", e[1] + g[1] + e[3] * (1 - shut) / 2); el.setAttribute("width", e[2]); el.setAttribute("height", Math.max(1.5, e[3] * shut)); el.setAttribute("rx", Math.min(e[4], e[3] * shut / 2)); };
    setEye(eye1, f.e1); setEye(eye2, f.e2);
    gHead.setAttribute("transform", `translate(${f.hx} ${f.hy})`);
    rBody.setAttribute("x", f.bx); rBody.setAttribute("y", f.by);
    rBase.setAttribute("width", f.sw);
    const breath = reduced || held ? 1 : 1 + Math.sin(now / 600) * 0.02;
    const bob = mode === "walk" && !reduced ? Math.abs(Math.sin(now / 130)) * -3 : 0;
    const want = held ? 1 : (+((hopTo && mode === "hop" ? hopTo.el : perch) || {}).dataset?.scale || 1);
    sc += (want - sc) * Math.min(1, dt * 6);
    const s = SIZE() * sc, h = s * 156 / 186;
    box.style.width = s + "px";
    box.style.transform = `translate(${x - s * 0.42}px, ${y - h + bob + (held ? 0 : 2)}px) scaleY(${breath})`;
    requestAnimationFrame(frame);
  }
  const start = () => { choose(); requestAnimationFrame(frame); };
  if (doc.readyState === "complete") start(); else W.addEventListener("load", start);
})();
