/* 多组比较差异箱线图（页面版）：大分组分面 + 组内组别箱线图 + 所有两两比较括号
 * 页签：参数选择 / 上传数据 / 图形设置 / 说明
 */
Pages.tool_diffbox = function (view, it) {
  const S = {
    rows: null, data: null,
    params: { test: 't_test' },
    style: Object.assign({}, DIFFBOX.DEFAULT_STYLE, {
      colors: DIFFBOX.DEFAULT_STYLE.colors.slice(),
      bandColors: DIFFBOX.DEFAULT_STYLE.bandColors.slice(),
    }),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '首列组别、其余列为大分组：每格箱线图 + 散点，组内两两差异检验标显著性',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({ key: 'params.test', label: '差异检测', type: 'select',
      tip: 't_test：合并方差双样本 t 检验；wilcox_test：Mann-Whitney U 秩和检验（正态近似）。',
      options: DIFFBOX.TESTS.map((m) => ({ v: m.id, t: m.name })) }, S.params.test)
    + '<div class="tk-note" id="dxb-test-note"></div>'
    + '<div class="tk-hint">表格首行是大分组（如 Gene1、Gene2、Gene3），显示在 X 轴；'
    + '首列是组别（如 High、Med、Low、Ex-Low），按颜色分类。'
    + '每个大分组内对所有组别做两两差异检验，共 C(k,2) 条括号。缺失值留空即可。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="dxb-name">文件名</label>'
    + '<input id="dxb-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="dxb-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="dxb-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-field"><label for="dxb-recent">最近上传</label>'
    + '<select id="dxb-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="dxb-drop">把数据表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首行为大分组名，首列为组别名；缺失值留空</span></div>'
    + '<div id="dxb-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="dxb-msg" style="margin-top:10px">'
    + '首列是组别（High/Med/Low/Ex-Low），其余每列是一个大分组（Gene1/2/3）。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="dxb-run">上传并出图</button>'
    + '<button class="btn sm" id="dxb-csv">导出差异表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const colorFields = DIFFBOX.DEFAULT_STYLE.colors.slice(0, 6).map((c, i) =>
    TK.field({ key: 'style.colors.' + i, label: '组别' + (i + 1) + '颜色', type: 'color' }, c)).join('');
  const bandFields = DIFFBOX.DEFAULT_STYLE.bandColors.slice(0, 5).map((c, i) =>
    TK.field({ key: 'style.bandColors.' + i, label: '分面' + (i + 1) + '背景', type: 'color' }, c)).join('');

  ui.pane('图形设置',
    sec('图形颜色', colorFields
      + TK.field({ key: 'style.showBands', label: '显示分面背景带', type: 'switch' }, S.style.showBands)
      + bandFields)
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('图表设置',
      TK.field({ key: 'style.boxWidth', label: '箱体宽度', type: 'range', min: 0.3, max: 0.95, step: 0.05 }, S.style.boxWidth))
    + sec('散点设置',
      TK.field({ key: 'style.showPoints', label: '显示散点', type: 'switch' }, S.style.showPoints)
      + TK.field({ key: 'style.pointSize', label: '散点大小', type: 'range', min: 1, max: 5, step: 0.2 }, S.style.pointSize)
      + TK.field({ key: 'style.pointAlpha', label: '散点透明度', type: 'range', min: 0.1, max: 1, step: 0.1 }, S.style.pointAlpha))
    + sec('差异设置',
      TK.field({ key: 'style.showBrackets', label: '显示显著性括号', type: 'switch' }, S.style.showBrackets)
      + TK.field({ key: 'style.bracketSize', label: '星号字号', type: 'range', min: 5, max: 13, step: 0.5 }, S.style.bracketSize)
      + TK.field({ key: 'style.bracketStep', label: '括号层间距', type: 'range', min: 0.015, max: 0.08, step: 0.005 }, S.style.bracketStep))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xTitle', label: 'X轴标题', type: 'text', ph: '留空不显示' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y轴标题', type: 'text', ph: '留空不显示' }, S.style.yTitle)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.fontSize', label: '刻度字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.fontSize)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '图宽', type: 'range', min: 560, max: 1200, step: 20 }, S.style.width)
      + TK.field({ key: 'style.height', label: '图高', type: 'range', min: 380, max: 820, step: 20 }, S.style.height)
      + TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="dxb-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="dxb-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画什么</b>：首行大分组（Gene1/2/3）沿 X 轴分面，每个分面内按首列组别'
    + '（High/Med/Low/Ex-Low）画箱线图，箱体是 Q1~Q3、中线是中位数、须线为 1.5×IQR 内的极值；'
    + '叠加的点是原始观测（抖动避免重叠）。</p>'
    + '<p><b>显著性括号</b>：每个分面对组内所有组别做两两差异检验（k 个组别共 C(k,2) 条括号），'
    + '本例 4 组即 6 条。星号口径：**&lt;0.001 为 ****、&lt;0.005 为 ***、&lt;0.01 为 **、'
    + '&lt;0.05 为 *，否则 ns。</p>'
    + '<p><b>差异检测</b>：t_test 用合并方差双样本 t 检验（df=n1+n2−2），要求近似正态、方差齐性；'
    + 'wilcox_test 用 Mann-Whitney U 秩和检验，非参数、对离群值稳健，p 用正态近似（含 ties 与连续性校正），'
    + '与 R 在小样本下的精确 p 会有差异。</p>'
    + '<p><b>示例数据</b>：4 组（High/Med/Low/Ex-Low）× 30 重复 × 3 个 Gene，共 360 观测。'
    + '默认 t-test：每个 Gene 内 High/Med/Low 之间均极显著（****），Low 与 Ex-Low 两组数值完全相同，'
    + 'p=1 标 ns。</p>'
    + '<p><b>边界</b>：每个 Gene 内 6 次、全表 18 次检验，默认未做多重比较校正；'
    + 'k 大时请考虑 Bonferroni 或 BH-FDR。箱线图已显示原始散点，样本量小时结论更可靠；'
    + '若组别为配对设计（同一个体多时间点），本工具的独立样本检验不适用。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';
  function renderGrid() {
    const el = view.querySelector('#dxb-grid');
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
    const el = view.querySelector('#dxb-test-note');
    if (!el) return;
    const m = DIFFBOX.TESTS.find((x) => x.id === S.params.test);
    el.innerHTML = m ? '<b>' + TK.esc(m.name) + '</b>：' + TK.esc(m.note) : '';
  }
  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(DIFFBOX.render(S.data, S.style));
    } catch (err) {
      ui.setStatus('出图失败：' + err.message);
      return;
    }
    const sig = S.data.tests.filter((t) => t.star !== 'ns').length;
    ui.setChips('<span class="chip">大分组 <b>' + S.data.vars.length + '</b></span>'
      + '<span class="chip">组别 <b>' + S.data.groups.length + '</b></span>'
      + '<span class="chip">观测 <b>' + S.data.nObs + '</b></span>'
      + '<span class="chip ok">显著 <b>' + sig + '/' + S.data.tests.length + '</b></span>');
    ui.setStatus('差异检测 ' + S.params.test + '；每个大分组内所有组别两两比较，'
      + '星号 ****&lt;0.001 / ***&lt;0.005 / **&lt;0.01 / *&lt;0.05；缺失按非空值处理。');
  }
  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.data = DIFFBOX.compute(S.rows, S.params.test);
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
    const msg = view.querySelector('#dxb-msg');
    if (msg) msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
      + Math.max.apply(null, rows.map((r) => (r || []).length)) + ' 列；'
      + '首行 ' + (rows[0] || []).length + ' 列，首列为组别。';
    const nameEl = view.querySelector('#dxb-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }
  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/diffbox/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（4 组 × 30 重复 × 3 个 Gene）');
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

  view.querySelector('#dxb-pick').addEventListener('click', () => view.querySelector('#dxb-drop').click());
  view.querySelector('#dxb-demo').addEventListener('click', loadDemo);
  view.querySelector('#dxb-run').addEventListener('click', run);
  view.querySelector('#dxb-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download('\ufeff' + DIFFBOX.toCsv(S.data), 'diff_box_' + S.params.test + '_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#dxb-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, DIFFBOX.DEFAULT_STYLE, {
      colors: DIFFBOX.DEFAULT_STYLE.colors.slice(),
      bandColors: DIFFBOX.DEFAULT_STYLE.bandColors.slice(),
    });
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#dxb-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.diffbox', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#dxb-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#dxb-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });
  ui.bind(S, (path) => {
    if (path === 'params.test') { notes(); if (S.rows) run(); return; }
    if (S.data) paint();
  });
  ui.onExport(() => 'diff_box_' + S.params.test + '_' + Tools.stamp());

  (async function init() {
    notes(); renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.diffbox') || 'null');
      if (saved) {
        if (saved.style) {
          S.style = Object.assign(S.style, saved.style);
          S.style.colors = (saved.style.colors || S.style.colors).slice();
          S.style.bandColors = (saved.style.bandColors || S.style.bandColors).slice();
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
