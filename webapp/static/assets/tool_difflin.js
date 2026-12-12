/* 差异折线图（页面版）：末时间点两两检验，括号画在曲线右端
 * 页签：参数选择 / 上传数据 / 图形设置 / 说明
 */
Pages.tool_difflin = function (view, it) {
  const S = {
    rows: null, data: null,
    params: { kind: 'wide', method: 't_test', paired: false, error: 'sem', curvature: 0.5 },
    style: Object.assign({}, DIFFLINE.DEFAULT_STYLE, { colors: DIFFLINE.DEFAULT_STYLE.colors.slice() }),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '每组每时间点均值±误差棒，末时间点对全部组别两两检验并标显著性',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({ key: 'params.kind', label: '数据格式', type: 'select',
      tip: '宽数据：首列分组 ID、其余列时间点；长数据：分类 ID / 变量 ID / 数值三列。',
      options: [{ v: 'wide', t: '宽数据' }, { v: 'long', t: '长数据' }] }, S.params.kind)
    + TK.field({ key: 'params.method', label: '差异算法', type: 'select',
      tip: 't_test：比较均值，要求近似正态；wilcox_test：秩和检验，比较分布/中位数。',
      options: [{ v: 't_test', t: 't_test' }, { v: 'wilcoxon', t: 'wilcox_test' }] }, S.params.method)
    + TK.field({ key: 'params.paired', label: '配对检验', type: 'select',
      tip: '开启后按数据出现先后顺序配对，要求各组末时间点样本数一致。',
      options: [{ v: false, t: '否' }, { v: true, t: '是' }] }, S.params.paired)
    + TK.field({ key: 'params.error', label: '误差棒', type: 'select',
      options: DIFFLINE.ERRORS.map((e) => ({ v: e.id, t: e.name })) }, S.params.error)
    + TK.field({ key: 'params.curvature', label: '曲率', type: 'range', min: -1, max: 1, step: 0.1,
      tip: '-1 为折线，0~1 为平滑样条，默认 0.5。' }, S.params.curvature)
    + '<div class="tk-note" id="dfl-note"></div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="dfl-name">文件名</label>'
    + '<input id="dfl-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="dfl-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="dfl-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-field"><label for="dfl-recent">最近上传</label>'
    + '<select id="dfl-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="dfl-drop">把数据表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">宽数据首列分组、其余列时间点；长数据三列</span></div>'
    + '<div id="dfl-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="dfl-msg" style="margin-top:10px">'
    + '末时间点对全部组别做两两比较；建议 2~5 组，每组同一时间点多个重复。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="dfl-run">上传并出图</button>'
    + '<button class="btn sm" id="dfl-csv">导出差异表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const colorFields = DIFFLINE.DEFAULT_STYLE.colors.slice(0, 6).map((c, i) =>
    TK.field({ key: 'style.colors.' + i, label: '分组' + (i + 1) + '颜色', type: 'color' }, c)).join('');

  ui.pane('图形设置',
    sec('图形颜色', colorFields)
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('图表设置',
      TK.field({ key: 'style.lineWidth', label: '曲线粗细', type: 'range', min: 0.8, max: 4, step: 0.2 }, S.style.lineWidth)
      + TK.field({ key: 'style.pointSize', label: '标记大小', type: 'range', min: 1.5, max: 6, step: 0.2 }, S.style.pointSize)
      + TK.field({ key: 'style.errorWidth', label: '误差线粗细', type: 'range', min: 0.5, max: 2.5, step: 0.1 }, S.style.errorWidth)
      + TK.field({ key: 'style.capSize', label: '误差线端点', type: 'range', min: 1, max: 6, step: 0.5 }, S.style.capSize)
      + TK.field({ key: 'style.curvature', label: '曲率', type: 'range', min: -1, max: 1, step: 0.1 }, S.style.curvature))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xTitle', label: 'X轴标题', type: 'text' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y轴标题', type: 'text' }, S.style.yTitle)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.fontSize', label: '刻度字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.fontSize)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.legendSize))
    + sec('差异值设置',
      TK.field({ key: 'style.showBrackets', label: '显示显著性括号', type: 'switch' }, S.style.showBrackets)
      + TK.field({ key: 'style.bracketSize', label: '星号字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.bracketSize)
      + TK.field({ key: 'style.bracketStep', label: '括号层间距', type: 'range', min: 0.04, max: 0.20, step: 0.01 }, S.style.bracketStep))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '图宽', type: 'range', min: 560, max: 1200, step: 20 }, S.style.width)
      + TK.field({ key: 'style.height', label: '图高', type: 'range', min: 380, max: 820, step: 20 }, S.style.height)
      + TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="dfl-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="dfl-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画什么</b>：每组每个时间点算均值并带误差棒，用平滑曲线连接；'
    + '只在最后一个时间点对全部组别做两两差异检验，显著性括号画在曲线右端、阶梯状排列。</p>'
    + '<p><b>数据格式</b>：宽数据首列分组 ID、其余列为时间点（列名可为数值）；'
    + '长数据为「分类 ID / 变量 ID / 数值」三列，时间点按数值自动排序。'
    + '建议 2~5 组，每组同一时间点有若干重复。</p>'
    + '<p><b>差异算法</b>：t_test 比较均值、要求近似正态；wilcox_test 用 Mann-Whitney U 秩和检验、'
    + '不要求正态。开启配对检验后按数据出现先后顺序逐对相减，要求各组末时间点样本数一致。</p>'
    + '<p><b>误差棒</b>：标准误 = SD/√n；标准差反映离散程度；置信度为 95% CI = t₀.₉₇₅·SD/√n。'
    + '<b>曲率</b>：-1 为直线段，0~1 为平滑样条（默认 0.5）。</p>'
    + '<p><b>星号</b>：***&lt;0.001、**&lt;0.01、*&lt;0.05，否则 ns。</p>'
    + '<p><b>示例数据</b>：3 组（Chow / Rev / WD）× 4 重复 × 26 个时间点（Age 8~33）。'
    + '末时间点 t 检验：Chow-Rev p=0.0033 `**`、Chow-WD p=0.00024 `***`、Rev-WD p=0.0116 `*`。</p>'
    + '<p><b>边界</b>：只对末时间点做检验，其余时间点仅展示趋势；'
    + '3 组共 3 次比较未做多重比较校正。Wilcoxon 的 p 用正态近似，小样本精确 p 请用 R 复核。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';
  function renderGrid() {
    const el = view.querySelector('#dfl-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。点「示例数据」或把表拖进来。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 8);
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
    const el = view.querySelector('#dfl-note');
    if (!el) return;
    const pm = S.params.method === 'wilcoxon' ? 'wilcox_test（Mann-Whitney U 秩和检验）'
      : 't_test（合并方差双样本 t 检验）';
    el.innerHTML = '<b>' + TK.esc(pm) + '</b>；末时间点两两比较，'
      + (S.params.paired ? '按出现顺序配对。' : '独立样本。');
  }
  function paint() {
    if (!S.data) return;
    S.style.curvature = Number(S.params.curvature);
    try {
      ui.setPlot(DIFFLINE.render(S.data, S.style));
    } catch (err) {
      ui.setStatus('出图失败：' + err.message);
      return;
    }
    const sig = S.data.tests.filter((t) => t.star !== 'ns').length;
    ui.setChips('<span class="chip">分组 <b>' + S.data.names.length + '</b></span>'
      + '<span class="chip">时间点 <b>' + S.data.labels.length + '</b></span>'
      + '<span class="chip">观测 <b>' + S.data.nObs + '</b></span>'
      + '<span class="chip ok">末点显著 <b>' + sig + '/' + S.data.tests.length + '</b></span>');
    ui.setStatus('末时间点 ' + S.data.labels[S.data.last] + ' 两两检验（'
      + (S.params.paired ? '配对' : '独立') + '）；误差棒 '
      + (DIFFLINE.ERRORS.find((e) => e.id === S.params.error) || {}).name
      + '；曲率 ' + S.params.curvature + '。');
  }
  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.data = DIFFLINE.compute(S.rows, S.params.method, S.params.kind,
        S.params.paired === true || S.params.paired === 'true', S.params.error, S.params.curvature);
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
    const msg = view.querySelector('#dfl-msg');
    if (msg) msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
      + Math.max.apply(null, rows.map((r) => (r || []).length)) + ' 列；格式 '
      + (S.params.kind === 'long' ? '长数据' : '宽数据') + '。';
    const nameEl = view.querySelector('#dfl-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }
  async function loadDemo() {
    const url = S.params.kind === 'long'
      ? '/static/tools/difflin/demo_long.csv' : '/static/tools/difflin/demo_wide.csv';
    try {
      const txt = await (await fetch(url, { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), S.params.kind === 'long'
        ? '示例数据（长表 312 行）' : '示例数据（3 组 × 26 时间点）');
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

  view.querySelector('#dfl-pick').addEventListener('click', () => view.querySelector('#dfl-drop').click());
  view.querySelector('#dfl-demo').addEventListener('click', loadDemo);
  view.querySelector('#dfl-run').addEventListener('click', run);
  view.querySelector('#dfl-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download('\ufeff' + DIFFLINE.toCsv(S.data), 'diff_line_' + S.params.method + '_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#dfl-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, DIFFLINE.DEFAULT_STYLE, { colors: DIFFLINE.DEFAULT_STYLE.colors.slice() });
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#dfl-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.difflin', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#dfl-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#dfl-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });
  ui.bind(S, (path) => {
    if (path === 'params.kind') { notes(); loadDemo(); return; }
    if (path.indexOf('params.') === 0) { notes(); if (S.rows) run(); return; }
    if (S.data) paint();
  });
  ui.onExport(() => 'diff_line_' + S.params.method + '_' + Tools.stamp());

  (async function init() {
    notes(); renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.difflin') || 'null');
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
