"""ro mini 말풍선 질문 카탈로그(docs/BUBBLE-SURVEY-DESIGN.md 2절): Q01~Q20, 영어·한국어.

데이터만 둔다. 언제·얼마나 띄울지는 `bubbleq.py`가 정한다.
- 화자는 늘 ro의 1인칭이다. 사용자에게 보이는 글(질문·선택지·승인 한 줄)에는 금지 어휘를 쓰지 않는다(`FORBIDDEN`, 테스트가 검사).
- 꾸미기(모양·재질·색·크기·표정·모션·돌아다니기·앱 반응·메뉴 막대)만 다루고 파일 기능은 묻지 않는다.
- 선택지 순서는 보여 줄 때마다 섞는다(편향 차단). 여기 적힌 순서는 기준 순서일 뿐이다.
"""
import re

SCHEMA_VERSION = 1

# 사용자 노출 문구에 쓰지 않는 말(한국어 + 영문 대응어). 테스트가 카탈로그와 UI 문구를 전부 훑는다
FORBIDDEN = re.compile(
    r"귀엽|만족|설문|평가|조사|피드백|유용|점수|\d\s*점"
    r"|\bcute\b|\bcuteness\b|\bsatisf\w*|\bsurvey\w*|\bquestionnaire\w*|\brat(?:e|es|ed|ing|ings)\b"
    r"|\bevaluat\w*|\bassess\w*|\bresearch\w*|\bfeedback\b|\buseful\w*|\bscor(?:e|es|ed|ing)\b|\bpoll(?:s|ed|ing)?\b",
    re.IGNORECASE)

# 승인 한 줄과 설정 문구(호스트가 그대로 그린다). 전송 창구가 있을 때만 승인 줄이 나간다
UI = {
    "ask_send": {"ko": "앞으로 남겨 주는 답을 익명으로 개발자에게 보내도 될까요? 딱 한 번만 물어볼게요.", "en": "Send my answers to the developer from now on, anonymously? I'll only ask once."},
    "send_yes": {"ko": "네, 보내도 돼요", "en": "Yes, send it"},
    "send_no": {"ko": "내 Mac에만 둘게요", "en": "Keep it on my Mac"},
    "skip": {"ko": "건너뛰기", "en": "Skip"},
    "done": {"ko": "고마워요!", "en": "Thanks!"},
    "close": {"ko": "닫기", "en": "Close"},
    "menu_title": {"ko": "ro의 질문", "en": "ro's questions"},
    "menu_on": {"ko": "가끔 물어보기", "en": "Ask me things sometimes"},
    "menu_show": {"ko": "내 답 보기…", "en": "Show my answers…"},
    "menu_export": {"ko": "내 답 내보내기…", "en": "Export my answers…"},
    "menu_erase": {"ko": "내 답 지우기…", "en": "Erase my answers…"},
    "erase_ask": {"ko": "저장된 답을 모두 지울까요? 되돌릴 수 없어요.", "en": "Erase every saved answer? This can't be undone."},
    "erase_yes": {"ko": "지우기", "en": "Erase"},
    "erase_no": {"ko": "그대로 두기", "en": "Keep them"},
    "none_saved": {"ko": "저장된 답이 없어요.", "en": "No saved answers yet."},
    "input_hint": {"ko": "한 줄로 적어 주세요", "en": "One line is fine"},
    "input_send": {"ko": "보내기", "en": "Done"},
}


def _c(code, ko, en):
    return {"code": code, "ko": ko, "en": en}


# 나타나는 날(포함, 1일 = 설치한 날). need: 이 중 하나가 최근에 일어났을 때만(비면 조용한 틈이면 언제든).
# last_day_any: 창 마지막 날에는 필요한 사건이 없어도 조용한 틈에 낸다. priority: 숫자가 작을수록 먼저
QUESTIONS = [
    {"id": "Q01", "days": (3, 4), "need": ("idle_return",), "last_day_any": True, "priority": 1, "kind": "choice",
     "ko": "저 내일부터 다이어트해서 하나만 남겨야 해요. 뭘 꼭 남길까요?",
     "en": "I'm going on a diet tomorrow and can only keep one of these. Don't you dare cut this one…!",
     "choices": [_c("keep_form", "지금 모양이랑 색감", "My three-layer shape and colors"),
                 _c("keep_motion", "통통 튀고 숨 쉬는 움직임", "My bouncy, breathing moves"),
                 _c("keep_tact", "알아서 비켜 주는 눈치", "My eyes-closed, step-aside manners"),
                 _c("keep_face", "삐지거나 안심하는 표정", "My sulky or relieved faces")]},
    {"id": "Q02", "days": (1, 2), "need": ("reaction",), "kind": "choice",
     "ko": "방금 저 눈치 좀 빨랐죠? 아니면 좀 거슬렸어요?",
     "en": "That was a quick read on my part, right? …or was it kind of in the way?",
     "choices": [_c("tact_delight", "좀 웃겼어요, 센스 있던데요", "That made me smile, nice timing"),
                 _c("tact_neutral", "별생각 없었어요", "Didn't think much of it"),
                 _c("tact_annoy", "솔직히 좀 방해됐어요", "Honestly, that got in my way")]},
    {"id": "Q03", "days": (1, 2), "need": ("wander_end",), "kind": "choice",
     "ko": "아까 제가 너무 돌아다녔나요? 그냥 가만히 앉아 있을까요?",
     "en": "Did I wander around too much earlier? Should I just sit still like a rock?",
     "choices": [_c("motion_alive", "아니요, 움직여야 살아 있는 것 같아요", "No, moving makes me feel alive"),
                 _c("motion_subtle", "가끔만 꼼지락거려요", "Just a little wiggle now and then"),
                 _c("motion_static", "네, 제자리에 가만히 있어 주세요", "Yes, stay put")]},
    {"id": "Q04", "days": (3, 4), "need": ("face",), "kind": "choice",
     "ko": "아까 제가 삐진 표정 지은 거 봤어요?",
     "en": "Did you notice that sulky face I made earlier?",
     "choices": [_c("face_engage", "네, 그래서 한 번 더 눌러 봤어요", "Yes, so I tapped you one more time"),
                 _c("face_passive", "봤는데 그냥 넘어갔어요", "Saw it, just moved on"),
                 _c("face_unnoticed", "그런 표정도 있었어요?", "Huh? You make faces like that?")]},
    {"id": "Q05", "days": (1, 2), "need": (), "kind": "choice",
     "ko": "지금 제 색이랑 재질, 화면이랑 잘 어울려요? 갈아입을까요?",
     "en": "Do my color and finish go with your screen? Should I change outfits?",
     "choices": [_c("form_fit", "지금이 딱 좋아요", "This setup is just right"),
                 _c("form_play", "기분 따라 자주 바꿔 줄게요", "I'll switch it up with my mood"),
                 _c("form_low", "솔직히 모양은 잘 안 봐요", "Honestly, I don't look at the look")]},
    {"id": "Q06", "days": (7, 9), "need": ("idle_return",), "kind": "text", "max_len": 40,
     "ko": "솔직히 요즘 저 보다가 피식한 적 있죠? 언제였어요?",
     "en": "Be honest. There was one moment lately when you smirked at me, right? When?",
     "choices": [_c("none", "딱히 없었는데요", "Nope, not really")]},
    {"id": "Q07", "days": (3, 4), "need": ("click",), "kind": "choice",
     "ko": "아까 저 왜 건드렸어요? 심심해서 콕 찔러 본 거예요?",
     "en": "Why did you touch me earlier? Just bored and poking, right?",
     "choices": [_c("use_fidget", "네, 만지는 손맛이 좋아서요", "Yes, it just feels good to touch"),
                 _c("use_reposition", "그냥 자리를 옮기려고요", "I was only moving you"),
                 _c("use_explore", "어떤 반응이 나오나 궁금해서요", "To see what you'd do")]},
    {"id": "Q08", "days": (3, 4), "need": (), "kind": "choice",
     "ko": "지금 제 크기 괜찮아요? 더 크게 있을까요, 작게 숨을까요?",
     "en": "Is my size okay? Should I grow and show off, or shrink and hide?",
     "choices": [_c("size_ok", "지금 크기가 딱 좋아요", "This size is just right"),
                 _c("size_smaller", "더 작은 게 좋아요", "Smaller and tinier is better"),
                 _c("size_bigger", "더 커져도 돼요", "You can show up bigger")]},
    {"id": "Q09", "days": (5, 6), "need": ("evening", "idle_return"), "kind": "choice",
     "ko": "화면에 나와 있는 게 좋아요, 메뉴 막대에 숨어 있는 게 편해요?",
     "en": "Do you like me out on your screen, or tucked up in the menu bar?",
     "choices": [_c("pos_desktop", "화면에서 계속 보여 줘요", "Keep me out on the screen"),
                 _c("pos_menubar", "메뉴 막대에 살짝만 있어 줘요", "Just a peek in the menu bar"),
                 _c("pos_hybrid", "일할 땐 숨고 쉴 때 나와 줘요", "Hide while I work, come out when I rest")]},
    {"id": "Q10", "days": (5, 6), "need": ("customize", "customize_stale"), "kind": "choice",
     "ko": "옷장에서 재질이랑 색 바꾸는 거 재밌어요? 아니면 한 번 고르면 끝이에요?",
     "en": "Is opening my wardrobe (finish and color) fun, or do you set it once and done?",
     "choices": [_c("custom_repeat", "기분 바뀔 때마다 갈아입혀요", "I change it whenever the mood hits"),
                 _c("custom_once", "처음에 고르고 그대로 둬요", "Set it once and leave it"),
                 _c("custom_never", "아직 안 열어 봤어요", "Haven't opened it yet")]},
    {"id": "Q11", "days": (5, 6), "need": ("idle_return",), "kind": "choice",
     "ko": "제가 새로 하나만 배워 올 수 있다면 뭘 배워 올까요?",
     "en": "If I could learn just one new thing, what should I learn first?",
     "choices": [_c("next_cosmetic", "새 재질과 색", "More finishes and colors to wear"),
                 _c("next_reactions", "앱·음악·시간대에 맞춘 반응", "Reactions to apps, music, time of day"),
                 _c("next_motions", "더 다양한 표정과 동작", "More faces and moves"),
                 _c("next_perch", "창이나 Dock 위에 올라타기", "Climbing onto windows and the Dock")]},
    {"id": "Q12", "days": (5, 6), "need": ("reaction3",), "kind": "choice",
     "ko": "제가 언제 반응하면 제일 반가울 것 같아요?",
     "en": "When I react to something, when would you be happiest to see it?",
     "choices": [_c("react_music", "음악을 틀거나 끌 때", "When music starts or stops"),
                 _c("react_time", "밤늦게까지 일할 때", "When you work late into the night"),
                 _c("react_system", "파일 복사나 다운로드가 끝났을 때", "When a copy or download finishes"),
                 _c("react_minimal", "지금처럼 조용한 게 좋아요", "Quiet like now is fine")]},
    {"id": "Q13", "days": (7, 9), "need": (), "priority": 3, "kind": "text", "max_len": 30,
     "ko": "친구가 화면을 보고 '저게 뭐야?' 하면 저를 뭐라고 소개할 거예요?",
     "en": "If a friend asks \"what's that?\" about your screen, what would you call me in a few words?",
     "choices": []},
    {"id": "Q14", "days": (7, 9), "need": ("idle_return",), "kind": "choice",
     "ko": "혹시 저를 캡처하거나 누구한테 보여 준 적 있어요?",
     "en": "Have you ever captured me or shown me to someone?",
     "choices": [_c("share_yes", "네, 신기해서 보여 줬어요", "Yes, I showed someone, they liked it"),
                 _c("share_almost", "보여 주려다 말았어요", "Almost did, but didn't"),
                 _c("share_no", "아니요, 저만 봐요", "No, it's just for me")]},
    {"id": "Q15", "days": (5, 6), "need": ("idle15",), "kind": "choice",
     "ko": "제가 제일 눈치를 챙겨야 할 때가 언제예요? 그때는 조용히 있을게요.",
     "en": "When do I need to be most careful? I'll stay quiet then.",
     "choices": [_c("quiet_focus", "집중해서 글이나 코드를 쓸 때", "When I'm writing or coding"),
                 _c("quiet_share", "화면을 공유하거나 발표할 때", "When I'm presenting or screen sharing"),
                 _c("quiet_video", "영상 볼 때", "When I'm watching a video"),
                 _c("quiet_never", "하루 종일 옆에 있어도 돼요", "Beside me all day is fine")]},
    {"id": "Q16", "days": None, "need": (), "kind": "choice",
     "ko": "제가 요즘 말이 너무 많았나요? 잠깐 조용히 있을까요?",
     "en": "Am I talking too much lately? Should I stay quiet for a while?",
     "choices": [_c("freq_mute", "네, 당분간 말 걸지 마세요", "Yes, stop talking for now"),
                 _c("freq_ok", "지금이 딱 적당해요", "This is about right"),
                 _c("freq_more", "더 자주 말 걸어도 돼요", "You can talk to me more")]},
    {"id": "Q17", "days": (5, 6), "need": ("edge_move",), "kind": "choice",
     "ko": "방금 저를 구석으로 보낸 건 화면을 가려서죠?",
     "en": "You just sent me to the corner because I was covering the screen, right?",
     "choices": [_c("edge_block", "네, 그 자리만 비켜 주면 돼요", "Yes, just step out of that spot"),
                 _c("edge_prefer", "아니요, 원래 구석이 편해요", "No, I like corners"),
                 _c("edge_random", "그냥 손이 갔어요", "My hand just went there")]},
    {"id": "Q18", "days": (3, 4), "need": ("idle_return",), "kind": "choice",
     "ko": "같이 지낸 지 며칠 됐는데, 아직 어색해요? 아니면 좀 익숙해졌어요?",
     "en": "We've hung out a few days now. Am I still awkward, or getting familiar?",
     "choices": [_c("d3_bond", "볼수록 정이 들어요", "You're growing on me"),
                 _c("d3_bg", "배경처럼 익숙해졌어요", "Familiar, like background"),
                 _c("d3_distract", "가끔 깜짝깜짝 놀라요", "Sometimes you startle me")]},
    {"id": "Q19", "days": (7, 9), "need": (), "priority": 2, "kind": "choice",
     "ko": "벌써 일주일이나 같이 있었네요. 처음이랑 좀 달라 보여요?",
     "en": "A whole week together already. Do I look different from the first time?",
     "choices": [_c("d7_grow", "처음보다 정이 들었어요", "More attached than at first"),
                 _c("d7_fade", "처음엔 신기했는데 이젠 덤덤해요", "Fun at first, kind of numb now"),
                 _c("d7_churn", "슬슬 끌까 고민 중이에요", "Thinking about switching you off")]},
    {"id": "Q20", "days": (14, 14), "need": (), "priority": 0, "kind": "choice",
     "ko": "2주째 저를 안 끄고 있는 이유가 뭐예요? 제가 잘하고 있나요?",
     "en": "Two weeks and you haven't turned me off. Why? Am I doing something right?",
     "choices": [_c("d14_company", "화면이 덜 심심해서요", "My screen is less boring"),
                 _c("d14_tact", "가끔 반응하는 게 재밌어서요", "I like it when you react"),
                 _c("d14_aesthetic", "화면 분위기랑 잘 어울려서요", "You fit my screen's mood"),
                 _c("d14_inertia", "끄기 귀찮아서요", "Too lazy to switch you off")]},
]

BY_ID = {q["id"]: q for q in QUESTIONS}
FINAL = "Q20"            # 이 문항이 끝나면 시퀀스를 자동으로 마친다
FREQ = "Q16"             # 빈도 확인(연속 무시 때 한 번만)
MUTE_CODE = "freq_mute"  # 이걸 고르면 말풍선 질문을 영구 중지한다
TEXT_SKIP = "skip"       # 글 입력 문항에서 건너뛰기
TEXT_CODE = "text"       # 글 입력 문항에서 한 줄을 적었을 때


def codes(qid):
    """이 문항이 받을 수 있는 choice_code 전부(글 입력 문항은 text·skip 포함)."""
    q = BY_ID[qid]
    out = {c["code"] for c in q["choices"]}
    if q["kind"] == "text":
        out |= {TEXT_CODE, TEXT_SKIP}
    return out


def visible_strings(lang):
    """사용자에게 보이는 글 전부(검사용): 질문·선택지·UI 문구."""
    out = [q[lang] for q in QUESTIONS]
    out += [c[lang] for q in QUESTIONS for c in q["choices"]]
    out += [v[lang] for v in UI.values()]
    return out
