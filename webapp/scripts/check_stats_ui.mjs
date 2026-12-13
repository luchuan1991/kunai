// 用无头 Edge + CDP 验证「临床统计」页面真的把示例数据与参数填进去了。
// 只做读页面这种事，不点运行（运行由 audit_stats_caps.py 在 API 层跑）。
//
// 用法：node webapp/scripts/check_stats_ui.mjs [entry]
// 输出：控制台 JSON + var/stats_ui.png 截图
import { spawn } from 'node:child_process';
import fs from 'node:fs';

const EDGE = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
const PORT = 9333;
const ENTRY = process.argv[2] || 'kunai_std.stats.table1:table1';
const URL = `http://127.0.0.1:8000/#/stats/${encodeURIComponent(ENTRY)}`;
const OUT = 'D:/kunai/webapp/var/stats_ui.png';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const proc = spawn(EDGE, [
  '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
  `--remote-debugging-port=${PORT}`,
  '--user-data-dir=D:/kunai/webapp/var/edge_ui',
  '--window-size=1680,1050', 'about:blank',
], { stdio: 'ignore', detached: false });

let ws;
let seq = 0;
const waiting = new Map();

function send(method, params = {}) {
  const id = ++seq;
  ws.send(JSON.stringify({ id, method, params }));
  return new Promise((res, rej) => {
    waiting.set(id, { res, rej });
    setTimeout(() => waiting.has(id) && rej(new Error('CDP timeout: ' + method)), 20000);
  });
}

async function main() {
  for (let i = 0; i < 20; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
      const page = list.find((t) => t.type === 'page');
      if (page) {
        ws = new WebSocket(page.webSocketDebuggerUrl);
        await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
        break;
      }
    } catch (e) { /* 浏览器还没起来 */ }
    await sleep(500);
  }
  if (!ws) throw new Error('连不上 CDP');
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.id && waiting.has(msg.id)) {
      const { res, rej } = waiting.get(msg.id);
      waiting.delete(msg.id);
      msg.error ? rej(new Error(msg.error.message)) : res(msg.result);
    }
  };

  await send('Page.enable');
  await send('Runtime.enable');
  await send('Page.navigate', { url: URL });
  // SPA：等 catalog 拉回来、Runner 渲染、示例回填
  await sleep(10000);

  const expr = `(() => {
    const v = (id) => { const el = document.getElementById(id); return el ? el.value : null; };
    const checks = (id) => Array.from(document.querySelectorAll('#' + id + ' input:checked')).map(x => x.value);
    const txt = (id) => { const el = document.getElementById(id); return el ? el.textContent.trim() : null; };
    const cap = (window.App && App.catalog && App.catalog.caps || [])
      .find(c => c.entry === ${JSON.stringify(ENTRY)});
    return {
      title: (document.getElementById('title') || {}).textContent,
      // 数据区已改为「一个内置示例 + 上传区」：示例名从示例卡读，不再有几百张表的下拉
      demo: (() => {
        const s = document.querySelector('#r-ex small');
        return s ? s.textContent.trim() : (v('r-demo') || null);
      })(),
      dataset: txt('r-dataset'),
      dataset2: txt('r-dataset2'),
      groups: Array.from(document.querySelectorAll('.sx-step')).map((s) => {
        const n = s.querySelector('.sx-t b');
        const c = s.querySelector('.sx-c');
        return (n ? n.textContent.trim() : '') + ':' + (c ? c.textContent.trim() : '');
      }),
      hint: txt('r-hint'),
      by: v('f-by'),
      vars: checks('f-vars'),
      digits: v('f-digits'),
      hasRunBtn: !!document.getElementById('r-run'),
      status: txt('r-status'),
      capHasExample: !!(cap && cap.example),
      example: cap && cap.example ? cap.example.data : null,
      runnerExample: !!(window.App && App.runner && App.runner.example),
      demoOptions: (() => { const s = document.getElementById('r-demo');
        return s ? Array.from(s.options).slice(0, 6).map((o) => o.value) : []; })(),
      errors: window.__uiErrors || []
    };
  })()`;
  const r = await send('Runtime.evaluate', { expression: expr, returnByValue: true });
  console.log(JSON.stringify(r.result.value, null, 2));

  if (process.argv[3] === 'run') {
    await send('Runtime.evaluate', {
      expression: `document.getElementById('r-run').click()`,
    });
    let state = null;
    for (let i = 0; i < 120; i++) {
      await sleep(1000);
      const st = await send('Runtime.evaluate', {
        expression: `(() => {
          const s = document.getElementById('r-status');
          const res = document.getElementById('r-result');
          return { status: s ? s.textContent.trim() : null,
                   figs: document.querySelectorAll('#r-result .fig img').length,
                   tables: document.querySelectorAll('#r-result table').length,
                   hint: (document.getElementById('r-hint') || {}).textContent };
        })()`,
        returnByValue: true,
      });
      state = st.result.value;
      if (state.status && !/运行中|未运行|启动/.test(state.status)) break;
    }
    console.log('RUN:', JSON.stringify(state));
  }

  const shot = await send('Page.captureScreenshot', { format: 'png' });
  fs.writeFileSync(OUT, Buffer.from(shot.data, 'base64'));
  console.log('screenshot:', OUT);
}

main()
  .catch((e) => { console.error('FAIL', e.message); process.exitCode = 1; })
  .finally(async () => {
    try { ws && ws.close(); } catch (e) { /* ignore */ }
    try { proc.kill(); } catch (e) { /* ignore */ }
    await sleep(300);
    process.exit();
  });
