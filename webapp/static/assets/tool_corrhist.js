/* 相关性柱状图（页面版）：原始表达矩阵 → 两两相关的 R 值频数分布
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 统计核心 webapp/static/tools/corrhist/corrhist_core.js（复用 corrheat 的两种系数）。
 */
Pages.tool_corrhist = function (view, it) {
  const S = {
    rows: null, data: null,
    params: { method: 'pearson' },
    style: Object.assign({}, CRH.DEFAULT_STYLE),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '物质两两相关的 R 值频数分布：横轴相关系数，纵轴频数，颜色由蓝经浅红到深红',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    TK.field({
      key: 'params.method', label: '相关性算法', type: 'select',
      tip: 'Pearson 量线性关系，要求近似正态、无强离群；Spearman 基于秩次，不要求正态、抗离群。',
      options: CRH.METHODS.map((m) => ({ v: m.id, t: m.name })),
    }, S.params.method)
    + '<div class="tk-note" id="crh-method-note"></div>'
    + '<div class="tk-field"><label for="crh-name">文件名</label>'
    + '<input id="crh-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="crh-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="crh-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-field"><label for="crh-recent">最近上传</label>'
    + '<select id="crh-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="crh-drop">把原始数据表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首行样本 ID，首列物质 ID；先复制到文本框再替换也可</span></div>'
    + '<div id="crh-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="crh-msg">样本数至少 5 个；整行全零的物质会被剔除。'
    + '相关由平台对每一行物质跨样本两两计算。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="crh-run">上传</button>'
    + '<button class="btn sm" id="crh-csv">导出频数表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.barWidth', label: '柱形宽度', type: 'range',
        min: 0.2, max: 1, step: 0.05,
        tip: '柱宽占组距的比例。1 表示柱与柱紧贴；0.8 左右会留出细缝，柱子多时更清楚。' }, S.style.barWidth)
      + TK.field({ key: 'style.binWidth', label: '组距（R 区间宽度）', type: 'number', num: true,
        tip: '默认 0.05，即 -1 ~ 1 分 40 箱。改成 0.1 变 20 箱，柱子更少更粗。' }, S.style.binWidth))
    + sec('图形配色方案',
      TK.field({ key: 'style.c1', label: '颜色1（负相关）', type: 'color' }, S.style.c1)
      + TK.field({ key: 'style.c2', label: '颜色2（中间值）', type: 'color' }, S.style.c2)
      + TK.field({ key: 'style.c3', label: '颜色3（正相关）', type: 'color' }, S.style.c3)
      + '<div class="tk-row"><button class="btn sm" id="crh-rand">随机配色</button>'
      + '<button class="btn sm" id="crh-reset">复位颜色</button></div>')
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '字体颜色', type: 'color' }, S.style.titleColor))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xTitle', label: 'X轴标题名', type: 'text' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y轴标题名', type: 'text' }, S.style.yTitle)
      + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.gridColor', label: '网格线颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.labelColor', label: '标签颜色', type: 'color' }, S.style.labelColor))
    + sec('图形大小',
      TK.field({ key: 'style.plotW', label: '绘图区宽度', type: 'range', min: 260, max: 720, step: 10 }, S.style.plotW)
      + TK.field({ key: 'style.plotH', label: '绘图区高度', type: 'range', min: 220, max: 560, step: 10 }, S.style.plotH)
      + TK.field({ key: 'style.background', label: '背景颜色', type: 'color' }, S.style.background))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="crh-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="crh-psave">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：把每一个物质（首列 ID）当成一行，跨样本（首行 ID）计算两两相关系数 r，'
    + '再把这些 r 做频数直方图。横轴是相关系数取值，纵轴是落在该区间内的 R 值个数；'
    + '颜色由蓝（负相关）经浅红（中间）到深红（正相关）过渡。</p>'
    + '<p><b>为什么要看分布而不是只看单个 r</b>：几十到几百个物质两两相关会产生上千个 r，'
    + '逐对看表格没有整体感。直方图能一眼看出整体是偏向强正相关、强负相关，'
    + '还是集中在 0 附近。两个样本组（如 A/B）造成的批次效应常会让分布出现明显的双峰。</p>'
    + '<p><b>输入格式</b>：首行是样本 ID，首列是物质 ID，中间是表达量/峰面积。'
    + '样本数至少 5 个；整行全零的物质不参与（全零行没有变异，算不出相关）。'
    + '支持 xlsx/xls/csv/txt，可拖拽，也可直接粘贴到文本框替换。</p>'
    + '<p><b>方法怎么选</b>：Pearson 量线性关系、对离群值敏感，适合近似正态的连续数据；'
    + 'Spearman 基于秩次、不要求正态，适合有序/等级数据或有明显离群的情况。'
    + '同一批数据两种方法给出的分布形状可能差很多，这种差异本身有信息量。</p>'
    + '<p><b>读图边界</b>：①这里没有做显著性筛选，弱相关也会被计入频数；'
    + '②大量物质两两相关会产生很多检验，若要做「显著富集」的判断请上 BH-FDR；'
    + '③r 的分布受样本量影响很大，n=5 时 r 很容易接近 ±1，不要据此认定强相关；'
    + '④相关不等于因果，也不代表直接调控关系。</p>'
    + '<p><b>示例数据</b>：50 个物质 × 6 个样本（A1–A3、B1–B3），Pearson 两两相关共 '
    + '<b>1225</b> 个 R 值，默认组距 0.05 分 40 箱，峰值 50（落在 −0.10~−0.05）。</p>'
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
    const el = view.querySelector('#crh-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。点「示例数据」或把表拖进来。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 7);
    let h = '<div style="max-height:236px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (_, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('')
      + '</tr><tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + (t[0] || []).slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 15).forEach((r, i) => {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 2) + '</th>'
        + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j > 0)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 ' + Math.min(14, t.length - 1) + ' 行 × 前 ' + nCol + ' 列。</div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function notes() {
    const el = view.querySelector('#crh-method-note');
    if (!el) return;
    const m = CRH.METHODS.find((x) => x.id === S.params.method);
    el.innerHTML = m ? '<b>' + TK.esc(m.id) + '</b>：' + TK.esc(m.note) : '';
  }

  let fitted = false;
  function fitCanvas() {
    if (fitted) return;
    const host = view.querySelector('#tk-plot');
    if (!host) return;
    const w = Math.floor(host.clientWidth || host.getBoundingClientRect().width || 0);
    if (w < 400) return;
    fitted = true;
    const pw = Math.max(300, Math.min(620, w - 90));
    S.style.plotW = pw;
    S.style.plotH = Math.round(pw * 0.74);
    ['plotW', 'plotH'].forEach((k) => {
      const el = view.querySelector('#f_style_' + k);
      if (el) el.value = S.style[k];
    });
  }

  function paint() {
    if (!S.data) return;
    fitCanvas();
    ui.setPlot(CRH.render(S.data, S.style));
    const h = CRH.hist(S.data, S.style.binWidth);
    ui.setChips('<span class="chip">物质 <b>' + S.data.nVar + '</b></span>'
      + '<span class="chip">样本 <b>' + S.data.samples.length + '</b></span>'
      + '<span class="chip ok">R 值 <b>' + S.data.nPairs + '</b></span>'
      + '<span class="chip">方法 <b>' + TK.esc(S.data.method) + '</b></span>'
      + '<span class="chip">组距 <b>' + h.bw + '</b> / ' + h.bins + ' 箱</span>');
    ui.setStatus('两两相关共 ' + S.data.nPairs + ' 个 R 值；峰值频数 ' + h.max
      + (S.data.zero.length ? '；已剔除全零物质 ' + S.data.zero.length + ' 个' : '')
      + '。悬停柱子可看区间与频数。');
  }

  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.data = CRH.compute(S.rows, S.params.method);
      paint();
    } catch (err) {
      console.error(err);
      S.data = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 2) throw new Error('至少要有表头和一行数据');
    S.rows = rows;
    const msg = view.querySelector('#crh-msg');
    if (msg) msg.innerHTML = '<b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 个物质 × ' + Math.max(0, (rows[0] || []).length - 1)
      + ' 个样本；样本数至少 5 个，全零行自动剔除。';
    const nameEl = view.querySelector('#crh-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/corrhist/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（50 个物质 × 6 个样本）');
      run();
    } catch (err) {
      Tools.toast('示例数据取不到：' + err.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      setTable(rows, file.name);
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#crh-pick').addEventListener('click', () => view.querySelector('#crh-drop').click());
  view.querySelector('#crh-demo').addEventListener('click', loadDemo);
  view.querySelector('#crh-run').addEventListener('click', run);
  view.querySelector('#crh-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download(CRH.toCsv(S.data, S.style.binWidth),
      'corr_hist_' + S.params.method + '_' + Tools.stamp() + '.csv');
  });

  const PALETTES = [
    ['#3B4CC0', '#F46C72', '#C00000'],
    ['#2166AC', '#F7F7F7', '#B2182B'],
    ['#313695', '#FFFFBF', '#A50026'],
    ['#2C7FB8', '#FFFFCC', '#D95F0E'],
    ['#1A9850', '#FFFFBF', '#D73027'],
  ];
  function syncColorInputs() {
    ['c1', 'c2', 'c3'].forEach((k) => {
      const el = view.querySelector('#f_style_' + k);
      if (el) el.value = S.style[k];
    });
  }
  view.querySelector('#crh-rand').addEventListener('click', () => {
    let k = Math.floor(Math.random() * PALETTES.length);
    const cur = PALETTES.findIndex((p) => p[0] === S.style.c1);
    if (k === cur) k = (k + 1) % PALETTES.length;
    const p = PALETTES[k];
    S.style.c1 = p[0]; S.style.c2 = p[1]; S.style.c3 = p[2];
    syncColorInputs();
    if (S.data) paint();
  });
  view.querySelector('#crh-reset').addEventListener('click', () => {
    S.style.c1 = CRH.DEFAULT_STYLE.c1;
    S.style.c2 = CRH.DEFAULT_STYLE.c2;
    S.style.c3 = CRH.DEFAULT_STYLE.c3;
    syncColorInputs();
    if (S.data) paint();
  });
  view.querySelector('#crh-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, CRH.DEFAULT_STYLE);
    S.params = { method: 'pearson' };
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    fitted = false;
    notes();
    if (S.rows) run();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#crh-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.corrhist', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#crh-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#crh-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });

  ui.bind(S, (path) => {
    if (path === 'params.method') { notes(); if (S.rows) run(); return; }
    if (S.data) paint();
  });

  ui.onExport(() => 'corr_hist_' + S.params.method + '_' + Tools.stamp());

  (async function init() {
    notes();
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.corrhist') || 'null');
      if (saved) {
        if (saved.style) S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        view.querySelectorAll('[data-bind]').forEach((el) => {
          const v = TK.getPath(S, el.dataset.bind);
          if (el.type === 'checkbox') el.checked = !!v;
          else if (v != null) el.value = v;
          else el.value = '';
        });
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
