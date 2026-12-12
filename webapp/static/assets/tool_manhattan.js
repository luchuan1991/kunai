/* 方形曼哈顿图（科研作图卡片）
 *
 * 前三列 SNP / Chromosome / Position 固定，后面 1 到多列 P 值（多列取均值），
 * 默认 -log10 后沿染色体拼接成散点图。
 * 改配色、点大小、阈值只重画；改 -log10 或换数据要重算。
 */
Pages.tool_manhattan = function (view, it) {
  const PAL = ['#4C72B0', '#55A868', '#DD8452', '#8172B3', '#C44E52', '#937860'];

  const PRESET = {
    width: 760, height: 430,
    title: '', showTitle: true, titleSize: 14,
    xlab: 'Chromosome', ylab: '-log10(P)',
    font: 'Arial', axisSize: 11, tickSize: 9,
    pointSize: 1.8, opacity: 0.8,
    showGrid: true, showBands: false,
    showTh1: true, th1: '5e-8', showTh2: true, th2: '1e-5',
    hitN: 0,
    colors: PAL.slice(),
    bg: '#ffffff', gridColor: '#efefef', axisColor: '#8c8c8c', bandColor: '#fafafa',
  };

  const S = {
    rows: null, res: null, name: '',
    params: { log10: true },
    style: JSON.parse(JSON.stringify(PRESET)),
    running: false,
    statusText: '',
  };

  const ui = TK.shell(view, {
    title: it.name || '方形曼哈顿图',
    sub: '全基因组位点按染色体拼接，纵轴 -log10(P)，高的那些就是显著位点',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="mh-log10" style="white-space:nowrap">数据 -log10</label>'
    + '<label class="tk-switch" style="flex:0 0 38px"><input type="checkbox" id="mh-log10" '
    + (S.params.log10 ? 'checked' : '') + '><i></i></label></div>'
    + '<div class="tk-field"><label for="mh-name">文件名</label>'
    + '<input id="mh-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 10px">'
    + '<button class="btn sm primary" id="mh-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="mh-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="mh-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">前三列 SNP / Chromosome / Position，其后为 P 值</span></div>'
    + '<textarea class="tk-input tk-area" id="mh-text" spellcheck="false" style="height:80px;margin-top:8px" '
    + 'placeholder="或直接粘贴：Tab 分隔，第一行是表头"></textarea>'
    + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="mh-parse">解析粘贴内容</button></div>'
    + '<div id="mh-grid" style="margin-top:8px"></div>'
    + '<div class="tk-hint" id="mh-msg">多列 P 值会取均值再转 -log10；P=0 按 1e-300 处理。</div>'
    + '<div class="tk-row" style="margin-top:10px;flex-wrap:wrap">'
    + '<button class="btn sm primary mh-run">开始绘图</button>'
    + '<button class="btn sm" id="mh-csv">导出点位</button></div>'
    + '<div class="tk-hint" id="mh-dirty" style="margin-top:6px"></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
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
      + '<div id="mh-colors" class="tk-grid2"></div>'
      + '<div class="tk-grid2" style="margin-top:6px">'
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor)
      + '</div>')
    + sec('散点与阈值设置',
      TK.field({ key: 'style.pointSize', label: '点大小', type: 'range', min: 0.8, max: 8, step: 0.2 }, S.style.pointSize)
      + TK.field({ key: 'style.opacity', label: '不透明度', type: 'range', min: 0.15, max: 1, step: 0.05 }, S.style.opacity)
      + TK.field({ key: 'style.showGrid', label: '显示横向网格', type: 'switch' }, S.style.showGrid)
      + TK.field({ key: 'style.showBands', label: '染色体交替底色', type: 'switch' }, S.style.showBands)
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
      '<div class="tk-hint" style="margin:0 0 6px">位点多时建议加宽加高，点才不会叠成一片。</div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.width', label: '宽度 px', type: 'number', num: true, step: 20, min: 360, max: 2400 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高度 px', type: 'number', num: true, step: 20, min: 240, max: 1600 }, S.style.height)
      + '</div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="mh-preset">参数复原</button>'
    + '<button class="btn sm primary" id="mh-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图在做什么</b>：把每个位点按「染色体 + 染色体上的位置」排到横轴，纵轴是 '
    + '-log10(P)。染色体首尾相接、交替换色，所以能一眼看出哪条染色体上有高耸的峰。</p>'
    + '<p><b>怎么读</b>：峰越高越显著；峰的宽度反映连锁不平衡范围，单个孤立的点要谨慎看待。'
    + '横向虚线是全基因组显著阈值（常用 5×10⁻⁸），跨过它的位点通常才值得后续验证。</p>'
    + '<p><b>输入</b>：前三列固定为 SNP / Chromosome / Position，其后一列或多列 P 值'
    + '（多列取均值再转换）。列名不必完全一致，含 chromosome、position 即可被识别。</p>'
    + '<p><b>-log10 开关</b>：默认把 P 转成 -log10(P)；如果表里已经是 -log10 值，'
    + '把开关关掉，按原值画，纵轴标题也会自动改成 P。</p>'
    + '<p><b>注意</b>：横轴是按各染色体最大位置拼接的示意图，不是等宽，也不代表物理距离；'
    + '阈值为超出纵轴范围时不绘制，避免把图压扁——若要看 5×10⁻⁸ 的位置，'
    + '说明这批数据里没有达到该阈值的位点。</p>'
    + '<p><b>导出</b>：右上角 SVG / PNG / PDF / TIFF；「导出点位」给每行的 SNP、染色体、位置、P 与纵坐标。</p>'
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

  function paint() {
    if (!S.res) return;
    const th = thresholds();
    ui.setPlot(MANFIG.fig(S.res, S.style, { thresholds: th, hits: hits() }));
    ui.setChips('<span class="chip">位点 <b>' + S.res.n + '</b></span>'
      + '<span class="chip">染色体 <b>' + S.res.bands.length + '</b></span>'
      + '<span class="chip">最高 <b>' + S.res.maxY.toFixed(2) + '</b></span>');
    const el = document.getElementById('tk-status');
    if (el) el.textContent = S.statusText;
  }

  /* ---------------- 运行 ---------------- */
  function run() {
    if (S.running) return;
    if (!S.rows) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    S.running = true;
    const btns = view.querySelectorAll('.mh-run');
    btns.forEach((b) => {
      if (!b.dataset.label) b.dataset.label = b.textContent;
      b.disabled = true;
      b.textContent = '计算中…';
    });
    const t0 = performance.now();
    try {
      const res = MANH.parse(S.rows, { log10: S.params.log10 });
      S.res = res;
      const secs = ((performance.now() - t0) / 1000).toFixed(2);

      const th = thresholds();
      const outOfRange = th.filter((t) => !t.inRange);
      const peak = MANH.topHits(res, 1, null)[0];

      S.statusText = res.n + ' 个位点 / ' + res.bands.length + ' 条染色体；'
        + '最高 ' + (res.log10 ? '-log10(P)' : 'P') + ' = ' + res.maxY.toFixed(2)
        + (peak ? '（' + peak.snp + '，' + peak.chr + ':' + Math.round(peak.pos) + '）' : '')
        + '；P 值列：' + res.pCols.join(' / ')
        + (outOfRange.length ? '；阈值 ' + outOfRange.map((t) => t.label).join('、') + ' 超出纵轴范围，未绘制' : '')
        + (res.skipped ? '；' + res.skipped + ' 行缺染色体/位置/P 已跳过' : '')
        + '；用时 ' + secs + 's';

      const hint = view.querySelector('#mh-msg');
      if (hint) {
        hint.innerHTML = '读入 <b>' + res.n + '</b> 个位点，' + res.bands.length + ' 条染色体（'
          + res.bands.map((b) => b.chr).join(' ') + '）；P 值列 <b>' + TK.esc(res.pCols.join(' / ')) + '</b>';
      }
      const dirty = view.querySelector('#mh-dirty');
      if (dirty) dirty.textContent = '当前结果已生效。改配色 / 点大小 / 阈值只重画。';

      paint();
      Tools.toast('完成：' + res.n + ' 个位点，' + res.bands.length + ' 条染色体');
    } catch (e) {
      console.error(e);
      S.res = null;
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
    const el = view.querySelector('#mh-name');
    if (el) el.value = label;
    renderGrid();
  }

  function renderGrid() {
    const el = view.querySelector('#mh-grid');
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
    const host = view.querySelector('#mh-colors');
    if (!host) return;
    host.innerHTML = PAL.map((c, i) => TK.field({
      key: 'style.colors.' + i, label: '第 ' + (i + 1) + ' 色', type: 'color',
    }, S.style.colors[i] || c)).join('');
    TK.enhance(host);
  }

  /* ---------------- 交互 ---------------- */
  view.querySelectorAll('.mh-run').forEach((b) => b.addEventListener('click', run));

  const log10El = view.querySelector('#mh-log10');
  if (log10El) {
    log10El.addEventListener('change', () => {
      S.params.log10 = log10El.checked;
      /* 纵轴标题没被用户改过时，跟着开关走 */
      const yl = String(S.style.ylab || '').trim();
      if (!yl || yl === '-log10(P)' || yl === 'P') {
        S.style.ylab = log10El.checked ? '-log10(P)' : 'P';
        syncDom();
      }
      if (S.rows) run();
    });
  }

  view.querySelector('#mh-pick').addEventListener('click', () => view.querySelector('#mh-drop').click());
  view.querySelector('#mh-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#mh-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelector('#mh-parse').addEventListener('click', () => {
    const txt = view.querySelector('#mh-text').value.trim();
    if (!txt) { Tools.toast('先把数据粘进来', true); return; }
    try {
      setTable(Tools.parseCsv(txt), '粘贴数据');
      run();
    } catch (e) { Tools.toast(e.message, true); }
  });

  view.querySelector('#mh-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先做图，再导出', true); return; }
    Tools.download(MANH.csvOf(S.res), 'Manhattan_' + Tools.stamp() + '.csv', 'text/csv');
  });

  view.querySelector('#mh-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    renderColors();
    syncDom();
    paint();
    Tools.toast('已复原默认参数');
  });

  view.querySelector('#mh-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.manhattan', JSON.stringify({ style: S.style, params: S.params }));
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
    const l = view.querySelector('#mh-log10');
    if (l) l.checked = !!S.params.log10;
  }

  ui.bind(S, (path) => {
    if (/^style\.(th1|th2|showTh1|showTh2|hitN)$/.test(path)) { paint(); return; }
    paint();
  });

  ui.onExport(() => 'Manhattan_' + Tools.stamp());

  (async function init() {
    renderColors();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.manhattan') || 'null');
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
