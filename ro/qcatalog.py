"""ro mini 말풍선 질문 카탈로그(docs/BUBBLE-SURVEY-DESIGN.md 2절): Q01~Q20, 영어·한국어.

데이터만 둔다. 언제·얼마나 띄울지는 `bubbleq.py`가 정한다.
- 화자는 늘 ro의 1인칭이다. 사용자에게 보이는 글(질문·선택지·승인 한 줄)에는 금지 어휘를 쓰지 않는다(`FORBIDDEN`, 테스트가 검사).
- V1 mini 전용이다. 꾸미기(모양·재질·색·크기·표정·모션·돌아다니기·앱 반응·메뉴 막대)만 다루고 pro 기능은 묻지 않는다.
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
    "ask_send": {"ko": "이 답만 익명으로 개발자에게 보낼까?", "en": "Send just this answer to the developer, anonymously?"},
    "send_yes": {"ko": "응, 보내줘", "en": "Yes, send it"},
    "send_no": {"ko": "내 Mac에만 둘래", "en": "Keep it on my Mac"},
    "skip": {"ko": "건너뛸래", "en": "Skip"},
    "done": {"ko": "고마워!", "en": "Thanks!"},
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
    "input_hint": {"ko": "한 줄로 적어줘", "en": "One line is fine"},
    "input_send": {"ko": "보내기", "en": "Done"},
}


def _c(code, ko, en):
    return {"code": code, "ko": ko, "en": en}


# 나타나는 날(포함, 1일 = 설치한 날). need: 이 중 하나가 최근에 일어났을 때만(비면 조용한 틈이면 언제든).
# last_day_any: 창 마지막 날에는 필요한 사건이 없어도 조용한 틈에 낸다. priority: 숫자가 작을수록 먼저
QUESTIONS = [
    {"id": "Q01", "days": (3, 4), "need": ("idle_return",), "last_day_any": True, "priority": 1, "kind": "choice",
     "ko": "나 내일 다이어트해서 하나만 남기고 다 접어야 해. 이거 하나만은 절대 빼지 마…!",
     "en": "I'm going on a diet tomorrow and can only keep one of these. Don't you dare cut this one…!",
     "choices": [_c("keep_form", "3단 모양이랑 색감", "My three-layer shape and colors"),
                 _c("keep_motion", "통통 튀고 숨 쉬는 움직임", "My bouncy, breathing moves"),
                 _c("keep_tact", "눈 감고 비켜주는 눈치", "My eyes-closed, step-aside manners"),
                 _c("keep_face", "삐지거나 안도하는 표정", "My sulky or relieved faces")]},
    {"id": "Q02", "days": (1, 2), "need": ("reaction",), "kind": "choice",
     "ko": "방금 나 눈치 좀 빨랐지? …아니면 좀 거슬렸나?",
     "en": "That was a quick read on my part, right? …or was it kind of in the way?",
     "choices": [_c("tact_delight", "방금 좀 웃겼어, 센스 있네", "That made me smile, nice timing"),
                 _c("tact_neutral", "별생각 없었어", "Didn't think much of it"),
                 _c("tact_annoy", "솔직히 방금 좀 방해됐어", "Honestly, that got in my way")]},
    {"id": "Q03", "days": (1, 2), "need": ("wander_end",), "kind": "choice",
     "ko": "나 아까 너무 돌아다녔나? 그냥 돌덩이처럼 가만히 앉아 있을까?",
     "en": "Did I wander around too much earlier? Should I just sit still like a rock?",
     "choices": [_c("motion_alive", "아니, 움직여야 살아있는 느낌 나", "No, moving makes me feel alive"),
                 _c("motion_subtle", "가끔만 꼼지락거려", "Just a little wiggle now and then"),
                 _c("motion_static", "응, 제자리에 가만히 있어", "Yes, stay put")]},
    {"id": "Q04", "days": (3, 4), "need": ("face",), "kind": "choice",
     "ko": "아까 내가 삐진 표정 지은 거 눈치챘어?",
     "en": "Did you notice that sulky face I made earlier?",
     "choices": [_c("face_engage", "응, 그래서 괜히 한 번 더 눌러봤어", "Yes, so I tapped you one more time"),
                 _c("face_passive", "봤는데 그냥 넘어갔어", "Saw it, just moved on"),
                 _c("face_unnoticed", "어? 그런 표정도 있었어?", "Huh? You make faces like that?")]},
    {"id": "Q05", "days": (1, 2), "need": (), "kind": "choice",
     "ko": "나 지금 입은 색이랑 재질, 네 화면이랑 좀 어울려? 옷 갈아입을까?",
     "en": "Do my color and finish go with your screen? Should I change outfits?",
     "choices": [_c("form_fit", "지금 세팅이 딱 찰떡이야", "This setup is just right"),
                 _c("form_play", "기분 따라 자주 바꿔줄게", "I'll switch it up with my mood"),
                 _c("form_low", "솔직히 모양은 잘 안 봐", "Honestly, I don't look at the look")]},
    {"id": "Q06", "days": (7, 9), "need": ("idle_return",), "kind": "text", "max_len": 40,
     "ko": "솔직히 말해봐. 너 요즘 나 보면서 피식한 순간 딱 한 번 있었지? 언제야?",
     "en": "Be honest. There was one moment lately when you smirked at me, right? When?",
     "choices": [_c("none", "딱히 없었는데?", "Nope, not really")]},
    {"id": "Q07", "days": (3, 4), "need": ("click",), "kind": "choice",
     "ko": "너 아까 나 왜 건드렸어? 심심해서 찔러본 거지?",
     "en": "Why did you touch me earlier? Just bored and poking, right?",
     "choices": [_c("use_fidget", "응, 만지는 손맛이 좋아서", "Yes, it just feels good to touch"),
                 _c("use_reposition", "그냥 자리 옮기려다", "I was only moving you"),
                 _c("use_explore", "어떤 반응 나오나 보려고", "To see what you'd do")]},
    {"id": "Q08", "days": (3, 4), "need": (), "kind": "choice",
     "ko": "나 지금 크기 괜찮아? 좀 더 커져서 존재감 뿜뿜할까, 작게 숨을까?",
     "en": "Is my size okay? Should I grow and show off, or shrink and hide?",
     "choices": [_c("size_ok", "지금 크기가 딱 좋아", "This size is just right"),
                 _c("size_smaller", "더 작고 쪼그만 게 좋아", "Smaller and tinier is better"),
                 _c("size_bigger", "더 크게 보여도 돼", "You can show up bigger")]},
    {"id": "Q09", "days": (5, 6), "need": ("evening", "idle_return"), "kind": "choice",
     "ko": "나 화면 위에 나와 있는 게 좋아, 아니면 위쪽 메뉴 막대에 숨어 있는 게 편해?",
     "en": "Do you like me out on your screen, or tucked up in the menu bar?",
     "choices": [_c("pos_desktop", "화면 위에서 계속 보여줘", "Keep me out on the screen"),
                 _c("pos_menubar", "메뉴 막대에 살짝만 보여줘", "Just a peek in the menu bar"),
                 _c("pos_hybrid", "일할 땐 숨고 쉴 때 나와", "Hide while I work, come out when I rest")]},
    {"id": "Q10", "days": (5, 6), "need": ("customize", "customize_stale"), "kind": "choice",
     "ko": "내 옷장(재질·색깔) 열어보는 거 재밌어, 아니면 한 번 맞추고 끝이야?",
     "en": "Is opening my wardrobe (finish and color) fun, or do you set it once and done?",
     "choices": [_c("custom_repeat", "기분 바뀔 때마다 갈아입혀", "I change it whenever the mood hits"),
                 _c("custom_once", "처음 한 번 맞추고 그대로 둬", "Set it once and leave it"),
                 _c("custom_never", "아직 안 열어봤어", "Haven't opened it yet")]},
    {"id": "Q11", "days": (5, 6), "need": ("idle_return",), "kind": "choice",
     "ko": "내가 딱 하나만 새로 배워 올 수 있다면, 뭐부터 배워 올까?",
     "en": "If I could learn just one new thing, what should I learn first?",
     "choices": [_c("next_cosmetic", "새 재질·색깔 더 입기", "More finishes and colors to wear"),
                 _c("next_reactions", "앱·음악·시간대별 눈치 반응", "Reactions to apps, music and time of day"),
                 _c("next_motions", "더 다양한 표정·동작", "More faces and moves"),
                 _c("next_perch", "창 위·독 위에 올라타기", "Climbing onto windows and the Dock")]},
    {"id": "Q12", "days": (5, 6), "need": ("reaction3",), "kind": "choice",
     "ko": "내가 어떤 상황에 반응해 줄 때 제일 반가울 것 같아?",
     "en": "When I react to something, when would you be happiest to see it?",
     "choices": [_c("react_music", "음악 틀거나 멈출 때", "When music starts or stops"),
                 _c("react_time", "밤늦게까지 일할 때", "When you work late into the night"),
                 _c("react_system", "파일 복사·다운로드 끝났을 때", "When a copy or download finishes"),
                 _c("react_minimal", "그냥 지금처럼 조용한 게 좋아", "Quiet like now is fine")]},
    {"id": "Q13", "days": (7, 9), "need": (), "priority": 3, "kind": "text", "max_len": 30,
     "ko": "친구가 네 화면 보고 '저게 뭐야?'라고 물으면, 나를 한 마디로 뭐라고 부를 거야?",
     "en": "If a friend asks \"what's that?\" about your screen, what would you call me in a few words?",
     "choices": []},
    {"id": "Q14", "days": (7, 9), "need": ("idle_return",), "kind": "choice",
     "ko": "혹시 내 모습 캡처하거나 남한테 보여준 적 있어?",
     "en": "Have you ever captured me or shown me to someone?",
     "choices": [_c("share_yes", "응, 신기하다고 보여줬어", "Yes, I showed someone, they liked it"),
                 _c("share_almost", "보여줄 뻔했는데 안 했어", "Almost did, but didn't"),
                 _c("share_no", "아니, 나 혼자만 봐", "No, it's just for me")]},
    {"id": "Q15", "days": (5, 6), "need": ("idle15",), "kind": "choice",
     "ko": "내가 제일 눈치 봐야 하는 순간이 언제야? 그때는 조용히 있을게.",
     "en": "When do I need to be most careful? I'll stay quiet then.",
     "choices": [_c("quiet_focus", "집중해서 글·코드 칠 때", "When I'm writing or coding"),
                 _c("quiet_share", "화면 공유·발표할 때", "When I'm presenting or sharing my screen"),
                 _c("quiet_video", "영상 볼 때", "When I'm watching a video"),
                 _c("quiet_never", "그냥 하루 종일 옆에 있어도 돼", "Beside me all day is fine")]},
    {"id": "Q16", "days": None, "need": (), "kind": "choice",
     "ko": "나 요즘 너무 말 많이 거나? 잠깐 조용히 지낼까?",
     "en": "Am I talking too much lately? Should I stay quiet for a while?",
     "choices": [_c("freq_mute", "응, 당분간 말 걸지 마", "Yes, stop talking for now"),
                 _c("freq_ok", "지금이 딱 적당해", "This is about right"),
                 _c("freq_more", "더 자주 말 걸어도 돼", "You can talk to me more")]},
    {"id": "Q17", "days": (5, 6), "need": ("edge_move",), "kind": "choice",
     "ko": "방금 나 구석으로 보낸 거, 화면 가려서 그렇지?",
     "en": "You just sent me to the corner because I was covering the screen, right?",
     "choices": [_c("edge_block", "응, 딱 그 자리만 비켜줘", "Yes, just step out of that spot"),
                 _c("edge_prefer", "아니, 원래 구석이 편해", "No, I like corners"),
                 _c("edge_random", "그냥 손이 갔어", "My hand just went there")]},
    {"id": "Q18", "days": (3, 4), "need": ("idle_return",), "kind": "choice",
     "ko": "같이 지낸 지 며칠 됐는데, 나 아직 어색해 아니면 좀 익숙해졌어?",
     "en": "We've hung out a few days now. Am I still awkward, or getting familiar?",
     "choices": [_c("d3_bond", "볼수록 정들어", "You're growing on me"),
                 _c("d3_bg", "그냥 배경처럼 익숙해졌어", "Familiar, like background"),
                 _c("d3_distract", "가끔 깜짝깜짝 놀라", "Sometimes you startle me")]},
    {"id": "Q19", "days": (7, 9), "need": (), "priority": 2, "kind": "choice",
     "ko": "벌써 일주일이나 같이 있었네. 처음 봤을 때랑 지금이랑 나 좀 달라 보여?",
     "en": "A whole week together already. Do I look different from the first time?",
     "choices": [_c("d7_grow", "처음보다 더 정들었어", "More attached than at first"),
                 _c("d7_fade", "처음엔 신기했는데 이젠 무덤덤해", "Fun at first, kind of numb now"),
                 _c("d7_churn", "슬슬 꺼둘까 고민 중이야", "Thinking about switching you off")]},
    {"id": "Q20", "days": (14, 14), "need": (), "priority": 0, "kind": "choice",
     "ko": "이주일째 안 끄고 데리고 있는 이유가 뭐야? 나 뭐 잘하고 있어?",
     "en": "Two weeks and you haven't turned me off. Why? Am I doing something right?",
     "choices": [_c("d14_company", "화면이 덜 심심해서", "My screen is less boring"),
                 _c("d14_tact", "가끔 반응하는 게 재밌어서", "I like it when you react"),
                 _c("d14_aesthetic", "내 화면 분위기랑 잘 어울려서", "You fit my screen's mood"),
                 _c("d14_inertia", "그냥 끄기 귀찮아서 켜둠", "Too lazy to switch you off")]},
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
