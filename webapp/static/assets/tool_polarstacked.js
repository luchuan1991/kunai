/* 极坐标堆叠柱状图页面（科研作图 → 基础分析 / 极坐标）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图分六组：图表设置 / 标题设置 / 坐标轴设置 / 图例设置 / 图形颜色 / 图形大小。
 */
Pages.tool_polarstacked = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, PSD.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '极坐标堆叠柱状图',
    sub: '一格一根柱、柱里按系列由内往外叠；图例在中心孔，刻度沿 12 点方向竖排',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">宽表：第 1 列类别（Sample 名），其余每列一个系列；'
    + '每格一根堆叠柱，系列按列顺序由内往外叠。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">整行都没有数值的行会跳过并报数；负值按 0 处理。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ds-run">上传</button>'
    + '<button class="btn sm" id="ds-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置（六组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.startDeg', label: '起点角度（度）', type: 'range', min: 0, max: 360, step: 5,
        tip: '0 = 12 点方向起（原图如此）；180 = 正下方起。' }, S.style.startDeg)
      + TK.field({ key: 'style.clockwise', label: '顺时针铺开', type: 'switch',
        tip: '关掉就逆时针，类别顺序不变、方向反过来。' }, S.style.clockwise)
      + TK.field({ key: 'style.holeR', label: '中心孔占比', type: 'range', min: 0.05, max: 0.45, step: 0.005,
        tip: '孔半径 / 外径，实测 0.262。0 刻度就画在孔边。' }, S.style.holeR)
      + TK.field({ key: 'style.barWidth', label: '柱宽占格子比例', type: 'range', min: 0.5, max: 1, step: 0.01,
        tip: '剩下的是格间白缝，实测 0.92 左右。' }, S.style.barWidth)
      + TK.field({ key: 'style.segEdge', label: '段间白线宽', type: 'range', min: 0, max: 3, step: 0.1,
        tip: '堆叠段之间那条白边，0 = 不留缝。' }, S.style.segEdge)
      + TK.field({ key: 'style.axisMax', label: '轴顶（手填）', type: 'number', num: true, step: 100, min: 0,
        tip: '留空 = 最大合计（最高那根正好顶到外圈，原图如此）。' }, S.style.axisMax)
      + TK.field({ key: 'style.axisStep', label: '刻度步长（手填）', type: 'number', num: true, step: 50, min: 0,
        tip: '留空 = 自动：挑“圈数 ≤ 7”的整齐档位，1844 → 300（0…1,800）。' }, S.style.axisStep)
      + TK.field({ key: 'style.showValue', label: '段内写数值', type: 'switch',
        tip: '段太窄会自动跳过，别指望小段也写得下。' }, S.style.showValue))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '图标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.subText', label: '副标题', type: 'text', ph: '留空则不画' }, S.style.subText)
      + TK.field({ key: 'style.subSize', label: '副标题字号', type: 'range', min: 8, max: 18, step: 0.5 }, S.style.subSize))
    + sec('坐标轴设置',
      TK.field({ key: 'style.grid', label: '显示同心圆', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.gridColor', label: '圆线颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.gridWidth', label: '圆线粗细', type: 'range', min: 0.3, max: 2, step: 0.1 }, S.style.gridWidth)
      + TK.field({ key: 'style.spine', label: '显示最外圈', type: 'switch',
        tip: '外圈＝轴顶那一圈，最高那根柱子正好贴住它。' }, S.style.spine)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 18, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.tickColor', label: '刻度颜色', type: 'color' }, S.style.tickColor)
      + TK.field({ key: 'style.tickHalo', label: '刻度描白边', type: 'switch',
        tip: '原图如此：刻度压在柱子上，不描白边就糊了。' }, S.style.tickHalo)
      + TK.field({ key: 'style.catSize', label: '类别名字号', type: 'range', min: 6, max: 20, step: 0.5 }, S.style.catSize)
      + TK.field({ key: 'style.catColor', label: '类别名颜色', type: 'color' }, S.style.catColor)
      + TK.field({ key: 'style.catR', label: '类别名半径', type: 'range', min: 1.0, max: 1.3, step: 0.005,
        tip: '相对外径，1.055 = 贴着外圈一点。' }, S.style.catR)
      + TK.field({ key: 'style.catTick', label: '类别名加引线', type: 'switch' }, S.style.catTick)
      + TK.field({ key: 'style.catRotate', label: '类别名随角度旋转', type: 'switch',
        tip: '关（默认）＝全部水平，与原图一致。' }, S.style.catRotate))
    + sec('图例设置',
      TK.field({
        key: 'style.legend', label: '图例位置', type: 'select',
        options: [{ v: 'hole', t: '中心孔里（原图）' }, { v: 'right', t: '右侧竖排' }, { v: 'none', t: '不显示' }],
      }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.swatch', label: '色块大小', type: 'range', min: 6, max: 18, step: 0.5 }, S.style.swatch)
      + TK.field({ key: 'style.legendTitle', label: '图例标题', type: 'text', ph: '右侧竖排时才显示' }, S.style.legendTitle))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(PSD.PALETTE_NAMES).map((k) => ({ v: k, t: PSD.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="gc-rows" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 10px"><button class="btn sm" id="gc-random">随机变色</button>'
      + '<button class="btn sm" id="gc-clear">恢复方案色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 400 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height)
      + TK.field({ key: 'style.plotScale', label: '图形缩放', type: 'range', min: 0.7, max: 1.1, step: 0.01 }, S.style.plotScale))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图和「极坐标分组堆叠柱状图」不是一张</b>：那张在外圈多一条分组色带、起点在正下方；'
      + '这张一圈只讲一件事 —— <b>每格一根堆叠柱</b>，柱内按系列由内往外叠，图例放进中心孔，'
      + '径向刻度沿 12 点方向竖排。两张的半径口径也不同：这张的 0 刻度就画在孔边。</p>'
    + '<p><b>半径怎么定的</b>（截图量出来的）：圆心 (574,487)、最外圈 271、孔 71 → 孔占比 0.262；'
      + '0 刻度在孔边，300/600/…/1,800 六道圈，圈距 29.83px ＝ 300 单位。'
      + '轴顶＝最大合计（本例 1844），所以最高那根（D03）正好贴住最外圈，'
      + '刻度只到 1,800 —— 与截图上的双线圆（1,800 圈 + 外圈）一致。</p>'
    + '<p><b>刻度步长的算法</b>：挑“同心圈数 ≤ 7”的最小整齐档位。1844 若按 ÷6 取整会跳到 400（只剩 5 道），'
      + '正确的是 300（0…1,800 共 7 道）。手填步长会直接覆盖。</p>'
    + '<p><b>段色是量的，不是配的</b>：从图例的实色块逐通道取样 —— '
      + 'A #FC04FD / B #DE98BA / C #C24BD4 / D #E4322D / E #C8D834 / F #AB7B85；'
      + '柱子上同一段的颜色与之完全一致（同像素值），所以没做半透明处理。</p>'
    + '<p><b>与原图的数据差异</b>：截图那张图有 15 格（A04、C04、D04 也在），'
      + '而表里只有 12 行（A01~D03），面板也只列到 D03。示例按表里的 12 行出图，'
      + '所以是 12 格、每格 30°；格数一多角度自然变小，其余画法不变。</p>'
    + '<p><b>图例文字</b>：截图图例写的是 Phylum/Class/…/Species（分类学等级），'
      + '但表头是 A~F —— 那是平台模板里的占位名。本卡图例直接用<b>表头</b>，'
      + '换成 Phylum 这类名字只要把表头改掉即可。</p>'
    + '<p><b>读图边界</b>：① 柱高是 6 个系列之<b>和</b>，不是单个值；'
      + '② 段长之比＝该系列占比，但图上不标百分比；③ 孔里的那段（0 以内）没有数据，'
      + '别把孔边当成 0 以外还有值；④ 12 点方向的刻度压在最长的两根柱子上，'
      + '这是原图也有的情况（它靠白描边保证可读），关掉「刻度描白边」会糊。</p>'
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

  /* ---------------- 取色器（逐系列） ---------------- */
  function pal() { return PSD.PALETTES[S.style.palette] || PSD.PALETTES.original; }
  function colorRows() {
    const box = view.querySelector('#gc-rows');
    if (!box) return;
    if (!S.data) { box.innerHTML = '<div class="tk-hint">载入数据后，这里按系列逐个给取色器。</div>'; return; }
    const p = pal();
    let h = '<div class="tk-hint" style="margin:2px 0">系列色（由内往外）</div>';
    S.data.cols.forEach((name, i) => {
      const val = (S.style.seriesColors && S.style.seriesColors[i]) || p[i % p.length];
      h += '<div class="tk-field" style="display:flex;align-items:center;justify-content:space-between;'
        + 'gap:8px;margin:3px 0"><label style="margin:0;font-size:12px">' + TK.esc(name) + '：</label>'
        + '<input type="color" data-i="' + i + '" value="' + val + '" '
        + 'style="width:56px;height:24px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff">'
        + '</div>';
    });
    box.innerHTML = h;
    box.querySelectorAll('input[type=color]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.seriesColors)) S.style.seriesColors = [];
        S.style.seriesColors[+el.dataset.i] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = PSD.parse(S.t1);
      paint();
      colorRows();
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
    let svg;
    try {
      svg = PSD.render(S.data, S.style);
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    ui.setPlot(svg);
    const ms = Date.now() - t0;
    const d = S.data;
    const ax = PSD.axisOf(d, S.style);
    const big = d.cats.slice().sort((a, b) => b.total - a.total)[0];
    ui.setChips('<span class="chip ok">类别 <b>' + d.nCat + '</b></span>'
      + '<span class="chip">系列 <b>' + d.nSeries + '</b></span>'
      + '<span class="chip">轴顶 <b>' + PSD.fmtNum(ax.axisMax) + '</b></span>'
      + '<span class="chip">步长 <b>' + PSD.fmtNum(ax.step) + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nCat + ' 个类别 × ' + d.nSeries + ' 个系列，每格 '
      + (360 / d.nCat).toFixed(1) + '°，从 ' + (+S.style.startDeg || 0) + '° 起'
      + (S.style.clockwise === false ? '逆' : '顺') + '时针。径向轴 0~' + PSD.fmtNum(ax.axisMax)
      + '（步长 ' + PSD.fmtNum(ax.step) + '，' + ax.ticks.length + ' 道刻度）。'
      + '最高一根是 ' + big.name + '（合计 ' + big.total + '，占轴顶 '
      + (big.total / ax.axisMax * 100).toFixed(1) + '%）。用时 ' + ms + ' ms。'
      + (d.skipped ? ' 跳过 ' + d.skipped + ' 行无效行。' : ''));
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
      const d = await (await fetch('/static/tools/polarstacked/demo_data.json')).json();
      setT1(d.rows, '示例数据（12 类别 × 6 系列）');
      view.querySelector('#ds-msg').innerHTML = '示例照平台面板逐格抄录（面板只到 D03 那行）；'
        + '轴顶 1844、步长 300，与截图上的 0/300/…/1,800 一致。';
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
    Tools.download(PSD.toCsv(S.data), 'polar_stacked_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gc-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 170);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    if (S.data) {
      S.style.seriesColors = S.data.cols.map(rnd);
      colorRows();
      paint();
      Tools.toast('已随机换色');
    }
  });
  view.querySelector('#gc-clear').addEventListener('click', () => {
    S.style.seriesColors = [];
    colorRows();
    if (S.data) paint();
    Tools.toast('已回到方案色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ds-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    colorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ds-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.polar_stacked.style', JSON.stringify(S.style));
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

  ui.bind(S, () => {
    paint();
    if (S.data) colorRows();
  });

  ui.onExport(() => 'polar_stacked_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.polar_stacked.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    colorRows();
  })();
};
