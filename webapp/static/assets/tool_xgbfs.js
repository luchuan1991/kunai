/* XGBoost 特征筛选（数据作图卡片）
 *
 * 一次训练，两个视图共用：Top N 条形图、全部特征表。
 * 换配色/字号/条数只重画；改模型参数点「下一步」才重训。
 */
Pages.tool_xgbfs = function (view, it) {
  const PAL = ['#B07AC8', '#C9C9C9', '#F4B8D8', '#A8D08D', '#F4B183',
    '#6FA8C8', '#E8735A', '#B3AED6', '#F7F0A8', '#7FC8BF'];
  const PALETTES = {
    pastel: { t: '默认（原图粉彩）', c: PAL },
    npg: { t: 'NPG（Nature 风格）', c: ['#E64B35', '#4DBBD5', '#00A087', '#3C5488', '#F39B7F',
      '#8491B4', '#91D1C2', '#DC0000', '#7E6148', '#B09C85'] },
    warm: { t: '暖色', c: ['#E49444', '#D65FA0', '#C0392B', '#9A7B4F', '#F4B183',
      '#E8735A', '#B5A642', '#D98C2B', '#A0522D', '#E05C5C'] },
    cool: { t: '冷色', c: ['#4C72B0', '#55A868', '#8172B3', '#4FB3D9', '#3B6EA5',
      '#5AA9A3', '#7C8FC4', '#9B7FBF', '#2F7F8F', '#6B7BA6'] },
  };

  const PRESET = {
    width: 720, height: 460,
    title: '', subtitle: '',
    font: 'Arial', axisSize: 10, valueSize: 10, titleSize: 15, titleColor: '#1c2230', titleBold: true,
    showValue: true, showNote: true, showTitle: true, flip: false, barAlpha: 0.95,
    palette: 'pastel', colors: PAL.slice(), bg: '#ffffff',
  };

  const S = {
    rows: null, data: null, res: null, name: '',
    view: 'bar',
    params: {
      topN: 10, importance: 'gain',
      rounds: 100, maxDepth: 3, eta: 0.1, lambda: 1, subsample: 0.8, cvFolds: 3, seed: 20261124,
    },
    style: JSON.parse(JSON.stringify(PRESET)),
    running: false, statusText: '',
  };

  const ui = TK.shell(view, {
    title: it.name || 'XGBoost 特征筛选',
    sub: '训练一组梯度提升树，按 Gain / Cover / 分裂次数给特征排序，取 Top N',
  });

  /* ---------------- 视图切换 ---------------- */
  const stage = view.querySelector('.tk-stage');
  if (stage) {
    const bar = document.createElement('div');
    bar.className = 'tk-row';
    bar.style.cssText = 'gap:6px;padding:0 0 8px;flex:0 0 auto;align-items:center;flex-wrap:wrap';
    bar.innerHTML = ''
      + '<button class="btn sm primary" data-xv="bar">图1 · Top N 条形图</button>'
      + '<button class="btn sm" data-xv="table">表 · 全部特征</button>'
      + '<span class="tk-hint" id="xb-note" style="margin:0 0 0 auto"></span>';
    stage.insertBefore(bar, stage.querySelector('#tk-plot'));
  }

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.topN', label: '筛选 top 特征数', type: 'number', num: true, min: 1, max: 100, step: 1,
      tip: '图上画多少个特征。超过实际特征数时按全部画。',
    }, S.params.topN)
    + TK.field({
      key: 'params.importance', label: '重要性类型', type: 'select',
      options: [{ v: 'gain', t: 'Gain（增益，推荐）' }, { v: 'cover', t: 'Cover（覆盖度）' }, { v: 'weight', t: 'Weight（分裂次数）' }],
      tip: 'Gain = 每次分裂带来的损失下降之和；Cover = 分裂覆盖的样本二阶导之和；'
        + 'Weight = 被用作分裂特征的次数。三者排序常常不同，写文章要说明用的哪个。',
    }, S.params.importance)
    + '<div class="tk-hint" style="margin:6px 0 2px"><b>模型参数</b>（默认值取自 XGBoost 官方默认）</div>'
    + TK.field({
      key: 'params.rounds', label: '树的数量', type: 'number', num: true, min: 10, max: 1000, step: 10,
      tip: 'boosting 轮数。轮数越多越容易把训练集拟合到 100%，重要性排序也会开始受噪声影响。',
    }, S.params.rounds)
    + TK.field({
      key: 'params.maxDepth', label: '树的深度', type: 'number', num: true, min: 1, max: 10, step: 1,
      tip: '单棵树的最大深度。深度 3 是 XGBoost 的默认值，也是"能抓住两两交互但不至于过拟合"的常用档位。',
    }, S.params.maxDepth)
    + TK.field({
      key: 'params.eta', label: '学习率 eta', type: 'number', num: true, min: 0.01, max: 1, step: 0.01,
      tip: '每棵树的贡献打折比例。调小需要更多轮数。',
    }, S.params.eta)
    + TK.field({
      key: 'params.lambda', label: 'L2 正则 lambda', type: 'number', num: true, min: 0, max: 100, step: 0.5,
      tip: '叶子权重的 L2 惩罚，越大越保守，也越不容易被单个样本带偏。',
    }, S.params.lambda)
    + TK.field({
      key: 'params.subsample', label: '行采样比例', type: 'number', num: true, min: 0.3, max: 1, step: 0.05,
      tip: '每轮随机抽多少比例的样本建树。小于 1 相当于给模型加噪声，抑制过拟合。',
    }, S.params.subsample)
    + TK.field({
      key: 'params.cvFolds', label: '交叉验证折数', type: 'number', num: true, min: 0, max: 10, step: 1,
      tip: '额外跑 K 折交叉验证给出泛化 AUC（0 = 跳过）。样本内 AUC 在 boosting 下必然接近 1，'
        + '没有参考价值，所以默认再算一个折外的。',
    }, S.params.cvFolds)
    + TK.field({
      key: 'params.seed', label: '随机种子', type: 'number', num: true, min: 1, step: 1,
      tip: '行采样与分折都用它，同一种子结果可复现。',
    }, S.params.seed)
    + '<div class="tk-row" style="margin-top:10px"><button class="btn sm primary xb-run" id="xb-next">下一步</button></div>'
    + '<div class="tk-hint" id="xb-param-hint" style="margin-top:6px"></div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="xb-name">文件名</label>'
    + '<input id="xb-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 10px">'
    + '<button class="btn sm primary" id="xb-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="xb-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-drop" id="xb-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列样本 ID，第二列分组，其余列特征</span></div>'
    + '<textarea class="tk-input tk-area" id="xb-text" spellcheck="false" style="height:86px;margin-top:8px" '
    + 'placeholder="或直接粘贴：Tab / 逗号分隔，第一行是列名"></textarea>'
    + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="xb-parse">解析粘贴内容</button></div>'
    + '<div id="xb-grid" style="margin-top:8px"></div>'
    + '<div class="tk-hint" id="xb-msg">首列是样本名，第二列是分组；分类特征请用文字，'
    + '数字列一律按连续变量处理。</div>'
    + '<div class="tk-row" style="margin-top:10px;flex-wrap:wrap">'
    + '<button class="btn sm primary xb-run">开始筛选</button>'
    + '<button class="btn sm" id="xb-csv">导出重要性</button></div>'
    + '<div class="tk-hint" id="xb-dirty" style="margin-top:6px"></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN = [1];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('图形设置',
      TK.field({ key: 'style.showValue', label: '显示条末数值', type: 'switch' }, S.style.showValue)
      + TK.field({
        key: 'style.flip', label: '从下往上排（最小在上）', type: 'switch',
        tip: '默认最大值在最上面。部分 R 出图习惯把最大值放在最下面，勾上即可。',
      }, S.style.flip)
      + TK.field({ key: 'style.barAlpha', label: '条形不透明度', type: 'range', min: 0.4, max: 1, step: 0.05 }, S.style.barAlpha)
      + TK.field({ key: 'style.axisSize', label: '坐标轴字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.showNote', label: '显示脚注', type: 'switch' }, S.style.showNote))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空 = Top N gene in XGBoost' }, S.style.title)
      + TK.field({ key: 'style.showTitle', label: '显示标题', type: 'switch' }, S.style.showTitle)
      + TK.field({ key: 'style.subtitle', label: '副标题', type: 'text', ph: '留空不画' }, S.style.subtitle)
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 22, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '</div>'
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '条形配色', type: 'select',
        options: Object.keys(PALETTES).map((k) => ({ v: k, t: PALETTES[k].t })),
      }, S.style.palette)
      + '<div id="xb-colors" class="tk-grid2"></div>'
      + '<div class="tk-row"><button class="btn sm" id="xb-random">随机变色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 400 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 280 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="xb-preset">参数复原</button>'
    + '<button class="btn sm primary" id="xb-save">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>XGBoost 在做什么</b>：一轮一轮地加树，每棵新树拟合当前预测与真值的差（更准确地说，'
      + '拟合损失函数的负梯度），再用学习率打折累加。它比单棵树强在<b>能把很多弱规则叠加起来</b>，'
      + '同时用正则项和行/列采样压住过拟合。</p>'
    + '<p><b>三种重要性</b>：<br>'
      + '<b>Gain</b> = 每次用该特征分裂时「左右两组的损失下降之和」的累计，反映它带来了多少信息；<br>'
      + '<b>Cover</b> = 每次分裂覆盖的样本二阶导之和，反映它影响了多少样本；<br>'
      + '<b>Weight</b> = 该特征被用作分裂条件的次数，反映使用频率。<br>'
      + '三者常常给出不同排序：连续取值多的特征容易被反复选为分裂点，Weight 会偏高；'
      + '而真正把两组分开的特征 Gain 高。本卡默认按 Gain 排序，可切换。</p>'
    + '<p><b>关于 AUC</b>：boosting 在训练集上跑几十轮，AUC 基本都会到 0.99–1.00，'
      + '这个数没有信息量。所以卡片额外跑 K 折交叉验证，报<b>折外 AUC</b>；'
      + '两者差得越多，说明模型越是在背样本，特征排序也越不稳。</p>'
    + '<p><b>写文章时要注意</b>：① XGBoost 的 Gain 没有统一的量纲，不同样本量、不同参数下数值不可比，'
      + '只能在同一张图内部排序；② 相关特征会互相分摊重要性，两个高度相关的基因可能都不高；'
      + '③ 重要性不是因果，也不是"临床价值"；④ 如果要做特征筛选后建模，'
      + '应在<b>训练集</b>内做筛选，再用独立测试集评估，否则会乐观偏倚。</p>'
    + '<p><b>本实现与官方库的差异</b>：切点用精确贪心（不是直方图近似），'
      + '没有缺失值默认方向、没有列采样之外的稀疏处理；'
      + '数值与 Python 的 xgboost 不能逐位对照，排序通常一致。</p>'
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
    const host = view.querySelector('#xb-grid');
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
        + (i + 1) + '</th>' + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j > 2)).join('') + '</tr>';
    }
    host.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 '
      + nRow + ' 行 · ' + (rows.length - 1) + ' 行 × ' + head.length + ' 列</div>';
  }

  /* ---------------- 配色输入 ---------------- */
  function renderColors(n) {
    const host = view.querySelector('#xb-colors');
    if (!host) return;
    let h = '';
    for (let k = 0; k < Math.max(2, Math.min(10, n)); k++) {
      h += TK.field({ key: 'style.colors.' + k, label: '第 ' + (k + 1) + ' 条', type: 'color' },
        S.style.colors[k] || PAL[k % PAL.length]);
    }
    host.innerHTML = h;
  }

  /* ---------------- 绘图 ---------------- */
  function paint() {
    if (!S.res) return;
    const st = Object.assign({}, S.style, { colors: S.style.colors.slice() });
    const svg = S.view === 'table' ? XGBFSF.tableFig(S.res, st) : XGBFSF.barFig(S.res, st);
    ui.setPlot(svg);

    const note = view.querySelector('#xb-note');
    if (note) {
      note.textContent = S.view === 'table'
        ? '全部特征按重要性排序，加粗为入选的 Top ' + S.res.topN
        : '条长 = ' + (S.res.type === 'gain' ? 'Gain' : S.res.type === 'cover' ? 'Cover' : '分裂次数') + ' 累计';
    }

    const r = S.res;
    ui.setChips('<span class="chip">样本 <b>' + r.data.n + '</b></span>'
      + '<span class="chip">特征 <b>' + r.data.p + '</b></span>'
      + '<span class="chip">类别 <b>' + r.data.K + '</b></span>'
      + '<span class="chip ok">Top <b>' + r.topN + '</b></span>'
      + '<span class="chip' + (r.cv >= 0.7 ? ' ok' : ' warn') + '">' + (isFinite(r.cv)
        ? '折外 AUC <b>' + r.cv.toFixed(3) + '</b>' : '折外 AUC <b>—</b>') + '</span>');
    const el = document.getElementById('tk-status');
    if (el) el.textContent = S.statusText;
  }

  function setView(v) {
    S.view = v;
    view.querySelectorAll('[data-xv]').forEach((b) => b.classList.toggle('primary', b.dataset.xv === v));
    paint();
  }

  /* ---------------- 运行 ---------------- */
  async function run() {
    if (S.running) return;
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    S.running = true;
    const btns = view.querySelectorAll('.xb-run');
    btns.forEach((b) => {
      if (!b.dataset.label) b.dataset.label = b.textContent;
      b.disabled = true;
      b.textContent = '训练中…';
    });
    const t0 = performance.now();
    try {
      const data = XGBFS.parse(S.rows);
      S.data = data;
      const res = XGBFS.fit(data, {
        topN: +S.params.topN || 10,
        importance: S.params.importance,
        rounds: +S.params.rounds || 100,
        maxDepth: +S.params.maxDepth || 3,
        eta: +S.params.eta || 0.1,
        lambda: +S.params.lambda,
        subsample: +S.params.subsample || 0.8,
        cvFolds: +S.params.cvFolds || 0,
        seed: +S.params.seed || 20261124,
      });
      S.res = res;
      renderColors(res.topN);
      syncDom();
      const secs = ((performance.now() - t0) / 1000).toFixed(2);

      const notes = [];
      if (data.dropped) notes.push(data.dropped + ' 行含缺失已剔除');
      if (data.skipped.length) notes.push('无有效值的列已跳过：' + data.skipped.join('、'));
      if (res.topN > data.p) notes.push('Top ' + res.topN + ' 超过特征数，按 ' + data.p + ' 个全部显示');
      const top = res.top[0];
      S.statusText = data.n + ' 例 × ' + data.p + ' 个特征（' + data.K + ' 类：'
        + data.classes.join(' / ') + '）；' + res.rounds + ' 轮 × 深度 ' + res.cfg.maxDepth
        + '，共 ' + res.treeCount + ' 棵树；Top' + res.topN + ' 首位 '
        + (top ? top.name + '（' + (top.share * 100).toFixed(1) + '% of ' + (res.type === 'gain' ? 'Gain' : res.type) + '）' : '—')
        + '；样本内 AUC ' + (isFinite(res.auc) ? res.auc.toFixed(3) : '—')
        + (isFinite(res.cv) ? '，' + res.cvFolds + ' 折折外 AUC ' + res.cv.toFixed(3) : '')
        + (notes.length ? '；' + notes.join('；') : '')
        + '；用时 ' + secs + 's';

      const dirty = view.querySelector('#xb-dirty');
      if (dirty) dirty.textContent = '当前结果已生效。改配色/条数只重画，改模型参数要点「下一步」重训。';
      const hint = view.querySelector('#xb-param-hint');
      if (hint) {
        hint.innerHTML = '当前取 <b>' + (S.params.importance === 'gain' ? 'Gain' : S.params.importance === 'cover' ? 'Cover' : 'Weight')
          + '</b> 前 <b>' + res.topN + '</b> 个；样本内 AUC <b>' + (isFinite(res.auc) ? res.auc.toFixed(3) : '—')
          + '</b>，折外 <b>' + (isFinite(res.cv) ? res.cv.toFixed(3) : '—') + '</b>'
          + (isFinite(res.cv) && res.cv < 0.7 ? '　<span style="color:#a06000">差距大，说明模型在背样本，排序仅供参考</span>' : '');
      }
      paint();
      Tools.toast('完成：Top' + res.topN + '，' + (top ? top.name + ' 居首' : ''));
    } catch (e) {
      console.error(e);
      S.res = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">训练失败：' + TK.esc(e.message) + '</div>');
      Tools.toast(e.message, true);
    } finally {
      S.running = false;
      btns.forEach((b) => { b.disabled = false; b.textContent = b.dataset.label || '开始筛选'; });
    }
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 12) throw new Error('至少要有表头 + 11 行样本');
    S.rows = rows;
    S.name = label;
    const el = view.querySelector('#xb-name');
    if (el) el.value = label;
    const head = rows[0].map((v) => String(v == null ? '' : v).trim());
    const msg = view.querySelector('#xb-msg');
    if (msg) {
      msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × ' + head.length
        + ' 列；样本列 <b>' + TK.esc(head[0] || '—') + '</b>，分组列 <b>' + TK.esc(head[1] || '—')
        + '</b>，特征 ' + Math.max(0, head.length - 2) + ' 个。';
    }
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/xgbfs/demo_data.json', { cache: 'no-store' })).json();
      setTable(d.rows, '示例 · 107 例 × 11 个基因');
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
  view.querySelectorAll('[data-xv]').forEach((b) => b.addEventListener('click', () => setView(b.dataset.xv)));
  view.querySelectorAll('.xb-run').forEach((b) => b.addEventListener('click', run));
  view.querySelector('#xb-next').addEventListener('click', () => {
    if (!S.rows) {
      const tab = [...view.querySelectorAll('.tk-tab')].find((x) => x.textContent.trim() === '上传数据');
      if (tab) tab.click();
      Tools.toast('先在「上传数据」里载入表格', true);
      return;
    }
    run();
  });
  view.querySelector('#xb-pick').addEventListener('click', () => view.querySelector('#xb-drop').click());
  view.querySelector('#xb-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#xb-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelector('#xb-parse').addEventListener('click', async () => {
    const txt = view.querySelector('#xb-text').value.trim();
    if (!txt) { Tools.toast('先把表粘进来', true); return; }
    try {
      setTable(Tools.parseCsv(txt), '粘贴数据');
      await run();
    } catch (e) { Tools.toast(e.message, true); }
  });

  view.querySelector('#xb-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先训练，再导出', true); return; }
    Tools.download(XGBFS.csvTop(S.res), 'XGBoost_importance_' + Tools.stamp() + '.csv', 'text/csv');
  });

  view.querySelector('#xb-random').addEventListener('click', () => {
    const base = Math.random() * 360;
    const cols = [];
    for (let i = 0; i < 10; i++) {
      const h = (base + i * 137.5) % 360;
      cols.push(hsl2hex(h, i % 3 ? 48 : 38, i % 2 ? 78 : 66));
    }
    S.style.colors = cols;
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

  view.querySelector('#xb-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    renderColors(S.res ? S.res.topN : 10);
    syncDom();
    paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#xb-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.xgbfs', JSON.stringify({ style: S.style, params: S.params }));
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
      const hint = view.querySelector('#xb-param-hint');
      if (hint && S.res) hint.textContent = '参数已改，点「下一步」重新训练。';
      return;
    }
    paint();
  });

  ui.onExport(() => 'XGBoost_' + S.view + '_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.xgbfs') || 'null');
      if (saved && saved.style) {
        S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
