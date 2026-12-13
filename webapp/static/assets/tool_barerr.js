/* 误差柱状图 页面（数据作图 → 误差柱状图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片四组：图表设置 / 标题设置 / 坐标轴设置 / 图形大小。
 * 数据：宽表（首行组名、每列一组、每行一次重复）或长表（A 组名 / B 数值）。
 */
Pages.tool_barerr = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, BARERR.DEFAULT_STYLE) };
  S.style.layout = 'auto';   /* 数据排布不是画图参数，但跟参数一起存，方便下次照旧 */
  const ui = TK.shell(view, {
    title: it.name || '误差柱状图',
    sub: '柱高是组内均值、误差棒是变异范围；标准差 / 标准误 / 95% 置信区间 / 全距可切换',
  });

  const ERR_OPTS = [
    { v: 'sd', t: '标准差 SD' },
    { v: 'se', t: '标准误 SEM' },
    { v: 'ci', t: '95% 置信区间' },
    { v: 'range', t: '全距 min~max' },
    { v: 'none', t: '不画误差棒' },
  ];

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    TK.field({ key: 'style.err', label: '误差', type: 'select', options: ERR_OPTS,
      tip: '原卡片用的是标准差（样本标准差，n−1 分母）：meta1 均值 2.906、棒上端 4.114，'
        + '差 1.208 正是 SD；换成 SEM 会短到 0.697。' }, S.style.err)
    + TK.field({ key: 'style.layout', label: '数据排布', type: 'select',
      options: [{ v: 'auto', t: '自动识别' }, { v: 'wide', t: '宽表：每列一组' },
        { v: 'long', t: '长表：A 组名 B 数值' }],
      tip: '宽表首行是组名、下面每行一次重复（原卡片就是这样）；长表是同组多行竖向堆叠。'
        + '自动识别按列数与首行是否文字判断，识别错了就手动切。' }, S.style.layout)
    + '<div class="tk-field" style="display:block"><label for="be-name">文件名</label>'
    + '<input id="be-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="be-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="be-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="be-drop" style="margin-top:8px">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">宽表：首行 meta1…meta6，下面每行一次重复；'
    + '长表：A 列组名、B 列数值。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="be-dims" style="margin:0"></span></div>'
    + '<div id="be-grid"></div>'
    + '<div class="tk-hint" id="be-msg">一行一次重复。每组至少 2 次重复才谈得上误差。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="be-run">上传</button>'
    + '<button class="btn sm" id="be-csv">导出统计表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.errMul', label: '误差倍率', type: 'range', min: 0, max: 3, step: 0.05,
        tip: '1 是原样。写 2SD 就把棒放大一倍；调到 0 等于把误差棒收成柱顶一点。' }, S.style.errMul)
      + TK.field({ key: 'style.barRatio', label: '柱宽比例', type: 'range', min: 0.2, max: 1, step: 0.005,
        tip: '柱宽 ÷ 类目间距。原卡片实测 0.687（柱 65px / 间距 94.7px）。' }, S.style.barRatio)
      + TK.field({ key: 'style.barColor', label: '柱体颜色', type: 'color',
        tip: '原卡片实测 #add8fa。' }, S.style.barColor)
      + TK.field({ key: 'style.barAlpha', label: '柱体透明度', type: 'range', min: 0.2, max: 1, step: 0.05 }, S.style.barAlpha)
      + TK.field({ key: 'style.barStrokeOn', label: '柱体描边', type: 'switch',
        tip: '原卡片没有描边，柱子是纯色块。' }, S.style.barStrokeOn)
      + TK.field({ key: 'style.barStroke', label: '描边颜色', type: 'color' }, S.style.barStroke)
      + TK.field({ key: 'style.barStrokeW', label: '描边粗细', type: 'range', min: 0.3, max: 3, step: 0.1 }, S.style.barStrokeW)
      + TK.field({ key: 'style.errColor', label: '误差棒颜色', type: 'color',
        tip: '原卡片实测 #7cc0f6，比柱体深一档，压在柱子上仍看得清。' }, S.style.errColor)
      + TK.field({ key: 'style.errW', label: '误差棒线宽', type: 'range', min: 0.4, max: 4, step: 0.1 }, S.style.errW)
      + TK.field({ key: 'style.capOn', label: '端帽', type: 'switch' }, S.style.capOn)
      + TK.field({ key: 'style.capW', label: '端帽宽度', type: 'range', min: 0, max: 60, step: 1,
        tip: '原卡片实测 20px（柱宽 65px），换成这里的画布约 23。' }, S.style.capW)
      + TK.field({ key: 'style.capT', label: '端帽粗细', type: 'range', min: 0.4, max: 4, step: 0.1 }, S.style.capT)
      + TK.field({ key: 'style.valOn', label: '标出均值', type: 'switch',
        tip: '在误差棒上端上方写均值，原卡片没有。' }, S.style.valOn)
      + TK.field({ key: 'style.valDec', label: '数值小数位', type: 'range', min: 0, max: 4, step: 1 }, S.style.valDec))
    + sec('标题设置',
      TK.field({ key: 'style.titleOn', label: '显示标题', type: 'switch',
        tip: '原卡片标题在页面顶部，图上没有标题，所以默认关闭。' }, S.style.titleOn)
      + TK.field({ key: 'style.title', label: '标题文字', type: 'text', ph: '留空则不显示' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 28, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold)
      + TK.field({ key: 'style.xTitle', label: 'X 轴标题', type: 'text', ph: '留空则不显示' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text', ph: '留空则不显示' }, S.style.yTitle)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 8, max: 24, step: 0.5 }, S.style.axisTitleSize)
      + TK.field({ key: 'style.axisTitleColor', label: '轴标题颜色', type: 'color' }, S.style.axisTitleColor))
    + sec('坐标轴设置',
      '<div class="tk-hint" style="margin:2px 0 8px">原卡片 Y 轴 0~5、步长 1 —— 最高上端 4.114，'
      + '留 15% 余量后取整档。三项留空即自动。</div>'
      + TK.field({ key: 'style.yMin', label: 'Y 最小值', type: 'number', num: true, ph: '自动' }, S.style.yMin)
      + TK.field({ key: 'style.yMax', label: 'Y 最大值', type: 'number', num: true, ph: '自动' }, S.style.yMax)
      + TK.field({ key: 'style.yStep', label: 'Y 刻度间隔', type: 'number', num: true, ph: '自动' }, S.style.yStep)
      + TK.field({ key: 'style.headroom', label: '轴顶余量', type: 'range', min: 0, max: 0.5, step: 0.01,
        tip: '自动轴时，最高误差棒上端再往上留多少比例。原卡片 0.15。' }, S.style.headroom)
      + TK.field({ key: 'style.baseSize', label: '刻度字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.baseSize)
      + TK.field({ key: 'style.tickWeight', label: '刻度字重', type: 'select',
        options: [{ v: '', t: '常规（原卡片）' }, { v: '600', t: '半粗' }, { v: '700', t: '加粗' }] }, S.style.tickWeight)
      + TK.field({ key: 'style.tickColor', label: '刻度颜色', type: 'color' }, S.style.tickColor)
      + TK.field({ key: 'style.gridOn', label: '显示网格', type: 'switch' }, S.style.gridOn)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color',
        tip: '原卡片是淡蓝灰 #e3e8f2，只有横线、没有竖线。' }, S.style.gridColor)
      + TK.field({ key: 'style.gridW', label: '网格粗细', type: 'range', min: 0.3, max: 3, step: 0.1 }, S.style.gridW)
      + TK.field({ key: 'style.axisOn', label: '显示轴线', type: 'switch',
        tip: '原卡片只画左、下两条浅灰线，没有上边框和右边框。' }, S.style.axisOn)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.axisW', label: '轴线粗细', type: 'range', min: 0.4, max: 3, step: 0.1 }, S.style.axisW)
      + TK.field({ key: 'style.tickLen', label: '刻度线长', type: 'range', min: 0, max: 12, step: 0.5 }, S.style.tickLen))
    + sec('图形大小',
      '<div class="tk-hint" style="margin:2px 0 8px">按设计稿 780×820 等比缩放，改宽高只影响输出尺寸，不改版式。</div>'
      + TK.field({ key: 'style.width', label: '画布宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '画布高', type: 'number', num: true, step: 20, min: 320 }, S.style.height)
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="be-preset">参数复原</button>'
    + '<button class="btn sm primary" id="be-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：一个组一根柱，柱高是组内所有重复的 <b>均值</b>；'
      + '误差棒从「均值 − 误差」画到「均值 + 误差」，反映这批重复数据的离散程度。'
      + '柱子回答「典型值是多少」，误差棒回答「这个典型值有多稳」，两者必须一起看。</p>'
    + '<p><b>原卡片用的是标准差</b>：meta1 的三个重复是 1.810 / 2.707 / 4.201，'
      + '均值 2.906、样本标准差 1.208，误差棒上端 4.114 —— 和原卡片悬浮框里的 '
      + '「Bar 2.906 / Error 4.114」完全对上。若改成标准误，同一批数据只有 0.697，'
      + '棒会短一半，读图的人会误以为数据很一致。<b>口径换了必须在图注里写清楚</b>。</p>'
    + '<p><b>SD / SEM / 95%CI 什么时候用</b>：想描述「这批数据本身有多散」，用 SD；'
      + '想描述「均值这个估计有多不确定」，用 SEM；想让「两组均值是否重叠」直接对应统计检验，用 95%CI'
      + '（按 t 分布算，n 越少越宽）。SD 不随样本量变小，SEM 和 CI 会，这是它们最容易被混用的地方。</p>'
    + '<p><b>Y 轴为什么顶到 5</b>：最高上端是 4.114，先乘 1.15 留出余量得 4.73，再取整档就是 0~5、步长 1。'
      + '所以最高的误差棒离轴顶还有一小段，是刻意留白，不是没画满。要贴紧就在坐标轴设置里手填最大值。</p>'
    + '<p><b>数据怎么放</b>：宽表首行是组名、每列一组、每一行是一次重复（原卡片就是 6 列 × 3 行）；'
      + '长表是 A 列组名、B 列数值，同组多行竖向堆叠，各组重复次数可以不等。'
      + '两者都能用，识别错了在「数据排布」里手动切。</p>'
    + '<p><b>什么时候别用</b>：每组只有 1 次重复时没有 SD 可言，柱高就是一个孤立的数，'
      + '应改画条形图；组内明显双峰或长尾时，均值 ± SD 会把形态藏掉，改箱线图或云雨图；'
      + '组数超过 15 个时柱宽会细到看不清，横过来做条形图更合适。</p>'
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
    const nCol = Math.min(head.length, 7);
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
        + rows[i].slice(0, nCol).map((v, j) => cell(v, false, typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '预览前 ' + nRow + ' 行 × ' + nCol + ' 列。</div>';
  }
  function renderGrid() {
    const el = view.querySelector('#be-grid');
    const dims = view.querySelector('#be-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 计算与出图 ---------------- */
  const layoutNow = () => {
    const el = view.querySelector('[data-bind="style.layout"]');
    return el && el.value ? el.value : 'auto';
  };

  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = BARERR.parseRows(S.t1, layoutNow());
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  const ERR_NAME = { sd: '标准差 SD', se: '标准误 SEM', ci: '95% 置信区间', range: '全距', none: '不画' };

  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(BARERR.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    const ax = BARERR.axisOf(d, S.style);
    const f = (v) => BARERR.fmt(v);
    const mul = +S.style.errMul > 0 ? +S.style.errMul : 1;
    let hiMax = 0, loMin = 0;
    d.groups.forEach((g) => {
      const e = BARERR.errOf(g, S.style.err, mul);
      if (e.hi > hiMax) hiMax = e.hi;
      if (e.lo < loMin) loMin = e.lo;
    });
    const chips = ['<span class="chip ok">组 <b>' + d.n + '</b></span>'];
    chips.push('<span class="chip">' + (d.repMin === d.rep ? (d.rep + ' 次重复') : (d.repMin + '~' + d.rep + ' 次重复')) + '</span>');
    chips.push('<span class="chip">' + TK.esc(ERR_NAME[S.style.err] || S.style.err) + '</span>');
    if (d.skipped) chips.push('<span class="chip">跳过 ' + d.skipped + ' 行</span>');
    ui.setChips(chips.join(''));

    const vs = d.groups.map((g) => g.mean);
    let msg = d.n + ' 组' + (d.skipped ? '（跳过 ' + d.skipped + ' 行）' : '')
      + '；均值 ' + f(Math.min.apply(null, vs)) + '–' + f(Math.max.apply(null, vs))
      + '；误差 ' + (ERR_NAME[S.style.err] || S.style.err) + (mul !== 1 ? '×' + mul : '')
      + '，上端最高 ' + f(hiMax) + (loMin < 0 ? '、下端最低 ' + f(loMin) : '')
      + '；Y 轴 ' + f(ax.min) + '–' + f(ax.max) + '（步长 ' + f(ax.step) + '）';
    if (d.warn) msg += '；' + d.warn;
    ui.setStatus(msg);
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#be-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#be-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/barerr/demo_data.json')).json();
      setT1(d.rows, '示例数据（6 组 × 3 次重复）');
      view.querySelector('#be-msg').innerHTML = '示例数据：meta1~meta6 各 3 次重复，均值 0.857~2.906。'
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
  view.querySelector('#be-pick').addEventListener('click', () => view.querySelector('#be-drop').click());
  view.querySelector('#be-demo').addEventListener('click', loadDemo);
  view.querySelector('#be-run').addEventListener('click', run);
  view.querySelector('#be-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(BARERR.toCsv(S.data, S.style), 'barerr_' + Tools.stamp() + '.csv');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#be-preset').addEventListener('click', () => {
    const lay = layoutNow();
    S.style = Object.assign(JSON.parse(JSON.stringify(PRESET)), { layout: lay });
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#be-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.barerr.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#be-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, (path) => {
    if (path === 'style.layout' && S.t1) { run(); return; }
    paint();
  });
  ui.onExport(() => 'barerr_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.barerr.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
