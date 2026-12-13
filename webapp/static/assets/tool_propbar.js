/* 比例柱状图页面（数据作图 → 基础分析 / 柱状）
 *
 * 长表：Group / type / R1、R2…；每个 (Group, R) 一根归一到 1.0 的堆叠柱。
 */
Pages.tool_propbar = function (view, it) {
  const S = {
    t1: null, data: null, label: '',
    style: Object.assign({}, PPB.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '比例柱状图',
    sub: '每组几根柱、每根都归一到 1.0：只比 KO/WT 的构成，不携带绝对量',
  });

  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="pb-name" class="tk-input" readonly placeholder="请输入内容"'
    + ' style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0">'
    + '<button class="btn sm primary" id="pb-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="pb-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="pb-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第 1 列 Group、第 2 列 type（KO/WT…）、'
    + '第 3 列起是 R1 / R2 这类重复列。</span></div>'
    + '<div class="tk-hint" id="pb-dims" style="margin:6px 0 4px">未载入</div>'
    + '<div id="pb-grid"></div>'
    + '<div class="tk-hint" id="pb-msg">每根柱按自身合计归一到 1.0；全 0 的格不出柱。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="pb-run">上传</button>'
    + '<button class="btn sm" id="pb-csv">导出数据表</button></div>');

  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({ key: 'style.labelSize', label: '组名字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.seriesMarkSize', label: 'R 标记字号', type: 'range', min: 5, max: 12, step: 0.5 }, S.style.seriesMarkSize)
      + TK.field({ key: 'style.yTitle', label: '纵轴标题', type: 'text', ph: '如 fraction' }, S.style.yTitle))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 9, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('图形设置',
      TK.field({
        key: 'style.seriesMode', label: '画哪些重复', type: 'select',
        options: [{ v: 'both', t: '全部（R1、R2 并排）' }, { v: 'first', t: '只画第一列（R1）' }, { v: 'second', t: '只画最后一列' }],
      }, S.style.seriesMode)
      + TK.field({ key: 'style.barWidth', label: '柱宽', type: 'range', min: 0.2, max: 1, step: 0.02 }, S.style.barWidth)
      + TK.field({ key: 'style.pairGap', label: '组内间隙', type: 'range', min: 0, max: 0.6, step: 0.02 }, S.style.pairGap)
      + TK.field({ key: 'style.whiteEdge', label: '段间分隔线宽', type: 'range', min: 0, max: 3, step: 0.1 }, S.style.whiteEdge)
      + TK.field({ key: 'style.showSeriesMark', label: '柱下标 R1/R2', type: 'switch' }, S.style.showSeriesMark)
      + TK.field({ key: 'style.showPct', label: '段内写百分比', type: 'switch' }, S.style.showPct)
      + TK.field({ key: 'style.yTicks', label: '纵轴格数', type: 'range', min: 2, max: 10, step: 1 }, S.style.yTicks)
      + TK.field({ key: 'style.showGrid', label: '横向网格', type: 'switch' }, S.style.showGrid)
      + TK.field({ key: 'style.axisColor', label: '轴与文字颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 300 }, S.style.height))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(PPB.PALETTE_NAMES).map((k) => ({ v: k, t: PPB.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="pb-colors" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 10px"><button class="btn sm" id="pb-random">随机变色</button></div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="pb-preset">参数复原</button>'
    + '<button class="btn sm primary" id="pb-save">参数保存</button></div>');

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>每根柱都归一到 1.0</b>：柱内是 type 的构成（KO / WT…），柱高不携带绝对量。'
      + '同一组并排的几根柱是 R1 / R2 这种重复列，柱下用小字标出，便于逐列对照。</p>'
    + '<p><b>数据怎么给</b>：第 1 列 Group、第 2 列 type、第 3 列起是重复列（R1、R2…），'
      + '每列一个数值；同一 (Group, type) 出现多行会相加。</p>'
    + '<p><b>口径</b>：分母是该柱自身合计，所以跨组比的是<b>构成</b>；'
      + 'KO 占比 60% 与 58% 的差异和你 KO 的绝对条数无关。</p>'
    + '<p><b>组多时</b>：20 组以上建议把「画哪些重复」切成只画一列，柱子才不至于挤成一片。</p>'
    + '</div>');

  const letter = (i) => String.fromCharCode(65 + i);
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:80px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 5);
    const nRow = Math.min(rows.length - 1, 12);
    let h = '<div style="max-height:200px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v == null ? '' : v, j > 1 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 12 行。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#pb-grid');
    const dims = view.querySelector('#pb-dims');
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    if (el) el.innerHTML = gridOf(S.t1);
  }

  function renderColorRows() {
    const box = view.querySelector('#pb-colors');
    if (!box) return;
    if (!S.data) { box.innerHTML = '<div class="tk-hint">载入数据后，这里按 type 逐个给取色器。</div>'; return; }
    const pal = PPB.PALETTES[S.style.palette] || PPB.PALETTES.original;
    box.innerHTML = S.data.types.map((t, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:2px 0">'
      + '<label style="margin:0;font-size:11px">' + TK.esc(t) + '</label>'
      + '<input type="color" data-ti="' + i + '" value="'
      + ((S.style.colors && S.style.colors[i]) || pal.colors[i % pal.colors.length]) + '" '
      + 'style="width:52px;height:22px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff"></div>').join('');
    box.querySelectorAll('input[data-ti]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[+el.dataset.ti] = el.value;
        paint();
      });
    });
  }

  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = PPB.parse(S.t1);
      paint();
      renderColorRows();
    } catch (err) {
      console.error(err);
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px;font-size:11px">做不出来：' + TK.esc(err.message)
        + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.data) return;
    const t0 = Date.now();
    try {
      ui.setPlot(PPB.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const b0 = d.bars[0];
    ui.setChips('<span class="chip ok">组 <b>' + d.nGroups + '</b></span>'
      + '<span class="chip">type <b>' + d.types.length + '</b></span>'
      + '<span class="chip">柱 <b>' + d.nBars + '</b></span>'
      + '<span class="chip">重复列 <b>' + d.series.join('/') + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nGroups + ' 组 × ' + d.series.length + ' 个重复列 = ' + d.nBars
      + ' 根柱，按 ' + d.types.join(' / ') + ' 归一到 1.0。第一根（' + b0.group + ' · ' + b0.series
      + '）：' + d.types.map((t, i) => t + ' ' + b0.pct[i].toFixed(1) + '%').join('、')
      + '。用时 ' + ms + ' ms。');
  }

  function setTable(rows, label) {
    S.t1 = rows; S.label = label;
    const nameEl = view.querySelector('#pb-name');
    if (nameEl) nameEl.value = label;
    const msg = view.querySelector('#pb-msg');
    if (msg) {
      msg.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
        + Math.max(0, (rows[0] || []).length) + ' 列。';
    }
    renderGrid();
    run();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/propbar/demo_data.json')).json();
      setTable(d.rows, '示例数据（21 组 × KO/WT × R1/R2）');
      const msg = view.querySelector('#pb-msg');
      if (msg) msg.innerHTML = '示例与卡片同源：21 组，每组 KO/WT 两段、R1/R2 两根柱；'
        + 'R1 的 KO 占 60.0%、R2 占 57.1%。';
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

  view.querySelector('#pb-pick').addEventListener('click', () => view.querySelector('#pb-drop').click());
  view.querySelector('#pb-demo').addEventListener('click', loadDemo);
  view.querySelector('#pb-run').addEventListener('click', run);
  view.querySelector('#pb-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(PPB.toCsv(S.data), 'proportion_bar_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#pb-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 170);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    S.style.colors = (S.data ? S.data.types : []).map(rnd);
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已随机换色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#pb-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#pb-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.proportion_bar.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#pb-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, () => { paint(); if (S.data) renderColorRows(); });
  ui.onExport(() => 'proportion_bar_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.proportion_bar.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
