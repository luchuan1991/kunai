/* 方块热图页面（数据作图 → 基础分析 / 热图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图卡片分五组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 */
Pages.tool_sqheat = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, SQH.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '方块热图',
    sub: '每个格子中央一个方块：边长看数值大小、颜色看数值高低，一张图两个通道',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第一列行名，其余每列一列；'
    + '行数 × 列数就是格子数，行列顺序来自数据本身。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">第一行落在最下面（与原图一致）。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ds-run">上传</button>'
    + '<button class="btn sm" id="ds-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置（五组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({ key: 'style.axisSize', label: '轴标签字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.tickSize', label: '色标字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.tickSize))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '图标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 24, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('图形设置',
      TK.field({
        key: 'style.minSize', label: '最小方块占比', type: 'range', min: 0.05, max: 0.6, step: 0.01,
        tip: '最小值对应的方块边长 / 格子短边。原图约 0.28。',
      }, S.style.minSize)
      + TK.field({
        key: 'style.maxSize', label: '最大方块占比', type: 'range', min: 0.3, max: 1.1, step: 0.01,
        tip: '最大值对应的方块边长 / 格子短边。原图约 0.71。',
      }, S.style.maxSize)
      + TK.field({ key: 'style.showGrid', label: '显示格子边框', type: 'switch' }, S.style.showGrid)
      + TK.field({ key: 'style.cellBorder', label: '边框颜色', type: 'color' }, S.style.cellBorder)
      + TK.field({
        key: 'style.axisNames', label: '轴用真实名称', type: 'switch',
        tip: '关掉用序号 0..n-1（原图如此）；打开则用列名与行名。',
      }, S.style.axisNames)
      + TK.field({ key: 'style.legend', label: '显示色标', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.cbTicks', label: '色标刻度数', type: 'range', min: 2, max: 9, step: 1 }, S.style.cbTicks))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        tip: '原图是 红-橙-米-淡蓝-靛，从方块中心逐格采样。',
        options: Object.keys(SQH.PALETTE_NAMES).map((k) => ({ v: k, t: SQH.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + TK.field({ key: 'style.reverse', label: '反转色标', type: 'switch' }, S.style.reverse)
      + TK.field({
        key: 'style.vmin', label: '色标下限', type: 'number', num: true, step: 1,
        tip: '留空 = 用数据最小值。多张图对比时手填固定（填 0 就真的是 0）。',
      }, S.style.vmin)
      + TK.field({ key: 'style.vmax', label: '色标上限', type: 'number', num: true, step: 1 }, S.style.vmax))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 460 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 340 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：每个格子中央一个方块，<b>边长</b>和<b>颜色</b>都编码同一个数值。'
      + '两个通道叠在一起，好处是极值一眼跳出来（又大又红），'
      + '代价是<b>冗余</b>——它们没有提供额外信息，只放大了对比。</p>'
    + '<p><b>数据格式</b>：第一列行名，其余每列一列。行名为空、或整行无数值的行跳过。</p>'
    + '<p><b>尺寸怎么映射</b>：边长按数值<b>线性</b>映射到「最小占比~最大占比」× 格子短边，'
      + '所以最大块的<b>面积</b>是最小块的约 6 倍（0.71²/0.28²），不是 2.5 倍——'
      + '读方块大小时记住这是边长比，不是面积比。</p>'
    + '<p><b>读图边界</b>：① 两个通道冗余，别把"又大又红"当成两票证据；'
      + '② 行顺序来自数据本身（第一行在最下面），不做聚类，相邻不代表相似；'
      + '③ 格子边框只是排版，不代表分组；'
      + '④ 比较不同图时先确认色标范围是否一致，否则颜色不可比。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:100px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min(rows[0].length, 9);
    const nRow = Math.min(rows.length - 1, 14);
    let h = '<div style="max-height:220px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 14 行 × ' + nCol + ' 列。</div>';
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
      S.data = SQH.parse(S.t1);
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function fmt(v) { return Math.abs(v - Math.round(v)) < 1e-9 ? String(Math.round(v)) : v.toFixed(1); }

  function paint() {
    if (!S.data) return;
    const t0 = Date.now();
    try {
      ui.setPlot(SQH.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    ui.setChips('<span class="chip ok">格子 <b>' + d.nRow + '×' + d.nCol + '</b></span>'
      + '<span class="chip">范围 <b>' + fmt(d.vminUsed) + '~' + fmt(d.vmaxUsed) + '</b></span>'
      + '<span class="chip">方块 <b>' + (S.style.minSize * 100).toFixed(0) + '~' + (S.style.maxSize * 100).toFixed(0) + '%</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nRow + ' 行 × ' + d.nCol + ' 列，共 ' + (d.nRow * d.nCol) + ' 个格子；'
      + '方块边长 ' + d.sideMin.toFixed(1) + '~' + d.sideMax.toFixed(1) + ' px，色标 ' + fmt(d.vminUsed) + '~' + fmt(d.vmaxUsed)
      + '，用时 ' + ms + ' ms。' + (d.skipped ? '跳过 ' + d.skipped + ' 行。' : ''));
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
      const d = await (await fetch('/static/tools/sqheat/demo_data.json')).json();
      setT1(d.rows, '示例数据（10 行 × 10 列）');
      view.querySelector('#ds-msg').innerHTML = '示例数据：10 行（A~J）× 10 列（2010~2019）。'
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
    Tools.download(SQH.toCsv(S.data), 'square_heatmap_' + Tools.stamp() + '.csv');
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
      localStorage.setItem('kunai.sqheat.style', JSON.stringify(S.style));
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

  ui.onExport(() => 'square_heatmap_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.sqheat.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
