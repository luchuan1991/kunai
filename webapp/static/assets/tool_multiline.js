/* 多组显著性折线图（页面版）：每个 X 位置对全部组做一次整体检验，最高组上方标星号
 * 页签：参数选择 / 上传数据 / 图形设置 / 说明
 */
Pages.tool_multiline = function (view, it) {
  const S = {
    rows: null, data: null,
    params: { test: 'anova', err: 'sem' },
    style: Object.assign({}, MULTILINE.DEFAULT_STYLE, { colors: MULTILINE.DEFAULT_STYLE.colors.slice() }),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '三组及以上在每个变量上的均值 ± 误差棒用折线连接，整体检验显著时标星号',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({ key: 'params.test', label: '差异算法', type: 'select',
      options: MULTILINE.TESTS.map((m) => ({ v: m.id, t: m.name })) }, S.params.test)
    + '<div class="tk-note" id="ml-test-note"></div>'
    + TK.field({ key: 'params.err', label: '误差棒', type: 'select',
      options: MULTILINE.ERRORS.map((e) => ({ v: e.id, t: e.name })) }, S.params.err)
    + '<div class="tk-note" id="ml-err-note"></div>'
    + '<div class="tk-hint">分组须为三组及以上；两组请用「两组显著性折线图」。'
    + '两种算法都是整体检验，只能说明「至少有一组不同」，具体哪两组不同需事后检验。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="ml-name">文件名</label>'
    + '<input id="ml-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="ml-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ml-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-field"><label for="ml-recent">最近上传</label>'
    + '<select id="ml-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="ml-drop">把数据表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列分组 ID、第二列变量 ID、第三列数值</span></div>'
    + '<div id="ml-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="ml-msg" style="margin-top:10px">'
    + '分组须为三组及以上；每个变量下每组建议至少 3 个重复。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ml-run">上传并出图</button>'
    + '<button class="btn sm" id="ml-csv">导出差异表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const colorFields = MULTILINE.DEFAULT_STYLE.colors.map((c, i) =>
    TK.field({ key: 'style.colors.' + i, label: '分组' + (i + 1) + ' 颜色', type: 'color' }, c)).join('');

  ui.pane('图形设置',
    sec('图形颜色', colorFields)
    + sec('折线与误差棒',
      TK.field({ key: 'style.lineWidth', label: '折线粗细', type: 'range', min: 0.6, max: 4, step: 0.1 }, S.style.lineWidth)
      + TK.field({ key: 'style.pointSize', label: '标记大小', type: 'range', min: 1.5, max: 6, step: 0.2 }, S.style.pointSize)
      + TK.field({ key: 'style.errorWidth', label: '误差线粗细', type: 'range', min: 0.4, max: 2.4, step: 0.1 }, S.style.errorWidth)
      + TK.field({ key: 'style.capSize', label: '误差线端点', type: 'range', min: 0, max: 6, step: 0.5 }, S.style.capSize))
    + sec('差异值设置',
      TK.field({ key: 'style.showStars', label: '显示显著性星号', type: 'switch' }, S.style.showStars)
      + TK.field({ key: 'style.starSize', label: '星号字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.starSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xTitle', label: 'X轴标题', type: 'text' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y轴标题', type: 'text' }, S.style.yTitle)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.fontSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.fontSize)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.showGrid', label: '显示横向网格线', type: 'switch' }, S.style.showGrid))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '图宽', type: 'range', min: 460, max: 1200, step: 20 }, S.style.width)
      + TK.field({ key: 'style.height', label: '图高', type: 'range', min: 300, max: 820, step: 20 }, S.style.height)
      + TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ml-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="ml-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画什么</b>：每个变量处算出各组均值，用折线连起来、带误差棒；'
    + '同一变量下对全部组做一次整体检验，显著就在最高那一组的上方标星号，不显著留空。</p>'
    + '<p><b>数据格式</b>：三列长表——分组 ID / 变量 ID / 数值。分组须三组及以上，'
    + '变量按在表中出现的顺序排列。缺失值留空，该点不参与均值与检验。</p>'
    + '<p><b>差异算法</b>：ANOVA 是单因素方差分析，用 F 统计量比较各组均值，'
    + '要求数据近似正态、各组方差相近；Kruskal-Wallis 用秩和与 χ² 统计量，'
    + '不要求正态与方差齐，适合等级资料或明显偏态的数据。'
    + '方差不齐时 ANOVA 的 p 会偏小，可改用 Kruskal-Wallis 或 Welch ANOVA 复核。</p>'
    + '<p><b>误差棒</b>：标准误 = SD/√n；标准差反映个体离散程度；'
    + '置信度 = 95% CI = t₀.₉₇₅,ₙ₋₁ · SD/√n。</p>'
    + '<p><b>星号</b>：***&lt;0.001、**&lt;0.01、*&lt;0.05，否则不显示（平台版式不写 ns）。'
    + '整体系列检验显著只说明「至少有一组不同」，不指明是哪两组，需要事后检验（如 Tukey、Dunn）。</p>'
    + '<p><b>示例数据</b>：A / B / C 三组 × 8 个月 × 每组 10 个重复（240 行）。'
    + 'ANOVA：Jan F=2.44 p=0.106 不显著，其余 7 个月 p 均 &lt;0.001；'
    + '切到 Kruskal-Wallis 后 Feb 从 *** 降为 *（H=8.64，p=0.013）。</p>'
    + '<p><b>边界</b>：每个变量各做一次整体检验，8 次未做多重比较校正；'
    + 'Kruskal-Wallis 的 p 用 χ² 近似（含 ties 校正），每组样本很少时偏保守。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';
  function renderGrid() {
    const el = view.querySelector('#ml-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。点「示例数据」或把表拖进来。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 6);
    let h = '<div style="max-height:236px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr>' + (t[0] || []).slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 12).forEach((r) => {
      h += '<tr>' + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j === 2)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 11 行。</div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function notes() {
    const m = MULTILINE.TESTS.find((x) => x.id === S.params.test);
    const e = MULTILINE.ERRORS.find((x) => x.id === S.params.err);
    const t1 = view.querySelector('#ml-test-note');
    const t2 = view.querySelector('#ml-err-note');
    if (t1) t1.innerHTML = m ? '<b>' + TK.esc(m.name) + '</b>：' + TK.esc(m.note) : '';
    if (t2) t2.innerHTML = e ? '当前误差棒：<b>' + TK.esc(e.name) + '</b>' : '';
  }
  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(MULTILINE.render(S.data, S.style));
    } catch (err) {
      ui.setStatus('出图失败：' + err.message);
      return;
    }
    const sig = S.data.tests.filter((t) => t.star !== 'ns').length;
    ui.setChips('<span class="chip">分组 <b>' + S.data.k + '</b></span>'
      + '<span class="chip">变量 <b>' + S.data.xs.length + '</b></span>'
      + '<span class="chip">观测 <b>' + S.data.nObs + '</b></span>'
      + '<span class="chip ok">显著 <b>' + sig + '/' + S.data.tests.length + '</b></span>');
    const errName = (MULTILINE.ERRORS.find((e) => e.id === S.params.err) || {}).name;
    ui.setStatus(S.data.k + ' 组（' + S.data.names.join(' / ') + '）× ' + S.data.xs.length + ' 个变量；'
      + (S.params.test === 'kruskal' ? 'Kruskal-Wallis 整体检验' : 'ANOVA 整体检验')
      + '；误差棒 ' + errName + '；' + sig + ' 个变量显著。');
  }
  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.data = MULTILINE.compute(S.rows, { test: S.params.test, err: S.params.err });
      paint();
    } catch (err) {
      console.error(err);
      S.data = null;
      ui.setChips(''); ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }
  function setTable(rows, label) {
    if (!rows || rows.length < 3) throw new Error('至少表头和两行数据');
    S.rows = rows;
    const msg = view.querySelector('#ml-msg');
    if (msg) msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
      + Math.max.apply(null, rows.map((r) => (r || []).length)) + ' 列；三列长表（分组 / 变量 / 数值）。';
    const nameEl = view.querySelector('#ml-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }
  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/multiline/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（A/B/C × 8 个月 × 10 重复）');
      run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }
  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      setTable(rows, file.name);
      run();
    } catch (e) { console.error(e); Tools.toast('读取失败：' + e.message, true); }
  }

  view.querySelector('#ml-pick').addEventListener('click', () => view.querySelector('#ml-drop').click());
  view.querySelector('#ml-demo').addEventListener('click', loadDemo);
  view.querySelector('#ml-run').addEventListener('click', run);
  view.querySelector('#ml-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download('\ufeff' + MULTILINE.toCsv(S.data), 'multi_group_line_' + S.params.test + '_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#ml-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, MULTILINE.DEFAULT_STYLE, { colors: MULTILINE.DEFAULT_STYLE.colors.slice() });
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ml-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.multiline', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#ml-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#ml-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });
  ui.bind(S, (path) => {
    if (path.indexOf('params.') === 0) { notes(); if (S.rows) run(); return; }
    if (S.data) paint();
  });
  ui.onExport(() => 'multi_group_line_' + S.params.test + '_' + Tools.stamp());

  (async function init() {
    notes(); renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.multiline') || 'null');
      if (saved) {
        if (saved.style) {
          S.style = Object.assign(S.style, saved.style);
          S.style.colors = (saved.style.colors || S.style.colors).slice();
        }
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
