/* 随机森林（页面版）：袋外误差曲线 + 重要性点棒图 + 重要性表
 *
 * 三张视图（图一 组合 / 图二 重要性 / 图三 表）共用一次训练结果，
 * 改 ntree 要重新训练，改 topN 只重画。
 */
Pages.tool_rf = function (view, it) {
  const S = {
    rows: null, data: null, model: null,
    view: 'panel',
    params: { ntree: 500, topN: 30, seed: 42, mtry: 0 },
    style: Object.assign({}, RF.DEFAULT_STYLE),
    lastSvg: '',
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '训练随机森林：袋外误差随树数收敛，MeanDecreaseGini 排序变量重要性',
  });

  /* ---------------- 视图切换条：图一 / 图二 / 图三 ---------------- */
  const stage = view.querySelector('.tk-stage');
  if (stage) {
    const bar = document.createElement('div');
    bar.className = 'tk-row';
    bar.style.cssText = 'gap:6px;padding:0 0 8px;flex:0 0 auto;align-items:center';
    bar.innerHTML = '<button class="btn sm on" data-rv="panel">图一 · 组合</button>'
      + '<button class="btn sm" data-rv="imp">图二 · 重要性</button>'
      + '<button class="btn sm" data-rv="table">图三 · 表格</button>'
      + '<span class="tk-hint" id="rf-view-note" style="margin:0 0 0 6px"></span>';
    stage.insertBefore(bar, stage.querySelector('#tk-plot'));
  }

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.ntree', label: '构成森林的随机树数量', type: 'number', num: true,
      step: 50, min: 50, max: 2000,
      tip: '默认 500。数量越多 OOB 误差估计越稳、重要性排序越不容易抖，但耗时线性增长。'
        + '先看「图三」里前 300 棵是否已经收敛——曲线走平再加就是浪费。',
    }, S.params.ntree)
    + TK.field({
      key: 'params.topN', label: '显示 top 数量', type: 'number', num: true, step: 5, min: 3, max: 200,
      tip: '图二与表格里展示前多少个变量（按 MeanDecreaseGini 降序）。',
    }, S.params.topN)
    + TK.field({
      key: 'params.mtry', label: '每次分裂的候选变量数', type: 'number', num: true, step: 1, min: 0,
      tip: '0 = 自动取 floor(√p)（R 的默认）。调小更随机、相关性高的变量才都有机会入选；'
        + '调大到 p 就退化成装袋（bagging），变量之间的重要性区分度会下降。',
    }, S.params.mtry)
    + TK.field({
      key: 'params.seed', label: '随机种子', type: 'number', num: true, step: 1,
      tip: '固定种子才能复现同一片森林。换种子重要性会小幅变动，'
        + '要看变量排序是否稳，改几个种子各跑一次。',
    }, S.params.seed)
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="rf-run">开始做图</button>'
    + '<button class="btn sm" id="rf-csv">导出重要性表</button></div>'
    + '<div class="tk-hint" id="rf-msg">改「树数量」要重新点「开始做图」；只改 top 数量会即时重画。'
    + '浏览器里真跑，500 棵树在 iris 规模下不到 1 秒；样本上万时会慢，训练中可看状态栏进度。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="rf-name">文件名</label>'
    + '<input id="rf-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="rf-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="rf-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-drop" id="rf-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第一列分组（y），其余列指标（x）</span></div>'
    + '<div id="rf-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="rf-dmsg">数据一：首行是列名，第一列为分组 ID，其余为指标。'
    + '含缺失值的行会被整行剔除（本卡不做缺失填补）。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="rf-run2">上传并训练</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.lineWidth', label: '折线粗细', type: 'range', min: 0.4, max: 3, step: 0.1 }, S.style.lineWidth)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
      + TK.field({
        key: 'style.baseLine', label: '零基线虚线', type: 'switch',
        tip: '在 y=0 画一条浅蓝虚线。误差不可能为负，这条线主要用来对齐「完全分对」的那条水平线。',
      }, S.style.baseLine)
      + TK.field({ key: 'style.lolliDot', label: '点大小', type: 'range', min: 1.5, max: 10, step: 0.5 }, S.style.lolliDot)
      + TK.field({ key: 'style.lolliLineWidth', label: '棒粗细', type: 'range', min: 0.4, max: 3, step: 0.1 }, S.style.lolliLineWidth)
      + TK.field({
        key: 'style.lolliValueLabel', label: '显示重要性数值', type: 'switch',
        tip: '在点右侧标出 Gini 值。变量多时文字会挤，建议只在 top 10 以内打开。',
      }, S.style.lolliValueLabel)
      + TK.field({ key: 'style.tableSize', label: '表格字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.tableSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: 'OOB 图标题', type: 'text', ph: '留空则不画' }, S.style.title)
      + TK.field({ key: 'style.subTitle', label: '重要性图标题', type: 'text', ph: '留空则不画' }, S.style.subTitle)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '字体颜色', type: 'color' }, S.style.titleColor))
    + sec('X轴设置',
      TK.field({ key: 'style.xTitle', label: 'OOB 图 X 轴标题', type: 'text' }, S.style.xTitle)
      + TK.field({ key: 'style.xTitle2', label: '重要性图 X 轴标题', type: 'text' }, S.style.xTitle2)
      + TK.field({ key: 'style.axisSize', label: '坐标字号', type: 'range', min: 5, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.lolliLabelSize', label: '变量名字号', type: 'range', min: 5, max: 16, step: 0.5 }, S.style.lolliLabelSize))
    + sec('Y轴设置',
      TK.field({ key: 'style.yTitle', label: 'OOB 图 Y 轴标题', type: 'text' }, S.style.yTitle)
      + TK.field({ key: 'style.axisColor', label: '坐标轴颜色', type: 'color' }, S.style.axisColor)
      + TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽（图一组合）', type: 'number', num: true, step: 20, min: 500 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 220 }, S.style.height)
      + TK.field({ key: 'style.panelGap', label: '两图间距', type: 'range', min: 10, max: 120, step: 5 }, S.style.panelGap))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="rf-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="rf-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张卡片做了什么</b>：在浏览器里真训一片随机森林——bootstrap 有放回抽样、'
    + '每次分裂随机取 floor(√p) 个变量、按 Gini 不纯度下降选切点、树完全生长。'
    + '然后出两张图：左图是袋外（OOB）误差随树数的收敛曲线，右图是变量重要性排序。</p>'
    + '<p><b>为什么不用交叉验证</b>：每棵树训练时约有 37% 的样本没被抽到（OOB 样本），'
    + '用这些「没见过」的样本给树投票，就得到一个几乎无偏的误差估计。'
    + '所以随机森林可以在训练过程中自我评估，这也是它敢在小样本上用的原因。</p>'
    + '<p><b>两种重要性不一样</b>：'
    + '<b>MeanDecreaseGini</b> 是「这个变量在所有树里一共带来多少不纯度下降」，只反映它分裂得好不好，'
    + '对相关性高的变量会低估（两个强相关变量，谁先被选中谁分高）；'
    + '<b>MeanDecreaseAccuracy</b> 是把该变量的取值随机打乱后 OOB 准确率掉多少，更贴近「预测贡献」，'
    + '但受变量间相关影响更敏感。本卡默认按 Gini 排序（与原平台一致），表格里两列都给。</p>'
    + '<p><b>树数量怎么定</b>：看图一左图的 OOB 曲线——曲线走平就够，本例 300 棵左右已稳定，'
    + '取 500 是留余量。树越多不会过拟合（随机森林对 ntree 不敏感），只是耗时增加。</p>'
    + '<p><b>可以报什么、不能报什么</b>：重要性排序可以用来说明「哪些变量对区分这两组贡献大」，'
    + '但它是<b>预测性</b>证据，不是因果、也不是差异检验——'
    + '「重要」不等于「组间有显著差异」，要 p 值请用差异分析或 PERMANOVA 卡片。'
    + '另外样本量小（每组 &lt;10）时排序不稳定，换几个随机种子看看是否一致再下结论。</p>'
    + '<p><b>缺失与类型</b>：含缺失的整行会被剔除（本卡不做填补）；分组列按字符串当分类，'
    + '三分类以上会输出多条错误率曲线。指标列必须能转成数值，否则该行剔除。</p>'
    + '<p><b>OOB 曲线为什么会锯齿</b>：误差是「用前 t 棵树的投票」算的，每当有树把某个边界样本'
    + '从错投到对，曲线就掉一格——这是正常的，不是模型不稳。看趋势不看毛刺。</p>'
    + '<p><b>方法学出处</b>：Breiman L. Random Forests. <i>Mach Learn</i> 2001;45:5–32；'
    + 'R 包 randomForest 的 importance 口径（Gini 与置换两种）。</p>'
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
    const el = view.querySelector('#rf-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。点「示例数据」或把表拖进来。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 6);
    let h = '<div style="max-height:230px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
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

  /* ---------------- 训练与出图 ---------------- */
  function setView(v) {
    S.view = v;
    view.querySelectorAll('[data-rv]').forEach((b) => b.classList.toggle('on', b.dataset.rv === v));
    if (S.model) paint();
  }

  /* 画布跟绘图区同宽：CSS 会把 svg 拉到 100%，若原始宽度小于容器，
   * 整图被放大后文字发虚；大于容器则被缩小、字号发糊。1:1 最稳。 */
  let fitted = false;
  function fitCanvas() {
    if (fitted) return;
    const host = view.querySelector('#tk-plot');
    const w = Math.floor(host ? host.clientWidth : 0);
    if (w < 360) return;
    fitted = true;
    S.style.width = Math.min(1100, w);
    S.style.height = Math.max(260, Math.round(S.style.width * 0.47));
    ['width', 'height'].forEach((k) => {
      const el = view.querySelector('#f_style_' + k);
      if (el) el.value = S.style[k];
    });
  }

  function paint() {
    const m = S.model;
    if (!m) return;
    fitCanvas();
    const st = Object.assign({}, S.style);
    let svg = '';
    if (S.view === 'table') {
      svg = RF.renderTable(m, st, S.params.topN);
    } else if (S.view === 'imp') {
      svg = RF.renderImp(m, st, st.width, Math.round(st.height * 0.92), S.params.topN);
    } else {
      svg = RF.renderPanel(m, st, S.params.topN, 'both');
    }
    S.lastSvg = svg;
    ui.setPlot(svg);
    const note = view.querySelector('#rf-view-note');
    if (note) {
      note.textContent = S.view === 'table' ? '按 MeanDecreaseGini 降序，导出即可当补充材料'
        : (S.view === 'imp' ? '只画重要性，画布更宽，适合单独成图' : '左 OOB、右重要性，与平台原图版式一致');
    }
    ui.setChips('<span class="chip ok">样本 <b>' + m.data.n + '</b></span>'
      + '<span class="chip">变量 <b>' + m.data.p + '</b></span>'
      + '<span class="chip">分组 <b>' + m.levels.length + '</b></span>'
      + '<span class="chip">树 <b>' + m.ntree + '</b></span>'
      + '<span class="chip">mtry <b>' + m.mtry + '</b></span>'
      + '<span class="chip">OOB <b>' + (m.oobErr * 100).toFixed(2) + '%</b></span>');
    let correct = 0, total = 0;
    m.confusion.forEach((row, i) => row.forEach((v, j) => { total += v; if (i === j) correct += v; }));
    ui.setStatus('OOB 误分率 ' + (m.oobErr * 100).toFixed(2) + '%（' + (total - correct) + '/' + total
      + '）；mtry = ' + m.mtry + '，nodesize = ' + m.nodesize + '，seed = ' + m.seed
      + '；重要性按 MeanDecreaseGini 排序');
  }

  function run() {
    if (!S.data) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    const ntree = Math.max(10, Math.min(2000, Math.floor(Number(S.params.ntree) || 500)));
    S.params.ntree = ntree;
    const el = view.querySelector('#rf-run');
    if (el) { el.disabled = true; el.textContent = '训练中…'; }
    ui.setStatus('训练中：0 / ' + ntree + ' 棵树');
    const t0 = performance.now();
    RF.train(S.data, S.params, (f, t) => {
      if (t % 100 === 0) ui.setStatus('训练中：' + t + ' / ' + ntree + ' 棵树');
    }).then((m) => {
      S.model = m;
      if (el) { el.disabled = false; el.textContent = '开始做图'; }
      paint();
      Tools.toast('训练完成：' + m.ntree + ' 棵树，OOB ' + (m.oobErr * 100).toFixed(2)
        + '%，耗时 ' + Math.round(performance.now() - t0) + ' ms');
    }).catch((err) => {
      console.error(err);
      if (el) { el.disabled = false; el.textContent = '开始做图'; }
      Tools.toast('训练失败：' + err.message, true);
    });
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 3) throw new Error('至少要有表头和两行样本');
    S.rows = rows;
    S.data = RF.parse(rows);
    const nameEl = view.querySelector('#rf-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#rf-dmsg').innerHTML = '<b>' + TK.esc(label) + '</b>：'
      + S.data.n + ' 个样本 × ' + S.data.p + ' 个指标，' + S.data.levels.length + ' 个分组（'
      + S.data.levels.join(' / ') + '）'
      + (S.data.dropped ? '；剔除 ' + S.data.dropped + ' 行（缺失或非数值）' : '');
    renderGrid();
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/rf/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（iris：150 样本 × 4 指标 × 3 类）');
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
  view.querySelector('#rf-pick').addEventListener('click', () => view.querySelector('#rf-drop').click());
  view.querySelector('#rf-demo').addEventListener('click', loadDemo);
  view.querySelector('#rf-run').addEventListener('click', run);
  view.querySelector('#rf-run2').addEventListener('click', run);
  view.querySelector('#rf-csv').addEventListener('click', () => {
    if (!S.model) { Tools.toast('先训练', true); return; }
    Tools.download(RF.toCsv(S.model), 'rf_importance_' + Tools.stamp() + '.csv');
  });
  view.querySelectorAll('[data-rv]').forEach((b) => {
    b.addEventListener('click', () => setView(b.dataset.rv));
  });
  view.querySelector('#rf-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, RF.DEFAULT_STYLE);
    S.params = { ntree: 500, topN: 30, seed: 42, mtry: 0 };
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    fitted = false;
    if (S.model) paint();
    Tools.toast('已复原默认参数（树数量改动需重新训练）');
  });
  view.querySelector('#rf-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.rf', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  Tools.dropzone(view.querySelector('#rf-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    /* 树数量必须重训，top 数量只影响画多少行 */
    if (path === 'params.ntree' || path === 'params.seed' || path === 'params.mtry') return;
    if (S.model) paint();
  });

  ui.onExport(() => 'rf_' + S.view + '_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.rf') || 'null');
      if (saved) {
        if (saved.style) S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        view.querySelectorAll('[data-bind]').forEach((el) => {
          const v = TK.getPath(S, el.dataset.bind);
          if (el.type === 'checkbox') el.checked = !!v;
          else if (v != null) el.value = v;
        });
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
