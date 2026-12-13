/* 3D 面积图页面（数据作图 → 基础分析 / 线面图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图卡片分五组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 * 「图形颜色」里每个系列一个取色器 + 「随机变色」，与截图的 Bob/Tom/Joe 三行一致。
 */
Pages.tool_area3d = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, TRA.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '3D面积图',
    sub: '每行数据一块「幕布」立在深度方向上：面积看总量，纵深看系列差异',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第一列是系列名，表头其余是 x 类别；'
    + '一行一块幕布，沿深度方向依次向后排。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">第 2 行起每行一个系列；缺测值处断口，不连假面。</div>'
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
    sec('文本样式',
      TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.tickColor', label: '刻度颜色', type: 'color' }, S.style.tickColor)
      + TK.field({ key: 'style.xLabel', label: '显示 x 轴标签', type: 'switch' }, S.style.xLabel)
      + TK.field({ key: 'style.xLabelSize', label: 'x 标签字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.xLabelSize))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '图标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('图形设置',
      TK.field({ key: 'style.zHeadroom', label: 'z 轴余量倍数', type: 'range', min: 1, max: 2.5, step: 0.05,
        tip: '轴上限 = 数据最大值 × 这个倍数再取整。原图 max 5 → 轴到 7。' }, S.style.zHeadroom)
      + TK.field({ key: 'style.zStep', label: 'z 轴步长', type: 'number', num: true, step: 0.5, min: 0,
        tip: '0 = 自动取整齐刻度。' }, S.style.zStep)
      + TK.field({ key: 'style.depthDX', label: '纵深水平位移', type: 'range', min: -1.2, max: 1.2, step: 0.02,
        tip: '每个系列在屏幕上向右偏多少（单位 = 一个 x 间距）。' }, S.style.depthDX)
      + TK.field({ key: 'style.depthDY', label: '纵深竖直位移', type: 'range', min: -1.2, max: 1.2, step: 0.02,
        tip: '负值表示向上抬。原图约 −0.42。' }, S.style.depthDY)
      + TK.field({ key: 'style.xSlant', label: 'x 轴下倾', type: 'range', min: -0.4, max: 0.6, step: 0.01 }, S.style.xSlant)
      + TK.field({ key: 'style.zScale', label: 'z 轴高度', type: 'range', min: 0.2, max: 1.0, step: 0.01 }, S.style.zScale)
      + TK.field({ key: 'style.box', label: '显示背面墙/地面网格', type: 'switch' }, S.style.box)
      + TK.field({ key: 'style.boxColor', label: '网格颜色', type: 'color' }, S.style.boxColor)
      + TK.field({ key: 'style.edgeWidth', label: '折线描边宽度', type: 'range', min: 0, max: 4, step: 0.2 }, S.style.edgeWidth)
      + TK.field({ key: 'style.seriesLabel', label: '显示系列名', type: 'switch',
        tip: '系列名标在深度轴末端（原图的 Bob/Tom/Joe 就是标在这里）。' }, S.style.seriesLabel))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(TRA.PALETTE_NAMES).map((k) => ({ v: k, t: TRA.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="gc-series" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin-top:4px"><button class="btn sm" id="gc-random">随机变色</button></div>'
      + TK.field({ key: 'style.fillAlpha', label: '填充不透明度', type: 'range', min: 0.3, max: 1, step: 0.02 }, S.style.fillAlpha))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 260 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：每一行数据是一块立在深度方向上的「面积幕布」，'
      + '面积从 <code>z=0</code> 填到折线，顶部再压一条同色深描边。'
      + '多个系列沿深度依次向后排，画的时候后画的在前、前面的挡住后面的（画家算法）。</p>'
    + '<p><b>数据格式</b>：第一列系列名，表头其余是 x 类别。一行一个系列。'
      + '例：<code>name | a b c d e</code> / <code>A | 2 3 2 4 5</code>。'
      + '缺测值处断口，不会连出一块假面。</p>'
    + '<p><b>为什么纵深方向会被"抬起来"</b>：三维图把深度换算成了「向右偏 + 向上抬」，'
      + '所以后面的系列看着更高 —— <b>那是透视，不是数值更大</b>。'
      + '比数值要看同一系列内部的高度差，或者看左侧 z 轴刻度。</p>'
    + '<p><b>遮不住的读法</b>：前面的幕布会挡后面的低位部分，被挡住的那一段<b>无法读值</b>。'
      + '这也是三维面积图的通病 —— 数据点少、系列少时还能看，系列一多就互相遮掩，'
      + '要精确比较请改用分面折线面积图（每系列一块面板）。</p>'
    + '<p><b>z 轴上限</b>：数据最大值 × 余量倍数再取整。原图 max 5 → 轴到 7，所以顶上留白。'
      + '把「z 轴余量倍数」调小可以贴紧数据。</p>'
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

  /* ---------------- 逐系列取色器 ---------------- */
  const PAL = { original: TRA.PALETTES.original.colors, tab10: TRA.PALETTES.tab10.colors, cool: TRA.PALETTES.cool.colors };
  function colorOf(i) {
    const pal = PAL[S.style.palette] || PAL.original;
    return (S.style.colors && S.style.colors[i]) || pal[i % pal.length];
  }
  function renderColorRows() {
    const box = view.querySelector('#gc-series');
    if (!box) return;
    if (!S.data || !S.data.series.length) { box.innerHTML = '<div class="tk-hint">载入数据后，这里会按系列逐个给取色器。</div>'; return; }
    box.innerHTML = S.data.series.map((s, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:4px 0">'
      + '<label style="margin:0">' + TK.esc(s.name) + '：</label>'
      + '<input type="color" data-ci="' + i + '" value="' + colorOf(i) + '" '
      + 'style="width:64px;height:26px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff">'
      + '</div>').join('');
    box.querySelectorAll('input[type=color]').forEach((el) => {
      el.addEventListener('input', () => {
        const i = +el.dataset.ci;
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[i] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = TRA.parse(S.t1);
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
      ui.setPlot(TRA.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    let peak = { name: '-', v: 0, cat: '-' };
    d.series.forEach((s) => s.vals.forEach((v, i) => {
      if (isFinite(v) && v > peak.v) peak = { name: s.name, v, cat: d.cats[i] };
    }));
    ui.setChips('<span class="chip ok">系列 <b>' + d.nSeries + '</b></span>'
      + '<span class="chip">类别 <b>' + d.nCat + '</b></span>'
      + '<span class="chip">最大 <b>' + d.vmax + '</b></span>'
      + '<span class="chip">z 轴 0~<b>' + d.zTop + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nSeries + ' 块幕布 × ' + d.nCat + ' 个类别，z 轴 0~' + d.zTop
      + '（步长 ' + d.zStep + '）；最高点 ' + peak.name + ' 在 ' + peak.cat + ' 的 ' + peak.v + '。'
      + '用时 ' + ms + ' ms。'
      + (d.nSeries > 4 ? ' 系列偏多，后面几块会被前方遮挡，建议改用分面折线面积图。' : ''));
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
      const d = await (await fetch('/static/tools/area3d/demo_data.json')).json();
      setT1(d.rows, '示例数据（3 系列 × 5 类别）');
      view.querySelector('#ds-msg').innerHTML = '示例数据：A/B/C 三行、a~e 五个类别。'
        + '换自己的数据点「选择文件」或直接拖进来。';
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
    Tools.download(TRA.toCsv(S.data), 'area_3d_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gc-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 60 + Math.round(Math.random() * 170);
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
      localStorage.setItem('kunai.area3d.style', JSON.stringify(S.style));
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

  ui.onExport(() => 'area_3d_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.area3d.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
