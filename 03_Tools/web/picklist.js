// picklist.js -- every type-ahead list in the Studio shows everything (2026-12-17).
//
// The browser's own <datalist> drop-down shows only some of its matches: the user found the cutscene editor's
// animation list "stops short and doesn't show the whole list of animations" (SWAT.DAT has thousands). Every input
// with a `list` takes this one instead, wherever it was made: on focus the list is moved to data-pick-list (so the
// browser's own does not open too) and a drop-down of ALL the entries that contain what is typed opens under it,
// scrolling. Arrows move, Enter or a click takes one (the input's own `input` and `change` events fire, as typing
// would), Esc closes it.

let pop = null;
let cur = null;
let rows = [];
let at = -1;

function optionsOf(inp) {
  const id = inp.dataset.pickList || inp.getAttribute('list');
  const dl = id && document.getElementById(id);
  if (!dl) return [];
  return [...dl.querySelectorAll('option')].map((o) => [o.value, o.label && o.label !== o.value ? o.label : (o.textContent || '').trim()]);
}

function close() {
  if (pop) pop.remove();
  pop = null;
  at = -1;
}

function take(v) {
  if (!cur) return;
  cur.value = v;
  cur.dispatchEvent(new Event('input', { bubbles: true }));
  cur.dispatchEvent(new Event('change', { bubbles: true }));
  close();
}

function mark(i) {
  if (!pop) return;
  const items = pop.children;
  if (at >= 0 && items[at]) items[at].style.background = '';
  at = Math.max(0, Math.min(items.length - 1, i));
  if (items[at]) {
    items[at].style.background = 'var(--bg3, #3a3a3a)';
    items[at].scrollIntoView({ block: 'nearest' });
  }
}

function show(inp) {
  if (inp.getAttribute('list')) {
    inp.dataset.pickList = inp.getAttribute('list');
    inp.removeAttribute('list');
  }
  const all = optionsOf(inp);
  const q = inp.value.trim().toLowerCase();
  rows = q ? all.filter(([v, l]) => v.toLowerCase().includes(q) || (l || '').toLowerCase().includes(q)) : all;
  if (rows.length === 1 && rows[0][0] === inp.value) rows = all;   // a finished value: every other one still offered
  if (!rows.length) { close(); return; }
  if (!pop) {
    pop = document.createElement('div');
    pop.style.cssText = 'position:fixed;z-index:9999;max-height:320px;overflow:auto;background:var(--bg2, #222);'
      + 'border:1px solid var(--gold, #a80);border-radius:4px;font-size:12px;box-shadow:0 4px 14px #0008';
    pop.addEventListener('mousedown', (e) => e.preventDefault());   // the input keeps its focus
    document.body.append(pop);
  }
  const r = inp.getBoundingClientRect();
  const below = innerHeight - r.bottom;
  pop.style.left = r.left + 'px';
  pop.style.minWidth = Math.max(r.width, 160) + 'px';
  if (below < 200 && r.top > below) { pop.style.top = ''; pop.style.bottom = (innerHeight - r.top) + 'px'; }
  else { pop.style.bottom = ''; pop.style.top = r.bottom + 'px'; }
  const frag = document.createDocumentFragment();
  for (const [v, l] of rows) {
    const d = document.createElement('div');
    d.style.cssText = 'padding:2px 8px;cursor:pointer;white-space:nowrap';
    d.textContent = l && l !== v ? `${v}  — ${l}` : v;
    d.onclick = () => take(v);
    d.onmouseenter = () => { d.style.background = 'var(--bg3, #3a3a3a)'; };
    d.onmouseleave = () => { d.style.background = ''; };
    frag.append(d);
  }
  pop.replaceChildren(frag);
  pop.title = `${rows.length} of ${all.length}`;
  at = -1;
}

export function initPickLists() {
  document.addEventListener('focusin', (e) => {
    const t = e.target;
    if (t instanceof HTMLInputElement && (t.getAttribute('list') || t.dataset.pickList)) { cur = t; show(t); }
    else if (pop && t !== cur) { close(); cur = null; }
  });
  document.addEventListener('input', (e) => { if (e.target === cur && cur === document.activeElement) show(cur); });
  document.addEventListener('focusout', (e) => { if (e.target === cur) setTimeout(() => { if (document.activeElement !== cur) { close(); cur = null; } }, 120); });
  document.addEventListener('keydown', (e) => {
    if (!pop || e.target !== cur) return;
    if (e.key === 'ArrowDown') { mark(at + 1); e.preventDefault(); }
    else if (e.key === 'ArrowUp') { mark(at - 1); e.preventDefault(); }
    else if (e.key === 'Enter' && at >= 0 && rows[at]) { take(rows[at][0]); e.preventDefault(); }
    else if (e.key === 'Escape') { close(); e.stopPropagation(); }
  }, true);
  addEventListener('resize', close);
  document.addEventListener('scroll', (e) => { if (pop && !pop.contains(e.target)) close(); }, true);
}
