/* 极坐标分组堆叠柱状图页面（科研作图 → 基础分析 / 极坐标）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图分五组：图表设置 / 标题设置 / 坐标轴设置 / 图例设置 / 图形大小。
 */
Pages.tool_polarstack = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, PGS.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '极坐标分组堆叠柱状图',
    sub: '一圈读三件事：分组长条、每格的堆叠构成、径向刻度；起点在正下方，顺时针铺开',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">宽表：第 1 列类别、第 2 列分组，其余每列一个样本；'
    + '每格一根堆叠柱，样本按列顺序由内往外叠。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">整行都是 0/空的行会跳过并报数。</div>'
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
    sec('图表设置',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(PGS.PALETTE_NAMES).map((k) => ({ v: k, t: PGS.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="gc-rows" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 10px"><button class="btn sm" id="gc-random">随机变色</button></div>'
      + TK.field({ key: 'style.startDeg', label: '起点角度（度）', type: 'range', min: 0, max: 360, step: 5,
        tip: '180 = 正下方起、顺时针铺开（原图如此）；0 = 正上方。' }, S.style.startDeg)
      + TK.field({ key: 'style.barWidth', label: '柱宽占格子比例', type: 'range', min: 0.4, max: 1, step: 0.02,
        tip: '原脚本 width = 0.9。' }, S.style.barWidth)
      + TK.field({ key: 'style.holeR', label: '中心孔占比', type: 'range', min: 0.05, max: 0.5, step: 0.01,
        tip: '孔半径 / 外径，实测 0.26。' }, S.style.holeR)
      + TK.field({ key: 'style.barOuter', label: '柱区外沿', type: 'range', min: 0.5, max: 1, step: 0.005,
        tip: '柱子的最大半径 / 外径，实测 0.906（与环带内径重合，轴顶值正好顶到环）。' }, S.style.barOuter)
      + TK.field({ key: 'style.ringInner', label: '环带内径', type: 'range', min: 0.6, max: 0.99, step: 0.005,
        tip: '实测 0.906，环带厚 0.094。' }, S.style.ringInner)
      + TK.field({ key: 'style.gapDeg', label: '额外留白（度）', type: 'range', min: 0, max: 4, step: 0.1 }, S.style.gapDeg))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '图标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 28, step: 0.5 }, S.style.titleSize))
    + sec('坐标轴设置',
      TK.field({ key: 'style.axis', label: '显示径向主轴', type: 'switch' }, S.style.axis)
      + TK.field({ key: 'style.axisStep', label: '刻度步长', type: 'number', num: true, step: 50, min: 0,
        tip: '留空 = 自动（按最大值挑 1/1.5/2/2.5/3/4/5 档，1844 → 2100 / 步长 300）。' }, S.style.axisStep)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 6, max: 18, step: 0.5 }, S.style.axisSize)
      + TK.field({
        key: 'style.axisLabelMode', label: '刻度排法', type: 'select',
        options: [{ v: 'flat', t: '横向贴轴（默认，读得清）' }, { v: 'tangent', t: '沿轴转动（原图样式）' }],
        tip: '沿轴转时 8 个刻度会互相压住，原图就是这样；横向排不会。',
      }, S.style.axisLabelMode)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.grid', label: '虚线同心网格', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor))
    + sec('标签与图例',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.catSize', label: '类别名字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.catSize)
      + TK.field({ key: 'style.catR', label: '类别名半径', type: 'range', min: 1.0, max: 1.3, step: 0.005,
        tip: '相对于外径，1.06 = 贴着环带外沿。' }, S.style.catR)
      + TK.field({ key: 'style.catRotate', label: '类别名随角度旋转', type: 'switch',
        tip: '关（默认）＝全部水平，与原图一致。' }, S.style.catRotate))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 400 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这套画法来自哪</b>：CNSknowall 2026-06-11 推文复现的 Nature 极坐标分组堆叠柱状图。'
      + '原脚本用 ggplot 的 <code>coord_polar()</code> 把「类别 × 样本」的堆叠柱卷成圆，'
      + '再叠一层 <code>geom_tile(y = 120)</code> 当分组色带，最后手工加径向轴和虚线网格。'
      + '这里把同样的结构直接渲染成矢量图，参数一一对应。</p>'
    + '<p><b>三个半径各管什么</b>：中心孔 0.26、柱区 0.26→0.906、环带 0.906→1.0（都按外径归一）。'
      + '轴的 0…最大值正好铺满柱区，所以「值 = 轴顶」的那根柱会顶到环带内沿。'
      + '本例最大值 1844 → 轴顶 2100、步长 300，与截图上的 0/300/…/2100 逐格一致。</p>'
    + '<p><b>起点为什么在正下方</b>：截图从 6 点位置起、顺时针铺开，第一组（A）落在左下、'
      + 'B 左上、C 正上、D 右下；径向主轴就画在起点那条缝上，刻度朝逆时针侧挑出。</p>'
    + '<p><b>与原图的一处有意差异</b>：刻度数字默认<b>横向</b>贴着轴排（原图是顺着轴转的，'
      + '8 个刻度会叠在一起）；想还原原样，把「刻度排法」切到「沿轴转动」。</p>'
    + '<p><b>读图边界</b>：① 每根柱的总高＝该类别 6 个样本之和，<b>不是</b>单个样本的值；'
      + '② 各样本占比要自己看段长比例，图上不标百分比；③ 分组色带只说明这条属于哪一组，'
      + '不表示数值大小；④ 圆心附近被孔切掉的那段没有数据，别把孔当成 0 刻度。</p>'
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
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, j > 1 && typeof v === 'number')).join('') + '</tr>';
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

  /* ---------------- 取色器：分组 + 样本 ---------------- */
  function pal() { return PGS.PALETTES[S.style.palette] || PGS.PALETTES.original; }
  function colorRows() {
    const box = view.querySelector('#gc-rows');
    if (!box) return;
    if (!S.data) { box.innerHTML = '<div class="tk-hint">载入数据后，这里按分组与样本逐个给取色器。</div>'; return; }
    const g = pal().groups;
    const s = pal().samples;
    const row = (label, val, kind, idx) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:3px 0">'
      + '<label style="margin:0;font-size:12px">' + TK.esc(label) + '：</label>'
      + '<input type="color" data-kind="' + kind + '" data-i="' + idx + '" value="' + val + '" '
      + 'style="width:56px;height:24px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff">'
      + '</div>';
    let h = '<div class="tk-hint" style="margin:2px 0">分组色</div>';
    S.data.groups.forEach((name, i) => {
      h += row(name, (S.style.groupColors && S.style.groupColors[i]) || g[i % g.length], 'g', i);
    });
    h += '<div class="tk-hint" style="margin:8px 0 2px">样本色</div>';
    S.data.samples.forEach((name, i) => {
      h += row(name, (S.style.sampleColors && S.style.sampleColors[i]) || s[i % s.length], 's', i);
    });
    box.innerHTML = h;
    box.querySelectorAll('input[type=color]').forEach((el) => {
      el.addEventListener('input', () => {
        const i = +el.dataset.i;
        if (el.dataset.kind === 'g') {
          if (!Array.isArray(S.style.groupColors)) S.style.groupColors = [];
          S.style.groupColors[i] = el.value;
        } else {
          if (!Array.isArray(S.style.sampleColors)) S.style.sampleColors = [];
          S.style.sampleColors[i] = el.value;
        }
        paint();
      });
    });
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = PGS.parse(S.t1);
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
      ui.setPlot(PGS.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const big = d.cats.slice().sort((a, b) => b.sum - a.sum)[0];
    ui.setChips('<span class="chip ok">类别 <b>' + d.cats.length + '</b></span>'
      + '<span class="chip">分组 <b>' + d.groups.length + '</b></span>'
      + '<span class="chip">样本 <b>' + d.samples.length + '</b></span>'
      + '<span class="chip">轴顶 <b>' + d.axisMax + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.cats.length + ' 个类别 × ' + d.samples.length + ' 个样本，'
      + d.groups.length + ' 个分组；从 ' + (+S.style.startDeg || 0) + '° 起顺时针，每格 '
      + (360 / d.cats.length).toFixed(1) + '°。径向轴 0~' + d.axisMax + '（步长 ' + d.axisStep + '）。'
      + '最高一根是 ' + big.name + '（合计 ' + big.sum + '，占轴顶 '
      + (big.sum / d.axisMax * 100).toFixed(1) + '%）。用时 ' + ms + ' ms。'
      + (d.skipped ? ' 跳过 ' + d.skipped + ' 行空行。' : ''));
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
      const d = await (await fetch('/static/tools/polarstack/demo_data.json')).json();
      setT1(d.rows, '示例数据（4 组 12 类别 × 6 样本）');
      view.querySelector('#ds-msg').innerHTML = '示例照平台面板逐格抄录（面板只到 D03 那行）；'
        + '轴顶 2100 / 步长 300 与原图上的刻度一致。';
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
    Tools.download(PGS.toCsv(S.data), 'polar_stack_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gc-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 30 + Math.round(Math.random() * 180);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    if (S.data) {
      S.style.groupColors = S.data.groups.map(rnd);
      S.style.sampleColors = S.data.samples.map(rnd);
      colorRows();
      paint();
    }
    Tools.toast('已随机换色');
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
      localStorage.setItem('kunai.polar_stack.style', JSON.stringify(S.style));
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

  ui.onExport(() => 'polar_stack_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.polar_stack.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    colorRows();
  })();
};
