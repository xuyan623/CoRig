#pragma once
// Read-only startup measurement for initial window sizing. Installed only in the
// controls page by the native host, after the regular UI modules. It observes the
// frame packets already delivered to sync.js and measures the laid-out DOM; it
// never mutates the page, styles, state or window geometry itself.
static const char windowFitScript[] = R"__RIG_FIT__(
(() => {
  const bridge = window.chrome && window.chrome.webview;
  let frameFields = null;
  if (bridge) bridge.addEventListener('message', event => {
    const data = event.data;
    if (typeof data !== 'string' || data.startsWith('@patch:') || data.startsWith('@ui:')) return;
    const parts = data.split('|').map(part => { try { return decodeURIComponent(part); } catch (_) { return part; } });
    if (parts.length >= 2 && parts.length % 3 === 1) frameFields = parts.slice(1);
  });
  const round = value => Math.round(value * 10) / 10;
  const number = value => { const n = parseFloat(value); return Number.isFinite(n) ? n : 0; };
  const clamp = (value, low, high) => Math.max(low, Math.min(high, value));
  const rect = element => {
    const r = element.getBoundingClientRect();
    return [round(r.left), round(r.top), round(r.width), round(r.height)];
  };
  const label = value => String(value || '').replace(/\s+/g, ' ').trim().slice(0, 60);
  const canvas = document.createElement('canvas').getContext('2d');
  const visible = el => !!(el && el.getClientRects().length && el.getBoundingClientRect().width > 0 && el.getBoundingClientRect().height > 0);
  function textWidth(el) {
    if (!el || !visible(el)) return 0;
    const css = getComputedStyle(el);
    canvas.font = css.font;
    const text = (el.textContent || '').replace(/\s+/g, ' ').trim();
    if (!text) return 0;
    let width = canvas.measureText(text).width;
    const spacing = parseFloat(css.letterSpacing);
    if (Number.isFinite(spacing)) width += Math.max(0, text.length - 1) * spacing;
    return width;
  }
  function boxX(el) {
    const css = getComputedStyle(el);
    return number(css.paddingLeft) + number(css.paddingRight) + number(css.borderLeftWidth) + number(css.borderRightWidth);
  }
  function gapOf(el) {
    const css = getComputedStyle(el);
    return number(css.columnGap) || number(css.gap);
  }
  function marginX(el) {
    const css = getComputedStyle(el);
    return number(css.marginLeft) + number(css.marginRight);
  }
  function buttonWidth(button) {
    if (!visible(button)) return 0;
    const css = getComputedStyle(button);
    let content = textWidth(button);
    const icon = button.querySelector(':scope > svg, :scope > img');
    if (icon && visible(icon)) {
      content += icon.getBoundingClientRect().width;
      if (textWidth(button) > 0) content += 4;
    }
    return content + boxX(button);
  }
  function valueContentWidth(row) {
    const label = row.querySelector(':scope > label');
    const out = row.querySelector(':scope > .editor > output') || row.querySelector(':scope output');
    const unit = out && out.parentElement ? out.parentElement.querySelector(':scope > .unit') : null;
    const editor = out ? out.parentElement : null;
    const gap = editor ? gapOf(editor) : 0;
    const line = (out ? textWidth(out) : 0) + (unit ? gap + textWidth(unit) : 0);
    return Math.max(label ? textWidth(label) : 0, line);
  }
  // Readout bands use minmax(128px,1fr) cells in controls.html. Their natural
  // width keeps one row at the CSS minimum and expands when the measured text
  // needs more room.
  function bandWidth(band) {
    const css = getComputedStyle(band);
    const rows = [...band.children].filter(el => el.classList.contains('row') && visible(el));
    let sum = 0;
    for (const row of rows) {
      const content = row.classList.contains('value') ? valueContentWidth(row) : (() => {
        let w = 0;
        for (const child of row.querySelectorAll(':scope > label, :scope output, :scope .editor')) w = Math.max(w, textWidth(child));
        return w;
      })();
      sum += Math.max(128, content + boxX(row)) + marginX(row);
    }
    let heading = 0;
    for (const h of band.querySelectorAll(':scope > h2')) heading = Math.max(heading, textWidth(h));
    return Math.max(sum + Math.max(0, rows.length - 1) * gapOf(band), heading) + boxX(band);
  }
  function rowWidth(row) {
    if (row.classList.contains('value')) return valueContentWidth(row) + boxX(row);
    const css = getComputedStyle(row);
    const label = row.querySelector(':scope > label');
    const labelW = textWidth(label);
    const editor = row.querySelector(':scope > .editor');
    let editorW = 0;
    if (editor) {
      const check = editor.querySelector('input[type=checkbox]');
      const range = editor.querySelector('input[type=range]');
      const buttons = [...editor.querySelectorAll('button')].filter(visible);
      const inputs = [...editor.querySelectorAll('input:not([type=checkbox]):not([type=range]), select, textarea')].filter(visible);
      if (buttons.length && !inputs.length && !range) {
        editorW = buttons.reduce((sum, button) => sum + buttonWidth(button), 0) + Math.max(0, buttons.length - 1) * gapOf(editor);
      } else if (check && !inputs.length && !range) {
        editorW = check.getBoundingClientRect().width;
      } else {
        // Compact single-column forms should not hard-stretch to the old wide
        // default window; retain a comfortable input/slider width instead.
        editorW = clamp(editor.getBoundingClientRect().width, 140, 260);
      }
    } else {
      const button = row.querySelector(':scope > button');
      if (button) editorW = buttonWidth(button);
    }
    const gap = labelW && editorW ? number(css.columnGap) || number(css.gap) : 0;
    return labelW + gap + editorW + boxX(row);
  }
  function widthOf(el) {
    if (!visible(el) || el.closest('#settings')) return 0;
    const tag = el.tagName.toLowerCase();
    if (el.id === 'settings') return visible(el) ? el.getBoundingClientRect().width : 0;
    if (el.matches('.layout.metrics, .layout.readings')) return bandWidth(el);
    if (el.matches('.row')) return rowWidth(el);
    if (el.matches('.layout.tools, .layout.strip, .layout.toolbar, .layout.actions')) {
      const children = [...el.children].filter(child => visible(child) || child.id === 'settings' && !child.hidden);
      let sum = 0;
      for (const child of children) {
        if (child.id === 'settings') sum += visible(child) ? child.getBoundingClientRect().width : 0;
        else sum += child.getBoundingClientRect().width + marginX(child);
      }
      return sum + Math.max(0, children.length - 1) * gapOf(el) + boxX(el);
    }
    if (el.matches('.layout.column, .layout.stack, .layout.group, .layout.section, .layout.box, .layout.form, .layout.desk, .layout.primary, .layout.panes, .layout.tabs, .layout.mode, .layout.modes, .layout.stacked, .layout.split')) {
      let max = 0;
      for (const child of el.children) if (visible(child)) max = Math.max(max, widthOf(child) + marginX(child));
      return max + boxX(el);
    }
    if (el.matches('.layout.horizontal')) {
      let sum = 0, count = 0;
      for (const child of el.children) if (visible(child)) { sum += widthOf(child) + marginX(child); count++; }
      return sum + Math.max(0, count - 1) * gapOf(el) + boxX(el);
    }
    if (el.matches('.layout.grid')) {
      const children = [...el.children].filter(visible);
      let max = 0;
      for (const child of children) max = Math.max(max, widthOf(child) + marginX(child));
      const cols = Math.max(1, Math.min(children.length, parseInt(el.dataset.gridColumns) || children.length));
      const min = number(getComputedStyle(el).getPropertyValue('--grid-column-min')) || 180;
      return cols * Math.max(min, max) + Math.max(0, cols - 1) * gapOf(el) + boxX(el);
    }
    if (/^(h1|h2|h3|h4|h5|h6|label|span|p|strong|em|b|i|output|a)$/.test(tag)) return textWidth(el) + boxX(el);
    if (tag === 'button') return buttonWidth(el);
    if (tag === 'input' || tag === 'select' || tag === 'textarea' || tag === 'svg' || tag === 'img' || tag === 'canvas') return el.getBoundingClientRect().width;
    if (el.matches('.custom')) return el.dataset.mode === 'fill' ? 720 : el.getBoundingClientRect().width;
    if (el.matches('.scope, .waveform')) return 640;
    if (el.matches('.log, .data-view, .table, .matrix, .parameter-grid, .events')) return 640;
    let max = 0, count = 0;
    for (const child of el.children) if (visible(child)) { max = Math.max(max, widthOf(child) + marginX(child)); count++; }
    return count ? max + boxX(el) : 0;
  }
  function readSpecs() {
    const fields = frameFields || [];
    const specs = [], roots = [];
    for (let i = 0; i < fields.length; i += 3) {
      const s = Object.fromEntries(new URLSearchParams(fields[i]));
      const node = {index: i / 3, parent: Number(s.parent), kind: s.kind || '', spec: s, children: []};
      specs.push(node);
    }
    for (const node of specs) {
      if (node.parent >= 0 && specs[node.parent]) specs[node.parent].children.push(node);
      else roots.push(node);
    }
    return {specs, roots};
  }
  function fluidFromSpecs(specs) {
    const direct = new Set(['workspace', 'bench', 'shell', 'waveform', 'table', 'matrix', 'log', 'events', 'terminal']);
    for (const node of specs) {
      const kind = node.kind, spec = node.spec;
      if (direct.has(kind)) return true;
      if (kind === 'custom' && spec.mode !== 'embedded' && !spec.height && !spec.width) return true;
    }
    return false;
  }
  const CONTENT = '[data-kind], h2, h3, label, button, input, select, textarea, output, .layout.group, .layout.box, .layout.section, .layout.notice, .layout.row';
  function deepestVisibleBottom(container) {
    let max = 0;
    for (const el of container.querySelectorAll(CONTENT)) {
      if (el.closest('#settings')) continue;
      if (el.closest('.rig-menu, .layout.overlay, .layout.dialog, .layout.popover')) continue;
      if (!visible(el)) continue;
      max = Math.max(max, el.getBoundingClientRect().bottom);
    }
    return max;
  }
  function naturalHeight(main) {
    const body = getComputedStyle(document.body);
    const roots = [...main.children].filter(el => visible(el));
    // A desk stretches its workspace and pins its strip to the bottom. Measure
    // those bands from their content instead of trusting the viewport box.
    if (roots.length === 1 && roots[0].matches('.layout.desk')) {
      const root = roots[0], css = getComputedStyle(root);
      let total = 0, count = 0;
      for (const child of root.children) {
        if (!visible(child)) continue;
        count++;
        if (child.matches('.layout.tools, .layout.strip')) {
          total += child.getBoundingClientRect().height;
        } else {
          const bottom = deepestVisibleBottom(child);
          const cc = getComputedStyle(child);
          const inside = bottom > 0 ? Math.max(0, bottom - child.getBoundingClientRect().top) : 0;
          total += inside + number(cc.paddingBottom) + number(cc.borderBottomWidth);
        }
      }
      total += Math.max(0, count - 1) * (number(css.rowGap) || 0) + number(css.paddingTop) + number(css.paddingBottom) + number(css.borderTopWidth) + number(css.borderBottomWidth);
      return total + number(body.paddingTop) + number(body.paddingBottom);
    }
    return deepestVisibleBottom(main) + number(body.paddingBottom);
  }
  window.rigWindowFit = function() {
    try {
      const main = document.querySelector('main');
      const {specs, roots} = readSpecs();
      const body = getComputedStyle(document.body);
      const settings = document.getElementById('settings');
      const rootEls = main ? [...main.children].filter(el => visible(el)) : [];
      const mainRect = main ? main.getBoundingClientRect() : {left: 0, top: 0, width: 0, height: 0};
      const chrome = innerWidth - mainRect.width;
      const fluid = fluidFromSpecs(specs);
      let grid = null, naturalWidth = 0, rootClass = '';
      if (rootEls.length > 1) {
        const css = getComputedStyle(main);
        const cols = css.gridTemplateColumns.split(' ').filter(Boolean).length || 1;
        const gap = number(css.columnGap);
        const track = (mainRect.width - gap * (cols - 1)) / Math.max(1, cols);
        grid = {count: rootEls.length, cols, gap, track: round(track), chrome: round(chrome), mainWidth: round(mainRect.width)};
      } else if (rootEls.length === 1) {
        naturalWidth = Math.ceil(widthOf(rootEls[0]) + chrome);
        rootClass = rootEls[0].className;
      }
      const contentBottom = naturalHeight(main);
      return {
        version: 2,
        viewport: [innerWidth, innerHeight], dpr: devicePixelRatio,
        screen: [screen.availWidth, screen.availHeight, screen.width, screen.height],
        main: [round(mainRect.left), round(mainRect.top), round(mainRect.width), round(mainRect.height)],
        chrome: round(chrome), topLevel: rootEls.length, rootClass,
        fluid, naturalWidth, contentBottom: round(contentBottom), grid,
        settings: settings ? {placement: settings.dataset.hostPlacement || '', hidden: !!settings.hidden,
          dock: document.body.dataset.hostDock || '', rect: rect(settings)} : null,
        specs: specs.map(n => ({i: n.index, p: n.parent, k: n.kind, v: n.spec.view_id || n.spec.name || '', children: n.children.length,
          o: Object.fromEntries(Object.entries(n.spec).filter(([key, value]) => !['kind','parent','name','view_id','label','title','role'].includes(key) && String(value).length < 90))}))
      };
    } catch (error) {
      return {version: 2, error: String(error && error.stack || error)};
    }
  };
})();
)__RIG_FIT__";
