/* ============ FLIGHT SIM (offline, single file) ============ */
'use strict';
(function () {
  const canvas = document.getElementById('c');
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.setSize(innerWidth, innerHeight);

  const scene = new THREE.Scene();
  const SKY = 0x8fc1e8;
  scene.background = new THREE.Color(SKY);
  scene.fog = new THREE.Fog(SKY, 1200, 12000);

  const camera = new THREE.PerspectiveCamera(70, innerWidth / innerHeight, 0.5, 30000);
  camera.position.set(0, 5, 270);

  scene.add(new THREE.HemisphereLight(0xdfefff, 0x55703f, 1.0));
  const sun = new THREE.DirectionalLight(0xfff3d6, 1.6);
  sun.position.set(1500, 2000, -1000);
  scene.add(sun);

  /* ---------- ground ---------- */
  function makeGroundTexture() {
    const t = document.createElement('canvas');
    t.width = t.height = 256;
    const g = t.getContext('2d');
    g.fillStyle = '#4d7c3a';
    g.fillRect(0, 0, 256, 256);
    for (let i = 0; i < 380; i++) {
      g.fillStyle = Math.random() < 0.5 ? 'rgba(38,80,30,0.35)' : 'rgba(120,160,70,0.30)';
      const s = 2 + Math.random() * 10;
      g.fillRect(Math.random() * 256, Math.random() * 256, s, s);
    }
    g.strokeStyle = 'rgba(255,255,255,0.05)';
    g.lineWidth = 1;
    for (let i = 0; i <= 256; i += 32) {
      g.beginPath(); g.moveTo(i, 0); g.lineTo(i, 256); g.stroke();
      g.beginPath(); g.moveTo(0, i); g.lineTo(256, i); g.stroke();
    }
    const tex = new THREE.CanvasTexture(t);
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
    tex.repeat.set(160, 160);
    return tex;
  }
  const ground = new THREE.Mesh(
    new THREE.PlaneGeometry(30000, 30000),
    new THREE.MeshLambertMaterial({ map: makeGroundTexture() })
  );
  ground.rotation.x = -Math.PI / 2;
  scene.add(ground);

  /* ---------- runway (along Z, plane starts at +Z end flying toward -Z) ---------- */
  const runway = new THREE.Mesh(
    new THREE.PlaneGeometry(32, 560),
    new THREE.MeshLambertMaterial({ color: 0x33363c })
  );
  runway.rotation.x = -Math.PI / 2;
  runway.position.y = 0.05;
  scene.add(runway);
  const dashMat = new THREE.MeshBasicMaterial({ color: 0xffffff });
  for (let z = -220; z <= 220; z += 55) {
    const d = new THREE.Mesh(new THREE.PlaneGeometry(1.4, 26), dashMat);
    d.rotation.x = -Math.PI / 2;
    d.position.set(0, 0.12, z);
    scene.add(d);
  }
  for (const ez of [-282, 282]) {
    for (let x = -11; x <= 11; x += 4) {
      const s = new THREE.Mesh(new THREE.PlaneGeometry(2.4, 14), dashMat);
      s.rotation.x = -Math.PI / 2;
      s.position.set(x, 0.12, ez);
      scene.add(s);
    }
  }
  // control tower + hangar
  const concrete = new THREE.MeshLambertMaterial({ color: 0x9aa0a8 });
  const tower = new THREE.Mesh(new THREE.CylinderGeometry(3, 4, 34, 8), concrete);
  tower.position.set(60, 17, 60);
  scene.add(tower);
  const cab = new THREE.Mesh(new THREE.CylinderGeometry(7, 6, 8, 8), new THREE.MeshLambertMaterial({ color: 0x35506b }));
  cab.position.set(60, 38, 60);
  scene.add(cab);
  const hangar = new THREE.Mesh(new THREE.BoxGeometry(40, 16, 26), new THREE.MeshLambertMaterial({ color: 0x7a828c }));
  hangar.position.set(70, 8, -30);
  scene.add(hangar);

  /* ---------- mountains ---------- */
  {
    const mats = [0x7d8591, 0x8a7f6d, 0x6f7d74].map(c => new THREE.MeshLambertMaterial({ color: c, flatShading: true }));
    for (let i = 0; i < 70; i++) {
      const r = 1000 + Math.random() * 6500;
      const a = Math.random() * Math.PI * 2;
      const x = Math.cos(a) * r, z = Math.sin(a) * r;
      const h = 150 + Math.random() * 850;
      const rad = 200 + Math.random() * 450;
      const m = new THREE.Mesh(new THREE.ConeGeometry(rad, h, 5 + (Math.random() * 3 | 0)), mats[i % 3]);
      m.position.set(x, h / 2 - 8, z);
      m.rotation.y = Math.random() * Math.PI;
      scene.add(m);
    }
  }
  /* ---------- trees ---------- */
  {
    const tmat = new THREE.MeshLambertMaterial({ color: 0x2f5d2a, flatShading: true });
    for (let i = 0; i < 260; i++) {
      const r = 140 + Math.random() * 2600;
      const a = Math.random() * Math.PI * 2;
      const x = Math.cos(a) * r, z = Math.sin(a) * r;
      if (Math.abs(x) < 70 && Math.abs(z) < 420) continue;
      const h = 10 + Math.random() * 12;
      const t = new THREE.Mesh(new THREE.ConeGeometry(3 + Math.random() * 4, h, 6), tmat);
      t.position.set(x, h / 2, z);
      scene.add(t);
    }
  }
  /* ---------- clouds ---------- */
  const clouds = [];
  {
    const cmat = new THREE.MeshLambertMaterial({ color: 0xffffff, emissive: 0x334455, emissiveIntensity: 0.25 });
    for (let i = 0; i < 26; i++) {
      const g = new THREE.Group();
      const n = 4 + (Math.random() * 4 | 0);
      for (let j = 0; j < n; j++) {
        const r = 16 + Math.random() * 26;
        const s = new THREE.Mesh(new THREE.SphereGeometry(r, 8, 6), cmat);
        s.position.set((Math.random() - 0.5) * 90, (Math.random() - 0.5) * 14, (Math.random() - 0.5) * 40);
        s.scale.set(1.5, 0.6, 1);
        g.add(s);
      }
      g.position.set((Math.random() - 0.5) * 12000, 380 + Math.random() * 650, (Math.random() - 0.5) * 12000);
      g.userData.v = 2 + Math.random() * 5;
      clouds.push(g);
      scene.add(g);
    }
  }
  /* ---------- sun disc ---------- */
  const sunDisc = new THREE.Mesh(
    new THREE.SphereGeometry(120, 16, 12),
    new THREE.MeshBasicMaterial({ color: 0xfff6c8, fog: false })
  );
  sunDisc.position.set(4000, 5200, -2800);
  scene.add(sunDisc);

  /* ---------- airplane ---------- */
  const plane = new THREE.Group();
  const red = new THREE.MeshLambertMaterial({ color: 0xd84b3a, flatShading: true });
  const white = new THREE.MeshLambertMaterial({ color: 0xf2f4f7, flatShading: true });
  const dark = new THREE.MeshLambertMaterial({ color: 0x2b2f36, flatShading: true });

  const fus = new THREE.Mesh(new THREE.CylinderGeometry(0.65, 0.95, 4.6, 10), red);
  fus.rotation.x = Math.PI / 2;
  plane.add(fus);
  const nose = new THREE.Mesh(new THREE.ConeGeometry(0.65, 1.2, 10), dark);
  nose.rotation.x = -Math.PI / 2;
  nose.position.z = -2.9;
  plane.add(nose);
  const wing = new THREE.Mesh(new THREE.BoxGeometry(8, 0.18, 1.6), white);
  wing.position.set(0, 0.35, -0.2);
  plane.add(wing);
  const tail = new THREE.Mesh(new THREE.BoxGeometry(3.2, 0.14, 0.6), white);
  tail.position.set(0, 0.35, 2.0);
  plane.add(tail);
  const fin = new THREE.Mesh(new THREE.BoxGeometry(0.14, 1.3, 0.8), red);
  fin.position.set(0, 1.0, 2.1);
  plane.add(fin);
  const cockpit = new THREE.Mesh(
    new THREE.SphereGeometry(0.55, 10, 8),
    new THREE.MeshLambertMaterial({ color: 0x88ccee, emissive: 0x224455 })
  );
  cockpit.scale.set(0.8, 0.7, 1.6);
  cockpit.position.set(0, 0.85, -0.9);
  plane.add(cockpit);
  const prop = new THREE.Group();
  const blade = new THREE.Mesh(new THREE.BoxGeometry(3.4, 0.28, 0.08), dark);
  prop.add(blade);
  const blade2 = blade.clone();
  blade2.rotation.z = Math.PI / 2;
  prop.add(blade2);
  prop.position.set(0, 0.55, -3.55);
  plane.add(prop);
  plane.position.set(0, 1.35, 250);
  scene.add(plane);

  /* ---------- state & controls ---------- */
  const GROUND = 1.35;
  const MAX_SPEED = 175;
  const STALL = 34;
  let pos = new THREE.Vector3(0, GROUND, 250);
  let heading = 0, pitch = 0, roll = 0;
  let speed = 0, throttle = 0.15;
  let crashed = false, landed = false, airborne = false;
  let view = 'chase'; // or 'cockpit'
  const keys = {};

  addEventListener('keydown', e => {
    keys[e.code] = true;
    if (['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Space'].includes(e.code)) e.preventDefault();
    if (e.code === 'KeyR') reset();
    if (e.code === 'KeyV') view = view === 'chase' ? 'cockpit' : 'chase';
  });
  addEventListener('keyup', e => keys[e.code] = false);

  function reset() {
    pos.set(0, GROUND, 250);
    heading = 0; pitch = 0; roll = 0;
    speed = 0; throttle = 0.15;
    crashed = false; landed = false; airborne = false;
    plane.visible = true;
    hud.style.display = '';
    msg.classList.remove('show');
  }

  /* ---------- HUD ---------- */
  const hud = document.getElementById('hud');
  const msg = document.getElementById('msg');
  const el = {
    spd: document.getElementById('spd'),
    alt: document.getElementById('alt'),
    hdg: document.getElementById('hdg'),
    thr: document.getElementById('thr'),
    g: document.getElementById('g'),
  };
  function showMsg(t, sub) {
    msg.innerHTML = t + (sub ? '<div>' + sub + '</div>' : '');
    msg.classList.add('show');
  }

  /* ---------- physics ---------- */
  const euler = new THREE.Euler(0, 0, 0, 'YXZ');
  const fwd = new THREE.Vector3();
  const camTarget = new THREE.Vector3();

  function step(dt) {
    if (crashed || landed) { speed = Math.max(0, speed - speed * 1.2 * dt + (speed < 1 && !crashed ? -10 * dt : 0)); if (landed && speed < 0.5) { speed = 0; return; } }
    if (!crashed && !landed) {
      // throttle
      let ti = 0;
      if (keys['KeyE'] || keys['ShiftLeft'] || keys['ShiftRight']) ti += 1;
      if (keys['KeyQ'] || keys['ControlLeft'] || keys['ControlRight']) ti -= 1;
      throttle = Math.min(1, Math.max(0, throttle + ti * 0.35 * dt));
      // airspeed
      const target = throttle * MAX_SPEED;
      speed += (target - speed) * Math.min(1, dt * 0.55);
      if (throttle === 0) speed -= speed * 0.25 * dt;
      speed = Math.max(0, speed);
      // control authority
      const auth = Math.min(1, Math.max(0.12, speed / 90));
      let pi = 0, ri = 0;
      if (keys['KeyW'] || keys['ArrowUp']) pi -= 1;
      if (keys['KeyS'] || keys['ArrowDown']) pi += 1;
      if (keys['KeyA'] || keys['ArrowLeft']) ri -= 1;
      if (keys['KeyD'] || keys['ArrowRight']) ri += 1;
      pitch += pi * 1.3 * auth * dt;
      roll += ri * 2.2 * auth * dt;
      // self-centering
      if (!ri) roll -= roll * Math.min(1, dt * 1.6);
      if (!pi) pitch -= pitch * Math.min(1, dt * 0.25);
      pitch = Math.min(1.1, Math.max(-1.1, pitch));
      roll = Math.min(1.4, Math.max(-1.4, roll));
      // coordinated turn
      heading -= roll * 0.85 * dt * Math.min(1, speed / MAX_SPEED);
      // move
      euler.set(pitch, heading, roll);
      fwd.set(0, 0, -1).applyEuler(euler);
      pos.addScaledVector(fwd, speed * dt);
      // stall sink
      if (speed < STALL && airborne) pos.y -= (STALL - speed) * 0.30 * dt;
    }

    // ground interaction
    const wasAir = airborne;
    airborne = pos.y > GROUND + 0.25;
    if (pos.y <= GROUND) {
      const onRunway = Math.abs(pos.x) < 24 && Math.abs(pos.z) < 290;
      if (!crashed) {
        if (wasAir) {
          const vy = fwd.y * speed;
          if (onRunway && vy > -14 && Math.abs(pitch) < 0.3 && speed < 135) {
            pos.y = GROUND; pitch = 0; roll = 0; landed = true;
            showMsg('TOUCHDOWN!', 'Nice landing. Press <b>R</b> to take off again.');
          } else {
            crashed = true;
            showMsg('CRASHED', onRunway ? 'Too rough or too fast for the strip.' : 'That is not a runway. Press <b>R</b> to try again.');
          }
        } else {
          pos.y = GROUND; // taxiing on the ground
          if (Math.abs(pitch) > 0.4) pitch *= 0.9;
        }
      }
    }

    // apply to mesh
    plane.position.copy(pos);
    plane.rotation.set(pitch, heading, roll, 'YXZ');
    prop.rotation.z += (3 + speed * 0.25) * dt * 6;

    // clouds drift
    for (const c of clouds) {
      c.position.x += c.userData.v * dt;
      if (c.position.x > 6500) c.position.x = -6500;
    }
  }

  function updateCamera(dt) {
    const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(pitch, heading, roll, 'YXZ'));
    if (view === 'cockpit') {
      plane.visible = false;
      const off = new THREE.Vector3(0, 0.9, 0.6).applyQuaternion(q);
      camera.position.copy(pos).add(off);
      fwd.set(0, 0, -1).applyEuler(euler);
      camTarget.copy(pos).addScaledVector(fwd, 50);
      camera.lookAt(camTarget);
    } else {
      plane.visible = true;
      const off = new THREE.Vector3(0, 2.6, 11).applyQuaternion(q);
      camTarget.copy(pos).add(off);
      camera.position.lerp(camTarget, Math.min(1, dt * 4));
      fwd.set(0, 0, -1).applyEuler(euler);
      const look = new THREE.Vector3().copy(pos).addScaledVector(fwd, 14);
      camera.lookAt(look);
    }
  }

  function updateHud() {
    const kmh = Math.round(speed * 3.6);
    const ft = Math.max(0, Math.round((pos.y - GROUND) * 3.28));
    let deg = Math.round((heading * 180 / Math.PI) % 360);
    if (deg < 0) deg += 360;
    el.spd.textContent = kmh + ' km/h' + (airborne && speed < STALL + 4 && !crashed ? '  ⚠ STALL' : '');
    el.alt.textContent = ft + ' ft';
    el.hdg.textContent = String(deg).padStart(3, '0') + '°';
    el.thr.textContent = Math.round(throttle * 100) + '%';
    el.g.textContent = (speed > 1 ? (0.85 + Math.abs(roll) * 0.9).toFixed(1) : '1.0') + ' g';
  }

  /* ---------- loop ---------- */
  let last = performance.now();
  function frame(now) {
    requestAnimationFrame(frame);
    const dt = Math.min(0.05, (now - last) / 1000);
    last = now;
    step(dt);
    updateCamera(dt);
    updateHud();
    renderer.render(scene, camera);
  }
  requestAnimationFrame(frame);

  addEventListener('resize', () => {
    camera.aspect = innerWidth / innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(innerWidth, innerHeight);
  });
})();
