/* 面积图页面（科研作图 → 基础分析 / 线面图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图卡片分五组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 */
Pages.tool_area_overlap = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, ARO.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '面积图',
    sub: '多系列面积半透明叠加：重叠处自然变深，看得到彼此的高低关系',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第一列 x 标签，其余每列一个系列；'
    + '每列各自从基线填到自己的曲线，互不堆叠。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">缺测值处断口，不连假面。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ds-run">上传</button>'
    + '<button class="btn sm" id="ds-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置（五组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.tickColor', label: '刻度颜色', type: 'color' }, S.style.tickColor)
      + TK.field({ key: 'style.axisSize', label: '轴标题字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.axisSize))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '图标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: '如 Group' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: '如 Value' }, S.style.ylab))
    + sec('图形设置',
      TK.field({ key: 'style.fillAlpha', label: '填充不透明度', type: 'range', min: 0.1, max: 1, step: 0.02,
        tip: '原图实测各系列并不统一（a≈0.42 / b≈0.65 / c≈0.55），默认 0.5 取折中。' }, S.style.fillAlpha)
      + TK.field({ key: 'style.lineWidth', label: '面积描边宽', type: 'range', min: 0, max: 4, step: 0.2,
        tip: '0 = 只填色不描边（原图如此）。' }, S.style.lineWidth)
      + TK.field({ key: 'style.frame', label: '四周闭合边框', type: 'switch' }, S.style.frame)
      + TK.field({ key: 'style.frameColor', label: '边框颜色', type: 'color' }, S.style.frameColor)
      + TK.field({ key: 'style.grid', label: '显示横向网格', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.yHeadroom', label: 'Y 轴余量倍数', type: 'range', min: 1, max: 2, step: 0.02,
        tip: '1 = 不留额外余量，整齐刻度自己会留一点。' }, S.style.yHeadroom)
      + TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.legendSize))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(ARO.PALETTE_NAMES).map((k) => ({ v: k, t: ARO.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="gc-series" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin-top:4px"><button class="btn sm" id="gc-random">随机变色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 260 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：每个系列各自从基线 0 填到自己的曲线，'
      + '<b>半透明叠加</b>（不是堆叠）。重叠的地方颜色会自然加深，所以能同时看到几条曲线的相对高低。</p>'
    + '<p><b>和「填充面积图」的区别</b>：那张是单系列为主、不透明填充 + 顶部描边 + 数据点；'
      + '这张是<b>多系列半透明叠加</b>、四周闭合边框、带 Group / Value 轴标题，像 ggplot 的 '
      + '<code>geom_area(alpha=…)</code>。堆叠面积图又是另一回事（<code>area_percent</code> / 后端 area 卡）。</p>'
    + '<p><b>透明度为什么是折中值</b>：从截图反推，单层观测色 a=#F5C7AF、b=#ADB3AC、c=#A49288，'
      + '对应 alpha 分别约 0.42 / 0.65 / 0.55 —— <b>平台各系列并不一致</b>。'
      + '单一 alpha 只能取中间（默认 0.50），好处是重叠加深的关系与截图一致；'
      + '要更淡或更浓直接拖滑杆。</p>'
    + '<p><b>读图边界</b>：① 面积高度 = 该系列数值，但<b>面积不是可加的</b>（不是堆叠），'
      + '别把两块面积加起来当总量；② 重叠区颜色是混合色，<b>不能靠颜色深浅反推数值</b>，'
      + '要读值请看同一位置哪条曲线在上；③ 系列超过 4~5 条时颜色会互相糊在一起，'
      + '建议改用分面（每系列一块面板）或直接画折线。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:110px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 9);
    const nRow = Math.min(rows.length - 1, 10);
    let h = '<div style="max-height:200px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 10 行。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#ds-grid');
    const dims = view.querySelector('#ds-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 逐系列取色器 ---------------- */
  const PAL = {
    original: ARO.PALETTES.original.colors,
    tab10: ARO.PALETTES.tab10.colors,
    muted: ARO.PALETTES.muted.colors,
  };
  function colorOf(i) {
    const pal = PAL[S.style.palette] || PAL.original;
    return (S.style.colors && S.style.colors[i]) || pal[i % pal.length];
  }
  function renderColorRows() {
    const box = view.querySelector('#gc-series');
    if (!box) return;
    if (!S.data || !S.data.series.length) { box.innerHTML = '<div class="tk-hint">载入数据后，这里会按系列逐个给取色器。</div>'; return; }
    box.innerHTML = S.data.series.map((s, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:4px 0">'
      + '<label style="margin:0">' + TK.esc(s.name) + '：</label>'
      + '<input type="color" data-si="' + i + '" value="' + colorOf(i) + '" '
      + 'style="width:64px;height:26px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff">'
      + '</div>').join('');
    box.querySelectorAll('input[type=color]').forEach((el) => {
      el.addEventListener('input', () => {
        const i = +el.dataset.si;
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[i] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = ARO.parse(S.t1);
      paint();
      renderColorRows();
    } catch (err) {
      console.error(err);
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.data) return;
    const t0 = Date.now();
    try {
      ui.setPlot(ARO.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const peak = d.series.map((s) => {
      let best = { v: -Infinity, i: -1 };
      s.vals.forEach((v, i) => { if (isFinite(v) && v > best.v) best = { v, i }; });
      return { name: s.name, v: best.v, cat: best.i >= 0 ? d.cats[best.i] : '-' };
    }).reduce((a, b) => (b.v > a.v ? b : a), { name: '-', v: 0, cat: '-' });

    ui.setChips('<span class="chip ok">系列 <b>' + d.nSeries + '</b></span>'
      + '<span class="chip">类别 <b>' + d.nCat + '</b></span>'
      + '<span class="chip">最大 <b>' + d.vmax + '</b></span>'
      + '<span class="chip">纵轴 0~<b>' + d.yMax + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nSeries + ' 条面积半透明叠加，纵轴 0~' + d.yMax + '（步长 ' + d.yStep + '）；'
      + '最高点 ' + peak.name + ' 在 ' + peak.cat + ' 的 ' + peak.v + '。'
      + '用时 ' + ms + ' ms。' + (d.skipped ? ' 跳过 ' + d.skipped + ' 行空标签。' : ''));
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#ds-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#ds-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, (rows[0] || []).length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/areaoverlap/demo_data.json')).json();
      setT1(d.rows, '示例数据（4 系列 × 10 点）');
      view.querySelector('#ds-msg').innerHTML = '示例数据：0~9 十个位置、a/b/c/d 四个系列。'
        + '换自己的数据点「选择文件」或直接拖进来。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      setT1(rows, file.name);
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#ds-pick').addEventListener('click', () => view.querySelector('#dsd-drop').click());
  view.querySelector('#ds-demo').addEventListener('click', loadDemo);
  view.querySelector('#ds-run').addEventListener('click', run);
  view.querySelector('#ds-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(ARO.toCsv(S.data), 'area_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gc-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 170);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    S.style.colors = (S.data ? S.data.series : []).map(rnd);
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已随机换色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ds-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ds-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.area_overlap.style', JSON.stringify(S.style));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
    });
    view.querySelectorAll('[data-for]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.for);
      el.textContent = v == null ? '' : v;
    });
  }

  Tools.dropzone(view.querySelector('#dsd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => {
    paint();
    if (S.data) renderColorRows();
  });

  ui.onExport(() => 'area_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.area_overlap.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
