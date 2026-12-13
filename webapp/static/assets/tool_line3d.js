/* 3维折线图页面（数据作图 → 点图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，
 * 「图形设置」下按原卡片分组：标题设置 / 坐标轴设置 / 图例设置 / 图形颜色 / 图形大小。
 * 图可以直接拖拽旋转（左键拖动），松手后按当前视角重画，导出即所见。
 */
Pages.tool_line3d = function (view, it) {
  const S = {
    t1: null, data: null, tab: '1', demo: null,
    style: {
      width: 680, height: 540, title: '', font: 'Arial', fontSize: 10,
      azim: -60, elev: 22, cmap: 'jet', lw: 2.2,
      colorbar: true, cbarTitle: 'Z', cbarSize: 9,
      xlab: 'X', ylab: 'Y', zlab: 'Z', axisColor: '#333b47', axisColor2: '#1c2230',
      labelFont: 'Arial', labelSize: 8.4, frameColor: '#c3cad6',
      titleSize: 13, titleColor: '#1c2230', titleBold: false,
    },
  };
  const ui = TK.shell(view, {
    title: it.name || '3维折线图',
    sub: '三列 X / Y / Z → 空间折线，颜色是 Z，可拖动旋转',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="l3-name">文件名</label>'
    + '<input id="l3-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="l3-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="l3-demo" style="flex:1">示例数据</button></div></div>'
    + '<div class="tk-drop" id="l3d-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">三列：X、Y、Z，按行顺序连成折线。首行是列名（会拿来做轴标题）；'
    + '中间夹了文字列（如 ID）会自动挑出前三个数值列</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="l3-dims" style="margin:0"></span></div>'
    + '<div id="l3-grid"></div>'
    + '<div class="tk-hint" id="l3-msg">只要一张表：三列 X / Y / Z。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="l3-run">上传</button>'
    + '<button class="btn sm" id="l3-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN_SEC = [0, 3];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN_SEC.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        tip: '整张图的字体。投英文刊用 Arial / Times。',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 9, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="l3-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('坐标轴设置',
      '<div class="tk-hint" style="margin:2px 0 8px">文本样式</div>'
      + TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', tip: '默认取表头第一列的名字。' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', tip: '默认取表头第二列的名字。' }, S.style.ylab)
      + TK.field({ key: 'style.zlab', label: 'Z 轴标题', type: 'text', tip: '默认取表头第三列的名字。' }, S.style.zlab)
      + TK.field({ key: 'style.axisColor2', label: '轴标题颜色', type: 'color' }, S.style.axisColor2)
      + '<div class="tk-hint" style="margin:10px 0 8px">标签样式</div>'
      + TK.field({
        key: 'style.labelFont', label: '字体选择', type: 'select',
        tip: '刻度数字的字体，可与轴标题不同。',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.labelFont)
      + TK.field({
        key: 'style.labelSize', label: '字号选择', type: 'range', min: 5, max: 16, step: 0.2,
        tip: '刻度数字的字号。',
      }, S.style.labelSize))
    + sec('图例设置',
      TK.field({
        key: 'style.colorbar', label: '显示色带', type: 'switch',
        tip: '右侧的 Z 值色带。关掉后图更干净，但读者读不出颜色对应的数值。',
      }, S.style.colorbar)
      + TK.field({
        key: 'style.cbarTitle', label: '色带标题', type: 'text', ph: '留空则不画，如 Z',
        tip: '色带顶部的小标题，一般写 Z 轴变量名。',
      }, S.style.cbarTitle)
      + TK.field({
        key: 'style.cbarSize', label: '色带字号', type: 'range', min: 5, max: 14, step: 0.5,
      }, S.style.cbarSize))
    + sec('图形颜色',
      TK.field({
        key: 'style.cmap', label: '配色方案', type: 'select',
        tip: '按线段两端 Z 的均值取色，沿整条路径渐变。jet 接近原图；投稿更稳的是 viridis 或 RdBu（色盲友好、灰度打印不丢层次）。',
        options: Object.keys(L3.CMAP_NAMES).map((k) => ({ v: k, t: L3.CMAP_NAMES[k] })),
      }, S.style.cmap)
      + TK.field({
        key: 'style.lw', label: '线条粗细', type: 'range', min: 0.5, max: 6, step: 0.1,
        tip: '折线宽度。数据很密（点数多）时用细一点更清晰。',
      }, S.style.lw)
      + '<div class="tk-hint" style="margin-top:6px">视角</div>'
      + TK.field({
        key: 'style.azim', label: '方位角', type: 'range', min: -180, max: 180, step: 5,
        tip: '绕着 Z 轴转的角度（与 matplotlib view_init 的 azim 同义）。也可在图上按住左键直接拖。',
      }, S.style.azim)
      + TK.field({
        key: 'style.elev', label: '仰角', type: 'range', min: 5, max: 85, step: 1,
        tip: '俯视角度：小一点接近平视，大一点接近俯视。',
      }, S.style.elev))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="l3-preset">参数复原</button>'
    + '<button class="btn sm primary" id="l3-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：把每行 (X, Y, Z) 当成三维空间里的一个点，按数据顺序把相邻点连成一条折线，'
      + '形成一条穿越三维空间的数据路径。颜色是 Z 值（右侧色带对应），沿路径渐变。适合看随时间或序号演化的三维轨迹，'
      + '例如时间 + 两个特征变量 + 一个响应变量。</p>'
    + '<p><b>与 3D 散点的区别</b>：散点只画点，折线额外把点按行顺序连起来，能追踪走向和缠绕模式；'
      + '但与二维折线图不同，这里的横轴不是时间刻度而是空间 X/Y 平面，识别趋势主要靠颜色和连线走向。</p>'
    + '<p><b>数据口径</b>：第一列 X、第二列 Y、第三列 Z，按行顺序连线；不做插值、不重排采样顺序。'
      + '中间夹的文字列（如 ID）会按「能解析成数」自动挑出前三个数值列。点数上限 6 万，超出请先抽稀。</p>'
    + '<p><b>投影与视角</b>：正交投影（不是透视），方位角与仰角与 matplotlib 的 view_init 同义。'
      + '左键拖动可旋转，松手按当前视角重画，导出即所见。折线按采样顺序绘制，不做深度排序。</p>'
    + '<p><b>两点使用建议</b>：一是投稿优先用 viridis / RdBu，jet 虽然直观但灰度打印会丢层次、'
      + '且对色觉异常读者不友好；二是颜色必须配色带，只有颜色没有数值的立体折线图，审稿人会要求补刻度。</p>'
    + '<p><b>边界</b>：这是计算结果的可视化，颜色与坐标不等同于湿实验的亲和力、活性或安全性结论。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = '';
    i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, num) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:170px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (num ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows, nColMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 4);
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
        + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 12 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#l3-grid');
    const dims = view.querySelector('#l3-dims');
    if (!el) return;
    if (dims) {
      dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    }
    el.innerHTML = gridOf(S.t1, 4);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      const d = L3.parseTable(S.t1);
      S.data = d;
      /* 轴标题用表头，除非用户改过 */
      if (!S.labTouched) {
        S.style.xlab = d.labs[0];
        S.style.ylab = d.labs[1];
        S.style.zlab = d.labs[2];
        syncLabels();
      }
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(L3.fig(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    const zmin = Math.min.apply(null, d.z), zmax = Math.max.apply(null, d.z);
    const xmin = Math.min.apply(null, d.x), xmax = Math.max.apply(null, d.x);
    const ymin = Math.min.apply(null, d.y), ymax = Math.max.apply(null, d.y);
    ui.setChips('<span class="chip ok">点 <b>' + d.n + '</b></span>'
      + '<span class="chip">线段 <b>' + (d.n - 1) + '</b></span>'
      + '<span class="chip">X <b>' + xmin.toFixed(2) + '–' + xmax.toFixed(2) + '</b></span>'
      + '<span class="chip">Y <b>' + ymin.toFixed(2) + '–' + ymax.toFixed(2) + '</b></span>'
      + '<span class="chip">Z <b>' + zmin.toFixed(2) + '–' + zmax.toFixed(2) + '</b></span>'
      + '<span class="chip">视角 <b>' + Math.round(S.style.azim) + '° / ' + Math.round(S.style.elev) + '°</b></span>');
    ui.setStatus('折线 ' + d.n + ' 个点，Z 范围 ' + zmin.toFixed(3) + '–' + zmax.toFixed(3)
      + '。左键拖动可旋转。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#l3-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#l3-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/line3d/demo_data.json')).json();
      const rows = [d.columns].concat(d.rows);
      S.demo = rows;
      setT1(rows, '示例数据（螺旋折线，X / Y / Z）');
      view.querySelector('#l3-msg').innerHTML = '示例数据：<b>' + (rows.length - 1) + '</b> 个点，'
        + '一条沿 Z 上升的空间螺旋。换自己的数据点「选择文件」或直接拖进来。';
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
  view.querySelector('#l3-pick').addEventListener('click', () => view.querySelector('#l3d-drop').click());
  view.querySelector('#l3-demo').addEventListener('click', loadDemo);
  view.querySelector('#l3-run').addEventListener('click', run);
  view.querySelector('#l3-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(L3.csvOf(S.data), 'line3d_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#l3-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#l3-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#l3-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    S.labTouched = false;
    if (S.data) {
      S.style.xlab = S.data.labs[0]; S.style.ylab = S.data.labs[1]; S.style.zlab = S.data.labs[2];
    }
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#l3-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.line3d.style', JSON.stringify(S.style));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  function syncLabels() {
    ['xlab', 'ylab', 'zlab'].forEach((k) => {
      const el = view.querySelector('[data-bind="style.' + k + '"]');
      if (el) el.value = S.style[k];
    });
  }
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
    const b = view.querySelector('#l3-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  /* 拖拽旋转 */
  (function dragRotate() {
    const host = view.querySelector('#tk-plot');
    if (!host) return;
    let on = false, lx = 0, ly = 0, az0 = 0, el0 = 0, moved = false, raf = 0;
    host.style.cursor = 'grab';
    host.addEventListener('mousedown', (e) => {
      if (!S.data || e.button !== 0) return;
      on = true; moved = false;
      lx = e.clientX; ly = e.clientY;
      az0 = S.style.azim; el0 = S.style.elev;
      host.style.cursor = 'grabbing';
      e.preventDefault();
    });
    window.addEventListener('mousemove', (e) => {
      if (!on) return;
      const dx = e.clientX - lx, dy = e.clientY - ly;
      if (Math.abs(dx) + Math.abs(dy) > 3) moved = true;
      S.style.azim = Math.max(-180, Math.min(180, az0 + dx * 0.6));
      S.style.elev = Math.max(5, Math.min(85, el0 - dy * 0.4));
      if (!raf) {
        raf = requestAnimationFrame(() => {
          raf = 0;
          paint();
          const a = view.querySelector('[data-bind="style.azim"]');
          const b2 = view.querySelector('[data-bind="style.elev"]');
          if (a) a.value = S.style.azim;
          if (b2) b2.value = S.style.elev;
          const la = view.querySelector('[data-for="style.azim"]');
          const lb = view.querySelector('[data-for="style.elev"]');
          if (la) la.textContent = Math.round(S.style.azim);
          if (lb) lb.textContent = Math.round(S.style.elev);
        });
      }
    });
    window.addEventListener('mouseup', () => {
      if (!on) return;
      on = false;
      host.style.cursor = 'grab';
      if (moved) Tools.toast('视角：' + Math.round(S.style.azim) + '° / ' + Math.round(S.style.elev) + '°');
    });
  })();

  Tools.dropzone(view.querySelector('#l3d-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'style.xlab' || path === 'style.ylab' || path === 'style.zlab') S.labTouched = true;
    paint();
  });

  ui.onExport(() => 'line3d_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.line3d.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
