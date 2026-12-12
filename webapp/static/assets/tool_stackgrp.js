/* 分组堆积柱状图页面（科研作图 → 基础分析 / 柱状）
 *
 * 两张表：数据一（变量 × 分组宽表）+ 数据二（分组 → 二次分组）。
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，
 * 图形设置按截图分五组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 */
Pages.tool_stackgrp = function (view, it) {
  /* 一张页面服务两张卡：计数型（stack_group）与百分比型（stack_group_pct）。
   * 百分比型把柱高归一到 100%，并把图例换成右侧单栏分页（与平台截图一致）。 */
  const isAbund = String(it.id || '').indexOf('abund') >= 0;
  const isPct = !isAbund && String(it.id || '').indexOf('pct') >= 0;
  const S = {
    t1: null, t2: null, data: null, tab: 1,
    l1: '', l2: '',
    style: Object.assign({}, SBG.DEFAULT_STYLE,
      isAbund
        ? { percent: true, barWidth: 1, whiteEdge: 0.3, bandPos: 'bottom', showXLabel: false,
          methodLabel: 'Relative', legendMode: 'off', xLabelRotate: 0, bandHeight: 14 }
        : (isPct ? { percent: true, legendMode: 'paged', legendSize: 7, xLabelRotate: 0, yTitle: 'Y轴' } : {})),
  };
  const ui = TK.shell(view, {
    title: it.name || (isAbund ? '物种丰度堆积柱状图' : (isPct ? '分组百分比堆积柱状图' : '分组堆积柱状图')),
    sub: isAbund
      ? '每个样本一根 100% 堆叠柱，轴下方色带标出分组、再挂一条方法说明；样本上千条也能画'
      : (isPct
        ? '每根柱各自归一到 100%，顶部色带给出二次分组；右侧分页图例列出全部变量'
        : '堆积柱上再加一层：顶部色带把 X 轴的分组按数据二归成大组，组内连着看、组间比差异'),
  });

  /* ---------------- 页签 1：上传数据（两张表） ---------------- */
  const block = (i) => ''
    + '<div class="sg-blk" data-blk="' + i + '"' + (i === 1 ? '' : ' hidden') + '>'
    + '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="sg-name' + i + '" class="tk-input" readonly placeholder="请输入内容"'
    + ' style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0">'
    + '<button class="btn sm primary" id="sg-pick' + i + '" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="sg-demo' + i + '" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="sg-drop' + i + '" style="padding:10px 8px">'
    + (i === 1
      ? '把数据一拖进来（xlsx / csv / txt）<br><span style="font-size:11px;color:#8b94a5">'
        + '行＝研究对象，列＝分组（列名就是 X 轴标签）。</span>'
      : '把数据二拖进来（xlsx / csv / txt）<br><span style="font-size:11px;color:#8b94a5">'
        + 'A 列＝数据一的分组名，B 列＝二次分组（大组名）。</span>')
    + '</div>'
    + '<div class="tk-hint" id="sg-dims' + i + '" style="margin:6px 0 4px">未载入</div>'
    + '<div id="sg-grid' + i + '"></div>'
    + '<div class="tk-hint" id="sg-msg' + i + '">' + (i === 1
      ? '值须 &gt; 0；空格当 0；整行全 0 的行跳过并报数。'
      : '数据二里没提到的分组会单独成组，并在状态栏提示。')
    + '</div></div>';

  ui.pane('上传数据',
    '<div class="tk-row" style="gap:6px;margin:0 0 8px">'
    + '<button class="btn sm" data-t="1" id="sg-tab1">数据一</button>'
    + '<button class="btn sm" data-t="2" id="sg-tab2">数据二</button>'
    + '<span class="tk-hint" style="margin:0 0 0 auto">数据二给大组</span></div>'
    + block(1) + block(2)
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="sg-run">上传</button>'
    + '<button class="btn sm" id="sg-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置（五组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.xLabelSize', label: 'X 标签字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.xLabelSize)
      + TK.field({ key: 'style.xLabelRotate', label: 'X 标签角度', type: 'range', min: 0, max: 90, step: 15 }, S.style.xLabelRotate)
      + TK.field({ key: 'style.bandLabelSize', label: '大组名字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.bandLabelSize)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text', ph: '留空则不画' }, S.style.yTitle))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 9, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('图形设置',
      TK.field({ key: 'style.barWidth', label: '柱宽', type: 'range', min: 0.2, max: 0.98, step: 0.02 }, S.style.barWidth)
      + TK.field({ key: 'style.whiteEdge', label: '段间分隔线宽', type: 'range', min: 0, max: 3, step: 0.1 }, S.style.whiteEdge)
      + TK.field({
        key: 'style.varOrder', label: '变量顺序', type: 'select',
        options: [{ v: 'share-desc', t: '合计降序（最大贴底）' }, { v: 'share-asc', t: '合计升序' }, { v: 'data', t: '按行顺序' }],
      }, S.style.varOrder)
      + TK.field({ key: 'style.showBand', label: '显示二次分组色带', type: 'switch' }, S.style.showBand)
      + TK.field({ key: 'style.bandHeight', label: '色带高度', type: 'range', min: 8, max: 34, step: 1 }, S.style.bandHeight)
      + TK.field({ key: 'style.bandGap', label: '色带段间距', type: 'range', min: 0, max: 12, step: 0.5 }, S.style.bandGap)
      + TK.field({ key: 'style.bandLabel', label: '色带内写大组名', type: 'switch' }, S.style.bandLabel)
      + TK.field({
        key: 'style.bandPos', label: '色带位置', type: 'select',
        options: [{ v: 'top', t: '顶部（计数 / 百分比版）' }, { v: 'bottom', t: '轴下方（丰度版）' }],
      }, S.style.bandPos)
      + TK.field({ key: 'style.methodLabel', label: '方法条文字', type: 'text',
        ph: '如 Relative（留空不画）' }, S.style.methodLabel)
      + TK.field({ key: 'style.showXLabel', label: '显示 X 轴标签', type: 'switch',
        tip: '样本上千条时关掉，否则标签糊成一片。' }, S.style.showXLabel)
      + (isPct ? '' : TK.field({ key: 'style.yMax', label: 'Y 轴上限', type: 'number', num: true, step: 0.1, min: 0,
        tip: '留空＝按最高柱取整档。' }, S.style.yMax))
      + TK.field({ key: 'style.showGrid', label: '横向网格', type: 'switch' }, S.style.showGrid)
      + TK.field({ key: 'style.axisColor', label: '轴与文字颜色', type: 'color' }, S.style.axisColor)
      + (isPct
        ? TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 12, step: 0.5 }, S.style.legendSize)
          + TK.field({
            key: 'style.legendSort', label: '图例排序', type: 'select',
            options: [{ v: 'stack', t: '与柱内堆叠顺序一致' }, { v: 'desc', t: '合计由大到小' },
              { v: 'asc', t: '合计由小到大' }, { v: 'data', t: '按数据一行序' }],
          }, S.style.legendSort)
          + TK.field({ key: 'style.legendPage', label: '图例页码', type: 'number', num: true, step: 1, min: 1,
            tip: '放不下会自动分页，这里有 ▲ 页码 ▼ 提示当前页。' }, S.style.legendPage)
        : (isAbund ? ''
          : TK.field({ key: 'style.showLegend', label: '显示变量图例', type: 'switch',
          tip: '变量一多图例会占掉半张图，默认关；要看颜色对应关系再打开。' }, S.style.showLegend)
          + TK.field({ key: 'style.legendCols', label: '图例栏数', type: 'range', min: 1, max: 6, step: 1 }, S.style.legendCols)
          + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 12, step: 0.5 }, S.style.legendSize)))
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 340 }, S.style.height))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '变量配色', type: 'select',
        options: Object.keys(SBG.PALETTE_NAMES).map((k) => ({ v: k, t: SBG.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="sg-band" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 10px"><button class="btn sm" id="sg-random">随机变量配色</button></div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="sg-preset">参数复原</button>'
    + '<button class="btn sm primary" id="sg-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>和普通堆积柱的差别</b>：X 轴的分组多了一个「大组」层级。顶部色带把 C1–C4 标成同一个大组、'
      + 'T11–T13 标成另一个，于是<b>先看大组之间的差别、再看组内几根柱的差异</b>，不用靠柱的颜色去猜归类。</p>'
    + '<p><b>两张表</b>：数据一＝行是研究对象、列是分组（列名就是 X 轴标签）；'
      + '数据二＝A 列分组名（必须与数据一的列名一字不差）、B 列大组名。'
      + '数据二里没提到的分组会单独成一组（组名用它自己），状态栏会报数。</p>'
    + '<p><b>柱高</b>＝各变量在该分组的原始值累加，<b>不做百分比归一</b>——要看构成比请用百分比堆积柱。'
      + '变量默认按跨组合计降序、最大的贴底，同一套颜色在每根柱里的顺序一致，所以能横着追同一个变量。</p>'
    + '<p><b>色带怎么切</b>：只有<b>相邻</b>的同大组分组才合成一段。如果数据一里大组的顺序被打乱，'
      + '同一个大组会出现两段同色——这是数据顺序的如实反映，本卡不替你重排 X 轴。</p>'
    + '<p><b>图例默认关</b>：变量动辄几十个，图例会把图压扁。要核对颜色时在「图形设置」里打开，'
      + '并按栏数排版。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:78px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 8);
    const nRow = Math.min(rows.length - 1, 9);
    let h = '<div style="max-height:180px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v == null ? '' : v, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 9 行。</div>';
  }

  function renderGrids() {
    [1, 2].forEach((i) => {
      const rows = i === 1 ? S.t1 : S.t2;
      const el = view.querySelector('#sg-grid' + i);
      const dims = view.querySelector('#sg-dims' + i);
      if (el) el.innerHTML = gridOf(rows);
      if (dims) dims.textContent = rows ? (rows.length - 1) + ' 行 × ' + Math.max(0, (rows[0] || []).length) + ' 列' : '未载入';
    });
  }

  function switchTab(i) {
    S.tab = i;
    view.querySelector('#sg-tab1').classList.toggle('primary', i === 1);
    view.querySelector('#sg-tab2').classList.toggle('primary', i === 2);
    view.querySelectorAll('.sg-blk').forEach((b) => { b.hidden = +b.dataset.blk !== i; });
  }

  /* ---------------- 大组取色 ---------------- */
  function renderColorRows() {
    const box = view.querySelector('#sg-band');
    if (!box) return;
    if (!S.data || !S.data.supers.length) {
      box.innerHTML = '<div class="tk-hint">载入数据后，这里按二次分组逐个给取色器。</div>';
      return;
    }
    box.innerHTML = '<div class="tk-hint" style="margin:0 0 4px">二次分组（色带）</div>'
      + S.data.supers.map((s, i) => '<div class="tk-field" style="display:flex;align-items:center;'
        + 'justify-content:space-between;gap:8px;margin:2px 0">'
        + '<label style="margin:0;font-size:11px">' + TK.esc(s) + '</label>'
        + '<input type="color" data-bi="' + i + '" value="'
        + ((S.style.bandColors && S.style.bandColors[i]) || S.style.bandPalette[i % S.style.bandPalette.length]) + '" '
        + 'style="width:52px;height:22px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff"></div>').join('');
    box.querySelectorAll('input[data-bi]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.bandColors)) S.style.bandColors = [];
        S.style.bandColors[+el.dataset.bi] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1 || !S.t2) {
      Tools.toast(!S.t1 ? '先载入数据一（变量 × 分组）' : '再载入数据二（分组 → 大组）', true);
      return;
    }
    try {
      S.data = SBG.parse(S.t1, S.t2);
      paint();
      renderColorRows();
    } catch (err) {
      console.error(err);
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.data) return;
    const t0 = Date.now();
    try {
      ui.setPlot(SBG.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const big = d.groups.map((g, i) => ({ g, v: d.colTotals[i] })).sort((a, b) => b.v - a.v)[0];
    ui.setChips('<span class="chip ok">柱 <b>' + d.nGroups + '</b></span>'
      + '<span class="chip">变量 <b>' + d.nVars + '</b></span>'
      + '<span class="chip">大组 <b>' + d.nSupers + '</b></span>'
      + '<span class="chip">最高柱 <b>' + fmt2(d.maxCol) + '</b></span>'
      + (d.unMapped.length ? '<span class="chip">未归类 <b>' + d.unMapped.length + '</b></span>' : '')
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nGroups + ' 根柱 × ' + d.nVars + ' 个变量' + (isPct ? '（每根柱归一到 100%）' : '')
      + '，归成 ' + d.nSupers + ' 个大组（'
      + d.supers.join('、') + '）；最高柱是 ' + big.g + '（' + fmt2(big.v) + '），Y 轴到 '
      + (d.geo.yMax) + '。色带按相邻同组合并，' + d.band.length + ' 段。'
      + (d.unMapped.length ? ' 数据二里没提到的分组：' + d.unMapped.join('、') + '（已单独成组）。' : '')
      + ' 用时 ' + ms + ' ms。');
  }
  const fmt2 = (v) => (Math.abs(v) >= 100 ? String(Math.round(v)) : String(Math.round(v * 1000) / 1000));

  /* ---------------- 数据入口 ---------------- */
  /* 丰度表的第一列常是 Method（同一套值），纬度上等于多余，剥掉 */
  function stripMethod(rows) {
    if (!isAbund || !rows || rows.length < 2) return rows;
    const first = rows[0] && String(rows[0][0] || '').toLowerCase();
    const col1 = rows.slice(1, 4).map((r) => String((r || [])[0] || ''));
    const constant = col1.every((v) => v === col1[0]);
    if (constant && (first === 'method' || first === 'method ' || /method|方法/.test(first))) {
      return rows.map((r) => r.slice(1));
    }
    return rows;
  }

  function setTable(i, rows, label) {
    if (i === 2) rows = stripMethod(rows);
    if (i === 1) { S.t1 = rows; S.l1 = label; } else { S.t2 = rows; S.l2 = label; }
    const nameEl = view.querySelector('#sg-name' + i);
    if (nameEl) nameEl.value = label;
    const msg = view.querySelector('#sg-msg' + i);
    if (msg) {
      msg.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
        + Math.max(0, (rows[0] || []).length) + ' 列。';
    }
    renderGrids();
    if (S.t1 && S.t2) run();
  }

  async function loadDemo() {
    try {
      if (isAbund) {
        const r = await fetch('/static/tools/abundgrp/demo_data.json');
        const a = await r.json();
        /* 丰度表：宽表是「分类单元 × 样本」，注意与文件顺序相反 —— 宽表才是数据一 */
        S.t1 = stripMethod(a.t2); S.t2 = a.t1;
        S.l1 = '示例数据一（37 分类单元 × 607 样本）';
        S.l2 = '示例数据二（607 样本 → 分组）';
        renderGrids();
        const m1 = view.querySelector('#sg-msg1');
        const m2 = view.querySelector('#sg-msg2');
        if (m1) m1.innerHTML = '示例与卡片同源：37 个分类单元 × 607 个样本，Method 列已自动剥掉，'
          + '它的取值用作底部灰条文字。';
        if (m2) m2.innerHTML = '示例与卡片同源：607 个样本归到 A/B/C 三组，底部色带按它切。';
        const n1 = view.querySelector('#sg-name1');
        const n2 = view.querySelector('#sg-name2');
        if (n1) n1.value = S.l1;
        if (n2) n2.value = S.l2;
        run();
        return;
      }
      const d = await (await fetch('/static/tools/stackgrp/demo_data.json')).json();
      S.t1 = d.t1; S.t2 = d.t2;
      S.l1 = '示例数据一（73 变量 × 10 分组）';
      S.l2 = '示例数据二（10 分组 → 3 大组）';
      renderGrids();
      const n1 = view.querySelector('#sg-name1');
      const n2 = view.querySelector('#sg-name2');
      if (n1) n1.value = S.l1;
      if (n2) n2.value = S.l2;
      const m1 = view.querySelector('#sg-msg1');
      const m2 = view.querySelector('#sg-msg2');
      if (m1) m1.innerHTML = '示例与卡片同源：73 个分类单元 × C1–C4 / T11–T13 / T21–T23。';
      if (m2) m2.innerHTML = 'C1–C4 → C，T11–T13 → T1，T21–T23 → T2；列名与数据一严格一致。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file, i) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      setTable(i, rows, file.name);
      switchTab(i);
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#sg-tab1').addEventListener('click', () => switchTab(1));
  view.querySelector('#sg-tab2').addEventListener('click', () => switchTab(2));
  view.querySelector('#sg-pick1').addEventListener('click', () => view.querySelector('#sg-drop1').click());
  view.querySelector('#sg-pick2').addEventListener('click', () => view.querySelector('#sg-drop2').click());
  view.querySelector('#sg-demo1').addEventListener('click', loadDemo);
  view.querySelector('#sg-demo2').addEventListener('click', loadDemo);
  view.querySelector('#sg-run').addEventListener('click', run);
  view.querySelector('#sg-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(SBG.toCsv(S.data), 'stacked_group_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#sg-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 170);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    S.style.colors = (S.data ? S.data.vars : []).map(rnd);
    if (S.data) paint();
    Tools.toast('已随机变量配色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#sg-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#sg-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.stacked_group.style', JSON.stringify(S.style));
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
  }

  Tools.dropzone(view.querySelector('#sg-drop1'), '.xlsx,.xls,.csv,.tsv,.txt', (f) => ingest(f, 1));
  Tools.dropzone(view.querySelector('#sg-drop2'), '.xlsx,.xls,.csv,.tsv,.txt', (f) => ingest(f, 2));

  ui.bind(S, () => {
    paint();
    if (S.data) renderColorRows();
  });

  ui.onExport(() => 'stacked_group_' + Tools.stamp());

  (async function init() {
    switchTab(1);
    renderGrids();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.stacked_group.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};

/* 百分比版共用同一套页面逻辑，只换默认参数 */
Pages.tool_stackgrppct = Pages.tool_stackgrp;
Pages.tool_abundgrp = Pages.tool_stackgrp;   /* 物种丰度版：色带下置 + 方法条 */
