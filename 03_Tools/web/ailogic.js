// ailogic.js — LOGIC ▸ AI Logic: the .stateb state machines (rdrstudio/ailogic.py, stateb.py; 2026-12-06).
//
// A state file is a list of named STATES; each state holds lines the game reads in order:
//   event     how the character is set up while in the state (type 1: fire / accuracy / body-region tables ...)
//   go to     move to another state when a condition holds (priority 5 in nearly every shipped file)
//   run       run an action (.actb) when a condition holds
// A behaviour table (.tbl) names several state files; together they make ONE machine joined by state names.
// Both games use the same files: an edit goes where every edit goes for the game picked (Game: PS2 / Xbox).

import { onPanel } from './transfer.js';

let A = null;
let META = null;
let EDITORS = {};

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
    const n = kind() === 'actb' ? row.actb : row.count;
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
  const hint = el('p', 'muted', `${rows.length.toLocaleString()} ${kind() === 'actb' ? 'action' : 'state'} files` + (rows.length > 600 ? ' (first 600 shown: type in the filter)' : ''));
  hint.style.cssText = 'font-size:11px;padding:4px 8px';
  host.append(hint);
  for (const row of rows.slice(0, 600)) {
    const d = el('div', 'row');
    d.append(el('span', 'nm', row.name));
    if (cur && cur.archive === arc && cur.name === row.name) d.classList.add('sel');
    d.onclick = () => openFile(arc, row.name);
    host.append(d);
  }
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
          used_by: r.used_by || [], used_by_states: r.used_by_states || [], text: r.text, textView: false };
  $('#' + PFX + 'AddState').textContent = cur.kind === 'actb' ? '+ Action' : '+ State';
  renderInfo();
  render();
  markDirty();
  for (const d of document.querySelectorAll('#' + PFX + 'List .row')) d.classList.toggle('sel', d.textContent === name);
}

function renderInfo() {
  const info = $('#' + PFX + 'Info');
  info.innerHTML = '';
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
  for (const v of values) { const o = el('option'); o.value = v; dl.append(o); }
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
  if (cur.textView) {
    const pre = el('pre', null, cur.text || '');
    pre.style.cssText = 'font-size:12px;line-height:1.5;white-space:pre;overflow:auto';
    body.append(pre);
    return;
  }
  if (cur.kind === 'actb') return renderActb(body);
  const stateNames = cur.doc.states.map((s) => s.name);
  datalist('ailStates', stateNames.concat(stateNames.map((n) => `"${n}"`)));
  datalist('ailActions', cur.actions.map((a) => `"${a}"`));
  cur.doc.states.forEach((st, si) => body.append(renderState(st, si)));
  const help = el('pre', 'muted', COND_HELP);
  help.style.cssText = 'font-size:11px;margin-top:14px;white-space:pre-wrap';
  body.append(help);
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

function condInput(obj, key) {
  const i = input(obj[key], '100%', (v) => { obj[key] = v; }, COND_HELP);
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
    const a = input(it.action, '200px', (v) => { it.action = v; }, 'The action to run: an .actb (or .acttbl) by name, in quotes as the game writes it');
    a.setAttribute('list', 'ailActions');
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
  let t = `Opcode ${op}: takes ${lay}.\nUsed ${o.uses.toLocaleString()} times in ${o.files.toLocaleString()} shipped files`;
  if (o.examples && o.examples.length) t += ` (e.g. ${o.examples.join(', ')})`;
  (o.args || []).forEach((vals, i) => { if (vals.length) t += `\n  argument ${i + 1} is often: ${vals.join('  |  ')}`; });
  return t + '\nThe opcodes have no names anywhere on the disc: these hints come from how the shipped files use them.';
}

function renderActb(body) {
  datalist('ailOps', (META.ops || []).map((o) => String(o.op)));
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
  const opi = input(c.op, '64px', (v) => {
    const n = parseInt(v, 10);
    if (!n) return;
    c.op = n;
    const info = opInfo(n);
    if (info && info.layout) c.args = info.layout.map((k) => ({ k, v: ARG_DEFAULT[k] }));
    else if (!info) c.args = [];
    render();
  }, opTitle(c.op));
  opi.setAttribute('list', 'ailOps');
  const tag = el('span', null, 'op');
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
    const inp = input(g.v, wide, (v) => { g.v = v; }, ARG_HELP[g.k]);
    box.append(inp);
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

async function openAction(ref) {
  const stem = String(ref || '').replace(/^"|"$/g, '').trim();
  if (!stem) return;
  const want = stem.toLowerCase() + '.actb';
  for (const arc of [cur && cur.archive, 'SWAT.DAT']) {
    if (!arc) continue;
    const r = await get('ai_logic_list?archive=' + encodeURIComponent(arc) + '&q=' + encodeURIComponent(stem.toLowerCase())
      + '&ext=actb');
    const hit = (r.rows || []).find((x) => x.name.toLowerCase() === want);
    if (hit) {
      if (A.showTab) A.showTab('aiaction');
      return EDITORS.action.show(arc, hit.name);
    }
  }
  A.toast(`No ${want} in ${cur ? cur.archive + ' or ' : ''}SWAT.DAT (it may be an .acttbl, which the editor does not read yet).`, 'bad');
}

async function show(arc, name) {
  await initPanel();
  $('#' + PFX + 'Arc').value = arc;
  await loadList();
  return openFile(arc, name);
}

// ------------------------------------------------------------------ actions
async function check() {
  if (!cur) return;
  const r = await post('ai_logic_check', { doc: cur.doc, name: cur.name });
  if (r.ok) A.toast(`${cur.name}: every line reads (${r.size} bytes).`, 'good');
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
  A.toast(`${cur.name} saved (${r.side === 'xbox' ? 'Xbox side' : 'PS2 working disc'}).`, 'good');
  if (window.rdrRefreshSides) window.rdrRefreshSides();
  const f = await get('ai_logic_file?archive=' + encodeURIComponent(cur.archive) + '&name=' + encodeURIComponent(cur.name));
  if (f.ok) { cur.text = f.text; cur.used_by = f.used_by || []; renderInfo(); }
}

async function newFile() {
  const arc = $('#' + PFX + 'Arc').value;
  if (!arc) return;
  const ext = kind();
  const name = prompt(ext === 'actb'
    ? `New action file in ${arc} (a name ending .actb, e.g. mybot_wave.actb):`
    : `New state file in ${arc} (a name ending .stateb, e.g. mybot_start.stateb):`,
  ext === 'actb' ? 'mybot_action.actb' : 'mybot_start.stateb');
  if (!name) return;
  const copy = cur && cur.kind === ext && confirm(`Start it as a copy of ${cur.name}? (Cancel: a blank file)`);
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
  $('#' + PFX + 'AddState').onclick = () => {
    if (!cur) return;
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
  EDITORS = { logic: createEditor('ail', 'stateb'), action: createEditor('aia', 'actb') };
  onPanel((panel) => {
    if (panel === 'ailogic') EDITORS.logic.initPanel();
    if (panel === 'aiaction') EDITORS.action.initPanel();
  });
}
