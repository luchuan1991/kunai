/* GSEA（基因集富集分析）：表达矩阵 + 两组 → 逐基因排序指标 → 基因集 ES/NES → 汇总曲线 + 单集三面板
 * 纯前端计算；基因集库按物种从 /static/tools/gsea/sets_{sp}.json 取。
 */
Pages.tool_gsea = function (view, it) {
  const S = {
    res: null, sets: null, setsKey: '', custom: null,
    fig: 'summary', pick: 0,
    params: { db: 'GO', species: 'hsa', idType: 'ENSEMBL', metric: 'sig2noise', minSize: 10, maxSize: 1000, topN: 20 },
    style: Object.assign({}, GSEA.DEFAULTS, {
      title: '', width: 760, height: 620, showTop: 8, showP: true,
    }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '全基因组排序 → 基因集 running sum → ES/NES → 汇总曲线与单集富集图',
  });

  const stage = view.querySelector('.tk-stage');
  stage.insertAdjacentHTML('afterbegin',
    '<div id="gsea-picker" style="display:none;margin:4px 0 6px">'
    + '<select class="tk-input" id="gsea-pick" style="width:100%"></select></div>'
    + '<div class="tk-figs" id="gs-figs">'
    + '<button class="tk-figbtn on" data-fig="summary">汇总图</button>'
    + '<button class="tk-figbtn" data-fig="one">单集图</button>'
    + '<button class="tk-figbtn" data-fig="table">结果表</button></div>');

  ui.pane('数据',
    '<div class="tk-drop" id="gsea-drop1">数据一：基因 × 样本表达矩阵（第一列 Ensembl ID / 符号）</div>'
    + '<textarea class="tk-input tk-area" id="gsea-1" spellcheck="false" style="height:96px" '
    + 'placeholder="name&#9;A1&#9;A2&#9;B1&#10;ENSG00000121410&#9;749.4&#9;701.8&#9;817.3"></textarea>'
    + '<div class="tk-drop" id="gsea-drop2">数据二：样本 / 分组（恰好两组，第一组=实验组）</div>'
    + '<textarea class="tk-input tk-area" id="gsea-2" spellcheck="false" style="height:64px" '
    + 'placeholder="A1&#9;A&#10;A2&#9;A&#10;B1&#9;B"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="gsea-run">跑 GSEA</button>'
    + '<button class="btn sm" id="gsea-demo">示例数据</button>'
    + '<button class="btn sm" id="gsea-csv">导出表格</button></div>'
    + '<div class="tk-table" id="gsea-table" style="max-height:220px"></div>'
    + '<div class="tk-hint">「示例数据」是 998 个 Ensembl 基因 × 6 样本（A1-3 vs B1-3）。'
    + 'GSEA 需要全转录组排序，基因数太少（<500）时结果不可靠。</div>');

  ui.pane('参数',
    TK.field({ key: 'params.db', label: '数据库', type: 'select',
      options: [{ v: 'GO', t: 'GO 生物过程' }, { v: 'KEGG', t: 'KEGG 通路' },
        { v: 'Reactome', t: 'Reactome' }, { v: 'DO', t: 'DO 疾病本体' },
        { v: 'MSigDB', t: 'MSigDB Hallmark' }, { v: 'CUSTOM', t: '自定义 gmt' }] }, S.params.db)
    + '<div class="tk-field"><label>物种</label><select class="tk-input" id="gsea-sp"></select></div>'
    + TK.field({ key: 'params.idType', label: 'ID 类型', type: 'select',
      options: [{ v: 'ENSEMBL', t: 'ENSEMBL' }, { v: 'SYMBOL', t: 'SYMBOL' }] }, S.params.idType)
    + TK.field({ key: 'params.metric', label: '基因排序方式', type: 'select',
      options: [{ v: 'sig2noise', t: 'sig2noise（差值/标准差）' }, { v: 'ttest', t: 't-test' },
        { v: 'fc', t: 'fc（组间比值）' }, { v: 'log2fc', t: 'log2fc' }] }, S.params.metric)
    + '<div class="tk-grid2">'
    + TK.field({ key: 'params.minSize', label: '基因集下限', type: 'number', num: true, min: 5, max: 500 }, S.params.minSize)
    + TK.field({ key: 'params.maxSize', label: '基因集上限', type: 'number', num: true, min: 50, max: 5000, step: 50 }, S.params.maxSize)
    + '</div>'
    + TK.field({ key: 'style.topN', label: '输出 ES 图数量', type: 'number', num: true, min: 5, max: 100 }, S.style.topN)
    + TK.field({ key: 'style.showTop', label: '汇总图画几条曲线', type: 'number', num: true, min: 2, max: 15 }, S.style.showTop)
    + TK.field({ key: 'style.showP', label: '图例显示 P 值', type: 'switch' }, S.style.showP)
    + '<div class="tk-drop" id="gsea-gmt">自定义基因集：上传 .gmt</div>'
    + '<div class="tk-note" id="gsea-dbnote"></div>');

  ui.pane('样式',
    TK.field({ key: 'style.title', label: '标题', type: 'text' }, S.style.title)
    + TK.field({ key: 'style.labelSize', label: '字号', type: 'range', min: 7, max: 14, step: 0.5 }, S.style.labelSize)
    + TK.field({ key: 'style.xLabel', label: 'X 轴标题', type: 'text' }, S.style.xLabel)
    + TK.field({ key: 'style.yLabel', label: 'Y 轴标题', type: 'text' }, S.style.yLabel)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 520 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 380 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>算的是什么</b>：先给每个基因算一个「两组差异」指标（默认 sig2noise =（均值差）/（标准差之和）），'
    + '按指标降序排成全基因组排序表；每个基因集沿表做 running sum（命中加分、未命中减分），'
    + '最大偏离即 ES；再用同规模随机基因集的经验零分布标准化成 NES。</p>'
    + '<p><b>三个统计量</b>：ES 是曲线峰值；NES = ES / 同规模随机集合的平均 |ES|，'
    + '正值表示该基因集在实验组一侧富集；p 由零分布的正态近似给出（见下），q 是 BH 校正。</p>'
    + '<p><b>p 值不是 fgsea 的精确置换 p</b>：标准 GSEA 用「样本标签置换」，'
    + '但 3 vs 3 只有 20 种排列、完全不够；本页用「同规模随机基因集」当零分布（每档 300 次），'
    + '再用均值/标准差做正态近似。基因集内基因彼此相关时，这种零分布偏窄，p 会偏小。'
    + '结论请以 |NES| 与排序位置为主，p 作为参考。</p>'
    + '<p><b>leading edge</b>：对 ES 贡献最大的那批基因（正 ES 取峰值左侧、负 ES 取右侧）。'
    + 'tags = 核心基因占该基因集比例，list = 占全部基因比例，signal = 二者合成的富集信号强度。</p>'
    + '<p><b>怎么读单集图</b>：上=ES 曲线（灰虚线是 0，竖虚线是峰值位置），中=命中条形码，'
    + '下=排序指标（左高右低）。曲线整体向右下走=基因集成员集中在低指标端，'
    + '结合标题里「在 A 组 / B 组高表达」一句判断方向。</p>'
    + '<p><b>数据要求</b>：全转录组（建议 ≥ 5,000 基因）；基因数太少时 ES 的波动极大，'
    + '页面会直接拒绝（<50 个可排序基因）或提示不可靠。</p>'
    + '<p><b>基因集库</b>：GO（8 物种，各 2000 条 BP 术语）、KEGG（人 312 / 小鼠 294）、'
    + 'Reactome（人 1451）、DO（人 800）、MSigDB Hallmark（人 50）、自定义 gmt。'
    + '猿猴无 GO 公开注释，未提供。</p>'
    + '</div>');

  function paint() {
    if (!S.res) return;
    if (S.fig === 'table') {
      ui.setPlot(tableHtml(S.res));
    } else if (S.fig === 'one') {
      ui.setPlot(GSEA.renderOne(S.res, Math.min(S.pick, S.res.rows.length - 1), S.style));
    } else {
      ui.setPlot(GSEA.renderSummary(S.res, S.style));
    }
    const r = S.res;
    const sig = r.rows.filter((x) => Math.abs(x.nes) > 1 && x.p < 0.05).length;
    ui.setChips('<span class="chip ' + (r.rows.length ? 'ok' : 'warn') + '">基因 <b>' + r.nGenes + '</b></span>'
      + '<span class="chip">可排序 <b>' + r.nRanked + '</b>' + (r.unmapped ? '（未映射 ' + r.unmapped + '）' : '') + '</span>'
      + '<span class="chip">' + TK.esc(r.design) + ' ' + r.nCase + 'v' + r.nCtrl + '</span>'
      + '<span class="chip">参与基因集 <b>' + r.nSets + '</b>/' + r.nSetsAll + '</span>'
      + '<span class="chip">|NES|&gt;1 且 p&lt;0.05 <b>' + sig + '</b></span>');
    ui.setStatus('排序方式 ' + r.metric + '；基因集范围 ' + r.minSize + '–' + r.maxSize
      + '；零分布每档 ' + r.perm + ' 次；按 p 排序');

    /* 单集图的下拉选择器 */
    const picker = view.querySelector('#gsea-picker');
    if (picker) picker.style.display = S.fig === 'one' ? '' : 'none';
    const sel = view.querySelector('#gsea-pick');
    if (sel) {
      sel.innerHTML = r.rows.slice(0, S.style.topN).map((x, i) =>
        '<option value="' + i + '"' + (i === S.pick ? ' selected' : '') + '>' + (i + 1) + '. '
        + TK.esc(x.name.slice(0, 46)) + '（NES ' + x.nes.toFixed(2) + '）</option>').join('');
    }
    const tbl = view.querySelector('#gsea-table');
    if (tbl) {
      tbl.innerHTML = '<table><thead><tr><th>基因集</th><th>NES</th><th>p</th><th>q</th><th>size</th></tr></thead><tbody>'
        + r.rows.slice(0, 30).map((x) => '<tr>'
          + '<td style="white-space:normal;max-width:150px">' + TK.esc(x.name) + '</td>'
          + '<td>' + x.nes.toFixed(2) + '</td><td>'
          + (x.p < 1e-3 ? x.p.toExponential(1) : x.p.toFixed(3)) + '</td>'
          + '<td>' + (x.q < 1e-3 ? x.q.toExponential(1) : x.q.toFixed(3)) + '</td>'
          + '<td>' + x.size + '</td></tr>').join('')
        + '</tbody></table>';
    }
  }

  function tableHtml(res) {
    return '<div class="tk-table" style="max-height:100%;overflow:auto">'
      + '<table><thead><tr><th>基因集</th><th>size</th><th>ES</th><th>NES</th><th>p</th><th>q</th>'
      + '<th>峰值位置</th><th>tags</th><th>list</th><th>signal</th><th>leading edge</th></tr></thead><tbody>'
      + res.rows.map((x) => '<tr>'
        + '<td style="white-space:normal;min-width:220px">' + TK.esc(x.name) + '</td>'
        + '<td>' + x.size + '</td><td>' + x.es.toFixed(3) + '</td><td>' + x.nes.toFixed(2) + '</td>'
        + '<td>' + x.p.toExponential(2) + '</td><td>' + x.q.toExponential(2) + '</td>'
        + '<td>' + x.peakRank + '</td>'
        + '<td>' + (x.tags * 100).toFixed(1) + '%</td><td>' + (x.list * 100).toFixed(1) + '%</td>'
        + '<td>' + (x.signal * 100).toFixed(1) + '%</td>'
        + '<td style="white-space:nowrap;max-width:260px;overflow:hidden;text-overflow:ellipsis;color:#5b6472"'
        + ' title="' + TK.esc(x.leadingEdge.join(', ')) + '">'
        + TK.esc(x.leadingEdge.slice(0, 8).join(', ')) + (x.leadingEdge.length > 8 ? ' …' : '')
        + '</td></tr>').join('')
      + '</tbody></table></div>';
  }

  /* ---------------- 基因集库 ---------------- */
  async function ensureSets() {
    if (S.params.db === 'CUSTOM') {
      if (!S.custom || !S.custom.length) throw new Error('自定义库还没上传 gmt');
      return { sets: S.custom, ens2sym: S.sets && S.sets.ens2sym };
    }
    const sp = S.params.species;
    const key = sp;
    if (S.setsKey !== key) {
      let lib;
      try {
        const r = await fetch('/static/tools/gsea/sets_' + sp + '.json', { cache: 'force-cache' });
        if (!r.ok) throw new Error('HTTP ' + r.status);
        lib = await r.json();
      } catch (err) {
        throw new Error('物种 ' + sp + ' 的基因集库取不到（' + err.message + '），请换物种或上传 gmt');
      }
      S.sets = lib;
      S.setsKey = key;
    }
    const sets = S.sets[S.params.db];
    if (!sets || !sets.length) {
      const has = Object.keys(S.sets).filter((k) => Array.isArray(S.sets[k]) && S.sets[k].length);
      throw new Error('该物种没有 ' + S.params.db + ' 库，可选：' + has.join(' / '));
    }
    return { sets, ens2sym: S.sets.ens2sym };
  }

  async function run() {
    const t1 = view.querySelector('#gsea-1').value;
    const t2 = view.querySelector('#gsea-2').value;
    if (!t1.trim() || !t2.trim()) { Tools.toast('表达矩阵和分组表都需要', true); return; }
    const toRows = (txt) => String(txt).replace(/^\ufeff/, '').split(/\r?\n/).filter((l) => l.trim())
      .map((l) => l.split(/\t|,/).map((s) => s.trim()));
    ui.setStatus('计算中…');
    try {
      const lib = await ensureSets();
      const expr = GSEA.parseExpr(toRows(t1));
      const grp = GSEA.parseGroup(toRows(t2), expr.samples);
      S.res = GSEA.analyze(expr, grp, lib.sets, {
        metric: S.params.metric, minSize: S.params.minSize, maxSize: S.params.maxSize,
        ens2sym: lib.ens2sym, idType: S.params.idType,
      });
      S.pick = 0;
      paint();
      if (S.res.unmapped > S.res.nGenes * 0.5) {
        Tools.toast(S.res.unmapped + ' 个基因没映射上，检查 ID 类型是否选错', true);
      }
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      Tools.toast('GSEA 失败：' + err.message, true);
    }
  }

  ui.bind(S, (path) => {
    if (path === 'params.db' || path === 'params.species') { S.setsKey = ''; run(); return; }
    if (path.indexOf('params.') === 0) run(); else paint();
  });

  view.querySelector('#gs-figs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-fig]');
    if (!b) return;
    S.fig = b.dataset.fig;
    view.querySelectorAll('#gs-figs .tk-figbtn').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.querySelector('#gsea-pick').addEventListener('change', (ev) => {
    S.pick = Number(ev.target.value) || 0;
    paint();
  });
  view.querySelector('#gsea-pick').addEventListener('change', (ev) => {
    S.pick = Number(ev.target.value) || 0;
    paint();
  });
  view.querySelector('#gsea-run').addEventListener('click', run);
  view.querySelector('#gsea-csv').addEventListener('click', () => {
    if (!S.res) return;
    Tools.download(GSEA.tableCsv(S.res), 'gsea_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gsea-demo').addEventListener('click', loadDemo);
  view.querySelector('#gsea-sp').addEventListener('change', (e) => {
    S.params.species = e.target.value;
    S.setsKey = '';
    run();
  });
  Tools.dropzone(view.querySelector('#gsea-drop1'), '.csv,.tsv,.txt,.xlsx', async (f) => {
    try {
      const rows = await XLSXRead(f);
      view.querySelector('#gsea-1').value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (err) { Tools.toast('读取失败：' + err.message, true); }
  });
  Tools.dropzone(view.querySelector('#gsea-drop2'), '.csv,.tsv,.txt,.xlsx', async (f) => {
    try {
      const rows = await XLSXRead(f);
      view.querySelector('#gsea-2').value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (err) { Tools.toast('读取失败：' + err.message, true); }
  });
  Tools.dropzone(view.querySelector('#gsea-gmt'), '.gmt,.txt', async (f) => {
    try {
      const sets = SG.parseGmt(await f.text());
      if (!sets.length) throw new Error('gmt 里没有解析出基因集');
      S.custom = sets;
      S.params.db = 'CUSTOM';
      const sel = view.querySelector('#f_params_db');
      if (sel) sel.value = 'CUSTOM';
      Tools.toast('已载入 ' + sets.length + ' 条自定义基因集');
      run();
    } catch (err) { Tools.toast('gmt 读取失败：' + err.message, true); }
  });

  ui.onExport(() => 'gsea_' + (S.fig === 'one' ? 'set' + (S.pick + 1) : S.fig) + '_' + Tools.stamp());

  async function loadDemo() {
    try {
      const [a, b] = await Promise.all(['demo_expr.csv', 'demo_group.csv']
        .map((f) => fetch('/static/tools/gsea/' + f).then((r) => r.text())));
      view.querySelector('#gsea-1').value = a.replace(/^\ufeff/, '').trim();
      view.querySelector('#gsea-2').value = b.replace(/^\ufeff/, '').trim();
      run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  (async function init() {
    const species = [
      ['hsa', '人 Homo sapiens'], ['mmu', '小鼠 Mus musculus'], ['rno', '大鼠 Rattus norvegicus'],
      ['dme', '果蝇 Drosophila melanogaster'], ['dre', '斑马鱼 Danio rerio'], ['bta', '牛 Bos taurus'],
      ['cfa', '犬 Canis lupus familiaris'], ['gga', '鸡 Gallus gallus'],
    ];
    view.querySelector('#gsea-sp').innerHTML = species.map((s) => '<option value="' + s[0] + '"'
      + (s[0] === S.params.species ? ' selected' : '') + '>' + TK.esc(s[1]) + '</option>').join('');
    view.querySelector('#gsea-dbnote').innerHTML =
      '库容量：GO（8 物种各约 2,000 条 BP）、KEGG（人 312 / 小鼠 294）、Reactome（人 1,451）、'
      + 'DO（人 800）、Hallmark（人 50）。ENSEMBL 输入只有人支持（用 HGNC 换算），其他物种请切 SYMBOL。';
    loadDemo();
  })();
};
