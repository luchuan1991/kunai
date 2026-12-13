/* 热力图页面（数据作图 → 基础分析 / 热图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图卡片分六组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小 / 图形边距。
 */
Pages.tool_heatmap_basic = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, HTM.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '热力图',
    sub: '矩阵铺色：低值红、高值蓝，格子里直接写数值，右侧一条竖色标',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第一列行名，表头其余是列名；'
    + '格子按数值线性取色。列名是年份这种数字也能认成表头。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">空单元格填灰底、不写数。</div>'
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
    sec('文本样式',
      TK.field({ key: 'style.showText', label: '格内显示数值', type: 'switch' }, S.style.showText)
      + TK.field({ key: 'style.textSize', label: '数值字号', type: 'range', min: 4, max: 20, step: 0.5 }, S.style.textSize)
      + TK.field({ key: 'style.textAuto', label: '深底自动反白', type: 'switch',
        tip: '深色格子上黑字看不清，打开后按底色亮度自动转白。' }, S.style.textAuto)
      + TK.field({ key: 'style.textColor', label: '浅底文字色', type: 'color' }, S.style.textColor))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '图标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('图形设置',
      TK.field({
        key: 'style.yOrder', label: 'Y 轴顺序', type: 'select',
        options: [{ v: 'asc', t: '正序（第一行在最下，原图）' }, { v: 'desc', t: '反序（第一行在最上）' }],
        tip: '原图 A 在最底下、J 在最上面，所以第一行落在底部。',
      }, S.style.yOrder)
      + TK.field({ key: 'style.xLabel', label: '显示 X 标签', type: 'switch' }, S.style.xLabel)
      + TK.field({ key: 'style.xLabelSize', label: 'X 标签字号', type: 'range', min: 6, max: 20, step: 0.5 }, S.style.xLabelSize)
      + TK.field({
        key: 'style.xPos', label: 'X 标签位置', type: 'select',
        options: [{ v: 'bottom', t: '下（原图）' }, { v: 'top', t: '上' }],
      }, S.style.xPos)
      + TK.field({ key: 'style.xAngle', label: 'X 标签角度', type: 'range', min: -90, max: 90, step: 5 }, S.style.xAngle)
      + TK.field({ key: 'style.yLabel', label: '显示 Y 标签', type: 'switch' }, S.style.yLabel)
      + TK.field({ key: 'style.yLabelSize', label: 'Y 标签字号', type: 'range', min: 6, max: 20, step: 0.5 }, S.style.yLabelSize)
      + TK.field({
        key: 'style.yPos', label: 'Y 标签位置', type: 'select',
        options: [{ v: 'left', t: '左（原图）' }, { v: 'right', t: '右' }],
      }, S.style.yPos)
      + TK.field({ key: 'style.cellBorder', label: '格子边框宽', type: 'range', min: 0, max: 5, step: 0.5 }, S.style.cellBorder)
      + TK.field({ key: 'style.borderColor', label: '边框颜色', type: 'color' }, S.style.borderColor)
      + TK.field({ key: 'style.gap', label: '格子间隙', type: 'range', min: 0, max: 0.4, step: 0.01,
        tip: '按格子尺寸的比例内缩，0 = 完全贴紧。' }, S.style.gap))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(HTM.PALETTE_NAMES).map((k) => ({ v: k, t: HTM.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div class="tk-hint" style="margin:6px 0 2px">注意：原图是<b>低值红、高值蓝</b>，'
      + '和常见「红=高」相反，选配色时留意方向。</div>'
      + TK.field({ key: 'style.vmin', label: '色标最小值', type: 'number', num: true, step: 1,
        tip: '留空 = 用数据最小值。多张图对比时手填固定。' }, S.style.vmin)
      + TK.field({ key: 'style.vmax', label: '色标最大值', type: 'number', num: true, step: 1,
        tip: '留空 = 用数据最大值。' }, S.style.vmax))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示色标', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '色标字号', type: 'range', min: 6, max: 18, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.legendW', label: '色标宽度', type: 'range', min: 6, max: 40, step: 1 }, S.style.legendW)
      + TK.field({ key: 'style.legendH', label: '色标高度比', type: 'range', min: 0.08, max: 1, step: 0.02,
        tip: '占绘图区高度的比例。原图约 0.22。' }, S.style.legendH))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 320 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 240 }, S.style.height))
    + sec('图形边距',
      TK.field({ key: 'style.pad', label: '四周留白', type: 'range', min: 0, max: 60, step: 1 }, S.style.pad))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：把矩阵铺成颜色格子，<b>颜色 = 数值</b>，格子里同时写数值。'
      + '右侧一根竖色标给出颜色与数值的对应关系，上下两端分别是最大值和最小值。</p>'
    + '<p><b>颜色方向（容易读反）</b>：平台这张卡是<b>低值红、高值蓝</b>，'
      + '和常见的「红=高」正好相反。我按截图实测保留了这个方向（14 → 深红，109 → 深蓝）。'
      + '换配色方案时也要确认方向：如果选「单色蓝」，就是低值浅、高值深。</p>'
    + '<p><b>配色来源</b>：从卡片色标条按 21 个点密集采样，实测与格子的像素颜色逐值吻合'
      + '（14→#D72F26、60→#E1EDEF、87→#4371B2、109→#313695）。'
      + '色调上属于 RdYlBu 一族（红—黄—浅青—蓝），另外也给了标准 RdYlBu 十档备选。</p>'
    + '<p><b>数据格式</b>：第一列行名，表头其余是列名。列名是年份（2010、2011…）这种数字时，'
      + '会按「首行数值远大于正文」判定为表头，不会把 2010 当成一个数据点；'
      + '实在判错可以在说明里反馈，或把列名改成文字。</p>'
    + '<p><b>读图边界</b>：① 颜色是连续映射，人眼分辨不出 1~2 个色阶的差别，'
      + '精确比较请看格内数字或色标；② 色标范围默认取数据极值，<b>改了范围颜色就会变</b>，'
      + '多张图对比时要把「色标最小/最大值」固定成同一个；'
      + '③ 格子大小只表示行/列数量，不代表权重。</p>'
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

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = HTM.parse(S.t1);
      paint();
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
      ui.setPlot(HTM.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    let hi = { v: -Infinity, r: '-', c: '-' };
    let lo = { v: Infinity, r: '-', c: '-' };
    d.mat.forEach((line, i) => line.forEach((v, j) => {
      if (!isFinite(v)) return;
      if (v > hi.v) hi = { v, r: d.rowNames[i], c: d.colNames[j] };
      if (v < lo.v) lo = { v, r: d.rowNames[i], c: d.colNames[j] };
    }));
    ui.setChips('<span class="chip ok">' + d.nRow + ' × ' + d.nCol + '</span>'
      + '<span class="chip">最小 <b>' + HTM.fmtNum(d.vmin) + '</b></span>'
      + '<span class="chip">最大 <b>' + HTM.fmtNum(d.vmax) + '</b></span>'
      + '<span class="chip">色标 <b>' + HTM.fmtNum(d.vminUsed) + '~' + HTM.fmtNum(d.vmaxUsed) + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nRow + ' 行 × ' + d.nCol + ' 列，共 ' + d.nVal + ' 个值；'
      + '最高 ' + HTM.fmtNum(hi.v) + '（' + hi.r + '-' + hi.c + '），最低 ' + HTM.fmtNum(lo.v)
      + '（' + lo.r + '-' + lo.c + '）。色标 ' + HTM.fmtNum(d.vminUsed) + '~' + HTM.fmtNum(d.vmaxUsed)
      + '，颜色为低红高蓝。用时 ' + ms + ' ms。'
      + (d.skipped ? ' 跳过 ' + d.skipped + ' 行空行名。' : ''));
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
      const d = await (await fetch('/static/tools/heatmatrix/demo_data.json')).json();
      setT1(d.rows, '示例数据（10 × 10）');
      view.querySelector('#ds-msg').innerHTML = '示例数据：A~J 十行、2010~2019 十年，值 14~109。'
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
    Tools.download(HTM.toCsv(S.data), 'heatmap_' + Tools.stamp() + '.csv');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ds-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ds-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.heatmap_basic.style', JSON.stringify(S.style));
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

  ui.bind(S, () => paint());

  ui.onExport(() => 'heatmap_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.heatmap_basic.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
