'use strict';
/**
 * 本地零编译预览服务（供本机桌面快捷方式秒开最新 web/ 源码，关窗 5 秒后自动退出）
 */
const http = require('http');
const fs = require('fs');
const path = require('path');
const net = require('net');
const { spawn, exec } = require('child_process');

const APP_DIR = path.resolve(__dirname, '..', 'web');
const START_PORT = 31337;
const MAX_TRIES = 60;
const IDLE_MS = 15 * 60 * 1000;
const BYE_GRACE_MS = 5000;
const PING_TIMEOUT_MS = 75000;

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.ico': 'image/x-icon'
};

const HEARTBEAT_SNIPPET =
  '<script>(function(){function p(){fetch("/__ping",{cache:"no-store"}).catch(function(){});}' +
  'p();setInterval(p,25000);window.addEventListener("beforeunload",function(){try{navigator.sendBeacon("/__bye");}catch(e){}});})();</script></body>';

let closeAt = 0;
let lastActivity = Date.now();
let lastPing = 0;

function findPort(port, done) {
  if (port >= START_PORT + MAX_TRIES) return done(new Error('No free port'));
  const probe = net.createServer();
  probe.once('error', () => findPort(port + 1, done));
  probe.once('listening', () => probe.close(() => done(null, port)));
  probe.listen(port, '127.0.0.1');
}

const server = http.createServer((req, res) => {
  lastActivity = Date.now();
  const url = (req.url || '/').split('?')[0];

  if (url === '/__ping') {
    lastPing = Date.now();
    res.writeHead(204).end();
    return;
  }
  if (url === '/__bye') {
    closeAt = Date.now() + BYE_GRACE_MS;
    res.writeHead(204).end();
    return;
  }
  if (closeAt) closeAt = 0;

  let rel = '/';
  try { rel = decodeURIComponent(url); } catch (e) { rel = '/'; }
  if (rel === '/' || rel === '') rel = '/index.html';

  const full = path.normalize(path.join(APP_DIR, rel));
  if (full !== APP_DIR && !full.startsWith(APP_DIR + path.sep)) {
    res.writeHead(403).end('Forbidden');
    return;
  }

  fs.readFile(full, (err, data) => {
    if (err) {
      res.writeHead(404).end('Not Found');
      return;
    }
    const ext = path.extname(full).toLowerCase();
    let body = data;
    if (rel === '/index.html') {
      body = Buffer.from(data.toString('utf8').replace('</body>', HEARTBEAT_SNIPPET), 'utf8');
    }
    res.writeHead(200, {
      'Content-Type': MIME[ext] || 'application/octet-stream',
      'Cache-Control': 'no-store'
    });
    res.end(body);
  });
});

const BROWSER_CANDIDATES = [
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
  process.env.LOCALAPPDATA ? path.join(process.env.LOCALAPPDATA, 'Google', 'Chrome', 'Application', 'chrome.exe') : ''
];

function openWindow(url) {
  if (process.env.CHORDLAB_NO_BROWSER === '1') return;
  for (const exe of BROWSER_CANDIDATES) {
    if (!exe || !fs.existsSync(exe)) continue;
    try {
      const child = spawn(exe, [
        '--app=' + url,
        '--window-size=1340,920',
        '--window-position=120,50',
        '--disable-features=Translate,msEdgeTranslate'
      ], { detached: true, stdio: 'ignore' });
      child.unref();
      return;
    } catch (e) {}
  }
  try { exec('start "" "' + url + '"'); } catch (e) {}
}

setInterval(() => {
  const now = Date.now();
  if ((closeAt && now >= closeAt) ||
      (lastPing && now - lastPing > PING_TIMEOUT_MS) ||
      (now - lastActivity > IDLE_MS)) {
    process.exit(0);
  }
}, 1000).unref();

findPort(START_PORT, (err, port) => {
  if (err) process.exit(1);
  server.listen(port, '127.0.0.1', () => {
    openWindow('http://127.0.0.1:' + port + '/');
  });
});
