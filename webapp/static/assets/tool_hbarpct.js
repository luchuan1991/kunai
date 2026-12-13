/* 堆积条形图页面（数据作图 → 基础分析 / 条形）
 *
 * 长表 3 列：两列文字 + 一列数值。AB 谁是「变量」由「Y 轴用哪一列」决定，
 * 所以 AB 换位后不用改数据，切一下就行。
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，
 * 图形设置分五组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 */
Pages.tool_hbarpct = function (view, it) {
  const S = {
    t1: null, data: null, o: null, label: '',
    style: Object.assign({}, HBP.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '堆积条形图',
    sub: '每条各自归一到 100%，横向看构成；两列文字的 AB 位置可互换',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="hb-name" class="tk-input" readonly placeholder="请输入内容"'
    + ' style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0">'
    + '<button class="btn sm primary" id="hb-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="hb-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="hb-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">3 列：分组 / 变量 / 数值。'
    + 'Y 轴用哪一列在「图形设置」里切，AB 换位不用改数据。</span></div>'
    + '<div class="tk-hint" id="hb-dims" style="margin:6px 0 4px">未载入</div>'
    + '<div id="hb-grid"></div>'
    + '<div class="tk-hint" id="hb-msg">数值须 ≥ 0；空名或非数值行跳过并报数。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="hb-run">上传</button>'
    + '<button class="btn sm" id="hb-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置（五组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({ key: 'style.labelSize', label: '条名字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.pctSize', label: '段内字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.pctSize)
      + TK.field({ key: 'style.xTitle', label: '轴标题', type: 'text', ph: '如 Percentage of cells(%)' }, S.style.xTitle))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 9, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('图形设置',
      TK.field({
        key: 'style.axis', label: 'Y 轴用哪一列', type: 'select',
        options: [{ v: 'b', t: 'B 列（示例朝向）' }, { v: 'a', t: 'A 列（AB 换位后）' }],
      }, S.style.axis)
      + TK.field({ key: 'style.barHeight', label: '条高', type: 'range', min: 0.2, max: 0.95, step: 0.02 }, S.style.barHeight)
      + TK.field({ key: 'style.whiteEdge', label: '段间分隔线宽', type: 'range', min: 0, max: 3, step: 0.1 }, S.style.whiteEdge)
      + TK.field({
        key: 'style.segOrder', label: '段顺序', type: 'select',
        options: [{ v: 'data', t: '按另一列出现顺序（原图）' }, { v: 'share-desc', t: '合计降序' }, { v: 'share-asc', t: '合计升序' }],
      }, S.style.segOrder)
      + TK.field({
        key: 'style.rowOrder', label: '条顺序', type: 'select',
        options: [{ v: 'data', t: '按数据顺序' }, { v: 'asc', t: '合计由小到大' }, { v: 'desc', t: '合计由大到小' }],
      }, S.style.rowOrder)
      + TK.field({ key: 'style.showPct', label: '段内写百分比', type: 'switch' }, S.style.showPct)
      + TK.field({ key: 'style.thinCut', label: '写字最小段宽', type: 'range', min: 10, max: 60, step: 1 }, S.style.thinCut)
      + TK.field({ key: 'style.xTicks', label: 'X 轴格数', type: 'range', min: 2, max: 10, step: 1 }, S.style.xTicks)
      + TK.field({ key: 'style.showGrid', label: '竖向网格', type: 'switch' }, S.style.showGrid)
      + TK.field({ key: 'style.axisColor', label: '轴与文字颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({
        key: 'style.legendPos', label: '图例位置', type: 'select',
        options: [{ v: 'right', t: '右侧竖排（原图）' }, { v: 'bottom', t: '底部横排' }],
      }, S.style.legendPos)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(HBP.PALETTE_NAMES).map((k) => ({ v: k, t: HBP.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="hb-colors" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 10px"><button class="btn sm" id="hb-random">随机变色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 300 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="hb-preset">参数复原</button>'
    + '<button class="btn sm primary" id="hb-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>横向堆积</b>：每条各自归一到 100%，只比构成，不携带总量信息。'
      + '要同时看总量与构成，请用「双形态堆积柱状图」（上计数下百分比）。</p>'
    + '<p><b>数据怎么给</b>：3 列——两列文字 + 一列数值。'
      + '<b>「Y 轴用哪一列」</b>决定谁做条、谁做段：选 B 列就是示例朝向（条＝细胞类型、段＝样本），'
      + '选 A 列则整张图转 90°，与平台「AB 两列互换」等价，不用改数据。</p>'
    + '<p><b>段顺序</b>默认按另一列在表里出现的先后（与原图一致）；也可按合计排序。</p>'
    + '<p><b>口径</b>：分母是<strong>该条自己的合计</strong>，所以同一颜色在不同条里的长度不能直接比数量，'
      + '只能比占比。合计为 0 的条会被跳过。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => String.fromCharCode(65 + i);
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:110px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 6);
    const nRow = Math.min(rows.length - 1, 10);
    let h = '<div style="max-height:200px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v == null ? '' : v, j === 2 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 10 行。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#hb-grid');
    const dims = view.querySelector('#hb-dims');
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    if (el) el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 逐段取色 ---------------- */
  function renderColorRows() {
    const box = view.querySelector('#hb-colors');
    if (!box) return;
    if (!S.o) { box.innerHTML = '<div class="tk-hint">载入数据后，这里按分段逐个给取色器。</div>'; return; }
    const pal = HBP.PALETTES[S.style.palette] || HBP.PALETTES.original;
    box.innerHTML = S.o.segNames.map((s, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:2px 0">'
      + '<label style="margin:0;font-size:11px">' + TK.esc(s) + '</label>'
      + '<input type="color" data-si="' + i + '" value="'
      + ((S.style.colors && S.style.colors[i]) || pal.colors[i % pal.colors.length]) + '" '
      + 'style="width:52px;height:22px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff"></div>').join('');
    box.querySelectorAll('input[data-si]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[+el.dataset.si] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = HBP.parse(S.t1);
      S.o = HBP.orient(S.data, S.style.axis);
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
      ui.setPlot(HBP.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const o = S.o;
    ui.setChips('<span class="chip ok">条 <b>' + o.nBars + '</b></span>'
      + '<span class="chip">段 <b>' + o.nSegs + '</b></span>'
      + '<span class="chip">Y 轴 <b>' + (S.style.axis === 'b' ? 'B 列' : 'A 列') + '</b></span>'
      + '<span class="chip">总合计 <b>' + Math.round(o.grand) + '</b></span>'
      + (S.data.skipped ? '<span class="chip">跳过 <b>' + S.data.skipped + '</b> 行</span>' : ''));
    const b0 = o.bars[0];
    ui.setStatus(o.nBars + ' 条 × ' + o.nSegs + ' 段，Y 轴用 ' + (S.style.axis === 'b' ? 'B 列' : 'A 列')
      + '；第一条 ' + b0.name + ' 合计 ' + b0.total.toFixed(2) + '，占比如下：'
      + o.segNames.map((s, i) => s + ' ' + b0.pct[i].toFixed(1) + '%').join('、')
      + '。每条各自归一到 100%。用时 ' + ms + ' ms。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    S.t1 = rows; S.label = label;
    const nameEl = view.querySelector('#hb-name');
    if (nameEl) nameEl.value = label;
    const msg = view.querySelector('#hb-msg');
    if (msg) {
      msg.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
        + Math.max(0, (rows[0] || []).length) + ' 列。';
    }
    renderGrid();
    run();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/hbarpct/demo_data.json')).json();
      setTable(d.rows, '示例数据（5 个样本 × 9 类细胞）');
      const msg = view.querySelector('#hb-msg');
      if (msg) msg.innerHTML = '示例与卡片同源：Sample（p1–p5）× CellTypes（9 类）× Per；'
        + '默认 Y 轴用 B 列（细胞类型），段＝样本。';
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

  /* ---------------- 交互 ---------------- */
  view.querySelector('#hb-pick').addEventListener('click', () => view.querySelector('#hb-drop').click());
  view.querySelector('#hb-demo').addEventListener('click', loadDemo);
  view.querySelector('#hb-run').addEventListener('click', run);
  view.querySelector('#hb-csv').addEventListener('click', () => {
    if (!S.o) { Tools.toast('还没有结果', true); return; }
    Tools.download(HBP.toCsv(S.o), 'stacked_bar_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#hb-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 170);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    S.style.colors = (S.o ? S.o.segNames : []).map(rnd);
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已随机换色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#hb-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) { S.o = HBP.orient(S.data, S.style.axis); paint(); }
    renderColorRows();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#hb-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.stacked_bar.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#hb-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'style.axis' && S.data) S.o = HBP.orient(S.data, S.style.axis);
    paint();
    if (S.data) renderColorRows();
  });

  ui.onExport(() => 'stacked_bar_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.stacked_bar.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
