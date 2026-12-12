/* 富集和弦柱图：左半圆基因、右半圆通路（和弦）+ 右上 −log10(P) 横条 */
Pages.tool_chordbar = function (view, it) {
  const S = {
    data: null, fig: 'chart',
    params: { topN: 5 },
    style: Object.assign({}, CB.DEFAULTS, { title: '', width: 980, height: 720 }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '左半圆基因、右半圆通路（和弦连接）+ 右上角 −log10(P) 横条',
  });

  const stage = view.querySelector('.tk-stage');
  stage.insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="cb-figs">'
    + '<button class="tk-figbtn on" data-fig="chart">和弦柱图</button>'
    + '<button class="tk-figbtn" data-fig="table">数据表</button></div>');

  ui.pane('数据',
    '<div class="tk-drop" id="cb-drop">拖入 CSV / XLSX（3 列：通路、基因或代谢物（用 / 分隔）、P 值）</div>'
    + '<textarea class="tk-input tk-area" id="cb-1" spellcheck="false" style="height:150px" '
    + 'placeholder="Description&#9;geneID&#9;pvalue&#10;fatty acid oxidation&#9;ACAA1/ACACB/ACADL/...&#9;1.22e-10"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="cb-run">出图</button>'
    + '<button class="btn sm" id="cb-demo">示例数据</button>'
    + '<button class="btn sm" id="cb-csv">导出表格</button></div>'
    + '<div class="tk-table" id="cb-table" style="max-height:220px"></div>'
    + '<div class="tk-hint">第 2 列用「/」分隔多个基因；同一基因出现在多条通路里是正常的，'
    + '和弦图正是用来展示这种共享关系。</div>');

  ui.pane('参数',
    TK.field({ key: 'params.topN', label: '行数（取前几条通路）', type: 'number', num: true, min: 1, max: 30 }, S.params.topN)
    + '<div class="tk-note">默认 5 条。通路增多时圆环内基因扇区变窄、左侧名字会挤：'
    + '10 条建议画布 ≥1000，15 条以上建议直接导出 SVG 后手动挪标签。</div>'
    + TK.field({ key: 'style.title', label: '标题', type: 'text' }, S.style.title)
    + TK.field({ key: 'style.xLabel', label: '柱图轴标题', type: 'text' }, S.style.xLabel));

  ui.pane('样式',
    TK.field({ key: 'style.labelSize', label: '基因字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.labelSize)
    + TK.field({ key: 'style.legendSize', label: '柱图字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.legendSize)
    + TK.field({ key: 'style.ring', label: '圆环宽度', type: 'range', min: 6, max: 22, step: 1 }, S.style.ring)
    + TK.field({ key: 'style.linkOpacity', label: '连线透明度', type: 'range', min: 0.2, max: 1, step: 0.05 }, S.style.linkOpacity)
    + TK.field({ key: 'style.barH', label: '柱高', type: 'range', min: 7, max: 22, step: 1 }, S.style.barH)
    + TK.field({ key: 'style.truncate', label: '通路名截断', type: 'range', min: 12, max: 60, step: 2 }, S.style.truncate)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 620 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 440 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>图怎么读</b>：左半圆的外环是基因（红色弧段，弧长 ∝ 这个基因参与的条数），'
    + '右半圆的外环是通路（每条一个颜色），中间的线表示「这个基因属于这条通路」。'
    + '右上角的横条是各通路的 −log10(P)，颜色与通路环一致。</p>'
    + '<p><b>为什么基因会有多条线</b>：同一批基因常常同时注释到多条相近的通路'
    + '（比如脂肪酸氧化、脂质氧化、单羧酸分解代谢），线越密说明这几条通路的基因组成越接近——'
    + '这本身就是"通路冗余"的直接证据，写文章时不要把它们当多条独立结论。</p>'
    + '<p><b>柱图只表示显著性</b>：−log10(P) 越大越显著，与右侧弧的粗细（基因数）不是一回事。'
    + 'P 值跨度大时（如 1e-10 到 1e-3），柱长差异会被压扁，看数值请对照坐标或导出表格。</p>'
    + '<p><b>输入列序固定</b>：通路 / 基因列表（用「/」分隔）/ P 值。'
    + 'P 必须为正数（0 或空行会被跳过并提示条数）。</p>'
    + '<p><b>行数</b>：默认取前 5 条（与平台一致）。行数越多，左侧基因名越挤——'
    + '先加宽画布，其次降字号，最后减少行数。</p>'
    + '</div>');

  function paint() {
    if (!S.data) return;
    const rows = S.data.slice(0, Math.max(1, S.params.topN));
    if (S.fig === 'table') {
      ui.setPlot('<div class="tk-table" style="max-height:100%;overflow:auto">'
        + '<table><thead><tr><th>通路</th><th>P</th><th>−log10P</th><th>基因数</th><th>基因</th></tr></thead><tbody>'
        + rows.map((r) => '<tr><td style="white-space:normal;min-width:200px">' + TK.esc(r.name) + '</td>'
          + '<td>' + r.p.toExponential(2) + '</td><td>' + r.logp.toFixed(2) + '</td>'
          + '<td>' + r.genes.length + '</td>'
          + '<td style="white-space:nowrap;max-width:300px;overflow:hidden;text-overflow:ellipsis;color:#5b6472"'
          + ' title="' + TK.esc(r.genes.join(', ')) + '">' + TK.esc(r.genes.slice(0, 8).join(', '))
          + (r.genes.length > 8 ? ' …' : '') + '</td></tr>').join('')
        + '</tbody></table></div>');
    } else {
      ui.setPlot(CB.render(rows, S.style));
    }
    const allGenes = new Set();
    rows.forEach((r) => r.genes.forEach((g) => allGenes.add(g)));
    const shared = rows.length > 1
      ? Array.from(allGenes).filter((g) => rows.filter((r) => r.genes.indexOf(g) >= 0).length > 1).length : 0;
    ui.setChips('<span class="chip ok">通路 <b>' + rows.length + '</b></span>'
      + '<span class="chip">基因 <b>' + allGenes.size + '</b></span>'
      + '<span class="chip">共享基因 <b>' + shared + '</b></span>'
      + '<span class="chip">−log10P ' + Math.min.apply(null, rows.map((r) => r.logp)).toFixed(1)
      + '–' + Math.max.apply(null, rows.map((r) => r.logp)).toFixed(1) + '</span>');
    ui.setStatus('左半圆基因、右半圆通路；红线=基因弧，彩色弧=通路，右上横条=−log10(P)');
    const tbl = view.querySelector('#cb-table');
    if (tbl) {
      tbl.innerHTML = '<table><thead><tr><th>通路</th><th>基因数</th><th>−log10P</th></tr></thead><tbody>'
        + rows.map((r) => '<tr><td style="white-space:normal;max-width:170px">' + TK.esc(r.name) + '</td>'
          + '<td>' + r.genes.length + '</td><td>' + r.logp.toFixed(1) + '</td></tr>').join('')
        + '</tbody></table>';
    }
  }

  function run() {
    const txt = view.querySelector('#cb-1').value;
    if (!txt.trim()) { Tools.toast('先填数据', true); return; }
    try {
      S.data = CB.parse(Tools.parseCsv(txt));
      paint();
    } catch (err) {
      console.error(err);
      Tools.toast('解析失败：' + err.message, true);
    }
  }

  ui.bind(S, () => paint());

  view.querySelector('#cb-figs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-fig]');
    if (!b) return;
    S.fig = b.dataset.fig;
    view.querySelectorAll('#cb-figs .tk-figbtn').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.querySelector('#cb-run').addEventListener('click', run);
  view.querySelector('#cb-csv').addEventListener('click', () => {
    if (!S.data) return;
    Tools.download(CB.tableCsv(S.data), 'chord_bar_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#cb-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#cb-drop'), '.csv,.tsv,.txt,.xlsx', async (f) => {
    try {
      const rows = await XLSXRead(f);
      view.querySelector('#cb-1').value = rows.map((r) => r.join('\t')).join('\n');
      run();
      Tools.toast('已载入 ' + (rows.length - 1) + ' 行');
    } catch (err) { Tools.toast('读取失败：' + err.message, true); }
  });

  ui.onExport(() => 'chord_bar_' + Tools.stamp());

  async function loadDemo() {
    try {
      const t = await (await fetch('/static/tools/chordbar/demo.csv')).text();
      view.querySelector('#cb-1').value = t.replace(/^\ufeff/, '').trim();
      run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  (async function init() { loadDemo(); })();
};
