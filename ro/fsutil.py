"""ro 데이터 파일 공통 입출력: 비공개 권한(0700/0600) + 원자적 쓰기 + 프로세스 간 잠금."""
import contextlib
import fcntl
import functools
import os
import tempfile
from pathlib import Path


@contextlib.contextmanager
def locked(lock_path):
    """lock_path에 배타 잠금(flock)을 건다. 같은 파일을 읽고-바꾸고-쓰는 프로세스들(펫·CLI)을 줄 세운다."""
    lock_path = Path(lock_path).expanduser()
    ensure_dir(lock_path.parent)
    fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def ensure_dir(path):
    path = Path(path).expanduser()
    for d in reversed([path, *path.parents]):  # 새로 만드는 디렉터리는 모두 0700
        if not d.exists():
            d.mkdir(mode=0o700, exist_ok=True)   # 다른 프로세스가 그사이 만들었어도 된다
    return path


def atomic_write(path, text, sync=False):
    """sync=True면 바꿔 끼우기 전에 디스크까지 내려쓴다(Mac이 갑자기 꺼져도 빈 파일이 남지 않게)."""
    path = Path(path).expanduser()
    ensure_dir(path.parent)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            if sync:
                f.flush()
                os.fsync(f.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def linked(path, folders=None):
    """경로 요소 중 심볼릭 링크가 있는가. 홈 폴더와 그 위쪽(/tmp→/private/tmp 같은 시스템 링크)은 사용자가
    고른 자리라 보지 않고, 홈 아래 요소만 본다(RO-AUD-101: 홈 위쪽 링크 때문에 찾기가 모든 파일을 버렸다).
    folders(dict)를 주면 부모 폴더의 결과를 거기에 기억한다. 경로 자신은 언제나 새로 본다."""
    # 파일마다 부르는 검사라 Path 객체 대신 문자열로 부모를 따라간다(Path.parents와 같은 순서·같은 요소).
    s = str(Path(path))
    trusted = _trusted(str(Path.home()))
    if s not in trusted and os.path.islink(s):
        return True
    q = os.path.dirname(s)
    while q:
        if q not in trusted:
            if folders is None:
                hit = os.path.islink(q)
            elif (hit := folders.get(q)) is None:
                hit = folders[q] = os.path.islink(q)
            if hit:
                return True
        parent = os.path.dirname(q)
        if parent == q:
            break
        q = parent
    return False


@functools.lru_cache(maxsize=8)
def _trusted(home):
    return frozenset({home, *map(str, Path(home).parents)})


def within(path, roots):
    """Path.is_relative_to와 같은 판단을 문자열로 한다. path는 정규화된 절대 경로여야 한다."""
    s = str(path)
    for root in roots:
        r = str(Path(root))
        if s == r or s.startswith(r if r.endswith(os.sep) else r + os.sep):
            return True
    return False
