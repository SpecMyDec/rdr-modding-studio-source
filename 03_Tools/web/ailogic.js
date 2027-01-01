// ailogic.js — LOGIC ▸ AI Logic: the .stateb state machines (rdrstudio/ailogic.py, stateb.py; 2026-12-06).
//
// A state file is a list of named STATES; each state holds lines the game reads in order:
//   event     how the character is set up while in the state (type 1: fire / accuracy / body-region tables ...)
//   go to     move to another state when a condition holds (priority 5 in nearly every shipped file)
//   run       run an action (.actb) when a condition holds
// A behaviour table (.tbl) names several state files; together they make ONE machine joined by state names.
// Both games use the same files: an edit goes where every edit goes for the game picked (Game: PS2 / Xbox).

import { onPanel } from './transfer.js';
import { renderBricks } from './aibricks.js';

let A = null;
let META = null;
let EDITORS = {};
let bricksMode = false;   // Logic Bricks view: one switch for all four AI editors, kept while files change

// ------------------------------------------------------------------ who is "who" (2026-12-08)
// who<kind>(...) names a character or thing; the game resolves it at 0x2EC118 (kind switch 0x525AA0). From that code
// ("traced") and from how the shipped files use each one ("seen"):
const WHO1 = {
  0: ['itself', 'traced: always there -- the character running the file'],
  9: ['whoever hurt it last', 'traced: a character it stores when hit; seen: the dying states\' "MPNoInjurerExists"'],
  10: ['its duel opponent', 'traced: read through its duel entry'],
  11: ['the player', 'traced: the player character (a global)'],
  12: ['its partner (the player\'s partner; for the partner, the player)', 'traced: the player / partner pair'],
  5: ['its leader / commander', 'traced: a character named in its own setup; seen: helpcommander, takeprisoner'],
};
const WHO2_CAT = {
  0: 'a living character', 1: 'a character of type 0', 2: 'a character of type 0', 3: 'an enemy (someone it counts as an enemy)',
  4: 'someone neither side counts as an enemy', 5: 'someone who counts it as an enemy', 6: 'someone of its own group',
  7: 'someone of its own type', 8: 'a riderless horse', 9: 'a dead body', 10: 'a horse',
};
const WHO0 = {
  17: ['where it is heading (its move goal)', 'seen: the walk / go-to actions test its distance and angle'],
  18: ['what it is facing (the Face toward who)', 'seen: actions turn with Face toward, then test its angle'],
  25: ['a local value (by name)', 'seen: .value, set by Set local value'],
  26: ['a global value (by name)', 'seen: .value, set by Set global value'],
  36: ['a timer (by name)', 'seen: .value / .exists, set by Timer'],
  19: ['a group of characters (by name)', 'seen: .numalive / .numkilled'],
  28: ['a sound stream', 'seen: .isplaying / .isactive'],
  37: ['a named breakable thing', 'seen: .crackstate / .healthpercent'],
};

export function whoInfo(text) {
  // -> [short meaning, how it is known] for a who(...) as text, or null
  const t = String(text || '').trim();
  let m = t.match(/^who1\((\d+)(?:\s*,\s*"(.*)")?\)$/);
  if (m) {
    const s = parseInt(m[1], 10);
    if (s === 4) return [`the character named ${(m[2] || '').replace(/\\"/g, '').replace(/"/g, '') || '…'}`, 'traced: looked up by name'];
    return WHO1[s] || null;
  }
  m = t.match(/^who2\((\d+)\s*,\s*(\d+)\)$/);
  if (m) {
    const c = parseInt(m[1], 10), n = parseInt(m[2], 10);
    if (c === 3 && n === 1) return ['its target (the enemy it is after)', 'traced: kind 2 category 3 = an enemy; the game\'s own files use it as the character\'s target'];
    const cat = WHO2_CAT[c];
    return cat ? [cat + (n === 1 ? '' : ` (pick ${n})`), 'traced: kind 2 = the characters of a category; the second number\'s meaning is not known yet'] : null;
  }
  m = t.match(/^who0\((\d+)/);
  if (m) return WHO0[parseInt(m[1], 10)] || null;
  m = t.match(/^who12\((\d+)\)$/);
  if (m) return [`controller button ${m[1]}`, 'seen: .pressed'];
  m = t.match(/^who8\(/);
  if (m) return ['a named spot', 'seen: .dist'];
  m = t.match(/^who10\(1\s*,\s*1\)$/);
  if (m) return ['its group', 'seen: .numalive / .numkilled'];
  return null;
}

const WHO_COMMON = ['who1(0)', 'who2(3,1)', 'who1(11)', 'who0(17)', 'who0(18)', 'who2(6,1)', 'who1(9)', 'who1(10)', 'who1(12)',
  'who1(5)', 'who2(0,1)', 'who2(9,1)', 'who2(5,1)', 'who2(10,1)', 'who2(8,1)', 'who10(1,1)', 'who1(4,"\\"Name\\"")'];

// ------------------------------------------------------------------ Back (2026-12-08)
// Following a link between AI files (Open on a Run line, a table cell's open, a Logic Table's Open, a double-click in
// Bricks) remembers where you were; ← Back (or the mouse's back button / Alt+←) returns there, scroll and all.
const NAV = [];
const EDITOR_OF = { ail: 'logic', aitb: 'tbl', aia: 'action', aiat: 'acttbl' };
const PANEL_OF = { logic: 'ailogic', tbl: 'ailtables', action: 'aiaction', acttbl: 'aiacttbl' };
let CUR_PANEL = null;

function navPush(loc) {
  if (!loc || !loc.name) return;
  const top = NAV[NAV.length - 1];
  if (top && top.key === loc.key && top.archive === loc.archive && top.name === loc.name) top.scroll = loc.scroll;
  else NAV.push(loc);
  if (NAV.length > 60) NAV.shift();
  navButtons();
}

function navButtons() {
  const top = NAV[NAV.length - 1];
  for (const pfx of Object.keys(EDITOR_OF)) {
    const b = document.getElementById(pfx + 'Back');
    if (!b) continue;
    b.disabled = !top;
    b.title = top ? `Back to ${top.name} (${top.archive}) -- also the mouse's back button or Alt+Left` : 'Nothing to go back to yet: follow a link (Open, ↗) first';
  }
}

async function navBack() {
  const loc = NAV.pop();
  navButtons();
  if (!loc) return;
  if (A.showTab) A.showTab(PANEL_OF[loc.key]);
  await EDITORS[loc.key].show(loc.archive, loc.name, loc.scroll);
}

function createEditor(PFX, KIND) {
const kind = () => KIND;
let wired = false;
let cur = null;            // {archive, name, doc, saved (JSON), actions, used_by}

const $ = (s) => document.querySelector(s);

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

function post(route, body) {
  return fetch('/api/' + route, { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body) }).then((r) => r.json());
}

function get(route) {
  return fetch('/api/' + route).then((r) => r.json());
}

function dirty() {
  return cur && JSON.stringify(cur.doc) !== cur.saved;
}

function markDirty() {
  $('#' + PFX + 'Dirty').textContent = dirty() ? '● not saved' : '';
}

const COND_HELP = 'A condition, as text:\n'
  + '  value  < > == != <= >=  value     (joined with  and / or,  ( ) to group)\n'
  + 'Values: a number (1, 0.75, 10) · a game value (time, probability, levelvar ...)\n'
  + '  · someone\'s property: who1(0).dist, who2(3,1).seetarget, who1(0).healthpercent\n'
  + '  · name("...") · call5(who, n, number, n, who)\n'
  + 'who<kind>(...) picks who is asked: who1(0) is used for the character itself, who2(3,1) for its target in the\n'
  + 'game\'s own files. "1 != 0" is always true. Hover a line of a shipped file to learn more by example.';

// ------------------------------------------------------------------ the list
async function loadArchives() {
  const sel = $('#' + PFX + 'Arc');
  sel.innerHTML = '';
  const r = await get('ai_logic_archives');
  const keep = sel.dataset.last;
  for (const row of r.rows || []) {
    const n = (row[kind()] || 0) + (kind() === 'acttbl' ? (row.csv || 0) : 0);   // Action Tables: .acttbl + .csv
    if (!n) continue;
    const o = el('option', null, `${row.archive}  (${n})`);
    o.value = row.archive;
    sel.append(o);
  }
  if (keep && [...sel.options].some((o) => o.value === keep)) sel.value = keep;
  await loadList();
}

async function loadList() {
  const arc = $('#' + PFX + 'Arc').value;
  const host = $('#' + PFX + 'List');
  host.innerHTML = '';
  if (!arc) return;
  const q = ($('#' + PFX + 'Filter').value || '').trim();
  sel_remember();
  const r = await get('ai_logic_list?archive=' + encodeURIComponent(arc) + '&q=' + encodeURIComponent(q)
    + '&ext=' + kind());
  const rows = r.rows || [];
  const hint = el('p', 'muted', `${rows.length.toLocaleString()} ${{ actb: 'action files', acttbl: 'action tables', tbl: 'logic tables' }[kind()] || 'state files'}`);
  hint.style.cssText = 'font-size:11px;padding:4px 8px';
  host.append(hint);
  // every file is listed, all drawn at once (2026-12-09: it used to stop at 600; drawing in batches as the list was
  // scrolled left a letter jump to a far file unreliable in the app's window -- 9,000 short rows draw in a moment)
  const frag = document.createDocumentFragment();
  const rowEls = rows.map((row) => {
    const d = el('div', 'row');
    d.append(el('span', 'nm', row.name));
    if (cur && cur.archive === arc && cur.name === row.name) d.classList.add('sel');
    d.onclick = () => openFile(arc, row.name);
    frag.append(d);
    return d;
  });
  host.append(frag);
  host.onscroll = null;
  // keys on the list (2026-12-09, asked): a letter jumps to the first file starting with it (again: the next one),
  // letters typed quickly jump to that start, arrows / Page Up / Down move, Enter opens. Jumping only highlights.
  host.tabIndex = 0;
  host.style.outline = 'none';
  let kh = -1, buf = '', bufT = null;
  const mark = (k) => {
    if (rowEls[kh]) rowEls[kh].style.boxShadow = '';
    kh = Math.max(0, Math.min(rows.length - 1, k));
    const r = rowEls[kh];
    if (r) { r.style.boxShadow = 'inset 3px 0 0 #e0b25b, inset 0 0 0 1px #4a505c'; r.scrollIntoView({ block: 'nearest' }); }
  };
  const find = (prefix, start) => {
    for (let n = 0; n < rows.length; n++) {
      const idx = (start + n) % rows.length;
      if (rows[idx].name.toLowerCase().startsWith(prefix)) return idx;
    }
    return -1;
  };
  host.onmousedown = () => { setTimeout(() => host.focus(), 0); };
  host.onkeydown = (e) => {
    if (e.target !== host) return;
    if (kh < 0) {
      const sel = cur && cur.archive === arc ? rows.findIndex((x) => x.name === cur.name) : -1;
      kh = sel;
    }
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); mark(kh + (e.key === 'ArrowDown' ? 1 : -1)); }
    else if (e.key === 'PageDown' || e.key === 'PageUp') { e.preventDefault(); mark(kh + (e.key === 'PageDown' ? 15 : -15)); }
    else if (e.key === 'Home' || e.key === 'End') { e.preventDefault(); mark(e.key === 'Home' ? 0 : rows.length - 1); }
    else if (e.key === 'Enter') { e.preventDefault(); if (rows[kh]) openFile(arc, rows[kh].name); }
    else if (e.key.length === 1 && !e.ctrlKey && !e.altKey && !e.metaKey) {
      e.preventDefault();
      clearTimeout(bufT);
      bufT = setTimeout(() => { buf = ''; }, 800);
      const k = e.key.toLowerCase();
      const repeat = buf === k;
      buf = repeat ? k : buf + k;
      let at = find(buf, repeat ? kh + 1 : 0);
      if (at < 0 && buf.length > 1) { buf = k; at = find(k, 0); }      // no file starts so: the new letter alone
      if (at >= 0) mark(at);
    }
  };
}

function sel_remember() { $('#' + PFX + 'Arc').dataset.last = $('#' + PFX + 'Arc').value; }

// ------------------------------------------------------------------ one file
async function openFile(archive, name) {
  if (dirty() && !confirm(`${cur.name} has changes not saved. Open ${name} and lose them?`)) return;
  $('#' + PFX + 'Body').innerHTML = '';
  $('#' + PFX + 'Title').textContent = name;
  const r = await get('ai_logic_file?archive=' + encodeURIComponent(archive) + '&name=' + encodeURIComponent(name));
  if (!r.ok) {
    cur = null;
    $('#' + PFX + 'Info').textContent = r.error_text || 'This file could not be read.';
    return;
  }
  cur = { archive, name, kind: r.kind || 'stateb', doc: r.doc, saved: JSON.stringify(r.doc), actions: r.actions || [],
          action_files: r.action_files || [],
          used_by: r.used_by || [], used_by_states: r.used_by_states || [], text: r.text, textView: false, bricks: bricksMode, bricksPanel: null,
          warnings: r.warnings || [], used_by_enemies: r.used_by_enemies || [], states: r.states || [],
          slots: r.slots || [] };
  $('#' + PFX + 'AddState').textContent = { acttbl: '+ Choice', csv: '+ Name', actb: '+ Action', tbl: '+ Slot' }[cur.kind] || '+ State';
  renderInfo();
  render();
  markDirty();
  for (const d of document.querySelectorAll('#' + PFX + 'List .row')) d.classList.toggle('sel', d.textContent === name);
}

function renderInfo() {
  const info = $('#' + PFX + 'Info');
  info.innerHTML = '';
  if (cur.kind === 'tbl') {
    const en = (cur.used_by_enemies || []).length
      ? 'Given to enemies in ' + cur.used_by_enemies.slice(0, 10).join(', ') + (cur.used_by_enemies.length > 10 ? ' …' : '')
      : 'No enemy list (.enm) in this archive uses it (Showdown bots get theirs from postermultiview.swui: defaultbot, or bigbot for the big characters; another archive may).';
    info.append(el('span', null, `${cur.archive} · behaviour table · ${en}`));
    if ((cur.warnings || []).length) {
      const w = el('div', null, '\u26A0 ' + cur.warnings.join('  ·  '));
      w.style.cssText = 'color:#f2c335;margin-top:3px';
      info.append(w);
    }
    return;
  }
  if (cur.kind === 'acttbl') {
    const st = cur.used_by_states.length
      ? 'Run by ' + cur.used_by_states.slice(0, 12).join(', ') + (cur.used_by_states.length > 12 ? ' …' : '')
      : 'No state file in this archive runs it by name (one in another archive may).';
    info.append(el('span', null, `${cur.archive} · weighted action table, ${cur.doc.weights.length} choices · ${st}`));
    if ((cur.warnings || []).length) {
      const w = el('div', null, '\u26A0 ' + cur.warnings.join('  ·  '));
      w.style.cssText = 'color:#f2c335;margin-top:3px';
      info.append(w);
    }
    return;
  }
  if (cur.kind === 'csv') {
    const st = cur.used_by_states.length
      ? 'Run by ' + cur.used_by_states.slice(0, 12).join(', ') + (cur.used_by_states.length > 12 ? ' …' : '')
      : 'No state file in this archive runs it by name (one in another archive may).';
    info.append(el('span', null, `${cur.archive} · choice table (.csv, 32 equal picks per level) · ${st}`));
    if ((cur.warnings || []).length) {
      const w = el('div', null, '\u26A0 ' + cur.warnings.join('  ·  '));
      w.style.cssText = 'color:#f2c335;margin-top:3px';
      info.append(w);
    }
    return;
  }
  if (cur.kind === 'actb') {
    const st = cur.used_by_states.length
      ? 'Run by ' + cur.used_by_states.slice(0, 12).join(', ') + (cur.used_by_states.length > 12 ? ' …' : '')
      : 'No state file in this archive runs it by name (one in another archive may).';
    info.append(el('span', null, `${cur.archive} · ${cur.doc.actions.length} actions · ${st}`));
    return;
  }
  const used = cur.used_by.length
    ? 'Used by ' + cur.used_by.map((u) => `${u.table} (${u.slot})`).join(', ')
    : 'No behaviour table in this archive names it (one elsewhere may, or a state file reaches it by state name).';
  info.append(el('span', null, `${cur.archive} · ${cur.doc.states.length} states · ${used}`));
}

function datalist(id, values) {
  let dl = document.getElementById(id);
  if (!dl) { dl = el('datalist'); dl.id = id; document.body.append(dl); }
  dl.innerHTML = '';
  for (const v of values) {
    const o = el('option');
    if (Array.isArray(v)) { o.value = v[0]; if (v[1]) o.label = v[1]; } else o.value = v;
    dl.append(o);
  }
  return id;
}

function input(value, width, onchange, title) {
  const i = el('input');
  i.value = value == null ? '' : value;
  i.style.cssText = `width:${width};font:var(--t-mono);font-size:12px`;
  if (title) i.title = title;
  i.oninput = () => { onchange(i.value); markDirty(); };
  return i;
}

// A text box with a ▾ list (2026-12-08): type freely, or open the list (▾, or start typing) to pick; the list filters
// by what is typed. items(): [{v (what goes in the box), label, hint}]. onCommit(text) when a value is picked, Enter
// is pressed or the box is left -- not on every key, so typing a whole number does not redraw the editor midway.
function combo(value, items, width, onCommit, title) {
  const wrap = el('span');
  wrap.style.cssText = 'display:inline-flex;align-items:stretch';
  const i = el('input');
  i.value = value == null ? '' : value;
  i.style.cssText = `width:${width};font:var(--t-mono);font-size:12px;border-top-right-radius:0;border-bottom-right-radius:0`;
  if (title) i.title = title;
  const btn = el('button', 'ghost', '▾');
  btn.type = 'button';
  btn.tabIndex = -1;
  btn.title = 'Pick from the list';
  btn.style.cssText = 'padding:0 6px;font-size:11px;border-top-left-radius:0;border-bottom-left-radius:0;margin-left:-1px';
  wrap.append(i, btn);
  let pop = null, shown = [], hi = -1, last = i.value;
  const commit = () => { if (i.value !== last) { last = i.value; onCommit(i.value); } };
  const outside = (e) => { if (pop && !pop.contains(e.target) && e.target !== i && e.target !== btn) close(); };
  function close() { if (pop) { pop.remove(); pop = null; document.removeEventListener('mousedown', outside, true); } }
  const pick = (k) => { const it = shown[k]; if (!it) return; i.value = it.v; close(); commit(); };
  // every match is in the list, all drawn at once (2026-12-09: batches drawn as the list scrolled left a letter jump to
  // a far name unreliable in the app's window; it used to stop at the first 400 before that)
  let drawn = 0;
  const more = () => {
    const end = shown.length;
    const frag = document.createDocumentFragment();
    for (let k = drawn; k < end; k++) {
      const it = shown[k];
      const r = el('div');
      r.style.cssText = 'padding:3px 8px;cursor:pointer;display:flex;gap:8px;white-space:nowrap' + (k === hi ? ';background:#3a4252' : '');
      r.append(el('span', null, it.label));
      if (it.hint) { const h = el('span', 'muted', it.hint); h.style.cssText = 'margin-left:auto;font-size:10.5px'; r.append(h); }
      r.onmouseenter = () => { r.style.background = '#3a4252'; };
      r.onmouseleave = () => { if (k !== hi) r.style.background = ''; };
      r.onmousedown = (e) => { e.preventDefault(); pick(k); };
      frag.append(r);
    }
    pop.append(frag);
    drawn = end;
  };
  const paint = (filter) => {
    const q = (filter || '').toLowerCase().replace(/"/g, '');
    const all = items();
    shown = q ? all.filter((it) => (it.label + ' ' + it.v + ' ' + (it.hint || '')).toLowerCase().replace(/"/g, '').includes(q)) : all;
    pop.innerHTML = '';
    const head = el('div', 'muted', `${shown.length.toLocaleString()} of ${all.length.toLocaleString()}` + (q ? ` matching "${q}"` : ''));
    head.style.cssText = 'font-size:10.5px;padding:3px 8px;border-bottom:1px solid var(--line);position:sticky;top:0;background:#23262e';
    pop.append(head);
    drawn = 0;
    more();
  };
  const open = (filter) => {
    if (!pop) {
      pop = el('div');
      const rc = i.getBoundingClientRect();
      const below = window.innerHeight - rc.bottom > 260;
      pop.style.cssText = `position:fixed;left:${rc.left}px;${below ? 'top:' + (rc.bottom + 2) : 'bottom:' + (window.innerHeight - rc.top + 2)}px;`
        + `min-width:${Math.max(rc.width + 24, 260)}px;max-width:520px;max-height:300px;overflow:auto;z-index:9999;background:#23262e;`
        + 'border:1px solid #4a505c;border-radius:6px;box-shadow:0 6px 18px rgba(0,0,0,.55);font-size:12px';
      document.body.append(pop);
      document.addEventListener('mousedown', outside, true);
    }
    hi = -1;
    paint(filter);
  };
  const highlight = (k) => {
    const old = pop.children[hi + 1];
    if (old) old.style.background = '';
    hi = k;
    const row = pop.children[hi + 1];
    if (row) { row.style.background = '#3a4252'; row.scrollIntoView({ block: 'nearest' }); }
  };
  // ▾ opens the whole list with the keys on the LIST, not the box (2026-12-08, asked): a letter jumps to the first
  // name starting with it (the same letter again: the next one), letters typed quickly jump to that start ("sur"),
  // arrows move, Enter picks, Esc closes. Only clicking into the box types a name.
  let buf = '', bufT = null;
  const jump = (key) => {
    clearTimeout(bufT);
    bufT = setTimeout(() => { buf = ''; }, 800);
    const k = key.toLowerCase();
    const repeat = buf === k;
    buf = repeat ? k : buf + k;
    const lab = (it) => String(it.label).toLowerCase().replace(/^"/, '');
    const find = (want, start) => {
      for (let n = 0; n < shown.length; n++) {
        const idx = (start + n) % shown.length;
        if (lab(shown[idx]).startsWith(want)) return idx;
      }
      return -1;
    };
    let at = find(buf, repeat ? hi + 1 : 0);
    if (at < 0 && buf.length > 1) { buf = k; at = find(k, 0); }      // nothing starts so: the new letter alone
    if (at >= 0) highlight(at);
  };
  btn.onmousedown = (e) => e.preventDefault();
  btn.onclick = () => {
    if (pop) { close(); return; }
    open('');
    pop.tabIndex = -1;
    pop.style.outline = 'none';
    pop.focus();
    pop.onkeydown = (e) => {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        highlight(Math.max(0, Math.min(shown.length - 1, hi + (e.key === 'ArrowDown' ? 1 : -1))));
      } else if (e.key === 'PageDown' || e.key === 'PageUp') {
        e.preventDefault();
        highlight(Math.max(0, Math.min(shown.length - 1, hi + (e.key === 'PageDown' ? 12 : -12))));
      } else if (e.key === 'Enter') {
        e.preventDefault();
        if (hi >= 0) pick(hi);
      } else if (e.key === 'Escape' || e.key === 'Tab') {
        e.preventDefault();
        close();
      } else if (e.key.length === 1 && !e.ctrlKey && !e.altKey && !e.metaKey) {
        e.preventDefault();
        jump(e.key);
      }
    };
    pop.onblur = () => { setTimeout(() => { if (pop && document.activeElement !== pop && document.activeElement !== i) close(); }, 150); };
    // the whole list, at the value the box holds now
    const at = shown.findIndex((it) => it.v === i.value);
    if (at >= 0) { highlight(at); const row = pop.children[at + 1]; if (row) row.scrollIntoView({ block: 'center' }); }
  };
  i.oninput = () => { $('#' + PFX + 'Dirty').textContent = '● not saved'; open(i.value); };
  i.onkeydown = (e) => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      if (!pop) open('');
      highlight(Math.max(0, Math.min(shown.length - 1, hi + (e.key === 'ArrowDown' ? 1 : -1))));
    } else if (e.key === 'Enter') {
      e.preventDefault();
      if (pop && hi >= 0) pick(hi); else { close(); commit(); }
    } else if (e.key === 'Escape') {
      close();
    }
  };
  i.onblur = () => { setTimeout(() => { if (!pop || document.activeElement !== pop) close(); commit(); }, 150); };
  return wrap;
}

const KIND_HINT = { actb: 'action file', acttbl: 'weighted table', csv: 'choice table' };

function actionItems(quoted) {
  // every action a name can reach (the game's order: .csv, .acttbl, .actb), for Run lines and table cells
  const list = cur.action_files && cur.action_files.length ? cur.action_files : (cur.actions || []).map((n) => [n, 'actb']);
  return list.map(([n, k]) => ({ v: quoted ? `"${n}"` : n, label: n, hint: KIND_HINT[k] || k }));
}

function opLabel(op) {
  const o = opInfo(op);
  return o && o.name ? `${o.name} (${op})` : String(op);
}

let OP_ITEMS = null;
function opItems() {
  // every command: named ones by name (opcode beside), then the rest by number; most used first within each
  if (!OP_ITEMS) {
    const ops = (META.ops || []).slice().sort((a, b) => (!!b.name - !!a.name) || ((b.uses || 0) - (a.uses || 0)));
    OP_ITEMS = ops.map((o) => ({ v: opLabel(o.op), label: o.name ? `${o.name}` : `${o.op}`,
      hint: (o.name ? `${o.op} · ` : 'not named yet · ') + `${(o.uses || 0).toLocaleString()} uses` }));
  }
  return OP_ITEMS;
}

function parseOp(text) {
  const t = String(text || '').trim();
  const m = t.match(/\((\d+)\)\s*$/) || t.match(/^(\d+)$/);
  if (m) return parseInt(m[1], 10);
  const byName = (META.ops || []).filter((o) => o.name && o.name.toLowerCase() === t.toLowerCase());
  return byName.length ? byName[0].op : 0;
}

function num(value, onchange, title) {
  const i = input(value, '56px', (v) => onchange(parseInt(v, 10) || 0), title);
  i.type = 'number';
  return i;
}

function smallBtn(text, title, fn) {
  const b = el('button', 'ghost', text);
  b.title = title;
  b.style.cssText = 'font-size:11px;padding:1px 6px';
  b.onclick = fn;
  return b;
}

function move(arr, i, d) {
  const j = i + d;
  if (j < 0 || j >= arr.length) return;
  [arr[i], arr[j]] = [arr[j], arr[i]];
  render(); markDirty();
}

function render() {
  const body = $('#' + PFX + 'Body');
  body.innerHTML = '';
  if (!cur) return;
  cur.bricks = bricksMode;
  if (cur.bricks && !cur.textView) return renderBricks(body, bricksApi());
  if (cur.textView) {
    const pre = el('pre', null, cur.text || '');
    pre.style.cssText = 'font-size:12px;line-height:1.5;white-space:pre;overflow:auto';
    body.append(pre);
    return;
  }
  if (cur.kind === 'actb') return renderActb(body);
  if (cur.kind === 'acttbl') return renderActtbl(body);
  if (cur.kind === 'csv') return renderCsv(body);
  if (cur.kind === 'tbl') return renderTbl(body);
  const stateNames = cur.doc.states.map((s) => s.name);
  datalist('ailStates', stateNames.concat(stateNames.map((n) => `"${n}"`)));
  datalist('ailActions', cur.actions.map((a) => `"${a}"`));
  cur.doc.states.forEach((st, si) => body.append(renderState(st, si)));
  const help = el('pre', 'muted', COND_HELP);
  help.style.cssText = 'font-size:11px;margin-top:14px;white-space:pre-wrap';
  body.append(help);
}

function bricksApi() {
  // what the Logic Bricks view (aibricks.js) needs from this editor
  const api = {
    cur, get,
    changed: () => { render(); markDirty(); },
    openAction: (ref) => openAction(ref),
    openStateFile: async (arc, name) => { navPush(here()); if (A.showTab) A.showTab('ailogic'); await EDITORS.logic.show(arc, name); },
    opName: (op) => { const o = opInfo(op); return o && o.name; },
    whoInfo,
    stateCard: (si) => (cur.doc.states && cur.doc.states[si] ? renderState(cur.doc.states[si], si) : null),
    actionCard: (ai) => (cur.doc.actions && cur.doc.actions[ai] ? renderAction(cur.doc.actions[ai], ai) : null),
  };
  Object.defineProperty(api, 'panel', { get: () => cur.bricksPanel, set: (v) => { cur.bricksPanel = v; } });
  if (cur.kind === 'stateb') {
    const names = cur.doc.states.map((x) => x.name);
    datalist('ailStates', names.concat(names.map((n) => `"${n}"`)));
    datalist('ailActions', cur.actions.map((a) => `"${a}"`));
  }
  if (cur.kind === 'actb' && META) datalist('ailOps', (META.ops || []).map((o) => [String(o.op), o.name || '']));
  return api;
}

function renderState(st, si) {
  const card = el('div');
  card.style.cssText = 'border:1px solid var(--line);border-radius:6px;margin-bottom:10px;background:var(--bg2)';
  const head = el('div');
  head.style.cssText = 'display:flex;align-items:center;gap:6px;padding:6px 10px;border-bottom:1px solid var(--line)';
  head.append(el('b', null, 'State'), input(st.name, '220px', (v) => { st.name = v; }, 'The state\'s name: "go to" lines elsewhere name it'));
  head.append(el('span', null, ''));
  const sp = el('span'); sp.style.flex = '1'; head.append(sp);
  head.append(smallBtn('+ Event', 'Add an event line (how the character is set up in this state)', () => {
    st.items.push({ kind: 'event', event: 0, params: [] }); render(); markDirty(); }));
  head.append(smallBtn('+ Go to', 'Add a "go to another state when..." line', () => {
    st.items.push({ kind: 'goto', target: '"reset"', when: '1 != 0', priority: 5 }); render(); markDirty(); }));
  head.append(smallBtn('+ Run action', 'Add a "run an action (.actb) when..." line', () => {
    st.items.push({ kind: 'do', action: '"DoNothing"', when: '1 != 0', value: 5 }); render(); markDirty(); }));
  head.append(smallBtn('↑', 'Move the state up', () => move(cur.doc.states, si, -1)));
  head.append(smallBtn('↓', 'Move the state down', () => move(cur.doc.states, si, 1)));
  head.append(smallBtn('✕', 'Delete the state', () => {
    if (confirm(`Delete state ${st.name}?`)) { cur.doc.states.splice(si, 1); render(); markDirty(); } }));
  card.append(head);
  const list = el('div');
  list.style.cssText = 'padding:4px 10px 8px';
  st.items.forEach((it, ii) => list.append(renderItem(st, it, ii)));
  if (!st.items.length) list.append(el('div', 'muted', 'No lines: the character sits in this state doing nothing.'));
  card.append(list);
  return card;
}

function lineFrame(st, ii, label, color) {
  const row = el('div');
  row.style.cssText = 'display:flex;align-items:center;gap:6px;flex-wrap:wrap;padding:4px 0;border-bottom:1px dashed var(--line)';
  const tag = el('span', null, label);
  tag.style.cssText = `min-width:74px;font-size:11px;font-weight:600;color:${color}`;
  row.append(tag);
  const tail = el('span');
  tail.style.cssText = 'margin-left:auto;display:flex;gap:2px';
  tail.append(smallBtn('↑', 'Move up', () => move(st.items, ii, -1)),
    smallBtn('↓', 'Move down', () => move(st.items, ii, 1)),
    smallBtn('✕', 'Delete the line', () => { st.items.splice(ii, 1); render(); markDirty(); }));
  return [row, tail];
}

function whoItems() {
  return WHO_COMMON.map((w) => { const wi = whoInfo(w); return { v: w, label: w, hint: wi ? wi[0] : '' }; });
}

function whoTitle(text) {
  // the whos in a condition, spelled out (for its tooltip)
  const seen = [];
  for (const m of String(text || '').matchAll(/who\d+\((?:[^()"]|"[^"]*")*\)/g)) {
    if (seen.includes(m[0])) continue;
    seen.push(m[0]);
  }
  const lines = seen.map((w) => { const wi = whoInfo(w); return `${w} = ${wi ? wi[0] : '(meaning not known yet)'}`; });
  return lines.length ? '\n\nWho is who here:\n' + lines.join('\n') : '';
}

function condInput(obj, key) {
  const i = input(obj[key], '100%', (v) => { obj[key] = v; i.title = COND_HELP + whoTitle(v); }, COND_HELP + whoTitle(obj[key]));
  i.style.flex = '1 1 360px';
  i.style.minWidth = '260px';
  return i;
}

function renderItem(st, it, ii) {
  if (it.kind === 'goto') {
    const [row, tail] = lineFrame(st, ii, 'GO TO', '#8fc1ff');
    const t = input(it.target, '170px', (v) => { it.target = v; }, 'The state to go to (the game\'s own files write it in quotes)');
    t.setAttribute('list', 'ailStates');
    row.append(t, el('span', 'muted', 'when'), condInput(it, 'when'),
      el('span', 'muted', 'priority'), num(it.priority, (v) => { it.priority = v; }, 'Priority (5 in nearly every shipped line)'), tail);
    return row;
  }
  if (it.kind === 'do') {
    const [row, tail] = lineFrame(st, ii, 'RUN', '#9be29b');
    const a = combo(it.action, () => actionItems(true), '220px', (v) => { it.action = v.trim(); markDirty(); },
      'The action to run, by name in quotes as the game writes it: type it, or pick from the list (▾) -- every action file '
      + '(.actb), weighted table (.acttbl) and choice table (.csv) this file can reach');
    const open = smallBtn('Open', 'Open this action file (.actb) in the editor', () => openAction(it.action));
    row.append(a, open, el('span', 'muted', 'when'), condInput(it, 'when'),
      el('span', 'muted', 'value'), num(it.value, (v) => { it.value = v; }, 'The line\'s number (its order / weight)'), tail);
    return row;
  }
  // event
  const [row, tail] = lineFrame(st, ii, 'EVENT', '#f2c335');
  const sel = el('select');
  sel.style.cssText = 'font-size:12px';
  for (const e of META.events) {
    const o = el('option', null, `${e.type} · ${e.label}`);
    o.value = e.type;
    sel.append(o);
  }
  sel.value = it.event;
  sel.onchange = () => { it.event = parseInt(sel.value, 10); render(); markDirty(); };
  row.append(sel);
  row.append(smallBtn('+ Setting', 'Add a setting (a key and its value) to this event', () => {
    it.params.push({ key: 0, str: '' }); render(); markDirty(); }));
  row.append(tail);
  const box = el('div');
  box.style.cssText = 'width:100%;padding-left:80px;display:flex;flex-direction:column;gap:3px';
  it.params.forEach((p, pi) => {
    const pr = el('div');
    pr.style.cssText = 'display:flex;align-items:center;gap:6px;flex-wrap:wrap';
    const shape = META.shapes[`${it.event}:${p.key}`];
    const label = META.key_labels[`${it.event}:${p.key}`];
    pr.append(el('span', 'muted', 'key'), num(p.key, (v) => { p.key = v; render(); }, 'The setting\'s key number'));
    if (label) pr.append(el('span', null, label));
    if (shape === 'bad') pr.append(el('span', 'bad', 'this key hangs the game on this event type'));
    if (shape === 'n_str_cond') pr.append(num(p.n, (v) => { p.n = v; }, 'Its number'));
    if (shape) pr.append(input(p.str, '200px', (v) => { p.str = v; }, 'Its name (a table, a menu ...)'));
    if (shape === 'str_cond' || shape === 'n_str_cond') {
      if (p.cond == null) p.cond = '1 != 0';
      pr.append(el('span', 'muted', 'when'), condInput(p, 'cond'));
    }
    if (!shape) pr.append(el('span', 'muted', '(a switch: no value)'));
    pr.append(smallBtn('✕', 'Remove the setting', () => { it.params.splice(pi, 1); render(); markDirty(); }));
    box.append(pr);
  });
  row.append(box);
  return row;
}

// ------------------------------------------------------------------ action files (.actb)
const ARG_DEFAULT = { int: '0', float: '0', str: '', vec3: '0, 0, 0', SUBJECT: 'who1(0)', OPERAND: '0', COND: '1 != 0' };
const ARG_HELP = {
  int: 'A whole number', float: 'A number', str: 'A name (a file, an animation, a sound ...)',
  vec3: 'Three numbers: x, y, z', SUBJECT: 'Who: who<kind>(...), e.g. who1(0) (the game\'s own files use it for the character itself)',
  OPERAND: 'A value: a number, a game value, who...prop, name("...")', COND: COND_HELP,
};

function opInfo(op) {
  return (META.ops || []).find((o) => o.op === op) || null;
}

function opTitle(op) {
  const o = opInfo(op);
  if (!o) return `Opcode ${op}: the game has no handler for it -- it reads nothing more and does nothing`;
  const lay = o.layout ? (o.layout.join(', ') || 'nothing') : o.special;
  let t = (o.name ? `${o.name} (opcode ${op}) -- ${o.about}\n` : '')
    + `Opcode ${op}: takes ${lay}.\nUsed ${o.uses.toLocaleString()} times in ${o.files.toLocaleString()} shipped files`;
  if (o.examples && o.examples.length) t += ` (e.g. ${o.examples.join(', ')})`;
  (o.args || []).forEach((vals, i) => { if (vals.length) t += `\n  argument ${i + 1} is often: ${vals.join('  |  ')}`; });
  return t + (o.name ? '' : '\nThis opcode\'s job is not known yet: these hints come from how the shipped files use it.');
}

function renderActb(body) {
  datalist('ailOps', (META.ops || []).map((o) => [String(o.op), o.name || '']));
  cur.doc.actions.forEach((a, ai) => body.append(renderAction(a, ai)));
  const help = el('pre', 'muted', 'An action file is a list of ACTIONS. Each one runs its commands, in order, while its '
    + 'condition holds (acttime is how long the action has run).\nA command is an opcode number and its arguments; hover '
    + 'the number for what the shipped files do with it.\n\n' + COND_HELP);
  help.style.cssText = 'font-size:11px;margin-top:14px;white-space:pre-wrap';
  body.append(help);
}

function renderAction(a, ai) {
  const card = el('div');
  card.style.cssText = 'border:1px solid var(--line);border-radius:6px;margin-bottom:10px;background:var(--bg2)';
  const head = el('div');
  head.style.cssText = 'display:flex;align-items:center;gap:6px;padding:6px 10px;border-bottom:1px solid var(--line);flex-wrap:wrap';
  head.append(el('b', null, `Action ${ai + 1}`));
  head.append(el('span', 'muted', 'name'), input(a.name || '', '160px', (v) => { a.name = v || null; },
    'An optional name for the action (most have none)'));
  const ks = el('select');
  ks.style.fontSize = '12px';
  for (const [v, t] of [['cmds', 'Commands'], ['one', 'A number'], ['none', 'Empty']]) {
    const o = el('option', null, t); o.value = v; ks.append(o);
  }
  ks.value = a.kind;
  ks.title = 'What the action holds: commands run while a condition holds (nearly all), or a single number';
  ks.onchange = () => {
    a.kind = ks.value;
    if (a.kind === 'cmds') { a.when = a.when || '1 != 0'; a.cmds = a.cmds || []; }
    if (a.kind === 'one') a.one = a.one || 0;
    render(); markDirty();
  };
  head.append(ks);
  const sp = el('span'); sp.style.flex = '1'; head.append(sp);
  if (a.kind === 'cmds') {
    head.append(smallBtn('+ Command', 'Add a command (an opcode and its arguments)', () => {
      const v = prompt('Opcode number (1001-1571; the editor fills in the arguments it takes):', '1007');
      if (!v) return;
      const op = parseInt(v, 10);
      const o = opInfo(op);
      const lay = o && o.layout ? o.layout : (o ? [] : []);
      a.cmds.push({ op, args: lay.map((k) => ({ k, v: ARG_DEFAULT[k] })) });
      render(); markDirty();
    }));
  }
  head.append(smallBtn('↑', 'Move the action up', () => move(cur.doc.actions, ai, -1)));
  head.append(smallBtn('↓', 'Move the action down', () => move(cur.doc.actions, ai, 1)));
  head.append(smallBtn('✕', 'Delete the action', () => {
    if (confirm(`Delete action ${ai + 1}?`)) { cur.doc.actions.splice(ai, 1); render(); markDirty(); } }));
  card.append(head);
  const list = el('div');
  list.style.cssText = 'padding:4px 10px 8px';
  if (a.kind === 'cmds') {
    const w = el('div');
    w.style.cssText = 'display:flex;align-items:center;gap:6px;padding:4px 0';
    w.append(el('span', 'muted', 'while'), condInput(a, 'when'));
    list.append(w);
    a.cmds.forEach((c, ci) => list.append(renderCommand(a, c, ci)));
    if (!a.cmds.length) list.append(el('div', 'muted', 'No commands.'));
  } else if (a.kind === 'one') {
    list.append(el('span', 'muted', 'number '), num(a.one, (v) => { a.one = v; }, 'The action\'s number (0-10)'));
  }
  card.append(list);
  return card;
}

function renderCommand(a, c, ci) {
  const row = el('div');
  row.style.cssText = 'display:flex;align-items:center;gap:6px;flex-wrap:wrap;padding:3px 0;border-bottom:1px dashed var(--line)';
  const o = opInfo(c.op);
  // the command by name (its opcode beside it); type a name or a number, or pick from the list
  const opi = combo(opLabel(c.op), opItems, '190px', (v) => {
    const n = parseOp(v);
    if (!n) { render(); return; }
    if (n !== c.op) {
      c.op = n;
      const info = opInfo(n);
      if (info && info.layout) c.args = info.layout.map((k) => ({ k, v: ARG_DEFAULT[k] }));
      else if (!info) c.args = [];
    }
    render(); markDirty();
  }, opTitle(c.op) + '\n\nType a command\'s name or number, or pick from the list (▾).');
  if (o && o.name) opi.querySelector('input').style.color = '#e0b25b';
  const tag = el('span', null, 'cmd');
  tag.style.cssText = 'font-size:11px;font-weight:600;color:#9be29b';
  row.append(tag, opi);
  if (!o) row.append(el('span', 'bad', 'no handler: does nothing'));
  const special = o && !o.layout;
  c.args.forEach((g, gi) => {
    const box = el('span');
    box.style.cssText = 'display:inline-flex;align-items:center;gap:3px';
    if (special) {
      const ks = el('select');
      ks.style.fontSize = '11px';
      for (const k of META.kinds) { const op = el('option', null, k); op.value = k; ks.append(op); }
      ks.value = g.k;
      ks.onchange = () => { g.k = ks.value; g.v = ARG_DEFAULT[g.k]; render(); markDirty(); };
      box.append(ks);
    } else {
      box.append(el('span', 'muted', g.k.toLowerCase()));
    }
    const wide = { COND: '320px', OPERAND: '180px', SUBJECT: '130px', str: '170px', vec3: '150px' }[g.k] || '70px';
    let inp;
    if (c.op === 1015 && g.k === 'str') {
      // Go to action: the actions of this file that have a name
      inp = combo(g.v, () => (cur.doc.actions || []).filter((x) => x.name).map((x, k) => ({ v: `"${x.name}"`, label: x.name,
        hint: `action ${cur.doc.actions.indexOf(x) + 1}` })), '170px', (v) => { g.v = v.trim(); markDirty(); },
        'The action of this file to go to, by its name (in quotes)');
    } else if (g.k === 'SUBJECT') {
      // who: type it, or pick a common one; what it means is shown beside it
      inp = combo(g.v, whoItems, '130px', (v) => { g.v = v.trim(); render(); markDirty(); },
        ARG_HELP.SUBJECT + '\nPick a common one from the list (▾), or type any who.');
    } else {
      inp = input(g.v, wide, (v) => { g.v = v; }, ARG_HELP[g.k]);
    }
    box.append(inp);
    if (g.k === 'SUBJECT') {
      const wi = whoInfo(g.v);
      const lab = el('span', null, wi ? wi[0] : 'meaning not known yet');
      lab.style.cssText = 'font-size:11px;' + (wi ? 'color:#8fc7ff' : 'color:#777');
      lab.title = wi ? wi[1] : 'Nobody has worked out this who yet';
      box.append(lab);
    }
    if (c.op === 1560 && g.k === 'int' && META.hud_commands && META.hud_commands[parseInt(g.v, 10)]) {
      box.append(el('span', 'muted', META.hud_commands[parseInt(g.v, 10)]));
    }
    if (special) box.append(smallBtn('✕', 'Remove this argument', () => { c.args.splice(gi, 1); render(); markDirty(); }));
    row.append(box);
  });
  if (special) {
    row.append(smallBtn('+ arg', 'Add an argument (' + o.special + ')', () => {
      c.args.push({ k: 'int', v: '0' }); render(); markDirty(); }));
    row.append(el('span', 'muted', o.special));
  }
  const tail = el('span');
  tail.style.cssText = 'margin-left:auto;display:flex;gap:2px';
  tail.append(smallBtn('↑', 'Move up', () => move(a.cmds, ci, -1)),
    smallBtn('↓', 'Move down', () => move(a.cmds, ci, 1)),
    smallBtn('✕', 'Delete the command', () => { a.cmds.splice(ci, 1); render(); markDirty(); }));
  row.append(tail);
  return row;
}

// ------------------------------------------------------------------ behaviour tables (.tbl)
function renderTbl(body) {
  datalist('ailStateFiles', cur.states || []);
  datalist('ailSlots', cur.slots || []);
  const lines = cur.doc.lines;
  const tbl = el('div');
  lines.forEach((x, i) => {
    const row = el('div');
    row.style.cssText = 'display:flex;align-items:center;gap:6px;padding:3px 0;border-bottom:1px dashed var(--line)';
    if (x.kind !== 'slot') {
      if (!x.text.trim()) return;
      const t = el('span', 'muted', x.text);
      t.style.cssText = 'font:var(--t-mono);font-size:11px;white-space:pre';
      t.title = 'A comment or a line the game skips: kept as it is';
      row.append(t);
      tbl.append(row);
      return;
    }
    const k = input(x.key, '150px', (v) => { x.key = v; }, 'The slot (StartState, AttackState ... any case)');
    k.setAttribute('list', 'ailSlots');
    const v = input(x.value, '260px', (val) => { x.value = val; }, 'The state file (.stateb) this slot uses, by name');
    v.setAttribute('list', 'ailStateFiles');
    const open = smallBtn('Open', 'Open this state file in AI Logic > State Files', () => openState(x.value));
    row.append(k, v, open);
    if (x.rest && x.rest.trim()) {
      const c = el('span', 'muted', x.rest.trim());
      c.style.cssText = 'font-size:11px';
      c.title = 'The line\'s comment: kept as it is';
      row.append(c);
    }
    const sp = el('span'); sp.style.flex = '1'; row.append(sp);
    row.append(smallBtn('✕', 'Remove this slot line', () => { lines.splice(i, 1); render(); markDirty(); }));
    tbl.append(row);
  });
  body.append(tbl);
  const help = el('pre', 'muted', 'A behaviour table: which state file (.stateb) the character uses for each slot. A level\'s '
    + 'enemy list (.enm) gives an enemy its table (Table <name>); Showdown bots get theirs from multichar.swui.\n'
    + 'The state files of one table make ONE state machine, joined by state names: a "go to" in one file can reach a '
    + 'state in another. Comments (//) and spacing are kept as they are.');
  help.style.cssText = 'font-size:11px;margin-top:14px;white-space:pre-wrap';
  body.append(help);
}

async function openState(ref) {
  const stem = String(ref || '').trim().toLowerCase();
  if (!stem) return;
  for (const arc of [cur && cur.archive, 'SWAT.DAT']) {
    if (!arc) continue;
    const r = await get('ai_logic_list?archive=' + encodeURIComponent(arc) + '&q=' + encodeURIComponent(stem) + '&ext=stateb');
    const hit = (r.rows || []).find((x) => x.name.toLowerCase() === stem + '.stateb');
    if (hit) {
      navPush(here());
      if (A.showTab) A.showTab('ailogic');
      return EDITORS.logic.show(arc, hit.name);
    }
  }
  A.toast(`No ${stem}.stateb in ${cur ? cur.archive + ' or ' : ''}SWAT.DAT.`, 'bad');
}

// ------------------------------------------------------------------ weighted action tables (.acttbl)
function renderActtbl(body) {
  const d = cur.doc;
  datalist('ailActNames', cur.actions || []);
  const n = d.weights.length;
  const top = el('div');
  top.style.cssText = 'display:flex;align-items:center;gap:10px;margin-bottom:8px;flex-wrap:wrap';
  const same = el('label');
  const cb = el('input'); cb.type = 'checkbox'; cb.checked = !!d.same;
  cb.onchange = () => {
    if (cb.checked && !d.rows.every((r) => JSON.stringify(r) === JSON.stringify(d.rows[0]))
        && !confirm('Use the level 0 row for all 16 difficulty levels? The other rows\' names are replaced.')) { cb.checked = false; return; }
    d.same = cb.checked;
    if (d.same) d.rows = d.rows.map(() => d.rows[0].slice());
    render(); markDirty();
  };
  same.append(cb, document.createTextNode(' The same choices at every difficulty level'));
  same.title = 'The game picks one of the 16 rows by the difficulty level (0-15); Showdown always uses level 7, Bounty Hunter mode level 5. '
    + '796 of the 832 shipped tables use one row for all 16';
  top.append(same);
  const tot = d.weights.reduce((a, w) => a + (parseFloat(w) || 0), 0);
  const sum = el('span', Math.abs(tot - 1) > 0.01 ? 'bad' : 'muted', `weights add up to ${Math.round(tot * 1000) / 1000}`
    + (Math.abs(tot - 1) > 0.01 ? ' (should be 1)' : ''));
  top.append(sum);
  body.append(top);
  const tbl = el('table');
  tbl.style.cssText = 'border-collapse:collapse;font-size:12px';
  const head = el('tr');
  head.append(el('th', null, ''));
  for (let c = 0; c < n; c++) {
    const th = el('th');
    th.style.cssText = 'padding:3px;text-align:left';
    const w = input(d.weights[c], '64px', (v) => { d.weights[c] = v; }, 'This choice\'s weight (its chance; the weights should add up to 1)');
    w.onblur = () => render();
    const del = smallBtn('✕', 'Remove this choice (its column)', () => {
      if (n <= 1) return;
      d.weights.splice(c, 1); d.rows.forEach((r) => r.splice(c, 1)); render(); markDirty();
    });
    th.append(el('div', 'muted', `choice ${c + 1}`), w, del);
    head.append(th);
  }
  tbl.append(head);
  const rows = d.same ? [0] : [...Array(16).keys()];
  for (const ri of rows) {
    const tr = el('tr');
    const lab = el('td', 'muted', d.same ? 'every level' : `level ${ri}` + (ri === 7 ? ' (Showdown)' : ri === 5 ? ' (Bounty Hunter)' : ''));
    lab.style.cssText = 'padding:3px 6px;white-space:nowrap';
    lab.title = d.same ? 'One row used at every difficulty level'
      : `Used at difficulty level ${ri}` + (ri === 7 ? '. Showdown always uses this row' : '')
        + (ri === 5 ? '. Bounty Hunter mode always uses this row' : '');
    tr.append(lab);
    for (let c = 0; c < n; c++) {
      const td = el('td');
      td.style.padding = '2px';
      const i = combo(d.rows[ri][c], () => actionItems(false), '150px', (v) => {
        v = v.trim();
        d.rows[ri][c] = v;
        if (d.same) d.rows.forEach((r, k) => { if (k) r[c] = v; });
        markDirty();
      }, 'An action by name: type it, or pick from the list (▾)');
      td.append(i);
      const op = smallBtn('↗', 'Open this action', () => openAction(d.rows[ri][c]));
      td.append(op);
      tr.append(td);
    }
    tbl.append(tr);
  }
  body.append(tbl);
  const help = el('pre', 'muted', 'A weighted action table: when a state runs it, the game picks one choice by its weight '
    + '(a random number, less each weight in turn) from one of the 16 rows, and runs that action (.actb).\n'
    + 'When a state runs a name, the game looks for <name>.csv, then <name>.acttbl, then <name>.actb.');
  help.style.cssText = 'font-size:11px;margin-top:14px;white-space:pre-wrap';
  body.append(help);
}

// ------------------------------------------------------------------ choice tables (.csv: 16 levels x 32 equal picks)
function renderCsv(body) {
  const d = cur.doc;
  datalist('ailActNames', cur.actions || []);
  const top = el('div');
  top.style.cssText = 'display:flex;align-items:center;gap:10px;margin-bottom:8px;flex-wrap:wrap';
  const same = el('label');
  const cb = el('input'); cb.type = 'checkbox'; cb.checked = !!d.same;
  cb.onchange = () => {
    if (cb.checked && !d.levels.every((r) => JSON.stringify(r) === JSON.stringify(d.levels[0]))
        && !confirm('Use the level 0 names for all 16 difficulty levels? The other levels\' names are replaced.')) { cb.checked = false; return; }
    d.same = cb.checked;
    if (d.same) d.levels = d.levels.map(() => JSON.parse(JSON.stringify(d.levels[0])));
    render(); markDirty();
  };
  same.append(cb, document.createTextNode(' The same names at every difficulty level'));
  same.title = 'The game reads the row of the difficulty level (0-15; Showdown always uses level 7, Bounty Hunter mode level 5)';
  top.append(same);
  if (d.extra_lines) top.append(el('span', 'muted', `${d.extra_lines} more lines after the 16th: the game never reads them (kept as they are)`));
  body.append(top);
  const levels = d.same ? [0] : [...Array(16).keys()];
  for (const li of levels) {
    const lv = d.levels[li];
    const card = el('div');
    card.style.cssText = 'display:flex;align-items:flex-start;gap:8px;padding:5px 0;border-bottom:1px dashed var(--line)';
    const tot = lv.reduce((a, e) => a + (parseInt(e.count, 10) || 0), 0);
    const lab = el('div', null, d.same ? 'every level' : `level ${li}` + (li === 7 ? ' (Showdown)' : li === 5 ? ' (Bounty Hunter)' : ''));
    lab.style.cssText = 'min-width:120px;font-size:12px;padding-top:4px';
    const tt = el('div', tot === 32 ? 'muted' : null, `${tot} / 32` + (tot === 32 ? '' : ' (must be 32)'));
    tt.style.cssText = 'font-size:11px' + (tot === 32 ? '' : ';color:#e5534b;font-weight:600');
    tt.title = 'The counts of a level add up to 32 (the game picks one of 32 cells, each the same chance)';
    lab.append(tt);
    card.append(lab);
    const list = el('div');
    list.style.cssText = 'display:flex;flex-wrap:wrap;gap:6px;flex:1';
    lv.forEach((ent, ei) => {
      const box = el('span');
      box.style.cssText = 'display:inline-flex;align-items:center;gap:3px;border:1px solid var(--line);border-radius:5px;padding:2px 4px;background:var(--bg2)';
      const nm = combo(ent.name, () => actionItems(false), '150px', (v) => { ent.name = v.trim(); markDirty(); },
        'An action by name (.actb, .acttbl or another .csv table): type it, or pick from the list (▾)');
      const cnt = input(ent.count, '44px', (v) => { ent.count = parseInt(v, 10) || 0; }, 'How many of the 32 cells give this name');
      cnt.type = 'number'; cnt.min = '0'; cnt.max = '32';
      cnt.onblur = () => render();
      const pct = el('span', 'muted', `${Math.round((parseInt(ent.count, 10) || 0) / 32 * 1000) / 10}%`);
      pct.style.fontSize = '11px';
      box.append(nm, el('span', 'muted', '×'), cnt, pct,
        smallBtn('↗', 'Open this action', () => openAction(ent.name)),
        smallBtn('✕', 'Take this name out of the level', () => { lv.splice(ei, 1); render(); markDirty(); }));
      list.append(box);
    });
    list.append(smallBtn('+ name', 'Add a name to this level (give it a count; the level must add up to 32)', () => {
      lv.push({ name: 'DoNothing', count: Math.max(0, 32 - tot) }); render(); markDirty(); }));
    card.append(list);
    body.append(card);
  }
  const help = el('pre', 'muted', 'A choice table (.csv): when a state runs it, the game takes the row of the difficulty level and picks '
    + 'one of its 32 cells at random, each the same chance, and runs that action. A name\'s chance is its count out of 32.\n'
    + 'When a state runs a name, the game looks for <name>.csv first, then <name>.acttbl, then <name>.actb.');
  help.style.cssText = 'font-size:11px;margin-top:14px;white-space:pre-wrap';
  body.append(help);
}

async function openAction(ref) {
  const stem = String(ref || '').replace(/^"|"$/g, '').trim();
  if (!stem) return;
  const want = stem.toLowerCase() + '.actb';
  for (const arc of [cur && cur.archive, 'SWAT.DAT']) {
    if (!arc) continue;
    // the game's order: <name>.csv, then <name>.acttbl (both listed in Action Tables), then <name>.actb
    const q = '&q=' + encodeURIComponent(stem.toLowerCase());
    const t = await get('ai_logic_list?archive=' + encodeURIComponent(arc) + q + '&ext=acttbl');
    const tt = (t.rows || []).find((x) => x.name.toLowerCase() === stem.toLowerCase() + '.csv')
      || (t.rows || []).find((x) => x.name.toLowerCase() === stem.toLowerCase() + '.acttbl');
    if (tt) {
      navPush(here());
      if (A.showTab) A.showTab('aiacttbl');
      return EDITORS.acttbl.show(arc, tt.name);
    }
    const r = await get('ai_logic_list?archive=' + encodeURIComponent(arc) + q + '&ext=actb');
    const hit = (r.rows || []).find((x) => x.name.toLowerCase() === want);
    if (hit) {
      navPush(here());
      if (A.showTab) A.showTab('aiaction');
      return EDITORS.action.show(arc, hit.name);
    }
  }
  A.toast(`No ${stem}.csv, ${stem}.acttbl or ${want} in ${cur ? cur.archive + ' or ' : ''}SWAT.DAT.`, 'bad');
}

async function show(arc, name, scroll) {
  await initPanel();
  $('#' + PFX + 'Arc').value = arc;
  await loadList();
  await openFile(arc, name);
  if (scroll != null) {
    const body = $('#' + PFX + 'Body');
    requestAnimationFrame(() => { body.scrollTop = scroll; const sc = body.closest('.scroll') || body.parentElement; if (sc) sc.scrollTop = scroll; });
  }
}

function here() {
  // where this editor is now, for Back
  if (!cur) return null;
  const body = $('#' + PFX + 'Body');
  const sc = body.scrollTop || (body.parentElement && body.parentElement.scrollTop) || 0;
  return { key: EDITOR_OF[PFX], archive: cur.archive, name: cur.name, scroll: sc };
}

// ------------------------------------------------------------------ actions
async function check() {
  if (!cur) return;
  const r = await post('ai_logic_check', { doc: cur.doc, name: cur.name, archive: cur.archive });
  if (r.ok) A.toast(`${cur.name}: every line reads (${r.size} bytes).`
    + ((r.warnings || []).length ? '\n\u26A0 ' + r.warnings.join('\n\u26A0 ') : ''), (r.warnings || []).length ? 'bad' : 'good');
  else showProblems(r.problems || [r.error_text]);
  return r;
}

function showProblems(probs) {
  A.toast('Not saved:\n' + probs.slice(0, 6).join('\n') + (probs.length > 6 ? `\n… ${probs.length - 6} more` : ''), 'bad');
}

async function save() {
  if (!cur) return;
  const r = await post('ai_logic_save', { archive: cur.archive, name: cur.name, doc: cur.doc });
  if (!r.ok) return showProblems(r.problems || [r.error_text || 'not saved']);
  cur.saved = JSON.stringify(cur.doc);
  markDirty();
  A.toast(`${cur.name} saved (${r.side === 'xbox' ? 'Xbox side' : 'PS2 working disc'}).`
    + ((r.warnings || []).length ? '\n\u26A0 ' + r.warnings.join('\n\u26A0 ') : ''), 'good');
  if (cur.kind === 'acttbl' || cur.kind === 'csv') { cur.warnings = r.warnings || []; renderInfo(); }
  if (window.rdrRefreshSides) window.rdrRefreshSides();
  const f = await get('ai_logic_file?archive=' + encodeURIComponent(cur.archive) + '&name=' + encodeURIComponent(cur.name));
  if (f.ok) { cur.text = f.text; cur.used_by = f.used_by || []; renderInfo(); }
}

async function newFile() {
  const arc = $('#' + PFX + 'Arc').value;
  if (!arc) return;
  const ext = kind();
  const what = { actb: ['action file', 'mybot_action.actb'], acttbl: ['action table', 'mybot_choices.acttbl'],
                 tbl: ['logic table', 'mybot.tbl'], stateb: ['state file', 'mybot_start.stateb'] }[ext];
  const ask = ext === 'acttbl' ? `New action table in ${arc}: a name ending .acttbl (weighted choices) or .csv (32 equal picks per level):`
    : `New ${what[0]} in ${arc} (a name ending .${ext}):`;
  let name = prompt(ask, what[1]);
  const okExt = ext === 'acttbl' ? ['.acttbl', '.csv'] : ['.' + ext];
  if (name && !okExt.some((x) => name.toLowerCase().endsWith(x))) name = name.replace(/\.[a-z]+$/i, '') + '.' + ext;
  if (!name) return;
  const newKind = name.toLowerCase().endsWith('.csv') ? 'csv' : ext;
  const copy = cur && cur.kind === newKind && confirm(`Start it as a copy of ${cur.name}? (Cancel: a blank file)`);
  const r = await post('ai_logic_new', { archive: arc, name, copy_of: copy ? cur.name : null });
  if (!r.ok) return A.toast(r.error_text || 'Not made', 'bad');
  A.toast(r.note || 'Made.', 'good');
  await loadArchives();
  $('#' + PFX + 'Arc').value = arc;
  await loadList();
  await openFile(arc, r.name);
}

function wire() {
  if (wired) return;
  wired = true;
  $('#' + PFX + 'Arc').onchange = () => loadList();
  let t = null;
  $('#' + PFX + 'Filter').oninput = () => { clearTimeout(t); t = setTimeout(loadList, 200); };
  $('#' + PFX + 'New').onclick = newFile;
  $('#' + PFX + 'Check').onclick = check;
  $('#' + PFX + 'Save').onclick = save;
  $('#' + PFX + 'Revert').onclick = () => { if (cur) { cur.doc = JSON.parse(cur.saved); render(); markDirty(); } };
  $('#' + PFX + 'View').onclick = () => {
    if (!cur) return;
    cur.textView = !cur.textView;
    $('#' + PFX + 'View').textContent = cur.textView ? 'Editor view' : 'Text view';
    render();
  };
  const back = $('#' + PFX + 'Back');
  if (back) back.onclick = () => navBack();
  navButtons();
  const bb = $('#' + PFX + 'Bricks');
  if (bb) {
    bb.onclick = () => {
      bricksMode = !bricksMode;
      for (const id of ['ailBricks', 'aitbBricks', 'aiaBricks', 'aiatBricks']) {
        const x = document.getElementById(id);
        if (x) x.textContent = bricksMode ? 'List view' : 'Bricks';
      }
      bb.classList.toggle('primary', false);
      if (!cur) return;
      cur.bricks = bricksMode;
      cur.textView = false;
      $('#' + PFX + 'View').textContent = 'Text view';
      render();
    };
  }
  $('#' + PFX + 'AddState').onclick = () => {
    if (!cur) return;
    if (cur.kind === 'tbl') {
      cur.doc.lines.push({ kind: 'slot', pre: '', key: 'UniversalState', sep: ':     ', value: 'completely_inactive_start', rest: '' });
      render(); markDirty(); return;
    }
    if (cur.kind === 'csv') {
      const lv = cur.doc.same ? [cur.doc.levels[0]] : cur.doc.levels;
      lv.forEach((l) => l.push({ name: 'DoNothing', count: 0 }));
      if (cur.doc.same) cur.doc.levels = cur.doc.levels.map(() => JSON.parse(JSON.stringify(cur.doc.levels[0])));
      render(); markDirty(); return;
    }
    if (cur.kind === 'acttbl') {
      cur.doc.weights.push('0');
      cur.doc.rows.forEach((r) => r.push('DoNothing'));
      render(); markDirty(); return;
    }
    if (cur.kind === 'actb') {
      cur.doc.actions.push({ name: null, head: [], kind: 'cmds', when: '1 != 0', cmds: [] });
      render(); markDirty(); return;
    }
    cur.doc.states.push({ name: 'newstate', items: [{ kind: 'event', event: 0, params: [] }] });
    render(); markDirty();
  };
  window.addEventListener('beforeunload', (e) => { if (dirty()) { e.preventDefault(); e.returnValue = ''; } });
}

async function initPanel() {
  wire();
  if (!META) META = await get('ai_logic_meta');
  if (!$('#' + PFX + 'Arc').options.length) await loadArchives();
}

return { initPanel, show };
}

export function init(bridge) {
  A = bridge;
  EDITORS = { logic: createEditor('ail', 'stateb'), tbl: createEditor('aitb', 'tbl'),
              action: createEditor('aia', 'actb'), acttbl: createEditor('aiat', 'acttbl') };
  const inAi = () => Object.values(PANEL_OF).includes(CUR_PANEL);
  window.addEventListener('mouseup', (e) => { if (e.button === 3 && inAi()) { e.preventDefault(); navBack(); } });
  window.addEventListener('mousedown', (e) => { if (e.button === 3 && inAi()) e.preventDefault(); });
  window.addEventListener('keydown', (e) => {
    if (e.altKey && e.key === 'ArrowLeft' && inAi()) { e.preventDefault(); navBack(); }
  });
  // other pages open a file here (the 3D editor's Real spawns: "when they appear", 2026-12-18)
  A.openStateFile = async (arc, name) => { if (A.showTab) A.showTab('ailogic'); await EDITORS.logic.show(arc, name); };
  A.openActionFile = async (arc, name) => { if (A.showTab) A.showTab('aiaction'); await EDITORS.action.show(arc, name); };
  onPanel((panel) => {
    CUR_PANEL = panel;
    if (panel === 'ailogic') EDITORS.logic.initPanel();
    if (panel === 'ailtables') EDITORS.tbl.initPanel();
    if (panel === 'aiaction') EDITORS.action.initPanel();
    if (panel === 'aiacttbl') EDITORS.acttbl.initPanel();
  });
}
