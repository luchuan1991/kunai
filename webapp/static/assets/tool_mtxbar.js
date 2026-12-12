/* 批量矩阵条形图页面（科研作图 → 基础分析 / 条形）
 *
 * 长表：Group / Cluster / 若干条件列；每个 (Group, Cluster) 一根 100% 横条，
 * 一列一个 Group，底部共用刻度参考。
 */
Pages.tool_mtxbar = function (view, it) {
  const S = {
    t1: null, data: null, label: '',
    style: Object.assign({}, MTXB.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '批量矩阵条形图',
    sub: '一列一个分组、一行一根 100% 横条：多指标 × 多子群一次的构成对比',
  });

  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="mx-name" class="tk-input" readonly placeholder="请输入内容"'
    + ' style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0">'
    + '<button class="btn sm primary" id="mx-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="mx-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="mx-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">5 列：Group（分面列）/ Cluster（面内行）/ '
    + '若干个条件列（Adjacent、Normal、Tumor…）。</span></div>'
    + '<div class="tk-hint" id="mx-dims" style="margin:6px 0 4px">未载入</div>'
    + '<div id="mx-grid"></div>'
    + '<div class="tk-hint" id="mx-msg">每组可以有不同数量的 Cluster；值全 0 的行跳过并报数。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="mx-run">上传</button>'
    + '<button class="btn sm" id="mx-csv">导出数据表</button></div>');

  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({ key: 'style.headerSize', label: '组名字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.headerSize)
      + TK.field({ key: 'style.labelSize', label: '行名字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.xTitle', label: '轴标题', type: 'text', ph: '如 Percentage' }, S.style.xTitle))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 9, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('图形设置',
      TK.field({ key: 'style.barWidth', label: '条宽', type: 'range', min: 0.3, max: 1, step: 0.02 }, S.style.barWidth)
      + TK.field({ key: 'style.barHeight', label: '条高', type: 'range', min: 0.15, max: 0.95, step: 0.02 }, S.style.barHeight)
      + TK.field({ key: 'style.whiteEdge', label: '段间分隔线宽', type: 'range', min: 0, max: 3, step: 0.1 }, S.style.whiteEdge)
      + TK.field({ key: 'style.showValue', label: '段内写百分比', type: 'switch' }, S.style.showValue)
      + TK.field({ key: 'style.thinCut', label: '写字最小段宽', type: 'range', min: 10, max: 60, step: 1 }, S.style.thinCut)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.axisColor', label: '轴与文字颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 300 }, S.style.height))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(MTXB.PALETTE_NAMES).map((k) => ({ v: k, t: MTXB.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="mx-colors" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 10px"><button class="btn sm" id="mx-random">随机变色</button></div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="mx-preset">参数复原</button>'
    + '<button class="btn sm primary" id="mx-save">参数保存</button></div>');

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>它解决什么</b>：多指标（细胞类群）× 多子群（cluster）× 多条件（组织来源）三向交叉时，'
      + '一张矩阵图就能横向比「同一类群里各 cluster 的组织构成」、纵向比「跨类群的整体倾向」。</p>'
    + '<p><b>每列行数可以不同</b>：示例里 Fibroblast 有 8 个 cluster、Lymphocyte 有 9 个，'
      + '本卡不强求对齐成一张网格（强行对齐会造出「第 3 行是同一件事」的错觉），'
      + '而是每列按自己的 cluster 数均分高度。</p>'
    + '<p><b>刻度</b>：每列底部各有一条 0–100% 轴，短刻度画在每列上，数字只写第一列 —— 每列都是一个独立的 100%。</p>'
    + '<p><b>口径</b>：每个 (Group, Cluster) 独立归一到 100%，分母是该格的合计；'
      + '所以不同格的段长只能比占比，不能比绝对量。</p>'
    + '</div>');

  const letter = (i) => String.fromCharCode(65 + i);
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:80px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 6);
    const nRow = Math.min(rows.length - 1, 10);
    let h = '<div style="max-height:190px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v == null ? '' : v, j > 1 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 10 行。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#mx-grid');
    const dims = view.querySelector('#mx-dims');
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    if (el) el.innerHTML = gridOf(S.t1);
  }

  function renderColorRows() {
    const box = view.querySelector('#mx-colors');
    if (!box) return;
    if (!S.data) { box.innerHTML = '<div class="tk-hint">载入数据后，这里按条件逐个给取色器。</div>'; return; }
    const pal = MTXB.PALETTES[S.style.palette] || MTXB.PALETTES.original;
    box.innerHTML = S.data.conds.map((c, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:2px 0">'
      + '<label style="margin:0;font-size:11px">' + TK.esc(c) + '</label>'
      + '<input type="color" data-ci="' + i + '" value="'
      + ((S.style.colors && S.style.colors[i]) || pal.colors[i % pal.colors.length]) + '" '
      + 'style="width:52px;height:22px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff"></div>').join('');
    box.querySelectorAll('input[data-ci]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[+el.dataset.ci] = el.value;
        paint();
      });
    });
  }

  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = MTXB.parse(S.t1);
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
      ui.setPlot(MTXB.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const counts = d.groups.map((g) => d.clusters.filter((c) => d.cells.has(g + '\u0001' + c)).length);
    ui.setChips('<span class="chip ok">分面 <b>' + d.nGroups + '</b></span>'
      + '<span class="chip">条 <b>' + d.cells.size + '</b></span>'
      + '<span class="chip">条件 <b>' + d.conds.length + '</b></span>'
      + '<span class="chip">最多行 <b>' + Math.max.apply(null, counts) + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nGroups + ' 个分面（' + d.groups.map((g, i) => g + ' ' + counts[i]).join('、')
      + '），共 ' + d.cells.size + ' 根 100% 横条，按 ' + d.conds.join(' / ') + ' 三个条件归一到 100%。'
      + '每列底部各有一条 0–100% 轴。用时 ' + ms + ' ms。');
  }

  function setTable(rows, label) {
    S.t1 = rows; S.label = label;
    const nameEl = view.querySelector('#mx-name');
    if (nameEl) nameEl.value = label;
    const msg = view.querySelector('#mx-msg');
    if (msg) {
      msg.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
        + Math.max(0, (rows[0] || []).length) + ' 列。';
    }
    renderGrid();
    run();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/mtxbar/demo_data.json')).json();
      setTable(d.rows, '示例数据（5 类群 × 39 个 cluster × 3 条件）');
      const msg = view.querySelector('#mx-msg');
      if (msg) msg.innerHTML = '示例与卡片同源：5 个细胞类群共 39 个 cluster（各列行数不同），'
        + '每个 cluster 由 Adjacent / Normal / Tumor 三个组织来源构成，逐行归一到 100%。';
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      setTable(rows, file.name);
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  view.querySelector('#mx-pick').addEventListener('click', () => view.querySelector('#mx-drop').click());
  view.querySelector('#mx-demo').addEventListener('click', loadDemo);
  view.querySelector('#mx-run').addEventListener('click', run);
  view.querySelector('#mx-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(MTXB.toCsv(S.data), 'matrix_bar_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#mx-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 170);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    S.style.colors = (S.data ? S.data.conds : []).map(rnd);
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已随机换色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#mx-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#mx-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.matrix_bar.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#mx-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, () => { paint(); if (S.data) renderColorRows(); });
  ui.onExport(() => 'matrix_bar_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.matrix_bar.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
