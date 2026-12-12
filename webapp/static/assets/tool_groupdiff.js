/* 分组差异图（页面版）
 * 两张表：数据一（物质 × 样本丰度矩阵）+ 数据二（样本 → 分组，仅两组）
 * → 左：两组均值柱；中：均值差 + 95%CI；右：P 值
 * 页签：参数选择 / 上传数据 / 图形设置 / 说明
 */
Pages.tool_groupdiff = function (view, it) {
  const S = {
    rows: [null, null], data: null,
    params: { test: 't_test', pCut: 1 },
    style: Object.assign({}, GDIFF.DEFAULT_STYLE),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '同一行序三段式：左侧两组均值、中间均值差与 95% 置信区间、右侧 P 值列',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({ key: 'params.test', label: '差异算法', type: 'select',
      options: GDIFF.TESTS.map((m) => ({ v: m.id, t: m.name })) }, S.params.test)
    + '<div class="tk-note" id="gd-test-note"></div>'
    + TK.field({ key: 'params.pCut', label: 'p值', type: 'number', num: true,
      min: 0, max: 1, step: 0.01,
      tip: '取值范围 [0,1]，默认 1 即展示全部物质；填 0.05 只看显著条目。',
    }, S.params.pCut)
    + '<div class="tk-hint">分组表里<b>先出现的组是组 1、后出现的是组 2</b>；'
    + '均值差 = 组 1 均值 − 组 2 均值，点落在右侧代表组 1 更高、落在左侧代表组 2 更高。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  const block = (n, title, hint) =>
    '<div class="tk-field" style="margin-top:' + (n === 1 ? '0' : '14px') + '"><label>'
    + title + '</label></div>'
    + '<div class="tk-row" style="gap:6px;margin:4px 0 6px">'
    + '<button class="btn sm primary" id="gd-pick' + n + '" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="gd-demo' + n + '" style="flex:1">示例数据</button></div>'
    + '<input id="gd-name' + n + '" class="tk-input" readonly placeholder="' + title + '文件名">'
    + '<div class="tk-drop" id="gd-drop' + n + '" style="margin-top:6px">' + hint + '</div>'
    + '<details class="wsec" style="margin-top:6px"><summary>或直接粘贴表格</summary>'
    + '<div class="wsec-b"><textarea id="gd-paste' + n + '" class="tk-input tk-area" spellcheck="false"'
    + ' style="height:84px;font-family:Consolas,monospace;font-size:11px;white-space:pre"'
    + ' placeholder="从 Excel 复制后直接粘贴（Tab 分隔）"></textarea>'
    + '<div class="tk-row" style="margin-top:6px;justify-content:flex-end">'
    + '<button class="btn sm" id="gd-pasteok' + n + '">载入这段文本</button></div></div></details>'
    + '<div id="gd-grid' + n + '" style="margin-top:6px"></div>';

  ui.pane('上传数据',
    block(1, '数据一（物质 × 样本丰度）', '数据一拖进来：首列物质 ID、首行样本 ID')
    + block(2, '数据二（样本分组）', '数据二拖进来：首列样本、次列组名')
    + '<div class="tk-hint" id="gd-msg" style="margin-top:10px">'
    + '两张表都要载入才出图。数据二可以不带表头，首行直接就是数据。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="gd-run">上传并出图</button>'
    + '<button class="btn sm" id="gd-csv">导出差异表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图形颜色',
      TK.field({ key: 'style.colG1', label: '组 1 颜色', type: 'color' }, S.style.colG1)
      + TK.field({ key: 'style.colG2', label: '组 2 颜色', type: 'color' }, S.style.colG2)
      + TK.field({ key: 'style.showBand', label: '显示斑马底色', type: 'switch' }, S.style.showBand)
      + TK.field({ key: 'style.band', label: '斑马底色', type: 'color' }, S.style.band))
    + sec('柱条设置',
      TK.field({ key: 'style.barHeight', label: '柱条粗细', type: 'range', min: 0.15, max: 0.45, step: 0.01 }, S.style.barHeight)
      + TK.field({ key: 'style.barGap', label: '两组柱间距', type: 'range', min: 0, max: 0.12, step: 0.005 }, S.style.barGap))
    + sec('点与误差棒',
      TK.field({ key: 'style.dotSize', label: '点大小', type: 'range', min: 1, max: 5, step: 0.1 }, S.style.dotSize)
      + TK.field({ key: 'style.ciWidth', label: '误差棒粗细', type: 'range', min: 0.3, max: 2, step: 0.05 }, S.style.ciWidth)
      + TK.field({ key: 'style.capH', label: '误差棒端帽高度', type: 'range', min: 0.05, max: 0.35, step: 0.01 }, S.style.capH))
    + sec('标题设置',
      TK.field({ key: 'style.showTitle2', label: '显示右图标题', type: 'switch' }, S.style.showTitle2)
      + TK.field({ key: 'style.title2', label: '右图标题', type: 'text' }, S.style.title2)
      + TK.field({ key: 'style.title2Size', label: '右图标题字号', type: 'range', min: 5, max: 16, step: 0.5 }, S.style.title2Size))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xTitle1', label: '左图 X 轴标题', type: 'text' }, S.style.xTitle1)
      + TK.field({ key: 'style.xTitle2', label: '右图 X 轴标题', type: 'text' }, S.style.xTitle2)
      + TK.field({ key: 'style.xTitleSize', label: '轴标题字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.xTitleSize)
      + TK.field({ key: 'style.fontSize', label: '刻度/标签字号', type: 'range', min: 3, max: 12, step: 0.5 }, S.style.fontSize)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.axisWidth', label: '轴线粗细', type: 'range', min: 0.3, max: 2, step: 0.1 }, S.style.axisWidth))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 4, max: 12, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.legendY', label: '图例垂直位置', type: 'range', min: 0, max: 1, step: 0.02 }, S.style.legendY))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '图宽', type: 'range', min: 560, max: 1400, step: 20 }, S.style.width)
      + TK.field({ key: 'style.height', label: '图高', type: 'range', min: 320, max: 1000, step: 20 }, S.style.height)
      + TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="gd-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="gd-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>怎么读</b>：每一行是一个物质，三块内容行行对齐。左边的两根柱子分别是两组的均值，'
    + '哪根长就是哪组该物质占比高。中间的点和误差棒是两组均值差与 95% 置信区间，'
    + '虚线是 0（两组一样高），点落在虚线右侧说明组 1 更高、落在左侧说明组 2 更高，'
    + '点离虚线越远差别越大、误差棒不跨过虚线才算真的分得开。最右边的数字是这一行的 P 值。</p>'
    + '<p><b>点的颜色</b>：跟着“谁更高”走——落在右侧时是组 1 的颜色，落在左侧时是组 2 的颜色，'
    + '两点重合在虚线上时按组 1 处理。</p>'
    + '<p><b>差异算法</b>：t_test 为 Welch t 检验（方差不齐校正），与 R <code>t.test()</code> 默认一致；'
    + 'wilcox_test 为 Mann-Whitney U 秩和检验（样本少时用精确置换分布，与 R wilcox.test 一致）。'
    + '置信区间一律用 Welch 标准误与 Welch 自由度计算，'
    + '所以换成秩和检验后 P 值会变、区间不会变宽变窄——这是本工具的简化，'
    + '严格对应秩和检验的中位数差区间需要额外做 Hodges-Lehmann 估计。</p>'
    + '<p><b>样本要求</b>：分组表里只允许两组，每组至少 2 个重复；'
    + '丰度矩阵的列名要与分组表的样本名完全一致，对不上的列会被忽略。</p>'
    + '<p><b>示例数据</b>：20 个 OTU × 8 个样本（B 组 B1-B4、A 组 A1-A4）。'
    + 'Welch t 检验下 P&lt;0.05 的有 15 个，P 值范围 5.85e-7 ~ 8.86e-1；'
    + '均值差（B−A）在 −3.48 ~ 1.32 之间，最大单条差异是 OTU4（B 13.45 vs A 16.93）。</p>'
    + '<p><b>边界</b>：每组只有 4 例，正态性假设很勉强，P 值只能当参考；'
    + '换成秩和检验时，4 vs 4 的精确双侧下界就是 2/70 = 0.0286，所有完全分开的物质 P 值会并到同一个数上。'
    + '图中未做多重比较校正，20 个物质同时检验时假阳性期望约 1 个，'
    + '要下结论建议先按 BH 校正再筛。P 值列固定 3 位有效数字（如 3.44e-2）。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';
  function renderGrid(n) {
    const el = view.querySelector('#gd-grid' + n);
    if (!el) return;
    const t = S.rows[n - 1];
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:8px">数据' + n + ' 还没有载入。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, n === 1 ? 8 : 3);
    let h = '<div style="max-height:150px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr>' + (t[0] || []).slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 7).forEach((r) => {
      h += '<tr>' + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j >= 1 && n === 1)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function notes() {
    const m = GDIFF.TESTS.find((x) => x.id === S.params.test);
    const el = view.querySelector('#gd-test-note');
    if (el) el.innerHTML = m ? '<b>' + TK.esc(m.name) + '</b>：' + TK.esc(m.note) : '';
  }
  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(GDIFF.render(S.data, S.style));
    } catch (err) {
      ui.setStatus('出图失败：' + err.message);
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip">组数 <b>2</b></span>'
      + '<span class="chip">展示物质 <b>' + d.n + '</b>/' + d.nAll + '</span>'
      + '<span class="chip ' + (d.nSig ? 'ok' : '') + '">P&lt;0.05 <b>' + d.nSig + '</b></span>'
      + '<span class="chip">最小 P <b>' + GDIFF.fmtP(d.pMin) + '</b></span>');
    ui.setStatus(d.g1 + '（' + d.s1.join('、') + '，n=' + d.s1.length + '）vs '
      + d.g2 + '（' + d.s2.join('、') + '，n=' + d.s2.length + '）；'
      + (d.method === 'wilcox_test' ? 'Mann-Whitney U' : 'Welch t')
      + '：共 ' + d.nAll + ' 个物质，按 P ≤ ' + d.pCut + ' 展示 ' + d.n + ' 个，其中 '
      + d.nSig + ' 个 P<0.05（' + (d.nSig / d.nAll * 100).toFixed(1) + '%）。');
  }
  function run() {
    if (!S.rows[0] || !S.rows[1]) { Tools.toast('数据一和数据二都要载入', true); return; }
    try {
      S.data = GDIFF.compute(S.rows[0], S.rows[1], { test: S.params.test, pCut: S.params.pCut });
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
    const nameEl = view.querySelector('#gd-name' + n);
    if (nameEl) nameEl.value = label;
    renderGrid(n);
    const msg = view.querySelector('#gd-msg');
    if (msg) {
      const a = S.rows[0] ? (S.rows[0].length - 1) + ' 个物质 × '
        + Math.max(0, (S.rows[0][0] || []).length - 1) + ' 个样本' : '未载入';
      const b = S.rows[1] ? (S.rows[1].length) + ' 行分组' : '未载入';
      msg.innerHTML = '数据一：<b>' + TK.esc(a) + '</b>；数据二：<b>' + TK.esc(b) + '</b>。';
    }
  }
  async function loadDemo(n) {
    try {
      const txt = await (await fetch('/static/tools/groupdiff/demo' + n + '.csv', { cache: 'no-store' })).text();
      setTable(n, Tools.parseCsv(txt), '示例数据（' + (n === 1
        ? '20 个 OTU × 8 个样本' : 'B1-B4 → B，A1-A4 → A') + '）');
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
    view.querySelector('#gd-pick' + n).addEventListener('click', () => view.querySelector('#gd-drop' + n).click());
    view.querySelector('#gd-demo' + n).addEventListener('click', () => loadDemo(n));
    Tools.dropzone(view.querySelector('#gd-drop' + n), '.xlsx,.xls,.csv,.tsv,.txt', (f) => ingest(n, f));
    view.querySelector('#gd-pasteok' + n).addEventListener('click', () => {
      const ta = view.querySelector('#gd-paste' + n);
      const txt = (ta && ta.value || '').trim();
      if (!txt) { Tools.toast('粘贴框是空的', true); return; }
      try {
        setTable(n, Tools.parseCsv(txt), '粘贴内容');
        if (n === 2) run();
      } catch (e) { Tools.toast(e.message, true); }
    });
  });
  view.querySelector('#gd-run').addEventListener('click', run);
  view.querySelector('#gd-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download('\ufeff' + GDIFF.toCsv(S.data), 'group_diff_' + S.params.test + '_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gd-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, GDIFF.DEFAULT_STYLE);
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#gd-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.groupdiff', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  ui.bind(S, (path) => {
    if (path.indexOf('params.') === 0) { notes(); if (S.rows[0] && S.rows[1]) run(); return; }
    if (S.data) paint();
  });
  ui.onExport(() => 'group_diff_' + S.params.test + '_' + Tools.stamp());

  (async function init() {
    notes(); renderGrid(1); renderGrid(2);
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.groupdiff') || 'null');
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
    await loadDemo(1);
    await loadDemo(2);
  })();
};
