/* Fisher's 精确检验（页面版）：列联表 → 超几何分布精确 P 值表
 *
 * 版式对齐平台卡片：两页签「上传数据 / 说明」，输出表格不输出图形。
 * 核心在 webapp/static/tools/fisherexact/fisherexact_core.js。
 */
Pages.tool_fisherexact = function (view, it) {
  const S = { rows: null, res: null };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '行名为分组、列名为分类变量：固定边际下枚举全部列联表，给出双侧精确 P 值',
  });

  /* 输出是表格，隐藏页头针对 SVG 的四个导出按钮 */
  view.querySelectorAll('#tk-actions [data-exp]').forEach((b) => { b.style.display = 'none'; });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="fx-name">文件名</label>'
    + '<input id="fx-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="fx-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="fx-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-field"><label for="fx-recent">最近上传</label>'
    + '<select id="fx-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="fx-drop">把列联表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首行列名、首列行名，中间填非负整数计数</span></div>'
    + '<div id="fx-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="fx-msg">支持 2×2、2×c、r×c 表；'
    + '单元格必须是非负整数。r×c 表按固定边际枚举，表数过多时会明确提示。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="fx-run">上传</button>'
    + '<button class="btn sm" id="fx-csv">导出表格</button>'
    + '<button class="btn sm" id="fx-copy">复制表格</button></div>');

  /* ---------------- 页签 2：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>检验什么</b>：判断某分类变量在不同分组中的构成比是否不同。'
    + '行是分组（如肺炎 / 非肺炎），列是分类结果（如阴性 / 阳性），格子里是计数。</p>'
    + '<p><b>为什么用精确检验</b>：卡方检验依赖大样本近似。'
    + '当 n &lt; 40 或有理论频数 T &lt; 1 时，近似不可靠，'
    + 'Fisher 精确检验直接按超几何分布算概率，不依赖渐近假设，因此更适合小样本或稀疏列联表。</p>'
    + '<p><b>算法</b>：固定行合计与列合计，枚举所有可能的列联表。'
    + '每张表的概率为 P = (∏行阶乘 · ∏列阶乘) / (N! · ∏格子阶乘)；'
    + '双侧 P 值是把所有概率不超过「观察表概率」的表概率加起来。'
    + '口径与 R <code>fisher.test()</code>、Python <code>scipy.stats.fisher_exact</code> 一致。</p>'
    + '<p><b>2×2 的额外结果</b>：给出优势比 OR = (a·d)/(b·c) 与单侧 P 值。'
    + 'OR &gt; 1 表示第一行更倾向于第一列；OR = 1 表示两组的构成比相同。'
    + '注意这里的 OR 是样本优势比，不是条件 MLE，也没有给置信区间。</p>'
    + '<p><b>怎么读</b>：P &lt; 0.05 认为两组在该分类变量上的分布差异有统计学意义。'
    + 'P 大只说明证据不足，不等于「完全一样」。报告时同时给出各格计数与百分比更可读。</p>'
    + '<p><b>边界</b>：只检验关联，不说明因果；行与列必须互斥分类，同一个体只能落入一个格子。'
    + '多个分类变量或多层分组请分层检验并做多重比较校正。'
    + 'r×c 表枚举量随边际快速增长，超过 200 万张表会拒绝计算并提示改用更小的表。</p>'
    + '<p><b>示例数据</b>：肺炎组阴性 8、阳性 16；非肺炎组阴性 3、阳性 10。'
    + '双侧 P = 0.7106，OR = 1.6667，差异不显著。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function renderGrid() {
    const el = view.querySelector('#fx-grid');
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
  function fmtP(p) { return isFinite(p) ? (p < 0.001 ? p.toExponential(3) : p.toFixed(6)) : ''; }

  function paint() {
    if (!S.res) return;
    const r = S.res;
    const results = [
      ['检验方法', "Fisher's exact test（双侧）"],
      ['列联表维度', r.nr + ' × ' + r.nc],
      ['行水平', r.rownames.join(' / ')],
      ['列水平', r.colnames.join(' / ')],
      ['总样本数 N', String(r.N)],
      ['P 值（双侧）', fmtP(r.pTwo)],
    ];
    if (r.is2x2) {
      results.push(['P 值（单侧 less）', fmtP(r.pLess)]);
      results.push(['P 值（单侧 greater）', fmtP(r.pGreater)]);
      results.push(['优势比 OR', isFinite(r.or) ? r.or.toFixed(4) : '∞']);
    }
    results.push(['显著性（α=0.05）', r.sig ? '显著' : '不显著']);
    results.push(['枚举表数', String(r.nTables)]);

    let html = '<div style="padding:18px 10px;font:12px/1.6 Arial,Microsoft YaHei,sans-serif;color:#26303f">'
      + '<div style="font-weight:600;font-size:14px;margin-bottom:10px">Fisher 精确检验结果</div>'
      + '<table style="width:100%;border-collapse:collapse;font-size:12px">';
    results.forEach((row) => {
      html += '<tr><td style="padding:5px 8px;border:1px solid #dfe4ec;background:#f5f7fb;width:38%;font-weight:600">'
        + TK.esc(row[0]) + '</td><td style="padding:5px 8px;border:1px solid #dfe4ec">'
        + TK.esc(row[1]) + '</td></tr>';
    });
    html += '</table><div style="font-weight:600;font-size:13px;margin:16px 0 8px">列联表</div>'
      + '<table style="border-collapse:collapse;font-size:12px"><thead><tr>'
      + '<th style="padding:6px 10px;border:1px solid #ccd3df;background:#eef2f8">分组</th>'
      + r.colnames.map((c) => '<th style="padding:6px 10px;border:1px solid #ccd3df;background:#eef2f8">'
        + TK.esc(c) + '</th>').join('')
      + '<th style="padding:6px 10px;border:1px solid #ccd3df;background:#eef2f8">合计</th></tr></thead><tbody>';
    r.table.forEach((row, i) => {
      html += '<tr><td style="padding:5px 10px;border:1px solid #dfe4ec;text-align:left">'
        + TK.esc(r.rownames[i]) + '</td>'
        + row.map((v) => '<td style="padding:5px 10px;border:1px solid #dfe4ec;text-align:right">' + v + '</td>').join('')
        + '<td style="padding:5px 10px;border:1px solid #dfe4ec;text-align:right;font-weight:600">'
        + r.rs[i] + '</td></tr>';
    });
    html += '<tr><td style="padding:5px 10px;border:1px solid #dfe4ec;font-weight:600">合计</td>'
      + r.cs.map((v) => '<td style="padding:5px 10px;border:1px solid #dfe4ec;text-align:right;font-weight:600">'
        + v + '</td>').join('')
      + '<td style="padding:5px 10px;border:1px solid #dfe4ec;text-align:right;font-weight:600">'
      + r.N + '</td></tr></tbody></table></div>';
    ui.setPlot(html);

    ui.setChips('<span class="chip">' + r.nr + ' × ' + r.nc + ' 表</span>'
      + '<span class="chip">N <b>' + r.N + '</b></span>'
      + '<span class="chip ok">双侧 P <b>' + fmtP(r.pTwo) + '</b></span>'
      + (r.is2x2 ? '<span class="chip">OR <b>' + (isFinite(r.or) ? r.or.toFixed(4) : '∞') + '</b></span>' : ''));
    ui.setStatus('超几何分布精确检验；' + (r.sig ? 'p<0.05，差异显著' : 'p≥0.05，差异不显著')
      + '；共枚举 ' + r.nTables + ' 张列联表。');
  }

  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.res = FEX.compute(S.rows);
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
    const msg = view.querySelector('#fx-msg');
    if (msg) msg.innerHTML = '<b>' + TK.esc(label) + '</b>：'       + (rows.length - 1) + ' 个分组 × '
      + Math.max(0, heads.length - 1) + ' 个分类变量；中间填非负整数计数。';
    const nameEl = view.querySelector('#fx-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/fisherexact/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（肺炎/非肺炎 × 阴性/阳性）');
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
  view.querySelector('#fx-pick').addEventListener('click', () => view.querySelector('#fx-drop').click());
  view.querySelector('#fx-demo').addEventListener('click', loadDemo);
  view.querySelector('#fx-run').addEventListener('click', run);
  view.querySelector('#fx-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先出表', true); return; }
    Tools.download('\ufeff' + FEX.toCsv(S.res), 'fisher_exact_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#fx-copy').addEventListener('click', async () => {
    if (!S.res) { Tools.toast('先出表', true); return; }
    try {
      await navigator.clipboard.writeText(FEX.toCsv(S.res));
      Tools.toast('表格已复制，可直接粘到 Excel / Word');
    } catch (e) { Tools.toast('复制失败，请用「导出表格」：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#fx-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#fx-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });

  (async function init() {
    renderGrid();
    await loadDemo();
  })();
};
