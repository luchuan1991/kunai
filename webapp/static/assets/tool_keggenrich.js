/* 富集分析（KEGG）· 单细胞版页面
 *
 * 版式对齐平台卡片：左侧画布（气泡图 / 条带图 / 双拼），右侧三页签「上传数据 / 图形设置 / 说明」。
 * 数据入口接受 .rds（marker 表）与 csv / tsv / xlsx；统计在后端 /api/keggenrich/enrich。
 */
Pages.tool_keggenrich = function (view, it) {
  const SP = [
    ['hsa', '人（Homo sapiens）'], ['mmu', '小鼠（Mus_musculus）'], ['rno', '大鼠（Rattus norvegicus）'],
    ['dme', '果蝇（Drosophila melanogaster）'], ['dre', '斑马鱼（Danio rerio）'], ['bta', '牛（Bos taurus）'],
    ['mcc', '猕猴（Macaca mulatta）'], ['cfa', '犬（Canine）'], ['gga', '鸡（Gallus gallus）'],
  ];
  const S = {
    res: null, info: null, table: null, source: '',
    fig: 'bubble',
    params: {
      species: 'hsa', aspect: 'all', topN: 10, colorBy: 'padj', sizeBy: 'count', xMetric: 'geneRatio',
      cluster: 'all', lfc: 0.25, padjCut: 0.05, topPerCluster: 0,
    },
    style: Object.assign({}, KGE.DEFAULTS, { title: '', width: 760, height: 580 }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: 'Seurat marker 表 → KEGG 通路，超几何检验 + BH + Storey q',
  });

  view.querySelector('.tk-stage').insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="ke-figs">'
    + '<button class="tk-figbtn on" data-fig="bubble">气泡图</button>'
    + '<button class="tk-figbtn" data-fig="bar">条带图</button>'
    + '<button class="tk-figbtn" data-fig="pair">双拼（A/B）</button></div>');

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>参数选择</b></div>'
    + TK.field({
      key: 'params.species', label: '物种选择', type: 'select',
      options: SP.map((s) => ({ v: s[0], t: s[1] })),
    }, S.params.species)
    + TK.field({
      key: 'params.aspect', label: '功能选择', type: 'select',
      tip: 'KEGG 通路没有 BP / CC / MF 三个本体（那是 GO 的分法）。'
        + '这一栏保留 all / BP / CC / MF 是为了与平台面板一致，选后三个等同 all；'
        + '要按本体看请用「富集分析（GO）」卡片。',
      options: [{ v: 'all', t: 'all' }, { v: 'BP', t: 'BP' }, { v: 'CC', t: 'CC' }, { v: 'MF', t: 'MF' }],
    }, S.params.aspect)
    + TK.field({
      key: 'params.topN', label: '显示数目', type: 'number', num: true, min: 1, max: 40,
      tip: '图上展示前 N 条通路，按 p 值从小到大取（默认 10）。超过 20 条时先加高画布，否则行距被压扁、名字互相压住。',
    }, S.params.topN)
    + TK.field({
      key: 'params.colorBy', label: '颜色定义', type: 'select',
      options: [{ v: 'p', t: 'pvalue' }, { v: 'padj', t: 'p.adjust' }, { v: 'qvalue', t: 'qvalue' }],
    }, S.params.colorBy)
    + TK.field({
      key: 'params.sizeBy', label: '大小定义', type: 'select',
      options: [{ v: 'count', t: 'Count' }, { v: 'geneRatio', t: 'GeneRatio' }],
    }, S.params.sizeBy)
    + TK.field({
      key: 'params.xMetric', label: 'X轴定义', type: 'select',
      options: [{ v: 'geneRatio', t: 'GeneRatio' }, { v: 'count', t: 'Count' }],
    }, S.params.xMetric)
    + '<div class="tk-note" id="ke-aspect"></div>'
    + '<div class="tk-sec"><b>文件上传</b></div>'
    + '<div class="tk-drop" id="ke-drop">点击选择文件，或把 .rds / marker 表拖进来（csv、tsv、xlsx）</div>'
    + '<div class="tk-hint" id="ke-file">还没有载入数据。rds 只有在里面存的是 data.frame（marker 表 / 基因表）时能直读；'
    + 'Seurat 对象请在 R 里执行 <code>write.csv(FindAllMarkers(obj), "markers.csv")</code> 后再上传。</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="ke-run">跑富集</button>'
    + '<button class="btn sm" id="ke-demo">示例数据</button>'
    + '<button class="btn sm" id="ke-csv">导出表格</button></div>'
    + '<details class="wsec" style="margin-top:8px"><summary>marker 筛选<i>4</i></summary><div class="wsec-b">'
    + TK.field({
      key: 'params.lfc', label: 'marker log2FC 下限', type: 'number', num: true, step: 0.05, min: 0, max: 5,
      tip: '只保留 avg_log2FC 大于该值的 marker（FindAllMarkers 的 only.pos 逻辑），默认 0.25 即 Seurat 默认阈值。'
        + '表里没有这一列时该设置不起作用。',
    }, S.params.lfc)
    + TK.field({ key: 'params.padjCut', label: 'marker padj 上限', type: 'number', num: true, step: 0.01, min: 0, max: 1 }, S.params.padjCut)
    + TK.field({ key: 'params.topPerCluster', label: '每簇最多取 N', type: 'number', num: true, min: 0, max: 500 }, S.params.topPerCluster)
    + '<div class="tk-field"><label>按簇筛选<i class="tk-tip" data-tip="'
    + TK.esc('只拿某一个簇的 marker 去富集。选「全部簇」是把所有簇的 marker 混在一起跑，适合看整体功能倾向；'
      + '判断「这个簇是什么细胞」时应当按簇分开跑。')
    + '">?</i></label><select class="tk-input" id="ke-clu"><option value="all">全部簇</option></select></div>'
    + '</div></details>'
    + '<div class="tk-table" id="ke-table" style="max-height:280px"></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body) {
    return '<details class="wsec"' + (secSeq++ === 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas / 等宽' }],
      }, S.style.font)
      + TK.field({ key: 'style.labelSize', label: '通路名字号', type: 'range', min: 8, max: 18, step: 1 }, S.style.labelSize)
      + TK.field({ key: 'style.axisSize', label: '坐标字号', type: 'range', min: 8, max: 18, step: 1 }, S.style.axisSize)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 1 }, S.style.legendSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize))
    + sec('图形设置',
      TK.field({ key: 'style.pointMin', label: '气泡最小半径', type: 'range', min: 2, max: 12, step: 0.5 }, S.style.pointMin)
      + TK.field({ key: 'style.pointMax', label: '气泡最大半径', type: 'range', min: 5, max: 26, step: 0.5 }, S.style.pointMax)
      + TK.field({ key: 'style.barRatio', label: '条高占比', type: 'range', min: 0.3, max: 0.95, step: 0.05 }, S.style.barRatio)
      + TK.field({ key: 'style.truncate', label: '名字截断', type: 'range', min: 90, max: 420, step: 10 }, S.style.truncate)
      + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.showValue', label: '条末标数值', type: 'switch' }, S.style.showValue)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + sec('图形颜色',
      TK.field({ key: 'style.colorLow', label: '低', type: 'color', tip: '色标低端（最不显著，−log10 最小）的颜色。' }, S.style.colorLow)
      + TK.field({ key: 'style.colorMid', label: '中', type: 'color', tip: '色标中段颜色。默认紫，让两端过渡不出现灰带。' }, S.style.colorMid)
      + TK.field({ key: 'style.colorHigh', label: '高', type: 'color', tip: '色标高端（最显著，−log10 最大）的颜色。国内期刊习惯红。' }, S.style.colorHigh)
      + '<div class="tk-row"><button class="btn sm" id="ke-rand">随机变色</button>'
      + '<button class="btn sm" id="ke-reset">复位</button></div>'));

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>算的是什么</b>：把 marker 基因映射到 KEGG 通路，检验某条通路的基因是否比随机抽样更多。'
    + '超几何分布右尾给 pvalue，BH 给 p.adjust，Storey（λ=0.5）给 qvalue；'
    + 'Count = 命中基因数，GeneRatio = Count / 输入基因数，BgRatio = 通路基因数 / 背景基因数，'
    + 'RichFactor = Count / 通路基因数。与 clusterProfiler::enrichKEGG 的写法一致。</p>'
    + '<p><b>输入</b>：单细胞降维聚类后的 marker 表（FindAllMarkers 那种：gene、cluster、avg_log2FC、'
    + 'p_val、p_val_adj），也接受只有一列基因名的清单。rds 只在里面存的是 data.frame 时能直读；'
    + 'Seurat 的 S4 对象本机解不了，页面会给出一行 R 导出命令。</p>'
    + '<p><b>为什么有「marker 筛选」</b>：FindAllMarkers 的全表里绝大多数基因不显著，'
    + '直接拿去富集等于把全转录组当输入。默认只留 avg_log2FC &gt; 0.25 且 p_val_adj &lt; 0.05 的'
    + '正向 marker——这两个阈值来自 Seurat 默认值，写方法段时要写清。</p>'
    + '<p><b>「功能选择」为什么选 BP/CC/MF 没变化</b>：KEGG 通路没有生物过程 / 细胞组分 / '
    + '分子功能这层划分，那是 GO 的本体。这里保留 all / BP / CC / MF 是为了与平台面板一致，'
    + '选后三个等同 all。要按本体看，请用「富集分析（GO）」卡片。</p>'
    + '<p><b>怎么看结果</b>：先看 p.adjust 再看 Count。KEGG 通路大小差别极大——'
    + '「Pathways in cancer」有 500+ 基因，命中 30 个也不显著；小而干净的通路'
    + '（Lysosome 128、Legionellosis 57）更容易给出可解释的结论。'
    + '通路之间基因重叠严重（免疫类通路尤其明显），显著项常成串出现，这不是多个独立发现。</p>'
    + '<p><b>数据来源</b>：KEGG PATHWAY（Kanehisa M 等，<i>Nucleic Acids Res</i> 2023, 51:D587–D599）；'
    + '通路–基因注释取自 Enrichr 维护的 KEGG_2021_Human / KEGG_2019_Mouse 快照'
    + '（KEGG 官方 REST 在本机网络下不通，无法逐次现查）；符号与 Ensembl 换算用 HGNC 全表。</p>'
    + '<p><b>物种</b>：已构建人（320 条通路）与小鼠（302 条）。其余 7 个物种的通路注释尚未落地，'
    + '选到会明确报错而不是退化成人的结果。</p>'
    + '</div>');

  /* ---------------- 出图 ---------------- */
  function paint() {
    if (!S.res) return;
    const st = Object.assign({}, S.style, {
      topN: S.params.topN, colorBy: S.params.colorBy,
      sizeBy: S.params.sizeBy, xMetric: S.params.xMetric,
    });
    const svg = S.fig === 'bar' ? KGE.figBar(S.res, st)
      : S.fig === 'pair' ? KGE.figPair(S.res, st) : KGE.figBubble(S.res, st);
    ui.setPlot(svg);
    const r = S.res;
    const sig = r.rows.filter((x) => x.padj < 0.05).length;
    const m = r.markers || {};
    ui.setChips('<span class="chip ' + (r.rows.length ? 'ok' : 'warn') + '">背景 <b>' + r.background.genes + '</b> 基因</span>'
      + '<span class="chip">marker <b>' + (m.used == null ? '?' : m.used) + '</b>/' + (m.total == null ? '?' : m.total) + '</span>'
      + '<span class="chip">通路 <b>' + r.rows.length + '</b> 条</span>'
      + '<span class="chip">padj&lt;0.05 <b>' + sig + '</b></span>'
      + (S.source ? '<span class="chip">' + TK.esc(S.source) + '</span>' : ''));
    ui.setStatus((S.fig === 'pair' ? '双拼为投稿拼版（画布宽 2×），屏幕上按比例缩小，导出 PNG/PDF 才是原尺寸；' : '')
      + '按 pvalue 排序，图上取前 ' + S.params.topN + ' 条；通路大小 '
      + (r.params ? r.params.minSize + '–' + r.params.maxSize : '10–500')
      + (r.input && r.input.unknownCount ? '；' + r.input.unknownCount + ' 个基因不在 KEGG 里' : ''));
    const tbl = view.querySelector('#ke-table');
    if (tbl) {
      tbl.innerHTML = '<table><thead><tr><th>通路</th><th>Count</th><th>GeneRatio</th>'
        + '<th>p.adjust</th></tr></thead><tbody>'
        + r.rows.slice(0, 25).map((x) => '<tr>'
          + '<td style="white-space:normal;max-width:170px">' + TK.esc(x.name) + '</td>'
          + '<td>' + x.hits + '</td><td>' + x.geneRatio + '</td>'
          + '<td title="p=' + x.p.toExponential(2) + ' · q=' + (x.qvalue == null ? '-' : x.qvalue.toExponential(2))
          + '">' + fmt(x.padj) + '</td></tr>').join('')
        + '</tbody></table>';
    }
  }
  function fmt(p) {
    if (p == null) return '-';
    return p < 1e-4 ? Number(p).toExponential(1) : Number(p).toFixed(4);
  }

  function aspectNote() {
    const el = view.querySelector('#ke-aspect');
    if (!el) return;
    if (S.params.aspect === 'all') {
      el.innerHTML = 'KEGG 通路没有 BP / CC / MF 本体划分；「功能选择」这一栏与平台面板保持一致，'
        + '选后三个等同 all（要看本体请用 GO 富集卡片）。';
    } else {
      el.innerHTML = '<b>已选 ' + TK.esc(S.params.aspect) + '</b>：KEGG 里没有这个分区，'
        + '本次仍返回全部通路（等同 all）。GO 三本体请在「富集分析（GO）」卡片里做。';
    }
  }

  /* ---------------- 跑富集 ---------------- */
  async function run() {
    if (!S.table) { Tools.toast('先载入数据或点「示例数据」', true); return; }
    ui.setStatus('计算中…');
    try {
      const res = await fetch('/api/keggenrich/enrich', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          table: S.table,
          species: S.params.species,
          cluster: S.params.cluster || 'all',
          lfc: S.params.lfc,
          padjCut: S.params.padjCut,
          topPerCluster: S.params.topPerCluster || 0,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'HTTP ' + res.status);
      S.res = data;
      fillClusters();
      paint();
      const m = data.markers || {};
      if (m.flags && !m.flags.lfc && !m.flags.cluster) {
        Tools.toast('表里没有 cluster / log2FC 列，按基因清单直接富集');
      }
    } catch (err) {
      console.error(err);
      S.res = null;
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">富集失败：' + TK.esc(err.message) + '</div>');
      Tools.toast('富集失败：' + err.message, true);
    }
  }

  function fillClusters() {
    const sel = view.querySelector('#ke-clu');
    if (!sel || !S.res || !S.res.markers) return;
    const cs = S.res.markers.clusters || [];
    const cur = S.params.cluster || 'all';
    sel.innerHTML = '<option value="all">全部簇（' + cs.length + ' 个簇合并）</option>'
      + cs.map((c) => '<option value="' + TK.esc(c) + '"' + (c === cur ? ' selected' : '') + '>簇 ' + TK.esc(c) + '</option>').join('');
    if (cs.indexOf(cur) < 0 && cur !== 'all') { S.params.cluster = 'all'; sel.value = 'all'; }
  }

  /* ---------------- 载入数据 ---------------- */
  function setTable(rows, label) {
    S.table = rows;
    S.source = label;
    const el = view.querySelector('#ke-file');
    if (el) {
      el.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + Math.max(0, rows.length - 1) + ' 行 × '
        + (rows[0] ? rows[0].length : 0) + ' 列';
    }
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/api/keggenrich/demo')).json();
      const head = ['cluster', 'gene', 'avg_log2FC', 'p_val', 'p_val_adj'];
      const rows = [head].concat((d.rows || []).map((r) => [r.cluster, r.gene, r.log2FC, r.p, r.padj]));
      setTable(rows, '示例 marker 表');
      S.params.cluster = 'all';
      await run();
    } catch (err) {
      Tools.toast('示例数据取不到：' + err.message, true);
    }
  }

  async function ingest(file) {
    const name = file.name || '';
    try {
      if (/\.(rds|rda|rdata)$/i.test(name)) {
        ui.setStatus('读取 rds…');
        const fd = new FormData();
        fd.append('file', file);
        const res = await fetch('/api/keggenrich/rds', { method: 'POST', body: fd });
        const data = await res.json();
        if (!res.ok) {
          const d = data.detail || {};
          const msg = typeof d === 'string' ? d : (d.message || 'rds 读取失败');
          const code = (typeof d === 'object' && d.code) ? d.code : '';
          ui.setStatus('');
          ui.setPlot('<div class="tk-note" style="margin:20px;line-height:1.9"><b>'
            + TK.esc(msg) + '</b><br>在 R 里导出 marker 表后再上传：<br>'
            + '<pre style="white-space:pre-wrap;font-size:12px;background:#f6f8fc;padding:8px;border-radius:6px">'
            + TK.esc(code || 'write.csv(FindAllMarkers(obj, only.pos = TRUE), "markers.csv", row.names = FALSE)')
            + '</pre>导出后把 csv 拖进本页即可，统计口径不变。</div>');
          Tools.toast(msg, true);
          return;
        }
        const tn = (data.tables && data.tables[0] && data.tables[0].name) || '';
        setTable(data.rows, name + (/^(none|)$/i.test(tn) ? '' : '（对象 ' + tn + '）'));
      } else {
        const rows = await XLSXRead(file);
        if (!rows.length) throw new Error('文件是空的');
        setTable(rows, name);
      }
      S.params.cluster = 'all';
      await run();
    } catch (err) {
      ui.setStatus('');
      Tools.toast('读取失败：' + err.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#ke-figs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-fig]');
    if (!b) return;
    S.fig = b.dataset.fig;
    view.querySelectorAll('#ke-figs .tk-figbtn').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.querySelector('#ke-run').addEventListener('click', run);
  view.querySelector('#ke-demo').addEventListener('click', loadDemo);
  view.querySelector('#ke-clu').addEventListener('change', (e) => { S.params.cluster = e.target.value; run(); });
  view.querySelector('#ke-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(KGE.tableCsv(S.res), 'kegg_enrich_' + Tools.stamp() + '.csv');
  });
  Tools.dropzone(view.querySelector('#ke-drop'), '.rds,.rda,.rdata,.csv,.tsv,.txt,.xlsx', ingest);

  const PALETTES = [
    ['#2f6fd0', '#8b2fc9', '#c62828'],
    ['#1f9e8f', '#c9a227', '#b02a5b'],
    ['#3b5bdb', '#7048e8', '#e8590c'],
    ['#0b7285', '#5f3dc4', '#d6336c'],
    ['#495057', '#868e96', '#c92a2a'],
    ['#1971c2', '#2f9e44', '#f08c00'],
  ];
  view.querySelector('#ke-rand').addEventListener('click', () => {
    let k = Math.floor(Math.random() * PALETTES.length);
    const cur = PALETTES.findIndex((p) => p[0] === S.style.colorLow);
    if (k === cur) k = (k + 1) % PALETTES.length;
    const p = PALETTES[k];
    S.style.colorLow = p[0]; S.style.colorMid = p[1]; S.style.colorHigh = p[2];
    ['colorLow', 'colorMid', 'colorHigh'].forEach((key, i) => {
      const el = view.querySelector('#f_style_' + key);
      if (el) el.value = p[i];
    });
    paint();
  });
  view.querySelector('#ke-reset').addEventListener('click', () => {
    S.style.colorLow = KGE.DEFAULTS.colorLow;
    S.style.colorMid = KGE.DEFAULTS.colorMid;
    S.style.colorHigh = KGE.DEFAULTS.colorHigh;
    ['colorLow', 'colorMid', 'colorHigh'].forEach((key) => {
      const el = view.querySelector('#f_style_' + key);
      if (el) el.value = S.style[key];
    });
    paint();
  });

  ui.bind(S, (path) => {
    if (path === 'params.aspect') { aspectNote(); return; }
    /* 改物种 / marker 阈值要重算；其余（显示数目、颜色、大小、X 轴、样式）只重画 */
    if (['params.species', 'params.lfc', 'params.padjCut', 'params.topPerCluster'].indexOf(path) >= 0) { run(); return; }
    paint();
  });

  ui.onExport(() => 'kegg_enrich_' + S.fig + '_' + Tools.stamp());

  (async function init() {
    aspectNote();
    try {
      S.info = await (await fetch('/api/keggenrich/info')).json();
      const built = (S.info.built || []).map((x) => x.id);
      const sel = view.querySelector('#f_params_species');
      if (sel) {
        sel.innerHTML = SP.map((s) => '<option value="' + s[0] + '"'
          + (s[0] === S.params.species ? ' selected' : '') + '>' + TK.esc(s[1])
          + (built.indexOf(s[0]) >= 0 ? '' : '（未构建）') + '</option>').join('');
      }
      if (!S.info.ready) {
        ui.setPlot('<div class="tk-note" style="margin:24px">KEGG 通路库未就绪：先运行 '
          + '<code>python scripts/build_kegg_gene_background.py</code></div>');
        return;
      }
      await loadDemo();
    } catch (err) {
      console.warn(err);
      ui.setStatus('后端未连接，取不到 /api/keggenrich/info');
    }
  })();
};
