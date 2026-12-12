/* LASSO 三视图逐个截图 */
import fs from 'node:fs';
const PORT = 9222;
const BASE = 'http://127.0.0.1:8848/#/figure/lasso';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const list = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
const page = list.find((t) => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl);
let id = 0;
const waiting = new Map();
const events = [];
const send = (m, p) => new Promise((res, rej) => {
  const mid = ++id; waiting.set(mid, { res, rej });
  ws.send(JSON.stringify({ id: mid, method: m, params: p || {} }));
});
await new Promise((r) => { ws.onopen = r; });
ws.onmessage = (e) => {
  const m = JSON.parse(e.data);
  if (m.id && waiting.has(m.id)) {
    const { res, rej } = waiting.get(m.id); waiting.delete(m.id);
    m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result);
  } else if (m.method) events.push(m);
};
for (const m of ['Page.enable', 'Runtime.enable', 'Log.enable', 'Network.enable']) await send(m);
await send('Network.setCacheDisabled', { cacheDisabled: true });
await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 960, deviceScaleFactor: 1, mobile: false });
const ev = async (x) => {
  const r = await send('Runtime.evaluate', { expression: x, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails).slice(0, 300));
  return r.result.value;
};
const shot = async (n) => {
  const s = await send('Page.captureScreenshot', { format: 'png' });
  fs.writeFileSync(`D:/kunai_npu/_outputs/${n}.png`, Buffer.from(s.data, 'base64'));
  console.log('  截图 →', n);
};
const state = async () => JSON.parse(await ev(`JSON.stringify({
  has: !!document.querySelector('#tk-plot svg'),
  note: (document.querySelector('#tk-plot .tk-note')||{}).textContent||'',
  status: (document.getElementById('tk-status')||{}).textContent||'',
  chips: (document.getElementById('tk-chips')||{}).textContent||'',
})`));

await send('Page.navigate', { url: 'about:blank' });
await sleep(400);
await send('Page.navigate', { url: BASE + '?t=' + Date.now() });
await sleep(2200);
for (let k = 0; k < 40 && !(await state()).has; k++) await sleep(300);
await shot('lasso_01_path');

await ev(`document.querySelector('[data-lv="cv"]').click(); 1`);
await sleep(450);
let st = await state();
console.log('[图2 CV]', st.has ? 'OK' : st.note);
await shot('lasso_02_cv');

await ev(`document.querySelector('[data-lv="table"]').click(); 1`);
await sleep(450);
st = await state();
console.log('[图3 表]', st.has ? 'OK' : st.note);
await shot('lasso_03_table');

await ev(`(() => { const b=[...document.querySelectorAll('.tk-tab')].find(x=>x.textContent.trim()==='图形设置'); if(b) b.click(); return 1; })()`);
await sleep(400);
await shot('lasso_04_style');

// 换成标准化尺度看路径图
await ev(`(() => {
  const s=document.querySelector('[data-bind="style.pathScale"]');
  s.value='std'; s.dispatchEvent(new Event('change',{bubbles:true}));
  const b=document.querySelector('[data-lv="path"]'); b.click();
  return 1;
})()`);
await sleep(500);
await shot('lasso_05_path_std');

const errs = events.filter((e) => e.method === 'Log.entryAdded')
  .map((e) => e.params.entry.level + ': ' + e.params.entry.text + ' @ ' + (e.params.entry.url || ''))
  .filter((t) => /error/i.test(t));
console.log(errs.length ? '控制台异常：\n' + errs.join('\n') : '控制台无异常');
ws.close();
