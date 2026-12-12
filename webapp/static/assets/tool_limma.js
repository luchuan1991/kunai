/* limma 差异分析（页面版）：两组阵列数据 → logFC / P / adj.P → Excel */
Pages.tool_limma = function (view, it) {
  const S = {
    res: null, fig: 'table',
    params: { log2: false, normalize: false, weights: false },
    style: Object.assign({}, { width: 760, height: 520, fcCut: 1, pCut: 0.05 }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '线性模型 + 经验贝叶斯方差收缩；输出 logFC / P.Value / adj.P.Val',
  });

  const stage = view.querySelector('.tk-stage');
  stage.insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="lm-figs">'
    + '<button class="tk-figbtn on" data-fig="table">结果表</button>'
    + '<button class="tk-figbtn" data-fig="volcano">火山图</button>'
    + '</div>');

  ui.pane('数据',
    '<div class="tk-drop" id="lm-drop1">数据一：探针 × 样本表达矩阵（Excel / CSV）</div>'
    + '<textarea class="tk-input tk-area" id="lm-1" spellcheck="false" style="height:100px" '
    + 'placeholder="ID&#9;S1&#9;S2&#9;S3&#10;probe_0001&#9;6.61&#9;6.73&#9;6.06"></textarea>'
    + '<div class="tk-drop" id="lm-drop2">数据二：样本 / 分组（每组 ≥ 2，第一组为实验组）</div>'
    + '<textarea class="tk-input tk-area" id="lm-2" spellcheck="false" style="height:70px" '
    + 'placeholder="Sample&#9;Group&#10;S1&#9;Diabetic&#10;S2&#9;Control"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="lm-run">跑 limma</button>'
    + '<button class="btn sm" id="lm-demo">示例数据</button>'
    + '<button class="btn sm" id="lm-xls">导出 Excel</button>'
    + '<button class="btn sm" id="lm-csv">导出 CSV</button></div>'
    + '<div class="tk-hint">分组表第一组是实验组、第二组是对照组，logFC = 实验 − 对照。'
    + '每组少于 2 个样本时方差估不出来，会直接报错。</div>');

  ui.pane('参数',
    TK.field({ key: 'params.log2', label: '对数转换 log2', type: 'switch' }, S.params.log2)
    + TK.field({ key: 'params.normalize', label: '强制归一化（分位数）', type: 'switch' }, S.params.normalize)
    + TK.field({ key: 'params.weights', label: 'limma 权重标准化', type: 'switch' }, S.params.weights)
    + TK.field({ key: 'style.fcCut', label: '火山图 logFC 阈值', type: 'number', num: true, min: 0, step: 0.1 }, S.style.fcCut)
    + TK.field({ key: 'style.pCut', label: '火山图 adj.P 阈值', type: 'number', num: true, min: 0, max: 1, step: 0.01 }, S.style.pCut)
    + '<div class="tk-note">芯片原始荧光值（几万量级）必须开 log2；已经取过对数的表达矩阵再取一次会把差异压平。'
    + '权重标准化在样本质量参差时更稳，但会改变 p 值，方法段要写明是否启用。</div>');

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>算法</b>：两组线性模型 y = Xβ + ε，每基因得 s²；再用 eBayes 从全体基因估计先验自由度 d0 与先验方差 s0²，'
    + '把 s² 收缩成 s̃² = (d0·s0² + df·s²)/(d0+df)，最后用 moderated t 检验。</p>'
    + '<p><b>为什么要收缩</b>：小样本下单个基因的方差估计噪声极大，直接做 t 检验会漏掉真实差异（方差偶然偏大）；'
    + 'limma 借用全体基因的方差分布把极端值拉回来，这也是它比 Welch t 更适合芯片数据的原因。</p>'
    + '<p><b>与 limma 的差异</b>：只支持两组件设计；arrayWeights 用样本残差方差倒数迭代近似（非 REML）；'
    + '不做 voom，RNA-seq count 请先自行 TMM/CPM 后取 log。</p>'
    + '<p><b>引用</b>：Ritchie ME, Phipson B, Wu D, et al. limma powers differential expression analyses for '
    + 'RNA-sequencing and microarray studies. <i>Nucleic Acids Res</i> 2015, 43(7): e47.</p>'
    + '</div>');

  function paint() {
    if (!S.res) return;
    const r = S.res;
    ui.setChips('<span class="chip">基因 <b>' + r.meta.nGenes + '</b></span>'
      + '<span class="chip">样本 <b>' + r.meta.nSamples + '</b>（' + r.meta.nCase + ' vs ' + r.meta.nCtrl + '）</span>'
      + '<span class="chip">' + TK.esc(r.meta.design) + '</span>'
      + '<span class="chip">d0 <b>' + (r.meta.d0 == null ? '∞' : r.meta.d0.toFixed(1)) + '</b></span>'
      + '<span class="chip">上调 <b>' + r.meta.up + '</b> / 下调 <b>' + r.meta.down + '</b></span>');
    ui.setStatus('adj.P < 0.05 的上调 ' + r.meta.up + ' 个、下调 ' + r.meta.down + ' 个；'
      + '预处理：' + (r.meta.log2 ? 'log2 ' : '') + (r.meta.normalize ? '分位数归一化 ' : '')
      + (r.meta.weights ? '样本权重' : '') + (r.meta.log2 || r.meta.normalize || r.meta.weights ? '' : '无'));

    if (S.fig === 'table') {
      const rows = r.rows.slice(0, 200);
      ui.setPlot('<div class="tk-table" style="max-height:100%;overflow:auto">'
        + '<table><thead><tr><th>ID</th><th>logFC</th><th>AveExpr</th><th>t</th><th>P.Value</th><th>adj.P.Val</th></tr></thead><tbody>'
        + rows.map((x) => '<tr><td>' + TK.esc(x.id) + '</td><td>' + x.logFC.toFixed(3)
          + '</td><td>' + x.AveExpr.toFixed(2) + '</td><td>' + x.t.toFixed(2)
          + '</td><td>' + x.PValue.toExponential(2) + '</td><td>' + x.adjPVal.toExponential(2) + '</td></tr>').join('')
        + '</tbody></table></div>');
    } else {
      ui.setPlot(volcano(r));
    }
  }

  function volcano(r) {
    const W = S.style.width, H = S.style.height;
    const M = { l: 62, r: 26, t: 42, b: 48 };
    const xs = r.rows.map((x) => x.logFC);
    const ys = r.rows.map((x) => -Math.log10(Math.max(x.PValue, 1e-300)));
    const xmax = Math.max(Math.abs(Math.min.apply(null, xs)), Math.abs(Math.max.apply(null, xs)), 1);
    const ymax = Math.max.apply(null, ys.concat([1]));
    const X = (v) => M.l + (v + xmax) / (2 * xmax) * (W - M.l - M.r);
    const Y = (v) => H - M.b - v / (ymax * 1.05) * (H - M.t - M.b);
    const p = ['<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H + '">'];
    p.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    p.push('<text x="' + W / 2 + '" y="22" font-family="Arial" font-size="13" font-weight="600" fill="#333" text-anchor="middle">'
      + 'Volcano（' + TK.esc(r.meta.design) + '）</text>');
    /* 阈值线 */
    const yCut = Y(-Math.log10(S.style.pCut));
    p.push('<line x1="' + M.l + '" y1="' + yCut.toFixed(1) + '" x2="' + (W - M.r) + '" y2="' + yCut.toFixed(1) + '" stroke="#E0A0A0" stroke-dasharray="4 3"/>');
    [-S.style.fcCut, S.style.fcCut].forEach((v) => {
      p.push('<line x1="' + X(v).toFixed(1) + '" y1="' + M.t + '" x2="' + X(v).toFixed(1) + '" y2="' + (H - M.b) + '" stroke="#E0A0A0" stroke-dasharray="4 3"/>');
    });
    p.push('<line x1="' + M.l + '" y1="' + (H - M.b) + '" x2="' + (W - M.r) + '" y2="' + (H - M.b) + '" stroke="#333"/>');
    p.push('<line x1="' + X(0).toFixed(1) + '" y1="' + M.t + '" x2="' + X(0).toFixed(1) + '" y2="' + (H - M.b) + '" stroke="#CCC"/>');
    p.push('<text x="' + W / 2 + '" y="' + (H - 12) + '" font-family="Arial" font-size="11" fill="#333" text-anchor="middle">log2 Fold Change</text>');
    p.push('<text x="16" y="' + (H / 2) + '" font-family="Arial" font-size="11" fill="#333" text-anchor="middle" transform="rotate(-90 16 ' + (H / 2) + ')">-log10(P.Value)</text>');
    r.rows.forEach((x) => {
      const sig = x.adjPVal < S.style.pCut;
      const up = sig && x.logFC > 0, dn = sig && x.logFC < 0;
      const color = up ? '#D6403A' : dn ? '#2C5F9E' : '#C9CFD9';
      p.push('<circle cx="' + X(x.logFC).toFixed(1) + '" cy="' + Y(-Math.log10(Math.max(x.PValue, 1e-300))).toFixed(1)
        + '" r="' + (sig ? 2.6 : 1.8) + '" fill="' + color + '" fill-opacity="' + (sig ? 0.85 : 0.6) + '"><title>'
        + TK.esc(x.id + '：logFC ' + x.logFC.toFixed(2) + ', adj.P ' + x.adjPVal.toExponential(2)) + '</title></circle>');
    });
    p.push('</svg>');
    return p.join('');
  }

  function run() {
    const t1 = view.querySelector('#lm-1').value;
    const t2 = view.querySelector('#lm-2').value;
    if (!t1.trim() || !t2.trim()) { Tools.toast('表达矩阵和分组表都需要', true); return; }
    const toRows = (txt) => String(txt).replace(/^\ufeff/, '').split(/\r?\n/).filter((l) => l.trim())
      .map((l) => l.split(/\t|,/).map((s) => s.trim()));
    ui.setStatus('计算中…');
    try {
      S.res = LM.analyze(toRows(t1), toRows(t2), S.params);
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      Tools.toast(err.message, true);
    }
  }

  ui.bind(S, (path) => { if (path.indexOf('params.') === 0) run(); else paint(); });
  view.querySelector('#lm-figs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-fig]');
    if (!b) return;
    S.fig = b.dataset.fig;
    view.querySelectorAll('#lm-figs .tk-figbtn').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.querySelector('#lm-run').addEventListener('click', run);
  view.querySelector('#lm-demo').addEventListener('click', loadDemo);
  view.querySelector('#lm-xls').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    const blob = new Blob(['\ufeff' + LM.toXls(S.res)], { type: 'application/vnd.ms-excel;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'limma_' + Tools.stamp() + '.xls';
    document.body.appendChild(a); a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1500);
  });
  view.querySelector('#lm-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(LM.toCsv(S.res), 'limma_' + Tools.stamp() + '.csv');
  });
  ['1', '2'].forEach((k) => {
    Tools.dropzone(view.querySelector('#lm-drop' + k), '.csv,.tsv,.txt,.xlsx', async (file) => {
      try {
        const text = /\.(xlsx|xls)$/i.test(file.name)
          ? (await XLSXRead(file)).map((r) => r.join('\t')).join('\n')
          : await file.text();
        view.querySelector('#lm-' + k).value = text.replace(/^\ufeff/, '').split(/\r?\n/)
          .filter((l) => l.trim()).map((l) => l.split(',').join('\t')).join('\n');
        Tools.toast('已载入 ' + file.name);
        run();
      } catch (err) { Tools.toast('读取失败：' + err.message, true); }
    });
  });

  ui.onExport(() => 'limma_' + S.fig + '_' + Tools.stamp());

  async function loadDemo() {
    try {
      const [a, b] = await Promise.all(['demo_expr.csv', 'demo_group.csv'].map(
        (f) => fetch('/static/tools/limma/' + f, { cache: 'no-store' }).then((r) => r.text())
      ));
      const toText = (txt) => txt.replace(/^\ufeff/, '').split(/\r?\n/).filter((l) => l.trim())
        .map((l) => l.split(',').join('\t')).join('\n');
      view.querySelector('#lm-1').value = toText(a);
      view.querySelector('#lm-2').value = toText(b);
      run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  loadDemo();

  /* 最近上传：工具页存下的数据集直接灌进「数据一」，走同一条解析与出图路径 */
  (function mountRecent() {
    const host = view.querySelector('#lm-drop1');
    if (!host) return;
    host.insertAdjacentHTML('beforebegin',
      '<div class="tk-field"><label for="lm-recent">最近上传</label>'
      + '<select id="lm-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>');
    Tools.bindRecent(view.querySelector('#lm-recent'), (rows, name, text) => {
      Tools.injectFile(host, new File([text], name, { type: 'text/csv' }));
    });
  })();
};