-- 흰둥이 초간단 식단 — 좋아요·댓글·친구 계정 Cloudflare D1 스키마 (v2.9.3)
-- 데이터베이스: heendungi-meal-db (Pages 바인딩 변수 이름: DB)
-- 적용 방법: Cloudflare 대시보드 → 스토리지 및 데이터베이스 → D1 → heendungi-meal-db → 콘솔에서 아래 문장을 하나씩 실행.
--
-- v2.9.3 추가분을 기존 DB에 적용할 때:
--   CREATE TABLE IF NOT EXISTS users (...);          -- 아래 users 정의
--   CREATE TABLE IF NOT EXISTS sessions (...);       -- 아래 sessions 정의
--   CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
--   ALTER TABLE comments ADD COLUMN user_id INTEGER; -- 기존 comments 테이블에 로그인 사용자 연결(선택)

CREATE TABLE IF NOT EXISTS likes (
  recipe_slug TEXT NOT NULL,
  device_hash TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (recipe_slug, device_hash)
);

CREATE TABLE IF NOT EXISTS comments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  recipe_slug TEXT NOT NULL,
  nickname TEXT NOT NULL,
  body TEXT NOT NULL,
  device_hash TEXT NOT NULL,
  user_id INTEGER,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_comments_slug_created ON comments(recipe_slug, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_comments_device_created ON comments(device_hash, created_at DESC);

-- v2.9.3: 친구 계정(선택) — 닉네임 + PBKDF2-SHA-256 비밀번호 해시(랜덤 salt). 이메일·실명·전화번호 없음.
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  nickname TEXT NOT NULL UNIQUE,
  pass_hash TEXT NOT NULL,
  pass_salt TEXT NOT NULL,
  created_at TEXT NOT NULL
);

-- v2.9.3: 로그인 세션 — 세션 토큰은 SHA-256 해시만 저장(HttpOnly 쿠키 hd_session).
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL,
  expires_at TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
