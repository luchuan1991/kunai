/* 决策树（数据作图卡片）
 *
 * 一次算完（生长 + 剪枝 + 交叉验证 + 测试集评估），五个视图共用：
 *   决策树结构图 / 重要性质序图 / cp 值 / 模型评估结果 / 混淆矩阵
 * 改配色、字号只重画不重算；改参数点「下一步」才重算。
 */
Pages.tool_dtree = function (view, it) {
  const PAL = ['#4C9F70', '#5B8FF9', '#B07AC8', '#E49444', '#D65FA0', '#3BA272',
    '#C0392B', '#7E6BC4', '#4FB3D9', '#9A7B4F'];
  const PALETTES = {
    green: { t: '默认（绿蓝紫）', c: PAL },
    warm: { t: '暖色（橙红棕）', c: ['#E49444', '#C0392B', '#9A7B4F', '#D65FA0', '#B5A642', '#8C5A3C', '#E05C5C', '#B08A5A', '#D98C2B', '#A0522D'] },
    cool: { t: '冷色（蓝青紫）', c: ['#4C72B0', '#55A868', '#8172B3', '#4FB3D9', '#3B6EA5', '#5AA9A3', '#7C8FC4', '#9B7FBF', '#2F7F8F', '#6B7BA6'] },
    npg: { t: 'NPG（Nature 风格）', c: ['#4DBBD5', '#E64B35', '#00A087', '#3C5488', '#F39B7F', '#8491B4', '#91D1C2', '#DC0000', '#7E6148', '#B09C85'] },
  };

  const PRESET = {
    width: 760, height: 460,
    title: '', subtitle: '',
    font: 'Arial', nodeSize: 8.6, edgeSize: 9, axisSize: 10, valueSize: 10, rowH: 30,
    titleSize: 15, titleColor: '#1c2230', titleBold: true,
    showLegend: true, showNote: true, showEdgeLabel: true, showKind: true,
    edgeColor: '#9aa4b2', edgeWidth: 1.1, edgeTextColor: '#4b5563',
    palette: 'green', colors: PAL.slice(), barColor: '', bg: '#ffffff',
  };

  const S = {
    rows: null, data: null, res: null, name: '',
    view: 'tree',
    params: { trainFrac: 0.5, folds: 10, minSplit: 2, minLeaf: 1, maxDepth: 30, cp: 0.001, seed: 20261124 },
    style: JSON.parse(JSON.stringify(PRESET)),
    running: false, statusText: '',
  };

  const ui = TK.shell(view, {
    title: it.name || '决策树',
    sub: 'CART 分类树：生长 → 按 cp 剪枝 → 交叉验证选 cp → 测试集评估，全程在浏览器里算',
  });

  /* ---------------- 视图切换 ---------------- */
  const stage = view.querySelector('.tk-stage');
  const VIEWS = [
    ['tree', '决策树结构图'], ['imp', '重要性质序图'], ['cp', 'cp 值'],
    ['metric', '模型评估结果'], ['cm', '混淆矩阵'],
  ];
  if (stage) {
    const bar = document.createElement('div');
    bar.className = 'tk-row';
    bar.style.cssText = 'gap:6px;padding:0 0 8px;flex:0 0 auto;align-items:center;flex-wrap:wrap';
    bar.innerHTML = VIEWS.map(([k, t], i) => '<button class="btn sm' + (i ? '' : ' primary')
      + '" data-dv="' + k + '">' + t + '</button>').join('')
      + '<span class="tk-hint" id="dt-note" style="margin:0 0 0 auto"></span>';
    stage.insertBefore(bar, stage.querySelector('#tk-plot'));
  }

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.trainFrac', label: '训练集比例', type: 'number', num: true, min: 0.1, max: 0.9, step: 0.05,
      tip: '按类别分层切分。0.5 表示一半训练、一半测试；训练集太小树不稳，太大则测试集估不准。',
    }, S.params.trainFrac)
    + TK.field({
      key: 'params.folds', label: '交叉验证折数', type: 'number', num: true, min: 2, max: 20, step: 1,
      tip: '用于给 cp 找最优值的 K 折折数。折数超过样本数没有意义，程序会自动收到样本数。'
        + '原卡片默认 100，但在 150 例上 100 折意味着每折只有 1–2 例，误差估计会很抖，建议 10。',
    }, S.params.folds)
    + TK.field({
      key: 'params.minSplit', label: '节点分裂最小样本数', type: 'number', num: true, min: 2, max: 200, step: 1,
      tip: '节点样本数少于这个值就不再尝试分裂。',
    }, S.params.minSplit)
    + TK.field({
      key: 'params.minLeaf', label: '叶节点最小样本数', type: 'number', num: true, min: 1, max: 100, step: 1,
      tip: '切出来的每个孩子至少要有这么多样本，否则这次分裂作废。调大可以抑制过拟合。',
    }, S.params.minLeaf)
    + TK.field({
      key: 'params.maxDepth', label: '树的深度', type: 'number', num: true, min: 1, max: 30, step: 1,
      tip: '最多往下分几层。30 相当于不限；样本少时建议 3–5。',
    }, S.params.maxDepth)
    + TK.field({
      key: 'params.cp', label: '参数复杂度 cp', type: 'number', num: true, min: 0, max: 1, step: 0.0005,
      tip: '代价复杂度剪枝的阈值：一个子树的（风险下降 / 增加的叶数）小于 cp 就被剪掉。'
        + 'cp 越大树越简单。「cp 值」页给出交叉验证的最优值，可一键采用。',
    }, S.params.cp)
    + TK.field({
      key: 'params.seed', label: '随机种子', type: 'number', num: true, min: 1, step: 1,
      tip: '训练/测试切分与交叉验证分折都用它，同一种子结果可复现。',
    }, S.params.seed)
    + '<div class="tk-row" style="margin-top:10px"><button class="btn sm primary dt-run" id="dt-next">下一步</button></div>'
    + '<div class="tk-hint" id="dt-param-hint" style="margin-top:6px"></div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="dt-name">文件名</label>'
    + '<input id="dt-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 10px">'
    + '<button class="btn sm primary" id="dt-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="dt-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-drop" id="dt-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列分组，其余列指标；分类变量请用文字</span></div>'
    + '<textarea class="tk-input tk-area" id="dt-text" spellcheck="false" style="height:86px;margin-top:8px" '
    + 'placeholder="或直接粘贴：Tab / 逗号分隔，第一行是列名"></textarea>'
    + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="dt-parse">解析粘贴内容</button></div>'
    + '<div id="dt-grid" style="margin-top:8px"></div>'
    + '<div class="tk-hint" id="dt-msg">首列是分组（分类标签），其余列是自变量。整列是文字的当分类变量，'
    + '数字列当连续变量。</div>'
    + '<div class="tk-row" style="margin-top:10px;flex-wrap:wrap">'
    + '<button class="btn sm primary dt-run">开始建树</button>'
    + '<button class="btn sm" id="dt-csv1">导出重要性</button>'
    + '<button class="btn sm" id="dt-csv2">导出 cp 表</button>'
    + '<button class="btn sm" id="dt-csv3">导出指标</button></div>'
    + '<div class="tk-hint" id="dt-dirty" style="margin-top:6px"></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN = [0];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('图形设置',
      TK.field({
        key: 'style.nodeSize', label: '节点内字号', type: 'range', min: 6, max: 13, step: 0.2,
        tip: '方框里三行字（类别 / 概率 / 占比）的字号，方框大小会跟着变。',
      }, S.style.nodeSize)
      + TK.field({ key: 'style.edgeSize', label: '分支条件字号', type: 'range', min: 6, max: 13, step: 0.2 }, S.style.edgeSize)
      + TK.field({ key: 'style.showEdgeLabel', label: '显示分支条件', type: 'switch' }, S.style.showEdgeLabel)
      + TK.field({ key: 'style.showLegend', label: '显示类别图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.showNote', label: '显示脚注', type: 'switch' }, S.style.showNote)
      + '<div class="tk-hint">分支条件写在该分支上方，左=满足条件、右=不满足；'
      + '同一条件只写在左分支，避免一行字重复两遍。</div>')
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空 = 默认标题' }, S.style.title)
      + TK.field({ key: 'style.subtitle', label: '副标题', type: 'text', ph: '留空不画' }, S.style.subtitle)
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 22, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '</div>'
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '决策树配色', type: 'select',
        options: Object.keys(PALETTES).map((k) => ({ v: k, t: PALETTES[k].t })),
        tip: '节点按预测类别上色。配色数量会自动跟类别数对齐，改单个颜色请在下面点色块。',
      }, S.style.palette)
      + '<div class="tk-hint" style="margin:2px 0 4px">类别颜色（按类别数自动生成，原卡片要求颜色数与分组数一致）</div>'
      + '<div id="dt-colors" class="tk-grid2" style="margin-bottom:8px"></div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.edgeColor', label: '连线颜色', type: 'color' }, S.style.edgeColor)
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg)
      + '</div>'
      + TK.field({ key: 'style.barColor', label: '重要性柱子颜色（留空=按类别轮换）', type: 'color' }, S.style.barColor)
      + '<div class="tk-row"><button class="btn sm" id="dt-random">随机变色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="dt-preset">参数复原</button>'
    + '<button class="btn sm primary" id="dt-save">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>决策树在做什么</b>：不断找「某个指标小于某个值」这类问题，把样本一层层分开，'
      + '直到每组足够纯。根节点是第一个问题，叶子是最终判定，中间节点是中间问题。'
      + '它的好处是能直接读、能变成临床规则；坏处是不加限制会把训练集切到 100% 正确，'
      + '也就是过拟合。</p>'
    + '<p><b>分裂准则</b>：Gini 不纯度 <i>1 − Σp<sub>k</sub>²</i>。每个候选切点算「切完之后'
      + '两组的加权不纯度比原来低多少」，取下降最多的那个。连续变量按阈值切（候选为相邻取值的中点），'
      + '分类变量按水平分组切。</p>'
    + '<p><b>剪枝与 cp</b>：代价复杂度剪枝。对每棵子树算 <i>α = (R(t) − R(T<sub>t</sub>)) / (叶数 − 1)</i>，'
      + 'α 最小的子树就是「用最多叶子换来最少纯度提升」的那棵，如果它的 α 小于 cp 就剪掉，'
      + '反复直到所有子树的 α 都 ≥ cp。所以 <b>cp 越大树越小</b>。</p>'
    + '<p><b>cp 怎么定</b>：K 折交叉验证，每个折训练一棵树、剪到各个 cp、在留出折上算错判率，'
      + '取均值（带 ±SE）。「cp 值」页的红点是交叉验证误差，虚线标出误差最小的 cp；'
      + '但要记住最小误差所在的 cp 往往对应一棵偏大的树，文献里常用「1-SE 规则」取更简单的树。</p>'
    + '<p><b>四个格子的含义</b>：TP 把正例判成正例、FP 把负例判成正例、TN 把负例判成负例、'
      + 'FN 把正例判成负例。由此得到敏感度 TP/(TP+FN)（正例抓得全不全）、'
      + '特异度 TN/(TN+FP)（负例排得干净不干净）、精确率 TP/(TP+FP)（报出来的阳性里有多少是真的）、'
      + 'F1 = 2·精确率·召回率/(精确率+召回率)。多分类时按「该类 vs 其余」逐个算，再取宏平均。</p>'
    + '<p><b>必须注意</b>：① 分类自变量要用<b>文字</b>编码（male/female），用 1/2/3 会被当成连续变量、'
      + '按阈值切，切点没有意义；② 训练集准确率 100% 是常态，写论文要报测试集；'
      + '③ 树很吃样本，测试集少于 30 例时准确率波动可达 ±10 个百分点；'
      + '④ 变量重要性来自分裂贡献的累计，相关指标会互相分摊，不能当作因果证据。</p>'
    + '<p><b>与 R 的关系</b>：本实现对应 <code>rpart</code> 的 CART 分类树，生长与 cp 剪枝的判据一致；'
      + '差异在于 rpart 的 cp 用「相对误差」而这里用 Gini 风险，且不做替代分裂（surrogate split），'
      + '所以变量重要性与 rpart 不完全相同（rpart 会把相关性强的变量算进替代分裂）。'
      + '数值可以对照趋势，不能逐位对齐。</p>'
    + '</div>');

  /* ---------------- 数据预览 ---------------- */
  function letter(i) { return String.fromCharCode(65 + (i % 26)); }
  function cell(v, head, num) {
    const t = v == null ? '' : String(v);
    return '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;max-width:110px;'
      + 'overflow:hidden;text-overflow:ellipsis;' + (head ? 'font-weight:600;' : '')
      + (num ? 'text-align:right;font-variant-numeric:tabular-nums;' : '') + '" title="'
      + TK.esc(t) + '">' + TK.esc(t) + '</td>';
  }
  function renderGrid() {
    const host = view.querySelector('#dt-grid');
    if (!host) return;
    const rows = S.rows;
    if (!rows || !rows.length) { host.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。</div>'; return; }
    const head = rows[0];
    const nCol = Math.min(head.length, 6);
    const nRow = Math.min(rows.length - 1, 8);
    let h = '<div style="max-height:180px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (_, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr>'
      + '<tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + head.slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>' + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j > 0)).join('') + '</tr>';
    }
    host.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 '
      + nRow + ' 行 · ' + (rows.length - 1) + ' 行 × ' + head.length + ' 列</div>';
  }

  /* ---------------- 配色输入框（类别数变化时重建） ---------------- */
  function renderColors(K) {
    const host = view.querySelector('#dt-colors');
    if (!host) return;
    const names = (S.data && S.data.classes) || [];
    let h = '';
    for (let k = 0; k < Math.max(2, K); k++) {
      h += TK.field({
        key: 'style.colors.' + k,
        label: (names[k] || ('类别 ' + (k + 1))) + ' 颜色',
        type: 'color',
      }, S.style.colors[k] || PAL[k % PAL.length]);
    }
    host.innerHTML = h;
  }

  /* ---------------- 绘图 ---------------- */
  function paint() {
    if (!S.res) return;
    const st = Object.assign({}, S.style, { colors: S.style.colors.slice() });
    let svg = '';
    if (S.view === 'imp') svg = DTREEF.importanceFig(S.res, st);
    else if (S.view === 'cp') svg = DTREEF.cpFig(S.res, st);
    else if (S.view === 'metric') svg = DTREEF.metricsFig(S.res, st);
    else if (S.view === 'cm') svg = DTREEF.confusionFig(S.res, st);
    else svg = DTREEF.treeFig(S.res, st);
    ui.setPlot(svg);

    const note = view.querySelector('#dt-note');
    if (note) {
      note.textContent = {
        tree: '方框内：类别 / 概率 / 占比，分支上写切分条件',
        imp: '按加权 Gini 下降累计，最大者记为 100',
        cp: '红点 = 交叉验证误差，虚线 = 建议 cp',
        metric: '测试集上的敏感度/特异度/精确率/F1',
        cm: '行 = 实际，列 = 预测',
      }[S.view] || '';
    }

    const r = S.res;
    ui.setChips('<span class="chip">样本 <b>' + r.data.n + '</b></span>'
      + '<span class="chip">指标 <b>' + r.data.p + '</b></span>'
      + '<span class="chip">类别 <b>' + r.data.K + '</b></span>'
      + '<span class="chip ok">叶 <b>' + r.nLeaves + '</b></span>'
      + '<span class="chip">cp <b>' + DTREEF.fmt(r.usedCp, 4) + '</b></span>'
      + '<span class="chip' + (r.metrics.acc >= 0.8 ? ' ok' : ' warn') + '">测试准确率 <b>'
      + (r.metrics.acc * 100).toFixed(1) + '%</b></span>');
    const el = document.getElementById('tk-status');
    if (el) el.textContent = S.statusText;

  }

  function setView(v) {
    S.view = v;
    view.querySelectorAll('[data-dv]').forEach((b) => b.classList.toggle('primary', b.dataset.dv === v));
    paint();
  }

  /* ---------------- 运行 ---------------- */
  async function run() {
    if (S.running) return;
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    S.running = true;
    const btns = view.querySelectorAll('.dt-run');
    btns.forEach((b) => {
      if (!b.dataset.label) b.dataset.label = b.textContent;
      b.disabled = true;
      b.textContent = '计算中…';
    });
    const t0 = performance.now();
    try {
      const data = DTREE.parse(S.rows);
      S.data = data;
      if (S.style.colors.length < data.K) {
        S.style.colors = S.style.colors.concat(PAL.slice(0, data.K - S.style.colors.length));
      }
      const res = DTREE.fit(data, {
        trainFrac: +S.params.trainFrac || 0.5,
        folds: +S.params.folds || 10,
        minSplit: +S.params.minSplit || 2,
        minLeaf: +S.params.minLeaf || 1,
        maxDepth: +S.params.maxDepth || 30,
        cp: Math.max(0, +S.params.cp || 0),
        seed: +S.params.seed || 20261124,
      });
      S.res = res;
      renderColors(data.K);
      syncDom();
      const secs = ((performance.now() - t0) / 1000).toFixed(2);

      const notes = [];
      if (data.dropped) notes.push(data.dropped + ' 行含缺失已剔除');
      if (data.skipped.length) notes.push('无有效值的列已跳过：' + data.skipped.join('、'));
      if (res.stumped) notes.push('cp=' + DTREEF.fmt(res.usedCp, 4)
        + ' 大于根节点的 α，整棵树会被剪成单节点，这里保留根节点的一次分裂');
      if (+S.params.folds > 20) notes.push('交叉验证折数按上限 20 执行');
      S.statusText = data.n + ' 例 × ' + data.p + ' 个指标（' + data.K + ' 类）；训练 '
        + res.train.n + ' / 测试 ' + res.metrics.n + '；叶 ' + res.nLeaves + ' 个、分裂 ' + res.nSplits
        + ' 次、深度 ' + res.maxDepth + '；cp=' + DTREEF.fmt(res.usedCp, 5)
        + '；测试准确率 ' + (res.metrics.acc * 100).toFixed(1) + '%（kappa '
        + res.metrics.kappa.toFixed(3) + '），训练准确率 ' + (res.metricsTrain.acc * 100).toFixed(1) + '%'
        + (notes.length ? '；' + notes.join('；') : '')
        + '；用时 ' + secs + 's';

      const dirty = view.querySelector('#dt-dirty');
      if (dirty) dirty.textContent = '当前结果已生效。改配色/字号只重画。';
      const hint = view.querySelector('#dt-param-hint');
      if (hint) {
        hint.innerHTML = '交叉验证建议 cp = <b>' + DTREEF.fmt(res.recCp, 4)
          + '</b>（xerror ' + (res.cvBest ? res.cvBest.xerror.toFixed(3) : '—')
          + '），当前 cp = <b>' + DTREEF.fmt(res.usedCp, 4) + '</b>'
          + '<div style="margin-top:6px"><button class="btn sm" id="dt-take2">采用建议值</button></div>';
        const b = view.querySelector('#dt-take2');
        if (b) {
          b.addEventListener('click', () => {
            S.params.cp = +res.recCp.toPrecision(3);
            const inp = view.querySelector('[data-bind="params.cp"]');
            if (inp) inp.value = S.params.cp;
            run();
          });
        }
      }
      paint();
      Tools.toast('建树完成：' + res.nLeaves + ' 个叶，测试准确率 ' + (res.metrics.acc * 100).toFixed(1) + '%');
    } catch (e) {
      console.error(e);
      S.res = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">建树失败：' + TK.esc(e.message) + '</div>');
      Tools.toast(e.message, true);
    } finally {
      S.running = false;
      btns.forEach((b) => { b.disabled = false; b.textContent = b.dataset.label || '开始建树'; });
    }
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 10) throw new Error('至少要有表头 + 9 行样本');
    S.rows = rows;
    S.name = label;
    const el = view.querySelector('#dt-name');
    if (el) el.value = label;
    const head = rows[0].map((v) => String(v == null ? '' : v).trim());
    const msg = view.querySelector('#dt-msg');
    if (msg) {
      msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × ' + head.length
        + ' 列；分组列 <b>' + TK.esc(head[0] || '—') + '</b>，候选指标 ' + Math.max(0, head.length - 1) + ' 个。';
    }
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/dtree/demo_data.json', { cache: 'no-store' })).json();
      setTable(d.rows, '示例 · iris 150 例（3 类）');
      await run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      setTable(rows, file.name);
      await run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelectorAll('[data-dv]').forEach((b) => b.addEventListener('click', () => setView(b.dataset.dv)));
  view.querySelectorAll('.dt-run').forEach((b) => b.addEventListener('click', run));
  view.querySelector('#dt-next').addEventListener('click', () => {
    if (!S.rows) {
      const tab = [...view.querySelectorAll('.tk-tab')].find((x) => x.textContent.trim() === '上传数据');
      if (tab) tab.click();
      Tools.toast('先在「上传数据」里载入表格', true);
      return;
    }
    run();
  });
  view.querySelector('#dt-pick').addEventListener('click', () => view.querySelector('#dt-drop').click());
  view.querySelector('#dt-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#dt-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelector('#dt-parse').addEventListener('click', async () => {
    const txt = view.querySelector('#dt-text').value.trim();
    if (!txt) { Tools.toast('先把表粘进来', true); return; }
    try {
      setTable(Tools.parseCsv(txt), '粘贴数据');
      await run();
    } catch (e) { Tools.toast(e.message, true); }
  });

  view.querySelector('#dt-csv1').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先建树，再导出', true); return; }
    Tools.download(DTREE.csvImportance(S.res), 'DecisionTree_importance_' + Tools.stamp() + '.csv', 'text/csv');
  });
  view.querySelector('#dt-csv2').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先建树，再导出', true); return; }
    Tools.download(DTREE.csvCp(S.res), 'DecisionTree_cp_' + Tools.stamp() + '.csv', 'text/csv');
  });
  view.querySelector('#dt-csv3').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先建树，再导出', true); return; }
    Tools.download(DTREE.csvMetrics(S.res), 'DecisionTree_metrics_' + Tools.stamp() + '.csv', 'text/csv');
  });

  view.querySelector('#dt-random').addEventListener('click', () => {
    const base = Math.random() * 360;
    const cols = [];
    for (let i = 0; i < 10; i++) {
      const h = (base + i * 137.5) % 360;
      const l = i % 2 ? 60 : 46;
      const s = i % 3 ? 52 : 42;
      cols.push(hsl2hex(h, s, l));
    }
    S.style.colors = cols;
    S.style.palette = 'green';
    syncDom();
    paint();
  });

  function hsl2hex(h, s, l) {
    const a = (s / 100) * Math.min(l / 100, 1 - l / 100);
    const f = (n) => {
      const k = (n + h / 30) % 12;
      const c = l / 100 - a * Math.max(-1, Math.min(k - 3, 9 - k, 1));
      return Math.round(255 * c).toString(16).padStart(2, '0');
    };
    return '#' + f(0) + f(8) + f(4);
  }

  view.querySelector('#dt-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    if (S.data) renderColors(S.data.K);
    syncDom();
    paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#dt-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.dtree', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    view.querySelectorAll('[data-for]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.for);
      el.textContent = v == null ? '' : v;
    });
  }

  ui.bind(S, (path) => {
    if (path === 'style.palette') {
      const p = PALETTES[S.style.palette];
      if (p) S.style.colors = p.c.slice();
      syncDom();
    }
    if (/^params\./.test(path)) {
      const hint = view.querySelector('#dt-param-hint');
      if (hint && S.res) hint.textContent = '参数已改，点「下一步」或「开始建树」重新计算。';
      return;
    }
    paint();
  });

  ui.onExport(() => 'DecisionTree_' + S.view + '_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.dtree') || 'null');
      if (saved && saved.style) {
        S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
