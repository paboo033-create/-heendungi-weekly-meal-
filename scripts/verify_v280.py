#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""흰둥이 초간단 식단 v2.8.0 검증 스크립트 — 속도 최적화(지연 렌더링·Web Worker·디바운스·캐시) + PWA.

1) 파일: manifest.webmanifest · sw.js · worker.js · assets/icons/*.png(192/512/maskable/apple-touch)
2) HTML: 버전 v2.8.0(meta·푸터·applyData) · manifest/theme-color/apple-touch-icon 링크 · SW 등록 코드
   · calcBusy 진행 표시 · Worker('worker.js') 와 메인 스레드 폴백 · 디바운스 상수(120~180ms)
   · 외부 라이브러리/유료 API 없음 · 가짜 로그인 폼 없음 · localStorage 키 목록 무변경 · 데이터 바이트 무변경
3) 앱 로직 A (quickjs + 가짜 DOM, Worker 없음 = 폴백 경로):
   기존과 같은 동기 계산·전체 렌더 · 접힌 151종 브라우저 DOM 0개 → 펼치면 151개 → 접으면 0개
4) 앱 로직 B (가짜 Worker 로 실제 worker.js 실행):
   · Worker 경로 첫 렌더가 메인 스레드 계산과 100% 일치(여러 설정: 기본/50k/제외/도시락용기/1일1끼/빈 식단)
   · 지연 렌더링: 첫 화면에서는 '식단' 패널만 렌더(장바구니·남은 재료·리포트·예산탭 dirty=True, 장바구니 행 0개)
     → 탭을 열면 그때 렌더(dirty 해제)
   · 계산 중 진행 표시(#calcBusy): Worker 응답을 붙잡아 두면 표시, 응답이 오면 숨김
   · 결과 캐싱: 같은 설정을 다시 계산하면 Worker 호출 0회
   · 디바운스: 연속 호출을 합쳐 Worker 요청 1회 (150ms 창) · 예산 입력은 160ms
5) 앱 로직 C (폴백): Worker 생성이 실패(예: file://)하거나 onerror 가 나면 메인 스레드 계산으로 자동 폴백
6) --live: 라이브(https://heendungi-meal.pages.dev) HTTP 200 · v2.8.0 · manifest · sw.js · worker.js · 아이콘 200

레이아웃(360/390 가로 overflow 0)은 브라우저 실측으로 별도 확인한다 (calcBusy 가로 넘침 방지 CSS 는 여기서 검사).
"""
import json
import os
import re
import struct
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
HTML_PATH = os.path.join(REPO, 'index.html')
MANIFEST_PATH = os.path.join(REPO, 'manifest.webmanifest')
SW_PATH = os.path.join(REPO, 'sw.js')
WORKER_PATH = os.path.join(REPO, 'worker.js')
HEADERS_PATH = os.path.join(REPO, '_headers')
ICON_DIR = os.path.join(REPO, 'assets', 'icons')
RECIPES_PATH = os.path.join(REPO, 'data', 'recipes_core.json')
SKUS_PATH = os.path.join(REPO, 'data', 'skus.json')
LIVE_URL = 'https://heendungi-meal.pages.dev/'
BASE_COMMIT = 'f789cff'  # v2.7.2

ICONS = {
    'icon-192.png': (192, 192),
    'icon-512.png': (512, 512),
    'icon-maskable-192.png': (192, 192),
    'icon-maskable-512.png': (512, 512),
    'apple-touch-icon.png': (180, 180),
}

FAILS = []


def check(cond, msg):
    if cond:
        print('  OK   ' + msg)
    else:
        print('  FAIL ' + msg)
        FAILS.append(msg)


def png_size(path):
    with open(path, 'rb') as f:
        head = f.read(24)
    if head[:8] != b'\x89PNG\r\n\x1a\n':
        return None
    w, h = struct.unpack('>II', head[16:24])
    return (w, h)


# ---------------------------------------------------------------- 1) 파일
def file_checks():
    print('== 파일 검증 (PWA 자산) ==')
    for p, name in ((MANIFEST_PATH, 'manifest.webmanifest'), (SW_PATH, 'sw.js'), (WORKER_PATH, 'worker.js')):
        check(os.path.isfile(p), name + ' 존재')

    # 매니페스트
    try:
        mf = json.load(open(MANIFEST_PATH, encoding='utf-8'))
    except Exception as e:
        check(False, 'manifest.webmanifest JSON 파싱: %s' % e)
        mf = {}
    check(mf.get('name') == '흰둥이 초간단 식단', 'manifest name = 흰둥이 초간단 식단')
    check(mf.get('short_name') == '흰둥이 식단', 'manifest short_name = 흰둥이 식단')
    check(mf.get('display') == 'standalone', 'manifest display = standalone')
    check(mf.get('start_url') == '/', 'manifest start_url = /')
    check(mf.get('theme_color') == '#FBF6EE', 'manifest theme_color = #FBF6EE')
    check(mf.get('background_color') == '#FBF6EE', 'manifest background_color = #FBF6EE')
    icons = mf.get('icons') or []
    sizes_any = set(i.get('sizes') for i in icons if i.get('purpose', 'any') == 'any' and 'maskable' not in i.get('purpose', ''))
    sizes_mask = set(i.get('sizes') for i in icons if 'maskable' in i.get('purpose', ''))
    check('192x192' in sizes_any and '512x512' in sizes_any, 'manifest 아이콘 192·512 (any)')
    check('192x192' in sizes_mask and '512x512' in sizes_mask, 'manifest maskable 아이콘 192·512')
    ok_src = True
    for ic in icons:
        src = ic.get('src', '')
        if not src.startswith('assets/icons/') or not os.path.isfile(os.path.join(REPO, src)):
            ok_src = False
    check(ok_src and len(icons) >= 4, 'manifest 아이콘 파일이 모두 assets/icons/ 에 존재 (%d개)' % len(icons))

    # 아이콘 PNG
    for fn, (w, h) in ICONS.items():
        p = os.path.join(ICON_DIR, fn)
        if not os.path.isfile(p):
            check(False, 'assets/icons/%s 존재' % fn)
            continue
        png = open(p, 'rb').read(8) == b'\x89PNG\r\n\x1a\n'
        sz = png_size(p) if png else None
        check(png and sz == (w, h), 'assets/icons/%s = PNG %dx%d (실제 %s, %d B)' % (fn, w, h, sz, os.path.getsize(p)))
    # maskable 안전 영역: 가장자리 10% 는 배경색(#FBF6EE) 이어야 (아트가 잘리지 않음)
    try:
        from PIL import Image
        for fn in ('icon-maskable-512.png', 'icon-maskable-192.png'):
            im = Image.open(os.path.join(ICON_DIR, fn)).convert('RGB')
            w, h = im.size
            corners = [im.getpixel((2, 2)), im.getpixel((w - 3, 2)), im.getpixel((2, h - 3)), im.getpixel((w - 3, h - 3))]
            check(all(abs(c[0] - 251) <= 2 and abs(c[1] - 246) <= 2 and abs(c[2] - 238) <= 2 for c in corners),
                  '%s 가장자리 = 배경색 #FBF6EE (maskable 안전 여백)' % fn)
            # 중앙 80% 원 밖(모서리 30% 지점)에도 아트가 닿지 않는지: 안쪽 여백 확인은 색 분산으로 대략 검사
            inner = im.crop((int(w * 0.12), int(h * 0.12), int(w * 0.88), int(h * 0.88)))
            cols = inner.getcolors(maxcolors=1000000) or []
            non_bg = sum(c for c, col in cols if abs(col[0] - 251) > 3 or abs(col[1] - 246) > 3 or abs(col[2] - 238) > 3)
            check(non_bg > 0, '%s 가운데 80%% 안에 흰둥이 아트 포함' % fn)
    except Exception as e:
        check(False, 'Pillow 아이콘 검사 실패: %s' % e)

    # 서비스 워커
    sw = open(SW_PATH, encoding='utf-8').read()
    check("CACHE_NAME = 'heendungi-meal-v2.8.0'" in sw, "sw.js CACHE_NAME = 'heendungi-meal-v2.8.0'")
    check("CACHE_VERSION = 'v2.8.0'" in sw, "sw.js CACHE_VERSION = 'v2.8.0'")
    check('self.skipWaiting()' in sw, 'sw.js install → skipWaiting()')
    check('self.clients.claim()' in sw, 'sw.js activate → clients.claim()')
    check('caches.delete' in sw and "key.indexOf(CACHE_PREFIX) === 0" in sw, 'sw.js activate → 구버전 캐시(같은 prefix) 삭제')
    check("addEventListener('install'" in sw and "addEventListener('activate'" in sw and "addEventListener('fetch'" in sw,
          'sw.js install/activate/fetch 핸들러')
    check('function networkFirst' in sw and 'function staleWhileRevalidate' in sw, 'sw.js network-first + stale-while-revalidate')
    check("request.mode === 'navigate'" in sw, 'sw.js HTML(navigate) 판별 → network-first')
    check("if (url.origin !== self.location.origin) return;" in sw, 'sw.js 외부 도메인 요청은 통과')
    m = re.search(r'var PRECACHE_URLS = \[(.*?)\];', sw, re.S)
    pre = re.findall(r"'([^']+)'", m.group(1)) if m else []
    check(len(pre) >= 12, 'sw.js PRECACHE_URLS %d개' % len(pre))
    missing = []
    for u in pre:
        rel = u.lstrip('./')
        if rel in ('', 'index.html'):
            if not os.path.isfile(HTML_PATH): missing.append(u)
            continue
        if not os.path.isfile(os.path.join(REPO, rel)):
            missing.append(u)
    check(not missing, 'PRECACHE 대상 파일 모두 존재 (누락 %s)' % missing)
    for must in ('./index.html', './manifest.webmanifest', './worker.js', './data/skus.json', './data/recipes_core.json',
                 './assets/icons/icon-192.png', './assets/icons/icon-512.png'):
        check(must in pre, 'PRECACHE 포함: ' + must)

    # worker.js — Worker 전역에서만 동작해야 (DOM/localStorage 접근 금지)
    wsrc = open(WORKER_PATH, encoding='utf-8').read()
    no_comments = re.sub(r'/\*.*?\*/', '', wsrc, flags=re.S)
    no_comments = re.sub(r'(?m)^\s*//.*$', '', no_comments)
    check(not re.search(r'\b(document|localStorage|window)\b', no_comments), 'worker.js 에 document/localStorage/window 접근 없음')
    check("addEventListener" not in no_comments and 'self.onmessage' in wsrc, 'worker.js 는 self.onmessage 로 메시지 수신')
    check("type === 'init'" in wsrc and "type === 'compute'" in wsrc and "type: 'result'" in wsrc, 'worker.js 메시지 규약(init/compute/result)')
    check('function buildPlan' in wsrc and 'function optimizePlanForBudget' in wsrc and 'function computeCartCore' in wsrc
          and 'function summarizePlan' in wsrc and 'function calcCart' in wsrc, 'worker.js 계산 핵심 함수 5종 포함')
    check('Math.random' not in wsrc, 'worker.js 난수는 시드 고정(mulberry32)만 사용')

    # _headers
    hd = open(HEADERS_PATH, encoding='utf-8').read()
    check('/sw.js' in hd and 'no-cache' in hd, '_headers: /sw.js no-cache')
    check('/worker.js' in hd, '_headers: /worker.js 재검증')
    check('/manifest.webmanifest' in hd, '_headers: /manifest.webmanifest')


# ---------------------------------------------------------------- 2) HTML
def html_checks():
    print('== HTML·CSS·버전 검증 ==')
    html = open(HTML_PATH, encoding='utf-8').read()
    check('<meta name="app-version" content="v2.8.0">' in html, 'meta app-version v2.8.0')
    check('id="appVersionText">v2.8.0<' in html, '푸터 버전 v2.8.0')
    check("verEl.textContent = 'v2.8.0'" in html, 'applyData 버전 표시 v2.8.0')
    check('<link rel="manifest" href="manifest.webmanifest">' in html, '<link rel="manifest">')
    check('<meta name="theme-color" content="#FBF6EE">' in html, 'theme-color #FBF6EE')
    check('<link rel="apple-touch-icon" href="assets/icons/apple-touch-icon.png">' in html, 'apple-touch-icon 링크')
    check('rel="icon" type="image/png" sizes="192x192" href="assets/icons/icon-192.png"' in html, '파비콘 192 아이콘 링크')
    check('mobile-web-app-capable' in html and 'apple-mobile-web-app-capable' in html, '홈 화면 설치형 메타')
    # 서비스 워커 등록
    check("navigator.serviceWorker.register('sw.js'" in html, "SW 등록: navigator.serviceWorker.register('sw.js')")
    check("window.addEventListener('load', registerServiceWorker)" in html, "SW 등록은 load 이후 1회")
    # Worker · 폴백 · 디바운스
    check("new Worker('worker.js')" in html, "Web Worker 생성: new Worker('worker.js')")
    check("postMessage({ type: 'init', skus: RAW_SKUS, recipesCore: RAW_RECIPES_CORE })" in html, 'Worker 에 데이터 주입(init)')
    check("postMessage({ type: 'compute', seq: seq, sig: p.sig, settings: p.settings })" in html, 'Worker 에 계산 요청(compute)')
    check('function workerFailed' in html and 'renderAllSync()' in html, 'Worker 실패 시 메인 스레드 폴백(renderAllSync)')
    check("if (typeof Worker === 'undefined') return false;" in html and "protocol)) return false" in html.replace("location.protocol)) return false", "protocol)) return false"),
          'Worker 미지원 · file:// 환경은 폴백 경로')
    m = re.search(r'var COMPUTE_DEBOUNCE_MS = (\d+);', html)
    check(bool(m) and 120 <= int(m.group(1)) <= 180, '디바운스 상수 120~180ms (%s)' % (m.group(1) if m else '없음'))
    check('queueWorkerCompute(160)' in html, '예산 입력(input) 은 160ms 디바운스')
    check('cacheMax: 16' in html and 'function cachePut' in html, '결과 캐싱(최대 16개 설정)')
    check("id=\"calcBusy\"" in html and 'showCalcBusy(true)' in html and 'showCalcBusy(false)' in html, '계산 중 진행 표시(#calcBusy)')
    check('.calc-busy {' in html and 'max-width: calc(100vw - 32px)' in html and 'pointer-events: none' in html,
          'calcBusy 가로 넘침 방지 CSS(max-width calc(100vw - 32px), pointer-events:none)')
    # 지연 렌더링
    check('function renderAllViews(lazy)' in html and 'state.dirty[name] = true;' in html, '지연 렌더링(renderAllViews lazy + dirty)')
    check("if (state.dirty && state.dirty[name] && state.plan) {" in html, 'activateTab → 미뤄 둔 패널 렌더')
    check("if (!state.exclOpen) return;" in html and "if (!state.addOpen) return;" in html, '접힌 151종 브라우저·카탈로그는 펼칠 때만 렌더')
    # 기존 기능 마커 유지
    check(html.count('class="tab-btn') == 5, '기존 메인 탭 버튼 5개 유지')
    check('id="introScreen"' in html and 'id="introModal"' in html and 'id="introBackTop"' in html and 'id="introBackFoot"' in html,
          'v2.7.2 첫인사 화면·모달·← 첫 화면 유지')
    check('id="leftoverSafetyBanner"' in html and 'id="leftoverTabBtn"' in html and 'id="panel-leftover"' in html, 'v2.7.1 남은 재료 탭·안전 배너 유지')
    check('id="riceHomeToggle"' in html and 'id="cartBudgetCompare"' in html, 'v2.6.2 쌀 토글·v2.6.1 결제액 비교 유지')
    check("if (k === 'tofu') return '연두부·순두부';" in html and "if (k === 'tofu_firm') return '두부(부침/찌개)';" in html, '두부 라벨 분리 유지')
    # 가짜 로그인 폼·외부 라이브러리 금지
    check('<form' not in html, '가짜 로그인/회원가입 <form> 없음')
    check('<script src=' not in html and '<link rel="stylesheet"' not in html, '외부 스크립트·스타일시트 없음 (순수 HTML/CSS/JS)')
    ext = set(re.findall(r'https?://[a-zA-Z0-9.\-]+', html))
    allowed = {'https://paboo033-create.github.io', 'https://www.youtube.com', 'https://influencers.coupang.com', 'http://www.w3.org'}
    check(ext.issubset(allowed), '외부 도메인은 기존(og·유튜브·쿠팡)만 (%s)' % sorted(ext - allowed))
    check(html.count('<script') == 2, 'script 태그 2개(헤드 1줄 + 메인) 유지')
    # localStorage 키 목록 무변경
    try:
        cur_keys = set(re.findall(r"ws_[a-zA-Z0-9_]+", html))
        base_html = subprocess.check_output(['git', 'show', BASE_COMMIT + ':index.html'], cwd=REPO).decode('utf-8')
        base_keys = set(re.findall(r"ws_[a-zA-Z0-9_]+", base_html))
        check(cur_keys == base_keys, 'localStorage/sessionStorage ws_ 키 목록 무변경 (추가 %s · 삭제 %s)' % (sorted(cur_keys - base_keys), sorted(base_keys - cur_keys)))
        check('ws_intro_seen_session' in cur_keys, 'v2.7.2 세션 키 ws_intro_seen_session 유지')
    except Exception as e:
        check(False, 'ws_ 키 비교 실패: %s' % e)
    # 데이터 바이트 무변경
    try:
        for rel in ('data/recipes_core.json', 'data/skus.json'):
            cur = open(os.path.join(REPO, rel), 'rb').read()
            base = subprocess.check_output(['git', 'show', BASE_COMMIT + ':' + rel], cwd=REPO)
            check(cur == base, '%s v2.7.2(%s) 와 바이트 동일 (무수정)' % (rel, BASE_COMMIT))
    except Exception as e:
        check(False, '데이터 무변경 비교 실패: %s' % e)
    return html


# ---------------------------------------------------------------- 공용 quickjs 헬퍼
HOOK = ("\n  window.__test = { state: state, renderAll: renderAll, renderAllSync: renderAllSync, activateTab: activateTab,"
        " buildPlan: buildPlan, summarizePlan: summarizePlan, calcCart: calcCart, getComputeSettings: getComputeSettings,"
        " lsSet: lsSet, lsGet: lsGet, WC: WC, queueWorkerCompute: queueWorkerCompute,"
        " getItems: function () { return ITEMS; }, getRecipes: function () { return RECIPES; } };\n")

TIMERS_JS = r'''
(function () {
  var id = 1;
  globalThis.__timers = [];
  globalThis.__clock = 1000000;
  Date.now = function () { return globalThis.__clock; };
  globalThis.setTimeout = function (fn, ms) { var i = id++; globalThis.__timers.push({ id: i, fn: fn, ms: ms }); return i; };
  globalThis.clearTimeout = function (i) { globalThis.__timers = globalThis.__timers.filter(function (t) { return t.id !== i; }); };
  globalThis.__runTimers = function (maxMs) {
    var t = globalThis.__timers.slice();
    globalThis.__timers = [];
    t.forEach(function (x) { if (maxMs == null || x.ms <= maxMs) x.fn(); });
    return t.length;
  };
  globalThis.__pendingTimers = function () { return globalThis.__timers.map(function (t) { return t.ms; }); };
})();
'''

FAKE_WORKER_JS = r'''
(function () {
  // 가짜 Worker: 같은 quickjs 컨텍스트에서 worker.js 를 실제로 실행합니다.
  var wself = { postMessage: function (m) { wself.__out = m; }, __mealWorker: null };
  (function () { var self = wself; __WORKER_SRC__ })();
  globalThis.__wself = wself;
  var HOLD = false, queue = [], posts = [];
  function FakeWorker(url) {
    if (globalThis.__workerThrows) throw new Error('worker blocked');
    this.url = url; this.onmessage = null; this.onerror = null; this.terminated = false;
    globalThis.__workerUrl = url;
    var me = this;
    this.postMessage = function (msg) {
      posts.push({ type: msg && msg.type });
      if (msg && msg.type === 'init') { wself.__mealWorker.handleMessage(msg); return; }
      if (HOLD) { queue.push({ worker: me, msg: msg }); return; }
      var out = wself.__mealWorker.handleMessage(msg);
      if (out && typeof me.onmessage === 'function') me.onmessage({ data: out });
    };
    this.terminate = function () { me.terminated = true; };
  }
  globalThis.Worker = FakeWorker;
  globalThis.__fake = {
    setHold: function (v) { HOLD = !!v; },
    flush: function () {
      var q = queue; queue = [];
      q.forEach(function (x) { var out = wself.__mealWorker.handleMessage(x.msg); if (out && typeof x.worker.onmessage === 'function') x.worker.onmessage({ data: out }); });
      return q.length;
    },
    queued: function () { return queue.length; },
    posts: function () { return posts.slice(); },
    resetPosts: function () { posts.length = 0; }
  };
})();
'''

CANON_JS = r'''
function __canonPlan(plan, summary, cart) {
  return {
    empty: !!plan.empty, availCount: plan.availCount, goal: plan.goal, seed: plan.seed, lc: plan.lc, todayIdx: plan.todayIdx,
    dayIdxs: plan.dayIdxs, weekUsageCost: plan.weekUsageCost, weekItemCount: plan.weekItemCount, totalCells: plan.totalCells,
    budgetTarget: plan.budgetTarget == null ? null : plan.budgetTarget, budgetOptimized: !!plan.budgetOptimized,
    budgetMinUpfront: plan.budgetMinUpfront == null ? null : plan.budgetMinUpfront,
    cells: plan.cells.map(function (x) { return [x.id, x.dayIndex, x.slotKey, x.slotLabel, x.recipe.id, x.title, !!x.isLunch, !!x.isPrep, !!x.isLeftover, x.prepLabel || '', !!x.hasLiquid, (x.steps || []).join('|'), x.yt || '']; }),
    days: plan.days.map(function (d) { return d.map(function (x) { return plan.cells.indexOf(x); }); }),
    summary: summary,
    cart: { keys: cart.keys, ingCount: cart.ingCount, extraAdded: cart.extraAdded, selected: cart.selected, plans: cart.plans, best: cart.best,
            splitListC: cart.splitListC, splitListN: cart.splitListN, saveVsSingle: cart.saveVsSingle, packs: cart.packs, needMap: cart.needMap }
  };
}
function __resetStore(vals) {
  var st = window.__store;
  for (var k in st) if (Object.prototype.hasOwnProperty.call(st, k)) delete st[k];
  for (var k2 in vals) if (Object.prototype.hasOwnProperty.call(vals, k2)) st[k2] = String(vals[k2]);
}
window.__canonPlan = __canonPlan;
window.__resetStore = __resetStore;
'''

# 가짜 DOM 에서 생성된 Element 수를 세는 카운터 (지연 렌더링 DOM 노드 수 측정용)
DOM_COUNT_JS = r'''
(function () {
  globalThis.__domCreated = 0;
  var origCreate = document.createElement;
  document.createElement = function (tag) { globalThis.__domCreated++; return origCreate.call(document, tag); };
})();
'''


def _load_docs():
    rec_doc = json.load(open(RECIPES_PATH, encoding='utf-8'))
    sk_doc = json.load(open(SKUS_PATH, encoding='utf-8'))
    data_js = json.dumps({'skus': sk_doc, 'recipesCore': rec_doc}, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    return rec_doc, sk_doc, data_js


def _extract_main_script(html):
    m = re.search(r'<script>\n\(function \(\) \{(.*)\}\)\(\);\n</script>', html, re.S)
    return m.group(1) if m else None


# ---------------------------------------------------------------- 3) 폴백 경로 (Worker 없음)
def logic_fallback_checks():
    print('== 앱 로직 A: 폴백 경로 (Worker 없음 = quickjs 기본) ==')
    try:
        import quickjs
    except Exception as e:
        check(False, 'quickjs import 실패: %s' % e)
        return
    from verify_v271 import PRELUDE
    html = open(HTML_PATH, encoding='utf-8').read()
    src = _extract_main_script(html)
    check(bool(src), '메인 스크립트 추출')
    if not src:
        return
    rec_doc, sk_doc, data_js = _load_docs()
    idx = src.rfind('loadData();')
    src_t = src[:idx] + HOOK + CANON_JS + src[idx:]
    ctx = quickjs.Context()
    ctx.eval(PRELUDE)
    ctx.eval(TIMERS_JS)
    ctx.eval(DOM_COUNT_JS)
    ctx.eval('window.__EMBEDDED_DATA__ = ' + data_js + ';')
    try:
        ctx.eval('(function(){' + src_t + '})();')
    except Exception as e:
        check(False, '앱 스크립트 실행 오류: %s' % str(e)[:300])
        return
    J = lambda js: json.loads(ctx.eval('JSON.stringify(' + js + ')'))
    check(J('window.__test.WC.enabled') is False, '[F1] Worker 없으면 WC.enabled = false (폴백)')
    check(J('!!(window.__test.state.plan)') is True, '[F1] 동기 계산으로 첫 plan 생성')
    info = J('(function(){var T=window.__test;var p=T.state.plan,s=T.state.summary,c=T.state.cart;return {cells:p.cells.length,usage:Math.round(s.sum.cost),total:c.best.total,keys:c.keys.length};})()')
    print('  info 폴백 첫 계산: 칸 %d · 사용량 %s원 · 장바구니 %s원 · 재료 %d종' % (info['cells'], info['usage'], info['total'], info['keys']))
    check(info['cells'] == 21, '[F1] 기본 30,000/7일/3끼 21칸')
    check(info['total'] == 39200 and info['keys'] == 16 and info['usage'] == 31617, '[F1] 장바구니 39,200원·재료 16종·사용량 31,617원 (v2.7.2 와 동일)')
    # 폴백은 기존과 같이 모든 패널을 렌더
    check(J('document.getElementById("daysContainer").children.length') == 7, '[F1] 폴백: 식단 7일 카드 렌더')
    check(J('document.getElementById("leftoverList").children.length') > 0 and J('document.getElementById("shopList").children.length') > 0,
          '[F1] 폴백: 숨은 탭(남은 재료·장바구니)도 전체 렌더 (기존과 동일)')
    # 접힌 151종 브라우저 = DOM 0 (지연 렌더링)
    box_children = J('document.getElementById("excludeBrowser").children.length')
    check(box_children == 1, '[F2] 접힌 취향 제외 브라우저: 토글 버튼 1개만 렌더 (%d)' % box_children)
    check(J('document.getElementById("excludeBrowser").children[0].textContent').find('전체 151종') >= 0, '[F2] 접힌 브라우저 토글에 "전체 151종" 표시')
    ctx.eval('globalThis.__domCreated = 0; window.__test.renderAll();')
    created_closed = J('__domCreated')
    ctx.eval('window.__test.state.exclOpen = true; globalThis.__domCreated = 0; window.__test.renderAll();')
    created_excl_open = J('__domCreated')
    excl_box_open = J('document.getElementById("excludeBrowser").children.length')
    ctx.eval('window.__test.state.exclOpen = false; globalThis.__domCreated = 0; window.__test.renderAll();')
    created_excl_closed = J('__domCreated')
    excl_box_closed = J('document.getElementById("excludeBrowser").children.length')
    check(created_closed < 260, '[F2] 접힌 상태 렌더는 DOM 노드 %d개만 생성 (151종 칩 미생성)' % created_closed)
    check(excl_box_open == 2 and created_excl_open >= created_closed + 151,
          '[F2] 브라우저를 펼치면 그때 151종 칩 생성 (DOM %d → %d개, +%d)' % (created_closed, created_excl_open, created_excl_open - created_closed))
    check(excl_box_closed == 1 and created_excl_closed <= created_closed + 10, '[F2] 다시 접으면 DOM %d개로 복귀 (칩 제거)' % created_excl_closed)
    ctx.eval('globalThis.__domCreated = 0; window.__test.state.addOpen = true; window.__test.renderAll();')
    created_add_open = J('__domCreated')
    add_box_open = J('document.getElementById("addCatalogBox").children.length')
    ctx.eval('globalThis.__domCreated = 0; window.__test.state.addOpen = false; window.__test.renderAll();')
    created_add_closed = J('__domCreated')
    check(add_box_open == 2 and created_add_open >= created_closed + 151, '[F2] 추가 담기 카탈로그 펼치면 151행 생성 (DOM %d → %d개)' % (created_closed, created_add_open))
    check(created_add_closed <= created_closed + 10, '[F2] 접으면 추가 담기 DOM %d개로 복귀' % created_add_closed)
    # 계속 기존 계산 (예산 바꾸면 다시 계산)
    ctx.eval('window.__test.lsSet("ws_budget", "50000"); window.__test.renderAll();')
    t2 = J('window.__test.state.cart.best.total')
    check(t2 == 49530, '[F3] 예산 50,000 재계산 = 49,530원 (%s)' % t2)


# ---------------------------------------------------------------- 4) Worker 경로
def logic_worker_checks():
    print('== 앱 로직 B: Web Worker 경로 (가짜 Worker 로 실제 worker.js 실행) ==')
    try:
        import quickjs
    except Exception as e:
        check(False, 'quickjs import 실패: %s' % e)
        return
    from verify_v271 import PRELUDE
    html = open(HTML_PATH, encoding='utf-8').read()
    src = _extract_main_script(html)
    rec_doc, sk_doc, data_js = _load_docs()
    wsrc = open(WORKER_PATH, encoding='utf-8').read()
    idx = src.rfind('loadData();')
    src_t = src[:idx] + HOOK + CANON_JS + src[idx:]

    ctx = quickjs.Context()
    ctx.eval(PRELUDE)
    ctx.eval(TIMERS_JS)
    ctx.eval('sessionStorage.setItem("ws_intro_seen_session", "1");')  # 첫인사를 지난 재방문 상태(앱 화면 바로 표시)
    ctx.eval('globalThis.location = { protocol: "https:", href: "https://heendungi-meal.pages.dev/" };')
    ctx.eval(FAKE_WORKER_JS.replace('__WORKER_SRC__', wsrc))
    ctx.eval('window.__EMBEDDED_DATA__ = ' + data_js + ';')
    try:
        ctx.eval('(function(){' + src_t + '})();')
    except Exception as e:
        check(False, '앱 스크립트 실행 오류(Worker 경로): %s' % str(e)[:300])
        return
    J = lambda js: json.loads(ctx.eval('JSON.stringify(' + js + ')'))

    # [W1] Worker 사용 · init/compute 메시지
    check(J('window.__test.WC.enabled') is True, '[W1] Worker 지원 환경 → WC.enabled = true')
    check(J('__fake.posts()') == [{'type': 'init'}, {'type': 'compute'}], '[W1] init 데이터 주입 + compute 요청 (첫 렌더)')
    check(J('!!(window.__test.state.plan)') is True, '[W1] Worker 결과로 plan 생성')
    info = J('(function(){var T=window.__test;var p=T.state.plan,s=T.state.summary,c=T.state.cart;return {cells:p.cells.length,usage:Math.round(s.sum.cost),total:c.best.total,keys:c.keys.length};})()')
    print('  info Worker 첫 계산: 칸 %d · 사용량 %s원 · 장바구니 %s원 · 재료 %d종' % (info['cells'], info['usage'], info['total'], info['keys']))
    check(info['cells'] == 21 and info['total'] == 39200 and info['keys'] == 16 and info['usage'] == 31617, '[W1] Worker 결과 = 기본 21칸·39,200원·16종·31,617원')
    check(J('document.getElementById("calcBusy").getAttribute("hidden")') is not None, '[W1] 결과 도착 후 진행 표시 숨김')

    # [W2] 지연 렌더링: 첫 화면(식단 탭)만 렌더
    check(J('document.getElementById("daysContainer").children.length') == 7, '[W2] 보이는 탭(식단) 7일 카드 렌더')
    check(J('document.getElementById("shopList").children.length') == 0, '[W2] 숨은 장바구니 패널은 렌더 안 함 (행 0개)')
    check(J('document.getElementById("leftoverList").children.length') == 0, '[W2] 숨은 남은 재료 패널은 렌더 안 함 (행 0개)')
    check(J('document.getElementById("savedLogList").children.length') == 0, '[W2] 숨은 리포트 패널은 렌더 안 함')
    check(J('document.getElementById("excludeChips").children.length') == 0, '[W2] 숨은 예산·도시락 패널은 렌더 안 함')
    dirty = J('window.__test.state.dirty')
    check(dirty.get('plan') is False and dirty.get('cart') is True and dirty.get('leftover') is True and dirty.get('report') is True and dirty.get('setup') is True,
          '[W2] dirty = 식단만 렌더됨, 나머지 4탭 대기 (%s)' % dirty)
    ctx.eval('window.__test.activateTab("cart")')
    check(J('document.getElementById("shopList").children.length') == 16 and J('window.__test.state.dirty.cart') is False,
          '[W2] 장바구니 탭을 열면 그때 렌더 (행 16개, dirty 해제)')
    check(J('document.getElementById("cartCheckoutText").textContent') == '39200원', '[W2] 장바구니 결제액 표시 39,200원')
    ctx.eval('window.__test.activateTab("leftover")')
    check(J('document.getElementById("leftoverList").children.length') > 0 and J('window.__test.state.dirty.leftover') is False,
          '[W2] 남은 재료 탭을 열면 그때 렌더')
    ctx.eval('window.__test.activateTab("report")')
    rep_txt = str(J('document.getElementById("repSpendTotal").textContent')).replace(',', '')
    check(rep_txt == '39200', '[W2] 리포트 탭을 열면 그때 렌더 (총 지출 39,200 · 실제 "%s")' % rep_txt)
    ctx.eval('window.__test.activateTab("setup")')
    check(J('document.getElementById("excludeChips").children.length') == 10, '[W2] 예산·도시락 탭을 열면 그때 렌더 (제외 그룹 칩 10개)')
    ctx.eval('window.__test.activateTab("plan")')

    # [W3] 결과 캐싱: 같은 설정 재계산은 Worker 호출 0
    ctx.eval('__fake.resetPosts(); window.__test.renderAll();')
    check(J('__fake.posts()') == [], '[W3] 같은 설정 다시 계산 → 캐시 히트, Worker 호출 0회')
    check(J('window.__test.state.cart.best.total') == 39200, '[W3] 캐시 결과 그대로 39,200원')

    # [W4] 디바운스: 150ms 창 안의 연속 요청은 1회로 합침
    ctx.eval('globalThis.__clock = 2000000; window.__test.lsSet("ws_budget", "51000"); window.__test.renderAll();')
    check(J('__fake.posts()') == [{'type': 'compute'}], '[W4] 첫 요청은 즉시 Worker 로 (1회)')
    ctx.eval('window.__test.lsSet("ws_budget", "52000"); window.__test.renderAll();')
    ctx.eval('window.__test.lsSet("ws_budget", "53000"); window.__test.renderAll();')
    posts_now = J('__fake.posts()')
    pend = J('__pendingTimers()')
    check(len(posts_now) == 1 and 150 in pend, '[W4] 150ms 창 안 연속 클릭 2번은 아직 전송 안 함 (대기 타이머 %s)' % pend)
    ctx.eval('__runTimers(200)')
    check(J('__fake.posts()') == [{'type': 'compute'}, {'type': 'compute'}], '[W4] 타이머가 지나면 마지막 설정으로 Worker 요청 1회 (총 2회)')
    w4_total = J('window.__test.state.cart.best.total')
    w4_exp = J('(function(){ var p = window.__test.buildPlan(), s = window.__test.summarizePlan(p), c = window.__test.calcCart(p); return window.__canonPlan(p, s, c).cart.best.total; })()')
    check(w4_total == w4_exp and w4_total != 49530, '[W4] 마지막 설정(53,000) 결과만 반영 %s원 (메인 계산 %s원)' % (w4_total, w4_exp))

    # [W5] 예산 입력(input) 160ms 디바운스
    ctx.eval('globalThis.__clock = 3000000; __fake.resetPosts();')
    ctx.eval('(function(){ var el = document.getElementById("budgetMain"); el._listeners.input[0]({ target: { value: "40000" } }); })()')
    pend2 = J('__pendingTimers()')
    check(J('__fake.posts()') == [] and 160 in pend2, '[W5] 예산 입력 즉시 호출 → 160ms 디바운스 대기 (%s)' % pend2)
    ctx.eval('__runTimers(300)')
    check(J('__fake.posts()') == [{'type': 'compute'}], '[W5] 디바운스 후 Worker 요청 1회')
    w5_total = J('window.__test.state.cart.best.total')
    w5_exp = J('(function(){ var p = window.__test.buildPlan(), s = window.__test.summarizePlan(p), c = window.__test.calcCart(p); return window.__canonPlan(p, s, c).cart.best.total; })()')
    check(w5_total == w5_exp and w5_total > 0, '[W5] 40,000원 결과 %s원 = 메인 스레드 계산과 일치' % w5_total)

    # [W6] 계산 중 진행 표시: 응답을 붙잡아 두면 표시 → 응답 오면 숨김
    before_hold = J('window.__test.state.cart.best.total')
    ctx.eval('__fake.setHold(true); globalThis.__clock = 4000000; __fake.resetPosts(); window.__test.lsSet("ws_budget", "66000"); window.__test.renderAll();')
    check(J('__fake.queued()') == 1, '[W6] Worker 요청 1건 대기 중')
    check(J('document.getElementById("calcBusy").getAttribute("hidden")') is None, '[W6] 계산 중 #calcBusy 표시 (hidden 없음)')
    check(J('window.__test.state.cart.best.total') == before_hold, '[W6] 응답 전에는 직전 결과(%s원) 유지 — 메인 스레드는 안 멈춤' % before_hold)
    check(J('__fake.flush()') == 1, '[W6] Worker 응답 도착')
    check(J('window.__test.state.cart.best.total') != before_hold, '[W6] 응답 반영 후 새 결과 (%s원)' % J('window.__test.state.cart.best.total'))
    check(J('document.getElementById("calcBusy").getAttribute("hidden")') is not None, '[W6] 결과 반영 후 #calcBusy 숨김')
    ctx.eval('__fake.setHold(false)')

    # [W7] Worker 결과 = 메인 스레드 계산 100% 일치 (여러 설정)
    cases = [
        ('기본 30,000/7일/3끼/도시락4', {'ws_budget': 30000, 'ws_plan_days': 7, 'ws_meals_per_day': 3, 'ws_lunch_count': 4, 'ws_buy_rice': '0', 'ws_goal': 'budget', 'ws_plan_seed': '1'}),
        ('50,000/3일/3끼 normal', {'ws_budget': 50000, 'ws_plan_days': 3, 'ws_meals_per_day': 3, 'ws_lunch_count': 0, 'ws_buy_rice': '0', 'ws_goal': 'normal', 'ws_plan_seed': '2'}),
        ('계란 제외 50,000/7일/2끼 도시락3', {'ws_budget': 50000, 'ws_plan_days': 7, 'ws_meals_per_day': 2, 'ws_lunch_count': 3, 'ws_buy_rice': '0', 'ws_goal': 'normal', 'ws_plan_seed': '3', 'ws_excl_g_eggs': '1'}),
        ('1일 1끼 다이어트', {'ws_budget': 20000, 'ws_plan_days': 1, 'ws_meals_per_day': 1, 'ws_lunch_count': 0, 'ws_buy_rice': '0', 'ws_goal': 'diet', 'ws_plan_seed': '5'}),
        ('5일 2끼 용기 포함 + 추가 담기 + 체크 해제', {'ws_budget': 70000, 'ws_plan_days': 5, 'ws_meals_per_day': 2, 'ws_lunch_count': 4, 'ws_buy_rice': '1', 'ws_goal': 'protein', 'ws_plan_seed': '9', 'ws_buy_containers': '1', 'ws_extra_carrot': '1', 'ws_buy_eggs': '0'}),
        ('빈 식단(모든 SKU 제외)', dict({'ws_budget': 30000, 'ws_plan_days': 7, 'ws_meals_per_day': 3, 'ws_lunch_count': 4, 'ws_buy_rice': '0', 'ws_goal': 'budget', 'ws_plan_seed': '1'}, **{('ws_excl_' + k): '1' for k in sk_doc['items'].keys()})),
    ]
    all_ok = True
    for name, vals in cases:
        ctx.eval('window.__resetStore(' + json.dumps(vals) + '); globalThis.__clock += 1000000; window.__test.renderAll();')
        a = J('(function(){ var p = window.__test.state.plan, s = window.__test.state.summary, c = window.__test.state.cart; return JSON.stringify(window.__canonPlan(p, s, c)); })()')
        b = J('(function(){ var p = window.__test.buildPlan(), s = window.__test.summarizePlan(p), c = window.__test.calcCart(p); return JSON.stringify(window.__canonPlan(p, s, c)); })()')
        same = (a == b)
        if not same:
            all_ok = False
            for k in a:
                if a[k] != b.get(k):
                    print('     DIFF', name, k, str(a[k])[:160], '!=', str(b.get(k))[:160])
                    break
        else:
            print('  info Worker=메인 일치: %s · 칸 %d · %s원' % (name, len(json.loads(a)['cells']), json.loads(a)['cart']['best']['total']))
    check(all_ok, '[W7] Worker 결과 = 메인 스레드 계산 6개 설정 모두 100%% 일치 (메뉴·원가·장바구니·영양·최적화)')
    # 빈 식단 확인
    check(J('window.__test.state.plan.empty') is True and len(json.loads(J('(function(){return JSON.stringify(window.__test.state.plan.cells);})()'))) == 0,
          '[W7] 빈 식단: plan.empty=true · 칸 0')
    ctx.eval('window.__resetStore({"ws_budget":30000,"ws_plan_days":7,"ws_meals_per_day":3,"ws_lunch_count":4,"ws_buy_rice":"0","ws_goal":"budget","ws_plan_seed":"1"}); globalThis.__clock += 1000000; window.__test.renderAll();')


# ---------------------------------------------------------------- 5) 폴백 (Worker 실패)
def logic_failure_checks():
    print('== 앱 로직 C: Worker 실패 → 메인 스레드 폴백 ==')
    try:
        import quickjs
    except Exception as e:
        check(False, 'quickjs import 실패: %s' % e)
        return
    from verify_v271 import PRELUDE
    html = open(HTML_PATH, encoding='utf-8').read()
    src = _extract_main_script(html)
    rec_doc, sk_doc, data_js = _load_docs()
    wsrc = open(WORKER_PATH, encoding='utf-8').read()
    idx = src.rfind('loadData();')
    src_t = src[:idx] + HOOK + CANON_JS + src[idx:]

    # C1: Worker 생성 자체가 실패 (file:// 등)
    ctx = quickjs.Context()
    ctx.eval(PRELUDE)
    ctx.eval(TIMERS_JS)
    ctx.eval('sessionStorage.setItem("ws_intro_seen_session", "1");')
    ctx.eval('globalThis.location = { protocol: "https:", href: "https://heendungi-meal.pages.dev/" };')
    ctx.eval(FAKE_WORKER_JS.replace('__WORKER_SRC__', wsrc))
    ctx.eval('globalThis.__workerThrows = true;')
    ctx.eval('window.__EMBEDDED_DATA__ = ' + data_js + ';')
    try:
        ctx.eval('(function(){' + src_t + '})();')
        ok = True
    except Exception as e:
        ok = False
        check(False, 'Worker 생성 실패 시 앱 스크립트 오류: %s' % str(e)[:200])
    if ok:
        K = lambda js: json.loads(ctx.eval('JSON.stringify(' + js + ')'))
        check(K('window.__test.WC.enabled') is False, '[C1] Worker 생성 예외 → WC.enabled=false 폴백')
        check(K('!!(window.__test.state.plan)') is True and K('window.__test.state.cart.best.total') == 39200, '[C1] 메인 스레드 계산으로 동일 결과 39,200원')
        check(K('document.getElementById("shopList").children.length') == 16, '[C1] 폴백 렌더는 전체 패널 (장바구니 16행)')

    # C2: worker onerror → 폴백
    ctx2 = quickjs.Context()
    ctx2.eval(PRELUDE)
    ctx2.eval(TIMERS_JS)
    ctx2.eval('sessionStorage.setItem("ws_intro_seen_session", "1");')
    ctx2.eval('globalThis.location = { protocol: "https:", href: "https://heendungi-meal.pages.dev/" };')
    ctx2.eval(FAKE_WORKER_JS.replace('__WORKER_SRC__', wsrc))
    # compute 요청 때 onerror 를 부르는 가짜 Worker 로 교체
    ctx2.eval('''
      (function () {
        var Real = globalThis.Worker;
        globalThis.Worker = function (url) {
          var w = new Real(url);
          var post = w.postMessage;
          w.postMessage = function (msg) {
            if (msg && msg.type === 'compute') { if (typeof w.onerror === 'function') w.onerror({ message: 'boom' }); return; }
            post.call(w, msg);
          };
          return w;
        };
      })();
    ''')
    ctx2.eval('window.__EMBEDDED_DATA__ = ' + data_js + ';')
    try:
        ctx2.eval('(function(){' + src_t + '})();')
        L = lambda js: json.loads(ctx2.eval('JSON.stringify(' + js + ')'))
        check(L('window.__test.WC.enabled') is False and L('window.__test.WC.failed') is True, '[C2] Worker onerror → WC.failed=true 폴백')
        check(L('!!(window.__test.state.plan)') is True and L('window.__test.state.cart.best.total') == 39200, '[C2] onerror 뒤에도 메인 스레드 계산 결과 39,200원 표시')
        check(L('window.__test.state.plan.cells.length') == 21, '[C2] 폴백 결과 21칸')
    except Exception as e:
        check(False, 'C2 실행 오류: %s' % str(e)[:200])

    # C3: file:// 환경 — Worker 를 아예 만들지 않고 폴백
    ctx3 = quickjs.Context()
    ctx3.eval(PRELUDE)
    ctx3.eval(TIMERS_JS)
    ctx3.eval('sessionStorage.setItem("ws_intro_seen_session", "1");')
    ctx3.eval('globalThis.location = { protocol: "file:", href: "file:///C:/Users/me/index.html" };')
    ctx3.eval(FAKE_WORKER_JS.replace('__WORKER_SRC__', wsrc))
    ctx3.eval('__fake.resetPosts();')
    ctx3.eval('window.__EMBEDDED_DATA__ = ' + data_js + ';')
    try:
        ctx3.eval('(function(){' + src_t + '})();')
        M = lambda js: json.loads(ctx3.eval('JSON.stringify(' + js + ')'))
        check(M('window.__test.WC.enabled') is False, '[C3] file:// → Worker 사용 안 함')
        check(M('__fake.posts()') == [], '[C3] file:// 에서는 Worker 에 아무것도 보내지 않음')
        check(M('window.__test.state.cart.best.total') == 39200, '[C3] file:// 에서도 메인 스레드 계산으로 동작 (39,200원)')
    except Exception as e:
        check(False, 'C3 실행 오류: %s' % str(e)[:200])

    # C4: 서비스 워커 등록 (https + navigator.serviceWorker 가 있을 때만 1회)
    ctx4 = quickjs.Context()
    ctx4.eval(PRELUDE)
    ctx4.eval(TIMERS_JS)
    ctx4.eval('globalThis.location = { protocol: "https:", href: "https://heendungi-meal.pages.dev/" };')
    ctx4.eval('var __reg = []; globalThis.navigator = { serviceWorker: { register: function (u, o) { __reg.push([u, o]); return { then: function () { return this; }, catch: function () { return this; } }; } } };')
    ctx4.eval('window.addEventListener = function (t, fn) { (window.__ev = window.__ev || []).push([t, fn]); };')
    ctx4.eval(FAKE_WORKER_JS.replace('__WORKER_SRC__', wsrc))
    ctx4.eval('window.__EMBEDDED_DATA__ = ' + data_js + ';')
    try:
        ctx4.eval('(function(){' + src_t + '})();')
        ctx4.eval('(window.__ev || []).forEach(function (e) { if (e[0] === "load") e[1](); });')
        N = lambda js: json.loads(ctx4.eval('JSON.stringify(' + js + ')'))
        reg = N('__reg')
        check(len(reg) == 1 and reg[0][0] == 'sw.js', "[C4] load 후 navigator.serviceWorker.register('sw.js') 1회 호출")
        check(reg and reg[0][1] and reg[0][1].get('scope') == './', "[C4] SW scope './'")
    except Exception as e:
        check(False, 'C4 실행 오류: %s' % str(e)[:200])


# ---------------------------------------------------------------- 6) 라이브
def fetch(url, timeout=20, accept=None):
    headers = {'User-Agent': 'heendungi-meal-verify/2.8.0'}
    if accept:
        headers['Accept'] = accept
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, dict(r.headers), r.read()


def live_checks():
    print('== 라이브 검증 (%s) ==' % LIVE_URL)
    print('  info ' + LIVE_URL)
    ok = False
    last = None
    for attempt in range(20):
        try:
            st, hd, body = fetch(LIVE_URL + '?v=' + str(int(time.time())))
            ok = True
            break
        except Exception as e:
            last = e
            time.sleep(6)
    if not ok:
        check(False, '라이브 접속 실패: %s' % last)
        return
    text = body.decode('utf-8', 'replace')
    check(st == 200, '라이브 HTTP 200')
    check('<meta name="app-version" content="v2.8.0">' in text, '라이브 HTML v2.8.0')
    check('id="appVersionText">v2.8.0<' in text, '라이브 푸터 v2.8.0')
    check('<link rel="manifest" href="manifest.webmanifest">' in text, '라이브 HTML manifest 링크')
    check('id="calcBusy"' in text and "new Worker('worker.js')" in text, '라이브 HTML calcBusy·Worker 코드')
    check('id="introScreen"' in text, '라이브 HTML 첫인사 화면 유지')

    # manifest
    try:
        st2, hd2, b2 = fetch(LIVE_URL + 'manifest.webmanifest')
        ct = (hd2.get('Content-Type') or '')
        check(st2 == 200, 'manifest.webmanifest HTTP 200')
        check('manifest+json' in ct or 'application/json' in ct, 'manifest Content-Type (%s)' % ct)
        mf = json.loads(b2.decode('utf-8'))
        check(mf.get('name') == '흰둥이 초간단 식단' and mf.get('display') == 'standalone' and mf.get('theme_color') == '#FBF6EE',
              '라이브 manifest 내용(name·display·theme_color)')
        check(b2 == open(MANIFEST_PATH, 'rb').read(), '라이브 manifest = 로컬 파일')
    except Exception as e:
        check(False, 'manifest 요청 실패: %s' % e)

    # sw.js / worker.js
    for rel, path in (('sw.js', SW_PATH), ('worker.js', WORKER_PATH)):
        try:
            st3, hd3, b3 = fetch(LIVE_URL + rel)
            check(st3 == 200, '%s HTTP 200' % rel)
            check(b3 == open(path, 'rb').read(), '%s 라이브 = 로컬 파일' % rel)
            if rel == 'sw.js':
                check("heendungi-meal-v2.8.0" in b3.decode('utf-8', 'replace'), '라이브 sw.js CACHE_NAME heendungi-meal-v2.8.0')
                check('javascript' in (hd3.get('Content-Type') or ''), 'sw.js Content-Type javascript (%s)' % hd3.get('Content-Type'))
        except Exception as e:
            check(False, '%s 요청 실패: %s' % (rel, e))

    # 아이콘
    for fn in ICONS.keys():
        rel = 'assets/icons/' + fn
        try:
            st4, hd4, b4 = fetch(LIVE_URL + rel)
            check(st4 == 200, '%s HTTP 200' % rel)
            check('image/png' in (hd4.get('Content-Type') or ''), '%s Content-Type image/png (%s)' % (rel, hd4.get('Content-Type')))
            check(b4 == open(os.path.join(REPO, rel), 'rb').read(), '%s 라이브 = 로컬 (바이트 동일)' % rel)
        except Exception as e:
            check(False, '%s 요청 실패: %s' % (rel, e))

    # 데이터 무손상
    for rel in ('data/skus.json', 'data/recipes_core.json'):
        try:
            st5, _, b5 = fetch(LIVE_URL + rel)
            check(st5 == 200 and b5 == open(os.path.join(REPO, rel), 'rb').read(), '%s 라이브 = 로컬 (무손상)' % rel)
        except Exception as e:
            check(False, '%s 요청 실패: %s' % (rel, e))


def main():
    file_checks()
    html_checks()
    logic_fallback_checks()
    logic_worker_checks()
    logic_failure_checks()
    if '--live' in sys.argv:
        live_checks()
    print()
    if FAILS:
        print('FAILED %d checks:' % len(FAILS))
        for f in FAILS:
            print(' -', f)
        sys.exit(1)
    print('ALL CHECKS PASSED')


if __name__ == '__main__':
    main()
