/* 多组关联桑基图：主图 / 上传页 / 图形设置 / 说明 / 图例开启 / 图库 */
import fs from 'node:fs';

const PORT = 9222;
const URL_ = 'http://127.0.0.1:8848/#/figure/corr_sankey_multi';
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
  if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails).slice(0, 400));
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
await sleep(6000);
console.log('[status] ' + await ev(`(document.getElementById('tk-status')||{}).textContent`));
console.log('[chips] ' + await ev(`(document.querySelector('.tk-chips')||{}).textContent`));
await shot('msk_01_main');

/* 上传数据页 */
await ev(`(() => { const b = [...document.querySelectorAll('.tk-tab')].find(x => /上传数据/.test(x.textContent)); if (b) b.click(); return 1; })()`);
await sleep(600);
await shot('msk_02_upload');

/* 数据二 槽位 */
await ev(`(() => { const b = document.querySelector('#msk-slots [data-slot="2"]'); if (b) b.click(); return 1; })()`);
await sleep(500);
await shot('msk_03_upload2');

/* 图形设置页 */
await ev(`(() => {
  const b = document.querySelector('#msk-slots [data-slot="1"]'); if (b) b.click();
  const t = [...document.querySelectorAll('.tk-tab')].find(x => /图形设置/.test(x.textContent)); if (t) t.click();
  return 1; })()`);
await sleep(600);
await shot('msk_04_style');

/* 开图例 + 标题 */
await ev(`(() => {
  const w = document.querySelector('[data-bind="style.showLegend"]');
  if (w) { if (w.type === 'checkbox') { w.checked = true; w.dispatchEvent(new Event('change', { bubbles: true })); }
           else { w.click(); } }
  return 1; })()`);
await sleep(400);
await ev(`(() => {
  const t = document.querySelector('[data-bind="style.title"]');
  if (t) { t.value = '多组关联桑基图：CAG–脂质类别–CAD 表型'; t.dispatchEvent(new Event('input', { bubbles: true })); }
  return 1; })()`);
await sleep(700);
await shot('msk_05_legend_title');
console.log('[status2] ' + await ev(`(document.getElementById('tk-status')||{}).textContent`));

/* 恢复、切阈值 */
await ev(`(() => {
  const t = document.querySelector('[data-bind="style.title"]');
  if (t) { t.value = ''; t.dispatchEvent(new Event('input', { bubbles: true })); }
  const w = document.querySelector('[data-bind="style.showLegend"]');
  if (w) { if (w.type === 'checkbox') { w.checked = false; w.dispatchEvent(new Event('change', { bubbles: true })); } else { w.click(); } }
  return 1; })()`);
await sleep(500);
await ev(`(() => { const tab = [...document.querySelectorAll('.tk-tab')].find(x => /参数选择/.test(x.textContent)); if (tab) tab.click(); return 1; })()`);
await sleep(400);
await ev(`(() => { const n = document.querySelector('[data-bind="params.minAbs"]'); if (!n) return 0;
  n.value = '0.2';
  n.dispatchEvent(new Event('input', { bubbles: true })); n.dispatchEvent(new Event('change', { bubbles: true })); return 1; })()`);
await sleep(1200);
console.log('[status3 r>=0.2] ' + await ev(`(document.getElementById('tk-status')||{}).textContent`));
await shot('msk_06_threshold');

/* 说明页 */
await ev(`(() => { const b = [...document.querySelectorAll('.tk-tab')].find(x => /说明/.test(x.textContent)); if (b) b.click(); return 1; })()`);
await sleep(500);
await shot('msk_07_doc');

/* 图库 */
await send('Page.navigate', { url: 'http://127.0.0.1:8848/#/figures?t=' + Date.now() });
await sleep(2500);
await shot('msk_08_gallery');

console.log(events.length ? '控制台异常：' + JSON.stringify(events).slice(0, 600) : '控制台无异常');
ws.close();
