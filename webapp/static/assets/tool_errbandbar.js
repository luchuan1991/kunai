/* 误差柱状图 + 带状折线图（页面版）：数据一柱状（左轴）+ 数据二带状折线（右轴）
 * 页签：参数选择 / 上传数据 / 图形设置 / 说明
 */
Pages.tool_errbandbar = function (view, it) {
  const S = {
    rows1: null, rows2: null, data: null,
    params: { error: 'sem', curvature: 0.5 },
    style: Object.assign({}, ERRBANDBAR.DEFAULT_STYLE, { colors: ERRBANDBAR.DEFAULT_STYLE.colors.slice() }),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '数据一柱状 + 数据二带状折线（中线均值、上下带为均值±误差），双 Y 轴',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({ key: 'params.error', label: '误差棒', type: 'select',
      tip: '标准误 = SD/√n；标准差；置信区间 = 95% CI（t₀.₉₇₅·SD/√n）。',
      options: [{ v: 'sem', t: '标准误' }, { v: 'sd', t: '标准差' }, { v: 'ci', t: '置信区间' }] }, S.params.error)
    + TK.field({ key: 'params.curvature', label: '曲率', type: 'range', min: -1, max: 1, step: 0.1,
      tip: '0 为直线；绝对值越大曲线越弯，平滑后均值会轻微偏移。' }, S.params.curvature)
    + '<div class="tk-hint">数据一与数据二的行名（分组）和列名（时间点）必须完全一致，'
    + '包括名称与顺序；不一致时页面会提示，但两图仍按各自数据绘制。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label>数据一（柱状图）</label></div>'
    + '<div class="tk-row" style="gap:6px;margin:4px 0 6px">'
    + '<button class="btn sm primary" id="eb-pick1" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="eb-demo1" style="flex:1">示例数据</button></div>'
    + '<input id="eb-name1" class="tk-input" readonly placeholder="数据一文件名">'
    + '<div class="tk-drop" id="eb-drop1" style="margin-top:6px">数据一拖进来（xlsx / csv / txt）</div>'
    + '<div id="eb-grid1" style="margin-top:6px"></div>'
    + '<div class="tk-field" style="margin-top:14px"><label>数据二（带状折线图）</label></div>'
    + '<div class="tk-row" style="gap:6px;margin:4px 0 6px">'
    + '<button class="btn sm primary" id="eb-pick2" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="eb-demo2" style="flex:1">示例数据</button></div>'
    + '<input id="eb-name2" class="tk-input" readonly placeholder="数据二文件名">'
    + '<div class="tk-drop" id="eb-drop2" style="margin-top:6px">数据二拖进来（xlsx / csv / txt）</div>'
    + '<div id="eb-grid2" style="margin-top:6px"></div>'
    + '<div class="tk-hint" id="eb-msg" style="margin-top:10px">'
    + '两表行列需完全一致；建议 2~5 个分组、若干时间点。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="eb-run">上传并出图</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const colorFields = ERRBANDBAR.DEFAULT_STYLE.colors.slice(0, 5).map((c, i) =>
    TK.field({ key: 'style.colors.' + i, label: '分组' + (i + 1) + '颜色', type: 'color' }, c)).join('');

  ui.pane('图形设置',
    sec('图形颜色', colorFields
      + TK.field({ key: 'style.bandAlpha', label: '带状区域透明度', type: 'range', min: 0.05, max: 0.7, step: 0.05 }, S.style.bandAlpha))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('图表设置',
      TK.field({ key: 'style.barWidth', label: '柱宽', type: 'range', min: 0.3, max: 0.9, step: 0.05 }, S.style.barWidth)
      + TK.field({ key: 'style.capSize', label: '柱误差线端点', type: 'range', min: 1, max: 6, step: 0.5 }, S.style.capSize)
      + TK.field({ key: 'style.errorWidth', label: '柱误差线粗细', type: 'range', min: 0.5, max: 2.5, step: 0.1 }, S.style.errorWidth)
      + TK.field({ key: 'style.bandLineWidth', label: '带中线粗细', type: 'range', min: 0.6, max: 3, step: 0.2 }, S.style.bandLineWidth)
      + TK.field({ key: 'style.curvature', label: '曲率', type: 'range', min: -1, max: 1, step: 0.1 }, S.style.curvature))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xTitle', label: 'X轴标题', type: 'text' }, S.style.xTitle)
      + TK.field({ key: 'style.leftYTitle', label: '左Y轴标题（柱状）', type: 'text' }, S.style.leftYTitle)
      + TK.field({ key: 'style.rightYTitle', label: '右Y轴标题（带状）', type: 'text' }, S.style.rightYTitle)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.fontSize', label: '刻度字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.fontSize)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '图宽', type: 'range', min: 640, max: 1200, step: 20 }, S.style.width)
      + TK.field({ key: 'style.height', label: '图高', type: 'range', min: 420, max: 860, step: 20 }, S.style.height)
      + TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="eb-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="eb-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画什么</b>：数据一画误差柱状图（左 Y 轴），数据二画带状折线图（右 Y 轴），'
    + '共用同一 X 轴时间点。带状区域中线为均值，上下边界为均值±误差，展示趋势与变异性。</p>'
    + '<p><b>数据要求</b>：两表都是「首列为分类 ID、首行为物质 ID（时间点）」的宽表，'
    + '行名与列名必须完全一致（含名称与顺序），否则会提示。</p>'
    + '<p><b>误差棒</b>：标准误 = SD/√n（默认）；标准差；置信区间 = 95% CI。'
    + '同一误差设置同时作用于柱状误差棒和带状边界。</p>'
    + '<p><b>曲率</b>：-1~1，0 为直线段；绝对值越大曲线越弯。'
    + '注意平滑会让带中线相对原始均值轻微偏移，需要严格按原始均值展示时请把曲率设为 0。</p>'
    + '<p><b>示例数据</b>：2 组（Chow / WD）× 4 重复 × 26 时间点（8~33）。'
    + '数据一为体重（约 25~45），数据二为另一指标（约 50~110）；双轴统一 0~120。</p>'
    + '<p><b>边界</b>：本图只做描述（均值与误差），不含显著性检验；需要检验请用「差异折线图」或「带 P 值的线柱组合图」。</p>'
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
  function paint() {
    if (!S.data) return;
    S.style.curvature = Number(S.params.curvature);
    try { ui.setPlot(ERRBANDBAR.render(S.data, S.style)); }
    catch (err) { ui.setStatus('出图失败：' + err.message); return; }
    ui.setChips('<span class="chip">分组 <b>' + S.data.bar.names.length + '</b></span>'
      + '<span class="chip">时间点 <b>' + S.data.bar.labels.length + '</b></span>'
      + '<span class="chip">观测 <b>' + S.data.nObs + '</b></span>'
      + '<span class="chip ok">Y轴上限 <b>' + S.data.yTop + '</b></span>');
    let st = '误差棒：' + ({ sem: '标准误', sd: '标准差', ci: '置信区间' })[S.params.error]
      + '；曲率 ' + S.params.curvature + '；带状中线为均值、上下为均值±误差。';
    if (!S.data.rowSame || !S.data.colSame) {
      st += ' 注意：两表的' + (!S.data.rowSame ? '行名' : '') + (!S.data.rowSame && !S.data.colSame ? '与' : '')
        + (!S.data.colSame ? '列名' : '') + '不一致。';
    }
    ui.setStatus(st);
  }
  function run() {
    if (!S.rows1 || !S.rows2) { Tools.toast('两个数据都要先载入', true); return; }
    try {
      S.data = ERRBANDBAR.compute(S.rows1, S.rows2, S.params.error, S.params.curvature);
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
    const msg = view.querySelector('#eb-msg');
    if (msg) msg.innerHTML = '数据一 ' + (S.rows1 ? S.rows1.length - 1 + ' 行' : '未载入')
      + '；数据二 ' + (S.rows2 ? S.rows2.length - 1 + ' 行' : '未载入') + '。';
    const ne = view.querySelector(n === 1 ? '#eb-name1' : '#eb-name2');
    if (ne) ne.value = label;
    renderGrid(view.querySelector(n === 1 ? '#eb-grid1' : '#eb-grid2'), rows);
  }
  async function loadDemo(n) {
    const url = n === 1 ? '/static/tools/errbandbar/demo1.csv' : '/static/tools/errbandbar/demo2.csv';
    try {
      const txt = await (await fetch(url, { cache: 'no-store' })).text();
      setTable(n, Tools.parseCsv(txt), n === 1 ? '示例数据一（柱状）' : '示例数据二（带状）');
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

  view.querySelector('#eb-pick1').addEventListener('click', () => view.querySelector('#eb-drop1').click());
  view.querySelector('#eb-pick2').addEventListener('click', () => view.querySelector('#eb-drop2').click());
  view.querySelector('#eb-demo1').addEventListener('click', () => loadDemo(1));
  view.querySelector('#eb-demo2').addEventListener('click', () => loadDemo(2));
  view.querySelector('#eb-run').addEventListener('click', run);
  view.querySelector('#eb-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, ERRBANDBAR.DEFAULT_STYLE, { colors: ERRBANDBAR.DEFAULT_STYLE.colors.slice() });
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#eb-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.errbandbar', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  [1, 2].forEach((n) => {
    const el = view.querySelector('#eb-drop' + n);
    if (el) Tools.dropzone(el, '.xlsx,.xls,.csv,.tsv,.txt', (file) => ingest(n, file));
  });
  ui.bind(S, (path) => {
    if (path.indexOf('params.') === 0) { if (S.rows1 && S.rows2) run(); return; }
    if (S.data) paint();
  });
  ui.onExport(() => 'err_band_bar_' + Tools.stamp());

  (async function init() {
    renderGrid(view.querySelector('#eb-grid1'), null); renderGrid(view.querySelector('#eb-grid2'), null);
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.errbandbar') || 'null');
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
    await loadDemo(1);
    await loadDemo(2);
  })();
};
