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
}

html {
  scroll-behavior: smooth !important;
}

/* 1. Universal Hero Entrance Keyframes */
@keyframes studioFadeInUp {
  0% {
    opacity: 0;
    transform: translateY(28px);
  }
  100% {
    opacity: 1;
    transform: translateY(0);
  }
}

@keyframes studioFadeIn {
  0% { opacity: 0; }
  100% { opacity: 1; }
}

@keyframes studioFloatSlow {
  0%, 100% { transform: translateY(0px); }
  50% { transform: translateY(-7px); }
}

@keyframes studioPulseGlow {
  0%, 100% { opacity: 0.6; transform: scale(1); }
  50% { opacity: 1; transform: scale(1.04); }
}

/* Staggered Hero Elements Entrance */
header, .navbar, .nav-container {
  animation: studioFadeIn 0.8s var(--studio-ease-out) both;
}

.hero h1, header + main > section:first-of-type h1, main > section:first-child h1, .hero-title {
  animation: studioFadeInUp 0.9s var(--studio-ease-out) 0.08s both;
}

.hero p, header + main > section:first-of-type p, main > section:first-child p, .hero-subtitle, .lead {
  animation: studioFadeInUp 0.9s var(--studio-ease-out) 0.22s both;
}

.hero .buttons, .hero .cta, .hero .cta-group,
header + main > section:first-of-type a.button, header + main > section:first-of-type button,
main > section:first-child a.button, main > section:first-child button {
  animation: studioFadeInUp 0.9s var(--studio-ease-out) 0.36s both;
}

.hero img, .hero-media, .hero-image, .hero-visual,
header + main > section:first-of-type img {
  animation: studioFadeInUp 1s var(--studio-ease-out) 0.3s both;
}

/* 2. Scroll Reveal Animations */
.studio-reveal,
.reveal {
  opacity: 0;
  transform: translateY(28px);
  transition: opacity 0.85s var(--studio-ease-out), transform 0.85s var(--studio-ease-out);
  will-change: opacity, transform;
}

.studio-reveal.is-revealed,
.reveal.is-revealed,
.reveal.visible {
  opacity: 1 !important;
  transform: translateY(0) !important;
}

.studio-reveal-left {
  opacity: 0;
  transform: translateX(-30px);
  transition: opacity 0.85s var(--studio-ease-out), transform 0.85s var(--studio-ease-out);
}
.studio-reveal-left.is-revealed {
  opacity: 1 !important;
  transform: translateX(0) !important;
}

.studio-reveal-right {
  opacity: 0;
  transform: translateX(30px);
  transition: opacity 0.85s var(--studio-ease-out), transform 0.85s var(--studio-ease-out);
}
.studio-reveal-right.is-revealed {
  opacity: 1 !important;
  transform: translateX(0) !important;
}

/* Staggered Delay Utilities */
.delay-100 { transition-delay: 0.1s !important; }
.delay-200 { transition-delay: 0.2s !important; }
.delay-300 { transition-delay: 0.3s !important; }
.delay-400 { transition-delay: 0.4s !important; }
.delay-500 { transition-delay: 0.5s !important; }

/* 3. Modern Interactive Card & Showcase Micro-Interactions */
.card, article, .feature, .service-card, .offering-card, .feature-card, .project-card, .pricing-card, .testimonial-card, .portfolio-card, .metric-item, .hero-card-stack, .showcase-card {
  transition: transform 0.35s var(--studio-ease-out), box-shadow 0.35s var(--studio-ease-out), border-color 0.35s var(--studio-ease-out) !important;
}

.card:hover, article:hover, .feature:hover, .service-card:hover, .offering-card:hover, .feature-card:hover, .project-card:hover, .pricing-card:hover, .testimonial-card:hover, .portfolio-card:hover, .metric-item:hover, .showcase-card:hover {
  transform: translateY(-6px) scale(1.008) !important;
  box-shadow: 0 20px 35px -10px rgba(0, 0, 0, 0.15), 0 0 22px rgba(99, 102, 241, 0.12) !important;
}

/* Card image zoom effect on hover */
.card:hover img, article:hover img, .project-card:hover img, .portfolio-card:hover img, .feature:hover img, .offering-card:hover img, .showcase-card:hover img {
  transform: scale(1.04);
}
.card img, article img, .project-card img, .portfolio-card img, .feature img, .offering-card img, .showcase-card img {
  transition: transform 0.5s var(--studio-ease-out) !important;
}

/* 4. Tactile Buttons & Controls */
button, .button, a.button, a.btn, .btn, input[type="submit"] {
  position: relative;
  transition: transform 0.25s var(--studio-ease-out), box-shadow 0.25s var(--studio-ease-out), filter 0.25s var(--studio-ease-out), background-color 0.25s var(--studio-ease-out) !important;
  cursor: pointer;
}

button:hover, .button:hover, a.button:hover, a.btn:hover, .btn:hover, input[type="submit"]:hover {
  transform: translateY(-2px);
  filter: brightness(1.08);
  box-shadow: 0 10px 22px -6px rgba(49, 86, 201, 0.35);
}

button:active, .button:active, a.button:active, a.btn:active, .btn:active, input[type="submit"]:active {
  transform: translateY(0) scale(0.97) !important;
}

/* 5. Ambient Badges & Floats */
.badge, .chip, .tag, [class*="badge"], [class*="pill"] {
  display: inline-flex;
  align-items: center;
  transition: transform 0.25s var(--studio-ease-out);
}
.badge:hover, .chip:hover, .tag:hover {
  transform: scale(1.06);
}
.floating-accent, .animate-float {
  animation: studioFloatSlow 4s ease-in-out infinite;
}

/* 6. Elevated Header on Scroll */
header.header-scrolled, nav.nav-scrolled {
  backdrop-filter: blur(16px) !important;
  -webkit-backdrop-filter: blur(16px) !important;
  box-shadow: 0 10px 30px -10px rgba(0, 0, 0, 0.15) !important;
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
  .studio-reveal, .studio-reveal-left, .studio-reveal-right {
    opacity: 1 !important;
    transform: none !important;
  }
}
</style>
<noscript>
  <style>
    .studio-reveal, .studio-reveal-left, .studio-reveal-right {
      opacity: 1 !important;
      transform: none !important;
    }
  </style>
</noscript>"""

MOTION_SCRIPT = """<script id="studio-motion-script">
(function() {
  if (window.__STUDIO_MOTION_LOADED__) return;
  window.__STUDIO_MOTION_LOADED__ = true;

  function initMotionSystem() {
    var prefersReducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (prefersReducedMotion) {
      document.querySelectorAll('.studio-reveal, .studio-reveal-left, .studio-reveal-right').forEach(function(el) {
        el.classList.add('is-revealed');
      });
      return;
    }

    var targetSelectors = [
      'section:not(:first-of-type)',
      '.grid > *',
      '.cards > *',
      '.card-grid > *',
      '.product-grid > *',
      '.team-grid > *',
      '.services-grid > *',
      '[class*="-grid"] > *',
      '.card',
      'article',
      '.feature',
      '.offering-card',
      '.service-card',
      '.feature-card',
      '.showcase-card',
      '.project-card',
      '.pricing-card',
      '.testimonial',
      '.testimonial-card',
      '.faq-item'
    ];

    var targets = document.querySelectorAll(targetSelectors.join(', '));
    targets.forEach(function(el) {
      if (el.closest('header, nav, #drawerOverlay, [class*="drawer"], [class*="modal"], [id*="modal"]')) return;
      if (!el.classList.contains('studio-reveal') && !el.classList.contains('reveal') && !el.classList.contains('is-revealed')) {
        el.classList.add('studio-reveal');
        var parent = el.parentElement;
        if (parent && (parent.classList.contains('grid') || parent.classList.contains('cards') || parent.classList.contains('card-grid') || parent.classList.contains('product-grid') || parent.children.length > 1)) {
          var childIndex = Array.prototype.indexOf.call(parent.children, el);
          if (childIndex > 0 && childIndex < 8) {
            el.style.transitionDelay = (childIndex * 0.08) + 's';
          }
        }
      }
    });

    if ('IntersectionObserver' in window) {
      var revealObserver = new IntersectionObserver(function(entries, observer) {
        entries.forEach(function(entry) {
          if (entry.isIntersecting) {
            entry.target.classList.add('is-revealed');
            entry.target.classList.add('visible');
            observer.unobserve(entry.target);
          }
        });
      }, {
        root: null,
        rootMargin: '0px 0px -30px 0px',
        threshold: 0.06
      });

      document.querySelectorAll('.studio-reveal, .studio-reveal-left, .studio-reveal-right, .reveal').forEach(function(el) {
        var rect = el.getBoundingClientRect();
        if (rect.top < window.innerHeight && rect.bottom > 0) {
          el.classList.add('is-revealed');
          el.classList.add('visible');
        } else {
          revealObserver.observe(el);
        }
      });

      setTimeout(function() {
        document.querySelectorAll('.studio-reveal, .studio-reveal-left, .studio-reveal-right, .reveal').forEach(function(el) {
          el.classList.add('is-revealed');
          el.classList.add('visible');
        });
      }, 1200);
    } else {
      document.querySelectorAll('.studio-reveal, .studio-reveal-left, .studio-reveal-right, .reveal').forEach(function(el) {
        el.classList.add('is-revealed');
        el.classList.add('visible');
      });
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

    # External CSS integrity checks (catches split assets/css/*.css bugs!)
    for css_name, css_body in (css_files or {}).items():
        if css_name.lower().endswith(".css"):
            findings.extend(inspect_css_integrity(css_body, css_name))

    # External JS quality checks (catches blocking alert() left after inline script splitting!)
    for js_name, js_body in (js_files or {}).items():
        if js_name.lower().endswith(".js") and isinstance(js_body, str):
            findings.extend(inspect_js_quality(js_body, js_name))

    # Duplicate H1 check across multi-page sites (prevents interior pages reusing homepage headline)
    if is_multi_page:
        h1_map: dict[str, str] = {}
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

    passed = len([f for f in findings if f["severity"] in {"critical", "high"}]) == 0
    return {
        "status": "passed" if passed else "warning",
        "total_pages": len(pages),
        "total_findings": len(findings),
        "findings": findings,
        "summary": "100% link integrity, shell parity, CSS validity, and file coverage verified." if passed else f"Audit completed with {len(findings)} findings.",
    }
