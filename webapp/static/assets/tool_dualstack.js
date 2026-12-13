/* 双形态堆积柱状图页面（数据作图 → 基础分析 / 柱状）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，
 * 图形设置按截图分七组：图表设置 / 标题设置 / 坐标轴设置 / 标签设置 / 图例设置 / 图形颜色 / 图形大小。
 */
Pages.tool_dualstack = function (view, it) {
  const S = {
    t1: null, data: null, label: '',
    style: Object.assign({}, DST.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '双形态堆积柱状图',
    sub: '上联计数堆积看总量，下联 100% 堆积看构成；两联同 x、同色，可逐柱对着读',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="dt-name" class="tk-input" readonly placeholder="请输入内容"'
    + ' style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0">'
    + '<button class="btn sm primary" id="dt-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="dt-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="dt-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第 1 列类别（样本 / 组），其余每列一个成分；'
    + '行列互换后的表（格式二）同样能画，x 轴就是第 1 列。</span></div>'
    + '<div class="tk-hint" id="dt-dims" style="margin:6px 0 4px">未载入</div>'
    + '<div id="dt-grid"></div>'
    + '<div class="tk-hint" id="dt-msg">值须 ≥ 0；空格当 0；整行全 0 的行跳过并报数。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="dt-run">上传</button>'
    + '<button class="btn sm" id="dt-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.barWidth', label: '柱宽', type: 'range', min: 0.2, max: 0.98, step: 0.02 }, S.style.barWidth)
      + TK.field({ key: 'style.whiteEdge', label: '段间分隔线宽', type: 'range', min: 0, max: 4, step: 0.2 }, S.style.whiteEdge)
      + TK.field({ key: 'style.panelGap', label: '两联间距', type: 'range', min: 10, max: 80, step: 2 }, S.style.panelGap)
      + TK.field({
        key: 'style.segOrder', label: '成分顺序', type: 'select',
        options: [{ v: 'share-desc', t: '占比之和降序（最大贴底）' }, { v: 'share-asc', t: '占比之和升序' }, { v: 'data', t: '按列顺序' }],
      }, S.style.segOrder)
      + TK.field({
        key: 'style.rowOrder', label: '柱顺序', type: 'select',
        options: [{ v: 'none', t: '按数据顺序' }, { v: 'total-asc', t: '合计由小到大' }, { v: 'total-desc', t: '合计由大到小' }],
      }, S.style.rowOrder))
    + sec('标题设置',
      TK.field({ key: 'style.showTitle', label: '显示标题', type: 'switch' }, S.style.showTitle)
      + TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 9, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('坐标轴设置',
      TK.field({ key: 'style.topTickStep', label: '上联刻度步长', type: 'number', num: true, step: 10, min: 0,
        tip: '留空＝自动按合计最大值取整档（示例 218 → 250、步长 50）。' }, S.style.topTickStep)
      + TK.field({ key: 'style.yTitleTop', label: '上联轴注', type: 'text', ph: '如 counts' }, S.style.yTitleTop)
      + TK.field({ key: 'style.yTitleBot', label: '下联轴注', type: 'text', ph: '如 percentage' }, S.style.yTitleBot)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.axisColor', label: '轴与文字颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.showGrid', label: '横向网格', type: 'switch' }, S.style.showGrid))
    + sec('标签设置',
      TK.field({ key: 'style.xLabelSize', label: 'X 标签字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.xLabelSize)
      + TK.field({ key: 'style.xLabelRotate', label: 'X 标签角度', type: 'range', min: 0, max: 90, step: 15 }, S.style.xLabelRotate)
      + TK.field({ key: 'style.showPctOnTop', label: '上联柱顶写合计', type: 'switch' }, S.style.showPctOnTop)
      + TK.field({ key: 'style.pctLabelSize', label: '合计字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.pctLabelSize))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.legendCols', label: '每行个数', type: 'range', min: 0, max: 10, step: 1,
        tip: '0＝按画布宽度自动折行，成分多时建议保持 0。' }, S.style.legendCols))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(DST.PALETTE_NAMES).map((k) => ({ v: k, t: DST.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="dt-colors" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 10px"><button class="btn sm" id="dt-random">随机变色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="dt-preset">参数复原</button>'
    + '<button class="btn sm primary" id="dt-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>两块各管一件事</b>：上联是常规计数堆积 —— 柱高＝该样本的<b>合计</b>，段＝各成分原始值，'
      + '用来比总量和绝对大小；下联是 100% 堆积 —— 每根柱都顶到 100%，段＝该成分在样本内的<b>占比</b>，'
      + '用来比构成和组间差异。两联共用同一个 x 与同一套颜色，可以逐柱对着看：'
      + '「上联很长、下联某色很窄」＝该样本总量大但这个成分占比低。</p>'
    + '<p><b>数据怎么给</b>：第 1 列类别（样本 / 组），其余每列一个成分（如 group1…group15）。'
      + '行列互换后的表（格式二）不用特殊处理，转置后 x 轴自然变成行名那一列。</p>'
    + '<p><b>排序</b>：成分默认按「各成分在全部类别里的占比之和」降序，<b>最大的贴底</b>，'
      + '与平台原图一致；也可切升序或按列顺序。柱可按合计升 / 降序重排。</p>'
    + '<p><b>读图边界</b>：① 上联的段长不能跨柱直接比高度（柱高不同），要看占比请用下联；'
      + '② 成分很多（&gt;15）时图例会占到两行以上，柱也会变窄，建议把样本数控制在 20 以内；'
      + '③ 占比的分母是该样本的合计，不是全表总量。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:72px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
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
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v == null ? '' : v, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 10 行。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#dt-grid');
    const dims = view.querySelector('#dt-dims');
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    if (el) el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 逐成分取色 ---------------- */
  function renderColorRows() {
    const box = view.querySelector('#dt-colors');
    if (!box) return;
    if (!S.data || !S.data.segs.length) {
      box.innerHTML = '<div class="tk-hint">载入数据后，这里按成分逐个给取色器。</div>';
      return;
    }
    const pal = DST.PALETTES[S.style.palette] || DST.PALETTES.original;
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
      S.data = DST.parse(S.t1);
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
      ui.setPlot(DST.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const biggest = d.cats.slice().sort((a, b) => b.total - a.total)[0];
    const topSeg = d.segs.slice().map((s, i) => ({ s, v: d.segTotals[i] })).sort((a, b) => b.v - a.v)[0];
    ui.setChips('<span class="chip ok">类别 <b>' + d.nCats + '</b></span>'
      + '<span class="chip">成分 <b>' + d.nSegs + '</b></span>'
      + '<span class="chip">总合计 <b>' + Math.round(d.grand) + '</b></span>'
      + '<span class="chip">最大合计 <b>' + Math.round(d.maxTotal) + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nCats + ' 个类别 × ' + d.nSegs + ' 个成分；总合计 ' + Math.round(d.grand)
      + '，合计最大的是 ' + biggest.name + '（' + Math.round(biggest.total) + '）；占比之和最高的是 '
      + topSeg.s + '（' + (topSeg.v / d.grand * 100).toFixed(1) + '%），所以它贴底。'
      + ' 上联刻度 0–' + d.geo.yTopMax + '，下联 0–100%。用时 ' + ms + ' ms。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    S.t1 = rows; S.label = label;
    const nameEl = view.querySelector('#dt-name');
    if (nameEl) nameEl.value = label;
    const msg = view.querySelector('#dt-msg');
    if (msg) {
      msg.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
        + Math.max(0, (rows[0] || []).length) + ' 列。';
    }
    renderGrid();
    run();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/dualstack/demo_data.json')).json();
      setTable(d.rows, '示例数据（20 样本 × 15 成分）');
      const msg = view.querySelector('#dt-msg');
      if (msg) msg.innerHTML = '示例与卡片同源：20 个样本 × group1–group15；'
        + '上联合计 0–218（刻度取到 250、步长 50），下联固定 0–100%。';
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
  view.querySelector('#dt-pick').addEventListener('click', () => view.querySelector('#dt-drop').click());
  view.querySelector('#dt-demo').addEventListener('click', loadDemo);
  view.querySelector('#dt-run').addEventListener('click', run);
  view.querySelector('#dt-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(DST.toCsv(S.data), 'dual_stack_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#dt-random').addEventListener('click', () => {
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
  view.querySelector('#dt-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#dt-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.dual_stack.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#dt-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => {
    paint();
    if (S.data) renderColorRows();
  });

  ui.onExport(() => 'dual_stack_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.dual_stack.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
