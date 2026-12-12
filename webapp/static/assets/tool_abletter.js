/* abcd 字母标识差异箱线图（页面版）：宽数据 + 多组比较 + 紧凑字母箱线图
 * 页签：参数选择 / 上传数据 / 图形设置 / 说明
 */
Pages.tool_abletter = function (view, it) {
  const S = {
    rows: null, data: null,
    params: { combo: 'ANOVA+Fishers_LSD', correction: 'none' },
    style: Object.assign({}, ABL.DEFAULT_STYLE, { colors: ABL.DEFAULT_STYLE.colors.slice() }),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '首行分组、其后每行一个物质：三组以上比较 + 字母标识箱线图（含抖动散点）',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({ key: 'params.combo', label: '算法', type: 'select',
      tip: 'ANOVA 配四种事后检验；Welch ANOVA + Games-Howel 用于方差不齐；Kruskal-Wallis + Dunn 为非参数方案。',
      options: ABL.COMBOS.map((m) => ({ v: m.id, t: m.name })) }, S.params.combo)
    + '<div class="tk-note" id="ab-combo-note"></div>'
    + TK.field({ key: 'params.correction', label: 'P值校正算法', type: 'select',
      tip: 'holm / bonferroni / hochberg 控制族系错误率；BH / BY 控制 FDR；none 不校正。',
      options: ABL.CORRECTIONS.map((m) => ({ v: m.id, t: m.name })) }, S.params.correction)
    + '<div class="tk-hint">默认 ANOVA+Fishers LSD、不校正。含相同字母的组无显著差异；'
    + '字母不同才显著。第二行不能为空，至少需要三个分组。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="ab-name">文件名</label>'
    + '<input id="ab-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="ab-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ab-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-field"><label for="ab-recent">最近上传</label>'
    + '<select id="ab-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="ab-drop">把宽表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首行是分组名，后面每行一个物质；缺失留空</span></div>'
    + '<div id="ab-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="ab-msg" style="margin-top:10px">'
    + '每列为一个分组，每行为一个物质的观测值；缺失值直接跳过，不参与该组统计。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ab-run">上传并出图</button>'
    + '<button class="btn sm" id="ab-csv">导出字母表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const colorFields = ABL.DEFAULT_STYLE.colors.map((c, i) =>
    TK.field({ key: 'style.colors.' + i, label: '分组' + (i + 1) + '颜色', type: 'color' }, c)).join('');

  ui.pane('图形设置',
    sec('图形颜色', colorFields)
    + sec('图表设置',
      TK.field({ key: 'style.boxW', label: '箱体宽度', type: 'range', min: 0.25, max: 0.85, step: 0.05 }, S.style.boxW)
      + TK.field({ key: 'style.pointSize', label: '散点大小', type: 'range', min: 0.8, max: 4, step: 0.2 }, S.style.pointSize)
      + TK.field({ key: 'style.jitter', label: '散点抖动', type: 'range', min: 0.01, max: 0.14, step: 0.005 }, S.style.jitter))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('坐标轴设置',
      TK.field({ key: 'style.yTitle', label: 'Y轴标题', type: 'text' }, S.style.yTitle)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor))
    + sec('标签设置',
      TK.field({ key: 'style.labelSize', label: '分组名字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.fontSize', label: '刻度字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.fontSize)
      + TK.field({ key: 'style.letterSize', label: '字母字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.letterSize))
    + sec('图例设置',
      '<div class="tk-hint">颜色按列顺序对应分组，分组名直接标在 X 轴下，故不需要额外图例。</div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '图宽', type: 'range', min: 560, max: 1300, step: 20 }, S.style.width)
      + TK.field({ key: 'style.height', label: '图高', type: 'range', min: 400, max: 860, step: 20 }, S.style.height)
      + TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ab-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="ab-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画什么</b>：宽表的每一列是一个分组，箱体显示该组所有物质的中位数、四分位与范围，'
    + '彩色点是各物质原始值（加微小抖动避免堆叠）；箱体上方字母来自多组比较的紧凑标记。</p>'
    + '<p><b>字母规则</b>：含相同字母的组无显著差异；完全不同则显著。'
    + '例如 a 与 ab 共享 a，不显著；a 与 bc 没有共享字母，显著。</p>'
    + '<p><b>算法组合</b>：ANOVA+Fishers LSD 最宽松；Tukey HSD 控制整体错误率；Duncan 按跨度调整；'
    + 'Scheffe 最保守；Welch ANOVA + Games-Howel 用于方差不齐；Kruskal-Wallis + Dunn 为非参数方案。</p>'
    + '<p><b>P 值校正</b>：holm / bonferroni / hochberg 控制族系错误率，BH / BY 控制 FDR，'
    + 'none 不校正。组数多时建议至少用 BH，避免假阳性累积。</p>'
    + '<p><b>示例</b>：7 组（BS、RS、RE、VE、SE、LE、P），各组有效 n=119~158，'
    + '总体 F=216.2，p=1.39e−173。默认 ANOVA+Fishers LSD、无校正的字母为 '
    + 'BS=d、RS=c、RE=b、VE=a、SE=d、LE=f、P=e，与卡片截图一致。</p>'
    + '<p><b>实现边界</b>：Tukey / Duncan / Games-Howel 用嵌入的学生化极差临界值表按自由度插值，'
    + 'Dunn 用 Mann-Whitney 正态近似；与 R `agricolae` 精确 p 可能有细小差异，'
    + '正式报告请用 R 复核。字母只说明显著性分组，不给出效应量。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';
  function renderGrid() {
    const el = view.querySelector('#ab-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。点「示例数据」或把表拖进来。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 8);
    let h = '<div style="max-height:236px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr>' + (t[0] || []).slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 11).forEach((r) => {
      h += '<tr>' + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j > 0)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 10 行。</div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function notes() {
    const el = view.querySelector('#ab-combo-note');
    if (!el) return;
    el.innerHTML = '<b>' + TK.esc(S.params.combo) + '</b>；P 值校正 <b>'
      + TK.esc(S.params.correction) + '</b>。';
  }
  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(ABL.render(S.data, S.style));
    } catch (err) {
      ui.setStatus('出图失败：' + err.message);
      return;
    }
    const sig = data => data.praw.filter((_, i) => data.padj[i] < 0.05).length;
    ui.setChips('<span class="chip">分组 <b>' + S.data.names.length + '</b></span>'
      + '<span class="chip">观测 <b>' + S.data.cols.reduce((s, c) => s + c.length, 0) + '</b></span>'
      + '<span class="chip">配对 <b>' + S.data.pairs.length + '</b></span>'
      + '<span class="chip ok">显著 <b>' + sig(S.data) + '/' + S.data.pairs.length + '</b></span>');
    ui.setStatus('总体 F=' + S.data.F.toFixed(3) + '，p=' + S.data.pOmni.toExponential(3)
      + '；算法 ' + S.params.combo + '；校正 ' + S.params.correction
      + '。含相同字母的组无显著差异。');
  }
  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.data = ABL.compute(S.rows, S.params.combo, S.params.correction);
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
    const msg = view.querySelector('#ab-msg');
    if (msg) msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 个物质 × '
      + (rows[0] || []).length + ' 个分组。缺失值留空即可。';
    const nameEl = view.querySelector('#ab-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }
  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/abletter/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（7 组 × 158 行，Nature genetics 玉米木质部菌群）');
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

  view.querySelector('#ab-pick').addEventListener('click', () => view.querySelector('#ab-drop').click());
  view.querySelector('#ab-demo').addEventListener('click', loadDemo);
  view.querySelector('#ab-run').addEventListener('click', run);
  view.querySelector('#ab-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download('\ufeff' + ABL.toCsv(S.data),
      'abcd_boxplot_' + S.params.combo.replace(/[^a-zA-Z0-9]/g, '_') + '_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#ab-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, ABL.DEFAULT_STYLE, { colors: ABL.DEFAULT_STYLE.colors.slice() });
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ab-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.abletter', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#ab-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#ab-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });
  ui.bind(S, (path) => {
    if (path === 'params.combo' || path === 'params.correction') { notes(); if (S.rows) run(); return; }
    if (S.data) paint();
  });
  ui.onExport(() => 'abcd_boxplot_' + Tools.stamp());

  (async function init() {
    notes(); renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.abletter') || 'null');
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
