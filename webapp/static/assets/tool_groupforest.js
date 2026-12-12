/* 分组森林图（页面版）：分组 × 物质 × 效应量/CI/P → 可编辑 SVG 森林图
 *
 * 版式对齐平台卡片：三页签「上传数据 / 图形设置 / 说明」，
 * 图形设置按卡片分七区：图表设置 / 标题设置 / X轴设置 / Y轴设置 / 标签设置 / 图例设置 / 图形大小。
 * 核心在 static/tools/groupforest/groupforest_core.js（纯 SVG，无依赖）。
 */
Pages.tool_groupforest = function (view, it) {
  const S = {
    rows: null, data: null,
    style: Object.assign({}, GF.DEFAULT_STYLE, { colors: GF.DEFAULT_STYLE.colors.slice() }),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '分组 × 物质的效应量与 95%CI：同物质同行、组内错位叠加，颜色区分分组',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="gf-name">文件名</label>'
    + '<input id="gf-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="gf-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="gf-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-field"><label for="gf-recent">最近上传</label>'
    + '<select id="gf-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="gf-drop">把数据表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">分组ID / 物质ID / β / 下限 / 上限 / P值 共六列</span></div>'
    + '<div id="gf-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="gf-msg">首行为列名，列名文字不限但列顺序固定；'
    + '效应量上下限已给定时平台不再重算 CI。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="gf-run">上传</button>'
    + '<button class="btn sm" id="gf-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const colorFields = S.style.colors.map((c, i) =>
    TK.field({ key: 'style.colors.' + i, label: '分组' + (i + 1) + '颜色', type: 'color' }, c)).join('');

  ui.pane('图形设置',
    sec('图表设置',
      colorFields
      + TK.field({ key: 'style.pointSize', label: '点大小', type: 'range', min: 2, max: 9, step: 0.2 }, S.style.pointSize)
      + TK.field({ key: 'style.lineWidth', label: '线条粗细', type: 'range', min: 0.5, max: 3, step: 0.1 }, S.style.lineWidth)
      + TK.field({ key: 'style.capSize', label: '误差线端点', type: 'range', min: 1, max: 7, step: 0.5 }, S.style.capSize)
      + TK.field({ key: 'style.offset', label: '组内错位', type: 'range', min: 0, max: 0.45, step: 0.01,
        tip: '同一物质内各分组的上下偏移，按行高比例计。0 表示完全重叠。' }, S.style.offset)
      + TK.field({ key: 'style.showStar', label: '显示显著性星号', type: 'switch' }, S.style.showStar)
      + TK.field({ key: 'style.band', label: '斑马纹颜色', type: 'color' }, S.style.band)
      + TK.field({ key: 'style.background', label: '背景颜色', type: 'color' }, S.style.background))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '字体颜色', type: 'color' }, S.style.titleColor))
    + sec('X轴设置',
      TK.field({ key: 'style.xTitle', label: 'X轴标题名', type: 'text', ph: '如 β (95% CI)' }, S.style.xTitle)
      + TK.field({ key: 'style.xMin', label: 'X轴最小值', type: 'number', num: true, ph: '留空自动' }, S.style.xMin)
      + TK.field({ key: 'style.xMax', label: 'X轴最大值', type: 'number', num: true, ph: '留空自动' }, S.style.xMax)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.zeroLine', label: '无效线 x=0', type: 'switch' }, S.style.zeroLine))
    + sec('Y轴设置',
      '<div class="tk-hint">Y 轴按数据中物质 ID 的出现顺序自上而下排列，'
      + '同一物质的各分组共用一行、上下错位叠加。字号在「标签设置」里调。</div>')
    + sec('标签设置',
      TK.field({ key: 'style.labelSize', label: '物质名字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.starSize', label: '星号字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.starSize))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '图宽', type: 'range', min: 420, max: 1100, step: 20 }, S.style.width)
      + TK.field({ key: 'style.height', label: '图高', type: 'range', min: 340, max: 900, step: 20 }, S.style.height)
      + TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="gf-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="gf-psave">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>森林图看什么</b>：每个点是一次估计的效应量（β、RR、OR、HR、WMD 等），'
    + '横线是它的置信区间；点越靠近无效线（x=0 或 RR/OR/HR=1），效应越弱；'
    + '区间跨过无效线通常意味着该估计不显著。</p>'
    + '<p><b>分组森林图</b>：把同一物质在不同分组下的估计放在同一行，'
    + '用颜色区分分组、用上下错位避免遮挡，便于直接比较同一指标在不同人群/模型/数据集中的方向是否一致。</p>'
    + '<p><b>输入六列</b>：分组 ID、物质 ID、效应量、下限、上限、P 值或 Q 值。'
    + '平台不再重算置信区间，直接用你给的上下限作图；星号按 p 值标注：'
    + 'p&lt;0.001 → ***、&lt;0.01 → **、&lt;0.05 → *，否则不标。</p>'
    + '<p><b>示例数据</b>：A/B/C 三组 × gene1–gene10，共 30 条记录，'
    + '其中 24 条 p&lt;0.05。gene1 三组的 β 都在 −0.6 附近且不跨 0，'
    + 'gene4 三组均为正，展示的是「方向一致」与「分组间强弱差异」。</p>'
    + '<p><b>读图边界</b>：区间宽度反映精度，既受样本量也受模型影响；'
    + '多指标同时检验要考虑多重比较；各分组若来自不同数据集或不同调整模型，'
    + '效应量不能直接等同于组间差异的统计检验。</p>'
    + '<p><b>导出</b>：右上角 SVG / PNG / PDF / TIFF 均为矢量或 300dpi 成品，可直接投稿；'
    + '「导出数据表」给出六列原始记录。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function renderGrid() {
    const el = view.querySelector('#gf-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。点「示例数据」或把表拖进来。</div>';
      return;
    }
    let h = '<div style="max-height:236px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr>' + (t[0] || []).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 16).forEach((r) => {
      h += '<tr>' + (r || []).map((v, j) => cell(v, false, j >= 2)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 15 行。</div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(GF.render(S.data, S.style));
    } catch (err) {
      ui.setStatus('出图失败：' + err.message);
      return;
    }
    const sig = S.data.items.filter((x) => x.stars).length;
    ui.setChips('<span class="chip">分组 <b>' + S.data.groups.length + '</b></span>'
      + '<span class="chip">物质 <b>' + S.data.variables.length + '</b></span>'
      + '<span class="chip">记录 <b>' + S.data.items.length + '</b></span>'
      + '<span class="chip ok">显著 <b>' + sig + '</b></span>');
    ui.setStatus('效应量 ' + S.data.rawMin.toFixed(3) + ' ~ ' + S.data.rawMax.toFixed(3)
      + '；x 轴显示范围 ' + S.data.xMin.toFixed(3) + ' ~ ' + S.data.xMax.toFixed(3)
      + (S.data.dropped.length ? '；跳过异常行 ' + S.data.dropped.join(', ') : '')
      + '。悬停圆点可看 β / CI / p。');
  }

  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.data = GF.compute(S.rows);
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
    const msg = view.querySelector('#gf-msg');
    if (msg) msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 条记录 × '
      + Math.max.apply(null, rows.map((r) => (r || []).length)) + ' 列。'
      + '列顺序：分组 ID / 物质 ID / 效应量 / 下限 / 上限 / P 值。';
    const nameEl = view.querySelector('#gf-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/groupforest/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（A/B/C × gene1–gene10）');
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
  view.querySelector('#gf-pick').addEventListener('click', () => view.querySelector('#gf-drop').click());
  view.querySelector('#gf-demo').addEventListener('click', loadDemo);
  view.querySelector('#gf-run').addEventListener('click', run);
  view.querySelector('#gf-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download('\ufeff' + GF.toCsv(S.data), 'grouped_forest_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gf-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, GF.DEFAULT_STYLE, { colors: GF.DEFAULT_STYLE.colors.slice() });
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#gf-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.groupforest', JSON.stringify({ style: S.style }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#gf-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#gf-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });

  ui.bind(S, () => { if (S.data) paint(); });
  ui.onExport(() => 'grouped_forest_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.groupforest') || 'null');
      if (saved && saved.style) {
        S.style = Object.assign(S.style, saved.style);
        S.style.colors = (saved.style.colors || S.style.colors).slice();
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
