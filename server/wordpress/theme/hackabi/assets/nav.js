(function () {
  'use strict';

  var header = document.getElementById('site-header');
  var toggle = document.querySelector('.nav-toggle');
  var nav = document.getElementById('primary-nav');
  var body = document.body;
  var reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  if (header) {
    var onScroll = function () {
      header.classList.toggle('is-scrolled', window.scrollY > 8);
    };
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
  }

  /* Reveal elements as they enter the viewport. */
  function initReveal() {
    if (!document.documentElement.classList.contains('ho-anim')) return;

    var selector = [
      '.ho-card',
      '.ho-head',
      '.ho-media',
      '.ho-hero-media',
      '.ho-step',
      '.ho-mini-step',
      '.ho-faq',
      '.ho-stat',
      '.ho-contact-item'
    ].join(',');

    var items = Array.prototype.slice.call(document.querySelectorAll(selector));
    if (!items.length) return;

    var revealAll = function () {
      items.forEach(function (el) { el.classList.add('is-in'); });
    };

    if (reduceMotion || !('IntersectionObserver' in window)) {
      revealAll();
      return;
    }

    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        entry.target.classList.add('is-in');
        observer.unobserve(entry.target);
      });
    }, { rootMargin: '0px 0px -6% 0px', threshold: 0.08 });

    items.forEach(function (el) {
      var siblings = el.parentElement ? Array.prototype.slice.call(el.parentElement.children) : [];
      var index = siblings.indexOf(el);
      if (index > 0) {
        el.style.transitionDelay = Math.min(index, 4) * 75 + 'ms';
      }
      observer.observe(el);
    });

    /* Safety net: never leave content hidden. */
    window.setTimeout(revealAll, 5000);
  }

  initReveal();

  function closeNav() {
    body.classList.remove('nav-open');
    if (toggle) toggle.setAttribute('aria-expanded', 'false');
  }

  if (toggle && nav) {
    toggle.addEventListener('click', function () {
      var open = body.classList.toggle('nav-open');
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    });

    nav.addEventListener('click', function (event) {
      var link = event.target.closest('a');
      if (!link) return;

      var item = link.parentElement;
      var isMobile = window.matchMedia('(max-width: 940px)').matches;

      if (isMobile && item && item.classList.contains('menu-item-has-children')) {
        var submenu = item.querySelector('.sub-menu');
        if (submenu) {
          event.preventDefault();
          var open = item.classList.toggle('is-open');
          link.setAttribute('aria-expanded', open ? 'true' : 'false');
        }
      }
    });

    document.addEventListener('click', function (event) {
      if (!body.classList.contains('nav-open')) return;
      if (nav.contains(event.target) || toggle.contains(event.target)) return;
      closeNav();
    });

    document.addEventListener('keydown', function (event) {
      if (event.key === 'Escape') closeNav();
    });

    window.addEventListener('resize', function () {
      if (window.innerWidth > 940) closeNav();
    });
  }
})();
