/* 基础瀑布图 页面（数据作图 → 基础分析 → 基础瀑布图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片五组：图表设置 / 标题设置 / 坐标轴设置 / 标签设置 / 图形颜色。
 * 数据：两列「名称 + 数值」，数值可为负；末尾自动补一根 Total 柱。
 */
Pages.tool_wfall = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, WFALL.DEFAULT_STYLE) };
  const ui = TK.shell(view, {
    title: it.name || '基础瀑布图',
    sub: '每根柱从上一累计画到新累计；上升一段、下降一段，末尾合计柱收口',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    TK.field({ key: 'style.totalOn', label: '合计柱', type: 'switch',
      tip: '末尾补一根灰柱，从 0 画到总和。原卡片有，名称写 Total。' }, S.style.totalOn)
    + TK.field({ key: 'style.totalName', label: '合计柱名称', type: 'text', ph: 'Total' }, S.style.totalName)
    + '<div class="tk-field" style="display:block"><label for="wf-name">文件名</label>'
    + '<input id="wf-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="wf-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="wf-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="wf-drop" style="margin-top:8px">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">两列：A 名称（月份/环节）、B 数值。'
    + '数值为负就是下降段。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="wf-dims" style="margin:0"></span></div>'
    + '<div id="wf-grid"></div>'
    + '<div class="tk-hint" id="wf-msg">一行一步。合计 = 所有步的数值相加，不需要自己写 Total 行。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="wf-run">上传</button>'
    + '<button class="btn sm" id="wf-csv">导出累计表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.barRatio', label: '柱宽比例', type: 'range', min: 0.2, max: 1, step: 0.005,
        tip: '柱宽 ÷ 类目间距。原卡片实测 0.578（柱 28px / 间距 48.4px）。' }, S.style.barRatio)
      + TK.field({ key: 'style.barAlpha', label: '柱体透明度', type: 'range', min: 0.2, max: 1, step: 0.05 }, S.style.barAlpha)
      + TK.field({ key: 'style.barStrokeOn', label: '柱体描边', type: 'switch',
        tip: '原卡片每根柱有一圈比填充深一档的细边，靠它把相邻的深浅色分开。' }, S.style.barStrokeOn)
      + TK.field({ key: 'style.barStrokeAuto', label: '描边跟随柱色', type: 'switch',
        tip: '打开时描边自动取该柱颜色加深 28%，上升/下降/合计各自匹配。' }, S.style.barStrokeAuto)
      + TK.field({ key: 'style.barStroke', label: '描边颜色', type: 'color' }, S.style.barStroke)
      + TK.field({ key: 'style.barStrokeW', label: '描边粗细', type: 'range', min: 0.2, max: 3, step: 0.1 }, S.style.barStrokeW)
      + TK.field({ key: 'style.linkOn', label: '连接线', type: 'switch',
        tip: '前一根柱顶端到下一根柱起点的水平虚线，指明「这一步是从哪儿开始加/减的」。' }, S.style.linkOn)
      + TK.field({ key: 'style.linkColor', label: '连接线颜色', type: 'color',
        tip: '原卡片是很淡的灰 #e0e0e0，几乎只作视觉引导。' }, S.style.linkColor)
      + TK.field({ key: 'style.linkW', label: '连接线粗细', type: 'range', min: 0.4, max: 3, step: 0.1 }, S.style.linkW)
      + TK.field({ key: 'style.linkDash', label: '连接线线型', type: 'select',
        options: [{ v: '3 3', t: '虚线（原卡片）' }, { v: '', t: '实线' },
          { v: '1 2', t: '点线' }, { v: '6 3', t: '长虚线' }] }, S.style.linkDash))
    + sec('标题设置',
      TK.field({ key: 'style.titleOn', label: '显示标题', type: 'switch' }, S.style.titleOn)
      + TK.field({ key: 'style.title', label: '标题文字', type: 'text', ph: '留空则不显示' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 28, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold)
      + TK.field({ key: 'style.xTitle', label: 'X 轴标题', type: 'text', ph: '留空则不显示' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text', ph: '留空则不显示' }, S.style.yTitle)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 8, max: 24, step: 0.5 }, S.style.axisTitleSize)
      + TK.field({ key: 'style.axisTitleColor', label: '轴标题颜色', type: 'color' }, S.style.axisTitleColor))
    + sec('坐标轴设置',
      '<div class="tk-hint" style="margin:2px 0 8px">原卡片 Y 轴 0~1400、步长 100 —— 最高累计 1250，'
      + '留 10% 余量后取整档。三项留空即自动。</div>'
      + TK.field({ key: 'style.yMin', label: 'Y 最小值', type: 'number', num: true, ph: '自动' }, S.style.yMin)
      + TK.field({ key: 'style.yMax', label: 'Y 最大值', type: 'number', num: true, ph: '自动' }, S.style.yMax)
      + TK.field({ key: 'style.yStep', label: 'Y 刻度间隔', type: 'number', num: true, ph: '自动' }, S.style.yStep)
      + TK.field({ key: 'style.headroom', label: '轴顶余量', type: 'range', min: 0, max: 0.5, step: 0.01,
        tip: '自动轴时，最高累计再往上留多少比例。原卡片 0.10。' }, S.style.headroom)
      + TK.field({ key: 'style.baseSize', label: '刻度字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.baseSize)
      + TK.field({ key: 'style.tickWeight', label: '刻度字重', type: 'select',
        options: [{ v: '', t: '常规（原卡片）' }, { v: '600', t: '半粗' }, { v: '700', t: '加粗' }] }, S.style.tickWeight)
      + TK.field({ key: 'style.tickColor', label: '刻度颜色', type: 'color' }, S.style.tickColor)
      + TK.field({ key: 'style.gridOn', label: '显示网格', type: 'switch' }, S.style.gridOn)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color',
        tip: '原卡片是很淡的 #f0f0f0，横向竖向都画。' }, S.style.gridColor)
      + TK.field({ key: 'style.gridW', label: '网格粗细', type: 'range', min: 0.3, max: 3, step: 0.1 }, S.style.gridW)
      + TK.field({ key: 'style.gridXOn', label: '竖向网格', type: 'switch',
        tip: '落在类目分界上。关掉只剩横向网格，更像 ggplot 的 theme_minimal。' }, S.style.gridXOn)
      + TK.field({ key: 'style.axisOn', label: 'X 轴线', type: 'switch',
        tip: '原卡片只画底部一条淡蓝灰线（#d8e0f0），Y 轴没有实线。' }, S.style.axisOn)
      + TK.field({ key: 'style.axisColor', label: 'X 轴线颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.axisW', label: 'X 轴线粗细', type: 'range', min: 0.4, max: 3, step: 0.1 }, S.style.axisW)
      + TK.field({ key: 'style.xLabelOn', label: '显示类目名', type: 'switch' }, S.style.xLabelOn)
      + TK.field({ key: 'style.xRotate', label: '类目名旋转', type: 'select',
        options: [{ v: 0, t: '不旋转（原卡片）' }, { v: -45, t: '斜 45°' }, { v: -90, t: '竖排 90°' }] }, S.style.xRotate))
    + sec('标签设置',
      TK.field({ key: 'style.valOn', label: '显示数值', type: 'switch',
        tip: '写在柱子正中的白色数字，原卡片每根都有（含合计柱的 1 070）。' }, S.style.valOn)
      + TK.field({ key: 'style.valFont', label: '标签字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial（原卡片）' }, { v: 'Times New Roman', t: 'Times New Roman' },
          { v: 'Microsoft YaHei', t: '微软雅黑' }, { v: 'DengXian', t: '等线' }] }, S.style.valFont)
      + TK.field({ key: 'style.valSize', label: '标签字号', type: 'range', min: 5, max: 20, step: 0.5 }, S.style.valSize)
      + TK.field({ key: 'style.valColor', label: '标签颜色', type: 'color',
        tip: '深色柱配白字。若把柱色改成浅色，这里要换成深色，否则看不见。' }, S.style.valColor)
      + TK.field({ key: 'style.valDec', label: '小数位', type: 'range', min: 0, max: 3, step: 1 }, S.style.valDec)
      + TK.field({ key: 'style.valSep', label: '千分位分隔符', type: 'select',
        tip: '原卡片写成「1 070」——用空格分位，不是逗号。' ,
        options: [{ v: ' ', t: '空格（原卡片）' }, { v: ',', t: '逗号' },
          { v: '\u2009', t: '窄空格' }, { v: '', t: '不加' }] }, S.style.valSep)
      + TK.field({ key: 'style.valOutColor', label: '柱外标签颜色', type: 'color',
        tip: '柱高放不下字时（数值很小），标签会挪到柱外，用这个深色写。' }, S.style.valOutColor))
    + sec('图形颜色',
      TK.field({ key: 'style.upColor', label: '上升柱', type: 'color',
        tip: '原卡片实测 #544fc5。' }, S.style.upColor)
      + TK.field({ key: 'style.downColor', label: '下降柱', type: 'color',
        tip: '原卡片实测 #2caffe。' }, S.style.downColor)
      + TK.field({ key: 'style.totalColor', label: '合计柱', type: 'color',
        tip: '原卡片实测 #8c8c8c。' }, S.style.totalColor)
      + '<div class="tk-hint" style="margin:8px 0 4px">一键换配色（三色成套，改完仍可在上面单独微调）</div>'
      + '<div class="tk-row" style="gap:6px;flex-wrap:wrap">'
      + '<button class="btn sm" data-pal="up">紫 / 蓝 / 灰</button>'
      + '<button class="btn sm" data-pal="teal">青 / 橙 / 灰</button>'
      + '<button class="btn sm" data-pal="gray">墨绿 / 砖红 / 灰</button></div>'
      + '<div class="tk-hint" style="margin-top:6px">配色不是装饰：上升一段和下降一段必须能一眼分开，'
      + '且不要让红色单独承担「下降」——红绿混淆的人会读反。</div>')
    + sec('图形大小',
      '<div class="tk-hint" style="margin:2px 0 8px">按设计稿 780×800 等比缩放，改宽高只影响输出尺寸，不改版式。</div>'
      + TK.field({ key: 'style.width', label: '画布宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '画布高', type: 'number', num: true, step: 20, min: 320 }, S.style.height)
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="wf-preset">参数复原</button>'
    + '<button class="btn sm primary" id="wf-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：不是「每根柱从 0 起」，而是<b>接龙</b>。'
      + '第 1 步从 0 画到 200，第 2 步从 200 画到 300，第 5 步是 −100 就从 800 掉到 700。'
      + '所以每根柱的<b>下沿是上一步的累计、上沿是加上本步后的累计</b>，柱高才是本步的增减量。'
      + '末尾的灰色柱从 0 画到总和，把散落的段落收成一个总数。</p>'
    + '<p><b>为什么上升和下降要用两种颜色</b>：柱高只给「变化了多少」，不给「往哪边变」。'
      + '−100 和 +100 的柱高一样长，靠颜色才分得开。原卡片用深紫 #544fc5 表示上升、'
      + '亮蓝 #2caffe 表示下降 —— 这两个色在灰度打印下明度接近，所以正式出图建议再加一层面标识'
      + '（比如下降段用斜纹），或者在图注里写「蓝色为下降」。</p>'
    + '<p><b>合计柱为什么不接着上一根画</b>：合计是一个独立的总量，不是又一步增减。'
      + '它从 0 起、用中性灰，就是为了和过程段在视觉上分开。如果你想让合计接着上一段画（很多财务瀑布图这么做），'
      + '把「合计柱」关掉，自己在数据末尾加一行总计值即可。</p>'
    + '<p><b>连接线的作用</b>：那根很淡的水平虚线，把「上一段的终点」和「下一段的起点」连起来。'
      + '它是读图的锚点 —— 没有它，眼睛要在两根柱之间来回描高度。线越淡越好，'
      + '原卡片用 #e0e0e0 就是这个考虑，别调深。</p>'
    + '<p><b>累计口径要先定好</b>：这里的累计是从 0 起、按表里的行序一路加。'
      + '如果数据本身是「各月余额」而不是「各月增减」，柱高就成了「余额相减」，图会变得毫无意义。'
      + '画之前先确认表里是<b>增量</b>（flow）还是<b>存量</b>（stock）。</p>'
    + '<p><b>什么时候别用</b>：步数超过 20 步时柱会细到看不清标签，改横向条形瀑布或只标关键几步；'
      + '中间出现巨额正负抵消（比如 +5000 再 −4800）时，纵轴会被撑得很大，中间的小步全被压平，'
      + '这时应拆成两张图或改对数轴。</p>'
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
    const nCol = Math.min(head.length, 7);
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
    const el = view.querySelector('#wf-grid');
    const dims = view.querySelector('#wf-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = WFALL.build(WFALL.parseRows(S.t1), S.style);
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
      ui.setPlot(WFALL.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const w = S.data;
    const ax = WFALL.axisOf(w, S.style);
    const f = (v) => WFALL.fmt(v);
    let up = 0, down = 0;
    w.steps.forEach((st) => { if (!st.isTotal) { if (st.value < 0) down++; else if (st.value > 0) up++; } });
    const chips = ['<span class="chip ok">步骤 <b>' + w.rawN + '</b></span>'];
    chips.push('<span class="chip">升 ' + up + ' / 降 ' + down + '</span>');
    chips.push('<span class="chip">合计 <b>' + f(w.total) + '</b></span>');
    if (w.skipped) chips.push('<span class="chip">跳过 ' + w.skipped + ' 行</span>');
    ui.setChips(chips.join(''));

    let msg = w.rawN + ' 步' + (w.skipped ? '（跳过 ' + w.skipped + ' 行）' : '')
      + '，合计 ' + f(w.total) + (S.style.totalOn ? '（含合计柱）' : '（未画合计柱）')
      + '；Y 轴 ' + f(ax.min) + '–' + f(ax.max) + '（步长 ' + f(ax.step) + '）';
    if (w.rawN > 20) msg += '；步数偏多，标签可能挤在一起，可调柱宽或改横向';
    ui.setStatus(msg);
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#wf-name');
    if (nameEl) nameEl.value = label;
    const m = view.querySelector('#wf-msg');
    if (m) m.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + Math.max(0, rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/wfall/demo_data.json')).json();
      setT1(d.rows, '示例数据（month / Number）');
      const m = view.querySelector('#wf-msg');
      if (m) m.innerHTML = '示例数据：12 个月的增减，合计 1070 —— 和平台原卡片同一份。'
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
  view.querySelector('#wf-pick').addEventListener('click', () => view.querySelector('#wf-drop').click());
  view.querySelector('#wf-demo').addEventListener('click', loadDemo);
  view.querySelector('#wf-run').addEventListener('click', run);
  view.querySelector('#wf-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(WFALL.toCsv(S.data, S.style), 'wfall_' + Tools.stamp() + '.csv');
  });

  const PALS = {
    up: ['#544fc5', '#2caffe', '#8c8c8c'],
    teal: ['#1f9e8f', '#e8843c', '#8c8c8c'],
    gray: ['#2f5d50', '#b5533f', '#8c8c8c'],
  };
  view.querySelectorAll('[data-pal]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const p = PALS[btn.dataset.pal];
      if (!p) return;
      S.style.upColor = p[0]; S.style.downColor = p[1]; S.style.totalColor = p[2];
      syncDom();
      if (S.data) paint();
    });
  });

  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#wf-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#wf-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.wfall.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#wf-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, (path) => {
    /* 合计柱的开关/名称会改变柱的数量与累计结构，必须重建而不是重画 */
    if (path === 'style.totalOn' || path === 'style.totalName') { run(); return; }
    paint();
  });
  ui.onExport(() => 'wfall_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.wfall.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
