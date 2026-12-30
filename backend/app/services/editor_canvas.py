"""Canvas protocol: source IDs, parent-only messages, reversible highlights."""

INSPECTOR_JS = r"""
(function () {
  if (window.__studioInspector) return;
  window.__studioInspector = true;
  var enabled = false, selected = null, overlay = null, hoverOverlay = null, dropLine = null, activeBp = '';
  var actionBar = null, colorPopover = null, activeColorRole = '', sizeHud = null, resizing = null, draggingReorder = null, draggingMove = null, pendingDrag = null, suppressClickUntil = 0;
  function getActiveBp() {
    if (activeBp === 'base' || activeBp === 'tablet' || activeBp === 'mobile') return activeBp;
    var vw = window.innerWidth || document.documentElement.clientWidth || 1280;
    return vw <= 768 ? 'mobile' : (vw <= 1024 ? 'tablet' : 'base');
  }
  var FONT_SPECS = {
    'Inter': 'Inter:wght@300;400;500;600;700;800',
    'Plus Jakarta Sans': 'Plus+Jakarta+Sans:wght@400;500;600;700;800',
    'Poppins': 'Poppins:wght@300;400;500;600;700;800',
    'DM Sans': 'DM+Sans:wght@400;500;700',
    'Outfit': 'Outfit:wght@400;500;600;700;800',
    'Space Grotesk': 'Space+Grotesk:wght@400;500;600;700',
    'Playfair Display': 'Playfair+Display:wght@400;500;600;700;800',
    'Merriweather': 'Merriweather:wght@400;700',
    'Lora': 'Lora:wght@400;500;600;700',
    'Montserrat': 'Montserrat:wght@400;500;600;700;800',
    'Raleway': 'Raleway:wght@400;500;600;700',
    'JetBrains Mono': 'JetBrains+Mono:wght@400;500;600;700',
    'Fira Code': 'Fira+Code:wght@400;500;600;700'
  };
  function toHex(rgb) {
    if (!rgb || rgb === 'transparent' || rgb === 'rgba(0, 0, 0, 0)') return '';
    if (/^#[0-9a-f]{6}$/i.test(rgb.trim())) return rgb.trim().toLowerCase();
    var m = rgb.match(/rgba?\(\s*(\d+),\s*(\d+),\s*(\d+)/i);
    if (!m) return '';
    return '#' + [m[1], m[2], m[3]].map(function(x) {
      var h = Math.max(0, Math.min(255, parseInt(x, 10) || 0)).toString(16);
      return h.length === 1 ? '0' + h : h;
    }).join('');
  }
  function detectSectionId(el) {
    if (!el || !el.closest) return '';
    if (el.closest('header, nav, .ss-header, #navbar, .navbar')) return 'navbar';
    if (el.closest('footer, .ss-footer, #footer, .footer')) return 'footer';
    var sec = el.closest('[data-section], section[id], main > section, section');
    if (!sec) return '';
    var attrSec = sec.getAttribute('data-section') || sec.id || '';
    if (attrSec) return attrSec.toLowerCase();
    var cls = (typeof sec.className === 'string' ? sec.className : '').toLowerCase();
    if (cls.indexOf('hero') !== -1 || cls.indexOf('banner') !== -1) return 'hero';
    if (cls.indexOf('about') !== -1 || cls.indexOf('story') !== -1) return 'about';
    if (cls.indexOf('feature') !== -1) return 'features';
    if (cls.indexOf('service') !== -1) return 'services';
    if (cls.indexOf('pricing') !== -1 || cls.indexOf('plan') !== -1) return 'pricing';
    if (cls.indexOf('contact') !== -1) return 'contact';
    return '';
  }
  function detectFieldHint(el, sectionId) {
    var tag = (el.tagName || '').toLowerCase();
    var cls = (typeof el.className === 'string' ? el.className : '').toLowerCase();
    if (tag === 'img') return 'image';
    if (sectionId === 'navbar' && (cls.indexOf('brand') !== -1 || cls.indexOf('logo') !== -1)) return 'brandName';
    if (sectionId === 'footer' && (cls.indexOf('copyright') !== -1 || tag === 'small')) return 'copyright';
    if (sectionId === 'footer' && (cls.indexOf('tagline') !== -1 || cls.indexOf('copy') !== -1)) return 'tagline';
    if (tag === 'h1' || cls.indexOf('hero-title') !== -1) return 'headline';
    if (tag === 'h2' || tag === 'h3' || cls.indexOf('section-title') !== -1) return 'title';
    if (cls.indexOf('badge') !== -1 || cls.indexOf('pill') !== -1 || cls.indexOf('eyebrow') !== -1) return 'badgeText';
    if (tag === 'button' || cls.indexOf('btn-primary') !== -1 || cls.indexOf('cta') !== -1) return 'primaryCta';
    if (tag === 'p' || cls.indexOf('subtitle') !== -1 || cls.indexOf('lead') !== -1) return 'subtitle';
    return '';
  }
  function elementSiblings(el) {
    if (!el || !el.parentElement) return [];
    return Array.from(el.parentElement.children).filter(function(c) {
      return c.nodeType === 1 && !c.dataset.studioOverlay && !/^(SCRIPT|STYLE)$/i.test(c.tagName);
    });
  }
  function reorderTarget(el) {
    var cur = el;
    while (cur && cur.parentElement && cur.tagName && !/^(BODY|HTML|MAIN)$/i.test(cur.tagName)) {
      var sibs = elementSiblings(cur).filter(function(s) { return s.dataset && s.dataset.studioId; });
      if (sibs.length >= 2) return { node: cur, sibs: sibs };
      cur = cur.parentElement;
    }
    return { node: el, sibs: [] };
  }
  function detectRowLayout(sibs) {
    if (!sibs || sibs.length < 2) return false;
    var r0 = sibs[0].getBoundingClientRect();
    for (var i = 1; i < sibs.length; i++) {
      var r1 = sibs[i].getBoundingClientRect();
      var dx = Math.abs((r1.left + r1.width / 2) - (r0.left + r0.width / 2));
      var dy = Math.abs((r1.top + r1.height / 2) - (r0.top + r0.height / 2));
      if (dx > dy * 1.15) return true;
    }
    return false;
  }
  function primaryFontName(ff) {
    return String(ff || '').split(',')[0].replace(/['"]/g, '').trim();
  }
  function send(type, element) {
    if (!element) return;
    var style = getComputedStyle(element);
    var pStyle = element.parentElement ? getComputedStyle(element.parentElement) : null;
    var secId = detectSectionId(element);
    var rt = reorderTarget(element);
    var sibs = rt.sibs;
    var sibIdx = sibs.indexOf(rt.node);
    parent.postMessage({
      type: type,
      node_id: element.dataset.studioId,
      file: element.dataset.studioFile,
      tag: element.tagName.toLowerCase(),
      textEditable: element.dataset.studioDynamic !== '1',
      text: element.textContent || '',
      href: element.getAttribute('href'),
      src: element.getAttribute('src'),
      alt: element.getAttribute('alt'),
      color: style.color,
      color_hex: toHex(style.color),
      background: style.backgroundColor,
      bg_hex: toHex(style.backgroundColor),
      section_id: secId,
      field_hint: detectFieldHint(element, secId),
      canMoveUp: sibIdx > 0,
      canMoveDown: sibIdx >= 0 && sibIdx < sibs.length - 1,
      parentDisplay: pStyle ? pStyle.display : '',
      styles: {
        fontFamily: primaryFontName(style.fontFamily),
        fontSize: style.fontSize,
        fontWeight: style.fontWeight,
        lineHeight: style.lineHeight === 'normal' ? '' : style.lineHeight,
        letterSpacing: style.letterSpacing === 'normal' ? '0px' : style.letterSpacing,
        textAlign: style.textAlign,
        display: style.display,
        flexDirection: style.flexDirection,
        justifyContent: style.justifyContent,
        alignItems: style.alignItems,
        gap: style.gap === 'normal' ? '0px' : style.gap,
        position: style.position || 'static',
        left: style.left === 'auto' ? '0px' : style.left,
        top: style.top === 'auto' ? '0px' : style.top,
        color: toHex(style.color) || '',
        backgroundColor: (style.backgroundColor === 'transparent' || style.backgroundColor === 'rgba(0, 0, 0, 0)') ? '' : toHex(style.backgroundColor),
        borderColor: (style.borderColor === 'transparent' || style.borderColor === 'rgba(0, 0, 0, 0)') ? '' : toHex(style.borderColor),
        width: Math.round(element.getBoundingClientRect().width) + 'px',
        height: Math.round(element.getBoundingClientRect().height) + 'px',
        padding: style.padding,
        margin: style.margin
      }
    }, '*');
  }
  function makeHandle(cursor, cssPos) {
    var h = document.createElement('div');
    h.dataset.studioOverlay = 'true';
    h.style.cssText = 'position:absolute;width:10px;height:10px;background:#ffffff;border:2px solid #6366f1;border-radius:3px;pointer-events:auto;cursor:' + cursor + ';' + cssPos;
    return h;
  }
  function isInlineTextNode(el) {
    if (!el || !el.tagName) return false;
    if (el.dataset && el.dataset.studioDynamic === '1') return false;
    var tag = el.tagName.toUpperCase();
    if (/^(H[1-6]|P|SPAN|A|BUTTON|LABEL|STRONG|EM|LI|BLOCKQUOTE)$/.test(tag)) return true;
    if (tag === 'DIV') {
      var hasBlockChild = !!el.querySelector('section,div,p,h1,h2,h3,h4,h5,h6,ul,ol,table,img,form,label,input,select,textarea,button,nav,header,footer');
      if (!hasBlockChild && (el.textContent || '').trim().length > 0) return true;
    }
    return false;
  }
  function startInlineEdit(el) {
    if (!el || !isInlineTextNode(el) || el.getAttribute('contenteditable') === 'true') return;
    var initialText = el.textContent || '';
    el.setAttribute('data-studio-editing', 'true');
    el.contentEditable = 'true';
    el.focus();
    function onInput() {
      highlight(el);
      parent.postMessage({
        type: 'STUDIO_NODE_LIVE_TEXT',
        node_id: el.dataset.studioId,
        file: el.dataset.studioFile,
        text: el.textContent || ''
      }, '*');
    }
    function onKeyDown(ev) {
      if (ev.key === 'Escape' || (ev.key === 'Enter' && (ev.ctrlKey || ev.metaKey))) {
        ev.preventDefault();
        el.blur();
      }
    }
    el.addEventListener('input', onInput);
    el.addEventListener('keydown', onKeyDown);
    el.addEventListener('blur', function commit() {
      el.removeEventListener('input', onInput);
      el.removeEventListener('keydown', onKeyDown);
      el.removeAttribute('contenteditable');
      el.removeAttribute('data-studio-editing');
      if (el.__studioDeleting) {
        delete el.__studioDeleting;
        return;
      }
      highlight(el);
      if ((el.textContent || '') !== initialText) {
        send('STUDIO_NODE_INLINE_EDIT', el);
      }
    }, { once: true });
  }
  function isTypingInField(targetEl) {
    var ae = document.activeElement;
    var check = targetEl || ae;
    if (check && (/^(INPUT|TEXTAREA|SELECT)$/i.test(check.tagName) || check.isContentEditable || (check.closest && check.closest('[data-studio-editing="true"],[contenteditable="true"]')))) {
      return true;
    }
    if (ae && (/^(INPUT|TEXTAREA|SELECT)$/i.test(ae.tagName) || ae.isContentEditable || (ae.closest && ae.closest('[data-studio-editing="true"],[contenteditable="true"]')))) {
      return true;
    }
    return false;
  }
  function deleteElement(el) {
    if (!el || !el.dataset || !el.dataset.studioId) return;
    if (/^(HTML|HEAD|BODY)$/i.test(el.tagName || '')) return;
    pendingDrag = null;
    draggingMove = null;
    draggingReorder = null;
    resizing = null;
    el.__studioDeleting = true;
    el.removeAttribute('contenteditable');
    el.removeAttribute('data-studio-editing');
    var payload = {
      type: 'STUDIO_NODE_DELETE_REQUEST',
      node_id: el.dataset.studioId,
      file: el.dataset.studioFile,
      tag: (el.tagName || '').toLowerCase(),
      section_id: detectSectionId(el)
    };
    selected = null;
    if (overlay) overlay.style.display = 'none';
    if (hoverOverlay) hoverOverlay.style.display = 'none';
    if (sizeHud) sizeHud.style.display = 'none';
    if (dropLine) dropLine.style.display = 'none';
    el.style.setProperty('display', 'none', 'important');
    parent.postMessage(payload, '*');
  }
  var COLOR_PRESETS = ['#ffffff','#f8fafc','#94a3b8','#1e293b','#000000','#ef4444','#f97316','#eab308','#10b981','#06b6d4','#3b82f6','#6366f1','#8b5cf6','#ec4899'];
  function ensureOverlayStyles() {
    if (document.getElementById('studio-overlay-reset')) return;
    var st = document.createElement('style');
    st.id = 'studio-overlay-reset';
    st.setAttribute('data-studio-overlay', 'true');
    st.textContent =
      '[data-studio-overlay],[data-studio-overlay] *{box-sizing:border-box!important;letter-spacing:normal!important;text-transform:none!important;transform:none!important;box-shadow:none;min-height:0!important;min-width:0!important;}'
      + '[data-studio-overlay] button{display:inline-flex!important;align-items:center!important;justify-content:center!important;width:auto!important;height:auto!important;min-height:24px!important;padding:3px 6px!important;margin:0!important;border-radius:4px!important;font:600 11px/1.1 system-ui,sans-serif!important;box-shadow:none!important;background-image:none!important;}'
      + '[data-studio-overlay] input[type="color"]{width:28px!important;height:26px!important;padding:0!important;margin:0!important;border:1px solid rgba(255,255,255,.35)!important;border-radius:5px!important;background:transparent!important;cursor:pointer!important;}'
      + '[data-studio-overlay] input[type="text"]{width:100%!important;height:26px!important;padding:2px 7px!important;margin:0!important;border:1px solid rgba(148,163,184,.45)!important;border-radius:5px!important;background:#1e293b!important;color:#f8fafc!important;font:500 11px/1.2 ui-monospace,monospace!important;}'
      + ':where(select option,select optgroup):not([data-ss-shell] *):not([data-studio-overlay] *){background-color:#ffffff;color:#0f172a;}';
    (document.head || document.documentElement).appendChild(st);
  }
  if (document.head || document.documentElement) { ensureOverlayStyles(); }
  function closeColorPopover() {
    activeColorRole = '';
    if (colorPopover) colorPopover.style.display = 'none';
  }
  function ensureOverlays() {
    ensureOverlayStyles();
    if (!overlay) {
      overlay = document.createElement('div');
      overlay.dataset.studioOverlay = 'true';
      overlay.style.cssText = 'position:fixed;pointer-events:none;z-index:2147483647;box-sizing:border-box;border-radius:4px;border:2px solid #6366f1;display:none;';
      actionBar = document.createElement('div');
      actionBar.dataset.studioOverlay = 'true';
      actionBar.style.cssText = 'position:absolute;top:-40px;left:0;display:flex;flex-wrap:wrap;align-items:center;gap:4px;background:#4f46e5;color:#fff;font:600 11px/1 system-ui,sans-serif;padding:4px 7px;border-radius:7px;box-shadow:0 4px 14px rgba(0,0,0,0.32);pointer-events:auto;white-space:nowrap;user-select:none;touch-action:none;';
      actionBar.innerHTML = '<span data-act="drag" title="Drag anywhere to move position" style="cursor:grab;padding:3px 6px;border-radius:4px;background:rgba(255,255,255,.16);user-select:none;touch-action:none;">✥ Drag</span><span data-act="swap" title="Drag to swap order with siblings" style="cursor:ns-resize;padding:3px 5px;border-radius:4px;background:rgba(255,255,255,.12);user-select:none;touch-action:none;">⇅ Swap</span><button type="button" data-act="parent" title="Select parent card / section" style="background:rgba(255,255,255,.14);color:#fff;border:none;border-radius:4px;padding:3px 5px;cursor:pointer;">↖</button><span data-act="label" style="opacity:.85;"></span><button type="button" data-act="pick-color" title="Change text color of selected element" style="gap:4px;background:rgba(255,255,255,.18);color:#fff;border:none;cursor:pointer;"><span>A</span><span data-act="color-dot" style="width:10px;height:10px;border-radius:50%;border:1px solid #fff;background:#ffffff;display:inline-block;"></span></button><button type="button" data-act="pick-bg" title="Change background / box fill color" style="gap:4px;background:rgba(255,255,255,.18);color:#fff;border:none;cursor:pointer;"><span>Fill</span><span data-act="bg-dot" style="width:10px;height:10px;border-radius:2px;border:1px solid #fff;background:transparent;display:inline-block;"></span></button><button type="button" data-act="pick-border" title="Change border color" style="gap:4px;background:rgba(255,255,255,.18);color:#fff;border:none;cursor:pointer;"><span>Border</span><span data-act="border-dot" style="width:10px;height:10px;border-radius:2px;border:1px solid #fff;background:transparent;display:inline-block;"></span></button><button type="button" data-act="font-down" title="Decrease Font Size" style="background:rgba(255,255,255,.16);color:#fff;border:none;cursor:pointer;">A-</button><button type="button" data-act="font-up" title="Increase Font Size" style="background:rgba(255,255,255,.16);color:#fff;border:none;cursor:pointer;">A+</button><button type="button" data-act="up" title="Move Up" style="background:rgba(255,255,255,.16);color:#fff;border:none;cursor:pointer;">↑</button><button type="button" data-act="down" title="Move Down" style="background:rgba(255,255,255,.16);color:#fff;border:none;cursor:pointer;">↓</button><button type="button" data-act="delete" title="Delete selected element (Del)" style="background:rgba(244,63,94,.28);color:#ffe4e6;border:none;cursor:pointer;font-weight:700;">🗑</button>';
      overlay.appendChild(actionBar);
      colorPopover = document.createElement('div');
      colorPopover.dataset.studioOverlay = 'true';
      colorPopover.style.cssText = 'position:absolute;display:none;width:228px;background:#0f172a;color:#f8fafc;border:1px solid rgba(148,163,184,0.42);border-radius:10px;padding:9px;box-shadow:0 12px 32px rgba(0,0,0,0.48)!important;pointer-events:auto;z-index:2147483647;font:500 11px/1.3 system-ui,sans-serif;';
      var swatchesHtml = COLOR_PRESETS.map(function(c) {
        return '<button type="button" data-swatch="' + c + '" title="' + c + '" style="width:24px!important;height:22px!important;padding:0!important;border:1px solid rgba(255,255,255,.28)!important;border-radius:5px!important;background:' + c + '!important;cursor:pointer;"></button>';
      }).join('');
      colorPopover.innerHTML =
        '<div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:7px;padding-bottom:5px;border-bottom:1px solid rgba(148,163,184,0.22);">'
        + '<span data-act="pop-title" style="font-weight:700;font-size:11px;color:#f8fafc;">Color</span>'
        + '<div style="display:flex;align-items:center;gap:4px;">'
        + '<button type="button" data-act="pop-transparent" style="background:rgba(255,255,255,.1)!important;color:#cbd5e1!important;border:1px solid rgba(148,163,184,.3)!important;font-size:10px!important;cursor:pointer;">Clear</button>'
        + '<button type="button" data-act="pop-reset" style="background:rgba(255,255,255,.1)!important;color:#cbd5e1!important;border:1px solid rgba(148,163,184,.3)!important;font-size:10px!important;cursor:pointer;">Auto</button>'
        + '<button type="button" data-act="pop-close" title="Close" style="background:transparent!important;color:#94a3b8!important;border:none!important;font-size:12px!important;cursor:pointer;">✕</button>'
        + '</div></div>'
        + '<div style="display:grid;grid-template-columns:repeat(7,1fr);gap:4px;margin-bottom:8px;">' + swatchesHtml + '</div>'
        + '<div style="display:flex;align-items:center;gap:6px;">'
        + '<input type="color" data-act="pop-native" title="Open full color picker" />'
        + '<input type="text" data-act="pop-hex" placeholder="#000000" aria-label="Hex color" />'
        + '</div>';
      overlay.appendChild(colorPopover);
      sizeHud = document.createElement('div');
      sizeHud.dataset.studioOverlay = 'true';
      sizeHud.style.cssText = 'position:absolute;bottom:-22px;right:0;display:none;background:#0f172a;color:#f8fafc;font:600 10px/1 monospace;padding:3px 6px;border-radius:4px;pointer-events:none;';
      overlay.appendChild(sizeHud);

      var hE = makeHandle('ew-resize', 'right:-6px;top:50%;transform:translateY(-50%);');
      hE.dataset.resize = 'x';
      var hW = makeHandle('ew-resize', 'left:-6px;top:50%;transform:translateY(-50%);');
      hW.dataset.resize = 'xw';
      var hN = makeHandle('ns-resize', 'top:-6px;left:50%;transform:translateX(-50%);');
      hN.dataset.resize = 'yn';
      var hS = makeHandle('ns-resize', 'bottom:-6px;left:50%;transform:translateX(-50%);');
      hS.dataset.resize = 'y';
      var hNW = makeHandle('nwse-resize', 'left:-6px;top:-6px;');
      hNW.dataset.resize = 'scale-nw';
      var hNE = makeHandle('nesw-resize', 'right:-6px;top:-6px;');
      hNE.dataset.resize = 'scale-ne';
      var hSW = makeHandle('nesw-resize', 'left:-6px;bottom:-6px;');
      hSW.dataset.resize = 'scale-sw';
      var hSE = makeHandle('nwse-resize', 'right:-6px;bottom:-6px;');
      hSE.dataset.resize = 'scale-se';
      [hE, hW, hN, hS, hNW, hNE, hSW, hSE].forEach(function(handle) {
        overlay.appendChild(handle);
        handle.addEventListener('pointerdown', function(ev) {
          if (!selected) return;
          ev.preventDefault(); ev.stopPropagation();
          if (handle.setPointerCapture && ev.pointerId != null) {
            try { handle.setPointerCapture(ev.pointerId); } catch (_) {}
          }
          var r = selected.getBoundingClientRect();
          var cs = getComputedStyle(selected);
          var fs = parseFloat(cs.fontSize) || 16;
          var prevTrans = selected.style.getPropertyValue('transition');
          selected.style.setProperty('transition', 'none', 'important');
          resizing = {
            handleEl: handle,
            pointerId: ev.pointerId,
            mode: handle.dataset.resize,
            startX: ev.clientX,
            startY: ev.clientY,
            startW: r.width,
            startH: r.height,
            startFs: fs,
            isText: isInlineTextNode(selected),
            prevTransition: prevTrans,
            lastW: null,
            lastH: null,
            lastFs: null
          };
          if (sizeHud) {
            sizeHud.style.display = 'block';
            sizeHud.textContent = (resizing.mode.indexOf('scale') === 0 && resizing.isText)
              ? Math.round(fs) + 'px font'
              : Math.round(r.width) + ' × ' + Math.round(r.height) + 'px';
          }
        }, true);
      });

      actionBar.addEventListener('pointerdown', function(ev) {
        if (ev.target && ev.target.closest && ev.target.closest('button[data-act="delete"], button[data-act="parent"], button[data-act="pick-color"], button[data-act="pick-bg"], button[data-act="pick-border"]')) {
          ev.preventDefault();
        }
      }, true);

      function roleMeta(role) {
        if (role === 'backgroundColor') return { prop: 'backgroundColor', dot: 'bg-dot', title: 'Fill / Box Color', fallback: '#1e293b' };
        if (role === 'borderColor') return { prop: 'borderColor', dot: 'border-dot', title: 'Border Color', fallback: '#6366f1' };
        return { prop: 'color', dot: 'color-dot', title: 'Text Color', fallback: '#ffffff' };
      }
      function readRoleColor(el, role) {
        if (!el) return '';
        var bp = getActiveBp();
        var rKey = (el.dataset && el.dataset.studioId ? el.dataset.studioId : '') + '@' + bp;
        var liveVal = (LIVE_RULES[rKey] && LIVE_RULES[rKey].styles && LIVE_RULES[rKey].styles[role]) || '';
        if (liveVal) return liveVal;
        var ecs = getComputedStyle(el);
        if (role === 'backgroundColor') {
          return (ecs.backgroundColor === 'transparent' || ecs.backgroundColor === 'rgba(0, 0, 0, 0)') ? '' : toHex(ecs.backgroundColor);
        }
        if (role === 'borderColor') {
          return (ecs.borderColor === 'transparent' || ecs.borderColor === 'rgba(0, 0, 0, 0)') ? '' : toHex(ecs.borderColor);
        }
        return toHex(ecs.color) || '#ffffff';
      }
      function applyQuickColor(propKey, val, commit) {
        if (!selected || !selected.dataset.studioId) return;
        var meta = roleMeta(propKey);
        var bp = getActiveBp();
        var rKey = selected.dataset.studioId + '@' + bp;
        var entry = LIVE_RULES[rKey] || { node_id: selected.dataset.studioId, bp: bp, styles: {} };
        if (val) entry.styles[propKey] = val;
        else delete entry.styles[propKey];
        LIVE_RULES[rKey] = entry;
        renderLiveNodeStyles();
        var dot = actionBar.querySelector('[data-act="' + meta.dot + '"]');
        if (dot) dot.style.background = val || (propKey === 'color' ? (readRoleColor(selected, 'color') || '#ffffff') : 'transparent');
        if (commit) {
          var patch = {};
          patch[propKey] = val;
          parent.postMessage({
            type: 'STUDIO_NODE_STYLE_COMMIT',
            node_id: selected.dataset.studioId,
            file: selected.dataset.studioFile,
            section_id: detectSectionId(selected),
            breakpoint: bp,
            styles: patch
          }, '*');
        }
      }
      function openColorPopover(role) {
        if (!selected || !colorPopover) return;
        if (activeColorRole === role && colorPopover.style.display === 'block') {
          closeColorPopover();
          return;
        }
        activeColorRole = role;
        var meta = roleMeta(role);
        var currentVal = readRoleColor(selected, role);
        var titleEl = colorPopover.querySelector('[data-act="pop-title"]');
        var transBtn = colorPopover.querySelector('[data-act="pop-transparent"]');
        var nativeInp = colorPopover.querySelector('input[data-act="pop-native"]');
        var hexInp = colorPopover.querySelector('input[data-act="pop-hex"]');
        if (titleEl) titleEl.textContent = meta.title;
        if (transBtn) transBtn.style.display = (role === 'backgroundColor' || role === 'borderColor') ? 'inline-flex' : 'none';
        if (nativeInp) nativeInp.value = /^#[0-9a-f]{6}$/i.test(currentVal) ? currentVal : meta.fallback;
        if (hexInp) hexInp.value = currentVal || '';
        colorPopover.style.display = 'block';
        var r = selected.getBoundingClientRect();
        var abRect = actionBar.getBoundingClientRect();
        var vw = window.innerWidth || document.documentElement.clientWidth || 393;
        var popW = 228;
        var relLeft = 0;
        if (r.left + popW > vw - 6) relLeft = Math.max(6 - r.left, vw - 6 - popW - r.left);
        if (r.left + relLeft < 6) relLeft = 6 - r.left;
        colorPopover.style.left = Math.round(relLeft) + 'px';
        var barTop = parseFloat(actionBar.style.top) || -(abRect.height + 8);
        var popH = colorPopover.offsetHeight || 136;
        colorPopover.style.top = (barTop < 0 && r.top >= (abRect.height + popH + 14))
          ? (barTop - popH - 6) + 'px'
          : (barTop + abRect.height + 6) + 'px';
        var popRect = colorPopover.getBoundingClientRect();
        if (popRect.top < 6) {
          colorPopover.style.top = (barTop + abRect.height + 6) + 'px';
        }
      }

      if (colorPopover) {
        var popNative = colorPopover.querySelector('input[data-act="pop-native"]');
        var popHex = colorPopover.querySelector('input[data-act="pop-hex"]');
        colorPopover.addEventListener('click', function(ev) {
          ev.stopPropagation();
          var sw = ev.target && ev.target.closest ? ev.target.closest('[data-swatch]') : null;
          if (sw && activeColorRole) {
            var cVal = sw.getAttribute('data-swatch') || '';
            if (popNative && /^#[0-9a-f]{6}$/i.test(cVal)) popNative.value = cVal;
            if (popHex) popHex.value = cVal;
            applyQuickColor(activeColorRole, cVal, true);
            return;
          }
          var actBtn = ev.target && ev.target.closest ? ev.target.closest('[data-act]') : null;
          if (!actBtn) return;
          var pact = actBtn.getAttribute('data-act');
          if (pact === 'pop-close') { closeColorPopover(); return; }
          if (pact === 'pop-transparent' && activeColorRole) {
            if (popHex) popHex.value = 'transparent';
            applyQuickColor(activeColorRole, 'transparent', true);
            return;
          }
          if (pact === 'pop-reset' && activeColorRole) {
            if (popHex) popHex.value = '';
            applyQuickColor(activeColorRole, '', true);
          }
        }, true);
        if (popNative) {
          popNative.addEventListener('input', function() {
            if (!activeColorRole) return;
            if (popHex) popHex.value = popNative.value;
            applyQuickColor(activeColorRole, popNative.value, false);
          });
          popNative.addEventListener('change', function() {
            if (!activeColorRole) return;
            if (popHex) popHex.value = popNative.value;
            applyQuickColor(activeColorRole, popNative.value, true);
          });
        }
        if (popHex) {
          popHex.addEventListener('input', function() {
            if (!activeColorRole) return;
            var hv = popHex.value.trim();
            if (/^#(?:[0-9a-f]{3}|[0-9a-f]{6})$/i.test(hv) || hv === 'transparent') {
              if (popNative && /^#[0-9a-f]{6}$/i.test(hv)) popNative.value = hv;
              applyQuickColor(activeColorRole, hv, false);
            }
          });
          popHex.addEventListener('change', function() {
            if (!activeColorRole) return;
            var hv = popHex.value.trim();
            if (/^#(?:[0-9a-f]{3}|[0-9a-f]{6})$/i.test(hv) || hv === 'transparent' || hv === '') {
              applyQuickColor(activeColorRole, hv, true);
            }
          });
        }
      }

      actionBar.addEventListener('click', function(ev) {
        if (!selected) return;
        var btn = ev.target && ev.target.closest ? ev.target.closest('button[data-act]') : null;
        if (!btn) return;
        ev.preventDefault(); ev.stopPropagation();
        var act = btn.dataset.act;
        if (act === 'pick-color') { openColorPopover('color'); return; }
        if (act === 'pick-bg') { openColorPopover('backgroundColor'); return; }
        if (act === 'pick-border') { openColorPopover('borderColor'); return; }
        if (act === 'delete') {
          closeColorPopover();
          deleteElement(selected);
          return;
        }
        if (act === 'parent') {
          closeColorPopover();
          var p = selected.parentElement && selected.parentElement.closest ? selected.parentElement.closest('[data-studio-id]') : null;
          if (p && !/^(HTML|BODY)$/i.test(p.tagName || '')) {
            selected = p;
            hoverHighlight(null);
            highlight(selected);
            send('STUDIO_NODE_SELECTED', selected);
          }
          return;
        }
        if (act === 'font-down' || act === 'font-up') {
          var curFs = Math.round(parseFloat(getComputedStyle(selected).fontSize) || 16);
          var nextFs = Math.max(10, Math.min(160, curFs + (act === 'font-up' ? 2 : -2))) + 'px';
          var fsPatch = { fontSize: nextFs };
          commitLiveRule(selected, fsPatch);
          highlight(selected);
          parent.postMessage({
            type: 'STUDIO_NODE_STYLE_COMMIT',
            node_id: selected.dataset.studioId,
            file: selected.dataset.studioFile,
            section_id: detectSectionId(selected),
            breakpoint: getActiveBp(),
            styles: fsPatch
          }, '*');
          return;
        }
        var rt = reorderTarget(selected);
        var moveTarget = rt.node || selected;
        parent.postMessage({
          type: 'STUDIO_NODE_REORDER_REQUEST',
          node_id: moveTarget.dataset.studioId,
          file: moveTarget.dataset.studioFile,
          direction: act
        }, '*');
      }, true);

      function beginMoveDrag(el, ev, captureEl, overrideStartX, overrideStartY) {
        if (!el) return;
        if (captureEl && captureEl.setPointerCapture && ev.pointerId != null) {
          try { captureEl.setPointerCapture(ev.pointerId); } catch (_) {}
        }
        var cs = getComputedStyle(el);
        var startPos = cs.position || 'static';
        var startLeft = parseFloat(cs.left);
        var startTop = parseFloat(cs.top);
        if (isNaN(startLeft)) startLeft = 0;
        if (isNaN(startTop)) startTop = 0;
        var prevTrans = el.style.getPropertyValue('transition');
        el.style.setProperty('transition', 'none', 'important');
        draggingMove = {
          node: el,
          captureEl: captureEl || null,
          pointerId: ev.pointerId,
          startX: typeof overrideStartX === 'number' ? overrideStartX : ev.clientX,
          startY: typeof overrideStartY === 'number' ? overrideStartY : ev.clientY,
          startPos: startPos,
          startLeft: startLeft,
          startTop: startTop,
          prevTransition: prevTrans,
          lastLeft: startLeft,
          lastTop: startTop,
          moved: false
        };
        if (actionBar) {
          var dh0 = actionBar.querySelector('[data-act="drag"]');
          if (dh0) dh0.style.cursor = 'grabbing';
        }
        if (sizeHud) {
          sizeHud.style.display = 'block';
          sizeHud.textContent = 'X: ' + Math.round(startLeft) + 'px · Y: ' + Math.round(startTop) + 'px';
        }
      }
      window.__studioBeginMoveDrag = beginMoveDrag;

      var dragHandle = actionBar.querySelector('[data-act="drag"]');
      if (dragHandle) {
        dragHandle.addEventListener('pointerdown', function(ev) {
          if (!selected) return;
          ev.preventDefault(); ev.stopPropagation();
          beginMoveDrag(selected, ev, dragHandle);
        }, true);
      }

      var swapHandle = actionBar.querySelector('[data-act="swap"]');
      if (swapHandle) {
        swapHandle.addEventListener('pointerdown', function(ev) {
          if (!selected) return;
          ev.preventDefault(); ev.stopPropagation();
          var rt = reorderTarget(selected);
          if (!rt.sibs || rt.sibs.length < 2) return;
          if (swapHandle.setPointerCapture && ev.pointerId != null) {
            try { swapHandle.setPointerCapture(ev.pointerId); } catch (_) {}
          }
          draggingReorder = {
            node: rt.node,
            sibs: rt.sibs,
            isRow: detectRowLayout(rt.sibs),
            captureEl: swapHandle,
            pointerId: ev.pointerId,
            target: null,
            position: 'before'
          };
          swapHandle.style.cursor = 'grabbing';
        }, true);
      }

      document.documentElement.appendChild(overlay);
    }
    if (!hoverOverlay) {
      hoverOverlay = document.createElement('div');
      hoverOverlay.dataset.studioOverlay = 'true';
      hoverOverlay.style.cssText = 'position:fixed;pointer-events:none;z-index:2147483646;box-sizing:border-box;border-radius:4px;border:2px dashed #38bdf8;display:none;';
      document.documentElement.appendChild(hoverOverlay);
    }
    if (!dropLine) {
      dropLine = document.createElement('div');
      dropLine.dataset.studioOverlay = 'true';
      dropLine.style.cssText = 'position:fixed;pointer-events:none;z-index:2147483647;background:#f97316;height:3px;border-radius:2px;display:none;box-shadow:0 0 8px rgba(249,115,22,.6);';
      document.documentElement.appendChild(dropLine);
    }
  }
  function placeBox(box, element) {
    if (!box) return;
    if (!element || !document.contains(element)) { box.style.display='none'; return; }
    var r = element.getBoundingClientRect();
    if (!r.width && !r.height) { box.style.display='none'; return; }
    Object.assign(box.style, { display:'block', left:r.left+'px', top:r.top+'px', width:r.width+'px', height:r.height+'px' });
  }
  function highlight(element) {
    ensureOverlays();
    placeBox(overlay, element);
    if (element && actionBar) {
      var lbl = actionBar.querySelector('[data-act="label"]');
      if (lbl) lbl.textContent = '<' + element.tagName.toLowerCase() + '>';
      var pEl = element.parentElement && element.parentElement.closest ? element.parentElement.closest('[data-studio-id]') : null;
      var pBtn = actionBar.querySelector('[data-act="parent"]');
      if (pBtn) pBtn.style.display = (pEl && !/^(HTML|BODY)$/i.test(pEl.tagName || '')) ? 'inline-block' : 'none';
      var isText = isInlineTextNode(element);
      var fDown = actionBar.querySelector('[data-act="font-down"]');
      var fUp = actionBar.querySelector('[data-act="font-up"]');
      if (fDown) fDown.style.display = isText ? 'inline-block' : 'none';
      if (fUp) fUp.style.display = isText ? 'inline-block' : 'none';
      var ecs = getComputedStyle(element);
      var hexFg = toHex(ecs.color) || '#ffffff';
      var hexBg = (ecs.backgroundColor === 'transparent' || ecs.backgroundColor === 'rgba(0, 0, 0, 0)') ? '' : toHex(ecs.backgroundColor);
      var hexBorder = (ecs.borderColor === 'transparent' || ecs.borderColor === 'rgba(0, 0, 0, 0)' || ecs.borderWidth === '0px') ? '' : toHex(ecs.borderColor);
      var cBtn = actionBar.querySelector('[data-act="pick-color"]');
      var cDot = actionBar.querySelector('[data-act="color-dot"]');
      var bDot = actionBar.querySelector('[data-act="bg-dot"]');
      var brDot = actionBar.querySelector('[data-act="border-dot"]');
      if (cBtn) cBtn.style.display = (element.tagName && element.tagName.toUpperCase() === 'IMG') ? 'none' : 'inline-flex';
      if (cDot) cDot.style.background = hexFg;
      if (bDot) bDot.style.background = hexBg || 'transparent';
      if (brDot) brDot.style.background = hexBorder || 'transparent';
      var rt = reorderTarget(element);
      var canSwap = rt.sibs && rt.sibs.length >= 2;
      var swapBtn = actionBar.querySelector('[data-act="swap"]');
      var upBtn = actionBar.querySelector('[data-act="up"]');
      var dnBtn = actionBar.querySelector('[data-act="down"]');
      if (swapBtn) swapBtn.style.display = canSwap ? 'inline-block' : 'none';
      if (upBtn) upBtn.style.display = canSwap ? 'inline-block' : 'none';
      if (dnBtn) dnBtn.style.display = canSwap ? 'inline-block' : 'none';
      var r = element.getBoundingClientRect();
      var vw = window.innerWidth || document.documentElement.clientWidth || 393;
      if (vw <= 480) {
        actionBar.style.padding = '3px 5px';
        actionBar.style.gap = '2px';
        actionBar.style.fontSize = '10px';
      } else {
        actionBar.style.padding = '4px 7px';
        actionBar.style.gap = '4px';
        actionBar.style.fontSize = '11px';
      }
      actionBar.style.maxWidth = Math.max(200, vw - 12) + 'px';
      actionBar.style.left = '0px';
      var abRect = actionBar.getBoundingClientRect();
      var desiredLeft = 0;
      if (r.left + abRect.width > vw - 6) {
        desiredLeft = Math.max(6 - r.left, vw - 6 - abRect.width - r.left);
      }
      if (r.left + desiredLeft < 6) {
        desiredLeft = 6 - r.left;
      }
      actionBar.style.left = Math.round(desiredLeft) + 'px';
      var abHeight = abRect.height || 34;
      actionBar.style.top = r.top < (abHeight + 10) ? (r.height + 10) + 'px' : -(abHeight + 8) + 'px';
    }
  }
  function hoverHighlight(element) {
    ensureOverlays();
    if (!element || element === selected) { hoverOverlay.style.display='none'; return; }
    placeBox(hoverOverlay, element);
  }
  function target(event) {
    if (event.target && event.target.closest && event.target.closest('[data-studio-overlay]')) return null;
    return event.target && event.target.closest ? event.target.closest('[data-studio-id]') : null;
  }

  document.addEventListener('dragstart', function(ev) {
    if (enabled && (draggingMove || draggingReorder || resizing || pendingDrag || (selected && target(ev) === selected))) {
      ev.preventDefault();
    }
  }, true);

  document.addEventListener('mousedown', function(ev) {
    if (!enabled) return;
    if (ev.target && ev.target.closest && ev.target.closest('[data-studio-overlay]')) return;
    if (ev.target && ev.target.closest && ev.target.closest('select')) {
      ev.preventDefault();
    }
  }, true);

  document.addEventListener('pointerdown', function(ev) {
    if (!enabled || resizing || draggingMove || draggingReorder) return;
    if (ev.button && ev.button !== 0) return;
    if (ev.target && ev.target.closest && ev.target.closest('[data-studio-overlay]')) return;
    var t = target(ev);
    if (!t || isInlineTextNode(t)) return;
    if (t !== selected && t.tagName !== 'IMG') return;
    pendingDrag = { node: t, startX: ev.clientX, startY: ev.clientY, pointerId: ev.pointerId };
  }, true);

  document.addEventListener('pointermove', function(ev) {
    if (pendingDrag && !draggingMove) {
      var pdx = ev.clientX - pendingDrag.startX;
      var pdy = ev.clientY - pendingDrag.startY;
      if (Math.hypot(pdx, pdy) >= 4) {
        var pd = pendingDrag;
        pendingDrag = null;
        if (selected !== pd.node) {
          selected = pd.node;
          hoverHighlight(null);
          highlight(selected);
          send('STUDIO_NODE_SELECTED', selected);
        }
        if (window.__studioBeginMoveDrag) {
          window.__studioBeginMoveDrag(pd.node, ev, pd.node, pd.startX, pd.startY);
        }
      }
    }
    if (draggingMove && draggingMove.node) {
      ev.preventDefault();
      var el = draggingMove.node;
      var mdx = ev.clientX - draggingMove.startX;
      var mdy = ev.clientY - draggingMove.startY;
      if (Math.abs(mdx) > 1 || Math.abs(mdy) > 1) draggingMove.moved = true;
      var nextLeft = Math.round(draggingMove.startLeft + mdx);
      var nextTop = Math.round(draggingMove.startTop + mdy);
      if (Math.abs(nextLeft) <= 4) nextLeft = 0;
      if (Math.abs(nextTop) <= 4) nextTop = 0;
      draggingMove.lastLeft = nextLeft;
      draggingMove.lastTop = nextTop;
      if (draggingMove.startPos === 'static') el.style.setProperty('position', 'relative');
      el.style.setProperty('left', nextLeft + 'px');
      el.style.setProperty('top', nextTop + 'px');
      highlight(el);
      if (sizeHud) {
        sizeHud.textContent = 'X: ' + (nextLeft >= 0 ? '+' : '') + nextLeft + 'px · Y: ' + (nextTop >= 0 ? '+' : '') + nextTop + 'px';
      }
      return;
    }
    if (resizing && selected) {
      ev.preventDefault();
      var dx = ev.clientX - resizing.startX;
      var dy = ev.clientY - resizing.startY;
      var m = resizing.mode;
      if (m.indexOf('scale') === 0) {
        var dirX = (m.indexOf('w') !== -1) ? -dx : dx;
        var dirY = (m.indexOf('n') !== -1) ? -dy : dy;
        if (resizing.isText) {
          var scaleRatio = Math.max(0.4, Math.min(3.0, (resizing.startW + dirX) / Math.max(30, resizing.startW)));
          var nextFs = Math.max(10, Math.min(160, Math.round(resizing.startFs * scaleRatio))) + 'px';
          resizing.lastFs = nextFs;
          selected.style.setProperty('font-size', nextFs);
          highlight(selected);
          if (sizeHud) sizeHud.textContent = nextFs + ' font';
          return;
        }
        var kw = Math.max(40, Math.min(2000, Math.round(resizing.startW + dirX)));
        var kh = Math.max(24, Math.min(2000, Math.round(resizing.startH + dirY)));
        resizing.lastW = kw + 'px';
        resizing.lastH = kh + 'px';
        selected.style.setProperty('width', resizing.lastW);
        selected.style.setProperty('max-width', '100%');
        selected.style.setProperty('box-sizing', 'border-box');
        selected.style.setProperty('height', resizing.lastH);
      } else {
        if (m.indexOf('x') !== -1) {
          var effDx = m === 'xw' ? -dx : dx;
          var nw = Math.max(40, Math.min(2000, Math.round(resizing.startW + effDx)));
          resizing.lastW = nw + 'px';
          selected.style.setProperty('width', resizing.lastW);
          selected.style.setProperty('max-width', '100%');
          selected.style.setProperty('box-sizing', 'border-box');
        }
        if (m.indexOf('y') !== -1) {
          var effDy = m === 'yn' ? -dy : dy;
          var nh = Math.max(24, Math.min(2000, Math.round(resizing.startH + effDy)));
          resizing.lastH = nh + 'px';
          selected.style.setProperty('height', resizing.lastH);
        }
      }
      highlight(selected);
      if (sizeHud) {
        var cr = selected.getBoundingClientRect();
        sizeHud.textContent = Math.round(cr.width) + ' × ' + Math.round(cr.height) + 'px';
      }
      return;
    }
    if (draggingReorder && dropLine) {
      ev.preventDefault();
      var best = null, bestDist = Infinity, bestPos = 'before';
      draggingReorder.sibs.forEach(function(sib) {
        if (sib === draggingReorder.node) return;
        var sr = sib.getBoundingClientRect();
        if (draggingReorder.isRow) {
          var dLeft = Math.hypot(ev.clientX - sr.left, (ev.clientY - (sr.top + sr.height / 2)) * 0.35);
          var dRight = Math.hypot(ev.clientX - sr.right, (ev.clientY - (sr.top + sr.height / 2)) * 0.35);
          if (dLeft < bestDist) { bestDist = dLeft; best = sib; bestPos = 'before'; }
          if (dRight < bestDist) { bestDist = dRight; best = sib; bestPos = 'after'; }
        } else {
          var dTop = Math.abs(ev.clientY - sr.top);
          var dBot = Math.abs(ev.clientY - sr.bottom);
          if (dTop < bestDist) { bestDist = dTop; best = sib; bestPos = 'before'; }
          if (dBot < bestDist) { bestDist = dBot; best = sib; bestPos = 'after'; }
        }
      });
      if (best) {
        draggingReorder.target = best;
        draggingReorder.position = bestPos;
        var br = best.getBoundingClientRect();
        if (draggingReorder.isRow) {
          var x = bestPos === 'before' ? br.left : br.right;
          Object.assign(dropLine.style, { display:'block', left:(x - 2)+'px', top:br.top+'px', width:'3px', height:Math.max(24, br.height)+'px' });
        } else {
          var y = bestPos === 'before' ? br.top : br.bottom;
          Object.assign(dropLine.style, { display:'block', left:br.left+'px', top:(y - 2)+'px', width:Math.max(40, br.width)+'px', height:'3px' });
        }
      }
    }
  }, true);

  function finishPointerInteractions() {
    pendingDrag = null;
    if (draggingMove && draggingMove.node) {
      var dm = draggingMove;
      draggingMove = null;
      if (dm.captureEl && dm.captureEl.releasePointerCapture && dm.pointerId != null) {
        try { dm.captureEl.releasePointerCapture(dm.pointerId); } catch (_) {}
      }
      if (dm.prevTransition) dm.node.style.setProperty('transition', dm.prevTransition);
      else dm.node.style.removeProperty('transition');
      if (sizeHud) sizeHud.style.display = 'none';
      if (actionBar) {
        var dhEnd = actionBar.querySelector('[data-act="drag"]');
        if (dhEnd) dhEnd.style.cursor = 'grab';
      }
      if (dm.moved) {
        suppressClickUntil = Date.now() + 250;
        var movePatch = {
          position: dm.startPos === 'static' ? 'relative' : dm.startPos,
          left: dm.lastLeft + 'px',
          top: dm.lastTop + 'px'
        };
        commitLiveRule(dm.node, movePatch);
        highlight(dm.node);
        parent.postMessage({
          type: 'STUDIO_NODE_STYLE_COMMIT',
          node_id: dm.node.dataset.studioId,
          file: dm.node.dataset.studioFile,
          section_id: detectSectionId(dm.node),
          breakpoint: getActiveBp(),
          styles: movePatch
        }, '*');
      }
    }
    if (resizing && selected) {
      var rs = resizing;
      resizing = null;
      if (rs.handleEl && rs.handleEl.releasePointerCapture && rs.pointerId != null) {
        try { rs.handleEl.releasePointerCapture(rs.pointerId); } catch (_) {}
      }
      if (rs.prevTransition) selected.style.setProperty('transition', rs.prevTransition);
      else selected.style.removeProperty('transition');
      var patch = {};
      if (rs.lastFs) patch.fontSize = rs.lastFs;
      if (rs.lastW) patch.width = rs.lastW;
      if (rs.lastH) patch.height = rs.lastH;
      if (sizeHud) sizeHud.style.display = 'none';
      if (Object.keys(patch).length) {
        commitLiveRule(selected, patch);
        highlight(selected);
        parent.postMessage({
          type: 'STUDIO_NODE_STYLE_COMMIT',
          node_id: selected.dataset.studioId,
          file: selected.dataset.studioFile,
          section_id: detectSectionId(selected),
          breakpoint: getActiveBp(),
          styles: patch
        }, '*');
      }
    }
    if (draggingReorder) {
      var drag = draggingReorder;
      draggingReorder = null;
      if (drag.captureEl && drag.captureEl.releasePointerCapture && drag.pointerId != null) {
        try { drag.captureEl.releasePointerCapture(drag.pointerId); } catch (_) {}
      }
      if (dropLine) dropLine.style.display = 'none';
      var sh = actionBar && actionBar.querySelector('[data-act="swap"]');
      if (sh) sh.style.cursor = 'ns-resize';
      if (drag.target && drag.target.dataset.studioId) {
        if (drag.node.parentElement) {
          var refNode = drag.position === 'after' ? drag.target.nextElementSibling : drag.target;
          drag.node.parentElement.insertBefore(drag.node, refNode);
          if (selected) highlight(selected);
        }
        parent.postMessage({
          type: 'STUDIO_NODE_REORDER_REQUEST',
          node_id: drag.node.dataset.studioId,
          file: drag.node.dataset.studioFile,
          target_node_id: drag.target.dataset.studioId,
          position: drag.position
        }, '*');
      }
    }
  }

  document.addEventListener('keydown', function(ev) {
    if (!enabled) return;
    if ((ev.ctrlKey || ev.metaKey) && !ev.shiftKey && String(ev.key || '').toLowerCase() === 'z') {
      if (isTypingInField(ev.target)) return;
      ev.preventDefault();
      parent.postMessage({ type: 'STUDIO_NODE_UNDO_REQUEST' }, '*');
      return;
    }
    if (selected && (ev.key === 'Delete' || ev.key === 'Backspace')) {
      if (isTypingInField(ev.target)) return;
      ev.preventDefault();
      ev.stopPropagation();
      deleteElement(selected);
    }
  }, true);

  document.addEventListener('pointerup', finishPointerInteractions, true);
  document.addEventListener('pointercancel', finishPointerInteractions, true);

  document.addEventListener('pointerover', function(e) { if(enabled && !resizing && !draggingReorder && !draggingMove) hoverHighlight(target(e)); }, true);
  document.addEventListener('pointerleave', function() { if(hoverOverlay) hoverOverlay.style.display='none'; }, true);
  window.addEventListener('scroll', function() { if (selected) highlight(selected); if (hoverOverlay) hoverOverlay.style.display='none'; }, true);
  var __studioResizeRaf = 0;
  window.addEventListener('resize', function() {
    if (!enabled || !selected) return;
    highlight(selected);
    if (__studioResizeRaf) cancelAnimationFrame(__studioResizeRaf);
    __studioResizeRaf = requestAnimationFrame(function() {
      __studioResizeRaf = 0;
      if (enabled && selected && document.contains(selected)) {
        highlight(selected);
        send('STUDIO_NODE_REFRESH', selected);
      }
    });
  }, true);
  document.addEventListener('click', function(e) {
    if (Date.now() < suppressClickUntil) { e.preventDefault(); e.stopPropagation(); return; }
    if (e.target && e.target.closest && e.target.closest('[data-studio-overlay]')) return;
    closeColorPopover();
    var t = target(e);
    if (!enabled || !t) return;
    e.preventDefault(); e.stopPropagation();
    selected = t;
    hoverHighlight(null);
    highlight(selected);
    send('STUDIO_NODE_SELECTED', selected);
    if (isInlineTextNode(selected)) startInlineEdit(selected);
  }, true);
  document.addEventListener('dblclick', function(e) {
    var t = target(e);
    if (!enabled || !t) return;
    selected = t;
    e.preventDefault();
    startInlineEdit(selected);
  }, true);

  var TOKEN_ALIAS_MAP = {
    '--btn-primary-bg': ['--c-primary', '--primary', '--color-primary', '--primary-color', '--theme-color', '--cta-bg', '--ss-cta-bg'],
    '--btn-primary-fg': ['--ss-cta-fg'],
    '--navbar-bg': ['--ss-header-bg'],
    '--footer-bg': ['--ss-footer-bg'],
    '--text-main': ['--text'],
    '--text-muted': ['--muted']
  };
  var STYLE_PROP_MAP = {
    fontFamily:'font-family', fontSize:'font-size', fontWeight:'font-weight', lineHeight:'line-height',
    letterSpacing:'letter-spacing', textAlign:'text-align', display:'display', flexDirection:'flex-direction',
    justifyContent:'justify-content', alignItems:'align-items', gap:'gap',
    position:'position', left:'left', top:'top', zIndex:'z-index',
    color:'color', backgroundColor:'background-color', borderColor:'border-color',
    width:'width', maxWidth:'max-width', height:'height', padding:'padding', margin:'margin'
  };
  var LIVE_RULES = {};
  function ensureLiveFont(fontName) {
    var spec = FONT_SPECS[fontName];
    if (!spec) return;
    var link = document.getElementById('studio-live-font-loader');
    if (!link) {
      link = document.createElement('link');
      link.id = 'studio-live-font-loader';
      link.rel = 'stylesheet';
      document.head.appendChild(link);
    }
    var cur = link.getAttribute('href') || '';
    if (cur.indexOf(spec) === -1) {
      var families = [];
      (cur.match(/family=[^&]+/g) || []).forEach(function(f) { families.push(f); });
      families.push('family=' + spec);
      link.setAttribute('href', 'https://fonts.googleapis.com/css2?' + families.join('&') + '&display=swap');
    }
  }
  function renderLiveNodeStyles() {
    var tag = document.getElementById('studio-live-node-preview');
    if (!tag) {
      tag = document.createElement('style');
      tag.id = 'studio-live-node-preview';
      document.head.appendChild(tag);
    }
    var baseInherit = [], baseOut = [], tabInherit = [], tabOut = [], mobInherit = [], mobOut = [];
    Object.keys(LIVE_RULES).forEach(function(key) {
      var entry = LIVE_RULES[key];
      var decls = [];
      Object.keys(entry.styles).forEach(function(sk) {
        var cssK = STYLE_PROP_MAP[sk];
        var val = entry.styles[sk];
        if (!cssK || !val) return;
        if (sk === 'fontFamily') ensureLiveFont(String(val).split(',')[0].replace(/['"]/g, '').trim());
        decls.push(cssK + ': ' + val + ';');
        if (sk === 'backgroundColor') decls.push('background-image: none;');
        if (sk === 'width' && /px$/i.test(val)) decls.push('max-width: 100%; box-sizing: border-box;');
      });
      if (!decls.length) return;
      var sel = '[data-studio-id="' + entry.node_id + '"]';
      var rule = 'html body ' + sel + ' { ' + decls.join(' ') + ' }';
      var inheritRule = entry.styles.color
        ? 'html body ' + sel + ' :where(h1,h2,h3,h4,h5,h6,p,span,a,li,label,strong,em,small,button,input,textarea,select) { color: inherit; }'
        : '';
      if (entry.bp === 'tablet') {
        if (inheritRule) tabInherit.push(inheritRule);
        tabOut.push(rule);
      } else if (entry.bp === 'mobile') {
        if (inheritRule) mobInherit.push(inheritRule);
        mobOut.push(rule);
      } else {
        if (inheritRule) baseInherit.push(inheritRule);
        baseOut.push(rule);
      }
    });
    tag.textContent = baseInherit.concat(baseOut).join('\n')
      + ((tabInherit.length || tabOut.length) ? '\n@media (max-width: 1024px) {\n' + tabInherit.concat(tabOut).join('\n') + '\n}' : '')
      + ((mobInherit.length || mobOut.length) ? '\n@media (max-width: 768px) {\n' + mobInherit.concat(mobOut).join('\n') + '\n}' : '');
  }
  function commitLiveRule(nodeEl, patch) {
    if (!nodeEl || !nodeEl.dataset || !nodeEl.dataset.studioId || !patch) return;
    var bp = getActiveBp();
    var rKey = nodeEl.dataset.studioId + '@' + bp;
    var entry = LIVE_RULES[rKey] || { node_id: nodeEl.dataset.studioId, bp: bp, styles: {} };
    Object.keys(patch).forEach(function(k) {
      var cssK = STYLE_PROP_MAP[k];
      if (cssK) nodeEl.style.removeProperty(cssK);
      if (k === 'width') {
        nodeEl.style.removeProperty('max-width');
        nodeEl.style.removeProperty('box-sizing');
      }
      if (patch[k]) entry.styles[k] = patch[k];
      else delete entry.styles[k];
    });
    LIVE_RULES[rKey] = entry;
    renderLiveNodeStyles();
  }

  window.addEventListener('message', function(e) {
    if (e.source !== parent || !e.data) return;
    var d=e.data;
    if(d.type==='STUDIO_SET_BREAKPOINT' && d.breakpoint) { activeBp = d.breakpoint; return; }
    if(d.type==='STUDIO_INSPECT_ENABLE') { enabled=!!d.enabled; if(d.breakpoint) activeBp=d.breakpoint; if(!enabled){highlight(null); hoverHighlight(null);} return; }
    if(d.type==='STUDIO_NODE_HIGHLIGHT' && d.node_id) {
      var found=Array.from(document.querySelectorAll('[data-studio-id]')).find(function(n){return n.dataset.studioId===d.node_id && (!d.file || n.dataset.studioFile===d.file);});
      if(found){ selected=found; found.scrollIntoView({behavior:'smooth',block:'center'}); highlight(found); }
      return;
    }
    if(d.type==='STUDIO_NODE_STYLE' && d.node_id && d.styles) {
      var bp = d.breakpoint || 'base';
      var rKey = d.node_id + '@' + bp;
      var prevEntry = LIVE_RULES[rKey] || { node_id: d.node_id, bp: bp, styles: {} };
      var domTargets = Array.from(document.querySelectorAll('[data-studio-id="' + d.node_id + '"]'));
      Object.keys(d.styles).forEach(function(k) {
        var cssName = STYLE_PROP_MAP[k];
        if (!d.styles[k]) {
          delete prevEntry.styles[k];
          if (cssName) domTargets.forEach(function(domEl) { domEl.style.removeProperty(cssName); });
        } else {
          prevEntry.styles[k] = d.styles[k];
          if (cssName) domTargets.forEach(function(domEl) { domEl.style.removeProperty(cssName); });
        }
      });
      LIVE_RULES[rKey] = prevEntry;
      renderLiveNodeStyles();
      if (selected && selected.dataset.studioId === d.node_id) highlight(selected);
      return;
    }
    if(d.type==='STUDIO_NODE_REORDER_PREVIEW' && d.node_id) {
      var el = Array.from(document.querySelectorAll('[data-studio-id]')).find(function(n){return n.dataset.studioId===d.node_id && (!d.file || n.dataset.studioFile===d.file);});
      if (el && el.parentElement) {
        var sibs = elementSiblings(el);
        var idx = sibs.indexOf(el);
        if (d.direction === 'up' && idx > 0) el.parentElement.insertBefore(el, sibs[idx - 1]);
        else if (d.direction === 'down' && idx >= 0 && idx < sibs.length - 1) el.parentElement.insertBefore(sibs[idx + 1], el);
        highlight(el);
      }
      return;
    }
    if(d.type==='STUDIO_NODE_UPDATE') {
      var matches=Array.from(document.querySelectorAll('[data-studio-id]')).filter(function(n){return n.dataset.studioId===d.node_id && (!d.file || n.dataset.studioFile===d.file);});
      matches.forEach(function(n){
        if(d.operation==='text') {
          var walker=document.createTreeWalker(n,NodeFilter.SHOW_TEXT), texts=[],t;
          while(t=walker.nextNode()) texts.push(t);
          if(texts.length) texts.forEach(function(t,i){t.textContent=i===0?d.value:'';});
          else n.appendChild(document.createTextNode(d.value));
        } else if(['href','src','alt'].indexOf(d.operation)>=0 && !/^\s*(javascript|vbscript|data):/i.test(d.value)) n.setAttribute(d.operation,d.value);
        highlight(n);
      });
    }
    if(d.type==='STUDIO_THEME_TOKENS' && d.tokens) Object.keys(d.tokens).forEach(function(k){
      var val=d.tokens[k];
      if(/^--[a-z-]+$/.test(k) && /^#[0-9a-f]{3}([0-9a-f]{3})?$/i.test(val)) {
        document.documentElement.style.setProperty(k, val);
        (TOKEN_ALIAS_MAP[k] || []).forEach(function(alias){
          document.documentElement.style.setProperty(alias, val);
        });
      }
    });
  });
  if (window.parent && window.parent !== window) {
    try { window.parent.postMessage({ type: 'STUDIO_CANVAS_READY' }, '*'); } catch (_) {}
    document.addEventListener('DOMContentLoaded', function() {
      try { window.parent.postMessage({ type: 'STUDIO_CANVAS_READY' }, '*'); } catch (_) {}
    });
  }
})();
"""
