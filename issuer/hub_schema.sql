-- ro.bot Realtime Business Hub schema (Cloudflare D1: ro-hub)
-- Keeps ro-survey (survey_answers in issuer/schema.sql) untouched; stores anonymous web metrics, study, and commerce funnel.
-- Privacy invariant: zero PII (no email, IP, file path, install token, or user ID).
-- Apply once: wrangler d1 execute ro-hub --remote --file=issuer/hub_schema.sql

CREATE TABLE IF NOT EXISTS daily_metrics (
  day TEXT NOT NULL,
  hook TEXT NOT NULL,
  event TEXT NOT NULL,
  count INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL DEFAULT (datetime('now')),
  PRIMARY KEY (day, hook, event)
);

CREATE TABLE IF NOT EXISTS daily_study (
  day TEXT NOT NULL,
  pair_id TEXT NOT NULL,
  side TEXT NOT NULL,
  is_mac INTEGER NOT NULL,
  count INTEGER NOT NULL DEFAULT 0,
  sum_ms INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL DEFAULT (datetime('now')),
  PRIMARY KEY (day, pair_id, side, is_mac)
);

CREATE TABLE IF NOT EXISTS daily_funnel (
  day TEXT NOT NULL,
  stage TEXT NOT NULL,
  detail TEXT NOT NULL DEFAULT '',
  count INTEGER NOT NULL DEFAULT 0,
  amount_cents INTEGER NOT NULL DEFAULT 0,
  currency TEXT NOT NULL DEFAULT 'USD',
  updated_at TEXT NOT NULL DEFAULT (datetime('now')),
  PRIMARY KEY (day, stage, detail, currency)
);

CREATE INDEX IF NOT EXISTS idx_daily_metrics_day ON daily_metrics(day);
CREATE INDEX IF NOT EXISTS idx_daily_study_day ON daily_study(day);
CREATE INDEX IF NOT EXISTS idx_daily_funnel_day ON daily_funnel(day);
