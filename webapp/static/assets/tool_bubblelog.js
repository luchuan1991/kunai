/* 渐变气泡图（对数轴）页面（数据作图 → 基础分析 / 圆圈图）
 *
 * 三页签：上传数据 / 图形设置 / 说明。
 * X 轴为对数轴：x ≤ 0 的点无法定位，会被跳过并在状态栏报数。
 */
Pages.tool_bubblelog = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, BLG.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '渐变气泡图（对数轴）',
    sub: '位置看 X/Y、大小看 size、颜色看 color；X 轴取对数',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="bl-name">文件名</label>'
    + '<input id="bl-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="bl-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="bl-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="bld-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">五列：样本ID / x / y / size / color。'
    + 'x 轴取对数，x ≤ 0 的行会被跳过。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="bl-dims" style="margin:0"></span></div>'
    + '<div id="bl-grid"></div>'
    + '<div class="tk-hint" id="bl-msg">一行一个样本；气泡大小看 size、颜色看 color。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="bl-run">上传</button>'
    + '<button class="btn sm" id="bl-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置（六组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({
        key: 'style.minR', label: '最小气泡半径', type: 'range', min: 1, max: 10, step: 0.5,
        tip: 'size 最小的点画多大（px）。',
      }, S.style.minR)
      + TK.field({
        key: 'style.maxR', label: '最大气泡半径', type: 'range', min: 8, max: 40, step: 1,
        tip: 'size 最大的点画多大（px）。面积正比于 size。',
      }, S.style.maxR)
      + TK.field({
        key: 'style.strokeW', label: '气泡描边粗', type: 'range', min: 0.3, max: 3, step: 0.1,
      }, S.style.strokeW)
      + TK.field({
        key: 'style.pointOpacity', label: '气泡透明度', type: 'range', min: 0.2, max: 1, step: 0.05,
      }, S.style.pointOpacity)
      + TK.field({ key: 'style.grid', label: '显示网格', type: 'switch' }, S.style.grid))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="bl-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('X轴设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: '如 x轴' }, S.style.xlab)
      + TK.field({ key: 'style.xlabSize', label: 'X 标题字号', type: 'range', min: 8, max: 18, step: 0.5 }, S.style.xlabSize)
      + '<div class="tk-hint">X 轴固定为对数刻度（10 的整数次幂），无需设置。</div>')
    + sec('Y轴设置',
      TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: '如 y轴' }, S.style.ylab)
      + TK.field({ key: 'style.ylabSize', label: 'Y 标题字号', type: 'range', min: 8, max: 18, step: 0.5 }, S.style.ylabSize)
      + TK.field({
        key: 'style.yTicks', label: 'Y 刻度数量', type: 'range', min: 3, max: 10, step: 1,
      }, S.style.yTicks)
      + TK.field({ key: 'style.labelSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.labelSize))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.lowColor', label: '低值颜色', type: 'color',
        tip: 'color 最小的点用这个颜色（默认红）。' }, S.style.lowColor)
      + TK.field({ key: 'style.highColor', label: '高值颜色', type: 'color',
        tip: 'color 最大的点用这个颜色（默认蓝）。' }, S.style.highColor)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 520 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="bl-preset">参数复原</button>'
    + '<button class="btn sm primary" id="bl-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：一张图同时看四个维度 —— '
      + '点的<b>横坐标</b>与<b>纵坐标</b>是两个连续变量，'
      + '<b>气泡大小</b>是第三个变量，<b>气泡颜色</b>是第四个变量。</p>'
    + '<p><b>为什么 X 轴取对数</b>：X 的取值跨好几个数量级（例如 1 到 10⁹），'
      + '线性轴上小值会全挤在左边一条线上，看不出差异；取对数后各数量级等距铺开。</p>'
    + '<p><b>重要：x ≤ 0 的点会被跳过</b>。对数轴没有 0 和负数，'
      + '这类行无法定位，程序直接剔除并在状态栏报告剔除数量 —— 这是硬约束，不是数据丢了。</p>'
    + '<p><b>大小口径</b>：气泡半径按 √size 映射，因此<b>面积正比于 size</b>，'
      + '这样读者对「大多少」的判断才不失真（直接按半径线性映射会夸大差异）。</p>'
    + '<p><b>颜色口径</b>：color 线性归一到 [最小, 最大]，低端红、高端蓝，右侧色标可对照读数。</p>'
    + '<p><b>边界</b>：气泡互相重叠时读不出被遮住的点，可调低不透明度或减小最大半径；'
      + '四维同图信息密度高，写图注时务必把每个通道各代表什么讲清楚。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, num) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:130px;overflow:hidden;text-overflow:ellipsis;'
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
    const el = view.querySelector('#bl-grid');
    const dims = view.querySelector('#bl-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1, 5);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = BLG.parseRows(S.t1);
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
      ui.setPlot(BLG.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">点 <b>' + d.items.length + '</b></span>'
      + (d.nonPositive ? '<span class="chip">跳过 x≤0 <b>' + d.nonPositive + '</b></span>' : '')
      + '<span class="chip">size <b>' + d.sizeMin.toFixed(2) + '~' + d.sizeMax.toFixed(2) + '</b></span>'
      + '<span class="chip">color <b>' + d.colorMin.toFixed(1) + '~' + d.colorMax.toFixed(1) + '</b></span>');
    ui.setStatus(d.items.length + ' 个气泡落在对数轴上'
      + (d.nonPositive ? '，' + d.nonPositive + ' 行因 x≤0 无法在对数轴定位被跳过' : '')
      + '；大小按 √size（面积正比），颜色按 color 红→蓝。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#bl-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#bl-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/bubblelog/demo_data.json')).json();
      setT1(d.rows, '示例数据（169 个样本，X 跨 6 个数量级）');
      view.querySelector('#bl-msg').innerHTML = '示例数据：169 个流域样本，X 从个位数到 10⁸。'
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
  view.querySelector('#bl-pick').addEventListener('click', () => view.querySelector('#bld-drop').click());
  view.querySelector('#bl-demo').addEventListener('click', loadDemo);
  view.querySelector('#bl-run').addEventListener('click', run);
  view.querySelector('#bl-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(BLG.toCsv(S.data), 'bubble_log_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#bl-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#bl-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#bl-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#bl-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.bubblelog.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#bl-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#bld-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());

  ui.onExport(() => 'bubble_log_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.bubblelog.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
