/* 差异柱状图（页面版）：组 × 指标柱图 + 误差棒 + 第一组对其余组的差异括号
 * 页签：参数选择 / 上传数据 / 图形设置 / 说明
 */
Pages.tool_diffbar = function (view, it) {
  const S = {
    rows: null, data: null,
    params: { test: 't_test', error: 'sd' },
    style: Object.assign({}, DBAR.DEFAULT_STYLE, { colors: DBAR.DEFAULT_STYLE.colors.slice() }),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '首行指标、首列分组：柱状图 + 误差棒，第一组与其余组做差异检验并标显著性',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({ key: 'params.test', label: '差异检测', type: 'select',
      tip: 't_test：合并方差双样本 t 检验；wilcox_test：Mann-Whitney U 秩和检验（正态近似）。',
      options: DBAR.TESTS.map((m) => ({ v: m.id, t: m.name })) }, S.params.test)
    + '<div class="tk-note" id="db-test-note"></div>'
    + TK.field({ key: 'params.error', label: '误差统计计算', type: 'select',
      tip: '标准差反映离散程度；标准误差反映均值的抽样误差。',
      options: DBAR.ERRORS.map((m) => ({ v: m.id, t: m.name })) }, S.params.error)
    + '<div class="tk-hint">缺失值留空即可；柱高用各组非空值计算。'
    + '显著性括号默认连接第一组（首列分组）与其余各组。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="db-name">文件名</label>'
    + '<input id="db-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="db-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="db-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-field"><label for="db-recent">最近上传</label>'
    + '<select id="db-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="db-drop">把数据表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首行为指标名，首列为分组名；缺失值留空</span></div>'
    + '<div id="db-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="db-msg" style="margin-top:10px">'
    + '首列是分组（如 Tg-B1、AMPK+/+），其余每列是一个指标（如 Beclin-1、mTOR）。</div>'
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
  const colorFields = DBAR.DEFAULT_STYLE.colors.slice(0, 6).map((c, i) =>
    TK.field({ key: 'style.colors.' + i, label: '分组' + (i + 1) + '颜色', type: 'color' }, c)).join('');

  ui.pane('图形设置',
    sec('图形颜色', colorFields)
    + sec('图表设置',
      TK.field({ key: 'style.barWidth', label: '柱宽', type: 'range', min: 0.3, max: 0.95, step: 0.05 }, S.style.barWidth)
      + TK.field({ key: 'style.lineWidth', label: '误差线粗细', type: 'range', min: 0.4, max: 2.5, step: 0.1 }, S.style.lineWidth)
      + TK.field({ key: 'style.capSize', label: '误差线端点', type: 'range', min: 1, max: 7, step: 0.5 }, S.style.capSize))
    + sec('差异值设置',
      TK.field({ key: 'style.showBrackets', label: '显示显著性括号', type: 'switch' }, S.style.showBrackets)
      + TK.field({ key: 'style.bracketSize', label: '星号字号', type: 'range', min: 6, max: 13, step: 0.5 }, S.style.bracketSize)
      + TK.field({ key: 'style.bracketStep', label: '括号层间距', type: 'range', min: 0.015, max: 0.08, step: 0.005 }, S.style.bracketStep))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xTitle', label: 'X轴标题', type: 'text', ph: '留空不显示' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y轴标题', type: 'text' }, S.style.yTitle)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.fontSize', label: '刻度字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.fontSize)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '图宽', type: 'range', min: 560, max: 1200, step: 20 }, S.style.width)
      + TK.field({ key: 'style.height', label: '图高', type: 'range', min: 380, max: 820, step: 20 }, S.style.height)
      + TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="db-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="db-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画什么</b>：每个指标下按分组画柱，柱高是均值，误差棒是标准差（默认）或标准误差；'
    + '顶部括号连接第一组与其余组，标出两两差异检验的显著性：'
    + 'p&lt;0.001 ***、&lt;0.01 **、&lt;0.05 *，否则 ns。</p>'
    + '<p><b>差异检测</b>：t_test 用合并方差双样本 t 检验，要求近似正态、方差齐性；'
    + 'wilcox_test 用 Mann-Whitney U 秩和检验，非参数、对离群值稳健，p 为正态近似，'
    + '与 R 在小样本下的精确 p 会有差异。</p>'
    + '<p><b>误差棒</b>：标准差描述数据离散程度；标准误差 = SD/√n 描述均值估计精度。'
    + '两者不能混用，投稿时请在图注中写明。</p>'
    + '<p><b>示例数据</b>：4 组（Tg-B1、AMPK+-/Tg-B1、AMPK+/+、AMPK+/-）× 5 次重复，'
    + '5 个指标（Beclin-1、mTOR、p-mTOR、ULK1、p-ULK1）。'
    + '默认 t-test + 标准差：Beclin-1 中仅 AMPK+/+ 与 Tg-B1 显著（p=0.0160）；'
    + 'p-ULK1 中 AMPK+/+、AMPK+/- 均极显著（p=1.61e−4、6.19e−4）。</p>'
    + '<p><b>边界</b>：默认只比较第一组与其余组（共 3×5=15 次检验），未做多重比较校正；'
    + 'k 大时请考虑 Bonferroni 或 BH-FDR。柱图会掩盖个体分布，若样本少建议叠加散点。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';
  function renderGrid() {
    const el = view.querySelector('#db-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。点「示例数据」或把表拖进来。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 7);
    let h = '<div style="max-height:236px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr>' + (t[0] || []).slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 12).forEach((r) => {
      h += '<tr>' + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j > 0)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 11 行。</div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function notes() {
    const el = view.querySelector('#db-test-note');
    if (!el) return;
    const m = DBAR.TESTS.find((x) => x.id === S.params.test);
    el.innerHTML = m ? '<b>' + TK.esc(m.name) + '</b>：' + TK.esc(m.note) : '';
  }
  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(DBAR.render(S.data, S.style));
    } catch (err) {
      ui.setStatus('出图失败：' + err.message);
      return;
    }
    const sig = S.data.tests.filter((t) => t.star !== 'ns').length;
    ui.setChips('<span class="chip">分组 <b>' + S.data.groups.length + '</b></span>'
      + '<span class="chip">指标 <b>' + S.data.vars.length + '</b></span>'
      + '<span class="chip">观测 <b>' + S.data.values.reduce((s, g) => s + g.reduce((a, v) => a + v.length, 0), 0) + '</b></span>'
      + '<span class="chip ok">显著 <b>' + sig + '/' + S.data.tests.length + '</b></span>');
    ui.setStatus('差异检测 ' + S.params.test + '；误差棒 '
      + (S.params.error === 'sem' ? '标准误差' : '标准差')
      + '；第一组 ' + S.data.groups[0] + ' 与其余组比较。');
  }
  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.data = DBAR.compute(S.rows, S.params.test, S.params.error);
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
    const msg = view.querySelector('#db-msg');
    if (msg) msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
      + Math.max.apply(null, rows.map((r) => (r || []).length)) + ' 列；'
      + '首行 ' + (rows[0] || []).length + ' 列，首列为分组。';
    const nameEl = view.querySelector('#db-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }
  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/diffbar/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（4 组 × 5 指标 × 5 重复）');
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

  view.querySelector('#db-pick').addEventListener('click', () => view.querySelector('#db-drop').click());
  view.querySelector('#db-demo').addEventListener('click', loadDemo);
  view.querySelector('#db-run').addEventListener('click', run);
  view.querySelector('#db-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download('\ufeff' + DBAR.toCsv(S.data), 'diff_bar_' + S.params.test + '_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#db-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, DBAR.DEFAULT_STYLE, { colors: DBAR.DEFAULT_STYLE.colors.slice() });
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
      localStorage.setItem('kunai.diffbar', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#db-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#db-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });
  ui.bind(S, (path) => {
    if (path === 'params.test' || path === 'params.error') { notes(); if (S.rows) run(); return; }
    if (S.data) paint();
  });
  ui.onExport(() => 'diff_bar_' + S.params.test + '_' + Tools.stamp());

  (async function init() {
    notes(); renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.diffbar') || 'null');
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
