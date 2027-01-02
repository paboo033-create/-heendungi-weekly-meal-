#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""흰둥이 초간단 식단 — 개인정보처리방침(/privacy) 검증 스크립트.

1) privacy.html: 사실 기반 문구(시행일 2027-01-01 · 서비스명 · 운영자 글빛공방 · 문의 이메일 · 6개 조항)
   · 크림(#FBF6EE)·밤색(#4F2817)·벽돌색(#B84438) 톤 · 상단 `← 앱으로 돌아가기`(/ 링크)
   · 입력 폼·외부 스크립트·쿠키 없음 · 모바일 대응 viewport
2) index.html: 푸터 `개인정보처리방침` 링크(/privacy) 추가 · 버전 v2.8.1 유지 · 기존 데이터/기능 무변경
3) sw.js: 프리캐시에 ./privacy.html 포함 · CACHE_NAME heendungi-meal-v2.8.1 유지 (HTML 은 network-first)
4) --live: https://heendungi-meal.pages.dev/privacy 와 /privacy.html 모두 HTTP 200 · 라이브 본문 확인

사용법: python3 scripts/verify_privacy.py [--live]
"""
import os
import re
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
PRIVACY_PATH = os.path.join(REPO, 'privacy.html')
HTML_PATH = os.path.join(REPO, 'index.html')
SW_PATH = os.path.join(REPO, 'sw.js')
BASE = 'https://heendungi-meal.pages.dev'

FAILS = []


def check(cond, msg):
    print(('  OK   ' if cond else '  FAIL ') + msg)
    if not cond:
        FAILS.append(msg)


def fetch(url, follow_redirects=False):
    """follow_redirects=False 이면 3xx 를 따라가지 않고 그 상태코드를 그대로 돌려준다."""
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (verify-privacy)'})
    opener = urllib.request.build_opener() if follow_redirects else urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(req, timeout=30) as r:
            return r.status, dict(r.headers), r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode('utf-8', 'replace')


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def local_checks():
    print('== privacy.html 정적 검증 ==')
    check(os.path.isfile(PRIVACY_PATH), 'privacy.html 존재')
    if not os.path.isfile(PRIVACY_PATH):
        return
    html = open(PRIVACY_PATH, encoding='utf-8').read()
    size = os.path.getsize(PRIVACY_PATH)
    check(3000 < size < 40000, 'privacy.html 크기 %d B' % size)
    check('<html lang="ko">' in html, '<html lang="ko">')
    check('<meta charset="utf-8">' in html, 'UTF-8 메타')
    check('name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"' in html, '모바일 viewport 메타')
    check('<title>개인정보처리방침 · 흰둥이 초간단 식단</title>' in html, '페이지 제목')

    # 사실 기반 문구
    must = [
        ('시행일: 2027-01-02', '시행일 2027-01-02'),
        ('흰둥이 초간단 식단', '서비스명 흰둥이 초간단 식단'),
        ('https://heendungi-meal.pages.dev', '서비스 주소'),
        ('운영자: 글빛공방', '운영자 글빛공방'),
        ('paboo033@gmail.com', '문의 이메일 paboo033@gmail.com'),
        ('결제 기능을 제공하지 않으며', '결제 기능 없음'),
        ('가입·로그인 없이도 모든 기능을 익명으로 쓸 수 있습니다', '가입 없이 익명 이용 가능'),
        ('선택적 친구 계정', '선택적 친구 계정 안내'),
        ('PBKDF2-SHA-256', '비밀번호 PBKDF2-SHA-256 단방향 해시'),
        ('비밀번호 원문은 저장하지 않으며', '비밀번호 평문 미저장'),
        ('세션 토큰의 SHA-256 해시', '세션 토큰 SHA-256 해시 저장'),
        ('hd_session', '세션 쿠키 hd_session 안내'),
        ('HttpOnly · Secure · SameSite=Lax', '쿠키 보안 속성(HttpOnly·Secure·SameSite)'),
        ('이메일·실명·전화번호는 받지 않습니다', '이메일·실명·전화번호 미수집'),
        ('개인을 식별하는 정보는 수집·저장하지 않습니다', '이름·이메일·전화번호 등 개인식별 정보 수집·저장 없음'),
        ('Cloudflare D1', '좋아요·댓글 Cloudflare D1 저장 사실 명시'),
        ('닉네임(선택)·댓글 내용·기기 식별 해시(익명 좋아요 중복 방지·본인 댓글 삭제용)·작성 시각', 'D1 저장 항목(닉네임·댓글·기기 해시·시각)'),
        ('기기 식별 해시는 브라우저가 무작위로 만든 익명 기기 ID를 서버에서 단방향(SHA-256)', '기기 ID 단방향 해시·원문 비저장'),
        ('기기 ID 원문이나 IP 주소는 데이터베이스에 저장하지 않습니다', '기기 ID 원문·IP 미저장'),
        ('heendungi_device_id', '기기 내 익명 기기 ID 키 안내'),
        ('Likes and comments store your nickname', '영문 안내(좋아요·댓글 저장)'),
        ('localStorage', 'localStorage 안내'),
        ('sessionStorage', 'sessionStorage 안내'),
        ('사용자 본인 기기(브라우저) 안에만 저장', '기기 내에만 저장'),
        ('외부 서버로 전송되지 않습니다', '식단 입력은 외부 서버 전송 없음'),
        ('사이트 데이터 삭제', '브라우저 데이터 삭제로 제거 가능'),
        ('Cloudflare Web Analytics', 'Cloudflare Web Analytics 안내'),
        ('광고·추적용 쿠키를 쓰지 않는 익명 집계 방문 통계(Cloudflare Web Analytics)', '광고·추적 쿠키 없는 익명 통계'),
        ('개인을 식별하는 정보는 포함되지 않습니다', '개인 식별 정보 없음'),
        ('제3자에게 제공·판매하지 않습니다', '제3자 제공·판매 없음'),
        ('외부 쇼핑·참고 링크', '외부 링크 시 해당 사이트 방침 적용'),
        ('해당 사이트의 개인정보처리방침이 적용됩니다', '외부 사이트 방침 적용 문구'),
        ('참고용 추정치', '식단·가격 안내는 참고용 추정치'),
        ('제품 포장의 소비기한 및 보관 상태가 우선', '소비기한·보관 상태 우선'),
        ('결제·광고·외부 분석 SDK 등이 추가될 경우', '변경 시 사전 업데이트·공지'),
        ('사전에 업데이트하고 앱 내에서 공지합니다', '사전 업데이트·앱 내 공지'),
    ]
    for s, label in must:
        check(s in html, label)

    # 6개 조항
    for n, title in enumerate(['수집·저장하는 개인정보', '기기 내 저장소', '방문 통계', '제3자 제공 및 외부 링크',
                               '식품 안전 및 참고 정보 고지', '개인정보처리방침 변경'], 1):
        check('<span class="num">%d</span>%s' % (n, title) in html, '조항 %d. %s' % (n, title))

    # 디자인 톤
    for color, label in [('#FBF6EE', '크림 #FBF6EE'), ('#4F2817', '밤색 #4F2817'), ('#B84438', '벽돌색 #B84438')]:
        check(color in html, '디자인 색상 ' + label)
    check('background: var(--cream)' in html or 'background: var(--cream);' in html, '배경 크림색 적용')

    # 상단 뒤로가기 버튼(/)
    m = re.search(r'<header class="topbar">(.*?)</header>', html, re.S)
    check(bool(m) and 'href="/"' in m.group(1) and '← 앱으로 돌아가기' in m.group(1), '상단 ← 앱으로 돌아가기 버튼 (href="/")')
    check(html.count('← 앱으로 돌아가기') >= 2, '하단에도 ← 앱으로 돌아가기 버튼')

    # 개인정보를 받는 요소·외부 스크립트·쿠키 없음
    check('<form' not in html and '<input' not in html and '<textarea' not in html, '입력 폼·input 없음 (개인정보 입력 없음)')
    check('<script' not in html, '외부 스크립트·인라인 스크립트 없음')
    check('document.cookie' not in html and 'Set-Cookie' not in html, 'privacy.html 은 스크립트·헤더로 쿠키를 다루지 않음(안내문만)')
    check('hd_session' in html, '로그인 세션 쿠키(hd_session) 안내 문구 있음')
    check('localStorage.setItem' not in html and 'sessionStorage.setItem' not in html, 'privacy.html 은 저장소에 쓰지 않음')
    check(re.search(r'<script[^>]+src=', html) is None, '외부 라이브러리 없음')
    check('noopener' not in html, '외부 새 창 링크 없음 (mailto·자체 주소만)')
    # 가로 넘침 방지 CSS
    check('overflow-wrap: break-word' in html and 'word-break: keep-all' in html, '줄바꿈 CSS(keep-all · break-word)')
    check('overflow-wrap: anywhere' in html, '긴 주소 줄바꿈 anywhere')
    check('@media (max-width: 370px)' in html, '360px 대응 미디어쿼리')
    check('box-sizing: border-box' in html and 'min-width: 0' in html, '박스 모델·min-width 0')

    print('== index.html 푸터 링크 ==')
    idx = open(HTML_PATH, encoding='utf-8').read()
    check('<a class="app-foot-link" href="/privacy">개인정보처리방침</a>' in idx, '푸터 개인정보처리방침 링크(/privacy)')
    foot = idx[idx.rfind('id="appFoot"') - 60: idx.rfind('id="appFoot"') + 600]
    check('id="appVersionText">v2.8.1<' in foot, '기존 푸터 버전 v2.8.1 유지')
    check('href="/privacy"' in foot, '링크가 푸터(#appFoot) 안에 위치')
    check('id="appVersionText">v2.8.1<' in idx, '푸터 버전 v2.8.1(문자열) 유지')
    check(".app-foot-link {" in idx, '.app-foot-link 스타일 정의')
    check('id="appRecipeCount"' in idx and 'id="appSkuCount"' in idx, '레시피·SKU 개수 표시 유지')

    print('== sw.js 프리캐시 ==')
    sw = open(SW_PATH, encoding='utf-8').read()
    check("CACHE_NAME = 'heendungi-meal-v2.8.1'" in sw, 'CACHE_NAME heendungi-meal-v2.8.1 유지')
    check("CACHE_VERSION = 'v2.8.1'" in sw, 'CACHE_VERSION v2.8.1 유지')
    m = re.search(r'var PRECACHE_URLS = \[(.*?)\];', sw, re.S)
    pre = re.findall(r"'([^']+)'", m.group(1)) if m else []
    check("./privacy.html" in pre, 'PRECACHE_URLS 에 ./privacy.html 포함')
    check(len(pre) >= 13, 'PRECACHE_URLS %d개' % len(pre))
    check("request.mode === 'navigate'" in sw and 'function networkFirst' in sw, 'HTML(navigate) network-first 규칙 유지')
    check(os.path.isfile(PRIVACY_PATH), '프리캐시 대상 privacy.html 실제 파일 존재')

    print('== _redirects (/privacy.html 200 리라이트) ==')
    rp = os.path.join(REPO, '_redirects')
    check(os.path.isfile(rp), '_redirects 존재')
    if os.path.isfile(rp):
        rtxt = open(rp, encoding='utf-8').read()
        check('/privacy.html /privacy 200' in rtxt, '_redirects: /privacy.html → /privacy 200 리라이트')


def live_checks():
    print('== 라이브 검증 (%s) ==' % BASE)
    for path in ('/privacy', '/privacy.html'):
        url = BASE + path
        status = None
        headers = {}
        body = ''
        for attempt in range(5):
            try:
                status, headers, body = fetch(url)
                break
            except Exception as e:
                print('  .. retry %d %s (%s)' % (attempt + 1, path, e))
                time.sleep(5)
        check(status == 200, 'GET %s → HTTP 200, 리다이렉트 없음 (실제 %s)' % (path, status))
        ct = headers.get('Content-Type') or headers.get('content-type') or ''
        check('text/html' in ct, '%s Content-Type text/html (%s)' % (path, ct))
        cc = headers.get('Cache-Control') or headers.get('cache-control') or ''
        check('max-age=0' in cc or 'must-revalidate' in cc, '%s HTML 재검증 캐시 헤더 (%s)' % (path, cc))
        check('개인정보처리방침' in body and '시행일: 2027-01-02' in body, '%s 본문에 제목·시행일' % path)
        check('href="/"' in body and '← 앱으로 돌아가기' in body, '%s 상단 돌아가기 버튼' % path)
        check('paboo033@gmail.com' in body and '글빛공방' in body, '%s 운영자·문의 이메일' % path)
        check('Cloudflare Web Analytics' in body and 'localStorage' in body, '%s 방문통계·저장소 조항' % path)

    status, _, body = fetch(BASE + '/')
    check(status == 200, 'GET / → HTTP 200 (실제 %s)' % status)
    check('<a class="app-foot-link" href="/privacy">개인정보처리방침</a>' in body, '라이브 index.html 푸터 privacy 링크')
    check('id="appVersionText">v2.8.1<' in body, '라이브 index.html v2.8.1 유지')

    status, _, body = fetch(BASE + '/sw.js')
    check(status == 200 and './privacy.html' in body, '라이브 sw.js 프리캐시에 privacy.html 포함')
    check('heendungi-meal-v2.8.1' in body, '라이브 sw.js CACHE_NAME v2.8.1')


def main():
    local_checks()
    if '--live' in sys.argv:
        live_checks()
    print()
    if FAILS:
        print('FAILED: %d' % len(FAILS))
        for f in FAILS:
            print(' - ' + f)
        sys.exit(1)
    print('ALL CHECKS PASSED')


if __name__ == '__main__':
    main()
