/* 响应面优化（页面版）：首列因变量 + 三列自变量 → 一阶/二阶响应面
 *
 * 版式对齐平台卡片：四页签「参数选择 / 上传数据 / 图形设置 / 说明」，
 * 图上方 A-B / A-C / B-C 三个因子对切换。核心在 static/tools/rsopt/rsopt_core.js，
 * 曲面渲染复用 surface3d_core.js，p 值复用 corrheat_core.js。
 */
Pages.tool_rsopt = function (view, it) {
  const S = {
    rows: null, data: null, pair: 0,
    params: { order: 1 },
    style: Object.assign({}, RSO.DEFAULT_STYLE),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '首列因变量、其余三列自变量：OLS 拟合一阶/二阶模型，逐对画可编辑的 3D 响应面',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.order', label: '类型', type: 'select',
      tip: '一阶模型只含一次项，响应面是平面；二阶模型加平方项与交互项，能描述曲率并求内部极值。',
      options: RSO.ORDERS.map((m) => ({ v: m.id, t: m.name })),
    }, S.params.order)
    + '<div class="tk-note" id="ro-order-note"></div>'
    + '<div class="tk-hint">默认一阶模型。数据有明显弯曲、要找最大/最小点、或怀疑因子间有交互作用时，'
    + '改用二阶模型；此时样本数必须多于参数个数（三因子二阶为 10 个参数）。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="ro-name">文件名</label>'
    + '<input id="ro-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="ro-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ro-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-field"><label for="ro-recent">最近上传</label>'
    + '<select id="ro-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="ro-drop">把原始数据表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第一列为因变量 y，其余三列为自变量 x；列名不要中文</span></div>'
    + '<div id="ro-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="ro-msg">首行是列名；其后每行一次实验。缺失行会自动跳过，'
    + '状态栏会报告跳过的行数。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ro-run">上传</button>'
    + '<button class="btn sm" id="ro-csv">导出系数表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const cmapOpts = (S3D.CMAPS || ['jet', 'viridis', 'turbo', 'RdBu', 'terrain', 'coolwarm', 'Spectral'])
    .map((c) => ({ v: c, t: (S3D.CMAP_NAMES && S3D.CMAP_NAMES[c]) || c }));

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.cmap', label: '配色方案', type: 'select', options: cmapOpts }, S.style.cmap)
      + TK.field({ key: 'style.azim', label: '方位角', type: 'range', min: -180, max: 180, step: 5 }, S.style.azim)
      + TK.field({ key: 'style.elev', label: '仰角', type: 'range', min: 5, max: 80, step: 1 }, S.style.elev)
      + TK.field({ key: 'style.zAspect', label: 'Z 轴高度比例', type: 'range', min: 0.3, max: 1.5, step: 0.05 }, S.style.zAspect)
      + TK.field({ key: 'style.gridN', label: '网格精度', type: 'range', min: 15, max: 70, step: 5 }, S.style.gridN)
      + TK.field({ key: 'style.mesh', label: '网格线', type: 'switch' }, S.style.mesh)
      + TK.field({ key: 'style.shade', label: '明暗增强', type: 'switch' }, S.style.shade)
      + TK.field({ key: 'style.colorbar', label: '显示色带', type: 'switch' }, S.style.colorbar))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则按因子对自动命名' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '字体颜色', type: 'color' }, S.style.titleColor))
    + sec('坐标轴设置',
      TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.axisTitleSize)
      + TK.field({ key: 'style.labelSize', label: '刻度字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.labelColor', label: '刻度颜色', type: 'color' }, S.style.labelColor)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.frameColor', label: '坐标盒颜色', type: 'color' }, S.style.frameColor))
    + sec('图例设置',
      TK.field({ key: 'style.cbarTitle', label: '色带标题', type: 'text', ph: '默认用因变量名' }, S.style.cbarTitle)
      + TK.field({ key: 'style.cbarSize', label: '色带字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.cbarSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '图宽', type: 'range', min: 420, max: 980, step: 20 }, S.style.width)
      + TK.field({ key: 'style.height', label: '图高', type: 'range', min: 360, max: 760, step: 20 }, S.style.height)
      + TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ro-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="ro-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画什么</b>：把每行实验的自变量代入拟合好的回归方程，得到一张连续曲面。'
    + '横轴与纵轴是两个自变量，高度与颜色都是预测的因变量 y。'
    + '曲面上的红/蓝区域直观给出「哪一段因子组合能得到更高/更低的响应」，'
    + '这是单看回归系数表很难获得的直觉。</p>'
    + '<p><b>一阶与二阶</b>：一阶模型 y = b0 + Σbi·xi，曲面一定是平面，只能给出稳定变化方向，'
    + '不能描述弯曲与极值；二阶模型再加上 Σbii·xi² 与 Σbij·xi·xj，'
    + '能拟合出抛物面并求驻点。三因子二阶共 10 个参数，样本数必须大于 10 才能估计。</p>'
    + '<p><b>怎么读系数与 p 值</b>：系数符号表示方向，大小表示在其它因子固定时该变量每增加 1 单位的 y 变化。'
    + 'p 值来自 t 检验：<b>p &lt; 0.05 才认为该项统计显著</b>；p ≥ 0.05 说明证据不足，'
    + '可考虑逐项删除后重新拟合。平方项显著说明有曲率，交互项显著说明一个因子的作用 depends on 另一个因子，'
    + '此时不要单独解释主效应。</p>'
    + '<p><b>关于说明文字的一处笔误</b>：原卡片里写「B 项的 P 值明显大于 0.05，说明 B 项显著」，'
    + '这是反的——按通用约定 p 小于 0.05 才是显著。本页状态栏与系数表都按正确口径标记。</p>'
    + '<p><b>R² 怎么看</b>：R² 是模型解释的变异占比，0~1 之间，越接近 1 拟合越好。'
    + '但变量越多 R² 越容易虚高，因此同时看调整 R²（adj R²）。'
    + '本例一阶 R²=0.7104、二阶 R²=0.9597（调整后 0.8870）。</p>'
    + '<p><b>最优结果</b>：二阶模型若 Hessian 负定，驻点就是内部极大点。'
    + '本例 A=6.780、B=24.085、C=2.899，预测 OD=1.9071。'
    + '驻点落在实验范围之外时只能外推，需补做验证实验。</p>'
    + '<p><b>示例数据</b>：15 行中心复合设计，首列 OD 为因变量，A/B/C 为自变量；'
    + '一阶系数 −0.1095 −0.0154A +0.0662B +0.0606C，与卡片说明给出的公式一致。</p>'
    + '<p><b>边界</b>：回归是描述性的，不能证明因果；样本少时二阶模型容易过拟合，'
    + '请用缺失诊断与验证实验确认最优条件，不要直接用于生产。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = '';
    i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function renderGrid() {
    const el = view.querySelector('#ro-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。点「示例数据」或把表拖进来。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 5);
    let h = '<div style="max-height:236px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (_, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('')
      + '</tr><tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + (t[0] || []).slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 16).forEach((r, i) => {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 2) + '</th>'
        + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j > 0)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 15 行 × 前 5 列。</div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function notes() {
    const el = view.querySelector('#ro-order-note');
    if (!el) return;
    const m = RSO.ORDERS.find((x) => Number(x.id) === Number(S.params.order));
    el.innerHTML = m ? '<b>' + TK.esc(m.name) + '</b>：' + TK.esc(m.note) : '';
  }

  function equation(d) {
    let s = d.yname + ' = ' + d.beta[0].toFixed(4);
    d.terms.slice(1).forEach((nm, i) => {
      const b = d.beta[i + 1];
      s += ' ' + (b >= 0 ? '+' : '−') + ' ' + Math.abs(b).toFixed(4) + '·' + nm;
    });
    return s;
  }

  function paint() {
    if (!S.data) return;
    if (S.pair >= S.data.pairs.length) S.pair = 0;
    const [i, j] = S.data.pairs[S.pair];
    const pairName = S.data.names[i] + '-' + S.data.names[j];
    const title = S.style.title || (S.data.order === 1 ? '一阶 · ' : '二阶 · ') + pairName;
    const st = Object.assign({}, S.style, { title });
    let svg;
    try { svg = RSO.render(S.data, S.pair, st); }
    catch (err) {
      ui.setStatus('曲面渲染失败：' + err.message);
      return;
    }
    const tabs = '<div style="display:flex;gap:6px;margin:2px 0 6px">'
      + S.data.pairs.map((p, k) => {
        const nm = S.data.names[p[0]] + '-' + S.data.names[p[1]];
        const on = k === S.pair;
        return '<button class="btn sm' + (on ? ' primary' : '') + '" data-pair="' + k + '">'
          + TK.esc(nm) + '</button>';
      }).join('') + '</div>';
    ui.setPlot(tabs + svg);

    ui.setChips('<span class="chip">样本 <b>' + S.data.n + '</b></span>'
      + '<span class="chip">因子 <b>' + S.data.names.length + '</b></span>'
      + '<span class="chip ok">' + TK.esc(S.data.order === 2 ? '二阶' : '一阶') + ' <b>'
      + S.data.kparam + '</b> 参数</span>'
      + '<span class="chip">R² <b>' + S.data.r2.toFixed(4) + '</b></span>'
      + '<span class="chip">调整 R² <b>' + S.data.adjR2.toFixed(4) + '</b></span>');
    const sig = S.data.terms.map((nm, k) => [nm, S.data.p[k]])
      .filter((x) => x[1] < 0.05).map((x) => x[0]);
    ui.setStatus(equation(S.data) + '；R²=' + S.data.r2.toFixed(4)
      + '，调整 R²=' + S.data.adjR2.toFixed(4)
      + '；显著项(p<0.05)：' + (sig.length ? sig.join(', ') : '无')
      + (S.data.stationary ? '；极大点 ' + S.data.stationary.map((v) => v.toFixed(3)).join(', ')
        + '，预测 ' + S.data.yname + '=' + S.data.yOpt.toFixed(4) : ''));
  }

  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.data = RSO.compute(S.rows, S.params.order);
      paint();
    } catch (err) {
      console.error(err);
      S.data = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 3) throw new Error('至少要有表头和两行数据');
    S.rows = rows;
    const heads = (rows[0] || []).map((s) => String(s == null ? '' : s).trim()).filter(Boolean);
    const msg = view.querySelector('#ro-msg');
    if (msg) msg.innerHTML = '<b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + heads.length + ' 列；因变量 = '
      + TK.esc(heads[0]) + '，自变量 = ' + TK.esc(heads.slice(1).join(', ')) + '。';
    const nameEl = view.querySelector('#ro-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/rsopt/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（15 行中心复合设计，OD ~ A+B+C）');
      run();
    } catch (err) {
      Tools.toast('示例数据取不到：' + err.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      setTable(rows, file.name);
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#ro-pick').addEventListener('click', () => view.querySelector('#ro-drop').click());
  view.querySelector('#ro-demo').addEventListener('click', loadDemo);
  view.querySelector('#ro-run').addEventListener('click', run);
  view.querySelector('#ro-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download(RSO.toCsv(S.data), 'rsopt_' + S.params.order + '_' + Tools.stamp() + '.csv');
  });
  /* 因子对按钮在 #tk-plot 里被重绘，事件委托挂在外层 view 上 */
  view.addEventListener('click', (e) => {
    const b = e.target.closest('[data-pair]');
    if (!b) return;
    S.pair = Number(b.dataset.pair);
    paint();
  });

  view.querySelector('#ro-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, RSO.DEFAULT_STYLE);
    S.params = { order: 1 };
    S.pair = 0;
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    notes();
    if (S.rows) run();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ro-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.rsopt', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#ro-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#ro-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });

  ui.bind(S, (path) => {
    if (path === 'params.order') { notes(); if (S.rows) run(); return; }
    if (S.data) paint();
  });

  ui.onExport(() => 'rsopt_' + S.params.order + '_' + Tools.stamp());

  (async function init() {
    notes();
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.rsopt') || 'null');
      if (saved) {
        if (saved.style) S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        view.querySelectorAll('[data-bind]').forEach((el) => {
          const v = TK.getPath(S, el.dataset.bind);
          if (el.type === 'checkbox') el.checked = !!v;
          else if (v != null) el.value = v;
          else el.value = '';
        });
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
