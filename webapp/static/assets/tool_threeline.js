/* 标准三线表（页面版）：主表 + 副表 → 可编辑三线表 SVG
 *
 * 版式对齐平台卡片：四页签「参数选择 / 上传数据 / 图形设置 / 说明」。
 * 核心在 static/tools/threeline/threeline_core.js（纯 SVG，无依赖）。
 */
Pages.tool_threeline = function (view, it) {
  const S = {
    main: null, map: null, res: null,
    params: { title: '', footnote: '', skipMissing: 'false', showTotal: 'false' },
    style: Object.assign({}, TLT.DEFAULT_STYLE),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '主表给数据、副表给标签与单位：分类变量输出 n (%)，连续变量输出 Mean (SD) 与 Median [Min, Max]',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({ key: 'params.title', label: '表题', type: 'text', ph: '留空则不显示' }, S.params.title)
    + TK.field({ key: 'params.footnote', label: '表注', type: 'text', ph: '留空则不显示' }, S.params.footnote)
    + TK.field({ key: 'params.skipMissing', label: '不计算缺失值', type: 'select',
      tip: 'TRUE 时不显示 Missing 行；默认 FALSE，显示各组的缺失个数与百分比。',
      options: [{ v: 'false', t: 'FALSE' }, { v: 'true', t: 'TRUE' }] }, S.params.skipMissing)
    + TK.field({ key: 'params.showTotal', label: '是否计算总值', type: 'select',
      tip: 'TRUE 时在右侧增加 Total (N=总行数) 列。',
      options: [{ v: 'false', t: 'FALSE' }, { v: 'true', t: 'TRUE' }] }, S.params.showTotal)
    + '<div class="tk-hint">两项默认为 FALSE。改参数会立即重算表格。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec" style="margin:2px 0 6px"><b>数据一：主表</b></div>'
    + '<div class="tk-field"><label for="tl-name">文件名</label>'
    + '<input id="tl-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="tl-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="tl-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-drop" id="tl-drop">主表拖进来：首列 header，其余每列一个变量</div>'
    + '<div id="tl-grid" style="margin:8px 0 14px"></div>'
    + '<div class="tk-sec" style="margin:2px 0 6px"><b>数据二：副表</b></div>'
    + '<div class="tk-field"><label for="tl-name2">文件名</label>'
    + '<input id="tl-name2" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="tl-pick2" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="tl-demo2" style="flex:1">示例数据</button></div>'
    + '<div class="tk-drop" id="tl-drop2">副表拖进来：首行 label / unit / 0 / 1 / 2 ...</div>'
    + '<div id="tl-grid2" style="margin-top:8px"></div>'
    + '<div class="tk-hint" id="tl-msg" style="margin-top:10px">两张表都必填。'
    + '副表没列出的主表变量不会出现在最终三线表。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="tl-run">上传并出表</button>'
    + '<button class="btn sm" id="tl-csv">导出表格</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('表格颜色',
      TK.field({ key: 'style.bg', label: '背景颜色', type: 'color' }, S.style.bg)
      + TK.field({ key: 'style.headerBg', label: '表头颜色', type: 'color' }, S.style.headerBg)
      + TK.field({ key: 'style.text', label: '文字颜色', type: 'color' }, S.style.text)
      + TK.field({ key: 'style.border', label: '线条颜色', type: 'color' }, S.style.border))
    + sec('字号与尺寸',
      TK.field({ key: 'style.fontSize', label: '表格字号', type: 'range', min: 7, max: 15, step: 0.5 }, S.style.fontSize)
      + TK.field({ key: 'style.titleSize', label: '表题字号', type: 'range', min: 10, max: 22, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.footnoteSize', label: '表注字号', type: 'range', min: 7, max: 14, step: 0.5 }, S.style.footnoteSize)
      + TK.field({ key: 'style.rowH', label: '行高', type: 'range', min: 22, max: 46, step: 2 }, S.style.rowH)
      + TK.field({ key: 'style.headerH', label: '表头高度', type: 'range', min: 28, max: 60, step: 2 }, S.style.headerH)
      + TK.field({ key: 'style.width', label: '图宽', type: 'range', min: 480, max: 1200, step: 20 }, S.style.width)
      + TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="tl-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="tl-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>三线表</b>是论文里推荐的数据呈现形式：顶线与底线粗、栏目线细，'
    + '没有竖线，必要时才加辅助线。结构包括表题、项目栏、表身和表注。</p>'
    + '<p><b>主表</b>：首列固定叫 header，填分组标签数字（0/1/2...）；'
    + '其余每列一个变量。分类变量用标签数字编码，连续变量直接填数值。</p>'
    + '<p><b>副表</b>：首行固定为 label / unit / 0 / 1 / 2 ...，最后一列由主表标签数字的最大值决定。'
    + 'label 列必须包含 header 及其余要展示的变量；没写进副表的变量不会输出。'
    + 'unit 填单位，会显示在行名后的括号里。标签数字列填类别名称（分类变量）或留空（连续变量）。</p>'
    + '<p><b>统计口径</b>：分类变量按组输出「n (百分比%)」；连续变量按组输出 Mean (SD) 与 '
    + 'Median [Min, Max]，数值按 <b>3 位有效数字</b>排版并四舍五入（1.355→1.36、0.16→0.160、4→4.00）。</p>'
    + '<p><b>参数</b>：表题、表注默认空；「不计算缺失值」默认 FALSE（保留 Missing 行）；'
    + '「是否计算总值」默认 FALSE（不显示 Total 列）。</p>'
    + '<p><b>示例</b>：205 例黑色素瘤随访数据，header 分 3 组（N=14 / 57 / 134）；'
    + 'sex、ulcer 为分类变量，age (years)、thickness (mm) 为连续变量。'
    + '行序按副表 label 顺序：sex → ulcer → age → thickness。</p>'
    + '<p><b>边界</b>：表中百分比以各组 N 为分母；缺失按各组分别统计。'
    + '这张表只做描述统计，组间差异请另做检验并在表注中说明。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridHtml(t) {
    if (!t || !t.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((t[0] || []).length, 6);
    let h = '<div style="max-height:200px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr>' + (t[0] || []).slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 11).forEach((r) => {
      h += '<tr>' + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j > 0)).join('') + '</tr>';
    });
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 10 行 × 前 6 列。</div>';
  }
  function renderGrids() {
    const a = view.querySelector('#tl-grid'), b = view.querySelector('#tl-grid2');
    if (a) a.innerHTML = gridHtml(S.main);
    if (b) b.innerHTML = gridHtml(S.map);
  }

  /* ---------------- 计算与出表 ---------------- */
  function paint() {
    if (!S.res) return;
    try {
      ui.setPlot(TLT.render(S.res, S.style));
    } catch (err) {
      ui.setStatus('出表失败：' + err.message);
      return;
    }
    ui.setChips('<span class="chip">总样本 <b>' + S.res.n + '</b></span>'
      + '<span class="chip">分组 <b>' + S.res.groupNames.length + '</b></span>'
      + '<span class="chip">变量行 <b>' + S.res.rows.filter((r) => r.isHeader).length + '</b></span>'
      + '<span class="chip ok">N <b>' + S.res.groupCodes.map((g) => S.res.N[g]).join(' / ') + '</b></span>');
    ui.setStatus('分类变量 n (%)，连续变量 Mean (SD) / Median [Min, Max]；'
      + '3 位有效数字；行序按副表 label。'
      + (S.params.showTotal === 'true' ? '已包含 Total 列。' : '未包含 Total 列。'));
  }

  function run() {
    if (!S.main || !S.map) { Tools.toast('主表和副表都要上传，或点两个「示例数据」', true); return; }
    try {
      S.res = TLT.compute(S.main, S.map, S.params);
      paint();
    } catch (err) {
      console.error(err);
      S.res = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(which, rows, label) {
    if (!rows || rows.length < 2) throw new Error('至少要表头和一行数据');
    S[which] = rows;
    const nameEl = view.querySelector(which === 'main' ? '#tl-name' : '#tl-name2');
    if (nameEl) nameEl.value = label;
    if (S.main && S.map) {
      const msg = view.querySelector('#tl-msg');
      if (msg) msg.innerHTML = '两张表都已就绪：主表 ' + (S.main.length - 1) + ' 行 × '
        + (S.main[0] || []).length + ' 列；副表 ' + (S.map.length - 1) + ' 行 × '
        + (S.map[0] || []).length + ' 列。';
    }
    renderGrids();
  }

  async function loadDemo(which) {
    const file = which === 'main' ? 'main.csv' : 'map.csv';
    const label = which === 'main' ? '示例主表（205 行临床数据）' : '示例副表（label/unit/标签映射）';
    try {
      const txt = await (await fetch('/static/tools/threeline/' + file, { cache: 'no-store' })).text();
      setTable(which, Tools.parseCsv(txt), label);
      if (S.main && S.map) run();
    } catch (err) {
      Tools.toast('示例数据取不到：' + err.message, true);
    }
  }

  async function ingest(which, file) {
    try {
      const rows = await XLSXRead(file);
      setTable(which, rows, file.name);
      if (S.main && S.map) run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#tl-pick').addEventListener('click', () => view.querySelector('#tl-drop').click());
  view.querySelector('#tl-pick2').addEventListener('click', () => view.querySelector('#tl-drop2').click());
  view.querySelector('#tl-demo').addEventListener('click', () => loadDemo('main'));
  view.querySelector('#tl-demo2').addEventListener('click', () => loadDemo('map'));
  view.querySelector('#tl-run').addEventListener('click', run);
  view.querySelector('#tl-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先出表', true); return; }
    Tools.download('\ufeff' + TLT.toCsv(S.res), 'three_line_table_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#tl-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, TLT.DEFAULT_STYLE);
    S.params = { title: '', footnote: '', skipMissing: 'false', showTotal: 'false' };
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    run();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#tl-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.threeline', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#tl-drop'), '.xlsx,.xls,.csv,.tsv,.txt', (f) => ingest('main', f));
  Tools.dropzone(view.querySelector('#tl-drop2'), '.xlsx,.xls,.csv,.tsv,.txt', (f) => ingest('map', f));
  ui.bind(S, () => { if (S.main && S.map) run(); });
  ui.onExport(() => 'three_line_table_' + Tools.stamp());

  (async function init() {
    renderGrids();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.threeline') || 'null');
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
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo('main');
    await loadDemo('map');
  })();
};
