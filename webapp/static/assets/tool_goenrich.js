/* 富集分析（GO）· 单细胞版页面
 *
 * 版式对齐平台卡片：左侧画布（气泡图 / 条带图），右侧三页签「上传数据 / 图形设置 / 说明」。
 * 数据入口接受 .rds（marker 表）与 csv / tsv / xlsx；统计在后端 /api/goenrich/enrich。
 *
 * 与 KEGG 那张卡的差别：GO 有 BP/CC/MF 三个本体，「功能选择」是真参数而不是摆设；
 * 图形设置里多三个可改文字（X 轴标题、两个图例名称）与排序方式，都对应平台截图。
 */
Pages.tool_goenrich = function (view, it) {
  const SP = [
    ['hsa', '人（Homo sapiens）'], ['mmu', '小鼠（Mus_musculus）'], ['rno', '大鼠（Rattus norvegicus）'],
    ['dme', '果蝇（Drosophila melanogaster）'], ['dre', '斑马鱼（Danio rerio）'], ['bta', '牛（Bos taurus）'],
    ['mcc', '猕猴（Macaca mulatta）'], ['cfa', '犬（Canine）'], ['gga', '鸡（Gallus gallus）'],
  ];
  const ASPECT_ORDER = ['BP', 'CC', 'MF'];      // 面板里的下拉顺序与平台截图一致：BP / CC / MF / all
  const S = {
    res: null, info: null, table: null, source: '',
    fig: 'bubble',
    params: {
      species: 'hsa', aspect: 'all', topN: 10, colorBy: 'padj', sizeBy: 'count', xMetric: 'geneRatio',
      cluster: 'all', lfc: 0.25, padjCut: 0.05, topPerCluster: 0,
    },
    style: Object.assign({}, GOE.DEFAULTS, { title: '', width: 760, height: 600 }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: 'Seurat marker 表 → GO 三本体，超几何检验 + BH + Storey q',
  });

  view.querySelector('.tk-stage').insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="goe-figs">'
    + '<button class="tk-figbtn on" data-fig="bubble">气泡图</button>'
    + '<button class="tk-figbtn" data-fig="bar">条带图</button></div>');

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>参数选择</b></div>'
    + TK.field({
      key: 'params.species', label: '物种选择', type: 'select',
      tip: '选择数据所属物种。GO 注释库按物种各自构建，选错物种通常表现为「一个基因都对不上」，'
        + '不会悄悄退化成人的结果。',
      options: SP.map((s) => ({ v: s[0], t: s[1] })),
    }, S.params.species)
    + TK.field({
      key: 'params.aspect', label: '功能选择', type: 'select',
      tip: 'BP 生物学过程（细胞在做什么）、CC 细胞组分（在哪做）、MF 分子功能（分子层面能干什么）。'
        + 'all 是把三个本体混在一起排 p 值——条目数最多的 BP/CC 容易霸榜，'
        + '所以只看单一本体通常比 all 更好解释。',
      options: ASPECT_ORDER.map((a) => ({ v: a, t: a })).concat([{ v: 'all', t: 'all' }]),
    }, S.params.aspect)
    + TK.field({
      key: 'params.topN', label: '显示数目', type: 'number', num: true, min: 1, max: 40,
      tip: '图上展示前 N 条 GO 术语，默认 10。超过 20 条时先加高画布，否则行距被压扁、术语名互相压住。',
    }, S.params.topN)
    + TK.field({
      key: 'params.colorBy', label: '颜色定义', type: 'select',
      tip: '气泡/条带配哪个显著性指标。pvalue 是原始的、p.adjust 是 BH 校正后的、qvalue 是 Storey 的；'
        + '图上颜色按 −log10 取值，所以越红越显著。',
      options: [{ v: 'p', t: 'pvalue' }, { v: 'padj', t: 'p.adjust' }, { v: 'qvalue', t: 'qvalue' }],
    }, S.params.colorBy)
    + TK.field({
      key: 'params.sizeBy', label: '大小定义', type: 'select',
      tip: '气泡半径代表什么：Count 是命中基因数，GeneRatio 是命中数 / 输入基因数。'
        + '条带图不用这一项（条长由 X 轴决定）。',
      options: [{ v: 'geneRatio', t: 'GeneRatio' }, { v: 'count', t: 'Count' }],
    }, S.params.sizeBy)
    + TK.field({
      key: 'params.xMetric', label: 'X轴定义', type: 'select',
      tip: '横轴长度代表什么。Count 更容易和读者直觉对上；GeneRatio 已经除掉了输入基因数，'
        + '在不同簇之间比较时更公平。',
      options: [{ v: 'geneRatio', t: 'GeneRatio' }, { v: 'count', t: 'Count' }],
    }, S.params.xMetric)
    + '<div class="tk-note" id="goe-aspect"></div>'
    + '<div class="tk-sec"><b>文件上传</b></div>'
    + '<div class="tk-field"><label for="goe-name">文件名</label>'
    + '<div class="tk-row" style="gap:6px;flex-wrap:nowrap">'
    + '<input id="goe-name" class="tk-input" readonly placeholder="请输入内容" style="flex:1;min-width:0">'
    + '<button class="btn sm primary" id="goe-pick" style="white-space:nowrap">选择文件</button>'
    + '</div></div>'
    + '<div class="tk-drop" id="goe-drop">或把 .rds（marker 表）/ csv / tsv / xlsx 拖到这里</div>'
    + '<div class="tk-hint" id="goe-file">还没有载入数据。rds 只有在里面存的是 data.frame（marker 表 / 基因表）时能直读；'
    + 'Seurat 对象请在 R 里执行 <code>write.csv(FindAllMarkers(obj), "markers.csv")</code> 后再上传。</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="goe-run">跑富集</button>'
    + '<button class="btn sm" id="goe-demo">示例数据</button>'
    + '<button class="btn sm" id="goe-csv">导出表格</button></div>'
    + '<details class="wsec" style="margin-top:8px"><summary>marker 筛选<i>4</i></summary><div class="wsec-b">'
    + TK.field({
      key: 'params.lfc', label: 'marker log2FC 下限', type: 'number', num: true, step: 0.05, min: 0, max: 5,
      tip: '只保留 avg_log2FC 大于该值的 marker（FindAllMarkers 的 only.pos 逻辑），默认 0.25 即 Seurat 默认阈值。'
        + '表里没有这一列时该设置不起作用。',
    }, S.params.lfc)
    + TK.field({
      key: 'params.padjCut', label: 'marker padj 上限', type: 'number', num: true, step: 0.01, min: 0, max: 1,
      tip: '只保留 p_val_adj 小于该值的 marker。默认 0.05。表里没有 padj 列时不起作用。',
    }, S.params.padjCut)
    + TK.field({
      key: 'params.topPerCluster', label: '每簇最多取 N', type: 'number', num: true, min: 0, max: 500,
      tip: '每个簇只取最显著的前 N 个 marker（0 = 不限）。簇多时用它压住输入规模，'
        + '否则几个大簇会把背景基因数撑满，小簇的信号被稀释。',
    }, S.params.topPerCluster)
    + '<div class="tk-field"><label>按簇筛选<i class="tk-tip" data-tip="'
    + TK.esc('只拿某一个簇的 marker 去富集。选「全部簇」是把所有簇的 marker 混在一起跑，适合看整体功能倾向；'
      + '判断「这个簇是什么细胞」时应当按簇分开跑。')
    + '">?</i></label><select class="tk-input" id="goe-clu"><option value="all">全部簇</option></select></div>'
    + '</div></details>'
    + '<div class="tk-table" id="goe-table" style="max-height:280px"></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  /* 默认展开「文本样式 / 图形设置 / 图形颜色」——平台面板也是这样，
   * 这三组是真正要动的地方；标题与图形大小偶尔才用，收起省滚动。 */
  const OPEN_SEC = [0, 2, 3];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN_SEC.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const sortRadio = (v, t, cur) => '<label style="display:inline-flex;align-items:center;gap:4px;margin-right:12px;'
    + 'font-size:12px;color:#3a4252;cursor:pointer">'
    + '<input type="radio" name="goe-sort" data-bind="style.sortBy" value="' + v + '"'
    + (cur === v ? ' checked' : '') + ' style="accent-color:#1f6feb;margin:0"> ' + t + '</label>';

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        tip: '整张图的字体。投英文期刊用 Arial / Times；Terms 名里带数字比例（如 p53）时 Arial 更清楚。',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas / 等宽' }],
      }, S.style.font)
      + TK.field({ key: 'style.axisSize', label: '坐标字号', type: 'range', min: 8, max: 18, step: 1 }, S.style.axisSize)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 1 }, S.style.legendSize))
    + sec('标题设置',
      TK.field({
        key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题',
        tip: '画在画布顶部居中。平台默认不画，拼图时写「Figure 4C」这类图号更省事。',
      }, S.style.title)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize))
    + sec('图形设置',
      TK.field({
        key: 'style.xAxisTitle', label: 'X轴标题', type: 'text', ph: 'GeneRatio',
        tip: '横轴标题。改「X轴定义」时会自动跟着换（GeneRatio / Count）；手动改过之后就不再自动跟随。',
      }, S.style.xAxisTitle)
      + TK.field({
        key: 'style.colorLegendName', label: '颜色图例名称', type: 'text', ph: 'p.adjust',
        tip: '色标上方那行字。图上颜色按 −log10(该指标) 取值，所以「p.adjust」写作「−log10(p.adjust)」更严谨。',
      }, S.style.colorLegendName)
      + TK.field({
        key: 'style.sizeLegendName', label: '图形图例名称', type: 'text', ph: 'Count',
        tip: '气泡大小图例的标题，通常写 Count 或 GeneRatio；条带图没有大小图例，这一项不起作用。',
      }, S.style.sizeLegendName)
      + TK.field({
        key: 'style.barRatio', label: '柱子宽度', type: 'range', min: 0.3, max: 0.95, step: 0.05,
        tip: '条带图里一根条占一行的高度比例。条数少时调小更像条形图，条数多时调大可减少空白。',
      }, S.style.barRatio)
      + TK.field({
        key: 'style.labelSize', label: '标签字号', type: 'range', min: 8, max: 18, step: 1,
        tip: '左侧 GO 术语名的字号。GO 名字普遍很长（positive regulation of …），'
          + '字号调小反而能留出更多横轴空间；配合上面的「术语名截断」一起用。',
      }, S.style.labelSize)
      + '<div class="tk-field"><span><label>排序方式<i class="tk-tip" data-tip="'
      + TK.esc('行顺序怎么排。默认 = 结果表顺序（按 pvalue 升序，最显著的在上）；'
        + '颜色 = 按颜色指标从大到小；数值 = 按 X 轴数值；大小 = 按 Count / GeneRatio。'
        + '只改行的顺序，不改变「取前 N 条」的规则——前 N 条永远按 pvalue 取。'
        + '注意：颜色定义选 p.adjust 时，「颜色」与「默认」排出来几乎一样，这是正常的。')
      + '">?</i></label></span><span style="display:flex;flex-wrap:wrap;justify-content:flex-end">'
      + sortRadio('default', '默认', S.style.sortBy) + sortRadio('color', '颜色', S.style.sortBy)
      + sortRadio('value', '数值', S.style.sortBy) + sortRadio('size', '大小', S.style.sortBy)
      + '</span></div>'
      + TK.field({
        key: 'style.truncate', label: '术语名截断', type: 'range', min: 90, max: 420, step: 10,
        tip: '术语名超过这个像素宽就加省略号。GO 名字普遍很长（positive regulation of …），'
          + '需要全名时导出 SVG 后在 AI 里改回。',
      }, S.style.truncate)
      + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.showValue', label: '条末标数值', type: 'switch' }, S.style.showValue))
    + sec('图形颜色',
      TK.field({ key: 'style.colorLow', label: '低', type: 'color', tip: '色标低端（最不显著，−log10 最小）的颜色。' }, S.style.colorLow)
      + TK.field({ key: 'style.colorMid', label: '中', type: 'color', tip: '色标中段颜色。默认紫，让两端过渡不出现灰带。' }, S.style.colorMid)
      + TK.field({ key: 'style.colorHigh', label: '高', type: 'color', tip: '色标高端（最显著，−log10 最大）的颜色。国内期刊习惯红。' }, S.style.colorHigh)
      + '<div class="tk-row"><button class="btn sm" id="goe-rand">随机变色</button>'
      + '<button class="btn sm" id="goe-reset">复位</button></div>'
      + '<div class="tk-hint">三段渐变按「低 → 中 → 高」插值；只改配色，不改显著性。</div>')
    + sec('图形大小',
      TK.field({ key: 'style.pointMin', label: '气泡最小半径', type: 'range', min: 2, max: 12, step: 0.5 }, S.style.pointMin)
      + TK.field({ key: 'style.pointMax', label: '气泡最大半径', type: 'range', min: 5, max: 26, step: 0.5 }, S.style.pointMax)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height)));

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>算的是什么</b>：把 marker 基因映射到 GO 术语，检验某个术语下的基因是否比随机抽样更多。'
    + '超几何分布右尾给 pvalue，BH 给 p.adjust，Storey（λ=0.5）给 qvalue；'
    + 'Count = 命中基因数，GeneRatio = Count / 输入基因数，BgRatio = 术语基因数 / 背景基因数，'
    + 'RichFactor = Count / 术语基因数。写法与 <code>clusterProfiler::enrichGO</code> 一致，'
    + '术语大小默认 10–500（minGSSize / maxGSSize）。</p>'
    + '<p><b>三个本体不是一回事</b>：BP 说的是「细胞在做什么」（比如 T cell activation），'
    + 'CC 是「在哪做」（lysosome、phagocytic vesicle），MF 是「分子层面能干什么」（chemokine activity）。'
    + '「功能选择」选 all 是把三者混在一起排 p 值——条目数最多的那类容易挤满榜单，'
    + '所以页面上会标出图上 N 条里 BP / CC / MF 各占几条。想得到能写进结论的那句话，'
    + '建议按本体分开跑，尤其别让 CC 的「膜」「细胞器」条目把 BP 的机制线索挤掉。</p>'
    + '<p><b>GO 是 DAG，不是通路表</b>：父子术语共享基因，一个基因变化会同时点亮「X」和「regulation of X」。'
    + '显著项成串出现不是多个独立发现，而是一件事的多个描述层级。'
    + '写结果时挑最具体的那几个层级（叶子方向），别把沿路径的所有术语都当结论。</p>'
    + '<p><b>输入</b>：单细胞降维聚类后的 marker 表（FindAllMarkers 那种：gene、cluster、avg_log2FC、'
    + 'p_val、p_val_adj），也接受只有一列基因名的清单。rds 只在里面存的是 data.frame 时能直读；'
    + 'Seurat 的 S4 对象本机解不了，页面会给出一行 R 导出命令。</p>'
    + '<p><b>为什么有「marker 筛选」</b>：FindAllMarkers 全表里绝大多数基因不显著，'
    + '直接拿去富集等于把全转录组当输入，最后一定显著、但没有解释力。'
    + '默认只留 avg_log2FC &gt; 0.25 且 p_val_adj &lt; 0.05 的正向 marker，'
    + '这两个阈值来自 Seurat 默认值，写方法段时要写清。</p>'
    + '<p><b>数据来源</b>：基因本体（Gene Ontology Consortium，<i>Nucleic Acids Res</i> 2023, 51:D523–D531）；'
    + '注释取自各物种的 GOA GAF（goa_human、mgi、rgd、flybase、zfin、bovine、canine、chicken 等）'
    + '与 go-basic.obo 的术语结构，脚本 <code>scripts/build_go_gene_background.py</code> 生成本地快照。</p>'
    + '<p><b>物种</b>：人 / 小鼠 / 大鼠 / 果蝇 / 斑马鱼 / 牛 / 犬 / 鸡 八个物种的注释已落地；'
    + '猕猴暂无官方 GAF，选中会明确报错而不是退化成人的结果。</p>'
    + '</div>');

  /* ---------------- 出图 ---------------- */
  function paint() {
    if (!S.res) return;
    const st = Object.assign({}, S.style, {
      topN: S.params.topN, colorBy: S.params.colorBy,
      sizeBy: S.params.sizeBy, xMetric: S.params.xMetric,
    });
    ui.setPlot(GOE.fig(S.fig, S.res, st));
    const r = S.res;
    const sig = r.rows.filter((x) => x.padj < 0.05).length;
    const m = r.markers || {};
    const top = GOE.aspectOfTop(r, S.params.topN);
    ui.setChips('<span class="chip ' + (r.rows.length ? 'ok' : 'warn') + '">背景 <b>'
      + (r.background ? r.background.genes : '?') + '</b> 基因</span>'
      + '<span class="chip">marker <b>' + (m.used == null ? '?' : m.used) + '</b>/' + (m.total == null ? '?' : m.total) + '</span>'
      + '<span class="chip">术语 <b>' + r.rows.length + '</b> 条</span>'
      + '<span class="chip">padj&lt;0.05 <b>' + sig + '</b></span>'
      + (S.params.aspect === 'all'
        ? '<span class="chip">图上 BP ' + top.BP + ' / CC ' + top.CC + ' / MF ' + top.MF + '</span>' : '')
      + (S.source ? '<span class="chip">' + TK.esc(S.source) + '</span>' : ''));

    /* all 时说明谁在霸榜：占 7 条以上就直说，别让读者以为这是三个本体的共识 */
    let note = '';
    if (S.params.aspect === 'all') {
      const tot = top.BP + top.CC + top.MF;
      const most = ['BP', 'CC', 'MF'].sort((a, b) => top[b] - top[a])[0];
      if (tot && top[most] >= Math.ceil(tot * 0.7)) {
        note = '；图上 ' + tot + ' 条里有 ' + top[most] + ' 条属于 ' + most + '，'
          + '基本是单一体本在占榜——按本体分开跑更看得清';
      }
    }
    ui.setStatus('按 pvalue 取前 ' + S.params.topN + ' 条（排序方式：'
      + ({ default: '默认', color: '颜色', value: '数值', size: '大小' }[S.style.sortBy] || '默认') + '）'
      + '；术语大小 ' + (r.params ? r.params.minSize + '–' + r.params.maxSize : '10–500')
      + '；本体 ' + String(r.aspect || 'all').toLowerCase() + note);

    const tbl = view.querySelector('#goe-table');
    if (tbl) {
      /* 面板只有 230px 左右宽，五列会把 p.adjust 表头挤掉——GeneRatio 并入 Count 的悬停提示 */
      tbl.innerHTML = '<div style="overflow-x:auto"><table style="min-width:100%">'
        + '<thead><tr><th>GO 术语</th><th>本体</th><th>Count</th>'
        + '<th>p.adjust</th></tr></thead><tbody>'
        + r.rows.slice(0, 25).map((x) => '<tr>'
          + '<td style="white-space:normal;max-width:140px">' + TK.esc(x.name) + '</td>'
          + '<td>' + TK.esc(x.aspect || '') + '</td>'
          + '<td title="GeneRatio ' + TK.esc(x.geneRatio) + ' · 术语大小 ' + x.size + '">' + x.hits + '</td>'
          + '<td title="p=' + x.p.toExponential(2) + ' · q=' + (x.qvalue == null ? '-' : x.qvalue.toExponential(2))
          + '">' + fmt(x.padj) + '</td></tr>').join('')
        + '</tbody></table></div>';
    }
  }
  function fmt(p) {
    if (p == null) return '-';
    return p < 1e-4 ? Number(p).toExponential(1) : Number(p).toFixed(4);
  }

  function aspectNote() {
    const el = view.querySelector('#goe-aspect');
    if (!el) return;
    if (S.params.aspect === 'all') {
      el.innerHTML = '已选 <b>all</b>：BP / CC / MF 三个本体混在一起排 p 值。'
        + '条目数最多的本体容易占榜（本库 BP 8364 / CC 1680 / MF 3269），'
        + '图上会标出各占几条。';
    } else {
      const cn = { BP: '生物学过程', CC: '细胞组分', MF: '分子功能' }[S.params.aspect] || '';
      el.innerHTML = '已选 <b>' + TK.esc(S.params.aspect) + '（' + cn + '）</b>：只在该本体内做检验，'
        + '背景基因也只用该本体注释过的基因，p 值不与 all 直接可比。';
    }
  }

  /* ---------------- 跑富集 ---------------- */
  async function run() {
    if (!S.table) { Tools.toast('先载入数据或点「示例数据」', true); return; }
    ui.setStatus('计算中…');
    try {
      const res = await fetch('/api/goenrich/enrich', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          table: S.table,
          species: S.params.species,
          aspect: S.params.aspect,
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
      ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">富集失败：' + TK.esc(err.message) + '</div>');
      Tools.toast('富集失败：' + err.message, true);
    }
  }

  function fillClusters() {
    const sel = view.querySelector('#goe-clu');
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
    const nameEl = view.querySelector('#goe-name');
    if (nameEl) nameEl.value = label;
    const el = view.querySelector('#goe-file');
    if (el) {
      el.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + Math.max(0, rows.length - 1) + ' 行 × '
        + (rows[0] ? rows[0].length : 0) + ' 列';
    }
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/api/goenrich/demo')).json();
      const head = ['cluster', 'gene', 'avg_log2FC', 'p_val', 'p_val_adj'];
      const rows = [head].concat((d.rows || []).map((r) => [r.cluster, r.gene, r.log2FC, r.p, r.padj]));
      setTable(rows, '示例数据（8 个簇，取自 GO 真实术语）');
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
        const res = await fetch('/api/goenrich/rds', { method: 'POST', body: fd });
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
  view.querySelector('#goe-figs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-fig]');
    if (!b) return;
    S.fig = b.dataset.fig;
    view.querySelectorAll('#goe-figs .tk-figbtn').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.querySelector('#goe-pick').addEventListener('click', () => {
    view.querySelector('#goe-drop').click();
  });
  view.querySelector('#goe-run').addEventListener('click', run);
  view.querySelector('#goe-demo').addEventListener('click', loadDemo);
  view.querySelector('#goe-clu').addEventListener('change', (e) => { S.params.cluster = e.target.value; run(); });
  view.querySelector('#goe-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(GOE.tableCsv(S.res), 'go_enrich_' + Tools.stamp() + '.csv');
  });
  Tools.dropzone(view.querySelector('#goe-drop'), '.rds,.rda,.rdata,.csv,.tsv,.txt,.xlsx', ingest);

  const PALETTES = [
    ['#2f6fd0', '#8b2fc9', '#c62828'],
    ['#1f9e8f', '#c9a227', '#b02a5b'],
    ['#3b5bdb', '#7048e8', '#e8590c'],
    ['#0b7285', '#5f3dc4', '#d6336c'],
    ['#495057', '#868e96', '#c92a2a'],
    ['#1971c2', '#2f9e44', '#f08c00'],
  ];
  function setColors(p) {
    S.style.colorLow = p[0]; S.style.colorMid = p[1]; S.style.colorHigh = p[2];
    ['colorLow', 'colorMid', 'colorHigh'].forEach((key, i) => {
      const el = view.querySelector('#f_style_' + key);
      if (el) el.value = p[i];
    });
  }
  view.querySelector('#goe-rand').addEventListener('click', () => {
    let k = Math.floor(Math.random() * PALETTES.length);
    const cur = PALETTES.findIndex((p) => p[0] === S.style.colorLow);
    if (k === cur) k = (k + 1) % PALETTES.length;
    setColors(PALETTES[k]);
    paint();
  });
  view.querySelector('#goe-reset').addEventListener('click', () => {
    setColors([GOE.DEFAULTS.colorLow, GOE.DEFAULTS.colorMid, GOE.DEFAULTS.colorHigh]);
    paint();
  });

  /* 三个「名称」跟着度量自动换：用户手动改过之后就不再跟随 */
  const AUTO_BY_PATH = {
    'params.xMetric': ['x', 'xAxisTitle', GOE.X_NAME],
    'params.colorBy': ['color', 'colorLegendName', GOE.METRIC_NAME],
    'params.sizeBy': ['size', 'sizeLegendName', { count: 'Count', geneRatio: 'GeneRatio' }],
  };
  const AUTO_BY_FIELD = {
    'style.xAxisTitle': 'x', 'style.colorLegendName': 'color', 'style.sizeLegendName': 'size',
  };
  S.auto = { x: true, color: true, size: true };

  ui.bind(S, (path, v) => {
    /* 手动改过某个图例名/轴标题，就把对应开关关掉，之后换度量不再覆盖它 */
    if (AUTO_BY_FIELD[path]) { S.auto[AUTO_BY_FIELD[path]] = false; paint(); return; }
    if (path === 'params.aspect') { aspectNote(); run(); return; }
    if (['params.species', 'params.lfc', 'params.padjCut', 'params.topPerCluster'].indexOf(path) >= 0) { run(); return; }
    const cfg = AUTO_BY_PATH[path];
    if (cfg && S.auto[cfg[0]]) {
      const v2 = cfg[2][v] || '';
      S.style[cfg[1]] = v2;
      const el = view.querySelector('#f_style_' + cfg[1]);
      if (el) el.value = v2;
    }
    paint();
  });

  ui.onExport(() => 'go_enrich_' + S.fig + '_' + Tools.stamp());

  (async function init() {
    aspectNote();
    try {
      S.info = await (await fetch('/api/goenrich/info')).json();
      const built = (S.info.built || []).map((x) => x.id);
      const sel = view.querySelector('#f_params_species');
      if (sel) {
        sel.innerHTML = SP.map((s) => '<option value="' + s[0] + '"'
          + (s[0] === S.params.species ? ' selected' : '') + '>' + TK.esc(s[1])
          + (built.indexOf(s[0]) >= 0 ? '' : '（未构建）') + '</option>').join('');
      }
      if (!S.info.ready) {
        ui.setPlot('<div class="tk-note" style="margin:24px">GO 注释库未就绪：先运行 '
          + '<code>python scripts/build_go_gene_background.py</code></div>');
        return;
      }
      await loadDemo();
    } catch (err) {
      console.warn(err);
      ui.setStatus('后端未连接，取不到 /api/goenrich/info');
    }
  })();
};
