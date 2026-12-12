/* 环形柱状图页面（科研作图 → 基础分析 / 极坐标）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图分五组：图表设置 / 标题设置 / 坐标轴设置 / 图例设置 / 图形大小。
 */
Pages.tool_circbar = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, CBA.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '环形柱状图',
    sub: '柱从圆心往外长，长度即数值，颜色另给一条连续色标；一圈看完一圈比完',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">name / 值 两列起，可再带 color（色值）与 group；'
    + '同名多行会在同一格里并排成多根柱。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">名称为空或值非数值的行会跳过并报数。</div>'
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
    sec('图表设置',
      TK.field({
        key: 'style.palette', label: '色带', type: 'select',
        options: Object.keys(CBA.PALETTE_NAMES).map((k) => ({ v: k, t: CBA.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + TK.field({
        key: 'style.colorBy', label: '按什么上色', type: 'select',
        options: [{ v: 'color', t: 'color 列（没有就退回数值）' }, { v: 'value', t: '数值' }],
        tip: '原图的色标是 1.00~9.00，与柱长的 0~5 不是同一套数，说明它按 color 列上色。',
      }, S.style.colorBy)
      + TK.field({ key: 'style.barWidth', label: '柱宽占格子比例', type: 'range', min: 0.4, max: 1, step: 0.02 }, S.style.barWidth)
      + TK.field({ key: 'style.gapDeg', label: '额外留白（度）', type: 'range', min: 0, max: 6, step: 0.2 }, S.style.gapDeg)
      + TK.field({ key: 'style.innerR', label: '中心孔占比', type: 'range', min: 0, max: 0.6, step: 0.01,
        tip: '0 = 从圆心起画（原图如此）。' }, S.style.innerR)
      + TK.field({ key: 'style.startDeg', label: '起点角度（度）', type: 'range', min: 0, max: 355, step: 5,
        tip: '0 = 从 12 点起顺时针。' }, S.style.startDeg)
      + TK.field({ key: 'style.strokeWidth', label: '柱间白线宽', type: 'range', min: 0, max: 3, step: 0.25 }, S.style.strokeWidth))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '图标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 28, step: 0.5 }, S.style.titleSize))
    + sec('坐标轴设置',
      TK.field({ key: 'style.axis', label: '显示径向轴', type: 'switch' }, S.style.axis)
      + TK.field({ key: 'style.grid', label: '同心圈线', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.gridColor', label: '圈线颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.gridOnBar', label: '压在柱上的圈线色', type: 'color',
        tip: '原图里圈线穿过柱子那一段是白的，很显眼。' }, S.style.gridOnBar)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 6, max: 18, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.catSize', label: '类别名字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.catSize)
      + TK.field({ key: 'style.catR', label: '类别名半径', type: 'range', min: 1.0, max: 1.3, step: 0.005 }, S.style.catR))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示色标', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendTitle', label: '色标标题', type: 'text', ph: '如 legend' }, S.style.legendTitle)
      + TK.field({ key: 'style.legendSize', label: '色标字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.legendH', label: '色标长度', type: 'range', min: 60, max: 260, step: 5 }, S.style.legendH)
      + TK.field({ key: 'style.legendW', label: '色标宽度', type: 'range', min: 8, max: 30, step: 1 }, S.style.legendW))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：7 个（或 N 个）类别沿圆周等分，每格一根柱，'
      + '<b>柱从圆心往外长</b>，长度就是数值；颜色是另一条连续色标，越长越深只是巧合——'
      + '色标的数（1.00~9.00）和柱长的数（0~5）是两套量。</p>'
    + '<p><b>那个白色圈线是怎么来的</b>：同心圈线画在柱子底下是淡紫灰的，'
      + '但柱子盖住之后又补了一段<b>白色</b>弧线，所以看上去像一圈圈台阶。原图如此，这里照做；'
      + '不想要可以把「压在柱上的圈线色」调成和圈线同色。</p>'
    + '<p><b>刻度为什么是 0/1/2/3/4/5</b>：轴顶 = 数据最大值向上取整到整齐步长。'
      + '最大值 5 时步长落在 1；若给 79.79，会自动变成 0/20/40/60/80。</p>'
    + '<p><b>同名多行怎么办</b>：同一 name 有多行（比如三组各一份）时，会在同一格里并排成多根柱，'
      + '每根的值、色各按自己那行算。</p>'
    + '<p><b>读图边界</b>：① 半径＝数值，所以比较两个类别要读半径不是读面积——面积是平方放大的，'
      + '看着差一倍其实只差 41%；② 色标与柱长各管各的，<b>不能用颜色深浅代替数值比较</b>；'
      + '③ 一圈的最大值决定了轴顶，换一批数据轴顶会变，两个图之间不能直接比绝对长度。</p>'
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
      S.data = CBA.parse(S.t1);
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
      ui.setPlot(CBA.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const big = d.cats.slice().sort((a, b) => Math.max.apply(null, b.rows.map((r) => r.value))
      - Math.max.apply(null, a.rows.map((r) => r.value)))[0];
    const bv = Math.max.apply(null, big.rows.map((r) => r.value));
    ui.setChips('<span class="chip ok">类别 <b>' + d.cats.length + '</b></span>'
      + '<span class="chip">行 <b>' + d.cats.reduce((a, c) => a + c.rows.length, 0) + '</b></span>'
      + '<span class="chip">轴顶 <b>' + d.axisMax + '</b></span>'
      + (d.hasColor ? '<span class="chip">色标 ' + d.cmin + '~' + d.cmax + '</span>' : '<span class="chip">按数值上色</span>')
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.cats.length + ' 个类别，径向轴 0~' + d.axisMax + '（步长 ' + d.axisStep + '）；'
      + '最高一根是 ' + big.name + '（' + bv + '，占轴顶 ' + (bv / d.axisMax * 100).toFixed(1) + '%）。'
      + (d.hasColor ? '色标按 color 列 ' + d.cmin + '~' + d.cmax + '。' : '没有 color 列，按数值上色。')
      + '用时 ' + ms + ' ms。' + (d.skipped ? ' 跳过 ' + d.skipped + ' 行。' : ''));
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
      const d = await (await fetch('/static/tools/circbar/demo_data.json')).json();
      setT1(d.rows, '示例数据（7 天）');
      view.querySelector('#ds-msg').innerHTML = '示例按截图同心圈逐根量出来：Mon 1 / Tue 2 / Wed 3 / Thu 4 / Fri 3 / Sat 5 / Sun 1。'
        + '平台那张图另带一条 1.00~9.00 的 color 列，本示例没有，所以色标读 1.00~5.00。';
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
    Tools.download(CBA.toCsv(S.data), 'circular_bar_' + Tools.stamp() + '.csv');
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
      localStorage.setItem('kunai.circular_bar.style', JSON.stringify(S.style));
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

  ui.bind(S, () => { paint(); });

  ui.onExport(() => 'circular_bar_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.circular_bar.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
