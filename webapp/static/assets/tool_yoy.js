/* 同比偏差图 页面（数据作图 → 基础分析 → 同比偏差图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片五组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 * 数据：固定三行 —— 第 1 行横轴维度、第 2、3 行两组数值。
 */
Pages.tool_yoy = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, YOY.DEFAULT_STYLE) };
  const ui = TK.shell(view, {
    title: it.name || '同比偏差图',
    sub: '一条横轴、三层叠看：原始值 → 差值 → 相对偏差',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    TK.field({ key: 'style.posBy', label: '顶层定位依据', type: 'select',
      tip: '原卡片的圆点实际是按 |B−A| 摆的（125.00% 比 108.33% 更靠近零线），标签才写百分比。'
        + '想改成「位置也按百分比」就切第二项。',
      options: [{ v: 'diff', t: '按差值 B−A' }, { v: 'pct', t: '按百分比' }] }, S.style.posBy)
    + '<div class="tk-field" style="display:block"><label for="yo-name">文件名</label>'
    + '<input id="yo-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="yo-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="yo-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="yo-drop" style="margin-top:8px">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">固定三行：首行维度（2017…），'
    + '第二行 A 组、第三行 B 组。<br>也认三列纵排：维度 / A / B，一行一个维度。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="yo-dims" style="margin:0"></span></div>'
    + '<div id="yo-grid"></div>'
    + '<div class="tk-hint" id="yo-msg">差值 = B − A，相对偏差 = (B − A) / A。'
    + 'A 为 0 的格算不出百分比，标签写「—」。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="yo-run">上传</button>'
    + '<button class="btn sm" id="yo-csv">导出差值表</button></div>');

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
        tip: 'Y 刻度、数值标签都跟这一档走。原卡片实测 15.5（截图 DPR 1.56，折回 CSS 约 10px）。' }, S.style.baseSize)
      + TK.field({ key: 'style.xSize', label: '横轴字号', type: 'range', min: 8, max: 26, step: 0.5 }, S.style.xSize)
      + TK.field({ key: 'style.pctSize', label: '百分比字号', type: 'range', min: 8, max: 26, step: 0.5 }, S.style.pctSize)
      + TK.field({ key: 'style.tickWeight', label: '字重', type: 'select',
        options: [{ v: '700', t: '加粗（原卡片）' }, { v: '600', t: '半粗' }, { v: '400', t: '常规' }] }, S.style.tickWeight)
      + TK.field({ key: 'style.tickColor', label: '轴标签颜色', type: 'color' }, S.style.tickColor)
      + TK.field({ key: 'style.valColor', label: '数值颜色', type: 'color' }, S.style.valColor)
      + TK.field({ key: 'style.pctColor', label: '百分比颜色', type: 'color',
        tip: '原卡片的百分比比数值浅一档（#5b5c5d），三层才分得出主次。' }, S.style.pctColor))
    + sec('标题设置',
      TK.field({ key: 'style.titleOn', label: '显示标题', type: 'switch' }, S.style.titleOn)
      + TK.field({ key: 'style.title', label: '标题文字', type: 'text', ph: '留空则不显示' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 30, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold))
    + sec('图形设置',
      TK.field({ key: 'style.barRatio', label: '底柱宽比', type: 'range', min: 0.15, max: 0.9, step: 0.005,
        tip: '柱宽 ÷ 类目间距。原卡片 0.367（36px / 98px）。' }, S.style.barRatio)
      + TK.field({ key: 'style.dodgeRatio', label: '两柱错位', type: 'range', min: 0, max: 0.6, step: 0.005,
        tip: 'A、B 两柱中心距 ÷ 类目间距，原卡片 0.204。调到 0 两柱完全重合，调到柱宽就是并排不重叠。' }, S.style.dodgeRatio)
      + TK.field({ key: 'style.diffBarRatio', label: '差值柱宽比', type: 'range', min: 0.1, max: 0.9, step: 0.005 }, S.style.diffBarRatio)
      + TK.field({ key: 'style.midHalf', label: '中层半幅', type: 'range', min: 20, max: 120, step: 1,
        tip: '零线到最远一根差值柱的距离（px）。原卡片 56.5。' }, S.style.midHalf)
      + TK.field({ key: 'style.topHalf', label: '顶层半幅', type: 'range', min: 20, max: 140, step: 1,
        tip: '零线到最远一个圆点的距离（px）。原卡片 58。' }, S.style.topHalf)
      + TK.field({ key: 'style.dotR', label: '圆点半径', type: 'range', min: 2, max: 16, step: 0.5 }, S.style.dotR)
      + TK.field({ key: 'style.stemW', label: '竖茎粗细', type: 'range', min: 0.4, max: 4, step: 0.1 }, S.style.stemW)
      + TK.field({ key: 'style.stemColor', label: '竖茎颜色', type: 'color' }, S.style.stemColor)
      + TK.field({ key: 'style.valOn', label: '显示原始值/差值', type: 'switch',
        tip: '关掉就只剩柱子和圆点，适合数据密的时候。' }, S.style.valOn)
      + TK.field({ key: 'style.pctOn', label: '显示百分比', type: 'switch' }, S.style.pctOn)
      + TK.field({ key: 'style.pctDec', label: '百分比小数位', type: 'range', min: 0, max: 3, step: 1 }, S.style.pctDec)
      + TK.field({ key: 'style.yMax', label: 'Y 轴上界', type: 'number', num: true, ph: '自动' }, S.style.yMax)
      + TK.field({ key: 'style.yStep', label: 'Y 刻度间隔', type: 'number', num: true, ph: '自动' }, S.style.yStep)
      + TK.field({ key: 'style.legendOn', label: '显示图例', type: 'switch' }, S.style.legendOn)
      + TK.field({ key: 'style.legendX', label: '图例 X', type: 'range', min: 600, max: 940, step: 1 }, S.style.legendX)
      + TK.field({ key: 'style.legendY', label: '图例 Y', type: 'range', min: 20, max: 520, step: 1 }, S.style.legendY)
      + TK.field({ key: 'style.xLabelOn', label: '显示横轴标签', type: 'switch' }, S.style.xLabelOn))
    + sec('图形颜色',
      TK.field({ key: 'style.aColor', label: 'A 组填充', type: 'color', tip: '原卡片实测 #959595。' }, S.style.aColor)
      + TK.field({ key: 'style.aAlpha', label: 'A 组不透明度', type: 'range', min: 0.2, max: 1, step: 0.05 }, S.style.aAlpha)
      + TK.field({ key: 'style.bColor', label: 'B 组填充', type: 'color', tip: '原卡片实测 #71b0a8。' }, S.style.bColor)
      + TK.field({ key: 'style.bAlpha', label: 'B 组不透明度', type: 'range', min: 0.2, max: 1, step: 0.05,
        tip: '原卡片 0.8 —— 两柱叠压处自动变深，就是这层透明度叠出来的，不是另配了一种颜色。' }, S.style.bAlpha)
      + TK.field({ key: 'style.posColor', label: '正差柱', type: 'color', tip: '原卡片实测 #00b04d。' }, S.style.posColor)
      + TK.field({ key: 'style.negColor', label: '负差柱', type: 'color', tip: '原卡片实测 #b80701。' }, S.style.negColor)
      + TK.field({ key: 'style.dotPosColor', label: '正偏差圆点', type: 'color' }, S.style.dotPosColor)
      + TK.field({ key: 'style.dotNegColor', label: '负偏差圆点', type: 'color' }, S.style.dotNegColor)
      + TK.field({ key: 'style.lineColor', label: '零线颜色', type: 'color',
        tip: '中、顶两条零线。原卡片与轴线同色 #939497。' }, S.style.lineColor)
      + '<div class="tk-hint" style="margin:8px 0 4px">一键换配色（改完仍可在上面单独微调）</div>'
      + '<div class="tk-row" style="gap:6px;flex-wrap:wrap">'
      + '<button class="btn sm" data-pal="orig">灰 / 青（原卡片）</button>'
      + '<button class="btn sm" data-pal="blue">灰 / 蓝</button>'
      + '<button class="btn sm" data-pal="warm">棕 / 橙</button></div>'
      + '<div class="tk-hint" style="margin-top:6px">同色系深浅两组更容易读「谁高谁低」；'
      + '两组都用饱和色时，重叠处会糊成第三种颜色。</div>')
    + sec('图形大小',
      '<div class="tk-hint" style="margin:2px 0 8px">按设计稿 980×640 等比缩放，改宽高只影响输出尺寸，不改版式。</div>'
      + TK.field({ key: 'style.width', label: '画布宽', type: 'number', num: true, step: 20, min: 520 }, S.style.width)
      + TK.field({ key: 'style.height', label: '画布高', type: 'number', num: true, step: 20, min: 380 }, S.style.height)
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="yo-preset">参数复原</button>'
    + '<button class="btn sm primary" id="yo-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>三层各看什么</b>：最下层是 A、B 两组原始值，只回答「量级多少」；'
      + '中层是 B−A 的差值柱，回答「差了多少」；顶层是棒棒糖，回答「差的比例有多大」。'
      + '三层共用一根横轴，眼睛不用换图就能从绝对值走到相对值。</p>'
    + '<p><b>重叠的两根柱不是画错</b>：A 灰柱先画、B 青柱后画并带 80% 的不透明度，'
      + '所以叠压段会自然变深一档。好处是两组柱的间距比并排更近、更省横向空间；'
      + '代价是 B 比 A 矮的时候，A 的下半截会被染上一层青色 —— 读数时看柱顶，不要看柱身颜色。</p>'
    + '<p><b>顶层的圆点位置要注意</b>：原卡片的圆点并不按百分比排 —— '
      + '2021 的 125.00% 反而比 2024 的 108.33% 更靠近零线，因为圆点距离零线的长度等于 |B−A| × 2.23。'
      + '也就是说，<b>圆点画的是差值、标签写的是百分比</b>。这是原平台的做法，'
      + '我按像素复现了它，同时把「按百分比定位」做成了可选项。'
      + '如果你要把这张图放进论文，建议用百分比定位 —— 否则读者会顺着线长去比较比例，读出来的结论是错的。</p>'
      + '<p><b>百分比的分母是 A</b>：(B−A)/A。A 为 0 时算不出，标签会写「—」，不是 0%。'
      + 'A 很小时百分比会爆掉（比如 A=1、B=11 就是 +1000%），这时顶层的半幅会被一个极端值撑满，'
      + '其余圆点全挤在零线附近 —— 遇到这种情况要么改用差值定位，要么把那一项剔除并在图注里说明。</p>'
    + '<p><b>差值为 0 别写成缺数据</b>：B 恰好等于 A 时柱子高度为 0，画面上看不到柱体，'
      + '但零线上会留一个标签。真要区分「没测」和「测了没差」，得在表里加标记，图上分不出来。</p>'
    + '<p><b>什么时候别用</b>：类目超过 12 个时三层都会挤，横轴标签要斜排；'
      + '两组量级差一个数量级（比如 A 是 10、B 是 1000）时，底层柱会把小的那组压成一条线，'
      + '这时应该拆成两张图，或者把相对偏差单独做成折线。</p>'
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
    const el = view.querySelector('#yo-grid');
    const dims = view.querySelector('#yo-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = YOY.build(YOY.parseRows(S.t1), S.style);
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
      ui.setPlot(YOY.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    const ax = YOY.axisOf(d, S.style);
    const f = (v) => YOY.fmt(v);
    let up = 0, down = 0;
    d.groups.forEach((g) => { if (g.diff > 0) up++; else if (g.diff < 0) down++; });
    const chips = ['<span class="chip ok">类目 <b>' + d.n + '</b></span>'];
    chips.push('<span class="chip">B 高 ' + up + ' / 低 ' + down + '</span>');
    chips.push('<span class="chip">最大差 <b>' + f(d.maxAbs) + '</b></span>');
    const noPct = d.groups.filter((g) => g.pct == null).length;
    if (noPct) chips.push('<span class="chip">A=0 的 ' + noPct + ' 项无百分比</span>');
    ui.setChips(chips.join(''));

    let msg = d.n + ' 个类目，' + d.aName + ' 对 ' + d.bName
      + '；底层 Y 轴 ' + f(ax.min) + '–' + f(ax.max) + '（步长 ' + f(ax.step) + '）'
      + '；差值 ' + f(Math.min.apply(null, d.groups.map((g) => g.diff)))
      + ' ~ ' + f(Math.max.apply(null, d.groups.map((g) => g.diff)));
    if (d.posBy === 'diff') msg += '；顶层圆点按差值定位（原卡片口径）';
    ui.setStatus(msg);
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#yo-name');
    if (nameEl) nameEl.value = label;
    const m = view.querySelector('#yo-msg');
    if (m) m.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + Math.max(0, rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/yoy/demo_data.json')).json();
      setT1(d.rows, '示例数据（A公司 / B公司 2017–2024）');
      const m = view.querySelector('#yo-msg');
      if (m) m.innerHTML = '示例数据：8 个年度、两家公司的对比 —— 和平台原卡片同一份。'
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
  view.querySelector('#yo-pick').addEventListener('click', () => view.querySelector('#yo-drop').click());
  view.querySelector('#yo-demo').addEventListener('click', loadDemo);
  view.querySelector('#yo-run').addEventListener('click', run);
  view.querySelector('#yo-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(YOY.toCsv(S.data, S.style), 'yoy_' + Tools.stamp() + '.csv');
  });

  const PALS = {
    orig: { a: '#959595', b: '#71b0a8' },
    blue: { a: '#9aa3ad', b: '#4a90c2' },
    warm: { a: '#a08c7a', b: '#d98c4a' },
  };
  view.querySelectorAll('[data-pal]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const p = PALS[btn.dataset.pal];
      if (!p) return;
      S.style.aColor = p.a; S.style.bColor = p.b;
      syncDom();
      if (S.data) paint();
    });
  });

  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#yo-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#yo-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.yoy.style', JSON.stringify(S.style));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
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

  Tools.dropzone(view.querySelector('#yo-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, (path) => {
    /* 换了定位依据要按新口径重算极值与半幅，不能只重画 */
    if (path === 'style.posBy') { run(); return; }
    paint();
  });
  ui.onExport(() => 'yoy_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.yoy.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
