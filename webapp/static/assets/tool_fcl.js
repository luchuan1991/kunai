/* 复合连线堆叠柱状图页面（科研作图 → 基础分析 / 柱状）
 *
 * 数据：group1（分面）/ group2（X）/ group3（段）/ value。
 * 柱看构成，线看趋势（默认连柱顶合计，也可指定连某一段）。
 */
Pages.tool_fcl = function (view, it) {
  const S = {
    t1: null, data: null, label: '',
    style: Object.assign({}, FCL.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '复合连线堆叠柱状图',
    sub: '每个分面一组堆叠柱，红线连的是柱顶合计：柱看构成、线看趋势，两件事分开读',
  });

  /* ---------------- 页签 1 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="fc-name" class="tk-input" readonly placeholder="请输入内容"'
    + ' style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0">'
    + '<button class="btn sm primary" id="fc-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="fc-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="fc-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">四列长表：group1（分面）/ group2（X 轴）/ '
    + 'group3（段）/ value。</span></div>'
    + '<div class="tk-hint" id="fc-dims" style="margin:6px 0 4px">未载入</div>'
    + '<div id="fc-grid"></div>'
    + '<div class="tk-hint" id="fc-msg">缺格不画柱、线在该处断开（不用 0 顶上）；同一 (分面, X, 段) 出现多次会相加。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="fc-run">上传</button>'
    + '<button class="btn sm" id="fc-csv">导出数据表</button></div>');

  /* ---------------- 页签 2 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '<summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  const lineOpts = () => {
    const base = [{ v: 'total', t: '柱顶合计' }];
    if (S.data) S.data.segs.forEach((s) => base.push({ v: 'seg:' + s, t: '只连「' + s + '」' }));
    return base;
  };

  ui.pane('图形设置',
    sec('连线',
      TK.field({ key: 'style.lineMode', label: '连线连什么', type: 'select', options: lineOpts() }, S.style.lineMode)
      + TK.field({ key: 'style.lineColor', label: '线颜色', type: 'color' }, S.style.lineColor)
      + TK.field({ key: 'style.lineWidth', label: '线宽', type: 'range', min: 0.5, max: 4, step: 0.1 }, S.style.lineWidth)
      + TK.field({ key: 'style.showPoints', label: '画数据点', type: 'switch' }, S.style.showPoints)
      + TK.field({ key: 'style.pointR', label: '点半径', type: 'range', min: 1, max: 6, step: 0.2 }, S.style.pointR)
      + TK.field({ key: 'style.lineDash', label: '虚线样式', type: 'text', ph: '如 5 3；留空＝实线' }, S.style.lineDash))
    + sec('柱与分面',
      TK.field({ key: 'style.barWidth', label: '柱宽', type: 'range', min: 0.15, max: 0.9, step: 0.02 }, S.style.barWidth)
      + TK.field({ key: 'style.whiteEdge', label: '段间白边', type: 'range', min: 0, max: 3, step: 0.2 }, S.style.whiteEdge)
      + TK.field({ key: 'style.facetGap', label: '分面间距', type: 'range', min: 0, max: 60, step: 2 }, S.style.facetGap)
      + TK.field({ key: 'style.facetTitle', label: '显示分面标题', type: 'switch' }, S.style.facetTitle)
      + TK.field({ key: 'style.facetTitleSize', label: '分面标题字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.facetTitleSize))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(FCL.PALETTES).map((k) => ({ v: k, t: FCL.PALETTES[k].name })),
      }, S.style.palette)
      + '<div id="fc-colors" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 10px"><button class="btn sm" id="fc-random">随机变色</button></div>')
    + sec('坐标轴与文字',
      TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text', ph: '如 relative level' }, S.style.yTitle)
      + TK.field({ key: 'style.yTicks', label: '纵轴格数', type: 'range', min: 2, max: 10, step: 1 }, S.style.yTicks)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.xLabelSize', label: 'X 标签字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.xLabelSize)
      + TK.field({ key: 'style.xLabelRotate', label: 'X 标签角度', type: 'range', min: 0, max: 90, step: 15 }, S.style.xLabelRotate)
      + TK.field({ key: 'style.axisColor', label: '轴与文字颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.showGrid', label: '横向网格', type: 'switch' }, S.style.showGrid))
    + sec('标题与大小',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 520 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="fc-preset">参数复原</button>'
    + '<button class="btn sm primary" id="fc-save">参数保存</button></div>');

  /* ---------------- 页签 3 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>柱与线是两件事</b>：柱子按 group3 分段堆叠（看构成），红线连接<b>每根柱的合计</b>（看趋势）。'
      + '因为柱顶本来就是合计，线正好压在柱顶——所以线不会告诉你任何新数，它只是把 4 个分面里'
      + '「先升后降」这类形状拉出来，让人一眼扫到。想改成连某一段，面板里切「连线连什么」。</p>'
    + '<p><b>分面共用一把尺</b>：四个分面对齐同一个 Y 轴，所以 A 的柱能直接和 D 的柱比高。'
      + '如果把每个分面各自缩放，跨分面就不可比了——本卡不提供这个开关，避免误读。</p>'
    + '<p><b>缺格怎么处理</b>：某分面某 X 一个段都没有时不画柱，线在该处<b>断开</b>，不用 0 顶上。'
      + '示例里 Apoc1 只有 3/4/6 mo.，但每个 X 都还有 Ldlr1，所以没有断点。</p>'
    + '<p><b>读图边界</b>：① 线连的是合计，别把它读成某一段的趋势；② 各段数值单位要一致才能堆；'
      + '③ 分面一多（>6）时每个分面会很窄，建议改窄一点的高度或分两行画。</p>'
    + '</div>');

  /* ---------------- 预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:90px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 6);
    const nRow = Math.min(rows.length - 1, 8);
    let h = '<div style="max-height:180px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v == null ? '' : v, j >= 3 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 8 行。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#fc-grid');
    const dims = view.querySelector('#fc-dims');
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    if (el) el.innerHTML = gridOf(S.t1);
  }

  function renderColorRows() {
    const box = view.querySelector('#fc-colors');
    if (!box) return;
    if (!S.data || !S.data.segs.length) {
      box.innerHTML = '<div class="tk-hint">载入数据后，这里按段逐个给取色器。</div>';
      return;
    }
    const pal = FCL.PALETTES[S.style.palette] || FCL.PALETTES.original;
    box.innerHTML = S.data.segs.map((s, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:3px 0">'
      + '<label style="margin:0;font-size:11px">' + TK.esc(s) + '</label>'
      + '<input type="color" data-si="' + i + '" value="'
      + ((S.style.colors && S.style.colors[i]) || pal.colors[i % pal.colors.length]) + '" '
      + 'style="width:56px;height:24px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff"></div>').join('');
    box.querySelectorAll('input[data-si]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[+el.dataset.si] = el.value;
        paint();
      });
    });
  }

  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = FCL.parse(S.t1);
      paint();
      renderColorRows();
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
      ui.setPlot(FCL.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const modeName = S.style.lineMode === 'total' ? '柱顶合计'
      : ('只连「' + String(S.style.lineMode).slice(4) + '」');
    ui.setChips('<span class="chip ok">分面 <b>' + d.nFacets + '</b></span>'
      + '<span class="chip">X 类目 <b>' + d.nCats + '</b></span>'
      + '<span class="chip">段 <b>' + d.nSegs + '</b></span>'
      + '<span class="chip">柱 <b>' + d.nBars + '</b></span>'
      + '<span class="chip">连线 <b>' + modeName + '</b></span>'
      + (d.nMissing ? '<span class="chip">缺格 <b>' + d.nMissing + '</b></span>' : '')
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    const peak = d.facets.map((f, fi) => ({
      f, t: Math.max.apply(null, d.grid[fi].map((c) => (c.empty ? 0 : c.total))),
    })).sort((a, b) => b.t - a.t)[0];
    ui.setStatus(d.nFacets + ' 个分面 × ' + d.nCats + ' 个 X 类目 × ' + d.nSegs + ' 个段，共画 '
      + d.nBars + ' 根柱；合计最高的是分面 ' + peak.f + '（' + peak.t.toFixed(2) + '），纵轴到 '
      + d.geo.yMax + '。红线连' + modeName + '。'
      + (d.nMissing ? ' 有 ' + d.nMissing + ' 个缺格，线在缺格处断开。' : '')
      + '用时 ' + ms + ' ms。');
  }

  function setTable(rows, label) {
    S.t1 = rows; S.label = label;
    const nameEl = view.querySelector('#fc-name');
    if (nameEl) nameEl.value = label;
    const msg = view.querySelector('#fc-msg');
    if (msg) {
      msg.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
        + Math.max(0, (rows[0] || []).length) + ' 列。';
    }
    renderGrid();
    run();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/fcl/demo_data.json')).json();
      setTable(d.rows, '示例数据（4 分面 × 4 时间点 × 2 指标）');
      const msg = view.querySelector('#fc-msg');
      if (msg) msg.innerHTML = '示例与卡片同源：A–D 四个分面，3/4/6/8 mo. 四个时间点，Apoc1 与 Ldlr1 两段。'
        + '注意 Apoc1 只有 3/4/6 mo.（原表就没有 8 mo.），但每个时间点都还有 Ldlr1，所以线没有断。';
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      setTable(rows, file.name);
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  view.querySelector('#fc-pick').addEventListener('click', () => view.querySelector('#fc-drop').click());
  view.querySelector('#fc-demo').addEventListener('click', loadDemo);
  view.querySelector('#fc-run').addEventListener('click', run);
  view.querySelector('#fc-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(FCL.toCsv(S.data), 'facet_line_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#fc-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 170);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    S.style.colors = (S.data ? S.data.segs : []).map(rnd);
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已随机换色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#fc-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#fc-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.facet_line.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#fc-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => {
    paint();
    if (S.data) renderColorRows();
  });

  ui.onExport(() => 'facet_line_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.facet_line.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
