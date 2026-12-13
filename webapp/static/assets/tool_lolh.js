/* 棒棒糖图·排序 页面（数据作图 → 棒棒糖图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片五组：图表设置 / 端点设置 / 线条设置 / 标题设置 / 坐标轴设置。
 * 数据：A=条目名、B=数值；按数值升序（小的在上）自动排序，可切降序或原表序。
 */
Pages.tool_lolh = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, LOLH.DEFAULT_STYLE) };
  const ui = TK.shell(view, {
    title: it.name || '棒棒糖图·排序',
    sub: '2 列 名称/数值：每个变量一根横棒从 0 拉到该值，端点一个圆点，按数值自动排序',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="lh-name">文件名</label>'
    + '<input id="lh-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="lh-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="lh-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="lhd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">两列：A=变量名（如 A / Gene1）、B=数值。'
    + '首行是列名。行数不限，排序不用自己做。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="lh-dims" style="margin:0"></span></div>'
    + '<div id="lh-grid"></div>'
    + '<div class="tk-hint" id="lh-msg">两列数据：名称 + 数值。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="lh-run">上传</button>'
    + '<button class="btn sm" id="lh-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 340 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 240 }, S.style.height)
      + TK.field({ key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times New Roman' },
          { v: 'Microsoft YaHei', t: '微软雅黑' }] }, S.style.font)
      + TK.field({ key: 'style.baseSize', label: '基础字号', type: 'range', min: 8, max: 22, step: 0.5,
        tip: '类别名与刻度数字共用这个字号；改大后左侧留白会自动加宽。' }, S.style.baseSize)
      + TK.field({ key: 'style.order', label: '排序', type: 'select',
        options: [{ v: 'asc', t: '数值升序（小的在上，原卡片）' }, { v: 'desc', t: '数值降序（大的在上）' },
          { v: 'file', t: '按原表顺序' }] }, S.style.order)
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg))
    + sec('端点设置',
      TK.field({ key: 'style.dotR', label: '端点大小', type: 'range', min: 1.5, max: 14, step: 0.2 }, S.style.dotR)
      + TK.field({ key: 'style.dotFill', label: '端点颜色', type: 'color' }, S.style.dotFill)
      + TK.field({ key: 'style.dotStrokeW', label: '描边粗细', type: 'range', min: 0, max: 3, step: 0.1,
        tip: '原卡片是红点套一圈浅绿描边；嫌花把这里拉到 0 就是纯色实心点。' }, S.style.dotStrokeW)
      + TK.field({ key: 'style.dotStroke', label: '描边颜色', type: 'color' }, S.style.dotStroke))
    + sec('线条设置',
      TK.field({ key: 'style.stemW', label: '线条粗细', type: 'range', min: 0.3, max: 6, step: 0.1 }, S.style.stemW)
      + TK.field({ key: 'style.stemColor', label: '线条颜色', type: 'color' }, S.style.stemColor)
      + TK.field({ key: 'style.valueLabelOn', label: '显示数值', type: 'switch',
        tip: '在端点外侧补写该条目的数值。' }, S.style.valueLabelOn)
      + TK.field({ key: 'style.valueLabelSize', label: '数值字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.valueLabelSize))
    + sec('标题设置',
      TK.field({ key: 'style.titleOn', label: '显示标题', type: 'switch',
        tip: '原卡片没有标题，默认关闭。' }, S.style.titleOn)
      + TK.field({ key: 'style.title', label: '标题文字', type: 'text', ph: '留空则不显示' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 30, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xTitle', label: 'X 轴标题', type: 'text', ph: '留空则不显示' }, S.style.xTitle)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 8, max: 24, step: 0.5 }, S.style.axisTitleSize)
      + TK.field({ key: 'style.tickBold', label: '刻度加粗', type: 'switch' }, S.style.tickBold)
      + TK.field({ key: 'style.axisW', label: '轴线粗细', type: 'range', min: 0.3, max: 3, step: 0.1 }, S.style.axisW)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.tickOn', label: '刻度短线', type: 'switch',
        tip: '原卡片只有刻度数字、没有短横线。' }, S.style.tickOn)
      + '<div class="tk-hint" style="margin:2px 0 6px">X 轴默认从 0 起、档距按数据自动取整齐值；'
      + '两项都留空即全自动。</div>'
      + TK.field({ key: 'style.xMax', label: 'X 最大值', type: 'number', num: true, ph: '自动' }, S.style.xMax)
      + TK.field({ key: 'style.xStep', label: 'X 刻度间隔', type: 'number', num: true, ph: '自动' }, S.style.xStep)
      + TK.field({ key: 'style.gridOn', label: '显示网格', type: 'switch' }, S.style.gridOn)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.gridW', label: '网格粗细', type: 'range', min: 0.2, max: 3, step: 0.1 }, S.style.gridW))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="lh-preset">参数复原</button>'
    + '<button class="btn sm primary" id="lh-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：每个变量一个数值，一根横棒从 0 拉到该值，端点一个圆点。'
      + '柱子换成了线，墨少了一半，但「谁比谁长」这件事一点没丢——这就是棒棒糖图存在的理由。</p>'
    + '<p><b>为什么默认升序</b>：原卡片就是小的在上、大的在下，排完队梯度自然呈现，'
      + '哪几个变量挤在一起、哪里突然跳档，一眼就能看出来。要大的在上，'
      + '把「图表设置 → 排序」切成「数值降序」。</p>'
    + '<p><b>X 轴从 0 起</b>：棒的长度必须和数值成正比，所以轴不截断。'
      + '遇到极端值（比如示例里 G=125.4，是第二名 N=50 的两倍半）轴会被拉长，'
      + '其余条目挤在左侧——这是数据的真实形状，不是画错了。'
      + '真要去掉这种挤压，用对数轴或把它单列出来更合适。</p>'
    + '<p><b>刻度档距</b>：默认按数据自动取 2 / 2.5 / 5 / 10 这类整齐数，'
      + '要让每根棒刚好落在整数档上，就把「X 最大值」「X 刻度间隔」都填上（例如 0 与 10）。</p>'
    + '<p><b>颜色</b>：棒是浅紫、点是正红、点外一圈浅绿描边，都取自原卡片的实测像素；'
      + '三项都能改。投稿时通常把描边关掉（描边粗细拉到 0）变成纯色实心点更稳妥。</p>'
    + '<p><b>适用边界</b>：这张只画一个变量集合的一列数值，不分组、不做显著性标记。'
      + '要按多条通路/多个分组并排比较，请用「分组棒棒糖图」系列；'
      + '类别超过 40 个时左侧名字会太密，建议只保留前 N 名或改用横向条形图。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, num2) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:120px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (num2 ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, 4);
    const nRow = Math.min(rows.length - 1, 12);
    let h = '<div style="max-height:230px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr>'
      + '<tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + head.slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j >= 1 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '预览前 ' + nRow + ' 行 × ' + nCol + ' 列。</div>';
  }
  function renderGrid() {
    const el = view.querySelector('#lh-grid');
    const dims = view.querySelector('#lh-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = LOLH.parseRows(S.t1);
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
    try {
      ui.setPlot(LOLH.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    const ord = LOLH.order(d, S.style);
    const r = LOLH.xRange(d, S.style);
    const mode = S.style.order === 'desc' ? '数值降序' : S.style.order === 'file' ? '原表顺序' : '数值升序';
    ui.setChips('<span class="chip ok">变量 <b>' + d.n + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 ' + d.skipped + ' 行</span>' : '')
      + '<span class="chip">范围 ' + LOLH.fmt(d.vMin) + '~' + LOLH.fmt(d.vMax) + '</span>'
      + '<span class="chip">' + mode + '</span>');
    const first = ord[0], last = ord[ord.length - 1];
    ui.setStatus(d.n + ' 个变量，' + mode + '：' + first.name + ' ' + LOLH.fmtVal(first.v)
      + ' → ' + last.name + ' ' + LOLH.fmtVal(last.v)
      + '；X 轴 ' + LOLH.fmt(r.x0) + '–' + LOLH.fmt(r.x1) + '（步长 ' + LOLH.fmt(r.step) + '）。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#lh-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#lh-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/lolh/demo_data.json')).json();
      setT1(d.rows, '示例数据（A~T 20 个变量）');
      view.querySelector('#lh-msg').innerHTML = '示例数据：20 个变量（A~T），数值 11~125.4。'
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
  view.querySelector('#lh-pick').addEventListener('click', () => view.querySelector('#lhd-drop').click());
  view.querySelector('#lh-demo').addEventListener('click', loadDemo);
  view.querySelector('#lh-run').addEventListener('click', run);
  view.querySelector('#lh-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(LOLH.toCsv(S.data, S.style), 'lollipop_sorted_' + Tools.stamp() + '.csv');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#lh-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#lh-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.lolh.style', JSON.stringify(S.style));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null && v !== '') el.value = v;
      else if (v == null) el.value = '';
    });
    view.querySelectorAll('[data-for]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.for);
      el.textContent = v == null ? '' : v;
    });
  }

  Tools.dropzone(view.querySelector('#lhd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, () => paint());
  ui.onExport(() => 'lollipop_sorted_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.lolh.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
