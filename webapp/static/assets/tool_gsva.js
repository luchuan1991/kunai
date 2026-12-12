/* GSVA（基因集变异分析）：表达矩阵 + 两组 → 每样本每基因集评分 → 组间 t 检验 → 双色条形图
 * 纯前端计算（复用 ssGSEA 的秩和评分），基因集库按物种从 /static/tools/gsva/sets_{sp}.json 取。
 */
Pages.tool_gsva = function (view, it) {
  const S = {
    res: null, fig: 'bar', sets: null, setsKey: '', custom: null,
    params: { db: 'GO', species: 'hsa', topN: 20, minOverlap: 2 },
    style: Object.assign({}, GSVA.DEFAULTS, {
      title: '', width: 820, height: 640, topN: 20, xLabel: 't value', yLabel: 'Gene set',
    }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '表达矩阵 → 基因集评分 → 两组 Welch t 检验 → 按 |t| 排序的前 N 条',
  });

  const stage = view.querySelector('.tk-stage');
  stage.insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="gs-figs">'
    + '<button class="tk-figbtn on" data-fig="bar">条形图</button>'
    + '<button class="tk-figbtn" data-fig="table">结果表</button></div>');

  ui.pane('数据',
    '<div class="tk-drop" id="gs-drop">数据一：基因 × 样本表达矩阵（Excel / CSV）</div>'
    + '<textarea class="tk-input tk-area" id="gs-1" spellcheck="false" style="height:96px" '
    + 'placeholder="gene_id&#9;A1&#9;A2&#9;B1&#10;Itm2a&#9;1.88&#9;2.05&#9;0.15"></textarea>'
    + '<div class="tk-drop" id="gs-drop2">数据二：样本 / 分组（恰好两组，第一组=实验组）</div>'
    + '<textarea class="tk-input tk-area" id="gs-2" spellcheck="false" style="height:64px" '
    + 'placeholder="A1&#9;T&#10;A2&#9;T&#10;B1&#9;CK"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="gs-run">跑 GSVA</button>'
    + '<button class="btn sm" id="gs-demo">示例数据</button>'
    + '<button class="btn sm" id="gs-demo2">模拟全转录组</button>'
    + '<button class="btn sm" id="gs-csv">导出表格</button></div>'
    + '<div class="tk-table" id="gs-table" style="max-height:220px"></div>'
    + '<div class="tk-hint">「示例数据」是你上传的 25 基因矩阵（命中少、只能看方向）；'
    + '「模拟全转录组」是 2,670 基因 × 12 样本的模拟矩阵，用来看完整效果。</div>');

  ui.pane('参数',
    TK.field({ key: 'params.db', label: '数据库', type: 'select',
      options: [{ v: 'GO', t: 'GO（生物过程）' }, { v: 'KEGG', t: 'KEGG 通路' },
        { v: 'MSigDB', t: 'MSigDB Hallmark' }, { v: 'CUSTOM', t: '自定义 gmt' }] }, S.params.db)
    + '<div class="tk-field"><label>物种</label><select class="tk-input" id="gs-sp"></select></div>'
    + '<div class="tk-drop" id="gs-gmt">自定义基因集：上传 .gmt（每行 名称 描述 基因1 基因2 …）</div>'
    + TK.field({ key: 'style.topN', label: '绘图条目数', type: 'number', num: true, min: 5, max: 60 }, S.style.topN)
    + TK.field({ key: 'params.minOverlap', label: '最小命中基因数', type: 'number', num: true, min: 1, max: 20 }, S.params.minOverlap)
    + TK.field({ key: 'style.alpha', label: '秩权重 α', type: 'range', min: 0, max: 1, step: 0.05 }, S.style.alpha)
    + '<div class="tk-note" id="gs-dbnote"></div>');

  ui.pane('样式',
    '<div class="tk-grid2">'
    + TK.field({ key: 'style.upColor', label: 'UP', type: 'color' }, S.style.upColor)
    + TK.field({ key: 'style.downColor', label: 'DOWN', type: 'color' }, S.style.downColor)
    + '</div>'
    + TK.field({ key: 'style.labelSize', label: '基因集字号', type: 'range', min: 7, max: 15, step: 0.5 }, S.style.labelSize)
    + TK.field({ key: 'style.truncate', label: '名字截断', type: 'range', min: 16, max: 80, step: 2 }, S.style.truncate)
    + TK.field({ key: 'style.barH', label: '条高占比', type: 'range', min: 0.3, max: 0.9, step: 0.02 }, S.style.barH)
    + TK.field({ key: 'style.showValue', label: '条末标数值', type: 'switch' }, S.style.showValue)
    + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
    + TK.field({ key: 'style.title', label: '标题', type: 'text' }, S.style.title)
    + TK.field({ key: 'style.xLabel', label: 'X 轴标题', type: 'text' }, S.style.xLabel)
    + TK.field({ key: 'style.yLabel', label: 'Y 轴标题', type: 'text' }, S.style.yLabel)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 460 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>算的是什么</b>：对每个样本单独给每条基因集打分（基因按表达量排序后做加权累积和，'
    + 'α=0.75 即 GSVA 的 ssGSEA 实现），得到「基因集 × 样本」矩阵；'
    + '再按分组做 Welch t 检验，t &gt; 0 记为 UP、t &lt; 0 为 DOWN，按 |t| 排序取前 N 条。</p>'
    + '<p><b>与 R 的差别</b>：limma::gsva 默认用 kernel 密度法（method="gsva"），本页用 '
    + 'method="ssgsea" 的秩和法。两者方向与排序高度一致，但数值不可逐位对应；'
    + '写方法段请写成「GSVA（ssGSEA 评分法）」，并声明没有用默认 kernel 法。</p>'
    + '<p><b>分组方向</b>：分组表里先出现的组当实验组，t &gt; 0 表示该基因集在实验组更高。'
    + '每组至少 2 个样本，建议 ≥3。</p>'
    + '<p><b>样本少时别过度解读</b>：n=3 vs 3 时 t 值本身方差极大，|t| 排前几名换一批样本可能就换人了。'
    + '要下结论请用更大的队列，或把 GSVA 分数矩阵导出后自己做线性模型/协变量校正。</p>'
    + '<p><b>基因集库</b>：GO 生物过程每个物种取 300 条规模适中的术语；KEGG 人/小鼠全量；'
    + 'MSigDB Hallmark 50 条（仅人）。MSigDB 官方需登录下载，这里取的是公开的 hallmark 子集。</p>'
    + '<p><b>数据要求</b>：第一列基因符号（大小写不敏感），不能有重复基因；'
    + '数值可以是原始表达量或已取对数——评分只用到样本内的排序，取对数不改变名次。</p>'
    + '</div>');

  function paint() {
    if (!S.res) return;
    if (S.fig === 'table') {
      ui.setPlot(tableHtml(S.res));
    } else {
      ui.setPlot(GSVA.render(S.res, Object.assign({}, S.style, { topN: S.style.topN })));
    }
    const r = S.res;
    const up = r.rows.slice(0, S.style.topN).filter((x) => x.t > 0).length;
    const dn = r.rows.slice(0, S.style.topN).length - up;
    ui.setChips('<span class="chip ' + (r.rows.length ? 'ok' : 'warn') + '">基因 <b>' + r.nGenes + '</b></span>'
      + '<span class="chip">样本 <b>' + r.nSamples + '</b>（' + r.nCase + ' vs ' + r.nCtrl + '）</span>'
      + '<span class="chip">' + TK.esc(r.design) + '</span>'
      + '<span class="chip">基因集 <b>' + r.nSets + '</b>' + (r.nDropped ? '（丢弃 ' + r.nDropped + '）' : '') + '</span>'
      + '<span class="chip">前 ' + S.style.topN + ' 条 UP/DOWN <b>' + up + '/' + dn + '</b></span>');
    ui.setStatus('按 |t| 排序；α=' + r.alpha + '，最小命中 ' + r.minOverlap + ' 个基因'
      + (r.rows[0] && r.rows[0].overlap <= 2 ? '；注意：当前命中基因很少，结果仅供看方向' : ''));
    const tbl = view.querySelector('#gs-table');
    if (tbl) {
      tbl.innerHTML = '<table><thead><tr><th>基因集</th><th>t</th><th>p</th><th>命中</th></tr></thead><tbody>'
        + r.rows.slice(0, 30).map((x) => '<tr>'
          + '<td style="white-space:normal;max-width:150px">' + TK.esc(x.name) + '</td>'
          + '<td>' + x.t.toFixed(2) + '</td>'
          + '<td>' + (x.p < 1e-4 ? x.p.toExponential(1) : x.p.toFixed(4)) + '</td>'
          + '<td>' + x.overlap + '</td></tr>').join('')
        + '</tbody></table>';
    }
  }

  function tableHtml(res) {
    return '<div class="tk-table" style="max-height:100%;overflow:auto">'
      + '<table><thead><tr><th>基因集</th><th>t 值</th><th>p</th><th>q(BH)</th>'
      + '<th>实验组均值</th><th>对照组均值</th><th>差值</th><th>命中基因数</th></tr></thead><tbody>'
      + res.rows.map((x) => '<tr>'
        + '<td style="white-space:normal;min-width:220px">' + TK.esc(x.name) + '</td>'
        + '<td>' + x.t.toFixed(3) + '</td>'
        + '<td>' + x.p.toExponential(2) + '</td><td>' + x.q.toExponential(2) + '</td>'
        + '<td>' + x.meanCase.toFixed(3) + '</td><td>' + x.meanCtrl.toFixed(3) + '</td>'
        + '<td>' + x.diff.toFixed(3) + '</td><td>' + x.overlap + '</td></tr>').join('')
      + '</tbody></table></div>';
  }

  /* ---------------- 基因集库 ---------------- */
  async function ensureSets() {
    if (S.params.db === 'CUSTOM') {
      if (!S.custom || !S.custom.length) throw new Error('自定义库还没上传 gmt');
      return S.custom;
    }
    const sp = S.params.species;
    const key = sp + '|' + S.params.db;
    if (S.setsKey === key && S.sets) return S.sets;
    let lib;
    try {
      const r = await fetch('/static/tools/gsva/sets_' + sp + '.json', { cache: 'force-cache' });
      if (!r.ok) throw new Error('HTTP ' + r.status);
      lib = await r.json();
    } catch (err) {
      throw new Error('物种 ' + sp + ' 的基因集库取不到（' + err.message + '），请换物种或上传 gmt');
    }
    const sets = lib[S.params.db];
    if (!sets || !sets.length) {
      const has = Object.keys(lib).filter((k) => (lib[k] || []).length);
      throw new Error('该物种没有 ' + S.params.db + ' 库，可选：' + has.join(' / '));
    }
    S.sets = sets;
    S.setsKey = key;
    return sets;
  }

  async function run() {
    const t1 = view.querySelector('#gs-1').value;
    const t2 = view.querySelector('#gs-2').value;
    if (!t1.trim() || !t2.trim()) { Tools.toast('表达矩阵和分组表都需要', true); return; }
    const toRows = (txt) => String(txt).replace(/^\ufeff/, '').split(/\r?\n/).filter((l) => l.trim())
      .map((l) => l.split(/\t|,/).map((s) => s.trim()));
    ui.setStatus('计算中…');
    try {
      const sets = await ensureSets();
      const expr = GSVA.parseExpr(toRows(t1));
      const grp = GSVA.parseGroup(toRows(t2), expr.samples);
      S.res = GSVA.analyze(expr, grp, sets, {
        minOverlap: S.params.minOverlap, alpha: S.style.alpha,
      });
      paint();
      if (grp.missing.length) {
        Tools.toast(grp.missing.length + ' 个样本在矩阵里找不到：' + grp.missing.slice(0, 3).join('、'), true);
      }
      if (S.res.rows[0] && S.res.rows[0].overlap <= 2) {
        Tools.toast('命中基因太少（' + S.res.rows[0].overlap + ' 个），结果只能看方向', true);
      }
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      Tools.toast('GSVA 失败：' + err.message, true);
    }
  }

  ui.bind(S, (path) => {
    if (path === 'params.db' || path === 'params.species') { S.sets = null; run(); return; }
    if (path.indexOf('params.') === 0) run(); else paint();
  });

  view.querySelector('#gs-figs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-fig]');
    if (!b) return;
    S.fig = b.dataset.fig;
    view.querySelectorAll('#gs-figs .tk-figbtn').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.querySelector('#gs-run').addEventListener('click', run);
  view.querySelector('#gs-csv').addEventListener('click', () => {
    if (!S.res) return;
    Tools.download(GSVA.tableCsv(S.res), 'gsva_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gs-demo').addEventListener('click', () => loadDemo('demo'));
  view.querySelector('#gs-demo2').addEventListener('click', () => loadDemo('sim'));

  Tools.dropzone(view.querySelector('#gs-drop'), '.csv,.tsv,.txt,.xlsx', async (f) => {
    try {
      const rows = await XLSXRead(f);
      view.querySelector('#gs-1').value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (err) { Tools.toast('读取失败：' + err.message, true); }
  });
  Tools.dropzone(view.querySelector('#gs-drop2'), '.csv,.tsv,.txt,.xlsx', async (f) => {
    try {
      const rows = await XLSXRead(f);
      view.querySelector('#gs-2').value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (err) { Tools.toast('读取失败：' + err.message, true); }
  });
  Tools.dropzone(view.querySelector('#gs-gmt'), '.gmt,.txt', async (f) => {
    try {
      const text = await f.text();
      const sets = SG.parseGmt(text);
      if (!sets.length) throw new Error('gmt 里没有解析出基因集');
      S.custom = sets;
      S.params.db = 'CUSTOM';
      const sel = view.querySelector('#f_params_db');
      if (sel) sel.value = 'CUSTOM';
      Tools.toast('已载入 ' + sets.length + ' 条自定义基因集');
      run();
    } catch (err) { Tools.toast('gmt 读取失败：' + err.message, true); }
  });

  ui.onExport(() => 'gsva_' + Tools.stamp());

  async function loadDemo(kind) {
    const pair = kind === 'sim'
      ? ['demo_expr_sim.csv', 'demo_group_sim.csv']
      : ['demo_expr.csv', 'demo_group.csv'];
    try {
      const [a, b] = await Promise.all(pair.map((f) => fetch('/static/tools/gsva/' + f).then((r) => r.text())));
      view.querySelector('#gs-1').value = a.replace(/^\ufeff/, '').trim();
      view.querySelector('#gs-2').value = b.replace(/^\ufeff/, '').trim();
      run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  (async function init() {
    const sel = view.querySelector('#gs-sp');
    const species = [
      ['hsa', '人 Homo sapiens'], ['mmu', '小鼠 Mus musculus'], ['rno', '大鼠 Rattus norvegicus'],
      ['dme', '果蝇 Drosophila melanogaster'], ['dre', '斑马鱼 Danio rerio'], ['bta', '牛 Bos taurus'],
      ['cfa', '犬 Canis lupus familiaris'], ['gga', '鸡 Gallus gallus'],
    ];
    sel.innerHTML = species.map((s) => '<option value="' + s[0] + '"'
      + (s[0] === S.params.species ? ' selected' : '') + '>' + TK.esc(s[1]) + '</option>').join('');
    view.querySelector('#gs-dbnote').innerHTML =
      'GO 覆盖 8 个物种（每物种 300 条 BP 术语）；KEGG 只有人（306 条）和小鼠（288 条）；'
      + 'MSigDB Hallmark 只有人（50 条）。猿猴在 GO 官方没有公开注释，未提供。';
    loadDemo('demo');
  })();
};
