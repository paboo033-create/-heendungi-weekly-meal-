// 흰둥이 초간단 식단 — 레시피 목록 카드용 좋아요·댓글 개수 집계 API
//   GET /api/summary                → 전체 { ok, likes:{slug:n}, comments:{slug:n}, liked:[slug...] }
//   GET /api/summary?slugs=a,b,c    → 지정한 slug 만 (최대 200개)
// liked 는 요청한 기기 ID 가 이미 좋아요한 slug 목록(카드의 ❤️ 표시용).
// 개인 정보 없이 개수·slug 만 돌려줍니다. Cache-Control: no-store.

import { json, fail, cleanSlug, deviceFromRequest, hashDevice } from './_lib.js';

const MAX_SLUGS = 200;

function toMap(rows) {
  const out = {};
  const list = (rows && rows.results) || [];
  for (let i = 0; i < list.length; i++) {
    const r = list[i];
    if (r && typeof r.recipe_slug === 'string') out[r.recipe_slug] = typeof r.n === 'number' ? r.n : Number(r.n) || 0;
  }
  return out;
}

export async function onRequestGet(context) {
  const { request, env } = context;
  if (!env || !env.DB) return fail(500, 'NO_DB', '좋아요·댓글 저장소가 아직 연결되지 않았어요.');
  const DB = env.DB;
  const url = new URL(request.url);
  const raw = url.searchParams.get('slugs');

  let slugs = null;
  if (raw !== null) {
    slugs = [];
    const seen = Object.create(null);
    const parts = raw.split(',');
    for (let i = 0; i < parts.length && slugs.length < MAX_SLUGS; i++) {
      const s = cleanSlug(parts[i]);
      if (s && !seen[s]) {
        seen[s] = true;
        slugs.push(s);
      }
    }
    if (slugs.length === 0) return json({ ok: true, likes: {}, comments: {}, liked: [] });
  }

  let likeRows;
  let commentRows;
  if (slugs) {
    const ph = slugs.map(function () { return '?'; }).join(',');
    likeRows = await DB.prepare(
      'SELECT recipe_slug, COUNT(*) AS n FROM likes WHERE recipe_slug IN (' + ph + ') GROUP BY recipe_slug'
    ).bind(...slugs).all();
    commentRows = await DB.prepare(
      'SELECT recipe_slug, COUNT(*) AS n FROM comments WHERE recipe_slug IN (' + ph + ') GROUP BY recipe_slug'
    ).bind(...slugs).all();
  } else {
    likeRows = await DB.prepare('SELECT recipe_slug, COUNT(*) AS n FROM likes GROUP BY recipe_slug').all();
    commentRows = await DB.prepare('SELECT recipe_slug, COUNT(*) AS n FROM comments GROUP BY recipe_slug').all();
  }

  // 이 기기가 이미 좋아요한 레시피 slug (카드 하트 상태용)
  let liked = [];
  const deviceId = deviceFromRequest(request, url);
  if (deviceId) {
    try {
      const hash = await hashDevice(deviceId, env);
      const likedRows = await DB.prepare('SELECT recipe_slug FROM likes WHERE device_hash = ?').bind(hash).all();
      const all = ((likedRows && likedRows.results) || []).map(function (r) { return r.recipe_slug; });
      if (slugs) {
        const wanted = Object.create(null);
        for (let i = 0; i < slugs.length; i++) wanted[slugs[i]] = true;
        liked = all.filter(function (s) { return !!wanted[s]; });
      } else {
        liked = all;
      }
    } catch (e) { liked = []; }
  }

  return json({ ok: true, likes: toMap(likeRows), comments: toMap(commentRows), liked: liked });
}

export async function onRequest(context) {
  return fail(405, 'METHOD_NOT_ALLOWED', '지원하지 않는 요청 방식이에요.');
}
