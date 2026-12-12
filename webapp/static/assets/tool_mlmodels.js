/* 机器学习模型筛选（科研作图卡片）
 *
 * 两张表：数据一「特征 × 样本」矩阵，数据二「样本 / 分组」。
 * 七个分类器在同一套分层重采样下跑，ROC 叠加 + 指标表两个视图。
 */
Pages.tool_mlmodels = function (view, it) {
  const PRESET = {
    width: 720, height: 560,
    title: '', subtitle: '', xLabel: '',
    font: 'Arial', titleSize: 15, axisSize: 10, labelSize: 11, legendSize: 9.5,
    titleColor: '#1c2230', titleBold: true,
    lineWidth: 1.8, rowH: 24,
    showLegend: true, showDiagonalText: true, showNote: true,
    legendCn: false, aucDigits: 4, legendPos: 'corner', bg: '#ffffff',
  };
  const DEFAULTS = { K: 10, seed: 20261124 };

  const S = {
    t1: null, t2: null, data: null, res: null,
    view: 'roc', tab: '1', name: '',
    params: Object.assign({}, DEFAULTS),
    style: JSON.parse(JSON.stringify(PRESET)),
    running: false, statusText: '', dirty: false,
  };

  const ui = TK.shell(view, {
    title: it.name || '机器学习模型筛选',
    sub: '七个分类器在同一批特征、同一套重采样下比 ROC——差异来自模型，不来自预处理',
  });

  /* ---------------- 视图切换 ---------------- */
  const stage = view.querySelector('.tk-stage');
  if (stage) {
    const bar = document.createElement('div');
    bar.className = 'tk-row';
    bar.style.cssText = 'gap:6px;padding:0 0 8px;flex:0 0 auto;align-items:center;flex-wrap:wrap';
    bar.innerHTML = ''
      + '<button class="btn sm primary" data-mv="roc">图1 · ROC 曲线</button>'
      + '<button class="btn sm" data-mv="table">图2 · 指标表</button>'
      + '<span class="tk-hint" id="mm-note" style="margin:0 0 0 auto"></span>';
    stage.insertBefore(bar, stage.querySelector('#tk-plot'));
  }

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec" style="margin-top:0"><b>参数选择</b></div>'
    + TK.field({
      key: 'params.K', label: '重采样次数', type: 'number', num: true, min: 3, max: 20, step: 1,
      tip: '分层 K 折交叉验证的折数，默认 10。每折都重新训练七个模型，折外概率拼起来算一条 ROC。'
        + '样本 < 30 时建议 5 折，否则每折训练集太小。',
    }, S.params.K)
    + TK.field({ key: 'params.seed', label: '随机种子', type: 'number', num: true, step: 1,
      tip: '决定分折方式。固定种子才能复现同一张图。' }, S.params.seed)
    + '<div class="tk-field"><label for="mm-name">文件名</label>'
    + '<input id="mm-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 10px">'
    + '<button class="btn sm primary" id="mm-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="mm-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-row" style="gap:6px;margin:0 0 6px">'
    + '<button class="btn sm" id="mm-t1">数据一</button>'
    + '<button class="btn sm" id="mm-t2">数据二</button>'
    + '<span class="tk-hint" id="mm-dims" style="margin:0;margin-left:auto"></span></div>'
    + '<div id="mm-pane1">'
    + '  <div class="tk-drop" id="mm-drop1">特征矩阵：首行样本名、首列特征名'
    + '  <br><span style="font-size:11px;color:#8b94a5">每格是表达量/丰度，全数值</span></div>'
    + '  <div id="mm-grid1"></div>'
    + '  <div class="tk-hint" id="mm-msg1">行 = 特征，列 = 样本。</div>'
    + '</div>'
    + '<div id="mm-pane2" style="display:none">'
    + '  <div class="tk-drop" id="mm-drop2">分组表：样本名 / 分组'
    + '  <br><span style="font-size:11px;color:#8b94a5">必须正好两组，且每个样本都有重复</span></div>'
    + '  <div id="mm-grid2"></div>'
    + '  <div class="tk-hint" id="mm-msg2">两列：样本名 / 分组。</div>'
    + '</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary mm-run">开始做图</button>'
    + '<button class="btn sm" id="mm-csv">导出指标表</button></div>'
    + '<div class="tk-hint" id="mm-dirty" style="margin-top:6px"></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN = [0];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.lineWidth', label: '曲线粗细', type: 'range', min: 0.8, max: 3.5, step: 0.1 }, S.style.lineWidth)
      + TK.field({ key: 'style.showDiagonalText', label: '标注随机参考线', type: 'switch' }, S.style.showDiagonalText)
      + TK.field({ key: 'style.showNote', label: '显示脚注', type: 'switch' }, S.style.showNote)
      + TK.field({ key: 'style.rowH', label: '表格行高', type: 'range', min: 18, max: 32, step: 1 }, S.style.rowH))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画' }, S.style.title)
      + TK.field({ key: 'style.subtitle', label: '副标题', type: 'text', ph: '留空不画' }, S.style.subtitle)
      + TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: ['Arial', 'Times', 'Georgia', 'SimHei', 'Microsoft YaHei'],
      }, S.style.font)
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 22, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '</div>'
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xLabel', label: 'X 轴标题', type: 'text', ph: '留空用 1-Specificity(False positive rate)' }, S.style.xLabel)
      + TK.field({ key: 'style.axisSize', label: '坐标字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.axisSize))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 15, step: 0.5 }, S.style.legendSize)
      + TK.field({
        key: 'style.legendCn', label: '图例用中文名', type: 'switch',
        tip: '默认显示 tidymodels 的英文模型名（nearest_neighbor 等），与 R 输出一致；'
          + '中文期刊可以切成中文名。',
      }, S.style.legendCn)
      + TK.field({
        key: 'style.aucDigits', label: 'AUC 小数位', type: 'select',
        options: [{ v: 3, t: '3 位' }, { v: 4, t: '4 位' }],
      }, S.style.aucDigits))
    + sec('图形颜色',
      TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg)
      + '<div class="tk-hint">七个模型的颜色固定（与 tidymodels 默认配色一致），避免同一份数据'
      + '换张图就换了颜色、读者对不上号。</div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="mm-preset">参数复原</button>'
    + '<button class="btn sm primary" id="mm-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图在比什么</b>：七个分类器用<b>同一批特征、同一套分折、同一份标准化</b>去分两组。'
      + '差异只来自模型本身，不来自预处理——这正是"模型筛选"该有的对照。</p>'
    + '<p><b>重采样怎么做的</b>：分层 K 折（默认 10 折），每折用训练部分拟合、留出部分预测概率，'
      + '最后把所有折外概率拼成一条 ROC。这样每个样本都恰好被预测过一次，曲线不会因为某次划分的好坏而偏。</p>'
    + '<p><b>AUC 怎么读</b>：随机抽一个正类和一个负类，模型给正类更高分的概率。0.5 = 瞎猜，'
      + '0.7–0.8 可用，0.85 以上通常算好。ROC 越贴左上角，同一阈值下敏感度和特异度都越高。</p>'
    + '<p><b>两个阈值的口径</b>：指标表里的敏感度/特异度取 <b>Youden 指数</b>'
      + '（敏感度+特异度−1 最大）对应的阈值，即离左上角最近的工作点；'
      + '准确率按固定 0.5 阈值算。两者口径不同，正文里写清楚，别混着引用。</p>'
    + '<p><b>七个模型各自的坑</b>：K 近邻在高维（本例 p=100、n=38/折）下距离会被稀释，通常最差；'
      + '高斯朴素贝叶斯假设特征独立，代谢组数据几乎不成立；决策树方差大、单棵不稳；'
      + '线性 SVM 与逻辑回归在 p 接近甚至超过 n 时容易"碰巧线性可分"，AUC 会虚高——'
      + '要看多次重采样的波动，而不是单次 AUC 的绝对值。</p>'
    + '<p><b>与 R/tidymodels 的差异</b>：本页七个模型都是原生实现（CART + bootstrap + Pegasos + IRLS 等），'
      + '超参数固定成常用值（KNN k=5、RF 60 棵、GBDT 100 轮 lr=0.1、SVM 线性核），'
      + '不是调参后的最优结果。数值会与 R 的 tidymodels 有出入，但相对排序通常一致。</p>'
    + '<p><b>数据要求</b>：数据一是「特征 × 样本」宽表（首列特征名、首行样本名，全数值）；'
      + '数据二是「样本名 / 分组」两列，正好两组。两表样本名必须完全一致（大小写、空格都算）。'
      + '缺失值用该列中位数补，补了多少写在状态栏。</p>'
    + '<p><b>出处</b>：Kuhn M, Wickham H. <i>Tidymodels</i>: a collection of packages for modeling and '
      + 'machine learning using tidyverse principles. 2020；'
      + 'Robin X, et al. pROC: an open-source package for R and S+ to analyze and compare ROC curves. '
      + '<i>BMC Bioinformatics</i> 2011, 12:77. PMID:21414208。</p>'
    + '</div>');

  /* ---------------- 预览表 ---------------- */
  function letter(i) { return String.fromCharCode(65 + (i % 26)); }
  function cell(v, head, num) {
    const t = v == null ? '' : String(v);
    return '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;max-width:120px;'
      + 'overflow:hidden;text-overflow:ellipsis;' + (head ? 'font-weight:600;' : '')
      + (num ? 'text-align:right;font-variant-numeric:tabular-nums;' : '') + '" title="'
      + TK.esc(t) + '">' + TK.esc(t) + '</td>';
  }
  function gridOf(rows, nColMax, nRowMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(Math.max.apply(null, rows.map((r) => r.length)), nColMax);
    const nRow = Math.min(rows.length - 1, nRowMax || 8);
    let h = '<div style="max-height:180px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px;margin-top:8px">'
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
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 '
      + nRow + ' 行。</div>';
  }
  function renderGrid() {
    const dims = view.querySelector('#mm-dims');
    if (S.tab === '1') {
      const el = view.querySelector('#mm-grid1');
      if (el) el.innerHTML = gridOf(S.t1, 6, 8);
      if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 特征 × ' + (Math.max(0, S.t1[0].length) - 1) + ' 样本' : '未载入';
    } else {
      const el = view.querySelector('#mm-grid2');
      if (el) el.innerHTML = gridOf(S.t2, 2, 12);
      if (dims) dims.textContent = S.t2 ? (S.t2.length - 1) + ' 行' : '未载入';
    }
    view.querySelector('#mm-t1').classList.toggle('primary', S.tab === '1');
    view.querySelector('#mm-t2').classList.toggle('primary', S.tab === '2');
    view.querySelector('#mm-pane1').style.display = S.tab === '1' ? '' : 'none';
    view.querySelector('#mm-pane2').style.display = S.tab === '2' ? '' : 'none';
  }
  function setTab(k) { S.tab = k; renderGrid(); }

  function setT1(rows, label) {
    S.t1 = rows;
    if (label) {
      S.name = label;
      const el = view.querySelector('#mm-name');
      if (el) el.value = label;
    }
    const msg = view.querySelector('#mm-msg1');
    if (msg) {
      msg.innerHTML = '特征矩阵：<b>' + (rows.length - 1) + '</b> 个特征 × <b>'
        + (Math.max(0, rows[0].length) - 1) + '</b> 个样本。';
    }
    renderGrid();
  }
  function setT2(rows, label) {
    S.t2 = rows;
    const msg = view.querySelector('#mm-msg2');
    if (msg) {
      const g = {};
      for (let i = 1; i < rows.length; i++) {
        const k = String(rows[i][1] == null ? '' : rows[i][1]).trim();
        if (k) g[k] = (g[k] || 0) + 1;
      }
      msg.innerHTML = '分组表：<b>' + (rows.length - 1) + '</b> 行'
        + (label ? '（' + TK.esc(label) + '）' : '') + '；'
        + Object.keys(g).map((k) => TK.esc(k) + ' ' + g[k]).join('、');
    }
    renderGrid();
  }

  /* ---------------- 绘图 ---------------- */
  function paint() {
    if (!S.res) return;
    const st = Object.assign({}, S.style);
    st.aucDigits = +S.style.aucDigits || 4;
    const svg = S.view === 'table'
      ? MLMF.tableFig(S.res, S.data, st)
      : MLMF.rocFig(S.res, S.data, st);
    ui.setPlot(svg);

    const note = view.querySelector('#mm-note');
    if (note) note.textContent = S.view === 'table'
      ? '按 AUC 降序，绿色是最优模型'
      : '曲线越贴左上角越好；对角线是随机水平';

    const best = S.res.rows[0];
    ui.setChips('<span class="chip">样本 <b>' + S.data.n + '</b></span>'
      + '<span class="chip">特征 <b>' + S.data.p + '</b></span>'
      + '<span class="chip">模型 <b>' + S.res.rows.length + '</b></span>'
      + '<span class="chip ok">最佳 <b>' + TK.esc(best ? best.label : '—')
      + ' ' + (best ? best.auc.toFixed(3) : '') + '</b></span>'
      + '<span class="chip">' + S.res.K + ' 折</span>');
    const el = document.getElementById('tk-status');
    if (el && S.statusText) el.textContent = S.statusText;
  }

  function setView(v) {
    S.view = v;
    view.querySelectorAll('[data-mv]').forEach((b) => b.classList.toggle('primary', b.dataset.mv === v));
    paint();
  }

  /* ---------------- 运行 ---------------- */
  async function run() {
    if (S.running) return;
    if (!S.t1) { Tools.toast('先载入数据一（特征矩阵）', true); return; }
    if (!S.t2) { Tools.toast('还要一张分组表（数据二）', true); setTab('2'); return; }
    S.running = true;
    const btns = view.querySelectorAll('.mm-run');
    btns.forEach((b) => { if (!b.dataset.label) b.dataset.label = b.textContent; b.disabled = true; b.textContent = '训练中…'; });
    const t0 = performance.now();
    const plot = document.getElementById('tk-plot');
    if (plot) {
      plot.innerHTML = '<div style="padding:36px 30px"><div style="font-size:12.5px;color:#26303f;'
        + 'font-weight:600">正在训练七个模型…</div>'
        + '<div style="height:6px;border-radius:4px;background:#eef1f7;overflow:hidden;margin-top:12px">'
        + '<i style="display:block;height:100%;width:32%;background:#4C72B0;'
        + 'animation:mmbp 1.1s ease-in-out infinite alternate"></i></div>'
        + '<style>@keyframes mmbp{from{transform:translateX(-40%)}to{transform:translateX(220%)}}</style>'
        + '<div class="tk-hint" id="mm-prog" style="margin-top:8px"></div></div>';
    }
    await new Promise((r) => setTimeout(r, 40));
    try {
      const data = MLMS.parse(S.t1, S.t2);
      S.data = data;
      const K = Math.max(3, Math.min(20, +S.params.K || 10));
      const res = MLMS.run(data, { K, seed: Math.max(1, +S.params.seed || 1) }, (i, total, id) => {
        const el = document.getElementById('mm-prog');
        if (el) el.textContent = '已完成 ' + i + '/' + total + '：' + id;
      });
      if (!res.rows.length) throw new Error('七个模型都没跑出结果，检查数据里是否有常数行或全 0 列');
      S.res = res;
      S.dirty = false;

      const secs = ((performance.now() - t0) / 1000).toFixed(2);
      const best = res.rows[0], worst = res.rows[res.rows.length - 1];
      S.statusText = data.n + ' 样本（' + data.levels[0] + ' ' + data.nNeg + ' / ' + data.levels[1] + ' ' + data.nPos
        + '）× ' + data.p + ' 特征；' + res.K + ' 折分层交叉验证；'
        + 'AUC 最高 ' + best.label + ' ' + best.auc.toFixed(3) + '，最低 ' + worst.label + ' ' + worst.auc.toFixed(3)
        + '；用时 ' + secs + 's';
      const extra = [];
      if (data.droppedMissing) extra.push(data.droppedMissing + ' 个样本在分组表里找不到，已剔除');
      if (data.imputed.length) extra.push(data.imputed.length + ' 个特征有缺失，已中位数补');
      if (res.errors.length) extra.push(res.errors.length + ' 个模型训练失败：'
        + res.errors.map((e) => e.id).join('/'));
      if (extra.length) S.statusText += '；' + extra.join('；');

      const dirty = view.querySelector('#mm-dirty');
      if (dirty) dirty.textContent = '当前结果已生效。换图、改字号/线宽都不会重算。';
      paint();
      setView(S.view);
      Tools.toast('完成：7 个模型，' + secs + 's');
    } catch (e) {
      console.error(e);
      S.res = null;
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
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/mlmodels/demo_data.json', { cache: 'no-store' })).json();
      setT1(d.rows, '示例 · 100 特征 × 41 样本');
      setT2(d.groups, '示例 · 分组表');
      await run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file, 0);
      if (!rows || rows.length < 2) throw new Error('文件是空的');
      const wide = Math.max.apply(null, rows.map((r) => r.length));
      const twoCol = wide <= 2;
      if (twoCol) {
        setT2(rows, file.name);
        S.dirty = true;
        Tools.toast('按分组表载入（两列）');
        if (S.t1) await run();
        return;
      }
      setT1(rows, file.name);
      /* 同一个 xlsx 里第二张工作表是两列时，直接当分组表 */
      let second = null;
      try {
        const r2 = await XLSXRead(file, 1);
        if (r2 && r2.length > 1 && Math.max.apply(null, r2.map((r) => r.length)) <= 2) second = r2;
      } catch (e) { /* 单表文件 */ }
      setTab('1');
      if (second) {
        setT2(second, file.name + '（第 2 张表）');
        await run();
      } else {
        Tools.toast('特征矩阵已载入，再选分组表（数据二）');
      }
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#mm-t1').addEventListener('click', () => setTab('1'));
  view.querySelector('#mm-t2').addEventListener('click', () => setTab('2'));
  view.querySelectorAll('.mm-run').forEach((b) => b.addEventListener('click', run));
  view.querySelectorAll('[data-mv]').forEach((b) => b.addEventListener('click', () => setView(b.dataset.mv)));
  view.querySelector('#mm-pick').addEventListener('click', () => view.querySelector('#mm-drop1').click());
  view.querySelector('#mm-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#mm-drop1'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.dropzone(view.querySelector('#mm-drop2'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelector('#mm-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先做图，再导出', true); return; }
    Tools.download(MLMS.csvOf(S.res, S.data), 'ML_models_' + Tools.stamp() + '.csv', 'text/csv');
  });

  view.querySelector('#mm-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    paint();
    Tools.toast('已复原图形默认值');
  });
  view.querySelector('#mm-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.mlmodels', JSON.stringify({ style: S.style, params: S.params }));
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
      const el = view.querySelector('#mm-dirty');
      if (el) el.innerHTML = '<b style="color:#b26a00">参数已改，点「开始做图」重算</b>（换图/改样式不需要）';
      return;
    }
    paint();
  });

  ui.onExport(() => 'ML_models_' + S.view + '_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.mlmodels') || 'null');
      if (saved) {
        if (saved.style) S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
