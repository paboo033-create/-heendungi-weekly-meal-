#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""흰둥이 초간단 식단 — /recipes/ 레시피 백과 정적 페이지 생성 스크립트 (1단계: 22편)

입력
  - data/recipes_featured.json   (큐레이션된 22편 — 재료·계량·조리법·원가·영양·안전 안내·영상 ID)
  - data/recipes_featured.json 의 `site_url` · `updated_at` · `categories` · `disclaimer`

출력 (저장소 루트 기준)
  - recipes/recipes.css                  (전 페이지 공용 스타일 — 크림·밤색·벽돌색 v2.8.1 브랜드 톤)
  - recipes/index.html                   (/recipes/ 목록 — 검색·카테고리 칩)
  - recipes/<slug>/index.html            (상세 22편 — 유튜브 쇼츠 임베드 · 재료 · 조리법 · 안전 · JSON-LD)
  - sitemap.xml                          (홈 + /privacy + /recipes/ + 상세 22)

원칙
  - 새 도메인/서버 없음. Cloudflare Pages 정적 사이트 안에만 만든다.
  - 외부 스크립트·추적·폰트 CDN 없음 (인라인 CSS 1개 + 검색용 인라인 JS 뿐).
  - 가격·영양 수치는 데이터 파일에 적힌 값만 그대로 표기한다 (스크립트가 새 숫자를 만들지 않음).
  - 2단계(549편 확장)에서는 data/recipes_featured.json 의 items 에 같은 스키마 항목을 추가하고
    이 스크립트를 다시 실행하면 된다 (페이지·sitemap·JSON-LD 가 모두 자동 생성됨).

사용법
    python3 scripts/build_recipes.py            # 생성
    python3 scripts/build_recipes.py --check    # 생성 없이 데이터 검증만
"""
import argparse
import html
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
DATA_PATH = os.path.join(REPO, 'data', 'recipes_featured.json')
RECIPES_DIR = os.path.join(REPO, 'recipes')
SITEMAP_PATH = os.path.join(REPO, 'sitemap.xml')

ALLOWED_CATS = ['덮밥·한그릇', '국·찜·반찬', '간편식·소스', '먹거리 정보']
SLUG_RE = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')
YTID_RE = re.compile(r'^[A-Za-z0-9_-]{11}$')
THUMB = 'https://i.ytimg.com/vi/%s/hqdefault.jpg'
EMBED = 'https://www.youtube-nocookie.com/embed/%s'
WATCH = 'https://www.youtube.com/shorts/%s'


def esc(s):
    return html.escape(str(s), quote=True)


def jsonld(obj):
    s = json.dumps(obj, ensure_ascii=False, indent=None, separators=(',', ':'))
    return s.replace('</', '<\\/')


def comma(n):
    return '{:,}'.format(int(n))


def num_text(v):
    """245.0 -> '245', 16.4 -> '16.4'"""
    if v is None:
        return None
    f = float(v)
    if f == int(f):
        return str(int(f))
    return ('%.1f' % f).rstrip('0').rstrip('.')


def load_data():
    with open(DATA_PATH, encoding='utf-8') as f:
        return json.load(f)


def validate(doc):
    errs = []
    items = doc.get('items') or []
    if not items:
        errs.append('items 가 비어 있음')
    eps = [it.get('ep') for it in items]
    if eps != list(range(1, len(items) + 1)):
        errs.append('ep 번호가 1..N 연속이 아님: %r' % eps)
    slugs = set()
    yt_ids = set()
    for it in items:
        tag = '#%s %s' % (it.get('ep'), it.get('slug'))
        for k in ('ep', 'slug', 'youtube_id', 'kind', 'category', 'title', 'summary', 'keywords'):
            if not it.get(k):
                errs.append('%s: 필수 필드 %s 없음' % (tag, k))
        if not SLUG_RE.match(it.get('slug', '')):
            errs.append('%s: slug 가 ASCII 소문자/숫자/하이픈이 아님' % tag)
        if it.get('slug') in slugs:
            errs.append('%s: slug 중복' % tag)
        slugs.add(it.get('slug'))
        if not YTID_RE.match(it.get('youtube_id', '')):
            errs.append('%s: youtube_id 형식 오류' % tag)
        if it.get('youtube_id') in yt_ids:
            errs.append('%s: youtube_id 중복' % tag)
        yt_ids.add(it.get('youtube_id'))
        if it.get('youtube_id') == 'XRedYfcZoEs':
            errs.append('%s: 삭제된 구 17편 영상 ID(XRedYfcZoEs) 사용 금지' % tag)
        if it.get('category') not in doc.get('categories', ALLOWED_CATS):
            errs.append('%s: 알 수 없는 카테고리 %r' % (tag, it.get('category')))
        if it.get('kind') == 'recipe':
            for k in ('title', 'summary', 'role_text', 'time_chip', 'time_detail', 'cost_chip', 'cost_label',
                      'db_id', 'kcal', 'protein_g', 'cost_krw', 'ingredients', 'steps', 'safety'):
                if it.get(k) in (None, '', []):
                    errs.append('%s: 요리 필수 필드 %s 없음' % (tag, k))
            for ing in it.get('ingredients', []):
                if not ing.get('name') or not ing.get('amount'):
                    errs.append('%s: 재료 name/amount 누락' % tag)
            if 'g' not in ' '.join(i.get('amount', '') for i in it.get('ingredients', [])) and \
               '개' not in ' '.join(i.get('amount', '') for i in it.get('ingredients', [])):
                errs.append('%s: 재료 계량에 g/mL 등 단위가 보이지 않음' % tag)
        elif it.get('kind') == 'info':
            if not it.get('info_sections'):
                errs.append('%s: 정보형 info_sections 없음' % tag)
        else:
            errs.append('%s: kind 는 recipe 또는 info 여야 함' % tag)
        blob = json.dumps(it, ensure_ascii=False)
        if '배달 12,000원' in blob or '배달 12000원' in blob:
            errs.append('%s: 배달 가격 특정 숫자 단정 금지 위반' % tag)
        for m in re.findall(r'https?://[^\s"\']+', blob):
            if 'coupang' in m.lower() or 'link.coupang' in m.lower():
                errs.append('%s: 쿠팡 URL 삽입 금지 위반 (%s)' % (tag, m))
    return errs


CSS = r'''/* 흰둥이 레시피 백과 — /recipes/ 공용 스타일
 * v2.8.1 브랜드 톤(크림 #FBF6EE · 밤색 #4F2817 · 벽돌색 #B84438)을 privacy.html 에서 그대로 계승.
 * 모바일 우선 · 외부 폰트/스크립트 없음 · 가로 스크롤 없음.
 */
:root {
  --cream: #FBF6EE;
  --card: #FFFCF7;
  --brown: #4F2817;
  --brown-soft: #6A3A22;
  --brown-quiet: #8A5A44;
  --line: #E4C9AE;
  --line-soft: #F0DFCB;
  --brick: #B84438;
  --brick-deep: #A3392E;
  --brick-soft: #FBE1D9;
  --chip: #F5EBDD;
  --gold-soft: #FFF4E0;
}
* { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; scroll-behavior: smooth; }
html, body {
  margin: 0;
  padding: 0;
  background: var(--cream);
  color: var(--brown);
  font-family: Pretendard, system-ui, -apple-system, "Segoe UI", "Malgun Gothic", sans-serif;
  font-variant-numeric: tabular-nums;
  word-break: keep-all;
  overflow-wrap: break-word;
  -webkit-tap-highlight-color: transparent;
}
body { padding-bottom: calc(20px + env(safe-area-inset-bottom)); }
a { color: inherit; }
img { max-width: 100%; height: auto; display: block; }
button { font-family: inherit; }
h1, h2, h3, p, ul, ol { margin-top: 0; }

.wrap { width: 100%; max-width: 1040px; margin: 0 auto; padding: 14px 16px 22px; min-width: 0; }
.wrap.narrow { max-width: 760px; }

/* ---------- 상단 바 ---------- */
.topbar { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin: 2px 0 14px; flex-wrap: wrap; }
.brand { display: inline-flex; align-items: center; gap: 9px; min-height: 44px; text-decoration: none; min-width: 0; }
.brand-avatar {
  width: 42px; height: 42px; padding: 1px; object-fit: contain; flex: 0 0 auto; border-radius: 50%;
  background: radial-gradient(circle at 50% 42%, #FFF8EA 0%, #FBEBD0 72%, #F3DDB8 100%);
  border: 2px solid #F0D6AE;
}
.brand-name { font-size: 16.5px; font-weight: 900; letter-spacing: -.02em; color: var(--brown); line-height: 1.2; }
.back-btn {
  display: inline-flex; align-items: center; justify-content: center; min-height: 44px; max-width: 100%;
  padding: 0 15px; border-radius: 999px; border: 2px solid #C2544A; background: var(--card);
  color: var(--brown); font-size: 13.5px; font-weight: 800; letter-spacing: -.01em; line-height: 1.2;
  text-decoration: none; white-space: nowrap; transition: transform .08s ease;
}
.back-btn:active { transform: scale(.98); }
.back-btn:focus-visible, .brand:focus-visible { outline: 3px solid var(--brick); outline-offset: 2px; border-radius: 999px; }

/* ---------- 공통 배지·버튼 ---------- */
.badge {
  display: inline-block; padding: 4px 10px; border-radius: 999px; background: var(--brick-soft);
  color: var(--brick-deep); font-size: 12px; font-weight: 800; line-height: 1.3; white-space: nowrap;
}
.badge.ep { background: var(--brown); color: #FFF8EF; }
.badge.role { background: var(--chip); color: var(--brown-soft); }
.badge.info { background: #E7F0E4; color: #2F5A36; }
.cta-btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 6px; min-height: 50px;
  padding: 0 22px; border-radius: 999px; background: var(--brick); color: #FFFFFF;
  font-size: 15px; font-weight: 800; letter-spacing: -.01em; line-height: 1.25; text-align: center;
  text-decoration: none; box-shadow: 0 6px 14px rgba(184, 68, 56, .22); transition: transform .08s ease;
}
.cta-btn:active { transform: scale(.985); }
.cta-btn:focus-visible { outline: 3px solid var(--brick); outline-offset: 3px; }
.cta-btn.ghost { background: var(--card); color: var(--brown); border: 2px solid #C2544A; box-shadow: none; }
.cta-btn.sm { min-height: 44px; padding: 0 16px; font-size: 13.5px; }

/* ---------- 목록: 히어로 ---------- */
.page-hero { text-align: center; padding: 4px 2px 10px; }
.page-hero h1 { margin: 10px 0 0; font-size: clamp(24px, 6.6vw, 34px); font-weight: 900; letter-spacing: -.03em; line-height: 1.22; color: var(--brown); }
.hero-sub { margin: 8px auto 0; max-width: 560px; font-size: 14px; font-weight: 600; color: var(--brown-soft); line-height: 1.55; }
.hero-cta { display: flex; justify-content: center; margin: 14px 0 0; }

/* ---------- 목록: 검색·카테고리 ---------- */
.tools { position: sticky; top: 0; z-index: 20; background: var(--cream); padding: 8px 0 10px; margin: 2px 0 2px; box-shadow: 0 10px 10px -8px rgba(79, 40, 23, .08); }
.search-box { position: relative; }
.search-ico { position: absolute; left: 14px; top: 50%; transform: translateY(-50%); font-size: 17px; opacity: .65; pointer-events: none; }
.search-input {
  width: 100%; min-height: 50px; padding: 0 46px 0 42px; border-radius: 16px; border: 2px solid var(--line);
  background: var(--card); color: var(--brown); font-size: 16px; font-weight: 600; outline: none;
  -webkit-appearance: none; appearance: none;
}
.search-input::placeholder { color: #B08A70; font-weight: 500; }
.search-input:focus { border-color: var(--brick); box-shadow: 0 0 0 3px rgba(184, 68, 56, .14); }
.search-clear {
  position: absolute; right: 8px; top: 50%; transform: translateY(-50%); width: 38px; height: 38px;
  border: 0; border-radius: 50%; background: var(--chip); color: var(--brown-soft); font-size: 16px; font-weight: 800;
  cursor: pointer; display: none; align-items: center; justify-content: center;
}
.search-clear.show { display: inline-flex; }
.cat-chips { display: flex; flex-wrap: wrap; gap: 7px; margin-top: 9px; }
.cat-chip {
  display: inline-flex; align-items: center; gap: 5px; min-height: 40px; padding: 0 13px; border-radius: 999px;
  border: 1.5px solid var(--line); background: var(--card); color: var(--brown-soft);
  font-size: 13px; font-weight: 800; cursor: pointer; white-space: nowrap;
}
.cat-chip .n { font-size: 11.5px; font-weight: 700; opacity: .7; }
.cat-chip[aria-pressed="true"] { background: var(--brown); border-color: var(--brown); color: #FFF8EF; }
.cat-chip:focus-visible { outline: 3px solid var(--brick); outline-offset: 2px; }
.result-line { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin: 8px 2px 10px; font-size: 12.5px; font-weight: 700; color: var(--brown-quiet); }
.result-line b { color: var(--brick-deep); font-weight: 900; }

/* ---------- 목록: 카드 그리드 ---------- */
.grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.r-card { min-width: 0; }
.r-card[hidden] { display: none; }
.r-link {
  display: flex; flex-direction: column; height: 100%; min-width: 0; overflow: hidden;
  background: var(--card); border: 2px solid var(--line); border-radius: 18px; text-decoration: none;
  transition: transform .08s ease, box-shadow .15s ease, border-color .15s ease;
}
.r-link:active { transform: scale(.985); }
.r-link:focus-visible { outline: 3px solid var(--brick); outline-offset: 2px; }
@media (hover: hover) {
  .r-link:hover { border-color: #D9AE89; box-shadow: 0 6px 16px rgba(79, 40, 23, .10); }
}
.r-thumb { position: relative; aspect-ratio: 4 / 3; background: #EFE4D4; overflow: hidden; }
.r-thumb img { width: 100%; height: 100%; object-fit: cover; }
.r-ep {
  position: absolute; left: 7px; top: 7px; padding: 3px 8px; border-radius: 999px;
  background: rgba(47, 22, 11, .82); color: #FFFFFF; font-size: 11px; font-weight: 800; letter-spacing: .02em;
}
.r-kind {
  position: absolute; right: 7px; top: 7px; padding: 3px 8px; border-radius: 999px;
  background: rgba(184, 68, 56, .94); color: #FFFFFF; font-size: 10.5px; font-weight: 800;
}
.r-body { display: flex; flex-direction: column; gap: 5px; flex: 1; padding: 9px 10px 11px; min-width: 0; }
.r-cat { font-size: 10.5px; font-weight: 800; color: var(--brick-deep); letter-spacing: -.01em; }
.r-title { margin: 0; font-size: 14.5px; font-weight: 800; line-height: 1.32; letter-spacing: -.02em; color: var(--brown); }
.r-chips { display: flex; flex-wrap: wrap; gap: 4px; margin: auto 0 0; padding: 4px 0 0; list-style: none; }
.r-chips li { padding: 3px 7px; border-radius: 8px; background: var(--chip); color: var(--brown-soft); font-size: 10.5px; font-weight: 700; line-height: 1.3; white-space: nowrap; }
.r-chips li.kcal { background: var(--gold-soft); color: #7A4A12; }
.empty {
  display: none; text-align: center; padding: 28px 14px; border: 2px dashed var(--line); border-radius: 18px;
  color: var(--brown-quiet); font-size: 14px; font-weight: 700; line-height: 1.6;
}
.empty.show { display: block; }
.empty button {
  margin-top: 10px; min-height: 42px; padding: 0 16px; border-radius: 999px; border: 2px solid #C2544A;
  background: var(--card); color: var(--brown); font-size: 13px; font-weight: 800; cursor: pointer;
}

.disclaimer { margin: 16px 0 0; padding: 12px 14px; border-radius: 14px; background: var(--chip); color: var(--brown-soft); font-size: 12.5px; line-height: 1.65; }
.bottom-cta { display: flex; justify-content: center; margin: 16px 0 0; }

/* ---------- 상세: 브레드크럼·히어로 ---------- */
.crumbs { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; margin: 0 0 8px; font-size: 12.5px; font-weight: 700; color: var(--brown-quiet); line-height: 1.5; }
.crumbs a { color: var(--brown-quiet); text-decoration: underline; text-underline-offset: 2px; }
.crumbs .sep { opacity: .55; }
.crumbs [aria-current] { color: var(--brown); font-weight: 800; }
.d-hero { padding: 0 2px 6px; }
.d-badges { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 8px; }
.d-hero h1 { margin: 0; font-size: clamp(23px, 6.4vw, 32px); font-weight: 900; letter-spacing: -.03em; line-height: 1.24; color: var(--brown); }
.d-summary { margin: 8px 0 0; font-size: 14.5px; font-weight: 600; color: var(--brown-soft); line-height: 1.6; }
.fact-chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 12px 0 0; padding: 0; list-style: none; }
.fact-chips li {
  display: inline-flex; align-items: baseline; gap: 5px; padding: 7px 11px; border-radius: 12px;
  background: var(--card); border: 1.5px solid var(--line); font-size: 13px; font-weight: 800; color: var(--brown); line-height: 1.3;
}
.fact-chips .k { font-size: 11px; font-weight: 700; color: var(--brown-quiet); }
.fact-chips li.cost { border-color: #E3B48F; background: var(--gold-soft); }
.fine { margin: 8px 2px 0; font-size: 11.5px; font-weight: 600; color: var(--brown-quiet); line-height: 1.55; }

/* ---------- 상세: 영상 ---------- */
.video-card { margin: 12px 0; padding: 12px; border-radius: 22px; background: var(--card); border: 2px solid var(--line); }
.video-frame { width: min(100%, 350px); margin: 0 auto; aspect-ratio: 9 / 16; border-radius: 16px; overflow: hidden; background: #000; }
.video-frame iframe { display: block; width: 100%; height: 100%; border: 0; }
.video-actions { display: flex; align-items: center; justify-content: center; flex-wrap: wrap; gap: 8px 10px; margin-top: 12px; }
.yt-btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 6px; min-height: 46px; padding: 0 18px;
  border-radius: 999px; background: #D93025; color: #FFFFFF; font-size: 13.5px; font-weight: 800; text-decoration: none; white-space: nowrap;
}
.yt-btn:active { transform: scale(.985); }
.yt-btn:focus-visible { outline: 3px solid var(--brick); outline-offset: 2px; }
.video-src { font-size: 12px; font-weight: 700; color: var(--brown-quiet); }

/* ---------- 상세: 카드 ---------- */
.card {
  background: var(--card); border: 2px solid var(--line); border-radius: 20px; padding: 15px 15px 14px;
  margin: 0 0 12px; min-width: 0;
}
.card h2 { display: flex; align-items: center; gap: 8px; margin: 0 0 10px; font-size: 17px; font-weight: 800; line-height: 1.35; letter-spacing: -.02em; color: var(--brown); flex-wrap: wrap; }
.card h2 .sub { font-size: 12px; font-weight: 700; color: var(--brown-quiet); }
.num {
  flex: 0 0 auto; display: inline-flex; align-items: center; justify-content: center; width: 24px; height: 24px;
  border-radius: 50%; background: var(--brick); color: #FFFFFF; font-size: 12.5px; font-weight: 800; line-height: 1;
}
.num.warn { background: #9A5B12; }
.ing-list { list-style: none; margin: 0; padding: 0; border-top: 1.5px solid var(--line-soft); }
.ing-list li { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; padding: 9px 2px; border-bottom: 1px dashed var(--line); }
.ing-name { flex: 0 0 auto; max-width: 42%; font-size: 14px; font-weight: 800; color: var(--brown); line-height: 1.5; }
.ing-amt { min-width: 0; text-align: right; font-size: 13.5px; font-weight: 600; color: var(--brown-soft); line-height: 1.5; }
.note { margin: 10px 0 0; padding: 10px 12px; border-radius: 12px; background: var(--chip); font-size: 12.5px; font-weight: 600; line-height: 1.6; color: var(--brown-soft); }

.steps { counter-reset: step; list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 11px; }
.steps li { position: relative; padding-left: 34px; font-size: 14.5px; line-height: 1.68; color: var(--brown-soft); }
.steps li::before {
  counter-increment: step; content: counter(step); position: absolute; left: 0; top: 2px; width: 24px; height: 24px;
  border-radius: 50%; background: var(--brick); color: #FFFFFF; font-size: 12.5px; font-weight: 800;
  display: flex; align-items: center; justify-content: center; line-height: 1;
}
.safety { border-color: #E6C39C; background: #FFF8EC; }
.safety ul, .notes ul { margin: 0; padding: 0 0 0 18px; }
.safety li, .notes li { margin: 5px 0; font-size: 13.5px; line-height: 1.65; color: var(--brown-soft); }
.safety li::marker { color: #9A5B12; }
.notes li::marker { color: var(--brick); }
.source-line { margin: 10px 0 0; font-size: 11.5px; color: var(--brown-quiet); line-height: 1.55; }

.info-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 9px; }
.info-item { padding: 12px 13px; border-radius: 14px; background: var(--cream); border: 1.5px solid var(--line-soft); min-width: 0; }
.info-label { display: inline-block; margin-bottom: 5px; padding: 3px 9px; border-radius: 999px; background: var(--brick-soft); color: var(--brick-deep); font-size: 11.5px; font-weight: 800; line-height: 1.35; }
.info-title { margin: 0; font-size: 15px; font-weight: 800; line-height: 1.4; color: var(--brown); }
.info-meta { display: inline-block; margin-left: 4px; font-size: 12.5px; font-weight: 800; color: var(--brick-deep); }
.info-desc { margin: 4px 0 0; font-size: 13.5px; font-weight: 600; line-height: 1.6; color: var(--brown-soft); }

.cta-row { display: flex; flex-direction: column; gap: 8px; margin: 14px 0 0; }
.pager { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin: 14px 0 0; }
.pager a, .pager .spacer { min-width: 0; border-radius: 16px; }
.pager a {
  display: flex; flex-direction: column; gap: 2px; padding: 11px 12px; background: var(--card);
  border: 2px solid var(--line); text-decoration: none; transition: transform .08s ease;
}
.pager a:active { transform: scale(.985); }
.pager a:focus-visible { outline: 3px solid var(--brick); outline-offset: 2px; }
.pager .dir { font-size: 11.5px; font-weight: 800; color: var(--brick-deep); }
.pager .t { font-size: 13px; font-weight: 800; line-height: 1.35; color: var(--brown); }
.pager a.next { text-align: right; align-items: flex-end; }
.pager .spacer { visibility: hidden; }

/* ---------- 푸터 ---------- */
.site-foot { margin: 22px 0 0; padding: 12px 4px 2px; text-align: center; color: var(--brown-quiet); font-size: 12.5px; line-height: 1.8; }
.site-foot p { margin: 0 0 2px; }
.site-foot a { color: var(--brick-deep); font-weight: 800; text-decoration: underline; text-underline-offset: 2px; }
.site-foot .dot { margin: 0 6px; color: var(--line); }
.site-foot .foot-name { color: var(--brown); font-weight: 800; }

/* ---------- 반응형 ---------- */
@media (max-width: 359px) {
  .wrap { padding: 12px 13px 20px; }
  .grid { grid-template-columns: 1fr; }
  .r-title { font-size: 15.5px; }
  .card { padding: 14px 13px 13px; }
  .ing-name { max-width: 46%; }
  .fact-chips li { font-size: 12.5px; }
  .cta-btn { width: 100%; padding: 0 14px; }
}
@media (min-width: 640px) {
  .grid { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; }
  .r-title { font-size: 15.5px; }
  .r-body { padding: 11px 12px 13px; }
  .r-chips li { font-size: 11px; }
  .cta-row { flex-direction: row; justify-content: center; flex-wrap: wrap; }
  .cta-row .cta-btn { min-width: 220px; }
}
@media (min-width: 960px) {
  .grid { grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px; }
  .wrap { padding-top: 18px; }
  .wrap.narrow { padding-left: 20px; padding-right: 20px; }
}
@media (max-width: 370px) {
  .card p, .card li { font-size: 13.5px; }
  .steps li { font-size: 14px; }
}
@media (prefers-reduced-motion: reduce) {
  html { scroll-behavior: auto; }
  .r-link, .cta-btn, .back-btn, .pager a { transition: none; }
}
'''


def head_common(title, desc, canonical, og_image, og_type='website', extra_jsonld=None):
    out = []
    out.append('<!DOCTYPE html>')
    out.append('<html lang="ko">')
    out.append('<head>')
    out.append('<meta charset="utf-8">')
    out.append('<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">')
    out.append('<meta name="theme-color" content="#FBF6EE">')
    out.append('<title>%s</title>' % esc(title))
    out.append('<meta name="description" content="%s">' % esc(desc))
    out.append('<link rel="canonical" href="%s">' % esc(canonical))
    out.append('<link rel="manifest" href="/manifest.webmanifest">')
    out.append('<link rel="apple-touch-icon" href="/assets/icons/apple-touch-icon.png">')
    out.append('<link rel="icon" type="image/png" sizes="192x192" href="/assets/icons/icon-192.png">')
    out.append('<link rel="stylesheet" href="/recipes/recipes.css">')
    out.append('<meta property="og:type" content="%s">' % og_type)
    out.append('<meta property="og:site_name" content="흰둥이 초간단 식단">')
    out.append('<meta property="og:locale" content="ko_KR">')
    out.append('<meta property="og:title" content="%s">' % esc(title))
    out.append('<meta property="og:description" content="%s">' % esc(desc))
    out.append('<meta property="og:url" content="%s">' % esc(canonical))
    if og_image:
        out.append('<meta property="og:image" content="%s">' % esc(og_image))
        out.append('<meta name="twitter:card" content="summary_large_image">')
    else:
        out.append('<meta name="twitter:card" content="summary">')
    out.append('<meta name="twitter:title" content="%s">' % esc(title))
    out.append('<meta name="twitter:description" content="%s">' % esc(desc))
    for obj in (extra_jsonld or []):
        out.append('<script type="application/ld+json">%s</script>' % jsonld(obj))
    out.append('</head>')
    return '\n'.join(out)


def foot(site, include_disclaimer=True, disclaimer=''):
    rows = []
    if include_disclaimer and disclaimer:
        rows.append('  <p class="disclaimer">%s</p>' % esc(disclaimer))
    rows.append('  <footer class="site-foot">')
    rows.append('    <p><a href="/recipes/">레시피 백과</a><span class="dot">·</span><a href="/">식단 계산기</a><span class="dot">·</span><a href="/privacy">개인정보처리방침</a></p>')
    rows.append('    <p><span class="foot-name">흰둥이 초간단 식단</span> · 영상 <a href="https://www.youtube.com/@HAPPYJOIN-q1o" target="_blank" rel="noopener">흰둥이 먹거리정보</a></p>')
    rows.append('  </footer>')
    rows.append('</div>')
    rows.append('</body>')
    rows.append('</html>')
    return '\n'.join(rows)


def fact_chips_html(it):
    chips = []
    if it['kind'] == 'recipe':
        chips.append('<li><span class="k">시간</span> %s</li>' % esc(it['time_detail']))
        chips.append('<li class="cost"><span class="k">재료비</span> %s</li>' % esc(it['cost_label']))
        if it.get('kcal') is not None:
            chips.append('<li><span class="k">열량</span> 약 %s kcal</li>' % num_text(it['kcal']))
        if it.get('protein_g') is not None:
            chips.append('<li><span class="k">단백질</span> %s g</li>' % num_text(it['protein_g']))
    else:
        chips.append('<li class="cost"><span class="k">정보형</span> %s</li>' % esc(it.get('info_meta', '먹거리 정보')))
    return '\n      '.join(chips)


def video_card(it, ep):
    yid = it['youtube_id']
    return f'''  <section class="video-card" aria-label="유튜브 쇼츠 영상">
    <div class="video-frame">
      <iframe src="{EMBED % yid}" title="{esc(it['title'])} 유튜브 쇼츠 영상" loading="lazy" allow="accelerometer; encrypted-media; gyroscope; picture-in-picture; web-share" referrerpolicy="strict-origin-when-cross-origin" allowfullscreen></iframe>
    </div>
    <div class="video-actions">
      <a class="yt-btn" href="{WATCH % yid}" target="_blank" rel="noopener">▶ YouTube에서 열기</a>
      <span class="video-src">흰둥이 먹거리정보 #{ep:02d}</span>
    </div>
  </section>'''


def build_detail(it, items, doc):
    site = doc['site_url'].rstrip('/')
    ep = it['ep']
    slug = it['slug']
    canonical = f'{site}/recipes/{slug}/'
    thumb = THUMB % it['youtube_id']
    title_tag = '%s · 흰둥이 레시피 백과' % it['title']
    desc = it['summary']
    if it['kind'] == 'recipe':
        desc = '%s 재료비 %s · 시간 %s' % (it['summary'], it['cost_label'], it['time_detail'])
    if len(desc) > 155:
        desc = desc[:152].rstrip() + '…'

    jsonlds = []
    if it['kind'] == 'recipe':
        m = re.search(r'(\d+)', it['time_detail'])
        mins = int(m.group(1)) if m else None
        ing = ['%s %s' % (i['name'], i['amount']) for i in it['ingredients']]
        instr = [{'@type': 'HowToStep', 'position': n, 'text': s} for n, s in enumerate(it['steps'], 1)]
        nutrition = {'@type': 'NutritionInformation'}
        if it.get('kcal') is not None:
            nutrition['calories'] = '%s kcal' % num_text(it['kcal'])
        if it.get('protein_g') is not None:
            nutrition['proteinContent'] = '%s g' % num_text(it['protein_g'])
        nutrition['servingSize'] = it.get('nutrition_basis', '1인분 기준')
        rec = {
            '@context': 'https://schema.org',
            '@type': 'Recipe',
            'name': it['title'],
            'description': it['summary'],
            'url': canonical,
            'mainEntityOfPage': canonical,
            'image': [thumb],
            'inLanguage': 'ko',
            'recipeCategory': it['category'],
            'recipeCuisine': '한식',
            'keywords': ', '.join(it['keywords'][:12]),
            'recipeYield': it['role_text'].split('·')[0].strip() if '·' in it['role_text'] else '1인분',
            'recipeIngredient': ing,
            'recipeInstructions': instr,
            'nutrition': nutrition,
            'author': {'@type': 'Organization', 'name': doc['channel']['name'], 'url': doc['channel']['url']},
            'publisher': {'@type': 'Organization', 'name': '흰둥이 초간단 식단', 'url': site + '/'},
        }
        if mins:
            rec['totalTime'] = 'PT%dM' % mins
        jsonlds.append(rec)
    jsonlds.append({
        '@context': 'https://schema.org',
        '@type': 'BreadcrumbList',
        'itemListElement': [
            {'@type': 'ListItem', 'position': 1, 'name': '홈', 'item': site + '/'},
            {'@type': 'ListItem', 'position': 2, 'name': '레시피 백과', 'item': site + '/recipes/'},
            {'@type': 'ListItem', 'position': 3, 'name': it['title'], 'item': canonical},
        ],
    })

    prev_it = items[ep - 2] if ep > 1 else None
    next_it = items[ep] if ep < len(items) else None

    body = []
    body.append(head_common(title_tag, desc, canonical, thumb, 'article', jsonlds))
    body.append('<body>')
    body.append('<div class="wrap narrow">')
    body.append('  <header class="topbar">')
    body.append('    <a class="back-btn" href="/recipes/">← 레시피 백과</a>')
    body.append(f'    <span class="badge ep">#{ep:02d}</span>')
    body.append('  </header>')
    body.append('  <nav class="crumbs" aria-label="현재 위치">')
    body.append('    <a href="/">홈</a><span class="sep">/</span><a href="/recipes/">레시피 백과</a><span class="sep">/</span><span aria-current="page">%s</span>' % esc(it['title']))
    body.append('  </nav>')
    body.append('  <main>')
    body.append('  <article>')
    body.append('    <div class="d-hero">')
    body.append('      <div class="d-badges">')
    body.append('        <span class="badge">%s</span>' % esc(it['category']))
    if it['kind'] == 'recipe':
        body.append('        <span class="badge role">%s</span>' % esc(it['role_text']))
    else:
        body.append('        <span class="badge info">정보형</span>')
    body.append('      </div>')
    body.append('      <h1>%s</h1>' % esc(it['title']))
    body.append('      <p class="d-summary">%s</p>' % esc(it['summary']))
    body.append('      <ul class="fact-chips">')
    body.append('      %s' % fact_chips_html(it))
    body.append('      </ul>')
    if it['kind'] == 'recipe':
        fine_bits = []
        if it.get('time_note'):
            fine_bits.append('⏱ %s' % it['time_note'])
        basis = it.get('nutrition_basis')
        if basis and basis != '1인분 기준':
            fine_bits.append('영양·재료비는 %s 기준이에요.' % basis)
        fine_bits.append('가격·영양 수치는 추정치예요. 실제 가격·소비기한은 구매처와 제품 포장을 확인하세요.')
        body.append('      <p class="fine">%s</p>' % esc(' '.join(fine_bits)))
    body.append('    </div>')
    body.append('')
    body.append(video_card(it, ep))
    body.append('')

    if it['kind'] == 'recipe':
        body.append('    <section class="card" aria-labelledby="sec-ing">')
        body.append('      <h2 id="sec-ing"><span class="num">1</span>재료 · 계량 <span class="sub">%s</span></h2>' % esc(it['role_text']))
        body.append('      <ul class="ing-list">')
        for ing in it['ingredients']:
            body.append('        <li><span class="ing-name">%s</span><span class="ing-amt">%s</span></li>' % (esc(ing['name']), esc(ing['amount'])))
        body.append('      </ul>')
        body.append('      <p class="note">%s</p>' % esc(it.get('ingredient_note', '')))
        body.append('    </section>')
        body.append('')
        body.append('    <section class="card" aria-labelledby="sec-steps">')
        body.append('      <h2 id="sec-steps"><span class="num">2</span>만드는 법</h2>')
        body.append('      <ol class="steps">')
        for s in it['steps']:
            body.append('        <li>%s</li>' % esc(s))
        body.append('      </ol>')
        body.append('    </section>')
        body.append('')
        body.append('    <section class="card safety" aria-labelledby="sec-safe">')
        body.append('      <h2 id="sec-safe"><span class="num warn">!</span>보관 · 안전 안내</h2>')
        body.append('      <ul>')
        for s in it['safety']:
            body.append('        <li>%s</li>' % esc(s))
        body.append('      </ul>')
        body.append('      <p class="source-line">재료·계량·영양: 흰둥이 초간단 레시피 DB %s (%s) · 영상: 흰둥이 먹거리정보 #%02d · 알레르기·교차오염 여부는 보장하지 않아요.</p>' % (esc(it['db_version']), esc(it['db_id']), ep))
        body.append('    </section>')
    else:
        for n, sec in enumerate(it['info_sections'], 1):
            body.append('    <section class="card" aria-labelledby="sec-%d">' % n)
            body.append('      <h2 id="sec-%d"><span class="num">%d</span>%s</h2>' % (n, n, esc(sec['heading'])))
            body.append('      <ul class="info-list">')
            for row in sec['items']:
                meta = (' <span class="info-meta">%s</span>' % esc(row['meta'])) if row.get('meta') else ''
                body.append('        <li class="info-item">')
                body.append('          <span class="info-label">%s</span>' % esc(row['label']))
                body.append('          <p class="info-title">%s%s</p>' % (esc(row['title']), meta))
                body.append('          <p class="info-desc">%s</p>' % esc(row['desc']))
                body.append('        </li>')
            body.append('      </ul>')
            body.append('    </section>')
            body.append('')
        body.append('    <section class="card notes" aria-labelledby="sec-notes">')
        body.append('      <h2 id="sec-notes"><span class="num warn">!</span>꼭 읽어 주세요</h2>')
        body.append('      <ul>')
        for s in it.get('notes', []):
            body.append('        <li>%s</li>' % esc(s))
        body.append('      </ul>')
        body.append('      <p class="source-line">정보 출처: 흰둥이 먹거리정보 #%02d 영상과 설명란 · 페이지 정리: 흰둥이 초간단 식단</p>' % ep)
        body.append('    </section>')
    body.append('')
    body.append('    <nav class="cta-row" aria-label="이어서 하기">')
    body.append('      <a class="cta-btn" href="/">7일 식단 자동 계산하기 →</a>')
    body.append('      <a class="cta-btn ghost" href="/recipes/">전체 레시피 보기</a>')
    body.append('    </nav>')
    body.append('')
    body.append('    <nav class="pager" aria-label="이전·다음 레시피">')
    if prev_it:
        body.append('      <a class="prev" href="/recipes/%s/"><span class="dir">← 이전 · #%02d</span><span class="t">%s</span></a>' % (prev_it['slug'], prev_it['ep'], esc(prev_it['title'])))
    else:
        body.append('      <span class="spacer" aria-hidden="true"></span>')
    if next_it:
        body.append('      <a class="next" href="/recipes/%s/"><span class="dir">다음 · #%02d →</span><span class="t">%s</span></a>' % (next_it['slug'], next_it['ep'], esc(next_it['title'])))
    else:
        body.append('      <span class="spacer" aria-hidden="true"></span>')
    body.append('    </nav>')
    body.append('  </article>')
    body.append('  </main>')
    body.append(foot(site, True, doc.get('disclaimer', '')))
    return '\n'.join(body) + '\n'


LIST_JS = r'''<script>
(function () {
  var input = document.getElementById('recipeSearch');
  var clearBtn = document.getElementById('searchClear');
  var chips = Array.prototype.slice.call(document.querySelectorAll('.cat-chip'));
  var cards = Array.prototype.slice.call(document.querySelectorAll('.r-card'));
  var countEl = document.getElementById('resultCount');
  var emptyEl = document.getElementById('emptyState');
  var emptyReset = document.getElementById('emptyReset');
  var cat = 'all';
  function norm(s) { return (s || '').toLowerCase().replace(/\s+/g, ''); }
  function apply() {
    var q = norm(input.value);
    var shown = 0;
    cards.forEach(function (c) {
      var okCat = cat === 'all' || c.getAttribute('data-cat') === cat;
      var okQ = !q || norm(c.getAttribute('data-search')).indexOf(q) >= 0;
      var on = okCat && okQ;
      c.hidden = !on;
      if (on) shown++;
    });
    countEl.textContent = String(shown);
    emptyEl.classList.toggle('show', shown === 0);
    clearBtn.classList.toggle('show', input.value.length > 0);
  }
  input.addEventListener('input', apply);
  clearBtn.addEventListener('click', function () { input.value = ''; apply(); input.focus(); });
  chips.forEach(function (ch) {
    ch.addEventListener('click', function () {
      cat = ch.getAttribute('data-cat') || 'all';
      chips.forEach(function (c) { c.setAttribute('aria-pressed', c === ch ? 'true' : 'false'); });
      apply();
    });
  });
  emptyReset.addEventListener('click', function () {
    input.value = '';
    cat = 'all';
    chips.forEach(function (c) { c.setAttribute('aria-pressed', c.getAttribute('data-cat') === 'all' ? 'true' : 'false'); });
    apply();
  });
  apply();
})();
</script>'''


def build_list(doc):
    site = doc['site_url'].rstrip('/')
    items = doc['items']
    cats = doc['categories']
    total = len(items)
    recipe_n = sum(1 for i in items if i['kind'] == 'recipe')
    info_n = total - recipe_n
    canonical = site + '/recipes/'
    title = '흰둥이 레시피 백과 — 초간단 레시피 %d편' % total
    desc = ('유튜브 흰둥이 먹거리정보의 초간단 레시피 %d편을 한곳에. 재료·계량·만드는 법·예상 재료비와 영양을 '
            '영상과 함께 확인하고, 식단 계산기로 7일 식단까지 짜 보세요. (요리 %d편 + 먹거리 정보 %d편)' % (total, recipe_n, info_n))
    jsonlds = [{
        '@context': 'https://schema.org',
        '@type': 'CollectionPage',
        'name': '흰둥이 레시피 백과',
        'description': desc,
        'url': canonical,
        'inLanguage': 'ko',
        'isPartOf': {'@type': 'WebSite', 'name': '흰둥이 초간단 식단', 'url': site + '/'},
        'mainEntity': {
            '@type': 'ItemList',
            'numberOfItems': total,
            'itemListElement': [
                {'@type': 'ListItem', 'position': it['ep'], 'name': it['title'], 'url': '%s/recipes/%s/' % (site, it['slug'])}
                for it in items
            ],
        },
    }]

    out = []
    out.append(head_common(title, desc, canonical, site + '/heendungi.png', 'website', jsonlds))
    out.append('<body>')
    out.append('<div class="wrap">')
    out.append('  <header class="topbar">')
    out.append('    <a class="brand" href="/recipes/" aria-label="흰둥이 레시피 백과 홈">')
    out.append('      <img class="brand-avatar" src="/assets/heendungi_apron.webp" alt="흰둥이" width="42" height="42" decoding="async">')
    out.append('      <span class="brand-name">흰둥이 레시피 백과</span>')
    out.append('    </a>')
    out.append('    <a class="back-btn" href="/">← 식단 계산기</a>')
    out.append('  </header>')
    out.append('')
    out.append('  <main>')
    out.append('    <div class="page-hero">')
    out.append('      <span class="badge">🍲 유튜브 영상 연동 · %d편</span>' % total)
    out.append('      <h1>한 그릇 뚝딱,<br>흰둥이 레시피 백과</h1>')
    out.append('      <p class="hero-sub">영상으로 본 그 레시피, 재료·계량·만드는 법·예상 재료비를 한 장에 정리했어요. 요리 %d편 + 먹거리 정보 %d편.</p>' % (recipe_n, info_n))
    out.append('      <div class="hero-cta"><a class="cta-btn" href="/">7일 식단 자동 계산하기 →</a></div>')
    out.append('    </div>')
    out.append('')
    out.append('    <section class="tools" aria-label="레시피 검색과 분류">')
    out.append('      <div class="search-box">')
    out.append('        <span class="search-ico" aria-hidden="true">🔍</span>')
    out.append('        <input class="search-input" id="recipeSearch" type="search" inputmode="search" enterkeyhint="search" autocomplete="off" placeholder="메뉴·재료로 찾기 (예: 두부)" aria-label="레시피 검색 (메뉴 이름·재료)">')
    out.append('        <button class="search-clear" id="searchClear" type="button" aria-label="검색어 지우기">✕</button>')
    out.append('      </div>')
    out.append('      <div class="cat-chips" role="group" aria-label="카테고리">')
    out.append('        <button class="cat-chip" type="button" data-cat="all" aria-pressed="true">전체 <span class="n">%d</span></button>' % total)
    for c in cats:
        n = sum(1 for i in items if i['category'] == c)
        out.append('        <button class="cat-chip" type="button" data-cat="%s" aria-pressed="false">%s <span class="n">%d</span></button>' % (esc(c), esc(c), n))
    out.append('      </div>')
    out.append('    </section>')
    out.append('')
    out.append('    <div class="result-line"><span>총 <b id="resultCount">%d</b>편</span><span>#01 → #%02d 순서</span></div>' % (total, total))
    out.append('')
    out.append('    <section class="grid" id="recipeGrid" aria-label="레시피 목록">')
    for it in items:
        search_blob = ' '.join([it['title'], it['category'], it.get('summary', '')] + list(it.get('keywords', [])) + [it['slug']]).lower()
        if it['kind'] == 'recipe':
            chips = ['<li>%s</li>' % esc(it['time_chip']),
                     '<li>%s</li>' % esc(it['cost_chip']),
                     '<li class="kcal">%s kcal</li>' % num_text(it['kcal']),
                     '<li>단백질 %s g</li>' % num_text(it['protein_g'])]
            kind_badge = ''
        else:
            chips = ['<li>%s</li>' % esc(it.get('info_meta', '먹거리 정보').split(' · ')[0])]
            kind_badge = '<span class="r-kind">정보</span>'
        alt = '%s 유튜브 쇼츠 썸네일' % it['title']
        out.append('      <article class="r-card" data-cat="%s" data-search="%s">' % (esc(it['category']), esc(search_blob)))
        out.append('        <a class="r-link" href="/recipes/%s/">' % it['slug'])
        out.append('          <div class="r-thumb">')
        out.append('            <img src="%s" alt="%s" width="480" height="360" loading="lazy" decoding="async">' % (THUMB % it['youtube_id'], esc(alt)))
        out.append('            <span class="r-ep">#%02d</span>' % it['ep'])
        if kind_badge:
            out.append('            ' + kind_badge)
        out.append('          </div>')
        out.append('          <div class="r-body">')
        out.append('            <span class="r-cat">%s</span>' % esc(it['category']))
        out.append('            <h2 class="r-title">%s</h2>' % esc(it['title']))
        out.append('            <ul class="r-chips">%s</ul>' % ''.join(chips))
        out.append('          </div>')
        out.append('        </a>')
        out.append('      </article>')
    out.append('    </section>')
    out.append('')
    out.append('    <div class="empty" id="emptyState" role="status" aria-live="polite">')
    out.append('      검색 결과가 없어요.<br>다른 재료 이름이나 카테고리로 찾아보세요.')
    out.append('      <br><button type="button" id="emptyReset">전체 레시피 보기</button>')
    out.append('    </div>')
    out.append('')
    out.append('    <div class="bottom-cta"><a class="cta-btn" href="/">7일 식단 자동 계산하기 →</a></div>')
    out.append('  </main>')
    out.append('')
    out.append(foot(site, True, doc.get('disclaimer', '')))
    out.append(LIST_JS)
    return '\n'.join(out) + '\n'


def build_sitemap(doc):
    site = doc['site_url'].rstrip('/')
    lastmod = doc.get('updated_at', '')
    urls = [
        (site + '/', lastmod, '1.0', 'weekly'),
        (site + '/privacy', lastmod, '0.3', 'yearly'),
        (site + '/recipes/', lastmod, '0.9', 'weekly'),
    ]
    for it in doc['items']:
        urls.append(('%s/recipes/%s/' % (site, it['slug']), lastmod, '0.8', 'monthly'))
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, lm, pr, cf in urls:
        lines.append('  <url>')
        lines.append('    <loc>%s</loc>' % esc(loc))
        lines.append('    <lastmod>%s</lastmod>' % esc(lm))
        lines.append('    <changefreq>%s</changefreq>' % cf)
        lines.append('    <priority>%s</priority>' % pr)
        lines.append('  </url>')
    lines.append('</urlset>')
    return '\n'.join(lines) + '\n'


def build(doc, quiet=False):
    items = doc['items']
    os.makedirs(RECIPES_DIR, exist_ok=True)
    written = []
    css_path = os.path.join(RECIPES_DIR, 'recipes.css')
    with open(css_path, 'w', encoding='utf-8') as f:
        f.write(CSS)
    written.append(css_path)

    list_path = os.path.join(RECIPES_DIR, 'index.html')
    with open(list_path, 'w', encoding='utf-8') as f:
        f.write(build_list(doc))
    written.append(list_path)

    for it in items:
        d = os.path.join(RECIPES_DIR, it['slug'])
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, 'index.html')
        with open(p, 'w', encoding='utf-8') as f:
            f.write(build_detail(it, items, doc))
        written.append(p)

    with open(SITEMAP_PATH, 'w', encoding='utf-8') as f:
        f.write(build_sitemap(doc))
    written.append(SITEMAP_PATH)
    if not quiet:
        for p in written:
            print('wrote %-70s %7d B' % (os.path.relpath(p, REPO), os.path.getsize(p)))
        print('총 %d개 HTML (%d편 상세 + 목록 1) · sitemap %d URL' % (len(items) + 1, len(items), 3 + len(items)))
    return written


def main():
    ap = argparse.ArgumentParser(description='흰둥이 레시피 백과 /recipes/ 정적 페이지 생성')
    ap.add_argument('--check', action='store_true', help='생성하지 않고 데이터 검증만')
    args = ap.parse_args()
    doc = load_data()
    errs = validate(doc)
    if errs:
        print('데이터 검증 실패 %d건:' % len(errs))
        for e in errs:
            print('  -', e)
        sys.exit(1)
    print('데이터 검증 OK · %d편 (%s)' % (len(doc['items']), ', '.join('%s %d' % (c, sum(1 for i in doc['items'] if i['category'] == c)) for c in doc['categories'])))
    if args.check:
        return
    build(doc)


if __name__ == '__main__':
    main()
