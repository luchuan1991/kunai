/* 验证逻辑回归分支：粘贴二分类数据 → 切模型 → 运行 → 截图
 * 用法：node tools/_rmse_logit.mjs
 */
import fs from 'node:fs';

const PORT = 9222;
const BASE = 'http://127.0.0.1:8848/#/figure/rmse_perm';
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

await send('Page.navigate', { url: 'about:blank' });
await sleep(400);
await send('Page.navigate', { url: BASE + '?t=' + Date.now() });
await sleep(2500);

const demo = JSON.parse(fs.readFileSync('D:/kunai_npu/webapp/static/tools/rmseperm/demo_data.json', 'utf8'));
const rows = demo.rows.map((r, i) => (i === 0 ? ['drop_bin', ...r.slice(1)] : [r[0] > 4.2 ? 1 : 0, ...r.slice(1)]));
const tsv = (a) => a.map((r) => r.join('\t')).join('\n');

// 切到参数页改模型
await ev(`(() => {
  const b = [...document.querySelectorAll('.tk-tab')].find(x => x.textContent.trim() === '参数选择');
  b.click();
  const s = document.querySelector('[data-bind="params.model"]');
  s.value = 'logit'; s.dispatchEvent(new Event('change', {bubbles:true}));
  const k = document.querySelector('[data-bind="params.K"]');
  k.value = '60'; k.dispatchEvent(new Event('input', {bubbles:true}));
  return 'ok';
})()`);
await sleep(400);
const dirty = await ev(`(document.getElementById('rp-dirty')||{}).textContent||''`);
console.log('[1] 改参数后的提示：', dirty.trim());
const est1 = await ev(`(document.getElementById('rp-est')||{}).textContent||''`);
console.log('[1] 耗时估算：', est1.trim());

await ev(`(() => {
  const b = [...document.querySelectorAll('.tk-tab')].find(x => x.textContent.trim() === '上传数据');
  b.click();
  document.getElementById('rp-text1').value = ${JSON.stringify(tsv(rows))};
  document.getElementById('rp-text2').value = ${JSON.stringify(tsv(demo.groups))};
  document.getElementById('rp-parse2').click();
  document.getElementById('rp-parse1').click();
  return 'pasted';
})()`);
await sleep(300);
await ev(`document.querySelector('.rp-run').click(); 'run'`);

const t0 = Date.now();
let st = {};
while (Date.now() - t0 < 60000) {
  st = JSON.parse(await ev(`JSON.stringify({
    has: !!document.querySelector('#tk-plot svg'),
    note: (document.querySelector('#tk-plot .tk-note')||{}).textContent||'',
    status: (document.getElementById('tk-status')||{}).textContent||'',
    chips: (document.getElementById('tk-chips')||{}).textContent||'',
  })`));
  if (st.has || st.note) break;
  await sleep(400);
}
console.log('[2] 逻辑回归结果：', st.has ? '出图' : (st.note || '未出图'));
console.log('    状态：', st.status);
console.log('    芯片：', st.chips);
await shot('rmse_06_logit');

// 再点一次随机森林，确认切回来不报错
await ev(`(() => {
  const b = [...document.querySelectorAll('.tk-tab')].find(x => x.textContent.trim() === '参数选择');
  b.click();
  const s = document.querySelector('[data-bind="params.model"]');
  s.value = 'rf'; s.dispatchEvent(new Event('change', {bubbles:true}));
  document.querySelector('.rp-run').click();
  return 'ok';
})()`);
await sleep(4000);
const st2 = JSON.parse(await ev(`JSON.stringify({
  has: !!document.querySelector('#tk-plot svg'),
  status: (document.getElementById('tk-status')||{}).textContent||'',
  note: (document.querySelector('#tk-plot .tk-note')||{}).textContent||'',
})`));
console.log('[3] 切回随机森林：', st2.has ? '出图' : (st2.note || '未出图'), '|', st2.status);

const errs = events.filter((e) => e.method === 'Log.entryAdded')
  .map((e) => e.params.entry.level + ': ' + e.params.entry.text + ' @ ' + (e.params.entry.url || ''))
  .filter((t) => /error/i.test(t));
console.log(errs.length ? '控制台异常：\n' + errs.join('\n') : '控制台无异常');
ws.close();
