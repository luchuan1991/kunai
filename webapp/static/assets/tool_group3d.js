/* 分组 3D 折线图页面（数据作图 → 点图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片分组：图表设置 / 标题设置 / 坐标轴设置 / 图形颜色。
 * 图可直接拖拽旋转，松手按当前视角重画，导出即所见。
 */
Pages.tool_group3d = function (view, it) {
  const S = {
    t1: null, data: null,
    style: {
      width: 800, height: 560, title: '', font: 'Arial', fontSize: 10,
      azim: -120, elev: 18, lw: 2.4, markerR: 0, legend: true,
      colors: GL3.DEFAULT_COLORS.slice(),
      xlab: 'X', ylab: 'Y', zlab: 'Z', axisColor: '#333b47', axisColor2: '#1c2230',
      labelSize: 8.6, axisTitleSize: 9, frameColor: '#c9ced8',
      titleSize: 13, titleColor: '#1c2230', titleBold: false,
    },
  };
  const ui = TK.shell(view, {
    title: it.name || '分组3D折线图',
    sub: '首列分组，其余数值列：每组一条空间折线，按组分层着色',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="g3-name">文件名</label>'
    + '<input id="g3-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="g3-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="g3-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="g3d-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列 group 是组名，其余列是该组在各维度的数值。'
    + '每行一条折线；X 是维度序号、Y 是数值、Z 按组分层。首行列名（group / A / B / C…）。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="g3-dims" style="margin:0"></span></div>'
    + '<div id="g3-grid"></div>'
    + '<div class="tk-hint" id="g3-msg">只要一张表：首列组名 + 至少两列数值。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="g3-run">上传</button>'
    + '<button class="btn sm" id="g3-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  /* 图形颜色：每组一个颜色选择，运行时按实际组数重建 */
  function colorRows() {
    if (!S.data) return '<div class="tk-hint">先载入数据。</div>';
    let h = '';
    S.data.groups.forEach((g, i) => {
      h += '<div class="tk-field" style="gap:6px"><label style="width:56px;flex:0 0 56px">'
        + TK.esc(g.name) + '</label>'
        + '<input type="color" class="g3-color" data-g3-color="' + i + '" value="'
        + escColor(S.style.colors[i] || '#56b4e9') + '" style="width:56px;flex:0 0 56px;height:30px;'
        + 'border:1px solid #d7dce6;border-radius:5px;padding:2px;background:#fff;cursor:pointer"></div>';
    });
    h += '<div class="tk-hint" style="margin-top:6px">每条折线单独改颜色，与原卡片一致。</div>';
    return h;
  }
  function escColor(c) { return String(c || '#56b4e9').replace(/"/g, ''); }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({
        key: 'style.azim', label: '方位角', type: 'range', min: -180, max: 180, step: 5,
        tip: '绕竖直轴转的角度（与 matplotlib view_init 的 azim 同义）。也可在图上按住左键直接拖。',
      }, S.style.azim)
      + TK.field({
        key: 'style.elev', label: '仰角', type: 'range', min: 5, max: 85, step: 1,
        tip: '俯视角度：小一点接近平视，大一点接近俯视。',
      }, S.style.elev)
      + TK.field({ key: 'style.lw', label: '线条粗细', type: 'range', min: 0.8, max: 5, step: 0.2 }, S.style.lw)
      + TK.field({ key: 'style.markerR', label: '数据点', type: 'range', min: 0, max: 7, step: 0.5,
        tip: '0 表示不画数据点（与原卡片一致）。' }, S.style.markerR)
      + TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 9, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="g3-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('坐标轴设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', tip: '维度序号方向。' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', tip: '数值方向（竖直）。' }, S.style.ylab)
      + TK.field({ key: 'style.zlab', label: 'Z 轴标题', type: 'text', tip: '分组方向。' }, S.style.zlab)
      + TK.field({ key: 'style.labelSize', label: '刻度字号', type: 'range', min: 5, max: 16, step: 0.2 }, S.style.labelSize)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.axisTitleSize)
      + TK.field({ key: 'style.axisColor2', label: '轴标题颜色', type: 'color' }, S.style.axisColor2))
    + sec('图形颜色', '<div id="g3-colors">' + colorRows() + '</div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="g3-preset">参数复原</button>'
    + '<button class="btn sm primary" id="g3-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：首列是组名，其余列是该组的数值。每个组一条折线，'
      + 'X 是数值维度的序号、Y 是该维度的数值（竖直方向）、Z 按组分层（深度方向）。'
      + '多条折线在空间里分开，便于比较各组的整体走势与相互位置。</p>'
    + '<p><b>数据格式</b>：首列 group（字符或数值），其余列均为数值。每行一个组、一条折线。'
      + '列数即维度数；不同组列数不同时，短的组只画到自己的列数。</p>'
    + '<p><b>投影与视角</b>：正交投影，方位角与仰角与 matplotlib 的 view_init 同义。'
      + '左键拖动可旋转，松手按当前视角重画，导出即所见。Z 轴刻度直接标组名，底部图例对应颜色。</p>'
    + '<p><b>读图口径</b>：Y 轴是原始数值，Z 方向的分离是为了避免折线重叠、不代表组间距离。'
      + '折线的高低起伏才是数值大小的体现。</p>'
    + '<p><b>边界</b>：这是计算结果的可视化，不替代湿实验结论；组间差异需统计检验确认。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, num) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:150px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (num ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows, nColMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 8);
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
      + '预览前 ' + (nRow + 1) + ' 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#g3-grid');
    const dims = view.querySelector('#g3-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1, 8);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = GL3.parseRows(S.t1);
      while (S.style.colors.length < S.data.nGroups) S.style.colors.push('#8172b3');
      rebuildColors();
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function rebuildColors() {
    const host = view.querySelector('#g3-colors');
    if (!host) return;
    host.innerHTML = colorRows();
    host.querySelectorAll('[data-g3-color]').forEach((el) => {
      el.addEventListener('input', () => {
        S.style.colors[+el.dataset.g3Color] = el.value;
        paint();
      });
    });
  }

  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(GL3.fig(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">组 <b>' + d.nGroups + '</b></span>'
      + '<span class="chip">维度 <b>' + d.nDim + '</b></span>'
      + '<span class="chip">Y <b>' + d.ymin + '–' + d.ymax + '</b></span>'
      + '<span class="chip">视角 <b>' + Math.round(S.style.azim) + '° / ' + Math.round(S.style.elev) + '°</b></span>');
    ui.setStatus(d.nGroups + ' 组折线、每组最多 ' + d.nDim + ' 个维度。左键拖动可旋转。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#g3-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#g3-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/group3d/demo_data.json')).json();
      setT1(d.rows, '示例数据（line1 / line2 / line3）');
      view.querySelector('#g3-msg').innerHTML = '示例数据：3 组（line1~line3）、5 个数值维度。'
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
  view.querySelector('#g3-pick').addEventListener('click', () => view.querySelector('#g3d-drop').click());
  view.querySelector('#g3-demo').addEventListener('click', loadDemo);
  view.querySelector('#g3-run').addEventListener('click', run);
  view.querySelector('#g3-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(GL3.toCsv(S.data), 'group3d_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#g3-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#g3-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#g3-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom(); rebuildColors();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#g3-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.group3d.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#g3-bold');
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
        });
      }
    });
    window.addEventListener('mouseup', () => {
      if (!on) return;
      on = false; host.style.cursor = 'grab';
      if (moved) Tools.toast('视角：' + Math.round(S.style.azim) + '° / ' + Math.round(S.style.elev) + '°');
    });
  })();

  Tools.dropzone(view.querySelector('#g3d-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());

  ui.onExport(() => 'group3d_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.group3d.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
