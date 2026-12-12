/* 事后检验（页面版）：全局检验 + 所有组别两两比较，柱状/箱式/小提琴三联图
 * 页签：参数选择 / 上传数据 / 图形设置 / 说明
 */
Pages.tool_posthoc = function (view, it) {
  const S = {
    rows: null, data: null,
    params: { kind: 'wide', method: 'kruskal' },
    style: Object.assign({}, POSTHOC.DEFAULT_STYLE, { colors: POSTHOC.DEFAULT_STYLE.colors.slice() }),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '全局检验（ANOVA / Kruskal-Wallis）后对全部组别两两比较，输出柱状 / 箱式 / 小提琴图',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({ key: 'params.kind', label: '数据类型', type: 'select',
      tip: '宽数据：首行是物质 ID，每列一个物质；长数据：两列 Group 与 Experssions。',
      options: [{ v: 'wide', t: '宽数据' }, { v: 'long', t: '长数据' }] }, S.params.kind)
    + TK.field({ key: 'params.method', label: '事后检验方法', type: 'select',
      tip: 'ANOVA 配 t 检验；Kruskal_Wallis 配秩和检验。',
      options: POSTHOC.METHODS.map((m) => ({ v: m.id, t: m.name })) }, S.params.method)
    + '<div class="tk-note" id="ph-method-note"></div>'
    + '<div class="tk-hint">全局检验显著后，对所有组别做两两比较并标显著性。'
    + '宽数据首行为物质 ID（建议 3~5 个），长数据列名需为 Group、Experssions（或 Expression）。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="ph-name">文件名</label>'
    + '<input id="ph-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="ph-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ph-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-field"><label for="ph-recent">最近上传</label>'
    + '<select id="ph-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="ph-drop">把数据表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">宽数据首行为物质名；长数据两列 Group / Experssions</span></div>'
    + '<div id="ph-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="ph-msg" style="margin-top:10px">'
    + '按上方选择的数据类型准备表格，示例数据可一键载入。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ph-run">上传并出图</button>'
    + '<button class="btn sm" id="ph-csv">导出两两比较表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const colorFields = POSTHOC.DEFAULT_STYLE.colors.slice(0, 6).map((c, i) =>
    TK.field({ key: 'style.colors.' + i, label: '分组' + (i + 1) + '颜色', type: 'color' }, c)).join('');

  ui.pane('图形设置',
    sec('图形颜色', colorFields)
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('图表设置',
      TK.field({ key: 'style.kind', label: '展示图形', type: 'select',
        tip: '三联图同时画柱状/箱式/小提琴；也可只画其中一种。',
        options: POSTHOC.KINDS.map((k) => ({ v: k.id, t: k.name })) }, S.style.kind)
      + TK.field({ key: 'style.barWidth', label: '图形宽度', type: 'range', min: 0.3, max: 0.9, step: 0.05 }, S.style.barWidth)
      + TK.field({ key: 'style.showPoints', label: '箱线图显示异常值点', type: 'switch' }, S.style.showPoints)
      + TK.field({ key: 'style.showP', label: '显示全局 P 值', type: 'switch' }, S.style.showP)
      + TK.field({ key: 'style.showBrackets', label: '显示显著性括号', type: 'switch' }, S.style.showBrackets)
      + TK.field({ key: 'style.bracketSize', label: '星号字号', type: 'range', min: 5, max: 12, step: 0.5 }, S.style.bracketSize)
      + TK.field({ key: 'style.bracketStep', label: '括号层间距', type: 'range', min: 0.02, max: 0.10, step: 0.005 }, S.style.bracketStep))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xTitle', label: 'X轴标题', type: 'text', ph: '留空不显示' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y轴标题', type: 'text', ph: '留空不显示' }, S.style.yTitle)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.fontSize', label: '刻度字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.fontSize)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '图宽', type: 'range', min: 560, max: 1200, step: 20 }, S.style.width)
      + TK.field({ key: 'style.height', label: '图高', type: 'range', min: 420, max: 900, step: 20 }, S.style.height)
      + TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ph-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="ph-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张卡做什么</b>：先做全局检验（ANOVA 或 Kruskal-Wallis），若总体有差异，'
    + '再对所有组别做两两比较（事后检验），在图上用括号标出显著的组间对。</p>'
    + '<p><b>方法选择</b>：ANOVA 用 F 统计量、要求近似正态与方差齐性，两两比较用合并方差 t 检验；'
    + 'Kruskal-Wallis 基于秩和、不要求正态，两两比较用 Mann-Whitney U 秩和检验。'
    + '全局检验 p 与两两 p 均按所选方法一致。</p>'
    + '<p><b>三种图形</b>：柱状图画均值±标准差；箱式图画 Q1~Q3 与 1.5×IQR 须线，'
    + '散点只画异常值（超出须线的点）；小提琴图用高斯核密度估计展示分布形状，横线为中位数。</p>'
    + '<p><b>星号</b>：****&lt;0.001、***&lt;0.005、**&lt;0.01、*&lt;0.05，否则 ns。'
    + '只画 p&lt;0.05 的括号，按跨度分层避免重叠。</p>'
    + '<p><b>示例数据</b>：6 个物质（A~F）× 22 个重复 = 132 观测。'
    + 'Kruskal-Wallis 全局 p=5.36e−5；15 对两两比较中 6 对显著（A-B、A-D、B-D、C-D、D-E、D-F）。'
    + '宽表与长表导入结果完全一致。</p>'
    + '<p><b>边界</b>：事后检验本身属于探索性分析，未预设对照组；组别多时两两比较次数激增，'
    + '正式结论建议做多重比较校正（Bonferroni / BH-FDR）。Mann-Whitney p 用正态近似，'
    + '小样本精确 p 请用 R 复核。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';
  function renderGrid() {
    const el = view.querySelector('#ph-grid');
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
    const el = view.querySelector('#ph-method-note');
    if (!el) return;
    const m = POSTHOC.METHODS.find((x) => x.id === S.params.method);
    el.innerHTML = m ? '<b>' + TK.esc(m.name) + '</b>：' + TK.esc(m.note) : '';
  }
  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(POSTHOC.render(S.data, S.style));
    } catch (err) {
      ui.setStatus('出图失败：' + err.message);
      return;
    }
    const sig = S.data.tests.filter((t) => t.star !== 'ns').length;
    const gp = isFinite(S.data.globalP) ? S.data.globalP.toExponential(2) : 'NA';
    ui.setChips('<span class="chip">组别 <b>' + S.data.names.length + '</b></span>'
      + '<span class="chip">观测 <b>' + S.data.nObs + '</b></span>'
      + '<span class="chip">比较 <b>' + S.data.tests.length + '</b></span>'
      + '<span class="chip ok">全局 p <b>' + gp + '</b></span>'
      + '<span class="chip ok">显著 <b>' + sig + '/' + S.data.tests.length + '</b></span>');
    ui.setStatus('全局 ' + S.data.globalName + ' + 两两比较；'
      + POSTHOC.KINDS.find((k) => k.id === S.style.kind).name
      + '；星号 ****&lt;0.001 / ***&lt;0.005 / **&lt;0.01 / *&lt;0.05。');
  }
  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.data = POSTHOC.compute(S.rows, S.params.method, S.params.kind);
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
    const msg = view.querySelector('#ph-msg');
    if (msg) msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
      + Math.max.apply(null, rows.map((r) => (r || []).length)) + ' 列；数据类型 '
      + (S.params.kind === 'long' ? '长数据' : '宽数据') + '。';
    const nameEl = view.querySelector('#ph-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }
  async function loadDemo() {
    const url = S.params.kind === 'long'
      ? '/static/tools/posthoc/demo_long.csv' : '/static/tools/posthoc/demo_wide.csv';
    try {
      const txt = await (await fetch(url, { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), S.params.kind === 'long'
        ? '示例数据（长表 132 行）' : '示例数据（宽表 22 行 × 6 物质）');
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

  view.querySelector('#ph-pick').addEventListener('click', () => view.querySelector('#ph-drop').click());
  view.querySelector('#ph-demo').addEventListener('click', loadDemo);
  view.querySelector('#ph-run').addEventListener('click', run);
  view.querySelector('#ph-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download('\ufeff' + POSTHOC.toCsv(S.data), 'posthoc_' + S.params.method + '_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#ph-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, POSTHOC.DEFAULT_STYLE, { colors: POSTHOC.DEFAULT_STYLE.colors.slice() });
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ph-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.posthoc', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#ph-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#ph-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });
  ui.bind(S, (path) => {
    if (path === 'params.kind') { notes(); loadDemo(); return; }
    if (path === 'params.method') { notes(); if (S.rows) run(); return; }
    if (S.data) paint();
  });
  ui.onExport(() => 'posthoc_' + S.params.method + '_' + Tools.stamp());

  (async function init() {
    notes(); renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.posthoc') || 'null');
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
