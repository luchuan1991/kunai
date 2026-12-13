/* 曼哈顿图 + SNP 密度组合图（数据作图卡片）
 *
 * 上半散点、下半密度带，共用一条基因组坐标。
 * 改配色、点大小、阈值、密度条高度只重画；
 * 改窗口大小要重算密度；改 -log10 或换数据要整体重算。
 */
Pages.tool_manhattandensity = function (view, it) {
  const PAL = ['#4C72B0', '#55A868', '#DD8452', '#8172B3', '#C44E52', '#937860'];

  const PRESET = {
    width: 760, height: 600,
    title: '', showTitle: true, titleSize: 14,
    xlab: 'Chromosome', ylab: '-log10(P)',
    font: 'Arial', axisSize: 11, tickSize: 9,
    pointSize: 1.6, opacity: 0.8,
    showGrid: true, showBands: false,
    showTh1: true, th1: '5e-8', showTh2: true, th2: '1e-5',
    hitN: 0,
    colors: PAL.slice(),
    ramp: 'ylorrd',
    showLegend: true,
    bg: '#ffffff', gridColor: '#efefef', axisColor: '#8c8c8c',
    bandColor: '#fafafa', emptyColor: '#f4f4f6', stripBorder: '#e0e0e4',
  };

  const S = {
    rows: null, res: null, dens: null, name: '',
    params: { log10: true, bin: 10000000, showDensity: true, densityH: 34, gap: 26 },
    style: JSON.parse(JSON.stringify(PRESET)),
    running: false,
    elapsed: '',
  };

  const ui = TK.shell(view, {
    title: it.name || '曼哈顿图 + SNP 密度',
    sub: '上曼哈顿下密度条，共用一条基因组坐标：峰落在稀疏区还是热点区，一眼能对上',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    '<div class="tk-hint" style="margin:0 0 6px">密度带横轴与上方散点严格对齐，窗口决定每格覆盖多少 bp。</div>'
    + TK.field({
      key: 'params.bin', label: '密度窗口', type: 'select',
      options: MHD.WINDOWS.map((w) => ({ v: String(w.v), t: w.t })),
      tip: '窗口越小格子越细。位点只有几万个时，1–2 Mb 的格子会细到看不清。',
    }, String(S.params.bin))
    + TK.field({ key: 'params.showDensity', label: '显示密度带', type: 'switch' }, S.params.showDensity)
    + TK.field({ key: 'params.densityH', label: '密度带高度', type: 'range', min: 12, max: 120, step: 2 }, S.params.densityH)
    + TK.field({ key: 'params.gap', label: '两图间距', type: 'range', min: 16, max: 60, step: 1 }, S.params.gap)
    + '<div class="tk-hint" style="margin-top:8px">间距这一格要放得下染色体编号，低于 16 会压到密度条上。</div>'
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="md-preset">参数复原</button>'
    + '<button class="btn sm primary" id="md-save">参数保存</button></div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="md-log10" style="white-space:nowrap">数据 -log10</label>'
    + '<label class="tk-switch" style="flex:0 0 38px"><input type="checkbox" id="md-log10" '
    + (S.params.log10 ? 'checked' : '') + '><i></i></label></div>'
    + '<div class="tk-field"><label for="md-name">文件名</label>'
    + '<input id="md-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 10px">'
    + '<button class="btn sm primary" id="md-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="md-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="md-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">前三列 SNP / Chromosome / Position，其后为 P 值</span></div>'
    + '<textarea class="tk-input tk-area" id="md-text" spellcheck="false" style="height:80px;margin-top:8px" '
    + 'placeholder="或直接粘贴：Tab 分隔，第一行是表头"></textarea>'
    + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="md-parse">解析粘贴内容</button></div>'
    + '<div id="md-grid" style="margin-top:8px"></div>'
    + '<div class="tk-hint" id="md-msg">同一批位点既画散点又统计密度，不需要准备两份数据。</div>'
    + '<div class="tk-row" style="margin-top:10px;flex-wrap:wrap">'
    + '<button class="btn sm primary md-run">开始绘图</button>'
    + '<button class="btn sm" id="md-csv">导出点位</button>'
    + '<button class="btn sm" id="md-csvd">导出密度</button></div>'
    + '<div class="tk-hint" id="md-dirty" style="margin-top:6px"></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN = [0];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图形颜色',
      '<div class="tk-hint" style="margin:0 0 6px">染色体按顺序轮换这几种颜色。</div>'
      + '<div id="md-colors" class="tk-grid2"></div>'
      + '<div class="tk-hint" style="margin:10px 0 2px">密度带色板（浅=稀疏，深=密集）</div>'
      + TK.field({
        key: 'style.ramp', label: '色板', type: 'select',
        options: [
          { v: 'ylorrd', t: '黄橙红' }, { v: 'blues', t: '蓝' },
          { v: 'greens', t: '绿' }, { v: 'viridis', t: 'viridis' },
        ],
      }, S.style.ramp)
      + '<div class="tk-grid2" style="margin-top:6px">'
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg)
      + TK.field({ key: 'style.emptyColor', label: '空格底色', type: 'color' }, S.style.emptyColor)
      + '</div>')
    + sec('散点与阈值设置',
      TK.field({ key: 'style.pointSize', label: '点大小', type: 'range', min: 0.8, max: 8, step: 0.2 }, S.style.pointSize)
      + TK.field({ key: 'style.opacity', label: '不透明度', type: 'range', min: 0.15, max: 1, step: 0.05 }, S.style.opacity)
      + TK.field({ key: 'style.showGrid', label: '显示横向网格', type: 'switch' }, S.style.showGrid)
      + TK.field({ key: 'style.showBands', label: '染色体交替底色', type: 'switch' }, S.style.showBands)
      + TK.field({ key: 'style.showLegend', label: '显示密度色标', type: 'switch' }, S.style.showLegend)
      + '<div class="tk-hint" style="margin:8px 0 4px">显著性阈值（超出纵轴范围时不画，状态栏会提示）</div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.showTh1', label: '全基因组显著线', type: 'switch' }, S.style.showTh1)
      + TK.field({ key: 'style.th1', label: '阈值 P', type: 'text' }, S.style.th1)
      + '</div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.showTh2', label: '提示性显著线', type: 'switch' }, S.style.showTh2)
      + TK.field({ key: 'style.th2', label: '阈值 P', type: 'text' }, S.style.th2)
      + '</div>'
      + TK.field({
        key: 'style.hitN', label: '标注前 N 个位点', type: 'number', num: true, step: 1, min: 0, max: 20,
        tip: '按纵坐标从高到低标 SNP 名，0 表示不标。',
      }, S.style.hitN))
    + sec('标题设置',
      TK.field({ key: 'style.showTitle', label: '显示图标题', type: 'switch' }, S.style.showTitle)
      + TK.field({ key: 'style.title', label: '图标题', type: 'text' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 26, step: 0.5 }, S.style.titleSize))
    + sec('坐标轴设置',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: ['Arial', 'Times', 'Georgia', 'SimHei', 'Microsoft YaHei'],
      }, S.style.font)
      + TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题（空=自动）', type: 'text' }, S.style.ylab)
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.axisSize', label: '轴标题字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.tickSize)
      + '</div>')
    + sec('图形大小',
      '<div class="tk-hint" style="margin:0 0 6px">组合图比单张曼哈顿图更方一些；改高度会自动重新分配上下两块。</div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.width', label: '宽度 px', type: 'number', num: true, step: 20, min: 420, max: 2400 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高度 px', type: 'number', num: true, step: 20, min: 320, max: 1600 }, S.style.height)
      + '</div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="md-reset">参数复原</button>'
    + '<button class="btn sm primary" id="md-save2">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图在做什么</b>：上方是常规曼哈顿图（横轴染色体拼接、纵轴 -log10(P)）；'
    + '下方是同一条基因组坐标上的 SNP 密度带，格子颜色越深表示该窗口内的 SNP 越多。</p>'
    + '<p><b>为什么要两张叠在一起</b>：GWAS 里的「假峰」经常来自基因分型芯片在某个区段探针密集，'
    + '而不是真实的关联信号。把密度放在峰底下，能立刻判断这个峰是不是落在 SNP 热点里；'
    + '反过来，显著的峰落在稀疏区（甚至近乎空白）时，说明信号只由极少数位点支撑，外推要谨慎。</p>'
    + '<p><b>怎么读</b>：密度带每格是一个窗口（默认 10 Mb），颜色按窗口内 SNP 数线性分档，'
    + '右侧色标给出 0 与最大值。空格填浅灰底色，表示该窗口没有位点（可能是组装缺口或未覆盖区）。</p>'
    + '<p><b>输入</b>：前三列固定为 SNP / Chromosome / Position，其后一列或多列 P 值'
    + '（多列取均值再转换）。列名不必完全一致，含 chromosome、position 即可被识别。'
    + '同一张表既供散点也供密度统计，不用上传两遍。</p>'
    + '<p><b>注意</b>：横轴是按各染色体最大位置拼接的示意坐标，不是等宽，也不代表物理距离；'
    + '密度统计的窗口大小写进图注（例如「SNP density (10-Mb windows)」），'
    + '不同窗口下色标上限不同，不能跨图直接比颜色深浅。</p>'
    + '<p><b>导出</b>：右上角 SVG / PNG / PDF / TIFF；「导出点位」给每行的 SNP、染色体、位置、P、'
    + '纵坐标与该点所在窗口的 SNP 数；「导出密度」给每个窗口的起止与计数。</p>'
    + '</div>');

  /* ---------------- 绘制 ---------------- */
  function thresholds() {
    const list = [];
    if (S.style.showTh1 !== false) list.push({ p: S.style.th1, label: 'P=' + S.style.th1, color: '#C44E52' });
    if (S.style.showTh2 !== false) list.push({ p: S.style.th2, label: 'P=' + S.style.th2, color: '#4C72B0' });
    if (!S.res) return list;
    return MANH.thresholdsOf(list, S.res);
  }

  function hits() {
    const n = Number(S.style.hitN) || 0;
    if (!S.res || n <= 0) return [];
    return MANH.topHits(S.res, n, null);
  }

  function rebuildDensity() {
    if (!S.res) return;
    S.dens = S.params.showDensity ? MHD.density(S.res, { bin: Number(S.params.bin) || 1e7 }) : null;
  }

  /* 版式参数在 params 里，绘图层读 style，这里合一份给图形用 */
  function figStyle() {
    return Object.assign({}, S.style, {
      showDensity: !!S.params.showDensity,
      densityH: Number(S.params.densityH) || 34,
      gap: Number(S.params.gap) || 26,
    });
  }

  /* 状态栏跟着当前状态走：换窗口、开关密度带之后数字必须同步，不能还留着上一次的 */
  function statusLine() {
    const res = S.res;
    if (!res) return '';
    const th = thresholds();
    const outOfRange = th.filter((t) => !t.inRange);
    const peak = MANH.topHits(res, 1, null)[0];
    let txt = res.n + ' 个位点 / ' + res.bands.length + ' 条染色体；最高 '
      + (res.log10 ? '-log10(P)' : 'P') + ' = ' + res.maxY.toFixed(2)
      + (peak ? '（' + peak.snp + '，' + peak.chr + ':' + Math.round(peak.pos) + '）' : '');

    if (S.dens) {
      const pw = MHD.peakWindow(S.dens);
      txt += '；密度窗口 ' + (S.dens.bin / 1e6) + ' Mb → ' + S.dens.cells + ' 格，窗口内最多 '
        + S.dens.maxCount + ' 个（' + pw.chr + '，' + (pw.from / 1e6).toFixed(0) + '–'
        + (pw.to / 1e6).toFixed(0) + ' Mb），空格占 ' + Math.round(S.dens.emptyPct * 100) + '%';
    }
    txt += (outOfRange.length ? '；阈值 ' + outOfRange.map((t) => t.label).join('、') + ' 超出纵轴范围，未绘制' : '')
      + (res.zeroP ? '；' + res.zeroP + ' 个 P=0 已按最小正 P 的 1/10 处理' : '')
      + (res.skipped ? '；' + res.skipped + ' 行缺染色体/位置/P 已跳过' : '')
      + (S.elapsed ? '；用时 ' + S.elapsed + 's' : '');
    return txt;
  }

  function paint() {
    if (!S.res) return;
    if (S.params.showDensity && !S.dens) rebuildDensity();
    ui.setPlot(MHDFIG.fig(S.res, S.dens, figStyle(), { thresholds: thresholds(), hits: hits() }));

    let chips = '<span class="chip">位点 <b>' + S.res.n + '</b></span>'
      + '<span class="chip">染色体 <b>' + S.res.bands.length + '</b></span>'
      + '<span class="chip">最高 <b>' + S.res.maxY.toFixed(2) + '</b></span>';
    if (S.dens) {
      chips += '<span class="chip">窗口峰值 <b>' + S.dens.maxCount + '</b> 个</span>';
    }
    ui.setChips(chips);
    const el = document.getElementById('tk-status');
    if (el) el.textContent = statusLine();
  }

  /* ---------------- 运行 ---------------- */
  function run() {
    if (S.running) return;
    if (!S.rows) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    S.running = true;
    const btns = view.querySelectorAll('.md-run');
    btns.forEach((b) => {
      if (!b.dataset.label) b.dataset.label = b.textContent;
      b.disabled = true;
      b.textContent = '计算中…';
    });
    const t0 = performance.now();
    try {
      const res = MANH.parse(S.rows, { log10: S.params.log10 });
      S.res = res;
      rebuildDensity();
      S.elapsed = ((performance.now() - t0) / 1000).toFixed(2);

      const hint = view.querySelector('#md-msg');
      if (hint) {
        hint.innerHTML = '读入 <b>' + res.n + '</b> 个位点，' + res.bands.length + ' 条染色体（'
          + res.bands.map((b) => b.chr).join(' ') + '）；P 值列 <b>' + TK.esc(res.pCols.join(' / ')) + '</b>';
      }
      const dirty = view.querySelector('#md-dirty');
      if (dirty) dirty.textContent = '当前结果已生效。改配色 / 点大小 / 密度带高度只重画。';

      paint();
      Tools.toast('完成：' + res.n + ' 个位点，' + res.bands.length + ' 条染色体');
    } catch (e) {
      console.error(e);
      S.res = null;
      S.dens = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(e.message) + '</div>');
      Tools.toast(e.message, true);
    } finally {
      S.running = false;
      btns.forEach((b) => { b.disabled = false; b.textContent = b.dataset.label || '开始绘图'; });
    }
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(aoa, label) {
    if (!aoa || aoa.length < 2) throw new Error('至少要有表头 + 1 行数据');
    S.rows = aoa;
    S.name = label;
    const el = view.querySelector('#md-name');
    if (el) el.value = label;
    renderGrid();
  }

  function renderGrid() {
    const el = view.querySelector('#md-grid');
    if (!el) return;
    if (!S.rows) { el.innerHTML = ''; return; }
    const rows = S.rows.slice(0, 9);
    const ncol = Math.min(6, rows[0] ? rows[0].length : 0);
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
          + (c >= 2 ? 'text-align:right' : '') + '">' + TK.esc(v.length > 13 ? v.slice(0, 12) + '…' : v) + '</td>');
      }
      h.push('</tr>');
    });
    h.push('</table></div>');
    el.innerHTML = h.join('');
  }

  async function loadDemo() {
    try {
      /* 组合图与单张曼哈顿图用同一份示例，不重复存 2 MB */
      const d = await (await fetch('/static/tools/manhattan/demo_data.json', { cache: 'no-store' })).json();
      setTable(d.rows, '示例 · 猪基因组 39895 个 SNP');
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
    const host = view.querySelector('#md-colors');
    if (!host) return;
    host.innerHTML = PAL.map((c, i) => TK.field({
      key: 'style.colors.' + i, label: '第 ' + (i + 1) + ' 色', type: 'color',
    }, S.style.colors[i] || c)).join('');
    TK.enhance(host);
  }

  /* ---------------- 交互 ---------------- */
  view.querySelectorAll('.md-run').forEach((b) => b.addEventListener('click', run));

  const log10El = view.querySelector('#md-log10');
  if (log10El) {
    log10El.addEventListener('change', () => {
      S.params.log10 = log10El.checked;
      const yl = String(S.style.ylab || '').trim();
      if (!yl || yl === '-log10(P)' || yl === 'P') {
        S.style.ylab = log10El.checked ? '-log10(P)' : 'P';
        syncDom();
      }
      if (S.rows) run();
    });
  }

  view.querySelector('#md-pick').addEventListener('click', () => view.querySelector('#md-drop').click());
  view.querySelector('#md-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#md-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelector('#md-parse').addEventListener('click', () => {
    const txt = view.querySelector('#md-text').value.trim();
    if (!txt) { Tools.toast('先把数据粘进来', true); return; }
    try {
      setTable(Tools.parseCsv(txt), '粘贴数据');
      run();
    } catch (e) { Tools.toast(e.message, true); }
  });

  view.querySelector('#md-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先做图，再导出', true); return; }
    Tools.download(MHD.csvPoints(S.res, S.dens), 'ManhattanDensity_points_' + Tools.stamp() + '.csv', 'text/csv');
  });

  view.querySelector('#md-csvd').addEventListener('click', () => {
    if (!S.dens) { Tools.toast('先做图，再导出', true); return; }
    Tools.download(MHD.csvDensity(S.dens), 'ManhattanDensity_windows_' + Tools.stamp() + '.csv', 'text/csv');
  });

  function resetAll() {
    S.params = { log10: S.params.log10, bin: 10000000, showDensity: true, densityH: 34, gap: 26 };
    S.style = JSON.parse(JSON.stringify(PRESET));
    renderColors();
    syncDom();
    rebuildDensity();
    paint();
    Tools.toast('已复原默认参数');
  }
  view.querySelector('#md-preset').addEventListener('click', resetAll);
  view.querySelector('#md-reset').addEventListener('click', resetAll);

  function saveAll() {
    try {
      localStorage.setItem('kunai.manhattandensity', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  }
  view.querySelector('#md-save').addEventListener('click', saveAll);
  view.querySelector('#md-save2').addEventListener('click', saveAll);

  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    const l = view.querySelector('#md-log10');
    if (l) l.checked = !!S.params.log10;
  }

  ui.bind(S, (path) => {
    /* 窗口大小变了要重新分格；其余参数只影响版式 */
    if (path === 'params.bin') { rebuildDensity(); paint(); return; }
    if (path === 'params.showDensity' && S.params.showDensity) rebuildDensity();
    paint();
  });

  ui.onExport(() => 'ManhattanDensity_' + Tools.stamp());

  (async function init() {
    renderColors();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.manhattandensity') || 'null');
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
