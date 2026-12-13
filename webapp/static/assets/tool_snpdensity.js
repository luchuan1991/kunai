/* SNP 密度图（数据作图卡片）
 *
 * 三列 SNP / Chromosome / Position，按窗口统计密度，画染色体 × 位置的热图。
 */
Pages.tool_snpdensity = function (view, it) {
  const PRESET = {
    binSize: 2e6, rowH: 12, rowGap: 2,
    width: 800, height: 0,
    title: '', showTitle: true, titleSize: 14,
    font: 'Arial', axisSize: 11, tickSize: 9,
    ramp: 'ylorrd', showLegend: true,
    bg: '#ffffff', emptyColor: '#f7f7f7', ink: '#333333', axisColor: '#b8b8b8',
  };

  const S = {
    rows: null, res: null, name: '',
    params: {},
    style: JSON.parse(JSON.stringify(PRESET)),
    running: false,
    statusText: '',
  };

  const ui = TK.shell(view, {
    title: it.name || 'SNP 密度图',
    sub: '一行一条染色体，颜色越深代表这个窗口里 SNP 越多',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="sd-name">文件名</label>'
    + '<input id="sd-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 10px">'
    + '<button class="btn sm primary" id="sd-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="sd-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="sd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">三列：SNP / Chromosome / Position</span></div>'
    + '<textarea class="tk-input tk-area" id="sd-text" spellcheck="false" style="height:80px;margin-top:8px" '
    + 'placeholder="或直接粘贴：Tab 分隔，第一行是表头"></textarea>'
    + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="sd-parse">解析粘贴内容</button></div>'
    + '<div id="sd-grid" style="margin-top:8px"></div>'
    + '<div class="tk-hint" id="sd-msg">只用前三列；后面的列会被忽略。</div>'
    + '<div class="tk-row" style="margin-top:10px;flex-wrap:wrap">'
    + '<button class="btn sm primary sd-run">开始绘图</button>'
    + '<button class="btn sm" id="sd-csv">导出密度表</button></div>'
    + '<div class="tk-hint" id="sd-dirty" style="margin-top:6px"></div>');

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
      TK.field({
        key: 'style.ramp', label: '配色方案', type: 'select',
        options: [
          { v: 'ylorrd', t: '黄 → 红（默认）' },
          { v: 'greens', t: '白 → 深绿' },
          { v: 'spectral', t: '黄绿 → 红' },
          { v: 'viridis', t: '紫 → 黄' },
        ],
        tip: '所有方案都是「浅 = 密度低，深 = 密度高」。',
      }, S.style.ramp)
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.emptyColor', label: '空格底色', type: 'color' }, S.style.emptyColor)
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg)
      + '</div>'
      + TK.field({ key: 'style.showLegend', label: '显示色标', type: 'switch' }, S.style.showLegend))
    + sec('分格与行',
      TK.field({
        key: 'style.binSize', label: '窗口大小（kb）', type: 'select',
        options: [
          { v: '500000', t: '0.5 Mb' },
          { v: '1000000', t: '1 Mb' },
          { v: '2000000', t: '2 Mb（默认）' },
          { v: '5000000', t: '5 Mb' },
          { v: '10000000', t: '10 Mb' },
        ],
        tip: '窗口越小格子越细、极端值越突出；窗口越大越平滑。改这一项要重新统计。',
      }, String(S.style.binSize))
      + TK.field({ key: 'style.rowH', label: '行高', type: 'range', min: 6, max: 30, step: 1 }, S.style.rowH)
      + TK.field({ key: 'style.rowGap', label: '行间距', type: 'range', min: 0, max: 10, step: 1 }, S.style.rowGap))
    + sec('标题设置',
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
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.ink', label: '文字颜色', type: 'color' }, S.style.ink)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor)
      + '</div>')
    + sec('图形大小',
      '<div class="tk-hint" style="margin:0 0 6px">高度填 0 表示按染色体条数自动算。</div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.width', label: '宽度 px', type: 'number', num: true, step: 20, min: 360, max: 2400 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高度 px（0=自动）', type: 'number', num: true, step: 20, min: 0, max: 2000 }, S.style.height)
      + '</div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="sd-preset">参数复原</button>'
    + '<button class="btn sm primary" id="sd-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图在做什么</b>：把每条染色体按固定窗口切开（默认 2 Mb 一格），数每个窗口里有几个 SNP，'
    + '用颜色深浅表示。一行一条染色体、横轴是染色体上的位置，所以一眼能看出哪条染色体、哪一段 SNP 密。</p>'
    + '<p><b>怎么读</b>：色带越深越密；整行发白说明这一段 SNP 稀疏（可能是组装缺口、'
    + '重复序列区或芯片覆盖不到的地方，不一定是生物学差异）。短染色体（X、Y）行本身就短，不要按行宽比较。</p>'
    + '<p><b>输入</b>：三列 SNP / Chromosome / Position，后面的列会被忽略。'
    + 'Position 单位是 bp，按数值直接分格。</p>'
    + '<p><b>窗口大小</b>：默认 2 Mb。改小（0.5 Mb）格子更细、局部热点更突出，但空格也会变多；'
    + '改大（5–10 Mb）更平滑，适合看染色体级别的高低。'
    + '色标上限是"单个窗口内的最大 SNP 数"，换窗口大小它会变，写图注时要连窗口大小一起写。</p>'
    + '<p><b>注意</b>：这是密度描述，不涉及显著性；同一窗口 SNP 多可能只是芯片在该区探针更密。</p>'
    + '<p><b>导出</b>：右上角 SVG / PNG / PDF / TIFF；「导出密度表」给 染色体 × 窗口 的原始计数。</p>'
    + '</div>');

  /* ---------------- 绘制 ---------------- */
  function paint() {
    if (!S.res) return;
    ui.setPlot(SNPDFIG.fig(S.res, S.style));
    ui.setChips('<span class="chip">SNP <b>' + S.res.n + '</b></span>'
      + '<span class="chip">染色体 <b>' + S.res.nChr + '</b></span>'
      + '<span class="chip">窗口 <b>' + (S.res.bin / 1e6) + ' Mb</b></span>'
      + '<span class="chip">峰值 <b>' + S.res.maxCount + '</b></span>');
    const el = document.getElementById('tk-status');
    if (el) el.textContent = S.statusText;
  }

  function run() {
    if (S.running) return;
    if (!S.rows) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    S.running = true;
    const btns = view.querySelectorAll('.sd-run');
    btns.forEach((b) => {
      if (!b.dataset.label) b.dataset.label = b.textContent;
      b.disabled = true;
      b.textContent = '统计中…';
    });
    const t0 = performance.now();
    try {
      const parsed = SNPD.parse(S.rows);
      const res = SNPD.grid(parsed, { binSize: Number(S.style.binSize) || 2e6 });
      S.res = res;
      const secs = ((performance.now() - t0) / 1000).toFixed(2);

      const densest = res.rows.slice().sort((a, b) => b.n - a.n)[0];
      S.statusText = res.n + ' 个 SNP / ' + res.nChr + ' 条染色体；窗口 '
        + (res.bin / 1e6) + ' Mb，共 ' + res.totalCells + ' 格；'
        + '单格最高 ' + res.maxCount + ' 个 SNP；SNP 最多的染色体：' + densest.chr
        + '（' + densest.n + ' 个）'
        + (res.skipped ? '；' + res.skipped + ' 行缺染色体/位置已跳过' : '')
        + '；用时 ' + secs + 's';

      const hint = view.querySelector('#sd-msg');
      if (hint) {
        hint.innerHTML = '读入 <b>' + res.n + '</b> 个 SNP，' + res.nChr + ' 条染色体（'
          + TK.esc(res.rows.map((r) => r.chr).join(' ')) + '）；最长 '
          + (res.maxLen / 1e6).toFixed(1) + ' Mb';
      }
      const dirty = view.querySelector('#sd-dirty');
      if (dirty) dirty.textContent = '当前结果已生效。改颜色 / 行高只重画，改窗口大小会重新统计。';

      paint();
      Tools.toast('完成：' + res.nChr + ' 条染色体，' + res.totalCells + ' 个窗口');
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
    const el = view.querySelector('#sd-name');
    if (el) el.value = label;
    renderGrid();
  }

  function renderGrid() {
    const el = view.querySelector('#sd-grid');
    if (!el) return;
    if (!S.rows) { el.innerHTML = ''; return; }
    const rows = S.rows.slice(0, 9);
    const ncol = Math.min(3, rows[0] ? rows[0].length : 0);
    const h = ['<div class="tk-hint" style="margin:0 0 4px">前 ' + Math.max(0, rows.length - 1) + ' 行（共 '
      + (S.rows.length - 1) + ' 行 × ' + (rows[0] ? rows[0].length : 0) + ' 列，仅前 3 列参与）</div>',
      '<div style="border:1px solid #e6e9f0;border-radius:6px;overflow:auto;max-height:190px">',
      '<table style="width:100%;border-collapse:collapse;font:10.5px/1.6 Consolas,monospace">'];
    rows.forEach((r, i) => {
      const bg = i === 0 ? '#f6f7f9' : (i % 2 ? '#fff' : '#fafbfd');
      h.push('<tr style="background:' + bg + '">');
      for (let c = 0; c < ncol; c++) {
        const v = r[c] == null ? '' : String(r[c]);
        h.push('<td style="padding:2px 6px;border-bottom:1px solid #f0f2f7;white-space:nowrap;'
          + (c >= 1 ? 'text-align:right' : '') + '">' + TK.esc(v.length > 14 ? v.slice(0, 13) + '…' : v) + '</td>');
      }
      h.push('</tr>');
    });
    h.push('</table></div>');
    el.innerHTML = h.join('');
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/snpdensity/demo_data.json', { cache: 'no-store' })).json();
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

  view.querySelectorAll('.sd-run').forEach((b) => b.addEventListener('click', run));

  view.querySelector('#sd-pick').addEventListener('click', () => view.querySelector('#sd-drop').click());
  view.querySelector('#sd-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#sd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelector('#sd-parse').addEventListener('click', () => {
    const txt = view.querySelector('#sd-text').value.trim();
    if (!txt) { Tools.toast('先把数据粘进来', true); return; }
    try {
      setTable(Tools.parseCsv(txt), '粘贴数据');
      run();
    } catch (e) { Tools.toast(e.message, true); }
  });

  view.querySelector('#sd-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先做图，再导出', true); return; }
    const lines = ['Chromosome,WindowStart,WindowEnd,SNPCount'];
    S.res.rows.forEach((r) => {
      r.cells.forEach((c, k) => {
        lines.push([r.chr, k * S.res.bin, (k + 1) * S.res.bin, c].join(','));
      });
    });
    Tools.download(lines.join('\n'), 'SNPdensity_' + Tools.stamp() + '.csv', 'text/csv');
  });

  view.querySelector('#sd-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.rows) run(); else paint();
    Tools.toast('已复原默认参数');
  });

  view.querySelector('#sd-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.snpdensity', JSON.stringify({ style: S.style }));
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
  }

  ui.bind(S, (path) => {
    if (path === 'style.binSize') { if (S.rows) run(); return; }
    paint();
  });

  ui.onExport(() => 'SNPdensity_' + Tools.stamp());

  (async function init() {
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.snpdensity') || 'null');
      if (saved && saved.style) {
        S.style = Object.assign(S.style, saved.style);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
