/* 相关性和弦图：主图 / spearman / 相关对表 / 样式页 / 参数页 */
import fs from 'node:fs';

const PORT = 9222;
const URL_ = 'http://127.0.0.1:8848/#/figure/corr_chord';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const list = await (await fetch('http://127.0.0.1:' + PORT + '/json/list')).json();
const page = list.find((t) => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl);
let id = 0;
const waiting = new Map();
const send = (m, p) => new Promise((res, rej) => {
  const mid = ++id;
  waiting.set(mid, { res, rej });
  ws.send(JSON.stringify({ id: mid, method: m, params: p || {} }));
});
await new Promise((r) => { ws.onopen = r; });
const events = [];
ws.onmessage = (ev) => {
  const m = JSON.parse(ev.data);
  if (m.method === 'Runtime.exceptionThrown'
    || (m.method === 'Log.entryAdded' && m.params.entry.level === 'error')) events.push(m);
  if (m.id && waiting.has(m.id)) {
    const { res, rej } = waiting.get(m.id);
    waiting.delete(m.id);
    m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result);
  }
};
for (const m of ['Page.enable', 'Runtime.enable', 'Log.enable', 'Network.enable']) await send(m);
await send('Network.setCacheDisabled', { cacheDisabled: true });
await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false });

const ev = async (expr) => {
  const r = await send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails).slice(0, 300));
  return r.result.value;
};
async function shot(name) {
  const s = await send('Page.captureScreenshot', { format: 'png' });
  fs.writeFileSync('D:/kunai_npu/_outputs/' + name + '.png', Buffer.from(s.data, 'base64'));
  console.log('截图 →', name);
}

await send('Page.navigate', { url: 'about:blank' });
await sleep(300);
await send('Page.navigate', { url: URL_ + '?t=' + Date.now() });
await sleep(3000);
await shot('corr_01_main');

/* 相关对表格 */
await ev(`(() => { const b = document.querySelector('[data-fig="table"]'); if (b) b.click(); return 1; })()`);
await sleep(500);
await shot('corr_03_table');

/* 切 spearman */
await ev(`(() => {
  const b = document.querySelector('[data-fig="chart"]'); if (b) b.click();
  const tab = [...document.querySelectorAll('.tk-tab')].find(x => x.textContent.trim() === '参数');
  if (tab) tab.click();
  return 1;
})()`);
await sleep(400);
await ev(`(() => {
  const s = document.querySelector('[data-bind="params.method"]');
  s.value = 'spearman'; s.dispatchEvent(new Event('change', { bubbles: true }));
  return 1;
})()`);
await sleep(800);
console.log('[spearman] ' + await ev(`(document.getElementById('tk-status')||{}).textContent`));
await shot('corr_04_spearman');

/* 样式页 */
await ev(`(() => { const b = [...document.querySelectorAll('.tk-tab')].find(x => x.textContent.trim() === '样式'); if (b) b.click(); return 1; })()`);
await sleep(500);
await shot('corr_05_style');

/* 参数页 */
await ev(`(() => { const b = [...document.querySelectorAll('.tk-tab')].find(x => x.textContent.trim() === '参数'); if (b) b.click(); return 1; })()`);
await sleep(400);
await shot('corr_06_params');

console.log(events.length ? '控制台异常：' + JSON.stringify(events).slice(0, 400) : '控制台无异常');
ws.close();
