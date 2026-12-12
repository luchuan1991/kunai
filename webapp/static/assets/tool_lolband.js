/* 分组棒棒糖图·色带 页面（科研作图 → 棒棒糖图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片五组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 * 数据：A=分组名、B=条目名、C=数值；同组条目在左侧共用一条竖向色带。
 */
Pages.tool_lolband = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, LOLB.DEFAULT_STYLE) };
  const ui = TK.shell(view, {
    title: it.name || '分组棒棒糖图',
    sub: '3 列 分组/条目/数值：横向棒棒糖 + 左侧分组色带，一个通路一组，不靠图例也能看出归属',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="lb-name">文件名</label>'
    + '<input id="lb-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="lb-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="lb-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="lbd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">三列：A=分组名（如 WB / SubA）、B=条目名、C=数值。'
    + '分组名相同的行在左侧共用一条色带。首行是列名。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="lb-dims" style="margin:0"></span></div>'
    + '<div id="lb-grid"></div>'
    + '<div class="tk-hint" id="lb-msg">三列数据：分组 + 条目名 + 数值。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="lb-run">上传</button>'
    + '<button class="btn sm" id="lb-csv">导出数据表</button></div>');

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
      + TK.field({ key: 'style.baseSize', label: '标签字号', type: 'range', min: 7, max: 16, step: 0.5,
        tip: '左侧条目名与底部刻度数字共用这个字号；改大后左侧留白会自动加宽。' }, S.style.baseSize)
      + TK.field({ key: 'style.labelBold', label: '条目名加粗', type: 'switch' }, S.style.labelBold)
      + TK.field({ key: 'style.textColor', label: '文字颜色', type: 'color' }, S.style.textColor))
    + sec('标题设置',
      TK.field({ key: 'style.titleOn', label: '显示标题', type: 'switch' }, S.style.titleOn)
      + TK.field({ key: 'style.title', label: '标题文字', type: 'text', ph: '留空则不显示' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold))
    + sec('图形设置',
      TK.field({ key: 'style.stemW', label: '棒棒粗细', type: 'range', min: 0.5, max: 6, step: 0.5 }, S.style.stemW)
      + TK.field({ key: 'style.dotR', label: '圆点大小', type: 'range', min: 2, max: 12, step: 0.5 }, S.style.dotR)
      + TK.field({ key: 'style.dotStrokeW', label: '圆点描边', type: 'range', min: 0, max: 3, step: 0.25,
        tip: '0 = 无描边（原卡片就是实心点）；加白描边可以让重叠时更清楚。' }, S.style.dotStrokeW)
      + TK.field({ key: 'style.dotStroke', label: '描边颜色', type: 'color' }, S.style.dotStroke)
      + TK.field({ key: 'style.bandOn', label: '分组色带', type: 'switch',
        tip: '关掉后只剩彩色棒棒糖，和普通棒棒糖图一样。' }, S.style.bandOn)
      + TK.field({ key: 'style.bandW', label: '色带宽度', type: 'range', min: 0, max: 60, step: 2 }, S.style.bandW)
      + TK.field({ key: 'style.gridOn', label: '显示网格', type: 'switch' }, S.style.gridOn)
      + TK.field({ key: 'style.gridX', label: '纵向网格', type: 'switch' }, S.style.gridX)
      + TK.field({ key: 'style.gridY', label: '横向网格', type: 'switch' }, S.style.gridY)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.valueLabelOn', label: '数值标签', type: 'switch',
        tip: '在圆点右侧标出数值；条目多时会显得挤。' }, S.style.valueLabelOn)
      + TK.field({ key: 'style.xTitle', label: 'X 轴标题', type: 'text', ph: '留空则不显示' }, S.style.xTitle)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 8, max: 22, step: 0.5 }, S.style.axisTitleSize)
      + TK.field({ key: 'style.tickOn', label: '刻度线', type: 'switch',
        tip: '原卡片没有短刻线，只有数字；需要时才打开。' }, S.style.tickOn)
      + TK.field({ key: 'style.order', label: '排序方式', type: 'select',
        options: [{ v: 'file', t: '按原表顺序' }, { v: 'value-desc', t: '按数值降序' },
          { v: 'value-asc', t: '按数值升序' }] }, S.style.order)
      + '<div class="tk-hint" style="margin:2px 0 6px">轴范围留空 = 自动：从 0 起，按 4–7 段挑整齐步长。</div>'
      + TK.field({ key: 'style.xMax', label: 'X 最大值', type: 'number', num: true, ph: '自动' }, S.style.xMax)
      + TK.field({ key: 'style.xStep', label: 'X 刻度间隔', type: 'number', num: true, ph: '自动' }, S.style.xStep))
    + sec('图形颜色',
      '<div class="tk-hint" style="margin:0 0 6px">每个分组一个色块，改完立即重画；'
      + '棒棒、圆点、左侧色带同时跟随。</div>'
      + '<div id="lb-list"><div class="tk-hint" style="padding:6px">载入数据后这里列出各分组颜色。</div></div>'
      + '<div class="tk-row" style="margin:6px 0 10px">'
      + '<button class="btn sm" id="lb-reset" style="flex:1">恢复默认配色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 320 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 220,
        tip: '条目多时把高调大，行距才会松开；默认 660 装 35 行。' }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="lb-preset">参数复原</button>'
    + '<button class="btn sm primary" id="lb-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：排名类数据的横向棒棒糖。每行一根细线从 0 拉到数值，'
      + '端点一个同色圆点；行按分组聚在一起，左侧那条竖色带就是分组标签，'
      + '所以不需要图例也能看出"哪几行是一组"。</p>'
    + '<p><b>左色带怎么画的</b>：色带从绘图区左边界一直铺到数值 0 的位置，逐行填色，'
      + '同一分组自然连成一整块。换排序方式后如果同组被拆开，色带会跟着断开——这是对的行为，'
      + '说明该组不再连续。</p>'
    + '<p><b>轴范围</b>：默认从 0 起，自动在 2 / 2.5 / 3 / 5 / 10 这类整齐步长里挑一个，'
      + '让刻度落在 4–7 段（示例数据最大 16.98，向上补到 18、步长 3，就是 0/3/6/…/18）。'
      + '想固定，就在「图形设置」里填 X 最大值和 X 刻度间隔；填了就完全按填的来。</p>'
    + '<p><b>配色</b>：前五色取自原卡片的实测像素（WB 灰、SubA 黄绿、SubC 天蓝、SubD 墨绿、PSG 藕粉），'
      + '之后按调色板循环。「图形颜色」里可逐组改，改完棒棒、圆点、色带三处同时变。</p>'
    + '<p><b>适用边界</b>：棒棒糖适合"一条通路一个分数"这种一维强度排名，'
      + '不适合要同时比多个指标（那用分组柱或气泡）；'
      + '数值为 0 或负数的行会照画（线缩到 0 / 反向到左边），但排名解释要自己留意。'
      + '图里展示的是数值本身，不是显著性，做统计结论请另附检验结果。</p>'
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
        + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '预览前 ' + nRow + ' 行 × ' + nCol + ' 列。</div>';
  }
  function renderGrid() {
    const el = view.querySelector('#lb-grid');
    const dims = view.querySelector('#lb-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* 逐组配色 */
  function renderColorList() {
    const host = view.querySelector('#lb-list');
    if (!host) return;
    if (!S.data) {
      host.innerHTML = '<div class="tk-hint" style="padding:6px">载入数据后这里列出各分组颜色。</div>';
      return;
    }
    host.innerHTML = S.data.groups.map((g, i) => {
      const c = LOLB.colorOf(g.name, i, S.style);
      return '<div class="tk-field"><span><label>' + TK.esc(g.name) + '</label>'
        + '<i class="tk-tip" data-tip="' + g.n + ' 个条目" title="' + g.n + ' 个条目">?</i></span>'
        + '<input class="tk-color" type="color" data-g="' + TK.esc(g.name) + '" value="' + TK.esc(c) + '"></div>';
    }).join('');
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = LOLB.parseRows(S.t1);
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
      ui.setPlot(LOLB.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    const biggest = d.groups.slice().sort((a, b) => b.n - a.n)[0];
    ui.setChips('<span class="chip ok">条目 <b>' + d.n + '</b></span>'
      + '<span class="chip">分组 ' + d.groups.length + '</span>'
      + '<span class="chip">最大组 ' + TK.esc(biggest.name) + ' ' + biggest.n + '</span>'
      + '<span class="chip">最大 ' + LOLB.fmtVal(d.vMax) + '</span>');
    const st = S.style;
    const stepTxt = st.xStep != null && st.xStep !== '' ? ('步长 ' + LOLB.fmt(+st.xStep))
      : '步长自动';
    ui.setStatus(d.groups.length + ' 个分组、' + d.n + ' 个条目；X 轴 0–'
      + (st.xMax != null && st.xMax !== '' ? LOLB.fmt(+st.xMax) : '自动') + '，' + stepTxt
      + (d.skipped ? '；跳过 ' + d.skipped + ' 行无数值的行' : '') + '。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#lb-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#lb-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/lolband/demo_data.json')).json();
      setT1(d.rows, '示例数据（KEGG 通路，5 组）');
      view.querySelector('#lb-msg').innerHTML = '示例数据：35 条 KEGG 通路，5 个分组（WB / SubA / SubC / SubD / PSG）。'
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
  view.querySelector('#lb-pick').addEventListener('click', () => view.querySelector('#lbd-drop').click());
  view.querySelector('#lb-demo').addEventListener('click', loadDemo);
  view.querySelector('#lb-run').addEventListener('click', run);
  view.querySelector('#lb-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(LOLB.toCsv(S.data, S.style), 'group_lollipop_' + Tools.stamp() + '.csv');
  });
  /* 逐组改色：容器是动态生成的，用事件委托 */
  view.addEventListener('input', (e) => {
    const el = e.target;
    if (!el || !el.dataset || !el.dataset.g) return;
    S.style.colors = S.style.colors || {};
    S.style.colors[el.dataset.g] = el.value;
    if (S.data) paint();
  });
  view.querySelector('#lb-reset').addEventListener('click', () => {
    S.style.colors = {};
    renderColorList();
    if (S.data) paint();
    Tools.toast('已恢复默认配色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#lb-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorList();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#lb-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.lolband.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#lbd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, paint);
  ui.onExport(() => 'group_lollipop_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.lolband.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
