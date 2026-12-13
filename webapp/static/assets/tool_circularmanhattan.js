/* 环形曼哈顿图（数据作图卡片）
 *
 * 外环标染色体，内圈由外向内依次是各 trait；点按染色体着色，长度 ∝ -log10(P)。
 */
Pages.tool_circularmanhattan = function (view, it) {
  const PAL = ['#E8B33A', '#55A868', '#4C72B0', '#C44E52', '#8172B3', '#DD8452', '#64B5CD', '#D65FA0'];

  const PRESET = {
    diameter: 440, width: 0, height: 0,
    bandW: 12, ringGap: 9, hole: 34, gapDeg: 1.6,
    title: '', showTitle: true, titleSize: 14,
    font: 'Arial', axisSize: 11, tickSize: 9,
    pointSize: 1.2, opacity: 0.7,
    showLabel: true, showTrackLabel: true, showBaseline: true,
    unifiedScale: false,
    colors: PAL.slice(),
    bg: '#ffffff', axisColor: '#d9d9d9', bandColor: '#17181a', ink: '#333333',
  };

  const S = {
    rows: null, res: null, name: '',
    params: { log10: true },
    style: JSON.parse(JSON.stringify(PRESET)),
    running: false,
    statusText: '',
  };

  const ui = TK.shell(view, {
    title: it.name || '环形曼哈顿图',
    sub: '同一批位点绕成环：外环是染色体，内圈由内向外依次是各表型',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="cm-log10" style="white-space:nowrap">数据 -log10</label>'
    + '<label class="tk-switch" style="flex:0 0 38px"><input type="checkbox" id="cm-log10" '
    + (S.params.log10 ? 'checked' : '') + '><i></i></label></div>'
    + '<div class="tk-field"><label for="cm-name">文件名</label>'
    + '<input id="cm-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 10px">'
    + '<button class="btn sm primary" id="cm-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="cm-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="cm-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">前三列 SNP / Chromosome / Position，其后每列一个 trait</span></div>'
    + '<textarea class="tk-input tk-area" id="cm-text" spellcheck="false" style="height:80px;margin-top:8px" '
    + 'placeholder="或直接粘贴：Tab 分隔，第一行是表头"></textarea>'
    + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="cm-parse">解析粘贴内容</button></div>'
    + '<div id="cm-grid" style="margin-top:8px"></div>'
    + '<div class="tk-hint" id="cm-msg">每列 trait 一圈，由外向内排列；点按染色体着色。</div>'
    + '<div class="tk-row" style="margin-top:10px;flex-wrap:wrap">'
    + '<button class="btn sm primary cm-run">开始绘图</button>'
    + '<button class="btn sm" id="cm-csv">导出点位</button></div>'
    + '<div class="tk-hint" id="cm-dirty" style="margin-top:6px"></div>');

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
      + '<div id="cm-colors" class="tk-grid2"></div>'
      + '<div class="tk-grid2" style="margin-top:6px">'
      + TK.field({ key: 'style.bandColor', label: '外环颜色', type: 'color' }, S.style.bandColor)
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg)
      + '</div>')
    + sec('圆环与散点',
      TK.field({ key: 'style.diameter', label: '图形直径', type: 'range', min: 240, max: 720, step: 10 }, S.style.diameter)
      + TK.field({ key: 'style.bandW', label: '外环粗细', type: 'range', min: 4, max: 28, step: 1 }, S.style.bandW)
      + TK.field({ key: 'style.ringGap', label: '圈间距', type: 'range', min: 2, max: 24, step: 1 }, S.style.ringGap)
      + TK.field({ key: 'style.hole', label: '中心留空半径', type: 'range', min: 0, max: 90, step: 2 }, S.style.hole)
      + TK.field({ key: 'style.gapDeg', label: '染色体间隙（度）', type: 'range', min: 0, max: 6, step: 0.2 }, S.style.gapDeg)
      + TK.field({ key: 'style.pointSize', label: '点大小', type: 'range', min: 0.6, max: 5, step: 0.2 }, S.style.pointSize)
      + TK.field({ key: 'style.opacity', label: '不透明度', type: 'range', min: 0.15, max: 1, step: 0.05 }, S.style.opacity)
      + TK.field({
        key: 'style.unifiedScale', label: '各圈共用纵轴', type: 'switch',
        tip: '关闭时每个 trait 各用自己的最大值，圈内更饱满；打开后三圈可比高度，但信号弱的圈会显得很扁。',
      }, S.style.unifiedScale)
      + TK.field({ key: 'style.showLabel', label: '显示染色体标号', type: 'switch' }, S.style.showLabel)
      + TK.field({ key: 'style.showTrackLabel', label: '显示圈名（trait）', type: 'switch' }, S.style.showTrackLabel)
      + TK.field({ key: 'style.showBaseline', label: '显示圈的基线', type: 'switch' }, S.style.showBaseline))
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
      + TK.field({ key: 'style.tickSize', label: '标号字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.tickSize)
      + '</div>'
      + TK.field({ key: 'style.ink', label: '文字颜色', type: 'color' }, S.style.ink)
      + TK.field({ key: 'style.axisColor', label: '基线颜色', type: 'color' }, S.style.axisColor))
    + sec('图形大小',
      '<div class="tk-hint" style="margin:0 0 6px">宽高填 0 表示按直径自动算（含标签留白）。</div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.width', label: '宽度 px', type: 'number', num: true, step: 20, min: 0, max: 2000 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高度 px', type: 'number', num: true, step: 20, min: 0, max: 2000 }, S.style.height)
      + '</div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="cm-preset">参数复原</button>'
    + '<button class="btn sm primary" id="cm-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图在做什么</b>：把线性排列的全基因组坐标绕成一圈。最外一条黑色环带按染色体分段、'
    + '段间留白，环外标染色体号；往里每一圈对应输入里的一列 trait。</p>'
    + '<p><b>怎么读</b>：角度 = 染色体上的位置，径向长度 = -log10(P)。'
    + '同一角度穿过几圈都长，说明这个位点在多个表型上都有信号（多效）；只有某一圈长，'
    + '说明是表型特异的。全基因组扫描时"环上一处凸起"比横轴图更容易看出成簇的峰。</p>'
    + '<p><b>纵轴口径</b>：默认每个 trait 各用自己的最大值，圈内更饱满；'
    + '打开「各圈共用纵轴」后三圈高度可直接比较，但信号弱的圈会显得很扁——'
    + '写图注时要说明用的是哪种。</p>'
    + '<p><b>输入</b>：前三列 SNP / Chromosome / Position，其后每列一个 trait（最多 8 列），'
    + '列名即圈名。</p>'
    + '<p><b>P=0 的处理</b>：下溢的 0 按「该列最小正 P 的 1/10」兜底，不会把环撑爆。</p>'
    + '<p><b>注意</b>：角度是按各染色体最大位置的比例分配的，短染色体（X、Y）扇区很窄；'
    + '位点极密时靠不透明度看密度。</p>'
    + '<p><b>导出</b>：右上角 SVG / PNG / PDF / TIFF。</p>'
    + '</div>');

  /* ---------------- 绘制 ---------------- */
  function paint() {
    if (!S.res) return;
    ui.setPlot(CMFIG.fig(S.res, S.style));
    ui.setChips('<span class="chip">位点 <b>' + S.res.n + '</b></span>'
      + '<span class="chip">圈 <b>' + S.res.traits.length + '</b></span>'
      + '<span class="chip">染色体 <b>' + S.res.bands.length + '</b></span>'
      + '<span class="chip">最高 <b>' + S.res.maxY.toFixed(2) + '</b></span>');
    const el = document.getElementById('tk-status');
    if (el) el.textContent = S.statusText;
  }

  function run() {
    if (S.running) return;
    if (!S.rows) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    S.running = true;
    const btns = view.querySelectorAll('.cm-run');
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

      S.statusText = res.n + ' 个位点 × ' + res.traits.length + ' 圈；'
        + '最高 ' + (res.log10 ? '-log10(P)' : 'P') + ' = ' + res.maxY.toFixed(2)
        + (res.peak ? '（' + res.peak.snp + '，' + res.peak.trait + '）' : '')
        + (res.zeroP ? '；' + res.zeroP + ' 个 P=0 已按列内最小正 P 的 1/10 处理' : '')
        + (res.dupPairs && res.dupPairs.length ? '；注意 ' + res.dupPairs.join('、') + ' 的 P 值几乎完全相同，两圈会重合' : '')
        + '；用时 ' + secs + 's';

      const hint = view.querySelector('#cm-msg');
      if (hint) {
        hint.innerHTML = '读入 <b>' + res.n + '</b> 个位点，' + res.bands.length + ' 条染色体；'
          + '圈（由内向外）：<b>' + TK.esc(res.traits.join(' / ')) + '</b>';
      }
      const dirty = view.querySelector('#cm-dirty');
      if (dirty) dirty.textContent = '当前结果已生效。改配色 / 尺寸只重画。';

      renderColors();
      paint();
      Tools.toast('完成：' + res.traits.length + ' 圈，' + res.n + ' 个位点');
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
    const el = view.querySelector('#cm-name');
    if (el) el.value = label;
    renderGrid();
  }

  function renderGrid() {
    const el = view.querySelector('#cm-grid');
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
      const d = await (await fetch('/static/tools/circularmanhattan/demo_data.json', { cache: 'no-store' })).json();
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
    const host = view.querySelector('#cm-colors');
    if (!host) return;
    host.innerHTML = S.style.colors.map((c, i) => TK.field({
      key: 'style.colors.' + i, label: '第 ' + (i + 1) + ' 色', type: 'color',
    }, c)).join('');
    TK.enhance(host);
  }

  view.querySelectorAll('.cm-run').forEach((b) => b.addEventListener('click', run));

  const log10El = view.querySelector('#cm-log10');
  if (log10El) {
    log10El.addEventListener('change', () => {
      S.params.log10 = log10El.checked;
      if (S.rows) run();
    });
  }

  view.querySelector('#cm-pick').addEventListener('click', () => view.querySelector('#cm-drop').click());
  view.querySelector('#cm-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#cm-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelector('#cm-parse').addEventListener('click', () => {
    const txt = view.querySelector('#cm-text').value.trim();
    if (!txt) { Tools.toast('先把数据粘进来', true); return; }
    try {
      setTable(Tools.parseCsv(txt), '粘贴数据');
      run();
    } catch (e) { Tools.toast(e.message, true); }
  });

  view.querySelector('#cm-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先做图，再导出', true); return; }
    Tools.download(MMANH.csvOf(S.res), 'CircularManhattan_' + Tools.stamp() + '.csv', 'text/csv');
  });

  view.querySelector('#cm-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    renderColors();
    syncDom();
    paint();
    Tools.toast('已复原默认参数');
  });

  view.querySelector('#cm-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.circularmanhattan', JSON.stringify({ style: S.style, params: S.params }));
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
    const l = view.querySelector('#cm-log10');
    if (l) l.checked = !!S.params.log10;
  }

  ui.bind(S, () => paint());
  ui.onExport(() => 'CircularManhattan_' + Tools.stamp());

  (async function init() {
    renderColors();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.circularmanhattan') || 'null');
      if (saved && saved.style) {
        S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
