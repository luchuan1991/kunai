/* β 多样性注释树图页面（微生物生信 → 多样性分析）
 *
 * 四张表：tree（丰度）/ 热图 / symbol（标签）/ 柱状图
 * 画布：环形聚类树 + 样本名 + 热图环 + 标签环 + 堆叠柱环 + 图例
 */
Pages.tool_annotree = function (view, it) {
  const S = {
    tree: null, heat: null, labels: null, bars: null, res: null, tab: 'tree', demo: null,
    params: { metric: 'bray', linkage: 'average' },
    style: {
      width: 780, height: 720, title: '', titleSize: 14, titleColor: '#1c2230', titleBold: true,
      font: 'Arial', treeW: 0.6, treeScale: 'linear', treeColor: '#1a1a1a',
      heatLow: '#2f8f8a', heatMid: '#f6f1e2', heatHigh: '#df7a2f',
      nameSize: 5.4, showNames: true, nameBand: 20, ringLabels: false,
      showAxis: true, axisSize: 6.2, tipDot: true,
      showLegend: true, legendW: 170, legendSize: 7.2, catShift: 0,
    },
  };
  const ui = TK.shell(view, {
    title: it.name || 'β多样性注释树图',
    sub: '环形聚类树 + 热图环 + 标签环 + 柱环，一张图看样本分组与物种组成',
  });

  const TABS = [
    { id: 'tree', label: 'tree文件', cn: '丰度表（决定拓扑）' },
    { id: 'heat', label: '热图文件', cn: '连续值，逐列成环' },
    { id: 'symbol', label: 'symbol文件', cn: '分类标签，逐列成环' },
    { id: 'bar', label: '柱状图文件', cn: '分类单元计数，堆叠成柱环' },
  ];

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.metric', label: '距离计算方法', type: 'select',
      tip: '决定「两个样本有多不一样」，只影响树的拓扑。bray 最常用；'
        + 'jaccard 只看有无；euclidean / manhattan 吃原始丰度，会被测序深度带偏。',
      options: BT.METRICS.map((m) => ({ v: m.id, t: m.id })),
    }, S.params.metric)
    + TK.field({
      key: 'params.linkage', label: '层次聚类方法', type: 'select',
      tip: '决定「两类之间怎么量距离」。average 最稳、是默认；single 容易链式拉长；'
        + 'ward 系列配非欧氏距离时只是几何合并规则。',
      options: BT.LINKAGES.map((m) => ({ v: m.id, t: m.id })),
    }, S.params.linkage)
    + '<div class="tk-note" id="at-note"></div>'
    + '<div class="tk-row" style="justify-content:flex-end;margin-top:10px">'
    + '<button class="btn sm primary" id="at-next">下一步</button></div>'
    + '<div class="tk-hint">换距离或聚类方法会自动重算；环上的样本顺序永远跟着树的叶序走。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="at-name" style="white-space:nowrap">文件名</label>'
    + '<div class="tk-row" style="gap:6px;flex-wrap:nowrap">'
    + '<input id="at-name" class="tk-input" readonly placeholder="请输入内容" style="flex:1;min-width:0">'
    + '<button class="btn sm primary" id="at-pick" style="white-space:nowrap">选择文件</button>'
    + '<button class="btn sm" id="at-demo" style="white-space:nowrap">示例数据</button>'
    + '</div></div>'
    + '<div class="tk-row" style="gap:4px;margin:0 0 6px;flex-wrap:wrap">'
    + TABS.map((t) => '<button class="btn sm" data-tab="' + t.id + '" style="padding:2px 6px;font-size:11px">'
      + t.label + '</button>').join('')
    + '<button class="btn sm" id="at-clr" style="padding:2px 6px;font-size:11px;margin-left:auto">清空</button></div>'
    + '<div class="tk-drop" id="at-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">按当前选中的数据页签归位；首列都是样本名</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="at-dims" style="margin:0"></span></div>'
    + '<div id="at-grid"></div>'
    + '<div class="tk-hint" id="at-msg">树表必填；热图 / symbol / 柱状图可以不给，那张环就不画。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="at-run">上传</button>'
    + '<button class="btn sm" id="at-csv">导出样本表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN_SEC = [0, 1];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN_SEC.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({
        key: 'style.treeW', label: '分支线宽', type: 'range', min: 0.3, max: 2, step: 0.1,
        tip: '树的线宽。56 个样本时 0.6–0.8 最稳；再粗，叶端的短枝会连成一片黑。',
      }, S.style.treeW)
      + TK.field({
        key: 'style.treeScale', label: '分支高度变换', type: 'select',
        tip: '线性 = 半径与聚类距离成正比（忠实，但浅层分支常挤在叶端）。'
          + '平方根 = 把浅层分支拉开，结构更易读，代价是分支长度不再等比例——'
          + '方法段要写清用了哪种。',
        options: [{ v: 'linear', t: '线性（默认）' }, { v: 'sqrt', t: '平方根（更易读）' }],
      }, S.style.treeScale)
      + TK.field({
        key: 'style.tipDot', label: '叶端小点', type: 'switch',
        tip: '在每根枝的末端点一个小圆，读者才知道哪个样本对应哪根枝。',
      }, S.style.tipDot)
      + TK.field({
        key: 'style.ringLabels', label: '环名标注', type: 'switch',
        tip: '在 12 点方向把 Habitat / Captive-wild 这些环名写在环上（平台原图如此）。'
          + '图例块标题已经是同一个名字，默认关掉更干净。',
      }, S.style.ringLabels)
      + TK.field({
        key: 'style.showAxis', label: '柱环刻度轴', type: 'switch',
        tip: '在 12 点方向画一条径向刻度轴，标出柱环的数值范围。关掉更清爽，但要写进图注。',
      }, S.style.showAxis))
    + sec('图形颜色',
      TK.field({
        key: 'style.treeColor', label: '分支颜色', type: 'color',
        tip: '树的颜色。默认近黑，彩色留给环。',
      }, S.style.treeColor)
      + '<div class="tk-sec" style="margin:8px 0 4px"><b>热图三色</b></div>'
      + TK.field({ key: 'style.heatLow', label: '低值', type: 'color' }, S.style.heatLow)
      + TK.field({ key: 'style.heatMid', label: '中值', type: 'color' }, S.style.heatMid)
      + TK.field({ key: 'style.heatHigh', label: '高值', type: 'color' }, S.style.heatHigh)
      + '<div class="tk-row"><button class="btn sm" id="at-rand">换个类目配色</button></div>'
      + '<div class="tk-hint">热图以 0 为中点（数据是 z 分数）；类目配色按出现顺序分配，太相近时可以换一版。</div>')
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        tip: '整张图的字体。',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleSize', label: '标题字号选择', type: 'range', min: 9, max: 24, step: 1 }, S.style.titleSize))
    + sec('标签设置',
      TK.field({
        key: 'style.showNames', label: '显示样本名', type: 'switch',
        tip: '样本名沿半径方向写。56 个样本时字号只能很小，需要清晰版就导出 SVG 放大。',
      }, S.style.showNames)
      + TK.field({
        key: 'style.nameSize', label: '样本名字号', type: 'range', min: 3.5, max: 10, step: 0.2,
        tip: '半径方向的字号。超过相邻样本的弧长就会互相压住。',
      }, S.style.nameSize)
      + TK.field({
        key: 'style.nameBand', label: '样本名占带宽', type: 'range', min: 8, max: 60, step: 2,
        tip: '样本名单独占的那条环带宽度（像素）。太窄名字会压到热图环上。',
      }, S.style.nameBand))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({
        key: 'style.legendW', label: '图例宽度', type: 'range', min: 110, max: 280, step: 8,
        tip: '右侧图例栏宽度。类别名长（Terrestrial (cultivated)）时要留够。',
      }, S.style.legendW)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 5, max: 12, step: 0.2 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 420 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="at-preset">参数复原</button>'
    + '<button class="btn sm primary" id="at-save">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：内圈是样本间的层次聚类树（按 β 多样性距离算，叶在圆周上、根在中心），'
      + '从内往外的四圈依次是：样本名、热图环（连续值，每列一圈）、标签环（分类值，每列一圈）、'
      + '堆叠柱环（每个样本的类群组成，长度 = 总量）。<b>所有环共用树的叶序</b>，所以同一个扇区里的'
      + '所有信息都属于同一个样本。</p>'
    + '<p><b>四张表各管什么</b>：tree 文件（OTU × 样本丰度）决定树的拓扑；'
      + '热图文件每列一圈，颜色按该列数值映射（以 0 为中点，数据是 z 分数时最合适）；'
      + 'symbol 文件每列一圈，取值是分类（Habitat、Captive-wild…）；'
      + '柱状图文件每列一个类群，按样本堆叠。后三张都可以不给，对应的环就不画。</p>'
    + '<p><b>顺序不是随便排的</b>：环上样本的顺序 = 聚类树的叶序。换距离或聚类方法，'
      + '树形和顺序都会变，环的图案也跟着重排——这不是 bug，而是「按相似性排序」的必然结果。'
      + '写方法段时要说清用了哪种距离与连接方式。</p>'
    + '<p><b>分支长度</b>：线性模式下半径与聚类距离成正比（与 circlize / ggtree 的口径一致）。'
      + '如果浅层分支全挤在叶端、结构看不清，可以切到「平方根」——它只改变视觉比例，不改变拓扑，'
      + '但分支长度不再等比例，方法段要写明。</p>'
    + '<p><b>热图的做法</b>：默认线性映射、以 0 为中点（数据是 z 分数）；如果数据不是 z 分数，'
      + '中点会退化成 (min+max)/2，颜色仍可用但含义不同——写图注时要交代色标范围与是否中心化。</p>'
    + '<p><b>柱环</b>：各段长度按样本总量归一，柱高 = 总量 / 全集最大值。'
      + '柱高只能横向比「总量」，段长比「占比」；不同样本的同一类群要看颜色对照图例。</p>'
    + '<p><b>别过度解读</b>：树没有 bootstrap 支持度，分支长度是距离本身，不是置信度。'
      + '要证明分组结构，用「质心PCoA+PERMANOVA分析」那张卡的 PERMANOVA。</p>'
    + '<p><b>方法学出处</b>：Bray &amp; Curtis 1957；Legendre &amp; Legendre《Numerical Ecology》第 3 版；'
      + 'Gu Z. et al. 2014（circlize，环形布局的通行做法）。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = '';
    i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, num) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:170px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (num ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function rowsOf(tab) {
    if (tab === 'tree') return S.tree;
    if (tab === 'heat') return S.heat;
    if (tab === 'symbol') return S.labels;
    return S.bars;
  }

  function renderGrid() {
    const el = view.querySelector('#at-grid');
    const dims = view.querySelector('#at-dims');
    if (!el) return;
    const rows = rowsOf(S.tab);
    view.querySelectorAll('[data-tab]').forEach((b) => {
      b.classList.toggle('primary', b.dataset.tab === S.tab);
    });
    const meta = TABS.find((t) => t.id === S.tab);
    if (dims) {
      dims.textContent = meta.label + '（' + meta.cn + '）：'
        + (rows ? (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length - 1) + ' 列' : '未载入');
    }
    if (!rows) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">这一张还没有数据。</div>';
      return;
    }
    const head = rows[0];
    const nCol = Math.min(head.length, 6);
    const nRow = Math.min(rows.length - 1, 10);
    let h = '<div style="max-height:230px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr>'
      + '<tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + head.slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '上面只预览前 10 行 × 6 列。</div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function note() {
    const el = view.querySelector('#at-note');
    if (!el) return;
    const m = BT.METRICS.find((x) => x.id === S.params.metric) || BT.METRICS[0];
    el.innerHTML = '<b>' + TK.esc(m.id) + '</b>：' + TK.esc(m.note) + '。'
      + '环上的样本顺序 = 树的叶序，换方法顺序会跟着变。';
  }

  function run() {
    if (!S.tree) { Tools.toast('先载入 tree 文件（丰度表），或点「示例数据」', true); return; }
    try {
      const table = BT.parseAbundance(S.tree);
      const input = { table: table };
      if (S.heat) input.heat = AT.parseValueTable(S.heat, '热图文件');
      if (S.labels) input.labels = AT.parseLabelTable(S.labels, 'symbol 文件');
      if (S.bars) input.bars = AT.parseValueTable(S.bars, '柱状图文件');
      S.res = AT.compute(input, {
        metric: S.params.metric, linkage: S.params.linkage, catShift: S.style.catShift || 0,
      });
      note();
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.res) return;
    const r = S.res;
    ui.setPlot(AT.fig(r, Object.assign({}, S.style, {
      heatLow: S.style.heatLow, heatMid: S.style.heatMid, heatHigh: S.style.heatHigh,
    })));
    ui.setChips('<span class="chip ok">样本 <b>' + r.n + '</b></span>'
      + '<span class="chip">OTU <b>' + r.nOtus + '</b></span>'
      + '<span class="chip">' + TK.esc(r.metric) + ' / ' + TK.esc(r.linkage) + '</span>'
      + (r.heat ? '<span class="chip">热图 <b>' + r.heat.cols.length + '</b> 环</span>' : '')
      + (r.labels ? '<span class="chip">标签 <b>' + r.labels.cols.length + '</b> 环</span>' : '')
      + (r.bars ? '<span class="chip">柱 <b>' + r.bars.cols.length + '</b> 类</span>' : ''));
    const parts = [];
    parts.push('叶序按 ' + r.metric + ' + ' + r.linkage + ' 聚类排定，所有环共用这一顺序');
    if (S.style.treeScale === 'sqrt') parts.push('分支高度用平方根变换（长度不再等比例）');
    if (r.zeroBranches) {
      /* 零长度分支是「两个样本一模一样」，画出来必然是一圈贴在一起的黑弧；
       * 平方根也救不了（√0 还是 0），只能提示来源 */
      parts.push('有 ' + r.zeroBranches + ' 个零长度分支（样本间距离为 0），树端会连成黑环——'
        + '先核对是不是同一份样本贴了两遍' + (S.style.treeScale === 'sqrt' ? '' : '，或把分支高度变换改成平方根让其它浅层分支散开'));
    }
    if (r.clamped) parts.push('有 ' + r.clamped + ' 处倒挂已把高度拉平');
    if (!r.heat && !r.labels && !r.bars) parts.push('只有树：热图 / 标签 / 柱状图三张表都没给');
    ui.setStatus(parts.join('；'));
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(tab, rows, label) {
    if (tab === 'tree') S.tree = rows;
    else if (tab === 'heat') S.heat = rows;
    else if (tab === 'symbol') S.labels = rows;
    else S.bars = rows;
    const nameEl = view.querySelector('#at-name');
    if (nameEl) nameEl.value = label;
    const meta = TABS.find((t) => t.id === tab);
    view.querySelector('#at-msg').innerHTML = '已载入 ' + meta.label + ' <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length - 1) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/annotree/demo_data.json')).json();
      const tree = [['OTU_id'].concat(d.samples)].concat(d.otus.map((o, i) => [o].concat(d.mat[i])));
      const heat = [['Sample'].concat(d.heat.cols)]
        .concat(d.samples.map((s, i) => [s].concat(d.heat.rows[i])));
      const lab = [['Sample'].concat(d.labels.cols)]
        .concat(d.samples.map((s, i) => [s].concat(d.labels.rows[i])));
      const bar = [['Sample'].concat(d.bars.cols)]
        .concat(d.samples.map((s, i) => [s].concat(d.bars.rows[i])));
      S.demo = { tree: tree, heat: heat, symbol: lab, bar: bar };
      setTable('tree', tree, '示例 tree（60 OTU × 56 样本）');
      S.heat = heat; S.labels = lab; S.bars = bar;
      S.tab = 'tree';
      renderGrid();
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      setTable(S.tab, rows, file.name);
      if (S.tree) run();
      else Tools.toast('已载入 ' + S.tab + '，还差 tree 文件');
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#at-pick').addEventListener('click', () => view.querySelector('#at-drop').click());
  view.querySelector('#at-demo').addEventListener('click', loadDemo);
  view.querySelector('#at-run').addEventListener('click', run);
  view.querySelectorAll('[data-tab]').forEach((b) => {
    b.addEventListener('click', () => { S.tab = b.dataset.tab; renderGrid(); });
  });
  view.querySelector('#at-clr').addEventListener('click', () => {
    setTable(S.tab, null, '');
    view.querySelector('#at-msg').textContent = '已清空 ' + TABS.find((t) => t.id === S.tab).label;
    renderGrid();
  });
  view.querySelector('#at-next').addEventListener('click', () => {
    const tabs = view.querySelectorAll('.tk-tab');
    if (tabs[1]) tabs[1].click();
  });
  view.querySelector('#at-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(AT.csvOf(S.res), 'annotree_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#at-rand').addEventListener('click', () => {
    S.style.catShift = (S.style.catShift || 0) + 1;
    if (S.tree) run(); else Tools.toast('先载入数据');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#at-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.res) run();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#at-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.annotree.style', JSON.stringify(S.style));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
    });
  }
  Tools.dropzone(view.querySelector('#at-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'params.metric' || path === 'params.linkage') { note(); if (S.tree) run(); return; }
    if (path === 'style.treeScale') { if (S.tree) run(); return; }
    paint();
  });

  ui.onExport(() => 'annotree_' + Tools.stamp());

  (async function init() {
    note();
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.annotree.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
