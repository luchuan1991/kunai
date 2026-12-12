/* Kmeans 卡片逐状态截图：图1/图2/表/图形设置/改 k/不标准化 */
import fs from 'node:fs';

const PORT = 9222;
const URL_ = 'http://127.0.0.1:8848/#/figure/kmeans';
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
  if (m.method === 'Log.entryAdded' || m.method === 'Runtime.exceptionThrown') events.push(m);
  if (m.id && waiting.has(m.id)) {
    const { res, rej } = waiting.get(m.id);
    waiting.delete(m.id);
    m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result);
  }
};
for (const m of ['Page.enable', 'Runtime.enable', 'Log.enable', 'Network.enable']) await send(m);
await send('Network.setCacheDisabled', { cacheDisabled: true });
await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 960, deviceScaleFactor: 1, mobile: false });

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
await sleep(2600);

await ev(`(() => { const b = document.querySelector('[data-kv="scatter"]'); if (b) b.click(); return 1; })()`);
await sleep(500);
await shot('km_02_scatter');

await ev(`(() => { const b = document.querySelector('[data-kv="table"]'); if (b) b.click(); return 1; })()`);
await sleep(500);
await shot('km_03_table');

/* 图形设置 */
await ev(`(() => { const b = [...document.querySelectorAll('.tk-tab')].find(x => x.textContent.trim() === '图形设置'); if (b) b.click(); return 1; })()`);
await sleep(500);
await shot('km_04_style');

/* 关掉椭圆 + 打开样本名，看图例与标签 */
await ev(`(() => {
  const b = document.querySelector('[data-kv="scatter"]'); if (b) b.click();
  const e = document.querySelector('[data-bind="style.showEllipse"]');
  if (e) { e.checked = false; e.dispatchEvent(new Event('change', { bubbles: true })); }
  const s = document.querySelector('[data-bind="style.showLabels"]');
  if (s) { s.checked = true; s.dispatchEvent(new Event('change', { bubbles: true })); }
  return 1;
})()`);
await sleep(500);
await shot('km_05_nolabel');

/* 复原 */
await ev(`(() => {
  const e = document.querySelector('[data-bind="style.showEllipse"]');
  if (e) { e.checked = true; e.dispatchEvent(new Event('change', { bubbles: true })); }
  const s = document.querySelector('[data-bind="style.showLabels"]');
  if (s) { s.checked = false; s.dispatchEvent(new Event('change', { bubbles: true })); }
  return 1;
})()`);
await sleep(300);

/* 换 k=3 重跑（走"下一步"路径） */
await ev(`(() => { const b = [...document.querySelectorAll('.tk-tab')].find(x => x.textContent.trim() === '参数选择'); if (b) b.click(); return 1; })()`);
await sleep(300);
await ev(`(() => {
  const i = document.querySelector('[data-bind="params.k"]');
  i.value = '3'; i.dispatchEvent(new Event('input', { bubbles: true }));
  document.querySelector('#km-next').click();
  return 1;
})()`);
await sleep(1400);
const st3 = await ev(`(document.getElementById('tk-status') || {}).textContent`);
console.log('[k=3] ' + st3);
await ev(`(() => { const b = document.querySelector('[data-kv="scatter"]'); if (b) b.click(); return 1; })()`);
await sleep(400);
await shot('km_06_k3');

/* 不标准化对照 */
await ev(`(() => {
  const s = document.querySelector('[data-bind="params.standardize"]');
  s.value = 'F'; s.dispatchEvent(new Event('change', { bubbles: true }));
  document.querySelector('#km-next').click();
  return 1;
})()`);
await sleep(1400);
const stRaw = await ev(`(document.getElementById('tk-status') || {}).textContent`);
console.log('[不标准化] ' + stRaw);
await shot('km_07_raw');

const errs = events.filter((e) => (e.params.entry && e.params.entry.level === 'error')
  || e.method === 'Runtime.exceptionThrown');
console.log(errs.length ? '控制台错误：' + JSON.stringify(errs).slice(0, 400) : '控制台无异常');
ws.close();
