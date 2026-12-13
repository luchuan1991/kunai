/* 旭日饼图页面（数据作图 → 高阶分析）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，
 * 「图形设置」下按原卡片分组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 * 中心是旭日（多层环），最外层的每个节点挂一个环形饼，饼旁是它自己的图例。
 */
Pages.tool_sunburstpie = function (view, it) {
  const S = {
    t1: null, data: null, res: null, tab: '1', demo: null, labTouched: false,
    style: {
      width: 660, height: 560, font: 'Arial', title: '', titleSize: 13, titleColor: '#1c2230', titleBold: false,
      gap: 34, labelSize: 9, legendSize: 7.5, showPct: true, legend: true,
      centerLabel: 'total', colors: {}, pieColors: {},
    },
  };
  const ui = TK.shell(view, {
    title: it.name || '旭日饼图',
    sub: '中心旭日看层级占比，外圈小饼看每个分支的内部构成',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="sb-name">文件名</label>'
    + '<input id="sb-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="sb-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="sb-demo" style="flex:1">示例数据</button></div></div>'
    + '<div class="tk-drop" id="sb-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">前几列是层级（如 name / group），最后一列是数值。'
    + '3 列 → 中心 1 环 + 6 个饼；4 列 → 中心 2 环 + 饼</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="sb-dims" style="margin:0"></span></div>'
    + '<div id="sb-grid"></div>'
    + '<div class="tk-hint" id="sb-msg">只要一张表：层级列 + 数值列。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="sb-run">上传</button>'
    + '<button class="btn sm" id="sb-csv">导出汇总表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN_SEC = [0, 2, 3];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN_SEC.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  function ringNodes() {
    if (!S.res) return [];
    return S.res.tree.children.map((c) => c.name);
  }
  function pieNodes() {
    if (!S.res) return [];
    return S.res.pies.map((p) => p.node.name);
  }
  function paintColors() {
    const a = view.querySelector('#sb-ring-colors');
    const b = view.querySelector('#sb-pie-colors');
    if (!a || !b) return;
    const ring = ringNodes(), pies = pieNodes();
    a.innerHTML = ring.length
      ? ring.map((n, i) => '<div class="tk-field"><label title="' + TK.esc(n) + '" style="flex:1;'
        + 'overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' + TK.esc(n) + '</label>'
        + '<input type="color" data-rcol="' + TK.esc(n) + '" value="'
        + (S.style.colors[n] || SB.PAL1[i % SB.PAL1.length])
        + '" style="width:44px;height:22px;padding:1px;border:1px solid #dfe5f2;border-radius:4px;background:#fff"></div>').join('')
      : '<div class="tk-hint">先载入数据。</div>';
    b.innerHTML = pies.length
      ? pies.map((n, i) => '<div class="tk-field"><label title="' + TK.esc(n) + '" style="flex:1;'
        + 'overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' + TK.esc(n) + '</label>'
        + '<input type="color" data-pcol="' + i + '" value="'
        + (S.style.pieColors[i] || SB.PAL2[i % SB.PAL2.length])
        + '" style="width:44px;height:22px;padding:1px;border:1px solid #dfe5f2;border-radius:4px;background:#fff"></div>').join('')
      : '<div class="tk-hint">先载入数据。</div>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体更改', type: 'select',
        tip: '整张图的字体：环上的标签、饼的图例、标题都用它。投英文刊用 Arial / Times。',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 9, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="sb-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('图形设置',
      TK.field({
        key: 'style.gap', label: '饼图距旭日图距离', type: 'range', min: 8, max: 120, step: 2,
        tip: '中心旭日最外圈到外围小饼之间的空隙（像素）。饼多时留大一点，免得图例互相压。',
      }, S.style.gap)
      + TK.field({
        key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 16, step: 0.5,
        tip: '环上的名称与占比字号。扇区太窄放不下时会自动省略——不是漏画。',
      }, S.style.labelSize)
      + TK.field({
        key: 'style.legendSize', label: '图例标签字号', type: 'range', min: 5, max: 14, step: 0.5,
        tip: '外围每个饼旁边那组色块图例的字号。',
      }, S.style.legendSize)
      + TK.field({
        key: 'style.showPct', label: '显示占比', type: 'switch',
        tip: '环上第二行写占比（占全部数值的比例）。关掉只留名称。',
      }, S.style.showPct)
      + TK.field({
        key: 'style.legend', label: '显示饼图图例', type: 'switch',
        tip: '每个小饼旁列出它各片的名称。饼多、名长时可以关掉，改在正文里说明。',
      }, S.style.legend)
      + TK.field({
        key: 'style.centerLabel', label: '中心标签', type: 'text',
        tip: '中心孔里写的字。若第一列只有一个取值（如 overall），会自动用它当中心标签。',
      }, S.style.centerLabel))
    + sec('图形颜色',
      '<div class="tk-hint" style="margin:2px 0 6px">旭日图颜色</div>'
      + '<div id="sb-ring-colors"></div>'
      + '<div class="tk-hint" style="margin:10px 0 6px">饼图颜色（每片饼的基色，内部各片取它的明度梯度）</div>'
      + '<div id="sb-pie-colors"></div>'
      + '<div class="tk-row" style="margin-top:8px">'
      + '<button class="btn sm" id="sb-rand">随机变色</button>'
      + '<button class="btn sm" id="sb-reset">复位</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="sb-preset">参数复原</button>'
    + '<button class="btn sm" id="sb-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：中心是旭日图——每一环是一级层级，扇区角度等于该分支占全体的比例；'
      + '中心孔里写根节点（数据有唯一根时）或一个总称。最外一层的每个节点外侧挂一个小环形饼，'
      + '把它的下一级构成单独摊开来看。所以「整体怎么分」和「每个分支内部怎么分」一张图能同时读到。</p>'
    + '<p><b>数据怎么放</b>：前几列是层级，最后一列是数值。三列（name / group / value）→ 中心 1 环 + 每个 name 一个饼；'
      + '四列（root / g1 / g2 / value）→ 中心 2 环 + 每个 g2 一个饼。'
      + '第一列只有一个取值（如 overall）时，它当中心孔里的根名，环从第二列开始算。</p>'
    + '<p><b>扇区太小怎么办</b>：环上的名称与占比按扇形弦长判断，放不下就省略——'
      + '想看清这些小扇区，把图放大或调小「标签字号」，不要以为数据丢了。</p>'
    + '<p><b>饼的颜色</b>：每个外围饼有一个基色，饼内各片取这个基色的明度梯度，深浅顺序就是扇区顺序；'
      + '所以同一片饼里颜色只表示「第几片」，不表示数值——数值看角度。'
      + '跨饼比较时靠图例对名字，别靠颜色对。</p>'
    + '<p><b>方法学出处</b>：Shneiderman 1992（树图与层级可视化）；'
      + 'Munzner 2014《Visualization Analysis and Design》第 8 章（层级数据的空间填充与径向布局）；'
      + 'Ware 2012（角度与面积的比例判断误差）。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = '';
    i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, num) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:170px;overflow:hidden;text-overflow:ellipsis;'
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
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr>'
      + '<tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + head.slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 12 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#sb-grid');
    const dims = view.querySelector('#sb-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1, 4);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      const d = SB.parseTable(S.t1);
      S.data = d;
      S.res = SB.compute(d, {});
      /* 有唯一根时用根名当中心标签 */
      if (S.res.singleRoot) S.style.centerLabel = S.res.rootName;
      paintColors();
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.res) return;
    try {
      ui.setPlot(SB.fig(S.res, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const r = S.res;
    ui.setChips('<span class="chip ok">记录 <b>' + r.data.recs.length + '</b></span>'
      + '<span class="chip">层级 <b>' + r.data.nLevels + '</b></span>'
      + '<span class="chip">环 <b>' + r.rings.length + '</b></span>'
      + '<span class="chip">饼 <b>' + r.pies.length + '</b></span>'
      + '<span class="chip">合计 <b>' + r.total + '</b></span>');
    ui.setStatus('旭日 ' + r.rings.length + ' 环（' + r.data.levels.slice(0, r.rings.length).join(' → ') + '）'
      + '，外围 ' + r.pies.length + ' 个饼（按 ' + r.data.levels[r.data.nLevels - 1] + ' 拆）'
      + '；合计 ' + r.total + '。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#sb-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#sb-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/sunburstpie/demo_data.json')).json();
      S.demo = d.rows;
      setT1(d.rows, '示例数据（26 条，name / group / value）');
      view.querySelector('#sb-msg').innerHTML = '示例数据：<b>6</b> 个 Child、共 <b>26</b> 条记录，'
        + '每个 Child 下 3–6 个 group。换自己的数据点「选择文件」或直接拖进来。';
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
  view.querySelector('#sb-pick').addEventListener('click', () => view.querySelector('#sb-drop').click());
  view.querySelector('#sb-demo').addEventListener('click', loadDemo);
  view.querySelector('#sb-run').addEventListener('click', run);
  view.querySelector('#sb-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(SB.csvOf(S.res), 'sunburst_pie_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#sb-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#sb-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  view.addEventListener('input', (e) => {
    const t = e.target;
    if (!t || !t.dataset) return;
    if (t.dataset.rcol) { S.style.colors[t.dataset.rcol] = t.value; paint(); }
    if (t.dataset.pcol) { S.style.pieColors[Number(t.dataset.pcol)] = t.value; paint(); }
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#sb-rand').addEventListener('click', () => {
    S.style.colors = {};
    S.style.pieColors = {};
    ringNodes().forEach((n, i) => { S.style.colors[n] = SB.PAL1[(i + 2) % SB.PAL1.length]; });
    pieNodes().forEach((n, i) => { S.style.pieColors[i] = SB.PAL2[(i + 3) % SB.PAL2.length]; });
    paintColors();
    paint();
  });
  view.querySelector('#sb-reset').addEventListener('click', () => {
    S.style.colors = {};
    S.style.pieColors = {};
    paintColors();
    paint();
    Tools.toast('已恢复默认配色');
  });
  view.querySelector('#sb-preset').addEventListener('click', () => {
    const keepC = S.style.colors, keepP = S.style.pieColors;
    S.style = JSON.parse(JSON.stringify(PRESET));
    S.style.colors = keepC; S.style.pieColors = keepP;
    syncDom();
    if (S.res) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#sb-save').addEventListener('click', () => {
    try {
      const keep = JSON.parse(JSON.stringify(S.style));
      keep.colors = {}; keep.pieColors = {};
      localStorage.setItem('kunai.sunburstpie.style', JSON.stringify(keep));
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
    const b = view.querySelector('#sb-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
    paintColors();
  }
  Tools.dropzone(view.querySelector('#sb-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());
  ui.onExport(() => 'sunburst_pie_' + Tools.stamp());

  (async function init() {
    renderGrid();
    paintColors();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.sunburstpie.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved, { colors: {}, pieColors: {} });
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
