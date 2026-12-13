/* 多元素柱状图页面（数据作图 → 基础分析 → 柱状/条形）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，图形设置五组：
 * 图表设置 / 标题设置 / 坐标轴设置 / 标签设置 / 图形颜色。
 */
Pages.tool_multibar = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, MBR.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '多元素柱状图',
    sub: '一根柱子两个数：高度看观测值1，宽度看观测值2',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>把表格粘进来</b></div>'
    + '<textarea class="tk-input tk-area" id="mb-text" spellcheck="false" wrap="off" style="height:132px" '
    + 'placeholder="三列：名称 / 观测值1 / 观测值2（可带表头）：&#10;Name&#9;Value1&#9;Value2&#10;A&#9;40&#9;335504"></textarea>'
    + '<div class="tk-drop" id="mb-drop" style="margin-top:6px">或拖入 / 点击选择文件（csv、txt、xlsx、xls）</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="mb-run">开始做图</button>'
    + '<button class="btn sm" id="mb-demo">示例数据</button>'
    + '<button class="btn sm" id="mb-csv">导出数据表</button></div>'
    + '<div class="tk-hint" id="mb-msg">第 1 列变量名、第 2 列决定柱高、第 3 列决定柱宽；'
    + '两列都必须是数值。</div>'
    + '<div id="mb-grid"></div>');

  /* ---------------- 页签 2：图形设置（五组） ---------------- */
  let secSeq = 0;
  function sec(title, body) {
    return '<details class="wsec"' + (secSeq++ === 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height)
      + TK.field({
        key: 'style.wMode', label: '柱宽映射', type: 'select',
        tip: '平方根：宽度 ∝ √值，差距不夸张（推荐）；线性：宽度严格 ∝ 值，小值会细成一条线。',
        options: [{ v: 'sqrt', t: '平方根（√值2）' }, { v: 'linear', t: '线性（严格成比例）' }],
      }, S.style.wMode)
      + TK.field({ key: 'style.maxWidthRatio', label: '最宽柱占比', type: 'range', min: 0.3, max: 1, step: 0.02 }, S.style.maxWidthRatio)
      + TK.field({ key: 'style.minBarW', label: '最小柱宽', type: 'range', min: 2, max: 30, step: 1 }, S.style.minBarW)
      + TK.field({ key: 'style.grid', label: '横向网格', type: 'switch' }, S.style.grid)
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
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="mb-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('坐标轴设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: '如 变量' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: '如 观测值1' }, S.style.ylab)
      + TK.field({ key: 'style.tickCount', label: '刻度数量', type: 'range', min: 3, max: 12, step: 1 }, S.style.tickCount)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.tickSize))
    + sec('标签设置',
      TK.field({ key: 'style.labelShow', label: '显示柱顶标签', type: 'switch' }, S.style.labelShow)
      + TK.field({
        key: 'style.labelFmt', label: '标签内容', type: 'select',
        options: [{ v: 'both', t: '两行：value1 / value2' }, { v: 'v1', t: '只标 value1' },
          { v: 'v2', t: '只标 value2' }, { v: 'none', t: '不显示' }],
      }, S.style.labelFmt)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.labelColor', label: '标签颜色', type: 'color' }, S.style.labelColor))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        tip: '每个变量一色，是身份标识，不编码数值。',
        options: Object.keys(MBR.PALETTE_NAMES).map((k) => ({ v: k, t: MBR.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + TK.field({ key: 'style.opacity', label: '透明度', type: 'range', min: 0.3, max: 1, step: 0.02 }, S.style.opacity)
      + TK.field({ key: 'style.edgeW', label: '白描边粗细', type: 'range', min: 0, max: 3, step: 0.1 }, S.style.edgeW))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="mb-preset">参数复原</button>'
    + '<button class="btn sm primary" id="mb-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：一根柱子同时装两个数 —— <b>高度 = 观测值1</b>、'
      + '<b>宽度 = 观测值2</b>。适合"每个对象有两个量级差很大的指标"时放一张图里对照，'
      + '比如销量和单价、表达量和样本数。</p>'
    + '<p><b>两把尺子互不相干</b>：高度按观测值1 的最大值归一，宽度按观测值2 的最大值归一。'
      + '所以柱子的"面积"其实是两个归一化量的乘积，<b>不代表任何单一物理量</b>，别拿面积做比较。</p>'
    + '<p><b>宽度用平方根</b>：默认宽度 ∝ √值，因为线性映射下量级差一点就会细成一条线（本示例里'
      + '观测值2 从 21 万到 314 万，线性映射最小的柱子只有 0.7 px）。想要严格成比例可以在'
      + '「图表设置 → 柱宽映射」里换成线性。</p>'
    + '<p><b>数据格式</b>：三列 名称 / 观测值1 / 观测值2。任一列缺失的行整行跳过，状态栏报实际数量。</p>'
    + '<p><b>边界</b>：宽度是第二维度，人对"宽窄"的分辨远不如对"高矮"，所以这张图适合看'
      + '<b>两个维度的整体格局</b>（谁高又宽、谁高但窄），不适合精确读宽度的数值 —— '
      + '数值都已经写在柱顶标签上了。</p>'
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
    const nCol = Math.min(head.length, nColMax || 5);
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
    const el = view.querySelector('#mb-grid');
    if (el) el.innerHTML = gridOf(S.t1, 5);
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
    const ta = view.querySelector('#mb-text');
    try {
      S.t1 = parseText(ta ? ta.value : '');
      S.data = MBR.parseRows(S.t1);
      renderGrid();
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
      ui.setPlot(MBR.render(S.data, S.style));
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">变量 <b>' + d.n + '</b></span>'
      + '<span class="chip">值1 <b>' + d.v1min + '–' + d.v1max + '</b></span>'
      + '<span class="chip">值2 <b>' + d.v2min + '–' + d.v2max + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.n + ' 个变量；柱高按观测值1（' + d.v1min + '–' + d.v1max + '）归一，'
      + '柱宽按观测值2（' + d.v2min + '–' + d.v2max + '）'
      + ((S.style.wMode || 'sqrt') === 'linear' ? '线性映射' : '平方根映射') + '；'
      + '颜色仅作分类标识。');
  }

  /* ---------------- 数据入口 ---------------- */
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/multibar/demo_data.json')).json();
      const ta = view.querySelector('#mb-text');
      if (ta) ta.value = d.rows.map((r) => r.join('\t')).join('\n');
      const msg = view.querySelector('#mb-msg');
      if (msg) msg.innerHTML = '示例数据：' + (d.rows.length - 1) + ' 个变量（A–J），'
        + '观测值1 为柱高、观测值2 为柱宽。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      const ta = view.querySelector('#mb-text');
      if (ta) ta.value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#mb-run').addEventListener('click', run);
  view.querySelector('#mb-demo').addEventListener('click', loadDemo);
  view.querySelector('#mb-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(MBR.toCsv(S.data), 'multi_bar_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#mb-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#mb-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#mb-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#mb-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.multibar.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#mb-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#mb-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());

  ui.onExport(() => 'multi_bar_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.multibar.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
