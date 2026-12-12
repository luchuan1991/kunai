/* 多组火山图：cluster 分带，y = log2FC，红上调/蓝下调/灰不显著 */
Pages.tool_volcanocluster = function (view, it) {
  const S = {
    data: null,
    cls: null,
    fig: 'chart',
    params: { pCut: 0.05, lfc: 1 },
    style: Object.assign({}, VC.DEFAULTS, { title: '', yLabel: 'log2(FoldChange)' }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '每条带是一个分组（cluster），纵向是 log2FC，红上调 / 蓝下调',
  });

  const stage = view.querySelector('.tk-stage');
  stage.insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="vc-figs">'
    + '<button class="tk-figbtn on" data-fig="chart">多组火山图</button>'
    + '<button class="tk-figbtn" data-fig="table">分组小结</button></div>');

  ui.pane('数据',
    '<div class="tk-drop" id="vc-drop">拖入 CSV / XLSX（名称、log2FC、p、cluster、标签 0/1）</div>'
    + '<textarea class="tk-input tk-area" id="vc-1" spellcheck="false" '
    + 'style="height:165px;font-family:ui-monospace,Consolas,\'Courier New\',monospace;font-size:11px" '
    + 'placeholder="name&#9;log2FC&#9;pvalue&#9;cluster&#9;label&#10;Kctd15&#9;1.71&#9;2.8e-5&#9;brain&#9;1"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="vc-run">出图</button>'
    + '<button class="btn sm" id="vc-demo">示例数据</button>'
    + '<button class="btn sm" id="vc-csv">导出表格</button></div>'
    + '<div class="tk-table" id="vc-table" style="max-height:180px"></div>'
    + '<div class="tk-hint">五列顺序固定：名称、log2FC、p、cluster、标签。'
    + 'cluster 的先后顺序决定横轴从左到右的排列。</div>');

  ui.pane('参数',
    TK.field({ key: 'params.pCut', label: '检验阈值', type: 'number', num: true, min: 1e-6, max: 1, step: 0.01 }, S.params.pCut)
    + TK.field({ key: 'params.lfc', label: 'log2fc', type: 'number', num: true, min: 0, max: 10, step: 0.1 }, S.params.lfc)
    + TK.field({ key: 'style.labelAll', label: '标注不受阈值限制', type: 'switch' }, S.style.labelAll)
    + '<div class="tk-note">两个条件<b>同时满足</b>才算显著：|log2FC| ≥ 阈值 <b>且</b> p ≤ 阈值。'
    + '不显著的点不标名字。</div>'
    + TK.field({ key: 'style.title', label: '标题', type: 'text' }, S.style.title)
    + TK.field({ key: 'style.yLabel', label: 'y轴标题', type: 'text' }, S.style.yLabel));

  ui.pane('样式',
    TK.field({ key: 'style.pointR', label: '散点大小', type: 'range', min: 0.8, max: 5, step: 0.1 }, S.style.pointR)
    + TK.field({ key: 'style.pointAlpha', label: '散点透明度', type: 'range', min: 0.2, max: 1, step: 0.05 }, S.style.pointAlpha)
    + TK.field({ key: 'style.bandGap', label: '带间距', type: 'range', min: 0, max: 0.6, step: 0.02 }, S.style.bandGap)
    + TK.field({ key: 'style.bandFill', label: '交替底色', type: 'color' }, S.style.bandFill)
    + TK.field({ key: 'style.zeroLine', label: '零线', type: 'switch' }, S.style.zeroLine)
    + '<div class="tk-sec">配色</div>'
    + '<div class="tk-row">'
    + TK.field({ key: 'style.colorUp', label: '上调色', type: 'color' }, S.style.colorUp)
    + TK.field({ key: 'style.colorDown', label: '下调色', type: 'color' }, S.style.colorDown)
    + '</div>'
    + TK.field({ key: 'style.colorNs', label: '不显著色', type: 'color' }, S.style.colorNs)
    + '<div class="tk-sec">标签与画布</div>'
    + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.labelSize)
    + TK.field({ key: 'style.tickSize', label: '刻度和组名字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.tickSize)
    + TK.field({ key: 'style.showLegend', label: '图例', type: 'switch' }, S.style.showLegend)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 480 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 380 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>它和普通火山图不是一回事</b>。普通火山图的横轴是 log2FC、纵轴是 −log10(p)；'
    + '这张的<b>横轴是分组（cluster）</b>，纵轴是 log2FC，p 只用来判定颜色。'
    + '所以它能在一张图里横向比较「同一个蛋白在不同组织/条件下的变化」。</p>'
    + '<p><b>为什么叫"多组"</b>：常规做法是每个比较画一张火山图再拼起来，'
    + '阈值和配色容易不一致；这张把多个比较并排放在同一坐标系里，阈值统一、颜色统一，'
    + '组间对比一眼可见。</p>'
    + '<p><b>点为什么是横着散开的</b>：同一簇内的点纵向位置就是它的 log2FC，'
    + '横向是固定种子的抖动（只是避免重叠，<b>不携带任何信息</b>）。'
    + '抖动位置用哈希固定，所以每次出图、导出前后都是同一位置。</p>'
    + '<p><b>读图重点不是"点多不多"，而是分布的偏移方向</b>。'
    + '某条带的蓝点整体沉在 0 以下，说明这个分组里下调特征占主导；'
    + '红蓝都少、灰点为主，说明这个分组几乎没有差异。</p>'
    + '<p><b>标签</b>：默认只标显著的，且按簇分开排、互相顶开。'
    + '标签多了会盖住点，建议只标每个簇里最想讲的 1–3 个。</p>'
    + '</div>');

  function figTable() {
    const sum = VC.summarize(S.data);
    return '<div class="tk-table" style="max-height:100%;overflow:auto"><table><thead><tr>'
      + '<th>cluster</th><th>总数</th><th>上调</th><th>下调</th><th>无差异</th><th>下调占比</th></tr></thead><tbody>'
      + sum.map((x) => {
        const pct = x.n ? (x.down / x.n * 100) : 0;
        return '<tr><td style="font-weight:600">' + TK.esc(x.cluster) + '</td><td>' + x.n + '</td>'
          + '<td style="color:#E64B35">' + x.up + '</td>'
          + '<td style="color:#2E86AB">' + x.down + '</td>'
          + '<td>' + (x.n - x.up - x.down) + '</td>'
          + '<td>' + pct.toFixed(0) + '%</td></tr>';
      }).join('')
      + '</tbody></table></div>';
  }

  function paint() {
    if (!S.data) return;
    const c = VC.classify(S.data, S.params);
    S.cls = c;
    ui.setPlot(S.fig === 'table' ? figTable() : VC.render(S.data, c, S.style));

    const marked = S.data.pts.filter((q) => q.mark).length;
    const shown = S.data.pts.filter((q) => q.mark && (q.sig || S.style.labelAll)).length;
    ui.setChips('<span class="chip ok">点 <b>' + S.data.pts.length + '</b></span>'
      + '<span class="chip">分组 <b>' + S.data.clusters.length + '</b></span>'
      + '<span class="chip">显著 <b>' + c.nSig + '</b></span>'
      + '<span class="chip">上调 <b>' + c.nUp + '</b></span>'
      + '<span class="chip">下调 <b>' + c.nDown + '</b></span>'
      + '<span class="chip">标注 <b>' + shown + '</b></span>');
    ui.setStatus('|log2FC| ≥ ' + S.params.lfc + ' 且 p ≤ ' + S.params.pCut + ' 判为显著'
      + (marked > shown ? '；' + (marked - shown) + ' 个标注基因因不显著未显示' : ''));

    const tbl = view.querySelector('#vc-table');
    if (tbl) {
      const sum = VC.summarize(S.data);
      tbl.innerHTML = '<table><thead><tr><th>cluster</th><th>总数</th><th>上调</th><th>下调</th></tr></thead><tbody>'
        + sum.map((x) => '<tr><td>' + TK.esc(x.cluster) + '</td><td>' + x.n + '</td>'
          + '<td>' + x.up + '</td><td>' + x.down + '</td></tr>').join('')
        + '</tbody></table>';
    }
  }

  function run() {
    const txt = view.querySelector('#vc-1').value;
    if (!txt.trim()) { Tools.toast('先填数据', true); return; }
    try {
      S.data = VC.parse(Tools.parseCsv(txt));
      paint();
      if (S.data.skipped) Tools.toast('有 ' + S.data.skipped + ' 行读不出来，已跳过', true);
    } catch (err) {
      console.error(err);
      Tools.toast('解析失败：' + err.message, true);
    }
  }

  ui.bind(S, () => paint());

  view.querySelector('#vc-figs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-fig]');
    if (!b) return;
    S.fig = b.dataset.fig;
    view.querySelectorAll('#vc-figs .tk-figbtn').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.querySelector('#vc-run').addEventListener('click', run);
  view.querySelector('#vc-csv').addEventListener('click', () => {
    if (!S.data || !S.cls) return;
    Tools.download(VC.tableCsv(S.data, S.cls), 'volcano_cluster_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#vc-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#vc-drop'), '.csv,.tsv,.txt,.xlsx', async (f) => {
    try {
      const rows = await XLSXRead(f);
      view.querySelector('#vc-1').value = rows.map((r) => r.join('\t')).join('\n');
      run();
      Tools.toast('已载入 ' + (rows.length - 1) + ' 行');
    } catch (err) { Tools.toast('读取失败：' + err.message, true); }
  });

  ui.onExport(() => 'volcano_cluster_' + Tools.stamp());

  async function loadDemo() {
    try {
      const t = await (await fetch('/static/tools/volcanocluster/demo.csv')).text();
      const rows = Tools.parseCsv(t.replace(/^\ufeff/, '').trim());
      view.querySelector('#vc-1').value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  (async function init() { loadDemo(); })();
};
