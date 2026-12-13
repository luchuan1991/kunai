/* 维诺树状图（九宫格）页面（数据作图 → 基础分析 / 层级构成）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图卡片分四组：图表设置 / 标题设置 / 标签设置 / 图例设置。
 */
Pages.tool_voronoi = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, VTM.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '维诺树状图（九宫格）',
    sub: '每个样本一个圆，圆内先按分组切、再按子集切；面积就是数值占比',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">四列：Titles / Group / Name / Value，'
    + 'Value 必须是正数。一行一个「样本-分组-子集」的组合。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">样本数决定几宫格，分组数决定图例。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ds-run">上传</button>'
    + '<button class="btn sm" id="ds-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置（四组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({
        key: 'style.cols', label: '每行列数', type: 'number', num: true, step: 1, min: 0,
        tip: '0＝自动（约等于样本数的平方根）。4 个样本自动排 2×2。',
      }, S.style.cols)
      + TK.field({
        key: 'style.pad', label: '圆留白', type: 'range', min: 0, max: 0.25, step: 0.005,
        tip: '圆和方格边之间留多少白。原图约 7%。',
      }, S.style.pad)
      + TK.field({
        key: 'style.sep', label: '格子分隔线宽', type: 'range', min: 0, max: 3, step: 0.1,
        tip: '同一分组内部（第二级）的白色分隔线。',
      }, S.style.sep)
      + TK.field({
        key: 'style.sepGroup', label: '分组分隔线宽', type: 'range', min: 0, max: 4, step: 0.1,
        tip: '分组之间（第一级）的分隔线，原图比分格内部略粗。',
      }, S.style.sepGroup)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 480 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 340 }, S.style.height))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '显示标题', type: 'switch', tip: '每个方格顶部的样本名。' }, S.style.title)
      + TK.field({ key: 'style.titleBand', label: '标题底色条', type: 'switch' }, S.style.titleBand)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('标签设置',
      TK.field({
        key: 'style.label', label: '显示格子标签', type: 'switch',
        tip: '在第二级格子里写 Name。原图默认不写——块太小会互相压住。',
      }, S.style.label)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.labelSize)
      + TK.field({
        key: 'style.labelMin', label: '最小显示面积', type: 'range', min: 1, max: 20, step: 0.5,
        tip: '面积占整圆的百分比达到这个值才写标签，小碎块不写。',
      }, S.style.labelMin))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        tip: '按 Group 上色。原图配色取自平台卡片图例。',
        options: Object.keys(VTM.PALETTE_NAMES).map((k) => ({ v: k, t: VTM.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：每个样本（Titles）一块方格，方格里的圆按层级切分——'
      + '<b>先按 Group 切成大格</b>，每个大格再<b>按 Name 切成小格</b>。'
      + '格子面积正比于 Value，颜色代表 Group。因为面积就是数值，所以这张图同时在讲「谁多」和「谁在哪」。</p>'
    + '<p><b>数据格式</b>：四列 Titles / Group / Name / Value。'
      + 'Value 必须为正数；首列、分组、子集任一为空的行，或 Value ≤ 0 的行整行跳过（状态栏会报跳过了几行）。</p>'
    + '<p><b>为什么形状是「圆里切多边形」</b>：这一步算的是<b>加权 Voronoi（幂图）</b>——'
      + '每个格子由若干个半平面裁剪得到，所以边界是直的；圆的边界是弧。'
      + '权重用迭代法调到「格子面积 ≈ 目标面积」，本图平均面积误差约 0.1%~0.5%。'
      + '因为要面积精确，形状就会随数据变，不像矩形树图那样规整。</p>'
    + '<p><b>读图边界</b>：① 面积是<b>相对占比</b>，不同方格之间不可比绝对量，'
      + '只有同一方格内部才能读构成；'
      + '② 二级格子只表示「这个 Name 在这个 Group 里的份额」，不代表跨 Group 的 Name 有对应关系；'
      + '③ 形状本身<b>没有含义</b>——多边形的位置、邻接、长短边都由算法决定，不要解读成相似性或距离。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, isnum) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:150px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows, nColMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 4);
    const nRow = Math.min(rows.length - 1, 14);
    let h = '<div style="max-height:230px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j === 3 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 14 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#ds-grid');
    const dims = view.querySelector('#ds-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1, 4);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = VTM.parseRows(S.t1);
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
    let t0 = Date.now();
    try {
      ui.setPlot(VTM.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    ui.setChips('<span class="chip ok">样本 <b>' + d.samples.length + '</b></span>'
      + '<span class="chip">分组 <b>' + d.nGroup + '</b></span>'
      + '<span class="chip">子集 <b>' + d.nName + '</b></span>'
      + '<span class="chip">合计 <b>' + d.grand + '</b></span>'
      + '<span class="chip">面积误差 <b>' + (d.err * 100).toFixed(2) + '%</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.samples.length + ' 个样本、' + d.nGroup + ' 个分组、' + d.nName + ' 个子集，合计 ' + d.grand
      + '；面积平均误差 ' + (d.err * 100).toFixed(2) + '%，用时 ' + ms + ' ms。'
      + (d.skipped ? '跳过 ' + d.skipped + ' 行（有空列或 Value ≤ 0）。' : ''));
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#ds-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#ds-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, (rows[0] || []).length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/voronoi/demo_data.json')).json();
      setT1(d.rows, '示例数据（4 个样本 × 8 分组 × 6 城市）');
      view.querySelector('#ds-msg').innerHTML = '示例数据：4 个样本、8 个分组（A~H）、6 个城市。'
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
  view.querySelector('#ds-pick').addEventListener('click', () => view.querySelector('#dsd-drop').click());
  view.querySelector('#ds-demo').addEventListener('click', loadDemo);
  view.querySelector('#ds-run').addEventListener('click', run);
  view.querySelector('#ds-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(VTM.toCsv(S.data), 'voronoi_treemap_' + Tools.stamp() + '.csv');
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
      localStorage.setItem('kunai.voronoi.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#dsd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());

  ui.onExport(() => 'voronoi_treemap_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.voronoi.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
