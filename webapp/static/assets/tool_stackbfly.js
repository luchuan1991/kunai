/* 堆叠蝴蝶图页面（数据作图 → 基础分析 / 条形）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，
 * 图形设置按截图分五组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 */
Pages.tool_stackbfly = function (view, it) {
  const S = {
    t1: null, data: null, label: '',
    style: Object.assign({}, SBF.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '堆叠蝴蝶图',
    sub: '两侧＝两种 type，每段＝一个 Group，行＝年份；中间一列标签，顶部镜像刻度',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="sb-name" class="tk-input" readonly placeholder="请输入内容"'
    + ' style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0">'
    + '<button class="btn sm primary" id="sb-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="sb-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="sb-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第 1 列 type（定左右，最多两种）、'
    + '第 2 列 Group（定段）、其余每列一个行类别（如 2017、2018…）。</span></div>'
    + '<div class="tk-hint" id="sb-dims" style="margin:6px 0 4px">未载入</div>'
    + '<div id="sb-grid"></div>'
    + '<div class="tk-hint" id="sb-msg">只有一种 type 时两侧画同一份数据（纯镜像），会提示。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="sb-run">上传</button>'
    + '<button class="btn sm" id="sb-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.rowLabelSize', label: '行标签字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.rowLabelSize)
      + TK.field({ key: 'style.showRowLabel', label: '显示行标签', type: 'switch' }, S.style.showRowLabel)
      + TK.field({ key: 'style.showValue', label: '段内写数值', type: 'switch' }, S.style.showValue)
      + TK.field({ key: 'style.valueSize', label: '数值字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.valueSize)
      + TK.field({ key: 'style.thousandSep', label: '刻度千分位', type: 'switch' }, S.style.thousandSep))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 9, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('图形设置',
      TK.field({ key: 'style.barHeight', label: '横条高度', type: 'range', min: 0.2, max: 0.95, step: 0.02,
        tip: '条高 / 行间距，默认 0.62。' }, S.style.barHeight)
      + TK.field({ key: 'style.centerGap', label: '中间留白', type: 'range', min: 34, max: 160, step: 2,
        tip: '两侧零线之间留给行标签的宽度（px）。' }, S.style.centerGap)
      + TK.field({
        key: 'style.stackFromCenter', label: '段顺序', type: 'select',
        options: [{ v: 'reverse', t: '末组贴零线（原图）' }, { v: 'data', t: '首组贴零线' }],
      }, S.style.stackFromCenter)
      + TK.field({
        key: 'style.rowOrder', label: '行顺序', type: 'select',
        options: [{ v: 'reverse', t: '末列在最上（原图）' }, { v: 'data', t: '首列在最上' }],
      }, S.style.rowOrder)
      + TK.field({ key: 'style.tickCount', label: '每侧格数', type: 'range', min: 2, max: 8, step: 1 }, S.style.tickCount)
      + TK.field({ key: 'style.xMax', label: '单侧最大值', type: 'number', num: true, step: 50, min: 0,
        tip: '留空＝按最长的横条自动取整档。' }, S.style.xMax)
      + TK.field({ key: 'style.whiteEdge', label: '白色分隔线宽', type: 'range', min: 0, max: 4, step: 0.2 }, S.style.whiteEdge)
      + TK.field({ key: 'style.showAxis', label: '显示顶部刻度轴', type: 'switch' }, S.style.showAxis)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.legendSize))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(SBF.PALETTE_NAMES).map((k) => ({ v: k, t: SBF.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="sb-colors" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 10px"><button class="btn sm" id="sb-random">随机变色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 300 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="sb-preset">参数复原</button>'
    + '<button class="btn sm primary" id="sb-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>怎么读</b>：中间一列是行类别（年份），左右各一根横条从零线往两边长；'
      + '左＝第 1 列的第一个 type，右＝第二个 type；每段＝第 2 列的 Group。'
      + '顶部刻度左右镜像（左 1500→0，右 0→1500），<b>两侧共用同一把尺</b>，左右等长就是等值。</p>'
    + '<p><b>段从哪头铺</b>：默认让<b>最后一个 Group 紧贴零线</b>，左右同序，所以天然左右镜像；'
      + '想按表内顺序铺就切「首组贴零线」。</p>'
    + '<p><b>行顺序</b>：默认按列顺序<b>倒序</b>（最后一列在最上），与平台示例一致。</p>'
    + '<p><b>只有一种 type</b> 时，两侧画同一份数据（纯镜像），适合只想看"一年的构成"这类场景，'
      + '但左右就没有对比意义了，状态栏会提示。</p>'
    + '<p><b>段长是原始值</b>，不是百分比；要看每年的构成比例，请用 100% 堆叠柱或堆叠面积图。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:88px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 8);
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
    const el = view.querySelector('#sb-grid');
    const dims = view.querySelector('#sb-dims');
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    if (el) el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 逐组取色 ---------------- */
  function renderColorRows() {
    const box = view.querySelector('#sb-colors');
    if (!box) return;
    if (!S.data || !S.data.groups.length) {
      box.innerHTML = '<div class="tk-hint">载入数据后，这里按 Group 逐个给取色器。</div>';
      return;
    }
    const pal = SBF.PALETTES[S.style.palette] || SBF.PALETTES.original;
    box.innerHTML = S.data.groups.map((g, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:3px 0">'
      + '<label style="margin:0;font-size:11px">' + TK.esc(g) + '</label>'
      + '<input type="color" data-gi="' + i + '" value="'
      + ((S.style.colors && S.style.colors[i]) || pal.colors[i % pal.colors.length]) + '" '
      + 'style="width:56px;height:24px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff"></div>').join('');
    box.querySelectorAll('input[data-gi]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[+el.dataset.gi] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = SBF.parse(S.t1);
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
      ui.setPlot(SBF.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const top = d.rows[d.rows.length - 1];
    ui.setChips('<span class="chip ok">行 <b>' + d.nRows + '</b></span>'
      + '<span class="chip">Group <b>' + d.nGroups + '</b></span>'
      + (d.mirror ? '<span class="chip">单侧镜像</span>'
        : '<span class="chip">左 <b>' + d.sides[0] + '</b></span><span class="chip">右 <b>' + d.sides[1] + '</b></span>')
      + '<span class="chip">单侧最大 <b>' + Math.round(d.maxValue) + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nRows + ' 行 × ' + d.nGroups + ' 段；' + (d.mirror
      ? '只有一种 type，两侧画同一份数据（纯镜像）。'
      : '左＝' + d.sides[0] + '，右＝' + d.sides[1] + '。')
      + ' 最上面一行 ' + top.name + '：左 ' + Math.round(top.leftSum) + '、右 ' + Math.round(top.rightSum)
      + '；单侧最长 ' + Math.round(d.maxValue) + '，顶部镜像刻度两侧共用一个尺。用时 ' + ms + ' ms。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    S.t1 = rows; S.label = label;
    const nameEl = view.querySelector('#sb-name');
    if (nameEl) nameEl.value = label;
    const msg = view.querySelector('#sb-msg');
    if (msg) {
      msg.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
        + Math.max(0, (rows[0] || []).length) + ' 列。';
    }
    renderGrid();
    run();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/stackbfly/demo_data.json')).json();
      setTable(d.rows, '示例数据（2 type × 4 Group × 8 年）');
      const msg = view.querySelector('#sb-msg');
      if (msg) msg.innerHTML = '示例与卡片同源：type1 / type2 × a/b/c/d × 2017–2024；'
        + '两组 type 的数值完全相同，所以左右严格镜像。';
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
  view.querySelector('#sb-pick').addEventListener('click', () => view.querySelector('#sb-drop').click());
  view.querySelector('#sb-demo').addEventListener('click', loadDemo);
  view.querySelector('#sb-run').addEventListener('click', run);
  view.querySelector('#sb-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(SBF.toCsv(S.data), 'stacked_butterfly_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#sb-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 170);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    S.style.colors = (S.data ? S.data.groups : []).map(rnd);
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已随机换色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#sb-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#sb-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.stacked_butterfly.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#sb-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => {
    paint();
    if (S.data) renderColorRows();
  });

  ui.onExport(() => 'stacked_butterfly_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.stacked_butterfly.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
