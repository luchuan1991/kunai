/* 分组棒棒糖图·排序（Nature）页面
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片五组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 * 数据：A=分组名、B=X 类别、C=数值；X 默认按数值升序重排，负值朝下画。
 */
Pages.tool_lolgrp = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, LOLG.DEFAULT_STYLE) };
  const ui = TK.shell(view, {
    title: it.name || '分组棒棒糖图·排序',
    sub: '3 列 分组/X/数值：每个类别一根细棒从 0 拉到该值，端点一个同色圆点，X 按数值升序排',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="lg-name">文件名</label>'
    + '<input id="lg-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="lg-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="lg-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="lgd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">三列：A=分组名（如 type1）、B=X 类别（如 A / E）、'
    + 'C=数值（可正可负）。首行是列名。X 的顺序由数值决定，不用自己排。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="lg-dims" style="margin:0"></span></div>'
    + '<div id="lg-grid"></div>'
    + '<div class="tk-hint" id="lg-msg">三列数据：分组 + X + 数值。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="lg-run">上传</button>'
    + '<button class="btn sm" id="lg-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({ key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times New Roman' },
          { v: 'Microsoft YaHei', t: '微软雅黑' }] }, S.style.font)
      + TK.field({ key: 'style.baseSize', label: '刻度字号', type: 'range', min: 8, max: 22, step: 0.5,
        tip: 'Y 刻度数字与 X 类别名共用这个字号；改大后左侧留白会自动加宽。' }, S.style.baseSize)
      + TK.field({ key: 'style.labelColor', label: '刻度颜色', type: 'color' }, S.style.labelColor)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 8, max: 24, step: 0.5 }, S.style.axisTitleSize)
      + TK.field({ key: 'style.axisTitleColor', label: '轴标题颜色', type: 'color' }, S.style.axisTitleColor))
    + sec('标题设置',
      TK.field({ key: 'style.titleOn', label: '显示标题', type: 'switch',
        tip: '原卡片没有标题，默认关闭。' }, S.style.titleOn)
      + TK.field({ key: 'style.title', label: '标题文字', type: 'text', ph: '留空则不显示' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 30, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold))
    + sec('图形设置',
      TK.field({ key: 'style.xOrder', label: 'X 排序', type: 'select',
        options: [{ v: 'value', t: '按数值升序（原卡片）' }, { v: 'table', t: '按原表顺序' }] }, S.style.xOrder)
      + TK.field({ key: 'style.groupOrder', label: '分组顺序', type: 'select',
        options: [{ v: 'name', t: '按名称（原卡片）' }, { v: 'first', t: '按首次出现' }] }, S.style.groupOrder)
      + TK.field({ key: 'style.stemW', label: '棒棒粗细', type: 'range', min: 0.4, max: 6, step: 0.2 }, S.style.stemW)
      + TK.field({ key: 'style.dotR', label: '圆点大小', type: 'range', min: 1.5, max: 14, step: 0.5 }, S.style.dotR)
      + TK.field({ key: 'style.dotStrokeW', label: '圆点描边', type: 'range', min: 0, max: 2.5, step: 0.25,
        tip: '0 = 实心点（原卡片）。' }, S.style.dotStrokeW)
      + TK.field({ key: 'style.dotStroke', label: '描边颜色', type: 'color' }, S.style.dotStroke)
      + TK.field({ key: 'style.gridOn', label: '显示网格', type: 'switch' }, S.style.gridOn)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.borderOn', label: '面板边框', type: 'switch',
        tip: '四边全框（原卡片）；关掉只剩左侧与下方两条轴线。' }, S.style.borderOn)
      + TK.field({ key: 'style.axisColor', label: '边框颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.axisW', label: '边框粗细', type: 'range', min: 0.3, max: 3, step: 0.1 }, S.style.axisW)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text', ph: '留空则不显示' }, S.style.yTitle)
      + TK.field({ key: 'style.xTitle', label: 'X 轴标题', type: 'text', ph: '留空则不显示' }, S.style.xTitle)
      + '<div class="tk-hint" style="margin:2px 0 6px">Y 范围默认 −10~25、步长 5（与原卡片一致）；'
      + '任一项留空即按数据自动取整齐档。</div>'
      + TK.field({ key: 'style.yMin', label: 'Y 最小值', type: 'number', num: true, ph: '自动' }, S.style.yMin)
      + TK.field({ key: 'style.yMax', label: 'Y 最大值', type: 'number', num: true, ph: '自动' }, S.style.yMax)
      + TK.field({ key: 'style.yStep', label: 'Y 刻度间隔', type: 'number', num: true, ph: '自动' }, S.style.yStep)
      + TK.field({ key: 'style.legendOn', label: '显示图例', type: 'switch' }, S.style.legendOn)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 8, max: 22, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.legendColor', label: '图例文字颜色', type: 'color' }, S.style.legendColor))
    + sec('图形颜色',
      '<div class="tk-hint" style="margin:0 0 6px">每个分组一个色块，改完立即重画；'
      + '同一分组的棒棒与圆点一起变。</div>'
      + '<div id="lg-list"><div class="tk-hint" style="padding:6px">载入数据后这里列出各分组颜色。</div></div>'
      + '<div class="tk-row" style="margin:6px 0 10px">'
      + '<button class="btn sm" id="lg-reset" style="flex:1">恢复默认配色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 340 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 260 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="lg-preset">参数复原</button>'
    + '<button class="btn sm primary" id="lg-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：每个 X（图中是 A~T 这些编号，换成基因、物种、通路名也一样）'
      + '一个数值，一根竖直细棒从 0 拉到该值，端点一个实心圆点，颜色表示它属于哪个分组。'
      + '因为棒子站在 0 上，正负方向一眼就分得开——这也是它比柱状图更省墨的原因。</p>'
    + '<p><b>X 为什么是这句顺序</b>：默认按<b>数值升序</b>重排（原卡片就是这样：最左 −9 的 E，'
      + '最右 20 的 A），排序后整体的上升趋势就很直观。要按自己的表序画，'
      + '把「图形设置 → X 排序」切成「按原表顺序」。</p>'
    + '<p><b>负值与零</b>：负值朝下画，长度就是绝对值；数值正好 0 的类别没有棒、只留一个点'
      + '（示例里的 I）。读图时看的是端点的<b>位置</b>，不是棒长。</p>'
    + '<p><b>Y 轴</b>：默认固定 −10~25、每 5 一格，与原卡片一致（数据只到 −9 和 20，'
      + '所以上下都留了余量）。换了自己的数据后如果点超出去，会被面板边框裁掉——'
      + '这时把「Y 最小值／最大值」清空，或填新的范围即可。</p>'
    + '<p><b>版式</b>：白底、四边全框、只有横向主网格、不画刻度线，图例是圆点+文字横排在下方正中。'
      + '这套是 ggplot 里 theme_bw 的常见样式，投稿时不需要再改。</p>'
    + '<p><b>适用边界</b>：类别多（>40）时 X 名字会挤，建议横过来画或只标部分类别；'
      + '同一类别下要画多个分组的值，请用分组柱状图而不是这张。'
      + '图里只有数值本身，不含显著性标记。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, num2) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:110px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (num2 ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, 5);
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
        + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j > 1 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '预览前 ' + nRow + ' 行 × ' + nCol + ' 列。</div>';
  }
  function renderGrid() {
    const el = view.querySelector('#lg-grid');
    const dims = view.querySelector('#lg-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* 逐组配色 */
  function renderColorList() {
    const host = view.querySelector('#lg-list');
    if (!host) return;
    if (!S.data) {
      host.innerHTML = '<div class="tk-hint" style="padding:6px">载入数据后这里列出各分组颜色。</div>';
      return;
    }
    const ord = LOLG.order(S.data, S.style);
    host.innerHTML = ord.groups.map((g, i) => {
      const c = LOLG.colorOf(g, i, S.style);
      const cnt = S.data.items.filter((p) => p.g === g).length;
      return '<div class="tk-field"><span><label>' + TK.esc(g) + '</label>'
        + '<i class="tk-tip" data-tip="' + cnt + ' 个类别" title="' + cnt + ' 个类别">?</i></span>'
        + '<input class="tk-color" type="color" data-g="' + TK.esc(g) + '" value="' + TK.esc(c) + '"></div>';
    }).join('');
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = LOLG.parseRows(S.t1);
      renderColorList();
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
      ui.setPlot(LOLG.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    const ord = LOLG.order(d, S.style);
    const yR = LOLG.yRange(d, S.style);
    ui.setChips('<span class="chip ok">条目 <b>' + d.n + '</b></span>'
      + '<span class="chip">分组 ' + ord.groups.length + '</span>'
      + '<span class="chip">范围 ' + LOLG.fmt(d.vMin) + '~' + LOLG.fmt(d.vMax) + '</span>'
      + '<span class="chip">' + (S.style.xOrder === 'table' ? '原表顺序' : '按值升序') + '</span>');
    const first = ord.items[0], last = ord.items[ord.items.length - 1];
    ui.setStatus(d.n + ' 个类别、' + ord.groups.length + ' 个分组（' + ord.groups.join(' / ') + '）；'
      + 'X ' + (S.style.xOrder === 'table' ? '按原表顺序' : '按数值升序')
      + '：' + first.x + ' ' + LOLG.fmtVal(first.v) + ' → ' + last.x + ' ' + LOLG.fmtVal(last.v)
      + '；Y 轴 ' + LOLG.fmt(yR.y0) + '–' + LOLG.fmt(yR.y1) + '（步长 ' + LOLG.fmt(yR.step) + '）。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#lg-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#lg-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/lolgrp/demo_data.json')).json();
      setT1(d.rows, '示例数据（A~T 20 个类别）');
      view.querySelector('#lg-msg').innerHTML = '示例数据：3 个分组（type1/2/3）× 20 个类别，'
        + '数值 −9~20。换自己的数据点「选择文件」或直接拖进来。';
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
  view.querySelector('#lg-pick').addEventListener('click', () => view.querySelector('#lgd-drop').click());
  view.querySelector('#lg-demo').addEventListener('click', loadDemo);
  view.querySelector('#lg-run').addEventListener('click', run);
  view.querySelector('#lg-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(LOLG.toCsv(S.data, S.style), 'group_lollipop_sorted_' + Tools.stamp() + '.csv');
  });
  view.addEventListener('input', (e) => {
    const el = e.target;
    if (!el || !el.dataset || !el.dataset.g) return;
    S.style.colors = S.style.colors || {};
    S.style.colors[el.dataset.g] = el.value;
    if (S.data) paint();
  });
  view.querySelector('#lg-reset').addEventListener('click', () => {
    S.style.colors = {};
    renderColorList();
    if (S.data) paint();
    Tools.toast('已恢复默认配色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#lg-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorList();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#lg-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.lolgrp.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#lgd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, () => {
    /* 排序或分组顺序变了，配色清单要跟着重排 */
    renderColorList();
    paint();
  });
  ui.onExport(() => 'group_lollipop_sorted_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.lolgrp.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
