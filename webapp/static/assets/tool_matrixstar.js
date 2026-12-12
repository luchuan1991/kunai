/* 矩阵星标柱状图（页面版）
 * 统计与渲染复用 MSTAR；页签：参数选择 / 上传数据 / 图形设置 / 说明
 */
Pages.tool_matrixstar = function (view, it) {
  const S = {
    rows: null, data: null,
    params: { compare: 'pairwise', test: 't_test', err: 'sd' },
    style: Object.assign({}, MSTAR.DEFAULT_STYLE, { colors: MSTAR.DEFAULT_STYLE.colors.slice() }),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '多物质分面柱状图：每个物质独立纵轴，两两比较的 P 值按跨度分层标星号',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({ key: 'params.compare', label: '比较方式', type: 'select',
      options: MSTAR.COMPARES.map((m) => ({ v: m.id, t: m.name })) }, S.params.compare)
    + '<div class="tk-note" id="ms-cmp-note"></div>'
    + TK.field({ key: 'params.test', label: '差异算法', type: 'select',
      options: MSTAR.TESTS.map((m) => ({ v: m.id, t: m.name })) }, S.params.test)
    + '<div class="tk-note" id="ms-test-note"></div>'
    + TK.field({ key: 'params.err', label: '误差棒算法', type: 'select',
      options: MSTAR.ERRS.map((m) => ({ v: m.id, t: m.name })) }, S.params.err)
    + '<div class="tk-note" id="ms-err-note"></div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="ms-name">文件名</label>'
    + '<input id="ms-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="ms-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ms-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-field"><label for="ms-recent">最近上传</label>'
    + '<select id="ms-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="ms-drop">把数据表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列分组，首行其余列为物质；每组每个物质至少 2 个数值</span></div>'
    + '<div id="ms-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="ms-msg" style="margin-top:10px">'
    + '首列是分组（如 Tg-B1、WT），其余每列是一个物质（如 Beclin-1、mTOR）。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ms-run">上传并出图</button>'
    + '<button class="btn sm" id="ms-csv">导出检验表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const colorFields = MSTAR.DEFAULT_STYLE.colors.slice(0, 5).map((c, i) =>
    TK.field({ key: 'style.colors.' + i, label: '分组' + (i + 1) + '颜色', type: 'color' }, c)).join('');

  ui.pane('图形设置',
    sec('图形颜色', colorFields)
    + sec('分面设置',
      TK.field({ key: 'style.cols', label: '每行列数', type: 'range', min: 1, max: 5, step: 1 }, S.style.cols)
      + TK.field({ key: 'style.barWidth', label: '柱宽', type: 'range', min: 0.3, max: 0.95, step: 0.05 }, S.style.barWidth)
      + TK.field({ key: 'style.showErr', label: '显示误差棒', type: 'switch' }, S.style.showErr)
      + TK.field({ key: 'style.showBand', label: '轴下色带', type: 'switch' }, S.style.showBand)
      + TK.field({ key: 'style.grid', label: '显示横向网格', type: 'switch' }, S.style.grid))
    + sec('差异值设置',
      TK.field({ key: 'style.showBrackets', label: '显示显著性括号', type: 'switch' }, S.style.showBrackets)
      + TK.field({ key: 'style.starSize', label: '星号字号', type: 'range', min: 4, max: 12, step: 0.2 }, S.style.starSize)
      + TK.field({ key: 'style.levelStep', label: '括号层间距', type: 'range', min: 1.1, max: 3.2, step: 0.05 }, S.style.levelStep))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('坐标轴设置',
      TK.field({ key: 'style.fontSize', label: '刻度字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.fontSize)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '图宽', type: 'range', min: 560, max: 1300, step: 20 }, S.style.width)
      + TK.field({ key: 'style.height', label: '图高', type: 'range', min: 380, max: 1000, step: 20 }, S.style.height)
      + TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ms-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="ms-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>适用场景</b>：多个物质（指标）的量级差别很大，放在同一根纵轴上小值会被压扁。'
    + '本图把每个物质拆成独立面板、各自一套纵轴，低含量物质也能看清组间差别。</p>'
    + '<p><b>分组</b>：首列为分组，按出现顺序决定颜色与位置。默认「两两比较」，'
    + 'k 组共 k(k−1)/2 次检验；改为「对照组比较」时以第一组为对照，只做 k−1 次。</p>'
    + '<p><b>显著性</b>：括号自下而上按跨度分层（跨度小在下），'
    + 'p&lt;0.001 ***、&lt;0.01 **、&lt;0.05 *，否则 ns。'
    + '每面板独立检验，未做跨物质的多重比较校正，k 大时请在图注说明或改用 FDR。</p>'
    + '<p><b>误差棒</b>：SD 反映离散程度，SEM 反映均值精度，95% CI 用 t(0.975, n−1)·SEM。'
    + '误差棒只向上画，柱高即均值。</p>'
    + '<p><b>边界</b>：t_test 为合并方差（Student）双样本检验，方差不齐时 p 会偏小，'
    + '可改用 Welch 或 wilcox_test；wilcox_test 的 p 用正态近似 + ties 校正，'
    + '小样本（n&lt;8）与 R 的精确 p 有出入。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';
  function renderGrid() {
    const el = view.querySelector('#ms-grid');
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
    const map = [['#ms-cmp-note', MSTAR.COMPARES, S.params.compare],
      ['#ms-test-note', MSTAR.TESTS, S.params.test],
      ['#ms-err-note', MSTAR.ERRS, S.params.err]];
    map.forEach(([sel, list, v]) => {
      const el = view.querySelector(sel);
      if (!el) return;
      const m = list.find((x) => x.id === v);
      el.innerHTML = m ? '<b>' + TK.esc(m.name) + '</b>：' + TK.esc(m.note) : '';
    });
  }
  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(MSTAR.render(S.data, S.style));
    } catch (err) {
      ui.setStatus('出图失败：' + err.message);
      return;
    }
    let sig = 0, tot = 0;
    S.data.stats.forEach((s) => s.tests.forEach((t) => { tot++; if (t.star !== 'ns') sig++; }));
    ui.setChips('<span class="chip">分组 <b>' + S.data.groups.length + '</b></span>'
      + '<span class="chip">物质 <b>' + S.data.vars.length + '</b></span>'
      + '<span class="chip">观测 <b>'
      + S.data.values.reduce((s, g) => s + g.reduce((a, v) => a + v.length, 0), 0) + '</b></span>'
      + '<span class="chip ok">显著 <b>' + sig + '/' + tot + '</b></span>');
    ui.setStatus('比较方式 ' + S.params.compare + '；差异算法 ' + S.params.test + '；误差棒 '
      + S.params.err.toUpperCase() + '；每个物质独立纵轴。');
  }
  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.data = MSTAR.compute(S.rows, S.params);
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
    const msg = view.querySelector('#ms-msg');
    if (msg) msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
      + Math.max.apply(null, rows.map((r) => (r || []).length)) + ' 列；'
      + '首行 ' + (rows[0] || []).length + ' 列，首列为分组。';
    const nameEl = view.querySelector('#ms-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }
  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/matrixstar/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（4 组 × 5 重复 × 5 物质）');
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

  view.querySelector('#ms-pick').addEventListener('click', () => view.querySelector('#ms-drop').click());
  view.querySelector('#ms-demo').addEventListener('click', loadDemo);
  view.querySelector('#ms-run').addEventListener('click', run);
  view.querySelector('#ms-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download('\ufeff' + MSTAR.toCsv(S.data), 'matrix_star_' + S.params.test + '_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#ms-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, MSTAR.DEFAULT_STYLE, { colors: MSTAR.DEFAULT_STYLE.colors.slice() });
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ms-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.matrixstar', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#ms-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#ms-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });
  ui.bind(S, (path) => {
    if (path.indexOf('params.') === 0) { notes(); if (S.rows) run(); return; }
    if (S.data) paint();
  });
  ui.onExport(() => 'matrix_star_' + S.params.test + '_' + Tools.stamp());

  (async function init() {
    notes(); renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.matrixstar') || 'null');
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
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
