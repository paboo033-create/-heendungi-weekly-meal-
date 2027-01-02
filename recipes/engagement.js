/* 흰둥이 초간단 식단 — 레시피 좋아요·댓글 (v2.9.2)
 * - 상세 페이지: 🤍 좋아요 토글 + 💬 댓글 목록·등록·내 댓글 삭제
 * - 목록 페이지(/recipes/, /en/recipes/): 카드마다 ❤️ N · 💬 N (0이면 숨김)
 * - 댓글은 반드시 textContent 로만 그립니다(innerHTML 사용 안 함).
 * - API 장애 시에도 목록·검색·필터·레시피 본문은 그대로 동작합니다.
 */
(function () {
  'use strict';

  var LANG = (document.documentElement.lang || 'ko').toLowerCase().indexOf('en') === 0 ? 'en' : 'ko';
  var T = LANG === 'en' ? {
    anon: 'Anon Heendungi',
    del: 'Delete',
    delConfirm: 'Delete this comment?',
    posted: 'Comment posted!',
    deleted: 'Comment deleted.',
    tooShort: 'Please write at least 2 characters.',
    tooLong: 'Comments can be up to 300 characters.',
    nickLong: 'Nickname can be up to 16 characters.',
    loadFail: 'Comments could not be loaded right now. Please try again shortly.',
    err: {
      RATE_LIMIT: 'You are posting too fast. Please wait a few seconds and try again.',
      TOO_MANY: 'You reached the hourly comment limit. Please try again later.',
      NO_LINKS: 'Comments with links are not allowed.',
      PROFANITY: 'Please keep it kind — rude words are not allowed.',
      BODY_TOO_SHORT: 'Please write at least 2 characters.',
      BODY_TOO_LONG: 'Comments can be up to 300 characters.',
      NICKNAME_TOO_LONG: 'Nickname can be up to 16 characters.',
      NOT_OWNER: 'You can only delete your own comments.',
      NOT_FOUND: 'This comment was already deleted.',
      NO_DB: 'Comments are not available right now. Please try again shortly.',
      generic: 'Something went wrong. Please try again shortly.'
    }
  } : {
    anon: '익명 흰둥이',
    del: '삭제',
    delConfirm: '이 댓글을 삭제할까요?',
    posted: '댓글을 남겼어요!',
    deleted: '댓글을 삭제했어요.',
    tooShort: '댓글은 2자 이상 써 주세요.',
    tooLong: '댓글은 300자까지 쓸 수 있어요.',
    nickLong: '닉네임은 16자까지 쓸 수 있어요.',
    loadFail: '댓글을 불러오지 못했어요. 잠시 뒤 다시 시도해 주세요.',
    err: {
      RATE_LIMIT: '10초에 한 번만 남길 수 있어요. 잠시 뒤 다시 시도해 주세요.',
      TOO_MANY: '한 시간에 남길 수 있는 댓글 수를 넘었어요. 잠시 뒤 다시 시도해 주세요.',
      NO_LINKS: '링크가 들어간 댓글은 남길 수 없어요.',
      PROFANITY: '비속어가 들어가 등록할 수 없어요. 부드러운 말로 남겨 주세요.',
      BODY_TOO_SHORT: '댓글은 2자 이상 써 주세요.',
      BODY_TOO_LONG: '댓글은 300자까지 쓸 수 있어요.',
      NICKNAME_TOO_LONG: '닉네임은 16자까지 쓸 수 있어요.',
      NOT_OWNER: '내가 남긴 댓글만 삭제할 수 있어요.',
      NOT_FOUND: '이미 삭제되었거나 없는 댓글이에요.',
      NO_DB: '댓글 기능을 잠시 쓸 수 없어요. 잠시 뒤 다시 시도해 주세요.',
      generic: '잠시 문제가 생겼어요. 잠시 뒤 다시 시도해 주세요.'
    }
  };

  var DEVICE_KEY = 'heendungi_device_id';
  var DEVICE_RE = /^[A-Za-z0-9_-]{8,64}$/;
  var memDevice = '';

  function makeId() {
    try {
      var a = new Uint8Array(16);
      var c = window.crypto || window.msCrypto;
      c.getRandomValues(a);
      var s = 'd';
      for (var i = 0; i < a.length; i++) s += ('0' + a[i].toString(16)).slice(-2);
      return s;
    } catch (e) {
      return 'd' + Date.now().toString(36) + Math.random().toString(36).slice(2, 12);
    }
  }

  function getDeviceId() {
    if (memDevice) return memDevice;
    try {
      var v = window.localStorage.getItem(DEVICE_KEY);
      if (v && DEVICE_RE.test(v)) { memDevice = v; return v; }
      var id = makeId();
      window.localStorage.setItem(DEVICE_KEY, id);
      memDevice = id;
      return id;
    } catch (e) {
      memDevice = makeId();
      return memDevice;
    }
  }

  var deviceId = getDeviceId();

  function api(path, opts) {
    opts = opts || {};
    var headers = { 'Accept': 'application/json' };
    if (opts.body) headers['Content-Type'] = 'application/json';
    if (deviceId) headers['X-Device-Id'] = deviceId;
    var init = { method: opts.method || 'GET', headers: headers, cache: 'no-store' };
    if (opts.body) init.body = JSON.stringify(opts.body);
    return fetch(path, init).then(function (res) {
      return res.json().catch(function () { return {}; }).then(function (data) {
        if (!res.ok) {
          var err = new Error((data && data.error) || ('HTTP ' + res.status));
          err.code = (data && data.code) || ('HTTP_' + res.status);
          err.status = res.status;
          throw err;
        }
        return data;
      });
    });
  }

  function flash(msg) {
    var t = document.getElementById('shareToast');
    if (!t) return;
    t.textContent = msg;
    t.classList.add('show');
    if (flash._timer) clearTimeout(flash._timer);
    flash._timer = setTimeout(function () { t.classList.remove('show'); }, 2200);
  }

  /* ---------------- 상세: 좋아요 토글 ---------------- */
  function initLike() {
    var btn = document.getElementById('likeBtn');
    if (!btn) return;
    var slug = btn.getAttribute('data-slug');
    if (!slug) return;
    var ico = document.getElementById('likeIco');
    var cnt = document.getElementById('likeCount');
    var busy = false;

    function render(count, liked) {
      if (cnt) cnt.textContent = String(count || 0);
      btn.setAttribute('aria-pressed', liked ? 'true' : 'false');
      if (liked) btn.classList.add('on'); else btn.classList.remove('on');
      if (ico) ico.textContent = liked ? '❤️' : '🤍';
    }

    api('/api/likes?slug=' + encodeURIComponent(slug)).then(function (d) {
      render(d.count, d.liked);
    }).catch(function () {
      // API 를 못 부르면 0 표시 그대로 두고, 누를 때 다시 시도한다.
    });

    btn.addEventListener('click', function (ev) {
      if (ev && ev.preventDefault) ev.preventDefault();
      if (busy) return;
      busy = true;
      btn.disabled = true;
      api('/api/likes', { method: 'POST', body: { slug: slug, deviceId: deviceId } }).then(function (d) {
        render(d.count, d.liked);
      }).catch(function (err) {
        flash(T.err[err.code] || T.err.generic);
      }).then(function () {
        busy = false;
        btn.disabled = false;
      });
    });
  }

  /* ---------------- 상세: 댓글 ---------------- */
  function initComments() {
    var sec = document.getElementById('comments');
    if (!sec) return;
    var slug = sec.getAttribute('data-slug');
    var form = document.getElementById('commentForm');
    var nickEl = document.getElementById('cmtNick');
    var bodyEl = document.getElementById('cmtBody');
    var countEl = document.getElementById('commentCount');
    var listEl = document.getElementById('cmtList');
    var emptyEl = document.getElementById('cmtEmpty');
    var msgEl = document.getElementById('cmtMsg');
    var submitEl = document.getElementById('cmtSubmit');
    if (!slug || !form || !bodyEl || !listEl) return;
    var busy = false;

    function cpLen(s) {
      return (typeof Array.from === 'function') ? Array.from(s).length : s.length;
    }
    function setCount(n) { if (countEl) countEl.textContent = String(n || 0); }
    function setMsg(text, good) {
      if (!msgEl) return;
      msgEl.textContent = text || '';
      if (good) msgEl.classList.add('ok'); else msgEl.classList.remove('ok');
    }
    function pad(n) { return (n < 10 ? '0' : '') + n; }
    function fmtTime(iso) {
      var d = new Date(iso);
      if (isNaN(d.getTime())) return '';
      if (LANG === 'en') {
        var months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
        return months[d.getMonth()] + ' ' + d.getDate() + ', ' + d.getFullYear() + ' ' + pad(d.getHours()) + ':' + pad(d.getMinutes());
      }
      return d.getFullYear() + '.' + pad(d.getMonth() + 1) + '.' + pad(d.getDate()) + ' ' + pad(d.getHours()) + ':' + pad(d.getMinutes());
    }

    function renderList(data) {
      var items = (data && data.comments) || [];
      setCount(data && data.count != null ? data.count : items.length);
      while (listEl.firstChild) listEl.removeChild(listEl.firstChild);
      for (var i = 0; i < items.length; i++) {
        var c = items[i];
        var li = document.createElement('li');
        li.className = 'cmt-item';
        li.setAttribute('data-id', String(c.id));

        var head = document.createElement('div');
        head.className = 'cmt-head';

        var nick = document.createElement('span');
        nick.className = 'cmt-nickname';
        nick.textContent = c.nickname || T.anon;
        head.appendChild(nick);

        var time = document.createElement('time');
        time.className = 'cmt-time';
        time.setAttribute('datetime', c.created_at || '');
        time.textContent = fmtTime(c.created_at);
        head.appendChild(time);

        if (c.mine) {
          var del = document.createElement('button');
          del.type = 'button';
          del.className = 'cmt-del';
          del.setAttribute('data-id', String(c.id));
          del.textContent = T.del;
          head.appendChild(del);
        }

        var text = document.createElement('p');
        text.className = 'cmt-text';
        text.textContent = c.body || '';

        li.appendChild(head);
        li.appendChild(text);
        listEl.appendChild(li);
      }
      if (emptyEl) emptyEl.style.display = items.length ? 'none' : '';
    }

    function load() {
      return api('/api/comments?slug=' + encodeURIComponent(slug)).then(function (d) {
        renderList(d);
      }).catch(function () {
        setMsg(T.loadFail);
      });
    }

    listEl.addEventListener('click', function (ev) {
      var t = ev.target;
      if (!t || !t.classList || !t.classList.contains('cmt-del')) return;
      var id = t.getAttribute('data-id');
      if (!id) return;
      if (window.confirm && !window.confirm(T.delConfirm)) return;
      t.disabled = true;
      api('/api/comments?id=' + encodeURIComponent(id) + '&deviceId=' + encodeURIComponent(deviceId), { method: 'DELETE' })
        .then(function (d) {
          setMsg(T.deleted, true);
          if (d && d.count != null) setCount(d.count);
          return load();
        }).catch(function (err) {
          t.disabled = false;
          setMsg(T.err[err.code] || T.err.generic);
        });
    });

    form.addEventListener('submit', function (ev) {
      if (ev && ev.preventDefault) ev.preventDefault();
      if (busy) return;
      var body = (bodyEl.value || '').trim();
      var nickname = nickEl ? (nickEl.value || '').trim() : '';
      var len = cpLen(body);
      if (len < 2) { setMsg(T.tooShort); bodyEl.focus(); return; }
      if (len > 300) { setMsg(T.tooLong); return; }
      if (cpLen(nickname) > 16) { setMsg(T.nickLong); if (nickEl) nickEl.focus(); return; }
      busy = true;
      if (submitEl) submitEl.disabled = true;
      setMsg('');
      api('/api/comments', {
        method: 'POST',
        body: { slug: slug, nickname: nickname, body: body, deviceId: deviceId, lang: LANG }
      }).then(function () {
        bodyEl.value = '';
        setMsg(T.posted, true);
        return load();
      }).catch(function (err) {
        setMsg(T.err[err.code] || T.err.generic);
      }).then(function () {
        busy = false;
        if (submitEl) submitEl.disabled = false;
      });
    });

    load();
  }

  /* ---------------- 목록: 카드별 ❤️ N · 💬 N ---------------- */
  function initSummary() {
    var grid = document.getElementById('recipeGrid');
    if (!grid || !window.fetch) return;
    var data = null;

    function badge(card, slug) {
      if (!data) return;
      var lc = (data.likes && data.likes[slug]) || 0;
      var cc = (data.comments && data.comments[slug]) || 0;
      var existing = card.querySelector('.eng-counts');
      if (!lc && !cc) {
        if (existing && existing.parentNode) existing.parentNode.removeChild(existing);
        return;
      }
      if (!existing) {
        var body = card.querySelector('.r-body') || card.querySelector('.en-card-body');
        if (!body) return;
        existing = document.createElement('span');
        existing.className = 'eng-counts';
        body.appendChild(existing);
      }
      while (existing.firstChild) existing.removeChild(existing.firstChild);
      if (lc) {
        var a = document.createElement('span');
        a.className = 'eng-c';
        a.textContent = '❤️ ' + lc;
        existing.appendChild(a);
      }
      if (lc && cc) {
        var dot = document.createElement('span');
        dot.className = 'eng-dot';
        dot.textContent = '·';
        existing.appendChild(dot);
      }
      if (cc) {
        var b = document.createElement('span');
        b.className = 'eng-c';
        b.textContent = '💬 ' + cc;
        existing.appendChild(b);
      }
    }

    function apply() {
      var cards = grid.querySelectorAll('[data-slug]');
      for (var i = 0; i < cards.length; i++) badge(cards[i], cards[i].getAttribute('data-slug'));
    }

    api('/api/summary').then(function (d) {
      data = d;
      apply();
      if (window.MutationObserver) {
        var timer = null;
        new MutationObserver(function () {
          if (timer) clearTimeout(timer);
          timer = setTimeout(apply, 30);
        }).observe(grid, { childList: true });
      }
    }).catch(function () {
      // 집계를 못 불러와도 목록·검색·필터는 그대로 동작한다.
    });
  }

  try { initLike(); } catch (e) {}
  try { initComments(); } catch (e) {}
  try { initSummary(); } catch (e) {}
})();
