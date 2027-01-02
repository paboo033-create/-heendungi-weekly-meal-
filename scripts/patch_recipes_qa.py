#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""흰둥이 레시피 백과 — QA P0·P1 데이터 보정 패치 (v2.9.6).

협업 시트 `레시피웹_QA` 의 QA-01·02·03·06·09·10 중 **데이터 파일**에 속한
수정만 이 스크립트가 한 번에, 여러 번 실행해도 같은 결과로 적용한다.

  1) QA-02  HD02(만능 간장소스) 1큰술 기준 ↔ 1배치(13큰술) 전체 구분 필드
  2) QA-03  `공통 안전 규칙 적용` 추상 문구(라이브 83건)를 재료·조리법에 맞는
            구체 문구로 교체 (생육 75℃ · 어패류 85℃ · 달걀 완숙 · 전자레인지 내열/증기)
  3) QA-09  조리 첫 단계의 `<재료> — 가공품 표시 확인, 채소·버섯은 깨끗이 세척…`
            자동 문구를 재료 성격별 문장으로 분리 교정하고,
            `계량한 기름`·`분량의 물` 같은 뭉뚱그린 표현에 실제 재료명·계량을 채운다.
  4) QA-10  `7/8토막`·`1/8개` 같은 8분수 계량을 자연스러운 어림 수치로 바꾸고
            괄호 안 원본 g/mL 는 그대로 둔다. (단계 문장 안의 표기도 함께 교체)

사용법
    python3 scripts/patch_recipes_qa.py --dry-run   # 변경 예정 건수만 출력
    python3 scripts/patch_recipes_qa.py             # 적용
"""
import argparse
import copy
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
FEATURED_PATH = os.path.join(REPO, 'data', 'recipes_featured.json')
CATALOG_PATH = os.path.join(REPO, 'data', 'recipes_catalog.json')

# ---------------------------------------------------------------------------
# 공통 분류 (audit 스크립트와 같은 기준)
# ---------------------------------------------------------------------------
RAW_MEAT_TOKENS = ['돼지', '소고기', '닭다리살', '삼겹살', '목살', '항정살', '대패',
                   '등심', '부채살', '차돌박이', '다짐육', '앞다리', '뒷다리',
                   '안심', '우둔살', '닭고기', '양고기']
RAW_FISH_TOKENS = ['생연어', '생오징어', '냉동새우', '냉동오징어', '대구살', '관자',
                   '전복', '조개살', '새우', '오징어', '연어', '고등어', '대구', '꽁치']
NOT_RAW_TOKENS = ['완제품', '익힌', '캔', '훈제', '햄', '소시지', '액', '젓', '어묵',
                  '분말', '삶은', '메추리알']


def is_raw_meat(name):
    return any(k in name for k in RAW_MEAT_TOKENS) and not any(e in name for e in NOT_RAW_TOKENS)


def is_raw_fish(name):
    return any(k in name for k in RAW_FISH_TOKENS) and not any(e in name for e in NOT_RAW_TOKENS)


def is_egg(name):
    return any(k in name for k in ('계란', '달걀')) and '삶은' not in name


MICROWAVE_NEG = re.compile(r'직접 넣지 않는다|넣지 않는다|사용하지 않는다|돌리지 말고')


def uses_microwave(it):
    if '전자레인지' in (it.get('method') or ''):
        return True
    for s in it.get('steps') or []:
        for cl in re.split(r'(?<=\.)\s+', s):
            if re.search(r'전자레인지(?!용)|700W|1000W', cl) and not MICROWAVE_NEG.search(cl):
                return True
    return False


# ---------------------------------------------------------------------------
# QA-02  HD02 1배치(13큰술) 환산 필드
# ---------------------------------------------------------------------------
def patch_hd02(doc):
    n = 0
    for it in doc['items']:
        if it.get('db_id') != 'HD02':
            continue
        # 1큰술 56원 · 14kcal · 단백질 0.2g × 13큰술(4·4·2·2·1 비율 합계) = 1배치 환산
        batch = {
            'batch_label': '1배치(13큰술)',
            'batch_servings': 13,
            'batch_cost_krw': int(it['cost_krw']) * 13,
            'batch_kcal': round(float(it['kcal']) * 13, 1),
            'batch_protein_g': round(float(it['protein_g']) * 13, 1),
            'batch_note': '1큰술 기준값에 4·4·2·2·1 비율 합계 13큰술을 곱해 환산한 추정치',
        }
        if batch['batch_kcal'] == int(batch['batch_kcal']):
            batch['batch_kcal'] = int(batch['batch_kcal'])
        for k, v in batch.items():
            if it.get(k) != v:
                it[k] = v
                n += 1
        cost_chip = '약 %s원 (1큰술 기준)' % '{:,}'.format(int(it['cost_krw']))
        if it.get('cost_chip') != cost_chip:
            it['cost_chip'] = cost_chip
            n += 1
        note = it.get('ingredient_note') or ''
        if '밥숟가락·종이컵은 어림값' not in note:
            if note and not note.endswith('.'):
                note += '.'
            note += ' 괄호 안 g/mL가 기준이고, 밥숟가락·종이컵은 어림값이에요.'
            it['ingredient_note'] = note
            n += 1
    return n


# ---------------------------------------------------------------------------
# QA-09  조리 첫 단계 자동 문구 교정 + 기름·물 표현 구체화
# ---------------------------------------------------------------------------
PREP_PHRASES = {
    # 신선 채소·버섯·콩
    '파프리카': '깨끗이 세척해 한입 크기로 손질',
    '시금치': '깨끗이 세척해 한입 크기로 손질',
    '부추': '깨끗이 세척해 한입 크기로 손질',
    '청경채': '깨끗이 세척해 한입 크기로 손질',
    '애호박': '깨끗이 세척해 한입 크기로 손질',
    '표고버섯': '깨끗이 세척해 한입 크기로 손질',
    '배추': '깨끗이 세척해 한입 크기로 손질',
    '양송이버섯': '깨끗이 세척해 한입 크기로 손질',
    '완두콩': '깨끗이 씻어 준비',
    '새송이버섯': '깨끗이 세척해 한입 크기로 손질',
    '토마토': '깨끗이 세척해 한입 크기로 손질',
    '숙주': '깨끗이 세척해 한입 크기로 손질',
    '피망': '깨끗이 세척해 한입 크기로 손질',
    '가지': '깨끗이 세척해 한입 크기로 손질',
    '양파': '껍질을 벗기고 깨끗이 씻어 한입 크기로 손질',
    '콩나물': '깨끗이 씻어 물기를 뺀다',
    '알배추': '깨끗이 세척해 한입 크기로 손질',
    '팽이버섯': '밑동을 자르고 가볍게 씻어 준비',
    '비트': '깨끗이 세척해 한입 크기로 손질',
    '양배추': '깨끗이 세척해 한입 크기로 손질',
    '대파': '깨끗이 씻어 먹기 좋게 자르기',
    '냉동혼합채소': '냉장 해동 후 물기를 뺀다',
    '느타리버섯': '밑동을 정리하고 깨끗이 씻어 한입 크기로 찢기',
    # 두부
    '두부': '물기를 살짝 빼고 한입 크기로 썰기',
    '순두부': '물기를 살짝 빼고 숟가락으로 떠낼 준비',
    '연두부': '물기를 살짝 빼고 먹기 좋은 크기로 준비',
    # 절임·해조·가공
    '김치': '먹기 좋은 크기로 썰기',
    '김치볶음완제품': '제품 포장의 원재료·가열 표시 확인',
    '미역불린것': '깨끗이 헹궈 물기를 빼기',
    '닭가슴살완제품': '제품 포장의 원재료·가열 표시 확인',
    '어묵': '제품 포장의 원재료·가열 표시 확인',
    '햄슬라이스': '제품 포장의 원재료·가열 표시 확인',
    '소시지': '제품 포장의 원재료·가열 표시 확인',
    '냉동만두': '제품 포장의 원재료·가열 표시 확인',
    '즉석미트볼': '제품 포장의 원재료·가열 표시 확인',
    '훈제오리': '제품 포장의 원재료·보관 표시 확인',
    '체다치즈': '먹기 좋은 크기로 썰거나 그대로 사용',
    '모짜렐라': '먹기 좋은 크기로 썰거나 그대로 사용',
    '크림치즈': '그대로 사용',
    '견과류': '거칠게 부수기',
    '땅콩버터': '그대로 사용',
    '조미김': '먹기 좋은 크기로 자르거나 그대로 사용',
    '크래커': '먹기 좋은 크기로 부수기',
    '카카오닙스': '그대로 사용',
    '콘샐러드': '물기를 빼고 준비',
    '떡국떡': '흐르는 물에 가볍게 헹궈 물기를 빼기',
    '식빵': '제품 포장의 원재료 표시 확인',
}
PREP_RE = re.compile(r'(\s*)([^.—]+?) — 가공품 표시 확인, 채소·버섯은 깨끗이 세척해 한입 크기로 손질\.')


def patch_prep_steps(items):
    changed_steps = 0
    changed_items = set()
    unknown = set()
    for it in items:
        if it.get('kind') == 'info':
            continue
        new_steps = []
        for s in it.get('steps') or []:
            def repl(m):
                nonlocal changed_steps
                lead = m.group(1)
                names = [n.strip() for n in m.group(2).split(',') if n.strip()]
                parts = []
                for n in names:
                    ph = PREP_PHRASES.get(n)
                    if not ph:
                        unknown.add(n)
                        ph = '깨끗이 씻어 먹기 좋게 손질'
                    parts.append('%s — %s.' % (n, ph))
                changed_steps += 1
                changed_items.add(it.get('db_id'))
                return lead + ' '.join(parts)
            new_s = PREP_RE.sub(repl, s)
            new_steps.append(new_s)
        it['steps'] = new_steps
    return changed_steps, len(changed_items), sorted(unknown)


def _oil_for(it):
    ings = it.get('ingredients') or []
    by = {i['name']: i['amount'] for i in ings}
    for name in ('식용유', '올리브유', '버터', '카놀라유', '포도씨유', '현미유', '들기름', '참기름'):
        if name in by:
            return name, by[name]
    return None, None


def _water_amount(it):
    for i in it.get('ingredients') or []:
        if i.get('name') == '물':
            return i.get('amount')
    return None


def patch_generic_steps(items):
    n = 0
    issues = []
    for it in items:
        if it.get('kind') == 'info':
            continue
        steps = it.get('steps') or []
        has_oil_phrase = any(('계량한 기름' in s) or ('기름을 두른 팬에' in s) for s in steps)
        has_water_phrase = any(('분량의 물' in s) or ('계량한 물' in s) for s in steps)
        oil_name, oil_amt = _oil_for(it) if has_oil_phrase else (None, None)
        water_amt = _water_amount(it) if has_water_phrase else None
        if has_oil_phrase and not oil_name:
            issues.append('%s: 기름 재료 없음' % it.get('db_id'))
        if has_water_phrase and not water_amt:
            issues.append('%s: 물 재료 없음' % it.get('db_id'))
        new_steps = []
        for s in steps:
            ns = s
            if oil_name:
                oil_txt = '%s %s' % (oil_name, oil_amt)
                for old in ('계량한 기름을 두른 팬에서 중불로 조리한다.',
                            '계량한 기름을 두른 냄비에서 중불로 조리한다.'):
                    if old in ns:
                        ns = ns.replace(old, old.replace('계량한 기름', oil_txt))
                if '기름을 두른 팬에' in ns:
                    ns = ns.replace('기름을 두른 팬에', '%s을 두른 팬에' % oil_txt)
            if water_amt:
                if '분량의 물' in ns:
                    ns = ns.replace('분량의 물', '물 %s' % water_amt)
                if '계량한 물' in ns:
                    ns = ns.replace('계량한 물', '물 %s' % water_amt)
            if ns != s:
                n += 1
            new_steps.append(ns)
        it['steps'] = new_steps
    return n, issues


# ---------------------------------------------------------------------------
# QA-10  8분수 계량 → 자연스러운 어림 수치 (g/mL 원본 유지)
# ---------------------------------------------------------------------------
EIGHTH_RE = re.compile(
    r'(?:(?P<whole>\d+)\s*(?:과|와)\s*)?(?P<num>[1-7])/8\s*'
    r'(?P<unit>개|모|봉|캔|팩|토막|줌|장|마리|통|공기|줄|컵|조각|쪽|알)'
)


def _friendly_qty(whole, num):
    q = whole + num / 8.0
    n = int(q)
    r = round(q - n, 3)
    if r == 0.125:
        if n == 0:
            return None  # 1/8 은 그대로 둔다(정확한 표준 분수 · g/mL 병기 유지)
        return str(n)  # 1과 1/8 → 약 1, 2와 1/8 → 약 2 (g/mL 원본 유지)
    if r == 0.375:
        frac = '1/3'
    elif r == 0.625:
        frac = '2/3'
    elif r == 0.875:
        return str(n + 1)
    else:
        return None
    if n == 0:
        return frac
    # 숫자 읽기 과/와: 일·삼·육·칠·팔·십 → 과, 이·사·오·구 → 와
    last = str(n)[-1]
    joiner = '과' if last in ('1', '3', '6', '7', '8', '0') else '와'
    return '%d%s %s' % (n, joiner, frac)


def humanize_eighths(text):
    if '/8' not in text:
        return text
    def repl(m):
        whole = int(m.group('whole')) if m.group('whole') else 0
        num = int(m.group('num'))
        fq = _friendly_qty(whole, num)
        if fq is None:
            return m.group(0)
        return '%s%s' % (fq, m.group('unit'))
    out = EIGHTH_RE.sub(repl, text)
    return out


def patch_fractions(items):
    n_amount = 0
    n_step_amt = 0
    changed_items = set()
    for it in items:
        if it.get('kind') == 'info':
            continue
        repl_pairs = []
        for ing in it.get('ingredients') or []:
            old = ing.get('amount') or ''
            new = humanize_eighths(old)
            if new != old:
                repl_pairs.append((old, new))
                ing['amount'] = new
                n_amount += 1
                changed_items.add(it.get('db_id'))
        if repl_pairs:
            new_steps = []
            for s in it.get('steps') or []:
                ns = s
                for old, new in repl_pairs:
                    if old and old in ns:
                        ns = ns.replace(old, new)
                        n_step_amt += 1
                new_steps.append(ns)
            it['steps'] = new_steps
    return n_amount, n_step_amt, len(changed_items)


# ---------------------------------------------------------------------------
# QA-03  `공통 안전 규칙 적용` 추상 문구 구체화
# ---------------------------------------------------------------------------
ABSTRACT = '공통 안전 규칙 적용. 시간보다 익음 상태 우선. 도시락 냉장/보냉.'


def build_specific_safety(it):
    ing = [i['name'] for i in it.get('ingredients') or []]
    parts = ['모든 조리는 실제로 충분히 익었는지 확인하고 시간은 참고.',
             '손·채소를 씻고 칼·도마·집게 등 생재료와 조리 완료 식품의 도구를 구분해 교차오염을 막는다.']
    if any(is_raw_meat(n) for n in ing):
        parts.append('생육은 중심 75℃에서 1분 이상 완전히 익힌다. 젓가락으로 눌러 핏물이 나오지 않는지 확인한다.')
    if any(is_raw_fish(n) for n in ing):
        parts.append('가열용 어패류는 중심 85℃에서 1분 이상 완전히 익힌다.')
        if any(('냉동' in n) for n in ing):
            parts.append('냉동재료는 냉장 해동 후 사용하고 해동수는 버린다.')
    if any(is_egg(n) for n in ing):
        parts.append('달걀은 흰자와 노른자가 모두 굳을 때까지 익힌다.')
    if uses_microwave(it):
        parts.append('전자레인지용 내열 용기에 여유 있게 담고 통기 덮개를 덮는다. 밀봉하지 말고 30초~1분씩 나눠 저어 익음 상태를 확인하며, 뜨거운 용기·증기 화상에 주의한다.')
    parts.append('도시락으로 싸면 충분히 식혀 냉장·보냉한다.')
    return ' '.join(parts)


def patch_abstract_safety(items):
    items_n = 0
    for it in items:
        if it.get('kind') == 'info':
            continue
        saf = it.get('safety') or []
        changed = False
        new_saf = []
        for s in saf:
            if s == ABSTRACT:
                new_saf.append(build_specific_safety(it))
                changed = True
            else:
                new_saf.append(s)
        if changed:
            it['safety'] = new_saf
            items_n += 1
    return items_n


# ---------------------------------------------------------------------------
def load(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def save(path, obj, pretty):
    with open(path, 'w', encoding='utf-8') as f:
        if pretty:
            json.dump(obj, f, ensure_ascii=False, indent=1)
            f.write('\n')
        else:
            json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()

    featured = load(FEATURED_PATH)
    catalog = load(CATALOG_PATH)
    f_items = featured['items']
    c_items = catalog['items']

    changes = {}

    # 1) HD02
    n_hd02 = patch_hd02(featured)
    changes['HD02 배치 필드'] = n_hd02

    # 2) featured/catalog 양쪽의 조리문과 계량 (중복 18건 포함해 모두 같은 규칙 적용)
    ps_f = patch_prep_steps(f_items)
    ps_c = patch_prep_steps(c_items)
    changes['QA-09 가공품 문구 교정(step/항목)'] = (ps_f[0] + ps_c[0], ps_f[1] + ps_c[1], ps_f[2] + ps_c[2])
    gs_f = patch_generic_steps(f_items)
    gs_c = patch_generic_steps(c_items)
    changes['QA-09 기름·물 구체화(step)'] = (gs_f[0] + gs_c[0], gs_f[1] + gs_c[1])

    fr_f = patch_fractions(f_items)
    fr_c = patch_fractions(c_items)
    changes['QA-10 8분수 계량(amount/step/항목)'] = (
        fr_f[0] + fr_c[0], fr_f[1] + fr_c[1], fr_f[2], fr_c[2])

    n_safety = patch_abstract_safety(c_items)
    changes['QA-03 공통 안전 문구 교체(항목)'] = n_safety

    print('변경 예정:')
    for k, v in changes.items():
        print('  - %s: %r' % (k, v))

    if args.dry_run:
        return

    save(FEATURED_PATH, featured, True)
    save(CATALOG_PATH, catalog, False)
    print('적용 완료: %s, %s' % (FEATURED_PATH, CATALOG_PATH))


if __name__ == '__main__':
    main()
