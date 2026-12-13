/* 分组热图页面（数据作图 → 基础分析 / 热图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 上传数据里有「数据一（相关系数）」「数据二（显著性）」两个入口。
 * 「图形设置」按截图卡片分五组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 */
Pages.tool_gheatmap = function (view, it) {
  const S = {
    t1: null, t2: null, name1: '', name2: '', data: null,
    style: Object.assign({}, GHM.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '分组热图',
    sub: '底色看相关系数、符号看显著性：p 小于阈值写「+」，否则写「−」',
  });

  const slotHtml = (k, title, hint) => ''
    + '<div class="tk-field" style="display:block;margin-bottom:6px">'
    + '<label>' + title + '</label>'
    + '<div class="tk-row" style="gap:6px;margin-top:4px">'
    + '<input class="tk-input" id="' + k + '-name" readonly placeholder="未载入" style="flex:1">'
    + '<button class="btn sm primary" id="' + k + '-pick">选择文件</button>'
    + '<button class="btn sm" id="' + k + '-demo">示例</button></div>'
    + '<div class="tk-drop" id="' + k + '-drop" style="margin-top:6px;padding:10px">'
    + '把表拖进来（xlsx / csv）<br><span style="font-size:11px;color:#8b94a5">' + hint + '</span></div>'
    + '<div class="tk-hint" id="' + k + '-dims" style="margin:4px 0 0">未载入</div>'
    + '<div id="' + k + '-grid" style="margin-top:6px"></div></div>';

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    slotHtml('d1', '数据一（相关系数）', 'Group / ID / 各特征列；Group 决定列的分组，ID 是菌属名')
    + '<hr style="border:none;border-top:1px solid #e6e9f0;margin:10px 0">'
    + slotHtml('d2', '数据二（显著性 p 值）', 'ID / 与数据一同名的特征列；格子里只用来决定 + / −')
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ds-run">上传并作图</button>'
    + '<button class="btn sm" id="ds-csv">导出数据一</button></div>'
    + '<div class="tk-hint" id="ds-msg" style="margin-top:6px">两份表的 ID 与特征列名要能对上；缺 p 值的格子不写符号。</div>');

  /* ---------------- 页签 2：图形设置（五组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({ key: 'style.cellColor', label: '符号颜色', type: 'color' }, S.style.cellColor)
      + TK.field({
        key: 'style.markerAuto', label: '深底自动反白', type: 'switch',
        tip: '深蓝格子上的深色符号几乎看不见，打开后这些格子的符号自动转白。',
      }, S.style.markerAuto)
      + TK.field({
        key: 'style.cellSize', label: '符号大小', type: 'range', min: 0.3, max: 1.2, step: 0.02,
        tip: '相对格子尺寸。格子小的时候 0.6 左右最稳。',
      }, S.style.cellSize)
      + TK.field({ key: 'style.labelSize', label: '行标签字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.xLabelSize', label: '列标签字号', type: 'range', min: 5, max: 12, step: 0.5 }, S.style.xLabelSize))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '图标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 24, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('图形设置',
      TK.field({
        key: 'style.pCut', label: '显著性阈值', type: 'number', num: true, step: 0.005, min: 0.0001, max: 1,
        tip: '数据二里的值小于它写「+」，其余写「−」。默认 0.05。',
      }, S.style.pCut)
      + TK.field({ key: 'style.posMark', label: '显著符号', type: 'text' }, S.style.posMark)
      + TK.field({ key: 'style.negMark', label: '不显著符号', type: 'text' }, S.style.negMark)
      + TK.field({
        key: 'style.groupBar', label: '分组条位置', type: 'select',
        options: [{ v: 'both', t: '上下都画' }, { v: 'top', t: '只画顶部' }, { v: 'bottom', t: '只画底部' }, { v: 'none', t: '不画' }],
      }, S.style.groupBar)
      + TK.field({ key: 'style.barLabel', label: '显示分组名', type: 'switch' }, S.style.barLabel)
      + TK.field({ key: 'style.cellGap', label: '格子间隙', type: 'range', min: 0, max: 0.3, step: 0.01 }, S.style.cellGap))
    + sec('图形颜色',
      TK.field({ key: 'style.colLow', label: '低值色', type: 'color' }, S.style.colLow)
      + TK.field({ key: 'style.colMid', label: '中间色', type: 'color' }, S.style.colMid)
      + TK.field({ key: 'style.colHigh', label: '高值色', type: 'color' }, S.style.colHigh)
      + TK.field({
        key: 'style.vmin', label: '色标下限', type: 'number', num: true, step: 1,
        tip: '留空 = 用数据最小值。手动填可以固定色标，便于多张图对比。',
      }, S.style.vmin)
      + TK.field({ key: 'style.vmax', label: '色标上限', type: 'number', num: true, step: 1 }, S.style.vmax))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 560 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 400 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：列是菌属（按 Group 分段，顶部色条即分组），行是疾病/表型。'
      + '<b>格子底色</b>是数据一里的相关系数，<b>格子里的符号</b>来自数据二：'
      + 'p 小于阈值写「+」（显著），否则写「−」（不显著）。颜色与符号是两条独立通道，'
      + '所以同一个方向上「幅度大」和「统计显著」可以不一致 —— 这正是要看的两件事。</p>'
    + '<p><b>数据格式</b>：数据一 <code>Group / ID / 各特征列</code>；'
      + '数据二 <code>ID / 与数据一同名的特征列</code>。两份表按 ID 对齐，按列名对齐特征；'
      + '对不上的格子不写符号（状态栏会报「缺 p 值几格」）。</p>'
    + '<p><b>颜色怎么映射</b>：按数据最小值到最大值线性铺开，三段渐变（低 → 中 → 高），'
      + '白色落在<b>量程中点</b>而不是 0 —— 这一点跟平台一致，所以 0 附近的格子是淡紫色而不是纯白。'
      + '想固定色标就手填「色标下限/上限」，多张图才可比。</p>'
    + '<p><b>读图边界</b>：① 符号只反映<b>统计显著性</b>，不等于效应大；'
      + '② 系数是相关，不能读成因果；'
      + '③ 行列顺序来自数据本身（列按分组、组内保持原顺序；行自下而上对应特征列顺序），'
      + '不做聚类，<b>相邻不代表相似</b>；'
      + '④ 逐格做检验时没有做多重比较校正，`p<0.05` 只是单格口径。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:120px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '';
    const nCol = Math.min(rows[0].length, 5);
    const nRow = Math.min(rows.length - 1, 6);
    let h = '<div style="max-height:150px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:22px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, j > 1 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div>';
  }

  function refreshGrid(k, rows, label) {
    const nameEl = view.querySelector('#' + k + '-name');
    const dims = view.querySelector('#' + k + '-dims');
    const grid = view.querySelector('#' + k + '-grid');
    if (nameEl) nameEl.value = label || '';
    if (dims) dims.textContent = rows ? (rows.length - 1) + ' 行 × ' + Math.max(0, (rows[0] || []).length) + ' 列' : '未载入';
    if (grid) grid.innerHTML = rows ? gridOf(rows) : '';
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据一（相关系数）', true); return; }
    try {
      S.data = GHM.parse(S.t1, S.t2);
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
    const t0 = Date.now();
    try {
      ui.setPlot(GHM.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const n = d.nRow * d.nCol;
    ui.setChips('<span class="chip ok">矩阵 <b>' + d.nRow + '×' + d.nCol + '</b></span>'
      + '<span class="chip">分组 <b>' + d.groups.length + '</b></span>'
      + '<span class="chip">显著 <b>' + d.nSig + '</b></span>'
      + '<span class="chip">不显著 <b>' + d.nNonSig + '</b></span>'
      + '<span class="chip">阈值 <b>' + S.style.pCut + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nRow + ' 个特征 × ' + d.nCol + ' 个 ID，共 ' + n + ' 格；'
      + '显著（p<' + S.style.pCut + '）' + d.nSig + ' 格、不显著 ' + d.nNonSig + ' 格'
      + (d.nNoP ? '、缺 p 值 ' + d.nNoP + ' 格' : '')
      + '；色标 ' + Math.round(d.vminUsed) + '~' + Math.round(d.vmaxUsed) + '，用时 ' + ms + ' ms。'
      + (S.t2 ? '' : '（未载入数据二，所有格子都没写符号）'));
  }

  /* ---------------- 数据入口 ---------------- */
  async function loadDemo1() {
    const d = await (await fetch('/static/tools/gheatmap/demo_corr.json')).json();
    S.t1 = d.rows; refreshGrid('d1', d.rows, '示例数据一（40 菌属 × 35 疾病，系数）');
    run();
  }
  async function loadDemo2() {
    const d = await (await fetch('/static/tools/gheatmap/demo_p.json')).json();
    S.t2 = d.rows; refreshGrid('d2', d.rows, '示例数据二（同名 35 列的 p 值）');
    run();
  }
  async function ingest(k, file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      if (k === 'd1') S.t1 = rows; else S.t2 = rows;
      refreshGrid(k, rows, file.name);
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  ['d1', 'd2'].forEach((k) => {
    view.querySelector('#' + k + '-pick').addEventListener('click', () => view.querySelector('#' + k + '-drop').click());
    Tools.dropzone(view.querySelector('#' + k + '-drop'), '.xlsx,.xls,.csv,.tsv,.txt', (f) => ingest(k, f));
  });
  view.querySelector('#d1-demo').addEventListener('click', () => loadDemo1().catch((e) => Tools.toast(e.message, true)));
  view.querySelector('#d2-demo').addEventListener('click', () => loadDemo2().catch((e) => Tools.toast(e.message, true)));
  view.querySelector('#ds-run').addEventListener('click', run);
  view.querySelector('#ds-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(GHM.toCsv(S.data), 'group_heatmap_' + Tools.stamp() + '.csv');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ds-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ds-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.gheatmap.style', JSON.stringify(S.style));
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

  ui.bind(S, () => paint());

  ui.onExport(() => 'group_heatmap_' + Tools.stamp());

  (async function init() {
    refreshGrid('d1', null, '');
    refreshGrid('d2', null, '');
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.gheatmap.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    try {
      await loadDemo1();
      await loadDemo2();
    } catch (e) { /* 示例取不到就让用户自己传 */ }
  })();
};
