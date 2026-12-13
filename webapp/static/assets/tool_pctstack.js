/* 百分比堆积柱状图页面（数据作图 → 基础分析 / 柱状）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，
 * 图形设置按截图分三组：标题设置 / 图形设置 / 图形颜色（其余细节都收在「图形设置」里）。
 */
Pages.tool_pctstack = function (view, it) {
  /* 同一页面服务两张卡：普通百分比堆积（pct_stack）与截断纵轴版（pct_stack_cut） */
  const isCut = String(it.id || '').indexOf('cut') >= 0;
  const S = {
    t1: null, data: null, orient: null, label: '',
    style: Object.assign({}, PCS.DEFAULT_STYLE, isCut
      ? { transpose: true, cutFrom: 25, cutTo: 30, cutGap: 20, yTicks: 7, showTopTotal: false, xLabelRotate: 0 }
      : {}),
  };
  const ui = TK.shell(view, {
    title: it.name || (isCut ? '堆积截断柱状图' : '百分比堆积柱状图'),
    sub: isCut
      ? '纵轴在 [下界, 上界] 之间截一刀：大块不再霸占画面，小块的构成比才读得出来'
      : '每根柱各自归一到 100%，只比组内构成；柱顶写合计，段内写「值 / 占比」',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="pc-name" class="tk-input" readonly placeholder="请输入内容"'
    + ' style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0">'
    + '<button class="btn sm primary" id="pc-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="pc-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="pc-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第 1 列变量名，其余每列一个分组；'
    + '数值填原始计数。行列颠倒的表不用先去置换，勾「行列互换」即可。</span></div>'
    + '<div class="tk-hint" id="pc-dims" style="margin:6px 0 4px">未载入</div>'
    + '<div id="pc-grid"></div>'
    + '<div class="tk-hint" id="pc-msg">值须 ≥ 0；空格当 0；整行全 0 的行跳过并报数。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="pc-run">上传</button>'
    + '<button class="btn sm" id="pc-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置（三组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('标题设置',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 9, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('图形设置',
      TK.field({ key: 'style.transpose', label: '行列互换', type: 'switch',
        tip: '打开后柱变成列名、段变成第 1 列——等价于平台先用「表格置换」再画。' }, S.style.transpose)
      + TK.field({ key: 'style.barWidth', label: '柱宽', type: 'range', min: 0.2, max: 0.98, step: 0.02 }, S.style.barWidth)
      + TK.field({ key: 'style.whiteEdge', label: '段间分隔线宽', type: 'range', min: 0, max: 4, step: 0.2 }, S.style.whiteEdge)
      + TK.field({
        key: 'style.segOrder', label: '变量顺序', type: 'select',
        options: [{ v: 'share-desc', t: '占比之和降序（最大贴底）' }, { v: 'share-asc', t: '占比之和升序' }, { v: 'data', t: '按列顺序' }],
      }, S.style.segOrder)
      + TK.field({
        key: 'style.rowOrder', label: '柱顺序', type: 'select',
        options: [{ v: 'none', t: '按数据顺序' }, { v: 'total-asc', t: '合计由小到大' }, { v: 'total-desc', t: '合计由大到小' }],
      }, S.style.rowOrder)
      + TK.field({ key: 'style.showTopTotal', label: '柱顶写合计', type: 'switch' }, S.style.showTopTotal)
      + TK.field({ key: 'style.topTotalSize', label: '合计字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.topTotalSize)
      + TK.field({ key: 'style.showSegLabel', label: '段内写值/占比', type: 'switch' }, S.style.showSegLabel)
      + TK.field({ key: 'style.segLabelSize', label: '段内字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.segLabelSize)
      + TK.field({ key: 'style.thinCut', label: '写字最小段高', type: 'range', min: 10, max: 60, step: 1,
        tip: '段太矮就只写百分比或干脆不写，避免糊成一团。' }, S.style.thinCut)
      + TK.field({ key: 'style.yTitle', label: '纵轴标题', type: 'text', ph: '如 Percentage' }, S.style.yTitle)
      + TK.field({ key: 'style.yTicks', label: '纵轴格数', type: 'range', min: 2, max: 10, step: 1,
        tip: '4 → 每格 25%。' }, S.style.yTicks)
      + TK.field({ key: 'style.cutFrom', label: '截断下界（%）', type: 'number', num: true, step: 1, min: 0,
        tip: '留空＝不截断；填 25 表示 0–25% 正常、25% 之后被压掉。' }, S.style.cutFrom)
      + TK.field({ key: 'style.cutTo', label: '截断上界（%）', type: 'number', num: true, step: 1, min: 0,
        tip: '填 30 表示从 30% 起恢复正常比例。' }, S.style.cutTo)
      + TK.field({ key: 'style.cutGap', label: '断口高度', type: 'range', min: 6, max: 40, step: 1 }, S.style.cutGap)
      + TK.field({ key: 'style.showGrid', label: '横向网格', type: 'switch' }, S.style.showGrid)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.axisColor', label: '轴与文字颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.xLabelSize', label: 'X 标签字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.xLabelSize)
      + TK.field({ key: 'style.xLabelRotate', label: 'X 标签角度', type: 'range', min: 0, max: 90, step: 15,
        tip: '变量名长、柱又多时斜过来。' }, S.style.xLabelRotate)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 380 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(PCS.PALETTE_NAMES).map((k) => ({ v: k, t: PCS.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="pc-colors" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 10px"><button class="btn sm" id="pc-random">随机变色</button></div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="pc-preset">参数复原</button>'
    + '<button class="btn sm primary" id="pc-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>它只回答一个问题</b>：组内构成是什么比例。每根柱都归一到 100%，'
      + '所以柱高<b>不携带总量信息</b>——要看各组合计大小，请用普通堆积柱（计数）或双形态堆积柱。</p>'
    + '<p><b>数据怎么给</b>：第 1 列变量名（细胞类型 / 菌属 / 通路），其余每列一个分组；'
      + '数值填<b>原始计数</b>，百分比由本卡按柱换算（分母是该柱合计，不是全表总量）。</p>'
    + '<p><b>两种朝向</b>：默认柱＝第 1 列的每一行、段＝各列（与平台截图一致）；'
      + '勾上「行列互换」就反过来（等价于平台先用「表格置换」再画），不用再跑一个模块。</p>'
    + '<p><b>排序</b>：变量默认按「在全部柱上的占比之和」降序，<b>最大的贴底</b>，'
      + '与平台原图一致；柱可按合计升 / 降序重排。</p>'
    + '<p><b>与截图的一处差异</b>：原图图例里多出一个「合计」，但它并不作为第 5 段参与堆叠，'
      + '属于平台把汇总列也塞进图例的副作用。本卡把合计<b>写在柱顶</b>，图例只列真正的分段，'
      + '避免读者以为有一个「合计」颜色块。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:80px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 8);
    const nRow = Math.min(rows.length - 1, 10);
    let h = '<div style="max-height:190px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v == null ? '' : v, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 10 行。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#pc-grid');
    const dims = view.querySelector('#pc-dims');
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    if (el) el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 逐段取色 ---------------- */
  function renderColorRows() {
    const box = view.querySelector('#pc-colors');
    if (!box) return;
    if (!S.data || !S.orient || !S.orient.segs.length) {
      box.innerHTML = '<div class="tk-hint">载入数据后，这里按分段逐个给取色器。</div>';
      return;
    }
    const pal = PCS.PALETTES[S.style.palette] || PCS.PALETTES.original;
    /* 取色器按「原始列/行」编号，与段顺序无关，换排序不会串色 */
    const names = S.style.transpose ? S.data.rowNames : S.data.colNames;
    box.innerHTML = names.map((s, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:2px 0">'
      + '<label style="margin:0;font-size:11px">' + TK.esc(s) + '</label>'
      + '<input type="color" data-si="' + i + '" value="'
      + ((S.style.colors && S.style.colors[i]) || pal.colors[i % pal.colors.length]) + '" '
      + 'style="width:52px;height:22px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff"></div>').join('');
    box.querySelectorAll('input[data-si]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[+el.dataset.si] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = PCS.parse(S.t1);
      S.orient = PCS.orient(S.data, S.style.transpose);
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
      ui.setPlot(PCS.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.orient;
    const big = d.cats.slice().sort((a, b) => b.total - a.total)[0];
    const topSeg = d.segs.map((s, i) => ({ s, v: d.segTotals[i] })).sort((a, b) => b.v - a.v)[0];
    ui.setChips('<span class="chip ok">柱 <b>' + d.nCats + '</b></span>'
      + '<span class="chip">段 <b>' + d.nSegs + '</b></span>'
      + '<span class="chip">' + (S.style.transpose ? '列作柱' : '行作柱') + '</span>'
      + '<span class="chip">总合计 <b>' + Math.round(d.grand) + '</b></span>'
      + '<span class="chip">最大合计 <b>' + Math.round(d.maxTotal) + '</b></span>'
      + (S.data.skipped ? '<span class="chip">跳过 <b>' + S.data.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nCats + ' 根柱 × ' + d.nSegs + ' 段（' + (S.style.transpose ? '列作柱' : '行作柱')
      + '），总合计 ' + Math.round(d.grand) + '；合计最大的是 ' + big.name + '（' + Math.round(big.total) + '）；'
      + '占比之和最高的是 ' + topSeg.s + '（' + (topSeg.v / d.grand * 100).toFixed(1) + '%），所以贴底。'
      + (S.style.cutFrom != null && S.style.cutTo != null
        ? ' 纵轴已截断：' + S.style.cutFrom + '–' + S.style.cutTo + '% 被压成一条窄带。' : '')
      + ' 每根柱都已归一到 100%，柱顶数字是原始合计。用时 ' + ms + ' ms。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    S.t1 = rows; S.label = label;
    const nameEl = view.querySelector('#pc-name');
    if (nameEl) nameEl.value = label;
    const msg = view.querySelector('#pc-msg');
    if (msg) {
      msg.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
        + Math.max(0, (rows[0] || []).length) + ' 列。';
    }
    renderGrid();
    run();
  }

  async function loadDemo() {
    try {
      if (isCut) {
        const d = await (await fetch('/static/tools/pctcut/demo_data.json')).json();
        setTable(d.rows, '示例数据（13 个门 × 5 个处理）');
        const msg = view.querySelector('#pc-msg');
        if (msg) msg.innerHTML = '示例与卡片同源：13 个门 × CK/B/Cu/Mn/Mo；'
          + 'Proteobacteria 在 Cu 里占 98.8%，不截断的话上面 12 个门全挤成一条线。';
        return;
      }
      const d = await (await fetch('/static/tools/pctstack/demo_data.json')).json();
      setTable(d.rows, '示例数据（8 类细胞 × 4 个分组）');
      const msg = view.querySelector('#pc-msg');
      if (msg) msg.innerHTML = '示例与卡片同源：8 类细胞 × X1–X4；柱顶是行合计'
        + '（185 / 92 / 40 / 51 / 93 / 52 / 11 / 7），柱内百分比由行合计换算。';
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      setTable(rows, file.name);
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#pc-pick').addEventListener('click', () => view.querySelector('#pc-drop').click());
  view.querySelector('#pc-demo').addEventListener('click', loadDemo);
  view.querySelector('#pc-run').addEventListener('click', run);
  view.querySelector('#pc-csv').addEventListener('click', () => {
    if (!S.orient) { Tools.toast('还没有结果', true); return; }
    Tools.download(PCS.toCsv(S.orient), 'pct_stack_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#pc-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 170);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    const n = S.style.transpose ? (S.data ? S.data.rowNames.length : 0) : (S.data ? S.data.colNames.length : 0);
    S.style.colors = Array.from({ length: n }, rnd);
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已随机换色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#pc-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) { S.orient = PCS.orient(S.data, S.style.transpose); paint(); }
    renderColorRows();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#pc-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.pct_stack.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#pc-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'style.transpose' && S.data) S.orient = PCS.orient(S.data, S.style.transpose);
    paint();
    if (S.data) renderColorRows();
  });

  ui.onExport(() => 'pct_stack_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.pct_stack.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};

/* 截断纵轴版共用同一套页面逻辑，只换默认参数 */
Pages.tool_pctcut = Pages.tool_pctstack;
