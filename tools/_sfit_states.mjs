/* 多组散点拟合曲线：逐状态截图（CDP 直连 9222） */
import fs from 'node:fs';

const PORT = 9222;
const URL_ = 'http://127.0.0.1:8848/#/figure/scatter_multi_fit';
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
ws.onmessage = (e) => {
  const m = JSON.parse(e.data);
  if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') {
    events.push(m.params.args.map((a) => a.value || a.description).join(' '));
  }
  if (m.id && waiting.has(m.id)) {
    const { res, rej } = waiting.get(m.id);
    waiting.delete(m.id);
    m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result);
  }
};
for (const m of ['Page.enable', 'Runtime.enable', 'Network.enable']) await send(m);
await send('Network.setCacheDisabled', { cacheDisabled: true });
await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 980, deviceScaleFactor: 1, mobile: false });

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

await send('Page.navigate', { url: 'about:blank' });
await sleep(300);
await send('Page.navigate', { url: URL_ + '?t=' + Date.now() });
await sleep(2600);

const tab = (re) => `(() => { const b = [...document.querySelectorAll('.tk-tab')].find(x => ${re}.test(x.textContent)); if (b) b.click(); return !!b; })()`;

/* 1. 参数页（默认） */
console.log('状态：', await ev("(document.getElementById('tk-status')||{}).textContent"));
await shot('sf_01_main');

/* 2. 上传数据页 */
await ev(tab(/上传数据/));
await sleep(450);
await shot('sf_02_upload');

/* 3. 图形设置页 */
await ev(tab(/图形设置/));
await sleep(450);
await shot('sf_03_style');

/* 4. 切 spearman */
await ev(tab(/参数选择/));
await sleep(300);
await ev(`(() => { const s = document.querySelector('[data-bind="params.method"]'); s.value = 'spearman'; s.dispatchEvent(new Event('change', { bubbles: true })); return 1; })()`);
await sleep(900);
await shot('sf_04_spearman');
console.log('[spearman] ' + await ev("(document.getElementById('tk-status')||{}).textContent"));

/* 5. 关掉拟合线 */
await ev(`(() => { const s = document.querySelector('[data-bind="params.fit"]'); s.value = 'no'; s.dispatchEvent(new Event('change', { bubbles: true })); return 1; })()`);
await sleep(800);
await shot('sf_05_nofit');

/* 6. 恢复：pearson + 拟合 */
await ev(`(() => {
  const m = document.querySelector('[data-bind="params.method"]'); m.value='pearson'; m.dispatchEvent(new Event('change',{bubbles:true}));
  const f = document.querySelector('[data-bind="params.fit"]'); f.value='yes'; f.dispatchEvent(new Event('change',{bubbles:true}));
  return 1;
})()`);
await sleep(800);

/* 7. 改标题 + 坐标轴名，看样式是否立即生效 */
await ev(tab(/图形设置/));
await sleep(300);
await ev(`(() => {
  const set = (k, v) => { const el = document.querySelector('[data-bind="' + k + '"]'); if (!el) return false; el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); return true; };
  const d = [...document.querySelectorAll('.wsec summary')].find(s => /标题设置/.test(s.textContent)); if (d && !d.parentNode.open) d.click();
  set('style.title', 'Metabolomic vs Growth');
  set('style.xTitle', 'Metabolomic');
  set('style.yTitle', 'Growth');
  return 1;
})()`);
await sleep(700);
await shot('sf_06_titles');

console.log(events.length ? '控制台异常：\n' + events.join('\n') : '控制台无异常');
ws.close();
