-- 말풍선 질문 답(익명). 설치 토큰·IP·기기 값은 열이 없다. 받은 날은 UTC 날짜까지만 둔다.
-- 만들기: npx wrangler d1 execute ro-survey --remote --file schema.sql
CREATE TABLE IF NOT EXISTS survey_answers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  received_on TEXT NOT NULL,
  question_id TEXT NOT NULL,
  choice_code TEXT,
  choice_order TEXT NOT NULL,
  latency_ms INTEGER NOT NULL,
  dismissed INTEGER NOT NULL,
  free_text TEXT,
  display_mode TEXT NOT NULL,
  days_since_install INTEGER NOT NULL,
  wander_enabled INTEGER NOT NULL,
  customized_ever INTEGER NOT NULL,
  time_bucket TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS survey_by_question ON survey_answers (question_id, received_on);
