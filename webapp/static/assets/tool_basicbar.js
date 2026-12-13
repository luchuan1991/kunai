/* 基础条形图页面（数据作图 → 基础分析 → 柱状/条形）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，图形设置六组：
 * 图表设置 / 标题设置 / 坐标轴设置 / 标签设置 / 图形颜色 / 图形大小。
 */
Pages.tool_basicbar = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, BRB.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '基础条形图',
    sub: '排好序再画：一根柱子一个变量，柱长比大小',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>把表格粘进来</b></div>'
    + '<textarea class="tk-input tk-area" id="bb-text" spellcheck="false" wrap="off" style="height:132px" '
    + 'placeholder="两列：名称 / 数值（可带表头）：&#10;name&#9;value&#10;KIF2C&#9;24"></textarea>'
    + '<div class="tk-drop" id="bb-drop" style="margin-top:6px">或拖入 / 点击选择文件（csv、txt、xlsx、xls）</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="bb-run">开始做图</button>'
    + '<button class="btn sm" id="bb-demo">示例数据</button>'
    + '<button class="btn sm" id="bb-csv">导出数据表</button></div>'
    + '<div class="tk-hint" id="bb-msg">第 1 列变量名、第 2 列数值。同名多行会各画一根柱子，不合并。</div>'
    + '<div id="bb-grid"></div>');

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
        tip: '排序只改变柱子顺序，不改数值；图注里建议写 "sorted by value"。',
        options: [{ v: 'asc', t: '升序（小→大）' }, { v: 'desc', t: '降序（大→小）' },
          { v: 'data', t: '保持原表顺序' }],
      }, S.style.order)
      + TK.field({ key: 'style.barRatio', label: '柱宽比例', type: 'range', min: 0.1, max: 0.95, step: 0.02 }, S.style.barRatio)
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
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="bb-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('坐标轴设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: '如 基因' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: '如 数值' }, S.style.ylab)
      + TK.field({ key: 'style.tickCount', label: '刻度数量', type: 'range', min: 3, max: 10, step: 1 }, S.style.tickCount)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.tickSize))
    + sec('标签设置',
      TK.field({ key: 'style.showVal', label: '柱顶标数值', type: 'switch' }, S.style.showVal)
      + TK.field({ key: 'style.valSize', label: '数值字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.valSize)
      + TK.field({ key: 'style.labelSize', label: '变量名字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({
        key: 'style.labelRotate', label: '变量名角度', type: 'range', min: -90, max: 0, step: 5,
        tip: '0 表示水平（变量少时用），-45 是变量多时的常用角度。',
      }, S.style.labelRotate)
      + TK.field({ key: 'style.labelColor', label: '变量名颜色', type: 'color' }, S.style.labelColor))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        tip: '每个变量一色，是身份标识；变量多于色数时会循环重复。',
        options: Object.keys(BRB.PALETTE_NAMES).map((k) => ({ v: k, t: BRB.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + TK.field({ key: 'style.edgeW', label: '白描边粗细', type: 'range', min: 0, max: 3, step: 0.1 }, S.style.edgeW))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 480 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="bb-preset">参数复原</button>'
    + '<button class="btn sm primary" id="bb-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：一列变量、一列数值，按数值排好序后画成柱子 —— '
      + '最基本的"比大小"图，也是审稿人最不会挑刺的一种。</p>'
    + '<p><b>排序的意义与代价</b>：排序让"谁大谁小"一眼可见，代价是<b>丢掉了原来的顺序</b>。'
      + '如果顺序本身有含义（时间、剂量、通路顺序），请把「排序方式」切成"保持原表顺序"，'
      + '并在图注里说明是否排序。</p>'
    + '<p><b>颜色不是数据</b>：每个变量一色，纯粹是身份标识；变量多于配色数时会循环重复，'
      + '重复的两种颜色不代表同一组。要表达分组请用分组柱状图或加图例。</p>'
    + '<p><b>数据格式</b>：两列 名称 / 数值。同名多行会各画一根柱子（不合并、不求平均），'
      + '因为原始表里本来就是两条记录。</p>'
    + '<p><b>边界</b>：柱子从 0 起，长度才可比 —— 这张卡不支持截断纵轴；'
      + '数值差异悬殊、矮柱子看不见时，请改用「多组截断柱状图」或对数轴。</p>'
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
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, false, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 12 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#bb-grid');
    if (el) el.innerHTML = gridOf(S.t1, 4);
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
    const ta = view.querySelector('#bb-text');
    try {
      S.t1 = parseText(ta ? ta.value : '');
      S.data = BRB.parseRows(S.t1);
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
      ui.setPlot(BRB.render(S.data, S.style));
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    const ord = { asc: '升序', desc: '降序', data: '原顺序' }[S.style.order || 'asc'];
    ui.setChips('<span class="chip ok">变量 <b>' + d.n + '</b></span>'
      + '<span class="chip">数值 <b>' + d.vmin + '–' + d.vmax + '</b></span>'
      + '<span class="chip">' + ord + '</span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.n + ' 个变量（同名多行各自成柱），数值 ' + d.vmin + '–' + d.vmax
      + '；按' + ord + '排列，柱长从 0 起算、颜色仅作变量标识。');
  }

  /* ---------------- 数据入口 ---------------- */
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/basicbar/demo_data.json')).json();
      const ta = view.querySelector('#bb-text');
      if (ta) ta.value = d.rows.map((r) => r.join('\t')).join('\n');
      const msg = view.querySelector('#bb-msg');
      if (msg) msg.innerHTML = '示例数据：' + (d.rows.length - 1) + ' 条记录（KIF2C / UBE2C / … / CDC20）。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      const ta = view.querySelector('#bb-text');
      if (ta) ta.value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#bb-run').addEventListener('click', run);
  view.querySelector('#bb-demo').addEventListener('click', loadDemo);
  view.querySelector('#bb-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(BRB.toCsv(S.data), 'basic_bar_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#bb-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#bb-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#bb-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#bb-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.basicbar.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#bb-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#bb-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());

  ui.onExport(() => 'basic_bar_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.basicbar.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
