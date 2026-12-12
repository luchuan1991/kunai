/* SHAP 五个视图逐个截图 + 交互检查
 * 用法：node tools/_shap_states.mjs
 */
import fs from 'node:fs';
const PORT = 9222;
const BASE = 'http://127.0.0.1:8848/#/figure/shap_analysis';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const list = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
const page = list.find((t) => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl);
let id = 0;
const waiting = new Map();
const events = [];
const send = (method, params) => new Promise((res, rej) => {
  const mid = ++id;
  waiting.set(mid, { res, rej });
  ws.send(JSON.stringify({ id: mid, method, params: params || {} }));
});
await new Promise((r) => { ws.onopen = r; });
ws.onmessage = (ev) => {
  const m = JSON.parse(ev.data);
  if (m.id && waiting.has(m.id)) {
    const { res, rej } = waiting.get(m.id);
    waiting.delete(m.id);
    m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result);
  } else if (m.method) events.push(m);
};
for (const m of ['Page.enable', 'Runtime.enable', 'Log.enable', 'Network.enable']) await send(m);
await send('Network.setCacheDisabled', { cacheDisabled: true });
await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 960, deviceScaleFactor: 1, mobile: false });

const ev = async (expr) => {
  const r = await send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails).slice(0, 400));
  return r.result.value;
};
const shot = async (name) => {
  const s = await send('Page.captureScreenshot', { format: 'png' });
  fs.writeFileSync(`D:/kunai_npu/_outputs/${name}.png`, Buffer.from(s.data, 'base64'));
  console.log('  截图 →', name);
};
const clickView = async (v) => {
  await ev(`(() => { const b = document.querySelector('[data-sv="${v}"]'); if (b) b.click(); return !!b; })()`);
  await sleep(450);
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
await sleep(2500);
for (let k = 0; k < 40 && !(await state()).has; k++) await sleep(400);

await clickView('bar');
let st = await state();
console.log('[条形图]', st.has ? 'OK' : st.note);
await shot('shap_02_bar');

await clickView('dependence');
await sleep(300);
const dep = await ev(`(() => {
  const s = document.getElementById('sh-depfeature');
  return s ? [...s.options].map(o => o.textContent).join(',') : 'no-select';
})()`);
console.log('[依赖图] 可选特征：', dep);
// 选 karno（应该是第一项）
await shot('shap_03_dependence');

await clickView('waterfall');
await sleep(400);
st = await state();
console.log('[瀑布图]', st.has ? 'OK' : st.note, '|', st.chips);
await shot('shap_04_waterfall');

// 换一个样本
await ev(`(() => {
  const el = document.getElementById('sh-sample');
  if (!el) return 'no-input';
  el.value = '12'; el.dispatchEvent(new Event('change', {bubbles:true}));
  return 'ok';
})()`);
await sleep(500);
st = await state();
console.log('[瀑布图·样本12]', st.chips);
await shot('shap_05_waterfall_s12');

await clickView('force');
await sleep(500);
st = await state();
console.log('[力图]', st.has ? 'OK' : st.note, '|', st.chips);
await shot('shap_06_force');

// 切到 XGBoost 模式重训
await ev(`(() => {
  const b = [...document.querySelectorAll('.tk-tab')].find(x => x.textContent.trim() === '参数选择');
  b.click();
  const s = document.querySelector('[data-bind="params.mode"]');
  s.value = 'xgb'; s.dispatchEvent(new Event('change', {bubbles:true}));
  document.querySelector('.sh-run').click();
  return 'ok';
})()`);
await sleep(3000);
st = await state();
console.log('[XGBoost]', st.has ? 'OK' : st.note);
console.log('  状态：', st.status);
await shot('shap_07_xgb');

await ev(`(() => { const b=[...document.querySelectorAll('.tk-tab')].find(x=>x.textContent.trim()==='上传数据'); if(b) b.click(); return 1; })()`);
await sleep(400);
await shot('shap_08_upload');

const errs = events.filter((e) => e.method === 'Log.entryAdded')
  .map((e) => e.params.entry.level + ': ' + e.params.entry.text + ' @ ' + (e.params.entry.url || ''))
  .filter((t) => /error/i.test(t));
console.log(errs.length ? '控制台异常：\n' + errs.join('\n') : '控制台无异常');
ws.close();
