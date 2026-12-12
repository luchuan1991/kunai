/* 多轨方形曼哈顿图（科研作图卡片）
 *
 * 一批位点在多个 trait 上的 -log10(P) 叠在一张图里，按 trait 分色；
 * 底部染色体色带用来对齐分区。
 */
Pages.tool_multimanhattan = function (view, it) {
  const TC = ['#C44E52', '#E8B33A', '#55A868', '#4C72B0', '#8172B3', '#DD8452'];
  const BC = ['#E8B33A', '#55A868', '#4C72B0', '#C44E52', '#8172B3', '#DD8452', '#64B5CD', '#D65FA0'];

  const PRESET = {
    width: 760, height: 460,
    title: '', showTitle: true, titleSize: 14,
    xlab: 'Chromosome', ylab: '',
    font: 'Arial', axisSize: 11, tickSize: 9,
    pointSize: 1.4, opacity: 0.5,
    showGrid: true, showBand: true, showLegend: true,
    colors: TC.slice(), bandColors: BC.slice(),
    bg: '#ffffff', gridColor: '#f0f0f0', axisColor: '#8c8c8c',
  };

  const S = {
    rows: null, res: null, name: '',
    params: { log10: true },
    style: JSON.parse(JSON.stringify(PRESET)),
    running: false,
    statusText: '',
  };

  const ui = TK.shell(view, {
    title: it.name || '多轨方形曼哈顿图',
    sub: '同一批位点在多个表型上的信号叠在一张图里，按 trait 分色',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="mm-log10" style="white-space:nowrap">数据 -log10</label>'
    + '<label class="tk-switch" style="flex:0 0 38px"><input type="checkbox" id="mm-log10" '
    + (S.params.log10 ? 'checked' : '') + '><i></i></label></div>'
    + '<div class="tk-field"><label for="mm-name">文件名</label>'
    + '<input id="mm-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 10px">'
    + '<button class="btn sm primary" id="mm-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="mm-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="mm-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">前三列 SNP / Chromosome / Position，其后每列一个 trait</span></div>'
    + '<textarea class="tk-input tk-area" id="mm-text" spellcheck="false" style="height:80px;margin-top:8px" '
    + 'placeholder="或直接粘贴：Tab 分隔，第一行是表头"></textarea>'
    + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="mm-parse">解析粘贴内容</button></div>'
    + '<div id="mm-grid" style="margin-top:8px"></div>'
    + '<div class="tk-hint" id="mm-msg">每列 trait 一个颜色；P=0（软件下溢）按该列最小正 P 的 1/10 兜底。</div>'
    + '<div class="tk-row" style="margin-top:10px;flex-wrap:wrap">'
    + '<button class="btn sm primary mm-run">开始绘图</button>'
    + '<button class="btn sm" id="mm-csv">导出点位</button></div>'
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
    sec('图形颜色',
      '<div class="tk-hint" style="margin:0 0 6px">每个 trait 一个颜色，按列顺序取用。</div>'
      + '<div id="mm-colors" class="tk-grid2"></div>'
      + '<div class="tk-row" style="margin:8px 0 4px"><span class="tk-hint" style="margin:0">染色体色带</span>'
      + '<button class="btn sm" id="mm-band" style="margin-left:auto">换一组</button></div>'
      + '<div id="mm-bands" class="tk-grid2"></div>'
      + '<div class="tk-grid2" style="margin-top:6px">'
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor)
      + '</div>')
    + sec('散点',
      TK.field({ key: 'style.pointSize', label: '点大小', type: 'range', min: 0.8, max: 6, step: 0.2 }, S.style.pointSize)
      + TK.field({ key: 'style.opacity', label: '不透明度', type: 'range', min: 0.15, max: 1, step: 0.05 }, S.style.opacity)
      + TK.field({ key: 'style.showGrid', label: '显示横向网格', type: 'switch' }, S.style.showGrid)
      + TK.field({ key: 'style.showBand', label: '显示染色体色带', type: 'switch' }, S.style.showBand)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend))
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
      '<div class="tk-hint" style="margin:0 0 6px">位点多、trait 多时建议加宽加高，点才不会糊成一片。</div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.width', label: '宽度 px', type: 'number', num: true, step: 20, min: 360, max: 2400 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高度 px', type: 'number', num: true, step: 20, min: 260, max: 1600 }, S.style.height)
      + '</div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="mm-preset">参数复原</button>'
    + '<button class="btn sm primary" id="mm-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>与单轨曼哈顿图的区别</b>：单轨把多列 P 值取均值后画一组点；'
    + '这里<b>每个 trait 单独画一组点、单独配色</b>，能同时看出"同一个位点在不同表型上强不强"，'
    + '也能看出不同表型的信号是否落在同一区域。</p>'
    + '<p><b>怎么读</b>：同一个 x 位置上竖着的一串点，就是同一位点在各个 trait 上的高度。'
    + '某个 trait 的峰在别的 trait 上也高，说明这个位点可能是多效的；只有一个 trait 高，说明是表型特异的。</p>'
    + '<p><b>输入</b>：前三列 SNP / Chromosome / Position，其后<b>每列一个 trait</b>，最多 8 列。'
    + '列名就是图例里的名字。</p>'
    + '<p><b>P=0 的处理</b>：GWAS 软件常把极显著的位点写成 0（下溢），直接取 -log10 会变成无穷大、'
    + '把纵轴拉到几百。这里按「该列最小正 P 的 1/10」兜底，纵轴只会比真实最高点高一点，'
    + '状态栏会报有多少个 0 被这样处理。</p>'
    + '<p><b>注意</b>：横轴是按各染色体最大位置拼接的示意坐标；点很密时靠不透明度叠加看密度，'
    + '调低不透明度更容易看出重叠。</p>'
    + '<p><b>导出</b>：右上角 SVG / PNG / PDF / TIFF；「导出点位」给每个 SNP 在各 trait 上的纵坐标。</p>'
    + '</div>');

  /* ---------------- 绘制 ---------------- */
  function paint() {
    if (!S.res) return;
    ui.setPlot(MMFIG.fig(S.res, S.style, {}));
    ui.setChips('<span class="chip">位点 <b>' + S.res.n + '</b></span>'
      + '<span class="chip">轨迹 <b>' + S.res.traits.length + '</b></span>'
      + '<span class="chip">点 <b>' + S.res.nDraw + '</b></span>'
      + '<span class="chip">最高 <b>' + S.res.maxY.toFixed(2) + '</b></span>');
    const el = document.getElementById('tk-status');
    if (el) el.textContent = S.statusText;
  }

  function run() {
    if (S.running) return;
    if (!S.rows) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    S.running = true;
    const btns = view.querySelectorAll('.mm-run');
    btns.forEach((b) => {
      if (!b.dataset.label) b.dataset.label = b.textContent;
      b.disabled = true;
      b.textContent = '计算中…';
    });
    const t0 = performance.now();
    try {
      const res = MMANH.parse(S.rows, { log10: S.params.log10 });
      S.res = res;
      const secs = ((performance.now() - t0) / 1000).toFixed(2);

      S.statusText = res.n + ' 个位点 × ' + res.traits.length + ' 个 trait（共 ' + res.nDraw + ' 个点）；'
        + '最高 ' + (res.log10 ? '-log10(P)' : 'P') + ' = ' + res.maxY.toFixed(2)
        + (res.peak ? '（' + res.peak.snp + '，' + res.peak.trait + '）' : '')
        + (res.zeroP ? '；' + res.zeroP + ' 个 P=0 已按列内最小正 P 的 1/10 处理' : '')
        + (res.dupPairs && res.dupPairs.length ? '；注意 ' + res.dupPairs.join('、') + ' 的 P 值几乎完全相同，图中会重叠成一种颜色' : '')
        + (res.skipped ? '；' + res.skipped + ' 行缺值已跳过' : '')
        + '；用时 ' + secs + 's';

      const hint = view.querySelector('#mm-msg');
      if (hint) {
        hint.innerHTML = '读入 <b>' + res.n + '</b> 个位点，trait 列 <b>'
          + TK.esc(res.traits.join(' / ')) + '</b>；' + res.bands.length + ' 条染色体（'
          + TK.esc(res.bands.map((b) => b.chr).join(' ')) + '）';
      }
      const dirty = view.querySelector('#mm-dirty');
      if (dirty) dirty.textContent = '当前结果已生效。改配色 / 点大小只重画。';

      renderColors();
      paint();
      Tools.toast('完成：' + res.traits.length + ' 条轨迹，' + res.nDraw + ' 个点');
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

  function setTable(aoa, label) {
    if (!aoa || aoa.length < 2) throw new Error('至少要有表头 + 1 行数据');
    S.rows = aoa;
    S.name = label;
    const el = view.querySelector('#mm-name');
    if (el) el.value = label;
    renderGrid();
  }

  function renderGrid() {
    const el = view.querySelector('#mm-grid');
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
          + (c >= 2 ? 'text-align:right' : '') + '">' + TK.esc(v.length > 12 ? v.slice(0, 11) + '…' : v) + '</td>');
      }
      h.push('</tr>');
    });
    h.push('</table></div>');
    el.innerHTML = h.join('');
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/multimanhattan/demo_data.json', { cache: 'no-store' })).json();
      setTable(d.rows, '示例 · 猪基因组 39895 个 SNP × 3 trait');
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
    const host = view.querySelector('#mm-colors');
    if (!host) return;
    const n = S.res ? Math.max(S.res.traits.length, 3) : 3;
    const names = S.res ? S.res.traits : ['trait1', 'trait2', 'trait3'];
    let html = '';
    for (let i = 0; i < Math.min(6, Math.max(3, n)); i++) {
      html += TK.field({
        key: 'style.colors.' + i, label: names[i] || ('第 ' + (i + 1) + ' 条'), type: 'color',
      }, S.style.colors[i] || TC[i % TC.length]);
    }
    host.innerHTML = html;
    TK.enhance(host);

    const bh = view.querySelector('#mm-bands');
    if (bh) {
      bh.innerHTML = S.style.bandColors.map((c, i) => TK.field({
        key: 'style.bandColors.' + i, label: '色带 ' + (i + 1), type: 'color',
      }, c)).join('');
      TK.enhance(bh);
    }
  }

  view.querySelectorAll('.mm-run').forEach((b) => b.addEventListener('click', run));

  const log10El = view.querySelector('#mm-log10');
  if (log10El) {
    log10El.addEventListener('change', () => {
      S.params.log10 = log10El.checked;
      if (S.rows) run();
    });
  }

  view.querySelector('#mm-pick').addEventListener('click', () => view.querySelector('#mm-drop').click());
  view.querySelector('#mm-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#mm-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelector('#mm-parse').addEventListener('click', () => {
    const txt = view.querySelector('#mm-text').value.trim();
    if (!txt) { Tools.toast('先把数据粘进来', true); return; }
    try {
      setTable(Tools.parseCsv(txt), '粘贴数据');
      run();
    } catch (e) { Tools.toast(e.message, true); }
  });

  view.querySelector('#mm-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先做图，再导出', true); return; }
    Tools.download(MMANH.csvOf(S.res), 'MultiManhattan_' + Tools.stamp() + '.csv', 'text/csv');
  });

  view.querySelector('#mm-band').addEventListener('click', () => {
    /* 简单换个起点，色带顺序整体轮转一位 */
    S.style.bandColors = S.style.bandColors.slice(1).concat(S.style.bandColors.slice(0, 1));
    renderColors();
    paint();
  });

  view.querySelector('#mm-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    renderColors();
    syncDom();
    paint();
    Tools.toast('已复原默认参数');
  });

  view.querySelector('#mm-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.multimanhattan', JSON.stringify({ style: S.style, params: S.params }));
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
    const l = view.querySelector('#mm-log10');
    if (l) l.checked = !!S.params.log10;
  }

  ui.bind(S, () => paint());
  ui.onExport(() => 'MultiManhattan_' + Tools.stamp());

  (async function init() {
    renderColors();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.multimanhattan') || 'null');
      if (saved && saved.style) {
        S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
