/* 两组检验柱状图（页面版）
 * 三张表：表达量 / 样本分组 / 比较组 → 上下调计数双面板柱状图。
 * 统计与渲染复用 TWOCNT；页签：参数选择 / 上传数据 / 图形设置 / 说明
 */
Pages.tool_twocnt = function (view, it) {
  const S = {
    rows: [null, null, null], data: null,
    params: { test: 't_test', stat: 'p', alpha: 0.05, log2fc: 1, paired: 'false' },
    style: Object.assign({}, TWOCNT.DEFAULT_STYLE),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '三张表算差异：UP / DOWN 数量按比较组统计，左竖柱右横柱，柱顶标数量',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({ key: 'params.test', label: '差异算法', type: 'select',
      options: TWOCNT.TESTS.map((m) => ({ v: m.id, t: m.name })) }, S.params.test)
    + '<div class="tk-note" id="tc-test-note"></div>'
    + TK.field({ key: 'params.stat', label: '检验值', type: 'select',
      options: TWOCNT.STATS.map((m) => ({ v: m.id, t: m.name })) }, S.params.stat)
    + '<div class="tk-note" id="tc-stat-note"></div>'
    + TK.field({ key: 'params.alpha', label: '检验阈值', type: 'number', num: true, min: 0.001, max: 0.5, ph: '0.05' }, S.params.alpha)
    + TK.field({ key: 'params.log2fc', label: 'log2fc', type: 'number', num: true, min: 0, max: 10, ph: '1' }, S.params.log2fc)
    + TK.field({ key: 'params.paired', label: '配对检验', type: 'select',
      options: [{ v: 'false', t: '否' }, { v: 'true', t: '是' }] }, S.params.paired)
    + '<div class="tk-hint">显著 = 检验值 &lt; 阈值 且 |log2FC| &gt; log2fc 阈值；'
    + 'log2FC = log2(实验组均值 / 对照组均值)。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  const block = (n, title, hint) =>
    '<div class="tk-field" style="margin-top:' + (n === 1 ? '0' : '14px') + '"><label>'
    + title + '</label></div>'
    + '<div class="tk-row" style="gap:6px;margin:4px 0 6px">'
    + '<button class="btn sm primary" id="tc-pick' + n + '" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="tc-demo' + n + '" style="flex:1">示例数据</button></div>'
    + '<input id="tc-name' + n + '" class="tk-input" readonly placeholder="' + title + '文件名">'
    + '<div class="tk-drop" id="tc-drop' + n + '" style="margin-top:6px">' + hint + '</div>'
    + '<div id="tc-grid' + n + '" style="margin-top:6px"></div>';

  ui.pane('上传数据',
    block(1, '数据一（表达量矩阵）', '数据一拖进来（xlsx / csv / txt）')
    + block(2, '数据二（样本分组）', '数据二拖进来：首列样本、次列分组')
    + block(3, '数据三（比较组）', '数据三拖进来：首列实验组、次列对照组')
    + '<div class="tk-hint" id="tc-msg" style="margin-top:10px">'
    + '三张表都要载入才出图。数据二、数据三可以不带表头，首行直接就是数据。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="tc-run">上传并出图</button>'
    + '<button class="btn sm" id="tc-csv">导出差异表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图形颜色',
      TK.field({ key: 'style.colorDown', label: 'DOWN 颜色', type: 'color' }, S.style.colorDown)
      + TK.field({ key: 'style.colorUp', label: 'UP 颜色', type: 'color' }, S.style.colorUp))
    + sec('柱状设置',
      TK.field({ key: 'style.barWidth', label: '柱宽', type: 'range', min: 0.2, max: 0.7, step: 0.02 }, S.style.barWidth)
      + TK.field({ key: 'style.showValue', label: '柱顶标数值', type: 'switch' }, S.style.showValue)
      + TK.field({ key: 'style.valueSize', label: '数值字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.valueSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('坐标轴设置',
      TK.field({ key: 'style.yTitle', label: '左图 Y轴标题', type: 'text' }, S.style.yTitle)
      + TK.field({ key: 'style.xTitle', label: '右图 X轴标题', type: 'text' }, S.style.xTitle)
      + TK.field({ key: 'style.suffix', label: '比较组后缀', type: 'text', ph: '如 _Metabo，留空则只显示 BvsA' }, S.style.suffix)
      + TK.field({ key: 'style.fontSize', label: '刻度字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.fontSize)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '图宽', type: 'range', min: 560, max: 1300, step: 20 }, S.style.width)
      + TK.field({ key: 'style.height', label: '图高', type: 'range', min: 280, max: 800, step: 20 }, S.style.height)
      + TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="tc-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="tc-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>做什么</b>：对每个比较组（如 CvsB 表示 C 组比 B 组）逐物质做差异检验，'
    + '统计达到「检验值 &lt; 阈值 且 |log2FC| &gt; 阈值」的物质数，按方向分成 UP 与 DOWN。'
    + '左图竖柱、右图横柱，其实是同一份数字的两种排布。</p>'
    + '<p><b>log2FC</b>：log2(实验组均值 / 对照组均值)。比较组表里第一列是实验组、第二列是对照组，'
    + '写反了方向就会整组颠倒，上传前请核对。</p>'
    + '<p><b>检验值 P / Q</b>：P 是原始 p 值；Q 是 BH-FDR 校正后的 q 值（在当前比较组的全部物质内校正）。'
    + '物质数多时用 Q 更稳妥，代价是显著数会明显减少——本例 50 个物质、Wilcoxon + Q 时三个比较组都是 0。</p>'
    + '<p><b>配对</b>：勾选后要求两组样本按顺序一一对应（同一批受试者的前后两次），'
    + '此时 t 检验变为配对 t、Wilcoxon 变为符号秩。</p>'
    + '<p><b>边界</b>：只有 3 vs 3 这类极小样本，t 检验的正态性假设很勉强，'
    + 'p 值仅作排序参考；Wilcoxon 在 n=3 时最小可达 p≈0.1，几乎不可能显著。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';
  function renderGrid(n) {
    const el = view.querySelector('#tc-grid' + n);
    if (!el) return;
    const t = S.rows[n - 1];
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:8px">数据' + n + ' 还没有载入。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, n === 1 ? 7 : 3);
    let h = '<div style="max-height:150px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr>' + (t[0] || []).slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 9).forEach((r) => {
      h += '<tr>' + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j > 0)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function notes() {
    const mt = TWOCNT.TESTS.find((x) => x.id === S.params.test);
    const ms = TWOCNT.STATS.find((x) => x.id === S.params.stat);
    const e1 = view.querySelector('#tc-test-note');
    const e2 = view.querySelector('#tc-stat-note');
    if (e1) e1.innerHTML = mt ? '<b>' + TK.esc(mt.name) + '</b>：' + TK.esc(mt.note) : '';
    if (e2) e2.innerHTML = ms ? '<b>' + TK.esc(ms.name) + '</b>：' + TK.esc(ms.note) : '';
  }
  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(TWOCNT.render(S.data, S.style));
    } catch (err) {
      ui.setStatus('出图失败：' + err.message);
      return;
    }
    const tot = S.data.summary.reduce((a, s) => a + s.total, 0);
    ui.setChips('<span class="chip">比较组 <b>' + S.data.summary.length + '</b></span>'
      + '<span class="chip">物质 <b>' + new Set(S.data.detail.map((d) => d.mid)).size + '</b></span>'
      + '<span class="chip">显著 <b>' + tot + '</b></span>'
      + '<span class="chip ok">阈值 <b>' + (S.data.useQ ? 'Q' : 'P') + '&lt;' + S.data.alpha + '</b></span>');
    ui.setStatus('差异算法 ' + S.data.test + '；检验值 ' + (S.data.useQ ? 'Q（BH）' : 'P')
      + '；阈值 ' + S.data.alpha + '；|log2FC| > ' + S.data.lfcCut + '。');
  }
  function run() {
    if (!S.rows[0] || !S.rows[1] || !S.rows[2]) {
      Tools.toast('三张表都要先载入（或点示例数据）', true);
      return;
    }
    try {
      S.data = TWOCNT.compute(S.rows[0], S.rows[1], S.rows[2], {
        test: S.params.test, stat: S.params.stat,
        alpha: Number(S.params.alpha), log2fc: Number(S.params.log2fc),
        paired: S.params.paired === 'true', suffix: S.style.suffix,
      });
      paint();
    } catch (err) {
      console.error(err);
      S.data = null;
      ui.setChips(''); ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }
  function setTable(n, rows, label) {
    if (!rows || rows.length < 2) throw new Error('数据' + n + ' 至少需要两行');
    S.rows[n - 1] = rows;
    const nameEl = view.querySelector('#tc-name' + n);
    if (nameEl) nameEl.value = label;
    renderGrid(n);
  }
  async function loadDemo(n) {
    try {
      const txt = await (await fetch('/static/tools/twocnt/demo' + n + '.csv', { cache: 'no-store' })).text();
      const label = ['示例数据一（50 物质 × 9 样本）', '示例数据二（9 样本 → 3 组）', '示例数据三（3 个比较组）'][n - 1];
      setTable(n, Tools.parseCsv(txt), label);
      if (S.rows[0] && S.rows[1] && S.rows[2]) run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }
  async function ingest(n, file) {
    try {
      const rows = await XLSXRead(file);
      setTable(n, rows, file.name);
      if (S.rows[0] && S.rows[1] && S.rows[2]) run();
    } catch (e) { console.error(e); Tools.toast('读取失败：' + e.message, true); }
  }

  [1, 2, 3].forEach((n) => {
    view.querySelector('#tc-pick' + n).addEventListener('click', () => view.querySelector('#tc-drop' + n).click());
    view.querySelector('#tc-demo' + n).addEventListener('click', () => loadDemo(n));
    Tools.dropzone(view.querySelector('#tc-drop' + n), '.xlsx,.xls,.csv,.tsv,.txt', (file) => ingest(n, file));
  });
  view.querySelector('#tc-run').addEventListener('click', run);
  view.querySelector('#tc-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download('\ufeff' + TWOCNT.toCsv(S.data), 'two_group_count_' + S.params.test + '_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#tc-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, TWOCNT.DEFAULT_STYLE);
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#tc-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.twocnt', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  ui.bind(S, (path) => {
    if (path.indexOf('params.') === 0) { notes(); if (S.data) run(); return; }
    if (path === 'style.suffix' && S.data) {
      S.data.suffix = S.style.suffix;
      paint();
      return;
    }
    if (S.data) paint();
  });
  ui.onExport(() => 'two_group_count_' + S.params.test + '_' + Tools.stamp());

  (async function init() {
    notes();
    [1, 2, 3].forEach(renderGrid);
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.twocnt') || 'null');
      if (saved) {
        if (saved.style) S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        view.querySelectorAll('[data-bind]').forEach((el) => {
          const v = TK.getPath(S, el.dataset.bind);
          if (el.type === 'checkbox') el.checked = !!v;
          else if (v != null) el.value = v;
          else el.value = '';
        });
      }
    } catch (e) { /* 忽略 */ }
    await Promise.all([loadDemo(1), loadDemo(2), loadDemo(3)]);
    run();
  })();
};
