/* 矩阵字母标识图（页面版）：分组 × 指标矩阵 + 多重比较紧凑字母
 * 页签：参数选择 / 上传数据 / 图形设置 / 说明
 */
Pages.tool_matrixletter = function (view, it) {
  const S = {
    rows: null, data: null,
    params: { method: 'Fishers_LSD' },
    style: Object.assign({}, ML.DEFAULT_STYLE, { colors: ML.DEFAULT_STYLE.colors.slice() }),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '首列分组、其余列为指标：组内多重比较 + 紧凑字母标记，箱线图与柱状图并排矩阵',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({ key: 'params.method', label: '多重比较算法', type: 'select',
      tip: '五种事后检验：Fisher LSD（默认，最宽松）、Tukey HSD、Duncan、Scheffe（最保守）、Games-Howel（不等方差）。',
      options: ML.METHODS.map((m) => ({ v: m.id, t: m.name })) }, S.params.method)
    + '<div class="tk-note" id="ml-method-note"></div>'
    + '<div class="tk-hint">同一分组内对各指标做多重比较。含相同字母的指标无显著差异，'
    + '字母不同表示显著差异；a 给均值最高的指标。每组至少要有 2 行有效数据。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="ml-name">文件名</label>'
    + '<input id="ml-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="ml-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ml-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-field"><label for="ml-recent">最近上传</label>'
    + '<select id="ml-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="ml-drop">把数据表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列分组（物质 ID），首行其余列为指标；缺失留空</span></div>'
    + '<div id="ml-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="ml-msg" style="margin-top:10px">'
    + '每组内的指标至少要有两个观测值；某行有缺失时该行整行跳过。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ml-run">上传并出图</button>'
    + '<button class="btn sm" id="ml-csv">导出字母表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const colorFields = ML.DEFAULT_STYLE.colors.map((c, i) =>
    TK.field({ key: 'style.colors.' + i, label: '指标' + (i + 1) + '颜色', type: 'color' }, c)).join('');

  ui.pane('图形设置',
    sec('图形颜色', colorFields)
    + sec('图表设置',
      TK.field({ key: 'style.boxW', label: '箱体宽度', type: 'range', min: 0.25, max: 0.9, step: 0.05 }, S.style.boxW)
      + TK.field({ key: 'style.barW', label: '柱宽', type: 'range', min: 0.25, max: 0.9, step: 0.05 }, S.style.barW))
    + sec('字母设置',
      TK.field({ key: 'style.letterSize', label: '字母字号', type: 'range', min: 6, max: 15, step: 0.5 }, S.style.letterSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('坐标轴设置',
      TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 5, max: 12, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor))
    + sec('图例设置',
      '<div class="tk-hint">每个小面板颜色对应一个指标；颜色在「图形颜色」中设置。</div>')
    + sec('图形大小',
      TK.field({ key: 'style.panelW', label: '面板宽', type: 'range', min: 170, max: 380, step: 10 }, S.style.panelW)
      + TK.field({ key: 'style.panelH', label: '面板高', type: 'range', min: 170, max: 360, step: 10 }, S.style.panelH)
      + TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ml-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="ml-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>矩阵怎么读</b>：每个分组占一行，前半部分是箱线图、后半部分是柱状图；'
    + '每幅小图的横轴是该组的各个指标，顶部字母是多重比较的紧凑标记。'
    + '含相同字母的两个指标无显著差异；字母完全不同则显著；如 a 与 ab 共享 a，也不显著。</p>'
    + '<p><b>五种算法</b>：Fisher LSD 最宽松（默认，适合方差齐性）；Tukey HSD 控制整体错误率；'
    + 'Duncan 按跨度调整 α；Scheffe 最保守、适合任意对比；Games-Howel 用于方差不齐或样本量不等。</p>'
    + '<p><b>字母生成</b>：先做组内单因素分析，把「无显著差异」的指标对连成图，'
    + '再用最大团覆盖分配字母；均值最高的团记 a，依次 b、c……'
    + '一个指标可同时属于多个团，因此会得到 ab、abc 这样的标记。</p>'
    + '<p><b>示例</b>：Tg-B1 组默认 Fisher LSD 的字母为 '
    + 'Beclin-1=b、mTOR=b、p-mTOR=ab、ULK1=ab、p-ULK1=a，与卡片截图一致；'
    + '其余三组的 5 个指标彼此无显著差异，全部标 a。</p>'
    + '<p><b>实现说明</b>：Tukey / Duncan / Games-Howel 用嵌入的学生化极差临界值表按自由度插值，'
    + 'Duncan 的 span 调整用正态分位近似；Scheffe 用不完全 beta 二分求 F 临界值。'
    + '与 R `agricolae` 的精确 p 可能有细小差异，正式报告请用 R 复核。</p>'
    + '<p><b>边界</b>：字母标记只回答「哪几组之间无显著差异」，不给出效应量；'
    + '样本量很小时检验效能低，容易全部标成同一个字母。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';
  function renderGrid() {
    const el = view.querySelector('#ml-grid');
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
    const el = view.querySelector('#ml-method-note');
    if (!el) return;
    const m = ML.METHODS.find((x) => x.id === S.params.method);
    el.innerHTML = m ? '<b>' + TK.esc(m.name) + '</b>：' + TK.esc(m.note) : '';
  }
  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(ML.render(S.data, S.style));
    } catch (err) {
      ui.setStatus('出图失败：' + err.message);
      return;
    }
    ui.setChips('<span class="chip">分组 <b>' + S.data.groups.length + '</b></span>'
      + '<span class="chip">指标 <b>' + S.data.vars.length + '</b></span>'
      + '<span class="chip">小图 <b>' + S.data.panels.length * 2 + '</b></span>'
      + '<span class="chip ok">算法 <b>' + TK.esc(S.params.method) + '</b></span>');
    ui.setStatus('同组内含相同字母的指标无显著差异，字母不同则显著；'
      + 'a 给均值最高的指标。悬停箱体/柱可看 n、均值与标准差。');
  }
  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.data = ML.compute(S.rows, S.params.method);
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
    if (!rows || rows.length < 4) throw new Error('至少表头和 3 行数据');
    S.rows = rows;
    const msg = view.querySelector('#ml-msg');
    if (msg) msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
      + Math.max.apply(null, rows.map((r) => (r || []).length)) + ' 列；'
      + '首列分组，其余列为指标。';
    const nameEl = view.querySelector('#ml-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }
  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/matrixletter/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（4 组 × 5 指标 × 5 重复）');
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

  view.querySelector('#ml-pick').addEventListener('click', () => view.querySelector('#ml-drop').click());
  view.querySelector('#ml-demo').addEventListener('click', loadDemo);
  view.querySelector('#ml-run').addEventListener('click', run);
  view.querySelector('#ml-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download('\ufeff' + ML.toCsv(S.data), 'matrix_letters_' + S.params.method + '_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#ml-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, ML.DEFAULT_STYLE, { colors: ML.DEFAULT_STYLE.colors.slice() });
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ml-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.matrixletter', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#ml-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#ml-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });
  ui.bind(S, (path) => {
    if (path === 'params.method') { notes(); if (S.rows) run(); return; }
    if (S.data) paint();
  });
  ui.onExport(() => 'matrix_letters_' + S.params.method + '_' + Tools.stamp());

  (async function init() {
    notes(); renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.matrixletter') || 'null');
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
