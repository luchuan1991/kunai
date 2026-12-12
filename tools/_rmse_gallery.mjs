/* 图库里找 rmse_perm 卡片并截图（确认缩略图与文案正常）
 * 用法：node tools/_rmse_gallery.mjs
 */
import fs from 'node:fs';
const PORT = 9222;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const list = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
const page = list.find((t) => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl);
let id = 0;
const waiting = new Map();
const send = (method, params) => new Promise((res, rej) => {
  const mid = ++id; waiting.set(mid, { res, rej });
  ws.send(JSON.stringify({ id: mid, method, params: params || {} }));
});
await new Promise((r) => { ws.onopen = r; });
ws.onmessage = (ev) => {
  const m = JSON.parse(ev.data);
  if (m.id && waiting.has(m.id)) {
    const { res, rej } = waiting.get(m.id); waiting.delete(m.id);
    m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result);
  }
};
for (const m of ['Page.enable', 'Runtime.enable', 'Network.enable']) await send(m);
await send('Network.setCacheDisabled', { cacheDisabled: true });
await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
const ev = async (expr) => {
  const r = await send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails).slice(0, 300));
  return r.result.value;
};
await send('Page.navigate', { url: 'about:blank' });
await sleep(300);
await send('Page.navigate', { url: 'http://127.0.0.1:8848/#/figures?t=' + Date.now() });
await sleep(2500);
const info = await ev(`(() => {
  const cats = [...document.querySelectorAll('.figcat')].map(x => x.textContent.trim());
  const ml = [...document.querySelectorAll('.figcat')].find(x => /机器学习/.test(x.textContent));
  if (ml) ml.click();
  return JSON.stringify({ cats: cats.slice(0, 12), clicked: !!ml });
})()`);
console.log('分类：', info);
await sleep(800);
const found = await ev(`(() => {
  const cards = [...document.querySelectorAll('a,div')].filter(x => x.textContent.includes('RMSE 置换法'));
  const card = cards.find(x => x.querySelector('svg') || /barh|thumb/.test(x.className));
  if (card) card.scrollIntoView({block:'center'});
  return JSON.stringify({ n: cards.length, scrolled: !!card, cls: card ? card.className : '' });
})()`);
console.log('定位卡片：', found);
await sleep(600);
const s = await send('Page.captureScreenshot', { format: 'png' });
fs.writeFileSync('D:/kunai_npu/_outputs/rmse_00_gallery.png', Buffer.from(s.data, 'base64'));
console.log('截图 → rmse_00_gallery.png');
ws.close();
