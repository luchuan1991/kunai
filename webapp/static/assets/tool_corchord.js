/* 相关性和弦图：物质 × 样本矩阵 → 两两相关 → 全圆和弦（色带宽度=|r|、红正绿负） */
Pages.tool_corchord = function (view, it) {
  const S = {
    data: null,
    res: null,
    fig: 'chart',
    params: { method: 'pearson', pCut: 0.05, topN: 20, log: false, order: 'greedy' },
    style: Object.assign({}, CR.DEFAULTS, { title: '', width: 760, height: 900 }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '物质两两相关：色带宽度 = |r|，红正绿负',
  });

  const stage = view.querySelector('.tk-stage');
  stage.insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="cr-figs">'
    + '<button class="tk-figbtn on" data-fig="chart">和弦图</button>'
    + '<button class="tk-figbtn" data-fig="table">相关对</button></div>');

  ui.pane('数据',
    '<div class="tk-drop" id="cr-drop">拖入 CSV / XLSX（首行样本名，首列物质 ID，中间是数值）</div>'
    + '<textarea class="tk-input tk-area" id="cr-1" spellcheck="false" '
    + 'style="height:170px;font-family:ui-monospace,Consolas,\'Courier New\',monospace;font-size:11.5px" '
    + 'placeholder="Name&#9;A1&#9;A2&#9;A3&#9;...&#10;Meta1&#9;8806027&#9;7284689&#9;8358242"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="cr-run">出图</button>'
    + '<button class="btn sm" id="cr-demo">示例数据</button>'
    + '<button class="btn sm" id="cr-csv">导出相关对</button>'
    + '<button class="btn sm" id="cr-full">导出全量矩阵</button></div>'
    + '<div class="tk-table" id="cr-table" style="max-height:200px"></div>'
    + '<div class="tk-hint">样本数至少 5 个（少于 5 个算出来的相关系数没有意义）。'
    + '物质名不能重复，中间不能有空行空列。</div>');

  ui.pane('参数',
    TK.field({
      key: 'params.method', label: '相关性算法', type: 'select',
      options: [{ v: 'pearson', t: 'pearson（线性相关）' }, { v: 'spearman', t: 'spearman（秩相关）' }],
    }, S.params.method)
    + TK.field({ key: 'params.pCut', label: 'P值阈值', type: 'number', num: true, min: 0.001, max: 1, step: 0.01 }, S.params.pCut)
    + TK.field({ key: 'params.topN', label: 'top数量', type: 'number', num: true, min: 1, max: 200, step: 5 }, S.params.topN)
    + TK.field({ key: 'params.log', label: '先取 log2 再算相关', type: 'switch' }, S.params.log)
    + TK.field({
      key: 'params.order', label: '节点排序', type: 'select',
      options: [{ v: 'greedy', t: '强相关相邻（交叉少）' }, { v: 'input', t: '按出现顺序' }],
    }, S.params.order)
    + '<div class="tk-note">先按 P 值筛（默认 0.05），再在通过筛选中取 |r| 最大的前 N 对——'
    + '与「先取前 N 再筛 P」结果不同，后一种会把不显著的也算进去。</div>');

  ui.pane('样式',
    TK.field({ key: 'style.title', label: '标题', type: 'text' }, S.style.title)
    + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.labelSize)
    + TK.field({ key: 'style.labelPad', label: '标签距图形距离', type: 'range', min: 0, max: 40, step: 1 }, S.style.labelPad)
    + TK.field({ key: 'style.ring', label: '圆环宽度', type: 'range', min: 8, max: 34, step: 1 }, S.style.ring)
    + TK.field({ key: 'style.gap', label: '扇区间隙', type: 'range', min: 0, max: 0.1, step: 0.002 }, S.style.gap)
    + TK.field({ key: 'style.ribbonOpacity', label: '色带透明度', type: 'range', min: 0.2, max: 1, step: 0.05 }, S.style.ribbonOpacity)
    + TK.field({
      key: 'style.bend', label: '色带弯曲程度', type: 'range', min: 0.2, max: 1, step: 0.02,
      tip: '1 = 色带全部收拢到圆心（经典和弦图），越小越平。夹在 1 时几十条带子的边会擦过同一点，中心容易糊成一团。',
    }, S.style.bend)
    + TK.field({ key: 'style.truncate', label: '物质名截断', type: 'range', min: 6, max: 40, step: 2 }, S.style.truncate)
    + '<div class="tk-sec">色带颜色（正 / 负）</div>'
    + '<div class="tk-row">'
    + TK.field({ key: 'style.colorPos', label: '正相关', type: 'color' }, S.style.colorPos)
    + TK.field({ key: 'style.colorNeg', label: '负相关', type: 'color' }, S.style.colorNeg)
    + '</div>'
    + TK.field({ key: 'style.showLegend', label: '显示色标', type: 'switch' }, S.style.showLegend)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 480 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 480 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>图怎么读</b>：圆环上每个扇区是一个物质，弧长 ∝ 它参与的相关强度之和；'
    + '两个物质之间是一条色带，<b>宽度 ∝ |r|</b>，颜色按 r 的正负走'
    + '（红 = 正相关，绿 = 负相关，颜色越深 |r| 越大）。鼠标停在色带上能看到 r 与 p。</p>'
    + '<p><b>只画「通过 P 筛且 |r| 前 N」的配对</b>。默认 P &lt; 0.05、取 |r| 前 20。'
    + '所以图上的物质只是被选中的那部分，不代表它们之间没有别的相关——'
    + '要看全貌请用「导出全量矩阵」。</p>'
    + '<p><b>样本少时 |r| 的门槛很高</b>：n = 12 时 p &lt; 0.05 需要 |r| ≥ 0.576，'
    + 'n = 6 时需要 |r| ≥ 0.811。这不是软件挑得严，是自由度为 n−2 的必然结果。'
    + '样本少于 5 个时本页直接拒绝计算。</p>'
    + '<p><b>Pearson 对异常值敏感</b>。这份示例数据是原始强度、跨 6 个数量级，'
    + 'Pearson 会被少数高丰度点主导；勾上「先取 log2 再算相关」可缓解，'
    + '或直接换 Spearman（只看秩，天然抗异常值）。两组结果的平均 |r| 会不同，属正常。</p>'
    + '<p><b>相关不等于因果</b>，也不等于调控。代谢物之间高度相关往往是因为同处一条通路、'
    + '或共同受上游调控——写机制时需要另外的证据。</p>'
    + '</div>');

  function figTable() {
    const r = S.res;
    return '<div class="tk-table" style="max-height:100%;overflow:auto"><table><thead><tr>'
      + '<th>物质 A</th><th>物质 B</th><th>r</th><th>p</th><th>方向</th></tr></thead><tbody>'
      + r.links.slice().sort((a, b) => Math.abs(b.r) - Math.abs(a.r)).map((l) =>
        '<tr><td>' + TK.esc(l.a) + '</td><td>' + TK.esc(l.b) + '</td>'
        + '<td style="color:' + (l.r >= 0 ? '#C0392B' : '#2E8B57') + ';font-weight:600">'
        + l.r.toFixed(3) + '</td>'
        + '<td>' + (l.p < 1e-4 ? l.p.toExponential(1) : l.p.toFixed(4)) + '</td>'
        + '<td>' + (l.r >= 0 ? '正' : '负') + '</td></tr>').join('')
      + '</tbody></table></div>';
  }

  function paint() {
    if (!S.data) return;
    let r;
    try {
      r = CR.analyze(S.data, S.params);
    } catch (err) {
      ui.setStatus('计算失败：' + err.message);
      return;
    }
    S.res = r;

    if (!r.links.length) {
      ui.setPlot(CR.render(r, S.style));
      ui.setChips('<span class="chip">物质 <b>' + S.data.names.length + '</b></span>'
        + '<span class="chip">样本 <b>' + r.n + '</b></span>'
        + '<span class="chip warn">p&lt;' + S.params.pCut + ' 的对数 <b>0</b></span>');
      ui.setStatus('没有配对通过 P 阈值：把 P 值调大，或换 spearman 试试；样本少时 |r| 门槛会很高');
      return;
    }

    ui.setPlot(S.fig === 'table' ? figTable() : CR.render(r, S.style));
    const nPos = r.links.filter((l) => l.r > 0).length;
    ui.setChips('<span class="chip ok">物质 <b>' + S.data.names.length + '</b></span>'
      + '<span class="chip">样本 <b>' + r.n + '</b></span>'
      + '<span class="chip">p&lt;' + S.params.pCut + ' <b>' + r.nSig + '</b> 对</span>'
      + '<span class="chip">画出 <b>' + r.links.length + '</b> 对</span>'
      + '<span class="chip">正/负 <b>' + nPos + '/' + (r.links.length - nPos) + '</b></span>');
    ui.setStatus(S.params.method + (S.params.log ? '（log2 后）' : '')
      + '：' + r.links.length + ' 条色带，宽度=|r|，红正绿负；共 ' + r.nPairs + ' 对参与检验');

    const tbl = view.querySelector('#cr-table');
    if (tbl) {
      tbl.innerHTML = '<table><thead><tr><th>A</th><th>B</th><th>r</th><th>p</th></tr></thead><tbody>'
        + r.links.slice(0, 8).map((l) => '<tr><td>' + TK.esc(l.a) + '</td><td>' + TK.esc(l.b) + '</td>'
          + '<td style="color:' + (l.r >= 0 ? '#C0392B' : '#2E8B57') + '">' + l.r.toFixed(3) + '</td>'
          + '<td>' + l.p.toExponential(1) + '</td></tr>').join('')
        + '</tbody></table>';
    }
  }

  function run() {
    const txt = view.querySelector('#cr-1').value;
    if (!txt.trim()) { Tools.toast('先填数据', true); return; }
    try {
      S.data = CR.parse(Tools.parseCsv(txt));
      paint();
      if (S.data.dropped) Tools.toast('有 ' + S.data.dropped + ' 行含缺失值，已剔除', true);
    } catch (err) {
      console.error(err);
      Tools.toast('解析失败：' + err.message, true);
    }
  }

  ui.bind(S, () => paint());

  view.querySelector('#cr-figs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-fig]');
    if (!b) return;
    S.fig = b.dataset.fig;
    view.querySelectorAll('#cr-figs .tk-figbtn').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.querySelector('#cr-run').addEventListener('click', run);
  view.querySelector('#cr-csv').addEventListener('click', () => {
    if (!S.res) return;
    Tools.download(CR.tableCsv(S.res), 'correlation_pairs_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#cr-full').addEventListener('click', () => {
    if (!S.data) return;
    Tools.download(CR.fullCsv(S.data, S.params), 'correlation_all_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#cr-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#cr-drop'), '.csv,.tsv,.txt,.xlsx', async (f) => {
    try {
      const rows = await XLSXRead(f);
      view.querySelector('#cr-1').value = rows.map((r) => r.join('\t')).join('\n');
      run();
      Tools.toast('已载入 ' + (rows.length - 1) + ' 行');
    } catch (err) { Tools.toast('读取失败：' + err.message, true); }
  });

  ui.onExport(() => 'correlation_chord_' + Tools.stamp());

  async function loadDemo() {
    try {
      const t = await (await fetch('/static/tools/corchord/demo.csv')).text();
      const rows = Tools.parseCsv(t.replace(/^\ufeff/, '').trim());
      view.querySelector('#cr-1').value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  (async function init() { loadDemo(); })();
};
