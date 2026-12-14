/* DO 富集（疾病本体）：柱状图 / 气泡图 / 和弦图 / 网络图 / 圈图 + 结果表
 * 输入是 Ensembl gene ID；统计在后端 /api/do/enrich，本页只负责排版与交互。
 */
Pages.tool_doenrich = function (view, it) {
  const S = {
    demoText: null, res: null, info: null,
    fig: 'bar',
    params: { minSize: 5, maxSize: 500, pCut: 1 },
    style: Object.assign({}, DO.DEFAULTS, {
      title: '', width: 760, height: 660, maxItems: 12, networkTop: 5,
      chordGenes: 26, unitLabel: '疾病术语',
    }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: 'Ensembl gene ID → DO 疾病术语，超几何检验 + BH 校正',
  });

  const stage = view.querySelector('.tk-stage');
  stage.insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="do-figs">'
    + '<button class="tk-figbtn on" data-fig="bar">柱状图</button>'
    + '<button class="tk-figbtn" data-fig="bubble">气泡图</button>'
    + '<button class="tk-figbtn" data-fig="chord">和弦图</button>'
    + '<button class="tk-figbtn" data-fig="network">网络图</button>'
    + '<button class="tk-figbtn" data-fig="circle">圈图</button>'
    + '<button class="tk-figbtn" data-fig="table">结果表</button></div>');

  ui.pane('数据',
    '<div class="tk-drop" id="do-drop">拖入 CSV / XLSX / TXT（第一列 Ensembl ID）</div>'
    + '<textarea class="tk-input tk-area" id="do-ids" spellcheck="false" '
    + 'placeholder="ENSG00000121410&#10;ENSG00000175899&#10;ENSG00000291190"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="do-run">跑富集</button>'
    + '<button class="btn sm" id="do-demo">示例数据</button>'
    + '<button class="btn sm" id="do-csv">导出表格</button></div>'
    + '<div class="tk-table" id="do-table" style="max-height:300px"></div>'
    + '<div class="tk-hint">表格只列前 30 条，完整结果在「导出表格」里（含基因列表）。'
    + '输入必须是 Ensembl gene ID，基因符号（TP53）和 UniProt（P04637）都映射不上。</div>');

  ui.pane('参数',
    TK.field({ key: 'params.minSize', label: '最小术语大小', type: 'number', num: true, min: 2, max: 200 }, S.params.minSize)
    + TK.field({ key: 'params.maxSize', label: '最大术语大小', type: 'number', num: true, min: 20, max: 3000, step: 10 }, S.params.maxSize)
    + TK.field({ key: 'params.pCut', label: '只保留 p 小于', type: 'number', num: true, min: 0, max: 1, step: 0.01 }, S.params.pCut)
    + TK.field({ key: 'style.maxItems', label: '展示条数', type: 'number', num: true, min: 3, max: 40 }, S.style.maxItems)
    + TK.field({ key: 'style.networkTop', label: '网络图术语数', type: 'number', num: true, min: 1, max: 12 }, S.style.networkTop)
    + TK.field({ key: 'style.chordGenes', label: '和弦图基因数', type: 'number', num: true, min: 6, max: 60 }, S.style.chordGenes)
    + TK.field({ key: 'style.xMetric', label: 'X 轴指标', type: 'select',
      options: [{ v: 'rich', t: 'RichFactor' }, { v: 'logp', t: '−log10(padj)' }] }, S.style.xMetric)
    + '<div class="tk-note">背景 = 至少被一个 DO 术语注释到的基因（人 8,229 个）。'
    + '「只保留 p 小于」填 1 表示不过滤；填 0.05 只画显著项。</div>'
    + '<div class="tk-note">DO 的术语粒度很细：像「focal segmental glomerulosclerosis 1」只有 5 个背景基因，'
    + '命中 4 个就能得到极小 p 值。看结果时把 size 一并读，别只盯 p。</div>');

  ui.pane('样式',
    '<div class="tk-grid2">'
    + TK.field({ key: 'style.colorLow', label: '高显著', type: 'color' }, S.style.colorLow)
    + TK.field({ key: 'style.colorHigh', label: '低显著', type: 'color' }, S.style.colorHigh)
    + '</div>'
    + TK.field({ key: 'style.colorBy', label: '按 p 上色', type: 'select',
      options: [{ v: 'padj', t: '是' }, { v: 'none', t: '否（单色）' }] }, S.style.colorBy)
    + TK.field({ key: 'style.labelSize', label: '术语字号', type: 'range', min: 7, max: 18, step: 1 }, S.style.labelSize)
    + TK.field({ key: 'style.truncate', label: '名字截断', type: 'range', min: 12, max: 80, step: 2 }, S.style.truncate)
    + TK.field({ key: 'style.pointMin', label: '气泡最小半径', type: 'range', min: 2, max: 12, step: 0.5 }, S.style.pointMin)
    + TK.field({ key: 'style.pointMax', label: '气泡最大半径', type: 'range', min: 6, max: 26, step: 0.5 }, S.style.pointMax)
    + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
    + TK.field({ key: 'style.title', label: '标题', type: 'text' }, S.style.title)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 460 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>算的是什么</b>：把基因列表映射到 DO 疾病术语，检验某疾病注释到的基因是否比随机更多。'
    + '超几何右尾得 p，BH 得 padj；RichFactor = 命中数 / 该术语的背景基因数（= GeneRatio 分子 ÷ BgRatio 分子）。</p>'
    + '<p><b>输入</b>：Ensembl gene ID（ENSG00000…，带版本号 .12 也能认）。'
    + '基因符号与 UniProt 不认，页面会直接告诉你多少条没映射上。</p>'
    + '<p><b>五个图形各自看什么</b>：柱状图看 RichFactor 排序；气泡图看「命中数 × 显著性」；'
    + '和弦图只看 p 值前 5 个术语和它们的基因，用来看哪几个基因同时撑起多个病；'
    + '网络图看术语-基因的二部连接；圈图看条数与显著性的关系。</p>'
    + '<p><b>与常见出图的差别</b>：DO 术语没有 KEGG 那种「通路」概念，'
    + '所以图上显示的是疾病名（如 ischemia、atherosclerosis），不是通路名；'
    + '如果你看到的是通路名，那多半是 KEGG 富集的图被拿来冒充了。</p>'
    + '<p><b>数据来源</b>：Human Disease Ontology（HumanDO.obo 2024-07-23）+ HDO.db 1.0.0 的基因关联；'
    + '基因 ID 用 HGNC 全表把 Entrez 换成 Ensembl。学术使用，请引：'
    + 'Schriml LM, et al. <i>Nucleic Acids Res</i> 2022, 50(D1): D1255–D1261（DO 本体）；'
    + 'Yu G, Wang L-G, Yan G-R, He Q-Y. <i>Bioinformatics</i> 2015, 31(4): 608–609'
    + '（DOSE / enrichDO 的超几何口径，doi:10.1093/bioinformatics/btu684）。</p>'
    + '</div>');

  function paint() {
    if (!S.res) return;
    const st = Object.assign({}, S.style);
    if (S.fig === 'table') {
      ui.setPlot(tableHtml(S.res));
    } else {
      const svg = S.fig === 'bar' ? DO.figBar(S.res, st)
        : S.fig === 'bubble' ? DO.figBubble(S.res, st)
          : S.fig === 'chord' ? DO.figChord(S.res, st)
            : S.fig === 'network' ? DO.figNetwork(S.res, st) : DO.figCircle(S.res, st);
      ui.setPlot(svg);
    }
    const r = S.res;
    const sig = r.rows.filter((x) => x.padj < 0.05).length;
    ui.setChips((r.species === 'demo' ? '<span class="chip warn">教学示例 · 模拟注释</span>' : '')
      + '<span class="chip ' + (r.rows.length ? 'ok' : 'warn') + '">背景 <b>' + r.background.genes + '</b> 基因</span>'
      + '<span class="chip">输入 <b>' + r.input.mapped + '</b>/' + r.input.total + '</span>'
      + '<span class="chip">命中 <b>' + r.rows.length + '</b> 个术语</span>'
      + '<span class="chip">padj&lt;0.05 <b>' + sig + '</b></span>');
    ui.setStatus('按 p 值排序；术语大小过滤 ' + r.params.minSize + '–' + r.params.maxSize
      + '，共 ' + r.rows.length + ' 条' + (r.input.unknownCount ? '；' + r.input.unknownCount + ' 个 ID 未映射' : ''));
    const tbl = view.querySelector('#do-table');
    if (tbl) {
      tbl.innerHTML = '<table><thead><tr><th>DOID</th><th>疾病</th><th>命中</th><th>大小</th><th>padj</th></tr></thead><tbody>'
        + r.rows.slice(0, 30).map((x) => '<tr><td>' + TK.esc(x.id.replace('DOID:', '')) + '</td>'
          + '<td style="white-space:normal;max-width:150px">' + TK.esc(x.name) + '</td>'
          + '<td>' + x.hits + '</td><td>' + x.size + '</td><td>'
          + (x.padj < 1e-4 ? x.padj.toExponential(1) : x.padj.toFixed(4)) + '</td></tr>').join('')
        + '</tbody></table>';
    }
  }

  function tableHtml(res) {
    return '<div class="tk-table" style="max-height:100%;overflow:auto">'
      + '<table><thead><tr><th>DOID</th><th>疾病</th><th>命中</th><th>大小</th><th>GeneRatio</th>'
      + '<th>RichFactor</th><th>p</th><th>padj</th><th>基因</th></tr></thead><tbody>'
      + res.rows.map((x) => '<tr><td>' + TK.esc(x.id) + '</td>'
        + '<td style="white-space:normal;min-width:160px">' + TK.esc(x.name) + '</td>'
        + '<td>' + x.hits + '</td><td>' + x.size + '</td><td>' + x.geneRatio + '</td>'
        + '<td>' + x.richFactor.toFixed(3) + '</td>'
        + '<td>' + x.p.toExponential(2) + '</td><td>' + x.padj.toExponential(2) + '</td>'
        + '<td style="white-space:normal;min-width:200px;color:#5b6472">'
        + TK.esc((x.symbols || []).slice(0, 20).join(', ')) + ((x.symbols || []).length > 20 ? ' …' : '')
        + '</td></tr>').join('')
      + '</tbody></table></div>';
  }

  async function run() {
    const input = view.querySelector('#do-ids').value;
    const ids = input.split(/\r?\n/)
      .map((l) => (l.split(/[,\t;]+/)[0] || '').trim()).filter(Boolean);
    if (!ids.length) { Tools.toast('先填 Ensembl ID', true); return; }
    ui.setStatus('计算中…');
    try {
      const res = await fetch('/api/do/enrich', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ids, demo: input === S.demoText,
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
        Tools.toast(data.input.unknownCount + ' 个 ID 不在 DO 注释里（需 Ensembl ID）', true);
      }
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      Tools.toast('富集失败：' + err.message, true);
    }
  }

  ui.bind(S, (path) => { if (path.indexOf('params.') === 0) run(); else paint(); });

  view.querySelector('#do-figs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-fig]');
    if (!b) return;
    S.fig = b.dataset.fig;
    view.querySelectorAll('#do-figs .tk-figbtn').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.querySelector('#do-run').addEventListener('click', run);
  view.querySelector('#do-csv').addEventListener('click', () => {
    if (!S.res) return;
    Tools.download(DO.tableCsv(S.res), 'do_enrich_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#do-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#do-drop'), '.csv,.tsv,.txt,.xlsx', async (f) => {
    try {
      const rows = await XLSXRead(f);
      const lines = rows.filter((r) => r.length && r[0] && !/^name$/i.test(String(r[0]).trim()))
        .map((r) => String(r[0]).trim());
      view.querySelector('#do-ids').value = lines.join('\n');
      S.demoText = null;
      run();
      Tools.toast('已载入 ' + lines.length + ' 行');
    } catch (err) { Tools.toast('读取失败：' + err.message, true); }
  });

  ui.onExport(() => 'do_' + S.fig + '_' + Tools.stamp());

  async function loadDemo() {
    try {
      const d = await (await fetch('/api/do/demo?limit=200')).json();
      view.querySelector('#do-ids').value = (d.rows || []).map((r) => r.id).join('\n');
      S.demoText = d.demo ? view.querySelector('#do-ids').value : null;
      run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  (async function init() {
    try {
      S.info = await (await fetch('/api/do/info')).json();
      if (S.info.ready) {
        ui.setChips('<span class="chip ok">注释库已就绪</span>'
          + '<span class="chip">' + (S.info.terms || 0) + ' 个 DO 术语</span>'
          + '<span class="chip">背景 ' + (S.info.genes || 0) + ' 基因</span>');
      }
    } catch (err) { console.warn(err); }
    loadDemo();
  })();
};
