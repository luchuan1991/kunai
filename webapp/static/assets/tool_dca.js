/* DCA 曲线（自定义模型）
 *
 * 一张表、一张图：首列结局，其余列各模型的预测值。参数只有阈值范围与线的样式，
 * 因为 DCA 本身没有可"调"的东西——净获益是定义出来的，不是拟合出来的。
 */
Pages.tool_dca = function (view, it) {
  const PRESET = {
    width: 760, height: 520,
    title: 'Decision Curve Analysis', subtitle: '', xLabel: '', yLabel: '',
    font: 'Arial', titleSize: 15, axisSize: 10, legendSize: 8.5,
    titleColor: '#1c2230', titleBold: true,
    lineWidth: 1.2,
    showAll: true, showNone: true, showLegend: true, showNote: true,
    allColor: '#5E35B1', noneColor: '#C62828', bg: '#ffffff',
  };
  const DEFAULTS = { from: 0.01, to: 0.9, step: 0.01 };

  const S = {
    rows: null, data: null, res: null, name: '',
    params: Object.assign({}, DEFAULTS),
    style: JSON.parse(JSON.stringify(PRESET)),
    running: false, statusText: '', dirty: false,
  };

  const ui = TK.shell(view, {
    title: it.name || 'DCA 曲线（自定义模型）',
    sub: '净获益 = 真阳性 − 假阳性 × 阈值权重：曲线高于 All 与 None 的那段阈值，才值得用',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="dc-name">文件名</label>'
    + '<input id="dc-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 10px">'
    + '<button class="btn sm primary" id="dc-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="dc-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-drop" id="dc-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列结局 0/1，其余列是各模型的预测值</span></div>'
    + '<textarea class="tk-input tk-area" id="dc-text" spellcheck="false" style="height:86px;margin-top:8px" '
    + 'placeholder="或直接粘贴：Tab / 逗号分隔，第一行是列名"></textarea>'
    + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="dc-parse">解析粘贴内容</button></div>'
    + '<div id="dc-grid" style="margin-top:8px"></div>'
    + '<div class="tk-hint" id="dc-msg">首列是结局（0/1），其余每列一个模型。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary dc-run">开始绘图</button>'
    + '<button class="btn sm" id="dc-csv">导出净获益表</button></div>'
    + '<div class="tk-hint" id="dc-dirty" style="margin-top:6px"></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN = [2];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: ['Arial', 'Times', 'Georgia', 'SimHei', 'Microsoft YaHei'],
      }, S.style.font)
      + TK.field({ key: 'style.axisSize', label: '坐标字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.legendSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画' }, S.style.title)
      + TK.field({ key: 'style.subtitle', label: '副标题', type: 'text', ph: '留空不画' }, S.style.subtitle)
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 22, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '</div>'
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold))
    + sec('图形设置',
      TK.field({ key: 'params.from', label: '阈值起点', type: 'number', num: true, step: 0.01, min: 0.01, max: 0.5 }, S.params.from)
      + TK.field({ key: 'params.to', label: '阈值终点', type: 'number', num: true, step: 0.01, min: 0.3, max: 0.99 }, S.params.to)
      + TK.field({
        key: 'params.step', label: '阈值步长', type: 'number', num: true, step: 0.005, min: 0.002, max: 0.05,
        tip: '步长越小曲线越细，但净获益在阈值上是分段常数：步长 0.01 已经能看到每一处跳变，'
          + '再细只是把同一条折线画得更密。',
      }, S.params.step)
      + TK.field({ key: 'style.lineWidth', label: '曲线粗细', type: 'range', min: 0.6, max: 3, step: 0.1 }, S.style.lineWidth)
      + TK.field({ key: 'style.showAll', label: '显示 All（全部干预）', type: 'switch' }, S.style.showAll)
      + TK.field({ key: 'style.showNone', label: '显示 None（不干预）', type: 'switch' }, S.style.showNone)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.xLabel', label: 'X 轴标题', type: 'text', ph: 'Risk Threshold' }, S.style.xLabel)
      + TK.field({ key: 'style.yLabel', label: 'Y 轴标题', type: 'text', ph: 'Net Benefit' }, S.style.yLabel)
      + TK.field({ key: 'style.showNote', label: '显示脚注', type: 'switch' }, S.style.showNote)
      + '<div class="tk-row"><button class="btn sm primary dc-run">重新计算</button></div>')
    + sec('图形颜色',
      TK.field({ key: 'style.allColor', label: 'All 线颜色', type: 'color' }, S.style.allColor)
      + TK.field({ key: 'style.noneColor', label: 'None 线颜色', type: 'color' }, S.style.noneColor)
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg)
      + '<div class="tk-hint">各模型的颜色按调色板顺序分配（黑、暗红、绿、蓝、紫、橙…），与图例一一对应。</div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="dc-preset">参数复原</button>'
    + '<button class="btn sm primary" id="dc-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>净获益在算什么</b>：设阈值为 <i>pt</i>，把预测风险 ≥ <i>pt</i> 的人判为阳性并干预。'
      + '此时 <b>NB = TP/n − (FP/n) × pt/(1−pt)</b>。第二项是误伤代价：'
      + '阈值 0.2 时一个假阳性抵 0.25 个真阳性，阈值 0.5 时抵一个——阈值越高，越不能容忍误判。</p>'
    + '<p><b>两条参考线</b>：<b>All</b> 是"全都干预"，随阈值单调下降，降得很快；'
      + '<b>None</b> 是"都不干预"，恒为 0。模型曲线只有在某段阈值区间里同时高于这两条线，'
      + '才说明"按这个阈值筛人"比"全干预"和"全不干预"都划算。这个区间就是图要回答的问题。</p>'
    + '<p><b>为什么阈值只画到 0.9</b>：<i>pt</i> 接近 1 时 pt/(1−pt) 会冲到几十上百，'
      + 'All 线掉到 −80 这种量级，把整个 y 轴压扁；临床上 0.9 以上也几乎没人用。'
      + '需要看可以自己在「图形设置」里把终点调到 0.99。</p>'
    + '<p><b>预测值不是概率怎么办</b>：DCA 要求输入是 0–1 的概率。如果某列是表达量或评分'
      + '（比如本例 0–25），直接当概率会让所有人在所有阈值下都被判阳性，模型曲线退化成 All 线。'
      + '本页会自动检测范围：全在 [0,1] 就按概率用，否则按 min-max 归一到 [0,1]，并在状态栏写明。'
      + '<b>min-max 只是粗转换</b>，严格的 DCA 应该先用 logistic 回归把评分校准成概率再画。</p>'
    + '<p><b>怎么读"有没有用"</b>：两条曲线在 0.05–0.4 这段拉开距离、且模型明显高于 All，'
      + '通常说明有临床价值；如果模型曲线几乎贴着 All 或一直低于 None，'
      + '说明这个指标在临床上帮不上忙。曲线交叉点对应"用与不用打平"的阈值。</p>'
    + '<p><b>出处</b>：Vickers AJ, Elkin EB. Decision curve analysis: a novel method for evaluating '
      + 'prediction models. <i>Med Decis Making</i> 2006, 26(6):565–574. PMID:17099194；'
      + 'Vickers AJ, van Calster B, Steyerberg EW. Net benefit approaches to the evaluation of '
      + 'prediction models, molecular markers, and diagnostic tests. <i>BMJ</i> 2016, 352:i6. PMID:26785753。</p>'
    + '</div>');

  /* ---------------- 预览表 ---------------- */
  function letter(i) { return String.fromCharCode(65 + (i % 26)); }
  function cell(v, head, num) {
    const t = v == null ? '' : String(v);
    return '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;max-width:110px;'
      + 'overflow:hidden;text-overflow:ellipsis;' + (head ? 'font-weight:600;' : '')
      + (num ? 'text-align:right;font-variant-numeric:tabular-nums;' : '') + '" title="'
      + TK.esc(t) + '">' + TK.esc(t) + '</td>';
  }
  function renderGrid() {
    const host = view.querySelector('#dc-grid');
    if (!host) return;
    const rows = S.rows;
    if (!rows || !rows.length) { host.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。</div>'; return; }
    const head = rows[0];
    const nCol = Math.min(head.length, 6);
    const nRow = Math.min(rows.length - 1, 8);
    let h = '<div style="max-height:180px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (_, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr>'
      + '<tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + head.slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>' + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j > 0)).join('') + '</tr>';
    }
    host.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 '
      + nRow + ' 行 · ' + (rows.length - 1) + ' 行 × ' + head.length + ' 列</div>';
  }

  /* ---------------- 绘图 ---------------- */
  function paint() {
    if (!S.res) return;
    ui.setPlot(DCAF.dcaFig(S.data, S.res, S.style));
    const d = S.data;
    const best = S.res.series.slice().sort((a, b) => {
      const ga = Math.max.apply(null, a.nb.map((v, k) => v - S.res.all[k]));
      const gb = Math.max.apply(null, b.nb.map((v, k) => v - S.res.all[k]));
      return gb - ga;
    })[0];
    ui.setChips('<span class="chip">n <b>' + d.n + '</b></span>'
      + '<span class="chip">阳性 <b>' + d.nPos + '</b></span>'
      + '<span class="chip">患病率 <b>' + (d.prev * 100).toFixed(1) + '%</b></span>'
      + '<span class="chip">模型 <b>' + d.models.length + '</b></span>'
      + '<span class="chip ok">最佳 <b>' + TK.esc(best ? best.name : '—') + '</b></span>');
    const el = document.getElementById('tk-status');
    if (el) el.textContent = S.statusText;
  }

  function statusOf(from, to) {
    const d = S.data;
    return d.n + ' 例（阳性 ' + d.nPos + ' / 阴性 ' + d.nNeg + '，患病率 ' + (d.prev * 100).toFixed(1)
      + '%）；' + d.models.length + ' 个模型；阈值 ' + from.toFixed(2) + '–' + to.toFixed(2)
      + '（' + S.res.pts.length + ' 点）'
      + (d.normalized.length
        ? '；' + d.normalized.join('、') + ' 不在 0–1，已按 min-max 归一化'
        : '；全部列都在 0–1，按概率直接使用')
      + (d.dropped ? '；' + d.dropped + ' 行结局为空已剔除' : '');
  }

  function computeNow() {
    if (!S.data) return;
    const from = Math.max(0.01, Math.min(0.5, +S.params.from || 0.01));
    const to = Math.max(from + 0.05, Math.min(0.99, +S.params.to || 0.9));
    const step = Math.max(0.002, Math.min(0.05, +S.params.step || 0.01));
    S.res = DCA.compute(S.data, { from, to, step });
    /* 阈值一改，曲线点数与范围都变了，状态栏也要跟着改，否则显示的还是上一次的范围 */
    S.statusText = statusOf(from, to);
    paint();
  }

  async function run() {
    if (S.running) return;
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    S.running = true;
    const btns = view.querySelectorAll('.dc-run');
    btns.forEach((b) => { if (!b.dataset.label) b.dataset.label = b.textContent; b.disabled = true; b.textContent = '计算中…'; });
    const t0 = performance.now();
    try {
      const data = DCA.parse(S.rows);
      S.data = data;
      const from = Math.max(0.01, Math.min(0.5, +S.params.from || 0.01));
      const to = Math.max(from + 0.05, Math.min(0.99, +S.params.to || 0.9));
      const step = Math.max(0.002, Math.min(0.05, +S.params.step || 0.01));
      S.res = DCA.compute(data, { from, to, step });
      S.dirty = false;

      const secs = ((performance.now() - t0) / 1000).toFixed(2);
      S.statusText = statusOf(from, to) + '；用时 ' + secs + 's';
      const dirty = view.querySelector('#dc-dirty');
      if (dirty) dirty.textContent = '当前结果已生效。改线宽/字号/颜色不会重算。';
      paint();
      Tools.toast('完成：' + data.models.length + ' 条曲线');
    } catch (e) {
      console.error(e);
      S.res = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(e.message) + '</div>');
      Tools.toast(e.message, true);
    } finally {
      S.running = false;
      btns.forEach((b) => { b.disabled = false; b.textContent = b.dataset.label || '开始绘图'; });
    }
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 12) throw new Error('至少要有表头和 11 行样本');
    S.rows = rows;
    S.name = label;
    const el = view.querySelector('#dc-name');
    if (el) el.value = label;
    const head = rows[0].map((v) => String(v == null ? '' : v).trim());
    const msg = view.querySelector('#dc-msg');
    if (msg) {
      msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × ' + head.length
        + ' 列；结局列 <b>' + TK.esc(head[0] || '—') + '</b>，模型 ' + Math.max(0, head.length - 1) + ' 个。';
    }
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/dca/demo_data.json', { cache: 'no-store' })).json();
      setTable(d.rows, '示例 · 232 例 / 4 个模型评分');
      await run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      setTable(rows, file.name);
      await run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelectorAll('.dc-run').forEach((b) => b.addEventListener('click', run));
  view.querySelector('#dc-pick').addEventListener('click', () => view.querySelector('#dc-drop').click());
  view.querySelector('#dc-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#dc-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelector('#dc-parse').addEventListener('click', async () => {
    const txt = view.querySelector('#dc-text').value.trim();
    if (!txt) { Tools.toast('先把表粘进来', true); return; }
    try {
      setTable(Tools.parseCsv(txt), '粘贴数据');
      await run();
    } catch (e) { Tools.toast(e.message, true); }
  });

  view.querySelector('#dc-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先绘图，再导出', true); return; }
    Tools.download(DCA.csvOf(S.res, S.data), 'DCA_netbenefit_' + Tools.stamp() + '.csv', 'text/csv');
  });

  view.querySelector('#dc-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    S.params = Object.assign({}, DEFAULTS);
    syncDom();
    if (S.data) { computeNow(); }
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#dc-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.dca', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    view.querySelectorAll('[data-for]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.for);
      el.textContent = v == null ? '' : v;
    });
  }

  ui.bind(S, (path) => {
    if (/^params\./.test(path)) {
      /* 阈值参数变了才需要重算净获益；其余都是重画 */
      clearTimeout(S._t);
      S._t = setTimeout(() => { computeNow(); }, 200);
      return;
    }
    paint();
  });

  ui.onExport(() => 'DCA_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.dca') || 'null');
      if (saved) {
        if (saved.style) S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
