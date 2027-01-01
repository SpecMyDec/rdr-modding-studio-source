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

// The 3D editor's view settings, shared (the user, 2026-12-17: "Make the camera control in cutscenes world, sync to the
// 3D editor's view settings"): Moving (rdr.nav: orbit a point, or fly -- the turning point kept just ahead, so a drag
// turns on the spot) and Fly speed (rdr.flySpeed, a factor).
export const navFly = () => { try { return localStorage.getItem('rdr.nav') === 'fly'; } catch { return false; } };
export const flySpeed = () => { try { return Math.max(0.1, Math.min(8, +localStorage.getItem('rdr.flySpeed') || 1)); } catch { return 1; } };

export function typing() {
  const a = document.activeElement;
  return /^(INPUT|SELECT|TEXTAREA)$/.test(a?.tagName || '') && a.type !== 'range' && a.type !== 'checkbox';
}

export function flyCam({ el, camera, controls, active, take, draw, still, busy }) {
  const keys = new Set(), off = [];
  let looking = false, was = 0;
  const on = (t, name, fn, o) => { t.addEventListener(name, fn, o); off.push(() => t.removeEventListener(name, fn, o)); };
  const move = (v) => { camera.position.add(v); controls.target.add(v); };
  const picture = () => { if (!still || still()) draw(); };

  const step = (now) => {
    if (!keys.size) { was = 0; return; }
    const dt = Math.min(0.1, (now - (was || now)) / 1000), go = new THREE.Vector3();
    was = now;
    // as the 3D editor flies: W / S along where you look, A / D to the side, Q / E down and up the world's way
    const fwd = new THREE.Vector3();
    camera.getWorldDirection(fwd);
    const right = new THREE.Vector3().crossVectors(fwd, camera.up).normalize();
    if (keys.has('KeyW')) go.add(fwd);
    if (keys.has('KeyS')) go.sub(fwd);
    if (keys.has('KeyD')) go.add(right);
    if (keys.has('KeyA')) go.sub(right);
    if (keys.has('KeyE')) go.y += 1;
    if (keys.has('KeyQ')) go.y -= 1;
    if (go.lengthSq()) {
      go.normalize().multiplyScalar(dt * 5 * flySpeed() * (keys.has('ShiftLeft') ? 4 : 1));
      move(go);
      if (navFly()) lookAhead(camera, controls);
      picture();
    }
    requestAnimationFrame(step);
  };

  on(el, 'contextmenu', (e) => e.preventDefault());
  let took = true, held = null;
  on(el, 'pointerdown', (e) => {
    document.activeElement?.blur?.();                      // keys fly again after typing in a box
    // View settings > Moving: Fly -- the left button turns on the spot too (not on a handle being dragged, and the
    // scene's camera let go of only once it moves: a click still picks)
    const left = e.button === 0 && navFly() && !(busy && busy());
    if (e.button !== 2 && !left) return;
    if (e.button === 2) take();
    took = e.button === 2;
    looking = true;
    if (left) { held = controls.enabled; controls.enabled = false; }
    el.setPointerCapture(e.pointerId);
  }, true);
  on(el, 'pointermove', (e) => {
    if (!looking) return;
    if (!took && (e.movementX || e.movementY)) { took = true; take(); }
    const a = new THREE.Euler().setFromQuaternion(camera.quaternion, 'YXZ');
    a.set(Math.max(-1.55, Math.min(1.55, a.x - e.movementY * 0.0035)), a.y - e.movementX * 0.0035, 0, 'YXZ');
    camera.quaternion.setFromEuler(a);
    lookAhead(camera, controls);
    picture();
  });
  on(el, 'pointerup', (e) => {
    if (e.button === 2 || e.button === 0) looking = false;
    if (e.button === 0 && held != null) { controls.enabled = held; held = null; }   // the orbit as it was
  });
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
