/* 화면 언어. 원문은 그대로 두고(기능 화면은 한국어, 꾸미기 화면은 영어로 쓰여 있다) 보일 때 한 언어로 맞춘다.
   en: 한국어 원문 → 영어 · ko: 영어 원문 → 한국어 · source: 손대지 않음(테스트가 원문을 본다).
   언어는 상태창이 아니라 설정(⋯ 메뉴의 Language)에서 고른다. 표에 없는 문장은 원문 그대로 보인다. */
const RO_LANG = "__RO_LANG__";
const RoI18n = (() => {
  const HAN = /[가-힣]/;
  const KO_EN = {
    // ro pro 확인 카드·배운 것(RO-AUD-108)
    "고른 것 적용": "Apply selected", "고정": "Pin", "고정됨": "Pinned", "고정 풀기": "Unpin", "꺼 둠": "Off", "배움": "Learned",
    "보는 중": "Watching", "지우기": "Erase", "모두 지우기": "Erase all", "정말 모두 지우기": "Yes, erase all",
    "격리": "To holding", "이 Mac 사본 내보내기": "Remove the copy on this Mac",
    "학습 켜기": "Turn on learning", "학습 끄기": "Turn off learning", "먼저 알림 켜기": "Turn on heads-ups", "먼저 알림 끄기": "Turn off heads-ups",
    "되돌리지 못했어요.": "Couldn't undo.", "카드를 열지 못했어요.": "Couldn't open the card.", "배운 것을 읽지 못했어요.": "Couldn't read what ro learned.",
    "아직 배운 것이 없어요.": "Nothing learned yet.", "학습을 켜기 전에는 아무것도 배우지 않아요.": "ro learns nothing until you turn learning on.",
    "격리한 것은 ~/.ro/cleanup/trash에 있고 되돌릴 수 있어요. 이 Mac 사본 내보내기는 iCloud에 남고 다시 내려받을 수 있어요.":
      "Held items stay in ~/.ro/cleanup/trash and can be undone. Removing the copy on this Mac keeps the file in iCloud, and you can download it again.",
    "확장자·시간대·폴더 위치 같은 통계만 이 Mac(~/.ro)에 남겨요. 파일 이름·경로·내용은 남기지 않고, 서로 다른 3일에 보인 것만 배워요.":
      "Only stats like file types, times of day, and folder locations stay on this Mac (~/.ro). File names, paths, and contents are never kept, and ro only learns what it sees on 3 different days.",
    "확장자": "File type", "찾는 종류": "Searched kind", "시간대": "Time of day", "폴더": "Folder", "사라진 폴더": "Missing folder",
    "새벽": "Late night", "오전": "Morning", "오후": "Afternoon", "저녁": "Evening",
    "찾기 헤맴": "Searching around", "옛 판본": "Old version", "용량 부족": "Low space", "설치 파일": "Installer",
    "중복 파일": "Duplicate file", "다운로드 묶음": "Download batch", "도구 전환": "Tool switch",
    "통과": "on track", "표본 부족": "not enough data yet", "M5 목표 미달": "below target", "개정 전으로 되돌리기 검토": "review: may turn heads-ups back",
    "설치 파일 격리": "Hold installer", "압축 원본 격리": "Hold unpacked archive", "중복 정리 카드": "Duplicate cleanup card",
    "정리 후보 보기": "See tidy candidates", "인수인계 보기": "See handoff",
    "같은 이름의 폴더가 풀려 있음": "A folder with a matching name is unpacked",
    "내용이 같은 중복 사본": "Duplicate copy with identical content",
    "확인 카드 · 용량 정리 후보": "Confirm card & space cleanup",
    "용량 정리 후보": "Space cleanup candidates", "이때 같이 본 파일": "Viewed around the same time", "파일 정리 후보": "File tidy candidates",
    "확인 카드로 정리": "Tidy with confirm card", "ro pro 시작 설정": "ro pro setup", "ro pro 시작하기": "Get started with ro pro", "ro가 배운 것 · 먼저 알림": "What ro learned · Heads-ups",
    "배운 것 보기": "View learned", "알림 힌트": "Heads-up hint", "지금 정리할 파일이 없어요": "Nothing to tidy right now",
    "동의를 켜기 전에는 배우거나 먼저 알리지 않아요.": "ro won't learn or nudge until you turn it on.",
    "동의를 켜기 전에는 배우거나 먼저 알리지 않아요. 파일 이름·본문은 남기지 않아요.": "ro won't learn or nudge until you turn it on. File names and contents are never kept.",
    "Finder 이동·열린 문서 감지를 쓰려면 시스템 설정 > 개인정보 보호 및 보안 > 손쉬운 사용에서 ro를 허용해 주세요.": "To detect Finder hops and open documents, allow ro in System Settings > Privacy & Security > Accessibility.",
    "죽은 빌드 폴더·남은 설치 파일·iCloud 사본 정리 카드 열기": "Open space cleanup card (stale builds, installers, iCloud copies)",
    "다운로드 파일 정리 확인 카드 열기(C안 · 저널 V2 되돌리기)": "Open Downloads tidy confirm card (Journal V2 undo)",
    "이름이 맞는 앱이 설치돼 있음": "An app with a matching name is installed",
    "설치 파일을 격리했어요 · 되돌리기는 카드에서": "Moved the installer to holding · undo from the card", "격리하지 못했어요": "Couldn't move it to holding",
    "지금 치울 만한 후보를 찾지 못했어요": "Found nothing worth clearing right now", "Finder에서 보여 주지 못했어요": "Couldn't show it in Finder",
    "카드가 없거나 시간이 지났어요.": "The card is gone or has expired.", "알 수 없는 요청이에요.": "Unknown request.",
    // 건너뜀·거절 이유와 찾은 까닭(서버 문장, 2026-11-25 감사 FA-27)
    "열려 있음": "Open in an app",
    "편집 중": "Being edited",
    "방금 바뀜": "Changed just now",
    "쓰기 권한 없음": "No write permission",
    "잠금 파일": "Lock file",
    "iCloud에만 있음": "Only in iCloud",
    "이미 iCloud에만 있음": "Already only in iCloud",
    "내보내지 못함": "Couldn't remove the copy",
    "다른 볼륨": "On another volume",
    "카드를 연 뒤 파일이 바뀜": "Changed after the card opened",
    "남겨 둔 쪽이 사라지거나 바뀜": "The copy to keep is gone or changed",
    "남겨 둔 쪽을 확인하지 못함": "Couldn't check the copy to keep",
    "압축 안 파일이 모두 풀려 있음(내용 확인)": "Everything inside is unpacked (contents checked)",
    "아직 이 카드를 열 만큼 믿음이 쌓이지 않았어요": "ro hasn't earned enough trust to open this card yet",
    "승인 없이 옮기지 않아요": "Nothing moves without approval",
    "카드가 없거나 이미 적용했어요": "The card is gone or already applied",
    "고른 항목이 없어요": "Nothing selected",
    "모르는 항목이 있어요": "Unknown item",
    "되돌릴 배치가 없어요": "Nothing to undo",
    "지금 확인할 힌트가 없어요.": "No hint to review right now.",
    "ro pro 전용이에요.": "ro pro only.",
    "그 항목을 찾지 못했어요.": "Couldn't find that item.",
    "계획 이후 파일이 바뀜": "Changed since the plan",
    "다른 앱에서 편집 중": "Being edited in another app",
    "루트 최상위의 일반 파일이 아님": "Not a plain file at the top of the folder",
    "남겨 둔 쪽이 사라지거나 바뀜 — 다시 scan 하세요": "The copy to keep is gone or changed. Remake the plan.",
    "iCloud에만 있음 — 내려받지 않고는 확인할 수 없음": "Only in iCloud; can't be checked without downloading",
    "정리 폴더 밖으로 가는 경로": "Would leave the tidy folder",
    "계획에 없는 id": "Not in the plan",
    "원래 루트 밖": "Outside the original folder",
    "원위치에 이미 파일이 있음": "Something is already in its original place",
    "정리 후 내용이 바뀜": "Changed after it was tidied",
    "격리본이 없음": "The held copy is gone",
    "정리된 파일이 없음": "The tidied file is gone",
    "옮긴 뒤 다른 것으로 바뀜": "Replaced after it was moved",
    "원래 자리에 다른 것이 생김": "Something else is in its original place",
    "되돌릴 항목이 없습니다": "Nothing to undo",
    "넘겨줄 기록이나 받을 AI 도구를 이 Mac에서 찾지 못했어요.": "Couldn't find a session to hand off or an AI tool to receive it on this Mac.",
    "넘겨줄 도구와 받을 도구가 같아요.": "The source and target tools are the same.",
    "이 Mac 활동은 넘겨주는 쪽으로만 쓸 수 있어요.": "This Mac's activity can only be a source.",
    "미리 본 인수인계가 아니에요.": "This handoff wasn't previewed.",
    "미리 본 인수인계가 아니에요. /이어가기로 다시 열어 주세요.": "This handoff wasn't previewed. Open it again with /handoff.",
    "작업 폴더를 알아내지 못했어요. 받는 쪽에서 폴더를 직접 알려 주세요.": "Couldn't tell the working folder. Tell the receiving tool yourself.",
    "요청 기록이 없는 세션이에요(다른 에이전트가 시작했을 수 있어요). 목표를 받는 쪽에 직접 알려 주세요.": "This session has no requests (another agent may have started it). Tell the receiving tool the goal yourself.",
    "넘길 최근 활동 기록이 없어요. `ro activity on`(펫 /활동기록)으로 켜 두면 웹 AI에서 하던 일도 넘길 수 있어요.": "No recent activity to hand off. Turn it on with /activity to include web AI work.",
    "웹 AI 대화의 내용은 넘어가지 않아요. 옛 AI에게 '지금까지를 인수인계 글로 정리해 줘'라고 부탁해 그 답도 함께 붙이면 내용까지 이어집니다.": "Web AI conversations aren't included. Ask the old AI to summarize the work and paste that too.",
    "안전 훅 스크립트가 이 ro 설치본에 없어요. `ro update` 후 다시 확인하세요.": "This copy of ro has no safety hook script. Update ro and check again.",
    "~/.claude/settings.json을 JSON으로 읽지 못해 안전 훅은 연결하지 않아요.": "Couldn't read ~/.claude/settings.json as JSON, so the safety hook isn't connected.",
    "입력을 복사했어요": "Copied your input",
    "⌘V로 붙여 넣으세요": "paste with ⌘V",
    "비밀값으로 보이는 부분은 가렸어요": "anything that looked secret was masked",
    "초성 일치": "Initials match",
    "오타 1자 허용": "One-typo match",
    "확장자 일치": "File type matches",
    "Spotlight 확인": "Confirmed by Spotlight",
    "최근 수정순": "Newest first",
    "전에 고른 곳": "Picked here before",
    "자주 쓰는 폴더": "A folder you use often",
    "카드 이력": "Card history",
    "본문 구절이 이름에도 일치": "Phrase is in the name too",
    "이름에 없어 본문까지 확인": "Not in the name, so contents were checked",
    "이름에 일부만 있어 본문까지 확인": "Partly in the name, so contents were checked",
    "본문 일부만 확인(잘림)": "Only part of the contents checked",
    "Spotlight 본문 확인(내려받지 않음)": "Checked via Spotlight (not downloaded)",
    "스크린샷": "Screenshot",
    "범위 내 조건에 맞는 파일 없음": "No matching files in range",
    "확인한 본문에서 일치 없음; 미확인 파일 존재": "No match in the contents checked; some files were not checked",
    "확인한 본문 범위에 일치 구절 없음": "No match in the contents checked",
    "민감정보가 포함된 질문은 검색하지 않습니다.": "ro doesn't search questions that contain secrets.",
    "이름·종류·기간 단서를 입력하세요.": "Give a name, type, or time to go on.",
    "본문 구절을 입력하세요.": "Type a phrase to look for inside files.",
    "Spotlight 사용 불가": "Spotlight unavailable",
    "받은 날짜는 Spotlight가 있어야 확인할 수 있어 수정일로 찾았습니다": "Received dates need Spotlight, so edit dates were used",
    "내려받기 필요 파일 존재": "Some files need downloading",
    "이름이 스크린샷 형식": "Named like a screenshot",
    "비밀번호·열쇠 파일로 보여 기록하지 않았어요.": "Looks like a password or key file, so nothing was logged.",
    "지금 옮기는 중인 정리가 끝난 뒤 다시 되돌려 주세요": "A tidy-up is still running. Undo it once it finishes.",
    "Gemini 앱": "Gemini app",
    // 홈
    "확인할 일": "To review", "확인할 일이 있어요": "Needs your review", "정상 동작 중": "All good",
    "오늘 새로 시작했어요.": "A fresh start today.", "기록이 시작되면 여기에 요약이 표시됩니다": "Your summary shows up here once you log something",
    "보기": "View", "최근 기록": "Recent", "통계": "Stats", "기록": "Logged", "프로젝트": "Projects",
    "눌러서 확인할 일 보기": "Show what needs review", "오늘 종류별": "Today by kind", "오늘 타임라인": "Today's timeline",
    "오늘 아직 기록이 없습니다.": "Nothing logged yet today.", "오늘 아직 아무 일도 없었어요.": "Nothing has happened yet today.",
    "기록된 내역이 없습니다.": "Nothing here yet.", "타임라인에서 전체 보기": "See all in Timeline", "다음: ": "Next: ",
    "이 기록의 분류 바꾸기": "Change this entry's project", "없음": "None",
    // 종류 이름(서버)
    "메모": "Note", "활동": "Activity", "질문": "Question", "평가": "Rating", "펫": "Pet", "펫 시작": "Pet started", "라이선스를 받아 pro로 다시 시작": "Restarted as pro", "라이선스 변경으로 다시 시작": "Restarted after a plan change", "정리": "Tidy", "정리안": "Tidy plan",
    "정리 수정": "Plan edit", "보관함 비움": "Holding emptied", "실행 취소": "Cancelled", "점검": "Check", "요약 전송": "Summary sent",
    "수집": "Collect", "규칙 승인": "Rule approved", "규칙 거절": "Rule rejected", "이름 없음": "Untitled",
    "지도": "Map", "평가 실행": "Eval", "벤치": "Bench", "용량": "Storage", "인수인계": "Handoff", "인수인계 평가": "Handoff rating",
    "새 기록": "new note",
    // 정리 탭
    "다운로드 정리 (승인 전에는 옮기지 않음)": "Tidy Downloads (nothing moves until you approve)",
    "정리안이 없습니다. 먼저 정리안을 만드세요.": "No plan yet. Make a plan first.", "정리안 만들기": "Make a plan",
    "정리안 다시 만들기": "Remake the plan", "되돌리기": "Undo", "파일 목록 보기": "Show files",
    "목록을 불러오지 못했어요. 정리안을 다시 만들어 주세요.": "Couldn't load the list. Remake the plan.",
    "아래 확인 카드에서 승인하면 실행합니다.": "Approve in the card below to run it.",
    "아래 확인 카드에서 승인하면 되돌립니다.": "Approve in the card below to undo it.",
    "지금은 옮기거나 치울 파일이 없습니다.": "Nothing to move or clear right now.",
    "직접 분류하려면 터미널에서": "To sort them yourself, run in Terminal", "로 비울 수 있어요.": " can empty it.",
    "옮기기": "Move", "보관함으로": "To holding",
    "정리안을 만드는 중... (파일은 옮기지 않습니다)": "Making a plan… (no files are moved)",
    "정리안을 새로 만들었습니다.": "Made a new plan.", "정리안을 만들지 못했어요.": "Couldn't make a plan.",
    "서버에 연결하지 못해 정리안을 만들지 못했어요. 다시 시도해 주세요.": "Couldn't reach the server, so no plan was made. Try again.",
    "서버에 연결하지 못했어요. 다시 시도해 주세요.": "Couldn't reach the server. Try again.",
    "서버에 연결하지 못했어요. 실행 여부를 확인한 뒤 다시 시도해 주세요.": "Couldn't reach the server. Check whether it ran, then try again.",
    "서버에 연결하지 못했어요.": "Couldn't reach the server.",
    "문서": "Docs", "재무": "Finance", "계약·서류": "Contracts", "학습·자료": "Study", "표·데이터": "Sheets and data",
    "이미지": "Images", "이미지/스크린샷": "Screenshots", "웹페이지": "Web pages", "압축·설치": "Archives and installers", "기타": "Other",
    "보관함": "Holding", "중복": "Duplicates", "풀린 압축": "Unpacked archives", "옛 버전": "Old versions", "오래됨": "Stale", "직접 지정": "Picked by you",
    // 실행 전 확인
    "실행 전 확인": "Confirm before running", "처리할 파일 전체 목록(스크롤)": "Every file this will touch (scroll)",
    "승인하고 실행": "Approve and run", "취소": "Cancel",
    "대기 중인 쓰기 요청이 없습니다.": "Nothing is waiting for approval.",
    "확인 카드가 바뀌었어요. 지금 보이는 요청을 다시 확인해 주세요.": "The card changed. Check the request shown now.",
    "쓰기 작업을 취소했습니다.": "Cancelled. Nothing was changed.",
    "지원하지 않는 쓰기 요청이라 실행하지 않았어요.": "That request isn't supported, so nothing ran.",
    "이 종류의 치울 후보가 없습니다. 정리안을 먼저 만드세요.": "Nothing of this kind to clear. Make a plan first.",
    "이 카테고리에 옮길 항목이 없습니다. 정리안을 먼저 만드세요.": "Nothing to move in this category. Make a plan first.",
    "되돌릴 정리 기록이 없습니다.": "Nothing to undo.",
    "승인 요청 뒤에 정리안이 바뀌었습니다(파일·이름·위치). 다시 요청하세요.": "The plan changed after you asked (files, names, or places). Ask again.",
    // 안내 카드·입력
    "안내": "What next",
    "기록으로만 남기기": "Just log it", "내 파일에서 이름·내용으로 찾아요": "Searches your files by name and content",
    "내 파일에서 찾기": "Find in my files", "Claude·Codex·Antigravity로 넘겨요": "Hands off to Claude, Codex, or Antigravity",
    "AI로 넘기기": "Hand off to AI", "기록하거나 파일을 찾아보세요 · / 명령": "Log or find a file · / for commands",
    "기록하거나 찾기": "Log or find", "직접 기록": "Logged by you", "끌어다 놓은 텍스트": "Dropped text", "링크": "Link",
    // 팔레트·명령
    "명령 팔레트": "Command palette", "명령을 고르거나 기록·파일 검색어를 쓰세요": "Pick a command, or type to search logs and files",
    "명령 목록": "Commands", "명령": "Commands", "최근 입력": "Recent", "입력": "Typed", "다시": "Again",
    "이동": "move", "실행": "run", "닫기": "close", "고르기": "pick", "완성": "complete",
    "맞는 명령이 없어요 · ↵ 그대로 보내기": "No matching command · ↵ send as typed",
    "지금 한 일 한 줄로 남기기": "Log what you just did in a line", "내용": "text",
    "내 파일 찾기 (이름·내용·기간)": "Find my files (name, content, date)", "검색어": "search terms",
    "지난 기록에서 검색": "Search past logs", "오늘 요약 보기": "See today's summary", "오늘 뭐 했지?": "What did I do today?",
    "흩어진 기록을 프로젝트별로 분류 (파일 정리는 '정리' 탭)": "Sort loose logs into projects (file tidying is on the Organize tab)",
    "집중 모드 켜고 끄기": "Turn focus mode on or off",
    "활동 기록 켜기·끄기·상태 (앞 앱·웹 AI 탭 제목만)": "Activity log on, off, or status (front app and web AI tab titles only)",
    "Claude·Codex·Antigravity 연결 상태": "Claude, Codex, and Antigravity connections",
    "하던 작업을 다른 AI로 인수인계 (예: /이어가기 agy claude)": "Hand work off to another AI (e.g. /handoff agy claude)",
    "원래 도구 받을 도구": "from-tool to-tool",
    "Claude Code로 넘기기 (클립보드 + 앱 열기)": "Hand off to Claude Code (clipboard, then open the app)",
    "Codex로 넘기기 (클립보드 + 앱 열기)": "Hand off to Codex (clipboard, then open the app)",
    "Antigravity로 넘기기 (클립보드 + 앱 열기)": "Hand off to Antigravity (clipboard, then open the app)",
    // 기록 토스트
    "기록했어요": "Logged", "기록하지 못했어요": "Couldn't log that", "기록하지 못했어요.": "Couldn't log that.",
    "기록하지 못했어요(서버 연결 실패). 입력은 그대로 남겨 두었어요.": "Couldn't log that (no server connection). Your text is still in the box.",
    "프로젝트 분류": "Project", "분류 없음": "No project", "분류": "Project", "분류 바꾸기": "Change project",
    "분류 없음으로 저장했어요": "Saved with no project", "저장하지 못했어요 — 다시 골라 주세요": "Couldn't save. Pick again.",
    "내용을 보고 Ro가 골랐어요": "ro picked this from the text", "분류를 골라주세요": "Pick a project",
    "되돌렸어요": "Undone", "되돌리지 못했어요": "Couldn't undo", "놓으면 기록해요": "Drop to log it", "집중 모드": "Focus mode",
    "알 수 없는 프로젝트예요.": "That project isn't known.", "해당 기록을 찾을 수 없어요.": "Couldn't find that entry.",
    "올바른 링크가 아니에요.": "That isn't a valid link.", "읽을 수 있는 텍스트가 없어요.": "There's no readable text.",
    "지원하지 않는 종류예요.": "That kind isn't supported.",
    // 회상
    "메모로 저장": "Save as a note", "답변 메모": "Answer note", "기록에 없어요.": "Not in your logs.",
    "기록에 없는 건 지어내지 않아요": "ro doesn't make up what isn't logged", "어제 뭐 했지?": "What did I do yesterday?",
    "이번 주 뭐 했지?": "What did I do this week?",
    // 파일 찾기
    "내려받기 필요": "Needs download", "Finder에서 보기": "Show in Finder", "열기  ↵": "Open  ↵", "열기": "Open",
    "찾는 중…": "Searching…", "이름·종류·기간을 먼저 보고, 없으면 내용까지 봐요.": "Checks name, type, and date first, then content.",
    "찾지 못했어요": "Couldn't search", "다시 시도해 주세요.": "Try again.", "내용까지 보고 찾았어요": "Found by looking inside files",
    "이름도 내용도 못 찾았어요": "No match by name or content", "못 찾았어요": "No match", "내용까지 보기": "Look inside files",
    "찾은 파일": "Files found", "원하는 파일이 없어요": "It's not here", "원하는 파일이 없었나요?": "Wasn't it here?",
    "찾던 파일 경로": "Path of the file you wanted",
    "찾던 파일 경로 (Finder에서 선택 후 ⌥⌘C로 복사)": "Path of the file you wanted (select it in Finder, then ⌥⌘C)",
    "알려 주기": "Tell ro", "목록에 없던 파일이에요. 기억했어요.": "That file wasn't in the list. Noted.",
    "알려 주시면 다음부터 더 잘 찾아요. 기록은 이 컴퓨터에만 남아요.": "Telling ro helps it find better next time. This stays on your Mac.",
    "고른 걸 기억하면 찾던 파일을 알려 줄 수 있어요. (지금은 꺼져 있어요)": "With remembering on, you can tell ro which file you wanted. (It's off now)",
    "기억하기 켜기": "Turn on remembering", "고른 걸 기억할까요?": "Remember what you pick?",
    "찾은 뒤 어떤 결과를 열었는지만 기록해서, 자주 쓰는 폴더나 내가 부르는 말을 배워요.": "ro notes only which result you opened, to learn your usual folders and wording.",
    "질문 원문과 파일 내용은 저장하지 않아요": "Your question and file contents aren't saved",
    "이 컴퓨터 밖으로 나가지 않아요": "Nothing leaves this Mac",
    "언제든 끄고 지울 수 있어요 (ro find-signals off · clear)": "Turn it off or clear it anytime (ro find-signals off · clear)",
    "나중에": "Not now", "배운 건 제안으로만 보여 줘요. 승인한 것만 반영돼요.": "What ro learns is only suggested. Only what you approve is used.",
    "기억하기를 켰어요": "Remembering is on", "켜지 못했어요": "Couldn't turn it on",
    "끄기: ro find-signals off · 지우기: ro find-signals clear": "Off: ro find-signals off · Clear: ro find-signals clear",
    "Finder에서 보여 드렸어요": "Shown in Finder", "열었어요": "Opened",
    "찾을 파일을 말해 주세요.": "Say which file to find.", "검색 범위 또는 본문 색인을 확인하지 못했어요.": "Couldn't check the search scope or content index.",
    "검색한 지 오래돼서 목록이 사라졌어요. 다시 찾아 주세요.": "That search is too old. Search again.",
    "화면에 표시된 번호가 아니에요.": "That number isn't on screen.", "그 파일은 이제 없거나 열 수 없는 위치예요.": "That file is gone or can't be opened from there.",
    "iCloud에서 아직 내려받지 않은 파일이에요. Finder에서 보기로 내려받아 주세요.": "That file isn't downloaded from iCloud yet. Use Show in Finder to download it.",
    "파일을 열지 못했어요.": "Couldn't open the file.", "기억하기가 꺼져 있어요.": "Remembering is off.",
    "번호가 올바르지 않아요.": "That number isn't valid.", "파일 경로를 확인해 주세요.": "Check the file path.",
    "설정을 저장하지 못했어요.": "Couldn't save the setting.",
    // 기록 분류
    "확인 필요": "Needs a pick", "적용하기": "Apply", "적용하지 못했어요": "Couldn't apply",
    "적용해도 24시간 안에 한 번에 되돌릴 수 있어요": "You can undo this in one step within 24 hours", "이렇게 묶을게요": "Here's the grouping",
    "적용할 변경이 없어요.": "Nothing to apply.", "되돌릴 정리가 없어요.": "Nothing to undo.",
    "24시간이 지나 되돌릴 수 없어요.": "It's been over 24 hours, so this can't be undone.",
    // AI 도구 연결
    "AI 도구 연결": "Connect AI tools", "닫기 (Esc)": "Close (Esc)", "입력창에서": "In the input, type", "/claude 질문": "/claude question",
    "으로 바로 넘기기": " to hand off right away", "규칙 원본": "Rules source", "규칙 연결": "Rules linked", "따로 쓰는 규칙": "Own rules",
    "규칙 없음": "No rules", "안전 훅": "Safety hook", "안전 훅 없음": "No safety hook", "안전 훅 갱신 필요": "Safety hook needs update",
    "안전 훅 작동 안 함": "Safety hook not working", "공통 규칙 원본:": "Shared rules source:", "· 바꾸려면 터미널에서": "· to change it, run in Terminal",
    "ro connect --source 파일": "ro connect --source FILE", "설치된 도구는 모두 연결돼 있어요.": "Every installed tool is connected.",
    "승인하고 연결": "Approve and connect", "연결하지 못했어요": "Couldn't connect", "/연결에서 상태를 다시 볼 수 있어요": "See the status again with /connect",
    "연결할 항목": "To connect", "되돌리기는 ro가 넣은 줄·훅·링크만 빼요. 그 뒤에 바뀐 설정은 그대로 둬요.": "Undo removes only the lines, hooks, and links ro added. Later changes stay.",
    "확인하는 중…": "Checking…", "넘기기": "Hand off", "명령 복사": "Copy command", "앱": "App", "앱 없음": "No app",
    "응용 프로그램 폴더에 없음": "Not in Applications", "터미널에서 실행 가능": "Runs in Terminal", "PATH에 없음": "Not on PATH", "규칙": "Rules",
    "위험한 명령 문자열을 찾아 승인을 묻는 보조 장치(모든 우회를 막지는 못함)": "A helper that spots risky commands and asks first (it can't catch everything)",
    "넘기지 못했어요": "Couldn't hand off", "터미널에 붙여 넣을 명령을 복사했어요": "Copied a command to paste in Terminal",
    "터미널에서 ⌘V 후 ↵": "In Terminal, ⌘V then ↵", "입력을 복사했어요 · ⌘V로 붙여 넣으세요": "Copied your text · paste with ⌘V",
    "· 비밀값으로 보이는 부분은 가렸어요": "· parts that look like secrets are masked",
    "공통 규칙 원본이 정해지지 않아 규칙은 연결하지 않아요.": "No shared rules source is set, so rules aren't linked.", "로 정하세요.": " sets it.",
    "안전 훅은 위험한 명령 문자열을 찾는 보조 장치예요. 모든 우회를 막지는 못해요.": "The safety hook spots risky commands. It can't catch everything.",
    "알 수 없는 도구예요.": "That tool isn't known.", "클립보드에 넣지 못했어요.": "Couldn't copy to the clipboard.",
    "그사이 상태가 바뀌었어요. 다시 확인해 주세요.": "Things changed meanwhile. Check again.", "되돌릴 연결이 없어요.": "No connection to undo.",
    "Antigravity는 이미 따로 쓰는 전역 규칙이 있어 그대로 둬요.": "Antigravity already has its own global rules, so they stay.",
    // 활동 기록
    "활동 기록 상태를 읽지 못했어요.": "Couldn't read the activity log status.", "꺼짐": "Off", "멈춤": "Paused",
    "켜짐 · 멈춰 있음": "On · paused", "켜짐": "On", "끄기": "Turn off", "다시 켜기": "Resume", "1시간 멈춤": "Pause 1 hour", "켜기": "Turn on",
    "앞 앱과 웹 AI 탭 제목만 이 Mac에 7일 남겨요. 키 입력·화면·메신저·비밀번호 앱은 남기지 않아요.": "Keeps only front-app and web AI tab titles on this Mac for 7 days. No keystrokes, screens, messengers, or password apps.",
    "브라우저 탭을 못 읽어요: 시스템 설정 > 개인정보 보호 및 보안 > 자동화에서 허용하세요.": "Can't read browser tabs. Allow it in System Settings › Privacy & Security › Automation.",
    // 인수인계
    "인수인계를 만들지 못했어요": "Couldn't make the handoff",
    "이 폴더로 새 세션을 열면 자동으로 이어받아요 · 채팅이면 ⌘V": "Open a new session in this folder and it picks up · in chat, ⌘V",
    "작업 폴더에서 ⌘V 후 ↵": "In the work folder, ⌘V then ↵", "인수인계 문서를 복사했어요 · 새 대화에 ⌘V": "Copied the handoff · paste into a new chat with ⌘V",
    "넘길 문서 본문": "Handoff text", "내용 보기": "Show text", "본문을 불러오지 못했어요.": "Couldn't load the text.", "내용 접기": "Hide text",
    "· 비밀값은 가림": "· secrets masked", "이 작업이 아니면 다른 세션:": "Not this work? Other sessions:", "반대로": "Reverse",
    "작업 폴더 모름": "work folder unknown",
    // 라이선스·결제 (서버 응답 → 영어)
    "아직 pro가 아니에요.": "Not pro yet.",
    "pro 정보가 비어 있어요.": "The pro record is empty.",
    "이 pro는 다른 Mac에서 샀어요. 산 Mac에서만 쓸 수 있어요.": "This pro was bought on another Mac. It works only on that Mac.",
    "자동 구매가 아직 준비되지 않았어요. 잠시 뒤 다시 시도해 주세요.": "Online checkout isn't ready yet. Please try again shortly.",
    // UX v3 친근한 일상어 → 영어 (EN 모드 대응)
    "일단 적어두거나, 생각나는 단어만 쳐보세요": "Jot a quick note, or type any word you remember",
    "비우기": "Clear",
    "살펴볼 일": "Worth a look", "잠깐 살펴봐 주세요": "Take a quick look",
    "방금 보고 있던 것들": "Just looking at", "한눈에 넓게 보기 ⇥": "Open wide map ⇥",
    "다운로드 폴더에 치울 파일이 쌓였어요": "Files ready to tidy in Downloads", "살펴보기 ›": "Review ›",
    "그대로 메모해 둘게요 ↵": "Save as a note ↵",
    "이런 파일을 찾았어요": "Found these for you", "같이 본 파일까지 보기 ⇥": "See paired files too ⇥",
    "찾은 파일과 메모": "Matching files and notes",
    "비슷한 파일은 없어요. Enter를 누르면 메모로 남겨둘게요": "No similar files. Press Enter to save this as a note.",
    "메모해 뒀어요": "Saved your note", "방금 메모 지우기": "Undo note",
    "방금 남긴 메모를 지웠어요": "Removed that note",
    "놓으면 메모해 둘게요": "Drop to save as a note",
    "아직 열어본 파일이나 남겨둔 메모가 없어요": "No recent files or notes yet",
    "종류와 시점 필터": "Filter by time and kind",
    "전체": "All", "오늘·어제": "Today & yesterday", "문서·PDF": "Docs & PDF",
    "표·견적서": "Sheets", "사진 속 글자": "Text in images", "내 메모": "My notes",
    "작게 접기 (Esc)": "Collapse (Esc)", "맥락 검색 결과": "Context search results",
    "필요한 파일을 골라보세요": "Select what you need",
    "· 민감한 번호는 알아서 가려둘게요": "· sensitive numbers are masked automatically",
    "바로 열기": "Open", "복사해 두기": "Copy for pasting",
    "클립보드에 복사해 뒀어요 (열려 있는 앱은 그대로예요)": "Copied to clipboard (your active app stays right where it is)",
    "복사할 항목을 먼저 골라 주세요": "Pick at least one item to copy first",
    "이렇게 찾았어요": "Why this matched", "살짝 미리 보기": "Quick preview",
    "Finder에서 위치 보기": "Show in Finder",
    "왼쪽에서 파일이나 메모를 고르면 내용을 살짝 보여드릴게요": "Pick a file or note on the left to preview it here",
    "내가 적어둔 메모": "Saved in my notes",
    "← 뒤로": "← Back",
    "다운로드 폴더를 깔끔하게 치워둘까요?": "Tidy up your Downloads folder?",
    "삭제 없이 이동만 해요": "Moves only, nothing deleted",
    "깔끔하게 치워뒀어요": "All tidied up",
    "마음에 안 들면 지금 바로 원래 자리에 돌려놓을게요": "Changed your mind? Put everything right back in one click",
    "원래대로 되돌리기 ↺": "Put it all back ↺",
    "확실한 파일만 골라봤어요. 옮긴 뒤에도 버튼 한 번이면 바로 되돌릴 수 있어요.": "Picked only the sure ones. You can undo in one click anytime.",
    "체크를 뺀 파일은 원래 자리에 그대로 남아요": "Unchecked files stay right where they are",
    "한 번에 치우기": "Tidy in one click",
    "지금 다운로드 폴더에 바로 치울 파일이 없어요": "Downloads is already clean — nothing to move right now",
    "어떤 파일인지 보기": "See files", "파일 목록 접기": "Hide files",
    "바로 지우지 않고 임시 보관함에 안전하게 치워둘게요": "Safely moved to temporary holding — nothing is deleted right away",
    "임시 보관함": "Temporary holding", "비어 있어요": "Empty",
    "2초 꾹 눌러 완전히 비우기": "Hold 2s to empty permanently",
    "실수로 지워지지 않게 일주일이 지난 파일만 2초 동안 꾹 누를 때 비워져요": "Only files older than 7 days are emptied when you hold for 2 full seconds",
    "끝까지 꾹 누르면 비워져요. 지금은 아무것도 지우지 않았어요.": "Hold all the way for 2 seconds to empty. Nothing was deleted.",
    "꾹 누르는 중…": "Keep holding…",
    "폴더 전체 지도": "Folder space map",
    "폴더 용량 지도": "Folder space map",
    "내용이 조금 달라 자동 정리에서 뺐어요. 같이 치울 사진만 직접 골라 주세요":
      "Left out of automatic tidy since they differ slightly. Check only the photos you want to move to holding.",
    "다운로드 정리": "Downloads tidy",
    "다운로드 정리 다시 켜기": "Turn Downloads tidy back on",
    "비슷한 사진": "Similar photo",
    "폴더": "Folders",
    "복사한 것": "Copied",
    "클립보드": "Clipboard",
    "고정해 둔 클립보드 항목": "Pinned clipboard item",
    "이 Mac에서 복사해 둔 항목": "Copied on this Mac",
    "복사 기록을 모두 지웠어요": "Cleared clipboard history",
    "클립보드에서 지웠어요": "Removed from clipboard",
    "클립보드에 고정해 뒀어요": "Pinned in clipboard",
    "고정을 풀었어요": "Unpinned",
    "클립보드 기억 켜짐": "Clipboard history turned on",
    "클립보드 기억 꺼짐": "Clipboard history turned off",
  };
  const T = (s) => text(s);
  const SINGULAR = {
    duplicates: "duplicate",
    "unpacked archives": "unpacked archive",
    "old versions": "old version",
  };
  const kindWord = (l, n) => {
    const w = T(l).toLowerCase();
    return +n === 1 ? (SINGULAR[w] || w) : w;
  };
  const KO_EN_RULES = [
    // 찾기 근거·미리보기·비슷한 사진(2026-11-29 감사 P2-3)
    [/^받은 출처 '(.+)'$/, "Downloaded from '$1'"],
    [/^사진 내용: (.+)$/, "Photo content: $1"],
    [/^(.+) \((.+) · (.+) 와 비슷함\)$/, "$1 ($2 · similar to $3)"],
    [/^(.+) 와 비슷함$/, "Similar to $1"],
    // ro pro 확인 카드·배운 것(RO-AUD-108). 일반 규칙보다 먼저 본다
    [/^확실한 것 (\d+)개( \(선택됨\))?$/, (m, n, s) => `Sure ${n}${s ? " (selected)" : ""}`],
    [/^아마도요 (\d+)개 — 직접 골라 주세요$/, "Maybe $1 — pick them yourself"],
    [/^옮김 (\d+)건 · 사본 내보냄 (\d+)건(?: · 건너뜀 (\d+)건(?:: (.+))?)?$/, (m, a, b, k, why) => `Moved ${a} · removed ${b} local copies${k ? ` · skipped ${k}${why ? `: ${why.split(", ").map(T).join(", ")}` : ""}` : ""}`],
    [/^되돌렸어요 · 파일 (\d+)개 제자리로(?: · 바뀐 것 (\d+)개는 그대로)?$/, (m, n, k) => `Undone · ${n} back in place${k ? ` · ${k} changed since were left alone` : ""}`],
    [/^학습 (켜짐|꺼짐) · 먼저 알림 (켜짐|꺼짐)( · 손쉬운 사용 권한 필요)?$/, (m, a, b, x) => `Learning ${a === "켜짐" ? "on" : "off"} · heads-ups ${b === "켜짐" ? "on" : "off"}${x ? " · needs Accessibility permission" : ""}`],
    [/^ro가 배운 것 · 학습 (켜짐|꺼짐) · 먼저 알림 (켜짐|꺼짐)$/, (m, a, b) => `What ro learned · learning ${a === "켜짐" ? "on" : "off"} · heads-ups ${b === "켜짐" ? "on" : "off"}`],
    [/^학습 (켜짐|꺼짐) · 먼저 알림 (켜짐|꺼짐)( · 손쉬운 사용 권한 필요)?$/,
      (m, a, b, ax) => `Learning ${a === "켜짐" ? "on" : "off"} · heads-ups ${b === "켜짐" ? "on" : "off"}${ax ? " · Accessibility needed" : ""}`],
    [/^(.+) 앱이 설치돼 있어요 · (.+) 남음$/, "$1 is installed · $2 left behind"],
    [/^시동 디스크 남은 공간 (\S+)GB$/, "$1 GB free on startup disk"],
    [/^다운로드에 새 파일 (\d+)개가 들어왔어요$/, "$1 new files arrived in Downloads"],
    [/^(.+) 압축이 이미 풀려 있어요$/, "$1 is already unpacked"],
    [/^다운로드에 중복 사본 (\d+)개가 있어요$/, "$1 duplicate copies in Downloads"],
    [/^(.+)에서 (.+)\(으\)로 도구를 바꿨어요$/, "Switched from $1 to $2"],
    [/^2분 동안 폴더를 (\d+)번 오가셨어요$/, "Switched folders $1 times in 2 minutes"],
    [/^같은 폴더에 더 새 판이 있어요 · (.+)$/, "Newer version in the same folder · $1"],
    [/^먼저 알림 30일: (\d+)번 · 도움 (\S+) · 끄기 (\S+) · (.+?)(?: · 1단계로 낮춘 유형 (.+))?$/,
      (m, n, a, b, v, d) => `Heads-ups, 30 days: ${n} · helped ${a} · turned off ${b} · ${T(v)}${d ? ` · now shown as a look only: ${d.split(", ").map(T).join(", ")}` : ""}`],
    [/^(.+) 다시 켜기$/, (m, t) => T(t) === t ? m : `Turn ${T(t).toLowerCase()} back on`],
    [/^(\d+)일$/, (m, n) => +n === 1 ? "1 day" : `${n} days`],
    [/^(.+?) · (\d+)개 · (.+)$/, (m, t, n, b) => T(t) === t ? m : `${T(t)} · ${n} · ${b}`],
    [/^(.+) · (\d+)일 안 바뀜 · 다시 만들 수 있음$/, "$1 · unchanged for $2 days · can be rebuilt"],
    [/^(\d+)일 안 씀 · iCloud에 남고 이 Mac 사본만 내보냄$/, "Unused for $1 days · stays in iCloud, only the copy on this Mac is removed"],
    [/^(.+) 설치됨$/, "$1 installed"],
    [/^지난번에 끝나지 않은 정리 (\d+)건을 되돌렸어요$/, "Undid $1 unfinished tidy-ups from last time"],
    [/^오늘 (\d+)건 기록했어요\.$/, "$1 logged today."],
    [/^마지막 기록 (\S+) · (.+)$/, (m, t, h) => `Last at ${t} · ${T(h)}`],
    [/^외 (\d+)건$/, "and $1 more"], [/^(\d+)건$/, "$1"], [/^(\d+)개$/, "$1"],
    [/^타임라인에서 전체 보기 \((\d+)건\)$/, "See all in Timeline ($1)"],
    [/^분류: (.+)$/, (m, p) => `Project: ${T(p)}`],
    [/^이전 (\d+)건은 터미널의 ro log에서 볼 수 있어요$/, "$1 earlier entries are in ro log (Terminal)"],
    [/^(.+) 파일 목록$/, (m, l) => `Files in ${T(l)}`],
    [/^옮길 파일 (\d+)개(?: · 치울 후보 (\d+)개\((.+?)\))? — 줄을 누르면 파일 목록이 펼쳐져요\. 옮기기는 승인 뒤에 실행됩니다\.$/,
      (m, a, b, c) => `${a} to move${b ? ` · ${b} to clear (${c})` : ""}. Click a row to see its files. Nothing moves until you approve.`],
    [/^치울 후보 (\d+)개\((.+?)\) — 줄을 누르면 파일 목록이 펼쳐져요\. 옮기기는 승인 뒤에 실행됩니다\.$/,
      "$1 to clear ($2). Click a row to see its files. Nothing moves until you approve."],
    [/^최근 10분 안에 받거나 고친 파일 (\d+)개는 아직 쓰는 중일 수 있어 건너뛰었어요\.$/,
      (m, n) => `Skipped ${n} ${+n === 1 ? "file" : "files"} from the last 10 minutes. You may still be using ${+n === 1 ? "it" : "them"}.`],
    [/^(?:분류가 애매한|검토가 필요한) (\d+)개는 옮기지 않아요$/,
      (m, n) => `${n} ${+n === 1 ? "file needs" : "files need"} review (won't be moved)`],
    [/^보관함에 (.+) 보관 중\. 7일 지난 것은 터미널에서$/, "$1 in holding. After 7 days, in Terminal"],
    [/^되돌리기 · (\S+ \S+) (\d+)개$/, "Undo · $1 ($2)"],
    [/^(.+?) (\d+)개를 보관함으로\(지우지 않음, 되돌리기 가능\) — 승인 카드에서 한 번 더 확인합니다$/,
      (m, l, n) => `Send ${n} ${kindWord(l, n)} to holding (not deleted, can be undone). You confirm once more in the card.`],
    [/^(.+?) (\d+)개 옮기기 — 승인 카드에서 한 번 더 확인합니다$/, (m, c, n) => `Move ${n} in ${T(c)}. You confirm once more in the card.`],
    [/^(.+?) (\d+)개 · (\S+)$/, (m, l, n, s) => T(l) === l ? m : `${T(l)} · ${n} · ${s}`],
    [/^(.+?) (\d+)개$/, (m, c, n) => T(c) === c ? m : `${T(c)} · ${n}`],
    [/^알림 (\d+)건 모아둠$/, "$1 notifications held"],
    [/^(.+)\(으\)로 저장했어요$/, "Saved to $1"],
    [/^(.*) 기록이라 오늘 타임라인에는 없어요\.$/, (m, d) => `That's from ${d === "다른 날" ? "another day" : d}, so it isn't in today's timeline.`],
    [/^근거 줄에 저장된 내용이 모두 보여요\. 그날 요약: 터미널에서 (.+)$/, "The evidence row shows everything saved. That day's summary, in Terminal: $1"],
    [/^근거 · 기록 (\d+)건$/, "Evidence · $1 logged"], [/^기록 (\d+) 열기$/, "Open entry $1"],
    [/^↳ 비슷한 파일 · (.+?)( · 수정 (.+))?$/, (m, n, _, d) => `↳ Similar file · ${n}${d ? ` · edited ${d}` : ""}`],
    [/^후보 (\d+)개를 찾았어요$/, "Found $1 candidates"], [/^나머지 (\d+)개 보기$/, "Show $1 more"],
    [/^(\d+)ms · Downloads · Documents · Desktop · iCloud Drive 안에서만 찾아요\. 비밀 파일은 보지 않아요\.$/,
      "$1ms · Searches only Downloads, Documents, Desktop, and iCloud Drive. Secret files are skipped."],
    [/^목록 (\d+)번에 있었어요\. 기억했어요\.$/, "It was number $1 in the list. Noted."],
    [/^이름 전체 '(.+)' 일치(.*)$/, (m, q, r) => `Whole name matches '${q}'${tail(r)}`],
    [/^이름이 '(.+)'(?:으로|로) 시작(.*)$/, (m, q, r) => `Name starts with '${q}'${tail(r)}`],
    [/^이름에 '(.+)' 포함(.*)$/, (m, q, r) => `Name contains '${q}'${tail(r)}`],
    [/^(\d+)건 골라주기$/, "$1 to pick"], [/^(.+) 분류$/, (m, a) => a.length > 40 ? m : `Project for ${a}`],
    [/^적용했어요 · (\d+)건$/, "Applied · $1"], [/^되돌렸어요 · (\d+)건(?: · 그사이 바뀐 (\d+)개는 그대로 둠)?$/, (m, n, k) => `Undone · ${n}${k ? ` · ${k} changed since were left alone` : ""}`],
    [/^기록 (\d+)건 → 프로젝트 (\d+)개\. 아직 아무것도 바뀌지 않았어요\.$/, "$1 entries → $2 projects. Nothing has changed yet."],
    [/^(.+) 기록 찾아줘$/, "Search logs for $1"], [/^(.+)을\(를\) 써 주세요$/, (m, h) => `type ${T(h)}`],
    [/^(.+), 연결할 항목 (\d+)개$/, "$1, $2 to connect"], [/^연결했어요 · (\d+)건$/, "Connected · $1"],
    [/^연결할 항목 (\d+)개 · 아직 아무것도 바뀌지 않았어요$/, "$1 to connect · nothing has changed yet"],
    [/^넘길 내용: “(.*)”$/, "To hand off: “$1”"], [/^(.+) 로 넘기기$/, "Hand off to $1"], [/^(.+)로 넘기기$/, "Hand off to $1"], [/^(.+) 열기$/, "Open $1"],
    [/^(.+)을\(를\) 열었어요$/, "Opened $1"], [/^(.+) 앱을 열었어요$/, "Opened $1"], [/^(.+) 앱을 열지 못했어요$/, "Couldn't open $1"],
    [/^(.+)이\(가\) 이 Mac에 없어요\.$/, "$1 isn't on this Mac."], [/^(.+)을\(를\) 열지 못했어요\.$/, "Couldn't open $1."],
    [/^안전 훅 등록: 비밀값 차단·파괴적 명령 승인 \(스크립트는 (.+)에 복사\)$/, "Add the safety hook: blocks secrets, asks before destructive commands (script copied to $1)"],
    [/^갈아타기 훅 등록: 다른 AI에서 넘긴 작업을 Claude Code 새 세션이 붙여 넣기 없이 이어받음\(같은 폴더·24시간·한 번만, 스크립트는 (.+)에 복사\)$/,
      "Add the handoff hook: a new Claude Code session picks up work from another AI without pasting (same folder, 24 hours, once; script copied to $1)"],
    [/^활동 기록 · (.+)$/, (m, s) => `Activity log · ${T(s)}`],
    [/^시험 (\d+)일째 \/ 14일 · 최근 활동이 들어간 인수인계 (\d+)번 · 평가 ok (\d+) \/ miss (\d+)$/, "Trial day $1 of 14 · $2 handoffs used recent activity · rated ok $3 / miss $4"],
    [/^(.+) → (.+) 인수인계$/, "Handoff: $1 → $2"], [/^자동 선택 · (.+)$/, (m, w) => `Picked automatically · ${T(w)}`],
    [/^마지막 활동 (.+?) · (.+)$/, (m, u, c) => `Last active ${u} · ${T(c)}`],
    [/^남은 할 일 (\d+) · 요청 (\d+) · 바꾼 파일 (\d+) · 명령 (\d+) · 산출물 (\d+) · (\d+)자$/, "To-dos $1 · requests $2 · files changed $3 · commands $4 · outputs $5 · $6 chars"],
    [/^(.+) (\S+) 세션으로 바꾸기: (.+)$/, "Switch to the $1 session from $2: $3"], [/^(.+) → (.+)로 바꾸기$/, "Switch to $1 → $2"],
    [/^(.+) \(요청 (\d+)\)$/, "$1 ($2 requests)"],
    // 서버 문장
    [/^파일 정리: (.+?) (\d+)건을 (.+)로 옮기고 이름을 바꿉니다\.$/, (m, c, n, d) => `Tidy: move ${n} in ${T(c)} to ${d} and rename them.`],
    [/^(.+?) (\d+)건\((.+?)\)을 보관함\((.+?)\)으로 옮깁니다\. 지우지 않고, 되돌릴 수 있어요\.$/,
      (m, l, n, s, d) => `Send ${n} ${kindWord(l, n)} (${s}) to holding (${d}). Nothing is deleted, and you can undo it.`],
    [/^(\S+ \S+)에 정리한 (\d+)건을 원래 이름·위치로 되돌립니다\.$/,
      (m, when, n) => +n === 1 ? `Put the 1 file tidied at ${when} back to its original name and place.` : `Put the ${n} files tidied at ${when} back to their original names and places.`],
    [/^(.+?) (\d+)건 격리 \(되돌리기 가능, 삭제 아님\)(?:, 건너뜀 (\d+)건)?$/,
      (m, l, n, k) => `${n} ${kindWord(l, n)} sent to holding (can be undone, not deleted)${k ? `, ${k} skipped` : ""}`],
    [/^(.+?) (\d+)건 이동 \(되돌리기 가능\)(?:, 건너뜀 (\d+)건)?$/, (m, c, n, k) => `Moved ${n} in ${T(c)} (can be undone)${k ? `, ${k} skipped` : ""}`],
    [/^(\d+)건을 원래 자리로 되돌림(?:, 건너뜀 (\d+)건)?$/, (m, n, k) => `Put ${n} back${k ? `, ${k} skipped` : ""}`],
    [/^정리 (\d+)건$/, "Tidied $1"], [/^정리안 (\d+)건$/, (m, n) => `Plan with ${n} ${+n === 1 ? "file" : "files"}`], [/^되돌림 (\d+)건$/, "Put back $1"],
    [/^보관함 (\d+)$/, "Holding $1"], [/^(.+) — 링크 저장$/, "$1 · link saved"], [/^(.+) — 요약 (\d+)줄 추출$/, "$1 · $2 lines kept"],
    [/^권한 과다 (\S+): (.+)$/, "Permissions too open ($1): $2"],
    [/^(\d+)건을 찾았어요\.$/, "Found $1."],
    [/^\+ (.+)$/, (m, h) => T(h) === h ? m : `+ ${T(h).toLowerCase()}`],
    [/^([✓–]) (.+)$/, (m, a, b) => T(b) === b ? m : `${a} ${T(b)}`],
    // '문서 2 · 보관함 1' 같은 종류별 건수: 모든 조각이 아는 이름일 때만
    [/^.+ \d+( · .+ \d+)*$/, (m) => {
      const parts = m.split(" · ").map(p => p.match(/^(.+) (\d+)$/));
      return parts.every(p => p && T(p[1]) !== p[1]) ? parts.map(p => `${T(p[1])} ${p[2]}`).join(" · ") : m;
    }],
    // '메모 · 본문' 같은 종류 머리말: 아는 종류일 때만. 뒤는 서버 요약이면 번역되고 사용자가 쓴 말이면 그대로다
    [/^(\S+(?: \S+)?) · (.+)$/, (m, k, r) => T(k) === k ? m : `${T(k)} · ${T(r)}`], [/^최근 (\d+)건만 근거로 보여 줘요\.$/, "Showing only the latest $1 as evidence."],
    [/^pro 사용 중 · (\d{4}-\d{2}-\d{2})까지$/, "Pro active · until $1"],
    [/^pro 정보가 깨졌어요\(.+\)\.$/, "The pro record is damaged."],
    [/^ro를 업데이트해야 pro를 켤 수 있어요\(.+\)\.$/, "Update ro to turn on pro."],
    [/^pro 기간이 (\d{4}-\d{2}-\d{2})에 끝났어요\. 구독을 갱신하면 저절로 다시 켜져요\.$/, "Pro ended on $1. Renew your subscription and it turns on again by itself."],
    [/^실행 전 확인이 필요해요: (.+)$/, (m, t) => `Needs your OK: ${T(t)}`], [/^오늘 (\d+)건 기록 · 프로젝트 (\d+)개$/, "$1 logged today · $2 projects"],
    [/^기록 중\.\.\. \((.+)\)$/, (m, t) => `Logging… (${T(t)})`], [/^기록하고, 풀어냈습니다\.$/, "Logged and settled."],
    [/^대화 기록을 이 Mac에서 찾지 못했어요\.$/, "No sessions found on this Mac."],
    [/^(.+) 대화 기록을 이 Mac에서 찾지 못했어요\.$/, "No $1 sessions found on this Mac."],
    [/^(.+)는 대화 기록이 이 Mac에 남지 않아 받는 쪽으로만 쓸 수 있어요\.$/, "$1 keeps no sessions on this Mac, so it can only receive."],
    [/^이 (.+) 세션은 열기만 하고 대화가 없어 넘길 내용이 없어요\. 다른 세션을 고르세요\.$/, "This $1 session has nothing in it to hand off. Pick another."],
    [/^이 (.+) 세션에서 넘길 내용을 읽지 못했어요\..*$/, "Couldn't read this $1 session. Pick another; if they all fail, its format changed (run ro doctor)."],
    [/^(.+) 기록 일부\(응답·파일·명령\)를 읽지 못했어요\. 도구가 업데이트됐을 수 있으니 내용을 확인하세요\.$/, "Part of the $1 session couldn't be read. Check the contents."],
    [/^(.+)에 공통 규칙이 연결돼 있지 않아요\. 같은 규칙을 쓰려면 `ro connect`로 먼저 연결하세요\.$/, "$1 isn't linked to your shared rules. Link it with ro connect first to use the same rules."],
    [/^원래 도구: 가장 최근에 작업한 (.+)$/, "from: $1, your latest"], [/^받을 도구: 맨 앞에 열린 (.+)$/, "to: $1, in front"],
    [/^받을 도구: 열려 있는 (.+)$/, "to: $1, running"], [/^받을 도구: 설치된 (.+)$/, "to: $1, installed"],
    [/^Claude Code 전역 규칙 파일을 만들고 (.+) 한 줄로 공통 규칙 연결$/, "Create Claude Code's global rules with one line, $1"],
    [/^Claude Code 전역 규칙 끝에 (.+) 한 줄 추가\(기존 내용은 그대로\)(?: \(링크가 가리키는 (.+)에 씀\))?$/, (m, l, w) => `Add one line, ${l}, to Claude Code's global rules (the rest stays)${w ? ` (written to ${w}, where the link points)` : ""}`],
    [/^안전 훅 스크립트 (.+)를 이 ro 버전으로 갱신\(검사 규칙이 바뀜\)$/, "Update the safety hook $1 to this version of ro (rules changed)"],
    [/^갈아타기 훅 스크립트 (.+)를 이 ro 버전으로 갱신$/, "Update the handoff hook $1 to this version of ro"],
    [/^Antigravity 전역 규칙 (.+) → (.+) 링크\(원본을 고치면 함께 바뀜\)$/, "Link Antigravity's global rules $1 → $2 (follows the source)"],
    [/^안전 훅 등록: (.+) \(스크립트는 (.+)에 복사\)$/, "Add the safety hook (script copied to $2)"],
    [/^공통 규칙 원본\((.+)\)이 없어 규칙은 연결하지 않아요\.$/, "The shared rules source ($1) is missing, so rules aren't linked."],
    [/^안전 훅이 등록돼 있지만 실행해 보니 막지 않았어요\(python3·(.+) 확인\)\.$/, "The safety hook is registered but didn't block in a test (check python3 and $1)."],
    [/^(.+)이\(가\) 없는 곳을 가리키는 링크라 그대로 둬요\.$/, "$1 is a link to nowhere, so it's left alone."],
    [/^질문이 너무 길어요\((\d+)자 이하\)\.$/, "That's too long ($1 characters max)."],
    [/^편집 중: (.+)$/, "Being edited: $1"], [/^iCloud에만 있음: (.+)$/, "Only in iCloud: $1"], [/^허용 루트 밖: (.+)$/, "Outside the allowed folders: $1"],
    [/^구조를 바꾸지 않는 폴더 안: (.+)$/, "Inside a folder ro doesn't rearrange: $1"], [/^옮기지 못함\((.+)\): (.+)$/, (m, w, p) => `Couldn't move (${T(w)}): ${p}`],
    [/^되돌릴 수 없는 배치: (.+)$/, "Can't undo batch $1"], [/^기록을 남기지 못해 옮기지 않음: (.+)$/, "Couldn't write the log, so it wasn't moved: $1"],
    [/^소리 '(.+)' ↔ '(.+)'$/, "Sounds like '$1' ↔ '$2'"], [/^본문에 '(.+)' 포함(?: \((.+)\))?$/, "Contents include '$1'"],
    [/^이미지 속 글자에서 '(.+)' 발견(?: \((.+)\))?$/, "Text in the image includes '$1'"], [/^Spotlight 본문에서 '(.+)' 발견$/, "Spotlight contents include '$1'"],
    [/^다른 버전 (\d+)개$/, "$1 other versions"], [/^마지막 열람 (\S+)$/, "last opened $1"], [/^(.+) 본문 확인$/, "$1 contents checked"],
    [/^(.+) (수정|받음)$/, (m, p, k) => /[가-힣]/.test(p) && T(p) === p ? m : `${k === "수정" ? "edited" : "received"} ${T(p)}`],
    [/^관련 문서 (\d+)개\(카드\)$/, "$1 related documents"], [/^이전 이름 '(.+)'에서 이동됨$/, "Moved from '$1'"], [/^이전 문서 '(.+)'의 교체본$/, "Replaces '$1'"],
    [/^짧은 검색어도 오타 1자 허용 시 (\d+)건$/, "$1 with one typo allowed"], [/^기간 조건을 빼면 (\d+)건$/, "$1 without the dates"], [/^받은 날 대신 수정일로 보면 (\d+)건$/, "$1 by edit date"],
    [/^확장자 (\S+)$/, "File type $1"], [/^알 수 없는 확장자 (\S+)$/, "Unknown file type $1"], [/^(.+) 와 내용 동일$/, "Same contents as $1"],
    [/^(.+) 의 옛 버전\(내용 확인\)$/, "Older version of $1 (contents checked)"], [/^배운 폴더: (.+)$/, "Learned folder: $1"],
    [/^(.+) 의 옛 버전으로 보이지만 내용 비교 불가 — 직접 확인$/, "Looks like an older version of $1, but contents couldn't be compared"],
    [/^(.+) 의 옛 버전으로 보이지만 재무·계약 관련이라 보관$/, "Looks like an older version of $1; kept because it's financial or legal"],
    [/^압축 안 파일이 모두 (.+)에 풀려 있음\(CRC 일치\)$/, "Everything inside is unpacked (CRC match)"], [/^(\d+)일간 수정 없음$/, "Unchanged for $1 days"],
    // UX v3 동적 문구 규칙
    [/^다운로드 폴더에 치울 파일 (\d+)개가 쌓였어요$/, "$1 files ready to tidy in Downloads"],
    [/^이때 같이 본 파일 (\d+)개 ›$/, "$1 files viewed around the same time ›"],
    [/^이때 같이 본 파일 접기$/, "Hide paired files"],
    [/^(\d+)개 골랐어요$/, "$1 selected"],
    [/^어디로 둘지 헷갈리는 파일 (\d+)개는 안 건드리고 그대로 뒀어요\. 확실한 것만 골라봤어요\.$/, "Left $1 ambiguous files untouched right where they were. Here are only the sure ones."],
    [/^평소 넣던 폴더로 옮길 파일 (\d+)개$/, "$1 files to move to their usual folders"],
    [/^다 쓴 설치 파일과 똑같은 사본 (\d+)개 \((.+)\)$/, "$1 finished installers & exact duplicates ($2)"],
    [/^비슷한 사진 제안 (\d+)개$/, "$1 similar photo suggestions"],
    [/^다운로드에 바로 치울 파일 (\d+)개가 쌓여 있어요$/, "$1 files in Downloads are ready to tidy"],
    [/^(\d+)개 한 번에 치우기$/, "Tidy $1 in one click"],
    [/^(\d+)개 파일을 깔끔하게 치워뒀어요\.$/, "Tidied $1 files cleanly."],
    [/^(\d+)개 파일을 원래 자리에 돌려놓았어요\.$/, "Put $1 files back in their original spots."],
    [/^일주일 넘은 파일 (\d+)개 \((.+)\)$/, "$1 files older than 7 days ($2)"],
    [/^보관 중인 파일 (.+) \(일주일 뒤에 비울 수 있어요\)$/, "$1 in holding (can be emptied after 7 days)"],
    [/^일주일 넘은 파일 (\d+)개\((.+)\)를 완전히 비웠어요\.$/, "Permanently emptied $1 files ($2) older than a week."],
    [/^오늘 (\S+)$/, "Today $1"],
    [/^어제$/, "Yesterday"],
    // 여러 조각이 ' · '로 이어진 문장: 모든 조각을 옮길 수 있을 때만
    [/^.+ · .+$/, (m) => { const ps = m.split(" · "), ts = ps.map(T); return ts.every(t => !HAN.test(t)) ? ts.join(" · ") : m; }],
  ];
  // 뒤에 붙는 ' · 마지막 열람 …' 같은 꼬리
  function tail(r) {
    return String(r || "").replace(/ · 마지막 열람 /g, " · last opened ").replace(/ · 다른 버전 (\d+)개/g, " · $1 other versions")
      .replace(/ · 수정 /g, " · edited ");
  }
  const EN_KO = {
    "Home": "홈", "Timeline": "타임라인", "Organize": "정리", "Settings": "설정", "Close panel": "닫기", "Close panel (Esc)": "닫기 (Esc)",
    "Menu": "메뉴", "Menu (panel color, bring to desktop, send to menu bar)": "메뉴",
    "Focus mode": "집중 모드", "Turn on focus mode": "집중 모드 켜기", "Turn off focus mode": "집중 모드 끄기",
    "What ro learned · Heads-ups": "ro가 배운 것 · 먼저 알림",
    "ro won't learn or nudge until you turn it on.": "동의를 켜기 전에는 배우거나 먼저 알리지 않아요.",
    "Turn on learning": "학습 켜기", "Turn off learning": "학습 끄기",
    "Turn on heads-ups": "먼저 알림 켜기", "Turn off heads-ups": "먼저 알림 끄기",
    "View learned": "배운 것 보기",
    "Prepare search ahead": "검색 미리 준비",
    "While plugged in and idle, reads only changed files ahead of time. Nothing leaves this Mac": "전원에 연결돼 있고 쉬는 동안, 바뀐 파일만 미리 읽어 둬요. Mac 밖으로 나가는 것은 없어요",
    "Closes its eyes and holds notifications": "눈을 감고 알림을 잠시 모아 둬요", "Connect AI tools": "AI 도구 연결",
    "Connect shared rules and safety hooks to installed tools (preview, then approve) and hand off input": "공통 규칙과 안전 훅을 연결해요. 바뀔 내용을 먼저 보여 드려요",
    "Material": "재질", "Clay": "클레이", "Glass": "글래스", "ro color": "색상", "System": "자동", "Light": "라이트", "Dark": "다크", "Orange": "오렌지",
    "Size": "크기", "Small": "작게", "Medium": "보통", "Big": "크게", "Wander": "돌아다니기",
    "Daily check-ins": "하루 안부",
    "A short line from ro a few times a day, at most 4. Ro suggests a break only after about an hour of steady work, and stays quiet in focus mode, full screen, or on a call": "하루 최대 4번, ro가 한 줄로 말을 걸어요. 쉬자는 말은 한 시간쯤 쭉 일한 뒤에만 하고, 집중 모드·전체 화면·통화 중에는 조용히 있어요",
    "Slowly strolls along the bottom of the screen": "화면 위를 천천히 걸어요", "Reactions": "앱 반응",
    "Notices when you open an app or switch to mail or messages. Only the app in front is checked, nothing is read or saved": "앱을 열거나 메일·메시지로 넘어가면 알아봐요. 어떤 앱이 앞에 있는지만 보고, 내용은 읽지 않아요",
    "Expression": "표정", "Motion": "동작", "Idle": "평소", "Recording": "기록", "Focus": "집중", "Attention": "주의", "Discovery": "발견", "Resolved": "해결",
    "Press": "꾹", "Breathe": "숨쉬기", "Look around": "두리번", "Walk": "걷기", "Think": "생각", "Startle": "깜짝", "Drowsy": "꾸벅", "Gaze": "시선",
    "Pet": "쓰다듬기", "Drag": "잡기", "Shake": "흔들기", "Land": "착지", "Success": "성공", "Failure": "실패",
    "Release to menu bar": "놓으면 메뉴 막대로", "Could not save the setting, so it was reverted. Please try again.": "저장하지 못해 원래대로 돌렸어요. 다시 시도해 주세요.",
    "Could not reach the server": "서버에 연결하지 못했어요", "That setting cannot be saved.": "저장할 수 없는 설정이에요.",
    "Not available in Mini.": "이 에디션에서는 쓸 수 없어요.",
    "Morning": "오전", "Afternoon": "오후", "Evening": "저녁",
    "A JSON object is required.": "JSON object가 필요합니다.",
    "Invalid Content-Length.": "잘못된 Content-Length입니다.",
    "on must be true or false.": "on은 true/false여야 합니다.",
    "Unsupported activity action.": "지원하지 않는 활동 기록 명령이에요.",
    // 인앱 결제·라이선스 화면 (영어 원문 → 한국어)
    "Free": "무료", "Pro": "Pro", "Upgrade to Pro": "Pro 업그레이드", "Plan": "요금제", "Manage plan": "요금제 관리",
    "Upgrade": "업그레이드", "Close (Esc)": "닫기 (Esc)", "Close": "닫기", "Upgrade and plan": "업그레이드와 요금제",
    "Find files by asking, tidy Downloads with undo, and hand off between AI tools — all on this Mac.":
      "말로 파일 찾기, 되돌릴 수 있는 다운로드 정리, AI 도구 인수인계 — 모두 이 Mac 안에서만 동작해요.",
    "Pro active on this Mac.": "이 Mac에서 Pro를 사용 중이에요.",
    "Pro active": "Pro 사용 중", "Free (mini)": "무료 (mini)",
    "Find files by asking (⌥R) by name, date, and text inside": "이름·기간·본문으로 파일 찾기 (⌥R)",
    "Tidy Downloads with one-step undo — nothing deleted": "삭제 없이 한 번에 되돌리는 다운로드 정리",
    "AI tool handoff and safety hooks, 100% on this Mac": "AI 도구 인수인계·안전 훅, 100% 이 Mac 로컬 실행",
    "Billing plan": "요금제 선택", "Yearly": "연간", "Monthly": "월간", "Save 33%": "33% 절약",
    "/ year": "/ 년", "/ month": "/ 월", "Early supporters $19 first year": "얼리 서포터 첫해 $19", "Cancel any time": "언제든 해지 가능",
    "Continue to checkout": "결제 계속하기",
    "Checkout opened in your browser. Once payment completes, ro activates Pro automatically.":
      "브라우저에서 결제창을 열었어요. 결제가 끝나면 ro가 자동으로 Pro를 켜요.",
    "Online checkout opens soon.": "온라인 결제가 곧 열려요.",
    "Check activation now": "활성화 지금 확인",
    "Still waiting for payment confirmation.": "결제 확인을 기다리고 있어요.",
    "Pro is on!": "Pro가 켜졌어요!",
    "14-day refund · For this Mac only · Secure checkout via Polar":
      "14일 환불 · 이 Mac에서만 사용 · Polar 안전 결제",
    "Checking your plan…": "요금제 확인 중…",
    "Restart ro to apply the change. Your files and records stay as they are.":
      "바뀐 내용을 적용하려면 ro를 다시 시작하세요. 파일과 기록은 그대로 남아요.",
    "Restart ro now": "지금 ro 다시 시작",
    "Turn on and renew automatically": "자동으로 켜고 갱신하기",
    "Checks your purchase and renewals with a random install ID only": "무작위 설치 ID 하나로 결제와 갱신만 확인해요",
    "Cancel": "취소",
    "Checked offline on this Mac": "이 Mac에서 오프라인으로 검사해요", "close": "닫기",
    "Color, size & app reactions": "색상 · 크기 · 앱 반응",
    "AI tools & learning": "AI 도구 연결 · 배운 것",
    "Preview expressions & motion": "표정·동작 미리보기",
    // UX v3 설정·유리상자 친근한 한국어 번역 (KO 모드 대응)
    "Style": "꾸미기",
    "About my ro": "내 Mac의 ro 살펴보기",
    "← Back": "← 뒤로",
    "Stays on this Mac": "밖으로 안 나가요",
    "Working quietly on this Mac": "내 Mac 안에서만 조용히 일하고 있어요",
    "Paused — taking a quiet break": "지금은 잠시 쉬고 있어요",
    "Secret and key files are never read or sent anywhere": "비밀번호·키 파일은 아예 읽지 않고 밖으로 보내지도 않아요",
    "Check Downloads tidy": "정리 내역 보기",
    "Send to menu bar": "메뉴 막대에 올려두기",
    "Off by default so ro stays calm in one spot while you focus": "집중이 깨지지 않게 평소엔 한자리에서 가만히 숨만 쉬어요",
    "Quiet heads-ups & folder safety": "조용한 알림 · 살펴보는 폴더 범위",
    "Watched folders": "살펴보는 폴더 범위",
    "Checks Downloads, Documents, Desktop, and iCloud Drive while skipping system and secret folders automatically.":
      "내 홈 주요 폴더만 보되, 시스템·비밀 폴더는 알아서 피해 가요.",
    "Find files by context, tidy Downloads in one click with undo, all quietly on this Mac.":
      "생각나는 단어로 파일 찾기, 한 번에 되돌리는 다운로드 정리 — 모두 내 Mac 안에서만 조용히 동작해요.",
    "Zero cloud uploads — works 100% inside this Mac": "클라우드 전송 0건 — 100% 내 Mac 안에서만 실행",
    "First-run rhythm consent": "첫 실행 작업 흐름 동의",
    "Remember your rhythm quietly on this Mac": "내 Mac 안에서만 작업 흐름을 조용히 기억해 둘게요",
    "Only timing and folder stats stay in ~/.ro to surface things when you pause. File names, paths, and secret inputs are never saved, and you can view or erase everything anytime.":
      "작업이 멈춘 틈에 알맞은 후보를 꺼낼 수 있도록 시간대와 폴더 통계만 남겨요. 파일 이름·경로·비밀 입력은 절대 저장하지 않고, 설정에서 언제든 보고 지울 수 있어요.",
    "Turn on quietly": "조용히 켜 둘게요",
    "Use without learning": "기억 없이 쓸게요",
    "Clipboard history": "복사한 것 기억하기",
    "Off by default. Keeps recent text and links on this Mac for 7 days while skipping passwords and one-time codes":
      "기본은 꺼져 있어요. 켜 두면 비밀번호·인증번호는 빼고 복사한 글과 링크만 7일 동안 이 Mac에 남겨요",
    "Allow Paste from Other Apps in System Settings so ro can remember copies without pop-ups":
      "팝업 없이 조용히 기억하려면 시스템 설정 › 개인정보 보호 및 보안 › 다른 앱에서 붙여넣기를 허용으로 바꿔 주세요",
    "Paste access is blocked in System Settings › Privacy & Security › Paste from Other Apps":
      "시스템 설정 › 개인정보 보호 및 보안 › 다른 앱에서 붙여넣기에서 권한이 꺼져 있어요",
    "Clear clipboard": "복사 기록 비우기",
    "Space cleanup candidates": "용량 정리 후보",
  };
  const EN_KO_RULES = [
    [/^Update failed · showing data as of (\S+)\. (.+)$/, (m, at, why) => `새로 고치지 못했어요 · ${at} 기준이에요. ${EN_KO_WHY[why] || why}`],
    [/^(Morning|Afternoon|Evening) · (\d+)$/, (m, b, n) => `${{ Morning: "오전", Afternoon: "오후", Evening: "저녁" }[b]} · ${n}`],
    [/^Remembering (\d[\d,]*) files · secret and key files are never read$/, "파일 $1개를 기억하고 있고, 비밀번호·키 파일은 아예 읽지 않아요"],
    [/^Remembering (\d[\d,]*) copied items on this Mac · passwords and one-time codes are skipped$/,
      "복사한 항목 $1개를 이 Mac에서 기억 중 · 비밀번호·인증번호는 자동으로 건너뛰어요"],
    [/^(\d+) notes today$/, "오늘 남겨둔 메모 $1개"],
  ];
  const EN_KO_WHY = { "Retrying shortly.": "곧 다시 시도해요.", "Could not reach the local server.": "로컬 서버에 연결하지 못했어요.",
    "Please reopen the pet (the server may have restarted).": "ro를 다시 열어 주세요." };

  function text(s) {
    if (RO_LANG !== "en" && RO_LANG !== "ko") return s;
    const core = String(s).trim();
    if (!core) return s;
    const en = RO_LANG === "en";
    if (en !== HAN.test(core) && !(en === false && EN_KO[core])) return s;  // 이미 그 언어다
    const table = en ? KO_EN : EN_KO, rules = en ? KO_EN_RULES : EN_KO_RULES;
    let out = Object.prototype.hasOwnProperty.call(table, core) ? table[core] : null;
    if (out == null) {
      for (const [re, rep] of rules) {
        if (!re.test(core)) continue;
        const got = core.replace(re, rep);
        if (got !== core) { out = got; break; }  // 규칙이 손대지 않기로 했으면(모르는 이름) 다음 규칙을 본다
      }
    }
    return out == null || out === core ? s : String(s).replace(core, () => out);
  }
  const ATTRS = ["title", "aria-label", "aria-description", "placeholder"];
  const RAW = ".rc-q, .fd-name, .fd-where, .preview-snip, .gate-files, .org-files, .stage-name, input, textarea";
  function markInlineLang(el, hasKo) {
    if (!el || typeof el.setAttribute !== "function") return;
    const tag = el.tagName;
    if (!tag || tag === "BODY" || tag === "HTML" || tag === "HEAD") return;
    if (RO_LANG === "en" && hasKo) el.setAttribute("lang", "ko");
    else if (el.getAttribute && el.getAttribute("lang") === "ko") el.removeAttribute("lang");
  }
  function attrs(el) {
    for (const a of ATTRS) {
      const v = el.getAttribute(a);
      if (!v) continue;
      const t = text(v);
      if (t !== v) el.setAttribute(a, t);
    }
  }
  function node(n) {
    if (n.nodeType === 3) {
      const t = text(n.nodeValue);
      if (t !== n.nodeValue) n.nodeValue = t;
      if (RO_LANG === "en") markInlineLang(n.parentElement, HAN.test(t));
      return;
    }
    if (n.nodeType !== 1 || n.tagName === "SCRIPT" || n.tagName === "STYLE") return;
    attrs(n);
    if (n.matches(RAW)) {  // 사용자가 쓴 말·파일 이름·폴더 경로는 번역하지 않되 언어만 표시한다
      if (RO_LANG === "en" && n.tagName !== "INPUT" && n.tagName !== "TEXTAREA") {
        markInlineLang(n, HAN.test(n.textContent || ""));
      }
      return;
    }
    n.childNodes.forEach(node);
  }
  function start() {
    if (RO_LANG !== "en" && RO_LANG !== "ko") return;
    document.documentElement.lang = RO_LANG;
    node(document.body);
    // 그리기 전에(마이크로태스크) 돌아 원문이 잠깐 보였다 바뀌는 일이 없다. 바꾼 글자는 다시 번역되지 않아 맴돌지 않는다
    new MutationObserver((muts) => {
      for (const m of muts) {
        if (m.type === "childList") m.addedNodes.forEach(node);
        else if (m.type === "characterData") node(m.target);
        else attrs(m.target);
      }
    }).observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRS });
  }
  return { lang: RO_LANG, text, start };
})();
RoI18n.start();
