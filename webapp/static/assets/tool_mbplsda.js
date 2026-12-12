/* PLS-DA 分析页面（微生物生信 → 群落模型）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，
 * 「图形设置」下按原卡片分组：图表设置 / 标题设置 / 坐标轴设置 / 标签设置 / 图形颜色 / 图形大小。
 * 这张卡没有统计参数（原卡片「参数介绍：无」），只保留一个影响结论的「数据预处理」。
 */
Pages.tool_mbplsda = function (view, it) {
  const S = {
    t1: null, t2: null, res: null, grp: null, tab: '1', demo: null,
    params: { prep: 'rel' },
    style: {
      width: 640, height: 560, title: 'Plsda', titleSize: 13, titleColor: '#1c2230', titleBold: false,
      font: 'Arial', axisSize: 8, axisTitleSize: 9, axisColor: '#26303f', axisTitleColor: '#1c2230',
      pointR: 2.4, showLabels: true, labelMode: 'index', labelSize: 8, labelFixed: false, labelColor: '#26303f',
      legend: true, legendSize: 8, legendPos: 'tr', grid: false, frameColor: '#333b47',
      showPct: true, colors: {}, shapes: {},
    },
  };
  const ui = TK.shell(view, {
    title: it.name || 'PLS-DA 分析',
    sub: '有监督判别：按已知分组找最能分开组别的投影方向',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="pl-name">文件名</label>'
    + '<input id="pl-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="pl-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="pl-demo" style="flex:1">示例数据</button></div></div>'
    + '<div class="tk-row" style="gap:6px;margin:0 0 6px">'
    + '<span class="tk-hint" style="margin:0">数据</span>'
    + '<button class="btn sm" id="pl-t1" style="padding:2px 10px">一</button>'
    + '<button class="btn sm" id="pl-t2" style="padding:2px 10px">二</button>'
    + '<button class="btn sm" id="pl-clr" style="padding:2px 10px;margin-left:auto">清空</button></div>'
    + '<div class="tk-drop" id="pl-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">数据一 = OTU 丰度表（首列 OTU、首行样本）；'
    + '数据二 = 两列（样本名 + 分组）</span></div>'
    + TK.field({
      key: 'params.prep', label: '数据预处理', type: 'select',
      tip: '相对丰度：每个样本除以自身总丰度，消掉测序深度差异（推荐）；'
        + '相对丰度 + UV：再让每个 OTU 除以标准差，等价 mixOmics 的 scale=TRUE，'
        + '低丰度稀疏 OTU 会被抬高，样本少时容易过拟合；'
        + 'Hellinger：√相对丰度，压缩优势 OTU 的主导作用。',
      options: MBD.PREPS.map((p) => ({ v: p.id, t: p.label })),
    }, S.params.prep)
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="pl-dims" style="margin:0"></span></div>'
    + '<div id="pl-grid"></div>'
    + '<div class="tk-hint" id="pl-msg">两张表都要：数据一给丰度，数据二给分组。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="pl-run">上传</button>'
    + '<button class="btn sm" id="pl-csv">导出得分表</button>'
    + '<button class="btn sm" id="pl-vip">导出 VIP 表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN_SEC = [0, 2];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN_SEC.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  function groupList() {
    return (S.res && S.res.levels.length) ? S.res.levels : (S.grp ? S.grp.list : []);
  }
  function colorOf(g) {
    const i = Math.max(0, groupList().indexOf(g));
    return S.style.colors[g] || MBD.PALETTE[i % MBD.PALETTE.length];
  }
  function shapeOf(g) {
    const i = Math.max(0, groupList().indexOf(g));
    return S.style.shapes[g] || MBD.SHAPES[i % MBD.SHAPES.length].id;
  }
  function paintGroups() {
    const box = view.querySelector('#pl-groups');
    if (!box) return;
    const list = groupList();
    if (!list.length) {
      box.innerHTML = '<div class="tk-hint">先载入数据，颜色与形状按分组自动分配。</div>';
      return;
    }
    box.innerHTML = list.map((g) => {
      return '<div class="tk-field" style="gap:6px"><label title="' + TK.esc(g) + '" style="flex:1;'
        + 'overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' + TK.esc(g) + '</label>'
        + '<span class="tk-row" style="gap:4px;flex:0 0 auto;flex-wrap:nowrap">'
        + '<input type="color" data-gcol="' + TK.esc(g) + '" value="' + colorOf(g)
        + '" title="组「' + TK.esc(g) + '」的颜色" style="width:34px;height:22px;padding:1px;border:1px solid #dfe5f2;'
        + 'border-radius:4px;background:#fff">'
        + '<select data-gshape="' + TK.esc(g) + '" title="组「' + TK.esc(g) + '」的点形状" '
        + 'style="width:70px;height:22px;font-size:11px;border:1px solid #dfe5f2;border-radius:4px;background:#fff">'
        + MBD.SHAPES.map((s) => '<option value="' + s.id + '"' + (s.id === shapeOf(g) ? ' selected' : '') + '>'
          + TK.esc(s.label) + '</option>').join('')
        + '</select></span></div>';
    }).join('');
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({
        key: 'style.pointR', label: '点大小', type: 'range', min: 1, max: 6, step: 0.2,
        tip: '样本点的半径（像素）。样本多时调小一点，否则点会糊在一起；'
          + '图例里的符号会跟着一起缩放。',
      }, S.style.pointR)
      + TK.field({
        key: 'style.legend', label: '显示图例', type: 'switch',
        tip: '图例画在图内右上角（原卡片的位置）。分组名太长时可以关掉，改在标题里注明。',
      }, S.style.legend)
      + TK.field({
        key: 'style.legendPos', label: '图例位置', type: 'select',
        tip: '图内四角。点主要集中在某一侧时，把图例挪到空的那侧。',
        options: [{ v: 'tr', t: '右上' }, { v: 'tl', t: '左上' }, { v: 'br', t: '右下' }, { v: 'bl', t: '左下' }],
      }, S.style.legendPos)
      + TK.field({
        key: 'style.legendSize', label: '图例字号', type: 'range', min: 5, max: 14, step: 0.5,
        tip: '图例文字与符号的大小；分组多时调小，否则图例框会压住点。',
      }, S.style.legendSize)
      + TK.field({
        key: 'style.grid', label: '网格线', type: 'switch',
        tip: '浅灰网格，只在需要读数时打开；投稿图一般不加。',
      }, S.style.grid))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        tip: '整张图的字体。投英文刊用 Arial / Times；中文分组名会自动回落到宋体或雅黑。',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="pl-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('坐标轴设置',
      TK.field({
        key: 'style.axisSize', label: '刻度字号', type: 'range', min: 6, max: 14, step: 0.5,
        tip: '坐标轴刻度数字的字号。',
      }, S.style.axisSize)
      + TK.field({
        key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 6, max: 16, step: 0.5,
        tip: '「pls1: 24.25%」这类轴标题的字号，比刻度稍大一点最协调。',
      }, S.style.axisTitleSize)
      + TK.field({
        key: 'style.showPct', label: '显示解释率', type: 'switch',
        tip: '打开时轴标题写成「pls1: 24.25%」，关掉只留「pls1」。'
          + '百分比 = 该成分解释的 X 方差占总 X 方差的比值。',
      }, S.style.showPct)
      + TK.field({
        key: 'style.frameColor', label: '边框颜色', type: 'color',
        tip: '图框与刻度线的颜色；原卡片是深灰近黑。',
      }, S.style.frameColor))
    + sec('标签设置',
      TK.field({
        key: 'style.showLabels', label: '显示样本标签', type: 'switch',
        tip: '在每个点旁写编号或样本名。工具会自动在点周围找空位，'
          + '但样本很密时仍会拥挤，可以调小字号或关掉。',
      }, S.style.showLabels)
      + TK.field({
        key: 'style.labelMode', label: '标签内容', type: 'select',
        tip: '编号 = 样本在丰度表里的列序（1 起，与上传表一一对应）；样本名 = 表头原名。',
        options: [{ v: 'index', t: '样本编号' }, { v: 'name', t: '样本名' }],
      }, S.style.labelMode)
      + TK.field({
        key: 'style.labelSize', label: '标签字号', type: 'range', min: 5, max: 14, step: 0.5,
        tip: '标签字号；样本多时 7 左右比较干净。',
      }, S.style.labelSize)
      + TK.field({
        key: 'style.labelFixed', label: '标签用固定色', type: 'switch',
        tip: '关掉时标签颜色跟随分组（与原卡片一致）；打开后统一用下面的颜色，适合打印成黑白稿。',
      }, S.style.labelFixed)
      + TK.field({ key: 'style.labelColor', label: '标签颜色', type: 'color' }, S.style.labelColor))
    + sec('图形颜色', '<div id="pl-groups">' + '' + '</div>'
      + '<div class="tk-row" style="margin-top:8px">'
      + '<button class="btn sm" id="pl-rand">随机变色</button>'
      + '<button class="btn sm" id="pl-reset">复位</button></div>'
      + '<div class="tk-hint">颜色与形状都跟着分组走；形状可用来区分颜色相近的组，'
      + '打印成灰度图时也不会混。图例与点共用同一套。</div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="pl-preset">参数复原</button>'
    + '<button class="btn sm primary" id="pl-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：每个点是一个样本。横轴 pls1、纵轴 pls2 不是原始物种，'
      + '而是<b>已知分组约束下</b>找到的两个投影方向——它们让「组间」差异尽量大、「组内」差异尽量小。'
      + '按分组着色、用不同形状区分，点旁数字是样本编号。</p>'
    + '<p><b>为什么要用有监督方法</b>：PCA 对每个样本一视同仁，组内差异大、组间差异小的数据，'
      + 'PCA 往往糊成一团；当各组样本量差很多时，样本多的那组还会主导排序。'
      + 'PLS-DA 把分组信息放进模型，能把「按组可分」的方向拎出来。代价是——'
      + '<b>方向是被优化出来的，不是发现的</b>。</p>'
    + '<p><b>算法与口径</b>：X 先做相对丰度（closure，可改 UV / Hellinger）；'
      + 'Y 是 0/1 指示矩阵（G 列），中心化不缩放；用 NIPALS 解 PLS2：'
      + 'w ← Xᵀu，t ← Xw，q ← Yᵀt，u ← Yq，迭代至 u 收敛，再去膨胀 X、Y。'
      + '与 sklearn 的 PLSRegression、mixOmics 的 pls 同一套解。</p>'
    + '<p><b>轴上的百分比</b>：该成分解释的 X 方差 ÷ X 总方差。'
      + '它不是分类准确率，也不是「pls1 决定 24% 的组间差异」。'
      + '两个成分合计偏低（比如 &lt;50%）时，二维图只是切片，别把「看起来分开」当结论。</p>'
    + '<p><b>R²Y 与置换检验</b>：R²Y 是把 Y 回归到前两个成分上的拟合优度，'
      + '同一批数据既训练又评估，天然乐观。所以本页同时跑一次置换检验（打乱分组标签、'
      + '保持每组样本数不变，200 次），给出 R²Y 的随机基线 p 值。'
      + 'p 小只能说明「分组与群落组成有关联」，不能说明模型能预测新样本。'
      + '要做预测，请用留一交叉验证的 Q²（本页不做：7 组 56 样本时 Q² 常为负，容易被误读）。</p>'
    + '<p><b>组数多于 2 时</b>：两个成分最多承载 G−1 个判别方向里的一部分。'
      + '7 组的数据用 2 个成分，R²Y 可能只有 0.3 左右，图上只看到主要梯度——这是正常的，'
      + '不代表数据没差异（换成分数、或看 PERMANOVA 会更清楚）。</p>'
    + '<p><b>方法学出处</b>：Wold 1966（PLS）；Barker &amp; Rayens 2003（PLS-DA 的判别用法与过拟合风险）；'
      + 'Rohart 等 2017（mixOmics）；Legendre &amp; Legendre《Numerical Ecology》第 3 版。</p>'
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

  function gridOf(rows, nColMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">这一张还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 8);
    const nRow = Math.min(rows.length - 1, 12);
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
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 12 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#pl-grid');
    const dims = view.querySelector('#pl-dims');
    if (!el) return;
    const isT1 = S.tab === '1';
    const rows = isT1 ? S.t1 : S.t2;
    if (dims) {
      dims.textContent = isT1
        ? (S.t1 ? 'OTU 丰度表 · ' + (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length - 1) + ' 列' : '未载入')
        : (S.t2 ? (S.t2.length - 1) + ' 个样本的分组' : '未载入');
    }
    el.innerHTML = gridOf(rows, isT1 ? 8 : 3);
    view.querySelector('#pl-t1').classList.toggle('primary', isT1);
    view.querySelector('#pl-t2').classList.toggle('primary', !isT1);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据一（OTU 丰度表），或点「示例数据」', true); return; }
    if (!S.t2) { Tools.toast('还要载入数据二（两列：样本名 + 分组）', true); return; }
    try {
      const grp = MBD.parseGroups(S.t2);
      if (!grp.list.length) throw new Error('分组表里没读到「样本 + 组名」：第一列样本名、第二列组名');
      const table = MBD.parseAbundance(S.t1);
      if (table.dropped && table.dropped.length) {
        /* 非数值列（分类注释）不当丰度 */
        Tools.toast('已跳过 ' + table.dropped.length + ' 个非数值列：' + table.dropped.slice(0, 3).join('、'));
      }
      S.grp = grp;
      S.res = MBD.compute(table, grp, { prep: S.params.prep, comps: 2 });
      paintGroups();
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
    try {
      ui.setPlot(MBD.fig(r, Object.assign({}, S.style, { colors: S.style.colors, shapes: S.style.shapes })));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    ui.setChips('<span class="chip ok">样本 <b>' + r.n + '</b></span>'
      + '<span class="chip">分组 <b>' + r.levels.length + '</b></span>'
      + '<span class="chip">变量 <b>' + r.nVar + '</b></span>'
      + '<span class="chip">pls1 <b>' + (r.explained[0] * 100).toFixed(1) + '%</b></span>'
      + '<span class="chip">pls2 <b>' + (r.explained[1] * 100).toFixed(1) + '%</b></span>'
      + '<span class="chip">R²Y <b>' + r.r2y.toFixed(2) + '</b></span>'
      + (r.perm && !r.perm.skipped
        ? '<span class="chip ' + (r.perm.p < 0.05 ? 'ok' : 'warn') + '">置换 p <b>' + r.perm.p.toFixed(3) + '</b></span>'
        : '<span class="chip warn">未做置换</span>'));
    const parts = [];
    parts.push('PLS-DA（' + r.nVar + ' 个变量 × ' + r.n + ' 样本）：pls1 '
      + (r.explained[0] * 100).toFixed(2) + '% / pls2 ' + (r.explained[1] * 100).toFixed(2) + '%');
    parts.push('R²Y = ' + r.r2y.toFixed(3) + '（前 2 成分，拟合值）');
    if (r.perm && !r.perm.skipped) parts.push('置换检验 p = ' + r.perm.p.toFixed(3) + '（B = ' + r.perm.B + '）');
    else if (r.perm && r.perm.skipped) parts.push(r.perm.skipped);
    if (r.missing.length) parts.push(r.missing.length + ' 个样本在分组表里找不到，已剔除');
    if (r.extra.length) parts.push('分组表多出 ' + r.extra.length + ' 个样本，已忽略');
    ui.setStatus(parts.join('；'));
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#pl-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#pl-msg').innerHTML = '已载入数据一（OTU 表）<b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length - 1) + ' 列。';
    renderGrid();
  }
  function setT2(rows, label) {
    S.t2 = rows;
    const nameEl = view.querySelector('#pl-name');
    if (nameEl) nameEl.value = label;
    const g = MBD.parseGroups(rows);
    view.querySelector('#pl-msg').innerHTML = '已载入数据二 <b>' + TK.esc(label) + '</b>：'
      + Object.keys(g.map).length + ' 个样本 / ' + g.list.length + ' 个分组（'
      + TK.esc(g.list.join('、')) + '）。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/mbplsda/demo_data.json')).json();
      const ab = [['OTU_id'].concat(d.samples)].concat(d.otus.map((o, i) => [o].concat(d.mat[i])));
      const gp = [['id', 'group']].concat(d.groups);
      S.demo = { ab: ab, gp: gp };
      setT1(ab, '示例丰度表（40 OTU × 24 样本）');
      setT2(gp, '示例分组（A / B / C 各 8 个样本）');
      S.tab = '1';
      renderGrid();
      /* 两张表一起给，文件名栏写一条合并说明，别让它只显示最后载入的那张 */
      view.querySelector('#pl-name').value = '示例数据（40 OTU × 24 样本，3 组各 8）';
      view.querySelector('#pl-msg').innerHTML = '示例数据：<b>40</b> 个 OTU × <b>24</b> 个样本，'
        + 'A / B / C 三组各 8 个。换自己的数据可以用右上「选择文件」，或直接拖进来。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      const nCol = rows[0].length;
      if (nCol <= 3) { setT2(rows, file.name); S.tab = '2'; }
      else { setT1(rows, file.name); S.tab = '1'; }
      renderGrid();
      if (S.t1 && S.t2) run();
      else Tools.toast(nCol <= 3 ? '已载入分组表，再传丰度表' : '已载入丰度表，再传分组表');
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#pl-pick').addEventListener('click', () => view.querySelector('#pl-drop').click());
  view.querySelector('#pl-demo').addEventListener('click', loadDemo);
  view.querySelector('#pl-run').addEventListener('click', run);
  view.querySelector('#pl-t1').addEventListener('click', () => { S.tab = '1'; renderGrid(); });
  view.querySelector('#pl-t2').addEventListener('click', () => { S.tab = '2'; renderGrid(); });
  view.querySelector('#pl-clr').addEventListener('click', () => {
    if (S.tab === '1') S.t1 = null; else S.t2 = null;
    view.querySelector('#pl-msg').textContent = '已清空' + (S.tab === '1' ? '数据一' : '数据二') + '。';
    renderGrid();
  });
  view.querySelector('#pl-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(MBD.csvOf(S.res), 'plsda_scores_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#pl-vip').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(MBD.vipCsv(S.res), 'plsda_vip_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#pl-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#pl-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  /* 分组的颜色 / 形状：组名可能含点号，不能走 TK 的 data-bind 路径 */
  view.addEventListener('input', (e) => {
    const t = e.target;
    if (!t || !t.dataset) return;
    if (t.dataset.gcol) { S.style.colors[t.dataset.gcol] = t.value; paint(); }
    if (t.dataset.gshape) { S.style.shapes[t.dataset.gshape] = t.value; paint(); }
  });
  view.querySelector('#pl-rand').addEventListener('click', () => {
    const list = groupList();
    if (!list.length) return;
    const off = 1 + Math.floor(Math.random() * (MBD.PALETTE.length - 1));
    S.style.colors = {};
    list.forEach((g, i) => { S.style.colors[g] = MBD.PALETTE[(i + off) % MBD.PALETTE.length]; });
    paintGroups();
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#pl-reset').addEventListener('click', () => {
    S.style.colors = {};
    S.style.shapes = {};
    paintGroups();
    paint();
    Tools.toast('已恢复默认配色');
  });
  view.querySelector('#pl-preset').addEventListener('click', () => {
    const c = S.style.colors, sh = S.style.shapes;
    S.style = JSON.parse(JSON.stringify(PRESET));
    S.style.colors = c; S.style.shapes = sh;
    syncDom();
    if (S.res) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#pl-save').addEventListener('click', () => {
    try {
      const keep = JSON.parse(JSON.stringify(S.style));
      keep.colors = {};
      keep.shapes = {};
      localStorage.setItem('kunai.mbplsda.style', JSON.stringify(keep));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
    });
    /* range 旁边的数字由输入事件更新，复原时要一起刷，否则显示的是旧值 */
    view.querySelectorAll('[data-for]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.for);
      el.textContent = v == null ? '' : v;
    });
    const b = view.querySelector('#pl-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
    paintGroups();
  }
  Tools.dropzone(view.querySelector('#pl-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'params.prep') { if (S.t1 && S.t2) run(); return; }
    if (path === 'style.labelMode' || path === 'style.showPct') { paint(); return; }
    paint();
  });

  ui.onExport(() => 'plsda_' + Tools.stamp());

  (async function init() {
    paintGroups();
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.mbplsda.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved, { colors: {}, shapes: {} });
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
