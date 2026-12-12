/* ssGSEA（页面版）：表达矩阵 → 逐样本基因集富集分数 → 表格 / 热图 */
Pages.tool_ssgsea = function (view, it) {
  const S = {
    res: null, fig: 'table', sets: null, customSets: null,
    params: { db: 'GO', minOverlap: 3, alpha: 0.75, species: 'human' },
    style: Object.assign({}, { width: 760, height: 520 }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '把每个样本的表达谱换算成"通路活性"分数，输出基因集 × 样本矩阵',
  });

  const stage = view.querySelector('.tk-stage');
  stage.insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="sg-figs">'
    + '<button class="tk-figbtn on" data-fig="table">结果表</button>'
    + '<button class="tk-figbtn" data-fig="heat">热图</button>'
    + '</div>');

  ui.pane('数据',
    '<div class="tk-drop" id="sg-drop">数据一：基因 × 样本表达矩阵（首行样本名、首列基因符号）</div>'
    + '<textarea class="tk-input tk-area" id="sg-1" spellcheck="false" style="height:110px" '
    + 'placeholder="gene_id&#9;A1&#9;A2&#9;A3&#10;Itm2a&#9;1.88&#9;2.05&#9;1.62"></textarea>'
    + '<div class="tk-drop" id="sg-gmt">自定义基因集：上传 .gmt（每行 名称 描述 基因1 基因2 …）</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="sg-run">跑 ssGSEA</button>'
    + '<button class="btn sm" id="sg-demo">示例数据</button>'
    + '<button class="btn sm" id="sg-csv">导出表格</button></div>'
    + '<div class="tk-hint">基因符号按大写匹配（Itm2a 与 ITM2A 视为同一基因）。'
    + '重复的基因名只保留第一次出现。</div>');

  ui.pane('参数',
    '<div class="tk-field"><label>数据库</label><select class="tk-input" id="sg-db">'
    + '<option value="GO">GO（生物过程，内置 250 集）</option>'
    + '<option value="CUSTOM">自定义 gmt</option>'
    + '</select></div>'
    + '<div class="tk-field"><label>物种</label><select class="tk-input" id="sg-species">'
    + '<option value="human">人 (Homo sapiens)</option>'
    + '<option value="mouse">小鼠 (Mus musculus)</option>'
    + '<option value="rat">大鼠 (Rattus norvegicus)</option>'
    + '<option value="other">其他</option></select></div>'
    + TK.field({ key: 'params.minOverlap', label: '最小命中基因数', type: 'number', num: true, min: 1, max: 20, step: 1 }, S.params.minOverlap)
    + TK.field({ key: 'params.alpha', label: '秩权重 α（0=等权，0.75=GSVA）', type: 'range', min: 0, max: 1, step: 0.05 }, S.params.alpha)
    + '<div class="tk-note"><b>物种说明</b>：内置的 GO 基因集来自人源注释（goa_human.gaf）。'
    + '小鼠/大鼠等其他物种请从 MSigDB 或 Ensembl 下载对应物种的 gmt，选「自定义 gmt」上传——'
    + '直接用人的符号匹配会大面积失配。KEGG / MSigDB 内置库因数据授权与体积原因未打包，同样走 gmt 上传。</div>'
    + '<div class="tk-note">最小命中基因数：某基因集在你的数据里至少命中几个基因才计算。'
    + '设成 1 会得到大量只靠单个基因支撑的分数，不可信。</div>');

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>算什么</b>：把每个样本的基因按表达量从高到低排，看某个基因集的成员是不是集中在列表顶端，'
    + '累积成 running sum 后求和，就是这个基因集在该样本中的活性分数。分数高 = 该通路整体上调。</p>'
    + '<p><b>和 GSEA 的区别</b>：GSEA 比的是两组，看一个基因集在两端的富集；ssGSEA 只用一个样本内部的排序，'
    + '所以能把"通路活性"变成一个可以逐样本比较的数值——代价是失去了组间显著性的直接含义。</p>'
    + '<p><b>分数怎么用</b>：同一基因集在不同样本之间可以比大小；<b>不同基因集之间不要直接比</b>，'
    + '因为原始累积和没有做跨集标准化。要做跨集比较，请自行按行 z-score。</p>'
    + '<p><b>引用</b>：Barbie DA, Tamayo P, Boehm JS, et al. Systematic RNA interference reveals that '
    + 'oncogenic KRAS-driven cancers require TBK1. <i>Nature</i> 2009, 462(7269):108–112；'
    + 'Hänzelmann S, Castelo R, Guinney J. GSVA: gene set variation analysis for microarray and RNA-seq data. '
    + '<i>BMC Bioinformatics</i> 2013, 14:7.</p>'
    + '</div>');

  function heat(res) {
    const W = S.style.width, H = Math.max(320, S.style.height);
    const rows = res.rows.slice(0, 40), cols = res.samples;
    const M = { l: 190, r: 92, t: 36, b: 56 };
    const cw = (W - M.l - M.r) / Math.max(cols.length, 1);
    const ch = (H - M.t - M.b) / Math.max(rows.length, 1);
    /* 行 z-score，跨基因集不可比，热图必须按行标准化才有意义 */
    const zrows = rows.map((r) => {
      const m = r.values.reduce((a, b) => a + b, 0) / r.values.length;
      const sd = Math.sqrt(r.values.reduce((a, b) => a + (b - m) ** 2, 0) / Math.max(r.values.length - 1, 1)) || 1;
      return r.values.map((v) => (v - m) / sd);
    });
    const col = (t) => {
      const lo = [44, 95, 158], mid = [255, 255, 255], hi = [192, 57, 43];
      const k = Math.max(-1, Math.min(1, t));
      const a = k < 0 ? mid : mid, b = k < 0 ? lo : hi, w = Math.abs(k);
      return 'rgb(' + [0, 1, 2].map((i) => Math.round(a[i] * (1 - w) + b[i] * w)).join(',') + ')';
    };
    const p = ['<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H + '">'];
    p.push('<rect width="' + W + '" height="' + H + '" fill="#fff"/>');
    p.push('<text x="' + W / 2 + '" y="22" font-family="Arial" font-size="13" font-weight="600" fill="#333" text-anchor="middle">ssGSEA score（按行 z-score）</text>');
    rows.forEach((r, i) => {
      const label = r.name.length > 34 ? r.name.slice(0, 33) + '…' : r.name;
      p.push('<text x="' + (M.l - 8) + '" y="' + (M.t + i * ch + ch / 2 + 3.5).toFixed(1)
        + '" font-family="Arial" font-size="9" fill="#333" text-anchor="end">' + TK.esc(label) + '</text>');
      cols.forEach((c, j) => {
        p.push('<rect x="' + (M.l + j * cw).toFixed(1) + '" y="' + (M.t + i * ch).toFixed(1)
          + '" width="' + cw.toFixed(1) + '" height="' + ch.toFixed(1) + '" fill="' + col(zrows[i][j]) + '"><title>'
          + TK.esc(r.name + ' · ' + c + '：' + r.values[j].toFixed(3)) + '</title></rect>');
      });
    });
    cols.forEach((c, j) => {
      p.push('<text x="' + (M.l + j * cw + cw / 2).toFixed(1) + '" y="' + (H - M.b + 16)
        + '" font-family="Arial" font-size="10" fill="#333" text-anchor="middle">' + TK.esc(c) + '</text>');
    });
    /* 色标 */
    const cbX = W - M.r + 18, cbY = M.t, cbH = Math.min(160, H - M.t - M.b), cbW = 11;
    for (let i = 0; i < 30; i++) {
      p.push('<rect x="' + cbX + '" y="' + (cbY + cbH * i / 30).toFixed(1) + '" width="' + cbW + '" height="' + (cbH / 30 + 0.5).toFixed(1)
        + '" fill="' + col(1 - (i + 0.5) / 30 * 2) + '"/>');
    }
    [-2, -1, 0, 1, 2].forEach((v, k) => {
      p.push('<text x="' + (cbX + cbW + 4) + '" y="' + (cbY + cbH * k / 4 + 3.5).toFixed(1)
        + '" font-family="Arial" font-size="8" fill="#555">' + v + '</text>');
    });
    p.push('</svg>');
    return p.join('');
  }

  function paint() {
    if (!S.res) return;
    const r = S.res;
    ui.setChips('<span class="chip">基因 <b>' + r.meta.nGenes + '</b></span>'
      + '<span class="chip">样本 <b>' + r.meta.nSamples + '</b></span>'
      + '<span class="chip">基因集 <b>' + r.meta.nKept + '</b>/' + r.meta.nSets + '</span>'
      + '<span class="chip">' + TK.esc(S.params.db === 'CUSTOM' ? '自定义 gmt' : 'GO BP') + '</span>');
    const drop = r.meta.nDropped;
    ui.setStatus('命中 ≥ ' + r.meta.minOverlap + ' 个基因的基因集 ' + r.meta.nKept + ' 个'
      + (drop ? '；其余 ' + drop + ' 个因命中不足未计算' : '')
      + (r.meta.nKept < 5 ? '——命中太少，建议换全转录组数据而非差异基因子集' : ''));

    if (S.fig === 'heat') { ui.setPlot(heat(r)); return; }
    const rows = r.rows.slice(0, 200);
    ui.setPlot('<div class="tk-table" style="max-height:100%;overflow:auto"><table><thead><tr><th>基因集</th>'
      + '<th>命中</th>' + r.samples.map((s) => '<th>' + TK.esc(s) + '</th>').join('') + '</tr></thead><tbody>'
      + rows.map((x) => '<tr><td>' + TK.esc(x.name) + '</td><td>' + x.overlap + '</td>'
        + x.values.map((v) => '<td>' + v.toFixed(2) + '</td>').join('') + '</tr>').join('')
      + '</tbody></table></div>');
  }

  function run() {
    const txt = view.querySelector('#sg-1').value;
    if (!txt.trim()) { Tools.toast('先上传或粘贴表达矩阵', true); return; }
    const toRows = (t) => String(t).replace(/^\ufeff/, '').split(/\r?\n/).filter((l) => l.trim())
      .map((l) => l.split(/\t|,/).map((s) => s.trim()));
    let sets = null;
    if (S.params.db === 'CUSTOM') {
      sets = S.customSets;
      if (!sets || !sets.length) { Tools.toast('选了自定义库，但还没上传 gmt', true); return; }
    } else {
      sets = S.sets;
      if (!sets) { Tools.toast('内置基因集还没加载完，稍后再试', true); return; }
    }
    try {
      const expr = SG.parseExpr(toRows(txt));
      S.res = SG.score(expr, sets, { minOverlap: S.params.minOverlap, alpha: S.params.alpha });
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      Tools.toast(err.message, true);
    }
  }

  ui.bind(S, (path) => { if (path.indexOf('params.') === 0) run(); });
  view.querySelector('#sg-db').addEventListener('change', (e) => { S.params.db = e.target.value; run(); });
  view.querySelector('#sg-species').addEventListener('change', (e) => {
    S.params.species = e.target.value;
    if (e.target.value !== 'human') {
      Tools.toast('内置 GO 是人源注释；其他物种请上传对应 gmt 并选「自定义」', true);
    }
    run();
  });
  view.querySelector('#sg-figs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-fig]');
    if (!b) return;
    S.fig = b.dataset.fig;
    view.querySelectorAll('#sg-figs .tk-figbtn').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.querySelector('#sg-run').addEventListener('click', run);
  view.querySelector('#sg-demo').addEventListener('click', loadDemo);
  view.querySelector('#sg-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(SG.toCsv(S.res), 'ssGSEA_score_' + Tools.stamp() + '.csv');
  });
  Tools.dropzone(view.querySelector('#sg-drop'), '.csv,.tsv,.txt,.xlsx', async (file) => {
    try {
      const text = /\.(xlsx|xls)$/i.test(file.name)
        ? (await XLSXRead(file)).map((r) => r.join('\t')).join('\n')
        : await file.text();
      view.querySelector('#sg-1').value = text.replace(/^\ufeff/, '').split(/\r?\n/)
        .filter((l) => l.trim()).map((l) => l.split(',').join('\t')).join('\n');
      Tools.toast('已载入 ' + file.name);
      run();
    } catch (err) { Tools.toast('读取失败：' + err.message, true); }
  });
  Tools.dropzone(view.querySelector('#sg-gmt'), '.gmt,.txt', async (file) => {
    try {
      const text = await file.text();
      S.customSets = SG.parseGmt(text);
      if (!S.customSets.length) throw new Error('没解析出基因集：确认是 tab 分隔的 gmt');
      view.querySelector('#sg-db').value = 'CUSTOM';
      S.params.db = 'CUSTOM';
      Tools.toast('已载入 ' + S.customSets.length + ' 个基因集');
      run();
    } catch (err) { Tools.toast('gmt 读取失败：' + err.message, true); }
  });

  ui.onExport(() => 'ssGSEA_' + S.fig + '_' + Tools.stamp());

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/ssgsea/demo_expr.csv', { cache: 'no-store' })).text();
      view.querySelector('#sg-1').value = txt.replace(/^\ufeff/, '').split(/\r?\n/)
        .filter((l) => l.trim()).map((l) => l.split(',').join('\t')).join('\n');
      run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  (async function init() {
    try {
      const d = await (await fetch('/static/tools/ssgsea/genesets_go.json', { cache: 'no-store' })).json();
      S.sets = d.sets || [];
      await loadDemo();
    } catch (err) {
      console.error(err);
      ui.setStatus('内置基因集加载失败：' + err.message);
    }
  })();
};
