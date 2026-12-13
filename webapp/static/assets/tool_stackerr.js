/* 堆叠误差柱状图页面（数据作图 → 基础分析 / 柱状）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，
 * 图形设置按截图分六组：图形颜色 / 图表设置 / 标题设置 / 坐标轴设置 / 图例设置 / 图形大小，
 * 误差棒（标准误 / 标准差 / 置信度）单独放在面板最上面。
 */
Pages.tool_stackerr = function (view, it) {
  const S = {
    t1: null, data: null, label: '',
    style: Object.assign({}, STE.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '堆叠误差柱状图',
    sub: '柱高＝各变量均值逐段累加，柱顶误差棒＝标准误 / 标准差 / 95% 置信区间',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="se-name" class="tk-input" readonly placeholder="请输入内容"'
    + ' style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0">'
    + '<button class="btn sm primary" id="se-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="se-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="se-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">宽表：第 1 列分组，其余每列一个变量，同组多行是重复样本；'
    + '长表：分组 / 变量 / 数值 三列。两种都能认。</span></div>'
    + '<div class="tk-hint" id="se-dims" style="margin:6px 0 4px">未载入</div>'
    + '<div id="se-grid"></div>'
    + '<div class="tk-hint" id="se-msg">数值列的空白格会被当作缺失、不计入均值（n 会跟着变）。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="se-run">上传</button>'
    + '<button class="btn sm" id="se-csv">导出统计表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    '<div style="margin:0 0 8px">'
    + TK.field({
      key: 'style.errMode', label: '误差棒', type: 'select',
      options: [{ v: 'se', t: '标准误' }, { v: 'sd', t: '标准差' }, { v: 'ci', t: '置信度（95%）' }],
    }, S.style.errMode)
    + TK.field({
      key: 'style.errScope', label: '误差棒范围', type: 'select',
      options: [{ v: 'total', t: '整根柱顶（方差相加）' }, { v: 'segment', t: '每段各自一段' }],
    }, S.style.errScope)
    + '</div>'
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(STE.PALETTE_NAMES).map((k) => ({ v: k, t: STE.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="se-colors" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 10px"><button class="btn sm" id="se-random">随机变色</button></div>')
    + sec('图表设置',
      TK.field({ key: 'style.barWidth', label: '柱宽', type: 'range', min: 0.2, max: 0.95, step: 0.02,
        tip: '柱宽 / 类目间距，默认 0.62。' }, S.style.barWidth)
      + TK.field({ key: 'style.whiteEdge', label: '段间分隔线宽', type: 'range', min: 0, max: 4, step: 0.2 }, S.style.whiteEdge)
      + TK.field({ key: 'style.errLine', label: '误差棒线宽', type: 'range', min: 0.5, max: 3, step: 0.1 }, S.style.errLine)
      + TK.field({ key: 'style.capWidth', label: '误差棒端帽宽', type: 'range', min: 0, max: 24, step: 1 }, S.style.capWidth)
      + TK.field({ key: 'style.errColor', label: '误差棒颜色', type: 'color' }, S.style.errColor)
      + TK.field({ key: 'style.errUpperOnly', label: '只画上半段', type: 'switch',
        tip: '柱顶只向上挑一根线，适合柱子挤得很密的时候。' }, S.style.errUpperOnly)
      + TK.field({
        key: 'style.stackOrder', label: '段顺序', type: 'select',
        options: [{ v: 'data', t: '按变量列顺序' }, { v: 'asc', t: '按首组均值由小到大' }, { v: 'desc', t: '按首组均值由大到小' }],
      }, S.style.stackOrder)
      + TK.field({ key: 'style.showValue', label: '段内写数值', type: 'switch' }, S.style.showValue))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 9, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('坐标轴设置',
      TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text', ph: '如 proportion' }, S.style.yTitle)
      + TK.field({ key: 'style.yMax', label: 'Y 轴上限', type: 'number', num: true, step: 0.1, min: 0,
        tip: '留空＝按最高柱 + 误差自动取整。' }, S.style.yMax)
      + TK.field({ key: 'style.yTickStep', label: 'Y 刻度步长', type: 'number', num: true, step: 0.05, min: 0,
        tip: '留空＝自动按 1/2/2.5/5 取整档。' }, S.style.yTickStep)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.axisColor', label: '轴与文字颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.xLabelRotate', label: 'X 标签角度', type: 'range', min: 0, max: 60, step: 5,
        tip: '默认自动：放不下就斜 30°。' }, S.style.xLabelRotate == null ? 0 : S.style.xLabelRotate)
      + TK.field({ key: 'style.showGrid', label: '横向网格', type: 'switch' }, S.style.showGrid))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({
        key: 'style.legendPos', label: '图例位置', type: 'select',
        options: [{ v: 'inside', t: '绘图区右上' }, { v: 'top', t: '图上方居中' }, { v: 'none', t: '不显示' }],
      }, S.style.legendPos)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 280 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="se-preset">参数复原</button>'
    + '<button class="btn sm primary" id="se-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>一张图两件事</b>：柱高＝各变量均值<b>逐段累加</b>；柱顶误差棒＝该柱的不确定性范围。'
      + '多组时一组一根柱，一组时就是常规（不分组）误差柱状图。</p>'
    + '<p><b>数据怎么给</b>：宽表（第 1 列分组、其余每列一个变量、同组多行是重复）与长表（分组 / 变量 / 数值）都认，'
      + '按第 2 列是不是文字自动判断。空白格当缺失，<b>不计入均值</b>，n 会跟着变（本卡示例 36 hpi 只有 3 个重复）。</p>'
    + '<p><b>误差口径</b>：标准误 SE＝SD/√n；标准差 SD（n−1）；95% 置信区间＝t(0.975, n−1)·SE，'
      + 'df>30 用 1.96。某格只有 1 个样本时算不出 SE/CI，该处不画棒并在状态栏报数。</p>'
    + '<p><b>误差棒画在哪</b>：默认画在<b>整根柱顶</b>，误差按各段方差相加（SE<sub>总</sub>＝√ΣSE<sub>i</sub><sup>2</sup>，'
      + '独立假设）。切到「每段各自一段」则每段累计顶各挑一根 —— 段一多会互相压住，慎用。</p>'
    + '<p><b>读图边界</b>：① 堆叠图只能读结构，段与段之间不能横向比高低，同一段跨组比才有意义；'
      + '② 柱顶误差是「累计和的误差」，不等于某一段的误差，要报单段就切到「每段各自一段」；'
      + '③ 各段样本独立这一假设不成立时（同一样本重复测多个变量），方差相加会低估，此时请改用单段误差棒。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:110px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 8);
    const nRow = Math.min(rows.length - 1, 10);
    let h = '<div style="max-height:200px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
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
    const el = view.querySelector('#se-grid');
    const dims = view.querySelector('#se-dims');
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    if (el) el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 逐变量取色 ---------------- */
  function renderColorRows() {
    const box = view.querySelector('#se-colors');
    if (!box) return;
    if (!S.data || !S.data.vars.length) {
      box.innerHTML = '<div class="tk-hint">载入数据后，这里按变量逐个给取色器。</div>';
      return;
    }
    const pal = STE.PALETTES[S.style.palette] || STE.PALETTES.original;
    box.innerHTML = S.data.vars.map((v, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:3px 0">'
      + '<label style="margin:0;font-size:11px">' + TK.esc(v) + '</label>'
      + '<input type="color" data-vi="' + i + '" value="'
      + ((S.style.colors && S.style.colors[i]) || pal.colors[i % pal.colors.length]) + '" '
      + 'style="width:56px;height:24px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff"></div>').join('');
    box.querySelectorAll('input[data-vi]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[+el.dataset.vi] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = STE.parse(S.t1);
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
      ui.setPlot(STE.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const modeName = { se: '标准误', sd: '标准差', ci: '95% 置信区间' }[S.style.errMode] || '标准误';
    ui.setChips('<span class="chip ok">分组 <b>' + d.nGroups + '</b></span>'
      + '<span class="chip">变量 <b>' + d.nVars + '</b></span>'
      + '<span class="chip">布局 <b>' + (d.layout === 'wide' ? '宽表' : '长表') + '</b></span>'
      + '<span class="chip">最多重复 <b>' + d.maxRep + '</b></span>'
      + '<span class="chip">误差 <b>' + modeName + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : '')
      + (d.thinCnt ? '<span class="chip">单样本格 <b>' + d.thinCnt + '</b></span>' : ''));
    const tot = d.groups.map((g) => g.name + ' ' + g.total.toFixed(3)).join('，');
    ui.setStatus(d.nGroups + ' 组 × ' + d.nVars + ' 个变量（' + (d.layout === 'wide' ? '宽表' : '长表')
      + '），最多 ' + d.maxRep + ' 个重复；柱高＝均值累加：' + tot + '。误差棒按' + modeName
      + '、默认画在整根柱顶（方差相加）。用时 ' + ms + ' ms。'
      + (d.thinCnt ? ' 有 ' + d.thinCnt + ' 个格只有 1 个样本，误差算不出、未画棒。' : ''));
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    S.t1 = rows; S.label = label;
    const nameEl = view.querySelector('#se-name');
    if (nameEl) nameEl.value = label;
    const msg = view.querySelector('#se-msg');
    if (msg) {
      msg.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
        + Math.max(0, (rows[0] || []).length) + ' 列。';
    }
    renderGrid();
    run();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/stackerr/demo_data.json')).json();
      setTable(d.rows, '示例数据（3 组 × 2 变量）');
      const msg = view.querySelector('#se-msg');
      if (msg) msg.innerHTML = '示例与卡片同源：三群细胞 × 36/96 hpi；36 hpi 只有 3 个重复（第 4 行是空格），'
        + '所以它的 n=3、96 hpi 的 n=4，误差棒按各自的 n 算。';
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
  view.querySelector('#se-pick').addEventListener('click', () => view.querySelector('#se-drop').click());
  view.querySelector('#se-demo').addEventListener('click', loadDemo);
  view.querySelector('#se-run').addEventListener('click', run);
  view.querySelector('#se-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(STE.toCsv(S.data), 'stack_err_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#se-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 170);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    S.style.colors = (S.data ? S.data.vars : []).map(rnd);
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已随机换色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#se-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#se-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.stack_err.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#se-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => {
    paint();
    if (S.data) renderColorRows();
  });

  ui.onExport(() => 'stack_err_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.stack_err.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
