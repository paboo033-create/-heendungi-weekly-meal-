#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""흰둥이 레시피 백과 — QA P0·P1 패치(v2.9.6) · 목록 가독성 다이어트(v2.9.7) 화면 검증 (로컬 Playwright).

협업 시트 `레시피웹_QA` 의 QA-01·02·05·06·07·08·12·15 를 360/390/412px 에서 실제로 확인한다.
v2.9.7: 목록 카드는 제목 + 메타 1줄(시간·가격), 상세에 열량·단백질·재료비·시간 4종 유지.
D1 쓰기(POST)는 전혀 하지 않는다. QA-15 는 /api 응답을 가로채 지연·모의 응답으로만 검사한다.

사용법: python3 scripts/verify_qa_patch.py
(이 환경에서는 LD_LIBRARY_PATH=/workspace/tmp/pwlibs/root/usr/lib/x86_64-linux-gnu 가 필요할 수 있음)
"""
import functools
import http.server
import json
import os
import socketserver
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import build_recipes as B  # noqa: E402

FAILS = []


def check(cond, msg):
    print(('  OK   ' if cond else '  FAIL ') + msg)
    if not cond:
        FAILS.append(msg)


def start_server():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    httpd = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=REPO))
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, 'http://127.0.0.1:%d' % httpd.server_address[1]


def main():
    from playwright.sync_api import sync_playwright
    httpd, base = start_server()
    bundle = B.load_all()
    idx = B.build_index_json(bundle)['items']
    by_slug = {x['slug']: x for x in idx}
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(args=['--no-sandbox', '--disable-dev-shm-usage'])
            ctx = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                                      is_mobile=True, has_touch=True)
            page = ctx.new_page()
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))

            def cnt():
                return page.inner_text('#resultCount').strip()

            def count_line():
                return page.inner_text('.result-line').strip()

            def goto_list():
                page.goto(base + '/recipes/', wait_until='networkidle')
                page.wait_for_function("document.querySelectorAll('#recipeGrid .r-card').length > 0", timeout=15000)
                page.wait_for_timeout(120)

            def set_search(q, expect_n=None):
                page.fill('#recipeSearch', q)
                if expect_n is not None:
                    page.wait_for_function("document.getElementById('resultCount').textContent === '%d'" % expect_n, timeout=5000)
                page.wait_for_timeout(120)

            print('== QA-05/06/07 검색 정규화 · 결과 한 줄 카운트 ==')
            goto_list()
            check(count_line() == '전체 553건' and page.inner_text('#resultLabel').strip() == '전체',
                  '전체 결과 한 줄: ' + count_line())
            check(cnt() == '553', '초기 결과 553건')
            check('요리 551' not in count_line() and '영상 23' not in count_line() and '지금 ' not in page.inner_text('.result-line'),
                  '자잘한 내역·영상 수·표시 중 숫자 없음')

            set_search('계란', 78)
            n_egg = cnt()
            set_search('달걀', 78)
            n_dal = cnt()
            check(n_egg == n_dal == '78', '계란 %s건 == 달걀 %s건' % (n_egg, n_dal))
            set_search('계 란', 78)
            check(cnt() == '78', '계 란(띄어쓰기) = 78건')

            set_search('닭고기', 72)
            n_chicken = cnt()
            set_search('닭', 72)
            check(n_chicken == cnt() == '72', '닭고기 %s건 == 닭 %s건' % (n_chicken, cnt()))
            set_search('닭가슴살', 50)
            check(cnt() == '50', '닭가슴살 부위 검색은 좁게 50건')
            set_search('닭 고기', 72)
            check(cnt() == '72', '닭 고기(띄어쓰기) = 72건')

            set_search('팽이', 19)
            n_a = cnt()
            set_search('팽이버섯', 19)
            check(n_a == cnt() == '19', '팽이 == 팽이버섯 19건')
            set_search('팽이 버섯', 19)
            check(cnt() == '19', '팽이 버섯(띄어쓰기) = 19건')

            set_search('대파', 169)
            n_daepa = cnt()
            set_search('파', 169)
            check(n_daepa == cnt() == '169', '대파 == 파 169건 (파프리카 오탐 없음)')
            set_search('파프리카', 22)
            check(cnt() == '22', '파프리카 22건 (별도 유지)')

            set_search('고등어', 9)
            check(cnt() == '9' and count_line() == '검색 결과 9건', '고등어 9건 — 검색 결과 9건')
            page.click('#priceChips .cat-chip[data-price="p1"]')
            page.wait_for_function("document.getElementById('resultCount').textContent === '6'", timeout=5000)
            check(cnt() == '6' and count_line() == '검색 결과 6건', '고등어 + ~2,000원 = 6건')
            page.click('#priceChips .cat-chip[data-price="all"]')
            page.wait_for_timeout(80)

            set_search('없는메뉴xyz', 0)
            check(cnt() == '0' and count_line() == '0건' and not page.locator('#resultLabel').is_visible(),
                  '없는 메뉴: 0건 (라벨 숨김)')
            check(page.locator('#emptyState').is_visible() and '검색 결과가 없어요' in page.inner_text('#emptyState'),
                  '빈 결과 안내 표시')
            page.click('#emptyReset')
            page.wait_for_timeout(150)
            check(cnt() == '553' and count_line() == '전체 553건' and page.input_value('#recipeSearch') == '', '전체 레시피 보기 → 553건 복귀')

            # 정보 탭은 '정보 2건'으로 표시 (레시피 아님)
            page.fill('#recipeSearch', '')
            page.wait_for_timeout(100)
            page.click('#catTabs .cat-chip[data-cat="먹거리 정보"]')
            page.wait_for_timeout(150)
            check(cnt() == '2' and page.inner_text('#resultLabel').strip() == '정보' and count_line() == '정보 2건',
                  '정보 탭: 정보 2건')
            info_cards = page.locator('#recipeGrid .r-card')
            info_text = page.inner_text('#recipeGrid')
            check(info_cards.count() == 2 and '먹거리 정보' in info_text
                  and all(x not in info_text for x in ('해당 없음', 'kcal', '단백질')),
                  '정보 카드 2장 · 먹거리 정보 1줄 메타 (해당 없음·kcal·단백질 없음)')
            page.click('#catTabs .cat-chip[data-cat="all"]')
            page.wait_for_timeout(120)
            check(cnt() == '553' and count_line() == '전체 553건', '전체 탭 복귀 553건')

            print('\n== QA-01/02/06 목록 카드 간결 메타 · 상세 수치 ==')
            page.wait_for_timeout(120)
            c0 = page.locator('#recipeGrid .r-card').first
            t0 = c0.inner_text()
            e0 = by_slug['ep01-egg-rice']
            check('가열 1분 · 약 2,007원' in t0, 'HD01 카드 메타: 가열 1분 · 약 2,007원')
            check(all(x not in t0 for x in ('kcal', '단백질', '1큰술 기준', '총 약', '해당 없음', 'r-batch')),
                  'HD01 카드에 kcal·단백질·괄호 기준 없음')
            card02 = page.locator('#recipeGrid .r-card[data-slug="ep02-universal-soy-sauce"]').inner_text()
            check('약 2분 · 약 56원/1큰술' in card02 and '1배치(13큰술)' not in card02 and 'kcal' not in card02,
                  'HD02 카드 메타: 약 2분 · 약 56원/1큰술 (1배치 2번째 줄 없음)')
            set_search('전자레인지 콩나물무침', 1)
            t79 = page.locator('#recipeGrid .r-card').first.inner_text()
            e79 = by_slug['hd-079']
            check('약 8분 · 약 540원' in t79 and all(x not in t79 for x in ('kcal', '단백질', '원가')),
                  'HD79 카드 메타: 약 8분 · 약 540원 (간결 1줄)')
            set_search('')
            page.wait_for_timeout(120)
            # 첫 36장 카드: 제목 + 메타 1줄 + (영상 카드) ▶ 영상, kcal·단백질 없음
            card_text = page.inner_text('#recipeGrid')
            bad = []
            for x in idx[:36]:
                if x['kind'] != 'recipe':
                    continue
                if x.get('metaText') and x['metaText'] not in card_text:
                    bad.append(x['slug'])
            check(not bad, '첫 36장 카드 메타가 인덱스 metaText와 일치 (누락 %d)' % len(bad))
            check('kcal' not in card_text and '단백질' not in card_text and '1큰술 기준' not in card_text,
                  '첫 36장 카드에 kcal·단백질·(1큰술 기준) 없음')
            check(page.locator('#recipeGrid .r-title').first.evaluate("e => getComputedStyle(e).fontSize") == '17px',
                  '카드 제목 글자 크기 17px (v2.9.6 14.5px → v2.9.7 17px)')
            # 상세에는 4종 모두 그대로 존재 (정보 손실 없음)
            page.goto(base + '/recipes/ep01-egg-rice/', wait_until='domcontentloaded')
            page.wait_for_timeout(250)
            d1 = page.inner_text('.d-hero')
            check('481 kcal' in d1 and '12.8 g' in d1 and '약 2,007원 (추정)' in d1 and '약 3분' in d1,
                  'HD01 상세: 열량·단백질·재료비·시간 4종 유지')
            page.goto(base + '/recipes/', wait_until='networkidle')
            page.wait_for_function("document.querySelectorAll('#recipeGrid .r-card').length > 0", timeout=15000)
            page.wait_for_timeout(150)

            print('\n== QA-02 HD02 상세 기준 구분 ==')
            page.goto(base + '/recipes/ep02-universal-soy-sauce/', wait_until='domcontentloaded')
            page.wait_for_timeout(300)
            h2 = page.inner_text('.d-hero')
            check('1큰술 기준' in h2 and '1배치(13큰술) 전체 약 728원' in h2 and '182 kcal' in h2 and '단백질 2.6 g' in h2,
                  'HD02 상세: 1큰술 기준과 1배치 전체(728원·182kcal·2.6g) 구분 표시')
            check('밥숟가락·종이컵' in page.inner_text('body') and '어림값' in page.inner_text('body') and 'g/mL' in page.inner_text('body'),
                  'HD02 계량 기준(g/mL 기준 · 밥숟가락·종이컵 어림값) 명시')
            page.goto(base + '/recipes/hd-117/', wait_until='domcontentloaded')
            page.wait_for_timeout(300)
            body117 = page.inner_text('body')
            check('7/8' not in body117 and '약 1토막 (손질된 1인분 크기) (100g)' in body117,
                  'HD117 연어 7/8토막 → 약 1토막(100g) 보정')
            check('가공품 표시 확인' not in body117 and '양파 — 껍질을 벗기고 깨끗이 씻어' in body117,
                  'HD117 양파 가공품 문구 제거 · 재료 성격에 맞는 손질 문장')
            check('식용유 약 밥숟가락 반 숟가락 (5g)을 두른 팬' in body117 and '물 약 밥숟가락 2와 1/2숟가락 (30mL)을 넣고' in body117,
                  'HD117 기름·물 단계에 실제 재료명·계량 명시')
            check('계량 기준: 괄호 안 g/mL가 기준이고, 밥숟가락·종이컵은 어림값이에요.' in body117,
                  'HD117 계량 기준 문구 표시')

            print('\n== QA-08 목록 복원 (sessionStorage) ==')
            page = ctx.new_page()
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto(base + '/recipes/', wait_until='networkidle')
            page.wait_for_timeout(200)
            page.fill('#recipeSearch', '고등어')
            page.wait_for_function("document.getElementById('resultCount').textContent === '9'", timeout=5000)
            page.click('#priceChips .cat-chip[data-price="p1"]')
            page.wait_for_function("document.getElementById('resultCount').textContent === '6'", timeout=5000)
            page.wait_for_timeout(150)
            page.locator('#recipeGrid .r-card a.r-link').first.click()
            page.wait_for_load_state('domcontentloaded')
            page.wait_for_timeout(200)
            check('/recipes/' in page.url and 'recipes/' in page.url and page.url.rstrip('/').split('/')[-1].startswith('hd-'),
                  '고등어+2천원 목록 → 상세 이동 (%s)' % page.url.split('/recipes/')[-1])
            page.go_back(wait_until='load')
            page.wait_for_function("document.getElementById('resultCount') && document.getElementById('resultCount').textContent === '6'", timeout=10000)
            page.wait_for_timeout(250)
            check(page.input_value('#recipeSearch') == '고등어', '뒤로가기: 검색어 고등어 복원')
            check(page.locator('#priceChips .cat-chip[data-price="p1"]').get_attribute('aria-pressed') == 'true',
                  '뒤로가기: 금액 ~2,000원 필터 복원')
            check(cnt() == '6', '뒤로가기: 결과 6건 복원')
            check(page.locator('#recipeGrid .r-card').count() == 6, '뒤로가기: 카드 6장 렌더')

            # 더 보기로 펼친 72장 + 스크롤 위치 복원
            page.click('#priceChips .cat-chip[data-price="all"]')
            page.wait_for_timeout(100)
            page.fill('#recipeSearch', '두부')
            page.wait_for_function("document.getElementById('resultCount').textContent === '100'", timeout=5000)
            page.wait_for_timeout(100)
            page.click('#moreBtn')
            page.wait_for_function("document.querySelectorAll('#recipeGrid .r-card').length === 72", timeout=5000)
            page.evaluate("window.scrollTo(0, 900)")
            page.wait_for_timeout(260)
            page.locator('#recipeGrid .r-card a.r-link').nth(40).click()
            page.wait_for_load_state('domcontentloaded')
            page.wait_for_timeout(150)
            page.go_back(wait_until='load')
            page.wait_for_function("document.getElementById('resultCount') && document.getElementById('resultCount').textContent === '100'", timeout=10000)
            page.wait_for_timeout(450)
            n_cards = page.locator('#recipeGrid .r-card').count()
            sy = page.evaluate('window.pageYOffset')
            check(n_cards == 72, '뒤로가기: 더 보기로 펼친 카드 72장 유지 (실제 %d)' % n_cards)
            check(sy > 400, '뒤로가기: 스크롤 위치 복원 (pageYOffset=%.0f)' % sy)
            check(page.input_value('#recipeSearch') == '두부', '뒤로가기: 검색어 두부 복원')

            # 전체 보기 링크 → 상태 초기화
            page.locator('#recipeGrid .r-card a.r-link').first.click()
            page.wait_for_load_state('domcontentloaded')
            page.wait_for_timeout(150)
            page.locator('a.cta-btn.ghost[data-reset-list]').click()
            page.wait_for_load_state('networkidle')
            page.wait_for_timeout(300)
            check(page.input_value('#recipeSearch') == '' and cnt() == '553', '상세의 전체 레시피 보기 → 목록 상태 초기화 (553건)')

            # 카테고리 + 주재료 필터도 복원되는지
            page.wait_for_timeout(150)
            page.click('#catTabs .cat-chip[data-cat="국·찜·반찬"]')
            page.click('#ingChips .cat-chip[data-ing="두부"]')
            page.wait_for_function("document.getElementById('resultCount').textContent === '52'", timeout=5000)
            page.wait_for_timeout(150)
            page.locator('#recipeGrid .r-card a.r-link').first.click()
            page.wait_for_load_state('domcontentloaded')
            page.wait_for_timeout(120)
            page.go_back(wait_until='load')
            page.wait_for_function("document.getElementById('resultCount') && document.getElementById('resultCount').textContent === '52'", timeout=10000)
            page.wait_for_timeout(250)
            check(cnt() == '52'
                  and page.locator('#catTabs .cat-chip[data-cat="국·찜·반찬"]').get_attribute('aria-pressed') == 'true'
                  and page.locator('#ingChips .cat-chip[data-ing="두부"]').get_attribute('aria-pressed') == 'true',
                  '뒤로가기: 카테고리(국·찜·반찬) + 재료(두부) 필터 복원 52건')

            print('\n== QA-12 360/390/412px 카드 균형·가로 넘침 0 ==')
            for W in (360, 390, 412):
                c = browser.new_context(viewport={'width': W, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
                pg = c.new_page()
                pg.goto(base + '/recipes/', wait_until='networkidle')
                pg.wait_for_timeout(200)
                res = pg.evaluate('''() => {
                  const sw = Math.max(document.documentElement.scrollWidth, document.body.scrollWidth);
                  const iw = window.innerWidth;
                  const cards = Array.from(document.querySelectorAll('#recipeGrid .r-card'));
                  const rows = {};
                  cards.forEach(c => { const r = c.getBoundingClientRect(); const k = Math.round(r.top); (rows[k] = rows[k] || []).push({h: Math.round(r.height), slug: c.dataset.slug, vid: !c.classList.contains('r-card-novid'), foot: c.querySelector('.r-soon') ? Math.round(c.querySelector('.r-soon').getBoundingClientRect().top) : null}); });
                  const mism = [];
                  Object.values(rows).forEach(a => { if (a.length === 2 && Math.abs(a[0].h - a[1].h) > 1) mism.push(a); });
                  return {sw, iw, mism};
                }''')
                check(res['sw'] <= res['iw'], '[%dpx] 목록 가로 넘침 0 (%d/%d)' % (W, res['sw'], res['iw']))
                check(not res['mism'], '[%dpx] 첫 36장 같은 행 카드 높이 동일 (%d쌍 불일치)' % (W, len(res['mism'])))
                # 영상+글 혼합 결과(고등어: 영상 1 + 글 8)에서도 높이·footer 위치 일치
                pg.fill('#recipeSearch', '고등어')
                pg.wait_for_function("document.getElementById('resultCount').textContent === '9'", timeout=5000)
                pg.wait_for_timeout(180)
                mix = pg.evaluate('''() => {
                  const cards = Array.from(document.querySelectorAll('#recipeGrid .r-card'));
                  const rows = {};
                  cards.forEach(c => { const r = c.getBoundingClientRect(); const k = Math.round(r.top); (rows[k] = rows[k] || []).push({h: Math.round(r.height), slug: c.dataset.slug, vid: !c.classList.contains('r-card-novid'), foot: c.querySelector('.r-soon') ? Math.round(c.querySelector('.r-soon').getBoundingClientRect().top) : null}); });
                  const bad = [];
                  Object.values(rows).forEach(a => { if (a.length === 2 && (Math.abs(a[0].h - a[1].h) > 1 || Math.abs(a[0].foot - a[1].foot) > 1)) bad.push(a); });
                  const sw = Math.max(document.documentElement.scrollWidth, document.body.scrollWidth);
                  return {bad, sw, iw: window.innerWidth};
                }''')
                check(mix['sw'] <= mix['iw'], '[%dpx] 고등어 검색 가로 넘침 0' % W)
                check(not mix['bad'], '[%dpx] 영상+글 혼합 행 높이·하단 배지 위치 일치' % W)                # 상세 가로 넘침
                pg.goto(base + '/recipes/ep02-universal-soy-sauce/', wait_until='domcontentloaded')
                pg.wait_for_timeout(150)
                sw = pg.evaluate('Math.max(document.documentElement.scrollWidth, document.body.scrollWidth)')
                check(sw <= W, '[%dpx] ep02 상세 가로 넘침 0 (%d/%d)' % (W, sw, W))
                c.close()

            print('\n== QA-15 로딩 중 0 오인 방지 ==')
            c = browser.new_context(viewport={'width': 390, 'height': 844})
            pg = c.new_page()
            posts = []
            pg.on('request', lambda r: posts.append(r.method + ' ' + r.url) if (r.method in ('POST', 'PUT', 'DELETE') and '/api/' in r.url) else None)
            pending = {}

            def hold(name):
                def h(route):
                    pending[name] = route
                return h

            pg.route('**/api/likes?**', hold('likes'))
            pg.route('**/api/comments?**', hold('comments'))
            pg.route('**/api/summary', hold('summary'))
            pg.goto(base + '/recipes/ep01-egg-rice/', wait_until='domcontentloaded')
            pg.wait_for_selector('#likeBtn')
            pg.wait_for_timeout(200)
            check('likes' in pending and 'comments' in pending, '상세 API 응답 보류 상태 확인')
            v_like = pg.inner_text('#likeCount')
            v_cmt = pg.inner_text('#commentCount')
            check(v_like.strip() == '–' and v_cmt.strip() == '–',
                  '상세 로딩 중 likeCount=%r · commentCount=%r (0 아님)' % (v_like, v_cmt))
            pending.pop('likes').fulfill(status=200, content_type='application/json',
                                        body=json.dumps({'count': 0, 'liked': False}))
            pending.pop('comments').fulfill(status=200, content_type='application/json',
                                           body=json.dumps({'comments': [], 'count': 0}))
            pg.wait_for_timeout(300)
            check(pg.inner_text('#likeCount').strip() == '0' and pg.inner_text('#commentCount').strip() == '0',
                  '응답 후 서버값(0)으로 교체')
            pg.goto(base + '/recipes/', wait_until='domcontentloaded')
            pg.wait_for_timeout(200)
            pg.wait_for_selector('#recipeGrid .eng-card-bar')
            bar_txt = pg.evaluate("document.querySelector('#recipeGrid .eng-card-bar').innerText")
            check('0' not in bar_txt, '목록 카드 로딩 중 집계에 0 표시 없음 (%r)' % bar_txt.replace('\n', ' ')[:40])
            pending.pop('summary').fulfill(status=200, content_type='application/json',
                                           body=json.dumps({'likes': {'ep01-egg-rice': 2}, 'comments': {'ep01-egg-rice': 1}, 'liked': []}))
            pg.wait_for_timeout(200)
            first_bar = pg.evaluate("document.querySelector('#recipeGrid .eng-card-bar').innerText")
            check('2' in first_bar and '1' in first_bar, '목록 카드 응답 후 서버 집계 반영 (%r)' % first_bar.replace('\n', ' '))
            check(not posts, 'QA-15 테스트 중 D1 쓰기 요청 0건%s' % ((' — ' + str(posts[:3])) if posts else ''))
            c.close()

            check(not errors, '페이지 JS 오류 없음 (%s)' % ('; '.join(errors[:3]) if errors else 'OK'))
            browser.close()
    finally:
        httpd.shutdown()

    print()
    if FAILS:
        print('실패 %d건:' % len(FAILS))
        for x in FAILS:
            print('  -', x)
        sys.exit(1)
    print('QA 패치 화면 검증 전체 통과!')


if __name__ == '__main__':
    main()
