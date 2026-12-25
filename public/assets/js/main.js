/* ちゃいるどりいむ MayMay — site script (no dependencies) */
(function () {
  var root = document.documentElement;
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* ---------- ヘッダーの高さを --header-h に入れる（ページ上部の背景をヘッダーの裏までのばすのに使う） ---------- */
  var siteHeader = document.querySelector('.cd-header');
  if (siteHeader) {
    var setHeaderH = function () { root.style.setProperty('--header-h', siteHeader.offsetHeight + 'px'); };
    setHeaderH();
    if ('ResizeObserver' in window) new ResizeObserver(setHeaderH).observe(siteHeader);
    else window.addEventListener('resize', setHeaderH);
  }

  /* ---------- Scroll reveal (.cd-reveal → .is-in) ---------- */
  root.classList.add('cd-js');
  var reveals = document.querySelectorAll('.cd-reveal');
  if (reduce || !('IntersectionObserver' in window)) {
    reveals.forEach(function (el) { el.classList.add('is-in'); });
  } else {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting) { en.target.classList.add('is-in'); io.unobserve(en.target); }
      });
    }, { rootMargin: '0px 0px -10% 0px' });
    reveals.forEach(function (el) { io.observe(el); });
  }

  /* ---------- Mobile menu ---------- */
  var menu = document.getElementById('m-menu');
  var openers = document.querySelectorAll('[data-menu-open]');
  var lastFocus = null;
  // 開いている間は、メニュー以外（裏のページ）を操作・読み上げの対象から外す
  function setBehindInert(on) {
    Array.prototype.forEach.call(menu.parentNode.children, function (el) {
      if (el !== menu) el.toggleAttribute('inert', on);
    });
  }
  function setMenu(open) {
    if (!menu) return;
    setBehindInert(open);
    menu.classList.toggle('is-open', open);
    menu.setAttribute('aria-hidden', open ? 'false' : 'true');
    document.body.classList.toggle('is-locked', open);
    openers.forEach(function (b) { b.setAttribute('aria-expanded', open ? 'true' : 'false'); });
    if (open) {
      lastFocus = document.activeElement;
      var close = menu.querySelector('button[data-menu-close]');
      if (close) close.focus();
    } else if (lastFocus) {
      lastFocus.focus();
    }
  }
  openers.forEach(function (b) { b.addEventListener('click', function () { setMenu(true); }); });
  if (menu) {
    menu.addEventListener('click', function (e) {
      if (e.target.closest('[data-menu-close]') || e.target.closest('a')) setMenu(false);
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && menu.classList.contains('is-open')) setMenu(false);
    });
  }

  /* ---------- Tabs (survey) : [role=tablist] with aria-controls ---------- */
  document.querySelectorAll('[role=tablist][data-tabs]').forEach(function (list) {
    list.addEventListener('click', function (e) {
      var tab = e.target.closest('[role=tab]');
      if (!tab) return;
      list.querySelectorAll('[role=tab]').forEach(function (t) {
        var on = t === tab;
        t.setAttribute('aria-selected', on ? 'true' : 'false');
        var panel = document.getElementById(t.getAttribute('aria-controls'));
        if (panel) panel.hidden = !on;
      });
    });
  });

  /* ---------- ブログ：/blog/posts.json（新しい順）から一覧・トップのお知らせ欄を描く ---------- */
  function esc(t) {
    return String(t).replace(/[&<>"']/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; });
  }
  function fmtDate(d) { return d.replace(/-/g, '.'); }
  function postCard(p, tag) {
    return '<a class="cd-post" href="' + esc(p.url) + '"><div class="cd-post__media"><img class="cd-post__photo" src="' + esc(p.thumb) + '" alt="" loading="lazy"></div>' +
      '<div class="cd-post__body"><div class="cd-post__meta"><time datetime="' + esc(p.date) + '">' + fmtDate(p.date) + '</time></div>' +
      '<' + tag + ' class="cd-post__title">' + esc(p.title) + '</' + tag + '><p class="cd-post__excerpt">' + esc(p.excerpt) + '</p></div></a>';
  }
  var postsCache = {};
  function loadPosts(src) {
    if (!postsCache[src]) postsCache[src] = fetch(src).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); });
    return postsCache[src];
  }

  // 一覧ページ：最初に data-blog-step 件、下端に近づくたびに同じ件数ずつ足す（無限スクロール）
  document.querySelectorAll('[data-blog-list]').forEach(function (list) {
    var step = parseInt(list.getAttribute('data-blog-step'), 10) || 12;
    var more = document.querySelector('[data-blog-more]');
    loadPosts(list.getAttribute('data-blog-list')).then(function (posts) {
      var shown = 0;
      function next() {
        list.insertAdjacentHTML('beforeend', posts.slice(shown, shown + step).map(function (p) { return postCard(p, 'h2'); }).join(''));
        shown += step;
        if (more) more.hidden = shown >= posts.length;
        return shown < posts.length;
      }
      if (!next() || !more) return;
      if (!('IntersectionObserver' in window)) { while (next()); return; }
      var ob = new IntersectionObserver(function (entries) {
        if (entries[0].isIntersecting && !next()) ob.disconnect();
      }, { rootMargin: '0px 0px 600px 0px' });
      ob.observe(more);
    }).catch(function () {
      list.innerHTML = '<p class="pg-blog__more">記事を読み込めませんでした。時間をおいて再度お試しください。</p>';
    });
  });

  // トップ：最新 n 件（PC はカード、スマホ・タブレットは文字中心の一覧。見た目は CSS で切り替える）
  document.querySelectorAll('[data-blog-cards]').forEach(function (box) {
    var n = parseInt(box.getAttribute('data-blog-count'), 10) || 3;
    loadPosts(box.getAttribute('data-blog-cards')).then(function (posts) {
      box.innerHTML = posts.slice(0, n).map(function (p) { return postCard(p, 'h3'); }).join('');
    }).catch(function () {});
  });

  /* ---------- ブログ記事の写真：[data-lightbox] をクリックで拡大表示（←→・スワイプで前後、Esc・背景で閉じる） ---------- */
  var lbLinks = Array.prototype.slice.call(document.querySelectorAll('a[data-lightbox]'));
  // 写真に代替テキストがないリンクには、読み上げ用の名前を付ける
  lbLinks.forEach(function (a, i) {
    var img = a.querySelector('img');
    if (!a.hasAttribute('aria-label') && !a.textContent.trim() && !(img && img.alt.trim())) a.setAttribute('aria-label', '写真' + (i + 1) + 'を拡大表示');
  });
  if (lbLinks.length && window.HTMLDialogElement) {
    var icon = function (d) { return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="' + d + '"/></svg>'; };
    var lb = document.createElement('dialog');
    lb.className = 'pg-lightbox';
    lb.setAttribute('aria-label', '写真の拡大表示');
    lb.innerHTML = '<img alt="">' +
      '<button class="pg-lightbox__btn pg-lightbox__close" type="button" aria-label="閉じる">' + icon('M18 6 6 18M6 6l12 12') + '</button>' +
      '<button class="pg-lightbox__btn pg-lightbox__prev" type="button" aria-label="前の写真">' + icon('m15 18-6-6 6-6') + '</button>' +
      '<button class="pg-lightbox__btn pg-lightbox__next" type="button" aria-label="次の写真">' + icon('m9 18 6-6-6-6') + '</button>' +
      '<p class="pg-lightbox__count" aria-live="polite"></p>';
    document.body.appendChild(lb);
    var lbImg = lb.querySelector('img'), lbCount = lb.querySelector('.pg-lightbox__count'), lbIndex = 0;
    var show = function (i) {
      lbIndex = (i + lbLinks.length) % lbLinks.length;
      lbImg.src = lbLinks[lbIndex].getAttribute('href');
      lbCount.textContent = (lbIndex + 1) + ' / ' + lbLinks.length;
    };
    // 閉じるときも開くときと同じ 0.3 秒のフェードを見せてから close() する
    var closeTimer = null;
    var closeLb = function () {
      if (!lb.open || closeTimer) return;
      lb.classList.add('is-closing');
      closeTimer = setTimeout(function () {
        lb.close();
        lb.classList.remove('is-closing');
        closeTimer = null;
      }, reduce ? 0 : 300);
    };
    lb.addEventListener('cancel', function (e) { e.preventDefault(); closeLb(); }); // Esc
    if (lbLinks.length < 2) lb.setAttribute('data-single', '');
    lbLinks.forEach(function (a, i) {
      a.addEventListener('click', function (e) { e.preventDefault(); show(i); lb.showModal(); });
    });
    lb.addEventListener('click', function (e) {
      if (e.target.closest('.pg-lightbox__prev')) show(lbIndex - 1);
      else if (e.target.closest('.pg-lightbox__next')) show(lbIndex + 1);
      else if (e.target === lb || e.target.closest('.pg-lightbox__close')) closeLb();
    });
    lb.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowLeft') show(lbIndex - 1);
      if (e.key === 'ArrowRight') show(lbIndex + 1);
    });
    var touchX = null;
    lb.addEventListener('touchstart', function (e) { touchX = e.touches[0].clientX; }, { passive: true });
    lb.addEventListener('touchend', function (e) {
      if (touchX === null) return;
      var dx = e.changedTouches[0].clientX - touchX;
      if (Math.abs(dx) > 50) show(lbIndex + (dx < 0 ? 1 : -1));
      touchX = null;
    });
    lb.addEventListener('close', function () { document.body.classList.remove('is-locked'); });
    lb.addEventListener('toggle', function () { if (lb.open) document.body.classList.add('is-locked'); });
  }

  /* ---------- Swipe hint dots (top page support cards) ---------- */
  document.querySelectorAll('.tp-scroll').forEach(function (track) {
    var hint = track.nextElementSibling;
    if (!hint || !hint.classList.contains('tp-hint')) return;
    var dots = hint.querySelectorAll('i');
    track.addEventListener('scroll', function () {
      var first = track.firstElementChild;
      if (!first) return;
      var i = Math.round(track.scrollLeft / (first.offsetWidth + 14));
      dots.forEach(function (d, n) { d.classList.toggle('is-active', n === i); });
    }, { passive: true });
  });

  /* ---------- 職種ページの「この職種に応募する」：?job= の職種をエントリーフォームで選択済みにする ---------- */
  var jobParam = new URLSearchParams(location.search).get('job');
  var jobSelect = document.querySelector('#entry select[name="job"]');
  if (jobParam && jobSelect) {
    Array.prototype.forEach.call(jobSelect.options, function (o) { if (o.text === jobParam) jobSelect.value = o.value; });
  }

  /* ---------- Instagram 公式埋め込み：data-ig-posts に投稿URL（空白区切り）があれば差し替え ---------- */
  document.querySelectorAll('[data-ig-posts]').forEach(function (box) {
    var urls = box.getAttribute('data-ig-posts').split(/\s+/).filter(Boolean);
    if (!urls.length) return;
    box.innerHTML = urls.map(function (u) {
      return '<blockquote class="instagram-media" data-instgrm-permalink="' + u + '" data-instgrm-version="14"><a href="' + u + '" target="_blank" rel="noopener">Instagram で見る</a></blockquote>';
    }).join('');
    box.classList.add('is-embed');
    var s = document.createElement('script');
    s.async = true;
    s.src = 'https://www.instagram.com/embed.js';
    document.body.appendChild(s);
  });

  /* ---------- Page-top button ---------- */
  var top = document.querySelector('.cd-pagetop');
  if (top) {
    var onScroll = function () { top.classList.toggle('is-shown', window.scrollY > 600); };
    window.addEventListener('scroll', onScroll, { passive: true });
    onScroll();
  }

  /* ---------- Forms: no backend yet ---------- */
  document.querySelectorAll('form[data-placeholder-form]').forEach(function (form) {
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      alert('送信機能は準備中です。お手数ですがお電話（06-6390-3715）でお問い合わせください。');
    });
  });
})();
