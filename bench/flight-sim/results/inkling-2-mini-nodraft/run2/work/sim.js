import * as THREE from 'three';

// ---------- helpers ----------
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const smoothstep = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const lerp = (a, b, t) => a + (b - a) * t;

function hash2(ix, iz) {
  let n = (ix * 374761393 + iz * 668265263) | 0;
  n = Math.imul(n ^ (n >>> 13), 1274126177);
  n = (n ^ (n >>> 16)) >>> 0;
  return n / 4294967295;
}
function vnoise(x, z) {
  const ix = Math.floor(x), iz = Math.floor(z);
  const fx = x - ix, fz = z - iz;
  const a = hash2(ix, iz), b = hash2(ix + 1, iz), c = hash2(ix, iz + 1), d = hash2(ix + 1, iz + 1);
  const ux = fx * fx * (3 - 2 * fx), uz = fz * fz * (3 - 2 * fz);
  return a + (b - a) * ux + (c - a) * uz + (a - b - c + d) * ux * uz;
}
function fbm(x, z) {
  let v = 0, amp = 0.5, f = 1;
  for (let i = 0; i < 4; i++) { v += amp * vnoise(x * f, z * f); f *= 2.13; amp *= 0.5; }
  return v;
}

// corridor (runway strip) center z=-50, half-width 130, half-length 800
function heightAt(x, z) {
  let h = (fbm(x * 0.00065, z * 0.00065) - 0.45) * 340;
  const d = Math.hypot(x, z);
  h += smoothstep(5200, 7800, d) * 430 * (0.35 + 0.65 * fbm(x * 0.0012 + 7.3, z * 0.0012 + 2.9));
  const dx = Math.max(Math.abs(x) - 130, 0);
  const dz = Math.max(Math.abs(z + 50) - 800, 0);
  const corridorDist = Math.max(dx, dz);
  h *= smoothstep(0, 900, corridorDist);
  return h;
}

// ---------- renderer / scene ----------
const app = document.getElementById('app');
const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.setSize(innerWidth, innerHeight);
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.1;
app.appendChild(renderer.domElement);

const scene = new THREE.Scene();
const HORIZON_COLOR = new THREE.Color(0xbfd9ec);
scene.fog = new THREE.Fog(HORIZON_COLOR, 1800, 10500);

const camera = new THREE.PerspectiveCamera(62, innerWidth / innerHeight, 0.5, 30000);
camera.position.set(0, 12, 30);

// sky dome
const sky = new THREE.Mesh(
  new THREE.SphereGeometry(14000, 32, 16),
  new THREE.ShaderMaterial({
    side: THREE.BackSide,
    depthWrite: false,
    fog: false,
    uniforms: {
      top: { value: new THREE.Color(0x2e5fa3) },
      horizon: { value: HORIZON_COLOR },
      sunDir: { value: new THREE.Vector3(0.45, 0.55, 0.35).normalize() },
    },
    vertexShader: `varying vec3 vDir; void main(){ vDir = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }`,
    fragmentShader: `
      uniform vec3 top; uniform vec3 horizon; uniform vec3 sunDir; varying vec3 vDir;
      void main(){
        float t = clamp(vDir.y, 0.0, 1.0);
        vec3 col = mix(horizon, top, pow(t, 0.55));
        float s = max(dot(normalize(vDir), normalize(sunDir)), 0.0);
        col += vec3(1.0, 0.85, 0.6) * pow(s, 350.0) * 1.2;
        col += vec3(1.0, 0.8, 0.55) * pow(s, 8.0) * 0.12;
        gl_FragColor = vec4(col, 1.0);
      }`,
  })
);
scene.add(sky);

// lights
const hemi = new THREE.HemisphereLight(0xcfe4ff, 0x4a5a3a, 0.85);
scene.add(hemi);
const sun = new THREE.DirectionalLight(0xfff2dd, 2.4);
sun.position.set(4500, 6500, 3500);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
sun.shadow.camera.left = -90; sun.shadow.camera.right = 90;
sun.shadow.camera.top = 90; sun.shadow.camera.bottom = -90;
sun.shadow.camera.near = 100; sun.shadow.camera.far = 20000;
sun.shadow.bias = -0.0004;
scene.add(sun); scene.add(sun.target);

// ---------- terrain ----------
const SIZE = 16000, SEG = 170;
const tGeo = new THREE.PlaneGeometry(SIZE, SIZE, SEG, SEG);
tGeo.rotateX(-Math.PI / 2);
{
  const pos = tGeo.attributes.position;
  const colors = new Float32Array(pos.count * 3);
  const c = new THREE.Color();
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i), z = pos.getZ(i);
    const h = heightAt(x, z);
    pos.setY(i, h);
    const v = vnoise(x * 0.004 + 31, z * 0.004 + 17) * 0.14;
    if (h < -8) c.setHex(0x5b6b4a);                       // underwater bed (mostly hidden)
    else if (h < -3) c.setHex(0xcfc089);                  // shore
    else if (h < 55) c.setHex(0x4d7c3a).lerp(new THREE.Color(0x3c6330), v * 3);
    else if (h < 130) c.setHex(0x35582f);                 // forest
    else if (h < 210) c.setHex(0x6f6a63).lerp(new THREE.Color(0x55504a), v * 3);
    else c.setHex(0xe8edf2);                              // snow
    c.offsetHSL(0, 0, (v - 0.07) * 0.35);
    colors[i * 3] = c.r; colors[i * 3 + 1] = c.g; colors[i * 3 + 2] = c.b;
  }
  tGeo.setAttribute('color', new THREE.BufferAttribute(colors, 3));
  tGeo.computeVertexNormals();
}
const terrain = new THREE.Mesh(tGeo, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 1, metalness: 0 }));
terrain.receiveShadow = true;
scene.add(terrain);

// water
const water = new THREE.Mesh(
  new THREE.PlaneGeometry(SIZE * 1.4, SIZE * 1.4),
  new THREE.MeshPhongMaterial({ color: 0x2e6b9e, transparent: true, opacity: 0.82, shininess: 140, specular: 0x88bbdd })
);
water.rotation.x = -Math.PI / 2;
water.position.y = -8;
scene.add(water);

// ---------- runway & airport ----------
const runway = new THREE.Group();
const strip = new THREE.Mesh(
  new THREE.PlaneGeometry(80, 1600),
  new THREE.MeshStandardMaterial({ color: 0x33373d, roughness: 0.95 })
);
strip.rotation.x = -Math.PI / 2;
strip.position.set(0, 0.25, -50);
strip.receiveShadow = true;
runway.add(strip);

const markMat = new THREE.MeshBasicMaterial({ color: 0xf5f5f0 });
for (let z = -780; z <= 680; z += 90) {
  const dash = new THREE.Mesh(new THREE.PlaneGeometry(3.5, 34), markMat);
  dash.rotation.x = -Math.PI / 2;
  dash.position.set(0, 0.32, z);
  runway.add(dash);
}
for (const end of [-820, 720]) {
  for (let i = -2; i <= 2; i++) {
    const stripe = new THREE.Mesh(new THREE.PlaneGeometry(8, 46), markMat);
    stripe.rotation.x = -Math.PI / 2;
    stripe.position.set(i * 14, 0.32, end);
    runway.add(stripe);
  }
}
for (const side of [-1, 1]) {
  const edge = new THREE.Mesh(new THREE.PlaneGeometry(2.5, 1600), markMat);
  edge.rotation.x = -Math.PI / 2;
  edge.position.set(side * 38, 0.32, -50);
  runway.add(edge);
}
// runway edge lights
const lightGeo = new THREE.SphereGeometry(1.3, 8, 6);
const lightMat = new THREE.MeshBasicMaterial({ color: 0xffd27a });
const lightInst = new THREE.InstancedMesh(lightGeo, lightMat, 46);
{
  const m = new THREE.Matrix4();
  let idx = 0;
  for (let i = 0; i < 23; i++) {
    const z = -800 + i * 70;
    for (const side of [-1, 1]) {
      m.setPosition(side * 44, 0.8, z);
      lightInst.setMatrixAt(idx++, m);
    }
  }
  lightInst.count = idx;
}
runway.add(lightInst);
scene.add(runway);

// hangar + tower
const hangarMat = new THREE.MeshStandardMaterial({ color: 0x8a4a3a, roughness: 0.8 });
const hangar = new THREE.Mesh(new THREE.BoxGeometry(70, 26, 52), hangarMat);
hangar.position.set(-230, 13, 320); hangar.castShadow = true;
const hangarRoof = new THREE.Mesh(new THREE.CylinderGeometry(26, 26, 70, 3, 1), new THREE.MeshStandardMaterial({ color: 0x5c352a, roughness: 0.8 }));
hangarRoof.rotation.z = Math.PI / 2; hangarRoof.rotation.y = Math.PI / 2;
hangarRoof.scale.set(1, 1, 0.55);
hangarRoof.position.set(-230, 26, 320);
hangarRoof.castShadow = true;
scene.add(hangar, hangarRoof);

const tower = new THREE.Group();
const towerBase = new THREE.Mesh(new THREE.CylinderGeometry(4, 5.5, 44, 12), new THREE.MeshStandardMaterial({ color: 0xd8d4cc, roughness: 0.7 }));
towerBase.position.y = 22; towerBase.castShadow = true;
const towerTop = new THREE.Mesh(new THREE.CylinderGeometry(9, 7.5, 6, 12), new THREE.MeshStandardMaterial({ color: 0x2c3e50, roughness: 0.4, metalness: 0.4 }));
towerTop.position.y = 47; towerTop.castShadow = true;
tower.add(towerBase, towerTop);
tower.position.set(215, 0, 380);
scene.add(tower);

// ---------- clouds ----------
const cloudGroup = new THREE.Group();
const cloudMat = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 1, transparent: true, opacity: 0.92 });
const clouds = [];
for (let i = 0; i < 22; i++) {
  const cl = new THREE.Group();
  const n = 4 + Math.floor(Math.random() * 3);
  for (let j = 0; j < n; j++) {
    const r = 26 + Math.random() * 42;
    const s = new THREE.Mesh(new THREE.SphereGeometry(r, 12, 10), cloudMat);
    s.position.set((j - n / 2) * 34 + (Math.random() - 0.5) * 22, (Math.random() - 0.5) * 14, (Math.random() - 0.5) * 30);
    s.scale.y = 0.55;
    cl.add(s);
  }
  const ang = Math.random() * Math.PI * 2, dist = 800 + Math.random() * 7000;
  cl.position.set(Math.cos(ang) * dist, 320 + Math.random() * 380, Math.sin(ang) * dist);
  clouds.push(cl);
  cloudGroup.add(cl);
}
scene.add(cloudGroup);

// ---------- the plane ----------
const plane = new THREE.Group();
const white = new THREE.MeshStandardMaterial({ color: 0xf1f3f7, roughness: 0.45, metalness: 0.25 });
const red = new THREE.MeshStandardMaterial({ color: 0xd43a2f, roughness: 0.5, metalness: 0.2 });
const gray = new THREE.MeshStandardMaterial({ color: 0x3a3f46, roughness: 0.5, metalness: 0.5 });

const fuselage = new THREE.Mesh(new THREE.CylinderGeometry(1.05, 0.85, 10.5, 18), white);
fuselage.rotation.x = Math.PI / 2; fuselage.position.z = 0.4;
const nose = new THREE.Mesh(new THREE.ConeGeometry(1.05, 3.2, 18), red);
nose.rotation.x = -Math.PI / 2; nose.position.z = -6.35;
const tailCone = new THREE.Mesh(new THREE.ConeGeometry(0.85, 3.4, 14), white);
tailCone.rotation.x = Math.PI / 2; tailCone.position.z = 7.35;
const wing = new THREE.Mesh(new THREE.BoxGeometry(15.5, 0.32, 3.1), white);
wing.position.set(0, 0.1, -0.9);
const wingLTip = new THREE.Mesh(new THREE.BoxGeometry(1.2, 0.28, 2.4), red); wingLTip.position.set(-7.6, 0.1, -0.9);
const wingRTip = wingLTip.clone(); wingRTip.position.x = 7.6;
const vStab = new THREE.Mesh(new THREE.BoxGeometry(0.3, 2.9, 2.3), red);
vStab.position.set(0, 2.0, 6.2);
const hStab = new THREE.Mesh(new THREE.BoxGeometry(5.6, 0.26, 1.7), white);
hStab.position.set(0, 1.15, 6.3);
const engineGeo = new THREE.CylinderGeometry(0.55, 0.55, 2.9, 12);
const engineL = new THREE.Mesh(engineGeo, gray);
engineL.rotation.x = Math.PI / 2; engineL.position.set(-3.2, -0.72, -1.35);
const engineR = engineL.clone(); engineR.position.x = 3.2;
const canopy = new THREE.Mesh(
  new THREE.SphereGeometry(0.92, 16, 12),
  new THREE.MeshPhongMaterial({ color: 0x6fb7d9, transparent: true, opacity: 0.65, shininess: 180 })
);
canopy.scale.set(1, 0.68, 1.9); canopy.position.set(0, 1.05, -2.7);

plane.add(fuselage, nose, tailCone, wing, wingLTip, wingRTip, vStab, hStab, engineL, engineR, canopy);
plane.traverse(o => { if (o.isMesh) { o.castShadow = true; } });
scene.add(plane);

// ---------- state ----------
const STATE = { GROUND: 'ground', AIR: 'air', LANDED: 'landed', CRASHED: 'crashed' };
const planeState = {
  mode: STATE.GROUND,
  pos: new THREE.Vector3(0, 1.5, 640),
  heading: 0,            // 0 => forward = (0,0,-1) north
  pitch: 0, roll: 0,
  speed: 0, throttle: 0,
  vertSpeed: 0,
};
const RUNWAY = { z0: -820, z1: 720, halfWidth: 44 };
const LIFTOFF = 46, STALL = 27;

const keys = {};
addEventListener('keydown', e => {
  keys[e.code] = true;
  if (['ArrowUp','ArrowDown','ArrowLeft','ArrowRight','Space'].includes(e.code)) e.preventDefault();
  if (e.code === 'KeyR') resetPlane();
  if (e.code === 'KeyM') toggleMute();
  if (e.code === 'KeyH') document.getElementById('help').classList.toggle('hidden');
  initAudio();
});
addEventListener('keyup', e => { keys[e.code] = false; });

function resetPlane() {
  planeState.mode = STATE.GROUND;
  planeState.pos.set(0, 1.5, 640);
  planeState.heading = 0; planeState.pitch = 0; planeState.roll = 0;
  planeState.speed = 0; planeState.throttle = 0; planeState.vertSpeed = 0;
  setMessage('');
}
function setMessage(html) { document.getElementById('msg').innerHTML = html; }

// ---------- audio (tiny engine hum) ----------
let audioCtx = null, osc = null, oscGain = null, muted = false;
function initAudio() {
  if (audioCtx) return;
  try {
    audioCtx = new (window.AudioContext || window.webkitAudioContext)();
    osc = audioCtx.createOscillator(); osc.type = 'sawtooth'; osc.frequency.value = 55;
    const lp = audioCtx.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.value = 420;
    oscGain = audioCtx.createGain(); oscGain.gain.value = 0.0;
    osc.connect(lp); lp.connect(oscGain); oscGain.connect(audioCtx.destination);
    osc.start();
  } catch (e) { audioCtx = null; }
}
function toggleMute() { muted = !muted; if (oscGain) oscGain.gain.value = 0; }

// ---------- HUD refs ----------
const el = id => document.getElementById(id);
const hudSpeed = el('hud-speed'), hudAlt = el('hud-alt'), hudVs = el('hud-vs'),
      hudHdg = el('hud-hdg'), hudMode = el('hud-mode'), throttleBar = el('throttle-bar'),
      horizon = el('att-horizon'), stallWarn = el('stall-warn');

// ---------- physics ----------
function update(dt) {
  const p = planeState;
  const inPitch = (keys.ArrowUp ? 1 : 0) + (keys.ArrowDown ? -1 : 0);
  const inRoll = (keys.ArrowLeft ? -1 : 0) + (keys.ArrowRight ? 1 : 0);
  const thUp = keys.KeyW ? 1 : 0, thDn = keys.KeyS ? 1 : 0;

  if (p.mode === STATE.GROUND) {
    p.throttle = clamp(p.throttle + (thUp * 0.35 - thDn * 0.6) * dt, 0, 1);
    const target = p.throttle * 92;
    p.speed += (target - p.speed) * (p.throttle > 0.02 ? 0.2 : 0.35) * dt;
    if (p.throttle === 0 && p.speed > 0) p.speed = Math.max(0, p.speed - 7 * dt);
    p.roll = 0; p.vertSpeed = 0;
    // heading stays on runway; roll ignored
    p.pos.z += -p.speed * dt;   // nose = -Z (heading 0)
    p.pos.y = 1.5;
    if (p.speed > LIFTOFF && inPitch > 0) {
      p.mode = STATE.AIR;
      p.pitch = 0.12;
    }
  } else if (p.mode === STATE.AIR) {
    p.throttle = clamp(p.throttle + (thUp * 0.35 - thDn * 0.6) * dt, 0, 1);
    const target = 18 + p.throttle * 92;
    p.speed += (target - p.speed) * 0.3 * dt;

    p.pitch += inPitch * 0.55 * dt;
    if (inPitch === 0) p.pitch = lerp(p.pitch, 0.02, 0.35 * dt);
    p.pitch = clamp(p.pitch, -0.5, 0.62);

    p.roll += inRoll * 1.9 * dt;
    if (inRoll === 0) p.roll = lerp(p.roll, 0, 1.6 * dt);
    p.roll = clamp(p.roll, -1.05, 1.05);

    // stall: nose drops, extra sink
    if (p.speed < STALL) {
      p.pitch -= (STALL - p.speed) * 0.055 * dt;
      p.pitch = clamp(p.pitch, -0.5, 0.62);
    }

    const turnRate = p.roll * 0.62 * clamp(p.speed / 55, 0.25, 1.6);
    p.heading -= turnRate * dt;

    p.vertSpeed = Math.sin(p.pitch) * p.speed * 0.92 - (p.speed < STALL ? 9 : 0);

    const f = { x: -Math.sin(p.heading), z: -Math.cos(p.heading) };
    p.pos.x += f.x * Math.cos(p.pitch) * p.speed * dt;
    p.pos.z += f.z * Math.cos(p.pitch) * p.speed * dt;
    p.pos.y += p.vertSpeed * dt;

    // terrain contact
    const ground = heightAt(p.pos.x, p.pos.z);
    if (p.pos.y <= ground + 1.5) {
      const onRunway =
        Math.abs(p.pos.x) < RUNWAY.halfWidth &&
        p.pos.z > RUNWAY.z0 && p.pos.z < RUNWAY.z1 &&
        p.vertSpeed > -16 && p.speed > 28;
      if (onRunway) {
        p.mode = STATE.LANDED;
        p.pos.y = 1.5;
        p.pitch = 0; p.roll = 0; p.vertSpeed = 0;
        setMessage('<b>LANDED!</b><span>Press R to fly again</span>');
      } else {
        p.mode = STATE.CRASHED;
        p.pos.y = ground + 1.5;
        setMessage('<b>CRASHED!</b><span>Press R to restart</span>');
      }
    }
  } else {
    // LANDED or CRASHED — parked
    if (p.mode === STATE.LANDED) {
      p.speed = Math.max(0, p.speed - 14 * dt);
      p.pos.z += -p.speed * dt;
      p.vertSpeed = 0;
    }
  }

  // clouds drift
  for (const cl of clouds) {
    cl.position.x += dt * 6;
    if (cl.position.x > 9500) cl.position.x = -9500;
  }

  // ---- apply transforms ----
  plane.position.copy(p.pos);
  plane.rotation.order = 'YXZ';
  plane.rotation.y = p.heading;
  plane.rotation.x = p.pitch;
  plane.rotation.z = -p.roll;
  if (p.mode === STATE.CRASHED) plane.rotation.x += 0.5;

  // keep sun shadow box around plane
  sun.position.set(p.pos.x + 4500, p.pos.y + 6500, p.pos.z + 3500);
  sun.target.position.copy(p.pos);

  // camera chase
  const f = { x: -Math.sin(p.heading), z: -Math.cos(p.heading) };
  const desired = new THREE.Vector3(
    p.pos.x - f.x * 30 + Math.sin(p.roll) * -4,
    p.pos.y + 9,
    p.pos.z - f.z * 30
  );
  camera.position.lerp(desired, 1 - Math.exp(-dt * 4.5));
  camera.lookAt(p.pos.x + f.x * 26, p.pos.y + 2.5, p.pos.z + f.z * 26);

  // ---- HUD ----
  const altFt = Math.max(0, (p.pos.y - 1.5) * 3.28);
  hudAlt.textContent = Math.round(altFt) + ' ft';
  hudSpeed.textContent = Math.round(p.speed * 1.9) + ' kts';
  hudVs.textContent = (p.vertSpeed >= 0 ? '+' : '') + Math.round(p.vertSpeed * 3.28 * 60 / 2) + ' fpm';
  const hdgDeg = ((THREE.MathUtils.radToDeg(p.heading) % 360) + 360) % 360;
  hudHdg.textContent = String(Math.round(hdgDeg)).padStart(3, '0') + '°';
  hudMode.textContent = p.mode.toUpperCase();
  throttleBar.style.width = Math.round(p.throttle * 100) + '%';
  horizon.style.transform = `rotate(${-p.roll}rad) translateY(${clamp(p.pitch, -0.5, 0.62) * 90}px)`;
  stallWarn.classList.toggle('hidden', !(p.mode === STATE.AIR && p.speed < STALL + 3));

  // engine audio
  if (osc && oscGain && !muted) {
    osc.frequency.value = 55 + p.throttle * 95;
    oscGain.gain.value = 0.025 + p.throttle * 0.05;
  } else if (oscGain) { oscGain.gain.value = 0; }
}

// ---------- loop ----------
const clock = new THREE.Clock();
function animate() {
  requestAnimationFrame(animate);
  const dt = Math.min(clock.getDelta(), 0.05);
  update(dt);
  renderer.render(scene, camera);
}
animate();

addEventListener('resize', () => {
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight);
});
