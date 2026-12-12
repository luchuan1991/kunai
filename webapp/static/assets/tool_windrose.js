/* 风玫瑰图（科研作图卡片）
 *
 * 三列长表（分组 / 风向 / 风速）进去，按风向分扇区、按风速分档堆叠，出极坐标玫瑰图。
 * 改直径、配色、字号、图例只重画；改风向间隔或风速分档要重算。
 */
Pages.tool_windrose = function (view, it) {
  const PAL = ['#efe6a6', '#d8e39a', '#a9d07a', '#6cb35a', '#3f8f47', '#2a6b38'];

  const PRESET = {
    diameter: 300, gap: 62,
    showRing: true, showSpoke: true, showAngleLabel: true, showRingLabel: true,
    showGroupTitle: true, showLegend: true,
    title: '', showTitle: true, titleSize: 15,
    font: 'Arial', groupSize: 13, angleSize: 10, ringSize: 9, legendSize: 10,
    colors: PAL.slice(),
    bg: '#ffffff', gridColor: '#dedede', frameColor: '#b8b8b8',
    width: 0, height: 0,
  };

  const S = {
    rows: null, res: null, name: '',
    params: { dirStep: '30', custom: 'N', binCount: 4, binWidth: 3, cuts: '0,4,8,12,16' },
    style: JSON.parse(JSON.stringify(PRESET)),
    running: false,
    statusText: '',
  };

  const ui = TK.shell(view, {
    title: it.name || '风玫瑰图',
    sub: '风向分扇区、风速分档堆叠，一图看清某个方位的风频与风速结构',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.dirStep', label: '风向间隔', type: 'select',
      options: [
        { v: '15', t: '15°（24 个方位）' },
        { v: '22.5', t: '22.5°（16 个方位）' },
        { v: '30', t: '30°（12 个方位，常用）' },
        { v: '45', t: '45°（8 个方位）' },
        { v: '90', t: '90°（4 个方位）' },
      ],
      tip: '每个方位的角度宽度。风向数据按落在哪个区间归入对应扇区。',
    }, S.params.dirStep)
    + TK.field({
      key: 'params.custom', label: '自定义间隔区间', type: 'select',
      options: [{ v: 'N', t: '否（自动等分）' }, { v: 'Y', t: '是（填切点）' }],
    }, S.params.custom)
    + '<div id="wr-auto-wrap">'
    + TK.field({ key: 'params.binCount', label: '风速区间数', type: 'number', num: true, step: 1, min: 1, max: 10 }, S.params.binCount)
    + TK.field({ key: 'params.binWidth', label: '风速间隔值 (m/s)', type: 'number', num: true, step: 0.5, min: 0.5, max: 20 }, S.params.binWidth)
    + '</div>'
    + '<div id="wr-cuts-wrap" style="display:none">'
    + TK.field({ key: 'params.cuts', label: '间隔切点', type: 'text', tip: '逗号分隔、必须递增，例如 0,4,8,12,16' }, S.params.cuts)
    + '</div>'
    + '<div class="tk-hint" id="wr-cuts-preview">—</div>'
    + '<div class="tk-row" style="margin-top:10px"><button class="btn sm primary wr-run" id="wr-next">下一步</button></div>'
    + '<div class="tk-hint" id="wr-param-hint" style="margin-top:6px"></div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="wr-name">文件名</label>'
    + '<input id="wr-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 10px">'
    + '<button class="btn sm primary" id="wr-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="wr-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-drop" id="wr-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">三列：分组 / 风向(0–360) / 风速</span></div>'
    + '<textarea class="tk-input tk-area" id="wr-text" spellcheck="false" style="height:96px;margin-top:8px" '
    + 'placeholder="或直接粘贴：分组 Tab 风向 Tab 风速，可带表头"></textarea>'
    + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="wr-parse">解析粘贴内容</button></div>'
    + '<div id="wr-grid" style="margin-top:8px"></div>'
    + '<div class="tk-hint" id="wr-msg">风向 0–360（0 与 360 都算正北）；风速大于最后一档上界的观测并入最后一档。</div>'
    + '<div class="tk-row" style="margin-top:10px;flex-wrap:wrap">'
    + '<button class="btn sm primary wr-run">开始做图</button>'
    + '<button class="btn sm" id="wr-csv">导出频次表</button></div>'
    + '<div class="tk-hint" id="wr-dirty" style="margin-top:6px"></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN = [0];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({
        key: 'style.diameter', label: '单图直径', type: 'range', min: 180, max: 520, step: 10,
        tip: '每个分组一个圆；组多时调小一点，整张图才不至于太宽。',
      }, S.style.diameter)
      + TK.field({ key: 'style.gap', label: '图间距', type: 'range', min: 0, max: 120, step: 2 }, S.style.gap)
      + TK.field({ key: 'style.showRing', label: '显示同心环', type: 'switch' }, S.style.showRing)
      + TK.field({ key: 'style.showSpoke', label: '显示方位辐条', type: 'switch' }, S.style.showSpoke)
      + TK.field({ key: 'style.showGroupTitle', label: '显示分组名', type: 'switch' }, S.style.showGroupTitle)
      + TK.field({ key: 'style.showAngleLabel', label: '显示方位标签', type: 'switch' }, S.style.showAngleLabel)
      + TK.field({ key: 'style.showRingLabel', label: '显示径向刻度', type: 'switch' }, S.style.showRingLabel))
    + sec('标题设置',
      TK.field({ key: 'style.showTitle', label: '显示图标题', type: 'switch' }, S.style.showTitle)
      + TK.field({ key: 'style.title', label: '图标题', type: 'text' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 24, step: 0.5 }, S.style.titleSize))
    + sec('坐标轴设置',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: ['Arial', 'Times', 'Georgia', 'SimHei', 'Microsoft YaHei'],
      }, S.style.font)
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.groupSize', label: '分组名字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.groupSize)
      + TK.field({ key: 'style.angleSize', label: '方位标签字号', type: 'range', min: 6, max: 18, step: 0.5 }, S.style.angleSize)
      + '</div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.ringSize', label: '径向刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.ringSize)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.legendSize)
      + '</div>')
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + '<div class="tk-hint" style="margin:0 0 6px">每档风速一个颜色，按顺序取用。</div>'
      + '<div id="wr-colors" class="tk-grid2"></div>'
      + '<div class="tk-grid2" style="margin-top:6px">'
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor)
      + '</div>'
      + TK.field({ key: 'style.frameColor', label: '外圈颜色', type: 'color' }, S.style.frameColor))
    + sec('图形大小',
      '<div class="tk-hint" style="margin:0 0 6px">宽度 / 高度填 0 表示按分组数与直径自动计算。</div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.width', label: '宽度 px', type: 'number', num: true, step: 20, min: 0, max: 2400 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高度 px', type: 'number', num: true, step: 20, min: 0, max: 2000 }, S.style.height)
      + '</div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="wr-preset">参数复原</button>'
    + '<button class="btn sm primary" id="wr-save">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图在做什么</b>：把一段时期内的风向、风速记录按方位聚合，每个方位画一根堆叠柱——'
    + '柱子伸得越远说明该方位的风越频繁，柱子里每层颜色代表一档风速，可以看出「哪个方向风多、'
    + '那个方向的风有多大」。</p>'
    + '<p><b>怎么读</b>：0° 在正上方（N），顺时针增加；径向长度 = 该方位的记录条数（频次）。'
    + '某一方位的柱子由浅到深堆叠，深色段越长，说明该方位的大风占比越高。</p>'
    + '<p><b>输入</b>：三列长表，每行一条记录：分组 / 风向 / 风速。风向取 0–360 的度数，'
    + '0 与 360 都表示正北；超过 360 会直接报错并指出行号，避免静默丢数。'
    + '风速单位与图例一致（默认 m/s），按数值分档。</p>'
    + '<p><b>分档</b>：不自定义时，按「风速区间数 × 风速间隔值」自动生成，起点为 0；'
    + '例如区间数 4、间隔值 3 得到 0–3 / 3–6 / 6–9 / ≥9。'
    + '自定义时直接填切点（如 0,4,8,12,16），必须递增；最后一档包含上界及以上。</p>'
    + '<p><b>注意</b>：径向刻度是<b>频次</b>（条数）而非百分比；若各组记录数不同，'
    + '圆的大小不可直接横向比较——需要比较时请把各组记录数补齐或改用百分比口径。</p>'
    + '<p><b>导出</b>：右上角 SVG / PNG / PDF / TIFF，PNG 与 PDF 默认 2 倍分辨率；'
    + '「导出频次表」可按 分组 × 方位 × 风速档 拿到计数。</p>'
    + '</div>');

  /* ---------------- 绘制 ---------------- */
  function paint() {
    if (!S.res) return;
    ui.setPlot(WRFIG.fig(S.res, S.style));
    const r = S.res;
    ui.setChips('<span class="chip">分组 <b>' + r.groups.length + '</b></span>'
      + '<span class="chip">记录 <b>' + r.n + '</b></span>'
      + '<span class="chip">方位 <b>' + r.nSectors + '</b></span>'
      + '<span class="chip">风速档 <b>' + r.nBins + '</b></span>');
    const el = document.getElementById('tk-status');
    if (el) el.textContent = S.statusText;
  }

  function updateCutsPreview() {
    const el = view.querySelector('#wr-cuts-preview');
    if (!el) return;
    const custom = S.params.custom === 'Y';
    view.querySelector('#wr-auto-wrap').style.display = custom ? 'none' : 'block';
    view.querySelector('#wr-cuts-wrap').style.display = custom ? 'block' : 'none';
    try {
      const cuts = custom ? WROSE.parseCuts(S.params.cuts) : WROSE.autoCuts(S.params.binCount, S.params.binWidth);
      el.innerHTML = '当前分档：<b>' + cuts.map(WROSE.trim).join(' / ') + '</b>（共 '
        + (cuts.length - 1) + ' 档，最后一档含其上界及以上）';
    } catch (e) {
      el.textContent = e.message;
    }
  }

  /* ---------------- 运行 ---------------- */
  function run() {
    if (S.running) return;
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    S.running = true;
    const btns = view.querySelectorAll('.wr-run');
    btns.forEach((b) => {
      if (!b.dataset.label) b.dataset.label = b.textContent;
      b.disabled = true;
      b.textContent = '计算中…';
    });
    const t0 = performance.now();
    try {
      const res = WROSE.compute(S.rows, {
        dirStep: Number(S.params.dirStep),
        custom: S.params.custom === 'Y',
        cuts: S.params.cuts,
        binCount: Number(S.params.binCount),
        binWidth: Number(S.params.binWidth),
      });
      S.res = res;
      const secs = ((performance.now() - t0) / 1000).toFixed(2);

      let peak = { g: '', a: 0, v: 0 };
      res.groups.forEach((g) => g.sectors.forEach((s) => {
        if (s.total > peak.v) peak = { g: g.name, a: s.start, v: s.total };
      }));
      S.statusText = res.groups.length + ' 个分组 / ' + res.n + ' 条记录；风向每 ' + res.step
        + '° 一个方位（' + res.nSectors + ' 个）；风速 ' + res.nBins + ' 档；'
        + '最多风频：' + peak.g + ' 的 ' + peak.a + '° 方位 ' + peak.v + ' 次'
        + (res.warnings.length ? '；' + res.warnings.join('；') : '')
        + '；用时 ' + secs + 's';

      const hint = view.querySelector('#wr-param-hint');
      if (hint) {
        hint.innerHTML = '识别到 <b>' + res.groups.length + '</b> 个分组、<b>' + res.n
          + '</b> 条记录；分档 <b>' + res.labels.join(' / ') + '</b>';
      }
      const dirty = view.querySelector('#wr-dirty');
      if (dirty) dirty.textContent = '当前结果已生效。改直径 / 配色 / 字号只重画。';

      updateCutsPreview();
      paint();
      Tools.toast('完成：' + res.groups.length + ' 个分组，' + res.nSectors + ' 个方位');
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

  /* ---------------- 数据入口 ---------------- */
  function setTable(aoa, label) {
    if (!aoa || aoa.length < 2) throw new Error('至少要有表头 + 1 行数据');
    S.rows = aoa;
    S.name = label;
    const el = view.querySelector('#wr-name');
    if (el) el.value = label;
    const msg = view.querySelector('#wr-msg');
    if (msg) {
      let n = 0;
      const names = {};
      let minS = Infinity, maxS = -Infinity;
      aoa.forEach((r, i) => {
        if (!r || i === 0) return;
        const d = WROSE.toNum(r[1]);
        const v = WROSE.toNum(r[2]);
        if (!isFinite(d) || !isFinite(v)) return;
        n++;
        const k = String(r[0] == null ? '' : r[0]).trim();
        names[k] = (names[k] || 0) + 1;
        if (v < minS) minS = v;
        if (v > maxS) maxS = v;
      });
      const list = Object.keys(names).map((k) => k + '(' + names[k] + ')').join('、');
      msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + n + ' 条记录，'
        + Object.keys(names).length + ' 个分组 —— ' + TK.esc(list)
        + '；风速 ' + (isFinite(minS) ? minS.toFixed(2) + '–' + maxS.toFixed(2) : '—');
    }
    renderGrid();
  }

  function renderGrid() {
    const el = view.querySelector('#wr-grid');
    if (!el) return;
    if (!S.rows) { el.innerHTML = ''; return; }
    const rows = S.rows.slice(0, 10);
    const h = ['<div class="tk-hint" style="margin:0 0 4px">前 ' + rows.length + ' 行预览（共 '
      + S.rows.length + ' 行）</div>',
      '<div style="border:1px solid #e6e9f0;border-radius:6px;overflow:auto;max-height:150px">',
      '<table style="width:100%;border-collapse:collapse;font:11px/1.7 Consolas,monospace">'];
    rows.forEach((r, i) => {
      const bg = i === 0 ? '#f6f7f9' : (i % 2 ? '#fff' : '#fafbfd');
      h.push('<tr style="background:' + bg + '"><td style="padding:2px 8px;color:#8b94a5;border-bottom:1px solid #f0f2f7">'
        + (i + 1) + '</td>');
      [0, 1, 2].forEach((c) => {
        h.push('<td style="padding:2px 8px;border-bottom:1px solid #f0f2f7'
          + (c ? ';text-align:right' : '') + '">' + TK.esc(r[c] == null ? '' : r[c]) + '</td>');
      });
      h.push('</tr>');
    });
    h.push('</table></div>');
    el.innerHTML = h.join('');
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/windrose/demo_data.json', { cache: 'no-store' })).json();
      setTable(d.rows, '示例 · 2 组 × 150 条记录');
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
    const host = view.querySelector('#wr-colors');
    if (!host) return;
    host.innerHTML = PAL.map((c, i) => TK.field({
      key: 'style.colors.' + i, label: '第 ' + (i + 1) + ' 档', type: 'color',
    }, S.style.colors[i] || c)).join('');
    TK.enhance(host);
  }

  /* ---------------- 交互 ---------------- */
  view.querySelectorAll('.wr-run').forEach((b) => b.addEventListener('click', run));
  view.querySelector('#wr-next').addEventListener('click', () => {
    if (!S.rows) {
      const tab = [...view.querySelectorAll('.tk-tab')].find((x) => x.textContent.trim() === '上传数据');
      if (tab) tab.click();
      Tools.toast('先在「上传数据」里载入三列数据', true);
      return;
    }
    run();
  });

  view.querySelector('#wr-pick').addEventListener('click', () => view.querySelector('#wr-drop').click());
  view.querySelector('#wr-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#wr-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelector('#wr-parse').addEventListener('click', () => {
    const txt = view.querySelector('#wr-text').value.trim();
    if (!txt) { Tools.toast('先把数据粘进来', true); return; }
    try {
      setTable(Tools.parseCsv(txt), '粘贴数据');
      run();
    } catch (e) { Tools.toast(e.message, true); }
  });

  view.querySelector('#wr-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先做图，再导出', true); return; }
    Tools.download(WROSE.csvOf(S.res), 'WindRose_' + Tools.stamp() + '.csv', 'text/csv');
  });

  view.querySelector('#wr-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    renderColors();
    syncDom();
    paint();
    Tools.toast('已复原默认参数');
  });

  view.querySelector('#wr-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.windrose', JSON.stringify({ style: S.style, params: S.params }));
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
    if (/^params\.(dirStep|binCount|binWidth|cuts|custom)$/.test(path)) {
      updateCutsPreview();
      if (S.res) run();
      return;
    }
    paint();
  });

  ui.onExport(() => 'WindRose_' + Tools.stamp());

  (async function init() {
    renderColors();
    updateCutsPreview();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.windrose') || 'null');
      if (saved && saved.style) {
        S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        renderColors();
        syncDom();
        updateCutsPreview();
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
