/* 堆叠玉块图（堆叠玉珏图）页面
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图分六组：图表设置 / 标题设置 / 坐标轴设置 / 图例设置 / 图形颜色 / 图形大小。
 */
Pages.tool_jadestack = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, JSK.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '堆叠玉块图',
    sub: '一行一个环，环内按列从 12 点顺时针叠；角度＝数值，外环的弧更长',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">宽表：第 1 列样本名，其余每列一个系列；'
    + '行序＝由内往外的环序，列序＝0° 起的堆叠顺序。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">整行都没有数值的行会跳过并报数；负值按 0。</div>'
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
        tip: '0 = 12 点方向（原图如此）。' }, S.style.startDeg)
      + TK.field({ key: 'style.clockwise', label: '顺时针叠', type: 'switch' }, S.style.clockwise)
      + TK.field({ key: 'style.holeR', label: '中心孔占比', type: 'range', min: 0, max: 0.3, step: 0.005,
        tip: '内圈内沿 / 外径，实测 0.018（几乎没有孔）。' }, S.style.holeR)
      + TK.field({ key: 'style.ringWRatio', label: '环宽占节距', type: 'range', min: 0.4, max: 0.95, step: 0.01,
        tip: '剩下的是环与环之间的白缝，实测 0.78（38px 环宽 / 48px 节距）。' }, S.style.ringWRatio)
      + TK.field({ key: 'style.segGapDeg', label: '段间白缝（度）', type: 'range', min: 0, max: 6, step: 0.2,
        tip: '同一环里相邻两段之间的白线，实测约 2.2°。' }, S.style.segGapDeg)
      + TK.field({ key: 'style.fillRatio', label: '最长环占满圈', type: 'range', min: 0.5, max: 1, step: 0.01,
        tip: '留缺口才像玉玦：0.9 = 最长那圈转到 324°，实测如此。' }, S.style.fillRatio)
      + TK.field({ key: 'style.axisMax', label: '轴顶（手填）', type: 'number', num: true, step: 100, min: 0,
        tip: '留空 = 自动：最大合计 ÷ 占满圈比例，再取整齐值。' }, S.style.axisMax)
      + TK.field({ key: 'style.axisStep', label: '刻度步长（手填）', type: 'number', num: true, step: 50, min: 0,
        tip: '留空 = 自动（尽量给 8~10 个刻度，与截图 0/200/…/1,800 一致）。' }, S.style.axisStep))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '图标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.subText', label: '副标题', type: 'text', ph: '留空则不画' }, S.style.subText)
      + TK.field({ key: 'style.subSize', label: '副标题字号', type: 'range', min: 8, max: 18, step: 0.5 }, S.style.subSize))
    + sec('坐标轴设置',
      TK.field({ key: 'style.showTick', label: '显示刻度数字', type: 'switch' }, S.style.showTick)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.tickRotate', label: '刻度随角度旋转', type: 'switch',
        tip: '关（默认）＝全部水平，与原图一致。' }, S.style.tickRotate)
      + TK.field({ key: 'style.labelAxisMax', label: '标出轴顶刻度', type: 'switch',
        tip: '轴顶正好落在 12 点那条线上，开了会跟「0」叠字。' }, S.style.labelAxisMax)
      + TK.field({ key: 'style.frame', label: '最外虚线框', type: 'switch' }, S.style.frame)
      + TK.field({ key: 'style.gridRing', label: '环缝虚线圆', type: 'switch' }, S.style.gridRing)
      + TK.field({ key: 'style.gridSpoke', label: '径向虚线辐条', type: 'switch' }, S.style.gridSpoke)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.gridDash', label: '虚线样式', type: 'text', ph: '4 4',
        tip: 'SVG 的 stroke-dasharray；写 0 就是实线。' }, S.style.gridDash)
      + TK.field({ key: 'style.showRingLabel', label: '显示环名', type: 'switch' }, S.style.showRingLabel)
      + TK.field({ key: 'style.labelSize', label: '环名字号', type: 'range', min: 6, max: 18, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.labelColor', label: '环名颜色', type: 'color' }, S.style.labelColor))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(JSK.PALETTE_NAMES).map((k) => ({ v: k, t: JSK.PALETTE_NAMES[k] })),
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
    + '<p><b>怎么读</b>：一行一个环，环内按列从 12 点起顺时针叠，<b>每一段的角度 = 该列值 ÷ 轴顶 × 360°</b>。'
      + '所以同一个样本里各列的比较看角度；不同样本之间同一列的角度也直接可比（同一把尺子）。</p>'
    + '<p><b>它想解决什么</b>：普通堆叠柱里，小差异被压成几毫米；搬成角度后，同一个 5% 的差别'
      + '在外环能占到十几度，肉眼容易分辨 —— 这就是「把宽度换成弧度」的用意。</p>'
    + '<p><b>它的陷阱也在这</b>：同样的角度，<b>外环的弧长明显更长</b>（弧长 = 角度 × 半径）。'
      + '所以千万不要拿两圈的弧长直接比，读角度、读刻度数字；颜色只表示系列，不表示大小。</p>'
    + '<p><b>为什么留缺口</b>：玉玦原意是「有缺口的玉环」。截图里最长那圈只转到 324°，'
      + '所以轴顶不是最大合计、而是「最大合计 ÷ 0.9」再取整齐值；'
      + '本卡用「最长环占满圈」这个参数控制缺口大小（默认 0.9）。</p>'
    + '<p><b>半径口径</b>（截图逐项量的，外径归一到 1.0）：内沿 0.018、环宽 0.134、环缝 0.030，'
      + '六环正好铺到 1.0；环缝正中各压一道浅灰虚线圆，最外那道就是外框。'
      + '刻度数字在外框外面、水平放，每个刻度处有一条虚线辐条（画在色块下面，只在缝里露出来）。</p>'
    + '<p><b>配色</b>：原图用的是 ECharts 默认色板 —— '
      + '#5470C6 / #91CC75 / #FAC858 / #EE6666 / #73C0DE / #3BA272，逐块取样一致。</p>'
    + '<p><b>与截图的差异</b>：截图那张画了 6 个环（标签 A01~C02），是平台自带示例；'
      + '你这份表是 5 行（one~five），所以本卡出 5 个环。环数、刻度数字因此不同，其余画法一致。</p>'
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

  /* ---------------- 逐列取色 ---------------- */
  function pal() { return JSK.PALETTES[S.style.palette] || JSK.PALETTES.original; }
  function colorRows() {
    const box = view.querySelector('#gc-rows');
    if (!box) return;
    if (!S.data) { box.innerHTML = '<div class="tk-hint">载入数据后，这里按系列逐个给取色器。</div>'; return; }
    const p = pal();
    let h = '<div class="tk-hint" style="margin:2px 0">系列色（0° 起的堆叠顺序）</div>';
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
      S.data = JSK.parse(S.t1);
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
    try {
      ui.setPlot(JSK.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const ax = JSK.axisOf(d, S.style);
    const big = d.rings.slice().sort((a, b) => b.total - a.total)[0];
    const small = d.rings.slice().sort((a, b) => a.total - b.total)[0];
    ui.setChips('<span class="chip ok">环数 <b>' + d.n + '</b></span>'
      + '<span class="chip">系列 <b>' + d.nSeries + '</b></span>'
      + '<span class="chip">轴顶 <b>' + JSK.fmtNum(ax.axisMax, ax.step) + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.n + ' 个环 × ' + d.nSeries + ' 段，由内往外按行序，从 ' + (+S.style.startDeg || 0)
      + '° 起' + (S.style.clockwise === false ? '逆' : '顺') + '时针。轴顶 ' + JSK.fmtNum(ax.axisMax, ax.step)
      + '，最长那圈（' + big.name + '，合计 ' + big.total + '）转到 '
      + (big.total / ax.axisMax * 360).toFixed(1) + '°，最短的（' + small.name + '，' + small.total
      + '）只到 ' + (small.total / ax.axisMax * 360).toFixed(1) + '°。用时 ' + ms + ' ms。'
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
      const d = await (await fetch('/static/tools/jadestack/demo_data.json')).json();
      setT1(d.rows, '示例数据（5 环 × 6 列）');
      view.querySelector('#ds-msg').innerHTML = '示例照 data/charts/scatter_line/堆叠玉块图.xlsx 原样抄录（5 行 × 6 列）；'
        + '截图那张画的是平台自带的 6 环示例，所以环数不同。';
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
    Tools.download(JSK.toCsv(S.data), 'jade_stack_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gc-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 60 + Math.round(Math.random() * 160);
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
      localStorage.setItem('kunai.jade_stack.style', JSON.stringify(S.style));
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

  ui.onExport(() => 'jade_stack_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.jade_stack.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    colorRows();
  })();
};
