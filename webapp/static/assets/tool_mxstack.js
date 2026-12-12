/* 矩阵堆叠柱状图 / 矩阵百分比柱状图（可编辑）页面
 *
 * 一张页面服务两张卡：
 *   matrix_stack_tool —— 柱高＝原始值累加；
 *   matrix_pct_tool   —— 每格按 Σ|v| 归一，正负各自 100%。
 * 版式：右侧三页签「上传数据 / 图形设置 / 说明」。
 */
Pages.tool_mxstack = function (view, it) {
  const isPct = String(it.id || '').indexOf('pct') >= 0;
  const S = {
    t1: null, data: null, label: '',
    style: Object.assign({}, MXS.DEFAULT_STYLE, isPct ? { mode: 'pct' } : { mode: 'counts' }),
  };
  const ui = TK.shell(view, {
    title: it.name || (isPct ? '矩阵百分比柱状图（可编辑）' : '矩阵堆叠柱状图（可编辑）'),
    sub: isPct
      ? '每个格子一根 100% 小柱：先看同一行里各列的比例差，再看同一列里三行的变化'
      : '每个格子一根小堆叠柱，零线居中、正值向上负值向下；所有格子共用一把尺，横看竖看都能比',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="mx-name" class="tk-input" readonly placeholder="请输入内容"'
    + ' style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0">'
    + '<button class="btn sm primary" id="mx-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="mx-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="mx-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第 1 列 group1（矩阵的列）、第 2 列 group2（矩阵的行）、'
    + '第 3 列起每列一个段（基因 / 指标）。</span></div>'
    + '<div class="tk-hint" id="mx-dims" style="margin:6px 0 4px">未载入</div>'
    + '<div id="mx-grid"></div>'
    + '<div class="tk-hint" id="mx-msg">同一 (group1, group2) 出现多行会相加；空格当缺失，不出段。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="mx-run">上传</button>'
    + '<button class="btn sm" id="mx-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '<summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('格子与柱子',
      TK.field({ key: 'style.barWidth', label: '柱宽', type: 'range', min: 0.15, max: 0.9, step: 0.02,
        tip: '柱宽 / 格宽，上限 60px。' }, S.style.barWidth)
      + TK.field({ key: 'style.cellPad', label: '格内留白', type: 'range', min: 0, max: 20, step: 1 }, S.style.cellPad)
      + TK.field({ key: 'style.whiteEdge', label: '段间白边', type: 'range', min: 0, max: 3, step: 0.2 }, S.style.whiteEdge)
      + TK.field({ key: 'style.showZeroLine', label: '画零线', type: 'switch' }, S.style.showZeroLine)
      + TK.field({ key: 'style.zeroColor', label: '零线颜色', type: 'color' }, S.style.zeroColor)
      + TK.field({ key: 'style.showTotal', label: '格顶写正负合计', type: 'switch' }, S.style.showTotal)
      + TK.field({ key: 'style.totalSize', label: '合计字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.totalSize)
      + TK.field({ key: 'style.showSegLabel', label: '段内写数值', type: 'switch' }, S.style.showSegLabel)
      + TK.field({ key: 'style.segLabelSize', label: '段内字号', type: 'range', min: 6, max: 12, step: 0.5 }, S.style.segLabelSize))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(MXS.PALETTES).map((k) => ({ v: k, t: MXS.PALETTES[k].name })),
      }, S.style.palette)
      + '<div id="mx-colors" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 10px"><button class="btn sm" id="mx-random">随机变色</button></div>')
    + sec('标题与文字',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.colTitle', label: '列维度标题', type: 'text', ph: '如 group1' }, S.style.colTitle)
      + TK.field({ key: 'style.headerSize', label: '列头字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.headerSize)
      + TK.field({ key: 'style.labelSize', label: '行标字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.axisSize', label: '标尺说明字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.axisColor', label: '文字颜色', type: 'color' }, S.style.axisColor))
    + sec('图例与大小',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 480 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="mx-preset">参数复原</button>'
    + '<button class="btn sm primary" id="mx-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>矩阵怎么摆</b>：第 1 列 group1 是<b>列</b>（如 WD / Rev），第 2 列 group2 是<b>行</b>（如 3 mo. / 4 mo. / 6 mo.），'
      + '第 3 列起每列一个段。一个 (group1, group2) 就是矩阵里的一格，格内一根小堆叠柱。</p>'
    + '<p><b>零线居中</b>：这批数据本来就有负值（Ldlr1–5 都是 −0.08 ~ −0.24），所以每格零线画在竖直中心，'
      + '正值向上、负值向下堆。<b>所有格子共用一把尺</b>，跨格比高矮才有意义；左上角写着「单侧满格 X」。</p>'
    + '<p><b>百分比模式的分母</b>：用 <b>Σ|v|</b>（绝对值之和），不是「正值之和」。'
      + '有负值时用正值之和当分母会出现分母为 0 或负数、比例翻号的情况；用 Σ|v| 才能保证'
      + '「正段占比 + 负段占比 = 100」，轴固定 −100…100。</p>'
    + '<p><b>读图边界</b>：① 格顶数字是<b>正负相加</b>后的净合计，不是绝对值之和；'
      + '② 段内百分比在 pct 模式下是「占该格 Σ|v| 的比例」，不是占正值总和；'
      + '③ 格子大小相同，但列数多时每格变窄，柱子会被压细（上限 60px，不会溢出）。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:82px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 9);
    const nRow = Math.min(rows.length - 1, 9);
    let h = '<div style="max-height:190px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v == null ? '' : v, j > 1 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 9 行。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#mx-grid');
    const dims = view.querySelector('#mx-dims');
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    if (el) el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 逐段取色 ---------------- */
  function renderColorRows() {
    const box = view.querySelector('#mx-colors');
    if (!box) return;
    if (!S.data || !S.data.segs.length) {
      box.innerHTML = '<div class="tk-hint">载入数据后，这里按段逐个给取色器。</div>';
      return;
    }
    const pal = MXS.PALETTES[S.style.palette] || MXS.PALETTES.original;
    box.innerHTML = S.data.segs.map((s, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:2px 0">'
      + '<label style="margin:0;font-size:11px">' + TK.esc(s) + '</label>'
      + '<input type="color" data-si="' + i + '" value="'
      + ((S.style.colors && S.style.colors[i]) || pal.colors[i % pal.colors.length]) + '" '
      + 'style="width:52px;height:22px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff"></div>').join('');
    box.querySelectorAll('input[data-si]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[+el.dataset.si] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = MXS.parse(S.t1);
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
      ui.setPlot(MXS.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const d2 = (v) => (Math.abs(v) < 1e-9 ? '0' : (Math.abs(v) >= 1 ? v.toFixed(2) : v.toFixed(3)));
    ui.setChips('<span class="chip ok">行 <b>' + d.nRows + '</b></span>'
      + '<span class="chip">列 <b>' + d.nCols + '</b></span>'
      + '<span class="chip">段 <b>' + d.nSegs + '</b></span>'
      + '<span class="chip">非空格 <b>' + d.nCells + '</b></span>'
      + '<span class="chip">单侧满格 <b>' + (isPct ? '100%' : d.geo.halfMax) + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nRows + ' 行 × ' + d.nCols + ' 列 = ' + (d.nRows * d.nCols) + ' 格（非空 ' + d.nCells
      + ' 格），每格 ' + d.nSegs + ' 个段。正值最大 ' + d2(d.maxPos) + '、负值最大 −' + d2(d.maxNeg)
      + '，零线居中、共用一把尺（单侧满格 ' + (isPct ? '100%' : d.geo.halfMax) + '）。'
      + (isPct ? '百分比按 Σ|v| 归一，正负各自向上/下堆。' : '')
      + '用时 ' + ms + ' ms。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    S.t1 = rows; S.label = label;
    const nameEl = view.querySelector('#mx-name');
    if (nameEl) nameEl.value = label;
    const msg = view.querySelector('#mx-msg');
    if (msg) {
      msg.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
        + Math.max(0, (rows[0] || []).length) + ' 列。';
    }
    renderGrid();
    run();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/mxstack/demo_data.json')).json();
      setTable(isPct ? d.pct : d.counts, isPct ? '示例（3 组 × 3 时间点 × 8 指标）' : '示例（2 组 × 3 时间点 × 8 指标）');
      const msg = view.querySelector('#mx-msg');
      if (msg) msg.innerHTML = '示例与卡片同源：' + (isPct ? 'A/B/C 三组' : 'WD/Rev 两组') + ' × 3 / 4 / 6 mo. × 8 个指标；'
        + 'Ldlr1–5 在原表里是重复的负值（约 −0.08 ~ −0.24），所以下半截是五段等高的负堆。';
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

  /* ---------------- 交互 ---------------- */
  view.querySelector('#mx-pick').addEventListener('click', () => view.querySelector('#mx-drop').click());
  view.querySelector('#mx-demo').addEventListener('click', loadDemo);
  view.querySelector('#mx-run').addEventListener('click', run);
  view.querySelector('#mx-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(MXS.toCsv(S.data, S.style), 'matrix_stack_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#mx-random').addEventListener('click', () => {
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
  view.querySelector('#mx-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#mx-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.matrix_stack.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#mx-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => {
    paint();
    if (S.data) renderColorRows();
  });

  ui.onExport(() => (isPct ? 'matrix_pct_' : 'matrix_stack_') + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.matrix_stack.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};

/* 百分比版共用同一套页面逻辑，只换默认口径 */
Pages.tool_mxpct = Pages.tool_mxstack;
