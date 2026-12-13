/* 堆叠柱形图（极坐标）页面
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图分六组：图表设置 / 标题设置 / 坐标轴设置 / 标签设置 / 图例设置 / 图形大小。
 */
Pages.tool_polastack = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, PST.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '堆叠柱形图（极坐标）',
    sub: '内圈是每个星期的堆叠柱、外圈是 A/B/C 的合计环；两层共用一套配色',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第 1 列是分组（A/B/C…），其余每列一个圆周类别（Mon…Sun）；'
    + '每个类别一根堆叠柱，柱内按行顺序由内往外叠。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">整行没有数值的行跳过并报数；非数字按 0、负值按 0。</div>'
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
        tip: '0 = 12 点方向，第一个类别从这里开始（原图如此）。' }, S.style.startDeg)
      + TK.field({ key: 'style.clockwise', label: '顺时针排列', type: 'switch' }, S.style.clockwise)
      + TK.field({ key: 'style.barWidth', label: '柱宽占格子比例', type: 'range', min: 0.5, max: 1, step: 0.01,
        tip: '原图柱子几乎贴在一起（0.96），靠细白线分隔。' }, S.style.barWidth)
      + TK.field({ key: 'style.segEdge', label: '段间白线宽', type: 'range', min: 0, max: 3, step: 0.1 }, S.style.segEdge)
      + TK.field({ key: 'style.ring', label: '显示分组总计环', type: 'switch',
        tip: '外圈那一圈：把 A/B/C 的合计按比例铺满 360°。' }, S.style.ring)
      + TK.field({ key: 'style.ringInner', label: '外环内径', type: 'range', min: 1.02, max: 1.6, step: 0.01,
        tip: '相对内层半径，实测 1.17。' }, S.style.ringInner)
      + TK.field({ key: 'style.ringOuter', label: '外环外径', type: 'range', min: 1.05, max: 1.8, step: 0.01,
        tip: '实测 1.29。' }, S.style.ringOuter)
      + TK.field({ key: 'style.ringPctDigits', label: '百分比小数位', type: 'range', min: 0, max: 3, step: 1 }, S.style.ringPctDigits)
      + TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(PST.PALETTE_NAMES).map((k) => ({ v: k, t: PST.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="gc-rows" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 2px"><button class="btn sm" id="gc-random">随机变色</button>'
      + '<button class="btn sm" id="gc-clear">恢复方案色</button></div>')
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '图标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.subText', label: '副标题', type: 'text', ph: '留空则不画' }, S.style.subText)
      + TK.field({ key: 'style.subSize', label: '副标题字号', type: 'range', min: 8, max: 18, step: 0.5 }, S.style.subSize))
    + sec('坐标轴设置',
      TK.field({ key: 'style.axisMax', label: '轴顶（手填）', type: 'number', num: true, step: 1, min: 0,
        tip: '留空 = 最高那一列的总和向上取整齐值（本例 12）。' }, S.style.axisMax)
      + TK.field({ key: 'style.axisStep', label: '刻度步长（手填）', type: 'number', num: true, step: 1, min: 0,
        tip: '留空 = 自动（本例 0/2/…/12）。' }, S.style.axisStep)
      + TK.field({ key: 'style.grid', label: '同心网格圆', type: 'switch',
        tip: '原图网格圆压在柱子上（先画柱后画圈）。' }, S.style.grid)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.gridWidth', label: '网格粗细', type: 'range', min: 0.3, max: 2, step: 0.1 }, S.style.gridWidth)
      + TK.field({ key: 'style.frame', label: '最外框', type: 'switch' }, S.style.frame)
      + TK.field({ key: 'style.showTick', label: '显示刻度数字', type: 'switch' }, S.style.showTick)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 18, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.tickColor', label: '刻度颜色', type: 'color' }, S.style.tickColor))
    + sec('标签设置',
      TK.field({ key: 'style.catSize', label: '类别名字号', type: 'range', min: 6, max: 20, step: 0.5 }, S.style.catSize)
      + TK.field({ key: 'style.catColor', label: '类别名颜色', type: 'color' }, S.style.catColor)
      + TK.field({ key: 'style.catR', label: '类别名半径', type: 'range', min: 1.0, max: 1.2, step: 0.005,
        tip: '相对内层半径，1.05 = 贴着外框外面。' }, S.style.catR)
      + TK.field({ key: 'style.catRotate', label: '类别名随角度旋转', type: 'switch',
        tip: '关（默认）＝全部水平，与原图一致。' }, S.style.catRotate)
      + TK.field({ key: 'style.ringLabel', label: '显示外环标注', type: 'switch' }, S.style.ringLabel)
      + TK.field({ key: 'style.ringLabelSize', label: '外环标注字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.ringLabelSize)
      + TK.field({ key: 'style.ringLabelColor', label: '外环标注颜色', type: 'color' }, S.style.ringLabelColor))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 400 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height)
      + TK.field({ key: 'style.plotScale', label: '图形缩放', type: 'range', min: 0.7, max: 1.05, step: 0.01 }, S.style.plotScale))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>两层各管什么</b>：内层是<b>每个星期的堆叠柱</b>（柱高＝当天的 A+B+C），'
      + '外层是<b>一圈分组合计环</b>（把 A/B/C 各自的总和按比例铺满 360°），'
      + '外面标「A : 19 (33.93%)」——19 是 A 的合计，33.93% 是它占全体（19+19+18=56）的比例。</p>'
    + '<p><b>为什么它比普通堆叠柱好读</b>：一圈扫下来既能看每天的总量（柱高）、'
      + '又能看每天内部的构成（三段长度），外圈还额外给了「全局占比」。'
      + '代价是：跨天比「同一段」时，弧长会随半径放大，读角度而不是读弧长。</p>'
    + '<p><b>径向轴</b>：0 在圆心、12 在外框，刻度 0/2/…/12 沿 12 点方向排；'
      + '最高的一列是 Wed（3+6+3=12），所以轴顶正好 12。手填轴顶/步长可以改。</p>'
    + '<p><b>网格画法</b>：截图里同心圆是<b>压在柱子上</b>的浅灰细线（先画柱、再画圈），'
      + '本卡顺序一致；这也是为什么柱子看起来像被几条淡线切成几段。</p>'
    + '<p><b>配色</b>：A #C23531（深红）/ B #2F4554（藏青）/ C #61A0A8（青），与大色块取样一致；'
      + '内外两层共用同一套颜色，读起来能对上。</p>'
    + '<p><b>表的方向</b>：这里<b>行是系列（A/B/C）、列是圆周类别（Mon…Sun）</b>，'
      + '跟「极坐标堆叠柱状图」正好相反 —— 那张是行＝类别。传表时注意表头。</p>'
    + '<p><b>读图提醒</b>：① 柱高是当天三组之和，不是单组值；② 外环的百分比是全局占比，'
      + '别和内层柱高混着读；③ 只有同一根径向轴时，跨柱比高度才成立。</p>'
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

  /* ---------------- 逐系列取色 ---------------- */
  function pal() { return PST.PALETTES[S.style.palette] || PST.PALETTES.original; }
  function colorRows() {
    const box = view.querySelector('#gc-rows');
    if (!box) return;
    if (!S.data) { box.innerHTML = '<div class="tk-hint">载入数据后，这里按分组逐个给取色器。</div>'; return; }
    const p = pal();
    let h = '<div class="tk-hint" style="margin:2px 0">分组色（内外两层共用）</div>';
    S.data.series.forEach((nm, i) => {
      const val = (S.style.seriesColors && S.style.seriesColors[i]) || p[i % p.length];
      h += '<div class="tk-field" style="display:flex;align-items:center;justify-content:space-between;'
        + 'gap:8px;margin:3px 0"><label style="margin:0;font-size:12px">' + TK.esc(nm) + '（合计 '
        + S.data.seriesTotal[i] + '）：</label>'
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
      S.data = PST.parse(S.t1);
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
      ui.setPlot(PST.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const ax = PST.axisOf(d, S.style);
    const top = d.bars.slice().sort((a, b) => b.total - a.total)[0];
    ui.setChips('<span class="chip ok">类别 <b>' + d.nCat + '</b></span>'
      + '<span class="chip">分组 <b>' + d.nSeries + '</b></span>'
      + '<span class="chip">轴顶 <b>' + ax.axisMax + '</b></span>'
      + '<span class="chip">总计 <b>' + d.grand + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nCat + ' 个类别各一根堆叠柱，柱内 ' + d.nSeries + ' 段（行序即由内往外的顺序）；'
      + '每格 ' + (360 / d.nCat).toFixed(1) + '°，径向轴 0~' + ax.axisMax + '（步长 ' + ax.step + '）。'
      + '最高一列是 ' + top.name + '（合计 ' + top.total + '）。外环按 '
      + d.series.map((nm, i) => nm + ' ' + (d.seriesTotal[i] / d.grand * 100).toFixed(2) + '%').join(' / ')
      + ' 铺开。用时 ' + ms + ' ms。');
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
      const d = await (await fetch('/static/tools/polastack/demo_data.json')).json();
      setT1(d.rows, '示例数据（3 组 × 7 天）');
      view.querySelector('#ds-msg').innerHTML = '示例照 data/charts/radar_polar/堆叠柱形图（极坐标）.xlsx 原样抄录：'
        + '行合计 A19/B19/C18，最高一列 Wed=12 → 轴顶 12，与截图一致。';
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
    Tools.download(PST.toCsv(S.data), 'polar_stacked_bar_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gc-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 170);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    if (S.data) {
      S.style.seriesColors = S.data.series.map(rnd);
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
      localStorage.setItem('kunai.polar_stacked_bar.style', JSON.stringify(S.style));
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

  ui.onExport(() => 'polar_stacked_bar_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.polar_stacked_bar.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    colorRows();
  })();
};
