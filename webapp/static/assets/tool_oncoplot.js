/* 基因突变瀑布图（页面版）：MAF → oncoplot，带 TMB 与右侧频率条 */
Pages.tool_oncoplot = function (view, it) {
  const S = {
    d: null, style: Object.assign({}, OP.DEFAULT_STYLE, { title: '', width: 760, height: 600 }),
    survText: '',
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: 'MAF 直接出图：顶部 TMB、中间基因×样本矩阵、右侧突变频率',
  });

  ui.pane('数据',
    '<div class="tk-drop" id="op-drop1">MAF（必需）：需含 Hugo_Symbol / Tumor_Sample_Barcode / Variant_Classification</div>'
    + '<textarea class="tk-input tk-area" id="op-1" spellcheck="false" style="height:110px" '
    + 'placeholder="Hugo_Symbol&#9;Tumor_Sample_Barcode&#9;Variant_Classification&#10;FLT3&#9;TCGA-AB-2945&#9;Missense_Mutation"></textarea>'
    + '<div class="tk-drop" id="op-drop2">生存表（可选）：样本 / 组别 / 时间 / 事件</div>'
    + '<textarea class="tk-input tk-area" id="op-2" spellcheck="false" style="height:70px" '
    + 'placeholder="Sample&#9;Group&#9;OS_Months&#9;Event&#10;TCGA-AB-2945&#9;正常&#9;28.8&#9;0"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="op-run">画图</button>'
    + '<button class="btn sm" id="op-demo">示例数据</button>'
    + '<button class="btn sm" id="op-csv">导出基因表</button></div>'
    + '<div class="tk-hint">生存表只用「组别」画顶部注释条；生存时间与事件本页不做 KM 分析。'
    + 'MAF 是 .maf.gz 的话先解压成 .maf 再上传（或直接拖 .gz 以外的文本）。</div>');

  ui.pane('参数',
    TK.field({ key: 'style.topN', label: '展示基因数', type: 'number', num: true, min: 1, max: 60, step: 1 }, S.style.topN)
    + TK.field({ key: 'style.sortSamples', label: '样本排序', type: 'select',
      options: [{ v: 'count', t: '按突变数降序' }, { v: 'input', t: '按输入顺序' }, { v: 'name', t: '按样本名' }] }, S.style.sortSamples)
    + TK.field({ key: 'style.showTmb', label: '顶部 TMB 条', type: 'switch' }, S.style.showTmb)
    + TK.field({ key: 'style.showGroup', label: '分组注释条', type: 'switch' }, S.style.showGroup)
    + TK.field({ key: 'style.showPct', label: '右侧百分比', type: 'switch' }, S.style.showPct)
    + TK.field({ key: 'style.cellW', label: '格子宽（0=自动）', type: 'number', num: true, min: 0, step: 1 }, S.style.cellW)
    + TK.field({ key: 'style.geneFontSize', label: '基因字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.geneFontSize)
    + '<div class="tk-note">基因数别贪多：超过 20 行时每行只剩十几像素，格子颜色分不清；'
    + 'maftools 默认也是 10–20。真要全画，把图高调到 900+。</div>');

  ui.pane('样式',
    TK.field({ key: 'style.tmbColor', label: 'TMB 条颜色', type: 'color' }, S.style.tmbColor)
    + TK.field({ key: 'style.emptyColor', label: '空格底色', type: 'color' }, S.style.emptyColor)
    + TK.field({ key: 'style.axisSize', label: '坐标字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.axisSize)
    + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.legendSize)
    + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 8, max: 20, step: 0.5 }, S.style.titleSize)
    + TK.field({ key: 'style.title', label: '标题（留空自动生成）', type: 'text' }, S.style.title)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 480 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>标题那行数字</b>：Altered in X (Y%) of Z samples —— X 是至少有一个 top 基因突变的样本数，'
    + 'Z 是 MAF 里的全部样本数。Y 低说明这批突变的样本覆盖很散，图的信息量有限。</p>'
    + '<p><b>TMB 条</b>：这里画的是每样本在整份 MAF 里的突变条数，不是严格意义的 muts/Mb'
    + '（那需要捕获区间大小，MAF 里没有）。要报 TMB 数值请用测序 panel 的区间长度另算。</p>'
    + '<p><b>同一格多个突变</b>：按类型并排画细条，不是取主类型——取主类型会把 Multi_Hit 的样本'
    + '误读成单类型。</p>'
    + '<p><b>引用</b>：实现参考 maftools（Mayakonda A, et al. Genome Res 2018, 28:1747）。</p>'
    + '</div>');

  function compute() {
    const t1 = view.querySelector('#op-1').value;
    const t2 = view.querySelector('#op-2').value;
    if (!t1.trim()) { Tools.toast('先上传或粘贴 MAF', true); return; }
    let rows;
    try { rows = OP.parseMaf(t1); } catch (err) { Tools.toast(err.message, true); return; }
    const groupOf = t2.trim() ? OP.parseSurvival(t2) : {};
    S.d = OP.build(rows, { topN: S.style.topN, groupOf });
    paint();
  }

  function paint() {
    if (!S.d) return;
    ui.setPlot(OP.render(S.d, S.style));
    const d = S.d;
    const nGroup = Object.keys(d.groupOf || {}).filter((k) => d.groupOf[k]).length;
    ui.setChips('<span class="chip">基因 <b>' + d.genes.length + '</b></span>'
      + '<span class="chip">突变样本 <b>' + d.altered + '</b>/' + d.nSamplesTotal + '</span>'
      + '<span class="chip">覆盖 <b>' + (d.pct * 100).toFixed(1) + '%</b></span>'
      + (nGroup ? '<span class="chip">分组注释 <b>' + nGroup + '</b></span>' : ''));
    const top = d.genes[0];
    ui.setStatus('最高频基因 ' + (top ? top.gene + '（' + top.n + ' 个样本，'
      + (top.n / Math.max(d.altered, 1) * 100).toFixed(0) + '%）' : '—')
      + '；显示前 ' + d.genes.length + ' 个基因');
  }

  ui.bind(S, () => paint());
  view.querySelector('#op-run').addEventListener('click', compute);
  view.querySelector('#op-demo').addEventListener('click', loadDemo);
  view.querySelector('#op-csv').addEventListener('click', () => {
    if (!S.d) { Tools.toast('还没有结果', true); return; }
    Tools.download(OP.toCsv(S.d), 'oncoplot_genes_' + Tools.stamp() + '.csv');
  });
  ['#op-1', '#op-2'].forEach((sel) => {
    view.querySelector(sel).addEventListener('input', () => {
      clearTimeout(view._opT);
      view._opT = setTimeout(compute, 800);
    });
  });
  ['1', '2'].forEach((k) => {
    Tools.dropzone(view.querySelector('#op-drop' + k), '.maf,.csv,.tsv,.txt,.xlsx', async (file) => {
      try {
        const text = /\.(xlsx|xls)$/i.test(file.name)
          ? (await XLSXRead(file)).map((r) => r.join('\t')).join('\n')
          : (/\.gz$/i.test(file.name)
            ? await new Response(file.stream().pipeThrough(new DecompressionStream('gzip'))).text()
            : await file.text());
        view.querySelector('#op-' + k).value = text;
        compute();
        Tools.toast('已载入 ' + file.name);
      } catch (err) { Tools.toast('读取失败：' + err.message, true); }
    });
  });

  ui.onExport(() => 'oncoplot_' + Tools.stamp());

  async function loadDemo() {
    try {
      const [a, b] = await Promise.all([
        fetch('/static/tools/oncoplot/demo.maf', { cache: 'no-store' }).then((r) => r.text()),
        fetch('/static/tools/oncoplot/demo_survival.tsv', { cache: 'no-store' }).then((r) => r.text()),
      ]);
      view.querySelector('#op-1').value = a;
      view.querySelector('#op-2').value = b;
      compute();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  loadDemo();
};
