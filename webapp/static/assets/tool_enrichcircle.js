/* 富集圈图：四圈极坐标（分类色带 / 背景基因数 / 上下调或前景数 / RichFactor） */
Pages.tool_enrichcircle = function (view, it) {
  const S = {
    data: null, fig: 'chart',
    params: { topN: 20, split: true },
    style: Object.assign({}, EC.DEFAULTS, { title: '', width: 780, height: 780 }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '四圈：分类色带 / 背景基因数（色=-log10P）/ 上下调比例 / RichFactor 极坐标柱',
  });

  const stage = view.querySelector('.tk-stage');
  stage.insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="ec-figs">'
    + '<button class="tk-figbtn on" data-fig="chart">圈图</button>'
    + '<button class="tk-figbtn" data-fig="table">数据表</button></div>');

  ui.pane('数据',
    '<div class="tk-drop" id="ec-drop">拖入 CSV / XLSX（6 列：ID、分类、背景数、P、上调数、下调数）</div>'
    + '<textarea class="tk-input tk-area" id="ec-1" spellcheck="false" style="height:150px" '
    + 'placeholder="ID&#9;classification&#9;all&#9;pvalue&#9;up_gene&#9;down_gene&#10;'
    + 'GO:0060205&#9;CC&#9;62&#9;0.00657&#9;12&#9;44"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="ec-run">出图</button>'
    + '<button class="btn sm" id="ec-demo">示例数据</button>'
    + '<button class="btn sm" id="ec-csv">导出表格</button></div>'
    + '<div class="tk-table" id="ec-table" style="max-height:220px"></div>'
    + '<div class="tk-hint">列序固定。只有 5 列时第 5 列当作前景基因数（配合「不区分上下调」）；'
    + '有第 6 列时第 5、6 列分别是上调、下调数，顺序不能换。分类名要完全一致（大小写也算）。</div>');

  ui.pane('参数',
    TK.field({ key: 'params.topN', label: '用于作图的通路数', type: 'number', num: true, min: 5, max: 40 }, S.params.topN)
    + TK.field({ key: 'params.split', label: '是否区分上下调', type: 'switch' }, S.params.split)
    + '<div class="tk-note">通路数越多，每个扇区越窄：20 条时字号 8–9 比较稳，'
    + '30 条以上建议把画布加到 1000 以上，否则标签会互相压住。</div>'
    + TK.field({ key: 'style.title', label: '标题', type: 'text' }, S.style.title)
    + TK.field({ key: 'style.labelSize', label: '字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.labelSize)
    + TK.field({ key: 'style.showBgText', label: '圈内显示数量', type: 'switch' }, S.style.showBgText)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 520 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 520 }, S.style.height));

  ui.pane('样式',
    '<div class="tk-grid2">'
    + TK.field({ key: 'style.catColors.BP', label: 'BP', type: 'color' }, S.style.catColors.BP)
    + TK.field({ key: 'style.catColors.CC', label: 'CC', type: 'color' }, S.style.catColors.CC)
    + TK.field({ key: 'style.catColors.MF', label: 'MF', type: 'color' }, S.style.catColors.MF)
    + TK.field({ key: 'style.upColor', label: '上调', type: 'color' }, S.style.upColor)
    + TK.field({ key: 'style.downColor', label: '下调', type: 'color' }, S.style.downColor)
    + TK.field({ key: 'style.fgColor', label: '前景数（不分上下调时）', type: 'color' }, S.style.fgColor)
    + TK.field({ key: 'style.pLow', label: '低 -log10P（浅）', type: 'color' }, S.style.pLow)
    + TK.field({ key: 'style.pHigh', label: '高 -log10P（深）', type: 'color' }, S.style.pHigh)
    + '</div>');

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>四圈各是什么</b>：最外是通路 ID 与所属分类的色带；第二圈是该通路的<b>背景基因数</b>'
    + '（区块长度按数量，颜色按 −log10 P，越深越显著）；第三圈是<b>上调/下调比例</b>'
    + '（深紫上调、浅紫下调，数字标在色块外侧）；最内是 <b>RichFactor</b> 极坐标柱，'
    + '长度 = 前景基因数 ÷ 背景基因数，每格 0.1。</p>'
    + '<p><b>RichFactor 与 P 的两种信息不要混读</b>：柱长是效应量（比例），颜色是显著性。'
    + '柱很长但颜色浅，说明这条通路基因比例高但统计学上不突出（通常背景基因少）。</p>'
    + '<p><b>不区分上下调时</b>（开关关掉），第三圈改成前景基因数的浅紫区块，'
    + '长度按全部通路里的最大值归一化——这时 5 列输入即可（第 5 列 = 前景数）。</p>'
    + '<p><b>20 条以上时</b>：扇区变窄，ID 标签会挤。优先加宽画布（1000–1200），'
    + '其次降字号；实在放不下就把「用于作图的通路数」调到 15 以内，或导出 SVG 后在 AI 里手动挪标签。</p>'
    + '<p><b>数值去哪看</b>：每个色块都有悬停提示（含 ID、背景数、P、上下调数、RichFactor），'
    + '完整数值在「导出表格」的 CSV 里。</p>'
    + '</div>');

  function paint() {
    if (!S.data) return;
    const rows = S.data.slice(0, Math.max(3, S.params.topN));
    if (S.fig === 'table') {
      ui.setPlot('<div class="tk-table" style="max-height:100%;overflow:auto">'
        + '<table><thead><tr><th>ID</th><th>分类</th><th>背景</th><th>P</th><th>前景</th>'
        + '<th>上调</th><th>下调</th><th>RichFactor</th></tr></thead><tbody>'
        + rows.map((r) => '<tr><td>' + TK.esc(r.id) + '</td><td>' + TK.esc(r.cat) + '</td>'
          + '<td>' + r.bg + '</td><td>' + r.p + '</td><td>' + r.fg + '</td>'
          + '<td>' + (r.up == null ? '-' : r.up) + '</td><td>' + (r.down == null ? '-' : r.down) + '</td>'
          + '<td>' + r.ratio.toFixed(3) + '</td></tr>').join('')
        + '</tbody></table></div>');
    } else {
      ui.setPlot(EC.render(rows, Object.assign({}, S.style, { split: S.params.split })));
    }
    const cats = {};
    rows.forEach((r) => { cats[r.cat] = (cats[r.cat] || 0) + 1; });
    ui.setChips('<span class="chip ok">通路 <b>' + rows.length + '</b></span>'
      + '<span class="chip">' + Object.keys(cats).map((k) => k + ' ' + cats[k]).join(' / ') + '</span>'
      + '<span class="chip">背景 ' + Math.min.apply(null, rows.map((r) => r.bg)) + '–'
      + Math.max.apply(null, rows.map((r) => r.bg)) + '</span>'
      + '<span class="chip">RichFactor ' + Math.min.apply(null, rows.map((r) => r.ratio)).toFixed(2)
      + '–' + Math.max.apply(null, rows.map((r) => r.ratio)).toFixed(2) + '</span>'
      + '<span class="chip">' + (S.params.split ? '区分上下调' : '不区分上下调') + '</span>');
    ui.setStatus('第 2 圈白字=背景基因数，第 3 圈外侧=上调/下调数，最内柱长=RichFactor（每格 0.1）');
  }

  function run() {
    const txt = view.querySelector('#ec-1').value;
    if (!txt.trim()) { Tools.toast('先填数据', true); return; }
    try {
      S.data = EC.parse(Tools.parseCsv(txt));
      paint();
    } catch (err) {
      console.error(err);
      Tools.toast('解析失败：' + err.message, true);
    }
  }

  ui.bind(S, (path) => {
    if (path === 'params.topN' || path === 'params.split') paint();
    else paint();
  });

  view.querySelector('#ec-figs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-fig]');
    if (!b) return;
    S.fig = b.dataset.fig;
    view.querySelectorAll('#ec-figs .tk-figbtn').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.querySelector('#ec-run').addEventListener('click', run);
  view.querySelector('#ec-csv').addEventListener('click', () => {
    if (!S.data) return;
    Tools.download(EC.tableCsv(S.data), 'enrich_circle_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#ec-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#ec-drop'), '.csv,.tsv,.txt,.xlsx', async (f) => {
    try {
      const rows = await XLSXRead(f);
      view.querySelector('#ec-1').value = rows.map((r) => r.join('\t')).join('\n');
      run();
      Tools.toast('已载入 ' + (rows.length - 1) + ' 行');
    } catch (err) { Tools.toast('读取失败：' + err.message, true); }
  });

  ui.onExport(() => 'enrich_circle_' + Tools.stamp());

  async function loadDemo() {
    try {
      const t = await (await fetch('/static/tools/enrichcircle/demo.csv')).text();
      view.querySelector('#ec-1').value = t.replace(/^\ufeff/, '').trim();
      run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  (async function init() { loadDemo(); })();
};
