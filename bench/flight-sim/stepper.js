// Test helper for judging a result in a browser that is not drawing at full
// speed (a background tab, a headless run). serve.py offers it on every game's
// port as /__stepper.js; load it in the console on any page of that port with
//   eval(await (await fetch('/__stepper.js')).text())
// then:
//
//   const w = await loadStepped('/index.html')   // the game, in a frame, on a clock we own
//   w.__pump(60)                                 // advance one second (60 frames)
//   w.__hold('KeyW', 'w', 5)                     // hold a key for five game-seconds
//   w.__hud()                                    // the text on screen
//   w.__errs                                     // script errors so far
//
// The game sees requestAnimationFrame, performance.now and Date.now as usual;
// they simply advance only when __pump is called.
window.loadStepped = async function (path) {
  const html = await (await fetch(path, { cache: 'no-store' })).text();
  document.body.innerHTML = '';
  document.body.style.margin = '0';
  const f = document.createElement('iframe');
  f.style.cssText = 'position:fixed;inset:0;width:100vw;height:100vh;border:0';
  document.body.appendChild(f);
  const w = f.contentWindow;
  let now = 0;
  const q = [];
  w.performance.now = () => now;
  w.Date.now = () => 1.7e12 + now;
  w.requestAnimationFrame = (cb) => { q.push(cb); return q.length; };
  w.cancelAnimationFrame = () => {};
  w.__errs = [];
  w.__pump = (frames, step = 1000 / 60) => {
    for (let i = 0; i < frames; i++) {
      now += step;
      for (const cb of q.splice(0)) {
        try { cb(now); } catch (e) { w.__errs.push(String(e)); }
      }
    }
    return q.length;            // callbacks waiting: 0 means the game has no loop running
  };
  w.__key = (type, code, key) => {
    const legacy = { KeyW: 87, KeyA: 65, KeyS: 83, KeyD: 68, KeyQ: 81, KeyE: 69, KeyR: 82, KeyT: 84, KeyG: 71, KeyC: 67,
                     ArrowUp: 38, ArrowDown: 40, ArrowLeft: 37, ArrowRight: 39, Space: 32, ShiftLeft: 16, ControlLeft: 17 }[code] || 0;
    const ev = new w.KeyboardEvent(type, { code, key: key || code, bubbles: true, cancelable: true });
    Object.defineProperty(ev, 'keyCode', { get: () => legacy });
    Object.defineProperty(ev, 'which', { get: () => legacy });
    (w.document.body || w.document.documentElement).dispatchEvent(ev);   // bubbles to document and window
  };
  w.__hold = (code, key, seconds) => {
    w.__key('keydown', code, key);
    const left = w.__pump(Math.round(seconds * 60));
    w.__key('keyup', code, key);
    return left;
  };
  w.__hud = (n = 240) => w.document.body.innerText.replace(/\s+/g, ' ').slice(0, n);
  w.document.open();                               // keeps the window and the clock above, drops listeners
  w.addEventListener('error', (e) => w.__errs.push(String(e.message)));
  w.addEventListener('unhandledrejection', (e) => w.__errs.push('rejected: ' + String(e.reason)));
  w.document.write(html);
  w.document.close();
  await new Promise((r) => setTimeout(r, 2500));   // let module scripts load
  w.__pump(2);
  return w;
};
