"""민감 앱 제외 목록과 호스트 센서 버퍼.

비밀번호 관리자·메신저·메일·건강 앱이 앞에 있는 동안은 어떤 관측도 남기지 않는다.
"""
import re
import time

INTERVAL = 15
EXCLUDED = (
    "1password", "bitwarden", "keychain access", "passwords", "dashlane", "lastpass",
    "messages", "kakaotalk", "slack", "discord", "telegram", "whatsapp", "line", "signal",
    "mail", "outlook", "spark", "microsoft teams", "health",
    "keepassxc", "keepass", "macpass", "strongbox", "enpass", "proton pass", "nordpass", "keeper", "roboform",
    "wechat", "weixin", "viber", "messenger", "instagram", "facetime", "nateon", "jandi",
    "band", "works", "threema", "wire", "element", "beeper", "texts", "session",
    "thunderbird", "airmail", "mimestream", "superhuman", "canary", "mailspring", "메시지", "카카오톡", "메일",
)

# 펫 호스트(pet_mac.swift)가 앞 앱·유휴 시간을 밀어 준다.
SENSOR = {}
SENSOR_FRESH = INTERVAL * 2


def excluded(app):
    """이름이 제외 목록 낱말을 포함하면 제외('Microsoft Outlook'·'1Password 8')."""
    a = (app or "").lower()
    words = set(re.split(r"[\s\-_.]+", a))
    return any((x in a) if " " in x else (x in words) for x in EXCLUDED)


def push(ev):
    """센서 한 줄을 받아 둔다. 제외 앱 이름은 담지 않는다."""
    t = ev.get("t", time.time())
    if ev.get("type") == "front":
        app = ev.get("app") or ""
        SENSOR["app"] = (None if excluded(app) or ev.get("private") else app, t)
    elif ev.get("type") == "idle":
        SENSOR["idle"] = (float(ev.get("seconds", 0)), t)


def _sensed(key, now):
    v = SENSOR.get(key)
    return v if v and 0 <= now - v[1] <= SENSOR_FRESH else None
