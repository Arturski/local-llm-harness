#!/usr/bin/env node
/**
 * Simple local HTTP server for the flight simulator
 * Run: node flight-sim-server.js
 * Open: http://localhost:8080
 */

const http = require('http');
const fs = require('fs');
const path = require('path');
const THREE_BASE = path.join(process.env.HOME, 'lib', 'js', 'three');

const PORT = 8080;
const MIME_TYPES = {
  '.html': 'text/html',
  '.js': 'application/javascript',
  '.css': 'text/css',
  '.json': 'application/json',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.svg': 'image/svg+xml',
};

function serveFile(filePath) {
  return new Promise((resolve, reject) => {
    fs.readFile(filePath, (err, data) => {
      if (err) reject(err);
      else resolve({ data, ext: path.extname(filePath) });
    });
  });
}

const server = http.createServer(async (req, res) => {
  try {
    let urlPath = req.url.split('?')[0]; // strip query params
    
    // Redirect / to /flight-sim.html
    if (urlPath === '/') {
      urlPath = '/flight-sim.html';
    }
    
    // Serve the HTML file from current directory
    const htmlExt = path.extname(urlPath);
    if (htmlExt === '.html') {
      const filePath = path.join(__dirname, urlPath);
      const { data } = await serveFile(filePath);
      res.writeHead(200, { 'Content-Type': MIME_TYPES[htmlExt] || 'text/html' });
      res.end(data);
      return;
    }
    
    // All other requests -> Three.js base directory
    let threePath = path.join(THREE_BASE, urlPath);
    if (!fs.existsSync(threePath)) {
      // Try with index.js for bare specifiers like /three/addons/controls/OrbitControls.js
      const addonIndex = path.join(path.dirname(threePath), 'index.js');
      if (fs.existsSync(addonIndex) && urlPath.endsWith('/')) {
        threePath = path.join(THREE_BASE, 'index.js');
      } else {
        res.writeHead(404);
        res.end('Not found: ' + req.url);
        return;
      }
    }
    
    const { data, ext } = await serveFile(threePath);
    res.writeHead(200, { 
      'Content-Type': MIME_TYPES[ext] || 'application/javascript',
      'Cache-Control': 'no-cache'
    });
    res.end(data);
  } catch (err) {
    console.error(err.message);
    res.writeHead(500);
    res.end('Server error');
  }
});

server.listen(PORT, () => {
  console.log(`\n  ✈️  Flight Simulator running at http://localhost:${PORT}\n`);
  console.log(`  Press Ctrl+C to stop\n`);
});
