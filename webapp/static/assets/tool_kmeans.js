/* K-means 聚类（科研作图卡片）
 *
 * 一次算完（肘部 + 聚类 + PCA + 椭圆），三个视图共用：
 *   图1 肘部图（WSS 随 k 变化，标出建议 k）
 *   图2 散点图（PCA 前两轴 / 或原始两列，带置信椭圆与质心）
 *   表  聚类结果（样本 → 簇）
 * 换配色、改字号只重画，不重算。
 */
Pages.tool_kmeans = function (view, it) {
  const PAL_DEFAULT = ['#E49444', '#8E7CC3', '#D65FA0', '#5B8FF9', '#3BA272',
    '#E05C5C', '#9A7B4F', '#4FB3D9', '#B5A642', '#7E6BC4'];
  const PALETTES = {
    default: { t: '默认（factoextra 观感）', c: PAL_DEFAULT },
    npg: { t: 'NPG（Nature 风格）', c: ['#E64B35', '#4DBBD5', '#00A087', '#3C5488', '#F39B7F',
      '#8491B4', '#91D1C2', '#DC0000', '#7E6148', '#B09C85'] },
    set2: { t: 'Set2（柔和）', c: ['#66C2A5', '#FC8D62', '#8DA0CB', '#E78AC3', '#A6D854',
      '#FFD92F', '#E5C494', '#B3B3B3', '#66C2A5', '#FC8D62'] },
    deep: { t: '深海（冷色）', c: ['#3B6EA5', '#5AA9A3', '#7C8FC4', '#9B7FBF', '#4E8CA8',
      '#6FA96F', '#B08A5A', '#8A8FA3', '#2F7F8F', '#6B7BA6'] },
  };

  const PRESET = {
    width: 700, height: 500,
    title: '', subtitle: '',
    font: 'Arial', axisSize: 10.5, pointSize: 3.2, titleSize: 15, titleColor: '#1c2230', titleBold: true,
    showEllipse: true, showCentroid: true, showLegend: true, showLabels: false,
    showSuggest: true, showNote: true,
    lineColor: '#8C5A3C', pointColor: '#E8963C',
    palette: 'default', colors: PAL_DEFAULT.slice(), bg: '#ffffff',
  };

  const S = {
    rows: null, data: null, res: null, name: '',
    view: 'elbow',
    params: { standardize: 'T', k: 4, maxK: 10, level: 0.95, nstart: 10, seed: 20261124 },
    style: JSON.parse(JSON.stringify(PRESET)),
    running: false, statusText: '',
  };

  const ui = TK.shell(view, {
    title: it.name || 'Kmeans 聚类',
    sub: '先看肘部定 k，再看散点看簇长什么样：全部在浏览器里算，数据不出本地',
  });

  /* ---------------- 视图切换 ---------------- */
  const stage = view.querySelector('.tk-stage');
  if (stage) {
    const bar = document.createElement('div');
    bar.className = 'tk-row';
    bar.style.cssText = 'gap:6px;padding:0 0 8px;flex:0 0 auto;align-items:center;flex-wrap:wrap';
    bar.innerHTML = ''
      + '<button class="btn sm primary" data-kv="elbow">图1 · 肘部图</button>'
      + '<button class="btn sm" data-kv="scatter">图2 · 散点图</button>'
      + '<button class="btn sm" data-kv="table">表 · 聚类结果</button>'
      + '<span class="tk-hint" id="km-note" style="margin:0 0 0 auto"></span>';
    stage.insertBefore(bar, stage.querySelector('#tk-plot'));
  }

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.standardize', label: '是否进行标准化', type: 'select',
      options: [{ v: 'T', t: 'T（是，推荐）' }, { v: 'F', t: 'F（否）' }],
      tip: '指标量纲差别大时必须标准化：Murder 只有 0–20、Assault 到 400，'
        + '不标准化时距离几乎完全由 Assault 决定，聚类等于只看这一列。',
    }, S.params.standardize)
    + TK.field({
      key: 'params.k', label: '聚类数量 k', type: 'number', num: true, min: 2, max: 20, step: 1,
      tip: '按图1 的肘部确定；k=1 没有聚类意义，最小取 2。',
    }, S.params.k)
    + TK.field({
      key: 'params.maxK', label: '最大聚类数量', type: 'number', num: true, min: 2, max: 20, step: 1,
      tip: '肘部图从 k=1 扫到这个值。样本少时不要设太大，簇里只剩一两个点看不出规律。',
    }, S.params.maxK)
    + TK.field({
      key: 'params.level', label: '置信水平', type: 'number', num: true, min: 0.5, max: 0.999, step: 0.01,
      tip: '散点图椭圆的置信水平（χ² 口径）。0.95 表示按该簇的协方差，95% 的点应落在椭圆内。',
    }, S.params.level)
    + '<div class="tk-row" id="km-takewrap" style="display:none"><button class="btn sm" id="km-take">采用建议 k</button></div>'
    + TK.field({
      key: 'params.nstart', label: '多次重启次数', type: 'number', num: true, min: 1, max: 50, step: 1,
      tip: 'k-means 对初始中心敏感，单次容易落进局部最优。每次重启用一套 k-means++ 初始中心，'
        + '取簇内平方和最小的一组。R 的教程里常写 nstart=25。',
    }, S.params.nstart)
    + TK.field({
      key: 'params.seed', label: '随机种子', type: 'number', num: true, min: 1, step: 1,
      tip: '同一种子 + 同一份数据 = 同一个结果，便于复现。',
    }, S.params.seed)
    + '<div class="tk-row" style="margin-top:10px"><button class="btn sm primary km-run" id="km-next">下一步</button></div>'
    + '<div class="tk-hint" id="km-param-hint" style="margin-top:6px"></div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="km-name">文件名</label>'
    + '<input id="km-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 10px">'
    + '<button class="btn sm primary" id="km-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="km-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-drop" id="km-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列样本 ID，其余列至少 2 个数值指标</span></div>'
    + '<textarea class="tk-input tk-area" id="km-text" spellcheck="false" style="height:86px;margin-top:8px" '
    + 'placeholder="或直接粘贴：Tab / 逗号分隔，第一行是列名"></textarea>'
    + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="km-parse">解析粘贴内容</button></div>'
    + '<div id="km-grid" style="margin-top:8px"></div>'
    + '<div class="tk-hint" id="km-msg">首列是样本名（州名、患者编号都行），其余列是要参与聚类的指标。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary km-run">开始聚类</button>'
    + '<button class="btn sm" id="km-csv">导出分组</button>'
    + '<button class="btn sm" id="km-csv2">导出肘部数据</button></div>'
    + '<div class="tk-hint" id="km-dirty" style="margin-top:6px"></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN = [2];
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
      }, S.style.font)
      + TK.field({ key: 'style.axisSize', label: '坐标轴字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.pointSize', label: '散点大小', type: 'range', min: 1, max: 8, step: 0.2 }, S.style.pointSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空 = 默认标题' }, S.style.title)
      + TK.field({ key: 'style.subtitle', label: '副标题', type: 'text', ph: '留空不画' }, S.style.subtitle)
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 22, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '</div>'
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold))
    + sec('图形设置',
      TK.field({ key: 'style.showEllipse', label: '显示置信椭圆', type: 'switch' }, S.style.showEllipse)
      + TK.field({ key: 'style.showCentroid', label: '显示簇中心', type: 'switch' }, S.style.showCentroid)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.showLabels', label: '标注样本名', type: 'switch' }, S.style.showLabels)
      + TK.field({ key: 'style.showSuggest', label: '肘部图标注建议 k', type: 'switch' }, S.style.showSuggest)
      + TK.field({ key: 'style.showNote', label: '显示脚注', type: 'switch' }, S.style.showNote)
      + '<div class="tk-hint">勾选「标注样本名」后每个点旁边写样本 ID，样本多时会挤在一起，建议只在 '
      + 'k 小、样本少时打开。</div>')
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '簇配色方案', type: 'select',
        options: Object.keys(PALETTES).map((k) => ({ v: k, t: PALETTES[k].t })),
      }, S.style.palette)
      + '<div class="tk-grid2">'
      + [0, 1, 2, 3].map((i) => TK.field({ key: 'style.colors.' + i, label: '簇 ' + (i + 1), type: 'color' },
        S.style.colors[i])).join('')
      + '</div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.lineColor', label: '肘部曲线色', type: 'color' }, S.style.lineColor)
      + TK.field({ key: 'style.pointColor', label: '肘部点颜色', type: 'color' }, S.style.pointColor)
      + '</div>'
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg)
      + '<div class="tk-row"><button class="btn sm" id="km-random">随机变色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 300 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="km-preset">参数复原</button>'
    + '<button class="btn sm primary" id="km-save">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图在做什么</b>：把样本按指标分成 k 组，使每组内的点尽量靠近自己的中心'
      + '（即最小化组内距离平方和 WSS）。K-means 只知道"距离"，不知道"意义"——'
      + '分出来的组是否有临床/生物学含义，要靠人看各组的指标画像来判断。</p>'
    + '<p><b>图1 怎么读</b>：横轴 k，纵轴 WSS。k=1 时 WSS 等于总平方和，随 k 增大一路下降，'
      + '没有最小值（k = 样本数时 WSS = 0）。所以看的是<b>拐点</b>：再增加 k 换来的紧凑度提升骤减的位置。'
      + '本卡用 kneedle 法自动标出建议 k（虚线），它把 k–WSS 曲线归一化后取离首尾连线最远的点，'
      + '与"肉眼找手肘"是同一件事。</p>'
    + '<p><b>图2 怎么读</b>：指标多于 2 个时，用 PCA 降到两维来画（轴标签里写了各自主成分的解释率），'
      + '点仍然是原来的样本，椭圆是该簇的置信椭圆。注意 <b>PC1/PC2 只是两个方向，'
      + '并不等于原始指标</b>；要看每一维由哪些指标构成，请看说明末尾的载荷表或另做 PCA 图。</p>'
    + '<p><b>为什么要标准化</b>：k-means 用欧氏距离，量纲大的列会独占距离。'
      + '本例 Assault 40–400、Murder 0–20，不标准化时 Assault 一列的方差是 Murder 的上百倍，'
      + '聚类结果几乎只由 Assault 决定。标准化按列减均值除标准差（除以 n−1，与 R 的 scale() 一致）。</p>'
    + '<p><b>椭圆的口径</b>：以该簇的均值为中心、样本协方差为形状，半轴 = √(λ·χ²<sub>2,level</sub>)，'
      + '即"正态假设下该簇 level 比例的点应落在里面"。这不是凸包（凸包会被离群点拉成奇怪的多边形），'
      + '也不是 ±1SD 的十字。簇内点少于 3 个时不画。'
      + '需要注意：协方差是由该簇自己的点估出来的，<b>样本少时椭圆会偏大</b>'
      + '（名义 95% 往往能圈住该簇全部点），它的作用是示意簇的范围，不是严格的概率陈述。</p>'
    + '<p><b>三个容易写错的地方</b>：① 不要报"k=4 是最佳聚类数"就完事，'
      + 'WSS 下降是单调的，所谓最佳依赖拐点判据，正文应写清判据与备选 k 的对比；'
      + '② 轮廓系数与肘部常给出不同的 k（轮廓系数偏小 k），两者不一致时按可解释性选；'
      + '③ k-means 假设簇是凸的、大小相近，遇到月牙形或密度差别大的数据会切错，'
      + '这时应改用层次聚类或 DBSCAN。</p>'
    + '<p><b>可复现</b>：固定随机种子 + 多次重启（默认 10 次，取 WSS 最小），'
      + '同一份数据同一参数的结果完全一致；簇编号按簇大小重排（1 = 最大簇），'
      + '避免两次运行编号互换造成的"结果好像变了"。</p>'
    + '</div>');

  /* ---------------- 预览表 ---------------- */
  function letter(i) { return String.fromCharCode(65 + (i % 26)); }
  function cell(v, head, num) {
    const t = v == null ? '' : String(v);
    return '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;max-width:110px;'
      + 'overflow:hidden;text-overflow:ellipsis;' + (head ? 'font-weight:600;' : '')
      + (num ? 'text-align:right;font-variant-numeric:tabular-nums;' : '') + '" title="'
      + TK.esc(t) + '">' + TK.esc(t) + '</td>';
  }
  function renderGrid() {
    const host = view.querySelector('#km-grid');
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
    /* 置信水平改了就重算椭圆（很便宜），不必整轮重跑聚类 */
    const lv = Math.max(0.5, Math.min(0.999, +S.params.level || 0.95));
    if (Math.abs(lv - S.res.level) > 1e-9) {
      S.res.level = lv;
      S.res.clusters.forEach((c) => {
        c.ellipse = KMEANS.ellipse(c.idx.map((i) => [S.res.xs[i], S.res.ys[i]]), lv);
      });
    }
    const st = Object.assign({}, S.style, { colors: S.style.colors.slice() });
    let svg = '';
    if (S.view === 'scatter') svg = KMEANSF.scatterFig(S.res, st);
    else if (S.view === 'table') svg = KMEANSF.tableFig(S.res, st);
    else svg = KMEANSF.elbowFig(S.res, st);
    ui.setPlot(svg);

    const note = view.querySelector('#km-note');
    if (note) {
      note.textContent = S.view === 'scatter'
        ? (S.res.projKind === 'pca' ? 'PCA 前两轴投影，椭圆 = ' + (S.res.level * 100) + '% 置信域'
          : '两列指标直接作为横纵轴')
        : (S.view === 'table' ? '簇号按大小排（1 = 最大簇），完整清单可导出 CSV'
          : '纵轴 WSS 单调下降，看拐点而不是最小值');
    }

    const r = S.res;
    const kSug = r.elbow.suggest;
    ui.setChips('<span class="chip">样本 <b>' + r.n + '</b></span>'
      + '<span class="chip">指标 <b>' + r.p + '</b></span>'
      + '<span class="chip ok">k = <b>' + r.k + '</b></span>'
      + '<span class="chip' + (kSug === r.k ? ' ok' : '') + '">肘部建议 <b>k=' + kSug + '</b></span>'
      + '<span class="chip">平均轮廓 <b>' + r.silhouette.toFixed(3) + '</b></span>'
      + (r.projKind === 'pca' ? '<span class="chip">PC1 <b>' + (r.ratios[0] * 100).toFixed(1) + '%</b></span>' : ''));

    const el = document.getElementById('tk-status');
    if (el) el.textContent = S.statusText;

    const take = view.querySelector('#km-takewrap');
    if (take) {
      take.style.display = kSug === r.k ? 'none' : '';
      const b = view.querySelector('#km-take');
      if (b) b.textContent = '采用肘部建议 k = ' + kSug;
    }
  }

  function setView(v) {
    S.view = v;
    view.querySelectorAll('[data-kv]').forEach((b) => b.classList.toggle('primary', b.dataset.kv === v));
    paint();
  }

  /* ---------------- 运行 ---------------- */
  async function run() {
    if (S.running) return;
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    S.running = true;
    const btns = view.querySelectorAll('.km-run');
    btns.forEach((b) => {
      if (!b.dataset.label) b.dataset.label = b.textContent;
      b.disabled = true;
      b.textContent = '计算中…';
    });
    const t0 = performance.now();
    try {
      const data = KMEANS.parse(S.rows);
      S.data = data;
      const res = KMEANS.run(data, {
        standardize: S.params.standardize !== 'F',
        k: +S.params.k || 4,
        maxK: +S.params.maxK || 10,
        level: +S.params.level || 0.95,
        nstart: +S.params.nstart || 10,
        seed: +S.params.seed || 20261124,
      });
      S.res = res;
      const secs = ((performance.now() - t0) / 1000).toFixed(2);

      const notes = [];
      if (res.clamped) notes.push(res.clamped);
      if (data.dropped) notes.push(data.dropped + ' 行含缺失已剔除');
      if (data.skipped.length) notes.push('非数值列已跳过：' + data.skipped.join('、'));
      if (res.constCols.length) notes.push('常数列已置零：' + res.constCols.join('、'));
      S.statusText = data.n + ' 例 × ' + data.p + ' 个指标；k=' + res.k + '，WSS='
        + res.wss.toFixed(2) + '（解释 ' + (res.r2 * 100).toFixed(1) + '% 的总变异），平均轮廓系数 '
        + res.silhouette.toFixed(3) + '；簇大小 ' + res.clusters.map((c) => c.n).join(' / ')
        + (res.standardize ? '；已按列标准化' : '；未标准化')
        + (notes.length ? '；' + notes.join('；') : '')
        + '；用时 ' + secs + 's';

      const dirty = view.querySelector('#km-dirty');
      if (dirty) dirty.textContent = '当前结果已生效。改配色/字号/置信水平不会重算（置信水平改了会重画椭圆）。';

      const hint = view.querySelector('#km-param-hint');
      if (hint) hint.innerHTML = '肘部建议 k = <b>' + res.elbow.suggest + '</b>，当前 k = <b>'
        + res.k + '</b>；当前 WSS = ' + res.wss.toFixed(2);

      paint();
      Tools.toast('完成：k=' + res.k + '，' + res.clusters.map((c) => c.n).join('/'));
    } catch (e) {
      console.error(e);
      S.res = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">算不出来：' + TK.esc(e.message) + '</div>');
      Tools.toast(e.message, true);
    } finally {
      S.running = false;
      btns.forEach((b) => { b.disabled = false; b.textContent = b.dataset.label || '开始聚类'; });
    }
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 3) throw new Error('至少要有表头 + 2 行样本');
    S.rows = rows;
    S.name = label;
    const el = view.querySelector('#km-name');
    if (el) el.value = label;
    const head = rows[0].map((v) => String(v == null ? '' : v).trim());
    const msg = view.querySelector('#km-msg');
    if (msg) {
      msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × ' + head.length
        + ' 列；样本名列 <b>' + TK.esc(head[0] || '—') + '</b>，候选指标 ' + Math.max(0, head.length - 1) + ' 个。';
    }
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/kmeans/demo_data.json', { cache: 'no-store' })).json();
      setTable(d.rows, '示例 · USArrests（50 州 × 4 指标）');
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
  view.querySelectorAll('.km-run').forEach((b) => b.addEventListener('click', run));
  /* 视图按钮是 shell 之后插进 stage 的，必须在这里补绑定（写进 innerHTML 时还没有节点） */
  view.querySelectorAll('[data-kv]').forEach((b) => b.addEventListener('click', () => setView(b.dataset.kv)));
  view.querySelector('#km-next').addEventListener('click', () => {
    /* 面板里填完参数点"下一步"就是按新参数重跑；没数据时提示先上传 */
    if (!S.rows) {
      const tab = [...view.querySelectorAll('.tk-tab')].find((x) => x.textContent.trim() === '上传数据');
      if (tab) tab.click();
      Tools.toast('先在「上传数据」里载入表格', true);
      return;
    }
    run();
  });
  view.querySelector('#km-take').addEventListener('click', () => {
    if (!S.res) return;
    S.params.k = S.res.elbow.suggest;
    const el = view.querySelector('[data-bind="params.k"]');
    if (el) el.value = S.params.k;
    run();
  });
  view.querySelector('#km-pick').addEventListener('click', () => view.querySelector('#km-drop').click());
  view.querySelector('#km-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#km-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelector('#km-parse').addEventListener('click', async () => {
    const txt = view.querySelector('#km-text').value.trim();
    if (!txt) { Tools.toast('先把表粘进来', true); return; }
    try {
      setTable(Tools.parseCsv(txt), '粘贴数据');
      await run();
    } catch (e) { Tools.toast(e.message, true); }
  });

  view.querySelector('#km-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先跑一次聚类，再导出', true); return; }
    Tools.download(KMEANS.csvOf(S.res), 'Kmeans_cluster_' + Tools.stamp() + '.csv', 'text/csv');
  });
  view.querySelector('#km-csv2').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先跑一次聚类，再导出', true); return; }
    Tools.download(KMEANS.elbowCsv(S.res), 'Kmeans_elbow_' + Tools.stamp() + '.csv', 'text/csv');
  });

  view.querySelector('#km-random').addEventListener('click', () => {
    /* 随机一套颜色：色相按黄金角跳开、明度交替，保证相邻簇不会撞色 */
    const base = Math.random() * 360;
    const cols = [];
    for (let i = 0; i < 10; i++) {
      const h = (base + i * 137.5) % 360;
      const l = i % 2 ? 62 : 48;
      const s = i % 3 ? 58 : 45;
      cols.push(hsl2hex(h, s, l));
    }
    S.style.colors = cols;
    S.style.palette = 'default';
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

  view.querySelector('#km-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#km-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.kmeans', JSON.stringify({ style: S.style, params: S.params }));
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
    /* 换配色方案时整组替换（个体颜色输入框也会被覆盖，这是预期行为） */
    if (path === 'style.palette') {
      const p = PALETTES[S.style.palette];
      if (p) S.style.colors = p.c.slice();
      syncDom();
    }
    if (path === 'params.level') {
      /* 置信水平只影响椭圆的半径，不需要重新聚类 */
      paint();
      return;
    }
    if (/^params\./.test(path)) {
      /* 其余参数（k、最大聚类数量、重启次数、种子）变了只提示、不自动重算：
       * k 与重启次数都影响耗时，用户点按钮再跑，免得每敲一个数字就卡一下 */
      const hint = view.querySelector('#km-param-hint');
      if (hint && S.res) hint.textContent = '参数已改，点「下一步」或「开始聚类」重新计算。';
      return;
    }
    paint();
  });

  ui.onExport(() => 'Kmeans_' + S.view + '_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.kmeans') || 'null');
      if (saved && saved.style) {
        S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
