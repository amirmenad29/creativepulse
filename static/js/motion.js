/* VALIDO — motion & micro-interactions (progressive enhancement) */
(function () {
  'use strict';

  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var root = document.documentElement;
  var hasVT = 'PageSwapEvent' in window; // cross-document View Transitions
  if (hasVT) root.classList.add('vt');

  function ready(fn) {
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', fn, { once: true });
    else fn();
  }
  var easeOut = function (t) { return 1 - Math.pow(1 - t, 4); };

  /* ---------- Count-up numbers ---------- */
  function animateNumber(textNode, duration) {
    var original = textNode.nodeValue;
    var match = original.match(/-?[\d,]+(\.\d+)?/);
    if (!match) return;
    var raw = match[0];
    var target = parseFloat(raw.replace(/,/g, ''));
    if (!isFinite(target) || target === 0) return;
    var decimals = (raw.split('.')[1] || '').length;
    var useCommas = raw.indexOf(',') !== -1 || Math.abs(target) >= 1000;
    var before = original.slice(0, match.index);
    var after = original.slice(match.index + raw.length);
    var start = null;

    function format(v) {
      var s = v.toFixed(decimals);
      return useCommas ? Number(s).toLocaleString('en-US', { minimumFractionDigits: decimals, maximumFractionDigits: decimals }) : s;
    }
    textNode.nodeValue = before + format(0) + after;
    function step(ts) {
      if (start === null) start = ts;
      var p = Math.min((ts - start) / duration, 1);
      textNode.nodeValue = before + format(target * easeOut(p)) + after;
      if (p < 1) requestAnimationFrame(step);
      else textNode.nodeValue = original;
    }
    requestAnimationFrame(step);
  }

  function initCountUp() {
    if (reduce) return;
    var els = document.querySelectorAll('.stat-card > strong, .podium-card > strong, .profile-stat strong');
    if (!els.length) return;
    var run = function (el) {
      for (var i = 0; i < el.childNodes.length; i++) {
        var n = el.childNodes[i];
        if (n.nodeType === 3 && /\d/.test(n.nodeValue)) { animateNumber(n, 1300); break; }
      }
    };
    if (!('IntersectionObserver' in window)) { els.forEach(run); return; }
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) { run(e.target); io.unobserve(e.target); }
      });
    }, { threshold: 0.4 });
    els.forEach(function (el) { io.observe(el); });
  }

  /* Live evaluation total: tween whenever the form updates it */
  function initTotalTween() {
    var el = document.getElementById('totalScore');
    if (!el || reduce || !window.MutationObserver) return;
    var current = parseFloat(el.textContent.replace(/,/g, '')) || 0;
    var raf = null, busy = false;
    new MutationObserver(function () {
      if (busy) return;
      var target = parseFloat(el.textContent.replace(/,/g, '')) || 0;
      if (target === current) return;
      var from = current, t0 = null;
      cancelAnimationFrame(raf);
      el.classList.add('bump');
      (function tick(ts) {
        if (t0 === null) t0 = ts;
        var p = Math.min((ts - t0) / 350, 1);
        var v = Math.round(from + (target - from) * easeOut(p));
        busy = true; el.textContent = v.toLocaleString('en-US'); busy = false;
        if (p < 1) raf = requestAnimationFrame(tick);
        else { current = target; el.classList.remove('bump'); }
      })(performance.now());
      current = target;
    }).observe(el, { childList: true, characterData: true, subtree: true });
  }

  /* ---------- Sliding navigation glider ---------- */
  function initGlider() {
    var nav = document.querySelector('.sidebar nav');
    if (!nav) return;
    var links = nav.querySelectorAll('.nav-link');
    var glider = document.createElement('span');
    glider.className = 'nav-glider no-anim';
    nav.insertBefore(glider, nav.firstChild);
    var active = nav.querySelector('.nav-link.active');

    function moveTo(link) {
      if (!link) { glider.style.setProperty('--go', 0); return; }
      glider.style.setProperty('--gy', link.offsetTop + 'px');
      glider.style.setProperty('--gh', link.offsetHeight + 'px');
      glider.style.setProperty('--go', 1);
    }
    moveTo(active);
    requestAnimationFrame(function () { requestAnimationFrame(function () { glider.classList.remove('no-anim'); }); });

    links.forEach(function (l) { l.addEventListener('mouseenter', function () { moveTo(l); }); l.addEventListener('focus', function () { moveTo(l); }); });
    nav.addEventListener('mouseleave', function () { moveTo(active); });
    window.addEventListener('resize', function () { moveTo(active); });
  }

  /* ---------- Button ripple ---------- */
  function initRipple() {
    if (reduce) return;
    document.addEventListener('pointerdown', function (e) {
      var btn = e.target.closest && e.target.closest('.btn');
      if (!btn) return;
      var r = btn.getBoundingClientRect();
      var size = Math.max(r.width, r.height) * 2;
      var s = document.createElement('span');
      s.className = 'ripple';
      s.style.width = s.style.height = size + 'px';
      s.style.left = (e.clientX - r.left - size / 2) + 'px';
      s.style.top = (e.clientY - r.top - size / 2) + 'px';
      btn.appendChild(s);
      setTimeout(function () { s.remove(); }, 650);
    }, { passive: true });
  }

  /* ---------- Card spotlight following the pointer ---------- */
  function initSpotlight() {
    if (reduce || !window.matchMedia('(hover: hover)').matches) return;
    document.addEventListener('pointermove', function (e) {
      var card = e.target.closest && e.target.closest('.stat-card, .project-card, .podium-card');
      if (!card) return;
      var r = card.getBoundingClientRect();
      card.style.setProperty('--mx', (e.clientX - r.left) + 'px');
      card.style.setProperty('--my', (e.clientY - r.top) + 'px');
    }, { passive: true });
  }

  /* ---------- Topbar shadow on scroll ---------- */
  function initTopbar() {
    var bar = document.querySelector('.topbar');
    if (!bar) return;
    var on = function () { bar.classList.toggle('is-scrolled', window.scrollY > 8); };
    window.addEventListener('scroll', on, { passive: true });
    on();
  }

  /* ---------- Flash messages auto-dismiss ---------- */
  function initAlerts() {
    document.querySelectorAll('.alert').forEach(function (a) {
      setTimeout(function () {
        if (!a.isConnected) return;
        a.classList.add('is-leaving');
        setTimeout(function () { a.remove(); }, 380);
      }, 6500);
    });
  }

  /* ---------- Page-leave fallback (browsers without View Transitions) ---------- */
  function initPageLeave() {
    if (hasVT || reduce) return;
    document.addEventListener('click', function (e) {
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      var a = e.target.closest && e.target.closest('a[href]');
      if (!a || a.target === '_blank' || a.hasAttribute('download')) return;
      var url;
      try { url = new URL(a.href, location.href); } catch (_) { return; }
      if (url.origin !== location.origin) return;
      if (url.pathname === location.pathname && url.search === location.search) return; // anchors / same page
      if (/\/static\//.test(url.pathname)) return; // files & uploads open normally
      e.preventDefault();
      document.body.classList.add('page-leaving');
      setTimeout(function () { location.href = a.href; }, 220);
    });
    // Restore the page if the user comes back via the back button (bfcache)
    window.addEventListener('pageshow', function (ev) {
      if (ev.persisted) document.body.classList.remove('page-leaving');
    });
  }

  /* ---------- Chart.js defaults (smooth, staggered bars) ---------- */
  function initChartDefaults() {
    if (!window.Chart || reduce) return;
    Chart.defaults.font.family = "'DM Sans', sans-serif";
    Chart.defaults.animation = { duration: 1300, easing: 'easeOutQuart' };
    Chart.defaults.transitions.active = { animation: { duration: 250 } };
  }

  ready(function () {
    initGlider();
    initCountUp();
    initTotalTween();
    initRipple();
    initSpotlight();
    initTopbar();
    initAlerts();
    initPageLeave();
  });
  initChartDefaults(); // runs before page scripts create their charts
})();
