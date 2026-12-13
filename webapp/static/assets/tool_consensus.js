/* 一致性聚类（数据作图卡片）
 *
 * 参数改动 → 重新抽样与聚类；换视图、改配色字号只重画。
 */
Pages.tool_consensus = function (view, it) {
  const VIEWS = [
    { k: 'heat', t: '图一' },
    { k: 'cdf', t: '图二' },
    { k: 'delta', t: '图三' },
    { k: 'track', t: '图四' },
  ];

  /* 四个视图的默认画布：热图要方，CDF/Delta 要宽，tracking 要矮 */
  const VIEW_SIZE = { heat: [760, 700], cdf: [760, 520], delta: [760, 520], track: [760, 460] };
  let sizeCustom = false;

  const PRESET = {
    width: 760, height: 700,
    title: '', showTitle: true, titleSize: 14,
    font: 'Arial', tickSize: 9, axisSize: 11,
    labelSize: 4.6, showLabels: true, showLegend: true,
    ramp: 'blue', lineColor: '#333333',
    xlab: 'consensus index', ylab: 'CDF',
    xlab2: 'k', ylab2: 'Relative change in area under CDF',
    xlab3: 'item',
    bg: '#ffffff', ink: '#333333',
  };

  const S = {
    rows: null, data: null, res: null, name: '', k: 4,
    view: 'heat',
    params: { standardize: false, dist: 'pearson', maxK: 6, reps: 10, frac: 0.8, method: 'pam' },
    style: JSON.parse(JSON.stringify(PRESET)),
    running: false, timer: null, elapsed: '',
  };

  const ui = TK.shell(view, {
    title: it.name || '一致性聚类',
    sub: '反复抽样重聚类，看哪些样本每次都待在一起：共识热图、CDF、Delta area、tracking plot',
  });

  /* 视图切换条 */
  (function injectStyle() {
    if (document.getElementById('cons-css')) return;
    const st = document.createElement('style');
    st.id = 'cons-css';
    st.textContent = '.cons-views{display:flex;gap:2px;flex-wrap:wrap;padding:0 0 8px;'
      + 'border-bottom:1px solid var(--line,#e8ecf3);margin-bottom:8px}'
      + '.cons-v{border:0;background:none;font:12.5px/1 inherit;color:#7b8496;padding:6px 14px;'
      + 'border-radius:6px;cursor:pointer}'
      + '.cons-v:hover{background:#f3f7fd}'
      + '.cons-v.on{background:#edf4ff;color:#2f6fe4;font-weight:600}';
    document.head.appendChild(st);
  })();

  const stage = view.querySelector('.tk-stage');
  const bar = document.createElement('div');
  bar.className = 'cons-views';
  bar.innerHTML = VIEWS.map((v) => '<button class="cons-v' + (v.k === S.view ? ' on' : '')
    + '" data-view="' + v.k + '">' + v.t + '</button>').join('');
  stage.insertBefore(bar, view.querySelector('#tk-plot'));
  bar.addEventListener('click', (e) => {
    const b = e.target.closest('.cons-v');
    if (!b) return;
    S.view = b.dataset.view;
    Array.from(bar.children).forEach((x) => x.classList.toggle('on', x === b));
    if (!sizeCustom && VIEW_SIZE[S.view]) {
      S.style.width = VIEW_SIZE[S.view][0];
      S.style.height = VIEW_SIZE[S.view][1];
      syncDom();
    }
    paint();
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({ key: 'params.standardize', label: '是否进行标准化', type: 'switch' }, S.params.standardize)
    + '<div class="tk-hint" style="margin:-4px 0 6px">打开后对每个基因做行内 z-score（只减均值除以标准差）；'
    + '若原始数据是计数，请先自行取 log，本工具不替你做。</div>'
    + TK.field({
      key: 'params.dist', label: '度量距离的方法', type: 'select',
      options: CONS.DISTS.map((d) => ({ v: d.v, t: d.t })),
      tip: '表达谱常规用 pearson（1 − 相关系数）；有大量离群值时可试 spearman。',
    }, S.params.dist)
    + TK.field({ key: 'params.maxK', label: '最大聚类数', type: 'number', num: true, step: 1, min: 2, max: 12 }, S.params.maxK)
    + TK.field({ key: 'params.reps', label: '重复抽样次数', type: 'number', num: true, step: 10, min: 2, max: 200,
      tip: '共识值只能是 1/reps 的整数倍；低于 20 台阶很粗，正式分析建议 50–100。' }, S.params.reps)
    + TK.field({ key: 'params.frac', label: '样本子集的比例', type: 'number', num: true, step: 0.05, min: 0.3, max: 1 }, S.params.frac)
    + TK.field({
      key: 'params.method', label: '聚类算法', type: 'select',
      options: CONS.CLUSTERS.map((d) => ({ v: d.v, t: d.t })),
      tip: 'pam 与 km 最常用；hc 在这类「一个大群 + 少量离群样本」的数据上会切出单点簇。',
    }, S.params.method)
    + TK.field({
      key: 'style.ramp', label: '热图颜色', type: 'select',
      options: [
        { v: 'blue', t: '默认（蓝白）' }, { v: 'red', t: '红白' },
        { v: 'green', t: '绿白' }, { v: 'viridis', t: 'viridis' },
      ],
    }, S.style.ramp)
    + TK.field({ key: 'style.__k', label: '热图显示第几 k 组', type: 'number', num: true, step: 1, min: 2, max: 12,
      tip: '默认用 Delta area 的拐点；改了立刻重画热图与 tracking 的分色。' }, S.k)
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="cons-preset">参数复原</button>'
    + '<button class="btn sm primary" id="cons-save">参数保存</button></div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="cons-name">文件名</label>'
    + '<input id="cons-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 10px">'
    + '<button class="btn sm primary" id="cons-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="cons-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="cons-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">行是基因、列是样本；聚类对象是列</span></div>'
    + '<textarea class="tk-input tk-area" id="cons-text" spellcheck="false" style="height:80px;margin-top:8px" '
    + 'placeholder="或直接粘贴：Tab 分隔，第一行是样本名，第一列是基因名"></textarea>'
    + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="cons-parse">解析粘贴内容</button></div>'
    + '<div id="cons-grid" style="margin-top:8px"></div>'
    + '<div class="tk-hint" id="cons-msg">基因名不能以数字开头（Excel 会把纯数字当数值），其余按原样参与计算。</div>'
    + '<div class="tk-row" style="margin-top:10px;flex-wrap:wrap">'
    + '<button class="btn sm primary cons-run">开始做图</button>'
    + '<button class="btn sm" id="cons-csv1">导出共识矩阵</button>'
    + '<button class="btn sm" id="cons-csv2">导出各 k 汇总</button></div>'
    + '<div class="tk-hint" id="cons-dirty" style="margin-top:6px"></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN = [0];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('标题设置',
      TK.field({ key: 'style.showTitle', label: '显示图标题', type: 'switch' }, S.style.showTitle)
      + TK.field({ key: 'style.title', label: '图标题', type: 'text' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 26, step: 0.5 }, S.style.titleSize))
    + sec('坐标轴设置',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: ['Arial', 'Times', 'Georgia', 'SimHei', 'Microsoft YaHei'],
      }, S.style.font)
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.axisSize', label: '轴标题字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.tickSize)
      + '</div>'
      + TK.field({ key: 'style.labelSize', label: '样本名字号', type: 'range', min: 3, max: 10, step: 0.2 }, S.style.labelSize)
      + TK.field({ key: 'style.showLabels', label: '显示样本名', type: 'switch' }, S.style.showLabels)
      + TK.field({ key: 'style.showLegend', label: '显示簇图例与色标', type: 'switch' }, S.style.showLegend))
    + sec('图形大小',
      '<div class="tk-hint" style="margin:0 0 6px">共识热图是方阵，画布接近正方形时格子最大。</div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.width', label: '宽度 px', type: 'number', num: true, step: 20, min: 360, max: 2000 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高度 px', type: 'number', num: true, step: 20, min: 320, max: 2000 }, S.style.height)
      + '</div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="cons-reset">参数复原</button>'
    + '<button class="btn sm primary" id="cons-save2">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>在做什么</b>：反复从全部样本里无放回抽 80%，用同一套参数聚成 k 类；'
    + '统计每一对样本被分到同一簇的次数，除以这两次都被抽中的次数，得到 0–1 的共识值。'
    + '共识值越接近 1，说明这对样本在各种抽样下都待在一起，这个分组越可靠。</p>'
    + '<p><b>四张图怎么配合着看</b>：</p>'
    + '<p>· <b>图一 共识热图</b>：颜色越深表示共识值越高。理想结果是沿对角线出现干净、边界清晰的方块——'
    + '有几个方块就是分成几类。方块内部颜色浅、边界模糊，说明该 k 下分组不稳。</p>'
    + '<p>· <b>图二 CDF</b>：每根线是一个 k。曲线越快升到 1、越靠左，说明共识值整体越高、分组越稳。'
    + 'k 增大时曲线整体左移是正常的（簇越多，任意两点越难同簇）。</p>'
    + '<p>· <b>图三 Delta area</b>：相邻两个 k 的 CDF 面积相对变化。它下降越快说明增加簇带来的收益越大；'
    + '曲线走平的那个 k 就是拐点（红虚线标出来了）。</p>'
    + '<p>· <b>图四 tracking plot</b>：每行是一个 k，每一列是同一个样本。上下对比能看出样本在哪个 k 上'
    + '换了组——换得越少，说明分组越稳定。</p>'
    + '<p><b>关于重复次数</b>：共识值只能取 0、1/R、2/R …，R 太小时台阶很粗，'
    + '热图会出现明显的等值色带。R=10 只够看趋势，正式分析建议 50–100（耗时按比例增加）。</p>'
    + '<p><b>关于算法</b>：pam 用真实样本作中心点、对离群值稳健；km 快但对初始化和离群值敏感；'
    + 'hc 在这类「一个大群 + 少量离群样本」的数据上会一路切出单点簇（因为平均连接的树是链状的），'
    + '属于方法本身的性质，不是实现问题。三种算法最后的归属都是对 1−共识矩阵再做平均连接层次聚类切 k，'
    + '与 ConsensusClusterPlus 的做法一致。</p>'
    + '<p><b>注意</b>：一致性聚类不给出「分几类最合适」的检验，delta 曲线的拐点只是经验判据；'
    + '最终选 k 要结合生物学解释、样本量与后续验证。共识值高只代表「重抽样下稳定」，不代表分组真实。</p>'
    + '<p><b>导出</b>：右上角 SVG / PNG / PDF / TIFF；「导出共识矩阵」给当前 k 的样本×样本矩阵与归属，'
    + '「导出各 k 汇总」给每个 k 的 CDF 面积、delta 与各簇样本数。</p>'
    + '</div>');

  /* ---------------- 计算 ---------------- */
  function run() {
    if (S.running || !S.data) return;
    S.running = true;
    const btns = view.querySelectorAll('.cons-run');
    btns.forEach((b) => { if (!b.dataset.label) b.dataset.label = b.textContent; b.disabled = true; b.textContent = '计算中…'; });
    const t0 = performance.now();
    try {
      const res = CONS.consensus(S.data, {
        maxK: S.params.maxK, reps: S.params.reps, frac: Number(S.params.frac),
        method: S.params.method, dist: S.params.dist, seed: 20261124,
      });
      S.res = res;
      S.k = Math.min(res.ks[res.ks.length - 1], Math.max(res.ks[0], res.bestK));
      S.elapsed = ((performance.now() - t0) / 1000).toFixed(2);
      S.style.__k = S.k;
      syncDom();

      const msg = view.querySelector('#cons-msg');
      if (msg) {
        msg.innerHTML = '读入 <b>' + S.data.n + '</b> 个样本 × <b>' + S.data.p + '</b> 个基因'
          + (S.data.droppedRows ? '；<b>' + S.data.droppedRows + '</b> 行含缺失值已剔除' : '')
          + '；每次抽样 ' + Math.round(res.frac * S.data.n) + ' 个样本';
      }
      const dirty = view.querySelector('#cons-dirty');
      if (dirty) dirty.textContent = '计算完成。换视图、配色、字号只重画。';

      paint();
      Tools.toast('完成：' + res.ks.length + ' 个 k，各 ' + res.reps + ' 次抽样');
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

  function scheduleRun() {
    clearTimeout(S.timer);
    S.timer = setTimeout(() => { if (S.data) run(); }, 420);
  }

  function sizesAt(k) {
    const cnt = {};
    const lab = S.res.assign[k];
    for (let i = 0; i < S.res.n; i++) cnt[lab[i]] = (cnt[lab[i]] || 0) + 1;
    return Object.keys(cnt).sort((a, b) => a - b).map((c) => cnt[c]).sort((a, b) => b - a);
  }

  function paint() {
    if (!S.res) return;
    const res = S.res;
    const k = Math.min(res.ks[res.ks.length - 1], Math.max(res.ks[0], Number(S.k) || res.bestK));
    let svg = '';
    try {
      if (S.view === 'heat') svg = CONSFIG.heatmap(res, k, S.style);
      else if (S.view === 'cdf') svg = CONSFIG.cdf(res, S.style);
      else if (S.view === 'delta') svg = CONSFIG.delta(res, S.style);
      else svg = CONSFIG.tracking(res, S.style);
    } catch (e) {
      console.error(e);
      svg = '<div class="tk-note" style="margin:20px">这个视图画不出来：' + TK.esc(e.message) + '</div>';
    }
    ui.setPlot(svg);

    ui.setChips('<span class="chip">样本 <b>' + res.n + '</b></span>'
      + '<span class="chip">基因 <b>' + S.data.p + '</b></span>'
      + '<span class="chip">k = 2–' + res.ks[res.ks.length - 1] + '</span>'
      + '<span class="chip">建议 k <b>' + res.bestK + '</b></span>');

    const el = document.getElementById('tk-status');
    if (el) {
      const distName = (CONS.DISTS.filter((d) => d.v === res.dist)[0] || {}).t || res.dist;
      const mName = CONS.CLUSTERS.filter((d) => d.v === res.method)[0];
      el.textContent = distName + ' + ' + (mName ? mName.t : res.method)
        + '｜' + res.n + ' 个样本，k=2–' + res.ks[res.ks.length - 1]
        + '，各 ' + res.reps + ' 次抽样（每次 ' + Math.round(res.frac * res.n) + ' 个样本，'
        + Math.round(res.frac * 100) + '%）'
        + '；当前 k=' + k + ' 的簇规模 ' + sizesAt(k).join(' + ')
        + '；Delta 面积 ' + res.ks.map((x) => res.delta[x].toFixed(3)).join(' / ')
        + (S.elapsed ? '；用时 ' + S.elapsed + 's' : '');
    }
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(aoa, label) {
    if (!aoa || aoa.length < 3) throw new Error('至少要有表头 + 2 行数据');
    S.rows = aoa;
    S.data = CONS.parse(aoa, { standardize: !!S.params.standardize });
    S.name = label;
    const el = view.querySelector('#cons-name');
    if (el) el.value = label;
    renderGrid();
  }

  function renderGrid() {
    const el = view.querySelector('#cons-grid');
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
      const d = await (await fetch('/static/tools/consensus/demo_data.json', { cache: 'no-store' })).json();
      setTable(d.rows, '示例 · 92 个样本 × 500 个基因');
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

  /* ---------------- 交互 ---------------- */
  view.querySelectorAll('.cons-run').forEach((b) => b.addEventListener('click', () => {
    if (!S.data) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    run();
  }));

  view.querySelector('#cons-pick').addEventListener('click', () => view.querySelector('#cons-drop').click());
  view.querySelector('#cons-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#cons-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelector('#cons-parse').addEventListener('click', () => {
    const txt = view.querySelector('#cons-text').value.trim();
    if (!txt) { Tools.toast('先把数据粘进来', true); return; }
    try {
      setTable(Tools.parseCsv(txt), '粘贴数据');
      run();
    } catch (e) { Tools.toast(e.message, true); }
  });

  view.querySelector('#cons-csv1').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先做图，再导出', true); return; }
    Tools.download(CONS.csvMatrix(S.res, Number(S.k) || S.res.bestK),
      'Consensus_matrix_k' + (Number(S.k) || S.res.bestK) + '_' + Tools.stamp() + '.csv');
  });

  view.querySelector('#cons-csv2').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先做图，再导出', true); return; }
    Tools.download(CONS.csvSummary(S.res), 'Consensus_summary_' + Tools.stamp() + '.csv');
  });

  function resetAll() {
    S.params = { standardize: false, dist: 'pearson', maxK: 6, reps: 10, frac: 0.8, method: 'pam' };
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    run();
    Tools.toast('已复原默认参数并重新计算');
  }
  view.querySelector('#cons-preset').addEventListener('click', resetAll);
  view.querySelector('#cons-reset').addEventListener('click', resetAll);

  function saveAll() {
    try {
      localStorage.setItem('kunai.consensus', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  }
  view.querySelector('#cons-save').addEventListener('click', saveAll);
  view.querySelector('#cons-save2').addEventListener('click', saveAll);

  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      if (el.dataset.bind === 'style.__k') { el.value = S.k; return; }
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
  }

  ui.bind(S, (path) => {
    if (path === 'style.width' || path === 'style.height') { sizeCustom = true; paint(); return; }
    if (path === 'style.__k') {
      const v = Number(S.style.__k);
      if (isFinite(v) && v >= 2) S.k = Math.round(v);
      paint();
      return;
    }
    if (/^params\.(dist|maxK|reps|frac|method|standardize)$/.test(path)) {
      if (path === 'params.standardize' && S.rows) setTable(S.rows, S.name);
      scheduleRun();
      return;
    }
    paint();
  });

  ui.onExport(() => 'Consensus_' + S.view + '_' + Tools.stamp());

  (async function init() {
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.consensus') || 'null');
      if (saved && saved.style) {
        S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    if (VIEW_SIZE[S.view]) {
      S.style.width = VIEW_SIZE[S.view][0];
      S.style.height = VIEW_SIZE[S.view][1];
      syncDom();
    }
    await loadDemo();
  })();
};
