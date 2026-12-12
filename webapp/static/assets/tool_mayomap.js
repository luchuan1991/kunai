/* scMayoMap 风格自动注释 页面
 *
 * 版式对齐平台卡片：右侧四页签「参数选择 / 上传数据 / 图形设置 / 说明」，
 * 左侧两个子页签「细胞类型注释图 / 各簇的细胞类型 score」。
 * 输入是单细胞宽表（细胞为行：UMAP 坐标 + 亚群 + 基因列）+ marker 表；
 * 平台上已经载入过单细胞数据时，直接复用 SC.model，不用再传一次。
 */
Pages.tool_mayomap = function (view, it) {
  const S = {
    model: null, uploaded: null, res: null,
    fig: 'anno',
    params: { tissue: 'lung', mode: 'given', resolution: 0.8 },
    style: Object.assign({}, MM.DEFAULTS, { title: '', width: 760, height: 560 }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: 'marker 打分给每个亚群贴标签，UMAP 着色 + 簇×细胞类型 score 热图',
  });

  view.querySelector('.tk-stage').insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="mm-figs">'
    + '<button class="tk-figbtn on" data-fig="anno">细胞类型注释图</button>'
    + '<button class="tk-figbtn" data-fig="score">各簇的细胞类型 score</button></div>');

  /* ---------------- 参数选择 ---------------- */
  ui.pane('参数选择',
    '<div class="tk-sec"><b>参数选择</b></div>'
    + TK.field({
      key: 'params.tissue', label: '组织类型', type: 'select',
      tip: 'lung：用本页内置的一套肺组织经典 marker（人工整理，不是 scMayoMap 原始库），适合先跑通流程。'
        + '自定义：用你在「上传数据」里传的 marker 表（两列：细胞类型 + 基因）。',
      options: MM.TISSUES.map((t) => ({ v: t.v, t: t.t })),
    }, S.params.tissue)
    + TK.field({
      key: 'params.mode', label: '聚类方式', type: 'select',
      tip: '用表里的亚群：直接拿宽表里的 cluster/celltype 列去打分（推荐，和你在 Seurat 里定的一致）。'
        + '按分辨率重新聚类：忽略表里的亚群，用 marker 方差最大的 200 个基因做 k-means。'
        + '注意这是 k-means，不是 Leiden，簇形状会和 Seurat 的不完全一样。',
      options: [{ v: 'given', t: '用表里的亚群' }, { v: 'kmeans', t: '按分辨率重新聚类（k-means）' }],
    }, S.params.mode)
    + TK.field({
      key: 'params.resolution', label: '距离时的分辨率', type: 'number', num: true, step: 0.1, min: 0.1, max: 3,
      tip: '只有「按分辨率重新聚类」时生效：k = 2 + 8 × 分辨率（0.8 → 8 个簇）。'
        + '用表里的亚群时这个值不起作用。',
    }, S.params.resolution)
    + '<div class="tk-row" style="justify-content:flex-end">'
    + '<button class="btn sm" id="mm-rerun">重新注释</button>'
    + '<button class="btn sm primary" id="mm-next">下一步</button></div>'
    + '<div class="tk-hint">改完参数点「重新注释」；换数据用「下一步」到上传页。</div>'
    + '<div class="tk-note" style="margin-top:10px">坐标固定用宽表里的 UMAP1/UMAP2：'
    + '本页不做降维，避免画出一张和你在 Seurat 里看到的形状不一致的图。</div>');

  /* ---------------- 上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>细胞宽表</b></div>'
    + '<div class="tk-drop" id="mm-drop1">拖入 / 点击选择：细胞为行，含 UMAP1、UMAP2、亚群列与基因列（csv、tsv、xlsx）</div>'
    + '<div class="tk-hint" id="mm-m1">还没载入数据</div>'
    + '<div class="tk-sec"><b>marker 表（组织类型选「自定义」时必填）</b></div>'
    + '<div class="tk-drop" id="mm-drop2">两列：细胞类型 + 基因符号（可带表头 celltype / gene）</div>'
    + '<div class="tk-hint" id="mm-m2">没传就用内置的肺组织 marker</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="mm-run">开始注释</button>'
    + '<button class="btn sm" id="mm-demo">示例数据</button>'
    + '<button class="btn sm" id="mm-cur">用已载入的单细胞数据</button>'
    + '<button class="btn sm" id="mm-csv">导出注释表</button></div>'
    + '<div class="tk-hint">宽表列名要能认出 UMAP1/UMAP2（或 UMAP_1 / umap_1）与亚群列（cluster / celltype / 亚群）；'
    + '其余「全是数值」的列会被当成基因。Seurat 里可以用 '
    + '<code>FetchData(obj, c("UMAP_1","UMAP_2","seurat_clusters", genes))</code> 导出这样一张表。</div>');

  /* ---------------- 图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body) {
    return '<details class="wsec"' + (secSeq++ === 1 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.pointSize', label: '点大小', type: 'range', min: 1, max: 6, step: 0.2 }, S.style.pointSize)
      + TK.field({ key: 'style.pointOpacity', label: '点透明度', type: 'range', min: 0.3, max: 1, step: 0.05 }, S.style.pointOpacity)
      + TK.field({ key: 'style.panel', label: '面板底色', type: 'switch' }, S.style.panel))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }] }, S.style.font)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 8, max: 24, step: 1 }, S.style.titleSize))
    + sec('坐标轴设置',
      TK.field({ key: 'style.axisSize', label: '坐标字号', type: 'range', min: 7, max: 16, step: 1 }, S.style.axisSize))
    + sec('标签设置',
      TK.field({ key: 'style.legendTitle', label: '图例标题', type: 'text', ph: 'celltype' }, S.style.legendTitle || '')
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 7, max: 16, step: 1 }, S.style.labelSize))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendCols', label: '图例列数', type: 'range', min: 1, max: 3, step: 1 }, S.style.legendCols)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 14, step: 1 }, S.style.legendSize)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 460 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height)));

  /* ---------------- 说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>算的是什么</b>：给每个亚群贴一个细胞类型标签。做法是把 marker 基因的表达按簇求均值，'
    + '再跨簇 z 标准化（衡量「这个基因有多专属这一簇」），某细胞类型的 score 就是它所有命中 marker 的 z 均值；'
    + '每簇取最高分作为注释结果，同时给出与第二名的差距 margin。</p>'
    + '<p><b>margin 怎么用</b>：margin 小（&lt;0.3）说明这个簇有两种类型打分接近，'
    + '多半是簇分得太粗、或两种细胞混在一个簇里。别硬信标签，回头看这几个 cluster 的 marker 点图。</p>'
    + '<p><b>与 scMayoMap 原版的差别</b>（方法段要照实写）：'
    + '① 内置 marker 只有一套人工整理的肺组织经典标记，不是 scMayoMap 的组织特异的参考库；'
    + '② 打分是「跨簇 z 均值」，不是它的加权方案；'
    + '③ 重新聚类用的是 k-means（k = 2 + 8 × 分辨率），不是 Leiden；'
    + '④ 不做 doublet 过滤、不做亚簇细分。</p>'
    + '<p><b>输入</b>：单细胞宽表（细胞为行）。必须有 UMAP1/UMAP2 与亚群列；'
    + '其余全是数值的列会被当成基因。marker 表两列：细胞类型 + 基因。</p>'
    + '<p><b>为什么坐标不让选</b>：这张图是「注释结果的着色」，坐标得和你在 Seurat 里看的一致。'
    + '本页不做降维，所以不提供 tSNE / PCA 选项——真要做，回 Seurat 里换 reduction 再导出坐标。</p>'
    + '<p><b>怎么核对</b>：导出注释表，里面有每簇的 assigned、score、margin 和支撑它的前 3 个 marker'
    + '（带 z 值）。把这份表贴进方法附录，比只写「用 scMayoMap 自动注释」可复核得多。</p>'
    + '</div>');

  /* ---------------- 运行 ---------------- */
  function markersOf() {
    if (S.uploaded && S.uploaded.length) return S.uploaded;
    if (S.params.tissue === 'custom') throw new Error('组织类型选了「自定义」，但还没上传 marker 表');
    return Object.keys(MM.LUNG).map((t) => ({ type: t, genes: MM.LUNG[t] }));
  }

  function run() {
    if (!S.model) { Tools.toast('先载入细胞宽表，或点「示例数据」', true); return; }
    let markers;
    try {
      markers = markersOf();
    } catch (err) {
      Tools.toast(err.message, true);
      return;
    }
    ui.setStatus('注释中：' + S.model.n + ' 个细胞 / ' + S.model.clusters.length + ' 个亚群…');
    try {
      S.res = MM.annotate(S.model, markers, {
        mode: S.params.mode,
        resolution: S.params.resolution,
      });
      paint();
    } catch (err) {
      console.error(err);
      S.res = null;
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">注释失败：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.res) return;
    const r = S.res;
    ui.setPlot(S.fig === 'score' ? MM.figScore(r, S.style) : MM.figAnno(r, S.style));
    const low = r.assign.filter((a) => a.margin < 0.3).length;
    ui.setChips('<span class="chip ok">细胞 <b>' + r.cells.length + '</b></span>'
      + '<span class="chip">亚群 <b>' + r.nCluster + '</b></span>'
      + '<span class="chip">细胞类型 <b>' + new Set(r.typeOf).size + '</b>/' + r.nType + '</span>'
      + '<span class="chip">marker 命中 <b>' + r.stats.genesUsed + '</b>/' + r.stats.markers + '</span>'
      + (low ? '<span class="chip warn">margin&lt;0.3 <b>' + low + '</b> 簇</span>' : '<span class="chip ok">margin 都 &gt;0.3</span>'));
    ui.setStatus((S.params.mode === 'given' ? '用表里的亚群' : 'k-means 重新聚类（k=' + r.nCluster + '）')
      + '；评分 = marker 跨簇 z 均值；虚线框 = 该簇注释结果'
      + (S.uploaded && S.uploaded.length ? '；marker 来自上传文件' : '；marker 为内置肺组织示例'));
  }

  function setMsg(id, html) {
    const el = view.querySelector('#' + id);
    if (el) el.innerHTML = html;
  }

  function adoptModel(model, label) {
    S.model = model;
    setMsg('mm-m1', '已载入 <b>' + TK.esc(label) + '</b>：' + model.n + ' 个细胞 / '
      + model.clusters.length + ' 个亚群 / ' + model.genes.length + ' 个基因列');
  }

  /* ---------------- 文件 ---------------- */
  async function ingestModel(file) {
    try {
      const text = /\.(csv|tsv|txt)$/i.test(file.name)
        ? await file.text()
        : (await XLSXRead(file)).map((r) => r.join('\t')).join('\n');
      const model = SCEngine.parseCells(text);
      adoptModel(model, file.name);
      run();
    } catch (err) {
      setMsg('mm-m1', '读取失败：' + TK.esc(err.message));
      Tools.toast('读取失败：' + err.message, true);
    }
  }

  async function ingestMarkers(file) {
    try {
      const rows = await XLSXRead(file);
      S.uploaded = MM.parseMarkers(rows);
      setMsg('mm-m2', '已载入 <b>' + TK.esc(file.name) + '</b>：' + S.uploaded.length + ' 个细胞类型 / '
        + S.uploaded.reduce((a, m) => a + m.genes.length, 0) + ' 个基因');
      S.params.tissue = 'custom';
      const sel = view.querySelector('#f_params_tissue');
      if (sel) sel.value = 'custom';
      if (S.model) run();
    } catch (err) {
      Tools.toast('marker 表读取失败：' + err.message, true);
    }
  }

  function loadDemo() {
    S.uploaded = null;
    S.params.tissue = 'lung';
    const sel = view.querySelector('#f_params_tissue');
    if (sel) sel.value = 'lung';
    adoptModel(MM.demo(), '示例（肺，构造数据）');
    setMsg('mm-m2', '示例用内置肺组织 marker；构造数据的标签是按 marker 种出来的，注释应当原样还原');
    run();
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#mm-figs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-fig]');
    if (!b) return;
    S.fig = b.dataset.fig;
    view.querySelectorAll('#mm-figs .tk-figbtn').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.querySelector('#mm-next').addEventListener('click', () => {
    const tabs = view.querySelectorAll('.tk-tab');
    if (tabs[1]) tabs[1].click();
  });
  view.querySelector('#mm-rerun').addEventListener('click', () => { if (S.model) run(); else Tools.toast('先载入数据', true); });
  view.querySelector('#mm-run').addEventListener('click', run);
  view.querySelector('#mm-demo').addEventListener('click', loadDemo);
  view.querySelector('#mm-cur').addEventListener('click', () => {
    if (!SC || !SC.model) { Tools.toast('单细胞页还没有载入数据', true); return; }
    S.uploaded = null;
    adoptModel(SC.model, '单细胞页已载入的数据');
    run();
  });
  view.querySelector('#mm-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(MM.tableCsv(S.res), 'celltype_annotation_' + Tools.stamp() + '.csv');
  });
  Tools.dropzone(view.querySelector('#mm-drop1'), '.csv,.tsv,.txt,.xlsx', ingestModel);
  Tools.dropzone(view.querySelector('#mm-drop2'), '.csv,.tsv,.txt,.xlsx', ingestMarkers);

  ui.bind(S, (path) => {
    if (['params.tissue', 'params.mode', 'params.resolution'].indexOf(path) >= 0) { if (S.model) run(); return; }
    paint();
  });

  ui.onExport(() => 'celltype_' + S.fig + '_' + Tools.stamp());

  (async function init() {
    try {
      /* 平台里已经载入过单细胞数据就直接用，省一次上传 */
      if (typeof SC !== 'undefined' && SC.model) {
        adoptModel(SC.model, '单细胞页已载入的数据');
        run();
      } else {
        loadDemo();
      }
    } catch (err) {
      console.warn(err);
      ui.setStatus('初始化失败：' + err.message);
    }
  })();
};
