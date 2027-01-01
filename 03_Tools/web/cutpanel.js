// Level > Cutscenes, the right side: who and what is in the cutscene (swap, add, animations, take out), the camera's ways
// (path, speed, what it looks at, shake, glide) and cutscenes of your own. cutscenes.js owns the view and what is kept;
// these only draw controls and hand it the changes. Server: cutcast.py, cutcam.py.

const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
};
const deg = (r) => (r * 180) / Math.PI, rad = (d) => (d * Math.PI) / 180;
const round = (x, n = 100) => Math.round(x * n) / n;

let choices = null;
// a new animation added (Animations tab): the lists are read again (2026-12-18)
window.addEventListener('rdr-clips-changed', () => { choices = null; });
export async function getChoices() {
  if (!choices) {
    choices = (async () => {
      const d = await (await fetch('/api/cut_choices')).json();
      for (const [id, list] of [['cutClips', d.clips], ['cutThingsList', d.things], ['cutSounds', d.sounds]]) {
        document.getElementById(id)?.remove();
        const dl = el('datalist');
        dl.id = id;
        dl.append(...list.map((v) => Object.assign(el('option'), { value: v })));
        document.body.append(dl);
      }
      return d;
    })();
    choices.catch(() => { choices = null; });
  }
  return choices;
}

const label = (text, input, title) => {
  const l = el('label');
  l.style.cssText = 'display:flex;justify-content:space-between;align-items:center;gap:8px;margin:3px 0';
  l.append(el('span', null, text), input);
  if (title) l.title = title;
  return l;
};
const number = (v, step, width = 64) => Object.assign(el('input'), { type: 'number', value: v, step, style: `width:${width}px` });
const tick = (on, text, fn) => {
  const l = el('label'), c = Object.assign(el('input'), { type: 'checkbox', checked: !!on });
  l.style.cssText = 'display:flex;gap:5px;align-items:center;margin:3px 0';
  c.onchange = () => fn(c.checked);
  l.append(c, el('span', null, text));
  return l;
};
const pick = (options, value, fn) => {
  const s = el('select');
  s.style.cssText = 'flex:1;min-width:0;max-width:100%';
  for (const [v, t, group] of options) {
    const o = Object.assign(el('option', null, t), { value: v });
    if (group) {
      let g = [...s.children].find((x) => x.label === group);
      if (!g) { g = el('optgroup'); g.label = group; s.append(g); }
      g.append(o);
    } else s.append(o);
  }
  s.value = value ?? '';
  s.onchange = () => fn(s.value);
  return s;
};
const people = (c) => [...c.characters].sort((a, b) => (a.name || 'zz').localeCompare(b.name || 'zz') || a.code.localeCompare(b.code))
  .map((x) => [x.code, x.name ? `${x.name} (${x.code})` : x.code]);

function freeName(d, stem) {                               // a track of its own for something new: dgo90, dgo91 ...
  for (let i = 90; ; i++) if (!d.tracks.some((t) => t.name === stem + i) && !(d.removed || []).includes(stem + i)) return stem + i;
}

// ---------------------------------------------------------------- the one picked
// ctx: { v, d, box, row, btn, store, choose, frame(), spot() -> {at, turn}, say(text) }
export async function castPanel(ctx) {
  const { v, d, box, row, btn, store, say } = ctx;
  const host = el('div');
  box.append(host);
  const c = await getChoices();
  if (!host.isConnected) return;
  const t = d.tracks.find((x) => x.name === v.pick), mine = (d.added || []).find((x) => x.track === v.pick);
  const added = (fn) => { const a = structuredClone(d.added || []); fn(a.find((x) => x.track === v.pick), a); return store({ added: a }); };

  if (t && t.kind === 'character' && t.floats) {
    host.append(label('Played by', pick([...(mine ? [] : [['', 'As in the game']]), ...people(c)], mine ? mine.code : (d.cast || {})[t.name] || '', (code) => {
      if (mine) return added((e) => { e.code = code; e.name = c.characters.find((x) => x.code === code)?.name || code; });
      const cast = { ...(d.cast || {}) };
      if (code) cast[t.name] = code; else delete cast[t.name];
      return store({ cast });
    }), 'Another character in the same moves: their bones are matched by name'));
    if (mine) clipList(ctx, host, mine, added);
    else {
      const other = btn('Other animations', () => {
        const s = ctx.spot(t.name), name = freeName(d, t.code);
        store({ removed: [...(d.removed || []), t.name],
                added: [...(d.added || []), { track: name, kind: 'character', code: t.code, name: t.actor || t.name, at: s.at, turn: s.turn, clips: [] }] })
          .then(() => ctx.choose(name));
      }, 'Takes their own motion away and lets you give them the game\'s animations, from where they stand now');
      const line = el('div');
      line.style.cssText = 'display:flex;gap:6px;margin:5px 0';
      line.append(other);
      host.append(line);
    }
  }
  if (t && t.kind === 'prop') {
    const known = new Map();
    for (const w of c.weapons) known.has(w.model) ? known.get(w.model).push(w.name) : known.set(w.model, [w.name]);
    const now = mine ? mine.model : (d.models || {})[t.name] || t.actor;
    const set = (model) => {
      if (!model) return null;
      if (mine) return added((e) => { e.model = model; });
      const models = { ...(d.models || {}), [t.name]: model };
      return store({ models });
    };
    // one list: the weapons, then every other model of the game (the user: "Model should just show everything")
    const list = [...known].map(([m, n]) => [m, `${n.slice(0, 3).join(', ')}${n.length > 3 ? ' …' : ''}`, 'Weapons']);
    for (const m of c.things || []) if (!known.has(m)) list.push([m, m, 'Things']);
    if (now && !list.some(([m]) => m === now)) list.unshift([now, now]);
    host.append(label('Model', pick(list, now, set), 'What is drawn there: a weapon or any model of the game'));
    if (mine) {
      const who = [['', 'Stands where it is put'], ...d.tracks.filter((x) => x.kind === 'character' && x.floats).map((x) => [x.name, `In ${x.actor || x.name}'s hand`])];
      host.append(label('Where', pick(who, mine.hold?.who || '', (w) => added((e) => {
        if (w) e.hold = { ...(e.hold || {}), who: w }; else { const s = ctx.spot(v.pick); delete e.hold; e.at = s.at; }
      }))));
      if (mine.hold?.who) host.append(label('Hand', pick([['right', 'Right'], ['left', 'Left']], mine.hold.hand || 'right', (h) => added((e) => { e.hold.hand = h; }))));
    }
  }
  if (t && t.name !== 'camera' && t.kind !== 'facial' && t.kind !== 'zone') {
    const out = btn('Take out of the cutscene', () => store(mine
      ? { added: d.added.filter((x) => x !== mine && x.hold?.who !== mine.track) } : { removed: [...(d.removed || []), t.name] }).then(() => ctx.choose(null)));
    const line = el('div');
    line.style.cssText = 'display:flex;gap:6px;margin:5px 0';
    line.append(out);
    host.append(line);
  }

  host.append(el('h3', null, 'Add'));
  const adds = el('div');
  adds.style.cssText = 'display:flex;gap:6px;margin:5px 0';
  const put = (e) => store({ added: [...(d.added || []), e] }).then(() => ctx.choose(e.track));
  adds.append(
    btn('Character', () => { const s = ctx.spot(); put({ track: freeName(d, 'srd'), kind: 'character', code: 'srd', name: 'Red', at: s.at, turn: s.turn, clips: [] }); },
      'Where you look; pick who and what they do after'),
    btn('Weapon', () => {
      const who = t?.kind === 'character' && t.floats ? t.name : null, s = ctx.spot();
      put({ track: freeName(d, 'gun'), kind: 'prop', model: 'ptl_lod_01', ...(who ? { hold: { who } } : { at: [s.at[0], s.at[1] + 1, s.at[2]], turn: 0 }) });
    }, 'In the hand of the one picked, or where you look'),
    btn('Thing', () => { const s = ctx.spot(); put({ track: freeName(d, 'thing'), kind: 'prop', model: 'coach_lod_01', at: s.at, turn: s.turn }); }, 'Any model of the game, where you look'));
  host.append(adds);
  for (const n of d.removed || []) {
    const l = el('div'), b = el('button', 'ghost', 'Put back');
    l.style.cssText = 'display:flex;justify-content:space-between;font-size:12px;margin:2px 0;align-items:center';
    b.onclick = () => store({ removed: d.removed.filter((x) => x !== n) });
    l.append(el('span', 'muted', `${n} taken out`), b);
    host.append(l);
  }
  for (const x of d.left || []) host.append(el('div', 'warn', x));
  void row;
}

function clipList(ctx, host, mine, added) {
  const { btn, say } = ctx;
  host.append(el('div', 'muted', mine.clips?.length ? 'Animations, one after the other:' : 'No animation yet: they stand still.'));
  (mine.clips || []).forEach((k, i) => {
    const b = el('div');
    b.style.cssText = 'border:1px solid var(--line,#2a333c);border-radius:6px;padding:5px 7px;margin:4px 0;font-size:12px';
    const name = Object.assign(el('input'), { value: k.clip, style: 'flex:1;min-width:0' });
    name.setAttribute('list', 'cutClips');
    const x = el('button', 'ghost', '×');
    x.title = 'Take this animation out';
    x.onclick = () => added((e) => { e.clips.splice(i, 1); });
    name.onchange = async () => {
      if ((await getChoices()).clips.includes(name.value)) added((e) => { e.clips[i].clip = name.value; }); else say(`The game has no animation named ${name.value}.`);
    };
    const top = el('div');
    top.style.cssText = 'display:flex;gap:6px';
    top.append(name, x);
    const from = number(round((k.from || 0) / 30), 0.1), speed = number(k.speed || 1, 0.1), blend = number(round((k.blend ?? 6) / 30), 0.05);
    from.disabled = i === 0;
    from.onchange = () => added((e) => { e.clips[i].from = Math.max(0, Math.round(+from.value * 30)); });
    speed.onchange = () => added((e) => { e.clips[i].speed = Math.min(5, Math.max(0.1, +speed.value || 1)); });
    blend.onchange = () => added((e) => { e.clips[i].blend = Math.max(0, Math.round(+blend.value * 30)); });
    b.append(top, label('Starts at (s)', from), label('Speed', speed, '1 is as the game plays it'));
    if (i) b.append(label('Eases in over (s)', blend));
    b.append(tick(k.loop !== false, 'Again and again until the next', (on) => added((e) => { e.clips[i].loop = on; })),
             tick(k.travel !== false, 'Moves along (a walk walks)', (on) => added((e) => { e.clips[i].travel = on; })));
    host.append(b);
  });
  const name = Object.assign(el('input'), { placeholder: 'type to search: walk, aim, death…', style: 'flex:1;min-width:0' });
  name.setAttribute('list', 'cutClips');
  const add = btn('Add', async () => {
    if (!(await getChoices()).clips.includes(name.value)) return say('Pick an animation from the list that opens as you type.');
    const clips = mine.clips || [];
    return added((e) => { e.clips = [...clips, { clip: name.value, from: clips.length ? ctx.frame() : 0 }]; });
  }, 'Starts at the picture you are on (the first one at the beginning)');
  add.style.flex = '0';
  name.onchange = () => { if (name.value) add.click(); };
  const l = el('div');
  l.style.cssText = 'display:flex;gap:6px;margin:5px 0';
  l.append(name, add);
  host.append(l);
}

// ---------------------------------------------------------------- the camera
// ctx also: { lens(), setLens(deg), here() -> the seven values of the view, goTo(values), shot: {from, to, n}, pickPoint(i) }
export function cameraPanel(ctx) {
  const { v, d, box, row, btn, store } = ctx, { from, to, n } = ctx.shot;
  const moves = () => structuredClone(d.moves);
  const mine = (m) => m.track === 'camera' && m.from === from && !m.glide && (m.path || m.look || m.follow || m.shake);
  const way = d.moves.find(mine);
  const change = (fn) => {                                 // the shot's one camera entry, made when it is first needed
    const all = moves();
    let m = all.find(mine);
    if (!m) all.push(m = { track: 'camera', from, to });
    fn(m);
    m.to = to;
    return store({ moves: all.filter((x) => x !== m || m.path?.length || m.look || m.follow || m.shake) });
  };
  box.append(el('h3', null, `Camera in shot ${n + 1}`));
  const lens = Object.assign(el('input'), { type: 'range', min: 12, max: 110, step: 1, value: ctx.lens(), style: 'flex:1' });
  const say = el('span', 'muted', `${lens.value}°`);
  lens.oninput = () => { say.textContent = `${lens.value}°`; ctx.setLens(+lens.value); };
  const lr = row(el('span', null, 'Lens'), lens, say);
  lr.title = 'How wide your own view is: a point takes it along (small: a long lens, close up)';
  row(btn('Add a point', () => change((m) => {
    m.path = [...(m.path || []).filter((p) => p[0] !== ctx.frame()), [ctx.frame(), ctx.here()]].sort((p, q) => p[0] - q[0]);
  }), 'The camera passes here, with this view and lens, at the picture you are on. Two or more make its way'),
  btn('Stand still here', () => change((m) => { m.path = [[from, ctx.here()]]; }), 'For the whole shot the camera is where you are now'));
  // the scene's own camera as points to change: where its way bends most, until the points follow it within 10 cm
  // (the user, 2026-12-17: "edit the camera on its splines, edit the splines and the way the camera moves")
  const cam = v.layer?.cam, camAt = (k) => { const o = k * d.stride + cam.offset; return Array.from(v.data.slice(o, o + 7)); };
  const turnGap = (a, b) => Math.abs(((a - b + Math.PI * 3) % (Math.PI * 2)) - Math.PI);
  const keyFrames = () => {
    const last = Math.min(to, v.frames - 1), keys = [from, last];
    for (let n = 0; n < 24; n++) {
      let worst = 0, at = -1;
      for (let s = 0; s + 1 < keys.length; s++) {
        const a = keys[s], b = keys[s + 1], p0 = camAt(a), p1 = camAt(b);
        for (let k = a + 1; k < b; k++) {
          const p = camAt(k), u = (k - a) / (b - a);
          let e = 0;
          for (let j = 0; j < 3; j++) e = Math.max(e, Math.abs(p[j] - (p0[j] + (p1[j] - p0[j]) * u)));
          for (let j = 3; j < 6; j++) e = Math.max(e, 2 * turnGap(p[j], p0[j] + (p1[j] - p0[j]) * u));
          if (e > worst) { worst = e; at = k; }
        }
      }
      if (worst < 0.1 || at < 0) break;
      keys.push(at);
      keys.sort((x, y) => x - y);
    }
    return keys;
  };
  if (cam) row(btn('Points from the scene\'s camera', () => change((m) => {
    m.path = keyFrames().map((k) => [k, camAt(k)]);
    if (!m.curve) m.curve = 'smooth';
  }), 'The shot\'s own camera made into points along its way: drag them in the view, change their times, add or take away'),
  btn('A point on the way here', () => change((m) => {
    m.path = [...(m.path || []).filter((p) => p[0] !== ctx.frame()), [ctx.frame(), camAt(ctx.frame())]].sort((p, q) => p[0] - q[0]);
  }), 'A point where the scene\'s camera is at this picture (not your view): then drag it'));

  if (way?.path) {
    way.path.forEach((p, i) => {
      const r = el('div'), time = number(round(p[0] / 30), 0.1, 58), fov = number(Math.round(deg(p[1][6])), 1, 48), x = el('button', 'ghost', '×');
      r.style.cssText = `display:flex;gap:5px;align-items:center;font-size:12px;margin:2px 0;padding:2px 4px;border-radius:5px;${v.pick === 'point:' + i ? 'background:rgba(255,207,107,.16)' : ''}`;
      const go = el('button', 'ghost', String(i + 1)), take = el('button', 'ghost', 'Set');
      go.title = 'Go to this point';
      go.onclick = () => { ctx.goTo(p[1], p[0]); ctx.pickPoint(i); };
      take.title = 'This point where you are now';
      take.onclick = () => change((m) => { m.path[i][1] = ctx.here(); });
      time.title = 'When the camera is there (seconds)';
      time.onchange = () => change((m) => { m.path[i][0] = Math.max(from, Math.min(to, Math.round(+time.value * 30))); m.path.sort((a, b) => a[0] - b[0]); });
      fov.title = 'Lens at this point (degrees across)';
      fov.onchange = () => change((m) => { m.path[i][1][6] = rad(Math.max(5, Math.min(150, +fov.value))); });
      x.onclick = () => change((m) => { m.path.splice(i, 1); if (!m.path.length) delete m.path; });
      r.append(go, time, el('span', 'muted', 's'), fov, el('span', 'muted', '°'), take, x);
      box.append(r);
    });
    if (way.path.length > 1) {
      box.append(label('Way', pick([['smooth', 'Smooth curve'], ['straight', 'Straight lines']], way.curve || 'smooth', (x) => change((m) => { m.curve = x; }))));
      box.append(label('Speed', pick([['times', 'By the points\' times'], ['even', 'Even all the way']], way.speed || 'times', (x) => change((m) => { m.speed = x; }))));
      box.append(tick(way.soft, 'Sets off and stops gently', (on) => change((m) => { if (on) m.soft = true; else delete m.soft; })));
      const pace = Object.assign(el('input'), { type: 'range', min: -2, max: 2, step: 0.25, value: Math.log2(way.pace || 1), style: 'flex:1' });
      const ps = el('span', 'muted', `${(way.pace || 1).toFixed(2).replace(/\.?0+$/, '')}×`);
      pace.oninput = () => { ps.textContent = `${(2 ** +pace.value).toFixed(2).replace(/\.?0+$/, '')}×`; };
      pace.onchange = () => change((m) => { const f = 2 ** +pace.value; if (Math.abs(f - 1) < 1e-3) delete m.pace; else m.pace = f; });
      row(el('span', null, 'Speed along it'), pace, ps).title = 'How fast the camera goes along its way: faster, it waits at the last point; slower, it gets so far by the shot\'s end';
    }
  }
  const who = d.tracks.filter((t) => t.floats >= 6 && t.kind !== 'camera' && t.kind !== 'facial').map((t) => [t.name, t.kind === 'character' ? t.actor || t.name : t.name]);
  box.append(label('Looks at', pick([['', way?.path ? 'As each point looks' : 'As it does'], ...who], way?.look?.track || '', (x) => change((m) => { if (x) m.look = { track: x, up: m.look?.up ?? 0.45 }; else delete m.look; })),
    'Turned to them all the time, wherever they go'));
  if (way?.look) {
    const up = number(way.look.up ?? 0.45, 0.05);
    up.onchange = () => change((m) => { m.look.up = +up.value || 0; });
    box.append(label('… this much above their middle (m)', up));
  }
  box.append(label('Goes along with', pick([['', 'Nobody'], ...who], way?.follow?.track || '', (x) => change((m) => { if (x) m.follow = { track: x }; else delete m.follow; }))));
  const shake = Object.assign(el('input'), { type: 'range', min: 0, max: 1, step: 0.05, value: way?.shake?.size || 0, style: 'flex:1' });
  shake.onchange = () => change((m) => { if (+shake.value) m.shake = { size: +shake.value, speed: m.shake?.speed || 1 }; else delete m.shake; });
  row(el('span', null, 'Hand held'), shake).title = 'How unsteady it is';
  if (n > 0) {
    const glide = d.moves.find((m) => m.glide && m.glide.at === from), soft = (d.dissolves || []).includes(from);
    box.append(label('Into this shot', pick([['cut', 'A cut'], ['glide', 'The camera glides over'], ['dissolve', 'A dissolve (Xbox)']], glide ? 'glide' : soft ? 'dissolve' : 'cut', (x) => {
      const all = moves().filter((m) => !(m.glide && m.glide.at === from));
      if (x === 'glide') all.push({ track: 'camera', from, to, glide: { at: from, frames: 20 } });
      const ds = (d.dissolves || []).filter((f) => f !== from);
      return store({ moves: all, dissolves: x === 'dissolve' ? [...ds, from].sort((a, b) => a - b) : ds });
    })));
    if (glide) {
      const s = number(round(glide.glide.frames / 30), 0.1);
      s.onchange = () => { const all = moves(); all.find((m) => m.glide && m.glide.at === from).glide.frames = Math.max(2, Math.round(+s.value * 30)); store({ moves: all }); };
      box.append(label('… in so many seconds', s));
    }
  }
  if (way) row(btn('The camera as it was', () => store({ moves: moves().filter((m) => !mine(m)) }), 'This shot\'s points, look and shake taken away'));
}

// ---------------------------------------------------------------- a cutscene of your own
export function ownPanel(ctx) {                            // its length, where it plays, its sound
  const { d, box, store, shows } = ctx;
  box.append(el('h3', null, d.new ? 'This cutscene' : 'Sound'));
  if (d.new) {
    const long = number(round(d.new.frames / 30), 0.5);
    long.onchange = () => store({ new: { frames: Math.max(15, Math.min(9000, Math.round(+long.value * 30))) } });
    box.append(label('Length (s)', long));
    box.append(label('In the game', pick([['', 'Not played yet'], ...shows.map(([s, t]) => [s, 'In place of ' + t])], d.replaces || '', (x) => store({ replaces: x })),
      'Which of this level\'s cutscenes it is played instead of'));
  }
  const snd = Object.assign(el('input'), { value: d.stream || '', placeholder: d.new ? 'none' : 'its own', style: 'flex:1;min-width:0' });
  snd.setAttribute('list', 'cutSounds');
  snd.onchange = async () => {
    const all = (await getChoices()).sounds;
    if (snd.value && !all.includes(snd.value)) return ctx.say('Pick a sound from the list that opens as you type.');
    return store({ sound: snd.value });
  };
  box.append(label('Sound', snd, 'A voice track or music of the game, heard from the start'));
}

export async function newCutscene(host, create) {          // the form under the button
  if (host.childElementCount) { host.innerHTML = ''; return; }
  host.append(el('div', 'muted', 'Reading the levels…'));
  const c = await getChoices();
  host.innerHTML = '';
  const name = Object.assign(el('input'), { placeholder: 'My cutscene', style: 'flex:1;min-width:0' }), secs = number(8, 1);
  let level = c.levels[0]?.level;
  const lv = pick(c.levels.map((l) => [l.level, l.name]), level, (x) => { level = x; });
  const go = el('button', 'primary', 'Make it');
  go.style.cssText = 'width:100%;margin-top:5px';
  go.onclick = async () => {
    go.disabled = true;
    try { await create({ title: name.value.trim() || 'My cutscene', level, frames: Math.max(15, Math.round((+secs.value || 8) * 30)) }); host.innerHTML = ''; } finally { go.disabled = false; }
  };
  host.append(label('Name', name), label('Level', lv), label('Length (s)', secs), go);
}

export { deg, rad };
