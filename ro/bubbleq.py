"""ro mini 말풍선 질문 엔진(docs/BUBBLE-SURVEY-DESIGN.md): 언제 한 번 물을지 정하고, 답을 이 Mac에만 쌓는다.

판단만 한다. 말풍선은 호스트(pet_mac.swift)가 그리고, 답이 오면 이 모듈이 검사해서 `~/.ro/bubble-survey.jsonl`(0600)에 한 줄 쌓는다.
지키는 약속:
- 하루 최대 1문항, 직전 노출 뒤 20시간, 같은 문항은 30일 안에 다시 안 묻는다. Day 14(Q20)가 끝나면 자동으로 마친다.
- 타이핑 중·타이핑이 끝난 지 8초 안·보안 입력·펫 드래그·전체 화면·카메라/마이크(화면 공유)·집중 모드 중에는 절대 띄우지 않고 기다린다.
  입력 멈춤 신호를 모르면(센서 동의 전·소식 끊김) 조용하다고 확인하지 못하니 띄우지 않는다.
- 연속 2번 1초 안에 닫히거나 무시되면 Q16만 한 번 띄운다. `freq_mute`를 고르면 영구 중지한다.
- 모든 답은 로컬에만 쌓는다. 자동 전송은 없다. 전송 창구(`LiveSender`, licensenet 경유)가 있고 사용자가 그 답 하나를 승인했을 때만 나간다.
- 쌓거나 보내는 한 레코드는 `validate_record`의 화이트리스트 밖의 값을 갖지 못한다(파일 이름·경로·창 제목·앱 내용·기기 식별값·IP 없음).
- 자유 글은 이메일·전화번호·경로·파일 이름·IP·식별값을 가리고, 비밀값으로 보이면 통째로 버린다.
"""
import json
import os
import random
import re
import secrets
import time
from pathlib import Path

from . import config, fsutil, log
from . import qcatalog as qc

FILE = "bubble-survey.jsonl"
STATE = "bubbleq/state.json"      # 하위 폴더: 펫의 홈 *.json 서명(디스크 재읽기 판단)을 건드리지 않는다

COOLDOWN = 20 * 3600              # 직전 노출 뒤 이만큼 지나야 다음 문항
REPEAT_BLOCK = 30 * 86400         # 같은 문항 재노출 금지
TYPING_QUIET = 8.0                # 입력이 이만큼 멈춰야 띄운다
AWAY = 300.0                      # 입력이 이만큼 멈췄으면 자리를 비운 것(띄우지 않는다)
RETURN_FROM = 60.0                # 이만큼 쉬다가 입력이 다시 들어오면 '돌아옴'
STALE = 15 * 60                   # 센서 소식이 이만큼 끊기면 모르는 상태로 본다
SHOW_ACK_WAIT = 5.0               # 호스트가 '보였다'고 답하기를 기다리는 시간
PENDING_MAX = 45.0                # 보인 뒤 이만큼 아무 소식이 없으면 무시된 것으로 본다(호스트 쪽 제한은 30초)
QUICK_CLOSE_MS = 1000
LAT_MIN, LAT_MAX = 50, 60000
FIRST_PROGRESS_DAYS = 14
TAG_TTL = {"idle_return": 120, "reaction": 30, "wander_end": 30, "face": 30, "click": 30,
           "edge_move": 30, "customize": 60}
TIME_BUCKETS = ("night", "morning", "afternoon", "evening")
MODES = ("desktop", "menubar")
RECORD_KEYS = {"schema_version", "question_id", "choice_code", "choice_order", "latency_ms", "dismissed", "free_text", "context"}
CONTEXT_KEYS = {"edition", "days_since_install", "display_mode", "wander_enabled", "customized_ever", "time_bucket"}
HOST_TAGS = {"reaction", "wander_end", "face", "click", "edge_move"}   # 호스트·펫이 알려 줄 수 있는 사건 이름


# ---- 자유 글 가리기 ----
# 한국어는 조사가 글자에 바로 붙는다("010-1234-5678로"). 그래서 경계는 \b가 아니라 ASCII 글자·숫자 기준으로 잡는다
_L = r"(?<![A-Za-z0-9_])"
_R = r"(?![A-Za-z0-9_])"
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
PATH = re.compile(r"(?:~/|/Users/|/home/|/Volumes/|/private/|/var/|/tmp/|/etc/|/Library/|[A-Za-z]:\\)\S*")
FILE_NAME = re.compile(_L + r"[\w-]+\.(?:pdf|docx?|xlsx?|pptx?|txt|png|jpe?g|gif|zip|py|js|ts|swift|md|csv|key|numbers|pages|mov|mp4|dmg)" + _R,
                       re.IGNORECASE)
IPV4 = re.compile(_L + r"(?:\d{1,3}\.){3}\d{1,3}" + _R)
IPV6 = re.compile(_L + r"(?:[0-9a-f]{1,4}:){2,7}[0-9a-f]{1,4}" + _R, re.IGNORECASE)
UUID = re.compile(_L + r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}" + _R, re.IGNORECASE)
MAC = re.compile(_L + r"(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}" + _R, re.IGNORECASE)
PHONE = re.compile(_L + r"\+?\(?\d[\d\s().-]{6,}\d" + _R)
SECRETISH = re.compile(
    _L + r"(?:sk|pk|rk|ghp|gho|ghs|github_pat|xox[abp]|AKIA|AIza|sb_secret|sb_publishable)[-_A-Za-z0-9]{6,}"
    r"|eyJ[\w-]{8,}\.[\w-]{4,}\.[\w-]{2,}"
    r"|(?<![A-Za-z0-9/_])[A-Za-z0-9+/_=-]{28,}(?![A-Za-z0-9/_])")
CONTROL = re.compile(r"[\x00-\x1f\x7f]+")


def _phone_sub(m):
    return "[phone]" if sum(ch.isdigit() for ch in m.group(0)) >= 8 else m.group(0)


def mask_free_text(text, max_len=40):
    """자유 글을 가린다. 비밀값으로 보이면 None(통째로 버림). 비면 None. 결과는 max_len자 이내."""
    if not isinstance(text, str):
        return None
    t = CONTROL.sub(" ", text).strip()
    if not t:
        return None
    if SECRETISH.search(t) or log.redact(t) != t:
        return None
    for pat, mask in ((EMAIL, "[email]"), (PATH, "[path]"), (UUID, "[id]"), (MAC, "[id]"), (IPV4, "[ip]"),
                      (IPV6, "[ip]"), (FILE_NAME, "[file]")):
        t = pat.sub(mask, t)
    t = PHONE.sub(_phone_sub, t)
    t = re.sub(r"\s+", " ", t).strip()[:max_len].strip()
    return t or None


# ---- 레코드 검사(화이트리스트) ----
def validate_record(rec):
    """쌓거나 보내기 전 마지막 문. 화이트리스트 밖의 키·값이면 ValueError."""
    if not isinstance(rec, dict) or set(rec) != RECORD_KEYS:
        raise ValueError("record keys")
    if rec["schema_version"] != qc.SCHEMA_VERSION or isinstance(rec["schema_version"], bool):
        raise ValueError("schema_version")
    qid = rec["question_id"]
    if qid not in qc.BY_ID:
        raise ValueError("question_id")
    q = qc.BY_ID[qid]
    if not isinstance(rec["dismissed"], bool):
        raise ValueError("dismissed")
    lat = rec["latency_ms"]
    if isinstance(lat, bool) or not isinstance(lat, int) or not LAT_MIN <= lat <= LAT_MAX:
        raise ValueError("latency_ms")
    base = [c["code"] for c in q["choices"]]
    order = rec["choice_order"]
    if not isinstance(order, list) or sorted(order) != sorted(base):
        raise ValueError("choice_order")
    if rec["dismissed"]:
        if rec["choice_code"] is not None or rec["free_text"] is not None:
            raise ValueError("dismissed record carries an answer")
    else:
        if rec["choice_code"] not in qc.codes(qid):
            raise ValueError("choice_code")
        ft = rec["free_text"]
        if ft is not None:
            if q["kind"] != "text" or rec["choice_code"] != qc.TEXT_CODE or not isinstance(ft, str):
                raise ValueError("free_text not allowed here")
            if len(ft) > q["max_len"] or mask_free_text(ft, q["max_len"]) != ft:
                raise ValueError("free_text not clean")
        elif rec["choice_code"] == qc.TEXT_CODE:
            raise ValueError("text answer without text")
    ctx = rec["context"]
    if not isinstance(ctx, dict) or set(ctx) != CONTEXT_KEYS:
        raise ValueError("context keys")
    d = ctx["days_since_install"]
    if (ctx["edition"] != "mini" or isinstance(d, bool) or not isinstance(d, int) or not 0 <= d <= 3650
            or ctx["display_mode"] not in MODES or not isinstance(ctx["wander_enabled"], bool)
            or not isinstance(ctx["customized_ever"], bool) or ctx["time_bucket"] not in TIME_BUCKETS):
        raise ValueError("context values")
    return rec


def clamp_latency(ms):
    try:
        v = int(round(float(ms)))
    except (TypeError, ValueError):
        return LAT_MIN
    return max(LAT_MIN, min(LAT_MAX, v))


def time_bucket(t):
    h = time.localtime(t).tm_hour
    return "morning" if 5 <= h < 12 else "afternoon" if 12 <= h < 18 else "evening" if 18 <= h < 22 else "night"


def _day(t):
    return time.strftime("%Y-%m-%d", time.localtime(t))


# ---- 전송 창구 ----
class Sender:
    """사용자가 승인한 '답 하나'를 밖으로 보내는 자리. 창구가 없으면 available()가 False라 승인 질문 자체가 나가지 않는다."""

    def available(self):
        return False

    def send(self, record):
        raise NotImplementedError


class LiveSender(Sender):
    """발급기(Cloudflare Worker)의 /survey로 보낸다. 주소가 없으면 창구가 없는 것과 같다. 연락은 licensenet 한 곳에서만 한다."""

    def available(self):
        from . import licensenet
        return bool(licensenet._issuer())

    def send(self, record):
        from . import licensenet
        return licensenet.send_survey(validate_record(record))


class BubbleQ:
    def __init__(self, home=config.HOME, clock=time.time, rng=None, sender=None):
        self.home, self.clock = home, clock
        self.rng = rng or random.Random()
        self.sender = sender or Sender()
        self.root = Path(home).expanduser()
        self.state = {"first_seen": None, "shown": {}, "last_shown": None, "streak": 0, "q16_done": False,
                      "muted": False, "completed": False, "customized_at": None, "reactions": 0,
                      "send": None}          # 보낼지 한 번 정한 답(True/False). 정하면 다시 묻지 않는다(사용자 결정 2026-12-12)
        self.tags = {}              # 사건 이름 → 일어난 시각(메모리에만)
        self.idle_s = None
        self.idle_at = None
        self.pending = None         # 지금 띄운(또는 띄우는 중인) 문항 {"id","qid","order","lang","created","shown_at"}
        self._awaiting = {}         # 승인 대기 중인 레코드(id → record, 메모리에만)
        self._load()
        if self.state["first_seen"] is None:
            self.state["first_seen"] = self.clock()
            self._save()

    # ---- 저장 ----
    def _load(self):
        try:
            data = json.loads((self.root / STATE).read_text())
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            for k in self.state:
                if k in data:
                    self.state[k] = data[k]
            if not isinstance(self.state["shown"], dict):
                self.state["shown"] = {}
            if self.state["send"] not in (None, True, False):
                self.state["send"] = None

    def _save(self):
        try:
            fsutil.atomic_write(self.root / STATE, json.dumps(self.state, ensure_ascii=False))
        except OSError:
            pass

    # ---- 센서·사건 ----
    def on_idle(self, seconds, now=None):
        now = self.clock() if now is None else now
        try:
            seconds = float(seconds)
        except (TypeError, ValueError):
            return
        if self.idle_s is not None and self.idle_at is not None and now - self.idle_at < STALE:
            before = self.idle_s + (now - self.idle_at)
            if before >= RETURN_FROM and seconds < TYPING_QUIET:
                self.tags["idle_return"] = now
        self.idle_s, self.idle_at = seconds, now

    def note(self, tag, now=None):
        """펫이 알려 준 사건(반응·돌아다니기 끝·표정·만짐·구석으로 옮김). 이름만 받고 내용은 받지 않는다."""
        now = self.clock() if now is None else now
        if tag not in HOST_TAGS:
            return
        self.tags[tag] = now
        if tag == "reaction":
            self.state["reactions"] = int(self.state.get("reactions") or 0) + 1
            self._save()

    def note_customized(self, now=None):
        now = self.clock() if now is None else now
        self.state["customized_at"] = now
        self.tags["customize"] = now
        self._save()

    def _tag(self, name, now):
        if name == "reaction3":
            return int(self.state.get("reactions") or 0) >= 3
        if name == "evening":
            return time_bucket(now) == "evening"
        if name == "idle15":
            idle = self._idle_now(now)
            return idle is not None and idle >= 15.0
        if name == "customize_stale":
            return now - (self.state.get("customized_at") or self.state["first_seen"]) >= 3 * 86400
        at = self.tags.get(name)
        return at is not None and now - at <= TAG_TTL.get(name, 30)

    def _idle_now(self, now):
        if self.idle_s is None or self.idle_at is None or now - self.idle_at > STALE:
            return None
        return self.idle_s + max(0.0, now - self.idle_at)

    # ---- 상태 ----
    def enabled(self):
        return not self.state["muted"] and not self.state["completed"]

    def reenable(self):
        """설정에서 사용자가 다시 켰다: 중지했던 것(연속 무시·빈도 응답)을 풀어 준다. 끝난 시퀀스는 되살리지 않는다."""
        self.state["muted"] = False
        self.state["streak"] = 0
        self.state["send"] = None   # 껐다 켜면 보낼지는 한 번 다시 묻는다
        self._save()

    def day_index(self, now):
        return int((now - self.state["first_seen"]) // 86400) + 1

    def days_since_install(self, now):
        return max(0, int((now - self.state["first_seen"]) // 86400))

    def suppressed(self, now, ctx=None):
        """띄우면 안 되는 순간인가. 모르면(입력 멈춤 신호 없음) 조용한지 확인하지 못했으니 그렇다고 본다."""
        ctx = ctx or {}
        if any(ctx.get(k) for k in ("secure", "dragging", "fullscreen", "capture", "focus", "typing")):
            return True
        idle = self._idle_now(now)
        return idle is None or idle < TYPING_QUIET or idle >= AWAY

    # ---- 언제·무엇을 ----
    def _pick(self, now):
        if not self.enabled():
            return None
        if self.state["streak"] >= 2:
            return None if self.state["q16_done"] else qc.FREQ
        day = self.day_index(now)
        shown = self.state["shown"]
        cands = []
        for i, q in enumerate(qc.QUESTIONS):
            if q["id"] == qc.FREQ or q["days"] is None:
                continue
            lo, hi = q["days"]
            if not (lo <= day <= hi or (q["id"] == qc.FINAL and day >= lo)):
                continue
            if now - shown.get(q["id"], -1e18) < REPEAT_BLOCK:
                continue
            need = q["need"]
            if need and not any(self._tag(t, now) for t in need) and not (q.get("last_day_any") and day == hi):
                continue
            cands.append((q.get("priority", 9), i, q["id"]))
        return min(cands)[2] if cands else None

    def tick(self, now=None, ctx=None, lang="en"):
        """띄울 때가 되면 호스트로 보낼 명령(`bq_show`)을 돌려준다. 아니면 None."""
        now = self.clock() if now is None else now
        self._expire(now)
        if self.pending or not self.enabled():
            return None
        last = self.state["last_shown"]
        if last is not None and (now - last < COOLDOWN or _day(last) == _day(now)):
            return None
        if self.suppressed(now, ctx):
            return None
        qid = self._pick(now)
        if qid is None:
            return None
        q = qc.BY_ID[qid]
        lang = "ko" if lang == "ko" else "en"
        order = [c["code"] for c in q["choices"]]
        self.rng.shuffle(order)
        by_code = {c["code"]: c for c in q["choices"]}
        pid = secrets.token_hex(6)
        self.pending = {"id": pid, "qid": qid, "order": order, "lang": lang, "created": now, "shown_at": None}
        ui = {k: v[lang] for k, v in qc.UI.items() if k in ("skip", "done", "close", "input_hint", "input_send",
                                                              "ask_send", "send_yes", "send_no")}
        return {"cmd": "bq_show", "id": pid, "kind": q["kind"], "text": q[lang],
                "choices": [{"code": c, "text": by_code[c][lang]} for c in order],
                "max_len": q.get("max_len", 0), "consent": bool(self.sender.available()), "ui": ui}

    def _expire(self, now):
        p = self.pending
        if not p:
            return
        if p["shown_at"] is None:
            if now - p["created"] > SHOW_ACK_WAIT:
                self.pending = None   # 호스트가 못 띄웠다. 하루 슬롯을 쓰지 않는다
        elif now - p["shown_at"] > PENDING_MAX:
            self.dismiss(p["id"], "timeout", PENDING_MAX * 1000, now=now)

    def confirm_shown(self, pid, now=None):
        """호스트가 실제로 띄웠다고 알렸다. 이때부터 하루 슬롯과 30일 재노출 금지가 시작된다."""
        now = self.clock() if now is None else now
        p = self.pending
        if not p or p["id"] != pid or p["shown_at"] is not None:
            return False
        p["shown_at"] = now
        self.state["shown"][p["qid"]] = now
        self.state["last_shown"] = now
        self._save()
        return True

    # ---- 답·닫기 ----
    def _record(self, p, code, text, latency_ms, mode, wander, now):
        q = qc.BY_ID[p["qid"]]
        dismissed = code is None
        free = None
        if not dismissed and code == qc.TEXT_CODE:
            free = mask_free_text(text, q.get("max_len", 40))
            if free is None:
                code = qc.TEXT_SKIP        # 비밀값이라 버렸거나 빈 글: 답한 척하지 않고 건너뛴 것으로 남긴다
        return validate_record({
            "schema_version": qc.SCHEMA_VERSION, "question_id": p["qid"], "choice_code": code,
            "choice_order": list(p["order"]), "latency_ms": clamp_latency(latency_ms), "dismissed": dismissed,
            "free_text": free,
            "context": {"edition": "mini", "days_since_install": self.days_since_install(now),
                        "display_mode": mode if mode in MODES else "desktop", "wander_enabled": bool(wander),
                        "customized_ever": self.state.get("customized_at") is not None,
                        "time_bucket": time_bucket(now)}})

    def _store(self, rec):
        validate_record(rec)
        fsutil.ensure_dir(self.root)
        path = self.root / FILE
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            os.fchmod(fd, 0o600)
            os.write(fd, (json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
        finally:
            os.close(fd)

    def _finish(self, p, rec, now):
        self._store(rec)
        self.pending = None
        if p["qid"] == qc.FREQ:
            self.state["q16_done"] = True
        if p["qid"] == qc.FINAL:
            self.state["completed"] = True
        self._save()

    def answer(self, pid, code, text=None, latency_ms=0, mode="desktop", wander=False, now=None):
        """탭 한 번 또는 한 줄 입력. 반환: (레코드, 승인 질문을 띄울지) 또는 None(모르는 줄·이상한 값은 버린다).
        보낼지는 처음 한 번만 묻는다. 이미 '보내기'로 정했으면 묻지 않고 auto_send()가 참이다."""
        now = self.clock() if now is None else now
        p = self.pending
        if not p or p["id"] != pid or p["shown_at"] is None:
            return None
        if code not in qc.codes(p["qid"]):
            return None
        try:
            rec = self._record(p, code, text, latency_ms, mode, wander, now)
        except ValueError:
            return None
        self.state["streak"] = 0
        if p["qid"] == qc.FREQ and rec["choice_code"] == qc.MUTE_CODE:
            self.state["muted"] = True
        self._finish(p, rec, now)
        ok = bool(self.sender.available()) and self.state["send"] is not False
        if ok:
            self._awaiting[pid] = rec
        return rec, ok and self.state["send"] is None

    def auto_send(self):
        """전에 '보내기'로 정했다: 방금 답한 줄을 묻지 않고 consent(pid, True)로 보내도 된다."""
        return self.state["send"] is True and bool(self.sender.available())

    def dismiss(self, pid, reason="closed", latency_ms=0, mode="desktop", wander=False, now=None):
        """닫거나 무시했다. 조용히 사라지고 dismissed로 남긴다. 1초 안에 닫았거나 무시했으면 연속 횟수가 는다."""
        now = self.clock() if now is None else now
        p = self.pending
        if not p or p["id"] != pid:
            return None
        try:
            rec = self._record(p, None, None, latency_ms, mode, wander, now)
        except ValueError:
            self.pending = None
            return None
        if reason == "timeout" or clamp_latency(latency_ms) < QUICK_CLOSE_MS:
            self.state["streak"] = int(self.state.get("streak") or 0) + 1
        self._finish(p, rec, now)   # Q16을 닫아도 다시 묻지 않는다(q16_done)
        return rec

    def consent(self, pid, send):
        """사용자가 보내도 된다고 정했을 때만 보낸다. 반환: 실제로 보냈는지.
        승인 줄의 답(보내기/내 Mac에만)은 기억해서 다음부터 다시 묻지 않는다."""
        rec = self._awaiting.pop(pid, None)
        if rec is not None and self.state["send"] is None:
            self.state["send"] = bool(send)
            self._save()
        if rec is None or not send or not self.sender.available():
            return False
        try:
            validate_record(rec)
            return bool(self.sender.send(json.loads(json.dumps(rec))))
        except Exception:
            return False

    # ---- 보기·지우기 ----
    def answers_text(self, lang="ko"):
        """'내 답 보기'에 보여 줄 글. 코드 대신 질문과 고른 답을 읽게 한다. 저장 형식은 바꾸지 않는다."""
        ko = lang == "ko"
        out = []
        for rec in self.records()[-60:]:
            try:
                q = qc.BY_ID[rec["question_id"]]
                day = int(rec["context"]["days_since_install"]) + 1
                if rec["dismissed"]:
                    answer = "답하지 않고 닫았어요" if ko else "Closed without answering"
                elif rec["free_text"]:
                    answer = f"“{rec['free_text']}”"
                elif rec["choice_code"] == qc.TEXT_SKIP:
                    answer = qc.UI["skip"][lang]
                else:
                    answer = next(c[lang] for c in q["choices"] if c["code"] == rec["choice_code"])
            except (KeyError, TypeError, ValueError, StopIteration):
                continue   # 모르는 문항·손상된 줄은 건너뛴다(전체는 내보내기에 그대로 남는다)
            head = ("설치한 날" if day == 1 else f"설치 {day}일째") if ko else f"Day {day}"
            out.append(f"{head}\n{q[lang]}\n→ {answer}")
        return "\n\n".join(out)

    def records(self):
        out = []
        try:
            lines = (self.root / FILE).read_text(encoding="utf-8").splitlines()
        except OSError:
            return out
        for line in lines:
            try:
                out.append(validate_record(json.loads(line)))
            except (ValueError, TypeError):
                continue
        return out

    def erase(self):
        """저장된 답을 모두 지운다. 언제 물었는지(상태)는 남겨서 같은 문항을 다시 묻지 않는다."""
        self._awaiting.clear()
        try:
            (self.root / FILE).unlink()
        except FileNotFoundError:
            pass
        return True
