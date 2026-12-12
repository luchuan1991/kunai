/* 基因差异表达散点图页面（科研作图 → 基础分析 / 散点图）
 *
 * 四页签：参数设置 / 上传数据 / 图形设置 / 说明（与原平台一致）。
 * 先设 log2FC 阈值与 TopN 基因数，再上传数据出图。
 */
Pages.tool_degrank = function (view, it) {
  const S = {
    t1: null, data: null,
    params: { threshold: 1, topN: 5 },
    style: Object.assign({}, DEG.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '基因差异表达散点图',
    sub: '按 log2FC 从大到小铺开：点大小看变化幅度，颜色看 p 值',
  });

  /* ---------------- 页签 1：参数设置 ---------------- */
  ui.pane('参数设置',
    '<div class="tk-sec" style="margin:2px 0 8px"><b>参数选择</b></div>'
    + TK.field({
      key: 'params.threshold', label: 'log2FC 阈值', type: 'number', num: true, step: 0.1, min: 0,
      tip: '在 y = ±阈值 处各画一条水平虚线，用来圈出「变化幅度够大」的区间。常用 1。',
    }, S.params.threshold)
    + TK.field({
      key: 'params.topN', label: 'topN 基因', type: 'number', num: true, step: 1, min: 0,
      tip: '取 |log2FC| 最大的 N 个基因标出基因名；0 表示不标。',
    }, S.params.topN)
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="dg-run">开始做图</button>'
    + '<button class="btn sm" id="dg-next">下一步</button></div>'
    + '<div class="tk-hint" id="dg-pmsg">先设阈值与 TopN，再上传数据。改完参数点「开始做图」即时重画。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="dg-name">文件名</label>'
    + '<input id="dg-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="dg-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="dg-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="dgd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">三列：基因 / log2FoldChange / pvalue。'
    + '程序自动按 log2FC 降序排，不用先排好。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="dg-dims" style="margin:0"></span></div>'
    + '<div id="dg-grid"></div>'
    + '<div class="tk-hint" id="dg-msg">一行一个基因；缺基因名或 log2FC 非数值的行会被跳过。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="dg-run2">上传并做图</button>'
    + '<button class="btn sm" id="dg-csv">导出数据表</button></div>');

  /* ---------------- 页签 3：图形设置（五组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({ key: 'style.labelSize', label: '坐标字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.geneLabelSize', label: '基因名字号', type: 'range', min: 4, max: 12, step: 0.5 }, S.style.geneLabelSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="dg-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('图形设置',
      TK.field({
        key: 'style.minR', label: '最小点半径', type: 'range', min: 1, max: 5, step: 0.2,
        tip: 'log2FC 接近 0 的点画多大（px）。',
      }, S.style.minR)
      + TK.field({
        key: 'style.maxR', label: '最大点半径', type: 'range', min: 4, max: 16, step: 0.5,
        tip: '|log2FC| 最大的点画多大（px）。',
      }, S.style.maxR)
      + TK.field({
        key: 'style.pointOpacity', label: '点透明度', type: 'range', min: 0.2, max: 1, step: 0.05,
        tip: '上千个基因时调低，重叠处才看得出密度。',
      }, S.style.pointOpacity)
      + TK.field({ key: 'style.grid', label: '显示网格', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: '如 value' }, S.style.ylab))
    + sec('图形颜色',
      TK.field({ key: 'style.negColor', label: '低 p 值颜色', type: 'color',
        tip: 'p 值最小的点用这个颜色（默认红）。' }, S.style.negColor)
      + TK.field({ key: 'style.posColor', label: '高 p 值颜色', type: 'color',
        tip: 'p 值最大的点用这个颜色（默认蓝）。' }, S.style.posColor)
      + TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 520 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="dg-preset">参数复原</button>'
    + '<button class="btn sm primary" id="dg-save">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：把所有基因按 log2FC 从大到小排开，横轴是<b>名次</b>（不是某个具体数值），'
      + '纵轴是它的 log2FC，于是整体铺成一条从高到低的 S 形曲线。'
      + '点越大表示 |log2FC| 越大（变化越剧烈），颜色表示 p 值（越红越显著）。</p>'
    + '<p><b>为什么横轴不标基因名</b>：几千个基因铺满一轴，标不下也读不清。'
      + '要认基因，看 TopN 标注的那几个 —— 它们取的是 |log2FC| 最大的 N 个，通常就在曲线两端的尾部。</p>'
    + '<p><b>数据格式</b>：三列，基因 / log2FoldChange / pvalue。程序自动按 log2FC 降序排，源表不必先排。'
      + '缺基因名或 log2FC 非数值的行跳过。</p>'
    + '<p><b>阈值的用法</b>：水平虚线画在 y = ±阈值，落在两条虚线之间的是「变化幅度不够大」的基因；'
      + '中间那条竖直虚线只是标出排序的中点，便于看出偏上调还是偏下调的基因更多。</p>'
    + '<p><b>注意</b>：这不是火山图。火山图横轴是 log2FC、纵轴是 -log10(p)，看的是「幅度 vs 显著性」二维分布；'
      + '这张的横轴只是名次，看的是<b>排序与幅度、显著性的对应</b>。要看显著性二维关系请用火山图卡片。</p>'
    + '<p><b>边界</b>：p 值跨好几个数量级时，颜色几乎都落在红端，这是数据本身如此；'
      + '若想让差异拉开，可先对 p 做 -log10 变换再看，但那就不是「p 值线性映射」的口径了。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, num) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:150px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (num ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows, nColMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 3);
    const nRow = Math.min(rows.length - 1, 12);
    let h = '<div style="max-height:230px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 12 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#dg-grid');
    const dims = view.querySelector('#dg-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1, 3);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = DEG.parseRows(S.t1);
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
      ui.setPlot(DEG.render(S.data, S.style, {
        threshold: S.params.threshold, topN: S.params.topN,
      }));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    const pass = d.items.filter((q) => Math.abs(q.lfc) >= S.params.threshold).length;
    ui.setChips('<span class="chip ok">基因 <b>' + d.items.length + '</b></span>'
      + '<span class="chip">|log2FC| ≥ ' + S.params.threshold + ' 的 <b>' + pass + '</b></span>'
      + '<span class="chip">log2FC <b>' + (Math.round(d.lfcMin * 100) / 100) + '~'
        + (Math.round(d.lfcMax * 100) / 100) + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.items.length + ' 个基因按 log2FC 降序排开；阈值 ±' + S.params.threshold
      + '，有 ' + pass + ' 个越过阈值；TopN 标 ' + S.params.topN + ' 个基因名。'
      + (d.skipped ? '跳过 ' + d.skipped + ' 行。' : ''));
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#dg-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#dg-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/degrank/demo_data.json')).json();
      setT1(d.rows, '示例数据（2538 个基因）');
      view.querySelector('#dg-msg').innerHTML = '示例数据：2538 个基因的 log2FC 与 p 值。'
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
  view.querySelector('#dg-pick').addEventListener('click', () => view.querySelector('#dgd-drop').click());
  view.querySelector('#dg-demo').addEventListener('click', loadDemo);
  view.querySelector('#dg-run').addEventListener('click', run);
  view.querySelector('#dg-run2').addEventListener('click', run);
  view.querySelector('#dg-next').addEventListener('click', () => {
    const tabs = view.querySelectorAll('.tk-tab');
    if (tabs && tabs[1]) tabs[1].click();
  });
  view.querySelector('#dg-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(DEG.toCsv(S.data), 'deg_ranked_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#dg-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#dg-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#dg-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#dg-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.degrank.style', JSON.stringify(S.style));
      localStorage.setItem('kunai.degrank.params', JSON.stringify(S.params));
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
    const b = view.querySelector('#dg-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#dgd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());

  ui.onExport(() => 'deg_ranked_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.degrank.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
      const sp = JSON.parse(localStorage.getItem('kunai.degrank.params') || 'null');
      if (sp && typeof sp === 'object') {
        S.params = Object.assign(S.params, sp);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
