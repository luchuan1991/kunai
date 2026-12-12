/* 成比例面积图页面（科研作图 → 基础分析 / 面积图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图卡片分五组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 */
Pages.tool_proparea = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, PPA.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '成比例面积图',
    sub: '一行图形比大小：直径（或边长）跟着数值走，哪个大一眼就看得出来',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">平台原样两行也行：第一行 name / 各组名，'
    + '第二行 value / 各数值。也支持长表 name,value 一列一行。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">数值必须为非负；0 会退化成一个点，负值无法用面积表示、会被跳过。</div>'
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
      TK.field({ key: 'style.label', label: '显示名称标签', type: 'switch' }, S.style.label)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 7, max: 22, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.labelColor', label: '标签颜色', type: 'color' }, S.style.labelColor)
      + TK.field({
        key: 'style.labelMode', label: '标签内容', type: 'select',
        options: [{ v: 'name', t: '只写名称（原图）' }, { v: 'nameValue', t: '名称（数值）' }],
      }, S.style.labelMode)
      + TK.field({ key: 'style.labelGap', label: '标签与图形间距', type: 'range', min: 0, max: 40, step: 1 }, S.style.labelGap))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '图标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('图形设置',
      TK.field({
        key: 'style.shape', label: '图形形状', type: 'select',
        options: [{ v: 'circle', t: '圆形（原图）' }, { v: 'rect', t: '矩形（正方形）' }],
        tip: '平台的「圆形 / 矩形」开关就是这一项。矩形用同一条尺寸规则，边长 = 2 × 半径。',
      }, S.style.shape)
      + TK.field({
        key: 'style.scaleMode', label: '尺寸口径', type: 'select',
        options: [{ v: 'linear', t: '半径线性 ∝ 数值（原图）' }, { v: 'area', t: '面积正比 ∝ 数值（r ∝ √v）' }],
        tip: '原图是半径线性：数值差 2.5 倍，直径也差 2.5 倍、面积差 6.25 倍。'
          + '要「面积正比」就读图更保守，但小值几乎看不见。',
      }, S.style.scaleMode)
      + TK.field({ key: 'style.sizeScale', label: '整体缩放', type: 'range', min: 0.3, max: 1.6, step: 0.05 }, S.style.sizeScale)
      + TK.field({ key: 'style.maxRadius', label: '最大半径', type: 'range', min: 0, max: 200, step: 2,
        tip: '0 = 自动（取格宽 30% 与可用高度的一半里较小的那个）。' }, S.style.maxRadius)
      + TK.field({ key: 'style.minRadius', label: '最小半径', type: 'range', min: 0, max: 8, step: 0.2,
        tip: '小数值的兜底，避免 0 或接近 0 时彻底看不见。' }, S.style.minRadius)
      + TK.field({ key: 'style.rectCorner', label: '矩形圆角', type: 'range', min: 0, max: 20, step: 1 }, S.style.rectCorner)
      + TK.field({ key: 'style.outline', label: '图形描边', type: 'switch' }, S.style.outline)
      + TK.field({ key: 'style.outlineColor', label: '描边颜色', type: 'color' }, S.style.outlineColor)
      + TK.field({ key: 'style.outlineWidth', label: '描边宽度', type: 'range', min: 0.5, max: 6, step: 0.5 }, S.style.outlineWidth))
    + sec('图形颜色',
      TK.field({
        key: 'style.colorMode', label: '上色方式', type: 'select',
        options: [{ v: 'byItem', t: '每个图形一个颜色（原图）' }, { v: 'single', t: '统一一个颜色' }],
      }, S.style.colorMode)
      + TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(PPA.PALETTE_NAMES).map((k) => ({ v: k, t: PPA.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + TK.field({ key: 'style.singleColor', label: '统一色', type: 'color' }, S.style.singleColor))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 320 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 200 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：一行图形横排，图形尺寸按数值缩放，名称标在正上方。'
      + '没有坐标轴 —— 它不表示位置，只表示"谁比谁大、大多少"。</p>'
    + '<p><b>尺寸口径（重要）</b>：平台原图是<b>半径线性</b> —— 直径为 32 / 29 / 52 / 80 px '
      + '对应数值 10 / 9 / 16 / 25，r/v 稳定在 1.6 左右。'
      + '这意味着<b>面积是数值的平方关系</b>：数值差 2.5 倍，面积差 6.25 倍。'
      + '初学者凭"面积"估数值会系统性高估大值，读图时按半径（或边长）比才对。</p>'
    + '<p>需要严格的「面积正比」就把尺寸口径切到 <b>r ∝ √v</b>，'
      + '这时面积真正与数值成比例，但小值会缩到几乎看不见（4 相对于 25 只剩 40% 的半径）。</p>'
    + '<p><b>数据格式</b>：① 平台原样两行 —— 第一行 <code>name / 名称1 / 名称2 …</code>，'
      + '第二行 <code>value / 数值1 / 数值2 …</code>；② 长表 <code>name, value</code> 一列一行。'
      + '数值必须 ≥ 0，负值无法用面积表示，会被跳过并计数。</p>'
    + '<p><b>读图边界</b>：① 只能比大小，不能读具体数值，要读数值请标上数字或配一张条形图；'
      + '② 图形等距排列，<b>横向位置没有含义</b>，不要解读成时间或连续梯度；'
      + '③ 只有一个变量，做不出"两个变量之间的关系"，那是散点图的事。</p>'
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
      S.data = PPA.parse(S.t1);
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
      ui.setPlot(PPA.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const big = d.items.reduce((a, b) => (b.value > a.value ? b : a), d.items[0] || { name: '-', value: 0 });
    ui.setChips('<span class="chip ok">图形 <b>' + d.n + '</b></span>'
      + '<span class="chip">最大 <b>' + PPA.fmtNum(d.vmax) + '</b></span>'
      + '<span class="chip">最小 <b>' + PPA.fmtNum(d.vmin) + '</b></span>'
      + '<span class="chip">' + (d.scaleMode === 'area' ? '面积正比' : '半径线性') + '</span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b></span>' : ''));
    ui.setStatus(d.n + ' 个图形，最大 ' + big.name + '（' + PPA.fmtNum(big.value) + '）；'
      + (d.scaleMode === 'area'
        ? '当前按面积正比缩放，面积与数值成比例。'
        : '当前按半径线性缩放（原图口径），面积是数值的平方关系 —— 别用面积估数值。')
      + (d.skipped ? ' 跳过 ' + d.skipped + ' 个非数值/负值项。' : '')
      + ' 用时 ' + ms + ' ms。');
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
      const d = await (await fetch('/static/tools/proparea/demo_data.json')).json();
      setT1(d.rows, '示例数据（5 个基因）');
      view.querySelector('#ds-msg').innerHTML = '示例数据：geneA~geneE = 10 / 4 / 9 / 16 / 25。'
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
    Tools.download(PPA.toCsv(S.data), 'prop_area_' + Tools.stamp() + '.csv');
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
      localStorage.setItem('kunai.proparea.style', JSON.stringify(S.style));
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

  ui.onExport(() => 'prop_area_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.proparea.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
