/* 分组火山图：差异结果表（名称/log2FC/p/分组/标签）→ 按分组着色的火山图 */
Pages.tool_volcanogroup = function (view, it) {
  const S = {
    data: null,
    cls: null,
    fig: 'chart',
    params: { pCut: 0.05, lfc: 1 },
    style: Object.assign({}, VG.DEFAULTS, { title: '', xLabel: '', yLabel: '' }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '点色=分组，显著区背景打底，只给显著的基因标名字',
  });

  const stage = view.querySelector('.tk-stage');
  stage.insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="vg-figs">'
    + '<button class="tk-figbtn on" data-fig="chart">火山图</button>'
    + '<button class="tk-figbtn" data-fig="table">数据表</button></div>');

  ui.pane('数据',
    '<div class="tk-drop" id="vg-drop">拖入 CSV / XLSX（名称、log2FC、p、分组、标签 0/1）</div>'
    + '<textarea class="tk-input tk-area" id="vg-1" spellcheck="false" '
    + 'style="height:170px;font-family:ui-monospace,Consolas,\'Courier New\',monospace;font-size:11.5px" '
    + 'placeholder="name&#9;log2FC&#9;pvalue&#9;group&#9;label&#10;gene1&#9;-1.44&#9;0.000001&#9;A&#9;0"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="vg-run">出图</button>'
    + '<button class="btn sm" id="vg-demo">示例数据</button>'
    + '<button class="btn sm" id="vg-csv">导出表格</button></div>'
    + '<div class="tk-table" id="vg-table" style="max-height:190px"></div>'
    + '<div class="tk-hint">五列顺序固定，不能调换。第 5 列填 1 表示要标名字，填 0 不标；'
    + '整列填 0 就是一张不带标注的图。</div>');

  ui.pane('参数',
    TK.field({ key: 'params.pCut', label: 'p值阈值', type: 'number', num: true, min: 1e-6, max: 1, step: 0.01 }, S.params.pCut)
    + TK.field({ key: 'params.lfc', label: 'LogFC阈值', type: 'number', num: true, min: 0, max: 10, step: 0.1 }, S.params.lfc)
    + TK.field({ key: 'style.labelAll', label: '标注不受阈值限制', type: 'switch' }, S.style.labelAll)
    + '<div class="tk-note">两个条件<b>同时满足</b>才算显著：|log2FC| ≥ 阈值 <b>且</b> p ≤ 阈值。'
    + '例如 log2FC = −1.5 但 p = 0.2，仍然算不显著、归入 Nonsignificant。<br>'
    + '「标注不受阈值限制」打开后，第 5 列填 1 的点即使未过阈值也会标名字'
    + '（点仍是灰色空心，只是多了名字）——适合想标"差一点没过线但有意义"的基因。</div>'
    + TK.field({ key: 'style.title', label: '标题', type: 'text' }, S.style.title)
    + TK.field({ key: 'style.xLabel', label: 'x轴标题', type: 'text', ph: '留空用第 2 列列名' }, S.style.xLabel)
    + TK.field({ key: 'style.yLabel', label: 'y轴标题', type: 'text', ph: '留空用 -log10+第 3 列列名' }, S.style.yLabel));

  ui.pane('样式',
    TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
    + TK.field({
      key: 'style.shape', label: '散点形状', type: 'select',
      options: [{ v: 'circle', t: '圆形' }, { v: 'square', t: '方形' }, { v: 'triangle', t: '三角形' }],
    }, S.style.shape)
    + TK.field({ key: 'style.pointR', label: '散点大小', type: 'range', min: 1.2, max: 8, step: 0.2 }, S.style.pointR)
    + TK.field({ key: 'style.pointStroke', label: '散点描边', type: 'switch' }, S.style.pointStroke)
    + '<div class="tk-sec">背景</div>'
    + TK.field({ key: 'style.bgShow', label: '显示背景', type: 'switch' }, S.style.bgShow)
    + '<div class="tk-row">'
    + TK.field({ key: 'style.bgLeft', label: '左侧颜色', type: 'color' }, S.style.bgLeft)
    + TK.field({ key: 'style.bgRight', label: '右侧颜色', type: 'color' }, S.style.bgRight)
    + '</div>'
    + TK.field({ key: 'style.bgAlpha', label: '背景透明度', type: 'range', min: 0.05, max: 1, step: 0.05 }, S.style.bgAlpha)
    + '<div class="tk-sec">标签与图例</div>'
    + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.labelSize)
    + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 460 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 400 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>与「火山图」的区别</b>：普通火山图吃表达矩阵、先做检验再画；'
    + '这张吃的是<b>已经算好的差异结果表</b>，多了一列「分组」，用来把点按功能类别/通路/簇染成不同颜色。'
    + '所以它适合"我已经有一张结果表，想按自己的分类再上一次色"。</p>'
    + '<p><b>显著判定</b>：|log2FC| ≥ LogFC 阈值 <b>且</b> p ≤ p 阈值，两条同时满足。'
    + '只满足一条的点仍画成灰色空心圆、并且<b>不显示标签</b>——给不显著的点加名字，'
    + '等于在图注里暗示它有意义，这是审稿人常抓的点。</p>'
    + '<p><b>背景色块不是装饰</b>：粉/米黄两块正好覆盖「下调显著区」和「上调显著区」，'
    + '边界就是两条阈值虚线。读者一眼能看出"点是不是真的落在显著区里"，'
    + '比单纯两条虚线更不容易误读。</p>'
    + '<p><b>标签防重叠</b>：默认只标第 5 列为 1 的点，文字带白色描边、'
    + '并做纵向顶开。如果标注基因都挤在同一片区域（常见于 log2FC 接近 1、p 接近 0.05 的那堆），'
    + '建议减少标注数量——标签糊成一片比不标更糟。</p>'
    + '<p><b>数据格式</b>：五列顺序固定，特殊符号（# % $ / ? 等）或含空格/逗号的名称，'
    + '请用 xlsx 上传，别走复制粘贴。</p>'
    + '</div>');

  function figTable() {
    const d = S.data;
    const rows = d.pts.filter((q) => q.sig).sort((a, b) => b.y - a.y)
      .concat(d.pts.filter((q) => !q.sig).slice(0, 40));
    return '<div class="tk-table" style="max-height:100%;overflow:auto"><table><thead><tr>'
      + '<th>名称</th><th>log2FC</th><th>p</th><th>−log10p</th><th>分组</th><th>显著</th></tr></thead><tbody>'
      + rows.map((q) => '<tr><td>' + TK.esc(q.name) + '</td>'
        + '<td>' + (q.fc >= 0 ? '+' : '') + q.fc.toFixed(2) + '</td>'
        + '<td>' + (q.p < 1e-4 ? q.p.toExponential(1) : q.p.toFixed(4)) + '</td>'
        + '<td>' + q.y.toFixed(2) + '</td><td>' + TK.esc(q.group) + '</td>'
        + '<td style="color:' + (q.sig ? '#C0392B' : '#8b94a5') + '">'
        + (q.sig ? (q.dir > 0 ? '上调' : '下调') : '—') + '</td></tr>').join('')
      + '</tbody></table></div>';
  }

  function paint() {
    if (!S.data) return;
    const c = VG.classify(S.data, S.params);
    S.cls = c;
    ui.setPlot(S.fig === 'table' ? figTable() : VG.render(S.data, c, S.style));

    const marked = S.data.pts.filter((q) => q.mark).length;
    const shown = S.data.pts.filter((q) => q.mark && (q.sig || S.style.labelAll)).length;
    ui.setChips('<span class="chip ok">点 <b>' + S.data.pts.length + '</b></span>'
      + '<span class="chip">分组 <b>' + S.data.groups.length + '</b></span>'
      + '<span class="chip">显著 <b>' + c.nSig + '</b></span>'
      + '<span class="chip">上调 <b>' + c.nUp + '</b></span>'
      + '<span class="chip">下调 <b>' + c.nDown + '</b></span>'
      + '<span class="chip">标注 <b>' + shown + '</b></span>');
    ui.setStatus('|log2FC| ≥ ' + S.params.lfc + ' 且 p ≤ ' + S.params.pCut + ' 判为显著（−log10p 线在 '
      + c.yCut.toFixed(2) + '）'
      + (marked > shown ? '；有 ' + (marked - shown) + ' 个标注基因因不显著未显示' : ''));

    const tbl = view.querySelector('#vg-table');
    if (tbl) {
      tbl.innerHTML = '<table><thead><tr><th>名称</th><th>log2FC</th><th>p</th><th>分组</th></tr></thead><tbody>'
        + S.data.pts.slice(0, 10).map((q) => '<tr><td>' + TK.esc(q.name) + '</td>'
          + '<td>' + q.fc.toFixed(2) + '</td><td>' + q.p.toExponential(1) + '</td>'
          + '<td>' + TK.esc(q.group) + '</td></tr>').join('')
        + '</tbody></table>';
    }
  }

  function run() {
    const txt = view.querySelector('#vg-1').value;
    if (!txt.trim()) { Tools.toast('先填数据', true); return; }
    try {
      S.data = VG.parse(Tools.parseCsv(txt));
      paint();
      if (S.data.skipped) Tools.toast('有 ' + S.data.skipped + ' 行数值读不出来，已跳过', true);
    } catch (err) {
      console.error(err);
      Tools.toast('解析失败：' + err.message, true);
    }
  }

  ui.bind(S, () => paint());

  view.querySelector('#vg-figs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-fig]');
    if (!b) return;
    S.fig = b.dataset.fig;
    view.querySelectorAll('#vg-figs .tk-figbtn').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.querySelector('#vg-run').addEventListener('click', run);
  view.querySelector('#vg-csv').addEventListener('click', () => {
    if (!S.data || !S.cls) return;
    Tools.download(VG.tableCsv(S.data, S.cls), 'volcano_group_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#vg-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#vg-drop'), '.csv,.tsv,.txt,.xlsx', async (f) => {
    try {
      const rows = await XLSXRead(f);
      view.querySelector('#vg-1').value = rows.map((r) => r.join('\t')).join('\n');
      run();
      Tools.toast('已载入 ' + (rows.length - 1) + ' 行');
    } catch (err) { Tools.toast('读取失败：' + err.message, true); }
  });

  ui.onExport(() => 'volcano_group_' + Tools.stamp());

  async function loadDemo() {
    try {
      const t = await (await fetch('/static/tools/volcanogroup/demo.csv')).text();
      const rows = Tools.parseCsv(t.replace(/^\ufeff/, '').trim());
      view.querySelector('#vg-1').value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  (async function init() { loadDemo(); })();
};
