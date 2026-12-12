/* 两组 edgeR / DESeq2 差异分析（页面版）：count + 分组 → 结果表
 *
 * 与「edgeR / DESeq2 差异分析」的区别：这里不写比较组表，按分组表里组别出现的先后
 * 取「第一组 = 实验组、第二组 = 对照组」，输出一张表；多组比较请用那一张。
 */
Pages.tool_de2 = function (view, it) {
  const S = {
    res: null,
    params: { method: 'DESeq2', stat: 'Q', alpha: 0.05, lfc: 1, paired: false },
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '计数矩阵 + 分组（第一组为实验组）→ logFC / P / 校正后 P',
  });

  ui.pane('数据',
    '<div class="tk-drop" id="d2-drop1">数据一：基因 × 样本 read count（不是 RPKM/FPKM）</div>'
    + '<textarea class="tk-input tk-area" id="d2-1" spellcheck="false" style="height:120px" '
    + 'placeholder="id&#9;A1&#9;A2&#9;A3&#9;B1&#9;B2&#9;B3&#10;gene1&#9;1884&#9;1766&#9;3219&#9;2635&#9;2314&#9;2263"></textarea>'
    + '<div class="tk-drop" id="d2-drop2">数据二：样本 / 分组（每组 ≥ 2，第一组为实验组）</div>'
    + '<textarea class="tk-input tk-area" id="d2-2" spellcheck="false" style="height:90px" '
    + 'placeholder="A1&#9;A&#10;A2&#9;A&#9;A3&#9;A&#10;B1&#9;B&#10;B2&#9;B&#10;B3&#9;B"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="d2-run">跑差异分析</button>'
    + '<button class="btn sm" id="d2-demo">示例数据</button>'
    + '<button class="btn sm" id="d2-xls">导出 Excel</button>'
    + '<button class="btn sm" id="d2-csv">导出 CSV</button></div>'
    + '<div class="tk-hint">组别按在分组表里出现的先后定方向：先出现的是实验组。'
    + '想反过来看，把分组表里两组的行序对调即可。</div>');

  ui.pane('参数',
    '<div class="tk-field"><label>差异算法</label><select class="tk-input" id="d2-method">'
    + '<option value="DESeq2">DESeq2（median-of-ratios）</option>'
    + '<option value="edgeR">edgeR（upper-quartile）</option></select></div>'
    + '<div class="tk-field"><label>检验值</label><select class="tk-input" id="d2-stat">'
    + '<option value="Q">Q（BH 校正）</option><option value="P">P（原始 p）</option></select></div>'
    + TK.field({ key: 'params.alpha', label: '检验阈值', type: 'number', num: true, min: 0, max: 1, step: 0.01 }, S.params.alpha)
    + TK.field({ key: 'params.lfc', label: 'log2FC 阈值', type: 'number', num: true, min: 0, step: 0.5 }, S.params.lfc)
    + TK.field({ key: 'params.paired', label: '配对检验', type: 'switch' }, S.params.paired)
    + '<div class="tk-note">只做两组比较。超过两组会直接报错，并提示改用带比较组表的那张工具。</div>');

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>算什么</b>：对每个基因拟合负二项模型（方差 = μ + αμ²），估出离散度 α 后检验两组均值是否相同，'
    + '输出 log2 倍数变化与显著性。</p>'
    + '<p><b>两列 p 值的区别</b>：P.Value 是单基因检验的原始 p；adj.P.Val 是全部基因一起做 BH 校正后的 q 值。'
    + '写文章时用 adj.P.Val，它控制了整批基因的假阳性率。</p>'
    + '<p><b>与 R 的差异</b>：离散度用「基因级矩估计 + 向全局中位数收缩」近似，'
    + '未复现 DESeq2 的经验贝叶斯趋势收缩、edgeR 的 trended dispersion 与 exactTest。'
    + '方向与排序可信，p 值不宜直接当 R 的输出引用。</p>'
    + '<p><b>必须整数 count</b>。RPKM/FPKM/TPM 或已取对数的数据会让模型失效。</p>'
    + '</div>');

  function paint() {
    if (!S.res) return;
    const r = S.res, cur = r.results[0];
    const key = r.meta.stat === 'Q' ? 'adjPVal' : 'PValue';
    const sig = cur.rows.filter((x) => x[key] < r.meta.alpha && Math.abs(x.logFC) >= r.meta.lfc);
    ui.setChips('<span class="chip">基因 <b>' + r.meta.nGenes + '</b></span>'
      + '<span class="chip">样本 <b>' + r.meta.nSamples + '</b>（' + cur.nCase + ' vs ' + cur.nCtrl + '）</span>'
      + '<span class="chip">' + TK.esc(cur.label) + '</span>'
      + '<span class="chip">' + TK.esc(r.meta.method) + '</span>'
      + '<span class="chip">上调 <b>' + cur.up + '</b> / 下调 <b>' + cur.down + '</b></span>');
    ui.setStatus('阈值：' + (r.meta.stat === 'Q' ? 'Q' : 'P') + ' < ' + r.meta.alpha
      + ' 且 |log2FC| ≥ ' + r.meta.lfc + '；显著基因 ' + sig.length + ' 个，表里按 P 升序排列');

    const shown = cur.rows.slice(0, 300);
    ui.setPlot('<div class="tk-table" style="max-height:100%;overflow:auto">'
      + '<table><thead><tr><th>ID</th><th>log2FC</th><th>baseMean</th><th>z</th><th>P.Value</th><th>adj.P.Val</th><th>显著</th></tr></thead><tbody>'
      + shown.map((x) => {
        const isSig = x[key] < r.meta.alpha && Math.abs(x.logFC) >= r.meta.lfc;
        const tag = isSig ? (x.logFC > 0 ? 'UP' : 'DOWN') : '';
        return '<tr><td>' + TK.esc(x.id) + '</td><td>' + x.logFC.toFixed(3)
          + '</td><td>' + x.baseMean.toFixed(1) + '</td><td>' + x.z.toFixed(2)
          + '</td><td>' + x.PValue.toExponential(2) + '</td><td>' + x.adjPVal.toExponential(2)
          + '</td><td>' + tag + '</td></tr>';
      }).join('')
      + '</tbody></table></div>');
  }

  function run() {
    const t1 = view.querySelector('#d2-1').value;
    const t2 = view.querySelector('#d2-2').value;
    if (!t1.trim() || !t2.trim()) { Tools.toast('计数矩阵和分组表都需要', true); return; }
    const toRows = (txt) => String(txt).replace(/^\ufeff/, '').split(/\r?\n/).filter((l) => l.trim())
      .map((l) => l.split(/\t|,/).map((s) => s.trim()));
    ui.setStatus('计算中…');
    try {
      S.res = DE.analyzeTwo(toRows(t1), toRows(t2), S.params);
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      Tools.toast(err.message, true);
    }
  }

  ui.bind(S, (path) => { if (path.indexOf('params.') === 0) run(); });
  view.querySelector('#d2-method').addEventListener('change', (e) => { S.params.method = e.target.value; run(); });
  view.querySelector('#d2-stat').addEventListener('change', (e) => { S.params.stat = e.target.value; run(); });
  view.querySelector('#d2-run').addEventListener('click', run);
  view.querySelector('#d2-demo').addEventListener('click', loadDemo);
  view.querySelector('#d2-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(DE.detailCsv(S.res.results[0]), 'DE_two_group_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#d2-xls').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    const cur = S.res.results[0];
    const head = ['ID', 'log2FC', 'baseMean', 'z', 'P.Value', 'adj.P.Val'];
    const body = cur.rows.map((r) => [r.id, r.logFC, r.baseMean, r.z, r.PValue, r.adjPVal]);
    const html = '<html xmlns:x="urn:schemas-microsoft-com:office:excel"><head><meta charset="utf-8"></head><body>'
      + '<table border="1"><tr>' + head.map((h) => '<th>' + h + '</th>').join('') + '</tr>'
      + body.map((row) => '<tr>' + row.map((v) => '<td>' + v + '</td>').join('') + '</tr>').join('')
      + '</table></body></html>';
    const blob = new Blob(['\ufeff' + html], { type: 'application/vnd.ms-excel;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'DE_two_group_' + Tools.stamp() + '.xls';
    document.body.appendChild(a); a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1500);
  });
  ['1', '2'].forEach((k) => {
    Tools.dropzone(view.querySelector('#d2-drop' + k), '.csv,.tsv,.txt,.xlsx', async (file) => {
      try {
        const text = /\.(xlsx|xls)$/i.test(file.name)
          ? (await XLSXRead(file)).map((r) => r.join('\t')).join('\n')
          : await file.text();
        view.querySelector('#d2-' + k).value = text.replace(/^\ufeff/, '').split(/\r?\n/)
          .filter((l) => l.trim()).map((l) => l.split(',').join('\t')).join('\n');
        Tools.toast('已载入 ' + file.name);
        run();
      } catch (err) { Tools.toast('读取失败：' + err.message, true); }
    });
  });

  async function loadDemo() {
    try {
      const [a, b] = await Promise.all(['demo_count2.csv', 'demo_group2.csv'].map(
        (f) => fetch('/static/tools/edger/' + f, { cache: 'no-store' }).then((r) => r.text())
      ));
      const toText = (txt) => txt.replace(/^\ufeff/, '').split(/\r?\n/).filter((l) => l.trim())
        .map((l) => l.split(',').join('\t')).join('\n');
      view.querySelector('#d2-1').value = toText(a);
      view.querySelector('#d2-2').value = toText(b);
      run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  loadDemo();

  /* 最近上传：工具页存下的数据集直接灌进「数据一」，走同一条解析与出图路径 */
  (function mountRecent() {
    const host = view.querySelector('#d2-drop1');
    if (!host) return;
    host.insertAdjacentHTML('beforebegin',
      '<div class="tk-field"><label for="d2-recent">最近上传</label>'
      + '<select id="d2-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>');
    Tools.bindRecent(view.querySelector('#d2-recent'), (rows, name, text) => {
      Tools.injectFile(host, new File([text], name, { type: 'text/csv' }));
    });
  })();
};