const TOKEN = "__RO_TOKEN__";
// Mac 앱(WKWebView) 안인지. 맨 앞에 둔다: 아래 최상위 코드(크기 복원 등)가 선언 전에 읽으면 스크립트 전체가 멈춘다
const isNativeHost = !!(window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.roHost);
const MOOD_META = {
  idle:      { label: "Idle",      caption: "Ro, as usual." },
  recording: { label: "Recording", caption: "Looks down." },
  focus:     { label: "Focus",     caption: "Sees only one thing." },
  anxious:   { label: "Attention", caption: "Eyes shrink, layers slip." },
  discovery: { label: "Discovery", caption: "Eyes widen, head lifts." },
  resolved:  { label: "Resolved",  caption: "Smiles." },
};
const MOOD_ORDER = ["idle", "recording", "focus", "anxious", "discovery", "resolved"];

const ACTION_META = {
  press:       { label: "Press",       desc: "80 ms flatten, then spring · glad eyes (click/tap)" },
  breathe:     { label: "Breathe",     desc: "Three layers breathe out of phase (3 s loop)" },
  look_around: { label: "Look around", desc: "Eyes lead the glance" },
  walk:        { label: "Walk",        desc: "Steps forward, head first, layers following" },
  thinking:    { label: "Think",       desc: "Head tilts, off-beat pulse" },
  alert:       { label: "Startle",     desc: "Sudden hop, eyes widen" },
  drowsy:      { label: "Drowsy",      desc: "Head sinks, squinting, slow breaths" },
  gaze:        { label: "Gaze",        desc: "Eyes follow the cursor" },
  pet:         { label: "Pet",         desc: "Head presses down, leans in, smiles (rub the head)" },
  drag:        { label: "Drag",        desc: "Stretches tall, base sags" },
  shake:       { label: "Shake",       desc: "Layers sway side to side (quick shake)" },
  drop:        { label: "Land",        desc: "Landing squash and spring" },
  success:     { label: "Success",     desc: "Crouch, happy jump, smiling eyes" },
  failure:     { label: "Failure",     desc: "Layers slip, tremble, tiny eyes" },
};
const ALL_ACTIONS = Object.keys(ACTION_META);

const stage = document.getElementById("stage");
const bubble = document.getElementById("bubble");
const bubbleTop = document.getElementById("bubbleTop");
const petWrap = document.getElementById("petWrap");
const petCaption = document.getElementById("petCaption");
const closeBtn = document.getElementById("closeBtn");

const paneSettings = document.getElementById("paneSettings");
const staleBanner = document.getElementById("staleBanner");








const layerHead = document.getElementById("layerHead");
const layerBody = document.getElementById("layerBody");
const layerBase = document.getElementById("layerBase");
const eyesWrap = document.getElementById("eyesWrap");
const eyeL = document.getElementById("eyeL");
const eyeR = document.getElementById("eyeR");
const roBot = document.getElementById("roBot");

let lastActKey = "";
let lastTlKey = "";
let orgKey = "";
let pendingKind = null;
let pendingId = null;
let autoScanRequested = false;
let currentScene = "settings";

let currentMood = "idle";
let currentAction = null;
let actionTimer = null;
let pickedAction = null;
let moodFailure = false;
let previewLockUntil = 0;
const INITIAL_PREFS = __RO_PREFS__;
const COLOR_CHOICES = ["auto", "light", "dark"];
const PANEL_CHOICES = ["auto", "light", "dark"];
let colorMode = COLOR_CHOICES.includes(INITIAL_PREFS.color) ? INITIAL_PREFS.color : "auto";
let panelMode = PANEL_CHOICES.includes(INITIAL_PREFS.panel) ? INITIAL_PREFS.panel : "auto";
let materialMode = ["clay", "glass"].includes(INITIAL_PREFS.material) ? INITIAL_PREFS.material : "clay";
let systemDark = !!(window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);

/* 호스트 폭 확장 브리지 (388px 좁은 호흡 ↔ 660px 맥락 지도) */
function setBubbleWide(wide) {
  const isWide = !!wide;
  bubble.classList.toggle("wide", isWide);
  notifyHost({ type: "panelWidth", wide: isWide });
  if (!isNativeHost) requestAnimationFrame(fitStage);
}

/* 상태창은 한 화면(색·재질·크기)이라 장면 전환이 없다 */
function showScene() {}

/* 재질 & 테마 */
const MATERIAL_CHOICES = ["clay", "glass"];
let dockCaption = null;
function updateMaterialUI() {
  for (const m of MATERIAL_CHOICES) {
    document.body.classList.toggle(`material-${m}`, materialMode === m);
  }
  document.querySelectorAll(".mat-opt").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.mat === materialMode);
    btn.setAttribute("aria-pressed", String(btn.dataset.mat === materialMode));
  });
  updateLookUI();
  updatePetCaption();
}

function updatePetCaption() {
  const moodMeta = MOOD_META[currentMood] || MOOD_META.idle;
  if (dockCaption !== null) return;
  petCaption.textContent = currentAction ? (ACTION_META[currentAction]?.label || currentAction) : moodMeta.label;
}

// 상태창은 늘 ro 색을 따른다. 따로 고르던 메뉴(Panel color)는 뺐다(감사 2026-12-11 #4). 예전에 저장한 panel 값은 화면에 쓰지 않는다
function panelIsDark() {
  return glassIsDark();
}

function glassIsDark() {
  return colorMode === "dark" || (colorMode === "auto" && systemDark);
}

function updateLookUI() {
  document.querySelectorAll(".theme-opt").forEach(btn => {
    const on = btn.dataset.value === (panelIsDark() ? "dark" : "light");
    btn.classList.toggle("active", on);
    btn.setAttribute("aria-pressed", String(on));
  });
  document.body.classList.toggle("theme-chalk", panelIsDark());
  document.body.classList.toggle("glass-dark", glassIsDark());
  syncPanelGlass();
  notifyHost({ type: "look", color: colorMode, panel: panelMode });
  notifyHost({ type: "prefs", material: materialMode, lang: RoI18n.lang === "ko" ? "ko" : "en" });
  kickNativeGlass();
}

window.setLookPref = function(key, value) {
  if (key === "lang") {
    if ((value !== "en" && value !== "ko") || value === RoI18n.lang) return;
    return apiPost("/api/prefs", { lang: value }).then(r => { if (r && r.ok) location.reload(); }).catch(() => {});
  }
  if (key === "color" && COLOR_CHOICES.includes(value)) colorMode = value;
  else if (key === "panel" && PANEL_CHOICES.includes(value)) panelMode = value;
  else return;
  updateLookUI();
  return savePrefs({ [key]: value });
};

/* 색 두 개(상태창·ro)를 한 요청으로 바꾼다 */
window.setLookPrefs = function(changes) {
  const ok = {};
  if (COLOR_CHOICES.includes(changes.color)) { colorMode = changes.color; ok.color = changes.color; }
  if (PANEL_CHOICES.includes(changes.panel)) { panelMode = changes.panel; ok.panel = changes.panel; }
  if (!Object.keys(ok).length) return;
  updateLookUI();
  return savePrefs(ok);
};

/* 코스튬: 상태창의 옷장 페이지가 setCostume을 부른다. persist=false는 입어 보기만(저장하지 않고 옷장을 떠나면 돌아온다) */
const COSTUME_CHOICES = ["none", "hat", "scarf", "rudolph"];
let costumeSaved = COSTUME_CHOICES.includes(INITIAL_PREFS.costume) ? INITIAL_PREFS.costume : "none";
/* 입을 때는 ro의 눈과 층이 같이 받는다(data-cos-in, 520ms·루돌프 600ms). 벗을 때는 200ms 동안 벗는 모습을 보인 뒤 바꾼다(data-cos-out).
   앱을 켤 때 저장된 코스튬은 animate=false라 아무 반응 없이 입는다 */
const COS_IN_MS = { hat: 520, scarf: 520, rudolph: 600 };
const COS_OUT_MS = 200;
let cosInTimer = null, cosOutTimer = null;
function applyCostume(id, animate) {
  cancelCostumeBeat();
  clearTimeout(cosInTimer); clearTimeout(cosOutTimer);
  delete petWrap.dataset.cosIn; delete petWrap.dataset.cosOut; delete petWrap.dataset.cosRing;
  const prev = petWrap.dataset.costume || "none";
  const moving = animate && !cosReduced();
  if (moving && id === "none" && COS_IN_MS[prev]) {
    petWrap.dataset.cosOut = prev;
    cosOutTimer = setTimeout(() => { delete petWrap.dataset.cosOut; wearNow(id, false); }, COS_OUT_MS);
    return;
  }
  wearNow(id, moving);
}
function wearNow(id, animate) {
  cancelCostumeBeat();
  petWrap.dataset.costume = id;
  petWrap.classList.remove("cos-putting");
  if (animate && id !== "none") {
    void petWrap.offsetWidth;
    petWrap.classList.add("cos-putting");
    petWrap.dataset.cosIn = id;
    cosInTimer = setTimeout(() => { delete petWrap.dataset.cosIn; }, COS_IN_MS[id] || 520);
  }
}
window.setCostume = function(id, persist) {
  if (!COSTUME_CHOICES.includes(id)) return false;
  applyCostume(id, true);
  if (persist) { costumeSaved = id; apiPost("/api/prefs", { costume: id }).catch(() => {}); }
  return true;
};
window.costumePreviewEnd = function() { applyCostume(costumeSaved, false); };

/* 코스튬의 가끔 나오는 행동. 무작위 간격은 "언제 나올지 몰라 계속 쳐다보게" 만들어서 버렸다(2026-12-11 재설계).
   지금 규칙: 사람이 타자를 멈추고 45초가 지나면 한 번. 다음 타자가 들어오기 전에는 다시 나오지 않는다. 10분에 최대 3번.
   코스튬마다 하나뿐이라 뽑기도 없다. 쉬는 중일 때만, 만지거나 창이 가려지면 멈추고, 동작 줄이기면 하지 않는다. 숨쉬기는 CSS가 따로 한다 */
const COS_BEATS = { hat: ["a", 2600], scarf: ["b", 1400], rudolph: ["a", 4000] };
const COS_BEAT_AFTER_MS = 45000;
const COS_BEAT_CAP = { count: 3, windowMs: 600000 };
let cosBeatTimer = null;
let cosNextTimer = null;
let cosBeatSpent = false;
const cosBeatTimes = [];
function cancelCostumeBeat() {
  clearTimeout(cosBeatTimer);
  cosBeatTimer = null;
  delete petWrap.dataset.cosBeat;
}
function costumeBeatAllowed() {
  if (!COS_BEATS[petWrap.dataset.costume] || document.hidden || petWrap.dataset.cosBeat || petWrap.dataset.cosIn || petWrap.dataset.cosOut) return false;
  if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return false;
  if (hostAmbient.typing || hostAmbient.secure || !bubble.classList.contains("hidden")) return false;
  return currentMood === "idle" && !currentAction && !isDrowsy && !isPetHover && !RoMotion.busy() && !petWrap.hasAttribute("data-react");
}
function scheduleCostumeBeat() {
  clearTimeout(cosNextTimer);
  if (cosBeatSpent) return;
  cosNextTimer = setTimeout(() => {
    const t = performance.now();
    while (cosBeatTimes.length && t - cosBeatTimes[0] > COS_BEAT_CAP.windowMs) cosBeatTimes.shift();
    if (cosBeatTimes.length >= COS_BEAT_CAP.count) return;
    if (!costumeBeatAllowed()) { scheduleCostumeBeat(); return; }   // 지금 바쁘면 쉬는 시간이 다시 45초 쌓일 때까지 미룬다
    const [which, ms] = COS_BEATS[petWrap.dataset.costume];
    petWrap.dataset.cosBeat = which;
    cosBeatTimer = setTimeout(cancelCostumeBeat, ms + 300);
    cosBeatTimes.push(t);
    cosBeatSpent = true;
  }, COS_BEAT_AFTER_MS);
}
/* 타자가 멈춘 순간이 쉼의 시작이다. 타자가 시작되면 기다리던 행동을 거두고, 멈추면 다시 한 번을 허락한다 */
function costumeTypingChanged(typing) {
  if (typing) { clearTimeout(cosNextTimer); return; }
  cosBeatSpent = false;
  scheduleCostumeBeat();
}
scheduleCostumeBeat();
document.addEventListener("visibilitychange", () => { if (document.hidden) cancelCostumeBeat(); });

/* 사람이 만든 순간에 반응하는 짧은 동작: 쓰다듬기(hover)·클릭(poke)·깨어남(wake). 가끔 나오는 행동보다 우선한다 */
const COS_REACT_MS = { hover: 700, poke: 1300, wake: 900 };
const cosReactAt = { hover: 0, poke: 0 };
/* 루돌프 코 링: 클릭은 크게(r 38), 쓰다듬기는 작게(r 20). 연타해도 2초에 한 번 */
const COS_RING_MS = { big: 600, small: 500 };
let cosRingAt = 0, cosRingTimer = null;
function costumeRing(size) {
  const t = performance.now();
  if (t - cosRingAt < 2000) return;
  cosRingAt = t;
  clearTimeout(cosRingTimer);
  delete petWrap.dataset.cosRing;
  void petWrap.offsetWidth;
  petWrap.dataset.cosRing = size;
  cosRingTimer = setTimeout(() => { delete petWrap.dataset.cosRing; }, COS_RING_MS[size] + 100);
}
const cosReduced = () => !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
function costumeReact(kind) {
  if (!COS_BEATS[petWrap.dataset.costume] || document.hidden || cosReduced()) return;
  const t = performance.now();
  if (kind in cosReactAt) {
    if (t - cosReactAt[kind] < (kind === "hover" ? 3500 : 500)) return;
    cosReactAt[kind] = t;
  }
  cancelCostumeBeat();
  void petWrap.offsetWidth;
  petWrap.dataset.cosBeat = kind;
  cosBeatTimer = setTimeout(cancelCostumeBeat, COS_REACT_MS[kind] + 300);
  if (petWrap.dataset.costume === "rudolph" && (kind === "poke" || kind === "hover")) costumeRing(kind === "poke" ? "big" : "small");
}
/* 끌리거나 떨어질 때 코스튬이 한 박자 늦게 따라 흔들린다. RoMotion이 도는 동안 창 속도를 먹는 스프링 하나를 돌린다 */
const cosSway = { a: 0, w: 0, t: 0 };
function costumeSway(vx, t) {
  if (vx == null || !COS_BEATS[petWrap.dataset.costume] || cosReduced()) {
    cosSway.a = 0; cosSway.w = 0; cosSway.t = 0;
    petWrap.style.removeProperty("--cos-sw");
    return;
  }
  const dt = cosSway.t ? Math.min(0.05, (t - cosSway.t) / 1000) : 0.016;
  cosSway.t = t;
  const target = Math.max(-10, Math.min(10, -vx * 0.012));   // 오른쪽으로 가면 끝이 왼쪽으로 처진다
  cosSway.w += (-140 * (cosSway.a - target) - 10 * cosSway.w) * dt;
  cosSway.a += cosSway.w * dt;
  petWrap.style.setProperty("--cos-sw", cosSway.a.toFixed(2));
}
applyCostume(costumeSaved, false);

const savedPrefs = {
  material: materialMode, color: colorMode, panel: panelMode,
  size: ["small", "medium", "big"].includes(INITIAL_PREFS.size) ? INITIAL_PREFS.size : "medium",
};
async function savePrefs(changes) {
  let r = null;
  try { r = await apiPost("/api/prefs", changes); } catch (err) {}
  if (r && r.ok) { Object.assign(savedPrefs, changes); return; }
  if ("material" in changes) { materialMode = savedPrefs.material; updateMaterialUI(); }
  if ("color" in changes) colorMode = savedPrefs.color;
  if ("panel" in changes) panelMode = savedPrefs.panel;
  updateLookUI();
  const why = r ? (r.error || r.output || "") : "Could not reach the server";
  showToast([h("div", { class: "toast-head", text: "Could not save the setting, so it was reverted. Please try again." }),
    why ? h("div", { class: "block-sub", text: why }) : null], 5000);
}

/* 몸으로 답하기(시안 2026-12-14): 상태창에서 값을 바꾸면 ro가 몸으로 한 번 받는다. 변화는 원인 가까이에서 확인될 때
   가장 잘 이해된다. 일어난 일만 보여 주고 감정은 연기하지 않는다(원칙 5). 같은 값을 다시 누르면 아무것도 하지 않는다.
   크기 = 기지개(0.42s), 색·재질 = 깜빡(0.13s), 걷기 끔 = 머리가 내려앉음(0.36s), 걷기 켬 = 한 발짝(0.36s).
   동작 줄이기·졸 때·끌거나 흔드는 중에는 하지 않는다 */
const ANSWER_MS = { stretch: 420, settle: 360, hop: 360 };
let answerTimer = null;
function answerWithBody(kind) {
  if (cosReduced() || isDrowsy || currentAction === "drowsy" || RoMotion.busy()) return false;
  clearTimeout(answerTimer);
  if (kind === "blink") {
    eyeL.classList.add("blink"); eyeR.classList.add("blink");
    answerTimer = setTimeout(() => { eyeL.classList.remove("blink"); eyeR.classList.remove("blink"); }, 130);
    return true;
  }
  if (!ANSWER_MS[kind]) return false;
  delete petWrap.dataset.answer;
  void petWrap.offsetWidth;   // 같은 반응을 잇달아 눌러도 처음부터 다시
  petWrap.dataset.answer = kind;
  answerTimer = setTimeout(() => { delete petWrap.dataset.answer; }, ANSWER_MS[kind]);
  return true;
}

/* 크기 */
const PET_SCALES = { small: 0.75, medium: 1, big: 1.3 };
let petScale = 1;
window.setPetSize = function(name) {
  const k = PET_SCALES[name];
  if (!k) return false;
  petScale = k;
  document.documentElement.style.setProperty("--pet-scale", String(k));
  document.querySelectorAll(".size-opt").forEach(btn => {
    const on = btn.dataset.size === name;
    btn.classList.toggle("active", on);
    btn.setAttribute("aria-pressed", String(on));
  });
  return true;
};
if (!isNativeHost && PET_SCALES[INITIAL_PREFS.size]) window.setPetSize(INITIAL_PREFS.size);
document.querySelectorAll(".size-opt").forEach(btn => {
  btn.addEventListener("click", (e) => {
    e.stopPropagation();
    if (!btn.classList.contains("active")) answerWithBody("stretch");
    if (isNativeHost) notifyHost({ type: "size", size: btn.dataset.size });
    else window.setPetSize(btn.dataset.size);
  });
});

/* 앱 반응 */
const REACT_ICONS = {
  open: "",
  mail: '<svg viewBox="0 0 24 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"><rect x="2" y="2" width="20" height="12" rx="2.5"/><path d="M3 4l9 6 9-6"/></svg>',
  message: '<svg viewBox="0 0 24 16" fill="currentColor"><circle class="dot" cx="6" cy="8" r="2"/><circle class="dot" cx="12" cy="8" r="2"/><circle class="dot" cx="18" cy="8" r="2"/></svg>',
};
const REACT_MS = { open: 900, mail: 2600, message: 2600 };
const REACT_YIELDS = ["drowsy", "look_around", "breathe", "walk", "thinking"];
let reactTimer = null;
function clearReact() {
  clearTimeout(reactTimer);
  reactTimer = null;
  petWrap.removeAttribute("data-react");
}
window.petReact = function(kind) {
  if (!Object.prototype.hasOwnProperty.call(REACT_ICONS, kind)) return false;
  if (!bubble.classList.contains("hidden") || isPetHover || RoMotion.busy()) return false;
  if (currentAction && !REACT_YIELDS.includes(currentAction)) return false;
  if (currentAction) window.triggerAction(null);
  isDrowsy = false;
  lastUserActivity = Date.now();
  clearReact();
  document.getElementById("reactBadge").innerHTML = REACT_ICONS[kind];
  void petWrap.offsetWidth;
  petWrap.setAttribute("data-react", kind);
  reactTimer = setTimeout(clearReact, REACT_MS[kind]);
  kickNativeGlass();
  return true;
};
window.setReactState = function(enabled) {};   // 설정 스위치가 없다. 호스트 호환용 빈 함수

window.setWanderState = function(enabled) {
  // 호스트(우클릭 메뉴·메뉴 막대)가 걷기를 바꾸면 상태창의 Walking 줄도 같은 값을 보여 준다
  document.querySelectorAll(".walk-opt").forEach(btn => {
    const on = (btn.dataset.walk === "on") === !!enabled;
    btn.classList.toggle("active", on);
    btn.setAttribute("aria-pressed", String(on));
  });
};
document.querySelectorAll(".walk-opt").forEach(btn => {
  btn.addEventListener("click", (e) => {
    e.stopPropagation();
    const enabled = btn.dataset.walk === "on";
    if (!btn.classList.contains("active")) answerWithBody(enabled ? "hop" : "settle");
    window.setWanderState(enabled);
    notifyHost({ type: "toggleWander", enabled });
    if (!enabled && typeof window.wanderStop === "function") window.wanderStop();
  });
});

if (window.matchMedia) {
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", (e) => {
    systemDark = e.matches;
    updateLookUI();
  });
}
updateMaterialUI();

function notifyHost(payload) {
  if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.roHost) {
    window.webkit.messageHandlers.roHost.postMessage(payload);
  }
}

let bubbleOpenedAt = 0;
function setBubbleOpen(open) {
  const opening = open && bubble.classList.contains("hidden");
  if (opening) bubbleOpenedAt = performance.now();
  bubble.classList.toggle("hidden", !open);
  if (opening) document.querySelectorAll(".tab-pane").forEach(p => { p.scrollTop = 0; });
  if (!open) {
    if (bubble.dataset.page !== "notes") setPage("notes");   // 다시 열면 언제나 메모부터
    RoNote.flush();
    for (const id of ["connWin", "palette"]) {
      const el = document.getElementById(id);
      if (el) el.hidden = true;
    }
    if (typeof setBubbleWide === "function") setBubbleWide(false);
  }
  if (open && !isNativeHost && typeof fitStage === "function") fitStage();
  if (opening) RoNote.load();
  if (opening && bubble.dataset.page === "notes") setTimeout(() => RoNote.focusEnd(), 0);   // 열면 바로 이어 쓸 수 있게 메모 끝에 커서
  notifyHost({ type: "bubble", open: !!open });
  syncPanelGlass();
  setTimeout(syncPanelGlass, 280);   // 열림 애니메이션이 끝난 뒤 자리를 한 번 더 맞춘다
  if (window._poll !== undefined) setPollRate(open);
}

window.addEventListener("blur", () => {
  if (bubble.classList.contains("hidden") || performance.now() - bubbleOpenedAt < 300 ||
      (ambient && ambient.focus)) return;
  setBubbleOpen(false);
});

window.toggleBubbleFromHost = function(forceOpen) {
  const isHidden = bubble.classList.contains("hidden");
  setBubbleOpen(forceOpen !== undefined ? forceOpen : isHidden);
};

/* 누를 수 있는 자리 보고 */
let hitQueued = false;
function reportHit() {
  if (!isNativeHost || hitQueued) return;
  hitQueued = true;
  requestAnimationFrame(() => {
    hitQueued = false;
    const pad = 10;
    syncPanelGlass();
    const rects = underBarAlone() ? [] : [document.getElementById("roBot").getBoundingClientRect()];
    if (!bubble.classList.contains("hidden")) rects.push(bubble.getBoundingClientRect());
    notifyHost({ type: "hit", rects: rects.filter(r => r.width && r.height)
      .map(r => [r.left - pad, r.top - pad, r.width + pad * 2, r.height + pad * 2].map(Math.round)) });
  });
}
function underBarAlone() { return document.body.classList.contains("under-bar") && bubble.dataset.page !== "wardrobe"; }
window.setBubblePlacement = function(isTop, isLeft, underBar) {
  document.body.classList.toggle("place-top", !!isTop);
  document.body.classList.toggle("place-left", !!isLeft);
  document.body.classList.toggle("under-bar", !!underBar);   // 메뉴 막대 바로 밑: 상태창만, 옷장에서는 ro가 아래
  kickNativeGlass();
  reportHit();
};

/* 6가지 표정 프리뷰 */
function setMoodClass(mood) {
  const before = petWrap.className;
  for (const m of MOOD_ORDER) petWrap.classList.toggle(`mood-${m}`, m === mood);
  if (petWrap.className !== before) kickNativeGlass();
}

window.setMoodPreview = function(mood, durationMs) {
  const meta = MOOD_META[mood];
  if (!meta) return;
  previewLockUntil = Date.now() + (durationMs || 8000);
  currentMood = mood;
  eyesWrap.style.transform = "";
  setMoodClass(mood);
  updateMaterialUI();
};

function cycleMoodPreview() {
  const idx = (MOOD_ORDER.indexOf(currentMood) + 1) % MOOD_ORDER.length;
  window.setMoodPreview(MOOD_ORDER[idx], 8000);
}

petWrap.addEventListener("keydown", (e) => {
  if (e.target !== petWrap || (e.key !== "Enter" && e.key !== " ")) return;
  e.preventDefault();
  const opening = bubble.classList.contains("hidden");
  setBubbleOpen(opening);
  // 상태창은 DOM에서 펫보다 앞에 있다. 키보드로 열면 포커스를 창 안 첫 선택 버튼으로 옮긴다
  if (opening) (bubble.querySelector(".opt-btn.active") || bubble.querySelector("button"))?.focus();
});

petWrap.addEventListener("contextmenu", (e) => {
  e.preventDefault();
  if (isNativeHost) notifyHost({ type: "menu" });
  else cycleMoodPreview();
});

stage.addEventListener("mousedown", (e) => {
  if (e.target === stage && !bubble.classList.contains("hidden")) {
    setBubbleOpen(false);
  }
});

closeBtn.addEventListener("click", (e) => {
  e.stopPropagation();
  setBubbleOpen(false);
});

/* ===== 메모장(2026-12-15): 상태창의 첫 페이지. 노션처럼 줄 앞에 기호를 치고 스페이스를 누르면 바로 서식이 된다.
   # 제목 · ## 작은 제목 · - 목록 · 1. 번호 · [] 할 일 · > 인용 · ``` 코드 · --- 구분선, 글 안에서는 **굵게** *기울임* `코드` ~~취소~~.
   Enter는 다음 줄, Shift+Enter는 목록·인용 안의 줄바꿈이다. 목록·번호·할 일에서 Tab은 하위 항목으로, Shift+Tab은 상위로 옮긴다(딸린 하위 항목도 함께).
   한 줄이 한 블록이고, 저장은 표준에 가까운 마크다운 한 파일(~/.ro/notes.md, 0600)이다. 저장 버튼 없이 치는 대로 저장한다 */
const RoNote = (() => {
  const ed = document.getElementById("noteEditor");
  const pane = document.getElementById("paneNotes");
  // 보이지 않는 빈 글자. 서식 바로 뒤에 커서를 둘 때와, 빈 줄을 지킬 때 쓴다. 저장할 때 지운다.
  // Mac 한글 입력기는 조합을 끝낼 때 줄을 잠깐 비우는데, 그때 WebKit이 빈 줄을 없애 목록이 풀린다(실제 앱 실측 2026-12-15)
  const ZW = "​";
  const CHECK = '<svg viewBox="0 0 16 16" width="10" height="10" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 8.5l3.2 3.2L13 4.8"/></svg>';
  // ₩₩₩는 한글 자판에서 ` 키를 세 번 친 것이다.
  // 줄 앞 기호 → 블록. 스페이스를 누르는 순간 기호가 사라지고 서식이 된다
  const SHORTCUTS = [[/^#$/, "h1"], [/^#{2,3}$/, "h2"], [/^[-*+]$/, "li"], [/^\d{1,3}[.)]$/, "ol"], [/^\[ ?\]$/, "todo"],
                     [/^\[[xX]\]$/, "done"], [/^>$/, "quote"], [/^(```\w*|₩₩₩)$/, "code"], [/^(---|\*\*\*)$/, "hr"]];
  const KEEP = new Set(["li", "ol", "todo", "quote"]);   // Enter를 쳐도 다음 줄이 같은 모양으로 이어지는 블록
  const LISTS = new Set(["li", "ol", "todo"]);           // 하위 항목을 가질 수 있는 블록
  const MAX_LEVEL = 3;                                   // 좁은 창이라 네 단까지만
  const INLINE = [[/\*\*([^*]+)\*\*$/, "b"], [/~~([^~]+)~~$/, "s"], [/`([^`]+)`$/, "code"],
                  [/(?:^|[^*\w])\*([^*\s][^*]*)\*$/, "i"], [/(?:^|[^_\w])_([^_\s][^_]*)_$/, "i"]];
  let saved = null, timer = 0, loaded = false;

  // ---------- 블록 만들기·읽기 ----------
  // 굵게 안의 기울임처럼 겹친 서식도 읽는다(⌘B로 이미 서식이 있는 글을 굵게 할 수 있다). 코드 안은 글자 그대로
  // 1·2 코드(백틱이 든 코드는 더 긴 백틱으로 감싼다) · 3 굵게 · 4 취소 · 5·6 기울임
  const MARKS = /(`+)(?!`)([\s\S]*?[^`])\1(?!`)|\*\*(?=\S)((?:`+[^`]+`+|(?!\*\*(?!\*)|\s+\*\*)[^`])+?)\*\*(?!\*)|~~(?=\S)((?:`+[^`]+`+|(?!~~)[^`])+)~~|\*(?![*\s])((?:`+[^`]+`+|[^*`]|\*\*(?:`+[^`]+`+|[^*`])+\*\*)+)\*(?!\*)|_([^_\s][^_]*)_|<(b|i|s)>([\s\S]+?)<\/\7>/;
  // \*처럼 \를 붙인 기호는 서식이 아니라 글자다. 읽는 동안 잠시 다른 글자로 바꿔 두었다가 되돌린다
  const SYMBOLS = "*_~`\\<#&";
  const hide = (t) => t.replace(/\\([*_~`\\<#&])/g, (_, c) => String.fromCharCode(0xE000 + SYMBOLS.indexOf(c)));
  const show = (t, slash) => t.replace(/[\uE000-\uE007]/g, (c) => slash + SYMBOLS[c.charCodeAt(0) - 0xE000]);
  const plain = (t) => document.createTextNode(show(t.replace(/<br\s*\/?>/gi, "\n"), ""));   // 줄 안의 줄바꿈은 파일에 <br>로 적는다
  // 글자로 쓴 "- ", "12. " 같은 줄 머리는 표준 마크다운대로 \를 붙여 적는다. 다시 열 때 목록으로 바뀌지 않는다
  const HEAD = "#{1,6}(?=\\s|$)|[-*+](?=\\s|$)|>|`{3,}|~{3,}|([-*_])(?:\\s*\\3){2,}\\s*$|\\[[ xX]\\](?=\\s|$)";
  const esc = (t) => t.replace(new RegExp(`^(\\s*)(\\\\*(?:${HEAD}))`), "$1\\$2").replace(/^(\s*\d{1,9})(\\*[.)](?=\s|$))/, "$1\\$2");
  const unesc = (t) => t.replace(new RegExp(`^(\\s*)\\\\(\\\\*(?:${HEAD}))`), "$1$2").replace(/^(\s*\d{1,9})\\(\\*[.)](?=\s|$))/, "$1$2");
  function inlineNodes(text) {
    const out = [];
    let rest = hide(text), m;
    while (rest && (m = MARKS.exec(rest))) {
      if (m.index) out.push(plain(rest.slice(0, m.index)));
      const at = [2, 3, 4, 5, 6, 8].find((n) => m[n] !== undefined);
      const el = document.createElement(at === 8 ? m[7] : ["code", "b", "s", "i", "i"][at - 2]);
      if (at === 2) el.textContent = show(m[2], "\\").replace(/^ ([\s\S]*\S[\s\S]*) $/, "$1"); else el.append(...inlineNodes(m[at]));
      out.push(el);
      rest = rest.slice(m.index + m[0].length);
    }
    if (rest) out.push(plain(rest));
    return out;
  }
  function level(b) { return Number(b.dataset.l) || 0; }
  function setLevel(b, n) { if (n > 0) b.dataset.l = n; else delete b.dataset.l; }
  function makeBlock(type, text, lv) {
    const b = document.createElement("div");
    b.className = "nb";
    setType(b, type);
    setLevel(b, Math.min(lv || 0, MAX_LEVEL));
    if (type === "code") b.append(document.createTextNode(text || ""));
    else if (type !== "hr") b.append(...inlineNodes(text || ""));
    fill(b);
    return b;
  }
  function setType(b, type) {
    const done = type === "done";
    const t = done ? "todo" : type;
    b.dataset.t = t;
    b.toggleAttribute("data-done", done);
    let chk = b.querySelector(":scope > .nb-check");
    if (t === "todo" && !chk) {
      chk = document.createElement("span");
      chk.className = "nb-check";
      chk.contentEditable = "false";
      chk.setAttribute("role", "checkbox");   // VoiceOver에서도 끝냄 표시를 할 수 있게
      chk.setAttribute("aria-label", "To-do");
      chk.innerHTML = CHECK;   // 고정된 아이콘만. 사용자 글은 textContent로만 넣는다
      b.prepend(chk);
    } else if (t !== "todo" && chk) chk.remove();
    if (t === "hr") { b.contentEditable = "false"; b.replaceChildren(); }
    else b.removeAttribute("contenteditable");
  }
  function body(b) { return [...b.childNodes].filter((n) => !(n.nodeType === 1 && n.classList.contains("nb-check"))); }
  function textOf(b) { return body(b).map((n) => n.textContent).join("").replace(/​/g, ""); }
  function fill(b) {   // 빈 블록도 줄 높이와 커서 자리를 갖게 한다. 줄바꿈으로 끝나면 마지막 빈 줄이 보이게 한다
    if (b.dataset.t === "hr") return;
    b.querySelectorAll("br").forEach((x) => x.remove());
    const text = textOf(b);
    if (!text && !body(b).some((n) => n.textContent)) b.append(document.createTextNode(ZW));
    if (text.endsWith("\n")) b.append(document.createElement("br"));
  }
  function prune(b) {   // 줄을 나누고 남은 빈 서식(<b></b>)과 빈 글자를 걷어 낸다. 다음 줄까지 굵게·코드가 이어지지 않게
    for (const n of [...b.querySelectorAll("b, strong, i, em, s, del, strike, code, span:not(.nb-check)")].reverse())
      if (!n.closest(".nb-check") && !n.textContent.replace(/\u200B/g, "")) n.remove();
    b.normalize();
  }
  function blocks() { return [...ed.children].filter((n) => n.classList && n.classList.contains("nb")); }

  // ---------- 마크다운 ↔ 블록 ----------
  function parse(md) {
    const lines = String(md || "").replace(/\r\n?/g, "\n").split("\n");
    const out = [];
    let indents = [];   // 지금 줄을 감싸는 상위 항목들의 들여쓰기 칸 수(2칸·4칸·탭으로 쓴 파일을 모두 읽는다)
    let blank = 0;   // 이어진 빈 줄. 블록 사이의 한 줄은 칸막이고, 그보다 많으면 그만큼이 빈 문단이다
    const gaps = (n) => { for (; n > 0; n--) out.push(makeBlock("p", "")); };
    for (let i = 0; i < lines.length; i++) {
      let l = lines[i], lv = 0;
      if (!l.trim()) { blank++; continue; }
      const listed = /^[ \t]*(?:[-*+]|\d+[.)]) /.test(l);
      if (blank) { gaps(out.length ? blank - 1 : blank); blank = 0; if (!listed) indents = []; }
      let m = /^([ \t]*)((?:[-*+]|\d+[.)]) .*)$/.exec(l);
      if (m && !/^(-{3,}|\*{3,})$/.test(l)) {
        const width = m[1].replace(/\t/g, "    ").length;
        indents = indents.filter((w) => w < width);
        lv = indents.length;
        indents.push(width);
        l = m[2];
      } else indents = [];
      if ((m = /^(`{3,})[^`]*$/.exec(l))) {
        const code = [], end = new RegExp("^`{" + m[1].length + ",}\\s*$");
        for (i++; i < lines.length && !end.test(lines[i]); i++) code.push(lines[i]);
        out.push(makeBlock("code", code.join("\n")));
      } else if ((m = /^(#{1,3}) (.*)$/.exec(l))) out.push(makeBlock(m[1].length === 1 ? "h1" : "h2", m[2]));
      else if ((m = /^[-*+] \[( |x|X)\] ?(.*)$/.exec(l))) out.push(makeBlock(m[1] === " " ? "todo" : "done", m[2] === "<br>" ? "" : unesc(m[2]), lv));
      else if ((m = /^[-*+] (.*)$/.exec(l))) out.push(makeBlock("li", unesc(m[1]), lv));
      else if ((m = /^\d+[.)] (.*)$/.exec(l))) out.push(makeBlock("ol", unesc(m[1]), lv));
      else if ((m = /^> ?(.*)$/.exec(l))) out.push(makeBlock("quote", unesc(m[1])));
      else if (/^(-{3,}|\*{3,})$/.test(l)) out.push(makeBlock("hr"));
      else out.push(makeBlock("p", unesc(l)));
    }
    gaps(blank);
    return out;
  }
  const WRAP = { B: "**", STRONG: "**", I: "*", EM: "*", S: "~~", DEL: "~~", STRIKE: "~~" };
  function fence(t) {   // 코드 조각. 안에 `가 있으면 더 긴 `로 감싼다(표준 마크다운)
    const runs = t.match(/`+/g) || [];
    let q = "`";
    while (runs.includes(q)) q += "`";
    const gap = runs.length || t.endsWith("\\") || /^ [\s\S]*\S[\s\S]* $/.test(t) ? " " : "";
    return (gap && q === "`" && t.endsWith("\\") ? "``" : q) + gap + t + gap + (gap && q === "`" && t.endsWith("\\") ? "``" : q);
  }
  function inlineMd(nodes, literal, inside = []) {   // literal: 글자로 남은 기호에 \를 붙인다
    const parts = [];   // [표시, 글]. 이웃한 같은 서식은 하나로 합친다(**a****b** 방지)
    nodes = nodes.filter((n) => n.nodeType !== 3 || n.nodeValue.replace(/\u200B/g, ""));
    for (let k = 0; k < nodes.length; k++) {
      const n = nodes[k];
      if (n.nodeType === 3) { const t = n.nodeValue.replace(/\u200B/g, "").replace(/\u00A0/g, " "); if (t) parts.push(["", (literal ? t.replace(/[*_~`\\<&]/g, "\\$&") : t).replace(/\n/g, "<br>")]); continue; }   // 편집기가 넣는 특수 빈칸은 보통 빈칸으로
      if (n.nodeType !== 1 || n.nodeName === "BR" || n.classList.contains("nb-check")) continue;
      if (n.nodeName === "CODE") { const t = n.textContent.replace(/\u200B/g, "").replace(/\u00A0/g, " "); 
        t.split("\n").forEach((x, i) => {   // 조각 안의 줄바꿈은 조각을 나눠 적는다
          if (i) parts.push(["", "<br>"]);
          if (x) { if (parts.at(-1)?.[0] === "`") parts.at(-1)[1] += x; else parts.push(["`", x]); }
        });
        continue;
      }
      let mark = WRAP[n.nodeName] || "";
      if (inside.includes(mark)) mark = "";   // 굵게 안의 굵게는 한 번만 적는다
      const kids = [...n.childNodes];
      while (mark && nodes[k + 1] && WRAP[nodes[k + 1].nodeName] === mark) kids.push(...nodes[++k].childNodes);   // 이웃한 같은 서식은 안쪽까지 하나로 읽는다
      const inner = inlineMd(kids, literal, [...inside, mark]);
      if (!inner) continue;
      const last = parts.at(-1);
      if (mark && last && last[0] === mark) last[1] += inner; else parts.push([mark, inner]);
    }
    // 표시 안쪽 끝의 빈칸은 밖으로 뺀다: "**굵게 **"는 다른 마크다운 앱에서 굵게로 읽히지 않는다
    // 표시 안쪽 끝의 빈칸은 밖으로 뺀다: "**굵게 **"는 굵게로 읽히지 않는다
    const list = [];
    for (const [mark, t] of parts) {
      const m = mark && mark !== "`" && /^(\s*)([\s\S]*\S)(\s*)$/.exec(t);
      if (!m) { list.push(["", mark === "`" ? fence(t) : t]); continue; }
      if (m[1]) list.push(["", m[1]]);
      list.push([mark, m[2]]);
      if (m[3]) list.push(["", m[3]]);
    }
    const sign = /[\p{P}\p{S}]/u, free = (c) => !c || /\s/.test(c) || sign.test(c);
    return list.map(([mark, t], i) => {
      if (!mark) return t;
      const prev = list[i - 1], next = list[i + 1];
      const before = prev && (prev[0] ? "*" : [...prev[1]].at(-1)), after = next && (next[0] ? "*" : [...next[1]][0]);
      // 표준 규칙(CommonMark 6.2): 문장부호로 끝나는 굵게 뒤에 글자가 바로 붙으면 닫히지 않는다. **"메모"**는 → <b>"메모"</b>는
      const opens = !sign.test([...t][0]) || free(before), closes = !sign.test([...t].at(-1)) || free(after);
      const crowded = mark !== "~~" && (before === "*" || after === "*" || /^\*|\*$/.test(t));   // 별표끼리 붙으면 어디서 끊기는지 알 수 없다
      if (opens && closes && !crowded) return mark + t + mark;
      if (mark === "*" && free(before) && free(after) && !t.includes("_")) return "_" + t + "_";
      const tag = { "**": "b", "*": "i", "~~": "s" }[mark];
      return `<${tag}>${t}</${tag}>`;
    }).join("");
  }
  function shape(b) {   // 줄의 글자와 서식. 저장한 글을 다시 읽었을 때 같은지 견준다(빈칸의 서식은 보지 않는다)
    const out = [b.dataset.t];
    const walk = (n, marks) => {
      if (n.nodeType === 3) { for (const c of n.nodeValue.replace(/\u200B/g, "").replace(/\u00A0/g, " ")) out.push(c.trim() ? marks + c : c); return; }
      if (n.nodeType !== 1 || n.classList.contains("nb-check")) return;
      const m = n.nodeName === "CODE" ? "`" : WRAP[n.nodeName] || "";
      n.childNodes.forEach((c) => walk(c, marks.includes(m) ? marks : [...marks, m].sort().join("")));
    };
    b.childNodes.forEach((n) => walk(n, ""));
    return out.join("\u0001");
  }
  // 블록을 줄로 적는다. 다른 마크다운 앱은 붙은 줄을 한 문단으로 읽으므로 블록 사이에 빈 줄을 둔다(목록끼리는 붙인다)
  function raw() {
    const all = blocks(), lines = [];
    let before = null, blank = 0;
    written().forEach((line, i) => {
      if (all[i].dataset.t === "p" && !textOf(all[i]).trim()) { blank++; return; }
      const tight = !blank && before && LISTS.has(before.dataset.t) && LISTS.has(all[i].dataset.t)
        && !(level(all[i]) && !textOf(all[i]).trim());   // 빈 하위 항목의 "-"는 바로 윗줄을 제목으로 만드는 밑줄로 읽힌다
      lines.push(...Array(before && !tight ? blank + 1 : blank).fill(""), line);
      before = all[i]; blank = 0;
    });
    return [...lines, ...Array(blank).fill("")];
  }
  function written() {
    const nums = numbers();
    return blocks().map((b, i) => {
      const t = b.dataset.t;
      const pad = "    ".repeat(level(b));   // 4칸이면 "- "와 "1. " 어느 쪽 아래에서도 표준 마크다운의 하위 항목이다
      if (t === "code") {   // 코드 안에 ```가 있으면 더 긴 울타리로 감싼다
        const text = textOf(b), q = "`".repeat(Math.max(3, ...(text.match(/^`{3,}/gm) || []).map((x) => x.length + 1)));
        return q + "\n" + text + "\n" + q;
      }
      if (t === "hr") return "---";
      const line = (s) => {
        if (t === "h1" || t === "h2") return (t === "h1" ? "# " : "## ") + s.replace(/(^|\s)(#+\s*)$/, "$1\\$2");   // 끝의 #은 닫는 기호로 읽힌다
        if (t === "li") return pad + "- " + esc(s);
        if (t === "ol") return pad + `${nums[i]}. ` + esc(s);
        if (t === "todo") return pad + (b.hasAttribute("data-done") ? "- [x] " : "- [ ] ") + (s.trim() ? esc(s) : "<br>");   // 내용이 없으면 다른 앱이 할 일로 보지 않는다(GFM 5.3)
        if (t === "quote") return "> " + esc(s);
        return esc(s);
      };
      const easy = line(inlineMd(body(b)));
      // 글자로 쓴 기호가 다른 앱이나 다시 열 때 서식으로 읽힐 수 있으면 \\를 붙인다. "5 * 3"처럼 하나뿐이면 그대로 둔다
      let text = "", styled = false;
      const look = (n) => { if (n.nodeType === 3) text += n.nodeValue; else if (n.nodeName !== "BR") { styled = true; if (n.nodeName !== "CODE") n.childNodes.forEach(look); } };
      body(b).forEach(look);
      const marks = (text.match(/[*_~]/g) || []).length;
      const risky = /`|<[a-z/!?]|&#?\w+;/i.test(text) || marks > 1 || marks && styled;
      return !risky && (!/[*_~`\\<&]/.test(easy) || shape(parse(easy)[0]) === shape(b)) ? easy : line(inlineMd(body(b), true));
    });
  }
  function serialize() {
    const lines = raw();
    while (lines.length && lines[lines.length - 1] === "") lines.pop();
    return lines.length ? lines.join("\n") + "\n" : "";
  }

  // ---------- 하위 항목 ----------
  function numbers() {   // 번호 목록은 단마다 따로 센다. 하위 항목이 끼어도 상위 번호는 이어진다
    const count = [];
    return blocks().map((b) => {
      const lv = level(b);
      if (!LISTS.has(b.dataset.t)) { count.length = 0; return 0; }
      count.length = Math.min(count.length, lv + 1);
      count[lv] = b.dataset.t === "ol" ? (count[lv] || 0) + 1 : 0;
      return count[lv];
    });
  }
  function family(b) {   // 이 항목과 딸린 하위 항목
    const out = [b];
    for (let n = b.nextElementSibling; n && level(n) > level(b); n = n.nextElementSibling) out.push(n);
    return out;
  }
  function shift(by) {   // 고른 항목들을 한 단 옮긴다. 옮길 수 없으면 그대로 둔다
    const sel = getSelection();
    if (!sel.rangeCount) return false;
    const r = sel.getRangeAt(0);
    const picked = blocks().filter((b) => r.intersectsNode(b));
    if (!picked.length || !picked.every((b) => LISTS.has(b.dataset.t))) return false;
    const move = [...new Set(picked.flatMap(family))];
    const prev = picked[0].previousElementSibling;
    if (by > 0 && (!prev || !LISTS.has(prev.dataset.t) || level(prev) < level(picked[0]) || move.some((b) => level(b) >= MAX_LEVEL))) return false;
    if (by < 0 && !level(picked[0])) return false;
    for (const b of move) setLevel(b, level(b) + by);
    return true;
  }

  // ---------- 커서 ----------
  function curBlock() {
    const sel = getSelection();
    if (!sel.rangeCount || !ed.contains(sel.anchorNode)) return null;
    if (sel.anchorNode === ed) return blocks()[Math.min(sel.anchorOffset, blocks().length - 1)] || null;   // 구분선 옆처럼 줄과 줄 사이
    let n = sel.anchorNode;
    while (n && n !== ed && !(n.nodeType === 1 && n.classList.contains("nb"))) n = n.parentNode;
    return n && n !== ed ? n : null;
  }
  function offsetOf(b, node, at) {   // 이 줄에서 몇 번째 글자인가
    const r = document.createRange();
    r.selectNodeContents(b);
    r.setEnd(node, at);
    return r.toString().replace(/\u200B/g, "").length;
  }
  function caretOffset(b) { const sel = getSelection(); return offsetOf(b, sel.anchorNode, sel.anchorOffset); }
  function pointAt(b, offset) {
    const walker = document.createTreeWalker(b, NodeFilter.SHOW_TEXT);
    let left = offset, t;
    while ((t = walker.nextNode())) {
      if (t.parentElement && t.parentElement.closest(".nb-check")) continue;
      const v = t.nodeValue, seen = v.replace(/\u200B/g, "").length;
      if (left > seen) { left -= seen; continue; }
      let i = 0;
      for (let k = left; k > 0; i++) if (v[i] !== ZW) k--;
      while (v[i] === ZW) i++;
      return [t, i];
    }
    const br = body(b).find((n) => n.nodeName === "BR");
    return [b, br ? [...b.childNodes].indexOf(br) : b.childNodes.length];
  }
  function place(b, offset) {
    const sel = getSelection(), [node, at] = pointAt(b, offset);
    sel.collapse(node, at);
    // 직접 놓은 커서는 브라우저가 따라가지 않는다. 긴 메모에서도 커서 줄이 보이게 한다
    const r = document.createRange();
    r.setStart(node, at);
    const c = r.getClientRects()[0] || b.getBoundingClientRect(), box = ed.getBoundingClientRect();
    if (c.bottom + 6 > box.bottom) ed.scrollTop += c.bottom + 6 - box.bottom;   // 글자 위아래의 줄 여백(약 5px)까지
    else if (c.top - 6 < box.top) ed.scrollTop -= box.top - c.top + 6;
  }
  function dropLeading(b, count) {   // 블록 앞에서 count글자(기호)를 지운다
    let left = count;
    for (const n of body(b)) {
      if (left <= 0) break;
      const w = document.createTreeWalker(n.nodeType === 3 ? n.parentNode : n, NodeFilter.SHOW_TEXT);
      const texts = n.nodeType === 3 ? [n] : (() => { const a = []; let t; while ((t = w.nextNode())) a.push(t); return a; })();
      for (const t of texts) {
        if (left <= 0) break;
        const v = t.nodeValue;
        let i = 0;
        while (i < v.length && (left > 0 || v[i] === ZW)) if (v[i++] !== ZW) left--;   // 보이지 않는 빈 글자는 세지 않는다
        t.nodeValue = v.slice(i);
      }
    }
  }

  // ---------- 되돌리기 ----------
  // 줄 나누기·서식·Tab은 블록을 직접 바꾸므로 브라우저의 되돌리기가 따라오지 못한다. 메모 전체를 한 장씩 기억해 되돌린다
  const past = [];
  let now = -1, typedAt = 0, traveling = false, composing = false;
  function where() { const b = curBlock(); return b ? [blocks().indexOf(b), caretOffset(b)] : null; }
  function remember(typing) {
    const md = raw().join("\n"), t = performance.now();
    if (past[now] && past[now].md === md) { past[now].at = where() || past[now].at; return; }
    const join = typing && typedAt && t - typedAt < 800 && now > 0 && now === past.length - 1;   // 이어 치는 글은 한 번에 되돌린다
    typedAt = typing ? t : 0;
    if (!join) { past.length = ++now; if (now > 200) { past.shift(); now--; } }
    past[now] = { md, at: where() };
  }
  function travel(by) {
    if (!past[now + by]) return;
    now += by;
    typedAt = 0;
    const { md, at } = past[now];
    ed.replaceChildren(...parse(md));
    const b = blocks()[at ? at[0] : 0] || blocks().at(-1);
    place(b, at ? at[1] : 0);
    clearTimeout(leaving); leaving = 0;
    traveling = true;   // 되돌리는 동안의 변화는 새 기록이 아니다
    afterChange();
    traveling = false;
  }

  // ---------- 편집 ----------
  function afterChange(typing) {
    for (const n of [...ed.childNodes]) {   // 브라우저가 블록 밖에 만든 글자·덩어리는 문단으로 감싼다
      if (n.nodeType === 1 && n.classList.contains("nb")) continue;
      if (n.nodeType === 3 && !n.nodeValue.trim()) { n.remove(); continue; }
      const b = makeBlock("p", "");
      b.replaceChildren(n.nodeType === 1 && n.nodeName === "DIV" ? document.createTextNode(n.textContent) : n.cloneNode(true));
      fill(b);
      n.replaceWith(b);
    }
    // 서식 있는 글을 지우고 이어 쓰면 브라우저가 옛 글꼴을 <font>·<span>으로 남긴다. 껍데기만 벗긴다
    // 코드 안의 굵게·기울임도 벗긴다. 마크다운은 코드 안에 서식을 담지 못해 다시 열면 사라진다
    const husks = [...ed.querySelectorAll("font, span, code :is(b, strong, i, em, s, code), .nb[data-t='code'] :is(b, strong, i, em, s, code)")].filter((n) => !n.closest(".nb-check"));
    if (husks.length && !composing) {   // 조합 중에 글자 자리를 옮기면 한글이 깨진다
      const at = where();
      husks.reverse().forEach((n) => n.replaceWith(...n.childNodes));
      if (at) place(blocks()[at[0]], at[1]);
    }
    if (!blocks().length) ed.append(makeBlock("p", ""));
    let room = 0;   // 바로 위 항목보다 한 단까지만 깊을 수 있다. 상위가 사라지면 하위가 따라 올라온다
    for (const b of blocks()) {
      const list = LISTS.has(b.dataset.t);
      setLevel(b, list ? Math.min(level(b), room) : 0);
      room = list ? level(b) + 1 : 0;
    }
    const nums = numbers();
    for (const [i, b] of blocks().entries()) {
      if (b.dataset.t === "ol") b.dataset.n = nums[i];
      const chk = b.querySelector(":scope > .nb-check");
      if (chk) chk.setAttribute("aria-checked", String(b.hasAttribute("data-done")));
    }
    const here = !composing && curBlock();
    if (here && here.dataset.t !== "hr" && !here.textContent.includes(ZW) && !textOf(here)) { fill(here); place(here, 0); }   // 글자를 다 지운 줄도 지킨다
    const all = blocks();
    pane.classList.toggle("empty", all.length === 1 && all[0].dataset.t === "p" && !textOf(all[0]));
    lookSoon();
    if (loaded && !traveling) remember(typing === true);
    schedule();
  }
  function shortcut(b, typedSpace) {
    const off = caretOffset(b);
    let before = textOf(b).slice(0, off).replace(/\u00A0/g, " ");
    if (typedSpace) {   // 스페이스가 이미 들어간 뒤(입력기·자동 완성): "기호 + 스페이스"까지 지운다
      if (!before.endsWith(" ")) return false;
      before = before.slice(0, -1);
    }
    for (const [re, type] of SHORTCUTS) {
      if (!re.test(before)) continue;
      // 목록 안에서는 다른 목록으로만 바꾼다("- [ ] "를 그대로 쳐도 할 일이 된다)
      if (b.dataset.t !== "p" && !(LISTS.has(b.dataset.t) && (LISTS.has(type) || type === "done"))) return false;
      if (type === "ol" && parseInt(before, 10) !== 1) {   // "12. 25 크리스마스"의 숫자를 1로 바꾸지 않는다. 앞 번호를 이을 때만
        const prev = b.previousElementSibling;
        if (!prev || prev.dataset.t !== "ol" || Number(prev.dataset.n) + 1 !== parseInt(before, 10)) return false;
        setLevel(b, level(prev));
      }
      dropLeading(b, off);
      if (type === "code") b.replaceChildren(document.createTextNode(textOf(b)));   // 코드 안에는 서식이 없다
      setType(b, type);
      if (type === "hr") {
        const next = makeBlock("p", "");
        b.after(next);
        place(next, 0);
      } else { fill(b); place(b, 0); }
      return true;
    }
    return false;
  }
  function insertRaw(b, str) {   // 줄 안에 글자 그대로(줄바꿈 포함) 넣는다
    const sel = getSelection();
    if (!sel.isCollapsed) sel.deleteFromDocument();
    const at = caretOffset(b), r = sel.getRangeAt(0);
    r.insertNode(document.createTextNode(str));
    b.normalize();
    fill(b);
    place(b, at + str.length);
  }
  function tidy(b) {   // 글이 생긴 줄의 빈 글자를 걷는다. 화살표가 한 번 헛도는 일이 없게. 서식 바로 뒤의 것은 커서 자리라 둔다
    if (!textOf(b) || !getSelection().isCollapsed) return;
    const extra = body(b).filter((n) => n.nodeType === 3 && n.nodeValue.includes(ZW)
      && !(n.previousSibling && n.previousSibling.nodeType === 1 && !n.previousSibling.classList.contains("nb-check")));
    if (!extra.length) return;
    const at = caretOffset(b);
    for (const n of extra) n.nodeValue = n.nodeValue.replace(/\u200B/g, "");
    place(b, at);
  }
  function merge(a, b) {   // b의 글을 a 끝에 잇는다. 커서는 이은 자리에
    const at = textOf(a).length;
    if (a.dataset.t === "code") a.append(document.createTextNode(textOf(b)));
    else if (b.dataset.t === "code") a.append(document.createTextNode(textOf(b)));
    else a.append(...body(b));
    b.remove();
    prune(a); fill(a); place(a, at);
  }
  function deleteSelection() {   // 여러 줄에 걸친 선택을 지우고 앞뒤를 한 줄로 잇는다. 한 줄 안의 선택이면 false
    const sel = getSelection();
    if (!sel.rangeCount || sel.isCollapsed) return false;
    const r = sel.getRangeAt(0);
    const hit = blocks().filter((b) => r.intersectsNode(b));
    if (hit.length > 1 && r.endContainer === hit.at(-1) && r.endOffset === 0) hit.pop();   // 세 번 눌러 고른 한 줄은 다음 줄 머리에서 끝난다
    const a = hit[0], z = hit.at(-1);
    if (!a || a === z && a.contains(r.startContainer) && a.contains(r.endContainer)) return false;
    const from = a.contains(r.startContainer) ? offsetOf(a, r.startContainer, r.startOffset) : 0;
    const to = z.contains(r.endContainer) ? offsetOf(z, r.endContainer, r.endOffset) : textOf(z).length;
    const clear = (b, x, y) => { const c = document.createRange(); c.setStart(...pointAt(b, x)); c.setEnd(...pointAt(b, y)); c.deleteContents(); };
    if (a === z) clear(a, from, to);
    else {
      clear(z, 0, to);
      clear(a, from, textOf(a).length);
      for (const b of hit.slice(1, -1)) b.remove();
      if (a.dataset.t === "hr") setType(a, "p");
      if (z.dataset.t === "hr") z.remove(); else merge(a, z);
    }
    if (!from && !textOf(a)) { setType(a, "p"); setLevel(a, 0); }   // 통째로 지웠으면 서식도 남기지 않는다
    prune(a); fill(a); place(a, from);
    return true;
  }
  function enter(soft) {
    if (!deleteSelection() && !getSelection().isCollapsed) getSelection().deleteFromDocument();
    const b = curBlock();
    if (!b) return;
    const t = b.dataset.t, text = textOf(b), at = caretOffset(b);
    if (t === "hr") { const n = makeBlock("p", ""); b.after(n); place(n, 0); return; }
    if (t === "code") {
      if (soft || text && !(text.endsWith("\n") && at === text.length)) { insertRaw(b, "\n"); return; }
      if (!text) { setType(b, "p"); fill(b); place(b, 0); return; }
      dropTrailingNewline(b);   // 코드 끝 빈 줄에서 Enter: 코드 블록을 빠져나온다
      const out = makeBlock("p", ""); b.after(out); place(out, 0);
      return;
    }
    if (soft && KEEP.has(t)) {
      const node = getSelection().anchorNode, c = (node.nodeType === 1 ? node : node.parentElement).closest("code");
      if (c) {   // 코드 조각 한가운데면 조각을 둘로 나누고 그 사이에서 줄을 바꾼다
        const r = document.createRange();
        r.setStart(node, getSelection().anchorOffset); r.setEnd(c, c.childNodes.length);
        const rest = document.createElement("code");
        rest.append(r.extractContents());
        c.after(document.createTextNode("\n"), rest);
        prune(b); fill(b); place(b, at + 1);
      } else insertRaw(b, "\n");
      return;
    }
    if (t === "p" && at === text.length && /^(---|\*\*\*|```\w*|₩₩₩)$/.test(text) && shortcut(b)) return;   // 스페이스 대신 Enter를 쳐도 된다
    if (!text && level(b)) { shift(-1); return; }                        // 빈 하위 항목: 한 단씩 올라온다
    if (!text && t !== "p") { setType(b, "p"); fill(b); place(b, 0); return; }   // 빈 목록·제목: 보통 줄로
    const same = KEEP.has(t) ? t : "p";
    if (at === 0 && text) {   // 줄 맨 앞: 위에 빈 줄을 넣는다. 제목과 끝냄 표시는 글을 따라간다
      b.before(makeBlock(same, "", level(b)));
      place(b, 0);
      return;
    }
    const child = b.nextElementSibling;
    const inside = at === text.length && child && level(child) > level(b);   // 하위가 딸린 항목의 끝: 첫 하위 항목을 만든다
    const next = inside ? makeBlock(child.dataset.t, "", level(child)) : makeBlock(same, "", level(b));
    const r = document.createRange();
    r.setStart(getSelection().anchorNode, getSelection().anchorOffset);
    r.setEnd(b, b.childNodes.length);
    next.append(...[...r.extractContents().childNodes].filter((n) => !(n.nodeType === 1 && n.classList.contains("nb-check"))));
    for (const x of [b, next]) { prune(x); fill(x); }
    b.after(next);
    place(next, 0);
  }
  function tab(b, back) {
    const r = getSelection().getRangeAt(0);
    const picked = blocks().filter((x) => r.intersectsNode(x));
    if (picked.every((x) => LISTS.has(x.dataset.t))) return shift(back ? -1 : 1);
    if (back || picked.length > 1) return false;
    if (b.dataset.t === "code") { insertRaw(b, "    "); return true; }
    const prev = b.previousElementSibling;
    if (b.dataset.t !== "p" || !prev || !LISTS.has(prev.dataset.t)) return false;
    const at = caretOffset(b);   // 목록 바로 아래 보통 줄: 그 항목의 하위로 들어간다
    setType(b, prev.dataset.t);
    setLevel(b, Math.min(level(prev) + 1, MAX_LEVEL));
    place(b, at);
    return true;
  }
  function inline() {
    const sel = getSelection();
    const node = sel.anchorNode;
    if (!sel.isCollapsed || !node || node.nodeType !== 3 || !ed.contains(node)) return false;
    if (node.parentElement.closest("code, .nb[data-t='code']")) return false;
    const before = node.nodeValue.slice(0, sel.anchorOffset);
    for (const [re, tag] of INLINE) {
      const m = re.exec(before);
      if (!m) continue;
      const whole = m[0].slice(m[0].length - (m[1].length + (tag === "b" || tag === "s" ? 4 : 2)));
      const start = sel.anchorOffset - whole.length;
      const after = node.splitText(sel.anchorOffset);
      node.nodeValue = node.nodeValue.slice(0, start);
      const el = document.createElement(tag);
      el.textContent = m[1];
      const tail = document.createTextNode(ZW);
      after.before(el, tail);
      const r = document.createRange();
      r.setStart(tail, 1); r.collapse(true);
      sel.removeAllRanges(); sel.addRange(r);
      return true;
    }
    return false;
  }

  function boldFromHere() {   // 이어 칠 글의 굵게를 켜고 끈다. 브라우저의 '다음 글자 서식'은 한글 입력기가 따르지 않아 자리를 직접 만든다
    const sel = getSelection(), node = sel.anchorNode, at = sel.anchorOffset;
    const b = (node.nodeType === 1 ? node : node.parentElement).closest("b, strong");
    const spot = document.createTextNode(ZW), r = document.createRange();
    if (b && ed.contains(b)) {
      r.setStart(node, at); r.setEnd(b, b.childNodes.length);
      const rest = document.createElement("b");
      rest.append(r.extractContents());
      b.after(spot);
      if (rest.textContent.replace(/\u200B/g, "")) spot.after(rest);
      if (!b.textContent.replace(/\u200B/g, "")) b.remove();
    } else {
      const bold = document.createElement("b");
      bold.append(spot);
      r.setStart(node, at);
      r.insertNode(bold);
    }
    sel.collapse(spot, 1);
  }
  function toggleBold() {   // ⌘B: 고른 글을 굵게, 이미 굵으면 푼다. 고른 글이 없으면 이어 치는 글부터
    const sel = getSelection();
    if (!sel.rangeCount) return;
    // 제목은 이미 굵고 코드는 글자 그대로라 건너뛴다
    const picked = blocks().filter((b) => sel.getRangeAt(0).intersectsNode(b) && !["h1", "h2", "code", "hr"].includes(b.dataset.t));
    if (!picked.length) return;
    if (sel.isCollapsed) { boldFromHere(); return; }
    if (picked.length === 1 && picked[0] === curBlock() && picked[0].contains(sel.focusNode)) { document.execCommand("bold"); return; }
    const whole = sel.getRangeAt(0).cloneRange();
    const parts = picked.map((b) => {   // 줄마다 나눠 처리해야 제목이 섞인 선택에서도 제목을 건드리지 않는다
      const r = document.createRange();
      r.selectNodeContents(b);
      const chk = b.querySelector(":scope > .nb-check");
      if (chk) r.setStartAfter(chk);
      if (whole.compareBoundaryPoints(Range.START_TO_START, r) > 0) r.setStart(whole.startContainer, whole.startOffset);
      if (whole.compareBoundaryPoints(Range.END_TO_END, r) < 0) r.setEnd(whole.endContainer, whole.endOffset);
      return r;
    }).filter((r) => r.toString().trim());
    const use = (r) => { sel.removeAllRanges(); sel.addRange(r); };
    const on = parts.map((r) => { use(r); return document.queryCommandState("bold"); });
    const want = !on.every(Boolean);   // 하나라도 안 굵으면 모두 굵게
    parts.forEach((r, i) => { if (on[i] !== want) { use(r); document.execCommand("bold"); } });
    const first = blocks().indexOf(picked[0]), last = blocks().indexOf(picked.at(-1));
    const r = document.createRange();   // 고른 범위를 다시 보여 준다
    r.setStart(parts.length ? parts[0].startContainer : blocks()[first], parts.length ? parts[0].startOffset : 0);
    const end = parts.at(-1); if (end) r.setEnd(end.endContainer, end.endOffset); else r.setEnd(blocks()[last], blocks()[last].childNodes.length);
    use(r);
  }
  ed.addEventListener("keydown", (e) => {
    const b = curBlock();
    if (past[now] && b) past[now].at = where();   // 되돌리면 고치기 직전 자리로
    const cmd = e.metaKey || e.ctrlKey && !/Mac/.test(navigator.platform);
    if (cmd && !e.altKey && e.code === "KeyZ") { e.preventDefault(); travel(e.shiftKey ? 1 : -1); return; }
    if (e.code === "KeyB" && cmd && !e.shiftKey && !e.altKey) {   // 한글 자판에서도 같은 키
      e.preventDefault();
      toggleBold();
      afterChange();
      return;
    }
    if (e.key === "Tab" && b && !e.metaKey && !e.ctrlKey && !e.altKey) {
      // 쓰다가 커서가 메모 밖으로 나가지 않게 한다. 키보드로 나가는 길은 목록 밖의 Shift+Tab(머리줄 버튼)과 Esc
      if (e.shiftKey && !LISTS.has(b.dataset.t) && getSelection().isCollapsed) return;
      e.preventDefault();
      if (tab(b, e.shiftKey)) afterChange();
      return;
    }
    if (e.isComposing || e.keyCode === 229) return;   // 한글 조합 중에는 손대지 않는다
    if (!b) return;
    if (e.key !== " ") tidy(b);
    if (e.key === " " && !e.metaKey && !e.ctrlKey && !e.altKey && getSelection().isCollapsed) {
      if (shortcut(b)) { e.preventDefault(); afterChange(); }
      return;
    }
    if (e.key === "Enter") {
      e.preventDefault();
      if (!e.metaKey) { enter(e.shiftKey); afterChange(); }
      return;
    }
    if (e.key === "Backspace" && getSelection().isCollapsed && caretOffset(b) === 0) {
      const prev = b.previousElementSibling;
      if (level(b)) { e.preventDefault(); shift(-1); afterChange(); return; }   // 하위 항목은 먼저 한 단 올라온다
      if (b.dataset.t !== "p") { e.preventDefault(); setType(b, "p"); fill(b); place(b, 0); afterChange(); return; }   // 노션처럼 서식만 먼저 푼다
      if (prev && prev.dataset.t === "hr") { e.preventDefault(); prev.remove(); afterChange(); return; }
      e.preventDefault();   // 브라우저 기본 동작은 블록 구조를 흐트러뜨린다
      if (!prev) return;    // 첫 줄 앞에서는 지울 것이 없다
      if (prev.dataset.t === "p" && !textOf(prev)) { prev.remove(); place(b, 0); }
      else merge(prev, b);
      afterChange();
    }
  });
  ed.addEventListener("beforeinput", (e) => {
    const type = e.inputType;
    if (type === "historyUndo" || type === "historyRedo") { e.preventDefault(); travel(type === "historyUndo" ? -1 : 1); return; }
    if (type === "insertParagraph" || type === "insertLineBreak") {   // 받아쓰기처럼 키 없이 오는 줄바꿈
      e.preventDefault(); enter(type === "insertLineBreak"); afterChange(); return;
    }
    if (type.startsWith("delete")) {
      if (deleteSelection()) { e.preventDefault(); afterChange(); return; }
      const b = curBlock(), next = b && b.nextElementSibling;
      if (!/Forward$/.test(type) || !b || !getSelection().isCollapsed || caretOffset(b) !== textOf(b).length) return;
      e.preventDefault();   // 줄 끝에서 앞으로 지우기: 다음 줄을 끌어올린다
      if (b.dataset.t === "hr") {   // 구분선에 커서가 있으면 구분선만 지운다
        if (next) { b.remove(); place(next, 0); } else { setType(b, "p"); fill(b); place(b, 0); }
        afterChange();
        return;
      }
      if (!next) return;
      if (next.dataset.t === "hr") next.remove();
      else if (b.dataset.t === "p" && !textOf(b)) { b.remove(); place(next, 0); }
      else if (b.dataset.t !== "code" && next.dataset.t !== "code") merge(b, next);
      afterChange();
    } else if (type === "insertText" && !e.isComposing && deleteSelection()) {   // 여러 줄을 고르고 글자를 치면 그 자리를 대신한다
      e.preventDefault();
      document.execCommand("insertText", false, e.data || "");
    }
  });
  function dropTrailingNewline(b) {
    const texts = body(b).filter((n) => n.nodeType === 3);
    const last = texts.filter((n) => n.nodeValue).at(-1);
    if (last) last.nodeValue = last.nodeValue.replace(/\n$/, "");
    fill(b);
  }
  ed.addEventListener("input", (e) => {
    if (!e.isComposing && e.inputType === "insertText") {
      const b = curBlock();
      const was = b && b.dataset.t;
      if (b && /[ \u00A0]$/.test(e.data || "") && shortcut(b, true)) { afterChange(); return; }
      if (was !== "code" && /[*`~_]/.test(e.data || "") && inline()) { afterChange(); return; }
    }
    afterChange(true);
  });
  // Mac 한글 입력기는 스페이스와 기호까지 조합으로 넣기도 한다(insertFromComposition, 실제 앱 실측 2026-12-15).
  // 그때는 input이 아니라 조합이 끝난 자리에서 "기호 + 스페이스"와 **굵게**를 알아본다
  ed.addEventListener("compositionstart", () => { composing = true; if (deleteSelection()) afterChange(); });
  ed.addEventListener("compositionend", (e) => {
    composing = false;
    const b = curBlock(), data = e.data || "";
    if (b && getSelection().isCollapsed) {
      if (/[ \u00A0]$/.test(data) && shortcut(b, true)) { afterChange(); return; }
      if (b.dataset.t !== "code" && /[*`~_]$/.test(data) && inline()) { afterChange(); return; }
    }
    afterChange(true);
  });
  ed.addEventListener("mousedown", (e) => {   // 할 일 원: 누르면 끝냄 표시. 커서는 옮기지 않는다
    const chk = e.target.closest && e.target.closest(".nb-check");
    if (!chk) return;
    e.preventDefault();
    if (past[now]) past[now].at = where() || past[now].at;
    chk.parentElement.toggleAttribute("data-done");
    afterChange();
  });
  ed.addEventListener("paste", (e) => {   // 붙여 넣기는 글자만. 여러 줄이면 줄마다 블록으로 받는다
    const text = e.clipboardData && e.clipboardData.getData("text/plain");
    if (text == null) return;
    e.preventDefault();
    if (!deleteSelection() && !getSelection().isCollapsed) getSelection().deleteFromDocument();
    const b = curBlock() || blocks().at(-1);
    if (b.dataset.t === "code") { insertRaw(b, text.replace(/\r\n?/g, "\n")); afterChange(); return; }   // 코드 안에는 줄바꿈까지 그대로
    const added = parse(text.replace(/\r?\n$/, ""));
    if (added.length === 1 && (added[0].dataset.t === "p" || textOf(b) || b.dataset.t !== "p")) { document.execCommand("insertText", false, text.replace(/\r?\n$/, "")); return; }
    if (b && !textOf(b) && b.dataset.t === "p") b.replaceWith(...added); else if (b) b.after(...added); else ed.append(...added);
    const last = added.at(-1);
    if (last) place(last, textOf(last).length);
    afterChange();
  });

  // ---------- 다음 할 일 한 줄 ----------
  // 창 맨 위 ro 자리에 안 끝낸 첫 할 일을 보인다. 이미 화면에 보이면 같은 글을 두 번 보이지 않고 ro로 둔다. 커서는 옮기지 않는다
  const nextLine = document.getElementById("noteNext"), brand = document.getElementById("notesBrand");
  nextLine.querySelector(".nb-dot").innerHTML = CHECK;
  let shown = null, leaving = 0, looking = 0;
  const open = (b) => b.dataset.t === "todo" && !b.hasAttribute("data-done") && textOf(b).trim();
  function nextTodo() {   // 하위 할 일이 남아 있으면 그 안의 첫 일(짐 싸기 → 충전기)
    let b = blocks().find(open);
    for (let child; b && (child = family(b).slice(1).find(open));) b = child;
    return b || null;
  }
  function look() {
    looking = 0;
    if (leaving || bubble.classList.contains("hidden") || !pane.classList.contains("active")) return;
    let b = loaded ? nextTodo() : null;
    if (b) {
      const row = b.querySelector(":scope > .nb-check").getBoundingClientRect(), box = ed.getBoundingClientRect();
      if (row.bottom > box.top + 4 && row.top < box.bottom - 4) b = null;
    }
    const text = b ? textOf(b).replace(/\s+/g, " ").trim() : "";
    if (b && (b !== shown || nextLine.hidden)) { nextLine.classList.remove("in"); void nextLine.offsetWidth; nextLine.classList.add("in"); }
    shown = b;
    nextLine.setAttribute("aria-checked", "false");
    if (b && nextLine.lastElementChild.textContent !== text) nextLine.lastElementChild.textContent = text;
    nextLine.hidden = !b;
    brand.hidden = !!b;
  }
  function lookSoon() { if (!looking) looking = requestAnimationFrame(look); }
  ed.addEventListener("scroll", lookSoon, { passive: true });
  nextLine.addEventListener("mousedown", (e) => e.preventDefault());   // 쓰던 자리의 커서를 지킨다
  nextLine.addEventListener("click", (e) => {
    e.stopPropagation();
    if (leaving || !shown || !shown.isConnected) return;
    if (past[now]) past[now].at = where() || past[now].at;
    shown.setAttribute("data-done", "");
    nextLine.setAttribute("aria-checked", "true");
    leaving = setTimeout(() => { leaving = 0; look(); }, 450);   // 끝냄 표시를 보여 준 뒤 다음 일로. 저장은 바로 한다
    afterChange();
  });

  // ---------- 저장 ----------
  // 치는 동안 0.15초마다 저장한다. 한 번에 하나씩만 보내고, 실패하면 될 때까지 다시 한다. 저장이 안 되는 동안에는 칩 자리에 알린다
  const state = document.getElementById("noteState"), hints = document.getElementById("noteHints");
  const WHY = { link: "The note file is a link. ro can't open it.", read: "ro can't read the note file.", long: "The note is too long for ro.",
                write: "Not saved yet. Trying again.", gone: "Not saved yet. Trying again." };
  let rev = null, sending = false, reading = false, waiting = false, tries = 0, sentAt = -1e9, seat = null;
  function tell(why) {
    state.textContent = why ? WHY[why] || WHY.gone : "";
    state.hidden = !why;
    hints.hidden = !!why;
  }
  function schedule() {
    if (loaded && !timer) timer = setTimeout(flush, performance.now() - sentAt > 500 ? 0 : 150);   // 쉬다가 친 첫 글자는 바로
  }
  async function flush() {
    clearTimeout(timer); timer = 0;
    if (!loaded || sending) return;
    const text = serialize();
    if (text === saved) { if (tries) { tries = 0; tell(""); } return; }
    sending = true; sentAt = performance.now();
    let r = null;
    try { r = await apiPost("/api/notes", { op: "set", text, base: rev }); } catch (e) { r = null; }
    sending = false;
    if (r && r.ok) {
      rev = r.rev; saved = text; tries = 0; tell("");
      if (typeof r.text === "string") {   // 다른 앱이 그사이 고쳤다: 합친 글을 보여 준다. 그새 더 친 글이 있으면 다음 저장에서 합친다
        if (serialize() === text && !composing) render(r.text); else { rev = r.was || rev; }
      }
      if (serialize() !== saved) schedule();
      return;
    }
    tell(r && r.why ? r.why : "gone");
    timer = setTimeout(flush, Math.min(8000, 500 * 2 ** tries++));
  }
  function settled() { return loaded && !sending && serialize() === saved; }
  window.saveNoteNow = async () => {   // 앱이 꺼지기 직전 호스트가 부른다
    for (const until = performance.now() + 700; loaded && !settled() && performance.now() < until;) { await flush(); await new Promise((ok) => setTimeout(ok, 15)); }
  };
  function leave() {   // 창이 사라질 때: 화면이 없어져도 요청은 끝까지 간다
    if (!loaded) return;
    const text = serialize();
    if (text === saved) return;
    try {
      fetch("/api/notes", { method: "POST", keepalive: text.length < 20000, headers: { "Content-Type": "application/json", "X-Ro-Token": TOKEN },
                            body: JSON.stringify({ op: "set", text, base: rev }) });
    } catch (e) { /* 마지막 시도라 더 할 수 있는 것이 없다 */ }
  }
  function render(text) {
    const at = where();
    ed.replaceChildren(...parse(text).filter((b, i, all) => !(i === all.length - 1 && b.dataset.t === "p" && !textOf(b) && all.length > 1)));
    saved = text;
    afterChange();
    if (document.activeElement === ed) { const b = at && blocks()[at[0]]; if (b) place(b, Math.min(at[1], textOf(b).length)); else focusEnd(); }
  }
  async function load() {   // 처음, 그리고 창을 열 때마다. 다른 앱에서 고쳤으면 새로 읽는다
    if (reading || sending || loaded && serialize() !== saved) return;   // 아직 못 보낸 글이 있으면 저장이 먼저다(그때 합쳐진다)
    let r = null;
    reading = true;
    try { r = await apiPost("/api/notes", { op: "get", rev: loaded ? rev : null }); } catch (e) { r = null; }
    reading = false;
    if (!r || !r.ok) {
      if (loaded && !(r && r.why)) return;
      loaded = false;                  // 못 읽으면 쓰지도, 받아 적지도 않는다. 사라질 글을 쓰게 하지 않는다
      ed.contentEditable = "false";
      tell(r && r.why || "read");
      return;
    }
    if (r.same || loaded && serialize() !== saved) return;
    const first = !loaded;
    ed.contentEditable = "true"; tell("");
    rev = r.rev;
    if (first) {   // 실수로 크게 지운 채 껐다 켰으면 ⌘Z로 지우기 전 글에 갈 수 있다. 그 밖에는 ⌘Z를 여러 번 눌러도 옛 글로 건너뛰지 않는다
      past.length = 0; now = -1;
      const last = (r.past || []).at(-1);
      if (last && r.text.trim().length < last.trim().length * 0.6) { past.push({ md: last.replace(/\n$/, ""), at: null }); now = 0; }
    }
    loaded = true;
    render(r.text);
    if (waiting) focusEnd();   // 다 읽기 전에 창이 열렸으면 이제 커서를 놓는다
  }
  function focusEnd() {   // 열면 쓰던 자리로. 처음이면 글 끝으로
    const last = blocks().at(-1);
    waiting = !loaded;
    lookSoon();
    if (!last || !loaded || !pane.classList.contains("active") || bubble.classList.contains("hidden")) return;
    ed.focus({ preventScroll: true });
    const b = seat && blocks()[seat[0]];
    if (b && seat[1] <= textOf(b).length) place(b, seat[1]); else place(last, textOf(last).length);
  }
  ed.addEventListener("blur", () => { seat = where() || seat; flush(); });
  window.addEventListener("pagehide", leave);
  ed.append(makeBlock("p", ""));
  pane.classList.add("empty");
  load();
  return { flush, focusEnd, serialize, parse, load, settled };
})();

/* ===== 옷장: 상태창의 두 번째 페이지(시안 2026-12-14) =====
   같은 창이 옷장으로 넘어가고, 바로 아래 ro가 거울이 된다. 입어 보기는 옷장을 떠나면(뒤로·닫기·Esc) 풀린다.
   가진 것만 저장되고, 결제는 브라우저에서 끝나며 펫이 키를 받아 오면 결제 전에 입어 보던 것을 입힌다 */
const paneWardrobe = document.getElementById("paneWardrobe");
const W = { worn: null, owned: new Set(), open: false, price: "", waiting: false, notice: "", pendingWear: null };
const WARD_NAMES = { none: "As is", hat: "Santa hat", scarf: "Scarf", rudolph: "Rudolph" };
const WARD_CHECK = '<svg viewBox="0 0 16 16" width="10" height="10" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 8.5l3.2 3.2L13 4.8"/></svg>';
const paneNotes = document.getElementById("paneNotes");
const PAGES = { notes: paneNotes, look: paneSettings, wardrobe: paneWardrobe };
/* 상태창 세 페이지: 메모(첫 페이지)·꾸미기·옷장. 꾸미기와 옷장은 메모 머리줄의 아이콘으로 열고 뒤로로 메모에 돌아온다 */
function setPage(page) {
  if (!PAGES[page]) page = "notes";
  if (page !== "wardrobe" && bubble.dataset.page === "wardrobe") leaveWardrobe();
  if (page !== "notes") RoNote.flush();
  bubble.dataset.page = page;
  for (const [name, pane] of Object.entries(PAGES)) {
    pane.classList.toggle("active", name === page);
    pane.inert = name !== page;   // 보이지 않는 페이지에는 키보드가 들어가지 않는다
  }
  if (document.body.classList.contains("under-bar")) { kickNativeGlass(); reportHit(); }   // 옷장에서만 ro가 나온다
}
function leaveWardrobe() {
  const saved = costumeSaved === "none" ? null : costumeSaved;
  if (W.worn !== saved && !(W.worn && W.owned.has(W.worn))) window.costumePreviewEnd();
  W.worn = saved; W.notice = "";
  renderWardrobe();
}
async function openWardrobe() {
  if (paneConsent.classList.contains("active")) return;   // 첫 실행 질문에 답하기 전에는 옷장을 열지 않는다
  const fromKeys = bubble.contains(document.activeElement);
  W.worn = costumeSaved === "none" ? null : costumeSaved;
  if (bubble.classList.contains("hidden")) setBubbleOpen(true);
  setPage("wardrobe");
  renderWardrobe();
  if (fromKeys) (paneWardrobe.querySelector('.obj[aria-pressed="true"]') || paneWardrobe.querySelector(".obj")).focus();
  await loadCostumeState();
  renderWardrobe();
  if (W.waiting) watchOwned();   // 결제를 시작하고 다시 열었을 때도 이어서 본다
}
window.openWardrobeFromHost = () => { openWardrobe(); };
async function loadCostumeState() {
  let st = null;
  try { st = await apiPost("/api/costume/state", {}); } catch (e) { return false; }
  if (!st || !st.ok || !Array.isArray(st.owned)) return false;
  const was = W.owned.size;
  W.owned = new Set(st.owned); W.open = !!st.open; W.price = typeof st.price === "string" ? st.price : ""; W.waiting = !!st.pending;
  return W.owned.size !== was;
}
function wardWear(id) {
  W.worn = id; W.notice = "";
  window.setCostume(id || "none", !id || W.owned.has(id));   // 가진 것만 저장, 나머지는 입어 보기
  renderWardrobe();
}
let wardWatch = null;
async function wardKeep() {
  let r = null;
  try { r = await apiPost("/api/costume/buy", {}); } catch (e) {}
  if (r && r.ok && r.owned) { await reloadOwned(); return; }
  if (!(r && r.ok && typeof r.url === "string")) { W.notice = (r && r.error) || "Could not start buying."; renderWardrobe(); return; }
  W.pendingWear = W.worn;
  if (isNativeHost) notifyHost({ type: "costume", action: "open", url: r.url }); else window.open(r.url, "_blank", "noopener");
  W.waiting = true; W.notice = ""; renderWardrobe();
  watchOwned();
}
/* 결제가 끝나면 펫 서버가 키를 받아 온다. 페이지는 5초마다 10분 동안 본다(서버는 2시간 동안 확인한다) */
function watchOwned() {
  clearInterval(wardWatch);
  const until = Date.now() + 10 * 60 * 1000;
  wardWatch = setInterval(async () => {
    if (Date.now() > until) { clearInterval(wardWatch); return; }
    if (await reloadOwned()) clearInterval(wardWatch);
  }, 5000);
}
async function reloadOwned() {
  if (!(await loadCostumeState())) { renderWardrobe(); return false; }
  W.notice = "";
  // 결제 전에 입어 보던 것을 그대로 입힌다. 브라우저로 가며 상태창이 닫혀 입어 보기가 풀렸어도 산 것은 바로 입는다
  const want = [W.worn, W.pendingWear].find((k) => k && W.owned.has(k));
  if (want) { W.worn = want; window.setCostume(want, true); }
  W.pendingWear = null;
  renderWardrobe();
  return true;
}
function renderWardrobe() {
  paneWardrobe.querySelectorAll(".obj").forEach((b) => {
    const k = b.dataset.k, on = (k === "none" && !W.worn) || W.worn === k, mine = k !== "none" && W.open && W.owned.has(k);
    b.setAttribute("aria-pressed", String(on));
    b.setAttribute("aria-label", WARD_NAMES[k] + (mine ? ", yours" : ""));
    const badge = b.querySelector(".own");
    if (mine && !badge) b.insertAdjacentHTML("beforeend", `<span class="own" aria-hidden="true">${WARD_CHECK}</span>`);
    if (!mine && badge) badge.remove();
  });
  const owned = !!W.worn && W.owned.has(W.worn), trying = !!W.worn && !owned;
  const allMine = ["hat", "scarf", "rudolph"].every((k) => W.owned.has(k));
  paneWardrobe.querySelectorAll(".ward-sub [data-s]").forEach((el) => {
    el.classList.toggle("on", el.dataset.s === (!W.worn ? "pick" : owned ? "wear" : "try"));
  });
  /* 결제 조건은 누르기 전에 보인다(원칙 4). 기간 한정·남은 수량 같은 말은 쓰지 않는다 */
  const fact = W.notice || (W.waiting ? "Finish in your browser. ro picks it up by itself."
    : W.open ? (allMine ? "" : "One-time. All three, on this Mac. No account.") : (trying ? "Keeping costumes isn't open yet." : ""));
  const factEl = document.getElementById("wardFact");
  if (factEl.textContent !== fact) factEl.textContent = fact;
  const keep = document.getElementById("wardKeep");
  keep.hidden = !(trying && W.open && W.price && !W.waiting);
  const label = `Get all 3 · ${W.price}`;
  if (!keep.hidden && keep.dataset.label !== label) { keep.dataset.label = label; keep.textContent = label; }
  paneWardrobe.querySelector(".ward-btns").classList.toggle("off", !W.worn);
}
paneWardrobe.querySelectorAll(".obj").forEach((b) => b.addEventListener("click", (e) => {
  e.stopPropagation();
  const k = b.dataset.k;
  wardWear(k === "none" || W.worn === k ? null : k);   // 한 번 누르면 입고, 다시 누르면 벗는다
}));
document.getElementById("wardOff").addEventListener("click", (e) => { e.stopPropagation(); wardWear(null); });
document.getElementById("wardKeep").addEventListener("click", (e) => { e.stopPropagation(); wardKeep(); });
document.getElementById("wardrobeBtn").addEventListener("click", (e) => { e.stopPropagation(); openWardrobe(); });
document.getElementById("lookBtn").addEventListener("click", (e) => {
  e.stopPropagation();
  const fromKeys = bubble.contains(document.activeElement);
  setPage("look");
  if (fromKeys) (paneSettings.querySelector(".opt-btn.active") || paneSettings.querySelector("button")).focus();
});
document.getElementById("pageBack").addEventListener("click", (e) => {
  e.stopPropagation();
  const fromKeys = bubble.contains(document.activeElement);
  const was = bubble.dataset.page;
  setPage("notes");
  if (fromKeys) document.getElementById(was === "wardrobe" ? "wardrobeBtn" : "lookBtn").focus();
});
setPage("notes");
renderWardrobe();

document.querySelectorAll(".mat-opt").forEach(btn => {
  btn.addEventListener("click", (e) => {
    e.stopPropagation();
    if (materialMode !== btn.dataset.mat) answerWithBody("blink");
    materialMode = btn.dataset.mat;
    updateMaterialUI();
    savePrefs({ material: materialMode });
  });
});

document.querySelectorAll(".theme-opt").forEach(btn => {
  btn.addEventListener("click", (e) => {
    e.stopPropagation();
    if (!btn.classList.contains("active")) answerWithBody("blink");
    // 상태창 색과 ro 색을 한 번에 저장한다(요청 두 개를 따로 보내면 하나가 사라질 수 있었다)
    window.setLookPrefs({ panel: btn.dataset.value, color: btn.dataset.value });
  });
});


window.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  const inside = bubble.contains(document.activeElement);
  setBubbleOpen(false);
  if (inside) petWrap.focus();   // 닫힌 창 안에 포커스를 남기지 않고 연 자리로 돌려준다
});

const MOTION_DEMOS = ["press", "drag", "shake", "drop"];
const ACTION_MS = { breathe: 6000, look_around: 3000, walk: 3900, thinking: 3200, alert: 1100, drowsy: 4800,
                    pet: 2400, success: 1500, failure: 1500 };

window.triggerAction = function(name, durationMs) {
  if (currentAction === "drowsy" && name !== "drowsy") costumeReact("wake");   // 졸다가 깨는 어떤 길이든 코스튬이 같이 깬다
  kickNativeGlass();
  moodFailure = false;
  if (actionTimer) {
    clearTimeout(actionTimer);
    actionTimer = null;
  }
  eyesWrap.style.transform = "";
  clearHeadGaze();
  petWrap.style.removeProperty("--walk-dir");
  petWrap.style.removeProperty("--walk-step");
  walkLean(0, 0);

  for (const act of ALL_ACTIONS) {
    petWrap.classList.remove(`action-${act.replace(/_/g, "-")}`);
  }
  currentAction = name;
  if (name) clearReact();

  if (!name) {
    currentAction = null;
    const meta = MOOD_META[currentMood] || MOOD_META.idle;
    petCaption.textContent = meta.label;
    return { ok: true, cleared: true };
  }

  if (MOTION_DEMOS.includes(name)) {
    const meta = ACTION_META[name];
    if (meta) petCaption.textContent = meta.label;
    if (RoMotion.busy()) { RoMotion.reset(); RoMotion.clearStyles(); }
    RoMotion.demo(name);
    return { ok: true, action: name, duration: 0 };
  }
  const cls = `action-${name.replace(/_/g, "-")}`;
  petWrap.classList.add(cls);

  const meta = ACTION_META[name];
  if (meta) petCaption.textContent = meta.label;

  const dur = (durationMs !== undefined) ? durationMs : (ACTION_MS[name] || 4500);
  if (name === "walk") walkLean(2, dur);
  if (dur > 0) {
    actionTimer = setTimeout(() => {
      window.triggerAction(null);
    }, dur);
  }
  return { ok: true, action: name, duration: dur };
};

var leanTimer = null;
function walkLean(deg, ms) {
  clearTimeout(leanTimer);
  const dir = petWrap.style.getPropertyValue("--walk-dir") === "-1" ? -1 : 1;
  if (!deg) { roBot.style.transition = ""; roBot.style.transform = ""; return; }
  roBot.style.transformOrigin = "50% 100%";
  roBot.style.transition = "transform 0.3s cubic-bezier(.22, 1, .36, 1)";
  roBot.style.transform = `skewX(${(-deg * dir).toFixed(2)}deg)`;
  if (ms > 0) leanTimer = setTimeout(() => { roBot.style.transform = ""; }, Math.max(0, ms - 300));
}

const WANDER_YIELDS = ["look_around", "breathe", "walk", "thinking"];
const hostAmbient = { secure: false, typing: false, music: false };
let scootClearTimer = null;

window.onHostAmbient = function(patch) {
  if (!patch || typeof patch !== "object") return { ...hostAmbient };
  if ("secure" in patch) hostAmbient.secure = !!patch.secure;
  if ("typing" in patch) {
    const was = hostAmbient.typing;
    hostAmbient.typing = !!patch.typing;
    if (was !== hostAmbient.typing) costumeTypingChanged(hostAmbient.typing);
  }
  if ("music" in patch) hostAmbient.music = !!patch.music;

  if ((hostAmbient.typing || hostAmbient.secure) && currentAction === "walk") {
    window.wanderStop();
  }
  if (hostAmbient.secure) {
    petWrap.dataset.secure = "on";
    eyesWrap.style.transform = "";
    clearHeadGaze();
  } else {
    delete petWrap.dataset.secure;
  }
  if (hostAmbient.typing && !hostAmbient.secure) {
    petWrap.dataset.typing = "on";
  } else {
    delete petWrap.dataset.typing;
  }
  if (hostAmbient.music && !hostAmbient.secure && !hostAmbient.typing) {
    petWrap.dataset.music = "on";
  } else {
    delete petWrap.dataset.music;
  }
  kickNativeGlass();
  return { ...hostAmbient };
};

window.petScoot = function(dir, px, jump) {
  const stepDir = dir < 0 ? -1 : 1;
  if (isDrowsy) {
    isDrowsy = false;
    if (currentAction === "drowsy") window.triggerAction(null);
  }
  if (currentAction === "walk") window.wanderStop();
  clearTimeout(scootClearTimer);
  petWrap.style.setProperty("--scoot-dir", String(stepDir));
  petWrap.dataset.scoot = stepDir < 0 ? "left" : "right";
  if (jump) petWrap.dataset.jump = "1"; else delete petWrap.dataset.jump;
  if (!isNativeHost && typeof moveStageBy === "function") {
    moveStageBy(stepDir * (px || 64), 0);
  }
  kickNativeGlass();
  scootClearTimer = setTimeout(() => {
    delete petWrap.dataset.scoot;
    delete petWrap.dataset.jump;
    petWrap.style.removeProperty("--scoot-dir");
    kickNativeGlass();
  }, jump ? 720 : 340);
  return true;
};

window.wanderStep = function(dir, ms, stepMs, leanDeg) {
  if (hostAmbient.typing || hostAmbient.secure) return false;
  if (!bubble.classList.contains("hidden") || isPetHover || RoMotion.busy() || petWrap.hasAttribute("data-react")) return false;
  if (currentAction && !WANDER_YIELDS.includes(currentAction)) return false;
  window.triggerAction("walk", ms);
  petWrap.style.setProperty("--walk-dir", dir < 0 ? "-1" : "1");
  petWrap.style.setProperty("--walk-step", (stepMs || 390) + "ms");
  walkLean(leanDeg || 2, ms);
  return true;
};
window.wanderStop = function() { if (currentAction === "walk") window.triggerAction(null); };

// 흔들기·속도는 점 사이 시간으로 계산한다. evaluateJavaScript가 도착한 시각은 박자가 흔들리므로,
// 호스트가 위치를 잰 시각(hostMs)을 받아 웹 시계로 옮겨 쓴다(가장 빨리 온 표본의 지연을 기준으로).
let dragClockOff = null, dragLastT = 0;
window.onHostDragStart = function(fromPet) { dragClockOff = null; dragLastT = 0; };
window.onHostDragMove = function(x, y, hostMs) {
  let t = performance.now();
  if (typeof hostMs === "number") {
    const off = t - hostMs;
    dragClockOff = dragClockOff === null ? off : Math.min(dragClockOff, off);
    t = Math.max(dragLastT + 0.5, hostMs + dragClockOff);
    dragLastT = t;
  }
  RoMotion.move(x, y, t, true);
};
window.onHostDragShake = function() {};
window.onHostDragEnd = function(moved, fallPx) { RoMotion.up(performance.now(), !!moved, fallPx || 0); };
window.onHostWallBounce = function(dir, speed) { return RoMotion.wallBounce(dir, speed || 600, performance.now()); };
/* 캡션이 펫 창 밖으로 나가 잘리지 않게, 넘친 만큼만 옆으로 민다(가운데에서 시작) */
function fitCaption() {
  petCaption.style.setProperty("--cap-dx", "0px");
  const r = petCaption.getBoundingClientRect(), edge = 4;
  if (!r.width) return;
  const dx = Math.max(0, edge - r.left) - Math.max(0, r.right - (window.innerWidth - edge));
  if (dx) petCaption.style.setProperty("--cap-dx", Math.round(dx) + "px");
}

window.onHostDockProgress = function(p) {
  petWrap.style.setProperty("--dock", p);
  petWrap.classList.toggle("docking", p > 0);
  if (p > 0 && dockCaption === null) {
    dockCaption = petCaption.textContent;
    petCaption.textContent = "Let go: menu bar";   // 작은 크기 창(132px)에도 들어가는 길이
    fitCaption();
  } else if (p === 0 && dockCaption !== null) {
    petCaption.textContent = dockCaption;
    dockCaption = null;
  }
};

window.onHostDocked = function() {
  window.onHostDockProgress(0);
  RoMotion.reset();
  RoMotion.clearStyles();
  window.triggerAction(null);
};

/* 쓰다듬기 */
const STROKE = { minTravelPx: 10, turns: 2, windowMs: 900, idleMs: 450 };
function createStrokeDetector(spec = STROKE) {
  let lastX = null, dir = 0, travel = 0, turns = [];
  return {
    move(x, t) {
      const dx = lastX === null ? 0 : x - lastX;
      lastX = x;
      if (dx) {
        const next = Math.sign(dx);
        if (next !== dir) {
          if (dir && travel >= spec.minTravelPx) turns.push(t);
          dir = next;
          travel = 0;
        }
        travel += Math.abs(dx);
      }
      turns = turns.filter(at => t - at <= spec.windowMs);
      return turns.length >= spec.turns;
    },
    reset() { lastX = null; dir = 0; travel = 0; turns = []; },
  };
}

/* 쓰다듬기 연결 */
let isPetHover = false;
let strokeIdle = null;
const strokeDetector = createStrokeDetector();
function endStroke() {
  clearTimeout(strokeIdle);
  strokeDetector.reset();
  if (!isPetHover) return;
  isPetHover = false;
  if (currentAction === "pet") window.triggerAction(null);
}
function feedStroke(x) {
  if (RoMotion.busy() || !strokeDetector.move(x, performance.now())) return;
  if (!isPetHover) {
    if (currentAction) return;
    isPetHover = true;
    window.triggerAction("pet", 0);
    costumeReact("hover");
  }
  clearTimeout(strokeIdle);
  strokeIdle = setTimeout(endStroke, STROKE.idleMs);
}
layerHead.addEventListener("mousemove", (e) => {
  if (!isNativeHost && !e.buttons) feedStroke(e.clientX);
});
layerHead.addEventListener("mouseleave", endStroke);

window.addEventListener("mousemove", (e) => followPointer(e.clientX, e.clientY));
function clearHeadGaze() {
  layerHead.style.removeProperty("--look-x");
  layerHead.style.removeProperty("--look-y");
  delete petWrap.dataset.gaze;
}
function followPointer(x, y) {
  recordActivity();
  if (hostAmbient.secure || currentMood === "resolved" || currentMood === "recording" || currentMood === "focus") {
    eyesWrap.style.transform = "";
    clearHeadGaze();
    kickNativeGlass();
    return;
  }
  if (isPetHover || currentAction || RoMotion.busy()) return;
  const rect = layerHead.getBoundingClientRect();
  const cx = rect.left + rect.width * 0.68;
  const cy = rect.top + rect.height * 0.5;
  const dx = Math.max(-3.0, Math.min(3.0, (x - cx) / 32));
  const dy = Math.max(-1.8, Math.min(2.0, (y - cy) / 32));
  petWrap.dataset.gaze = "active";
  eyesWrap.style.transform = `translate(${dx}px, calc(-50% + ${dy}px))`;
  layerHead.style.setProperty("--look-x", `${dx * 0.28}px`);
  layerHead.style.setProperty("--look-y", `${dy * 0.28}px`);
  kickNativeGlass();
}

window.onHostPointer = function(x, y) {
  if (x === null) { endStroke(); return; }
  followPointer(x, y);
  const r = layerHead.getBoundingClientRect();
  if (x >= r.left && x <= r.right && y >= r.top && y <= r.bottom) feedStroke(x);
  else endStroke();
};

setInterval(() => {
  if (hostAmbient.secure || currentMood === "resolved" || currentMood === "focus" || currentAction === "pet" || currentAction === "drowsy") return;
  eyeL.classList.add("blink");
  eyeR.classList.add("blink");
  setTimeout(() => {
    eyeL.classList.remove("blink");
    eyeR.classList.remove("blink");
  }, 130);
}, 3800);

let lastUserActivity = Date.now();
let isDrowsy = false;
function recordActivity() {
  lastUserActivity = Date.now();
  if (isDrowsy) wakeUpFromSleep();
}
window.addEventListener("keydown", recordActivity);
window.addEventListener("mousedown", recordActivity);

function wakeUpFromSleep() {
  isDrowsy = false;
  window.triggerAction("alert");
}

setInterval(() => {
  if (isPetHover || currentAction || currentMood !== "idle" || petWrap.hasAttribute("data-react")) return;
  if (!bubble.classList.contains("hidden")) return;
  if (!isDrowsy && (Date.now() - lastUserActivity > 75000)) {
    isDrowsy = true;
    window.triggerAction("drowsy", 0);
  }
}, 4000);

setInterval(() => {
  if (isDrowsy || isPetHover || currentAction || RoMotion.busy() || currentMood !== "idle" || petWrap.hasAttribute("data-react")) return;
  if (Math.random() < 0.40) {
    window.triggerAction("look_around");
  }
}, 16000);

/* 상태창은 늘 시스템 유리다(재질 설정과 무관). 창 자리·모서리·밝기를 호스트에 알려 뒤 화면을 실제로 흐리게 한다 */
var panelGlassSent = "";
function syncPanelGlass() {
  const open = !bubble.classList.contains("hidden");
  const on = !!nativeGlassKind && open;
  document.body.classList.toggle("native-panel-glass", on);
  let msg;
  if (on) {
    const r = bubble.getBoundingClientRect();
    msg = { type: "panelGlass", on: true, rect: [r.left, r.top, r.width, r.height].map(v => Math.round(v * 2) / 2),
            radius: 28, dark: panelIsDark() };
  } else {
    msg = { type: "panelGlass", on: false };
  }
  const key = JSON.stringify(msg);
  if (key === panelGlassSent) return;
  panelGlassSent = key;
  notifyHost(msg);
}
/* 네이티브 유리(Mac 앱): test_pet_glass.py가 이 블록을 그대로 검증한다 */
var nativeGlassKind = "";
var nativeGlassSent;
var nativeGlassFrame;
var nativeGlassTimer;
var nativeGlassActiveAt;
var nativeGlassPoseAt = -Infinity;
window.setNativeGlass = function(kind) {
  nativeGlassKind = (kind === "liquid" || kind === "blur") ? kind : "";
  nativeGlassSent = "";
  kickNativeGlass();
  if (typeof syncPanelGlass === "function") { panelGlassSent = ""; syncPanelGlass(); }
};
function kickNativeGlass() {
  clearTimeout(nativeGlassTimer);
  nativeGlassTimer = null;
  nativeGlassActiveAt = performance.now();
  nativeGlassPoseAt = -Infinity;
  if (!nativeGlassKind || materialMode !== "glass") {
    cancelAnimationFrame(nativeGlassFrame);
    syncNativeGlass();
  } else if (nativeGlassFrame == null) {
    nativeGlassFrame = requestAnimationFrame(syncNativeGlass);
  }
}
for (const event of ["animationstart", "transitionrun"]) {
  document.addEventListener(event, e => { if (petWrap.contains(e.target)) kickNativeGlass(); }, true);
}
window.addEventListener("resize", kickNativeGlass);
function glassPose(el, moving) {
  let rot = 0, sx = 1, sy = 1, op = 1;
  for (let n = el; n && n !== document.body; n = n.parentElement) {
    const cs = getComputedStyle(n);
    if (cs.transform && cs.transform !== "none") {
      const m = new DOMMatrixReadOnly(cs.transform);
      rot += Math.atan2(m.b, m.a) * 180 / Math.PI;
      sx *= Math.hypot(m.a, m.b);
      sy *= Math.hypot(m.c, m.d);
    }
    if (cs.rotate && cs.rotate !== "none") rot += parseFloat(cs.rotate) || 0;
    if (cs.scale && cs.scale !== "none") {
      const [a, b = a] = cs.scale.split(" ").map(parseFloat);
      sx *= a || 1; sy *= b || 1;
    }
    op *= parseFloat(cs.opacity);
  }
  const r = el.getBoundingClientRect();
  const w = el.offsetWidth * sx, h = el.offsetHeight * sy;
  const q = (v, k) => Math.round(v * k) / k;
  const k = moving ? 4 : 2;
  return [q(r.left + r.width / 2 - w / 2, k), q(r.top + r.height / 2 - h / 2, k), q(w, k), q(h, k), q(rot, 10), q(op, 50)];
}
function setNativeGlassClass(on) {
  for (const k of ["liquid", "blur"]) document.body.classList.toggle(`native-glass-${k}`, on && nativeGlassKind === k);
}
function syncNativeGlass(now = performance.now()) {
  nativeGlassFrame = null;
  nativeGlassTimer = null;
  if (!nativeGlassKind || materialMode !== "glass") {
    setNativeGlassClass(false);
    if (nativeGlassSent !== "off") { nativeGlassSent = "off"; notifyHost({ type: "glass", on: false }); }
    return;
  }
  // 춤추는 동안에는 층이 계속 움직인다. 100ms 간격으로 읽으면 네이티브 유리가 뒤처진다
  const moving = (typeof RoMotion !== "undefined" && RoMotion.busy())
    || document.getAnimations().some(a => a.animationName === "musicSwayHead" && a.playState === "running");
  if (!moving && now - nativeGlassPoseAt < 100 && now - nativeGlassActiveAt < 500) {
    nativeGlassTimer = setTimeout(syncNativeGlass, 100 - (now - nativeGlassPoseAt));
    return;
  }
  nativeGlassPoseAt = now;
  let rects = [layerHead, layerBody, layerBase].map(el => glassPose(el, moving));
  if (!rects.every(r => r[2] >= 1 && r[3] >= 1 && r[5] > 0.02)) rects = null;
  setNativeGlassClass(!!rects);
  const dark = glassIsDark();
  const key = rects ? JSON.stringify(rects) + dark : "off";
  const changed = key !== nativeGlassSent;
  if (changed) {
    nativeGlassSent = key;
    notifyHost(rects ? { type: "glass", on: true, rects, dark } : { type: "glass", on: false });
  }
  const animating = document.getAnimations().some(a => a.playState === "running" && petWrap.contains(a.effect?.target));
  if (moving || animating || changed) nativeGlassActiveAt = now;
  if (moving) {
    nativeGlassFrame = requestAnimationFrame(syncNativeGlass);
  } else if (now - nativeGlassActiveAt < 500) {
    nativeGlassTimer = setTimeout(syncNativeGlass, 100);
  } else {
    nativeGlassTimer = setTimeout(syncNativeGlass, 1000);
  }
}
let webDragStart = null;
let webDidDrag = false;
let webLastX = 0;
let webLastDxSign = 0;
let webShakeCount = 0;
let webLastReversal = 0;

let stageX = 0;
let stageY = 0;
function moveStageBy(dx, dy) {
  const prev = [stageX, stageY];
  stageX += dx;
  stageY += dy;
  stage.style.transform = `translate(${stageX}px, ${stageY}px)`;
  const rects = [petWrap, bubble].filter((el) => !el.classList.contains("hidden")).map((el) => el.getBoundingClientRect());
  const hitLeft = rects.some((r) => r.left < 0);
  const hitRight = rects.some((r) => r.right > window.innerWidth);
  if (hitLeft || hitRight || rects.some((r) => r.top < 0 || r.bottom > window.innerHeight)) {
    [stageX, stageY] = prev;
    stage.style.transform = `translate(${stageX}px, ${stageY}px)`;
    if ((hitLeft || hitRight) && Math.abs(dx) >= 4 && typeof RoMotion !== "undefined" && RoMotion.wallBounce) {
      RoMotion.wallBounce(hitLeft ? -1 : 1, Math.max(320, Math.abs(dx) * 60), performance.now());
    }
  }
}

function fitStage() {
  const rects = [petWrap, bubble].filter((el) => !el.classList.contains("hidden")).map((el) => el.getBoundingClientRect());
  if (!rects.length) return;
  const left = Math.min(...rects.map(r => r.left)), right = Math.max(...rects.map(r => r.right));
  const top = Math.min(...rects.map(r => r.top)), bottom = Math.max(...rects.map(r => r.bottom));
  let dx = 0, dy = 0;
  if (left < 0) dx = -left; else if (right > window.innerWidth) dx = Math.max(-left, window.innerWidth - right);
  if (top < 0) dy = -top; else if (bottom > window.innerHeight) dy = Math.max(-top, window.innerHeight - bottom);
  if (dx || dy) {
    stageX += dx;
    stageY += dy;
    stage.style.transform = `translate(${stageX}px, ${stageY}px)`;
  }
}

window.addEventListener("resize", () => { if (!isNativeHost) fitStage(); });

function beginDrag(e, fromPet) {
  if (e.button !== 0) return;
  if (e.target.closest("button") || e.target.closest("input")) return;
  if (fromPet) {
    cancelCostumeBeat();
    endStroke();
    RoMotion.down(performance.now());
  }
  if (isNativeHost) {
    notifyHost({ type: "dragStart", fromPet: !!fromPet });
    return;
  }
  webDragStart = { x: e.screenX, y: e.screenY };
  webLastX = e.screenX;
  webDidDrag = false;
  webShakeCount = 0;
}

petWrap.addEventListener("mousedown", (e) => { clearReact(); beginDrag(e, true); });
bubbleTop.addEventListener("mousedown", (e) => beginDrag(e, false));

window.addEventListener("mousemove", (e) => {
  if (isNativeHost || !webDragStart) return;
  RoMotion.move(e.screenX, e.screenY, performance.now());
  const dx = e.screenX - webDragStart.x;
  const dy = e.screenY - webDragStart.y;
  if (Math.abs(dx) > 7 || Math.abs(dy) > 7) {
    webDidDrag = true;
    webDragStart = { x: e.screenX, y: e.screenY };
    if (isNativeHost) notifyHost({ type: "moveBy", dx, dy });
    else moveStageBy(dx, dy);
  }
});

window.addEventListener("mouseup", () => {
  if (!isNativeHost && webDragStart) RoMotion.up(performance.now(), webDidDrag, 0);
  webDragStart = null;
});

petWrap.addEventListener("click", () => {
  if (isNativeHost || webDidDrag || !RoMotion.consumeClick()) return;
  if (!isDrowsy) costumeReact("poke");
  if (isDrowsy) wakeUpFromSleep();
  if ((RoMotion.state.combo || 1) >= 2) return;  // 250ms 이내 연타 콤보 중에는 상태창을 깜빡이지 않는다
  setBubbleOpen(bubble.classList.contains("hidden"));
});

window.onPetClickFromHost = function() {
  if (!RoMotion.consumeClick()) return;
  if (!isDrowsy) costumeReact("poke");
  if (isDrowsy) wakeUpFromSleep();
  if ((RoMotion.state.combo || 1) >= 2) return;
  setBubbleOpen(bubble.classList.contains("hidden"));
};

async function apiPost(path, body) {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Ro-Token": TOKEN },
    body: JSON.stringify(body || {}),
  });
  if (res.status === 401 || res.status === 403) {
    markStale("Please reopen the pet (the server may have restarted).");
    throw new Error("auth");
  }
  let data;
  try { data = await res.json(); } catch (e) { data = { ok: false, error: `Could not read the response (${res.status})` }; }
  if (!res.ok && data.ok === undefined) data.ok = false;
  return data;
}

// 메뉴의 "Notice my pauses": 첫 실행 질문과 같은 길로 켜고 끈다(원칙 6, 언제든 끌 수 있다)
window.consentFromHost = (on) => apiPost("/api/memory", { op: "first_run", on: !!on }).then(() => refreshState()).catch(() => {});

/* 상태 렌더링 */
let lastHostStatus = "";
let latestState = null;
/* 첫 실행 동의: 네이티브 앱(실제 첫 실행)에서만, 아직 묻지 않았을 때 한 번 상태창을 열어 묻는다.
   브라우저 모드는 #consent로만 본다(개발·시험용). 답하면 꾸미기 화면으로 돌아가고 다시 묻지 않는다 */
const paneConsent = document.getElementById("paneConsent");
let consentShown = false;
function syncConsent(st) {
  const ask = !!(st.moment && st.moment.asked === false) && (isNativeHost || location.hash === "#consent");
  const wasAsking = paneConsent.classList.contains("active");
  paneConsent.classList.toggle("active", ask);
  if (ask) { for (const pane of Object.values(PAGES)) pane.classList.remove("active"); bubble.dataset.page = "notes"; }
  else if (wasAsking) setPage("notes");
  if (ask && !consentShown) { consentShown = true; setBubbleOpen(true); }
}
async function answerConsent(on) {
  try { await apiPost("/api/memory", { op: "first_run", on }); } catch (err) {}
  paneConsent.classList.remove("active");
  setPage("notes");
  refreshState();
}
document.getElementById("consentYes").addEventListener("click", (e) => { e.stopPropagation(); answerConsent(true); });
document.getElementById("consentNo").addEventListener("click", (e) => { e.stopPropagation(); answerConsent(false); });

function applyState(st) {
  latestState = st;
  syncConsent(st);
  const hostStatus = { type: "status", listening: !!(st.moment && (st.moment.on || st.moment.nudges)) };
  if (JSON.stringify(hostStatus) !== lastHostStatus) {
    lastHostStatus = JSON.stringify(hostStatus);
    notifyHost(hostStatus);
  }
  const locked = Date.now() < previewLockUntil;
  if (!locked) {
    currentMood = st.mood;
    if (currentMood === "recording" || currentMood === "resolved" || currentMood === "focus") {
      eyesWrap.style.transform = "";
    }
    setMoodClass(st.mood);
    updatePetCaption();
    if (moodFailure && st.mood !== "anxious" && currentAction === "failure") window.triggerAction(null);
    if (RoMotion.busy()) {
      // keep motion intact
    } else if (st.action && st.action !== currentAction) {
      window.triggerAction(st.action, 4500);
    } else if (!currentAction) {
      if (st.mood === "resolved") {
        window.triggerAction("success", 4000);
      } else if (st.mood === "anxious") {
        window.triggerAction("failure", 0);
        moodFailure = true;
      }
    }
  }

  applyAmbient(st);
}

/* 상태 폴링: test_pet_layout.py PetBlurTest가 이 블록을 그대로 검증한다 */
let pollGeneration = 0;
let pollController = null;
let stateVersion = null;
const OPEN_POLL_MS = 2000;
function setPollRate(fast) {
  return refreshState(!fast);
}

let lastStateOk = 0;
function markStale(why) {
  const at = lastStateOk ? new Date(lastStateOk).toTimeString().slice(0, 5) : "--:--";
  staleBanner.textContent = `Update failed · showing data as of ${at}. ${why || "Retrying shortly."}`;
  staleBanner.hidden = false;
}
async function refreshState(wait = false) {
  clearTimeout(window._poll);
  window._poll = null;
  const generation = ++pollGeneration;
  if (pollController) pollController.abort();
  pollController = new AbortController();
  let ok = false;
  try {
    const query = wait && stateVersion ? `?wait=${encodeURIComponent(stateVersion)}` : "";
    const res = await fetch("/api/state" + query, {
      headers: { "X-Ro-Token": TOKEN }, signal: pollController.signal
    });
    if (generation !== pollGeneration) return;
    if (!res.ok) {
      markStale(res.status === 403 ? "Please reopen the pet (the server may have restarted)." : `Server error ${res.status}`);
      return;
    }
    const st = await res.json();
    if (generation !== pollGeneration) return;
    stateVersion = st.version;
    lastStateOk = Date.now();
    staleBanner.hidden = true;
    applyState(st);
    ok = true;
  } catch (err) {
    if (generation !== pollGeneration || err.name === "AbortError") return;
    markStale("Could not reach the local server.");
  } finally {
    if (generation === pollGeneration) {
      const closed = bubble.classList.contains("hidden");
      window._poll = setTimeout(() => refreshState(closed), ok ? (closed ? 0 : OPEN_POLL_MS) : 2000);
    }
  }
}

/* ===== 모션 엔진: 07 누름 · 08 잡기·끌기 · 09 흔들기 · 10 놓기 =====
   시간(ms)을 인자로 받는 결정적 상태기계다. 실제 구동은 rAF가, 테스트는 advance(t)가 맡는다. */
const RoMotion = (() => {
  const SPEC = {
    press: { ms: 80, sx: 1.08, sy: 0.86, rel: [600, 15], delay: [60, 30, 0], happyAfter: 240, happyMs: 600, doneMs: 1000,
             comboWindowMs: 250, maxCombo: 6 },
    // 세게 흔들어도 몸이 펫 창(176×168) 밖으로 나가 잘리지 않게 움직임을 작게 묶는다
    grab: { holdMs: 300, moveStart: 8, hang: [5, 17], hangSpring: [400, 24], follow: [1.0, 0.35, 0.2], damping: 0.65, tilt: 0.25, tiltMax: 4,
            maxLag: 12, wobbleDeg: 1.4, wobbleHz: 1.5 },
    shake: { reversals: 3, windowMs: 1000, speed: 1200, spring: [180, 8], maxRot: 4, dizzyAfter: Infinity, dizzyMs: 0, landDizzyMs: 1200,
             spinMs: 600, endGap: 450, calmMs: 900, stopSpeed: 150, stopMs: 100, calmDamping: 12, keepRatio: 0.5, slowWindow: 120 },
    /* 놓은 자리에서 크게 떨어지지 않게 낙하는 최대 24px. 짧게 떨어지니 착지도 살짝만 눌린다 */
    drop: { g: 2400, maxFall: 24, stretch: [0.94, 1.08], landMs: 90, land: [1.07, 0.9], bounce: 0.2,
            bounceSpring: [500, 18], stack: [0, 60, 120], restMs: 360, fadeMs: 150 },
    wall: { hitMs: 70, sx: 0.86, sy: 1.09, rel: [560, 16], stack: [0, 35, 70], restMs: 340, fadeMs: 120 },
    gap: 1,
  };
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  const lerp = (a, b, t) => a + (b - a) * t;
  const SC = (px) => px * petScale;  // 창 안에서 움직이는 px 진폭은 펫 크기를 따른다(small에서 창 밖으로 잘리지 않게)
  const powerOut = (t, p = 2) => 1 - Math.pow(1 - clamp(t, 0, 1), p);

  /* 질량 1, spring(stiffness, damping)의 단위 스텝 응답(0→1, 오버슈트 포함) */
  function springStep(k, c, sec) {
    if (sec <= 0) return 0;
    const w0 = Math.sqrt(k), z = c / (2 * w0);
    if (z < 1) {
      const wd = w0 * Math.sqrt(1 - z * z);
      return 1 - Math.exp(-z * w0 * sec) * (Math.cos(wd * sec) + (z * w0 / wd) * Math.sin(wd * sec));
    }
    if (z === 1) return 1 - Math.exp(-w0 * sec) * (1 + w0 * sec);
    const s = Math.sqrt(z * z - 1), r1 = -w0 * (z - s), r2 = -w0 * (z + s);
    return 1 - (r2 * Math.exp(r1 * sec) - r1 * Math.exp(r2 * sec)) / (r2 - r1);
  }
  /* 임펄스 응답의 첫 마루를 1로 정규화한 한 번의 튕김(0→1→0) */
  const [BK, BC] = SPEC.drop.bounceSpring;
  const BW0 = Math.sqrt(BK), BZ = BC / (2 * BW0), BWD = BW0 * Math.sqrt(1 - BZ * BZ);
  const BHALF = Math.PI / BWD;
  let BPEAK = 0;
  for (let i = 0; i <= 200; i++) { const s = i / 200 * BHALF; BPEAK = Math.max(BPEAK, Math.exp(-BZ * BW0 * s) * Math.sin(BWD * s)); }
  const bounce1 = (sec) => (sec <= 0 || sec >= BHALF) ? 0 : Math.exp(-BZ * BW0 * sec) * Math.sin(BWD * sec) / BPEAK;

  let S;
  let dims = null;
  let manual = false;
  let raf = null;
  const now = () => performance.now();
  const reducedNow = () => !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);

  const mkPos = (x, y) => ({ x, y, vx: 0, vy: 0 });
  function reset() {
    S = { phase: "idle", downAt: null, upAt: null, grabAt: null, grabbed: false, tap: false,
          combo: 0, fromScale: [[1, 1], [1, 1], [1, 1]], targetScale: [SPEC.press.sx, SPEC.press.sy],
          wallAt: null, wallDir: 0, wallSpeed: 0,
          anchor: null, head: { x: 0, y: 0 }, pos: [mkPos(0, 0), mkPos(0, 0), mkPos(0, 0)],
          vx: 0, vy: 0, lastMoveT: null, peak: 0, sign: 0, revs: [], tau: 80,
          shakeActive: false, shakeStart: null, shakeLast: -1e9, shakeEnd: null, dizzyFrom: 0, dizzyUntil: 0, sg: 0, slowSince: null,
          hist: [], osc: [{ th: 0, w: 0 }, { th: 0, w: 0 }, { th: 0, w: 0 }], simT: 0,
          dropAt: null, fall: 0, tFall: 0.1, L0: null, reduced: false };
  }
  reset();

  function measure() {
    const bot = document.getElementById("roBot");
    const els = [layerHead, layerBody, layerBase];
    if (!bot || !els[0]) { dims = null; return; }
    dims = els.map(e => {
      const cs = getComputedStyle(e);
      return { x: e.offsetLeft, y: e.offsetTop, w: parseFloat(cs.width) || e.offsetWidth, h: parseFloat(cs.height) || e.offsetHeight };
    });
  }

  function down(t) {
    const prevRef = S && !S.grabbed ? (S.upAt ?? S.downAt) : null;
    const canCombo = S && (S.phase === "press" || S.combo >= 1) && !S.grabbed
                     && prevRef != null && (t - prevRef) >= 0 && (t - prevRef) <= SPEC.press.comboWindowMs;
    const startScales = canCombo
      ? [0, 1, 2].map(i => pressScale(t, SPEC.press.delay[i], i))
      : [[1, 1], [1, 1], [1, 1]];
    const nextCombo = canCombo ? Math.min((S.combo || 1) + 1, SPEC.press.maxCombo) : 1;
    reset();
    S.combo = nextCombo;
    S.fromScale = startScales;
    S.targetScale = [
      SPEC.press.sx + (nextCombo - 1) * 0.022,
      SPEC.press.sy - (nextCombo - 1) * 0.020,
    ];
    S.reduced = reducedNow();
    measure();
    S.phase = "press";
    S.downAt = t;
    S.simT = t;
    if (!manual) {
      petWrap.dataset.motion = "press";
      petWrap.dataset.eyes = "squint";
    }
    ensureLoop();
  }

  function wallBounce(dir, speed = 600, t = now()) {
    const d = dir < 0 ? -1 : 1;
    if (S.phase === "idle") {
      reset();
      S.reduced = reducedNow();
      measure();
      S.phase = "wall";
      S.simT = t;
      if (!manual) {
        petWrap.dataset.motion = "wall";
        petWrap.dataset.eyes = "squint";
      }
    }
    S.wallAt = t;
    S.wallDir = d;
    S.wallSpeed = clamp(speed || 600, 260, 1800);
    ensureLoop();
    return true;
  }

  function enterGrab(t) {
    S.phase = "grab";
    S.grabAt = t;
    S.grabbed = true;
    S.upAt = t;                       // 눌림은 스프링으로 풀린다
    S.pos = S.pos.map(() => mkPos(S.head.x, S.head.y));
  }

  function pushReversal(t) {
    S.revs.push(t);
    S.revs = S.revs.filter(r => t - r <= SPEC.shake.windowMs);
    if (S.revs.length >= 2) {
      const iv = S.revs[S.revs.length - 1] - S.revs[S.revs.length - 2];
      S.tau = clamp(iv * 0.667, 40, 160);   // 층별 위상 120° 차이
    }
    if (S.revs.length >= SPEC.shake.reversals) {
      if (!S.shakeActive) { S.shakeActive = true; S.shakeStart = S.shakeStart ?? t; }
      S.shakeLast = t;
    }
  }

  function move(x, y, t, force = false) {
    if (S.phase === "idle" || S.phase === "drop") return;
    advance(t);
    if (S.phase === "press") {
      if (S.upAt != null) return;
      if (!S.anchor) S.anchor = { x, y };
      S.head = { x, y };
      if (force || Math.hypot(x - S.anchor.x, y - S.anchor.y) > SPEC.grab.moveStart) { enterGrab(t); S.head = { x, y }; S.pos = S.pos.map(() => mkPos(x, y)); S.lastMoveT = t; }
      return;
    }
    const dtm = Math.max(1, t - (S.lastMoveT ?? t - 16));
    const rawX = (x - S.head.x) / dtm * 1000, rawY = (y - S.head.y) / dtm * 1000;
    S.vx = 0.5 * S.vx + 0.5 * rawX;
    S.vy = 0.5 * S.vy + 0.5 * rawY;
    S.head = { x, y };
    S.lastMoveT = t;
    S.hist.push({ t, v: S.vx });
    while (S.hist.length && t - S.hist[0].t > 1500) S.hist.shift();
    const sign = S.vx > 60 ? 1 : S.vx < -60 ? -1 : 0;
    if (sign !== 0) {
      if (S.sign !== 0 && sign !== S.sign) {
        if (S.peak >= SPEC.shake.speed * (S.shakeActive ? SPEC.shake.keepRatio : 1)) pushReversal(t);
        S.peak = 0;
      }
      S.sign = sign;
      S.peak = Math.max(S.peak, Math.abs(S.vx));
    }
  }

  function up(t, moved = false, fall = 0) {
    if (S.phase === "idle") return;
    advance(t);
    if (S.phase === "press") {
      if (S.upAt == null) { S.upAt = t; S.tap = true; }
      return;
    }
    if (S.phase === "grab") startDrop(t, fall);
  }

  function startDrop(t, fall) {
    S.L0 = grabLayers(t);                              // 놓는 순간의 매달린 자세를 기억한다
    // 흔드는 동안은 찡그리기만 하고, 흔들다 놓으면 착지한 순간부터 눈이 돈다
    const shaken = S.shakeActive || (S.shakeEnd != null && t - S.shakeEnd <= SPEC.shake.endGap);
    if (S.shakeActive) { S.shakeActive = false; S.shakeEnd = S.shakeLast; }
    if (S.shakeEnd != null && S.shakeLast - S.shakeStart >= SPEC.shake.dizzyAfter) S.dizzyUntil = Math.max(S.dizzyUntil, t + SPEC.shake.dizzyMs);
    S.phase = "drop";
    S.dropAt = t;
    S.fall = clamp(fall, 0, SPEC.drop.maxFall);
    S.tFall = S.fall > 0.5 ? Math.max(0.04, Math.sqrt(2 * S.fall / SPEC.drop.g)) : 0.1;
    if (shaken) {
      S.dizzyFrom = t + S.tFall * 1000;
      S.dizzyUntil = Math.max(S.dizzyUntil, S.dizzyFrom + SPEC.shake.landDizzyMs);
    }
  }

  function stepSim(cur, dt) {
    // 체인: 프레임당 추종률 k의 정상 지연(τ)을 유지하면서, 멈출 때 관성으로 살짝 넘어가도록 감쇠 스프링으로 푼다
    const f = SPEC.grab.follow, Z = SPEC.grab.damping, sec = dt / 1000;
    for (let i = 1; i < 3; i++) {
      const w = 2 * Z / (0.016667 / -Math.log(1 - f[i]));
      const p = S.pos[i];
      p.vx += (w * w * (S.head.x - p.x) - 2 * Z * w * p.vx) * sec;
      p.vy += (w * w * (S.head.y - p.y) - 2 * Z * w * p.vy) * sec;
      p.x += p.vx * sec;
      p.y += p.vy * sec;
    }
    S.pos[0] = mkPos(S.head.x, S.head.y);
    const gate = S.shakeActive || (S.shakeEnd != null && cur - S.shakeEnd < SPEC.shake.calmMs) ? 1 : 0;
    const [k, c0] = SPEC.shake.spring;
    const c = S.shakeActive ? c0 : SPEC.shake.calmDamping;      // 멈춘 뒤엔 900ms 안에 가라앉도록 조금 더 감쇠
    S.sg += ((S.shakeActive ? 1 : 0) - S.sg) * (1 - Math.exp(-dt / (S.shakeActive ? 40 : 150)));
    for (let i = 0; i < 3; i++) {
      const u = gate ? clamp(velAt(cur - i * S.tau) / SPEC.shake.speed, -1, 1) * SPEC.shake.maxRot : 0;
      const o = S.osc[i];
      o.w += (k * (u - o.th) - c * o.w) * dt / 1000;
      o.th += o.w * dt / 1000;
    }
  }

  /* 최근 slowWindow(ms) 안의 가장 빠른 속도. 방향이 바뀌는 순간 속도가 0을 지나도 멈춘 것으로 보지 않는다 */
  function recentSpeed(t) {
    let m = Math.abs(velAt(t));
    for (let i = S.hist.length - 1; i >= 0 && t - S.hist[i].t <= SPEC.shake.slowWindow; i--) m = Math.max(m, Math.abs(S.hist[i].v));
    return t - (S.lastMoveT ?? -1e9) > SPEC.shake.slowWindow ? Math.abs(velAt(t)) : m;
  }

  function velAt(t) {
    const h = S.hist;
    if (!h.length) return 0;
    if (t >= h[h.length - 1].t) return t - h[h.length - 1].t > 120 ? 0 : h[h.length - 1].v;
    for (let i = h.length - 1; i >= 0; i--) if (h[i].t <= t) return h[i].v;
    return 0;
  }

  function advance(t) {
    if (S.phase === "idle") return;
    if (S.phase === "press" && S.upAt == null && t - S.downAt >= SPEC.grab.holdMs) enterGrab(t);
    if (S.shakeActive) {
      if (recentSpeed(t) < SPEC.shake.stopSpeed) { if (S.slowSince == null) S.slowSince = t; } else S.slowSince = null;
    }
    const stopped = S.shakeActive && S.slowSince != null && t - S.slowSince >= SPEC.shake.stopMs;
    if (S.shakeActive && (stopped || t - S.shakeLast > SPEC.shake.endGap)) {
      S.shakeActive = false;
      S.shakeEnd = S.shakeLast;
      if (S.shakeLast - S.shakeStart >= SPEC.shake.dizzyAfter) S.dizzyUntil = S.shakeEnd + SPEC.shake.dizzyMs;
      S.shakeStart = null; S.revs = [];
    }
    let cur = S.simT;
    while (cur < t) { const dt = Math.min(4, t - cur); cur += dt; stepSim(cur, dt); }
    S.simT = Math.max(S.simT, t);
    const P = SPEC.press, D = SPEC.drop, W = SPEC.wall;
    if (S.phase === "press" && S.upAt != null && !S.grabbed && t > S.upAt + P.doneMs) S.phase = "idle";
    if (S.phase === "wall" && S.wallAt != null && t > S.wallAt + (S.reduced ? W.fadeMs : W.hitMs + W.restMs)) {
      S.phase = "idle";
      S.wallAt = null;
    }
    if (S.phase === "drop") {
      const end = S.reduced ? D.fadeMs : S.tFall * 1000 + D.landMs + D.restMs;
      if (t > S.dropAt + end && t > S.dizzyUntil) S.phase = "idle";
    }
  }

  /* 누름 스케일: 80ms power2.out → 뗄 때 spring(600,15) (층마다 지연, 250ms 이내 연타 시 현재 스케일에서 연속 이어짐) */
  function pressScale(t, delay, idx = 2) {
    if (S.downAt == null) return [1, 1];
    const [fsx, fsy] = (S.fromScale && S.fromScale[idx]) || [1, 1];
    const [tsx, tsy] = S.targetScale || [SPEC.press.sx, SPEC.press.sy];
    const tt = t - delay;
    if (tt < S.downAt) return [fsx, fsy];
    const P = SPEC.press;
    const held = (S.upAt == null || tt < S.upAt) ? tt - S.downAt : S.upAt - S.downAt;
    const p = powerOut(held / P.ms);
    const sx = lerp(fsx, tsx, p), sy = lerp(fsy, tsy, p);
    if (S.upAt == null || tt < S.upAt) return [sx, sy];
    const r = springStep(P.rel[0], P.rel[1], (tt - S.upAt) / 1000);
    return [lerp(sx, 1, r), lerp(sy, 1, r)];
  }

  function grabLayers(t) {
    const G = SPEC.grab;
    const L = [0, 1, 2].map(() => ({ tx: 0, ty: 0, rot: 0 }));
    if (S.reduced) return L;
    const h = springStep(G.hangSpring[0], G.hangSpring[1], (t - S.grabAt) / 1000);
    L[1].ty = SC(G.hang[0]) * h;
    L[2].ty = SC(G.hang[1]) * h;
    for (let i = 1; i < 3; i++) {
      L[i].tx = clamp(S.pos[i].x - S.head.x, -SC(G.maxLag), SC(G.maxLag));
      L[i].ty += clamp(S.pos[i].y - S.head.y, -SC(G.maxLag), SC(G.maxLag));
    }
    const calm = 1 - S.sg;                                        // 흔드는 동안엔 끌기 기울기·매달림 흔들림을 끈다
    const tilt = clamp(L[2].tx / petScale * G.tilt, -G.tiltMax, G.tiltMax) * calm;
    L[2].rot = tilt;
    L[1].rot = tilt * 0.5;
    const wob = G.wobbleDeg * calm * clamp((t - S.grabAt) / 300, 0, 1) * Math.exp(-Math.hypot(S.vx, S.vy) / 600);
    for (let i = 0; i < 3; i++) {
      L[i].rot += wob * Math.sin(2 * Math.PI * G.wobbleHz * (t - S.grabAt) / 1000 + i * 1.3);
      L[i].rot += S.osc[i].th;
      L[i].rot = clamp(L[i].rot, -SPEC.shake.maxRot, SPEC.shake.maxRot);   // 층 회전 최대 4°
    }
    return L;
  }

  function separate(L) {
    if (!dims) return;
    const oy = dims[2].y + dims[2].h;
    const ext = (i) => {                                          // 회전·스케일된 층의 세로 반높이
      const r = Math.abs(L[i].rot) * Math.PI / 180;
      return (dims[i].h * L[i].sy * Math.cos(r) + dims[i].w * L[i].sx * Math.sin(r)) / 2;
    };
    const center = (i) => {                                       // apply()와 같은 변환으로 옮겨진 중심 y
      const cy = dims[i].y + dims[i].h / 2;
      return cy + L[i].ty + (L[i].sy - 1) * (cy - oy);
    };
    for (let i = 1; i < 3; i++) {
      const need = center(i - 1) + ext(i - 1) + ext(i) + SPEC.gap;
      const c = center(i);
      if (c < need) L[i].ty += need - c;
    }
  }

  function eyesAt(t) {
    const D = SPEC.drop, P = SPEC.press, K = SPEC.shake, W = SPEC.wall;
    const swirl = (S.shakeActive && S.shakeStart != null && t - S.shakeStart >= K.dizzyAfter) || (t >= S.dizzyFrom && t < S.dizzyUntil);
    if (S.reduced && swirl) return S.shakeActive ? "squint" : "big";
    if (S.phase === "wall" && S.wallAt != null) {
      const we = t - S.wallAt;
      return we < W.hitMs + 50 ? "squint" : we < W.hitMs + 220 ? "big" : "";
    }
    if (S.phase === "grab") {
      if (swirl) return "swirl";
      if (S.shakeActive || (S.wallAt != null && t - S.wallAt < W.hitMs + 60)) return "squint";
      return "big";
    }
    if (S.phase === "drop") {
      if (swirl) return "swirl";
      const tt = t - S.dropAt, tl = S.tFall * 1000;
      if (S.reduced) return "";
      if (tt < tl) return "big";
      const a = tt - tl;
      return a < 110 ? "squint" : a < 260 ? "" : a < 380 ? "dash" : "";
    }
    if (S.phase === "press") {
      if (t <= S.downAt) return S.combo >= 2 ? "squint" : "";
      if (S.upAt == null || t < S.upAt) return "squint";
      if (!S.tap) return "";
      const a = t - S.upAt;
      return a < P.happyAfter ? "big" : (a < P.happyAfter + P.happyMs ? "happy" : "");
    }
    return "";
  }

  function applyWallOverlay(P, t) {
    const W = SPEC.wall;
    if (S.wallAt == null || S.reduced) return;
    const elapsed = t - S.wallAt;
    if (elapsed < 0 || elapsed > W.hitMs + W.restMs) return;
    const hop = Math.min(14, S.wallSpeed * 0.01) * petScale;
    for (let i = 0; i < 3; i++) {
      const le = elapsed - W.stack[i];
      if (le <= 0) continue;
      if (le < W.hitMs) {
        const p = powerOut(le / W.hitMs);
        P.l[i].sx *= lerp(1, W.sx, p);
        P.l[i].sy *= lerp(1, W.sy, p);
        P.l[i].tx += S.wallDir * 2.5 * petScale * p;
      } else {
        const ar = (le - W.hitMs) / 1000;
        const r = springStep(W.rel[0], W.rel[1], ar);
        P.l[i].sx *= lerp(W.sx, 1, r);
        P.l[i].sy *= lerp(W.sy, 1, r);
        P.l[i].tx += lerp(S.wallDir * 2.5 * petScale, 0, Math.min(1, ar * 12)) - S.wallDir * hop * bounce1(ar);
      }
    }
  }

  function pose(t) {
    const P = { l: [0, 1, 2].map(() => ({ tx: 0, ty: 0, sx: 1, sy: 1, rot: 0 })), op: 1, eyes: { shape: "", lx: 0, ly: 0 }, streak: { o: 0, w: 12, dir: -1 } };
    if (S.phase === "idle") return P;
    const D = SPEC.drop;
    P.eyes.shape = eyesAt(t);
    if (S.phase === "wall") {
      applyWallOverlay(P, t);
      return P;
    }
    if (S.phase === "press" || S.phase === "grab") {
      if (!S.reduced) {
        for (let i = 0; i < 3; i++) {
          const s = pressScale(t, SPEC.press.delay[i], i);
          P.l[i].sx = s[0];
          P.l[i].sy = s[1];
          if (S.phase === "press" && S.combo >= 3 && S.upAt != null && t > S.upAt) {
            P.l[i].ty = -Math.min(7, (S.combo - 2) * 2.0) * petScale * bounce1((t - S.upAt - SPEC.press.delay[i]) / 1000);
          }
        }
      }
      if (S.phase === "grab") {
        const L = grabLayers(t);
        for (let i = 0; i < 3; i++) Object.assign(P.l[i], L[i]);
        applyWallOverlay(P, t);
        separate(P.l);
        if (P.eyes.shape === "big") { P.eyes.lx = clamp(S.vx / 900, -1, 1) * 3; P.eyes.ly = clamp(S.vy / 900, -1, 1) * 2; }
      }
      return P;
    }
    // drop
    const tt = (t - S.dropAt) / 1000;
    if (S.reduced) { P.op = lerp(0.4, 1, clamp(tt * 1000 / D.fadeMs, 0, 1)); return P; }
    if (tt < S.tFall) {
      const h = 1 - Math.pow(tt / S.tFall, 2);                 // 중력: 거리 ∝ t²
      const b = powerOut(tt * 1000 / 60);
      for (let i = 0; i < 3; i++) {
        P.l[i].tx = S.L0[i].tx * h; P.l[i].ty = S.L0[i].ty * h; P.l[i].rot = S.L0[i].rot * h;
        P.l[i].sx = lerp(1, D.stretch[0], b); P.l[i].sy = lerp(1, D.stretch[1], b);
      }
      return P;
    }
    const a = tt - S.tFall;                                   // 착지 후 경과(초)
    const hop = D.bounce * Math.max(S.fall, 24);
    for (let i = 0; i < 3; i++) {
      if (a * 1000 < D.landMs) {
        const p = powerOut(a * 1000 / D.landMs);
        P.l[i].sx = lerp(D.stretch[0], D.land[0], p); P.l[i].sy = lerp(D.stretch[1], D.land[1], p);
      } else {
        const ab = a - D.landMs / 1000;
        const r = springStep(BK, BC, ab - D.stack[i] / 1000);
        P.l[i].sx = lerp(D.land[0], 1, r); P.l[i].sy = lerp(D.land[1], 1, r);
        P.l[i].ty = -hop * bounce1(ab - Math.max(0, D.stack[i] / 1000 - 0.0));
      }
    }
    applyWallOverlay(P, t);
    return P;
  }

  function apply(P) {
    if (!dims) measure();
    const bot = document.getElementById("roBot");
    if (!bot || !dims) return;
    const els = [layerHead, layerBody, layerBase];
    const ox = dims[2].x + dims[2].w / 2, oy = dims[2].y + dims[2].h;
    els.forEach((el, i) => {
      const l = P.l[i], d = dims[i];
      const cx = d.x + d.w / 2, cy = d.y + d.h / 2;
      const tx = l.tx + (l.sx - 1) * (cx - ox), ty = l.ty + (l.sy - 1) * (cy - oy);
      el.style.translate = `${tx.toFixed(2)}px ${ty.toFixed(2)}px`;
      el.style.rotate = `${l.rot.toFixed(2)}deg`;
      el.style.scale = `${l.sx.toFixed(4)} ${l.sy.toFixed(4)}`;
      // 유리 속 풍경은 몸이 가는 반대쪽으로 밀리고, 기울면 옆으로, 눌리면 위아래로 출렁인다
      el.style.setProperty("--gx", `${clamp(-0.6 * tx - 1.2 * l.rot, -10, 10).toFixed(2)}px`);
      el.style.setProperty("--gy", `${clamp(-0.6 * ty + 30 * (1 - l.sy), -8, 8).toFixed(2)}px`);
    });
    bot.style.opacity = P.op === 1 ? "" : String(P.op);
    const st = document.getElementById("streak");
    if (st) {
      st.style.opacity = P.streak.o.toFixed(2);
      st.style.width = P.streak.w.toFixed(1) + "px";
      const hx = dims[0].x + P.l[0].tx, hy = dims[0].y + dims[0].h * 0.38 + P.l[0].ty;
      st.style.left = (P.streak.dir < 0 ? hx - P.streak.w - 6 : hx + dims[0].w + 6).toFixed(1) + "px";
      st.style.top = hy.toFixed(1) + "px";
    }
    petWrap.dataset.eyes = P.eyes.shape;
    eyesWrap.style.translate = (P.eyes.lx || P.eyes.ly) ? `${P.eyes.lx.toFixed(2)}px ${P.eyes.ly.toFixed(2)}px` : "";
    petWrap.dataset.motion = S.phase;
    costumeSway(S.vx || 0, now());   // 창이 움직이는 속도(px/s)
    kickNativeGlass();
  }

  function clearStyles() {
    [layerHead, layerBody, layerBase].forEach(el => {
      el.style.translate = ""; el.style.rotate = ""; el.style.scale = "";
      el.style.removeProperty("--gx"); el.style.removeProperty("--gy");
    });
    const bot = document.getElementById("roBot");
    if (bot) bot.style.opacity = "";
    const st = document.getElementById("streak");
    if (st) st.style.opacity = "";
    eyesWrap.style.translate = "";
    delete petWrap.dataset.eyes;
    delete petWrap.dataset.motion;
    costumeSway(null);
    kickNativeGlass();
  }

  function loop() {
    const t = now();
    advance(t);
    apply(pose(t));
    if (S.phase !== "idle") raf = requestAnimationFrame(loop);
    else { raf = null; clearStyles(); if (api.onIdle) api.onIdle(); }
  }
  function ensureLoop() {
    kickNativeGlass();
    if (!manual && raf == null) raf = requestAnimationFrame(loop);
  }

  /* 네이티브 메뉴의 미리보기용 합성 입력 */
  let demoTimer = null;
  function demo(name, done) {
    clearInterval(demoTimer);
    const t0 = now();
    down(t0);
    const plan = {
      press: { upAt: 90, end: 90 },
      drag: { moveFrom: 340, upAt: 1900, path: (s) => ({ x: 150 * Math.sin(s * 2.2), y: 18 * Math.sin(s * 1.1) }) },
      shake: { moveFrom: 340, upAt: 2600, path: (s) => ({ x: 60 * Math.sin(s * 2 * Math.PI * 4), y: 0 }) },
      drop: { moveFrom: 1e9, upAt: 450, fall: 60 },
    }[name];
    if (!plan) return false;
    demoTimer = setInterval(() => {
      const t = now(), e = t - t0;
      if (plan.moveFrom != null && e >= plan.moveFrom) { const p = plan.path ? plan.path((e - plan.moveFrom) / 1000) : { x: 0, y: 0 }; move(p.x, p.y, t); }
      if (e >= plan.upAt) { clearInterval(demoTimer); up(t, true, plan.fall || 0); if (done) done(); }
    }, 8);
    return true;
  }

  const api = {
    SPEC, springStep, bounce1, down, move, up, wallBounce, advance, pose, apply, demo, reset, clearStyles,
    get state() { return S; },
    set manual(v) { manual = !!v; },
    busy: () => S.phase !== "idle",
    consumeClick: () => { const g = S.grabbed; S.grabbed = false; return !g; },
  };
  return api;
})();

RoMotion.onIdle = () => { if (MOTION_DEMOS.includes(currentAction)) window.triggerAction(null); };

/* ===== 공용 DOM 헬퍼 · 앰비언트 · 드래그 앤 드롭 ===== */
const attnDot = document.getElementById("attnDot");
const muteBadge = document.getElementById("muteBadge");
const toastEl = document.getElementById("toast");
let ambient = null;
let dropActive = false;

function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (k === "class") el.className = v;
    else if (k === "text") el.textContent = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) el.setAttribute(k, v === true ? "" : v);
  }
  kids.flat().forEach(c => c != null && el.append(c));
  return el;
}
function fill(el, ...kids) {
  el.replaceChildren(...kids.flat().filter(c => c != null && c !== false));
  return el;
}

function applyAmbient(st) {
  ambient = st.ambient || null;
  if (!ambient) return;
  petWrap.classList.toggle("focus-mode", ambient.focus);
  if (petWrap.classList.toggle("drop-ready", dropActive)) fitCaption();
  attnDot.hidden = !ambient.attention;
  muteBadge.hidden = !(ambient.focus && ambient.held > 0);
  muteBadge.querySelector("span").textContent = ambient.held;
  muteBadge.setAttribute("aria-label", `알림 ${ambient.held}건 모아둠`);
  petWrap.setAttribute("aria-label", `ro · ${ambient.focus ? "Focus mode" : ambient.label}${ambient.attention ? " · Attention" : ""}`);
  if (!currentAction && Date.now() >= previewLockUntil) {
    petCaption.textContent = dropActive ? "놓으면 메모해 둘게요" : (ambient.focus ? "집중 모드" : ambient.label);
  }
}

async function toggleFocusState() {
  await apiPost("/api/focus", { on: !(ambient && ambient.focus) });
  await refreshState();
}
window.toggleFocusFromHost = toggleFocusState;

window.openPaletteFromHost = function() { setBubbleOpen(true); };

let toastTimer = null;
function hideToast() {
  clearTimeout(toastTimer);
  toastEl.style.display = "none";
  toastEl.replaceChildren();
}
let toastMs = 0;
function showToast(nodes, ms) {
  clearTimeout(toastTimer);
  fill(toastEl, nodes);
  toastEl.style.display = "flex";
  toastMs = ms || 0;
  if (ms) toastTimer = setTimeout(hideToast, ms);
}
function holdToast() { clearTimeout(toastTimer); }
function resumeToast() {
  if (toastMs && !toastEl.matches(":hover") && !toastEl.contains(document.activeElement)) {
    clearTimeout(toastTimer);
    toastTimer = setTimeout(hideToast, toastMs);
  }
}
toastEl.addEventListener("mouseenter", holdToast);
toastEl.addEventListener("focusin", holdToast);
toastEl.addEventListener("mouseleave", resumeToast);
toastEl.addEventListener("focusout", () => setTimeout(resumeToast, 0));

if (!isNativeHost) {
  // 브라우저에서는 처음부터 대화창을 연다: 봇만 덩그러니 있으면 무엇을 할지 알기 어렵다
  document.body.classList.add("web");
  setBubbleOpen(true);
}
setPollRate(!bubble.classList.contains("hidden"));

if (isNativeHost) {
  const hitWatch = new ResizeObserver(reportHit);
  hitWatch.observe(bubble);
  hitWatch.observe(document.getElementById("roBot"));
  window.addEventListener("resize", reportHit);
  reportHit();
}
