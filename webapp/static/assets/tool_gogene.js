/* GO 富集（基因版）：柱状图 / 气泡图 / 圈图 / 和弦图 + 结果表
 * 输入 Ensembl 或 SYMBOL，统计在后端 /api/gogene/enrich。
 * 与「蛋白组 → GO 富集」的区别：那张吃 UniProt、带网络图；这张吃基因 ID、按 BP/CC/MF 分类上色。
 */
Pages.tool_gogene = function (view, it) {
  const S = {
    res: null, info: null,
    fig: 'bar',
    params: { withFC: true, species: 'hsa', idType: 'ENSEMBL', aspect: 'ALL', minSize: 5, maxSize: 500, pCut: 1 },
    style: Object.assign({}, GG.DEFAULTS, {
      title: '', width: 760, height: 720, maxItems: 20, networkTop: 5, chordGenes: 30,
      colorBy: 'aspect', unitLabel: 'GO 术语',
      aspectColors: Object.assign({}, GG.ASPECT_COLORS),
    }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: 'Ensembl / SYMBOL → GO 术语（BP / CC / MF），超几何检验 + BH 校正',
  });

  const stage = view.querySelector('.tk-stage');
  stage.insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="gg-figs">'
    + '<button class="tk-figbtn on" data-fig="bar">柱状图</button>'
    + '<button class="tk-figbtn" data-fig="bubble">气泡图</button>'
    + '<button class="tk-figbtn" data-fig="circle">圈图</button>'
    + '<button class="tk-figbtn" data-fig="chord">和弦图</button>'
    + '<button class="tk-figbtn" data-fig="table">结果表</button></div>');

  ui.pane('数据',
    '<div class="tk-drop" id="gg-drop">拖入 CSV / XLSX / TXT（第一列基因 ID，第二列可放 log2FC）</div>'
    + '<textarea class="tk-input tk-area" id="gg-ids" spellcheck="false" '
    + 'placeholder="ENSG00000121410&#9;0.041&#10;ENSG00000175899&#9;-1.859"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="gg-run">跑富集</button>'
    + '<button class="btn sm" id="gg-demo">示例数据</button>'
    + '<button class="btn sm" id="gg-csv">导出表格</button></div>'
    + '<div class="tk-table" id="gg-table" style="max-height:300px"></div>'
    + '<div class="tk-hint">表格只列前 30 条，完整结果在「导出表格」里（含基因、Ensembl 与分类）。'
    + '第二列只有打开「包含 log2FC」时才参与统计。</div>');

  ui.pane('参数',
    '<div class="tk-field"><label>物种</label><select class="tk-input" id="gg-sp"></select></div>'
    + TK.field({ key: 'params.withFC', label: '包含 log2FC 列', type: 'switch' }, S.params.withFC)
    + TK.field({ key: 'params.idType', label: 'ID 类型', type: 'select',
      options: [{ v: 'ENSEMBL', t: 'ENSEMBL（推荐）' }, { v: 'SYMBOL', t: 'SYMBOL' }] }, S.params.idType)
    + TK.field({ key: 'params.aspect', label: 'GO 分类', type: 'select',
      options: [{ v: 'ALL', t: '全部 BP+CC+MF' }, { v: 'BP', t: '生物学过程 BP' },
        { v: 'CC', t: '细胞组分 CC' }, { v: 'MF', t: '分子功能 MF' }] }, S.params.aspect)
    + TK.field({ key: 'params.minSize', label: '最小术语大小', type: 'number', num: true, min: 2, max: 200 }, S.params.minSize)
    + TK.field({ key: 'params.maxSize', label: '最大术语大小', type: 'number', num: true, min: 20, max: 2000, step: 10 }, S.params.maxSize)
    + TK.field({ key: 'params.pCut', label: '只保留 p 小于', type: 'number', num: true, min: 0, max: 1, step: 0.01 }, S.params.pCut)
    + TK.field({ key: 'style.maxItems', label: '展示条数', type: 'number', num: true, min: 3, max: 40 }, S.style.maxItems)
    + TK.field({ key: 'style.networkTop', label: '和弦图术语数', type: 'number', num: true, min: 1, max: 12 }, S.style.networkTop)
    + TK.field({ key: 'style.chordGenes', label: '和弦图基因数', type: 'number', num: true, min: 6, max: 60 }, S.style.chordGenes)
    + TK.field({ key: 'style.xMetric', label: 'X 轴指标', type: 'select',
      options: [{ v: 'rich', t: 'RichFactor' }, { v: 'logp', t: '−log10(padj)' }] }, S.style.xMetric)
    + '<div class="tk-note" id="gg-spnote"></div>');

  ui.pane('样式',
    '<div class="tk-grid2">'
    + TK.field({ key: 'style.aspectColors.BP', label: 'BP', type: 'color' }, S.style.aspectColors.BP)
    + TK.field({ key: 'style.aspectColors.CC', label: 'CC', type: 'color' }, S.style.aspectColors.CC)
    + TK.field({ key: 'style.aspectColors.MF', label: 'MF', type: 'color' }, S.style.aspectColors.MF)
    + TK.field({ key: 'style.colorUp', label: '上调', type: 'color' }, S.style.colorUp)
    + TK.field({ key: 'style.colorDown', label: '下调', type: 'color' }, S.style.colorDown)
    + TK.field({ key: 'style.colorLow', label: '高显著', type: 'color' }, S.style.colorLow)
    + TK.field({ key: 'style.colorHigh', label: '低显著', type: 'color' }, S.style.colorHigh)
    + '</div>'
    + TK.field({ key: 'style.colorBy', label: '上色方式', type: 'select',
      options: [{ v: 'aspect', t: '按 BP/CC/MF 分类' }, { v: 'padj', t: '按显著性 −log10(padj)' },
        { v: 'fc', t: '按平均 log2FC' }, { v: 'none', t: '单色' }] }, S.style.colorBy)
    + TK.field({ key: 'style.fcCap', label: 'log2FC 饱和值', type: 'range', min: 0.5, max: 4, step: 0.25 }, S.style.fcCap)
    + TK.field({ key: 'style.labelSize', label: '术语字号', type: 'range', min: 7, max: 16, step: 1 }, S.style.labelSize)
    + TK.field({ key: 'style.truncate', label: '名字截断', type: 'range', min: 14, max: 80, step: 2 }, S.style.truncate)
    + TK.field({ key: 'style.pointMin', label: '气泡最小半径', type: 'range', min: 2, max: 12, step: 0.5 }, S.style.pointMin)
    + TK.field({ key: 'style.pointMax', label: '气泡最大半径', type: 'range', min: 6, max: 26, step: 0.5 }, S.style.pointMax)
    + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
    + TK.field({ key: 'style.title', label: '标题', type: 'text' }, S.style.title)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 460 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>算的是什么</b>：输入基因映射到 GO 术语，检验某术语的基因是否比随机更多。'
    + '超几何右尾给 p，BH 给 padj；RichFactor = 命中数 / 该术语基因数；'
    + 'GeneRatio = k/n、BgRatio = M/N。</p>'
    + '<p><b>背景怎么取</b>：只测某个分类时（如只看 BP），背景就用该分类下所有术语的基因并集，'
    + '不把 MF/CC 独有的基因算进去——否则 N 虚高、p 值偏保守。</p>'
    + '<p><b>GO 的三个分类不要混着排序</b>：BP 术语大（几百个基因）、CC 术语小（十几个），'
    + '放在一起排，前 20 条常被 CC 的小术语占满（如 very-low-density lipoprotein particle，16 个基因）。'
    + '写图时要么分面、要么固定看 BP。</p>'
    + '<p><b>术语层级</b>：GO 是 DAG，显著项常成串（同一个父术语下多个子术语都显著），'
    + '这是层级结构导致的，不是多个独立发现。挑代表术语讲机制，别把 20 条都当结论。</p>'
    + '<p><b>数据来源</b>：GO Consortium 注释（goa_human / mgi / rgd / fb / zfin / goa_cow / goa_dog / goa_chicken）'
    + '构建的本地快照；符号↔Ensembl 用 HGNC 全表（仅人支持 ENSEMBL 输入）。'
    + '猿猴（Macaca mulatta）在 GO 官方没有公开 GAF，本页不提供。</p>'
    + '<p><b>引用</b>：Gene Ontology Consortium. <i>Nucleic Acids Res</i> 2023, 51(D1): D523–D531；'
    + 'Ashburner M, et al. <i>Nat Genet</i> 2000, 25(1): 25–29。</p>'
    + '</div>');

  function paint() {
    if (!S.res) return;
    const st = Object.assign({}, S.style, {
      aspectColors: Object.assign({}, S.style.aspectColors),
    });
    if (S.fig === 'table') {
      ui.setPlot(tableHtml(S.res));
    } else {
      const svg = S.fig === 'bar' ? GG.figBar(S.res, st)
        : S.fig === 'bubble' ? GG.figBubble(S.res, st)
          : S.fig === 'circle' ? GG.figCircle(S.res, st) : GG.figChord(S.res, st);
      ui.setPlot(svg);
    }
    const r = S.res;
    const sig = r.rows.filter((x) => x.padj < 0.05).length;
    const byAsp = { BP: 0, CC: 0, MF: 0 };
    r.rows.forEach((x) => { if (byAsp[x.aspect] != null) byAsp[x.aspect] += 1; });
    ui.setChips('<span class="chip ' + (r.rows.length ? 'ok' : 'warn') + '">背景 <b>' + r.background.genes + '</b> 基因</span>'
      + '<span class="chip">输入 <b>' + r.input.mapped + '</b>/' + r.input.total + '</span>'
      + '<span class="chip">命中 <b>' + r.rows.length + '</b> 个术语</span>'
      + '<span class="chip">BP/CC/MF <b>' + byAsp.BP + '/' + byAsp.CC + '/' + byAsp.MF + '</b></span>'
      + '<span class="chip">padj&lt;0.05 <b>' + sig + '</b></span>');
    ui.setStatus('按 p 值排序；术语大小 ' + r.params.minSize + '–' + r.params.maxSize
      + '，分类 ' + (r.aspect === 'ALL' ? 'BP+CC+MF' : r.aspect) + '，共 ' + r.rows.length + ' 条'
      + (r.input.unknownCount ? '；' + r.input.unknownCount + ' 个 ID 未映射' : ''));
    const tbl = view.querySelector('#gg-table');
    if (tbl) {
      tbl.innerHTML = '<table><thead><tr><th>GO</th><th>术语</th><th>类</th><th>命中</th><th>padj</th></tr></thead><tbody>'
        + r.rows.slice(0, 30).map((x) => '<tr>'
          + '<td>' + TK.esc(x.id.replace('GO:', '')) + '</td>'
          + '<td style="white-space:normal;max-width:140px">' + TK.esc(x.name) + '</td>'
          + '<td>' + TK.esc(x.aspect) + '</td>'
          + '<td>' + x.hits + '</td><td>'
          + (x.padj < 1e-4 ? x.padj.toExponential(1) : x.padj.toFixed(4)) + '</td></tr>').join('')
        + '</tbody></table>';
    }
  }

  function tableHtml(res) {
    const hasFC = res.rows.length && res.rows[0].nUp != null;
    return '<div class="tk-table" style="max-height:100%;overflow:auto">'
      + '<table><thead><tr><th>GOID</th><th>术语</th><th>分类</th><th>命中</th><th>大小</th>'
      + '<th>GeneRatio</th><th>BgRatio</th><th>RichFactor</th><th>p</th><th>padj</th>'
      + (hasFC ? '<th>上调</th><th>下调</th><th>平均 log2FC</th>' : '')
      + '<th>基因</th></tr></thead><tbody>'
      + res.rows.map((x) => '<tr>'
        + '<td>' + TK.esc(x.id) + '</td>'
        + '<td style="white-space:normal;min-width:170px">' + TK.esc(x.name) + '</td>'
        + '<td>' + TK.esc(x.aspect) + '</td>'
        + '<td>' + x.hits + '</td><td>' + x.size + '</td>'
        + '<td>' + x.geneRatio + '</td><td>' + x.bgRatio + '</td>'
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
    view.querySelector('#gg-ids').value.split(/\r?\n/).forEach((line) => {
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
      const res = await fetch('/api/gogene/enrich', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          rows,
          species: S.params.species,
          idType: S.params.idType,
          aspect: S.params.aspect,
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

  view.querySelector('#gg-figs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-fig]');
    if (!b) return;
    S.fig = b.dataset.fig;
    view.querySelectorAll('#gg-figs .tk-figbtn').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.querySelector('#gg-run').addEventListener('click', run);
  view.querySelector('#gg-csv').addEventListener('click', () => {
    if (!S.res) return;
    Tools.download(GG.tableCsv(S.res), 'go_enrich_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gg-demo').addEventListener('click', loadDemo);
  view.querySelector('#gg-sp').addEventListener('change', (e) => { S.params.species = e.target.value; run(); });
  Tools.dropzone(view.querySelector('#gg-drop'), '.csv,.tsv,.txt,.xlsx', async (f) => {
    try {
      const rows = await XLSXRead(f);
      const lines = rows.filter((r) => r.length && r[0] && !/^name$/i.test(String(r[0]).trim()))
        .map((r) => (r[1] ? r[0] + '\t' + r[1] : String(r[0])));
      view.querySelector('#gg-ids').value = lines.join('\n');
      S.params.withFC = lines.some((l) => l.indexOf('\t') > 0);
      run();
      Tools.toast('已载入 ' + lines.length + ' 行');
    } catch (err) { Tools.toast('读取失败：' + err.message, true); }
  });

  ui.onExport(() => 'go_' + S.fig + '_' + Tools.stamp());

  async function loadDemo() {
    try {
      const d = await (await fetch('/api/gogene/demo?limit=300')).json();
      view.querySelector('#gg-ids').value = (d.rows || [])
        .map((r) => (r.log2FC != null ? r.id + '\t' + r.log2FC : r.id)).join('\n');
      run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  (async function init() {
    try {
      S.info = await (await fetch('/api/gogene/info')).json();
      const built = (S.info.built || []).map((x) => x.id);
      const sel = view.querySelector('#gg-sp');
      sel.innerHTML = (S.info.species || []).map((s) => '<option value="' + s.id + '"'
        + (s.id === S.params.species ? ' selected' : '') + '>'
        + TK.esc(s.cn) + (built.indexOf(s.id) >= 0 ? '' : '（未构建）') + '</option>').join('');
      const note = view.querySelector('#gg-spnote');
      if (note) {
        const libs = S.info.libraries || {};
        note.innerHTML = '<b>已内置物种</b>：'
          + Object.keys(libs).map((k) => {
            const L = libs[k];
            const cn = (S.info.species.find((x) => x.id === k) || {}).cn || k;
            return TK.esc(cn.split(' ')[0] + ' ' + L.terms + ' 术语/' + L.genes + ' 基因'
              + (L.ensembl ? '（支持 ENSEMBL）' : '（仅 SYMBOL）'));
          }).join('；')
          + '<br>猿猴未提供：GO 官方没有 goa_macaque.gaf.gz（返回 403）；'
          + '未列出的物种（如猿猴）请改用 SYMBOL 或换物种。';
      }
    } catch (err) { console.warn(err); }
    loadDemo();
  })();
};
