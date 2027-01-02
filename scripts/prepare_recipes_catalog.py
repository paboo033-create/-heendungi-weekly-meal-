#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""흰둥이 초간단 식단 — v6.1-unified DB → /recipes/ 확장용 카탈로그 생성.

입력
  - downloads/흰둥이_초간단_레시피_통합800선_DB_v6_요린이계량.json (기본 경로, --db 로 변경)
  - data/recipes_featured.json (기존 22편 — db_id 중복 판별용)
  - data/recipes_youtube_map.json (있으면 매칭 현황만 기록)

출력
  - data/recipes_catalog.json
      · `meal_role == "main"` 인 알짜 549건 전체(초압 800건 중 variant 229 + side_or_sauce 22 제외)
      · 사이트 스키마로 정리한 레코드(재료·계량·조리법·안전·원가·영양·태그·카테고리)
      · 원본 DB 값만 사용하고, 가격·영양은 그대로 '추정'으로 다룬다(새 숫자 생성 없음).

원칙
  - DB에 없는 사실은 만들지 않는다.
  - 보관 안내가 DB에 없을 때만 짧은 보수적 문구를 덧붙인다(과장 금지).
  - 유튜브 영상 ID 는 data/recipes_youtube_map.json 한 곳에서만 관리한다.

사용법
    python3 scripts/prepare_recipes_catalog.py
    python3 scripts/prepare_recipes_catalog.py --db /path/to/v6.json
"""
import argparse
import json
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
DEFAULT_DB = os.path.normpath(os.path.join(
    REPO, '..', '..', 'downloads', '흰둥이_초간단_레시피_통합800선_DB_v6_요린이계량.json'))
OUT_PATH = os.path.join(REPO, 'data', 'recipes_catalog.json')
FEATURED_PATH = os.path.join(REPO, 'data', 'recipes_featured.json')
YTMAP_PATH = os.path.join(REPO, 'data', 'recipes_youtube_map.json')

MAIN_COUNT = 549
STORAGE_LINE = ('제품 포장의 소비기한·보관 지침을 우선 확인하세요. '
                '조리한 음식은 실온 2시간 이내 드시거나 식혀서 냉장 보관하세요.')

# 인기 주재료 칩 10종 — 이름에 아래 토큰이 하나라도 있으면 해당 칩으로 분류한다.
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

# 카테고리(종류) 분류: 역할이 국·반찬이면 국·찜·반찬, 간식이면 간편식·소스,
# 한끼는 가족(family) 기준으로 한그릇 식사 / 간편식(토스트·샌드·랩·요거트 등)을 나눈다.
QUICK_FAMILIES = {
    '팬 토스트', '모닝빵 샌드', '라이스페이퍼 쌈', '또띠아 랩', '그릭요거트 볼',
    '샐러드', '랩', '롤', '샌드위치', '팬케이크', '안주',
}
QUICK_TITLE_TOKENS = ['토스트', '샌드', '또띠아', '랩', '라이스페이퍼', '김말이', '김쌈',
                      '샐러드', '요거트', '오트볼', '팬케이크']

PANTRY_FOR_FILL = {'물', '소금', '설탕', '후추', '식용유', '올리브유'}

# 카드에 보여 줄 핵심 재료 이름을 더 읽기 쉬운 말로만 바꿔 표기(원재료 데이터는 그대로).
TAG_DISPLAY = {
    '닭가슴살완제품': '닭가슴살',
    '소고기얇은살': '소고기',
    '돼지앞다리얇은살': '돼지고기',
    '돼지다짐육': '돼지고기',
    '미역불린것': '미역',
    '삶은메추리알': '메추리알',
    '냉동오징어': '오징어',
    '냉동단호박': '단호박',
    '냉동혼합채소': '채소',
    '햄슬라이스': '햄',
    '김치볶음완제품': '김치볶음',
    '복숭아통조림': '복숭아',
    '스프용크림': '크림',
    '참치캔': '참치',
    '연어캔': '연어',
    '옥수수캔': '옥수수',
    '병아리콩캔': '병아리콩',
    '흰강낭콩캔': '흰강낭콩',
    '고등어캔': '고등어',
    '꽁치캔': '꽁치',
}


def classify(r):
    role = r.get('role')
    if role in ('국', '반찬'):
        return '국·찜·반찬'
    if role == '간식':
        return '간편식·소스'
    if role == '한끼':
        fam = r.get('family')
        if fam:
            return '간편식·소스' if fam in QUICK_FAMILIES else '덮밥·한그릇'
        title = (r.get('title') or '').replace('콘샐러드', '')
        if any(w in title for w in QUICK_TITLE_TOKENS):
            return '간편식·소스'
        return '덮밥·한그릇'
    return '덮밥·한그릇'


def num_text(v):
    f = float(v)
    if f == int(f):
        return str(int(f))
    return ('%.1f' % f).rstrip('0').rstrip('.')


def slug_for(db_id):
    m = re.match(r'^HD(\d+)$', db_id)
    if not m:
        raise ValueError('알 수 없는 DB ID: %r' % db_id)
    return 'hd-%03d' % int(m.group(1))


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


def derive_main_tags(r):
    """카드에 보여 줄 핵심 재료 2~3개."""
    main = [t for t in (r.get('main_tags') or []) if t]
    if not main:
        main = [t for t in (r.get('tags') or []) if t not in PANTRY_FOR_FILL]
    if len(main) < 2:
        for ing in r.get('ingredients') or []:
            nm = ing.get('name')
            if nm and nm not in PANTRY_FOR_FILL:
                main.append(nm)
            if len(main) >= 3:
                break
    main = unique(main)
    if not main:
        main = unique([i.get('name') for i in r.get('ingredients') or []])[:2]
    return main[:3]


CHIP_FALSE_FRIENDS = ['새우젓', '참치액', '멸치액', '액젓', '멸치다시마', '다시마물']


def clean_for_chips(blob):
    for w in CHIP_FALSE_FRIENDS:
        blob = blob.replace(w, ' ')
    return blob


def chip_matches(names_blob):
    blob = clean_for_chips(names_blob)
    return [name for name, tokens in POPULAR_ING if any(tok in blob for tok in tokens)]


ROLE_LABEL = {'한끼': '한 끼', '국': '국·찌개', '반찬': '반찬', '간식': '간식'}


def with_particle_ro(word):
    """받침이 있으면 '으로', 없으면 '로' (한글 음절 기준)."""
    word = (word or '').strip()
    if not word:
        return '로'
    ch = word[-1]
    if '가' <= ch <= '힣':
        jong = (ord(ch) - 0xAC00) % 28
        # 받침이 없거나 ㄹ 받침이면 '로' (예: 국물로, 계란말이로), 그 밖의 받침은 '으로'
        if jong != 0 and jong != 8:
            return word + '으로'
    return word + '로'


def make_summary(r, summary_hook):
    hook = (r.get('hook') or '').strip()
    method = r.get('method') or ''
    role = ROLE_LABEL.get(r.get('role'), r.get('role') or '요리')
    time_min = r.get('time_min')
    if not hook:
        return '%s 조리 %s분 목표, %s 메뉴예요.' % (method, num_text(time_min), role)
    base = hook if hook.endswith(('.', '!', '?')) else hook + '.'
    if '분' in hook:
        return '%s %s 만드는 %s 메뉴예요.' % (base, with_particle_ro(method), role)
    return '%s %s 조리 %s분 목표, %s 메뉴예요.' % (base, method, num_text(time_min), role)


def build_record(r):
    db_id = r['id']
    time_min = int(r['time_min'])
    cost = int(r['cost_krw'])
    kcal = r.get('kcal')
    protein = r.get('protein_g')
    servings = r.get('servings') or 1
    basis = r.get('portion_basis') or ('1인분 기준' if servings == 1 else '%s인분 기준' % servings)

    ingredients = []
    for ing in r.get('ingredients') or []:
        name = (ing.get('name') or '').strip()
        amount = (ing.get('display_quantity') or '').strip()
        if not amount:
            q = ing.get('quantity')
            u = ing.get('unit') or ''
            amount = '%s %s' % (num_text(q), u.strip()) if q is not None else ''
        if name and amount:
            ingredients.append({'name': name, 'amount': amount})

    steps = r.get('steps_display') or r.get('steps') or []
    steps = [str(s).strip() for s in steps if str(s).strip()]
    original_steps = r.get('steps') or []
    if not steps:
        steps = [str(s).strip() for s in original_steps if str(s).strip()]

    safety = unique([r.get('safety_note'), r.get('allergen_warning'), STORAGE_LINE])
    ingredient_note = (r.get('household_measure_note') or '').strip()

    raw_main_tags = derive_main_tags(r)
    main_tags = unique([TAG_DISPLAY.get(t, t) for t in raw_main_tags])
    ing_names = unique([i['name'] for i in ingredients])
    tags = unique(main_tags + ing_names + (r.get('tags') or []) + (r.get('ingredient_tags') or []))
    tags = tags[:16]
    names_blob = ' '.join(ing_names + raw_main_tags + (r.get('tags') or []) + [r.get('title') or ''])
    chips = chip_matches(names_blob)

    cat = classify(r)
    rec = {
        'db_id': db_id,
        'number': int(r.get('number') or int(db_id[2:])),
        'slug': slug_for(db_id),
        'title': (r.get('title') or '').strip(),
        'category': cat,
        'role': r.get('role') or '',
        'method': r.get('method') or '',
        'cuisine': r.get('cuisine') or None,
        'summary': make_summary(r, r.get('hook')),
        'time_min': time_min,
        'cost_krw': cost,
        'kcal': kcal,
        'protein_g': protein,
        'servings': servings,
        'nutrition_basis': basis,
        'main_tags': main_tags,
        'tags': tags,
        'chips': chips,
        'ingredients': ingredients,
        'ingredient_note': ingredient_note,
        'steps': steps,
        'safety': safety,
        'status': r.get('status') or '',
    }
    return rec


def main():
    ap = argparse.ArgumentParser(description='v6.1-unified DB → data/recipes_catalog.json')
    ap.add_argument('--db', default=DEFAULT_DB, help='v6.1-unified JSON 경로')
    ap.add_argument('--out', default=OUT_PATH)
    args = ap.parse_args()

    with open(args.db, encoding='utf-8') as f:
        db = json.load(f)
    recipes = db.get('recipes') or []
    main_rows = [r for r in recipes if r.get('meal_role') == 'main']
    if len(main_rows) != MAIN_COUNT:
        print('ERROR: main 레시피가 %d건이어야 하는데 %d건입니다.' % (MAIN_COUNT, len(main_rows)))
        sys.exit(1)

    featured = {}
    if os.path.isfile(FEATURED_PATH):
        with open(FEATURED_PATH, encoding='utf-8') as f:
            featured = json.load(f)
    featured_db_ids = [it.get('db_id') for it in featured.get('items', []) if it.get('db_id')]
    main_ids = {r['id'] for r in main_rows}
    matched_in_main = sorted([i for i in featured_db_ids if i in main_ids],
                             key=lambda x: int(x[2:]))
    featured_non_main = sorted([i for i in featured_db_ids if i not in main_ids],
                               key=lambda x: int(x[2:]))

    items = [build_record(r) for r in main_rows]
    items.sort(key=lambda x: (x['number'], x['db_id']))

    # 필수 값 점검
    errs = []
    slugs = set()
    for it in items:
        tag = '%s %s' % (it['db_id'], it['slug'])
        if not it['title'] or not it['ingredients'] or not it['steps'] or not it['safety']:
            errs.append('%s: 필수 필드 누락' % tag)
        if it['slug'] in slugs:
            errs.append('%s: slug 중복' % tag)
        slugs.add(it['slug'])
        if it['category'] not in ('덮밥·한그릇', '국·찜·반찬', '간편식·소스'):
            errs.append('%s: 알 수 없는 카테고리 %r' % (tag, it['category']))
    if errs:
        print('카탈로그 검증 실패 %d건:' % len(errs))
        for e in errs[:30]:
            print('  -', e)
        sys.exit(1)

    stats = Counter(r.get('meal_role') for r in recipes)
    cat_counts = Counter(it['category'] for it in items)
    out = {
        'schema': 'heendungi-recipes-catalog-v1',
        'source': {
            'schema_version': db.get('schema_version'),
            'version': db.get('version'),
            'updated_at': db.get('updated_at'),
            'total': len(recipes),
            'main': len(main_rows),
            'variant': stats.get('variant', 0),
            'side_or_sauce': stats.get('side_or_sauce', 0),
        },
        'matched_featured_in_main': matched_in_main,
        'featured_non_main': featured_non_main,
        'category_counts': dict(cat_counts),
        'items': items,
    }
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
    sz = os.path.getsize(args.out)
    print('wrote %s (%d items, %s B = %.1f KB)' % (
        os.path.relpath(args.out, REPO), len(items), format(sz, ','), sz / 1024.0))
    print('source: %s %s · total %d · main %d · variant %d · side_or_sauce %d' % (
        db.get('schema_version'), db.get('updated_at'), len(recipes), len(main_rows),
        stats.get('variant', 0), stats.get('side_or_sauce', 0)))
    print('featured matched in main: %d (%s)' % (len(matched_in_main), ', '.join(matched_in_main)))
    print('featured non-main: %d (%s)' % (len(featured_non_main), ', '.join(featured_non_main)))
    print('categories: %s' % ', '.join('%s %d' % (k, cat_counts[k]) for k in
                                       ('덮밥·한그릇', '국·찜·반찬', '간편식·소스')))
    # 참고 통계
    bands = Counter()
    for it in items:
        c = it['cost_krw']
        bands['~2,000원' if c <= 2000 else '2,000~3,500원' if c <= 3500 else
              '3,500~5,000원' if c <= 5000 else '5,000원+'] += 1
    print('price bands(main): %s' % ', '.join('%s %d' % (k, bands[k]) for k in
                                             ('~2,000원', '2,000~3,500원', '3,500~5,000원', '5,000원+')))
    chips = Counter()
    for it in items:
        for c in it['chips']:
            chips[c] += 1
    print('ingredient chips(main): %s' % ', '.join('%s %d' % (n, chips[n]) for n, _ in POPULAR_ING))


if __name__ == '__main__':
    main()
