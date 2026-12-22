CREATE TABLE IF NOT EXISTS form_limits (
  bucket TEXT PRIMARY KEY, uses INTEGER NOT NULL, expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS form_limits_expiry ON form_limits(expires);
CREATE TABLE IF NOT EXISTS form_codes (
  id TEXT PRIMARY KEY, target TEXT NOT NULL, digest TEXT NOT NULL,
  attempts INTEGER NOT NULL, expires INTEGER NOT NULL, receipt TEXT UNIQUE
);
CREATE INDEX IF NOT EXISTS form_codes_expiry ON form_codes(expires);
