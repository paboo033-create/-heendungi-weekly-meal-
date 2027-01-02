/* 흰둥이 초간단 식단 v2.8.1 — sw.js (Service Worker)
 * ─────────────────────────────────────────────────────────────────────────────
 * PWA(홈 화면 설치형 앱) 오프라인 캐시 + 새 배포 시 자동 갱신.
 *
 *  · CACHE_NAME 에 버전을 박아 두고, 새 배포(v2.8.1…)에서는 CACHE_NAME 을 올립니다.
 *  · install  : 핵심 정적 파일·JSON 을 새 캐시에 미리 받고 → skipWaiting() (대기 없이 교체)
 *  · activate : 이전 버전 캐시(heendungi-meal-*) 삭제 → clients.claim() (열린 탭에도 바로 적용)
 *  · fetch    : HTML · 데이터 JSON · worker.js · manifest → network-first (새 배포가 바로 보이게, 오프라인이면 캐시)
 *               이미지·아이콘 등 정적 에셋              → stale-while-revalidate
 *  · 외부 도메인 요청(YouTube·쿠팡 링크 이동 등)은 건드리지 않습니다.
 */
'use strict';

var CACHE_VERSION = 'v2.8.1';
var CACHE_PREFIX = 'heendungi-meal-';
var CACHE_NAME = 'heendungi-meal-v2.8.1';   // = CACHE_PREFIX + CACHE_VERSION (새 배포 때 버전을 올리면 구버전 캐시는 activate 에서 삭제)

var PRECACHE_URLS = [
  './',
  './index.html',
  './privacy.html',
  './manifest.webmanifest',
  './worker.js',
  './heendungi.png',
  './assets/intro_loop_v02.webp',
  './assets/intro_static_v02.webp',
  './assets/heendungi_apron.webp',
  './assets/icons/icon-192.png',
  './assets/icons/icon-512.png',
  './assets/icons/icon-maskable-192.png',
  './assets/icons/icon-maskable-512.png',
  './assets/icons/apple-touch-icon.png',
  './data/skus.json',
  './data/recipes_core.json',
  './recipes/index.html',
  './recipes/recipes.css',
  './recipes/recipes_index.json'
];

self.addEventListener('install', function (event) {
  event.waitUntil(
    caches.open(CACHE_NAME).then(function (cache) {
      return cache.addAll(PRECACHE_URLS.map(function (url) {
        return new Request(url, { cache: 'reload' });
      }));
    }).then(function () {
      return self.skipWaiting();   // 새 Service Worker 를 기다리지 않고 바로 활성화
    })
  );
});

self.addEventListener('activate', function (event) {
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.map(function (key) {
        if (key.indexOf(CACHE_PREFIX) === 0 && key !== CACHE_NAME) return caches.delete(key);  // 구버전 캐시 정리
        return null;
      }));
    }).then(function () {
      return self.clients.claim();  // 열려 있는 탭도 새 Service Worker 가 바로 제어
    })
  );
});

function isHTMLRequest(request, url) {
  if (request.mode === 'navigate') return true;
  var accept = request.headers.get('accept') || '';
  if (accept.indexOf('text/html') >= 0) return true;
  return url.pathname === '/' || url.pathname.slice(-11) === '/index.html';
}

// network-first: 네트워크가 되면 항상 최신을 받고(새 배포 즉시 반영), 실패하면 캐시로 오프라인 동작
function networkFirst(request) {
  return fetch(request, { cache: 'no-cache' }).then(function (response) {
    if (response && response.ok && response.type === 'basic') {
      var copy = response.clone();
      caches.open(CACHE_NAME).then(function (cache) { cache.put(request, copy); });
    }
    return response;
  }).catch(function () {
    return caches.match(request, { ignoreSearch: true }).then(function (hit) {
      if (hit) return hit;
      if (request.mode === 'navigate') {
        // 오프라인에서 처음 여는 /recipes/ 하위 페이지는 식단 계산기(index.html) 대신 레시피 백과 목록으로 안내
        try {
          var p = new URL(request.url).pathname;
          if (p === '/recipes' || p.indexOf('/recipes/') === 0) return caches.match('./recipes/index.html');
        } catch (e) {}
        return caches.match('./index.html');
      }
      return Response.error();
    });
  });
}

// stale-while-revalidate: 캐시를 먼저 보여 주고 뒤에서 최신으로 갱신
function staleWhileRevalidate(request) {
  return caches.match(request, { ignoreSearch: true }).then(function (cached) {
    var network = fetch(request).then(function (response) {
      if (response && response.ok && response.type === 'basic') {
        var copy = response.clone();
        caches.open(CACHE_NAME).then(function (cache) { cache.put(request, copy); });
      }
      return response;
    }).catch(function () {
      return cached || Response.error();
    });
    return cached || network;
  });
}

self.addEventListener('fetch', function (event) {
  var request = event.request;
  if (!request || request.method !== 'GET') return;
  var url;
  try { url = new URL(request.url); } catch (e) { return; }
  if (url.origin !== self.location.origin) return;   // 외부 요청은 그대로 통과

  if (isHTMLRequest(request, url)) { event.respondWith(networkFirst(request)); return; }

  var path = url.pathname;
  // v2.9.2: 좋아요·댓글 API(/api/*)는 캐시하지 않고 항상 네트워크로 보냅니다(최신 개수·내 상태 유지).
  if (path.indexOf('/api/') === 0) return;
  // v2.9.3: 버전 쿼리(?v=)가 붙은 CSS·JS 는 항상 네트워크 우선 — 새 디자인·기능이 첫 로드부터 바로 반영되게.
  if (url.search && url.search.indexOf('v=') >= 0) { event.respondWith(networkFirst(request)); return; }
  if (path.slice(-5) === '.json' || path.slice(-11) === '.webmanifest' || path.slice(-9) === '/worker.js' || path.slice(-7) === '/sw.js') {
    event.respondWith(networkFirst(request));
    return;
  }

  event.respondWith(staleWhileRevalidate(request));
});
