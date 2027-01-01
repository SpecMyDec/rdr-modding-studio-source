// logic.js — THE THREE READ-FIRST LOGIC WORKSPACES.
//
// LOGIC ▸ Behaviour  the AI condition vocabulary. The route has served it
//                    since it was written and no button ever called it.
// LOGIC ▸ Links      the doors that join levels. This IS the queued area-link
//                    graph, and the graph and the table read the same route.
// LOGIC ▸ Scripting  mission scripts. Ships READ-ONLY, at rung inferred,
//                    because the action opcodes have no names on the disc.

import { call, notBuilt, renderProblem, renderPlan, waiting, rungBadge,
         onPanel, el } from './transfer.js';

let A = null;

// ------------------------------------------------------ LOGIC ▸ Behaviour

let vocab = null;

async function initBehaviour() {
  const body = document.querySelector('#aivBody');
  if (!body || body.dataset.wired) return;
  body.dataset.wired = '1';
  const stop = waiting(body, 'Reading the AI vocabulary…');
  try { vocab = await A.api('aivocab'); }
  catch (e) { stop(); return body.append(el('p', 'muted', e.message)); }
  stop();

  const stats = document.querySelector('#aivStats');
  stats.innerHTML = '';
  // Numbers straight off the route, not from a document: the design note said
  // 257 conditions and the running server says 247.
  // These two arrive as LISTS, not counts. Printing the list where a number
  // belongs put 39 comma-separated names into a table cell.
  const many = (v) => (Array.isArray(v) ? v.length : v);
  const rows = [
    ['Conditions named', vocab.count, null],
    ['With no name on the disc', many(vocab.unnamed_ids),
     Array.isArray(vocab.unnamed_ids) ? vocab.unnamed_ids.join(', ') : null],
    ['Never used by any file', many(vocab.never_used),
     Array.isArray(vocab.never_used) ? vocab.never_used.join(', ') : null],
    ['Action opcodes', `${vocab.action_min}–${vocab.action_max}`, null],
    ['Action names on the disc', vocab.action_names_available ? 'yes' : 'none', null],
  ];
  const t = el('table');
  for (const [k, v, detail] of rows) {
    const tr = el('tr');
    const vd = el('td', null, String(v));
    if (detail) vd.title = detail;
    tr.append(el('td', 'muted', k), vd);
    t.append(tr);
  }
  stats.append(t);

  const render = () => {
    const q = (document.querySelector('#aivFilter').value || '').toLowerCase();
    body.innerHTML = '';
    const head = el('div');
    head.style.cssText = 'display:flex;align-items:center;gap:8px;margin-bottom:8px';
    head.append(el('b', null, 'What the AI can test'));
    body.append(head);
    const tab = el('table');
    tab.style.width = '100%';
    const hr = el('tr');
    for (const h of ['Condition', 'id', 'Scope', 'Files that use it'])
      hr.append(el('th', 'muted', h));
    tab.append(hr);
    let n = 0;
    for (const c of vocab.conditions || []) {
      if (q && !String(c.name).toLowerCase().includes(q)) continue;
      const tr = el('tr');
      tr.append(el('td', null, c.name),
                el('td', 'muted', String(c.id)),
                el('td', 'muted', c.scope || ''),
                el('td', c.unused ? 'muted' : '',
                   c.unused ? 'never used' : String(c.shipped_files)));
      tab.append(tr);
      n++;
    }
    body.append(tab);
    if (!n) body.append(el('p', 'muted', 'Nothing matches that.'));
  };
  document.querySelector('#aivFilter').oninput = render;
  render();
}

// ----------------------------------------------------------- LOGIC ▸ Links

let linksData = null;
var subDoorsData = null;   // the archive's doors between sub areas (the graph draws the chain from them)
var subDoorPicks = null;   // characters and weapons for the door pickers
// an area's name as the game shows it (its .sub DisplayName), else lvl_x -> X
function subAreaName(lv) {
  const t = (linksData?.doors || []).find((x) => (x.level || '').toLowerCase() === (lv || '').toLowerCase());
  if (t && t.display) return String(t.display).replace(/_/g, ' ');
  const b = String(lv || '').replace(/^lvl_/i, '');
  return b.charAt(0).toUpperCase() + b.slice(1);
}

async function initLinks() {
  const sel = document.querySelector('#linkArc');
  if (!sel) return;
  if (sel.dataset.wired) {
    // Follow the loaded level on re-entry unless the user picked one here.
    if (!sel.dataset.userPick && A.level
        && sel.value !== A.level.archive
        && [...sel.options].some((o) => o.value === A.level.archive)) {
      sel.value = A.level.archive;
      sel.dataset.rerender = '1';
      sel.dispatchEvent(new Event('change'));
      return;
    }
    // read again on every visit: a door added in the level editor did not show here until another level was picked
    // (2026-12-10)
    load();
    return;
  }
  try {
    const arcs = await A.api('archives');
    for (const a of arcs.archives || arcs || []) {
      const name = a.archive || a.name || a;
      if (!/^LVLS_/.test(name)) continue;
      const o = el('option', null, name);
      o.value = name;
      sel.append(o);
    }
  } catch {
    // Unwired on failure so the next visit retries -- the flag used to be set
    // before the await, which left a dead picker for the whole session.
    return;
  }
  sel.dataset.wired = '1';
  if (A.level && [...sel.options].some((o) => o.value === A.level.archive))
    sel.value = A.level.archive;

  const tableBtn = document.querySelector('#linkViewTable');
  const graphBtn = document.querySelector('#linkViewGraph');
  const setView = (which) => {
    tableBtn.classList.toggle('on', which === 'table');
    graphBtn.classList.toggle('on', which === 'graph');
    document.querySelector('#linkBody').style.display = which === 'table' ? '' : 'none';
    document.querySelector('#linkGraph').style.display = which === 'graph' ? '' : 'none';
    if (which === 'graph') renderGraph();
  };
  tableBtn.onclick = () => setView('table');
  graphBtn.onclick = () => setView('graph');

  sel.onchange = () => {
    if (sel.dataset.rerender) delete sel.dataset.rerender;
    else sel.dataset.userPick = '1';
    load();
  };
  load();
}

// The level's own end (2026-12-10): op1428 in its scripts ends it by itself; unticked, only its level exits end it.
async function loadAutoEnd(arc) {
  const box = document.querySelector('#linkAutoEnd');
  const note = document.querySelector('#linkAutoEndNote');
  if (!box) return;
  box.disabled = true;
  note.textContent = 'Reading how this level ends\u2026';
  const r = await call('level_auto_end', 'POST', { archive: arc });
  if (document.querySelector('#linkArc').value !== arc) return;
  if (!r || r.ok === false) { note.textContent = (r && r.error_text) || ''; return; }
  box.checked = !!r.on;
  box.disabled = false;
  const hintRow = document.querySelector('#linkHintRow');
  const hint = document.querySelector('#linkHint');
  if (hintRow) {
    hintRow.style.display = r.on ? 'none' : '';
    hint.value = r.hint || '';
    const lockBox = document.querySelector('#linkExitLock');
    lockBox.checked = !!r.exits_locked;
    lockBox.onchange = async () => {
      lockBox.disabled = true;
      const w = await call('level_auto_end', 'POST', { archive: arc, on: false, hint: hint.value, lock: lockBox.checked });
      lockBox.disabled = false;
      if (!w || w.ok === false) A.toast((w && w.error_text) || 'Not changed', 'bad');
      else A.toast(lockBox.checked ? 'Its Level exits now open only after the level’s own end.' : 'Its Level exits work from the start again.', 'good');
      A.refreshHistory();
      loadAutoEnd(arc);
    };
    document.querySelector('#linkHintSave').onclick = async () => {
      const w = await call('level_auto_end', 'POST', { archive: arc, on: false, hint: hint.value, lock: lockBox.checked });
      if (!w || w.ok === false) A.toast((w && w.error_text) || 'Not changed', 'bad');
      else A.toast(hint.value.trim() ? 'Hint saved: after the level’s end it shows in the main level, every 2 minutes.' : 'Hint taken out.', 'good');
      A.refreshHistory();
      loadAutoEnd(arc);
    };
  }
  note.textContent = r.on
    ? `It ends by itself (${r.files.length} of its scripts end it). Untick: it ends only at a Level exit.`
    : `It ends only at a Level exit (3D editor \u203a Add \u203a Level exit) -- ${r.off_files.length} of its own ends are off.`;
  box.onchange = async () => {
    box.disabled = true;
    const w = await call('level_auto_end', 'POST', { archive: arc, on: box.checked,
      hint: (document.querySelector('#linkHint') || {}).value || '' });
    if (!w || w.ok === false) A.toast((w && w.error_text) || 'Not changed', 'bad');
    else A.toast(box.checked ? `The level ends by itself again (${w.changed.length} scripts back as the game has them).`
      : `The level no longer ends by itself (${w.changed.length} scripts changed): only a Level exit ends it.`, 'good');
    A.refreshHistory();
    loadAutoEnd(arc);
  };
}

// The sub area levels brought into this archive (2026-12-09): each with its files and doors, Remove takes its files
// out of the mod (Build then takes them off the game); Add brings another level's files in.
async function loadAdded(arc) {
  const host = document.querySelector('#linkAdded');
  if (!host) return;
  host.textContent = 'Reading\u2026';
  const r = await call('door_levels', 'POST', { archive: arc });
  if (document.querySelector('#linkArc').value !== arc) return;
  host.innerHTML = '';
  if (!r || r.ok === false) { host.textContent = (r && r.error_text) || ''; return; }
  document.querySelector('#linkAddedCount').textContent = r.levels.length;
  if (!r.levels.length) host.append(el('div', 'muted', 'None: this archive has only its own levels.'));
  for (const lv of r.levels) {
    const row = el('div');
    row.style.cssText = 'display:flex;gap:6px;align-items:center;margin:3px 0';
    const txt = el('span', null, lv.level);
    txt.style.flex = '1';
    txt.title = `From ${lv.home || '?'}: ${lv.files} files in your mod; ${lv.doors} door(s) here go to it`;
    row.append(txt, el('span', 'muted', `${lv.files} files \u00b7 ${lv.doors} door${lv.doors === 1 ? '' : 's'}`));
    const rm = el('button', 'small', 'Remove');
    rm.title = 'Take this level\u2019s files out of this archive (files another added level needs stay)';
    rm.onclick = async () => {
      if (!confirm(`Remove ${lv.level} from ${arc.split('/').pop()}?\n\nIts ${lv.files} files leave your mod folder `
        + '(not undone by Ctrl+Z; Add brings them in again). Build then takes them off the game.'
        + (lv.doors ? `\n\n${lv.doors} door(s) here still go to it: take them out first, or they lead nowhere.` : ''))) return;
      const w = await call('door_levels', 'POST', { archive: arc, remove: lv.level });
      if (!w || w.ok === false) return A.toast((w && w.error_text) || 'Not removed', 'bad');
      A.toast(`${lv.level}: ${w.removed} files taken out of your mod. Build puts the change on the game.`, 'good');
      if (A.levelFilesChanged) A.levelFilesChanged(arc);
      loadAdded(arc);
    };
    row.append(rm);
    host.append(row);
  }
  // Add: any single player level from another archive
  const add = el('div');
  add.style.cssText = 'display:flex;gap:6px;align-items:center;margin-top:8px';
  const sel = document.createElement('select');
  sel.style.cssText = 'flex:1;min-width:0;font-size:12px';
  const have = new Set(r.levels.map((x) => x.level.toLowerCase()));
  const opts = (linksData?.destinations || []).filter((t) => t.archive
    && t.archive.toUpperCase() !== arc.toUpperCase() && !have.has(String(t.level).toLowerCase()));
  sel.append(el('option', null, opts.length ? 'Add a level\u2026' : 'No other levels to add'));
  for (const t of opts) {
    const o = el('option', null, `${t.display} (${t.level})`);
    o.value = t.level;
    sel.append(o);
  }
  const go = el('button', 'small', 'Add');
  go.onclick = async () => {
    const lvName = sel.value;
    if (!opts.find((t) => t.level === lvName)) return;
    const pre = await call('door_bring_level', 'POST', { archive: arc, level: lvName, dry: true });
    if (pre.error_text) return A.toast(pre.error_text, 'bad');
    if (pre.already) return A.toast(`${lvName} is already in ${arc.split('/').pop()}.`, 'warn');
    if (!confirm(`Bring ${lvName} into ${arc.split('/').pop()}? (${pre.files} files from ${pre.source} into your mod)`
      + (pre.warn ? '\n\n' + pre.warn : '') + '\n\nThen give it a door: Level > 3D editor > Add > Door to another area.')) return;
    const w = await call('door_bring_level', 'POST', { archive: arc, level: lvName });
    if (w.error_text) return A.toast(w.error_text, 'bad');
    A.toast(`${lvName} brought in (${w.files} files). Build puts it on the game.`, 'good');
    if (A.levelFilesChanged) A.levelFilesChanged(arc);
    load();
  };
  add.append(sel, go);
  host.append(add);
}

// "The door appears when": the conditions of a door between sub areas (2026-12-15) -- a character (or the player) has been
// in one of their AI's states, a flag is set. All of them; each counts once it has happened. The lists come from the
// level's own files (subdoors.py cond_choices), read when the part is opened.
const doorCondChoices = {};
function doorConditions(arc, d, setOpt) {
  const box = document.createElement('details');
  box.style.cssText = 'margin-top:5px';
  const sum = document.createElement('summary');
  sum.style.cssText = 'cursor:pointer';
  const list = el('div');
  const addRow = el('div');
  addRow.style.cssText = 'display:flex;gap:6px;align-items:center;margin-top:4px;flex-wrap:wrap';
  box.append(sum, list, addRow);
  const words = (c) => (c.kind === 'state' ? `${c.who === 'player' ? 'the player' : c.who} reaches the AI state \u201c${c.state}\u201d` : `the flag ${c.flag} is set`);
  const draw = () => {
    const cs = d.conds || [];
    sum.textContent = cs.length ? `Appears when ${cs.map(words).join(', and ')}` : 'Appears: from the start';
    sum.title = 'Conditions for this door to be there at all (its prompt and its Square).';
    list.innerHTML = '';
    cs.forEach((c, n) => {
      const row = el('div');
      row.style.cssText = 'display:flex;gap:6px;align-items:center;margin-top:3px';
      const t = el('span', null, words(c)); t.style.flex = '1';
      const x = el('button', 'small', 'Remove');
      x.onclick = () => save(cs.filter((_, q) => q !== n));
      row.append(t, x);
      list.append(row);
    });
  };
  const save = async (cs) => { if (await setOpt({ conds: cs })) { d.conds = cs; draw(); } };
  const pick = (opts, title) => {
    const q = document.createElement('select');
    q.style.cssText = 'font-size:12px;min-width:0;max-width:190px'; q.title = title;
    for (const [v, label] of opts) { const o = el('option', null, label); o.value = v; q.append(o); }
    return q;
  };
  let filled = false;
  box.ontoggle = async () => {
    if (!box.open || filled) return;
    filled = true;
    addRow.textContent = 'Reading the level\u2019s AI\u2026';
    const key = arc + '|' + d.from;
    const r = doorCondChoices[key] || await call('subdoors', 'POST', { archive: arc, choices: d.from });
    addRow.textContent = '';
    if (!r || r.ok === false) { filled = false; addRow.textContent = (r && r.error_text) || 'The level\u2019s AI could not be read.'; return; }
    doorCondChoices[key] = r;
    const kind = pick([['state', 'AI state'], ['flag', 'Flag']], 'What to wait for');
    const who = pick(r.who.map((w) => [w.name, w.label]), 'Whose AI');
    const state = pick([], 'The state that has to be reached');
    const flag = document.createElement('input');
    const fl = 'doorFlags_' + d.from;
    if (!document.getElementById(fl)) {
      const dl = document.createElement('datalist'); dl.id = fl;
      for (const f of r.flags) { const o = document.createElement('option'); o.value = f; dl.append(o); }
      document.body.append(dl);
    }
    flag.setAttribute('list', fl); flag.placeholder = 'flag name'; flag.style.cssText = 'font-size:12px;width:190px';
    const states = () => {
      state.innerHTML = '';
      for (const n of (r.who.find((w) => w.name === who.value) || { states: [] }).states) { const o = el('option', null, n); o.value = n; state.append(o); }
    };
    const show = () => {
      const st = kind.value === 'state';
      who.style.display = state.style.display = st ? '' : 'none';
      flag.style.display = st ? 'none' : '';
    };
    who.onchange = states; kind.onchange = show;
    const go = el('button', 'small', 'Add condition');
    go.onclick = () => {
      const c = kind.value === 'state' ? { kind: 'state', who: who.value, state: state.value } : { kind: 'flag', flag: flag.value.trim() };
      if (c.kind === 'state' ? !(c.who && c.state) : !c.flag) return A.toast('Pick what the door waits for.', 'warn');
      save([...(d.conds || []), c]);
    };
    states(); show();
    addRow.append(kind, who, state, flag, go);
    if (!r.who.length) addRow.append(el('span', 'muted', 'This level lists no characters with an AI.'));
  };
  draw();
  return box;
}

// Doors between sub areas (Xbox, 2026-12-11): the game's own doors only go between the main area and one sub area; the
// recomp adds a door from one sub area straight to another (subdoors.py). Each: the area it stands in, its spot (where
// Square works, within 2 m), the area it leads to. A new destination is brought in and listed as a sub area.
async function loadSubDoors(arc) {
  const host = document.querySelector('#linkSubDoors');
  if (!host) return;
  host.textContent = 'Reading\u2026';
  const r = await call('subdoors', 'POST', { archive: arc });
  if (document.querySelector('#linkArc').value !== arc) return;
  host.innerHTML = '';
  if (!r || r.ok === false) { host.textContent = (r && r.error_text) || ''; return; }
  document.querySelector('#linkSubDoorsCount').textContent = r.doors.length;
  const areas = [r.master, ...r.levels];
  if (!r.doors.length) host.append(el('div', 'muted', 'None yet. A door here: stand in one sub area, press Square at the spot, arrive in another.'));
  subDoorsData = { archive: arc, master: r.master, doors: r.doors };
  if (document.querySelector('#linkGraph')?.style.display !== 'none') renderGraph();
  // the characters and weapons the game knows (for the pickers), read once
  if (!subDoorPicks) {
    try {
      const lo = await call('level_loadout', 'POST', { archive: arc });
      subDoorPicks = { chars: (lo && lo.characters) || [], weapons: Object.keys((lo && lo.all_weapons) || {}).sort() };
    } catch { subDoorPicks = { chars: [], weapons: [] }; }
  }
  const charList = 'subDoorChars', wList = 'subDoorWeapons';
  if (!document.getElementById(charList)) {
    const dl = document.createElement('datalist'); dl.id = charList;
    for (const c of subDoorPicks.chars) { const o = document.createElement('option'); o.value = c.code; o.label = c.name || c.code; dl.append(o); }
    document.body.append(dl);
    const wl = document.createElement('datalist'); wl.id = wList;
    for (const w of subDoorPicks.weapons) { const o = document.createElement('option'); o.value = w; wl.append(o); }
    document.body.append(wl);
  }
  const nice = (lv) => subAreaName(lv);
  r.doors.forEach((d, i) => {
    // one card per door: who you are, what you carry, your money, when it opens (2026-12-13, the user: "basic")
    const card = el('div');
    card.id = 'subdoorCard' + i;
    card.style.cssText = 'border:1px solid var(--line,#333);border-radius:4px;padding:6px 8px;margin:5px 0';
    const setOpt = async (o) => {
      const w = await call('subdoors', 'POST', { archive: arc, set: { index: i, ...o } });
      if (!w || w.ok === false) { A.toast((w && w.error_text) || 'Not changed', 'bad'); return false; }
      A.toast('Door changed (the recomp reads it straight away).', 'good');
      return true;
    };
    const head = el('div');
    head.style.cssText = 'display:flex;gap:6px;align-items:center';
    const title = el('b', null, `${nice(d.from)} \u2192 ${nice(d.to)}`);
    title.style.flex = '1';
    title.title = `${d.from} \u2192 ${d.to}`;
    head.append(title);
    if (d.full_load) head.append(el('span', 'tag', 'own level'));
    const rm = el('button', 'small', 'Remove');
    rm.onclick = async () => {
      const w = await call('subdoors', 'POST', { archive: arc, remove: i });
      if (!w || w.ok === false) return A.toast((w && w.error_text) || 'Not removed', 'bad');
      A.toast('Door taken out (the recomp reads the change straight away).', 'good');
      loadSubDoors(arc);
    };
    head.append(rm);
    card.append(head);
    const grid = el('div');
    grid.style.cssText = 'display:grid;grid-template-columns:auto 1fr;gap:4px 8px;align-items:center;margin-top:5px';
    // character
    const who = document.createElement('input');
    who.setAttribute('list', charList);
    who.value = d.character || '';
    who.placeholder = 'stay as you are';
    who.title = 'The character the player becomes going through (a code like srd, jck, ani). Empty: stay as you are.';
    who.style.cssText = 'font-size:12px;min-width:0';
    who.onchange = async () => { if (!await setOpt({ character: who.value.trim() })) who.value = d.character || ''; else d.character = who.value.trim(); };
    // weapons
    const wpn = document.createElement('input');
    wpn.setAttribute('list', wList);
    wpn.value = (d.weapons || []).map(([w, n]) => `${w}:${n}`).join(', ');
    wpn.placeholder = 'keep what you carry';
    wpn.title = 'What the player arrives carrying: Name:ammo, comma between (Scorpion:150, Knife:20). Empty: keep what you carry.';
    wpn.style.cssText = 'font-size:12px;min-width:0';
    wpn.onchange = async () => { await setOpt({ weapons: wpn.value }); };
    const say = (key, ph, title) => {
      const n = document.createElement('input');
      n.value = d[key] || ''; n.maxLength = 80; n.placeholder = ph; n.title = title;
      n.style.cssText = 'font-size:12px;min-width:0';
      n.onchange = async () => { if (await setOpt({ [key]: n.value })) d[key] = n.value.trim(); else n.value = d[key] || ''; };
      return n;
    };
    grid.append(el('span', 'muted', 'Character'), who, el('span', 'muted', 'Weapons'), wpn,
      el('span', 'muted', 'Prompt'), say('say', `Press X / E to go to ${nice(d.to)}`, 'What the game writes while the player stands at this door. Empty: the usual words.'),
      el('span', 'muted', 'Prompt while shut'), say('say_shut', `Finish ${nice(d.from)} to go on to ${nice(d.to)}`,
        'What it writes while the door is still shut: before this level\u2019s goal, or before its conditions are met (a door with conditions shows nothing till then unless you write something here).'));
    card.append(grid);
    // checkboxes
    const checks = el('div');
    checks.style.cssText = 'display:flex;gap:14px;flex-wrap:wrap;margin-top:5px';
    const box = (label, on, title, change) => {
      const l = el('label');
      const c = document.createElement('input');
      c.type = 'checkbox'; c.checked = on;
      c.onchange = async () => { if (!await change(c.checked)) c.checked = !c.checked; };
      l.append(c, document.createTextNode(' ' + label));
      l.title = title;
      return l;
    };
    checks.append(
      box('Keep same bank amount', d.keep_bank !== false,
        'The money the player has goes with them through this door, whatever character they become. Off: the character has its own money there.',
        (v) => setOpt({ keep_bank: v })),
      box('Add ammo on top', !!d.stack_ammo,
        'Off: the player comes out with exactly the cartridges set under Weapons. On: they are added to what the player already has, each time.',
        (v) => setOpt({ stack_ammo: v })),
      box("Unlock after this level's goal", !!d.after_done,
        "The door (and its \u201cPress \u25a1 to go to\u2026\u201d prompt) shows only once this area's own ending has run. Off: open from the start.",
        (v) => setOpt({ after_done: v })));
    card.append(checks);
    card.append(doorConditions(arc, d, setOpt));
    const cks = el('div');
    cks.style.cssText = 'display:flex;gap:14px;flex-wrap:wrap;margin-top:5px;align-items:center';
    cks.append(el('span', 'muted', 'Checkpoint for'),
      box('Restart Level', !!d.ck_restart,
        `After going through this door, Restart Level in the pause menu brings the player back to ${nice(d.to)}, also from areas further on. Off: the area they are in starts over.`,
        (v) => setOpt({ ck_restart: v })),
      box('Retry after dying', !!d.ck_retry,
        `After going through this door, Retry on the lose screen brings the player back to ${nice(d.to)}, also from areas further on. Off: the area they died in starts over.`,
        (v) => setOpt({ ck_retry: v })));
    card.append(cks);
    // the rest, out of the way
    const more = document.createElement('details');
    more.style.cssText = 'margin-top:4px';
    const sm = document.createElement('summary');
    sm.className = 'muted'; sm.textContent = 'More';
    sm.style.cssText = 'cursor:pointer;font-size:11px';
    more.append(sm);
    const chap = (val, ph, title, key) => {
      const n = document.createElement('input');
      n.type = 'number'; n.min = '0'; n.max = '9'; n.value = val || ''; n.placeholder = ph; n.title = title;
      n.style.cssText = 'width:54px;font-size:12px';
      n.onchange = () => setOpt({ [key]: Number(n.value || 0) });
      return n;
    };
    const mrow = el('div');
    mrow.style.cssText = 'display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-top:3px';
    mrow.append(el('span', 'muted', `Door spot ${d.pos.map((v) => Number(v).toFixed(2)).join(' ')}`),
      chap(d.set_var, 'ch.', 'Chapter the area it leads to runs (Brimstone: 1-7). Empty: as it is.', 'set_var'),
      chap(d.if_var, 'only ch.', 'The door is there only while its own area runs this chapter. Empty: always.', 'if_var'));
    more.append(mrow);
    card.append(more);
    host.append(card);
  });
  const mk = (opts) => {
    const s = document.createElement('select');
    s.style.cssText = 'font-size:12px;min-width:0';
    for (const o of opts) { const e = el('option', null, o); e.value = o; s.append(e); }
    return s;
  };
  const num = (ph) => {
    const n = document.createElement('input');
    n.type = 'number'; n.step = '0.1'; n.placeholder = ph; n.style.cssText = 'width:62px;font-size:12px';
    return n;
  };
  const dests = Array.from(new Set([...areas, ...((linksData?.destinations || []).map((t) => t.level))]));
  const fromSel = mk(areas), toSel = mk(dests);
  const x = num('x'), y = num('y'), z = num('z'), ax = num('x'), ay = num('y'), az = num('z');
  const line1 = el('div'); line1.style.cssText = 'display:flex;gap:6px;align-items:center;margin-top:8px;flex-wrap:wrap';
  line1.append(el('span', 'muted', 'In'), fromSel, el('span', 'muted', 'at'), x, y, z);
  const line2 = el('div'); line2.style.cssText = 'display:flex;gap:6px;align-items:center;margin-top:4px;flex-wrap:wrap';
  const who = document.createElement('input');
  who.placeholder = 'as (code)'; who.title = 'Optional: the player rebuilt as this character going through (e.g. jck)';
  who.style.cssText = 'width:70px;font-size:12px';
  line2.append(el('span', 'muted', 'to'), toSel, el('span', 'muted', 'arriving at'), ax, ay, az, who);
  const go = el('button', 'small', 'Add door');
  go.title = 'The arrival spot is used when that area is new here (its sub area entry is made with it)';
  go.onclick = async () => {
    if ([x.value, y.value, z.value].some((v) => v === '')) return A.toast('Give the door\u2019s spot (x y z).', 'warn');
    const pos = [x.value, y.value, z.value].map(Number);
    const arrive = [ax.value, ay.value, az.value].some((v) => v === '') ? null : [ax.value, ay.value, az.value].map(Number);
    const w = await call('subdoors', 'POST', { archive: arc, add: { from: fromSel.value, to: toSel.value, pos, arrive, character: who.value.trim(), after_done: addAfter.checked } });
    if (!w || w.ok === false) return A.toast((w && w.error_text) || 'Not added', 'bad');
    A.toast(`Door ${fromSel.value} \u2192 ${toSel.value} added.`
      + (w.notes.length ? ' ' + w.notes.join('; ') + '. Build (Xbox) puts the level in.' : ''), 'good');
    if (w.notes.length && A.levelFilesChanged) A.levelFilesChanged(arc);
    loadSubDoors(arc);
  };
  const addAfterLab = el('label', 'muted');
  const addAfter = document.createElement('input');
  addAfter.type = 'checkbox';
  addAfterLab.append(addAfter, document.createTextNode(" unlock after this level's goal"));
  addAfterLab.title = 'The door opens only once this area\'s own ending has run';
  line2.append(addAfterLab, go);
  const addBox = document.createElement('details');
  addBox.style.cssText = 'margin-top:8px';
  const addSum = document.createElement('summary');
  addSum.textContent = 'Add a door'; addSum.style.cssText = 'cursor:pointer';
  addBox.append(addSum);
  host.append(addBox);
  addBox.append(line1, line2, el('div', 'muted',
    'Xbox only. A character door into a sub area used here should have no "Character in here" substitution in its '
    + '.sub: the recomp rebuilds the player.'));
}

// Remove load screens (Xbox), 2026-12-09: one switch for every level
async function loadSeamless() {
  const box = document.querySelector('#linkSeamless');
  if (!box) return;
  const r = await call('xbox_seamless', 'POST', {});
  if (!r || r.ok === false) { box.disabled = true; box.title = (r && r.error_text) || ''; return; }
  box.checked = !!r.on;
  box.onchange = async () => {
    const w = await call('xbox_seamless', 'POST', { on: box.checked });
    if (!w || w.ok === false) return A.toast((w && w.error_text) || 'Not changed', 'bad');
    A.toast(w.on ? 'Xbox: a level\u2019s end now goes straight on to the next chapter, with black load screens. '
      + 'Build (Xbox) puts it in.' : 'Xbox: the load screens are back. Build (Xbox) puts them back.', 'good');
    if (A.levelFilesChanged) A.levelFilesChanged(document.querySelector('#linkArc').value);
  };
}

// Player loadout (2026-12-09): each chapter of this level -- its character, weapons and their ammo (levelflow.csv's
// row, the level's own swat.guns). Chapters linked by exits (Remove load screens on the Xbox) each keep their own.
async function loadLoadout(arc) {
  const host = document.querySelector('#linkLoadout');
  if (!host) return;
  host.textContent = 'Reading\u2026';
  const r = await call('level_loadout', 'POST', { archive: arc });
  if (document.querySelector('#linkArc').value !== arc) return;
  host.innerHTML = '';
  if (!r || r.ok === false) { host.textContent = (r && r.error_text) || ''; return; }
  if (!r.chapters.length) {
    host.append(el('div', 'muted', 'This level is not a chapter of the story (levelflow.csv): its player is set by the game.'));
    return;
  }
  const allW = Object.keys(r.all_weapons || {}).sort((a, b) => a.localeCompare(b));
  for (const ch of r.chapters) {
    const box = el('div');
    box.style.cssText = 'border:1px solid var(--line,#333);border-radius:4px;padding:6px;margin:4px 0';
    box.append(el('div', 'muted', `Chapter row ${ch.row}: ${ch.level} ${ch.variation}`));
    // character
    const crow = el('div');
    crow.style.cssText = 'display:flex;gap:6px;align-items:center;margin-top:4px';
    const cs = document.createElement('select');
    cs.style.cssText = 'flex:1;min-width:0;font-size:12px';
    const seen = new Set();
    for (const c of r.characters || []) {
      seen.add(c.code);
      const o = el('option', null, c.name ? `${c.name} (${c.code})` : c.code);
      o.value = c.code;
      if (c.code === ch.character) o.selected = true;
      cs.append(o);
    }
    if (ch.character && !seen.has(ch.character)) {
      const o = el('option', null, ch.character); o.value = ch.character; o.selected = true; cs.append(o);
    }
    crow.append(el('span', null, 'Character'), cs);
    box.append(crow);
    // weapons with ammo
    const wl = el('div');
    wl.style.cssText = 'margin-top:4px';
    const state = ch.weapons.map((w) => ({ w, n: ch.ammo[w] ?? r.all_weapons[w] ?? '' }));
    const draw = () => {
      wl.innerHTML = '';
      if (!state.length) wl.append(el('div', 'muted', 'No weapons listed: the player keeps what they carry.'));
      state.forEach((it, i) => {
        const row = el('div');
        row.style.cssText = 'display:flex;gap:6px;align-items:center;margin:2px 0';
        const nm = el('span', null, it.w);
        nm.style.flex = '1';
        const amm = document.createElement('input');
        amm.type = 'number'; amm.min = '-1'; amm.max = '9999'; amm.value = it.n;
        amm.style.width = '70px';
        amm.title = 'Cartridges it starts with in this level (-1: unlimited, as the game uses)';
        amm.onkeydown = (e) => e.stopPropagation();
        amm.oninput = () => { it.n = amm.value; };
        const x = el('button', 'small', '\u00d7');
        x.title = 'Take this weapon out of the loadout';
        x.onclick = () => { state.splice(i, 1); draw(); };
        row.append(nm, el('span', 'muted', 'ammo'), amm, x);
        wl.append(row);
      });
      const add = el('div');
      add.style.cssText = 'display:flex;gap:6px;align-items:center;margin-top:4px';
      const ws = document.createElement('select');
      ws.style.cssText = 'flex:1;min-width:0;font-size:12px';
      ws.append(el('option', null, 'Add a weapon\u2026'));
      for (const w of allW) {
        if (state.some((it) => it.w === w)) continue;
        const o = el('option', null, w); o.value = w; ws.append(o);
      }
      ws.onchange = () => {
        if (!r.all_weapons.hasOwnProperty(ws.value)) return;
        state.push({ w: ws.value, n: r.all_weapons[ws.value] ?? '' });
        draw();
      };
      add.append(ws);
      wl.append(add);
    };
    draw();
    box.append(wl);
    const apply = el('button', 'primary small', 'Apply');
    apply.style.marginTop = '6px';
    apply.onclick = async () => {
      const ammo = {};
      for (const it of state) if (it.n !== '' && it.n != null && +it.n >= 0) ammo[it.w] = +it.n;
      const w = await call('level_loadout', 'POST', { archive: arc, row: ch.row, character: cs.value,
                                                     weapons: state.map((it) => it.w), ammo });
      if (!w || w.ok === false) return A.toast((w && w.error_text) || 'Not changed', 'bad');
      A.toast(w.changed.length ? `Loadout of row ${ch.row} saved (${w.changed.join(', ')}). Build puts it in the game.`
        : 'Nothing changed.', 'good');
      A.refreshHistory();
      if (A.levelFilesChanged) A.levelFilesChanged(arc);
      loadLoadout(arc);
    };
    box.append(apply);
    host.append(box);
  }
  host.append(el('div', 'muted', 'Ammo is the level\u2019s own: a weapon starts with that many cartridges in this level only. '
    + 'Unlimited weapons (-1) are left as they are.'));
}

async function load() {
  const arc = document.querySelector('#linkArc').value;
  loadAutoEnd(arc);
  loadLoadout(arc);
  loadSeamless();
  const list = document.querySelector('#linkList');
  const body = document.querySelector('#linkBody');
  list.innerHTML = '';
  const stop = waiting(body, 'Reading the doors…');
  const r = await call('links?archive=' + encodeURIComponent(arc), 'GET');
  stop();
  if (!r.ok) { linksData = null; loadAdded(arc); loadSubDoors(arc); return renderProblem(body, r.problem); }
  linksData = r;
  loadAdded(arc);
  loadSubDoors(arc);
  document.querySelector('#linkCount').textContent = r.doors.length;
  if (!r.doors.length) {
    // Only 10 .sub files exist across 61 level archives, so 51 of 61 levels
    // land here. Without saying that, an empty panel reads as broken.
    body.innerHTML = '';
    const box = el('div', 'infbox');
    box.append(el('b', null, 'This level has no doors of its own.'));
    box.append(el('div', null, 'Ten archives carry door files. Pick one of those.'));
    body.append(box);
    return;
  }
  for (const d of r.doors) {
    const row = el('div', 'row');
    row.append(el('span', 'nm', d.display || d.level));
    row.append(el('span', 'tag', `${d.headroom} B spare`));
    row.onclick = () => showDoor(d);
    list.append(row);
  }
  showDoor(r.doors[0]);
}

function showDoor(d) {
  const body = document.querySelector('#linkBody');
  body.innerHTML = '';
  const head = el('div');
  head.style.cssText = 'display:flex;align-items:center;gap:8px';
  head.append(el('b', null, `Door to ${d.display || d.level}`), rungBadge(d.rung || 'measured'));
  // Show in the level editor (2026-12-10, asked): the master level opened there, the door picked and flown to
  const show = el('button', null, 'Show in the level editor');
  show.title = 'Open this level in Level > 3D editor with this door selected (drag it there to move it)';
  show.onclick = async () => {
    const arc = linksData.archive;
    A.showTab('editor');
    if (!A.level || A.level.archive !== arc) await A.loadLevelByRef(arc, null, null);
    // each door stands in an area of its own (the main level, a sub area, or a chain door's sub area): the editor
    // says which once the level's events are in, and that area is opened (2026-12-11)
    const wait = (ms) => new Promise((r) => setTimeout(r, ms));
    let place = null;
    for (let i = 0; i < 40 && !place; i++) { place = A.doorPlaceFor(d.level, d.id); if (!place) await wait(250); }
    if (place && A.doorAreaName(A.level?.area) !== place.area) {
      const a = (A.level?.areas || []).find((x) => A.doorAreaName(x.name) === place.area || A.doorAreaName(x.rsc) === place.area);
      if (a) await A.loadLevelByRef(arc, null, a.rsc);
    }
    const want = (n) => n.kind === 'door' && n.event && n.event.data && (
      (n.event.kind === 'transition' && n.event.data.source === linksData.file && n.event.data.index === d.id)
      || (n.event.kind === 'subdoor' && A.doorAreaName(n.event.data.to) === A.doorAreaName(d.level)));
    for (let i = 0; i < 40; i++) {               // the door markers come with the level's events, a moment later
      const n = (A.level?.nodes || []).find(want);
      if (n) { A.select(n.uid); A.focusOn(n.uid); return; }
      await wait(250);
    }
    A.toast(`This door was not found in ${place ? place.area : 'the level'}: it has no spot there yet (place it in the 3D editor).`, 'warn');
  };
  head.append(show);
  // Remove the door (2026-12-09, asked): its rooms and rules go too; the level brought in for it is offered as well
  const del = el('button', null, 'Remove door');
  del.title = 'Take this door out (its rooms and player AI rules go with it)';
  del.onclick = async () => {
    const arc = linksData.archive;
    const pre = await call('door_remove', 'POST', { archive: arc, id: d.id, dry: true });
    if (!pre || pre.ok === false) return A.toast((pre && pre.error_text) || 'Not removed', 'bad');
    if (!confirm(`Remove the door to ${pre.display}?

Its rooms and player AI rules go with it. Ctrl+Z puts the door back.`)) return;
    let drop = false;
    if (!pre.level_still_used && pre.level_files) {
      drop = confirm(`${pre.level} was brought into ${arc.split('/').pop()} for this door (${pre.level_files} files in your mod), `
        + `and no other door goes there now.

Remove ${pre.level}'s files too?

`
        + `OK: remove them (this part is not undone by Ctrl+Z: the files leave the mod folder; the door's own Bring in can copy them again).
`
        + `Cancel: keep them.`);
    }
    const r = await call('door_remove', 'POST', { archive: arc, id: d.id, drop_level: drop });
    if (!r || r.ok === false) return A.toast((r && r.error_text) || 'Not removed', 'bad');
    A.toast(`The door to ${r.display} is removed` + (r.removed_files ? `, and ${r.removed_files} of ${r.level}'s files` : '')
      + '. Ctrl+Z puts the door back. Build puts the change on the game.', 'good');
    A.refreshHistory();
    if (A.levelFilesChanged) A.levelFilesChanged(arc);
    load();
  };
  head.append(del);
  body.append(head);
  body.append(el('div', 'muted', linksData.file || ''));

  // The values above are measured; the WRITE is not. No changed door has
  // ever been booted, and the panel has to say that before the Apply
  // button, not after a broken save.
  const wr = el('div', 'infbox');
  const wh = el('div');
  wh.append(el('b', null, 'Edits here are slot-checked and undoable — and none '
    + 'has ever been booted. '), rungBadge('untested'));
  wr.append(wh, el('div', null,
    'Change a door, load the level in PCSX2 and walk through it before '
    + 'trusting it. Ctrl+Z takes the edit back.'));
  wr.style.cssText = 'font-size:11px;margin:6px 0';
  body.append(wr);

  // Headroom, shown BEFORE anyone types rather than after they are refused.
  // Measured across every door file on the disc: 17 to 35 spare bytes.
  const room = el('div', 'muted', `${d.headroom} bytes spare in this file.`);
  room.style.cssText = 'font-size:11px;margin:6px 0';
  body.append(room);

  const changes = {};
  const rows = el('div');
  rows.style.cssText = 'display:flex;flex-direction:column;gap:5px;margin-top:6px';

  const field = (label, node) => {
    const r = el('div', 'field');
    r.style.cssText = 'display:flex;align-items:center;gap:8px';
    const l = el('label', null, label);
    l.style.cssText = 'width:150px;flex:none;font-size:12px';
    r.append(l, node);
    rows.append(r);
    return r;
  };

  // Changing where a door goes is legal only to a level that exists, so it is
  // a list built from the manifests and it refuses rather than truncating.
  const dest = document.createElement('select');
  dest.style.cssText = 'flex:1;min-width:0;font-size:12px';
  for (const t of linksData.destinations || []) {
    const o = el('option', null, `${t.display} (${t.level})`);
    o.value = t.level;
    if (t.level === d.level) o.selected = true;
    dest.append(o);
  }
  dest.onchange = () => { changes.level = dest.value; commit.replan(); };
  field('Goes to', dest);

  // the door's name (its DisplayName: the list here, the level editor; 2026-12-09, asked). Written with _ for spaces
  // as the game's own are (Tailor's_Shop)
  const dname = document.createElement('input');
  dname.value = d.display || '';
  dname.maxLength = 40;
  dname.style.cssText = 'flex:1;min-width:0;font-size:12px';
  dname.title = 'The door’s name in the game’s door file (shown in this list and the level editor). '
    + 'The prompt’s words are set below, under In game.';
  dname.onkeydown = (e) => e.stopPropagation();
  dname.oninput = () => {
    const v = dname.value.trim().replace(/\s+/g, '_');
    if (!v || v.replace(/_/g, ' ') === (d.display || '')) delete changes.display;
    else changes.display = v;
    commit.replan();
  };
  field('Name', dname);

  // the character in this sub area: the game's own model swap through a door (SubstitutionType = the level's player,
  // SubstitutionModel = the character drawn instead; 2026-12-09). Both consoles: it is the door file's own fields.
  const chSel = document.createElement('select');
  chSel.style.cssText = 'flex:1;min-width:0;font-size:12px';
  const curModel = (d.sub_model && d.sub_model !== '<none>') ? d.sub_model : '';
  // the game's own doors use it for others too (Tombstone's tailor: own01 drawn as own06): one swap per door
  chSel.append(el('option', null, 'The player as they are'));
  chSel.options[0].value = '';
  if (curModel) { const o = el('option', null, curModel); o.value = curModel; o.selected = true; chSel.append(o); }
  chSel.title = 'Going through, the player is drawn as this character (their own moves and weapons stay); coming back out, as themselves again';
  field('Character in here', chSel);
  call('level_loadout', 'POST', { archive: linksData.archive }).then((r) => {
    if (!r || r.ok === false) return;
    const player = (r.chapters && r.chapters[0] && r.chapters[0].character) || 'srd';
    if (d.sub_type && d.sub_type !== '<none>' && d.sub_type.toLowerCase() !== player.toLowerCase()) {
      chSel.title += `. Now this door swaps ${d.sub_type} for ${curModel} (the game's own); picking a character replaces that.`;
    }
    // ranked by how well the model fits the player's skeleton (the swap keeps the player's bones)
    const fitLabel = (f) => f === null ? ' \u2014 won\u2019t fit (other bones)' : f === 'unknown' ? ''
      : f <= 0.01 ? ' \u2014 same build' : f <= 0.05 ? ' \u2014 close fit' : f <= 0.09 ? ' \u2014 loose fit' : ' \u2014 poor fit (stretches)';
    const rank = (f) => f === null ? 9 : f === 'unknown' ? 5 : f;
    const list = [...(r.characters || [])].sort((a, b) => rank(a.fit) - rank(b.fit) || String(a.name || a.code).localeCompare(String(b.name || b.code)));
    for (const c of list) {
      const label = (c.name ? `${c.name} (${c.code})` : c.code) + fitLabel(c.fit);
      if (c.code === curModel) { chSel.querySelector(`option[value="${c.code}"]`).textContent = label; continue; }
      const o = el('option', null, label);
      o.value = c.code;
      chSel.append(o);
    }
    chSel.onchange = () => {
      if (!chSel.value) { changes.sub_type = '<none>'; changes.sub_model = '<none>'; }
      else { changes.sub_type = player; changes.sub_model = (r.characters.find((c) => c.code === chSel.value) || {}).render || chSel.value; }
      if (chSel.value === curModel) { delete changes.sub_type; delete changes.sub_model; }
      commit.replan();
    };
  });

  // Only the two values the disc actually uses are offered: measured across
  // all 36 doors, Lock is -1 on 33 and 0 on 3, and nothing else. A third
  // option ("key 1") used to sit here with a value no file carries and no
  // boot test behind it -- an invented setting dressed as a real one.
  const lock = document.createElement('select');
  lock.style.cssText = 'flex:1;font-size:12px';
  lock.title = 'Only these two values appear on any door on the disc.';
  const lockOpts = [[-1, 'unlocked'], [0, 'locked']];
  if (![-1, 0].includes(Number(d.lock)))
    lockOpts.push([Number(d.lock), `${d.lock} — as the file has it`]);
  for (const [v, lab] of lockOpts) {
    const o = el('option', null, lab);
    o.value = String(v);
    if (Number(d.lock) === v) o.selected = true;
    lock.append(o);
  }
  lock.onchange = () => { changes.lock = parseInt(lock.value, 10); commit.replan(); };
  field('Locked', lock);

  const vec = (label, get, set) => {
    const w = el('div', 'xyz');
    w.style.flex = '1';
    const v = get();
    ['x', 'y', 'z'].forEach((ax, i) => {
      const inp = document.createElement('input');
      inp.type = 'number';
      inp.step = '0.1';
      inp.value = (+v[i]).toFixed(3);
      inp.onkeydown = (e) => e.stopPropagation();
      inp.onchange = () => {
        const cur = get().slice();
        cur[i] = parseFloat(inp.value) || 0;
        set(cur);
        commit.replan();
      };
      w.append(inp);
    });
    field(label, w);
  };
  let enterPos = (d.enter?.pos || [0, 0, 0]).slice();
  let leavePos = (d.leave?.pos || [0, 0, 0]).slice();
  vec('Where you come in', () => enterPos,
      (v) => { enterPos = v; changes.enter = { ...(changes.enter || {}), pos: v }; });
  vec('Where you come out', () => leavePos,
      (v) => { leavePos = v; changes.leave = { ...(changes.leave || {}), pos: v }; });

  const head2 = document.createElement('input');
  head2.type = 'number';
  head2.step = '1';
  head2.value = (+(d.leave?.heading ?? 0)).toFixed(2);
  head2.style.cssText = 'flex:1;font-size:12px';
  head2.onkeydown = (e) => e.stopPropagation();
  head2.onchange = () => {
    changes.leave = { ...(changes.leave || {}), heading: parseFloat(head2.value) || 0 };
    commit.replan();
  };
  field('Facing when you arrive', head2);
  body.append(rows);

  const facts = el('table');
  facts.style.cssText = 'margin-top:8px;font-size:11px';
  for (const [k, v] of [['Door model', d.model], ['Opening animation', d.anim],
                        ['Door type', d.door_type], ['Level starts here', d.start_level ? 'yes' : 'no']]) {
    const tr = el('tr');
    tr.append(el('td', 'muted', k), el('td', null, String(v)));
    facts.append(tr);
  }
  body.append(facts);

  // In game (2026-12-10): a .sub door alone does nothing -- the game's own doors work through the level's player AI
  // (rdrstudio/doorwork.py). "Make it work in game" adds the "Press [] to enter <name>" prompt and the Square press;
  // a door leading to a level of another archive needs that level's files brought into this one first.
  const ig = el('div', 'infbox');
  ig.style.cssText = 'margin-top:10px;font-size:12px';
  ig.append(el('b', null, 'In game'));
  const destInfo = (linksData.destinations || []).find((t) => t.level === d.level);
  if (destInfo && destInfo.archive && destInfo.archive.toUpperCase() !== String(linksData.archive).toUpperCase()) {
    const row = el('div');
    row.style.cssText = 'margin:6px 0';
    row.append(el('div', null, `${d.level} is in ${destInfo.archive}, not in this level: the game loads a door's level `
      + 'from the archive the door is in, so its files are copied here first (into your mod; Build puts them on the disc).'));
    const bring = el('button', null, `Bring ${d.level} into this level`);
    bring.onclick = async () => {
      bring.disabled = true;
      const pre = await call('door_bring_level', 'POST', { archive: linksData.archive, level: d.level, dry: true });
      const pr = pre.ok === false ? pre : pre;
      if (pr.error_text) { A.toast(pr.error_text, 'bad'); bring.disabled = false; return; }
      if (!confirm(`Copy ${pr.files} files of ${d.level} (from ${pr.source}) into ${linksData.archive}?`
        + (pr.warn ? '\n\n' + pr.warn : ''))) { bring.disabled = false; return; }
      const r = await call('door_bring_level', 'POST', { archive: linksData.archive, level: d.level });
      if (r.error_text) { A.toast(r.error_text, 'bad'); bring.disabled = false; return; }
      A.toast(`${d.level}: ${r.files} files copied into your mod for ${linksData.archive}. Build to put them on the disc.`
        + (r.warn ? ' ' + r.warn : ''), r.warn ? 'warn' : 'good');
      bring.textContent = `${d.level} is in this level now`;
    };
    row.append(bring);
    ig.append(row);
  }
  // the prompt's name (2026-12-10: one Apply for everything -- the door's numbers, working in game, the prompt)
  const nameRow = el('div');
  nameRow.style.cssText = 'display:flex;gap:6px;align-items:center;margin-top:6px;flex-wrap:wrap';
  nameRow.append(el('span', 'muted', 'Prompt: "Press \u25a1 to enter'));
  const nm = document.createElement('input');
  nm.value = d.display || d.level || '';
  nm.maxLength = 40;
  nm.style.width = '200px';
  nm.onkeydown = (e) => e.stopPropagation();
  nameRow.append(nm, el('span', 'muted', '"'));
  ig.append(nameRow);
  const works = document.createElement('input');
  works.type = 'checkbox';
  works.checked = true;
  const worksLab = el('label', null, '');
  worksLab.style.cssText = 'display:flex;gap:6px;align-items:center;margin-top:6px';
  worksLab.append(works, document.createTextNode('Works in game (the prompt and Square, both ways)'));
  ig.append(worksLab);
  const state = el('div', 'muted', 'Reading whether it works in game\u2026');
  state.style.marginTop = '4px';
  ig.append(state);
  // weapons and ammo given as the player goes through this door (Xbox recomp, 2026-12-09)
  const wl = el('div');
  wl.style.cssText = 'margin-top:10px;border-top:1px solid var(--line,#333);padding-top:6px';
  wl.append(el('b', null, 'Weapons given going through (Xbox)'));
  const wlBody = el('div', 'muted', 'Reading\u2026');
  wl.append(wlBody);
  ig.append(wl);
  call('door_loadout', 'POST', { archive: linksData.archive, id: d.id }).then((r) => {
    wlBody.innerHTML = '';
    if (!r || r.ok === false) { wlBody.textContent = (r && r.error_text) || ''; return; }
    if (!r.room) { wlBody.append(el('div', 'muted', 'Make the door work in game first (Works in game, Apply).')); return; }
    const allW = Object.keys(r.all_weapons || {}).sort((a, b) => a.localeCompare(b));
    const state = (r.weapons || []).map(([w, n]) => ({ w, n }));
    let replaceOn = !!r.replace;
    const draw = () => {
      wlBody.innerHTML = '';
      if (!state.length) wlBody.append(el('div', 'muted', 'None: going through gives nothing.'));
      state.forEach((it, i) => {
        const row = el('div');
        row.style.cssText = 'display:flex;gap:6px;align-items:center;margin:2px 0';
        const nm = el('span', null, it.w); nm.style.flex = '1';
        const amm = document.createElement('input');
        amm.type = 'number'; amm.min = '-1'; amm.max = '9999'; amm.value = it.n; amm.style.width = '70px';
        amm.title = 'Cartridges it comes with (-1: the weapon\u2019s own starting ammo)';
        amm.onkeydown = (e) => e.stopPropagation();
        amm.oninput = () => { it.n = amm.value; };
        const x = el('button', 'small', '\u00d7');
        x.onclick = () => { state.splice(i, 1); draw(); };
        row.append(nm, el('span', 'muted', 'ammo'), amm, x);
        wlBody.append(row);
      });
      const add = document.createElement('select');
      add.style.cssText = 'width:100%;font-size:12px;margin-top:4px';
      add.append(el('option', null, 'Add a weapon\u2026'));
      for (const w of allW) { if (!state.some((it) => it.w === w)) { const o = el('option', null, w); o.value = w; add.append(o); } }
      add.onchange = () => { if (r.all_weapons.hasOwnProperty(add.value)) { state.push({ w: add.value, n: r.all_weapons[add.value] ?? -1 }); draw(); } };
      const repLab = el('label');
      repLab.style.cssText = 'display:flex;gap:6px;align-items:center;margin-top:4px;font-size:12px';
      const rep = document.createElement('input');
      rep.type = 'checkbox'; rep.checked = replaceOn;
      rep.onchange = () => { replaceOn = rep.checked; };
      repLab.title = 'Going through, every weapon the player has that is not in this list is taken away first';
      repLab.append(rep, document.createTextNode('Take away the player\u2019s other weapons'));
      // (2026-12-09: a loadout door always replaces now, and coming back out gives back what the player had)
      wlBody.append(el('div', 'muted', 'Going through, these replace what the player carries; coming back out, '
        + 'they get back the weapons and ammo they had.'));
      const save = el('button', 'primary small', 'Save weapons');
      save.style.marginTop = '4px';
      save.onclick = async () => {
        const w = await call('door_loadout', 'POST', { archive: linksData.archive, id: d.id,
                                                       weapons: state.map((it) => [it.w, it.n === '' ? -1 : +it.n]),
                                                       replace: replaceOn });
        if (!w || w.ok === false) return A.toast((w && w.error_text) || 'Not saved', 'bad');
        A.toast(w.weapons.length ? `Going through this door gives ${w.weapons.map(([a, b]) => `${a} (${b})`).join(', ')} on the Xbox.`
          : 'Going through this door gives nothing now.', 'good');
      };
      wlBody.append(add, save);
    };
    draw();
  });
  ig.append(el('div', 'muted', 'Apply writes it all: the door\'s numbers, and for a door that works in game its rooms, '
    + 'the level\'s player AI rules and the prompt text. The prompt shows within the door\'s reach of where you come '
    + 'in; each door gets a room of its own at its way in and way out (up to about 45 doors a level).'));
  body.append(ig);

  let wasName = null, wasWorking = false;
  const dirty = () => Object.keys(changes).length || works.checked !== wasWorking
    || (works.checked && nm.value.trim() !== (wasName || ''));

  const planHost = el('div');
  planHost.style.cssText = 'margin-top:8px;font-size:12px';
  const btn = el('button', 'primary', 'Apply');
  btn.disabled = true;
  btn.title = 'Change something first.';
  const acts = el('div');
  acts.style.cssText = 'margin-top:6px';
  acts.append(btn);
  body.append(planHost, acts);
  const refreshBtn = () => { btn.disabled = !dirty(); btn.title = btn.disabled ? 'Change something first.' : ''; };
  nm.oninput = refreshBtn;
  works.onchange = refreshBtn;
  call('door_status', 'POST', { archive: linksData.archive, id: d.id }).then((st) => {
    if (!st || st.ok === false) { state.textContent = ''; return; }
    wasWorking = !!st.working;
    wasName = st.name || null;
    works.checked = true;
    works.disabled = !!st.working;          // taking a door's in-game rules out again is not offered yet
    if (st.name) nm.value = st.name;
    state.textContent = st.working ? `Works in game now ("Press \u25a1 to enter ${st.name || '\u2026'}").`
      : 'Not working in game yet: Apply makes it work (the box above is ticked).';
    refreshBtn();
  });

  const payload = (dry) => ({ archive: linksData.archive, file: linksData.file,
                              id: d.id, changes, dry });
  let timer = null;
  const commit = {
    replan() {
      refreshBtn();
      clearTimeout(timer);
      timer = setTimeout(async () => {
        if (!Object.keys(changes).length) return;
        const stop = waiting(planHost, 'Checking it fits\u2026');
        const r = await call('link_set', 'POST', payload(true));
        stop();
        if (r.ok && r.plan) {
          renderPlan(planHost, r.plan);
          if (r.plan.note) planHost.append(el('div', 'muted', r.plan.note));
          refreshBtn();
        } else {
          renderProblem(planHost, r.problem
            || { code: 'server_fault', message: 'Refused.', fix: '', detail: '' });
          btn.disabled = true;
        }
      }, 140);
    },
  };
  btn.onclick = async () => {
    btn.disabled = true;
    const done = [];
    // a destination in another archive (the one picked now, or the door's own): its files brought in first, asked
    // (2026-12-10: picking another level here never offered to bring it)
    const target = changes.level || d.level;
    const tInfo = (linksData.destinations || []).find((t) => t.level === target);
    if (tInfo && tInfo.archive && tInfo.archive.toUpperCase() !== String(linksData.archive).toUpperCase()) {
      const pre = await call('door_bring_level', 'POST', { archive: linksData.archive, level: target, dry: true });
      if (pre.error_text) { btn.disabled = false; return A.toast(pre.error_text, 'bad'); }
      if (!pre.already && pre.files) {
        if (!confirm(`${target} is in ${pre.source}. The game loads a door's level from the archive the door is in, `
          + `so its ${pre.files} files are copied into ${linksData.archive} (your mod; Build puts them on the disc).`
          + (pre.warn ? '\n\n' + pre.warn : '') + '\n\nOK: bring it in and apply.  Cancel: change nothing.')) {
          btn.disabled = false; return;
        }
        const r = await call('door_bring_level', 'POST', { archive: linksData.archive, level: target });
        if (r.error_text) { btn.disabled = false; return A.toast(r.error_text, 'bad'); }
        done.push(`${target} brought in (${r.files} files)`);
      }
    }
    const charChange = 'sub_model' in changes ? { type: changes.sub_type, model: changes.sub_model } : null;
    if (Object.keys(changes).length) {
      const r = await call('link_set', 'POST', payload(false));
      if (!r.ok) { btn.disabled = false; return renderProblem(planHost, r.problem); }
      done.push(r.plan?.undo?.label || 'the door changed');
    }
    if (works.checked && (!wasWorking || nm.value.trim() !== (wasName || '') || Object.keys(changes).length)) {
      const w = await call('door_make_working', 'POST', { archive: linksData.archive, id: d.id, name: nm.value.trim() });
      if (w.error_text || w.ok === false) { btn.disabled = false; return A.toast(w.error_text || 'Not made to work', 'bad'); }
      done.push(`works in game: "Press \u25a1 to enter ${w.display}"`);
    }
    if (charChange) {
      // the Xbox recomp gives the player that character's proportions too, inside (the door swap alone keeps the
      // player's bones and stretched the model)
      const sk = await call('door_skel', 'POST', { archive: linksData.archive, id: d.id, type: charChange.type,
                                                   model: charChange.model });
      if (sk && sk.ok !== false && sk.skeleton) done.push(`the Xbox uses ${sk.skeleton}'s proportions inside`);
    }
    A.toast((done.join('; ') || 'Nothing to change') + '. Ctrl+Z takes it back.', 'good');
    A.refreshHistory();
    load();
  };
}

// The graph and the table read the same route. Nodes are levels, edges are
// doors, laid out on a circle -- enough to see what joins to what without
// pulling in a layout library the CSP would block anyway.
function renderGraph() {
  const host = document.querySelector('#linkGraph');
  host.innerHTML = '';
  if (!linksData) return;
  if (subDoorsData && subDoorsData.archive === linksData.archive && subDoorsData.doors.length) return renderChainGraph(host);
  const levels = new Map();
  const here = (linksData.archive || '').split('/').pop().replace(/\.DAT$/i, '');
  levels.set(here, { label: here, self: true });
  for (const d of linksData.doors) levels.set(d.level, { label: d.display || d.level });
  const ids = [...levels.keys()];
  const R = 150, cx = 200, cy = 180;
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 400 360');
  svg.style.cssText = 'width:100%;max-width:520px;height:auto';
  const at = (i) => {
    if (ids[i] === here) return [cx, cy];
    const k = ids.filter((x) => x !== here).indexOf(ids[i]);
    const m = Math.max(1, ids.length - 1);
    const a = (k / m) * Math.PI * 2 - Math.PI / 2;
    return [cx + R * Math.cos(a), cy + R * Math.sin(a)];
  };
  ids.forEach((id, i) => {
    if (id === here) return;
    const [x, y] = at(i);
    const line = document.createElementNS(ns, 'line');
    line.setAttribute('x1', cx); line.setAttribute('y1', cy);
    line.setAttribute('x2', x); line.setAttribute('y2', y);
    line.setAttribute('stroke', 'var(--line)');
    line.setAttribute('stroke-width', '1.5');
    svg.append(line);
  });
  ids.forEach((id, i) => {
    const [x, y] = at(i);
    const c = document.createElementNS(ns, 'circle');
    c.setAttribute('cx', x); c.setAttribute('cy', y);
    c.setAttribute('r', id === here ? 9 : 6);
    c.setAttribute('fill', id === here ? 'var(--gold)' : 'var(--bg2c)');
    c.setAttribute('stroke', 'var(--line)');
    svg.append(c);
    const t = document.createElementNS(ns, 'text');
    t.setAttribute('x', x); t.setAttribute('y', y - 12);
    t.setAttribute('text-anchor', 'middle');
    t.setAttribute('font-size', '10');
    t.setAttribute('fill', 'currentColor');
    t.textContent = levels.get(id).label;
    svg.append(t);
  });
  const h = el('div');
  h.style.cssText = 'display:flex;align-items:center;gap:8px;margin-bottom:8px';
  h.append(el('b', null, `${linksData.doors.length} doors out of ${here}`),
           rungBadge('measured'));
  host.append(h, svg);
}

// a door between sub areas picked on the graph: its card on the left shown and lit up
function focusSubDoor(i) {
  const card = document.getElementById('subdoorCard' + i);
  if (!card) return;
  card.scrollIntoView({ block: 'center', behavior: 'smooth' });
  card.style.outline = '2px solid var(--gold)';
  card.style.outlineOffset = '1px';
  setTimeout(() => { card.style.outline = ''; }, 2200);
  const w = card.querySelector('input');
  if (w) w.focus({ preventScroll: true });
}
// the game's own door into an area (its .sub entry): the Door view with that door picked
function focusGameDoor(area) {
  const name = subAreaName(area);
  document.querySelector('#linkViewTable')?.click();
  const items = [...document.querySelectorAll('#linkList > *')];
  const it = items.find((x) => (x.textContent || '').trim().toLowerCase().startsWith(name.toLowerCase()));
  if (it) { it.click(); it.scrollIntoView({ block: 'center' }); }
}

// The level chain as it is played (2026-12-13, the user: the circle showed every area joined to the main level, not the
// line perfnew > hng > sher70 > ...): the main level, its game door into the first area, then each door between sub
// areas that goes on from where the last one led, in the list's order. Doors that go back (or a chapter's side door)
// are listed under it. A level loaded in full (a train) is drawn dashed.
function renderChainGraph(host) {
  const doors = subDoorsData.doors;
  const master = subDoorsData.master || '';
  const steps = [{ area: master, door: null, idx: -1 }];
  const side = [];
  let cur = doors[0].from;
  if (cur.toLowerCase() !== master.toLowerCase()) steps.push({ area: cur, door: { from: master, to: cur, game: true }, idx: -1 });
  doors.forEach((d, i) => {
    if (d.from === cur) { steps.push({ area: d.to, door: d, idx: i }); cur = d.to; }
    else side.push({ d, i });
  });
  // side areas (a town's shops: Tombstone's tailor, saloon, ...): a door there and one back
  const onChain = new Set(steps.map((x) => x.area));
  const shops = new Map();   // area -> [{to, i, back}]
  for (const { d, i } of side) {
    if (!onChain.has(d.from) || onChain.has(d.to)) continue;
    const back = side.find((o) => o.d.from === d.to && o.d.to === d.from);
    if (!shops.has(d.from)) shops.set(d.from, []);
    shops.get(d.from).push({ to: d.to, i, back: back ? back.i : -1 });
  }
  const shopDoors = new Set();
  for (const lst of shops.values()) for (const x of lst) { shopDoors.add(x.i); if (x.back >= 0) shopDoors.add(x.back); }
  const ns = 'http://www.w3.org/2000/svg';
  const per = 5, gx = 150, gy = 120, padX = 80, padY = 70;
  const rows = Math.ceil(steps.length / per);
  const W = padX * 2 + gx * (per - 1), H = padY * 2 + gy * (rows - 1) + 20;
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  svg.style.cssText = `width:100%;max-width:${W * 1.25}px;height:auto`;
  const pos = (k) => {
    const r = Math.floor(k / per), c = k % per;
    return [padX + gx * (r % 2 ? per - 1 - c : c), padY + gy * r];   // a snake: each row turns back
  };
  const mk = (tag, attrs) => { const e = document.createElementNS(ns, tag); for (const [a, v] of Object.entries(attrs)) e.setAttribute(a, v); return e; };
  const defs = mk('defs', {});
  const mark = mk('marker', { id: 'chainArrow', viewBox: '0 0 10 10', refX: '10', refY: '5', markerWidth: '7', markerHeight: '7', orient: 'auto-start-reverse' });
  mark.append(mk('path', { d: 'M0,0 L10,5 L0,10 z', fill: 'var(--gold)' }));
  defs.append(mark); svg.append(defs);
  for (let k = 1; k < steps.length; k++) {
    const [x1, y1] = pos(k - 1), [x2, y2] = pos(k);
    const dx = x2 - x1, dy = y2 - y1, L = Math.hypot(dx, dy) || 1, ux = dx / L, uy = dy / L;
    const d = steps[k].door;
    const line = mk('line', { x1: x1 + ux * 10, y1: y1 + uy * 10, x2: x2 - ux * 11, y2: y2 - uy * 11,
      stroke: 'var(--gold)', 'stroke-width': '1.6', 'marker-end': 'url(#chainArrow)' });
    if (d && d.full_load) line.setAttribute('stroke-dasharray', '5 4');
    svg.append(line);
    const tags = [];
    if (d && d.character) tags.push('as ' + d.character);
    if (d && d.after_done) tags.push('after goal');
    if (d && d.keep_bank === false) tags.push('own money');
    if (d && d.game) tags.push('game door');
    if (tags.length) {
      const t = mk('text', { x: (x1 + x2) / 2, y: (y1 + y2) / 2 + (y1 === y2 ? -7 : 0) + (y1 === y2 ? 0 : 4),
        'text-anchor': y1 === y2 ? 'middle' : 'start', dx: y1 === y2 ? 0 : 8, 'font-size': '9', fill: 'var(--muted,#999)' });
      t.textContent = tags.join(' \u00b7 ');
      svg.append(t);
    }
  }
  // side rooms webbed out round every stop of the area (Tombstone's six shops, Woods' Waterfall): a fan of small
  // stops above it, each a line from the area, clickable to its door (2026-12-13, as the old circle graph showed)
  const webbed = new Set();
  steps.forEach((st, k) => {
    const sh = shops.get(st.area);
    if (!sh || !sh.length) return;          // at every stop of that area: each visit has its side rooms (the user)
    webbed.add(st.area);
    const [x, y] = pos(k);
    const n = sh.length, R = 46;
    sh.forEach((x2, j) => {
      const ang = Math.PI * (1.12 + 0.76 * (n === 1 ? 0.5 : j / (n - 1)));   // a fan over the top
      const sx = x + R * Math.cos(ang), sy = y + R * Math.sin(ang);
      svg.append(mk('line', { x1: x, y1: y, x2: sx, y2: sy, stroke: 'var(--muted,#888)', 'stroke-width': '1', 'stroke-dasharray': '2 2' }));
      const g = mk('g', {});
      g.style.cursor = 'pointer';
      g.append(mk('circle', { cx: sx, cy: sy, r: 4.5, fill: 'var(--bg2c)', stroke: 'var(--muted,#999)' }));
      const t = mk('text', { x: sx, y: sy - 7, 'text-anchor': 'middle', 'font-size': '8', fill: 'currentColor' });
      t.textContent = subAreaName(x2.to).replace(/_/g, ' ');
      g.append(t);
      const tip = mk('title', {});
      tip.textContent = `Click: the door from ${subAreaName(st.area)} into ${subAreaName(x2.to)}`;
      g.append(tip);
      g.onclick = () => focusSubDoor(x2.i);
      svg.append(g);
    });
  });
  steps.forEach((st, k) => {
    const [x, y] = pos(k);
    const first = k === 0;
    const g = mk('g', {});
    g.style.cursor = st.idx >= 0 || (st.door && st.door.game) ? 'pointer' : 'default';
    g.append(mk('circle', { cx: x, cy: y, r: first ? 9 : 7, fill: first ? 'var(--gold)' : 'var(--bg2c)', stroke: 'var(--gold)' }));
    const t = mk('text', { x, y: y + 22, 'text-anchor': 'middle', 'font-size': '11', fill: 'currentColor' });
    t.textContent = first ? subAreaName(st.area).toUpperCase() : subAreaName(st.area);
    g.append(t);
    const n = mk('text', { x, y: y + 3.5, 'text-anchor': 'middle', 'font-size': '8', fill: first ? '#000' : 'currentColor' });
    n.textContent = String(k);
    g.append(n);
    const sh = shops.get(st.area);
    if (sh && sh.length) {
      const b = mk('text', { x, y: y + 34, 'text-anchor': 'middle', 'font-size': '8.5', fill: 'var(--muted,#999)' });
      b.textContent = `+${sh.length} shop door${sh.length > 1 ? 's' : ''}`;
      g.append(b);
    }
    const tip = mk('title', {});
    tip.textContent = st.idx >= 0 ? `Click: the door into ${subAreaName(st.area)} (its settings on the left)`
      : st.door && st.door.game ? `Click: the game's own door into ${subAreaName(st.area)}` : subAreaName(st.area);
    g.append(tip);
    g.onclick = () => {
      if (st.idx >= 0) return focusSubDoor(st.idx);
      if (st.door && st.door.game) return focusGameDoor(st.area);
    };
    svg.append(g);
  });
  const h = el('div');
  h.style.cssText = 'display:flex;align-items:center;gap:8px;margin-bottom:8px;flex-wrap:wrap';
  h.append(el('b', null, `The chain: ${steps.length} stops from ${subAreaName(master)}`),
    el('span', 'muted', 'In play order, from the doors between sub areas. Dashed: a level loaded in full.'));
  host.append(h, svg);
  const chip = (label, i, title) => {
    const c = el('button', 'small', label);
    c.title = title || 'Its settings on the left';
    c.style.cssText = 'margin:2px 4px 2px 0';
    c.onclick = () => focusSubDoor(i);
    return c;
  };
  if (shops.size) {
    const sb = el('div');
    sb.style.cssText = 'margin-top:12px;font-size:12px';
    sb.append(el('b', null, 'Shops and side rooms'));
    for (const [area, lst] of shops) {
      const row = el('div');
      row.style.cssText = 'margin-top:4px;display:flex;flex-wrap:wrap;align-items:center';
      row.append(el('span', 'muted', `${subAreaName(area)}: `));
      for (const x of lst) row.append(chip(subAreaName(x.to), x.i, `The door from ${subAreaName(area)} into ${subAreaName(x.to)}`));
      sb.append(row);
    }
    host.append(sb);
  }
  const rest = side.filter(({ i }) => !shopDoors.has(i));
  if (rest.length) {
    const sb = el('div', 'muted');
    sb.style.cssText = 'margin-top:10px;font-size:12px';
    sb.append(el('div', null, 'Other doors (ways back, a chapter\u2019s side doors):'));
    const row = el('div');
    row.style.cssText = 'display:flex;flex-wrap:wrap';
    for (const { d, i } of rest) row.append(chip(`${subAreaName(d.from)} \u2192 ${subAreaName(d.to)}`, i));
    sb.append(row);
    host.append(sb);
  }
  const all = el('div', 'muted', `The level's own doors (its .sub list): ${linksData.doors.length}, every one from ${subAreaName(master)}; the chain goes through them only where it begins.`);
  all.style.cssText = 'margin-top:8px;font-size:12px';
  host.append(all);
}

// ------------------------------------------------------- LOGIC ▸ Scripting
//
// A browser, not an editor, and honest about why: the executable names every
// condition a script can test and NONE of the actions it can take, so a
// script reads as names, floats and bare numbers. The three panels the HTML
// has carried all along -- archive picker, filter, list -- are wired now;
// they used to sit on the page with nothing behind them.

let scrListedFor = null;

// DESIGN-REVIEW A2/A4: a banner in bold, a code block and two more
// paragraphs became one line; the evidence moved to its tooltip.
function scriptIntro() {
  const body = document.querySelector('#scrBody');
  body.innerHTML = '';
  const lo = vocab?.action_min ?? 1001, hi = vocab?.action_max ?? 1571;
  const line = el('div', 'muted', `Read-only. Action opcodes ${lo}–${hi} are not named yet.`);
  line.style.fontSize = '12px';
  line.title = (vocab
    ? `The executable names every one of the ${vocab.count} conditions a script `
      + 'can test, and none of the actions it can take. '
      + (vocab.action_note || '')
    : '')
    + (document.querySelector('#tab-states')
      ? ' The float parameters inside a behaviour state can be retuned in '
        + 'LOGIC ▸ Cast ▸ Behaviour tables.' : '');
  body.append(line);
  const empty = el('div', 'empty', 'Pick a script');
  empty.style.height = 'auto';
  empty.style.minHeight = '200px';
  body.append(empty);
}

async function initScripting() {
  const sel = document.querySelector('#scrArc');
  if (!sel) return;
  if (sel.dataset.wired) {
    if (!sel.dataset.userPick && A.level
        && sel.value !== A.level.archive
        && [...sel.options].some((o) => o.value === A.level.archive)) {
      sel.value = A.level.archive;
      loadScripts(true);
      return;
    }
    loadScripts(false);
    return;
  }
  if (!vocab) { try { vocab = await A.api('aivocab'); } catch {} }
  scriptIntro();
  // /api/archives is the only route that lists archives and it opens all 66
  // containers -- measured near a minute cold elsewhere in this app. Say
  // something while it runs, or the panel is two empty boxes.
  const list = document.querySelector('#scrList');
  const stop = waiting(list, 'Reading the disc…');
  try {
    const arcs = await A.api('archives');
    for (const a of arcs.archives || arcs || []) {
      const name = a.archive || a.name || a;
      // Scripts live in the level archives and in SWAT.DAT (8,608 .actb
      // there alone); the media and front-end archives hold none.
      if (!/^LVLS_/.test(name) && name !== 'SWAT.DAT') continue;
      const o = el('option', null, name);
      o.value = name;
      sel.append(o);
    }
    if (A.level && [...sel.options].some((o) => o.value === A.level.archive))
      sel.value = A.level.archive;
    // With no level loaded, open on an archive that HAS scripts (P4b): the
    // first level archive in the list holds none. SWAT.DAT holds 8,608.
    else if ([...sel.options].some((o) => o.value === 'SWAT.DAT'))
      sel.value = 'SWAT.DAT';
    sel.dataset.wired = '1';
  } catch {
    A.toast('Could not read the archive list.', 'bad');
  } finally {
    stop();
  }
  sel.onchange = () => { sel.dataset.userPick = '1'; loadScripts(true); };
  {
    let t = null;   // debounced -- same reason as every other disc-read filter
    document.querySelector('#scrFilter').oninput = () => {
      clearTimeout(t);
      t = setTimeout(() => loadScripts(false), 180);
    };
  }
  loadScripts(true);
}

async function loadScripts(force) {
  const sel = document.querySelector('#scrArc');
  const host = document.querySelector('#scrList');
  const arc = sel.value;
  if (!arc) {
    host.innerHTML = '';
    host.append(el('p', 'muted', sel.options.length
      ? 'Choose an archive.'
      : 'Could not read the archive list. Leave this panel and come back '
        + 'to retry.'));
    return;
  }
  const filter = (document.querySelector('#scrFilter').value || '')
    .trim().toLowerCase();
  const key = arc + '|' + filter;
  if (!force && scrListedFor === key) return;
  scrListedFor = key;
  const stop = waiting(host, 'Reading the archive…');
  // Two exact-extension asks, because `q` is a substring and cannot say
  // ".actb and .acttbl only". SWAT.DAT holds 9,144 of the two together, so
  // the cap plus the filter box is how the list stays usable.
  const qs = filter ? '&q=' + encodeURIComponent(filter) : '';
  const [a, b] = await Promise.all([
    call('toc?archive=' + encodeURIComponent(arc) + '&ext=actb&limit=400' + qs, 'GET'),
    call('toc?archive=' + encodeURIComponent(arc) + '&ext=acttbl&limit=200' + qs, 'GET'),
  ]);
  stop();
  host.innerHTML = '';
  if (a.problem || b.problem)
    return renderProblem(host, a.problem || b.problem);
  const rows = [...(a.rows || []), ...(b.rows || [])]
    .sort((x, y) => (x.name < y.name ? -1 : 1));
  const total = (a.count || 0) + (b.count || 0);
  const hint = el('p', 'muted', total
    ? `${total.toLocaleString()} scripts in this archive`
      + (rows.length < total
        ? ` — showing ${rows.length}. Type in the filter box to narrow it.`
        : '')
    : (filter ? 'Nothing in this archive matches that.'
              : 'This archive holds no mission scripts.'));
  hint.style.cssText = 'font-size:11px;padding:4px 8px';
  host.append(hint);
  for (const r of rows) {
    const row = el('div', 'row');
    row.append(el('span', 'nm', r.name));
    row.title = `${r.size.toLocaleString()} bytes · `
      + `${r.stored.toLocaleString()} of ${r.slot.toLocaleString()} stored`;
    row.onclick = () => openScript(arc, r.name);
    host.append(row);
  }
}

async function openScript(archive, name) {
  const body = document.querySelector('#scrBody');
  const stop = waiting(body, 'Reading the script…');
  const f = await call('file?archive=' + encodeURIComponent(archive)
    + '&name=' + encodeURIComponent(name), 'GET');
  stop();
  if (f.problem) return renderProblem(body, f.problem);
  body.innerHTML = '';

  const head = el('div');
  head.style.cssText = 'display:flex;align-items:center;gap:8px';
  head.append(el('b', null, name), rungBadge('inferred'));
  const ex = el('button', '', 'Export…');
  ex.style.cssText = 'font-size:12px;margin-left:auto';
  ex.title = 'Save a copy of this file as it is on the disc right now.';
  // Through saveFile, never a blind <a download>: the route answers a
  // missing or unreadable file with JSON, and a blind click saves that JSON
  // under the script's name (the note above saveFile in app.js records the
  // time it happened).
  ex.onclick = () => A.saveFile('/api/file.bin?archive='
    + encodeURIComponent(archive) + '&name=' + encodeURIComponent(name),
    name.replace(/\//g, '_'));
  head.append(ex);
  body.append(head);
  body.append(el('div', 'muted', `${(f.size || 0).toLocaleString()} bytes · `
    + `${(f.stored || 0).toLocaleString()} of `
    + `${(f.slot || 0).toLocaleString()} stored bytes in its slot`));

  if (f.kind === 'text') {
    // A few script-family files are plain text; showing their own bytes
    // beats declaring them unreadable.
    const pre = el('pre', null, f.text || '');
    pre.style.cssText = 'font-size:11px;line-height:1.5;margin-top:10px;'
      + 'white-space:pre;overflow:auto';
    body.append(pre);
    return;
  }
  if (f.kind !== 'behaviour' || !f.summary) {
    const box = el('div', 'infbox');
    box.append(el('b', null, 'This file does not read as a script.'));
    box.append(el('div', null, 'It is missing the token-stream header every '
      + '.actb on the disc carries, so there is nothing to list.'));
    body.append(box);
    return;
  }

  const s = f.summary;
  const box = el('div', 'infbox');
  box.append(el('b', null,
    'The conditions have names. The actions are bare numbers.'));
  box.append(el('div', null, 'Read from the file. Action opcodes have no names.'));
  const bits = [
    `${s.conditions || 0} named condition use${s.conditions === 1 ? '' : 's'}`,
    `${(s.action_opcodes || []).length} distinct action opcodes`,
    `${s.floats || 0} floats`,
    `${s.ints || 0} whole numbers`,
  ];
  if (s.unresolved_text)
    bits.push(`${s.unresolved_text} words that are probably text`);
  box.append(el('div', 'ev', bits.join(' · ')));
  body.append(box);

  // The server's listing is the honest render: offset, kind, meaning, one
  // line per token, truncated at 4,000 tokens and saying so when it is.
  const pre = el('pre', null, f.listing || '');
  pre.style.cssText = 'font-size:11px;line-height:1.5;margin-top:10px;'
    + 'white-space:pre;overflow:auto';
  body.append(pre);
}

// ----------------------------------------------------------------- wiring

export function init(bridge) {
  A = bridge;
  onPanel((panel) => {
    if (panel === 'behaviour') initBehaviour();
    if (panel === 'links') initLinks();
    if (panel === 'scripting') initScripting();
  });
}
