/* 两组显著性折线图（页面版）：每个 X 位置对两组做一次检验，显著点上方标星号
 * 页签：参数选择 / 上传数据 / 图形设置 / 说明
 */
Pages.tool_twoline = function (view, it) {
  const S = {
    rows: null, data: null,
    params: { test: 't_test', paired: 'false', err: 'sem' },
    style: Object.assign({}, TWOLINE.DEFAULT_STYLE, { colors: TWOLINE.DEFAULT_STYLE.colors.slice() }),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '两组在每个变量上的均值 ± 误差棒用折线连接，显著位置标星号',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({ key: 'params.test', label: '差异算法', type: 'select',
      options: TWOLINE.TESTS.map((m) => ({ v: m.id, t: m.name })) }, S.params.test)
    + '<div class="tk-note" id="tl-test-note"></div>'
    + TK.field({ key: 'params.paired', label: '配对检验', type: 'select',
      tip: '开启后按两组数据出现的先后顺序逐一配对，要求每个变量的两组样本数一致。',
      options: [{ v: 'false', t: '否' }, { v: 'true', t: '是' }] }, S.params.paired)
    + TK.field({ key: 'params.err', label: '误差棒', type: 'select',
      options: TWOLINE.ERRORS.map((e) => ({ v: e.id, t: e.name })) }, S.params.err)
    + '<div class="tk-note" id="tl-err-note"></div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="tl-name">文件名</label>'
    + '<input id="tl-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="tl-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="tl-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-field"><label for="tl-recent">最近上传</label>'
    + '<select id="tl-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="tl-drop">把数据表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列分组 ID、第二列变量 ID、第三列数值</span></div>'
    + '<div id="tl-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="tl-msg" style="margin-top:10px">'
    + '分组必须为两组；多于两组只取前两组。每个变量下每组建议至少 3 个重复。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="tl-run">上传并出图</button>'
    + '<button class="btn sm" id="tl-csv">导出差异表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const colorFields = TWOLINE.DEFAULT_STYLE.colors.map((c, i) =>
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
    + '<button class="btn sm" id="tl-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="tl-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画什么</b>：把每个变量（时间点、处理条件、指标）上两组的均值算出，'
    + '用折线连起来，误差棒给出该组的离散程度；每个变量处单独做一次两组差异检验，'
    + '显著就在两组中较高的那一点上方标星号，不显著留空。</p>'
    + '<p><b>数据格式</b>：三列长表——第一列分组 ID（只能是两组，多于两组时只取前两组），'
    + '第二列变量 ID（Jan、Feb… 或任意条件名，按出现顺序排列），第三列数值。'
    + '缺失值留空。每个变量下每组建议至少 3 个重复，才能算误差棒与 p 值。</p>'
    + '<p><b>差异算法</b>：t_test 比较均值，方差不齐时用 Welch 校正（与 R t.test 默认一致）；'
    + 'wilcox_test 为 Mann-Whitney U 秩和检验，比较分布/中位数，不要求正态。'
    + '配对检验按两组数据在表中出现的先后顺序逐一配对，要求每个变量下两组样本数一致。</p>'
    + '<p><b>误差棒</b>：标准误 = SD/√n；标准差反映个体离散程度；'
    + '置信度 = 95% CI = t₀.₉₇₅,ₙ₋₁ · SD/√n。</p>'
    + '<p><b>星号</b>：***&lt;0.001、**&lt;0.01、*&lt;0.05，否则不显示（平台版式不写 ns）。</p>'
    + '<p><b>示例数据</b>：A / B 两组 × 12 个月 × 每组 10 个重复（240 行）。'
    + 't 检验：Jan p=0.425、Jul p=0.079 不显著，其余 10 个月 p 均 &lt;0.001。</p>'
    + '<p><b>边界</b>：每个变量各做一次检验，共 12 次未做多重比较校正，'
    + '星号只表示该点两组差异，不代表整条曲线；Wilcoxon 的 p 用正态近似（含 ties 校正与连续性校正），'
    + '样本量很小时建议用 R 的精确检验复核。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';
  function renderGrid() {
    const el = view.querySelector('#tl-grid');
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
    const m = TWOLINE.TESTS.find((x) => x.id === S.params.test);
    const e = TWOLINE.ERRORS.find((x) => x.id === S.params.err);
    const t1 = view.querySelector('#tl-test-note');
    const t2 = view.querySelector('#tl-err-note');
    if (t1) t1.innerHTML = m ? '<b>' + TK.esc(m.name) + '</b>：' + TK.esc(m.note)
      + '；' + (S.params.paired === 'true' ? '按出现顺序配对。' : '独立样本。') : '';
    if (t2) t2.innerHTML = e ? '当前误差棒：<b>' + TK.esc(e.name) + '</b>' : '';
  }
  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(TWOLINE.render(S.data, S.style));
    } catch (err) {
      ui.setStatus('出图失败：' + err.message);
      return;
    }
    const sig = S.data.tests.filter((t) => t.star !== 'ns').length;
    ui.setChips('<span class="chip">分组 <b>' + S.data.names.length + '</b></span>'
      + '<span class="chip">变量 <b>' + S.data.xs.length + '</b></span>'
      + '<span class="chip">观测 <b>' + S.data.nObs + '</b></span>'
      + '<span class="chip ok">显著 <b>' + sig + '/' + S.data.tests.length + '</b></span>');
    const errName = (TWOLINE.ERRORS.find((e) => e.id === S.params.err) || {}).name;
    ui.setStatus('两组（' + S.data.names.join(' / ') + '）× ' + S.data.xs.length + ' 个变量；'
      + (S.params.test === 'wilcox_test' ? '秩和检验' : 't 检验') + '、'
      + (S.params.paired === 'true' ? '配对' : '独立') + '；误差棒 ' + errName
      + '；' + sig + ' 个变量显著。');
  }
  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.data = TWOLINE.compute(S.rows, {
        test: S.params.test, paired: S.params.paired === 'true' || S.params.paired === true, err: S.params.err,
      });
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
    const msg = view.querySelector('#tl-msg');
    if (msg) msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
      + Math.max.apply(null, rows.map((r) => (r || []).length)) + ' 列；三列长表（分组 / 变量 / 数值）。';
    const nameEl = view.querySelector('#tl-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }
  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/twoline/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（A/B × 12 个月 × 10 重复）');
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

  view.querySelector('#tl-pick').addEventListener('click', () => view.querySelector('#tl-drop').click());
  view.querySelector('#tl-demo').addEventListener('click', loadDemo);
  view.querySelector('#tl-run').addEventListener('click', run);
  view.querySelector('#tl-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download('\ufeff' + TWOLINE.toCsv(S.data), 'two_group_line_' + S.params.test + '_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#tl-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, TWOLINE.DEFAULT_STYLE, { colors: TWOLINE.DEFAULT_STYLE.colors.slice() });
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#tl-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.twoline', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#tl-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#tl-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });
  ui.bind(S, (path) => {
    if (path.indexOf('params.') === 0) { notes(); if (S.rows) run(); return; }
    if (S.data) paint();
  });
  ui.onExport(() => 'two_group_line_' + S.params.test + '_' + Tools.stamp());

  (async function init() {
    notes(); renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.twoline') || 'null');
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
