/* α 多样性展示图（微生物生信 → 多样性分析）
 *
 * 版式对齐平台卡片：右侧四页签「参数选择 / 上传数据 / 图形设置 / 说明」。
 * 一张指标表（首列分组、其余列指标）；画布 = 8 个指标面板并排，每个面板内是
 * 分组箱线 + 散点 + 回归趋势 + 组间检验 p。
 */
Pages.tool_alphabox = function (view, it) {
  const S = {
    raw: null, parsed: null, res: null, src: '', dups: [],
    params: { method: 'param' },
    style: {
      width: 940, height: 520, title: '', titleSize: 14, titleColor: '#1c2230',
      font: 'Arial', yTitle: 'Z-score', xSize: 9, ySize: 8.2, pSize: 7.4,
      showPoints: true, pointSize: 2.2, pointLayout: 'jitter', pointColor: 'group',
      shapeMode: 'xaxis', shapeByMetric: {}, showTrend: true, showPairs: true, maxPairs: 2,
      showLegend: true, legendTitle: 'Period', legendSize: 8, grid: true,
      colors: {},
    },
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '分组 × 8 个 α 多样性指标：箱线 + 散点 + 回归趋势 + 组间检验',
  });

  const metOf = (k) => ABX.METRICS.find((m) => m.key === k) || ABX.METRICS[0];

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.method', label: '统计检验算法', type: 'select',
      tip: 'Student t检验 + 方差分析：假设近似正态、比较均值。两组用 Welch t，多组用单因素 ANOVA。'
        + 'Wilcox检验 + KS检验：不假设正态、比较中位数/分布形状。两组用秩和检验，'
        + '多组用 k 组 KS（置换检验算 p，因为 ks.test 只支持两组）。',
      options: [
        { v: 'param', t: 'Student t检验 + 方差分析' },
        { v: 'nonparam', t: 'Wilcox检验 + KS检验' },
      ],
    }, S.params.method)
    + '<div class="tk-note" id="abx-method-note"></div>'
    + '<div class="tk-row" style="justify-content:flex-end;margin-top:10px">'
    + '<button class="btn sm primary" id="abx-next">下一步</button></div>'
    + '<div class="tk-hint">z-score 是线性变换，不改变任何检验的 p 值；它的作用只是让 8 个量纲不同的指标共用一条 y 轴。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="abx-name" style="white-space:nowrap">文件名</label>'
    + '<div class="tk-row" style="gap:6px;flex-wrap:nowrap">'
    + '<input id="abx-name" class="tk-input" readonly placeholder="请输入内容" style="flex:1;min-width:0">'
    + '<button class="btn sm primary" id="abx-pick" style="white-space:nowrap">选择文件</button>'
    + '<button class="btn sm" id="abx-demo" style="white-space:nowrap">示例数据</button>'
    + '</div></div>'
    + '<div class="tk-drop" id="abx-drop">把指标表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列分组、其余列指标；每组每指标 ≥ 2 个数值</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="abx-dims" style="margin:0"></span></div>'
    + '<div id="abx-grid"></div>'
    + '<div class="tk-hint" id="abx-msg">Heip 这一列可以不写：缺了就用 (e^H − 1)/(S − 1) 从 Shannon 与 Sobs 现算。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="abx-run">上传</button>'
    + '<button class="btn sm" id="abx-csv">导出结果表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  /* 平台面板默认展开「图表设置」；这里把「图表设置 / 图形颜色」两组都展开，散点相关都在这 */
  const OPEN_SEC = [0, 1];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN_SEC.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const radio = (v, t, cur) => '<label style="display:inline-flex;align-items:center;gap:4px;margin-right:12px;'
    + 'font-size:12px;color:#3a4252;cursor:pointer">'
    + '<input type="radio" name="abx-shape" data-bind="style.shapeMode" value="' + v + '"'
    + (cur === v ? ' checked' : '') + ' style="accent-color:#1f6feb;margin:0"> ' + t + '</label>';

  function colorRows() {
    if (!S.parsed) return '<div class="tk-hint">先载入数据，颜色按分组自动生成。</div>';
    return S.parsed.groups.map((g, i) => {
      const cur = S.style.colors[g] || ABX.PALETTE[i % ABX.PALETTE.length];
      return '<div class="tk-field"><label>' + TK.esc(g) + '</label>'
        + '<input type="color" class="tk-input" data-bind="style.colors.' + TK.esc(g) + '" value="' + cur
        + '" style="width:56px;height:24px;padding:2px"></div>';
    }).join('');
  }

  function shapeRows() {
    const list = (S.parsed ? S.parsed.metrics : ABX.METRICS);
    return list.map((m) => {
      const cur = S.style.shapeByMetric[m.key] || 'circle';
      return TK.field({
        key: 'style.shapeByMetric.' + m.key, label: m.label, type: 'select',
        tip: '「' + m.cn + '」这一面板里散点的形状。' + m.note
          + '散点显示形式选「按 x 轴」时这一项才生效：每个指标用自己的形状，一眼能分清是哪个面板。',
        options: ABX.SHAPES.map((x) => ({ v: x.id, t: x.label })),
      }, cur);
    }).join('');
  }

  ui.pane('图形设置',
    sec('图形颜色', '<div id="abx-colors">' + colorRows() + '</div>'
      + '<div class="tk-row"><button class="btn sm" id="abx-rand">随机变色</button>'
      + '<button class="btn sm" id="abx-reset">复位</button></div>'
      + '<div class="tk-hint">颜色跟着分组走，全图（含图例）共用同一套。同一篇文章的多张图建议沿用同一组颜色。</div>')
    + sec('图表设置',
      TK.field({
        key: 'style.showPoints', label: '散点是否显示', type: 'switch',
        tip: '把每个样本画成一个点。箱线只给四分位，样本少时看不出分布形状，'
          + '散点能直接看出「是不是只有两个点把均值拉起来了」。',
      }, S.style.showPoints)
      + '<div class="tk-field"><span><label>散点显示形式<i class="tk-tip" data-tip="'
      + TK.esc('「按 x 轴」= 形状按指标映射：每个指标面板用自己的形状（下面的形状表按指标设置生效）。'
        + '「按图例」= 形状按分组映射：同组同形，图例里同时给出颜色与形状。')
      + '">?</i></label></span><span style="display:flex;flex-wrap:wrap;justify-content:flex-end">'
      + radio('xaxis', 'x轴', S.style.shapeMode) + radio('legend', '图例', S.style.shapeMode) + '</span></div>'
      + '<div class="tk-sec" style="margin:8px 0 4px"><b>散点形状</b></div>'
      + '<div id="abx-shapes">' + shapeRows() + '</div>'
      + TK.field({
        key: 'style.pointSize', label: '散点大小', type: 'range', min: 0.8, max: 5, step: 0.2,
        tip: '点的半径（像素）。一组十几个点时 2–2.5 合适；点大了会盖住箱体的中位线。',
      }, S.style.pointSize)
      + TK.field({
        key: 'style.pointLayout', label: '散点显示形式', type: 'select',
        tip: '抖动散点：按数值纵向定位、横向随机抖开，最像平台原图；'
          + '蜂群：撞在一起就左右错开，不重叠但占宽；中线：全部压在一条竖线上，看密度。',
        options: [{ v: 'jitter', t: '抖动散点' }, { v: 'swarm', t: '蜂群' }, { v: 'center', t: '中线堆叠' }],
      }, S.style.pointLayout)
      + TK.field({
        key: 'style.pointColor', label: '散点颜色', type: 'select',
        tip: '跟随分组 = 和箱体同色（推荐，颜色只有一套含义）；统一深灰 = 点退到背景，视线留给箱体。',
        options: [{ v: 'group', t: '跟随分组' }, { v: 'single', t: '统一深灰' }],
      }, S.style.pointColor)
      + TK.field({
        key: 'style.showTrend', label: '回归趋势线', type: 'switch',
        tip: '在每个面板里用 y = a + bx 拟合一条最小二乘直线，x 是组序号。'
          + '只有分组本身有序（时间、剂量、分期）时这条线才有意义；无序分组请关掉。',
      }, S.style.showTrend)
      + TK.field({
        key: 'style.showPairs', label: '两两比较标注', type: 'switch',
        tip: '把校正后 p<0.05 的两两比较画成括号 + 星号。4 组有 6 对，全画会把面板压满，'
          + '所以只画最显著的若干对（下面可调），全部对比在导出表里。',
      }, S.style.showPairs)
      + TK.field({
        key: 'style.maxPairs', label: '最多标注几对', type: 'number', num: true, min: 0, max: 6, step: 1,
        tip: '默认 2。4 组时理论上有 6 对；标多了读者会以为只做了这些比较——'
          + '方法段要写清「只标注最显著的 N 对，完整结果见附表」。',
      }, S.style.maxPairs))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        tip: '整张图的字体。投英文刊用 Arial / Times；中文标题落到雅黑或宋体。',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 9, max: 24, step: 1 }, S.style.titleSize))
    + sec('坐标轴设置',
      TK.field({
        key: 'style.yTitle', label: 'Y轴标题', type: 'text',
        tip: '纵轴是 z-score，默认写 Z-score。平台原图这一栏写的是 Relative protein density——'
          + '那是 16S 数据也不适用的旧标签，建议照实写 Z-score 或 Relative abundance (z-score)。',
      }, S.style.yTitle)
      + TK.field({ key: 'style.xSize', label: '指标名字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.xSize)
      + TK.field({ key: 'style.ySize', label: '坐标字号', type: 'range', min: 6, max: 12, step: 0.5 }, S.style.ySize)
      + TK.field({ key: 'style.pSize', label: 'p 值字号', type: 'range', min: 5, max: 10, step: 0.2 }, S.style.pSize)
      + TK.field({
        key: 'style.grid', label: '水平网格', type: 'switch',
        tip: '每个 y 刻度一条浅灰横线。面板多时网格容易显乱，投稿图建议关掉。',
      }, S.style.grid))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({
        key: 'style.legendTitle', label: '图例标题', type: 'text',
        tip: '图例上方的标题，写清颜色代表什么。默认 Period 与平台原图一致；'
          + '分组列名不叫这个时，改成你在方法段里用的说法。',
      }, S.style.legendTitle)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 560 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="abx-preset">参数复原</button>'
    + '<button class="btn sm primary" id="abx-save">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：横轴 8 个指标（Sobs / Shannon / Simpson / ACE / Chao / Coverage / Heip / Pielou_e），'
      + '每个面板里按分组画箱线 + 散点，面板底部的 P 是这一指标的组间总体检验，'
      + '面板上方的括号是校正后仍显著的两两比较，红色斜线是跨组的线性趋势。</p>'
    + '<p><b>为什么先做 z-score</b>：8 个指标量纲差得远（Sobs 十几到几十、Coverage 0.99、Shannon 1.6–3.0），'
      + '不标准化没法共用一条 y 轴。z-score 是线性变换，<b>不改变任何检验的 p 值</b>，'
      + '所以图上的 P 与拿原始值算的一模一样；它只影响「箱子有多高」，不影响显著性。</p>'
    + '<p><b>两族检验的区别</b>：Student t / 方差分析比的是均值，假设近似正态；'
      + 'Wilcox / KS 比的是中位数与分布形状，不要求正态。三组以上时 Wilcox 那族用 k 组 KS 做总体检验'
      + '——R 的 <code>ks.test</code> 只支持两组，多组 KS 没有闭式分布，这里用 2000 次置换算 p，'
      + '每次重跑会有一点点抖动（±0.01 量级），这是置换检验的本性，不是 bug。</p>'
    + '<p><b>两两比较做了校正</b>：同一指标内的所有两两比较用 BH 校正。'
      + '图上只画校正后 p&lt;0.05 且最显著的若干对（默认 2 对），'
      + '因为 4 组有 6 对、8 个指标合起来 48 次比较，全画出来反而看不清。'
      + '<b>「只画 2 对」不等于「只做了 2 次比较」</b>，方法段必须写清楚，完整结果用「导出结果表」。</p>'
    + '<p><b>回归线要慎用</b>：趋势线是 y = a + bx 的最小二乘拟合，x 是组序号 1..k。'
      + '这要求分组本身有序（时间、剂量、疾病分期）；如果分组是「地点」「处理类型」这种无序变量，'
      + '斜率没有任何含义，请把「回归趋势线」关掉。斜率的 p 值也只说明「随组序号有线性趋势」，'
      + '不等于组间有差异——组间差异看面板底部的总体检验。</p>'
    + '<p><b>Coverage 这一栏特殊</b>：取值贴近 1（0.98–0.998），z-score 后组间差被压成一条窄带。'
      + '它的作用是「证明测序够深」，不是「比较组间多样性」；Coverage 组间无差异恰恰是好事。</p>'
    + '<p><b>Heip 从哪来</b>：表里没有 Heip 列时，用 (e<sup>H</sup> − 1)/(S − 1) 从 Shannon 与 Sobs 现算，'
      + 'S = 1（只检出一个 OTU）时无定义，按缺失处理。它与 Pielou 都是均匀度，'
      + '两个同时显著不算两条独立证据。</p>'
    + '<p><b>方法学出处</b>：Shannon 1948；Simpson 1949（Gini-Simpson 形式）；'
      + 'Chao 1984（Chao1 及方差式）；Chao &amp; Lee 1992（ACE）；'
      + 'Pielou 1966；Good 1953（覆盖度）；Welch 1947；Kruskal &amp; Wallis 1952；'
      + 'Benjamini &amp; Hochberg 1995。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = '';
    i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, num) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (num ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function renderGrid() {
    const el = view.querySelector('#abx-grid');
    const dims = view.querySelector('#abx-dims');
    if (!el) return;
    if (!S.raw) {
      if (dims) dims.textContent = '未载入';
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据，点「示例数据」或拖入文件。</div>';
      return;
    }
    const rows = S.raw;
    const head = rows[0];
    if (dims) {
      const nG = S.parsed ? S.parsed.groups.length : 0;
      dims.textContent = (rows.length - 1) + ' 行 × ' + head.length + ' 列'
        + (nG ? ' · ' + nG + ' 个分组' : '');
    }
    const nCol = Math.min(head.length, 8);
    const nRow = Math.min(rows.length - 1, 12);
    let h = '<div style="max-height:250px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (_, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr>'
      + '<tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + head.slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '上面只预览前 12 行 × 8 列。</div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function methodNote() {
    const el = view.querySelector('#abx-method-note');
    if (!el || !S.parsed) return;
    const k = S.parsed.groups.length;
    const t = S.params.method === 'nonparam'
      ? (k > 2 ? '总体检验 = k 组 KS（2000 次置换）；两两 = Wilcoxon 秩和（BH 校正）'
        : '总体检验 = Wilcoxon 秩和；无两两比较')
      : (k > 2 ? '总体检验 = 单因素方差分析；两两 = Welch t（BH 校正）'
        : '总体检验 = Welch t；无两两比较');
    el.innerHTML = '<b>' + S.parsed.groups.length + ' 个分组</b>：' + TK.esc(t) + '。'
      + 'z-score 不改变 p 值，图上的 P 与用原始值算的一致。';
  }

  function run() {
    if (!S.raw) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.parsed = ABX.parse(S.raw);
      S.res = ABX.compute(S.parsed, {
        method: S.params.method,
        perm: 2000,
      });
      S.dups = S.res.dups;
      methodNote();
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
    ui.setPlot(ABX.fig(r, Object.assign({}, S.style, {
      colors: S.style.colors,
      shapeByMetric: S.style.shapeByMetric,
    })));
    const sigTotal = r.metrics.reduce((s2, m) => s2 + m.pairs.filter((p) => p.padj < 0.05).length, 0);
    const shown = r.metrics.reduce((s2, m) => s2 + Math.min(m.pairs.filter((p) => p.padj < 0.05).length,
      S.style.showPairs === false ? 0 : (S.style.maxPairs || 0)), 0);
    ui.setChips('<span class="chip ok">样本 <b>' + r.nSamples + '</b></span>'
      + '<span class="chip">分组 <b>' + r.k + '</b></span>'
      + '<span class="chip">指标 <b>' + r.metrics.length + '</b></span>'
      + '<span class="chip">' + (r.method === 'param' ? 't / ANOVA' : 'Wilcox / KS') + '</span>'
      + '<span class="chip">显著两两 <b>' + sigTotal + '</b></span>'
      + (r.dups.length ? '<span class="chip warn">重复分组 <b>' + r.dups.length + '</b> 对</span>' : ''));
    const parts = [];
    parts.push('总体检验 ' + r.metrics[0].overall.test + '（z-score 不改变 p 值）');
    if (S.style.showPairs !== false && sigTotal) {
      parts.push('括号只标最显著的 ' + shown + ' 对，共 ' + sigTotal + ' 对显著，完整对比见导出表');
    } else if (sigTotal) {
      parts.push('共 ' + sigTotal + ' 对显著，已关闭括号标注');
    } else {
      parts.push('没有显著的两两比较');
    }
    if (r.dups.length) {
      parts.push('注意：' + r.dups.map((d) => d[0] + ' 与 ' + d[1]).join('、')
        + ' 的指标逐值完全相同（疑似同一份数据贴了两遍）');
    }
    ui.setStatus(parts.join('；'));
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    S.raw = rows;
    S.parsed = null;
    S.res = null;
    S.style.colors = {};
    S.src = label;
    const nameEl = view.querySelector('#abx-name');
    if (nameEl) nameEl.value = label;
    try {
      S.parsed = ABX.parse(rows);
      S.style.colors = {};
      S.parsed.groups.forEach((g, i) => { S.style.colors[g] = ABX.PALETTE[i % ABX.PALETTE.length]; });
      const box = view.querySelector('#abx-colors');
      if (box) box.innerHTML = colorRows();
      const sh = view.querySelector('#abx-shapes');
      if (sh) sh.innerHTML = shapeRows();
      if (!S.style.legendTitle || S.style.legendTitle === 'Period') {
        S.style.legendTitle = /^(group|分组)$/i.test(S.parsed.groupName) ? 'Period' : S.parsed.groupName;
      }
      view.querySelector('#abx-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
        + S.parsed.groups.length + ' 个分组 / ' + S.parsed.metrics.length + ' 个指标'
        + (S.parsed.ignored.length ? '；未用作指标列：' + TK.esc(S.parsed.ignored.join('、')) : '') + '。';
    } catch (e) {
      view.querySelector('#abx-msg').innerHTML = '这份表还不能直接用：' + TK.esc(e.message);
    }
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/alphabox/demo_data.json')).json();
      setTable([d.header].concat(d.rows), '示例数据（56 样本 / 4 分组 / 7 列指标）');
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      setTable(rows, file.name);
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#abx-pick').addEventListener('click', () => view.querySelector('#abx-drop').click());
  view.querySelector('#abx-demo').addEventListener('click', loadDemo);
  view.querySelector('#abx-run').addEventListener('click', run);
  view.querySelector('#abx-next').addEventListener('click', () => {
    const tabs = view.querySelectorAll('.tk-tab');
    if (tabs[1]) tabs[1].click();
  });
  view.querySelector('#abx-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(ABX.csvOf(S.res), 'alpha_diversity_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#abx-rand').addEventListener('click', () => {
    if (!S.parsed) return;
    const off = Math.floor(Math.random() * ABX.PALETTE.length);
    S.style.colors = {};
    S.parsed.groups.forEach((g, i) => {
      S.style.colors[g] = ABX.PALETTE[(i + off) % ABX.PALETTE.length];
    });
    const box = view.querySelector('#abx-colors');
    if (box) {
      box.innerHTML = colorRows();
      box.querySelectorAll('[data-bind]').forEach((el) => {
        const v = TK.getPath(S, el.dataset.bind);
        if (v) el.value = v;
      });
    }
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#abx-reset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    S.style.colors = {};
    if (S.parsed) {
      S.parsed.groups.forEach((g, i) => { S.style.colors[g] = ABX.PALETTE[i % ABX.PALETTE.length]; });
    }
    syncDom();
    if (S.res) paint();
    Tools.toast('已恢复默认配色');
  });
  view.querySelector('#abx-preset').addEventListener('click', () => {
    const keepColors = S.style.colors;
    S.style = JSON.parse(JSON.stringify(PRESET));
    S.style.colors = keepColors;
    syncDom();
    if (S.res) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#abx-save').addEventListener('click', () => {
    try {
      const keep = JSON.parse(JSON.stringify(S.style));
      keep.colors = {};                    // 颜色跟分组名绑定，不跨数据集复用
      localStorage.setItem('kunai.alphabox.style', JSON.stringify(keep));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (el.type === 'radio') el.checked = String(v) === el.value;
      else if (v != null) el.value = v;
    });
    const box = view.querySelector('#abx-colors');
    if (box) box.innerHTML = colorRows();
  }
  Tools.dropzone(view.querySelector('#abx-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'params.method') { methodNote(); if (S.raw) run(); return; }
    if (path === 'style.shapeMode') { paint(); return; }
    paint();
  });

  ui.onExport(() => 'alpha_diversity_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.alphabox.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved, { colors: {} });
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
