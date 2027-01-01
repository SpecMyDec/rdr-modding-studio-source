// online.js -- the Online tab (2027-01-01, the user: "add an Online tab with a tick box to "Add Online to build" That way the
// .rdrmod file can be a single import option to install Online with the mods"). rdrstudio/onlineadd.py does the work: with the
// tick, an Xbox Build makes the Online folder's map packs again and Export Mod puts RDR Online into the .rdrmod; the one who
// imports that gets it in an "RDR Online" folder beside their recomp.
import { onPanel } from './transfer.js';

const $ = (s) => document.querySelector(s);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const toast = (msg, kind) => { if (window.rdrToast) window.rdrToast(msg, kind); };
let data = null;

async function call(route, body) {
  const r = await fetch('/api/' + route, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
  const j = await r.json();
  if (j && (j.ok === false || j.error)) throw new Error(j.error_text || j.error || 'refused');
  return j;
}

async function set(change) {
  try { data = await call('de_x_xbox_online_set', { on: data.on, folder: data.folder, ...change }); }
  catch (e) { toast(e.message, 'bad'); await refresh(); return false; }
  render();
  return true;
}

function card(host, title) {
  const c = el('div');
  c.style.cssText = 'border:1px solid var(--line);border-radius:6px;padding:12px 14px;margin:0 0 14px;display:flex;flex-direction:column;gap:8px';
  c.append(el('b', null, title));
  host.append(c);
  return c;
}

function packLines(host, packs) {
  for (const p of packs) {
    const empty = !p.version || p.version === '0';
    host.append(el('div', 'muted', `${p.name}: ${p.maps.join(', ') || 'no map'} · `
      + (empty ? 'empty, Build (Xbox) fills it' : `version ${p.version}, made ${p.made}`)
      + (p.studio ? ` · from your game mode ${p.studio}` : ' · not made by the Studio, kept as it is')));
  }
}

function makeCard(host) {
  const c = card(host, 'In your mod');
  const tick = el('label'); tick.style.cssText = 'display:flex;gap:8px;align-items:center;cursor:pointer';
  const box = el('input'); box.type = 'checkbox'; box.id = 'onAdd'; box.checked = !!data.on;
  const api = (window.pywebview && window.pywebview.api) || null, picker = !!(api && api.pick_any_folder);
  const choose = async (more) => {
    const d = await api.pick_any_folder(data.folder || '');
    if (d) await set({ folder: d, ...more }); else render();
  };
  box.onchange = () => (box.checked && !data.folder && picker ? choose({ on: true }) : set({ on: box.checked }));
  tick.append(box, el('span', null, 'Add Online to build'));
  c.append(tick, el('div', 'muted', 'Build (Xbox) also updates the map packs in your RDR Online folder, and Export Mod puts RDR Online into the .rdrmod. '
    + 'Whoever imports that file gets your mod and RDR Online in one go. Your game files, online name, password, addresses and server list are never in it.'));
  const row = el('div'); row.style.cssText = 'display:flex;gap:8px;align-items:center;flex-wrap:wrap';
  const inp = el('input'); inp.id = 'onFolder'; inp.value = data.folder || ''; inp.placeholder = 'the folder with RDR Online\'s RDR.exe'; inp.style.cssText = 'flex:1;min-width:280px';
  inp.onchange = () => set({ folder: inp.value });
  const pick = el('button', 'ghost', 'Browse…');
  pick.disabled = !picker;
  if (pick.disabled) pick.title = 'Type the folder (the desktop app has a picker here)';
  pick.onclick = () => choose({});
  row.append(el('span', 'muted', 'RDR Online folder'), inp, pick);
  c.append(row);
  if (data.problem) { const p = el('div', null, data.problem); p.style.color = 'var(--bad, #d66)'; c.append(p); }
  if (!data.folder || data.problem) return;
  c.append(el('div', null, data.packs.length ? 'Map packs' : 'No map pack yet: pick a game mode to make one from.'));
  packLines(c, data.packs);
  const free = data.modes.filter((m) => !data.packs.some((p) => p.studio.toLowerCase() === m.name.toLowerCase()));
  if (free.length) {
    const r2 = el('div'); r2.style.cssText = 'display:flex;gap:8px;align-items:center;flex-wrap:wrap';
    const sel = el('select');
    for (const m of free) { const o = el('option', null, `${m.name} (${m.maps.length} map${m.maps.length === 1 ? '' : 's'})`); o.value = m.name; sel.append(o); }
    const add = el('button', null, 'New map pack');
    add.onclick = async () => {
      try { data = await call('de_x_xbox_online_pack', { mode: sel.value }); toast('Pack added. Build (Xbox) puts the maps in it.', 'good'); render(); }
      catch (e) { toast(e.message, 'bad'); }
    };
    r2.append(el('span', 'muted', 'From a game mode'), sel, add);
    c.append(r2);
  }
  if (data.on && window.rdrExportMod) {
    const ex = el('button', 'primary', 'Export Mod with Online…'); ex.id = 'onExport'; ex.style.alignSelf = 'flex-start';
    ex.title = 'The same as Data Editor > Export Mod: one .rdrmod with your mod and RDR Online in it';
    ex.onclick = () => window.rdrExportMod();
    c.append(ex);
  }
}

function getCard(host) {
  const c = card(host, 'On this PC');
  if (data.installed) {
    c.append(el('div', null, 'RDR Online is installed in ' + data.target));
    packLines(c, data.installed_packs);
  } else if (!data.waiting) {
    c.append(el('div', 'muted', 'Nothing installed. Import mod (at the top) with a .rdrmod that has RDR Online in it sets it up in an "RDR Online" '
      + 'folder beside your RDR.exe. The game you have stays as it is.'));
  }
  if (data.waiting) {
    c.append(el('div', null, (data.installed ? 'Your imported mod brings RDR Online too:' : 'Your imported mod brings RDR Online. It is not installed yet:')));
    packLines(c, data.waiting);
    const b = el('button', 'primary', data.installed ? 'Install it again' : 'Install RDR Online'); b.style.alignSelf = 'flex-start'; b.id = 'onInstall';
    b.onclick = () => install();
    c.append(b);
  }
  if (data.installed) {
    const r = el('div'); r.style.cssText = 'display:flex;gap:8px';
    const play = el('button', null, 'Play Online');
    play.onclick = async () => { try { await call('de_x_xbox_online_play', {}); toast('RDR Online is starting. The first start builds the game code: a few minutes, once.', 'good'); } catch (e) { toast(e.message, 'bad'); } };
    r.append(play);
    c.append(r);
  }
}

async function install() {
  if (!window.rdrDEStartJob) { toast('The Data Editor is not ready yet', 'bad'); return false; }
  const ok = await window.rdrDEStartJob('de_x_xbox_online_install', {}, 'Install RDR Online');
  if (ok) toast('RDR Online is installed. Online > Play Online starts it.', 'good');
  if ($('#onBody') && $('#onBody').offsetParent) refresh();
  return ok;
}

function render() {
  const host = $('#onBody');
  if (!host || !data) return;
  host.innerHTML = '';
  host.append(Object.assign(el('div', 'muted', 'RDR Online is the multiplayer version of the Xbox PC recomp. There is none for the PS2.'), { style: 'margin:0 0 12px' }));
  makeCard(host);
  getCard(host);
}

async function refresh() {
  try { data = await call('de_x_xbox_online', {}); render(); }
  catch (e) { const host = $('#onBody'); if (host) host.textContent = 'Online: ' + e.message; }
}

// Export Mod asks first: with the tick, the packs have to be from a build of what the project has now
window.rdrOnlineState = () => call('de_x_xbox_online', {});
window.rdrOnlineInstall = install;
onPanel((panel) => { if (panel === 'online') refresh(); });
