"""상태창 메모장의 파일. 메모 한 장(~/.ro/notes.md)과 되돌리기용 지난 글(~/.ro/notes.past/)만 다룬다.

지키는 것(2026-12-16 감사): 못 읽으면 쓰지 않는다 · 다른 앱이 고친 글을 덮어쓰지 않고 합친다 · 크게 지우기 전의 글을 남긴다.
글은 이 Mac 안에만 있고(0600), 로그·학습·외부 전송에 쓰지 않는다."""
import difflib
import hashlib
import os
import stat
import threading
import time
from collections import OrderedDict
from pathlib import Path

from . import fsutil

NAME = "notes.md"
PAST = "notes.past"
MAX = 200_000          # 글자 수 상한. 넘는 파일은 잘라 읽지 않고 열지 않는다(잘린 채 저장하면 뒤가 사라진다)
BODY_MAX = 2_097_152   # /api/notes 요청 본문 상한. base까지 두 벌이 아니라 글 한 벌이다
PAST_KEEP = 12         # 지난 글은 열두 장, 이레까지
PAST_DAYS = 7
PAST_EVERY = 600       # 이어 쓰는 동안에는 10분에 한 장
_lock = threading.Lock()
_seen = OrderedDict()  # 판 번호 → 글. 합칠 때의 기준(최근 것만)


class Unreadable(Exception):
    """why: "link" | "read" | "long" """


def rev(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _path(home):
    return Path(home).expanduser() / NAME


def secure(home):
    """다른 앱이 메모를 고치면 권한이 0644로 느슨해진다. 메모 파일만 조용히 0600으로 되돌린다.
    두면 감사가 '권한 과다'를 알려 ro가 이유도 모른 채 계속 떤다(2026-12-16). 링크와 남의 파일은 건드리지 않는다."""
    try:
        fd = os.open(_path(home), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return
    try:
        st = os.fstat(fd)
        if stat.S_ISREG(st.st_mode) and st.st_uid == os.getuid() and st.st_mode & 0o077:
            os.fchmod(fd, 0o600)
    except OSError:
        pass
    finally:
        os.close(fd)


def _read(path):
    if path.is_symlink():
        raise Unreadable("link")
    try:
        text = path.read_text(encoding="utf-8") if path.exists() else ""
    except (OSError, UnicodeDecodeError) as exc:
        raise Unreadable("read") from exc
    if len(text) > MAX:
        raise Unreadable("long")
    return text


def _remember(text):
    _seen[rev(text)] = text
    _seen.move_to_end(rev(text))
    while len(_seen) > 8:
        _seen.popitem(last=False)


def past(home):
    """지난 글, 오래된 것부터. 읽지 못하는 것은 건너뛴다."""
    folder = Path(home).expanduser() / PAST
    out = []
    if folder.is_symlink() or not folder.is_dir():
        return out
    for p in sorted(folder.glob("*.md")):
        try:
            if not p.is_symlink() and time.time() - p.stat().st_mtime < PAST_DAYS * 86400:
                out.append(_read(p))
        except (OSError, Unreadable):
            continue
    return out[-PAST_KEEP:]


def _keep(home, old, new):
    """크게 지우기 전이거나 마지막 사본이 오래됐으면 지난 글을 남긴다."""
    if not old.strip():
        return
    folder = Path(home).expanduser() / PAST
    if folder.is_symlink():
        return
    files = sorted(folder.glob("*.md")) if folder.is_dir() else []
    last = files[-1] if files else None
    shrunk = len(old.strip()) >= 10 and len(new.strip()) < len(old.strip()) * 0.6
    if not shrunk and last and time.time() - last.stat().st_mtime < PAST_EVERY:
        return
    if not (last and last.read_text(encoding="utf-8", errors="replace") == old):
        fsutil.atomic_write(folder / f"{time.time_ns():020d}.md", old)
        files = sorted(folder.glob("*.md"))
    for p in files:
        if p in files[:-PAST_KEEP] or time.time() - p.stat().st_mtime > PAST_DAYS * 86400:
            p.unlink(missing_ok=True)


def merge(base, mine, theirs):
    """같은 글(base)에서 갈라진 두 글을 줄 단위로 합친다. 같은 자리를 서로 다르게 고쳤으면 둘 다 남긴다."""
    b, m, t = (x.splitlines() for x in (base, mine, theirs))
    ops = lambda other: [(i1, i2, other[j1:j2]) for tag, i1, i2, j1, j2
                         in difflib.SequenceMatcher(None, b, other, autojunk=False).get_opcodes() if tag != "equal"]
    left, right, out, at = ops(m), ops(t), [], 0
    while left or right:
        start = min(x[0][0] for x in (left, right) if x)
        end, sides = start, ([], [])
        grew = True
        while grew:   # 겹치거나 맞닿은 고침은 한 덩어리로
            grew = False
            for side, took in ((left, sides[0]), (right, sides[1])):
                while side and side[0][0] <= end:
                    took.append(side.pop(0))
                    end = max(end, took[-1][1])
                    grew = True
        out += b[at:start]
        made = []
        for took in sides:
            lines, pos = [], start
            for i1, i2, new in took:
                lines += b[pos:i1] + new
                pos = i2
            made.append(lines + b[pos:end] if took else None)
        theirs_part, mine_part = made[1], made[0]
        if theirs_part is None or mine_part == theirs_part:
            out += mine_part
        elif mine_part is None:
            out += theirs_part
        else:
            out += theirs_part + ([""] if theirs_part and mine_part else []) + mine_part
        at = end
    out += b[at:]
    return "\n".join(out) + ("\n" if out else "")


def read(home, known=None):
    """글과 판 번호. known이 지금 판과 같으면 글은 빼고 same만."""
    with _lock:
        text = _read(_path(home))
        _remember(text)
        if known and known == rev(text):
            return {"same": True, "rev": known}
        return {"text": text, "rev": rev(text), "past": past(home)}


def write(home, text, base=None):
    """저장. base(내가 읽은 판)와 지금 파일이 다르면 합쳐서 저장하고, 합친 글을 돌려준다."""
    path = _path(home)
    with _lock, fsutil.locked(path.with_name(NAME + ".lock")):
        now = _read(path)
        merged = text
        if base and base != rev(now) and now != text:
            merged = merge(_seen.get(base, ""), text, now) if base in _seen else merge("", text, now)
            if len(merged) > MAX:
                raise Unreadable("long")
        if merged != now:
            _keep(home, now, merged)
            fsutil.atomic_write(path, merged, sync=True)
        _remember(merged)
        if merged == text:
            return {"rev": rev(merged)}
        _remember(text)   # 창이 합친 글을 아직 못 보여 줬으면(그새 더 쳤으면) 이 판을 기준으로 다음에 다시 합친다
        return {"rev": rev(merged), "text": merged, "was": rev(text)}
