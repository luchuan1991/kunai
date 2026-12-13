/* 平行坐标图页面（数据作图 → 高阶分析）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片分组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 */
Pages.tool_parallel = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, PAR.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '平行坐标图',
    sub: '首列分组、其余数值维度：每条线一个样本，看整体画像与分群',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="pa-name">文件名</label>'
    + '<input id="pa-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="pa-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="pa-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="pad-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第一列一般是组别（字符或数值），其余列均为数值维度（≥2）。'
    + '请保证数值列不含字符；某样本任一维缺值会整条跳过。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="pa-dims" style="margin:0"></span></div>'
    + '<div id="pa-grid"></div>'
    + '<div class="tk-hint" id="pa-msg">首列组别 + 至少两列数值维度。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="pa-run">上传</button>'
    + '<button class="btn sm" id="pa-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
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
      + TK.field({ key: 'style.labelSize', label: '刻度字号', type: 'range', min: 8, max: 18, step: 0.5 }, S.style.labelSize)
      + TK.field({
        key: 'style.axisTitleSize', label: '维度名号', type: 'range', min: 9, max: 20, step: 0.5,
        tip: '每根轴顶部的维度名称字号。',
      }, S.style.axisTitleSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="pa-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('图形设置',
      TK.field({
        key: 'style.lw', label: '线条粗细', type: 'range', min: 0.4, max: 4, step: 0.1,
        tip: '每条样本折线的宽度。样本多时用细线，叠加起来才看得出密度。',
      }, S.style.lw)
      + TK.field({
        key: 'style.axisTicks', label: '刻度数量', type: 'range', min: 3, max: 8, step: 1,
        tip: '每根轴的目标刻度数，实际按整步取整。',
      }, S.style.axisTicks)
      + TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.grid', label: '背景网格', type: 'switch' }, S.style.grid))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        tip: '按组别着色。组数超过 8 时循环取色。',
        options: Object.keys(PAR.PALETTE_NAMES).map((k) => ({ v: k, t: PAR.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + TK.field({
        key: 'style.opacity', label: '线条透明度', type: 'range', min: 0.05, max: 1, step: 0.05,
        tip: '样本多时调低（如 0.2~0.4），重叠区域自然显出密度；样本少可调高。',
      }, S.style.opacity))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 400 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="pa-preset">参数复原</button>'
    + '<button class="btn sm primary" id="pa-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：每个数值维度一根垂直轴，各自按自己的最小值到最大值归一到同样高度；'
      + '每个样本是一条穿过所有轴的折线，按组别着色。看的是各样本在不同维度上的相对位置，'
      + '便于比较画像、发现分群与异常值。</p>'
    + '<p><b>数据格式</b>：第一列一般是组别（字符或数值），其余列均为数值维度，至少两维。'
      + '数值列不能含字符；某样本任一维缺值会整条跳过，状态栏会显示实际样本数。</p>'
    + '<p><b>读图口径</b>：不同量纲的指标被各自归一，轴上的刻度是该维度的原始数值，'
      + '但各轴高度不可跨维度直接比较绝对量。折线交叉密集说明这些样本在相应维度组合上相似；'
      + '颜色成团说明组别在该维度上有分离趋势。</p>'
    + '<p><b>参数建议</b>：样本多（上百条）时把线条透明度调到 0.2~0.4、线宽调细，'
      + '重叠区域才会显出密度层次；组数多时选色盲友好的配色并打开图例。</p>'
    + '<p><b>边界</b>：这是计算结果的可视化，不替代湿实验结论；图形显示的分离趋势需统计检验确认。</p>'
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
    const nCol = Math.min(head.length, nColMax || 6);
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
    const el = view.querySelector('#pa-grid');
    const dims = view.querySelector('#pa-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1, 6);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = PAR.parseRows(S.t1);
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
      ui.setPlot(PAR.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">维度 <b>' + d.dims + '</b></span>'
      + '<span class="chip">样本 <b>' + d.n + '</b></span>'
      + '<span class="chip">组别 <b>' + d.groups.length + '</b></span>'
      + d.groups.map((g) => '<span class="chip">' + TK.esc(g) + '</span>').join(''));
    ui.setStatus(d.dims + ' 个维度、' + d.n + ' 条折线，分 ' + d.groups.length + ' 组着色。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#pa-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#pa-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/parallel/demo_data.json')).json();
      setT1(d.rows, '示例数据（企鹅形态，species 分组）');
      view.querySelector('#pa-msg').innerHTML = '示例数据：企鹅形态数据，species 分 3 组、4 个数值维度。'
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
  view.querySelector('#pa-pick').addEventListener('click', () => view.querySelector('#pad-drop').click());
  view.querySelector('#pa-demo').addEventListener('click', loadDemo);
  view.querySelector('#pa-run').addEventListener('click', run);
  view.querySelector('#pa-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(PAR.toCsv(S.data), 'parallel_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#pa-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#pa-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#pa-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#pa-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.parallel.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#pa-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#pad-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());

  ui.onExport(() => 'parallel_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.parallel.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
