/* 半环柱状图页面
 *
 * 版式对齐平台卡片：三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图分五组：图形颜色 / 图表设置 / 标题设置 / 坐标轴设置 / 图形大小。
 */
Pages.tool_half_ring_bar = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, HRB.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '半环柱状图',
    sub: '半个圆环切成一格格，柱从内孔往外长到数值对应半径；默认按数值从大到小排',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">两列：第 1 列名称，第 2 列数值。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">空名称或数值不是数字的行会被跳过并报数。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ds-run">上传</button>'
    + '<button class="btn sm" id="ds-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图形颜色',
      TK.field({ key: 'style.barColor', label: '柱子颜色', type: 'color' }, S.style.barColor)
      + TK.field({ key: 'style.barOpacity', label: '不透明度', type: 'range', min: 0.3, max: 1, step: 0.05 }, S.style.barOpacity)
      + TK.field({ key: 'style.guideColor', label: '分隔虚线颜色', type: 'color' }, S.style.guideColor)
      + TK.field({ key: 'style.arcColor', label: '外弧 / 轴线颜色', type: 'color' }, S.style.arcColor))

    + sec('图表设置',
      TK.field({ key: 'style.holeRatio', label: '内孔大小（相对半径）', type: 'range', min: 0, max: 0.6, step: 0.005,
        tip: '截图 105/425 = 0.247。' }, S.style.holeRatio)
      + TK.field({ key: 'style.outerRatio', label: '外圈大小', type: 'range', min: 0.4, max: 1, step: 0.01 }, S.style.outerRatio)
      + TK.field({ key: 'style.barWidth', label: '柱宽（占扇格）', type: 'range', min: 0.3, max: 1, step: 0.01,
        tip: '截图每格 20°，柱约占 14°。' }, S.style.barWidth)
      + TK.field({ key: 'style.sort', label: '排序方式', type: 'select',
        options: [{ v: 'desc', t: '从大到小（平台默认）' }, { v: 'none', t: '保留原顺序' }] }, S.style.sort)
      + TK.field({ key: 'style.showGuide', label: '分隔虚线', type: 'switch' }, S.style.showGuide)
      + TK.field({ key: 'style.showArc', label: '外弧与底边', type: 'switch' }, S.style.showArc)
      + TK.field({ key: 'style.labelShow', label: '显示类别名', type: 'switch' }, S.style.labelShow)
      + TK.field({ key: 'style.labelSize', label: '类别名字号', type: 'range', min: 6, max: 24, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.labelColor', label: '类别名颜色', type: 'color' }, S.style.labelColor)
      + TK.field({ key: 'style.valueShow', label: '显示数值', type: 'switch' }, S.style.valueShow)
      + TK.field({ key: 'style.valueSize', label: '数值字号', type: 'range', min: 6, max: 22, step: 0.5 }, S.style.valueSize)
      + TK.field({ key: 'style.valueColor', label: '数值颜色', type: 'color' }, S.style.valueColor))

    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 28, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))

    + sec('坐标轴设置',
      TK.field({ key: 'style.showAxis', label: '显示底部刻度', type: 'switch' }, S.style.showAxis)
      + TK.field({ key: 'style.axisMax', label: '轴顶（手填）', type: 'number', num: true, step: 100, min: 0,
        tip: '留空自动：先取整齐轴顶再四等分（1000 → 1,200，步长 300）。' }, S.style.axisMax == null ? '' : S.style.axisMax)
      + TK.field({ key: 'style.axisStep', label: '刻度步长（手填）', type: 'number', num: true, step: 50, min: 0 }, S.style.axisStep == null ? '' : S.style.axisStep)
      + TK.field({ key: 'style.axisTextSize', label: '刻度字号', type: 'range', min: 6, max: 20, step: 0.5 }, S.style.axisTextSize)
      + TK.field({ key: 'style.axisTitle', label: '轴标题', type: 'text', ph: '留空则不画' }, S.style.axisTitle))

    + sec('图形大小',
      TK.field({ key: 'style.width', label: '画布宽', type: 'range', min: 400, max: 1400, step: 10 }, S.style.width)
      + TK.field({ key: 'style.height', label: '画布高', type: 'range', min: 300, max: 1000, step: 10 }, S.style.height)
      + TK.field({ key: 'style.scale', label: '整体缩放', type: 'range', min: 0.5, max: 1.5, step: 0.05 }, S.style.scale)
      + TK.field({ key: 'style.offsetX', label: '左右位移', type: 'range', min: -80, max: 80, step: 2 }, S.style.offsetX)
      + TK.field({ key: 'style.offsetY', label: '上下位移', type: 'range', min: -80, max: 80, step: 2 }, S.style.offsetY)
      + '<div class="tk-row" style="margin-top:8px">'
      + '<button class="btn sm" id="ds-preset">参数复原</button>'
      + '<button class="btn sm primary" id="ds-save">参数保存</button></div>'));

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>怎么读</b>：180° 的半圆环切成 n 个扇格，每格一根柱，<b>柱从内孔往外长到数值对应的半径</b>。'
      + '外圈那条实线是满格边界（＝轴顶），灰虚线是各格的分界，底部那条水平轴给出刻度 —— '
      + '0 在圆心、轴顶在左侧外沿。</p>'
    + '<p><b>排序</b>：平台默认<b>按数值从大到小</b>排，左边最大、往右递减（截图里是肺癌 1000 → 宫颈癌 200）。'
      + '本卡默认同此规则，可切成「保留原顺序」。</p>'
    + '<p><b>轴顶怎么定</b>：先取一个整齐的轴顶盖住最大值（1000 → 1,200），再四等分成 5 道刻度'
      + '（0/300/600/900/1,200）。反过来「先定步长再定轴顶」会挑到 200，出 7 道刻度，与截图不符。</p>'
    + '<p><b>几何（实测）</b>：外径 425、内孔 105（0.247R）；9 个扇格各 20°、柱宽约 14°；'
      + '1000 那根柱尖落在 0.9R，正好快到外弧，说明柱长是「内孔 → 轴顶在外沿」的线性映射。</p>'
    + '<p><b>读图提醒</b>：① 柱长要读「内孔到柱尖」这一段，不是整条半径；'
      + '② 这是<b>放射状</b>图，同样长度在外圈看着更长，只适合在同一张图里比；'
      + '③ 类别多于 12 个时格子会挤，建议合并或换成跑道图 / 条形图。</p>'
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
    const nCol = Math.min((rows[0] || []).length, 6);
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

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = HRB.parse(S.t1);
      if (S.data.empty) throw new Error('表格里没有可用的行（两列：名称 / 数值）');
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
      ui.setPlot(HRB.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const ax = HRB.axisOf(d, S.style);
    const arr = HRB.sortItems(d, S.style);
    ui.setChips('<span class="chip ok">类别 <b>' + d.n + '</b></span>'
      + '<span class="chip">合计 <b>' + HRB.fmtVal(d.total) + '</b></span>'
      + '<span class="chip">轴顶 <b>' + HRB.fmtVal(ax.axisMax) + '</b></span>'
      + '<span class="chip">刻度 <b>' + ax.ticks.length + '</b> 道</span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.n + ' 个类别排成半圈' + (S.style.sort === 'desc' ? '（按数值从大到小，左边最大）' : '（保留原顺序）')
      + '，轴 0~' + HRB.fmtVal(ax.axisMax) + '、每 ' + HRB.fmtVal(ax.step) + ' 一格。'
      + '最大 ' + arr[0].name + '（' + HRB.fmtVal(arr[0].value) + '），最小 '
      + arr[arr.length - 1].name + '（' + HRB.fmtVal(arr[arr.length - 1].value) + '）。用时 ' + ms + ' ms。');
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
      const d = await (await fetch('/static/tools/halfring/demo_data.json')).json();
      setT1(d.rows, '示例数据（9 类）');
      view.querySelector('#ds-msg').innerHTML = '示例照截图数据面板抄录：肺癌 1000 … 宫颈癌 200，共 9 行。';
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
    Tools.download(HRB.toCsv(S.data, S.style), 'half_ring_bar_' + Tools.stamp() + '.csv');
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
      localStorage.setItem('kunai.half_ring_bar.style', JSON.stringify(S.style));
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

  ui.bind(S, () => { paint(); });

  ui.onExport(() => 'half_ring_bar_' + Tools.stamp());

  (async function init() {
    try {
      const saved = localStorage.getItem('kunai.half_ring_bar.style');
      if (saved) { S.style = Object.assign({}, HRB.DEFAULT_STYLE, JSON.parse(saved)); syncDom(); }
    } catch (e) { /* 忽略 */ }
    await loadDemo();
  })();
};

/* 目录里这张卡的 tool 名是「halfring」，页面按文件名注册成了 tool_half_ring_bar，补一条别名免得回落到后端表单 */
Pages.tool_halfring = Pages.tool_half_ring_bar;
