/* 分组配对检验连线图（页面版）
 * 一张表：变量 / 颜色分组 / 若干配对组 → 每变量一幅小图，同一点跨列直线相连，
 * 两两配对检验在顶部标星号
 * 页签：参数选择 / 上传数据 / 图形设置 / 说明
 */
Pages.tool_plink = function (view, it) {
  const S = {
    rows: null, data: null,
    params: { test: 't' },
    style: Object.assign({}, PLINK.DEFAULT_STYLE, { colors: PLINK.DEFAULT_STYLE.colors.slice() }),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '同一行跨列配对连线，两两检验的显著性标在图顶',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({ key: 'params.test', label: '配对检验算法', type: 'select',
      options: PLINK.TESTS.map((m) => ({ v: m.id, t: m.name })) }, S.params.test)
    + '<div class="tk-note" id="pk-test-note"></div>'
    + '<div class="tk-hint">每幅小图对应第一列的一个变量；第三列起每一列是一个时间点/处理，'
    + '同一行跨列两两配对。缺值（NA）不参与涉及该列的那次检验。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="pk-name">文件名</label>'
    + '<input id="pk-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="pk-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="pk-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-field"><label for="pk-recent">最近上传</label>'
    + '<select id="pk-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="pk-drop">把数据表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第 1 列变量、第 2 列颜色分组、第 3 列起配对组</span></div>'
    + '<details class="wsec" style="margin-top:6px"><summary>或直接粘贴表格</summary>'
    + '<div class="wsec-b"><textarea id="pk-paste" class="tk-input tk-area" spellcheck="false"'
    + ' style="height:96px;font-family:Consolas,monospace;font-size:11px;white-space:pre"'
    + ' placeholder="从 Excel 复制后直接粘贴（Tab 分隔）"></textarea>'
    + '<div class="tk-row" style="margin-top:6px;justify-content:flex-end">'
    + '<button class="btn sm" id="pk-pasteok">载入这段文本</button></div></div></details>'
    + '<div id="pk-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="pk-msg" style="margin-top:10px">'
    + '同一行的多个数值两两配对；数值需大于零（对数纵轴时更是必须）。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="pk-run">上传并出图</button>'
    + '<button class="btn sm" id="pk-csv">导出检验表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const colorFields = PLINK.DEFAULT_STYLE.colors.slice(0, 3).map((c, i) =>
    TK.field({ key: 'style.colors.' + i, label: '色组' + (i + 1) + ' 颜色', type: 'color' }, c)).join('');

  ui.pane('图形设置',
    sec('图表设置', colorFields
      + TK.field({ key: 'style.pointSize', label: '点大小', type: 'range', min: 1.5, max: 9, step: 0.1 }, S.style.pointSize)
      + TK.field({ key: 'style.showLines', label: '显示配对连线', type: 'switch' }, S.style.showLines)
      + TK.field({ key: 'style.lineWidth', label: '连线粗细', type: 'range', min: 0.3, max: 3, step: 0.1 }, S.style.lineWidth)
      + TK.field({ key: 'style.lineColor', label: '连线颜色', type: 'color' }, S.style.lineColor)
      + TK.field({ key: 'style.showBrackets', label: '显示显著性括号', type: 'switch' }, S.style.showBrackets)
      + TK.field({ key: 'style.log', label: '纵轴对数刻度', type: 'switch',
        tip: '数据跨几个数量级时打开，例如本示例 B 面板 0.1~2459。' }, S.style.log))
    + sec('标题设置',
      TK.field({ key: 'style.titleSize', label: '面板标题字号', type: 'range', min: 9, max: 22, step: 0.5 }, S.style.titleSize))
    + sec('坐标轴设置',
      TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text' }, S.style.yTitle)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor))
    + sec('标签设置',
      TK.field({ key: 'style.labelSize', label: '轴标题字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.fontSize', label: '刻度字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.fontSize))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '图宽', type: 'range', min: 520, max: 1400, step: 20 }, S.style.width)
      + TK.field({ key: 'style.height', label: '图高', type: 'range', min: 340, max: 900, step: 20 }, S.style.height)
      + TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Times', t: 'Times / 宋体' }, { v: 'Arial', t: 'Arial' }] }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="pk-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="pk-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画什么</b>：每一行是一个受试对象，同一行在几列上的数值用细线连起来，'
    + '点的颜色由第二列的颜色分组决定。每幅小图的标题取第一列的变量名。'
    + '顶部括号是同一行跨列的两两配对检验结果，***P&lt;0.001、**P&lt;0.01、*P&lt;0.05，不显著不画。</p>'
    + '<p><b>数据格式</b>：第 1 列变量、第 2 列颜色分组、第 3 列起为参与配对的各列'
    + '（如 ACSF、Puerarin、Wash），列名会成为 x 轴标签。数值可以为负；只有打开「纵轴对数刻度」时才要求该面板全为正。'
    + '某行某一列为空时，涉及该列的那次检验会跳过这一行，其余比较照常。</p>'
    + '<p><b>配对T检验</b>：比较两列差值的均值是否偏离 0，要求差值近似正态，对离群值敏感；'
    + '<b>配对秩和检验</b>：Wilcoxon 符号秩，比较差值的中位数，不要求正态，抗离群值。'
    + '样本量 ≤ 60 时枚举全部符号组合算精确双侧 p：无结时与 R / SciPy 的 exact 完全一致；'
    + '有并列秩时按平均秩枚举（R 遇到结会报警告并退为正态近似，两者会差一点，星号通常不变）。'
    + '更大样本退正态近似。</p>'
    + '<p><b>示例数据</b>：A / B 两个变量，各有 ACSF、Puerarin、Wash 三列，'
    + '颜色分组 line1 / line2。B 的 Wash 列有 10 个空值，所以 B 面板里涉及 Wash 的两组比较 n=18。'
    + '<a href="/static/tools/plink/demo2.csv" download>demo2.csv</a> 是另一个数据集：'
    + '无空值，A 为正、B 全为负；这时对数纵轴对该面板无定义，程序会自动退回线性。</p>'
    + '<p><b>边界</b>：一幅图里做了 3 次两两比较，没有做多重比较校正。'
    + '示例数据 B 面板跨 0.1~2459（4 个数量级），线性纵轴会把低值挤成一条，'
    + '这时打开「纵轴对数刻度」更合适；若某面板含非正值，对数轴会被自动关闭以免整幅图空白。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';
  function renderGrid() {
    const el = view.querySelector('#pk-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。点「示例数据」或把表拖进来。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 6);
    let h = '<div style="max-height:236px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr>' + (t[0] || []).slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 12).forEach((r) => {
      h += '<tr>' + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j >= 2)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 11 行。</div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function notes() {
    const m = PLINK.TESTS.find((x) => x.id === S.params.test);
    const el = view.querySelector('#pk-test-note');
    if (el) el.innerHTML = m ? '<b>' + TK.esc(m.name) + '</b>：' + TK.esc(m.note) : '';
  }
  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(PLINK.render(S.data, S.style));
    } catch (err) {
      ui.setStatus('出图失败：' + err.message);
      return;
    }
    const d = S.data;
    const sig = d.panels.reduce((s, p) => s + p.tests.filter((t) => t.star !== 'ns').length, 0);
    const all = d.panels.reduce((s, p) => s + p.tests.length, 0);
    ui.setChips('<span class="chip">变量 <b>' + d.vars.length + '</b></span>'
      + '<span class="chip">配对列 <b>' + d.cols.length + '</b></span>'
      + '<span class="chip">行 <b>' + d.nRow + '</b></span>'
      + '<span class="chip ok">显著 <b>' + sig + '/' + all + '</b></span>');
    const pmin = Math.min.apply(null, d.panels.map((p) => Math.min.apply(null,
      p.tests.filter((t) => isFinite(t.p)).map((t) => t.p))));
    ui.setStatus(d.vars.join(' / ') + ' 共 ' + d.nRow + ' 行；'
      + (d.test === 'wilcox' ? '配对秩和（精确）' : '配对 t') + '：'
      + all + ' 次两两比较中 ' + sig + ' 次显著，最小 P = ' + PLINK.fmtP(pmin) + '。');
  }
  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.data = PLINK.compute(S.rows, { test: S.params.test, log: !!S.style.log });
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
    const msg = view.querySelector('#pk-msg');
    if (msg) {
      const nCol = Math.max.apply(null, rows.map((r) => (r || []).length));
      msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × ' + nCol
        + ' 列；第 1 列变量、第 2 列色组、第 3 列起 ' + Math.max(0, nCol - 2) + ' 个配对组。';
    }
    const nameEl = view.querySelector('#pk-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }
  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/plink/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（A/B × ACSF-Puerarin-Wash × line1/line2）');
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

  view.querySelector('#pk-pick').addEventListener('click', () => view.querySelector('#pk-drop').click());
  view.querySelector('#pk-demo').addEventListener('click', loadDemo);
  view.querySelector('#pk-run').addEventListener('click', run);
  view.querySelector('#pk-pasteok').addEventListener('click', () => {
    const ta = view.querySelector('#pk-paste');
    const txt = (ta && ta.value || '').trim();
    if (!txt) { Tools.toast('粘贴框是空的', true); return; }
    try { setTable(Tools.parseCsv(txt), '粘贴内容'); run(); }
    catch (e) { Tools.toast(e.message, true); }
  });
  view.querySelector('#pk-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download('\ufeff' + PLINK.toCsv(S.data), 'paired_link_' + S.params.test + '_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#pk-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, PLINK.DEFAULT_STYLE, { colors: PLINK.DEFAULT_STYLE.colors.slice() });
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    if (S.rows) run();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#pk-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.plink', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#pk-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#pk-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });
  ui.bind(S, (path) => {
    if (path.indexOf('params.') === 0) { notes(); if (S.rows) run(); return; }
    if (path === 'style.log' && S.rows) { run(); return; }
    if (S.data) paint();
  });
  ui.onExport(() => 'paired_link_' + S.params.test + '_' + Tools.stamp());

  (async function init() {
    notes(); renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.plink') || 'null');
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
