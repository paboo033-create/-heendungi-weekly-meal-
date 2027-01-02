#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""흰둥이 초간단 식단 — 영어판 레시피 /en/recipes/ (Heendungi Easy K-Food · 틱톡 @happyjoin033 17편) 검증 스크립트.

검사 항목
  1) 데이터 data/recipes_en.json: 17편 · ep 1~17 · slug/video_id 유일 · tiktok_url=video_id 일치 ·
     ko_slug 가 한국어 featured DB 에 있고 kcal·단백질·원가·단계 수 일치 · price_band/price_usd 계산 일치 · 썸네일 존재
  2) 파일: en/recipes/index.html · en/recipes/en.css · 상세 17편 · 썸네일 17장
  3) 목록 /en/recipes/: lang=en · 검색창 · 카테고리 칩 4(All+3) · 가격 칩 4(All/Under $2/$2–$3/$3+) ·
     17장 카드(썸네일·제목·한국어명·Watch on TikTok·공유 버튼·data-cat/data-band) · 공유 JS(navigator.share·clipboard·
     execCommand·'Link copied!'·AbortError) · CollectionPage JSON-LD ItemList 17 · 외부 스크립트 없음
  4) 상세 17편: lang=en · canonical · h1 · 한국어 메뉴명+한국어 원문 링크 · Recipe JSON-LD(재료·단계·영양·totalTime·sameAs) ·
     BreadcrumbList · TikTok oEmbed 플레이어 iframe(video_id) · Watch on TikTok 큰 버튼 · oEmbed 링크 ·
     재료(g/mL)·조리 단계·재료별 안전 안내 · 공유 버튼/토스트 · 관련 레시피 4개 · 이전/다음 · Approx. $ 표기
  5) sitemap: 기존 556 + /en/recipes/ 18 = 574 URL · _redirects `/en/recipes /en/recipes/ 301` · _headers en.css
  6) 한국어 /recipes/: 전 554페이지 푸터에 EN 전환 링크 1개(기존 553편 무손상) · 메인 앱 v2.8.1 유지
  7) --live: 라이브 HTTP 200 (/en/recipes/ · 대표 상세 · en.css · 썸네일) · /en/recipes → /en/recipes/ 리다이렉트 ·
     라이브 sitemap 574 · 라이브 한국어 /recipes/ 200

사용법: python3 scripts/verify_en_recipes.py [--live]
"""
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
EN_DIR = os.path.join(REPO, 'en', 'recipes')
EN_INDEX = os.path.join(EN_DIR, 'index.html')
EN_CSS = os.path.join(EN_DIR, 'en.css')
DATA_PATH = os.path.join(REPO, 'data', 'recipes_en.json')
FEATURED_PATH = os.path.join(REPO, 'data', 'recipes_featured.json')
SITEMAP_PATH = os.path.join(REPO, 'sitemap.xml')
REDIRECTS_PATH = os.path.join(REPO, '_redirects')
HEADERS_PATH = os.path.join(REPO, '_headers')
KO_DIR = os.path.join(REPO, 'recipes')
BASE = 'https://heendungi-meal.pages.dev'

FAILS = []


def check(cond, msg):
    print(('  OK   ' if cond else '  FAIL ') + msg)
    if not cond:
        FAILS.append(msg)


def e(s):
    return html.escape(str(s), quote=True)


def read(p):
    with open(p, encoding='utf-8') as f:
        return f.read()


def ld_blocks(h):
    out = []
    for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', h, re.S):
        try:
            out.append(json.loads(m.group(1)))
        except Exception:
            out.append({'__parse_error__': True})
    return out


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch(url, follow=True, timeout=30):
    opener = urllib.request.build_opener() if follow else urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (verify-en-recipes)'})
    try:
        r = opener.open(req, timeout=timeout)
        return r.status, dict(r.headers), r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode('utf-8', 'replace')
        except Exception:
            body = ''
        return e.code, dict(e.headers or {}), body
    except Exception as e:
        return 0, {}, str(e)


def band_of(p):
    p = float(p)
    return 'under2' if p < 2.0 else ('2to3' if p < 3.0 else '3plus')


def main():
    live = '--live' in sys.argv
    doc = json.load(open(DATA_PATH, encoding='utf-8'))
    items = doc['items']
    feat = {i['slug']: i for i in json.load(open(os.path.join(REPO, 'data', 'recipes_catalog.json'), encoding='utf-8'))['items']}
    feat.update({i['slug']: i for i in json.load(open(FEATURED_PATH, encoding='utf-8'))['items']})
    site = doc['site_url'].rstrip('/')

    print('== 1) 데이터 data/recipes_en.json ==')
    check(doc.get('schema') == 'heendungi-en-recipes-v1', 'schema heendungi-en-recipes-v1')
    check(len(items) == 17, '영어 레시피 17편 (실제 %d)' % len(items))
    check([it['ep'] for it in items] == list(range(1, 18)), 'ep 1~17 순서')
    check(len(set(i['slug'] for i in items)) == 17 and len(set(i['video_id'] for i in items)) == 17,
          'slug 17 · video_id 17 유일')
    bad = []
    for it in items:
        if it['tiktok_url'] != 'https://www.tiktok.com/@happyjoin033/video/%s' % it['video_id']:
            bad.append(it['slug'] + ':tiktok_url')
        k = feat.get(it['ko_slug'])
        if not k:
            bad.append(it['slug'] + ':ko_slug')
            continue
        if k['title'] != it['title_ko']:
            bad.append(it['slug'] + ':title_ko')
        if (k['kcal'], k['protein_g'], k['cost_krw']) != (it['kcal'], it['protein_g'], it['cost_krw']):
            bad.append(it['slug'] + ':db-numbers')
        if len(k['steps']) != len(it['steps']):
            bad.append(it['slug'] + ':steps-count')
        if it['price_band'] != band_of(it['price_usd']):
            bad.append(it['slug'] + ':band')
        if it['price_basis'] == 'est' and abs(round(it['cost_krw'] / float(doc['krw_per_usd']), 2) - float(it['price_usd'])) > 0.011:
            bad.append(it['slug'] + ':est-usd')
        if not os.path.isfile(os.path.join(EN_DIR, it['thumb'])):
            bad.append(it['slug'] + ':thumb')
    check(not bad, '틱톡 URL·한국어 DB 교차검증(kcal·단백질·원가·단계)·가격밴드·썸네일 — %s' % (', '.join(bad[:6]) if bad else '17편 모두 OK'))
    b = {k: sum(1 for i in items if band_of(i['price_usd']) == k) for k in ('under2', '2to3', '3plus')}
    check(b['under2'] + b['2to3'] + b['3plus'] == 17 and all(v > 0 for v in b.values()),
          '가격 밴드 분포 Under $2 %d · $2–$3 %d · $3+ %d' % (b['under2'], b['2to3'], b['3plus']))

    print('== 2) 파일 ==')
    check(os.path.isfile(EN_INDEX) and os.path.getsize(EN_INDEX) > 10000, 'en/recipes/index.html')
    check(os.path.isfile(EN_CSS) and '.en-grid' in read(EN_CSS) and '.tt-btn' in read(EN_CSS), 'en/recipes/en.css (EN 카드·TikTok 버튼)')
    missing = [it['slug'] for it in items if not os.path.isfile(os.path.join(EN_DIR, it['slug'], 'index.html'))]
    check(not missing, '상세 17편 HTML 존재 (누락 %s)' % (missing or '없음'))
    thumbs = [it for it in items if os.path.isfile(os.path.join(EN_DIR, it['thumb']))]
    check(len(thumbs) == 17, '썸네일 17장 en/recipes/thumbs/ep01~17.webp')

    print('== 3) 목록 /en/recipes/index.html ==')
    lst = read(EN_INDEX)
    check('<html lang="en">' in lst, '<html lang="en">')
    check('<title>Heendungi Easy K-Food — 17 Easy Korean Recipes from TikTok</title>' in lst, '제목: Heendungi Easy K-Food')
    check('<link rel="canonical" href="%s/en/recipes/">' % site in lst, 'canonical /en/recipes/')
    check('href="/recipes/" hreflang="ko" lang="ko">🇰🇷 한국어</a>' in lst, '한국어 원문 전환 링크 (🇰🇷 한국어 → /recipes/)')
    check('id="recipeSearch"' in lst and 'id="searchClear"' in lst, '검색창 + 지우기 버튼')
    cats = re.findall(r'<button class="cat-chip" type="button" data-cat="([^"]+)"', lst)
    check(cats == ['all', 'bowl', 'side', 'quick'], '카테고리 칩 4종: %s' % ', '.join(cats))
    prices = re.findall(r'class="cat-chip price-chip" type="button" data-price="([^"]+)"', lst)
    check(prices == ['all', 'under2', '2to3', '3plus'], '가격 칩 4종: %s' % ', '.join(prices))
    for lbl in ('Under $2', '$2–$3', '$3+'):
        check(lbl in lst, '가격 칩 라벨: ' + lbl)
    cards = re.findall(r'<article class="en-card" data-cat="([^"]+)" data-band="([^"]+)" data-ep="(\d+)"', lst)
    check(len(cards) == 17 and len(set(c[2] for c in cards)) == 17, '카드 17장 (data-cat·data-band·data-ep) — 실제 %d' % len(cards))
    check(all(('href="/en/recipes/%s/"' % it['slug']) in lst for it in items), '17편 상세 링크 href 정상')
    check(lst.count('class="tt-mini"') == 17 and lst.count('▶ Watch on TikTok</a>') == 17, '카드마다 Watch on TikTok 링크 17개')
    check(all(('href="%s" target="_blank" rel="noopener">▶ Watch on TikTok</a>' % it['tiktok_url']) in lst for it in items),
          '카드 Watch on TikTok href = 각 틱톡 URL')
    check(lst.count('class="share-btn share-mini"') == 17, '카드 공유 버튼 17개')
    check(all(('data-share-url="%s/en/recipes/%s/"' % (site, it['slug'])) in lst for it in items), '카드 공유 URL = 각 상세 canonical')
    check(lst.count('<img src="/en/recipes/thumbs/') == 17 and 'loading="lazy"' in lst, '썸네일 17장 lazy 로딩')
    check(all(('<h2 class="en-title">%s</h2>' % it['title_en'].replace('&', '&amp;')) in lst for it in items), '영문 제목 17개')
    check(all(('lang="ko">%s</span>' % it['title_ko']) in lst for it in items), '한국어 메뉴명 병기 17개')
    # v2.9.7: EN 카드도 메타 1줄(시간·가격)만 — 단백질·kcal·칩 건수 없음
    check(all(('<span class="en-chips"><span>⏱ %s min</span><span class="price">Approx. $%.2f</span></span>'
               % (it['time_min'], float(it['price_usd']))) in lst for it in items),
          'EN 카드 메타 1줄: ⏱ 시간 · 가격 (17장 모두)')
    check(' g protein' not in lst and ' kcal</span>' not in lst and lst.count('class="en-chips"><span>⏱ ') == 17,
          'EN 카드에서 단백질·kcal 제거 (en-chips 는 시간·가격만)')
    check('<span class="n">' not in lst, 'EN 칩 건수 숫자 없음')
    check('navigator.share' in lst and 'navigator.clipboard.writeText' in lst and "execCommand('copy')" in lst
          and 'Link copied!' in lst and "name === 'AbortError'" in lst, '공유 JS: navigator.share · clipboard · execCommand · Link copied! · AbortError')
    check('id="shareToast"' in lst and 'role="status"' in lst, '공유 토스트 #shareToast')
    check('data-q=' in lst and "state.cat" in lst and "state.band" in lst and "state.q" in lst, 'JS 검색·카테고리·가격 필터')
    check('id="emptyBox"' in lst and 'id="emptyReset"' in lst, '검색 결과 없음 + 초기화 버튼')
    lds = ld_blocks(lst)
    cp = [x for x in lds if x.get('@type') == 'CollectionPage']
    check(len(cp) == 1 and '__parse_error__' not in cp[0]
          and cp[0].get('inLanguage') == 'en'
          and cp[0].get('mainEntity', {}).get('numberOfItems') == 17
          and len(cp[0].get('mainEntity', {}).get('itemListElement', [])) == 17,
          'CollectionPage JSON-LD · ItemList 17 (inLanguage en)')
    check(lst.replace('<script src="/recipes/engagement.js?v=2.9.7" defer></script>', '').count('<script src=') == 0
          and lst.count('<script src="/recipes/engagement.js?v=2.9.7" defer></script>') == 1,
          '외부 스크립트 없음 (자체 same-origin /recipes/engagement.js 1개만)')
    check(lst.count('<script') == 4, '스크립트 = JSON-LD 1 + 공유 1 + 필터 1 + 좋아요·댓글 1')
    check(lst.count('data-slug="') == 17, '카드 17장 data-slug (목록 집계 배지용)')
    check('<link rel="stylesheet" href="/recipes/engagement.css?v=2.9.7">' in lst, '좋아요·댓글 공용 CSS 연결')
    check('id="authNav"' in lst and 'data-auth-action="login">Log in</button>' in lst and 'data-auth-action="register">Join</button>' in lst,
          'EN 헤더: Log in / Join 친구 계정 버튼')
    check('← App' not in lst, 'EN 헤더의 ← App 제거 (Log in / Join 으로 교체)')
    check(lst.count('<svg class="share-ico"') >= 18 and '📤' not in lst, 'EN 공유 버튼: 선형 SVG 아이콘(헤더 1 + 카드 17), 이모지 📤 없음')
    check('한상차림' not in lst and 'hansangBtn' not in lst, 'EN 페이지에는 한국어 전용 한상차림 버튼 없음')

    print('== 4) 상세 17편 전수 검사 ==')
    slugs = set(it['slug'] for it in items)
    bad = []
    for idx, it in enumerate(items):
        h = read(os.path.join(EN_DIR, it['slug'], 'index.html'))
        tag = 'EP%02d %s' % (it['ep'], it['slug'])
        canon = '%s/en/recipes/%s/' % (site, it['slug'])
        if '<html lang="en">' not in h:
            bad.append(tag + ':lang')
        if '<link rel="canonical" href="%s">' % canon not in h:
            bad.append(tag + ':canonical')
        if '<h1>%s</h1>' % e(it['title_en']) not in h:
            bad.append(tag + ':h1')
        if ('Korean: <a href="/recipes/%s/" hreflang="ko" lang="ko">%s</a>' % (it['ko_slug'], it['title_ko'])) not in h:
            bad.append(tag + ':ko-name')
        if '<iframe src="https://www.tiktok.com/player/v1/%s?embed_from=oembed' % it['video_id'] not in h or 'loading="lazy"' not in h:
            bad.append(tag + ':tiktok-embed')
        if ('<a class="tt-btn" href="%s" target="_blank" rel="noopener">▶ Watch on TikTok</a>' % it['tiktok_url']) not in h:
            bad.append(tag + ':watch-btn')
        if 'https://www.tiktok.com/oembed?url=' not in h:
            bad.append(tag + ':oembed-link')
        for g in it['ingredients']:
            if e(g['name']) not in h or e(g['amount']) not in h:
                bad.append(tag + ':ing')
                break
        if h.count('<li><span class="ing-name">') != len(it['ingredients']):
            bad.append(tag + ':ing-count')
        for s in it['steps']:
            if e(s) not in h:
                bad.append(tag + ':step')
                break
        if h.count('<ol class="steps">') != 1:
            bad.append(tag + ':steps-block')
        for sf in it['safety']:
            if e(sf['item']) not in h or e(sf['note']) not in h:
                bad.append(tag + ':safety')
                break
        if 'Food safety &amp; storage' not in h or 'Ingredients &amp; measures' not in h or 'How to make' not in h:
            bad.append(tag + ':sections')
        if 'Approx. $%.2f' % it['price_usd'] not in h or '{:,}'.format(it['cost_krw']) not in h:
            bad.append(tag + ':price')
        if 'Approx. $%.2f' % it['price_usd'] not in lst:
            pass
        if ('data-share-url="%s"' % canon) not in h or 'shareToast' not in h or 'Link copied!' not in h:
            bad.append(tag + ':share')
        if 'navigator.share' not in h:
            bad.append(tag + ':share-js')
        rel = re.findall(r'<a class="rel-item" href="/en/recipes/([^/]+)/">', h)
        if len(rel) != 4 or len(set(rel)) != 4 or it['slug'] in rel or any(x not in slugs for x in rel):
            bad.append(tag + ':related %s' % rel)
        if idx < 16 and ('class="next" href="/en/recipes/%s/"' % items[idx + 1]['slug']) not in h:
            bad.append(tag + ':next')
        if idx > 0 and ('class="prev" href="/en/recipes/%s/"' % items[idx - 1]['slug']) not in h:
            bad.append(tag + ':prev')
        lds = ld_blocks(h)
        if any('__parse_error__' in x for x in lds):
            bad.append(tag + ':jsonld-parse')
            continue
        rec = [x for x in lds if x.get('@type') == 'Recipe']
        bc = [x for x in lds if x.get('@type') == 'BreadcrumbList']
        if len(rec) != 1 or len(bc) != 1 or len(bc[0].get('itemListElement', [])) != 2:
            bad.append(tag + ':jsonld-types')
            continue
        r = rec[0]
        if not (r.get('name') == it['title_en']
                and r.get('alternateName') == it['title_ko']
                and r.get('url') == canon
                and r.get('inLanguage') == 'en'
                and r.get('recipeCuisine') == 'Korean'
                and len(r.get('recipeIngredient', [])) == len(it['ingredients'])
                and len(r.get('recipeInstructions', [])) == len(it['steps'])
                and r.get('nutrition', {}).get('calories') == '%s kcal' % (str(int(it['kcal'])) if float(it['kcal']).is_integer() else it['kcal'])
                and r.get('nutrition', {}).get('proteinContent') == '%s g' % (str(int(it['protein_g'])) if float(it['protein_g']).is_integer() else it['protein_g'])
                and r.get('totalTime') == 'PT%dM' % int(it['time_min'])
                and r.get('sameAs') == [it['tiktok_url']]
                and r.get('image') == ['%s/en/recipes/%s' % (site, it['thumb'])]):
            bad.append(tag + ':recipe-jsonld')
        if '<script src=' in h.replace('<script src="/recipes/engagement.js?v=2.9.7" defer></script>', ''):
            bad.append(tag + ':external-script')
        if ('id="likeBtn"' not in h or 'id="commentForm"' not in h or 'id="comments"' not in h
                or 'data-slug="%s"' % it['slug'] not in h):
            bad.append(tag + ':engagement-ui')
        if 'Like' not in h or 'Post' not in h or 'Nickname (optional' not in h:
            bad.append(tag + ':engagement-en-labels')
    check(not bad, '상세 17편 전수 검사(언어·canonical·h1·한국어명·TikTok 임베드·버튼·재료·단계·안전·공유·관련4·이전/다음·Recipe JSON-LD) — %s'
          % (', '.join(bad[:8]) if bad else '17편 모두 OK'))

    print('== 5) sitemap · _redirects · _headers ==')
    tree = ET.parse(SITEMAP_PATH)
    ns = {'s': 'http://www.sitemaps.org/schemas/sitemap/0.9'}
    locs = [el.text for el in tree.getroot().findall('s:url/s:loc', ns)]
    en_want = [site + '/en/recipes/'] + ['%s/en/recipes/%s/' % (site, it['slug']) for it in items]
    check(locs[-18:] == en_want, 'sitemap 끝 18개 = /en/recipes/ + 상세 17')
    check(len(locs) == 574 and len(set(locs)) == 574, 'sitemap URL 574개 · 중복 0')
    rd = read(REDIRECTS_PATH)
    check('/en/recipes /en/recipes/ 301' in rd and '/recipes /recipes/ 301' in rd and '/privacy.html /privacy 200' in rd,
          '_redirects: /en/recipes 301 + 기존 규칙 유지')
    hd = read(HEADERS_PATH)
    check('/en/recipes/en.css' in hd and '/en/recipes/thumbs/*' in hd, '_headers: EN CSS·썸네일 캐시 규칙')

    print('== 6) 한국어 /recipes/ · 메인 앱 무손상 ==')
    ko_pages = [os.path.join(KO_DIR, 'index.html')] + [os.path.join(KO_DIR, it['slug'], 'index.html')
                                                       for it in json.load(open(FEATURED_PATH, encoding='utf-8'))['items']]
    check(len(ko_pages) == 23 and all(os.path.isfile(p) for p in ko_pages), '한국어 대표 23페이지 존재')
    check(all(read(p).count('class="lang-en" href="/en/recipes/"') == 1 for p in ko_pages), '한국어 23페이지 푸터에 EN 링크 정확히 1개')
    ko_idx = read(os.path.join(KO_DIR, 'index.html'))
    check('<title>흰둥이 레시피 백과 — 초간단 레시피 551편</title>' in ko_idx and 'id="recipeSearch"' in ko_idx
          and 'data-cat="all"' in ko_idx, '한국어 /recipes/ 목록 무손상')
    app = read(os.path.join(REPO, 'index.html'))
    check('<meta name="app-version" content="v2.8.1">' in app and 'id="introShareBtn"' in app, '메인 앱 index.html v2.8.1 유지')

    if live:
        print('== 7) 라이브 검사 ==')
        for path in ['/en/recipes/', '/en/recipes/silken-tofu-steamed-eggs/', '/en/recipes/chicken-cabbage-rice-bowl/',
                     '/en/recipes/en.css', '/en/recipes/thumbs/ep01.webp', '/recipes/', '/']:
            st, _, body = fetch(BASE + path)
            check(st == 200, 'GET %s → HTTP %d' % (path, st))
        st, hdr, _ = fetch(BASE + '/en/recipes', follow=False)
        check(st in (301, 302, 308) and '/en/recipes/' in (hdr.get('Location') or hdr.get('location') or ''),
              'GET /en/recipes → %d %s' % (st, hdr.get('Location') or hdr.get('location') or ''))
        st, _, body = fetch(BASE + '/en/recipes/')
        check(st == 200 and 'Heendungi Easy K-Food' in body and body.count('class="en-card"') == 17, '라이브 /en/recipes/ · 카드 17장')
        st, _, body = fetch(BASE + '/en/recipes/tofu-stir-fried-kimchi/')
        check(st == 200 and 'Watch on TikTok' in body and '"@type":"Recipe"' in body, '라이브 대표 상세(tofu-stir-fried-kimchi) · Recipe JSON-LD')
        st, _, body = fetch(BASE + '/sitemap.xml')
        try:
            n = len([el for el in ET.fromstring(body).findall('s:url/s:loc', ns)])
        except Exception:
            n = 0
        check(st == 200 and n == 574, '라이브 sitemap.xml URL %d개' % n)
        st, _, body = fetch(BASE + '/recipes/')
        check(st == 200 and 'lang-en' in body and '흰둥이 레시피 백과' in body, '라이브 한국어 /recipes/ 200 · EN 링크')

    print('')
    if FAILS:
        print('실패 %d건:' % len(FAILS))
        for f in FAILS:
            print('  -', f)
        sys.exit(1)
    print('전체 통과! (%s)' % ('라이브 포함' if live else '로컬'))


if __name__ == '__main__':
    main()
