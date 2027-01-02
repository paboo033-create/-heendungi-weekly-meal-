-- 흰둥이 초간단 식단 — 좋아요·댓글 Cloudflare D1 스키마 (v2.9.2)
-- 데이터베이스: heendungi-meal-db (Pages 바인딩 변수 이름: DB)
-- 적용 방법: Cloudflare 대시보드 → 스토리지 및 데이터베이스 → D1 → heendungi-meal-db → 콘솔에서 아래 문장을 하나씩 실행.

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
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_comments_slug_created ON comments(recipe_slug, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_comments_device_created ON comments(device_hash, created_at DESC);
