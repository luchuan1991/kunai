/* 边际统计气泡图页面（数据作图 → 基础分析 → 气泡图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，图形设置七组：
 * 图表设置 / 标题设置 / X轴设置 / Y轴设置 / 柱形轴设置 / 图例设置 / 图形大小。
 */
Pages.tool_marginalbubble = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, MRG.DEFAULT_STYLE, { groupColors: {} }),
    labTouched: false,
  };
  const ui = TK.shell(view, {
    title: it.name || '边际统计气泡图',
    sub: '中间是样本×特征的气泡矩阵，上方是列合计、右侧是行合计',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>把表格粘进来</b></div>'
    + '<textarea class="tk-input tk-area" id="mg-text" spellcheck="false" wrap="off" style="height:132px" '
    + 'placeholder="首列样本名 + 若干数值列（可带表头）：&#10;sample&#9;A_1&#9;A_2&#9;B_1&#10;sample1&#9;11&#9;41&#9;13"></textarea>'
    + '<div class="tk-drop" id="mg-drop" style="margin-top:6px">或拖入 / 点击选择文件（csv、txt、xlsx、xls）</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="mg-run">开始做图</button>'
    + '<button class="btn sm" id="mg-demo">示例数据</button>'
    + '<button class="btn sm" id="mg-csv">导出数据表</button></div>'
    + '<div class="tk-hint" id="mg-msg">首列是行名（样本），其余列是数值。列名形如 A_1 时按下划线前的 A 分组上色；'
    + '没有分隔符则全部同色。</div>'
    + '<div id="mg-grid"></div>');

  /* ---------------- 页签 2：图形设置（七组） ---------------- */
  let secSeq = 0;
  function sec(title, body) {
    return '<details class="wsec"' + (secSeq++ === 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({
        key: 'style.topRatio', label: '顶部柱带高度', type: 'range', min: 0.1, max: 0.4, step: 0.02,
        tip: '占整个绘图区的比例，太高会挤压气泡区。',
      }, S.style.topRatio)
      + TK.field({ key: 'style.rightRatio', label: '右侧柱带宽度', type: 'range', min: 0.12, max: 0.45, step: 0.02 }, S.style.rightRatio)
      + TK.field({ key: 'style.grid', label: '单元格网格', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.frame', label: '外框', type: 'switch' }, S.style.frame)
      + TK.field({
        key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times New Roman' },
          { v: 'Microsoft YaHei', t: '微软雅黑' }],
      }, S.style.font))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="mg-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('X轴设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: '如 A_1' }, S.style.xlab)
      + TK.field({ key: 'style.xTickSize', label: '列名字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.xTickSize)
      + TK.field({ key: 'style.xlabSize', label: '轴标题字号', type: 'range', min: 8, max: 20, step: 0.5 }, S.style.xlabSize))
    + sec('Y轴设置',
      TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: '如 sample' }, S.style.ylab)
      + TK.field({ key: 'style.yTickSize', label: '行名字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.yTickSize)
      + TK.field({ key: 'style.ylabSize', label: '轴标题字号', type: 'range', min: 8, max: 20, step: 0.5 }, S.style.ylabSize))
    + sec('柱形轴设置',
      TK.field({ key: 'style.barTicks', label: '柱带刻度数量', type: 'range', min: 2, max: 8, step: 1 }, S.style.barTicks)
      + TK.field({ key: 'style.barTickSize', label: '柱带刻度字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.barTickSize)
      + TK.field({ key: 'style.showBarVal', label: '柱上标数值', type: 'switch' }, S.style.showBarVal)
      + TK.field({ key: 'style.barValSize', label: '数值字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.barValSize))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.rowColor', label: '行合计柱颜色', type: 'color' }, S.style.rowColor))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 460 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 380 }, S.style.height)
      + TK.field({
        key: 'style.rMax', label: '气泡大小上限', type: 'range', min: 0.1, max: 0.46, step: 0.02,
        tip: '占单元格短边的比例，超过这个值会压到邻居。',
      }, S.style.rMax)
      + TK.field({ key: 'style.opacity', label: '透明度', type: 'range', min: 0.3, max: 1, step: 0.02 }, S.style.opacity))
    + '<div id="mg-colors" style="margin-top:6px"></div>'
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="mg-preset">参数复原</button>'
    + '<button class="btn sm primary" id="mg-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：三块拼在一起。中间是"样本 × 特征"的矩阵，'
      + '每个格子一个气泡（面积 = 数值、颜色 = 该特征所属分组）；'
      + '<b>上方一条柱</b>是每列合计，<b>右侧一条柱</b>是每行合计 —— 这就是"边际"。</p>'
    + '<p><b>为什么要边际</b>：矩阵本身只回答"哪一格最大"。'
      + '加上边际之后，"这一列总量大"和"某一格特别突出"能分开看，'
      + '不用读者自己在脑子里加总（那正是最容易出错的地方）。</p>'
    + '<p><b>数据格式</b>：首列是行名（样本），其余列是数值。'
      + '列名形如 <code>A_1</code> / <code>B_3</code> 时按下划线前的字母分组上色；'
      + '没有分隔符就全部同色。缺数值的格子留空，但行列保留。</p>'
    + '<p><b>口径</b>：边际柱 = 该行/该列的<b>直接求和</b>，不做归一化、不做标准化。'
      + '如果你的原始数据是比例或已经标准化过，这里的"合计"仍然只是按行相加的结果，'
      + '不要当成生物学总量来解释。</p>'
    + '<p><b>边界</b>：气泡面积编码数值，颜色编码分组（不是数值），'
      + '两者不要混着读；同一行内可以横着比大小，跨行比要小心 —— '
      + '不同样本的总量本来就不一样（右侧柱就是它的量级）。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, head, numTxt) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:150px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numTxt ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows, nColMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 7);
    const nRow = Math.min(rows.length - 1, 12);
    let h = '<div style="max-height:230px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, false, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 12 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#mg-grid');
    if (el) el.innerHTML = gridOf(S.t1, 7);
  }

  /* ---------------- 分组配色槽 ---------------- */
  function renderColorSlots() {
    const host = view.querySelector('#mg-colors');
    if (!host) return;
    if (!S.data) { host.innerHTML = ''; return; }
    host.innerHTML = '<div class="tk-sec" style="margin:0 0 6px"><b>分组颜色</b></div>'
      + S.data.groups.map((g, i) => {
        const v = S.style.groupColors[g] || MRG.GROUP_COLORS[i % MRG.GROUP_COLORS.length];
        return '<div class="tk-field" style="display:flex;align-items:center;gap:8px">'
          + '<label style="flex:0 0 56px">' + TK.esc(g) + '：</label>'
          + '<input type="color" data-gcol="' + TK.esc(g) + '" value="' + v + '" '
          + 'style="width:46px;height:24px;border:1px solid #d6dce8;border-radius:4px;background:#fff">'
          + '<span style="font-size:11px;color:#8b94a5">' + v.toUpperCase() + '</span></div>';
      }).join('');
    host.querySelectorAll('[data-gcol]').forEach((el) => {
      el.addEventListener('input', () => {
        S.style.groupColors[el.dataset.gcol] = el.value;
        const tag = el.parentNode.querySelector('span');
        if (tag) tag.textContent = el.value.toUpperCase();
        paint();
      });
    });
  }

  /* ---------------- 计算与出图 ---------------- */
  function parseText(text) {
    const lines = String(text || '').replace(/\r/g, '').split('\n').filter((l) => l.trim() !== '');
    if (!lines.length) throw new Error('文本框是空的');
    const sep = lines[0].indexOf('\t') >= 0 ? '\t' : (lines[0].indexOf(',') >= 0 ? ',' : /\s+/);
    return lines.map((l) => (typeof sep === 'string' ? l.split(sep) : l.trim().split(sep)))
      .map((r) => r.map((c) => c.trim()));
  }

  function run() {
    const ta = view.querySelector('#mg-text');
    try {
      S.t1 = parseText(ta ? ta.value : '');
      S.data = MRG.parseRows(S.t1);
      /* 行名那列的表头就是天然的 Y 轴标题（如 sample），用户改过就不覆盖 */
      if (!S.labTouched && S.data.rowHeader) {
        S.style.ylab = S.data.rowHeader;
        syncDom();
      }
      renderGrid();
      renderColorSlots();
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
      ui.setPlot(MRG.render(S.data, S.style));
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">格 <b>' + d.rows.length + '×' + d.cols.length + '</b></span>'
      + '<span class="chip">分组 <b>' + d.groups.length + '</b></span>'
      + '<span class="chip">列合计 <b>' + d.maxCol + '</b></span>'
      + '<span class="chip">行合计 <b>' + d.maxRow + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.rows.length + ' 行 × ' + d.cols.length + ' 列；分组：' + d.groups.join(' / ')
      + '；列合计 ' + d.colSums.map((v) => Math.round(v)).join(' / ')
      + '；行合计 ' + d.rowSums.map((v) => Math.round(v)).join(' / ') + '。');
  }

  /* ---------------- 数据入口 ---------------- */
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/marginalbubble/demo_data.json')).json();
      const ta = view.querySelector('#mg-text');
      if (ta) ta.value = d.rows.map((r) => r.join('\t')).join('\n');
      const msg = view.querySelector('#mg-msg');
      if (msg) msg.innerHTML = '示例数据：' + (d.rows.length - 1) + ' 个样本 × '
        + (d.rows[0].length - 1) + ' 个特征（A_1…A_3 / B_1…B_3）。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      const ta = view.querySelector('#mg-text');
      if (ta) ta.value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#mg-run').addEventListener('click', run);
  view.querySelector('#mg-demo').addEventListener('click', loadDemo);
  view.querySelector('#mg-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(MRG.toCsv(S.data), 'marginal_bubble_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#mg-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#mg-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#mg-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    S.style.groupColors = {};
    S.labTouched = false;
    syncDom();
    if (S.data) S.style.ylab = S.data.rowHeader || S.style.ylab;
    renderColorSlots();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#mg-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.marginalbubble.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#mg-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#mg-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'style.ylab' || path === 'style.xlab') S.labTouched = true;
    paint();
  });

  ui.onExport(() => 'marginal_bubble_' + Tools.stamp());

  (async function init() {
    renderGrid();
    renderColorSlots();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.marginalbubble.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        S.style.groupColors = S.style.groupColors || {};
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
