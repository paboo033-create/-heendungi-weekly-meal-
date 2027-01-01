#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""흰둥이 초간단 식단 v2.7.2 검증 스크립트 — 첫인사·입장 화면(v0.2 디자인) 적용.

1) 에셋: assets/intro_loop_v02.webp(반복 애니메이션) · assets/intro_static_v02.webp(정적 대체, ≤80KB)
2) HTML/CSS: 메타·푸터 버전 v2.7.2, 첫인사 문구·버튼 3개·모달·'← 첫 화면' 버튼, prefers-reduced-motion 대체 소스
   · 가짜 로그인 입력 폼(input/form) 없음
   · 기존 데이터(data/*.json) 무변경(v2.7.1 cd87aaa 기준)
3) 앱 로직(quickjs + 가짜 DOM): 첫 방문 첫인사 표시 → 친구로 입장/친구 되기 모달 문구 → 닫기
   → [나그네로 입장하기]/나그네로 입장 → 세션 기록·앱 진입·데이터 게이트 숨김 → ← 첫 화면 복귀
   · 새 세션(세션 저장소 비움)에서는 다시 첫인사로 시작
4) --live: 라이브(https://heendungi-meal.pages.dev) HTTP 200·v2.7.2·에셋 200 확인

레이아웃(360/390 가로 overflow 0·버튼 배치·스크린샷)은 브라우저 실측으로 별도 확인한다.
"""
import json
import os
import re
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
HTML_PATH = os.path.join(REPO, 'index.html')
RECIPES_PATH = os.path.join(REPO, 'data', 'recipes_core.json')
SKUS_PATH = os.path.join(REPO, 'data', 'skus.json')
LOOP_PATH = os.path.join(REPO, 'assets', 'intro_loop_v02.webp')
STATIC_PATH = os.path.join(REPO, 'assets', 'intro_static_v02.webp')
LIVE_URL = 'https://heendungi-meal.pages.dev/'
BASE_COMMIT = 'cd87aaa'  # v2.7.1

LOGIN_TEXT = '친구 로그인·저장 기능은 아직 준비 중이에요! 지금은 가입 없이 무료로 모든 기능을 바로 쓰실 수 있어요.'
SIGNUP_TEXT = '회원가입(기기 간 저장·친구 기능)은 아직 준비 중이에요! 지금은 가입 없이 무료로 모든 기능을 바로 쓰실 수 있어요.'

FAILS = []


def check(cond, msg):
    if cond:
        print('  OK   ' + msg)
    else:
        print('  FAIL ' + msg)
        FAILS.append(msg)


def asset_checks():
    print('== 에셋 검증 ==')
    check(os.path.isfile(LOOP_PATH), 'assets/intro_loop_v02.webp 존재')
    check(os.path.isfile(STATIC_PATH), 'assets/intro_static_v02.webp 정적 대체 이미지 존재')
    if os.path.isfile(LOOP_PATH):
        src = os.path.join(os.path.dirname(os.path.dirname(REPO)), 'downloads', 'intro_v02', 'intro_loop_v02.webp')
        size = os.path.getsize(LOOP_PATH)
        check(300_000 < size < 340_000, '애니메이션 WebP 크기 원본 유지 (%d B)' % size)
        if os.path.isfile(src):
            check(open(src, 'rb').read() == open(LOOP_PATH, 'rb').read(), '애니메이션 WebP = 정행복 님 승인 원본(intro_loop_v02.webp)')
        try:
            from PIL import Image
            im = Image.open(LOOP_PATH)
            check(im.size == (540, 337), '애니메이션 WebP 540×337 (%s)' % (im.size,))
            check(getattr(im, 'n_frames', 1) > 1, '애니메이션 WebP 다중 프레임 (%d)' % getattr(im, 'n_frames', 1))
            st = Image.open(STATIC_PATH)
            check(st.size == (540, 337), '정적 이미지 540×337 비율 동일 (%s)' % (st.size,))
        except Exception as e:  # Pillow 없으면 헤더 바이트로 최소 확인
            check(open(LOOP_PATH, 'rb').read(12)[0:4] == b'RIFF' and b'WEBP' in open(LOOP_PATH, 'rb').read(16),
                  '애니메이션 WebP 시그니처 (Pillow 없음: %s)' % e)
    if os.path.isfile(STATIC_PATH):
        ssize = os.path.getsize(STATIC_PATH)
        check(ssize <= 80 * 1024, '정적 대체 이미지 80KB 이하 (%d B)' % ssize)
        check(open(STATIC_PATH, 'rb').read(16)[8:12] == b'WEBP', '정적 대체 이미지 WebP 형식')


def html_checks():
    print('== HTML·CSS 검증 ==')
    html = open(HTML_PATH, encoding='utf-8').read()
    check('<meta name="app-version" content="v2.8.0">' in html, 'meta app-version v2.8.0')
    check('id="appVersionText">v2.8.0<' in html, '푸터 버전 v2.8.0')
    check("verEl.textContent = 'v2.8.0'" in html, 'applyData 버전 표시 v2.8.0')
    # 첫인사 화면 마크업
    m = re.search(r'<section class="intro" id="introScreen".*?</section>', html, re.S)
    check(bool(m), '첫인사 화면 섹션 존재')
    intro_html = m.group(0) if m else ''
    for txt, label in [
        ('<h1 class="intro-title">흰둥이 초간단 식단</h1>', '상단 타이틀 "흰둥이 초간단 식단"'),
        ('<p class="intro-hi">어서 와!</p>', '인사 문구 "어서 와!"'),
        ('<p class="intro-sub">오늘도 맛있는 한 끼 함께할래?</p>', '인사 문구 "오늘도 맛있는 한 끼 함께할래?"'),
        ('<span class="intro-btn-title">나그네로 입장</span>', '버튼 1 "나그네로 입장"'),
        ('<span class="intro-btn-sub">가입 없이 바로 시작</span>', '부제 "가입 없이 바로 시작"'),
        ('<span class="intro-btn-title">친구로 입장</span>', '버튼 2 "친구로 입장"'),
        ('<span class="intro-btn-sub">로그인</span>', '부제 "로그인"'),
        ('<span class="intro-btn-title">친구 되기</span>', '버튼 3 "친구 되기"'),
        ('<span class="intro-btn-sub">회원가입</span>', '부제 "회원가입"'),
        ('<p class="intro-foot">식비는 가볍게, 한 끼는 든든하게</p>', '하단 문구'),
        ('src="assets/intro_loop_v02.webp"', '애니메이션 WebP <img> 연결'),
        ('media="(prefers-reduced-motion: reduce)" srcset="assets/intro_static_v02.webp"', 'reduced-motion 정적 대체 <source>'),
        ("this.src='assets/intro_static_v02.webp'", '로딩 실패 시 정적 대체 onerror'),
        ('id="introDots"', '인디케이터 점 영역'),
        ('id="introGuestBtn"', '나그네로 입장 버튼 id'),
        ('id="introLoginBtn"', '친구로 입장 버튼 id'),
        ('id="introSignupBtn"', '친구 되기 버튼 id'),
    ]:
        check(txt in intro_html, label)
    check(intro_html.count('class="intro-dot"') == 3, '인디케이터 점 3개')
    check('role="img" aria-label="장보기 · 요리 · 도시락"' in intro_html, '점 3개 = 장보기·요리·도시락 설명')
    # 가짜 로그인 폼·개인정보 입력 금지
    check('<form' not in intro_html and '<input' not in intro_html and '<textarea' not in intro_html,
          '첫인사 화면에 입력 폼·input 없음')
    mm = re.search(r'<div class="intro-modal-backdrop" id="introModal".*?</div>\s*</div>', html, re.S)
    check(bool(mm), '준비 중 안내 모달 존재')
    modal_html = mm.group(0) if mm else ''
    check('<input' not in modal_html and '<form' not in modal_html and 'type="password"' not in modal_html,
          '모달에 로그인·회원가입 입력 폼 없음')
    check('id="introModalText"' in modal_html and '>나그네로 입장하기<' in modal_html and '>닫기<' in modal_html,
          '모달에 안내 문구·[나그네로 입장하기]·[닫기] 버튼')
    check('role="dialog" aria-modal="true"' in modal_html, '모달 role=dialog aria-modal')
    # 준비 중 문구가 스크립트에 정확히 존재
    check(LOGIN_TEXT in html, '친구로 입장 안내 문구 정확히 포함')
    check(SIGNUP_TEXT in html, '친구 되기 안내 문구 정확히 포함')
    # ← 첫 화면 버튼 (상단·푸터)
    check('id="introBackTop"' in html and '>← 첫 화면</button>' in html, '상단 ← 첫 화면 버튼')
    check('id="introBackFoot"' in html and 'id="introBackFoot"' in html[html.index('id="appWrap"'):], '푸터 ← 첫 화면 버튼')
    check('ws_intro_seen_session' in html, 'sessionStorage 키 ws_intro_seen_session 사용')
    # 색감·CSS
    for css, label in [
        ('#FBF6EE', '따뜻한 크림 배경 #FBF6EE'),
        ('#B84438', '벽돌색 포인트 #B84438'),
        ('#4F2817', '진한 밤색 텍스트 #4F2817'),
        ('.intro-btn-primary', '벽돌색 풀와이드 강조 버튼 CSS'),
        ('@media (prefers-reduced-motion: reduce)', 'reduced-motion CSS 분기'),
    ]:
        check(css in html, label)
    # 기존 기능 마커 무손상
    check(html.count('class="tab-btn') == 5, '기존 메인 탭 버튼 5개 유지')
    for t in ('data-tab="plan"', 'data-tab="cart"', 'data-tab="leftover"', 'data-tab="report"', 'data-tab="setup"'):
        check(t in html, '탭 유지 ' + t)
    check('id="leftoverSafetyBanner"' in html and 'id="leftoverTabBtn"' in html, 'v2.7.1 남은 재료 탭 마커 유지')
    check('id="riceHomeToggle"' in html, 'v2.6.2 집에 쌀 있음 토글 유지')
    check('id="budgetMainApply"' in html and 'id="budgetMain"' in html, '예산 입력 유지')
    # 데이터 무변경
    try:
        import subprocess
        for rel in ('data/recipes_core.json', 'data/skus.json'):
            cur = open(os.path.join(REPO, rel), 'rb').read()
            base = subprocess.check_output(['git', 'show', BASE_COMMIT + ':' + rel], cwd=REPO)
            check(cur == base, '%s v2.7.1(%s)과 완전 동일' % (rel, BASE_COMMIT))
    except Exception as e:
        check(False, '데이터 무변경 비교 실패: %s' % e)
    # localStorage 키 목록 무변경(기존 스크립트가 쓰는 ws_ 키 그대로)
    return html


def logic_checks():
    print('== 앱 로직 검증 (quickjs + 가짜 DOM) ==')
    try:
        import quickjs
    except Exception as e:
        check(False, 'quickjs import 실패: %s' % e)
        return
    sys.path.insert(0, HERE)
    try:
        from verify_v271 import PRELUDE
    except Exception as e:
        check(False, 'verify_v271.PRELUDE import 실패: %s' % e)
        return
    html = open(HTML_PATH, encoding='utf-8').read()
    rec_doc = json.load(open(RECIPES_PATH, encoding='utf-8'))
    sk_doc = json.load(open(SKUS_PATH, encoding='utf-8'))
    m = re.search(r'<script>\n\(function \(\) \{(.*)\}\)\(\);\n</script>', html, re.S)
    check(bool(m), '메인 스크립트 추출')
    if not m:
        return
    src = m.group(1)
    hook = ("\n  window.__test = { state: state, renderAll: renderAll, activateTab: activateTab,"
            " getRecipes: function () { return RECIPES; }, getItems: function () { return ITEMS; } };\n"
            "  window.__intro = { enterApp: enterApp, showIntro: showIntro, closeIntroModal: closeIntroModal,"
            " isVisible: function () { return introVisible; },"
            " setReduced: function (v) { REDUCED_MOTION = !!v; },"
            " hasHidden: function (id) { var el = document.getElementById(id); return el ? el.getAttribute('hidden') !== null : null; },"
            " modalOpen: function () { return isIntroModalOpen(); } };\n")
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
        check(False, '앱 스크립트 실행 오류: %s' % str(e)[:400])
        return

    J = lambda js: json.loads(ctx.eval('JSON.stringify(' + js + ')'))
    # 1) 첫 방문: 첫인사 화면이 떠 있고, 데이터 로딩이 끝나도 앱 화면을 가리지 않는다
    check(J('window.__intro.isVisible()') is True, '[1] 첫 방문 introVisible = true')
    check(J('window.__intro.hasHidden("introScreen")') is False, '[1] 첫인사 화면 표시(hidden 없음)')
    check(J('window.__intro.hasHidden("appWrap")') is True, '[1] 첫 방문에는 앱 본문 숨김')
    check(J('window.__intro.hasHidden("dataGate")') is True, '[1] 첫인사 중 데이터 로딩 게이트로 덮지 않음')
    check(J('!!(window.__test && window.__test.state && window.__test.state.plan)') is True, '[1] 데이터 로딩·plan 계산은 뒤에서 정상 완료')
    check(J('window.__test.getRecipes().length') == 200, '[1] 레시피 200선 로드')
    check(J('Object.keys(window.__test.getItems()).length') == 151, '[1] SKU 151종 로드')
    check(J('Object.keys(window.__store).filter(function(k){return k.indexOf("ws_intro")===0;}).length') == 0,
          '[1] 첫 방문에는 localStorage 에 intro 키를 쓰지 않음(기존 ws_ 키 무손상)')

    # 2) 친구로 입장 → 정직한 안내 모달
    ctx.eval('document.getElementById("introLoginBtn").click()')
    check(J('window.__intro.modalOpen()') is True, '[2] 친구로 입장 클릭 → 모달 열림')
    check(ctx.eval('document.getElementById("introModalText").textContent') == LOGIN_TEXT, '[2] 친구로 입장 모달 문구 정확')
    check(J('window.__intro.isVisible()') is True, '[2] 모달만 뜨고 첫인사 화면 유지')
    ctx.eval('document.getElementById("introModalClose").click()')
    check(J('window.__intro.modalOpen()') is False, '[2] 닫기 → 모달 닫힘')

    # 3) 친구 되기 → 회원가입 준비 중 안내 모달
    ctx.eval('document.getElementById("introSignupBtn").click()')
    check(J('window.__intro.modalOpen()') is True, '[3] 친구 되기 클릭 → 모달 열림')
    check(ctx.eval('document.getElementById("introModalText").textContent') == SIGNUP_TEXT, '[3] 친구 되기 모달 문구 정확')

    # 4) 모달의 [나그네로 입장하기] → 바로 앱 진입
    ctx.eval('window.__intro.setReduced(true)')  # 테스트에서는 페이드 타이머 없이 즉시 전환 확인
    ctx.eval('document.getElementById("introModalEnter").click()')
    check(J('window.__intro.isVisible()') is False, '[4] [나그네로 입장하기] → 첫인사 종료')
    check(J('window.__intro.modalOpen()') is False, '[4] 모달 닫힘')
    check(J('window.__intro.hasHidden("introScreen")') is True, '[4] 첫인사 화면 숨김')
    check(J('window.__intro.hasHidden("appWrap")') is False, '[4] 기존 앱 본문 표시')
    check(J('window.__intro.hasHidden("dataGate")') is True, '[4] 데이터 게이트 숨김')
    check(ctx.eval('sessionStorage.getItem("ws_intro_seen_session")') == '1', '[4] sessionStorage ws_intro_seen_session = "1"')
    check(ctx.eval('localStorage.getItem("ws_intro_seen_session")') is None, '[4] localStorage 에는 기록하지 않음')

    # 5) 기존 탭·계산 그대로 동작 (나그네 입장 후)
    ctx.eval('window.__test.activateTab("leftover")')
    check(ctx.eval('sessionStorage.getItem("ws_active_tab")') == 'leftover', '[5] 탭 전환 정상(남은 재료)')
    ctx.eval('window.__test.activateTab("plan")')
    ctx.eval('window.__test.renderAll()')
    info = J('(function(){var T=window.__test;var p=T.state.plan,s=T.state.summary,c=T.state.cart;return {cells:p.cells.length,usage:Math.round(s.sum.cost),total:c.best.total,keys:c.keys.length};})()')
    print('  info 나그네 입장 후 계산: 칸 %d · 사용량 %s원 · 장바구니 %s원 · 재료 %d종' % (info['cells'], info['usage'], info['total'], info['keys']))
    check(info['cells'] == 21, '[5] 30,000/7일/3끼 기본 식단 21칸')
    check(info['total'] == 39200, '[5] 장바구니 예상 결제액 39,200원 (v2.7.1 계산과 동일)')
    check(info['keys'] == 16, '[5] 장바구니 재료 16종 (v2.7.1 계산과 동일)')

    # 6) ← 첫 화면 버튼 → 첫인사 복귀 → 다시 나그네로 입장
    ctx.eval('document.getElementById("introBackTop").click()')
    check(J('window.__intro.isVisible()') is True, '[6] 상단 ← 첫 화면 → 첫인사 복귀')
    check(J('window.__intro.hasHidden("introScreen")') is False and J('window.__intro.hasHidden("appWrap")') is True, '[6] 첫인사 표시·앱 본문 숨김')
    ctx.eval('document.getElementById("introGuestBtn").click()')
    check(J('window.__intro.isVisible()') is False and J('window.__intro.hasHidden("appWrap")') is False, '[6] 나그네로 입장 → 앱 복귀')
    ctx.eval('document.getElementById("introBackFoot").click()')
    check(J('window.__intro.isVisible()') is True, '[6] 푸터 ← 첫 화면 → 첫인사 복귀')
    ctx.eval('document.getElementById("introGuestBtn").click()')
    check(J('window.__intro.isVisible()') is False and J('window.__intro.hasHidden("appWrap")') is False, '[6] 나그네로 입장 → 앱 복귀(2)')

    # 7) 같은 세션 새로고침: sessionStorage 가 남아 있으면 첫인사 없이 바로 앱
    ctx2 = quickjs.Context()
    ctx2.eval(PRELUDE)
    ctx2.eval('window.__EMBEDDED_DATA__ = ' + data_js + ';')
    ctx2.eval('sessionStorage.setItem("ws_intro_seen_session", "1");')
    ctx2.eval('(function(){' + src_t + '})();')
    K = lambda js: json.loads(ctx2.eval('JSON.stringify(' + js + ')'))
    check(K('window.__intro.isVisible()') is False, '[7] 같은 세션 새로고침 → introVisible = false')
    check(K('window.__intro.hasHidden("introScreen")') is True, '[7] 첫인사 숨김')
    check(K('window.__intro.hasHidden("appWrap")') is False, '[7] 앱 본문 바로 표시')
    check(K('window.__intro.hasHidden("dataGate")') is True, '[7] 데이터 게이트 숨김(임베디드 데이터)')

    # 8) 새 세션 고정: sessionStorage 비우면 다시 첫인사 (위 ctx 는 1회 입장 후에도 visible=false 유지 확인)
    check(J('window.__intro.isVisible()') is False, '[8] 같은 탭 작업 중에는 첫인사가 다시 끼어들지 않음')

    # 9) reduced-motion: 페이드 타이머 없이 즉시 전환되는지 (ctx3)
    ctx3 = quickjs.Context()
    ctx3.eval(PRELUDE)
    ctx3.eval('window.__EMBEDDED_DATA__ = ' + data_js + ';')
    ctx3.eval('(function(){' + src_t + '})();')
    ctx3.eval('window.__intro.setReduced(true)')
    ctx3.eval('document.getElementById("introGuestBtn").click()')
    M = lambda js: json.loads(ctx3.eval('JSON.stringify(' + js + ')'))
    check(M('window.__intro.isVisible()') is False and M('window.__intro.hasHidden("appWrap")') is False,
          '[9] reduced-motion 에서도 나그네로 입장 즉시 전환')


def fetch(url, timeout=20):
    req = urllib.request.Request(url, headers={'User-Agent': 'heendungi-meal-verify/2.7.2'})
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
    check('id="introScreen"' in text and '나그네로 입장' in text, '라이브 HTML 에 첫인사 화면 포함')
    check('id="appVersionText">v2.8.0<' in text, '라이브 푸터 v2.8.0')
    for rel, local in (('assets/intro_loop_v02.webp', LOOP_PATH), ('assets/intro_static_v02.webp', STATIC_PATH)):
        try:
            st2, hd2, b2 = fetch(LIVE_URL + rel)
            check(st2 == 200, '%s HTTP 200' % rel)
            check('image/webp' in (hd2.get('Content-Type') or ''), '%s Content-Type image/webp (%s)' % (rel, hd2.get('Content-Type')))
            check(len(b2) == os.path.getsize(local), '%s 바이트 수가 로컬과 동일 (%d B)' % (rel, len(b2)))
            check(b2 == open(local, 'rb').read(), '%s 내용이 로컬과 동일' % rel)
        except Exception as e:
            check(False, '%s 라이브 요청 실패: %s' % (rel, e))
    for rel in ('data/skus.json', 'data/recipes_core.json'):
        try:
            st3, _, b3 = fetch(LIVE_URL + rel)
            check(st3 == 200 and b3 == open(os.path.join(REPO, rel), 'rb').read(), '%s 라이브 = 로컬 (무손상)' % rel)
        except Exception as e:
            check(False, '%s 라이브 요청 실패: %s' % (rel, e))


def main():
    asset_checks()
    html_checks()
    logic_checks()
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
