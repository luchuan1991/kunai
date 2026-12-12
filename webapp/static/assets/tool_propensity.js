/* 倾向性评分匹配（页面版）：参数 / 上传 / 图形设置 / 说明
 * 核心：static/tools/propensity/propensity_core.js（统计）+ propensity_fig.js（图）
 */
Pages.tool_propensity = function (view, it) {
  const S = {
    rows: null, res: null,
    params: { method: 'glm', match: 'nearest' },
    style: Object.assign({}, PFIG.DEFAULT_STYLE),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '首列样本名、第二列处理(1/0)、其余协变量：计算 PS 并匹配，输出 love plot 与平衡表',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({ key: 'params.match', label: '匹配方法', type: 'select',
      tip: '最邻近：按 PS 差值贪心配对；精确：先按整数/分类协变量分层再配；'
        + '全局最优：Hungarian 算法最小化总 PS 距离。',
      options: PENS.MATCHES.map((m) => ({ v: m.id, t: m.name })) }, S.params.match)
    + '<div class="tk-note" id="pe-match-note"></div>'
    + TK.field({ key: 'params.method', label: '距离计算方法', type: 'select',
      tip: '广义线性模型（logit GLM）为默认；logistic/lasso/ridge/randomforest 供不同数据情形选择。',
      options: PENS.METHODS.map((m) => ({ v: m.id, t: m.name })) }, S.params.method)
    + '<div class="tk-note" id="pe-method-note"></div>'
    + '<div class="tk-hint">分类变量自动做哑变量（以最后一个水平为参照，如 race 的 white）；'
    + '数值变量先标准化再建模。改参数会立即重算。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="pe-name">文件名</label>'
    + '<input id="pe-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="pe-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="pe-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-field"><label for="pe-recent">最近上传</label>'
    + '<select id="pe-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="pe-drop">把数据表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列样本名，第二列处理 1/0，其余为协变量</span></div>'
    + '<div id="pe-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="pe-msg" style="margin-top:10px">'
    + '处理列必须同时有 0 和 1；缺失行会被跳过。第一个样本名与后续列名可用中文。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="pe-run">上传并匹配</button>'
    + '<button class="btn sm" id="pe-csv">导出平衡表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('图形颜色',
      TK.field({ key: 'style.beforeColor', label: '匹配前点颜色', type: 'color' }, S.style.beforeColor)
      + TK.field({ key: 'style.afterColor', label: '匹配后点颜色', type: 'color' }, S.style.afterColor)
      + TK.field({ key: 'style.gridColor', label: '网格线颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.lineColor', label: '轴线颜色', type: 'color' }, S.style.lineColor)
      + TK.field({ key: 'style.tableBg', label: '表格背景', type: 'color' }, S.style.tableBg)
      + TK.field({ key: 'style.bg', label: '画布背景', type: 'color' }, S.style.bg))
    + sec('图表设置',
      TK.field({ key: 'style.fontSize', label: '表格字号', type: 'range', min: 7, max: 13, step: 0.5 }, S.style.fontSize)
      + TK.field({ key: 'style.labelSize', label: '变量名号', type: 'range', min: 6, max: 13, step: 0.5 }, S.style.labelSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 22, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xTitle', label: 'X轴标题', type: 'text' }, S.style.xTitle))
    + sec('图例设置',
      TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 13, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '图宽', type: 'range', min: 760, max: 1500, step: 20 }, S.style.width)
      + TK.field({ key: 'style.height', label: '图高', type: 'range', min: 440, max: 900, step: 20 }, S.style.height)
      + TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="pe-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="pe-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>做什么</b>：用协变量拟合倾向性评分 PS，再从对照组找与处理组 PS 相近的个体配对，'
    + '最后比较匹配前后各协变量的平衡程度。左侧 love plot 中实心点是匹配前 ASMD、空心点是匹配后；'
    + '右侧三线表给 Mean (SD)、Median [Min, Max] 与 P 值。</p>'
    + '<p><b>PS 模型</b>：广义线性模型（logit GLM，默认）与 logistic 回归用 IRLS；'
    + 'lasso / ridge 用惩罚 Logistic 梯度下降；randomforest 是轻量 bootstrap 树集成。'
    + '数值协变量先标准化，分类变量自动哑变量化（以最后一个水平为参照，如 race 的 white）。</p>'
    + '<p><b>匹配</b>：最邻近为无放回贪心；精确匹配先按整数/分类协变量分层再按 PS 取最近；'
    + '全局最优用 Hungarian 算法最小化全体配对距离总和。</p>'
    + '<p><b>ASMD</b> = |均值_处理 − 均值_对照| / √((SD_t² + SD_c²)/2)。'
    + '一般 ASMD &lt; 0.1 认为平衡较好；p 值是 Welch t 检验的近似，'
    + '大样本下很小的差异也能显著，所以看平衡请以 ASMD 为主。</p>'
    + '<p><b>示例</b>：614 行（处理 185 / 对照 429），默认 GLM + 最邻近，匹配成功 185 对。'
    + '匹配前 married ASMD=0.719、re74=0.596、black=1.668；匹配后分别降至 0.027、0.075、0.852。'
    + 'black 与 hispan 仍不平衡时，应加 caliper、换匹配方法或重新设定 PS 模型。</p>'
    + '<p><b>边界</b>：PS 匹配只能均衡可观测协变量，不能处理未测混杂；'
    + '匹配后效应估计还要考虑配对结构与聚类稳健标准误；本页不做因果推断。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';
  function renderGrid() {
    const el = view.querySelector('#pe-grid');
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
    t.slice(1, 11).forEach((r) => {
      h += '<tr>' + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j > 1)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 10 行 × 前 7 列。</div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function notes() {
    const a = view.querySelector('#pe-match-note');
    const b = view.querySelector('#pe-method-note');
    const m = PENS.MATCHES.find((x) => x.id === S.params.match);
    const f = PENS.METHODS.find((x) => x.id === S.params.method);
    if (a) a.innerHTML = m ? '<b>' + TK.esc(m.name) + '</b>：' + TK.esc(m.note) : '';
    if (b) b.innerHTML = f ? '<b>' + TK.esc(f.name) + '</b>：' + TK.esc(f.note) : '';
  }

  function paint() {
    if (!S.res) return;
    try {
      ui.setPlot(PFIG.fig(S.res, S.style));
    } catch (err) {
      ui.setStatus('出图失败：' + err.message);
      return;
    }
    ui.setChips('<span class="chip">样本 <b>' + S.res.names.length + '</b></span>'
      + '<span class="chip">处理 <b>' + S.res.nT + '</b></span>'
      + '<span class="chip">对照 <b>' + S.res.nC + '</b></span>'
      + '<span class="chip ok">匹配 <b>' + S.res.pairs.length + '</b> 对</span>'
      + '<span class="chip">协变量 <b>' + S.res.labels.length + '</b></span>');
    ui.setStatus('模型 ' + S.params.method + '；匹配 ' + S.params.match
      + '。实心=匹配前、空心=匹配后；ASMD<0.1 通常认为平衡较好。');
  }

  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    const t0 = performance.now();
    try {
      S.res = PENS.compute(S.rows, S.params.method, S.params.match);
      paint();
      ui.setStatus(ui.view.querySelector('#tk-status').textContent
        + ' 用时 ' + Math.round(performance.now() - t0) + ' ms。');
    } catch (err) {
      console.error(err);
      S.res = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function setTable(rows, label) {
    if (!rows || rows.length < 5) throw new Error('至少要有表头和 4 行数据');
    S.rows = rows;
    const msg = view.querySelector('#pe-msg');
    if (msg) msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
      + Math.max.apply(null, rows.map((r) => (r || []).length)) + ' 列；'
      + '首列样本名，第二列处理 1/0，其余协变量。';
    const nameEl = view.querySelector('#pe-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/propensity/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（NSW：614 行，处理 185 / 对照 429）');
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
  view.querySelector('#pe-pick').addEventListener('click', () => view.querySelector('#pe-drop').click());
  view.querySelector('#pe-demo').addEventListener('click', loadDemo);
  view.querySelector('#pe-run').addEventListener('click', run);
  view.querySelector('#pe-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先出结果', true); return; }
    Tools.download('\ufeff' + PENS.toCsv(S.res), 'psm_balance_' + S.params.method + '_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#pe-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, PFIG.DEFAULT_STYLE);
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#pe-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.propensity', JSON.stringify({ style: S.style }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#pe-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#pe-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });
  ui.bind(S, (path) => {
    if (path === 'params.match' || path === 'params.method') { notes(); if (S.rows) run(); return; }
    if (S.res) paint();
  });
  ui.onExport(() => 'psm_' + S.params.method + '_' + S.params.match + '_' + Tools.stamp());

  (async function init() {
    notes();
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.propensity') || 'null');
      if (saved && saved.style) {
        S.style = Object.assign(S.style, saved.style);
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
