/* 分层聚类（HCA）树状图（科研作图卡片）
 *
 * 改距离/连接算法 → 重新算距离矩阵与聚类；改配色、字号、方向只重画。
 */
Pages.tool_hca = function (view, it) {
  const PRESET = {
    width: 760, height: 640,
    title: '', showTitle: true, titleSize: 14,
    font: 'Arial', labelSize: 7,
    showLabels: true, labelRotate: 'horz',
    orient: 'right',
    lineWidth: 1, lineColor: '#333333',
    colorOn: false, clusterN: 4,
    colors: HCAFIG.PAL.slice(),
    showHeightAxis: true, axisColor: '#888888',
    bg: '#ffffff', ink: '#333333',
  };

  const S = {
    rows: null, data: null, D: null, hc: null, lay: null, cl: null, name: '',
    params: { dist: 'bray', link: 'average' },
    style: JSON.parse(JSON.stringify(PRESET)),
    running: false, elapsed: '',
  };

  const ui = TK.shell(view, {
    title: it.name || '分层聚类',
    sub: '样本按丰度相似度自下而上合并，分支越短越像：横向树状图，叶在右、根在左',
  });

  /* ---------------- 页签 1：参数设置 ---------------- */
  ui.pane('参数设置',
    '<div style="font-size:12.5px;font-weight:600;color:#3a4252;margin:2px 0 4px">参数选择</div>'
    + TK.field({
      key: 'params.dist', label: '距离算法', type: 'select',
      options: HCA.DISTS.map((d) => ({ v: d.v, t: d.t })),
      tip: '丰度数据常规用 bray（Bray-Curtis）；只在是否检出、不看丰度时才用 jaccard。',
    }, S.params.dist)
    + TK.field({
      key: 'params.link', label: '聚类算法', type: 'select',
      options: HCA.LINKS.map((d) => ({ v: d.v, t: d.t })),
      tip: 'UPGMA（average）最常用；ward.D2 偏向等方差球形簇；single 对离群值敏感（链式效应）。',
    }, S.params.link)
    + '<div class="tk-hint" id="hca-rule" style="margin-top:10px">'
    + '距离与聚类组合决定树的形状，换一个算法结论可能就变，写图注要写明用了哪一对。'
    + '</div>'
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="hca-preset">参数复原</button>'
    + '<button class="btn sm primary" id="hca-save">参数保存</button></div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="hca-name">文件名</label>'
    + '<input id="hca-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 10px">'
    + '<button class="btn sm primary" id="hca-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="hca-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="hca-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首行样本名，首列基因/OTU 名</span></div>'
    + '<textarea class="tk-input tk-area" id="hca-text" spellcheck="false" style="height:80px;margin-top:8px" '
    + 'placeholder="或直接粘贴：Tab 分隔，第一行是表头，第一列是行名"></textarea>'
    + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="hca-parse">解析粘贴内容</button></div>'
    + '<div id="hca-grid" style="margin-top:8px"></div>'
    + '<div class="tk-hint" id="hca-msg">距离按列（样本）计算，原始丰度直接用，不做额外标准化。</div>'
    + '<div class="tk-row" style="margin-top:10px;flex-wrap:wrap">'
    + '<button class="btn sm primary hca-run">开始做图</button>'
    + '<button class="btn sm" id="hca-csv1">导出距离矩阵</button>'
    + '<button class="btn sm" id="hca-csv2">导出叶序与高度</button></div>'
    + '<div class="tk-hint" id="hca-dirty" style="margin-top:6px"></div>');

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
      + TK.field({ key: 'style.labelSize', label: '叶标签字号', type: 'range', min: 4, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.showLabels', label: '显示叶标签', type: 'switch' }, S.style.showLabels)
      + TK.field({
        key: 'style.labelRotate', label: '标签方向', type: 'select',
        options: [{ v: 'horz', t: '横排' }, { v: 'vert', t: '竖排（省宽度）' }],
        tip: '只对横向树生效；纵向树的标签一律垂直于轴，否则 50 个以上的样本会叠成一团。',
      }, S.style.labelRotate))
    + sec('标题设置',
      TK.field({ key: 'style.showTitle', label: '显示图标题', type: 'switch' }, S.style.showTitle)
      + TK.field({ key: 'style.title', label: '图标题', type: 'text' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 26, step: 0.5 }, S.style.titleSize))
    + sec('图形设置',
      TK.field({
        key: 'style.orient', label: '树的方向', type: 'select',
        options: [{ v: 'right', t: '横向（叶在右）' }, { v: 'down', t: '纵向（叶在下）' }],
      }, S.style.orient)
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.lineWidth', label: '分支线宽', type: 'range', min: 0.4, max: 3, step: 0.1 }, S.style.lineWidth)
      + TK.field({ key: 'style.lineColor', label: '分支颜色', type: 'color' }, S.style.lineColor)
      + '</div>'
      + TK.field({ key: 'style.showHeightAxis', label: '显示距离刻度', type: 'switch' }, S.style.showHeightAxis)
      + TK.field({ key: 'style.colorOn', label: '按簇着色', type: 'switch' }, S.style.colorOn)
      + TK.field({ key: 'style.clusterN', label: '切分簇数', type: 'number', num: true, step: 1, min: 1, max: 12,
        tip: '按合并高度切成 k 组：只影响线条配色，不改变树的形状。' }, S.style.clusterN)
      + '<div class="tk-hint" style="margin:8px 0 2px">簇颜色</div>'
      + '<div id="hca-colors" class="tk-grid2"></div>')
    + sec('图形大小',
      '<div class="tk-hint" style="margin:0 0 6px">样本多时加高，叶标签才不挤。</div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.width', label: '宽度 px', type: 'number', num: true, step: 20, min: 320, max: 2000 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高度 px', type: 'number', num: true, step: 20, min: 240, max: 2000 }, S.style.height)
      + '</div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="hca-reset">参数复原</button>'
    + '<button class="btn sm primary" id="hca-save2">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图在做什么</b>：把每个样本看成一列丰度向量，先算两两距离，再自下而上把最近的两个簇合并，'
    + '直到只剩一个根。叶子在右、根在左，横向长度就是合并时的距离——**分支越短，两个样本越像**。</p>'
    + '<p><b>怎么读</b>：竖着切一刀，落在线上的分支数就是切成几组；同一大类里的样本在较低的高度就合并到一起。'
    + '叶标签旁的短线如果长度为零，说明这两个样本的丰度完全一样（数据里存在重复样本）。</p>'
    + '<p><b>距离算法</b>：丰度数据（OTU/基因计数）常规用 Bray-Curtis，它对总量差异不敏感，'
    + '适合测序深度不一致的样本。只在关心「检出/未检出」时才用 jaccard；'
    + '欧氏/曼哈顿距离对高丰度 OTU 特别敏感，往往被几个优势类群主导。</p>'
    + '<p><b>聚类算法</b>：average（UPGMA）最常用、结果稳；complete 倾向于紧凑的球状簇；'
    + 'single 会顺着最近的一对一路串下去（链式效应），对离群样本很敏感；'
    + 'ward.D2 要求距离是欧氏的，用在 Bray-Curtis 上只能当近似；'
    + 'centroid / median 可能出现「倒挂」（父节点比子节点还低），属正常现象。</p>'
    + '<p><b>关于算法的口径</b>：centroid 与 median 的 Lance-Williams 更新在 R 的 hclust 里是作用在'
    + '原始距离上的，而 SciPy 作用在平方距离上，两者结果不同。本工具跟 R 一致'
    + '（参考卡片用的就是 R 的 bray / average / ward.D 这套命名）。</p>'
    + '<p><b>aitchison 的注意点</b>：CLR 变换要求正值，零值按加 0.5 的伪计数处理。'
    + '零越多，伪计数的影响越大——同一份数据换一个伪计数，分组结果可能就变，'
    + '所以这类距离更适合没有零或零很少的组学数据（如已做归一化的表达量）。</p>'
    + '<p><b>没收录的距离</b>：chao、cao、mountford、raup、horn、binomial、mahalanobis、robust.aitchison。'
    + '前几个需要专门的生态学估计量或丰度模型，mahalanobis 需要样本数大于特征数（否则协方差矩阵奇异），'
    + '与其给一个近似值，不如不给。</p>'
    + '<p><b>注意</b>：树状图只呈现一种排序，叶子的左右顺序不代表任何含义；'
    + '聚类本身不做显著性检验，不能据此说「这两组显著不同」。要检验分组差异请接 PCoA + PERMANOVA。</p>'
    + '<p><b>导出</b>：右上角 SVG / PNG / PDF / TIFF；「导出距离矩阵」给样本两两距离，'
    + '「导出叶序与高度」给叶子顺序、所属簇与每次合并的高度。</p>'
    + '</div>');

  /* ---------------- 计算 ---------------- */
  function run() {
    if (S.running || !S.data) return;
    S.running = true;
    const btns = view.querySelectorAll('.hca-run');
    btns.forEach((b) => { if (!b.dataset.label) b.dataset.label = b.textContent; b.disabled = true; b.textContent = '计算中…'; });
    const t0 = performance.now();
    try {
      const D = HCA.distMatrix(S.data, S.params.dist);
      S.D = D;
      const hc = HCA.hclust(D, S.data.n, S.params.link);
      S.hc = hc;
      S.lay = HCA.layout(hc);
      S.cl = HCA.cut(hc, S.lay, S.style.clusterN);
      S.elapsed = ((performance.now() - t0) / 1000).toFixed(2);

      const msg = view.querySelector('#hca-msg');
      if (msg) {
        msg.innerHTML = '读入 <b>' + S.data.n + '</b> 个样本 × <b>' + S.data.p + '</b> 个特征（前 6 个：'
          + TK.esc(S.data.genes.slice(0, 6).join(' / ')) + '…）'
          + (S.data.droppedRows ? '；<b>' + S.data.droppedRows + '</b> 行含缺失值已剔除' : '')
          + (S.data.droppedZero ? '；<b>' + S.data.droppedZero + '</b> 行全零已剔除' : '');
      }
      const dirty = view.querySelector('#hca-dirty');
      if (dirty) dirty.textContent = '聚类完成。改配色、字号、方向只重画，不用重算。';

      paint();
      Tools.toast('完成：' + S.data.n + ' 个样本，' + hc.merges.length + ' 次合并');
    } catch (e) {
      console.error(e);
      S.hc = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(e.message) + '</div>');
      Tools.toast(e.message, true);
    } finally {
      S.running = false;
      btns.forEach((b) => { b.disabled = false; b.textContent = b.dataset.label || '开始做图'; });
    }
  }

  function paint() {
    if (!S.hc) return;
    S.cl = HCA.cut(S.hc, S.lay, S.style.clusterN);
    ui.setPlot(HCAFIG.fig(S.data, S.hc, S.lay, S.cl, S.style));

    ui.setChips('<span class="chip">样本 <b>' + S.data.n + '</b></span>'
      + '<span class="chip">特征 <b>' + S.data.p + '</b></span>'
      + '<span class="chip">最大距离 <b>' + S.lay.maxH.toFixed(3) + '</b></span>'
      + '<span class="chip">簇数 <b>' + S.cl.k + '</b></span>');

    const el = document.getElementById('tk-status');
    if (el) {
      const distName = (HCA.DISTS.filter((d) => d.v === S.params.dist)[0] || {}).t || S.params.dist;
      const linkName = (HCA.LINKS.filter((d) => d.v === S.params.link)[0] || {}).t || S.params.link;
      const sizes = {};
      for (let i = 0; i < S.data.n; i++) sizes[S.cl.cluster[i]] = (sizes[S.cl.cluster[i]] || 0) + 1;
      const sizeTxt = Object.keys(sizes).sort((a, b) => a - b).map((k) => sizes[k]).join(' + ');
      el.textContent = distName + ' + ' + linkName + '｜' + S.data.n + ' 个样本 × ' + S.data.p
        + ' 个特征；最高合并距离 ' + S.lay.maxH.toFixed(4)
        + '；切 ' + S.cl.k + ' 簇：' + sizeTxt
        + (S.elapsed ? '；计算用时 ' + S.elapsed + 's' : '');
    }
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(aoa, label) {
    if (!aoa || aoa.length < 3) throw new Error('至少要有表头 + 2 行数据');
    S.rows = aoa;
    S.data = HCA.parse(aoa);
    S.name = label;
    const el = view.querySelector('#hca-name');
    if (el) el.value = label;
    renderGrid();
  }

  function renderGrid() {
    const el = view.querySelector('#hca-grid');
    if (!el) return;
    if (!S.rows) { el.innerHTML = ''; return; }
    const rows = S.rows.slice(0, 8);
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
          + TK.esc(v.length > 12 ? v.slice(0, 11) + '…' : v) + '</td>');
      }
      h.push('</tr>');
    });
    h.push('</table></div>');
    el.innerHTML = h.join('');
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/hca/demo_data.json', { cache: 'no-store' })).json();
      setTable(d.rows, '示例 · 56 个样本 × 60 个 OTU');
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

  function renderColors() {
    const host = view.querySelector('#hca-colors');
    if (!host) return;
    const n = 10;
    host.innerHTML = Array.from({ length: n }, (_, k) => TK.field({
      key: 'style.colors.' + k, label: '第 ' + (k + 1) + ' 簇', type: 'color',
    }, S.style.colors[k] || HCAFIG.PAL[k])).join('');
    TK.enhance(host);
  }

  /* ---------------- 交互 ---------------- */
  view.querySelectorAll('.hca-run').forEach((b) => b.addEventListener('click', () => {
    if (!S.data) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    run();
  }));

  view.querySelector('#hca-pick').addEventListener('click', () => view.querySelector('#hca-drop').click());
  view.querySelector('#hca-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#hca-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelector('#hca-parse').addEventListener('click', () => {
    const txt = view.querySelector('#hca-text').value.trim();
    if (!txt) { Tools.toast('先把数据粘进来', true); return; }
    try {
      setTable(Tools.parseCsv(txt), '粘贴数据');
      run();
    } catch (e) { Tools.toast(e.message, true); }
  });

  view.querySelector('#hca-csv1').addEventListener('click', () => {
    if (!S.D) { Tools.toast('先做图，再导出', true); return; }
    Tools.download(HCA.csvDist(S.data, S.D), 'HCA_distance_' + Tools.stamp() + '.csv');
  });

  view.querySelector('#hca-csv2').addEventListener('click', () => {
    if (!S.hc) { Tools.toast('先做图，再导出', true); return; }
    Tools.download(HCA.csvMerge(S.data, S.hc, S.lay, S.cl), 'HCA_tree_' + Tools.stamp() + '.csv');
  });

  function resetAll() {
    S.params = { dist: 'bray', link: 'average' };
    S.style = JSON.parse(JSON.stringify(PRESET));
    renderColors();
    syncDom();
    run();
    Tools.toast('已复原默认参数并重新聚类');
  }
  view.querySelector('#hca-preset').addEventListener('click', resetAll);
  view.querySelector('#hca-reset').addEventListener('click', resetAll);

  function saveAll() {
    try {
      localStorage.setItem('kunai.hca', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  }
  view.querySelector('#hca-save').addEventListener('click', saveAll);
  view.querySelector('#hca-save2').addEventListener('click', saveAll);

  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
  }

  ui.bind(S, (path) => {
    if (path === 'params.dist' || path === 'params.link') { run(); return; }
    paint();
  });

  ui.onExport(() => 'HCA_' + Tools.stamp());

  (async function init() {
    renderColors();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.hca') || 'null');
      if (saved && saved.style) {
        S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        renderColors();
        syncDom();
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
