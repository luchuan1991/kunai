/* 差异气泡图（页面版）
 * 两张表：数据一（物质 / 亚群 / 样本表达量）+ 数据二（样本 → 分组）
 * → 每个物质 log2FC 与检验 P 值，气泡大小 = -log10(P)，颜色按亚群区分。
 * 页签：参数选择 / 上传数据 / 图形设置 / 说明
 */
Pages.tool_diffbubble = function (view, it) {
  const S = {
    rows: [null, null], data: null,
    params: { test: 't_test' },
    style: Object.assign({}, DBUB.DEFAULT_STYLE),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '横轴 log2FC、纵轴亚群、气泡大小标显著性、颜色分亚群；一份图看清各亚群的差异分布',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({ key: 'params.test', label: '差异算法', type: 'select',
      options: DBUB.TESTS.map((m) => ({ v: m.id, t: m.name })) }, S.params.test)
    + '<div class="tk-note" id="db-test-note"></div>'
    + '<div class="tk-hint">分组表里<b>第一组是实验组、第二组是对照组</b>；'
    + 'log2FC = log2(实验组均值 / 对照组均值)，写反了整张图会左右颠倒。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  const block = (n, title, hint) =>
    '<div class="tk-field" style="margin-top:' + (n === 1 ? '0' : '14px') + '"><label>'
    + title + '</label></div>'
    + '<div class="tk-row" style="gap:6px;margin:4px 0 6px">'
    + '<button class="btn sm primary" id="db-pick' + n + '" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="db-demo' + n + '" style="flex:1">示例数据</button></div>'
    + '<input id="db-name' + n + '" class="tk-input" readonly placeholder="' + title + '文件名">'
    + '<div class="tk-drop" id="db-drop' + n + '" style="margin-top:6px">' + hint + '</div>'
    + '<div id="db-grid' + n + '" style="margin-top:6px"></div>';

  ui.pane('上传数据',
    block(1, '数据一（物质 × 亚群 × 样本）', '数据一拖进来：物质 ID / 亚群 / 各样本表达量')
    + block(2, '数据二（样本分组）', '数据二拖进来：首列样本、次列分组')
    + '<div class="tk-hint" id="db-msg" style="margin-top:10px">'
    + '两张表都要载入才出图。数据二可以不带表头，首行直接就是数据。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="db-run">上传并出图</button>'
    + '<button class="btn sm" id="db-csv">导出差异表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图形颜色',
      TK.field({ key: 'style.palette', label: '配色方案', type: 'select',
        options: DBUB.PALETTES.map((p) => ({ v: p.id, t: p.name })) }, S.style.palette)
      + TK.field({ key: 'style.colorAlpha', label: '气泡透明度', type: 'range', min: 0.3, max: 1, step: 0.02 }, S.style.colorAlpha)
      + TK.field({ key: 'style.edgeWidth', label: '描边粗细', type: 'range', min: 0, max: 1.2, step: 0.05 }, S.style.edgeWidth))
    + sec('气泡设置',
      TK.field({ key: 'style.bubbleScale', label: '气泡整体缩放', type: 'range', min: 0.5, max: 2, step: 0.05 }, S.style.bubbleScale)
      + TK.field({ key: 'style.jitter', label: '行内抖动', type: 'range', min: 0, max: 0.45, step: 0.01 }, S.style.jitter)
      + TK.field({ key: 'style.showZero', label: '显示 0 处虚线', type: 'switch' }, S.style.showZero))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xTitle', label: 'X轴标题', type: 'text' }, S.style.xTitle)
      + TK.field({ key: 'style.fontSize', label: '刻度字号', type: 'range', min: 4, max: 14, step: 0.5 }, S.style.fontSize)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.legendY', label: '图例垂直位置', type: 'range', min: 0.1, max: 0.9, step: 0.01 }, S.style.legendY))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '图宽', type: 'range', min: 520, max: 1300, step: 20 }, S.style.width)
      + TK.field({ key: 'style.height', label: '图高', type: 'range', min: 320, max: 900, step: 20 }, S.style.height)
      + TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="db-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="db-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>怎么读</b>：每一行是一个亚群（第二列 Class），行内的气泡就是该亚群下的各个物质。'
    + '气泡越靠右说明在实验组里越高（log2FC &gt; 0），越靠左说明越低；'
    + '气泡越大说明差异越显著（-log10(P) 越大）。虚线是 log2FC = 0，也就是两组没有差别的位置。</p>'
    + '<p><b>为什么同一行里气泡会上下错开</b>：同一亚群内物质很多，横坐标又常常挤在很窄的区间，'
    + '完全对齐会糊成一条线，所以在大幅抖动范围内随机上下散开，只为看得清，不代表任何数值。</p>'
    + '<p><b>差异算法</b>：t_test 用 Welch 校正（方差不齐），与 R t.test 默认一致；'
    + 'wilcox_test 是 Mann-Whitney U 秩和检验，不要求正态。'
    + 'log2FC 一律用 log2(实验组均值 / 对照组均值)。</p>'
    + '<p><b>样本要求</b>：分组表里第一组视为实验组、第二组视为对照组，每组至少 2 个样本（需重复实验）。'
    + '表达量矩阵的列名必须与分组表的样本名完全一致，对不上的样本会被忽略。</p>'
    + '<p><b>示例数据</b>：3655 个脂质 × 18 个亚群 × 6 个样本（A 组 3 例、B 组 3 例）。'
    + 'Welch t：P&lt;0.05 的 761 个（20.8%），最大 -log10(P) = 4.77。'
    + '换 Wilcoxon 后一个都不显著——3 vs 3 时秩和检验最小 p≈0.1，这是方法本身的限制，不是算错。</p>'
    + '<p><b>边界</b>：每组只有 3 例时 t 检验的正态性假设很勉强，气泡大小只适合横向比较；'
    + '亚群之间气泡大小可直接比（同一映射），但不要跨图比。图中未做多重比较校正。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';
  function renderGrid(n) {
    const el = view.querySelector('#db-grid' + n);
    if (!el) return;
    const t = S.rows[n - 1];
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:8px">数据' + n + ' 还没有载入。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, n === 1 ? 7 : 3);
    let h = '<div style="max-height:150px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr>' + (t[0] || []).slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 7).forEach((r) => {
      h += '<tr>' + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j >= 2 && n === 1)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function notes() {
    const m = DBUB.TESTS.find((x) => x.id === S.params.test);
    const el = view.querySelector('#db-test-note');
    if (el) el.innerHTML = m ? '<b>' + TK.esc(m.name) + '</b>：' + TK.esc(m.note) : '';
  }
  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(DBUB.render(S.data, S.style));
    } catch (err) {
      ui.setStatus('出图失败：' + err.message);
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip">亚群 <b>' + d.classes.length + '</b></span>'
      + '<span class="chip">物质 <b>' + d.n + '</b></span>'
      + '<span class="chip ' + (d.nSig ? 'ok' : '') + '">P&lt;0.05 <b>' + d.nSig + '</b></span>'
      + '<span class="chip">最大 -log10P <b>' + d.nlpMax.toFixed(2) + '</b></span>');
    ui.setStatus(d.gExp + ' vs ' + d.gCtl + '（实验组 ' + d.sExp.join('、') + ' / 对照组 '
      + d.sCtl.join('、') + '）' + (d.method === 'wilcox_test' ? 'Mann-Whitney U' : 'Welch t')
      + '：' + d.n + ' 个物质，' + d.nSig + ' 个 P<0.05（' + (d.nSig / d.n * 100).toFixed(1)
      + '%），log2FC 范围 ' + d.xLo.toFixed(1) + ' ~ ' + d.xHi.toFixed(1) + '。');
  }
  function run() {
    if (!S.rows[0] || !S.rows[1]) { Tools.toast('数据一和数据二都要载入', true); return; }
    try {
      S.data = DBUB.compute(S.rows[0], S.rows[1], { test: S.params.test });
      paint();
    } catch (err) {
      console.error(err);
      S.data = null;
      ui.setChips(''); ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }
  function setTable(n, rows, label) {
    if (!rows || rows.length < 2) throw new Error('数据' + n + ' 至少要有表头和一行数据');
    S.rows[n - 1] = rows;
    const nameEl = view.querySelector('#db-name' + n);
    if (nameEl) nameEl.value = label;
    renderGrid(n);
    const msg = view.querySelector('#db-msg');
    if (msg) {
      const a = S.rows[0] ? (S.rows[0].length - 1) + ' 个物质' : '未载入';
      const b = S.rows[1] ? (S.rows[1].length - 1) + ' 行分组' : '未载入';
      msg.innerHTML = '数据一：<b>' + TK.esc(a) + '</b>；数据二：<b>' + TK.esc(b) + '</b>。';
    }
  }
  async function loadDemo(n) {
    try {
      const txt = await (await fetch('/static/tools/diffbubble/demo' + n + '.csv', { cache: 'no-store' })).text();
      setTable(n, Tools.parseCsv(txt), '示例数据（' + (n === 1 ? '3655 个脂质 × 18 亚群 × 6 样本' : 'A1-A3 → A，B1-B3 → B') + '）');
      if (n === 2) run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }
  async function ingest(n, file) {
    try {
      const rows = await XLSXRead(file);
      setTable(n, rows, file.name);
      if (n === 2) run();
    } catch (e) { console.error(e); Tools.toast('读取失败：' + e.message, true); }
  }

  [1, 2].forEach((n) => {
    view.querySelector('#db-pick' + n).addEventListener('click', () => view.querySelector('#db-drop' + n).click());
    view.querySelector('#db-demo' + n).addEventListener('click', () => loadDemo(n));
    Tools.dropzone(view.querySelector('#db-drop' + n), '.xlsx,.xls,.csv,.tsv,.txt', (f) => ingest(n, f));
  });
  view.querySelector('#db-run').addEventListener('click', run);
  view.querySelector('#db-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download('\ufeff' + DBUB.toCsv(S.data), 'diff_bubble_' + S.params.test + '_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#db-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, DBUB.DEFAULT_STYLE);
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#db-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.diffbubble', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  ui.bind(S, (path) => {
    if (path.indexOf('params.') === 0) { notes(); if (S.rows[0] && S.rows[1]) run(); return; }
    if (S.data) paint();
  });
  ui.onExport(() => 'diff_bubble_' + S.params.test + '_' + Tools.stamp());

  (async function init() {
    notes(); renderGrid(1); renderGrid(2);
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.diffbubble') || 'null');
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
    await loadDemo(1);
    await loadDemo(2);
  })();
};
