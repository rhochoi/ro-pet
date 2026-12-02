"""때 찾기 엔진의 동의 창구(docs/PIVOT-FREE.md 1절·7절 결정 2).

엔진은 기능이 아니라 바닥이다. 앞 앱·입력 멈춤·파일 사건 같은 관측으로 "지금 무엇을 꺼낼 때인가"를 정하고
(`tact.TactGate`), 오래 보이는 패턴만 메타 통계로 배운다(`profile`). 에디션과 상관없이 돈다.

동의는 첫 실행 때 한 번만 묻는다(원칙 6). 하나의 답이 두 스위치를 함께 정한다.
  - profile_learning: 메타 통계를 쌓는다(파일 이름·경로·본문·키 입력은 남기지 않음).
  - pro_nudges: 작업이 멈춘 틈에 하루 최대 1번 먼저 알린다.
동의 전과 거절 뒤에는 관측을 저장하지 않는다. 설정에서 언제든 끄고 지울 수 있다.
"""
import math

from . import config, log, profile

ASKED = "moment_asked"
NUDGES = "pro_nudges"
TYPING_IDLE_SEC = 2.5
CARET_NEAR_PX = 48.0
COMBO_WINDOW_MS = 250


def state(home=config.HOME):
    """{"asked": 이미 물었는지, "on": 학습 중인지, "nudges": 먼저 알림 켜짐 여부}.
    예전에 학습·알림 스위치를 직접 정한 사람은 이미 물은 것으로 본다."""
    cfg = config.load(home)
    asked = (cfg.get(ASKED) is True
             or isinstance(cfg.get(profile.CONSENT), bool)
             or isinstance(cfg.get(NUDGES), bool))
    return {"asked": asked, "on": cfg.get(profile.CONSENT) is True, "nudges": cfg.get(NUDGES) is True}


def active(home=config.HOME):
    return profile.consented(home)


def listening(home=config.HOME):
    """센서 입력(앞 앱·유휴·전체 화면·캡처)을 받아 때를 판단해야 하는 상태인지."""
    cfg = config.load(home)
    return cfg.get(profile.CONSENT) is True or cfg.get(NUDGES) is True


def answer(on, home=config.HOME, log_dir=log.LOG_DIR):
    """첫 실행 질문의 답. 반환: state()."""
    if not isinstance(on, bool):
        raise ValueError("on은 true/false여야 해요.")
    config.update(home, **{ASKED: True, profile.CONSENT: on, NUDGES: on})
    log.append("moment", "첫 실행 동의 " + ("수락" if on else "거절"), {}, log_dir=log_dir)
    return state(home)


def rect_distance(a, b):
    """두 사각형 (x, y, w, h) 사이의 유클리드 최소 거리(겹치면 0.0)."""
    ax, ay, aw, ah = (float(v) for v in a)
    bx, by, bw, bh = (float(v) for v in b)
    gx = max(0.0, max(ax - (bx + bw), bx - (ax + aw)))
    gy = max(0.0, max(ay - (by + bh), by - (ay + ah)))
    return math.hypot(gx, gy)


def plan_caret_scoot(pet_rect, caret_rect, visible_rect, edge_margin=6.0,
                     threshold=CARET_NEAR_PX, step_px=96.0):
    """AX 입력 캐럿이 threshold(48px) 안으로 다가왔을 때 빈 쪽으로 비켜앉을 옆걸음 계획.
    반환: {"dx": float, "dir": -1|1} 또는 None."""
    if rect_distance(pet_rect, caret_rect) > threshold:
        return None
    px, _py, pw, _ph = (float(v) for v in pet_rect)
    cx, _cy, cw, _ch = (float(v) for v in caret_rect)
    vx, _vy, vw, _vh = (float(v) for v in visible_rect)
    min_x = vx + edge_margin
    max_x = max(min_x, vx + vw - pw - edge_margin)
    if max_x <= min_x:
        return None
    pet_mid = px + pw * 0.5
    caret_mid = cx + cw * 0.5
    prefer_dir = 1 if pet_mid >= caret_mid else -1
    clearance = max(threshold + 16.0, 64.0)

    def candidate_x(d):
        if d > 0:
            want = max(px + step_px, cx + cw + clearance)
            return min(want, max_x)
        want = min(px - step_px, cx - pw - clearance)
        return max(want, min_x)

    for d in (prefer_dir, -prefer_dir):
        nx = candidate_x(d)
        dx = nx - px
        if abs(dx) < 12.0:
            continue
        new_gap = max(0.0, max(nx - (cx + cw), cx - (nx + pw)))
        old_gap = max(0.0, max(px - (cx + cw), cx - (px + pw)))
        if new_gap > old_gap + 8.0:
            return {"dx": round(dx, 2), "dir": 1 if dx > 0 else -1}
    return None


def interaction_signal(*, hid_idle=None, key_idle=None, secure_input=False, music_playing=False,
                       pet_dragging=False, bubble_open=False, pointer_approaching_idle=False):
    """때 찾기 엔진의 펫 상호작용 상태 신호(무상태·무저장, 동의 여부와 무관하게 디스크 쓰기 없음)."""
    key_typing = key_idle is not None and float(key_idle) < TYPING_IDLE_SEC
    hid_typing = (hid_idle is not None and float(hid_idle) < TYPING_IDLE_SEC
                  and not pointer_approaching_idle and key_idle is None)
    typing = bool(key_typing or hid_typing)
    secure = bool(secure_input)
    stop_wander = bool(typing or secure or pet_dragging or bubble_open)
    thinking = bool(typing and not secure and not pet_dragging and not bubble_open)
    music = bool(music_playing and not secure and not typing and not pet_dragging)
    return {
        "secure": secure,
        "typing": typing,
        "thinking": thinking,
        "music": music,
        "stop_wander": stop_wander,
    }
