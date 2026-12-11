/* ============================================================
   Plane Sim — single-file, offline-friendly.
   Written against three.js core globals (merged at build time):
   Scene, WebGLRenderer, PerspectiveCamera, Color, Fog,
   HemisphereLight, DirectionalLight, AmbientLight(not used),
   Group, Mesh, BoxGeometry, CylinderGeometry, ConeGeometry,
   SphereGeometry, TorusGeometry, PlaneGeometry, Plane,
   MeshLambertMaterial, MeshStandardMaterial, MeshBasicMaterial,
   CanvasTexture, Float32BufferAttribute, Vector3, Euler, Clock,
   PCFShadowMap, AdditiveBlending(not used)
   ============================================================ */

(function () {
  'use strict';

  // ---------- DOM ----------
  const canvas = document.getElementById('c');
  const el = (id) => document.getElementById(id);
  const hudSpd = el('h-spd'), hudAlt = el('h-alt'), hudHdg = el('h-hdg'), hudScore = el('h-score');
  const msgEl = el('msg');
  const startOverlay = el('start');
  const crashOverlay = el('crash');
  const crashText = el('crash-text');

  // ---------- Renderer / Scene ----------
  const renderer = new WebGLRenderer({ canvas: canvas, antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(window.innerWidth, window.innerHeight);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = PCFShadowMap;

  const scene = new Scene();
  scene.background = new Color(0x87b8d9);
  scene.fog = new Fog(0x9fc4dc, 2500, 26000);

  const camera = new PerspectiveCamera(62, window.innerWidth / window.innerHeight, 0.1, 60000);

  // ---------- Lights / sun ----------
  const sunDir = new Vector3(0.55, 0.7, 0.35).normalize();
  const hemi = new HemisphereLight(0xbfd9ff, 0x54523a, 0.85);
  scene.add(hemi);
  const sun = new DirectionalLight(0xfff2dd, 1.6);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.camera.near = 10;
  sun.shadow.camera.far = 600;
  sun.shadow.camera.left = -140;
  sun.shadow.camera.right = 140;
  sun.shadow.camera.top = 140;
  sun.shadow.camera.bottom = -140;
  sun.shadow.bias = -0.0004;
  scene.add(sun);
  scene.add(sun.target);

  const sunDisc = new Mesh(
    new SphereGeometry(1500, 16, 16),
    new MeshBasicMaterial({ color: 0xfff6d8, fog: false })
  );
  sunDisc.position.copy(sunDir).multiplyScalar(42000);
  scene.add(sunDisc);

  // ---------- Terrain ----------
  function hash2(x, y) {
    const s = Math.sin(x * 127.1 + y * 311.7) * 43758.5453;
    return s - Math.floor(s);
  }
  function smooth(t) { return t * t * (3 - 2 * t); }
  function vnoise(x, y) {
    const xi = Math.floor(x), yi = Math.floor(y);
    const xf = x - xi, yf = y - yi;
    const a = hash2(xi, yi), b = hash2(xi + 1, yi), c = hash2(xi, yi + 1), d = hash2(xi + 1, yi + 1);
    const u = smooth(xf), v = smooth(yf);
    return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v;
  }
  function fbm(x, y) {
    let amp = 1, f = 1, sum = 0, norm = 0;
    for (let i = 0; i < 4; i++) { sum += amp * vnoise(x * f, y * f); norm += amp; amp *= 0.5; f *= 2.13; }
    return sum / norm;
  }
  function smoothstep(a, b, x) {
    const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
    return t * t * (3 - 2 * t);
  }
  function terrainHeight(x, z) {
    const raw = Math.pow(fbm(x * 0.00032 + 13.7, z * 0.00032 + 7.3), 1.7) * 950 - 10;
    // flatten runway corridor (along z axis)
    const dx = Math.max(0, Math.abs(x) - 120);
    const dz = Math.max(0, Math.abs(z) - 2100);
    const d = Math.hypot(dx, dz);
    const flat = smoothstep(0, 650, d); // 0 near corridor, 1 far
    return raw * flat;
  }

  const TERRAIN_SIZE = 42000, SEG = 150;
  const terGeom = new PlaneGeometry(TERRAIN_SIZE, TERRAIN_SIZE, SEG, SEG);
  terGeom.rotateX(-Math.PI / 2);
  {
    const pos = terGeom.attributes.position;
    const colors = new Float32Array(pos.count * 3);
    const cLow = new Color(0x3f7038), cMid = new Color(0x6e5a38), cHigh = new Color(0x8b8d93), cSnow = new Color(0xdfe4e8);
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i), z = pos.getZ(i);
      const h = terrainHeight(x, z);
      pos.setY(i, h);
      let c;
      const t = Math.min(1, Math.max(0, h / 700));
      if (t < 0.35) c = cLow.clone().lerp(cMid, t / 0.35);
      else if (t < 0.75) c = cMid.clone().lerp(cHigh, (t - 0.35) / 0.4);
      else c = cHigh.clone().lerp(cSnow, (t - 0.75) / 0.25);
      colors[i * 3] = c.r; colors[i * 3 + 1] = c.g; colors[i * 3 + 2] = c.b;
    }
    terGeom.setAttribute('color', new Float32BufferAttribute(colors, 3));
    terGeom.computeVertexNormals();
  }
  const terrain = new Mesh(terGeom, new MeshLambertMaterial({ vertexColors: true, flatShading: true }));
  terrain.receiveShadow = true;
  scene.add(terrain);

  // ---------- Runway ----------
  function makeRunwayTexture() {
    const rc = document.createElement('canvas');
    rc.width = 128; rc.height = 1024;
    const g = rc.getContext('2d');
    g.fillStyle = '#33373d'; g.fillRect(0, 0, 128, 1024);
    g.fillStyle = '#d8d8d8';
    g.fillRect(4, 0, 4, 1024); g.fillRect(120, 0, 4, 1024);
    for (let y = 60; y < 1024 - 40; y += 130) g.fillRect(60, y, 8, 60);
    g.fillRect(6, 24, 116, 16); g.fillRect(6, 984, 116, 16);
    for (let i = 0; i < 4; i++) { g.fillRect(24 + i * 24, 42, 10, 26); g.fillRect(24 + i * 24, 956, 10, 26); }
    const tex = new CanvasTexture(rc);
    tex.colorSpace = 'srgb';
    tex.anisotropy = 4;
    return tex;
  }
  const runway = new Mesh(
    new PlaneGeometry(70, 2900),
    new MeshLambertMaterial({ map: makeRunwayTexture() })
  );
  runway.geometry.rotateX(-Math.PI / 2);
  runway.position.set(0, 0.4, 0);
  runway.receiveShadow = true;
  scene.add(runway);

  // ---------- Trees ----------
  {
    const treeGeom = new ConeGeometry(2.4, 8, 6);
    treeGeom.translate(0, 4, 0);
    const treeMat = new MeshLambertMaterial({ color: 0x2d5a27, flatShading: true });
    const trees = new InstancedMesh(treeGeom, treeMat, 320);
    const m = new Matrix4();
    const q = new Quaternion();
    let placed = 0, guard = 0;
    while (placed < 320 && guard++ < 4000) {
      const x = (Math.random() - 0.5) * 22000;
      const z = (Math.random() - 0.5) * 22000;
      if (Math.abs(x) < 160 && Math.abs(z) < 2300) continue; // keep runway corridor clear
      const h = terrainHeight(x, z);
      if (h < 20 || h > 480) continue;
      const s = 0.7 + Math.random() * 0.9;
      m.compose(new Vector3(x, h - 0.5, z), q.identity(), new Vector3(s, s, s));
      trees.setMatrixAt(placed++, m);
    }
    trees.count = placed;
    trees.instanceMatrix.needsUpdate = true;
    trees.castShadow = true;
    scene.add(trees);
  }

  // ---------- Clouds ----------
  const clouds = [];
  {
    const cloudMat = new MeshLambertMaterial({ color: 0xffffff, flatShading: true, transparent: true, opacity: 0.88 });
    for (let i = 0; i < 16; i++) {
      const grp = new Group();
      const n = 3 + Math.floor(Math.random() * 3);
      for (let j = 0; j < n; j++) {
        const s = new Mesh(new SphereGeometry(24 + Math.random() * 30, 7, 6), cloudMat);
        s.position.set((Math.random() - 0.5) * 90, (Math.random() - 0.5) * 14, (Math.random() - 0.5) * 40);
        s.scale.y = 0.55;
        grp.add(s);
      }
      grp.position.set((Math.random() - 0.5) * 30000, 480 + Math.random() * 350, (Math.random() - 0.5) * 30000);
      scene.add(grp);
      clouds.push(grp);
    }
  }

  // ---------- Plane ----------
  function buildPlane() {
    const g = new Group();
    const white = new MeshStandardMaterial({ color: 0xf2f4f6, metalness: 0.25, roughness: 0.5 });
    const red = new MeshStandardMaterial({ color: 0xc8332b, metalness: 0.3, roughness: 0.45 });
    const glass = new MeshStandardMaterial({ color: 0x1c2a38, metalness: 0.9, roughness: 0.15 });

    const fuselage = new Mesh(new CylinderGeometry(0.72, 0.42, 6.2, 12), white);
    fuselage.rotation.x = Math.PI / 2;
    fuselage.castShadow = true;
    g.add(fuselage);

    const nose = new Mesh(new ConeGeometry(0.72, 1.7, 12), white);
    nose.rotation.x = -Math.PI / 2;
    nose.position.z = -3.95;
    nose.castShadow = true;
    g.add(nose);

    const wing = new Mesh(new BoxGeometry(9.4, 0.14, 1.7), red);
    wing.position.set(0, -0.05, -0.7);
    wing.castShadow = true;
    g.add(wing);

    const tailWing = new Mesh(new BoxGeometry(3.0, 0.12, 1.0), red);
    tailWing.position.set(0, 0.32, 2.55);
    tailWing.castShadow = true;
    g.add(tailWing);

    const vStab = new Mesh(new BoxGeometry(0.14, 1.5, 1.1), red);
    vStab.position.set(0, 0.95, 2.55);
    vStab.castShadow = true;
    g.add(vStab);

    const canopy = new Mesh(new SphereGeometry(0.55, 12, 10), glass);
    canopy.scale.set(1, 0.72, 2.1);
    canopy.position.set(0, 0.62, -1.35);
    g.add(canopy);

    const prop = new Group();
    const bladeMat = new MeshStandardMaterial({ color: 0x222222, roughness: 0.6 });
    for (let i = 0; i < 2; i++) {
      const blade = new Mesh(new BoxGeometry(0.22, 2.6, 0.08), bladeMat);
      blade.rotation.z = i * Math.PI / 2;
      prop.add(blade);
    }
    const hub = new Mesh(new SphereGeometry(0.3, 8, 8), new MeshStandardMaterial({ color: 0x555555 }));
    prop.add(hub);
    prop.position.set(0, 0, -4.75);
    g.add(prop);
    g.userData.prop = prop;

    return g;
  }
  const plane = buildPlane();
  scene.add(plane);

  // ---------- Rings (targets) ----------
  const ring = new Mesh(
    new TorusGeometry(20, 1.8, 10, 32),
    new MeshStandardMaterial({ color: 0xffc94d, emissive: 0x7a4d00, metalness: 0.65, roughness: 0.3 })
  );
  scene.add(ring);

  // ---------- State ----------
  const state = {
    mode: 'start', // start | flying | crashed | landed
    throttle: 0,
    roll: 0, pitch: 0, yaw: 0,
    speed: 0,
    score: 0,
    prevY: 1.7,
    onGround: true,
    cameraMode: 0, // 0 chase, 1 cockpit
    muted: false,
    mouseSteer: { x: 0, y: 0 },
    keys: {},
  };

  const pos = new Vector3(0, 1.7, 1250);
  plane.position.copy(pos);

  function resetGame() {
    pos.set(0, 1.7, 1250);
    state.throttle = 0; state.speed = 0;
    state.roll = 0; state.pitch = 0; state.yaw = 0;
    state.score = 0;
    state.onGround = true;
    state.mode = 'start';
    plane.position.copy(pos);
    plane.rotation.set(0, 0, 0);
    spawnRing();
    hudScore.textContent = '0';
  }

  function getForward() {
    return new Vector3(0, 0, -1).applyQuaternion(plane.quaternion);
  }

  function spawnRing() {
    const f = getForward();
    const ahead = 900 + Math.random() * 700;
    const right = new Vector3().crossVectors(f, new Vector3(0, 1, 0)).normalize();
    const lateral = (Math.random() - 0.5) * 700;
    const p = plane.position.clone().addScaledVector(f, ahead).addScaledVector(right, lateral);
    const ground = terrainHeight(p.x, p.z);
    p.y = Math.max(ground + 130, plane.position.y + 80 + Math.random() * 260);
    ring.position.copy(p);
    ring.scale.setScalar(1);
    // face the player (ring normal along the line to player)
    ring.lookAt(plane.position.x, plane.position.y, plane.position.z);
  }

  // ---------- Input ----------
  window.addEventListener('keydown', (e) => {
    state.keys[e.code] = true;
    if (e.code === 'KeyR' && (state.mode === 'crashed' || state.mode === 'landed')) restart();
    if (e.code === 'KeyM') toggleMute();
    if (e.code === 'KeyC' && state.mode === 'flying') {
      state.cameraMode = (state.cameraMode + 1) % 2;
      plane.visible = state.cameraMode !== 1;
    }
    if (e.code === 'Space' || e.code === 'Enter') {
      if (state.mode === 'start') startFlying();
      else if (state.mode === 'crashed' || state.mode === 'landed') restart();
    }
  });
  window.addEventListener('keyup', (e) => { state.keys[e.code] = false; });

  document.addEventListener('pointerlockchange', () => {
    if (state.mode === 'flying' && document.pointerLockElement !== canvas) {
      // pointer lost — pause back to start overlay (non-destructive)
      state.mode = 'start';
      startOverlay.style.display = 'flex';
      startOverlay.querySelector('.start-title').textContent = 'Paused';
      startOverlay.querySelector('.start-sub').textContent = 'Click to resume';
    }
  });

  canvas.addEventListener('click', () => {
    if (state.mode !== 'flying') startFlying();
    else canvas.requestPointerLock();
  });

  document.addEventListener('mousemove', (e) => {
    if (document.pointerLockElement !== canvas) return;
    if (state.mode !== 'flying') return;
    state.mouseSteer.x = clamp(state.mouseSteer.x + e.movementX * 0.0032, -1, 1);
    state.mouseSteer.y = clamp(state.mouseSteer.y + e.movementY * 0.0032, -1, 1);
  });

  function clamp(v, a, b) { return Math.min(b, Math.max(a, v)); }

  function startFlying() {
    if (state.mode === 'crashed' || state.mode === 'landed') return;
    state.mode = 'flying';
    startOverlay.style.display = 'none';
    crashOverlay.style.display = 'none';
    if (document.pointerLockElement !== canvas) canvas.requestPointerLock();
    initAudio();
  }

  function restart() {
    resetGame();
    state.mode = 'flying';
    startOverlay.style.display = 'none';
    crashOverlay.style.display = 'none';
    if (document.pointerLockElement !== canvas) canvas.requestPointerLock();
    initAudio();
  }

  function crash(text) {
    if (state.mode !== 'flying') return;
    state.mode = 'crashed';
    crashText.textContent = text;
    crashOverlay.style.display = 'flex';
    document.exitPointerLock && document.exitPointerLock();
  }

  function landed() {
    if (state.mode !== 'flying') return;
    state.mode = 'landed';
    crashText.textContent = 'Touchdown! Score ' + state.score + '. Press R to fly again.';
    crashOverlay.style.display = 'flex';
    document.exitPointerLock && document.exitPointerLock();
  }

  // ---------- Audio ----------
  let actx = null, engineOsc = null, engineOsc2 = null, engineGain = null, noiseGain = null, masterGain = null;
  function initAudio() {
    try {
      if (actx) { if (actx.state === 'suspended') actx.resume(); return; }
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      actx = new AC();
      masterGain = actx.createGain(); masterGain.gain.value = 0.6; masterGain.connect(actx.destination);
      // engine hum
      engineGain = actx.createGain(); engineGain.gain.value = 0.0;
      const lp = actx.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.value = 320;
      engineOsc = actx.createOscillator(); engineOsc.type = 'sawtooth'; engineOsc.frequency.value = 58;
      engineOsc2 = actx.createOscillator(); engineOsc2.type = 'sawtooth'; engineOsc2.frequency.value = 59.5;
      engineOsc.connect(lp); engineOsc2.connect(lp); lp.connect(engineGain); engineGain.connect(masterGain);
      engineOsc.start(); engineOsc2.start();
      // wind noise
      const len = actx.sampleRate * 2;
      const buf = actx.createBuffer(1, len, actx.sampleRate);
      const data = buf.getChannelData(0);
      for (let i = 0; i < len; i++) data[i] = Math.random() * 2 - 1;
      const src = actx.createBufferSource(); src.buffer = buf; src.loop = true;
      const bp = actx.createBiquadFilter(); bp.type = 'bandpass'; bp.frequency.value = 700; bp.Q.value = 0.6;
      noiseGain = actx.createGain(); noiseGain.gain.value = 0.0;
      src.connect(bp); bp.connect(noiseGain); noiseGain.connect(masterGain);
      src.start();
    } catch (e) { /* audio unavailable */ }
  }
  function toggleMute() {
    state.muted = !state.muted;
    if (masterGain) masterGain.gain.setTargetAtTime(state.muted ? 0 : 0.6, actx.currentTime, 0.05);
  }
  function updateAudio() {
    if (!actx || !engineOsc) return;
    const t = actx.currentTime;
    const th = state.throttle;
    const f = 50 + th * 65 + state.speed * 0.11;
    engineOsc.frequency.setTargetAtTime(f, t, 0.1);
    engineOsc2.frequency.setTargetAtTime(f * 1.02, t, 0.1);
    engineGain.gain.setTargetAtTime(0.04 + th * 0.14, t, 0.15);
    noiseGain.gain.setTargetAtTime(Math.min(0.2, state.speed / 165 * 0.22), t, 0.2);
  }

  // ---------- Update ----------
  const keys = state.keys;
  const clock = new Clock();
  function update() {
    const dt = Math.min(clock.getDelta(), 0.05);

    // per-frame decay of mouse steer
    state.mouseSteer.x *= Math.exp(-2.4 * dt);
    state.mouseSteer.y *= Math.exp(-2.4 * dt);

    if (state.mode === 'flying') {
      // inputs
      let keyRoll = 0, keyPitch = 0;
      if (keys.ArrowLeft) keyRoll += 0.85;
      if (keys.ArrowRight) keyRoll -= 0.85;
      if (keys.ArrowUp) keyPitch += 0.42;
      if (keys.ArrowDown) keyPitch -= 0.42;
      if (keys.KeyW) state.throttle = clamp(state.throttle + dt * 0.55, 0, 1);
      if (keys.KeyS) state.throttle = clamp(state.throttle - dt * 0.7, 0, 1);

      const tgtRoll = clamp(keyRoll - state.mouseSteer.x * 0.95, -1.0, 1.0);
      let tgtPitch = clamp(keyPitch + state.mouseSteer.y * 0.9, -0.55, 0.5);

      // stall: nose drops, heavy sink
      const stall = state.speed < 34 && !state.onGround;
      if (stall) tgtPitch = Math.min(tgtPitch, -0.3);

      state.roll += (tgtRoll - state.roll) * Math.min(1, dt * 4.2);
      state.pitch += (tgtPitch - state.pitch) * Math.min(1, dt * 3.2);

      // speed dynamics
      const thrust = state.throttle * 30;
      const drag = 0.0015 * state.speed * state.speed + (state.onGround ? 3.5 : 0.6);
      state.speed = clamp(state.speed + (thrust - drag) * dt, 0, 165);

      // yaw: banked turn
      const turnRate = state.roll * 1.35 * (0.55 + Math.min(1, state.speed / 90) * 0.7);
      state.yaw += turnRate * dt;

      const euler = new Euler(state.pitch, state.yaw, state.roll, 'YXZ');
      plane.quaternion.setFromEuler(euler);

      const fwd = getForward();
      state.prevY = pos.y;
      pos.addScaledVector(fwd, state.speed * dt);
      let sink = 0;
      if (stall) sink = (34 - state.speed) * 0.5;
      pos.y -= sink * dt;

      // ground clamp / landing
      const ground = terrainHeight(pos.x, pos.z);
      const liftoffAllowed = state.speed > 76 && state.pitch > 0.04;
      const wasGrounded = state.onGround;
      state.onGround = false;
      if (pos.y <= ground + 1.7 && !liftoffAllowed) {
        const impactVy = (pos.y - state.prevY) / Math.max(dt, 0.001);
        pos.y = ground + 1.7;
        state.onGround = true;
        const runwayZone = Math.abs(pos.x) < 40 && Math.abs(pos.z) < 1450;
        if (impactVy < -17) {
          crash('Hard impact — score ' + state.score + '. Press R to restart.');
          return;
        }
        if (!wasGrounded && runwayZone) landed();
      } else if (pos.y < ground + 1.0) {
        // pushed below ground by sink
        if (state.speed > 5) {
          const impactVy = (pos.y - state.prevY) / Math.max(dt, 0.001);
          if (impactVy < -14) {
            crash('Crashed into the ground — score ' + state.score + '. Press R to restart.');
            return;
          }
          pos.y = ground + 1.7;
          state.onGround = true;
        }
      }

      // out of bounds
      if (Math.abs(pos.x) > 20500 || Math.abs(pos.z) > 20500) {
        crash('Flew beyond the map — score ' + state.score + '. Press R to restart.');
        return;
      }

      // ring collection
      if (pos.distanceTo(ring.position) < 17) {
        state.score++;
        hudScore.textContent = String(state.score);
        flashMsg('Ring ' + state.score + '!');
        spawnRing();
      }

      // clamp altitude ceiling
      pos.y = Math.min(pos.y, 2600);

      plane.position.copy(pos);
      plane.userData.prop.rotation.z += state.speed * dt * 0.9 + dt * 6;
    }

    // clouds drift
    for (const c of clouds) {
      c.position.x += 4 * dt;
      if (c.position.x > 16000) c.position.x = -16000;
    }

    // ring pulse + billboard shimmer
    const t = performance.now() * 0.001;
    const s = 1 + 0.07 * Math.sin(t * 4);
    ring.scale.setScalar(s);

    // sun shadow follows plane
    sun.position.copy(plane.position).addScaledVector(sunDir, 220);
    sun.target.position.copy(plane.position);

    // camera
    updateCamera(dt);

    // HUD
    hudSpd.textContent = Math.round(state.speed * 1.944) + ' kt';
    hudAlt.textContent = Math.round(pos.y * 3.28084) + ' ft';
    const fwd2 = getForward();
    const hdg = (Math.atan2(fwd2.x, -fwd2.z) * 180 / Math.PI + 360) % 360;
    hudHdg.textContent = String(Math.round(hdg)).padStart(3, '0') + '°';

    updateAudio();
  }

  function updateCamera(dt) {
    const fwd = getForward();
    if (state.cameraMode === 0) {
      const behind = new Vector3(0, 3.0, 12.5).applyQuaternion(plane.quaternion).add(plane.position);
      camera.position.lerp(behind, Math.min(1, dt * 5.5));
      const look = plane.position.clone().addScaledVector(fwd, 14);
      look.y += 1.2;
      camera.lookAt(look);
    } else {
      const camOff = new Vector3(0, 1.05, 0.35).applyQuaternion(plane.quaternion).add(plane.position);
      camera.position.copy(camOff);
      const look = plane.position.clone().addScaledVector(fwd, 60);
      camera.lookAt(look);
    }
  }

  // message flash
  let msgTimer = null;
  function flashMsg(text) {
    msgEl.textContent = text;
    msgEl.classList.add('show');
    if (msgTimer) clearTimeout(msgTimer);
    msgTimer = setTimeout(() => msgEl.classList.remove('show'), 1400);
  }

  // ---------- Main loop ----------
  function animate() {
    requestAnimationFrame(animate);
    update();
    renderer.render(scene, camera);
  }

  window.addEventListener('resize', () => {
    camera.aspect = window.innerWidth / window.innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(window.innerWidth, window.innerHeight);
  });

  // initial
  spawnRing();
  hudScore.textContent = '0';
  camera.position.set(0, 6, 1265);
  camera.lookAt(0, 2, 1200);
  animate();
})();
