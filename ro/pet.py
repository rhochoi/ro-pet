"""Pet 단계: 'RO — LOG BOT v1 (층 셋, 눈 둘. 그 이상은 더하지 않는다.)' 데스크톱 비서 UI 및 브리지.

CONSTRUCTION (정밀 그리드 규격 — 1u 기준):
- 층 셋 높이: 머리 8u, 몸 6u, 바닥 6u, 층 사이 간격 1u, 양끝은 완전히 둥글다(캡슐형).
- 층 셋 너비(기본): 머리 19u, 몸 15u, 바닥 23u (왼쪽 정렬: 왼쪽 끝이 맞고 오른쪽 끝만 19u/15u/23u로 들쭉날쭉).
- 눈은 머리에만: 머리 왼쪽 끝에서 9u 지점에 왼쪽 눈(2u × 4u), 2u 간격을 두고 13u 지점에 오른쪽 눈(1.75u × 3.3u).
- 층 크기(19u·15u·23u, 8u·6u·6u, 간격 1u)는 어떤 상태에서도 바뀌지 않는다. 감정은 눈과 층의 밀림(offset)으로만 만든다.
  1. 기본(idle): 평소의 ro (왼쪽 정렬, 왼눈이 살짝 큰 두 눈)
  2. 기록 중(recording): 아래를 보며 바닥 층이 길어진다
  3. 집중(focus): 하나만 본다 (일자 눈 '— —')
  4. 불안(anxious): 눈이 작아지고 층이 좌우로 어긋난다
  5. 발견(discovery): 눈이 동그랗게 커지고 머리가 들린다(머리-몸 간격 확장)
  6. 풀어냄(resolved): 웃는 호('⌒ ⌒') 눈과 함께 바닥이 길게 뻗는다
"""
import atexit
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import activity, clipboard, config, designmetrics, fsutil, harden, log, moment, notes
from . import license as license_mod
from . import licensenet

COSTUME_PURCHASES_OPEN = True   # 코스튬 결제를 열었다(사용자 지시 2026-12-13). 닫혀 있는 동안(0.8.0까지)은 3종을 모두 가진 것으로 쳤고, 그때 입힌 것은 owned에 남아 있다. 지금은 config의 owned와 산 세트만 가진 것이다.
                                 # 닫혀 있는 동안 입힌 코스튬은 owned에 적어 두므로, 결제를 열어도 입던 것을 빼앗지 않는다(사용자 승인 2026-12-11)
COSTUME_PRICE = "$4.99"   # 겨울 세트(3종) 1회 결제(사용자 결정 2026-12-11). Polar 상품 가격과 같아야 하고, 세금은 이 글자에 넣지 않는다. 사는 곳에 따라 Polar 결제 화면에서 더해질 수 있다(사용자 결정 2026-12-12)
COSTUME_SETS = {"winter": ("hat", "scarf", "rudolph")}   # 세트 → 그 세트로 갖게 되는 코스튬. 키의 plan "costume-winter"

STATE_WAIT_TIMEOUT = 20.0
STATE_WAIT_INTERVAL = 2.0

BLACK = "#1A1917"   # 먹 (Ink)
CREAM = "#F3EFE6"   # 분필 (Chalk)
MOODS = ("idle", "recording", "focus", "anxious", "discovery", "resolved")
MOOD_LABELS = {
    "idle": "Idle",
    "recording": "Recording",
    "focus": "Focus",
    "anxious": "Attention",
    "discovery": "Discovery",
    "resolved": "Resolved",
}
MOOD_CAPTIONS = {
    "idle": "Ro, as usual.",
    "recording": "Looks down.",
    "focus": "Sees only one thing.",
    "anxious": "Eyes shrink, layers slip.",
    "discovery": "Eyes widen, head lifts.",
    "resolved": "Smiles.",
}
MATERIALS = ("clay", "glass")
MATERIAL_LABELS = {
    "clay": "Clay",
    "glass": "Glass",
}
ACTIONS = (
    "breathe",
    "look_around",
    "walk",
    "thinking",
    "alert",
    "drowsy",
    "gaze",
    "pet",
    "drag",
    "shake",
    "drop",
    "success",
    "failure",
)
ACTION_LABELS = {
    "breathe": "Breathe",
    "look_around": "Look around",
    "walk": "Walk",
    "thinking": "Think",
    "alert": "Startle",
    "drowsy": "Drowsy",
    "gaze": "Gaze",
    "pet": "Pet",
    "drag": "Drag",
    "shake": "Shake",
    "drop": "Land",
    "success": "Success",
    "failure": "Failure",
}
ACTION_DESCS = {
    "breathe": "Three layers breathe out of phase (3 s loop)",
    "look_around": "Eyes lead the glance",
    "walk": "Steps forward, head first, layers following",
    "thinking": "Head tilts, off-beat pulse",
    "alert": "Sudden hop, eyes widen",
    "drowsy": "Head sinks, squinting, deep breaths",
    "gaze": "Eyes follow the cursor",
    "pet": "Head presses down, leans in, smiles (rub the head)",
    "drag": "Stretches tall, base sags (drag)",
    "shake": "Layers sway side to side (quick shake)",
    "drop": "Landing squash and spring",
    "success": "Crouch, happy jump, smiling eyes",
    "failure": "Layers slip, tremble, tiny eyes",
}
RECORDING_WINDOW_SEC = 8.0
RESOLVED_WINDOW_SEC = 10.0
AUDIT_TTL_SEC = 30.0  # 로그·학습 파일이 그대로여도 권한·비밀값 감사는 이 주기로 다시 돈다
# ro 색(본문 Style)과 상태창 색(Settings)은 따로 고른다. 기본은 둘 다 시스템
PREF_CHOICES = {"material": ("clay", "glass"), "color": ("auto", "light", "dark"),
                "panel": ("auto", "light", "dark"), "size": ("small", "medium", "big"),
                "focus": (True, False), "lang": ("en", "ko"), "companion": (True, False), "bubbleq": (True, False),
                "costume": ("none", "hat", "scarf", "rudolph")}
COSTUMES = ("hat", "scarf", "rudolph")   # 상태창의 옷장 페이지에서 고른다. 입은 것은 저장하되, 가진 것만 저장된다
# 화면 언어. 기본은 영어. "source"는 번역하지 않은 원문(테스트가 원문 문구를 본다)이라 설정으로는 고를 수 없다
LANGS = ("en", "ko", "source")


def default_lang():
    lang = os.environ.get("RO_LANG", "en")
    return lang if lang in LANGS else "en"
RECENT_MAX = 10
MAX_ACTION_SEC = 60.0  # 상호작용 한 번이 이어지는 최대 시간


# 정밀 그리드 기본 단위 (23u 만폭 기준 상대 비율: 19/23, 15/23, 23/23)
HEAD_U = 19
BODY_U = 15
BASE_U = 23


def layer_widths():
    """CONSTRUCTION 정밀 그리드: 머리 19u · 몸 15u · 바닥 23u (왼쪽 정렬). 어떤 상태에서도 바뀌지 않는다."""
    return {"head_u": HEAD_U, "body_u": BODY_U, "base_u": BASE_U}


def ambient_state(today_count, hour, focus=False, held=0, attention=False):
    """패널을 열지 않아도 알 수 있는 상태(시간대·오늘 기록 수·집중·확인 필요). 몸 크기는 바꾸지 않는다."""
    band = "Morning" if hour < 12 else ("Afternoon" if hour < 18 else "Evening")
    return {"band": band, "label": f"{band} · {today_count}",
            "focus": bool(focus), "held": int(held) if focus else 0, "attention": bool(attention)}


def layer_offsets(mood="idle"):
    """팔다리 대신 층이 밀리고 들려서 감정을 만드는 오프셋(px 단위 기준)."""
    if mood == "anxious":
        # 층이 어긋난다: 머리는 왼쪽, 몸은 오른쪽으로 밀림
        return {"head_x": -4, "head_y": 0, "body_x": 7, "base_x": 1}
    if mood == "discovery":
        # 머리가 들린다: 머리가 위로 올라감
        return {"head_x": 0, "head_y": -5, "body_x": 0, "base_x": 0}
    if mood == "focus":
        return {"head_x": 2, "head_y": 0, "body_x": 0, "base_x": 0}
    if mood == "resolved":
        return {"head_x": 0, "head_y": -2, "body_x": 0, "base_x": 0}
    return {"head_x": 0, "head_y": 0, "body_x": 0, "base_x": 0}


def clamp_pet_origin(x, y, width, height, screen_rect, margin=6):
    """펫 창이 화면 밖(특히 하단 Dock 아래나 상단 메뉴바 위)으로 벗어나지 않도록 좌표를 고정한다.
    screen_rect: (min_x, min_y, max_x, max_y)
    """
    min_x, min_y, max_x, max_y = screen_rect
    lo_x = min_x + margin
    hi_x = max(lo_x, max_x - width - margin)
    lo_y = min_y + margin
    hi_y = max(lo_y, max_y - height - margin)
    return (min(max(x, lo_x), hi_x), min(max(y, lo_y), hi_y))


def icon_16px_grid():
    """16x16 전용 아이콘 그리드(왼쪽 정렬, 머리 6px·몸 4px·바닥 4px·간격 1px,
    16px 이하 규칙: 눈 사이 간격 1px 확보, 눈 크기 1px 통일).
    """
    return [
        "                ",
        " ###########    ",
        "############    ",
        "#######.#.##    ",
        "############    ",
        "############    ",
        " ###########    ",
        "                ",
        " #########      ",
        "##########      ",
        "##########      ",
        " #########      ",
        "                ",
        " #############  ",
        "##############  ",
        " #############  ",
    ]


class StateSignal:
    """상태가 바뀌었다는 신호. 롱폴링은 이 신호로 바로 깨고, 시간·외부 파일 변화는 STATE_WAIT_INTERVAL마다 다시 본다."""

    def __init__(self):
        self._cond = threading.Condition()
        self.gen = 0

    def notify(self):
        with self._cond:
            self.gen += 1
            self._cond.notify_all()

    def wait(self, gen, timeout):
        """gen 뒤로 신호가 왔거나 timeout이 지나면 돌아온다. 반환: 신호로 깼는지."""
        with self._cond:
            return self._cond.wait_for(lambda: self.gen != gen, timeout)


class PetRuntime:
    """펫의 실시간 상태(집중·풀어냄·쓰기 승인 대기)와 ~/.ro 상태를 결합한다."""

    def __init__(self, home=config.HOME, log_dir=log.LOG_DIR, map_path="~/.ro/map.json"):
        self.home = home
        self.log_dir = log_dir
        self.map_path = map_path
        self.token = secrets.token_hex(16)
        self._lock = threading.Lock()
        self.state_signal = StateSignal()   # POST·호스트 줄로 상태가 바뀌면 기다리는 롱폴링을 바로 깨운다
        self.resolved_until = 0.0
        self.recording_until = 0.0
        self._last_event_count = None
        self._disk_cache = None
        self.current_action = None
        self.action_until = 0.0
        self.focus_on = False
        self._focus_base = 0
        self.focus_on = bool(self.prefs().get("focus"))  # 재시작해도 집중 모드를 이어 간다
        # 때 찾기 엔진(docs/PIVOT-FREE.md): 펫 호스트와 표준입출력 JSON-Lines로 센서·토스트를 주고받는다.
        # 첫 실행 동의(moment) 뒤에만 센서를 받아들인다
        from . import tact
        self.tact = tact.TactGate(self.home, self.log_dir)
        self.hint = None             # 1단계: 상태 줄에만 보이는 사실 한 줄
        self.music_playing = False   # 음악 재생 상태(메모리에만 유지, 트랙 정보 미수신)
        self.secure_input = False    # 보안 입력 상태(메모리에만 유지)
        self.clipboard_access = "default"  # macOS 페이스트보드 권한 상태(메모리에만 유지)
        self._nudges = {}            # 띄운 토스트 id → 트리거·데이터
        self.nudge_handlers = {}     # 트리거 → 수락 시 할 일
        self._host_in = None
        self._host_lock = threading.Lock()
        from . import companion
        self.companion = companion.Companion(self.home)   # 하루 동행(docs/COMPANION-DESIGN.md): 말풍선 한 줄. 센서는 동의 뒤에만 들어온다
        from . import bubbleq
        self.bq = bubbleq.BubbleQ(self.home, sender=bubbleq.LiveSender())   # 말풍선 질문. 답은 이 Mac에만 쌓인다
        self.bq_dragging = False     # 호스트가 알려 주는 펫 드래그 중 여부(메모리에만)

    # ---- 호스트 파이프 ----
    SENSOR_TYPES = ("front", "idle", "capture", "fullscreen", "user_io")

    # 말풍선 질문: 호스트가 보내는 줄. 센서가 아니라서 동의 창구 앞에서 받는다(켜기·끄기·지우기는 동의와 무관해야 한다)
    BQ_EVENTS = ("pet_event", "bq_shown", "bq_answer", "bq_dismiss", "bq_consent", "bq_erase", "bq_toggle", "bq_list")

    def on_bq_event(self, kind, ev):
        from . import bubbleq
        bq = self.bq
        now = ev.get("t") if isinstance(ev.get("t"), (int, float)) else None
        pid = str(ev.get("id") or "")
        if kind == "pet_event":
            name = ev.get("name")
            if name in ("drag_start", "drag_end"):
                self.bq_dragging = name == "drag_start"
                return True
            bq.note(name, now=now)
            return name in bubbleq.HOST_TAGS
        if kind == "bq_shown":
            return bq.confirm_shown(pid, now=now)
        if kind == "bq_answer":
            res = bq.answer(pid, ev.get("choice"), ev.get("text"), ev.get("latency_ms"), ev.get("mode"),
                            ev.get("wander"), now=now)
            if res and res[1]:   # 전송 창구가 있고 아직 정하지 않았을 때만 한 번 묻는다
                self.send_host({"cmd": "bq_consent", "id": pid})
            elif res and bq.auto_send():   # 전에 '보내기'로 정했다: 다시 묻지 않고 보낸다
                threading.Thread(target=bq.consent, args=(pid, True), daemon=True).start()
            return res is not None
        if kind == "bq_dismiss":
            return bq.dismiss(pid, str(ev.get("reason") or "closed"), ev.get("latency_ms"), ev.get("mode"),
                              ev.get("wander"), now=now) is not None
        if kind == "bq_consent":
            if ev.get("send") is True:   # 보내기는 호스트 줄을 읽는 쪽을 막지 않게 따로 돈다
                threading.Thread(target=bq.consent, args=(pid, True), daemon=True).start()
            else:
                bq.consent(pid, False)
            return True
        if kind == "bq_list":   # '내 답 보기': 질문 목록을 아는 쪽에서 문장으로 만들어 보낸다
            return self.send_host({"cmd": "bq_list", "text": bq.answers_text("ko" if ev.get("lang") == "ko" else "en")})
        if kind == "bq_erase":
            return bq.erase()
        if kind == "bq_toggle":
            on = ev.get("on") is True
            self.set_prefs({"bubbleq": on})
            if on:
                bq.reenable()
            self.send_host({"cmd": "bq_state", "on": on})
            return True
        return False

    def attach_host(self, stdin):
        self._host_in = stdin

    def send_host(self, msg):
        """호스트로 한 줄. 파이프가 없거나 끊겼으면 False(펫이 멈추지 않게 조용히)."""
        if self._host_in is None:
            return False
        with self._host_lock:
            try:
                self._host_in.write(json.dumps(msg, ensure_ascii=False) + "\n")
                self._host_in.flush()
                return True
            except (OSError, ValueError):
                self._host_in = None
                return False

    def on_host_line(self, line):
        """호스트가 보낸 한 줄을 처리한다. JSON이 아니거나 모르는 줄은 버린다. 반환: 처리했는지.
        mini는 동의(학습 또는 먼저 알림) 전이면 센서를 받지 않고, 클립보드는 별도 스위치 동의를 따른다."""
        try:
            ev = json.loads(line)
        except ValueError:
            return False
        if not isinstance(ev, dict):
            return False
        kind = ev.get("type")
        if kind == "clipboard_access":
            if not clipboard.enabled(self.home):
                return False
            state = ev.get("state")
            if state in clipboard.ACCESS_STATES:
                self.clipboard_access = state
                return True
            return False
        if kind == "clipboard":
            if not clipboard.enabled(self.home):
                return False
            res = clipboard.push(
                str(ev.get("text") or ""),
                types=ev.get("types") if isinstance(ev.get("types"), list) else (),
                app=str(ev.get("app") or ""),
                bundle=str(ev.get("bundle") or ""),
                secure_input=bool(ev.get("secure") or self.secure_input),
                home=self.home,
            )
            return bool(res.get("ok") or res.get("skipped"))
        if kind in self.BQ_EVENTS:
            return self.on_bq_event(kind, ev)
        if not moment.listening(self.home):
            return False
        if kind == "ready":
            return True
        if kind == "music":
            self.music_playing = bool(ev.get("playing"))
            return True
        if kind == "secure":
            self.secure_input = bool(ev.get("active"))
            return True
        if kind in self.SENSOR_TYPES:
            activity.push(ev)
            if kind == "idle":
                self.companion.on_idle(ev.get("seconds", 0), now=ev.get("t"))
                self.bq.on_idle(ev.get("seconds", 0), now=ev.get("t"))
            self.tact.on_sensor(ev)
            return True
        if kind == "toast_result" and ev.get("trigger") and ev.get("action") in ("accepted", "off", "ignored", "promote"):
            nid = ev.get("id")
            with self._lock:
                payload = self._nudges.pop(nid, None)
            if payload is None or payload["trigger"] != ev["trigger"]:
                return False   # 내가 띄운 적 없는 토스트의 결과는 받지 않는다
            action = "accepted" if ev["action"] == "promote" else ev["action"]
            self.tact.record(ev["trigger"], action)
            if ev["action"] == "off":
                prefs = config.load(self.home).get("nudges_off") or []
                if ev["trigger"] not in prefs:
                    config.update(self.home, nudges_off=prefs + [ev["trigger"]])
            elif action == "accepted":
                handler = self.nudge_handlers.get(ev["trigger"])
                if handler:   # 실제 일(카드 열기 등)은 트리거마다 등록한 쪽이 한다. 여기서는 파일을 건드리지 않는다
                    threading.Thread(target=handler, args=(payload["data"], ev["action"] == "promote"),
                                     daemon=True).start()
            return True
        return False

    # 질문·재촉 문구는 내보내지 않는다(디자인 원칙 4, 2026-11-16)
    NUDGE_BANNED = re.compile(r"[?？]|까요|할래요|드릴게요|해 보세요|아직 안|하셨나요|\b(?:want|should|shall|did you)\b", re.I)
    NUDGE_MAX = 80
    HINT_SECONDS = 4 * 3600

    def nudge(self, trigger, fact, verb, data=None, folder=None, now=None):
        """먼저 다가가기 한 번. fact는 사실 한 줄, verb는 '격리'처럼 동사·대상 버튼 글자.
        반환: (결정, 토스트 id). 2단계면 토스트, 1단계면 상태 줄 힌트, 그 밖에는 아무것도 하지 않는다."""
        if self.tact is None:
            return "quiet", None
        for text in (fact, verb):
            if not text or "\n" in text or len(text) > self.NUDGE_MAX or self.NUDGE_BANNED.search(text):
                raise ValueError("먼저 다가갈 때는 질문·재촉 없이 사실 한 줄만 씁니다")
        from . import tact
        now = time.time() if now is None else now
        decision, why = self.tact.decide(trigger, folder, now)
        if decision == tact.LEVEL2:
            nid = secrets.token_hex(6)
            ko = (self.prefs().get("lang") or default_lang()) == "ko"
            with self._lock:
                self._nudges[nid] = {"trigger": trigger, "data": data}
            if self.send_host({"cmd": "toast", "id": nid, "trigger": trigger, "text": fact, "verb": verb,
                               "off": "이 유형 끄기" if ko else "Turn off this type"}):
                self.tact.record(trigger, "shown", level=2, now=now)
                return decision, nid
            with self._lock:
                self._nudges.pop(nid, None)
            decision, why = tact.LEVEL1, "호스트 없음"   # 호스트가 없으면(브라우저 모드 등) 표정·상태 줄로 낮춘다
        if decision == tact.LEVEL1:
            with self._lock:
                self.hint = {"trigger": trigger, "text": fact, "verb": verb, "data": data, "until": now + self.HINT_SECONDS}
            self.tact.record(trigger, "shown", level=1, now=now, why=why)
        return decision, None

    # ---- 동의·알림 설정: 언제든 켜고 끌 수 있다 ----
    LEARNED_OPS = ("list", "first_run", "nudges", "type_on")

    def sync_sensor_host(self):
        """동의 상태에 맞춰 네이티브 호스트 센서를 켜거나 멈춘다."""
        return self.send_host({"cmd": "sensor", "on": bool(moment.listening(self.home))})

    def sync_clipboard_host(self, probe=False):
        """클립보드 스위치 상태에 맞춰 네이티브 호스트 페이스트보드 감시를 켜거나 멈춘다.
        probe=True는 사용자가 스위치를 직접 켰을 때만: 호스트가 권한 상태 확인용으로 한 번 읽어도 된다."""
        return self.send_host({"cmd": "clipboard", "on": clipboard.enabled(self.home), "probe": bool(probe)})

    def clipboard_api(self, data):
        return clipboard.api(
            data,
            home=self.home,
            log_dir=self.log_dir,
            access=self.clipboard_access,
            on_toggle=lambda on: self.sync_clipboard_host(probe=on),
        )

    def learned_api(self, data):
        op = data.get("op", "list")
        if op not in self.LEARNED_OPS:
            return {"ok": False, "error": "알 수 없는 요청이에요."}
        if op == "first_run":
            if not isinstance(data.get("on"), bool):
                return {"ok": False, "error": "on은 true/false여야 해요."}
            moment.answer(data["on"], self.home, self.log_dir)
            self.sync_sensor_host()
        elif op == "nudges":
            if not isinstance(data.get("on"), bool):
                return {"ok": False, "error": "on은 true/false여야 해요."}
            config.update(self.home, **{moment.ON: data["on"]})
            self.sync_sensor_host()
        elif op == "type_on":
            off = [t for t in (config.load(self.home).get("nudges_off") or []) if t != data.get("trigger")]
            config.update(self.home, nudges_off=off)
        cfg = config.load(self.home)
        counts = designmetrics.nudges(self.log_dir)
        verdict = designmetrics.nudge_verdicts(counts)
        shown = sum(c["노출"] for c in counts.values())
        kept = sum(c["수락"] - c["24시간 안 되돌림"] for c in counts.values())
        metrics = {"shown": shown, "help": round(kept / shown, 2) if shown else None,
                   "off": round(sum(c["끄기"] for c in counts.values()) / shown, 2) if shown else None,
                   "overall": verdict.pop("원칙4 전체"),
                   "demoted": sorted(t for t, v in verdict.items() if v == "1단계로 강등")}
        st = moment.state(self.home)
        return {"ok": True, "metrics": metrics, "moment": st,
                "nudges": st["on"],
                "nudges_off": list(cfg.get("nudges_off") or [])}

    def trigger_action(self, action, duration=4.0):
        """모션 상호작용(ACTIONS: 숨쉬기·두리번·걷기·생각·깜짝·졸음·시선·누름·쓰다듬기·끌기·흔들기·착지·성공·실패)을 즉시 발동한다."""
        if action not in ACTIONS:
            return {"ok": False, "error": f"Unsupported interaction: {action}"}
        try:
            duration = float(duration)
        except (TypeError, ValueError):
            return {"ok": False, "error": "duration은 숫자여야 합니다."}
        if not 0 < duration <= MAX_ACTION_SEC:  # inf·nan이면 동작이 풀리지 않고 응답 JSON도 깨진다
            return {"ok": False, "error": f"duration은 0초 초과 {MAX_ACTION_SEC}초 이하여야 합니다."}
        now = time.time()
        with self._lock:
            self.current_action = action
            self.action_until = now + duration
        return {
            "ok": True,
            "action": action,
            "duration": duration,
            "label": ACTION_LABELS.get(action, action),
            "desc": ACTION_DESCS.get(action, "")
        }

    def mark_recording(self, now=None):
        now = now or time.time()
        with self._lock:
            self.recording_until = now + RECORDING_WINDOW_SEC

    def prefs(self):
        """펫 화면 설정(재질·색·집중). ~/.ro/config.json의 "pet" 항목. 없어진 설정(옛 색 등)은 읽지 않는다."""
        p = config.load(self.home).get("pet")
        out = {k: v for k, v in p.items() if k in PREF_CHOICES} if isinstance(p, dict) else {}
        if out.get("costume") not in (None, "none") and out["costume"] not in self.owned_costumes():
            out.pop("costume")   # 가지지 않은 코스튬은 저장돼 있어도 입히지 않는다
        return out

    def owned_costumes(self):
        """가진 코스튬. 결제가 닫혀 있는 동안은 전부. 열린 뒤에는 ~/.ro/config.json의 "costumes": {"owned": [...]}만.
        owned에는 결제가 닫혀 있는 동안 입힌 코스튬이 들어 있다(_remember_owned). 이 목록에서 빼는 코드는 없다."""
        if not COSTUME_PURCHASES_OPEN:
            return list(COSTUMES)
        c = config.load(self.home).get("costumes")
        owned = c.get("owned") if isinstance(c, dict) else None
        owned = set(owned) if isinstance(owned, list) else set()
        for name in license_mod.costume_sets(self.home):   # 이 Mac에서 산 세트(서명 검사를 다시 거친 키만)
            owned.update(COSTUME_SETS.get(name, ()))
        return [x for x in COSTUMES if x in owned]

    def costumes_state(self):
        owned = self.owned_costumes()
        return {"owned": owned, "worn": self.prefs().get("costume", "none"), "open": COSTUME_PURCHASES_OPEN,
                "price": COSTUME_PRICE, "pending": licensenet.costume_pending(self.home)}

    def costume_buy(self, fetch=None):
        """옷장의 'Get all 3': 설치 토큰 해시를 실은 결제 주소. 창이 호스트에 넘기면 호스트가 브라우저로 연다.
        결제가 끝나면 costume_tick이 키를 받아 이 Mac에서 서명을 검사한 뒤 저장한다. 키 입력·계정은 없다."""
        if not COSTUME_PURCHASES_OPEN:
            return {"ok": False, "error": "Keeping costumes isn't open yet."}
        if set(COSTUME_SETS["winter"]) <= set(self.owned_costumes()):
            return {"ok": True, "owned": True}
        # 예전에 이 Mac에서 결제했는데 대기 2시간 안에 못 받았으면, 다시 결제창으로 보내기 전에 한 번 받아 본다(두 번 결제 방지).
        # 사용자가 누른 순간에만 연락하고, 여기서 결제를 시작한 적 없는 Mac은 연락하지 않는다
        if license_mod.this_mac(self.home) and licensenet._issuer():
            licensenet.costume_sync(self.home, **({"fetch": fetch} if fetch else {}))
            if set(COSTUME_SETS["winter"]) <= set(self.owned_costumes()):
                return {"ok": True, "owned": True}
        url = licensenet.costume_buy_url("winter", self.home)
        if not url:
            return {"ok": False, "error": "Buying isn't ready yet. Try again in a bit."}
        return {"ok": True, "url": url, "pending": True}

    def costume_tick(self, now=None, fetch=None):
        """코스튬 구매 대기 중에만 한 번 받아 온다. 새 키를 저장했으면 True."""
        if not licensenet.costume_due(self.home, now):
            return False
        got = licensenet.costume_sync(self.home, now, **({"fetch": fetch} if fetch else {}))
        if got:
            log.append("pet", "코스튬 세트를 받았다", {}, log_dir=self.log_dir)
        return got

    def notes_api(self, data):
        """메모장: {"op": "get", "rev"?} → 글과 판 번호, {"op": "set", "text", "base"?} → 통째로 저장(ro/notes.py).
        못 열면 why(link·read·long)를 돌려준다. 창은 그때 글을 받아 적지 않는다."""
        op, text, base = data.get("op"), data.get("text"), data.get("base")
        try:
            if op == "get":
                return {"ok": True, **notes.read(self.home, data.get("rev"))}
            if op == "set" and isinstance(text, str) and (base is None or isinstance(base, str)):
                if len(text) > notes.MAX:
                    return {"ok": False, "why": "long", "error": "The note is too long."}
                return {"ok": True, **notes.write(self.home, text, base)}
        except notes.Unreadable as exc:
            return {"ok": False, "why": str(exc), "error": "Couldn't open the note."}
        except OSError:
            return {"ok": False, "why": "write", "error": "Couldn't save the note."}
        return {"ok": False, "error": "Unknown request."}

    def costume_keep(self, cid):
        """코스튬을 내 것으로 둔다. 결제가 닫혀 있으면 모두 이미 가진 것이라 따로 둘 일이 없다."""
        if cid not in COSTUMES:
            return {"ok": False, "error": "That costume does not exist."}
        if cid in self.owned_costumes():
            return {"ok": True, "owned": True}
        if COSTUME_PURCHASES_OPEN:
            return {"ok": False, "error": "That costume is not yours yet."}
        return {"ok": False, "error": "Keeping costumes isn't open yet."}

    def _remember_owned(self, cid):
        """무료 기간에 입힌 코스튬을 영구 소유로 적는다. 결제를 연 뒤 회수하면 입던 것을 빼앗아 사게 만드는 셈이라(원칙 4) 미리 적어 둔다.
        더하기만 하고 지우지 않는다. 입어 보기(창에서 저장하지 않은 것)는 여기까지 오지 않는다."""
        c = config.load(self.home).get("costumes")
        c = dict(c) if isinstance(c, dict) else {}
        owned = [x for x in c.get("owned", []) if x in COSTUMES] if isinstance(c.get("owned"), list) else []
        if cid in owned:
            return
        c["owned"] = owned + [cid]
        config.update(self.home, costumes=c)

    def set_prefs(self, changes):
        clean = {k: v for k, v in (changes or {}).items() if v in PREF_CHOICES.get(k, ())}
        if not clean:
            return {"ok": False, "error": "That setting cannot be saved."}
        if clean.get("costume") not in (None, "none") and clean["costume"] not in self.owned_costumes():
            return {"ok": False, "error": "That costume is not yours yet."}
        config.merge(self.home, "pet", clean, keep=PREF_CHOICES)   # 잠금 안에서 합친다(동시 저장이 서로를 지우지 않게)
        if not COSTUME_PURCHASES_OPEN and clean.get("costume") in COSTUMES:
            self._remember_owned(clean["costume"])
        if clean.keys() & {"material", "color", "panel", "size", "costume"}:
            self.bq.note_customized()   # 꾸민 적이 있다는 사실만(무엇으로 바꿨는지는 남기지 않는다)
        return {"ok": True, "prefs": self.prefs()}

    def companion_ctx(self):
        front = self.tact.front if self.tact else None
        return {"quiet": self.prefs().get("companion") is False, "focus": self.focus_on,
                "fullscreen": bool(front and front.get("fullscreen")), "capture": bool(self.tact and self.tact.capture),
                "secure": self.secure_input, "lang": self.prefs().get("lang") or default_lang(),
                "consented": moment.listening(self.home)}   # 첫 실행 동의 전·거절 뒤에는 말하지 않는다

    def companion_tick(self, now=None):
        """낼 때가 되면 말풍선 한 줄을 호스트로 보낸다. 호스트가 없으면(브라우저 모드) 화면 상태로만 남는다."""
        ctx = self.companion_ctx()
        if self.bq.pending:   # 질문 말풍선이 떠 있는 동안은 안부를 건네지 않는다
            return None
        line = self.companion.tick(now=now, ctx=ctx, lang="ko" if ctx["lang"] == "ko" else "en")
        if line:
            self.send_host({"cmd": "say", "id": line["id"], "text": line["text"], "ms": line["ms"]})
        elif self.prefs().get("bubbleq") is not False and not self.companion.snapshot(now)["line"]:
            self.bubble_question_tick(now, ctx)
        return line

    def push_bq_state(self):
        """메뉴의 '가끔 물어보기' 체크 표시가 저장값과 맞도록 호스트에 알린다."""
        self.send_host({"cmd": "bq_state", "on": self.prefs().get("bubbleq") is not False})

    def bubble_question_tick(self, now, ctx):
        """말풍선 질문 한 번. 조용하다고 확인된 틈에만 호스트로 보낸다. 호스트가 없으면 아무것도 쓰지 않는다."""
        t = time.time() if now is None else now
        cmd = self.bq.tick(now=t, lang="ko" if ctx["lang"] == "ko" else "en", ctx={
            "secure": ctx["secure"], "dragging": self.bq_dragging, "fullscreen": ctx["fullscreen"],
            "capture": ctx["capture"], "focus": ctx["focus"]})
        if cmd and not self.send_host(cmd):
            self.bq.pending = None
        return cmd

    def companion_api(self, data):
        """말풍선 반응(수락·무시·접기). 모르는 줄·값은 거절한다."""
        ok = self.companion.respond(str(data.get("id") or ""), data.get("outcome"))
        return {"ok": ok} if ok else {"ok": False, "error": "Unknown reaction."}

    def set_focus(self, on):
        today = time.strftime("%Y-%m-%d")
        with self._lock:
            self.focus_on = bool(on)
            self._focus_base = len([e for e in log.read(today, self.log_dir) if e.get("kind") != "pet_error"])
        self.set_prefs({"focus": self.focus_on})
        return {"ok": True, "focus": self.focus_on}

    def _disk_signature(self):
        """로그·설정·클립보드 파일의 (이름, 크기, mtime, ctime). 바뀌지 않았으면 다시 읽을 필요가 없다."""
        sig = []
        clip_dir = Path(self.home).expanduser() / "clipboard"
        for folder, pattern in ((self.log_dir, "*.jsonl"), (self.home, "*.json"), (clip_dir, "*.json")):
            for p in sorted(Path(folder).expanduser().glob(pattern)):
                try:
                    st = p.stat()
                except OSError:
                    continue
                sig.append((str(p), st.st_size, st.st_mtime_ns, st.st_ctime_ns))
        return tuple(sig)

    def _disk_state(self, day):
        """450ms 폴링마다 전체 로그 파싱·감사를 반복하지 않도록 파일이 바뀔 때만 다시 계산한다."""
        sig = self._disk_signature()
        cached = self._disk_cache
        mono = time.monotonic()
        if cached and cached[0] == (day, sig) and mono - cached[1] < AUDIT_TTL_SEC:
            return cached[2]
        today_events = log.read(day, self.log_dir)
        notes.secure(self.home)   # 메모 파일만. 다른 파일의 권한은 고치지 않고 알린다
        findings, _ = harden.audit(self.home, fix=False)
        state = (today_events, findings)
        self._disk_cache = ((day, self._disk_signature()), mono, state)
        return state

    def snapshot(self, now=None, idle=False):
        """현재 ~/.ro 로그·감사 결과와 런타임 상태를 종합해 펫 상태를 계산한다."""
        now = now or time.time()
        material = self.prefs().get("material", "clay")
        material = material if material in MATERIALS else "clay"
        day = time.strftime("%Y-%m-%d", time.localtime(now))
        today_events, findings = self._disk_state(day)
        visible_events = [e for e in today_events if e.get("kind") != "pet_error"]

        with self._lock:
            if self._last_event_count is not None and len(visible_events) > self._last_event_count:
                self.recording_until = max(self.recording_until, now + RECORDING_WINDOW_SEC)
            self._last_event_count = len(visible_events)
            hint = self.hint if self.hint and now < self.hint["until"] else None
            resolved_until = self.resolved_until
            recording_until = self.recording_until
            active_action = self.current_action if now < self.action_until else None

        alarm = findings
        if alarm:
            mood = "anxious"
            status_line = findings[0]
        elif now < resolved_until:
            mood = "resolved"
            status_line = "기록하고, 풀어냈습니다."
        elif now < recording_until:
            mood = "recording"
            status_line = "기록 중..."
        else:
            mood = "idle"
            status_line = MOOD_CAPTIONS[mood]

        if mood != getattr(self, "_bq_mood", "idle") and mood in ("anxious", "resolved", "focus"):
            self.bq.note("face", now=now)   # 표정이 바뀐 순간이 있었다는 사건 이름만
        self._bq_mood = mood

        stats = Counter(str(e.get("kind") or "") for e in visible_events).most_common()
        return {
            "mood": mood,
            "mood_label": MOOD_LABELS[mood],
            "mood_caption": MOOD_CAPTIONS[mood],
            "action": active_action,
            "action_label": ACTION_LABELS.get(active_action) if active_action else None,
            "action_desc": ACTION_DESCS.get(active_action) if active_action else None,
            "material": material,
            "material_label": MATERIAL_LABELS[material],
            "status_line": log.redact(hint["text"] if hint else status_line),
            "hint": {"trigger": hint["trigger"], "text": log.redact(hint["text"]), "verb": hint["verb"]} if hint else None,
            "moment": moment.state(self.home),
            "companion": {**self.companion.snapshot(now), "on": self.prefs().get("companion") is not False},
            "clipboard": clipboard.summary(self.home, access=self.clipboard_access, now=now),
            "interact": moment.interaction_signal(
                hid_idle=self.tact.hid_idle[0] if self.tact and self.tact.hid_idle else None,
                secure_input=self.secure_input,
                music_playing=self.music_playing,
            ),
            "layers": layer_widths(),
            "ambient": ambient_state(
                len(visible_events), time.localtime(now).tm_hour, focus=self.focus_on,
                held=max(0, len(visible_events) - self._focus_base),
                attention=bool(alarm)),
            "offsets": layer_offsets(mood),
            "health": "attention" if findings else "ok",
            "counts": {
                "today_events": len(visible_events),
                "today_records": 0,
                "audit_findings": len(findings),
            },
            "audit_findings": [log.redact(f) for f in findings[:3]],
            "recent_logs": [],
            "prefs": self.prefs(),
            "stats": stats,
            "attention_items": self._attention_items(findings),
            "colors": {"black": BLACK, "cream": CREAM},
        }

    @staticmethod
    def _attention_items(findings):
        """'확인할 일'의 실제 내용과 다음 행동. 펫이 고치지는 않는다(권한 자동 수정 없음)."""
        items = []
        for f in findings[:5]:
            do = "ro audit --fix" if f.startswith("권한 과다") else "ro audit"
            items.append({"what": log.redact(f).replace(str(Path.home()), "~"), "do": do})
        return items


UI_DIR = Path(__file__).with_name("pet_ui")  # 화면(디자인)은 여기, 이 파일은 기능만


def load_pet_html(ui_dir=UI_DIR):
    """pet_ui/의 pet.html 틀에 pet.css·pet.js를 끼워 한 페이지로 만든다. 서버는 이 한 장만 내보낸다."""
    tpl = (ui_dir / "pet.html").read_text(encoding="utf-8")
    css = (ui_dir / "pet.css").read_text(encoding="utf-8")
    js = (ui_dir / "i18n.js").read_text(encoding="utf-8") + "\n" + (ui_dir / "pet.js").read_text(encoding="utf-8")
    return tpl.replace("__RO_CSS__", css, 1).replace("__RO_JS__", js, 1)


PET_HTML = load_pet_html()


def render_html(token, prefs=None):
    """토큰과 저장된 화면 설정(재질·색·크기)을 넣어 페이지를 만든다. 설정은 고정 선택지만 통과시킨다."""
    p = {k: v for k, v in (prefs or {}).items()
         if k in ("material", "color", "panel", "size", "lang", "costume") and v in PREF_CHOICES[k]}
    lang = p.pop("lang", None) or default_lang()  # 언어는 __RO_LANG__ 한 곳으로만 넘긴다
    return (PET_HTML.replace("__RO_TOKEN__", token).replace("__RO_PREFS__", json.dumps(p))
            .replace("__RO_LANG__", lang))


def make_handler(runtime):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return

        def _send_json(self, status, payload):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _host_ok(self):
            # DNS 리바인딩 차단: 다른 도메인 이름으로 들어온 요청은 토큰이 박힌 페이지조차 내주지 않는다
            port = self.server.server_address[1]
            if self.headers.get("Host", "") in (f"127.0.0.1:{port}", f"localhost:{port}"):
                return True
            self._send_json(403, {"ok": False, "error": "invalid host"})
            return False

        def _token_ok(self):
            if hmac.compare_digest(self.headers.get("X-Ro-Token", ""), runtime.token):
                return True
            self._send_json(403, {"ok": False, "error": "invalid token"})
            return False

        def _guarded(self, fn):
            # 처리 중 예외가 나도 연결을 끊지 말고 JSON 500으로 알린다(본문에는 예외 종류만, 경로·내용은 싣지 않음)
            try:
                fn()
            except Exception as e:
                try:  # 나중에 원인을 찾을 수 있게 경로·예외 종류만 남긴다(요청 본문·메시지는 남기지 않음)
                    log.append("pet_error", f"{urlparse(self.path).path} {type(e).__name__}",
                               {"path": urlparse(self.path).path, "error": type(e).__name__}, log_dir=runtime.log_dir)
                except OSError:
                    pass
                try:
                    self._send_json(500, {"ok": False, "error": f"server error: {type(e).__name__}"})
                except OSError:
                    pass

        def do_GET(self):
            self._guarded(self._get)

        def do_POST(self):
            self._guarded(self._post)
            runtime.state_signal.notify()   # 화면 조작의 결과를 다음 폴링(최대 2초)까지 미루지 않는다

        def _get(self):
            if not self._host_ok():
                return
            parsed = urlparse(self.path)
            if parsed.path == "/":
                body = render_html(runtime.token, runtime.prefs()).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif parsed.path == "/api/state":
                if self._token_ok():
                    wait = parse_qs(parsed.query).get("wait", [None])[0]
                    deadline = time.monotonic() + STATE_WAIT_TIMEOUT
                    signal = runtime.state_signal
                    while True:
                        gen = signal.gen   # 계산 전에 읽어 두어야 계산 중에 온 신호를 놓치지 않는다
                        snapshot = runtime.snapshot(idle=bool(wait))
                        version = hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode("utf-8")).hexdigest()[:16]
                        remaining = deadline - time.monotonic()
                        if wait != version or remaining <= 0:
                            try:
                                self._send_json(200, {**snapshot, "version": version})
                            except (BrokenPipeError, ConnectionResetError):
                                pass  # 말풍선 전환으로 취소된 롱폴링은 오류 기록을 만들지 않는다.
                            break
                        signal.wait(gen, min(STATE_WAIT_INTERVAL, remaining))
            else:
                self._send_json(404, {"error": "not found"})

        def _post(self):
            if not (self._host_ok() and self._token_ok()):
                return
            try:
                length = int(self.headers.get("Content-Length", "0") or "0")
            except ValueError:
                self._send_json(400, {"ok": False, "error": "Invalid Content-Length."})
                return
            if length < 0:
                self._send_json(400, {"ok": False, "error": "Invalid Content-Length."})
                return
            if length > (notes.BODY_MAX if urlparse(self.path).path == "/api/notes" else 32768):   # 메모장만 한 장 통째로 받는다
                self._send_json(413, {"ok": False, "error": "Request is too large."})
                return
            raw = self.rfile.read(length).decode("utf-8", errors="replace")
            try:
                data = json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                self._send_json(400, {"ok": False, "error": "invalid json"})
                return
            if not isinstance(data, dict):  # 배열·숫자 본문은 500이 아니라 잘못된 요청이다
                self._send_json(400, {"ok": False, "error": "A JSON object is required."})
                return

            parsed = urlparse(self.path)
            if parsed.path == "/api/prefs":
                res = runtime.set_prefs(data)
                self._send_json(200 if res.get("ok") else 400, res)
            elif parsed.path == "/api/costume/keep":
                res = runtime.costume_keep(str(data.get("id") or ""))
                self._send_json(200 if res.get("ok") else 400, res)
            elif parsed.path == "/api/costume/buy":
                res = runtime.costume_buy()
                self._send_json(200 if res.get("ok") else 400, res)
            elif parsed.path == "/api/notes":
                res = runtime.notes_api(data)
                self._send_json(200 if res.get("ok") else 400, res)
            elif parsed.path == "/api/costume/state":
                self._send_json(200, {"ok": True, **runtime.costumes_state()})
            elif parsed.path == "/api/companion":
                res = runtime.companion_api(data)
                self._send_json(200 if res.get("ok") else 400, res)
            elif parsed.path == "/api/focus":
                if not isinstance(data.get("on"), bool):
                    self._send_json(400, {"ok": False, "error": "on must be true or false."})
                else:
                    self._send_json(200, runtime.set_focus(data["on"]))
            elif parsed.path == "/api/memory":
                res = runtime.learned_api(data)
                self._send_json(200 if res.get("ok") else 400, res)
            elif parsed.path == "/api/clipboard":
                res = runtime.clipboard_api(data)
                self._send_json(200 if res.get("ok") else 400, res)
            elif parsed.path == "/api/action":
                act = data.get("action") or data.get("name", "")
                res = runtime.trigger_action(act, data.get("duration", 4.0))
                self._send_json(200 if res.get("ok") else 400, res)
            else:
                self._send_json(404, {"ok": False, "error": "not found"})

    return Handler


def start_server(runtime, host="127.0.0.1", port=0):
    """로컬 루프백(127.0.0.1)에만 바인딩하는 HTTP 서버를 시작한다."""
    if host not in ("127.0.0.1", "localhost"):
        raise ValueError("pet 서버는 127.0.0.1(로컬 전용)에만 바인딩할 수 있습니다.")
    # ThreadingHTTPServer.daemon_threads=True: 롱폴링이 종료를 붙잡지 않는다.
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(runtime))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def swift_source_path():
    return Path(__file__).resolve().parent / "pet_mac.swift"


def ensure_mac_binary(force_build=False):
    """macOS 네이티브 오버레이 바이너리를 컴파일(캐시)하고 경로를 반환한다.

    앱 번들(.app)은 미리 컴파일한 바이너리를 RO_PET_HOST로 알려 준다. 그러면 swiftc 없이도 실행된다.
    """
    prebuilt = os.environ.get("RO_PET_HOST")
    if prebuilt and not force_build and os.access(prebuilt, os.X_OK):
        return Path(prebuilt)
    src = swift_source_path()
    if not src.exists() or not shutil.which("swiftc"):
        return None
    cache_dir = Path(tempfile.gettempdir()) / f"ro-pet-{os.getuid()}"
    fsutil.ensure_dir(cache_dir)
    bin_path = cache_dir / "ro-pet-host"
    if not force_build and bin_path.exists() and bin_path.stat().st_mtime >= src.stat().st_mtime:
        return bin_path
    cmd = ["swiftc", "-O", str(src), "-o", str(bin_path), "-framework", "AppKit", "-framework", "WebKit", "-framework", "Carbon",
           "-framework", "IOKit", "-framework", "CoreAudio", "-framework", "AVFoundation"]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f"macOS 펫 오버레이 컴파일 실패:\n{r.stderr}")
    os.chmod(bin_path, 0o700)
    return bin_path


def _is_pet_process(pid, key):
    """PID가 재사용됐을 수 있으니 명령줄이 실제 ro pet / ro-pet-host일 때만 참."""
    r = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True, timeout=5)
    cmd = r.stdout.strip()
    if key == "host_pid":
        return "ro-pet-host" in cmd
    args = [Path(a).name for a in cmd.split()]
    return "ro" in args and "pet" in args  # `ro pet …` 또는 `python -m ro pet …`


def stop_existing_pets(home=config.HOME):
    """이미 실행 중인 이전 ro pet / ro-pet-host 프로세스를 모두 정리해 중복 실행(2마리 현상)을 막는다."""
    pid_file = Path(home).expanduser() / "pet.pid"
    my_pid = os.getpid()
    if pid_file.exists():
        try:
            info = json.loads(pid_file.read_text(encoding="utf-8"))
            for key in ("host_pid", "py_pid"):
                old_pid = info.get(key)
                if (isinstance(old_pid, int) and old_pid > 1 and old_pid != my_pid
                        and _is_pet_process(old_pid, key)):
                    try:
                        os.kill(old_pid, signal.SIGTERM)
                    except OSError:
                        pass
        except Exception:
            pass
    if sys.platform == "darwin":
        try:
            # 이름이 정확히 ro-pet-host인 내 프로세스만(-f는 그 글자가 든 편집기·터미널까지 끝낸다)
            subprocess.run(["pkill", "-U", str(os.getuid()), "-x", "ro-pet-host"], capture_output=True, timeout=5)
        except subprocess.TimeoutExpired:
            pass


def _write_pid_file(home, host_pid=None):
    pid_file = Path(home).expanduser() / "pet.pid"
    fsutil.atomic_write(pid_file, json.dumps({"py_pid": os.getpid(), "host_pid": host_pid}))


def _read_host(runtime, stream):
    for line in stream:
        try:
            if runtime.on_host_line(line):
                runtime.state_signal.notify()
        except Exception:   # 센서 한 줄 때문에 펫이 멈추지 않는다
            continue


def launch(port=0, mode="overlay", wander=True, build_only=False, no_kill=False):
    """macOS 데스크톱 오버레이+메뉴바 펫(기본) 또는 브라우저 모드로 실행한다."""
    if build_only:
        path = ensure_mac_binary(force_build=True)
        return str(path) if path else None

    if not no_kill:
        stop_existing_pets()
    runtime = PetRuntime()
    server = start_server(runtime, "127.0.0.1", port)
    actual_port = server.server_address[1]
    url = f"http://127.0.0.1:{actual_port}/"
    log.append("pet", "펫 시작", {"port": actual_port, "mode": mode}, log_dir=runtime.log_dir)
    child_proc = None

    def _cleanup(*_args):
        if child_proc and child_proc.poll() is None:
            try:
                child_proc.terminate()
                child_proc.wait(timeout=1.5)   # 호스트가 메모의 마지막 글자를 이 서버에 저장할 때까지 기다린다
            except (OSError, subprocess.TimeoutExpired):
                pass

    atexit.register(_cleanup)
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, lambda s, f: (_cleanup(), sys.exit(0)))
        except ValueError:
            pass

    try:
        if mode == "overlay" and sys.platform == "darwin":
            bin_path = ensure_mac_binary()
            if bin_path:
                print(f"ro pet running (desktop overlay + menu bar): {url}  [quit: Ctrl+C or the menu bar icon]")
                cmd = [str(bin_path), "--url", url]
                if wander:
                    cmd.append("--wander")
                else:
                    cmd.append("--no-wander")
                if no_kill:
                    cmd.append("--no-kill")
                child_proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                              text=True, bufsize=1, encoding="utf-8")
                runtime.attach_host(child_proc.stdin)
                threading.Thread(target=_read_host, args=(runtime, child_proc.stdout),
                                 daemon=True, name="ro-host-pipe").start()
                runtime.sync_sensor_host()
                runtime.sync_clipboard_host()
                _write_pid_file(runtime.home, child_proc.pid)
                threading.Thread(target=_costume_watch, args=(runtime,), daemon=True, name="ro-costume-watch").start()
                threading.Thread(target=_companion_watch, args=(runtime,), daemon=True, name="ro-companion").start()
                child_proc.wait()
                return url
        _write_pid_file(runtime.home, None)
        import webbrowser
        print(f"ro pet running (browser): {url}  [quit: Ctrl+C]")
        webbrowser.open(url)
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nQuitting ro pet.")
    finally:
        _cleanup()
        server.shutdown()
        server.server_close()
    return url


def _costume_watch(runtime):
    """산 코스튬 받기: 구매 대기 중에만 15초마다 확인한다(licensenet.costume_due가 정한다). 그 밖엔 연락하지 않는다."""
    while True:
        try:
            runtime.costume_tick()
        except Exception:   # 연락 실패가 펫을 멈추지 않는다
            pass
        time.sleep(licensenet.PENDING_EVERY)


def _companion_watch(runtime, every=None):
    """하루 동행: 30초마다 낼 때인지 본다. 판단이 실패해도 펫은 멈추지 않는다."""
    if every is None:   # 시험용 빠른 주기는 import 때가 아니라 부를 때의 환경 변수로 정한다
        every = 5 if os.environ.get("RO_COMPANION_FAST") else 30
    from . import companion
    if os.environ.get("RO_COMPANION_PREVIEW"):   # 시험용: 시작 6초 뒤 한 줄을 바로 띄워 모양을 확인한다(상한·기록에는 안 셈)
        time.sleep(6)
        lang = runtime.prefs().get("lang") or default_lang()
        text = companion.LINES["morning"][0 if lang == "ko" else 1]
        runtime.send_host({"cmd": "say", "id": "preview", "text": text, "ms": 9000})
    while True:
        try:
            runtime.companion_tick()
            runtime.push_bq_state()
        except Exception:
            pass
        time.sleep(every)
