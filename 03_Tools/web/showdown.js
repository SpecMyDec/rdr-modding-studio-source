// SHOWDOWN workspace (2026-12-18): Gamemodes (the Game Modes list: the game's three, Survival and modes of the user's
// own; a Survival-based mode's rules, enemies, rounds, store and voice lines) and Showdown Characters (the character
// select editor of web/dataeditor.js, drawn in the page). Server: routes sd_modes / sd_modes_save / sd_modes_reset
// (rdrstudio/survival.py); the recomp plays them (src/game/survival.cpp).

const $ = (q) => document.querySelector(q);
const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
};
async function call(route, body) {
  const r = await fetch('/api/' + route, { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                           body: JSON.stringify(body || {}) });
  const d = await r.json();
  if (!r.ok || d.ok === false) throw new Error(d.error_text || (d.problem && d.problem.message) || d.error || r.statusText);
  return d;
}
const toast = (msg, kind) => (window.rdrToast ? window.rdrToast(msg, kind) : console.log(msg));

let data = null;        // {options, power_ups, modes: [...]}
let cat = null;         // the catalog: characters, items, ai, weapons, fire, accuracy, maps, bases, voice_events
let at = 3;             // the mode shown
let dirty = false;
// what the last Save found (2026-12-21, the user: "warn the user and say what needs to be changed ... Outline the
// problems with red"): [{text, field, warn}] -- field as survival.check_paths names it ("m3.e1.at_once" ...)
let problems = [];
let perkModels = {};    // {kind: {file, scale, turn, triangles}}: the machines' own models (sd_perk_model)
// (2026-12-23) each kind's placeholder prop as picked {kind: file}, the props to pick from, and the defaults
let perkPh = {}, phList = [], phDefault = {};
// (2026-12-24) each perk's HUD badge picture {icons: {kind: {png, file}}, folder}: none -- the text badge (sd_perk_icon)
let perkIcons = { icons: {}, folder: '' };
let cardSounds = {};                // {kind: {file, secs}} the cards with a pickup sound of the user's own (sd_card_sound)
let cardPics = null;                // {card_<kind>: data URL} what each power-up card shows now (sd_card_picture)
// a field's element, named for the red outline: tag(element, 'e1.at_once') -> the element
// a number box that never cuts a value without a word (2026-12-29, the user's 32 bullets a shot was cut to 12 in silence)
function capped(v, step, lo, hi, what, on, width) {
  const cut = (x) => Math.max(lo, Math.min(hi, Number.isFinite(x) ? x : lo));
  const i = num(v, step, (x) => on(cut(x)), width);
  i.onchange = () => {
    const x = Number(i.value), y = cut(x);
    if (i.value !== '' && x !== y) toast(`${what}: ${lo} to ${hi}. ${x} is ${x > hi ? 'more' : 'less'} than it can be, so it is ${y} now.`, 'warn');
    i.value = y;
  };
  return i;
}
const tag = (elm, f) => { elm.dataset.f = 'm' + at + (f ? '.' + f : ''); return elm; };

const BASE_LABEL = (b) => (cat ? (cat.bases.find((x) => x[0] === b) || [b, b])[1] : b);
function mark() { dirty = true; $('#gmState').textContent = 'not saved'; }

// the problems of the mode shown: its fields outlined in red, and what to change at the top
function markProblems() {
  const body = $('#gmBody');
  const mine = problems.filter((p) => !p.field || p.field === 'm' + at || p.field.startsWith('m' + at + '.'));
  if (!mine.length) return;
  const box = el('div');
  box.style.cssText = 'margin:0 0 14px;border:2px solid ' + (mine.some((p) => !p.warn) ? '#d9534f' : '#e0a040')
    + ';border-radius:6px;padding:8px 12px;font-size:13px';
  box.append(el('div', null, mine.some((p) => !p.warn) ? 'Not saved: change these first' : 'Saved, but the PS2 can not do all of it:'));
  const ul = el('ul');
  ul.style.cssText = 'margin:6px 0 0 18px;padding:0';
  for (const p of mine) { const li = el('li', null, p.text); li.style.color = p.warn ? '#e0a040' : '#ff7b72'; ul.append(li); }
  box.append(ul);
  body.prepend(box);
  for (const p of mine) {
    if (!p.field) continue;
    let nodes = [...body.querySelectorAll(`[data-f="${p.field}"]`)];
    if (p.field.endsWith('.at_once') && !/\.e\d+\./.test(p.field)) nodes = [...body.querySelectorAll(`[data-f^="m${at}.e"][data-f$=".at_once"]`)];
    for (const n of nodes) {
      n.style.outline = `2px solid ${p.warn ? '#e0a040' : '#d9534f'}`;
      n.style.outlineOffset = '1px';
      n.title = (n.title ? n.title + '\n' : '') + p.text;
    }
  }
}

function num(v, step, on, width) {
  const i = el('input');
  i.type = 'number';
  i.value = v;
  if (step) i.step = step;
  i.style.width = (width || 64) + 'px';
  i.oninput = () => { on(i.value === '' ? 0 : Number(i.value)); mark(); };
  return i;
}
// a number that may be left empty (null: the character's own, shown greyed)
function maybe(v, hint, on, width) {
  const i = num(v ?? '', 1, () => {}, width);
  i.placeholder = hint;
  i.oninput = () => { on(i.value === '' ? null : Number(i.value)); mark(); };
  return i;
}
function txt(v, on, width) {
  const i = el('input');
  i.value = v || '';
  i.style.width = (width || 140) + 'px';
  i.oninput = () => { on(i.value); mark(); };
  return i;
}
function pick(options, v, on) {
  const s = el('select');
  for (const o of options) {
    const [val, label] = Array.isArray(o) ? o : [o, o];
    s.append(new Option(label, val));
  }
  s.value = v;
  s.style.minWidth = '72px';   // (2026-12-24: wide tables squeezed the Character boxes to no width, unreadable and hard to click)
  s.onchange = () => { on(s.value); mark(); };
  return s;
}
function check(v, label, on) {
  const l = el('label');
  l.style.cssText = 'display:inline-flex;gap:6px;align-items:center';
  const c = el('input');
  c.type = 'checkbox';
  c.checked = !!v;
  c.onchange = () => { on(c.checked); mark(); };
  l.append(c, el('span', null, label));
  return l;
}
function section(title, note) {
  const box = el('div');
  box.style.cssText = 'margin:0 0 18px;border:1px solid var(--line);border-radius:6px;padding:10px 12px';
  const h = el('div', null, title);
  h.style.cssText = 'font:var(--t-head);color:var(--title);margin-bottom:4px';
  box.append(h);
  if (note) { const n = el('div', 'muted', note); n.style.cssText = 'font-size:12px;margin-bottom:8px'; box.append(n); }
  return box;
}
function table(head) {
  const t = el('table');
  t.style.cssText = 'border-collapse:collapse;font-size:12px;width:100%';
  const tr = el('tr');
  for (const h of head) {
    // a heading with what it does when the pointer rests on it: [text, tip]
    const th = el('th', null, Array.isArray(h) ? h[0] : h);
    if (Array.isArray(h)) { th.title = h[1]; th.style.cursor = 'help'; }
    th.style.cssText += ';text-align:left;padding:3px 6px;border-bottom:1px solid var(--line);font-weight:600;white-space:nowrap';
    tr.append(th);
  }
  t.append(tr);
  return t;
}
function row(t, cells) {
  const tr = el('tr');
  for (const c of cells) {
    const td = el('td');
    td.style.cssText = 'padding:3px 6px;vertical-align:top';
    if (c instanceof Node) td.append(c); else td.textContent = c;
    tr.append(td);
  }
  t.append(tr);
  return tr;
}
function small(label, fn, title) {
  const b = el('button', 'ghost', label);
  b.style.cssText = 'padding:1px 7px;font-size:12px';
  if (title) b.title = title;
  b.onclick = fn;
  return b;
}

// ---------------------------------------------------------------- the list
// Settings > Hide Zombies options (2027-01-01): a Zombies mode stays in the list's data, it is only not shown
const noZ = () => !!(window.rdrHideZombies && window.rdrHideZombies());
const hiddenMode = (i) => noZ() && !!data.modes[i]?.survival?.zombies && data.modes[i].base === 'survival';
function zombiesHidden() {
  if (!data) return;
  if (hiddenMode(at)) at = 0;
  drawList(); drawMode();
}
function drawList() {
  const box = $('#gmList');
  box.innerHTML = '';
  // + Survival / + Zombies greyed out once the list has one (2026-12-21, the user); Add a mode… still makes more
  const hasZ = data.modes.some((m) => m.survival && m.survival.zombies);
  const hasS = data.modes.some((m) => m.survival && !m.survival.zombies);
  for (const [id, has, what] of [['#gmAddSurv', hasS, 'Survival'], ['#gmAddZomb', hasZ, 'Zombies']]) {
    const b = $(id);
    if (!b) continue;
    if (!b.dataset.tip) b.dataset.tip = b.title;   // (its own tip, kept for when it is back on)
    b.disabled = has;
    b.style.opacity = has ? '0.45' : '';
    b.title = has ? `There is a ${what} mode already (Add a mode… makes another)` : b.dataset.tip;
  }
  const away = data.modes.filter((m, i) => i !== at && hiddenMode(i)).length;
  data.modes.forEach((m, i) => {
    if (i !== at && hiddenMode(i)) return;   // (the one shown because something in it has to change stays in the list)
    const r = el('div', 'row' + (i === at ? ' sel' : ''));
    r.style.cssText = 'padding:6px 10px;cursor:pointer;height:auto;display:block';
    const bad = problems.some((p) => p.field && (p.field === 'm' + i || p.field.startsWith('m' + i + '.')) && !p.warn);
    r.append(el('div', null, (bad ? '⚠ ' : '') + m.name));
    if (bad) r.firstChild.style.color = '#ff7b72';
    const sub = el('div', 'muted', (m.builtin ? 'the game\'s own' : 'rules: ' + BASE_LABEL(m.base)) + ` · Game Modes ${i + 1}`);
    sub.style.fontSize = '11px';
    r.append(sub);
    r.onclick = () => { at = i; drawList(); drawMode(); };
    box.append(r);
  });
  if (away) {
    const n = el('div', 'muted', `${away} Zombies mode${away > 1 ? 's' : ''} hidden (Settings > Hide Zombies options). Still in your mod.`);
    n.style.cssText = 'font-size:11px;padding:6px 10px';
    box.append(n);
  }
}

// ---------------------------------------------------------------- one mode
// where a box and everything in it is scrolled to (2026-12-28, the user: "changing a setting resets the scroll"): each scrolled
// part known by its section's title and its number in it; returns the function that puts it all back
function keepScroll(box) {
  const of = (n) => {
    let sec = n;
    while (sec.parentNode && sec.parentNode !== box) sec = sec.parentNode;
    return [sec, [...box.children].filter((x) => x.firstElementChild?.textContent === sec.firstElementChild?.textContent).indexOf(sec)];
  };
  const top = box.scrollTop, left = box.scrollLeft, inner = [];
  for (const n of box.querySelectorAll('div')) if (n.scrollTop || n.scrollLeft) {
    const [sec, same] = of(n);
    inner.push([sec.firstElementChild?.textContent, same, [...sec.querySelectorAll('div')].indexOf(n), n.scrollTop, n.scrollLeft]);
  }
  return () => {
    for (const [title, same, k, y, x] of inner) {
      const sec = [...box.children].filter((c) => c.firstElementChild?.textContent === title)[same];
      const n = sec && (k < 0 ? sec : sec.querySelectorAll('div')[k]);
      if (n) { n.scrollTop = y; n.scrollLeft = x; }
    }
    box.scrollTop = top; box.scrollLeft = left;
  };
}

function drawMode() {
  const m = data.modes[at];
  const body = $('#gmBody');
  const back = body.dataset.mode === String(at) ? keepScroll(body) : () => { body.scrollTop = 0; };   // (another mode: from its top)
  body.dataset.mode = String(at);
  body.innerHTML = '';
  $('#gmTitle').textContent = m.name;
  // general
  const g = section('Mode', m.builtin ? 'One of the game\'s own modes: its rules are the game\'s; its menu name and option values can change.'
    : 'A mode of your own in the Game Modes list. Its rules are those of the mode it is based on.');
  const line = el('div');
  line.style.cssText = 'display:flex;gap:10px;align-items:center;flex-wrap:wrap;font-size:13px';
  line.append(el('span', 'muted', 'Name in the menu'), txt(m.name, (v) => { m.name = v; $('#gmTitle').textContent = v; drawList(); }, 180));
  if (!m.builtin) {
    line.append(el('span', 'muted', 'Rules of'), pick(cat.bases, m.base, (v) => {
      m.base = v;
      if (v === 'survival' && !m.survival) m.survival = JSON.parse(JSON.stringify(data.modes.find((x) => x.survival)?.survival || {}));
      drawMode();
    }));
    const up = small('Move up', () => { if (at > 3) { [data.modes[at - 1], data.modes[at]] = [data.modes[at], data.modes[at - 1]]; at--; mark(); drawList(); drawMode(); } });
    const down = small('Move down', () => { if (at < data.modes.length - 1) { [data.modes[at + 1], data.modes[at]] = [data.modes[at], data.modes[at + 1]]; at++; mark(); drawList(); drawMode(); } });
    const del = small('Delete mode', () => {
      if (!confirm(`Delete the mode "${m.name}"?`)) return;
      data.modes.splice(at, 1);
      at = Math.min(at, data.modes.length - 1);
      mark(); drawList(); drawMode();
    });
    line.append(up, down, del);
  }
  g.append(line);
  body.append(g);
  if (m.base === 'survival') drawSurvival(body, m);
  else drawOptions(body, m.base);
  markProblems();
  back();
}

// the option rows of a built-in base (shared by every mode on it) and Power ups
function drawOptions(body, base) {
  const rows = data.options[base] || {};
  for (const [label, values] of Object.entries(rows)) {
    const s = section(label, `The choices of the "${label}" row in Showdown Options (every mode on ${BASE_LABEL(base)}'s rules).`);
    const t = table(['Shown as', 'Value', '']);
    values.forEach((v, i) => row(t, [txt(v[0], (x) => { v[0] = x; }, 160), txt(v[1], (x) => { v[1] = x; }, 90),
      small('Remove', () => { values.splice(i, 1); mark(); drawMode(); })]));
    s.append(t, small('Add a choice', () => { values.push(['new', '0']); mark(); drawMode(); }));
    body.append(s);
  }
  const pu = section('Power ups', 'The "Power ups" row\'s choices (every mode).');
  const t = table(['Shown as', 'Value']);
  data.power_ups.forEach((v) => row(t, [txt(v[0], (x) => { v[0] = x; }, 160), el('span', 'mono', v[1])]));
  pu.append(t);
  body.append(pu);
}

// ---------------------------------------------------------------- Survival
function kinds(sv) { return sv.enemies.map((e) => e.id); }

function drawSurvival(body, m) {
  const sv = m.survival;
  // (no Keep Inventory or Lives here -- 2026-12-24, the user: "Remove lives and keep inventory settings from Studio and
  // have it strictly in the in game settings": the game's own Showdown options page sets them)
  // rules
  const r = section('Rules', 'Rounds come one after another: a break between them, when the shopkeeper comes and the store is open. '
    + 'A player alone always plays a Survival mode; with more players everyone is on one side (each keeps the look of the team colour picked).');
  const l1 = el('div');
  l1.style.cssText = 'display:flex;gap:12px;align-items:center;flex-wrap:wrap;font-size:13px';
  l1.append(el('span', 'muted', 'Seconds before round 1'), num(sv.opening, 1, (v) => { sv.opening = v; }),
    el('span', 'muted', 'Break between rounds (s)'), num(sv.brk, 1, (v) => { sv.brk = v; }),
    el('span', 'muted', '(Lives and Keep Inventory: the game\'s own Showdown options)'));
  const l2 = el('div');
  l2.style.cssText = 'display:flex;gap:12px;align-items:center;flex-wrap:wrap;font-size:13px;margin-top:8px';
  // (the Shopkeeper tick box: in the Store section now -- 2026-12-24, the user: "Move the shopkeeper tick box to the store section")
  l2.append(el('span', 'muted', 'After the last round: its pattern again with'),
  bozOff(sv, endlessNum(sv, 'endless'), 'Black Ops sets how many come'), el('span', 'muted', 'more random enemies each round, up to'),
  bozOff(sv, tag(endlessNum(sv, 'endless_limit'), 'endless_limit'), 'Black Ops sets how many come'),
  el('span', 'muted', 'enemies in a round (0: no limit)'));
  // Black Ops' own rounds (2026-12-28, the user: "Add a 'BOZ' Checkbox option for the way rounds work, use this calculator")
  const lz = tag(el('div', sv.zombies || sv.boz ? '' : 'zm-only'), 'boz');   // (hidden with the Zombies options unless it is on)
  lz.style.cssText = 'font-size:13px;margin-top:10px';
  const bz = check(!!sv.boz, 'BOZ: rounds as in Black Ops zombies', (v) => { sv.boz = v; mark(); drawMode(); });
  bz.title = 'How many zombies, their health and how fast they come follow Black Ops, by the round and the number of players (zombacus.com\'s calculator, "Normal"). '
    + 'Your rounds below then only decide which kinds come. Special rounds: 6 a player in the first two, 8 after.';
  // (2026-12-29, the user: "the max zombie count is only 18 seemingly. I'd like that increased to 30 on the BOZ round settings")
  const bzm = tag(capped(sv.boz_max ?? 30, 1, 1, 90, 'Most zombies at once', (v) => { sv.boz_max = Math.round(v); }, 54), 'boz_max');
  bzm.title = 'How many zombies can be up at the same time in a BOZ round (Black Ops: 24). Each kind\'s own "At once" still holds.';
  bzm.disabled = !sv.boz;
  const bzl = el('span');
  bzl.style.cssText = 'display:inline-flex;gap:6px;align-items:center;margin-left:14px';
  // (2026-12-29, the user: "zombies may be spawning in too many too quick")
  const bzp = tag(capped(sv.boz_pace ?? 70, 5, 20, 300, 'Spawn pace', (v) => { sv.boz_pace = Math.round(v); if (sv.boz) drawMode(); }, 54), 'boz_pace');
  bzp.title = 'How fast they come in: 100 is Black Ops\' own pace. There they have a window to get through first; here they come up near the players, so less feels the same.';
  bzp.disabled = !sv.boz;
  bzl.append(el('span', 'muted', 'Most zombies at once'), bzm, el('span', 'muted', 'Spawn pace %'), bzp);
  lz.append(bz, bzl);
  if (sv.boz) lz.append(bozTable(sv));
  const l3 = el('div');
  l3.style.cssText = 'display:flex;gap:12px;align-items:center;flex-wrap:wrap;font-size:13px;margin-top:8px';
  const rd = tag(num(sv.regen_delay ?? 5, 0.5, (v) => { sv.regen_delay = Math.max(0, v); }, 54), 'regen_delay');
  rd.title = 'Seconds without being hurt before health starts coming back';
  const rr = tag(num(sv.regen_rate || 0, 1, (v) => { sv.regen_rate = Math.max(0, v); }, 54), 'regen_rate');
  rr.title = 'Health back each second once it has started (0: health does not come back by itself). A character has 100 to 600 health.';
  l3.append(el('span', 'muted', 'Health comes back after'), rd,
    el('span', 'muted', 's unhurt, at'), rr, el('span', 'muted', 'a second (0: off)'));
  // enemies' health growing each round (2026-12-22)
  const l4 = el('div');
  l4.style.cssText = 'display:flex;gap:12px;align-items:center;flex-wrap:wrap;font-size:13px;margin-top:8px';
  const zDef = !!sv.zombies;
  const hs = tag(num(sv.hp_step ?? (zDef ? 10 : 0), 1, (v) => { sv.hp_step = Math.max(0, v); }, 54), 'hp_step');
  hs.title = 'How much stronger the enemies get each round after the first (0: the same every round)';
  const hk = pick([['pct', '% of their health'], ['add', 'health']], sv.hp_kind || 'pct', (v) => { sv.hp_kind = v; });
  const hc = tag(num(sv.hp_cap ?? (zDef ? 20 : 0), 1, (v) => { sv.hp_cap = Math.max(0, Math.min(zDef ? 40 : 999, Math.round(v))); }, 54), 'hp_cap');
  hc.title = zDef ? 'The last round they get stronger; after it they stay as strong (round 40 at the latest)' : 'The last round they get stronger; after it they stay as strong (0: no end)';
  // Black Ops' zombie health (2026-12-23, the user): 150 at round 1, +100 a round to round 9, then x1.1 a round
  // (round 10: 1,045) -- every enemy's health that, in place of its own and the growth above
  const bo = check(!!sv.bo_health, 'BO Zombie Health', (v) => { sv.bo_health = v; boState(v); });
  bo.title = 'Black Ops zombies\' health: 150 at round 1, 100 more each round to round 9 (950), then 1.1 times the round '
    + 'before (round 10: 1,045; round 20: 2,710). Every enemy of the mode gets that health in place of its own.';
  // its strength (2026-12-23, the user: "a bit too extreme currently and probably be about half of the BO formula")
  const bop = tag(num(sv.bo_pct ?? 50, 5, (v) => { sv.bo_pct = Math.max(5, Math.min(500, v)); }, 54), 'bo_pct');
  bop.title = 'How strong the Black Ops health is, in percent of the real formula (50: half -- round 1 is 75, round 10 is 523; 100: the real one)';
  const bpl = el('span', 'muted', '% of it');
  // (2026-12-28, the user: "Zombie health increasing should cap at round 40")
  const bcl = el('span', 'muted', 'growing up to round');
  const bc40 = tag(num(sv.bo_cap || 40, 1, (v) => { sv.bo_cap = Math.max(1, Math.min(40, Math.round(v))); if (sv.boz) drawMode(); }, 54), 'bo_cap');
  bc40.min = '1'; bc40.max = '40';
  bc40.title = 'The last round their Black Ops health grows; after it they stay as strong (1 to 40)';
  const boState = (on) => { hs.disabled = hc.disabled = on; hk.disabled = on; bop.disabled = bc40.disabled = !on; bpl.style.opacity = bcl.style.opacity = on ? 1 : 0.5; };
  boState(!!sv.bo_health || !!sv.boz);
  for (const x of [hs, hk, hc]) bozOff(sv, x, 'Black Ops sets their health');
  if (!sv.zombies && !sv.bo_health && !sv.boz) for (const x of [bo, bop, bpl, bcl, bc40]) x.classList.add('zm-only');
  if (sv.boz) { bo.style.display = 'none'; bpl.textContent = '% of the Black Ops health (BOZ)'; }
  l4.append(el('span', 'muted', 'Enemies\' health: each round'), hs, hk, el('span', 'muted', 'more, up to round'), hc,
    ...(zDef ? [] : [el('span', 'muted', '(0: no end)')]), bo, bop, bpl, bcl, bc40);
  if (sv.zombies) {   // crawlers (2026-12-23, the user: "Creating a crawler should come from exploding a zombie without killing it")
    const hasCrawl = (sv.enemies || []).some((e) => e.ai === 'zombie_crawl');
    const bc = check(sv.blast_crawl ?? true, 'Explosions that don\'t kill make crawlers', (v) => { sv.blast_crawl = v; });
    bc.title = 'A zombie a player\'s dynamite (or any explosive) hurts but does not kill gets up as a crawler: it crawls, '
      + 'swings and dies on the ground, with the health it had left. Needs a kind of enemy with the AI "Zombie, crawls" '
      + '(at once 1 or more; leave it out of the rounds to have crawlers only from explosions). Xbox.'
      + (hasCrawl ? '' : ' -- this mode has no crawling kind yet.');
    l4.append(bc);
    // (2026-12-29, the user: "add some slow variants to the running crawlers")
    const cs = tag(capped(sv.crawl_slow ?? 60, 5, 0, 100, 'Slow crawlers', (v) => { sv.crawl_slow = v; }, 50), 'crawl_slow');
    cs.title = 'Of the running kinds\' crawlers, how many are slow ones (0: none, 100: all). Xbox.';
    const cx = tag(capped(sv.crawl_slow_speed ?? 0.45, 0.05, 0.1, 1, 'Slow crawlers\' speed', (v) => { sv.crawl_slow_speed = +v.toFixed(2); }, 56), 'crawl_slow_speed');
    cx.title = 'How fast a slow one is (1: as the fast crawlers)';
    l4.append(el('span', 'muted', 'Running crawlers:'), cs, el('span', 'muted', '% are slow, at speed ×'), cx);
    // (2026-12-29, the user: "runner zombies should have slower run, and then late runs start running at this speed instead")
    const rp = tag(capped(sv.run_early ?? 0.75, 0.05, 0.3, 1, 'Runners\' early speed', (v) => { sv.run_early = +v.toFixed(2); }, 56), 'run_early');
    rp.title = 'How fast the running kinds are in the early rounds (1: at the speed set for them in Enemies). Xbox.';
    const rr = tag(capped(sv.run_full ?? 15, 1, 1, 999, 'Runners at full speed', (v) => { sv.run_full = v; }, 50), 'run_full');
    rr.title = 'From this round on they run at the speed set for them in Enemies';
    l4.append(el('span', 'muted', 'Runners: speed ×'), rp, el('span', 'muted', 'until round'), rr, el('span', 'muted', '(full speed from there on)'));
    // (the mode-wide Dismemberment box is gone -- 2026-12-24, the user: "remove the option for Dismemberment since we
    // have it per enemy and per weapon": each enemy kind's Dismember box, each weapon's chances in Weapons / Pack-a-Punch)
  }
  // no combo multiplier: a flat pay a kill (2026-12-22, the user: "For Zombies mode, have the option to get rid of the
  // combo multiplier and have enemies reward a specified amount. Still keep the hits awarding money")
  const l5 = el('div');
  l5.style.cssText = 'display:flex;gap:12px;align-items:center;flex-wrap:wrap;font-size:13px;margin-top:8px';
  const kp = tag(num(sv.kill_pay ?? 60, 10, (v) => { sv.kill_pay = Math.max(0, Math.round(v)); }, 64), 'kill_pay');
  const hp = tag(num(sv.head_pay ?? 100, 10, (v) => { sv.head_pay = Math.max(0, Math.round(v)); }, 64), 'head_pay');
  const mp = tag(num(sv.melee_pay ?? 130, 10, (v) => { sv.melee_pay = Math.max(0, Math.round(v)); }, 64), 'melee_pay');
  mp.title = 'A kill with a punch, the knife or a grab throw';
  // explosive and fire kills (2026-12-22, the user): dynamite, the Molotov, Snake Oil in hand
  const bp = tag(num(sv.blast_pay ?? 60, 10, (v) => { sv.blast_pay = Math.max(0, Math.round(v)); }, 64), 'blast_pay');
  bp.title = 'A kill with dynamite (the weapon in hand)';
  const fp = tag(num(sv.fire_pay ?? 60, 10, (v) => { sv.fire_pay = Math.max(0, Math.round(v)); }, 64), 'fire_pay');
  fp.title = 'A kill with a Molotov or Snake Oil (the weapon in hand)';
  const flat = (on) => { kp.disabled = hp.disabled = mp.disabled = bp.disabled = fp.disabled = !on; };
  const nc = check(!!sv.no_combo, 'No combo multiplier: each kill pays', (v) => { sv.no_combo = v; flat(v); });
  nc.title = 'The game\'s kill bounty and its combo multiplier are left out; every enemy killed pays this much instead '
    + '(hits on enemies still pay as they do). The enemies\' own Reward is not paid then.';
  flat(!!sv.no_combo);
  l5.append(nc, el('span', 'muted', '$'), kp, el('span', 'muted', 'a headshot kill $'), hp,
    el('span', 'muted', 'a melee kill (punch, knife, throw) $'), mp, el('span', 'muted', 'explosive $'), bp,
    el('span', 'muted', 'fire $'), fp);
  if (sv.zombies) {   // a hit that does not kill (2026-12-24, the user: hits "awards no hitmarker money")
    const hitp = tag(num(sv.hit_pay ?? 10, 5, (v) => { sv.hit_pay = Math.max(0, Math.min(1000, Math.round(v))); }, 56), 'hit_pay');
    hitp.title = 'Money for each hit on a zombie that does not kill it (Black Ops: 10). 0: none. Xbox.';
    l5.append(el('span', 'muted', 'each hit $'), hitp);
    // (2026-12-28, the user: "I need a limiter on this so you don't constantly hear the same sounds over and over")
    const rest = tag(num(sv.voice_rest ?? 10, 1, (v) => { sv.voice_rest = Math.max(0, Math.min(120, Number.isFinite(v) ? v : 10)); }, 50), 'voice_rest');
    rest.title = 'Once any zombie has made a sound, none makes that same one again for this many seconds (0: no limit). Xbox.';
    l5.append(el('span', 'muted', 'a zombie sound repeats after'), rest, el('span', 'muted', 's at the earliest'));
  }
  {   // the money each player starts the match with (2026-12-24, the user: "add a setting to game rules for how much money
      // the players start with")
    const sm = tag(num(sv.start_money ?? 0, 50, (v) => { sv.start_money = Math.max(0, Math.min(1000000, Math.round(v))); }, 70), 'start_money');
    sm.title = 'The money each player has when the match starts (Black Ops: 500). Xbox.';
    l5.append(el('span', 'muted', 'players start with $'), sm);
  }
  // (the mode-wide "Zombies stun player" / "Player stuns zombies" boxes are gone -- 2026-12-24, the user: "redundant now
  // with our new settings": each enemy kind's own Stun choice and flinch %, Enemies section)
  // far zombies (2026-12-24, the user: "when zombies get too far from the player ... respawn close to the player
  // without lowering the remaining enemy counter")
  // (on unless switched off -- 2026-12-24, the user: "Zombies still don't respawn when far from the player, add an
  // option for this and allow the user set max distance")
  const farNow = sv.far_m ?? 45;
  const farOn = check(farNow > 0, 'Respawn far zombies:', (v) => { sv.far_m = v ? (sv.far_m_was || 45) : 0; drawMode(); });
  const farM = num(farNow || sv.far_m_was || 45, 5, (v) => { sv.far_m = sv.far_m_was = Math.max(5, Math.min(500, v)); mark(); }, 50);
  const farS = num(sv.far_secs ?? 10, 1, (v) => { sv.far_secs = Math.max(1, Math.min(120, v)); mark(); }, 44);
  farM.disabled = farS.disabled = !(farNow > 0);
  farOn.title = 'A zombie this far from every player for this long is taken away (no pay, the enemy count the same) and '
    + 'comes in again near a player. Xbox for now.';
  // the spread spawns used near the players only (2026-12-24, the user: "Make sure zombies will spawn at the spawns in
  // a certain radius of the player")
  const nearNow = sv.spawn_near_m ?? 35;
  const nearOn = check(nearNow > 0, 'Spawn near the player: within', (v) => { sv.spawn_near_m = v ? (sv.spawn_near_was || 35) : 0; drawMode(); });
  const nearM = num(nearNow || sv.spawn_near_was || 35, 5, (v) => { sv.spawn_near_m = sv.spawn_near_was = Math.max(15, Math.min(500, v)); mark(); }, 50);
  nearM.disabled = !(nearNow > 0);
  nearOn.title = 'On a map with spread zombie spawns (3D editor > Zombies > Spread zombie spawns): each zombie comes in at '
    + 'one of the spawns within this distance of a player (never nearer than 12 m). Off: any spawn of the map. Xbox.';
  l5.append(farOn, farM, el('span', 'muted', 'm away for'), farS, el('span', 'muted', 's'),
    nearOn, nearM, el('span', 'muted', 'm'));
  // special rounds (2026-12-22, the user: "a unique type of round that will only spawn specifically selected zombies at
  // what ever selected round(s) ... start the 5th, 6th, or 7th round, and from then on, be every 5th round")
  const sp = sv.special || (sv.special = { on: false, kinds: [], first: [5, 6, 7], every: 5, count: 0 });
  const l6 = tag(el('div'), 'special');
  l6.style.cssText = 'display:flex;gap:12px;align-items:center;flex-wrap:wrap;font-size:13px;margin-top:8px';
  const spFirst = el('input');
  spFirst.value = (sp.first || [5]).join(', ');
  spFirst.style.width = '80px';
  spFirst.title = 'The first special round: one of these, picked at random each match (up to 4, e.g. 5, 6, 7)';
  spFirst.onchange = () => {
    sp.first = spFirst.value.split(/[ ,]+/).map((x) => parseInt(x, 10)).filter((x) => x > 0 && x < 100).slice(0, 4);
    if (!sp.first.length) sp.first = [5];
    spFirst.value = sp.first.join(', ');
    mark();
  };
  const spEvery = num(sp.every || 5, 1, (v) => { sp.every = Math.max(1, Math.round(v)); }, 44);
  spEvery.title = 'Then one every this many rounds';
  const spCount = num(sp.count || 0, 1, (v) => { sp.count = Math.max(0, Math.round(v)); }, 44);
  spCount.title = 'How many enemies come in it (0: as many as that round would have)';
  // its own "At once" (2026-12-23, the user: "a unique option for the special round zombies so that they can have as
  // many as needed without counting towards a regular rounds limit"): each ticked kind can have this many up in a
  // special round; a kind only special rounds call is counted apart from the regular rounds' total (90 on the Xbox)
  const spAt = num(sp.at_once || 0, 1, (v) => { sp.at_once = Math.max(0, Math.min(90, Math.round(v))); }, 44);
  spAt.title = 'How many of each ticked kind can be up at once in a special round (0: its own "At once"). Kinds only '
    + 'special rounds call do not count toward the regular rounds\' total.';
  const spKinds = el('span');
  spKinds.style.cssText = 'display:flex;gap:8px;flex-wrap:wrap';
  for (const e of sv.enemies) {
    spKinds.append(check((sp.kinds || []).includes(e.id), e.name, (v) => {
      sp.kinds = v ? [...new Set([...(sp.kinds || []), e.id])] : (sp.kinds || []).filter((x) => x !== e.id);
    }));
  }
  const spOn = check(!!sp.on, 'Special rounds: only', (v) => { sp.on = v; });
  spOn.title = 'Rounds where only the ticked enemy types come (none of the round\'s own), its panel says "Special Round"';
  // its banner (2026-12-23, the user: "the ability to change the "Special Round" text or the ability to remove it")
  const spText = el('input');
  spText.value = sp.text ?? 'Special Round';
  spText.maxLength = 23;
  spText.style.width = '140px';
  spText.placeholder = '(none: just "Round N")';
  spText.title = 'The words after "Round N - " as it starts. Empty: the banner says only "Round N".';
  spText.onchange = () => { sp.text = spText.value.trim(); mark(); };
  l6.append(spOn, spKinds, el('span', 'muted', 'first at round'), spFirst, el('span', 'muted', 'then every'), spEvery,
    el('span', 'muted', 'rounds,'), spCount, el('span', 'muted', 'enemies (0: the round\'s own count),'), spAt,
    el('span', 'muted', 'at once of each (0: its own); banner "Round N -'), spText,
    el('span', 'muted', '"'));
  const l7 = el('div');
  l7.style.cssText = 'display:flex;gap:12px;align-items:center;flex-wrap:wrap;font-size:13px;margin-top:8px';
  const nOwn = Object.keys(sv.weapon_stats || {}).length;
  // (2026-12-25, the user: "a 'Zombie Base Weapon settings' button for separate settings from the normal games weapon
  // settings"): this mode's own -- base stats, and Max ammo / fire rate / stun over the Weapons tab's
  const nX = Object.keys(sv.weapon_extras || {}).length;
  l7.append(small(sv.zombies ? 'Zombie base weapon settings…' : 'Weapon settings…', () => weaponSettings(sv),
    'Each weapon\'s damage, clip, ammo, fire rate, range, Max ammo and stun… for this mode only (the Weapons tab stays as it is for the other modes)'),
    el('span', 'muted', (nOwn || nX) ? `${Math.max(nOwn, nX)} weapon(s) changed for this mode` : 'the game\'s own weapons'));
  if (sv.zombies && cat.boz_guns) l7.append(tag(small('BOZ Weapon Balancing…', () => bozGuns(sv),
    'Every plain gun plays like one of Black Ops\' zombies guns: its damage, clip and ammo (Pack-a-Punched ones keep your own numbers)'), 'boz_guns'),
    el('span', 'muted', (sv.boz_guns || {}).on ? 'on' : 'off'));
  // the weapons a player can carry (2026-12-23, the user: "a limit to the amount of weapons you can have to be, 2 primaries,
  // and a throwable with an added perk called, Mule Kick that will allow the user to have up to 3 primaries and all
  // throwables ... when full on weapons, ask to swap current weapon to (new weapon)")
  const l8 = el('div');
  l8.style.cssText = 'display:flex;gap:12px;align-items:center;flex-wrap:wrap;font-size:13px;margin-top:8px';
  const wOn = el('input'); wOn.type = 'checkbox'; wOn.checked = sv.weapon_limit ?? !!sv.zombies;
  wOn.onchange = () => { sv.weapon_limit = wOn.checked; mark(); };
  const gl = num(sv.gun_limit ?? 2, 1, (v) => { sv.gun_limit = Math.max(1, Math.min(9, v)); }, 44);
  const tl = num(sv.throw_limit ?? 1, 1, (v) => { sv.throw_limit = Math.max(0, Math.min(9, v)); }, 44);
  const ml = num(sv.mule_guns ?? 3, 1, (v) => { sv.mule_guns = Math.max(1, Math.min(9, v)); }, 44);
  const wl = el('label'); wl.style.cssText = 'display:flex;gap:6px;align-items:center';
  wl.append(wOn, el('span', null, 'Weapon limit:'));
  wl.title = 'A player carries this many guns and throwables at most. A gun bought or from the box when full takes the place '
    + 'of the one in hand; one picked up when full is offered: "Press X to swap <in hand> for <new>". Mule Kick: more guns (one throwable still). The knife is always carried and not counted; the Hunting Knife takes its place.';
  l8.append(wl, gl, el('span', 'muted', 'guns,'), tl, el('span', 'muted', 'throwable(s); with Mule Kick'), ml, el('span', 'muted', 'guns (PS2: the gun in hand is never the one swapped out)'));
  r.append(l1, l2, lz, l3, l4, l5, l6, l7, l8);
  const maps = tag(el('div'), 'maps');
  maps.style.cssText = 'display:flex;gap:10px;flex-wrap:wrap;margin-top:8px;font-size:12px';
  maps.append(el('span', 'muted', 'Played on'));
  for (const [id, name] of [...cat.maps, ...(cat.maps_own || []).map(([m, n]) => [m, `${n} (your map)`])]) {
    maps.append(check(sv.maps.includes(id), name, (v) => {
      sv.maps = v ? [...new Set([...sv.maps, id])] : sv.maps.filter((x) => x !== id);
    }));
  }
  r.append(maps);
  if (sv.zombies) {   // the mystery box (its spots: Level > Zombies > Mystery box, on a Zombies map)
    // what it gives: each weapon with a weight, its chance shown (2026-12-21, the user: "a probability list ... add
    // and remove weapons")
    const l4 = el('div');
    l4.style.cssText = 'margin-top:10px;font-size:12px';
    const guns = cat.zguns || [];
    const label = (id) => (guns.find((g) => g[0] === id) || [id, id])[1];
    sv.box_weapons = sv.box_weapons || (cat.zombie && cat.zombie.box_weapons) || [];
    sv.box_weights = sv.box_weights || {};
    sv.box_cartridges = sv.box_cartridges || {};   // (2026-12-24: each weapon's ammo and first round, as the store's)
    sv.box_from = sv.box_from || {};
    const head = el('div');
    head.style.cssText = 'display:flex;gap:8px;align-items:center;flex-wrap:wrap';
    const price = tag(num(sv.box_price ?? 950, 50, (v) => { sv.box_price = Math.max(0, v); }, 60), 'box_price');
    head.append(el('b', null, 'Mystery box'), el('span', 'muted', '$'), price,
      el('span', 'muted', `a weapon at random: the more weight, the likelier (at most ${BOX_MOST} weapons; the PS2 has the first 16)`),
      small('Show in 3D Editor', () => show3d(sv, { kind: 'box', i: 0 }), 'Open the map in the 3D editor, looking at the box (place one there with Zombies > Mystery box)'));
    l4.append(head);
    // several boxes on a map, one in use (2026-12-28)
    const mv = el('div');
    mv.style.cssText = 'display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:6px';
    const mvN = tag(num(sv.box_move ?? 15, 5, (v) => { sv.box_move = Math.max(0, Math.min(100, Math.round(v))); }, 52), 'box_move');
    mvN.title = 'The chance each spin has of sending the box to another of its places on the map. The money is given back. Needs two or more boxes on the map.';
    const mvB = check(sv.box_beam !== false, 'Light beam over the box in use', (v) => { sv.box_beam = v; });
    mvB.title = 'A shaft of pale fog from the box up into the sky, with thin electric arcs crackling up it, so the players see where it is';
    mv.append(el('span', 'muted', 'Chance to move to another place, each spin'), mvN, el('span', 'muted', '%'), mvB);
    // (2026-12-29, the user: "Mystery box should have guranteed weapon hits for the first 3-5 spins")
    const sure = (Array.isArray(sv.box_sure) && sv.box_sure.length === 2 ? sv.box_sure : [3, 5]).slice();
    const setSure = (k, v) => { sure[k] = Math.round(v); sv.box_sure = sure.slice(); };
    const suA = tag(capped(sure[0], 1, 0, 99, 'First spins', (v) => setSure(0, v), 46), 'box_sure');
    const suB = capped(sure[1], 1, 0, 99, 'First spins', (v) => setSure(1, v), 46);
    suA.title = suB.title = 'The box can not move away in the first spins of a match: how many is picked between these two each match (0 and 0: none)';
    mv.append(el('span', 'muted', 'First spins always give a weapon: from'), suA, el('span', 'muted', 'to'), suB, el('span', 'muted', 'spins'));
    l4.append(mv);
    l4.append(drawOwnLooks('Mystery box models (every map; put in by the next Build)', [['box', 'Box', 'where the box is; stands on its spot, its front +Z, 1.3 x 0.62 x 0.64 m'],
      ['box_lid', 'Lid', 'turns open about its file\'s 0, 0, 0 (its hinge), lying toward +Z. A box of your own without one has no lid'],
      ['box_off', 'Not here', 'at every place the box is not at the moment']]));
    const t = el('table');
    t.style.cssText = 'border-collapse:collapse;font-size:12px;margin-top:4px;width:auto';
    const total = () => sv.box_weapons.reduce((a, w) => a + Math.max(0, +(sv.box_weights[w] ?? 10)), 0) || 1;
    const redraw = () => { mark(); drawMode(); };
    sv.box_weapons.forEach((w, i) => {
      const tr = el('tr');
      const wt = num(sv.box_weights[w] ?? 10, 1, (v) => { sv.box_weights[w] = Math.max(0, Math.min(999, v)); redraw(); }, 52);
      const pct = el('span', 'muted', (100 * Math.max(0, +(sv.box_weights[w] ?? 10)) / total()).toFixed(1) + '%');
      const ca = num(sv.box_cartridges[w] ?? 60, 10, (v) => { sv.box_cartridges[w] = Math.max(1, Math.min(1020, v)); mark(); }, 56);
      ca.title = 'Cartridges: the ammo this weapon comes with from the box';
      const fr = num(sv.box_from[w] ?? 1, 1, (v) => { sv.box_from[w] = Math.max(1, Math.min(63, v)); mark(); }, 44);
      fr.title = 'From round: the box gives this weapon from this round on';
      for (const c of [el('span', null, label(w)), document.createTextNode('weight'), wt, pct,
        document.createTextNode('cartridges'), ca, document.createTextNode('from round'), fr,
        small('Remove', () => { sv.box_weapons.splice(i, 1); delete sv.box_weights[w]; delete sv.box_cartridges[w];
          delete sv.box_from[w]; redraw(); })]) {
        const td = el('td'); td.style.padding = '2px 8px 2px 0'; td.append(c); tr.append(td);
      }
      t.append(tr);
    });
    l4.append(t);
    const add = el('div');
    add.style.cssText = 'display:flex;gap:6px;align-items:center;margin-top:4px';
    const pickW = el('select');
    for (const [id, name] of guns) if (!sv.box_weapons.includes(id)) pickW.append(new Option(name, id));
    const addB = small('Add to the box', () => {
      if (!pickW.value) return;
      if (sv.box_weapons.length >= BOX_MOST) { toast(`At most ${BOX_MOST} weapons in the box`, 'warn'); return; }
      sv.box_weapons.push(pickW.value); sv.box_weights[pickW.value] = 10; redraw();
    });
    add.append(pickW, addB);
    l4.append(add);
    l4.title = 'Doors, wall buys and the boxes are placed on the map in Level > Zombies (Door / debris, Wall buy, Mystery box).';
    r.append(l4);
  }
  {   // the players' start weapons (2026-12-24, the user: "Add an option for overriding players 'start weapon loadout'")
    const l7 = el('div');
    l7.style.cssText = 'margin-top:10px;font-size:12px';
    const guns = cat.zguns || [];
    const label = (id) => (guns.find((g) => g[0] === id) || [id, id])[1];
    sv.start_loadout = sv.start_loadout || [];
    const redraw = () => { mark(); drawMode(); };
    const on = check(!!sv.start_loadout_on, 'Start loadout: the players start with these weapons (and nothing else)',
      (v) => { sv.start_loadout_on = v; redraw(); });
    on.title = 'Off: the level\'s own start weapons. On: half a second into the match (and after Restart Level) each '
      + 'player has only the weapons listed, the first one in hand. An empty list: fists only. Xbox.';
    l7.append(on);
    // the knife every player always carries in a Zombies match (2026-12-25, the user: "In the "Start Loadout" Show the
    // knife that's always given with the option of changing it's ammo but no option of removing it")
    const knifeRow = (t) => {
      const tr = el('tr');
      const ca = num(sv.knife_ammo ?? 1, 1, (v) => { sv.knife_ammo = Math.max(1, Math.min(99, Math.round(v))); mark(); }, 56);
      ca.title = 'How many knives it has (the Hunting Knife, picked up, takes its place)';
      const nm = el('span', null, 'Knife (always carried)');
      nm.title = 'Every player always has the knife in a Zombies match; it is not counted as the throwable and cannot be taken out';
      for (const c of [nm, document.createTextNode('cartridges'), ca, el('span', 'muted', 'always given')]) {
        const td = el('td'); td.style.padding = '2px 8px 2px 0'; td.append(c); tr.append(td);
      }
      t.append(tr);
    };
    if (sv.zombies && !sv.start_loadout_on) {
      const t = el('table');
      t.style.cssText = 'border-collapse:collapse;font-size:12px;margin-top:4px;width:auto';
      knifeRow(t);
      l7.append(t);
    }
    if (sv.start_loadout_on) {
      const t = el('table');
      t.style.cssText = 'border-collapse:collapse;font-size:12px;margin-top:4px;width:auto';
      if (sv.zombies) knifeRow(t);
      sv.start_loadout.forEach((w, i) => {
        const tr = el('tr');
        const ca = num(w.cartridges ?? 60, 10, (v) => { w.cartridges = Math.max(0, Math.min(1020, v)); mark(); }, 56);
        for (const c of [el('span', null, (i === 0 ? '(in hand) ' : '') + label(w.weapon)), document.createTextNode('cartridges'), ca,
          small('Up', () => { if (i) { sv.start_loadout.splice(i - 1, 0, sv.start_loadout.splice(i, 1)[0]); redraw(); } }, 'Earlier in the list (the first is put in hand)'),
          small('Remove', () => { sv.start_loadout.splice(i, 1); redraw(); })]) {
          const td = el('td'); td.style.padding = '2px 8px 2px 0'; td.append(c); tr.append(td);
        }
        t.append(tr);
      });
      l7.append(t);
      const add = el('div');
      add.style.cssText = 'display:flex;gap:6px;align-items:center;margin-top:4px';
      const pickW = el('select');
      for (const [id, name] of guns) if (!sv.start_loadout.some((w) => w.weapon === id) && !(sv.zombies && /^knife$/i.test(id))) pickW.append(new Option(name, id));
      add.append(pickW, small('Add to the start loadout', () => {
        if (!pickW.value) return;
        if (sv.start_loadout.length >= 12) { toast('At most 12 start weapons', 'warn'); return; }
        sv.start_loadout.push({ weapon: pickW.value, cartridges: 60 }); redraw();
      }));
      l7.append(add);
    }
    r.append(l7);
  }
  body.append(r);
  drawDowned(body, sv);
  drawShield(body, sv);
  drawPowerups(body, sv);
  drawTraps(body, sv);
  drawEnemies(body, sv);
  drawRounds(body, sv);
  drawShop(body, sv);
  drawPerks(body, sv);
  drawMusic(body, sv);
  drawEnd(body, sv);
}

// downed and revived, the banks and the computer's players (2026-12-26, the user: "a whole bleed out system of going into a
// crawl animation, being able to shoot your pistol and crawl around slowly while on a countdown until you bleed out and
// die ... reviving a downed player ... halved when you have Quick Revive", "I want all players to have their own banks",
// "make them some ai that will try and train the zombies"). Not set: on / own / on in a Zombies mode, off / shared / off
// in another Survival one (survival.py down_rules, banks_rule, ally_bots)
function drawDowned(body, sv) {
  const line = () => { const l = el('div'); l.style.cssText = 'display:flex;gap:12px;align-items:center;flex-wrap:wrap;font-size:13px;margin-top:6px'; return l; };
  const s = section('Downed & reviving', 'A player whose health runs out goes down instead of dying: crawling slowly, able to shoot '
    + 'the pistol, with a countdown until they bleed out and die. Another player revives them by holding the use button beside them. One who dies watches the others, and is back when they survive the round. Xbox for now.');
  const dn = sv.down || {};
  const put = (k, v) => { sv.down = { ...(sv.down || {}), [k]: v, v: 2 }; };   // (v 2: the crawl default is no longer 25 %; 7.5 since 2026-12-27)
  const on = dn.on ?? !!sv.zombies;
  const n = (k, dflt, step, lo, hi, tip) => {
    const i = tag(num(dn[k] ?? dflt, step, (v) => { put(k, Math.max(lo, Math.min(hi, Number.isFinite(v) ? v : dflt))); }, 56), 'down.' + k);
    i.title = tip; i.disabled = !on;
    return i;
  };
  const l1 = line(), l2 = line();
  l1.append(check(on, 'Players go down before they die', (v) => { put('on', v); drawMode(); }),
    el('span', 'muted', 'bleed out after'), n('bleed', 45, 5, 5, 600, 'Seconds a downed player has before they die'), el('span', 'muted', 's'),
    el('span', 'muted', 'crawl speed'), n('crawl', 7.5, 0.5, 1, 100, 'How fast a downed player crawls, % of a normal run'), el('span', 'muted', '%'),
    el('span', 'muted', 'Bullets while down'), n('gun', 32, 1, 0, 999, 'The bullets a downed player\'s pistol has (their own weapons and ammo are back when they are revived)'));
  l2.append(el('span', 'muted', 'Revive: hold for'), n('hold', 5, 0.5, 0.5, 60, 'Seconds the use button is held beside a downed player to revive them'),
    el('span', 'muted', 's, with Quick Revive'), n('quick', 2.5, 0.25, 0.25, 60, 'The same for a player who has the Quick Revive perk'),
    el('span', 'muted', 's; back up with'), n('health', 50, 5, 1, 100, 'The health a revived player gets up with, % of their full health'), el('span', 'muted', '% health'));
  const l5 = line();
  l5.append(el('span', 'muted', 'Going down costs'), n('lose', 5, 1, 0, 100, 'The share of their money a player loses going down (0: none). The teammate who revives them gets it. Needs "each player has their own bank"'),
    el('span', 'muted', '% of their money, at most $'), n('losemax', 500, 50, 0, 1000000, 'The most a player can lose going down'),
    el('span', 'muted', '(the teammate who revives them gets it)'),
    check(on && (dn.perks ?? true), 'and all their perks', (v) => { put('perks', v); }));
  s.append(l1, l2, l5);
  const m = section('Money and computer players');
  const l3 = line(), l4 = line();
  l3.append(el('span', 'muted', 'Money'), tag(pick([['own', 'each player has their own bank'], ['shared', 'shared: every kill pays every player']],
    sv.banks || (sv.zombies ? 'own' : 'shared'), (v) => { sv.banks = v; }), 'banks'),
    el('span', 'muted', '(own: whoever makes the kill, hit or repair is paid). Xbox for now.'));
  const ab = check(sv.ally_bots ?? !!sv.zombies, 'Computer players fight as allies and train the zombies', (v) => { sv.ally_bots = v; });
  ab.title = 'They never attack the players or each other: they run around the zombies, keep away from them and shoot them. Xbox for now.';
  l4.append(ab);
  m.append(l3, l4);
  body.append(s, m);
}

// the shield (2026-12-27, the user: build tables, three parts to find, 1,000 health, a new one free once it breaks). Its
// table and parts are placed on the map in the 3D editor (survival.py shield_rules)
function drawShield(body, sv) {
  const s = section('Shield', 'Players find three parts on the map and build a shield at the build table. It takes the hits until its health '
    + 'is gone; then a new one is picked up at the table for free. Xbox for now.');
  const sh = sv.shield || {}, on = sh.on ?? !!sv.zombies;
  const put = (k, v) => { sv.shield = { ...(sv.shield || {}), [k]: v }; };
  const l = el('div');
  l.style.cssText = 'display:flex;gap:12px;align-items:center;flex-wrap:wrap;font-size:13px;margin-top:6px';
  const hp = tag(num(sh.health ?? 1000, 50, (v) => { put('health', Math.max(1, Math.min(100000, Number.isFinite(v) ? Math.round(v) : 1000))); }, 70), 'shield.health');
  hp.title = 'The damage it takes before it breaks';
  hp.disabled = !on;
  l.append(check(on, 'Players can build a shield', (v) => { put('on', v); drawMode(); }), el('span', 'muted', 'health'), hp,
    small('Show in 3D Editor', () => show3d(sv, { kind: 'shieldtable', i: 0 }),
      'Open the map in the 3D editor, looking at its build table (place the table and the three parts there: Place > Shield table, Shield part)'));
  s.append(l, el('div', 'muted', 'A map with no build table has no shield. Place one table and all three parts in Level > Zombies.'));
  // (2026-12-28, the user: "options for "Damaged models" that shows the shield model being physically damaged when it's health
  // gets to a specified increment")
  const w = el('div');
  w.style.cssText = l.style.cssText;
  const worn = (sh.worn || [75, 50, 25]).slice(0, 3), show = sh.show_worn !== false;
  w.append(check(show, 'Damaged models', (v) => { put('show_worn', v); drawMode(); }), el('span', 'muted', 'the shield looks damaged from'));
  ['first', 'second', 'third'].forEach((name, i) => {
    const b = tag(num(worn[i] ?? 0, 5, (v) => { worn[i] = Math.max(0, Math.min(100, Number.isFinite(v) ? v : 0)); put('worn', worn.slice()); }, 50), `shield.worn${i}`);
    b.title = `The ${name} damaged model is shown from this much of its health left (0: not used)`;
    b.disabled = !on || !show;
    w.append(b, el('span', 'muted', i < 2 ? '%, then' : '% of its health left'));
  });
  s.append(w, el('div', 'muted', 'The damaged models are made from the full shield by the Build (dents and bullet holes, a broken corner, half the top gone), or give each its own model below.'));
  s.append(drawShieldModels());
  body.append(s);
}
// the shield's, its table's and its parts' looks: the built-in models or the user's own (2026-12-27, the user: "Each shield
// part added should allow for an obj model to be used, as well as the full shield and build table") -- shield_models.py
const SHIELD_LOOKS = [['shield', 'Full shield', 'on the player\'s back'], ['shield_table', 'Build table', 'the parts lie on it 0.885 m up'],
  ['shield_p1', 'Part 1 (top)', ''], ['shield_p2', 'Part 2 (lower left)', ''], ['shield_p3', 'Part 3 (lower right)', ''],
  ['shield_d1', 'Damaged 1', 'the first damage step'], ['shield_d2', 'Damaged 2', 'the second'], ['shield_d3', 'Damaged 3', 'the third']];
const CARD_LOOKS = [['insta', 'Insta-Kill'], ['double', 'Double Points'], ['nuke', 'Nuke'], ['hammer', 'Hammer'], ['ammo', 'Max Ammo']];
// the power-up cards (2026-12-28, the user: "I want to add a powerup system using the cards. I want to have a chance zombies
// drop cards and these cards have different effects") -- survival.py power_rules, the game's survival_power.inl
function drawPowerups(body, sv) {
  const s = section('Power-up cards', 'A killed zombie can drop a card. Walk over it within 30 seconds to use it, for every player. Xbox for now.');
  const pw = sv.powerups || {}, on = pw.on ?? !!sv.zombies;
  const put = (k, v) => { sv.powerups = { ...(sv.powerups || {}), [k]: v }; };
  const l = el('div');
  l.style.cssText = 'display:flex;gap:12px;align-items:center;flex-wrap:wrap;font-size:13px;margin-top:6px';
  const ch = tag(num(pw.chance ?? 4, 0.5, (v) => put('chance', Math.max(0, Math.min(100, Number.isFinite(v) ? v : 4))), 56), 'powerups.chance');
  ch.title = 'How often a killed zombie drops one (100: always)';
  const mx = tag(num(pw.most ?? 4, 1, (v) => put('most', Math.max(0, Math.min(50, Number.isFinite(v) ? Math.round(v) : 4))), 50), 'powerups.most');
  mx.title = 'No more than this many in one round';
  ch.disabled = mx.disabled = !on;
  const sz = tag(num(pw.size ?? 100, 5, (v) => put('size', Math.max(20, Math.min(150, Number.isFinite(v) && v ? Math.round(v) : 100))), 54), 'powerups.size');
  sz.title = 'How big a card is (100: as Showdown\'s own, 1.3 x 1.5 m). One size for every map: the first mode\'s that drops cards';
  sz.disabled = !on;
  l.append(check(on, 'Zombies drop cards', (v) => { put('on', v); drawMode(); }), el('span', 'muted', 'chance'), ch, el('span', 'muted', '% a kill, at most'), mx, el('span', 'muted', 'a round, size'), sz, el('span', 'muted', '%'));
  s.append(l);
  const cards = pw.cards || {}, dflt = cat.power_cards || {};
  const set = (kind, k, v) => put('cards', { ...((sv.powerups || {}).cards || {}), [kind]: { ...(((sv.powerups || {}).cards || {})[kind] || {}), [k]: v } });
  const what = { insta: 'Any hit kills', double: 'Everything earned is doubled', nuke: 'Kills every zombie alive', hammer: 'Repairs every barricade', ammo: 'Fills every player\'s weapons' };
  const t = table([['Card', ''], ['Dropped', 'Unticked: never'], ['How often', 'Its share against the others (10 against 5: twice as often)'], ['Lasts s', ''], ['Each player gets $', ''], ['What it does', ''],
    ['Picture', 'The card\'s front, and its icon at the top of the screen while it works. Every map; put in by the next Build'],
    ['Pickup sound', 'Played for every player when somebody takes the card. The file: every mode; the volume: this mode. In the game after a Build']]);
  const pic = (kind, label) => {   // (2026-12-28, the user: "the same cards Showdown uses ... The textures are going to be custom ones")
    const w = el('span'); w.style.cssText = 'display:inline-flex;gap:4px;align-items:center';
    const mine = (perkIcons.icons || {})['card_' + kind];
    // (what it shows now, its own or Showdown's; a click: bigger -- "Add a preview for the current texture being used")
    const img = el('img'); img.dataset.cardnow = kind;
    img.title = (mine ? mine.file || 'Your own picture' : 'The Showdown card') + ' -- click for a bigger view';
    img.style.cssText = 'width:44px;height:52px;object-fit:contain;background:#222;border-radius:3px;cursor:zoom-in';
    if ((cardPics || {})['card_' + kind]) img.src = cardPics['card_' + kind];
    else if (mine) img.src = mine.png;
    img.onclick = () => popup(`${label}: ${mine ? mine.file || 'your own picture' : 'the Showdown card'}`, async (box) => {
      const big = el('img'); big.style.cssText = 'display:block;margin:8px auto;max-width:100%;max-height:60vh;background:#222';
      box.append(big);
      try { const r = await call('sd_card_picture', { kind: 'card_' + kind }); if (r.ok === false) throw new Error(r.error_text); big.src = r.png; }
      catch (e) { box.append(el('div', 'muted', e.message)); }
    }, 480);
    w.append(img, el('span', 'muted', mine ? 'yours' : 'Showdown'));
    const b = small('Image…', () => pickPicture((png, file) => iconSet({ kind: 'card_' + kind, png, file }, `${label}: ${file} set as its picture`)),
      'Your own picture (PNG, JPG, TGA; see-through parts stay see-through). The card is 1.3 x 1.5 m: about 443 x 512 fills it, another shape is fitted in');
    b.dataset.cardpic = kind;
    const dl = small('Download', async () => {   // (the picture on it now, whole, to be edited and picked again)
      try {
        const r = await call('sd_card_picture', { kind: 'card_' + kind });
        if (r.ok === false) throw new Error(r.error_text);
        const a = document.createElement('a'); a.href = r.png; a.download = r.file; a.click();
        toast(`${label}: saved as ${r.file} in your downloads`, 'good');
      } catch (e) { toast(e.message, 'bad'); }
    }, 'Save the picture this card shows now as a PNG: edit it and pick it again with Image…');
    dl.dataset.carddl = kind;
    w.append(b, dl);
    if (mine) w.append(small('Reset', () => iconSet({ kind: 'card_' + kind, default: true }, `${label}: back to the Showdown card`), 'Back to the Showdown card'));
    return w;
  };
  // (2026-12-29, the user: "For powerups, add the option to add audio that plays when picking up a card")
  const snd = (kind, label) => {
    const w = el('span'); w.style.cssText = 'display:inline-flex;gap:4px;align-items:center';
    const mine = cardSounds[kind];
    const send = async (args, what) => {
      try {
        const r = await call('sd_card_sound', { kind, ...args });
        if (r.ok === false) throw new Error(r.error_text);
        cardSounds = r.sounds || {};
        drawMode();
        toast(`${label}: ${what}${r.cut ? `, cut to its first ${r.most} seconds` : ''}. In the game after a Build.`, 'good');
      } catch (e) { toast(e.message, 'bad'); }
    };
    const pick = small('Sound…', () => {
      const f = el('input'); f.type = 'file'; f.accept = 'audio/*,.wav,.mp3,.ogg,.flac,.m4a';
      f.onchange = () => {
        const file = f.files && f.files[0];
        if (!file) return;
        if (file.size > 60e6) { toast('That file is very big. Pick one under 60 MB', 'bad'); return; }
        const rd = new FileReader();
        rd.onload = () => send({ data: String(rd.result), file: file.name }, `${file.name} plays when it is picked up`);
        rd.readAsDataURL(file);
      };
      f.click();
    }, 'Your own sound (WAV, MP3, OGG, FLAC, M4A), up to 10 seconds');
    pick.dataset.cardsnd = kind;
    if (!mine) { const o = el('span', 'muted', 'the game\'s ring'); w.append(o, pick); return w; }
    const nm = el('span', 'muted', mine.file.length > 18 ? mine.file.slice(0, 16) + '…' : mine.file); nm.title = `${mine.file}, ${mine.secs} s`;
    const vol = tag(num((cards[kind] || {}).loud ?? 100, 10, (v) => set(kind, 'loud', Math.max(0, Math.min(200, Number.isFinite(v) ? Math.round(v) : 100))), 54), `powerups.cards.${kind}.loud`);
    vol.title = 'How loud it plays in this mode (100: as the file is; 0: the game\'s ring instead)';
    const play = small('Play', async () => {
      try {
        const r = await call('sd_card_sound', { kind, play: true });
        if (r.ok === false) throw new Error(r.error_text);
        const a = new Audio(r.wav); a.volume = Math.min(1, (((sv.powerups || {}).cards || {})[kind]?.loud ?? 100) / 100); a.play();
      } catch (e) { toast(e.message, 'bad'); }
    }, 'Listen to it');
    w.append(nm, play, vol, el('span', 'muted', '%'), pick, small('Reset', () => send({ default: true }, 'back to the game\'s ring'), 'Back to the game\'s own ring'));
    return w;
  };
  if (!cardPics) {   // (made once; the pictures put in as they come)
    cardPics = {};
    call('sd_card_picture', { kinds: true }).then((r) => {
      if (r.ok === false) return;
      cardPics = r.pictures || {};
      document.querySelectorAll('img[data-cardnow]').forEach((i) => { const p = cardPics['card_' + i.dataset.cardnow]; if (p) i.src = p; });
    }).catch(() => {});
  }
  for (const [kind, label] of CARD_LOOKS) {
    const c = cards[kind] || {}, d = dflt[kind] || {};
    const n = (k, step, lo, hi) => num(c[k] ?? d[k] ?? 0, step, (v) => set(kind, k, Math.max(lo, Math.min(hi, Number.isFinite(v) ? v : d[k] ?? 0))), 60);
    row(t, [label, check(c.on !== false, '', (v) => set(kind, 'on', v)), n('weight', 1, 0, 100),
      kind === 'insta' || kind === 'double' ? n('secs', 5, 1, 600) : el('span', 'muted', 'at once'),
      kind === 'nuke' || kind === 'hammer' ? n('points', 50, 0, 100000) : el('span', 'muted', '–'), el('span', 'muted', what[kind]), pic(kind, label), snd(kind, label)]);
  }
  const bk = el('div');
  bk.style.cssText = 'display:flex;gap:8px;align-items:center;font-size:12px;margin:6px';
  bk.append(el('span', null, 'Back of every card'), pic('back', 'The cards\' back'));
  s.append(t, bk, drawOwnLooks('Card models (every map; put in by the next Build). Built in: the card Showdown itself drops, with the pictures above. A model of your own takes its place and floats about its middle.', CARD_LOOKS.map(([k, label]) => ['card_' + k, label, '1.3 x 1.5 m'])));
  body.append(s);
}
// the gatling trap (2026-12-28, the user: "place a gatling gun on the balcony above the mansions main entrance ... a "Trap""):
// placed and set in the 3D editor; its looks here
function drawTraps(body, sv) {
  if (!sv.zombies) return;
  const s = section('Gatling trap', 'A gun a player pays to start: it shoots zombies by itself for a while, then rests. Xbox for now.');
  const l = el('div');
  l.style.cssText = 'display:flex;gap:12px;align-items:center;flex-wrap:wrap;font-size:13px;margin-top:6px';
  l.append(el('span', 'muted', 'Place it and set its price, times and reach in Level > Zombies > Gatling trap.'),
    small('Show in 3D Editor', () => show3d(sv, { kind: 'trap', i: 0 }), 'Open the map in the 3D editor, looking at its trap'));
  s.append(l, drawOwnLooks('Trap models (every map; put in by the next Build)', [['trap', 'Stand', 'stands on its spot; the gun turns 1.3 m above it'],
    ['trap_gun', 'Gun', 'turns about its file\'s 0, 0, 0 and points along -Z'], ['trap_barrel', 'Barrels', 'spin about the file\'s Z axis; the muzzle toward -Z']]));
  body.append(s);
}
function drawShieldModels() {
  return drawOwnLooks('Shield models (every map; put in by the next Build). At most 10,000 triangles each.', SHIELD_LOOKS);
}
function drawOwnLooks(title, looks) {
  const box = el('div');
  box.style.cssText = 'margin-top:10px';
  box.append(el('div', 'muted', title));
  const t = table([['Piece', ''], ['Model', 'The built-in model, or your own'], ['Scale', 'Its size (1: as the file has it, in metres)'],
    ['Turn °', 'Turned round the up axis'], ['Lean °', 'Leaned back and forth first: -90 lays a standing model on its back'], '']);
  const again = (r) => { perkModels = r.models; window.rdrShieldModels?.(); };
  for (const [kind, label, hint] of looks) {
    const mine = perkModels[kind];
    const upload = small(mine ? 'Change…' : 'Upload model…', async () => {
      try {
        const got = await window.rdrPickModel();
        toast(`Reading ${got.file}…`);
        const r = await call('sd_perk_model', { kind, file: got.file, payload: got.payload });
        if (r.ok === false) throw new Error(r.error_text);
        again(r); drawMode();
        const miss = (r.report && r.report.missing) || [];
        toast(`${label}: ${got.file} saved` + (miss.length ? `, but ${miss.length} material(s) have no picture (${miss.join(', ')}): plain grey there` : '')
          + '. Build puts it in the game.', miss.length ? 'warn' : 'good');
      } catch (e) { toast(e.message, 'bad'); }
    }, 'An .obj (pick its .mtl and pictures with it), .glb, .mod or .xmod');
    const fromPath = small('From a file on this PC…', () => perkFromPath(kind, label),
      'Type the .obj\'s path and pick its objects; its pictures are read from where its .mtl says');
    const setting = (key, i, dflt) => async () => {
      try {
        const v = Number(i.value);
        const r = await call('sd_perk_model', { kind, [key]: Number.isFinite(v) ? v : dflt });
        if (r.ok === false) throw new Error(r.error_text);
        again(r);
      } catch (e) { toast(e.message, 'bad'); }
    };
    const cells = [['scale', 1, 0.05], ['turn', 0, 15], ['lean', 0, 15]].map(([key, dflt, step]) => {
      const i = num(mine ? mine[key] ?? dflt : dflt, step, () => {}, 66);
      i.onchange = setting(key, i, dflt);
      i.disabled = !mine;
      return i;
    });
    const what = el('span', null, mine ? `${mine.file}${mine.triangles ? ` (${mine.triangles.toLocaleString()} triangles)` : ''}` : 'Built-in');
    if (!mine) what.className = 'muted';
    const name = el('span', null, label);
    if (hint) name.title = hint;
    row(t, [name, what, ...cells, el('span', null)]);
    t.lastChild.lastChild.append(upload, fromPath, mine ? small('Use the built-in one', async () => {
      try { again(await call('sd_perk_model', { kind, remove: true })); drawMode(); toast(`${label}: back to the built-in model`, 'good'); } catch (e) { toast(e.message, 'bad'); }
    }) : '');
  }
  box.append(t);
  return box;
}

// a small window over the page
// a window closed from inside it, to open another in its place
function closePopup(box) { box.parentElement?.remove(); }
function popup(title, build, wide) {
  const back = el('div');
  back.style.cssText = 'position:fixed;inset:0;z-index:130;background:rgba(0,0,0,.55);display:flex;align-items:center;justify-content:center';
  const box = el('div');
  box.style.cssText = `width:min(${wide || 520}px,96vw);max-height:88vh;overflow:auto;background:var(--bg2);border:1px solid var(--line);`
    + 'border-radius:6px;box-shadow:0 18px 60px rgba(0,0,0,.6);padding:14px 16px;display:flex;flex-direction:column;gap:8px';
  const h = el('div', null, title);
  h.style.cssText = 'font:var(--t-head);color:var(--title)';
  const close = () => { back.remove(); drawMode(); };
  back.addEventListener('mousedown', (e) => { if (e.target === back) close(); });
  const done = el('button', 'primary', 'Done');
  done.onclick = close;
  const bar = el('div'); bar.style.cssText = 'display:flex;justify-content:flex-end';
  bar.append(done);
  box.append(h);
  build(box);
  box.append(bar);
  back.append(box);
  document.body.append(back);
}

// tick boxes of a list of numbers (several ticked: one picked at random)
function ticks(list, options, on) {
  const wrap = el('div');
  wrap.style.cssText = 'display:flex;gap:12px;flex-wrap:wrap';
  for (const [v, label] of options) {
    wrap.append(check(list.includes(v), label, (c) => {
      const now = c ? [...new Set([...list, v])] : list.filter((x) => x !== v);
      list.splice(0, list.length, ...now.sort((a, b) => a - b));
      on(list);
    }));
  }
  return wrap;
}

// 2026-12-21, the user: "Sev spawns in with no head, add an option to select what head he gets and what texture
// variations all enemies can get. Make the head and texture selection a tick box ... multiple that are randomly selected"
function looksDialog(e, sv = {}) {
  const info = (cat.char_info || {})[e.type] || { heads: 0, looks: [] };
  popup(`${e.name}: heads and looks`, (box) => {
    if (info.heads > 0) {
      e.heads = e.heads || [];
      box.append(el('div', null, `Heads (${e.type} has ${info.heads}): each of its enemies wears one of the ticked ones, at random. `
        + 'None ticked: any of them.'));
      const opts = Array.from({ length: info.heads }, (_, k) => [k + 1, 'Head ' + (k + 1)]);
      box.append(ticks(e.heads, opts, () => mark()));
    } else {
      box.append(el('div', 'muted', `${e.type}'s head is part of its body: there is no head to pick.`));
    }
    // a Zombies mode's kind never set wears the zombified look (the build makes <model>05 from its own texture)
    e.looks = e.looks && e.looks.length ? e.looks : (sv.zombies && (cat.melee || []).includes(e.ai) ? [4, 5, 6, 7] : [0]);
    box.append(el('div', null, 'Looks: each of its enemies comes in wearing one of the ticked ones, at random '
      + '(the alternates are the textures a Showdown player 2-4 wears).'));
    const opts = [[0, 'Its own']].concat((info.looks || []).map((k) => [k, 'Alternate ' + k]),
      [[4, 'Zombified: rotting (grey-green)'], [5, 'Zombified: pale'], [6, 'Zombified: bloody'], [7, 'Zombified: charred']]);
    box.append(el('div', 'muted', 'The zombified looks are made by the build from the character\'s own texture.'));
    box.append(ticks(e.looks, opts, (l) => { if (!l.length) l.push(0); mark(); }));
    if (!(info.looks || []).length) box.append(el('div', 'muted', `${e.type} has no alternate textures (${e.type}02-04).`));
  });
}

// perk machines (2026-12-21, the user: Double Tap, Juggernog, Quick Revive, Stamina Up)
// a perk's settings (2026-12-21, the user: "a settings button for each perk to edit the effects of them"): how many times
// its effect -- Double Tap's damage, Juggernog's health, Quick Revive's health back, Stamina Up's run speed
function perkSettings(k) {
  const def = (cat.perk_mult || {})[k.kind] ?? 2;
  const what = (cat.perk_effect || {})[k.kind] || 'effect';
  const name = ((cat.perks || []).find((p) => p[0] === k.kind) || [k.kind, k.kind])[1];
  popup(`${name}: settings`, (box) => {
    if (k.kind === 'deadshot') {   // two settings (2026-12-23, the user: "make the multiplier setting split into two")
      const m0 = k.mult ?? 1;
      const row = (label, key, def, step, hint) => {
        const v = num(k[key] ?? +(def * m0).toFixed(3), step, (x) => { k[key] = Math.max(0, Math.min(10, +(+x).toFixed(3))); mark(); }, 70);
        const r = el('div');
        r.style.cssText = 'display:flex;gap:8px;align-items:center;margin-top:8px';
        r.append(el('span', null, label), v, el('span', 'muted', hint), small('Back to the usual', () => { delete k[key]; mark(); v.value = def; }));
        return r;
      };
      const n = el('div', 'muted', 'A tank is one bar of the Dead Eye meter. 0 turns that part off.');
      n.style.cssText = 'font-size:12px;margin-bottom:4px';
      box.append(n,
        row('Comes back by itself:', 'ds_refill', 1.2, 0.1, 'tanks a minute (the usual 1.2: a tank in 50 s)'),
        row('Each kill gives:', 'ds_kill', 0.25, 0.05, 'tanks (the usual 0.25: a quarter)'));
      return;
    }
    const n = el('div', 'muted', `Its ${what}, times this (the game's own is ×1; the usual ×${def}). 1 to 10.`);
    n.style.cssText = 'font-size:12px;margin-bottom:8px';
    const v = num(k.mult ?? def, 0.1, (x) => { k.mult = Math.max(1, Math.min(10, +(+x).toFixed(2))); if (k.kind === 'staminup') k.v = 2; mark(); }, 70);
    const r = el('div');
    r.style.cssText = 'display:flex;gap:8px;align-items:center';
    r.append(el('span', null, `${what[0].toUpperCase()}${what.slice(1)} ×`), v,
      small('Back to the usual', () => { delete k.mult; mark(); v.value = def; }));
    box.append(n, r);
    if (k.kind === 'doubletap') {   // its fire rate too (2026-12-22, the user: "fire rate ... as well as Double Taps effect")
      const rv = num(k.rate ?? 1.33, 0.05, (x) => { k.rate = Math.max(1, Math.min(5, +(+x).toFixed(2))); mark(); }, 70);
      const r2 = el('div');
      r2.style.cssText = 'display:flex;gap:8px;align-items:center;margin-top:8px';
      r2.append(el('span', null, 'Fire rate ×'), rv, el('span', 'muted', '(faster shots and pump / lever; the usual ×1.33)'),
        small('Back to the usual', () => { delete k.rate; mark(); rv.value = 1.33; }));
      box.append(r2);
    }
  });
}

// the weapon whose model another one is drawn with (2026-12-28, the user: "add the option for models in PAP and Zombies Weapons
// settings"; "'Look like' should just be an option to upload a model or use existing models"): one of the game's models (one name
// for each different one), or a model of the user's own, kept for this weapon as `kind` (gun_<weapon> / pgun_<weapon>)
function lookPick(v, none, self, on, kind, label, fit) {
  const t = (cat.gun_types || {})[(kind || '').replace(/^p?gun_/, '')];
  const own = kind && t !== undefined && t !== 4 && t !== 8;   // (the bow's string moves: none of its own)
  const p = el('select');
  if (own && perkModels[kind]) p.append(new Option(`Your model: ${perkModels[kind].file}`, 'own'));
  p.style.cssText = 'font-size:11px;max-width:190px';
  p.append(new Option(`(${none})`, ''));
  for (const [id, label] of cat.weapon_looks || []) if (id !== self) p.append(new Option(label, id));
  if (v && ![...p.options].some((o) => o.value === v)) p.append(new Option(v === 'own' ? 'Your model (not there any more)' : v.replace(/_/g, ' '), v));
  p.prepend([...p.options].find((o) => o.value === ''));
  p.value = v || '';
  p.title = 'The model it is drawn with: one of the game\'s, or your own. How it shoots stays its own. Xbox.';
  p.onchange = () => on(p.value);
  const wrap = el('div');
  wrap.style.cssText = 'display:grid;grid-template-columns:auto auto auto auto;justify-content:start;gap:4px;align-items:center;white-space:nowrap';
  wrap.append(p);
  if (!own) return wrap;
  const have = perkModels[kind];
  wrap.append(small(have ? 'Change…' : 'Upload…', async () => {
    try {
      const got = await window.rdrPickModel();
      toast(`Reading ${got.file}…`);
      const r = await call('sd_perk_model', { kind, file: got.file, payload: got.payload, fit });
      if (r.ok === false) throw new Error(r.error_text);
      perkModels = r.models;
      const miss = (r.report && r.report.missing) || [];
      toast(`${label}: ${got.file} saved` + (miss.length ? `, but ${miss.length} material(s) have no picture (${miss.join(', ')}): plain grey there` : '')
        + '. Build puts it in the game.', miss.length ? 'warn' : 'good');
      on('own');
    } catch (e) { toast(e.message, 'bad'); }
  }, 'An .obj (pick its .mtl and pictures with it), .glb, .mod or .xmod, at most 10,000 triangles. It is made as big as the game\'s gun of its kind.'),
  small('By path…', () => perkFromPath(kind, label, { fit, done: () => on('own') }),
    'Type the .obj\'s path and pick its objects; its pictures are read from where its .mtl says'));
  if (v === 'own' && have) {   // (how it sits in the hand)
    const line = el('div');
    line.style.cssText = 'display:flex;gap:4px;align-items:center;grid-column:1/-1;font-size:11px;color:var(--muted)';
    for (const [key, name, dflt, step, tip] of [['scale', 'Scale', 1, 0.05, 'Its size (1: as the file has it, in metres)'],
      ['turn', 'Turn °', 0, 15, 'Turned round the up axis: the barrel has to point ahead (180 if it points back)'],
      ['lean', 'Lean °', 0, 15, 'Tipped up or down'], ['up', 'Up cm', 0, 1, 'Higher in the hand (less than 0: lower)'],
      ['ahead', 'Ahead cm', 0, 1, 'Further ahead in the hand (less than 0: back)']]) {
      const i = num(have[key] ?? dflt, step, () => {}, key === 'scale' ? 68 : 48);
      i.style.flex = 'none';
      i.title = tip;
      i.onchange = async () => {
        try {
          const n = i.value === '' ? NaN : Number(i.value);
          const r = await call('sd_perk_model', { kind, [key]: Number.isFinite(n) ? n : dflt });
          if (r.ok === false) throw new Error(r.error_text);
          perkModels = r.models;
          i.value = perkModels[kind][key];
        } catch (e) { toast(e.message, 'bad'); }
      };
      line.append(el('span', null, name), i);
    }
    wrap.append(line);
  }
  return wrap;
}

// a mode's weapons' base stats (2026-12-22, the user: "a weapon settings option to edit the weapons base stats, including
// the maxium amount of ammo, damage, ect."): every weapon of the game, its own values shown, changed ones in yellow
// Black Ops' weapon values (2026-12-28, the user: "I'd like a button for BOZ Weapon Balancing that follows it's formula"):
// boz_guns.py has the table and which gun each of ours plays like; on, its numbers count instead of the mode's own
function bozNote(sv) {
  const n = el('div', null, 'BOZ Weapon Balancing is on: for the weapons ticked in it, damage to zombies, clip, ammo and bullets a shot come from it. Your own numbers here are kept, and count again when it is off. Pack-a-Punched weapons are not changed by it.');
  n.style.cssText = 'font-size:12px;color:var(--accent, #e0b040)';
  return (sv.boz_guns || {}).on && sv.zombies ? n : '';
}
function bozGuns(sv) {
  const b = sv.boz_guns = sv.boz_guns || { on: false, like: {} };
  b.like = b.like || {};
  const C = cat.boz_guns;
  popup('BOZ Weapon Balancing (this mode only)', (box) => {
    const n = el('div', 'muted', 'Each ticked gun plays like one of Black Ops\' zombies guns: what a bullet does near and far, to the head and the body, its clip and its ammo. '
      + 'Only the plain weapons: a Pack-a-Punched one keeps your own numbers from Pack-a-Punch\'s settings. Damage follows the zombies\' health: at 50% health a bullet does 50%, so a zombie takes as many hits as in Black Ops. '
      + 'Names, looks, Dead Eye moves and round kinds stay yours. Knives, bottles, thrown weapons and Pig Josh stay as they are.');
    n.style.cssText = 'font-size:12px';
    const sw = tag(check(!!b.on, 'Use the Black Ops values', (v) => { b.on = v; mark(); drawMode(); }), 'boz_guns_on');
    const warn = el('div', null, !(sv.boz || sv.bo_health) ? 'The zombies do not have Black Ops health in this mode: tick "BOZ: rounds as in Black Ops zombies" too, or the guns will be far too strong.' : '');
    warn.style.cssText = 'font-size:12px;color:#e08040';
    const wrap = el('div'); wrap.style.cssText = 'max-height:56vh;overflow:auto';
    const t = el('table'); t.style.cssText = 'border-collapse:collapse;font-size:12px;width:auto';
    const head = el('tr');
    for (const h of ['On', 'Weapon', 'Plays like', 'Damage (near–far)', 'Head ×', 'Clip + ammo']) {
      const th = el('th', null, h); th.style.cssText = 'padding:2px 8px;text-align:left;position:sticky;top:0;background:var(--bg2)'; head.append(th);
    }
    t.append(head);
    const names = new Map((cat.weapon_stats || []).map(([id, label]) => [id.toLowerCase(), label]));
    const dmg = (v) => (v.dmg === v.far ? `${v.dmg}` : `${v.dmg}–${v.far}`) + (v.pellets > 1 ? ` × ${v.pellets}` : '');
    for (const [w, std] of Object.entries(C.like)) {
      if (!names.has(w)) continue;
      const tr = el('tr'); tr.dataset.gun = w;
      let was;   // (the gun picked before it was switched off)
      const draw = () => {
        const id = b.like[w] ?? std, g = C.guns.find((x) => x[0] === id);
        const cell = (x) => { const d = el('td'); d.style.cssText = 'padding:2px 8px;white-space:nowrap'; d.append(x); return d; };
        const s = el('select'); s.style.cssText = 'font-size:12px;max-width:170px';
        if (!g) s.append(new Option('(off: its own values)', ''));
        for (const [k, nm] of C.guns) s.append(new Option(nm + (k === std ? ' (usual)' : ''), k));
        s.value = g ? id : '';
        if (b.like[w] !== undefined) s.style.background = 'rgba(255,220,0,0.25)';
        s.disabled = !g;
        // on or off for this weapon alone (2026-12-29, the user: "that per weapon it can be turned off"): off is kept as no gun
        const onBox = el('input'); onBox.type = 'checkbox'; onBox.checked = !!g; onBox.dataset.gunon = w;
        onBox.title = 'Unticked: this weapon keeps its own numbers (Zombie base weapon settings)';
        onBox.onchange = () => { if (onBox.checked) { if (was) b.like[w] = was; else delete b.like[w]; } else { was = b.like[w]; b.like[w] = ''; } mark(); draw(); };
        s.onchange = () => { if (s.value === std) delete b.like[w]; else b.like[w] = s.value; mark(); draw(); };
        const cap = (v) => `${Math.min(60, v.clip)} + ${v.ammo}`;
        tr.replaceChildren(cell(onBox), cell(el('b', null, names.get(w))), cell(s), ...(g ? [dmg(g[3]), String(g[3].head), cap(g[3])]
          : ['its own numbers', '', '']).map((x) => cell(x)));
        tr.style.opacity = g ? 1 : 0.6;
      };
      draw(); t.append(tr);
    }
    wrap.append(t);
    box.append(n, sw, warn, wrap, small('All on, usual guns', () => { b.like = {}; mark(); box.closest('div[style*="fixed"]').remove(); bozGuns(sv); }, 'Forget the guns picked here'));
  }, 860);
}

// `at0`: the weapon to open it at (Pack-a-Punch's "Show base weapon stats")
function weaponSettings(sv, at0) {
  sv.weapon_stats = sv.weapon_stats || {};
  const fields = cat.weapon_stat_fields || [];
  popup(sv.zombies ? 'Zombie base weapon settings (this mode only)' : 'Weapon settings (this mode\'s maps)', (box) => {
    const n = el('div', 'muted', 'The weapons as they are on this mode\'s maps. A box shows the game\'s own value; change it and '
      + 'it turns yellow (empty it to go back). Pack-a-Punch\'s upgrades multiply these. Ammo is the cartridges the weapon comes with.');
    n.style.cssText = 'font-size:12px';
    const flt = el('input');
    flt.placeholder = 'Find a weapon…';
    flt.style.cssText = 'width:200px;margin:4px 0';
    box.append(n, bozNote(sv), flt);
    const wrap = el('div');
    wrap.style.cssText = 'max-height:60vh;overflow:auto';
    const t = el('table');
    t.style.cssText = 'border-collapse:collapse;font-size:12px;width:auto';
    const head = el('tr');
    sv.weapon_extras = sv.weapon_extras || {};
    const XF = [['max_ammo', 'Max ammo', 10, 'The most cartridges it holds in all (empty: the Weapons tab\'s, else no limit)'],
      ['rate', 'Fire rate ×', 0.1, 'Fires this many times faster (empty: the Weapons tab\'s)'],
      ['stun', 'Stun %', 5, 'The chance its shot staggers a zombie, every body part (empty: the Weapons tab\'s / the zombie\'s own)']];
    for (const h of ['Weapon', 'Looks like', ...fields.map((f) => f[1]), ...XF.map((f) => f[1]), '']) {
      const th = el('th', null, h); th.style.cssText = 'padding:2px 6px;text-align:left;position:sticky;top:0;background:var(--bg2)'; head.append(th);
    }
    t.append(head);
    for (const [name, label, game] of cat.weapon_stats || []) {
      const tr = el('tr');
      tr.dataset.find = (name + ' ' + label).toLowerCase();
      const td0 = el('td'); td0.style.padding = '2px 6px'; td0.append(el('b', null, label)); td0.title = name; tr.append(td0);
      const reset = small('Game\'s own', () => { delete sv.weapon_stats[name]; delete sv.weapon_extras[name]; mark(); for (const i of tr.querySelectorAll('input, select')) { i.value = i.dataset.game ?? ''; i.style.background = ''; } look(); }, 'Back to the game\'s values');
      const tdL = el('td'); tdL.style.padding = '2px 4px';   // the model it is drawn with (2026-12-28)
      const look = () => {
        const v0 = (sv.weapon_extras[name] || {}).model;
        const lk = lookPick(v0, 'its own', name.toLowerCase(), (v) => {
          const o = sv.weapon_extras[name] = sv.weapon_extras[name] || {};
          if (v) o.model = v; else delete o.model;
          if (!Object.keys(o).length) delete sv.weapon_extras[name];
          mark(); look();
        }, 'gun_' + name.toLowerCase(), label);
        if (v0) lk.firstChild.style.background = 'rgba(255,220,0,0.25)';
        tdL.replaceChildren(lk);
      };
      look(); tr.append(tdL);
      for (const [k, _lab, step] of fields) {
        const td = el('td'); td.style.padding = '2px 4px';
        if (game[k] === undefined) { td.append(el('span', 'muted', '—')); tr.append(td); continue; }
        const inp = el('input');
        inp.type = 'number';
        inp.step = String(step);
        inp.style.cssText = 'width:62px;font-size:11px';
        const own = (sv.weapon_stats[name] || {})[k];
        inp.dataset.game = String(+(+game[k]).toFixed(4));
        inp.value = own ?? inp.dataset.game;
        if (own !== undefined) inp.style.background = 'rgba(255,220,0,0.25)';
        inp.onchange = () => {
          const v = parseFloat(inp.value);
          const o = sv.weapon_stats[name] = sv.weapon_stats[name] || {};
          if (inp.value === '' || Number.isNaN(v) || Math.abs(v - +inp.dataset.game) < 1e-6) {
            delete o[k]; inp.value = inp.dataset.game; inp.style.background = '';
          } else { o[k] = Math.max(0, v); inp.style.background = 'rgba(255,220,0,0.25)'; }
          if (!Object.keys(o).length) delete sv.weapon_stats[name];
          mark();
        };
        td.append(inp); tr.append(td);
      }
      for (const [k, _lab, step, tip] of XF) {   // this mode's own extras (over the Weapons tab's)
        const td = el('td'); td.style.padding = '2px 4px';
        const inp = el('input'); inp.type = 'number'; inp.step = String(step); inp.title = tip;
        inp.style.cssText = 'width:62px;font-size:11px';
        inp.placeholder = 'tab\'s';
        const own = (sv.weapon_extras[name] || {})[k];
        if (own != null) { inp.value = String(own); inp.style.background = 'rgba(255,220,0,0.25)'; }
        inp.onchange = () => {
          const o = sv.weapon_extras[name] = sv.weapon_extras[name] || {};
          const v = parseFloat(inp.value);
          if (inp.value === '' || Number.isNaN(v)) { delete o[k]; inp.value = ''; inp.style.background = ''; }
          else { o[k] = Math.max(0, v); inp.style.background = 'rgba(255,220,0,0.25)'; }
          if (!Object.keys(o).length) delete sv.weapon_extras[name];
          mark();
        };
        td.append(inp); tr.append(td);
      }
      const tdR = el('td'); tdR.style.whiteSpace = 'nowrap'; tdR.append(reset);
      // to its Pack-a-Punch settings, and back (2026-12-29, the user: "Show base weapon stats" ... "and vice versa")
      const pid = name.toLowerCase().replace(/_u$/, '');
      if (sv.zombies && (sv.perks || []).some((k) => k.kind === 'packapunch')) {
        const inPap = (cat.pap_weapons || []).some((x) => x[0] === pid) || ((sv.pap || {}).extra || []).includes(pid);
        const pb = small('Show Pack-a-Punch settings', () => { closePopup(box); papSettings(sv, pid); }, inPap ? 'This weapon in Pack-a-Punch: settings'
          : 'Pack-a-Punch does not take this weapon yet: add it there with "Add a weapon…"');
        pb.disabled = !inPap; pb.dataset.topap = pid;
        tdR.append(' ', pb);
      }
      tr.dataset.gunrow = name.toLowerCase();
      tr.append(tdR);
      t.append(tr);
    }
    flt.oninput = () => { const q = flt.value.toLowerCase(); for (const tr of t.querySelectorAll('tr[data-find]')) tr.style.display = tr.dataset.find.includes(q) ? '' : 'none'; };
    wrap.append(t);
    box.append(wrap);
    if (at0) {
      const tr = t.querySelector(`tr[data-gunrow="${at0}"]`);
      if (tr) {
        tr.style.outline = '2px solid var(--gold, #c9a227)';
        tr.style.background = 'rgba(201,162,39,0.18)';
        requestAnimationFrame(() => { wrap.scrollTop += tr.getBoundingClientRect().top - wrap.getBoundingClientRect().top - wrap.clientHeight / 2; });
      }
    }
  }, 1100);
}

// Pack-a-Punch's settings (2026-12-21, the user: "more damage, bigger clip, fully automatic mode, and faster fire rate
// as options for weapons"): one row for every weapon, and one for each weapon that has its own
const BOX_MOST = 96;   // (the server's ZMAX_BOX_WEAPONS)
function papSettings(sv, at0) {   // at0: the weapon to open it at
  if (at0) papSettings.picked = at0;
  sv.pap = sv.pap || {};
  sv.pap.all = sv.pap.all || {};
  sv.pap.weapons = sv.pap.weapons || {};
  const def = cat.pap_default || { damage: 2, clip: 2, auto: false, rate: 1.5, special: '', melee: '', constant: '',
                                   dismember: false, pierce: false };
  // rounds of any weapon (2026-12-24, the user: "make ones that can be applied to any weapon type. Like how I have
  // Explosive shotgun on Old Pistol, it should just be Explosive rounds"): "Explosive rounds", "Fire rounds" ... in place
  // of the game's timed upgrades made for one kind of weapon (Shotgun Explode, Pistol Poison ...) -- the game picks the
  // one that fits the weapon
  const roundOf = cat.pap_round_of || {};
  const rounds = (cat.pap_rounds || []).map(([v, tx]) => [v, tx + ' (any weapon)']);
  const others = (cat.pap_specials || []).filter(([v]) => !roundOf[v]);
  // Crazy Shoot (2026-12-29, the user: "it's supposed to shoot through walls"): its bullets go on through walls
  const wall = v => v === 'spmove_crazyshoot';
  const specials = [['', '(its own)'], ...rounds, ...others.map(([v, tx]) => [v, wall(v) ? tx + ' (bullets go through walls)' : tx])];
  // (2026-12-23, the user: "deadeye always on ... allow for any ability there"): every ability -- a timed upgrade runs all
  // the time; any other is on the Dead Eye button with a meter that never runs out while the weapon is in hand
  // (without the ones the game can't keep running: 2026-12-29, Backfire always on put its gun back in hand twice a second)
  const never = cat.pap_never || {};
  const timed = [['', '(none)'], ...rounds, ...others.filter(([v]) => String(v).includes('timeupgrade') && !never[v]),
                 ...others.filter(([v]) => !String(v).includes('timeupgrade')).map(([v, tx]) => [v, tx + (wall(v) ? ' (every shot goes through walls)' : ' (Dead Eye button, free meter)')])];
  // (the older "Permanent deadeye": its special itself always on -- now the always-on one, the button its own)
  for (const o of [sv.pap.all, ...Object.values(sv.pap.weapons)]) {
    if (o && o.perm && !o.constant && String(o.special || '').startsWith('spmove_timeupgrade_')) {
      o.constant = o.special; o.special = ''; delete o.perm;
    }
    // (one picked before: its kind of rounds -- Shotgun Explode is Explosive rounds)
    for (const k of ['special', 'constant']) if (o && roundOf[o[k]]) o[k] = roundOf[o[k]];
  }
  // weapons with no upgraded twin added by the user (2026-12-24, the user: "there's no button to add a new weapon, add
  // it at the top above 'All weapons'"): upgraded in place -- its clip and name stay the game's
  sv.pap.extra = Array.isArray(sv.pap.extra) ? sv.pap.extra : [];
  const twinIds = new Set((cat.pap_weapons || []).map((x) => x[0]));
  const moreName = (id) => ((cat.pap_more || []).find((x) => x[0] === id) || [id, id.replace(/_/g, ' ')])[1];
  const inPlace = (id) => !!id && !twinIds.has(id) && sv.pap.extra.includes(id);
  popup('Pack-a-Punch: settings', (box) => {
    const n = el('div', 'muted', 'At the Pack-a-Punch machine the weapon in hand is swapped for its upgraded one, made '
      + 'stronger on this mode\'s maps: more damage, a bigger clip, faster fire, fully automatic (fire held keeps firing), '
      + 'and two Dead Eyes: "Dead Eye button" is the move the special button does while it is in hand, in place of the '
      + 'character\'s own (Lock Blast, Ricochet ...); "Dead Eye always on" is kept on while it is in hand, with no Dead Eye '
      + 'used -- both together give e.g. explosive rounds with Lock Blast. The rounds (Explosive, Fire, Poison, Knockdown, '
      + 'Ice, Piercing) work on any weapon: the game uses the version made for that kind of weapon. '
      + 'Dismemberment / Pierce shot: its shots can take limbs off / go on through to the enemies behind. '
      + 'Move speed: the player walks and runs this many times as fast while the upgraded weapon is in hand (with Stamina Up, both). '
      + '"Type" changes how it is held and fired: a single pistol can come back as two of it (dual wield) or as a rifle, still the same weapon. '
      + '"Looks like" gives it one of the game\'s models or one you upload. '
      + 'Every weapon that has an upgraded version is listed; "Add a weapon…" adds any other one, melee weapons and throwables too. On the Xbox each '
      + 'Pack-a-Punched weapon is a weapon of its own (its own name, HUD icon, clip and stats -- the game\'s own "+Old Pistol+" '
      + 'is left as it is); "All weapons" is what each starts with.');
    n.style.cssText = 'font-size:12px';
    box.append(n);
    // (2026-12-24, the user: "list all weapons as a button to open their individual settings so you don't need to
    // scroll to the right"): the weapons as buttons on the left, the one picked's settings listed down the right
    const wrap = el('div');
    wrap.style.cssText = 'display:flex;gap:12px;align-items:flex-start;max-height:62vh';
    const list = el('div');
    list.style.cssText = 'display:flex;flex-direction:column;gap:3px;min-width:170px;max-height:62vh;overflow:auto';
    const t = el('table');
    t.style.cssText = 'border-collapse:collapse;font-size:12px;width:auto';
    const panel = el('div');
    panel.style.cssText = 'flex:1;max-height:62vh;overflow:auto';
    panel.append(t);
    const heads = ['', 'Upgraded name', 'Type', 'Looks like', 'Damage ×', 'Clip × (60 rounds most)', 'Fire rate ×', 'Bullets a shot (0: its own)', 'Fully automatic', 'Dead Eye button', 'Dead Eye always on', 'Melee special', 'Dismemberment', 'Dismember %', 'Arm / Leg / Head %', 'Pierce shot', 'Move speed ×', 'Stun % head / body / arms / legs', 'Max ammo (0: no limit)', 'Unlimited ammo', 'HUD icon', ''];
    let picked = papSettings.picked || null;   // (the weapon open: null = All weapons)
    const rows = [];
    const rowFor = (label, id) => {
      const tr = el('tr');
      const own = () => (id ? (sv.pap.weapons[id] = sv.pap.weapons[id] || {}) : sv.pap.all);
      const get = (k) => {
        const o = id ? sv.pap.weapons[id] || {} : {};
        return o[k] ?? sv.pap.all[k] ?? def[k];
      };
      const set = (k, v) => { own()[k] = v; mark(); if (!id) redraw(); };
      const sel = (k, list) => {
        const p = el('select'); p.style.fontSize = '11px';
        for (const [v, tx] of list || specials) p.append(new Option(tx, v));
        p.value = get(k) || ''; p.onchange = () => set(k, p.value);
        return p;
      };
      // its special always on (2026-12-23, the user: "Permanent deadeye ... always has it and doesn't require using
      // your deadeye meter ... combine it with your characters base deadeye"): a timed upgrade (Pistol Ignite, Shotgun
      // Explode ...) kept running while the weapon is in hand; the special button stays the character's own
      const permBox = () => {
        const now = get('constant');
        const c = sel('constant', never[now] ? [...timed, [now, `${(others.find((x) => x[0] === now) || [now, now])[1]}: can't stay on, left out`]] : timed);
        c.style.maxWidth = '290px'; if (never[now]) c.style.outline = '2px solid #e0a040';
        c.title = 'An ability always on while this weapon is in hand. Rounds (Explosive, Fire, Poison ...: on any weapon) and '
          + 'the other timed upgrades run all the time: every normal shot has them, no button, no Dead Eye meter used, no ammo given back, and the Dead Eye button still does its move. Crazy Shoot is the same: every bullet goes on through walls, no button. Any other ability (free meter) '
          + 'is on the Dead Eye button and the meter stays full while the weapon is in hand.';
        return c;
      };
      const pctBox = () => {   // its own limb-off chance (empty: the weapon's, else the mode's)
        const i = el('input'); i.type = 'number'; i.min = '0'; i.max = '100'; i.step = '5';
        i.style.cssText = 'width:54px;font-size:11px'; i.placeholder = 'its own';
        const cur = get('dismember_pct');
        i.value = cur != null && cur >= 0 ? String(cur) : '';
        i.title = 'The chance (%) a shot to an arm or leg takes it off with the upgraded weapon (empty: the weapon\'s own, else the mode\'s)';
        i.onchange = () => set('dismember_pct', i.value.trim() === '' ? -1 : Math.max(0, Math.min(100, Math.round(Number(i.value) || 0))));
        return i;
      };
      const limbBoxes = () => {   // each limb's own chance (empty: the Dismember % / the weapon's / the mode's)
        const w = el('span'); w.style.cssText = 'display:inline-flex;gap:2px';
        for (const [k, ph] of [['dismember_arm', 'arm'], ['dismember_leg', 'leg'], ['dismember_head', 'head']]) {
          const i = el('input'); i.type = 'number'; i.min = '0'; i.max = '100'; i.step = '5';
          i.style.cssText = 'width:44px;font-size:11px'; i.placeholder = ph;
          const cur = get(k);
          i.value = cur != null && cur >= 0 ? String(cur) : '';
          i.title = `${ph}: the chance (%) a shot takes it off (a head: on a headshot kill) -- empty: as the Dismember %`;
          i.onchange = () => set(k, i.value.trim() === '' ? -1 : Math.max(0, Math.min(100, Math.round(Number(i.value) || 0))));
          w.append(i);
        }
        return w;
      };
      // its HUD picture: one of the game's, or a gold copy of its own / a picture of the user's (2026-12-24, the user:
      // "add an option to import a custom image as the texture. Also, add a quick option for a gold tinted version")
      const iconCell = () => {
        const w = el('span'); w.style.cssText = 'display:inline-flex;gap:3px;align-items:center';
        const cur = get('hud_icon') || '';
        const list = [['', '(its own)'], ...(cat.hud_icons || []).map((n) => [n, n.replace(/^hud_w_/, '')])];
        if (cur && !list.some((x) => x[0] === cur)) list.push([cur, cur.replace(/^hud_w_/, '') + ' (made here)']);
        const make = async (how, png) => {
          let r;
          try { r = await call('sd_pap_icon', { weapon: id, up: id + '_u', how, png }); } catch (err) { toast(err.message, 'bad'); return; }
          if (!r.ok) { toast(r.error_text || 'Not made', 'bad'); return; }
          (cat.hud_icons = cat.hud_icons || []).includes(r.icon) || cat.hud_icons.push(r.icon);
          own().hud_icon = r.icon; mark(); redraw();
          toast(`${r.icon} made (${r.w}x${r.h}) and set as its HUD icon -- in the game after a Build`, 'good');
        };
        const pickImg = () => {
          const f = el('input'); f.type = 'file'; f.accept = 'image/png,image/jpeg,image/bmp,image/webp';
          f.onchange = () => {
            const file = f.files && f.files[0];
            if (!file) return;
            const rd = new FileReader();
            rd.onload = () => make('image', String(rd.result));
            rd.readAsDataURL(file);
          };
          f.click();
        };
        w.append(sel('hud_icon', list),
          small('Gold', () => make('gold'), 'A gold-tinted copy of this weapon\'s own HUD icon, set as the upgraded one\'s'),
          small('Image…', pickImg, 'Your own picture as the upgraded one\'s HUD icon (fitted into the weapon icon\'s size, transparency kept)'));
        return w;
      };
      // its stun chance by body part (2026-12-24, the user: "a stun percent per body part ... in the pack a punch and
      // weapons tabs" -- over the zombie kind's Flinch %)
      const stunBox = () => {
        const w = el('span'); w.style.cssText = 'display:inline-flex;gap:2px';
        const cur = get('stun') || [-1, -1, -1, -1];
        ['head', 'body', 'arms', 'legs'].forEach((ph, k) => {
          const i = el('input'); i.type = 'number'; i.min = '0'; i.max = '100'; i.step = '5';
          i.style.cssText = 'width:48px;font-size:11px'; i.placeholder = ph;
          i.value = cur[k] != null && cur[k] >= 0 ? String(cur[k]) : '';
          i.title = `${ph}: the chance (%) a hit staggers the zombie (empty: the weapon's own, else the zombie kind's Flinch %)`;
          i.onchange = () => {
            const v = (get('stun') || [-1, -1, -1, -1]).slice();
            v[k] = i.value.trim() === '' ? -1 : Math.max(0, Math.min(100, Math.round(Number(i.value) || 0)));
            set('stun', v.every((x) => x < 0) ? null : v);
          };
          w.append(i);
        });
        return w;
      };
      const endlessBox = () => {   // (2026-12-28, the user: "granted unlimited ammo like the Lightning rifle in msn/msncyn")
        const c = check(!!get('endless'), '', (v) => set('endless', v));
        c.title = 'Its spare cartridges never run out, as the Lightning rifle\'s in the Mansion mission: it still reloads. Xbox.';
        return c;
      };
      let nameBox = el('span', 'muted', '—');
      const own1 = inPlace(id);   // (an added weapon with no upgraded twin: upgraded as it is)
      const clipBox = num(get('clip'), 0.5, (v) => set('clip', Math.max(1, Math.min(10, v))), 54);
      // (2026-12-25, the user: "Newly added weapons to Pack a punch arent able to be renamed and can't change their HUD
      // icons" -- on the Xbox each Pack-a-Punched weapon is now a weapon of its own: name, picture and clip, added ones
      // too; the PS2 still upgrades an added one in place)
      if (own1) clipBox.title = 'Xbox: its own bigger clip. (PS2: an added weapon is upgraded in place -- its clip stays the game\'s)';
      if (id) {   // the Pack-a-Punched one's own name in the game (empty: "+Name+")
        nameBox = el('input');
        nameBox.style.cssText = 'width:130px;font-size:11px';
        nameBox.maxLength = 30;
        nameBox.placeholder = '+' + label.replace(/\+$/, '') + '+';
        nameBox.value = (sv.pap.weapons[id] || {}).name || '';
        nameBox.onchange = () => set('name', nameBox.value.trim());
      }
      // how it is held, and its model (2026-12-28, the user: "I just meant to make it able to turn a single pistol to dual wield
      // or into a rifle")
      let kindBox = el('span', 'muted', '—'), lookBox = el('span', 'muted', '—');
      if (id) {
        const o = sv.pap.weapons[id] || {};
        const types = [['0', 'Single pistol'], ['1', 'Dual wield'], ['2', 'Sawn-off (one hand)'], ['3', 'Rifle (two hands)']];
        const mine = String((cat.gun_types || {})[id.toLowerCase()]);
        const was = types.find((x) => x[0] === mine);
        if (was) {   // (a bow, a knife or a throwable is held one way only)
          kindBox = el('select'); kindBox.style.cssText = 'font-size:11px;max-width:190px';
          kindBox.append(new Option(`${was[1]} (as it is)`, ''));
          for (const [v, tx] of types) if (v !== mine) kindBox.append(new Option(tx, v));
          kindBox.value = o.kind && o.kind !== mine ? o.kind : '';
          kindBox.title = 'How the upgraded one is held and fired. It stays the same weapon: its name, look, damage and clip are its own. Xbox.';
          kindBox.onchange = () => { if (kindBox.value) set('kind', kindBox.value); else { delete own().kind; mark(); } redraw(); };
        } else kindBox.title = 'Only pistols, twin guns, shotguns and rifles can change type.';
        lookBox = lookPick(o.model, 'as it is', id.toLowerCase(), (v) => { if (v) set('model', v); else { delete own().model; mark(); } redraw(); },
          'pgun_' + id.toLowerCase(), label, (kindBox.value || undefined));
      }
      // how many bullets one shot sends (2026-12-28, the user: "Add bullets per shot option for PAP weapons"): guns only
      const most = cat.pap_bullets_max || 64;   // (12 until 2026-12-29)
      let bulletsBox = capped(get('bullets') || 0, 1, 0, most, 'Bullets a shot', (v) => set('bullets', Math.round(v)), 54);
      bulletsBox.dataset.bullets = id || 'all';
      bulletsBox.title = `How many bullets one shot sends, 1 to ${most}. ` + 'Each does the full damage and the shot still uses one cartridge. '
        + '0: as many as the weapon itself (a pistol or rifle 1, a shotgun 7 or 8).' + (id ? '' : ' For all guns; bows, knives and throwables keep theirs.');
      if (id && !['0', '1', '2', '3'].includes(String((cat.gun_types || {})[id.toLowerCase()]))) {
        bulletsBox = el('span', 'muted', '—');
        bulletsBox.title = 'Only guns send bullets.';
      }
      const cells = [el('b', null, label), nameBox, kindBox, lookBox,
        num(get('damage'), 0.1, (v) => set('damage', Math.max(1, Math.min(10, v))), 54),
        clipBox,
        num(get('rate'), 0.1, (v) => set('rate', Math.max(1, Math.min(10, v))), 54),
        bulletsBox,
        check(!!get('auto'), '', (v) => set('auto', v)), sel('special'), permBox(), sel('melee'),
        check(!!get('dismember'), '', (v) => set('dismember', v)), pctBox(), limbBoxes(), check(!!get('pierce'), '', (v) => set('pierce', v)),
        num(get('speed') ?? 1, 0.05, (v) => set('speed', Math.max(0.5, Math.min(3, v))), 54),
        stunBox(),
        num(get('max_ammo') || 0, 10, (v) => set('max_ammo', Math.max(0, Math.min(9999, Math.round(v)))), 64),
        endlessBox(),
        id ? iconCell() : el('span', 'muted', '—'),
        id && sv.pap.weapons[id] && Object.keys(sv.pap.weapons[id]).length
          ? small('As all weapons', () => { delete sv.pap.weapons[id]; mark(); redraw(); }, 'Forget this weapon\'s own settings')
          : el('span')];
      // (down the panel: each setting's name and its control)
      cells.forEach((c, k) => {
        if (k === 0 || !heads[k] && !(c instanceof HTMLElement && c.tagName === 'BUTTON')) return;
        const row = el('tr');
        const th = el('td', null, heads[k] || ''); th.style.cssText = 'padding:3px 10px 3px 0;color:var(--muted);white-space:nowrap';
        const td = el('td'); td.style.padding = '3px 0'; td.append(c);
        row.append(th, td);
        rows.push(row);
      });
      if (own1) {   // (an added one: taken out of Pack-a-Punch again)
        const row = el('tr');
        const td = el('td'); td.colSpan = 2; td.style.padding = '6px 0 3px';
        td.append(small('Remove from Pack-a-Punch', () => {
          sv.pap.extra = sv.pap.extra.filter((x) => x !== id);
          delete sv.pap.weapons[id];
          picked = papSettings.picked = null;
          mark(); redraw();
        }, 'Take this weapon out of the Pack-a-Punch list (its settings here are forgotten)'));
        row.append(td);
        rows.push(row);
      }
    };
    let shown;   // (the weapon the panel shows: the same one again keeps its place)
    const redraw = () => {
      const lt = list.scrollTop, pt = shown === picked ? panel.scrollTop : 0;
      while (rows.length) rows.pop().remove();
      list.innerHTML = '';
      const btn = (label, id) => {
        const own = id && sv.pap.weapons[id] && Object.keys(sv.pap.weapons[id]).length;
        const b = el('button', id === picked ? 'primary' : 'ghost', label + (own ? ' •' : ''));
        b.style.cssText = 'text-align:left;font-size:12px';
        b.title = own ? 'Has settings of its own' : 'As All weapons';
        b.onclick = () => { picked = papSettings.picked = id; redraw(); };
        list.append(b);
      };
      // "Add a weapon…" (2026-12-24): any gun with no upgraded twin, picked from a list in its place
      const addable = (cat.pap_more || []).filter(([id]) => !sv.pap.extra.includes(id) && !twinIds.has(id));
      // (2026-12-25, the user: "'Add a weapon' is kind of glitched ... Fix it to where I can see all base weapons that
      // aren't already added": a button that turned into a list and back on losing focus -- now the list itself)
      const add = el('select');
      add.style.cssText = 'font-size:12px;max-width:190px';
      add.title = 'Any weapon that is not in the list below yet (Black Pistol, Scorpion, Sacred Bow, Knife, Dynamite, Bottle ...): '
        + 'Pack-a-Punch makes it an upgraded weapon of its own';
      add.append(new Option(addable.length ? `Add a weapon… (${addable.length})` : 'Add a weapon… (none left)', ''));
      for (const [id, nm] of addable) add.append(new Option(nm, id));
      add.disabled = !addable.length;
      add.onchange = () => {
        if (!add.value) return;
        sv.pap.extra.push(add.value);
        picked = papSettings.picked = add.value;
        mark(); redraw();
      };
      list.append(add);
      if (picked && !twinIds.has(picked) && !sv.pap.extra.includes(picked)) picked = papSettings.picked = null;
      btn('All weapons', null);
      for (const [id, name] of cat.pap_weapons || []) btn(name, id);
      for (const id of sv.pap.extra) if (!twinIds.has(id)) btn(moreName(id) + ' (added)', id);
      let toBase = null;
      if (picked && (cat.weapon_stats || []).some((x) => x[0].toLowerCase() === picked)) {
        toBase = small('Show base weapon stats', () => { closePopup(box); weaponSettings(sv, picked); }, 'This weapon in the Zombie base weapon settings: its own damage, clip, ammo ... before the upgrade');
        toBase.dataset.tobase = picked; toBase.style.marginLeft = '12px';
      }
      const name = picked ? (twinIds.has(picked) ? ((cat.pap_weapons || []).find((x) => x[0] === picked) || [picked, picked])[1]
        : moreName(picked)) : 'All weapons';
      const cap = el('tr'); const ct = el('td', null, name); ct.colSpan = 2; ct.style.cssText = 'font-weight:700;font-size:14px;padding-bottom:6px';
      if (toBase) ct.append(toBase);
      cap.append(ct); rows.push(cap);
      rowFor(name, picked);
      for (const r of rows) t.append(r);
      shown = picked;
      list.scrollTop = lt; panel.scrollTop = pt;
    };
    redraw();
    wrap.append(list, panel);
    box.append(wrap);
  }, 760);
}

function drawPerks(body, sv) {
  sv.perks = sv.perks || [];
  const s = tag(section('Perk machines', 'A spot on each map where a player presses X (Xbox) / Square (PS2) to buy a perk with the '
    + 'money kills pay: Double Tap (double damage), Juggernog (double health), Quick Revive (health comes back twice as fast, '
    + 'after half the wait), Stamina Up (runs 1.35 times as fast), Speed Cola (reloads twice as fast; Settings: how much), PHD Flopper (no harm from fire, explosions or your own weapons), '
    + 'Pack-a-Punch (upgrades the weapon in hand: Settings for damage, clip, fire rate, fully automatic). The perks show as '
    + 'badges above the ammo. A perk is lost with a life. Where a map has no spot of its own, '
    + 'one of its main floor\'s spawn points is used, away from the shopkeeper and the other machines.'), 'perks');
  const t = table([['Perk', 'What it gives'], ['Price $', 'What it costs'], ['From round', 'On sale from this round on'],
    ['Spots', 'Where it stands on each map (empty: picked for you)'], ['Effect', 'How strong the perk is'], '']);
  sv.perks.forEach((k, i) => {
    const own = Object.keys(k.at || {}).length;
    row(t, [pick((cat.perks || []).map((p) => [p[0], `${p[1]} (${p[2]})`]), k.kind, (v) => { k.kind = v; }),
      num(k.price, 50, (v) => { k.price = Math.max(0, v); }, 70),
      num(k.round || 1, 1, (v) => { k.round = Math.max(1, v); }, 50),
      (() => { const w = el('span'); w.style.cssText = 'display:flex;gap:4px';
        w.append(small(own ? `${own} map(s) set` : 'picked for you', () => spotsDialog(sv, k), 'A spot of its own on a map: x y z'),
          small('Show in 3D Editor', () => show3d(sv, { kind: 'perk', mode: at, i }), 'Open the map in the 3D editor, looking at this machine; click in the level to move it'));
        return w; })(),
      small(k.kind === 'packapunch' ? 'Settings (weapons)' : k.kind === 'deadshot' ? 'Settings'
        : `Settings (×${(k.mult ?? (cat.perk_mult || {})[k.kind] ?? 2)})`,
        () => (k.kind === 'packapunch' ? papSettings(sv) : perkSettings(k)), 'What this perk does, and how strongly'),
      small('Remove', () => { sv.perks.splice(i, 1); mark(); drawMode(); })]);
  });
  // (2026-12-24: machines a spot is picked for only on Zombies modes' maps unless this is ticked; spots you set always)
  s.append(check(sv.perks_auto ?? !!sv.zombies, 'Place chosen for you: a machine with no spot of its own on a map stands '
    + 'at one picked for it (unticked: only where you set a spot; on by itself in a Zombies mode)', (v) => { sv.perks_auto = v; }));
  if (sv.zombies) {   // (2026-12-29, the user: "Make a "Loose change" option for the perk machines that, when you crouch in front of a
    // machine, you are awarded a one time award of $100. Make it so if one player claims it, no one else can")
    const lc = sv.loose_change || {}, on = lc.on !== false;
    const put = (k, v) => { sv.loose_change = { on: true, money: 100, ...(sv.loose_change || {}), [k]: v }; };
    const w = tag(el('div'), 'loose_change');
    w.style.cssText = 'display:flex;gap:8px;align-items:center;font-size:13px;margin:6px 0';
    const amount = capped(lc.money ?? 100, 10, 0, 100000, 'Loose change', (v) => put('money', Math.round(v)), 64);
    amount.disabled = !on;
    const box = check(on, 'Loose change: crouching in front of a machine gives $', (v) => { put('on', v); amount.disabled = !v; });
    box.title = 'Once a match for each machine: the first player to crouch there gets it, nobody after. Xbox.';
    w.append(box, amount, el('span', 'muted', 'once a machine, to the first player'));
    s.append(w);
  }
  s.append(t, small('Add a perk machine', () => {
    const have = new Set(sv.perks.map((k) => k.kind));
    const next = (cat.perks || []).map((p) => p[0]).find((p) => !have.has(p)) || 'juggernog';
    sv.perks.push({ kind: next, price: next === 'packapunch' ? (cat.pap_price || 5000) : 2000, round: 1 });
    mark(); drawMode();
  }));
  s.append(drawPerkModels());
  body.append(s);
}

// each kind of machine's model: the placeholder prop, or one of your own (an .obj with its .mtl and pictures, or a .glb
// -- e.g. Black Ops 3's machines exported with your own tools), its size and turn; every mode's machines of that kind
const PERK_WORDS = { juggernog: /jugg/i, doubletap: /double.?tap/i, quickrevive: /quick.?revive/i, staminup: /stamin/i,
  speedcola: /speed.?cola/i, packapunch: /pack.?a.?punch|packapunch/i, phdflopper: /flopper|phd(?!.?slider)/i, deadshot: /dead.?shot/i,
  mulekick: /mule/i, widowswine: /widow/i, phdslider: /slider/i };
let perkObjPath = '';
// (also the 3D editor's doors' models: app.js calls it -- 2026-12-23)
window.perkFromPath = (kind, label) => perkFromPath(kind, label);
async function perkFromPath(kind, label, gun) {   // gun: {fit, done} for a weapon's model
  const path = (prompt(`${label}: the .obj's full path (e.g. E:\\Blender stuff\\juggernog.obj)`, perkObjPath) || '').trim().replace(/^"|"$/g, '');
  if (!path) return;
  perkObjPath = path;
  let list;
  try {
    toast('Reading the objects in ' + path + '…');
    const r = await call('sd_perk_model', { kind, path });
    if (r.ok === false) throw new Error(r.error_text);
    list = r.objects || [];
  } catch (e) { toast(e.message, 'bad'); return; }
  const want = PERK_WORDS[kind];
  const picked = new Set(list.filter((o) => want && want.test(o.name) && !/_off$/i.test(o.name)).slice(0, 1).map((o) => o.name));
  const shield = !!gun || /^(shield|card_|trap)/.test(kind);
  if (shield && list.length === 1) picked.add(list[0].name);
  popup(shield ? `${label}: which objects make it?` : `${label}: which object is the machine?`, (box) => {
    const n = el('div', 'muted', shield ? `${list.length} objects in the file. Tick the ones that make it, at most 10,000 triangles in all. `
        + 'A model much larger or smaller than the built-in one is made its size (Scale changes it after).'
      : `${list.length} objects in the file. Tick the machine (one is ticked for you when its name says so); `
      + 'at most 100,000 triangles in all. A model drawn in inches is made machine-sized (Scale changes it after).');
    n.style.cssText = 'font-size:12px';
    const lst = el('div');
    lst.style.cssText = 'max-height:50vh;overflow:auto;font-size:12px;display:flex;flex-direction:column;gap:2px';
    for (const o of list) {
      lst.append(check(picked.has(o.name), `${o.name} (${o.triangles.toLocaleString()} triangles)`, (v) => {
        if (v) picked.add(o.name); else picked.delete(o.name);
      }));
    }
    const go = small('Use the ticked object(s)', async () => {
      try {
        toast('Reading the model and its pictures…');
        const r = await call('sd_perk_model', { kind, path, objects: [...picked], fit: gun?.fit });
        if (r.ok === false) throw new Error(r.error_text);
        perkModels = r.models;
        const rep = r.report || {};
        toast(`${label}: ${rep.triangles || '?'} triangles, ${rep.pictures || 0} pictures`
          + (rep.missing && rep.missing.length ? `, missing ${rep.missing.join(', ')}` : '') + (shield ? '. Build puts it in the game.' : '. Build puts it at the machines.'), 'good');
        if (shield) window.rdrShieldModels?.();
        box.parentElement?.remove();   // (the window: it stayed open)
        if (gun) gun.done(); else drawMode();
      } catch (e) { toast(e.message, 'bad'); }
    });
    box.append(n, lst, go);
  }, 620);
}

// a perk's HUD picture (2026-12-24, the user: "the option to change the Perk icon next to the perk machine models
// settings"): Icon… picks a picture (fitted into 64 x 64, transparency kept), Default goes back to the short name;
// a power-up card's pictures go the same way (2026-12-28)
async function iconSet(args, what) {
  try {
    const r = await call('sd_perk_icon', args);
    if (r.ok === false) throw new Error(r.error_text);
    perkIcons = { icons: r.icons || {}, folder: r.folder || perkIcons.folder };
    if (String(args.kind || '').startsWith('card_')) cardPics = null;
    window.rdrShieldModels?.();   // (a card's picture: the 3D editor's own copy too)
    drawMode();
    if (r.report && r.report.length) toast(`${what}, but: ${r.report.join('; ')}`, 'warn');
    else toast(`${what}. In the game after a Build.`, 'good');
  } catch (e) { toast(e.message, 'bad'); }
}
// a picture file picked on this PC, read whole
function pickPicture(on) {
  const f = el('input'); f.type = 'file'; f.accept = 'image/png,image/jpeg,image/bmp,image/webp,.tga,.png,.jpg,.jpeg';
  f.onchange = () => {
    const file = f.files && f.files[0];
    if (!file) return;
    const rd = new FileReader();
    rd.onload = () => on(String(rd.result), file.name);
    rd.readAsDataURL(file);
  };
  f.click();
}

function drawPerkModels() {
  const box = el('div');
  box.style.cssText = 'margin-top:12px';
  box.append(el('div', 'muted', 'Machine models (every map, both consoles; put in by the next Build)'));
  const t = table([['Perk', ''], ['Model', 'The placeholder prop, or your own model'], ['Scale', 'Its size (1: as the file has it, in metres)'],
    ['Turn °', 'Turned round the up axis'], ['HUD icon', 'The picture shown above the ammo while you have the perk (Default: its short name)'], '']);
  const iconCell = (kind, label) => {
    const w = el('span'); w.style.cssText = 'display:inline-flex;gap:4px;align-items:center';
    if (kind === 'packapunch') { w.append(el('span', 'muted', '— (no badge)')); return w; }
    const mine = (perkIcons.icons || {})[kind];
    if (mine) {
      const img = el('img'); img.src = mine.png; img.title = mine.file || '';
      img.style.cssText = 'width:32px;height:32px;image-rendering:auto;background:#222;border-radius:3px';
      w.append(img);
    } else w.append(el('span', 'muted', 'Default'));
    w.append(small('Icon…', () => pickPicture((png, file) => iconSet({ kind, png, file }, `${label}: ${file} set as its HUD icon`)), 'Your own picture (PNG, JPG, TGA) as this perk\'s HUD icon -- fitted into 64 x 64, its shape and transparency kept'));
    if (mine) w.append(small('Default', () => iconSet({ kind, default: true }, `${label}: back to its short name`),
      'Show the perk\'s short name (DT, JUG ...) again in place of the picture'));
    return w;
  };
  box.append(small('Use the Gold Rush icons…', () => {
    const folder = (prompt('The Gold Rush perk pictures\' folder (gold_jugg.png, gold_double_tap.png ...):', perkIcons.folder || '') || '')
      .trim().replace(/^"|"$/g, '');
    if (folder) iconSet({ gold: folder }, 'The Gold Rush icons set for the perks');
  }, 'Every perk\'s HUD icon from the Gold Rush pictures, by their names (copied into the Studio: the folder is not needed after)'));
  for (const [kind, label] of (cat.perks || []).map((p) => [p[0], p[1]])) {
    const mine = perkModels[kind];
    const upload = small(mine ? 'Change…' : 'Upload model…', async () => {
      try {
        const got = await window.rdrPickModel();
        toast(`Reading ${got.file}…`);
        const r = await call('sd_perk_model', { kind, file: got.file, payload: got.payload });
        perkModels = r.models; drawMode();
        const miss = (r.report && r.report.missing) || [];
        if (miss.length) toast(`${label}: ${got.file} saved, but ${miss.length} material(s) have no picture (${miss.join(', ')}): `
          + 'pick the picture files with the model, or use "From a file on this PC…" (a picture packed in a .blend: '
          + 'Blender > File > External Data > Unpack Resources first).', 'warn');
        else toast(`${label}: ${got.file} saved. Build puts it at the machines.`, 'good');
      } catch (e) { toast(e.message, 'bad'); }
    });
    // (2026-12-22: an .obj on this PC -- the whole Blender scene exported, .tif pictures the browser can't read: the
    // Studio lists its objects, reads the picked one and its pictures from their own paths)
    const fromPath = small('From a file on this PC…', () => perkFromPath(kind, label),
      'Type the .obj\'s path: pick its machine among the objects inside; its pictures (TIFF, TGA, PNG ...) are read from where its .mtl says');
    const setting = (key, v) => call('sd_perk_model', { kind, [key]: v }).then((r) => { perkModels = r.models; })
      .catch((e) => toast(e.message, 'bad'));
    const sc = num(mine ? mine.scale : 1, 0.05, () => {}, 60);
    sc.onchange = () => setting('scale', Number(sc.value) || 1);
    const tu = num(mine ? mine.turn : 0, 15, () => {}, 60);
    tu.onchange = () => setting('turn', Number(tu.value) || 0);
    sc.disabled = tu.disabled = !mine;
    // the placeholder prop, picked (2026-12-23, the user: "placeholder object options for all perks"): an uploaded
    // model goes in its place
    const ph = el('select');
    ph.style.fontSize = '11px';
    const dflt = phDefault[kind] || 'barrel_comp.mod';
    for (const [f, lb] of phList) ph.append(new Option(f === dflt ? `${lb} (default)` : lb, f));
    ph.value = perkPh[kind] || dflt;
    ph.title = mine ? 'Your uploaded model is used in its place ("Use the placeholder" to go back to this)'
      : 'The game prop put at this perk\'s machines until you upload a model of your own';
    ph.onchange = async () => {
      try {
        const r = await call('sd_perk_model', { kind, placeholder: ph.value === dflt ? '' : ph.value });
        perkPh = r.placeholders || {};
        toast(`${label}: placeholder ${ph.options[ph.selectedIndex].text}${mine ? ' (your model is still used in its place)' : ''}. Build puts it at the machines.`, 'good');
      } catch (e) { toast(e.message, 'bad'); }
    };
    const modelCell = el('span');
    if (mine) {
      modelCell.append(el('span', null, `${mine.file}${mine.triangles ? ` (${mine.triangles} triangles)` : ''}`),
        el('span', 'muted', ' — placeholder: '), ph);
      ph.disabled = false;
    } else modelCell.append(ph);
    row(t, [label, modelCell, sc, tu, iconCell(kind, label), el('span', null)]);
    t.lastChild.lastChild.append(upload, fromPath, mine ? small('Use the placeholder', async () => {
      try { const r = await call('sd_perk_model', { kind, remove: true }); perkModels = r.models; drawMode(); } catch (e) { toast(e.message, 'bad'); }
    }) : '');
  }
  box.append(t);
  return box;
}

function spotsDialog(sv, k) {
  k.at = k.at || {};
  popup('Where the machine stands', (box) => {
    box.append(el('div', 'muted', 'x y z on each map (the Studio\'s 3D editor shows a spot\'s numbers). Empty: one of the map\'s '
      + 'spawn points, picked for you.'));
    for (const [id, name] of [...cat.maps, ...(cat.maps_own || [])]) {
      if (!sv.maps.includes(id)) continue;
      const line = el('div');
      line.style.cssText = 'display:flex;gap:8px;align-items:center';
      const lab = el('span', null, name); lab.style.width = '150px';
      const v = (k.at[id] || []).join(' ');
      const inp = txt(v, (t) => {
        const n = t.trim().split(/[\s,]+/).map(Number);
        if (t.trim() === '') delete k.at[id];
        else if (n.length === 3 && n.every((x) => Number.isFinite(x))) k.at[id] = n;
      }, 200);
      inp.placeholder = 'picked for you';
      line.append(lab, inp);
      box.append(line);
    }
  });
}

// the game-over screen (2026-12-21, the user: "a pan of the map with fade transitions showing your stats ... like
// Black Ops 2 zombies ... a music track ... that can be changed")
// a stream picked for one of the mode's music slots (sv[key]): its name, Play, Find…, None
function musicPick(sv, key, title, noneLabel) {
  const line = el('span');
  line.style.cssText = 'display:inline-flex;gap:8px;align-items:center;flex-wrap:wrap';
  const music = el('span', null, sv[key] || noneLabel || 'none');
  music.style.cssText = 'min-width:160px;font-family:var(--mono, monospace)';
  const audio = el('audio');
  const play = small('Play', () => { if (sv[key]) { audio.src = '/api/streams_wav?name=' + encodeURIComponent(sv[key] + '.stm'); audio.play(); } });
  const stop = small('Stop', () => { audio.pause(); });
  const find = small('Find…', () => popup(title, (box) => {
    const q = txt('', () => {}, 260); q.placeholder = 'a stream\'s name or words (e.g. music, theme, sad)';
    const hits = el('div'); hits.style.cssText = 'max-height:320px;overflow:auto;font-size:12px';
    const go = small('Search', async () => {
      hits.textContent = 'searching…';
      let r;
      try { r = await (await fetch('/api/streams_search?q=' + encodeURIComponent(q.value))).json(); } catch (err) { hits.textContent = err.message; return; }
      hits.innerHTML = '';
      for (const h of (r.hits || r.results || []).slice(0, 80)) {
        const nm = String(h.name || '').replace(/\.stm$/i, '');
        const ln = el('div'); ln.style.cssText = 'display:flex;gap:6px;align-items:center;padding:2px 0';
        ln.append(small('Play', () => { audio.src = '/api/streams_wav?name=' + encodeURIComponent(nm + '.stm'); audio.play(); }),
          small('Use', () => { sv[key] = nm; music.textContent = nm; mark(); toast(`${title}: ${nm}`, 'good'); }),
          el('span', null, nm + (h.caption ? ' — ' + h.caption : '') + (h.seconds ? ` (${Math.round(h.seconds)} s)` : '')));
        hits.append(ln);
      }
      if (!hits.childNodes.length) hits.textContent = 'Nothing found.';
    });
    const bar = el('div'); bar.style.cssText = 'display:flex;gap:8px'; bar.append(q, go);
    box.append(bar, hits);
  }, 640));
  const none = small('None', () => { sv[key] = ''; music.textContent = noneLabel || 'none'; mark(); });
  line.append(music, play, stop, find, none, audio);
  return line;
}

// the game-over screen (2026-12-21, the user: "a pan of the map with fade transitions showing your stats ... like
// Black Ops 2 zombies ... a music track ... that can be changed")
function drawEnd(body, sv) {
  const s = section('Game over screen', 'When every player has lost their last life: the picture fades, GAME OVER and the rounds '
    + 'survived come up over a slow turn round the map, then each player\'s kills, headshots, money earned and rounds; then '
    + 'back to the menu. Only when the players have a number of lives (the game\'s own Showdown options).');
  const line = el('div');
  line.style.cssText = 'display:flex;gap:10px;align-items:center;flex-wrap:wrap;font-size:13px';
  const secs = num(sv.end_secs ?? 18, 1, (v) => { sv.end_secs = Math.max(6, v); }, 54);
  // (its music: Music > Game over, each map its own -- 2026-12-24)
  line.append(el('span', 'muted', 'Length (s)'), secs, el('span', 'muted', 'Its music: Music > Game over'));
  s.append(line);
  body.append(s);
}

// the mode's music (2026-12-23, the user: "the option to change or remove the looping music in game, and add round change
// tracks ... an intro song play for the beginning of the level (not looped)")
function drawMusic(body, sv) {
  const s = section('Music', 'The music while you play. Level music: the map\'s own (empty), none at all, or a stream played '
    + 'over and over in its place. Game start: once as the game starts (a Level music you picked comes in after it ends; '
    + 'the first round\'s Round change track is left out). Round change: once as each round begins, over the level music. '
    + 'Game over: on the game over screen. Game over (escaped): there instead when the players paid for the buyable ending and got '
    + 'away (Xbox version). Any stream of the game (Find… searches them all).');
  // each map its own (2026-12-24, the user: "Music option should be a per level option"): All maps = the mode's; a map
  // picked can have music of its own (sv.music_maps[map]), else the mode's plays there
  sv.music_maps = sv.music_maps || {};
  const maps = sv.maps || [];
  if (drawMusic.forMap && !maps.includes(drawMusic.forMap)) drawMusic.forMap = '';
  const forMap = drawMusic.forMap || '';
  const names = new Map([...cat.maps, ...(cat.maps_own || [])].map(([id, n]) => [id, n]));
  const pickMap = el('select');
  pickMap.append(new Option('All maps (the mode\'s)', ''));
  for (const m of maps) pickMap.append(new Option(names.get(m) || m, m));
  pickMap.value = forMap;
  pickMap.onchange = () => { drawMusic.forMap = pickMap.value; drawMode(); };
  const forLine = el('div');
  forLine.style.cssText = 'display:flex;gap:10px;align-items:center;flex-wrap:wrap;font-size:13px;margin:3px 0 6px';
  const forLab = el('span', 'muted', 'Music for'); forLab.style.minWidth = '110px';
  forLine.append(forLab, pickMap);
  s.append(forLine);
  let tgt = sv;
  if (forMap) {
    const own = !!sv.music_maps[forMap];
    const ownBox = check(own, 'This map has music of its own (unticked: the mode\'s, All maps)', (v) => {
      if (v) sv.music_maps[forMap] = { loop_music: sv.loop_music || '', intro_music: sv.intro_music || '',
        round_music: sv.round_music || '', end_music: sv.end_music || '', win_music: sv.win_music || '', music_off: !!sv.music_off };
      else delete sv.music_maps[forMap];
      mark(); drawMode();
    });
    s.append(ownBox);
    if (!own) { body.append(s); return; }
    tgt = sv.music_maps[forMap];
  }
  const rows = [
    ['Level music', musicPick(tgt, 'loop_music', 'Level music', 'the map\'s own')],
    ['Game start', musicPick(tgt, 'intro_music', 'Game start (once)')],
    ['Round change', musicPick(tgt, 'round_music', 'Round change music')],
    ['Game over', musicPick(tgt, 'end_music', 'Game over music', forMap ? 'the mode\'s' : 'none')],
    // (2027-01-01, the user: "Add another Music option for Game Over (escaped)")
    ['Game over (escaped)', musicPick(tgt, 'win_music', 'Game over (escaped) music', forMap ? 'the mode\'s' : 'same as Game over')],
  ];
  // ambience (2026-12-24): the mode's own sound, looped, under the music -- the maps' Ambience zones (3D editor > Add to
  // level) play theirs while a player is inside
  // (2026-12-24, the user: "Ambience options should be Zone based, not just played anywhere on the map": the zones are
  // the way -- the mode's own pick is only what plays outside every zone, none unless set)
  if (!forMap) {
    const z = el('span');
    z.style.cssText = 'display:inline-flex;gap:8px;align-items:center;flex-wrap:wrap';
    z.append(small('Place ambience zones in the 3D Editor', () => show3d(sv, { kind: 'amb', i: 0 }),
      'Open the map in the 3D editor: Zombies > Add > Ambience zone -- a ball you size; its sound loops while a player is inside it'),
      el('span', 'muted', 'each zone has its own looping sound, heard only inside it'));
    rows.push(['Ambience zones', z]);
    rows.push(['Outside zones', musicPick(sv, 'ambience', 'Ambience outside every zone (looped; none: silence there)')]);
  }
  for (const [label, pick] of rows) {
    const line = el('div');
    line.style.cssText = 'display:flex;gap:10px;align-items:center;flex-wrap:wrap;font-size:13px;margin:3px 0';
    const lab = el('span', 'muted', label); lab.style.minWidth = '110px';
    if (label === 'Game over (escaped)' && !sv.zombies && !tgt.win_music) line.classList.add('zm-only');
    line.append(lab, pick);
    s.append(line);
  }
  const off = el('label'); off.style.cssText = 'display:flex;gap:6px;align-items:center;font-size:13px;margin-top:4px';
  const cb = el('input'); cb.type = 'checkbox'; cb.checked = !!tgt.music_off;
  cb.onchange = () => { tgt.music_off = cb.checked; mark(); };
  off.append(cb, el('span', null, 'No level music at all (only the game start, round change and game over tracks play)'));
  s.append(off);
  body.append(s);
}

// (2026-12-24, the user: "How the pack a punch weapons are laid out, I want the enemies tab to be laid out the same way
// to condense it a bit"): the kinds as buttons down the left, the one picked's settings listed down the right
function drawEnemies(body, sv) {
  const s = tag(section('Enemies', 'The kinds of enemy this mode sends: pick one on the left to see and change its settings. '
    + '"At once" is how many of a kind can be up at the same time '
    + '(the slots in the map\'s roster: 32 at most in all on the Xbox, 24 kinds; the PS2 has room for 14 at once and 12 kinds, and takes the first ones). Health, Speed (% of the character\'s walk and run) and Hit (the health each of its punches takes) are the character\'s own where empty. '
    + 'The zombie AIs come straight at the nearest player and fight with bare hands (weapon none). '
    + 'A kill pays its reward to every player (the $ on screen; the store spends it).'), 'enemies');
  const melee = (e) => (cat.melee || []).includes(e.ai);
  // the kind open (kept across redraws, each mode its own); after a Save that found something wrong with a kind, that kind
  const picks = drawEnemies.picked = drawEnemies.picked || {};
  const badKind = (i, warn) => problems.some((p) => p.field && p.field.startsWith(`m${at}.e${i}.`) && (warn || !p.warn));
  if (drawEnemies.seen !== problems) {
    drawEnemies.seen = problems;
    const first = sv.enemies.findIndex((_e, i) => badKind(i, true));
    if (first >= 0 && !badKind(picks[at] ?? -1, true)) picks[at] = first;
  }
  // the stagger rows of a kind (boss: he ignores the weapons' stun until it is unticked)
  const stunRows = (e, rows, boss) => {
    // (each kind its own stuns -- 2026-12-24, the user: "Make the Stun option available per zombie"; the mode-wide
    // boxes are gone, "default" is what they were by default: no)
    const w = el('span'); w.style.cssText = 'display:inline-flex;gap:3px;align-items:center;font-size:11px;flex-wrap:wrap';
    const opt = (key, title) => {
      const sel = pick([['', 'default (no)'], ['1', 'yes'], ['0', 'no']], e[key] == null ? '' : (e[key] ? '1' : '0'),
        (v) => { if (v === '') delete e[key]; else e[key] = v === '1'; });
      sel.style.minWidth = '84px'; sel.title = title; return sel;
    };
    // its flinch % by body part (2026-12-24, the user: "Add a flinch percent per body part, per zombie"): over "shot"
    const fl = () => (e.flinch || []).some((x) => x >= 0);
    const fb = small(fl() ? 'flinch ' + e.flinch.map((x) => (x >= 0 ? x : '-')).join('/') : 'flinch %', () => {
      popup(`${e.name || e.id}: flinch % by body part`, (box) => {
        box.append(el('div', 'muted', 'The chance a shot that does not kill staggers it, by where it hits (empty: as "shot"). '
          + 'A weapon\'s own Stun % (Weapons tab, Pack-a-Punch) comes first. Xbox.'));
        const cur = (e.flinch || [-1, -1, -1, -1]).slice();
        ['Head', 'Body', 'Arms', 'Legs'].forEach((nm, k) => {
          const line = el('div'); line.style.cssText = 'display:flex;gap:8px;align-items:center;margin-top:4px';
          const inp = el('input'); inp.type = 'number'; inp.min = '0'; inp.max = '100'; inp.step = '5'; inp.style.width = '60px';
          inp.value = cur[k] >= 0 ? String(cur[k]) : '';
          inp.onchange = () => {
            cur[k] = inp.value.trim() === '' ? -1 : Math.max(0, Math.min(100, Math.round(Number(inp.value) || 0)));
            e.flinch = cur.every((x) => x < 0) ? undefined : cur.slice();
            if (!e.flinch) delete e.flinch;
            mark();
            fb.textContent = fl() ? 'flinch ' + e.flinch.map((x) => (x >= 0 ? x : '-')).join('/') : 'flinch %';
          };
          const lab = el('span', null, nm); lab.style.minWidth = '50px';
          line.append(lab, inp, el('span', 'muted', '%'));
          box.append(line);
        });
      }, 360);
    }, 'The chance a shot staggers it, by body part (head / body / arms / legs)');
    w.append(el('span', 'muted', 'its hit staggers you'), opt('stun_player', 'Its hit staggers you (default: no, the hit only takes health)'),
             el('span', 'muted', 'a shot staggers it'), opt('stunned', 'A shot that does not kill staggers it (default: no; its flinch %, if set, comes first)'), fb);
    // (2026-12-25, the user: "Add a tickbox option for enemies to ignore weapon stun settings")
    const iw = el('label'); iw.style.cssText = 'display:inline-flex;gap:3px;align-items:center';
    iw.title = 'Ticked: the weapons\' own Stun % (Weapons tab, Pack-a-Punch) does not apply to it -- only its flinch % / "a shot staggers it"';
    const iwb = el('input'); iwb.type = 'checkbox'; iwb.checked = boss ? e.ignore_weapon_stun !== false : !!e.ignore_weapon_stun;
    iwb.onchange = () => { if (iwb.checked && !boss) e.ignore_weapon_stun = true; else if (!iwb.checked && boss) e.ignore_weapon_stun = false; else delete e.ignore_weapon_stun; mark(); };
    iw.append(iwb, el('span', 'muted', 'ignore weapon stun'));
    w.append(iw);
    rows.push(['Stun / flinch', 'Does its hit stagger you, and does a shot stagger it (default: no to both); the flinch % is the chance by body part', w]);
    // (2026-12-24, the user: "Add a Stun% chance on the player for the enemies tab"): over "its hit staggers you"
    const sp = el('span'); sp.style.cssText = 'display:inline-flex;gap:4px;align-items:center;font-size:11px';
    const spi = el('input'); spi.type = 'number'; spi.min = '0'; spi.max = '100'; spi.step = '5';
    spi.style.cssText = 'width:60px;font-size:11px'; spi.placeholder = 'default';
    spi.value = e.stun_player_pct != null && e.stun_player_pct >= 0 ? String(e.stun_player_pct) : '';
    spi.onchange = () => {
      if (spi.value.trim() === '') delete e.stun_player_pct;
      else e.stun_player_pct = Math.max(0, Math.min(100, Math.round(Number(spi.value) || 0)));
      spi.value = e.stun_player_pct != null ? String(e.stun_player_pct) : '';
      mark();
    };
    sp.append(spi, el('span', 'muted', '% of its hits stagger you (empty: as "its hit staggers you" above)'));
    rows.push(['Stun % on you', 'The chance (0-100 %) that a hit from this kind staggers the player. Empty: as "its hit staggers you" (yes: every hit, no / default: none). Xbox.', sp]);
  };
  const boss = sv.zombies && cat.boss, onBoss = boss && picks[at] === 'boss';
  let pi = onBoss ? 0 : (+picks[at] || 0);
  if (pi >= sv.enemies.length) pi = sv.enemies.length - 1;
  if (pi < 0) pi = 0;
  if (!onBoss) picks[at] = pi;

  const wrap = el('div');
  wrap.style.cssText = 'display:flex;gap:12px;align-items:flex-start';
  const list = el('div');
  list.style.cssText = 'display:flex;flex-direction:column;gap:3px;min-width:170px;max-height:70vh;overflow:auto';
  const panel = el('div');
  panel.style.cssText = 'flex:1;min-width:0';
  const btnText = (e, i) => (badKind(i) ? '⚠ ' : '') + (e.name || e.id) + (e.name && e.id && e.name !== e.id ? ` (${e.id})` : '');
  const btns = [];
  sv.enemies.forEach((e, i) => {
    const b = el('button', i === pi && !onBoss ? 'primary' : 'ghost', btnText(e, i));
    b.style.cssText = 'text-align:left;font-size:12px';
    if (badKind(i)) b.style.color = '#ff7b72';
    b.title = `${e.name || e.id}: ${(cat.ai || {})[e.ai] || e.ai}, ${e.type}`;
    b.onclick = () => { picks[at] = i; drawMode(); };
    btns.push(b);
    list.append(b);
  });
  if (!sv.enemies.length) list.append(el('div', 'muted', 'No kinds of enemy yet'));

  // the boss of a buyable ending (2026-12-29, the user: "Add him to the list of enemies in the Showdown settings so I can change his voice
  // lines there"): not one of the mode's kinds -- no round has him, his health and hits are the ending's own
  if (boss) {
    const b = el('button', onBoss ? 'primary' : 'ghost', `${boss[1]} (the boss)`);
    b.style.cssText = 'text-align:left;font-size:12px;margin-top:6px';
    b.title = 'Comes only in the boss fight of a buyable ending; no round calls him'; b.dataset.boss = '1';
    b.onclick = () => { picks[at] = 'boss'; drawMode(); };
    list.append(b);
  }
  if (onBoss) {
    const k = sv.boss_kind = sv.boss_kind || {};
    k.voice = k.voice || {};
    // (his kind for the dialogs: what they set goes into the mode's boss_kind)
    const who = { id: boss[0], name: boss[1], type: boss[2], ai: 'zombie_run', voice: k.voice,
      get looks() { return k.looks && k.looks.length ? k.looks : [4]; }, set looks(v) { k.looks = v; },
      get anims() { return k.anims || {}; }, set anims(v) { k.anims = v; } };
    const evs = ['shout', ...cat.voice_events.filter((ev) => ev !== 'window')];
    const lines = evs.reduce((a, ev) => a + (k.voice[ev] || []).length, 0), sh = (k.voice.shout || [])[0];
    const an = Object.values(k.anims || {}).filter(Boolean).length;
    const cap = el('div', null, boss[1]); cap.style.cssText = 'font-weight:700;font-size:14px;padding-bottom:6px';
    // (2026-12-31, the user: "show the rest of the settings that the rest of the enemies have")
    const set = (key) => (v) => { if (v === '' || v == null || Number.isNaN(v)) delete k[key]; else k[key] = v; };
    const rows = [
      ['Health', 'His health in round 1 (empty: the one set at the buyable ending in the 3D editor). What each round and player adds is set there', maybe(k.health, "the ending's", set('health'), 84)],
      ['Speed %', "His walk and run, in % of the character's own (empty: the one set at the buyable ending)", maybe(k.speed, "the ending's", set('speed'), 84)],
      ['Hit', 'The health each of his hits takes (empty: the one set at the buyable ending). His barrier has its own there', maybe(k.hit, "the ending's", set('hit'), 84)],
      ['Reward $', 'What killing him pays every player', num(k.reward || 0, 1, (v) => { if (v > 0) k.reward = v; else delete k.reward; }, 70)],
      ['Insta killed', 'Ticked: any hit kills him while the Insta-Kill power-up is on. Unticked: he takes only the hit\'s own damage. Xbox.',
        check(k.insta_killed === true, '', (v) => { if (v) k.insta_killed = true; else delete k.insta_killed; mark(); })],
    ];
    stunRows(k, rows, true);
    const vr = el('span'); vr.style.cssText = 'display:inline-flex;gap:8px;align-items:center;flex-wrap:wrap';
    vr.append(small(lines ? `${lines} lines` : 'none of your own', () => voiceDialog(who, evs), 'His voice lines, and his shout in the scene that begins the fight'),
      el('span', 'muted', 'Shout in the scene:'), el('span', null, sh ? (sh.caption || sh.name || `bank ${sh.bank} #${sh.code}`) : 'the usual one'));
    rows.push(['Voice', 'Voice lines: a random one when he comes in, when he is hit, when he dies', vr],
      ['Looks', 'Which textures he comes in with (several ticked: one at random)', small(lookLabel(who, sv), () => looksDialog(who, sv), 'Textures: tick boxes, several = one at random')],
      ['Animations', 'His walk, run, swings and deaths: any of the game\'s animations, the zombie clips or your own', small(an ? `${an} picked` : 'his own', () => { k.anims = k.anims || {}; animsDialog(who); }, 'Pick his animations')]);
    const r = el('table'); r.style.cssText = 'border-collapse:collapse;font-size:12px;width:auto';
    for (const [label, tip, c] of rows) {
      const tr = el('tr'), th = el('td', null, label), td = el('td');
      th.style.cssText = 'padding:3px 10px 3px 0;color:var(--muted);white-space:nowrap;vertical-align:top;cursor:help'; th.title = tip;
      td.style.padding = '3px 0'; td.append(c); tr.append(th, td); r.append(tr);
    }
    const n = el('div', 'muted', 'He comes only in the boss fight of a buyable ending, never in a round, one at a time. What each round and player adds to his health, his barrier and his helpers: 3D editor > Zombies > Buyable ending. He never crawls or loses limbs. Xbox.');
    n.style.cssText = 'font-size:12px;margin-top:8px';
    panel.append(cap, r, n);
  }
  const e = onBoss ? null : sv.enemies[pi];
  if (e) {
    const i = pi;
    const relabel = () => { if (btns[i]) btns[i].textContent = btnText(e, i); };
    const vn = (cat.voice_events || ['spawn', 'hurt', 'death']).reduce((a, k) => a + ((e.voice || {})[k] || []).length, 0);
    const an = Object.keys(e.anims || {}).length;
    const rows = [];   // [label, tip, control]
    rows.push(['Id', 'Its short name in the rounds and the game files (letters, numbers and _)',
      txt(e.id, (v) => { const id = v.replace(/[^a-z0-9_]/gi, '').toLowerCase(); renameKind(sv, e.id, id); e.id = id; relabel(); }, 120)]);
    rows.push(['Name', 'Its name here and in the Rounds table', txt(e.name, (v) => { e.name = v; relabel(); }, 160)]);
    rows.push(['Character', 'The character it is', pick(cat.characters, e.type, (v) => { e.type = v; })]);
    rows.push(['AI', 'How it fights: the zombie AIs come straight at the nearest player with bare hands; the others use a gun',
      tag(pick(Object.entries(cat.ai), e.ai, (v) => {
        const isMelee = (cat.melee || []).includes(v);
        e.ai = v;   // the zombies' AIs fight with bare hands, the others need a gun
        if (isMelee) { e.weapon = 'none'; e.fire = 'nofire'; } else if (e.weapon === 'none') { e.weapon = 'six_shooter'; e.fire = 'FireTbl_med'; }
        drawMode();
      }), `e${i}.ai`)]);
    rows.push(['Weapon', 'The weapon it carries (none: bare hands, for the zombie AIs)', tag(pick(cat.weapons, e.weapon, (v) => { e.weapon = v; }), `e${i}.weapon`)]);
    rows.push(['Fire rate', 'How often it shoots', pick(cat.fire, e.fire, (v) => { e.fire = v; })]);
    rows.push(['Accuracy', 'How well it aims', pick(cat.accuracy, e.accuracy, (v) => { e.accuracy = v; })]);
    rows.push(['Health', 'Its health (empty: the character\'s own)', tag(maybe(e.health, 'own', (v) => { e.health = v; }, 64), `e${i}.health`)]);
    rows.push(['Speed %', 'Its walk and run, in % of the character\'s own (empty: 100)', tag(maybe(e.speed, '100', (v) => { e.speed = v; }, 58), `e${i}.speed`)]);
    rows.push(['Hit', 'The health each of its punches takes (empty: the character\'s own)', tag(maybe(e.hit, 'own', (v) => { e.hit = v; }, 54), `e${i}.hit`)]);
    rows.push(['Reward $', 'What a kill pays every player', num(e.reward, 1, (v) => { e.reward = v; }, 70)]);
    rows.push(['At once', 'How many of this kind can be up at the same time', tag(num(e.at_once, 1, (v) => { e.at_once = Math.max(1, v); }, 50), `e${i}.at_once`)]);
    // the zombie-only settings (2026-12-24, the user saw "-" in them for the gun kinds and read it as broken: a gun
    // kind does not have them at all, so they are not shown for it)
    if (melee(e)) {
      const rfTip = 'A walking zombie: from this round on it comes in running (and lunges as it swings); 0: it always walks';
      let rf;
      if (e.ai === 'zombie') rf = num(e.run_from || 0, 1, (v) => { e.run_from = Math.max(0, Math.round(v)); }, 50);
      else rf = el('span', 'muted', /crawl/.test(e.ai) ? (/run/.test(e.ai) ? 'crawls fast from the start (its AI)' : 'crawls from the start (its AI)')
        : 'runs from the start (its AI)');
      rows.push(['Runs from round', rfTip, rf]);
    }
    if (melee(e) && sv.zombies) {
      // (2026-12-23, the user: per zombie type a "Crawler" tick box and a "Dismemberment" one)
      rows.push(['Crawler', 'It can become a crawler (a leg shot off, or alive after an explosion). Untick for a character the crawl clips do not fit',
        check(e.can_crawl !== false, '', (v) => { e.can_crawl = v; mark(); })]);
      rows.push(['Dismember', 'It can lose limbs (arms, legs, its head)', check(e.can_dismember !== false, '', (v) => { e.can_dismember = v; mark(); })]);
      // (2026-12-28, the user: "add the option for Insta kill to not instantly kill certain enemies ... as "Insta killed"")
      rows.push(['Insta killed', 'Ticked: any hit kills it while the Insta-Kill power-up is on. Untick for a strong enemy: it takes only the hit\'s own damage then. Xbox.',
        check(e.insta_killed !== false, '', (v) => { if (v) delete e.insta_killed; else e.insta_killed = false; mark(); })]);
      stunRows(e, rows, false);
    }
    rows.push(['Voice', 'Voice lines: a random one when it comes in, when it is hit, when it dies',
      tag(small(vn ? `${vn} lines` : 'none', () => voiceDialog(e), 'Voice lines: a random one when it comes in, when it is hit, when it dies'), `e${i}.voice`)]);
    rows.push(['Looks', 'Which heads and textures its enemies come in with (several ticked: one at random)',
      tag(small(lookLabel(e, sv), () => looksDialog(e, sv), 'Heads and textures: tick boxes, several = one at random'), `e${i}.looks`)]);
    rows.push(['Animations', 'Its walk, run, swings, kick and deaths: any of the game\'s animations, the zombie clips or your own',
      small(an ? `${an} picked` : 'its own', () => animsDialog(e), 'Pick its animations')]);
    rows.push(['', '', small('Remove this kind', () => {
      if (!confirm(`Remove the enemy kind "${e.name || e.id}"?`)) return;
      sv.enemies.splice(i, 1); picks[at] = Math.max(0, i - 1); mark(); drawMode();
    })]);
    const t = el('table');
    t.style.cssText = 'border-collapse:collapse;font-size:12px;width:auto';
    const cap = el('tr'); const ct = el('td', null, e.name || e.id); ct.colSpan = 2; ct.style.cssText = 'font-weight:700;font-size:14px;padding-bottom:6px';
    cap.append(ct); t.append(cap);
    for (const [label, tip, c] of rows) {
      const tr = el('tr');
      const th = el('td', null, label); th.style.cssText = 'padding:3px 10px 3px 0;color:var(--muted);white-space:nowrap;vertical-align:top';
      if (tip) { th.title = tip; th.style.cursor = 'help'; }
      const td = el('td'); td.style.padding = '3px 0'; td.append(c);
      tr.append(th, td);
      t.append(tr);
    }
    if (!melee(e)) {
      const n = el('div', 'muted', 'Runs from round, Crawler, Dismember and Stun are for the zombie AIs (Zombie, walks / runs / crawls).');
      n.style.cssText = 'font-size:11px;margin-top:6px';
      panel.append(t, n);
    } else if (!sv.zombies) {
      const n = el('div', 'muted zm-only', 'Crawler, Dismember and Stun are for a Zombies mode.');
      n.style.cssText = 'font-size:11px;margin-top:6px';
      panel.append(t, n);
    } else panel.append(t);
  }
  wrap.append(list, panel);
  const bar = el('div'); bar.style.cssText = 'display:flex;gap:8px;flex-wrap:wrap;margin-top:8px';
  bar.append(small('Add a kind of enemy', () => {
    let n = sv.enemies.length + 1;
    while (sv.enemies.some((x) => x.id === 'enemy' + n)) n++;
    sv.enemies.push({ id: 'enemy' + n, name: 'Enemy ' + n, type: 'rhd', ai: 'unified', weapon: 'six_shooter', fire: 'FireTbl_med',
                      accuracy: 'AccuracyTbl_med', reward: 75, at_once: 1, voice: {} });
    picks[at] = sv.enemies.length - 1;
    mark(); drawMode();
  }), small('Zombie voice from a folder…', async () => {
    // 2026-12-22, the user: "I have these zombie sounds I want used, apply these to our zombie"
    if (dirty) return toast('Save the game modes first', 'warn');
    const folder = prompt('A folder of WAVs in sub-folders by kind (attack, pain, death, taunt, amb, sprint, behind, crawler, elec):');
    if (!folder) return;
    toast('Making the zombie voice…');
    try {
      const r = await call('sd_zombie_voice', { folder });
      toast(`Zombie voice: bank ${r.bank}, ${r.ps2} PS2 and ${r.xbox} Xbox sounds, ${r.kinds} zombie kind(s) given it`
        + (r.notes && r.notes.length ? ` (${r.notes.join('; ')})` : '') + '. Build puts it in the game.', r.notes && r.notes.length ? 'warn' : 'good');
      data = null; await openModes();
    } catch (err) { toast(err.message, 'bad'); }
  }, 'Your WAVs as the zombies\' battle cries, hurts, deaths, taunts and groans: a sound bank of their own on both consoles'));
  if (!sv.zombies) bar.lastChild.classList.add('zm-only');
  s.append(wrap, bar);
  body.append(s);
}

// a kind's animations (2026-12-23, the user: "add a animation choosing option for enemies in the mode"): for each of
// its moves, a clip of the game's (any .anim of SWAT.DAT), one of the Studio's zombie clips or one of your own new ones
async function animsDialog(e) {
  let r;
  try { r = await call('sd_anim_names', { type: e.type }); } catch (err) { toast(err.message, 'bad'); return; }
  e.anims = e.anims || {};
  popup(`Animations: ${e.name}`, (box) => {
    const n = el('div', 'muted', 'Each move of this kind plays the clip picked here in place of its character\'s own (type a few letters: '
      + 'red_for_wlk, bty_fst_rgt_hit, zmb_walk ...). Empty: as it is (a zombie kind: the zombie clips). Your own animations '
      + '(Animations > New animation) are listed once a Build has put them in. Both consoles.');
    n.style.cssText = 'font-size:12px;margin-bottom:8px';
    box.append(n);
    const dl = el('datalist');
    dl.id = 'sdAnimNames';
    for (const c of [...(r.own || []), ...(r.clips || [])]) dl.append(new Option(c, c));
    box.append(dl);
    const own = new Set(r.own || []);
    for (const [g, label, slots] of r.slots || []) {
      const row = el('div');
      row.style.cssText = 'display:flex;gap:8px;align-items:center;margin:3px 0;font-size:12px';
      const inp = el('input');
      inp.setAttribute('list', 'sdAnimNames');
      inp.style.cssText = 'width:240px;font-size:12px';
      inp.value = e.anims[g] || '';
      inp.placeholder = (r.rep || {})[slots[0]] || 'as it is';
      const st = el('span', 'muted', '');
      const check = () => {
        const v = inp.value.trim();
        st.textContent = !v ? '' : own.has(v) ? 'a Studio clip' : (r.clips || []).includes(v) ? '' : 'not in the game (yet?)';
        st.style.color = v && !own.has(v) && !(r.clips || []).includes(v) ? '#e0a040' : '';
      };
      inp.onchange = () => {
        const v = inp.value.trim().replace(/\.anim$/i, '');
        if (v) e.anims[g] = v; else delete e.anims[g];
        check(); mark();
      };
      check();
      const lb = el('span', null, label);
      lb.style.cssText = 'width:190px';
      lb.title = slots.join(', ');
      row.append(lb, inp, small('Clear', () => { inp.value = ''; inp.onchange(); }), st);
      box.append(row);
    }
  });
}

function lookLabel(e, sv = {}) {
  const info = (cat.char_info || {})[e.type] || { heads: 0, looks: [] };
  const h = info.heads ? ((e.heads || []).length ? `${e.heads.length} head(s)` : 'any head') : '';
  const lk = e.looks && e.looks.length ? e.looks : (sv.zombies && (cat.melee || []).includes(e.ai) ? [4, 5, 6, 7] : [0]);
  const l = lk.every((x) => x >= 4) ? `zombified (${lk.length})` : lk.filter((x) => x > 0).length ? `${lk.length} look(s)` : 'own look';
  return [h, l].filter(Boolean).join(', ');
}

function renameKind(sv, from, to) {
  if (!to || from === to) return;
  for (const r of [...sv.rounds, ...((sv.special || {}).rows || [])]) for (const part of ['fixed', 'pool']) {
    if (r[part] && from in r[part]) { r[part][to] = r[part][from]; delete r[part][from]; }
  }
}

// Black Ops' rounds: as survival.cpp BozCount, BoHealth and BozGap have them
const BOZ_FIRST = [[6, 8, 13, 18, 24, 27, 28, 28, 29], [7, 9, 15, 21, 27, 31, 32, 33, 34], [9, 10, 18, 25, 32, 38, 40, 43, 45], [10, 12, 21, 29, 37, 45, 49, 52, 56]];
function bozCount(n, players) {
  if (n < 10) return BOZ_FIRST[players - 1][n - 1];
  const grow = n / 5 * (0.15 * n);
  return Math.floor(24 + (players === 1 ? grow * 3 : 6 * (players - 1) * grow) + 1e-9);
}
function bozHealth(n) {
  if (n < 10) return 50 + 100 * n;
  let v = 950;
  for (let i = 9; i < n; i++) v += Math.floor(v * 0.1);
  return v;
}
function bozTable(sv) {
  const t = el('table'), pct = Math.max(5, Math.min(500, Number(sv.bo_pct ?? 50) || 50)) / 100;
  t.style.cssText = 'border-collapse:collapse;font-size:12px;width:auto;margin:6px 0 2px';
  const line = (cells, tagName) => { const r = el('tr'); for (const c of cells) { const d = el(tagName, tagName === 'th' ? 'muted' : null, String(c)); d.style.cssText = 'padding:2px 12px 2px 0;text-align:left'; r.append(d); } t.append(r); };
  line(['Round', '1 player', '2 players', '3 players', '4 players', `Health (${Math.round(pct * 100)}%)`, 'One every'], 'th');
  for (const n of [1, 5, 10, 15, 20, 30, 40, 50])
    line([n, ...[1, 2, 3, 4].map((p) => bozCount(n, p)), Math.round(bozHealth(Math.min(n, sv.bo_cap || 40)) * pct).toLocaleString('en-US'), (Math.max(0.08, 2 * 0.95 ** (n - 1)) * 100 / (sv.boz_pace ?? 70)).toFixed(2) + ' s'], 'td');
  const w = el('div');
  const sp = el('div', 'muted', 'Special rounds, 1st / 2nd / 3rd / later: 6 / 6 / 8 / 8 a player, with ' + [400, 900, 1300, 1600].map((h) => Math.round(h * pct).toLocaleString('en-US')).join(' / ')
    + ' health.' + (sv.special && sv.special.on ? '' : ' They are off in this mode: tick "Special rounds: only" below to have them.'));
  sp.style.fontSize = '12px';
  w.append(t, sp);
  return w;
}

// what comes after the last row, in Rules and under Rounds (2026-12-28): two boxes of one setting, a change shown in both
function endlessNum(sv, key) {
  const i = num(sv[key] || 0, key === 'endless' ? 1 : 5, (v) => {
    sv[key] = Math.max(0, Math.min(999, Math.round(v)));
    for (const o of document.querySelectorAll(`#gmBody input[data-endless="${key}"]`)) if (o !== i) o.value = sv[key];
  }, 54);
  i.dataset.endless = key;
  i.min = '0'; i.max = '999';
  i.title = key === 'endless' ? 'Every round past the last row draws this many more than the one before' : 'No round has more enemies than this (0: no limit)';
  return i;
}

// how many can be out at one time, by the round's number (2026-12-29, the user: "add a Zombies at one time limit per round for how
// many zombies can be spawned in at once for said round, if not specified, max amount is used"): sv.up_rounds [{from, to, most}]
function upRounds(sv) {
  const most = () => (sv.boz ? sv.boz_max ?? 30 : 90), w = tag(el('div'), 'up_rounds'), rows = sv.up_rounds || [];
  w.style.cssText = 'margin-top:12px;font-size:13px';
  const h = el('div', null, 'Zombies at one time, by round');
  h.style.fontWeight = '600';
  const hint = el('div', 'muted', `A round that is not in this list has the most: ${most()} at one time. For all rounds: normal, BOZ and special ones.`);
  hint.style.fontSize = '12px';
  w.append(h, hint);
  rows.forEach((r, i) => {
    const l = el('div');
    l.style.cssText = 'display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-top:5px';
    const to = capped(r.to, 1, 1, 999, 'The last round', (v) => { r.to = Math.round(v); }, 54);
    const from = capped(r.from, 1, 1, 999, 'The first round', (v) => {
      const one = r.to === r.from;
      r.from = Math.round(v);
      if (one || r.to < r.from) { r.to = r.from; to.value = r.to; }
    }, 54);
    from.title = 'The first round this counts for';
    to.title = 'The last round this counts for (the same number: that one round only)';
    const n = capped(r.most, 1, 1, 90, 'Zombies at one time', (v) => { r.most = Math.round(v); }, 54);
    n.title = 'How many zombies can be out at the same time in these rounds. The next one comes in when one dies.';
    l.append(el('span', 'muted', 'Round'), from, el('span', 'muted', 'to'), to, el('span', 'muted', ': at most'), n, el('span', 'muted', 'at one time'),
      small('Remove', () => { rows.splice(i, 1); mark(); drawMode(); }));
    w.append(l);
  });
  const add = small('Add a limit', () => {
    const last = rows[rows.length - 1], at = last ? Math.min(999, Math.max(last.from, last.to) + 1) : 1;
    sv.up_rounds = [...rows, { from: at, to: at, most: last ? last.most : Math.min(10, most()) }];
    mark(); drawMode();
  }, 'A round, or a stretch of rounds, with its own number of zombies out at the same time');
  add.style.marginTop = '6px';
  w.append(add);
  return w;
}

// an option that changes nothing while BOZ sets the rounds: outlined in yellow, still there to edit for when BOZ is off (2026-12-29,
// the user: "in the Rounds section, outline in yellow what options what can't be affected by change due to BOZ being applied")
function bozOff(sv, node, why) {
  if (!sv.boz || !node) return node;
  node.style.outline = '2px solid #ffd23f';
  node.style.outlineOffset = '-1px';
  node.dataset.bozoff = '1';
  node.title = `No effect while BOZ is on: ${why || 'Black Ops sets this'}. ${node.title || ''}`.trim();
  return node;
}

function drawRounds(body, sv) {
  const ks = kinds(sv);
  const s = tag(section('Rounds', 'Each round: the enemies it always has, then "random picks" more drawn from its pool (a type\'s weight '
    + 'is its chance), all in a shuffled order, one every "gap" seconds. After the last round its pattern repeats with more picks.'), 'rounds');
  const head = [['Round', 'The round\'s number. After the last one, its pattern repeats with more random picks each time.'],
    ['Gap (s)', 'Seconds between one enemy coming in and the next in this round.']];
  for (const k of ks) head.push([k + ' (always)', `How many ${k} enemies this round always has.`]);
  for (const k of ks) head.push([k + ' (pool weight)', `${k}'s chance in this round's random picks: its weight against the other `
    + 'types\' weights (0: never picked; 2 is twice as likely as 1).']);
  head.push(['Random picks', 'How many more enemies this round draws at random from its pool, on top of the ones it always has.'], '');
  if (sv.boz) { const bn = el('div', null, 'BOZ is on (Rules): Black Ops sets how many come and how fast. These rows only decide which kinds, and in what proportion.');
    bn.style.cssText = 'font-size:12px;color:var(--gold);margin-bottom:6px';
    const key = bozOff(sv, el('span', null, 'Outlined in yellow'));
    key.style.cssText += ';padding:1px 6px;margin-right:6px;border-radius:3px';
    const kl = el('div');
    kl.style.cssText = 'font-size:12px;margin-bottom:8px';
    kl.append(key, el('span', 'muted', '= changing it does nothing while BOZ is on.'));
    s.append(bn, kl);
  }
  const t = table(head);
  sv.rounds.forEach((r, i) => {
    r.fixed = r.fixed || {}; r.pool = r.pool || {};
    const picks = num(r.picks || 0, 1, (v) => { r.picks = v; }, 46);
    // (under BOZ the picks only weigh the pool against the "always" ones: with one of the two empty they change nothing)
    const state = () => {
      const some = (o) => ks.some((k) => Number(o[k]) > 0), off = !(some(r.fixed) && some(r.pool));
      picks.style.outline = ''; picks.title = ''; delete picks.dataset.bozoff;
      if (off) bozOff(sv, picks, 'Black Ops sets how many come');
      else if (sv.boz) picks.title = 'With BOZ on: how much the pool weighs against the ones that always come';
    };
    const cells = [String(i + 1), bozOff(sv, num(r.gap, 0.5, (v) => { r.gap = v; }, 54), 'Black Ops sets how fast they come')];
    for (const k of ks) cells.push(num(r.fixed[k] || 0, 1, (v) => { r.fixed[k] = v; state(); }, 46));
    for (const k of ks) cells.push(num(r.pool[k] || 0, 1, (v) => { r.pool[k] = v; state(); }, 46));
    state();
    cells.push(picks, small('Remove', () => { sv.rounds.splice(i, 1); mark(); drawMode(); }));
    tag(row(t, cells), `r${i}`);
  });
  const wrap = el('div');
  wrap.style.overflowX = 'auto';
  wrap.append(t);
  s.append(wrap, small('Add a round', () => {
    const last = sv.rounds[sv.rounds.length - 1] || { gap: 3, fixed: {}, pool: {}, picks: 0 };
    sv.rounds.push(JSON.parse(JSON.stringify(last)));
    mark(); drawMode();
  }));
  const after = el('div');
  after.style.cssText = 'display:flex;gap:6px;align-items:center;flex-wrap:wrap;font-size:13px;margin-top:8px';
  after.append(el('span', 'muted', 'After the last row:'), bozOff(sv, endlessNum(sv, 'endless'), 'Black Ops sets how many come'), el('span', 'muted', 'more random picks each round, up to'),
    bozOff(sv, endlessNum(sv, 'endless_limit'), 'Black Ops sets how many come'), el('span', 'muted', 'enemies in a round (0: no limit)'));
  s.append(after, upRounds(sv));
  body.append(s);
  drawSpecialRounds(body, sv);
}

// the special rounds' own difficulty curve (2026-12-25, the user: "Add a section under rounds as "Special Rounds" to let you
// have a custom difficulty curve for special rounds like regular Rounds has with increasing zombie count settings"): a row
// per special round (the 1st, the 2nd ...), past the last row its pattern again with more picks each special round
function drawSpecialRounds(body, sv) {
  const sp = sv.special || (sv.special = { on: false, kinds: [], first: [5, 6, 7], every: 5, count: 0 });
  sp.rows = sp.rows || [];
  // (2026-12-25, the user: "I made some changes and now zombies aren't spawning as often. I don't fully understand the
  // settings and what they do": said plainly, and each row's total shown)
  const s = tag(section('Special Rounds', 'A special round takes the place of a normal round (first at one of the "Starts at" '
    + 'rounds, then every "Every" rounds). Each row below is one special round: row 1 is the first special round of the match, '
    + 'row 2 the second, and so on. Gap (s) = seconds between one enemy coming in and the next -- the bigger it is, the slower '
    + 'they arrive (1 to 2 is a steady stream; 5 is one every 5 seconds). "(always)" = how many of that kind always come. '
    + '"Random picks" = how many more come, picked at random by the pool weights (no weights: any ticked kind). Total = '
    + 'always + random picks. After the last row, the last row is used again with "more random picks" added each time. '
    + 'How many can be up at once is the special rounds\' own "At once". No rows: the old single "enemies" count.'), 'specialrounds');
  if (!sp.on) s.append(el('div', 'muted', 'Special rounds are off for this mode (tick "Special rounds: only" above to use them).'));
  const all = kinds(sv);
  const ks = (sp.kinds || []).length ? all.filter((k) => sp.kinds.includes(k)) : all;
  const head = [['Special round', 'Which special round: 1 is the first one of the match.'],
    ['Gap (s)', 'Seconds between one enemy coming in and the next in this special round.']];
  for (const k of ks) head.push([k + ' (always)', `How many ${k} enemies this special round always has.`]);
  for (const k of ks) head.push([k + ' (pool weight)', `${k}'s chance in this special round's random picks (0: never).`]);
  head.push(['Random picks', 'How many more enemies it draws at random from its pool (no pool weights: from the ticked kinds).'],
    ['Total', 'How many enemies this special round has in all (always + random picks)'], '');
  const t = table(head);
  sp.rows.forEach((r, i) => {
    r.fixed = r.fixed || {}; r.pool = r.pool || {};
    const cells = [String(i + 1), num(r.gap ?? 2, 0.5, (v) => { r.gap = v; }, 54)];
    for (const k of ks) cells.push(num(r.fixed[k] || 0, 1, (v) => { r.fixed[k] = v; }, 46));
    for (const k of ks) cells.push(num(r.pool[k] || 0, 1, (v) => { r.pool[k] = v; }, 46));
    const total = el('span', 'muted');
    const sum = () => { total.textContent = String(ks.reduce((n, k) => n + (Number(r.fixed[k]) || 0), 0) + (Number(r.picks) || 0)); };
    sum();
    const picksBox = num(r.picks || 0, 1, (v) => { r.picks = v; sum(); }, 46);
    cells.push(picksBox, total, small('Remove', () => { sp.rows.splice(i, 1); mark(); drawMode(); }));
    tag(row(t, cells), `sr${i}`);
  });
  const wrap = el('div');
  wrap.style.overflowX = 'auto';
  wrap.append(t);
  const grow = num(sp.grow || 0, 1, (v) => { sp.grow = Math.max(0, Math.round(v)); }, 46);
  grow.title = 'After the last row: this many more random picks for each further special round';
  // (2026-12-29, the user: "these "fidget" special rounds should be at a faster spawn increase rate. Each time a normal round, make it
  // count towards the fidget round getting it's spawn increase"): not set, a third of the growth
  const growN = tag(capped(sp.grow_normal ?? Math.round((sp.grow || 0) / 3), 1, 0, 99, 'More for every normal round', (v) => { sp.grow_normal = Math.round(v); }, 46), 'special_grow_normal');
  growN.title = 'Every normal round played adds this many too (not set: a third of the number before it)';
  grow.addEventListener('input', () => { if (sp.grow_normal === undefined) growN.value = Math.round((sp.grow || 0) / 3); });
  const gl = el('div'); gl.style.cssText = 'display:flex;gap:8px;align-items:center;font-size:13px;margin-top:6px';
  gl.append(el('span', 'muted', 'After the last row:'), grow, el('span', 'muted', 'more random picks each special round,'),
    growN, el('span', 'muted', 'more for every normal round played, up to'),
    tag(num(sp.limit || 0, 5, (v) => { sp.limit = Math.max(0, Math.min(999, Math.round(v))); }, 54), 'special_limit'), el('span', 'muted', 'enemies in one (0: no limit)'));
  // (2026-12-29, the user: "The increase is way too high. Starting at 25 on solo seems good, then make it increment the way normal rounds do")
  const natural = sp.natural !== false;
  const nl = el('div'); nl.style.cssText = 'display:flex;gap:8px;align-items:center;flex-wrap:wrap;font-size:13px;margin-top:6px';
  const nat = check(natural, 'Grow the way normal rounds do', (v) => { sp.natural = v; mark(); drawMode(); });
  nat.title = 'The first special round has the number beside it for a player alone; each later one, and each player more, has as many times that as a normal round would. '
    + 'The table then only says which enemies, how they are mixed and the shortest gap.';
  nl.append(nat, el('span', 'muted', 'starting with'), tag(capped(sp.start ?? 25, 1, 1, 200, 'The first special round\'s enemies', (v) => { sp.start = Math.round(v); }, 54), 'special_start'),
    el('span', 'muted', 'enemies for one player'));
  tag(nl, 'special_natural');
  if (natural) gl.style.display = 'none';
  // what it leaves (2026-12-28, the user: "the option to have the final zombie drop a powerup, add an extra power up option for if 100% accuracy was met too")
  const dr = sp.drops || {};
  const putDrop = (k, v) => { sp.drops = { ...(sp.drops || {}), [k]: v }; mark(); };
  const cardsOf = [['any', 'any card'], ...CARD_LOOKS.map(([k, l]) => [k, l])];
  const dl = el('div'); dl.style.cssText = 'display:flex;gap:8px;align-items:center;flex-wrap:wrap;font-size:13px;margin-top:6px';
  // (which one: 2026-12-28, the user: "add the option to select which power up is dropped")
  const which = (on, k) => {
    const p = pick(cardsOf, dr[k] || 'any', (v) => putDrop(k, v));
    p.disabled = !on; p.dataset.dropcard = k;
    p.title = on ? 'Which power-up it is' : 'Tick the box before it first';
    return p;
  };
  const last = check(!!dr.last, 'The last enemy drops a power-up', (v) => { putDrop('last', v); drawMode(); });
  const perfect = check(!!dr.perfect, 'One more for 100 % accuracy', (v) => { putDrop('perfect', v); drawMode(); });
  last.title = 'Where the special round\'s last enemy fell, a card always lies';
  perfect.title = 'A second card if every shot the players fired in the special round hit an enemy (knives and throwables do not count)';
  dl.append(last, el('span', 'muted', 'which one:'), which(!!dr.last, 'card'), perfect, el('span', 'muted', 'which one:'), which(!!dr.perfect, 'perfect_card'));
  if ((sv.powerups || {}).on === false) dl.append(el('span', 'muted', '(power-up cards are off for this mode: nothing drops)'));
  tag(dl, 'special_drops');
  s.append(dl);
  s.append(wrap, small('Add a special round', () => {
    const last = sp.rows[sp.rows.length - 1] || { gap: 2, fixed: {}, pool: {}, picks: Math.max(4, sp.count || 0) };
    sp.rows.push(JSON.parse(JSON.stringify(last)));
    mark(); drawMode();
  }), nl, gl);
  body.append(s);
}

function drawShop(body, sv) {
  const s = tag(section('Store', 'What the shopkeeper sells in the breaks. "Rebuy / ammo price" is what a weapon costs again once the player '
    + 'has it (it gives its cartridges again; -1: not again). "Cartridges" a purchase gives (0: the weapon\'s own). "Stock": how many '
    + 'times it can be bought in a match. "From round": in the break after that round on.'), 'shop');
  // the shopkeeper: on or off (2026-12-22, the user: "Add the option to remove the shop keeper from the mode"; in the
  // Store section since 2026-12-24)
  const shopPick = pick([['', 'none (no store)'], ...cat.characters.map((c) => [c, c])], sv.shopkeeper || '',
    (v) => { sv.shopkeeper = v; if (v) sv.shop_last = v; shopOn.querySelector('input').checked = !!v; });
  const shopOn = check(!!sv.shopkeeper, 'Shopkeeper (store in the breaks)', (v) => {
    if (v) sv.shopkeeper = sv.shop_last || sv.shopkeeper || 'own01';
    else { if (sv.shopkeeper) sv.shop_last = sv.shopkeeper; sv.shopkeeper = ''; }
    shopPick.value = sv.shopkeeper || '';
  });
  shopOn.title = 'Untick: no shopkeeper comes and there is no store (the perk machines, wall buys and box still work)';
  shopPick.title = 'Who the shopkeeper is';
  const keeper = el('div');
  keeper.style.cssText = 'display:flex;gap:10px;align-items:center;flex-wrap:wrap;font-size:13px;margin-bottom:8px';
  keeper.append(shopOn, shopPick);
  s.append(keeper);
  const t = table(['Item', 'Price $', 'Rebuy / ammo $', 'Cartridges', 'Stock', 'From round', '']);
  const items = cat.items.map((x) => [x.item, `${x.item} (${x.kind}, $${x.price})`]);
  sv.shop.forEach((it, i) => row(t, [pick(items, it.item, (v) => { it.item = v; }),
    num(it.price, 1, (v) => { it.price = v; }, 70), num(it.rebuy, 1, (v) => { it.rebuy = v; }, 70),
    num(it.ammo, 1, (v) => { it.ammo = v; }, 60), num(it.stock, 1, (v) => { it.stock = Math.max(1, v); }, 50),
    num(it.round, 1, (v) => { it.round = Math.max(1, v); }, 50),
    small('Remove', () => { sv.shop.splice(i, 1); mark(); drawMode(); })]));
  s.append(t, small('Add an item', () => {
    sv.shop.push({ item: cat.items[0]?.item || 'Six_Shooter', price: cat.items[0]?.price || 150, rebuy: 50, ammo: 12, stock: 5, round: 1 });
    mark(); drawMode();
  }));
  body.append(s);
}

// ---------------------------------------------------------------- voice lines
// the moments a kind says something (2026-12-23: walking, running, near, swinging, at a window, on fire added)
const VOICE_TITLES = { spawn: 'Comes in', hurt: 'Is hit', foot: 'Shot in the foot', death: 'Dies', idle: 'Idle (no one near)', ambient: 'Walking around',
  sprint: 'Running at you', near: 'Close to a player', taunt: 'Taunts while chasing', attack: 'Attacking', window: 'At a window',
  burn: 'On fire', shout: 'His shout in the scene' };
const VOICE_TIPS = {
  shout: 'Pig Josh\'s shout when he has got up, in the scene that begins the boss fight (one line; none: the usual shout)',
  idle: 'Every 9 s or so while no player is within 25 m (quiet moans, breathing)',
  ambient: 'Every few seconds while it is 6 to 25 m from the players (moans, growls)',
  sprint: 'In place of Walking around for kinds that run (Zombie, runs): every few seconds while it runs at you',
  near: 'Every few seconds while it is 2 to 6 m from a player (behind you)',
  attack: 'Every few seconds while it is close enough to swing',
  window: 'Every few seconds while it tears at a window\'s boards (Zombies maps)',
  burn: 'While it is on fire',
  foot: 'When a shot hits a lower leg (in place of Is hit)',
  taunt: 'Now and then (every 8 s or so) while it comes at a player 3 to 25 m away: a random one of its lines',
};
function voiceDialog(e, evs = cat.voice_events) {   // evs: the moments shown (the boss has his shout too)
  e.voice = e.voice || {};
  const addLine = (ln) => {   // (the shout is one line: the last picked)
    if (target === 'shout') e.voice.shout = [ln]; else (e.voice[target] = e.voice[target] || []).push(ln);
  };
  const back = el('div');
  back.style.cssText = 'position:fixed;inset:0;z-index:140;background:rgba(0,0,0,.55);display:flex;align-items:center;justify-content:center';
  const box = el('div');
  box.style.cssText = 'width:min(820px,96vw);max-height:90vh;overflow:auto;background:var(--bg2);border:1px solid var(--line);'
    + 'border-radius:6px;padding:14px 16px;display:flex;flex-direction:column;gap:10px';
  const h = el('div', null, `Voice lines: ${e.name}`);
  h.style.cssText = 'font:var(--t-head);color:var(--title)';
  const note = el('div', 'muted', 'A random one of a list plays when it comes in, when it is hit (one at a time), when it dies, and '
    + 'every few seconds while walking around, running at you, close to a player, attacking, at a window or on fire (hover a title). '
    + 'Search the game\'s voice lines by their words, or pick a character\'s sound bank; play one, add it to a list.');
  note.style.fontSize = '12px';
  const lists = el('div');
  lists.style.cssText = 'display:flex;gap:10px;flex-wrap:wrap';
  let target = evs.includes('shout') ? 'shout' : 'spawn';
  function drawLists() {
    lists.innerHTML = '';
    for (const ev of evs) {
      const col = el('div');
      col.style.cssText = 'flex:1;min-width:220px;border:1px solid var(--line);border-radius:5px;padding:6px'
        + (target === ev ? ';outline:2px solid var(--gold,#c9a227)' : '');
      const head = el('div', null, VOICE_TITLES[ev] || ev);
      head.title = VOICE_TIPS[ev] || '';
      head.style.cssText = 'font-weight:600;cursor:pointer';
      head.onclick = () => { target = ev; drawLists(); };
      col.append(head);
      for (const [i, v] of (e.voice[ev] || []).entries()) {
        const r = el('div');
        r.style.cssText = 'display:flex;gap:6px;align-items:center;font-size:12px';
        r.append(el('span', 'mono', v.name || (v.bank != null ? `bank ${v.bank} #${v.code}` : 'pick again')),
          el('span', 'muted', v.caption && v.caption !== v.name ? v.caption : ''));
        // (2026-12-24, the user: "Add a preview button for banks that are already applied to the voice lines"): a
        // bank line's takes one after another, as the Xbox plays them (its PS2 copy when there is none)
        if (v.bank != null) r.append(small('▶', () => previewBank(v), 'Play this line (each press the next take)'));
        else if (v.name) r.append(small('▶', () => { audio.src = '/api/streams_wav?name=' + encodeURIComponent(v.name + '.stm'); audio.play().catch(() => toast('That line does not play here.', 'warn')); }, 'Play this line'));
        r.append(small('x', () => { e.voice[ev].splice(i, 1); mark(); drawLists(); }));
        col.append(r);
      }
      if (!(e.voice[ev] || []).length) col.append(el('div', 'muted', 'none'));
      lists.append(col);
    }
  }
  const takeAt = {};
  async function previewBank(v) {
    let r;
    try { r = await call('sd_bank_lines', { bank: v.bank }); } catch (err) { toast(err.message, 'bad'); return; }
    const ln = (r.lines || []).find((x) => x.code === v.code);
    const takes = ((ln && ln.takes) || []).filter((t) => !t.missing);
    if (!takes.length) { toast(`Bank ${v.bank} has no sound for #${v.code}`, 'warn'); return; }
    const key = `${v.bank}:${v.code}`;
    const t = takes[(takeAt[key] = ((takeAt[key] ?? -1) + 1)) % takes.length];
    const ps2 = `/api/sound_wav?archive=BANKS.DAT&name=snd_${v.bank}.bd&index=${t.wave ?? t.split}`;
    audio.onerror = () => { if (!audio.src.includes('sound_wav')) { audio.src = ps2; audio.play().catch(() => {}); } };
    audio.src = t.stream ? '/api/streams_wav?name=' + encodeURIComponent(t.name + '.stm')
      : `/api/xsound_wav?name=snd_${v.bank}.bd&mod=1&keys=${t.split}`;
    audio.play().catch(() => {});
    toast(`#${v.code} take ${(takeAt[key] % takes.length) + 1} of ${takes.length}`, 'good');
  }
  const sline = el('div');
  sline.style.cssText = 'display:flex;gap:8px;align-items:center';
  const q = el('input');
  q.placeholder = 'words of a line (its caption) or its file name';
  q.style.flex = '1';
  const go = el('button', null, 'Search');
  sline.append(q, go);
  const hits = el('div');
  hits.style.cssText = 'max-height:300px;overflow:auto;font-size:12px';
  const audio = new Audio();
  async function search() {
    hits.innerHTML = 'searching…';
    let r;
    try { r = await (await fetch('/api/streams_search?q=' + encodeURIComponent(q.value))).json(); } catch (err) { hits.textContent = err.message; return; }
    hits.innerHTML = '';
    for (const hrow of r.hits || []) {
      // the line by its file name: Save and apply puts it in the maps' own sound lists, so any line of the game plays
      const name = (hrow.name || '').replace(/\.x?stm$/i, '');
      if (!name) continue;
      const line = el('div');
      line.style.cssText = 'display:flex;gap:6px;align-items:center;padding:2px 0;border-bottom:1px solid var(--line);flex-wrap:wrap';
      line.append(small('Play', () => { audio.src = '/api/streams_wav?name=' + encodeURIComponent(hrow.name); audio.play(); }),
        small('Add', () => {
          if ((e.voice[target] || []).some((v) => v.name === name)) return;
          addLine({ name, caption: (hrow.caption || name).slice(0, 60) });
          mark(); drawLists();
        }));
      line.append(el('span', 'mono', name), el('span', 'muted', hrow.caption || ''));
      hits.append(line);
    }
    if (!hits.childNodes.length) hits.textContent = 'nothing found';
  }
  go.onclick = search;
  q.onkeydown = (ev) => { if (ev.key === 'Enter') search(); };

  // ---- or from a character's sound bank (its own grunts, cries and taunts: a code is a few takes, one at random). The
  // kind uses the first one as its sound set; lines of more banks are loaded by the game as a match begins (2026-12-30).
  const bline = el('div');
  bline.style.cssText = 'display:flex;gap:8px;align-items:center;flex-wrap:wrap';
  const bsel = el('select');
  bsel.style.cssText = 'flex:1;min-width:260px';
  const bnew = el('button', null, 'New Bank…');
  bnew.title = 'A new sound bank under a number of its own: an empty one, or a copy of the one picked. Change or add its sounds in '
    + 'Media > Audio (Add a new sound…), and give it to the kinds you want (the character keeps its own).';
  bline.append(el('span', 'muted', 'Or a character\'s sound bank'), bsel, bnew);
  const blines = el('div');
  blines.style.cssText = 'max-height:260px;overflow:auto;font-size:12px';
  let banks = [];
  async function loadBanks(pickBank) {
    if (!banks.length) { bsel.innerHTML = ''; bsel.append(new Option('reading the banks…', '')); }
    let r;
    try { r = await call('sd_banks', { data }); } catch (err) { blines.textContent = err.message; return; }
    banks = r.banks || [];
    bsel.innerHTML = '';
    bsel.append(new Option('pick a bank…', ''));
    for (const b of banks) {
      const who = b.characters.slice(0, 6).join(', ') + (b.characters.length > 6 ? ' …' : '');
      bsel.append(new Option(b.copy_of != null ? `${b.bank} — ${b.name || 'new bank'} (a copy of ${b.copy_of}: ${who})`
        : b.made ? `${b.bank} — ${b.name || 'new bank'} (empty to start)` : `${b.bank} — ${who}`, String(b.bank)));
    }
    bnew.dataset.free = r.free ?? '';
    const own = (evs.flatMap((ev) => e.voice[ev] || []).find((v) => v.bank != null) || {}).bank;
    const want = pickBank ?? own;
    if (want != null) { bsel.value = String(want); showBank(); }
  }
  async function showBank() {
    blines.innerHTML = '';
    const b = banks.find((x) => String(x.bank) === bsel.value);
    if (!b) return;
    let r;
    try { r = await call('sd_bank_lines', { bank: b.bank, copy_of: b.copy_of }); } catch (err) { blines.textContent = err.message; return; }
    const src = b.made ? b.bank : (b.copy_of ?? b.bank);     // a new bank not made yet: its source's sounds
    // many at once (2026-12-25, the user: "I gave the runners a lot of voice lines, but I'm mainly hearing the same
    // few"): tick lines, then add them all to the picked moment
    const ticks = [];
    const addOne = (ln) => {
      if ((e.voice[target] || []).some((v) => v.bank === b.bank && v.code === ln.code)) return true;
      addLine({ bank: b.bank, code: ln.code, caption: `${ln.label} (bank ${b.bank})` });
      return true;
    };
    const many = el('div');
    many.style.cssText = 'display:flex;gap:6px;align-items:center;padding:3px 0;position:sticky;top:0;background:var(--bg2)';
    const tickAll = el('input'); tickAll.type = 'checkbox';
    const addTicked = el('button', null, 'Add ticked');
    const count = () => { const n = ticks.filter((t) => t.box.checked).length; addTicked.textContent = n ? `Add ${n} ticked to “${VOICE_TITLES[target] || target}”` : 'Add ticked'; };
    tickAll.onchange = () => { ticks.forEach((t) => { t.box.checked = tickAll.checked; }); count(); };
    addTicked.onclick = () => {
      const sel = ticks.filter((t) => t.box.checked);
      if (!sel.length) { toast('Tick the lines to add first.', 'warn'); return; }
      let n = 0;
      for (const t of sel) { if (!addOne(t.ln)) return; n++; }
      ticks.forEach((t) => { t.box.checked = false; }); tickAll.checked = false; count();
      mark(); drawLists();
      toast(`${n} line(s) in “${VOICE_TITLES[target] || target}”: a different one each time, every one before any repeats`, 'good');
    };
    const tl = el('label'); tl.style.cssText = 'display:flex;gap:4px;align-items:center';
    tl.append(tickAll, el('span', 'muted', 'Tick all'));
    many.append(tl, addTicked, el('span', 'muted', '(click a moment\'s title above to pick where they go)'));
    blines.append(many);
    for (const ln of r.lines || []) {
      const line = el('div');
      line.style.cssText = 'display:flex;gap:6px;align-items:center;padding:2px 0;border-bottom:1px solid var(--line);flex-wrap:wrap';
      const box = el('input'); box.type = 'checkbox'; box.onchange = count;
      ticks.push({ box, ln });
      line.append(box, el('span', 'mono', `#${ln.code}`), el('b', null, ln.label), el('span', 'muted', `${ln.takes.length} take(s)`));
      ln.takes.forEach((t, k) => line.append(t.missing ? el('span', 'muted', `(${k + 1}: no file in the game)`) : small(`▶${k + 1}`, () => {
        audio.src = t.stream ? '/api/streams_wav?name=' + encodeURIComponent(t.name + '.stm')
          : `/api/sound_wav?archive=BANKS.DAT&name=snd_${src}.bd&index=${t.wave ?? t.split}`;
        audio.play().catch(() => toast('That take does not play here.', 'warn'));
      }, t.name)));
      line.append(small('Add', () => { if (addOne(ln)) { mark(); drawLists(); } }));
      blines.append(line);
    }
    if (!blines.childNodes.length) blines.textContent = 'no sounds in it';
  }
  bsel.onchange = showBank;
  bnew.onclick = async () => {
    // made at once on both consoles (sndbanks.py, the same as Media > Audio's New bank), under a number no file of
    // either game or of the mod has. (2026-12-24, the user: 'For the "New bank (a copy)" Make it called, New Bank and
    // within it, allow for a brand new bank without copying from another': an empty bank, or a copy as before.)
    const b = banks.find((x) => String(x.bank) === bsel.value);
    const free = Number(bnew.dataset.free);
    if (!free) { toast('No bank number is free.', 'bad'); return; }
    const pick = await new Promise((done) => {
      const wrap = el('div');
      wrap.style.cssText = 'position:fixed;inset:0;z-index:160;background:rgba(0,0,0,.4);display:flex;align-items:center;justify-content:center';
      const pane = el('div');
      pane.style.cssText = 'background:var(--bg2);border:1px solid var(--line);border-radius:6px;padding:12px 14px;display:flex;flex-direction:column;gap:8px;min-width:320px';
      const end = (v) => { wrap.remove(); done(v); };
      const bEmpty = el('button', 'primary', 'An empty bank (no sounds: add yours in Media > Audio)');
      const bCopy = el('button', null, b ? `A copy of bank ${b.bank}` : 'A copy (pick a bank in the list first)');
      const bNo = el('button', null, 'Cancel');
      bCopy.disabled = !b;
      bEmpty.onclick = () => end('empty'); bCopy.onclick = () => end('copy'); bNo.onclick = () => end(null);
      wrap.addEventListener('mousedown', (ev) => { if (ev.target === wrap) end(null); });
      pane.append(el('b', null, `New bank ${free}`), bEmpty, bCopy, bNo);
      wrap.append(pane);
      document.body.append(wrap);
    });
    if (!pick) return;
    const empty = pick === 'empty';
    const name = (prompt(`A name for the new bank ${free}${empty ? ' (empty)' : ` (a copy of bank ${b.bank})`}:`, `${e.name}'s voice`) || '').trim();
    if (!name) return;
    let r;
    try { r = await call('sound_bank_new', empty ? { empty: true, name } : { copy_of: b.bank, name }); } catch (err) { toast(err.message, 'bad'); return; }
    toast(empty ? `Bank ${r.bank} made, empty. Put its sounds in with Media > Audio > Your new banks > Add a new sound…, then Add its codes here.`
      : `Bank ${r.bank} made (a copy of ${b.bank}). Change its sounds in Media > Audio (Your new banks).`, 'good');
    loadBanks(r.bank);
  };
  loadBanks();
  const bar = el('div');
  bar.style.cssText = 'display:flex;justify-content:flex-end';
  const close = el('button', 'primary', 'Done');
  close.onclick = () => { audio.pause(); back.remove(); drawMode(); };
  bar.append(close);
  box.append(h, note, lists, el('div', 'muted', 'Click a list\'s title to add to it.'), sline, hits, bline, blines, bar);
  back.append(box);
  document.body.append(back);
  drawLists();
}

// ---------------------------------------------------------------- open / save
async function openModes() {
  if (data) return;
  $('#gmBody').textContent = 'reading…';
  try {
    const d = await call('sd_modes', {});
    data = d.data; cat = d.catalog; perkModels = d.perk_models || {};
    perkPh = d.perk_placeholders || {}; phList = d.placeholder_list || []; phDefault = d.placeholder_default || {};
    perkIcons = d.perk_icons || { icons: {}, folder: '' };
    cardSounds = d.card_sounds || {};
  } catch (e) { $('#gmBody').textContent = 'The game modes could not be read: ' + e.message; return; }
  at = Math.min(at, data.modes.length - 1);
  if (hiddenMode(at)) at = 0;
  drawList(); drawMode();
}

async function saveModes() {
  const btn = $('#gmSave');
  btn.disabled = true;
  $('#gmState').textContent = 'saving…';
  try {
    // saved only: the Build applies the saved modes (2026-12-21, the user: "it shouldn't automatically try to build")
    const r = await fetch('/api/sd_modes_save', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                                  body: JSON.stringify({ data, apply: false }) });
    const d = await r.json();
    if (!r.ok || d.ok === false) {
      problems = (d.problems || []).map((p) => ({ ...p, warn: false }));
      if (!problems.length) throw new Error(d.error_text || d.error || r.statusText);
      const first = problems.find((p) => p.field && /^m\d+/.test(p.field));
      if (first) at = Number(first.field.match(/^m(\d+)/)[1]);
      $('#gmState').textContent = 'not saved';
      toast(`Not saved: ${problems.length} thing(s) to change (outlined in red)`, 'bad');
      drawList(); drawMode();
      $('#gmBody').scrollTop = 0;   // (what to change is at the top)
      btn.disabled = false;
      return;
    }
    data = d.data; dirty = false;
    problems = (d.note_fields || []).map((p) => ({ ...p, warn: true }));   // what the PS2 can not do (saved all the same)
    $('#gmState').textContent = 'saved · Build puts it in the game';
    toast('Game modes saved. Build applies them to the game.', 'good');
    if (problems.length) toast(`${problems.length} thing(s) the PS2 can not do as set (outlined)`, 'warn');
    drawList(); drawMode();
  } catch (e) { $('#gmState').textContent = 'not saved'; toast(e.message, 'bad'); }
  btn.disabled = false;
}

function addMode() {
  const body = $('#gmBody');
  delete body.dataset.mode;
  body.innerHTML = '';
  $('#gmTitle').textContent = 'A new mode';
  const s = section('A new mode', 'It goes at the end of the Game Modes list. Its rules are those of the mode it is based on: '
    + 'a Survival-based one starts as a copy of the first Survival mode\'s rounds, enemies and store.' + (noZ() ? '' : ' Zombie Horde is Survival with zombies, ready made.'));
  const line = el('div');
  line.style.cssText = 'display:flex;gap:10px;align-items:center;flex-wrap:wrap;font-size:13px';
  const name = txt('My mode', () => {}, 180);
  let base = 'survival';
  const b = pick([...cat.bases, ...(noZ() ? [] : [['zombie', 'Zombie Horde (ready made)']])], base, (v) => {
    base = v;
    if (v === 'zombie' && name.value === 'My mode') name.value = 'Zombie Horde';
  });
  const make = el('button', 'primary', 'Add it');
  make.onclick = () => {
    const nm = name.value.trim();
    if (!nm) return toast('Give it a name', 'bad');
    let id = nm.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '') || 'mode';
    while (data.modes.some((m) => m.id === id)) id += '_2';
    const m = { id, name: nm, base: base === 'zombie' ? 'survival' : base, builtin: false };
    if (base === 'zombie') m.survival = JSON.parse(JSON.stringify(cat.zombie));
    else if (base === 'survival') m.survival = JSON.parse(JSON.stringify(data.modes.find((x) => x.survival)?.survival || {}));
    data.modes.push(m);
    at = data.modes.length - 1;
    mark(); drawList(); drawMode();
  };
  const cancel = small('Cancel', () => drawMode());
  line.append(el('span', 'muted', 'Name'), name, el('span', 'muted', 'Rules of'), b, make, cancel);
  s.append(line);
  body.append(s);
}

// the list's + Survival / + Zombies: a mode of that kind at once, named for it (2026-12-21, the user: Survival is not
// in the game unless it is added)
function quickAdd(kind) {
  if (!data) return;
  const name0 = kind === 'zombie' ? 'Zombies' : 'Survival';
  let name = name0, n = 2;
  while (data.modes.some((m) => m.name === name)) name = `${name0} ${n++}`;
  let id = name.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '');
  while (data.modes.some((m) => m.id === id)) id += '_2';
  const m = { id, name, base: 'survival', builtin: false };
  m.survival = JSON.parse(JSON.stringify(kind === 'zombie' ? cat.zombie : (data.modes.find((x) => x.survival)?.survival || cat.survival)));
  if (kind === 'zombie') m.survival.zombies = true;
  data.modes.push(m);
  at = data.modes.length - 1;
  mark(); drawList(); drawMode();
  toast(`${name} added: Save, then Build to put it in the game`, 'good');
}

async function resetModes() {
  if (!confirm('Put the game modes back to the game\'s own three? Your own modes (Survival, Zombies ...) go.')) return;
  try {
    const d = await call('sd_modes_reset', {});
    data = d.data; at = Math.min(at, data.modes.length - 1); dirty = true; problems = [];
    $('#gmState').textContent = 'reset: Save, then Build';
    drawList(); drawMode();
  } catch (e) { toast(e.message, 'bad'); }
}

// ---------------------------------------------------------------- Showdown Characters
let charsOpen = false;
function openChars() {
  const api = window.rdrShowdownChars;
  if (!api) { $('#sdcHost').textContent = 'The Data Editor is still starting: open this tab again in a moment.'; return; }
  if (!charsOpen) {
    charsOpen = true;
    $('#sdcAdd').onclick = () => api.add();
    $('#sdcNew').onclick = () => api.create();
  }
  api.editor($('#sdcHost'));
}

function wire() {
  $('#gmSave')?.addEventListener('click', saveModes);
  $('#gmAdd')?.addEventListener('click', addMode);
  $('#gmReset')?.addEventListener('click', resetModes);
  $('#gmAddSurv')?.addEventListener('click', () => quickAdd('survival'));
  $('#gmAddZomb')?.addEventListener('click', () => quickAdd('zombie'));
  window.addEventListener('beforeunload', (e) => { if (dirty) { e.preventDefault(); e.returnValue = ''; } });
}
wire();
// "Show in 3D Editor" (2026-12-23, the user): the mode's (first) map in the 3D editor, looking at a perk machine or the
// mystery box; the editor's Zombies panel moves a machine (Zombies > Perk machine)
async function show3d(sv, focus) {
  const map = (sv.maps || [])[0];
  if (!map) { toast('Tick a map this mode is played on first', 'warn'); return; }
  if (dirty) {   // (the editor reads the saved modes)
    await saveModes();
    if (dirty) return;
  }
  if (!window.rdrShowZombies) { toast('The 3D editor is not ready', 'bad'); return; }
  window.rdrShowZombies(`LVLS_M2/${String(map).toUpperCase()}2.DAT`, focus);
}
// the editor moved a machine: the page's copy follows (so a later Save keeps it)
function perkSpotChanged(mode, i, key, spot, turn) {
  const k = data?.modes?.[mode]?.survival?.perks?.[i];
  if (!k) return;
  k.at = { ...(k.at || {}) };
  if (spot) k.at[key] = spot; else delete k.at[key];
  // (its turn too: a Save here put the old one back, 2026-12-25)
  if (turn != null) { k.turn = { ...(k.turn || {}) }; k.turn[key] = turn; }
}

// a machine deleted in the 3D editor (2026-12-23): out of this page's copy too, so a Save here does not put it back
function perkRemoved(mode, i) {
  const list = data?.modes?.[mode]?.survival?.perks;
  if (list && list[i]) { list.splice(i, 1); try { drawMode(); } catch { /* the page not drawn yet */ } }
}

window.rdrShowdown = { zombiesHidden, openModes, openChars, perkSpotChanged, perkRemoved };
