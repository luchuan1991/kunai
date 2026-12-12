/* 贝塞尔曲线箱线图（页面版）
 * 统计与渲染复用 BEZBOX；页签：参数选择 / 上传数据 / 图形设置 / 说明
 */
Pages.tool_bezierbox = function (view, it) {
  const S = {
    rows: null, data: null,
    params: { test: 't_test', paired: 'false' },
    style: Object.assign({}, BEZBOX.DEFAULT_STYLE, { colors: BEZBOX.DEFAULT_STYLE.colors.slice() }),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '多列分面箱线图：每个 class 两组箱体，个体按行配对用贝塞尔曲线相连并标 P 值',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({ key: 'params.test', label: '差异算法', type: 'select',
      options: BEZBOX.TESTS.map((m) => ({ v: m.id, t: m.name })) }, S.params.test)
    + '<div class="tk-note" id="bz-test-note"></div>'
    + TK.field({ key: 'params.paired', label: '配对检验', type: 'select',
      options: [{ v: 'false', t: '否' }, { v: 'true', t: '是' }] }, S.params.paired)
    + '<div class="tk-hint">连线始终按行号把两组观测配对（同一行视为同一个体）；'
    + '「配对检验」只影响 P 值的算法，不改变连线。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="bz-name">文件名</label>'
    + '<input id="bz-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="bz-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="bz-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-field"><label for="bz-recent">最近上传</label>'
    + '<select id="bz-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="bz-drop">把数据表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列两个分组，首行其余列为 class</span></div>'
    + '<div id="bz-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="bz-msg" style="margin-top:10px">'
    + '首列是分组（如 Female、Male），其余每列一个 class（如 A、B、C）；同一行视为同一个体。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="bz-run">上传并出图</button>'
    + '<button class="btn sm" id="bz-csv">导出检验表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图形颜色',
      TK.field({ key: 'style.colors.0', label: '组1 颜色', type: 'color' }, S.style.colors[0])
      + TK.field({ key: 'style.colors.1', label: '组2 颜色', type: 'color' }, S.style.colors[1]))
    + sec('箱体与连线',
      TK.field({ key: 'style.boxWidth', label: '箱体宽度', type: 'range', min: 0.2, max: 0.9, step: 0.02 }, S.style.boxWidth)
      + TK.field({ key: 'style.lineAlpha', label: '连线透明度', type: 'range', min: 0.1, max: 1, step: 0.05 }, S.style.lineAlpha)
      + TK.field({ key: 'style.lineWidth', label: '连线粗细', type: 'range', min: 0.3, max: 3, step: 0.1 }, S.style.lineWidth)
      + TK.field({ key: 'style.lineColor', label: '连线颜色', type: 'color' }, S.style.lineColor)
      + TK.field({ key: 'style.showPoints', label: '显示散点', type: 'switch' }, S.style.showPoints)
      + TK.field({ key: 'style.pointSize', label: '散点大小', type: 'range', min: 1, max: 5, step: 0.2 }, S.style.pointSize))
    + sec('差异值设置',
      TK.field({ key: 'style.showP', label: '显示 P 值', type: 'switch' }, S.style.showP)
      + TK.field({ key: 'style.pSize', label: '标题字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.pSize))
    + sec('坐标轴设置',
      TK.field({ key: 'style.grid', label: '显示横向网格', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.fontSize', label: '刻度字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.fontSize)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '图宽', type: 'range', min: 420, max: 1200, step: 20 }, S.style.width)
      + TK.field({ key: 'style.height', label: '图高', type: 'range', min: 260, max: 800, step: 20 }, S.style.height)
      + TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="bz-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="bz-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>怎么读</b>：横向每列一个 class，面板内两组各一个箱体（Q1–Q3，中线为中位数，须为 1.5×IQR 内极值），'
    + '空心圆是原始观测；两组的观测按行号配对，用 S 形贝塞尔曲线相连，可以直观看出个体在两个条件下的位移。</p>'
    + '<p><b>P 值</b>：标在面板标题第二行。不配对时用双样本 t 检验（合并方差）或 Mann-Whitney U；'
    + '选「配对检验」后改用配对 t 或 Wilcoxon 符号秩检验（正态近似 + 连续性校正）。</p>'
    + '<p><b>配对的前提</b>：同一行必须是同一个体（或同一批次的配对观测）。'
    + '若两组样本互不相关，请把「配对检验」设为否，此时连线只表示数值位移、不具配对含义。</p>'
    + '<p><b>边界</b>：首列只取前两个分组，其余分组会被忽略；两组观测数不等时按较短一边截断配对。'
    + '每个 class 独立检验，未做多重比较校正。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';
  function renderGrid() {
    const el = view.querySelector('#bz-grid');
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
    const el = view.querySelector('#bz-test-note');
    if (!el) return;
    const m = BEZBOX.TESTS.find((x) => x.id === S.params.test);
    el.innerHTML = m ? '<b>' + TK.esc(m.name) + '</b>：' + TK.esc(m.note) : '';
  }
  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(BEZBOX.render(S.data, S.style));
    } catch (err) {
      ui.setStatus('出图失败：' + err.message);
      return;
    }
    const sig = S.data.stats.filter((s) => s.p < 0.05).length;
    ui.setChips('<span class="chip">分组 <b>' + S.data.groups.join(' / ') + '</b></span>'
      + '<span class="chip">class <b>' + S.data.stats.length + '</b></span>'
      + '<span class="chip">观测 <b>'
      + S.data.stats.reduce((a, s) => a + s.a.length + s.b.length, 0) + '</b></span>'
      + '<span class="chip ok">显著 <b>' + sig + '/' + S.data.stats.length + '</b></span>');
    ui.setStatus('差异算法 ' + S.params.test + '；配对 ' + (S.params.paired === 'true' ? '是' : '否')
      + '；连线按行号配对；P 值标在面板标题第二行。');
  }
  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.data = BEZBOX.compute(S.rows, { test: S.params.test, paired: S.params.paired === 'true' });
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
    const msg = view.querySelector('#bz-msg');
    if (msg) msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
      + Math.max.apply(null, rows.map((r) => (r || []).length)) + ' 列；'
      + '首行 ' + (rows[0] || []).length + ' 列，首列为分组。';
    const nameEl = view.querySelector('#bz-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }
  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/bezierbox/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（Female/Male × 10 例 × 3 class）');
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

  view.querySelector('#bz-pick').addEventListener('click', () => view.querySelector('#bz-drop').click());
  view.querySelector('#bz-demo').addEventListener('click', loadDemo);
  view.querySelector('#bz-run').addEventListener('click', run);
  view.querySelector('#bz-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download('\ufeff' + BEZBOX.toCsv(S.data), 'bezier_box_' + S.params.test + '_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#bz-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, BEZBOX.DEFAULT_STYLE, { colors: BEZBOX.DEFAULT_STYLE.colors.slice() });
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#bz-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.bezierbox', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#bz-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#bz-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });
  ui.bind(S, (path) => {
    if (path.indexOf('params.') === 0) { notes(); if (S.rows) run(); return; }
    if (S.data) paint();
  });
  ui.onExport(() => 'bezier_box_' + S.params.test + '_' + Tools.stamp());

  (async function init() {
    notes(); renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.bezierbox') || 'null');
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
    } catch (e) { /* 忽略 */ }
    await loadDemo();
  })();
};
