#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""흰둥이 레시피 백과 — 협업 시트 `레시피웹_QA` 자동 점검 스크립트.

QA-01·02·03·05·06·07·09·10·20·21 의 수치를 데이터에서 전수 계산해 출력한다.
(라이브 화면의 360/390/412px 레이아웃·뒤로가기 복원 등은 Playwright 로 별도 검증)

사용법: python3 scripts/audit_recipes_qa.py
"""
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import build_recipes as B  # noqa: E402

RAW_MEAT_TOKENS = ['돼지', '소고기', '닭다리살', '삼겹살', '목살', '항정살', '대패',
                   '등심', '부채살', '차돌박이', '다짐육', '앞다리', '뒷다리',
                   '안심', '우둔살', '닭고기', '양고기']
RAW_FISH_TOKENS = ['생연어', '생오징어', '냉동새우', '냉동오징어', '대구살', '관자',
                   '전복', '조개살', '새우', '오징어', '연어', '고등어', '대구', '꽁치']
NOT_RAW_TOKENS = ['완제품', '익힌', '캔', '훈제', '햄', '소시지', '액', '젓', '어묵',
                  '분말', '삶은', '메추리알']
MICROWAVE_NEG = re.compile(r'직접 넣지 않는다|넣지 않는다|사용하지 않는다|돌리지 말고')


def is_raw_meat(name):
    return any(k in name for k in RAW_MEAT_TOKENS) and not any(e in name for e in NOT_RAW_TOKENS)


def is_raw_fish(name):
    return any(k in name for k in RAW_FISH_TOKENS) and not any(e in name for e in NOT_RAW_TOKENS)


def is_egg(name):
    return any(k in name for k in ('계란', '달걀')) and '삶은' not in name


def uses_microwave(it):
    if '전자레인지' in (it.get('method') or ''):
        return True
    for s in it.get('steps') or []:
        for cl in re.split(r'(?<=\.)\s+', s):
            if re.search(r'전자레인지(?!용)|700W|1000W', cl) and not MICROWAVE_NEG.search(cl):
                return True
    return False


def canon_text(s):
    s = re.sub(r'\s+', '', str(s or '').lower())
    s = s.replace('달걀', '계란').replace('닭고기', '닭').replace('팽이버섯', '팽이')
    return s


def canon_query(q):
    raw = str(q or '').lower().strip()
    if not raw:
        return '', []
    toks = []
    for t in raw.split():
        t = t.strip()
        if not t:
            continue
        if t == '파':
            t = '대파'
        t = t.replace('달걀', '계란').replace('닭고기', '닭').replace('팽이버섯', '팽이')
        toks.append(t)
    compact = ''.join(toks)
    return compact, toks


def make_search(idx_items):
    for x in idx_items:
        x['_blob'] = canon_text(x.get('title', '') + ' ' + x.get('cat', '') + ' ' + ' '.join(x.get('tags') or []))

    def search(q, cat='all', price='all', ing=''):
        compact, toks = canon_query(q)
        out = []
        for x in idx_items:
            if cat == 'video' and not x.get('hasVideo'):
                continue
            if cat not in ('all', 'video') and x.get('cat') != cat:
                continue
            if price != 'all':
                if x.get('kind') != 'recipe' or x.get('band') != price or x.get('nonServing'):
                    continue
            if ing and ing not in (x.get('ing') or []):
                continue
            if compact:
                hit = compact in x['_blob']
                if not hit and len(toks) > 1:
                    hit = all(t in x['_blob'] for t in toks)
                if not hit:
                    continue
            out.append(x)
        return out
    return search


def main():
    bundle = B.load_all()
    items = bundle['items']
    recipes = [x for x in items if x['kind'] == 'recipe']
    infos = [x for x in items if x['kind'] == 'info']
    idx = B.build_index_json(bundle)['items']

    print('== 기본 ==')
    print('전체 %d = 요리 %d + 정보 %d · 영상 %d' % (len(items), len(recipes), len(infos),
                                             sum(1 for x in items if x.get('has_video'))))
    print('slug 유일 %d/%d · db_id 유일 %d/%d · 제목 유일 %d/%d' % (
        len(set(x['slug'] for x in items)), len(items),
        len(set(x.get('db_id') for x in items if x.get('db_id'))), sum(1 for x in items if x.get('db_id')),
        len(set(x['title'] for x in items)), len(items)))

    print('\n== QA-01 수치·기준 ==')
    for k, unit in (('cost_krw', '원'), ('kcal', 'kcal'), ('protein_g', 'g'), ('time_min', '분')):
        missing = [x['db_id'] for x in recipes if x.get(k) is None]
        zero = [x['db_id'] for x in recipes if x.get(k) == 0]
        print('  %-10s 값 있음 %d/%d · 누락 %d %s · 0값 %d' % (
            k, len(recipes) - len(missing), len(recipes), len(missing), missing[:5], len(zero)))
    print('  정보글 %d: %s' % (len(infos), [x['slug'] for x in infos]))

    print('\n== QA-02 가격·용량 기준 ==')
    non_serv = [x for x in recipes if not B.is_one_serving(x)]
    for x in non_serv:
        print('  비(非)1인분: %s %s · %s · cost=%s kcal=%s protein=%s · batch=%s/%s/%s' % (
            x.get('db_id'), x['slug'], x.get('nutrition_basis'), x.get('cost_krw'),
            x.get('kcal'), x.get('protein_g'), x.get('batch_cost_krw'),
            x.get('batch_kcal'), x.get('batch_protein_g')))
    for key, label in B.BANDS:
        all_n = sum(1 for x in recipes if B.band_of(x.get('cost_krw')) == key)
        excl_n = sum(1 for x in recipes if B.is_one_serving(x) and B.band_of(x.get('cost_krw')) == key)
        print('  금액 %s: 전체 %d → 1인분 기준만 %d' % (label, all_n, excl_n))

    print('\n== QA-03 조리 안전 전수 스캔 ==')
    cats = collections.Counter()
    abstract = []
    missing = collections.defaultdict(list)
    for x in recipes:
        ing = [i['name'] for i in x['ingredients']]
        saf = ' '.join(x.get('safety') or [])
        steps = ' '.join(x.get('steps') or [])
        meat = any(is_raw_meat(n) for n in ing)
        fish = any(is_raw_fish(n) for n in ing)
        egg = any(is_egg(n) for n in ing)
        mw = uses_microwave(x)
        for flag, key in ((meat, '육류'), (fish, '생선·어패류'), (egg, '달걀'), (mw, '전자레인지')):
            if flag:
                cats[key] += 1
        if '공통 안전 규칙 적용' in saf:
            abstract.append(x['db_id'])
        if meat and not any(k in saf for k in ('75℃', '75도', '생육', '완전히 익')):
            missing['육류'].append(x['db_id'])
        if fish and not any(k in saf for k in ('85℃', '85도', '어패류', '완전히 익', '충분히 익')):
            missing['생선·어패류'].append(x['db_id'])
        if egg and not any(k in saf for k in ('달걀', '계란', '노른자', '흰자', '완숙', '메추리알')):
            missing['달걀'].append(x['db_id'])
        if mw and not any(k in saf for k in ('전자레인지', '내열', '700W', '1000W', '용기', '증기', '랩', '구멍')):
            missing['전자레인지'].append(x['db_id'])
    print('  유형별 대상: %s' % dict(cats))
    print('  추상 문구(`공통 안전 규칙 적용`) %d건: %s%s' % (
        len(abstract), ', '.join(abstract[:10]), ' …' if len(abstract) > 10 else ''))
    for k in ('육류', '생선·어패류', '달걀', '전자레인지'):
        v = missing[k]
        print('  %s 익힘/안전 문구 누락: %d건%s' % (k, len(v), (' — ' + ', '.join(v[:10])) if v else ''))
    print('  ※ 자동 점검은 문구 존재 여부 기준 · 전 551편 수동 검수 및 실제 조리 검증은 별도(추가 검증 필요)')

    print('\n== QA-05 검색 정규화 ==')
    search = make_search(idx)
    for q in ('계란', '달걀', '닭고기', '닭', '닭가슴살', '팽이', '팽이버섯', '대파', '파', '파프리카',
              '고등어', '연어', '양파', '없는메뉴xyz'):
        r = search(q)
        print('  %-8s %3d건 (영상 %d)' % (q, len(r), sum(1 for x in r if x.get('hasVideo'))))
    print('  계란==달걀: %s' % (len(search('계란')) == len(search('달걀'))))
    print('  닭고기==닭: %s' % (len(search('닭고기')) == len(search('닭'))))
    print('  파 결과에 파프리카만 있는 항목 수: %d' % sum(
        1 for x in search('파') if '파프리카' in x['_blob'] and '대파' not in x['_blob']))

    print('\n== QA-06 조리 시간 ==')
    mismatch = []
    for x in recipes:
        m = re.search(r'(\d+)\s*분', x['title'])
        tm = x.get('time_min')
        if m and tm is not None and int(m.group(1)) != int(tm):
            mismatch.append((x.get('db_id'), x['title'], int(m.group(1)), int(tm)))
    print('  제목-카드 시간 불일치 %d건: %s' % (len(mismatch), mismatch))

    print('\n== QA-07 카운트 ==')
    for q in ('고등어', ''):
        r = search(q)
        print('  q=%r: %d건 (요리 %d · 정보 %d · 영상 %d)' % (
            q, len(r), sum(1 for x in r if x['kind'] == 'recipe'),
            sum(1 for x in r if x['kind'] == 'info'), sum(1 for x in r if x.get('hasVideo'))))
    r = search('고등어', price='p1')
    print('  고등어+~2,000원: %d건 (영상 %d)' % (len(r), sum(1 for x in r if x.get('hasVideo'))))
    r = search('', cat='먹거리 정보')
    print('  먹거리 정보 탭: %d건 (요리 %d · 정보 %d · 영상 %d)' % (
        len(r), sum(1 for x in r if x['kind'] == 'recipe'), sum(1 for x in r if x['kind'] == 'info'),
        sum(1 for x in r if x.get('hasVideo'))))

    print('\n== QA-09 조리문 자동 문구 ==')
    prep_items = []
    prep_clauses = 0
    generic_oil = 0
    generic_water = 0
    for x in recipes:
        st = x.get('steps') or []
        if any('가공품 표시 확인' in s for s in st):
            prep_items.append(x['db_id'])
        prep_clauses += sum(s.count('가공품 표시 확인') for s in st)
        generic_oil += sum(s.count('계량한 기름') for s in st)
        generic_water += sum(s.count('분량의 물') + s.count('계량한 물') for s in st)
    print('  `가공품 표시 확인` 남은 항목 %d · 문구 %d건%s' % (
        len(prep_items), prep_clauses, (' — ' + ', '.join(prep_items[:10])) if prep_items else ''))
    print('  `계량한 기름` 남은 문구 %d · `분량의 물/계량한 물` 남은 문구 %d' % (generic_oil, generic_water))

    print('\n== QA-10 계량 표기 ==')
    frac_items = []
    frac_amounts = 0
    frac_steps = 0
    for x in recipes:
        hit = False
        for i in x['ingredients']:
            if '/8' in (i.get('amount') or ''):
                frac_amounts += 1
                hit = True
        for s in x.get('steps') or []:
            if '/8' in s:
                frac_steps += 1
        if hit:
            frac_items.append(x['db_id'])
    print('  ／8 분수 남은 재료 항목 %d건 · 항목 %d편 · 단계문 %d건%s' % (
        frac_amounts, len(frac_items), frac_steps,
        (' — ' + ', '.join(frac_items[:10])) if frac_items else ''))
    no_metric = 0
    total_ing = 0
    for x in recipes:
        for i in x['ingredients']:
            total_ing += 1
            if not re.search(r'\d\s*(g|mL|ml|L)\b', i.get('amount') or ''):
                no_metric += 1
    print('  재료 항목 %d개 중 괄호 g/mL 중량 표기 없는 항목(개·공기 등) %d개' % (total_ing, no_metric))
    rem78 = sum(1 for x in recipes for i in x['ingredients'] if '7/8' in (i.get('amount') or ''))
    print('  7/8 분수 남은 재료 항목: %d건' % rem78)

    print('\n== QA-20/21 회귀 숫자 ==')
    print('  slug 중복 %d · 제목 중복 %d · db_id 중복 %d' % (
        len(items) - len(set(x['slug'] for x in items)),
        len(items) - len(set(x['title'] for x in items)),
        len([x for x in items if x.get('db_id')]) - len(set(x.get('db_id') for x in items if x.get('db_id')))))
    print('  인덱스 항목 %d · 영상 탭 %d' % (len(idx), sum(1 for x in idx if x.get('hasVideo'))))


    print('\n== QA-01 목록 인덱스 ↔ 상세 값 일치 (전수) ==')
    detail_bad = []
    idx_by_slug = {x['slug']: x for x in idx}
    RECIPES_DIR = os.path.join(REPO, 'recipes')
    for x in recipes:
        ix = idx_by_slug[x['slug']]
        if ix.get('price') != int(x['cost_krw']) or ix.get('kcal') != x.get('kcal') or ix.get('protein') != x.get('protein_g'):
            detail_bad.append(x['slug'] + ':index')
            continue
        html_p = os.path.join(RECIPES_DIR, x['slug'], 'index.html')
        with open(html_p, encoding='utf-8') as f:
            h = f.read()
        if B.esc(x['cost_label']) not in h or B.esc(x['time_detail']) not in h:
            detail_bad.append(x['slug'] + ':detail')
        if ('%s kcal' % B.num_text(x['kcal'])) not in h or ('%s g' % B.num_text(x['protein_g'])) not in h:
            detail_bad.append(x['slug'] + ':detail-num')
    print('  551편 인덱스·상세 수치 일치: %s (불일치 %d %s)' % (not detail_bad, len(detail_bad), detail_bad[:5]))
    info_bad = []
    for x in infos:
        with open(os.path.join(RECIPES_DIR, x['slug'], 'index.html'), encoding='utf-8') as f:
            h = f.read()
        if '가격·영양·조리시간' not in h or '해당 없음' not in h:
            info_bad.append(x['slug'])
    print('  정보글 2편 해당 없음 표시: %s %s' % (not info_bad, info_bad))
    # QA-02 1배치 환산 일관성
    hd02 = [x for x in recipes if x.get('db_id') == 'HD02'][0]
    print('  HD02 1큰술 %s원×13=%s원 · %s kcal×13=%s · %s g×13=%s' % (
        hd02['cost_krw'], hd02.get('batch_cost_krw'), hd02['kcal'], hd02.get('batch_kcal'),
        hd02['protein_g'], hd02.get('batch_protein_g')))
    # QA-15 정적 HTML 플레이스홀더
    ph_bad = 0
    for x in items:
        with open(os.path.join(RECIPES_DIR, x['slug'], 'index.html'), encoding='utf-8') as f:
            h = f.read()
        if 'id="likeCount" aria-busy="true">–<' not in h or '<span id="commentCount">–</span>' not in h:
            ph_bad += 1
    print('\n== QA-15 정적 HTML 로딩 플레이스홀더 ==')
    print('  likeCount/commentCount 가 – 로 시작하는 상세: %d/%d (예외 %d)' % (len(items) - ph_bad, len(items), ph_bad))

if __name__ == '__main__':
    main()
