/* 普式分析（Procrustes analysis）——页面版
 * 三张表：数据一、数据二（物质 × 样本，列名一致）+ 数据三（样本 → 分组）
 * → 两份数据各自降维后叠合，连线为配对残差，M2 与置换 P 标在顶部
 * 页签：参数选择 / 上传数据 / 图形设置 / 说明
 */
Pages.tool_procrustes = function (view, it) {
  const S = {
    rows: [null, null, null], data: null,
    params: { dim: 'pcoa', nperm: 9999 },
    style: Object.assign({}, PROC.DEFAULT_STYLE),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '两组多元数据各自降维后做最大叠合：连线越短、M2 越小，两份数据越一致',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({ key: 'params.dim', label: '降维方式', type: 'select',
      options: PROC.DIMS.map((m) => ({ v: m.id, t: m.name })) }, S.params.dim)
    + '<div class="tk-note" id="pc-dim-note"></div>'
    + TK.field({ key: 'params.nperm', label: '置换次数', type: 'select',
      options: [{ v: 9999, t: '9999（默认，P 更稳）' },
        { v: 999, t: '999（平台默认）' },
        { v: 99, t: '99（快，精度只到 0.01）' }] }, S.params.nperm)
    + '<div class="tk-hint">数据一对应图里的 <b>type1（圆点）</b>，数据二对应 <b>type2（三角）</b>；'
    + '两份表的<b>列名（样本）必须一致</b>，只对三张表都能对上的样本做分析。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  const block = (n, title, hint) =>
    '<div class="tk-field" style="margin-top:' + (n === 1 ? '0' : '14px') + '"><label>'
    + title + '</label></div>'
    + '<div class="tk-row" style="gap:6px;margin:4px 0 6px">'
    + '<button class="btn sm primary" id="pc-pick' + n + '" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="pc-demo' + n + '" style="flex:1">示例数据</button></div>'
    + '<input id="pc-name' + n + '" class="tk-input" readonly placeholder="' + title + '文件名">'
    + '<div class="tk-drop" id="pc-drop' + n + '" style="margin-top:6px">' + hint + '</div>'
    + '<details class="wsec" style="margin-top:6px"><summary>或直接粘贴表格</summary>'
    + '<div class="wsec-b"><textarea id="pc-paste' + n + '" class="tk-input tk-area" spellcheck="false"'
    + ' style="height:78px;font-family:Consolas,monospace;font-size:11px;white-space:pre"'
    + ' placeholder="从 Excel 复制后直接粘贴（Tab 分隔）"></textarea>'
    + '<div class="tk-row" style="margin-top:6px;justify-content:flex-end">'
    + '<button class="btn sm" id="pc-pasteok' + n + '">载入这段文本</button></div></div></details>'
    + '<div id="pc-grid' + n + '" style="margin-top:6px"></div>';

  ui.pane('上传数据',
    block(1, '数据一（物质 × 样本，记为 type1）', '首列物质 ID、首行样本 ID')
    + block(2, '数据二（物质 × 样本，记为 type2）', '首列物质 ID、首行样本 ID；列名要与数据一一致')
    + block(3, '数据三（样本分组）', '首列样本、次列组名；可以不带表头')
    + '<div class="tk-hint" id="pc-msg" style="margin-top:10px">'
    + '三张表都载入后才出图。列名对不上的样本会被忽略。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="pc-run">上传并出图</button>'
    + '<button class="btn sm" id="pc-csv">导出坐标表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图形颜色',
      TK.field({ key: 'style.colA', label: '组 1 颜色', type: 'color' }, S.style.colA)
      + TK.field({ key: 'style.colB', label: '组 2 颜色', type: 'color' }, S.style.colB)
      + TK.field({ key: 'style.col3', label: '组 3 颜色', type: 'color' }, S.style.col3)
      + TK.field({ key: 'style.lineColor', label: '连线颜色', type: 'color' }, S.style.lineColor))
    + sec('点与连线',
      TK.field({ key: 'style.pointSize', label: '圆点大小', type: 'range', min: 1.5, max: 7, step: 0.1 }, S.style.pointSize)
      + TK.field({ key: 'style.triSize', label: '三角大小', type: 'range', min: 1.8, max: 8, step: 0.1 }, S.style.triSize)
      + TK.field({ key: 'style.lineWidth', label: '连线粗细', type: 'range', min: 0.3, max: 2.5, step: 0.05 }, S.style.lineWidth)
      + TK.field({ key: 'style.showLabels', label: '显示样本标签', type: 'switch' }, S.style.showLabels)
      + TK.field({ key: 'style.labelSize', label: '样本标签字号', type: 'range', min: 4, max: 12, step: 0.2 }, S.style.labelSize))
    + sec('坐标轴设置',
      TK.field({ key: 'style.showFrame', label: '显示四边框', type: 'switch' }, S.style.showFrame)
      + TK.field({ key: 'style.showCross', label: '显示 0 处虚线', type: 'switch' }, S.style.showCross)
      + TK.field({ key: 'style.showRotAxes', label: '显示旋转后的坐标轴', type: 'switch' }, S.style.showRotAxes)
      + TK.field({ key: 'style.xTitle', label: 'X 轴标题（留空自动）', type: 'text' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题（留空自动）', type: 'text' }, S.style.yTitle)
      + TK.field({ key: 'style.titleSize', label: '轴标题字号', type: 'range', min: 6, max: 16, step: 0.2 }, S.style.titleSize)
      + TK.field({ key: 'style.fontSize', label: '刻度字号', type: 'range', min: 4, max: 12, step: 0.2 }, S.style.fontSize))
    + sec('统计量与图例',
      TK.field({ key: 'style.showStat', label: '显示 M2 / P-value', type: 'switch' }, S.style.showStat)
      + TK.field({ key: 'style.statSize', label: '统计量字号', type: 'range', min: 6, max: 16, step: 0.2 }, S.style.statSize)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 4, max: 12, step: 0.2 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '图宽', type: 'range', min: 560, max: 1400, step: 20 }, S.style.width)
      + TK.field({ key: 'style.height', label: '图高', type: 'range', min: 320, max: 1000, step: 20 }, S.style.height)
      + TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="pc-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="pc-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画什么</b>：把两份多元数据各自降到二维，再用平移、缩放、旋转把数据二的构型'
    + '叠到数据一上，使对应样本的距离平方和最小。图上每个样本有两个点——圆点来自数据一（type1），'
    + '三角来自数据二（type2），黑线就是这一对样本的残差，线越短两份数据在该样本上越一致。</p>'
    + '<p><b>M2 与 P</b>：r 是叠合后两组坐标的相关系数（Procrustes 相关系数），'
    + '<b>M2 = 1 − r²</b>，取值越接近 0 表示两份数据越一致；P 来自置换检验——把数据二的样本顺序随机打乱'
    + '若干次，看有多少次能得到比实际更小的 M2，P 越小说明这种一致性不像是偶然撞上的。'
    + '本工具默认 9999 次（P 的抽样误差约 0.002），平台截图用的是 999 次、写成 0.0530，'
    + '两者差的是抽样波动而不是算法。</p>'
    + '<p><b>降维方式</b>：PCoA 用 Bray-Curtis（原始计数）距离做主坐标分析，轴后面的百分比是'
    + '该轴特征值占总特征值的比例；PCA 直接对中心化后的丰度矩阵做特征分解，百分比是方差占比；'
    + 'NMDS 只保留距离的秩次、迭代拟合，没有“解释度”这一说，轴标题也就不带百分比。</p>'
    + '<p><b>数据要求</b>：两张表的列名（样本）必须一致，行是物质、不要有重复物质名；'
    + '同一行任一单元格为空时，该物质整行会被剔除。分组表决定点的颜色，只影响配色不影响统计量。</p>'
    + '<p><b>示例数据</b>：50 个物质 × 12 个样本（A1-A6 为 A 组、B1-B6 为 B 组），'
    + '数据一是宏基因组、数据二是蛋白组。Bray-Curtis + PCoA 下 M2 = 0.6873、r = 0.5592、'
    + '置换 9999 次得 P ≈ 0.045，PCo1 解释 24.53%、PCo2 解释 20.45%。</p>'
    + '<p><b>边界</b>：12 个样本、2 个轴，置换检验的分辨率有限（999 次时 P 最小只能到 0.001）；'
    + 'M2 对降维方式和距离敏感，换一种距离 M2 会明显变化，因此不同软件之间的 M2 不能直接横比，'
    + '要连同距离与轴数一起报。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function renderGrid(n) {
    const el = view.querySelector('#pc-grid' + n);
    if (!el) return;
    const t = S.rows[n - 1];
    if (!t || !t.length) { el.innerHTML = ''; return; }
    const maxR = Math.min(t.length, 4), maxC = Math.min((t[0] || []).length, 6);
    let html = '<div style="overflow:auto;max-height:132px;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px">';
    for (let i = 0; i < maxR; i++) {
      html += '<tr>';
      for (let j = 0; j < maxC; j++) {
        const v = t[i] && t[i][j] != null ? t[i][j] : '';
        html += cell(v, i === 0, i > 0 && j > 0 && isFinite(Number(v)));
      }
      if ((t[i] || []).length > maxC) html += '<td style="padding:2px 6px;color:#8a93a5">…</td>';
      html += '</tr>';
    }
    html += '</table></div>';
    if (t.length > maxR) {
      html += '<div style="font-size:11px;color:#8a93a5;margin-top:4px">共 ' + t.length + ' 行，只显示前 '
        + maxR + ' 行</div>';
    }
    el.innerHTML = html;
  }

  function notes() {
    const m = PROC.DIMS.find((x) => x.id === S.params.dim);
    const el = view.querySelector('#pc-dim-note');
    if (el) el.innerHTML = m ? '<b>' + TK.esc(m.name) + '</b>：' + TK.esc(m.note) : '';
  }

  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(PROC.render(S.data, S.style));
    } catch (err) {
      ui.setStatus('出图失败：' + err.message);
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip">样本 <b>' + d.nSample + '</b></span>'
      + '<span class="chip">物质 <b>' + d.nFeat + '</b></span>'
      + '<span class="chip">M2 <b>' + d.m2.toFixed(4) + '</b></span>'
      + '<span class="chip ' + (d.p < 0.05 ? 'ok' : '') + '">P <b>' + d.p.toFixed(4) + '</b></span>');
    const dimName = { pcoa: 'PCoA（Bray-Curtis）', pca: 'PCA', nmds: 'NMDS' }[d.dim];
    ui.setStatus(d.nSample + ' 个样本 × ' + d.nFeat + ' 个物质，' + dimName + '：M2 = '
      + d.m2.toFixed(4) + '（r = ' + d.r.toFixed(4) + '），置换 ' + d.nperm + ' 次得 P = '
      + d.p.toFixed(4) + (isFinite(d.pct1[0])
        ? '；' + (d.dim === 'pca' ? 'PC1 ' : 'PCo1 ') + d.pct1[0].toFixed(2) + '%、'
          + (d.dim === 'pca' ? 'PC2 ' : 'PCo2 ') + d.pct1[1].toFixed(2) + '%' : '')
      + '。');
  }

  function run() {
    if (!S.rows[0] || !S.rows[1] || !S.rows[2]) {
      Tools.toast('数据一、数据二、数据三都要载入', true);
      return;
    }
    try {
      S.data = PROC.compute(S.rows[0], S.rows[1], S.rows[2],
        { dim: S.params.dim, nperm: Number(S.params.nperm) });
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
    const nameEl = view.querySelector('#pc-name' + n);
    if (nameEl) nameEl.value = label;
    renderGrid(n);
    const msg = view.querySelector('#pc-msg');
    if (msg) {
      const shape = (r) => (r ? (r.length - 1) + ' 个物质 × '
        + Math.max(0, ((r[0] || []).length - 1)) + ' 个样本' : '未载入');
      msg.innerHTML = '数据一：<b>' + TK.esc(shape(S.rows[0])) + '</b>；数据二：<b>'
        + TK.esc(shape(S.rows[1])) + '</b>；数据三：<b>'
        + TK.esc(S.rows[2] ? (S.rows[2].length - 1) + ' 行分组' : '未载入') + '</b>。';
    }
  }

  async function loadDemo(n) {
    try {
      const txt = await (await fetch('/static/tools/procrustes/demo' + n + '.csv',
        { cache: 'no-store' })).text();
      const tips = { 1: '示例数据一（宏基因组，50 × 12）', 2: '示例数据二（蛋白组，50 × 12）',
        3: '示例分组（A1-A6 → A，B1-B6 → B）' };
      setTable(n, Tools.parseCsv(txt), tips[n]);
      if (n === 3) run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  async function ingest(n, file) {
    try {
      const rows = await XLSXRead(file);
      setTable(n, rows, file.name);
      if (n === 3) run();
    } catch (e) { console.error(e); Tools.toast('读取失败：' + e.message, true); }
  }

  [1, 2, 3].forEach((n) => {
    view.querySelector('#pc-pick' + n).addEventListener('click',
      () => view.querySelector('#pc-drop' + n).click());
    view.querySelector('#pc-demo' + n).addEventListener('click', () => loadDemo(n));
    Tools.dropzone(view.querySelector('#pc-drop' + n), '.xlsx,.xls,.csv,.tsv,.txt', (f) => ingest(n, f));
    view.querySelector('#pc-pasteok' + n).addEventListener('click', () => {
      const ta = view.querySelector('#pc-paste' + n);
      const txt = (ta && ta.value || '').trim();
      if (!txt) { Tools.toast('粘贴框是空的', true); return; }
      try {
        setTable(n, Tools.parseCsv(txt), '粘贴内容');
        if (n === 3) run();
      } catch (e) { Tools.toast(e.message, true); }
    });
  });

  view.querySelector('#pc-run').addEventListener('click', run);
  view.querySelector('#pc-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download('\ufeff' + PROC.toCsv(S.data),
      'procrustes_' + S.params.dim + '_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#pc-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, PROC.DEFAULT_STYLE);
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#pc-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.procrustes', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  ui.bind(S, (path) => {
    if (path.indexOf('params.') === 0) { notes(); if (S.rows[0] && S.rows[1] && S.rows[2]) run(); return; }
    if (S.data) paint();
  });
  ui.onExport(() => 'procrustes_' + S.params.dim + '_' + Tools.stamp());

  (async function init() {
    notes(); renderGrid(1); renderGrid(2); renderGrid(3);
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.procrustes') || 'null');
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
    await loadDemo(3);
  })();
};
