/* SHAP 分析（数据作图卡片）
 *
 * 五个视图共用一份 SHAP 矩阵：换视图、换样本、换特征都不重训模型。
 * 页签按原卡片顺序：参数选择 / 上传数据 / 图形设置 / 说明。
 *
 * 为什么用「模型 + 解释器」而不是只画图
 * ---------------------------------
 * SHAP 值不是从数据直接算出来的，它是"模型对每个样本的预测"分解到特征上的结果。
 * 所以这张卡必须先训练（随机生存森林或 GBDT），再算 SHAP。好处是图上每个数字
 * 都能回溯到恒等式 base + Σφ = f(x)（页面会做自检，不通过就不出图）。
 */
Pages.tool_shap = function (view, it) {
  const PRESET = {
    width: 820, height: 520,
    title: '', subtitle: '', xLabel: '',
    font: 'Arial', titleSize: 15, labelSize: 11, axisSize: 10,
    titleColor: '#1c2230', titleBold: true,
    pointSize: 3.4, alpha: 0.82, topN: 10,
    showLegend: true, barColor: '#E0546E', bg: '#ffffff', barH: 32,
    depFeature: null, depColorBy: 'auto', sampleIdx: 0,
  };
  const DEFAULTS = {
    mode: 'surv', outcome: 'status', time: 'time',
    ntree: 100, minLeaf: 5, maxDepth: 5, seed: 42, tEval: '', includeTime: false,
  };

  const S = {
    rows: null, data: null, model: null, sum: null, R: null,
    view: 'beeswarm', name: '',
    params: Object.assign({}, DEFAULTS),
    style: JSON.parse(JSON.stringify(PRESET)),
    dirty: false, running: false, statusText: '',
  };

  const ui = TK.shell(view, {
    title: it.name || 'SHAP 分析',
    sub: '把模型的预测拆到每个特征上：谁在推高风险、谁在拉低、这一个病人为什么被这样判',
  });

  /* ---------------- 顶部视图切换 ---------------- */
  const stage = view.querySelector('.tk-stage');
  if (stage) {
    const bar = document.createElement('div');
    bar.className = 'tk-row';
    bar.style.cssText = 'gap:6px;padding:0 0 8px;flex:0 0 auto;align-items:center;flex-wrap:wrap';
    bar.innerHTML = ''
      + '<button class="btn sm primary" data-sv="beeswarm">蜂巢图</button>'
      + '<button class="btn sm" data-sv="bar">条形图</button>'
      + '<button class="btn sm" data-sv="dependence">依赖图</button>'
      + '<button class="btn sm" data-sv="waterfall">瀑布力图</button>'
      + '<button class="btn sm" data-sv="force">力图</button>'
      + '<span id="sh-ctx" style="display:flex;gap:6px;align-items:center;margin-left:auto"></span>';
    stage.insertBefore(bar, stage.querySelector('#tk-plot'));
  }

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.mode', label: '模型', type: 'select',
      options: [{ v: 'surv', t: '生存分析随机森林' }, { v: 'xgb', t: 'XGBoost' }],
      tip: '表里同时有「随访时间 + 结局」时选生存随机森林：它用 log-rank 分裂、叶节点放累积风险，'
        + '不会把时间信息浪费掉。只有结局（0/1 或连续）时才选 XGBoost。',
    }, S.params.mode)
    + '<div id="sh-colsel"></div>'
    + TK.field({
      key: 'params.ntree', label: '树的棵数', type: 'number', num: true, min: 20, max: 500, step: 10,
      tip: '50–150 棵足够稳定 SHAP 排序。棵数越多解释越平滑，训练与 SHAP 耗时线性增加。',
    }, S.params.ntree)
    + '<div class="tk-grid2">'
    + TK.field({ key: 'params.minLeaf', label: '最小节点数', type: 'number', num: true, min: 2, max: 50, step: 1 }, S.params.minLeaf)
    + TK.field({ key: 'params.maxDepth', label: '最大深度', type: 'number', num: true, min: 1, max: 8, step: 1 }, S.params.maxDepth)
    + '</div>'
    + TK.field({
      key: 'params.tEval', label: '评估时间点（仅生存）', type: 'number', num: true, step: 1, min: 0,
      ph: '留空=中位数',
      tip: '风险分数 = 到该时间点为止的累积风险 CHF(t)。换 t 会让数值整体平移，'
        + '变量排序基本不变；写论文时把这个时间点写明（如「1 年风险」）。',
    }, S.params.tEval)
    + TK.field({ key: 'params.seed', label: '随机种子', type: 'number', num: true, step: 1 }, S.params.seed)
    + TK.field({
      key: 'params.includeTime', label: '把时间列也当特征', type: 'switch',
      tip: '默认关闭。打开后 time 会进入特征，SHAP 里它会排第一——但那是拿「随访了多久」'
        + '预测「是否死亡」，属于目标泄漏，只能用来复刻原平台那张图，不能写进论文。',
    }, S.params.includeTime)
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary sh-run">开始做图</button>'
    + '<button class="btn sm" id="sh-csv">导出 SHAP 表</button></div>'
    + '<div class="tk-hint" id="sh-dirty" style="margin-top:6px"></div>'
    + '<div class="tk-note" style="margin-top:8px">模型与列名改动需要重训（几百毫秒到几秒）；'
    + '换视图、换样本、换配色只重画，不重算。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="sh-name">文件名</label>'
    + '<input id="sh-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 10px">'
    + '<button class="btn sm primary" id="sh-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="sh-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-drop" id="sh-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">包含所有特征列 + 结局列（+ 时间列）即可</span></div>'
    + '<div id="sh-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="sh-dmsg">首行是列名。缺测的行会被剔除；分类列填字母也能识别。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary sh-run">上传并分析</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN = [0];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: ['Arial', 'Times', 'Georgia', 'SimHei', 'Microsoft YaHei'],
        tip: '整张图统一字体。中文期刊常用 SimHei 或微软雅黑，英文刊用 Arial / Times。',
      }, S.style.font)
      + TK.field({ key: 'style.labelSize', label: '变量名字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.axisSize', label: '坐标字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.axisSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画' }, S.style.title)
      + TK.field({ key: 'style.subtitle', label: '副标题', type: 'text', ph: '留空用自动生成的说明' }, S.style.subtitle)
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 22, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '</div>'
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold))
    + sec('图形设置',
      TK.field({
        key: 'style.topN', label: '显示 top 数量', type: 'number', num: true, min: 3, max: 40, step: 1,
        tip: '蜂巢图/条形图：显示前多少个变量；瀑布图/力图：显示前多少个贡献项，其余合并成一段。',
      }, S.style.topN)
      + TK.field({ key: 'style.pointSize', label: '点大小', type: 'range', min: 1.5, max: 7, step: 0.1 }, S.style.pointSize)
      + TK.field({ key: 'style.alpha', label: '点透明度', type: 'range', min: 0.2, max: 1, step: 0.02 }, S.style.alpha)
      + TK.field({ key: 'style.showLegend', label: '显示图例/色标', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.xLabel', label: 'X 轴标题', type: 'text', ph: '留空用默认' }, S.style.xLabel))
    + sec('图形颜色',
      TK.field({ key: 'style.barColor', label: '条形图颜色', type: 'color' }, S.style.barColor)
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg)
      + '<div class="tk-hint">正贡献固定黄（#F0B429）、负贡献固定紫（#8E2C5B），与 shapviz 的默认一致；'
      + '蜂巢图/依赖图的点色表示特征取值（蓝小 → 红大）。</div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 240 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="sh-preset">参数复原</button>'
    + '<button class="btn sm primary" id="sh-save">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>SHAP 在说什么</b>：它把「这个样本的预测值」拆成「基准值 + 每个特征的贡献」，'
      + '并且<b>严格可加</b>：E[f(x)] + Σφ = f(x)。本页每出一张图都会先校验这个恒等式'
      + '（误差 < 1e-9 才画），所以图上的数字不是近似。</p>'
    + '<p><b>基准值 E[f(x)] 的口径</b>：用每棵树按样本覆盖数加权的根期望相加，'
      + '不是"训练集预测的平均"——bootstrap 之后两者并不相等，混用会让可加性差出好几倍。</p>'
    + '<p><b>五种图怎么选</b>：看变量层面用蜂巢图（影响大小 + 方向 + 是否有双峰）或条形图（排序）；'
      + '看某个变量的形状用依赖图（非线性、阈值效应）；讲单个病例用瀑布力图（从基准走到他的预测）'
      + '或力图（紧凑一屏）。</p>'
    + '<p><b>生存随机森林怎么算的</b>：分裂用 log-rank（两组生存曲线差异），叶节点放 '
      + 'Nelson–Aalen 累积风险 CHF(t)，t 默认取生存时间的中位数。预测值 = 各树叶值的平均，'
      + '解释的就是这个「t 时刻的累积风险」。换 t 数值会整体平移，排序基本不变。</p>'
    + '<p><b>XGBoost 分支的说明</b>：本页实现为平方损失的梯度提升树（输出概率/数值），'
      + '不是官方 binary:logistic 的 log-odds 尺度。变量排序通常一致，但 f(x) 的量纲不同，'
      + '写论文时要说明。指标用 5 折交叉验证的折外预测算，不是训练集自评。</p>'
    + '<p><b>两条容易踩的坑</b>：① 结局接近常数时（如 veteran 里 93% 都是事件），'
      + '二分类分支的信息量很低，AUC 会掉到 0.5 附近甚至更低，这时应该用生存模型；'
      + '② 相关变量之间会互相分摊贡献，一对高度相关的指标可能各自都不大，'
      + '不代表没有临床意义——需要时做条件 SHAP 或分组重算。</p>'
    + '<p><b>数据要求</b>：一张表，包含所有特征列 + 结局列；生存模型另需时间列（正数）。'
      + '结局列：生存模型里 1=事件、0=删失；XGBoost 里 0/1 或连续。分类特征填字母或少量整数都可以。</p>'
    + '<p><b>出处</b>：Lundberg &amp; Lee. A Unified Approach to Interpreting Model Predictions. '
      + '<i>NeurIPS</i> 2017；Lundberg et al. From local explanations to global understanding with '
      + 'explainable AI for trees. <i>Nature Machine Intelligence</i> 2020, 2:56–67. '
      + 'DOI:10.1038/s42256-019-0138-9；Ishwaran et al. Random survival forests. '
      + '<i>Ann Appl Stat</i> 2008, 2(3):841–860. DOI:10.1214/08-AOAS169。</p>'
    + '</div>');

  /* ---------------- 列名选择器 ---------------- */
  function renderColSel() {
    const host = view.querySelector('#sh-colsel');
    if (!host) return;
    const cols = S.rows && S.rows[0] ? S.rows[0].map((v) => String(v == null ? '' : v).trim()).filter(Boolean) : [];
    if (!cols.length) {
      host.innerHTML = '<div class="tk-hint">先载入数据，再选结局列。</div>';
      return;
    }
    const opt = (cur) => cols.map((c) => '<option value="' + TK.esc(c) + '"'
      + (c === cur ? ' selected' : '') + '>' + TK.esc(c) + '</option>').join('');
    host.innerHTML = '<div class="tk-field"><label>结局变量名 <i class="tk-tip" '
      + 'title="生存模型里 1=事件、0=删失；XGBoost 里 0/1 或连续">?</i></label>'
      + '<select class="tk-input" id="sh-outcome">' + opt(S.params.outcome) + '</select></div>'
      + (S.params.mode === 'surv'
        ? '<div class="tk-field"><label>时间变量名 <i class="tk-tip" title="随访时间，必须是正数；'
          + '这一列不会进入特征">?</i></label><select class="tk-input" id="sh-time">' + opt(S.params.time) + '</select></div>'
        : '');
    const o = view.querySelector('#sh-outcome');
    if (o) o.addEventListener('change', () => { S.params.outcome = o.value; markDirty(); });
    const t = view.querySelector('#sh-time');
    if (t) t.addEventListener('change', () => { S.params.time = t.value; markDirty(); });
  }

  function markDirty() {
    S.dirty = true;
    const el = view.querySelector('#sh-dirty');
    if (el) el.innerHTML = '<b style="color:#b26a00">参数已改，点「开始做图」重训</b>（换视图/配色不需要重训）';
  }

  /* ---------------- 表格预览 ---------------- */
  function letter(i) { return String.fromCharCode(65 + (i % 26)); }
  function cell(v, head, num) {
    const t = v == null ? '' : String(v);
    return '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;max-width:130px;'
      + 'overflow:hidden;text-overflow:ellipsis;' + (head ? 'font-weight:600;' : '')
      + (num ? 'text-align:right;font-variant-numeric:tabular-nums;' : '') + '" title="'
      + TK.esc(t) + '">' + TK.esc(t) + '</td>';
  }
  function renderGrid() {
    const host = view.querySelector('#sh-grid');
    if (!host) return;
    const rows = S.rows;
    if (!rows || !rows.length) { host.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。</div>'; return; }
    const head = rows[0];
    const nCol = Math.min(head.length, 8);
    const nRow = Math.min(rows.length - 1, 8);
    let h = '<div style="max-height:190px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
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

  /* ---------------- 绘图上下文 ---------------- */
  function buildR() {
    const m = S.model;
    if (!m || !S.sum) return null;
    const d = m.data;
    const p = d.p;
    const pred = new Float64Array(d.n);
    for (let i = 0; i < d.n; i++) pred[i] = m.predict(i);
    return {
      n: d.n, p, names: d.names, cat: d.cat, levels: d.levels,
      display: d.display, cols: d.cols,
      phi: S.sum.phi, base: S.sum.base, pred,
      order: S.sum.order, meanAbs: S.sum.meanAbs,
      model: m,
    };
  }

  function ctxHtml() {
    if (!S.R) return '';
    if (S.view === 'dependence') {
      const curDep = S.style.depFeature == null ? S.R.order[0] : +S.style.depFeature;
      const opts = S.R.order.map((j) => '<option value="' + j + '"'
        + (curDep === j ? ' selected' : '') + '>' + TK.esc(S.R.names[j]) + '</option>').join('');
      return '<span class="tk-hint" style="margin:0 4px 0 0">看哪个变量</span>'
        + '<select id="sh-depfeature" class="tk-input" style="width:120px;padding:2px 4px">' + opts + '</select>';
    }
    if (S.view === 'waterfall' || S.view === 'force') {
      return '<span class="tk-hint" style="margin:0 4px 0 0">样本 #</span>'
        + '<input id="sh-sample" class="tk-input" type="number" min="1" max="' + S.R.n
        + '" value="' + ((+S.style.sampleIdx || 0) + 1) + '" style="width:72px;padding:2px 6px">'
        + '<span class="tk-hint" style="margin:0">/ ' + S.R.n + '</span>';
    }
    return '<span class="tk-hint" style="margin:0">共 ' + (S.R ? S.R.p : 0) + ' 个特征</span>';
  }

  function paint() {
    if (!S.R) return;
    const st = Object.assign({}, S.style);
    st.sampleIdx = Math.max(0, Math.min(S.R.n - 1, +S.style.sampleIdx || 0));
    /* 没手动选过就落到最重要的特征上：默认给第 0 列（可能是 trt）看起来像"这图没信息" */
    st.depFeature = S.style.depFeature == null ? S.R.order[0]
      : Math.max(0, Math.min(S.R.p - 1, +S.style.depFeature));
    let svg = '';
    if (S.view === 'bar') svg = SHAPF.bar(S.R, st);
    else if (S.view === 'dependence') svg = SHAPF.dependence(S.R, st);
    else if (S.view === 'waterfall') svg = SHAPF.waterfall(S.R, st);
    else if (S.view === 'force') svg = SHAPF.force(S.R, st);
    else svg = SHAPF.beeswarm(S.R, st);
    ui.setPlot(svg);

    const ctx = view.querySelector('#sh-ctx');
    if (ctx) {
      ctx.innerHTML = ctxHtml();
      const df = view.querySelector('#sh-depfeature');
      if (df) df.addEventListener('change', () => { S.style.depFeature = +df.value; paint(); });
      const sp = view.querySelector('#sh-sample');
      if (sp) sp.addEventListener('change', () => {
        const v = Math.max(1, Math.min(S.R.n, Math.floor(+sp.value || 1)));
        S.style.sampleIdx = v - 1;
        paint();
      });
    }

    if (S.view === 'waterfall' || S.view === 'force') {
      const i = st.sampleIdx;
      const f = S.R.pred[i];
      ui.setChips('<span class="chip">样本 <b>#' + (i + 1) + '</b></span>'
        + '<span class="chip">预测 <b>' + SHAPF.fmt(f, 3) + '</b></span>'
        + '<span class="chip">基准 <b>' + SHAPF.fmt(S.R.base, 3) + '</b></span>'
        + '<span class="chip">TOP1 <b>' + TK.esc(S.R.names[S.R.order[0]]) + '</b></span>');
    } else {
      ui.setChips('<span class="chip">样本 <b>' + S.R.n + '</b></span>'
        + '<span class="chip">特征 <b>' + S.R.p + '</b></span>'
        + '<span class="chip ok">' + S.model.metric.label + ' <b>'
        + (isFinite(S.model.metric.value) ? S.model.metric.value.toFixed(3) : '—') + '</b></span>'
        + '<span class="chip">TOP1 <b>' + TK.esc(S.R.names[S.R.order[0]]) + '</b></span>');
    }
  }

  function setView(v) {
    S.view = v;
    /* 平台没有 .btn.on 这个类，激活态用 primary（实心）表示 */
    view.querySelectorAll('[data-sv]').forEach((b) => b.classList.toggle('primary', b.dataset.sv === v));
    const notes = {
      beeswarm: '每个点是一个样本：横向是它对预测的推动，颜色是它自己的取值',
      bar: 'mean|SHAP| 排序，适合放进正文；数值就是平均影响幅度',
      dependence: '横轴是变量取值、纵轴是 SHAP：非线性与阈值效应在这里显形',
      waterfall: '单个样本从基准值一路加到他的预测值，每一段是一个特征',
      force: '紧凑一版瀑布：黄右紫左，f(x) 落在净值处',
    };
    const st = document.getElementById('tk-status');
    if (st && S.model) {
      st.textContent = notes[v] + '　|　' + S.statusText;
    }
    paint();
  }

  /* ---------------- 训练 + 解释 ---------------- */
  function setStatusText(t) {
    S.statusText = t;
    const el = document.getElementById('tk-status');
    if (el) el.textContent = t;
  }

  function progress(note) {
    const el = document.getElementById('tk-plot');
    if (el) {
      el.innerHTML = '<div style="padding:36px 30px">'
        + '<div style="font-size:12.5px;color:#26303f;font-weight:600">' + TK.esc(note) + '</div>'
        + '<div style="height:6px;border-radius:4px;background:#eef1f7;overflow:hidden;margin-top:12px">'
        + '<i style="display:block;height:100%;width:38%;background:#4C72B0;'
        + 'animation:shbp 1.1s ease-in-out infinite alternate"></i></div>'
        + '<style>@keyframes shbp{from{transform:translateX(-40%)}to{transform:translateX(160%)}}</style></div>';
    }
  }

  async function run() {
    if (S.running) return;
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    S.running = true;
    const btns = view.querySelectorAll('.sh-run');
    btns.forEach((b) => {
      if (!b.dataset.label) b.dataset.label = b.textContent;
      b.disabled = true;
      b.textContent = '计算中…';
    });
    const t0 = performance.now();
    try {
      const mode = S.params.mode;
      const data = SHAPM.parse(S.rows, {
        mode, outcome: S.params.outcome, time: S.params.time,
        includeTime: !!S.params.includeTime,
      });
      if (mode === 'surv') {
        const nEvent = Array.from(data.status).reduce((s, v) => s + v, 0);
        if (nEvent < 5) throw new Error('生存模型需要至少 5 个事件（status=1），当前只有 ' + nEvent + ' 个');
      } else if (data.yKind === 'multi') {
        throw new Error('XGBoost 分支只支持二分类或连续结局，当前结局有多个水平，请改用生存模型或把结局整理成 0/1');
      }
      S.data = data;

      progress(mode === 'surv' ? '训练随机生存森林（' + S.params.ntree + ' 棵）…'
        : '训练梯度提升树（' + S.params.ntree + ' 棵）…');
      await new Promise((r) => setTimeout(r, 40));

      const cfg = {
        ntree: Math.max(20, Math.min(500, +S.params.ntree || 100)),
        minLeaf: Math.max(2, +S.params.minLeaf || 5),
        maxDepth: Math.max(1, Math.min(8, +S.params.maxDepth || 5)),
        seed: Math.max(1, +S.params.seed || 42),
        tEval: S.params.tEval === '' ? null : +S.params.tEval,
      };
      const model = mode === 'surv' ? SHAPM.trainRsf(data, cfg) : SHAPM.trainGbdt(data, cfg);
      S.model = model;

      progress('计算 SHAP 值（' + data.n + ' 样本 × ' + data.p + ' 特征 × ' + model.trees.length + ' 棵树）…');
      await new Promise((r) => setTimeout(r, 40));
      const sm = SHAPM.shapMatrix(model);
      const sum = SHAPM.summarize(model, sm);

      /* 可加性自检：不过就不画，免得把错的数交出去 */
      let maxErr = 0;
      for (let i = 0; i < data.n; i++) {
        let s = sum.base;
        for (let j = 0; j < data.p; j++) s += sum.phi[i * data.p + j];
        maxErr = Math.max(maxErr, Math.abs(s - model.predict(i)));
      }
      if (!(maxErr < 1e-6)) throw new Error('内部校验失败：Σφ + base 与模型预测不符（误差 ' + maxErr.toExponential(2) + '）');

      S.sum = sum;
      S.R = buildR();
      S.style.sampleIdx = Math.min(S.style.sampleIdx, data.n - 1);
      if (S.style.depFeature == null) S.style.depFeature = S.R.order[0];
      S.dirty = false;
      const dirty = view.querySelector('#sh-dirty');
      if (dirty) dirty.textContent = '当前参数已生效。换视图、换样本、改配色都不会重训。';

      const secs = ((performance.now() - t0) / 1000).toFixed(2);
      const m = model.metric;
      S.statusText = data.n + ' 样本 × ' + data.p + ' 特征；'
        + (mode === 'surv'
          ? '随机生存森林 ' + model.trees.length + ' 棵，风险时点 t=' + model.tEval
          : 'GBDT ' + model.trees.length + ' 棵，深度 ' + model.maxDepth)
        + '；' + m.label + ' ' + (isFinite(m.value) ? m.value.toFixed(3) : '—')
        + (m.note ? '（' + m.note + '）' : '')
        + '；用时 ' + secs + 's'
        + '；可加性校验 ' + (maxErr < 1e-9 ? '通过' : maxErr.toExponential(1));
      const extra = [];
      if (data.dropped) extra.push(data.dropped + ' 行结局为空已剔除');
      if (data.droppedTime) extra.push(data.droppedTime + ' 行时间非法已剔除');
      if (data.imputed.length) extra.push(data.imputed.length + ' 列有缺失，已中位数填补');
      if (data.includeTime) extra.push('时间列已作为特征（目标泄漏，仅供复刻）');
      if (extra.length) S.statusText += '；' + extra.join('；');

      if (mode === 'xgb' && data.yKind === 'bin') {
        const minor = Math.min(
          Array.from(data.y).filter((v) => v > 0.5).length,
          Array.from(data.y).filter((v) => v <= 0.5).length,
        );
        if (minor <= 15) {
          S.statusText += '；结局极不平衡（少数类仅 ' + minor + ' 例），二分类信息量很低，建议改选生存分析随机森林';
        }
      }
      paint();
      setView(S.view);
      Tools.toast('完成：' + data.n + ' 样本，' + secs + 's');
    } catch (e) {
      console.error(e);
      S.R = null;
      S.sum = null;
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
    if (!rows || rows.length < 8) throw new Error('至少要有表头和 7 行样本');
    S.rows = rows;
    S.name = label;
    const el = view.querySelector('#sh-name');
    if (el) el.value = label;
    const head = rows[0].map((v) => String(v == null ? '' : v).trim());
    /* 自动挑列名：优先 status / 结局，time / 时间 */
    const find = (re) => head.find((h) => re.test(h));
    if (!head.includes(S.params.outcome)) {
      S.params.outcome = find(/^(status|event|outcome|结局|事件|y)$/i) || head[head.length - 1] || '';
    }
    if (!head.includes(S.params.time)) {
      S.params.time = find(/^(time|follow|surv|时间|随访)$/i) || '';
    }
    const msg = view.querySelector('#sh-dmsg');
    if (msg) {
      msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × ' + head.length
        + ' 列。结局列自动认到 <b>' + TK.esc(S.params.outcome || '—') + '</b>'
        + (S.params.mode === 'surv' ? '，时间列 <b>' + TK.esc(S.params.time || '—') + '</b>' : '')
        + '，可在「参数选择」里改。';
    }
    renderGrid();
    renderColSel();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/shap/demo_data.json', { cache: 'no-store' })).json();
      setTable(d.rows, '示例 · veteran 肺癌队列（137 例）');
      S.params.mode = 'surv';
      S.params.outcome = 'status';
      S.params.time = 'time';
      renderColSel();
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
  view.querySelectorAll('.sh-run').forEach((b) => b.addEventListener('click', run));
  view.querySelector('#sh-pick').addEventListener('click', () => view.querySelector('#sh-drop').click());
  view.querySelector('#sh-demo').addEventListener('click', loadDemo);
  view.querySelectorAll('[data-sv]').forEach((b) => b.addEventListener('click', () => setView(b.dataset.sv)));
  Tools.dropzone(view.querySelector('#sh-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelector('#sh-csv').addEventListener('click', () => {
    if (!S.R) { Tools.toast('先做图，再导出', true); return; }
    const R = S.R;
    const head = ['sample'].concat(R.names).concat(['f(x)']);
    const lines = [head.join(',')];
    for (let i = 0; i < R.n; i++) {
      const row = [i + 1];
      for (let j = 0; j < R.p; j++) row.push(R.phi[i * R.p + j].toFixed(6));
      row.push(R.pred[i].toFixed(6));
      lines.push(row.join(','));
    }
    lines.push('');
    lines.push(['feature', 'mean|SHAP|', 'mean(SHAP)', 'type'].join(','));
    R.order.forEach((j) => {
      let s = 0;
      for (let i = 0; i < R.n; i++) s += R.phi[i * R.p + j];
      lines.push([R.names[j], R.meanAbs[j].toFixed(6), (s / R.n).toFixed(6), R.cat[j] ? 'cat' : 'num'].join(','));
    });
    Tools.download(lines.join('\n'), 'SHAP_' + S.view + '_' + Tools.stamp() + '.csv', 'text/csv');
  });

  view.querySelector('#sh-preset').addEventListener('click', () => {
    const keep = { depFeature: S.style.depFeature, sampleIdx: S.style.sampleIdx };
    S.style = Object.assign(JSON.parse(JSON.stringify(PRESET)), keep);
    syncDom();
    paint();
    Tools.toast('已复原图形设置（当前视图的样本/特征选择保留）');
  });
  view.querySelector('#sh-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.shap.style', JSON.stringify(S.style));
      Tools.toast('图形设置已保存（下次打开自动套用）');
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
      markDirty();
      if (path === 'params.mode') renderColSel();
      return;   // 参数改动不自动重训：一次训练可能几秒，不该因为拨了个数字就重来
    }
    paint();
  });

  ui.onExport(() => 'SHAP_' + S.view + '_' + Tools.stamp());

  /* ---------------- 初始化 ---------------- */
  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.shap.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
