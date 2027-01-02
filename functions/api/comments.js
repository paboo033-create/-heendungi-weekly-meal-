// 흰둥이 초간단 식단 — 댓글 API (Cloudflare Pages Functions + D1)
//   GET    /api/comments?slug=<slug>                → { ok, count, comments:[{id, nickname, body, created_at, mine}] }
//   POST   /api/comments { slug, nickname, body, deviceId } → { ok, comment, count }
//   DELETE /api/comments?id=<id>&deviceId=<deviceId> → 본인(device_hash 일치) 댓글만 삭제
// 댓글은 서버에 plain text 로만 저장하고, 기기 ID 는 SHA-256 해시로만 보관합니다.

import {
  json, fail, cleanSlug, cleanDeviceId, deviceFromRequest, hashDevice,
  nowIso, cleanText, codePointLength, readJsonBody, readCommentCount,
  DEFAULT_NICK_KO, DEFAULT_NICK_EN
} from './_lib.js';

const MAX_LIST = 50;
const NICK_MAX = 16;
const BODY_MIN = 2;
const BODY_MAX = 300;
const RATE_WINDOW_MS = 10 * 1000;
const HOURLY_MAX = 20;

const LINK_RE = /(https?:\/\/|www\.|\b[a-z0-9가-힣-]+\.(?:com|net|org|kr|io|ly|me|co|xyz|top|shop|link|site|cc|gl|gg|app|dev|info|biz|tv|to)\b)/i;

const BANNED = [
  '시발', '씨발', '시벌', '씨벌', 'ㅅㅂ', '개새끼', '개색끼', '병신', 'ㅂㅅ', '좆', '존나', '지랄',
  '미친놈', '미친년', '느금마', '니미', '엠창', '염병', '썅', '개년', '개놈', '꺼져', '닥쳐',
  'fuck', 'shit', 'bitch', 'asshole', 'bastard', 'cunt', 'nigger', 'faggot', 'slut', 'whore', 'dickhead'
];

function envDb(env) {
  return env && env.DB ? env.DB : null;
}

function normForFilter(s) {
  return s.toLowerCase().replace(/[\s.,!?~^\-_*+=/\\|@#$%&()[\]{}:;'"`´]/g, '');
}

function hasBannedWord(text) {
  const norm = normForFilter(text);
  for (let i = 0; i < BANNED.length; i++) {
    if (norm.indexOf(BANNED[i]) >= 0) return true;
  }
  return false;
}

function parseId(v) {
  if (typeof v === 'number' && Number.isInteger(v) && v > 0 && v < 1e9) return v;
  if (typeof v === 'string' && /^[0-9]{1,9}$/.test(v.trim())) {
    const n = parseInt(v.trim(), 10);
    if (n > 0) return n;
  }
  return null;
}

export async function onRequestGet(context) {
  const { request, env } = context;
  const DB = envDb(env);
  if (!DB) return fail(500, 'NO_DB', '댓글 저장소가 아직 연결되지 않았어요.');
  const url = new URL(request.url);
  const slug = cleanSlug(url.searchParams.get('slug'));
  if (!slug) return fail(400, 'INVALID_SLUG', '레시피 주소가 올바르지 않아요.');

  const deviceId = deviceFromRequest(request, url);
  const hash = deviceId ? await hashDevice(deviceId, env) : null;

  const rows = await DB.prepare(
    'SELECT id, nickname, body, created_at, device_hash FROM comments WHERE recipe_slug = ? ORDER BY created_at DESC, id DESC LIMIT ?'
  ).bind(slug, MAX_LIST).all();
  const list = (rows && rows.results) || [];
  const comments = list.map(function (r) {
    return {
      id: r.id,
      nickname: r.nickname,
      body: r.body,
      created_at: r.created_at,
      mine: !!(hash && r.device_hash === hash)
    };
  });
  const count = await readCommentCount(env, slug);
  return json({ ok: true, slug: slug, count: count, comments: comments });
}

export async function onRequestPost(context) {
  const { request, env } = context;
  const DB = envDb(env);
  if (!DB) return fail(500, 'NO_DB', '댓글 저장소가 아직 연결되지 않았어요.');
  const payload = await readJsonBody(request);
  if (!payload) return fail(400, 'INVALID_JSON', '요청 형식이 올바르지 않아요.');

  const slug = cleanSlug(payload.slug);
  if (!slug) return fail(400, 'INVALID_SLUG', '레시피 주소가 올바르지 않아요.');
  const deviceId = cleanDeviceId(payload.deviceId);
  if (!deviceId) return fail(400, 'INVALID_DEVICE', '기기 식별 값이 올바르지 않아요.');

  const lang = payload.lang === 'en' ? 'en' : 'ko';
  let nickname = cleanText(payload.nickname);
  if (nickname.length === 0) nickname = lang === 'en' ? DEFAULT_NICK_EN : DEFAULT_NICK_KO;
  if (codePointLength(nickname) > NICK_MAX) {
    return fail(400, 'NICKNAME_TOO_LONG', '닉네임은 16자까지 쓸 수 있어요.');
  }

  const body = cleanText(payload.body);
  if (codePointLength(body) < BODY_MIN) {
    return fail(400, 'BODY_TOO_SHORT', '댓글은 2자 이상 써 주세요.');
  }
  if (codePointLength(body) > BODY_MAX) {
    return fail(400, 'BODY_TOO_LONG', '댓글은 300자까지 쓸 수 있어요.');
  }
  if (LINK_RE.test(body)) {
    return fail(400, 'NO_LINKS', '링크가 들어간 댓글은 남길 수 없어요.');
  }
  if (hasBannedWord(body) || hasBannedWord(nickname)) {
    return fail(400, 'PROFANITY', '비속어가 들어가 등록할 수 없어요. 부드러운 말로 남겨 주세요.');
  }

  const hash = await hashDevice(deviceId, env);
  const now = Date.now();

  const last = await DB.prepare(
    'SELECT created_at FROM comments WHERE device_hash = ? ORDER BY created_at DESC LIMIT 1'
  ).bind(hash).first();
  if (last && last.created_at) {
    const lastMs = Date.parse(last.created_at);
    if (!isNaN(lastMs) && now - lastMs < RATE_WINDOW_MS) {
      const wait = Math.max(1, Math.ceil((RATE_WINDOW_MS - (now - lastMs)) / 1000));
      return json({
        ok: false, code: 'RATE_LIMIT', retryAfter: wait,
        error: '너무 빨리 남겼어요. ' + wait + '초 뒤에 다시 남겨 주세요.'
      }, 429);
    }
  }
  const hourAgo = new Date(now - 3600 * 1000).toISOString();
  const hourRow = await DB.prepare(
    'SELECT COUNT(*) AS n FROM comments WHERE device_hash = ? AND created_at > ?'
  ).bind(hash, hourAgo).first();
  if (hourRow && hourRow.n >= HOURLY_MAX) {
    return fail(429, 'TOO_MANY', '한 시간에 남길 수 있는 댓글 수를 넘었어요. 잠시 뒤 다시 시도해 주세요.');
  }

  const createdAt = nowIso();
  const res = await DB.prepare(
    'INSERT INTO comments (recipe_slug, nickname, body, device_hash, created_at) VALUES (?, ?, ?, ?, ?)'
  ).bind(slug, nickname, body, hash, createdAt).run();
  let id = res && res.meta ? res.meta.last_row_id : null;
  if (id == null) {
    const row = await DB.prepare('SELECT last_insert_rowid() AS id').first();
    id = row ? row.id : null;
  }
  const count = await readCommentCount(env, slug);
  return json({
    ok: true,
    comment: { id: id, nickname: nickname, body: body, created_at: createdAt, mine: true },
    count: count
  }, 201);
}

export async function onRequestDelete(context) {
  const { request, env } = context;
  const DB = envDb(env);
  if (!DB) return fail(500, 'NO_DB', '댓글 저장소가 아직 연결되지 않았어요.');
  const url = new URL(request.url);
  const id = parseId(url.searchParams.get('id'));
  if (!id) return fail(400, 'INVALID_ID', '삭제할 댓글 번호가 올바르지 않아요.');
  const deviceId = deviceFromRequest(request, url);
  if (!deviceId) return fail(400, 'INVALID_DEVICE', '기기 식별 값이 올바르지 않아요.');

  const row = await DB.prepare('SELECT id, recipe_slug, device_hash FROM comments WHERE id = ?').bind(id).first();
  if (!row) return fail(404, 'NOT_FOUND', '이미 삭제되었거나 없는 댓글이에요.');
  const hash = await hashDevice(deviceId, env);
  if (row.device_hash !== hash) {
    return fail(403, 'NOT_OWNER', '내가 남긴 댓글만 삭제할 수 있어요.');
  }
  await DB.prepare('DELETE FROM comments WHERE id = ? AND device_hash = ?').bind(id, hash).run();
  const count = await readCommentCount(env, row.recipe_slug);
  return json({ ok: true, deleted: id, slug: row.recipe_slug, count: count });
}

export async function onRequest(context) {
  return fail(405, 'METHOD_NOT_ALLOWED', '지원하지 않는 요청 방식이에요.');
}
