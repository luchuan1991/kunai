/* 带 P 值的线柱组合图（页面版）：数据一折线 + 数据二柱状，两组分别两两检验
 * 页签：参数选择 / 上传数据 / 图形设置 / 说明
 */
Pages.tool_linebar = function (view, it) {
  const S = {
    rows1: null, rows2: null, data: null,
    params: { method: 't_test', paired: false, error: 'sem', curvature: 0 },
    style: Object.assign({}, LINEBAR.DEFAULT_STYLE, { colors: LINEBAR.DEFAULT_STYLE.colors.slice() }),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '数据一折线（末时间点检验）+ 数据二柱状（组间检验），P 值 / 星号可分别标注',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({ key: 'params.method', label: '差异算法', type: 'select',
      tip: 't_test 比较均值；wilcox_test 用 Mann-Whitney U 秩和检验。',
      options: [{ v: 't_test', t: 't_test' }, { v: 'wilcoxon', t: 'wilcox_test' }] }, S.params.method)
    + TK.field({ key: 'params.paired', label: '配对检验', type: 'select',
      tip: '开启后按数据出现先后顺序逐对比较；两组数据各组数目都需一致。',
      options: [{ v: false, t: '否' }, { v: true, t: '是' }] }, S.params.paired)
    + TK.field({ key: 'params.error', label: '误差棒', type: 'select',
      options: DIFFLINE.ERRORS.map((e) => ({ v: e.id, t: e.name })) }, S.params.error)
    + TK.field({ key: 'params.curvature', label: '折线曲率', type: 'range', min: -1, max: 1, step: 0.1,
      tip: '-1 为折线，0~1 为平滑样条，默认 0。' }, S.params.curvature)
    + '<div class="tk-note" id="lb-note"></div>'
    + '<div class="tk-hint">数据一首列分组、其余列时间点；数据二首列分组名、第二列数值。'
    + '数据二的组名必须与数据一完全一致（大小写、单位都要一致）。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label>数据一（折线图）</label></div>'
    + '<div class="tk-row" style="gap:6px;margin:4px 0 6px">'
    + '<button class="btn sm primary" id="lb-pick1" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="lb-demo1" style="flex:1">示例数据</button></div>'
    + '<input id="lb-name1" class="tk-input" readonly placeholder="数据一文件名">'
    + '<div class="tk-drop" id="lb-drop1" style="margin-top:6px">数据一拖进来（xlsx / csv / txt）</div>'
    + '<div id="lb-grid1" style="margin-top:6px"></div>'
    + '<div class="tk-field" style="margin-top:14px"><label>数据二（柱状图）</label></div>'
    + '<div class="tk-row" style="gap:6px;margin:4px 0 6px">'
    + '<button class="btn sm primary" id="lb-pick2" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="lb-demo2" style="flex:1">示例数据</button></div>'
    + '<input id="lb-name2" class="tk-input" readonly placeholder="数据二文件名">'
    + '<div class="tk-drop" id="lb-drop2" style="margin-top:6px">数据二拖进来（xlsx / csv / txt）</div>'
    + '<div id="lb-grid2" style="margin-top:6px"></div>'
    + '<div class="tk-hint" id="lb-msg" style="margin-top:10px">'
    + '两个数据都要载入才出图。组名需完全一致，否则会给出提示。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="lb-run">上传并出图</button>'
    + '<button class="btn sm" id="lb-csv">导出差异表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const colorFields = LINEBAR.DEFAULT_STYLE.colors.slice(0, 5).map((c, i) =>
    TK.field({ key: 'style.colors.' + i, label: '分组' + (i + 1) + '颜色', type: 'color' }, c)).join('');

  ui.pane('图形设置',
    sec('图形颜色', colorFields)
    + sec('图表设置',
      TK.field({ key: 'style.showBand', label: '是否显示折线带状态区域', type: 'switch' }, S.style.showBand)
      + TK.field({ key: 'style.showLineError', label: '是否显示折线误差', type: 'switch' }, S.style.showLineError)
      + TK.field({ key: 'style.showPoints', label: '显示折线标记', type: 'switch' }, S.style.showPoints)
      + TK.field({ key: 'style.bandAlpha', label: '带区域透明度', type: 'range', min: 0.05, max: 0.6, step: 0.05 }, S.style.bandAlpha)
      + TK.field({ key: 'style.bandFrom', label: '带区域起始点', type: 'range', min: 0, max: 0.9, step: 0.05 }, S.style.bandFrom)
      + TK.field({ key: 'style.leftFmt', label: '差异值显示形式（左）', type: 'select',
        options: [{ v: 'value', t: '数值' }, { v: 'star', t: '星号' }] }, S.style.leftFmt)
      + TK.field({ key: 'style.rightFmt', label: '差异值显示形式（右）', type: 'select',
        options: [{ v: 'star', t: '星号' }, { v: 'value', t: '数值' }] }, S.style.rightFmt)
      + TK.field({ key: 'style.pointSize', label: '折线中心点大小', type: 'range', min: 1.5, max: 6, step: 0.2 }, S.style.pointSize)
      + TK.field({ key: 'style.lineWidth', label: '折线连线宽度', type: 'range', min: 0.8, max: 4, step: 0.2 }, S.style.lineWidth)
      + TK.field({ key: 'style.errorWidth', label: '折线误差棒宽度', type: 'range', min: 0.5, max: 2.5, step: 0.1 }, S.style.errorWidth)
      + TK.field({ key: 'style.barWidth', label: '柱宽', type: 'range', min: 0.3, max: 0.9, step: 0.05 }, S.style.barWidth)
      + TK.field({ key: 'style.bracketSize', label: 'P 值 / 星号字号', type: 'range', min: 6, max: 13, step: 0.5 }, S.style.bracketSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xTitle', label: '折线 X轴标题', type: 'text' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: '折线 Y轴标题', type: 'text' }, S.style.yTitle)
      + TK.field({ key: 'style.barYTitle', label: '柱状 Y轴标题', type: 'text', ph: '留空用数据二列名' }, S.style.barYTitle)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.fontSize', label: '刻度字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.fontSize)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '图宽', type: 'range', min: 720, max: 1400, step: 20 }, S.style.width)
      + TK.field({ key: 'style.height', label: '图高', type: 'range', min: 420, max: 900, step: 20 }, S.style.height)
      + TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="lb-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="lb-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画什么</b>：左边数据一画折线图（每组每时间点均值±误差），'
    + '只在最后一个时间点对全部组别两两检验；右边数据二画柱状图（组间两两检验）。'
    + '两侧括号分别标注差异，默认左侧显示 P 值、右侧显示星号。</p>'
    + '<p><b>数据要求</b>：数据一为首列分组 ID、其余列时间点；数据二为首列分组名、第二列数值。'
    + '数据二的组名必须与数据一完全一致（大小写、单位都不能差），否则会给出提示。</p>'
    + '<p><b>差异算法</b>：t_test 用合并方差双样本 t 检验；wilcox_test 用 Mann-Whitney U 秩和检验，'
    + 'p 用正态近似。配对检验按数据出现先后顺序逐对比较，要求两组数据各组数目一致。</p>'
    + '<p><b>误差棒</b>：标准误 = SD/√n；标准差；置信度 = t₀.₉₇₅·SD/√n。'
    + '<b>折线曲率</b>：-1 为折线，0~1 为平滑样条，默认 0。</p>'
    + '<p><b>星号</b>：***&lt;0.001、**&lt;0.01、*&lt;0.05，否则 ns。</p>'
    + '<p><b>示例数据</b>：数据一 3 组（Chow/Rev/WD）× 4 重复 × 26 时间点（体重）；'
    + '数据二为体脂率（Chow 20.9、WD 39.8、Rev 29.2）。折线末点 p=0.0033/0.00024/0.0116，'
    + '柱状 p=7.6e−5/0.0062/4.3e−6。</p>'
    + '<p><b>边界</b>：折线只对末时间点检验，柱状做所有组间两两比较，'
    + '默认未做多重比较校正。Wilcoxon 的 p 为正态近似，小样本精确 p 请用 R 复核。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';
  function renderGrid(el, t) {
    if (!el) return;
    if (!t || !t.length) { el.innerHTML = '<div class="tk-hint" style="padding:8px">还没有数据，点「示例数据」。</div>'; return; }
    const nCol = Math.min((t[0] || []).length, 8);
    let h = '<div style="max-height:180px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr>' + (t[0] || []).slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 9).forEach((r) => { h += '<tr>' + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j > 0)).join('') + '</tr>'; });
    el.innerHTML = h + '</tbody></table></div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function notes() {
    const el = view.querySelector('#lb-note');
    if (!el) return;
    const m = S.params.method === 'wilcoxon' ? 'wilcox_test（Mann-Whitney U）' : 't_test（合并方差双样本 t 检验）';
    el.innerHTML = '<b>' + TK.esc(m) + '</b>；' + (S.params.paired ? '按出现顺序配对。' : '独立样本。');
  }
  function paint() {
    if (!S.data) return;
    try { ui.setPlot(LINEBAR.render(S.data, S.style)); }
    catch (err) { ui.setStatus('出图失败：' + err.message); return; }
    const sig = S.data.line.tests.filter((t) => t.star !== 'ns').length
      + S.data.bar.tests.filter((t) => t.star !== 'ns').length;
    const total = S.data.line.tests.length + S.data.bar.tests.length;
    ui.setChips('<span class="chip">折线组 <b>' + S.data.line.names.length + '</b></span>'
      + '<span class="chip">时间点 <b>' + S.data.line.labels.length + '</b></span>'
      + '<span class="chip">柱状组 <b>' + S.data.bar.groups.length + '</b></span>'
      + '<span class="chip ok">显著 <b>' + sig + '/' + total + '</b></span>');
    let st = '折线末时间点 ' + S.data.line.labels[S.data.line.last] + ' 两两检验；柱状组间两两检验；'
      + (S.params.paired ? '配对' : '独立') + '；误差棒 '
      + (DIFFLINE.ERRORS.find((e) => e.id === S.params.error) || {}).name + '。';
    if (S.data.warn && S.data.warn.length) {
      st += ' 注意：数据二组名 ' + S.data.warn.join('、') + ' 在数据一中不存在。';
    }
    ui.setStatus(st);
  }
  function run() {
    if (!S.rows1 || !S.rows2) { Tools.toast('两个数据都要先载入', true); return; }
    try {
      S.data = LINEBAR.compute(S.rows1, S.rows2, S.params.method, 'wide',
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
  function setTable(n, rows, label) {
    if (!rows || rows.length < 3) throw new Error('至少表头和两行数据');
    if (n === 1) S.rows1 = rows; else S.rows2 = rows;
    const msg = view.querySelector('#lb-msg');
    if (msg) msg.innerHTML = '数据一 ' + (S.rows1 ? S.rows1.length - 1 + ' 行' : '未载入')
      + '；数据二 ' + (S.rows2 ? S.rows2.length - 1 + ' 行' : '未载入') + '。';
    const ne = view.querySelector(n === 1 ? '#lb-name1' : '#lb-name2');
    if (ne) ne.value = label;
    renderGrid(view.querySelector(n === 1 ? '#lb-grid1' : '#lb-grid2'), rows);
  }
  async function loadDemo(n) {
    const url = n === 1 ? '/static/tools/linebar/demo1.csv' : '/static/tools/linebar/demo2.csv';
    try {
      const txt = await (await fetch(url, { cache: 'no-store' })).text();
      setTable(n, Tools.parseCsv(txt), n === 1 ? '示例数据一（体重曲线）' : '示例数据二（体脂率）');
      if (S.rows1 && S.rows2) run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }
  async function ingest(n, file) {
    try {
      const rows = await XLSXRead(file);
      setTable(n, rows, file.name);
      if (S.rows1 && S.rows2) run();
    } catch (e) { console.error(e); Tools.toast('读取失败：' + e.message, true); }
  }

  view.querySelector('#lb-pick1').addEventListener('click', () => view.querySelector('#lb-drop1').click());
  view.querySelector('#lb-pick2').addEventListener('click', () => view.querySelector('#lb-drop2').click());
  view.querySelector('#lb-demo1').addEventListener('click', () => loadDemo(1));
  view.querySelector('#lb-demo2').addEventListener('click', () => loadDemo(2));
  view.querySelector('#lb-run').addEventListener('click', run);
  view.querySelector('#lb-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download('\ufeff' + LINEBAR.toCsv(S.data), 'line_bar_' + S.params.method + '_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#lb-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, LINEBAR.DEFAULT_STYLE, { colors: LINEBAR.DEFAULT_STYLE.colors.slice() });
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#lb-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.linebar', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  /* 两个拖拽区（用独立 div，dropzone 绑定） */
  [1, 2].forEach((n) => {
    const el = view.querySelector('#lb-drop' + n);
    if (el) Tools.dropzone(el, '.xlsx,.xls,.csv,.tsv,.txt', (file) => ingest(n, file));
  });
  ui.bind(S, (path) => {
    if (path.indexOf('params.') === 0) { notes(); if (S.rows1 && S.rows2) run(); return; }
    if (S.data) paint();
  });
  ui.onExport(() => 'line_bar_' + S.params.method + '_' + Tools.stamp());

  (async function init() {
    notes(); renderGrid(view.querySelector('#lb-grid1'), null); renderGrid(view.querySelector('#lb-grid2'), null);
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.linebar') || 'null');
      if (saved) {
        if (saved.style) {
          S.style = Object.assign(S.style, saved.style);
          S.style.colors = (saved.style.colors || S.style.colors).slice();
        }
        if (saved.params) S.params = Object.assign(S.params, saved.params);
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo(1);
    await loadDemo(2);
  })();
};
