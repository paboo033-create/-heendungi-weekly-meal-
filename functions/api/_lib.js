// 흰둥이 초간단 식단 — Cloudflare Pages Functions 공용 유틸 (v2.9.3)
// 좋아요·댓글·친구 계정(auth) API 가 함께 쓰는 검증·해시·세션·응답 도우미.
// (파일 이름이 _ 로 시작하므로 Pages 라우터에는 /api/_lib 로 노출되지 않습니다.)

export const SLUG_RE = /^[a-z0-9][a-z0-9-]{0,79}$/;
export const DEVICE_RE = /^[A-Za-z0-9_-]{8,64}$/;
export const DEFAULT_NICK_KO = '익명 흰둥이';
export const DEFAULT_NICK_EN = 'Anon Heendungi';

export const SESSION_COOKIE = 'hd_session';
export const SESSION_TTL_DAYS = 30;
export const SESSION_TOKEN_RE = /^[0-9a-f]{64}$/;

const DEVICE_SALT_FALLBACK = 'heendungi-meal-engagement-v1';
const SESSION_PEPPER_FALLBACK = 'heendungi-meal-session-v1';

export function json(data, status, extraHeaders) {
  var headers = {
    'Content-Type': 'application/json; charset=utf-8',
    'Cache-Control': 'no-store',
    'X-Content-Type-Options': 'nosniff'
  };
  if (extraHeaders) {
    for (var k in extraHeaders) {
      if (Object.prototype.hasOwnProperty.call(extraHeaders, k)) headers[k] = extraHeaders[k];
    }
  }
  return new Response(JSON.stringify(data), {
    status: status || 200,
    headers: headers
  });
}

export function fail(status, code, error) {
  return json({ ok: false, code: code, error: error }, status);
}

export function nowIso() {
  return new Date().toISOString();
}

export function toHex(bytes) {
  var out = '';
  for (var i = 0; i < bytes.length; i++) {
    out += (bytes[i] < 16 ? '0' : '') + bytes[i].toString(16);
  }
  return out;
}

export function hexToBytes(hex) {
  var s = String(hex || '');
  if (s.length % 2 !== 0 || !/^[0-9a-f]+$/i.test(s)) return new Uint8Array(0);
  var out = new Uint8Array(s.length / 2);
  for (var i = 0; i < out.length; i++) {
    out[i] = parseInt(s.slice(i * 2, i * 2 + 2), 16);
  }
  return out;
}

export function cleanSlug(v) {
  if (typeof v !== 'string') return null;
  var s = v.trim().toLowerCase();
  return SLUG_RE.test(s) ? s : null;
}

export function cleanDeviceId(v) {
  if (typeof v !== 'string') return null;
  var s = v.trim();
  return DEVICE_RE.test(s) ? s : null;
}

export function deviceFromRequest(request, url) {
  var h = request.headers.get('X-Device-Id') || request.headers.get('x-device-id');
  if (h) return cleanDeviceId(h);
  if (url && url.searchParams) {
    var q = url.searchParams.get('device') || url.searchParams.get('deviceId');
    if (q) return cleanDeviceId(q);
  }
  return null;
}

export async function sha256Hex(text) {
  var data = new TextEncoder().encode(text);
  var buf = await crypto.subtle.digest('SHA-256', data);
  return toHex(new Uint8Array(buf));
}

// 기기 ID 원문은 저장하지 않고, 서버 소금 + SHA-256 단방향 해시만 D1 에 남긴다.
export async function hashDevice(deviceId, env) {
  var salt = (env && env.DEVICE_SALT) || DEVICE_SALT_FALLBACK;
  return sha256Hex(salt + '|' + deviceId);
}

export function codePointLength(s) {
  return Array.from(s).length;
}

// 제어문자 제거 + 연속 공백/줄바꿈 정리 (앞뒤 공백 제거)
export function cleanText(v) {
  if (typeof v !== 'string') return '';
  return v
    .replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]/g, '')
    .replace(/\r\n?/g, '\n')
    .replace(/[ \t\u00A0]+/g, ' ')
    .replace(/\n{3,}/g, '\n\n')
    .trim();
}

export async function readJsonBody(request) {
  try {
    var body = await request.json();
    if (!body || typeof body !== 'object' || Array.isArray(body)) return null;
    return body;
  } catch (e) {
    return null;
  }
}

export async function readCommentCount(env, slug) {
  var row = await env.DB.prepare('SELECT COUNT(*) AS n FROM comments WHERE recipe_slug = ?').bind(slug).first();
  return (row && typeof row.n === 'number') ? row.n : 0;
}

export async function readLikeCount(env, slug) {
  var row = await env.DB.prepare('SELECT COUNT(*) AS n FROM likes WHERE recipe_slug = ?').bind(slug).first();
  return (row && typeof row.n === 'number') ? row.n : 0;
}

/* ---------------- v2.9.3: 친구 계정(선택) 세션 · 쿠키 ---------------- */

export function getCookie(request, name) {
  try {
    var raw = request && request.headers ? request.headers.get('Cookie') : null;
    if (!raw) return null;
    var parts = raw.split(';');
    for (var i = 0; i < parts.length; i++) {
      var p = parts[i].replace(/^\s+|\s+$/g, '');
      var eq = p.indexOf('=');
      if (eq <= 0) continue;
      if (p.slice(0, eq) === name) {
        var v = p.slice(eq + 1);
        try { return decodeURIComponent(v); } catch (e) { return v; }
      }
    }
  } catch (e) {}
  return null;
}

export function sessionCookie(token, maxAgeSec) {
  return SESSION_COOKIE + '=' + token + '; HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=' + maxAgeSec;
}

export function clearSessionCookie() {
  return SESSION_COOKIE + '=; HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=0; Expires=Thu, 01 Jan 1970 00:00:00 GMT';
}

export async function hashSessionToken(token, env) {
  var pepper = (env && env.SESSION_PEPPER) || SESSION_PEPPER_FALLBACK;
  return sha256Hex('session|' + token + '|' + pepper);
}

// 새 세션 토큰(32바이트 랜덤 hex)을 만들고, DB 에는 SHA-256 해시만 저장한다.
export async function createSession(env, userId) {
  var bytes = new Uint8Array(32);
  crypto.getRandomValues(bytes);
  var token = toHex(bytes);
  var tokenHash = await hashSessionToken(token, env);
  var now = nowIso();
  var expiresAt = new Date(Date.now() + SESSION_TTL_DAYS * 24 * 60 * 60 * 1000).toISOString();
  await env.DB.prepare(
    'INSERT INTO sessions (token_hash, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)'
  ).bind(tokenHash, userId, expiresAt, now).run();
  return { token: token, tokenHash: tokenHash, expiresAt: expiresAt };
}

// 쿠키의 세션 토큰으로 로그인 사용자를 찾는다. 없거나 만료면 null.
export async function getSessionUser(request, env) {
  if (!env || !env.DB || !request) return null;
  var token = getCookie(request, SESSION_COOKIE);
  if (!token || !SESSION_TOKEN_RE.test(token)) return null;
  try {
    var tokenHash = await hashSessionToken(token, env);
    var row = await env.DB.prepare(
      'SELECT s.user_id AS user_id, s.expires_at AS expires_at, u.nickname AS nickname FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token_hash = ?'
    ).bind(tokenHash).first();
    if (!row) return null;
    if (row.expires_at && Date.parse(row.expires_at) <= Date.now()) {
      await env.DB.prepare('DELETE FROM sessions WHERE token_hash = ?').bind(tokenHash).run();
      return null;
    }
    return { id: row.user_id, nickname: row.nickname, tokenHash: tokenHash };
  } catch (e) {
    return null;
  }
}

export async function destroySession(request, env) {
  if (!env || !env.DB || !request) return;
  var token = getCookie(request, SESSION_COOKIE);
  if (!token || !SESSION_TOKEN_RE.test(token)) return;
  try {
    var tokenHash = await hashSessionToken(token, env);
    await env.DB.prepare('DELETE FROM sessions WHERE token_hash = ?').bind(tokenHash).run();
  } catch (e) {}
}
