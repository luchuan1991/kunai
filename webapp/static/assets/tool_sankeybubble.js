/* 桑基气泡图：5 列表（通路 / Rich factor / P / 基因或代谢物（/ 分隔）/ 数量）→ 桑基 + 气泡联动 */
Pages.tool_sankeybubble = function (view, it) {
  const S = {
    data: null, fig: 'chart',
    style: Object.assign({}, SB.DEFAULTS, { title: '', width: 760, height: 820 }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '左边「基因/代谢物 → 通路」桑基，右边同一条 y 上叠气泡（x=Rich factor、大小=数量、颜色=P）',
  });

  const stage = view.querySelector('.tk-stage');
  stage.insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="sb-figs">'
    + '<button class="tk-figbtn on" data-fig="chart">桑基气泡图</button>'
    + '<button class="tk-figbtn" data-fig="table">数据表</button></div>');

  ui.pane('数据',
    '<div class="tk-drop" id="sb-drop">拖入 CSV / XLSX（5 列：通路、Rich factor、P、基因列表、数量）</div>'
    + '<textarea class="tk-input tk-area" id="sb-1" spellcheck="false" style="height:150px" '
    + 'placeholder="pathNames&#9;Hit Ratio&#9;Pvalue&#9;metabolites&#9;count&#10;'
    + 'Glycerophospholipid metabolism&#9;2.398&#9;0.222&#9;Choline/Acetylcholine/...&#9;8"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="sb-run">出图</button>'
    + '<button class="btn sm" id="sb-demo">示例数据</button>'
    + '<button class="btn sm" id="sb-csv">导出表格</button></div>'
    + '<div class="tk-table" id="sb-table" style="max-height:220px"></div>'
    + '<div class="tk-hint">第 4 列用「/」分隔多个基因或代谢物；第 5 列可留空（自动按第 4 列个数算）。'
    + '粘贴请用 <b>Tab</b> 分隔——通路名里带逗号时，逗号会被当成列分隔符，只能用 Excel 上传。</div>');

  ui.pane('样式',
    TK.field({ key: 'style.title', label: '标题', type: 'text' }, S.style.title)
    + TK.field({ key: 'style.xLabel', label: 'X 轴标题', type: 'text' }, S.style.xLabel)
    + TK.field({ key: 'style.pLabel', label: 'P 图例标题', type: 'text' }, S.style.pLabel)
    + TK.field({ key: 'style.countLabel', label: '数量图例标题', type: 'text' }, S.style.countLabel)
    + TK.field({ key: 'style.labelSize', label: '字号', type: 'range', min: 7, max: 14, step: 0.5 }, S.style.labelSize)
    + TK.field({ key: 'style.truncate', label: '通路名截断', type: 'range', min: 12, max: 60, step: 2 }, S.style.truncate)
    + TK.field({ key: 'style.nodeW', label: '节点条宽度', type: 'range', min: 4, max: 20, step: 1 }, S.style.nodeW)
    + TK.field({ key: 'style.linkOpacity', label: '连线透明度', type: 'range', min: 0.2, max: 1, step: 0.05 }, S.style.linkOpacity)
    + TK.field({ key: 'style.pointMin', label: '气泡最小半径', type: 'range', min: 2, max: 8, step: 0.5 }, S.style.pointMin)
    + TK.field({ key: 'style.pointMax', label: '气泡最大半径', type: 'range', min: 6, max: 26, step: 0.5 }, S.style.pointMax)
    + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 620 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 420 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>图怎么读</b>：左侧每个小方块是一个基因/代谢物，右侧彩色条是一条通路，中间连线表示「它属于这条通路」。'
    + '右边气泡与该通路条同高：横坐标是 Rich factor（第 2 列），气泡大小是富集到的数量（第 5 列），'
    + '颜色是 P 值（第 3 列，越显著越紫）。</p>'
    + '<p><b>输入列序固定</b>：通路ID / GeneRatio 或 Impact / P 值或 Q 值 / 基因列表（用「/」分隔）/ 数量。'
    + '第 5 列留空时按第 4 列的个数算。</p>'
    + '<p><b>粘贴 vs 上传</b>：通路名带逗号（如 <i>Alanine, aspartate and glutamate metabolism</i>）时，'
    + '逗号分隔会把一行拆成多列、整行丢失——这种情况只能用 Excel 上传，或改用 Tab 分隔粘贴。</p>'
    + '<p><b>行高由数量决定</b>：数量越大，该通路的条带越高、分到的基因格越高。'
    + '如果数量与基因个数不一致（例如 count=9 但列了 10 个基因），按两者较大者排布，气泡仍用 count。</p>'
    + '<p><b>出图比例不协调时</b>：先加高（行数多时每行会被压扁）或加宽（通路名长时会被截断），'
    + '再调字号与截断长度；导出 PNG/PDF 按设置尺寸的 2 倍栅格，是正常阅读尺寸。</p>'
    + '</div>');

  function paint() {
    if (!S.data) return;
    if (S.fig === 'table') {
      ui.setPlot('<div class="tk-table" style="max-height:100%;overflow:auto">'
        + '<table><thead><tr><th>通路</th><th>Rich factor</th><th>P</th><th>数量</th><th>基因/代谢物</th></tr></thead><tbody>'
        + S.data.map((r) => '<tr><td style="white-space:normal;min-width:200px">' + TK.esc(r.path) + '</td>'
          + '<td>' + r.ratio.toFixed(3) + '</td><td>' + r.p + '</td><td>' + r.count + '</td>'
          + '<td style="white-space:nowrap;max-width:280px;overflow:hidden;text-overflow:ellipsis;color:#5b6472"'
          + ' title="' + TK.esc(r.items.join(', ')) + '">' + TK.esc(r.items.slice(0, 6).join(', '))
          + (r.items.length > 6 ? ' …' : '') + '</td></tr>').join('')
        + '</tbody></table></div>');
    } else {
      ui.setPlot(SB.render(S.data, S.style));
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">通路 <b>' + d.length + '</b></span>'
      + '<span class="chip">基因/代谢物 <b>' + d.reduce((a, r) => a + r.items.length, 0) + '</b></span>'
      + '<span class="chip">Rich factor <b>' + Math.min.apply(null, d.map((r) => r.ratio)).toFixed(2)
      + '–' + Math.max.apply(null, d.map((r) => r.ratio)).toFixed(2) + '</b></span>'
      + '<span class="chip">P <b>' + Math.min.apply(null, d.map((r) => r.p)).toFixed(3)
      + '–' + Math.max.apply(null, d.map((r) => r.p)).toFixed(3) + '</b></span>');
    ui.setStatus('行高按数量分配；气泡 x=Rich factor、大小=数量、颜色=P（紫=更显著）');
    const tbl = view.querySelector('#sb-table');
    if (tbl) {
      tbl.innerHTML = '<table><thead><tr><th>通路</th><th>Rich</th><th>P</th><th>数量</th></tr></thead><tbody>'
        + d.slice(0, 20).map((r) => '<tr><td style="white-space:normal;max-width:150px">' + TK.esc(r.path) + '</td>'
          + '<td>' + r.ratio.toFixed(2) + '</td><td>' + r.p + '</td><td>' + r.count + '</td></tr>').join('')
        + '</tbody></table>';
    }
  }

  function run() {
    const txt = view.querySelector('#sb-1').value;
    if (!txt.trim()) { Tools.toast('先填数据', true); return; }
    try {
      S.data = SB.parse(Tools.parseCsv(txt));
      paint();
    } catch (err) {
      console.error(err);
      Tools.toast('解析失败：' + err.message, true);
    }
  }

  ui.bind(S, (path) => { if (path.indexOf('style.') === 0) paint(); });

  view.querySelector('#sb-figs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-fig]');
    if (!b) return;
    S.fig = b.dataset.fig;
    view.querySelectorAll('#sb-figs .tk-figbtn').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.querySelector('#sb-run').addEventListener('click', run);
  view.querySelector('#sb-csv').addEventListener('click', () => {
    if (!S.data) return;
    Tools.download(SB.tableCsv(S.data), 'sankey_bubble_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#sb-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#sb-drop'), '.csv,.tsv,.txt,.xlsx', async (f) => {
    try {
      const rows = await XLSXRead(f);
      view.querySelector('#sb-1').value = rows.map((r) => r.join('\t')).join('\n');
      run();
      Tools.toast('已载入 ' + (rows.length - 1) + ' 行');
    } catch (err) { Tools.toast('读取失败：' + err.message, true); }
  });

  ui.onExport(() => 'sankey_bubble_' + Tools.stamp());

  async function loadDemo() {
    try {
      const t = await (await fetch('/static/tools/sankeybubble/demo.csv')).text();
      view.querySelector('#sb-1').value = t.replace(/^\ufeff/, '').trim();
      run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  (async function init() {
    loadDemo();
  })();
};
