/* 分组点棒图页面（科研作图 → 基础分析 / 点线图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图卡片分六组：图表设置 / 标题设置 / X轴设置 / Y轴设置 / 图例设置 / 图形大小。
 */
Pages.tool_dotstick = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, GDS.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '分组点棒图',
    sub: '横轴 DA 得分，细棒从 0 连到点；点大小看 log2 代谢物数，颜色看通路分类',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">四列：通路名 / 通路分类 / DA Score / log2(Annotated metabolites)。'
    + '一行一条通路，点大小按 log2、颜色按分类。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">按数据行序自上而下排，同分类自然连成一段。</div>'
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
    sec('图表设置',
      TK.field({
        key: 'style.stickWidth', label: '棒线粗细', type: 'range', min: 0.3, max: 3, step: 0.1,
        tip: '从 0 连到点的细棒宽度。条目多时细一点更清爽。',
      }, S.style.stickWidth)
      + TK.field({
        key: 'style.minR', label: '最小点半径', type: 'range', min: 1, max: 6, step: 0.2,
        tip: 'log2 最小的点画多大（px）。',
      }, S.style.minR)
      + TK.field({
        key: 'style.maxR', label: '最大点半径', type: 'range', min: 4, max: 16, step: 0.5,
        tip: 'log2 最大的点画多大（px）。',
      }, S.style.maxR)
      + TK.field({
        key: 'style.pointOpacity', label: '点透明度', type: 'range', min: 0.3, max: 1, step: 0.05,
      }, S.style.pointOpacity)
      + TK.field({ key: 'style.grid', label: '显示网格', type: 'switch' }, S.style.grid))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="ds-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('X轴设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: '如 DA Score' }, S.style.xlab)
      + TK.field({ key: 'style.xlabSize', label: 'X 标题字号', type: 'range', min: 8, max: 18, step: 0.5 }, S.style.xlabSize)
      + TK.field({
        key: 'style.axisTicks', label: 'X 刻度数量', type: 'range', min: 3, max: 10, step: 1,
      }, S.style.axisTicks)
      + TK.field({ key: 'style.labelSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.labelSize))
    + sec('Y轴设置',
      TK.field({
        key: 'style.pathLabelSize', label: '通路名字号', type: 'range', min: 4.5, max: 12, step: 0.2,
        tip: '右侧通路名的字号。条目多（>40）时建议 6 左右。',
      }, S.style.pathLabelSize))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        tip: '按通路分类着色。',
        options: Object.keys(GDS.PALETTE_NAMES).map((k) => ({ v: k, t: GDS.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 520 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：每条通路一行，横轴是它的 <b>DA 得分</b>（方向与强度），'
      + '细棒从 0 连到点上，一眼看出偏正还是偏负、偏多强；'
      + '点的大小表示这条通路里 <b>log2(注释到的代谢物数)</b>，颜色是它所属的<b>通路大类</b>。</p>'
    + '<p><b>数据格式</b>：四列，通路名 / 通路分类 / DA Score / log2(Annotated metabolites)。'
      + '一行一条通路；通路名缺失或 DA Score 非数字的行整行跳过。</p>'
    + '<p><b>读图口径</b>：DA 得分是「差异丰度得分」，正值表示该通路整体上调、负值下调，'
      + '绝对值越大偏得越多。它衡量的是通路内代谢物的整体偏移方向，'
      + '<b>不是</b>显著性 p 值，不能当检验结论读。</p>'
    + '<p><b>为什么通路名放右边</b>：通路名普遍很长（如 Glycolysis/Gluconeogenesis），'
      + '放左侧会把图挤到右边、还容易和点重叠；放右侧并用分类色，名字与点同色，对应关系更直接。</p>'
    + '<p><b>边界</b>：点大小的比较只在同一张图内成立（不同图的半径映射不同）；'
      + '同分类的点连成一段只反映排序，不代表统计上的聚类。</p>'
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
    const nCol = Math.min(head.length, nColMax || 4);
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
    const el = view.querySelector('#ds-grid');
    const dims = view.querySelector('#ds-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1, 4);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = GDS.parseRows(S.t1);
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
      ui.setPlot(GDS.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">通路 <b>' + d.items.length + '</b></span>'
      + '<span class="chip">分类 <b>' + d.cats.length + '</b></span>'
      + '<span class="chip">DA <b>' + (Math.round(d.daMin * 100) / 100) + '~'
        + (Math.round(d.daMax * 100) / 100) + '</b></span>'
      + (isFinite(d.log2Min) ? '<span class="chip">log2 <b>' + d.log2Min + '~' + d.log2Max + '</b></span>' : '')
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.items.length + ' 条通路、' + d.cats.length + ' 个分类；'
      + '点大小按 log2 映射，颜色按分类，棒线从 0 起。'
      + (d.skipped ? '跳过 ' + d.skipped + ' 行（缺通路名或 DA 非数值）。' : ''));
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#ds-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#ds-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/dotstick/demo_data.json')).json();
      setT1(d.rows, '示例数据（57 条 KEGG 通路，9 个分类）');
      view.querySelector('#ds-msg').innerHTML = '示例数据：57 条通路、9 个通路大类。'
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
    Tools.download(GDS.toCsv(S.data), 'pathway_dotstick_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#ds-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#ds-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ds-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ds-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.dotstick.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#ds-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#dsd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());

  ui.onExport(() => 'pathway_dotstick_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.dotstick.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
