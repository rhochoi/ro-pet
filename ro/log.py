"""Log 단계: append-only JSONL 이벤트 기록 + 일일 요약.

비밀값은 저장 전에 마스킹한다(키 이름·값 패턴 기준).
"""
import datetime
import json
import os
import re
import secrets
import time
from collections import Counter
from pathlib import Path

from . import fsutil

LOG_DIR = "~/.ro/log"
_DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_CTRL_RE = re.compile(r"[\r\n\x00-\x1f\x7f]+")


def _valid_day(value):
    s = str(value).strip()
    if not _DAY_RE.match(s):
        raise ValueError(f"날짜는 YYYY-MM-DD 형식이어야 합니다: {value}")
    try:
        datetime.date.fromisoformat(s)
    except ValueError:
        raise ValueError(f"올바른 날짜가 아닙니다: {value}") from None
    return s


# 파일 이름에 든 제어 문자(줄바꿈·ESC)와 글자 방향 바꾸기(RTL 덮어쓰기)는 터미널에서 명령처럼 작동하거나 이름을 속인다(원칙 4)
_UNPRINTABLE = re.compile(r"[\x00-\x1f\x7f-\x9f\u200e\u200f\u202a-\u202e\u2066-\u2069]")


def printable(text):
    """화면에 낼 이름: 작동하는 글자는 � 로 바꿔 보이기만 한다(파일은 그대로)."""
    return _UNPRINTABLE.sub("\ufffd", str(text))


def _single_line(text):
    return _CTRL_RE.sub(" ", str(text)).strip()
SECRET_KEY = re.compile(r"pass(word)?|secret|token|api[_-]?key|credential|private[_-]?key", re.I)
SECRET_VALUE = re.compile(
    r"(sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}"
    r"|AIza[0-9A-Za-z_-]{30,}|xox[abp]-[A-Za-z0-9-]{10,}|[sr]k_(?:live|test)_[A-Za-z0-9]{10,}"
    r"|glpat-[A-Za-z0-9_-]{16,}|\bhf_[A-Za-z0-9]{20,}|\bnpm_[A-Za-z0-9]{30,}|\bya29\.[A-Za-z0-9_-]{20,}|\bASIA[0-9A-Z]{16}"
    r"|GOCSPX-[A-Za-z0-9_-]{20,}|xox[er][.-][A-Za-z0-9-]{10,}|xapp-[A-Za-z0-9-]{10,}|\bSG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}"
    r"|\bwhsec_[A-Za-z0-9+/]{16,}={0,2}|shp(?:at|ca|pa|ss)_[A-Fa-f0-9]{24,}|\bdop_v1_[a-f0-9]{32,}|hooks\.slack\.com/services/[A-Za-z0-9/]{20,}"
    r"|\b\d{6,12}:AA[A-Za-z0-9_-]{30,}|\bRO1\.[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{40,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]+)"  # JWT
)
MASK = "[REDACTED]"
# 자유 문장 속 비밀: "password=..." "token: ..." "Bearer ..." (키 이름은 남기고 값만 가린다)
# 값이 따옴표로 묶이면 따옴표 안 전체(공백 포함)를 가린다. 환경변수 이름(DB_PASSWORD·OPENAI_API_KEY·
# AWS_SECRET_ACCESS_KEY·PGPASSWORD)도 잡되, token_count·tokens처럼 뒤에 다른 말이 붙은 이름은 그대로 둔다.
SECRET_ASSIGN = re.compile(
    r"(?<![A-Za-z0-9_-])((?:[A-Za-z0-9]+[_-])*(?:PG)?(?:pass(?:word|wd)?|secret|token|api[_-]?key|authorization)"
    r"(?:[_-]?(?:access[_-]?)?key)?)((?:\\?[\"'])?\s*[:=]\s*)(?![\"']?\[REDACTED\])"   # JSON의 "password": "…"처럼 이름이 따옴표로 닫힌 것도
    r"(\"[^\"]*\"|'[^']*'|[^\s&]+)", re.I)   # 따옴표 없는 값은 & 앞까지(URL의 다음 매개변수는 남긴다)
# "비밀번호는 hunter2"처럼 조사로 이어진 값: 숫자·기호가 섞인 낱말만 비밀로 본다("비밀번호는 어떻게"는 그대로)
SECRET_KO = re.compile(
    r"(비밀\s*번호|비번|패스워드|암호|토큰)(\s*[:=]\s*|\s*(?:은|는|이|가)\s+(?=\"|'|\S*[0-9!@#$%^&*_-])|\s+(?=[A-Za-z0-9!@#$%^&*_-]*[0-9!@#$%^&*][A-Za-z0-9!@#$%^&*_-]*))"
    r"(?!\[REDACTED\])(\"[^\"]*\"|'[^']*'|\S+)")
BEARER = re.compile(r"\bBearer\s+(?!\[REDACTED\])[A-Za-z0-9._~+/-]+=*", re.I)
# Authorization 헤더의 Basic 값은 아이디:비밀번호를 그대로 담는다. "Basic information" 같은 말은 남기려고 머리글 이름이 있을 때만
BASIC = re.compile(r"(authorization(?:\\?[\"'])?\s*[:=]\s*(?:\\?[\"'])?Basic\s+)(?!\[REDACTED\])[A-Za-z0-9+/_-]+={0,2}", re.I)
# 여러 줄 키 블록은 머리만이 아니라 본문까지 통째로 가린다(END가 잘려 없으면 끝까지)
PEM_BLOCK = re.compile(r"-----BEGIN [A-Z0-9 ]*(?:PRIVATE KEY|CERTIFICATE|PGP PRIVATE KEY BLOCK)-----"
                       r"[\s\S]*?(?:-----END [A-Z0-9 ]*-----|\Z)")
# "password is hunter2"처럼 말로 이어진 값도 숫자·기호가 섞인 낱말만("token is valid"는 그대로)
SECRET_EN = re.compile(r"(?<![A-Za-z0-9_-])(pass(?:word|wd|phrase|code)|api\s?key|secret|token)(\s+(?:is|was)\s+)(?!\[REDACTED\])"
                       r"(\"[^\"]*\"|'[^']*'|(?=\S*[0-9!@#$%^&*_])\S+)", re.I)
# curl -u 아이디:비밀번호, 연결 문자열의 AccountKey=…(앞에 다른 이름이 붙어도 값은 길다)
CURL_USER = re.compile(r"(\bcurl\b[^\n;|]*?\s(?:-u|--user)[ =]?)([\"']?)[^\s:\"'\[]+:[^\s\"']+\2")
ACCOUNT_KEY = re.compile(r"\b((?:Account|Shared\s?Access)\s?Key(?:Name)?\s*=\s*)[A-Za-z0-9+/=_-]{16,}", re.I)
# https://user:pass@host 의 아이디·비밀번호
URL_USERINFO = re.compile(r"\b([a-z][a-z0-9+.-]*://)[^/\s@]+@", re.I)


def redact(obj):
    if isinstance(obj, dict):
        return {k: MASK if SECRET_KEY.search(str(k)) else redact(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    if isinstance(obj, str):
        obj = PEM_BLOCK.sub(MASK, obj)
        obj = URL_USERINFO.sub(lambda m: m[1] + MASK + "@", obj)
        obj = SECRET_VALUE.sub(MASK, obj)
        obj = BEARER.sub("Bearer " + MASK, obj)
        obj = BASIC.sub(lambda m: m[1] + MASK, obj)
        obj = SECRET_ASSIGN.sub(lambda m: m[1] + m[2] + MASK, obj)
        obj = SECRET_EN.sub(lambda m: m[1] + m[2] + MASK, obj)
        obj = CURL_USER.sub(lambda m: m[1] + MASK, obj)
        obj = ACCOUNT_KEY.sub(lambda m: m[1] + MASK, obj)
        return SECRET_KO.sub(lambda m: m[1] + m[2] + MASK, obj)
    return obj


# 원칙 2의 금융·신원 식별정보. 이름·경로 검사에 쓰는 redact와 달리 사람이 쓴 글에만 건다(파일 이름의 긴 숫자를 막지 않게)
_B, _E = r"(?<![A-Za-z0-9_-])", r"(?![A-Za-z0-9_-])"
IDENTITY = (
    (re.compile(_B + r"\d{6}\s*-\s*[1-8]\d{6}" + _E), "[주민번호]"),
    (re.compile(_B + r"\d{4}[ -]\d{4}[ -]\d{4}[ -]\d{1,4}" + _E), "[카드번호]"),
    # 번호만으로는 알 수 없어 앞말이 있을 때만: 계좌·여권·면허
    (re.compile(r"(?<=계좌)(?:\s*번호)?[\s:=은는]*\d[\d-]{8,18}\d"), " [계좌번호]"),
    (re.compile(r"(?<=여권)(?:\s*번호)?[\s:=은는]*[A-Z]{1,2}\d{7,8}" + _E), " [여권번호]"),
    (re.compile(r"(?<=면허)(?:증)?(?:\s*번호)?[\s:=은는]*\d{2}-\d{2}-\d{6}-\d{2}"), " [면허번호]"),
)
_DIGITS = re.compile(_B + r"\d{13,19}" + _E)


def _card(m):
    """구분 기호 없는 카드번호: 길이만으로는 주문번호와 구별되지 않아 검증 숫자(Luhn)와 카드사 앞자리까지 맞을 때만 가린다."""
    s = m[0]
    total = sum(d if i % 2 == 0 else (d * 2 - 9 if d > 4 else d * 2) for i, d in enumerate(map(int, reversed(s))))
    return "[카드번호]" if total % 10 == 0 and s[0] in "3456" and len(s) in (14, 15, 16, 19) else s


def redact_identity(obj):
    if isinstance(obj, dict):
        return {k: redact_identity(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact_identity(v) for v in obj]
    if isinstance(obj, str):
        for pat, mask in IDENTITY:
            obj = pat.sub(mask, obj)
        return _DIGITS.sub(_card, obj)
    return obj


def _resolve_dir(log_dir):
    ro_home = os.environ.get("RO_HOME")
    if log_dir == LOG_DIR and ro_home:
        cand = Path(ro_home).expanduser()
        try:
            if cand.resolve().is_relative_to(Path.home().resolve()):
                return cand / "log"
        except OSError:
            pass
    return Path(log_dir).expanduser()


def _file(day, log_dir):
    return _resolve_dir(log_dir) / f"{day}.jsonl"


def append(kind, summary, data=None, engine=None, log_dir=LOG_DIR, at=None):
    """이벤트 한 줄 추가. at(epoch 초)을 주면 그 시각의 이벤트로 기록한다(수집기용). 반환: 기록된 이벤트."""
    kind = _single_line(kind)
    summary = _single_line(summary)
    if not kind or not summary:
        raise ValueError("종류(kind)와 요약(summary)은 비워 둘 수 없습니다.")
    now = at if at is not None else time.time()
    event = redact({
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(now)),
        "id": secrets.token_hex(6),  # 같은 초·같은 요약의 다른 기록도 따로 가리킬 수 있게
        "kind": kind, "engine": engine, "summary": redact_identity(summary), "data": redact_identity(data or {}),
    })
    path = _file(time.strftime("%Y-%m-%d", time.localtime(now)), log_dir)
    fsutil.ensure_dir(path.parent)
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")
    return event


def read(day, log_dir=LOG_DIR):
    path = _file(day, log_dir)
    if not path.exists():
        return []
    events = []
    # 깨진 바이트는 대체 문자로 읽는다: 그 줄은 아래에서 JSON 오류로 빠지고, 나머지 줄은 그대로 읽힌다
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue  # 손상된 줄은 건너뛴다(기록은 수정하지 않음)
        # JSON이지만 이벤트가 아닌 줄(숫자·빠진 항목)도 손상 줄이다. 한 줄 때문에 요약·펫이 멈추지 않게 건너뛴다
        if isinstance(e, dict) and all(isinstance(e.get(k), str) for k in ("ts", "kind", "summary")):
            events.append(e)
    return events


def summarize(day, log_dir=LOG_DIR):
    day = _valid_day(day)
    events = read(day, log_dir)
    if not events:
        return f"{day}: 기록 없음"
    kinds = Counter(e["kind"] for e in events)
    engines = Counter(e["engine"] for e in events if e.get("engine"))
    lines = [f"# {day} — 이벤트 {len(events)}개",
             "종류: " + ", ".join(f"{k} {n}" for k, n in kinds.most_common())]
    if engines:
        lines.append("엔진: " + ", ".join(f"{k} {n}" for k, n in engines.most_common()))
    lines.append("")
    lines += [f"- {e['ts'][11:19]} [{e['kind']}] {e['summary']}" for e in events[-10:]]
    if len(events) > 10:
        lines.append(f"(앞의 {len(events) - 10}개는 생략 — 전체: ro log tail -n {len(events)} --date {day})")
    return "\n".join(lines)


def read_all(log_dir=LOG_DIR):
    events = []
    for path in sorted(_resolve_dir(log_dir).glob("*.jsonl")):
        events += read(path.stem, log_dir)
    return events


def delete(before=None, log_dir=LOG_DIR, home=None):
    """기록 삭제(사용자 요청 전용). before(YYYY-MM-DD)를 주면 그 날짜 이전만, 없으면 전부. 삭제한 파일 수 반환.
    기록에서 만들어진 것도 함께 지운다: 같은 날짜의 일간 통계, 기록에서 나온 학습 후보(승인 대기),
    전부 지울 때는 직전 질문·답변(ask -c)."""
    if before is not None:
        before = _valid_day(before)
    resolved = _resolve_dir(log_dir)
    n = 0
    for path in resolved.glob("*.jsonl"):
        if before is None or (_DAY_RE.match(path.stem) and path.stem < before):
            path.unlink()
            n += 1
    if home:
        h = Path(home).expanduser()
    elif resolved.name == "log":  # ~/.ro/log → ~/.ro. 다른 폴더를 넘기면 위쪽을 건드리지 않는다
        h = resolved.parent
    else:
        return n
    for path in (h / "stats").glob("*.json"):
        if before is None or (_DAY_RE.match(path.stem) and path.stem < before):
            path.unlink(missing_ok=True)
    pending = h / "pending.json"
    if pending.exists():  # 남은 기록으로 다음 propose/distill 때 다시 계산된다
        pending.unlink()
    if before is None:
        (h / "last_ask.json").unlink(missing_ok=True)
    return n
