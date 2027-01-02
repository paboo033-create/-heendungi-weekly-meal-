// 흰둥이 초간단 식단 — Cloudflare Pages Functions 공용 유틸 (v2.9.2)
// 좋아요·댓글 API 가 함께 쓰는 검증·해시·응답 도우미.
// (파일 이름이 _ 로 시작하므로 Pages 라우터에는 /api/_lib 로 노출되지 않습니다.)

export const SLUG_RE = /^[a-z0-9][a-z0-9-]{0,79}$/;
export const DEVICE_RE = /^[A-Za-z0-9_-]{8,64}$/;
export const DEFAULT_NICK_KO = '익명 흰둥이';
export const DEFAULT_NICK_EN = 'Anon Heendungi';

const DEVICE_SALT_FALLBACK = 'heendungi-meal-engagement-v1';

export function json(data, status) {
  return new Response(JSON.stringify(data), {
    status: status || 200,
    headers: {
      'Content-Type': 'application/json; charset=utf-8',
      'Cache-Control': 'no-store',
      'X-Content-Type-Options': 'nosniff'
    }
  });
}

export function fail(status, code, error) {
  return json({ ok: false, code: code, error: error }, status);
}

export function nowIso() {
  return new Date().toISOString();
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

// 기기 ID 원문은 저장하지 않고, 서버 소금 + SHA-256 단방향 해시만 D1 에 남긴다.
export async function hashDevice(deviceId, env) {
  var salt = (env && env.DEVICE_SALT) || DEVICE_SALT_FALLBACK;
  var data = new TextEncoder().encode(salt + '|' + deviceId);
  var buf = await crypto.subtle.digest('SHA-256', data);
  var bytes = new Uint8Array(buf);
  var out = '';
  for (var i = 0; i < bytes.length; i++) {
    out += (bytes[i] < 16 ? '0' : '') + bytes[i].toString(16);
  }
  return out;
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
