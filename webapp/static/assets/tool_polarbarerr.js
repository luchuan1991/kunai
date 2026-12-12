/* 极坐标误差柱状图（多组 · 均值±误差）页面
 *
 * 版式对齐平台卡片：右侧四页签「参数选择 / 上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图分九组：图表设置 / 标题设置 / 中心标签设置 / 坐标轴设置 / 标签设置 /
 * 分组标签设置 / 图例设置 / 图形颜色 / 图形大小。
 */
Pages.tool_polarbarerr = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, PRB.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '极坐标误差柱状图',
    sub: '一圈分若干组，组内按名称分格；柱高是均值，误差棒可以是标准差或标准误差',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    '<div class="tk-doc" style="margin-bottom:10px">这两个是出图口径，改完立刻重画。</div>'
    + '<div class="tk-field"><label for="f_style_errType">误差棒计算</label>'
    + '<select id="f_style_errType" class="tk-input" data-bind="style.errType">'
    + '<option value="sd">标准差</option><option value="se">标准误差</option></select></div>'
    + '<div class="tk-hint" style="margin-top:6px;line-height:1.6">'
    + '标准差 sd = √(Σ(x−x̄)²/(n−1))，反映个体离散；<br>'
    + '标准误差 se = sd/√n，反映均值的精度。n 越大两者差得越多。</div>'
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm primary" id="ds-run0">重新出图</button></div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">三列：分组 / 名称 / 数值。同一「分组+名称」多行视为重复观测，'
    + '自动聚合成均值 ± sd（或 se）。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">数值非数值的行会跳过并报数。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ds-run">上传</button>'
    + '<button class="btn sm" id="ds-csv">导出聚合表</button></div>');

  /* ---------------- 页签 3：图形设置（九组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.startDeg', label: '起点角度（度）', type: 'range', min: 0, max: 355, step: 5,
        tip: '0 = 12 点起顺时针，第一组落在右上（原图 A）。' }, S.style.startDeg)
      + TK.field({ key: 'style.barWidth', label: '柱宽占格子比例', type: 'range', min: 0.4, max: 1, step: 0.02 }, S.style.barWidth)
      + TK.field({ key: 'style.gapDeg', label: '额外留白（度）', type: 'range', min: 0, max: 3, step: 0.1 }, S.style.gapDeg)
      + TK.field({ key: 'style.holeR', label: '中心孔占比', type: 'range', min: 0.05, max: 0.4, step: 0.01 }, S.style.holeR)
      + TK.field({ key: 'style.barOuter', label: '柱区外沿', type: 'range', min: 0.5, max: 1, step: 0.005 }, S.style.barOuter)
      + TK.field({ key: 'style.ringInner', label: '色环内径', type: 'range', min: 0.6, max: 0.99, step: 0.005 }, S.style.ringInner)
      + TK.field({ key: 'style.trackTint', label: '底纹混白比例', type: 'range', min: 0, max: 0.95, step: 0.01,
        tip: '0.8 → 柱色混八成白，原图就是这档。' }, S.style.trackTint)
      + TK.field({ key: 'style.strokeWidth', label: '柱描边宽', type: 'range', min: 0, max: 4, step: 0.25 }, S.style.strokeWidth)
      + TK.field({ key: 'style.errWidth', label: '误差棒线宽', type: 'range', min: 0, max: 4, step: 0.2,
        tip: '0 = 不画误差棒。' }, S.style.errWidth)
      + TK.field({ key: 'style.capLen', label: '误差棒横帽长度', type: 'range', min: 0, max: 1, step: 0.02 }, S.style.capLen))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 28, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('中心标签设置',
      TK.field({ key: 'style.centerText', label: '中心文字', type: 'text', ph: '留空则用数值列名' }, S.style.centerText)
      + TK.field({ key: 'style.centerSize', label: '中心字号', type: 'range', min: 8, max: 32, step: 1 }, S.style.centerSize)
      + TK.field({ key: 'style.centerColor', label: '中心文字颜色', type: 'color' }, S.style.centerColor))
    + sec('坐标轴设置',
      TK.field({ key: 'style.axisDeg', label: '径向轴角度（度）', type: 'range', min: 0, max: 355, step: 5,
        tip: '180 = 正下方（原图）。' }, S.style.axisDeg)
      + TK.field({ key: 'style.tickStep', label: '刻度步长', type: 'number', num: true, step: 1, min: 0,
        tip: '留空 = 自动（约 5 格）。' }, S.style.tickStep)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 0, max: 18, step: 0.5,
        tip: '0 = 不画径向轴与刻度。' }, S.style.axisSize)
      + TK.field({ key: 'style.grid', label: '同心虚线圆', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.spokes', label: '扇格边界虚线', type: 'switch' }, S.style.spokes)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor))
    + sec('标签设置',
      TK.field({ key: 'style.nameSize', label: '名称字号', type: 'range', min: 6, max: 18, step: 0.5 }, S.style.nameSize)
      + TK.field({ key: 'style.nameR', label: '名称半径', type: 'range', min: 1.0, max: 1.3, step: 0.005 }, S.style.nameR)
      + TK.field({ key: 'style.nameRotate', label: '名称随角度旋转', type: 'switch',
        tip: '关掉则全部水平。' }, S.style.nameRotate))
    + sec('分组标签设置',
      TK.field({ key: 'style.groupLabel', label: '显示分组名', type: 'switch' }, S.style.groupLabel)
      + TK.field({ key: 'style.groupSize', label: '分组名字号', type: 'range', min: 7, max: 22, step: 0.5 }, S.style.groupSize))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.legendSize))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(PRB.PALETTE_NAMES).map((k) => ({ v: k, t: PRB.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="gc-series" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin-top:4px"><button class="btn sm" id="gc-random">随机变色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 380 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 340 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：圆周按<b>分组</b>等分（本例 A~D 各 90°），组内再按<b>名称</b>等分成扇格；'
      + '柱高是该格所有观测的<b>均值</b>，误差棒是离散程度。浅色底纹与外侧粗环带都用分组色，一眼能看出归属。</p>'
    + '<p><b>误差棒算的是哪一种</b>：同一「分组+名称」有多行时按重复观测聚合 —— '
      + '<b>标准差</b> sd = √(Σ(x−x̄)²/(n−1))，说个体之间差多少；'
      + '<b>标准误差</b> se = sd/√n，说均值估得准不准。n 越大，se 比 sd 小得越多。'
      + '本例 A1 的 n=5：sd 2.62、se 1.17。</p>'
    + '<p><b>轴顶怎么定</b>：⌈max(均值+误差)⌉ 按整齐步长取整。本例最大约 24 → 轴顶 25，刻度 0/5/10/15/20/25，'
      + '与截图完全一致。</p>'
    + '<p><b>读图边界</b>：① 各格宽度相等不代表样本量相等，n 只影响误差棒长度；'
      + '② 跨组比较看轴上的数字，别比扇形面积（半径差一倍 = 面积差四倍）；'
      + '③ 误差棒是 ±1 个 sd 或 se，不是置信区间，也不是显著性检验。</p>'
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
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, typeof v === 'number')).join('') + '</tr>';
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

  /* ---------------- 逐组取色 ---------------- */
  function colorOf(i) {
    const pal = PRB.PALETTES[S.style.palette] || PRB.PALETTES.original;
    return (Array.isArray(S.style.colors) && S.style.colors[i]) || pal.colors[i % pal.colors.length];
  }
  function renderColorRows() {
    const box = view.querySelector('#gc-series');
    if (!box) return;
    if (!S.data || !S.data.groups.length) { box.innerHTML = '<div class="tk-hint">载入数据后，这里按分组逐个给取色器。</div>'; return; }
    box.innerHTML = S.data.groups.map((g, i) => '<div class="tk-field" style="display:flex;align-items:center;'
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
      S.data = PRB.parse(S.t1);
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
      ui.setPlot(PRB.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const big = d.leaves.slice().sort((a, b) => b.mean - a.mean)[0];
    const total = d.leaves.reduce((a, l) => a + l.n, 0);
    ui.setChips('<span class="chip ok">分组 <b>' + d.nGroup + '</b></span>'
      + '<span class="chip">格子 <b>' + d.leaves.length + '</b></span>'
      + '<span class="chip">观测 <b>' + total + '</b></span>'
      + '<span class="chip">轴顶 <b>' + d.axisMax + '</b></span>'
      + '<span class="chip">误差=' + (S.style.errType === 'se' ? 'SE' : 'SD') + '</span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nGroup + ' 组 × ' + d.leaves.length + ' 格，共 ' + total + ' 条观测；径向轴 0~'
      + d.axisMax + '（步长 ' + (d.stepUsed || d.step) + '），误差棒用'
      + (S.style.errType === 'se' ? '标准误差 se = sd/√n' : '标准差 sd') + '。'
      + '均值最大 ' + big.g + ' · ' + big.name + '（' + big.mean.toFixed(2) + '，n=' + big.n
      + '，sd=' + big.sd.toFixed(2) + '）。用时 ' + ms + ' ms。'
      + (d.skipped ? ' 跳过 ' + d.skipped + ' 行。' : ''));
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
      const d = await (await fetch('/static/tools/polarbarerr/demo_data.json')).json();
      setT1(d.rows, '示例数据（4 组 · 126 条观测）');
      view.querySelector('#ds-msg').innerHTML = '示例即你这份表：group/name/value 长表，同一格多行按重复观测聚合。'
        + '轴顶 25、刻度 0/5/10/15/20/25 与原图一致。';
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
  const run0 = view.querySelector('#ds-run0');
  if (run0) run0.addEventListener('click', run);
  view.querySelector('#ds-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(PRB.toCsv(S.data), 'polar_bar_err_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gc-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 160);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    S.style.colors = (S.data ? S.data.groups : []).map(rnd);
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
      localStorage.setItem('kunai.polar_bar_err.style', JSON.stringify(S.style));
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

  ui.onExport(() => 'polar_bar_err_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.polar_bar_err.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
