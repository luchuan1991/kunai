/* SOM 聚类（数据作图卡片）
 *
 * 参数改网格 / 迭代 / 学习率 / 半径 / 模型口径 → 重新训练；
 * 换视图、改配色、字号、尺寸只重画。
 * 训练产物缓存在 S.model，六个视图共用同一张映射。
 */
Pages.tool_som = function (view, it) {
  const VIEWS = [
    { k: 'prog', t: '训练进度' },
    { k: 'counts', t: '节点计数' },
    { k: 'udist', t: '邻居距离' },
    { k: 'layers', t: '层间距离' },
    { k: 'pies', t: '权重向量' },
    { k: 'heat', t: '热图' },
  ];

  const PRESET = {
    width: 760, height: 560,
    title: '', showTitle: true, titleSize: 14,
    font: 'Arial', axisSize: 11, tickSize: 10,
    ramp: 'ylorrd', lineColor: '#4a4a4a', lineWidth: 1.2,
    cellStroke: '#ffffff', cellStrokeW: 1,
    xlab: 'Iteration', ylab: 'Mean distance to closest unit',
    pieColors: SOMFIG.PIE_COLORS.slice(),
    bg: '#ffffff', ink: '#333333',
  };

  const S = {
    rows: null, data: null, model: null, U: null, name: '',
    view: 'prog',
    params: {
      shape: 'rect', gridW: 10, gridH: 10, mode: 'single',
      iters: 100, alpha0: 0.05, alpha1: 0.01, radius0: 2,
      keepRaw: true, heatCol: 0,
      shuffle: true, seed: 20261124,
    },
    style: JSON.parse(JSON.stringify(PRESET)),
    running: false, timer: null, elapsed: '',
  };

  const ui = TK.shell(view, {
    title: it.name || 'SOM 聚类',
    sub: '把高维样本压到二维网格上，相邻节点代表相似样本：六个视图看收敛、密度、边界与组成',
  });

  /* ---------------- 视图切换条（插在状态行与图之间） ---------------- */
  (function injectStyle() {
    if (document.getElementById('som-css')) return;
    const st = document.createElement('style');
    st.id = 'som-css';
    st.textContent = '.som-views{display:flex;gap:2px;flex-wrap:wrap;padding:0 0 8px;'
      + 'border-bottom:1px solid var(--line,#e8ecf3);margin-bottom:8px}'
      + '.som-v{border:0;background:none;font:12.5px/1 inherit;color:#7b8496;padding:6px 10px;'
      + 'border-radius:6px;cursor:pointer}'
      + '.som-v:hover{background:#f3f7fd}'
      + '.som-v.on{background:#edf4ff;color:#2f6fe4;font-weight:600}';
    document.head.appendChild(st);
  })();

  const stage = view.querySelector('.tk-stage');
  const bar = document.createElement('div');
  bar.className = 'som-views';
  bar.innerHTML = VIEWS.map((v) => '<button class="som-v' + (v.k === S.view ? ' on' : '')
    + '" data-view="' + v.k + '">' + v.t + '</button>').join('');
  stage.insertBefore(bar, view.querySelector('#tk-plot'));
  bar.addEventListener('click', (e) => {
    const b = e.target.closest('.som-v');
    if (!b) return;
    S.view = b.dataset.view;
    Array.from(bar.children).forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    '<div style="font-size:12.5px;font-weight:600;color:#3a4252;margin:2px 0 4px">网络结构参数</div>'
    + TK.field({
      key: 'params.shape', label: '网格形状选择', type: 'select',
      options: [{ v: 'rect', t: '矩形' }, { v: 'hex', t: '六边形' }],
    }, S.params.shape)
    + TK.field({ key: 'params.gridW', label: '网格 x 轴边长', type: 'number', num: true, step: 1, min: 2, max: 40 }, S.params.gridW)
    + TK.field({ key: 'params.gridH', label: '网格 y 轴边长', type: 'number', num: true, step: 1, min: 2, max: 40 }, S.params.gridH)
    + '<div style="font-size:12.5px;font-weight:600;color:#3a4252;margin:12px 0 4px">网络算法参数</div>'
    + TK.field({
      key: 'params.mode', label: '数据模型选择', type: 'select',
      options: [{ v: 'single', t: '单层特征模型' }, { v: 'multi', t: '多层特征模型' }],
      tip: '各层等宽时两种口径给出同一张图（列已标准化），只有层宽不等才会改变聚类。',
    }, S.params.mode)
    + TK.field({ key: 'params.iters', label: '训练迭代次数', type: 'number', num: true, step: 10, min: 10, max: 2000 }, S.params.iters)
    + '<div class="tk-field"><label style="white-space:nowrap">学习率范围</label>'
    + '<div style="display:flex;align-items:center;gap:4px">'
    + '<input class="tk-input" style="width:62px" data-bind="params.alpha0" data-num="1" type="number" step="0.005" min="0.001" max="1" value="' + S.params.alpha0 + '">'
    + '<span style="color:#8b94a5">--</span>'
    + '<input class="tk-input" style="width:62px" data-bind="params.alpha1" data-num="1" type="number" step="0.005" min="0.0001" max="1" value="' + S.params.alpha1 + '">'
    + '</div></div>'
    + TK.field({ key: 'params.radius0', label: '领域半径设置', type: 'number', num: true, step: 0.5, min: 0.5, max: 10 }, S.params.radius0)
    + TK.field({ key: 'params.keepRaw', label: '保留原始数据', type: 'switch' }, S.params.keepRaw)
    + '<div class="tk-hint" style="margin-top:2px">保留原始数据只影响「导出样本归属」时是否附带原值列，不影响训练。</div>'
    + '<div class="tk-hint" style="margin:12px 0 4px">热图显示的权重列</div>'
    + '<select class="tk-input" id="som-heatcol" style="width:100%"></select>'
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="som-preset">参数复原</button>'
    + '<button class="btn sm primary" id="som-save">参数保存</button></div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="som-name">文件名</label>'
    + '<input id="som-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 10px">'
    + '<button class="btn sm primary" id="som-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="som-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="som-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第一列样本名，其余列数值特征</span></div>'
    + '<textarea class="tk-input tk-area" id="som-text" spellcheck="false" style="height:80px;margin-top:8px" '
    + 'placeholder="或直接粘贴：Tab 分隔，第一行是表头"></textarea>'
    + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="som-parse">解析粘贴内容</button></div>'
    + '<div id="som-grid" style="margin-top:8px"></div>'
    + '<div class="tk-hint" id="som-msg">逐列 z-score 后训练；含缺失值的行会整行剔除，SOM 不能直接吃 NA。</div>'
    + '<div class="tk-row" style="margin-top:10px;flex-wrap:wrap">'
    + '<button class="btn sm primary som-run">开始做图</button>'
    + '<button class="btn sm" id="som-csv1">导出节点权重</button>'
    + '<button class="btn sm" id="som-csv2">导出样本归属</button></div>'
    + '<div class="tk-hint" id="som-dirty" style="margin-top:6px"></div>');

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
      }, S.style.font)
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.axisSize', label: '轴标题字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.axisSize)
      + '</div>')
    + sec('标题设置',
      TK.field({ key: 'style.showTitle', label: '显示图标题', type: 'switch' }, S.style.showTitle)
      + TK.field({ key: 'style.title', label: '图标题', type: 'text' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 26, step: 0.5 }, S.style.titleSize))
    + sec('图形设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题（进度图）', type: 'text' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题（进度图）', type: 'text' }, S.style.ylab)
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.cellStroke', label: '网格线颜色', type: 'color' }, S.style.cellStroke)
      + TK.field({ key: 'style.cellStrokeW', label: '网格线宽', type: 'range', min: 0, max: 2, step: 0.1 }, S.style.cellStrokeW)
      + '</div>'
      + '<div class="tk-hint" style="margin-top:4px">网格线用白色时看不出单元边界，用深色会像截图那样描黑框。</div>')
    + sec('图形颜色',
      TK.field({
        key: 'style.ramp', label: '色板', type: 'select',
        options: [
          { v: 'ylorrd', t: '黄橙红' }, { v: 'spectral', t: '蓝绿黄红' },
          { v: 'viridis', t: 'viridis' }, { v: 'blues', t: '蓝' },
        ],
      }, S.style.ramp)
      + TK.field({ key: 'style.lineColor', label: '进度曲线颜色', type: 'color' }, S.style.lineColor)
      + TK.field({ key: 'style.lineWidth', label: '曲线线宽', type: 'range', min: 0.5, max: 3, step: 0.1 }, S.style.lineWidth)
      + '<div class="tk-hint" style="margin:8px 0 2px">权重向量的分组配色</div>'
      + '<div id="som-piecolors" class="tk-grid2"></div>')
    + sec('图形大小',
      '<div class="tk-hint" style="margin:0 0 6px">网格是方的，画布接近正方形时单元最大。</div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.width', label: '宽度 px', type: 'number', num: true, step: 20, min: 360, max: 2000 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高度 px', type: 'number', num: true, step: 20, min: 280, max: 1600 }, S.style.height)
      + '</div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="som-reset">参数复原</button>'
    + '<button class="btn sm primary" id="som-save2">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图在做什么</b>：SOM 把每个样本映射到二维网格上的一个节点，映射规则是'
    + '「权重向量最接近谁就归谁」。训练中不仅更新胜出节点（BMU），还按高斯核拉着它周围的邻居一起靠近，'
    + '所以相似的样本会落在相邻节点上，网格因此保住了高维空间的拓扑关系。</p>'
    + '<p><b>六个视图怎么读</b>：</p>'
    + '<p>· <b>训练进度</b>：每个 epoch 的平均量化误差，应当快速下降后走平；一直抖或反弹说明学习率太大或迭代太少。</p>'
    + '<p>· <b>节点计数</b>：落在每个节点的样本数。大片浅色意味着这些节点几乎没被用到，可以缩小网格。</p>'
    + '<p>· <b>邻居距离</b>（U 矩阵）：节点与相邻节点权重的平均距离。深色连成线的地方是簇与簇的边界。</p>'
    + '<p>· <b>层间距离</b>：把 U 矩阵按特征列拆开画。哪一层的边界最深，说明是那个变量在划分群落。</p>'
    + '<p>· <b>权重向量</b>：每个节点一张饼图，扇区是该节点权重经 softmax 折算的占比，'
    + '半径与样本数成正比——大饼代表这个节点的代表性更强。</p>'
    + '<p>· <b>热图</b>：某一列的权重在整个网格上的分布（component plane），能看到这个特征沿哪个方向单调变化。</p>'
    + '<p><b>关于「单层 / 多层」</b>：各列已经逐列标准化，所以「每列一层、层间等权」与「单层」在数学上只差一个常数因子，'
    + '得到的映射完全一样（状态栏会核对 BMU 是否一致）。只有层宽不等时（比如 A 组 2 列、B 组 5 列），'
    + '层内先平均再层间平均才会真正改变聚类结果。这个选项保留是为了跟原卡片对齐，不是可有可无的装饰。</p>'
    + '<p><b>用之前要知道</b>：SOM 不做假设检验，不能告诉你「分成几类最合适」——网格大小是你定的，'
    + '聚类数目要自己从 U 矩阵和饼图上读。样本量最好远大于节点数（经验值 5 倍以上），'
    + '否则大量节点只有一两个样本，计数图会很碎。缺失值必须事先处理，本工具会把含缺失的行整行剔除并在状态栏报数。</p>'
    + '<p><b>导出</b>：右上角 SVG / PNG / PDF / TIFF；「导出节点权重」给每个节点的权重向量，'
    + '「导出样本归属」给每个样本的节点行列号、到 BMU 的距离与所属节点的样本数（可选附带原始值）。</p>'
    + '</div>');

  /* ---------------- 训练 ---------------- */
  function paramsForTrain() {
    const p = S.params;
    const o = {
      shape: p.shape, gridW: p.gridW, gridH: p.gridH, iters: p.iters,
      alpha0: p.alpha0, alpha1: p.alpha1, radius0: p.radius0,
      shuffle: p.shuffle !== false, seed: p.seed,
    };
    if (p.mode === 'multi' && S.data) o.colLayer = SOM.layerOf(S.data.cols);
    return o;
  }

  function run() {
    if (S.running || !S.data) return;
    S.running = true;
    const btns = view.querySelectorAll('.som-run');
    btns.forEach((b) => { if (!b.dataset.label) b.dataset.label = b.textContent; b.disabled = true; b.textContent = '训练中…'; });
    const t0 = performance.now();
    try {
      const m = SOM.train(S.data, paramsForTrain());
      S.model = m;
      S.U = SOM.uMatrix(m);
      S.elapsed = ((performance.now() - t0) / 1000).toFixed(2);

      /* 多层口径下核对 BMU 是否与单层一致，把结论直接写在状态栏 */
      let multiNote = '';
      if (S.params.mode === 'multi') {
        const single = SOM.train(S.data, Object.assign(paramsForTrain(), { colLayer: null }));
        let diff = 0;
        for (let i = 0; i < S.data.n; i++) if (single.bmu[i] !== m.bmu[i]) diff++;
        multiNote = diff === 0
          ? '；多层口径与单层给出同一张映射（' + S.data.n + ' 个样本 BMU 全部一致）'
          : '；多层口径下有 ' + diff + ' / ' + S.data.n + ' 个样本的 BMU 与单层不同';
      }

      const msg = view.querySelector('#som-msg');
      if (msg) {
        msg.innerHTML = '读入 <b>' + S.data.n + '</b> 个样本 × <b>' + S.data.p + '</b> 个特征（'
          + TK.esc(S.data.cols.join(' / ')) + '）'
          + (S.data.droppedRows ? '；<b>' + S.data.droppedRows + '</b> 行含缺失值已剔除' : '')
          + (S.data.droppedCols ? '；<b>' + S.data.droppedCols + '</b> 列是常数已剔除' : '');
      }
      const dirty = view.querySelector('#som-dirty');
      if (dirty) dirty.textContent = '训练完成。换视图、配色、字号只重画，不用再训练。';

      S.statusNote = multiNote;
      paint();
      Tools.toast('训练完成：' + S.data.n + ' 个样本 → ' + m.GW * m.GH + ' 个节点');
    } catch (e) {
      console.error(e);
      S.model = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(e.message) + '</div>');
      Tools.toast(e.message, true);
    } finally {
      S.running = false;
      btns.forEach((b) => { b.disabled = false; b.textContent = b.dataset.label || '开始做图'; });
    }
  }

  function scheduleRun() {
    clearTimeout(S.timer);
    S.timer = setTimeout(() => { if (S.data) run(); }, 420);
  }

  /* ---------------- 绘制 ---------------- */
  function paint() {
    const m = S.model;
    if (!m) return;
    const st = S.style;
    let svg = '';
    try {
      if (S.view === 'prog') svg = SOMFIG.progress(m, st);
      else if (S.view === 'counts') svg = SOMFIG.gridMap(m, m.counts, st, { lo: 0 });
      else if (S.view === 'udist') svg = SOMFIG.gridMap(m, S.U, st, {});
      else if (S.view === 'layers') svg = SOMFIG.layers(m, S.data.cols, st);
      else if (S.view === 'pies') svg = SOMFIG.pies(m, m.counts,
        Object.assign({}, st, { pieLabels: S.data.cols }));
      else if (S.view === 'heat') {
        const c = Math.max(0, Math.min(m.p - 1, Number(S.params.heatCol) || 0));
        svg = SOMFIG.gridMap(m, SOM.plane(m, c), st, {});
      }
    } catch (e) {
      console.error(e);
      svg = '<div class="tk-note" style="margin:20px">这个视图画不出来：' + TK.esc(e.message) + '</div>';
    }
    ui.setPlot(svg);

    const nodeN = m.GW * m.GH;
    ui.setChips('<span class="chip">样本 <b>' + S.data.n + '</b></span>'
      + '<span class="chip">特征 <b>' + m.p + '</b></span>'
      + '<span class="chip">节点 <b>' + nodeN + '</b></span>'
      + '<span class="chip">量化误差 <b>' + m.qErr.toFixed(3) + '</b></span>'
      + '<span class="chip">空节点 <b>' + m.empty + '</b></span>');

    const viewName = (VIEWS.filter((v) => v.k === S.view)[0] || {}).t || '';
    const el = document.getElementById('tk-status');
    if (el) {
      el.textContent = viewName + '｜' + S.data.n + ' 个样本 × ' + m.p + ' 个特征；网格 '
        + m.GW + '×' + m.GH + '（' + (m.shape === 'hex' ? '六边形' : '矩形') + '），'
        + m.iters + ' 次迭代，学习率 ' + m.alpha0 + '→' + m.alpha1 + '，半径 ' + m.radius0 + '→'
        + m.radius1.toFixed(2) + '；平均量化误差 ' + m.qErr.toFixed(4)
        + (S.elapsed ? '；训练用时 ' + S.elapsed + 's' : '')
        + (S.statusNote || '');
    }
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(aoa, label) {
    if (!aoa || aoa.length < 2) throw new Error('至少要有表头 + 1 行数据');
    S.rows = aoa;
    S.name = label;
    /* 解析放在这里：run() 的门槛是 S.data，只存原始表会让「载入即绘图」静默什么都不做 */
    S.data = SOM.parse(aoa);
    const el = view.querySelector('#som-name');
    if (el) el.value = label;
    renderGrid();
    fillHeatOptions();
    renderPieColors();
  }

  function renderGrid() {
    const el = view.querySelector('#som-grid');
    if (!el) return;
    if (!S.rows) { el.innerHTML = ''; return; }
    const rows = S.rows.slice(0, 9);
    const ncol = Math.min(7, rows[0] ? rows[0].length : 0);
    const h = ['<div class="tk-hint" style="margin:0 0 4px">前 ' + Math.max(0, rows.length - 1) + ' 行（共 '
      + (S.rows.length - 1) + ' 行 × ' + (rows[0] ? rows[0].length : 0) + ' 列）</div>',
      '<div style="border:1px solid #e6e9f0;border-radius:6px;overflow:auto;max-height:190px">',
      '<table style="width:100%;border-collapse:collapse;font:10.5px/1.6 Consolas,monospace">'];
    rows.forEach((r, i) => {
      const bg = i === 0 ? '#f6f7f9' : (i % 2 ? '#fff' : '#fafbfd');
      h.push('<tr style="background:' + bg + '">');
      for (let c = 0; c < ncol; c++) {
        const v = r[c] == null ? '' : String(r[c]);
        h.push('<td style="padding:2px 6px;border-bottom:1px solid #f0f2f7;white-space:nowrap;'
          + (c >= 1 ? 'text-align:right' : '') + '">'
          + TK.esc(v.length > 13 ? v.slice(0, 12) + '…' : v) + '</td>');
      }
      h.push('</tr>');
    });
    h.push('</table></div>');
    el.innerHTML = h.join('');
  }

  function fillHeatOptions() {
    const sel = view.querySelector('#som-heatcol');
    if (!sel) return;
    if (!S.data) { sel.innerHTML = '<option>先载入数据</option>'; return; }
    sel.innerHTML = S.data.cols.map((c, k) => '<option value="' + k + '"'
      + (k === Number(S.params.heatCol) ? ' selected' : '') + '>' + TK.esc(c) + '</option>').join('');
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/som/demo_data.json', { cache: 'no-store' })).json();
      setTable(d.rows, '示例 · 530 个基因 × 6 组表达');
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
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

  function renderPieColors() {
    const host = view.querySelector('#som-piecolors');
    if (!host) return;
    const n = S.data ? S.data.p : 6;
    host.innerHTML = Array.from({ length: Math.min(n, 10) }, (_, k) => TK.field({
      key: 'style.pieColors.' + k, label: '第 ' + (k + 1) + ' 组', type: 'color',
    }, S.style.pieColors[k] || SOMFIG.PIE_COLORS[k])).join('');
    TK.enhance(host);
  }

  /* ---------------- 交互 ---------------- */
  view.querySelectorAll('.som-run').forEach((b) => b.addEventListener('click', () => {
    if (!S.data) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    run();
  }));

  view.querySelector('#som-pick').addEventListener('click', () => view.querySelector('#som-drop').click());
  view.querySelector('#som-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#som-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelector('#som-parse').addEventListener('click', () => {
    const txt = view.querySelector('#som-text').value.trim();
    if (!txt) { Tools.toast('先把数据粘进来', true); return; }
    try {
      setTable(Tools.parseCsv(txt), '粘贴数据');
      run();
    } catch (e) { Tools.toast(e.message, true); }
  });

  const heatSel = view.querySelector('#som-heatcol');
  if (heatSel) {
    heatSel.addEventListener('change', () => {
      S.params.heatCol = Number(heatSel.value) || 0;
      if (S.view !== 'heat') {
        S.view = 'heat';
        Array.from(bar.children).forEach((x) => x.classList.toggle('on', x.dataset.view === 'heat'));
      }
      paint();
    });
  }

  view.querySelector('#som-csv1').addEventListener('click', () => {
    if (!S.model) { Tools.toast('先训练，再导出', true); return; }
    Tools.download(SOM.csvCodes(S.model, S.data.cols), 'SOM_codes_' + Tools.stamp() + '.csv');
  });

  view.querySelector('#som-csv2').addEventListener('click', () => {
    if (!S.model) { Tools.toast('先训练，再导出', true); return; }
    Tools.download(SOM.csvMapping(S.data, S.model, !!S.params.keepRaw),
      'SOM_mapping_' + Tools.stamp() + '.csv');
  });

  function resetAll() {
    S.params = Object.assign({}, S.params, {
      shape: 'rect', gridW: 10, gridH: 10, mode: 'single',
      iters: 100, alpha0: 0.05, alpha1: 0.01, radius0: 2,
    });
    S.style = JSON.parse(JSON.stringify(PRESET));
    renderPieColors();
    syncDom();
    run();
    Tools.toast('已复原默认参数并重新训练');
  }
  view.querySelector('#som-preset').addEventListener('click', resetAll);
  view.querySelector('#som-reset').addEventListener('click', resetAll);

  function saveAll() {
    try {
      localStorage.setItem('kunai.som', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  }
  view.querySelector('#som-save').addEventListener('click', saveAll);
  view.querySelector('#som-save2').addEventListener('click', saveAll);

  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
  }

  ui.bind(S, (path) => {
    /* 影响训练的项：网格、迭代、学习率、半径、口径 */
    if (/^params\.(shape|gridW|gridH|mode|iters|alpha0|alpha1|radius0)$/.test(path)) {
      scheduleRun();
      return;
    }
    if (path === 'params.keepRaw') return;
    paint();
  });

  ui.onExport(() => 'SOM_' + S.view + '_' + Tools.stamp());

  (async function init() {
    renderPieColors();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.som') || 'null');
      if (saved && saved.style) {
        S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        renderPieColors();
        syncDom();
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    fillHeatOptions();
    await loadDemo();
  })();
};
