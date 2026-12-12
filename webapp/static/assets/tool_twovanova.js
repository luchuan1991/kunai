/* 双因素方差分析（页面版）：两分组因子 + 数值因变量 → ANOVA 表
 *
 * 版式对齐平台卡片：三页签「参数选择 / 上传数据 / 说明」。
 * 统计核心在 webapp/static/tools/twovanova/twovanova_core.js（Type II 平方和）。
 * 这张卡输出表格，不输出图形，因此隐藏页头的 SVG/PNG/PDF/TIFF 导出按钮，
 * 改为在上传页提供 CSV 导出与复制到剪贴板。
 */
Pages.tool_twovanova = function (view, it) {
  const S = { rows: null, res: null, params: { interaction: true } };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '同时检验两个分组因子的主效应与交互效应，输出 df / SS / MS / F / P / η² 表',
  });

  /* 页头这四个导出按钮针对 SVG，本卡输出表格，隐藏掉 */
  view.querySelectorAll('#tk-actions [data-exp]').forEach((b) => { b.style.display = 'none'; });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    '<div class="tk-field"><label>是否进行交互检验</label>'
    + '<div class="tk-row" style="gap:18px">'
    + '<label style="display:flex;align-items:center;gap:5px;font-weight:400">'
    + '<input type="radio" name="twa-int" id="twa-int-yes" value="1" checked>是</label>'
    + '<label style="display:flex;align-items:center;gap:5px;font-weight:400">'
    + '<input type="radio" name="twa-int" id="twa-int-no" value="0">否</label>'
    + '</div></div>'
    + '<div class="tk-hint">默认为是。包含交互项时，可以同时判断两个因子的作用是否互相依赖；'
    + '若每个组合的重复数很少、交互项明显不显著，可关闭交互以简化模型并增加残差自由度。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="twa-name">文件名</label>'
    + '<input id="twa-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="twa-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="twa-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-field"><label for="twa-recent">最近上传</label>'
    + '<select id="twa-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="twa-drop">把原始数据表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第一、二列为分组自变量，第三列为因变量；首行为列名</span></div>'
    + '<div id="twa-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="twa-msg">支持不平衡设计（各组合重复数可不同），按 Type II 平方和计算。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="twa-run">上传</button>'
    + '<button class="btn sm" id="twa-csv">导出表格</button>'
    + '<button class="btn sm" id="twa-copy">复制表格</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张表在做什么</b>：同时考察两个因子对因变量的影响。'
    + '主效应 A 回答「在另一个因子的各个水平平均后，A 的不同水平均值是否不同」；'
    + '主效应 B 同理；交互项回答「A 的作用是否随 B 的水平而改变」。</p>'
    + '<p><b>统计口径</b>：固定效应 OLS + <b>Type II 平方和</b>，与 Python '
    + '<code>statsmodels.anova_lm(typ=2)</code> 一致；平衡设计下与 R <code>aov()</code> 的 '
    + 'Type I / III 结果相同。F 检验 p 值为右尾 F 分布，显著性标记 '
    + 'p&lt;0.001 ****、&lt;0.01 **、&lt;0.05 *，否则 ns。</p>'
    + '<p><b>各列含义</b>：df 自由度；SS 平方和；MS = SS/df；F = MS效应 / MS残差；'
    + 'P 值为对应 F 分布的右尾概率；η² = SS效应 / SSTotal，表示该效应解释的变异占比。</p>'
    + '<p><b>怎么读</b>：先看交互项。交互显著时，主效应的解释必须结合另一个因子的水平，'
    + '不要单独说「A 越高越好」。交互不显著时，才按主效应的 p 值与均值差异解释。'
    + 'p 大不等于「没有作用」，只说明当前样本证据不足；报告时同时给出效应量与置信区间更稳妥。</p>'
    + '<p><b>前提</b>：各单元近似正态、方差齐性、观测独立。'
    + '重复测量设计（同一个体在多个时间点）不能用普通双因素 ANOVA，'
    + '应使用重复测量 ANOVA 或混合效应模型，否则会把个体内相关当成独立信息。</p>'
    + '<p><b>示例数据</b>：Group（A/B）× Time（1–11）× 5 个重复 = 110 行，因变量 Value。'
    + '含交互模型：Group p=0.7366（不显著），Time p=3.26e−37（极显著），'
    + '交互 p=0.9309（不显著），R²=0.8871。结论：不同时间点的测量值有显著差异，'
    + '两组之间以及「组别随时间的变化趋势」没有显著差异。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function renderGrid() {
    const el = view.querySelector('#twa-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。点「示例数据」或把表拖进来。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 3);
    let h = '<div style="max-height:236px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr>' + (t[0] || []).slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 16).forEach((r) => {
      h += '<tr>' + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j === 2)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 15 行。</div>';
  }

  /* ---------------- 计算与出表 ---------------- */
  function fmtP(p) {
    if (!isFinite(p)) return '';
    return p < 0.001 ? p.toExponential(3) : p.toFixed(4);
  }
  function fmtNum(v, d) {
    return isFinite(v) ? Number(v).toFixed(d == null ? 4 : d) : '';
  }

  function paint() {
    if (!S.res) return;
    const r = S.res;
    const th = ['变异来源', 'df', 'SS 平方和', 'MS 均方', 'F', 'P 值', '显著性', 'η²'];
    let html = '<div style="padding:18px 10px;font:12px/1.6 Arial,Microsoft YaHei,sans-serif;color:#26303f">'
      + '<div style="font-weight:600;font-size:14px;margin-bottom:10px">双因素方差分析表'
      + (r.withInteraction ? '（含交互项）' : '（不含交互项）') + '</div>'
      + '<table style="width:100%;border-collapse:collapse;font-size:12px">'
      + '<thead><tr>' + th.map((x) => '<th style="padding:7px 8px;border:1px solid #ccd3df;'
        + 'background:#eef2f8;text-align:right;font-weight:600">' + TK.esc(x) + '</th>').join('')
      + '</tr></thead><tbody>';
    r.rows.forEach((row) => {
      const residual = row.source.indexOf('残差') >= 0;
      html += '<tr>'
        + '<td style="padding:6px 8px;border:1px solid #dfe4ec;text-align:left' + (residual ? ';color:#7a8394' : '') + '">'
        + TK.esc(row.source) + '</td>'
        + '<td style="padding:6px 8px;border:1px solid #dfe4ec;text-align:right">' + row.df + '</td>'
        + '<td style="padding:6px 8px;border:1px solid #dfe4ec;text-align:right">' + fmtNum(row.ss) + '</td>'
        + '<td style="padding:6px 8px;border:1px solid #dfe4ec;text-align:right">' + fmtNum(row.ms) + '</td>'
        + '<td style="padding:6px 8px;border:1px solid #dfe4ec;text-align:right">' + fmtNum(row.F) + '</td>'
        + '<td style="padding:6px 8px;border:1px solid #dfe4ec;text-align:right">' + fmtP(row.p) + '</td>'
        + '<td style="padding:6px 8px;border:1px solid #dfe4ec;text-align:center;font-weight:600;'
        + (row.sig === 'ns' ? 'color:#8b94a5' : 'color:#c0392b') + '">' + TK.esc(row.sig) + '</td>'
        + '<td style="padding:6px 8px;border:1px solid #dfe4ec;text-align:right">' + fmtNum(row.eta2) + '</td>'
        + '</tr>';
    });
    html += '</tbody></table>'
      + '<div style="margin-top:12px;color:#5a6474;font-size:11px">'
      + 'n = ' + r.n + '；' + TK.esc(r.nameA) + ' ' + r.levelsA.length + ' 水平 × '
      + TK.esc(r.nameB) + ' ' + r.levelsB.length + ' 水平；R² = ' + fmtNum(r.r2)
      + '；残差自由度 = ' + r.dfError + '。'
      + (r.dropped.length ? ' 跳过缺失行：' + r.dropped.join(', ') : '')
      + '</div></div>';
    ui.setPlot(html);

    ui.setChips('<span class="chip">观测 <b>' + r.n + '</b></span>'
      + '<span class="chip">' + TK.esc(r.nameA) + ' <b>' + r.levelsA.length + '</b> 水平</span>'
      + '<span class="chip">' + TK.esc(r.nameB) + ' <b>' + r.levelsB.length + '</b> 水平</span>'
      + '<span class="chip ok">R² <b>' + fmtNum(r.r2) + '</b></span>'
      + '<span class="chip">' + (r.withInteraction ? '含交互' : '无交互') + '</span>');
    const sig = r.rows.filter((x) => isFinite(x.p) && x.p < 0.05).map((x) => x.source);
    ui.setStatus('Type II 平方和；显著性 p&lt;0.05。显著项：'
      + (sig.length ? sig.join('、') : '无') + '。'
      + (r.withInteraction ? '先读交互项，再解释主效应。' : '模型未包含交互项。'));
  }

  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.res = TWA.compute(S.rows, S.params.interaction);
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
    if (!rows || rows.length < 4) throw new Error('至少要有表头和 3 行数据');
    S.rows = rows;
    const heads = (rows[0] || []).map((s) => String(s == null ? '' : s).trim()).filter(Boolean);
    const msg = view.querySelector('#twa-msg');
    if (msg) msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行；'
      + '因子1 = ' + TK.esc(heads[0]) + '，因子2 = ' + TK.esc(heads[1])
      + '，因变量 = ' + TK.esc(heads[2]) + '。支持不平衡设计。';
    const nameEl = view.querySelector('#twa-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/twovanova/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（Group × Time × Value，110 行）');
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
  ['yes', 'no'].forEach((k) => {
    const el = view.querySelector('#twa-int-' + k);
    if (el) el.addEventListener('change', () => {
      if (!el.checked) return;
      S.params.interaction = (k === 'yes');
      if (S.rows) run();
    });
  });

  view.querySelector('#twa-pick').addEventListener('click', () => view.querySelector('#twa-drop').click());
  view.querySelector('#twa-demo').addEventListener('click', loadDemo);
  view.querySelector('#twa-run').addEventListener('click', run);
  view.querySelector('#twa-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先出表', true); return; }
    Tools.download('\ufeff' + TWA.toCsv(S.res),
      'two_way_anova_' + (S.res.withInteraction ? 'interaction' : 'main') + '_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#twa-copy').addEventListener('click', async () => {
    if (!S.res) { Tools.toast('先出表', true); return; }
    try {
      await navigator.clipboard.writeText(TWA.toCsv(S.res));
      Tools.toast('表格已复制，可直接粘到 Excel / Word');
    } catch (e) { Tools.toast('复制失败，请用「导出表格」：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#twa-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#twa-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });

  (async function init() {
    renderGrid();
    await loadDemo();
  })();
};
