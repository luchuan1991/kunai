/* 阶梯折线柱状图页面
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 图形设置按截图分：图表设置 / 标题设置 / X 轴设置 / Y 轴设置 / 标签设置 / 图例设置 / 图形大小。
 */
Pages.tool_stepbar = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, STB.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '阶梯折线柱状图',
    sub: '同一份数据既画柱也画阶梯折线：柱看绝对值，阶梯线把相邻类别的落差连成台阶',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列是类别，其余每列一个系列；'
    + '每个系列都会画一根柱 + 一条阶梯折线，折点带空心圆环。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">类别空着的行跳过并报数；数值不是数字当 0 处理。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ds-run">上传</button>'
    + '<button class="btn sm" id="ds-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.barShow', label: '画柱', type: 'switch' }, S.style.barShow)
      + TK.field({ key: 'style.groupRatio', label: '柱组占槽宽', type: 'range', min: 0.2, max: 1, step: 0.02,
        tip: '原图 0.74：一组柱占一格，两边留空。' }, S.style.groupRatio)
      + TK.field({ key: 'style.barGap', label: '组内柱缝', type: 'range', min: 0, max: 0.6, step: 0.02,
        tip: '占柱宽的比例，原图 0.24。折线的竖跳正好落在这条缝里。' }, S.style.barGap)
      + TK.field({ key: 'style.stepShow', label: '画阶梯折线', type: 'switch' }, S.style.stepShow)
      + TK.field({ key: 'style.stepMode', label: '台阶怎么折', type: 'select',
        options: [
          { v: 'right', t: '在类别中心先跳到下一格（原图）' },
          { v: 'left', t: '走完一格再跳' },
        ] }, S.style.stepMode)
      + TK.field({ key: 'style.stepWidth', label: '折线线宽', type: 'range', min: 0, max: 6, step: 0.2 }, S.style.stepWidth)
      + TK.field({ key: 'style.stepFront', label: '折线压在柱子上', type: 'switch',
        tip: '原图是藏在柱后的，只在柱缝里露头；三个系列以上建议打开，否则整条线被柱子切碎。' }, S.style.stepFront)
      + TK.field({ key: 'style.markerShow', label: '折点圆环', type: 'switch' }, S.style.markerShow)
      + TK.field({ key: 'style.markerR', label: '圆环半径', type: 'range', min: 0, max: 8, step: 0.2 }, S.style.markerR)
      + TK.field({ key: 'style.markerWidth', label: '圆环描边宽', type: 'range', min: 0, max: 5, step: 0.2 }, S.style.markerWidth))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 28, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('X 轴设置',
      TK.field({ key: 'style.xSize', label: '类别字号', type: 'range', min: 0, max: 20, step: 0.5 }, S.style.xSize)
      + TK.field({ key: 'style.xColor', label: '类别颜色', type: 'color' }, S.style.xColor))
    + sec('Y 轴设置',
      TK.field({ key: 'style.axisShow', label: '画坐标轴', type: 'switch' }, S.style.axisShow)
      + TK.field({ key: 'style.axisStep', label: '刻度步长', type: 'number', num: true, step: 1, min: 0,
        tip: '留空 = 自动（约 7~9 格，原图 0/10/…/70）。' }, S.style.axisStep)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 0, max: 18, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.tickLen', label: '刻度线长', type: 'range', min: 0, max: 10, step: 0.5 }, S.style.tickLen)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.grid', label: '横向网格线', type: 'switch',
        tip: '原图没有网格，默认关。' }, S.style.grid)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor))
    + sec('标签设置',
      TK.field({ key: 'style.barStroke', label: '柱描边宽', type: 'range', min: 0, max: 3, step: 0.25,
        tip: '0 = 不描边（原图）。' }, S.style.barStroke))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.legendBold', label: '图例加粗', type: 'switch' }, S.style.legendBold)
      + TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(STB.PALETTE_NAMES).map((k) => ({ v: k, t: STB.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="gc-series" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin-top:4px"><button class="btn sm" id="gc-random">随机变色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 340 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 300 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：同一份数据画两遍 —— 柱子给绝对高度，阶梯折线把相邻类别的落差连成台阶。'
      + '柱子适合看"谁高谁低"，阶梯线适合看"跨格变化发生在哪一步"。</p>'
    + '<p><b>台阶的折点在哪</b>：原图把竖跳放在<b>类别中心</b>（也就是一组柱中间那条缝），'
      + '跳完之后的平台段沿<b>下一格</b>的值走。所以读数是"这一格的右沿值"，'
      + '和柱顶不是严格重合，看数值请以柱顶为准。</p>'
    + '<p><b>一个系列两边都画，会不会重复</b>：会。柱和折线是同一列数，图里重复表达了两次；'
      + '平台就是这么画的。如果你只想留一种，把"画柱"或"画阶梯折线"关掉即可。</p>'
    + '<p><b>线的遮挡</b>：原图把折线压在柱子<b>后面</b>，只有柱缝里能看见——两个系列时刚好有条缝，'
      + '三个以上系列时缝会被中间的柱占掉，整条线被切碎，那时把"折线压在柱子上"打开。</p>'
    + '<p><b>读图边界</b>：① 柱子从 0 起算，别截断基线；② 台阶只是把同一列数画成折线，'
      + '<b>不是累计值</b>，也不是流量守恒；③ 7 个类别之间没有配对关系，不做显著性比较。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => String.fromCharCode(65 + i);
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

  /* ---------------- 逐系列取色 ---------------- */
  function colorOf(i) {
    const pal = STB.PALETTES[S.style.palette] || STB.PALETTES.original;
    return (Array.isArray(S.style.colors) && S.style.colors[i]) || pal.colors[i % pal.colors.length];
  }
  function renderColorRows() {
    const box = view.querySelector('#gc-series');
    if (!box) return;
    if (!S.data || !S.data.series.length) { box.innerHTML = '<div class="tk-hint">载入数据后，这里按系列逐个给取色器。</div>'; return; }
    box.innerHTML = S.data.series.map((g, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:3px 0">'
      + '<label style="margin:0;font-size:12px">' + TK.esc(g) + '：</label>'
      + '<input type="color" data-i="' + i + '" value="' + colorOf(i) + '" '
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

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = STB.parse(S.t1);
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
      ui.setPlot(STB.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const total = d.values.reduce((a, arr) => a + arr.reduce((x, y) => x + y, 0), 0);
    ui.setChips('<span class="chip ok">系列 <b>' + d.series.length + '</b></span>'
      + '<span class="chip">类别 <b>' + d.cats.length + '</b></span>'
      + '<span class="chip">合计 <b>' + (Math.round(total * 100) / 100) + '</b></span>'
      + '<span class="chip">轴顶 <b>' + d.axisMax + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.series.length + ' 个系列 × ' + d.cats.length + ' 个类别；纵轴 0~' + d.axisMax
      + '（步长 ' + d.stepUsed + '）；' + (S.style.barShow ? '柱' : '')
      + (S.style.barShow && S.style.stepShow ? ' + ' : '') + (S.style.stepShow ? '阶梯折线' : '')
      + (S.style.stepShow ? '（折点 ' + (S.style.markerShow ? '带圆环' : '无标记') + '，'
        + (S.style.stepFront ? '压在柱上' : '藏在柱后') + '）' : '') + '。'
      + (d.skipped ? ' 跳过 ' + d.skipped + ' 行。' : '') + ' 用时 ' + ms + ' ms。');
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
      const d = await (await fetch('/static/tools/stepbar/demo_data.json')).json();
      setT1(d.rows, '示例数据（7 天 × 2 个系列）');
      view.querySelector('#ds-msg').innerHTML = '示例即平台面板那份：Step Start 120~230、Step Middle 220~430。'
        + '每一列都画一根柱 + 一条阶梯折线，折点在类别中心、带空心圆环。';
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
    Tools.download(STB.toCsv(S.data), 'step_bar_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gc-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 160);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    S.style.colors = (S.data ? S.data.series : []).map(rnd);
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已随机换色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ds-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ds-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.step_bar.style', JSON.stringify(S.style));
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
    if (S.data) renderColorRows();
  });

  ui.onExport(() => 'step_bar_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.step_bar.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
