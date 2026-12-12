/* 跑道图（环形跑道图 / 蚊香图）页面
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图分五组：图形颜色 / 图表设置 / 标题设置 / 坐标轴设置 / 图形大小。
 */
Pages.tool_racetrack = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, RTK.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '跑道图',
    sub: '一个变量一圈：从 12 点起顺时针转，弧长就是百分比；圈名写在起点那侧',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">两列：变量名 / 百分比数值。'
    + '行序＝由内往外的圈序；数值后的 % 可有可无，图上会自动补 %。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">数值为空或非数字、名称为空的行会跳过并报数；负值跳过。</div>'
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
    sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(RTK.PALETTE_NAMES).map((k) => ({ v: k, t: RTK.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="gc-rows" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 10px"><button class="btn sm" id="gc-random">随机变色</button>'
      + '<button class="btn sm" id="gc-clear">恢复方案色</button></div>'
      + TK.field({ key: 'style.track', label: '显示整圈跑道', type: 'switch',
        tip: '关掉后只剩有值的那段弧，看不出满圈刻度。' }, S.style.track)
      + TK.field({ key: 'style.trackColor', label: '跑道底色', type: 'color' }, S.style.trackColor))
    + sec('图表设置',
      TK.field({ key: 'style.startDeg', label: '起点角度（度）', type: 'range', min: 0, max: 360, step: 5,
        tip: '0 = 正上方（原图如此）。' }, S.style.startDeg)
      + TK.field({ key: 'style.clockwise', label: '顺时针转', type: 'switch' }, S.style.clockwise)
      + TK.field({ key: 'style.holeR', label: '中心孔占比', type: 'range', min: 0.02, max: 0.5, step: 0.005,
        tip: '孔半径 / 外径，实测 0.248。' }, S.style.holeR)
      + TK.field({ key: 'style.ringW', label: '每圈宽度', type: 'range', min: 0.01, max: 0.2, step: 0.002,
        tip: '相对外径，实测 0.077（九圈时正好铺满）。' }, S.style.ringW)
      + TK.field({ key: 'style.ringGap', label: '圈间白缝', type: 'range', min: 0, max: 0.05, step: 0.001,
        tip: '实测 0.007。' }, S.style.ringGap)
      + TK.field({ key: 'style.axisMax', label: '满圈对应（%）', type: 'number', num: true, step: 10, min: 1,
        tip: '默认 100：90% 就转到 324°。' }, S.style.axisMax)
      + TK.field({ key: 'style.pctDigits', label: '百分比小数位', type: 'range', min: 0, max: 2, step: 1 }, S.style.pctDigits))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '图标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.subText', label: '副标题', type: 'text', ph: '留空则不画' }, S.style.subText)
      + TK.field({ key: 'style.subSize', label: '副标题字号', type: 'range', min: 8, max: 18, step: 0.5 }, S.style.subSize))
    + sec('坐标轴设置',
      TK.field({ key: 'style.showTick', label: '显示百分比刻度', type: 'switch' }, S.style.showTick)
      + TK.field({ key: 'style.tickStep', label: '刻度间隔（%）', type: 'number', num: true, step: 1, min: 1,
        tip: '原图每 5% 一格（0/5/…/95 共 20 个标签）。' }, S.style.tickStep)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.tickRotate', label: '刻度随角度旋转', type: 'switch',
        tip: '关（默认）＝全部水平，与原图一致。' }, S.style.tickRotate)
      + TK.field({ key: 'style.tickColor', label: '刻度线颜色', type: 'color' }, S.style.tickColor)
      + TK.field({ key: 'style.frame', label: '最外细框', type: 'switch' }, S.style.frame)
      + TK.field({ key: 'style.showRingLabel', label: '显示圈名', type: 'switch' }, S.style.showRingLabel)
      + TK.field({
        key: 'style.labelMode', label: '圈名内容', type: 'select',
        options: [{ v: 'name-value', t: '名字- 值%（原图）' }, { v: 'name', t: '只要名字' }, { v: 'value', t: '只要百分比' }],
      }, S.style.labelMode)
      + TK.field({ key: 'style.labelSep', label: '名字与数值之间的分隔', type: 'text', ph: '- ' }, S.style.labelSep)
      + TK.field({ key: 'style.labelSize', label: '圈名字号', type: 'range', min: 6, max: 20, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.labelColor', label: '圈名颜色', type: 'color' }, S.style.labelColor))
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
    + '<p><b>怎么读</b>：一个变量占一圈，圈从 12 点方向起顺时针转，<b>弧长 = 百分比</b>；'
      + '90% 就转到 324°，正好停在外圈「90%」刻度的位置。圈与圈之间只比弧长，'
      + '别看圈的面积（半径不同，面积不可比）。</p>'
    + '<p><b>为什么叫跑道图/蚊香图</b>：九条同心跑道套在一起、每条都从同一条起跑线出发，'
      + '像蚊香一样一圈套一圈。它比饼图多一个维度：饼图所有扇格加起来必须是 100%，'
      + '这里每圈各自独立，总和可以超过 100%（本例 9×10% 累加到 450%）。</p>'
    + '<p><b>半径口径</b>（截图量出来的，外径归一到 1.0）：孔 0.248、每圈宽 0.077、圈间白缝 0.007，'
      + '九圈正好从孔边铺到最外圈。第一行画在最内圈，最后一行在最外圈。</p>'
    + '<p><b>弧端是平口</b>：截图里每条弧的两端都是沿半径切平的，不是圆头；'
      + '所以 0% 处九条弧的边正好排成一条竖线，这也是判断「起点在哪」的依据。</p>'
    + '<p><b>刻度怎么算</b>：满圈默认对应 100%，每 5% 一道刻度（0/5/…/95 共 20 个标签），'
      + '数字全部水平排、朝外。实测截图里 10%/20%/…/90% 的弧端与「值×3.6°」差 ≤3°，'
      + '属于截图自身的渲染误差，这里按线性映射还原。</p>'
    + '<p><b>数据口径</b>：数值就按百分数填（填 90 就是 90%，不用填 0.9）；'
      + '带 % 号也能读，会先去掉再解析。数值 > 100 时弧会超出满圈，'
      + '这时把「满圈对应」调大，或者先检查是不是把绝对值填进来了。</p>'
    + '<p><b>与截图的差异</b>：截图那张的圆被页面裁掉了一点（左右两侧贴边），本卡按完整圆排；'
      + '其余（圈序、配色、刻度密度、圈名位置与格式）与截图一致。</p>'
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
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, j === 1 && typeof v === 'number')).join('') + '</tr>';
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

  /* ---------------- 逐圈取色 ---------------- */
  function pal() { return RTK.PALETTES[S.style.palette] || RTK.PALETTES.original; }
  function colorRows() {
    const box = view.querySelector('#gc-rows');
    if (!box) return;
    if (!S.data) { box.innerHTML = '<div class="tk-hint">载入数据后，这里按圈逐个给取色器。</div>'; return; }
    const p = pal();
    let h = '<div class="tk-hint" style="margin:2px 0">圈色（由内往外）</div>';
    S.data.items.forEach((it, i) => {
      const val = (S.style.ringColors && S.style.ringColors[i]) || p[i % p.length];
      h += '<div class="tk-field" style="display:flex;align-items:center;justify-content:space-between;'
        + 'gap:8px;margin:3px 0"><label style="margin:0;font-size:12px">第 ' + (i + 1) + ' 圈（'
        + TK.esc(it.name) + '）：</label>'
        + '<input type="color" data-i="' + i + '" value="' + val + '" '
        + 'style="width:56px;height:24px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff">'
        + '</div>';
    });
    box.innerHTML = h;
    box.querySelectorAll('input[type=color]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.ringColors)) S.style.ringColors = [];
        S.style.ringColors[+el.dataset.i] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = RTK.parse(S.t1);
      paint();
      colorRows();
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
      ui.setPlot(RTK.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const axMax = +S.style.axisMax > 0 ? +S.style.axisMax : 100;
    const top1 = d.items.slice().sort((a, b) => b.v - a.v)[0];
    const sum = d.items.reduce((a, b) => a + b.v, 0);
    ui.setChips('<span class="chip ok">圈数 <b>' + d.n + '</b></span>'
      + '<span class="chip">合计 <b>' + RTK.fmtPct(sum, +S.style.pctDigits || 0) + '</b></span>'
      + '<span class="chip">满圈 <b>' + axMax + '%</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.n + ' 个变量各占一圈，由内往外按行序；从 ' + (+S.style.startDeg || 0) + '° 起'
      + (S.style.clockwise === false ? '逆' : '顺') + '时针，满圈 = ' + axMax + '%。最长的是 '
      + top1.name + '（' + RTK.fmtPct(top1.v, +S.style.pctDigits || 0) + '，转到 '
      + (top1.v / axMax * 360).toFixed(1) + '°）。九圈加起来 ' + RTK.fmtPct(sum, 0)
      + '，注意各圈是独立的、不构成整体。用时 ' + ms + ' ms。'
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
      const d = await (await fetch('/static/tools/racetrack/demo_data.json')).json();
      setT1(d.rows, '示例数据（9 个变量）');
      view.querySelector('#ds-msg').innerHTML = '本次没有 Excel，示例数值照平台面板抄录（A_1 10 … A_9 90）；'
        + '满圈 100%，90% 转到 324°，与截图「90%」刻度对得上。';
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
    Tools.download(RTK.toCsv(S.data), 'race_track_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gc-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 60 + Math.round(Math.random() * 160);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    if (S.data) {
      S.style.ringColors = S.data.items.map(rnd);
      colorRows();
      paint();
      Tools.toast('已随机换色');
    }
  });
  view.querySelector('#gc-clear').addEventListener('click', () => {
    S.style.ringColors = [];
    colorRows();
    if (S.data) paint();
    Tools.toast('已回到方案色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ds-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    colorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ds-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.race_track.style', JSON.stringify(S.style));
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
    if (S.data) colorRows();
  });

  ui.onExport(() => 'race_track_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.race_track.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    colorRows();
  })();
};
