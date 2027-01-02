#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""흰둥이 초간단 식단 — /en/recipes/ 영어판 레시피 (틱톡 @happyjoin033 영어 K-Food 16편) 정적 페이지 생성 스크립트

입력
  - data/recipes_en.json        (영어 레시피 16편 — 틱톡 URL·제목 + 한국어 DB 를 번역한 재료/단계/안전 + Approx. USD)
  - data/recipes_featured.json  (한국어 원문 DB — ko_slug 로 kcal·단백질·원가를 교차 검증)

출력
  - en/recipes/en.css
  - en/recipes/index.html          (/en/recipes/ 목록 — 16장 카드 · 검색 · 카테고리/가격 필터 · Watch on TikTok · 공유)
  - en/recipes/<slug>/index.html   (상세 16편 — TikTok oEmbed 플레이어 · Watch on TikTok · Recipe JSON-LD · 공유 · 관련 4편)
  - sitemap.xml                    (기존 한국어 URL 뒤에 /en/recipes/ + 16개 상세 URL 추가. 기존 EN 항목은 지우고 다시 씀)

새 틱톡 영어 영상 추가 방법
  1) data/recipes_en.json items 맨 뒤에 항목 1개 추가
     (ep · slug · title_en · title_ko · ko_slug · tiktok_url · video_id · posted · duration_s · category · tags ·
      kcal · protein_g · time_min · cost_krw · price_usd · price_basis · summary · ingredients · steps · safety · thumb)
  2) en/recipes/thumbs/epNN.webp (480×360) 썸네일 추가 (없으면 이모지 카드로 자동 대체)
  3) python3 scripts/build_en_recipes.py   → 목록·상세·sitemap 한 번에 재빌드

원칙
  - 외부 스크립트·추적·폰트 CDN 없음. TikTok 플레이어는 공식 oEmbed 응답의 iframe(src) 그대로.
  - 수치는 data/recipes_en.json 값만 표기. USD 는 'Approx. $X.XX' 대략치.
  - 한국어 /recipes/ 553편과 메인 앱은 건드리지 않는다(공용 CSS /recipes/recipes.css 만 링크).

사용법
    python3 scripts/build_en_recipes.py            # 생성
    python3 scripts/build_en_recipes.py --check    # 데이터 검증만
"""
import argparse
import html
import json
import os
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
DATA_PATH = os.path.join(REPO, 'data', 'recipes_en.json')
FEATURED_PATH = os.path.join(REPO, 'data', 'recipes_featured.json')
CATALOG_PATH = os.path.join(REPO, 'data', 'recipes_catalog.json')
EXPECTED_COUNT = 17
EN_DIR = os.path.join(REPO, 'en', 'recipes')
EN_CSS_PATH = os.path.join(EN_DIR, 'en.css')
SITEMAP_PATH = os.path.join(REPO, 'sitemap.xml')
TIKTOK_PROFILE = 'https://www.tiktok.com/@happyjoin033'
SLUG_RE = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')
OEMBED = 'https://www.tiktok.com/oembed?url=%s'
PLAYER = ('https://www.tiktok.com/player/v1/%s?embed_from=oembed&music_info=1&description=1'
          '&autoplay=1&muted=1')
PAGE_SIZE = 16


def esc(s):
    return html.escape(str(s), quote=True)


def jsonld(obj):
    s = json.dumps(obj, ensure_ascii=False, indent=None, separators=(',', ':'))
    return s.replace('</', '<\\/')


def num_text(v):
    if v is None:
        return None
    f = float(v)
    if f == int(f):
        return str(int(f))
    return ('%.1f' % f).rstrip('0').rstrip('.')


def usd_text(v):
    return 'Approx. $%.2f' % float(v)


def band_of(price_usd):
    p = float(price_usd)
    if p < 2.0:
        return 'under2'
    if p < 3.0:
        return '2to3'
    return '3plus'


def duration_label(sec):
    s = int(round(float(sec)))
    return '%d:%02d' % (s // 60, s % 60)


def tiktok_embed(video_id):
    return PLAYER % video_id


def oembed_url(tiktok_url):
    return OEMBED % urllib.parse.quote(tiktok_url, safe='')


def lower_first(s):
    return s[:1].lower() + s[1:] if s else s


def ingredient_line(ing):
    """'2 eggs' · 'about 1/2 tube (150g) silken (soft) tofu' 처럼 JSON-LD recipeIngredient 문장을 만든다."""
    return ('%s %s' % (ing['amount'], lower_first(ing['name']))).strip()


def load_data():
    with open(DATA_PATH, encoding='utf-8') as f:
        doc = json.load(f)
    with open(FEATURED_PATH, encoding='utf-8') as f:
        feat = {i['slug']: i for i in json.load(f)['items']}
    with open(CATALOG_PATH, encoding='utf-8') as f:
        cat = {i['slug']: i for i in json.load(f)['items']}
    # featured DB 우선, 없으면 한국어 /recipes/ 전체 카탈로그(hd-NNN 페이지)에서 찾는다 (17편 HD676부터).
    ko = dict(cat)
    ko.update(feat)
    return doc, ko


def validate(doc, feat):
    errs = []
    if doc.get('schema') != 'heendungi-en-recipes-v1':
        errs.append('schema != heendungi-en-recipes-v1')
    items = doc.get('items') or []
    if len(items) != EXPECTED_COUNT:
        errs.append('items %d편이어야 함 (현재 %d)' % (EXPECTED_COUNT, len(items)))
    cats = set(c['key'] for c in doc.get('categories', []))
    bands = set(b['key'] for b in doc.get('price_bands', []))
    seen_slug, seen_vid = set(), set()
    for i, it in enumerate(items):
        tag = 'ep%s %s' % (it.get('ep'), it.get('slug'))
        if it.get('ep') != i + 1:
            errs.append('%s: ep 번호가 순서(%d)와 다름' % (tag, i + 1))
        if not SLUG_RE.match(it.get('slug', '')):
            errs.append('%s: slug 형식 오류' % tag)
        if it.get('slug') in seen_slug:
            errs.append('%s: slug 중복' % tag)
        seen_slug.add(it.get('slug'))
        vid = it.get('video_id', '')
        if not re.match(r'^\d{15,25}$', vid):
            errs.append('%s: video_id 형식 오류' % tag)
        if vid in seen_vid:
            errs.append('%s: video_id 중복' % tag)
        seen_vid.add(vid)
        if it.get('tiktok_url') != 'https://www.tiktok.com/@happyjoin033/video/%s' % vid:
            errs.append('%s: tiktok_url 이 video_id 와 불일치' % tag)
        k = feat.get(it.get('ko_slug'))
        if not k:
            errs.append('%s: ko_slug(%s) 가 한국어 레시피 DB(featured/catalog) 에 없음' % (tag, it.get('ko_slug')))
        else:
            if k['title'] != it.get('title_ko'):
                errs.append('%s: title_ko 가 ko_slug 원문(%s)과 다름' % (tag, k['title']))
            if k['kcal'] != it.get('kcal'):
                errs.append('%s: kcal %s != 한국어 DB %s' % (tag, it.get('kcal'), k['kcal']))
            if k['protein_g'] != it.get('protein_g'):
                errs.append('%s: protein_g %s != 한국어 DB %s' % (tag, it.get('protein_g'), k['protein_g']))
            if k['cost_krw'] != it.get('cost_krw'):
                errs.append('%s: cost_krw %s != 한국어 DB %s' % (tag, it.get('cost_krw'), k['cost_krw']))
            if len(k['ingredients']) != len(it.get('ingredients', [])):
                # 13편은 한국어 DB note 에만 있는 물 1큰술을 재료 목록에 넣어 1개 많다.
                if not it.get('ingredients_extra_ok'):
                    errs.append('%s: 재료 수 %d != 한국어 DB %d (의도한 차이면 ingredients_extra_ok=true)'
                                % (tag, len(it.get('ingredients', [])), len(k['ingredients'])))
            if len(k['steps']) != len(it.get('steps', [])):
                errs.append('%s: 조리 단계 수 %d != 한국어 DB %d' % (tag, len(it.get('steps', [])), len(k['steps'])))
        if it.get('category') not in cats:
            errs.append('%s: category %s' % (tag, it.get('category')))
        if not it.get('ingredients') or not it.get('steps') or not it.get('safety'):
            errs.append('%s: ingredients/steps/safety 비어 있음' % tag)
        for ing in it.get('ingredients', []):
            if not ing.get('name') or not ing.get('amount'):
                errs.append('%s: 재료 name/amount 누락' % tag)
        for sf in it.get('safety', []):
            if not sf.get('item') or not sf.get('note'):
                errs.append('%s: safety item/note 누락' % tag)
        price = float(it.get('price_usd') or 0)
        if price <= 0:
            errs.append('%s: price_usd 없음' % tag)
        else:
            exp_band = band_of(price)
            if it.get('price_band') != exp_band:
                errs.append('%s: price_band %s != 계산값 %s' % (tag, it.get('price_band'), exp_band))
            if it.get('price_basis') == 'est':
                calc = round(it['cost_krw'] / float(doc['krw_per_usd']), 2)
                if abs(calc - price) > 0.011:
                    errs.append('%s: est price_usd %.2f != cost_krw/%s = %.2f' % (tag, price, doc['krw_per_usd'], calc))
        if it.get('price_basis') not in ('caption', 'est'):
            errs.append('%s: price_basis 는 caption|est' % tag)
        if not (it.get('price_band') in bands):
            errs.append('%s: 알 수 없는 price_band' % tag)
        if not re.match(r'^\d{4}-\d{2}-\d{2}$', it.get('posted', '')):
            errs.append('%s: posted 형식' % tag)
        if not it.get('summary'):
            errs.append('%s: summary 없음' % tag)
    return errs


CSS = r"""/* Heendungi Easy K-Food — /en/recipes/ 전용 추가 스타일
 * 공용 /recipes/recipes.css (크림 #FBF6EE · 밤색 #4F2817 · 벽돌색 #B84438) 위에 얹는다.
 * 모바일 우선 · 외부 폰트/스크립트 없음 · 가로 넘침 없음.
 */
.en-top-actions { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; min-width: 0; }
.lang-btn {
  display: inline-flex; align-items: center; justify-content: center; min-height: 44px; padding: 0 13px;
  border-radius: 999px; border: 2px solid var(--line); background: var(--card); color: var(--brown);
  font-size: 13px; font-weight: 800; text-decoration: none; white-space: nowrap; line-height: 1.2;
}
.lang-btn:active { transform: scale(.98); }
.lang-btn:focus-visible { outline: 3px solid var(--brick); outline-offset: 2px; }
.en-hero-tag { white-space: normal; }
.page-hero h1 { letter-spacing: -.02em; word-break: normal; }
.en-count-line b { color: var(--brick-deep); font-weight: 900; }

/* ---------- 목록 카드 ---------- */
.en-grid { display: grid; grid-template-columns: 1fr; gap: 12px; }
.en-card {
  display: flex; flex-direction: column; min-width: 0; background: var(--card);
  border: 2px solid var(--line); border-radius: 18px; overflow: hidden;
  transition: box-shadow .15s ease, border-color .15s ease;
}
.en-card[hidden] { display: none; }
@media (hover: hover) { .en-card:hover { border-color: #D9AE89; box-shadow: 0 6px 16px rgba(79, 40, 23, .10); } }
.en-card-link { display: flex; gap: 12px; padding: 10px; text-decoration: none; min-width: 0; }
.en-card-link:focus-visible { outline: 3px solid var(--brick); outline-offset: -3px; border-radius: 14px; }
.en-thumb {
  position: relative; flex: 0 0 112px; width: 112px; height: 84px; border-radius: 12px;
  overflow: hidden; background: #EFE4D4;
}
.en-thumb img { width: 100%; height: 100%; object-fit: cover; }
.en-thumb .en-art {
  position: absolute; inset: 0; display: flex; align-items: center; justify-content: center;
  font-size: 40px; line-height: 1; background: linear-gradient(140deg, #FFF3E2, #FFE1C2);
}
.en-thumb.art-side .en-art { background: linear-gradient(140deg, #F0F6E9, #DCECD0); }
.en-thumb.art-quick .en-art { background: linear-gradient(140deg, #FDEEE7, #F9D9CF); }
.en-ep {
  position: absolute; left: 5px; top: 5px; padding: 2px 6px; border-radius: 999px;
  background: rgba(47, 22, 11, .82); color: #FFFFFF; font-size: 10px; font-weight: 800; letter-spacing: .02em;
}
.en-card-body { display: flex; flex-direction: column; gap: 3px; min-width: 0; flex: 1; }
.en-title { margin: 0; font-size: 15px; font-weight: 900; line-height: 1.28; color: var(--brown); letter-spacing: -.01em; overflow-wrap: break-word; }
.en-ko { font-size: 12px; font-weight: 700; color: var(--brown-quiet); line-height: 1.35; overflow-wrap: break-word; }
.en-chips { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 3px; }
.en-chips span {
  padding: 3px 7px; border-radius: 8px; background: var(--chip); color: var(--brown-soft);
  font-size: 10.5px; font-weight: 700; line-height: 1.3; white-space: nowrap;
}
.en-chips .price { background: var(--gold-soft); color: #7A4A12; }
.en-card-actions { display: flex; gap: 6px; padding: 0 10px 10px; }
.tt-mini {
  flex: 1 1 auto; display: inline-flex; align-items: center; justify-content: center; gap: 4px;
  min-height: 42px; padding: 0 10px; border-radius: 999px; background: #111111; color: #FFFFFF;
  font-size: 12.5px; font-weight: 800; text-decoration: none; white-space: nowrap;
}
.tt-mini:active { transform: scale(.985); }
.tt-mini:focus-visible, .tt-btn:focus-visible { outline: 3px solid var(--brick); outline-offset: 2px; }
.share-btn.share-mini { flex: 0 0 auto; min-height: 42px; gap: 5px; padding: 0 12px 0 10px; font-size: 12.5px; box-shadow: none; }
.share-btn.share-mini .share-ico { width: 15px; height: 15px; }
@media (max-width: 520px) {
  .en-top-actions { gap: 4px; flex-wrap: nowrap; }
  .lang-btn { min-height: 34px; padding: 0 8px; font-size: 11.5px; }
  .topbar .brand-name { font-size: 13px; line-height: 1.15; max-width: 86px; white-space: normal; }
  .topbar .brand { gap: 6px; }
  .topbar .brand-avatar { width: 34px; height: 34px; }
}
@media (max-width: 420px) {
  /* 로그인 배지가 붙어도 360px에서 한 줄에 들어가게 컴팩트하게 */
  .topbar .brand-name { font-size: 11.5px; max-width: 72px; }
  .en-top-actions .lang-btn { padding: 0 7px; }
  .en-top-actions .auth-user { max-width: 64px; padding: 8px 8px; font-size: 11px; }
  .en-top-actions .auth-btn { padding: 0 8px; }
}
@media (min-width: 620px) {
  .en-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
  .en-card-link { flex-direction: column; gap: 9px; }
  .en-thumb { width: 100%; height: auto; aspect-ratio: 4 / 3; flex: 0 0 auto; }
  .en-title { font-size: 15.5px; }
}
@media (min-width: 960px) {
  .en-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }
}

/* ---------- 상세 ---------- */
.ko-name { margin: 7px 0 0; font-size: 13.5px; font-weight: 700; color: var(--brown-quiet); line-height: 1.5; }
.ko-name a { color: var(--brick-deep); font-weight: 800; text-decoration: underline; text-underline-offset: 2px; }
.d-hero h1 { letter-spacing: -.02em; word-break: normal; }
.tt-btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 8px; min-height: 54px; padding: 0 26px;
  border-radius: 999px; background: #111111; color: #FFFFFF; font-size: 16px; font-weight: 900;
  letter-spacing: -.01em; text-decoration: none; white-space: nowrap; box-shadow: 0 6px 14px rgba(0, 0, 0, .18);
}
.tt-btn:active { transform: scale(.985); }
.video-src { text-align: center; }
.video-src a { color: var(--brick-deep); font-weight: 800; text-decoration: underline; text-underline-offset: 2px; }
.safety li b { color: var(--brown); font-weight: 800; }
@media (max-width: 520px) {
  .video-actions .tt-btn { width: 100%; }
  .video-actions .share-btn { width: 100%; }
}
@media (max-width: 359px) {
  .en-card-link { gap: 9px; padding: 8px; }
  .en-thumb { flex-basis: 92px; width: 92px; height: 69px; }
  .en-title { font-size: 14px; }
}
"""

SHARE_JS = r"""<script>
(function () {
  var toastTimer = null;
  function showToast(msg) {
    var t = document.getElementById('shareToast');
    if (!t) return;
    t.textContent = msg;
    t.classList.add('show');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.classList.remove('show'); }, 2000);
  }
  function legacyCopy(url) {
    var ok = false;
    try {
      var ta = document.createElement('textarea');
      ta.value = url;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.top = '0';
      ta.style.left = '-9999px';
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      ok = !!(document.execCommand && document.execCommand('copy'));
      document.body.removeChild(ta);
    } catch (e) { ok = false; }
    showToast(ok ? 'Link copied!' : 'Copy the link from the address bar.');
    return ok;
  }
  function copyUrl(url) {
    try {
      if (typeof navigator !== 'undefined' && navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
        navigator.clipboard.writeText(url).then(function () {
          showToast('Link copied!');
        }).catch(function () {
          legacyCopy(url);
        });
        return;
      }
    } catch (e) {}
    legacyCopy(url);
  }
  function shareFrom(btn) {
    var url = btn.getAttribute('data-share-url') || '';
    if (!url && typeof location !== 'undefined') url = location.href;
    var title = btn.getAttribute('data-share-title') || document.title;
    var text = btn.getAttribute('data-share-text') || title;
    try {
      if (typeof navigator !== 'undefined' && typeof navigator.share === 'function') {
        navigator.share({ title: title, text: text, url: url }).catch(function (err) {
          if (err && err.name === 'AbortError') return;
          copyUrl(url);
        });
        return;
      }
    } catch (e) {}
    copyUrl(url);
  }
  var btns = document.querySelectorAll('[data-share-url]');
  Array.prototype.forEach.call(btns, function (btn) {
    btn.addEventListener('click', function (ev) {
      if (ev && ev.preventDefault) ev.preventDefault();
      shareFrom(btn);
    });
  });
  window.__heendungiShare = { copyUrl: copyUrl, shareFrom: shareFrom };
})();
</script>"""

INDEX_FILTER_JS = r"""<script>
(function () {
  var grid = document.getElementById('recipeGrid');
  if (!grid) return;
  var cards = Array.prototype.slice.call(grid.querySelectorAll('.en-card'));
  var total = cards.length;
  var state = { cat: 'all', band: 'all', q: '' };
  var search = document.getElementById('recipeSearch');
  var clearBtn = document.getElementById('searchClear');
  var countEl = document.getElementById('resultCount');
  var shownEl = document.getElementById('shownText');
  var emptyBox = document.getElementById('emptyBox');
  var resetBtn = document.getElementById('emptyReset');

  function norm(s) {
    s = (s || '').toLowerCase();
    try { s = s.normalize('NFKD'); } catch (e) {}
    return s;
  }
  function apply() {
    var shown = 0;
    for (var i = 0; i < cards.length; i++) {
      var c = cards[i];
      var ok = true;
      if (state.cat !== 'all' && c.getAttribute('data-cat') !== state.cat) ok = false;
      if (ok && state.band !== 'all' && c.getAttribute('data-band') !== state.band) ok = false;
      if (ok && state.q) {
        var hay = c.getAttribute('data-q') || '';
        var words = state.q.split(/\s+/);
        for (var w = 0; w < words.length; w++) {
          if (words[w] && hay.indexOf(words[w]) === -1) { ok = false; break; }
        }
      }
      if (ok) { c.removeAttribute('hidden'); shown++; } else { c.setAttribute('hidden', ''); }
    }
    if (countEl) countEl.textContent = String(shown);
    if (shownEl) shownEl.textContent = 'Showing ' + shown + ' of ' + total + ' recipes';
    if (emptyBox) { if (shown === 0) emptyBox.classList.add('show'); else emptyBox.classList.remove('show'); }
    if (clearBtn) { if (state.q) clearBtn.classList.add('show'); else clearBtn.classList.remove('show'); }
  }
  function setPressed(list, attr, val) {
    Array.prototype.forEach.call(list, function (b) {
      b.setAttribute('aria-pressed', b.getAttribute(attr) === val ? 'true' : 'false');
    });
  }
  var catBtns = document.querySelectorAll('#catChips .cat-chip');
  Array.prototype.forEach.call(catBtns, function (b) {
    b.addEventListener('click', function () {
      state.cat = b.getAttribute('data-cat');
      setPressed(catBtns, 'data-cat', state.cat);
      apply();
    });
  });
  var priceBtns = document.querySelectorAll('#priceChips .price-chip');
  Array.prototype.forEach.call(priceBtns, function (b) {
    b.addEventListener('click', function () {
      state.band = b.getAttribute('data-price');
      setPressed(priceBtns, 'data-price', state.band);
      apply();
    });
  });
  if (search) {
    search.addEventListener('input', function () {
      state.q = norm(search.value).trim();
      apply();
    });
    search.addEventListener('search', function () {
      state.q = norm(search.value).trim();
      apply();
    });
  }
  if (clearBtn) {
    clearBtn.addEventListener('click', function () {
      if (search) { search.value = ''; search.focus(); }
      state.q = '';
      apply();
    });
  }
  if (resetBtn) {
    resetBtn.addEventListener('click', function () {
      state.cat = 'all'; state.band = 'all'; state.q = '';
      if (search) search.value = '';
      setPressed(catBtns, 'data-cat', 'all');
      setPressed(priceBtns, 'data-price', 'all');
      apply();
    });
  }
  apply();
})();
</script>"""


def head_common(site, title, desc, canonical, og_image, og_type, extra_jsonld, alternate_ko=None):
    out = []
    out.append('<!DOCTYPE html>')
    out.append('<html lang="en">')
    out.append('<head>')
    out.append('<meta charset="utf-8">')
    out.append('<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">')
    out.append('<meta name="theme-color" content="#FBF6EE">')
    out.append('<title>%s</title>' % esc(title))
    out.append('<meta name="description" content="%s">' % esc(desc))
    out.append('<link rel="canonical" href="%s">' % esc(canonical))
    if alternate_ko:
        out.append('<link rel="alternate" hreflang="ko" href="%s">' % esc(alternate_ko))
    out.append('<link rel="apple-touch-icon" href="/assets/icons/apple-touch-icon.png">')
    out.append('<link rel="icon" type="image/png" sizes="192x192" href="/assets/icons/icon-192.png">')
    out.append('<link rel="stylesheet" href="/recipes/recipes.css?v=2.9.6">')
    out.append('<link rel="stylesheet" href="/recipes/engagement.css?v=2.9.6">')
    out.append('<link rel="stylesheet" href="/en/recipes/en.css?v=2.9.6">')
    out.append('<meta property="og:type" content="%s">' % og_type)
    out.append('<meta property="og:site_name" content="Heendungi Easy K-Food">')
    out.append('<meta property="og:locale" content="en_US">')
    out.append('<meta property="og:title" content="%s">' % esc(title))
    out.append('<meta property="og:description" content="%s">' % esc(desc))
    out.append('<meta property="og:url" content="%s">' % esc(canonical))
    out.append('<meta property="og:image" content="%s">' % esc(og_image))
    out.append('<meta name="twitter:card" content="summary_large_image">')
    out.append('<meta name="twitter:title" content="%s">' % esc(title))
    out.append('<meta name="twitter:description" content="%s">' % esc(desc))
    for obj in (extra_jsonld or []):
        out.append('<script type="application/ld+json">%s</script>' % jsonld(obj))
    out.append('</head>')
    return '\n'.join(out)


def foot(doc, disclaimer=True):
    rows = []
    if disclaimer:
        rows.append('  <p class="disclaimer">Prices and nutrition are rough estimates. USD is approximate (about 1 USD ≈ %s KRW); the Korean won cost comes from the Heendungi recipe DB. Actual prices, stock and expiry dates depend on your store and the product package.</p>'
                    % '{:,}'.format(int(doc['krw_per_usd'])))
    rows.append('  <footer class="site-foot">')
    rows.append('    <p><a href="/en/recipes/">Easy K-Food</a><span class="dot">·</span><a href="/recipes/" hreflang="ko" lang="ko">한국어 레시피 백과</a><span class="dot">·</span><a href="/">Meal calculator</a><span class="dot">·</span><a href="/privacy">Privacy</a></p>')
    rows.append('    <p><span class="foot-name">Heendungi Easy K-Food</span> · TikTok <a href="%s" target="_blank" rel="noopener">@happyjoin033</a></p>' % TIKTOK_PROFILE)
    rows.append('  </footer>')
    rows.append('  <div class="share-toast" id="shareToast" role="status" aria-live="polite"></div>')
    rows.append('</div>')
    rows.append(SHARE_JS)
    rows.append('<script src="/recipes/engagement.js?v=2.9.6" defer></script>')
    return '\n'.join(rows)


SHARE_SVG = ('<svg class="share-ico" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" '
             'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'
             '<path d="M12 15.5V4"/><path d="M8 8l4-4 4 4"/><path d="M5 12.5v6A1.5 1.5 0 0 0 6.5 20h11a1.5 1.5 0 0 0 1.5-1.5v-6"/></svg>')


def share_button(canonical, title, text, label='Share', extra_class=''):
    cls = 'share-btn' + ((' ' + extra_class) if extra_class else '')
    return ('<button class="%s" type="button" data-share-url="%s" data-share-title="%s" data-share-text="%s">%s<span class="share-label">%s</span></button>'
            % (cls, esc(canonical), esc(title), esc(text), SHARE_SVG, esc(label)))


def detail_share_text(it):
    return '%s (Korean: %s) · %s · %s · %s' % (
        it['title_en'], it['title_ko'], usd_text(it['price_usd']), '%s min' % it['time_min'], '%s kcal' % num_text(it['kcal']))


def like_button_html(slug, label='Like'):
    """v2.9.2: 좋아요 토글 버튼 — /recipes/engagement.js 가 #likeBtn 을 찾아 동작한다."""
    return ('<button class="like-btn" id="likeBtn" type="button" data-slug="%s" aria-pressed="false" aria-label="%s">'
            '<span class="like-ico" id="likeIco" aria-hidden="true">🤍</span> '
            '<span class="like-label">%s</span> <span class="like-count" id="likeCount" aria-busy="true">–</span></button>'
            % (esc(slug), esc(label), esc(label)))


def comments_section_html(slug):
    """v2.9.2: 댓글 섹션 (영어 라벨) — 서버에 plain text 저장, 화면에는 JS 가 textContent 로만 그린다."""
    return f'''    <section class="card comments" id="comments" data-slug="{esc(slug)}" aria-labelledby="sec-comments">
      <h2 id="sec-comments">💬 Comments <span class="sub"><span id="commentCount">–</span></span></h2>
      <form class="cmt-form" id="commentForm" novalidate>
        <input class="cmt-nick" id="cmtNick" type="text" maxlength="16" autocomplete="off" placeholder="Nickname (optional, max 16)" aria-label="Nickname (optional, max 16)">
        <textarea class="cmt-body" id="cmtBody" rows="2" maxlength="300" placeholder="Write a comment (2–300 characters)" aria-label="Comment (2–300 characters)"></textarea>
        <div class="cmt-row">
          <span class="cmt-hint">Be kind — links and rude words are blocked automatically.</span>
          <button class="cmt-submit" id="cmtSubmit" type="submit">Post</button>
        </div>
      </form>
      <p class="cmt-msg" id="cmtMsg" role="status" aria-live="polite"></p>
      <ul class="cmt-list" id="cmtList"></ul>
      <p class="cmt-empty" id="cmtEmpty">Be the first to comment.</p>
    </section>
'''


def card_html(it, site, cat_map):
    cat = cat_map[it['category']]
    canonical = '%s/en/recipes/%s/' % (site, it['slug'])
    q = ' '.join([it['title_en'], it['title_ko'], cat['label'], it['slug'].replace('-', ' '),
                  ' '.join(it.get('tags', [])), ' '.join(g['name'] for g in it['ingredients']),
                  'ep %02d' % it['ep']]).lower()
    thumb_file = os.path.join(EN_DIR, it['thumb']) if it.get('thumb') else ''
    if thumb_file and os.path.isfile(thumb_file):
        thumb = ('<span class="en-thumb"><img src="/en/recipes/%s" alt="%s — Korean %s recipe" width="480" height="360" loading="lazy" decoding="async">'
                 '<span class="en-ep">EP %02d</span></span>'
                 % (esc(it['thumb']), esc(it['title_en']), esc(it['title_ko']), it['ep']))
    else:
        thumb = ('<span class="en-thumb art-%s"><span class="en-art" aria-hidden="true">%s</span>'
                 '<span class="en-ep">EP %02d</span></span>' % (it['category'], cat['icon'], it['ep']))
    sh_title = '%s — Heendungi Easy K-Food' % it['title_en']
    rows = []
    rows.append('      <article class="en-card" data-cat="%s" data-band="%s" data-ep="%02d" data-slug="%s" data-q="%s">'
                % (esc(it['category']), band_of(it['price_usd']), it['ep'], esc(it['slug']), esc(q)))
    rows.append('        <a class="en-card-link" href="/en/recipes/%s/">' % esc(it['slug']))
    rows.append('          ' + thumb)
    rows.append('          <div class="en-card-body">')
    rows.append('            <span class="r-cat">%s %s</span>' % (cat['icon'], esc(cat['label'])))
    rows.append('            <h2 class="en-title">%s</h2>' % esc(it['title_en']))
    rows.append('            <span class="en-ko" lang="ko">%s</span>' % esc(it['title_ko']))
    rows.append('            <span class="en-chips"><span>⏱ %s min</span><span class="price">%s</span><span>%s g protein</span><span>%s kcal</span></span>'
                % (it['time_min'], esc(usd_text(it['price_usd'])), num_text(it['protein_g']), num_text(it['kcal'])))
    rows.append('          </div>')
    rows.append('        </a>')
    rows.append('        <div class="en-card-actions">')
    rows.append('          <a class="tt-mini" href="%s" target="_blank" rel="noopener">▶ Watch on TikTok</a>' % esc(it['tiktok_url']))
    rows.append('          ' + share_button(canonical, sh_title, detail_share_text(it), label='Share', extra_class='share-mini'))
    rows.append('        </div>')
    rows.append('      </article>')
    return '\n'.join(rows)


def build_index(doc, items):
    site = doc['site_url'].rstrip('/')
    cat_map = {c['key']: c for c in doc['categories']}
    bands = doc['price_bands']
    n = len(items)
    canonical = site + '/en/recipes/'
    title = 'Heendungi Easy K-Food — %d Easy Korean Recipes from TikTok' % n
    desc = ('Easy Korean recipes from our TikTok @happyjoin033 — %d short K-Food dishes with cup-and-spoon measures, '
            'gram weights, food-safety tips and approximate cost in USD. One-pan rice bowls, soups and sides, ready in minutes.' % n)
    jsonlds = [{
        '@context': 'https://schema.org',
        '@type': 'CollectionPage',
        'name': 'Heendungi Easy K-Food',
        'description': desc,
        'url': canonical,
        'inLanguage': 'en',
        'isPartOf': {'@type': 'WebSite', 'name': 'Heendungi Easy K-Food', 'url': site + '/en/recipes/'},
        'mainEntity': {
            '@type': 'ItemList',
            'numberOfItems': n,
            'itemListElement': [
                {'@type': 'ListItem', 'position': i + 1, 'name': it['title_en'],
                 'url': '%s/en/recipes/%s/' % (site, it['slug'])}
                for i, it in enumerate(items)
            ],
        },
    }]
    out = []
    out.append(head_common(site, title, desc, canonical, site + '/en/recipes/' + items[0]['thumb'], 'website', jsonlds))
    out.append('<body>')
    out.append('<div class="wrap">')
    out.append('  <header class="topbar">')
    out.append('    <a class="brand" href="/en/recipes/" aria-label="Heendungi Easy K-Food home">')
    out.append('      <img class="brand-avatar" src="/assets/heendungi_apron.webp" alt="Heendungi" width="42" height="42" decoding="async">')
    out.append('      <span class="brand-name">Heendungi Easy K-Food</span>')
    out.append('    </a>')
    out.append('    <div class="en-top-actions">')
    out.append('      <a class="lang-btn" href="/recipes/" hreflang="ko" lang="ko">🇰🇷 한국어</a>')
    out.append('      <div class="auth-nav" id="authNav" aria-label="Friend account">')
    out.append('        <button class="auth-btn auth-btn-main" type="button" data-auth-action="login">Log in</button>')
    out.append('        <button class="auth-btn" type="button" data-auth-action="register">Join</button>')
    out.append('      </div>')
    out.append('    </div>')
    out.append('  </header>')
    out.append('')
    out.append('  <main>')
    out.append('    <div class="page-hero">')
    out.append('      <span class="badge en-hero-tag">🎵 From TikTok @happyjoin033 · %d recipes</span>' % n)
    out.append('      <h1>Easy Korean Recipes,<br>one pan at a time</h1>')
    out.append('      <p class="hero-sub">Short, budget-friendly K-Food from our TikTok — everyday cup-and-spoon measures with grams and mL, clear steps and food-safety tips for every ingredient.</p>')
    out.append('      <div class="hero-cta">')
    out.append('        <a class="cta-btn" href="%s" target="_blank" rel="noopener">▶ TikTok @happyjoin033</a>' % TIKTOK_PROFILE)
    out.append('        ' + share_button(canonical, 'Heendungi Easy K-Food — %d Easy Korean Recipes' % n,
                                            'Easy Korean recipes from TikTok @happyjoin033 — %d short K-Food dishes' % n, label='Share'))
    out.append('      </div>')
    out.append('    </div>')
    out.append('')
    out.append('    <section class="tools" aria-label="Search and filter recipes">')
    out.append('      <div class="search-box">')
    out.append('        <span class="search-ico" aria-hidden="true">🔍</span>')
    out.append('        <input class="search-input" id="recipeSearch" type="search" inputmode="search" enterkeyhint="search" autocomplete="off" placeholder="Search recipe or ingredient" aria-label="Search recipes by name or ingredient">')
    out.append('        <button class="search-clear" id="searchClear" type="button" aria-label="Clear search">✕</button>')
    out.append('      </div>')
    out.append('      <div class="chip-row" id="catChips" role="group" aria-label="Category">')
    out.append('        <span class="chip-label" aria-hidden="true">Type</span>')
    out.append('        <button class="cat-chip" type="button" data-cat="all" aria-pressed="true">All <span class="n">%d</span></button>' % n)
    for c in doc['categories']:
        cnt = sum(1 for i in items if i['category'] == c['key'])
        out.append('        <button class="cat-chip" type="button" data-cat="%s" aria-pressed="false">%s %s <span class="n">%d</span></button>'
                   % (esc(c['key']), c['icon'], esc(c['label']), cnt))
    out.append('      </div>')
    out.append('      <div class="chip-row" id="priceChips" role="group" aria-label="Approximate cost per serving">')
    out.append('        <span class="chip-label" aria-hidden="true">Cost</span>')
    out.append('        <button class="cat-chip price-chip" type="button" data-price="all" aria-pressed="true">All</button>')
    for b in bands:
        cnt = sum(1 for i in items if band_of(i['price_usd']) == b['key'])
        out.append('        <button class="cat-chip price-chip" type="button" data-price="%s" aria-pressed="false">%s <span class="n">%d</span></button>'
                   % (esc(b['key']), esc(b['label']), cnt))
    out.append('      </div>')
    out.append('    </section>')
    out.append('')
    out.append('    <div class="result-line en-count-line">')
    out.append('      <span>Showing <b id="resultCount">%d</b> of %d recipes</span>' % (n, n))
    out.append('    </div>')
    out.append('')
    out.append('    <section class="en-grid" id="recipeGrid" aria-label="Korean recipes">')
    for it in items:
        out.append(card_html(it, site, cat_map))
    out.append('    </section>')
    out.append('    <div class="empty" id="emptyBox">No recipes match your search. <button type="button" id="emptyReset">Show all %d</button></div>' % n)
    out.append('')
    out.append('    <p class="disclaimer">Approx. USD figures follow the TikTok captions where a caption states a price; otherwise they are the Korean recipe DB cost divided by about %s KRW per USD. Prices and nutrition are only estimates — check your local store and the product package.</p>'
               % '{:,}'.format(int(doc['krw_per_usd'])))
    out.append('  </main>')
    out.append(foot(doc, disclaimer=False))
    out.append(INDEX_FILTER_JS)
    out.append('</body>')
    out.append('</html>')
    return '\n'.join(out) + '\n'


def related_for(it, items):
    others = [x for x in items if x['slug'] != it['slug']]
    same = sorted([x for x in others if x['category'] == it['category']], key=lambda x: abs(x['ep'] - it['ep']))
    rest = sorted([x for x in others if x['category'] != it['category']], key=lambda x: abs(x['ep'] - it['ep']))
    return (same + rest)[:4]


def build_detail(it, items, doc, related):
    site = doc['site_url'].rstrip('/')
    cat_map = {c['key']: c for c in doc['categories']}
    cat = cat_map[it['category']]
    canonical = '%s/en/recipes/%s/' % (site, it['slug'])
    ko_url = '%s/recipes/%s/' % (site, it['ko_slug'])
    title_tag = '%s — Easy Korean Recipe · Heendungi Easy K-Food' % it['title_en']
    desc = '%s %s · %d min · %s · %s · %s g protein' % (
        it['summary'], it['title_ko'], it['time_min'], usd_text(it['price_usd']),
        '%s kcal' % num_text(it['kcal']), num_text(it['protein_g']))
    img_url = '%s/en/recipes/%s' % (site, it['thumb'])
    rec = {
        '@context': 'https://schema.org',
        '@type': 'Recipe',
        'name': it['title_en'],
        'alternateName': it['title_ko'],
        'description': it['summary'],
        'url': canonical,
        'mainEntityOfPage': canonical,
        'image': [img_url],
        'inLanguage': 'en',
        'recipeCategory': cat['label'],
        'keywords': ', '.join(list(it.get('tags', [])) + [it['title_ko']]),
        'recipeYield': '1 serving',
        'recipeIngredient': [ingredient_line(g) for g in it['ingredients']],
        'recipeInstructions': [
            {'@type': 'HowToStep', 'position': i + 1, 'text': s} for i, s in enumerate(it['steps'])
        ],
        'nutrition': {
            '@type': 'NutritionInformation',
            'calories': '%s kcal' % num_text(it['kcal']),
            'proteinContent': '%s g' % num_text(it['protein_g']),
            'servingSize': '1 serving',
        },
        'author': {'@type': 'Organization', 'name': 'Heendungi Easy K-Food', 'url': site + '/en/recipes/'},
        'publisher': {'@type': 'Organization', 'name': '흰둥이 초간단 식단', 'url': site + '/'},
        'recipeCuisine': 'Korean',
        'totalTime': 'PT%dM' % int(it['time_min']),
        'datePublished': it['posted'],
        'sameAs': [it['tiktok_url']],
    }
    bc = {
        '@context': 'https://schema.org',
        '@type': 'BreadcrumbList',
        'itemListElement': [
            {'@type': 'ListItem', 'position': 1, 'name': 'Easy K-Food', 'item': site + '/en/recipes/'},
            {'@type': 'ListItem', 'position': 2, 'name': it['title_en'], 'item': canonical},
        ],
    }
    out = []
    out.append(head_common(site, title_tag, desc, canonical, img_url, 'article', [rec, bc], alternate_ko=ko_url))
    out.append('<body>')
    out.append('<div class="wrap narrow">')
    out.append('  <header class="topbar">')
    out.append('    <a class="back-btn" href="/en/recipes/">← Easy K-Food</a>')
    out.append('    <div class="en-top-actions">')
    out.append('      <a class="lang-btn" href="/recipes/%s/" hreflang="ko" lang="ko">🇰🇷 한국어</a>' % esc(it['ko_slug']))
    out.append('      <span class="badge ep">EP %02d</span>' % it['ep'])
    out.append('    </div>')
    out.append('  </header>')
    out.append('  <nav class="crumbs" aria-label="Breadcrumb">')
    out.append('    <a href="/en/recipes/">Easy K-Food</a><span class="sep">/</span><span aria-current="page">%s</span>' % esc(it['title_en']))
    out.append('  </nav>')
    out.append('  <main>')
    out.append('  <article>')
    out.append('    <div class="d-hero">')
    out.append('      <div class="d-badges">')
    out.append('        <span class="badge cat-%s">%s %s</span>' % (it['category'], cat['icon'], esc(cat['label'])))
    out.append('        <span class="badge role">1 serving</span>')
    out.append('        <span class="badge role">TikTok recipe</span>')
    out.append('      </div>')
    out.append('      <h1>%s</h1>' % esc(it['title_en']))
    out.append('      <p class="ko-name">Korean: <a href="/recipes/%s/" hreflang="ko" lang="ko">%s</a></p>' % (esc(it['ko_slug']), esc(it['title_ko'])))
    out.append('      <p class="d-summary">%s</p>' % esc(it['summary']))
    out.append('      <ul class="fact-chips">')
    out.append('        <li><span class="k">Time</span> about %d min</li>' % it['time_min'])
    out.append('        <li class="cost"><span class="k">Cost</span> %s (≈ %s KRW)</li>' % (esc(usd_text(it['price_usd'])), '{:,}'.format(it['cost_krw'])))
    out.append('        <li><span class="k">Calories</span> about %s kcal</li>' % num_text(it['kcal']))
    out.append('        <li><span class="k">Protein</span> %s g</li>' % num_text(it['protein_g']))
    out.append('      </ul>')
    out.append('      <p class="fine">🎵 TikTok video %s · posted %s · Prices and nutrition are estimates — check your store and the product package.</p>' % (duration_label(it['duration_s']), esc(it['posted'])))
    out.append('    </div>')
    out.append('')
    out.append('    <section class="video-card" aria-label="TikTok video">')
    out.append('      <div class="video-frame">')
    out.append('        <iframe src="%s" title="%s — TikTok video by @happyjoin033" frameborder="0" allow="accelerometer; autoplay; clipboard-write; encrypted-media; fullscreen; gyroscope; picture-in-picture; web-share" allowfullscreen loading="lazy"></iframe>' % (esc(tiktok_embed(it['video_id'])), esc(it['title_en'])))
    out.append('      </div>')
    out.append('      <div class="video-actions">')
    out.append('        <a class="tt-btn" href="%s" target="_blank" rel="noopener">▶ Watch on TikTok</a>' % esc(it['tiktok_url']))
    out.append('        ' + share_button(canonical, '%s — Heendungi Easy K-Food' % it['title_en'], detail_share_text(it), label='Share'))
    out.append('      </div>')
    out.append('      <p class="video-src">TikTok <a href="%s" target="_blank" rel="noopener">@happyjoin033</a> · %s · <a href="%s" target="_blank" rel="noopener" title="TikTok official oEmbed data for this video">oEmbed</a></p>' % (TIKTOK_PROFILE, duration_label(it['duration_s']), esc(oembed_url(it['tiktok_url']))))
    out.append('    </section>')
    out.append('')
    out.append('  <div class="eng-like-row">')
    out.append('    ' + like_button_html(it['slug']))
    out.append('  </div>')
    out.append('')
    out.append('    <section class="card" aria-labelledby="sec-ing">')
    out.append('      <h2 id="sec-ing"><span class="num">1</span>Ingredients &amp; measures <span class="sub">1 serving · cup &amp; spoon + g/mL</span></h2>')
    out.append('      <ul class="ing-list">')
    for g in it['ingredients']:
        out.append('        <li><span class="ing-name">%s</span><span class="ing-amt">%s</span></li>' % (esc(g['name']), esc(g['amount'])))
    out.append('      </ul>')
    note = 'Measurements are beginner-friendly estimates — grams and mL in parentheses are the reference amounts. Level your spoonfuls. '
    if it.get('ingredients_note'):
        note += it['ingredients_note']
    out.append('      <p class="note">%s</p>' % esc(note.strip()))
    out.append('    </section>')
    out.append('')
    out.append('    <section class="card" aria-labelledby="sec-steps">')
    out.append('      <h2 id="sec-steps"><span class="num">2</span>How to make</h2>')
    out.append('      <ol class="steps">')
    for s in it['steps']:
        out.append('        <li>%s</li>' % esc(s))
    out.append('      </ol>')
    out.append('    </section>')
    out.append('')
    out.append('    <section class="card safety" aria-labelledby="sec-safe">')
    out.append('      <h2 id="sec-safe"><span class="num warn">!</span>Food safety &amp; storage</h2>')
    out.append('      <ul>')
    for sf in it['safety']:
        out.append('        <li><b>%s:</b> %s</li>' % (esc(sf['item']), esc(sf['note'])))
    out.append('      </ul>')
    out.append('      <p class="source-line">Recipe data: Heendungi Recipe DB v6.1 (%s, Korean original: <a href="/recipes/%s/" hreflang="ko" lang="ko">%s</a>) · Video: TikTok @happyjoin033 (%s) · Allergies and cross-contact are not guaranteed — always check product labels.</p>'
               % (esc(it['ko_db_id']), esc(it['ko_slug']), esc(it['title_ko']), esc(it['posted'])))
    out.append('    </section>')
    out.append('')
    out.append(comments_section_html(it['slug']))
    out.append('')
    out.append('    <section class="card related" aria-labelledby="sec-related">')
    out.append('      <h2 id="sec-related">🍲 More easy Korean recipes</h2>')
    out.append('      <div class="rel-grid">')
    for r in related:
        rc = cat_map[r['category']]
        out.append('        <a class="rel-item" href="/en/recipes/%s/">' % esc(r['slug']))
        out.append('          <span class="rel-cat">%s %s · EP %02d</span>' % (rc['icon'], esc(rc['label']), r['ep']))
        out.append('          <span class="rel-title">%s</span>' % esc(r['title_en']))
        out.append('          <span class="rel-meta">%s · %s min · %s kcal</span>' % (esc(usd_text(r['price_usd'])), r['time_min'], num_text(r['kcal'])))
        out.append('        </a>')
    out.append('      </div>')
    out.append('    </section>')
    out.append('')
    out.append('    <nav class="cta-row" aria-label="More">')
    out.append('      <a class="cta-btn" href="/en/recipes/">← All %d easy recipes</a>' % len(items))
    out.append('      <a class="cta-btn ghost" href="/recipes/%s/" hreflang="ko" lang="ko">🇰🇷 한국어 레시피 보기</a>' % esc(it['ko_slug']))
    out.append('    </nav>')
    out.append('')
    idx = next(i for i, x in enumerate(items) if x['slug'] == it['slug'])
    prev_it = items[idx - 1] if idx > 0 else None
    next_it = items[idx + 1] if idx < len(items) - 1 else None
    out.append('    <nav class="pager" aria-label="Previous and next recipe">')
    if prev_it:
        out.append('      <a class="prev" href="/en/recipes/%s/"><span class="dir">← EP %02d</span><span class="t">%s</span></a>' % (esc(prev_it['slug']), prev_it['ep'], esc(prev_it['title_en'])))
    else:
        out.append('      <span class="spacer" aria-hidden="true"></span>')
    if next_it:
        out.append('      <a class="next" href="/en/recipes/%s/"><span class="dir">EP %02d →</span><span class="t">%s</span></a>' % (esc(next_it['slug']), next_it['ep'], esc(next_it['title_en'])))
    else:
        out.append('      <span class="spacer" aria-hidden="true"></span>')
    out.append('    </nav>')
    out.append('  </article>')
    out.append('  </main>')
    out.append(foot(doc, disclaimer=True))
    out.append('</body>')
    out.append('</html>')
    return '\n'.join(out) + '\n'


def patch_sitemap(doc, items):
    site = doc['site_url'].rstrip('/')
    lastmod = doc.get('updated_at', '')
    with open(SITEMAP_PATH, encoding='utf-8') as f:
        xml = f.read()
    # 기존 EN 항목 제거(재실행 시 중복 방지)
    xml = re.sub(r'  <url>\s*<loc>[^<]*/en/recipes/[^<]*</loc>.*?</url>\n', '', xml, flags=re.S)
    if '</urlset>' not in xml:
        raise SystemExit('sitemap.xml 에 </urlset> 가 없습니다')

    def block(loc, lm, cf, pr):
        return ('  <url>\n    <loc>%s</loc>\n    <lastmod>%s</lastmod>\n    <changefreq>%s</changefreq>\n    <priority>%s</priority>\n  </url>\n'
                % (esc(loc), esc(lm), cf, pr))

    add = [block(site + '/en/recipes/', lastmod, 'weekly', '0.8')]
    for it in items:
        add.append(block('%s/en/recipes/%s/' % (site, it['slug']), lastmod, 'monthly', '0.7'))
    xml = xml.replace('</urlset>', ''.join(add) + '</urlset>')
    with open(SITEMAP_PATH, 'w', encoding='utf-8') as f:
        f.write(xml)


def build(doc, items):
    site = doc['site_url'].rstrip('/')
    os.makedirs(EN_DIR, exist_ok=True)
    with open(EN_CSS_PATH, 'w', encoding='utf-8') as f:
        f.write(CSS)
    with open(os.path.join(EN_DIR, 'index.html'), 'w', encoding='utf-8') as f:
        f.write(build_index(doc, items))
    for it in items:
        d = os.path.join(EN_DIR, it['slug'])
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, 'index.html'), 'w', encoding='utf-8') as f:
            f.write(build_detail(it, items, doc, related_for(it, items)))
    patch_sitemap(doc, items)


def main():
    ap = argparse.ArgumentParser(description='흰둥이 Easy K-Food /en/recipes/ 정적 페이지 생성')
    ap.add_argument('--check', action='store_true', help='생성하지 않고 데이터 검증만')
    args = ap.parse_args()
    doc, feat = load_data()
    errs = validate(doc, feat)
    if errs:
        print('데이터 검증 실패 %d건:' % len(errs))
        for e in errs[:80]:
            print('  -', e)
        sys.exit(1)
    items = doc['items']
    print('EN 데이터 검증 OK · %d편 · One-Bowl %d · Soup & Side %d · Quick & Simple %d' % (
        len(items),
        sum(1 for i in items if i['category'] == 'bowl'),
        sum(1 for i in items if i['category'] == 'side'),
        sum(1 for i in items if i['category'] == 'quick')))
    for b in doc['price_bands']:
        print('  · %s %d' % (b['label'], sum(1 for i in items if band_of(i['price_usd']) == b['key'])))
    if args.check:
        return
    build(doc, items)
    print('en/recipes/index.html  %8d B' % os.path.getsize(os.path.join(EN_DIR, 'index.html')))
    print('en/recipes/en.css      %8d B' % os.path.getsize(EN_CSS_PATH))
    print('상세 HTML %d편 · sitemap EN URL %d개 추가' % (len(items), len(items) + 1))


if __name__ == '__main__':
    main()
