/* 3D 散点图页面
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，
 * 「图形设置」三组：图表设置 / 标题设置 / 坐标轴设置（与原卡片一致）。
 * 数据：A=X、B=Y、C=Z，一行一个点；点按行号循环取色。
 * 图是可拖的：按住画布左右拖改方位角、上下拖改俯仰角，滚轮缩放，导出按当前视角出。
 */
Pages.tool_scat3d = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, SC3D.DEFAULT_STYLE) };
  const ui = TK.shell(view, {
    title: it.name || '3D 散点图',
    sub: '3 列 X/Y/Z：一个点在空间里的位置就是三行数值，按住画布可拖动旋转',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="s3-name">文件名</label>'
    + '<input id="s3-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="s3-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="s3-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="s3-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">三列：A=X、B=Y、C=Z，一行一个点。'
    + '首行是列名。缺数字的行会跳过，状态行里会报数量。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="s3-dims" style="margin:0"></span></div>'
    + '<div id="s3-grid"></div>'
    + '<div class="tk-hint" id="s3-msg">三列数据：X + Y + Z。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="s3-run">上传</button>'
    + '<button class="btn sm" id="s3-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times New Roman' },
          { v: 'Microsoft YaHei', t: '微软雅黑' }] }, S.style.font)
      + TK.field({ key: 'style.azim', label: '方位角', type: 'range', min: -89, max: -1, step: 1,
        tip: '左右转：-45° 最像标准视角；在画布上左右拖动也改这个值。' }, S.style.azim)
      + TK.field({ key: 'style.elev', label: '俯仰角', type: 'range', min: 2, max: 70, step: 1,
        tip: '抬高就是俯视：0° 几乎平视、地板看不见；30° 以上像从斜上方看。' }, S.style.elev)
      + TK.field({ key: 'style.zScale', label: '竖向比例', type: 'range', min: 0.6, max: 1.8, step: 0.02,
        tip: '竖轴相对水平轴的伸长比。三角形挤压得厉害时调大，让盒子高一些。' }, S.style.zScale)
      + TK.field({ key: 'style.zoom', label: '缩放', type: 'range', min: 0.5, max: 2.2, step: 0.05,
        tip: '滚轮缩放改的就是它。' }, S.style.zoom)
      + TK.field({ key: 'style.dotR', label: '点大小', type: 'range', min: 1.5, max: 12, step: 0.1 }, S.style.dotR)
      + TK.field({ key: 'style.dotAlpha', label: '点透明度', type: 'range', min: 0.15, max: 1, step: 0.05,
        tip: '点多且重叠时调低，能看出密度。' }, S.style.dotAlpha)
      + TK.field({ key: 'style.dotPersp', label: '近大远小', type: 'range', min: 0, max: 1, step: 0.05,
        tip: '让近处的点稍大，多一层深度暗示；0 = 一样大（原卡片）。' }, S.style.dotPersp)
      + TK.field({ key: 'style.dotStrokeW', label: '点描边', type: 'range', min: 0, max: 2.5, step: 0.1 }, S.style.dotStrokeW)
      + TK.field({ key: 'style.dotStroke', label: '描边颜色', type: 'color' }, S.style.dotStroke)
      + TK.field({ key: 'style.colorMode', label: '配色方式', type: 'select',
        options: [{ v: 'cycle', t: '逐点循环（原卡片）' }, { v: 'single', t: '单一颜色' }] }, S.style.colorMode)
      + TK.field({ key: 'style.color', label: '单色颜色', type: 'color' }, S.style.color)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 300 }, S.style.height)
      + '<div class="tk-hint" style="margin:4px 0 6px">画布上按住拖动 = 旋转，滚轮 = 缩放；'
      + '松手后方位角与俯仰角两个滑块会同步成当前视角，导出的就是屏幕上这一版。</div>')
    + sec('标题设置',
      TK.field({ key: 'style.titleOn', label: '显示标题', type: 'switch',
        tip: '原卡片没有标题，默认关闭。' }, S.style.titleOn)
      + TK.field({ key: 'style.title', label: '标题文字', type: 'text', ph: '留空则不显示' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 30, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xTitle', label: 'X 轴标题', type: 'text', ph: '留空则不显示' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text', ph: '留空则不显示' }, S.style.yTitle)
      + TK.field({ key: 'style.zTitle', label: 'Z 轴标题', type: 'text', ph: '留空则不显示' }, S.style.zTitle)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 8, max: 24, step: 0.5 }, S.style.axisTitleSize)
      + TK.field({ key: 'style.baseSize', label: '刻度字号', type: 'range', min: 7, max: 20, step: 0.5,
        tip: '三个轴的刻度数字共用；改大后左右留白会自动加宽。' }, S.style.baseSize)
      + TK.field({ key: 'style.tickColor', label: '刻度颜色', type: 'color' }, S.style.tickColor)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.axisW', label: '轴线粗细', type: 'range', min: 0.4, max: 3, step: 0.1 }, S.style.axisW)
      + TK.field({ key: 'style.tickLen', label: '刻度线长', type: 'range', min: 0, max: 10, step: 0.5 }, S.style.tickLen)
      + TK.field({ key: 'style.gridOn', label: '显示网格', type: 'switch' }, S.style.gridOn)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.gridW', label: '网格粗细', type: 'range', min: 0.4, max: 3, step: 0.1 }, S.style.gridW)
      + TK.field({ key: 'style.paneColor', label: '墙面色', type: 'color' }, S.style.paneColor)
      + TK.field({ key: 'style.floorColor', label: '地面色', type: 'color' }, S.style.floorColor)
      + '<div class="tk-hint" style="margin:2px 0 6px">三根轴的范围与步长：留空即按数据自动取整齐档'
      + '（原卡片 Z 轴到 10，是因为数据最大 9、留了一格余量）。</div>'
      + TK.field({ key: 'style.xMin', label: 'X 最小值', type: 'number', num: true, ph: '自动' }, S.style.xMin)
      + TK.field({ key: 'style.xMax', label: 'X 最大值', type: 'number', num: true, ph: '自动' }, S.style.xMax)
      + TK.field({ key: 'style.xStep', label: 'X 刻度间隔', type: 'number', num: true, ph: '自动' }, S.style.xStep)
      + TK.field({ key: 'style.yMin', label: 'Y 最小值', type: 'number', num: true, ph: '自动' }, S.style.yMin)
      + TK.field({ key: 'style.yMax', label: 'Y 最大值', type: 'number', num: true, ph: '自动' }, S.style.yMax)
      + TK.field({ key: 'style.yStep', label: 'Y 刻度间隔', type: 'number', num: true, ph: '自动' }, S.style.yStep)
      + TK.field({ key: 'style.zMin', label: 'Z 最小值', type: 'number', num: true, ph: '自动' }, S.style.zMin)
      + TK.field({ key: 'style.zMax', label: 'Z 最大值', type: 'number', num: true, ph: '自动' }, S.style.zMax)
      + TK.field({ key: 'style.zStep', label: 'Z 刻度间隔', type: 'number', num: true, ph: '自动' }, S.style.zStep))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="s3-preset">参数复原</button>'
    + '<button class="btn sm primary" id="s3-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：一行数据是三个数（X / Y / Z），把它们当成空间里的一个点画出来。'
      + '所以点的位置同时编码了三个变量：往右是 X、往右上（进深）是 Y、往上高是 Z。'
      + '示例表里 33 行数据就是 33 个点。</p>'
    + '<p><b>怎么读</b>：先看整体是散开还是有团簇；再顺着某一根轴看趋势——'
      + '比如点整体沿 Z 轴往上走、同时 X 越大，就说明 X 与 Z 同向而变。'
      + '有团簇、有离得很远的孤点，往往比“整体相关”更有信息量，值得回原表看那几行。</p>'
    + '<p><b>拖动旋转</b>：按住画布左右拖动改方位角，上下拖动改俯仰角，滚轮缩放。'
      + '轴、网格、点都跟着重算，导出时按当前视角出图（不是固定模板）。'
      + '换个角度有时能把重叠在一起的点分开——这是 3D 图唯一比 2D 强的地方，'
      + '但换角度也就能换结论，所以正文里最好固定一个视角。</p>'
    + '<p><b>颜色</b>：默认按行号循环取 10 色（和原卡片一样，没有图例）；'
      + '要表达第三个维度以外的信息（如分组），建议改用「单一颜色 + 点的形状」，'
      + '或者干脆拆成小多图，别让颜色背负双重含义。</p>'
    + '<p><b>适用边界</b>：① 点会被前面的点遮住，重叠多的时候密度看不出来，'
      + '这时调低「点透明度」或换 2D 散点矩阵更实在；'
      + '② 屏幕上的远近、角度都不是数值，别用“看起来更靠前”当证据，'
      + '读数只能靠网格与刻度；③ 三个变量各自量纲不同，轴范围是各自缩放的，'
      + '斜率和夹角没有物理意义，不要在图上量角度；'
      + '④ 样本量很大（>5000）时静态 SVG 会变慢，建议抽稀或改用 2D + 分面。</p>'
    + '<p><b>导出</b>：SVG（矢量，文字可编辑）/ PNG / TIFF / PDF 四件套，'
      + '按「宽」「高」两个框的尺寸出图；投稿前把宽改成 180 mm 对应像素即可。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, right) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:110px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (right ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, 5);
    const nRow = Math.min(rows.length - 1, 12);
    let h = '<div style="max-height:230px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr>'
      + '<tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + head.slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v) => cell(v, false, typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '预览前 ' + nRow + ' 行 × ' + nCol + ' 列。</div>';
  }
  function renderGrid() {
    const el = view.querySelector('#s3-grid');
    const dims = view.querySelector('#s3-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = SC3D.parseRows(S.t1);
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
    try {
      ui.setPlot(SC3D.render(S.data, S.style));
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    const r = SC3D.ranges(d, S.style);
    ui.setChips('<span class="chip ok">点 <b>' + d.n + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 ' + d.skipped + ' 行</span>' : '')
      + '<span class="chip">X ' + SC3D.fmt(r.x.lo) + '~' + SC3D.fmt(r.x.hi) + '</span>'
      + '<span class="chip">Y ' + SC3D.fmt(r.y.lo) + '~' + SC3D.fmt(r.y.hi) + '</span>'
      + '<span class="chip">Z ' + SC3D.fmt(r.z.lo) + '~' + SC3D.fmt(r.z.hi) + '</span>');
    const ang = '方位角 ' + Math.round(+S.style.azim) + '° / 俯仰 ' + Math.round(+S.style.elev) + '°';
    ui.setStatus(d.n + ' 个点'
      + (d.skipped ? '（跳过 ' + d.skipped + ' 行缺数字）' : '')
      + '；X ' + SC3D.fmt(r.x.lo) + '–' + SC3D.fmt(r.x.hi) + '（步长 ' + SC3D.fmt(r.x.step) + '）'
      + ' · Y ' + SC3D.fmt(r.y.lo) + '–' + SC3D.fmt(r.y.hi) + '（步长 ' + SC3D.fmt(r.y.step) + '）'
      + ' · Z ' + SC3D.fmt(r.z.lo) + '–' + SC3D.fmt(r.z.hi) + '（步长 ' + SC3D.fmt(r.z.step) + '）'
      + '；' + ang + '。');
  }

  /* 拖动旋转后，把值写回滑块，别让面板留着旧数字 */
  function syncOne(key) {
    view.querySelectorAll('[data-bind="' + key + '"]').forEach((el) => {
      const v = TK.getPath(S, key);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
    });
    const out = view.querySelector('[data-for="' + key + '"]');
    if (out) out.textContent = S.style[key.split('.').pop()];
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#s3-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#s3-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/scat3d/demo_data.json')).json();
      setT1(d.rows, '示例数据（33 个点）');
      view.querySelector('#s3-msg').innerHTML = '示例数据：33 个点，X 0~8、Y 0~9、Z 0~9，'
        + '就是原卡片右侧那张表。换自己的数据点「选择文件」或直接拖进来。';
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
  view.querySelector('#s3-pick').addEventListener('click', () => view.querySelector('#s3-drop').click());
  view.querySelector('#s3-demo').addEventListener('click', loadDemo);
  view.querySelector('#s3-run').addEventListener('click', run);
  view.querySelector('#s3-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(SC3D.toCsv(S.data, S.style), 'scatter3d_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#s3-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(SC3D.DEFAULT_STYLE));
    syncDom();
    paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#s3-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.scat3d.style', JSON.stringify(S.style));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null && v !== '') el.value = v;
      else if (v == null || v === '') el.value = '';
    });
    view.querySelectorAll('[data-for]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.for);
      el.textContent = v == null ? '' : v;
    });
  }

  /* 画布拖动旋转 / 滚轮缩放：SVG 是重算的，不是 CSS 变换，所以导出的角度与屏幕一致 */
  const stage = view.querySelector('#tk-plot');
  let drag = null, raf = 0;
  function schedule() {
    if (raf) return;
    raf = requestAnimationFrame(() => { raf = 0; paint(); });
  }
  if (stage) {
    stage.style.cursor = 'grab';
    stage.style.touchAction = 'none';
    stage.addEventListener('pointerdown', (e) => {
      if (!S.data) return;
      drag = { x: e.clientX, y: e.clientY, az: +S.style.azim || -40, el: +S.style.elev || 20 };
      stage.style.cursor = 'grabbing';
      try { stage.setPointerCapture(e.pointerId); } catch (err) { /* 老浏览器忽略 */ }
      e.preventDefault();
    });
    stage.addEventListener('pointermove', (e) => {
      if (!drag) return;
      const az = Math.max(-89, Math.min(-1, drag.az + (e.clientX - drag.x) * 0.32));
      const el = Math.max(2, Math.min(70, drag.el + (e.clientY - drag.y) * 0.22));
      S.style.azim = Math.round(az * 10) / 10;
      S.style.elev = Math.round(el * 10) / 10;
      schedule();
    });
    const stop = () => {
      if (!drag) return;
      drag = null;
      stage.style.cursor = 'grab';
      syncOne('style.azim'); syncOne('style.elev');
    };
    stage.addEventListener('pointerup', stop);
    stage.addEventListener('pointercancel', stop);
    stage.addEventListener('pointerleave', stop);
    stage.addEventListener('wheel', (e) => {
      if (!S.data) return;
      e.preventDefault();
      const z = Math.max(0.5, Math.min(2.2, (+S.style.zoom || 1) * (e.deltaY > 0 ? 0.94 : 1.06)));
      S.style.zoom = Math.round(z * 100) / 100;
      syncOne('style.zoom');
      schedule();
    }, { passive: false });
  }

  Tools.dropzone(view.querySelector('#s3-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, (path) => {
    /* 拖动中的中间帧已经画过了，切片只影响最终值，统一重画即可 */
    paint();
    if (path === 'style.colorMode') syncDom();
  });
  ui.onExport(() => 'scatter3d_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.scat3d.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
