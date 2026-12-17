// Flying a camera round a view: W A S D, Q / E down and up, Shift faster, the right mouse button to look round from where
// you stand, the wheel to go forward -- the 3D editor's keys. Used by Level > Cutscenes and by the Animations tab.
//
//   flyCam({ el, camera, controls, active(), take(), draw(), still() })
//     active: the keys are for this view now; take: the camera leaves whatever held it (a scene's camera)
//     draw: a picture, when nothing else draws them; still: false while something draws by itself

import * as THREE from 'three';

const FLY = { KeyW: [0, 0, -1], KeyS: [0, 0, 1], KeyA: [-1, 0, 0], KeyD: [1, 0, 0], KeyQ: [0, -1, 0], KeyE: [0, 1, 0] };
const ahead = new THREE.Vector3();

export function lookAhead(camera, controls, far = 2.5) {   // an orbit turns round the point in front of the camera
  ahead.set(0, 0, -far).applyQuaternion(camera.quaternion);
  controls.target.copy(camera.position).add(ahead);
}

export function typing() {
  const a = document.activeElement;
  return /^(INPUT|SELECT|TEXTAREA)$/.test(a?.tagName || '') && a.type !== 'range' && a.type !== 'checkbox';
}

export function flyCam({ el, camera, controls, active, take, draw, still }) {
  const keys = new Set(), off = [];
  let looking = false, was = 0;
  const on = (t, name, fn, o) => { t.addEventListener(name, fn, o); off.push(() => t.removeEventListener(name, fn, o)); };
  const move = (v) => { camera.position.add(v); controls.target.add(v); };
  const picture = () => { if (!still || still()) draw(); };

  const step = (now) => {
    if (!keys.size) { was = 0; return; }
    const dt = Math.min(0.1, (now - (was || now)) / 1000), go = new THREE.Vector3();
    was = now;
    for (const k of keys) if (FLY[k]) go.add(new THREE.Vector3(...FLY[k]));
    if (go.lengthSq()) {
      const up = go.y;
      go.y = 0;
      go.applyQuaternion(camera.quaternion);
      go.y += up;
      go.normalize().multiplyScalar(dt * (keys.has('ShiftLeft') ? 16 : 4));
      move(go);
      picture();
    }
    requestAnimationFrame(step);
  };

  on(el, 'contextmenu', (e) => e.preventDefault());
  on(el, 'pointerdown', (e) => {
    document.activeElement?.blur?.();                      // keys fly again after typing in a box
    if (e.button !== 2) return;
    take();
    looking = true;
    el.setPointerCapture(e.pointerId);
  }, true);
  on(el, 'pointermove', (e) => {
    if (!looking) return;
    const a = new THREE.Euler().setFromQuaternion(camera.quaternion, 'YXZ');
    a.set(Math.max(-1.55, Math.min(1.55, a.x - e.movementY * 0.0035)), a.y - e.movementX * 0.0035, 0, 'YXZ');
    camera.quaternion.setFromEuler(a);
    lookAhead(camera, controls);
    picture();
  });
  on(el, 'pointerup', (e) => { if (e.button === 2) looking = false; });
  on(el, 'wheel', (e) => {
    e.preventDefault();
    take();
    move(new THREE.Vector3(0, 0, e.deltaY > 0 ? 0.6 : -0.6).applyQuaternion(camera.quaternion));
    picture();
  }, { passive: false });
  on(window, 'keydown', (e) => {
    if (!active() || typing() || e.ctrlKey || e.metaKey || e.altKey || !(FLY[e.code] || e.code === 'ShiftLeft')) return;
    e.stopImmediatePropagation();
    const idle = !keys.size;
    if (FLY[e.code]) take();
    keys.add(e.code);
    if (idle) requestAnimationFrame(step);
  }, true);
  on(window, 'keyup', (e) => keys.delete(e.code), true);
  on(window, 'blur', () => keys.clear());
  controls.enableZoom = false;
  controls.mouseButtons = { LEFT: THREE.MOUSE.ROTATE, MIDDLE: THREE.MOUSE.PAN, RIGHT: null };
  return { keys, get looking() { return looking; }, dispose() { keys.clear(); for (const f of off.splice(0)) f(); } };
}
