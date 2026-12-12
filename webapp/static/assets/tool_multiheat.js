/* 多组热图（页面版）：一表多面板，按第一行表头切分数据集
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 数据只有一张表（双行表头：数据集 + 条件），列按面板切开后各自成块。
 */
Pages.tool_multiheat = function (view, it) {
  const S = {
    rows: null, data: null,
    params: { annoPalette: 'cns' },
    style: Object.assign({}, MH.DEFAULT_STYLE),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '按第一行表头切成多个并排热图，共享物质行、各自列，条件色条逐列着色',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="mh-name">文件名</label>'
    + '<input id="mh-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="mh-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="mh-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-field"><label for="mh-recent">最近上传</label>'
    + '<select id="mh-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="mh-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首行数据集、次行条件；首列为物质 ID</span></div>'
    + '<div id="mh-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="mh-msg">数据：第 1 行分组 ID（器官/数据集），第 2 行样本 ID（条件），'
    + '第 1 列物质 ID，中间为 FPKM / 标准化值 / logFC，NA 填 0。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="mh-run">上传</button>'
    + '<button class="btn sm" id="mh-csv">导出整理表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.showBorder', label: '边框', type: 'switch' }, S.style.showBorder)
      + TK.field({ key: 'style.borderColor', label: '边框颜色', type: 'color' }, S.style.borderColor)
      + TK.field({
        key: 'style.showValue', label: '填充表达数值', type: 'switch',
        tip: '默认关。格子只有 15px 宽，两位小数塞进去会挤成一团；'
          + '真要标数值，先把「格子宽」加到 28 以上再开。',
      }, S.style.showValue)
      + TK.field({ key: 'style.valueSize', label: '数值字号', type: 'range', min: 3, max: 9, step: 0.5 }, S.style.valueSize)
      + TK.field({
        key: 'style.splitLine', label: '分界线', type: 'switch',
        tip: '在「条件族」变化处（WD → Rev）画一条竖虚线，把干预段与回退段隔开。'
          + '族名取样本名的第一个词，所以 Ctrl / KO、WT / OE 这类命名同样适用。',
      }, S.style.splitLine)
      + TK.field({ key: 'style.splitColor', label: '分界线颜色', type: 'color' }, S.style.splitColor)
      + TK.field({
        key: 'style.showAnno', label: '条件色条', type: 'switch',
        tip: '热图上方那条按条件着色的小条。关掉后列只剩竖排文字，图更干净但少了快速对齐的抓手。',
      }, S.style.showAnno))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画总标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '字体颜色', type: 'color' }, S.style.titleColor)
      + TK.field({
        key: 'style.showPanelTitle', label: '显示面板标题', type: 'switch',
        tip: '每个小热图上方的器官/数据集名。关掉后只能靠列标签区分，一般不要关。',
      }, S.style.showPanelTitle)
      + TK.field({ key: 'style.panelTitleSize', label: '面板标题字号', type: 'range', min: 8, max: 20, step: 1 }, S.style.panelTitleSize))
    + sec('坐标轴设置',
      '<div class="tk-sec" style="margin:2px 0 6px"><b>标签样式</b></div>'
      + TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' },
          { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({
        key: 'style.colLabelSize', label: '列标签字号', type: 'range', min: 4, max: 12, step: 0.5,
        tip: '竖排的样本/条件名。五个条件时 7 号够用；条件多（>8）或名字长时降到 6。',
      }, S.style.colLabelSize)
      + TK.field({ key: 'style.showColLabel', label: '显示列标签', type: 'switch' }, S.style.showColLabel)
      + TK.field({
        key: 'style.rowNameSize', label: '行名字号', type: 'range', min: 4, max: 14, step: 0.5,
        tip: '最右侧物质名。行多（>50）时降到 6 左右，否则相邻名字会叠。',
      }, S.style.rowNameSize)
      + TK.field({ key: 'style.showRowName', label: '显示行名', type: 'switch' }, S.style.showRowName)
      + TK.field({
        key: 'style.rowNameRainbow', label: '行名彩色', type: 'switch',
        tip: '原平台的行名是彩色的（很可能对应基因功能分类），但输入表里没有分类列。'
          + '本页开启后按行序循环取色，仅作视觉区分，不代表任何生物学分组——'
          + '正式投稿建议保持黑色，除非图注能说清每种颜色是什么。',
      }, S.style.rowNameRainbow))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({
        key: 'style.legendTitle', label: '图例标题', type: 'text',
        tip: '写清颜色代表什么：log(FC) / z-score / 标准化表达量。',
      }, S.style.legendTitle)
      + TK.field({ key: 'style.legendSize', label: '字号选择', type: 'range', min: 5, max: 12, step: 0.5 }, S.style.legendSize)
      + TK.field({
        key: 'style.zMax', label: '色标上限（空=自动）', type: 'number', num: true, step: 0.1, ph: '自动',
        tip: '留空：取 max|数值|，极值超过 90 分位 1.8 倍时按 90 分位截断（状态栏报几格超出）。'
          + '手填：多张图统一色标时用。',
      }, '')
      + TK.field({
        key: 'style.zMin', label: '色标下限（空=自动）', type: 'number', num: true, step: 0.1, ph: '自动',
      }, ''))
    + sec('图形颜色',
      TK.field({ key: 'style.low', label: '低（负值端）', type: 'color' }, S.style.low)
      + TK.field({ key: 'style.mid', label: '中（0）', type: 'color' }, S.style.mid)
      + TK.field({ key: 'style.high', label: '高（正值端）', type: 'color' }, S.style.high)
      + TK.field({
        key: 'params.annoPalette', label: '条件配色', type: 'select',
        tip: '条件色条用的色板。CNS 是原平台那套（WD 三个橙黄阶、Rev 两个绿阶）；'
          + '灰度用于黑白印刷。',
        options: [{ v: 'cns', t: 'CNS（原平台：橙黄 + 绿）' }, { v: 'cool', t: '冷调' },
          { v: 'warm', t: '暖调' }, { v: 'gray', t: '灰度（黑白印刷）' }],
      }, 'cns')
      + '<div class="tk-row"><button class="btn sm" id="mh-rand">随机配色</button>'
      + '<button class="btn sm" id="mh-reset">复位</button></div>')
    + sec('图形大小',
      TK.field({
        key: 'style.cellW', label: '格子宽', type: 'range', min: 6, max: 60, step: 1,
        tip: '单列宽度。15 是原平台的密度；想让格子更方正就调到 18–20，整图会变宽。',
      }, S.style.cellW)
      + TK.field({
        key: 'style.cellH', label: '格子高', type: 'range', min: 6, max: 60, step: 1,
        tip: '单行高度。行多时不要超过 16，否则整图过高、缩到 A4 后文字全糊。',
      }, S.style.cellH)
      + TK.field({
        key: 'style.gap', label: '面板间距', type: 'range', min: 0, max: 80, step: 2,
        tip: '相邻两个小热图之间的空白。太小会看成一张连续热图，太大又浪费版面。',
      }, S.style.gap)
      + TK.field({ key: 'style.annoH', label: '色条高度', type: 'range', min: 3, max: 16, step: 1 }, S.style.annoH))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="mh-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="mh-psave">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：同一批物质（基因）在多个数据集里的表达变化，一个数据集一个小热图并排。'
    + '本例是 Nature Metabolism Figure 4e 的数据：7 个器官 × 5 个条件（WD 3/4/6 mo. 与 Rev 1/3 mo.），'
    + '格子是 log(FC)。看的是「同一行在七个面板里颜色怎么变」——比如 Uba52 在最下面一行，'
    + 'Vis AT / Sc AT 面板明显偏红，脑、心、肺则偏蓝，这就是文献里说的器官特异脆弱性。</p>'
    + '<p><b>为什么按第一行表头切</b>：热图并排的前提是「每块的数据集不同、行相同」。'
    + '所以第一行是切分依据（器官），第二行是块内列序（条件）。'
    + '两块之间的间距、每块自己的标题和色条，都是为了让人横着扫的时候不串行。</p>'
    + '<p><b>色条与分界线</b>：色条按第二行表头逐列上色，同一条件在所有面板里同色，'
    + '这样横着扫能确认「我看的是同一个时间点」。分界线画在条件族变化处（WD → Rev），'
    + '族名取样本名的第一个词，所以 Ctrl/KO、WT/OE 这类命名也适用；族内的时间点变化不画线。</p>'
    + '<p><b>NA 的处理</b>：矩阵里的 NA / 空值一律按 0（与平台口径一致）。'
    + '代价是「没有检出」与「没有差异」在图上同色，写图注时必须说明。</p>'
    + '<p><b>色标</b>：默认取 max|数值|，极值超过 90 分位 1.8 倍时按 90 分位截断并在状态栏报「几格超出」。'
    + '本例最大 1.67（Dbp 在某个器官的强上调），不截断会让绝大多数格子发白。'
    + '要跟原图对齐可把上下限手填 ±0.5。</p>'
    + '<p><b>行名为什么默认黑色</b>：原平台的行名是彩色的，但那大概率对应基因功能分类，'
    + '而输入表只有「数据集 + 条件 + 数值」三部分，没有分类列。本页提供「行名彩色」开关，'
    + '开启后按行序循环取色，<b>只是视觉区分，不代表任何生物学分组</b>——'
    + '除非图注能说清每种颜色是什么，否则投稿时建议保持黑色。</p>'
    + '<p><b>常见错法</b>：①把第一行写成样本名、第二行写成器官，图会切成 35 个单列面板；'
    + '②各器官的条件数不一致（比如某器官缺 Rev 3m），面板宽度会不一样，属正常，但要在图注说明缺了哪个；'
    + '③这张图不做任何统计检验，别在正文写「显著上调」，要给 p 值请用差异分析卡片。</p>'
    + '<p><b>方法学出处</b>：Nature Metabolism 原文 Figure 4e（单细胞转录谱的器官特异性脆弱性）；'
    + '配色沿用平台的蓝–白–橙红发散序列。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = '';
    i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function renderGrid() {
    const el = view.querySelector('#mh-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。点「示例数据」或把表拖进来。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 8);
    let h = '<div style="max-height:250px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (_, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('')
      + '</tr>';
    /* 前两行是表头，底色加深以示区别 */
    [0, 1].forEach((r) => {
      if (!t[r]) return;
      h += '<tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">' + (r + 1) + '</th>'
        + Array.from({ length: nCol }, (_, j) => cell(t[r][j], true)).join('') + '</tr>';
    });
    h += '</thead><tbody>';
    t.slice(2, 14).forEach((r, i) => {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 3) + '</th>'
        + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j > 0)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '前两行是表头（第 1 行数据集、第 2 行条件）；只预览前 12 个物质 × 前 ' + nCol + ' 列。</div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  const PAL_ANNO = {
    cns: ['#FABA39', '#F18916', '#E9521A', '#68B65F', '#0A8637'],
    cool: ['#E3EEF7', '#BBD7EC', '#8CBFDF', '#5A9CCB', '#2E6E9E', '#1B4A6B'],
    warm: ['#FDE0C3', '#F8C08A', '#F29E5C', '#E8734A', '#C94B37', '#A3302A'],
    gray: ['#EDEDED', '#CFCFCF', '#AFAFAF', '#8A8A8A', '#5F5F5F'],
  };

  function styleAll() {
    const pal = PAL_ANNO[S.params ? S.params.annoPalette : 'cns'] || PAL_ANNO.cns;
    return Object.assign({}, S.style, { annoColors: pal });
  }

  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.data = MH.parse(S.rows);
      fitCanvas();
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  /* 首次出图按绘图区宽度反算格子宽：35 列铺在 600px 里，若保持 15px 格子，
   * 整图会被浏览器等比缩小到 0.76，7 号字的列标签就糊了。宁可格子窄一点、
   * 文字按原大渲染。用户手动改过格子宽/间距后就不再自动算。 */
  let fitted = false;
  function fitCanvas() {
    if (fitted || !S.data) return;
    const host = view.querySelector('#tk-plot');
    if (!host) return;
    const w = Math.floor(host.clientWidth || host.getBoundingClientRect().width || 0);
    if (w < 320) return;
    fitted = true;
    const d = S.data;
    const pad = 10;
    const rowNameW = S.style.showRowName
      ? Math.max.apply(null, d.genes.map((g) => MH.textW(g, S.style.rowNameSize))) + 12 : 0;
    const legendW = S.style.showLegend ? 34 : 0;
    const solve = (gap) => Math.floor((w - 6 - pad * 2 - rowNameW - legendW - gap * (d.panels.length - 1)) / d.nCol);
    let cw = solve(S.style.gap);
    if (cw < 11) {
      S.style.gap = 12;
      cw = solve(12);
    }
    S.style.cellW = Math.max(9, Math.min(30, cw));
    ['cellW', 'gap'].forEach((k) => {
      const el = view.querySelector('#f_style_' + k);
      if (el) el.value = S.style[k];
    });
  }

  function paint() {
    if (!S.data) return;
    const d = S.data;
    const st = styleAll();
    ui.setPlot(MH.render(d, st));
    const blank = (x) => x == null || x === '' || x === 'null';
    const auto = blank(S.style.zMax);
    const zMax = auto ? MH.autoZMax(d) : Number(S.style.zMax);
    let over = 0;
    if (auto && zMax < d.absMax - 1e-9) {
      d.mat.forEach((row) => row.forEach((v) => { if (Math.abs(v) > zMax + 1e-9) over += 1; }));
    }
    ui.setChips('<span class="chip ok">数据集 <b>' + d.panels.length + '</b></span>'
      + '<span class="chip">物质 <b>' + d.nRow + '</b></span>'
      + '<span class="chip">样本 <b>' + d.nCol + '</b></span>'
      + '<span class="chip">条件 <b>' + d.subNames.length + '</b></span>'
      + '<span class="chip">色标 <b>±' + zMax.toFixed(2) + '</b></span>');
    ui.setStatus('面板：' + d.panels.map((p) => p.name + '(' + p.cols.length + ')').join(' · ')
      + (d.twoLevel ? '' : '；只读到一级表头，整表作为一个面板')
      + (over ? '；色标按 90% 分位截断，' + over + ' 格超出（最大 |值| = ' + d.absMax.toFixed(2) + '）' : ''));
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    S.rows = rows;
    view.querySelector('#mh-msg').innerHTML = '<b>' + TK.esc(label) + '</b>：'
      + Math.max(0, rows.length - 2) + ' 个物质 × ' + Math.max(0, (rows[0] || []).length - 1) + ' 个样本。';
    const nameEl = view.querySelector('#mh-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/multiheat/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（Nature Metab. 7 器官 × 5 条件）');
      run();
    } catch (err) {
      Tools.toast('示例数据取不到：' + err.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      setTable(rows, file.name);
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#mh-pick').addEventListener('click', () => view.querySelector('#mh-drop').click());
  view.querySelector('#mh-demo').addEventListener('click', loadDemo);
  view.querySelector('#mh-run').addEventListener('click', run);
  view.querySelector('#mh-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download(MH.toCsv(S.data), 'multi_heat_' + Tools.stamp() + '.csv');
  });

  const PALETTES = [
    ['#2F55A4', '#FFFFFF', '#E4572E'],
    ['#2166AC', '#F7F7F7', '#B2182B'],
    ['#313695', '#FFFFBF', '#A50026'],
    ['#0B6E99', '#FFFFFF', '#D1495B'],
    ['#1A9850', '#FFFFBF', '#D73027'],
  ];
  function syncColorInputs() {
    ['low', 'mid', 'high'].forEach((key) => {
      const el = view.querySelector('#f_style_' + key);
      if (el) el.value = S.style[key];
    });
  }
  view.querySelector('#mh-rand').addEventListener('click', () => {
    let k = Math.floor(Math.random() * PALETTES.length);
    const cur = PALETTES.findIndex((p) => p[0] === S.style.low);
    if (k === cur) k = (k + 1) % PALETTES.length;
    const p = PALETTES[k];
    S.style.low = p[0]; S.style.mid = p[1]; S.style.high = p[2];
    syncColorInputs();
    paint();
  });
  view.querySelector('#mh-reset').addEventListener('click', () => {
    S.style.low = MH.DEFAULT_STYLE.low;
    S.style.mid = MH.DEFAULT_STYLE.mid;
    S.style.high = MH.DEFAULT_STYLE.high;
    syncColorInputs();
    paint();
  });
  view.querySelector('#mh-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, MH.DEFAULT_STYLE);
    if (S.params) S.params.annoPalette = 'cns';
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    fitted = false;
    if (S.data) { fitCanvas(); paint(); }
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#mh-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.multiheat', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  Tools.dropzone(view.querySelector('#mh-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#mh-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });


  ui.bind(S, (path) => {
    if (path === 'params.annoPalette') { paint(); return; }
    if (S.data) paint();
  });

  ui.onExport(() => 'multi_heatmap_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.multiheat') || 'null');
      if (saved) {
        if (saved.style) S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        view.querySelectorAll('[data-bind]').forEach((el) => {
          const v = TK.getPath(S, el.dataset.bind);
          if (el.type === 'checkbox') el.checked = !!v;
          else if (v != null) el.value = v;
        });
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
