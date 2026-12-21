"""산 코스튬 받기. ro 안에서 외부로 연락하는 **유일한** 파일이다.

보내는 것 두 가지뿐이다.
  1) 이 Mac의 무작위 설치 토큰 하나(본문, POST). 파일·경로·이메일·기록은 보내지 않는다. 코스튬 키(/costumes)를 받을 때 쓴다.
  2) 사용자가 "이 답만 보내기"를 누른 말풍선 질문 답 한 건(`send_survey`). bubbleq.validate_record의 화이트리스트 레코드이고
     설치 토큰·IP·기기 식별값은 싣지 않는다. 누르기 전에는 아무것도 나가지 않는다.
받는 것: 서명된 코스튬 키. 받은 키는 ro/license.py가 서명과 이 Mac 것인지를 검사한 뒤에만 저장한다.
연락하는 때: 옷장에서 구매를 누른 뒤 2시간 동안만(구매 대기) 15초마다 확인한다. 한 번 사면 끝나지 않으므로 그 뒤엔 연락하지 않는다.
harden.network_offenders는 이 파일만 허용하고, 발급기 주소 한 곳만 쓰는지 따로 검사한다.
"""
import hashlib
import json
import math
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import config, license
from .fsutil import atomic_write

# 발급기(issuer/worker.js) 주소. 비어 있으면 연락하지 않는다.
ISSUER = "https://license.getropet.com"
PENDING_SECONDS = 2 * 3600     # 결제를 시작하고 이만큼은 짧게 확인한다
PENDING_EVERY = 15             # 구매 대기 중 확인 간격(초)


def _issuer():
    """빌드·시험에서 주소를 바꿀 수 있지만 암호화되지 않은 주소로는 설치 ID를 보내지 않는다."""
    other = os.environ.get("RO_LICENSE_ISSUER") or ""
    return (other if other.startswith("https" + "://") else ISSUER).rstrip("/")


def _home(home=None):
    return Path(home or config.HOME).expanduser()


def token(home=None):
    """이 Mac의 설치 토큰. 없거나 다른 Mac에서 복사돼 온 것이면 새로 만든다."""
    return license.make_token(home)


def install_hash(home=None):
    return hashlib.sha256(token(home).encode()).hexdigest()


def _post(url, body, timeout):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "ro"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(4096)
    except urllib.error.HTTPError as e:
        return e.code, b""
    except (OSError, ValueError):
        return None, b""


def send_survey(record, timeout=10, post=_post):
    """사용자가 승인한 말풍선 질문 답 한 건을 발급기의 /survey로 보낸다. 반환: 받았으면 True. 설치 토큰은 싣지 않는다."""
    if not _issuer():
        return False
    status, _ = post(f"{_issuer()}/survey", record, timeout)
    return status == 200


# ---- 코스튬 세트(1회 결제). 구매 대기 중에만 연락한다 ----
COSTUME_SETS = ("winter",)


def costume_buy_url(set_name, home=None, now=None):
    """코스튬 결제 시작 주소. 설치 토큰의 해시만 싣는다. 구매 대기를 기록해 잠시 짧게 확인하게 한다."""
    if set_name not in COSTUME_SETS:
        raise ValueError("set")
    if not _issuer():
        return None
    atomic_write(_home(home) / "costume-pending", str(int(now if now is not None else time.time())) + "\n")
    return f"{_issuer()}/buy?plan={set_name}&i={install_hash(home)}"


def costume_pending(home=None, now=None):
    try:
        started = int((_home(home) / "costume-pending").read_text().strip())
    except (OSError, ValueError):
        return False
    return 0 <= (now if now is not None else time.time()) - started < PENDING_SECONDS


def fetch_costumes(home=None, timeout=10, post=_post):
    """발급기에서 이 Mac이 산 코스튬 키들을 받는다. 없거나 연락이 안 되면 빈 목록."""
    if not _issuer():
        return []
    status, raw = post(f"{_issuer()}/costumes", {"install": token(home)}, timeout)
    if status != 200:
        return []
    try:
        keys = json.loads(raw).get("keys")
    except (ValueError, AttributeError):
        return []
    return [k for k in keys if isinstance(k, str)][:16] if isinstance(keys, list) else []


def costume_due(home=None, now=None):
    """코스튬 구매 대기 중이고 마지막 확인에서 PENDING_EVERY가 지났으면 연락할 때다."""
    if not _issuer():
        return False
    now = time.time() if now is None else now
    if not costume_pending(home, now):
        return False
    try:
        last = float((_home(home) / "costume-checked").read_text().strip())
    except (OSError, ValueError):
        last = 0.0
    since = now - last if math.isfinite(last) and last <= now else math.inf
    return since >= PENDING_EVERY


def costume_sync(home=None, now=None, fetch=fetch_costumes):
    """한 번 받아 와 이 Mac의 유효한 코스튬 키를 저장한다. 하나라도 새로 저장하면 구매 대기를 끝낸다. 반환: 새로 저장했으면 True."""
    now = time.time() if now is None else now
    atomic_write(_home(home) / "costume-checked", f"{now}\n")
    added = False
    for key in fetch(home):
        try:
            added = license.save_costume(key, home, now) or added
        except license.LicenseError:
            continue
    if added:
        try:
            (_home(home) / "costume-pending").unlink()
        except FileNotFoundError:
            pass
    return added
