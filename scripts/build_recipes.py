#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""흰둥이 초간단 식단 — /recipes/ 레시피 백과 정적 페이지 생성 스크립트 (2단계: v6.1 main 549 확장)

입력
  - data/recipes_featured.json   (기존 유튜브 22편 — ep01~ep22, URL 100% 보존)
  - data/recipes_catalog.json    (v6.1-unified DB 의 알짜 main 549건 → prepare_recipes_catalog.py 로 생성)
  - data/recipes_youtube_map.json ("HDxxx": "youtube_id" 한 줄 매핑 — 여기만 고치고 다시 실행)

출력 (저장소 루트 기준)
  - recipes/recipes.css          (전 페이지 공용 스타일 — v2.8.1 흰둥이 크림톤)
  - recipes/recipes_index.json   (목록 검색·필터·더 보기용 경량 인덱스)
  - recipes/index.html           (/recipes/ 목록 — 첫 36장 서버 렌더 + JS 가 전체 553건 필터)
  - recipes/<slug>/index.html    (상세 553편 — 유튜브 영상 22편 + 영상 준비 중 531편)
  - sitemap.xml                  (홈 + /privacy + /recipes/ + 전체 상세 URL)

영상 연동
  - 기존 ep01~ep22 는 data/recipes_featured.json 의 youtube_id 를 그대로 쓴다(맵에 같은 HD ID 가 있으면 맵 우선).
  - 새 레시피에 영상을 붙이려면 data/recipes_youtube_map.json 에 "HDxxx": "<youtube_id>" 한 줄만 추가하고
    이 스크립트를 다시 실행하면 영상 임베드·🎬 영상 있음 탭·썸네일·JSON-LD·sitemap 이 자동 반영된다.

원칙
  - 새 도메인/서버 없음. 외부 스크립트·추적·폰트 CDN 없음.
  - 가격·영양 수치는 데이터 파일에 적힌 값만 그대로 '약 ○○원 (추정)'으로 표기한다(새 숫자를 만들지 않음).
  - 영상이 없는 레시피는 가짜 썸네일·깨진 iframe 없이 카테고리 카드 + '영상 준비 중' 안내만 둔다.
  - sw.js 는 목록·CSS·인덱스 JSON 만 프리캐시한다(550+ HTML 프리캐시 금지).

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
FEATURED_PATH = os.path.join(REPO, 'data', 'recipes_featured.json')
CATALOG_PATH = os.path.join(REPO, 'data', 'recipes_catalog.json')
YTMAP_PATH = os.path.join(REPO, 'data', 'recipes_youtube_map.json')
RECIPES_DIR = os.path.join(REPO, 'recipes')
INDEX_JSON_PATH = os.path.join(RECIPES_DIR, 'recipes_index.json')
SITEMAP_PATH = os.path.join(REPO, 'sitemap.xml')

ALLOWED_CATS = ['덮밥·한그릇', '국·찜·반찬', '간편식·소스', '먹거리 정보']
SLUG_RE = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')
HD_SLUG_RE = re.compile(r'^hd-\d{3}$')
YTID_RE = re.compile(r'^[A-Za-z0-9_-]{11}$')
THUMB = 'https://i.ytimg.com/vi/%s/hqdefault.jpg'
EMBED = 'https://www.youtube-nocookie.com/embed/%s'
WATCH = 'https://www.youtube.com/shorts/%s'
LIST_PAGE_SIZE = 36
ASSET_V = '2.9.6'  # QA P0·P1 패치(v2.9.6) — recipes.css · engagement.css/js 캐시 버스팅
WEIGH_NOTE = '계량은 괄호 안 g/mL 기준이고, 밥숟가락·종이컵 표기는 어림값이에요.'

BANDS = [
    ('p1', '~2,000원'),
    ('p2', '2,000~3,500원'),
    ('p3', '3,500~5,000원'),
    ('p4', '5,000원+'),
]
POPULAR_ING = [
    ('계란', ['계란', '달걀', '메추리알']),
    ('두부', ['두부']),
    ('닭', ['닭']),
    ('돼지', ['돼지', '삼겹살', '항정살', '목살', '앞다리', '뒷다리']),
    ('김치', ['김치']),
    ('애호박', ['애호박']),
    ('참치', ['참치']),
    ('버섯', ['버섯']),
    ('해산물', ['새우', '오징어', '조개', '관자', '전복', '고등어', '연어', '꽁치',
              '대구', '참치', '해물', '문어', '쭈꾸미']),
    ('소고기', ['소고기', '차돌박이', '부채살', '등심', '양지', '사태', '불고기']),
]
CAT_KEY = {'덮밥·한그릇': 'bowl', '국·찜·반찬': 'side', '간편식·소스': 'quick', '먹거리 정보': 'info'}
CAT_ICON = {'덮밥·한그릇': '🍚', '국·찜·반찬': '🥘', '간편식·소스': '🥪', '먹거리 정보': '💡'}
PANTRY_FOR_MAIN_TAGS = {
    '물', '소금', '설탕', '후추', '식용유', '올리브유', '간장', '참기름', '통깨', '대파',
    '다진마늘', '맛술', '식초', '고추장', '된장', '조미김',
}
TAG_DISPLAY = {
    '닭가슴살완제품': '닭가슴살', '소고기얇은살': '소고기', '돼지앞다리얇은살': '돼지고기',
    '돼지다짐육': '돼지고기', '미역불린것': '미역', '삶은메추리알': '메추리알',
    '냉동오징어': '오징어', '냉동단호박': '단호박', '냉동혼합채소': '채소',
    '햄슬라이스': '햄', '김치볶음완제품': '김치볶음', '복숭아통조림': '복숭아',
    '스프용크림': '크림', '참치캔': '참치', '연어캔': '연어', '옥수수캔': '옥수수',
    '병아리콩캔': '병아리콩', '흰강낭콩캔': '흰강낭콩', '고등어캔': '고등어', '꽁치캔': '꽁치',
}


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


def unique(seq):
    seen = set()
    out = []
    for x in seq:
        if x is None:
            continue
        x = str(x).strip()
        if not x or x in seen:
            continue
        seen.add(x)
        out.append(x)
    return out


def band_of(cost):
    if cost is None:
        return None
    if cost <= 2000:
        return 'p1'
    if cost <= 3500:
        return 'p2'
    if cost <= 5000:
        return 'p3'
    return 'p4'


def band_label(key):
    for k, label in BANDS:
        if k == key:
            return label
    return ''


def is_one_serving(it):
    """가격대(1인분) 필터·1인분 기준 표시 대상인지. HD02(1큰술 기준 소스)는 제외."""
    b = it.get('nutrition_basis') or '1인분 기준'
    return ('1큰술' not in b) and ('1배치' not in b)


def card_time_text(it):
    """목록 카드용 총 소요시간. 제목에 적힌 분 수와 총 시간이 다르면 구분 표시(HD01)."""
    if it.get('kind') != 'recipe':
        return ''
    base = it.get('time_chip') or ('약 %s분' % num_text(it['time_min']) if it.get('time_min') is not None else '미확인')
    m = re.search(r'(\d+)\s*분', it.get('title') or '')
    tm = it.get('time_min')
    if m and tm is not None and int(m.group(1)) != int(tm):
        return '가열 약 %s분 · 총 약 %s분' % (m.group(1), num_text(tm))
    return base


def batch_text(it):
    """1큰술 기준 소스(HD02)의 1배치 전체 환산 문구."""
    if it.get('batch_cost_krw') is None:
        return ''
    bits = []
    if it.get('batch_cost_krw') is not None:
        bits.append('약 %s원' % comma(it['batch_cost_krw']))
    if it.get('batch_kcal') is not None:
        bits.append('%s kcal' % num_text(it['batch_kcal']))
    if it.get('batch_protein_g') is not None:
        bits.append('단백질 %s g' % num_text(it['batch_protein_g']))
    return '%s 전체 %s (추정)' % (it.get('batch_label') or '1배치', ' · '.join(bits))


def cost_for_card(it):
    if it.get('cost_chip'):
        return it['cost_chip']
    if it.get('cost_krw') is not None:
        return '약 %s원' % comma(it['cost_krw'])
    return '재료비 미확인'


def card_chips_html(it):
    """목록 카드와 상세가 같은 1인분 기준 값(원가·kcal·단백질·총 시간)을 쓰도록 만든다."""
    if it['kind'] == 'info':
        meta = (it.get('info_meta') or '먹거리 정보').split(' · ')[0]
        return '<li>%s</li><li class="na">가격·영양·조리시간 해당 없음</li>' % esc(meta)
    parts = []
    suffix = '' if is_one_serving(it) else ' (1큰술 기준)'
    parts.append('<li class="time">%s</li>' % esc(card_time_text(it) or '미확인'))
    parts.append('<li class="cost">%s</li>' % esc(cost_for_card(it)))
    if it.get('kcal') is not None:
        parts.append('<li class="kcal">%s kcal%s</li>' % (num_text(it['kcal']), suffix))
    else:
        parts.append('<li class="kcal unknown">열량 미확인</li>')
    if it.get('protein_g') is not None:
        parts.append('<li class="protein">단백질 %s g%s</li>' % (num_text(it['protein_g']), suffix))
    else:
        parts.append('<li class="protein unknown">단백질 미확인</li>')
    return ''.join(parts)


def card_batch_html(it):
    bt = batch_text(it)
    return ('\n            <p class="r-batch">%s</p>' % esc(bt)) if bt else ''


def card_foot_html(it):
    if it['kind'] == 'info':
        return '<span class="r-soon r-info">💡 먹거리 정보</span>'
    if it.get('has_video'):
        return '<span class="r-soon r-video">▶ 영상 있음</span>'
    return '<span class="r-soon">🎬 영상 준비 중</span>'


CHIP_FALSE_FRIENDS = ['새우젓', '참치액', '멸치액', '액젓', '멸치다시마', '다시마물']


def chip_matches(blob):
    for w in CHIP_FALSE_FRIENDS:
        blob = blob.replace(w, ' ')
    return [name for name, tokens in POPULAR_ING if any(tok in blob for tok in tokens)]


def load_json(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def catalog_to_item(c, yid, schema):
    cost = int(c['cost_krw'])
    time_txt = '약 %s분' % num_text(c['time_min'])
    basis = c.get('nutrition_basis') or '1인분 기준'
    if basis in ('1인분', '1인분 기준'):
        basis = '1인분 기준'
    keywords = unique((c.get('main_tags') or []) + (c.get('tags') or []) + [c.get('category', ''), c.get('method', '')])
    role = c.get('role') or ''
    servings = c.get('servings') or 1
    return {
        'ep': None,
        'slug': c['slug'],
        'youtube_id': yid,
        'has_video': bool(yid),
        'kind': 'recipe',
        'category': c['category'],
        'title': c['title'],
        'summary': c['summary'],
        'role_text': '%s인분 · %s' % (num_text(servings), role),
        'role': role,
        'method': c.get('method', ''),
        'cuisine': c.get('cuisine') or '',
        'time_chip': time_txt,
        'time_detail': time_txt,
        'time_note': '',
        'time_min': int(c['time_min']),
        'cost_krw': cost,
        'cost_chip': '약 %s원' % comma(cost),
        'cost_label': '약 %s원 (추정)' % comma(cost),
        'kcal': c.get('kcal'),
        'protein_g': c.get('protein_g'),
        'db_id': c['db_id'],
        'db_version': schema or 'v6.1-unified',
        'ingredients': c['ingredients'],
        'ingredient_note': c.get('ingredient_note', ''),
        'steps': c['steps'],
        'safety': c['safety'],
        'keywords': keywords,
        'nutrition_basis': basis,
        'main_tags': c.get('main_tags') or [],
        'search_tags': (c.get('tags') or [])[:16],
        'chips': c.get('chips') or [],
        'servings': servings,
        'source': 'catalog',
        'sort_num': int(c.get('number') or int(c['db_id'][2:])),
    }


def featured_main_tags(it):
    names = [i['name'] for i in it.get('ingredients') or [] if i.get('name') not in PANTRY_FOR_MAIN_TAGS]
    if not names:
        names = [i['name'] for i in it.get('ingredients') or [] if i.get('name')]
    names = unique([TAG_DISPLAY.get(n, n) for n in names])
    if not names:
        names = unique(it.get('keywords') or [])[:2]
    return names[:3]


def item_sort_key(it):
    hv = bool(it.get('has_video'))
    ep = it.get('ep')
    if hv and ep is not None:
        group = 0
    elif hv:
        group = 1
    else:
        group = 2
    cost = it.get('cost_krw')
    return (group, ep if ep is not None else 0, cost if cost is not None else 10 ** 9,
            it.get('sort_num') or 0, it.get('slug') or '')


def load_all():
    featured = load_json(FEATURED_PATH)
    catalog = load_json(CATALOG_PATH) if os.path.isfile(CATALOG_PATH) else {
        'source': {}, 'items': []}
    ytmap_raw = load_json(YTMAP_PATH) if os.path.isfile(YTMAP_PATH) else {}
    ytmap = {}
    for k, v in ytmap_raw.items():
        if str(k).startswith('_'):
            continue
        ytmap[str(k).strip()] = str(v).strip()

    items = []
    featured_db = set()
    for f in featured.get('items', []):
        it = dict(f)
        dbid = it.get('db_id')
        if dbid:
            featured_db.add(dbid)
        yid = ytmap.get(dbid) if dbid else None
        if not yid:
            yid = it.get('youtube_id') or ''
        it['youtube_id'] = yid
        it['has_video'] = bool(yid)
        it['source'] = 'featured'
        m = re.search(r'(\d+)', it.get('time_detail') or '')
        it['time_min'] = int(m.group(1)) if m else None
        it['sort_num'] = it.get('ep') or 0
        main_tags = featured_main_tags(it)
        ing_names = unique([i.get('name') for i in it.get('ingredients') or []])
        it['main_tags'] = main_tags
        it['search_tags'] = unique(main_tags + ing_names + (it.get('keywords') or []))[:16]
        blob = ' '.join(ing_names + main_tags + (it.get('keywords') or []) + [it.get('title') or ''])
        it['chips'] = chip_matches(blob)
        items.append(it)

    schema = (catalog.get('source') or {}).get('schema_version') or 'v6.1-unified'
    for c in catalog.get('items', []):
        if c.get('db_id') in featured_db:
            continue
        yid = ytmap.get(c.get('db_id'), '')
        items.append(catalog_to_item(c, yid, schema))

    items.sort(key=item_sort_key)
    return {'doc': featured, 'catalog': catalog, 'ytmap': ytmap, 'items': items,
            'featured_db_ids': sorted(featured_db)}


def validate_all(bundle):
    errs = []
    doc = bundle['doc']
    catalog = bundle['catalog']
    items = bundle['items']

    # 1) featured 원본 스키마 검사 (기존 22편 보존 확인)
    f_items = doc.get('items') or []
    if len(f_items) != 22:
        errs.append('기존 유튜브 편이 22편이어야 하는데 %d편' % len(f_items))
    eps = [it.get('ep') for it in f_items]
    if eps != list(range(1, len(f_items) + 1)):
        errs.append('featured ep 번호가 1..22 연속이 아님: %r' % eps)
    for it in f_items:
        tag = 'featured #%s %s' % (it.get('ep'), it.get('slug'))
        for k in ('ep', 'slug', 'youtube_id', 'kind', 'category', 'title', 'summary', 'keywords'):
            if not it.get(k):
                errs.append('%s: 필수 필드 %s 없음' % (tag, k))
        if not SLUG_RE.match(it.get('slug', '')):
            errs.append('%s: slug 형식 오류' % tag)
        if not YTID_RE.match(it.get('youtube_id', '')):
            errs.append('%s: youtube_id 형식 오류' % tag)
        if it.get('youtube_id') == 'XRedYfcZoEs':
            errs.append('%s: 삭제된 구 17편 영상 ID 사용 금지' % tag)
        if it.get('category') not in doc.get('categories', ALLOWED_CATS):
            errs.append('%s: 알 수 없는 카테고리 %r' % (tag, it.get('category')))
        if it.get('kind') == 'recipe':
            for k in ('title', 'summary', 'role_text', 'time_chip', 'time_detail', 'cost_chip',
                      'cost_label', 'db_id', 'kcal', 'protein_g', 'cost_krw', 'ingredients',
                      'steps', 'safety'):
                if it.get(k) in (None, '', []):
                    errs.append('%s: 요리 필수 필드 %s 없음' % (tag, k))
            for ing in it.get('ingredients', []):
                if not ing.get('name') or not ing.get('amount'):
                    errs.append('%s: 재료 name/amount 누락' % tag)
        elif it.get('kind') == 'info':
            if not it.get('info_sections'):
                errs.append('%s: 정보형 info_sections 없음' % tag)
        else:
            errs.append('%s: kind 는 recipe 또는 info 여야 함' % tag)

    # 2) 카탈로그 원본 확인
    src = catalog.get('source') or {}
    if src.get('main') != 549:
        errs.append('recipes_catalog.json main 이 549건이어야 하는데 %r' % src.get('main'))
    cat_items = catalog.get('items') or []
    if len(cat_items) != 549:
        errs.append('recipes_catalog.json items 가 549건이어야 하는데 %d건' % len(cat_items))
        if len(cat_items) == 549:
            pass
    return errs


def validate_items(bundle):
    """전체 553 항목(기존 22 + 신규 531) 검사."""
    errs = []
    items = bundle['items']
    slugs = set()
    yids = {}
    dbids = set()
    for it in items:
        tag = '%s %s' % (it.get('ep') if it.get('ep') else 'new', it.get('slug'))
        for k in ('slug', 'kind', 'category', 'title', 'summary'):
            if not it.get(k):
                errs.append('%s: 필수 필드 %s 없음' % (tag, k))
        if not SLUG_RE.match(it.get('slug', '')):
            errs.append('%s: slug 가 ASCII 소문자/숫자/하이픈이 아님' % tag)
        if it.get('slug') in slugs:
            errs.append('%s: slug 중복' % tag)
        slugs.add(it.get('slug'))
        if it.get('category') not in ALLOWED_CATS:
            errs.append('%s: 알 수 없는 카테고리 %r' % (tag, it.get('category')))
        if it.get('ep') is None and not HD_SLUG_RE.match(it.get('slug', '')):
            errs.append('%s: 신규 slug 는 hd-### 형식이어야 함' % tag)
        if it.get('ep') is not None and not it.get('slug', '').startswith('ep%02d-' % it['ep']):
            errs.append('%s: 기존 ep slug 형식이 바뀜' % tag)
        yid = it.get('youtube_id') or ''
        if yid:
            if not YTID_RE.match(yid):
                errs.append('%s: youtube_id 형식 오류 (%s)' % (tag, yid))
            if yid in yids:
                errs.append('%s: youtube_id 중복 (%s ← %s)' % (tag, yid, yids[yid]))
            yids[yid] = tag
            if yid == 'XRedYfcZoEs':
                errs.append('%s: 삭제된 구 17편 영상 ID 사용 금지' % tag)
        if bool(yid) != bool(it.get('has_video')):
            errs.append('%s: has_video 와 youtube_id 불일치' % tag)
        if it.get('db_id'):
            if it['db_id'] in dbids:
                errs.append('%s: db_id 중복 (%s)' % (tag, it['db_id']))
            dbids.add(it['db_id'])
        if it.get('kind') == 'recipe':
            for k in ('role_text', 'time_detail', 'time_chip', 'cost_chip', 'cost_label',
                      'db_id', 'kcal', 'protein_g', 'cost_krw', 'ingredients', 'steps', 'safety'):
                if it.get(k) in (None, '', []):
                    errs.append('%s: 요리 필수 필드 %s 없음' % (tag, k))
            for ing in it.get('ingredients') or []:
                if not ing.get('name') or not ing.get('amount'):
                    errs.append('%s: 재료 name/amount 누락' % tag)
            amounts = ' '.join(i.get('amount', '') for i in it.get('ingredients') or [])
            if ('g' not in amounts) and ('mL' not in amounts) and ('개' not in amounts):
                errs.append('%s: 재료 계량 단위(g/mL/개)가 보이지 않음' % tag)
        elif it.get('kind') == 'info':
            if not it.get('info_sections'):
                errs.append('%s: 정보형 info_sections 없음' % tag)
            if not it.get('notes'):
                errs.append('%s: 정보형 notes 없음' % tag)
        blob = json.dumps(it, ensure_ascii=False)
        if '배달 12,000원' in blob or '배달 12000원' in blob:
            errs.append('%s: 배달 가격 특정 숫자 단정 금지 위반' % tag)
        for m in re.findall(r'https?://[^\s"\']+', blob):
            if 'coupang' in m.lower():
                errs.append('%s: 쿠팡 URL 삽입 금지 위반 (%s)' % (tag, m))

    # 누락/중복 없는지: 카탈로그 549 = (featured 와 매칭된 main) + 신규 531
    feat_db = set(i.get('db_id') for i in bundle['doc']['items'] if i.get('db_id'))
    cat_items = bundle['catalog'].get('items') or []
    cat_by_id = {c['db_id']: c for c in cat_items}
    for c in cat_items:
        if c['db_id'] in feat_db:
            if c['db_id'] not in dbids:
                errs.append('카탈로그 %s 가 featured 와 매칭 표시되지만 페이지가 없음' % c['db_id'])
        else:
            if c['slug'] not in slugs:
                errs.append('카탈로그 %s (%s) 페이지 누락' % (c['db_id'], c['slug']))
    for fid in feat_db:
        if fid not in cat_by_id and fid not in dbids:
            errs.append('featured %s 가 페이지에 없음' % fid)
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
.badge.cat-bowl { background: #FFEBD6; color: #9A4F12; }
.badge.cat-side { background: #E7F0E4; color: #2F5A36; }
.badge.cat-quick { background: var(--brick-soft); color: var(--brick-deep); }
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
/* v2.9.3: 공유하기 버튼 — 따뜻한 크림 아웃라인 pill + 선형 SVG 아이콘 */
.share-btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 6px;
  min-height: 50px; padding: 0 20px 0 16px; border-radius: 999px;
  border: 1.5px solid #E0C2A2; background: #FFFDF8; color: var(--brown-soft);
  font-family: inherit; font-size: 14px; font-weight: 800; letter-spacing: -.01em; line-height: 1.2;
  white-space: nowrap; cursor: pointer; -webkit-tap-highlight-color: transparent;
  box-shadow: 0 2px 6px rgba(79, 40, 23, .06);
  transition: background-color .16s ease, border-color .16s ease, color .16s ease, box-shadow .16s ease, transform .08s ease;
}
.share-btn .share-ico { flex: 0 0 auto; width: 18px; height: 18px; display: block; }
.share-btn:active { transform: scale(.985); background: #F8EADB; border-color: #D3A47D; color: var(--brown); }
.share-btn:focus-visible { outline: 3px solid var(--brick); outline-offset: 2px; }
@media (hover: hover) {
  .share-btn:hover { background: #F9ECDD; border-color: #CF9C74; color: var(--brown); box-shadow: 0 4px 12px rgba(79, 40, 23, .10); }
}
.video-actions .share-btn { min-height: 46px; padding: 0 18px 0 14px; font-size: 13.5px; }
.video-actions .share-btn .share-ico { width: 17px; height: 17px; }
.share-row { display: flex; justify-content: center; margin: 0 0 12px; }
.share-toast {
  position: fixed; left: 50%; bottom: calc(22px + env(safe-area-inset-bottom)); transform: translateX(-50%);
  z-index: 95; max-width: calc(100vw - 32px); padding: 10px 16px; border-radius: 999px;
  background: var(--brown); color: #FFF8EF; font-size: 13px; font-weight: 800; line-height: 1.3; text-align: center;
  box-shadow: 0 8px 22px rgba(79, 40, 23, .28); opacity: 0; pointer-events: none; transition: opacity .18s ease;
}
.share-toast.show { opacity: 1; }

/* ---------- 목록: 히어로 ---------- */
.page-hero { text-align: center; padding: 4px 2px 10px; }
.page-hero h1 { margin: 10px 0 0; font-size: clamp(24px, 6.6vw, 34px); font-weight: 900; letter-spacing: -.03em; line-height: 1.22; color: var(--brown); }
.hero-sub { margin: 8px auto 0; max-width: 600px; font-size: 14px; font-weight: 600; color: var(--brown-soft); line-height: 1.55; }
.hero-cta { display: flex; justify-content: center; align-items: center; flex-wrap: wrap; gap: 8px; margin: 14px 0 0; }
/* v2.9.4: 한상차림 버튼 (준비 중) — CTA 바로 아래 깔끔한 pill */
.hero-cta-sub { display: flex; justify-content: center; margin: 10px 0 0; }
.hansang-btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 7px;
  min-height: 46px; padding: 0 22px; border-radius: 999px;
  border: 1.5px solid #D9A98B; background: #FFF6EC; color: var(--brown);
  font-family: inherit; font-size: 14px; font-weight: 800; letter-spacing: -.01em; line-height: 1.2;
  white-space: nowrap; cursor: pointer; -webkit-tap-highlight-color: transparent;
  box-shadow: 0 2px 6px rgba(79, 40, 23, .06);
  transition: background-color .16s ease, border-color .16s ease, transform .08s ease;
}
.hansang-ico { font-size: 17px; line-height: 1; }
.hansang-soon {
  padding: 2px 7px; border-radius: 999px; background: var(--brick-soft); color: var(--brick-deep);
  font-size: 10.5px; font-weight: 800; line-height: 1.3; letter-spacing: -.01em;
}
.hansang-btn:active { transform: scale(.985); background: #FBEADB; border-color: #C98F63; }
.hansang-btn:focus-visible { outline: 3px solid var(--brick); outline-offset: 2px; }
@media (hover: hover) { .hansang-btn:hover { background: #FBEDDD; border-color: #C98F63; } }

/* ---------- 목록: 검색·분류 칩 ---------- */
.tools { position: relative; z-index: 20; background: var(--cream); padding: 4px 0 8px; margin: 2px 0 2px; }
.search-box { position: relative; }
.search-ico { position: absolute; left: 14px; top: 50%; transform: translateY(-50%); font-size: 17px; opacity: .65; pointer-events: none; }
.search-input {
  width: 100%; min-height: 48px; padding: 0 46px 0 42px; border-radius: 16px; border: 2px solid var(--line);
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
.chip-row {
  display: flex; flex-wrap: nowrap; align-items: center; gap: 6px; margin-top: 7px;
  overflow-x: auto; -webkit-overflow-scrolling: touch; scrollbar-width: none; padding: 1px 1px 3px;
  max-width: 100%;
}
.chip-row::-webkit-scrollbar { display: none; }
.chip-label { flex: 0 0 auto; font-size: 11px; font-weight: 800; color: var(--brown-quiet); padding-right: 1px; }
.cat-chip {
  display: inline-flex; align-items: center; gap: 4px; flex: 0 0 auto; min-height: 38px; padding: 0 12px;
  border-radius: 999px; border: 1.5px solid var(--line); background: var(--card); color: var(--brown-soft);
  font-size: 12.5px; font-weight: 800; cursor: pointer; white-space: nowrap;
}
.cat-chip .n { font-size: 11px; font-weight: 700; opacity: .7; }
.cat-chip[aria-pressed="true"] { background: var(--brown); border-color: var(--brown); color: #FFF8EF; }
.cat-chip.price-chip[aria-pressed="true"] { background: #9A5B12; border-color: #9A5B12; color: #FFF8EF; }
.cat-chip.ing-chip[aria-pressed="true"] { background: var(--brick); border-color: var(--brick); color: #FFFFFF; }
.cat-chip:focus-visible { outline: 3px solid var(--brick); outline-offset: 2px; }
.result-line {
  display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 4px 10px;
  margin: 8px 2px 10px; font-size: 12.5px; font-weight: 700; color: var(--brown-quiet); line-height: 1.5;
}
.result-line b { color: var(--brick-deep); font-weight: 900; }
.result-line .result-total { font-weight: 800; color: var(--brown); }
.result-line .result-filter { font-weight: 800; color: var(--brown-soft); }
.result-line .shown { font-weight: 700; color: var(--brown-quiet); }
.price-note { margin: 5px 2px 0; font-size: 11px; font-weight: 600; color: var(--brown-quiet); line-height: 1.5; }
.grid-note { margin: -2px 2px 10px; font-size: 11.5px; font-weight: 600; color: var(--brown-quiet); line-height: 1.5; }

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
.r-thumb > img:not(.r-art-dog) { width: 100%; height: 100%; object-fit: cover; }
.r-ep {
  position: absolute; left: 7px; top: 7px; padding: 3px 8px; border-radius: 999px;
  background: rgba(47, 22, 11, .82); color: #FFFFFF; font-size: 11px; font-weight: 800; letter-spacing: .02em;
}
.r-kind {
  position: absolute; right: 7px; top: 7px; padding: 3px 8px; border-radius: 999px;
  background: rgba(184, 68, 56, .94); color: #FFFFFF; font-size: 10.5px; font-weight: 800;
}
.r-body { display: flex; flex-direction: column; gap: 4px; flex: 1; padding: 9px 10px 10px; min-width: 0; }
.r-cat { font-size: 10.5px; font-weight: 800; color: var(--brick-deep); letter-spacing: -.01em; }
.r-title { margin: 0; font-size: 14.5px; font-weight: 800; line-height: 1.32; letter-spacing: -.02em; color: var(--brown); min-height: 2.64em; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.r-chips { display: flex; flex-wrap: wrap; align-content: flex-start; gap: 4px; margin: 0; padding: 2px 0 0; list-style: none; min-height: 2.7em; }
.r-chips li { padding: 3px 6px; border-radius: 8px; background: var(--chip); color: var(--brown-soft); font-size: 10px; font-weight: 700; line-height: 1.3; white-space: nowrap; max-width: 100%; }
.r-chips li.kcal { background: var(--gold-soft); color: #7A4A12; }
.r-chips li.cost { background: #FFF4E0; color: #7A4A12; }
.r-chips li.time { background: #F1E7D8; color: var(--brown); }
.r-chips li.na { background: #E7F0E4; color: #2F5A36; white-space: normal; line-height: 1.35; }
.r-chips li.unknown { background: #F3E4E0; color: var(--brick-deep); }
.r-batch { margin: 1px 0 0; font-size: 10px; font-weight: 800; line-height: 1.4; color: #7A4A12; word-break: keep-all; }
.r-soon {
  align-self: flex-start; margin-top: auto; padding: 2px 7px; border-radius: 999px; background: var(--chip);
  color: var(--brown-quiet); font-size: 10px; font-weight: 800; line-height: 1.4; white-space: nowrap;
}
.r-soon.r-video { background: var(--brick-soft); color: var(--brick-deep); }
.r-soon.r-info { background: #E7F0E4; color: #2F5A36; }

/* ---------- 목록: 영상 없는 레시피 카드(카테고리 아트) ---------- */
.r-card-novid .r-cat { color: var(--brown-quiet); }
.r-art { display: flex; align-items: center; justify-content: center; background: linear-gradient(140deg, #FFF3E2, #FFE1C2); }
.r-art.art-side { background: linear-gradient(140deg, #F0F6E9, #DCECD0); }
.r-art.art-quick { background: linear-gradient(140deg, #FDEEE7, #F9D9CF); }
.r-art.art-info { background: linear-gradient(140deg, #EEF3FA, #DCE7F5); }
.r-art-ico { font-size: 44px; line-height: 1; filter: drop-shadow(0 3px 4px rgba(79, 40, 23, .16)); }
.r-art-cat {
  position: absolute; left: 7px; top: 7px; padding: 3px 8px; border-radius: 999px;
  background: #C96A1E; color: #FFFFFF; font-size: 10.5px; font-weight: 800; line-height: 1.3; max-width: 52%;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.r-art.art-side .r-art-cat { background: #4E7A3A; }
.r-art.art-quick .r-art-cat { background: var(--brick); }
.r-art.art-info .r-art-cat { background: #3F5F8A; }
.r-art-cost {
  position: absolute; right: 7px; top: 7px; padding: 3px 8px; border-radius: 999px;
  background: rgba(255, 252, 247, .94); border: 1.5px solid rgba(79, 40, 23, .12);
  color: #7A4A12; font-size: 10px; font-weight: 800; line-height: 1.3; white-space: nowrap;
}
.r-art-time {
  position: absolute; left: 7px; bottom: 7px; padding: 3px 8px; border-radius: 999px;
  background: rgba(255, 252, 247, .9); color: var(--brown-soft); font-size: 10.5px; font-weight: 800; line-height: 1.3;
}
.r-art-dog {
  position: absolute; right: 6px; bottom: 4px; width: 38px; height: 38px; object-fit: contain;
  opacity: .95; pointer-events: none;
}

.empty {
  display: none; text-align: center; padding: 28px 14px; border: 2px dashed var(--line); border-radius: 18px;
  color: var(--brown-quiet); font-size: 14px; font-weight: 700; line-height: 1.6;
}
.empty.show { display: block; }
.empty button {
  margin-top: 10px; min-height: 42px; padding: 0 16px; border-radius: 999px; border: 2px solid #C2544A;
  background: var(--card); color: var(--brown); font-size: 13px; font-weight: 800; cursor: pointer;
}
.more-wrap { display: flex; justify-content: center; margin: 14px 0 2px; }
.more-btn {
  min-height: 48px; padding: 0 22px; border-radius: 999px; border: 2px solid #C2544A; background: var(--card);
  color: var(--brown); font-size: 14px; font-weight: 800; cursor: pointer; letter-spacing: -.01em;
}
.more-btn[hidden] { display: none; }
.more-btn:active { transform: scale(.985); }
.more-btn:focus-visible { outline: 3px solid var(--brick); outline-offset: 2px; }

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
.fact-chips li.batch { border-color: #E3B48F; background: #FFF9EE; color: #7A4A12; }
.fact-chips li.na { border-style: dashed; background: var(--chip); color: var(--brown-soft); }
.badge.basis { background: #FFF4E0; color: #7A4A12; border: 1px solid #E3B48F; }
.fine { margin: 8px 2px 0; font-size: 11.5px; font-weight: 600; color: var(--brown-quiet); line-height: 1.55; }
.weigh-note { margin: 8px 0 0; font-size: 11.5px; font-weight: 600; line-height: 1.55; color: var(--brown-quiet); }

/* ---------- 상세: 영상 / 준비 중 안내 ---------- */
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
.soon-box {
  display: flex; align-items: center; gap: 8px; margin: 12px 0; padding: 10px 13px; border-radius: 14px;
  background: var(--chip); border: 1.5px dashed var(--line); color: var(--brown-soft);
  font-size: 12.5px; font-weight: 700; line-height: 1.5;
}
.soon-box b { color: var(--brown); font-weight: 900; }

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

.related .rel-grid { display: grid; grid-template-columns: 1fr; gap: 8px; }
.rel-item {
  display: flex; flex-direction: column; gap: 3px; padding: 11px 12px; border-radius: 14px;
  background: var(--cream); border: 1.5px solid var(--line-soft); text-decoration: none; min-width: 0;
  transition: transform .08s ease, border-color .15s ease;
}
.rel-item:active { transform: scale(.985); }
.rel-item:focus-visible { outline: 3px solid var(--brick); outline-offset: 2px; }
@media (hover: hover) { .rel-item:hover { border-color: #D9AE89; } }
.rel-cat { font-size: 10.5px; font-weight: 800; color: var(--brick-deep); }
.rel-title { font-size: 13.5px; font-weight: 800; line-height: 1.4; color: var(--brown); }
.rel-meta { font-size: 11.5px; font-weight: 700; color: var(--brown-quiet); }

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
  .related .rel-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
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
  .r-link, .cta-btn, .back-btn, .pager a, .rel-item { transition: none; }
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
    out.append('<link rel="stylesheet" href="/recipes/recipes.css?v=%s">' % ASSET_V)
    out.append('<link rel="stylesheet" href="/recipes/engagement.css?v=%s">' % ASSET_V)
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
    rows.append('    <p><a href="/recipes/">레시피 백과</a><span class="dot">·</span><a href="/">식단 계산기</a><span class="dot">·</span><a href="/privacy">개인정보처리방침</a><span class="dot">·</span><a class="lang-en" href="/en/recipes/" hreflang="en" lang="en" title="English recipes — Heendungi Easy K-Food">EN</a></p>')
    rows.append('    <p><span class="foot-name">흰둥이 초간단 식단</span> · 영상 <a href="https://www.youtube.com/@HAPPYJOIN-q1o" target="_blank" rel="noopener">흰둥이 먹거리정보</a></p>')
    rows.append('  </footer>')
    rows.append('  <div class="share-toast" id="shareToast" role="status" aria-live="polite"></div>')
    rows.append('</div>')
    rows.append(SHARE_JS)
    rows.append('<script src="/recipes/engagement.js?v=%s" defer></script>' % ASSET_V)
    rows.append('</body>')
    rows.append('</html>')
    return '\n'.join(rows)


def fact_chips_html(it):
    chips = []
    if it['kind'] == 'recipe':
        one = is_one_serving(it)
        basis_suffix = '' if one else ' (1큰술 기준)'
        chips.append('<li><span class="k">시간</span> %s</li>' % esc(it.get('time_detail') or '미확인'))
        chips.append('<li class="cost"><span class="k">재료비</span> %s</li>' % esc(it.get('cost_label') or '미확인'))
        if it.get('kcal') is not None:
            chips.append('<li><span class="k">열량</span> 약 %s kcal%s</li>' % (num_text(it['kcal']), basis_suffix))
        else:
            chips.append('<li><span class="k">열량</span> 미확인</li>')
        if it.get('protein_g') is not None:
            chips.append('<li><span class="k">단백질</span> %s g%s</li>' % (num_text(it['protein_g']), basis_suffix))
        else:
            chips.append('<li><span class="k">단백질</span> 미확인</li>')
        bt = batch_text(it)
        if bt:
            chips.append('<li class="batch">%s</li>' % esc(bt))
    else:
        chips.append('<li class="cost"><span class="k">정보형</span> %s</li>' % esc(it.get('info_meta', '먹거리 정보')))
        chips.append('<li class="na"><span class="k">가격·영양·조리시간</span> 해당 없음</li>')
    return '\n      '.join(chips)


SHARE_SVG = ('<svg class="share-ico" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" '
             'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'
             '<path d="M12 15.5V4"/><path d="M8 8l4-4 4 4"/><path d="M5 12.5v6A1.5 1.5 0 0 0 6.5 20h11a1.5 1.5 0 0 0 1.5-1.5v-6"/></svg>')


def share_button(canonical, title, text, label='공유하기', extra_class=''):
    cls = 'share-btn' + ((' ' + extra_class) if extra_class else '')
    return ('<button class="%s" type="button" data-share-url="%s" data-share-title="%s" data-share-text="%s">%s<span class="share-label">%s</span></button>'
            % (cls, esc(canonical), esc(title), esc(text), SHARE_SVG, esc(label)))


def detail_share_text(it):
    if it['kind'] == 'recipe':
        return '%s · 재료비 %s · 시간 %s' % (it['title'], it['cost_label'], it['time_detail'])
    return '%s · %s' % (it['title'], it['summary'])


def video_card(it, canonical, share_text):
    yid = it['youtube_id']
    if it.get('ep'):
        src = '흰둥이 먹거리정보 #%02d' % it['ep']
    else:
        src = '흰둥이 먹거리정보 · 유튜브 쇼츠'
    stitle = '%s · 흰둥이 레시피 백과' % it['title']
    return f'''  <section class="video-card" aria-label="유튜브 쇼츠 영상">
    <div class="video-frame">
      <iframe src="{EMBED % yid}" title="{esc(it['title'])} 유튜브 쇼츠 영상" loading="lazy" allow="accelerometer; encrypted-media; gyroscope; picture-in-picture; web-share" referrerpolicy="strict-origin-when-cross-origin" allowfullscreen></iframe>
    </div>
    <div class="video-actions">
      <a class="yt-btn" href="{WATCH % yid}" target="_blank" rel="noopener">▶ YouTube에서 열기</a>
      {share_button(canonical, stitle, share_text)}
      <span class="video-src">{src}</span>
    </div>
  </section>'''


def soon_box():
    return '''  <section class="soon-box" aria-label="영상 안내">
    <span aria-hidden="true">🎬</span>
    <span><b>영상 준비 중</b> · 유튜브에서 순차 공개</span>
  </section>'''


def like_button_html(slug, label='좋아요'):
    """v2.9.2: 레시피 좋아요 토글 버튼 — recipes/engagement.js 가 #likeBtn 을 찾아 동작한다."""
    return ('<button class="like-btn" id="likeBtn" type="button" data-slug="%s" aria-pressed="false" aria-label="%s">'
            '<span class="like-ico" id="likeIco" aria-hidden="true">🤍</span> '
            '<span class="like-label">%s</span> <span class="like-count" id="likeCount" aria-busy="true">–</span></button>'
            % (esc(slug), esc(label), esc(label)))


def comments_section_html(slug):
    """v2.9.2: 레시피 댓글 섹션 — 입력값은 서버에 plain text 저장, 화면에는 JS 가 textContent 로만 그린다."""
    return f'''    <section class="card comments" id="comments" data-slug="{esc(slug)}" aria-labelledby="sec-comments">
      <h2 id="sec-comments">💬 댓글 <span class="sub"><span id="commentCount">–</span>개</span></h2>
      <form class="cmt-form" id="commentForm" novalidate>
        <input class="cmt-nick" id="cmtNick" type="text" maxlength="16" autocomplete="off" placeholder="닉네임 (선택 · 최대 16자)" aria-label="닉네임 (선택, 최대 16자)">
        <textarea class="cmt-body" id="cmtBody" rows="2" maxlength="300" placeholder="이 레시피 어땠어요? (2~300자)" aria-label="댓글 내용 (2~300자)"></textarea>
        <div class="cmt-row">
          <span class="cmt-hint">서로 배려하는 말로 남겨 주세요. 링크·비속어는 자동으로 막혀요.</span>
          <button class="cmt-submit" id="cmtSubmit" type="submit">등록</button>
        </div>
      </form>
      <p class="cmt-msg" id="cmtMsg" role="status" aria-live="polite"></p>
      <ul class="cmt-list" id="cmtList"></ul>
      <p class="cmt-empty" id="cmtEmpty">첫 댓글을 남겨 보세요.</p>
    </section>
'''


def related_for(it, recipes):
    if it['kind'] != 'recipe':
        return []
    a_band = band_of(it.get('cost_krw'))
    a_cost = it.get('cost_krw') or 0
    a_tags = set(it.get('main_tags') or [])
    a_cat = it.get('category')

    def score(b):
        b_tags = set(b.get('main_tags') or [])
        shared = len(a_tags & b_tags)
        b_band = band_of(b.get('cost_krw'))
        same_band = 1 if (a_band and b_band == a_band) else 0
        same_cat = 1 if b.get('category') == a_cat else 0
        vid = 1 if b.get('has_video') else 0
        match = 1 if (shared > 0 or same_band) else 0
        diff = abs(a_cost - (b.get('cost_krw') or 0))
        return (match, vid, shared, same_band, same_cat, -diff, -(b.get('sort_num') or 0))

    cands = [b for b in recipes if b['slug'] != it['slug']]
    cands.sort(key=score, reverse=True)
    # 같은 1순위(같은 재료·가격대, 영상 우선) 안에서 카테고리·비용이 비슷한 순으로 4개
    return cands[:4]


def build_detail(it, items, doc, related):
    site = doc['site_url'].rstrip('/')
    slug = it['slug']
    is_recipe = it['kind'] == 'recipe'
    has_video = bool(it.get('has_video'))
    canonical = f'{site}/recipes/{slug}/'
    if has_video:
        og_image = THUMB % it['youtube_id']
    else:
        og_image = site + '/heendungi.png'
    title_tag = '%s · 흰둥이 레시피 백과' % it['title']
    desc = it['summary']
    if is_recipe:
        desc = '%s 재료비 %s · 시간 %s' % (it['summary'], it['cost_label'], it['time_detail'])
    if len(desc) > 155:
        desc = desc[:152].rstrip() + '…'

    jsonlds = []
    if is_recipe:
        mins = it.get('time_min')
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
            'image': [og_image],
            'inLanguage': 'ko',
            'recipeCategory': it['category'],
            'keywords': ', '.join((it.get('keywords') or [])[:12]),
            'recipeYield': (it.get('role_text') or '1인분').split('·')[0].strip(),
            'recipeIngredient': ing,
            'recipeInstructions': instr,
            'nutrition': nutrition,
            'author': {'@type': 'Organization', 'name': doc['channel']['name'], 'url': doc['channel']['url']},
            'publisher': {'@type': 'Organization', 'name': '흰둥이 초간단 식단', 'url': site + '/'},
        }
        cuisine = it.get('cuisine') or '한식'
        if cuisine:
            rec['recipeCuisine'] = cuisine
        if mins:
            rec['totalTime'] = 'PT%dM' % int(mins)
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

    idx = next(i for i, x in enumerate(items) if x['slug'] == slug)
    prev_it = items[idx - 1] if idx > 0 else None
    next_it = items[idx + 1] if idx < len(items) - 1 else None

    cat_key = CAT_KEY.get(it['category'], 'bowl')
    cat_icon = CAT_ICON.get(it['category'], '🍲')
    ep = it.get('ep')

    body = []
    body.append(head_common(title_tag, desc, canonical, og_image, 'article', jsonlds))
    body.append('<body>')
    body.append('<div class="wrap narrow">')
    body.append('  <header class="topbar">')
    body.append('    <a class="back-btn" href="/recipes/">← 레시피 백과</a>')
    if ep:
        body.append(f'    <span class="badge ep">#{ep:02d}</span>')
    elif has_video:
        body.append('    <span class="badge ep">🎬 영상</span>')
    body.append('  </header>')
    body.append('  <nav class="crumbs" aria-label="현재 위치">')
    body.append('    <a href="/" data-reset-list="1">홈</a><span class="sep">/</span><a href="/recipes/">레시피 백과</a><span class="sep">/</span><span aria-current="page">%s</span>' % esc(it['title']))
    body.append('  </nav>')
    body.append('  <main>')
    body.append('  <article>')
    share_text = detail_share_text(it)
    share_title = '%s · 흰둥이 레시피 백과' % it['title']
    body.append('    <div class="d-hero">')
    body.append('      <div class="d-badges">')
    if is_recipe:
        body.append('        <span class="badge cat-%s">%s %s</span>' % (cat_key, cat_icon, esc(it['category'])))
        body.append('        <span class="badge role">%s</span>' % esc(it['role_text']))
        if it.get('method'):
            body.append('        <span class="badge role">%s</span>' % esc(it['method']))
        if not is_one_serving(it):
            body.append('        <span class="badge basis">%s</span>' % esc(it.get('nutrition_basis') or '1큰술 기준'))
    else:
        body.append('        <span class="badge info">정보형</span>')
        body.append('        <span class="badge">%s</span>' % esc(it['category']))
    body.append('      </div>')
    body.append('      <h1>%s</h1>' % esc(it['title']))
    body.append('      <p class="d-summary">%s</p>' % esc(it['summary']))
    body.append('      <ul class="fact-chips">')
    body.append('      %s' % fact_chips_html(it))
    body.append('      </ul>')
    if is_recipe:
        fine_bits = []
        if it.get('time_note'):
            fine_bits.append('⏱ %s' % it['time_note'])
        elif it.get('source') == 'catalog':
            fine_bits.append('⏱ 시간은 1인분 손질·조리 목표치(미실측)이며 기기·화력·재료 상태에 따라 달라져요.')
        basis = it.get('nutrition_basis')
        if basis and not is_one_serving(it):
            bt = batch_text(it)
            if bt:
                fine_bits.append('영양·재료비는 1큰술 기준이고, 아래 재료 목록은 1배치(13큰술) 분량이에요. 1배치 전체는 %s로 환산돼요(1큰술 기준값 × 13 추정).' % bt.replace('1배치(13큰술) 전체 ', ''))
            else:
                fine_bits.append('영양·재료비는 %s 기준이에요.' % basis)
        elif it.get('source') == 'catalog':
            fine_bits.append('영양·재료비는 1인분 기준이에요.')
        elif is_one_serving(it):
            fine_bits.append('영양·재료비는 1인분 기준이에요.')
        fine_bits.append(WEIGH_NOTE)
        fine_bits.append('가격·영양 수치는 추정치예요. 실제 가격·소비기한은 구매처와 제품 포장을 확인하세요.')
        body.append('      <p class="fine">%s</p>' % esc(' '.join(fine_bits)))
    body.append('    </div>')
    body.append('')
    if has_video:
        body.append(video_card(it, canonical, share_text))
    else:
        body.append(soon_box())
        body.append('')
        body.append('  <div class="share-row">')
        body.append('    ' + share_button(canonical, share_title, share_text))
        body.append('  </div>')
    body.append('')
    body.append('  <div class="eng-like-row">')
    body.append('    ' + like_button_html(slug))
    body.append('  </div>')
    body.append('')

    if is_recipe:
        body.append('    <section class="card" aria-labelledby="sec-ing">')
        body.append('      <h2 id="sec-ing"><span class="num">1</span>재료 · 계량 <span class="sub">%s</span></h2>' % esc(it['role_text']))
        body.append('      <ul class="ing-list">')
        for ing in it['ingredients']:
            body.append('        <li><span class="ing-name">%s</span><span class="ing-amt">%s</span></li>' % (esc(ing['name']), esc(ing['amount'])))
        body.append('      </ul>')
        if it.get('ingredient_note'):
            body.append('      <p class="note">%s</p>' % esc(it['ingredient_note']))
        if '밥숟가락·종이컵은 어림값' not in (it.get('ingredient_note') or ''):
            body.append('      <p class="weigh-note">계량 기준: 괄호 안 g/mL가 기준이고, 밥숟가락·종이컵은 어림값이에요.</p>')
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
        if ep:
            vid_src = '흰둥이 먹거리정보 #%02d' % ep
        elif has_video:
            vid_src = '흰둥이 먹거리정보 (유튜브 쇼츠)'
        else:
            vid_src = '흰둥이 먹거리정보 유튜브에서 순차 공개'
        body.append('      <p class="source-line">재료·계량·영양: 흰둥이 초간단 레시피 DB %s (%s) · 영상: %s · 알레르기·교차오염 여부는 보장하지 않아요.</p>' % (esc(it['db_version']), esc(it['db_id']), esc(vid_src)))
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
    body.append(comments_section_html(slug))
    body.append('')

    if related:
        body.append('    <section class="card related" aria-labelledby="sec-related">')
        body.append('      <h2 id="sec-related">🍲 함께 보면 좋은 레시피</h2>')
        body.append('      <div class="rel-grid">')
        for r in related:
            r_icon = CAT_ICON.get(r['category'], '🍲')
            r_vid = ' · 🎬 영상' if r.get('has_video') else ''
            body.append('        <a class="rel-item" href="/recipes/%s/">' % r['slug'])
            body.append('          <span class="rel-cat">%s %s%s</span>' % (r_icon, esc(r['category']), r_vid))
            body.append('          <span class="rel-title">%s</span>' % esc(r['title']))
            body.append('          <span class="rel-meta">%s · %s</span>' % (esc(r['cost_label']), esc(r['time_detail'])))
            body.append('        </a>')
        body.append('      </div>')
        body.append('    </section>')
        body.append('')

    body.append('    <nav class="cta-row" aria-label="이어서 하기">')
    body.append('      <a class="cta-btn" href="/">7일 식단 자동 계산하기 →</a>')
    body.append('      <a class="cta-btn ghost" href="/recipes/" data-reset-list="1">전체 레시피 보기</a>')
    body.append('    </nav>')
    body.append('')
    body.append('    <nav class="pager" aria-label="이전·다음 레시피">')
    if prev_it:
        pdir = ('← 이전 · #%02d' % prev_it['ep']) if prev_it.get('ep') else '← 이전 레시피'
        body.append('      <a class="prev" href="/recipes/%s/"><span class="dir">%s</span><span class="t">%s</span></a>' % (prev_it['slug'], pdir, esc(prev_it['title'])))
    else:
        body.append('      <span class="spacer" aria-hidden="true"></span>')
    if next_it:
        ndir = ('다음 · #%02d →' % next_it['ep']) if next_it.get('ep') else '다음 레시피 →'
        body.append('      <a class="next" href="/recipes/%s/"><span class="dir">%s</span><span class="t">%s</span></a>' % (next_it['slug'], ndir, esc(next_it['title'])))
    else:
        body.append('      <span class="spacer" aria-hidden="true"></span>')
    body.append('    </nav>')
    body.append('  </article>')
    body.append('  </main>')
    body.append(foot(site, True, doc.get('disclaimer', '')))
    return '\n'.join(body) + '\n'


def card_html(it):
    """목록 카드 1장 — JS cardHtml() 과 같은 마크업. 영상/글 카드 모두 같은 정보 구조."""
    slug = it['slug']
    has_video = bool(it.get('has_video'))
    title = it['title']
    chips = card_chips_html(it)
    batch_html = card_batch_html(it)
    foot_html = card_foot_html(it)
    if has_video:
        ep = it.get('ep')
        ep_label = ('#%02d' % ep) if ep else '🎬'
        kind_badge = '<span class="r-kind">정보</span>' if it['kind'] == 'info' else ''
        return (
            '<article class="r-card" data-slug="%s">\n'
            '        <a class="r-link" href="/recipes/%s/">\n'
            '          <div class="r-thumb">\n'
            '            <img src="%s" alt="%s 유튜브 쇼츠 썸네일" width="480" height="360" loading="lazy" decoding="async">\n'
            '            <span class="r-ep">%s</span>%s\n'
            '          </div>\n'
            '          <div class="r-body">\n'
            '            <span class="r-cat">%s</span>\n'
            '            <h2 class="r-title">%s</h2>\n'
            '            <ul class="r-chips">%s</ul>%s\n'
            '            %s\n'
            '          </div>\n'
            '        </a>\n'
            '      </article>'
        ) % (esc(slug), slug, THUMB % it['youtube_id'], esc(title), ep_label,
             kind_badge, esc(it['category']), esc(title), chips, batch_html, foot_html)
    ck = CAT_KEY.get(it['category'], 'bowl')
    icon = CAT_ICON.get(it['category'], '🍲')
    role = it.get('role') or it['category']
    return (
        '<article class="r-card r-card-novid" data-slug="%s">\n'
        '        <a class="r-link" href="/recipes/%s/">\n'
        '          <div class="r-thumb r-art art-%s">\n'
        '            <span class="r-art-ico" aria-hidden="true">%s</span>\n'
        '            <img class="r-art-dog" src="/assets/heendungi_apron.webp" alt="" width="38" height="38" loading="lazy" decoding="async">\n'
        '            <span class="r-art-cat">%s %s</span>\n'
        '          </div>\n'
        '          <div class="r-body">\n'
        '            <span class="r-cat">%s</span>\n'
        '            <h2 class="r-title">%s</h2>\n'
        '            <ul class="r-chips">%s</ul>%s\n'
        '            %s\n'
        '          </div>\n'
        '        </a>\n'
        '      </article>'
    ) % (esc(slug), slug, ck, icon, icon, esc(role), esc(it['category']), esc(title),
         chips, batch_html, foot_html)


LIST_JS = r'''<script>
(function () {
  var INDEX_URL = '/recipes/recipes_index.json';
  var PAGE = 36;
  var STORE_KEY = 'heendungi_recipes_list_v1';
  var BAND_LABEL = {};
  var CAT_ICON = {'덮밥·한그릇': '🍚', '국·찜·반찬': '🥘', '간편식·소스': '🥪', '먹거리 정보': '💡'};
  var CAT_KEY = {'덮밥·한그릇': 'bowl', '국·찜·반찬': 'side', '간편식·소스': 'quick', '먹거리 정보': 'info'};
  var state = { cat: 'all', price: 'all', ing: '', q: '', shown: PAGE };
  var ALL = null;
  var savedScroll = 0;

  var input = document.getElementById('recipeSearch');
  var clearBtn = document.getElementById('searchClear');
  var catChips = Array.prototype.slice.call(document.querySelectorAll('#catTabs .cat-chip'));
  var priceChips = Array.prototype.slice.call(document.querySelectorAll('#priceChips .cat-chip'));
  var ingChips = Array.prototype.slice.call(document.querySelectorAll('#ingChips .cat-chip'));
  var grid = document.getElementById('recipeGrid');
  var countEl = document.getElementById('resultCount');
  var videoCountEl = document.getElementById('videoCount');
  var resultLabelEl = document.getElementById('resultLabel');
  var resultBreakEl = document.getElementById('resultBreak');
  var shownEl = document.getElementById('shownText');
  var moreBtn = document.getElementById('moreBtn');
  var emptyEl = document.getElementById('emptyState');
  var emptyReset = document.getElementById('emptyReset');

  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function comma(n) { return Number(n).toLocaleString('ko-KR'); }
  function numText(v) {
    if (v == null) return '';
    var f = Number(v);
    if (f === Math.floor(f)) return String(f);
    return String(Math.round(f * 10) / 10);
  }

  // QA-05: 동의어·띄어쓰기 정규화 (달걀↔계란 · 닭고기→닭 · 팽이버섯→팽이 · 파→대파)
  function canonText(s) {
    return String(s == null ? '' : s).toLowerCase()
      .replace(/\s+/g, '')
      .replace(/달걀/g, '계란')
      .replace(/닭고기/g, '닭')
      .replace(/팽이버섯/g, '팽이');
  }
  function canonQuery(q) {
    var raw = String(q == null ? '' : q).toLowerCase().trim();
    if (!raw) return { compact: '', terms: [] };
    var rawToks = raw.split(/\s+/);
    var terms = [];
    for (var i = 0; i < rawToks.length; i++) {
      var t = rawToks[i].replace(/\s+/g, '');
      if (!t) continue;
      if (t === '파') t = '대파';
      terms.push(t);
    }
    var joined = terms.join('').replace(/달걀/g, '계란').replace(/닭고기/g, '닭').replace(/팽이버섯/g, '팽이');
    return { compact: joined, terms: terms };
  }

  function cardHtml(it) {
    var href = '/recipes/' + it.slug + '/';
    var chips, batchHtml = '';
    var foot = '<span class="r-soon">🎬 영상 준비 중</span>';
    if (it.kind === 'info') {
      chips = '<li>' + esc(it.meta || '먹거리 정보') + '</li><li class="na">가격·영양·조리시간 해당 없음</li>';
    } else {
      var timeTxt = it.timeText || ('약 ' + it.time + '분');
      var priceTxt = it.priceText || ('약 ' + comma(it.price) + '원');
      var bSuffix = it.nonServing ? ' (1큰술 기준)' : '';
      chips = '<li class="time">' + esc(timeTxt) + '</li>' +
              '<li class="cost">' + esc(priceTxt) + '</li>' +
              (it.kcal != null ? '<li class="kcal">' + esc(numText(it.kcal)) + ' kcal' + bSuffix + '</li>' : '<li class="kcal unknown">열량 미확인</li>') +
              (it.protein != null ? '<li class="protein">단백질 ' + esc(numText(it.protein)) + ' g' + bSuffix + '</li>' : '<li class="protein unknown">단백질 미확인</li>');
      if (it.batchText) batchHtml = '<p class="r-batch">' + esc(it.batchText) + '</p>';
    }
    if (it.hasVideo && it.youtubeId) {
      var epLabel = it.ep ? ('#' + (it.ep < 10 ? '0' + it.ep : it.ep)) : '🎬';
      var kindBadge = it.kind === 'info' ? '<span class="r-kind">정보</span>' : '';
      foot = it.kind === 'info' ? '<span class="r-soon r-info">💡 먹거리 정보</span>' : '<span class="r-soon r-video">▶ 영상 있음</span>';
      return '<article class="r-card" data-slug="' + esc(it.slug) + '">' +
        '<a class="r-link" href="' + href + '">' +
          '<div class="r-thumb">' +
            '<img src="https://i.ytimg.com/vi/' + esc(it.youtubeId) + '/hqdefault.jpg" alt="' + esc(it.title) + ' 유튜브 쇼츠 썸네일" width="480" height="360" loading="lazy" decoding="async">' +
            '<span class="r-ep">' + epLabel + '</span>' + kindBadge +
          '</div>' +
          '<div class="r-body">' +
            '<span class="r-cat">' + esc(it.cat) + '</span>' +
            '<h2 class="r-title">' + esc(it.title) + '</h2>' +
            '<ul class="r-chips">' + chips + '</ul>' + batchHtml +
            foot +
          '</div>' +
        '</a>' +
      '</article>';
    }
    var icon = CAT_ICON[it.cat] || '🍲';
    var ck = CAT_KEY[it.cat] || 'bowl';
    var role = it.role || it.cat;
    return '<article class="r-card r-card-novid" data-slug="' + esc(it.slug) + '">' +
      '<a class="r-link" href="' + href + '">' +
        '<div class="r-thumb r-art art-' + ck + '">' +
          '<span class="r-art-ico" aria-hidden="true">' + icon + '</span>' +
          '<img class="r-art-dog" src="/assets/heendungi_apron.webp" alt="" width="38" height="38" loading="lazy" decoding="async">' +
          '<span class="r-art-cat">' + icon + ' ' + esc(role) + '</span>' +
        '</div>' +
        '<div class="r-body">' +
          '<span class="r-cat">' + esc(it.cat) + '</span>' +
          '<h2 class="r-title">' + esc(it.title) + '</h2>' +
          '<ul class="r-chips">' + chips + '</ul>' + batchHtml +
          foot +
        '</div>' +
      '</a>' +
    '</article>';
  }

  function filtered() {
    var qobj = canonQuery(state.q);
    return ALL.filter(function (it) {
      if (state.cat === 'video') {
        if (!it.hasVideo) return false;
      } else if (state.cat !== 'all' && it.cat !== state.cat) {
        return false;
      }
      if (state.price !== 'all') {
        if (it.kind !== 'recipe' || it.nonServing || it.band !== state.price) return false;
      }
      if (state.ing) {
        if (!it.ing || it.ing.indexOf(state.ing) < 0) return false;
      }
      if (qobj.compact) {
        var blob = it._s || (it._s = canonText(it.title + ' ' + it.cat + ' ' + (it.tags || []).join(' ')));
        var hit = blob.indexOf(qobj.compact) >= 0;
        if (!hit && qobj.terms.length > 1) {
          hit = true;
          for (var i = 0; i < qobj.terms.length; i++) {
            if (blob.indexOf(qobj.terms[i]) < 0) { hit = false; break; }
          }
        }
        if (!hit) return false;
      }
      return true;
    });
  }

  function render() {
    if (!ALL) return;
    var list = filtered();
    var slice = list.slice(0, state.shown);
    grid.innerHTML = slice.map(cardHtml).join('');
    var nRecipe = 0, nInfo = 0, nVideo = 0;
    for (var i = 0; i < list.length; i++) {
      if (list[i].kind === 'recipe') nRecipe++; else nInfo++;
      if (list[i].hasVideo) nVideo++;
    }
    var infoOnly = (state.cat === '먹거리 정보') || (nRecipe === 0 && nInfo > 0);
    if (countEl) countEl.textContent = String(list.length);
    if (resultLabelEl) resultLabelEl.textContent = infoOnly ? '정보' : '결과';
    if (resultBreakEl) resultBreakEl.textContent = infoOnly ? '' : (' (요리 ' + nRecipe + ' · 정보 ' + nInfo + ')');
    if (videoCountEl) videoCountEl.textContent = String(nVideo);
    if (shownEl) shownEl.textContent = list.length ? ('지금 ' + slice.length + '개 표시 중') : '';
    emptyEl.classList.toggle('show', list.length === 0);
    var remain = list.length - slice.length;
    if (remain > 0) {
      moreBtn.hidden = false;
      moreBtn.textContent = '더 보기 (남은 ' + remain + '개)';
    } else {
      moreBtn.hidden = true;
    }
    if (clearBtn) clearBtn.classList.toggle('show', input.value.length > 0);
  }

  function setPressed(chips, attr, active) {
    chips.forEach(function (c) { c.setAttribute('aria-pressed', c.getAttribute(attr) === active ? 'true' : 'false'); });
  }

  function persist() {
    try {
      sessionStorage.setItem(STORE_KEY, JSON.stringify({
        cat: state.cat, price: state.price, ing: state.ing, q: state.q, shown: state.shown,
        scrollY: window.pageYOffset || document.documentElement.scrollTop || 0
      }));
    } catch (e) {}
  }
  function clearSaved() { try { sessionStorage.removeItem(STORE_KEY); } catch (e) {} }
  function loadSaved() {
    try {
      var raw = sessionStorage.getItem(STORE_KEY);
      if (!raw) return null;
      var d = JSON.parse(raw);
      return (d && typeof d === 'object') ? d : null;
    } catch (e) { return null; }
  }
  function applyStateToUI() {
    if (input) input.value = state.q;
    setPressed(catChips, 'data-cat', state.cat);
    setPressed(priceChips, 'data-price', state.price);
    ingChips.forEach(function (c) {
      c.setAttribute('aria-pressed', (state.ing && c.getAttribute('data-ing') === state.ing) ? 'true' : 'false');
    });
  }
  function restoreScroll() {
    if (!savedScroll) return;
    var y = savedScroll;
    savedScroll = 0;
    var html = document.documentElement;
    var prev = html.style.scrollBehavior || '';
    html.style.scrollBehavior = 'auto';
    window.scrollTo(0, y);
    setTimeout(function () { window.scrollTo(0, y); html.style.scrollBehavior = prev; }, 90);
  }

  // QA-08: 목록 상태 복원 (뒤로가기) — 홈/전체 보기에서만 초기화
  var saved = loadSaved();
  if (saved) {
    var okCats = {}, okPrices = {}, okIngs = {};
    catChips.forEach(function (c) { okCats[c.getAttribute('data-cat')] = 1; });
    priceChips.forEach(function (c) { okPrices[c.getAttribute('data-price')] = 1; });
    ingChips.forEach(function (c) { okIngs[c.getAttribute('data-ing')] = 1; });
    state.cat = okCats[saved.cat] ? saved.cat : 'all';
    state.price = okPrices[saved.price] ? saved.price : 'all';
    state.ing = okIngs[saved.ing] ? saved.ing : '';
    state.q = typeof saved.q === 'string' ? saved.q : '';
    var sh = parseInt(saved.shown, 10) || PAGE;
    state.shown = Math.max(PAGE, Math.ceil(sh / PAGE) * PAGE);
    savedScroll = Math.max(0, parseInt(saved.scrollY, 10) || 0);
    if (savedScroll) { try { if ('scrollRestoration' in history) history.scrollRestoration = 'manual'; } catch (e) {} }
    applyStateToUI();
  }

  input.addEventListener('input', function () {
    state.q = input.value;
    state.shown = PAGE;
    render();
    persist();
  });
  clearBtn.addEventListener('click', function () {
    input.value = '';
    state.q = '';
    state.shown = PAGE;
    render();
    persist();
    input.focus();
  });
  catChips.forEach(function (ch) {
    ch.addEventListener('click', function () {
      state.cat = ch.getAttribute('data-cat') || 'all';
      setPressed(catChips, 'data-cat', state.cat);
      state.shown = PAGE;
      render();
      persist();
    });
  });
  priceChips.forEach(function (ch) {
    ch.addEventListener('click', function () {
      state.price = ch.getAttribute('data-price') || 'all';
      setPressed(priceChips, 'data-price', state.price);
      state.shown = PAGE;
      render();
      persist();
    });
  });
  ingChips.forEach(function (ch) {
    ch.addEventListener('click', function () {
      var v = ch.getAttribute('data-ing') || '';
      state.ing = (state.ing === v) ? '' : v;
      ingChips.forEach(function (c) { c.setAttribute('aria-pressed', (state.ing && c.getAttribute('data-ing') === state.ing) ? 'true' : 'false'); });
      state.shown = PAGE;
      render();
      persist();
    });
  });
  moreBtn.addEventListener('click', function () {
    state.shown += PAGE;
    render();
    persist();
  });
  emptyReset.addEventListener('click', function () {
    clearSaved();
    input.value = '';
    state = { cat: 'all', price: 'all', ing: '', q: '', shown: PAGE };
    applyStateToUI();
    render();
    input.focus();
  });
  // 카드 클릭 직전 스크롤 위치까지 확실히 저장
  grid.addEventListener('click', function (ev) {
    var t = ev.target;
    while (t && t !== grid && !(t.tagName === 'A' && t.getAttribute('href'))) t = t.parentNode;
    if (t && t !== grid) persist();
  }, true);
  // 홈/전체 보기 링크를 누르면 저장 상태 초기화
  document.addEventListener('click', function (ev) {
    var t = ev.target;
    while (t && t !== document) {
      if (t.getAttribute && t.getAttribute('data-reset-list')) { clearSaved(); break; }
      t = t.parentNode;
    }
  }, true);
  var scrollTimer = null;
  window.addEventListener('scroll', function () {
    if (scrollTimer) clearTimeout(scrollTimer);
    scrollTimer = setTimeout(function () { scrollTimer = null; persist(); }, 150);
  }, { passive: true });
  window.addEventListener('pagehide', persist);
  window.addEventListener('beforeunload', persist);

  if (window.fetch) {
    fetch(INDEX_URL, { cache: 'no-cache' }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    }).then(function (data) {
      BAND_LABEL = {};
      (data.bands || []).forEach(function (b) { BAND_LABEL[b.key] = b.label; });
      ALL = data.items || [];
      for (var i = 0; i < ALL.length; i++) {
        ALL[i]._s = canonText(ALL[i].title + ' ' + ALL[i].cat + ' ' + (ALL[i].tags || []).join(' '));
      }
      render();
      restoreScroll();
    }).catch(function () {
      // 인덱스를 못 불러오면 서버가 그린 첫 36장을 그대로 둔다.
    });
  }
})();
</script>'''


SHARE_JS = r'''<script>
(function () {
  var toastTimer = null;
  function showToast(msg) {
    var t = document.getElementById('shareToast');
    if (!t) return;
    t.textContent = msg;
    t.classList.add('show');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.classList.remove('show'); }, 2000);
  }
  function legacyCopy(url) {
    var ok = false;
    try {
      var ta = document.createElement('textarea');
      ta.value = url;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.top = '0';
      ta.style.left = '-9999px';
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      ok = !!(document.execCommand && document.execCommand('copy'));
      document.body.removeChild(ta);
    } catch (e) { ok = false; }
    showToast(ok ? '링크를 복사했어요!' : '주소창의 링크를 복사해 주세요.');
    return ok;
  }
  function copyUrl(url) {
    try {
      if (typeof navigator !== 'undefined' && navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
        navigator.clipboard.writeText(url).then(function () {
          showToast('링크를 복사했어요!');
        }).catch(function () {
          legacyCopy(url);
        });
        return;
      }
    } catch (e) {}
    legacyCopy(url);
  }
  function shareFrom(btn) {
    var url = btn.getAttribute('data-share-url') || '';
    if (!url && typeof location !== 'undefined') url = location.href;
    var title = btn.getAttribute('data-share-title') || document.title;
    var text = btn.getAttribute('data-share-text') || title;
    try {
      if (typeof navigator !== 'undefined' && typeof navigator.share === 'function') {
        navigator.share({ title: title, text: text, url: url }).catch(function (err) {
          if (err && err.name === 'AbortError') return;
          copyUrl(url);
        });
        return;
      }
    } catch (e) {}
    copyUrl(url);
  }
  var btns = document.querySelectorAll('.share-btn[data-share-url]');
  Array.prototype.forEach.call(btns, function (btn) {
    btn.addEventListener('click', function (ev) {
      if (ev && ev.preventDefault) ev.preventDefault();
      shareFrom(btn);
    });
  });
  // v2.9.4: 한상차림 버튼 — 실제 조합 계산은 아직 개발 전, 정직한 준비 중 안내만 띄운다.
  var hsBtn = document.getElementById('hansangBtn');
  if (hsBtn) {
    hsBtn.addEventListener('click', function (ev) {
      if (ev && ev.preventDefault) ev.preventDefault();
      showToast('한상차림 기능 준비 중이에요! 곧 2~4개 요리를 한 번에 엮어 드릴게요.');
    });
  }
  // v2.9.6(QA-08): 홈·전체 보기 링크를 누르면 목록 복원 상태를 초기화한다.
  document.addEventListener('click', function (ev) {
    var t = ev.target;
    while (t && t !== document) {
      if (t.getAttribute && t.getAttribute('data-reset-list')) {
        try { sessionStorage.removeItem('heendungi_recipes_list_v1'); } catch (e) {}
        break;
      }
      t = t.parentNode;
    }
  }, true);
})();
</script>'''


def build_index_json(bundle):
    doc = bundle['doc']
    items = bundle['items']
    recipes = [i for i in items if i['kind'] == 'recipe']
    video_n = sum(1 for i in items if i.get('has_video'))
    out_items = []
    for it in items:
        o = {'slug': it['slug'], 'title': it['title'], 'cat': it['category'], 'kind': it['kind']}
        if it['kind'] == 'recipe':
            o['price'] = int(it['cost_krw'])
            o['band'] = band_of(it['cost_krw'])
            o['priceText'] = it['cost_chip']
            o['time'] = it.get('time_min')
            o['timeText'] = card_time_text(it)
            o['kcal'] = it.get('kcal')
            o['protein'] = it.get('protein_g')
            if not is_one_serving(it):
                o['nonServing'] = True
            bt = batch_text(it)
            if bt:
                o['batchText'] = bt
            if it.get('role'):
                o['role'] = it['role']
            # 카드 표시용 핵심 재료 2~3개(mt)와 검색용 태그(원재료 이름 + 인기 칩 동의어) 분리
            o['mt'] = (it.get('main_tags') or [])[:3]
            o['tags'] = unique(list(it.get('search_tags') or []) + list(it.get('chips') or []))[:18]
            o['ing'] = it.get('chips', [])
        else:
            o['meta'] = (it.get('info_meta') or '먹거리 정보').split(' · ')[0]
        o['hasVideo'] = bool(it.get('has_video'))
        if it.get('has_video'):
            o['youtubeId'] = it['youtube_id']
        if it.get('ep'):
            o['ep'] = it['ep']
        if it.get('db_id'):
            o['dbId'] = it['db_id']
        out_items.append(o)
    return {
        'schema': 'heendungi-recipes-index-v1',
        'updated_at': doc.get('updated_at', ''),
        'total': len(items),
        'recipes': len(recipes),
        'videos': video_n,
        'cats': doc.get('categories', ALLOWED_CATS),
        'bands': [{'key': k, 'label': l} for k, l in BANDS],
        'popular': [n for n, _ in POPULAR_ING],
        'items': out_items,
    }


def build_list(bundle):
    doc = bundle['doc']
    site = doc['site_url'].rstrip('/')
    items = bundle['items']
    cats = doc['categories']
    total = len(items)
    recipe_n = sum(1 for i in items if i['kind'] == 'recipe')
    info_n = total - recipe_n
    video_n = sum(1 for i in items if i.get('has_video'))
    canonical = site + '/recipes/'
    title = '흰둥이 레시피 백과 — 초간단 레시피 %d편' % recipe_n
    desc = ('유튜브 흰둥이 먹거리정보의 초간단 레시피와 식단 DB 알짜 레시피 %d편을 한곳에. 재료·계량·만드는 법·'
            '예상 재료비와 영양을 확인하고, 식단 계산기로 7일 식단까지 짜 보세요. (요리 %d편 + 먹거리 정보 %d편 · 영상 공개 %d편)'
            % (recipe_n, recipe_n, info_n, video_n))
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
                {'@type': 'ListItem', 'position': i + 1, 'name': it['title'], 'url': '%s/recipes/%s/' % (site, it['slug'])}
                for i, it in enumerate(items)
            ],
        },
    }]

    out = []
    out.append(head_common(title, desc, canonical, site + '/heendungi.png', 'website', jsonlds))
    out.append('<body>')
    out.append('<div class="wrap">')
    out.append('  <header class="topbar">')
    out.append('    <a class="brand" href="/recipes/" aria-label="흰둥이 레시피 백과 홈" data-reset-list="1">')
    out.append('      <img class="brand-avatar" src="/assets/heendungi_apron.webp" alt="흰둥이" width="42" height="42" decoding="async">')
    out.append('      <span class="brand-name">흰둥이 레시피 백과</span>')
    out.append('    </a>')
    out.append('    <div class="auth-nav" id="authNav" aria-label="친구 계정">')
    out.append('      <button class="auth-btn auth-btn-main" type="button" data-auth-action="login">친구로 입장</button>')
    out.append('      <button class="auth-btn" type="button" data-auth-action="register">친구되기</button>')
    out.append('    </div>')
    out.append('  </header>')
    out.append('')
    out.append('  <main>')
    out.append('    <div class="page-hero">')
    out.append('      <span class="badge">🍲 요리 %d편 · 정보 %d편 · 영상 %d편</span>' % (recipe_n, info_n, video_n))
    out.append('      <h1>한 그릇 뚝딱,<br>흰둥이 레시피 백과</h1>')
    out.append('      <p class="hero-sub">영상으로 본 레시피부터 식단 DB의 알짜 레시피까지 — 재료·계량·만드는 법·예상 재료비를 한 장에 정리했어요. 요리 %d편 + 먹거리 정보 %d편, 영상은 차근차근 늘어나요.</p>' % (recipe_n, info_n))
    out.append('      <div class="hero-cta"><a class="cta-btn" href="/">7일 식단 자동 계산하기 →</a>%s</div>' % share_button(
        canonical, '흰둥이 레시피 백과 — 초간단 레시피 %d편' % recipe_n,
        '흰둥이 레시피 백과 · 초간단 레시피 %d편 (영상 %d편)' % (recipe_n, video_n), label='공유'))
    out.append('      <div class="hero-cta-sub"><button class="hansang-btn" id="hansangBtn" type="button" aria-label="한상차림 (준비 중)"><span class="hansang-ico" aria-hidden="true">🍱</span> 한상차림 <span class="hansang-soon">준비 중</span></button></div>')
    out.append('    </div>')
    out.append('')
    out.append('    <section class="tools" aria-label="레시피 검색과 분류">')
    out.append('      <div class="search-box">')
    out.append('        <span class="search-ico" aria-hidden="true">🔍</span>')
    out.append('        <input class="search-input" id="recipeSearch" type="search" inputmode="search" enterkeyhint="search" autocomplete="off" placeholder="메뉴·재료로 찾기 (예: 두부)" aria-label="레시피 검색 (메뉴 이름·재료)">')
    out.append('        <button class="search-clear" id="searchClear" type="button" aria-label="검색어 지우기">✕</button>')
    out.append('      </div>')
    out.append('      <div class="chip-row" id="catTabs" role="group" aria-label="종류">')
    out.append('        <button class="cat-chip" type="button" data-cat="all" aria-pressed="true">전체 <span class="n">%d</span></button>' % total)
    out.append('        <button class="cat-chip" type="button" data-cat="video" aria-pressed="false">🎬 영상 있음 <span class="n">%d</span></button>' % video_n)
    for c in cats:
        n = sum(1 for i in items if i['category'] == c)
        out.append('        <button class="cat-chip" type="button" data-cat="%s" aria-pressed="false">%s <span class="n">%d</span></button>' % (esc(c), esc(c), n))
    out.append('      </div>')
    out.append('      <div class="chip-row" id="priceChips" role="group" aria-label="1인분 예상 재료비">')
    out.append('        <span class="chip-label" aria-hidden="true">금액</span>')
    out.append('        <button class="cat-chip price-chip" type="button" data-price="all" aria-pressed="true">전체</button>')
    for key, label in BANDS:
        n = sum(1 for i in items if i['kind'] == 'recipe' and is_one_serving(i) and band_of(i['cost_krw']) == key)
        out.append('        <button class="cat-chip price-chip" type="button" data-price="%s" aria-pressed="false">%s <span class="n">%d</span></button>' % (key, esc(label), n))
    out.append('      </div>')
    out.append('      <p class="price-note" id="priceNote">금액 구간은 1인분 기준 요리만 집계해요 · 만능 간장소스(ep02) 1큰술 단가는 1인분 가격대에서 제외했어요.</p>')
    out.append('      <div class="chip-row" id="ingChips" role="group" aria-label="주재료">')
    out.append('        <span class="chip-label" aria-hidden="true">재료</span>')
    for name, _tokens in POPULAR_ING:
        out.append('        <button class="cat-chip ing-chip" type="button" data-ing="%s" aria-pressed="false">%s</button>' % (esc(name), esc(name)))
    out.append('      </div>')
    out.append('    </section>')
    out.append('')
    out.append('    <div class="result-line">')
    out.append('      <span class="result-total">전체 <b>%d</b>건 (요리 %d · 정보 %d) · 전체 영상 %d편</span>' % (total, recipe_n, info_n, video_n))
    out.append('      <span class="result-filter" id="filterLine" aria-live="polite"><span id="resultLabel">결과</span> <b id="resultCount">%d</b>건<span id="resultBreak"> (요리 %d · 정보 %d)</span> · 영상 <b id="videoCount">%d</b>건</span>' % (total, recipe_n, info_n, video_n))
    out.append('      <span class="shown" id="shownText">지금 %d개 표시 중</span>' % min(LIST_PAGE_SIZE, total))
    out.append('    </div>')
    out.append('    <p class="grid-note">카드의 재료비·열량·단백질·시간은 상세와 같은 1인분 기준 추정치예요 · 값이 없으면 미확인으로 표시해요.</p>')
    out.append('')
    out.append('    <section class="grid" id="recipeGrid" aria-label="레시피 목록">')
    for it in items[:LIST_PAGE_SIZE]:
        out.append('      ' + card_html(it))
    out.append('    </section>')
    out.append('')
    remain = total - LIST_PAGE_SIZE
    out.append('    <div class="more-wrap">')
    out.append('      <button class="more-btn" id="moreBtn" type="button"%s>더 보기 (남은 %d개)</button>' % ('' if remain > 0 else ' hidden', max(0, remain)))
    out.append('    </div>')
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


def build_sitemap(bundle):
    doc = bundle['doc']
    site = doc['site_url'].rstrip('/')
    lastmod = doc.get('updated_at', '')
    urls = [
        (site + '/', lastmod, '1.0', 'weekly'),
        (site + '/privacy', lastmod, '0.3', 'yearly'),
        (site + '/recipes/', lastmod, '0.9', 'weekly'),
    ]
    for it in bundle['items']:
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


def build(bundle, quiet=False):
    doc = bundle['doc']
    items = bundle['items']
    recipes = [i for i in items if i['kind'] == 'recipe']
    os.makedirs(RECIPES_DIR, exist_ok=True)
    css_path = os.path.join(RECIPES_DIR, 'recipes.css')
    with open(css_path, 'w', encoding='utf-8') as f:
        f.write(CSS)
    list_path = os.path.join(RECIPES_DIR, 'index.html')
    with open(list_path, 'w', encoding='utf-8') as f:
        f.write(build_list(bundle))
    idx_obj = build_index_json(bundle)
    with open(INDEX_JSON_PATH, 'w', encoding='utf-8') as f:
        json.dump(idx_obj, f, ensure_ascii=False, separators=(',', ':'))
    for it in items:
        d = os.path.join(RECIPES_DIR, it['slug'])
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, 'index.html')
        with open(p, 'w', encoding='utf-8') as f:
            f.write(build_detail(it, items, doc, related_for(it, recipes)))
    with open(SITEMAP_PATH, 'w', encoding='utf-8') as f:
        f.write(build_sitemap(bundle))
    if not quiet:
        print('recipes/index.html          %8d B' % os.path.getsize(list_path))
        print('recipes/recipes.css         %8d B' % os.path.getsize(css_path))
        print('recipes/recipes_index.json  %8d B' % os.path.getsize(INDEX_JSON_PATH))
        print('sitemap.xml                 %8d B' % os.path.getsize(SITEMAP_PATH))
        print('상세 HTML %d편 (기존 22 + 신규 %d)' % (len(items), len(items) - 22))
        print('총 HTML %d개 (목록 1 + 상세 %d) · sitemap %d URL' % (len(items) + 1, len(items), 3 + len(items)))


def main():
    ap = argparse.ArgumentParser(description='흰둥이 레시피 백과 /recipes/ 정적 페이지 생성')
    ap.add_argument('--check', action='store_true', help='생성하지 않고 데이터 검증만')
    args = ap.parse_args()
    bundle = load_all()
    errs = validate_all(bundle) + validate_items(bundle)
    if errs:
        print('데이터 검증 실패 %d건:' % len(errs))
        for e in errs[:60]:
            print('  -', e)
        sys.exit(1)
    items = bundle['items']
    recipes = [i for i in items if i['kind'] == 'recipe']
    info = [i for i in items if i['kind'] == 'info']
    videos = [i for i in items if i.get('has_video')]
    print('데이터 검증 OK · 전체 %d편 (요리 %d + 정보 %d) · 영상 %d편 · 영상 준비 중 %d편' % (
        len(items), len(recipes), len(info), len(videos), len(items) - len(videos)))
    for c in ALLOWED_CATS:
        print('  · %s %d' % (c, sum(1 for i in items if i['category'] == c)))
    for k, label in BANDS:
        print('  · %s %d' % (label, sum(1 for i in recipes if band_of(i['cost_krw']) == k)))
    if args.check:
        return
    build(bundle)


if __name__ == '__main__':
    main()
