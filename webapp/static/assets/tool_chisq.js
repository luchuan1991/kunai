/* 卡方检验（页面版）：列联表 → Pearson / Yates 连续性校正卡方检验结果表
 *
 * 版式对齐平台卡片：三页签「参数选择 / 上传数据 / 说明」。
 * 统计核心在 webapp/static/tools/chisq/chisq_core.js（自包含，无外部依赖）。
 */
Pages.tool_chisq = function (view, it) {
  const S = { rows: null, res: null, params: { method: 'yates' } };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '行名为分组、列名为分类变量：Pearson χ² 或 Yates 连续性校正 χ²，输出检验表与理论频数',
  });

  /* 输出表格，隐藏页头针对 SVG 的四个导出按钮 */
  view.querySelectorAll('#tk-actions [data-exp]').forEach((b) => { b.style.display = 'none'; });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.method', label: '检验方法', type: 'select',
      tip: 'Pearson 卡方：T≥5 且 n≥40。连续性校正（Yates）：1<T<5 且 n≥40。'
        + '若 T<1 或 n<40，应改用 Fisher 精确检验。',
      options: CHISQ.METHODS.map((m) => ({ v: m.id, t: m.name })),
    }, S.params.method)
    + '<div class="tk-note" id="cs-method-note"></div>'
    + '<div class="tk-hint">默认为连续性校正的卡方检验。校正只作用于 2×2 表；'
    + 'r×c 表无论选哪项都按 Pearson χ² 计算，并在状态栏说明。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="cs-name">文件名</label>'
    + '<input id="cs-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="cs-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="cs-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-field"><label for="cs-recent">最近上传</label>'
    + '<select id="cs-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="cs-drop">把列联表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首行列名、首列行名，中间填非负整数计数</span></div>'
    + '<div id="cs-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="cs-msg">支持 2×2、2×c、r×c 表；单元格必须是非负整数。'
    + '页面会检查最小理论频数并提示该用哪种检验。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="cs-run">上传</button>'
    + '<button class="btn sm" id="cs-csv">导出表格</button>'
    + '<button class="btn sm" id="cs-copy">复制表格</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>检验什么</b>：比较实际观察频数 O 与「两组无关联」假设下的理论频数 E 的偏离程度。'
    + 'χ² = Σ(O−E)²/E，χ² 越大说明偏离越大；完全吻合时 χ²=0。只适用于分类变量。</p>'
    + '<p><b>三种方法怎么选</b>：'
    + '① 所有理论频数 T≥5 且 n≥40 → Pearson 卡方；'
    + '② 1&lt;T&lt;5 且 n≥40 → 连续性校正卡方（Yates）；'
    + '③ T&lt;1 或 n&lt;40 → Fisher 精确检验（本平台有独立卡片）。'
    + '页面会算出最小理论频数并给出提示，但不会自动替你切换方法。</p>'
    + '<p><b>连续性校正</b>：2×2 表把每格 |O−E| 减去 0.5 后再平方，'
    + '降低 χ²、增大 p，结果更保守。只用于 2×2；r×c 表选它也会按 Pearson 计算。</p>'
    + '<p><b>输出列</b>：χ² 统计量、自由度 df、p 值、最小理论频数 Tmin、'
    + 'Cramér V（效应量，0~1，越大关联越强）、显著性判定，并附理论频数表。</p>'
    + '<p><b>怎么读</b>：p&lt;0.05 认为两分类变量的分布有关联。'
    + '但 p 显著不等于关联强——大样本下很小的差异也能显著，'
    + '所以要看 Cramér V 和各格百分比。χ² 检验只说明关联，不说明因果。</p>'
    + '<p><b>示例数据</b>：肺炎组阳性 8、阴性 12；非肺炎组阳性 3、阴性 32，n=55，'
    + '最小理论频数 T=4（1&lt;T&lt;5），默认用连续性校正：'
    + 'χ²=6.0156，p=0.01418，显著。Pearson 对照 χ²=7.8571，p=0.00506。</p>'
    + '<p><b>边界</b>：每个个体只能落入一个格子；多个分类变量要分层检验并做多重比较校正；'
    + '配对设计（同一对象前后两次）请用 McNemar 检验，而不是这里的独立样本卡方。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function renderGrid() {
    const el = view.querySelector('#cs-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。点「示例数据」或把表拖进来。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 5);
    let h = '<div style="max-height:236px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr>' + (t[0] || []).slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 16).forEach((r) => {
      h += '<tr>' + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j > 0)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 15 行。</div>';
  }

  /* ---------------- 计算与出表 ---------------- */
  function fmtP(p) { return isFinite(p) ? (p < 0.001 ? p.toExponential(4) : p.toFixed(6)) : ''; }

  function paint() {
    if (!S.res) return;
    const r = S.res;
    const rows = [
      ['检验方法', r.yatesApplied ? '连续性校正卡方检验（Yates）' : 'Pearson 卡方检验'],
      ['列联表维度', r.nr + ' × ' + r.nc],
      ['总样本数 N', String(r.N)],
      ['自由度 df', String(r.df)],
      ['最小理论频数 Tmin', r.minT.toFixed(4)],
      ['χ² 统计量', r.chi2.toFixed(6)],
      ['P 值', fmtP(r.p)],
      ['χ²（Pearson 对照）', r.pearson.toFixed(6)],
      ['P 值（Pearson 对照）', fmtP(r.pPearson)],
      ["Cramér's V", r.cramersV.toFixed(4)],
      ['显著性（α=0.05）', r.sig ? '显著' : '不显著'],
      ['方法学提示', r.advice],
    ];
    let html = '<div style="padding:18px 10px;font:12px/1.6 Arial,Microsoft YaHei,sans-serif;color:#26303f">'
      + '<div style="font-weight:600;font-size:14px;margin-bottom:10px">卡方检验结果</div>'
      + '<table style="width:100%;border-collapse:collapse;font-size:12px">';
    rows.forEach((row) => {
      html += '<tr><td style="padding:5px 8px;border:1px solid #dfe4ec;background:#f5f7fb;width:38%;font-weight:600">'
        + TK.esc(row[0]) + '</td><td style="padding:5px 8px;border:1px solid #dfe4ec">'
        + TK.esc(row[1]) + '</td></tr>';
    });
    html += '</table><div style="font-weight:600;font-size:13px;margin:16px 0 8px">理论频数 E（行合计 × 列合计 / N）</div>'
      + '<table style="border-collapse:collapse;font-size:12px"><thead><tr>'
      + '<th style="padding:6px 10px;border:1px solid #ccd3df;background:#eef2f8">分组</th>'
      + r.colnames.map((c) => '<th style="padding:6px 10px;border:1px solid #ccd3df;background:#eef2f8">'
        + TK.esc(c) + '</th>').join('') + '</tr></thead><tbody>';
    r.rownames.forEach((nm, i) => {
      html += '<tr><td style="padding:5px 10px;border:1px solid #dfe4ec;text-align:left">'
        + TK.esc(nm) + '</td>'
        + r.expected[i].map((v) => '<td style="padding:5px 10px;border:1px solid #dfe4ec;text-align:right">'
          + v.toFixed(2) + '</td>').join('') + '</tr>';
    });
    html += '</tbody></table></div>';
    ui.setPlot(html);

    ui.setChips('<span class="chip">' + r.nr + ' × ' + r.nc + ' 表</span>'
      + '<span class="chip">N <b>' + r.N + '</b></span>'
      + '<span class="chip">Tmin <b>' + r.minT.toFixed(2) + '</b></span>'
      + '<span class="chip ok">χ² <b>' + r.chi2.toFixed(4) + '</b></span>'
      + '<span class="chip">p <b>' + fmtP(r.p) + '</b></span>');
    ui.setStatus((r.yatesApplied ? 'Yates 连续性校正' : 'Pearson χ²') + '；'
      + (r.sig ? 'p<0.05，关联显著' : 'p≥0.05，关联不显著') + '。' + r.advice
      + (r.requested === 'yates' && !r.is2x2 ? '；r×c 表不适用 Yates 校正，已按 Pearson 计算。' : ''));
  }

  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.res = CHISQ.compute(S.rows, S.params.method);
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
  function setTable(rows, label) {
    if (!rows || rows.length < 3) throw new Error('至少要有表头和两行分组');
    S.rows = rows;
    const heads = (rows[0] || []).map((s) => String(s == null ? '' : s).trim()).filter(Boolean);
    const msg = view.querySelector('#cs-msg');
    if (msg) msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 个分组 × '
      + Math.max(0, heads.length - 1) + ' 个分类变量；中间填非负整数计数。';
    const nameEl = view.querySelector('#cs-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/chisq/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（肺炎/非肺炎 × 阳性/阴性）');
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
  view.querySelector('#cs-pick').addEventListener('click', () => view.querySelector('#cs-drop').click());
  view.querySelector('#cs-demo').addEventListener('click', loadDemo);
  view.querySelector('#cs-run').addEventListener('click', run);
  view.querySelector('#cs-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先出表', true); return; }
    Tools.download('\ufeff' + CHISQ.toCsv(S.res), 'chi_square_' + S.params.method + '_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#cs-copy').addEventListener('click', async () => {
    if (!S.res) { Tools.toast('先出表', true); return; }
    try {
      await navigator.clipboard.writeText(CHISQ.toCsv(S.res));
      Tools.toast('表格已复制，可直接粘到 Excel / Word');
    } catch (e) { Tools.toast('复制失败，请用「导出表格」：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#cs-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#cs-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });

  function notes() {
    const el = view.querySelector('#cs-method-note');
    if (!el) return;
    const m = CHISQ.METHODS.find((x) => x.id === S.params.method);
    el.innerHTML = m ? '<b>' + TK.esc(m.name) + '</b>：' + TK.esc(m.note) : '';
  }
  ui.bind(S, (path) => {
    if (path === 'params.method') { notes(); if (S.rows) run(); return; }
  });

  (async function init() {
    notes();
    renderGrid();
    await loadDemo();
  })();
};
