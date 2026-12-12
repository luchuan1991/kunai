/* 决策树卡片逐状态截图：树/重要性/cp/指标/混淆矩阵/图形设置/小 cp 对照 */
import fs from 'node:fs';

const PORT = 9222;
const URL_ = 'http://127.0.0.1:8848/#/figure/decision_tree';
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
await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });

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
await sleep(2800);
await shot('dt_01_tree');

for (const [k, name] of [['imp', 'dt_02_imp'], ['cp', 'dt_03_cp'], ['metric', 'dt_04_metric'], ['cm', 'dt_05_cm']]) {
  await ev(`(() => { const b = document.querySelector('[data-dv="${k}"]'); if (b) b.click(); return 1; })()`);
  await sleep(450);
  await shot(name);
}

/* 图形设置 */
await ev(`(() => { const b = [...document.querySelectorAll('.tk-tab')].find(x => x.textContent.trim() === '图形设置'); if (b) b.click(); return 1; })()`);
await sleep(450);
await shot('dt_06_style');

/* 采用建议 cp 后再看树 */
await ev(`(() => { const b = [...document.querySelectorAll('.tk-tab')].find(x => x.textContent.trim() === '参数选择'); if (b) b.click(); return 1; })()`);
await sleep(300);
const took = await ev(`(() => { const b = document.querySelector('#dt-take2'); if (!b) return 'no-btn'; b.click(); return 'clicked'; })()`);
console.log('采用建议值:', took);
await sleep(1600);
console.log('[建议cp] ' + await ev(`(document.getElementById('tk-status') || {}).textContent`));
await ev(`(() => { const b = document.querySelector('[data-dv="tree"]'); if (b) b.click(); return 1; })()`);
await sleep(400);
await shot('dt_07_rec_cp');

/* 极端 cp：把树剪成单节点应被兜住 */
await ev(`(() => {
  const i = document.querySelector('[data-bind="params.cp"]');
  i.value = '0.9'; i.dispatchEvent(new Event('input', { bubbles: true }));
  document.querySelector('#dt-next').click();
  return 1;
})()`);
await sleep(1600);
console.log('[cp=0.9] ' + await ev(`(document.getElementById('tk-status') || {}).textContent`));
await shot('dt_08_cp_big');

const errs = events.filter((e) => (e.params.entry && e.params.entry.level === 'error')
  || e.method === 'Runtime.exceptionThrown');
console.log(errs.length ? '控制台错误：' + JSON.stringify(errs).slice(0, 500) : '控制台无异常');
ws.close();
