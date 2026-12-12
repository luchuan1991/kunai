/* 富集差异和弦图：0/1 矩阵 + logFC → 左半圆基因（色=log2FC）、右半圆通路、中间和弦 */
Pages.tool_chorddiff = function (view, it) {
  const S = {
    data: null,
    fig: 'chart',
    params: {},
    style: Object.assign({}, CD.DEFAULTS, { title: '', width: 760, height: 720 }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '左半圆基因（外环色 = log2FC）、右半圆通路，中间连线表示归属',
  });

  const stage = view.querySelector('.tk-stage');
  stage.insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="cd-figs">'
    + '<button class="tk-figbtn on" data-fig="chart">和弦图</button>'
    + '<button class="tk-figbtn" data-fig="table">数据表</button></div>');

  ui.pane('数据',
    '<div class="tk-drop" id="cd-drop">拖入 CSV / XLSX（首行通路名，首列基因，中间 0/1，末列 logFC）</div>'
    + '<textarea class="tk-input tk-area" id="cd-1" spellcheck="false" '
    + 'style="height:170px;font-family:ui-monospace,Consolas,\'Courier New\',monospace;font-size:11.5px" '
    + 'placeholder="name&#9;heart development&#9;phosphorylation&#9;...&#9;logFC&#10;'
    + 'Ptk2&#9;0&#9;1&#9;...&#9;-0.6528"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="cd-run">出图</button>'
    + '<button class="btn sm" id="cd-demo">示例数据</button>'
    + '<button class="btn sm" id="cd-csv">导出长表</button>'
    + '<button class="btn sm" id="cd-mtx">导出矩阵</button></div>'
    + '<div class="tk-table" id="cd-table" style="max-height:210px"></div>'
    + '<div class="tk-hint">中间只能填 0/1（1 = 该基因属于该通路）。'
    + '末列是 log2FC，只决定左半圆的颜色深浅，不参与连线。</div>');

  ui.pane('参数',
    TK.field({ key: 'style.title', label: '标题', type: 'text' }, S.style.title)
    + '<div class="tk-note">这张图没有阈值类参数：连哪些线完全由 0/1 矩阵决定，'
    + '所以「先筛哪些基因/通路」这一步要在上游做完。</div>');

  ui.pane('样式',
    TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 13, step: 0.5 }, S.style.labelSize)
    + TK.field({ key: 'style.ring', label: '圆环宽度', type: 'range', min: 6, max: 22, step: 1 }, S.style.ring)
    + TK.field({ key: 'style.linkOpacity', label: '连线透明度', type: 'range', min: 0.15, max: 1, step: 0.05 }, S.style.linkOpacity)
    + TK.field({ key: 'style.linkWidth', label: '连线粗细', type: 'range', min: 0.5, max: 3, step: 0.1 }, S.style.linkWidth)
    + TK.field({ key: 'style.truncate', label: '通路名截断', type: 'range', min: 8, max: 60, step: 2 }, S.style.truncate)
    + '<div class="tk-sec">log2FC 配色（高 / 中间 / 低）</div>'
    + '<div class="tk-row">'
    + TK.field({ key: 'style.colorHigh', label: '高', type: 'color' }, S.style.colorHigh)
    + TK.field({ key: 'style.colorMid', label: '中间', type: 'color' }, S.style.colorMid)
    + TK.field({ key: 'style.colorLow', label: '低', type: 'color' }, S.style.colorLow)
    + '</div>'
    + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 640 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 460 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>图怎么读</b>：左半圆每个扇区是一个基因，外环颜色由它的 log2FC 决定'
    + '（深褐=明显上调、近黑=接近 0、深青=明显下调）；右半圆每个扇区是一条通路，一通路一色；'
    + '中间的线表示「这个基因属于这条通路」，颜色跟随通路。</p>'
    + '<p><b>它和「富集气泡图」的分工</b>：气泡图给的是通路层面的量（P、Rich factor、基因数），'
    + '这张图给的是「谁支撑了这条通路」——能直接看出某条通路里是哪些基因在起作用、'
    + '它们的表达方向是否一致。若一条通路的连线全部来自深褐基因，说明这条通路的基因整体上调。</p>'
    + '<p><b>线越密 ≠ 越可信</b>。多条通路常常共享同一批基因（例如 blood vessel development 与 '
    + 'vasculature development 在本例中各 26 个基因、几乎完全重合），这是 GO 层级注释的冗余，'
    + '不是多个独立结论。以「共享基因」数判断冗余程度。</p>'
    + '<p><b>输入格式</b>：首行是通路名（第一格写 name 之类即可），首列是基因 ID，'
    + '中间每个格子填 0 或 1，最后一列是 log2FC。列数不限，通路 7 条以上建议加宽画布。</p>'
    + '<p><b>基因数上限</b>：一屏读得清的上限约 60 个基因、10 条通路。再多请先在'
    + '上游用差异倍数或 P 值筛，别指望靠缩小字号解决。</p>'
    + '</div>');

  function shortName(n, nMax) {
    const s = String(n || '');
    return s.length > nMax ? s.slice(0, nMax) + '…' : s;
  }

  function figTable() {
    const d = S.data;
    const head = ['<th>基因</th><th>log2FC</th>']
      .concat(d.paths.map((p) => '<th title="' + TK.esc(p.name) + '">' + TK.esc(shortName(p.name, 16)) + '</th>'))
      .concat(['<th>所属通路数</th>']);
    return '<div class="tk-table" style="max-height:100%;overflow:auto"><table><thead><tr>'
      + head.join('') + '</tr></thead><tbody>'
      + d.genes.map((g) => '<tr><td style="font-weight:600">' + TK.esc(g.name) + '</td>'
        + '<td style="color:' + (g.logfc >= 0 ? '#8C510A' : '#01665E') + '">'
        + (g.logfc >= 0 ? '+' : '') + g.logfc.toFixed(2) + '</td>'
        + d.paths.map((_, pi) => '<td style="text-align:center">'
          + (g.paths.indexOf(pi) >= 0 ? '●' : '·') + '</td>').join('')
        + '<td>' + g.paths.length + '</td></tr>').join('')
      + '</tbody></table></div>';
  }

  function paint() {
    if (!S.data) return;
    const d = S.data;
    const s = CD.stats(d);
    if (S.fig === 'table') ui.setPlot(figTable());
    else ui.setPlot(CD.render(d, S.style));

    ui.setChips('<span class="chip ok">基因 <b>' + s.nGenes + '</b></span>'
      + '<span class="chip">通路 <b>' + s.nPaths + '</b></span>'
      + '<span class="chip">对应 <b>' + s.nPairs + '</b></span>'
      + '<span class="chip">多通路基因 <b>' + s.nShared + '</b></span>'
      + '<span class="chip">log2FC ' + s.fcMin.toFixed(2) + ' – ' + s.fcMax.toFixed(2) + '</span>');
    ui.setStatus('左半圆色 = log2FC（褐上调 / 青下调），右半圆一通路一色，中间线 = 归属关系');

    const tbl = view.querySelector('#cd-table');
    if (tbl) {
      tbl.innerHTML = '<table><thead><tr><th>通路</th><th>基因数</th><th>平均 log2FC</th></tr></thead><tbody>'
        + d.paths.map((p) => {
          const m = p.genes.reduce((a, gi) => a + d.genes[gi].logfc, 0) / Math.max(1, p.genes.length);
          return '<tr><td style="white-space:normal;max-width:190px">' + TK.esc(p.name) + '</td>'
            + '<td>' + p.genes.length + '</td>'
            + '<td style="color:' + (m >= 0 ? '#8C5101' : '#01665E') + '">'
            + (m >= 0 ? '+' : '') + m.toFixed(2) + '</td></tr>';
        }).join('') + '</tbody></table>';
    }
    if (s.dropped.genes || s.dropped.paths) {
      ui.setStatus('已跳过 ' + (s.dropped.genes ? s.dropped.genes + ' 个无通路基因' : '')
        + (s.dropped.genes && s.dropped.paths ? '、' : '')
        + (s.dropped.paths ? s.dropped.paths + ' 条无基因通路' : ''));
    }
  }

  function run() {
    const txt = view.querySelector('#cd-1').value;
    if (!txt.trim()) { Tools.toast('先填数据', true); return; }
    try {
      S.data = CD.parse(Tools.parseCsv(txt));
      paint();
      const s = CD.stats(S.data);
      if (S.data.suspectLogFC) {
        Tools.toast('末列表头不像 logFC 且取值全是 0/1：可能漏了 logFC 列，左半圆会全部同色', true);
      } else if (s.nGenes > 70) {
        Tools.toast('基因数 ' + s.nGenes + '，标签会挤：建议筛到 60 以内或加宽画布');
      }
    } catch (err) {
      console.error(err);
      Tools.toast('解析失败：' + err.message, true);
    }
  }

  ui.bind(S, () => paint());

  view.querySelector('#cd-figs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-fig]');
    if (!b) return;
    S.fig = b.dataset.fig;
    view.querySelectorAll('#cd-figs .tk-figbtn').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.querySelector('#cd-run').addEventListener('click', run);
  view.querySelector('#cd-csv').addEventListener('click', () => {
    if (!S.data) return;
    Tools.download(CD.tableCsv(S.data), 'chord_diff_long_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#cd-mtx').addEventListener('click', () => {
    if (!S.data) return;
    Tools.download(CD.matrixCsv(S.data), 'chord_diff_matrix_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#cd-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#cd-drop'), '.csv,.tsv,.txt,.xlsx', async (f) => {
    try {
      const rows = await XLSXRead(f);
      view.querySelector('#cd-1').value = rows.map((r) => r.join('\t')).join('\n');
      run();
      Tools.toast('已载入 ' + (rows.length - 1) + ' 行');
    } catch (err) { Tools.toast('读取失败：' + err.message, true); }
  });

  ui.onExport(() => 'chord_diff_' + Tools.stamp());

  async function loadDemo() {
    try {
      const t = await (await fetch('/static/tools/chorddiff/demo.csv')).text();
      /* 示例是 CSV，喂给文本框前转成制表符：0/1 矩阵按 Tab 对齐才看得出行列 */
      const rows = Tools.parseCsv(t.replace(/^\ufeff/, '').trim());
      view.querySelector('#cd-1').value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  (async function init() { loadDemo(); })();
};
