/* 3D 曲面图页面（科研作图 → 高阶分析）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，
 * 「图形设置」下按原卡片分组：图表设置 / 标题设置 / 坐标轴设置 / 图例设置 / 图形大小。
 * 图可以直接拖拽旋转（左键拖动），松手后按当前视角重画，导出即所见。
 */
Pages.tool_surface3d = function (view, it) {
  const S = {
    t1: null, data: null, grid: null, tab: '1', demo: null,
    style: {
      width: 680, height: 540, title: '', font: 'Arial', fontSize: 10,
      azim: -60, elev: 22, cmap: 'jet', mesh: true, shade: true,
      colorbar: true, cbarTitle: '', cbarSize: 8,
      xlab: 'X', ylab: 'Y', zlab: 'Z', axisColor: '#333b47', axisColor2: '#1c2230',
      labelFont: 'Arial', labelSize: 7.8, frameColor: '#b9c0cc',
      titleSize: 13, titleColor: '#1c2230', titleBold: false,
    },
  };
  const ui = TK.shell(view, {
    title: it.name || '3D 曲面图',
    sub: 'X / Y / Z 三列 → 立体曲面，颜色是高度，可拖动旋转',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="s3-name">文件名</label>'
    + '<input id="s3-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="s3-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="s3-demo" style="flex:1">示例数据</button></div></div>'
    + '<div class="tk-drop" id="s3d-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">三列：X、Y、Z。首行是列名（会拿来做轴标题），'
    + '规则网格或散点都行——不是网格会自动插值</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="s3-dims" style="margin:0"></span></div>'
    + '<div id="s3-grid"></div>'
    + '<div class="tk-hint" id="s3-msg">只要一张表：三列 X / Y / Z。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="s3-run">上传</button>'
    + '<button class="btn sm" id="s3-csv">导出网格表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN_SEC = [0, 2];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN_SEC.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({
        key: 'style.azim', label: '方位角', type: 'range', min: -180, max: 180, step: 5,
        tip: '绕着 Z 轴转的角度（与 matplotlib view_init 的 azim 同义）。'
          + '也可以在图上按住左键直接拖，松手后按新角度重画。',
      }, S.style.azim)
      + TK.field({
        key: 'style.elev', label: '仰角', type: 'range', min: 5, max: 85, step: 1,
        tip: '俯视角度：小一点接近平视，峰谷更明显；大一点接近俯视，平面格局更清楚。',
      }, S.style.elev)
      + TK.field({
        key: 'style.cmap', label: '配色方案', type: 'select',
        tip: '按 Z 值取色。jet 是原图的彩虹配色；投稿更稳的是 viridis 或 RdBu（色盲友好、灰度打印不丢层次）。',
        options: Object.keys(S3D.CMAP_NAMES).map((k) => ({ v: k, t: S3D.CMAP_NAMES[k] })),
      }, S.style.cmap)
      + TK.field({
        key: 'style.mesh', label: '网格线', type: 'switch',
        tip: '每个格子描一条细边，能看出采样密度；数据很密时关掉更干净。',
      }, S.style.mesh)
      + TK.field({
        key: 'style.shade', label: '明暗', type: 'switch',
        tip: '按格子坡度做轻微明暗，增强立体感。关掉后颜色只由高度决定，适合配色卡。',
      }, S.style.shade))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        tip: '整张图的字体。投英文刊用 Arial / Times。',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 9, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="s3-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('坐标轴设置',
      '<div class="tk-hint" style="margin:2px 0 8px">文本样式</div>'
      + TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        tip: '坐标轴标题的字体，与全图一致。',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', tip: '默认取表头第一列的名字。' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', tip: '默认取表头第二列的名字。' }, S.style.ylab)
      + TK.field({ key: 'style.zlab', label: 'Z 轴标题', type: 'text', tip: '默认取表头第三列的名字。' }, S.style.zlab)
      + TK.field({ key: 'style.axisColor2', label: '字体颜色', type: 'color' }, S.style.axisColor2)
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
        tip: '右侧的高度色带。关掉后图更干净，但读者读不出颜色对应的数值。',
      }, S.style.colorbar)
      + TK.field({
        key: 'style.cbarTitle', label: '色带标题', type: 'text', ph: '留空则不画，如 Z',
        tip: '色带顶部的小标题，一般写 Z 轴变量名。',
      }, S.style.cbarTitle)
      + TK.field({
        key: 'style.cbarSize', label: '色带字号', type: 'range', min: 5, max: 14, step: 0.5,
      }, S.style.cbarSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="s3-preset">参数复原</button>'
    + '<button class="btn sm primary" id="s3-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：把三列数当成 (X, Y, Z) 的三维点，Z 作为高度铺成一个曲面。'
      + '颜色是 Z 值（右侧色带对应），峰谷与梯度一眼可辨。适合看响应面、地形、模型输出的二维扫描。</p>'
    + '<p><b>网格化</b>：若 X、Y 的唯一值个数相乘正好等于行数，直接当规则网格拼；'
      + '否则用反距离加权（IDW，取最近 4 个点）插到 60×60 的格子上，状态栏会标「已插值」。'
      + '插值只是为了让画面连续，不代表数据真的有那些点——原始采样密度会体现在网格线里。</p>'
    + '<p><b>投影与遮挡</b>：正交投影（不是透视），方位角与仰角与 matplotlib 的 view_init 同义。'
      + '按四边形的平均深度从远到近画（画家算法），单调高程面不会互相穿插；'
      + '如果曲面在某个视角下自相交（比如悬垂），近处可能被远处的格子盖住，换个角度即可。</p>'
    + '<p><b>坐标盒</b>：三条轴按「X 取最低、Y 取最右、Z 取最左」的棱来画，与 matplotlib 的习惯一致；'
      + '刻度与轴标题都在盒外，不会压住曲面。旋转到别的角度时会重新挑棱。</p>'
    + '<p><b>两点使用建议</b>：一是投稿优先用 viridis / RdBu，jet 虽然直观但灰度打印会丢层次、'
      + '且对色觉异常读者不友好；二是颜色必须配色带，只有颜色没有数值的曲面图，审稿人会要求补刻度。</p>'
    + '<p><b>方法学出处</b>：Cleveland &amp; McGill 1984（三维散点与曲面图的图形感知）；'
      + 'Hunter 2007（matplotlib）；Ware 2012《Information Visualization》第 5 章（深度线索与遮挡）。</p>'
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
    const el = view.querySelector('#s3-grid');
    const dims = view.querySelector('#s3-dims');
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
      const d = S3D.parseTable(S.t1);
      S.data = d;
      S.grid = S3D.gridify(d, 160);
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
    if (!S.grid) return;
    try {
      ui.setPlot(S3D.fig(S.grid, S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const g = S.grid, d = S.data;
    const zs = g.z.flat().filter((v) => isFinite(v));
    const zmin = Math.min.apply(null, zs), zmax = Math.max.apply(null, zs);
    ui.setChips('<span class="chip ok">点 <b>' + d.n + '</b></span>'
      + '<span class="chip">网格 <b>' + g.nx + '×' + g.ny + '</b></span>'
      + '<span class="chip">X <b>' + g.x[0].toFixed(2) + '–' + g.x[g.nx - 1].toFixed(2) + '</b></span>'
      + '<span class="chip">Y <b>' + g.y[0].toFixed(2) + '–' + g.y[g.ny - 1].toFixed(2) + '</b></span>'
      + '<span class="chip">Z <b>' + zmin.toFixed(2) + '–' + zmax.toFixed(2) + '</b></span>'
      + '<span class="chip">视角 <b>' + Math.round(S.style.azim) + '° / ' + Math.round(S.style.elev) + '°</b></span>');
    ui.setStatus('曲面 ' + g.nx + ' × ' + g.ny + ' 个格点，Z 范围 ' + zmin.toFixed(3) + '–' + zmax.toFixed(3)
      + (g.exact ? '；数据本身是规则网格' : '；数据不是网格，已按 IDW 插值（最近 4 点）')
      + '。左键拖动可旋转。');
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
      const d = await (await fetch('/static/tools/surface3d/demo_data.json')).json();
      const rows = [d.columns].concat(d.rows);
      S.demo = rows;
      setT1(rows, '示例数据（50 × 50 网格，X / Y / Z）');
      view.querySelector('#s3-msg').innerHTML = '示例数据：<b>2500</b> 个点（50 × 50 规则网格），'
        + 'Z 是双峰响应面。换自己的数据点「选择文件」或直接拖进来。';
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
  view.querySelector('#s3-pick').addEventListener('click', () => view.querySelector('#s3d-drop').click());
  view.querySelector('#s3-demo').addEventListener('click', loadDemo);
  view.querySelector('#s3-run').addEventListener('click', run);
  view.querySelector('#s3-csv').addEventListener('click', () => {
    if (!S.grid) { Tools.toast('还没有结果', true); return; }
    Tools.download(S3D.csvOf(S.grid, S.data), 'surface3d_grid_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#s3-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#s3-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#s3-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    S.labTouched = false;
    if (S.data) {
      S.style.xlab = S.data.labs[0]; S.style.ylab = S.data.labs[1]; S.style.zlab = S.data.labs[2];
    }
    syncDom();
    if (S.grid) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#s3-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.surface3d.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#s3-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  /* 拖拽旋转：左键按下记录起点，移动时改方位角/仰角，抬手重画一次 */
  (function dragRotate() {
    const host = view.querySelector('#tk-plot');
    if (!host) return;
    let on = false, lx = 0, ly = 0, az0 = 0, el0 = 0, moved = false, raf = 0;
    host.style.cursor = 'grab';
    host.addEventListener('mousedown', (e) => {
      if (!S.grid || e.button !== 0) return;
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

  Tools.dropzone(view.querySelector('#s3d-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'style.xlab' || path === 'style.ylab' || path === 'style.zlab') S.labTouched = true;
    paint();
  });

  ui.onExport(() => 'surface3d_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.surface3d.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
