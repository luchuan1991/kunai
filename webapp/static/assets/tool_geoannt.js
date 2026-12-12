/* GEO 探针注释（按数据集 GSE）
 *
 * 数据集本身就是「探针 × 样本」的表达矩阵，注释依据是它的芯片平台。
 * GSE80178 → GPL16686（HuGene-2.0-st），映射表见 static/tools/geoannt/anno_gpl16686.js。
 */
'use strict';

Pages.tool_geoannt = function (view, it) {
  const S = {
    grid: null,
    map: GA.parseMap((function () { try { return ANNO_GPL16686 || ''; } catch (e) { return ''; } })()),
    mapName: '内置 GPL16686',
    res: null,
    params: { gse: 'GSE80178', species: 'human', dup: 'dot' },
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '把探针矩阵换成基因符号矩阵，未注释的探针删除',
  });

  const acts = document.getElementById('tk-actions');
  if (acts) acts.innerHTML = '<button class="btn sm" id="ga-csv">下载结果 CSV</button>';

  ui.pane('数据',
    '<div class="tk-drop" id="ga-file">拖入表达矩阵：第一列探针 ID，其余列为样本</div>'
    + '<div class="tk-drop" id="ga-anno">可选：上传自定义注释表（探针 ID + Gene Symbol）</div>'
    + '<div class="tk-sec" id="ga-info"></div>'
    + '<div class="tk-note">内置注释只覆盖 GSE80178 的 GPL16686；换平台请上传该 GPL 的注释表，'
    + '两列即可（第一列探针、第二列符号），无表头也能识别。</div>');

  ui.pane('参数',
    TK.field({ key: 'params.gse', label: 'GSE 标识符', type: 'text' }, S.params.gse)
    + TK.field({
      key: 'params.species', label: '物种', type: 'select',
      options: [
        { v: 'human', t: '人（Homo sapiens）' },
        { v: 'mouse', t: '小鼠（Mus musculus）' },
        { v: 'rat', t: '大鼠（Rattus norvegicus）' },
      ],
    }, S.params.species)
    + TK.field({
      key: 'params.dup', label: 'Gene Symbol 去重', type: 'select',
      options: [
        { v: 'dot', t: "'.' 符号生成唯一值" },
        { v: 'mean', t: '取平均值' },
        { v: 'max', t: '取最大值' },
      ],
    }, S.params.dup)
    + '<div class="tk-note">点号法保留全部信息；若输入是差异分析结果（含 P 值），'
    + '不要用平均值合并，P 值求平均没有统计意义。</div>');

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>为什么要注释</b>：芯片输出的是探针 ID（如 16650001），平台之间互不相认；'
    + '换成 Gene Symbol 才能跨数据集合并、做 GO/KEGG/GSEA 富集。</p>'
    + '<p><b>注释来源</b>：Bioconductor <code>hugene20sttranscriptcluster.db 8.8.0</code>'
    + '（GPL16686 官方 ChipDb）+ NCBI gene_info 的 Entrez→Symbol 转换。</p>'
    + '<p><b>准确性</b>：用 GSE80178 作者提供的 4,131 条 Gene Symbol 交叉核对，'
    + '3,269 条完全一致（79.2%），差异主要来自 HGNC 更名（ACPP→ACP3、AGPAT9→GPAT3）。</p>'
    + '<p><b>注释率</b>：这份数据的 8,997 个探针中 3,412 个能映射到符号，'
    + '其余是未注释的转录本簇，被删除属正常现象。</p>'
    + '</div>');

  if (!document.getElementById('ga-style')) {
    const st = document.createElement('style');
    st.id = 'ga-style';
    st.textContent = '#tk-plot .tk-table td{text-align:right;font-variant-numeric:tabular-nums}'
      + '#tk-plot .tk-table th{text-align:right}'
      + '#tk-plot .tk-table td:first-child,#tk-plot .tk-table th:first-child'
      + '{text-align:left;font-weight:600;position:sticky;left:0;background:#fff;z-index:1}';
    document.head.appendChild(st);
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
      + (r.rows.length > lim ? '<span class="chip">预览前 ' + lim + ' 行</span>' : '')
    );
    ui.setStatus(r.hit + ' 条探针 → ' + r.uniq + ' 个基因'
      + (r.dup ? '；' + r.dup + ' 个基因对应多个探针，按「'
        + ({ dot: '加点号', mean: '平均值', max: '最大值' }[S.params.dup]) + '」处理' : ''));
  }

  function compute() {
    if (!S.grid) { ui.setStatus('先载入表达矩阵'); return; }
    try {
      S.res = GA.annotate(S.grid, S.map, { dup: S.params.dup });
      paint();
    } catch (err) {
      console.error(err);
      Tools.toast(err.message, true);
    }
  }

  ui.bind(S, function (path) {
    if (path === 'params.species' && S.params.species !== 'human' && S.mapName.indexOf('内置') === 0) {
      Tools.toast('内置注释只含人 GPL16686，小鼠/大鼠请上传对应平台的注释表');
    }
    if (path === 'params.gse' && S.params.gse !== 'GSE80178' && S.mapName.indexOf('内置') === 0) {
      ui.setStatus('当前仍使用内置 GPL16686 映射；换数据集请确认平台，必要时上传注释表');
    }
    compute();
  });

  view.querySelector('#ga-csv').addEventListener('click', function () {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(GA.toCsv(S.res.rows), 'geo_annot_' + Tools.stamp() + '.csv');
  });

  Tools.dropzone(view.querySelector('#ga-file'), '.csv,.tsv,.txt,.xlsx', async function (file) {
    try {
      const rows = await XLSXRead(file);
      S.grid = TT.trimGrid(rows);
      if (!S.grid) { Tools.toast('表里没有数据', true); return; }
      compute();
      view.querySelector('#ga-info').innerHTML = '<b>已载入</b><div class="tk-kv">'
        + file.name + '：' + (S.grid.length - 1) + ' 探针 × ' + (S.grid[0].length - 1) + ' 样本</div>'
        + '<div class="tk-kv">注释表：' + S.mapName + '（' + Object.keys(S.map).length + ' 条）</div>';
      Tools.toast('已载入 ' + file.name);
    } catch (err) {
      Tools.toast('读取失败：' + err.message, true);
    }
  });

  Tools.dropzone(view.querySelector('#ga-anno'), '.csv,.tsv,.txt,.xlsx', async function (file) {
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

  fetch('/static/tools/geoannt/demo_expr.csv', { cache: 'no-store' })
    .then(function (r) { return r.text(); })
    .then(function (txt) {
      S.grid = TT.trimGrid(Tools.parseCsv(txt));
      compute();
      const info = view.querySelector('#ga-info');
      if (info) {
        info.innerHTML = '<b>已载入示例</b><div class="tk-kv">'
          + (S.grid.length - 1) + ' 探针 × ' + (S.grid[0].length - 1) + ' 样本（GSE80178 前 120 行）</div>'
          + '<div class="tk-kv">注释表：' + S.mapName + '（' + Object.keys(S.map).length + ' 条）</div>';
      }
    })
    .catch(function () { ui.setStatus('示例没载入，请上传表达矩阵'); });
};
