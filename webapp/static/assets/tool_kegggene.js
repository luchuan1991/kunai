/* KEGG 通路富集（基因版）：柱状图 / 气泡图 / 和弦图 / 圈图 + 结果表
 * 输入是 Ensembl 或 SYMBOL，统计在后端 /api/kegggene/enrich，本页只做排版与交互。
 */
Pages.tool_kegggene = function (view, it) {
  const S = {
    res: null, info: null,
    fig: 'bar',
    params: { withFC: true, species: 'hsa', idType: 'ENSEMBL', minSize: 5, maxSize: 1000, pCut: 1 },
    style: Object.assign({}, KGG.DEFAULTS, {
      title: '', width: 760, height: 700, maxItems: 20, networkTop: 5, chordGenes: 30,
      colorBy: 'padj', unitLabel: '通路',
    }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: 'Ensembl / SYMBOL → KEGG 通路，超几何检验 + BH 校正',
  });

  const stage = view.querySelector('.tk-stage');
  stage.insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="kgg-figs">'
    + '<button class="tk-figbtn on" data-fig="bar">柱状图</button>'
    + '<button class="tk-figbtn" data-fig="bubble">气泡图</button>'
    + '<button class="tk-figbtn" data-fig="chord">和弦图</button>'
    + '<button class="tk-figbtn" data-fig="circle">圈图</button>'
    + '<button class="tk-figbtn" data-fig="table">结果表</button></div>');

  ui.pane('数据',
    '<div class="tk-drop" id="kgg-drop">拖入 CSV / XLSX / TXT（第一列基因 ID，第二列可放 log2FC）</div>'
    + '<textarea class="tk-input tk-area" id="kgg-ids" spellcheck="false" '
    + 'placeholder="ENSG00000121410&#9;0.041&#10;ENSG00000175899&#9;-1.859"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="kgg-run">跑富集</button>'
    + '<button class="btn sm" id="kgg-demo">示例数据</button>'
    + '<button class="btn sm" id="kgg-csv">导出表格</button></div>'
    + '<div class="tk-table" id="kgg-table" style="max-height:300px"></div>'
    + '<div class="tk-hint">表格只列前 30 条，完整结果在「导出表格」里（含基因与 Ensembl 列表）。'
    + '第二列只有在参数里打开「包含 log2FC」时才参与统计。</div>');

  ui.pane('参数',
    '<div class="tk-field"><label>物种</label><select class="tk-input" id="kgg-sp"></select></div>'
    + TK.field({ key: 'params.withFC', label: '包含 log2FC 列', type: 'switch' }, S.params.withFC)
    + TK.field({ key: 'params.idType', label: 'ID 类型', type: 'select',
      options: [{ v: 'ENSEMBL', t: 'ENSEMBL（推荐）' }, { v: 'SYMBOL', t: 'SYMBOL' }] }, S.params.idType)
    + TK.field({ key: 'params.minSize', label: '最小通路大小', type: 'number', num: true, min: 2, max: 200 }, S.params.minSize)
    + TK.field({ key: 'params.maxSize', label: '最大通路大小', type: 'number', num: true, min: 20, max: 3000, step: 10 }, S.params.maxSize)
    + TK.field({ key: 'params.pCut', label: '只保留 p 小于', type: 'number', num: true, min: 0, max: 1, step: 0.01 }, S.params.pCut)
    + TK.field({ key: 'style.maxItems', label: '展示条数', type: 'number', num: true, min: 3, max: 40 }, S.style.maxItems)
    + TK.field({ key: 'style.networkTop', label: '和弦图通路数', type: 'number', num: true, min: 1, max: 12 }, S.style.networkTop)
    + TK.field({ key: 'style.chordGenes', label: '和弦图基因数', type: 'number', num: true, min: 6, max: 60 }, S.style.chordGenes)
    + TK.field({ key: 'style.xMetric', label: 'X 轴指标', type: 'select',
      options: [{ v: 'rich', t: 'RichFactor' }, { v: 'logp', t: '−log10(padj)' }] }, S.style.xMetric)
    + '<div class="tk-note" id="kgg-spnote"></div>');

  ui.pane('样式',
    '<div class="tk-grid2">'
    + TK.field({ key: 'style.colorLow', label: '高显著', type: 'color' }, S.style.colorLow)
    + TK.field({ key: 'style.colorHigh', label: '低显著', type: 'color' }, S.style.colorHigh)
    + TK.field({ key: 'style.colorUp', label: '上调', type: 'color' }, S.style.colorUp)
    + TK.field({ key: 'style.colorDown', label: '下调', type: 'color' }, S.style.colorDown)
    + '</div>'
    + TK.field({ key: 'style.colorBy', label: '上色方式', type: 'select',
      options: [{ v: 'padj', t: '按显著性 −log10(padj)' }, { v: 'fc', t: '按平均 log2FC（红上调/蓝下调）' },
        { v: 'none', t: '单色' }] }, S.style.colorBy)
    + TK.field({ key: 'style.fcCap', label: 'log2FC 饱和值', type: 'range', min: 0.5, max: 4, step: 0.25 }, S.style.fcCap)
    + TK.field({ key: 'style.labelSize', label: '通路字号', type: 'range', min: 7, max: 16, step: 1 }, S.style.labelSize)
    + TK.field({ key: 'style.truncate', label: '名字截断', type: 'range', min: 14, max: 80, step: 2 }, S.style.truncate)
    + TK.field({ key: 'style.pointMin', label: '气泡最小半径', type: 'range', min: 2, max: 12, step: 0.5 }, S.style.pointMin)
    + TK.field({ key: 'style.pointMax', label: '气泡最大半径', type: 'range', min: 6, max: 26, step: 0.5 }, S.style.pointMax)
    + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
    + TK.field({ key: 'style.title', label: '标题', type: 'text' }, S.style.title)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 460 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>算的是什么</b>：输入基因映射到 KEGG 通路，检验某通路的基因是否比随机更多。'
    + '超几何右尾给 p，BH 给 padj；RichFactor = 命中数 / 该通路基因数。'
    + 'GeneRatio 是 k/n、BgRatio 是 M/N，与 clusterProfiler 的写法一致。</p>'
    + '<p><b>输入</b>：第一列基因 ID（ENSEMBL 优先，也接受 SYMBOL），第二列可放 log2FC。'
    + '打开「包含 log2FC」后，结果表会多出上调/下调基因数与平均 log2FC，'
    + '柱状图也能改成按 log2FC 方向着色（红=通路整体上调）。</p>'
    + '<p><b>物种</b>：内置人与小鼠（KEGG 官方 REST 在本机网络下不通，'
    + '通路注释取自 Enrichr 维护的 KEGG 快照）。'
    + '其余 7 个物种暂未构建，选到会提示改用 SYMBOL 或人/小鼠。</p>'
    + '<p><b>怎么看结果</b>：先看 padj，再看 size——KEGG 通路大小差异很大，'
    + '「Pathways in cancer」有 500+ 基因，命中 30 个也不显著；'
    + '小而干净的代谢通路（如 Fatty acid degradation，43 个基因）更容易给出可解释的结果。'
    + '通路之间存在基因重叠，显著项常成串出现，不是独立发现。</p>'
    + '<p><b>数据来源</b>：KEGG PATHWAY（Kanehisa M, <i>Nucleic Acids Res</i> 2023, 51:D587–D599）；'
    + '通路-基因快照取自 Enrichr（KEGG_2021_Human / KEGG_2019_Mouse）；'
    + '符号↔Ensembl 换算用 HGNC 全表。</p>'
    + '</div>');

  function paint() {
    if (!S.res) return;
    const st = Object.assign({}, S.style);
    if (S.fig === 'table') {
      ui.setPlot(tableHtml(S.res));
    } else {
      const svg = S.fig === 'bar' ? KGG.figBar(S.res, st)
        : S.fig === 'bubble' ? KGG.figBubble(S.res, st)
          : S.fig === 'chord' ? KGG.figChord(S.res, st) : KGG.figCircle(S.res, st);
      ui.setPlot(svg);
    }
    const r = S.res;
    const sig = r.rows.filter((x) => x.padj < 0.05).length;
    ui.setChips('<span class="chip ' + (r.rows.length ? 'ok' : 'warn') + '">背景 <b>' + r.background.genes + '</b> 基因</span>'
      + '<span class="chip">输入 <b>' + r.input.mapped + '</b>/' + r.input.total + '</span>'
      + '<span class="chip">命中 <b>' + r.rows.length + '</b> 条通路</span>'
      + '<span class="chip">padj&lt;0.05 <b>' + sig + '</b></span>'
      + '<span class="chip">' + TK.esc((r.library || '').split('（')[0]) + '</span>');
    ui.setStatus('按 p 值排序；通路大小 ' + r.params.minSize + '–' + r.params.maxSize
      + '，共 ' + r.rows.length + ' 条' + (r.input.unknownCount ? '；' + r.input.unknownCount + ' 个 ID 未映射' : ''));
    const tbl = view.querySelector('#kgg-table');
    if (tbl) {
      tbl.innerHTML = '<table><thead><tr><th>通路</th><th>命中</th><th>大小</th><th>RichFactor</th><th>padj</th></tr></thead><tbody>'
        + r.rows.slice(0, 30).map((x) => '<tr>'
          + '<td style="white-space:normal;max-width:150px">' + TK.esc(x.name) + '</td>'
          + '<td>' + x.hits + '</td><td>' + x.size + '</td>'
          + '<td>' + x.richFactor.toFixed(3) + '</td><td>'
          + (x.padj < 1e-4 ? x.padj.toExponential(1) : x.padj.toFixed(4)) + '</td></tr>').join('')
        + '</tbody></table>';
    }
  }

  function tableHtml(res) {
    const hasFC = res.rows.length && res.rows[0].nUp != null;
    return '<div class="tk-table" style="max-height:100%;overflow:auto">'
      + '<table><thead><tr><th>通路</th><th>命中</th><th>大小</th><th>GeneRatio</th><th>BgRatio</th>'
      + '<th>RichFactor</th><th>p</th><th>padj</th>'
      + (hasFC ? '<th>上调</th><th>下调</th><th>平均 log2FC</th>' : '')
      + '<th>基因</th></tr></thead><tbody>'
      + res.rows.map((x) => '<tr>'
        + '<td style="white-space:normal;min-width:170px">' + TK.esc(x.name) + '</td>'
        + '<td>' + x.hits + '</td><td>' + x.size + '</td><td>' + x.geneRatio + '</td><td>' + x.bgRatio + '</td>'
        + '<td>' + x.richFactor.toFixed(3) + '</td>'
        + '<td>' + x.p.toExponential(2) + '</td><td>' + x.padj.toExponential(2) + '</td>'
        + (hasFC ? '<td>' + (x.nUp == null ? '-' : x.nUp) + '</td><td>' + (x.nDown == null ? '-' : x.nDown) + '</td>'
          + '<td>' + (x.meanFC == null ? '-' : x.meanFC.toFixed(2)) + '</td>' : '')
        + '<td style="white-space:nowrap;max-width:260px;overflow:hidden;text-overflow:ellipsis;color:#5b6472"'
        + ' title="' + TK.esc((x.symbols || []).join(', ')) + '">'
        + TK.esc((x.symbols || []).slice(0, 8).join(', ')) + ((x.symbols || []).length > 8 ? ' …' : '')
        + '</td></tr>').join('')
      + '</tbody></table></div>';
  }

  function parseInput() {
    const withFC = !!S.params.withFC;
    const out = [];
    view.querySelector('#kgg-ids').value.split(/\r?\n/).forEach((line) => {
      const c = line.split(/[,\t;]+/).map((s) => s.trim());
      if (!c[0]) return;
      if (/^name$/i.test(c[0]) || /^id$/i.test(c[0])) return;
      const row = { id: c[0] };
      if (withFC && c[1] != null && c[1] !== '') {
        const v = Number(c[1]);
        if (isFinite(v)) row.log2FC = v;
      }
      out.push(row);
    });
    return out;
  }

  async function run() {
    const rows = parseInput();
    if (!rows.length) { Tools.toast('先填基因 ID', true); return; }
    ui.setStatus('计算中…');
    try {
      const res = await fetch('/api/kegggene/enrich', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          rows,
          species: S.params.species,
          idType: S.params.idType,
          minSize: S.params.minSize,
          maxSize: S.params.maxSize,
          pCut: S.params.pCut,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || ('HTTP ' + res.status));
      S.res = data;
      paint();
      if (data.input.unknownCount) {
        Tools.toast(data.input.unknownCount + ' 个 ID 没映射上（检查 ID 类型是否选错）', true);
      }
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      Tools.toast('富集失败：' + err.message, true);
    }
  }

  ui.bind(S, (path) => {
    if (path.indexOf('params.') === 0) run();
    else paint();
  });

  view.querySelector('#kgg-figs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-fig]');
    if (!b) return;
    S.fig = b.dataset.fig;
    view.querySelectorAll('#kgg-figs .tk-figbtn').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.querySelector('#kgg-run').addEventListener('click', run);
  view.querySelector('#kgg-csv').addEventListener('click', () => {
    if (!S.res) return;
    Tools.download(KGG.tableCsv(S.res), 'kegg_enrich_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#kgg-demo').addEventListener('click', loadDemo);
  view.querySelector('#kgg-sp').addEventListener('change', (e) => { S.params.species = e.target.value; run(); });
  Tools.dropzone(view.querySelector('#kgg-drop'), '.csv,.tsv,.txt,.xlsx', async (f) => {
    try {
      const rows = await XLSXRead(f);
      const lines = rows.filter((r) => r.length && r[0] && !/^name$/i.test(String(r[0]).trim()))
        .map((r) => (r[1] ? r[0] + '\t' + r[1] : String(r[0])));
      view.querySelector('#kgg-ids').value = lines.join('\n');
      S.params.withFC = lines.some((l) => l.indexOf('\t') > 0);
      run();
      Tools.toast('已载入 ' + lines.length + ' 行');
    } catch (err) { Tools.toast('读取失败：' + err.message, true); }
  });

  ui.onExport(() => 'kegg_' + S.fig + '_' + Tools.stamp());

  async function loadDemo() {
    try {
      const d = await (await fetch('/api/kegggene/demo?limit=300')).json();
      view.querySelector('#kgg-ids').value = (d.rows || [])
        .map((r) => (r.log2FC != null ? r.id + '\t' + r.log2FC : r.id)).join('\n');
      run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  (async function init() {
    try {
      S.info = await (await fetch('/api/kegggene/info')).json();
      const built = (S.info.built || []).map((x) => x.id);
      const sel = view.querySelector('#kgg-sp');
      sel.innerHTML = (S.info.species || []).map((s) => '<option value="' + s.id + '"'
        + (s.id === S.params.species ? ' selected' : '') + '>'
        + TK.esc(s.cn) + (built.indexOf(s.id) >= 0 ? '' : '（未构建）') + '</option>').join('');
      const note = view.querySelector('#kgg-spnote');
      if (note) {
        const libs = S.info.libraries || {};
        const lines = Object.keys(libs).map((k) => {
          const L = libs[k];
          return '<b>' + TK.esc(dictCn(k)) + '</b>：' + TK.esc((L.library || '').split('（')[0])
            + '，' + L.pathways + ' 条通路 / ' + L.genes + ' 个基因'
            + (L.ensembl ? '，支持 ENSEMBL 与 SYMBOL' : '，仅支持 SYMBOL');
        });
        note.innerHTML = lines.join('<br>')
          + '<br>其余 7 个物种未构建：KEGG 官方 REST（rest.kegg.jp）在本机网络下返回 502，'
          + '通路注释只能取 Enrichr 的 KEGG 快照，而它只提供人和小鼠。';
      }
    } catch (err) { console.warn(err); }
    loadDemo();
  })();

  function dictCn(id) {
    const s = (S.info.species || []).find((x) => x.id === id);
    return s ? s.cn : id;
  }
};
