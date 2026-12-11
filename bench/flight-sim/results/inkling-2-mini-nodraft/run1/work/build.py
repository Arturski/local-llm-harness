#!/usr/bin/env python3
"""Inline three.js (from /root/lib/js/three) + sim.js into a single
self-contained sim.html. No server needed — open it in a browser."""
import pathlib

ROOT = pathlib.Path('/root/sim')
THREE = pathlib.Path('/root/lib/js/three')

core = (THREE / 'three.core.js').read_text()
module = (THREE / 'three.module.js').read_text()

# strip core export line(s) from core
core_lines = []
for ln in core.splitlines():
    s = ln.strip()
    if s.startswith('export {') or s.startswith('export {') :
        continue
    core_lines.append(ln)
core_src = '\n'.join(core_lines)

# strip import/export-from-core lines from three.module.js
mod_lines = []
for ln in module.splitlines():
    s = ln.strip()
    if (s.startswith('import {') and "from './three.core.js'" in s):
        continue
    if (s.startswith('export {') and "from './three.core.js'" in s):
        continue
    mod_lines.append(ln)
module_src = '\n'.join(mod_lines)

sim = (ROOT / 'sim.js').read_text()

html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Plane Sim</title>
<style>
  :root {{ color-scheme: dark; }}
  * {{ box-sizing: border-box; }}
  html, body {{ margin: 0; height: 100%; overflow: hidden; background: #0b1220; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
  #c {{ display: block; width: 100%; height: 100%; cursor: crosshair; }}
  .panel {{ position: fixed; background: rgba(10, 18, 32, 0.62); border: 1px solid rgba(255,255,255,0.14); border-radius: 10px; backdrop-filter: blur(6px); color: #eaf2ff; padding: 10px 14px; pointer-events: none; }}
  #hud {{ left: 14px; bottom: 14px; display: flex; gap: 18px; font-size: 15px; }}
  #hud .fld {{ display: flex; flex-direction: column; align-items: center; min-width: 64px; }}
  #hud .lbl {{ font-size: 10px; letter-spacing: 0.12em; opacity: 0.65; }}
  #hud .val {{ font-size: 20px; font-weight: 700; }}
  #hint {{ top: 14px; left: 14px; font-size: 12px; line-height: 1.7; opacity: 0.9; transition: opacity 1.2s; }}
  #hint b {{ color: #ffd166; }}
  #msg {{ position: fixed; top: 18%; left: 50%; transform: translateX(-50%) scale(0.8); background: rgba(255, 201, 77, 0.15); border: 1px solid rgba(255,201,77,0.6); color: #ffd166; font-size: 28px; font-weight: 700; padding: 10px 26px; border-radius: 14px; opacity: 0; pointer-events: none; transition: opacity 0.25s, transform 0.25s; text-shadow: 0 2px 8px rgba(0,0,0,0.5); }}
  #msg.show {{ opacity: 1; transform: translateX(-50%) scale(1); }}
  .overlay {{ position: fixed; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 14px; background: radial-gradient(ellipse at center, rgba(8,14,26,0.45), rgba(8,14,26,0.82)); color: #eaf2ff; text-align: center; z-index: 10; }}
  .start-title {{ font-size: 52px; font-weight: 800; letter-spacing: 0.06em; text-shadow: 0 4px 24px rgba(0,0,0,0.6); }}
  .start-sub {{ font-size: 17px; opacity: 0.85; line-height: 1.8; max-width: 640px; }}
  .start-sub b {{ color: #ffd166; }}
  #crash {{ display: none; }}
  #crash-text {{ font-size: 24px; font-weight: 700; color: #ff6b5e; text-shadow: 0 3px 16px rgba(0,0,0,0.7); max-width: 720px; padding: 0 20px; }}
  #crash .crash-sub {{ font-size: 15px; opacity: 0.8; }}
</style>
</head>
<body>
<canvas id="c"></canvas>

<div id="hint" class="panel">
  <b>W/S</b> throttle &nbsp; <b>Mouse</b> or <b>Arrows</b> steer &nbsp; <b>C</b> camera &nbsp; <b>M</b> sound &nbsp; <b>R</b> restart
</div>
<div id="hud" class="panel">
  <div class="fld"><span class="lbl">SPEED</span><span class="val" id="h-spd">0 kt</span></div>
  <div class="fld"><span class="lbl">ALTITUDE</span><span class="val" id="h-alt">0 ft</span></div>
  <div class="fld"><span class="lbl">HEADING</span><span class="val" id="h-hdg">000°</span></div>
  <div class="fld"><span class="lbl">RINGS</span><span class="val" id="h-score">0</span></div>
</div>
<div id="msg"></div>

<div id="start" class="overlay">
  <div class="start-title">PLANE SIM</div>
  <div class="start-sub">
    <b>Click to fly</b> — W/S throttle, mouse or arrow keys to steer.<br>
    Take off, thread the golden rings, don't clip the hills.<br>
    <span style="opacity:.7">C switches camera &nbsp; M mutes &nbsp; R restarts</span>
  </div>
</div>
<div id="crash" class="overlay">
  <div id="crash-text"></div>
  <div class="crash-sub"><b>Press R</b> or click to fly again</div>
</div>

<script type="module">
{core_src}

{module_src}

{sim}
</script>
</body>
</html>
"""

out = ROOT / 'sim.html'
out.write_text(html)
print(f'Wrote {out} ({len(html)/1024:.0f} KB)')
