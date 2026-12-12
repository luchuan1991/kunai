/* 带平滑线散点图页面（科研作图 → 基础分析）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图卡片分七组：图形颜色 / 图表设置 / 标题设置 / 坐标轴设置 /
 * 标签设置 / 图例设置 / 图形大小。
 */
Pages.tool_smoothscatter = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, SSC.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '带平滑线散点图',
    sub: '每组散点用平滑曲线穿过：线是插值不是拟合，必过每个点',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ss-name">文件名</label>'
    + '<input id="ss-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ss-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ss-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="ssd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">三列：Group / X / Y。同一 Group 的行按 X 升序连成一条平滑线，'
    + '每个点上方标「X{值}Y{值}」。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ss-dims" style="margin:0"></span></div>'
    + '<div id="ss-grid"></div>'
    + '<div class="tk-hint" id="ss-msg">三分组各 4 个点；Group 相同的行属同一条线。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ss-run">上传</button>'
    + '<button class="btn sm" id="ss-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置（七组） ---------------- */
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
        tip: '按组着色，组数超过 8 时循环取色。',
        options: Object.keys(SSC.PALETTE_NAMES).map((k) => ({ v: k, t: SSC.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + TK.field({
        key: 'style.pointOpacity', label: '点的透明度', type: 'range', min: 0.3, max: 1, step: 0.05,
      }, S.style.pointOpacity))
    + sec('图表设置',
      TK.field({
        key: 'style.lw', label: '曲线粗细', type: 'range', min: 0.4, max: 4, step: 0.1,
      }, S.style.lw)
      + TK.field({
        key: 'style.pointR', label: '点的大小', type: 'range', min: 2, max: 14, step: 0.5,
      }, S.style.pointR)
      + TK.field({ key: 'style.grid', label: '显示网格', type: 'switch' }, S.style.grid))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="ss-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('坐标轴设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: '如 X' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: '如 Y' }, S.style.ylab)
      + TK.field({
        key: 'style.axisTicks', label: '刻度数量', type: 'range', min: 3, max: 8, step: 1,
        tip: 'X / Y 轴各取多少个目标刻度，实际按整步取整。',
      }, S.style.axisTicks)
      + TK.field({ key: 'style.labelSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.labelSize))
    + sec('标签设置',
      TK.field({
        key: 'style.showPtLabel', label: '显示点标签', type: 'switch',
        tip: '在每个点上方标「X{值}Y{值}」。',
      }, S.style.showPtLabel)
      + TK.field({ key: 'style.ptLabelSize', label: '标签字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.ptLabelSize))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({
        key: 'style.legendPos', label: '图例位置', type: 'select',
        options: [{ v: 'right', t: '图右侧' }, { v: 'inside', t: '图内左上' }],
      }, S.style.legendPos)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 340 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ss-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ss-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：每组散点，用一条平滑曲线沿着 X 从小到大穿过去。'
      + '曲线在点之间是「顺滑过渡」，不是折线直连，所以看起来像手绘的趋势线。</p>'
    + '<p><b>关键区分</b>：这是<b>插值</b>——曲线一定穿过每个数据点（Catmull-Rom 样条）。'
      + '如果要的是「拟合趋势」（曲线不必过点、用回归算出来的），请用「多组散点拟合曲线」'
      + '或「分组拟合曲线散点图」两张卡，那两张是对数据做回归，这张只是把点连顺。</p>'
    + '<p><b>数据格式</b>：三列 Group / X / Y。同一 Group 的行属同一条线，'
      + '程序自动按 X 升序连；X 或 Y 缺失的行整行跳过。</p>'
    + '<p><b>读图注意</b>：样条在数据点稀疏处会「过冲」，曲线可能跑到两点连线的上下方，'
      + '看起来像有个峰/谷，但那只是插值造成的，不代表真实有极值。'
      + '点少（每线 3 点以下）时平滑曲线的形状尤其不可靠。</p>'
    + '<p><b>边界</b>：图形只呈现数值轨迹，不替代统计检验；'
      + '曲线形状不能当作趋势显著性的证据。</p>'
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
    const nCol = Math.min(head.length, nColMax || 5);
    const nRow = Math.min(rows.length - 1, 12);
    let h = '<div style="max-height:230px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 12 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#ss-grid');
    const dims = view.querySelector('#ss-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1, 5);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = SSC.parseRows(S.t1);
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
      ui.setPlot(SSC.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">点 <b>' + d.n + '</b></span>'
      + '<span class="chip">分组 <b>' + d.groups.length + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : '')
      + d.groups.map((g) => '<span class="chip">' + TK.esc(g) + ' · ' + d.series[g].length + ' 点</span>').join(''));
    ui.setStatus(d.groups.length + ' 组共 ' + d.n + ' 个点，'
      + (d.skipped ? d.skipped + ' 行因 X/Y 缺失被跳过；' : '')
      + '每组按 X 升序用 Catmull-Rom 样条连成平滑线（插值，必过点）。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#ss-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#ss-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/smoothscatter/demo_data.json')).json();
      setT1(d.rows, '示例数据（A/B/C 三组，每组 4 点）');
      view.querySelector('#ss-msg').innerHTML = '示例数据：A / B / C 三组，每组 4 个点。'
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
  view.querySelector('#ss-pick').addEventListener('click', () => view.querySelector('#ssd-drop').click());
  view.querySelector('#ss-demo').addEventListener('click', loadDemo);
  view.querySelector('#ss-run').addEventListener('click', run);
  view.querySelector('#ss-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(SSC.toCsv(S.data), 'smooth_scatter_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#ss-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#ss-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ss-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ss-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.smoothscatter.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#ss-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#ssd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());

  ui.onExport(() => 'smooth_scatter_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.smoothscatter.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
