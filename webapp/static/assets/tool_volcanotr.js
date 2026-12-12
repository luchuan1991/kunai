/* 火山图（结果表版）：4 列 → 三色火山图（红上调/绿下调/灰不显著） */
Pages.tool_volcanotr = function (view, it) {
  const S = {
    data: null,
    cls: null,
    fig: 'chart',
    params: { pCut: 0.05, lfc: 1 },
    style: Object.assign({}, VTR.DEFAULTS, { title: '', xLabel: 'Log2FC', yLabel: '-Log10(p-value)' }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '4 列结果表：红上调、绿下调、灰不显著，显著区背景打底',
  });

  const stage = view.querySelector('.tk-stage');
  stage.insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="vt-figs">'
    + '<button class="tk-figbtn on" data-fig="chart">火山图</button>'
    + '<button class="tk-figbtn" data-fig="table">数据表</button></div>');

  ui.pane('数据',
    '<div class="tk-drop" id="vt-drop">拖入 CSV / XLSX（名称、log2FC、p、标签 0/1）</div>'
    + '<textarea class="tk-input tk-area" id="vt-1" spellcheck="false" '
    + 'style="height:170px;font-family:ui-monospace,Consolas,\'Courier New\',monospace;font-size:11.5px" '
    + 'placeholder="name&#9;log2FC&#9;pvalue&#9;label&#10;gene1&#9;-1.44&#9;0.000001&#9;0"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="vt-run">出图</button>'
    + '<button class="btn sm" id="vt-demo">示例数据</button>'
    + '<button class="btn sm" id="vt-csv">导出表格</button></div>'
    + '<div class="tk-table" id="vt-table" style="max-height:190px"></div>'
    + '<div class="tk-hint">四列顺序固定：名称、log2FC、p、标签。标签列填 1 才标名字，'
    + '整列 0 就是不带标注的图。第 2、3 列必须是数值，不能有空值或「-」。</div>');

  ui.pane('参数',
    TK.field({ key: 'params.pCut', label: '检验阈值', type: 'number', num: true, min: 1e-6, max: 1, step: 0.01 }, S.params.pCut)
    + TK.field({ key: 'params.lfc', label: 'Log2FC', type: 'number', num: true, min: 0, max: 10, step: 0.1 }, S.params.lfc)
    + TK.field({ key: 'style.labelAll', label: '标注不受阈值限制', type: 'switch' }, S.style.labelAll)
    + TK.field({ key: 'style.maxLabels', label: '最多标注 N 个（0=全部）', type: 'number', num: true, min: 0, max: 200, step: 5 }, S.style.maxLabels)
    + '<div class="tk-note">显著要求<b>两个条件同时满足</b>：|log2FC| ≥ 阈值 <b>且</b> p ≤ 阈值。'
    + 'log2FC = −1.5 但 p = 0.2 仍然算不显著。</div>'
    + TK.field({ key: 'style.title', label: '标题', type: 'text' }, S.style.title)
    + TK.field({ key: 'style.xLabel', label: 'x轴标题', type: 'text' }, S.style.xLabel)
    + TK.field({ key: 'style.yLabel', label: 'y轴标题', type: 'text' }, S.style.yLabel));

  ui.pane('样式',
    TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
    + TK.field({
      key: 'style.shape', label: '散点形状', type: 'select',
      options: [{ v: 'circle', t: '圆形' }, { v: 'square', t: '方形' }, { v: 'triangle', t: '三角形' }],
    }, S.style.shape)
    + TK.field({ key: 'style.pointR', label: '散点大小', type: 'range', min: 1.2, max: 8, step: 0.2 }, S.style.pointR)
    + TK.field({ key: 'style.pointStroke', label: '散点描边', type: 'switch' }, S.style.pointStroke)
    + '<div class="tk-sec">背景与配色</div>'
    + TK.field({ key: 'style.bgShow', label: '显示背景', type: 'switch' }, S.style.bgShow)
    + '<div class="tk-row">'
    + TK.field({ key: 'style.bgLeft', label: '左侧颜色', type: 'color' }, S.style.bgLeft)
    + TK.field({ key: 'style.bgRight', label: '右侧颜色', type: 'color' }, S.style.bgRight)
    + '</div>'
    + TK.field({ key: 'style.bgAlpha', label: '背景透明度', type: 'range', min: 0.05, max: 1, step: 0.05 }, S.style.bgAlpha)
    + '<div class="tk-row">'
    + TK.field({ key: 'style.colorUp', label: '上调色', type: 'color' }, S.style.colorUp)
    + TK.field({ key: 'style.colorDown', label: '下调色', type: 'color' }, S.style.colorDown)
    + '</div>'
    + TK.field({ key: 'style.colorNs', label: '不显著色', type: 'color' }, S.style.colorNs)
    + '<div class="tk-sec">标签与画布</div>'
    + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.labelSize)
    + TK.field({ key: 'style.showLegend', label: '图例', type: 'switch' }, S.style.showLegend)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>三块内容</b>：点的位置是「效应 + 证据」（x = log2FC，y = −log10 p）；'
    + '颜色是三种判定结果（红上调、绿下调、灰不显著）；左右两块半透明背景'
    + '正是「下调显著区」和「上调显著区」，边界就是阈值虚线——点落在色块外就说明没过线。</p>'
    + '<p><b>两个阈值必须同时满足</b>。p 很小但 |log2FC| 不到 1 的点仍是灰的；'
    + '|log2FC| 很大但 p > 0.05 的也是灰的。火山图的两个轴分别是"效应"和"证据"，'
    + '任一不达标都不该叫差异基因。</p>'
    + '<p><b>标签不要贪多</b>。名字多了必然重叠、引线拉得很长，反而看不清。'
    + '平台原话也是"基因名显示过多会重叠而显得比较杂乱"。建议用「最多标注 N 个」'
    + '控制在 10–15 个，按显著性自动挑。</p>'
    + '<p><b>数据格式</b>：第 2、3 列必须是数值。名称里有 # % $ / ? 等特殊符号、'
    + '或含空格/逗号的，请用 xlsx 上传，别走复制粘贴。</p>'
    + '<p><b>与「分组火山图」的区别</b>：那张多一列分组、按分组上色；这张只有三色判定结果。'
    + '两者的显著判定口径完全一致。</p>'
    + '</div>');

  function figTable() {
    const d = S.data;
    const rows = d.pts.filter((q) => q.sig).sort((a, b) => b.y - a.y)
      .concat(d.pts.filter((q) => !q.sig).slice(0, 40));
    return '<div class="tk-table" style="max-height:100%;overflow:auto"><table><thead><tr>'
      + '<th>名称</th><th>log2FC</th><th>p</th><th>−log10p</th><th>判定</th></tr></thead><tbody>'
      + rows.map((q) => '<tr><td>' + TK.esc(q.name) + '</td>'
        + '<td>' + (q.fc >= 0 ? '+' : '') + q.fc.toFixed(2) + '</td>'
        + '<td>' + (q.p < 1e-4 ? q.p.toExponential(1) : q.p.toFixed(4)) + '</td>'
        + '<td>' + q.y.toFixed(2) + '</td>'
        + '<td style="color:' + (q.sig ? (q.dir > 0 ? '#E8453C' : '#2E8B57') : '#8b94a5') + '">'
        + (q.sig ? (q.dir > 0 ? '上调' : '下调') : '不显著') + '</td></tr>').join('')
      + '</tbody></table></div>';
  }

  function paint() {
    if (!S.data) return;
    const c = VTR.classify(S.data, S.params);
    S.cls = c;
    ui.setPlot(S.fig === 'table' ? figTable() : VTR.render(S.data, c, S.style));

    const marked = S.data.pts.filter((q) => q.mark).length;
    let shown = S.data.pts.filter((q) => q.mark && (q.sig || S.style.labelAll)).length;
    const cap = Math.max(0, Number(S.style.maxLabels) || 0);
    if (cap && shown > cap) shown = cap;

    ui.setChips('<span class="chip ok">点 <b>' + S.data.pts.length + '</b></span>'
      + '<span class="chip">显著 <b>' + c.nSig + '</b></span>'
      + '<span class="chip">上调 <b>' + c.nUp + '</b></span>'
      + '<span class="chip">下调 <b>' + c.nDown + '</b></span>'
      + '<span class="chip">标注 <b>' + shown + '</b></span>');
    ui.setStatus('|log2FC| ≥ ' + S.params.lfc + ' 且 p ≤ ' + S.params.pCut
      + ' 判为显著（阈值线在 −log10p = ' + c.yCut.toFixed(2) + '）'
      + (marked > shown ? '；' + (marked - shown) + ' 个标记基因未显示'
        + (S.style.labelAll ? '（受「最多标注」限制）' : '（因不显著）') : ''));

    const tbl = view.querySelector('#vt-table');
    if (tbl) {
      tbl.innerHTML = '<table><thead><tr><th>名称</th><th>log2FC</th><th>p</th></tr></thead><tbody>'
        + S.data.pts.slice(0, 10).map((q) => '<tr><td>' + TK.esc(q.name) + '</td>'
          + '<td>' + q.fc.toFixed(2) + '</td><td>' + q.p.toExponential(1) + '</td></tr>').join('')
        + '</tbody></table>';
    }
  }

  function run() {
    const txt = view.querySelector('#vt-1').value;
    if (!txt.trim()) { Tools.toast('先填数据', true); return; }
    try {
      S.data = VTR.parse(Tools.parseCsv(txt));
      paint();
      if (S.data.skipped) Tools.toast('有 ' + S.data.skipped + ' 行数值读不出来，已跳过', true);
    } catch (err) {
      console.error(err);
      Tools.toast('解析失败：' + err.message, true);
    }
  }

  ui.bind(S, () => paint());

  view.querySelector('#vt-figs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-fig]');
    if (!b) return;
    S.fig = b.dataset.fig;
    view.querySelectorAll('#vt-figs .tk-figbtn').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.querySelector('#vt-run').addEventListener('click', run);
  view.querySelector('#vt-csv').addEventListener('click', () => {
    if (!S.data || !S.cls) return;
    Tools.download(VTR.tableCsv(S.data, S.cls), 'volcano_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#vt-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#vt-drop'), '.csv,.tsv,.txt,.xlsx', async (f) => {
    try {
      const rows = await XLSXRead(f);
      view.querySelector('#vt-1').value = rows.map((r) => r.join('\t')).join('\n');
      run();
      Tools.toast('已载入 ' + (rows.length - 1) + ' 行');
    } catch (err) { Tools.toast('读取失败：' + err.message, true); }
  });

  ui.onExport(() => 'volcano_' + Tools.stamp());

  async function loadDemo() {
    try {
      const t = await (await fetch('/static/tools/volcanotr/demo.csv')).text();
      const rows = Tools.parseCsv(t.replace(/^\ufeff/, '').trim());
      view.querySelector('#vt-1').value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  (async function init() { loadDemo(); })();
};
