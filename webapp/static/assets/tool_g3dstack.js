/* 3D 分组堆叠柱状图页面（科研作图 → 基础分析 / 3D）
 *
 * 数据：ID / group / 段列。group 在横轴，同一 group 的多个 ID 沿深度方向排开。
 */
Pages.tool_g3dstack = function (view, it) {
  const S = {
    t1: null, data: null, label: '',
    style: Object.assign({}, B3G.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '3D 分组堆叠柱状图',
    sub: 'group 在横轴、同组多个 ID 沿深度排开，每根柱由若干段叠成；斜投影，x 轴刻度保持水平',
  });

  /* ---------------- 页签 1 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="g3-name" class="tk-input" readonly placeholder="请输入内容"'
    + ' style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0">'
    + '<button class="btn sm primary" id="g3-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="g3-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="g3-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第 1 列 ID（个体）、第 2 列 group（横轴分组）、'
    + '第 3 列起每列一个段（A…E）。</span></div>'
    + '<div class="tk-hint" id="g3-dims" style="margin:6px 0 4px">未载入</div>'
    + '<div id="g3-grid"></div>'
    + '<div class="tk-hint" id="g3-msg">同一 (ID, group) 出现多行会相加；空行跳过并在状态栏报数。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="g3-run">上传</button>'
    + '<button class="btn sm" id="g3-csv">导出数据表</button></div>');

  /* ---------------- 页签 2 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '<summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('立体效果',
      TK.field({ key: 'style.barRatio', label: '柱宽', type: 'range', min: 0.2, max: 0.8, step: 0.02,
        tip: '柱宽 / 槽位，上限 64px。' }, S.style.barRatio)
      + TK.field({ key: 'style.depthX', label: '深度偏移（横向 px）', type: 'range', min: 10, max: 60, step: 1,
        tip: '偏移小于半个柱宽时，后排会被前排挡住；实际会按柱宽自动放大。' }, S.style.depthX)
      + TK.field({ key: 'style.depthY', label: '深度偏移（纵向 px）', type: 'range', min: 6, max: 40, step: 1 }, S.style.depthY)
      + TK.field({ key: 'style.topShade', label: '顶面提亮', type: 'range', min: 1, max: 1.5, step: 0.02 }, S.style.topShade)
      + TK.field({ key: 'style.sideShade', label: '侧面压暗', type: 'range', min: 0.5, max: 1, step: 0.02 }, S.style.sideShade)
      + TK.field({ key: 'style.whiteEdge', label: '段间白边', type: 'range', min: 0, max: 3, step: 0.2 }, S.style.whiteEdge))
    + sec('坐标轴',
      TK.field({ key: 'style.yTicks', label: '纵轴目标格数', type: 'range', min: 3, max: 10, step: 1,
        tip: '只作参考：实际档位会取整到 1/1.5/2/2.5/3/4/5/6/8/10 × 10ⁿ。' }, S.style.yTicks)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text', ph: '如 population' }, S.style.yTitle)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.xLabelSize', label: 'X 标签字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.xLabelSize)
      + TK.field({ key: 'style.zLabelSize', label: '排号说明字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.zLabelSize)
      + TK.field({ key: 'style.axisColor', label: '轴与文字颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.showGrid', label: '横向网格', type: 'switch' }, S.style.showGrid)
      + TK.field({ key: 'style.floorOn', label: '画地板', type: 'switch',
        tip: '一块浅色平行四边形，让柱子有"站住"的感觉。' }, S.style.floorOn)
      + TK.field({ key: 'style.floorColor', label: '地板颜色', type: 'color' }, S.style.floorColor))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(B3G.PALETTES).map((k) => ({ v: k, t: B3G.PALETTES[k].name })),
      }, S.style.palette)
      + '<div id="g3-colors" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 10px"><button class="btn sm" id="g3-random">随机变色</button></div>')
    + sec('标题与图例',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.showTotal', label: '柱顶写合计', type: 'switch' }, S.style.showTotal)
      + TK.field({ key: 'style.totalSize', label: '合计字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.totalSize)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 480 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 340 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="g3-preset">参数复原</button>'
    + '<button class="btn sm primary" id="g3-save">参数保存</button></div>');

  /* ---------------- 页签 3 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>三维只是"看得见厚度"</b>：这里用的是斜投影（深度向量固定），不是可旋转的透视。'
      + '好处是 x 轴刻度永远水平、不用在脑子里转坐标系；代价是<b>深度方向不保真</b>——'
      + '前后两排的同一高度在图上差了一个斜向位移，<b>别拿斜向距离当数值</b>。</p>'
    + '<p><b>group 与 ID 的分工</b>：group 在横轴（如 Asia / Europe），同一 group 下的多个 ID 沿深度前后排开。'
      + '柱顶合计是这一格的原始总和。图上方两行小字写明每排分别是哪几个 ID，因为同一排的 ID 在图上共用一条基线，'
      + '逐个标会叠在一起。</p>'
    + '<p><b>遮挡</b>：从前排往后画，近排自然盖住远排的下半截——这是三维柱的固有代价。'
      + '如果两排数据都要精确比，改用「矩阵堆叠柱状图」，那是平面摆法、没有遮挡。</p>'
    + '<p><b>读图边界</b>：① 段高按纵轴线性，这一点与平面堆叠柱一致；② 顶面/侧面只是明暗提示，不编码数值；'
      + '③ 只有一根柱、或所有 ID 都属于同一 group 时，深度轴只有一排，图会退化成平面堆叠柱。</p>'
    + '</div>');

  /* ---------------- 预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:90px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 7);
    const nRow = Math.min(rows.length - 1, 8);
    let h = '<div style="max-height:180px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v == null ? '' : v, j > 1 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 8 行。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#g3-grid');
    const dims = view.querySelector('#g3-dims');
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    if (el) el.innerHTML = gridOf(S.t1);
  }

  function renderColorRows() {
    const box = view.querySelector('#g3-colors');
    if (!box) return;
    if (!S.data || !S.data.segs.length) {
      box.innerHTML = '<div class="tk-hint">载入数据后，这里按段逐个给取色器。</div>';
      return;
    }
    const pal = B3G.PALETTES[S.style.palette] || B3G.PALETTES.original;
    box.innerHTML = S.data.segs.map((s, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:2px 0">'
      + '<label style="margin:0;font-size:11px">' + TK.esc(s) + '</label>'
      + '<input type="color" data-si="' + i + '" value="'
      + ((S.style.colors && S.style.colors[i]) || pal.colors[i % pal.colors.length]) + '" '
      + 'style="width:52px;height:22px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff"></div>').join('');
    box.querySelectorAll('input[data-si]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[+el.dataset.si] = el.value;
        paint();
      });
    });
  }

  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = B3G.parse(S.t1);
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
      ui.setPlot(B3G.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    ui.setChips('<span class="chip ok">分组 <b>' + d.nGroups + '</b></span>'
      + '<span class="chip">ID <b>' + d.nBars + '</b></span>'
      + '<span class="chip">段 <b>' + d.nSegs + '</b></span>'
      + '<span class="chip">深度排数 <b>' + d.layers + '</b></span>'
      + '<span class="chip">最高柱 <b>' + Math.round(d.maxTotal) + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nGroups + ' 个分组 × 最多 ' + d.layers + ' 排 = ' + d.nBars + ' 根柱，每根 '
      + d.nSegs + ' 段；合计最大 ' + Math.round(d.maxTotal) + '，纵轴到 ' + d.geo.yMax + '。'
      + '斜投影：深度方向不保真，前后排的同一高度在图上差一个斜向位移。用时 ' + ms + ' ms。');
  }

  function setTable(rows, label) {
    S.t1 = rows; S.label = label;
    const nameEl = view.querySelector('#g3-name');
    if (nameEl) nameEl.value = label;
    const msg = view.querySelector('#g3-msg');
    if (msg) {
      msg.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
        + Math.max(0, (rows[0] || []).length) + ' 列。';
    }
    renderGrid();
    run();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/g3dstack/demo_data.json')).json();
      setTable(d.rows, '示例数据（4 国 × 2 组 × 5 段）');
      const msg = view.querySelector('#g3-msg');
      if (msg) msg.innerHTML = '示例与卡片同源：Asia（South Korea、Saudi Arabia）与 Europe（Germany、France），'
        + '每组两个国家沿深度前后排开，A–E 五段堆叠。';
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      setTable(rows, file.name);
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  view.querySelector('#g3-pick').addEventListener('click', () => view.querySelector('#g3-drop').click());
  view.querySelector('#g3-demo').addEventListener('click', loadDemo);
  view.querySelector('#g3-run').addEventListener('click', run);
  view.querySelector('#g3-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(B3G.toCsv(S.data), 'g3d_stack_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#g3-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 170);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    S.style.colors = (S.data ? S.data.segs : []).map(rnd);
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已随机换色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#g3-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#g3-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.g3d_stack.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#g3-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => {
    paint();
    if (S.data) renderColorRows();
  });

  ui.onExport(() => 'g3d_stack_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.g3d_stack.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
