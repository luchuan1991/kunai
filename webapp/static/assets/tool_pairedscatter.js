/* 配对连线散点图（页面版）：同一行多测量互为配对 → 分面散点 + 连线 + 显著性括号
 *
 * 版式对齐平台卡片：四页签「参数选择 / 上传数据 / 图形设置 / 说明」，
 * 差异算法可选配对 T 检验（默认）或 Wilcoxon 配对秩和检验。
 * 核心在 static/tools/pairedscatter/pairedscatter_core.js（依赖 corrheat_core.js）。
 */
Pages.tool_pairedscatter = function (view, it) {
  const S = {
    rows: null, data: null,
    params: { method: 'paired_t' },
    style: Object.assign({}, PS.DEFAULT_STYLE, {
      colors: PS.DEFAULT_STYLE.colors.slice(),
      markers: PS.DEFAULT_STYLE.markers.slice(),
    }),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '同一行多个测量互为配对：分面散点 + 配对连线 + 配对检验显著性括号',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.method', label: '差异算法', type: 'select',
      tip: '配对 T 检验比较配对差值的均值，要求差值近似正态、对离群值敏感；'
        + 'Wilcoxon 符号秩是非参数方法，不要求正态、对离群值更稳健。',
      options: PS.METHODS.map((m) => ({ v: m.id, t: m.name })),
    }, S.params.method)
    + '<div class="tk-note" id="ps-method-note"></div>'
    + '<div class="tk-hint">默认配对 T 检验。同一行的多个数据两两配对；'
    + '含空值（NA）的行，只在两列都非缺失时纳入该对检验。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="ps-name">文件名</label>'
    + '<input id="ps-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="ps-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ps-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-field"><label for="ps-recent">最近上传</label>'
    + '<select id="ps-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="ps-drop">把数据表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列分组，其后每列为一次测量；首行列名作为 X 轴标题</span></div>'
    + '<div id="ps-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="ps-msg">同一行在各测量列之间两两配对；'
    + '缺失值按列对完整剔除，状态栏报告整行缺失数。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ps-run">上传</button>'
    + '<button class="btn sm" id="ps-csv">导出检验表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const colorFields = S.style.colors.map((c, i) =>
    TK.field({ key: 'style.colors.' + i, label: '测量' + (i + 1) + '颜色', type: 'color' }, c)).join('');

  ui.pane('图形设置',
    sec('图表设置',
      colorFields
      + TK.field({ key: 'style.pointSize', label: '点大小', type: 'range', min: 1.5, max: 7, step: 0.1 }, S.style.pointSize)
      + TK.field({ key: 'style.lineWidth', label: '连线粗细', type: 'range', min: 0.3, max: 2.5, step: 0.1 }, S.style.lineWidth)
      + TK.field({ key: 'style.lineColor', label: '连线颜色', type: 'color' }, S.style.lineColor)
      + TK.field({ key: 'style.jitter', label: '点横向抖动', type: 'range', min: 0, max: 0.12, step: 0.005 }, S.style.jitter)
      + TK.field({ key: 'style.showBrackets', label: '显示显著性括号', type: 'switch' }, S.style.showBrackets))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '总标题', type: 'text', ph: '留空则不画总标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '总标题字号', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '总标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titlePanelSize', label: '分面标题字号', type: 'range', min: 8, max: 18, step: 0.5 }, S.style.titlePanelSize))
    + sec('坐标轴设置',
      TK.field({ key: 'style.labelSize', label: '坐标轴字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.bracketSize', label: '显著性字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.bracketSize))
    + sec('标签设置',
      '<div class="tk-hint">X 轴标签取数据表首行的测量列名；分面标题取首列的分组名。'
      + '字号在「坐标轴设置」里调。</div>')
    + sec('图形大小',
      TK.field({ key: 'style.panelW', label: '单分面宽度', type: 'range', min: 220, max: 560, step: 10 }, S.style.panelW)
      + TK.field({ key: 'style.height', label: '图高', type: 'range', min: 340, max: 760, step: 20 }, S.style.height)
      + TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ps-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="ps-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画什么</b>：每个分面是一个分组；X 轴是同一受试者的多次测量，'
    + '灰色细线把同一个体的测量连起来，彩色点是各次测量的取值。'
    + '这种画法能同时看到「整体变化趋势」和「每个个体的变化方向」。</p>'
    + '<p><b>配对 T 检验</b>：先算每对差值 d，再检验 d 的均值是否为 0。'
    + '要求差值近似正态、对离群值敏感，适合连续且正态的配对数据。</p>'
    + '<p><b>Wilcoxon 符号秩检验</b>：对 |d| 排秩，用正差秩和 W+ 做非参数检验。'
    + '不要求正态、对离群值更稳健。本页 p 值用正态近似（含 ties 与连续性校正），'
    + 'R 在 n 较小时默认用精确分布，极小 p 会有差异，正式报告请用 R 复核。</p>'
    + '<p><b>显著性标记</b>：p&lt;0.001 → ***、&lt;0.01 → **、&lt;0.05 → *，否则 NS。'
    + '三对测量会产生三次检验，k 大时请做多重比较校正。</p>'
    + '<p><b>缺失值</b>：某行有 NA 时，该个体只在两列都非缺失的那一对里参与检验；'
    + '连线也只连有效测量。整行都没有有效值时会跳过并报告行号。</p>'
    + '<p><b>示例数据</b>：A/B 两组各 22 个配对样本，测量为 ACSF / Puerarin / Wash。'
    + '默认配对 T 检验：A 组 p=0.000367 / 0.0171 / 0.00359；'
    + 'B 组 p=0.0101 / 0.97 / 0.00853。</p>'
    + '<p><b>导出</b>：SVG / PNG / PDF / TIFF 四格式可编辑成品；'
    + '「导出检验表」给出每组的检验统计量、n、p 与显著性。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function renderGrid() {
    const el = view.querySelector('#ps-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。点「示例数据」或把表拖进来。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 5);
    let h = '<div style="max-height:236px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr>' + (t[0] || []).slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 16).forEach((r) => {
      h += '<tr>' + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j > 0)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 15 行。</div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function notes() {
    const el = view.querySelector('#ps-method-note');
    if (!el) return;
    const m = PS.METHODS.find((x) => x.id === S.params.method);
    el.innerHTML = m ? '<b>' + TK.esc(m.name) + '</b>：' + TK.esc(m.note) : '';
  }

  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(PS.render(S.data, S.style));
    } catch (err) {
      ui.setStatus('出图失败：' + err.message);
      return;
    }
    const nPairs = S.data.panels.reduce((s, p) => s + p.pairs.length, 0);
    const sig = S.data.panels.reduce((s, p) => s + p.pairs.filter((x) => x.star !== 'NS').length, 0);
    ui.setChips('<span class="chip">分组 <b>' + S.data.groups.length + '</b></span>'
      + '<span class="chip">测量 <b>' + S.data.vars.length + '</b></span>'
      + '<span class="chip">配对检验 <b>' + nPairs + '</b></span>'
      + '<span class="chip ok">显著 <b>' + sig + '/' + nPairs + '</b></span>');
    ui.setStatus('差异算法：' + (S.params.method === 'wilcoxon' ? 'Wilcoxon 符号秩（正态近似）' : '配对 T 检验')
      + '；星号 p<0.001 ***、<0.01 **、<0.05 *，否则 NS。'
      + (S.data.dropped.length ? '跳过整行缺失 ' + S.data.dropped.length + ' 行。' : ''));
  }

  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.data = PS.compute(S.rows, S.params.method);
      paint();
    } catch (err) {
      console.error(err);
      S.data = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 3) throw new Error('至少要有表头和两行数据');
    S.rows = rows;
    const msg = view.querySelector('#ps-msg');
    if (msg) msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
      + Math.max.apply(null, rows.map((r) => (r || []).length)) + ' 列；首列分组，其余列为配对测量。';
    const nameEl = view.querySelector('#ps-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/pairedscatter/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（A/B 组 × ACSF/Puerarin/Wash）');
      run();
    } catch (err) {
      Tools.toast('示例数据取不到：' + err.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      setTable(rows, file.name);
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#ps-pick').addEventListener('click', () => view.querySelector('#ps-drop').click());
  view.querySelector('#ps-demo').addEventListener('click', loadDemo);
  view.querySelector('#ps-run').addEventListener('click', run);
  view.querySelector('#ps-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download('\ufeff' + PS.toCsv(S.data), 'paired_test_' + S.params.method + '_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#ps-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, PS.DEFAULT_STYLE, {
      colors: PS.DEFAULT_STYLE.colors.slice(), markers: PS.DEFAULT_STYLE.markers.slice(),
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
  view.querySelector('#ps-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.pairedscatter', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#ps-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#ps-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });

  ui.bind(S, (path) => {
    if (path === 'params.method') { notes(); if (S.rows) run(); return; }
    if (S.data) paint();
  });
  ui.onExport(() => 'paired_scatter_' + S.params.method + '_' + Tools.stamp());

  (async function init() {
    notes();
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.pairedscatter') || 'null');
      if (saved) {
        if (saved.style) {
          S.style = Object.assign(S.style, saved.style);
          S.style.colors = (saved.style.colors || S.style.colors).slice();
          S.style.markers = (saved.style.markers || S.style.markers).slice();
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
