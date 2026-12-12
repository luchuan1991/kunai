/* 双向分组柱状图页面（科研作图 → 基础分析 / 条形）
 *
 * 单表：第 1 列贡献者（物种），其余每列一条通路；值正负都可，正右负左、零线居中。
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，
 * 图形设置分四组：文本样式 / 标题设置 / 图形设置 / 图形颜色。
 */
Pages.tool_divgroup = function (view, it) {
  const S = {
    t1: null, data: null, label: '',
    style: Object.assign({}, DVG.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '双向分组柱状图',
    sub: '正负双向堆叠：正值往右、负值往左，零线居中，左右共用一个尺',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="dv-name" class="tk-input" readonly placeholder="请输入内容"'
    + ' style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0">'
    + '<button class="btn sm primary" id="dv-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="dv-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="dv-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第 1 列贡献者（物种 / 分组），'
    + '其余每列一条通路或指标；值可正可负。</span></div>'
    + '<div class="tk-hint" id="dv-dims" style="margin:6px 0 4px">未载入</div>'
    + '<div id="dv-grid"></div>'
    + '<div class="tk-hint" id="dv-msg">0 不占段；整行全 0 的行跳过并报数。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="dv-run">上传</button>'
    + '<button class="btn sm" id="dv-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置（四组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({ key: 'style.labelSize', label: '条名字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.valueSize', label: '段内字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.valueSize)
      + TK.field({ key: 'style.xTitle', label: '轴标题', type: 'text', ph: '留空则不画' }, S.style.xTitle))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 9, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('图形设置',
      TK.field({ key: 'style.barHeight', label: '条高', type: 'range', min: 0.2, max: 0.95, step: 0.02 }, S.style.barHeight)
      + TK.field({ key: 'style.whiteEdge', label: '段间分隔线宽', type: 'range', min: 0, max: 3, step: 0.1 }, S.style.whiteEdge)
      + TK.field({
        key: 'style.segOrder', label: '段顺序', type: 'select',
        options: [{ v: 'abs-desc', t: '合计绝对值降序（粗的贴零线）' }, { v: 'abs-asc', t: '合计绝对值升序' }, { v: 'data', t: '按行顺序' }],
      }, S.style.segOrder)
      + TK.field({
        key: 'style.rowOrder', label: '条顺序', type: 'select',
        options: [{ v: 'data', t: '按列顺序' }, { v: 'pos-desc', t: '正值合计降序' }, { v: 'neg-desc', t: '负值合计降序' }],
      }, S.style.rowOrder)
      + TK.field({ key: 'style.xMax', label: '单侧最大值', type: 'number', num: true, step: 10, min: 0,
        tip: '留空＝按最长的条自动取整档（示例 99 → 120）。' }, S.style.xMax)
      + TK.field({ key: 'style.xTicks', label: '单侧格数', type: 'range', min: 2, max: 10, step: 1 }, S.style.xTicks)
      + TK.field({ key: 'style.showValue', label: '段内写数值', type: 'switch' }, S.style.showValue)
      + TK.field({ key: 'style.thinCut', label: '写字最小段宽', type: 'range', min: 10, max: 60, step: 1 }, S.style.thinCut)
      + TK.field({ key: 'style.showGrid', label: '竖向网格', type: 'switch' }, S.style.showGrid)
      + TK.field({ key: 'style.axisColor', label: '轴与文字颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 14, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 460 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(DVG.PALETTE_NAMES).map((k) => ({ v: k, t: DVG.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="dv-colors" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 10px"><button class="btn sm" id="dv-random">随机变色</button></div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="dv-preset">参数复原</button>'
    + '<button class="btn sm primary" id="dv-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>读法</b>：每行一条通路，横向看它由哪些物种贡献。正值往右堆、负值往左堆（取绝对值），'
      + '零线居中，<b>左右共用一个尺</b>，所以右侧 99 和左侧 −97 的长度可以直接比。</p>'
    + '<p><b>数据怎么给</b>：第 1 列贡献者（物种 / 分组），其余每列一条通路或指标；格子里可正可负，0 不占段。</p>'
    + '<p><b>段顺序</b>默认按该行在全表的合计绝对值降序 —— 贡献最大的贴零线，细枝末节排到最外，方便看主要来源。</p>'
    + '<p><b>注意</b>：这不是「同一根柱左右两侧都有」的发散图，而是<b>每条通路整体落在正侧或负侧</b>；'
      + '如果某条通路同时有正负贡献，两侧会同时长出段来，这时要读的是两侧谁更厚。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => String.fromCharCode(65 + i);
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:96px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 8);
    const nRow = Math.min(rows.length - 1, 10);
    let h = '<div style="max-height:180px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v == null ? '' : v, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 10 行。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#dv-grid');
    const dims = view.querySelector('#dv-dims');
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    if (el) el.innerHTML = gridOf(S.t1);
  }

  function renderColorRows() {
    const box = view.querySelector('#dv-colors');
    if (!box) return;
    if (!S.data) { box.innerHTML = '<div class="tk-hint">载入数据后，这里按贡献者逐个给取色器。</div>'; return; }
    const pal = DVG.PALETTES[S.style.palette] || DVG.PALETTES.original;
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

  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = DVG.parse(S.t1);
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
      ui.setPlot(DVG.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    ui.setChips('<span class="chip ok">条 <b>' + d.nBars + '</b></span>'
      + '<span class="chip">贡献者 <b>' + d.nSegs + '</b></span>'
      + '<span class="chip">正侧最大 <b>' + Math.round(d.maxPos) + '</b></span>'
      + '<span class="chip">负侧最大 <b>' + Math.round(d.maxNeg) + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    const p = d.bars.filter((b) => b.posSum > 0).length;
    ui.setStatus(d.nBars + ' 条通路 × ' + d.nSegs + ' 个贡献者；正侧 ' + p + ' 条（最大 '
      + Math.round(d.maxPos) + '）、负侧 ' + (d.nBars - p) + ' 条（最大 ' + Math.round(d.maxNeg)
      + '），单侧尺取到 ' + d.geo.xMax + '。段按合计绝对值降序，粗的贴零线。用时 ' + ms + ' ms。');
  }

  function setTable(rows, label) {
    S.t1 = rows; S.label = label;
    const nameEl = view.querySelector('#dv-name');
    if (nameEl) nameEl.value = label;
    const msg = view.querySelector('#dv-msg');
    if (msg) {
      msg.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
        + Math.max(0, (rows[0] || []).length) + ' 列。';
    }
    renderGrid();
    run();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/divgroup/demo_data.json')).json();
      setTable(d.rows, '示例数据（9 个物种 × 8 条通路）');
      const msg = view.querySelector('#dv-msg');
      if (msg) msg.innerHTML = '示例与卡片同源：9 个物种 × 8 条通路，正值 99（CITRULBIO-PWY）、'
        + '负值 −97（NAD-BIOSYNTHESIS-II）；整行全 0 的那条已跳过。';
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

  view.querySelector('#dv-pick').addEventListener('click', () => view.querySelector('#dv-drop').click());
  view.querySelector('#dv-demo').addEventListener('click', loadDemo);
  view.querySelector('#dv-run').addEventListener('click', run);
  view.querySelector('#dv-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(DVG.toCsv(S.data), 'diverging_group_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#dv-random').addEventListener('click', () => {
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
  view.querySelector('#dv-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#dv-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.diverging_group.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#dv-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, () => { paint(); if (S.data) renderColorRows(); });
  ui.onExport(() => 'diverging_group_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.diverging_group.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
