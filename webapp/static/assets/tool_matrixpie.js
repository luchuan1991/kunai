/* 多组相关性矩阵饼图页面（数据作图 → 饼图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，
 * 上传页里再分「数据一（主表）/ 数据二（分组表）」两张表。
 * 图形设置分区：图表设置 / 标题设置 / 坐标轴设置 / 图例设置 / 图形大小。
 */
Pages.tool_matrixpie = function (view, it) {
  const PRESET = {
    width: 760, height: 720,
    title: '', subtitle: '',
    titleSize: 15, titleColor: '#1c2230', titleBold: true, subSize: 10.5, subColor: '#6b7484',
    font: 'Arial', legSize: 8, legendColor: '#26303f',
    rowSize: 6.6, colSize: 6.6, labelColor: '#26303f', colRot: -90,
    pieScale: 0.92, barH: 11, showGroups: true, sort: 'group',
    showRowLab: true, showColLab: true, showLegend: true,
    classColors: {}, groupColors: {},
  };
  const S = {
    t1: null, t2: null, res: null, tab: '1', name: '',
    style: JSON.parse(JSON.stringify(PRESET)),
  };
  const ui = TK.shell(view, {
    title: it.name || '多组相关性矩阵饼图',
    sub: '把相关性热图的每个格子换成一枚小饼：正相关、负相关、不显著各占多少一眼看全',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="mx-name">文件名</label>'
    + '<input id="mx-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="mx-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="mx-demo" style="flex:1">示例数据</button></div></div>'
    + '<div class="tk-row" style="gap:6px;margin:10px 0 6px">'
    + '<button class="btn sm" data-tab1="1" id="mx-t1">数据一</button>'
    + '<button class="btn sm" data-tab1="2" id="mx-t2">数据二</button>'
    + '<span class="tk-hint" id="mx-dims" style="margin:0;margin-left:auto"></span></div>'
    + '<div id="mx-pane1">'
    + '  <div class="tk-drop" id="mx-drop1">主表：标签1 / 标签2 / 类别 / 数量'
    + '  <br><span style="font-size:11px;color:#8b94a5">长表，一行一个扇区</span></div>'
    + '  <div id="mx-grid1"></div>'
    + '  <div class="tk-hint" id="mx-msg1">四列固定顺序。</div>'
    + '</div>'
    + '<div id="mx-pane2" style="display:none">'
    + '  <div class="tk-drop" id="mx-drop2">分组表：标签 / 分组'
    + '  <br><span style="font-size:11px;color:#8b94a5">两列；主表里出现的每个标签都要有一行</span></div>'
    + '  <div id="mx-grid2"></div>'
    + '  <div class="tk-hint" id="mx-msg2">两列：标签 / 分组。</div>'
    + '</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="mx-run">上传</button>'
    + '<button class="btn sm" id="mx-csv">导出明细表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN_SEC = [0];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN_SEC.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('图表设置',
      TK.field({
        key: 'style.pieScale', label: '饼图大小', type: 'range', min: 0.3, max: 1, step: 0.01,
        tip: '饼的直径占格子边长的比例。1 = 相邻饼相切；0.9 左右留一点缝，密集时更好分辨。',
      }, S.style.pieScale)
      + TK.field({
        key: 'style.sort', label: '标签顺序', type: 'select',
        options: [{ v: 'group', t: '按分组排（同组连续）' }, { v: 'table', t: '按表格顺序' }],
        tip: '按分组排时，同一组的行列会连成一条色带，组间差异才看得出来；按表格顺序则保留你原来的排列。',
      }, S.style.sort)
      + TK.field({
        key: 'style.showGroups', label: '分组色条', type: 'switch',
        tip: '图上方与左侧那条彩色带，标出每个标签属于哪一组；关掉则只剩标签。',
      }, S.style.showGroups)
      + TK.field({
        key: 'style.barH', label: '色条粗细', type: 'range', min: 0, max: 24, step: 1,
      }, S.style.barH))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '请输入标题名' }, S.style.title)
      + TK.field({ key: 'style.subtitle', label: '副标题', type: 'text', ph: '请输入副标题名' }, S.style.subtitle)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 8, max: 26, step: 0.5 },
        S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><span><label>标题加粗</label></span>'
      + '<button class="btn sm" id="mx-bold">加粗</button></div>')
    + sec('坐标轴设置',
      TK.field({
        key: 'style.rowSize', label: '行标签字号', type: 'range', min: 3, max: 14, step: 0.2,
        tip: '左侧那一列标签的字号。标签多时自动缩到 6 号以下，想让字大就把画布调大。',
      }, S.style.rowSize)
      + TK.field({
        key: 'style.colSize', label: '列标签字号', type: 'range', min: 3, max: 14, step: 0.2,
      }, S.style.colSize)
      + TK.field({
        key: 'style.colRot', label: '列标签角度', type: 'select',
        options: [{ v: '-90', t: '竖排（-90°）' }, { v: '-45', t: '斜排（-45°）' }, { v: '0', t: '横排' }],
        tip: '竖排最省宽度；斜排短一些但会占更多上边距；横排只适合标签很少、名字很短的情况。',
      }, S.style.colRot)
      + TK.field({ key: 'style.labelColor', label: '标签颜色', type: 'color' }, S.style.labelColor)
      + TK.field({ key: 'style.showRowLab', label: '显示行标签', type: 'switch' }, S.style.showRowLab)
      + TK.field({ key: 'style.showColLab', label: '显示列标签', type: 'switch' }, S.style.showColLab))
    + sec('图例设置',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: ['Arial', 'Times', 'Georgia', 'SimHei', 'Microsoft YaHei'],
        tip: '整张图统一字体（标签、图例、标题都跟着）。投稿一般 Arial 或 Times。',
      }, S.style.font)
      + TK.field({
        key: 'style.legSize', label: '字号选择', type: 'range', min: 4, max: 16, step: 0.5,
        tip: '图例字号。图例画在右下角的空白区里（下三角矩阵本来就空着），不占图的面积。',
      }, S.style.legSize)
      + TK.field({ key: 'style.legendColor', label: '字体颜色', type: 'color' }, S.style.legendColor)
      + TK.field({
        key: 'style.showLegend', label: '显示图例', type: 'switch',
        tip: '左边三色是扇形的含义（正相关 / 负相关 / 不显著），右边是分组的颜色。',
      }, S.style.showLegend))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 400 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="mx-preset">参数复原</button>'
    + '<button class="btn sm primary" id="mx-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图在做什么</b>：普通相关性热图一个格子只能放一个数（一个 r 或一个 p），'
      + '矩阵饼图把格子换成小饼——格子还是「标签1 × 标签2」，但饼里能同时装下'
      + '正相关、负相关、不显著三种结论各占多少（比如 14 个数据集里 5 个正相关、9 个不显著）。'
      + '这是它相对热图唯一的价值：一格容纳多种关系，而不是一格的数值更大。</p>'
    + '<p><b>数据怎么填</b>：主表四列——标签1、标签2、类别、数量，一行一个扇形。'
      + '同一个 (标签1, 标签2) 会合并成一张饼，类别按名字认颜色'
      + '（含 Positive → 红，Negative → 蓝，Non-significant / ns → 灰），认不出的按调色板顺延。'
      + '分组表两列——标签、分组；<b>主表里出现的每个标签都必须在分组表里出现</b>，缺一个就报错（原卡片的要求）。</p>'
    + '<p><b>为什么是三角形</b>：A 与 B 的相关性和 B 与 A 是同一个数，画成方阵有一半是重复的。'
      + '这里按「行从上到下、列从左到右反向」排，对角线从右上拉到左下，只画对角线一侧；'
      + '对角线上是自己对自己的相关性（通常 100% 正相关，所以是一条红点串）。</p>'
    + '<p><b>分组色条</b>：上边与左边的彩带标出每个标签属于哪一组。默认按分组重排标签，'
      + '同组的行、列连成一整条，组内/组间的相关性强弱才看得清；'
      + '选「按表格顺序」则完全保留你给的顺序。</p>'
    + '<p><b>读图注意</b>：扇形面积是「占比」，不是数据集个数——同一张饼里 3/14 和 3/4 画出来一样大，'
      + '真要比较样本量，把鼠标停在饼上看提示（会写 n 与百分比）。饼本身很小，深色小块常只有一两度，'
      + '靠颜色位置判断方向、靠标签读具体数值。</p>'
    + '<p><b>方法学出处</b>：Zheng et al. 2022, <i>Nature Communications</i>（多组相关性矩阵饼图的原始图式）；'
      + 'Few 2007, <i>Save the Pies for Dessert</i>（角度与面积的判断误差）；'
      + 'Wilkinson 2005, <i>The Grammar of Graphics</i>（矩阵图式与分面）。</p>'
    + '</div>');

  /* ---------------- 逻辑 ---------------- */
  function letter(i) { return String.fromCharCode(65 + (i % 26)); }
  function cellHtml(v, isHead, isNum) {
    const t = v == null ? '' : String(v);
    return '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;max-width:170px;'
      + 'overflow:hidden;text-overflow:ellipsis;' + (isHead ? 'font-weight:600;' : '')
      + (isNum ? 'text-align:right;font-variant-numeric:tabular-nums;' : '') + '" title="'
      + TK.esc(t) + '">' + TK.esc(t) + '</td>';
  }
  function gridOf(rows, nColMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(Math.max.apply(null, rows.map((r) => r.length)), nColMax || 4);
    const nRow = Math.min(rows.length - 1, 10);
    let h = '<div style="max-height:200px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr>'
      + '<tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + head.slice(0, nCol).map((x) => cellHtml(x, true)).join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellHtml(v, false, j === rows[i].length - 1 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 10 行。</div>';
  }
  function renderGrid() {
    const dims = view.querySelector('#mx-dims');
    if (S.tab === '1') {
      const el = view.querySelector('#mx-grid1');
      if (el) el.innerHTML = gridOf(S.t1, 4);
      if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    } else {
      const el = view.querySelector('#mx-grid2');
      if (el) el.innerHTML = gridOf(S.t2, 2);
      if (dims) dims.textContent = S.t2 ? (S.t2.length - 1) + ' 行 × ' + Math.max(0, S.t2[0].length) + ' 列' : '未载入';
    }
    view.querySelector('#mx-t1').classList.toggle('primary', S.tab === '1');
    view.querySelector('#mx-t2').classList.toggle('primary', S.tab === '2');
    view.querySelector('#mx-pane1').style.display = S.tab === '1' ? '' : 'none';
    view.querySelector('#mx-pane2').style.display = S.tab === '2' ? '' : 'none';
  }
  function setTab(k) { S.tab = k; renderGrid(); }

  function setT1(rows, label) {
    S.t1 = rows;
    if (label) {
      S.name = label;
      const el = view.querySelector('#mx-name');
      if (el) el.value = label;
    }
    const msg = view.querySelector('#mx-msg1');
    if (msg) {
      msg.innerHTML = '主表：<b>' + (rows.length - 1) + '</b> 行 × '
        + Math.max(0, rows[0].length) + ' 列。';
    }
    renderGrid();
  }
  function setT2(rows, label) {
    S.t2 = rows;
    const msg = view.querySelector('#mx-msg2');
    if (msg) {
      msg.innerHTML = '分组表：<b>' + (rows.length - 1) + '</b> 行'
        + (label ? '（' + TK.esc(label) + '）' : '') + '。';
    }
    renderGrid();
  }

  function build() {
    const t = MX.parseTable(S.t1);
    const g = MX.parseGroups(S.t2, t.labels);
    const res = MX.compute(t, g, {
      sort: S.style.sort,
      classColors: S.style.classColors,
      groupColors: S.style.groupColors,
    });
    res.badRows = t.badRows;
    res.missing = g.missing;
    return res;
  }
  function paint() {
    if (!S.res) return;
    ui.setPlot(MX.fig(S.res, S.style));
  }
  function run() {
    if (!S.t1) { Tools.toast('先载入主表', true); return; }
    if (!S.t2) { Tools.toast('还要一张分组表（数据二）', true); setTab('2'); return; }
    try {
      S.res = build();
    } catch (e) {
      console.error(e);
      S.res = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(e.message) + '</div>');
      Tools.toast(e.message, true);
      return;
    }
    paint();
    const r = S.res;
    ui.setChips('<span class="chip ok">标签 <b>' + r.n + '</b></span>'
      + '<span class="chip">饼 <b>' + r.nNonEmpty + '</b></span>'
      + '<span class="chip">分组 <b>' + r.groups.length + '</b></span>'
      + '<span class="chip">每饼合计 <b>' + r.maxTotal + '</b></span>');
    const parts = [];
    parts.push('下三角 ' + r.nNonEmpty + ' 张饼，对角线为自身相关（通常 100% 正相关）');
    parts.push('扇区按占比画，鼠标停在饼上可看 n 与百分比');
    if (r.badRows) parts.push(r.badRows + ' 行数量不是数字，已跳过');
    ui.setStatus(parts.join('；'));
  }

  /* ---------------- 事件 ---------------- */
  view.querySelector('#mx-t1').addEventListener('click', () => setTab('1'));
  view.querySelector('#mx-t2').addEventListener('click', () => setTab('2'));
  view.querySelector('#mx-run').addEventListener('click', run);
  view.querySelector('#mx-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先载入数据', true); return; }
    Tools.download('相关性矩阵饼图_' + Tools.stamp() + '.csv', MX.csvOf(S.res), 'text/csv');
  });
  view.querySelector('#mx-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#mx-bold').classList.toggle('primary', !!S.style.titleBold);
    paint();
  });
  view.querySelector('#mx-preset').addEventListener('click', () => {
    const keepC = S.style.classColors, keepG = S.style.groupColors;
    S.style = JSON.parse(JSON.stringify(PRESET));
    S.style.classColors = keepC;
    S.style.groupColors = keepG;
    syncDom();
    if (S.res) { try { S.res = build(); } catch (e) { /* 保持旧结果 */ } paint(); }
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#mx-save').addEventListener('click', () => {
    try {
      const keep = JSON.parse(JSON.stringify(S.style));
      keep.classColors = {};
      keep.groupColors = {};
      localStorage.setItem('kunai.matrixpie.style', JSON.stringify(keep));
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
    const b = view.querySelector('#mx-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  /* 一个 xlsx 里若有第二张工作表，就当分组表直接填进去 */
  async function ingest(file) {
    try {
      const rows = await XLSXRead(file, 0);
      if (!rows || !rows.length) throw new Error('文件是空的');
      const wide = Math.max.apply(null, rows.map((r) => r.length));
      if (wide <= 3 && S.t1) {
        /* 只有两三列、且已经有主表 → 当分组表 */
        setT2(rows, file.name);
        renderGrid();
        Tools.toast('已按分组表载入（两列）');
      } else {
        setT1(rows, file.name);
        let second = null;
        try {
          const r2 = await XLSXRead(file, 1);
          if (r2 && r2.length > 1 && Math.max.apply(null, r2.map((r) => r.length)) <= 3) second = r2;
        } catch (e) { /* 单表文件，跳过 */ }
        if (second) {
          setT2(second, file.name + '（第 2 张表）');
          renderGrid();
          run();
        } else {
          setTab('2');
          Tools.toast('主表已载入，请再把分组表拖到「数据二」');
        }
      }
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }
  Tools.dropzone(view.querySelector('#mx-drop1'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.dropzone(view.querySelector('#mx-drop2'), '.xlsx,.xls,.csv,.tsv,.txt', (f) => ingest(f));
  view.querySelector('#mx-pick').addEventListener('click', () => {
    const el = view.querySelector('.tk-drop input[type=file]:not([disabled])');
    if (el) el.click();
  });

  ui.bind(S, (e) => {
    const k = (e && e.target && e.target.dataset && e.target.dataset.bind) || '';
    if (/^style\.(sort)$/.test(k) && S.t1 && S.t2) {
      try { S.res = build(); } catch (err) { /* 保持旧结果 */ }
    }
    paint();
  });
  ui.onExport(() => 'matrixpie_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.matrixpie.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved, { classColors: {}, groupColors: {} });
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    try {
      const r = await fetch('/static/tools/matrixpie/demo_data.json');
      const d = await r.json();
      setT1(d.rows, '示例 · 多组相关性矩阵饼图.xlsx');
      setT2(d.groups, '示例 · 分组表');
      run();
    } catch (e) {
      console.error(e);
    }
  })();
};
