"""Ro 하루 동행: 아침부터 퇴근까지 곁에 있다가, 쉬는 걸 잊은 순간 한 문장으로 말을 거는 층.

판단만 한다. 화면은 호스트(pet_mac.swift)의 `say` 명령이 그린다. 이 모듈은 파일 이름·경로·본문·키 입력을 보지 않고,
`~/.ro/companion/state.json`에 '오늘 몇 번, 언제 말했는지'만 남긴다(메타 통계).

지키는 약속(docs/COMPANION-DESIGN.md):
- 하루 최대 CAP번. 마지막에 말한 지 MIN_GAP 안이면 건너뛴다. 같은 상황에서 연달아 다시 부르지 않는다.
- 답이 없어도 다시 확인하지 않는다(점심은 하루 한 번, 휴식 제안은 BREAK_REOFFER 간격).
- 날씨는 실제로 알 때만 말한다. 지금은 날씨 출처가 없어서 쌀쌀한 날 문구는 ctx["weather"]=="chilly"일 때만 나간다.
- 조용히 두기(꺼짐·집중 모드·전체 화면·카메라/마이크·보안 입력) 중에는 아무것도 내지 않는다.
- 첫 실행 동의 전·거절 뒤에는 아무 말도 하지 않는다(2026-12-09 사용자 결정). 입력 멈춤 센서는 동의 뒤에만 들어오고,
  센서가 없으면 지금 타이핑 중인지 알 수 없어서 때 안부도 내지 않는다.
- 말 거는 때는 시각표가 아니라 '지금 받아줄 만한 순간인가'로 정한다: 타이핑 중이면 기다리고, 입력이 잠깐 멈춘 틈이나 막 돌아온 때만 말한다.
- 얼마나 자주 말할지는 이 사람의 반응으로 배운다(patience): 무시되면 간격이 늘고, 받아주면 줄어든다. 하루 지나면 절반만 남긴다.
- 제안하기 자리(`offer`)는 같은 문을 지난다. 상한·간격·조용히 두기를 건너뛰는 제안은 없다.
"""
import json
import os
import secrets
import time
from pathlib import Path

from . import config, fsutil

# 시험용: RO_COMPANION_FAST=1이면 시간 규칙을 1/60로 줄인다(60분 → 1분). 자리 비움만 센서 주기(5초)보다 길게 20초로 둔다
_FAST = bool(os.environ.get("RO_COMPANION_FAST"))
_K = 1 / 60 if _FAST else 1

CAP = 4                                       # 하루 안부 상한(아침·점심·휴식·마무리·제안 합계)
MIN_GAP = 20 * 60 * _K                        # 초. 마지막 말 뒤 이만큼은 조용히(기본값. 실제 간격은 × patience)
PAUSE_MIN = 8 if not _FAST else 3             # 초. 입력이 이만큼 멈춰야 '틈'이다(타이핑 중에는 말하지 않는다)
RETURN_GRACE = 60 * _K if not _FAST else 5    # 초. 막 돌아온/켠 뒤 이 안은 틈으로 본다
PATIENCE_MIN, PATIENCE_MAX = 0.75, 6.0        # 간격 배수 범위: 15분 ~ 2시간
PATIENCE_ON = {"accepted": 0.8, "back": 0.8, "ignored": 1.5, "dismissed": 2.0}
AWAY_GAP = max(20, 5 * 60 * _K)               # 초. 입력이 이만큼 멈추면 자리를 비운 것
BREAK_AFTER = 60 * 60 * _K                    # 초. 연속 작업 이만큼 뒤 첫 휴식 제안(사용자 테스트 시작 가설, 조정 대상)
BREAK_REOFFER = 60 * 60 * _K                  # 초. 휴식 제안 사이 최소 간격
MAX_BREAKS = 2                                # 하루 휴식 제안 상한
RETURN_WITHIN = 90 * 60 * _K                  # 초. 휴식 제안 뒤 이 안에 돌아오면 '다녀왔어요' 한 번
AWAY_MAX = 3 * 3600 * _K                      # 초. 이보다 오래 비웠으면 돌아온 인사는 하지 않는다
STALE_SENSOR = 3 * AWAY_GAP                   # 초. 센서 소식이 이만큼 끊기면(잠자기·잠금) 새 작업 구간으로 본다
EVENING_WORK = 20 * 60 * _K                   # 초. 마무리 안부 전에 이만큼 일하고 있어야 한다
MORNING = (5 * 60, 11 * 60 + 30)    # 분(자정 기준) [시작, 끝)
LUNCH = (11 * 60 + 30, 14 * 60)
EVENING_FROM = 18 * 60
CHAR_MS = 45               # 호스트가 한 글자 치는 시간
FILE = "companion/state.json"   # 하위 폴더: 펫의 홈 *.json 서명(디스크 재읽기 판단)을 건드리지 않는다

# 문구: key → (ko, en). 상황 하나에 한 문장, 제안은 의문형 하나만, 지시·재촉·죄책감 없이.
# ro는 1인칭(ko는 주어를 거의 생략, 쓰면 '저'), 이름을 쓰면 소문자 ro. 생김새(입·눈·귀·둥근 몸) 이야기와 ro가 알 수 없는 단정은 쓰지 않는다(감사 2026-12-11 #5).
LINES = {
    "morning": ("잘 잤어요? 저는 충전 다 했어요. 오늘도 천천히 시작해요.",
               "Sleep well? I'm all charged up. No rush this morning."),
    "chilly": ("오늘 쌀쌀하네요. 따뜻하게 입고 나왔어요?",
              "Chilly today. Did you bring something warm?"),
    "lunch": ("점심 먹었어요? 저는 여기서 메뉴 구경만 할게요.",
             "Had lunch? I'll just be here browsing the menu."),
    "break": ("벌써 {dur}째예요. 차 한잔 어때요?",
             "{dur} in. How about a cup of tea?"),
    "tea": ("차 한잔 하고 올래요? 자리는 제가 지킬게요.",
           "Tea break? I'll hold the fort."),
    "water": ("물 한 모금 어때요? 여기서 기다릴게요.",
             "A sip of water? I'll be right here."),
    "eyes": ("화면을 오래 봤네요. 잠깐 먼 데 볼래요?",
            "Been a while on the screen. Want to look somewhere far for a moment?"),
    "stretch": ("한참 일했네요. 기지개 한 번 어때요?",
               "You've been at it a while. A quick stretch?"),
    "walk": ("창가까지 잠깐 걸어볼래요? 저는 여기서 기다릴게요.",
            "A short walk to the window? I'll wait here."),
    "hands": ("손가락도 잠깐 쉬어 볼까요? 키보드는 제가 봐 둘게요.",
             "A little rest for your fingers? I'll watch the keyboard."),
    "sleepy": ("나른한 오후네요. 물 한 모금 어때요?",
              "The afternoon is loading slowly. A sip of water?"),
    "back_tea": ("다녀왔어요? 천천히 다시 시작해요.",
                "Welcome back. No rush getting started."),
    "back_stretch": ("다녀왔어요? 좀 개운해졌으면 좋겠어요.",
                    "Back? I hope you feel a little lighter."),
    "back_walk": ("바깥 공기 어땠어요? 자리는 그대로 지켜 뒀어요.",
                 "How was the fresh air? I kept your spot."),
    "day_ask": ("오늘 하루 어땠어요? 어떤 하루였든 저는 여기 있었어요.",
               "How was your day? I'm right here either way."),
    "wrap": ("오늘은 여기까지 해도 괜찮아요. 저장은 했죠?",
            "It's fine to stop here. Everything saved?"),
    "late": ("이 시간까지 같이 일하다니, 저도 야근수당 받고 싶어요. 슬슬 마무리할까요?",
            "Working this late together? I want overtime pay too. Wrap up soon?"),
}
# 휴식 제안 돌려 쓰기. 첫 제안은 시간이 들어간 기본 문구, 그다음은 이 순서로 돈다
BREAK_CYCLE = ("tea", "water", "eyes", "stretch", "walk", "hands")
BACK_FOR = {"stretch": "back_stretch", "walk": "back_walk"}   # 그 밖의 휴식은 back_tea
# 이 패턴이 들어간 문장은 제안으로 내보내지 않는다(죄책감·재촉). offer()가 검사한다
OFFER_BANNED = ("왜 ", "빨리", "아직도", "안 쉬", "미안", "must", "hurry", "still haven't")


def _day(t):
    return time.strftime("%Y-%m-%d", time.localtime(t))


def _minutes(t):
    lt = time.localtime(t)
    return lt.tm_hour * 60 + lt.tm_min


def duration_text(seconds, lang="ko"):
    """연속 작업 시간을 '1시간 20분'·'2시간'처럼. 한 시간 아래는 분만."""
    m = max(1, int(seconds // 60))
    h, mm = divmod(m, 60)
    if lang == "ko":
        return f"{h}시간 {mm}분" if h and mm else (f"{h}시간" if h else f"{mm}분")
    return f"{h}h {mm}m" if h and mm else (f"{h}h" if h else f"{mm}m")


class Companion:
    def __init__(self, home=config.HOME, clock=time.time):
        self.home, self.clock = home, clock
        self.path = Path(home) / FILE
        self.day = None
        self.shown = []            # 오늘 낸 줄: {"slot","at","kind"}
        self.work_start = None     # 지금 작업 구간의 시작(없으면 비운 상태이거나 모름)
        self.away_since = None
        self.last_sensor = None
        self.sensing = False       # 센서(idle)가 한 번이라도 들어왔는지. 없으면 휴식 제안을 하지 않는다
        self._returned = None      # 방금 돌아온 사람이 비운 시간(초). 한 번 쓰면 비운다
        self.pending_back = None   # 휴식 제안 뒤 돌아오기를 기다리는 {"slot","at"}
        self.current = None        # 지금 보이는 줄 {"id","text","until",...}
        self.idle_s = None         # 마지막으로 받은 입력 멈춤(초)과 받은 시각
        self.idle_at = None
        self.patience = 1.0        # 말 거는 간격 배수. 반응으로 배운다
        self.handlers = {}         # 제안 key → 수락 시 할 일(아직 등록된 것 없음)
        self._offers = {}          # 줄 id → 제안 key
        self._load()

    # ---- 저장(메타 통계만) ----
    def _load(self):
        try:
            data = json.loads(self.path.read_text())
        except (OSError, ValueError):
            return
        if isinstance(data, dict) and isinstance(data.get("shown"), list):
            self.day = data.get("day")
            self.shown = [s for s in data["shown"] if isinstance(s, dict) and "slot" in s and "at" in s]
            p = data.get("patience")
            if isinstance(p, (int, float)) and PATIENCE_MIN <= p <= PATIENCE_MAX:
                self.patience = float(p)

    def _save(self):
        try:
            fsutil.atomic_write(self.path, json.dumps({"day": self.day, "shown": self.shown, "patience": round(self.patience, 3)},
                                                     ensure_ascii=False))
        except OSError:
            pass

    def _roll(self, now):
        today = _day(now)
        if self.day != today:
            self.day, self.shown, self.pending_back = today, [], None
            self.patience = 1 + (self.patience - 1) * 0.5     # 어제의 반응은 절반만 남긴다
            self._save()

    # ---- 센서 ----
    def on_idle(self, seconds, now=None):
        """호스트가 보낸 입력 멈춤(초). 작업 구간·자리 비움·돌아옴을 따라간다."""
        now = self.clock() if now is None else now
        try:
            seconds = float(seconds)
        except (TypeError, ValueError):
            return
        stale = self.last_sensor is not None and now - self.last_sensor > STALE_SENSOR
        self.last_sensor, self.sensing = now, True
        self.idle_s, self.idle_at = seconds, now
        if stale and self.work_start is not None:       # 잠자기·잠금 동안 소식이 끊김: 구간을 끊는다
            self.away_since, self.work_start = now - STALE_SENSOR, None   # 끊긴 시점은 모른다. 길게 비운 것으로 본다
        if seconds >= AWAY_GAP:
            if self.work_start is not None:
                self.away_since, self.work_start = now - seconds, None
        elif self.work_start is None:
            self.work_start = now - seconds
            self._returned = (now - self.away_since) if self.away_since else None
            self.away_since = None

    def work_seconds(self, now=None):
        now = self.clock() if now is None else now
        return None if self.work_start is None else max(0.0, now - self.work_start)

    # ---- 판단 ----
    def _counted(self):
        return [s for s in self.shown if s.get("kind") != "back"]

    def _quiet(self, ctx):
        return bool(ctx.get("quiet") or ctx.get("focus") or ctx.get("fullscreen") or ctx.get("capture")
                    or ctx.get("secure") or ctx.get("consented") is False)

    def _present(self):
        """지금 앞에 있다고 볼 수 있는가. 센서가 없으면 모르니 없다고 본다(동의 전에는 말하지 않는다)."""
        return self.sensing and self.work_start is not None

    def _learn(self, outcome):
        self.patience = min(PATIENCE_MAX, max(PATIENCE_MIN, self.patience * PATIENCE_ON[outcome]))

    def _settle(self, now):
        """보인 줄이 반응 없이 지나갔으면 '무시됨'으로 배운다. 반응이 온 줄은 respond()가 이미 정산했다."""
        cur = self.current
        if cur and not cur.get("settled") and now >= cur["until"]:
            cur["settled"] = True
            if cur.get("kind") != "back":
                self._learn("ignored")
                self._save()

    def receptive(self, now):
        """지금 말을 걸어도 되는 순간인가. 센서가 없으면 알 수 없으니 아니다(동의 전에는 말하지 않는다).
        타이핑 중이면 아니다. 입력이 PAUSE_MIN 이상 멈췄거나, 막 돌아온/켠 때는 맞다. 센서 소식이 끊겼으면 모르니 아니다."""
        if not self.sensing:
            return False
        if self.idle_at is None or now - self.idle_at > STALE_SENSOR:
            return False
        if self.work_start is not None and now - self.work_start < RETURN_GRACE:
            return True
        idle = self.idle_s + max(0.0, now - self.idle_at)
        return PAUSE_MIN <= idle < AWAY_GAP

    def _gate(self, now, ctx, reserve=0):
        if self._quiet(ctx):
            return False
        self._settle(now)
        counted = self._counted()
        if len(counted) + reserve >= CAP:
            return False
        if counted and now - counted[-1]["at"] < MIN_GAP * self.patience:
            return False
        if not self.receptive(now):
            return False
        return self.current is None or now >= self.current["until"]

    def _pick_break(self, now):
        n = sum(1 for s in self.shown if s.get("kind") == "break")
        if n == 0:
            return "break"
        if 13 * 60 <= _minutes(now) < 16 * 60 and "sleepy" not in {s["slot"] for s in self.shown}:
            return "sleepy"
        yday = time.localtime(now).tm_yday
        return BREAK_CYCLE[(yday + n) % len(BREAK_CYCLE)]

    def decide(self, now=None, ctx=None):
        """지금 낼 줄의 (slot, kind) 또는 None. 상태는 바꾸지 않는다."""
        now = self.clock() if now is None else now
        ctx = ctx or {}
        self._roll(now)
        slots = {s["slot"] for s in self.shown}
        mins = _minutes(now)
        back = self.pending_back
        if back and self._returned is not None and not self._quiet(ctx) and self.work_start is not None:
            if AWAY_GAP <= self._returned <= AWAY_MAX and now - back["at"] <= RETURN_WITHIN:
                return BACK_FOR.get(back["slot"], "back_tea"), "back"
        if not self._present():
            return None
        if self._gate(now, ctx):
            if MORNING[0] <= mins < MORNING[1] and "morning" not in slots and "chilly" not in slots:
                return ("chilly" if ctx.get("weather") == "chilly" else "morning"), "greet"
            if LUNCH[0] <= mins < LUNCH[1] and "lunch" not in slots:
                return "lunch", "greet"
            if mins >= EVENING_FROM or mins < 4 * 60:
                done = {"day_ask", "wrap", "late"} & slots
                work = self.work_seconds(now)
                if not done and (work is None or work >= EVENING_WORK):
                    return ("late" if (mins >= 23 * 60 or mins < 4 * 60) else
                            "wrap" if mins >= 21 * 60 else "day_ask"), "wrap"
        evening_done = bool({"day_ask", "wrap", "late"} & slots)
        if self.sensing and self._gate(now, ctx, reserve=0 if evening_done else 1):
            work = self.work_seconds(now)
            breaks = [s for s in self.shown if s.get("kind") == "break"]
            if (work is not None and work >= BREAK_AFTER and len(breaks) < MAX_BREAKS
                    and (not breaks or now - breaks[-1]["at"] >= BREAK_REOFFER)):
                return self._pick_break(now), "break"
        return None

    def _render(self, slot, lang, now, extra=None):
        ko, en = LINES[slot]
        text = ko if lang == "ko" else en
        if "{dur}" in text:
            text = text.format(dur=duration_text(self.work_seconds(now) or BREAK_AFTER, lang))
        return text

    def _emit(self, slot, kind, text, now, offer=None):
        line = {"id": secrets.token_hex(6), "slot": slot, "kind": kind, "text": text,
                "ms": min(14000, 4000 + len(text) * CHAR_MS), "at": now}
        line["until"] = now + line["ms"] / 1000 + len(text) * CHAR_MS / 1000
        self.current = line
        self.shown.append({"slot": slot, "at": now, "kind": kind})
        if kind == "back":
            self.pending_back, self._returned = None, None
            self._learn("back")      # 쉬자는 말을 듣고 다녀왔다 = 받아줬다
        elif kind == "break":
            self.pending_back, self._returned = {"slot": slot, "at": now}, None
        if offer:
            self._offers[line["id"]] = offer
        self._save()
        return {k: line[k] for k in ("id", "slot", "kind", "text", "ms")}

    def tick(self, now=None, ctx=None, lang="ko"):
        """낼 때가 되면 줄 하나를 만들어 돌려준다(아니면 None). 호출하는 쪽이 호스트로 보낸다."""
        now = self.clock() if now is None else now
        hit = self.decide(now, ctx)
        if hit is None:
            return None
        slot, kind = hit
        return self._emit(slot, kind, self._render(slot, lang, now), now)

    # ---- 제안하기 자리 ----
    def offer(self, key, text, now=None, ctx=None, handler=None):
        """다른 기능이 한 문장 제안을 얹는 문. 상한·간격·조용히 두기를 똑같이 지난다.
        text는 {"ko","en"} 한 쌍 또는 문자열. 줄바꿈·질문 폭주·죄책감 문구는 거절한다. handler는 수락 때 불린다.
        반환: 줄 dict 또는 None(지금은 낼 수 없음)."""
        now = self.clock() if now is None else now
        ctx = ctx or {}
        texts = text if isinstance(text, dict) else {"ko": text, "en": text}
        for t in texts.values():
            if (not t or "\n" in t or len(t) > 120 or t.count("?") + t.count("？") > 1
                    or any(b in t for b in OFFER_BANNED)):
                raise ValueError("제안은 한 문장, 지시·재촉·죄책감 없이 씁니다")
        self._roll(now)
        slot = "offer:" + key
        if slot in {s["slot"] for s in self.shown} or not self._present() or not self._gate(now, ctx):
            return None
        if handler:
            self.handlers[key] = handler
        lang = ctx.get("lang", "ko")
        return self._emit(slot, "offer", texts.get(lang) or texts["ko"], now, offer=key)

    def respond(self, line_id, outcome):
        """줄에 대한 사용자의 반응. 제안이 수락되면 등록된 handler를 부른다. 반환: 처리했는지."""
        if outcome not in ("accepted", "ignored", "dismissed"):
            return False
        key = self._offers.pop(line_id, None)
        is_current = bool(self.current and self.current["id"] == line_id)
        if not (key or is_current):
            return False   # 내가 내보낸 적 없는 줄의 반응은 받지 않는다
        if is_current:
            self.current["until"] = 0
            if not self.current.get("settled"):
                self.current["settled"] = True
                self._learn("accepted" if outcome == "accepted" else outcome)
                self._save()
        if key and outcome == "accepted":
            fn = self.handlers.get(key)
            if fn:
                fn()
        return True

    # ---- 화면용 상태 ----
    def snapshot(self, now=None):
        now = self.clock() if now is None else now
        self._roll(now)
        counted = self._counted()
        cur = self.current if self.current and now < self.current["until"] else None
        return {"today": len(counted), "cap": CAP, "patience": round(self.patience, 2),
                "line": {k: cur[k] for k in ("id", "slot", "kind", "text", "ms")} if cur else None,
                "sensing": self.sensing}
