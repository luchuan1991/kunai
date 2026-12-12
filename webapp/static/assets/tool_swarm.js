/* 蜂群图 页面（科研作图 → 蜂群图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片六组：图形颜色 / 图表设置 / 标题设置 / 坐标轴设置 / 图例设置 / 图形大小。
 * 数据：一行一列都可，每一列是一个蜂群（一组），首行列名显示在 X 轴上。
 */
Pages.tool_swarm = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, SWARM.DEFAULT_STYLE) };
  const ui = TK.shell(view, {
    title: it.name || '蜂群图',
    sub: '每一列一个蜂群：点沿数值排开、互不重叠，组的分布形状一眼可见',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="sw-name">文件名</label>'
    + '<input id="sw-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="sw-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="sw-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="sw-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首行是组名（会显示在 X 轴上），'
    + '下面每一列是一组数值。列数、行数都不限。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="sw-dims" style="margin:0"></span></div>'
    + '<div id="sw-grid"></div>'
    + '<div class="tk-hint" id="sw-msg">每列一组：列头是组名，列里是数值。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="sw-run">上传</button>'
    + '<button class="btn sm" id="sw-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const colorFields = [0, 1, 2, 3, 4].map((i) => TK.field({
    key: 'style.colors.' + i, label: '第 ' + (i + 1) + ' 组',
    type: 'color',
  }, (S.style.colors || [])[i] || '#cccccc')).join('');

  ui.pane('图形设置',
    sec('图形颜色',
      '<div class="tk-hint" style="margin:2px 0 8px">按组号取色，组数超过 5 就循环用。'
      + '默认五色取自原卡片实测像素（浅棕 / 紫 / 蓝 / 粉 / 青）。</div>'
      + colorFields
      + TK.field({ key: 'style.alpha', label: '点的透明度', type: 'range', min: 0.2, max: 1, step: 0.05,
        tip: '原卡片是 0.8：重叠的地方颜色自动加深，密的地方更密，等于白送一层密度信息。' }, S.style.alpha)
      + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="sw-recolor">恢复默认配色</button></div>')
    + sec('图表设置',
      TK.field({ key: 'style.mode', label: '蜂群排布', type: 'select',
        options: [
          { v: 'swarm', t: 'swarm（蜂群，默认）' },
          { v: 'compactswarm', t: 'compactswarm（紧凑蜂群）' },
          { v: 'center', t: 'center（以中位数为心）' },
          { v: 'hex', t: 'hex（六边形格）' },
          { v: 'square', t: 'square（正方形格）' },
        ] }, S.style.mode)
      + TK.field({ key: 'style.spacing', label: '散点间距', type: 'range', min: 0, max: 2, step: 0.05,
        tip: '0 点挤到半重叠，1 点刚好相切（默认），2 拉开半个点径的空隙。' }, S.style.spacing)
      + TK.field({ key: 'style.dotR', label: '散点大小', type: 'range', min: 1, max: 12, step: 0.1 }, S.style.dotR)
      + TK.field({ key: 'style.dotStrokeW', label: '散点描边', type: 'range', min: 0, max: 2, step: 0.1,
        tip: '原卡片无描边。深色底或想强调个体时可加一圈白边。' }, S.style.dotStrokeW)
      + TK.field({ key: 'style.dotStroke', label: '描边颜色', type: 'color' }, S.style.dotStroke)
      + TK.field({ key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times New Roman' },
          { v: 'Microsoft YaHei', t: '微软雅黑' }] }, S.style.font)
      + TK.field({ key: 'style.baseSize', label: '基础字号', type: 'range', min: 8, max: 18, step: 0.5,
        tip: '刻度数字与组名共用；改大后左侧留白会自动加宽。' }, S.style.baseSize)
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg))
    + sec('标题设置',
      TK.field({ key: 'style.titleOn', label: '显示标题', type: 'switch',
        tip: '原卡片标题在页面顶部，图上没有标题，所以默认关闭。' }, S.style.titleOn)
      + TK.field({ key: 'style.title', label: '标题文字', type: 'text', ph: '留空则不显示' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 30, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xTitle', label: 'X 轴标题', type: 'text', ph: '留空则不显示' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text', ph: '留空则不显示' }, S.style.yTitle)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 8, max: 22, step: 0.5 }, S.style.axisTitleSize)
      + TK.field({ key: 'style.axisTitleBold', label: '轴标题加粗', type: 'switch' }, S.style.axisTitleBold)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.axisW', label: '轴线粗细', type: 'range', min: 0.3, max: 3, step: 0.1 }, S.style.axisW)
      + TK.field({ key: 'style.tickOn', label: '刻度短线', type: 'switch' }, S.style.tickOn)
      + '<div class="tk-hint" style="margin:8px 0 6px">Y 轴默认按数据取整数上下界（4.1~9.4 → 4~10）；'
      + '三项留空即全自动。</div>'
      + TK.field({ key: 'style.yMin', label: 'Y 最小值', type: 'number', num: true, ph: '自动' }, S.style.yMin)
      + TK.field({ key: 'style.yMax', label: 'Y 最大值', type: 'number', num: true, ph: '自动' }, S.style.yMax)
      + TK.field({ key: 'style.yStep', label: 'Y 刻度间隔', type: 'number', num: true, ph: '自动' }, S.style.yStep)
      + TK.field({ key: 'style.gridOn', label: '显示网格', type: 'switch',
        tip: '原卡片无网格，默认关闭。' }, S.style.gridOn)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor))
    + sec('图例设置',
      TK.field({ key: 'style.legendOn', label: '显示图例', type: 'switch' }, S.style.legendOn)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.legendSize)
      + '<div class="tk-hint" style="margin:6px 0 0">图例固定在绘图区右侧、上下居中，'
      + '方形色块 + 组名，与原卡片一致。</div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 340 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 240 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="sw-preset">参数复原</button>'
    + '<button class="btn sm primary" id="sw-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：每一列是一组，组内每个数值一个点。'
      + '同一高度放不下就左右挪一格，所以数值密的地方簇就宽——宽度本身就是密度。</p>'
    + '<p><b>五种排布</b>：swarm 是默认，新点先试中心列，撞了往右一列、再往左一列，'
      + '所以簇左右对称、最贴近中线，原卡片用的就是这一种；'
      + 'compactswarm 把列距与行距都收到 0.7 倍，簇更窄更省地方，适合组多的情况；'
      + 'center 从该组<b>中位数</b>那一点起向两侧铺，簇的对称轴就是中位数，看集中趋势最直接；'
      + 'hex / square 把纵向量化成行、行内从中间往两边填，hex 隔行错半个点径，'
      + '排出来像蜂窝，square 是规整方格，点多时最省地方，但点会被吸附到行上（最多偏半个点径）。</p>'
    + '<p><b>簇不会黏在一起</b>：每组只允许占到本分带的 84%，'
      + '算出来超出就自动把纵向判定收一档重排——宁可让同列的点多叠一点，'
      + '也不会让两组点混成一片看不出边界。</p>'
    + '<p><b>透明度 0.8</b>：原卡片就是半透明点，两个点叠上颜色更深。'
      + '这不是美化，是额外的密度编码：颜色越深说明那里点越挤。'
      + '要投黑白印刷就把透明度拉到 1、改用描边区分重叠。</p>'
    + '<p><b>数值没有被改动</b>：swarm / compactswarm / center 三种排布里，点的纵向位置就是原始数值，'
      + '只横向挪；hex / square 会把点吸到最近的行走上，最大偏移半个点径'
      + '（本图约 0.06 个单位，六个刻度之间看不出来）。要严格保持数值位置，就别用这两种。</p>'
    + '<p><b>和「蜂群图」老卡的区别</b>：老卡是后端出图、吃长表（分组列 + 数值列）；'
      + '这张是浏览器实时渲染、吃宽表（一列一组），多了五种排布、间距与透明度可调，'
      + '还能直接导 PNG/PDF/SVG/TIFF。</p>'
    + '<p><b>适用边界</b>：每组几十到几百个点最合适。上千个点会糊成一团，'
      + '该换小提琴图或密度图；要标显著性请用箱线散点图那类带检验的卡。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, num2) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:120px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (num2 ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, 6);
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
        + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j >= 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '预览前 ' + nRow + ' 行 × ' + nCol + ' 列。</div>';
  }
  function renderGrid() {
    const el = view.querySelector('#sw-grid');
    const dims = view.querySelector('#sw-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 计算与出图 ---------------- */
  const MODE_TXT = {
    swarm: 'swarm 蜂群', compactswarm: 'compactswarm 紧凑', center: 'center 以中位数为心',
    hex: 'hex 六边形格', square: 'square 正方形格',
  };

  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = SWARM.parseRows(S.t1);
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
      ui.setPlot(SWARM.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    const r = SWARM.yRange(d, S.style);
    const mult = d.colors || 0;
    ui.setChips('<span class="chip ok">组 <b>' + d.nG + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 ' + d.skipped + ' 格</span>' : '')
      + '<span class="chip">点 ' + d.n + '</span>'
      + '<span class="chip">' + (MODE_TXT[S.style.mode] || S.style.mode) + '</span>');
    const dens = d.groups.slice().sort((a, b) => b.vals.length - a.vals.length)[0];
    ui.setStatus(d.nG + ' 组、共 ' + d.n + ' 个点（最大组 ' + dens.name + ' ' + dens.vals.length
      + '）；Y 轴 ' + SWARM.fmt(r.y0) + '–' + SWARM.fmt(r.y1) + '（步长 ' + SWARM.fmt(r.step) + '）'
      + '，排布 ' + (MODE_TXT[S.style.mode] || S.style.mode) + '。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#sw-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#sw-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/swarm/demo_data.json')).json();
      setT1(d.rows, '示例数据（5 组 × 50 点）');
      view.querySelector('#sw-msg').innerHTML = '示例数据：5 组（Group A~E），每组 50 个点，数值 4.1~9.4。'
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
  view.querySelector('#sw-pick').addEventListener('click', () => view.querySelector('#sw-drop').click());
  view.querySelector('#sw-demo').addEventListener('click', loadDemo);
  view.querySelector('#sw-run').addEventListener('click', run);
  view.querySelector('#sw-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(SWARM.toCsv(S.data), 'swarm_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#sw-recolor').addEventListener('click', () => {
    S.style.colors = SWARM.DEFAULT_STYLE.colors.slice();
    syncDom();
    if (S.data) paint();
    Tools.toast('配色已恢复');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#sw-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#sw-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.swarm.style', JSON.stringify(S.style));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null && v !== '') el.value = v;
      else if (v == null) el.value = '';
    });
    view.querySelectorAll('[data-for]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.for);
      el.textContent = v == null ? '' : v;
    });
  }

  Tools.dropzone(view.querySelector('#sw-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, () => paint());
  ui.onExport(() => 'swarm_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.swarm.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
