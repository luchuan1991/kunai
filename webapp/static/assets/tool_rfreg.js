/* 随机森林（回归）（科研作图卡片）
 *
 * 一次训练两个视图共用：交叉验证特征重要性、预测 vs 实际 R² 散点。
 * 改配色/字号只重画；改模型参数点「下一步」才重训。
 */
Pages.tool_rfreg = function (view, it) {
  const PRESET = {
    width: 720, height: 500,
    title: '', subtitle: '',
    font: 'Arial', axisSize: 10, titleSize: 15, titleColor: '#1c2230', titleBold: true,
    showTitle: true, showValue: true, showNote: true, clip: true, flip: false,
    barColor: '#F0437B', barAlpha: 0.92,
    pointColor: '#F2A65A', pointSize: 4.4, pointAlpha: 0.86, lineColor: '#1c2230',
    showR2: true, r2Size: 14,
    bg: '#ffffff',
  };

  const S = {
    rows: null, data: null, res: null, name: '',
    view: 'imp',
    params: {
      folds: 10, ntree: 100, seed: 1234, mtry: 0, minLeaf: 5, nperm: 5,
    },
    style: JSON.parse(JSON.stringify(PRESET)),
    running: false, statusText: '',
  };

  const ui = TK.shell(view, {
    title: it.name || '随机森林（回归）',
    sub: '每棵树 bootstrap 抽样本、节点随机抽特征；重要性用折外置换算，误差线是折间 SD',
  });

  /* ---------------- 视图切换 ---------------- */
  const stage = view.querySelector('.tk-stage');
  if (stage) {
    const bar = document.createElement('div');
    bar.className = 'tk-row';
    bar.style.cssText = 'gap:6px;padding:0 0 8px;flex:0 0 auto;align-items:center;flex-wrap:wrap';
    bar.innerHTML = ''
      + '<button class="btn sm primary" data-rv="imp">图1 · 交叉验证特征重要性</button>'
      + '<button class="btn sm" data-rv="scatter">图2 · 模型预测 R² 散点图</button>'
      + '<span class="tk-hint" id="rf-note" style="margin:0 0 0 auto"></span>';
    stage.insertBefore(bar, stage.querySelector('#tk-plot'));
  }

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.folds', label: '交叉验证组数', type: 'number', num: true, min: 2, max: 20, step: 1,
      tip: 'K 折交叉验证。每折训练一森林、在袋外样本上算置换重要性，折间给均值 ± SD。'
        + '折数越多误差线越稳，但耗时线性增加。',
    }, S.params.folds)
    + TK.field({
      key: 'params.ntree', label: '决策树数量', type: 'number', num: true, min: 20, max: 1000, step: 10,
      tip: '森林里多少棵树。100 是 R randomForest 的默认值，再多收益很小。',
    }, S.params.ntree)
    + TK.field({
      key: 'params.seed', label: '随机数种子', type: 'number', num: true, min: 1, step: 1,
      tip: 'bootstrap 抽样、节点选特征、分折都用它，同一种子结果可复现。',
    }, S.params.seed)
    + '<div class="tk-hint" style="margin:6px 0 2px"><b>高级参数</b></div>'
    + TK.field({
      key: 'params.mtry', label: '每次分裂抽几个特征（0 = 自动 p/3）', type: 'number', num: true, min: 0, max: 50, step: 1,
      tip: '随机森林的"随机"就在这儿。回归默认 p/3（R 的 randomForest 也是这么定的）。',
    }, S.params.mtry)
    + TK.field({
      key: 'params.minLeaf', label: '叶节点最小样本数', type: 'number', num: true, min: 1, max: 50, step: 1,
      tip: 'R 的 nodesize 默认 5。调大能让树更平滑、OOB 误差更稳定。',
    }, S.params.minLeaf)
    + TK.field({
      key: 'params.nperm', label: '每折置换重复次数', type: 'number', num: true, min: 1, max: 30, step: 1,
      tip: '同一折里把某个特征打乱重复几次、取平均，降低置换随机性。5 次够用。',
    }, S.params.nperm)
    + '<div class="tk-row" style="margin-top:10px"><button class="btn sm primary rf-run" id="rf-next">下一步</button></div>'
    + '<div class="tk-hint" id="rf-param-hint" style="margin-top:6px"></div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="rf-name">文件名</label>'
    + '<input id="rf-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 10px">'
    + '<button class="btn sm primary" id="rf-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="rf-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-drop" id="rf-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列连续结局，其余列指标</span></div>'
    + '<textarea class="tk-input tk-area" id="rf-text" spellcheck="false" style="height:86px;margin-top:8px" '
    + 'placeholder="或直接粘贴：Tab / 逗号分隔，第一行是列名"></textarea>'
    + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="rf-parse">解析粘贴内容</button></div>'
    + '<div id="rf-grid" style="margin-top:8px"></div>'
    + '<div class="tk-hint" id="rf-msg">首列是结局（连续数值），其余列是指标。'
    + '若首列是分组文字，请改用分类版「随机森林」卡片。</div>'
    + '<div class="tk-row" style="margin-top:10px;flex-wrap:wrap">'
    + '<button class="btn sm primary rf-run">开始训练</button>'
    + '<button class="btn sm" id="rf-csv1">导出重要性</button>'
    + '<button class="btn sm" id="rf-csv2">导出预测值</button></div>'
    + '<div class="tk-hint" id="rf-dirty" style="margin-top:6px"></div>');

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
        key: 'style.clip', label: '截断超长条（推荐）', type: 'switch',
        tip: '某个特征的重要性是别人的几十倍时，不截断会让其余特征全挤成一条线。'
          + '截断后条末有断口标记，真实数值仍写在旁边。',
      }, S.style.clip)
      + TK.field({ key: 'style.showValue', label: '显示条末数值', type: 'switch' }, S.style.showValue)
      + TK.field({ key: 'style.flip', label: '从下往上排（最小在上）', type: 'switch' }, S.style.flip)
      + TK.field({ key: 'style.showNote', label: '显示脚注', type: 'switch' }, S.style.showNote)
      + TK.field({ key: 'style.showR2', label: '散点图显示 R²', type: 'switch' }, S.style.showR2)
      + TK.field({ key: 'style.axisSize', label: '坐标轴字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.pointSize', label: '散点大小', type: 'range', min: 1.5, max: 9, step: 0.2 }, S.style.pointSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空 = 按视图给默认标题' }, S.style.title)
      + TK.field({ key: 'style.showTitle', label: '显示标题', type: 'switch' }, S.style.showTitle)
      + TK.field({ key: 'style.subtitle', label: '副标题', type: 'text', ph: '留空不画' }, S.style.subtitle)
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 22, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '</div>'
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold))
    + sec('图形颜色',
      '<div class="tk-grid2">'
      + TK.field({ key: 'style.barColor', label: '重要性条颜色', type: 'color' }, S.style.barColor)
      + TK.field({ key: 'style.pointColor', label: '散点颜色', type: 'color' }, S.style.pointColor)
      + '</div>'
      + TK.field({ key: 'style.barAlpha', label: '条不透明度', type: 'range', min: 0.4, max: 1, step: 0.05 }, S.style.barAlpha)
      + TK.field({ key: 'style.pointAlpha', label: '散点不透明度', type: 'range', min: 0.3, max: 1, step: 0.05 }, S.style.pointAlpha)
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 400 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 300 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="rf-preset">参数复原</button>'
    + '<button class="btn sm primary" id="rf-save">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图在看什么</b>：结局是连续变量（评分、浓度、生存时间等）时的随机森林。'
      + '每棵树只用一份 bootstrap 样本、每个节点只从随机抽的几个特征里挑切点，'
      + '最后把所有树的预测平均起来。这样单棵树的方差被摊平，比一棵树稳得多。</p>'
    + '<p><b>重要性怎么算</b>：把某个特征在样本间打乱，再看模型误差涨多少'
      + '（<b>%IncMSE</b>，MSE 上升百分比）。打乱后误差涨得越多，说明这个特征越不可替代。'
      + '本卡在<b>袋外样本</b>上做置换——只统计"没见过这行"的树，'
      + '否则模型已经记住了特征与结局的对应关系，打乱也看不出下降。</p>'
    + '<p><b>误差线与星号</b>：K 折各算一遍，条长是折间均值、误差线是 ±SD；'
      + '星号来自各折均值的单样本 t 检验（H0：平均重要性 ≤ 0），'
      + '*** p&lt;0.001、** p&lt;0.01、* p&lt;0.05。'
      + '<b>这不是 rfPermute 的置换检验</b>，与 R 的星号不会逐位一致，但判断"是否显著大于 0"的结论方向一致。</p>'
      + '<p><b>图2 的 R²</b>：横轴实际值、纵轴折外预测值（每个样本都由没见过它的树预测），'
      + 'R² 由这组折外预测算得，所以通常比"样本内 R²"低——后者是模型背下训练集的结果，不能报。'
      + '脚注里同时给了 RMSE，写论文时两个一起报更完整。</p>'
    + '<p><b>截断的由来</b>：如果某个特征一枝独秀（本例 G 的 %IncMSE 是第二名的 60 多倍），'
      + '按真实比例画会让其余特征全挤成一条线。默认对超长条截断，条末画断口、'
      + '真实数值仍标在旁边，脚注也会说明截断位置；可在「图形设置」里关掉。</p>'
    + '<p><b>四个提醒</b>：① 重要性不是因果；② 相关特征互相分摊，两个高度相关的指标可能都不高；'
      + '③ %IncMSE 的量纲依赖数据本身，不同研究之间不可比；'
      + '④ 若要用这些特征再建模，应在训练集内做筛选、独立测试集评估。</p>'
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
    const host = view.querySelector('#rf-grid');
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

  /* ---------------- 绘图 ---------------- */
  function paint() {
    if (!S.res) return;
    const st = Object.assign({}, S.style);
    ui.setPlot(S.view === 'scatter' ? RFREGF.scatterFig(S.res, st) : RFREGF.impFig(S.res, st));
    const note = view.querySelector('#rf-note');
    if (note) {
      note.textContent = S.view === 'scatter'
        ? '点 = 样本的折外预测，实线 y = x'
        : '条长 = %IncMSE，误差线 = 折间 ±SD';
    }

    const r = S.res;
    const top = r.stats[0];
    ui.setChips('<span class="chip">样本 <b>' + r.data.n + '</b></span>'
      + '<span class="chip">特征 <b>' + r.data.p + '</b></span>'
      + '<span class="chip">树 <b>' + r.cfg.ntree + '</b> × ' + r.foldsUsed + ' 折</span>'
      + '<span class="chip ok">折外 R² <b>' + r.r2.toFixed(3) + '</b></span>'
      + '<span class="chip">首位 <b>' + (top ? TK.esc(top.name) : '—') + '</b></span>');
    const el = document.getElementById('tk-status');
    if (el) el.textContent = S.statusText;
  }

  function setView(v) {
    S.view = v;
    view.querySelectorAll('[data-rv]').forEach((b) => b.classList.toggle('primary', b.dataset.rv === v));
    paint();
  }

  /* ---------------- 运行 ---------------- */
  async function run() {
    if (S.running) return;
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    S.running = true;
    const btns = view.querySelectorAll('.rf-run');
    btns.forEach((b) => {
      if (!b.dataset.label) b.dataset.label = b.textContent;
      b.disabled = true;
      b.textContent = '训练中…';
    });
    const t0 = performance.now();
    try {
      const data = RFREG.parse(S.rows);
      S.data = data;
      const res = RFREG.fit(data, {
        folds: +S.params.folds || 10,
        ntree: +S.params.ntree || 100,
        seed: +S.params.seed || 1234,
        mtry: +S.params.mtry || 0,
        minLeaf: +S.params.minLeaf || 5,
        nperm: +S.params.nperm || 5,
      });
      S.res = res;
      const secs = ((performance.now() - t0) / 1000).toFixed(2);

      const notes = [];
      if (data.dropped) notes.push(data.dropped + ' 行含缺失已剔除');
      if (data.skipped.length) notes.push('非数值列已跳过：' + data.skipped.join('、'));
      const top = res.stats[0];
      S.statusText = data.n + ' 例 × ' + data.p + ' 个特征；' + res.cfg.ntree + ' 棵树 × '
        + res.foldsUsed + ' 折（mtry=' + res.cfg.mtry + '，叶 ≥ ' + res.cfg.minLeaf
        + '，每折置换 ' + res.cfg.nperm + ' 次）；折外 R² ' + res.r2.toFixed(4)
        + '，RMSE ' + res.rmse.toFixed(3) + '（样本内 R² ' + res.inSampleR2.toFixed(4) + '）；'
        + '首位 ' + (top ? top.name + ' ' + top.mean.toFixed(1) + '%（' + top.star + '）' : '—')
        + '，显著的 ' + res.used + ' 个'
        + (notes.length ? '；' + notes.join('；') : '')
        + '；用时 ' + secs + 's';

      const dirty = view.querySelector('#rf-dirty');
      if (dirty) dirty.textContent = '当前结果已生效。改配色/字号只重画，改模型参数要点「下一步」重训。';
      const hint = view.querySelector('#rf-param-hint');
      if (hint) {
        hint.innerHTML = '折外 R² <b>' + res.r2.toFixed(3) + '</b>（样本内 ' + res.inSampleR2.toFixed(3)
          + '），RMSE <b>' + res.rmse.toFixed(3) + '</b>；' + res.used + ' 个特征显著（p&lt;0.05）'
          + (res.stats.length && res.stats[0].mean > 20 * Math.max(1, res.stats[1] ? res.stats[1].mean : 1)
            ? '　<span style="color:#a06000">首位特征远超其余，图中已截断</span>' : '');
      }
      paint();
      Tools.toast('训练完成：折外 R² ' + res.r2.toFixed(3));
    } catch (e) {
      console.error(e);
      S.res = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">训练失败：' + TK.esc(e.message) + '</div>');
      Tools.toast(e.message, true);
    } finally {
      S.running = false;
      btns.forEach((b) => { b.disabled = false; b.textContent = b.dataset.label || '开始训练'; });
    }
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 15) throw new Error('至少要有表头 + 14 行样本');
    S.rows = rows;
    S.name = label;
    const el = view.querySelector('#rf-name');
    if (el) el.value = label;
    const head = rows[0].map((v) => String(v == null ? '' : v).trim());
    const msg = view.querySelector('#rf-msg');
    if (msg) {
      msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × ' + head.length
        + ' 列；结局列 <b>' + TK.esc(head[0] || '—') + '</b>，指标 ' + Math.max(0, head.length - 1) + ' 个。';
    }
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/rfreg/demo_data.json', { cache: 'no-store' })).json();
      setTable(d.rows, '示例 · 107 例 × 10 个基因');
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
  view.querySelectorAll('[data-rv]').forEach((b) => b.addEventListener('click', () => setView(b.dataset.rv)));
  view.querySelectorAll('.rf-run').forEach((b) => b.addEventListener('click', run));
  view.querySelector('#rf-next').addEventListener('click', () => {
    if (!S.rows) {
      const tab = [...view.querySelectorAll('.tk-tab')].find((x) => x.textContent.trim() === '上传数据');
      if (tab) tab.click();
      Tools.toast('先在「上传数据」里载入表格', true);
      return;
    }
    run();
  });
  view.querySelector('#rf-pick').addEventListener('click', () => view.querySelector('#rf-drop').click());
  view.querySelector('#rf-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#rf-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelector('#rf-parse').addEventListener('click', async () => {
    const txt = view.querySelector('#rf-text').value.trim();
    if (!txt) { Tools.toast('先把表粘进来', true); return; }
    try {
      setTable(Tools.parseCsv(txt), '粘贴数据');
      await run();
    } catch (e) { Tools.toast(e.message, true); }
  });

  view.querySelector('#rf-csv1').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先训练，再导出', true); return; }
    Tools.download(RFREG.csvOf(S.res), 'RF_importance_' + Tools.stamp() + '.csv', 'text/csv');
  });
  view.querySelector('#rf-csv2').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先训练，再导出', true); return; }
    const lines = ['actual,predicted'];
    for (let i = 0; i < S.res.yTrue.length; i++) {
      lines.push(S.res.yTrue[i].toFixed(4) + ',' + S.res.yPred[i].toFixed(4));
    }
    Tools.download(lines.join('\n'), 'RF_predicted_' + Tools.stamp() + '.csv', 'text/csv');
  });

  view.querySelector('#rf-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#rf-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.rfreg', JSON.stringify({ style: S.style, params: S.params }));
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
      const hint = view.querySelector('#rf-param-hint');
      if (hint && S.res) hint.textContent = '参数已改，点「下一步」重新训练。';
      return;
    }
    paint();
  });

  ui.onExport(() => 'RandomForest_' + S.view + '_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.rfreg') || 'null');
      if (saved && saved.style) {
        S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
