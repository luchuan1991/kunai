/* 极坐标分组柱状图（径向柱形图）页面
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图分九组：图表设置 / 标题设置 / 中心标签设置 / 坐标轴设置 /
 * 标签设置 / 分组标签设置 / 图例设置 / 图形颜色 / 图形大小。
 */
Pages.tool_polargroupbar = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, PCG.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '极坐标分组柱状图',
    sub: '每格一根径向柱、外圈一条组色带；柱从中心孔往外长，虚线同心圈＋径向分隔线读数值',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">长表三列：group（分组）/ name（亚组名）/ value（数值）。'
    + '行序就是圆周顺序，组按首次出现的先后排。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">数值非数字、分组或名称为空的行会跳过并报数；负值按 0。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ds-run">上传</button>'
    + '<button class="btn sm" id="ds-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置（九组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.startDeg', label: '起点角度（度）', type: 'range', min: 0, max: 360, step: 5,
        tip: '180 = 正下方（原图如此），第一组的第 1 格从这里顺时针开始。' }, S.style.startDeg)
      + TK.field({ key: 'style.clockwise', label: '顺时针排列', type: 'switch',
        tip: '关掉则逆时针，第一格仍在起点。' }, S.style.clockwise)
      + TK.field({ key: 'style.holeR', label: '中心孔占比', type: 'range', min: 0.1, max: 0.6, step: 0.005,
        tip: '孔半径 / 外径，实测 0.417。柱从孔边开始长。' }, S.style.holeR)
      + TK.field({ key: 'style.axisR', label: '轴区外沿', type: 'range', min: 0.5, max: 0.98, step: 0.005,
        tip: '轴顶那个值落的半径 / 外径，实测 0.898。' }, S.style.axisR)
      + TK.field({ key: 'style.bandInner', label: '色带内径', type: 'range', min: 0.6, max: 1, step: 0.005,
        tip: '实测 0.917，比轴区外沿再外一点，中间留一道白缝。' }, S.style.bandInner)
      + TK.field({ key: 'style.groupGap', label: '组间留白（度）', type: 'range', min: 0, max: 6, step: 0.5,
        tip: '原图组与组是紧贴的（0）。' }, S.style.groupGap)
      + TK.field({ key: 'style.barWidth', label: '柱宽占格子比例', type: 'range', min: 0.2, max: 1, step: 0.01,
        tip: '实测 7.2° / 15° ≈ 0.48。' }, S.style.barWidth)
      + TK.field({ key: 'style.tintMix', label: '底纹里组色占比', type: 'range', min: 0, max: 0.5, step: 0.01,
        tip: '0.2 = 组色 20% 压白 80%，与截图逐通道吻合。' }, S.style.tintMix)
      + TK.field({ key: 'style.barEdge', label: '柱描边宽', type: 'range', min: 0, max: 2, step: 0.1,
        tip: '0 = 不描边（原图如此）。' }, S.style.barEdge)
      + TK.field({ key: 'style.axisMax', label: '轴顶（手填）', type: 'number', num: true, step: 1, min: 0,
        tip: '留空 = 自动：最大 10.05 → 步长 2 → 轴顶 12。' }, S.style.axisMax)
      + TK.field({ key: 'style.axisStep', label: '刻度步长（手填）', type: 'number', num: true, step: 1, min: 0,
        tip: '留空 = 自动。' }, S.style.axisStep))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '图标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.subText', label: '副标题', type: 'text', ph: '留空则不画' }, S.style.subText)
      + TK.field({ key: 'style.subSize', label: '副标题字号', type: 'range', min: 8, max: 18, step: 0.5 }, S.style.subSize))
    + sec('中心标签设置',
      TK.field({ key: 'style.centerText', label: '文字', type: 'text', ph: '留空则不写' }, S.style.centerText)
      + TK.field({ key: 'style.centerSize', label: '字号', type: 'range', min: 8, max: 64, step: 1 }, S.style.centerSize)
      + TK.field({ key: 'style.centerColor', label: '颜色', type: 'color' }, S.style.centerColor)
      + TK.field({
        key: 'style.centerWeight', label: '字重', type: 'select',
        options: [{ v: 400, t: '常规' }, { v: 600, t: '半粗' }, { v: 700, t: '加粗（原图）' }],
      }, S.style.centerWeight))
    + sec('坐标轴设置',
      TK.field({ key: 'style.grid', label: '同心虚线圆', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.gridOpacity', label: '网格不透明度', type: 'range', min: 0.1, max: 1, step: 0.05 }, S.style.gridOpacity)
      + TK.field({ key: 'style.gridDash', label: '虚线样式', type: 'text', ph: '4 3', tip: 'SVG 的 stroke-dasharray，改成 «0» 就是实线。' }, S.style.gridDash)
      + TK.field({ key: 'style.spoke', label: '径向分隔虚线', type: 'switch' }, S.style.spoke)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 18, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.tickColor', label: '刻度颜色', type: 'color' }, S.style.tickColor)
      + TK.field({ key: 'style.tickHalo', label: '刻度描白边', type: 'switch',
        tip: '刻度压在分隔线上，不描白边会糊。' }, S.style.tickHalo))
    + sec('标签设置',
      TK.field({ key: 'style.catSize', label: '类别名字号', type: 'range', min: 6, max: 20, step: 0.5 }, S.style.catSize)
      + TK.field({ key: 'style.catColor', label: '类别名颜色', type: 'color' }, S.style.catColor)
      + TK.field({ key: 'style.catR', label: '类别名半径', type: 'range', min: 1.0, max: 1.3, step: 0.005,
        tip: '相对外径，1.055 = 贴着色带外面。' }, S.style.catR)
      + TK.field({ key: 'style.catRotate', label: '类别名随角度旋转', type: 'switch',
        tip: '关（默认）＝全部水平，与原图一致。' }, S.style.catRotate))
    + sec('分组标签设置',
      TK.field({ key: 'style.showGroup', label: '在色带里写组名', type: 'switch' }, S.style.showGroup)
      + TK.field({ key: 'style.groupSize', label: '组名字号', type: 'range', min: 7, max: 26, step: 0.5 }, S.style.groupSize)
      + TK.field({ key: 'style.groupColor', label: '组名颜色', type: 'color' }, S.style.groupColor)
      + TK.field({ key: 'style.groupRotate', label: '组名沿弧旋转', type: 'switch',
        tip: '关掉则水平写，弧形带里会显得歪。' }, S.style.groupRotate))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({
        key: 'style.legendPos', label: '位置', type: 'select',
        options: [{ v: 'br', t: '右下（原图）' }, { v: 'bl', t: '左下' }, { v: 'tr', t: '右上' }, { v: 'tl', t: '左上' }, { v: 'right', t: '底部居中' }],
      }, S.style.legendPos)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.legendSize))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(PCG.PALETTE_NAMES).map((k) => ({ v: k, t: PCG.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="gc-rows" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 10px"><button class="btn sm" id="gc-random">随机变色</button>'
      + '<button class="btn sm" id="gc-clear">恢复方案色</button></div>')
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
    + '<p><b>这是什么图</b>：径向柱形图 —— 每个「分组 + 亚组」在圆周上占一格，柱从中心孔往外长到 r(数值)，'
      + '外圈一条组色带把同一个分组圈起来。它比直角坐标的柱状图多一层「组」的信息，'
      + '代价是<b>只能比同组内的长短</b>（不同组长度仍可比，但环向位置不同、隔着色带，眼睛容易看错）。</p>'
    + '<p><b>半径口径</b>（截图量出来的，外径归一到 1.0）：孔 0.417、轴顶圈 0.898、色带 0.917→1.0。'
      + '柱从孔边起、方头方尾、不描边；柱宽 7.2°/15° ≈ 0.48。'
      + '24 根柱的「柱端半径 = 9.581 × 数值 + 100.1」（相关系数 0.9999），'
      + '说明就是一条从孔边出发的线性轴，没有留白段。</p>'
    + '<p><b>角度怎么排</b>：从<b>正下方 180°</b> 起、<b>顺时针</b>，A 组落在左下、B 左上、C 右上、D 右下 —— '
      + '与截图一致（截图里 C 组在 12 点右侧、D 在 3 点下方）。行序就是圆周顺序，改行序就改排布。</p>'
    + '<p><b>轴顶为什么是 12</b>：最大 10.05，步长按「轴顶取到步长整数倍后圈数 ≤ 7」挑 → 步长 2、轴顶 12，'
      + '七道刻度 0/2/…/12。若用「floor 直接判圈数」会错选步长 1.5（轴顶 10.5、八道刻度）。</p>'
    + '<p><b>底纹是算出来的</b>：底纹 = 组色 × 0.2 + 白 × 0.8。A 组 #3A4892 压 80% 白得 #D8DAE9，'
      + '与截图取到的 (215,218,233) 逐通道吻合；网格线是深灰虚线半透明压在这层底纹上，所以偏色是正常的。</p>'
    + '<p><b>与截图的差异</b>：① 截图底部图例只有 A、B 两项（模板占位），而数据有 A~D 四组 —— '
      + '本卡按真实分组画全部图例；② 截图中心写的是轴标题 value，本卡同样是可编辑的中心标签，'
      + '留空即不写。</p>'
    + '<p><b>读图边界</b>：① 柱长只表示数值大小，<b>面积</b>会按半径平方放大，别用面积比数值；'
      + '② 一格一柱，不是堆叠，同一个组内各柱互不相加；③ 色带只表示归属，不表示数值；'
      + '④ 格子多时（>30）标签会挤，调小「类别名字号」或把「类别名半径」加大。</p>'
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
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, j === 2 && typeof v === 'number')).join('') + '</tr>';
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

  /* ---------------- 逐组取色 ---------------- */
  function pal() { return PCG.PALETTES[S.style.palette] || PCG.PALETTES.original; }
  function colorRows() {
    const box = view.querySelector('#gc-rows');
    if (!box) return;
    if (!S.data) { box.innerHTML = '<div class="tk-hint">载入数据后，这里按分组逐个给取色器。</div>'; return; }
    const p = pal();
    let h = '<div class="tk-hint" style="margin:2px 0">分组色（底纹会按同一颜色自动压白）</div>';
    S.data.groups.forEach((g, i) => {
      const val = (S.style.groupColors && S.style.groupColors[i]) || p[i % p.length];
      h += '<div class="tk-field" style="display:flex;align-items:center;justify-content:space-between;'
        + 'gap:8px;margin:3px 0"><label style="margin:0;font-size:12px">' + TK.esc(g.name) + '（'
        + g.items.length + ' 项）：</label>'
        + '<input type="color" data-i="' + i + '" value="' + val + '" '
        + 'style="width:56px;height:24px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff">'
        + '</div>';
    });
    box.innerHTML = h;
    box.querySelectorAll('input[type=color]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.groupColors)) S.style.groupColors = [];
        S.style.groupColors[+el.dataset.i] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = PCG.parse(S.t1);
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
      ui.setPlot(PCG.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const ax = PCG.axisOf(d, S.style);
    const big = d.groups.map((g) => g.items.reduce((a, b) => (b.v > a.v ? b : a), g.items[0]));
    const top1 = big.slice().sort((a, b) => b.v - a.v)[0];
    ui.setChips('<span class="chip ok">分组 <b>' + d.nGroup + '</b></span>'
      + '<span class="chip">格子 <b>' + d.nItem + '</b></span>'
      + '<span class="chip">轴顶 <b>' + PCG.fmtNum(ax.axisMax) + '</b></span>'
      + '<span class="chip">步长 <b>' + PCG.fmtNum(ax.step) + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nGroup + ' 个分组 × 共 ' + d.nItem + ' 格，每格 ' + (360 / d.nItem).toFixed(1)
      + '°，从 ' + (+S.style.startDeg || 0) + '° 起' + (S.style.clockwise === false ? '逆' : '顺')
      + '时针。径向轴 0~' + PCG.fmtNum(ax.axisMax) + '（步长 ' + PCG.fmtNum(ax.step)
      + '，' + ax.ticks.length + ' 道）。最高的格是 ' + top1.name + '（' + top1.v + '，占轴顶 '
      + (top1.v / ax.axisMax * 100).toFixed(1) + '%）。用时 ' + ms + ' ms。'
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
      const d = await (await fetch('/static/tools/polargroupbar/demo_data.json')).json();
      setT1(d.rows, '示例数据（4 组 × 6 项）');
      view.querySelector('#ds-msg').innerHTML = '本次没有 Excel，示例数值逐格照平台面板抄录（第 2~25 行）；'
        + '最大 10.05 → 轴顶 12、步长 2，与截图的 0/2/…/12 一致。';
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
    Tools.download(PCG.toCsv(S.data), 'polar_group_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gc-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 170);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    if (S.data) {
      S.style.groupColors = S.data.groups.map(rnd);
      colorRows();
      paint();
      Tools.toast('已随机换色');
    }
  });
  view.querySelector('#gc-clear').addEventListener('click', () => {
    S.style.groupColors = [];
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
      localStorage.setItem('kunai.polar_group_bar.style', JSON.stringify(S.style));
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

  ui.onExport(() => 'polar_group_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.polar_group_bar.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    colorRows();
  })();
};
