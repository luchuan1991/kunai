// 前端逐个点通 12 个动作：选数据 → 选动作 → 按框填 → 点运行 → 读结果表
const PORT = 9222;
const PAGE = "http://127.0.0.1:8848/#/run/kunai_std.stats.dataops%3Adataops";
const WIDE = "dataops_demo/ckd_followup";
const LONG = "dataops_demo/ckd_long";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function connect(wsUrl) {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(wsUrl);
    let id = 0;
    const waiting = new Map();
    ws.onopen = () => resolve({
      send: (method, params) => new Promise((res, rej) => {
        const mid = ++id;
        waiting.set(mid, { res, rej });
        ws.send(JSON.stringify({ id: mid, method, params: params || {} }));
      }),
      close: () => ws.close(),
    });
    ws.onerror = (e) => reject(new Error("ws error " + e.message));
    ws.onmessage = (ev) => {
      const m = JSON.parse(ev.data);
      if (m.id && waiting.has(m.id)) {
        const { res, rej } = waiting.get(m.id);
        waiting.delete(m.id);
        m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result);
      }
    };
  });
}

const CASES = [
  ["profile", {}, WIDE, ""],
  ["freq", { col: "分组", by: "中心", percent: "column" }, WIDE, "频数"],
  ["crosstab", { col: "分组", by: "中心", percent: "row" }, WIDE, "联表"],
  ["aggregate", { by: "分组", vars: ["收缩压_基线", "收缩压_12月"], funcs: "mean,std,median" }, WIDE, "汇总"],
  ["reshape_long", { id_vars: ["患者编号"], vars: ["收缩压_基线", "收缩压_3月"] }, WIDE, "宽转长"],
  ["reshape_wide", { id_vars: ["患者编号", "分组"], names_from: "时点", values_from: "收缩压" }, LONG, "长转宽"],
  ["recode", { col: "分组", mapping: "1=试验组,2=对照组" }, WIDE, "重编码"],
  ["cut", { col: "年龄", bins: "0,45,60,75,200", labels: "<45,45-59,60-74,>=75" }, WIDE, "分箱"],
  ["standardize", { vars: ["年龄", "BMI"], method: "z" }, WIDE, "标准化"],
  ["filter", { expr: "年龄 >= 60 and 分组 == 1" }, WIDE, "筛选"],
  ["duplicates", { vars: ["患者编号"] }, WIDE, "查重"],
  ["sort", { by: "收缩压_基线" }, WIDE, "排序"],
];

const main = async () => {
  const list = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
  const c = await connect(list.find((t) => t.type === "page").webSocketDebuggerUrl);
  await c.send("Page.enable");
  await c.send("Runtime.enable");
  const ev = async (expr) => {
    const r = await c.send("Runtime.evaluate", { expression: expr, returnByValue: true, awaitPromise: true });
    if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails).slice(0, 300));
    return r.result.value;
  };

  await c.send("Page.navigate", { url: PAGE });
  await sleep(3500);

  const loadData = async (needle) => {
    const msg = await ev(`(() => {
      const s = document.getElementById('r-demo');
      const opt = [...s.options].find((o) => o.value.includes(${JSON.stringify(needle)}));
      if (!opt) return 'MISS:' + (s.options.length - 1);
      s.value = opt.value; s.dispatchEvent(new Event('change', {bubbles:true}));
      return 'OK';
    })()`);
    await sleep(2200);
    return msg;
  };

  let cur = "";
  for (const [action, params, data, hint] of CASES) {
    if (data !== cur) {
      const m = await loadData(data);
      if (m !== "OK") { console.log(`[数据失败] ${data} ${m}`); continue; }
      cur = data;
    }
    // 切动作
    await ev(`(() => { const s = document.getElementById('f-action');
      s.value = ${JSON.stringify(action)}; s.dispatchEvent(new Event('change', {bubbles:true})); })()`);
    await sleep(250);

    // 保守清空所有列选择/文本框，避免上一轮残留值混进来
    await ev(`(() => { document.querySelectorAll('.columns-picker input:checked').forEach(x=>x.checked=false);
      document.querySelectorAll('.field input[type=text]').forEach(x=>{ if(x.id&&x.id.startsWith('f-')) x.value=''; }); })()`);

    const filled = await ev(`(() => {
      const P = ${JSON.stringify(params)};
      const done = [];
      for (const [k, v] of Object.entries(P)) {
        const el = document.getElementById('f-' + k);
        if (!el) { done.push(k + ':缺失'); continue; }
        if (el.classList.contains('columns-picker')) {
          [].concat(v).forEach((name) => {
            const box = [...el.querySelectorAll('input')].find((i) => i.value === name);
            if (box) box.checked = true;
          });
          done.push(k + '=' + [].concat(v).join('+'));
        } else {
          el.value = v;
          el.dispatchEvent(new Event('change', { bubbles: true }));
          done.push(k + '=' + v);
        }
      }
      return done.join('; ');
    })()`);

    await ev(`document.getElementById('r-run').click()`);
    let status = "";
    for (let i = 0; i < 45; i++) {
      await sleep(600);
      status = await ev(`document.getElementById('r-status').textContent.trim()`);
      if (/完成|失败|错误/.test(status)) break;
    }
    const head = await ev(`(() => { const r = document.getElementById('r-result');
      if (!r) return '无结果区';
      const t = r.querySelector('table');
      const meta = (r.innerText.match(/run_id[^\\n]*/) || [''])[0];
      const brief = (r.innerText.match(/\\d+ 行 × \\d+ 列/) || [''])[0];
      const firstRow = t ? [...t.querySelectorAll('tbody tr')[0].cells].map(c=>c.innerText).slice(0,6).join('|') : '';
      return meta + ' · ' + brief + ' · 首行 ' + firstRow; })()`);
    console.log(`[${status}] ${action} ${hint ? '(' + hint + ')' : ''} ${filled}\n    ${head}`);
  }
  c.close();
};

main().catch((e) => { console.error(e); process.exit(1); });
