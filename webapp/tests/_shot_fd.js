'use strict';
const http = require('http');
const fs = require('fs');
const { spawn } = require('child_process');

const [base, token, hash, out, w, h] = process.argv.slice(2);
const port = 9471;
const edge = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
const child = spawn(edge, [
  '--headless=new', '--disable-gpu', '--hide-scrollbars',
  '--remote-debugging-port=' + port,
  '--window-size=' + (w || 1440) + ',' + (h || 1100),
  '--user-data-dir=' + require('path').resolve(__dirname, '..', '..', '_data', 'edge_fd'),
  'about:blank',
], { stdio: 'ignore' });

const get = (p) => new Promise((res, rej) => {
  http.get({ host: '127.0.0.1', port, path: p }, (r) => {
    let b = '';
    r.on('data', (d) => { b += d; });
    r.on('end', () => { try { res(JSON.parse(b)); } catch (e) { rej(e); } });
  }).on('error', rej);
});
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

(async () => {
  let tabs = null;
  for (let i = 0; i < 50; i++) {
    try { tabs = await get('/json/list'); if (tabs && tabs.length) break; } catch (e) { /* 等 */ }
    await sleep(300);
  }
  if (!tabs) throw new Error('连不上 DevTools');
  const sock = new WebSocket(tabs[0].webSocketDebuggerUrl);
  let id = 0;
  const pending = new Map();
  sock.addEventListener('message', (ev) => {
    const d = JSON.parse(ev.data);
    if (d.id && pending.has(d.id)) { pending.get(d.id)(d); pending.delete(d.id); }
  });
  const send = (m, p) => new Promise((r) => {
    id += 1; pending.set(id, r);
    sock.send(JSON.stringify({ id, method: m, params: p || {} }));
  });
  await new Promise((r) => sock.addEventListener('open', r));
  await send('Network.enable');
  await send('Network.setCookie', { name: 'kunai_session', value: token, domain: '127.0.0.1', path: '/' });
  await send('Page.enable');
  await send('Page.navigate', { url: base + '/#' + hash.replace(/^#/, '') });
  await sleep(7000);
  if (process.env.CLICK) {
    const r = await send('Runtime.evaluate', { expression:
      '(function(){var e=document.querySelector(' + JSON.stringify(process.env.CLICK) + ');'
      + 'if(e){e.click();return 1}return 0})()', returnByValue: true });
    console.log('click', JSON.stringify(r.result));
    await sleep(2500);
  }
  const shot = await send('Page.captureScreenshot', { format: 'png' });
  fs.writeFileSync(out, Buffer.from(shot.result.data, 'base64'));
  console.log('shot ok ' + out);
  sock.close();
  child.kill();
  process.exit(0);
})().catch((e) => {
  console.error('fail: ' + (e && e.message));
  try { child.kill(); } catch (x) { /* 忽略 */ }
  process.exit(1);
});
