/* LASSO 回归（科研作图卡片）
 *
 * 三个视图共用一次拟合：图1 系数路径、图2 交叉验证曲线、图3 系数表。
 * 只有「折数 / 种子」需要重算（CV 要重跑），线段粗细、字号这些只重画。
 */
Pages.tool_lasso = function (view, it) {
  const PRESET = {
    width: 800, height: 520,
    title: '', subtitle: '', xLabel: '',
    font: 'Arial', axisSize: 10, labelSize: 11, titleSize: 15,
    titleColor: '#1c2230', titleBold: true,
    lineWidth: 1.5, pointSize: 2.2, rowH: 22,
    showLegend: true, pathScale: 'raw', bg: '#ffffff',
  };
  const DEFAULTS = { folds: 10, seed: 20261124, nlambda: 100 };

  const S = {
    rows: null, data: null, path: null, cv: null,
    view: 'path', name: '',
    params: Object.assign({}, DEFAULTS),
    style: JSON.parse(JSON.stringify(PRESET)),
    dirty: false, running: false, statusText: '',
  };

  const ui = TK.shell(view, {
    title: it.name || 'LASSO 回归',
    sub: 'λ 从大到小扫一遍，看哪些指标能挤进模型、挤进来时系数多大',
  });

  /* ---------------- 视图切换 ---------------- */
  const stage = view.querySelector('.tk-stage');
  if (stage) {
    const bar = document.createElement('div');
    bar.className = 'tk-row';
    bar.style.cssText = 'gap:6px;padding:0 0 8px;flex:0 0 auto;align-items:center;flex-wrap:wrap';
    bar.innerHTML = ''
      + '<button class="btn sm primary" data-lv="path">图1 · 系数路径</button>'
      + '<button class="btn sm" data-lv="cv">图2 · 交叉验证</button>'
      + '<button class="btn sm" data-lv="table">图3 · 系数表</button>'
      + '<span class="tk-hint" id="ls-note" style="margin:0 0 0 auto"></span>';
    stage.insertBefore(bar, stage.querySelector('#tk-plot'));
  }

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="ls-name">文件名</label>'
    + '<input id="ls-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 10px">'
    + '<button class="btn sm primary" id="ls-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ls-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-drop" id="ls-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列样本 ID，第二列分组（y），其余列指标（x）</span></div>'
    + '<textarea class="tk-input tk-area" id="ls-text" spellcheck="false" style="height:86px;margin-top:8px" '
    + 'placeholder="或直接粘贴：Tab / 逗号分隔，第一行是列名"></textarea>'
    + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="ls-parse">解析粘贴内容</button></div>'
    + '<div id="ls-grid" style="margin-top:8px"></div>'
    + '<div class="tk-hint" id="ls-dmsg">缺测值用该列中位数补；字母型指标会直接报错，请先转成哑变量。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary ls-run">开始做图</button>'
    + '<button class="btn sm" id="ls-csv">导出系数表</button></div>'
    + '<div class="tk-hint" id="ls-dirty" style="margin-top:6px"></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN = [0];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('分析参数',
      TK.field({
        key: 'params.folds', label: '交叉验证折数', type: 'number', num: true, min: 3, max: 20, step: 1,
        tip: '默认 10 折。折数越多平均偏差越稳，但每折都要重跑整条 λ 路径；样本 < 30 时建议降到 5。'
          + '改这个要重新点「开始做图」。',
      }, S.params.folds)
      + TK.field({ key: 'params.seed', label: '随机种子', type: 'number', num: true, step: 1,
        tip: '只影响交叉验证的分折方式。固定种子才能复现同一条 CV 曲线。' }, S.params.seed)
      + TK.field({
        key: 'style.pathScale', label: '路径纵轴尺度', type: 'select',
        options: [{ v: 'raw', t: '原始尺度（系数）' }, { v: 'std', t: '标准化尺度' }],
        tip: 'glmnet 的默认图是标准化尺度（各指标可比大小）；原始尺度换算回了指标本来的单位，'
          + '写正文引用系数时用这个。',
      }, S.style.pathScale))
    + sec('图形颜色',
      TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg)
      + '<div class="tk-hint">特征颜色按调色板顺序分配，与图例一一对应；CV 曲线固定用红色点线，'
      + 'λ.min 绿色虚线、λ.1se 蓝色虚线，与 glmnet 的习惯一致。</div>')
    + sec('图表设置',
      TK.field({ key: 'style.lineWidth', label: '路径线粗细', type: 'range', min: 0.6, max: 3, step: 0.1 }, S.style.lineWidth)
      + TK.field({ key: 'style.pointSize', label: 'CV 点大小', type: 'range', min: 1.2, max: 4, step: 0.1 }, S.style.pointSize)
      + TK.field({ key: 'style.rowH', label: '表格行高', type: 'range', min: 16, max: 32, step: 1 }, S.style.rowH)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xLabel', label: 'X 轴标题', type: 'text', ph: '留空用 Log Lambda' }, S.style.xLabel)
      + TK.field({ key: 'style.axisSize', label: '坐标字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.labelSize', label: '文字字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 22, step: 0.5 }, S.style.titleSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 260 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ls-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ls-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这组图在做什么</b>：LASSO 在损失函数里加了 Σ|β| 的惩罚。λ 越大，惩罚越重，'
      + '越多系数被压成 0；λ 从大到小扫一遍，就得到「哪些指标按什么顺序被请进模型」。</p>'
    + '<p><b>图1 怎么读</b>：横轴 log(λ) 从右往左变大，每条线是一个指标；线从 0 离开横轴的位置，'
      + '就是它第一次被选入的那个 λ。顶部数字是该 λ 下非零系数的个数（df）。</p>'
    + '<p><b>图2 怎么读</b>：纵轴是 K 折交叉验证的 binomial deviance（越小越好），'
      + '误差线是 ±1 SE。曲线通常呈 U 形：右侧 λ 太大压掉了真信号，左侧 λ 太小开始过拟合。</p>'
    + '<p><b>两个 λ 怎么选</b>：<b>λ.min</b> 是平均偏差最小处，特征多、准确度高；'
      + '<b>λ.1se</b> 是「偏差不超过 min+1SE」范围内最大的 λ，特征最少、模型最简单。'
      + '写预测模型常用 λ.min，写「筛出核心指标」常用 λ.1se——后者更抗过拟合。</p>'
    + '<p><b>算法规格</b>：X 先标准化（与 glmnet 的 standardize=TRUE 一致），'
      + 'logistic 损失用 IRLS 二阶近似做坐标下降，软阈值 S(r, λn) 收缩；'
      + 'λ 序列从 λ_max = max|x\'ᵧ(y−ȳ)|/n 开始对数等距取 100 个；'
      + '表格里的系数已换算回原始单位（可与临床指标直接对应）。</p>'
    + '<p><b>和 glmnet 的差异</b>：没有实现强规则加速，大样本时慢一些；'
      + '交叉验证按结局分层分折（glmnet 默认随机分折），小样本下分层更稳。'
      + 'λ 序列的 λ_min 比例：n > 2p 时取 1e-4·λ_max，否则 1e-3（glmnet 用 1e-2）。</p>'
    + '<p><b>三条注意</b>：① 高度相关的指标里 LASSO 只会随机留一个，不代表另一个没意义；'
      + '② 系数为 0 是「在这个 λ 下没进模型」，不等于与结局无关；'
      + '③ 二分类结局很不平衡时（比如 20% vs 80%），deviance 曲线会整体偏高，选 λ 要更看重的是一致性而不是绝对值。</p>'
    + '<p><b>输入要求</b>：首列样本 ID（只作展示），第二列分组/结局（两个水平），其余列必须是数值指标。'
      + '缺测值用该列中位数填补，填了多少会写在状态栏。</p>'
    + '<p><b>出处</b>：Tibshirani R. Regression shrinkage and selection via the lasso. '
      + '<i>JRSS-B</i> 1996, 58(1):267–288；Friedman J, Hastie T, Tibshirani R. Regularization paths for '
      + 'generalized linear models via coordinate descent. <i>J Stat Softw</i> 2010, 33(1):1–22. '
      + 'PMID:20808728。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  function letter(i) { return String.fromCharCode(65 + (i % 26)); }
  function cell(v, head, num) {
    const t = v == null ? '' : String(v);
    return '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;max-width:120px;'
      + 'overflow:hidden;text-overflow:ellipsis;' + (head ? 'font-weight:600;' : '')
      + (num ? 'text-align:right;font-variant-numeric:tabular-nums;' : '') + '" title="'
      + TK.esc(t) + '">' + TK.esc(t) + '</td>';
  }
  function renderGrid() {
    const host = view.querySelector('#ls-grid');
    if (!host) return;
    const rows = S.rows;
    if (!rows || !rows.length) { host.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。</div>'; return; }
    const head = rows[0];
    const nCol = Math.min(head.length, 8);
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
        + (i + 1) + '</th>' + rows[i].slice(0, nCol).map((v) => cell(v, false, true)).join('') + '</tr>';
    }
    host.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 '
      + nRow + ' 行 · ' + (rows.length - 1) + ' 行 × ' + head.length + ' 列</div>';
  }

  /* ---------------- 绘图 ---------------- */
  function paint() {
    if (!S.path || !S.cv) return;
    const st = Object.assign({}, S.style);
    let svg = '';
    if (S.view === 'cv') svg = LASSOF.cvFig(S.path, S.data, S.cv, st);
    else if (S.view === 'table') svg = LASSOF.tableFig(S.path, S.data, S.cv, st);
    else svg = LASSOF.pathFig(S.path, S.data, S.cv, st);
    ui.setPlot(svg);

    const note = view.querySelector('#ls-note');
    if (note) {
      note.textContent = S.view === 'cv' ? '纵轴越小越好；两条虚线是两种选 λ 的口径'
        : (S.view === 'table' ? '系数为原始尺度，0 = 被 L1 惩罚剔除' : '每条线 = 一个指标，离开横轴的位置就是入选的 λ');
    }

    const d = S.data, cv = S.cv, path = S.path;
    const cvmMin = cv.cvm[cv.iMin];
    ui.setChips('<span class="chip">样本 <b>' + d.n + '</b></span>'
      + '<span class="chip">特征 <b>' + d.p + '</b></span>'
      + '<span class="chip ok">λ.min df <b>' + path.df[cv.iMin] + '</b></span>'
      + '<span class="chip">λ.1se df <b>' + path.df[cv.i1se] + '</b></span>'
      + '<span class="chip">deviance <b>' + LASSOF.fmt(cvmMin, 3) + '</b></span>');
    const el = document.getElementById('tk-status');
    if (el && S.statusText) el.textContent = S.statusText + '　|　'
      + (S.view === 'cv' ? '纵轴是 ' + cv.K + ' 折交叉验证的 binomial deviance'
        : (S.view === 'table' ? 'λ.min 与 λ.1se 两套系数并列' : '横轴 log(λ)，从右往左 λ 变大'));
  }

  function setView(v) {
    S.view = v;
    view.querySelectorAll('[data-lv]').forEach((b) => b.classList.toggle('primary', b.dataset.lv === v));
    paint();
  }

  /* ---------------- 运行 ---------------- */
  async function run() {
    if (S.running) return;
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    S.running = true;
    const btns = view.querySelectorAll('.ls-run');
    btns.forEach((b) => { if (!b.dataset.label) b.dataset.label = b.textContent; b.disabled = true; b.textContent = '计算中…'; });
    const t0 = performance.now();
    try {
      const data = LASSO.parse(S.rows);
      S.data = data;
      const nlambda = Math.max(40, Math.min(200, +S.params.nlambda || 100));
      const path = LASSO.fitFull(data, nlambda);
      const K = Math.max(3, Math.min(20, +S.params.folds || 10));
      const cv = LASSO.crossValidate(data, path.lambdas, K, Math.max(1, +S.params.seed || 1));
      S.path = path;
      S.cv = cv;
      S.dirty = false;

      const secs = ((performance.now() - t0) / 1000).toFixed(2);
      S.statusText = data.n + ' 例 × ' + data.p + ' 个指标；结局 ' + data.negLabel + ' / ' + data.posLabel
        + '（' + data.nNeg + ' / ' + data.nPos + '）；' + cv.K + ' 折 CV；'
        + 'λ.min=' + LASSOF.fmt(path.lambdas[cv.iMin], 4) + '（df=' + path.df[cv.iMin] + '，偏差 '
        + LASSOF.fmt(cv.cvm[cv.iMin], 4) + '）；λ.1se=' + LASSOF.fmt(path.lambdas[cv.i1se], 4)
        + '（df=' + path.df[cv.i1se] + '）；用时 ' + secs + 's';
      const extra = [];
      if (data.dropped) extra.push(data.dropped + ' 行结局为空已剔除');
      if (data.imputed.length) extra.push(data.imputed.length + ' 列有缺失，已中位数填补');
      if (extra.length) S.statusText += '；' + extra.join('；');

      const dirty = view.querySelector('#ls-dirty');
      if (dirty) dirty.textContent = '当前参数已生效。换图、改字号/线宽都不会重算。';
      paint();
      setView(S.view);
      Tools.toast('完成：' + data.n + ' 例 × ' + data.p + ' 指标，' + secs + 's');
    } catch (e) {
      console.error(e);
      S.path = null;
      S.cv = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(e.message) + '</div>');
      Tools.toast(e.message, true);
    } finally {
      S.running = false;
      btns.forEach((b) => { b.disabled = false; b.textContent = b.dataset.label || '开始做图'; });
    }
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 12) throw new Error('至少要有表头和 11 行样本');
    S.rows = rows;
    S.name = label;
    const el = view.querySelector('#ls-name');
    if (el) el.value = label;
    const msg = view.querySelector('#ls-dmsg');
    if (msg) {
      const head = rows[0].map((v) => String(v == null ? '' : v).trim());
      msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × ' + head.length
        + ' 列；结局列 <b>' + TK.esc(head[1] || '—') + '</b>，特征 ' + Math.max(0, head.length - 2) + ' 个。';
    }
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/lasso/demo_data.json', { cache: 'no-store' })).json();
      setTable(d.rows, '示例 · 107 例 × 11 指标（二分类）');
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
  view.querySelectorAll('.ls-run').forEach((b) => b.addEventListener('click', run));
  view.querySelector('#ls-pick').addEventListener('click', () => view.querySelector('#ls-drop').click());
  view.querySelector('#ls-demo').addEventListener('click', loadDemo);
  view.querySelectorAll('[data-lv]').forEach((b) => b.addEventListener('click', () => setView(b.dataset.lv)));
  Tools.dropzone(view.querySelector('#ls-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelector('#ls-parse').addEventListener('click', async () => {
    const txt = view.querySelector('#ls-text').value.trim();
    if (!txt) { Tools.toast('先把表粘进来', true); return; }
    try {
      setTable(Tools.parseCsv(txt), '粘贴数据');
      await run();
    } catch (e) { Tools.toast(e.message, true); }
  });

  view.querySelector('#ls-csv').addEventListener('click', () => {
    if (!S.path) { Tools.toast('先做图，再导出', true); return; }
    Tools.download(LASSO.csvOf(S.path, S.data, S.cv), 'LASSO_coef_' + Tools.stamp() + '.csv', 'text/csv');
  });

  view.querySelector('#ls-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    S.params = Object.assign({}, DEFAULTS);
    syncDom();
    if (S.path) paint();
    Tools.toast('已复原默认参数（折数/种子改动要重新点「开始做图」）');
  });
  view.querySelector('#ls-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.lasso', JSON.stringify({ style: S.style, params: S.params }));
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
    if (/^params\./.test(path)) {
      S.dirty = true;
      const el = view.querySelector('#ls-dirty');
      if (el) el.innerHTML = '<b style="color:#b26a00">参数已改，点「开始做图」重算</b>（换图/改样式不需要）';
      return;
    }
    paint();
  });

  ui.onExport(() => 'LASSO_' + S.view + '_' + Tools.stamp());

  /* ---------------- 初始化 ---------------- */
  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.lasso') || 'null');
      if (saved) {
        if (saved.style) S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
