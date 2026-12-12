/* 把卡片的各种状态都点一遍并截图：默认、raw 模式、参数页、设置页、粘贴用户 Excel
 * 用法：node tools/_rmse_states.mjs
 */
import fs from 'node:fs';

const PORT = 9222;
const BASE = 'http://127.0.0.1:8848/#/figure/rmse_perm';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function connect(wsUrl) {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(wsUrl);
    let id = 0;
    const waiting = new Map();
    const events = [];
    ws.onopen = () => resolve({
      send: (method, params) => new Promise((res, rej) => {
        const mid = ++id;
        waiting.set(mid, { res, rej });
        ws.send(JSON.stringify({ id: mid, method, params: params || {} }));
      }),
      events,
      close: () => ws.close(),
    });
    ws.onerror = (e) => reject(new Error('ws error ' + e.message));
    ws.onmessage = (ev) => {
      const m = JSON.parse(ev.data);
      if (m.id && waiting.has(m.id)) {
        const { res, rej } = waiting.get(m.id);
        waiting.delete(m.id);
        m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result);
      } else if (m.method) events.push(m);
    };
  });
}

const list = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
const page = list.find((t) => t.type === 'page');
const c = await connect(page.webSocketDebuggerUrl);
for (const m of ['Page.enable', 'Runtime.enable', 'Log.enable', 'Network.enable']) await c.send(m);
await c.send('Network.setCacheDisabled', { cacheDisabled: true });
await c.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 960, deviceScaleFactor: 1, mobile: false });

const ev = async (expr) => {
  const r = await c.send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails).slice(0, 400));
  return r.result.value;
};
const shot = async (name) => {
  const s = await c.send('Page.captureScreenshot', { format: 'png' });
  const p = `D:/kunai_npu/_outputs/${name}.png`;
  fs.writeFileSync(p, Buffer.from(s.data, 'base64'));
  console.log('  截图 →', p);
};
const waitSvg = async (limit = 90000) => {
  const t0 = Date.now();
  while (Date.now() - t0 < limit) {
    const s = JSON.parse(await ev(`JSON.stringify({
      has: !!document.querySelector('#tk-plot svg'),
      note: (document.querySelector('#tk-plot .tk-note')||{}).textContent||'',
      status: (document.getElementById('tk-status')||{}).textContent||'',
      chips: (document.getElementById('tk-chips')||{}).textContent||'',
    })`));
    if (s.has || s.note) return s;
    await sleep(500);
  }
  return { has: false, status: '超时' };
};
const pane = async (name) => {
  await ev(`(() => {
    const b = [...document.querySelectorAll('.tk-tab')].find(x => x.textContent.trim() === ${JSON.stringify(name)});
    if (b) b.click();
    return !!b;
  })()`);
  await sleep(300);
};

await c.send('Page.navigate', { url: 'about:blank' });
await sleep(400);
await c.send('Page.navigate', { url: BASE + '?t=' + Date.now() });
await sleep(2200);
let st = await waitSvg();
console.log('[1] 默认状态：', st.has ? '出图' : st.note || st.status);
await shot('rmse_01_delta');
await pane('说明');
await shot('rmse_01b_doc');
await pane('上传数据');

// ---- 参数页 ----
await pane('参数选择');
await shot('rmse_02_params');

// ---- 图形设置：改 raw 模式 ----
await pane('图形设置');
const changed = await ev(`(() => {
  const s = document.querySelector('[data-bind="style.mode"]');
  if (!s) return 'no-select';
  s.value = 'raw'; s.dispatchEvent(new Event('change', {bubbles:true}));
  return 'ok';
})()`);
await sleep(700);
console.log('[2] 切换到 RMSE 绝对值模式：', changed);
await shot('rmse_03_raw');

// 图例设置展开
await ev(`(() => {
  const d = [...document.querySelectorAll('details.wsec')].find(x => x.querySelector('summary').textContent.includes('图例设置'));
  if (d) d.open = true;
  return !!d;
})()`);
await sleep(300);
await shot('rmse_04_style');

// ---- 回到 delta，粘贴用户 Excel 数据 ----
await ev(`(() => {
  const s = document.querySelector('[data-bind="style.mode"]');
  s.value = 'delta'; s.dispatchEvent(new Event('change', {bubbles:true}));
})()`);
const ex = JSON.parse(fs.readFileSync('D:/kunai_npu/data/_rmse_excel.json', 'utf8'));
const tsv = (rows) => rows.map((r) => r.join('\t')).join('\n');
await pane('上传数据');
await ev(`(() => {
  document.getElementById('rp-text1').value = ${JSON.stringify(tsv(ex.rows))};
  document.getElementById('rp-text2').value = ${JSON.stringify(tsv(ex.groups))};
  document.getElementById('rp-parse2').click();
  document.getElementById('rp-parse1').click();
  return 'pasted';
})()`);
await sleep(500);
await ev(`document.querySelector('.rp-run').click(); 'run'`);
st = await waitSvg();
console.log('[3] 粘贴用户 Excel（100 行 3 变量）：', st.has ? '出图' : st.note || st.status);
console.log('    状态：', st.status);
await shot('rmse_05_user_excel');

const logs = c.events
  .filter((e) => e.method === 'Log.entryAdded' || e.method === 'Runtime.consoleAPICalled')
  .map((e) => e.params.entry
    ? (e.params.entry.level + ': ' + e.params.entry.text + ' @ ' + (e.params.entry.url || ''))
    : (e.params.type + ': ' + (e.params.args || []).map((a) => a.value || a.description || '').join(' ')))
  .filter((t) => /error|exception/i.test(t));
console.log(logs.length ? '控制台异常：\n' + logs.join('\n') : '控制台无异常');
c.close();
