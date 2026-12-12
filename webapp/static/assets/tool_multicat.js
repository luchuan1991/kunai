/* 多组分类柱状图页面（科研作图 → 基础分析 / 柱状）
 *
 * 右侧三页签「上传数据 / 图形设置 / 说明」；图形设置分六组：
 * 误差棒（单列放最上面）/ 图形颜色 / 图表设置 / 标题设置 / 坐标轴设置 / 图例与大小。
 */
Pages.tool_multicat = function (view, it) {
  const S = {
    t1: null, data: null, label: '',
    style: Object.assign({}, MCB.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '多组分类柱状图',
    sub: '同一个分类下的多行是重复样本：柱高＝均值，误差棒＋散点把重复的离散度摆出来',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="mc-name" class="tk-input" readonly placeholder="请输入内容"'
    + ' style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0">'
    + '<button class="btn sm primary" id="mc-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="mc-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="mc-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">宽表：第 1 列分类（同一分类可重复多行＝重复样本），'
    + '其余每列一个指标（P1、P2…）。</span></div>'
    + '<div class="tk-hint" id="mc-dims" style="margin:6px 0 4px">未载入</div>'
    + '<div id="mc-grid"></div>'
    + '<div class="tk-hint" id="mc-msg">同一分类里多行就是重复：柱高取均值，误差棒按这些重复算（n−1 的 SD）。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="mc-run">上传</button>'
    + '<button class="btn sm" id="mc-csv">导出统计表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    '<div style="margin:0 0 8px">'
    + TK.field({
      key: 'style.errMode', label: '误差棒', type: 'select',
      options: [{ v: 'sd', t: '标准差' }, { v: 'se', t: '标准误' }, { v: 'ci', t: '置信度（95%）' },
        { v: 'none', t: '不画' }],
    }, S.style.errMode)
    + TK.field({ key: 'style.showPoints', label: '显示重复散点', type: 'switch',
      tip: '把每个重复点按固定顺序抖开，导出结果每次一致（不是随机抖动）。' }, S.style.showPoints)
    + '</div>'
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(MCB.PALETTES).map((k) => ({ v: k, t: MCB.PALETTES[k].name })),
      }, S.style.palette)
      + '<div id="mc-colors" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 10px"><button class="btn sm" id="mc-random">随机变色</button></div>')
    + sec('图表设置',
      TK.field({ key: 'style.barRatio', label: '柱宽', type: 'range', min: 0.3, max: 1, step: 0.02,
        tip: '柱宽 / 单柱槽位，默认 0.78。' }, S.style.barRatio)
      + TK.field({ key: 'style.groupGap', label: '组间距', type: 'range', min: 0, max: 1.2, step: 0.02,
        tip: '分类之间的留白，默认 0.34 个柱位。' }, S.style.groupGap)
      + TK.field({ key: 'style.errLine', label: '误差棒线宽', type: 'range', min: 0.5, max: 3, step: 0.1 }, S.style.errLine)
      + TK.field({ key: 'style.capRatio', label: '端帽宽', type: 'range', min: 0, max: 1, step: 0.02 }, S.style.capRatio)
      + TK.field({ key: 'style.errColor', label: '误差棒 / 散点颜色', type: 'color' }, S.style.errColor)
      + TK.field({ key: 'style.pointR', label: '散点半径', type: 'range', min: 1, max: 5, step: 0.2 }, S.style.pointR)
      + TK.field({ key: 'style.pointJitter', label: '散点抖动幅度', type: 'range', min: 0.2, max: 1, step: 0.05 }, S.style.pointJitter)
      + TK.field({ key: 'style.showValue', label: '柱顶写均值', type: 'switch' }, S.style.showValue))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 9, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('坐标轴设置',
      TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text', ph: '如 relative abundance' }, S.style.yTitle)
      + TK.field({ key: 'style.xTitle', label: 'X 轴标题', type: 'text', ph: '如 cluster' }, S.style.xTitle)
      + TK.field({ key: 'style.yMax', label: 'Y 轴上限', type: 'number', num: true, step: 5, min: 0,
        tip: '留空＝按「均值 + 误差」的最高点自动取整档。' }, S.style.yMax)
      + TK.field({ key: 'style.yTicks', label: '纵轴格数', type: 'range', min: 2, max: 10, step: 1 }, S.style.yTicks)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.axisColor', label: '轴与文字颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.xLabelRotate', label: 'X 标签角度', type: 'range', min: 0, max: 60, step: 5 }, S.style.xLabelRotate)
      + TK.field({ key: 'style.showGrid', label: '横向网格', type: 'switch' }, S.style.showGrid))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({
        key: 'style.legendPos', label: '图例位置', type: 'select',
        options: [{ v: 'top', t: '图上方居中' }, { v: 'right', t: '右侧竖排' }, { v: 'none', t: '不显示' }],
      }, S.style.legendPos)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 280 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="mc-preset">参数复原</button>'
    + '<button class="btn sm primary" id="mc-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>它和普通柱状图的区别</b>：X 轴上同一个分类会出现<b>多行</b>（重复样本）。本卡把这几行压成一根柱：'
      + '柱高＝均值，误差棒＝这几次重复算出的 SD / SE / 95%CI，散点把每个重复点画出来。</p>'
    + '<p><b>数据怎么给</b>：宽表。第 1 列分类名（C1…C8，重复出现即自动归到同一组），其余每列一个指标（P1…P4）。'
      + '表头必须写指标名，否则认不出哪几列是数；空白格当缺失，该格不计入均值、n 会小一档。</p>'
    + '<p><b>误差口径</b>：SD＝样本标准差（n−1）；SE＝SD/√n；95%CI＝t(0.975, n−1)·SE，df&gt;30 用 1.96。'
      + '某格只有 1 个重复时算不出误差，该处不画棒。</p>'
    + '<p><b>为什么同时给散点</b>：n=5 时 SD 对离群值很敏感，光看柱＋棒容易被一根高棒骗过去；'
      + '点摊开就能看到是不是靠某一个点撑起来的（比如本卡 C5 的 P1，5 个点从 18 到 46，SD 12.3 明显大于其他组）。</p>'
    + '<p><b>读图边界</b>：① 柱高是均值，不是总和，跨分类比总量请用堆叠柱；'
      + '② 指标之间量纲不同（P1 上限 80、P2 只有 17）时，同一把 Y 轴会让小指标贴地，'
      + '这时先把 P2 单独画一张，或改用双轴（本卡不做双轴，避免误读）；③ 散点是同一格内的重复，不是独立样本编号。</p>'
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
    const nCol = Math.min((rows[0] || []).length, 8);
    const nRow = Math.min(rows.length - 1, 10);
    let h = '<div style="max-height:200px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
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
    const el = view.querySelector('#mc-grid');
    const dims = view.querySelector('#mc-dims');
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    if (el) el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 逐指标取色 ---------------- */
  function renderColorRows() {
    const box = view.querySelector('#mc-colors');
    if (!box) return;
    if (!S.data || !S.data.metrics.length) {
      box.innerHTML = '<div class="tk-hint">载入数据后，这里按指标逐个给取色器。</div>';
      return;
    }
    const pal = MCB.PALETTES[S.style.palette] || MCB.PALETTES.original;
    box.innerHTML = S.data.metrics.map((m, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:3px 0">'
      + '<label style="margin:0;font-size:11px">' + TK.esc(m) + '</label>'
      + '<input type="color" data-mi="' + i + '" value="'
      + ((S.style.colors && S.style.colors[i]) || pal.colors[i % pal.colors.length]) + '" '
      + 'style="width:56px;height:24px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff"></div>').join('');
    box.querySelectorAll('input[data-mi]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[+el.dataset.mi] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = MCB.parse(S.t1);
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
      ui.setPlot(MCB.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const modeName = { sd: '标准差', se: '标准误', ci: '95% 置信区间', none: '不画' }[S.style.errMode] || '标准差';
    ui.setChips('<span class="chip ok">分类 <b>' + d.nGroups + '</b></span>'
      + '<span class="chip">指标 <b>' + d.nMetrics + '</b></span>'
      + '<span class="chip">重复 <b>' + d.reps + '</b></span>'
      + '<span class="chip">数据点 <b>' + d.nVals + '</b></span>'
      + '<span class="chip">误差 <b>' + modeName + '</b></span>'
      + (S.style.showPoints ? '<span class="chip">散点 <b>开</b></span>' : '')
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    const maxG = d.groups.reduce((a, g) => {
      const m = Math.max.apply(null, g.cells.map((c) => c.mean));
      return m > a.m ? { n: g.name, m } : a;
    }, { n: '-', m: -1 });
    ui.setStatus(d.nGroups + ' 个分类 × ' + d.nMetrics + ' 个指标，每格最多 ' + d.reps + ' 个重复（共 '
      + d.nVals + ' 个数据点）。柱高＝该格均值、误差棒＝' + modeName + '；Y 轴 0–'
      + d.geo.yMax + '。均值最高的是 ' + maxG.n + '（' + maxG.m.toFixed(1) + '）。用时 ' + ms + ' ms。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    S.t1 = rows; S.label = label;
    const nameEl = view.querySelector('#mc-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
    run();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/multicat/demo_data.json')).json();
      setTable(d.rows, '示例数据（8 分类 × 4 指标 × 5 重复）');
      const msg = view.querySelector('#mc-msg');
      if (msg) msg.innerHTML = '示例与卡片同源：C1–C8 各 5 行重复（共 40 行），P1–P4 是指标；'
        + '柱高是这 5 行的均值，误差棒按 5 个重复算 SD。';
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
  view.querySelector('#mc-pick').addEventListener('click', () => view.querySelector('#mc-drop').click());
  view.querySelector('#mc-demo').addEventListener('click', loadDemo);
  view.querySelector('#mc-run').addEventListener('click', run);
  view.querySelector('#mc-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(MCB.toCsv(S.data), 'multi_cat_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#mc-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 170);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    S.style.colors = (S.data ? S.data.metrics : []).map(rnd);
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已随机换色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#mc-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#mc-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.multi_cat.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#mc-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => {
    paint();
    if (S.data) renderColorRows();
  });

  ui.onExport(() => 'multi_cat_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.multi_cat.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
