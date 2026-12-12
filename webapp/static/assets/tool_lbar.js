/* 连线柱状图 页面（科研作图 → 连线柱状图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片七组：图表设置 / 点的设置 / 连线设置 / 标题设置 /
 * 坐标轴设置 / 图例设置 / 图形颜色。
 * 数据：3 列 —— 变量名 / 维度1 / 维度2，C 列定柱高，折线穿过柱顶。
 */
Pages.tool_lbar = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, LBAR.DEFAULT_STYLE) };
  const ui = TK.shell(view, {
    title: it.name || '连线柱状图',
    sub: '柱高取 C 列、柱身按 B 列分段，折线穿过各柱顶端，同时看两个维度的量与趋势',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="lb-name">文件名</label>'
    + '<input id="lb-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="lb-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="lb-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="lb-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首行是列名。3 列：A 变量名、B 第一个维度、'
    + 'C 第二个维度。C 列决定柱高，折线走 C 列。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="lb-dims" style="margin:0"></span></div>'
    + '<div id="lb-grid"></div>'
    + '<div class="tk-hint" id="lb-msg">一行一个变量。B 列在柱身里划一道分界，C 列是柱顶高度。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="lb-run">上传</button>'
    + '<button class="btn sm" id="lb-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const colLabel = (i) => (S.data ? TK.esc(S.data.labels[i]) : (i ? '第二维度' : '第一维度'));

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.barTotal', label: '柱总高取列', type: 'select',
        options: [{ v: 'c', t: 'C 列（原卡片）' }, { v: 'b', t: 'B 列' },
          { v: 'sum', t: 'B + C' }],
        tip: '原卡片：柱顶高度 = C 列（第二维度），折线也走 C 列。'
          + '想改成「柱看 B、线看 C」的老式双轴图，选第一个维度。' }, S.style.barTotal)
      + TK.field({ key: 'style.barInner', label: '柱身内分段', type: 'select',
        options: [{ v: 'b', t: '按 B 列分段' }, { v: 'none', t: '不分段' }],
        tip: '按第一维度在柱内划一道线：0→B 段主色、B→C 段次色。' }, S.style.barInner)
      + TK.field({ key: 'style.barRatio', label: '柱宽比例', type: 'range', min: 0.2, max: 1, step: 0.005,
        tip: '柱宽 ÷ 类目间距。原卡片实测 0.656，柱子不算粗，留白也多。' }, S.style.barRatio)
      + TK.field({ key: 'style.barGapOn', label: '分段白缝', type: 'switch' }, S.style.barGapOn)
      + TK.field({ key: 'style.barGapW', label: '白缝粗细', type: 'range', min: 0.5, max: 3, step: 0.1 }, S.style.barGapW)
      + TK.field({ key: 'style.width', label: '画布宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '画布高', type: 'number', num: true, step: 20, min: 320 }, S.style.height)
      + TK.field({ key: 'style.valOn', label: '标数值', type: 'switch',
        tip: '在柱顶上方写 C 列的数值，原卡片没有。' }, S.style.valOn)
      + TK.field({ key: 'style.valDec', label: '数值小数位', type: 'range', min: 0, max: 3, step: 1 }, S.style.valDec))
    + sec('点的设置',
      TK.field({ key: 'style.dotOn', label: '显示顶点', type: 'switch' }, S.style.dotOn)
      + TK.field({ key: 'style.dotR', label: '顶点大小', type: 'range', min: 1, max: 9, step: 0.05,
        tip: '原卡片实测直径 7px（绘图区宽 731px），换成这里的画布约 3.35。' }, S.style.dotR)
      + TK.field({ key: 'style.dotColor', label: '顶点颜色', type: 'color' }, S.style.dotColor)
      + TK.field({ key: 'style.dotStrokeOn', label: '顶点描边', type: 'switch' }, S.style.dotStrokeOn)
      + TK.field({ key: 'style.dotStroke', label: '描边颜色', type: 'color' }, S.style.dotStroke)
      + TK.field({ key: 'style.dotStrokeW', label: '描边粗细', type: 'range', min: 0.2, max: 3, step: 0.1 }, S.style.dotStrokeW))
    + sec('连线设置',
      TK.field({ key: 'style.lineOn', label: '显示折线', type: 'switch' }, S.style.lineOn)
      + TK.field({ key: 'style.lineMode', label: '线型', type: 'select',
        options: [{ v: 'smooth', t: '平滑（原卡片）' }, { v: 'straight', t: '折线' },
          { v: 'step', t: '阶梯' }],
        tip: '原卡片是平滑曲线（Catmull-Rom），不是折线段。' }, S.style.lineMode)
      + TK.field({ key: 'style.lineSmooth', label: '平滑度', type: 'range', min: 0, max: 1, step: 0.05,
        tip: '只在「平滑」线型下生效。0.5 是标准 Catmull-Rom 张力，调到 0 就退回折线。' }, S.style.lineSmooth)
      + TK.field({ key: 'style.lineFrom', label: '折线取值列', type: 'select',
        options: [{ v: 'c', t: 'C 列（原卡片）' }, { v: 'b', t: 'B 列' },
          { v: 'total', t: '柱顶高度' }],
        tip: '原卡片折线走 C 列，正好落在柱顶。柱高改过之后仍想贴柱顶，选「柱顶实际高度」。' }, S.style.lineFrom)
      + TK.field({ key: 'style.lineW', label: '线宽', type: 'range', min: 0.4, max: 5, step: 0.05 }, S.style.lineW)
      + TK.field({ key: 'style.lineColor', label: '线颜色', type: 'color' }, S.style.lineColor)
      + TK.field({ key: 'style.lineAlpha', label: '线透明度', type: 'range', min: 0.1, max: 1, step: 0.05 }, S.style.lineAlpha))
    + sec('标题设置',
      TK.field({ key: 'style.titleOn', label: '显示标题', type: 'switch',
        tip: '原卡片标题在页面顶部，图上没有标题，所以默认关闭。' }, S.style.titleOn)
      + TK.field({ key: 'style.title', label: '标题文字', type: 'text', ph: '留空则不显示' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 28, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold)
      + TK.field({ key: 'style.xTitle', label: 'X 轴标题', type: 'text', ph: '留空则不显示' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text', ph: '留空则不显示' }, S.style.yTitle)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 8, max: 22, step: 0.5 }, S.style.axisTitleSize)
      + TK.field({ key: 'style.axisTitleColor', label: '轴标题颜色', type: 'color' }, S.style.axisTitleColor))
    + sec('坐标轴设置',
      '<div class="tk-hint" style="margin:2px 0 8px">原卡片 Y 轴 0~55、步长 5 —— 数据最高 47.66，'
      + '留 15% 余量后取整档。三项留空即自动。</div>'
      + TK.field({ key: 'style.yMin', label: 'Y 最小值', type: 'number', num: true, ph: '自动' }, S.style.yMin)
      + TK.field({ key: 'style.yMax', label: 'Y 最大值', type: 'number', num: true, ph: '自动' }, S.style.yMax)
      + TK.field({ key: 'style.yStep', label: 'Y 刻度间隔', type: 'number', num: true, ph: '自动' }, S.style.yStep)
      + TK.field({ key: 'style.baseSize', label: '刻度字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.baseSize)
      + TK.field({ key: 'style.tickWeight', label: '刻度字重', type: 'select',
        options: [{ v: '700', t: '加粗（原卡片）' }, { v: '', t: '常规' }] }, S.style.tickWeight)
      + TK.field({ key: 'style.tickColor', label: '刻度颜色', type: 'color' }, S.style.tickColor)
      + TK.field({ key: 'style.gridOn', label: '显示网格', type: 'switch' }, S.style.gridOn)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.gridW', label: '网格粗细', type: 'range', min: 0.3, max: 3, step: 0.1 }, S.style.gridW)
      + TK.field({ key: 'style.frameOn', label: '显示边框', type: 'switch',
        tip: '原卡片没有深色轴线，只有一圈浅蓝灰细边框。' }, S.style.frameOn)
      + TK.field({ key: 'style.frameColor', label: '边框颜色', type: 'color' }, S.style.frameColor))
    + sec('图例设置',
      TK.field({ key: 'style.legendOn', label: '显示图例', type: 'switch' }, S.style.legendOn)
      + TK.field({ key: 'style.legendPos', label: '图例位置', type: 'select',
        options: [{ v: 'right', t: '右侧外置' }, { v: 'tr', t: '右上' },
          { v: 'tl', t: '左上' }] }, S.style.legendPos)
      + TK.field({ key: 'style.legendY', label: '垂直位置', type: 'range', min: 0, max: 1, step: 0.01,
        tip: '只在「右侧外置」时生效。原卡片落在 0.81（偏下）。' }, S.style.legendY)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.legendMarkR', label: '标记大小', type: 'range', min: 2, max: 10, step: 0.1 }, S.style.legendMarkR)
      + TK.field({ key: 'style.legendRowH', label: '行距', type: 'range', min: 0.6, max: 2, step: 0.05 }, S.style.legendRowH)
      + TK.field({ key: 'style.legendColor', label: '图例文字颜色', type: 'color' }, S.style.legendColor))
    + sec('图形颜色',
      '<div class="tk-hint" style="margin:2px 0 8px">四色取自原卡片实测像素。'
      + '柱身下半段是主色、上半段是次色，折线与顶点点色各自独立。</div>'
      + TK.field({ key: 'style.bar1', label: '柱主色（0→' + colLabel(0) + '）', type: 'color' }, S.style.bar1)
      + TK.field({ key: 'style.bar2', label: '柱次色（' + colLabel(0) + '→' + colLabel(1) + '）', type: 'color' }, S.style.bar2)
      + TK.field({ key: 'style.lineColor', label: '折线颜色', type: 'color' }, S.style.lineColor)
      + TK.field({ key: 'style.dotColor', label: '顶点颜色', type: 'color' }, S.style.dotColor)
      + TK.field({ key: 'style.barAlpha', label: '柱子透明度', type: 'range', min: 0.2, max: 1, step: 0.05 }, S.style.barAlpha)
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg)
      + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="lb-recolor">恢复默认配色</button></div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="lb-preset">参数复原</button>'
    + '<button class="btn sm primary" id="lb-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：一行一个变量，一根柱子。柱子的总高度取 <b>C 列</b>，'
      + '柱身在 <b>B 列</b> 的高度处换色 —— 下半段是主色、上半段是次色。'
      + '所以一根柱子同时读出两个数（下沿到分界 = B，分界到柱顶 = C−B），'
      + '折线再把这些柱顶连起来，走的就是 C 列的趋势。'
      + '柱看的是「有多少」，折线看的是「怎么变」。</p>'
    + '<p><b>折线是平滑曲线，不是折线段</b>：原卡片用 Catmull-Rom 三次样条过点，'
      + '所以在陡升陡降处会看到一点过冲（例如 C 到 D 之间先微微拱起再落下）。'
      + '这是样条的固有行为，不是画错。要严格的直线段，把线型切成「折线」。</p>'
    + '<p><b>图例为什么只有两项</b>：第一行实心圆是柱（B 列的颜色），'
      + '第二行「短线 + 圆点」是折线（C 列）。柱身上半段的次色不在图例里，'
      + '它是用来区分「分界以上」的那一截，读图时靠位置理解。</p>'
    + '<p><b>Y 轴上界怎么定的</b>：数据最高 47.66，先乘 1.15 留出余量，再取整档，'
      + '得到 0~55、步长 5 —— 和原卡片一致。所以柱子顶到 47.66 时离轴顶还有一小段，'
      + '这是刻意的，不是没画满。要贴紧就在坐标轴设置里手填最大值。</p>'
    + '<p><b>和「折线柱状复合图」的区别</b>：那张是堆叠面积 + 百分比柱，看构成；'
      + '这张是双色柱 + 折线，看两个维度的量与走向。'
      + '和「带 P 值的线柱组合图」也不同，那张带组间检验标注。</p>'
    + '<p><b>什么时候别用</b>：类目超过 30 个时，柱宽会细到看不清分界，'
      + '折线也会挤成锯齿，改用折线图；两列数值量级差 10 倍以上时，'
      + '柱子会被压扁，应该拆成两张图或改用双轴卡。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, num2) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:120px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (num2 ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, 6);
    const nRow = Math.min(rows.length - 1, 12);
    let h = '<div style="max-height:230px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr>'
      + '<tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + head.slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cell(v, false, typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '预览前 ' + nRow + ' 行 × ' + nCol + ' 列。</div>';
  }
  function renderGrid() {
    const el = view.querySelector('#lb-grid');
    const dims = view.querySelector('#lb-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = LBAR.parseRows(S.t1);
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
      ui.setPlot(LBAR.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    const ax = LBAR.axisOf(d, S.style);
    const f = (v) => LBAR.fmt(v);
    const chips = ['<span class="chip ok">柱 <b>' + d.n + '</b></span>'];
    if (d.skipped) chips.push('<span class="chip">跳过 ' + d.skipped + ' 行</span>');
    chips.push('<span class="chip">' + TK.esc(d.labels[0]) + ' ' + f(Math.min.apply(null, d.b)) + '~'
      + f(Math.max.apply(null, d.b)) + '</span>');
    chips.push('<span class="chip">' + TK.esc(d.labels[1]) + ' ' + f(Math.min.apply(null, d.c)) + '~'
      + f(Math.max.apply(null, d.c)) + '</span>');
    ui.setChips(chips.join(''));
    ui.setStatus(d.n + ' 根柱' + (d.skipped ? '（跳过 ' + d.skipped + ' 行）' : '')
      + '；Y 轴 ' + f(ax.min) + '–' + f(ax.max) + '（步长 ' + f(ax.step) + '）'
      + '；柱顶 = ' + (S.style.barTotal === 'c' ? d.labels[1] : (S.style.barTotal === 'b'
        ? d.labels[0] : d.labels[0] + '+' + d.labels[1]))
      + '，折线走 ' + (S.style.lineFrom === 'c' ? d.labels[1] : (S.style.lineFrom === 'b'
        ? d.labels[0] : '柱顶')) + '。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#lb-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#lb-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/lbar/demo_data.json')).json();
      setT1(d.rows, '示例数据（20 个变量 × 3 列）');
      view.querySelector('#lb-msg').innerHTML = '示例数据：20 个变量 A~T，B 列 1~40、C 列 6.98~47.66。'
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
  view.querySelector('#lb-pick').addEventListener('click', () => view.querySelector('#lb-drop').click());
  view.querySelector('#lb-demo').addEventListener('click', loadDemo);
  view.querySelector('#lb-run').addEventListener('click', run);
  view.querySelector('#lb-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(LBAR.toCsv(S.data, S.style), 'lbar_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#lb-recolor').addEventListener('click', () => {
    S.style.bar1 = LBAR.PALETTE[0];
    S.style.bar2 = LBAR.PALETTE[1];
    S.style.lineColor = LBAR.PALETTE[2];
    S.style.dotColor = LBAR.PALETTE[3];
    syncDom();
    if (S.data) paint();
    Tools.toast('配色已恢复');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#lb-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#lb-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.lbar.style', JSON.stringify(S.style));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null && v !== '') el.value = v;
      else if (v == null) el.value = '';
    });
    view.querySelectorAll('[data-for]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.for);
      el.textContent = v == null ? '' : v;
    });
  }

  Tools.dropzone(view.querySelector('#lb-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, () => paint());
  ui.onExport(() => 'lbar_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.lbar.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
