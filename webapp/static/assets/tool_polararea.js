/* 极坐标气泡图+面积图 页面（科研作图 → 基础分析 / 极坐标）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 上传数据里有「气泡」「面积」两个入口。
 * 「图形设置」按截图卡片分六组：图形颜色 / 标题设置 / X轴设置 / Y轴设置 / 图例设置 / 图形大小。
 */
Pages.tool_polararea = function (view, it) {
  const S = {
    t1: null, t2: null, data: null,
    style: Object.assign({}, PBH.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '极坐标气泡图+面积图',
    sub: '一圈地区一个轴：面积看各年份的轮廓，气泡按数值散布、大小也跟着变',
  });

  const slot = (k, title, hint) => ''
    + '<div class="tk-field" style="display:block;margin-bottom:6px">'
    + '<label>' + title + '</label>'
    + '<div class="tk-row" style="gap:6px;margin-top:4px">'
    + '<input class="tk-input" id="' + k + '-name" readonly placeholder="未载入" style="flex:1">'
    + '<button class="btn sm primary" id="' + k + '-pick">选择文件</button>'
    + '<button class="btn sm" id="' + k + '-demo">示例</button></div>'
    + '<div class="tk-drop" id="' + k + '-drop" style="margin-top:6px;padding:10px">'
    + '把表拖进来（xlsx / csv）<br><span style="font-size:11px;color:#8b94a5">' + hint + '</span></div>'
    + '<div class="tk-hint" id="' + k + '-dims" style="margin:4px 0 0">未载入</div></div>';

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    slot('b1', '气泡表', '第一列地区，其余每列一组（如各年份）；每个值画一个气泡')
    + '<hr style="border:none;border-top:1px solid #e6e9f0;margin:10px 0">'
    + slot('b2', '面积表', '同样的列结构；每组画一条闭合的极坐标面积')
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ds-run">上传并作图</button>'
    + '<button class="btn sm" id="ds-csv">导出面积表</button></div>'
    + '<div class="tk-hint" id="ds-msg" style="margin-top:6px">两张表的地区顺序各自独立；径向刻度只对应面积层。</div>');

  /* ---------------- 页签 2：图形设置（六组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        tip: '原图是柔和三色（薄荷绿 / 蓝紫 / 浅蓝）+ 淡紫气泡。',
        options: Object.keys(PBH.PALETTE_NAMES).map((k) => ({ v: k, t: PBH.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + TK.field({ key: 'style.areaAlpha', label: '面积透明度', type: 'range', min: 0.1, max: 0.9, step: 0.02 }, S.style.areaAlpha)
      + TK.field({ key: 'style.bubbleAlpha', label: '气泡透明度', type: 'range', min: 0.2, max: 1, step: 0.02 }, S.style.bubbleAlpha)
      + TK.field({ key: 'style.areaWidth', label: '轮廓线宽', type: 'range', min: 0, max: 4, step: 0.1 }, S.style.areaWidth))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '图标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 24, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('X轴设置',
      TK.field({ key: 'style.labelSize', label: '地区标签字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({
        key: 'style.innerHole', label: '中心留白', type: 'range', min: 0, max: 0.5, step: 0.01,
        tip: '原图中心是一块白圆（面积只在环带上）。设 0 就从圆心填充，小值不会被遮住。',
      }, S.style.innerHole))
    + sec('Y轴设置',
      TK.field({
        key: 'style.scaleMode', label: '径向刻度', type: 'select',
        options: [{ v: 'each', t: '面积/气泡各自归一（原图）' }, { v: 'shared', t: '共用最大值（可直接比）' }],
      }, S.style.scaleMode)
      + TK.field({
        key: 'style.ticks', label: '网格圈数', type: 'range', min: 0, max: 8, step: 1,
        tip: '0 = 自动取整齐档。',
      }, S.style.ticks)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.showGrid', label: '显示网格', type: 'switch' }, S.style.showGrid)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.bubbleMinR', label: '最小气泡半径', type: 'range', min: 1, max: 8, step: 0.5 }, S.style.bubbleMinR)
      + TK.field({ key: 'style.bubbleMaxR', label: '最大气泡半径', type: 'range', min: 6, max: 30, step: 0.5 }, S.style.bubbleMaxR))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 480 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：一圈等分的角度轴，每个角度对应一个地区。'
      + '<b>面积层</b>按组（年份）画一条闭合曲线，看出各组在不同地区的轮廓差异；'
      + '<b>气泡层</b>把气泡表里的每个值画成气泡，<b>位置半径和气泡大小都按数值</b>。</p>'
    + '<p><b>数据格式</b>：两张同形宽表（第一列地区名，其余每列一组）。'
      + '只上传一张也能画——另一层自动不画。</p>'
    + '<p><b>径向刻度只对应面积层</b>：默认「各自归一化」——面积按面积表最大值铺满半径，'
      + '气泡按气泡表最大值铺满半径（原图就是这样，两张表量级差很多时才不会一边挤成点）。'
      + '代价是<b>气泡落在 6000 那条线上不代表它等于 6000</b>。要严格可比就把径向刻度切成'
      + '「共用最大值」，这时两张表同一把尺，但小量级那层会显得很扁。</p>'
    + '<p><b>中心留白</b>：原图中心是一块白圆，面积只在环带上（网格线透过去）。'
      + '这是平台的画法，本实现照做并给了「中心留白」参数；设成 0 就从圆心填充，'
      + '小值不会被中心空洞遮住 —— 要读小值时建议关掉留白。</p>'
    + '<p><b>读图边界</b>：① 角度等分不代表地区间有连续关系，相邻角度不是"相近地区"；'
      + '② 面积轮廓是插值出来的，两个角度之间没有数据；'
      + '③ 气泡同时编码位置与大小（冗余），别当两条独立证据。</p>'
    + '</div>');

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1 && !S.t2) { Tools.toast('先载入气泡表或面积表', true); return; }
    try {
      S.data = PBH.parse(S.t2 || [], S.t1 || []);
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
      ui.setPlot(PBH.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    ui.setChips('<span class="chip ok">地区 <b>' + d.nRegion + '</b></span>'
      + '<span class="chip">面积组 <b>' + d.nSeries + '</b></span>'
      + '<span class="chip">气泡组 <b>' + d.bubble.series.length + '</b></span>'
      + '<span class="chip">刻度到 <b>' + PBH.fmtInt(d.rmaxUsed) + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nRegion + ' 个地区、' + d.nSeries + ' 组面积、' + d.bubble.series.length + ' 组气泡；'
      + (d.scaleMode === 'each'
        ? '各自归一（面积轴到 ' + PBH.fmtInt(d.rmaxUsed) + '，气泡轴到 ' + PBH.fmtInt(d.bubbleMaxUsed) + '）'
        : '共用刻度到 ' + PBH.fmtInt(d.rmaxUsed))
      + '，用时 ' + ms + ' ms。' + (d.skipped ? '跳过 ' + d.skipped + ' 行。' : ''));
  }

  /* ---------------- 数据入口 ---------------- */
  function setT(k, rows, label) {
    if (k === 'b1') S.t1 = rows; else S.t2 = rows;
    const nameEl = view.querySelector('#' + k + '-name');
    const dims = view.querySelector('#' + k + '-dims');
    if (nameEl) nameEl.value = label || '';
    if (dims) dims.textContent = rows ? (rows.length - 1) + ' 行 × ' + Math.max(0, (rows[0] || []).length) + ' 列' : '未载入';
  }

  async function loadDemo() {
    const [a, b] = await Promise.all([
      fetch('/static/tools/polararea/demo_bubble.json').then((r) => r.json()),
      fetch('/static/tools/polararea/demo_area.json').then((r) => r.json()),
    ]);
    setT('b1', a.rows, '示例气泡表（31 地区 × 3 年）');
    setT('b2', b.rows, '示例面积表（31 地区 × 3 年）');
    run();
  }

  async function ingest(k, file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      setT(k, rows, file.name);
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  ['b1', 'b2'].forEach((k) => {
    view.querySelector('#' + k + '-pick').addEventListener('click', () => view.querySelector('#' + k + '-drop').click());
    Tools.dropzone(view.querySelector('#' + k + '-drop'), '.xlsx,.xls,.csv,.tsv,.txt', (f) => ingest(k, f));
  });
  view.querySelector('#b1-demo').addEventListener('click', () => loadDemo().catch((e) => Tools.toast(e.message, true)));
  view.querySelector('#b2-demo').addEventListener('click', () => loadDemo().catch((e) => Tools.toast(e.message, true)));
  view.querySelector('#ds-run').addEventListener('click', run);
  view.querySelector('#ds-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(PBH.toCsv(S.data), 'polar_area_' + Tools.stamp() + '.csv');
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
      localStorage.setItem('kunai.polararea.style', JSON.stringify(S.style));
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

  ui.onExport(() => 'polar_area_' + Tools.stamp());

  (async function init() {
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.polararea.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    try { await loadDemo(); } catch (e) { /* 示例取不到就让用户自己传 */ }
  })();
};
