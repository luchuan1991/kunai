/* 极坐标误差柱状图（显著性字母）页面
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图分六组：图形颜色 / 图表设置 / 标题设置 / 坐标轴设置 / 图例设置 / 图形大小。
 */
Pages.tool_polarerrbar = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, PEB.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '极坐标误差柱状图（显著性字母）',
    sub: '一圈扇区各四根柱，柱从外圈往圆心长，柱端带 ±sd 误差棒和显著性字母',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">类别 / 分组 / 均值，可再带 sd 与显著性字母；'
    + '两个分类列里取值多的那个当圆周类别（文件表头写反了也能认）。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">均值非数值的行会跳过并报数。</div>'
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
    sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(PEB.PALETTE_NAMES).map((k) => ({ v: k, t: PEB.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="gc-series" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin-top:4px"><button class="btn sm" id="gc-random">随机变色</button></div>')
    + sec('图表设置',
      TK.field({ key: 'style.invert', label: '柱子从外圈往里长', type: 'switch',
        tip: '开（原图）：0 在外圈、最大值在圆心；关掉就是常见的从圆心往外长。' }, S.style.invert)
      + TK.field({ key: 'style.startDeg', label: '起点角度（度）', type: 'range', min: 0, max: 355, step: 5,
        tip: '0 = 12 点起顺时针，第一个扇区落在 12 点右侧（原图 S1）。' }, S.style.startDeg)
      + TK.field({ key: 'style.barWidth', label: '柱宽占格子比例', type: 'range', min: 0.4, max: 1, step: 0.02 }, S.style.barWidth)
      + TK.field({ key: 'style.gapDeg', label: '额外留白（度）', type: 'range', min: 0, max: 3, step: 0.1 }, S.style.gapDeg)
      + TK.field({ key: 'style.strokeWidth', label: '柱间白线宽', type: 'range', min: 0, max: 3, step: 0.25 }, S.style.strokeWidth)
      + TK.field({ key: 'style.errWidth', label: '误差棒线宽', type: 'range', min: 0, max: 4, step: 0.2,
        tip: '0 = 不画误差棒。' }, S.style.errWidth)
      + TK.field({ key: 'style.capLen', label: '误差棒横帽长度', type: 'range', min: 0, max: 1, step: 0.02 }, S.style.capLen)
      + TK.field({ key: 'style.signSize', label: '字母字号', type: 'range', min: 6, max: 20, step: 0.5 }, S.style.signSize)
      + TK.field({ key: 'style.signPos', label: '字母位置（0=外端 1=柱尖）', type: 'range', min: 0.1, max: 0.9, step: 0.02 }, S.style.signPos))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 28, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('坐标轴设置',
      TK.field({ key: 'style.axis', label: '显示径向轴', type: 'switch' }, S.style.axis)
      + TK.field({ key: 'style.axisStep', label: '刻度步长', type: 'number', num: true, step: 1, min: 0,
        tip: '留空 = 自动（约 5 格，再补一个轴顶）。' }, S.style.axisStep)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 6, max: 18, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.grid', label: '同心圈网格', type: 'switch',
        tip: '原图没有网格，默认关。' }, S.style.grid)
      + TK.field({ key: 'style.spokes', label: '扇区边界细引线', type: 'switch' }, S.style.spokes)
      + TK.field({ key: 'style.catSize', label: '扇区名字号', type: 'range', min: 7, max: 22, step: 0.5 }, S.style.catSize)
      + TK.field({ key: 'style.catR', label: '扇区名半径', type: 'range', min: 1.0, max: 1.3, step: 0.005 }, S.style.catR))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：圆周按类别等分（本例 S1~S10），每个扇区里几根并排的柱（本例 A~D）；'
      + '柱端画 ±sd 的**径向误差棒**，柱身写**显著性字母**。</p>'
    + '<p><b>柱是"从外圈往里长"的</b>：原图径向轴 0 在外圈、11 在圆心，柱子从边缘往圆心挂，'
      + '值越大越靠近圆心。这跟常见的"从圆心往外长"相反，但读数方向是一致的（轴上有数字）。'
      + '不习惯可以关掉「柱子从外圈往里长」。</p>'
    + '<p><b>轴顶怎么定</b>：轴顶 = ⌈max(均值 + sd)⌉。本例最大 9.97 + 0.63 = 10.60 → 轴顶 11，'
      + '刻度步长取 2 再补一个 11，与截图上的 0/2/4/6/8/10/11 一致。</p>'
    + '<p><b>表头写反也能认</b>：这份文件的表头 <code>type</code> 里放的是 A~D、<code>group</code> 里放的是 S1~S10，'
      + '跟名字正好对调。内核不按名字硬认，而是比两个分类列的**取值个数**：多的那个当圆周类别。</p>'
    + '<p><b>读图边界</b>：① 字母只标"差异是否显著"，不标方向，别把 a 理解成最大；'
      + '② 误差棒是 ±sd，端帽宽度只是画法，不代表数值；③ 各扇区之间不构成连续尺度，'
      + '只是把 10 组并排放在一圈上。</p>'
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

  /* ---------------- 逐系列取色 ---------------- */
  function colorOf(i) {
    const pal = PEB.PALETTES[S.style.palette] || PEB.PALETTES.original;
    return (Array.isArray(S.style.colors) && S.style.colors[i]) || pal.colors[i % pal.colors.length];
  }
  function renderColorRows() {
    const box = view.querySelector('#gc-series');
    if (!box) return;
    if (!S.data || !S.data.series.length) { box.innerHTML = '<div class="tk-hint">载入数据后，这里按分组逐个给取色器。</div>'; return; }
    box.innerHTML = S.data.series.map((s, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:3px 0">'
      + '<label style="margin:0;font-size:12px">' + TK.esc(s) + '：</label>'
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
      S.data = PEB.parse(S.t1);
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
      ui.setPlot(PEB.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const big = d.leaves.slice().sort((a, b) => b.mean - a.mean)[0];
    ui.setChips('<span class="chip ok">扇区 <b>' + d.nCat + '</b></span>'
      + '<span class="chip">每组柱 <b>' + d.nSer + '</b></span>'
      + '<span class="chip">轴顶 <b>' + d.axisMax + '</b></span>'
      + (d.hasSd ? '<span class="chip">带误差棒</span>' : '')
      + (d.hasLetter ? '<span class="chip">带字母</span>' : '')
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nCat + ' 个类别 × ' + d.nSer + ' 组，径向轴 0~' + d.axisMax
      + '（步长 ' + (d.axisStepUsed || '-') + '），' + (S.style.invert ? '柱子从外圈往圆心长' : '柱子从圆心往外长') + '。'
      + '最大均值 ' + big.cat + ' · ' + big.ser + '（' + big.mean + (big.sd ? ' ± ' + big.sd : '') + '）。'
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
      const d = await (await fetch('/static/tools/polarerrbar/demo_data.json')).json();
      setT1(d.rows, '示例数据（10 扇区 × 4 组）');
      view.querySelector('#ds-msg').innerHTML = '示例即你这份表：S1~S10 × A~D 共 40 行，带 sd 与字母。'
        + '表头 type/group 与内容对调了，内核按取值个数自动校正。';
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
    Tools.download(PEB.toCsv(S.data), 'polar_errbar_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gc-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 170);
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
      localStorage.setItem('kunai.polar_errbar.style', JSON.stringify(S.style));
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

  ui.onExport(() => 'polar_errbar_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.polar_errbar.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
