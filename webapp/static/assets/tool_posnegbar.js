/* 正负误差条形图页面
 *
 * 版式对齐平台卡片：四页签「参数选择 / 上传数据 / 图形设置 / 说明」。
 */
Pages.tool_posnegbar = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, PNB.DEFAULT_STYLE) };
  const ui = TK.shell(view, {
    title: it.name || '正负误差条形图',
    sub: '一列一个分面、一行一个分组；均值往右画绿条、往左画粉条，条上叠 ±误差',
  });

  ui.pane('参数选择',
    '<div class="tk-doc" style="margin-bottom:10px">误差棒口径，改完立刻重画。</div>'
    + '<div class="tk-field"><label for="f_err">误差棒计算</label>'
    + '<select id="f_err" class="tk-input" data-bind="style.errType">'
    + '<option value="sd">标准差</option><option value="se">标准误差</option></select></div>'
    + '<div class="tk-hint" style="margin-top:6px;line-height:1.6">'
    + 'sd = √(Σ(x−x̄)²/(n−1))，说个体之间差多少；<br>se = sd/√n，说均值估得准不准。'
    + '同格只有 1 个观测时两者都是 0，不画误差棒。</div>'
    + '<div class="tk-row" style="margin-top:12px"><button class="btn sm primary" id="ds-run0">重新出图</button></div>');

  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列分组，其余每列一个分面；'
    + '同一分组在同一列里多行 = 重复观测，自动聚合成 均值 ± sd/se。</span></div>'
    + '<div class="tk-hint" id="ds-dims" style="margin:8px 0 4px"></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">分组空着或数值不是数字的行会跳过。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ds-run">上传</button>'
    + '<button class="btn sm" id="ds-csv">导出聚合表</button></div>');

  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.rowBandRatio', label: '行底带高度', type: 'range', min: 0.2, max: 1, step: 0.02 }, S.style.rowBandRatio)
      + TK.field({ key: 'style.barRatio', label: '条高占行距', type: 'range', min: 0.1, max: 1, step: 0.02 }, S.style.barRatio)
      + TK.field({ key: 'style.rowBand', label: '行底带颜色', type: 'color' }, S.style.rowBand)
      + TK.field({ key: 'style.errWidth', label: '误差棒线宽', type: 'range', min: 0, max: 4, step: 0.1,
        tip: '0 = 不画误差棒。' }, S.style.errWidth)
      + TK.field({ key: 'style.capPx', label: '误差棒帽长', type: 'range', min: 0, max: 8, step: 0.5 }, S.style.capPx)
      + TK.field({ key: 'style.facetGap', label: '分面间距', type: 'range', min: 0, max: 30, step: 1 }, S.style.facetGap))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '总标题', type: 'text', ph: '留空则不画' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize2', label: '总标题字号', type: 'range', min: 10, max: 28, step: 0.5 }, S.style.titleSize2)
      + TK.field({ key: 'style.titleSize', label: '分面标题字号', type: 'range', min: 6, max: 20, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleBold', label: '分面标题加粗', type: 'switch' }, S.style.titleBold))
    + sec('坐标轴设置',
      TK.field({ key: 'style.rowLabelSize', label: '行名字号', type: 'range', min: 4, max: 16, step: 0.5 }, S.style.rowLabelSize)
      + TK.field({ key: 'style.rowLabelRotate', label: '行名旋转（度）', type: 'range', min: -90, max: 0, step: 5 }, S.style.rowLabelRotate)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 4, max: 16, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.tickStep', label: '刻度步长', type: 'number', num: true, step: 0.1, min: 0,
        tip: '留空 = 每个分面各自按数据定（原图 0/1/2）。' }, S.style.tickStep)
      + TK.field({ key: 'style.gridColor', label: '竖网格颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.centerColor', label: '中线颜色', type: 'color' }, S.style.centerColor))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(PNB.PALETTE_NAMES).map((k) => ({ v: k, t: PNB.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="gc-series" style="margin:6px 0 2px"></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 260 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：把「一个分组 × 一个样本」压成一根小条。'
      + '一列是一个分面（本图 6 个样本），一行是一个分组（A1…A10）；'
      + '条从 0 往右是上调（绿）、往左是下调（粉），条上那道黑线是 ±误差。</p>'
    + '<p><b>为什么按正负分色</b>：表达量数据看的是"比对照高还是低"，正负一号之差意义完全不同，'
      + '所以用颜色把方向单独拎出来，长度只表示幅度。刻度写绝对值，左右对称，读起来是「偏了多少」。</p>'
    + '<p><b>误差棒口径</b>：同一分组在同一分面里有多行时按重复观测聚合 —— '
      + 'sd 说个体离散，se = sd/√n 说均值精度。只有 1 个观测时两者都是 0，不画误差棒。</p>'
    + '<p><b>读图边界</b>：① 绿条不一定是"好"，粉条不一定是"差"，方向只代表符号；'
      + '② 各分面量程独立，<b>不能横向量长度比大小</b>，要比请看刻度；'
      + '③ 误差棒是 ±1 个 sd/se，不是显著性检验，条不重叠也不等于显著。</p>'
    + '</div>');

  const letter = (i) => String.fromCharCode(65 + i);
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:100px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';
  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 8);
    const nRow = Math.min(rows.length - 1, 10);
    let h = '<div style="max-height:190px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 0; i <= nRow; i++) {
      if (!rows[i]) break;
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v) => cellTd(v, typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 8 列 / 11 行。</div>';
  }
  function renderGrid() {
    const el = view.querySelector('#ds-grid');
    const dims = view.querySelector('#ds-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  function renderColorRows() {
    const box = view.querySelector('#gc-series');
    if (!box) return;
    const pal = PNB.PALETTES[S.style.palette] || PNB.PALETTES.updown;
    const cur = (Array.isArray(S.style.colors) && S.style.colors) || pal.colors;
    const names = ['正（上调）', '负（下调）'];
    box.innerHTML = names.map((n, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:3px 0">'
      + '<label style="margin:0;font-size:12px">' + n + '：</label>'
      + '<input type="color" data-i="' + i + '" value="' + (cur[i] || pal.colors[i]) + '" '
      + 'style="width:56px;height:24px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff">'
      + '</div>').join('');
    box.querySelectorAll('input[type=color]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[+el.dataset.i] = el.value;
        paint();
      });
    });
  }

  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = PNB.parse(S.t1);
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
      ui.setPlot(PNB.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const nObs = d.cells.reduce((a, c) => a + c.n, 0);
    const up = d.cells.filter((c) => c.mean >= 0).length;
    ui.setChips('<span class="chip ok">分面 <b>' + d.facets.length + '</b></span>'
      + '<span class="chip">分组 <b>' + d.groups.length + '</b></span>'
      + '<span class="chip">格子 <b>' + d.cells.length + '</b></span>'
      + '<span class="chip">上调 <b>' + up + '</b> / 下调 <b>' + (d.cells.length - up) + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.facets.length + ' 个分面 × ' + d.groups.length + ' 个分组，共 ' + nObs
      + ' 条观测；误差棒用' + (S.style.errType === 'se' ? '标准误差 se' : '标准差 sd') + '。'
      + '上调 ' + up + ' 格、下调 ' + (d.cells.length - up) + ' 格。'
      + (d.skipped ? ' 跳过 ' + d.skipped + ' 行。' : '') + ' 用时 ' + ms + ' ms。');
  }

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
      const d = await (await fetch('/static/tools/posnegbar/demo_data.json')).json();
      setT1(d.rows, '示例数据（10 组 × 6 个样本）');
      view.querySelector('#ds-msg').innerHTML = '示例即你这份表：groups=A1…A10，6 列各一个分面，'
        + '同组同列 10 个重复观测 → 均值 ± sd。';
      run();
    } catch (e) { Tools.toast('示例数据取不到：' + e.message, true); }
  }
  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      setT1(rows, file.name);
      run();
    } catch (e) { console.error(e); Tools.toast('读取失败：' + e.message, true); }
  }

  view.querySelector('#ds-pick').addEventListener('click', () => view.querySelector('#dsd-drop').click());
  view.querySelector('#ds-demo').addEventListener('click', loadDemo);
  view.querySelector('#ds-run').addEventListener('click', run);
  const r0 = view.querySelector('#ds-run0');
  if (r0) r0.addEventListener('click', run);
  view.querySelector('#ds-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(PNB.toCsv(S.data), 'pos_neg_err_' + Tools.stamp() + '.csv');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ds-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom(); renderColorRows(); if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ds-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.pos_neg_err.style', JSON.stringify(S.style));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
    });
  }

  Tools.dropzone(view.querySelector('#dsd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, () => { paint(); renderColorRows(); });
  ui.onExport(() => 'pos_neg_err_' + Tools.stamp());

  (async function init() {
    renderGrid(); renderColorRows();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.pos_neg_err.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* 跳过 */ }
    await loadDemo();
  })();
};
