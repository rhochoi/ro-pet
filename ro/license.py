"""산 코스튬의 오프라인 서명 검사. 네트워크를 쓰지 않는다.

키 형식: RO1.<payload>.<signature>  (둘 다 base64url, 패딩 없음)
  payload = JSON {"v":1, "kid":공개 키 ID, "id":주문 ID, "plan":"costume-<세트>", "iat":발급 시각, "exp":만료 시각(유닉스 초),
                  "i":산 Mac의 설치 토큰 SHA-256}
  signature = Ed25519(_DOMAIN + payload 바이트)

이 검사는 정직한 사용자용 잠금이다. 앱에 소스가 들어 있어 고치면 우회할 수 있다(기획서 '위험').
"""
import base64
import binascii
import ctypes
import hashlib
import json
import secrets
import time
from pathlib import Path

from . import _ed25519, config
from .fsutil import atomic_write

PREFIX = "RO1"
_DOMAIN = b"ro-license-v1\n"
MAX_KEY_LEN = 2048
MAX_EXP = 253402300799   # 9999-12-31. 이보다 크면 날짜로 바꿀 수 없다

# 운영 공개 키(kid → 32바이트 공개 키 hex). 짝인 개인 키는 발급하는 쪽에만 있다(저장소·로그 금지, 원칙 2).
# 키를 바꿀 땐 새 kid를 더하고 옛 kid는 그 키들이 다 만료될 때까지 남긴다. 키 만들기: scripts/license-tool.py keygen
PUBLIC_KEYS = {
    "ro1": "f8e63001120039f03be632d6d634b72a6a58eb62134338b408cc252ae360053f",  # 운영 1번 키(2026-11-20 생성, 시드는 발급자만)
}


# 코스튬 세트(1회 결제, 만료 없음): 키의 plan → 세트 이름
COSTUME_PLANS = {"costume-winter": "winter"}


class LicenseError(ValueError):
    pass


def _b64d(s):
    try:
        return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
    except (binascii.Error, ValueError):
        raise LicenseError("코스튬 정보가 깨졌어요(형식).") from None


def _b64e(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def encode(payload, seed):
    """발급 도구·테스트용: payload(dict)에 서명해 키 문자열을 만든다."""
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    return f"{PREFIX}.{_b64e(body)}.{_b64e(_ed25519.sign(seed, _DOMAIN + body))}"


def parse(key, now=None, keys=None, plans=tuple(COSTUME_PLANS)):
    """키를 검사해 payload(dict)를 돌려준다. 문제가 있으면 LicenseError. 어느 Mac 것인지는 verify_costume이 본다."""
    keys = PUBLIC_KEYS if keys is None else keys
    key = (key or "").strip()
    if not key:
        raise LicenseError("코스튬 정보가 비어 있어요.")
    if len(key) > MAX_KEY_LEN:
        raise LicenseError("코스튬 정보가 깨졌어요(길이).")
    parts = key.split(".")
    if len(parts) != 3 or parts[0] != PREFIX:
        raise LicenseError("코스튬 정보가 깨졌어요(종류).")
    body, sig = _b64d(parts[1]), _b64d(parts[2])
    try:
        payload = json.loads(body)
    except (UnicodeDecodeError, ValueError):
        raise LicenseError("코스튬 정보가 깨졌어요(형식).") from None
    if not isinstance(payload, dict) or payload.get("v") != 1:
        raise LicenseError("ro를 업데이트해야 코스튬을 켤 수 있어요(버전).")
    pub_hex = keys.get(payload.get("kid")) if isinstance(payload.get("kid"), str) else None
    if not pub_hex:
        raise LicenseError("ro를 업데이트해야 코스튬을 켤 수 있어요(서명 키).")
    if not _ed25519.verify(bytes.fromhex(pub_hex), _DOMAIN + body, sig):
        raise LicenseError("코스튬 정보가 깨졌어요(서명).")
    exp = payload.get("exp")
    if payload.get("plan") not in plans or not isinstance(exp, int) or isinstance(exp, bool) or exp > MAX_EXP:
        raise LicenseError("코스튬 정보가 깨졌어요(내용).")
    if exp <= (time.time() if now is None else now):
        raise LicenseError("코스튬 정보의 기한이 지났어요.")
    return payload


def _host():
    """이 Mac의 하드웨어 ID. 밖으로 보내지도 그대로 저장하지도 않고, 파일이 다른 Mac에서 복사돼 왔는지 볼 때만 쓴다."""
    fn = getattr(ctypes.CDLL(None), "gethostuuid", None)
    if fn is None:   # macOS가 아님(CI)
        return b""
    buf = (ctypes.c_ubyte * 16)()
    if fn(buf, (ctypes.c_long * 2)(5, 0)):
        raise OSError("gethostuuid")
    return bytes(buf)


def _mac_tag(token):
    return hashlib.sha256(b"ro-mac-v1\n" + token.encode() + _host()).hexdigest()


def install_token(home=None):
    """이 Mac에서 만든 설치 토큰. 없거나 다른 Mac에서 복사돼 온 것이면 None."""
    try:
        lines = (Path(home or config.HOME).expanduser() / "install-token").read_text(encoding="utf-8").split()
    except (OSError, UnicodeDecodeError):
        return None
    if not lines or len(lines[0]) != 43 or (len(lines) > 1 and lines[1] != _mac_tag(lines[0])):
        return None
    return lines[0]


def make_token(home=None):
    """설치 토큰(32바이트 무작위 base64url)을 이 Mac에 묶어 0600으로 둔다. 개인정보는 들어 있지 않다."""
    t = install_token(home) or _b64e(secrets.token_bytes(32))
    atomic_write(Path(home or config.HOME).expanduser() / "install-token", f"{t}\n{_mac_tag(t)}\n")
    return t


def this_mac(home=None):
    """이 Mac 설치 토큰의 SHA-256(hex). 여기서 결제를 시작한 적이 없으면 None."""
    t = install_token(home)
    return hashlib.sha256(t.encode()).hexdigest() if t else None


def _costume_path(home=None):
    return Path(home or config.HOME).expanduser() / "costume-keys"


def verify_costume(key, home=None, now=None):
    """코스튬 키를 검사한다. 산 Mac에서만 통과한다. 반환: 세트 이름."""
    payload = parse(key, now=now)
    if "i" not in payload:
        raise LicenseError("코스튬 정보가 깨졌어요(Mac).")
    if payload["i"] != this_mac(home):
        raise LicenseError("이 코스튬은 다른 Mac에서 샀어요. 산 Mac에서만 쓸 수 있어요.")
    return COSTUME_PLANS[payload["plan"]]


def costume_sets(home=None, now=None):
    """이 Mac에서 산 코스튬 세트 이름들. 키 파일의 한 줄마다 서명과 Mac을 다시 검사한다(손으로 고친 줄은 버린다)."""
    try:
        lines = _costume_path(home).read_text(encoding="utf-8")[:64 * (MAX_KEY_LEN + 1)].split()
    except (OSError, UnicodeDecodeError):
        return set()
    got = set()
    for key in lines:
        try:
            got.add(verify_costume(key, home, now))
        except LicenseError:
            continue
    return got


def save_costume(key, home=None, now=None):
    """유효한 코스튬 키만 더한다(0600, 같은 키는 한 번). 틀리면 LicenseError. 반환: 새로 더했으면 True."""
    verify_costume(key, home, now)
    key = key.strip()
    try:
        old = _costume_path(home).read_text(encoding="utf-8").split()
    except (OSError, UnicodeDecodeError):
        old = []
    if key in old:
        return False
    atomic_write(_costume_path(home), "\n".join(old + [key]) + "\n")
    return True
