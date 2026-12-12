/* 分组气泡图页面（科研作图 → 基础分析）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」五组：图形颜色 / 图表设置 / 标题设置 / 坐标轴设置 / 图例设置 / 图形大小。
 */
Pages.tool_groupbubble = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, GBC.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '分组气泡图',
    sub: '横轴分类、纵轴 log2(FC)、颜色分亚类、大小看 P 值',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>把表格粘进来</b></div>'
    + '<textarea class="tk-input tk-area" id="gb-text" spellcheck="false" wrap="off" style="height:132px" '
    + 'placeholder="五列：物质 / 大类 / 亚类 / log2FC / P 值（可带表头）：&#10;Metabolites&#9;Class&#9;Sub Class&#9;log2FC&#9;Pvalue&#10;lipid1&#9;GP&#9;PC&#9;-0.179&#9;0.0084"></textarea>'
    + '<div class="tk-drop" id="gb-drop" style="margin-top:6px">或拖入 / 点击选择文件（csv、txt、xlsx、xls）</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="gb-run">开始做图</button>'
    + '<button class="btn sm" id="gb-demo">示例数据</button>'
    + '<button class="btn sm" id="gb-csv">导出数据表</button></div>'
    + '<div class="tk-hint" id="gb-msg">第 1 列物质名、第 2 列大类（决定横轴泳道）、第 3 列亚类（决定颜色）、'
    + '第 4 列 log2FC（纵轴）、第 5 列 P 值（气泡大小）。</div>'
    + '<div id="gb-grid"></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body) {
    return '<details class="wsec"' + (secSeq++ === 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        tip: '同色系：同一大类下的亚类用深浅区分；定性多色：每个亚类各自一色。',
        options: Object.keys(GBC.PALETTE_NAMES).map((k) => ({ v: k, t: GBC.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + TK.field({ key: 'style.opacity', label: '气泡透明度', type: 'range', min: 0.4, max: 1, step: 0.02 }, S.style.opacity))
    + sec('图表设置',
      TK.field({
        key: 'style.sizeMode', label: '气泡大小的含义', type: 'select',
        tip: '平台口径是 P 越大气泡越大（P 大＝更不显著）；按显著性画请选 −log10P。',
        options: [{ v: 'p', t: 'P 值越大 → 气泡越大（平台口径）' },
          { v: 'neglog', t: '−log10P 越大（越显著）→ 气泡越大' },
          { v: 'fixed', t: '大小固定' }],
      }, S.style.sizeMode)
      + TK.field({ key: 'style.sizeMin', label: '气泡最小面积', type: 'range', min: 6, max: 120, step: 2 }, S.style.sizeMin)
      + TK.field({ key: 'style.sizeMax', label: '气泡最大面积', type: 'range', min: 60, max: 460, step: 10 }, S.style.sizeMax)
      + TK.field({
        key: 'style.jitter', label: '同组内分散度', type: 'range', min: 0.1, max: 0.48, step: 0.02,
        tip: '只在泳道内横向铺开，避免气泡叠在一起；固定种子，每次位置一致。',
      }, S.style.jitter)
      + TK.field({ key: 'style.showVal', label: '气泡上标数值', type: 'switch' }, S.style.showVal)
      + TK.field({ key: 'style.valSize', label: '数值字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.valSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="gb-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('坐标轴设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: '如 Lipid Classification' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: '如 log2(FC)' }, S.style.ylab)
      + TK.field({ key: 'style.labelSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.grid', label: '显示横向网格', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.zeroLine', label: '零线（虚线）', type: 'switch' }, S.style.zeroLine)
      + TK.field({ key: 'style.divider', label: '类别分隔竖线', type: 'switch' }, S.style.divider)
      + TK.field({
        key: 'style.order', label: '泳道排列', type: 'select',
        tip: '环形/分行排列会诱导"相邻即相似"，组别顺序最好按业务含义定，别随机。',
        options: [{ v: 'data', t: '按数据出现顺序' }, { v: 'alpha', t: '按名称字母序' },
          { v: 'ymean', t: '按组内均值从高到低' }],
      }, S.style.order))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.sizeLegend', label: '显示 P 值尺寸图例', type: 'switch' }, S.style.sizeLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 15, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 340 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="gb-preset">参数复原</button>'
    + '<button class="btn sm primary" id="gb-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：横轴是脂质的大类（如 GL / GP / SP），每类一条泳道；'
      + '纵轴是差异倍数的对数 log2(FC)，零线上方上调、下方下调；'
      + '气泡颜色区分亚类，同一大类下的亚类取同色系深浅；气泡大小标 P 值。</p>'
    + '<p><b>四维怎么读</b>：类别看横轴位置，方向与幅度看纵轴，亚类看颜色，'
      + '证据强度看气泡大小。同一泳道里横向位置只是避让、<b>不编码任何数值</b>，不要横着比远近。</p>'
    + '<p><b>气泡大小这回事要留神</b>：平台口径是 <b>P 值越大、气泡越大</b>，'
      + '也就是"越小越显著"—— 和多数火山图（越显著越大）方向相反。'
      + '投稿时若沿用这张图的默认口径，建议在图注里写清楚，或在「图表设置」里切成 −log10P。</p>'
    + '<p><b>数据格式</b>：五列固定顺序（物质 / 大类 / 亚类 / log2FC / P 值），带不带表头都行；'
      + 'log2FC 或 P 值缺失的行整行跳过，状态栏报实际点数。'
      + '大类建议 2–5 个、亚类 2–4 个，太多会挤成一团。</p>'
    + '<p><b>边界</b>：气泡大小与纵轴都是"汇总后的效应量"，图里没有样本量信息；'
      + '小样本算出来的大 FC 往往 P 值也不小，这张图分不清"效应大"和"证据弱"，'
      + '结论要回到原始检验与样本量上核对。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, numTxt) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:150px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numTxt ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows, nColMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 5);
    const nRow = Math.min(rows.length - 1, 12);
    let h = '<div style="max-height:230px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 12 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#gb-grid');
    if (!el) return;
    el.innerHTML = gridOf(S.t1, 5);
  }

  /* ---------------- 计算与出图 ---------------- */
  function parseText(text) {
    const lines = String(text || '').replace(/\r/g, '').split('\n').filter((l) => l.trim() !== '');
    if (!lines.length) throw new Error('文本框是空的');
    const sep = lines[0].indexOf('\t') >= 0 ? '\t' : (lines[0].indexOf(',') >= 0 ? ',' : /\s+/);
    return lines.map((l) => (typeof sep === 'string' ? l.split(sep) : l.trim().split(sep)))
      .map((r) => r.map((c) => c.trim()));
  }

  function run() {
    const ta = view.querySelector('#gb-text');
    try {
      S.t1 = parseText(ta ? ta.value : '');
      S.data = GBC.parseRows(S.t1);
      renderGrid();
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(GBC.render(S.data, S.style));
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    const up = d.rows.filter((r) => r.y > 0).length;
    ui.setChips('<span class="chip ok">点 <b>' + d.n + '</b></span>'
      + '<span class="chip">大类 <b>' + d.classes.length + '</b></span>'
      + '<span class="chip">亚类 <b>' + Object.keys(d.subsOf).reduce((s, k) => s + d.subsOf[k].length, 0) + '</b></span>'
      + '<span class="chip">上调 <b>' + up + '</b> · 下调 <b>' + (d.n - up) + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.n + ' 个物质，' + d.classes.length + ' 个大类（' + d.classes.join(' / ') + '）；'
      + 'log2FC 区间 ' + d.ymin.toFixed(3) + ' ~ ' + d.ymax.toFixed(3) + '，'
      + 'P 值区间 ' + d.pmin.toPrecision(3) + ' ~ ' + d.pmax.toPrecision(3)
      + '（气泡大小按 P 值线性映射到面积）。');
  }

  /* ---------------- 数据入口 ---------------- */
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/groupbubble/demo_data.json')).json();
      const text = d.rows.map((r) => r.join('\t')).join('\n');
      const ta = view.querySelector('#gb-text');
      if (ta) ta.value = text;
      const msg = view.querySelector('#gb-msg');
      if (msg) msg.innerHTML = '示例数据：' + (d.rows.length - 1) + ' 个差异脂质代谢物，'
        + 'GL / GP / SP 三个大类。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      const ta = view.querySelector('#gb-text');
      if (ta) ta.value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#gb-run').addEventListener('click', run);
  view.querySelector('#gb-demo').addEventListener('click', loadDemo);
  view.querySelector('#gb-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(GBC.toCsv(S.data), 'group_bubble_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gb-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#gb-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#gb-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#gb-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.groupbubble.style', JSON.stringify(S.style));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
    });
    view.querySelectorAll('[data-for]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.for);
      el.textContent = v == null ? '' : v;
    });
    const b = view.querySelector('#gb-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#gb-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());

  ui.onExport(() => 'group_bubble_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.groupbubble.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
