#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""흰둥이 초간단 식단 v2.7.0 — 레시피 200선 + 전체 SKU 단가표(추정 참고가) 생성 스크립트.

입력
  - data/recipes_core.json  (기존 핵심 21선 — 그대로 보존)
  - data/skus.json          (기존 실측 12종 — 가격·수량 그대로 보존, 표시용 메타만 추가)
  - ../../downloads/흰둥이_초간단_레시피_통합700선_DB_v5_요린이계량.json (원천 700선)

출력
  - data/recipes_core.json  (200선 = 기존 21 + 신규 179)
  - data/skus.json          (12 실측 + 139 추정 참고가 = 151 SKU)
  - scripts/v270_build_report.json (검증용 통계)

원칙
  1) 기존 21선 레시피·ID·need·영양 값은 손대지 않는다.
  2) 기존 12종 실측 SKU 의 가격·packSize·단가는 손대지 않는다.
  3) 새 SKU 는 모두 priceBasis="estimated_ref" 로 정직하게 표시한다 (가짜 쿠팡 URL 없음).
  4) 신규 179선은 'DB700 153개 식재료 최대 커버'를 1순위로 탐욕 선택한 뒤,
     주재료·식사 슬롯(아침·점심·저녁)·계란 없는 레시피 비중을 균형 있게 채운다.
"""
import json
import os
import collections
import math

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
WS = os.path.dirname(os.path.dirname(REPO))
DB_PATH = os.path.join(WS, 'downloads', '흰둥이_초간단_레시피_통합700선_DB_v5_요린이계량.json')
RECIPES_PATH = os.path.join(REPO, 'data', 'recipes_core.json')
SKUS_PATH = os.path.join(REPO, 'data', 'skus.json')
REPORT_PATH = os.path.join(HERE, 'v270_build_report.json')

# ---------------------------------------------------------------------------
# 1) DB700 식재료 이름 → SKU 키 · 카테고리 · (선택) 환산 규칙
# ---------------------------------------------------------------------------
# 기존 실측 12키와 이어지는 식재료 13개 (순두부·연두부는 같은 두부 SKU)
EXISTING_MAP = {
    '밥': 'rice',
    '계란': 'eggs',
    '양파': 'onion',
    '양배추': 'cabbage',
    '팽이버섯': 'enoki',
    '참치캔': 'tuna',
    '조미김': 'seaweed',
    '식빵': 'bread',
    '런천미트': 'spam',
    '오트밀': 'oats',
    '간장': 'soysauce',
    '순두부': 'tofu',
    '연두부': 'tofu',
}

# 구매 대상이 아닌 재료(수돗물) — need 에서 제외
NON_PURCHASED = {'물'}

# 신규 139개 SKU: (식재료 이름, 키, 카테고리)
# 카테고리: meat 육류 / seafood 생선·해산물 / tofu_bean 두부·콩 / egg_dairy 계란·유제품
#           veg 채소·버섯 / grain 밥·면·빵 / fruit_nut 과일·견과 / processed 가공·간편식 / sauce 양념·소스
NEW_SKUS = [
    # 두부·콩
    ('두부', 'tofu_firm', 'tofu_bean'),
    ('콩나물', 'bean_sprout', 'veg'),
    ('병아리콩캔', 'chickpea_can', 'tofu_bean'),
    ('흰강낭콩캔', 'white_bean_can', 'tofu_bean'),
    ('완두콩', 'pea', 'tofu_bean'),
    # 육류
    ('닭가슴살완제품', 'chicken_breast_ready', 'meat'),
    ('닭다리살', 'chicken_thigh', 'meat'),
    ('닭가슴살캔', 'chicken_can', 'meat'),
    ('돼지다짐육', 'pork_mince', 'meat'),
    ('돼지앞다리얇은살', 'pork_shoulder', 'meat'),
    ('소고기얇은살', 'beef_thin', 'meat'),
    ('훈제오리', 'smoked_duck', 'meat'),
    # 생선·해산물
    ('고추참치', 'tuna_spicy', 'seafood'),
    ('고등어캔', 'mackerel_can', 'seafood'),
    ('생연어', 'raw_salmon', 'seafood'),
    ('대구살', 'cod', 'seafood'),
    ('냉동새우', 'shrimp', 'seafood'),
    ('냉동오징어', 'squid', 'seafood'),
    ('연어캔', 'salmon_can', 'seafood'),
    ('꽁치캔', 'saury_can', 'seafood'),
    ('새우젓', 'shrimp_salt', 'seafood'),
    ('참치액', 'tuna_sauce', 'seafood'),
    ('미역불린것', 'seaweed_wet', 'seafood'),
    ('김밥김', 'gimbap_kim', 'seafood'),
    # 공산품(햄·어묵·만두 등)
    ('소시지', 'sausage', 'processed'),
    ('햄슬라이스', 'ham_slice', 'processed'),
    ('어묵', 'fishcake', 'processed'),
    ('즉석미트볼', 'meatball', 'processed'),
    ('냉동만두', 'dumpling', 'processed'),
    ('김치볶음완제품', 'kimchi_stirfry', 'processed'),
    ('옥수수캔', 'corn_can', 'processed'),
    ('단무지', 'danmuji', 'processed'),
    ('오이지', 'pickled_cucumber', 'processed'),
    ('콘샐러드', 'corn_salad', 'processed'),
    ('슬라이스피클', 'pickle', 'processed'),
    # 계란·유제품
    ('삶은계란', 'boiled_egg', 'egg_dairy'),
    ('삶은메추리알', 'quail_egg', 'egg_dairy'),
    ('우유', 'milk', 'egg_dairy'),
    ('버터', 'butter', 'egg_dairy'),
    ('모짜렐라', 'mozzarella', 'egg_dairy'),
    ('체다치즈', 'cheddar', 'egg_dairy'),
    ('크림치즈', 'cream_cheese', 'egg_dairy'),
    ('플레인요거트', 'plain_yogurt', 'egg_dairy'),
    ('그릭요거트', 'greek_yogurt', 'egg_dairy'),
    ('스프용크림', 'cream', 'egg_dairy'),
    # 채소·버섯
    ('김치', 'kimchi', 'veg'),
    ('대파', 'green_onion', 'veg'),
    ('콩나물아님', None, None),  # placeholder 자리 (아래에서 제거)
    ('오이', 'cucumber', 'veg'),
    ('애호박', 'zucchini', 'veg'),
    ('토마토', 'tomato', 'veg'),
    ('감자', 'potato', 'veg'),
    ('깻잎', 'perilla_leaf', 'veg'),
    ('당근', 'carrot', 'veg'),
    ('다진마늘', 'garlic_minced', 'veg'),
    ('시금치', 'spinach', 'veg'),
    ('청경채', 'bokchoy', 'veg'),
    ('숙주', 'mung_bean_sprout', 'veg'),
    ('브로콜리', 'broccoli', 'veg'),
    ('콜리플라워', 'cauliflower', 'veg'),
    ('파프리카', 'paprika', 'veg'),
    ('피망', 'bell_pepper', 'veg'),
    ('가지', 'eggplant', 'veg'),
    ('새송이버섯', 'king_oyster', 'veg'),
    ('느타리버섯', 'oyster_mushroom', 'veg'),
    ('표고버섯', 'shiitake', 'veg'),
    ('양송이버섯', 'button_mushroom', 'veg'),
    ('부추', 'chive', 'veg'),
    ('무', 'radish', 'veg'),
    ('배추', 'napa_cabbage', 'veg'),
    ('알배추', 'small_cabbage', 'veg'),
    ('상추', 'lettuce', 'veg'),
    ('양상추', 'iceberg_lettuce', 'veg'),
    ('비트', 'beet', 'veg'),
    ('고구마', 'sweet_potato', 'veg'),
    ('냉동단호박', 'frozen_pumpkin', 'veg'),
    ('냉동혼합채소', 'frozen_veg_mix', 'veg'),
    # 밥·면·빵
    ('잡곡밥', 'multigrain_rice', 'grain'),
    ('누룽지', 'scorched_rice', 'grain'),
    ('우동면', 'udon', 'grain'),
    ('소면', 'somyeon', 'grain'),
    ('떡국떡', 'rice_cake', 'grain'),
    ('라면사리', 'ramen_noodle', 'grain'),
    ('빨리삶는파스타', 'quick_pasta', 'grain'),
    ('메밀면', 'buckwheat_noodle', 'grain'),
    ('즉석당면', 'glass_noodle', 'grain'),
    ('쌀국수면', 'rice_noodle', 'grain'),
    ('또띠아', 'tortilla', 'grain'),
    ('라이스페이퍼', 'rice_paper', 'grain'),
    ('모닝빵', 'morning_bread', 'grain'),
    ('크래커', 'cracker', 'grain'),
    ('부침가루', 'pancake_mix', 'grain'),
    # 과일·견과
    ('사과', 'apple', 'fruit_nut'),
    ('바나나', 'banana', 'fruit_nut'),
    ('블루베리', 'blueberry', 'fruit_nut'),
    ('딸기', 'strawberry', 'fruit_nut'),
    ('귤', 'tangerine', 'fruit_nut'),
    ('배', 'pear', 'fruit_nut'),
    ('키위', 'kiwi', 'fruit_nut'),
    ('포도', 'grape', 'fruit_nut'),
    ('복숭아통조림', 'peach_can', 'fruit_nut'),
    ('건포도', 'raisin', 'fruit_nut'),
    ('견과류', 'nuts', 'fruit_nut'),
    ('땅콩버터', 'peanut_butter', 'fruit_nut'),
    ('레몬즙', 'lemon_juice', 'fruit_nut'),
    # 양념·소스
    ('식용유', 'cooking_oil', 'sauce'),
    ('설탕', 'sugar', 'sauce'),
    ('참기름', 'sesame_oil', 'sauce'),
    ('고추장', 'gochujang', 'sauce'),
    ('통깨', 'sesame', 'sauce'),
    ('굴소스', 'oyster_sauce', 'sauce'),
    ('후추', 'pepper', 'sauce'),
    ('카레가루', 'curry_powder', 'sauce'),
    ('고춧가루', 'chili_powder', 'sauce'),
    ('춘장', 'chunjang', 'sauce'),
    ('식초', 'vinegar', 'sauce'),
    ('육수분말', 'broth_powder', 'sauce'),
    ('마요네즈', 'mayo', 'sauce'),
    ('감자전분', 'potato_starch', 'sauce'),
    ('케첩', 'ketchup', 'sauce'),
    ('된장', 'doenjang', 'sauce'),
    ('소금', 'salt', 'sauce'),
    ('쌈장', 'ssamjang', 'sauce'),
    ('맛술', 'cooking_wine', 'sauce'),
    ('알룰로스', 'allulose', 'sauce'),
    ('시나몬', 'cinnamon', 'sauce'),
    ('꿀', 'honey', 'sauce'),
    ('토마토소스', 'tomato_sauce', 'sauce'),
    ('바질페스토', 'basil_pesto', 'sauce'),
    ('머스터드', 'mustard', 'sauce'),
    ('올리브유', 'olive_oil', 'sauce'),
    ('발사믹식초', 'balsamic', 'sauce'),
    ('미소된장', 'miso', 'sauce'),
    ('칠리소스', 'chili_sauce', 'sauce'),
    ('카레루', 'curry_roux', 'sauce'),
    ('된장찌개양념', 'doenjang_stew_base', 'sauce'),
    ('코코아가루', 'cocoa_powder', 'sauce'),
    ('코코넛밀크', 'coconut_milk', 'sauce'),
    ('치킨스톡', 'chicken_stock', 'sauce'),
    ('카카오닙스', 'cacao_nibs', 'sauce'),
]
NEW_SKUS = [x for x in NEW_SKUS if x[1] is not None]

# 기존 12 실측 SKU 의 카테고리
EXISTING_CATS = {
    'eggs': 'egg_dairy',
    'tofu': 'tofu_bean',
    'enoki': 'veg',
    'onion': 'veg',
    'tuna': 'seafood',
    'seaweed': 'seafood',
    'oats': 'grain',
    'bread': 'grain',
    'cabbage': 'veg',
    'spam': 'processed',
    'soysauce': 'sauce',
    'rice': 'grain',
}

CATEGORY_ORDER = [
    ('meat', '육류'),
    ('seafood', '생선·해산물'),
    ('tofu_bean', '두부·콩'),
    ('egg_dairy', '계란·유제품'),
    ('veg', '채소·버섯'),
    ('grain', '밥·면·빵'),
    ('fruit_nut', '과일·견과'),
    ('processed', '가공·간편식'),
    ('sauce', '양념·소스'),
]

# 빠른 제외 칩(알레르기·취향 그룹) — 실제 SKU 키 묶음
EXCLUDE_GROUPS = [
    {'key': 'g_eggs', 'label': '계란', 'keys': ['eggs', 'boiled_egg', 'quail_egg']},
    {'key': 'g_dairy', 'label': '유제품', 'keys': ['milk', 'butter', 'mozzarella', 'cheddar', 'cream_cheese', 'plain_yogurt', 'greek_yogurt', 'cream']},
    {'key': 'g_seafood', 'label': '생선·해산물', 'keys': ['tuna', 'tuna_spicy', 'mackerel_can', 'raw_salmon', 'cod', 'shrimp', 'squid', 'salmon_can', 'saury_can', 'shrimp_salt', 'tuna_sauce']},
    {'key': 'g_pork', 'label': '돼지고기·햄', 'keys': ['pork_mince', 'pork_shoulder', 'spam', 'sausage', 'ham_slice', 'meatball']},
    {'key': 'g_beef', 'label': '소고기', 'keys': ['beef_thin']},
    {'key': 'g_chicken', 'label': '닭고기·오리', 'keys': ['chicken_breast_ready', 'chicken_thigh', 'chicken_can', 'chicken_stock', 'smoked_duck']},
    {'key': 'g_nuts', 'label': '땅콩·견과', 'keys': ['peanut_butter', 'nuts']},
    {'key': 'g_soy', 'label': '두부·콩', 'keys': ['tofu', 'tofu_firm', 'chickpea_can', 'white_bean_can', 'pea', 'bean_sprout', 'mung_bean_sprout']},
    {'key': 'g_mushroom', 'label': '버섯', 'keys': ['enoki', 'king_oyster', 'oyster_mushroom', 'shiitake', 'button_mushroom']},
    {'key': 'g_wheat', 'label': '밀·빵·면', 'keys': ['bread', 'morning_bread', 'udon', 'ramen_noodle', 'quick_pasta', 'tortilla', 'cracker', 'pancake_mix', 'dumpling']},
]

# ---------------------------------------------------------------------------
# 2) DB700 양 → 앱 SKU 단위 환산
#    기존 실측 SKU 의 countUnit 이 '개·봉·캔·장·통·mL' 이라 g/mL 를 환산한다.
# ---------------------------------------------------------------------------
def to_need(cat_name, sku_key, qty, unit):
    """DB 수량(qty, unit) → SKU countUnit 기준 need 값."""
    if sku_key == 'rice':
        return qty / 210.0            # 즉석밥 1개 = 210g
    if sku_key == 'eggs':
        return qty                    # 개
    if sku_key == 'onion':
        return qty / 200.0            # 1개 = 200g
    if sku_key == 'cabbage':
        return qty / 1000.0           # 1통 = 1kg 기준
    if sku_key == 'enoki':
        return qty / 150.0            # 1봉 = 150g
    if sku_key == 'tuna':
        return qty / 100.0            # 1캔 = 100g
    if sku_key == 'seaweed':
        return qty / 4.0              # 조미김 1봉 = 4g
    if sku_key == 'bread':
        return qty / 40.0             # 식빵 1장 = 40g
    if sku_key == 'soysauce':
        return qty * 15.0 / 14.16     # 15mL ≈ 18g (DB 환산 기준)
    if sku_key == 'tofu':
        return qty / 350.0            # 연두부/순두부 1봉 = 350g
    # 신규 SKU 는 DB 단위(g·mL·개)를 그대로 countUnit 으로 쓴다.
    return qty


def r2(x):
    return round(float(x) + 1e-12, 2)


# ---------------------------------------------------------------------------
# 3) 영양소 보수적 추정용 식재료 프로파일 (100g/mL 기준)
#    (탄수화물 g, 지방 g, 식이섬유 g, 비타민D %DV, 철분 %DV, 나트륨 mg)
#    DB700 에는 kcal·단백질만 있어 나머지는 일반 식품영양성분표 기반 추정치로 채운다.
# ---------------------------------------------------------------------------
N = {
    '밥': (28, 0.3, 0.2, 0, 1, 3), '김치': (4, 0.5, 1.6, 0, 2, 600), '참치캔': (0, 1, 0, 10, 5, 300),
    '대파': (5, 0.2, 2, 0, 3, 5), '식용유': (0, 100, 0, 0, 0, 0), '설탕': (100, 0, 0, 0, 0, 0),
    '참기름': (0, 100, 0, 0, 5, 0), '두부': (3, 5, 0.5, 0, 8, 10), '양배추': (5, 0.1, 2, 0, 2, 15),
    '고추장': (55, 3, 4, 0, 5, 2800), '통깨': (20, 50, 10, 0, 30, 10), '고추참치': (2, 5, 0, 5, 5, 450),
    '양파': (8, 0.1, 1.5, 0, 1, 4), '간장': (8, 0, 0, 0, 3, 6000), '옥수수캔': (15, 0.5, 2, 0, 2, 200),
    '버터': (1, 81, 0, 10, 0, 600), '조미김': (30, 5, 25, 0, 20, 900), '닭가슴살완제품': (1, 3, 0, 0, 5, 400),
    '굴소스': (20, 0, 0, 0, 0, 3000), '후추': (60, 3, 25, 0, 20, 20), '어묵': (20, 4, 1, 0, 5, 800),
    '물': (0, 0, 0, 0, 0, 0), '카레가루': (60, 10, 15, 0, 15, 3500), '모짜렐라': (2, 22, 0, 5, 2, 600),
    '콩나물': (4, 0.2, 2, 0, 3, 5), '고춧가루': (50, 10, 30, 0, 15, 50), '계란': (1, 10, 0, 12, 6, 140),
    '춘장': (45, 8, 3, 0, 4, 2500), '우동면': (45, 1, 2, 0, 2, 500), '다진마늘': (30, 0.5, 3, 0, 5, 10),
    '식초': (5, 0, 0, 0, 0, 10), '소면': (72, 1, 2, 0, 5, 100), '떡국떡': (78, 0.5, 1, 0, 2, 100),
    '육수분말': (20, 2, 0, 0, 0, 12000), '마요네즈': (4, 75, 0, 2, 0, 600), '오이': (3, 0.1, 1, 1, 1, 2),
    '감자전분': (85, 0, 0, 0, 0, 5), '케첩': (25, 0.5, 1, 0, 2, 1000), '된장': (25, 6, 5, 0, 8, 4500),
    '소금': (0, 0, 0, 0, 0, 39000), '순두부': (2, 2, 0.3, 0, 3, 10), '우유': (5, 3.5, 0, 12, 0, 40),
    '애호박': (5, 0.3, 1.2, 0, 2, 2), '연두부': (2, 2, 0.3, 0, 3, 10), '새우젓': (5, 1, 0, 0, 3, 6000),
    '토마토': (4, 0.2, 1.2, 0, 1, 5), '삶은계란': (1, 10, 0, 12, 6, 140), '감자': (17, 0.1, 2, 0, 3, 5),
    '깻잎': (4, 0.5, 3, 5, 5, 3), '당근': (9, 0.2, 2.8, 0, 2, 60), '팽이버섯': (5, 0.2, 2.5, 5, 2, 3),
    '런천미트': (3, 25, 0, 2, 5, 1000), '쌈장': (30, 5, 3, 0, 5, 2500), '고등어캔': (0, 12, 0, 30, 8, 400),
    '돼지다짐육': (0, 15, 0, 2, 5, 60), '오트밀': (60, 7, 10, 0, 20, 5), '사과': (14, 0.2, 2.4, 1, 1, 1),
    '시나몬': (60, 2, 40, 0, 30, 10), '플레인요거트': (4, 2, 0, 5, 0, 50), '바나나': (23, 0.2, 2.6, 0, 1, 1),
    '꿀': (82, 0, 0, 0, 2, 5), '식빵': (50, 4, 2.5, 0, 8, 450), '맛술': (5, 0, 0, 0, 0, 200),
    '알룰로스': (0, 0, 0, 0, 0, 0), '참치액': (5, 0, 0, 0, 0, 5000), '잡곡밥': (28, 1, 2, 0, 4, 3),
    '누룽지': (80, 1, 2, 0, 2, 200), '김밥김': (30, 5, 25, 0, 20, 900), '라면사리': (65, 15, 2, 0, 5, 800),
    '빨리삶는파스타': (72, 2, 3, 0, 5, 50), '메밀면': (70, 2, 4, 0, 5, 200), '즉석당면': (80, 0.5, 1, 0, 2, 20),
    '쌀국수면': (75, 1, 2, 0, 3, 100), '또띠아': (50, 8, 3, 0, 6, 500), '라이스페이퍼': (85, 1, 1, 0, 2, 300),
    '모닝빵': (52, 8, 2, 0, 6, 400), '크래커': (65, 15, 3, 0, 5, 700), '부침가루': (72, 3, 2, 0, 4, 500),
    '즉석미트볼': (12, 15, 1, 2, 6, 700), '닭다리살': (0, 12, 0, 3, 5, 80), '돼지앞다리얇은살': (0, 18, 0, 2, 5, 60),
    '소고기얇은살': (0, 15, 0, 1, 12, 60), '생연어': (0, 13, 0, 50, 3, 60), '대구살': (0, 1, 0, 10, 2, 80),
    '냉동새우': (0, 1, 0, 5, 5, 200), '냉동오징어': (0, 2, 0, 5, 5, 200), '훈제오리': (0, 25, 0, 2, 8, 500),
    '닭가슴살캔': (0, 2, 0, 2, 5, 400), '연어캔': (0, 8, 0, 40, 3, 400), '꽁치캔': (0, 10, 0, 40, 8, 400),
    '병아리콩캔': (15, 2, 5, 0, 8, 250), '흰강낭콩캔': (15, 1, 5, 0, 8, 250), '완두콩': (14, 0.5, 5, 0, 8, 5),
    '냉동만두': (25, 10, 2, 0, 5, 600), '소시지': (8, 18, 0, 1, 5, 800), '햄슬라이스': (5, 15, 0, 1, 4, 900),
    '삶은메추리알': (1, 11, 0, 10, 8, 140), '체다치즈': (2, 33, 0, 10, 2, 650), '크림치즈': (4, 34, 0, 8, 2, 400),
    '그릭요거트': (4, 5, 0, 5, 0, 40), '땅콩버터': (20, 50, 6, 0, 10, 400), '견과류': (20, 50, 8, 0, 15, 5),
    '블루베리': (14, 0.5, 2.4, 0, 2, 1), '딸기': (8, 0.3, 2, 0, 2, 1), '귤': (12, 0.3, 1.8, 0, 1, 1),
    '배': (13, 0.1, 3, 0, 1, 1), '키위': (14, 0.5, 3, 0, 2, 3), '포도': (17, 0.2, 0.9, 0, 2, 2),
    '복숭아통조림': (18, 0.1, 1.5, 0, 2, 10), '건포도': (70, 0.5, 4, 0, 10, 10), '레몬즙': (5, 0, 0, 0, 0, 1),
    '시금치': (4, 0.4, 2.2, 0, 15, 80), '청경채': (3, 0.2, 1, 0, 3, 30), '숙주': (4, 0.1, 1.8, 0, 2, 5),
    '브로콜리': (5, 0.4, 2.6, 0, 4, 30), '콜리플라워': (5, 0.3, 2, 0, 2, 30), '파프리카': (6, 0.3, 2.1, 0, 2, 3),
    '피망': (5, 0.2, 1.7, 0, 2, 3), '가지': (5, 0.2, 3, 0, 2, 2), '새송이버섯': (5, 0.3, 2.5, 5, 2, 3),
    '느타리버섯': (5, 0.3, 2.5, 5, 2, 3), '표고버섯': (7, 0.5, 3, 10, 2, 5), '양송이버섯': (3, 0.3, 1, 5, 2, 5),
    '부추': (4, 0.4, 2, 0, 3, 5), '무': (4, 0.1, 1.5, 0, 1, 20), '배추': (3, 0.2, 1.2, 0, 1, 10),
    '알배추': (3, 0.2, 1.2, 0, 1, 10), '상추': (3, 0.2, 1.3, 0, 3, 5), '양상추': (3, 0.2, 1.3, 0, 2, 5),
    '비트': (10, 0.2, 2.8, 0, 4, 80), '고구마': (20, 0.1, 3, 0, 2, 30), '냉동단호박': (12, 0.2, 2, 0, 2, 1),
    '냉동혼합채소': (8, 0.3, 2.5, 0, 2, 50), '미역불린것': (2, 0.2, 1, 0, 5, 200), '김치볶음완제품': (8, 2, 1.5, 0, 2, 700),
    '단무지': (8, 0, 1, 0, 0, 400), '오이지': (3, 0, 1, 0, 0, 900), '콘샐러드': (15, 8, 1, 0, 1, 300),
    '토마토소스': (12, 2, 2, 0, 3, 600), '바질페스토': (5, 40, 2, 0, 5, 800), '머스터드': (15, 5, 1, 0, 0, 800),
    '올리브유': (0, 100, 0, 0, 2, 0), '발사믹식초': (15, 0, 0, 0, 2, 20), '미소된장': (30, 5, 4, 0, 5, 4000),
    '칠리소스': (30, 2, 1, 0, 0, 2000), '카레루': (45, 30, 5, 0, 5, 4000), '된장찌개양념': (30, 5, 4, 0, 5, 4500),
    '코코아가루': (30, 10, 25, 0, 30, 10), '코코넛밀크': (3, 15, 0, 0, 0, 30), '치킨스톡': (20, 5, 0, 0, 0, 12000),
    '스프용크림': (10, 20, 0, 0, 0, 500), '슬라이스피클': (5, 0, 1, 0, 0, 800), '카카오닙스': (20, 45, 30, 0, 30, 5),
}

# ---------------------------------------------------------------------------
# 4) 분류 도우미
# ---------------------------------------------------------------------------
BEEF = {'소고기얇은살'}
PORK = {'돼지다짐육', '돼지앞다리얇은살'}
CHICKEN = {'닭가슴살완제품', '닭다리살', '닭가슴살캔', '훈제오리'}
HAM = {'런천미트', '소시지', '햄슬라이스', '어묵', '즉석미트볼'}
SEAFOOD = {'참치캔', '고추참치', '고등어캔', '생연어', '대구살', '냉동새우', '냉동오징어', '연어캔', '꽁치캔', '새우젓', '참치액'}
TOFU = {'두부', '순두부', '연두부', '병아리콩캔', '흰강낭콩캔', '완두콩'}
EGG = {'계란', '삶은계란', '삶은메추리알'}
DAIRY = {'우유', '버터', '모짜렐라', '체다치즈', '크림치즈', '플레인요거트', '그릭요거트', '스프용크림'}
MUSHROOM = {'팽이버섯', '새송이버섯', '느타리버섯', '표고버섯', '양송이버섯'}

PRIMARY_ORDER = [
    ('소고기', BEEF), ('돼지고기', PORK), ('닭고기', CHICKEN), ('햄·어묵', HAM),
    ('생선·해산물', SEAFOOD), ('두부·순두부·콩', TOFU), ('계란', EGG),
    ('유제품', DAIRY), ('버섯', MUSHROOM),
]
ALL_CATS = ['두부·순두부·콩', '생선·해산물', '닭고기', '돼지고기', '소고기', '햄·어묵', '버섯', '채소·밥·면', '유제품', '계란']


def recipe_main_cat(names):
    for label, st in PRIMARY_ORDER:
        if names & st:
            return label
    return '채소·밥·면'


def recipe_cuisine(names, family=''):
    if names & {'쌀국수면', '코코넛밀크', '칠리소스', '라이스페이퍼'}:
        return '동남아'
    if names & {'춘장'} or '볶음우동' in family:
        return '중식'
    if names & {'우동면', '메밀면', '미소된장'}:
        return '일식'
    if names & {'빨리삶는파스타', '또띠아', '모짜렐라', '체다치즈', '크림치즈', '바질페스토', '올리브유',
                '토마토소스', '그릭요거트', '플레인요거트', '식빵', '크래커', '모닝빵', '버터', '스프용크림'}:
        return '양식'
    return '한식'


def app_slots(r):
    code = r.get('slots_app_code')
    if code is not None:
        return [s for s in code if s in ('b', 'l', 'd')]
    m = {'아침': 'b', '점심': 'l', '저녁': 'd'}
    return [m[s] for s in (r.get('slots') or []) if s in m]


def is_egg_free(r):
    return not any(i['name'] in EGG for i in r['ingredients'])


def grams_of(ing):
    q = float(ing['quantity'])
    unit = ing.get('unit')
    if unit == '개':
        hm = ing.get('household_measure') or {}
        nom = hm.get('nominal_metric_per_unit')
        if isinstance(nom, (int, float)) and nom > 0:
            return q * float(nom)
        return q * 50.0
    return q


# ---------------------------------------------------------------------------
# 5) 메인 빌드
# ---------------------------------------------------------------------------
def main():
    core = json.load(open(RECIPES_PATH, encoding='utf-8'))
    skus = json.load(open(SKUS_PATH, encoding='utf-8'))
    db = json.load(open(DB_PATH, encoding='utf-8'))

    # --- idempotency: 이미 200선으로 확장된 파일이면 기존 21선만 추린다 ---
    old_core = [r for r in core['recipes'] if not str(r['id']).startswith('hd')]
    assert len(old_core) == 21, 'expected 21 core recipes, got %d' % len(old_core)
    core_titles = {r['title'] for r in old_core}

    cat_by_name = {c['name']: c for c in db['ingredients_catalog']}
    assert len(cat_by_name) == 153

    # --- SKU 키 맵 확정 ---
    name_to_key = {}
    key_to_name = {}
    for nm, k in EXISTING_MAP.items():
        name_to_key[nm] = k
    for nm, k, _cat in NEW_SKUS:
        assert nm not in name_to_key, 'duplicate map: ' + nm
        name_to_key[nm] = k
        key_to_name[k] = nm
    for nm in NON_PURCHASED:
        assert nm not in name_to_key
    mapped_names = set(name_to_key) | NON_PURCHASED
    missing = set(cat_by_name) - mapped_names
    extra = mapped_names - set(cat_by_name)
    assert not missing, 'unmapped ingredients: %s' % missing
    assert not extra, 'unknown ingredients: %s' % extra
    keys_new = [k for _, k, _ in NEW_SKUS]
    assert len(keys_new) == len(set(keys_new)), 'dup new sku keys'
    surveyed_keys = {k for k, v in skus['items'].items() if v.get('priceBasis', 'surveyed') == 'surveyed'}
    assert not (set(keys_new) & surveyed_keys), 'new key collides with existing'
    print('SKU map OK: names mapped=%d (existing12 keys from %d names), new=%d, non-purchased=%s' % (
        len(name_to_key), len(EXISTING_MAP), len(keys_new), NON_PURCHASED))

    # --- 후보 레시피 필터 ---
    pool = []
    for r in db['recipes']:
        sl = app_slots(r)
        if not sl:
            continue
        if r['title'] in core_titles:
            continue
        ings = r.get('ingredients') or []
        if not ings or not r.get('steps') or not isinstance(r.get('kcal'), (int, float)) or r['kcal'] <= 0:
            continue
        if r.get('role') == '소스':
            continue
        # 모든 식재료가 매핑되어 있고 수량이 양수인지
        bad = False
        for i in ings:
            if i['name'] not in mapped_names or not isinstance(i.get('quantity'), (int, float)) or i['quantity'] <= 0:
                bad = True
                break
        if bad:
            continue
        pool.append(r)
    print('candidate pool:', len(pool))

    # 재료 이름 집합 사전 (물 제외한 구매 재료만 커버 목표로 세되, 커버리지 리포트는 153개 전체 기준)
    all_catalog = set(cat_by_name)
    reachable = {i['name'] for r in pool for i in r['ingredients']} & all_catalog
    unreachable = all_catalog - reachable
    print('reachable ingredients in pool:', len(reachable), '/ 153; unreachable:', unreachable)

    ing_names = {r['id']: {i['name'] for i in r['ingredients']} for r in pool}
    rinfo = {}
    for r in pool:
        sl = app_slots(r)
        rinfo[r['id']] = {
            'slots': sl,
            'cat': recipe_main_cat(ing_names[r['id']]),
            'cuisine': recipe_cuisine(ing_names[r['id']], r.get('family') or ''),
            'egg_free': is_egg_free(r),
            'role': r.get('role'),
            'family': r.get('family') or '',
            'kcal': r['kcal'],
        }

    # ---------- 1단계: 탐욕 최대 커버 (물 포함 153개 중 도달 가능한 전부) ----------
    covered = set()
    selected = []
    selected_ids = set()
    remaining = set(reachable) - covered

    def pick_greedy():
        nonlocal remaining
        best = None
        best_key = None
        for r in pool:
            if r['id'] in selected_ids:
                continue
            gain = len(ing_names[r['id']] & remaining)
            if gain <= 0:
                continue
            info = rinfo[r['id']]
            # 동점: '한끼' 우선, 아침 가능, 조리 짧음, kcal 250 이상(한 끼로 충분) 우선
            key = (gain,
                   1 if info['role'] == '한끼' else 0,
                   1 if 'b' in info['slots'] else 0,
                   1 if info['kcal'] >= 250 else 0,
                   -r['time_min'],
                   -len(r['ingredients']))
            if best_key is None or key > best_key:
                best_key = key
                best = r
        return best

    while True:
        r = pick_greedy()
        if not r:
            break
        selected.append(r)
        selected_ids.add(r['id'])
        covered |= ing_names[r['id']]
        remaining = set(reachable) - covered
    coverage_steps = len(selected)
    print('phase1 greedy coverage recipes:', coverage_steps, 'covered', len(covered), '/ 153')

    # ---------- 2단계: 179개까지 균형 채우기 ----------
    TARGET_NEW = 179
    # 목표 분포(신규 179선 기준) — DB 구성과 다양성을 고려한 소프트 쿼터
    CAT_TARGET = {
        '생선·해산물': 30, '두부·순두부·콩': 28, '닭고기': 22, '계란': 18, '돼지고기': 16,
        '유제품': 14, '햄·어묵': 14, '소고기': 12, '채소·밥·면': 14, '버섯': 11,
    }
    CUISINE_TARGET = {'한식': 118, '양식': 28, '일식': 16, '중식': 9, '동남아': 8}

    def cur_counts():
        cc = collections.Counter(); cu = collections.Counter(); sl = collections.Counter(); fam = collections.Counter()
        rs = collections.Counter()
        egf = 0
        for r in selected:
            info = rinfo[r['id']]
            cc[info['cat']] += 1; cu[info['cuisine']] += 1; fam[info['family']] += 1; rs[info['role']] += 1
            for s in info['slots']:
                sl[s] += 1
            if info['egg_free']:
                egf += 1
        return cc, cu, sl, fam, rs, egf

    # 소프트 제약: 계란 없는 레시피 110개 이상(신규 기준), 아침 가능 60개 이상
    TARGET_EGG_FREE = 112
    TARGET_B = 70
    MAX_PER_FAMILY = 5

    def fill_to(target, skip_low_kcal_sides=False):
        nonlocal covered
        while len(selected) < target:
            cc, cu, sl, fam, rs, egf = cur_counts()
            best = None; best_score = None
            for r in pool:
                if r['id'] in selected_ids:
                    continue
                info = rinfo[r['id']]
                if fam[info['family']] >= MAX_PER_FAMILY:
                    continue
                if skip_low_kcal_sides and info['role'] != '한끼' and info['kcal'] < 230:
                    continue
                score = 0.0
                # 카테고리 균형
                score += (CAT_TARGET[info['cat']] - cc[info['cat']]) * 0.9
                # 요리 계열(한식/양식/…) 균형
                score += (CUISINE_TARGET[info['cuisine']] - cu[info['cuisine']]) * 0.45
                # 식사 슬롯 균형
                for s, tgt in (('b', TARGET_B), ('l', 140), ('d', 150)):
                    if s in info['slots']:
                        score += max(-0.6, (tgt - sl[s]) / 40.0) * 0.9
                # 계란 없는 레시피 비중
                if info['egg_free']:
                    score += max(-0.4, (TARGET_EGG_FREE - egf) / 25.0) * 1.2
                # 한 끼로 든든한 '한끼' 요리 우선, 반찬·국은 덜
                if info['role'] == '한끼':
                    score += 2.0
                elif info['role'] == '국':
                    score += 0.1
                else:  # 반찬
                    score -= 0.7
                # 너무 적은 칼로리(한 끼로 부족) 감점
                if info['kcal'] < 200:
                    score -= 1.8 if info['role'] != '한끼' else 0.6
                elif info['kcal'] < 280:
                    score -= 0.35
                # 조리 시간 짧을수록 약간 가점 (초간단 콘셉트)
                score += max(-0.4, (18 - r['time_min']) / 22.0)
                # 같은 카테고리라도 재료가 다양한 쪽 약간 가점
                score += len(r['ingredients']) * 0.015
                if best_score is None or score > best_score:
                    best_score = score; best = r
            if best is None:
                break
            selected.append(best); selected_ids.add(best['id']); covered |= ing_names[best['id']]

    fill_to(TARGET_NEW)
    print('phase2 selected:', len(selected))

    # ---------- 2.5) 저칼로리 반찬·국(한 끼로 부실) 중 커버리지에 필요 없는 것은 덜어내고 다시 채움 ----------
    def coverage_of(recs):
        s = set()
        for x in recs:
            s |= ing_names[x['id']]
        return s

    pruned = 0
    for r in sorted(selected, key=lambda x: rinfo[x['id']]['kcal']):
        if rinfo[r['id']]['role'] == '한끼' or rinfo[r['id']]['kcal'] >= 230:
            continue
        rest = [x for x in selected if x['id'] != r['id']]
        if (coverage_of(rest) & reachable) == reachable:
            selected = rest
            selected_ids.discard(r['id'])
            pruned += 1
    covered = coverage_of(selected)
    print('pruned low-kcal sides (coverage kept):', pruned, '-> remaining', len(selected))
    fill_to(TARGET_NEW, skip_low_kcal_sides=True)
    if len(selected) < TARGET_NEW:
        fill_to(TARGET_NEW, skip_low_kcal_sides=False)
    print('phase2 refill complete:', len(selected))

    # ---------- 3) 앱 스키마로 변환 ----------
    def round_nut(v, digits=1):
        return round(float(v) + 1e-12, digits)

    def build_recipe(r):
        need = {}
        names = set()
        carb = fat = fiber = vitd = iron = sodium = 0.0
        for i in r['ingredients']:
            nm = i['name']
            names.add(nm)
            if nm in NON_PURCHASED:
                continue
            key = name_to_key[nm]
            val = to_need(nm, key, float(i['quantity']), i.get('unit'))
            val = r2(val)
            if val <= 0:
                continue
            need[key] = r2(need.get(key, 0) + val)
            g = grams_of(i)
            prof = N[nm]
            carb += g * prof[0] / 100.0
            fat += g * prof[1] / 100.0
            fiber += g * prof[2] / 100.0
            vitd += g * prof[3] / 100.0
            iron += g * prof[4] / 100.0
            sodium += g * prof[5] / 100.0
        kcal = float(r['kcal'])
        protein = float(r['protein_g'])
        # 탄수·지방 칼로리를 DB kcal 에 대략 맞춤 (비율은 유지, 0.4~2.0배 클램프)
        rem = max(kcal - 4.0 * protein, 1.0)
        est = 4.0 * carb + 9.0 * fat
        if est > 0:
            f = rem / est
            f = max(0.4, min(2.0, f))
            carb *= f; fat *= f
        else:
            carb = rem / 4.0
        carbs_v = max(0.0, round_nut(carb, 1))
        fat_v = max(0.0, round_nut(fat, 1))
        fiber_v = max(0.0, round_nut(fiber, 1))
        vitd_v = max(0, int(round(min(vitd, 400))))
        iron_v = max(0, int(round(min(iron, 120))))
        sodium_v = max(0, int(round(sodium)))
        return {
            'id': 'hd%03d' % r['number'],
            'title': r['title'],
            'time': '%d분' % int(r['time_min']),
            'slots': app_slots(r),
            'tags': list(need.keys()),
            'need': need,
            'kcal': int(round(kcal)),
            'protein': round_nut(protein, 1),
            'carbs': carbs_v,
            'fat': fat_v,
            'fiber': fiber_v,
            'vitD': vitd_v,
            'iron': iron_v,
            'sodium': sodium_v,
            'yt': None,
            'prep': bool(r.get('lunchbox') == 'O' and r.get('role') == '한끼'),
            'lunchBox': bool(r.get('lunchbox') == 'O'),
            'liquid': bool(r.get('liquid')),
            'steps': [str(s).strip() for s in r['steps']],
            'role': r.get('role'),
            'method': r.get('method'),
            'family': r.get('family'),
            'dbId': r['id'],
        }

    new_recipes = [build_recipe(r) for r in selected]
    assert len(new_recipes) == TARGET_NEW, len(new_recipes)
    all_recipes = old_core + new_recipes

    # ---------- 4) skus.json 구성 ----------
    # 재실행 대비: 실측 12종(priceBasis 없음 또는 surveyed)만 원본으로 되돌린다.
    old_items = collections.OrderedDict(
        (k, v) for k, v in skus['items'].items() if v.get('priceBasis', 'surveyed') == 'surveyed')
    assert len(old_items) == 12, 'expected 12 surveyed skus, got %d' % len(old_items)
    new_items = collections.OrderedDict()
    # 기존 12종: 값 유지 + 카테고리·가격기준 메타만 추가
    for k, it in old_items.items():
        it2 = dict(it)
        it2['cat'] = EXISTING_CATS[k]
        it2['priceBasis'] = 'surveyed'
        it2['priceNote'] = '2026-12-29 실측 조사'
        new_items[k] = it2

    for nm, key, cat in NEW_SKUS:
        c = cat_by_name[nm]
        pack = c.get('pack_quantity_candidate')
        punit = c.get('pack_unit') or c.get('unit')
        price = c.get('pack_price_estimate_krw')
        assert pack and price and punit, 'catalog missing pack info: ' + nm
        pack_num = int(pack) if float(pack).is_integer() else pack
        cp = int(round(price))
        naver = int(round(cp * 1.15 / 10.0) * 10)
        if naver <= cp:
            naver = cp + 100
        pack_label = ('%d%s/팩' % (pack_num, punit)) if punit == '개' else ('%s%s/팩' % (pack_num, punit))
        unit_label = ('%d개' % pack_num) if punit == '개' else ('%s%s' % (pack_num, punit))
        new_items[key] = {
            'name': '%s %s' % (nm, unit_label),
            'unit': unit_label,
            'coupang': cp,
            'naver': naver,
            'packSize': pack_num,
            'countUnit': punit,
            'packLabel': pack_label,
            'note': '추정 참고가(실측 전)',
            'shortName': nm,
            'excludeLabel': nm,
            'pantry': False,
            'cat': cat,
            'priceBasis': 'estimated_ref',
            'priceNote': '추정 참고가(실측 전)',
        }

    base = collections.OrderedDict()
    base['schemaVersion'] = '2.7'
    base['currency'] = 'KRW'
    base['surveyDate'] = skus.get('surveyDate', '2026-12-29')
    base['updatedAt'] = '2027-01-01'
    base['description'] = '흰둥이 초간단 식단 — SKU·시세·배송비·도시락 용기 단가 단일 원천 데이터 (v2.7, 실측 12종 + 추정 참고가 %d종)' % len(NEW_SKUS)
    base['pricing'] = {
        'surveyedCount': len(old_items),
        'estimatedRefCount': len(NEW_SKUS),
        'totalCount': len(old_items) + len(NEW_SKUS),
        'surveyedDate': skus.get('surveyDate', '2026-12-29'),
        'estimatedNote': '실측 12종은 2026-12-29 쿠팡·네이버 조사값. 나머지 %d종은 온라인몰 일반 포장 규격·가격대를 참고한 추정 참고가(실측 전)이며 실제 판매가와 다를 수 있고 특정 상품 URL을 보장하지 않습니다.' % len(NEW_SKUS),
    }
    base['categories'] = [{'key': k, 'label': lbl} for k, lbl in CATEGORY_ORDER]
    base['items'] = new_items
    base['excludeOrder'] = skus.get('excludeOrder', [])
    base['excludeGroups'] = EXCLUDE_GROUPS
    base['delivery'] = skus['delivery']
    base['containers'] = skus['containers']

    # ---------- 5) 검증 ----------
    errors = []
    ids = [r['id'] for r in all_recipes]
    titles = [r['title'] for r in all_recipes]
    if len(all_recipes) != 200: errors.append('recipes != 200: %d' % len(all_recipes))
    if len(set(ids)) != len(ids): errors.append('duplicate ids')
    if len(set(titles)) != len(titles):
        dups = [t for t, c in collections.Counter(titles).items() if c > 1]
        errors.append('duplicate titles: %s' % dups)
    need_keys = set()
    for r in all_recipes:
        need_keys |= set(r['need']) | set(r['tags'])
    missing_keys = sorted(k for k in need_keys if k not in new_items)
    if missing_keys: errors.append('missing sku keys: %s' % missing_keys)
    for k, it in new_items.items():
        for f in ('coupang', 'naver', 'packSize'):
            v = it.get(f)
            if not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
                errors.append('bad sku %s.%s=%r' % (k, f, v))
        if not it.get('countUnit') or not it.get('packLabel') or not it.get('name'):
            errors.append('sku %s missing label fields' % k)
        if it.get('priceBasis') not in ('surveyed', 'estimated_ref'):
            errors.append('sku %s bad priceBasis' % k)
    for r in all_recipes:
        for f in ('kcal', 'protein', 'carbs', 'fat', 'fiber', 'vitD', 'iron', 'sodium'):
            v = r.get(f)
            if not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0:
                errors.append('recipe %s bad %s=%r' % (r['id'], f, v))
        for k, v in r['need'].items():
            if not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
                errors.append('recipe %s bad need %s=%r' % (r['id'], k, v))
        if not r.get('steps') or not r.get('slots') or not r.get('time'):
            errors.append('recipe %s missing steps/slots/time' % r['id'])
        if set(r.get('tags', [])) != set(r['need'].keys()):
            errors.append('recipe %s tags != need keys' % r['id'])
        for s in r['slots']:
            if s not in ('b', 'l', 'd'):
                errors.append('recipe %s bad slot %s' % (r['id'], s))

    # 카테고리·슬롯·계란 없는 수 통계 (신규 179선 + 전체 200선)
    def stats(recs):
        cats = collections.Counter(); cuis = collections.Counter(); slots = collections.Counter()
        eggfree = 0
        for r in recs:
            names = set()
            if str(r['id']).startswith('hd'):
                dbid = 'HD%02d' % int(str(r['id'])[2:]) if int(str(r['id'])[2:]) < 100 else 'HD%03d' % int(str(r['id'])[2:])
                names = ing_names[dbid]
            else:
                # 기존 21선: need 키 → 대표 식재료 이름
                key_to_catname = {v: k for k, v in EXISTING_MAP.items()}
                names = {key_to_catname.get(k, k) for k in r['need']}
            cats[recipe_main_cat(names)] += 1
            cuis[recipe_cuisine(names, (r.get('family') or ''))] += 1
            for s in r['slots']: slots[s] += 1
            if not (names & EGG): eggfree += 1
        return cats, cuis, slots, eggfree

    cats_new, cuis_new, slots_new, egf_new = stats(new_recipes)
    cats_all, cuis_all, slots_all, egf_all = stats(all_recipes)

    cov_names = set()
    for r in new_recipes:
        n = int(str(r['id'])[2:])
        dbid = 'HD%02d' % n if n < 100 else 'HD%03d' % n
        cov_names |= ing_names[dbid]
    cov_all = set()
    for r in all_recipes:
        if str(r['id']).startswith('hd'):
            n = int(str(r['id'])[2:])
            dbid = 'HD%02d' % n if n < 100 else 'HD%03d' % n
            cov_all |= ing_names[dbid]
    uncovered = sorted(all_catalog - cov_all)

    # ---------- 6) 저장 ----------
    # 기존 21선은 바이트 그대로 보존 (리스트 객체 그대로)
    core['schemaVersion'] = '2.7'
    core['updatedAt'] = '2027-01-01'
    core['description'] = ('흰둥이 초간단 식단 — 라이브 레시피 200선 (기존 핵심 21선 + DB700에서 고른 179선, v2.7) · '
                           '영양은 1인분 기준 추정치(DB700 kcal·단백질 + 식재료별 보수적 추정) · need는 1인분당 실제 소비량')
    core['count'] = len(all_recipes)
    core['source'] = '통합700선 DB v5 요린이계량 + 기존 핵심 21선'
    core['recipes'] = all_recipes

    with open(RECIPES_PATH, 'w', encoding='utf-8') as f:
        json.dump(core, f, ensure_ascii=False, separators=(',', ':'))
    with open(SKUS_PATH, 'w', encoding='utf-8') as f:
        json.dump(base, f, ensure_ascii=False, indent=2)

    report = {
        'totalRecipes': len(all_recipes),
        'existingPreserved': len(old_core),
        'added': len(new_recipes),
        'ingredientCatalogTotal': len(all_catalog),
        'ingredientNamesInAdded': len(cov_names),
        'ingredientNamesInAll': len(cov_all),
        'uncovered': uncovered,
        'needKeysTotal': len(need_keys),
        'skusTotal': len(new_items),
        'surveyed': len(old_items),
        'estimatedRef': len(NEW_SKUS),
        'skusMissingForNeedKeys': missing_keys,
        'categoryBreakdownNew': dict(cats_new),
        'categoryBreakdownAll': dict(cats_all),
        'cuisineBreakdownNew': dict(cuis_new),
        'cuisineBreakdownAll': dict(cuis_all),
        'slotRecipeCountsNew': dict(slots_new),
        'slotRecipeCountsAll': dict(slots_all),
        'eggFreeNew': egf_new,
        'eggFreeAll': egf_all,
        'phase1CoverageRecipes': coverage_steps,
        'errors': errors,
    }
    with open(REPORT_PATH, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if errors:
        raise SystemExit('VALIDATION ERRORS: %s' % errors)


if __name__ == '__main__':
    main()
