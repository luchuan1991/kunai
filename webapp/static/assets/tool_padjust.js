/* P 值校正（页面版）
 *
 * 八种方法与 R p.adjust() 逐位一致，算法在 static/tools/padjust/padjust_core.js。
 * 顶部实时对比「校正前 / 校正后」有多少个显著，直接体现多重比较的代价。
 */
'use strict';

Pages.tool_padjust = function (view, it) {
  const S = {
    pvals: [],
    res: null,
    params: { method: 'BH', alpha: '0.05', compare: false },
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '八种校正方法与 R p.adjust() 一致，含显著数前后对比',
  });

  const acts = document.getElementById('tk-actions');
  if (acts) acts.innerHTML = '<button class="btn sm" id="pa-csv">下载结果 CSV</button>';

  ui.pane('数据',
    '<div class="tk-drop" id="pa-file">拖入 CSV / XLSX：第一列为 p 值（需含表头 p_val）</div>'
    + '<div class="tk-sec" id="pa-info"></div>'
    + '<div class="tk-note">p 值必须是 0–1 之间；为 0 或极小值（如 1e-200）时校正后仍可能极小，这是正常的。</div>');

  ui.pane('参数',
    TK.field({
      key: 'params.method', label: '校正方法', type: 'select',
      options: [
        { v: 'BH', t: 'BH（FDR，最常用）' },
        { v: 'bonferroni', t: 'bonferroni' },
        { v: 'holm', t: 'holm' },
        { v: 'hochberg', t: 'hochberg' },
        { v: 'hommel', t: 'hommel' },
        { v: 'BY', t: 'BY（Benjamini-Yekutieli）' },
        { v: 'fdr', t: 'fdr（等同 BH）' },
        { v: 'none', t: 'none（不校正）' },
      ],
    }, S.params.method)
    + TK.field({
      key: 'params.alpha', label: '显著性水平 α', type: 'select',
      options: [{ v: '0.05', t: '0.05' }, { v: '0.01', t: '0.01' }, { v: '0.10', t: '0.10' }, { v: '0.001', t: '0.001' }],
    }, S.params.alpha)
    + TK.field({ key: 'params.compare', label: '对比全部方法（7 列）', type: 'switch' }, S.params.compare)
    + '<div class="tk-note">BH 控假发现率，差异表达的事实标准；bonferroni 控 FWER，最保守，'
    + '适合少量关键假设（GWAS、临床终点）。</div>');

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>为什么必须校正</b>：一次做 m 次检验，只要有一次 p&lt;0.05 就宣称发现，'
    + '假阳性率会累积到 1−0.95<sup>m</sup>；m=20 时已接近 64%。</p>'
    + '<p><b>算法来源</b>：本页严格对照 R <code>p.adjust()</code>（含 hommel 的 O(n²) 原始算法），'
    + '并用 Python statsmodels 0.15.0 交叉验证本例 205 个 p 值，'
    + 'bonferroni / holm / hommel / BH / BY 相对误差均 &lt; 1e-15。</p>'
    + '<p><b>注意</b>：hommel 复杂度高，几万个检验会明显变慢；校正只解决多重比较，'
    + '不能替代效应量、样本量与生物学合理性判断。</p>'
    + '</div>');

  if (!document.getElementById('pa-style')) {
    const st = document.createElement('style');
    st.id = 'pa-style';
    st.textContent = '#tk-plot .tk-table td{text-align:right;font-variant-numeric:tabular-nums}'
      + '#tk-plot .tk-table th{text-align:right}'
      + '#tk-plot .tk-table td:first-child,#tk-plot .tk-table th:first-child'
      + '{text-align:left;font-weight:600;position:sticky;left:0;background:#fff;z-index:1}'
      + '#tk-plot .tk-table td.sig{text-align:center;font-weight:700;color:#c0392b}'
      + '#tk-plot .tk-table td.ns{text-align:center;color:#9aa4b8}';
    document.head.appendChild(st);
  }

  const COMPARE = ['bonferroni', 'holm', 'hochberg', 'hommel', 'BY', 'BH'];

  function compute() {
    if (!S.pvals.length) { ui.setStatus('先载入 p 值'); return; }
    const alpha = Number(S.params.alpha) || 0.05;
    const adj = PA.adjust(S.pvals, S.params.method);
    const sigBefore = S.pvals.filter(function (v) { return v < alpha; }).length;
    const sigAfter = adj.filter(function (v) { return v < alpha; }).length;

    const head = ['p_val'];
    const cols = [];
    if (S.params.compare) {
      COMPARE.forEach(function (m) {
        cols.push(PA.adjust(S.pvals, m));
        head.push(m === 'BH' ? 'BH(fdr)' : m);
      });
    } else {
      cols.push(adj);
      head.push('p.adjust (' + S.params.method + ')');
    }
    head.push('显著(<' + alpha + ')');

    const rows = [head];
    for (let i = 0; i < S.pvals.length; i++) {
      const line = [PA.fmt(S.pvals[i])];
      cols.forEach(function (c) { line.push(PA.fmt(c[i])); });
      line.push(PA.star(adj[i], alpha));
      rows.push(line);
    }
    S.res = { rows: rows, adj: adj, sigBefore: sigBefore, sigAfter: sigAfter, alpha: alpha };

    const lim = Math.min(rows.length, 200);
    const body = [];
    for (let i = 0; i < lim; i++) {
      body.push('<tr>' + rows[i].map(function (v, c) {
        if (i === 0) return '<th>' + TK.esc(v) + '</th>';
        if (c === rows[i].length - 1) {
          return '<td class="' + (v === 'ns' ? 'ns' : 'sig') + '">' + TK.esc(v) + '</td>';
        }
        return '<td>' + TK.esc(v) + '</td>';
      }).join('') + '</tr>');
    }
    ui.setPlot('<div class="tk-table" style="max-height:100%;overflow:auto">'
      + '<table><thead>' + body[0] + '</thead><tbody>' + body.slice(1).join('') + '</tbody></table></div>');

    const cut = sigBefore - sigAfter;
    ui.setChips(
      '<span class="chip">检验数 <b>' + S.pvals.length + '</b></span>'
      + '<span class="chip">' + PA.LABEL[S.params.method] + '</span>'
      + '<span class="chip">校正前显著 <b>' + sigBefore + '</b></span>'
      + '<span class="chip ok">校正后显著 <b>' + sigAfter + '</b></span>'
      + (cut > 0 ? '<span class="chip warn">剔除 ' + cut + ' 个原本"显著"的检验</span>' : '')
    );
    ui.setStatus(PA.LABEL[S.params.method] + '：' + S.pvals.length + ' 个 p 值，显著 '
      + sigBefore + ' → ' + sigAfter + '（α = ' + alpha + '）');
  }

  function setP(arr, name) {
    const clean = arr.map(Number).filter(function (v) { return isFinite(v) && v >= 0 && v <= 1; });
    if (!clean.length) { Tools.toast('没解析到 0–1 之间的 p 值', true); return; }
    S.pvals = clean;
    compute();
    const info = view.querySelector('#pa-info');
    if (info) {
      info.innerHTML = '<b>已载入</b><div class="tk-kv">' + TK.esc(name)
        + '：' + clean.length + ' 个 p 值，最小 ' + PA.fmt(Math.min.apply(null, clean)) + '</div>';
    }
  }

  ui.bind(S, function () {
    if (S.params.method === 'hommel' && S.pvals.length > 8000) {
      Tools.toast('hommel 复杂度 O(n²)，检验数较多时会慢，请稍候');
    }
    compute();
  });

  view.querySelector('#pa-csv').addEventListener('click', function () {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(PA.toCsv(S.res.rows), 'padjust_' + S.params.method + '_' + Tools.stamp() + '.csv');
  });

  Tools.dropzone(view.querySelector('#pa-file'), '.csv,.tsv,.txt,.xlsx', async function (file) {
    try {
      const rows = await XLSXRead(file);
      const vals = [];
      rows.forEach(function (r, i) {
        const cell = String((r && r[0]) == null ? '' : (r[0] || ''));
        if (i === 0 && !isFinite(parseFloat(cell))) return;
        if (cell.trim() !== '') vals.push(cell);
      });
      setP(vals, file.name);
      Tools.toast('已载入 ' + file.name);
    } catch (err) {
      Tools.toast('读取失败：' + err.message, true);
    }
  });

  fetch('/static/tools/padjust/demo_p.csv', { cache: 'no-store' })
    .then(function (r) { return r.text(); })
    .then(function (txt) {
      const rows = Tools.parseCsv(txt);
      const vals = rows.slice(1).map(function (r) { return r[0]; });
      setP(vals, '示例（205 个 p 值）');
    })
    .catch(function () { ui.setStatus('示例没载入，请上传 p 值表'); });
};
