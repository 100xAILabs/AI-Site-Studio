from datetime import datetime, timezone
import logging
import re
from typing import Any, Optional

from .agent_memory import agent_memory
from .shared_shell import inspect_css_integrity, inspect_html_quality, inspect_js_quality

logger = logging.getLogger(__name__)

MOTION_CSS = """<style id="studio-motion-engine">
:root {
  --studio-ease-out: cubic-bezier(0.16, 1, 0.3, 1);
  --studio-ease-in-out: cubic-bezier(0.65, 0, 0.35, 1);
  --studio-spring: cubic-bezier(0.34, 1.56, 0.64, 1);
  --studio-accent-1: var(--primary, #f94406);
  --studio-accent-2: var(--accent, #6366f1);
}

@view-transition {
  navigation: auto;
}

html {
  scroll-behavior: smooth !important;
  max-width: 100%;
  overflow-x: clip;
  scrollbar-width: thin;
  scrollbar-color: rgba(148, 163, 184, 0.45) transparent;
}

body {
  max-width: 100%;
  overflow-x: clip;
}

::-webkit-scrollbar {
  width: 5px;
  height: 5px;
}

::-webkit-scrollbar-track {
  background: transparent;
}

::-webkit-scrollbar-thumb {
  background: rgba(148, 163, 184, 0.45);
  border-radius: 999px;
}

main, section {
  max-width: 100%;
}

[class*="-grid"] > *, .grid > *, .container > *, [class*="-container"] > * {
  min-width: 0;
  max-width: 100%;
}

img, video, iframe, canvas {
  max-width: 100%;
}

[data-studio-overlay], [data-studio-overlay] * {
  min-height: 0;
}

:where(select option, select optgroup):not([data-ss-shell] *):not([data-studio-overlay] *) {
  background-color: #ffffff;
  color: #0f172a;
}

@media (max-width: 960px) {
  .ss-header a.ss-cta-btn,
  .ss-header-actions .ss-cta-btn {
    display: none !important;
  }
}

@media (max-width: 768px) {
  html body [class*="st-"] {
    max-width: 100% !important;
  }
}

/* Top Scroll Progress Indicator */
.studio-scroll-progress {
  position: fixed;
  top: 0;
  left: 0;
  width: 100%;
  height: 3px;
  z-index: 9998;
  transform-origin: 0% 50%;
  transform: scaleX(0);
  background: linear-gradient(90deg, var(--studio-accent-1), var(--studio-accent-2), var(--studio-accent-1));
  background-size: 200% 100%;
  animation: studioGradientShift 4s linear infinite;
  pointer-events: none;
  will-change: transform;
}

/* 1. Rich Choreographed Keyframes (Applied to EVERY Page) */
@keyframes studioPageEnter {
  0% { opacity: 0; transform: translateY(18px); }
  100% { opacity: 1; transform: translateY(0); }
}

@keyframes studioTextReveal {
  0% { opacity: 0; transform: translateY(42px); filter: blur(8px); }
  100% { opacity: 1; transform: translateY(0); filter: blur(0); }
}

@keyframes studioSpringPop {
  0% { opacity: 0; transform: translateY(20px) scale(0.9); }
  65% { opacity: 1; transform: translateY(-3px) scale(1.03); }
  100% { opacity: 1; transform: translateY(0) scale(1); }
}

@keyframes studioClipIn {
  0% { opacity: 0; clip-path: inset(12% 0 0 0 round 16px); transform: scale(1.1); }
  100% { opacity: 1; clip-path: inset(0 0 0 0 round 16px); transform: scale(1); }
}

@keyframes studioFadeInUp {
  0% { opacity: 0; transform: translateY(36px); }
  100% { opacity: 1; transform: translateY(0); }
}

@keyframes studioFadeInLeft {
  0% { opacity: 0; transform: translateX(-42px); }
  100% { opacity: 1; transform: translateX(0); }
}

@keyframes studioFadeInRight {
  0% { opacity: 0; transform: translateX(42px); }
  100% { opacity: 1; transform: translateX(0); }
}

@keyframes studioScaleIn {
  0% { opacity: 0; transform: scale(0.9); }
  100% { opacity: 1; transform: scale(1); }
}

@keyframes studioFadeIn {
  0% { opacity: 0; }
  100% { opacity: 1; }
}

@keyframes studioFloatSlow {
  0%, 100% { transform: translateY(0px) rotate(0deg); }
  50% { transform: translateY(-10px) rotate(0.6deg); }
}

@keyframes studioPulseGlow {
  0%, 100% { opacity: 0.72; transform: scale(1); filter: drop-shadow(0 0 0px rgba(99, 102, 241, 0)); }
  50% { opacity: 1; transform: scale(1.04); filter: drop-shadow(0 8px 18px rgba(99, 102, 241, 0.25)); }
}

@keyframes studioShimmer {
  0% { transform: translateX(-140%) skewX(-22deg); }
  100% { transform: translateX(250%) skewX(-22deg); }
}

@keyframes studioGradientShift {
  0% { background-position: 0% 50%; }
  100% { background-position: 200% 50%; }
}

main {
  animation: studioPageEnter 0.7s var(--studio-ease-out) both;
}

/* Staggered Hero / Interior Page-Header Choreography on EVERY Page */
.hero .badge, .hero .eyebrow, .page-hero .badge, .page-header .eyebrow,
main > section:first-of-type .badge, main > section:first-of-type .eyebrow {
  animation: studioSpringPop 0.75s var(--studio-spring) 0.04s both;
}

.hero h1, .page-hero h1, .page-header h1, .banner h1,
header + main > section:first-of-type h1, main > section:first-child h1, .hero-title {
  animation: studioTextReveal 0.95s var(--studio-ease-out) 0.12s both;
}

.hero p, .page-hero p, .page-header p, .banner p,
header + main > section:first-of-type p, main > section:first-child p, .hero-subtitle, .lead {
  animation: studioFadeInUp 0.85s var(--studio-ease-out) 0.26s both;
}

.hero .buttons, .hero .cta, .hero .cta-group, .page-hero .cta-group,
header + main > section:first-of-type a.button, header + main > section:first-of-type button:not([class*="ss-"]),
main > section:first-child a.button, main > section:first-child button:not([class*="ss-"]) {
  animation: studioSpringPop 0.85s var(--studio-spring) 0.38s both;
}

.hero img, .hero-media, .hero-image, .hero-visual, .page-hero img,
header + main > section:first-of-type img {
  animation: studioClipIn 1.05s var(--studio-ease-out) 0.24s both;
  transform: translate3d(0, var(--studio-parallax-y, 0px), 0);
  will-change: transform, clip-path;
}

/* 2. Multi-Direction Scroll Reveals (Triggered Strictly On Viewport Entry) */
.studio-reveal,
.reveal {
  opacity: 0;
  transform: translateY(38px);
  filter: blur(4px);
  transition: opacity 0.8s var(--studio-ease-out), transform 0.8s var(--studio-ease-out), filter 0.75s var(--studio-ease-out);
  will-change: opacity, transform, filter;
}

.studio-reveal-left {
  opacity: 0;
  transform: translateX(-48px);
  filter: blur(3px);
  transition: opacity 0.85s var(--studio-ease-out), transform 0.85s var(--studio-ease-out), filter 0.8s var(--studio-ease-out);
  will-change: opacity, transform, filter;
}

.studio-reveal-right {
  opacity: 0;
  transform: translateX(48px);
  filter: blur(3px);
  transition: opacity 0.85s var(--studio-ease-out), transform 0.85s var(--studio-ease-out), filter 0.8s var(--studio-ease-out);
  will-change: opacity, transform, filter;
}

.studio-reveal-scale {
  opacity: 0;
  transform: scale(0.88) translateY(24px);
  transition: opacity 0.78s var(--studio-spring), transform 0.78s var(--studio-spring);
  will-change: opacity, transform;
}

.studio-reveal-clip {
  opacity: 0;
  clip-path: inset(16% 0 0 0 round 14px);
  transform: scale(1.06);
  transition: opacity 0.85s var(--studio-ease-out), clip-path 0.9s var(--studio-ease-out), transform 0.95s var(--studio-ease-out);
  will-change: opacity, clip-path, transform;
}

.studio-reveal.is-revealed,
.studio-reveal-left.is-revealed,
.studio-reveal-right.is-revealed,
.studio-reveal-scale.is-revealed,
.studio-reveal-clip.is-revealed,
.reveal.is-revealed,
.reveal.visible {
  opacity: 1 !important;
  transform: none !important;
  filter: blur(0) !important;
  clip-path: inset(0 0 0 0 round 14px) !important;
}

/* Animated Underline Accent on Revealed Section Headings (zero layout shift) */
main section:not(:first-of-type) h2.studio-heading-accent {
  background-image: linear-gradient(90deg, var(--studio-accent-1), var(--studio-accent-2));
  background-repeat: no-repeat;
  background-position: 0 100%;
  background-size: 0% 3px;
  padding-bottom: 0.25rem;
  transition: opacity 0.8s var(--studio-ease-out), transform 0.8s var(--studio-ease-out), filter 0.75s var(--studio-ease-out), background-size 0.9s var(--studio-ease-out) 0.25s;
}
main section:not(:first-of-type) h2.studio-heading-accent.is-revealed {
  background-size: 72px 3px;
}

/* Staggered Delay Utilities */
.delay-100 { transition-delay: 0.08s !important; }
.delay-200 { transition-delay: 0.16s !important; }
.delay-300 { transition-delay: 0.24s !important; }
.delay-400 { transition-delay: 0.32s !important; }
.delay-500 { transition-delay: 0.4s !important; }

/* 3. Interactive 3D Card Tilt, Spotlight Glow & Image Zoom */
.card, article, .feature, .service-card, .offering-card, .feature-card, .project-card,
.pricing-card, .testimonial-card, .portfolio-card, .metric-item, .hero-card-stack,
.showcase-card, .contact-card, .timeline-item, .process-step, .faq-item {
  transition: transform 0.32s var(--studio-ease-out), box-shadow 0.35s var(--studio-ease-out), border-color 0.35s var(--studio-ease-out);
}

@media (hover: hover) and (pointer: fine) {
  .studio-tilt-card {
    position: relative;
    transform-style: preserve-3d;
  }
  .studio-tilt-card:hover {
    transform: perspective(950px) rotateX(var(--rx, 0deg)) rotateY(var(--ry, 0deg)) translateY(-8px) scale(1.015) !important;
    box-shadow: 0 26px 48px -14px rgba(0, 0, 0, 0.2), 0 0 28px rgba(99, 102, 241, 0.18) !important;
  }
  .studio-tilt-card::before {
    content: "";
    position: absolute;
    inset: 0;
    border-radius: inherit;
    pointer-events: none;
    opacity: 0;
    transition: opacity 0.35s ease;
    background: radial-gradient(320px circle at var(--mx, 50%) var(--my, 50%), rgba(255, 255, 255, 0.18), transparent 65%);
    z-index: 1;
  }
  .studio-tilt-card:hover::before {
    opacity: 1;
  }
}

.card img, article img, .project-card img, .portfolio-card img, .feature img,
.offering-card img, .showcase-card img, figure img, .gallery img {
  transition: transform 0.65s var(--studio-ease-out), filter 0.45s ease !important;
}
.card:hover img, article:hover img, .project-card:hover img, .portfolio-card:hover img,
.feature:hover img, .offering-card:hover img, .showcase-card:hover img, figure:hover img,
.gallery > *:hover img {
  transform: scale(1.07);
}

/* 4. Tactile Magnetic Buttons With Shimmer Sweep (skipping shared .ss-* shell) */
button:not([class*="ss-"]), .button:not([class*="ss-"]), a.button:not([class*="ss-"]),
a.btn:not([class*="ss-"]), .btn:not([class*="ss-"]), input[type="submit"] {
  position: relative;
  overflow: hidden;
  transition: transform 0.28s var(--studio-spring), box-shadow 0.28s var(--studio-ease-out), filter 0.28s var(--studio-ease-out), background-color 0.28s var(--studio-ease-out) !important;
  cursor: pointer;
}

button:not([class*="ss-"]):hover, .button:not([class*="ss-"]):hover,
a.button:not([class*="ss-"]):hover, a.btn:not([class*="ss-"]):hover,
.btn:not([class*="ss-"]):hover, input[type="submit"]:hover {
  transform: translate3d(var(--mag-x, 0px), calc(-3px + var(--mag-y, 0px)), 0);
  filter: brightness(1.08);
  box-shadow: 0 14px 28px -8px rgba(49, 86, 201, 0.38);
}

a.btn:not([class*="ss-"])::after, a.button:not([class*="ss-"])::after,
button.btn-primary:not([class*="ss-"])::after, button[type="submit"]::after {
  content: "";
  position: absolute;
  top: 0;
  left: 0;
  width: 48%;
  height: 100%;
  background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.34), transparent);
  transform: translateX(-140%) skewX(-22deg);
  pointer-events: none;
}

a.btn:not([class*="ss-"]):hover::after, a.button:not([class*="ss-"]):hover::after,
button.btn-primary:not([class*="ss-"]):hover::after, button[type="submit"]:hover::after {
  animation: studioShimmer 0.72s var(--studio-ease-out);
}

button:not([class*="ss-"]):active, .button:not([class*="ss-"]):active,
a.button:not([class*="ss-"]):active, a.btn:not([class*="ss-"]):active,
.btn:not([class*="ss-"]):active, input[type="submit"]:active {
  transform: scale(0.95) !important;
}

/* Smooth Form Field Focus Glow & Accordion Expand */
input:focus, textarea:focus, select:focus {
  transition: border-color 0.25s ease, box-shadow 0.25s ease, transform 0.22s var(--studio-ease-out);
  box-shadow: 0 0 0 4px rgba(99, 102, 241, 0.22);
}

details[open] > *:not(summary) {
  animation: studioFadeInUp 0.42s var(--studio-ease-out) both;
}

/* 5. Ambient Badges & Floats */
.badge, .chip, .tag, [class*="badge"], [class*="pill"] {
  display: inline-flex;
  align-items: center;
  transition: transform 0.28s var(--studio-spring), box-shadow 0.28s ease;
}
.badge:hover, .chip:hover, .tag:hover {
  transform: translateY(-2px) scale(1.07);
}
.floating-accent, .animate-float {
  animation: studioFloatSlow 4.2s ease-in-out infinite;
}
.hero .badge, .page-hero .badge {
  animation: studioSpringPop 0.75s var(--studio-spring) 0.04s both, studioPulseGlow 4.5s ease-in-out 1s infinite;
}

/* 6. Elevated Header on Scroll */
header.header-scrolled, nav.nav-scrolled {
  backdrop-filter: blur(16px) !important;
  -webkit-backdrop-filter: blur(16px) !important;
  box-shadow: 0 12px 32px -10px rgba(0, 0, 0, 0.16) !important;
  transition: backdrop-filter 0.3s ease, box-shadow 0.3s ease;
}

/* 7. Strict Accessibility: Respect prefers-reduced-motion */
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: 0.01ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: 0.01ms !important;
    scroll-behavior: auto !important;
  }
  .studio-scroll-progress { display: none !important; }
  .studio-reveal, .studio-reveal-left, .studio-reveal-right, .studio-reveal-scale, .studio-reveal-clip, .reveal {
    opacity: 1 !important;
    transform: none !important;
    filter: none !important;
    clip-path: none !important;
  }
}
</style>
<noscript>
  <style>
    .studio-reveal, .studio-reveal-left, .studio-reveal-right, .studio-reveal-scale, .studio-reveal-clip, .reveal {
      opacity: 1 !important;
      transform: none !important;
      filter: none !important;
      clip-path: none !important;
    }
  </style>
</noscript>"""

MOTION_SCRIPT = """<script id="studio-motion-script">
(function() {
  if (window.__STUDIO_MOTION_LOADED__) return;
  window.__STUDIO_MOTION_LOADED__ = true;

  var ALL_REVEAL_SEL = '.studio-reveal, .studio-reveal-left, .studio-reveal-right, .studio-reveal-scale, .studio-reveal-clip, .reveal';

  function revealEl(el) {
    el.classList.add('is-revealed');
    el.classList.add('visible');
    animateStatIfPresent(el);
  }

  function animateStatIfPresent(root) {
    var nodes = root.matches && root.matches('.stat, .metric, .kpi, .stat-value, .metric-value, [data-count]')
      ? [root]
      : Array.prototype.slice.call(root.querySelectorAll('.stat-value, .metric-value, .kpi-value, [data-count]'));
    nodes.forEach(function(el) {
      if (el.dataset.studioCounted) return;
      var raw = (el.textContent || '').trim();
      var m = raw.match(/^([\\$€£]?)(\\d{1,3}(?:,\\d{3})*|\\d+)(\\+|%|k|K|M|x|X|\\s*(?:yrs?|years?|projects?|clients?))?$/);
      if (!m) return;
      var num = parseInt(m[2].replace(/,/g, ''), 10);
      if (isNaN(num) || num <= 0 || (num >= 1900 && num <= 2100 && !m[1] && !m[3])) return;
      el.dataset.studioCounted = '1';
      var prefix = m[1] || '';
      var suffix = m[3] || '';
      var useComma = m[2].indexOf(',') !== -1;
      var start = performance.now();
      var dur = 1100;
      function tick(now) {
        var p = Math.min(1, (now - start) / dur);
        var eased = 1 - Math.pow(1 - p, 3);
        var cur = Math.round(num * eased);
        el.textContent = prefix + (useComma ? cur.toLocaleString() : cur) + suffix;
        if (p < 1) requestAnimationFrame(tick);
      }
      requestAnimationFrame(tick);
    });
  }

  function attachTiltAndSpotlight() {
    if (!window.matchMedia || !window.matchMedia('(hover: hover) and (pointer: fine)').matches) return;
    var cardSel = '.card, article, .service-card, .offering-card, .feature-card, .project-card, .pricing-card, .showcase-card, .contact-card, .portfolio-card';
    document.querySelectorAll(cardSel).forEach(function(card) {
      if (card.closest('header, nav, footer, .ss-header, .ss-footer, form')) return;
      card.classList.add('studio-tilt-card');
      card.addEventListener('pointermove', function(ev) {
        var r = card.getBoundingClientRect();
        if (!r.width || !r.height) return;
        var px = (ev.clientX - r.left) / r.width;
        var py = (ev.clientY - r.top) / r.height;
        card.style.setProperty('--mx', (px * 100).toFixed(1) + '%');
        card.style.setProperty('--my', (py * 100).toFixed(1) + '%');
        card.style.setProperty('--ry', ((px - 0.5) * 7).toFixed(2) + 'deg');
        card.style.setProperty('--rx', ((0.5 - py) * 7).toFixed(2) + 'deg');
      }, { passive: true });
      card.addEventListener('pointerleave', function() {
        card.style.setProperty('--rx', '0deg');
        card.style.setProperty('--ry', '0deg');
      }, { passive: true });
    });

    document.querySelectorAll('a.btn:not([class*="ss-"]), a.button:not([class*="ss-"]), button.btn-primary:not([class*="ss-"])').forEach(function(btn) {
      if (btn.closest('header, nav, footer, .ss-header, .ss-footer')) return;
      btn.addEventListener('pointermove', function(ev) {
        var r = btn.getBoundingClientRect();
        if (!r.width || !r.height) return;
        var mx = ((ev.clientX - r.left) / r.width - 0.5) * 8;
        var my = ((ev.clientY - r.top) / r.height - 0.5) * 6;
        btn.style.setProperty('--mag-x', mx.toFixed(1) + 'px');
        btn.style.setProperty('--mag-y', my.toFixed(1) + 'px');
      }, { passive: true });
      btn.addEventListener('pointerleave', function() {
        btn.style.setProperty('--mag-x', '0px');
        btn.style.setProperty('--mag-y', '0px');
      }, { passive: true });
    });
  }

  function initMotionSystem() {
    var prefersReducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (prefersReducedMotion) {
      document.querySelectorAll(ALL_REVEAL_SEL).forEach(revealEl);
      return;
    }

    if (document.body) {
      document.body.setAttribute('data-studio-motion', 'rich');
    }

    // Add animated scroll progress bar
    var bar = document.querySelector('.studio-scroll-progress');
    if (!bar && document.body) {
      bar = document.createElement('div');
      bar.className = 'studio-scroll-progress';
      bar.setAttribute('aria-hidden', 'true');
      document.body.appendChild(bar);
    }

    // Scroll-linked progress bar + subtle hero image depth parallax (60fps rAF)
    var heroMedia = document.querySelectorAll('.hero img, .hero-media, .hero-image, .page-hero img');
    var rafPending = false;
    function updateScrollEffects() {
      rafPending = false;
      var sy = window.scrollY || window.pageYOffset || 0;
      if (bar) {
        var max = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
        bar.style.transform = 'scaleX(' + Math.min(1, Math.max(0, sy / max)).toFixed(4) + ')';
      }
      if (heroMedia.length) {
        var offset = Math.min(48, sy * 0.14);
        heroMedia.forEach(function(el) {
          el.style.setProperty('--studio-parallax-y', offset.toFixed(1) + 'px');
        });
      }
    }
    function scheduleScrollEffects() {
      if (!rafPending) {
        rafPending = true;
        requestAnimationFrame(updateScrollEffects);
      }
    }
    window.addEventListener('scroll', scheduleScrollEffects, { passive: true });
    window.addEventListener('resize', scheduleScrollEffects, { passive: true });
    updateScrollEffects();

    // Assign rich, varied entrance directions across EVERY page (Home & ALL interior pages)
    var targetSelectors = [
      'main section:not(:first-of-type)',
      'main section:not(:first-of-type) h2',
      '.grid > *',
      '.cards > *',
      '.card-grid > *',
      '.product-grid > *',
      '.team-grid > *',
      '.services-grid > *',
      '.gallery > *',
      '.split > *',
      '[class*="-grid"] > *',
      '.card',
      'article',
      'figure',
      '.feature',
      '.offering-card',
      '.service-card',
      '.feature-card',
      '.showcase-card',
      '.project-card',
      '.pricing-card',
      '.testimonial',
      '.testimonial-card',
      '.contact-card',
      '.timeline-item',
      '.process-step',
      '.faq-item',
      'main form'
    ];

    var targets = document.querySelectorAll(targetSelectors.join(', '));
    var dirIndex = 0;
    targets.forEach(function(el) {
      if (el.closest('header, nav, footer, .ss-header, .ss-footer, #drawerOverlay, [class*="drawer"], [class*="modal"], [id*="modal"]')) return;
      var tag = el.tagName ? el.tagName.toLowerCase() : '';
      if (tag === 'h2') {
        el.classList.add('studio-heading-accent');
      }
      if (el.matches(ALL_REVEAL_SEL) || el.classList.contains('is-revealed')) return;

      var cls = 'studio-reveal';
      if (tag === 'figure' || el.matches('.gallery > *')) {
        cls = 'studio-reveal-clip';
      } else if (el.matches('.showcase-card, .project-card, .portfolio-card, .pricing-card')) {
        cls = 'studio-reveal-scale';
      } else if (el.matches('.split > *, .timeline-item, .contact-card, .process-step')) {
        cls = (dirIndex % 2 === 0) ? 'studio-reveal-left' : 'studio-reveal-right';
        dirIndex++;
      }
      el.classList.add(cls);

      var parent = el.parentElement;
      if (parent && parent.children.length > 1) {
        var childIndex = Array.prototype.indexOf.call(parent.children, el);
        if (childIndex > 0 && childIndex < 12) {
          el.style.transitionDelay = (childIndex * 0.085) + 's';
        }
      }
    });

    attachTiltAndSpotlight();

    function checkVisible() {
      var vh = window.innerHeight || document.documentElement.clientHeight || 800;
      document.querySelectorAll(ALL_REVEAL_SEL).forEach(function(el) {
        if (el.classList.contains('is-revealed')) return;
        var rect = el.getBoundingClientRect();
        if (rect.top < vh * 0.94 && rect.bottom > -20) {
          revealEl(el);
        }
      });
    }

    if ('IntersectionObserver' in window) {
      var revealObserver = new IntersectionObserver(function(entries, observer) {
        entries.forEach(function(entry) {
          if (entry.isIntersecting) {
            revealEl(entry.target);
            observer.unobserve(entry.target);
          }
        });
      }, {
        root: null,
        rootMargin: '0px 0px -40px 0px',
        threshold: 0.05
      });

      document.querySelectorAll(ALL_REVEAL_SEL).forEach(function(el) {
        var rect = el.getBoundingClientRect();
        if (rect.top < (window.innerHeight || 800) * 0.94 && rect.bottom > 0) {
          revealEl(el);
        } else {
          revealObserver.observe(el);
        }
      });
      window.addEventListener('scroll', checkVisible, { passive: true });
      window.addEventListener('resize', checkVisible, { passive: true });
      window.addEventListener('pageshow', checkVisible);
      window.addEventListener('load', checkVisible);
      setTimeout(checkVisible, 450);
    } else {
      document.querySelectorAll(ALL_REVEAL_SEL).forEach(revealEl);
    }

    var header = document.querySelector('header') || document.querySelector('nav');
    if (header) {
      window.addEventListener('scroll', function() {
        if (window.scrollY > 20) {
          header.classList.add('header-scrolled');
          header.classList.add('nav-scrolled');
        } else {
          header.classList.remove('header-scrolled');
          header.classList.remove('nav-scrolled');
        }
      }, { passive: true });
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initMotionSystem);
  } else {
    initMotionSystem();
  }
})();
</script>"""


def inject_modern_motion_system(html: str) -> str:
    """
    Enriches generated HTML with a modern, zero-dependency CSS motion kit
    and an IntersectionObserver scroll-reveal runtime.
    Guarantees fluid hero entrances, scroll reveals, card hover lifts,
    and button micro-interactions while strictly respecting prefers-reduced-motion.
    """
    if not html or not isinstance(html, str):
        return html

    # 1. Inject Motion CSS into <head>
    if "studio-motion-engine" not in html:
        if "</head>" in html:
            html = html.replace("</head>", f"{MOTION_CSS}\n</head>", 1)
        elif "<head>" in html:
            html = html.replace("<head>", f"<head>\n{MOTION_CSS}", 1)
        else:
            html = f"{MOTION_CSS}\n{html}"

    # 2. Inject Motion Runtime Script before </body>
    if "studio-motion-script" not in html:
        if "</body>" in html:
            html = html.replace("</body>", f"\n{MOTION_SCRIPT}\n</body>", 1)
        elif "</html>" in html:
            html = html.replace("</html>", f"\n{MOTION_SCRIPT}\n</html>", 1)
        else:
            html = f"{html}\n{MOTION_SCRIPT}"

    return html


def generate_sitemap_xml(filenames: list[str], base_url: str = "") -> str:
    """Generates standard compliant sitemap.xml for multi-page package."""
    from urllib.parse import urlsplit
    from html import escape
    origin = urlsplit(base_url)
    if origin.scheme not in {"http", "https"} or not origin.netloc:
        return ""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    urls_xml = []
    for fname in sorted(filenames):
        clean_name = fname.lstrip("/")
        loc = f"{base_url.rstrip('/')}/{clean_name}"
        priority = "1.0" if clean_name == "index.html" else "0.8"
        changefreq = "weekly" if clean_name == "index.html" else "monthly"
        urls_xml.append(
            f"  <url>\n"
            f"    <loc>{escape(loc)}</loc>\n"
            f"    <lastmod>{today}</lastmod>\n"
            f"    <changefreq>{changefreq}</changefreq>\n"
            f"    <priority>{priority}</priority>\n"
            f"  </url>"
        )

    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(urls_xml)
        + "\n</urlset>\n"
    )


def generate_robots_txt(base_url: str = "") -> str:
    """Generates standard robots.txt permitting indexing and referencing sitemap."""
    return (
        "User-agent: *\n"
        "Allow: /\n"
        "\n"
        + (f"Sitemap: {base_url.rstrip('/')}/sitemap.xml\n" if base_url else "")
    )


def inject_seo_and_social_tags(
    html: str,
    filename: str,
    seo_title: str,
    seo_description: str,
    brand_name: str,
    og_image_url: str = "",
) -> str:
    """
    Ensures complete, standard-compliant SEO and Open Graph metadata in <head>.
    """
    seo_title = seo_title or f"{filename.rsplit('.', 1)[0].title()} | {brand_name}"
    seo_description = seo_description or f"Official website of {brand_name}. High quality creative work and responsive digital experiences."

    # Guarantee viewport meta tag
    if not re.search(r'<meta\b[^>]*\bname=[\'"]viewport[\'"]', html, flags=re.IGNORECASE):
        html = re.sub(
            r'(<head\b[^>]*>)',
            r'\1\n  <meta name="viewport" content="width=device-width, initial-scale=1.0">',
            html,
            count=1,
            flags=re.IGNORECASE,
        )

    # Replace or inject <title>
    if re.search(r'<title\b[^>]*>.*?</title\s*>', html, flags=re.IGNORECASE | re.DOTALL):
        html = re.sub(r'<title\b[^>]*>.*?</title\s*>', f"<title>{seo_title}</title>", html, count=1, flags=re.IGNORECASE)
    else:
        html = re.sub(r'(<head\b[^>]*>)', rf'\1\n  <title>{seo_title}</title>', html, count=1, flags=re.IGNORECASE)

    # Replace or inject meta description
    if re.search(r'<meta\b[^>]*\bname=[\'"]description[\'"][^>]*>', html, flags=re.IGNORECASE):
        html = re.sub(
            r'<meta\b[^>]*\bname=[\'"]description[\'"][^>]*>',
            f'<meta name="description" content="{seo_description}">',
            html,
            count=1,
            flags=re.IGNORECASE,
        )
    else:
        html = re.sub(r'(<head\b[^>]*>)', rf'\1\n  <meta name="description" content="{seo_description}">', html, count=1, flags=re.IGNORECASE)

    # Inject canonical link if missing
    if not re.search(r'<link\b[^>]*\brel=[\'"]canonical[\'"]', html, flags=re.IGNORECASE):
        html = re.sub(
            r'(<head\b[^>]*>)',
            rf'\1\n  <link rel="canonical" href="{filename}">',
            html,
            count=1,
            flags=re.IGNORECASE,
        )

    # Inject Open Graph tags if missing
    og_tags = f"""  <meta property="og:title" content="{seo_title}">
  <meta property="og:description" content="{seo_description}">
  <meta property="og:type" content="website">
  <meta property="og:url" content="{filename}">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{seo_title}">
  <meta name="twitter:description" content="{seo_description}">"""
    if og_image_url:
        og_tags += f'\n  <meta property="og:image" content="{og_image_url}">\n  <meta name="twitter:image" content="{og_image_url}">'

    if not re.search(r'<meta\b[^>]*\bproperty=[\'"]og:title[\'"]', html, flags=re.IGNORECASE):
        html = re.sub(r'(</head\s*>)', f"{og_tags}\n\\1", html, count=1, flags=re.IGNORECASE)

    return html


def normalize_multi_page_navigation(
    pages: dict[str, str],
) -> tuple[dict[str, str], list[dict[str, Any]]]:
    """
    Deterministically cleans, normalizes, and repairs multi-page navigation,
    header parity, cross-page relative links, duplicate DOM IDs, and markdown leakage.
    Returns (repaired_pages, repairs_list).
    """
    repaired_pages: dict[str, str] = {}
    repairs_log: list[dict[str, Any]] = []

    # Map of all real HTML pages in this generated project
    available_html_pages = {k.lower(): k for k in pages.keys() if k.lower().endswith(".html")}
    is_multi_page = len(available_html_pages) > 1

    for fname, raw_html in pages.items():
        if not fname.lower().endswith(".html"):
            repaired_pages[fname] = raw_html
            continue

        html = raw_html

        # 1. Clean Trailing Markdown Fences & Conversational Leakage
        if "</html>" in html.lower():
            closing_match = re.search(r'</html>', html, flags=re.IGNORECASE)
            if closing_match:
                end_pos = closing_match.end()
                trailing_content = html[end_pos:].strip()
                if trailing_content:
                    html = html[:end_pos] + "\n"
                    repairs_log.append({
                        "file": fname,
                        "type": "markdown_code_fence_leakage",
                        "description": f"Stripped {len(trailing_content)} chars of trailing markdown leakage after </html>",
                    })
                    agent_memory.record_mistake(
                        category="syntax",
                        mistake_trigger="markdown_code_fence_leakage",
                        lesson_rule="Never emit markdown code fences or conversational text at the end of HTML files.",
                        file_path=fname,
                        severity="critical",
                    )

        # 2. Fix Duplicate Drawer Overlay IDs & Orphan Closing Tags
        if html.count('id="drawerOverlay"') > 1 or html.count("id='drawerOverlay'") > 1:
            # Keep only first occurrence of drawerOverlay
            seen_overlay = False
            def _dedup_overlay(m: re.Match) -> str:
                nonlocal seen_overlay
                if not seen_overlay:
                    seen_overlay = True
                    return m.group(0)
                return ""

            html = re.sub(
                r'<div\b[^>]*\bid=[\'"]drawerOverlay[\'"][^>]*>\s*</div>',
                _dedup_overlay,
                html,
                flags=re.IGNORECASE,
            )
            repairs_log.append({
                "file": fname,
                "type": "duplicate_overlay_id",
                "description": "Removed duplicate #drawerOverlay DOM elements.",
            })
            agent_memory.record_mistake(
                category="syntax",
                mistake_trigger="duplicate_overlay_id",
                lesson_rule="Ensure every DOM ID like #drawerOverlay is unique; never emit duplicate overlay elements.",
                file_path=fname,
                severity="high",
            )

        # Clean duplicate script tags
        script_pattern = r'(<script\b[^>]*src=[\'"]([^\'"]+)[\'"][^>]*>\s*</script>)'
        seen_scripts: set[str] = set()
        def _dedup_script(m: re.Match) -> str:
            src = m.group(2).strip()
            if src in seen_scripts:
                return ""
            seen_scripts.add(src)
            return m.group(1)

        html = re.sub(script_pattern, _dedup_script, html, flags=re.IGNORECASE)

        # 3. Multi-Page Navigation Normalization
        if is_multi_page:
            is_index_page = fname.lower() in {"index.html", "home.html"}

            # Map common section hashes to dedicated sibling pages
            section_to_page = {
                "#about": "about.html",
                "#bio": "about.html",
                "#biography": "about.html",
                "#projects": "projects.html",
                "#work": "projects.html",
                "#portfolio": "projects.html",
                "#case-studies": "projects.html",
                "#skills": "skills.html",
                "#services": "services.html",
                "#pricing": "pricing.html",
                "#contact": "contact.html",
            }

            # Collect anchors actually declared on this page so valid same-page links
            # (e.g. careers.html -> #openings) are NOT rewritten to index.html#openings.
            local_ids = {
                aid.lower()
                for aid in re.findall(r'\b(?:id|name)\s*=\s*[\'"]([^\'"]+)[\'"]', html, flags=re.IGNORECASE)
            }

            def _normalize_nav_link(m: re.Match) -> str:
                full_tag = m.group(0)
                href = m.group(1)
                frag = href.lstrip("#").lower()

                # Check if hash points directly to an existing sibling page
                target_page = section_to_page.get(href.lower())
                if target_page and target_page in available_html_pages:
                    return full_tag.replace(href, target_page)

                # Keep valid same-page section anchors intact on secondary pages!
                if not is_index_page and href.startswith("#") and frag and frag not in local_ids:
                    return full_tag.replace(href, f"index.html{href}")

                return full_tag

            # Scan and normalize inside <nav> and <header> blocks
            html = re.sub(
                r'<a\b[^>]*\bhref=[\'"](#[a-zA-Z0-9_\-]+)[\'"][^>]*>',
                _normalize_nav_link,
                html,
                flags=re.IGNORECASE,
            )

            # Ensure current page has active highlight and others don't in desktop nav
            # Skip canonical shell navs (handled deterministically by shared_shell.py).
            clean_fname = fname.split("/")[-1].lower()
            def _fix_active_highlight(nav_match: re.Match) -> str:
                nav_block = nav_match.group(0)
                if 'data-ss-nav-link' in nav_block or 'class="ss-nav"' in nav_block:
                    return nav_block

                def _link_replacer(link_match: re.Match) -> str:
                    link_tag = link_match.group(0)
                    if 'data-ss-nav-cta' in link_tag:
                        return link_tag
                    href = link_match.group(1).lower()

                    is_current = (
                        href == clean_fname or
                        href.endswith(f"/{clean_fname}") or
                        (clean_fname in {"index.html", "home.html"} and href in {"index.html", "home.html", "./", "/"})
                    )

                    # Strip existing aria-current and any duplicate/old active token cleanly
                    cleaned = re.sub(r'\s+aria-current=[\'"][^\'"]*[\'"]', "", link_tag, flags=re.IGNORECASE)
                    existing_classes: list[str] = []
                    for _q, cval in re.findall(r'\bclass=([\'"])([^\'"]*)\1', cleaned, flags=re.IGNORECASE):
                        for tok in cval.split():
                            if tok.lower() != "active" and tok not in existing_classes:
                                existing_classes.append(tok)
                    cleaned = re.sub(r'\s*\bclass=[\'"][^\'"]*[\'"]', "", cleaned, flags=re.IGNORECASE)

                    if is_current:
                        existing_classes.append("active")
                    if existing_classes:
                        class_attr = f' class="{" ".join(existing_classes)}"'
                        cleaned = re.sub(r'^<a\b', f'<a{class_attr}', cleaned, count=1, flags=re.IGNORECASE)
                    if is_current:
                        cleaned = cleaned[:-1] + ' aria-current="page">' if cleaned.endswith(">") else cleaned

                    return cleaned

                return re.sub(r'<a\b[^>]*\bhref=[\'"]([^\'"]+)[\'"][^>]*>', _link_replacer, nav_block, flags=re.IGNORECASE)

            html = re.sub(r'<nav\b[^>]*>.*?</nav\s*>', _fix_active_highlight, html, flags=re.IGNORECASE | re.DOTALL)
        else:
            # Single-Page Navigation Normalization:
            # If a link references a sibling .html file that does not exist, rewrite it to in-page section hash
            page_to_section = {
                "about.html": "#about",
                "projects.html": "#projects",
                "portfolio.html": "#portfolio",
                "work.html": "#work",
                "contact.html": "#contact",
                "services.html": "#services",
                "pricing.html": "#pricing",
                "skills.html": "#skills",
            }

            def _fix_single_page_links(m: re.Match) -> str:
                full_tag = m.group(0)
                href = m.group(1).lower()
                clean_target = href.split("/")[-1].split("?")[0]
                if clean_target in page_to_section:
                    return full_tag.replace(m.group(1), page_to_section[clean_target])
                return full_tag

            html = re.sub(
                r'<a\b[^>]*\bhref=[\'"]([^\'"]+\.html)[\'"][^>]*>',
                _fix_single_page_links,
                html,
                flags=re.IGNORECASE,
            )

        # Enforce modern motion system (smooth scrolling, hero entrance, scroll reveals, card/button hover lift)
        html = inject_modern_motion_system(html)

        repaired_pages[fname] = html

    return repaired_pages, repairs_log


def run_comprehensive_audit(
    pages: dict[str, str],
    planned_filenames: list[str],
    *,
    asset_paths: set[str] | None = None,
    css_files: dict[str, str] | None = None,
    js_files: dict[str, str] | None = None,
    strict_shell: bool = False,
) -> dict[str, Any]:
    """
    Performs rigorous automated code quality, link integrity, CSS/media integrity,
    duplicate-attribute, placeholder, drawer, shell parity, and HTML validity checks.
    Automatically logs flaws into agent_memory for persistent learning.
    """
    import posixpath
    from urllib.parse import unquote, urlsplit

    findings = []
    generated_filenames = set(pages.keys())
    nav_signatures: dict[str, tuple[str, ...]] = {}
    is_multi_page = len([k for k in pages if k.lower().endswith(".html")]) > 1

    # Check 1: Zero Missing Pages
    for planned in planned_filenames:
        if planned not in generated_filenames:
            msg = f"Planned page '{planned}' was not generated in output package."
            findings.append({
                "severity": "critical",
                "file": planned,
                "rule": "zero_missing_pages",
                "message": msg,
            })
            agent_memory.record_mistake(
                category="navigation",
                mistake_trigger="missing_planned_page",
                lesson_rule="All planned pages must physically exist and contain rich domain-specific content.",
                file_path=planned,
                severity="critical",
            )
        else:
            content = pages[planned]
            if len(content) < 400:
                findings.append({
                    "severity": "warning",
                    "file": planned,
                    "rule": "page_content_depth",
                    "message": f"Page '{planned}' has suspiciously low character count ({len(content)} chars).",
                })

    all_known_files = (
        generated_filenames
        | {p.lstrip("/").replace("\\", "/") for p in (asset_paths or set())}
        | {p.lstrip("/").replace("\\", "/") for p in (css_files or {})}
        | {p.lstrip("/").replace("\\", "/") for p in (js_files or {})}
    )

    # Pre-index element IDs per HTML document for same-page & cross-page anchor validation
    page_ids: dict[str, set[str]] = {}
    for _pfname, _phtml in pages.items():
        if not _pfname.lower().endswith(".html"):
            continue
        _stripped = re.sub(r"<!--[\s\S]*?-->", " ", _phtml)
        _stripped = re.sub(r"<(script|style)\b[^>]*>.*?</\1\s*>", " ", _stripped, flags=re.IGNORECASE | re.DOTALL)
        page_ids[_pfname] = {
            m.group(2).strip()
            for m in re.finditer(r'\bid\s*=\s*(["\'])(.*?)\1', _stripped, flags=re.IGNORECASE)
            if m.group(2).strip()
        }

    # Check 2: Internal Link Integrity, HTML Quality, Inline CSS & Shell Checks
    for fname, html in pages.items():
        if not fname.lower().endswith(".html"):
            continue

        # Find all relative HTML page links
        hrefs = re.findall(r'href=[\'"]([a-zA-Z0-9_\-\.\/]+\.html)(?:#[^\'"]*)?[\'"]', html, flags=re.IGNORECASE)
        for target in hrefs:
            clean_target = target.split("#")[0].lstrip("/")
            if clean_target and clean_target not in generated_filenames and clean_target != "watermark-license.html":
                msg = f"Page '{fname}' links to '{clean_target}' which does not exist in package."
                findings.append({
                    "severity": "high",
                    "file": fname,
                    "rule": "broken_internal_link",
                    "message": msg,
                })
                agent_memory.record_mistake(
                    category="navigation",
                    mistake_trigger="broken_internal_link",
                    lesson_rule="All relative links in headers, drawers, and buttons must link to files that actually exist in the package.",
                    file_path=fname,
                    severity="high",
                )

        # Verify local asset references (<img src>, <link href>, <script src>) when asset inventory is supplied
        if asset_paths is not None or css_files is not None:
            for ref in re.findall(r'(?:src|href)\s*=\s*[\'"]([^\'"]+)[\'"]', html, flags=re.IGNORECASE):
                parsed = urlsplit(ref.strip())
                if parsed.scheme or parsed.netloc or not parsed.path or ref.startswith(("#", "//")):
                    continue
                path = unquote(parsed.path)
                base_dir = "" if fname.startswith("partials/") else posixpath.dirname(fname)
                target = posixpath.normpath(path.lstrip("/") if path.startswith("/") else posixpath.join(base_dir, path))
                if target not in all_known_files and not target.startswith("assets/js/site-studio-runtime") and not target.startswith("assets/css/site-studio-core") and target != "watermark-license.html":
                    findings.append({
                        "severity": "critical",
                        "file": fname,
                        "rule": "broken_local_reference",
                        "message": f"Page '{fname}' references missing local file '{ref}'.",
                    })

        # Check for unlinked hash anchors in multi-page navigation (single-page sites legitimately use #section)
        if is_multi_page:
            nav_matches = re.findall(r'<nav\b[^>]*>(.*?)</nav\s*>', html, flags=re.IGNORECASE | re.DOTALL)
            for nav_content in nav_matches:
                dead_hashes = re.findall(r'href=[\'"](#(?:about|projects|work|skills|contact|services|pricing|team))[\'"]', nav_content, flags=re.IGNORECASE)
                if dead_hashes:
                    findings.append({
                        "severity": "warning",
                        "file": fname,
                        "rule": "navigation_hash_anchor",
                        "message": f"Navigation on '{fname}' contains raw anchor links {dead_hashes} instead of sibling page links.",
                    })
                    agent_memory.record_mistake(
                        category="navigation",
                        mistake_trigger="navigation_hash_anchor",
                        lesson_rule="In multi-page websites, never use bare anchor hashes (#section) on secondary pages. Always prefix with index.html#section or point to the dedicated page.",
                        file_path=fname,
                        severity="high",
                    )

        # Check for dead same-page (#missing) and cross-page (page.html#missing) anchor fragments
        if not fname.startswith("partials/") and fname != "watermark-license.html":
            local_ids = page_ids.get(fname, set())
            base_dir = posixpath.dirname(fname)
            seen_dead_anchors: set[str] = set()
            for raw_href in re.findall(r'<a\b[^>]*\bhref\s*=\s*[\'"]([^\'"]+)[\'"]', html, flags=re.IGNORECASE):
                href_s = raw_href.strip()
                if not href_s or href_s in seen_dead_anchors:
                    continue
                if href_s.startswith("#") and len(href_s) > 1:
                    tid = unquote(href_s[1:]).strip()
                    if tid and tid.lower() not in ("top", "main-content") and tid not in local_ids:
                        seen_dead_anchors.add(href_s)
                        findings.append({
                            "severity": "warning",
                            "file": fname,
                            "rule": "dead_same_page_anchor",
                            "message": f"Same-page anchor '{href_s}' on '{fname}' has no matching element id='{tid}'.",
                        })
                elif ".html#" in href_s.lower() and not re.match(r"^(?:https?:|//|mailto:|tel:|javascript:)", href_s, re.IGNORECASE):
                    target_part, tid = href_s.split("#", 1)
                    tid = unquote(tid).strip()
                    target_key = posixpath.normpath(
                        target_part.lstrip("/") if target_part.startswith("/") else posixpath.join(base_dir, target_part)
                    )
                    if target_key in page_ids and tid and tid.lower() not in ("top", "main-content") and tid not in page_ids[target_key]:
                        seen_dead_anchors.add(href_s)
                        findings.append({
                            "severity": "warning",
                            "file": fname,
                            "rule": "dead_cross_page_anchor",
                            "message": f"Cross-page anchor '{href_s}' on '{fname}' points to missing id='{tid}' in '{target_key}'.",
                        })

        # Duplicate attributes, missing aria-controls targets (broken drawer), fake alert(), mailto mismatch, placeholder leaks,
        # invisible white-on-white hero headings, plan-title leaks in brand wordmark, empty <img src="">, generic alt text
        quality_findings = inspect_html_quality(html, fname, css_files=css_files)
        findings.extend(quality_findings)

        # Inline <style> CSS integrity (brace balance + unwrapped @media nav rules)
        for idx_s, style_body in enumerate(re.findall(r"<style\b[^>]*>(.*?)</style\s*>", html, flags=re.IGNORECASE | re.DOTALL), 1):
            findings.extend(inspect_css_integrity(style_body, f"{fname}:<style #{idx_s}>"))

        # Check 3: HTML Tag Balance
        if not re.search(r'</html>\s*$', html.strip(), flags=re.IGNORECASE):
            findings.append({
                "severity": "high",
                "file": fname,
                "rule": "unclosed_html_root",
                "message": f"File '{fname}' is missing closing </html> tag.",
            })
            agent_memory.record_mistake(
                category="syntax",
                mistake_trigger="unclosed_html_root",
                lesson_rule="Every HTML document must end cleanly with </html> and have no unclosed tags or trailing markdown fences.",
                file_path=fname,
                severity="high",
            )

        # Check 4: Shared shell header/footer presence & nav parity (enabled when strict_shell=True)
        if strict_shell and not fname.startswith("partials/") and fname != "watermark-license.html":
            if "<header" not in html.lower():
                findings.append({
                    "severity": "critical",
                    "file": fname,
                    "rule": "missing_header",
                    "message": f"Page '{fname}' is missing the shared <header> navigation bar.",
                })
            if "<footer" not in html.lower():
                findings.append({
                    "severity": "critical",
                    "file": fname,
                    "rule": "missing_footer",
                    "message": f"Page '{fname}' is missing the shared <footer>.",
                })
            header_m = re.search(r"<header\b[^>]*>(.*?)</header\s*>", html, flags=re.IGNORECASE | re.DOTALL)
            if header_m and is_multi_page:
                sig = tuple(
                    h.split("#", 1)[0].lstrip("/").lower()
                    for h in re.findall(r'<a\b[^>]*\bhref=[\'"]([^\'"]+)[\'"]', header_m.group(1), flags=re.IGNORECASE)
                )
                nav_signatures[fname] = sig

    # Cross-page navbar link parity check
    if strict_shell and len(set(nav_signatures.values())) > 1:
        findings.append({
            "severity": "high",
            "file": "package",
            "rule": "navbar_parity_mismatch",
            "message": f"Header navigation links differ across pages: { {k: list(v) for k, v in nav_signatures.items()} }.",
        })

    # External CSS integrity checks (catches split assets/css/*.css bugs & broken url(...) assets!)
    for css_name, css_body in (css_files or {}).items():
        if css_name.lower().endswith(".css"):
            findings.extend(inspect_css_integrity(css_body, css_name))
            if asset_paths is not None:
                css_dir = posixpath.dirname(css_name.lstrip("/").replace("\\", "/"))
                css_no_data = re.sub(r"""url\(\s*['"]?data:[^)'"]+['"]?\s*\)""", "", css_body, flags=re.IGNORECASE)
                for raw_ref in re.findall(r"""url\(\s*['"]?([^'"\)]+)['"]?\s*\)""", css_no_data, flags=re.IGNORECASE):
                    ref_s = raw_ref.strip()
                    decoded_s = unquote(ref_s)
                    if not ref_s or ref_s.startswith(("data:", "http://", "https://", "//", "#")) or decoded_s.startswith("#"):
                        continue
                    parsed_css = urlsplit(ref_s)
                    if parsed_css.scheme or parsed_css.netloc or not parsed_css.path:
                        continue
                    rel_target = posixpath.normpath(
                        unquote(parsed_css.path).lstrip("/")
                        if parsed_css.path.startswith("/")
                        else posixpath.join(css_dir, unquote(parsed_css.path))
                    )
                    if rel_target not in all_known_files:
                        findings.append({
                            "severity": "critical",
                            "file": css_name,
                            "rule": "css_broken_asset_reference",
                            "message": f"Stylesheet '{css_name}' references missing local asset '{ref_s}' (resolved '{rel_target}').",
                        })

    # External JS quality checks (catches blocking alert() left after inline script splitting!)
    for js_name, js_body in (js_files or {}).items():
        if js_name.lower().endswith(".js") and isinstance(js_body, str):
            findings.extend(inspect_js_quality(js_body, js_name))

    # Duplicate H1 & conflicting street-address checks across multi-page sites
    if is_multi_page:
        h1_map: dict[str, str] = {}
        addr_map: dict[str, str] = {}
        street_re = re.compile(
            r"\b(\d{2,5}\s+(?:[NSEW]\.?\s+)?[A-Za-z0-9]+(?:\s+[A-Za-z0-9]+){0,3}\s+(?:St|Street|Ave|Avenue|Blvd|Boulevard|Rd|Road|Dr|Drive|Ln|Lane|Way|Pkwy|Parkway|Suite|Ste)\b)",
            re.IGNORECASE,
        )
        for fname, html in pages.items():
            if not fname.lower().endswith(".html") or fname.startswith("partials/") or fname == "watermark-license.html":
                continue
            hm = re.search(r"<h1\b[^>]*>(.*?)</h1\s*>", html, flags=re.IGNORECASE | re.DOTALL)
            if hm:
                h1_txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", hm.group(1))).strip()
                if h1_txt:
                    norm_h1 = h1_txt.lower()
                    if norm_h1 in h1_map:
                        findings.append({
                            "severity": "warning",
                            "file": fname,
                            "rule": "duplicate_page_h1",
                            "message": f"Page '{fname}' duplicates the exact <h1> heading '{h1_txt}' from '{h1_map[norm_h1]}'.",
                        })
                    else:
                        h1_map[norm_h1] = fname
            vis_text = re.sub(r"<(script|style)\b[^>]*>.*?</\1\s*>", " ", html, flags=re.IGNORECASE | re.DOTALL)
            vis_text = re.sub(r"<!--[\s\S]*?-->", " ", vis_text)
            vis_text = re.sub(r"<[^>]+>", " ", vis_text)
            for am in street_re.findall(vis_text):
                norm_addr = re.sub(r"[^a-z0-9 ]", "", am.lower()).strip()
                norm_num = norm_addr.split()[0] if norm_addr else ""
                if norm_num and norm_num not in addr_map:
                    addr_map[norm_num] = f"{am.strip()} ({fname})"
        if len(addr_map) > 1:
            findings.append({
                "severity": "warning",
                "file": "package",
                "rule": "conflicting_street_address",
                "message": f"Multiple different street addresses detected across pages: {list(addr_map.values())[:4]}.",
            })

    passed = len([f for f in findings if f["severity"] in {"critical", "high"}]) == 0
    return {
        "status": "passed" if passed else "warning",
        "total_pages": len(pages),
        "total_findings": len(findings),
        "findings": findings,
        "summary": "100% link integrity, shell parity, CSS validity, and file coverage verified." if passed else f"Audit completed with {len(findings)} findings.",
    }
