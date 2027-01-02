#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""흰둥이 초간단 식단 — /recipes/ 레시피 백과 (v6.1 main 549 확장) 검증 스크립트.

검사 항목
  1) 데이터: recipes_featured.json(22편) + recipes_catalog.json(알짜 main 549) + recipes_youtube_map.json
     → 전체 553편(요리 551 + 먹거리 정보 2) · 영상 24(ep01~ep22 + hd-676 + hd-110) · 영상 준비 중 529 · 중복 0
  2) 파일: 목록 1 + 상세 553 = HTML 554개, recipes_index.json(경량 인덱스), recipes.css, sitemap.xml
  3) 목록 /recipes/ : 검색·종류 탭(전체/🎬 영상 있음/4 카테고리)·금액 칩 5·주재료 칩 10·첫 36장·더 보기·인덱스 fetch
  4) 상세 553편: 기존 ep01~ep22 URL 100% 보존(유튜브 임베드·썸네일·#NN),
                 신규 hd-### 531편(hd-676·hd-110 영상 임베드 + 529편 영상 준비 중 안내·가짜 썸네일/iframe 없음),
                 JSON-LD Recipe(요리 551편) · BreadcrumbList · 관련 레시피 4개 · 이전/다음
  5) 금지/정직 표기: 삭제된 구 17편 ID·배달 12,000원·쿠팡 링크 없음, 모든 요리 페이지에 (추정)
  6) sitemap 556+EN URL · robots · _redirects · sw.js(프리캐시는 목록·CSS·인덱스만) · _headers · 앱 v2.8.1 유지
  7) --live: 라이브 HTTP 200 · /recipes/ · recipes_index.json 200 · 샘플 12편 이상 · 썸네일 24/24 200 · sitemap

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

RECIPES_DIR = os.path.join(REPO, 'recipes')
INDEX_HTML = os.path.join(RECIPES_DIR, 'index.html')
INDEX_JSON = os.path.join(RECIPES_DIR, 'recipes_index.json')
CSS_PATH = os.path.join(RECIPES_DIR, 'recipes.css')
SITEMAP_PATH = os.path.join(REPO, 'sitemap.xml')
APP_INDEX = os.path.join(REPO, 'index.html')
SW_PATH = os.path.join(REPO, 'sw.js')
HEADERS_PATH = os.path.join(REPO, '_headers')
REDIRECTS_PATH = os.path.join(REPO, '_redirects')
ROBOTS_PATH = os.path.join(REPO, 'robots.txt')
EN_DATA_PATH = os.path.join(REPO, 'data', 'recipes_en.json')
BASE = 'https://heendungi-meal.pages.dev'


def en_items():
    """v2.9.1 영어판 /en/recipes/ 16편 (data/recipes_en.json) — sitemap 추가 URL 계산용."""
    if not os.path.isfile(EN_DATA_PATH):
        return []
    with open(EN_DATA_PATH, encoding='utf-8') as f:
        return json.load(f).get('items', [])


EN_EXTRA_URLS = 1 + len(en_items())   # /en/recipes/ 목록 1 + 상세 N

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


def local_checks(bundle):
    doc = bundle['doc']
    items = bundle['items']
    recipes = [i for i in items if i['kind'] == 'recipe']
    infos = [i for i in items if i['kind'] == 'info']
    videos = [i for i in items if i.get('has_video')]
    news = [i for i in items if i.get('ep') is None]
    site = doc['site_url'].rstrip('/')
    cat_items = bundle['catalog'].get('items') or []
    featured_db = set(i.get('db_id') for i in doc['items'] if i.get('db_id'))

    print('== 1) 데이터 · 생성 파일 ==')
    errs = B.validate_all(bundle)
    check(not errs, '기본 데이터 검증 (%s)' % ('오류 없음' if not errs else '; '.join(errs[:5])))
    errs = B.validate_items(bundle)
    check(not errs, '전체 553항목 검증 (%s)' % ('오류 없음' if not errs else '; '.join(errs[:5])))
    check(len(cat_items) == 549 and (bundle['catalog'].get('source') or {}).get('main') == 549,
          'v6.1-unified 알짜 main 549건 로드 (%d)' % len(cat_items))
    matched = [c['db_id'] for c in cat_items if c['db_id'] in featured_db]
    new_cat = [c for c in cat_items if c['db_id'] not in featured_db]
    check(len(matched) == 18 and len(new_cat) == 531,
          '중복 통합 18건 + 신규 531건 (실제 %d + %d)' % (len(matched), len(new_cat)))
    check(len(doc['items']) == 22 and len(recipes) == 551 and len(infos) == 2 and len(items) == 553,
          '전체 553편 = 요리 551 + 먹거리 정보 2 (기존 22편 + 신규 531편)')
    check(len(videos) == 24 and len(news) == 531,
          '영상 있음 24편 · 영상 준비 중 529편 (실제 %d · %d)' % (len(videos), len(items) - len(videos)))
    check(all(i['slug'].startswith('ep%02d-' % i['ep']) for i in doc['items']),
          '기존 ep01~ep22 slug 100% 보존')
    check(all(B.HD_SLUG_RE.match(i['slug']) for i in news),
          '신규 slug 는 hd-### ASCII 소문자 형식')

    htmls = [INDEX_HTML] + [os.path.join(RECIPES_DIR, it['slug'], 'index.html') for it in items]
    missing = [os.path.relpath(p, REPO) for p in htmls if not os.path.isfile(p)]
    check(not missing, '상세 HTML %d개 + 목록 1개 존재 (누락: %s)' % (len(items), missing[:3] or '없음'))
    n_html = sum(1 for p in htmls if p.endswith('.html'))
    check(n_html == 554, 'HTML 파일 554개 (목록 1 + 상세 553) — 실제 %d' % n_html)
    dirs = sorted(d for d in os.listdir(RECIPES_DIR) if os.path.isdir(os.path.join(RECIPES_DIR, d)))
    check(len(dirs) == 553 and set(dirs) == set(i['slug'] for i in items),
          'recipes/ 폴더 = 상세 553편과 정확히 일치 (%d개)' % len(dirs))
    for p, name in ((INDEX_JSON, 'recipes_index.json'), (CSS_PATH, 'recipes.css'), (SITEMAP_PATH, 'sitemap.xml')):
        check(os.path.isfile(p), '%s 존재 (%s B)' % (name, format(os.path.getsize(p), ',') if os.path.isfile(p) else '-'))
    check(os.path.getsize(INDEX_JSON) < 300 * 1024, 'recipes_index.json 경량 (%d KB < 300 KB)' % (os.path.getsize(INDEX_JSON) // 1024))
    # 사이트 파일 수·크기 (Cloudflare Pages 무료 20,000파일·25MB 안전)
    total_files = 0
    max_size = 0
    for root, dnames, fnames in os.walk(REPO):
        if '.git' in dnames:
            dnames.remove('.git')
        for fn in fnames:
            total_files += 1
            max_size = max(max_size, os.path.getsize(os.path.join(root, fn)))
    check(total_files < 20000 and max_size < 25 * 1024 * 1024,
          '배포 파일 %d개 · 최대 파일 %.1f KB (Pages 한도 20,000개·25MB 이내)' % (total_files, max_size / 1024.0))

    print('== 2) recipes_index.json ==')
    idx = json.loads(read(INDEX_JSON))
    check(idx.get('total') == 553 and idx.get('recipes') == 551 and idx.get('videos') == 24,
          '인덱스 total 553 · recipes 551 · videos 24')
    check(len(idx.get('items') or []) == 553, '인덱스 items 553개')
    check([x['slug'] for x in idx['items']] == [i['slug'] for i in items], '인덱스 순서 = 생성 목록 순서')
    ok = True
    for x in idx['items']:
        for k in ('slug', 'title', 'cat', 'kind', 'hasVideo'):
            if k not in x:
                ok = False
        if x['kind'] == 'recipe':
            for k in ('price', 'band', 'time', 'kcal', 'protein', 'mt', 'tags', 'ing'):
                if k not in x:
                    ok = False
        if x['hasVideo'] and not x.get('youtubeId'):
            ok = False
        if (not x['hasVideo']) and x.get('youtubeId'):
            ok = False
    check(ok, '인덱스 항목 필수 키(가격·밴드·시간·kcal·단백질·태그·hasVideo·youtubeId) 완비')
    check(sum(1 for x in idx['items'] if x['hasVideo']) == 24 and
          sum(1 for x in idx['items'] if x.get('youtubeId')) == 24,
          '인덱스 영상 보유 24편 · youtubeId 24개')
    check(all(x['ing'] for x in idx['items'] if x['slug'] in ('ep01-egg-rice', 'hd-013', 'hd-700')),
          '인기 재료 칩 매칭 데이터 포함')

    print('== 3) 목록 /recipes/index.html ==')
    lst = read(INDEX_HTML)
    check('<title>흰둥이 레시피 백과 — 초간단 레시피 551편</title>' in lst, '제목: 초간단 레시피 551편')
    check('<link rel="canonical" href="%s/recipes/">' % site in lst, 'canonical /recipes/')
    check('<img class="brand-avatar" src="/assets/heendungi_apron.webp"' in lst, '헤더: 흰둥이 아바타')
    check('id="authNav"' in lst and 'data-auth-action="login">친구로 입장</button>' in lst
          and 'data-auth-action="register">친구되기</button>' in lst,
          '헤더: 친구로 입장 / 친구되기 친구 계정 버튼 (authNav)')
    check('← 식단 계산기' not in lst, '헤더의 ← 식단 계산기 제거 (중앙 CTA 가 계산기로 연결)')
    check('id="recipeSearch"' in lst and 'type="search"' in lst and 'id="searchClear"' in lst, '검색창 + 지우기 버튼')
    tabs = re.findall(r'<button class="cat-chip" type="button" data-cat="([^"]+)"', lst)
    check(tabs == ['all', 'video'] + doc['categories'], '종류 탭 6종: %s' % ', '.join(tabs))
    check('data-cat="video" aria-pressed="false">🎬 영상 있음</button>' in lst and '<span class="n">' not in lst,
          '🎬 영상 있음 탭 · 칩 괄호 건수 없음(깔끔한 라벨)')
    price_chips = re.findall(r'class="cat-chip price-chip" type="button" data-price="([^"]+)"', lst)
    check(price_chips == ['all', 'p1', 'p2', 'p3', 'p4'], '금액 칩 5종: %s' % ', '.join(price_chips))
    for lbl in ('~2,000원', '2,000~3,500원', '3,500~5,000원', '5,000원+'):
        check(lbl in lst, '금액 칩 라벨: ' + lbl)
    ing_chips = re.findall(r'class="cat-chip ing-chip" type="button" data-ing="([^"]+)"', lst)
    check(ing_chips == ['계란', '두부', '닭', '돼지', '김치', '애호박', '참치', '버섯', '해산물', '소고기'],
          '인기 주재료 칩 10종: %s' % ', '.join(ing_chips))
    check('<span class="result-total" id="resultLine" aria-live="polite"><span id="resultLabel">전체</span> <b id="resultCount">553</b>건</span>' in lst
          and 'resultBreak' not in lst and 'videoCount' not in lst and 'shownText' not in lst,
          '결과 한 줄: 전체 553건 (자잘한 내역·영상 수 나열 없음)')
    check('grid-note' not in lst and 'price-note' not in lst and '카드의 재료비·열량·단백질·시간은' not in lst
          and '금액 구간은 1인분 기준 요리만' not in lst,
          '상단 긴 설명·금액 각주 제거')
    check('<span class="badge">🍲 요리' not in lst and '영상으로 본 레시피부터 식단 DB의 알짜 레시피까지' not in lst,
          '히어로 자잘한 숫자 배지·긴 설명 제거')
    grid_html = lst[lst.find('<section class="grid" id="recipeGrid"'):lst.find('<div class="more-wrap">')]
    cards = re.findall(r'<article class="r-card( r-card-novid)?" data-slug="([^"]+)"', grid_html)
    check(len(cards) == 36, '첫 화면 카드 36장만 서버 렌더 (실제 %d)' % len(cards))
    check(sum(1 for nv, _ in cards if nv) == 12 and sum(1 for nv, _ in cards if not nv) == 24,
          '첫 36장 = 영상 24 + 영상 없는 카드 12')
    check([s for nv, s in cards][:22] == [i['slug'] for i in doc['items']]
          and [s for nv, s in cards][22:24] == ['hd-676', 'hd-110'],
          '영상 24편이 기본 우선 정렬(ep01→ep22 → hd-676 → hd-110)')
    check(all(('href="/recipes/%s/"' % s) in grid_html for _, s in cards), '첫 36장 링크 href 정상')
    check(all(('src="https://i.ytimg.com/vi/%s/hqdefault.jpg"' % it['youtube_id']) in lst for it in videos),
          '영상 24편 실제 유튜브 썸네일 24/24')
    check(lst.count('loading="lazy" decoding="async"') >= 24, '썸네일 lazy 로딩')
    check('🎬 영상 준비 중' not in lst and '▶ 영상 있음' not in lst and grid_html.count('r-soon r-video">▶ 영상</span>') == 24
          and grid_html.count('r-soon r-quiet') == 12,
          '카드 영상 배지: 영상 카드만 ▶ 영상, 영상 없는 카드는 조용히 숨김(r-quiet)')
    check('id="moreBtn"' in lst and '>더 보기</button>' in lst and '남은 517개' not in lst, '더 보기 버튼 (숫자 없이 간결)')
    # v2.9.7 카드 구성 (QA-01 의도): 목록은 제목+핵심 메타 1줄, 상세에 kcal·단백질·시간·재료비 4종 유지
    check('class="r-meta">가열 1분 · 약 2,007원</p>' in grid_html, 'HD01 카드 메타: 가열 1분 · 약 2,007원')
    check('class="r-meta">약 2분 · 약 56원/1큰술</p>' in grid_html, 'HD02 카드 메타: 약 2분 · 약 56원/1큰술')
    check('class="r-meta">먹거리 정보</p>' in grid_html, '정보 카드 메타: 먹거리 정보')
    check(all(x not in grid_html for x in ('kcal', '단백질', '1큰술 기준', '1배치(13큰술)', '해당 없음', 'r-chips', 'r-batch')),
          '카드에서 kcal·단백질·(1큰술 기준)·1배치 2번째 줄·해당 없음 제거')
    check(grid_html.count('class="r-title"') == 36 and '.r-title {' in read(CSS_PATH) and 'font-size: 17px' in read(CSS_PATH),
          '목록 카드 제목 36개 · 큼직한 제목(17px) 스타일')
    e_detail = read(os.path.join(RECIPES_DIR, 'ep01-egg-rice', 'index.html'))
    check('481 kcal' in e_detail and '12.8 g' in e_detail and '약 2,007원 (추정)' in e_detail and '약 3분' in e_detail,
          'HD01 상세에는 시간·재료비·열량·단백질 4종 모두 유지')
    e_detail2 = read(os.path.join(RECIPES_DIR, 'ep02-universal-soy-sauce', 'index.html'))
    check('1배치(13큰술) 전체 약 728원' in e_detail2 and '182 kcal' in e_detail2 and '단백질 2.6 g' in e_detail2,
          'HD02 상세 1배치 안내 유지')
    lst_share = re.search(r'<button class="share-btn" type="button" data-share-url="([^"]+)" data-share-title="([^"]+)" data-share-text="([^"]+)">(<svg class="share-ico"[\s\S]*?</svg>)<span class="share-label">([^<]+)</span></button>', lst)
    check(bool(lst_share) and lst_share.group(1) == site + '/recipes/' and '공유' in lst_share.group(5),
          '목록 공유 버튼 (URL %s/recipes/ · SVG 아이콘 + 라벨)' % site)
    check('📤' not in lst and '📤' not in read(INDEX_HTML),
          '공유 버튼에 이모지 📤 없음 (선형 SVG 아이콘 사용)')
    # v2.9.4: 한상차림 버튼 (준비 중 안내만 — 가짜 결과 없음)
    check('class="hansang-btn" id="hansangBtn"' in lst and '🍱</span> 한상차림' in lst,
          '목록 CTA 아래 🍱 한상차림 pill 버튼 있음')
    check('한상차림 기능 준비 중이에요! 곧 2~4개 요리를 한 번에 엮어 드릴게요.' in lst,
          '한상차림 클릭 → 준비 중 안내 토스트 문구(가짜 결과 없음)')
    check('.hansang-btn' in read(CSS_PATH) and '.hero-cta-sub' in read(CSS_PATH), 'recipes.css 에 .hansang-btn · .hero-cta-sub 스타일')
    check('id="shareToast"' in lst and 'role="status"' in lst, '공유 토스트 요소(#shareToast)')
    check('navigator.share' in lst and 'navigator.clipboard.writeText' in lst and "execCommand('copy')" in lst
          and '링크를 복사했어요!' in lst and "name === 'AbortError'" in lst,
          '목록 공유 JS: navigator.share · clipboard · execCommand · AbortError 무시 · 2초 토스트')
    check("var INDEX_URL = '/recipes/recipes_index.json';" in lst and 'fetch(INDEX_URL' in lst,
          '목록 JS가 recipes_index.json 을 불러와 전체 553건 필터')
    check("state.cat === 'video'" in lst and 'state.price' in lst and 'state.ing' in lst, 'JS 필터: 영상 탭·금액·재료')
    check('grid.innerHTML = slice.map(cardHtml).join' in lst, 'JS 렌더: 36장씩 다시 그리기')
    check('id="emptyReset"' in lst, '검색 결과 없음 + 초기화 버튼')
    check('예상 가격·영양 수치는 참고용 추정치입니다. 실제 가격과 소비기한은 구매처·제품 포장을 확인하세요.' in lst, '하단 추정치 안내')
    check('href="/privacy">개인정보처리방침</a>' in lst, '개인정보처리방침(/privacy) 링크')
    # v2.9.2: 좋아요·댓글 공용 스크립트/스타일
    check(('<link rel="stylesheet" href="/recipes/engagement.css?v=%s">' % B.ASSET_V) in lst
          and ('<script src="/recipes/engagement.js?v=%s" defer></script>' % B.ASSET_V) in lst,
          '목록에 좋아요·댓글 공용 CSS/JS 연결(v%s 버전 쿼리)' % B.ASSET_V)
    check('id="authLoginBtn"' not in lst and 'id="authUserBadge"' not in lst,
          '로그인 상태 배지는 JS 가 그림 (정적 HTML 은 게스트 버튼만)')
    check(os.path.isfile(os.path.join(RECIPES_DIR, 'engagement.js')) and os.path.isfile(os.path.join(RECIPES_DIR, 'engagement.css')),
          'recipes/engagement.js · recipes/engagement.css 존재')
    check('id="likeBtn"' not in lst and 'id="commentForm"' not in lst, '목록에는 상세용 좋아요·댓글 위젯 없음(카드 집계만)')
    lds = ld_blocks(lst)
    check(len(lds) == 1 and lds[0].get('@type') == 'CollectionPage' and '__parse_error__' not in lds[0], '목록 JSON-LD CollectionPage 파싱 OK')
    if lds and lds[0].get('mainEntity'):
        check(lds[0]['mainEntity'].get('numberOfItems') == 553 and len(lds[0]['mainEntity'].get('itemListElement', [])) == 553,
              '목록 JSON-LD ItemList 553개')

    print('== 4) 상세 553편 전수 검사 ==')
    all_slugs = set(i['slug'] for i in items)
    count_recipe_pages = 0
    count_soon = 0
    count_video = 0
    related_bad = []
    jsonld_bad = []
    eng_bad = []
    for idx_i, it in enumerate(items):
        h = read(os.path.join(RECIPES_DIR, it['slug'], 'index.html'))
        tag = '%s %s' % ('#%02d' % it['ep'] if it.get('ep') else 'new', it['slug'])
        canon = '%s/recipes/%s/' % (site, it['slug'])
        if ('id="likeBtn"' not in h or 'id="commentForm"' not in h or 'id="comments"' not in h
                or 'data-slug="%s"' % it['slug'] not in h or ('<script src="/recipes/engagement.js?v=%s" defer></script>' % B.ASSET_V) not in h
                or ('<link rel="stylesheet" href="/recipes/engagement.css?v=%s">' % B.ASSET_V) not in h):
            eng_bad.append(tag + ' 좋아요·댓글 UI')
        if '<link rel="canonical" href="%s">' % canon not in h:
            jsonld_bad.append(tag + ' canonical')
        if ('<meta property="og:title" content="%s">' % B.esc('%s · 흰둥이 레시피 백과' % it['title'])) not in h:
            jsonld_bad.append(tag + ' og:title')
        if '<h1>%s</h1>' % B.esc(it['title']) not in h:
            jsonld_bad.append(tag + ' h1')
        if '<nav class="crumbs"' not in h or '<a href="/" data-reset-list="1">홈</a>' not in h or '<a href="/recipes/">레시피 백과</a>' not in h:
            jsonld_bad.append(tag + ' 브레드크럼')
        if 'href="/">7일 식단 자동 계산하기 →</a>' not in h or 'href="/recipes/" data-reset-list="1">전체 레시피 보기</a>' not in h:
            jsonld_bad.append(tag + ' 하단 CTA')
        if it.get('has_video'):
            count_video += 1
            yid = it['youtube_id']
            if ('<iframe src="https://www.youtube-nocookie.com/embed/%s"' % yid) not in h or 'loading="lazy"' not in h:
                jsonld_bad.append(tag + ' youtube-nocookie 임베드')
            if ('href="https://www.youtube.com/shorts/%s" target="_blank" rel="noopener">▶ YouTube에서 열기</a>' % yid) not in h:
                jsonld_bad.append(tag + ' YouTube에서 열기')
            if ('<meta property="og:image" content="https://i.ytimg.com/vi/%s/hqdefault.jpg">' % yid) not in h:
                jsonld_bad.append(tag + ' og:image 썸네일')
            if 'class="soon-box"' in h or '영상 준비 중' in h:
                jsonld_bad.append(tag + ' 영상 있는데 준비 중 표시')
            if it.get('ep') and ('<span class="badge ep">#%02d</span>' % it['ep']) not in h:
                jsonld_bad.append(tag + ' ep 배지')
        else:
            count_soon += 1
            if 'class="soon-box"' not in h or '영상 준비 중' not in h or '유튜브에서 순차 공개' not in h:
                jsonld_bad.append(tag + ' 영상 준비 중 안내 누락')
            if 'youtube-nocookie.com' in h or 'youtube.com/shorts/' in h or 'youtube-nocookie' in h:
                jsonld_bad.append(tag + ' 영상 없는데 임베드/링크')
            if 'i.ytimg.com' in h:
                jsonld_bad.append(tag + ' 영상 없는데 유튜브 썸네일')
            if '<!--' in h and 'iframe' in h:
                jsonld_bad.append(tag + ' iframe 잔존')
            if ('<meta property="og:image" content="%s/heendungi.png">' % site) not in h:
                jsonld_bad.append(tag + ' og:image 기본 이미지')
        if idx_i > 0 and ('href="/recipes/%s/"' % items[idx_i - 1]['slug']) not in h:
            jsonld_bad.append(tag + ' 이전 링크')
        if idx_i < len(items) - 1 and ('href="/recipes/%s/"' % items[idx_i + 1]['slug']) not in h:
            jsonld_bad.append(tag + ' 다음 링크')
        lds = ld_blocks(h)
        if any('__parse_error__' in x for x in lds):
            jsonld_bad.append(tag + ' JSON-LD 파싱 오류')
            continue
        rec = [x for x in lds if x.get('@type') == 'Recipe']
        bc = [x for x in lds if x.get('@type') == 'BreadcrumbList']
        if not bc or len(bc[0].get('itemListElement', [])) != 3:
            jsonld_bad.append(tag + ' BreadcrumbList')
        if it['kind'] == 'recipe':
            count_recipe_pages += 1
            if len(rec) != 1:
                jsonld_bad.append(tag + ' Recipe JSON-LD 없음')
                continue
            r = rec[0]
            img = ('https://i.ytimg.com/vi/%s/hqdefault.jpg' % it['youtube_id']) if it.get('has_video') else (site + '/heendungi.png')
            ok = (r.get('name') == it['title']
                  and len(r.get('recipeIngredient', [])) == len(it['ingredients'])
                  and len(r.get('recipeInstructions', [])) == len(it['steps'])
                  and r.get('nutrition', {}).get('calories') == '%s kcal' % B.num_text(it['kcal'])
                  and r.get('nutrition', {}).get('proteinContent') == '%s g' % B.num_text(it['protein_g'])
                  and r.get('recipeCategory') == it['category']
                  and r.get('image') == [img]
                  and r.get('url') == canon
                  and r.get('totalTime') == 'PT%dM' % int(it['time_min']))
            if not ok:
                jsonld_bad.append(tag + ' Recipe JSON-LD 필드')
            if any(B.esc(x['name']) not in h or B.esc(x['amount']) not in h for x in it['ingredients']):
                jsonld_bad.append(tag + ' 재료 본문 누락')
            if any(B.esc(s) not in h for s in it['steps']):
                jsonld_bad.append(tag + ' 조리 단계 본문 누락')
            if any(B.esc(s) not in h for s in it['safety']):
                jsonld_bad.append(tag + ' 안전 안내 본문 누락')
            if '재료 · 계량' not in h or '만드는 법' not in h or '보관 · 안전 안내' not in h:
                jsonld_bad.append(tag + ' 섹션 제목')
            if it['cost_label'] not in h or '(추정)' not in h:
                jsonld_bad.append(tag + ' 재료비 (추정) 표기')
            # 관련 레시피 4개
            rel = re.findall(r'<a class="rel-item" href="/recipes/([^/]+)/">', h)
            if len(rel) != 4 or len(set(rel)) != 4 or it['slug'] in rel or any(x not in all_slugs for x in rel):
                related_bad.append('%s → %s' % (tag, rel))
            if '함께 보면 좋은 레시피' not in h:
                related_bad.append(tag + ' 관련 섹션 제목 없음')
            # 공유하기 버튼: 해당 페이지 canonical + 메뉴명·추정 원가/시간
            stitle = B.esc('%s · 흰둥이 레시피 백과' % it['title'])
            stext = B.esc(B.detail_share_text(it))
            share_expect = ('<button class="share-btn" type="button" data-share-url="%s" data-share-title="%s" data-share-text="%s">'
                            % (canon, stitle, stext))
            if share_expect not in h:
                jsonld_bad.append(tag + ' 공유 버튼')
            elif it['cost_label'] not in B.detail_share_text(it) or it['time_detail'] not in B.detail_share_text(it):
                jsonld_bad.append(tag + ' 공유 문구(원가·시간)')
            if h.count('class="share-btn"') < 1 or 'shareToast' not in h or '링크를 복사했어요!' not in h:
                jsonld_bad.append(tag + ' 공유 토스트/JS')
        else:
            if rec:
                jsonld_bad.append(tag + ' 정보형인데 Recipe JSON-LD 있음')
            if '재료 · 계량' in h or '만드는 법' in h:
                jsonld_bad.append(tag + ' 정보형 구성 오류')
            for sec in it['info_sections']:
                if B.esc(sec['heading']) not in h:
                    jsonld_bad.append(tag + ' 정보 섹션 ' + sec['heading'])
                for row in sec['items']:
                    if B.esc(row['title']) not in h or B.esc(row['desc']) not in h:
                        jsonld_bad.append(tag + ' 정보 항목 ' + row['title'])
            if any(B.esc(s) not in h for s in it['notes']):
                jsonld_bad.append(tag + ' 정보형 안내 문구')
            stitle = B.esc('%s · 흰둥이 레시피 백과' % it['title'])
            stext = B.esc(B.detail_share_text(it))
            if ('data-share-url="%s" data-share-title="%s" data-share-text="%s"' % (canon, stitle, stext)) not in h:
                jsonld_bad.append(tag + ' 정보형 공유 버튼')
            if 'shareToast' not in h or '링크를 복사했어요!' not in h:
                jsonld_bad.append(tag + ' 정보형 공유 토스트/JS')
        if len(jsonld_bad) > 12:
            break
    check(count_recipe_pages == 551 and count_soon == 529 and count_video == 24,
          '상세 구성: 요리 551 · 영상 24 · 영상 준비 중 529 (실제 %d · %d · %d)' % (count_recipe_pages, count_video, count_soon))
    check(not jsonld_bad, '상세 553편 전수 검사 (canonical·임베드·JSON-LD·본문·이전/다음) — %s' % (', '.join(jsonld_bad[:5]) if jsonld_bad else '모두 OK'))
    check(not related_bad, '관련 레시피 4개(유효 slug·중복 없음) — %s' % (', '.join(related_bad[:5]) if related_bad else '553편 모두 OK'))
    check(not eng_bad, '상세 553편 좋아요 버튼 · 댓글 섹션 · 공용 JS/CSS — %s' % (', '.join(eng_bad[:5]) if eng_bad else '모두 OK'))

    print('== 5) 금지/정직 표기 ==')
    all_html = '\n'.join(read(p) for p in htmls)
    check('XRedYfcZoEs' not in all_html, '삭제된 구 17편 ID(XRedYfcZoEs) 미사용')
    check('배달 12,000원' not in all_html and '배달 12000원' not in all_html, '배달 가격 특정 숫자(12,000원) 미표기')
    check('link.coupang' not in all_html and 'coupang.com' not in all_html, '쿠팡 URL 미삽입')
    check(all_html.count('(추정)') >= 551, '재료비 (추정) 표기 %d회' % all_html.count('(추정)'))
    soon_pages = 0
    for it in news:
        if '영상 준비 중' in read(os.path.join(RECIPES_DIR, it['slug'], 'index.html')):
            soon_pages += 1
    check(soon_pages == 529, '영상 준비 중 문구가 529편 모두에 표시 (실제 %d)' % soon_pages)
    css = read(CSS_PATH)
    check('aspect-ratio: 9 / 16' in css, '임베드 9:16 반응형 컨테이너 CSS')
    check('repeat(2, minmax(0, 1fr))' in css and 'repeat(3, minmax(0, 1fr))' in css and 'repeat(4, minmax(0, 1fr))' in css, '카드 그리드 2·3·4열 CSS')
    check('overflow-x: auto' in css and 'min-width: 0' in css, '칩 가로 스크롤 + 가로 넘침 방지 CSS')
    for cls in ('.chip-row', '.r-art', '.r-card-novid', '.r-soon', '.more-btn', '.soon-box', '.rel-grid'):
        check(cls in css, 'CSS 클래스 ' + cls)

    print('== 6) sitemap · robots · _redirects · sw.js · _headers · 앱 유지 ==')
    tree = ET.parse(SITEMAP_PATH)
    ns = {'s': 'http://www.sitemaps.org/schemas/sitemap/0.9'}
    locs = [el.text for el in tree.getroot().findall('s:url/s:loc', ns)]
    want = [site + '/', site + '/privacy', site + '/recipes/'] + ['%s/recipes/%s/' % (site, it['slug']) for it in items]
    want += [site + '/en/recipes/'] + ['%s/en/recipes/%s/' % (site, x['slug']) for x in en_items()]
    check(locs == want and len(locs) == 556 + EN_EXTRA_URLS,
          'sitemap URL %d개 = 홈+privacy+/recipes/+상세 553 + /en/recipes/ %d' % (len(locs), EN_EXTRA_URLS))
    check(os.path.isfile(ROBOTS_PATH) and 'Sitemap: %s/sitemap.xml' % site in read(ROBOTS_PATH), 'robots.txt + Sitemap 줄')
    rd = read(REDIRECTS_PATH)
    check('/privacy.html /privacy 200' in rd, '_redirects 기존 privacy 리라이트 유지')
    check('/recipes /recipes/ 301' in rd, '_redirects /recipes → /recipes/ 301')
    check('/en/recipes /en/recipes/ 301' in rd, '_redirects /en/recipes → /en/recipes/ 301')
    sw = read(SW_PATH)
    check("'./recipes/index.html'" in sw and "'./recipes/recipes.css'" in sw and "'./recipes/recipes_index.json'" in sw,
          'sw.js 프리캐시에 recipes/index.html · recipes.css · recipes_index.json')
    m = re.search(r'var PRECACHE_URLS = \[(.*?)\];', sw, re.S)
    pre = re.findall(r"'([^']+)'", m.group(1)) if m else []
    recipe_pre = [u for u in pre if '/recipes/' in u]
    check(len(recipe_pre) == 3, 'sw.js 레시피 프리캐시는 3개만(상세 HTML 프리캐시 금지) — 실제 %d' % len(recipe_pre))
    check("CACHE_NAME = 'heendungi-meal-v2.8.1'" in sw, 'sw.js CACHE_NAME v2.8.1 유지(기존 앱 검증 호환)')
    check("caches.match('./recipes/index.html')" in sw, 'sw.js 오프라인 레시피 하위 페이지 → 레시피 목록 폴백')
    hd = read(HEADERS_PATH)
    check('/recipes/recipes_index.json' in hd and '/recipes/recipes.css' in hd, '_headers 레시피 인덱스·CSS 캐시 규칙')
    aidx = read(APP_INDEX)
    check('<a class="intro-recipe-link" href="/recipes/">🍲 레시피 백과 구경하기 →</a>' in aidx, 'index.html 인트로에 레시피 백과 링크')
    check('<a class="intro-recipe-link" href="/recipes/">🍲 레시피 백과</a>' in aidx, 'index.html 앱 상단 바에 레시피 백과 링크')
    check('<a class="app-foot-link" href="/privacy">개인정보처리방침</a>' in aidx, 'index.html 푸터 privacy 링크 유지')
    check('id="appVersionText">v2.8.1<' in aidx and '<meta name="app-version" content="v2.8.1">' in aidx, 'index.html 버전 v2.8.1 유지')
    check('id="introShareBtn"' in aidx and 'id="topShareBtn"' in aidx and 'id="shareToast"' in aidx,
          'index.html 공유 버튼(첫인사 하단·앱 상단) + 토스트')
    check('예산 맞춤 1끼~7일 식단 계산기' in aidx and 'navigator.share' in aidx
          and 'navigator.clipboard.writeText' in aidx and "execCommand('copy')" in aidx
          and '링크를 복사했어요!' in aidx and "name === 'AbortError'" in aidx,
          'index.html 공유 JS(공유 시트·클립보드·구형 폴백·토스트 2초)')
    check("location.origin + '/'" in aidx, 'index.html 공유 URL = 현재 사이트 루트(라이브 https://heendungi-meal.pages.dev/)')
    check(aidx.count('<script') == 2, 'index.html script 태그 2개 유지(기존 검증 호환)')


def live_checks(bundle):
    doc = bundle['doc']
    items = bundle['items']
    site = doc['site_url'].rstrip('/')
    videos = [i for i in items if i.get('has_video')]
    print('== 7) 라이브 검증 (%s) ==' % BASE)
    st, hdr, body = fetch(BASE + '/')
    check(st == 200 and '흰둥이 초간단 식단' in body, '홈 / HTTP %d' % st)
    check('href="/recipes/"' in body, '홈에 /recipes/ 링크 노출')
    st, hdr, body = fetch(BASE + '/recipes/')
    check(st == 200 and '흰둥이 레시피 백과' in body and 'id="recipeSearch"' in body, '/recipes/ HTTP %d · 목록 본문' % st)
    check('<span id="resultLabel">전체</span> <b id="resultCount">553</b>건' in body and '전체 <b>553</b>건 (요리' not in body,
          '라이브 /recipes/ 결과 한 줄: 전체 553건')
    check('class="r-meta">가열 1분 · 약 2,007원</p>' in body and 'r-soon r-video">▶ 영상</span>' in body,
          '라이브 /recipes/ v2.9.7 카드(메타 1줄 · ▶ 영상) 반영')
    check(body.count('data-slug="') >= 36 and 'id="moreBtn"' in body, '라이브 /recipes/ 첫 36장 + 더 보기 버튼')
    st2, hdr2, _ = fetch(BASE + '/recipes', follow=False)
    check(st2 in (301, 308) and hdr2.get('Location', '').endswith('/recipes/'), '/recipes → %d %s' % (st2, hdr2.get('Location')))
    st, hdr, body = fetch(BASE + '/recipes/recipes_index.json')
    ok_idx = False
    size_idx = 0
    if st == 200:
        size_idx = len(body.encode('utf-8'))
        try:
            live_idx = json.loads(body)
            ok_idx = (live_idx.get('total') == 553 and len(live_idx.get('items', [])) == 553 and live_idx.get('videos') == 24)
        except Exception:
            ok_idx = False
    check(st == 200 and ok_idx, '/recipes/recipes_index.json HTTP %d · 553건 · %.1f KB' % (st, size_idx / 1024.0))
    st, hdr, body = fetch(BASE + '/recipes/recipes.css')
    check(st == 200 and 'aspect-ratio: 9 / 16' in body and '.chip-row' in body, '/recipes/recipes.css HTTP %d' % st)
    # 샘플 12편 (기존 ep 6 + 신규 6) — 라이브 확인도 통합 항목(has_video·effective youtube_id) 기준
    by_slug = {i['slug']: i for i in items}
    new_samples = [i for i in items if i.get('ep') is None][:6]
    samples = [by_slug[s] for s in (
        'ep01-egg-rice', 'ep17-shrimp-zucchini-rice-bowl', 'ep05-cvs-new-releases',
        'ep08-empty-stomach-foods', 'ep21-zucchini-cheddar-pan-toast', 'ep22-chicken-cabbage-rice-bowl')] + new_samples
    bad = []
    for it in samples:
        slug = it['slug']
        st, hdr, body = fetch('%s/recipes/%s/' % (BASE, slug), timeout=25)
        if st != 200 or ('rel="canonical" href="%s/recipes/%s/"' % (site, slug)) not in body or B.esc(it['title']) not in body:
            bad.append('%s:%d' % (slug, st))
            continue
        lds = ld_blocks(body)
        rec = [x for x in lds if x.get('@type') == 'Recipe']
        if it['kind'] == 'recipe' and len(rec) != 1:
            bad.append(slug + ':no-recipe-jsonld')
        if it['kind'] == 'info' and rec:
            bad.append(slug + ':info-has-jsonld')
        if it.get('has_video'):
            if ('embed/%s' % it['youtube_id']) not in body or 'class="soon-box"' in body:
                bad.append(slug + ':video')
        else:
            if 'class="soon-box"' not in body or '영상 준비 중' not in body:
                bad.append(slug + ':soon')
            if 'youtube-nocookie.com' in body or 'i.ytimg.com' in body:
                bad.append(slug + ':fake-video')
    check(not bad, '라이브 샘플 %d편 HTTP 200 · canonical · 임베드/준비 중 · JSON-LD (%s)' % (
        len(samples), ', '.join(bad) if bad else '모두 OK'))
    st, hdr, body = fetch(BASE + '/sitemap.xml')
    try:
        root = ET.fromstring(body)
        ns = {'s': 'http://www.sitemaps.org/schemas/sitemap/0.9'}
        locs = [el.text for el in root.findall('s:url/s:loc', ns)]
    except Exception:
        locs = []
    check(st == 200 and len(locs) == 556 + EN_EXTRA_URLS and ('%s/recipes/' % site) in locs and ('%s/recipes/ep01-egg-rice/' % site) in locs and ('%s/recipes/hd-013/' % site) in locs,
          '/sitemap.xml HTTP %d · URL %d개' % (st, len(locs)))
    st, hdr, body = fetch(BASE + '/sw.js')
    check(st == 200 and './recipes/recipes_index.json' in body and 'heendungi-meal-v2.8.1' in body,
          '/sw.js HTTP %d · recipes_index 프리캐시' % st)
    bad = []
    for it in videos:
        st, hdr, _ = fetch('https://i.ytimg.com/vi/%s/hqdefault.jpg' % it['youtube_id'], timeout=20)
        if st != 200:
            bad.append('%s:%d' % (it['youtube_id'], st))
    check(not bad, '유튜브 썸네일 %d개 HTTP 200 (%s)' % (len(videos), ', '.join(bad) if bad else '모두 OK'))
    st, hdr, body = fetch(BASE + '/recipes/hd-676/')
    check(st == 200 and 'embed/hikgdWxJlf0' in body and 'youtube.com/shorts/hikgdWxJlf0' in body
          and '영상 준비 중' not in body and 'class="soon-box"' not in body,
          '라이브 hd-676(고등어 김치 두부 팬구이) HTTP %d · 영상 임베드 hikgdWxJlf0 · 준비 중 아님' % st)
    st, hdr, body = fetch(BASE + '/recipes/hd-110/')
    check(st == 200 and 'embed/MCbN5gNNUFk' in body and 'youtube.com/shorts/MCbN5gNNUFk' in body
          and '영상 준비 중' not in body and 'class="soon-box"' not in body,
          '라이브 hd-110(소고기 무채 볶음밥) HTTP %d · 영상 임베드 MCbN5gNNUFk · 준비 중 아님' % st)
    st, hdr, body = fetch(BASE + '/recipes/hd-013/')
    check(st == 200 and '영상 준비 중' in body and 'youtube-nocookie' not in body and 'i.ytimg.com' not in body,
          '라이브 신규 영상 없는 상세(hd-013) HTTP %d · 가짜 영상 없음' % st)


def _start_local_server():
    import http.server
    import socketserver
    import threading
    import functools

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    httpd = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=REPO))
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, 'http://127.0.0.1:%d' % httpd.server_address[1]


def mobile_checks(base, bundle, is_live):
    """390·360px 모바일: 공유 버튼(공유 시트·클립보드 폴백) + 필터 3단 + 가로 넘침 0."""
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:
        print('  SKIP Playwright 미설치: %s' % e)
        return
    print('== 8) 모바일 390·360px Playwright 검증 (%s) ==' % ('라이브 ' + base if is_live else '로컬 ' + base))
    idx = B.build_index_json(bundle)['items']

    def norm(s):
        s = ''.join(str(s).split()).lower()
        return s.replace('달걀', '계란').replace('닭고기', '닭').replace('팽이버섯', '팽이')

    def qterms(q):
        raw = str(q or '').lower().strip()
        toks = []
        for t in raw.split():
            if not t:
                continue
            if t == '파':
                t = '대파'
            toks.append(t)
        compact = norm(''.join(toks))
        return compact, toks

    def expect(cat='all', price='all', ing='', q=''):
        compact, toks = qterms(q)
        n = 0
        for x in idx:
            if cat == 'video' and not x['hasVideo']:
                continue
            if cat not in ('all', 'video') and x['cat'] != cat:
                continue
            if price != 'all' and (x['kind'] != 'recipe' or x.get('nonServing') or x['band'] != price):
                continue
            if ing and ing not in (x.get('ing') or []):
                continue
            if compact:
                blob = norm(x['title'] + ' ' + x['cat'] + ' ' + ' '.join(x.get('tags') or []))
                hit = compact in blob
                if not hit and len(toks) > 1:
                    hit = all(norm(t) in blob for t in toks)
                if not hit:
                    continue
            n += 1
        return n

    init_js = """
      window.__shareCalls = [];
      try { Object.defineProperty(navigator, 'share', { configurable: true, value: function (d) { window.__shareCalls.push(d); return Promise.resolve(); } }); } catch (e) {}
    """
    try:
        p = sync_playwright().start()
        browser = p.chromium.launch(args=['--no-sandbox', '--disable-dev-shm-usage'])
    except Exception as e:
        print('  SKIP Playwright 브라우저 실행 불가: %s' % str(e)[:120])
        return
    try:
        for W, H in ((390, 844), (360, 800)):
            ctx = browser.new_context(viewport={'width': W, 'height': H}, device_scale_factor=2, is_mobile=True, has_touch=True)
            ctx.add_init_script(init_js)
            page = ctx.new_page()
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))

            def overflow(label):
                sw = page.evaluate('Math.max(document.documentElement.scrollWidth, document.body.scrollWidth)')
                iw = page.evaluate('window.innerWidth')
                check(sw <= iw, '[%dpx] %s 가로 넘침 0 (%d/%d)' % (W, label, sw, iw))

            # 레시피 목록
            page.goto(base + '/recipes/', wait_until='networkidle', timeout=60000)
            page.wait_for_function("document.querySelectorAll('#recipeGrid .r-card').length === 36", timeout=20000)
            overflow('레시피 목록 초기')
            check(page.locator('.hero-cta .share-btn').count() == 1 and page.locator('.hero-cta .share-btn').is_visible(),
                  '[%dpx] 목록 공유 버튼 표시' % W)
            page.click('.hero-cta .share-btn')
            page.wait_for_timeout(150)
            calls = page.evaluate('window.__shareCalls')
            check(bool(calls) and calls[-1].get('url', '').endswith('/recipes/') and '흰둥이 레시피 백과' in calls[-1].get('text', ''),
                  '[%dpx] 목록 공유 시트 호출(URL·문구)' % W)
            page.click('#catTabs .cat-chip[data-cat="video"]')
            page.wait_for_function("document.querySelectorAll('#recipeGrid .r-card').length === 24", timeout=5000)
            check(page.inner_text('#resultCount') == '24', '[%dpx] 🎬 영상 있음 탭 24' % W)
            page.click('#catTabs .cat-chip[data-cat="all"]')
            page.click('#priceChips .cat-chip[data-price="p1"]')
            page.wait_for_timeout(150)
            exp_p1 = expect(price='p1')
            check(page.inner_text('#resultCount') == str(exp_p1), '[%dpx] 금액 ~2,000원 칩 = %d' % (W, exp_p1))
            overflow('금액 칩')
            page.click('#priceChips .cat-chip[data-price="all"]')
            page.click('#catTabs .cat-chip[data-cat="국·찜·반찬"]')
            page.click('#ingChips .cat-chip[data-ing="두부"]')
            page.wait_for_timeout(150)
            exp_side = expect(cat='국·찜·반찬', ing='두부')
            check(page.inner_text('#resultCount') == str(exp_side), '[%dpx] 국·찜·반찬 + 두부 = %d' % (W, exp_side))
            overflow('카테고리·재료 칩')
            page.click('#catTabs .cat-chip[data-cat="all"]')
            page.click('#ingChips .cat-chip[data-ing="두부"]')
            page.fill('#recipeSearch', '계란')
            page.wait_for_timeout(150)
            exp_q = expect(q='계란')
            check(page.inner_text('#resultCount') == str(exp_q) and page.locator('#recipeGrid .r-card').count() <= 36,
                  '[%dpx] 검색 계란 = %d (36장 페이징)' % (W, exp_q))
            overflow('검색')
            # 공유 미지원 → 클립보드 복사 + 토스트
            page.fill('#recipeSearch', '')
            page.wait_for_timeout(100)
            page.evaluate("""
              try { Object.defineProperty(navigator, 'share', { configurable: true, value: undefined }); } catch (e) {}
              window.__copied = [];
              try { Object.defineProperty(navigator.clipboard, 'writeText', { configurable: true, value: function (t) { window.__copied.push(t); return Promise.resolve(); } }); } catch (e) {}
            """)
            page.click('.hero-cta .share-btn')
            page.wait_for_timeout(200)
            copied = page.evaluate('window.__copied')
            check(page.inner_text('#shareToast').strip() == '링크를 복사했어요!' and bool(copied) and copied[-1].endswith('/recipes/'),
                  '[%dpx] 공유 미지원 → 클립보드 복사 + "링크를 복사했어요!" 토스트' % W)

            # 영상 없는 상세
            page.goto(base + '/recipes/hd-013/', wait_until='networkidle', timeout=60000)
            overflow('hd-013 상세')
            check(page.locator('.soon-box').is_visible() and page.locator('iframe').count() == 0,
                  '[%dpx] hd-013 영상 준비 중 · iframe 0' % W)
            check(page.locator('.share-btn').count() == 1 and page.locator('.share-btn').is_visible(),
                  '[%dpx] hd-013 공유하기 버튼 표시' % W)
            page.evaluate('window.__shareCalls = []')
            page.click('.share-btn')
            page.wait_for_timeout(150)
            calls = page.evaluate('window.__shareCalls')
            check(bool(calls) and calls[-1].get('url', '').endswith('/recipes/hd-013/')
                  and '585원' in calls[-1].get('text', '') and '약 6분' in calls[-1].get('text', ''),
                  '[%dpx] hd-013 공유 URL·메뉴명·추정 원가/시간' % W)
            # 영상 있는 상세
            page.goto(base + '/recipes/ep01-egg-rice/', wait_until='domcontentloaded', timeout=60000)
            page.wait_for_timeout(700)
            overflow('ep01 상세')
            check(page.locator('iframe').count() == 1 and page.locator('.share-btn').count() == 1,
                  '[%dpx] ep01 영상 임베드 + 공유하기 버튼' % W)
            # 메인 식단 앱 첫인사·앱 상단
            page.goto(base + '/', wait_until='networkidle', timeout=60000)
            page.wait_for_timeout(400)
            overflow('식단 앱 첫인사')
            check(page.locator('#introShareBtn').is_visible(), '[%dpx] 첫인사 공유 버튼 표시' % W)
            page.evaluate('window.__shareCalls = []')
            page.click('#introShareBtn')
            page.wait_for_timeout(150)
            calls = page.evaluate('window.__shareCalls')
            check(bool(calls) and calls[-1].get('text') == '흰둥이 초간단 식단 · 예산 맞춤 1끼~7일 식단 계산기'
                  and calls[-1].get('url') == base.rstrip('/') + '/',
                  '[%dpx] 첫인사 공유 시트 호출(URL·문구)' % W)
            page.click('#introGuestBtn')
            page.wait_for_function("document.getElementById('appWrap') && !document.getElementById('appWrap').hidden", timeout=20000)
            page.wait_for_timeout(500)
            overflow('식단 앱 본문')
            check(page.locator('#topShareBtn').is_visible(), '[%dpx] 앱 상단 공유 버튼 표시' % W)
            page.evaluate('window.__shareCalls = []')
            page.click('#topShareBtn')
            page.wait_for_timeout(150)
            calls = page.evaluate('window.__shareCalls')
            check(bool(calls) and calls[-1].get('text') == '흰둥이 초간단 식단 · 예산 맞춤 1끼~7일 식단 계산기',
                  '[%dpx] 앱 상단 공유 시트 호출' % W)
            check(not errors, '[%dpx] 페이지 JS 오류 없음 (%s)' % (W, '; '.join(errors[:2]) if errors else 'OK'))
            ctx.close()
    finally:
        browser.close()
        p.stop()


def main():
    live = '--live' in sys.argv
    bundle = B.load_all()
    local_checks(bundle)
    if live:
        live_checks(bundle)
        mobile_checks(BASE, bundle, True)
    elif '--mobile' in sys.argv:
        httpd, base = _start_local_server()
        try:
            mobile_checks(base, bundle, False)
        finally:
            httpd.shutdown()
    print()
    if FAILS:
        print('실패 %d건:' % len(FAILS))
        for x in FAILS:
            print('  -', x)
        sys.exit(1)
    print('전체 통과!%s' % (' (로컬 + 라이브 + 모바일)' if live else (' (로컬 + 모바일)' if '--mobile' in sys.argv else ' (로컬)')))


if __name__ == '__main__':
    main()
