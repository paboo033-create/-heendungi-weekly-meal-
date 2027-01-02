// 흰둥이 초간단 식단 — 좋아요 API (Cloudflare Pages Functions + D1)
//   GET  /api/likes?slug=<slug>   → { ok, count, liked }
//   POST /api/likes  { slug, deviceId } → 토글 후 { ok, count, liked }
// 기기 ID 는 SHA-256 해시로만 D1 에 저장하며 원문은 돌려주지 않습니다.

import {
  json, fail, cleanSlug, cleanDeviceId, deviceFromRequest,
  hashDevice, nowIso, readJsonBody, readLikeCount
} from './_lib.js';

function envDb(env) {
  return env && env.DB ? env.DB : null;
}

export async function onRequestGet(context) {
  const { request, env } = context;
  const DB = envDb(env);
  if (!DB) return fail(500, 'NO_DB', '좋아요 저장소가 아직 연결되지 않았어요.');
  const url = new URL(request.url);
  const slug = cleanSlug(url.searchParams.get('slug'));
  if (!slug) return fail(400, 'INVALID_SLUG', '레시피 주소가 올바르지 않아요.');
  const deviceId = deviceFromRequest(request, url);
  const count = await readLikeCount(env, slug);
  let liked = false;
  if (deviceId) {
    const hash = await hashDevice(deviceId, env);
    const row = await DB.prepare('SELECT 1 AS one FROM likes WHERE recipe_slug = ? AND device_hash = ?')
      .bind(slug, hash).first();
    liked = !!row;
  }
  return json({ ok: true, slug: slug, count: count, liked: liked });
}

export async function onRequestPost(context) {
  const { request, env } = context;
  const DB = envDb(env);
  if (!DB) return fail(500, 'NO_DB', '좋아요 저장소가 아직 연결되지 않았어요.');
  const body = await readJsonBody(request);
  if (!body) return fail(400, 'INVALID_JSON', '요청 형식이 올바르지 않아요.');
  const slug = cleanSlug(body.slug);
  if (!slug) return fail(400, 'INVALID_SLUG', '레시피 주소가 올바르지 않아요.');
  const deviceId = cleanDeviceId(body.deviceId);
  if (!deviceId) return fail(400, 'INVALID_DEVICE', '기기 식별 값이 올바르지 않아요.');
  const hash = await hashDevice(deviceId, env);

  const existing = await DB.prepare('SELECT 1 AS one FROM likes WHERE recipe_slug = ? AND device_hash = ?')
    .bind(slug, hash).first();
  let liked;
  if (existing) {
    await DB.prepare('DELETE FROM likes WHERE recipe_slug = ? AND device_hash = ?').bind(slug, hash).run();
    liked = false;
  } else {
    await DB.prepare('INSERT OR IGNORE INTO likes (recipe_slug, device_hash, created_at) VALUES (?, ?, ?)')
      .bind(slug, hash, nowIso()).run();
    liked = true;
  }
  const count = await readLikeCount(env, slug);
  return json({ ok: true, slug: slug, count: count, liked: liked });
}

export async function onRequest(context) {
  return fail(405, 'METHOD_NOT_ALLOWED', '지원하지 않는 요청 방식이에요.');
}
