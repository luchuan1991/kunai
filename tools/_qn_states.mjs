/* 关联九象限图：逐状态截图 */
import fs from 'node:fs';

const PORT = 9222;
const URL_ = 'http://127.0.0.1:8848/#/figure/quad_nine';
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
const errs = [];
ws.onmessage = (e) => {
  const m = JSON.parse(e.data);
  if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') {
    errs.push(m.params.args.map((a) => a.value || a.description).join(' '));
  }
  if (m.id && waiting.has(m.id)) {
    const { res, rej } = waiting.get(m.id);
    waiting.delete(m.id);
    m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result);
  }
};
for (const m of ['Page.enable', 'Runtime.enable', 'Network.enable']) await send(m);
await send('Network.setCacheDisabled', { cacheDisabled: true });
await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 960, deviceScaleFactor: 1, mobile: false });

const ev = async (x) => {
  const r = await send('Runtime.evaluate', { expression: x, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails).slice(0, 300));
  return r.result.value;
};
async function shot(name) {
  const s = await send('Page.captureScreenshot', { format: 'png' });
  fs.writeFileSync('D:/kunai_npu/_outputs/' + name + '.png', Buffer.from(s.data, 'base64'));
  console.log('截图 → ' + name);
}
const tab = (re) => ev(`(() => { const b = [...document.querySelectorAll('.tk-tab')].find(x => ${re}.test(x.textContent)); if (b) b.click(); return !!b; })()`);

await send('Page.navigate', { url: 'about:blank' });
await sleep(300);
await send('Page.navigate', { url: URL_ + '?t=' + Date.now() });
await sleep(3600);

console.log('状态：', (await ev("(document.getElementById('tk-status')||{}).textContent")) || '(空)');
await shot('qn_01_main');

await tab(/图形设置/);
await sleep(500);
await shot('qn_02_style');

/* 阈值改 1.3（p<0.05） */
await ev(`(() => { const i = document.querySelector('[data-bind="style.threshold"]'); i.value = '1.3'; i.dispatchEvent(new Event('input', { bubbles: true })); return 1; })()`);
await sleep(800);
console.log('阈值1.3：', (await ev("(document.getElementById('tk-status')||{}).textContent")) || '');
await shot('qn_03_t13');

/* 打开象限编号 */
await ev(`(() => { const c = document.querySelector('[data-bind="style.showQn"]'); c.checked = true; c.dispatchEvent(new Event('change', { bubbles: true })); return 1; })()`);
await sleep(600);
await shot('qn_04_qn');

/* 复原阈值与编号 */
await ev(`(() => {
  const i = document.querySelector('[data-bind="style.threshold"]'); i.value='1'; i.dispatchEvent(new Event('input',{bubbles:true}));
  const c = document.querySelector('[data-bind="style.showQn"]'); c.checked=false; c.dispatchEvent(new Event('change',{bubbles:true}));
  return 1;
})()`);
await sleep(700);

await tab(/说明/);
await sleep(500);
await shot('qn_05_doc');

console.log(errs.length ? '控制台异常：\n' + errs.join('\n') : '控制台无异常');
ws.close();
