/* 跨度图（极坐标）页面
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图分六组：标题设置 / X轴设置 / Y轴设置 / 图例设置 / 图形颜色 / 图形大小。
 */
Pages.tool_spanpolar = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, KDG.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '跨度图（极坐标）',
    sub: '每行一片扇叶：从起始值长到终止值，颜色由第三个值决定（viridis 色标）',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">5 列：分组 / 标签 / 起始值 / 终止值 / 着色值；'
    + '4 列（无着色值）按终止值着色；3 列（分组 / 标签 / 值）从 0 长到该值。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">分组或标签为空、数值非数字的行会跳过并报数。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ds-run">上传</button>'
    + '<button class="btn sm" id="ds-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置（六组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('标题设置',
      TK.field({ key: 'style.titleText', label: '图标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.subText', label: '副标题', type: 'text', ph: '留空则不画' }, S.style.subText)
      + TK.field({ key: 'style.subSize', label: '副标题字号', type: 'range', min: 8, max: 18, step: 0.5 }, S.style.subSize))
    + sec('X 轴设置（角向）',
      TK.field({ key: 'style.startDeg', label: '起点角度（度）', type: 'range', min: 0, max: 360, step: 5,
        tip: '0 = 12 点方向；第一组从这里开始。' }, S.style.startDeg)
      + TK.field({ key: 'style.clockwise', label: '顺时针排列', type: 'switch' }, S.style.clockwise)
      + TK.field({ key: 'style.slotRatio', label: '叶宽占槽位', type: 'range', min: 0.3, max: 1, step: 0.01,
        tip: '实测约 5°/6° ≈ 0.82，剩下的就是叶间白缝。' }, S.style.slotRatio)
      + TK.field({ key: 'style.groupGapDeg', label: '组间留白（度）', type: 'range', min: 0, max: 20, step: 1,
        tip: '两组之间空出多少度，原图是紧贴的（0）。' }, S.style.groupGapDeg)
      + TK.field({ key: 'style.showGroupLabel', label: '显示组名', type: 'switch' }, S.style.showGroupLabel)
      + TK.field({ key: 'style.groupSize', label: '组名字号', type: 'range', min: 7, max: 22, step: 0.5 }, S.style.groupSize)
      + TK.field({ key: 'style.groupColor', label: '组名颜色', type: 'color' }, S.style.groupColor)
      + TK.field({ key: 'style.groupR', label: '组名半径', type: 'range', min: 1.0, max: 1.3, step: 0.005 }, S.style.groupR))
    + sec('Y 轴设置（径向）',
      TK.field({ key: 'style.holeR', label: '内圈留空', type: 'range', min: 0, max: 0.4, step: 0.005,
        tip: '孔半径 / 外径。' }, S.style.holeR)
      + TK.field({ key: 'style.expand', label: '两端余量', type: 'range', min: 0, max: 0.4, step: 0.01,
        tip: '轴的两端各留多少（相对数据跨度）。实测 0.1：叶子不会贴边，中心留一圈空。' }, S.style.expand)
      + TK.field({ key: 'style.axisMax', label: '轴顶（手填）', type: 'number', num: true, step: 1, min: 0,
        tip: '留空 = 最大终止值 + 余量。' }, S.style.axisMax)
      + TK.field({ key: 'style.axisStep', label: '刻度步长（手填）', type: 'number', num: true, step: 1, min: 0,
        tip: '留空 = 自动。' }, S.style.axisStep)
      + TK.field({ key: 'style.showTick', label: '显示刻度数字', type: 'switch' }, S.style.showTick)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.tickColor', label: '刻度颜色', type: 'color' }, S.style.tickColor)
      + TK.field({ key: 'style.grid', label: '同心圆网格', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.spoke', label: '角向辐条', type: 'switch' }, S.style.spoke)
      + TK.field({ key: 'style.frame', label: '最外框', type: 'switch' }, S.style.frame)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.gridWidth', label: '网格粗细', type: 'range', min: 0.3, max: 2, step: 0.1 }, S.style.gridWidth))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示色标条', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendW', label: '色标条宽', type: 'range', min: 6, max: 40, step: 1 }, S.style.legendW)
      + TK.field({ key: 'style.legendH', label: '色标条高（占画布）', type: 'range', min: 0.15, max: 0.95, step: 0.01 }, S.style.legendH)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.legendTicks', label: '刻度个数', type: 'range', min: 2, max: 6, step: 1 }, S.style.legendTicks))
    + sec('图形颜色',
      '<div id="gc-strip" style="margin:4px 0 8px"></div>'
      + TK.field({ key: 'style.cMin', label: '色标下限（手填）', type: 'number', num: true, step: 1,
        tip: '留空 = 着色值的最小值。' }, S.style.cMin)
      + TK.field({ key: 'style.cMax', label: '色标上限（手填）', type: 'number', num: true, step: 1,
        tip: '留空 = 着色值的最大值。' }, S.style.cMax)
      + '<div class="tk-hint">色标是 viridis（紫 → 蓝绿 → 黄），与原图色标条逐档取样一致；取色由数据决定，不能逐行手改。</div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 400 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height)
      + TK.field({ key: 'style.plotScale', label: '图形缩放', type: 'range', min: 0.7, max: 1.1, step: 0.01 }, S.style.plotScale))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：每行一片「扇叶」，<b>径向从「起始值」长到「终止值」</b>，'
      + '颜色由第三个值按 viridis 色标给出。它适合看「一段区间 + 一个强度」的二维信息：'
      + '半径管区间、颜色管强弱，一圈扫下来能看到区间的整体分布。</p>'
    + '<p><b>角度怎么分</b>：按分组等分整圈 —— Jan 占上半圈、Feb 下半圈；组内每行再等分'
      + '（本例每组 30 行 → 每行 6°）。列序即圆周顺序，改行序就改排布。</p>'
    + '<p><b>径向为什么不从 0 起</b>：截图里扇叶既不贴中心、也不贴外圈，中心留了一圈空。'
      + '用 Jan 04/05/06 三片反解得到 r ≈ 9.87×值 − 26.4，等价于「轴下限 ≈ 最小起点往下 10% 跨度、'
      + '上限 ≈ 最大终点往上 10%」。本卡把这两个余量做成「两端余量」参数（默认 0.1），'
      + '轴顶不再往上凑整 —— 凑整会在外圈多留一大截白。</p>'
    + '<p><b>色标</b>：viridis，低 #440154 → 高 #FDE725。原图色标条逐档取样（9→19）与 viridis 对得上；'
      + '色标两端的数字就是「着色值」的最小/最大值，可在「图形颜色」里手填覆盖。</p>'
    + '<p><b>输入怎么认列</b>：5 列＝分组 / 标签 / 起始 / 结束 / 着色值；'
      + '4 列＝没有着色值（按终止值着色）；3 列＝从 0 长到该值。起始大于终止会自动对调，不会画反。</p>'
    + '<p><b>读图提醒</b>：① 扇叶的<b>弧长</b>会随半径变大，比长短请比径向跨度、不要比弧长；'
      + '② 颜色是独立的第三个变量，不代表区间大小；③ 组与组之间可以比，前提是同一个色标与同一根径向轴。</p>'
    + '<p><b>与截图的差异</b>：截图那张在左侧还有一串 20/30/40 的数字，那是 ggplot 的 y 轴标签'
      + '（坐标卷成极坐标后留在面板左边），本卡把刻度数字收在 12 点方向的轴边上，读起来更顺。</p>'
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
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, j >= 2 && typeof v === 'number')).join('') + '</tr>';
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

  /* ---------------- 色标预览 ---------------- */
  function strip() {
    const box = view.querySelector('#gc-strip');
    if (!box) return;
    const n = 24;
    let h = '<div class="tk-hint" style="margin:2px 0">色标（viridis，左低右高）</div>'
      + '<div style="display:flex;height:16px;border:1px solid #e4e7ee;border-radius:3px;overflow:hidden">';
    for (let i = 0; i < n; i++) h += '<div style="flex:1;background:' + KDG.viridis(i / (n - 1)) + '"></div>';
    h += '</div>';
    if (S.data) {
      const lo = S.style.cMin == null || S.style.cMin === '' ? S.data.cMin : +S.style.cMin;
      const hi = S.style.cMax == null || S.style.cMax === '' ? S.data.cMax : +S.style.cMax;
      h += '<div class="tk-hint" style="margin-top:3px">当前范围：' + lo + ' → ' + hi
        + '（着色值原始范围 ' + S.data.cMin + ' → ' + S.data.cMax + '）</div>';
    }
    box.innerHTML = h;
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = KDG.parse(S.t1);
      paint();
      strip();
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
      ui.setPlot(KDG.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const ax = KDG.axisOf(d, S.style);
    const widest = d.items.slice().sort((a, b) => (b.to - b.from) - (a.to - a.from))[0];
    ui.setChips('<span class="chip ok">叶数 <b>' + d.n + '</b></span>'
      + '<span class="chip">分组 <b>' + d.nGroup + '</b></span>'
      + '<span class="chip">径向 <b>' + ax.axisMin.toFixed(1) + '~' + ax.axisMax.toFixed(1) + '</b></span>'
      + '<span class="chip">色标 <b>' + d.cMin + '~' + d.cMax + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nGroup + ' 组共 ' + d.n + ' 片叶，每组 ' + (360 / d.nGroup).toFixed(1)
      + '°、组内每片 ' + (360 / d.nGroup / d.groups[0].items.length).toFixed(2) + '°。'
      + '最宽的一片是 ' + widest.group + ' ' + widest.label + '（' + widest.from + '→' + widest.to
      + '，跨 ' + (widest.to - widest.from) + '）。色标 ' + d.cMin + '→' + d.cMax + '。用时 ' + ms + ' ms。'
      + (d.skipped ? ' 跳过 ' + d.skipped + ' 行无效行。' : ''));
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
      const d = await (await fetch('/static/tools/spanpolar/demo_data.json')).json();
      setT1(d.rows, '示例数据（Jan/Feb 各 30 天）');
      view.querySelector('#ds-msg').innerHTML = '示例照 data/charts/radar_polar/跨度图（极坐标）.xlsx 原样抄录（60 行）：'
        + 'A→B 是扇叶的起止值，C 是着色值（9~19 与色标条一致）。';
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
    Tools.download(KDG.toCsv(S.data), 'span_polar_' + Tools.stamp() + '.csv');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ds-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    strip();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ds-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.span_polar.style', JSON.stringify(S.style));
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
    strip();
  });

  ui.onExport(() => 'span_polar_' + Tools.stamp());

  (async function init() {
    renderGrid();
    strip();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.span_polar.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    strip();
  })();
};
