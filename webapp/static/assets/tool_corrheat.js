/* 简单相关性热图（页面版）：原始数据 → r 矩阵 + 显著性星号
 *
 * 版式对齐平台卡片：右侧四页签「参数选择 / 上传数据 / 图形设置 / 说明」。
 * 与「相关热图」那张卡的区别：那张吃现成的相关矩阵，这张吃原始观测、自己算 r 与 p。
 */
Pages.tool_corrheat = function (view, it) {
  const S = {
    rows: null, res: null,
    params: { method: 'pearson' },
    style: Object.assign({}, CH.DEFAULT_STYLE, {
      thresholds: CH.DEFAULT_STYLE.thresholds.map((t) => Object.assign({}, t)),
    }),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '原始数据算 Pearson / Spearman / Kendall 相关矩阵，格内 r + 显著性星号',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.method', label: '相关性计算方法', type: 'select',
      tip: 'Pearson 量线性关系（要求近似正态、无强离群）；Spearman 量单调关系（对秩次做 Pearson）；'
        + 'Kendall 也量单调性、基于一致对，小样本更稳。三者都只反映「同向变化」，不代表因果。',
      options: CH.METHODS.map((m) => ({ v: m.id, t: m.name })),
    }, S.params.method)
    + '<div class="tk-note" id="ch-method-note"></div>'
    + '<div class="tk-hint">换方法会重算整张矩阵，格内数值与星号一起变。'
    + '数据不满足正态、或存在明显离群点时优先 spearman。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="ch-name">文件名</label>'
    + '<input id="ch-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="ch-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ch-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-field"><label for="ch-recent">最近上传</label>'
    + '<select id="ch-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="ch-drop">把原始数据表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">每行一个样本，每列一个变量，首行是变量名</span></div>'
    + '<div id="ch-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="ch-msg">输入的是<b>原始观测</b>（每行一个样本），不是相关矩阵；'
    + 'r 与 p 由平台计算。缺失值按「成对完整」处理。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ch-run">上传</button>'
    + '<button class="btn sm" id="ch-csv">导出 r / p 表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 1) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  /* 显著性阈值：4 档，数值与符号都能改（平台的 *** 是 p<0.005，和常见的 p<0.001 不同，所以必须可改） */
  const thRows = S.style.thresholds.map((t, i) => (
    '<div class="tk-field"><label>p &lt; ' + TK.esc(String(t.limit)) + '</label>'
    + '<div class="tk-row" style="gap:6px">'
    + '<input class="tk-input" id="ch-th-l' + i + '" type="number" step="0.005" min="0" value="' + t.limit + '" style="flex:1">'
    + '<input class="tk-input" id="ch-th-s' + i + '" type="text" value="' + TK.esc(t.sym) + '" style="width:72px">'
    + '</div></div>'
  )).join('');

  ui.pane('图形设置',
    sec('图形颜色',
      TK.field({ key: 'style.low', label: '低（−1）', type: 'color' }, S.style.low)
      + TK.field({ key: 'style.mid', label: '中（0）', type: 'color' }, S.style.mid)
      + TK.field({ key: 'style.high', label: '高（+1）', type: 'color' }, S.style.high)
      + '<div class="tk-row"><button class="btn sm" id="ch-rand">随机配色</button>'
      + '<button class="btn sm" id="ch-reset">复位</button></div>')
    + sec('图表设置',
      TK.field({ key: 'style.showBorder', label: '边框', type: 'switch' }, S.style.showBorder)
      + TK.field({ key: 'style.borderColor', label: '边框颜色', type: 'color' }, S.style.borderColor)
      + TK.field({ key: 'style.showValue', label: '填充表达数值', type: 'switch' }, S.style.showValue)
      + TK.field({ key: 'style.showStar', label: '显著性星号', type: 'switch',
        tip: '按 p 值加 * 号。关掉后只剩 r，读者无法判断这个相关是否可信——'
          + '而「r 高但 p 大」在小样本里很常见，所以默认开。' }, S.style.showStar)
      + TK.field({ key: 'style.valueColor', label: '数值颜色', type: 'color' }, S.style.valueColor)
      + TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({
        key: 'style.valueSize', label: '字号选择', type: 'range', min: 5, max: 16, step: 0.5,
        tip: '格内 r 的字号，格子窄时会再按格宽自动缩。',
      }, S.style.valueSize)
      + TK.field({
        key: 'style.numType', label: '数字类型', type: 'select',
        options: [{ v: 'decimal', t: '小数' }, { v: 'scientific', t: '科学计数法' }],
      }, S.style.numType)
      + TK.field({ key: 'style.decimals', label: '保留小数位', type: 'range', min: 1, max: 4, step: 1 }, S.style.decimals)
      + '<div class="tk-sec" style="margin:12px 0 6px"><b>显著性阈值</b>'
      + '<span class="tk-hint" style="margin-left:6px">左：p 上限；右：对应符号</span></div>'
      + thRows
      + '<div class="tk-hint">平台的档位是 <b>p&lt;0.005 → ***</b>、p&lt;0.001 → ****，'
      + '与常见的 p&lt;0.001 → *** 不同；投稿前请按目标期刊口径改。</div>')
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '字体颜色', type: 'color' }, S.style.titleColor))
    + sec('坐标轴设置',
      '<div class="tk-sec" style="margin:2px 0 6px"><b>标签样式</b></div>'
      + TK.field({
        key: 'style.varNameSize', label: '字号选择', type: 'range', min: 4, max: 14, step: 0.5,
        tip: '行列变量名的字号。变量名很长（distance_from_shore_m_log）时用 7 左右，'
          + '再大顶部就要留出一大片空白。',
      }, S.style.varNameSize)
      + TK.field({ key: 'style.showVarNames', label: '显示变量名', type: 'switch' }, S.style.showVarNames)
      + TK.field({
        key: 'style.rotateColName', label: '列名竖排', type: 'switch',
        tip: '关掉后列名横排，变量名一长就会互相压住；只有变量名很短（A、B、C）时才建议关。',
      }, S.style.rotateColName))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '字号选择', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.legendSize)
      + TK.field({
        key: 'style.legendH', label: '色标高度（上限）', type: 'range', min: 60, max: 400, step: 10,
        tip: '竖向色条的最长长度；矩阵本身较矮时自动取矩阵高度，与热图对齐。',
      }, S.style.legendH))
    + sec('图形大小',
      TK.field({ key: 'style.cellW', label: '格子宽', type: 'range', min: 14, max: 80, step: 1 }, S.style.cellW)
      + TK.field({ key: 'style.cellH', label: '格子高', type: 'range', min: 14, max: 80, step: 1 }, S.style.cellH))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ch-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="ch-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：n 个变量两两之间的相关系数 r 与显著性 p。颜色深浅表示 |r|，'
    + '红为正相关、蓝为负相关；格内数字是 r，下面的星号是 p 的档位。'
    + '对角线恒为 1.00（自己和自己），所以不标星号。矩阵对称，看一半就够。</p>'
    + '<p><b>r 与 p 是两件事，别混着读</b>：r 说明「一起变的强度」，p 说明「这个 r 有多可信」。'
    + '样本量小时，r 可以很高但 p 仍不显著（随机误差的嫌疑没排除）；样本量极大时，'
    + 'r = 0.1 也能 p < 0.001——这时「显著」不等于「有关系」。'
    + '本图把两者放在同一格里，就是为了避免只报 r 不报 p 的误读。</p>'
    + '<p><b>星号档位</b>：平台口径是 p&lt;0.05 → *、p&lt;0.01 → **、p&lt;0.005 → ***、'
    + 'p&lt;0.001 → ****。注意第三档不是常见的 0.001，投稿前按期刊要求改'
    + '（「图表设置 → 显著性阈值」可逐档改数值与符号）。</p>'
    + '<p><b>缺失值</b>：按「成对完整」处理，即算某一对变量时只用这两列都非缺失的样本，'
    + '所以不同格的 n 可能不同（悬停可看到每格的 n）。如果缺失较多，建议先做完整行筛选，'
    + '否则各格的样本集不一致、r 之间不可直接比较。</p>'
    + '<p><b>方法怎么选</b>：Pearson 是线性相关，对离群值敏感；Spearman 对秩次求相关，'
    + '衡量单调关系、抗离群；Kendall 基于一致对，小样本更稳。'
    + '三者对同一组数据的数值可以差很多（本例 distance~mass：Pearson 0.63、Spearman 0.43、Kendall 0.31），'
    + '这种差距本身就提示「关系不完全线性、且有离群点」。</p>'
    + '<p><b>已知近似</b>：Kendall 的 p 用正态近似（R 在 n&lt;50 且无 ties 时用精确分布），'
    + '强相关时本页的 p 会偏小；正式报告请用 R <code>cor.test(method="kendall")</code> 复核。'
    + 'Spearman 的 p 用 t 近似，与 R 的结果在 n&gt;10 时一致到小数点后 3 位。</p>'
    + '<p><b>常见错法</b>：①把 p 当成相关强度（p 小只说明「不像随机」）；'
    + '②25 个变量做 300 次检验却不校正（多重比较请用 BH-FDR 或 Bonferroni）；'
    + '③相关矩阵里出现 1.00 以外的极端值先别急着解释，看看是不是某一列几乎是常数。</p>'
    + '<p><b>方法学出处</b>：Pearson 1895；Spearman 1904；Kendall 1938（tau-b）；'
    + 'p 值按 t 分布双尾（df = n−2），与 R <code>cor.test</code> 口径一致。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = '';
    i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function renderGrid() {
    const el = view.querySelector('#ch-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。点「示例数据」或把表拖进来。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 6);
    let h = '<div style="max-height:236px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (_, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('')
      + '</tr><tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + (t[0] || []).slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 15).forEach((r, i) => {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 2) + '</th>'
        + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j > 0)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 ' + Math.min(14, t.length - 1) + ' 行 × 前 ' + nCol + ' 列。</div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function notes() {
    const el = view.querySelector('#ch-method-note');
    if (!el) return;
    const m = CH.METHODS.find((x) => x.id === S.params.method);
    el.innerHTML = m ? '<b>' + TK.esc(m.id) + '</b>：' + TK.esc(m.note) : '';
  }

  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.res = CH.compute(S.rows, S.params.method);
      fitCanvas();
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  /* 首次出图按绘图区宽度放大格子：变量只有 5 个时，固定 36px 的格子会在面板里
   * 缩成一小块、数字看着吃力。字号跟着格子走，避免「格子变大、字还是 8 号」。 */
  let fitted = false;
  function fitCanvas() {
    if (fitted || !S.res) return;
    const host = view.querySelector('#tk-plot');
    if (!host) return;
    const w = Math.floor(host.clientWidth || host.getBoundingClientRect().width || 0);
    if (w < 320) return;
    fitted = true;
    const leftW = Math.max.apply(null, S.res.names.map((x) => CH.textW(x, S.style.varNameSize))) + 20;
    const avail = w - 20 - leftW - (S.style.showLegend ? 62 : 0);
    const cw = Math.max(26, Math.min(64, Math.floor(avail / S.res.n)));
    S.style.cellW = cw;
    S.style.cellH = Math.round(cw * 0.72);
    S.style.valueSize = Math.max(7, Math.min(15, Math.round(S.style.cellH * 0.30)));
    S.style.starSize = Math.max(5, Math.min(12, Math.round(S.style.cellH * 0.24)));
    S.style.legendSize = Math.max(8, Math.min(13, Math.round(S.style.cellH * 0.22)));
    ['cellW', 'cellH', 'valueSize'].forEach((k) => {
      const el = view.querySelector('#f_style_' + k);
      if (el) el.value = S.style[k];
    });
  }

  function paint() {
    if (!S.res) return;
    const r = S.res;
    ui.setPlot(CH.render(r, S.style));
    /* 显著对的个数按当前阈值算，和图上星号保持一致 */
    let sig = 0, total = 0;
    for (let i = 0; i < r.n; i++) {
      for (let j = i + 1; j < r.n; j++) {
        total += 1;
        if (CH.starsOf(r.P[i][j], S.style.thresholds)) sig += 1;
      }
    }
    ui.setChips('<span class="chip ok">变量 <b>' + r.n + '</b></span>'
      + '<span class="chip">观测 <b>' + r.nObs + '</b></span>'
      + '<span class="chip">方法 <b>' + r.method + '</b></span>'
      + '<span class="chip">显著对 <b>' + sig + '/' + total + '</b></span>');
    ui.setStatus('成对完整观测；显著性档位 '
      + S.style.thresholds.map((t) => 'p<' + t.limit + '→' + (t.sym || '空')).join('、'));
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 3) throw new Error('至少要有一行表头和两个样本');
    S.rows = rows;
    const nCol = Math.max.apply(null, rows.map((x) => (x || []).length));
    view.querySelector('#ch-msg').innerHTML = '<b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 个样本 × ' + nCol + ' 个变量。';
    const nameEl = view.querySelector('#ch-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/corrheat/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（NC 2020 Fig 4a：5 个鱼体性状，54 样本）');
      run();
    } catch (err) {
      Tools.toast('示例数据取不到：' + err.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      setTable(rows, file.name);
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#ch-pick').addEventListener('click', () => view.querySelector('#ch-drop').click());
  view.querySelector('#ch-demo').addEventListener('click', loadDemo);
  view.querySelector('#ch-run').addEventListener('click', run);
  view.querySelector('#ch-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先出图', true); return; }
    Tools.download(CH.toCsv(S.res), 'corr_heat_' + S.params.method + '_' + Tools.stamp() + '.csv');
  });

  /* 阈值：手写输入，监听后写回 style（TK.field 不处理「数值 + 符号」成对的结构） */
  S.style.thresholds.forEach((t, i) => {
    const li = view.querySelector('#ch-th-l' + i);
    const si = view.querySelector('#ch-th-s' + i);
    if (li) li.addEventListener('input', () => {
      const v = Number(li.value);
      if (isFinite(v) && v > 0) S.style.thresholds[i].limit = v;
      if (S.res) paint();
    });
    if (si) si.addEventListener('input', () => {
      S.style.thresholds[i].sym = si.value;
      if (S.res) paint();
    });
  });

  const PALETTES = [
    ['#4575B4', '#FFFFBF', '#D73027'],
    ['#2166AC', '#F7F7F7', '#B2182B'],
    ['#313695', '#FFFFBF', '#A50026'],
    ['#2C7FB8', '#FFFFCC', '#D95F0E'],
    ['#1A9850', '#FFFFBF', '#D73027'],
  ];
  function syncColorInputs() {
    ['low', 'mid', 'high'].forEach((key) => {
      const el = view.querySelector('#f_style_' + key);
      if (el) el.value = S.style[key];
    });
  }
  view.querySelector('#ch-rand').addEventListener('click', () => {
    let k = Math.floor(Math.random() * PALETTES.length);
    const cur = PALETTES.findIndex((p) => p[0] === S.style.low);
    if (k === cur) k = (k + 1) % PALETTES.length;
    const p = PALETTES[k];
    S.style.low = p[0]; S.style.mid = p[1]; S.style.high = p[2];
    syncColorInputs();
    paint();
  });
  view.querySelector('#ch-reset').addEventListener('click', () => {
    S.style.low = CH.DEFAULT_STYLE.low;
    S.style.mid = CH.DEFAULT_STYLE.mid;
    S.style.high = CH.DEFAULT_STYLE.high;
    syncColorInputs();
    paint();
  });
  view.querySelector('#ch-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, CH.DEFAULT_STYLE, {
      thresholds: CH.DEFAULT_STYLE.thresholds.map((t) => Object.assign({}, t)),
    });
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    S.style.thresholds.forEach((t, i) => {
      const li = view.querySelector('#ch-th-l' + i);
      const si = view.querySelector('#ch-th-s' + i);
      if (li) li.value = t.limit;
      if (si) si.value = t.sym;
    });
    fitted = false;
    if (S.res) { fitCanvas(); paint(); }
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ch-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.corrheat', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  Tools.dropzone(view.querySelector('#ch-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#ch-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });

  ui.bind(S, (path) => {
    if (path === 'params.method') { notes(); if (S.res) run(); return; }
    if (S.res) paint();
  });

  ui.onExport(() => 'corr_heatmap_' + S.params.method + '_' + Tools.stamp());

  (async function init() {
    notes();
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.corrheat') || 'null');
      if (saved) {
        if (saved.style) S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        view.querySelectorAll('[data-bind]').forEach((el) => {
          const v = TK.getPath(S, el.dataset.bind);
          if (el.type === 'checkbox') el.checked = !!v;
          else if (v != null) el.value = v;
        });
        S.style.thresholds.forEach((t, i) => {
          const li = view.querySelector('#ch-th-l' + i);
          const si = view.querySelector('#ch-th-s' + i);
          if (li) li.value = t.limit;
          if (si) si.value = t.sym;
        });
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
