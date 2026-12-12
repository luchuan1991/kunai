/* 动态排名图 页面（科研作图 → 基础分析 → 动态排名图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片五组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 * 数据：两列 —— 名称 / 数值；首行是表头还是数据会自动判断。
 */
Pages.tool_rankbar = function (view, it) {
  const S = { t1: null, parsed: null, data: null, style: Object.assign({}, RANKBAR.DEFAULT_STYLE) };
  const ui = TK.shell(view, {
    title: it.name || '动态排名图',
    sub: '一根条一个类目，按数值排队；条端标值，左轴标名',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="rb-name">文件名</label>'
    + '<input id="rb-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="rb-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="rb-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="rb-drop" style="margin-top:8px">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">两列：第一列名称、第二列数值，一行一个类目。'
    + '首行写不写表头都行，自动判断。<br>第三列以后的内容本卡不用。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="rb-dims" style="margin:0"></span></div>'
    + '<div id="rb-grid"></div>'
    + '<div class="tk-hint" id="rb-msg">数值读不出来的行会被跳过（不报错），'
    + '所以「少了几根条」先回头看第二列是不是混进了文字或空行。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="rb-run">上传</button>'
    + '<button class="btn sm" id="rb-csv">导出排名表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial（原卡片）' }, { v: 'Times New Roman', t: 'Times New Roman' },
          { v: 'Microsoft YaHei', t: '微软雅黑' }, { v: 'DengXian', t: '等线' },
          { v: 'SimHei', t: '黑体' }] }, S.style.font)
      + TK.field({ key: 'style.baseSize', label: '基础字号', type: 'range', min: 8, max: 26, step: 0.5,
        tip: '类目名、数值、刻度都跟这一档走。原卡片实测 14.5（截图 DPR 1.56，折回 CSS 约 9.3px）。' }, S.style.baseSize)
      + TK.field({ key: 'style.nameSize', label: '类目字号', type: 'range', min: 8, max: 26, step: 0.5 }, S.style.nameSize)
      + TK.field({ key: 'style.valSize', label: '数值字号', type: 'range', min: 8, max: 26, step: 0.5 }, S.style.valSize)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 8, max: 26, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.weight', label: '字重', type: 'select',
        options: [{ v: '400', t: '常规（原卡片）' }, { v: '600', t: '半粗' }, { v: '700', t: '加粗' }] }, S.style.weight)
      + TK.field({ key: 'style.nameColor', label: '类目颜色', type: 'color' }, S.style.nameColor)
      + TK.field({ key: 'style.valColor', label: '数值颜色', type: 'color',
        tip: '原卡片的数值是 #333，比类目名的纯黑浅一档。' }, S.style.valColor)
      + TK.field({ key: 'style.tickColor', label: '刻度颜色', type: 'color' }, S.style.tickColor))
    + sec('标题设置',
      TK.field({ key: 'style.titleOn', label: '显示标题', type: 'switch' }, S.style.titleOn)
      + TK.field({ key: 'style.title', label: '标题文字', type: 'text', ph: '留空则不显示' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 30, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold))
    + sec('图形设置',
      TK.field({ key: 'style.sort', label: '排序', type: 'select',
        tip: '排名图默认按数值从大到小。切「按表内顺序」就只画不排队，方便对照原表行序。',
        options: [{ v: 'desc', t: '数值降序（原卡片）' }, { v: 'asc', t: '数值升序' }, { v: 'asis', t: '按表内顺序' }] }, S.style.sort)
      + TK.field({ key: 'style.barRatio', label: '条高比例', type: 'range', min: 0.2, max: 0.95, step: 0.01,
        tip: '条高 ÷ 类目间距。原卡片 0.70（50.8px / 72.7px）。调到 0.95 条几乎贴在一起。' }, S.style.barRatio)
      + TK.field({ key: 'style.capR', label: '端头圆角', type: 'range', min: 0, max: 26, step: 0.5,
        tip: '原卡片的圆角只落在右端、左端贴着轴是直角（实测半径约 15.5）。调到 0 就是全直角。' }, S.style.capR)
      + TK.field({ key: 'style.valOn', label: '显示数值', type: 'switch' }, S.style.valOn)
      + TK.field({ key: 'style.valDec', label: '数值小数位', type: 'range', min: 0, max: 3, step: 1 }, S.style.valDec)
      + TK.field({ key: 'style.valGap', label: '数值离条距离', type: 'range', min: 0, max: 24, step: 0.5 }, S.style.valGap)
      + TK.field({ key: 'style.thousand', label: '千分位', type: 'switch',
        tip: '过万之后数字一长就难读，开这个会写成 12,345。' }, S.style.thousand)
      + TK.field({ key: 'style.yMax', label: '数值轴上界', type: 'number', num: true, ph: '自动' }, S.style.yMax)
      + TK.field({ key: 'style.yStep', label: '刻度间隔', type: 'number', num: true, ph: '自动' }, S.style.yStep)
      + TK.field({ key: 'style.pl', label: '左缘留白', type: 'range', min: 80, max: 360, step: 2,
        tip: '类目名太长被截断时调大。开着「自动外扩」时这只是下限。' }, S.style.pl)
      + TK.field({ key: 'style.gridOn', label: '竖向网格', type: 'switch',
        tip: '原卡片没有横轴基线、也没有横向网格，只有 5 条浅蓝灰竖线定标。' }, S.style.gridOn)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.axisOn', label: '左轴线', type: 'switch' }, S.style.axisOn)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.tickOn', label: '左轴短刻度', type: 'switch',
        tip: '每根条的上下边界各一道、含首尾，共 7 道，朝左伸 6px。' }, S.style.tickOn)
      + TK.field({ key: 'style.xtickGap', label: '刻度数字下移', type: 'range', min: 10, max: 44, step: 1 }, S.style.xtickGap)
      + TK.field({ key: 'style.axisTitleOn', label: '显示轴标题', type: 'switch' }, S.style.axisTitleOn)
      + TK.field({ key: 'style.axisTitle', label: '轴标题', type: 'text', ph: '（数量）' }, S.style.axisTitle)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 10, max: 28, step: 0.5 }, S.style.axisTitleSize))
    + sec('图形颜色',
      TK.field({ key: 'style.palette.0', label: '第 1 条', type: 'color', tip: '原卡片实测 #32cd32（CSS 的 limegreen）。' }, S.style.palette[0])
      + TK.field({ key: 'style.palette.1', label: '第 2 条', type: 'color', tip: '原卡片实测 #da70d6（orchid）。' }, S.style.palette[1])
      + TK.field({ key: 'style.palette.2', label: '第 3 条', type: 'color', tip: '原卡片实测 #ff7f50（coral）。' }, S.style.palette[2])
      + TK.field({ key: 'style.palette.3', label: '第 4 条', type: 'color', tip: '原卡片实测 #f5ad1d。' }, S.style.palette[3])
      + TK.field({ key: 'style.palette.4', label: '第 5 条', type: 'color', tip: '原卡片实测 #35ab33，比第 1 条深。' }, S.style.palette[4])
      + TK.field({ key: 'style.palette.5', label: '第 6 条', type: 'color', tip: '原卡片实测 #4587e7。' }, S.style.palette[5])
      + '<div class="tk-hint" style="margin:8px 0 4px">超过 6 个类目就按这 6 个颜色循环。一键换配色：</div>'
      + '<div class="tk-row" style="gap:6px;flex-wrap:wrap">'
      + '<button class="btn sm" data-pal="orig">原卡片</button>'
      + '<button class="btn sm" data-pal="morandi">莫兰迪</button>'
      + '<button class="btn sm" data-pal="cool">冷色</button>'
      + '<button class="btn sm" data-pal="warm">暖色</button>'
      + '<button class="btn sm" data-pal="mono">单色渐变</button></div>'
      + '<div class="tk-hint" style="margin-top:6px">排名图不必按名次配色 —— 颜色只用来分开类目，'
      + '所以同一套色板循环即可；要强调第一名，把它单独改深一档就行。</div>')
    + sec('图形大小',
      '<div class="tk-hint" style="margin:2px 0 8px">按设计稿 760×576 等比缩放，改宽高只影响输出尺寸，不改版式。</div>'
      + TK.field({ key: 'style.width', label: '画布宽', type: 'number', num: true, step: 20, min: 520 }, S.style.width)
      + TK.field({ key: 'style.height', label: '画布高', type: 'number', num: true, step: 20, min: 420 }, S.style.height)
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="rb-anim">播一次出场</button>'
    + '<button class="btn sm" id="rb-preset">参数复原</button>'
    + '<button class="btn sm primary" id="rb-save">参数保存</button></div>'
    + '<div class="tk-hint" style="margin-top:6px">出场动画只在屏幕上播，<b>导出默认静止</b>——'
    + 'PNG/PDF 拍到的是首帧，开着动画导出会得到一排空条。</div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图回答的是「谁排在前面」</b>，不是「谁比谁精确高多少」。'
      + '条形横着放的好处是类目名能完整写出来、不用斜着排，名字长也不挤；'
      + '数值贴在条端，读的时候眼睛不用回轴上去找刻度。代价是横向占地方，'
      + '超过 15 个类目就该换点图或者分面。</p>'
    + '<p><b>原卡片里有两个容易看错的细节</b>：一是<b>没有横轴基线</b> —— '
      + 'y=0 那条横线根本没有画，横向只靠几条竖网格定标；二是<b>条只有右端是圆的</b>，'
      + '左端贴着轴是直角。这两处我都按像素复现了，不是画漏。</p>'
    + '<p><b>轴的刻度是自动挑的</b>：按最大值算 5 档，原卡片 756 的量级正好落到 0–800、步长 200。'
      + '上界和步长都能手填；手填上界小于最大值时，超出的条会被裁在框外 —— 所以宁可留空，不要压顶。</p>'
    + '<p><b>数值跳行不是 bug</b>：第二列混了文字、空行、或写成「约 120」这类带修饰的值，'
      + '整行会被跳过。导出前建议看一眼左上角的「类目数」和原表行数对不对得上。</p>'
    + '<p><b>排序会改变颜色的含义</b>：颜色是按<b>名次</b>循环的，所以换排序方式后，'
      + '同一个类目会换颜色。要让颜色跟着类目走，就先把表按你想要的顺序排好，再用「按表内顺序」。</p>'
    + '<p><b>关于「动态」</b>：本卡的出场动画是条从轴端擦出来、数值随后淡入，'
      + '用 SMIL 写在 SVG 里，浏览器里能播、导出后是静止首帧。'
      + '真正的跨期排名动画（bar chart race）需要多期数据，一张静态表表达不了，本卡不做假动画。</p>'
    + '<p><b>平台示例表与预览图不是同一份数据</b>：原卡右侧表里是 A 42、B 41 … H 35 共 8 行，'
      + '而预览图上是 756/656/…/256 共 6 根条（等差 100 的合成值）。'
      + '本卡默认用预览图那份，保证「打开看到的」和「示例文件」一致。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, num2) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:120px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (num2 ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, 9);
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
        + rows[i].slice(0, nCol).map((v, j) => cell(v, false, typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '预览前 ' + nRow + ' 行 × ' + nCol + ' 列。</div>';
  }
  function renderGrid() {
    const el = view.querySelector('#rb-grid');
    const dims = view.querySelector('#rb-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.parsed = RANKBAR.parseRows(S.t1);
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.parsed) return;
    let svg;
    try {
      S.data = RANKBAR.build(S.parsed, S.style);
      svg = RANKBAR.render(S.data, S.style);
      ui.setPlot(svg);
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    const ax = RANKBAR.axisOf(d, S.style);
    const f = (v) => RANKBAR.withSep(RANKBAR.fmt(v, +S.style.valDec || 0), S.style.thousand);
    const chips = ['<span class="chip ok">类目 <b>' + d.n + '</b></span>'];
    chips.push('<span class="chip">最高 <b>' + f(d.bars[0] ? Math.max.apply(null, d.bars.map((b) => b.value)) : 0) + '</b></span>');
    chips.push('<span class="chip">最低 ' + f(Math.min.apply(null, d.bars.map((b) => b.value))) + '</span>');
    chips.push('<span class="chip">合计 ' + f(d.sum) + '</span>');
    ui.setChips(chips.join(''));

    const order = { desc: '数值降序', asc: '数值升序', asis: '按表内顺序' }[S.style.sort] || '数值降序';
    ui.setStatus(d.n + ' 个类目，' + order + '；数值轴 ' + f(ax.min) + '–' + f(ax.max)
      + '（步长 ' + f(ax.step) + '）；条高 ' + RANKBAR.fmt(d.n ? (RANKBAR.Y1 - RANKBAR.Y0) / d.n * (+S.style.barRatio || 0.7) : 0, 1)
      + 'px / 间距 ' + RANKBAR.fmt((RANKBAR.Y1 - RANKBAR.Y0) / Math.max(1, d.n), 1) + 'px');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#rb-name');
    if (nameEl) nameEl.value = label;
    const m = view.querySelector('#rb-msg');
    if (m) m.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + Math.max(0, rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/rankbar/demo_data.json')).json();
      setT1(d.rows, '示例数据（F 756 … A 256）');
      const m = view.querySelector('#rb-msg');
      if (m) m.innerHTML = '示例数据：6 个类目、等差 100 —— 和平台原卡片预览图同一份。'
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
  view.querySelector('#rb-pick').addEventListener('click', () => view.querySelector('#rb-drop').click());
  view.querySelector('#rb-demo').addEventListener('click', loadDemo);
  view.querySelector('#rb-run').addEventListener('click', run);
  view.querySelector('#rb-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(RANKBAR.toCsv(S.data), 'rankbar_' + Tools.stamp() + '.csv');
  });

  const PALS = {
    orig: ['#32cd32', '#da70d6', '#ff7f50', '#f5ad1d', '#35ab33', '#4587e7'],
    morandi: ['#8fa8a1', '#b9a0a6', '#c2ad8f', '#8d9bb5', '#a8a394', '#b6b0a2'],
    cool: ['#2f6f9f', '#3f8fb8', '#57a8c9', '#79c1d6', '#9ad4de', '#bfe6ea'],
    warm: ['#c0392b', '#d95f2b', '#e8833a', '#f2a541', '#f6c26b', '#f9d89c'],
    mono: ['#1f3b57', '#2d5773', '#3d7590', '#5293a9', '#6fb0c0', '#93cbd4'],
  };
  view.querySelectorAll('[data-pal]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const p = PALS[btn.dataset.pal];
      if (!p) return;
      S.style.palette = p.slice();
      syncDom();
      if (S.parsed) paint();
    });
  });

  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#rb-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.parsed) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#rb-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.rankbar.style', JSON.stringify(S.style));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  /* 出场动画：只在屏幕上播一遍，播完立刻回到静止版，免得导出拍到空条 */
  let animTimer = null;
  view.querySelector('#rb-anim').addEventListener('click', () => {
    if (!S.parsed) { Tools.toast('先载入数据', true); return; }
    if (animTimer) clearTimeout(animTimer);
    S.style.anim = true;
    paint();
    const n = S.parsed.n;
    const total = (n * (+S.style.animStagger || 0.09) + (+S.style.animDur || 0.6) + 0.25) * 1000;
    animTimer = setTimeout(() => {
      S.style.anim = false;
      paint();
      animTimer = null;
    }, total);
  });

  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null && v !== '') el.value = v;
      else if (v == null) el.value = '';
    });
    view.querySelectorAll('[data-for]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.for);
      el.textContent = v == null ? '' : v;
    });
  }

  Tools.dropzone(view.querySelector('#rb-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, () => { paint(); });
  ui.onExport(() => {
    S.style.anim = false;              /* 导出永远静止 */
    return 'rankbar_' + Tools.stamp();
  });

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.rankbar.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        if (!Array.isArray(S.style.palette) || S.style.palette.length < 6) S.style.palette = PRESET.palette.slice();
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
