/* 时间序列曲线图（页面版）
 * 两张表：数据一（时刻 × 样本 宽表）+ 数据二（样本 → 分组，仅两组）
 * → 彩色均值曲线 + 黑色均值±s.e.m 带 + 末端时刻 P 值
 * 页签：参数选择 / 上传数据 / 图形设置 / 说明
 */
Pages.tool_tseries = function (view, it) {
  const S = {
    rows: [null, null], data: null,
    params: { test: 'wilcox_test', paired: 'true' },
    style: Object.assign({}, TSERIES.DEFAULT_STYLE, { colors: TSERIES.DEFAULT_STYLE.colors.slice() }),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '每个时刻的组均值连成曲线，黑色带是均值 ± s.e.m，末端时刻标 P 值',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({ key: 'params.test', label: '差异算法', type: 'select',
      options: TSERIES.TESTS.map((m) => ({ v: m.id, t: m.name })) }, S.params.test)
    + '<div class="tk-note" id="ts-test-note"></div>'
    + TK.field({ key: 'params.paired', label: '是否进行配对检验', type: 'select',
      options: [{ v: 'true', t: '是' }, { v: 'false', t: '否' }] }, S.params.paired)
    + '<div class="tk-hint">配对按样本在宽表里出现的<b>先后次序</b>逐一配（第 1 个对第 1 个），'
    + '要求两组样本数相同；不配对时按独立样本处理。P 值只算最后一个时刻（如 180 min）。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  const block = (n, title, hint) =>
    '<div class="tk-field" style="margin-top:' + (n === 1 ? '0' : '14px') + '"><label>'
    + title + '</label></div>'
    + '<div class="tk-row" style="gap:6px;margin:4px 0 6px">'
    + '<button class="btn sm primary" id="ts-pick' + n + '" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ts-demo' + n + '" style="flex:1">示例数据</button></div>'
    + '<input id="ts-name' + n + '" class="tk-input" readonly placeholder="' + title + '文件名">'
    + '<div class="tk-drop" id="ts-drop' + n + '" style="margin-top:6px">' + hint + '</div>'
    + '<details class="wsec" style="margin-top:6px"><summary>或直接粘贴表格</summary>'
    + '<div class="wsec-b"><textarea id="ts-paste' + n + '" class="tk-input tk-area" spellcheck="false"'
    + ' style="height:84px;font-family:Consolas,monospace;font-size:11px;white-space:pre"'
    + ' placeholder="从 Excel 复制后直接粘贴（Tab 分隔）"></textarea>'
    + '<div class="tk-row" style="margin-top:6px;justify-content:flex-end">'
    + '<button class="btn sm" id="ts-pasteok' + n + '">载入这段文本</button></div></div></details>'
    + '<div id="ts-grid' + n + '" style="margin-top:6px"></div>';

  ui.pane('上传数据',
    block(1, '数据一（时刻 × 样本）', '数据一拖进来：首行样本 ID、首列时刻点')
    + block(2, '数据二（样本分组）', '数据二拖进来：首列样本、次列组名')
    + '<div class="tk-hint" id="ts-msg" style="margin-top:10px">'
    + '两张表都要载入才出图。数据二可以不带表头，首行直接就是数据。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ts-run">上传并出图</button>'
    + '<button class="btn sm" id="ts-csv">导出逐时刻表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const colorFields = TSERIES.DEFAULT_STYLE.colors.map((c, i) =>
    TK.field({ key: 'style.colors.' + i, label: '组' + (i + 1) + ' 颜色', type: 'color' }, c)).join('');

  ui.pane('图形设置',
    sec('图表设置', colorFields
      + TK.field({ key: 'style.lineWidth', label: '曲线粗细', type: 'range', min: 0.6, max: 4, step: 0.1 }, S.style.lineWidth)
      + TK.field({ key: 'style.showBand', label: '显示均值±标准误色带', type: 'switch' }, S.style.showBand)
      + TK.field({ key: 'style.bandColor', label: '色带颜色', type: 'color' }, S.style.bandColor)
      + TK.field({ key: 'style.bandAlpha', label: '色带不透明度', type: 'range', min: 0.1, max: 1, step: 0.05 }, S.style.bandAlpha)
      + TK.field({ key: 'style.showP', label: '显示 P 值', type: 'switch' }, S.style.showP))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xTitle', label: 'X 轴标题', type: 'text' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text' }, S.style.yTitle)
      + TK.field({ key: 'style.xStep', label: 'X 刻度间隔', type: 'number', num: true, min: 0, step: 5,
        tip: '填 0 表示按数据跨度自动取 1/2/2.5/3/5×10^k 的整齐刻度。' }, S.style.xStep)
      + TK.field({ key: 'style.yStep', label: 'Y 刻度间隔', type: 'number', num: true, min: 0, step: 1,
        tip: '填 0 自动；数据跨度小的时候可以手动设成 2 或 2.5。' }, S.style.yStep)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.showGrid', label: '显示横向网格线', type: 'switch' }, S.style.showGrid))
    + sec('标签设置',
      TK.field({ key: 'style.labelSize', label: '轴标题字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.fontSize', label: '刻度字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.fontSize)
      + TK.field({ key: 'style.pSize', label: 'P 值字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.pSize))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.legendY', label: '图例垂直位置', type: 'range', min: 0, max: 1, step: 0.02 }, S.style.legendY))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '图宽', type: 'range', min: 420, max: 1200, step: 20 }, S.style.width)
      + TK.field({ key: 'style.height', label: '图高', type: 'range', min: 340, max: 900, step: 20 }, S.style.height)
      + TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ts-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="ts-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画什么</b>：横轴是时刻，纵轴是度量（如 Accumulation Score）。'
    + '每个时刻先算组内所有样本的均值，把均值连成彩色曲线；再用黑色填充带给出该时刻的'
    + '均值 ± s.e.m，带子越宽说明该时刻个体间差异越大。</p>'
    + '<p><b>数据格式</b>：数据一是宽表——首行样本 ID，首列时刻点，格子里是数值，'
    + '时刻可以是不等间隔的（0、0.5、1…180 都行）。数据二两列——样本名与组名，'
    + '样本名要和宽表首行对得上；对不上的行（比如表头）会被自动忽略。只允许两组。</p>'
    + '<p><b>P 值</b>：只取最后一个时刻（3 h = 180 min）两组的差异检验，'
    + '与平台口径一致，4 位小数显示（2.4414e-04 → 0.0002）。'
    + '配对=是时按样本出现顺序一一配对，用 Wilcoxon 符号秩（无结时枚举精确分布，'
    + '与 R wilcox.test(exact=TRUE)、SciPy method=\'exact\' 一致）；'
    + '配对=否时用 Mann-Whitney U。t_test 对应配对 t 与 Welch t。</p>'
    + '<p><b>示例数据</b>：14 只 PV 小鼠 + 14 只 CV 小鼠，0~180 min 每 0.5 min 一个时刻，'
    + '共 361 个时刻点。末端 Wilcoxon 符号秩 P = 2.44e-04（显示 0.0002），'
    + '与 Nature 原文 Fig 1d 的 P = 0.0002 一致。</p>'
    + '<p><b>边界</b>：P 值只检验末端一个时刻，不做多重比较校正；'
    + '曲线之间的分离程度本身没有统计量。若两组样本数不同且选了配对，会按较短的一组截断配对，'
    + '解释时要注意。数据点很密（361 个）时曲线会有锯齿，这是真实波动而不是画图噪声。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';
  function renderGrid(n) {
    const el = view.querySelector('#ts-grid' + n);
    if (!el) return;
    const t = S.rows[n - 1];
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:8px">数据' + n + ' 还没有载入。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, n === 1 ? 7 : 3);
    let h = '<div style="max-height:150px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr>' + (t[0] || []).slice(0, nCol).map((x) => cell(x, true)).join('')
      + (t[0] && t[0].length > nCol ? cell('…', true) : '') + '</tr></thead><tbody>';
    t.slice(1, 7).forEach((r) => {
      h += '<tr>' + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j >= 1 && n === 1)).join('')
        + (t[0] && t[0].length > nCol ? cell('…', false) : '') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 6 行。</div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function notes() {
    const m = TSERIES.TESTS.find((x) => x.id === S.params.test);
    const el = view.querySelector('#ts-test-note');
    if (el) {
      el.innerHTML = m ? '<b>' + TK.esc(m.name) + '</b>：' + TK.esc(m.note)
        + '；当前' + (S.params.paired === 'true' ? '<b>配对</b>（按样本出现顺序）。' : '<b>独立样本</b>。') : '';
    }
  }
  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(TSERIES.render(S.data, S.style));
    } catch (err) {
      ui.setStatus('出图失败：' + err.message);
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip">组 <b>' + d.groups.length + '</b></span>'
      + '<span class="chip">样本 <b>' + d.nSamples + '</b>（' + d.ns.join('/') + '）</span>'
      + '<span class="chip">时刻点 <b>' + d.nt + '</b></span>'
      + '<span class="chip ' + (d.p < 0.05 ? 'ok' : '') + '">P <b>' + TSERIES.fmtP(d.p) + '</b></span>');
    const errName = d.err === 'sd' ? 'SD' : (d.err === 'ci95' ? '95% CI' : 's.e.m.');
    ui.setStatus(d.groups[0] + '（n=' + d.ns[0] + '）vs ' + d.groups[1] + '（n=' + d.ns[1] + '）；'
      + d.nt + ' 个时刻点（' + d.times[0] + '~' + d.times[d.nt - 1] + ' min）；'
      + '黑色带为均值 ± ' + errName + '；'
      + (d.method === 'wilcox_test' ? 'Wilcoxon 秩和' : 't 检验')
      + (d.paired ? '（配对）' : '（独立）') + '：'
      + d.testTime + ' min 处 P = ' + (isFinite(d.p) ? d.p.toExponential(3) : 'NA')
      + '，显示为 ' + TSERIES.fmtP(d.p) + '。');
  }
  function run() {
    if (!S.rows[0] || !S.rows[1]) { Tools.toast('数据一和数据二都要载入', true); return; }
    try {
      S.data = TSERIES.compute(S.rows[0], S.rows[1], {
        test: S.params.test, paired: S.params.paired === 'true' || S.params.paired === true,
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
    if (!rows || rows.length < 2) throw new Error('数据' + n + ' 至少要有表头和一行数据');
    S.rows[n - 1] = rows;
    const nameEl = view.querySelector('#ts-name' + n);
    if (nameEl) nameEl.value = label;
    renderGrid(n);
    const msg = view.querySelector('#ts-msg');
    if (msg) {
      const a = S.rows[0] ? (S.rows[0].length - 1) + ' 个时刻 × '
        + Math.max(0, (S.rows[0][0] || []).length - 1) + ' 个样本' : '未载入';
      const b = S.rows[1] ? (S.rows[1].length) + ' 行分组' : '未载入';
      msg.innerHTML = '数据一：<b>' + TK.esc(a) + '</b>；数据二：<b>' + TK.esc(b) + '</b>。';
    }
  }
  async function loadDemo(n) {
    try {
      const txt = await (await fetch('/static/tools/tseries/demo' + n + '.csv', { cache: 'no-store' })).text();
      setTable(n, Tools.parseCsv(txt), '示例数据（' + (n === 1
        ? '361 时刻 × 28 样本' : 'PV / CV 各 14 只') + '）');
      if (n === 2) run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }
  async function ingest(n, file) {
    try {
      const rows = await XLSXRead(file);
      setTable(n, rows, file.name);
      if (n === 2) run();
    } catch (e) { console.error(e); Tools.toast('读取失败：' + e.message, true); }
  }

  [1, 2].forEach((n) => {
    view.querySelector('#ts-pick' + n).addEventListener('click', () => view.querySelector('#ts-drop' + n).click());
    view.querySelector('#ts-demo' + n).addEventListener('click', () => loadDemo(n));
    Tools.dropzone(view.querySelector('#ts-drop' + n), '.xlsx,.xls,.csv,.tsv,.txt', (f) => ingest(n, f));
    view.querySelector('#ts-pasteok' + n).addEventListener('click', () => {
      const ta = view.querySelector('#ts-paste' + n);
      const txt = (ta && ta.value || '').trim();
      if (!txt) { Tools.toast('粘贴框是空的', true); return; }
      try {
        setTable(n, Tools.parseCsv(txt), '粘贴内容');
        if (n === 2) run();
      } catch (e) { Tools.toast(e.message, true); }
    });
  });
  view.querySelector('#ts-run').addEventListener('click', run);
  view.querySelector('#ts-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download('\ufeff' + TSERIES.toCsv(S.data), 'time_series_' + S.params.test + '_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#ts-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, TSERIES.DEFAULT_STYLE, { colors: TSERIES.DEFAULT_STYLE.colors.slice() });
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ts-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.tseries', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  ui.bind(S, (path) => {
    if (path.indexOf('params.') === 0) { notes(); if (S.rows[0] && S.rows[1]) run(); return; }
    if (S.data) paint();
  });
  ui.onExport(() => 'time_series_' + S.params.test + '_' + Tools.stamp());

  (async function init() {
    notes(); renderGrid(1); renderGrid(2);
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.tseries') || 'null');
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
    await loadDemo(1);
    await loadDemo(2);
  })();
};
