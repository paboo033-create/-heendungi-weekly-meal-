#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""흰둥이 초간단 식단 — /recipes/ 레시피 백과 (1단계 22편) 검증 스크립트.

검사 항목
  1) 생성 파일 23개 HTML + recipes.css + sitemap.xml 존재
  2) 목록 /recipes/ : 헤더·검색·카테고리 칩 5개·카드 22장·썸네일(hqdefault·lazy)·안내문·privacy 링크·CTA
  3) 상세 22편 : 브레드크럼 · youtube-nocookie 임베드(9:16) · YouTube 열기 · 재료/단계 수 · 안전 안내
                 · canonical/OG/description · 이전/다음 · JSON-LD Recipe(요리 20편만) · 정보형 2편 구성
  4) 금지/정직 표기 : 삭제된 구 17편 ID(XRedYfcZoEs)·배달 12,000원·쿠팡 링크 없음
  5) sitemap.xml 25 URL · robots.txt · _redirects(/recipes 301) · sw.js(프리캐시·오프라인 폴백) · index.html 진입 링크
  6) --live : https://heendungi-meal.pages.dev 라이브 HTTP 200 · 본문 · /recipes → /recipes/ 이동 · 썸네일 200

사용법: python3 scripts/verify_recipes.py [--live]
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import build_recipes as B  # noqa: E402

DATA_PATH = os.path.join(REPO, 'data', 'recipes_featured.json')
RECIPES_DIR = os.path.join(REPO, 'recipes')
SITEMAP_PATH = os.path.join(REPO, 'sitemap.xml')
INDEX_PATH = os.path.join(REPO, 'index.html')
SW_PATH = os.path.join(REPO, 'sw.js')
REDIRECTS_PATH = os.path.join(REPO, '_redirects')
ROBOTS_PATH = os.path.join(REPO, 'robots.txt')
BASE = 'https://heendungi-meal.pages.dev'

FAILS = []


def check(cond, msg):
    print(('  OK   ' if cond else '  FAIL ') + msg)
    if not cond:
        FAILS.append(msg)


def read(p):
    with open(p, encoding='utf-8') as f:
        return f.read()


def ld_blocks(html_text):
    out = []
    for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', html_text, re.S):
        try:
            out.append(json.loads(m.group(1)))
        except Exception as e:
            out.append({'__parse_error__': str(e), '__raw__': m.group(1)[:200]})
    return out


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch(url, follow=True, timeout=30):
    opener = urllib.request.build_opener() if follow else urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (verify-recipes)'})
    try:
        with opener.open(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode('utf-8', 'replace')


def local_checks(doc):
    items = doc['items']
    recipes = [i for i in items if i['kind'] == 'recipe']
    infos = [i for i in items if i['kind'] == 'info']
    site = doc['site_url'].rstrip('/')

    print('== 1) 데이터 · 생성 파일 ==')
    errs = B.validate(doc)
    check(not errs, 'data/recipes_featured.json 검증 (%s)' % ('오류 없음' if not errs else '; '.join(errs)))
    check(len(items) == 22 and len(recipes) == 20 and len(infos) == 2,
          '22편 = 요리 20 + 정보 2 (실제 %d = %d + %d)' % (len(items), len(recipes), len(infos)))

    htmls = [os.path.join(RECIPES_DIR, 'index.html')] + [os.path.join(RECIPES_DIR, it['slug'], 'index.html') for it in items]
    htmls += [os.path.join(RECIPES_DIR, 'recipes.css'), SITEMAP_PATH]
    missing = [os.path.relpath(p, REPO) for p in htmls if not os.path.isfile(p)]
    check(not missing, '파일 %d개 존재 (누락: %s)' % (len(htmls), missing or '없음'))
    n_html = sum(1 for p in htmls if p.endswith('.html'))
    check(n_html == 23, 'HTML 파일 23개 (목록 1 + 상세 22) — 실제 %d' % n_html)

    print('== 2) 목록 /recipes/index.html ==')
    lst = read(os.path.join(RECIPES_DIR, 'index.html'))
    check('흰둥이 레시피 백과' in lst, '헤더: 흰둥이 레시피 백과')
    check('<img class="brand-avatar" src="/assets/heendungi_apron.webp"' in lst, '헤더: 흰둥이 아바타')
    check('class="back-btn" href="/">← 식단 계산기</a>' in lst, '헤더: ← 식단 계산기 (/ 링크)')
    check('id="recipeSearch"' in lst and 'type="search"' in lst, '검색 입력창 존재')
    chip_cats = re.findall(r'class="cat-chip" type="button" data-cat="([^"]+)"', lst)
    check(chip_cats == ['all'] + doc['categories'], '카테고리 칩 5종: %s' % ', '.join(chip_cats))
    cards = re.findall(r'<article class="r-card" data-cat="([^"]+)"', lst)
    check(len(cards) == 22, '카드 22장 (실제 %d)' % len(cards))
    for it in items:
        ok = ('href="/recipes/%s/"' % it['slug']) in lst
        ok_img = ('src="https://i.ytimg.com/vi/%s/hqdefault.jpg"' % it['youtube_id']) in lst
        if not (ok and ok_img):
            check(False, '카드/썸네일 누락: %s' % it['slug'])
    check(all(('src="https://i.ytimg.com/vi/%s/hqdefault.jpg"' % it['youtube_id']) in lst for it in items),
          '카드 썸네일 22개 = https://i.ytimg.com/vi/<ID>/hqdefault.jpg')
    check(lst.count('loading="lazy" decoding="async"') == 22, '썸네일 22개 모두 loading="lazy"')
    check(lst.count('class="r-chips"') == 22, '카드마다 핵심 수치 chips')
    check(('약 %s원' % format(recipes[2]['cost_krw'], ',')) in lst, '카드 재료비 표기 예: 약 %s원' % format(recipes[2]['cost_krw'], ','))
    check('예상 가격·영양 수치는 참고용 추정치입니다. 실제 가격과 소비기한은 구매처·제품 포장을 확인하세요.' in lst, '하단 추정치 안내 문구')
    check('href="/privacy">개인정보처리방침</a>' in lst, '개인정보처리방침(/privacy) 링크')
    check(lst.count('href="/">7일 식단 자동 계산하기 →</a>') == 2, '상단·하단 CTA 2곳 (7일 식단 자동 계산하기 →)')
    check('id="recipeSearch"' in lst and 'function apply()' in lst, '검색·필터 인라인 JS 존재')
    lds = ld_blocks(lst)
    check(len(lds) == 1 and lds[0].get('@type') == 'CollectionPage' and '__parse_error__' not in lds[0], '목록 JSON-LD CollectionPage 파싱 OK')

    print('== 3) 상세 22편 ==')
    for idx, it in enumerate(items):
        h = read(os.path.join(RECIPES_DIR, it['slug'], 'index.html'))
        tag = '#%02d %s' % (it['ep'], it['slug'])
        canon = '%s/recipes/%s/' % (site, it['slug'])
        # 공통
        if '<link rel="canonical" href="%s">' % canon not in h:
            check(False, '%s canonical' % tag)
        if ('<meta property="og:title" content="%s">' % B.esc('%s · 흰둥이 레시피 백과' % it['title'])) not in h:
            check(False, '%s og:title' % tag)
        if '<meta property="og:description"' not in h or '<meta name="description"' not in h:
            check(False, '%s description' % tag)
        if ('<meta property="og:image" content="https://i.ytimg.com/vi/%s/hqdefault.jpg">' % it['youtube_id']) not in h:
            check(False, '%s og:image' % tag)
        if ('src="https://www.youtube-nocookie.com/embed/%s"' % it['youtube_id']) not in h or 'loading="lazy"' not in h:
            check(False, '%s youtube-nocookie 임베드' % tag)
        if ('href="https://www.youtube.com/shorts/%s" target="_blank" rel="noopener">▶ YouTube에서 열기</a>' % it['youtube_id']) not in h:
            check(False, '%s YouTube에서 열기' % tag)
        if 'class="breadcrumbs"' in h or not ('<nav class="crumbs"' in h and '<a href="/">홈</a>' in h and '<a href="/recipes/">레시피 백과</a>' in h):
            check(False, '%s 브레드크럼' % tag)
        if 'href="/">7일 식단 자동 계산하기 →</a>' not in h or 'href="/recipes/">전체 레시피 보기</a>' not in h:
            check(False, '%s 하단 CTA' % tag)
        # 이전/다음
        if idx > 0 and ('href="/recipes/%s/"' % items[idx - 1]['slug']) not in h:
            check(False, '%s 이전 링크' % tag)
        if idx < len(items) - 1 and ('href="/recipes/%s/"' % items[idx + 1]['slug']) not in h:
            check(False, '%s 다음 링크' % tag)
        # JSON-LD
        lds = ld_blocks(h)
        bad = [x for x in lds if '__parse_error__' in x]
        if bad:
            check(False, '%s JSON-LD 파싱 오류' % tag)
        rec = [x for x in lds if x.get('@type') == 'Recipe']
        bc = [x for x in lds if x.get('@type') == 'BreadcrumbList']
        if not bc or len(bc[0].get('itemListElement', [])) != 3:
            check(False, '%s BreadcrumbList' % tag)
        if it['kind'] == 'recipe':
            if len(rec) != 1:
                check(False, '%s Recipe JSON-LD 없음' % tag)
                continue
            r = rec[0]
            ok = (r.get('name') == it['title'] and len(r.get('recipeIngredient', [])) == len(it['ingredients'])
                  and len(r.get('recipeInstructions', [])) == len(it['steps'])
                  and r.get('nutrition', {}).get('calories') == '%s kcal' % B.num_text(it['kcal'])
                  and r.get('nutrition', {}).get('proteinContent') == '%s g' % B.num_text(it['protein_g'])
                  and r.get('recipeCategory') == it['category'] and r.get('image') == ['https://i.ytimg.com/vi/%s/hqdefault.jpg' % it['youtube_id']]
                  and r.get('url') == canon and 'totalTime' in r)
            if not ok:
                check(False, '%s Recipe JSON-LD 필드' % tag)
            # 재료·단계가 HTML 본문에도 그대로
            if any(B.esc(x['name']) not in h or B.esc(x['amount']) not in h for x in it['ingredients']):
                check(False, '%s 재료 본문 누락' % tag)
            if any(B.esc(s) not in h for s in it['steps']):
                check(False, '%s 조리 단계 본문 누락' % tag)
            if any(B.esc(s) not in h for s in it['safety']):
                check(False, '%s 안전 안내 본문 누락' % tag)
            if '보관 · 안전 안내' not in h or '재료 · 계량' not in h or '만드는 법' not in h:
                check(False, '%s 섹션 제목' % tag)
        else:
            if rec:
                check(False, '%s 정보형인데 Recipe JSON-LD가 있음' % tag)
            if '정보형' not in h or '재료 · 계량' in h or '만드는 법' in h:
                check(False, '%s 정보형 구성' % tag)
            for sec in it['info_sections']:
                if B.esc(sec['heading']) not in h:
                    check(False, '%s 정보 섹션 %s' % (tag, sec['heading']))
                for row in sec['items']:
                    if B.esc(row['title']) not in h or B.esc(row['desc']) not in h:
                        check(False, '%s 정보 항목 %s' % (tag, row['title']))
            if any(B.esc(s) not in h for s in it['notes']):
                check(False, '%s 정보형 안내 문구' % tag)
    print('  → 22편 개별 항목 검사 완료')

    print('== 4) 금지/정직 표기 ==')
    all_html = '\n'.join(read(p) for p in htmls if p.endswith('.html'))
    check('XRedYfcZoEs' not in all_html, '삭제된 구 17편 ID(XRedYfcZoEs) 미사용')
    check('배달 12,000원' not in all_html and '배달 12000원' not in all_html, '배달 가격 특정 숫자(12,000원) 미표기')
    check('link.coupang' not in all_html and 'coupang.com' not in all_html, '쿠팡 URL 미삽입')
    check(all_html.count('(추정)') >= 20, '재료비 (추정) 표기')
    css = read(os.path.join(RECIPES_DIR, 'recipes.css'))
    check('aspect-ratio: 9 / 16' in css, '임베드 9:16 반응형 컨테이너 CSS')
    check('repeat(2, minmax(0, 1fr))' in css and 'repeat(3, minmax(0, 1fr))' in css and 'repeat(4, minmax(0, 1fr))' in css, '카드 그리드 2·3·4열 CSS')
    check('overflow-x' in css or 'min-width: 0' in css, '가로 넘침 방지 CSS')

    print('== 5) sitemap · robots · _redirects · sw.js · index.html ==')
    tree = ET.parse(SITEMAP_PATH)
    ns = {'s': 'http://www.sitemaps.org/schemas/sitemap/0.9'}
    locs = [el.text for el in tree.getroot().findall('s:url/s:loc', ns)]
    want = [site + '/', site + '/privacy', site + '/recipes/'] + ['%s/recipes/%s/' % (site, it['slug']) for it in items]
    check(locs == want, 'sitemap URL %d개 = 홈+privacy+/recipes/+상세 22' % len(locs))
    check(os.path.isfile(ROBOTS_PATH) and 'Sitemap: %s/sitemap.xml' % site in read(ROBOTS_PATH), 'robots.txt + Sitemap 줄')
    rd = read(REDIRECTS_PATH)
    check('/privacy.html /privacy 200' in rd, '_redirects 기존 privacy 리라이트 유지')
    check('/recipes /recipes/ 301' in rd, '_redirects /recipes → /recipes/ 301')
    sw = read(SW_PATH)
    check("'./recipes/index.html'" in sw and "'./recipes/recipes.css'" in sw, 'sw.js 프리캐시에 ./recipes/index.html · recipes.css')
    check("CACHE_NAME = 'heendungi-meal-v2.8.1'" in sw, 'sw.js CACHE_NAME v2.8.1 유지')
    check("caches.match('./recipes/index.html')" in sw, 'sw.js 오프라인 레시피 하위 페이지 → 레시피 목록 폴백')
    idx = read(INDEX_PATH)
    check('<a class="intro-recipe-link" href="/recipes/">🍲 레시피 백과 구경하기 →</a>' in idx, 'index.html 인트로에 레시피 백과 링크')
    check('<a class="intro-recipe-link" href="/recipes/">🍲 레시피 백과</a>' in idx, 'index.html 앱 상단 바에 레시피 백과 링크')
    check('<a class="app-foot-link" href="/privacy">개인정보처리방침</a>' in idx, 'index.html 푸터 privacy 링크 유지')
    check('id="appVersionText">v2.8.1<' in idx and '<meta name="app-version" content="v2.8.1">' in idx, 'index.html 버전 v2.8.1 유지')


def live_checks(doc):
    items = doc['items']
    print('== 6) 라이브 검증 (https://heendungi-meal.pages.dev) ==')
    st, hdr, body = fetch(BASE + '/')
    check(st == 200 and '흰둥이 초간단 식단' in body, '홈 / HTTP %d' % st)
    check('href="/recipes/"' in body, '홈에 /recipes/ 링크 노출')
    st, hdr, body = fetch(BASE + '/recipes/')
    check(st == 200 and '흰둥이 레시피 백과' in body and 'id="recipeSearch"' in body, '/recipes/ HTTP %d · 목록 본문' % st)
    st2, hdr2, _ = fetch(BASE + '/recipes', follow=False)
    check(st2 in (301, 308) and hdr2.get('Location', '').endswith('/recipes/'), '/recipes → %d %s' % (st2, hdr2.get('Location')))
    st, hdr, body = fetch(BASE + '/recipes/recipes.css')
    check(st == 200 and 'aspect-ratio: 9 / 16' in body, '/recipes/recipes.css HTTP %d' % st)
    for slug in ('ep03-soft-tofu-egg-custard', 'ep17-shrimp-zucchini-rice-bowl', 'ep05-cvs-new-releases', 'ep08-empty-stomach-foods'):
        st, hdr, body = fetch('%s/recipes/%s/' % (BASE, slug))
        it = next(i for i in items if i['slug'] == slug)
        check(st == 200 and B.esc(it['title']) in body and ('embed/%s' % it['youtube_id']) in body, '/recipes/%s/ HTTP %d' % (slug, st))
    # 22편 전부 200 + canonical 확인
    bad = []
    for it in items:
        st, hdr, body = fetch('%s/recipes/%s/' % (BASE, it['slug']), timeout=20)
        if st != 200 or ('rel="canonical" href="%s/recipes/%s/"' % (doc['site_url'].rstrip('/'), it['slug'])) not in body:
            bad.append('%s:%d' % (it['slug'], st))
    check(not bad, '상세 22편 HTTP 200 + canonical (%s)' % (', '.join(bad) if bad else '모두 OK'))
    st, hdr, body = fetch(BASE + '/sitemap.xml')
    check(st == 200 and '<loc>%s/recipes/</loc>' % doc['site_url'].rstrip('/') in body, '/sitemap.xml HTTP %d' % st)
    st, hdr, body = fetch(BASE + '/sw.js')
    check(st == 200 and './recipes/' in body and "heendungi-meal-v2.8.1" in body, '/sw.js HTTP %d · recipes 프리캐시' % st)
    bad = []
    for it in items:
        st, hdr, _ = fetch('https://i.ytimg.com/vi/%s/hqdefault.jpg' % it['youtube_id'], timeout=20)
        if st != 200:
            bad.append('%s:%d' % (it['youtube_id'], st))
    check(not bad, '유튜브 썸네일 22개 HTTP 200 (%s)' % (', '.join(bad) if bad else '모두 OK'))
    # JSON-LD 라이브 파싱 (대표 + 전편 Recipe)
    bad = []
    for it in items:
        st, hdr, body = fetch('%s/recipes/%s/' % (BASE, it['slug']), timeout=20)
        lds = ld_blocks(body)
        rec = [x for x in lds if x.get('@type') == 'Recipe']
        if it['kind'] == 'recipe' and len(rec) != 1:
            bad.append(it['slug'])
        if it['kind'] == 'info' and rec:
            bad.append(it['slug'])
    check(not bad, '라이브 JSON-LD Recipe 20편 + 정보형 2편 제외 (%s)' % (', '.join(bad) if bad else 'OK'))


def main():
    live = '--live' in sys.argv
    with open(DATA_PATH, encoding='utf-8') as f:
        doc = json.load(f)
    local_checks(doc)
    if live:
        live_checks(doc)
    print()
    if FAILS:
        print('실패 %d건:' % len(FAILS))
        for x in FAILS:
            print('  -', x)
        sys.exit(1)
    print('전체 통과!%s' % (' (로컬 + 라이브)' if live else ' (로컬)'))


if __name__ == '__main__':
    main()
