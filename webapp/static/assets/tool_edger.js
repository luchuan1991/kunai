/* edgeR / DESeq2 差异分析（页面版）：count 矩阵 → 负二项检验 → 柱状图 + 结果表 */
Pages.tool_edger = function (view, it) {
  const S = {
    res: null, cur: 0, fig: 'bar',
    params: { method: 'DESeq2', stat: 'P', alpha: 0.05, lfc: 1, paired: false },
    style: Object.assign({}, { width: 760, height: 520, upColor: '#2B2BD6', downColor: '#E6007E', barGap: 0.18 }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '负二项模型检验 count 差异；输出各比较组的上调/下调基因数',
  });

  const stage = view.querySelector('.tk-stage');
  stage.insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="de-figs">'
    + '<button class="tk-figbtn on" data-fig="bar">柱状图</button>'
    + '<button class="tk-figbtn" data-fig="table">结果表</button>'
    + '</div>');

  ui.pane('数据',
    '<div class="tk-drop" id="de-drop1">数据一：基因 × 样本 read count（不是 RPKM/FPKM）</div>'
    + '<textarea class="tk-input tk-area" id="de-1" spellcheck="false" style="height:88px" '
    + 'placeholder="id&#9;A1&#9;A2&#9;A3&#10;gene1&#9;1884&#9;1766&#9;3219"></textarea>'
    + '<div class="tk-drop" id="de-drop2">数据二：样本 / 分组（每组 ≥ 2）</div>'
    + '<textarea class="tk-input tk-area" id="de-2" spellcheck="false" style="height:64px" '
    + 'placeholder="A1&#9;A&#10;A2&#9;A&#10;B1&#9;B"></textarea>'
    + '<div class="tk-drop" id="de-drop3">数据三：比较组（每行「实验组 对照组」）</div>'
    + '<textarea class="tk-input tk-area" id="de-3" spellcheck="false" style="height:56px" '
    + 'placeholder="B&#9;A&#10;C&#9;A"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="de-run">跑差异分析</button>'
    + '<button class="btn sm" id="de-demo">示例数据</button>'
    + '<button class="btn sm" id="de-smy">导出汇总</button>'
    + '<button class="btn sm" id="de-dtl">导出明细</button></div>'
    + '<div class="tk-hint">输入必须是整数 read count。RPKM/FPKM 或已标准化矩阵会破坏负二项模型，'
    + '结论不可信。分组表与比较组表可以带表头，也可以不带。</div>');

  ui.pane('参数',
    '<div class="tk-field"><label>差异算法</label><select class="tk-input" id="de-method">'
    + '<option value="DESeq2">DESeq2（median-of-ratios）</option>'
    + '<option value="edgeR">edgeR（upper-quartile）</option></select></div>'
    + '<div class="tk-field"><label>检验值</label><select class="tk-input" id="de-stat">'
    + '<option value="P">P（原始 p）</option><option value="Q">Q（BH 校正）</option></select></div>'
    + TK.field({ key: 'params.alpha', label: '检验阈值', type: 'number', num: true, min: 0, max: 1, step: 0.01 }, S.params.alpha)
    + TK.field({ key: 'params.lfc', label: 'log2FC 阈值', type: 'number', num: true, min: 0, step: 0.5 }, S.params.lfc)
    + TK.field({ key: 'params.paired', label: '配对检验', type: 'switch' }, S.params.paired)
    + TK.field({ key: 'style.barGap', label: '柱间距', type: 'range', min: 0.02, max: 0.5, step: 0.02 }, S.style.barGap)
    + '<div class="tk-note">「显著」= 检验值 &lt; 阈值 且 |log2FC| ≥ 设定值。'
    + '两个条件缺一不可：只看 p 会把微小但稳定的变化也算成差异。</div>');

  ui.pane('样式',
    '<div class="tk-grid2">'
    + TK.field({ key: 'style.downColor', label: 'DOWN', type: 'color' }, S.style.downColor)
    + TK.field({ key: 'style.upColor', label: 'UP', type: 'color' }, S.style.upColor)
    + '</div>'
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 460 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>两种算法都在做什么</b>：先按测序深度归一化，再用负二项分布（方差 = μ + αμ²）建模，'
    + '估出每个基因的离散度 α，最后检验两组均值是否相同。</p>'
    + '<p><b>DESeq2</b> 用 median-of-ratios 求样本缩放因子（对全基因稳定），'
    + 'Wald 检验；<b>edgeR</b> 本页用 upper-quartile 归一化（对高表达基因更敏感）。'
    + '两者的显著基因数不会完全一致，属正常。</p>'
    + '<p><b>与 R 的差异</b>：离散度用「基因级矩估计 + 向全局中位数收缩」近似，'
    + '没有复现 DESeq2 的经验贝叶斯收缩和 edgeR 的 trended dispersion；检验统一用 Wald 正态近似'
    + '（edgeR 的 exactTest 是精确检验）。所以方向与排序可信，<b>p 值不要当 R 的输出引用</b>。</p>'
    + '<p><b>引用</b>：Love MI, Huber W, Anders S. Moderated estimation of fold change and dispersion for '
    + 'RNA-seq data with DESeq2. <i>Genome Biol</i> 2014, 15:550；'
    + 'Robinson MD, McCarthy DJ, Smyth GK. edgeR: a Bioconductor package for differential expression '
    + 'analysis of digital gene expression data. <i>Bioinformatics</i> 2010, 26:139–140.</p>'
    + '</div>');

  function barChart(res) {
    const W = S.style.width, H = S.style.height;
    const M = { l: 62, r: 110, t: 40, b: 58 };
    const n = res.results.length;
    const maxY = Math.max.apply(null, res.results.map((r) => Math.max(r.up, r.down)).concat([1]));
    const ticks = 5;
    const step = Math.max(1, Math.ceil(maxY / ticks));
    const yTop = Math.ceil(maxY / step) * step;
    const Y = (v) => H - M.b - v / yTop * (H - M.t - M.b);
    const bandW = (W - M.l - M.r) / Math.max(n, 1);
    const bw = bandW * (1 - S.style.barGap) / 2;

    const p = ['<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H + '">'];
    p.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    /* y 网格与刻度 */
    for (let v = 0; v <= yTop; v += step) {
      const y = Y(v);
      p.push('<line x1="' + M.l + '" y1="' + y.toFixed(1) + '" x2="' + (W - M.r) + '" y2="' + y.toFixed(1) + '" stroke="#EEE"/>');
      p.push('<text x="' + (M.l - 8) + '" y="' + (y + 3.5).toFixed(1) + '" font-family="Arial" font-size="10" fill="#555" text-anchor="end">' + v + '</text>');
    }
    p.push('<line x1="' + M.l + '" y1="' + (H - M.b) + '" x2="' + (W - M.r) + '" y2="' + (H - M.b) + '" stroke="#333"/>');
    p.push('<line x1="' + M.l + '" y1="' + M.t + '" x2="' + M.l + '" y2="' + (H - M.b) + '" stroke="#333"/>');
    p.push('<text x="16" y="' + (H / 2) + '" font-family="Arial" font-size="11" fill="#333" text-anchor="middle" transform="rotate(-90 16 ' + (H / 2) + ')">Number</text>');

    res.results.forEach((r, i) => {
      const x0 = M.l + bandW * i + bandW * S.style.barGap / 2;
      const labels = [['DOWN', r.down, S.style.downColor], ['UP', r.up, S.style.upColor]];
      labels.forEach(([lab, val, color], k) => {
        const x = x0 + k * bw;
        const y = Y(val);
        p.push('<rect x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + bw.toFixed(1)
          + '" height="' + (H - M.b - y).toFixed(1) + '" fill="' + color + '"><title>'
          + TK.esc(r.label + ' ' + lab + '：' + val) + '</title></rect>');
        p.push('<text x="' + (x + bw / 2).toFixed(1) + '" y="' + (y - 5).toFixed(1)
          + '" font-family="Arial" font-size="10" fill="#333" text-anchor="middle">' + val + '</text>');
      });
      p.push('<text x="' + (x0 + bw).toFixed(1) + '" y="' + (H - M.b + 18)
        + '" font-family="Arial" font-size="10" fill="#333" text-anchor="middle">' + TK.esc(r.label) + '</text>');
    });

    /* 图例 */
    const lx = W - M.r + 14;
    let ly = M.t + 10;
    [['DOWN', S.style.downColor], ['UP', S.style.upColor]].forEach(([lab, color]) => {
      p.push('<rect x="' + lx + '" y="' + (ly - 8) + '" width="10" height="10" fill="' + color + '"/>');
      p.push('<text x="' + (lx + 15) + '" y="' + ly + '" font-family="Arial" font-size="11" fill="#333">' + lab + '</text>');
      ly += 20;
    });
    p.push('<text x="' + lx + '" y="' + (ly + 8) + '" font-family="Arial" font-size="10" fill="#777">'
      + TK.esc(res.meta.method) + '</text>');
    p.push('</svg>');
    return p.join('');
  }

  function paint() {
    if (!S.res) return;
    const r = S.res;
    const tot = r.results.reduce((a, x) => a + x.up + x.down, 0);
    ui.setChips('<span class="chip">基因 <b>' + r.meta.nGenes + '</b></span>'
      + '<span class="chip">样本 <b>' + r.meta.nSamples + '</b></span>'
      + '<span class="chip">比较组 <b>' + r.results.length + '</b></span>'
      + '<span class="chip">' + TK.esc(r.meta.method) + '</span>'
      + '<span class="chip">显著合计 <b>' + tot + '</b></span>');
    ui.setStatus('阈值：' + (r.meta.stat === 'Q' ? 'Q' : 'P') + ' < ' + r.meta.alpha
      + ' 且 |log2FC| ≥ ' + r.meta.lfc + (r.meta.paired ? '；配对检验' : '')
      + '；归一化因子 ' + r.meta.sizeFactors.slice(0, 4).join(' / ') + (r.meta.sizeFactors.length > 4 ? ' …' : ''));

    if (S.fig === 'bar') {
      ui.setPlot(barChart(r));
      return;
    }
    const cur = r.results[S.cur] || r.results[0];
    const key = r.meta.stat === 'Q' ? 'adjPVal' : 'PValue';
    const rows = cur.rows.filter((x) => x[key] < r.meta.alpha && Math.abs(x.logFC) >= r.meta.lfc).slice(0, 200);
    ui.setPlot('<div class="tk-table" style="max-height:100%;overflow:auto">'
      + '<table><thead><tr><th>ID</th><th>log2FC</th><th>baseMean</th><th>z</th><th>P.Value</th><th>adj.P.Val</th></tr></thead><tbody>'
      + rows.map((x) => '<tr><td>' + TK.esc(x.id) + '</td><td>' + x.logFC.toFixed(3)
        + '</td><td>' + x.baseMean.toFixed(1) + '</td><td>' + x.z.toFixed(2)
        + '</td><td>' + x.PValue.toExponential(2) + '</td><td>' + x.adjPVal.toExponential(2) + '</td></tr>').join('')
      + '</tbody></table></div>');
  }

  function run() {
    const t1 = view.querySelector('#de-1').value;
    const t2 = view.querySelector('#de-2').value;
    const t3 = view.querySelector('#de-3').value;
    if (!t1.trim() || !t2.trim() || !t3.trim()) { Tools.toast('三张表都需要填写', true); return; }
    const toRows = (txt) => String(txt).replace(/^\ufeff/, '').split(/\r?\n/).filter((l) => l.trim())
      .map((l) => l.split(/\t|,/).map((s) => s.trim()));
    ui.setStatus('计算中…');
    try {
      S.res = DE.analyze(toRows(t1), toRows(t2), toRows(t3), S.params);
      S.cur = 0;
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      Tools.toast(err.message, true);
    }
  }

  ui.bind(S, (path) => { if (path.indexOf('params.') === 0) run(); else paint(); });
  view.querySelector('#de-method').addEventListener('change', (e) => { S.params.method = e.target.value; run(); });
  view.querySelector('#de-stat').addEventListener('change', (e) => { S.params.stat = e.target.value; run(); });
  view.querySelector('#de-figs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-fig]');
    if (!b) return;
    S.fig = b.dataset.fig;
    view.querySelectorAll('#de-figs .tk-figbtn').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.querySelector('#de-run').addEventListener('click', run);
  view.querySelector('#de-demo').addEventListener('click', loadDemo);
  view.querySelector('#de-smy').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(DE.summaryCsv(S.res), 'DE_summary_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#de-dtl').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    const cur = S.res.results[S.cur] || S.res.results[0];
    Tools.download(DE.detailCsv(cur), 'DE_' + cur.label + '_' + Tools.stamp() + '.csv');
  });
  ['1', '2', '3'].forEach((k) => {
    Tools.dropzone(view.querySelector('#de-drop' + k), '.csv,.tsv,.txt,.xlsx', async (file) => {
      try {
        const text = /\.(xlsx|xls)$/i.test(file.name)
          ? (await XLSXRead(file)).map((r) => r.join('\t')).join('\n')
          : await file.text();
        view.querySelector('#de-' + k).value = text.replace(/^\ufeff/, '').split(/\r?\n/)
          .filter((l) => l.trim()).map((l) => l.split(',').join('\t')).join('\n');
        Tools.toast('已载入 ' + file.name);
        run();
      } catch (err) { Tools.toast('读取失败：' + err.message, true); }
    });
  });

  ui.onExport(() => 'DE_' + S.fig + '_' + Tools.stamp());

  async function loadDemo() {
    try {
      const [a, b, c] = await Promise.all(['demo_count.csv', 'demo_group.csv', 'demo_compare.csv'].map(
        (f) => fetch('/static/tools/edger/' + f, { cache: 'no-store' }).then((r) => r.text())
      ));
      const toText = (txt) => txt.replace(/^\ufeff/, '').split(/\r?\n/).filter((l) => l.trim())
        .map((l) => l.split(',').join('\t')).join('\n');
      view.querySelector('#de-1').value = toText(a);
      view.querySelector('#de-2').value = toText(b);
      view.querySelector('#de-3').value = toText(c);
      run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  loadDemo();

  /* 最近上传：工具页存下的数据集直接灌进「数据一」，走同一条解析与出图路径 */
  (function mountRecent() {
    const host = view.querySelector('#de-drop1');
    if (!host) return;
    host.insertAdjacentHTML('beforebegin',
      '<div class="tk-field"><label for="de-recent">最近上传</label>'
      + '<select id="de-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>');
    Tools.bindRecent(view.querySelector('#de-recent'), (rows, name, text) => {
      Tools.injectFile(host, new File([text], name, { type: 'text/csv' }));
    });
  })();
};