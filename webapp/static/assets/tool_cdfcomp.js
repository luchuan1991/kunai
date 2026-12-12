/* 累积分布函数（CDF）对比图（页面版）：多组经验累积分布曲线 + 前两组差异检验
 * 页签：参数选择 / 上传数据 / 图形设置 / 说明
 */
Pages.tool_cdfcomp = function (view, it) {
  const S = {
    rows: null, data: null,
    params: { log2: 'false', test: 'wilcox_test', paired: 'false' },
    style: Object.assign({}, CDFCOMP.DEFAULT_STYLE, { colors: CDFCOMP.DEFAULT_STYLE.colors.slice() }),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '多组数据的经验累积分布曲线：横轴数值、纵轴累计概率，右下角标前两组的检验 P 值',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({ key: 'params.log2', label: '是否进行对数转换', type: 'select',
      tip: '数据是 log2 前的原始 FC 时选「是」，已是 log2FC 时选「否」。',
      options: [{ v: 'true', t: '是' }, { v: 'false', t: '否' }] }, S.params.log2)
    + '<div class="tk-note" id="cd-log-note"></div>'
    + TK.field({ key: 'params.test', label: '差异检验方法', type: 'select',
      options: CDFCOMP.TESTS.map((m) => ({ v: m.id, t: m.name })) }, S.params.test)
    + '<div class="tk-note" id="cd-test-note"></div>'
    + TK.field({ key: 'params.paired', label: '是否配对', type: 'select',
      tip: '配对后按两组数据在表中出现的先后顺序逐一配对，要求两组样本数一致。',
      options: CDFCOMP.PAIR }, S.params.paired)
    + '<div class="tk-hint">曲线按组别自动分色，组数不限；P 值只对<b>前两组</b>计算。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="cd-name">文件名</label>'
    + '<input id="cd-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="cd-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="cd-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-field"><label for="cd-recent">最近上传</label>'
    + '<select id="cd-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="cd-drop">把数据表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列名称、第二列数值、第三列组别</span></div>'
    + '<div id="cd-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="cd-msg" style="margin-top:10px">'
    + '三列长表：第一列基因名/ID，第二列数值（Log2FC 等），第三列组别名。缺失值留空。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="cd-run">上传并出图</button>'
    + '<button class="btn sm" id="cd-csv">导出统计表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const colorFields = CDFCOMP.DEFAULT_STYLE.colors.map((c, i) =>
    TK.field({ key: 'style.colors.' + i, label: '组' + (i + 1) + ' 颜色', type: 'color' }, c)).join('');

  ui.pane('图形设置',
    sec('图形颜色', colorFields)
    + sec('线条设置',
      TK.field({ key: 'style.lineWidth', label: '线条粗细', type: 'range', min: 0.6, max: 3, step: 0.05 }, S.style.lineWidth))
    + sec('差异值设置',
      TK.field({ key: 'style.showP', label: '显示 P 值', type: 'switch' }, S.style.showP)
      + TK.field({ key: 'style.pSize', label: 'P 值字号', type: 'range', min: 6, max: 18, step: 0.5 }, S.style.pSize)
      + TK.field({ key: 'style.pX', label: 'P 值水平位置', type: 'range', min: 0.3, max: 0.99, step: 0.01 }, S.style.pX)
      + TK.field({ key: 'style.pY', label: 'P 值垂直位置', type: 'range', min: 0.02, max: 0.6, step: 0.01 }, S.style.pY))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xTitle', label: 'X轴标题', type: 'text' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y轴标题', type: 'text' }, S.style.yTitle)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.fontSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.fontSize)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.axisWidth', label: '轴线粗细', type: 'range', min: 0.3, max: 2, step: 0.1 }, S.style.axisWidth))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.legendY', label: '图例垂直位置', type: 'range', min: 0.05, max: 0.95, step: 0.01 }, S.style.legendY))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '图宽', type: 'range', min: 460, max: 1200, step: 20 }, S.style.width)
      + TK.field({ key: 'style.height', label: '图高', type: 'range', min: 320, max: 900, step: 20 }, S.style.height)
      + TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="cd-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="cd-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画什么</b>：把每组数值从小到大排序，横轴是数值本身，纵轴是「小于等于该值的观测所占比例」，'
    + '连成一条折线就是经验累积分布曲线。曲线整体左移说明该组取值偏小，右移说明偏大；'
    + '两条曲线平行且相距较远时，说明两组的分布差异大；重合或贴近则分布接近。</p>'
    + '<p><b>P 值</b>：对前两组做一次整体差异检验。t 检验比较均值，方差不齐时用 Welch 校正；'
    + 'Mann-Whitney U 比较两组分布的位置，不要求正态。显著说明两条曲线整体上不重合，'
    + '但不会告诉你差异出现在哪一段数值区间。</p>'
    + '<p><b>对数转换</b>：数据是 log2 之前的原始倍数变化时选「是」，会先取 log2 再画；'
    + '数据本身已经是 log2FC（含负值）时选「否」。若选了「是」而数据里有 ≤0 的值，'
    + '这些点无法取对数，会被剔除，状态栏会报出剔除个数。</p>'
    + '<p><b>配对</b>：两组样本一一对应（同一个体的两次测量）时选「是」，'
    + '按两组在表中出现的先后顺序配对，要求两组样本数一致，t 检验改用配对 t、'
    + '秩和检验改用 Wilcoxon 符号秩。</p>'
    + '<p><b>示例数据</b>：Ubiquitous 与 IFN response 各 200 个基因的 Log2FC。'
    + 'Mann-Whitney U：U=18775、p=0.289543，两条曲线整体重合，差异不显著；'
    + '换 t 检验 p=0.172499，结论一致。</p>'
    + '<p><b>边界</b>：这里只做两两检验，多于两组时其余组仅画曲线不检验；'
    + '单次检验未做多重比较校正。样本量小于 8 时秩和检验的正态近似偏保守，建议用精确检验复核。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';
  function renderGrid() {
    const el = view.querySelector('#cd-grid');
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
      h += '<tr>' + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j === 1)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 11 行。</div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function notes() {
    const m = CDFCOMP.TESTS.find((x) => x.id === S.params.test);
    const t1 = view.querySelector('#cd-test-note');
    const t2 = view.querySelector('#cd-log-note');
    if (t1) t1.innerHTML = m ? '<b>' + TK.esc(m.name) + '</b>：' + TK.esc(m.note)
      + '；' + (S.params.paired === 'true' ? '按出现顺序配对。' : '独立样本。') : '';
    if (t2) t2.innerHTML = S.params.log2 === 'true'
      ? '先对数值取 <b>log2</b> 再画曲线，非正值会被剔除。'
      : '原始数值直接画，不做转换。';
  }
  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(CDFCOMP.render(S.data, S.style));
    } catch (err) {
      ui.setStatus('出图失败：' + err.message);
      return;
    }
    const dropN = Object.keys(S.data.dropped).reduce((a, k) => a + S.data.dropped[k], 0);
    ui.setChips('<span class="chip">分组 <b>' + S.data.curves.length + '</b></span>'
      + '<span class="chip">观测 <b>' + S.data.nObs + '</b></span>'
      + '<span class="chip ' + (S.data.p < 0.05 ? 'ok' : '') + '">P <b>' + CDFCOMP.fmtP(S.data.p).replace('p = ', '')
      + '</b></span>');
    ui.setStatus('两组（' + S.data.pairLabel + '）' + S.data.methodName + '：p = '
      + Number(S.data.p).toPrecision(6) + '，统计量 ' + Number(S.data.stat).toFixed(2)
      + (S.data.p < 0.05 ? '，差异显著。' : '，差异不显著。')
      + (dropN ? '（对数转换剔除 ' + dropN + ' 个非正值）' : ''));
  }
  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.data = CDFCOMP.compute(S.rows, {
        test: S.params.test,
        paired: S.params.paired === 'true' || S.params.paired === true,
        log2: S.params.log2 === 'true' || S.params.log2 === true,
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
  function setTable(rows, label) {
    if (!rows || rows.length < 3) throw new Error('至少表头和两行数据');
    S.rows = rows;
    const msg = view.querySelector('#cd-msg');
    if (msg) msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
      + Math.max.apply(null, rows.map((r) => (r || []).length)) + ' 列；三列长表（名称 / 数值 / 组别）。';
    const nameEl = view.querySelector('#cd-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }
  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/cdfcomp/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（Ubiquitous / IFN response 各 200 个基因）');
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

  view.querySelector('#cd-pick').addEventListener('click', () => view.querySelector('#cd-drop').click());
  view.querySelector('#cd-demo').addEventListener('click', loadDemo);
  view.querySelector('#cd-run').addEventListener('click', run);
  view.querySelector('#cd-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download('\ufeff' + CDFCOMP.toCsv(S.data), 'cdf_compare_' + S.params.test + '_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#cd-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, CDFCOMP.DEFAULT_STYLE, { colors: CDFCOMP.DEFAULT_STYLE.colors.slice() });
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#cd-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.cdfcomp', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#cd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#cd-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });
  ui.bind(S, (path) => {
    if (path.indexOf('params.') === 0) { notes(); if (S.rows) run(); return; }
    if (S.data) paint();
  });
  ui.onExport(() => 'cdf_compare_' + S.params.test + '_' + Tools.stamp());

  (async function init() {
    notes(); renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.cdfcomp') || 'null');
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
