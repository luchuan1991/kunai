/* 力圈页面（数据作图 → 基础分析 → 条形）
 *
 * 一条横线装一列：负值向左接、正值向右接，条两端写负/正合计（MinMax）。
 * 与「双向分组柱状图」的区别：那张是一类别一条、按符号分左右；这张是一列一条、行内堆叠。
 */
Pages.tool_lqc = function (view, it) {
  const S = { t1: null, data: null, label: '', demo: 'table', style: Object.assign({}, LQC.DEFAULT_STYLE) };

  const ui = TK.shell(view, {
    title: it.name || '力圈',
    sub: '一列一条横线：负值从 0 向左接、正值向右接，两端写该列的负合计 / 正合计',
  });

  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="lq-name" class="tk-input" readonly placeholder="请输入内容"'
    + ' style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0">'
    + '<button class="btn sm primary" id="lq-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="lq-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="lq-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第 1 列类别名，第 2 列起每列一条横条；'
    + '负数写在格子里就行（-9 就是往左 9）。</span></div>'
    + '<div class="tk-hint" id="lq-dims" style="margin:6px 0 4px">未载入</div>'
    + '<div id="lq-grid"></div>'
    + '<div class="tk-hint" id="lq-msg">空白的格子按 0 处理（不占段位）；0 也不画。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="lq-run">上传</button>'
    + '<button class="btn sm" id="lq-csv">导出数据表</button></div>');

  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('条与堆叠',
      TK.field({ key: 'style.barH', label: '条高', type: 'range', min: 8, max: 60, step: 1 }, S.style.barH)
      + TK.field({ key: 'style.rowGap', label: '条间留白', type: 'range', min: 6, max: 90, step: 2 }, S.style.rowGap)
      + TK.field({
        key: 'style.sortBy', label: '段顺序', type: 'select',
        options: [{ v: 'row', t: '按原行序' }, { v: 'value', t: '按值从小到大' }],
      }, S.style.sortBy)
      + TK.field({ key: 'style.shade', label: '相邻段明暗差', type: 'range', min: 0, max: 0.45, step: 0.02,
        tip: '同为正（或同为负）的段靠明暗区分；调到 0 就是整段纯色。' }, S.style.shade)
      + TK.field({ key: 'style.whiteEdge', label: '段间白边', type: 'range', min: 0, max: 3, step: 0.2 }, S.style.whiteEdge))
    + sec('段标签',
      TK.field({ key: 'style.showSegLabel', label: '段下写「类别(值)」', type: 'switch' }, S.style.showSegLabel)
      + TK.field({ key: 'style.segLabelSize', label: '段标签字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.segLabelSize)
      + TK.field({ key: 'style.segLabelAngle', label: '段标签角度', type: 'range', min: 0, max: 90, step: 15 })
      + TK.field({ key: 'style.labelMinW', label: '窄于此宽度不写标签（px）', type: 'range', min: 0, max: 40, step: 1,
        tip: '段挨得太密时标签会互相压住，设成 14–20 只给宽段写字；0＝全写（跟平台一致）。' }, S.style.labelMinW))
    + sec('两端合计与行名',
      TK.field({ key: 'style.showMinMax', label: '两端写 MinMax', type: 'switch' }, S.style.showMinMax)
      + TK.field({ key: 'style.minMaxText', label: '端点前缀', type: 'text', ph: 'MinMax' }, S.style.minMaxText)
      + TK.field({ key: 'style.minMaxSize', label: '端点字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.minMaxSize)
      + TK.field({ key: 'style.showRowLabel', label: '条左侧写列名', type: 'switch' }, S.style.showRowLabel)
      + TK.field({ key: 'style.rowLabelSize', label: '列名字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.rowLabelSize))
    + sec('坐标轴与文字',
      TK.field({ key: 'style.showAxis', label: '显示底部刻度', type: 'switch' }, S.style.showAxis)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.showGrid', label: '竖向网格', type: 'switch' }, S.style.showGrid)
      + TK.field({ key: 'style.xTitle', label: '横轴标题', type: 'text', ph: '如 log2FC / NES' }, S.style.xTitle)
      + TK.field({ key: 'style.axisColor', label: '轴与文字颜色', type: 'color' }, S.style.axisColor))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(LQC.PALETTES).map((k) => ({ v: k, t: LQC.PALETTES[k].name })),
      }, S.style.palette)
      + TK.field({ key: 'style.negColor', label: '负值颜色', type: 'color',
        tip: '留空（点右侧小方块再点取消）＝跟随配色方案。' }, S.style.negColor || (LQC.PALETTES[S.style.palette] || LQC.PALETTES.original).neg)
      + TK.field({ key: 'style.posColor', label: '正值颜色', type: 'color' }, S.style.posColor || (LQC.PALETTES[S.style.palette] || LQC.PALETTES.original).pos))
    + sec('标题与尺寸',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 200 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="lq-preset">参数复原</button>'
    + '<button class="btn sm primary" id="lq-save">参数保存</button></div>');

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图回答的是「一列里正负各占多少」</b>：每个数值列画成一条横线，'
      + '该列所有类别按行序往两边接——负值从 0 基线往左、正值往右，'
      + '条左端写该列负合计、右端写正合计（MinMax）。</p>'
    + '<p><b>什么时候用它，而不是堆叠柱</b>：指标本身有正负（log2FC、NES、差值、增减量），'
      + '直接求合计会被正负抵消，看不出「谁在涨、谁在跌」。'
      + '拉成一条双向线，正负两侧各自的规模和成员一目了然。</p>'
    + '<p><b>段长＝该类的绝对值</b>，方向＝符号；段下标的 <code>C(-9)</code> 就是「类别 C，值 -9」。'
      + '同侧段的明暗只是为了让相邻两块分得开，不代表大小。</p>'
    + '<p><b>读图注意</b>：端点合计是<b>该列所有格子的负/正之和</b>，不是绝对值之和；'
      + '一条线里正负可以相互抵消（这正是要看两端的原因）。多条线共用同一条 0 基线，横向长度可直接比。</p>'
    + '</div>');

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
    const nCol = Math.min((rows[0] || []).length, 8);
    const nRow = Math.min(rows.length - 1, 8);
    let h = '<div style="max-height:180px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v == null ? '' : v, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 8 行。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#lq-grid');
    const dims = view.querySelector('#lq-dims');
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    if (el) el.innerHTML = gridOf(S.t1);
  }

  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = LQC.parse(S.t1);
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
      ui.setPlot(LQC.render(S.data, S.style));
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    ui.setChips('<span class="chip ok">条 <b>' + d.nSeries + '</b></span>'
      + '<span class="chip">类别 <b>' + d.nNames + '</b></span>'
      + d.series.map((s) => '<span class="chip">' + TK.esc(s.name) + ' <b>' + Math.round(s.negSum) + ' / +'
        + Math.round(s.posSum) + '</b></span>').join('')
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nSeries + ' 条 × ' + d.nNames + ' 个类别；'
      + d.series.map((s) => s.name + ' 负合计 ' + Math.round(s.negSum) + '、正合计 ' + Math.round(s.posSum)
        + '（负 ' + s.nNeg + ' 段 / 正 ' + s.nPos + ' 段）').join('；')
      + '。横轴 ' + Math.round(d.xMin) + ' → ' + Math.round(d.xMax) + '，用时 ' + ms + ' ms。');
  }

  function setTable(rows, label) {
    S.t1 = rows; S.label = label;
    const nameEl = view.querySelector('#lq-name');
    if (nameEl) nameEl.value = label;
    const msg = view.querySelector('#lq-msg');
    if (msg) {
      msg.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
        + Math.max(0, (rows[0] || []).length) + ' 列。空白的格子按 0 处理（不占段位）；0 也不画。';
    }
    renderGrid();
    run();
  }

  async function loadDemo(which) {
    try {
      const d = await (await fetch('/static/tools/lqc/demo_data.json')).json();
      S.demo = which || S.demo;
      const rows = d[S.demo] || d.table;
      const LABEL = {
        table: '示例数据（A–G × value1/value2，平台截图里的数据表）',
        capture: '示例数据（平台出图那份：F 的 value2 取 -5）',
        nes: '示例数据（12 条通路 × 2 组 NES）',
      };
      const NOTE = {
        table: '截图里的表格：E 的 value1 是 <b>-0.5</b>，负合计 -19、正合计 18（与平台左端 MinMax: -19、右端 18 对得上）。',
        capture: '平台那张图里第二条横条的 F 是蓝色 <b>F(-5)</b>、右端 <b>41</b>，可表里 F 的 value2 写的是 5；'
          + '这一份按出图那份来（41 + 5 = 46），用来对齐截图。',
        nes: '换成「富集 NES」那套：Control / Treatment 两组，'
          + '同一通路在两组里换边（如 Oxidative phosphorylation 从 +1.72 变 +1.31、TGF-beta 从 -1.12 变 -1.68）一眼能看出来。',
      };
      setTable(rows, LABEL[S.demo] || LABEL.table);
      const msg = view.querySelector('#lq-msg');
      if (msg) msg.innerHTML = NOTE[S.demo] || NOTE.table;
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

  view.querySelector('#lq-pick').addEventListener('click', () => view.querySelector('#lq-drop').click());
  const DEMOS = ['table', 'capture', 'nes'];
  view.querySelector('#lq-demo').addEventListener('click', () => {
    loadDemo(DEMOS[(DEMOS.indexOf(S.demo) + 1) % DEMOS.length]);
  });
  view.querySelector('#lq-run').addEventListener('click', run);
  view.querySelector('#lq-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(LQC.toCsv(S.data), 'force_circle_' + Tools.stamp() + '.csv');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#lq-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#lq-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.force_circle.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#lq-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => { paint(); });
  ui.onExport(() => 'force_circle_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.force_circle.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo('table');
  })();
};
