# ✈️ Flight Simulator

A fully local, offline-capable 3D flight simulator built with Three.js.

## Launch

```bash
cd /root/sim
node flight-sim-server.js
```

Then open **http://localhost:8080** in your browser.

## Controls

| Key | Action |
|-----|--------|
| W / S | Pitch down / up (nose forward/back) |
| A / D | Roll left / right |
| Q / E | Yaw left / right |
| T / G | Throttle up / down |
| C | Cycle camera view (chase → cockpit → overhead) |
| R | Reset aircraft after crash |

## Features

- Realistic flight physics (lift, stall, drag)
- Procedural terrain with mountains and snow caps
- Ocean with wave animation
- Dynamic clouds
- HUD with altitude, speed, heading, pitch, bank angle & G-meter
- Compass display
- Top-down minimap
- Three camera modes
