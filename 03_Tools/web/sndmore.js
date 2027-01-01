// Media > Audio > Sound effects (banks): "Add many sounds…" and "Delete sounds…" beside a bank's "Add a new sound…"
// (2026-12-24, the user: "For adding new sounds to a bank, allow for a mass import option. Add the option to delete
// sounds as well."). Server: rdrstudio/sndbanks.py (routes sound_bank_add with an undo group carried from WAV to WAV,
// sound_bank_added, sound_bank_delete).
//   * Add many: pick several WAVs (or a folder of them); each goes in as a new sound with its own new code, named
//     from its file name, on both consoles -- one after another, so the list shows how far it got and what was
//     skipped. They share one undo step: one Ctrl+Z takes them all out.
//   * Delete: in the game's own banks only sounds added in the Studio. The game's own sounds are played by their code
//     from the game's scripts and characters, so one taken out could leave those silent. In a bank made in the
//     Studio (a copy or an empty one) every sound may go: nothing of the game plays that bank (2026-12-25, the user:
//     "Add a rename option for custom banks and remove sounds from banks"). A deleted sound's rows, key and wave go;
//     no other sound's code or key moves, so everything else plays as before.
//   * Rename bank (2026-12-25): a bank made in the Studio given a new name (route sound_bank_rename); the link shows
//     only on those banks. The name is the Studio's own (the bank list's), so there is nothing to build.
// This module adds links next to app.js's "Add a new sound…" (it watches #sndInfo); app.js only gives it
// RDR.refreshSoundBanks, to show a new name in the bank list.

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
  if (d && d.error) throw new Error(d.error);
  return d;
}
const toast = (msg, kind) => (window.RDR && window.RDR.toast ? window.RDR.toast(msg, kind)
  : window.rdrToast ? window.rdrToast(msg, kind) : console.log(msg));
const afterChange = () => {
  try { if (window.RDR && window.RDR.refreshHistory) window.RDR.refreshHistory(); } catch (e) { /* the history panel only */ }
  const row = $('#sndBanks .row.sel');                 // the open bank, read again (its list shows the change)
  if (row) row.click();
};
const kb = (n) => (n / 1024).toFixed(0) + ' KB';

// the open bank's name: the bank list's picked row ("snd_190" beside its name), else the line above its list
// ("… snd_155.bd — 12 sounds …" / "snd_155 on the Xbox — …") -- the row first, since a bank's own name may say "snd_"
function openBank() {
  const sel = [...document.querySelectorAll('#sndBanks .row.sel span')].map((x) => x.textContent.trim())
    .find((x) => /^snd_\d+(\.bd)?$/i.test(x));
  if (sel) return sel.replace(/\.bd$/i, '') + '.bd';
  const t = ($('#sndInfo') && $('#sndInfo').textContent) || '';
  const m = t.match(/(snd_\d+)(\.bd)?\s+(?:—|on the Xbox)/i) || t.match(/(snd_\d+)/i);
  return m ? m[1] + '.bd' : null;
}

function dialog(title, width) {
  const back = el('div');
  back.style.cssText = 'position:fixed;inset:0;z-index:200;background:rgba(0,0,0,.55);display:flex;align-items:center;justify-content:center';
  const box = el('div');
  box.style.cssText = `width:min(${width || 640}px,96vw);max-height:88vh;background:var(--bg2);border:1px solid var(--line);`
    + 'border-radius:6px;padding:14px 16px;display:flex;flex-direction:column;gap:8px';
  const h = el('div', '', title);
  h.style.cssText = 'font:var(--t-head);color:var(--title)';
  box.append(h);
  back.append(box);
  document.body.append(back);
  return { back, box, close: () => back.remove() };
}

const toB64 = async (f) => {
  const buf = new Uint8Array(await f.arrayBuffer());
  let bin = '';
  for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode.apply(null, buf.subarray(i, i + 0x8000));
  return btoa(bin);
};

// ------------------------------------------------------------------ Add many sounds
function addManyDialog(bank) {
  const short = bank.replace(/\.bd$/i, '');
  const d = dialog(`Add many sounds to ${short}`, 680);
  let busy = false, stop = false, files = [];
  d.back.addEventListener('mousedown', (e) => { if (e.target === d.back && !busy) d.close(); });
  const note = el('div', 'muted', 'Pick several WAV files, or a folder of them. Each one goes in as a new sound of this bank with a '
    + 'new code of its own, named from its file name, on both consoles (as Add a new sound… does). Files that are not '
    + '16-bit PCM WAVs are skipped and listed. One Ctrl+Z takes them all out again.');
  note.style.fontSize = '12px';
  const pickF = el('button', null, 'Pick WAV files…');
  const pickD = el('button', null, 'Pick a folder…');
  const inF = el('input'); inF.type = 'file'; inF.multiple = true; inF.accept = '.wav,audio/wav'; inF.style.display = 'none';
  const inD = el('input'); inD.type = 'file'; inD.webkitdirectory = true; inD.multiple = true; inD.style.display = 'none';
  pickF.onclick = () => inF.click();
  pickD.onclick = () => inD.click();
  const rate = el('select');
  rate.append(new Option('PS2 at 22,050 Hz (the PS2’s usual)', '22050'), new Option('PS2 at 11,025 Hz (half the room)', '11025'),
    new Option('PS2 at each WAV’s own rate (up to 48 kHz: big)', '48000'));
  rate.title = 'The PS2 keeps a level’s banks in 2 MB of sound memory: a lower rate takes less. The Xbox gets each WAV at its own rate.';
  const vol = el('input'); vol.type = 'number'; vol.min = '0'; vol.max = '127'; vol.placeholder = 'volume: as the bank’s others';
  vol.style.width = '190px'; vol.title = '0-127 (the list’s Vol), for every sound added';
  const top = el('div'); top.style.cssText = 'display:flex;gap:8px;align-items:center;flex-wrap:wrap';
  top.append(pickF, pickD, rate, vol, inF, inD);
  const list = el('div', 'scroll');
  list.style.cssText = 'min-height:80px;max-height:46vh;overflow:auto;border:1px solid var(--line);border-radius:4px;font-size:12px';
  const status = el('div', 'muted'); status.style.cssText = 'font-size:12px;min-height:18px;white-space:pre-line';
  const rows = new Map();
  const paint = () => {
    list.innerHTML = '';
    rows.clear();
    if (!files.length) { list.append(el('div', 'pad muted', 'No WAVs picked yet.')); return; }
    const t = el('table'); t.style.cssText = 'width:100%;font-size:12px';
    for (const f of files) {
      const tr = el('tr');
      const n = el('td', '', f.webkitRelativePath || f.name);
      const sz = el('td', 'muted', kb(f.size)); sz.style.whiteSpace = 'nowrap';
      const st = el('td', 'muted', f._skip || 'waiting');
      if (f._skip) st.style.color = 'var(--warn, #e0a030)';
      tr.append(n, sz, st); t.append(tr);
      rows.set(f, st);
    }
    list.append(t);
  };
  const take = (fl) => {
    files = [...fl].sort((a, b) => (a.webkitRelativePath || a.name).localeCompare(b.webkitRelativePath || b.name, undefined, { numeric: true }));
    for (const f of files) f._skip = /\.wav$/i.test(f.name) ? '' : 'skipped: not a .wav file';
    const n = files.filter((f) => !f._skip).length;
    status.textContent = `${n} WAV${n === 1 ? '' : 's'} to add` + (files.length > n ? ` (${files.length - n} other file${files.length - n === 1 ? '' : 's'} skipped)` : '') + '.';
    paint();
  };
  inF.onchange = () => take(inF.files || []);
  inD.onchange = () => take(inD.files || []);
  paint();
  const bar = el('div'); bar.style.cssText = 'display:flex;gap:8px;justify-content:flex-end';
  const go = el('button', 'primary', 'Add them');
  const cancel = el('button', null, 'Close');
  cancel.onclick = () => { if (busy) { stop = true; cancel.textContent = 'Stopping…'; } else d.close(); };
  go.onclick = async () => {
    const todo = files.filter((f) => !f._skip && !f._done);
    if (!todo.length) return toast(files.some((f) => f._done) ? 'Those are in already: pick more WAVs.' : 'Pick some WAVs first.', 'warn');
    busy = true; stop = false; go.disabled = true; pickF.disabled = pickD.disabled = true; cancel.textContent = 'Stop';
    let group = null, last = null, i = 0;
    const added = [], skipped = files.filter((f) => f._skip).map((f) => f.name);
    for (const f of todo) {
      i += 1;
      if (stop) { rows.get(f).textContent = 'not added (stopped)'; continue; }
      status.textContent = `Adding ${i} of ${todo.length}: ${f.name}…`;
      rows.get(f).textContent = 'adding…'; rows.get(f).style.color = '';
      let r;
      try {
        r = await call('sound_bank_add', { bank, wav_b64: await toB64(f), name: f.name.replace(/\.wav$/i, ''), code: null,
          vol: vol.value === '' ? null : +vol.value, ps2_rate: +rate.value, group });
      } catch (e) { r = { ok: false, error_text: e.message }; }
      if (r.ok) {
        group = r.group || group; last = r; f._done = true;
        added.push(r);
        rows.get(f).textContent = `added: ${r.name}, code ${r.code}, key ${r.key} (${r.platforms.join(' + ')})`
          + ((r.notes || []).length ? ' — ' + r.notes.join('; ') : '');
        rows.get(f).style.color = 'var(--good, #6c6)';
      } else {
        skipped.push(f.name);
        rows.get(f).textContent = 'skipped: ' + (r.error_text || 'it could not go in');
        rows.get(f).style.color = 'var(--bad, #e66)';
      }
    }
    busy = false; go.disabled = false; pickF.disabled = pickD.disabled = false; cancel.textContent = 'Close';
    const lines = [`${added.length} added` + (skipped.length ? `, ${skipped.length} skipped` : '') + (stop ? ' (stopped)' : '') + '.'];
    if (added.length) lines.push(`Codes ${added[0].code} to ${added[added.length - 1].code}. A Build / Sync puts them in the game. One Ctrl+Z takes them all out.`);
    if (last && last.ps2) {
      lines.push(`PS2 bank now ${kb(last.ps2.bytes)}` + (last.ps2.over > 0
        ? ` — ⚠ ${kb(last.ps2.over)} more than the PS2’s sound memory has room for in ${last.ps2.tight || 'its fullest level'}: that level may hang on its load screen (fewer, shorter or lower-rate sounds help).`
        : '.'));
      if (last.ps2.over > 0) status.style.color = 'var(--warn, #e0a030)';
    }
    if (last && last.xbox) lines.push(`Xbox bank now ${kb(last.xbox.xbd_bytes)}.`);
    status.textContent = lines.join('\n');
    if (added.length) {
      toast(`${short}: ${added.length} sound${added.length === 1 ? '' : 's'} added` + (skipped.length ? `, ${skipped.length} skipped` : '') + '. Ctrl+Z undoes them.', 'good');
      afterChange();
    }
  };
  bar.append(go, cancel);
  d.box.append(note, top, list, status, bar);
}

// ------------------------------------------------------------------ Delete sounds
async function deleteDialog(bank) {
  const short = bank.replace(/\.bd$/i, '');
  let r;
  try { r = await call('sound_bank_added', { bank }); } catch (e) { return toast(e.message, 'bad'); }
  if (!r.ok) return toast(r.error_text || 'The bank’s list could not be read.', 'bad');
  const d = dialog(`Delete sounds from ${short}`, 620);
  d.back.addEventListener('mousedown', (e) => { if (e.target === d.back) d.close(); });
  // (2026-12-25) a bank made in the Studio: every sound may go; the game's own banks: only the ones added here
  const note = el('div', 'muted', r.made
    ? 'This is a bank you made in the Studio, so every one of its sounds can be deleted — the ones it was copied with too: '
      + 'nothing of the game plays this bank, only what your mod points at it (a character’s CreatureSoundSet, Survival voice '
      + 'lines: you are warned when a voice line plays a sound you delete). A deleted sound is taken out of both consoles’ '
      + 'banks; every other sound keeps its code and plays as before. Ctrl+Z puts them back.'
    : 'Only sounds you added in the Studio can be deleted. The game’s own sounds are played by their code from '
      + 'the game’s scripts and characters, so deleting one could leave those silent — to quiet one of those, use “replace” '
      + 'with a silent WAV instead. A deleted sound is taken out of both consoles’ banks; every other sound keeps its code '
      + 'and plays as before. Ctrl+Z puts them back. (In a bank you made in the Studio every sound can be deleted.)');
  note.style.fontSize = '12px';
  d.box.append(note);
  const bar = el('div'); bar.style.cssText = 'display:flex;gap:8px;justify-content:flex-end';
  const cancel = el('button', null, 'Cancel'); cancel.onclick = d.close;
  if (!r.sounds.length) {
    d.box.append(el('div', 'pad muted', r.made
      ? 'This bank has no sounds of its own in its list (streamed sounds are not in the bank), so there is nothing here to delete.'
      : 'This bank has no sounds added in the Studio, so there is nothing here to delete.'));
    cancel.textContent = 'Close';
    bar.append(cancel); d.box.append(bar);
    return;
  }
  const all = el('label'); all.style.cssText = 'display:flex;gap:6px;align-items:center;font-size:12px';
  const allBox = el('input'); allBox.type = 'checkbox';
  all.append(allBox, el('span', null, 'Tick them all'));
  const list = el('div', 'scroll');
  list.style.cssText = 'max-height:46vh;overflow:auto;border:1px solid var(--line);border-radius:4px;font-size:12px';
  const ticks = [];
  for (const s of r.sounds) {
    const row = el('label'); row.style.cssText = 'display:flex;gap:8px;align-items:center;padding:3px 6px;cursor:pointer';
    const cb = el('input'); cb.type = 'checkbox'; cb._s = s;
    const nm = el('b', null, s.name); nm.style.flex = '1';
    const codes = (s.codes && s.codes.length > 1) ? `codes ${s.codes.join(', ')}` : `code ${s.code}`;
    // ▶ to hear it before deleting (2026-12-25, the user: "add a preview sound button for when you're in the delete
    // sounds menu"): the Xbox copy when the bank has one (the mod's bank), else the PS2 wave
    const play = el('button', null, '▶'); play.title = 'Hear this sound';
    play.style.cssText = 'font-size:11px;padding:1px 7px';
    play.onclick = (e) => {
      e.preventDefault(); e.stopPropagation();
      const p = document.getElementById('sndPlayer') || (() => { const a = document.createElement('audio'); a.id = 'sndPlayer'; document.body.append(a); return a; })();
      if (!s.platforms.includes('XBOX') && s.wave == null) return toast('This sound’s wave could not be found to play.', 'warn');
      p.src = s.platforms.includes('XBOX')
        ? `/api/xsound_wav?mod=1&name=${encodeURIComponent(bank)}&keys=${s.key}&v=0&t=${Date.now()}`
        : `/api/sound_wav?name=${encodeURIComponent(bank)}&index=${s.wave}&t=${Date.now()}`;
      p.play().catch((er) => toast('Could not play it: ' + er.message, 'bad'));
    };
    row.append(cb, play, nm, el('span', 'muted', `${codes} · key ${s.key} · ${s.platforms.join(' + ')}`
      + (r.made && s.added ? ' · added in the Studio' : '')));
    list.append(row); ticks.push(cb);
  }
  const info = el('div', 'muted'); info.style.cssText = 'font-size:12px;min-height:18px;white-space:pre-line';
  const go = el('button', 'primary', 'Delete ticked');
  const picked = () => ticks.filter((c) => c.checked).map((c) => c._s);
  const count = () => { const n = picked().length; go.textContent = n ? `Delete ${n} ticked` : 'Delete ticked'; allBox.checked = n === ticks.length; };
  ticks.forEach((c) => { c.onchange = count; });
  allBox.onchange = () => { ticks.forEach((c) => { c.checked = allBox.checked; }); count(); };
  go.onclick = async () => {
    const sel = picked();
    if (!sel.length) return toast('Tick the sounds to delete first.', 'warn');
    const body = { bank, keys: sel.map((s) => s.key) };
    go.disabled = true;
    let dry;
    try { dry = await call('sound_bank_delete', { ...body, dry: true }); } catch (e) { dry = { ok: false, error_text: e.message }; }
    if (!dry.ok) { go.disabled = false; info.textContent = dry.error_text || 'They cannot be deleted.'; info.style.color = 'var(--bad, #e66)'; return; }
    const msg = [`Delete ${sel.length === 1 ? sel[0].name : sel.length + ' sounds'} from ${short}?`, ''];
    if (dry.ps2) msg.push(`PS2 bank: ${kb(dry.ps2.bytes_before)} → ${kb(dry.ps2.bytes)}`);
    if (dry.xbox) msg.push(`Xbox bank: ${kb(dry.xbox.xbd_before)} → ${kb(dry.xbox.xbd_bytes)}`);
    if ((dry.codes_gone || []).length) msg.push(`Code${dry.codes_gone.length === 1 ? '' : 's'} ${dry.codes_gone.join(', ')} will play nothing after this.`);
    for (const n of dry.notes || []) msg.push('', n);
    msg.push('', 'Ctrl+Z puts them back.');
    if (!confirm(msg.join('\n'))) { go.disabled = false; return; }
    let res;
    try { res = await call('sound_bank_delete', body); } catch (e) { res = { ok: false, error_text: e.message }; }
    go.disabled = false;
    if (!res.ok) { info.textContent = res.error_text || 'They could not be deleted.'; info.style.color = 'var(--bad, #e66)'; return; }
    d.close();
    const what = res.removed.length <= 3 ? res.removed.map((x) => x.name).join(', ') : `${res.removed.length} sounds`;
    toast(`${short}: ${what} deleted` + ((res.notes || []).length ? ' (' + res.notes.join('; ') + ')' : '')
      + '. A Build / Sync puts it in the game. Ctrl+Z undoes it.', (res.notes || []).length ? 'warn' : 'good');
    afterChange();
  };
  bar.append(go, cancel);
  d.box.append(all, list, info, bar);
}

// ------------------------------------------------------------------ Rename bank (a bank made in the Studio)
// (2026-12-25, the user: "Add a rename option for custom banks")
async function renameBank(bank, current) {
  const short = bank.replace(/\.bd$/i, '');
  const name = prompt(`A new name for ${short} (yours only: the bank list shows it, the game never sees it):`, current || '');
  if (name == null) return;
  if (!name.trim()) return toast('Type a name for the bank.', 'warn');
  if (name.trim() === (current || '').trim()) return;
  let r;
  try { r = await call('sound_bank_rename', { bank, name: name.trim() }); } catch (e) { r = { ok: false, error_text: e.message }; }
  if (!r.ok) return toast(r.error_text || 'The bank could not be renamed.', 'bad');
  toast(`${short} is now “${r.name}”.`, 'good');
  if (window.RDR && window.RDR.refreshSoundBanks) {
    try { await window.RDR.refreshSoundBanks(); return; } catch (e) { console.error('[sndmore] refreshSoundBanks', e); }
  }
  afterChange();
}

// the open bank, when it is one made in the Studio: a "Rename bank…" link after the others
async function addRenameLink(info, after) {
  const bank = openBank();
  if (!bank) return;
  let r;
  try { r = await call('sound_banks_made', {}); } catch (e) { return; }
  const num = parseInt(bank.replace(/\D/g, ''), 10);
  const m = ((r && r.made) || []).find((x) => +x.bank === num);
  // the bank still open, and no link yet (the info line may have been redrawn while asking)
  if (!m || openBank() !== bank || !info.contains(after) || info.querySelector('.sndRenameLink')) return;
  const a = el('a', 'nm sndMoreLink sndRenameLink', 'Rename bank…');
  a.style.cssText = 'font-size:11px;cursor:pointer;margin-left:10px';
  a.title = `Give this bank you made in the Studio a new name (now “${m.name || 'New bank'}”). It is the Studio’s name for it only: nothing to build.`;
  a.onclick = () => renameBank(bank, m.name);
  after.after(a);
}

// ------------------------------------------------------------------ the links, beside "Add a new sound…"
function decorate() {
  const info = $('#sndInfo');
  if (!info || info.querySelector('.sndMoreLink')) return;
  const add = [...info.querySelectorAll('a')].find((a) => a.textContent === 'Add a new sound…');
  if (!add) return;
  const mk = (text, tip, fn) => {
    const a = el('a', 'nm sndMoreLink', text);
    a.style.cssText = 'font-size:11px;cursor:pointer;margin-left:10px';
    a.title = tip;
    a.onclick = () => { const b = openBank(); if (b) fn(b); else toast('Open a bank first.', 'warn'); };
    return a;
  };
  const del = mk('Delete sounds…', 'Take sounds out of this bank. In a bank you made in the Studio any of its sounds; in the game’s own '
    + 'banks only the sounds you added (the game’s own stay). Ctrl+Z undoes it.', deleteDialog);
  add.after(mk('Add many sounds…', 'Several WAVs (or a folder of them) as new sounds of this bank, one code each, on both consoles. One Ctrl+Z undoes them all.', addManyDialog),
            del);
  addRenameLink(info, del);
}

function watch() {
  const info = $('#sndInfo');
  if (!info) return setTimeout(watch, 1000);
  new MutationObserver(decorate).observe(info, { childList: true, subtree: true, characterData: true });
  decorate();
}
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', watch); else watch();
