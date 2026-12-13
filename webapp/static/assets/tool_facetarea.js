/* 折线面积图页面（数据作图 → 基础分析 / 线面图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图卡片分六组：标题设置 / X轴设置 / Y轴设置 / 图例设置 / 图形颜色 / 图形大小。
 */
Pages.tool_facetarea = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, FLA.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '折线面积图',
    sub: '每个系列单独一块面板并排，共用一根纵轴：看各自走势，也能横向比高低',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第一列是 x 类别（1d/3d/…），'
    + '其余每列一个系列；一个系列一块面板，并排铺开。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">缺测值会断口：连续段各自成面，不会连成一条假线。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ds-run">上传</button>'
    + '<button class="btn sm" id="ds-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置（六组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('标题设置',
      TK.field({ key: 'style.titleText', label: '图标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('X轴设置',
      TK.field({ key: 'style.xLabel', label: '显示 x 轴标签', type: 'switch' }, S.style.xLabel)
      + TK.field({ key: 'style.xLabelSize', label: 'x 标签字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.xLabelSize)
      + TK.field({ key: 'style.gapFrac', label: '面板间距', type: 'range', min: 0, max: 0.6, step: 0.02,
        tip: '占单个面板槽宽的比例。原图约 0.20（间距 34px / 面板 165px）。' }, S.style.gapFrac))
    + sec('Y轴设置',
      TK.field({ key: 'style.yStart', label: '纵轴起点', type: 'number', num: true, step: 1,
        tip: '原图从 0 起。改大会把底部切掉，面积不再正比于数值。' }, S.style.yStart)
      + TK.field({ key: 'style.yHeadroom', label: '顶部余量倍数', type: 'range', min: 1, max: 2.5, step: 0.05,
        tip: '轴上限 = 数据最大值 × 这个倍数，再向上取整到整齐刻度。原图是 1.5（60 → 90）；填 1 就是紧贴数据。' }, S.style.yHeadroom)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.tickColor', label: '刻度颜色', type: 'color' }, S.style.tickColor)
      + TK.field({ key: 'style.grid', label: '显示横向网格', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 8, max: 18, step: 0.5 }, S.style.legendSize))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(FLA.PALETTE_NAMES).map((k) => ({ v: k, t: FLA.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + TK.field({ key: 'style.fillAlpha', label: '填充不透明度', type: 'range', min: 0.1, max: 1, step: 0.02,
        tip: '原图口径 0.72：填充 = 基色叠 28% 白，描边用基色本色。' }, S.style.fillAlpha)
      + TK.field({ key: 'style.lineWidth', label: '折线宽度', type: 'range', min: 0, max: 5, step: 0.2,
        tip: '0 = 只填色不描边。' }, S.style.lineWidth))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 400 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 240 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：宽表里每一列是一个系列，<b>每个系列单独占一块面板</b>，'
      + '面板并排；面积从基线填到折线，折线上压一条同色深描边。'
      + '三块共用同一根纵轴和同一条基线，所以既看得出各自的走势，也能横向比高低。</p>'
    + '<p><b>和「填充面积图」的区别</b>：那张把所有系列叠在同一块面板里（会互相遮盖）；'
      + '这张一个系列一块、互不遮挡，系列多的时候更清楚。</p>'
    + '<p><b>纵轴为什么到 90</b>：数据最大是 60，平台把轴上限设成 <b>1.5 倍</b>再取整到刻度（60 → 90），'
      + '所以顶部留了一截空白。想贴紧数据把「顶部余量倍数」调到 1 即可。</p>'
    + '<p><b>颜色口径</b>：填充是基色 72% 叠白（<code>0.72 × #490A5F + 0.28 × 白 = #7B4D8C</code>，与截图逐像素一致），'
      + '描边用基色本色。调整「填充不透明度」可以改深浅。</p>'
    + '<p><b>读图边界</b>：① 三块面板<b>基线相同、纵轴相同</b>，块与块之间可以直接比高度；'
      + '② x 轴标签在每块下面重复出现，是同一组类别，不是三组不同的时间；'
      + '③ 块之间的空白只是分隔，<b>空白处没有数据</b>，不要当成时间间隔；'
      + '④ 面积只反映「值 × 位置」，比较两个系列请直接比同一位置的高度差。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:110px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 9);
    const nRow = Math.min(rows.length - 1, 10);
    let h = '<div style="max-height:200px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 10 行。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#ds-grid');
    const dims = view.querySelector('#ds-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = FLA.parse(S.t1);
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
    const t0 = Date.now();
    try {
      ui.setPlot(FLA.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const peak = d.series.map((s) => {
      let best = { v: -Infinity, i: -1 };
      s.vals.forEach((v, i) => { if (isFinite(v) && v > best.v) best = { v, i }; });
      return { name: s.name, v: best.v, cat: best.i >= 0 ? d.cats[best.i] : '-' };
    }).reduce((a, b) => (b.v > a.v ? b : a), { name: '-', v: 0, cat: '-' });

    ui.setChips('<span class="chip ok">系列 <b>' + d.nSeries + '</b></span>'
      + '<span class="chip">类别 <b>' + d.nCat + '</b></span>'
      + '<span class="chip">最大 <b>' + d.vmax + '</b></span>'
      + '<span class="chip">纵轴 0~<b>' + d.yMax + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nSeries + ' 个系列各占一块面板、共用纵轴 0~' + d.yMax + '（步长 ' + d.yStep + '）；'
      + '最高点是 ' + peak.name + ' 在 ' + peak.cat + ' 的 ' + peak.v + '。'
      + '用时 ' + ms + ' ms。'
      + (d.skipped ? ' 跳过 ' + d.skipped + ' 行空名称。' : ''));
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#ds-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#ds-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, (rows[0] || []).length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/facetarea/demo_data.json')).json();
      setT1(d.rows, '示例数据（3 系列 × 6 类别）');
      view.querySelector('#ds-msg').innerHTML = '示例数据：1d/3d/5d/7d/14d/21d 六个时点，A/B/C 三个系列。'
        + '换自己的数据点「选择文件」或直接拖进来。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      setT1(rows, file.name);
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#ds-pick').addEventListener('click', () => view.querySelector('#dsd-drop').click());
  view.querySelector('#ds-demo').addEventListener('click', loadDemo);
  view.querySelector('#ds-run').addEventListener('click', run);
  view.querySelector('#ds-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(FLA.toCsv(S.data), 'line_area_' + Tools.stamp() + '.csv');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ds-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ds-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.facetarea.style', JSON.stringify(S.style));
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
  }

  Tools.dropzone(view.querySelector('#dsd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());

  ui.onExport(() => 'line_area_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.facetarea.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
