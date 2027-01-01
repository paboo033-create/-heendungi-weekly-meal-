#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""흰둥이 초간단 식단 v2.7.1 검증 스크립트.

1) 데이터 검증: 레시피 200선·중복·영양/need 유한값·SKU 100% 커버·가격 양수·v2.7.0 데이터 무손상 보존
2) 앱 로직 검증: index.html 의 메인 스크립트를 quickjs + 가짜 DOM 스텁으로 실행해
   실제 buildPlan/calcCart/renderAll/제외 필터/추가 담기 계산을 확인한다.
3) v2.7.1 '남은 재료(예상)' 탭: 탭·배너·정렬·장바구니 계산 일치·추가 담기/체크 해제 동기·두부 라벨 구분 검증
"""
import json
import math
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
RECIPES_PATH = os.path.join(REPO, 'data', 'recipes_core.json')
SKUS_PATH = os.path.join(REPO, 'data', 'skus.json')
HTML_PATH = os.path.join(REPO, 'index.html')
REPORT_BUILD = os.path.join(HERE, 'v270_build_report.json')

FAILS = []


def check(cond, msg):
    if cond:
        print('  OK   ' + msg)
    else:
        print('  FAIL ' + msg)
        FAILS.append(msg)


def data_checks():
    print('== 데이터 검증 ==')
    rec_doc = json.load(open(RECIPES_PATH, encoding='utf-8'))
    sk_doc = json.load(open(SKUS_PATH, encoding='utf-8'))
    recs = rec_doc['recipes']
    items = sk_doc['items']
    check(len(recs) == 200, '레시피 수 200 (%d)' % len(recs))
    ids = [r['id'] for r in recs]
    titles = [r['title'] for r in recs]
    check(len(set(ids)) == 200, '레시피 ID 중복 0')
    check(len(set(titles)) == 200, '레시피 제목 중복 0')
    # 기존 21선/12실측은 v2.6.2(30b28f5) 기준, 데이터 전체는 v2.7.0(34a452b)과 완전 동일해야 한다.
    old = json.loads(subprocess.check_output(['git', 'show', '30b28f5:data/recipes_core.json'], cwd=REPO))['recipes']
    check(recs[:21] == old, '기존 21선 레시피 값 그대로 보존 (v2.6.2 기준)')
    check([r['id'] for r in recs[:21]] == ['oatmeal', 'eggbread', 'toast_egg', 'spam_toast', 'sundubu_egg', 'eggbowl',
                                             'simple_egg_rice', 'enoki_bowl', 'tuna_fried', 'cabbage_spam', 'tuna_riceball',
                                             'sundubu_gukbap', 'egg_kimbap', 'tuna_tofu_jjaguli', 'cabbage_egg_fried',
                                             'tofu_egg_bowl', 'enoki_egg_rice_soup', 'tuna_onion_riceball',
                                             'cabbage_tofu_soup', 'enoki_tofu_stew', 'egg_fried_rice'], '기존 21선 ID 순서 보존')
    # 12 실측 SKU 보존
    old_sk = json.loads(subprocess.check_output(['git', 'show', '30b28f5:data/skus.json'], cwd=REPO))['items']
    same = True
    for k, v in old_sk.items():
        nv = dict(items.get(k, {}))
        for f in ('cat', 'priceBasis', 'priceNote'):
            nv.pop(f, None)
        if nv != v:
            same = False
    check(same and len(old_sk) == 12, '기존 12 실측 SKU 가격·수량 그대로 보존 (v2.6.2 기준)')
    for rel in ('data/recipes_core.json', 'data/skus.json'):
        cur_b = open(os.path.join(REPO, rel), 'rb').read()
        v270_b = subprocess.check_output(['git', 'show', '34a452b:' + rel], cwd=REPO)
        check(cur_b == v270_b, 'v2.7.1 에서 %s 데이터 무변경 (v2.7.0 34a452b 과 동일)' % rel)
    check(sk_doc.get('schemaVersion') == '2.7', 'skus.json schemaVersion 2.7')
    surveyed = [k for k, v in items.items() if v.get('priceBasis') == 'surveyed']
    est = [k for k, v in items.items() if v.get('priceBasis') == 'estimated_ref']
    check(len(surveyed) == 12, '실측 SKU 12종 (%d)' % len(surveyed))
    check(len(est) == 139, '추정 참고가 SKU 139종 (%d)' % len(est))
    check(all(v.get('priceBasis') in ('surveyed', 'estimated_ref') for v in items.values()), '모든 SKU 에 priceBasis 명시')
    check(all(v.get('priceBasis') == 'surveyed' or v.get('priceNote') == '추정 참고가(실측 전)' for v in items.values()),
          '추정 SKU 에 priceNote=추정 참고가(실측 전)')
    # need 키 100% SKU 존재 / 값 유효
    need_keys = set()
    bad_num = 0
    bad_need = 0
    bad_nutr = 0
    for r in recs:
        need_keys |= set(r['need'].keys())
        if set(r['tags']) != set(r['need'].keys()):
            bad_need += 1
        for k, v in r['need'].items():
            if not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
                bad_need += 1
        for f in ('kcal', 'protein', 'carbs', 'fat', 'fiber', 'vitD', 'iron', 'sodium'):
            v = r.get(f)
            if not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0:
                bad_nutr += 1
        if not r.get('steps') or not r.get('slots') or not r.get('time'):
            bad_num += 1
        for s in r['slots']:
            if s not in ('b', 'l', 'd'):
                bad_num += 1
    missing = sorted(k for k in need_keys if k not in items)
    check(len(missing) == 0, 'need 키 전부 SKU 존재 — 누락 %d (%s)' % (len(missing), missing[:5]))
    check(bad_need == 0, 'need 값 양수·유한·tags 일치 (불량 %d)' % bad_need)
    check(bad_nutr == 0, '영양값 NaN/null/음수 없음 (불량 %d)' % bad_nutr)
    check(bad_num == 0, 'steps/slots/time 누락·슬롯 이상 없음 (불량 %d)' % bad_num)
    # SKU 가격 유효
    bad_sku = []
    for k, it in items.items():
        for f in ('coupang', 'naver', 'packSize'):
            v = it.get(f)
            if not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
                bad_sku.append((k, f, v))
        for f in ('name', 'unit', 'packLabel', 'countUnit', 'shortName', 'cat'):
            if not it.get(f):
                bad_sku.append((k, f))
        if k != 'containers' and it.get('pantry') not in (True, False):
            bad_sku.append((k, 'pantry'))
    check(not bad_sku, 'SKU 가격·수량 양수·라벨 완비 (불량 %s)' % bad_sku[:5])
    # 카테고리·제외 그룹
    cat_keys = {c['key'] for c in sk_doc.get('categories', [])}
    check(all(it.get('cat') in cat_keys for it in items.values()), '모든 SKU 카테고리 지정')
    check(len(sk_doc.get('excludeGroups', [])) == 10, '제외 그룹 칩 10개')
    check(all(all(k in items for k in g['keys']) for g in sk_doc['excludeGroups']), '제외 그룹의 모든 키가 SKU 에 존재')
    # 커버리지·계란 없는 수
    report = json.load(open(REPORT_BUILD, encoding='utf-8'))
    check(report['ingredientNamesInAll'] == 152 and report['uncovered'] == ['맛술'],
          'DB700 식재료 153개 중 152개 커버 (미커버: 맛술 — 소스 HD02 전용)')
    check(report['eggFreeAll'] == 162, '계란 없는 레시피 162/200 (신규 158/179)')
    check(report['eggs'] if 'eggs' in report else True, '')
    print('  info need 키 %d종 / SKU %d종 (미사용 SKU: %s)' % (
        len(need_keys), len(items), sorted(set(items) - need_keys)))
    print('  info 카테고리별(전체 200): %s' % report['categoryBreakdownAll'])
    print('  info 요리계열(전체 200): %s' % report['cuisineBreakdownAll'])
    print('  info 슬롯별 레시피 수(전체): %s' % report['slotRecipeCountsAll'])
    print('  info 파일 크기: recipes_core.json %d B, skus.json %d B' % (
        os.path.getsize(RECIPES_PATH), os.path.getsize(SKUS_PATH)))
    return rec_doc, sk_doc


PRELUDE = r'''
(function(){
  var store = {}, sstore = {};
  function mkStorage(s) {
    return {
      getItem: function (k) { return Object.prototype.hasOwnProperty.call(s, k) ? s[k] : null; },
      setItem: function (k, v) { s[k] = String(v); },
      removeItem: function (k) { delete s[k]; },
      clear: function () { for (var k in s) if (Object.prototype.hasOwnProperty.call(s, k)) delete s[k]; },
      key: function (i) { return Object.keys(s)[i]; },
      get length() { return Object.keys(s).length; }
    };
  }
  function ClassList(el) {
    this.el = el;
  }
  ClassList.prototype._set = function (name, on) {
    var parts = (this.el.className || '').split(/\s+/).filter(function (x) { return x; });
    var idx = parts.indexOf(name);
    if (on && idx < 0) parts.push(name);
    if (!on && idx >= 0) parts.splice(idx, 1);
    this.el.className = parts.join(' ');
  };
  ClassList.prototype.add = function (n) { this._set(n, true); };
  ClassList.prototype.remove = function (n) { this._set(n, false); };
  ClassList.prototype.contains = function (n) { return (' ' + (this.el.className || '') + ' ').indexOf(' ' + n + ' ') >= 0; };
  ClassList.prototype.toggle = function (n, force) {
    var has = this.contains(n);
    var on = force === undefined ? !has : !!force;
    this._set(n, on);
    return on;
  };
  function El(id, tag) {
    this.id = id || '';
    this.tagName = (tag || 'div').toUpperCase();
    this.children = [];
    this.style = {};
    this._listeners = {};
    this._innerHTML = '';
    this.textContent = '';
    this.value = '';
    this.disabled = false;
    this.hidden = false;
    this.className = '';
    this.attributes = {};
    this.classList = new ClassList(this);
  }
  Object.defineProperty(El.prototype, 'innerHTML', {
    get: function () { return this._innerHTML; },
    set: function (v) { this._innerHTML = String(v); if (v === '') this.children = []; }
  });
  El.prototype.appendChild = function (c) { this.children.push(c); return c; };
  El.prototype.removeChild = function (c) { var i = this.children.indexOf(c); if (i >= 0) this.children.splice(i, 1); };
  El.prototype.setAttribute = function (k, v) { this.attributes[k] = String(v); if (k === 'id') this.id = String(v); };
  El.prototype.getAttribute = function (k) { return Object.prototype.hasOwnProperty.call(this.attributes, k) ? this.attributes[k] : null; };
  El.prototype.removeAttribute = function (k) { delete this.attributes[k]; };
  El.prototype.addEventListener = function (t, fn) { (this._listeners[t] = this._listeners[t] || []).push(fn); };
  El.prototype.click = function () { (this._listeners['click'] || []).forEach(function (fn) { fn({ stopPropagation: function () {}, preventDefault: function () {}, target: this }); }); };
  El.prototype.querySelectorAll = function () { return []; };
  El.prototype.focus = function () {};
  El.prototype.blur = function () {};
  El.prototype.scrollIntoView = function () {};

  var byId = {};
  var document = {
    activeElement: null,
    getElementById: function (id) {
      if (!byId[id]) byId[id] = new El(id);
      return byId[id];
    },
    createElement: function (tag) { return new El('', tag); },
    querySelectorAll: function () { return []; },
    querySelector: function () { return null; },
    addEventListener: function () {}
  };
  var window = {
    scrollTo: function () {},
    __EMBEDDED_DATA__: null
  };
  var localStorage = mkStorage(store);
  var sessionStorage = mkStorage(sstore);
  globalThis.document = document;
  globalThis.window = window;
  globalThis.localStorage = localStorage;
  globalThis.sessionStorage = sessionStorage;
  globalThis.__byId = byId;
  globalThis.__store = store;
  window.__byId = byId;
  window.__store = store;
})();
'''


def logic_checks(rec_doc, sk_doc):
    print('== 앱 로직 검증 (quickjs + 가짜 DOM) ==')
    try:
        import quickjs
    except Exception as e:
        check(False, 'quickjs import 실패: %s' % e)
        return
    html = open(HTML_PATH, encoding='utf-8').read()
    check('<meta name="app-version" content="v2.8.1">' in html, 'index.html app-version v2.8.1 (v2.7.2 기준 검증의 버전 문자열만 갱신)')
    check('id="appVersionText">v2.8.1<' in html, 'index.html 푸터에 v2.8.1 표시')
    check('id="leftoverTabBtn"' in html and '>남은 재료</button>' in html and 'data-tab="leftover"' in html, '남은 재료 탭 버튼 존재')
    check('<section class="panel" id="panel-leftover">' in html, 'panel-leftover 패널 존재')
    check(html.count('class="tab-btn') == 5, '메인 탭 버튼 5개 (기존 4 + 남은 재료)')
    check('grid-template-columns: repeat(5, minmax(0, 1fr))' in html, '탭 바 5열 그리드 CSS')
    check('실제 남은 양과 보관 기간은 제품 포장의 소비기한·보관 상태가 우선이며, 변질이 의심되면 드시지 마세요.' in html,
          '필수 안전 배너 문구 포함')
    check('id="leftoverSafetyBanner"' in html and 'leftoverSafetyBanner' in html[html.index('id="panel-leftover"'):html.index('id="panel-report"')],
          '안전 배너가 남은 재료 탭 상단에 위치')
    m = re.search(r'<script>\n\(function \(\) \{(.*)\}\)\(\);\n</script>', html, re.S)
    check(bool(m), '메인 스크립트 추출')
    src = m.group(1)
    # 테스트용 훅 주입 (프로덕션 파일은 건드리지 않음)
    hook = ("\n  window.__test = { state: state, renderAll: renderAll, buildPlan: buildPlan, calcCart: calcCart,"
            " summarizePlan: summarizePlan, eligible: getEligibleRecipes,"
            " getRecipes: function () { return RECIPES; }, getItems: function () { return ITEMS; },"
            " lsSet: lsSet, lsGet: lsGet, setDays: setDays, setMpd: setMealsPerDay,"
            " getExcludedKeyMap: getExcludedKeyMap, isExcluded: isExcluded, getExtraKeys: getExtraKeys,"
            " activateTab: activateTab, getLeftoverInfo: getLeftoverInfo, leftoverDisplayName: leftoverDisplayName,"
            " excludeDisplayLabel: excludeDisplayLabel, itemBasisBadge: itemBasisBadge, fmtQty: fmtQty };\n")
    idx = src.rfind('loadData();')
    check(idx > 0, 'loadData 호출 위치')
    src_t = src[:idx] + hook + src[idx:]

    ctx = quickjs.Context()
    ctx.eval(PRELUDE)
    data_js = json.dumps({'skus': sk_doc, 'recipesCore': rec_doc}, ensure_ascii=False, separators=(',', ':'))
    data_js = data_js.replace('</', '<\\/')
    ctx.eval('window.__EMBEDDED_DATA__ = ' + data_js + ';')
    try:
        ctx.eval('(function(){' + src_t + '})();')
    except Exception as e:
        check(False, '앱 스크립트 실행 오류: %s' % str(e)[:300])
        return
    ok_start = ctx.eval('!!(window.__test && window.__test.state && window.__test.state.plan)')
    check(ok_start, 'startApp() 실행 후 첫 plan 생성')

    helper = r'''
    function __reset(settings) {
      var st = window.__store;
      for (var k in st) if (Object.prototype.hasOwnProperty.call(st, k)) delete st[k];
      for (var sk in settings) if (Object.prototype.hasOwnProperty.call(settings, sk)) st[sk] = String(settings[sk]);
      window.__test.renderAll();
    }
    function __scanDom() {
      var bad = [];
      var byId = window.__byId;
      for (var id in byId) {
        var el = byId[id];
        var txt = (el._innerHTML || '') + ' ' + (el.textContent || '');
        if (/NaN|undefined|Infinity/.test(txt)) bad.push(id + ':' + txt.replace(/\s+/g, ' ').slice(0, 120));
      }
      return bad;
    }
    function __planInfo() {
      var T = window.__test;
      var p = T.state.plan, s = T.state.summary, c = T.state.cart;
      var ids = p.cells.map(function (x) { return x.recipe.id; });
      var uniq = {}; ids.forEach(function (i) { uniq[i] = 1; });
      var keys = {}; p.cells.forEach(function (x) { for (var k in x.recipe.need) keys[k] = 1; });
      var nums = [s.sum.kcal, s.sum.protein, s.sum.carbs, s.sum.fat, s.sum.fiber, s.sum.vitD, s.sum.iron, s.sum.sodium, s.sum.cost, c.best.total];
      var badNum = nums.filter(function (v) { return typeof v !== 'number' || !isFinite(v); }).length;
      return {
        empty: !!p.empty, cells: p.cells.length, unique: Object.keys(uniq).length,
        avail: p.availCount, usage: Math.round(s.sum.cost), cartTotal: c.best.total,
        selected: c.selected.length, keys: c.keys.length, ingredients: Object.keys(keys).length,
        badNum: badNum, optimized: !!p.budgetOptimized, over: c.best.total - Math.round(p.budgetTarget || 0),
        titles: p.cells.map(function (x) { return x.title; }),
        recipeIds: ids,
        eggInPlan: ids.filter(function (id) {
          var r = T.getRecipes().filter(function (x) { return x.id === id; })[0];
          return r && (r.need.eggs || r.need.boiled_egg || r.need.quail_egg);
        }).length
      };
    }
    '''
    ctx.eval(helper)

    # 1) 기본 로드
    info = json.loads(ctx.eval('JSON.stringify((function(){ window.__test.renderAll(); return __planInfo(); })())'))
    check(info['cells'] > 0 and info['empty'] is False, '기본 로드: 식단 칸 %d개' % info['cells'])
    rec_count = ctx.eval('window.__test.getRecipes().length')
    sku_count = ctx.eval('Object.keys(window.__test.getItems()).length')
    check(rec_count == 200, '앱이 레시피 200선 로드 (%s)' % rec_count)
    check(sku_count == 151, '앱이 SKU 151종 로드 (%s)' % sku_count)
    bad = json.loads(ctx.eval('JSON.stringify(__scanDom())'))
    check(len(bad) == 0, '기본 로드 DOM NaN/undefined 없음 %s' % bad[:2])
    dom_ver = ctx.eval('document.getElementById("appVersionText").textContent')
    dom_rc = ctx.eval('document.getElementById("appRecipeCount").textContent')
    dom_sk = ctx.eval('document.getElementById("appSkuCount").textContent')
    print('  info 화면 표시: 버전 %s · 레시피 %s · SKU %s' % (dom_ver, dom_rc, dom_sk))
    print('  info 기본 식단: 끼니 %d · 고유 메뉴 %d · 사용량 %s원 · 장바구니 %s원 · 재료 %d종/%d품목' % (
        info['cells'], info['unique'], info['usage'], info['cartTotal'], info['ingredients'], info['keys']))

    # 2) 30,000 · 7일 · 3끼 · 도시락4 · 쌀 있음 ON
    ctx.eval('__reset({ws_budget:30000, ws_plan_days:7, ws_meals_per_day:3, ws_lunch_count:4, ws_buy_rice:"0", ws_goal:"budget", ws_plan_seed:"1"})')
    info = json.loads(ctx.eval('JSON.stringify(__planInfo())'))
    bad = json.loads(ctx.eval('JSON.stringify(__scanDom())'))
    print('  [2] 30,000/7일/3끼/도시락4/쌀ON → 칸 %d·고유메뉴 %d·사용량 %s·장바구니 %s (예산대비 %+d)·재료 %d·NaN %d·budgetOptimized %s' % (
        info['cells'], info['unique'], info['usage'], info['cartTotal'], info['over'], info['ingredients'], info['badNum'], info['optimized']))
    check(info['cells'] == 21, '[2] 21칸 생성')
    check(info['badNum'] == 0 and len(bad) == 0, '[2] NaN/undefined 없음 %s' % bad[:2])
    check(info['unique'] >= 10, '[2] 21끼 메뉴 다양성 (고유 %d)' % info['unique'])
    check(info['usage'] > 0 and info['cartTotal'] > 0, '[2] 원가·결제액 양수')

    # 3) 50,000 · 3일 · 3끼
    ctx.eval('__reset({ws_budget:50000, ws_plan_days:3, ws_meals_per_day:3, ws_lunch_count:0, ws_buy_rice:"0", ws_goal:"normal", ws_plan_seed:"2"})')
    info = json.loads(ctx.eval('JSON.stringify(__planInfo())'))
    bad = json.loads(ctx.eval('JSON.stringify(__scanDom())'))
    hero_usage = ctx.eval('document.getElementById("mainUsageCost").textContent')
    hero_cart = ctx.eval('document.getElementById("mainCartTotal").textContent')
    cart_usage = ctx.eval('document.getElementById("cartUsageCost").textContent')
    cart_check = ctx.eval('document.getElementById("cartCheckoutText").textContent')
    print('  [3] 50,000/3일/3끼 → 칸 %d·고유 %d·원가 %s·장바구니 %s·히어로(원가 %s/결제 %s)·장바구니탭(원가 %s/결제 %s)' % (
        info['cells'], info['unique'], info['usage'], info['cartTotal'], hero_usage, hero_cart, cart_usage, cart_check))
    check(info['cells'] == 9, '[3] 9칸 생성')
    check(info['badNum'] == 0 and len(bad) == 0, '[3] NaN/undefined 없음')
    norm = lambda x: x.replace(',', '')
    check(norm(hero_usage) == str(int(info['usage'])) and norm(hero_cart) == str(int(info['cartTotal'])), '[3] 히어로 원가·결제액 표시 일치')
    check(norm(cart_usage) == str(int(info['usage'])) and norm(cart_check).replace('원','') == str(int(info['cartTotal'])), '[3] 장바구니 탭 원가·결제액 표시 일치')

    # 4) 계란 제외 · 7일 · 2끼
    ctx.eval('__reset({ws_budget:50000, ws_plan_days:7, ws_meals_per_day:2, ws_lunch_count:3, ws_buy_rice:"0", ws_goal:"normal", ws_plan_seed:"3", ws_excl_g_eggs:"1"})')
    info = json.loads(ctx.eval('JSON.stringify(__planInfo())'))
    bad = json.loads(ctx.eval('JSON.stringify(__scanDom())'))
    elig = ctx.eval('window.__test.eligible().length')
    print('  [4] 계란 제외/7일/2끼 → 칸 %d·고유 %d·계란 포함 끼니 %d·후보 %d·NaN %d' % (
        info['cells'], info['unique'], info['eggInPlan'], elig, info['badNum']))
    check(info['cells'] == 14, '[4] 14칸 생성')
    check(info['eggInPlan'] == 0, '[4] 계란 들어간 메뉴 0')
    check(info['unique'] >= 8, '[4] 계란 제외에도 메뉴 다양한 (%d)' % info['unique'])
    check(elig >= 100, '[4] 계란 제외 후보 충분 (%d)' % elig)
    check(info['badNum'] == 0 and len(bad) == 0, '[4] NaN/undefined 없음')

    # 4b) 다른 제외 그룹들도 정상 동작
    for gkey, label in [('g_seafood', '해산물'), ('g_dairy', '유제품'), ('g_pork', '돼지고기·햄'), ('g_soy', '두부·콩'), ('g_mushroom', '버섯'), ('g_wheat', '밀·빵·면')]:
        ctx.eval('__reset({ws_budget:40000, ws_plan_days:3, ws_meals_per_day:2, ws_lunch_count:0, ws_buy_rice:"0", ws_goal:"normal", ws_plan_seed:"4", ws_excl_%s:"1"})' % gkey)
        n = ctx.eval('window.__test.eligible().length')
        inf = json.loads(ctx.eval('JSON.stringify(__planInfo())'))
        print('  info 제외[%s] → 후보 %d·칸 %d·빈식단 %s' % (label, n, inf['cells'], inf['empty']))
        check(n > 20 and inf['empty'] is False, '제외 그룹 %s 정상 동작' % gkey)

    # 5) 목표 4종
    for goal in ['budget', 'protein', 'diet', 'lowcarb']:
        ctx.eval('__reset({ws_budget:60000, ws_plan_days:3, ws_meals_per_day:3, ws_lunch_count:0, ws_buy_rice:"0", ws_plan_seed:"5", ws_goal:"%s"})' % goal)
        info = json.loads(ctx.eval('JSON.stringify(__planInfo())'))
        bad = json.loads(ctx.eval('JSON.stringify(__scanDom())'))
        avgp = ctx.eval('Math.round(window.__test.state.summary.avg.protein * 10) / 10')
        print('  [5] 목표 %s → 고유 %d·일평균 단백질 %s·사용량 %s·장바구니 %s·NaN %d' % (
            goal, info['unique'], avgp, info['usage'], info['cartTotal'], info['badNum']))
        check(info['badNum'] == 0 and len(bad) == 0 and info['cells'] == 9, '목표 %s 정상' % goal)

    # 6) 다시 짜기: 시드를 올리면 메뉴가 달라진다
    ctx.eval('__reset({ws_budget:50000, ws_plan_days:3, ws_meals_per_day:2, ws_lunch_count:0, ws_buy_rice:"0", ws_goal:"normal", ws_plan_seed:"7"})')
    a = json.loads(ctx.eval('JSON.stringify(__planInfo())'))
    ctx.eval('document.getElementById("rerollBtn").click()')
    b = json.loads(ctx.eval('JSON.stringify(__planInfo())'))
    ctx.eval('document.getElementById("rerollBtn").click()')
    c2 = json.loads(ctx.eval('JSON.stringify(__planInfo())'))
    print('  [6] 다시 짜기: 시드 메뉴 A(%s) → B(%s) → C(%s)' % (
        ','.join(a['recipeIds'][:4]), ','.join(b['recipeIds'][:4]), ','.join(c2['recipeIds'][:4])))
    check(a['recipeIds'] != b['recipeIds'] and b['recipeIds'] != c2['recipeIds'], '다시 짜기마다 메뉴가 달라짐')
    check(b['badNum'] == 0 and c2['badNum'] == 0, '다시 짜기 NaN 없음')

    # 7) 장바구니 추가 담기(extra) & 보유 체크
    ctx.eval('__reset({ws_budget:50000, ws_plan_days:1, ws_meals_per_day:1, ws_lunch_count:0, ws_buy_rice:"0", ws_goal:"normal", ws_plan_seed:"8"})')
    base = json.loads(ctx.eval('JSON.stringify((function(){ var info=__planInfo(); return {total: window.__test.state.cart.best.total, keys: window.__test.state.cart.keys.slice(), extras: window.__test.state.cart.extraAdded.slice()}; })())'))
    extra_key = ctx.eval('(function(){ var T=window.__test, used={}; T.state.cart.keys.forEach(function(k){used[k]=1;}); var ks=Object.keys(T.getItems()); for (var i=0;i<ks.length;i++){ if(!used[ks[i]] && ks[i]!=="cooking_wine") return ks[i]; } return ""; })()')
    ctx.eval('window.__test.lsSet("ws_extra_%s", "1"); window.__test.renderAll();' % extra_key)
    after = json.loads(ctx.eval('JSON.stringify((function(){ var c=window.__test.state.cart; return {total: c.best.total, keys: c.keys.slice(), extras: c.extraAdded.slice(), has: c.keys.indexOf("%s") >= 0}; })())' % extra_key))
    check(after['has'] and extra_key in after['extras'], '추가 담기: %s 이 장바구니에 붙음' % extra_key)
    check(after['total'] > base['total'], '추가 담기: 결제액 증가 (%d → %d)' % (base['total'], after['total']))
    ctx.eval('window.__test.lsSet("ws_buy_%s", "0"); window.__test.renderAll();' % extra_key)
    off = ctx.eval('window.__test.state.cart.best.total')
    check(off < after['total'], '보유 체크 해제: 해당 품목 결제액 제외 (%d → %d)' % (after['total'], off))
    ctx.eval('window.__test.lsSet("ws_extra_%s", "0"); window.__test.renderAll();' % extra_key)
    restored = ctx.eval('window.__test.state.cart.best.total')
    check(restored <= off, '추가 담기 취소 후 결제액 정리 (%d)' % restored)

    # 8) 카탈로그 UI: 추가 담기/제외 검색이 전체 SKU 를 대상으로 동작하는지 (DOM 스텁에 렌더)
    ctx.eval('window.__test.state.addOpen = true; window.__test.state.addQuery = "대파"; window.__test.renderAll();')
    n_items = ctx.eval('(function(){ var l=document.getElementById("addItemList"); return l.children.length; })()')
    ctx.eval('window.__test.state.addQuery = ""; window.__test.state.addCat = "seafood"; window.__test.renderAll();')
    n_cat = ctx.eval('(function(){ var l=document.getElementById("addItemList"); return l.children.length; })()')
    ctx.eval('window.__test.state.addOpen = false; window.__test.state.addCat = "all"; window.__test.renderAll();')
    ctx.eval('window.__test.state.exclOpen = true; window.__test.state.exclQuery = "두부"; window.__test.renderAll();')
    n_excl = ctx.eval('document.getElementById("exclItemChips").children.length')
    ctx.eval('window.__test.state.exclOpen = false; window.__test.state.exclQuery = ""; window.__test.renderAll();')
    print('  [7] 카탈로그 UI: 추가검색 "대파" %d행 · 해산물 카테고리 %d행 · 제외검색 "두부" %d칩' % (n_items, n_cat, n_excl))
    check(n_items >= 1, '추가 담기 검색 동작')
    check(n_cat >= 10, '추가 담기 카테고리(해산물) 목록 동작 (%d행)' % n_cat)
    check(n_excl >= 1, '제외 검색 동작')

    # ---- 8b) v2.7.1: 남은 재료(예상) 탭 ----
    helper2 = r'''
    function __leftoverCheck() {
      var T = window.__test, c = T.state.cart;
      var list = document.getElementById('leftoverList');
      var rows = list.children;
      var domKeys = [], bad = [];
      for (var i = 0; i < rows.length; i++) {
        var key = rows[i].getAttribute('data-leftover-key');
        if (!key) continue;
        domKeys.push(key);
        var h = rows[i].innerHTML || '';
        if (h.indexOf('예상') < 0) bad.push(key + ':예상없음');
        if (h.indexOf('예상 남은 양') < 0) bad.push(key + ':남은양라벨없음');
        if (h.indexOf('예상 보관 기간') < 0) bad.push(key + ':보관기간라벨없음');
        if (h.indexOf('leftover-storage') < 0) bad.push(key + ':보관배지없음');
        if (!/냉장|냉동|실온/.test(h)) bad.push(key + ':보관방법없음');
        if (!/실측|추정/.test(h)) bad.push(key + ':가격기준배지없음');
      }
      var expKeys = [], mismatch = [];
      c.selected.forEach(function (k) {
        var it = c.dynItems[k];
        if (!it || !it.packSize) return;
        var pc = c.packs[k] !== undefined ? c.packs[k] : 1;
        var need = c.needMap[k] || 0;
        var left = it.packSize * pc - need;
        if (!(left > 1e-6)) return;
        expKeys.push(k);
        var idx = domKeys.indexOf(k);
        if (idx < 0) { mismatch.push(k + ':누락'); return; }
        var amtStr = '약 ' + T.fmtQty(left, it.countUnit);
        if (rows[idx].innerHTML.indexOf(amtStr) < 0) mismatch.push(k + ':금액불일치(' + amtStr + ')');
      });
      for (var j = 0; j < domKeys.length; j++) if (expKeys.indexOf(domKeys[j]) < 0) mismatch.push(domKeys[j] + ':과다');
      var displayMins = domKeys.map(function (k) { return T.getLeftoverInfo(k, T.getItems()[k]).min; });
      var sortOk = true;
      for (var q = 1; q < displayMins.length; q++) if (displayMins[q] < displayMins[q - 1]) sortOk = false;
      return {
        domKeys: domKeys, expKeys: expKeys, bad: bad, mismatch: mismatch, sortOk: sortOk,
        displayMins: displayMins,
        firstMin: displayMins.length ? displayMins[0] : -1,
        lastMin: displayMins.length ? displayMins[displayMins.length - 1] : -1,
        summary: document.getElementById('leftoverSummary').textContent,
        firstHtml: domKeys.length ? rows[0].innerHTML : '',
        lastHtml: domKeys.length ? rows[rows.length - 1].innerHTML : ''
      };
    }
    function __leftoverInfoAll() {
      var T = window.__test, items = T.getItems();
      var total = 0, bad = [];
      Object.keys(items).forEach(function (k) {
        total++;
        var info = T.getLeftoverInfo(k, items[k]);
        if (!info || !info.txt || info.txt.indexOf('예상') < 0 || ['냉장', '냉동', '실온'].indexOf(info.s) < 0 || !(info.min > 0)) bad.push(k);
      });
      return { total: total, bad: bad };
    }
    '''
    ctx.eval(helper2)

    # 모든 SKU 151종에 보관 방법·예상 기간이 있는지
    ia = json.loads(ctx.eval('JSON.stringify(__leftoverInfoAll())'))
    check(ia['total'] == 151 and len(ia['bad']) == 0, 'SKU 151종 모두 보관 방법·예상 보관 기간 정의 (누락 %s)' % ia['bad'][:5])

    # 탭 전환: 남은 재료 탭이 활성화되고 패널이 보인다 (스텁 querySelectorAll 에 두 패널을 넘겨 실제 activateTab 검증)
    ctx.eval('(function(){ var d=document; var orig=d.querySelectorAll; d.querySelectorAll=function(sel){ if(sel===".panel") return [d.getElementById("panel-leftover"), d.getElementById("panel-plan")]; return []; }; window.__test.activateTab("leftover"); d.querySelectorAll=orig; })()')
    cls_l = ctx.eval('document.getElementById("panel-leftover").className')
    cls_p = ctx.eval('document.getElementById("panel-plan").className')
    saved_tab = ctx.eval('sessionStorage.getItem("ws_active_tab")')
    check('active' in cls_l.split() and 'active' not in cls_p.split() and saved_tab == 'leftover',
          '남은 재료 탭 전환 동작 (활성 패널·세션 탭 저장)')
    ctx.eval('(function(){ var d=document; var orig=d.querySelectorAll; d.querySelectorAll=function(sel){ if(sel===".panel") return [d.getElementById("panel-leftover"), d.getElementById("panel-plan")]; return []; }; window.__test.activateTab("plan"); d.querySelectorAll=orig; })()')

    # [L1] 기본 30,000 · 7일 · 3끼 · 도시락4 · 쌀 있음 ON
    ctx.eval('__reset({ws_budget:30000, ws_plan_days:7, ws_meals_per_day:3, ws_lunch_count:4, ws_buy_rice:"0", ws_goal:"budget", ws_plan_seed:"1"})')
    lk = json.loads(ctx.eval('JSON.stringify(__leftoverCheck())'))
    bad = json.loads(ctx.eval('JSON.stringify(__scanDom())'))
    print('  [L1] 30,000/7일/3끼/도시락4/쌀ON → 남은 재료 %d종 · %s' % (len(lk['domKeys']), lk['summary']))
    print('  info 정렬(예상 보관 일수): %s' % lk['displayMins'])
    print('  info 1위(빨리 드실 것): %s' % re.sub(r'<[^>]+>', ' ', lk['firstHtml']).replace('  ', ' ')[:150])
    print('  info 마지막(오래 두는 것): %s' % re.sub(r'<[^>]+>', ' ', lk['lastHtml']).replace('  ', ' ')[:150])
    check(len(lk['domKeys']) == 13, '[L1] 기본 식단 예상 남은 재료 13종 (%d)' % len(lk['domKeys']))
    check(len(lk['bad']) == 0, '[L1] 모든 행에 예상·남은 양·보관 방법·예상 보관 기간·실측/추정 배지 (%s)' % lk['bad'][:3])
    check(len(lk['mismatch']) == 0, '[L1] 장바구니 계산과 100%% 일치·과다/누락 0 (%s)' % lk['mismatch'][:3])
    check(lk['sortOk'] and lk['firstMin'] <= 2 and lk['lastMin'] >= 90, '[L1] 빨리 드실 순 정렬 (첫 %d일 → 끝 %d일)' % (lk['firstMin'], lk['lastMin']))
    check(lk['summary'] == '예상 남은 재료 총 %d종 · 냉장 %d · 냉동 %d · 실온 %d' % (
        len(lk['domKeys']), sum(1 for k in lk['domKeys'] if ctx.eval('window.__test.getLeftoverInfo("%s", window.__test.getItems()["%s"]).s' % (k, k)) == '냉장'),
        sum(1 for k in lk['domKeys'] if ctx.eval('window.__test.getLeftoverInfo("%s", window.__test.getItems()["%s"]).s' % (k, k)) == '냉동'),
        sum(1 for k in lk['domKeys'] if ctx.eval('window.__test.getLeftoverInfo("%s", window.__test.getItems()["%s"]).s' % (k, k)) == '실온')), '[L1] 요약 줄 형식 일치 (%s)' % lk['summary'])
    check(len(bad) == 0, '[L1] DOM NaN/undefined 없음 %s' % bad[:2])

    # [L2] 50,000 · 3일 · 3끼
    ctx.eval('__reset({ws_budget:50000, ws_plan_days:3, ws_meals_per_day:3, ws_lunch_count:0, ws_buy_rice:"0", ws_goal:"normal", ws_plan_seed:"2"})')
    lk2 = json.loads(ctx.eval('JSON.stringify(__leftoverCheck())'))
    bad = json.loads(ctx.eval('JSON.stringify(__scanDom())'))
    print('  [L2] 50,000/3일/3끼 → 남은 재료 %d종 · %s' % (len(lk2['domKeys']), lk2['summary']))
    check(len(lk2['domKeys']) == 8, '[L2] 예상 남은 재료 8종 (%d)' % len(lk2['domKeys']))
    check(len(lk2['bad']) == 0 and len(lk2['mismatch']) == 0 and lk2['sortOk'], '[L2] 행 표기·계산 일치·정렬 OK')
    check(len(bad) == 0, '[L2] DOM NaN/undefined 없음 %s' % bad[:2])

    # [L3] 추가 담기(당근 300g) → 남은 재료에 즉시 표시 + '추가 담은 재료 · 전체 남음 예상' + 예상 보관 기간
    ctx.eval('__reset({ws_budget:30000, ws_plan_days:7, ws_meals_per_day:3, ws_lunch_count:4, ws_buy_rice:"0", ws_goal:"budget", ws_plan_seed:"1"})')
    before_n = ctx.eval('document.getElementById("leftoverList").children.length')
    ctx.eval('window.__test.lsSet("ws_extra_carrot", "1"); window.__test.renderAll();')
    lk3 = json.loads(ctx.eval('JSON.stringify(__leftoverCheck())'))
    carrot_html = ctx.eval('(function(){ var c=document.getElementById("leftoverList").children; for (var i=0;i<c.length;i++){ if (c[i].getAttribute("data-leftover-key")==="carrot") return c[i].innerHTML; } return ""; })()')
    carrot_txt = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' | ', carrot_html))
    print('  [L3] 추가 담기(당근) → %d종 → %d종 · %s' % (before_n, len(lk3['domKeys']), carrot_txt[:160]))
    check('carrot' in lk3['domKeys'] and len(lk3['domKeys']) == before_n + 1, '[L3] 당근이 남은 재료에 즉시 추가 (%d→%d종)' % (before_n, len(lk3['domKeys'])))
    check('당근' in carrot_html and '추가 담은 재료 · 전체 남음 예상' in carrot_html, '[L3] 추가 담은 재료 문구 표시')
    check('약 300g' in carrot_html and '예상' in carrot_html and '냉장' in carrot_html and '예상 보관 기간' in carrot_html and '2~4주' in carrot_html, '[L3] 당근 예상 남은 양 300g·냉장·예상 보관 기간 표시')
    check(len(lk3['bad']) == 0 and len(lk3['mismatch']) == 0 and lk3['sortOk'], '[L3] 추가 담기 후에도 표기·계산·정렬 OK')
    ctx.eval('window.__test.lsSet("ws_buy_carrot", "0"); window.__test.renderAll();')
    has_carrot_off = ctx.eval('(function(){ var c=document.getElementById("leftoverList").children; for (var i=0;i<c.length;i++){ if (c[i].getAttribute("data-leftover-key")==="carrot") return true; } return false; })()')
    check(has_carrot_off is False, '[L3] 당근 구매 체크 해제 시 남은 재료에서 제외')

    # [L4] 보유 체크 해제(계란) → 남은 재료에서 제거
    ctx.eval('__reset({ws_budget:30000, ws_plan_days:7, ws_meals_per_day:3, ws_lunch_count:4, ws_buy_rice:"0", ws_goal:"budget", ws_plan_seed:"1"})')
    has_eggs_on = ctx.eval('(function(){ var c=document.getElementById("leftoverList").children; for (var i=0;i<c.length;i++){ if (c[i].getAttribute("data-leftover-key")==="eggs") return true; } return false; })()')
    ctx.eval('window.__test.lsSet("ws_buy_eggs", "0"); window.__test.renderAll();')
    lk4 = json.loads(ctx.eval('JSON.stringify(__leftoverCheck())'))
    print('  [L4] 계란 보유 체크 해제 → %d종 (%s) · 계란 남음=%s' % (len(lk4['domKeys']), lk4['summary'], 'eggs' in lk4['domKeys']))
    check(has_eggs_on and 'eggs' not in lk4['domKeys'], '[L4] 체크 해제한 계란은 남은 재료에서 빠짐')
    check('계란' not in lk4['summary'] and len(lk4['bad']) == 0 and len(lk4['mismatch']) == 0 and lk4['sortOk'], '[L4] 체크 해제 후 계산·정렬 OK')

    # [L5] 전부 체크 해제 → 빈 상태 안내
    ctx.eval('__reset({ws_budget:30000, ws_plan_days:7, ws_meals_per_day:3, ws_lunch_count:4, ws_buy_rice:"0", ws_goal:"budget", ws_plan_seed:"1"})')
    ctx.eval('(function(){ var T=window.__test; Object.keys(T.getItems()).forEach(function(k){ T.lsSet("ws_buy_"+k, "0"); }); T.renderAll(); })()')
    empty = json.loads(ctx.eval('JSON.stringify((function(){ var l=document.getElementById("leftoverList"); return { n: l.children.length, cls: l.children.length ? l.children[0].className : "", txt: l.children.length ? l.children[0].textContent : "", summary: document.getElementById("leftoverSummary").textContent }; })())'))
    print('  [L5] 전부 체크 해제 → 빈 상태: %s' % empty['txt'][:60])
    check(empty['n'] == 1 and 'leftover-empty' in empty['cls'] and '남는 재료가 없어요' in empty['txt'] and empty['summary'] == '예상 남은 재료 총 0종', '[L5] 남은 재료 없을 때 빈 상태 안내')

    # [L6] 두부/tofu_firm 라벨 구분 (SKU 키·localStorage 유지)
    duo = json.loads(ctx.eval('JSON.stringify([window.__test.excludeDisplayLabel("tofu", window.__test.getItems().tofu), window.__test.excludeDisplayLabel("tofu_firm", window.__test.getItems().tofu_firm)])'))
    ctx.eval('__reset({ws_budget:30000, ws_plan_days:7, ws_meals_per_day:3, ws_lunch_count:4, ws_buy_rice:"0", ws_goal:"budget", ws_plan_seed:"1"})')
    ctx.eval('window.__test.state.exclOpen = true; window.__test.state.exclQuery = "두부"; window.__test.renderAll();')
    chips = json.loads(ctx.eval('JSON.stringify(document.getElementById("exclItemChips").children.map(function(c){ return c.textContent; }))'))
    ctx.eval('window.__test.state.exclOpen = false; window.__test.state.exclQuery = ""; window.__test.lsSet("ws_excl_tofu", "1"); window.__test.renderAll();')
    excl_map = json.loads(ctx.eval('JSON.stringify(window.__test.getExcludedKeyMap())'))
    ctx.eval('window.__test.lsSet("ws_excl_tofu", "0"); window.__test.renderAll();')
    print('  [L6] 제외 검색 "두부" 칩: %s · 라벨: %s → %s' % (chips, duo[0], duo[1]))
    check(duo == ['연두부·순두부', '두부(부침/찌개)'], '[L6] 두부 SKU 두 키 라벨 구분')
    check(len(chips) == 2 and len(set(chips)) == 2, '[L6] 제외 검색 "두부"에서 두 SKU가 서로 다른 이름으로 표시 (%s)' % chips)
    check(excl_map.get('tofu') is True and 'tofu_firm' in ctx.eval('JSON.stringify(Object.keys(window.__test.getItems()))'), '[L6] SKU 키·ws_excl_tofu 저장 키 그대로 유지')

    # [L7] 남은 재료 탭도 실제 푸터·버전 갱신 확인
    ctx.eval('__reset({ws_budget:30000, ws_plan_days:7, ws_meals_per_day:3, ws_lunch_count:4, ws_buy_rice:"0", ws_goal:"budget", ws_plan_seed:"1"})')
    ver_txt = ctx.eval('document.getElementById("appVersionText").textContent')
    check(ver_txt == 'v2.8.1', '푸터 버전 표시 v2.8.1 (%s)' % ver_txt)

    # 9) 모든 레시피를 하나씩 단독 식단(1일 1끼)으로 돌려 NaN·오류 없이 렌더되는지 빠른 스모크 (직접 계산)
    #    buildPlan 은 랜덤 픽이므로 여기서는 각 레시피의 need 로 computeCartCore 를 간접 검증하지 않고,
    #    대신 5개 목표 × 여러 seed 로 반복 계획을 실행해 오류·NaN 이 없는지 확인한다.
    errs = 0
    for sd in range(1, 16):
        ctx.eval('__reset({ws_budget:%d, ws_plan_days:7, ws_meals_per_day:3, ws_lunch_count:2, ws_buy_rice:"0", ws_goal:"%s", ws_plan_seed:"%d"})' % (
            20000 + sd * 5000, ['budget', 'normal', 'diet', 'protein', 'lowcarb'][sd % 5], sd))
        bad = json.loads(ctx.eval('JSON.stringify(__scanDom())'))
        nums_bad = ctx.eval('(function(){ var s=window.__test.state.summary.sum; return [s.kcal,s.protein,s.carbs,s.fat,s.fiber,s.vitD,s.iron,s.sodium,s.cost].filter(function(v){return typeof v!=="number"||!isFinite(v);}).length; })()')
        if bad or nums_bad: errs += 1
    check(errs == 0, '다양한 예산·목표·시드 15회 반복 렌더에서 NaN/오류 0')

    print('  info 장바구니 30k/7일 실제 결제액·예산 비교 문자열 예:', ctx.eval('document.getElementById("cartBudgetCompare").innerHTML').replace('\n', ' ')[:90] if False else '')


def main():
    rec_doc, sk_doc = data_checks()
    logic_checks(rec_doc, sk_doc)
    print()
    if FAILS:
        print('FAILED %d checks:' % len(FAILS))
        for f in FAILS:
            print(' -', f)
        sys.exit(1)
    print('ALL CHECKS PASSED')


if __name__ == '__main__':
    main()
