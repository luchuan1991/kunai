/* 基因突变热图（页面版）：基因 × 样本矩阵 + 顶部突变数 + 底部临床注释 */
Pages.tool_mutheat = function (view, it) {
  const S = {
    m: null, anns: [], style: Object.assign({}, MH.DEFAULT_STYLE, { title: '', width: 760, height: 620 }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '行=基因、列=样本，格色=突变类型；顶部是突变数，底部是临床注释',
  });

  ui.pane('数据',
    '<div class="tk-drop" id="mh-drop1">数据一（必需）：首行样本名、首列基因名，格内填突变类型</div>'
    + '<textarea class="tk-input tk-area" id="mh-1" spellcheck="false" style="height:120px" '
    + 'placeholder="Sample\tTCGA-AB-2945\tTCGA-AB-2965&#10;FLT3\tMissense_Mutation\t&#10;DNMT3A\t\tFrame_Shift_Ins"></textarea>'
    + '<div class="tk-drop" id="mh-drop2">数据二（可选）：首行样本名（与表一一致）、首列注释名</div>'
    + '<textarea class="tk-input tk-area" id="mh-2" spellcheck="false" style="height:80px" '
    + 'placeholder="Sample\tTCGA-AB-2945\tTCGA-AB-2965&#10;性别\t男\t女&#10;染色体核型\t正常核型\t异常核型"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="mh-run">画图</button>'
    + '<button class="btn sm" id="mh-demo">示例数据</button>'
    + '<button class="btn sm" id="mh-csv">导出矩阵</button></div>'
    + '<div class="tk-hint">空格子表示该样本没有这个基因的突变。表二的样本名要和表一逐字一致，'
    + '顺序可以不同（按名字对齐）。</div>');

  ui.pane('参数',
    TK.field({ key: 'style.sortSamples', label: '样本排序', type: 'select',
      options: [{ v: 'none', t: '按输入顺序' }, { v: 'count', t: '按突变数降序' }] }, S.style.sortSamples)
    + TK.field({ key: 'style.cellW', label: '格子宽（0=自动）', type: 'number', num: true, min: 0, step: 1 }, S.style.cellW)
    + TK.field({ key: 'style.cellH', label: '格子高（0=自动）', type: 'number', num: true, min: 0, step: 1 }, S.style.cellH)
    + TK.field({ key: 'style.showCellText', label: '格内文字', type: 'select',
      options: [{ v: 'auto', t: '自动（够宽才写）' }, { v: 'always', t: '总是显示' }, { v: 'none', t: '不显示' }] }, S.style.showCellText)
    + TK.field({ key: 'style.showTopBar', label: '顶部突变数条', type: 'switch' }, S.style.showTopBar)
    + TK.field({ key: 'style.showAnn', label: '底部注释条', type: 'switch' }, S.style.showAnn)
    + TK.field({ key: 'style.annH', label: '注释条高度', type: 'range', min: 6, max: 20, step: 1 }, S.style.annH)
    + TK.field({ key: 'style.border', label: '空格描边', type: 'switch' }, S.style.border)
    + '<div class="tk-note">样本超过 60 个时格子会被压到 10 px 以内，格内文字自动隐藏，'
    + '靠颜色区分类型；要看清类型名就调大格子宽或直接把图宽拉到 1400+。</div>');

  ui.pane('样式',
    TK.field({ key: 'style.geneFontSize', label: '基因名字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.geneFontSize)
    + TK.field({ key: 'style.axisSize', label: '注释标签字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.axisSize)
    + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.legendSize)
    + TK.field({ key: 'style.cellFontSize', label: '格内字号', type: 'range', min: 4, max: 12, step: 0.5 }, S.style.cellFontSize)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 480 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height)
    + TK.field({ key: 'style.background', label: '背景色', type: 'color' }, S.style.background)
    + TK.field({ key: 'style.title', label: '标题', type: 'text' }, S.style.title));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>怎么读</b>：一行一个基因、一列一个样本，格子有颜色表示该样本携带这个基因的突变，'
    + '颜色对应突变类型；空白格是没有检出。</p>'
    + '<p><b>行序</b>：按表一里的基因顺序（通常按突变频率降序整理好再上传），本页不改动行序——'
    + '基因顺序本身是信息，自动重排会打乱作者想强调的重点。</p>'
    + '<p><b>列序</b>：默认与表一一致；选"按突变数降序"会把样本按总突变数重排，'
    + '适合看"高负荷样本是否集中在一类临床特征里"。</p>'
    + '<p><b>常见错法</b>：表二的样本名与表一有空格/大小写差异，会导致整列注释错位或空白。'
    + '本页按名字精确匹配，匹配不上的格子留白，画完请扫一眼底部注释条有没有整段空白。</p>'
    + '<p><b>引用</b>：图注需写明队列来源与样本量、基因 panel 的纳入标准、临床注释的判定时间点。</p>'
    + '</div>');

  function parseTable(text) {
    return String(text || '').replace(/^\ufeff/, '').split(/\r?\n/).filter((l) => l.trim())
      .map((l) => l.split(/\t|,/).map((s) => s.trim()));
  }

  function compute() {
    const t1 = parseTable(view.querySelector('#mh-1').value);
    const t2 = parseTable(view.querySelector('#mh-2').value);
    if (t1.length < 2) { Tools.toast('数据一至少要有表头和一行基因', true); return; }
    try {
      S.m = MH.buildMatrix(t1);
      S.anns = t2.length >= 2 ? MH.buildAnnotations(t2, S.m.samples) : [];
    } catch (err) { Tools.toast(err.message, true); return; }
    paint();
  }

  function paint() {
    if (!S.m) return;
    const m = S.m;
    ui.setPlot(MH.render(m, S.anns, S.style));
    const cnt = MH.counts(m);
    const types = MH.inventory(m);
    const total = cnt.reduce((a, b) => a + b, 0);
    ui.setChips('<span class="chip">基因 <b>' + m.genes.length + '</b></span>'
      + '<span class="chip">样本 <b>' + m.samples.length + '</b></span>'
      + '<span class="chip">突变格 <b>' + total + '</b></span>'
      + '<span class="chip">类型 <b>' + types.length + '</b></span>'
      + (S.anns.length ? '<span class="chip">注释 <b>' + S.anns.length + ' 行</b></span>' : ''));
    const zero = cnt.filter((c) => c === 0).length;
    ui.setStatus('每样本平均 ' + (total / Math.max(m.samples.length, 1)).toFixed(1) + ' 个突变；'
      + (zero ? zero + ' 个样本在本矩阵里没有任何突变；' : '')
      + (S.anns.length ? '注释：' + S.anns.map((a) => a.label).join('、') : '未提供注释表'));
  }

  ui.bind(S, () => paint());
  view.querySelector('#mh-run').addEventListener('click', compute);
  view.querySelector('#mh-demo').addEventListener('click', loadDemo);
  view.querySelector('#mh-csv').addEventListener('click', () => {
    if (!S.m) { Tools.toast('还没有数据', true); return; }
    Tools.download(MH.toCsv(S.m), 'mutation_matrix_' + Tools.stamp() + '.csv');
  });
  ['#mh-1', '#mh-2'].forEach((sel) => {
    view.querySelector(sel).addEventListener('input', () => {
      clearTimeout(view._mhT);
      view._mhT = setTimeout(compute, 700);
    });
  });
  ['1', '2'].forEach((k) => {
    Tools.dropzone(view.querySelector('#mh-drop' + k), '.csv,.tsv,.txt,.xlsx', async (file) => {
      try {
        const rows = await XLSXRead(file);
        view.querySelector('#mh-' + k).value = rows.filter((r) => r.length && r[0]).map((r) => r.join('\t')).join('\n');
        compute();
        Tools.toast('已载入 ' + file.name);
      } catch (err) { Tools.toast('读取失败：' + err.message, true); }
    });
  });

  ui.onExport(() => 'mutheat_' + Tools.stamp());

  async function loadDemo() {
    try {
      const [a, b] = await Promise.all(['demo1.csv', 'demo2.csv'].map(
        (f) => fetch('/static/tools/mutheat/' + f, { cache: 'no-store' }).then((r) => r.text())
      ));
      const toText = (txt) => txt.replace(/^\ufeff/, '').split(/\r?\n/).filter((l) => l.trim())
        .map((l) => l.split(',').join('\t')).join('\n');
      view.querySelector('#mh-1').value = toText(a);
      view.querySelector('#mh-2').value = toText(b);
      compute();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  loadDemo();
};
