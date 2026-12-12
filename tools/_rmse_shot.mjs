/* 打开平台里的 RMSE 置换法卡片，等它自己跑完，截图存档
 * 用法：node tools/_rmse_shot.mjs [url] [out.png] [sel]
 */
import fs from 'node:fs';

const PORT = 9222;
const URL_ = process.argv[2] || 'http://127.0.0.1:8848/#/figure/rmse_perm';
const OUT = process.argv[3] || 'D:/kunai_npu/_outputs/rmse_perm_page.png';
const WAIT_TEXT = process.argv[4] || '';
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
      } else if (m.method) {
        events.push(m);
      }
    };
  });
}

const list = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
const page = list.find((t) => t.type === 'page');
if (!page) throw new Error('没有可用的页面');
const c = await connect(page.webSocketDebuggerUrl);
await c.send('Page.enable');
await c.send('Runtime.enable');
await c.send('Log.enable');
await c.send('Console.enable');
await c.send('Network.enable');
await c.send('Network.setCacheDisabled', { cacheDisabled: true });
await c.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 960, deviceScaleFactor: 1, mobile: false });

const ev = async (expr) => {
  const r = await c.send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails).slice(0, 400));
  return r.result.value;
};

/* 先清空再用带时间戳的 URL 打开：同一 hash 地址重复 navigate 不触发重载，
 * 会读到上一轮的 DOM，看起来像"改了代码没生效"。 */
await c.send('Page.navigate', { url: 'about:blank' });
await sleep(400);
const NAV = URL_ + (URL_.includes('?') ? '&' : '?') + 't=' + Date.now();
await c.send('Page.navigate', { url: NAV });
await sleep(2000);

const t0 = Date.now();
let state = '';
while (Date.now() - t0 < 90000) {
  state = await ev(`(() => {
    const svg = document.querySelector('#tk-plot svg');
    const st = document.getElementById('tk-status');
    const err = document.querySelector('#tk-plot .tk-note');
    return JSON.stringify({
      hasSvg: !!svg, status: st ? st.textContent : '',
      note: err ? err.textContent : '',
      chips: (document.getElementById('tk-chips') || {}).textContent || '',
    });
  })()`);
  const s = JSON.parse(state);
  if (s.hasSvg || (s.note && s.note.length > 3)) break;
  await sleep(600);
}
const s = JSON.parse(state);
console.log('页面状态：', s.hasSvg ? '已出图' : '未出图');
console.log('状态栏：', s.status);
console.log('顶部芯片：', s.chips);
if (s.note) console.log('提示：', s.note);

const shot = await c.send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false });
fs.writeFileSync(OUT, Buffer.from(shot.data, 'base64'));
console.log('截图已存：', OUT);

const logs = c.events.filter((e) => e.method === 'Log.entryAdded' || e.method === 'Runtime.consoleAPICalled')
  .map((e) => e.params.entry ? (e.params.entry.level + ': ' + e.params.entry.text)
    : (e.params.type + ': ' + (e.params.args || []).map((a) => a.value || a.description || '').join(' ')))
  .filter((t) => /error|warn|失败|不可用/i.test(t));
if (logs.length) console.log('控制台异常：\n' + logs.join('\n'));
else console.log('控制台无异常');
c.close();
