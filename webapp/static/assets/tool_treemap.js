/* 矩形树图页面（科研作图 → 基础分析 / 占比图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图卡片分五组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 * 「图形颜色」里每个分组一个取色器 + 「随机变色」，与截图那五行取色器一致。
 */
Pages.tool_treemap = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, TRM.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '矩形树图',
    sub: '面积 = 数值：先按分组切大块，再在组内切子块，一眼看出谁占得多',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">三列：分组 / 名称 / 数值。'
    + '同一分组的行归到一块，数值必须 &gt; 0。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">面积为数值占比；0 或负值画不出面积，会被跳过并计数。</div>'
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
      TK.field({ key: 'style.groupLabel', label: '显示分组标签', type: 'switch' }, S.style.groupLabel)
      + TK.field({ key: 'style.groupLabelSize', label: '分组标签字号', type: 'range', min: 7, max: 22, step: 0.5 }, S.style.groupLabelSize)
      + TK.field({ key: 'style.childLabel', label: '显示子块标签', type: 'switch' }, S.style.childLabel)
      + TK.field({ key: 'style.childLabelSize', label: '子块标签字号', type: 'range', min: 5, max: 16, step: 0.5 }, S.style.childLabelSize))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '图标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('图形设置',
      TK.field({ key: 'style.showValue', label: '标签带数值', type: 'switch' }, S.style.showValue)
      + TK.field({ key: 'style.showPct', label: '标签带占比', type: 'switch' }, S.style.showPct)
      + TK.field({
        key: 'style.pctBase', label: '占比口径', type: 'select',
        options: [{ v: 'group', t: '占本组（原图）' }, { v: 'total', t: '占总体' }],
        tip: '原图是占本组：a2 = 2 在 A 组 7 里算 28.6%。换成占总体则 a2 是 12.5%。',
      }, S.style.pctBase)
      + TK.field({ key: 'style.pctDigits', label: '占比小数位', type: 'range', min: 0, max: 3, step: 1 }, S.style.pctDigits)
      + TK.field({ key: 'style.borderWidth', label: '分隔线宽度', type: 'range', min: 0, max: 6, step: 0.5 }, S.style.borderWidth)
      + TK.field({ key: 'style.borderColor', label: '分隔线颜色', type: 'color' }, S.style.borderColor)
      + TK.field({ key: 'style.pad', label: '分组内留白', type: 'range', min: 0, max: 20, step: 1 }, S.style.pad))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(TRM.PALETTE_NAMES).map((k) => ({ v: k, t: TRM.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="gc-groups" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin-top:4px"><button class="btn sm" id="gc-random">随机变色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 240 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：两级矩形树图。先把画布按分组合计切成几大块，'
      + '再在每个分组里按子项数值切小矩形。<b>矩形的面积 = 数值</b>，'
      + '所有小矩形面积之和就是总数，所以「面积占比」直接可读。</p>'
    + '<p><b>布局算法</b>：平方化树图（Bruls 等，2000）。贪心逐行放置 —— '
      + '只要下一个矩形能让这一行的「最差长宽比」变好就继续放，否则换行。'
      + '这样切出来的矩形尽量接近正方形，比简单二分法好读。</p>'
    + '<p><b>数据格式</b>：三列 <code>分组 / 名称 / 数值</code>，一行一个子项。'
      + '同一分组自动归到一块；数值必须 &gt; 0，0 和负值没有面积，会被跳过并计数。</p>'
    + '<p><b>标签口径</b>：<code>a2: 2 (28.6%)</code> 里的 28.6% 是「<b>占本组</b>」'
      + '（2 / 7），不是占总体。要看占总体就把「占比口径」切成 total（此时 a2 是 12.5%）。'
      + '两种口径读出来的意思完全不同，写图注时要说明。</p>'
    + '<p><b>读图边界</b>：① 面积正比于数值，但人眼比较面积不如比较长度准，'
      + '差异小的两块（如 1 vs 1.2）几乎看不出，需要精确比较请配条形图或直接看标签数字；'
      + '② 矩形的位置<b>没有含义</b>，只是装箱结果，别把相邻解读成相关；'
      + '③ 只支持两层（分组 → 子项），更深层级请用维诺树状图或分面。</p>'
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
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, j === 2 && typeof v === 'number')).join('') + '</tr>';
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

  /* ---------------- 逐分组取色器 ---------------- */
  const PAL = {
    original: TRM.PALETTES.original.colors,
    tab10: TRM.PALETTES.tab10.colors,
    deep: TRM.PALETTES.deep.colors,
  };
  function colorOf(i) {
    const pal = PAL[S.style.palette] || PAL.original;
    return (S.style.colors && S.style.colors[i]) || pal[i % pal.length];
  }
  function renderColorRows() {
    const box = view.querySelector('#gc-groups');
    if (!box) return;
    if (!S.data || !S.data.groups.length) { box.innerHTML = '<div class="tk-hint">载入数据后，这里会按分组逐个给取色器。</div>'; return; }
    box.innerHTML = S.data.groups.map((g, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:4px 0">'
      + '<label style="margin:0">' + TK.esc(g.name) + '：</label>'
      + '<input type="color" data-gi="' + i + '" value="' + colorOf(i) + '" '
      + 'style="width:64px;height:26px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff">'
      + '</div>').join('');
    box.querySelectorAll('input[type=color]').forEach((el) => {
      el.addEventListener('input', () => {
        const i = +el.dataset.gi;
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
      S.data = TRM.parse(S.t1);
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
      ui.setPlot(TRM.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const big = d.groups.reduce((a, b) => (b.total > a.total ? b : a), d.groups[0]);
    ui.setChips('<span class="chip ok">分组 <b>' + d.nGroup + '</b></span>'
      + '<span class="chip">子项 <b>' + d.nItem + '</b></span>'
      + '<span class="chip">合计 <b>' + TRM.fmtNum(d.total) + '</b></span>'
      + '<span class="chip">最大组 <b>' + big.name + '</b> ' + ((big.total / d.total) * 100).toFixed(1) + '%</span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nGroup + ' 个分组、' + d.nItem + ' 个子项，合计 ' + TRM.fmtNum(d.total) + '；'
      + '最大是 ' + big.name + '（' + TRM.fmtNum(big.total) + '，占 '
      + ((big.total / d.total) * 100).toFixed(1) + '%）。'
      + '标签里的占比按' + (S.style.pctBase === 'total' ? '总体' : '本组') + '算。'
      + '用时 ' + ms + ' ms。'
      + (d.skipped ? ' 跳过 ' + d.skipped + ' 行（空分组/非数值/非正值）。' : ''));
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
      const d = await (await fetch('/static/tools/treemap/demo_data.json')).json();
      setT1(d.rows, '示例数据（4 组 / 15 子项）');
      view.querySelector('#ds-msg').innerHTML = '示例数据：A 组 7（a1~a6）、B/C/D 各 3，合计 16。'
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
    Tools.download(TRM.toCsv(S.data), 'treemap_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gc-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 150);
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
      localStorage.setItem('kunai.treemap.style', JSON.stringify(S.style));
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

  ui.onExport(() => 'treemap_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.treemap.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
