/* GEO 探针注释（按平台 GPL）
 *
 * 只用到第一列探针 ID，后面的 logFC、P 值等原样保留并带出，
 * 所以差异分析结果表可以直接丢进来注释。
 * GPL85 = Affymetrix Rat Genome U34A，映射表见 static/tools/geoannt/anno_gpl85.js。
 */
'use strict';

Pages.tool_gplannt = function (view, it) {
  const S = {
    grid: null,
    map: GA.parseMap((function () { try { return ANNO_GPL85 || ''; } catch (e) { return ''; } })()),
    mapName: '内置 GPL85',
    res: null,
    params: { gpl: 'GPL85', dup: 'dot' },
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '按芯片平台注释，只吃第一列探针 ID，其余列原样保留',
  });

  const acts = document.getElementById('tk-actions');
  if (acts) acts.innerHTML = '<button class="btn sm" id="gp-csv">下载结果 CSV</button>';

  ui.pane('数据',
    '<div class="tk-drop" id="gp-file">拖入探针表：第一列 ID，其余列可为表达量或统计量</div>'
    + '<div class="tk-drop" id="gp-anno">可选：上传自定义注释表（探针 ID + Gene Symbol）</div>'
    + '<div class="tk-sec" id="gp-info"></div>'
    + '<div class="tk-note">内置注释覆盖整个 GPL85 平台（7,804 / 8,798 条探针有符号）；'
    + '换平台（如 GPL570、GPL96）请上传该平台的注释表。</div>');

  ui.pane('参数',
    TK.field({ key: 'params.gpl', label: '平台标识符', type: 'text' }, S.params.gpl)
    + TK.field({
      key: 'params.dup', label: 'Gene Symbol 去重', type: 'select',
      options: [
        { v: 'dot', t: "'.' 符号生成唯一值" },
        { v: 'mean', t: '取平均值' },
        { v: 'max', t: '取最大值' },
      ],
    }, S.params.dup)
    + '<div class="tk-note">本例输入是 limma 差异分析结果（含 P 值与 adj.P.Val），'
    + '建议用「点号」或「取最大值」；对 P 值求平均没有统计意义。检测到 P 值列时顶部会给提醒。</div>');

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>和 GSE 版的区别</b>：GSE 版按数据集号注释，需要知道平台与物种；'
    + 'GPL 版直接按平台号注释，不用管数据集，对输入也更宽松——只有第一列参与映射。</p>'
    + '<p><b>怎么找平台号</b>：GEO 数据集详情页的 Platforms 一栏，例如 GSE4745 用 GPL85。</p>'
    + '<p><b>注释来源</b>：Bioconductor <code>rgu34a.db 3.13.0</code>（9,513 条探针中 8,534 条有 Entrez）'
    + ' + NCBI Rattus_norvegicus.gene_info，最终 7,804 / 8,798（88.7%）可映射，共 5,132 个唯一基因。</p>'
    + '<p><b>去重选择</b>：差异分析结果表用点号法最安全，避免把不同探针的 P 值混在一起。</p>'
    + '</div>');

  if (!document.getElementById('gp-style')) {
    const st = document.createElement('style');
    st.id = 'gp-style';
    st.textContent = '#tk-plot .tk-table td{text-align:right;font-variant-numeric:tabular-nums}'
      + '#tk-plot .tk-table th{text-align:right}'
      + '#tk-plot .tk-table td:first-child,#tk-plot .tk-table th:first-child'
      + '{text-align:left;font-weight:600;position:sticky;left:0;background:#fff;z-index:1}';
    document.head.appendChild(st);
  }

  function hasPCol() {
    if (!S.grid) return false;
    return S.grid[0].slice(1).some(function (h) {
      return /^(p[._]?value|pval|padj|adj[._]?p|fdr|q[._]?value|b)$/i.test(String(h).trim());
    });
  }

  function paint() {
    if (!S.res) return;
    const r = S.res;
    const lim = Math.min(r.rows.length, 200);
    const body = [];
    for (let i = 0; i < lim; i++) {
      body.push('<tr>' + r.rows[i].map(function (v) {
        return i === 0 ? '<th>' + TK.esc(v) + '</th>' : '<td>' + TK.esc(v) + '</td>';
      }).join('') + '</tr>');
    }
    ui.setPlot('<div class="tk-table" style="max-height:100%;overflow:auto">'
      + '<table><thead>' + body[0] + '</thead><tbody>' + body.slice(1).join('') + '</tbody></table></div>');
    ui.setChips(
      '<span class="chip">探针 <b>' + r.probes + '</b></span>'
      + '<span class="chip ok">注释成功 <b>' + r.hit + '</b></span>'
      + '<span class="chip">唯一基因 <b>' + r.uniq + '</b></span>'
      + (r.miss ? '<span class="chip warn">删除未注释 <b>' + r.miss + '</b></span>' : '')
      + (hasPCol() && S.params.dup !== 'dot'
        ? '<span class="chip err">含 P 值列，当前去重会让统计量失真</span>' : '')
    );
    ui.setStatus(r.hit + ' 条探针 → ' + r.uniq + ' 个基因'
      + (r.dup ? '；' + r.dup + ' 个基因对应多个探针' : ''));
  }

  function compute() {
    if (!S.grid) { ui.setStatus('先载入探针表'); return; }
    try {
      S.res = GA.annotate(S.grid, S.map, { dup: S.params.dup });
      paint();
    } catch (err) {
      console.error(err);
      Tools.toast(err.message, true);
    }
  }

  ui.bind(S, function (path) {
    if (path === 'params.gpl' && S.params.gpl !== 'GPL85' && S.mapName.indexOf('内置') === 0) {
      ui.setStatus('当前仍使用内置 GPL85 映射；换平台请上传该平台的注释表');
    }
    compute();
  });

  view.querySelector('#gp-csv').addEventListener('click', function () {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(GA.toCsv(S.res.rows), 'gpl_annot_' + Tools.stamp() + '.csv');
  });

  Tools.dropzone(view.querySelector('#gp-file'), '.csv,.tsv,.txt,.xlsx', async function (file) {
    try {
      const rows = await XLSXRead(file);
      S.grid = TT.trimGrid(rows);
      if (!S.grid) { Tools.toast('表里没有数据', true); return; }
      compute();
      view.querySelector('#gp-info').innerHTML = '<b>已载入</b><div class="tk-kv">'
        + file.name + '：' + (S.grid.length - 1) + ' 行 × ' + S.grid[0].length + ' 列</div>'
        + '<div class="tk-kv">注释表：' + S.mapName + '（' + Object.keys(S.map).length + ' 条）</div>';
      Tools.toast('已载入 ' + file.name);
    } catch (err) {
      Tools.toast('读取失败：' + err.message, true);
    }
  });

  Tools.dropzone(view.querySelector('#gp-anno'), '.csv,.tsv,.txt,.xlsx', async function (file) {
    try {
      const rows = await XLSXRead(file);
      const got = GA.mapFromGrid(rows);
      if (!got.n) { Tools.toast('没解析到有效映射，需要两列：探针 + 符号', true); return; }
      S.map = got.map;
      S.mapName = file.name;
      compute();
      Tools.toast('已换用注释表 ' + file.name + '（' + got.n + ' 条）');
    } catch (err) {
      Tools.toast('读取失败：' + err.message, true);
    }
  });

  fetch('/static/tools/geoannt/demo_gpl85.csv', { cache: 'no-store' })
    .then(function (r) { return r.text(); })
    .then(function (txt) {
      S.grid = TT.trimGrid(Tools.parseCsv(txt));
      compute();
      const info = view.querySelector('#gp-info');
      if (info) {
        info.innerHTML = '<b>已载入示例</b><div class="tk-kv">'
          + (S.grid.length - 1) + ' 行 × ' + S.grid[0].length + ' 列（GPL85 差异分析结果前 60 行）</div>'
          + '<div class="tk-kv">注释表：' + S.mapName + '（' + Object.keys(S.map).length + ' 条）</div>';
      }
    })
    .catch(function () { ui.setStatus('示例没载入，请上传探针表'); });
};
