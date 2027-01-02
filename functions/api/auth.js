// 흰둥이 초간단 식단 — 친구 계정(선택) API (Cloudflare Pages Functions + D1, v2.9.3)
//   GET  /api/auth  → { ok, user: { id, nickname } | null }
//   POST /api/auth  { action: 'register' | 'login' | 'logout', nickname?, password? }
//        register → 201 { ok, user } + 세션 쿠키(HttpOnly; Secure; SameSite=Lax; Path=/)
//        login    → 200 { ok, user } + 세션 쿠키
//        logout   → 200 { ok, user: null } + 쿠키 만료
//
// 보안 원칙
//  · 비밀번호는 평문 저장 금지 — Web Crypto PBKDF2-SHA-256(랜덤 16바이트 salt, 100,000회) 해시만 저장.
//  · 세션 토큰은 32바이트 랜덤(hex) → DB 에는 SHA-256 해시만 저장, 클라이언트는 HttpOnly 쿠키로만 받는다.
//  · 이메일·실명·전화번호는 받지 않는다(닉네임+비밀번호만).

import {
  json, fail, cleanText, codePointLength, readJsonBody, nowIso, toHex, hexToBytes,
  createSession, getSessionUser, destroySession, sessionCookie, clearSessionCookie
} from './_lib.js';

const NICK_RE = /^[가-힣A-Za-z0-9_]{2,16}$/;
const NICK_MIN = 2;
const NICK_MAX = 16;
const PASS_MIN = 4;
const PASS_MAX = 64;
const PBKDF2_ITER = 100000;   // Workers WebCrypto 상한 = 100,000회
const SESSION_MAX_AGE = 30 * 24 * 60 * 60;   // 30일(초)

const BANNED = [
  '시발', '씨발', '시벌', '씨벌', 'ㅅㅂ', '개새끼', '개색끼', '병신', 'ㅂㅅ', '좆', '존나', '지랄',
  '미친놈', '미친년', '느금마', '니미', '엠창', '염병', '썅', '개년', '개놈', '꺼져', '닥쳐',
  'fuck', 'shit', 'bitch', 'asshole', 'bastard', 'cunt', 'nigger', 'faggot', 'slut', 'whore', 'dickhead'
];

function envDb(env) {
  return env && env.DB ? env.DB : null;
}

function normForFilter(s) {
  return String(s || '').toLowerCase().replace(/[\s.,!?~^\-_*+=/\\|@#$%&()[\]{}:;'"`´]/g, '');
}

function hasBannedWord(text) {
  var norm = normForFilter(text);
  for (var i = 0; i < BANNED.length; i++) {
    if (norm.indexOf(BANNED[i]) >= 0) return true;
  }
  return false;
}

function normalizeNickname(v) {
  if (typeof v !== 'string') return '';
  var s = cleanText(v);
  try { s = s.normalize('NFC'); } catch (e) {}
  return s;
}

async function pbkdf2Hex(password, saltHex) {
  var enc = new TextEncoder();
  var salt = hexToBytes(saltHex);
  var key = await crypto.subtle.importKey('raw', enc.encode(password), 'PBKDF2', false, ['deriveBits']);
  var bits = await crypto.subtle.deriveBits(
    { name: 'PBKDF2', salt: salt, iterations: PBKDF2_ITER, hash: 'SHA-256' },
    key,
    256
  );
  return toHex(new Uint8Array(bits));
}

function safeEqualHex(a, b) {
  if (typeof a !== 'string' || typeof b !== 'string' || a.length !== b.length) return false;
  var diff = 0;
  for (var i = 0; i < a.length; i++) diff |= (a.charCodeAt(i) ^ b.charCodeAt(i));
  return diff === 0;
}

async function createPasswordRecord(password) {
  var saltBytes = new Uint8Array(16);
  crypto.getRandomValues(saltBytes);
  var saltHex = toHex(saltBytes);
  var hashHex = await pbkdf2Hex(password, saltHex);
  return { salt: saltHex, hash: hashHex };
}

function publicUser(row) {
  return { id: row.id, nickname: row.nickname };
}

async function handleRegister(DB, env, body) {
  var nickname = normalizeNickname(body.nickname);
  if (codePointLength(nickname) < NICK_MIN || codePointLength(nickname) > NICK_MAX || !NICK_RE.test(nickname)) {
    return fail(400, 'INVALID_NICKNAME', '닉네임은 한글·영문·숫자로 2~16자까지 쓸 수 있어요. (공백·특수문자 불가)');
  }
  if (hasBannedWord(nickname)) {
    return fail(400, 'PROFANITY', '비속어가 들어간 닉네임은 쓸 수 없어요. 부드러운 이름으로 지어 주세요.');
  }
  var password = body.password;
  if (typeof password !== 'string' || codePointLength(password) < PASS_MIN || codePointLength(password) > PASS_MAX) {
    return fail(400, 'INVALID_PASSWORD', '비밀번호는 4~64자로 정해 주세요.');
  }

  var existing = await DB.prepare('SELECT id FROM users WHERE nickname = ?').bind(nickname).first();
  if (existing) {
    return fail(409, 'NICKNAME_TAKEN', '이미 쓰이는 닉네임이에요');
  }

  var rec = await createPasswordRecord(password);
  var createdAt = nowIso();
  var res;
  try {
    res = await DB.prepare(
      'INSERT INTO users (nickname, pass_hash, pass_salt, created_at) VALUES (?, ?, ?, ?)'
    ).bind(nickname, rec.hash, rec.salt, createdAt).run();
  } catch (e) {
    // UNIQUE 충돌(동시 가입) 등
    return fail(409, 'NICKNAME_TAKEN', '이미 쓰이는 닉네임이에요');
  }
  var id = res && res.meta ? res.meta.last_row_id : null;
  if (id == null) {
    var row = await DB.prepare('SELECT id FROM users WHERE nickname = ?').bind(nickname).first();
    id = row ? row.id : null;
  }
  var session = await createSession(env, id);
  return json(
    { ok: true, user: { id: id, nickname: nickname } },
    201,
    { 'Set-Cookie': sessionCookie(session.token, SESSION_MAX_AGE) }
  );
}

async function handleLogin(DB, env, body) {
  var nickname = normalizeNickname(body.nickname);
  var password = body.password;
  var bad = fail(401, 'BAD_CREDENTIALS', '닉네임이나 비밀번호가 맞지 않아요');
  if (!nickname || typeof password !== 'string') return bad;

  var row = await DB.prepare('SELECT id, nickname, pass_hash, pass_salt FROM users WHERE nickname = ?').bind(nickname).first();
  if (!row) return bad;
  var hashHex;
  try {
    hashHex = await pbkdf2Hex(password, row.pass_salt);
  } catch (e) {
    return bad;
  }
  if (!safeEqualHex(hashHex, row.pass_hash)) return bad;

  // 만료된 세션 정리 후 새 세션 발급
  try {
    await DB.prepare('DELETE FROM sessions WHERE user_id = ? AND expires_at <= ?').bind(row.id, nowIso()).run();
  } catch (e) {}
  var session = await createSession(env, row.id);
  return json(
    { ok: true, user: publicUser(row) },
    200,
    { 'Set-Cookie': sessionCookie(session.token, SESSION_MAX_AGE) }
  );
}

export async function onRequestGet(context) {
  const { request, env } = context;
  const DB = envDb(env);
  if (!DB) return fail(500, 'NO_DB', '친구 계정 저장소가 아직 연결되지 않았어요.');
  const user = await getSessionUser(request, env);
  return json({ ok: true, user: user ? { id: user.id, nickname: user.nickname } : null });
}

export async function onRequestPost(context) {
  const { request, env } = context;
  const DB = envDb(env);
  if (!DB) return fail(500, 'NO_DB', '친구 계정 저장소가 아직 연결되지 않았어요.');
  const body = await readJsonBody(request);
  if (!body) return fail(400, 'INVALID_JSON', '요청 형식이 올바르지 않아요.');

  var action = body.action;
  if (action === 'register') return handleRegister(DB, env, body);
  if (action === 'login') return handleLogin(DB, env, body);
  if (action === 'logout') {
    await destroySession(request, env);
    return json({ ok: true, user: null }, 200, { 'Set-Cookie': clearSessionCookie() });
  }
  return fail(400, 'INVALID_ACTION', '지원하지 않는 요청이에요.');
}

export async function onRequest(context) {
  return fail(405, 'METHOD_NOT_ALLOWED', '지원하지 않는 요청 방식이에요.');
}
