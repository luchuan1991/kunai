/* 贝塞尔曲线箱线图（页面版）
 * 统计与渲染复用 STACKBOX；页签：参数选择 / 上传数据 / 图形设置 / 说明
 */
Pages.tool_stackbox = function (view, it) {
  const S = {
    rows: null, data: null,
    params: { test2: 't_test', testK: 'anova' },
    style: Object.assign({}, STACKBOX.DEFAULT_STYLE, { colors: STACKBOX.DEFAULT_STYLE.colors.slice() }),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: 'X 轴分类 × 颜色分组的箱线图矩阵：同一样本跨条件连线，每个位置标组间检验星号',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({ key: 'params.test2', label: '双组差异分析', type: 'select',
      options: STACKBOX.TESTS2.map((m) => ({ v: m.id, t: m.name })) }, S.params.test2)
    + '<div class="tk-note" id="sb-test2-note"></div>'
    + TK.field({ key: 'params.testK', label: '多组差异分析', type: 'select',
      options: STACKBOX.TESTSK.map((m) => ({ v: m.id, t: m.name })) }, S.params.testK)
    + '<div class="tk-note" id="sb-testK-note"></div>'
    + '<div class="tk-hint">颜色分组恰好两组时用「双组差异分析」，三组及以上自动改用「多组差异分析」；'
    + '两个下拉都会显示，实际生效的只有一个。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="sb-name">文件名</label>'
    + '<input id="sb-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="sb-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="sb-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-field"><label for="sb-recent">最近上传</label>'
    + '<select id="sb-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="sb-drop">把数据表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列颜色分组，首行其余列为 X 轴分类</span></div>'
    + '<div id="sb-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="sb-msg" style="margin-top:10px">'
    + '首列是颜色分组（如 group1、group2），其余每列一个 X 轴分类（如 Beclin-1、mTOR）；同一行视为同一个体。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="sb-run">上传并出图</button>'
    + '<button class="btn sm" id="sb-csv">导出检验表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图形颜色', STACKBOX.DEFAULT_STYLE.colors.slice(0, 5).map((c, i) =>
      TK.field({ key: 'style.colors.' + i, label: '分组' + (i + 1) + ' 颜色', type: 'color' }, c)).join(''))
    + sec('箱体与连线',
      TK.field({ key: 'style.boxWidth', label: '箱体宽度', type: 'range', min: 0.1, max: 0.24, step: 0.01 }, S.style.boxWidth)
      + TK.field({ key: 'style.groupGap', label: '组间距', type: 'range', min: 0.16, max: 0.5, step: 0.02 }, S.style.groupGap)
      + TK.field({ key: 'style.fillAlpha', label: '箱体填充透明度', type: 'range', min: 0.05, max: 0.8, step: 0.05 }, S.style.fillAlpha)
      + TK.field({ key: 'style.lineAlpha', label: '连线透明度', type: 'range', min: 0.1, max: 1, step: 0.05 }, S.style.lineAlpha)
      + TK.field({ key: 'style.lineWidth', label: '连线粗细', type: 'range', min: 0.3, max: 3, step: 0.1 }, S.style.lineWidth)
      + TK.field({ key: 'style.showPoints', label: '显示原始散点', type: 'switch' }, S.style.showPoints)
      + TK.field({ key: 'style.pointSize', label: '散点大小', type: 'range', min: 1, max: 5, step: 0.2 }, S.style.pointSize))
    + sec('差异值设置',
      TK.field({ key: 'style.showStars', label: '显示显著性星号', type: 'switch' }, S.style.showStars)
      + TK.field({ key: 'style.starSize', label: '星号字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.starSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xTitle', label: 'X轴标题', type: 'text', ph: '留空不显示' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y轴标题', type: 'text' }, S.style.yTitle)
      + TK.field({ key: 'style.fontSize', label: '刻度字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.fontSize)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '图宽', type: 'range', min: 420, max: 1200, step: 20 }, S.style.width)
      + TK.field({ key: 'style.height', label: '图高', type: 'range', min: 280, max: 800, step: 20 }, S.style.height)
      + TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="sb-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="sb-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>怎么读</b>：X 轴每个位置是一类条件（时间点、指标、实验条件），同一位置内并排画出各颜色分组的箱体'
    + '（Q1–Q3，中线为中位数，须为 1.5×IQR 内极值）。同一颜色在相邻位置之间用细线连接，'
    + '一条线就是一行数据（同一个体在各条件下的取值），所以线越平说明该个体变化越小。</p>'
    + '<p><b>显著性</b>：每个 X 位置对全部颜色分组做一次整体检验，星号标在面板顶部：'
    + 'p&lt;0.001 ***、&lt;0.01 **、&lt;0.05 *，否则 ns。'
    + '两组时用 t 检验或 Mann-Whitney U；三组及以上用单因素 ANOVA 或 Kruskal-Wallis。'
    + '整体检验显著只说明「至少有一组不同」，具体哪两组不同需要事后检验。</p>'
    + '<p><b>数据要求</b>：首列是颜色分组，首行其余列是 X 轴分类；同一行必须是同一个体，'
    + '否则连线没有配对含义（此时可以只保留箱线图语义）。缺失值留空，该点连线自动断开。</p>'
    + '<p><b>边界</b>：每个 X 位置独立检验，未做多重比较校正；'
    + 'Kruskal-Wallis 的 p 用卡方近似（含 ties 校正），小样本时偏保守。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';
  function renderGrid() {
    const el = view.querySelector('#sb-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。点「示例数据」或把表拖进来。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 7);
    let h = '<div style="max-height:236px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr>' + (t[0] || []).slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 12).forEach((r) => {
      h += '<tr>' + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j > 0)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 11 行。</div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function notes() {
    const m2 = STACKBOX.TESTS2.find((x) => x.id === S.params.test2);
    const mk = STACKBOX.TESTSK.find((x) => x.id === S.params.testK);
    const e2 = view.querySelector('#sb-test2-note');
    const ek = view.querySelector('#sb-testK-note');
    if (e2) e2.innerHTML = m2 ? '<b>' + TK.esc(m2.name) + '</b>：' + TK.esc(m2.note) : '';
    if (ek) ek.innerHTML = mk ? '<b>' + TK.esc(mk.name) + '</b>：' + TK.esc(mk.note) : '';
  }
  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(STACKBOX.render(S.data, S.style));
    } catch (err) {
      ui.setStatus('出图失败：' + err.message);
      return;
    }
    const sig = S.data.tests.filter((t) => t.star && t.star !== 'ns').length;
    const nObs = Object.keys(S.data.lines).reduce((a, g) => a + S.data.lines[g].length * S.data.xs.length, 0);
    ui.setChips('<span class="chip">X 分类 <b>' + S.data.xs.length + '</b></span>'
      + '<span class="chip">颜色分组 <b>' + S.data.groups.length + '</b></span>'
      + '<span class="chip">观测 <b>' + nObs + '</b></span>'
      + '<span class="chip ok">显著 <b>' + sig + '/' + S.data.tests.length + '</b></span>');
    ui.setStatus('X 轴 ' + S.data.xs.length + ' 类；颜色分组 ' + S.data.groups.length + ' 组；组间检验 '
      + (S.data.groups.length === 2 ? S.data.test2 : S.data.testK) + '；' + sig + ' 个位置显著。');
  }
  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.data = STACKBOX.compute(S.rows, { test2: S.params.test2, testK: S.params.testK });
      paint();
    } catch (err) {
      console.error(err);
      S.data = null;
      ui.setChips(''); ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }
  function setTable(rows, label) {
    if (!rows || rows.length < 3) throw new Error('至少表头和两行数据');
    S.rows = rows;
    const msg = view.querySelector('#sb-msg');
    if (msg) msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
      + Math.max.apply(null, rows.map((r) => (r || []).length)) + ' 列；'
      + '首行 ' + (rows[0] || []).length + ' 列，首列为分组。';
    const nameEl = view.querySelector('#sb-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }
  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/stackbox/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（3 组 × 15 例 × 5 个条件）');
      run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }
  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      setTable(rows, file.name);
      run();
    } catch (e) { console.error(e); Tools.toast('读取失败：' + e.message, true); }
  }

  view.querySelector('#sb-pick').addEventListener('click', () => view.querySelector('#sb-drop').click());
  view.querySelector('#sb-demo').addEventListener('click', loadDemo);
  view.querySelector('#sb-run').addEventListener('click', run);
  view.querySelector('#sb-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download('\ufeff' + STACKBOX.toCsv(S.data), 'stacked_box_' + S.params.test2 + '_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#sb-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, STACKBOX.DEFAULT_STYLE, { colors: STACKBOX.DEFAULT_STYLE.colors.slice() });
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#sb-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.stackbox', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#sb-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#sb-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });
  ui.bind(S, (path) => {
    if (path.indexOf('params.') === 0) { notes(); if (S.rows) run(); return; }
    if (S.data) paint();
  });
  ui.onExport(() => 'stacked_box_' + S.params.test2 + '_' + Tools.stamp());

  (async function init() {
    notes(); renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.stackbox') || 'null');
      if (saved) {
        if (saved.style) {
          S.style = Object.assign(S.style, saved.style);
          S.style.colors = (saved.style.colors || S.style.colors).slice();
        }
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        view.querySelectorAll('[data-bind]').forEach((el) => {
          const v = TK.getPath(S, el.dataset.bind);
          if (el.type === 'checkbox') el.checked = !!v;
          else if (v != null) el.value = v;
          else el.value = '';
        });
      }
    } catch (e) { /* 忽略 */ }
    await loadDemo();
  })();
};
