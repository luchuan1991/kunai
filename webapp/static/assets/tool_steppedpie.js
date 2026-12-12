/* 高低错落三维阶梯饼图页面（科研作图 → 饼图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，
 * 「图形设置」下按原卡片分组：文本样式 / 图形颜色 / 图形设置 / 标题设置。
 * 面积（弧长）与高度同时编码数值——这是「阶梯」相对普通 3D 饼图的信息量所在。
 */
Pages.tool_steppedpie = function (view, it) {
  const PRESET = {
    width: 700, height: 460,
    title: '', subtitle: '',
    titleSize: 15, titleColor: '#1c2230', titleBold: true,
    subSize: 10.5, subColor: '#6b7484',
    font: 'Arial', labelSize: 9.5, labelMode: 'auto', labelColor: '#26303f', labelHalo: true,
    showLabel: true, labelName: true, labelValue: true, labelPct: true,
    legend: false, legendSize: 9, legendColor: '#26303f',
    tilt: 60, hMax: 0.46, hMin: 0.04, shade: 0.34, gap: 0.5,
    start: 90, sort: 'desc',
    colors: {},
  };
  const S = {
    t1: null, res: null, tab: '1', name: '',
    style: JSON.parse(JSON.stringify(PRESET)),
  };
  const ui = TK.shell(view, {
    title: it.name || '高低错落三维阶梯饼图',
    sub: '扇形面积看占比、扇形高度再看一次数值：高低错落的三维饼图',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="sp-name">文件名</label>'
    + '<input id="sp-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="sp-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="sp-demo" style="flex:1">示例数据</button></div></div>'
    + '<div class="tk-drop" id="sp-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">两列：名称 / 数值；名称可以是中文'
    + '（饼图靠标签区分，不像旭日图那样要求编码）</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="sp-dims" style="margin:0"></span></div>'
    + '<div id="sp-grid"></div>'
    + '<div class="tk-hint" id="sp-msg">两列：名称 / 数值。第一行是表头时可以随便写。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="sp-run">上传</button>'
    + '<button class="btn sm" id="sp-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN_SEC = [2];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN_SEC.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  function names() {
    if (!S.res) return [];
    return S.res.secs.map((s) => s.name);
  }
  function paintColors() {
    const box = view.querySelector('#sp-colors');
    if (!box) return;
    const list = names();
    if (!list.length) {
      box.innerHTML = '<div class="tk-hint">先载入数据，颜色按扇区顺序自动分配。</div>';
      return;
    }
    box.innerHTML = list.map((g, i) => '<div class="tk-field">'
      + '<label title="' + TK.esc(g) + '" style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">'
      + TK.esc(g) + '</label>'
      + '<input type="color" data-gcol="' + TK.esc(g) + '" value="'
      + (S.style.colors[g] || S.res.secs[i].color)
      + '" style="width:44px;height:22px;padding:1px;border:1px solid #dfe5f2;border-radius:4px;background:#fff">'
      + '</div>').join('');
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体', type: 'select',
        options: ['Arial', 'Times', 'Georgia', 'SimHei', 'Microsoft YaHei'],
        tip: '投稿图一般 Arial（西文）或 Times；中文标签用微软雅黑/黑体。选完立刻重排，标签宽度会跟着变。',
      }, S.style.font)
      + TK.field({
        key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 16, step: 0.5,
        tip: '扇形外侧「名称:(n=数值, 百分比)」的字号。扇区多、标签挤时先降这个，再考虑关掉名称。',
      }, S.style.labelSize)
      + TK.field({
        key: 'style.labelMode', label: '标签颜色', type: 'select',
        options: [{ v: 'auto', t: '跟随扇区颜色' }, { v: 'ink', t: '统一深色' }],
        tip: '跟随扇区色时标签与扇形同色（原图就是这样）；扇区颜色很浅时改「统一深色」更稳。',
      }, S.style.labelMode)
      + TK.field({ key: 'style.labelColor', label: '标签色', type: 'color' }, S.style.labelColor)
      + TK.field({
        key: 'style.labelHalo', label: '文字白边', type: 'switch',
        tip: '给标签文字加白色描边，压在图形或背景上都能读清。导出 PDF/SVG 后仍然保留。',
      }, S.style.labelHalo)
      + TK.field({
        key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 16, step: 0.5,
      }, S.style.legendSize))
    + sec('图形颜色',
      '<div class="tk-hint" style="margin:2px 0 6px">图形颜色（每个扇区一色）</div>'
      + '<div id="sp-colors"></div>'
      + '<div class="tk-row" style="margin-top:8px">'
      + '<button class="btn sm" id="sp-rand">随机变色</button>'
      + '<button class="btn sm" id="sp-reset">复位</button></div>')
    + sec('图形设置',
      TK.field({
        key: 'style.hMax', label: '扇形高度', type: 'range', min: 0.1, max: 0.85, step: 0.01,
        tip: '最高的那个扇区相对圆半径的柱高。0.46 接近原图观感；调大到 0.7 更夸张，调小到 0.2 更像普通 3D 饼图。',
      }, S.style.hMax)
      + TK.field({
        key: 'style.hMin', label: '基础厚度', type: 'range', min: 0, max: 0.3, step: 0.01,
        tip: '占比最小的扇区也留一点厚度，否则贴平、看不出是柱子。设 0 时高度严格正比于数值。',
      }, S.style.hMin)
      + TK.field({
        key: 'style.tilt', label: '俯视角度', type: 'range', min: 20, max: 80, step: 1,
        tip: '越大越像从正上方看（饼更圆、柱高越不明显）；越小越侧视（柱高更突出、顶面变窄）。60 是常规观感。',
      }, S.style.tilt)
      + TK.field({
        key: 'style.gap', label: '扇区间隙', type: 'range', min: 0, max: 3, step: 0.1,
        tip: '每个扇区两侧各让出半个间隙（度）。加一点缝隙能让相邻扇区不糊在一起，原图约 0.5°。',
      }, S.style.gap)
      + TK.field({
        key: 'style.shade', label: '侧壁明暗', type: 'range', min: 0, max: 0.65, step: 0.01,
        tip: '柱壁相对顶面的加深比例。0.34 有明确的立体感；调小更平、调大会显脏（纯黑侧影）。',
      }, S.style.shade)
      + TK.field({
        key: 'style.start', label: '起始角', type: 'range', min: 0, max: 360, step: 5,
        tip: '第一个扇区的起点，90 = 12 点方向、顺时针排。把高位扇区转到后面、低位转到前面，台阶看得最清楚。',
      }, S.style.start)
      + TK.field({
        key: 'style.sort', label: '排序', type: 'select',
        options: [{ v: 'desc', t: '按数值降序' }, { v: 'asc', t: '按数值升序' }, { v: 'table', t: '按表格顺序' }],
        tip: '降序时最大的扇区从起始角开始、依次类减；想保留分组原本的先后就选「按表格顺序」。',
      }, S.style.sort)
      + TK.field({ key: 'style.showLabel', label: '显示标签', type: 'switch' }, S.style.showLabel)
      + TK.field({ key: 'style.labelName', label: '标签含名称', type: 'switch' }, S.style.labelName)
      + TK.field({ key: 'style.labelValue', label: '标签含数值', type: 'switch' }, S.style.labelValue)
      + TK.field({ key: 'style.labelPct', label: '标签含百分比', type: 'switch' }, S.style.labelPct)
      + TK.field({
        key: 'style.legend', label: '显示图例', type: 'switch',
        tip: '图例放在画布右侧竖排。标签已经带颜色和名字时可以不显示，省出宽度给饼。',
      }, S.style.legend)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 300 }, S.style.height))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '请输入标题名' }, S.style.title)
      + TK.field({ key: 'style.subtitle', label: '副标题', type: 'text', ph: '请输入副标题名' }, S.style.subtitle)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 8, max: 26, step: 0.5 },
        S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><span><label>标题加粗</label></span>'
      + '<button class="btn sm" id="sp-bold">加粗</button></div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="sp-preset">参数复原</button>'
    + '<button class="btn sm primary" id="sp-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图比普通 3D 饼图多给了什么</b>：普通 3D 饼图只用扇形面积（弧长）编码占比；'
      + '阶梯饼图把每个扇形按自身数值拉成不同高度的柱，于是「面积看比例、高度再看一次数值」。'
      + '代价是量感：人对面积的判断本来就不准，再叠一层高度会觉得差异比实际更大——'
      + '所以标签里同时写了 n 与百分比，别只靠眼睛比体积。</p>'
    + '<p><b>数据要求</b>：两列，名称 + 数值。数值必须是非负数字（空值当 0，负值会被跳过并提示），'
      + '不要带 %、逗号、千分位或科学计数法。名称没有限制，中文可以直接写——'
      + '饼图靠标签与图例区分扇区，不像旭日图那样要求「分组必须连续」。</p>'
    + '<p><b>高度怎么算</b>：h = hMin + (hMax − hMin) × 数值/最大值。也就是说最高那根柱子不是「100%」，'
      + '而是「本图最大的那个」。同一批数据换一份最大值，所有柱子会整体等比例变高或变矮，'
      + '所以跨图比高矮没有意义，比同一张图内的相对高矮才有意义。</p>'
    + '<p><b>为什么有的柱子被挡住</b>：三维图有前后关系。高位扇区排在前面会挡住后面的柱子和台阶面。'
      + '把「起始角」转一下、或把「排序」换成升序，让低位的扇区落在正前方，台阶就全露出来了。'
      + '这不是画错，是三维投影的必然。</p>'
    + '<p><b>消隐口径</b>：正交投影（不透视）；每个扇形画顶面、外弧柱壁、与相邻扇区的高差台阶面；'
      + '柱壁只画朝向观察者的那半圈，台阶面按法线做背面剔除；扇区之间按中角的 sin 从后往前画。'
      + '同一视角下与 R 的 <i>plotrix::pie3D</i> 思路一致，但不做透视缩放。</p>'
    + '<p><b>方法学出处</b>：Tufte 1983《The Visual Display of Quantitative Information》'
      + '（3D 装饰对数据判断的干扰）；Few 2007 <i>Save the Pies for Dessert</i>（面积/角度编码的误差）；'
      + 'Ware 2012《Information Visualization》第 5 章（深度线索与体积判断偏差）。</p>'
    + '</div>');

  /* ---------------- 逻辑 ---------------- */
  function letter(i) { return String.fromCharCode(65 + (i % 26)); }
  function cell(v, isHead, isNum) {
    const t = v == null ? '' : String(v);
    return '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;max-width:150px;'
      + 'overflow:hidden;text-overflow:ellipsis;' + (isHead ? 'font-weight:600;' : '')
      + (isNum ? 'text-align:right;font-variant-numeric:tabular-nums;' : '') + '" title="'
      + TK.esc(t) + '">' + TK.esc(t) + '</td>';
  }
  function gridOf(rows, nColMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 3);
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
    const el = view.querySelector('#sp-grid');
    const dims = view.querySelector('#sp-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1, 3);
  }
  function setT1(rows, label) {
    S.t1 = rows;
    S.name = label;
    const nameEl = view.querySelector('#sp-name');
    if (nameEl) nameEl.value = label;
    const msg = view.querySelector('#sp-msg');
    if (msg) {
      msg.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
        + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    }
    renderGrid();
  }

  function computeAll() {
    const t = SP.parseTable(S.t1);
    const res = SP.compute(t, {
      colors: S.style.colors,
      gap: +S.style.gap,
      startAngle: +S.style.start,
      sort: S.style.sort,
    });
    res.badRows = t.badRows;
    res.negRows = t.negRows;
    res.inputRows = t.items.length + t.badRows + t.negRows;
    return res;
  }

  function paint() {
    if (!S.res) return;
    const st = Object.assign({}, S.style, {
      labelColor: S.style.labelMode === 'auto' ? '' : S.style.labelColor,
      legendColor: S.style.legendColor,
    });
    ui.setPlot(SP.fig(S.res, st));
  }

  function run() {
    if (!S.t1) { Tools.toast('先载入数据', true); return; }
    try {
      S.res = computeAll();
    } catch (e) {
      console.error(e);
      S.res = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(e.message) + '</div>');
      Tools.toast(e.message, true);
      paintColors();
      return;
    }
    paintColors();
    paint();
    const r = S.res;
    const big = r.secs.reduce((a, b) => (b.value > a.value ? b : a), r.secs[0]);
    const small = r.secs.reduce((a, b) => (b.value < a.value ? b : a), r.secs[0]);
    ui.setChips('<span class="chip ok">扇区 <b>' + r.n + '</b></span>'
      + '<span class="chip">合计 <b>' + SP.fmtNum(r.total) + '</b></span>'
      + '<span class="chip">最高 <b>' + TK.esc(big.name) + ' ' + SP.fmtNum(big.value) + '</b></span>'
      + '<span class="chip">最低 <b>' + TK.esc(small.name) + ' ' + SP.fmtNum(small.value) + '</b></span>');
    const parts = [];
    parts.push('柱高按数值线性映射：最高 ' + TK.esc(big.name) + ' 取 ' + (+S.style.hMax || 0.46) + '×半径，'
      + '最低 ' + TK.esc(small.name) + ' 约 ' + Math.round((+S.style.hMin || 0) * 100) + '%×半径');
    parts.push('占比 ' + (big.frac * 100).toFixed(2) + '% / ' + (small.frac * 100).toFixed(2) + '%');
    if (r.badRows) parts.push(r.badRows + ' 行数值不是数字，已跳过');
    if (r.negRows) parts.push(r.negRows + ' 行是负值，已跳过');
    ui.setStatus(parts.join('；'));
  }

  /* ---------------- 事件 ---------------- */
  view.querySelector('#sp-run').addEventListener('click', run);
  view.querySelector('#sp-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先载入数据', true); return; }
    Tools.download('阶梯饼图_' + Tools.stamp() + '.csv', SP.csvOf(S.res), 'text/csv');
  });
  view.querySelector('#sp-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#sp-bold').classList.toggle('primary', !!S.style.titleBold);
    paint();
  });
  view.querySelector('#sp-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    paintColors();
    if (S.res) { S.res = computeAll(); paint(); }
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#sp-save').addEventListener('click', () => {
    try {
      const keep = JSON.parse(JSON.stringify(S.style));
      keep.colors = {};
      localStorage.setItem('kunai.steppedpie.style', JSON.stringify(keep));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  view.querySelector('#sp-rand').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先载入数据', true); return; }
    const pal = SP.PAL.slice().sort(() => Math.random() - 0.5);
    S.res.secs.forEach((s, i) => { S.style.colors[s.name] = pal[i % pal.length]; });
    paintColors();
    S.res = computeAll();
    paint();
    Tools.toast('已随机换色（要留存请点「参数保存」）');
  });
  view.querySelector('#sp-reset').addEventListener('click', () => {
    S.style.colors = {};
    paintColors();
    if (S.res) { S.res = computeAll(); paint(); }
    Tools.toast('配色已回到默认色板');
  });
  view.querySelector('#sp-colors').addEventListener('input', (e) => {
    const el = e.target;
    if (!el.dataset || !el.dataset.gcol) return;
    S.style.colors[el.dataset.gcol] = el.value;
    if (S.res) { S.res = computeAll(); paint(); }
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
    const b = view.querySelector('#sp-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
    paintColors();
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
  Tools.dropzone(view.querySelector('#sp-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  view.querySelector('#sp-pick').addEventListener('click', () => {
    const f = view.querySelector('#sp-drop input[type=file]');
    if (f) f.click();
  });

  ui.bind(S, () => {
    if (S.res) {
      /* 排序/间隙/起始角变了要重算角度；纯样式变化直接重画 */
      try { S.res = computeAll(); } catch (e) { /* 保持旧结果 */ }
    }
    paint();
    if (S.res) paintColors();
  });
  ui.onExport(() => 'steppedpie_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.steppedpie.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved, { colors: {} });
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    try {
      const r = await fetch('/static/tools/steppedpie/demo_data.json');
      const d = await r.json();
      setT1(d.rows, '示例 · 高低错落三维阶梯饼图.xlsx');
      run();
    } catch (e) {
      console.error(e);
    }
  })();
};
