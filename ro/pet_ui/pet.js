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
const COLOR_CHOICES = ["auto", "light", "dark", "orange"];
const PANEL_CHOICES = ["auto", "light", "dark"];
const ORANGE = "#F3874E";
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

function panelIsDark() {
  return panelMode === "dark" || (panelMode === "auto" && systemDark);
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
  document.body.classList.toggle("color-orange", colorMode === "orange");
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
    for (const id of ["connWin", "palette"]) {
      const el = document.getElementById(id);
      if (el) el.hidden = true;
    }
    if (typeof setBubbleWide === "function") setBubbleWide(false);
  }
  if (open && !isNativeHost && typeof fitStage === "function") fitStage();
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
    const rects = [document.getElementById("roBot").getBoundingClientRect()];
    if (!bubble.classList.contains("hidden")) rects.push(bubble.getBoundingClientRect());
    notifyHost({ type: "hit", rects: rects.filter(r => r.width && r.height)
      .map(r => [r.left - pad, r.top - pad, r.width + pad * 2, r.height + pad * 2].map(Math.round)) });
  });
}
window.setBubblePlacement = function(isTop, isLeft) {
  document.body.classList.toggle("place-top", !!isTop);
  document.body.classList.toggle("place-left", !!isLeft);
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
  setBubbleOpen(bubble.classList.contains("hidden"));
});

petWrap.addEventListener("contextmenu", (e) => {
  e.preventDefault();
  if (isNativeHost) notifyHost({ type: "menu", compact: true });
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

document.querySelectorAll(".mat-opt").forEach(btn => {
  btn.addEventListener("click", (e) => {
    e.stopPropagation();
    materialMode = btn.dataset.mat;
    updateMaterialUI();
    savePrefs({ material: materialMode });
  });
});

document.querySelectorAll(".theme-opt").forEach(btn => {
  btn.addEventListener("click", (e) => {
    e.stopPropagation();
    window.setLookPref("panel", btn.dataset.value);
    window.setLookPref("color", btn.dataset.value);
  });
});


window.addEventListener("keydown", (e) => {
  if (e.key === "Escape") setBubbleOpen(false);
});

const MOTION_DEMOS = ["press", "drag", "shake", "drop"];
const ACTION_MS = { breathe: 6000, look_around: 3000, walk: 3900, thinking: 3200, alert: 1100, drowsy: 4800,
                    pet: 2400, success: 1500, failure: 1500 };

window.triggerAction = function(name, durationMs) {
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
  if ("typing" in patch) hostAmbient.typing = !!patch.typing;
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
window.onHostDockProgress = function(p) {
  petWrap.style.setProperty("--dock", p);
  petWrap.classList.toggle("docking", p > 0);
  if (p > 0 && dockCaption === null) {
    dockCaption = petCaption.textContent;
    petCaption.textContent = "Release to menu bar";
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
  const moving = typeof RoMotion !== "undefined" && RoMotion.busy();
  if (!moving && now - nativeGlassPoseAt < 100 && now - nativeGlassActiveAt < 500) {
    nativeGlassTimer = setTimeout(syncNativeGlass, 100 - (now - nativeGlassPoseAt));
    return;
  }
  nativeGlassPoseAt = now;
  let rects = [layerHead, layerBody, layerBase].map(el => glassPose(el, moving));
  if (!rects.every(r => r[2] >= 1 && r[3] >= 1 && r[5] > 0.02)) rects = null;
  setNativeGlassClass(!!rects);
  const dark = glassIsDark();
  const tint = colorMode === "orange" ? ORANGE : null;
  const key = rects ? JSON.stringify(rects) + dark + (tint || "") : "off";
  const changed = key !== nativeGlassSent;
  if (changed) {
    nativeGlassSent = key;
    notifyHost(rects ? { type: "glass", on: true, rects, dark, ...(tint ? { tint } : {}) } : { type: "glass", on: false });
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
  if (isDrowsy) wakeUpFromSleep();
  if ((RoMotion.state.combo || 1) >= 2) return;  // 250ms 이내 연타 콤보 중에는 상태창을 깜빡이지 않는다
  setBubbleOpen(bubble.classList.contains("hidden"));
});

window.onPetClickFromHost = function() {
  if (!RoMotion.consumeClick()) return;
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

window.licenseFromHost = async function(body) {
  try { return await apiPost("/api/license", body || {}); }
  catch (e) { return { ok: false, error: "auth" }; }
};

/* 상태 렌더링 */
let lastHostStatus = "";
let latestState = null;
function applyState(st) {
  latestState = st;
  const hostStatus = { type: "status", today: (st.counts && st.counts.today_records) || 0, focus: !!(st.ambient && st.ambient.focus) };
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

/* ===== 공용 DOM 헬퍼 · 앰비언트 · 드래그 앤 드롭 · Pro Stage/Learned 호환 ===== */
const attnDot = document.getElementById("attnDot");
const muteBadge = document.getElementById("muteBadge");
const toastEl = document.getElementById("toast");
let ambient = null;
let dropActive = false;
let projectNames = [];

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
  projectNames = st.project_names || projectNames;
  ambient = st.ambient || null;
  if (!ambient) return;
  petWrap.classList.toggle("focus-mode", ambient.focus);
  petWrap.classList.toggle("drop-ready", dropActive);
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
