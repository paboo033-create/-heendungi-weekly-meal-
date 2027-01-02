/* 흰둥이 초간단 식단 — 레시피 좋아요·댓글·친구 계정 (v2.9.3)
 * - 상세 페이지: 🤍 좋아요 토글 + 💬 댓글 목록·등록·내 댓글 삭제
 * - 목록 페이지(/recipes/, /en/recipes/): 카드마다 🤍 N · 💬 N 댓글 버튼 + 바닥에서 올라오는 댓글 시트
 * - 상단 친구 계정: 친구로 입장 / 친구되기 / {닉네임} + 나가기 (Cloudflare D1, /api/auth)
 * - 댓글·목록·본문은 반드시 textContent 로만 그립니다(innerHTML 사용 안 함).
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
    emptyHint: 'Be the first to leave a comment.',
    post: 'Post',
    bodyPh: 'How was this recipe? (2–300 characters)',
    nickPh: 'Nickname (optional, up to 16)',
    asUser: 'Commenting as {n}',
    comments: 'Comments',
    comment: 'Comment',
    login: 'Log in',
    join: 'Join',
    logout: 'Log out',
    like: 'Like',
    likeAria: 'Like this recipe',
    cmtAria: 'Open comments',
    close: 'Close',
    auth: {
      loginTitle: 'Log in as a friend',
      registerTitle: 'Become a friend',
      loginSub: 'Just a nickname and password — no email or phone number.',
      registerSub: 'Pick a nickname and password to join. No email or phone number needed.',
      nickLabel: 'Nickname',
      nickPh: '2–16 letters or numbers',
      passLabel: 'Password',
      passPh: 'Password (4–64 characters)',
      pass2Label: 'Confirm password',
      pass2Ph: 'Type your password again',
      loginSubmit: 'Log in',
      registerSubmit: 'Join',
      toRegister: 'New here? Join',
      toLogin: 'Already a friend? Log in',
      busy: 'One moment…',
      nickLen: 'Nickname must be 2–16 characters.',
      nickBad: 'Nickname can use letters, numbers and _ (2–16, no spaces).',
      passLen: 'Password must be 4–64 characters.',
      passMismatch: 'The passwords do not match.',
      welcome: 'Welcome, {n}! You are now a friend.',
      welcomeBack: 'Welcome back, {n}!',
      bye: 'Logged out. See you again!'
    },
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
      NICKNAME_TAKEN: 'That nickname is already taken.',
      BAD_CREDENTIALS: 'Nickname or password does not match.',
      INVALID_NICKNAME: 'Nickname can use letters, numbers and _ (2–16, no spaces).',
      INVALID_PASSWORD: 'Password must be 4–64 characters.',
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
    emptyHint: '첫 댓글을 남겨 보세요.',
    post: '등록',
    bodyPh: '이 레시피 어땠어요? (2~300자)',
    nickPh: '닉네임 (선택 · 최대 16자)',
    asUser: '{n} 님으로 댓글을 남겨요',
    comments: '댓글',
    comment: '댓글',
    login: '친구로 입장',
    join: '친구되기',
    logout: '나가기',
    like: '좋아요',
    likeAria: '좋아요',
    cmtAria: '댓글 보기',
    close: '닫기',
    auth: {
      loginTitle: '친구로 입장',
      registerTitle: '친구되기',
      loginSub: '닉네임과 비밀번호만 있으면 돼요. 이메일·전화번호는 받지 않아요.',
      registerSub: '닉네임과 비밀번호만 정하면 바로 친구가 돼요. 이메일·전화번호는 받지 않아요.',
      nickLabel: '닉네임',
      nickPh: '2~16자 (한글·영문·숫자)',
      passLabel: '비밀번호',
      passPh: '비밀번호 (4~64자)',
      pass2Label: '비밀번호 확인',
      pass2Ph: '비밀번호를 한 번 더',
      loginSubmit: '입장하기',
      registerSubmit: '친구되기',
      toRegister: '처음이에요? 친구되기',
      toLogin: '이미 친구예요? 친구로 입장',
      busy: '잠시만요…',
      nickLen: '닉네임은 2~16자로 정해 주세요.',
      nickBad: '닉네임은 한글·영문·숫자·밑줄(_)로 2~16자까지 쓸 수 있어요. (공백·특수문자 불가)',
      passLen: '비밀번호는 4~64자로 정해 주세요.',
      passMismatch: '비밀번호가 서로 달라요. 다시 확인해 주세요.',
      welcome: '반가워요, {n}님! 친구가 됐어요.',
      welcomeBack: '다시 만나 반가워요, {n}님!',
      bye: '나갔어요. 다음에 또 만나요!'
    },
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
      NICKNAME_TAKEN: '이미 쓰이는 닉네임이에요',
      BAD_CREDENTIALS: '닉네임이나 비밀번호가 맞지 않아요',
      INVALID_NICKNAME: '닉네임은 한글·영문·숫자·밑줄(_)로 2~16자까지 쓸 수 있어요. (공백·특수문자 불가)',
      INVALID_PASSWORD: '비밀번호는 4~64자로 정해 주세요.',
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
    var init = { method: opts.method || 'GET', headers: headers, cache: 'no-store', credentials: 'same-origin' };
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

  function cpLen(s) {
    return (typeof Array.from === 'function') ? Array.from(s).length : s.length;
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

  /* ============================================================
   *  친구 계정 상태 (/api/auth)
   * ============================================================ */
  var currentUser = null;
  var authListeners = [];

  function onAuthChange(fn) { if (typeof fn === 'function') authListeners.push(fn); }

  function notifyAuth() {
    for (var i = 0; i < authListeners.length; i++) {
      try { authListeners[i](currentUser); } catch (e) {}
    }
  }

  function setCurrentUser(user) {
    currentUser = (user && user.nickname) ? { id: user.id, nickname: user.nickname } : null;
    renderAuthNav();
    notifyAuth();
  }

  /* ---------- 상단 오른쪽: 친구로 입장 / 친구되기  (로그인 시 닉네임 배지 + 나가기) ---------- */
  function renderAuthNav() {
    var nav = document.getElementById('authNav');
    if (!nav) return;
    while (nav.firstChild) nav.removeChild(nav.firstChild);
    if (currentUser) {
      var badge = document.createElement('span');
      badge.className = 'auth-user';
      badge.id = 'authUserBadge';
      badge.textContent = currentUser.nickname;
      badge.setAttribute('title', currentUser.nickname);
      nav.appendChild(badge);
      var out = document.createElement('button');
      out.type = 'button';
      out.className = 'auth-btn auth-btn-out';
      out.id = 'authLogoutBtn';
      out.setAttribute('data-auth-action', 'logout');
      out.textContent = T.logout;
      nav.appendChild(out);
    } else {
      var login = document.createElement('button');
      login.type = 'button';
      login.className = 'auth-btn auth-btn-main';
      login.id = 'authLoginBtn';
      login.setAttribute('data-auth-action', 'login');
      login.textContent = T.login;
      nav.appendChild(login);
      var join = document.createElement('button');
      join.type = 'button';
      join.className = 'auth-btn';
      join.id = 'authJoinBtn';
      join.setAttribute('data-auth-action', 'register');
      join.textContent = T.join;
      nav.appendChild(join);
    }
  }

  function bindAuthNav() {
    var nav = document.getElementById('authNav');
    if (!nav) return;
    nav.addEventListener('click', function (ev) {
      var t = ev.target;
      while (t && t !== nav && !(t.getAttribute && t.getAttribute('data-auth-action'))) t = t.parentNode;
      if (!t || t === nav) return;
      var action = t.getAttribute('data-auth-action');
      if (action === 'login') openAuthModal('login');
      else if (action === 'register') openAuthModal('register');
      else if (action === 'logout') doLogout(t);
    });
  }

  /* ---------- 친구 계정 모달 (입장 / 가입) ---------- */
  var authModal = null;
  var authMode = 'login';
  var authBusy = false;
  var authLastFocus = null;

  function buildAuthModal() {
    if (authModal) return;
    var back = document.createElement('div');
    back.className = 'auth-backdrop';
    back.id = 'authModal';
    back.hidden = true;

    var card = document.createElement('div');
    card.className = 'auth-card';
    card.setAttribute('role', 'dialog');
    card.setAttribute('aria-modal', 'true');
    card.setAttribute('aria-labelledby', 'authTitle');
    card.setAttribute('tabindex', '-1');

    var x = document.createElement('button');
    x.type = 'button';
    x.className = 'auth-x';
    x.id = 'authClose';
    x.setAttribute('aria-label', T.close);
    x.textContent = '✕';
    card.appendChild(x);

    var h = document.createElement('h2');
    h.className = 'auth-title';
    h.id = 'authTitle';
    card.appendChild(h);

    var sub = document.createElement('p');
    sub.className = 'auth-sub';
    sub.id = 'authSub';
    card.appendChild(sub);

    var form = document.createElement('form');
    form.className = 'auth-form';
    form.id = 'authForm';
    form.setAttribute('novalidate', '');

    var l1 = document.createElement('label');
    l1.className = 'auth-label';
    l1.setAttribute('for', 'authNick');
    l1.textContent = T.auth.nickLabel;
    form.appendChild(l1);

    var i1 = document.createElement('input');
    i1.className = 'auth-input';
    i1.id = 'authNick';
    i1.type = 'text';
    i1.maxLength = 16;
    i1.setAttribute('autocomplete', 'username');
    i1.setAttribute('autocapitalize', 'off');
    i1.setAttribute('spellcheck', 'false');
    i1.placeholder = T.auth.nickPh;
    form.appendChild(i1);

    var l2 = document.createElement('label');
    l2.className = 'auth-label';
    l2.setAttribute('for', 'authPass');
    l2.textContent = T.auth.passLabel;
    form.appendChild(l2);

    var i2 = document.createElement('input');
    i2.className = 'auth-input';
    i2.id = 'authPass';
    i2.type = 'password';
    i2.maxLength = 64;
    i2.setAttribute('autocomplete', 'current-password');
    i2.placeholder = T.auth.passPh;
    form.appendChild(i2);

    var l3 = document.createElement('label');
    l3.className = 'auth-label';
    l3.id = 'authPass2Label';
    l3.setAttribute('for', 'authPass2');
    l3.textContent = T.auth.pass2Label;
    form.appendChild(l3);

    var i3 = document.createElement('input');
    i3.className = 'auth-input';
    i3.id = 'authPass2';
    i3.type = 'password';
    i3.maxLength = 64;
    i3.setAttribute('autocomplete', 'new-password');
    i3.placeholder = T.auth.pass2Ph;
    form.appendChild(i3);

    var msg = document.createElement('p');
    msg.className = 'auth-msg';
    msg.id = 'authMsg';
    msg.setAttribute('role', 'status');
    msg.setAttribute('aria-live', 'polite');
    form.appendChild(msg);

    var submit = document.createElement('button');
    submit.type = 'submit';
    submit.className = 'auth-submit';
    submit.id = 'authSubmit';
    form.appendChild(submit);

    card.appendChild(form);

    var sw = document.createElement('button');
    sw.type = 'button';
    sw.className = 'auth-switch';
    sw.id = 'authSwitch';
    card.appendChild(sw);

    var note = document.createElement('p');
    note.className = 'auth-note';
    note.textContent = LANG === 'en'
      ? 'Optional friend account — likes and comments still work without logging in.'
      : '친구 계정은 선택이에요. 로그인 없이도 좋아요·익명 댓글을 그대로 쓸 수 있어요.';
    card.appendChild(note);

    back.appendChild(card);
    document.body.appendChild(back);

    back.addEventListener('click', function (ev) {
      if (ev.target === back) closeAuthModal();
    });
    x.addEventListener('click', closeAuthModal);
    sw.addEventListener('click', function () {
      openAuthModal(authMode === 'login' ? 'register' : 'login', true);
    });
    form.addEventListener('submit', function (ev) {
      if (ev && ev.preventDefault) ev.preventDefault();
      submitAuth();
    });
    document.addEventListener('keydown', function (ev) {
      if (ev && ev.key === 'Escape' && authModal && !authModal.hidden) {
        if (sheetOpen()) return;   // 댓글 시트가 함께 열려 있으면 시트 쪽이 먼저 닫히도록 양보
        closeAuthModal();
      }
    });

    authModal = back;
  }

  function setAuthMsg(text, good) {
    if (!authModal) return;
    var m = document.getElementById('authMsg');
    if (!m) return;
    m.textContent = text || '';
    if (good) m.classList.add('ok'); else m.classList.remove('ok');
  }

  function openAuthModal(mode, keepValues) {
    buildAuthModal();
    authMode = (mode === 'register') ? 'register' : 'login';
    if (!keepValues) {
      authLastFocus = document.activeElement;
      var n = document.getElementById('authNick');
      var p1 = document.getElementById('authPass');
      var p2 = document.getElementById('authPass2');
      if (n) n.value = '';
      if (p1) p1.value = '';
      if (p2) p2.value = '';
    }
    var isReg = authMode === 'register';
    document.getElementById('authTitle').textContent = isReg ? T.auth.registerTitle : T.auth.loginTitle;
    document.getElementById('authSub').textContent = isReg ? T.auth.registerSub : T.auth.loginSub;
    document.getElementById('authSubmit').textContent = isReg ? T.auth.registerSubmit : T.auth.loginSubmit;
    document.getElementById('authSwitch').textContent = isReg ? T.auth.toLogin : T.auth.toRegister;
    document.getElementById('authPass2Label').hidden = !isReg;
    document.getElementById('authPass2').hidden = !isReg;
    document.getElementById('authPass').setAttribute('autocomplete', isReg ? 'new-password' : 'current-password');
    setAuthMsg('');
    authModal.hidden = false;
    document.documentElement.classList.add('modal-open');
    try {
      var focusEl = document.getElementById('authNick');
      if (focusEl) focusEl.focus();
    } catch (e) {}
  }

  function closeAuthModal() {
    if (!authModal || authModal.hidden) return;
    authModal.hidden = true;
    if (!sheetOpen()) document.documentElement.classList.remove('modal-open');
    try { if (authLastFocus && authLastFocus.focus) authLastFocus.focus(); } catch (e) {}
    authLastFocus = null;
  }

  function submitAuth() {
    if (authBusy) return;
    var nickEl = document.getElementById('authNick');
    var passEl = document.getElementById('authPass');
    var pass2El = document.getElementById('authPass2');
    var nickname = (nickEl.value || '').trim();
    var password = passEl.value || '';
    var isReg = authMode === 'register';
    if (cpLen(nickname) < 2) { setAuthMsg(T.auth.nickLen); nickEl.focus(); return; }
    if (cpLen(nickname) > 16) { setAuthMsg(T.auth.nickLen); nickEl.focus(); return; }
    if (!/^[가-힣A-Za-z0-9_]+$/.test(nickname)) { setAuthMsg(T.auth.nickBad); nickEl.focus(); return; }
    if (cpLen(password) < 4 || cpLen(password) > 64) { setAuthMsg(T.auth.passLen); passEl.focus(); return; }
    if (isReg && password !== (pass2El.value || '')) { setAuthMsg(T.auth.passMismatch); pass2El.focus(); return; }

    authBusy = true;
    var submit = document.getElementById('authSubmit');
    var label = submit.textContent;
    submit.disabled = true;
    submit.textContent = T.auth.busy;
    setAuthMsg('');
    api('/api/auth', {
      method: 'POST',
      body: { action: isReg ? 'register' : 'login', nickname: nickname, password: password }
    }).then(function (d) {
      authBusy = false;
      submit.disabled = false;
      submit.textContent = label;
      closeAuthModal();
      setCurrentUser(d.user);
      flash((isReg ? T.auth.welcome : T.auth.welcomeBack).replace('{n}', d.user.nickname));
    }).catch(function (err) {
      authBusy = false;
      submit.disabled = false;
      submit.textContent = label;
      setAuthMsg(T.err[err.code] || T.err.generic);
    });
  }

  function doLogout(btn) {
    if (btn) btn.disabled = true;
    api('/api/auth', { method: 'POST', body: { action: 'logout' } }).then(function () {
      setCurrentUser(null);
      flash(T.auth.bye);
    }).catch(function (err) {
      if (btn) btn.disabled = false;
      flash(T.err[err.code] || T.err.generic);
    });
  }

  function initAuth() {
    bindAuthNav();
    renderAuthNav();
    api('/api/auth').then(function (d) {
      if (d && d.user) setCurrentUser(d.user);
      else setCurrentUser(null);
    }).catch(function () {
      // API 를 못 불러와도 익명 댓글·좋아요는 그대로 동작한다.
    });
  }

  /* ============================================================
   *  상세: 좋아요 토글 (#likeBtn)
   * ============================================================ */
  function initLike() {
    var btn = document.getElementById('likeBtn');
    if (!btn) return;
    var slug = btn.getAttribute('data-slug');
    if (!slug) return;
    var ico = document.getElementById('likeIco');
    var cnt = document.getElementById('likeCount');
    var busy = false;
    // v2.9.6(QA-15): 서버 응답 전에는 0 대신 '–' 플레이스홀더 — 로딩 중 0으로 오인하지 않게.
    btn.setAttribute('aria-busy', 'true');

    function render(count, liked) {
      if (cnt) {
        cnt.textContent = (count == null || isNaN(Number(count))) ? '–' : String(count);
        cnt.setAttribute('aria-busy', 'false');
      }
      btn.setAttribute('aria-busy', 'false');
      btn.setAttribute('aria-pressed', liked ? 'true' : 'false');
      if (liked) btn.classList.add('on'); else btn.classList.remove('on');
      if (ico) ico.textContent = liked ? '❤️' : '🤍';
    }

    api('/api/likes?slug=' + encodeURIComponent(slug)).then(function (d) {
      render(d.count, d.liked);
    }).catch(function () {
      // API 를 못 부르면 '–' 그대로 두고(0으로 단정하지 않음), 누를 때 다시 시도한다.
      if (cnt) cnt.setAttribute('aria-busy', 'false');
      btn.setAttribute('aria-busy', 'false');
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

  /* ============================================================
   *  댓글 위젯 (상세 인라인 · 목록 바닥 시트 공용)
   * ============================================================ */
  function createCommentWidget(cfg) {
    // cfg: { getSlug, form, nickEl, bodyEl, msgEl, listEl, emptyEl, submitEl, countEl, onCount }
    var busy = false;
    var loggedUser = null;
    var whoEl = null;

    function setCount(n) {
      var shown = (n == null || isNaN(Number(n))) ? '–' : String(n);
      if (cfg.countEl) cfg.countEl.textContent = shown;
      if (typeof cfg.onCount === 'function') {
        try { cfg.onCount(n || 0); } catch (e) {}
      }
    }
    function setMsg(text, good) {
      if (!cfg.msgEl) return;
      cfg.msgEl.textContent = text || '';
      if (good) cfg.msgEl.classList.add('ok'); else cfg.msgEl.classList.remove('ok');
    }

    function renderList(data) {
      var items = (data && data.comments) || [];
      var listEl = cfg.listEl;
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
      if (cfg.emptyEl) cfg.emptyEl.style.display = items.length ? 'none' : '';
      setCount(data && data.count != null ? data.count : items.length);
    }

    function load() {
      var slug = cfg.getSlug();
      if (!slug) return Promise.resolve();
      return api('/api/comments?slug=' + encodeURIComponent(slug)).then(function (d) {
        renderList(d);
      }).catch(function () {
        setMsg(T.loadFail);
      });
    }

    function updateWho() {
      if (!cfg.form) return;
      if (loggedUser) {
        if (cfg.nickEl) cfg.nickEl.hidden = true;
        if (!whoEl) {
          whoEl = document.createElement('p');
          whoEl.className = 'cmt-who';
          if (cfg.bodyEl && cfg.bodyEl.parentNode === cfg.form) cfg.form.insertBefore(whoEl, cfg.bodyEl);
          else cfg.form.insertBefore(whoEl, cfg.form.firstChild);
        }
        whoEl.textContent = T.asUser.replace('{n}', loggedUser.nickname);
        whoEl.hidden = false;
      } else {
        if (cfg.nickEl) cfg.nickEl.hidden = false;
        if (whoEl) whoEl.hidden = true;
      }
    }

    if (cfg.listEl) {
      cfg.listEl.addEventListener('click', function (ev) {
        var t = ev.target;
        if (!t || !t.classList || !t.classList.contains('cmt-del')) return;
        var id = t.getAttribute('data-id');
        if (!id) return;
        if (window.confirm && !window.confirm(T.delConfirm)) return;
        t.disabled = true;
        var slug = cfg.getSlug();
        api('/api/comments?id=' + encodeURIComponent(id) + '&deviceId=' + encodeURIComponent(deviceId) + '&slug=' + encodeURIComponent(slug || ''), { method: 'DELETE' })
          .then(function (d) {
            setMsg(T.deleted, true);
            if (d && d.count != null) setCount(d.count);
            return load();
          }).catch(function (err) {
            t.disabled = false;
            setMsg(T.err[err.code] || T.err.generic);
          });
      });
    }

    if (cfg.form) {
      cfg.form.addEventListener('submit', function (ev) {
        if (ev && ev.preventDefault) ev.preventDefault();
        if (busy) return;
        var slug = cfg.getSlug();
        if (!slug) return;
        var body = (cfg.bodyEl.value || '').trim();
        var nickname = (cfg.nickEl && !loggedUser) ? (cfg.nickEl.value || '').trim() : '';
        var len = cpLen(body);
        if (len < 2) { setMsg(T.tooShort); cfg.bodyEl.focus(); return; }
        if (len > 300) { setMsg(T.tooLong); return; }
        if (!loggedUser && cpLen(nickname) > 16) { setMsg(T.nickLong); if (cfg.nickEl) cfg.nickEl.focus(); return; }
        busy = true;
        if (cfg.submitEl) cfg.submitEl.disabled = true;
        setMsg('');
        api('/api/comments', {
          method: 'POST',
          body: { slug: slug, nickname: nickname, body: body, deviceId: deviceId, lang: LANG }
        }).then(function () {
          cfg.bodyEl.value = '';
          setMsg(T.posted, true);
          return load();
        }).catch(function (err) {
          setMsg(T.err[err.code] || T.err.generic);
        }).then(function () {
          busy = false;
          if (cfg.submitEl) cfg.submitEl.disabled = false;
        });
      });
    }

    return {
      load: load,
      setUser: function (u) {
        loggedUser = u || null;
        updateWho();
        return load();
      },
      clearMsg: function () { setMsg(''); }
    };
  }

  var detailWidget = null;

  function initDetailComments() {
    var sec = document.getElementById('comments');
    if (!sec) return;
    var slug = sec.getAttribute('data-slug');
    var form = document.getElementById('commentForm');
    var bodyEl = document.getElementById('cmtBody');
    var listEl = document.getElementById('cmtList');
    if (!slug || !form || !bodyEl || !listEl) return;
    detailWidget = createCommentWidget({
      getSlug: function () { return slug; },
      form: form,
      nickEl: document.getElementById('cmtNick'),
      bodyEl: bodyEl,
      msgEl: document.getElementById('cmtMsg'),
      listEl: listEl,
      emptyEl: document.getElementById('cmtEmpty'),
      submitEl: document.getElementById('cmtSubmit'),
      countEl: document.getElementById('commentCount')
    });
    detailWidget.load();
  }

  /* ============================================================
   *  목록 카드: 🤍 N (토글) + 💬 N 댓글 → 바닥 댓글 시트
   * ============================================================ */
  var summary = { likes: {}, comments: {}, liked: {} };
  var summaryLoaded = false;
  var cardsInited = false;
  var gridEl = null;
  var likeBusy = {};

  function cardTitle(card) {
    var t = card.querySelector('.r-title') || card.querySelector('.en-title');
    return t ? (t.textContent || '').trim() : '';
  }

  function findBar(card) {
    for (var i = 0; i < card.children.length; i++) {
      if (card.children[i].classList && card.children[i].classList.contains('eng-card-bar')) return card.children[i];
    }
    return null;
  }

  function likeLabelText(slug) {
    var lc = (summary.likes && summary.likes[slug]) || 0;
    var liked = !!(summary.liked && summary.liked[slug]);
    return (liked ? '❤️' : '🤍') + (lc > 0 ? ' ' + lc : '');
  }

  function cmtLabelText(slug) {
    var cc = (summary.comments && summary.comments[slug]) || 0;
    if (LANG === 'en') return '💬' + (cc > 0 ? ' ' + cc : '') + (cc === 1 ? ' Comment' : ' Comments');
    return '💬' + (cc > 0 ? ' ' + cc : '') + ' 댓글';
  }

  function syncCard(card) {
    var slug = card.getAttribute('data-slug');
    if (!slug) return;
    var bar = findBar(card);
    if (!bar) return;
    var likeBtn = bar.querySelector('.eng-like');
    var cmtBtn = bar.querySelector('.eng-cmt');
    if (likeBtn) {
      var lt = likeLabelText(slug);
      if (likeBtn.textContent !== lt) likeBtn.textContent = lt;
      var liked = !!(summary.liked && summary.liked[slug]);
      likeBtn.setAttribute('aria-pressed', liked ? 'true' : 'false');
      if (liked) likeBtn.classList.add('on'); else likeBtn.classList.remove('on');
      var lc = (summary.likes && summary.likes[slug]) || 0;
      var la = T.likeAria + (lc > 0 ? ' ' + lc : '');
      if (likeBtn.getAttribute('aria-label') !== la) likeBtn.setAttribute('aria-label', la);
    }
    if (cmtBtn) {
      var ct = cmtLabelText(slug);
      if (cmtBtn.textContent !== ct) cmtBtn.textContent = ct;
      var cc = (summary.comments && summary.comments[slug]) || 0;
      var ca = T.cmtAria + (cc > 0 ? ' ' + cc : '');
      if (cmtBtn.getAttribute('aria-label') !== ca) cmtBtn.setAttribute('aria-label', ca);
    }
  }

  function ensureBar(card) {
    var bar = findBar(card);
    if (bar) return bar;
    var slug = card.getAttribute('data-slug');
    if (!slug) return null;
    bar = document.createElement('div');
    bar.className = 'eng-card-bar';

    var likeBtn = document.createElement('button');
    likeBtn.type = 'button';
    likeBtn.className = 'eng-btn eng-like';
    likeBtn.setAttribute('data-eng-like', slug);
    likeBtn.setAttribute('aria-pressed', 'false');
    likeBtn.textContent = '🤍';
    bar.appendChild(likeBtn);

    var cmtBtn = document.createElement('button');
    cmtBtn.type = 'button';
    cmtBtn.className = 'eng-btn eng-cmt';
    cmtBtn.setAttribute('data-eng-comments', slug);
    cmtBtn.textContent = cmtLabelText(slug);
    bar.appendChild(cmtBtn);

    card.appendChild(bar);
    return bar;
  }

  function applyBars() {
    if (!gridEl) return;
    var cards = gridEl.querySelectorAll('article[data-slug]');
    for (var i = 0; i < cards.length; i++) {
      ensureBar(cards[i]);
      syncCard(cards[i]);
    }
  }

  function syncCardsBySlug(slug) {
    if (!gridEl) return;
    var cards = gridEl.querySelectorAll('article[data-slug="' + slug + '"]');
    for (var i = 0; i < cards.length; i++) syncCard(cards[i]);
  }

  function toggleCardLike(slug) {
    if (!slug || likeBusy[slug]) return;
    likeBusy[slug] = true;
    api('/api/likes', { method: 'POST', body: { slug: slug, deviceId: deviceId } }).then(function (d) {
      summary.likes[slug] = d.count || 0;
      summary.liked[slug] = !!d.liked;
      syncCardsBySlug(slug);
    }).catch(function (err) {
      flash(T.err[err.code] || T.err.generic);
    }).then(function () {
      likeBusy[slug] = false;
    });
  }

  function initCards() {
    gridEl = document.getElementById('recipeGrid');
    if (!gridEl || !window.fetch) return;
    cardsInited = true;

    applyBars();
    if (window.MutationObserver) {
      var timer = null;
      new MutationObserver(function () {
        if (timer) clearTimeout(timer);
        timer = setTimeout(applyBars, 20);
      }).observe(gridEl, { childList: true });
    }

    gridEl.addEventListener('click', function (ev) {
      var t = ev.target;
      while (t && t !== gridEl && !(t.getAttribute && (t.getAttribute('data-eng-like') || t.getAttribute('data-eng-comments')))) {
        t = t.parentNode;
      }
      if (!t || t === gridEl) return;
      var likeSlug = t.getAttribute('data-eng-like');
      if (likeSlug) {
        if (ev && ev.preventDefault) ev.preventDefault();
        toggleCardLike(likeSlug);
        return;
      }
      var cmtSlug = t.getAttribute('data-eng-comments');
      if (cmtSlug) {
        if (ev && ev.preventDefault) ev.preventDefault();
        var card = t;
        while (card && card !== gridEl && !(card.getAttribute && card.getAttribute('data-slug'))) card = card.parentNode;
        var title = card && card !== gridEl ? cardTitle(card) : '';
        openSheet(cmtSlug, title, t);
      }
    });

    api('/api/summary').then(function (d) {
      summary.likes = (d && d.likes) || {};
      summary.comments = (d && d.comments) || {};
      summary.liked = {};
      var liked = (d && d.liked) || [];
      for (var i = 0; i < liked.length; i++) summary.liked[liked[i]] = true;
      summaryLoaded = true;
      applyBars();
    }).catch(function () {
      // 집계를 못 불러와도 카드 버튼은 보이고, 누르면 시트/토글을 다시 시도한다.
      applyBars();
    });
  }

  /* ---------- 바닥에서 올라오는 댓글 시트 ---------- */
  var sheetEls = null;
  var sheetWidget = null;
  var sheetSlug = '';
  var sheetLastFocus = null;

  function sheetOpen() {
    return !!(sheetEls && !sheetEls.backdrop.hidden);
  }

  function buildSheet() {
    if (sheetEls) return;
    var backdrop = document.createElement('div');
    backdrop.className = 'cmt-sheet-backdrop';
    backdrop.id = 'cmtSheetBackdrop';
    backdrop.hidden = true;

    var sheet = document.createElement('div');
    sheet.className = 'cmt-sheet';
    sheet.id = 'cmtSheet';
    sheet.setAttribute('role', 'dialog');
    sheet.setAttribute('aria-modal', 'true');
    sheet.setAttribute('aria-labelledby', 'cmtSheetTitle');
    sheet.setAttribute('tabindex', '-1');

    var handle = document.createElement('div');
    handle.className = 'sheet-handle';
    handle.setAttribute('aria-hidden', 'true');
    sheet.appendChild(handle);

    var head = document.createElement('div');
    head.className = 'sheet-head';
    var h = document.createElement('h2');
    h.id = 'cmtSheetTitle';
    h.appendChild(document.createTextNode('💬 ' + T.comments + ' '));
    var sub = document.createElement('span');
    sub.className = 'sub';
    var cnt = document.createElement('span');
    cnt.id = 'cmtSheetCount';
    cnt.textContent = '0';
    sub.appendChild(cnt);
    sub.appendChild(document.createTextNode(LANG === 'en' ? '' : '개'));
    h.appendChild(sub);
    head.appendChild(h);

    var closeBtn = document.createElement('button');
    closeBtn.type = 'button';
    closeBtn.className = 'sheet-close';
    closeBtn.id = 'cmtSheetClose';
    closeBtn.setAttribute('aria-label', T.close);
    closeBtn.textContent = '✕';
    head.appendChild(closeBtn);
    sheet.appendChild(head);

    var recipe = document.createElement('p');
    recipe.className = 'sheet-recipe';
    recipe.id = 'cmtSheetRecipe';
    sheet.appendChild(recipe);

    var form = document.createElement('form');
    form.className = 'cmt-form';
    form.id = 'cmtSheetForm';
    form.setAttribute('novalidate', '');

    var nick = document.createElement('input');
    nick.className = 'cmt-nick';
    nick.id = 'cmtSheetNick';
    nick.type = 'text';
    nick.maxLength = 16;
    nick.setAttribute('autocomplete', 'off');
    nick.placeholder = T.nickPh;
    nick.setAttribute('aria-label', T.nickPh);
    form.appendChild(nick);

    var body = document.createElement('textarea');
    body.className = 'cmt-body';
    body.id = 'cmtSheetBody';
    body.rows = 2;
    body.maxLength = 300;
    body.placeholder = T.bodyPh;
    body.setAttribute('aria-label', T.bodyPh);
    form.appendChild(body);

    var row = document.createElement('div');
    row.className = 'cmt-row';
    var hint = document.createElement('span');
    hint.className = 'cmt-hint';
    hint.textContent = LANG === 'en'
      ? 'Please be kind. Links and rude words are blocked automatically.'
      : '서로 배려하는 말로 남겨 주세요. 링크·비속어는 자동으로 막혀요.';
    row.appendChild(hint);
    var submit = document.createElement('button');
    submit.type = 'submit';
    submit.className = 'cmt-submit';
    submit.id = 'cmtSheetSubmit';
    submit.textContent = T.post;
    row.appendChild(submit);
    form.appendChild(row);
    sheet.appendChild(form);

    var msg = document.createElement('p');
    msg.className = 'cmt-msg';
    msg.id = 'cmtSheetMsg';
    msg.setAttribute('role', 'status');
    msg.setAttribute('aria-live', 'polite');
    sheet.appendChild(msg);

    var list = document.createElement('ul');
    list.className = 'cmt-list';
    list.id = 'cmtSheetList';
    sheet.appendChild(list);

    var empty = document.createElement('p');
    empty.className = 'cmt-empty';
    empty.id = 'cmtSheetEmpty';
    empty.textContent = T.emptyHint;
    sheet.appendChild(empty);

    backdrop.appendChild(sheet);
    document.body.appendChild(backdrop);

    backdrop.addEventListener('click', function (ev) {
      if (ev.target === backdrop) closeSheet();
    });
    closeBtn.addEventListener('click', closeSheet);
    document.addEventListener('keydown', function (ev) {
      if (ev && ev.key === 'Escape' && sheetOpen()) closeSheet();
    });

    sheetWidget = createCommentWidget({
      getSlug: function () { return sheetSlug; },
      form: form,
      nickEl: nick,
      bodyEl: body,
      msgEl: msg,
      listEl: list,
      emptyEl: empty,
      submitEl: submit,
      countEl: cnt,
      onCount: function (n) {
        if (!sheetSlug) return;
        summary.comments[sheetSlug] = n;
        syncCardsBySlug(sheetSlug);
      }
    });

    sheetEls = { backdrop: backdrop, sheet: sheet, recipe: recipe, cnt: cnt, widget: sheetWidget };
  }

  function openSheet(slug, title, trigger) {
    if (!slug) return;
    buildSheet();
    sheetLastFocus = trigger || document.activeElement;
    sheetSlug = slug;
    sheetEls.recipe.textContent = title || '';
    sheetEls.recipe.style.display = title ? '' : 'none';
    sheetEls.cnt.textContent = summaryLoaded ? String((summary.comments && summary.comments[slug]) || 0) : '–';
    sheetEls.widget.clearMsg();
    sheetEls.widget.setUser(currentUser);
    sheetEls.backdrop.hidden = false;
    document.documentElement.classList.add('modal-open');
    document.documentElement.classList.add('sheet-open');
    try { sheetEls.sheet.focus({ preventScroll: true }); } catch (e) { try { sheetEls.sheet.focus(); } catch (e2) {} }
  }

  function closeSheet() {
    if (!sheetOpen()) return;
    sheetEls.backdrop.hidden = true;
    document.documentElement.classList.remove('sheet-open');
    if (!authModal || authModal.hidden) document.documentElement.classList.remove('modal-open');
    sheetSlug = '';
    try { if (sheetLastFocus && sheetLastFocus.focus) sheetLastFocus.focus(); } catch (e) {}
    sheetLastFocus = null;
  }

  /* ============================================================
   *  시작
   * ============================================================ */
  try { initLike(); } catch (e) {}
  try { initDetailComments(); } catch (e) {}
  try { initCards(); } catch (e) {}
  try {
    onAuthChange(function (u) {
      if (detailWidget) detailWidget.setUser(u);
      if (sheetWidget && sheetOpen()) sheetWidget.setUser(u);
    });
    initAuth();
  } catch (e) {}
})();
