/* 极坐标误差柱状图（悬垂式 · 外缘起画）页面
 *
 * 版式对齐平台卡片：右侧四页签「参数选择 / 上传数据 / 图形设置 / 说明」。
 * 与 polar_bar_err（从中心往外长）不是同一张图：这张柱子从**外缘往圆心长**，
 * 越靠中心值越大，误差棒在柱尖那一头。
 */
Pages.tool_polarhangbar = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, PHB.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '极坐标误差柱状图（悬垂式）',
    sub: '外缘一圈挂满柱子往里长，值越大越靠圆心；柱尖 ±误差，可切标准差 / 标准误 / 95%CI',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    '<div class="tk-doc" style="margin-bottom:10px">误差棒算法是出图口径，改完立刻重画。</div>'
    + '<div class="tk-field"><label for="f_style_errType">误差棒算法</label>'
    + '<select id="f_style_errType" class="tk-input" data-bind="style.errType">'
    + '<option value="sd">标准差</option><option value="se">标准误</option>'
    + '<option value="ci">置信区间（95%）</option></select></div>'
    + '<div class="tk-hint" style="margin-top:6px;line-height:1.6">'
    + '标准差 sd = √(Σ(x−x̄)²/(n−1))，说个体之间差多少；<br>'
    + '标准误 se = sd/√n，说均值估得准不准；<br>'
    + '95% 置信区间半宽 = 1.96·se（正态近似）。<br>'
    + '<b>一个分组内只有 1 个观测时算不出离散度，那一格不画误差棒</b>（本例「橙子」19 格全是这种）。</div>'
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
    + '<br><span style="font-size:11px;color:#8b94a5">宽表：第一行第一格是分组列名（type），'
    + '其后每一格是一个物质 ID；第一列每行一个分组，同组多行 = 重复观测。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">非数值单元格跳过并报数；一个格子只有 1 个观测时不画误差棒。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ds-run">上传</button>'
    + '<button class="btn sm" id="ds-csv">导出聚合表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.startDeg', label: '起点角度（度）', type: 'range', min: 0, max: 355, step: 5,
        tip: '0 = 第一个物质落在 12 点右侧，顺时针排。' }, S.style.startDeg)
      + TK.field({ key: 'style.blockRatio', label: '柱块占槽宽', type: 'range', min: 0.4, max: 1, step: 0.02,
        tip: '一个物质占一格圆弧，柱子只占中间这一段，余下是槽间留白。' }, S.style.blockRatio)
      + TK.field({ key: 'style.barGap', label: '组内柱间留白', type: 'range', min: 0, max: 0.6, step: 0.02 }, S.style.barGap)
      + TK.field({ key: 'style.holeR', label: '中心留白', type: 'range', min: 0.05, max: 0.42, step: 0.005,
        tip: '最深柱尖能到的半径；0.24 与原图一致。' }, S.style.holeR)
      + TK.field({ key: 'style.rimR', label: '柱外端半径', type: 'range', min: 0.7, max: 1.02, step: 0.005 }, S.style.rimR)
      + TK.field({ key: 'style.strokeWidth', label: '柱描边宽', type: 'range', min: 0, max: 3, step: 0.25,
        tip: '0 = 不描边（原图）。' }, S.style.strokeWidth)
      + TK.field({ key: 'style.errWidth', label: '误差棒线宽', type: 'range', min: 0, max: 4, step: 0.05,
        tip: '0 = 不画误差棒。' }, S.style.errWidth)
      + TK.field({ key: 'style.capPx', label: '误差棒横帽长度（px）', type: 'range', min: 0, max: 14, step: 0.5 }, S.style.capPx)
      + TK.field({ key: 'style.errDash', label: '误差棒虚线', type: 'text',
        ph: '3 2.2；留空 = 实线', tip: '原图是虚线。' }, S.style.errDash)
      + TK.field({ key: 'style.errOverlap', label: '误差越过 0 时贴外缘', type: 'switch' }, S.style.errOverlap))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 28, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('坐标轴设置',
      TK.field({ key: 'style.axis', label: '显示径向轴', type: 'switch' }, S.style.axis)
      + TK.field({ key: 'style.axisDeg', label: '径向轴角度（度）', type: 'range', min: 0, max: 355, step: 5,
        tip: '0 = 12 点方向（原图）。' }, S.style.axisDeg)
      + TK.field({ key: 'style.axisStep', label: '刻度步长', type: 'number', num: true, step: 1, min: 0,
        tip: '留空 = 自动（圈数 ≤6 的最小整齐档）。' }, S.style.axisStep)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 0, max: 16, step: 0.5,
        tip: '0 = 不画刻度数字。' }, S.style.axisSize)
      + TK.field({ key: 'style.axisHalo', label: '刻度垫白边', type: 'switch' }, S.style.axisHalo)
      + TK.field({ key: 'style.spokes', label: '扇格细引线', type: 'switch' }, S.style.spokes)
      + TK.field({ key: 'style.rim', label: '外缘圈', type: 'switch' }, S.style.rim))
    + sec('标签设置',
      TK.field({ key: 'style.nameSize', label: '物质名字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.nameSize)
      + TK.field({ key: 'style.nameR', label: '物质名半径', type: 'range', min: 1.0, max: 1.2, step: 0.005 }, S.style.nameR)
      + TK.field({ key: 'style.nameRotate', label: '物质名随角度旋转', type: 'switch' }, S.style.nameRotate)
      + TK.field({ key: 'style.valueLabel', label: '柱尖写数值', type: 'switch',
        tip: '原图每根柱都写了，19 格 × 4 组会有点密，可关。' }, S.style.valueLabel)
      + TK.field({ key: 'style.valueSize', label: '数值字号', type: 'range', min: 0, max: 12, step: 0.5,
        tip: '0 = 不写。' }, S.style.valueSize)
      + TK.field({ key: 'style.centerText', label: '中心文字', type: 'text', ph: '留空则中心留白' }, S.style.centerText))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.legendGap', label: '图例项间距', type: 'range', min: 4, max: 40, step: 1 }, S.style.legendGap))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(PHB.PALETTE_NAMES).map((k) => ({ v: k, t: PHB.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="gc-series" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin-top:4px"><button class="btn sm" id="gc-random">随机变色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 380 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：圆形外缘被等分成 N 个<b>物质槽</b>（本例 19 个城市），'
      + '每槽里并排若干根柱（本例 4 个分组）；柱从<b>外缘往里长</b>，'
      + '所以<b>越靠圆心＝数值越大</b>，一眼就能看出哪个分组在哪个城市最突出。</p>'
    + '<p><b>为什么用极坐标</b>：19 个城市 × 4 个分组共 76 根柱，直角坐标排下来又长又挤；'
      + '绕成一圈后同样多的信息塞进一个方形区域，还保留了高低趋势（沿圆周扫一圈）。</p>'
    + '<p><b>误差棒在说什么</b>：同一「分组 + 物质」有多行时按重复观测聚合。'
      + '<b>标准差</b> sd 说个体之间差多少；<b>标准误</b> se = sd/√n 说均值估得准不准；'
      + '<b>95% 置信区间</b>半宽 = 1.96·se。误差棒画在柱尖，虚线 + 两端横帽；'
      + '误差越过 0 时外端直接贴到外缘。</p>'
    + '<p><b>只有 1 个观测的格子</b>：算不出离散度，那一格只画柱、不画误差棒。'
      + '本例「橙子」每家只填了一个数，所以 19 格全都没有误差棒——这是数据决定的，不是漏画。</p>'
    + '<p><b>读图边界</b>：① 槽宽相等不代表样本量相等，n 只体现在误差棒长度上；'
      + '② 跨组比大小看柱尖离圆心多远，别比扇形面积（半径差一倍＝面积差四倍）；'
      + '③ 误差棒是 ±1 个 sd / se 或 95%CI，<b>不是显著性检验</b>，两组误差棒不重叠也不等于显著。</p>'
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
    for (let i = 0; i <= nRow; i++) {
      if (!rows[i]) break;
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v) => cellTd(v, typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 9 列 / 11 行。</div>';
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
    const pal = PHB.PALETTES[S.style.palette] || PHB.PALETTES.original;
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
      S.data = PHB.parse(S.t1);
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
      ui.setPlot(PHB.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const big = d.leaves.slice().sort((a, b) => b.mean - a.mean)[0];
    const total = d.leaves.reduce((a, l) => a + l.n, 0);
    const errName = S.style.errType === 'se' ? 'SE' : (S.style.errType === 'ci' ? '95%CI' : 'SD');
    ui.setChips('<span class="chip ok">分组 <b>' + d.nGroup + '</b></span>'
      + '<span class="chip">物质 <b>' + d.nItem + '</b></span>'
      + '<span class="chip">观测 <b>' + total + '</b></span>'
      + '<span class="chip">轴顶 <b>' + (d.axisUsed || d.axisMax) + '</b></span>'
      + '<span class="chip">误差=' + errName + '</span>'
      + (d.nSingle ? '<span class="chip">无误差棒 <b>' + d.nSingle + '</b> 格</span>' : ''));
    ui.setStatus(d.nGroup + ' 组 × ' + d.nItem + ' 个物质，共 ' + total + ' 条观测；径向轴 0~'
      + (d.axisUsed || d.axisMax) + '（步长 ' + (d.stepUsed || d.step) + '，0 在外缘），误差棒用'
      + (S.style.errType === 'se' ? '标准误 se = sd/√n'
        : (S.style.errType === 'ci' ? '95% 置信区间半宽 1.96·se' : '标准差 sd')) + '。'
      + '均值最大 ' + big.g + ' · ' + big.name + '（' + big.mean.toFixed(2) + '，n=' + big.n
      + '，sd=' + big.sd.toFixed(2) + '）。'
      + (d.nSingle ? ' 有 ' + d.nSingle + ' 格只有 1 个观测，不画误差棒。' : '')
      + ' 用时 ' + ms + ' ms。');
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
      const d = await (await fetch('/static/tools/polarhangbar/demo_data.json')).json();
      setT1(d.rows, '示例数据（4 组水果 × 19 个城市）');
      view.querySelector('#ds-msg').innerHTML = '示例即你这份表：首行 19 个城市，首列 4 个分组共 12 行，'
        + '同组多行当重复观测聚合。<b>橙子每家只有 1 个数，所以这 19 格没有误差棒。</b>';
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
    Tools.download(PHB.toCsv(S.data), 'polar_hang_err_' + Tools.stamp() + '.csv');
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
      localStorage.setItem('kunai.polar_hang_err.style', JSON.stringify(S.style));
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

  ui.onExport(() => 'polar_hang_err_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.polar_hang_err.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
