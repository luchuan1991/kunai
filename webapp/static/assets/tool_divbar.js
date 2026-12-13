/* 正负分面条形图页面（数据作图 → 基础分析 → 柱状/条形）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，
 * 图形设置六组：图表设置 / 标题设置 / 坐标轴设置 / 图例设置 / 图形颜色 / 图形大小。
 */
Pages.tool_divbar = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, DVB.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '正负分面条形图',
    sub: '零线在中间：正值往右、负值往左，两组各自按绝对值排',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>把表格粘进来</b></div>'
    + '<textarea class="tk-input tk-area" id="dv-text" spellcheck="false" wrap="off" style="height:132px" '
    + 'placeholder="两列：变量名 / 带符号数值（可带表头）：&#10;name&#9;value&#10;AL390170&#9;7.07&#10;SLITRK3&#9;-10.19"></textarea>'
    + '<div class="tk-drop" id="dv-drop" style="margin-top:6px">或拖入 / 点击选择文件（csv、txt、xlsx、xls）</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="dv-run">开始做图</button>'
    + '<button class="btn sm" id="dv-demo">示例数据</button>'
    + '<button class="btn sm" id="dv-csv">导出数据表</button></div>'
    + '<div class="tk-hint" id="dv-msg">第 1 列变量名、第 2 列带符号数值；正负号决定方向，绝对值决定长度。</div>'
    + '<div id="dv-grid"></div>');

  /* ---------------- 页签 2：图形设置（六组） ---------------- */
  let secSeq = 0;
  function sec(title, body) {
    return '<details class="wsec"' + (secSeq++ === 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({
        key: 'style.order', label: '排序方式', type: 'select',
        tip: '默认排成蝴蝶形：柱子离零线越远越长，左右两翼可直接比长短。',
        options: [{ v: 'out', t: '大值在外（蝴蝶形）' }, { v: 'in', t: '大值靠零线' },
          { v: 'value', t: '按带符号数值排' }, { v: 'data', t: '保持原表顺序' }],
      }, S.style.order)
      + TK.field({ key: 'style.posTop', label: '正值组在上', type: 'switch' }, S.style.posTop)
      + TK.field({ key: 'style.barRatio', label: '柱高比例', type: 'range', min: 0.12, max: 0.95, step: 0.02 }, S.style.barRatio)
      + TK.field({ key: 'style.grid', label: '竖向网格', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.rowLine', label: '行分隔线', type: 'switch' }, S.style.rowLine)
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
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="dv-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('坐标轴设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: '如 log2FC' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: '一般留空' }, S.style.ylab)
      + TK.field({ key: 'style.tickCount', label: '刻度数量', type: 'range', min: 3, max: 10, step: 1 }, S.style.tickCount)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.tickSize))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize)
      + TK.field({
        key: 'style.legendCount', label: '图例带条数', type: 'switch',
        tip: '显示"正值（10）/ 负值（10）"，读者一眼知道两组各多少条。',
      }, S.style.legendCount))
    + sec('图形颜色',
      TK.field({
        key: 'style.scheme', label: '配色方案', type: 'select',
        tip: '颜色只编码正负，不编码大小；换方案后仍可单独改两色。',
        options: Object.keys(DVB.SCHEME_NAMES).map((k) => ({ v: k, t: DVB.SCHEME_NAMES[k] })),
      }, S.style.scheme)
      + TK.field({ key: 'style.posColor', label: '正值颜色', type: 'color' }, S.style.posColor || '#FF0080')
      + TK.field({ key: 'style.negColor', label: '负值颜色', type: 'color' }, S.style.negColor || '#4000FF')
      + '<div class="tk-row"><button class="btn sm" id="dv-reset-color">按方案取色</button></div>'
      + TK.field({ key: 'style.labelSize', label: '变量名字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.labelColor', label: '变量名颜色', type: 'color' }, S.style.labelColor)
      + TK.field({
        key: 'style.labelBg', label: '变量名白底', type: 'switch',
        tip: '负值柱会从零线往左伸到名字下面，白底保证字仍可读；关掉则字直接压在柱子上。',
      }, S.style.labelBg)
      + TK.field({ key: 'style.showVal', label: '标数值', type: 'switch' }, S.style.showVal)
      + TK.field({ key: 'style.valSize', label: '数值字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.valSize)
      + TK.field({
        key: 'style.valDigits', label: '数值小数位', type: 'range', min: 0, max: 3, step: 1,
        tip: '图里所有数值用同一精度，5.10 就不会写成 5.1。',
      }, S.style.valDigits))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 520 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="dv-preset">参数复原</button>'
    + '<button class="btn sm primary" id="dv-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：一列变量、一列带符号数值（log2FC、CNV 增减、净流入流出都算）。'
      + '零线居中，正值往右、负值往左，长度是<b>绝对值</b>，方向是符号。</p>'
    + '<p><b>为什么两组分开排、不混排</b>：正负是两个性质。混在一起排，读者会把 2.1 和 −2.8 的长度差'
      + '当成量级差，其实一个上调一个下调。默认排成"蝴蝶形"：柱子离零线越远越长，左右两翼可以直接比长短。</p>'
    + '<p><b>变量名的白底片</b>：负值柱从零线往左伸，会伸到名字下面。名字垫了白色底片，所以负值柱'
      + '靠近零线的一小段被盖住 —— <b>柱长没有变</b>，要精确读数请开「标数值」或看悬停提示。</p>'
    + '<p><b>坐标轴</b>：两侧共用同一把尺（同一个刻度步长），刻度按数据向外取整到整步长，'
      + '所以左右不一定对称；不对称恰恰说明这一侧极值更大，不要误读成"零线没居中"。</p>'
    + '<p><b>数据格式</b>：两列 变量名 / 带符号数值。数值为 0 或缺失的行不画（0 没有方向），'
      + '状态栏会报跳过了几行。</p>'
    + '<p><b>颜色</b>：只编码正负，不编码数值大小；换成红蓝也不会改变任何一根柱子的长度。</p>'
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
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, false, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 12 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#dv-grid');
    if (el) el.innerHTML = gridOf(S.t1, 3);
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
    const ta = view.querySelector('#dv-text');
    try {
      S.t1 = parseText(ta ? ta.value : '');
      S.data = DVB.parseRows(S.t1);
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
      ui.setPlot(DVB.render(S.data, S.style));
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    const ord = { out: '大值在外', 'in': '大值靠零线', value: '按数值', data: '原顺序' }[S.style.order || 'out'];
    ui.setChips('<span class="chip ok">变量 <b>' + d.n + '</b></span>'
      + '<span class="chip">正 <b>' + d.nPos + '</b> / 负 <b>' + d.nNeg + '</b></span>'
      + '<span class="chip">极值 <b>' + DVB.fmtNum(d.vmin) + ' – ' + DVB.fmtNum(d.vmax) + '</b></span>'
      + '<span class="chip">' + ord + '</span>'
      + (d.skipped || d.zeros ? '<span class="chip">跳过 <b>' + (d.skipped + d.zeros) + '</b> 行</span>' : ''));
    ui.setStatus('正 ' + d.nPos + ' 条（' + DVB.fmtNum(d.posMax) + ' 以内）、负 ' + d.nNeg + ' 条（最低 '
      + DVB.fmtNum(d.negMin) + '）；零线两侧共用同一刻度尺，柱长 = 绝对值，' + ord + '排列。');
  }

  /* ---------------- 数据入口 ---------------- */
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/divbar/demo_data.json')).json();
      const ta = view.querySelector('#dv-text');
      if (ta) ta.value = d.rows.map((r) => r.join('\t')).join('\n');
      const msg = view.querySelector('#dv-msg');
      if (msg) msg.innerHTML = '示例数据：' + (d.rows.length - 1) + ' 个基因（AL390170 … SLITRK3），上调 10 / 下调 10。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      const ta = view.querySelector('#dv-text');
      if (ta) ta.value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#dv-run').addEventListener('click', run);
  view.querySelector('#dv-demo').addEventListener('click', loadDemo);
  view.querySelector('#dv-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(DVB.toCsv(S.data), 'diverging_bar_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#dv-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#dv-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  view.querySelector('#dv-reset-color').addEventListener('click', () => {
    S.style.posColor = null;
    S.style.negColor = null;
    syncDom();
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#dv-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#dv-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.divbar.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#dv-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#dv-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());

  ui.onExport(() => 'diverging_bar_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.divbar.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
