/* 双面面积图页面（数据作图 → 基础分析 / 面积图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图分四组：文本样式 / 标题设置 / 图形设置 / 图形颜色（+ 图形大小）。
 */
Pages.tool_dualarea = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, DLA.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '双面面积图',
    sub: '一张面板从中轴一分为二，左右两组阶梯面积各读一侧纵轴',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">三列：分组 / X / Y。'
    + '分组按 x 中位数落在中轴哪侧自动分到左半或右半。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">非数值行会跳过并在下方报数。</div>'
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
    sec('文本样式',
      TK.field({ key: 'style.tickSize', label: 'XY 轴标签大小', type: 'range', min: 6, max: 18, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.tickColor', label: '刻度颜色', type: 'color' }, S.style.tickColor)
      + TK.field({ key: 'style.axisSize', label: 'XY 轴标题大小', type: 'range', min: 6, max: 20, step: 0.5 }, S.style.axisSize))
    + sec('标题设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题名', type: 'text', ph: '默认 X' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题名', type: 'text', ph: '留空则不画' }, S.style.ylab)
      + TK.field({ key: 'style.titleText', label: '图标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 0.5 }, S.style.titleSize))
    + sec('图形设置',
      TK.field({ key: 'style.fillAlpha', label: '填充不透明度', type: 'range', min: 0.05, max: 1, step: 0.01,
        tip: '截图反推值 0.20：折线用基色实色，色块是同色两成淡底。' }, S.style.fillAlpha)
      + TK.field({ key: 'style.strokeWidth', label: '阶梯线宽', type: 'range', min: 0, max: 4, step: 0.1,
        tip: '0 = 只填色不描边。' }, S.style.strokeWidth)
      + TK.field({ key: 'style.divider', label: '中轴分割线', type: 'switch' }, S.style.divider)
      + TK.field({ key: 'style.dividerMark', label: '中轴顶部「‹」角标', type: 'switch' }, S.style.dividerMark)
      + TK.field({ key: 'style.center', label: '中轴位置', type: 'number', num: true, step: 0.001,
        tip: '留空 = 取横轴量程中点（本图 0.1525）。' }, S.style.center)
      + TK.field({ key: 'style.ySplit', label: '两侧各自取刻度', type: 'switch',
        tip: '关（默认）左右共用一根刻度，读数可以直接比；开了左青右粉各按自己的峰值放大。' }, S.style.ySplit)
      + TK.field({ key: 'style.grid', label: '横向网格', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.dropEdgeX', label: '贴边刻度不标注', type: 'switch',
        tip: '横轴最左最右两个刻度让位给纵轴刻度，原图如此。' }, S.style.dropEdgeX)
      + TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.yHeadroom', label: 'Y 轴余量倍数', type: 'range', min: 1, max: 1.6, step: 0.02,
        tip: '1.1 → 峰值 242.5 顶到 0~300，与原图一致。' }, S.style.yHeadroom))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(DLA.PALETTE_NAMES).map((k) => ({ v: k, t: DLA.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="gc-series" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin-top:4px"><button class="btn sm" id="gc-random">随机变色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 380 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 280 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：一块面板被中轴分成左右两个半区，左右各一根纵轴。'
      + '每个分组是一块<b>阶梯面积</b>（先水平后垂直的 hv 阶梯），从基线 0 填到曲线，'
      + '线是实色、块是同一色的淡底。</p>'
    + '<p><b>哪一组去哪一半</b>：按每组 X 的中位数落在中轴哪侧自动分配，不看你写的先后。'
      + '本例 A 组中位 0.1466 &lt; 0.1525 → 左半；B 组中位 0.1565 → 右半。'
      + '要改中轴位置，在「图形设置 → 中轴位置」填一个 X 值；留空则取横轴量程中点。</p>'
    + '<p><b>颜色是量出来的</b>：图例圆点是实色、面积大最可信 —— A #03A7A8、B #FC5857；'
      + '两块填充实测 A (206,237,239)、B (253,222,220)，正好是这两个基色以 0.20 压在白底上'
      + '（逐通道误差 ≤1.4/255）。</p>'
    + '<p><b>刻度是算出来的，不是设的</b>：横轴 0.1425~0.1625 由数据 0.1435~0.1608 外扩 4% 再对 0.0025 取整；'
      + '纵轴 0~300 由峰值 242.52 × 1.1 = 266.8 按步长 50 上取整。贴边那两个横刻度不标注，原图如此。</p>'
    + '<p><b>读图边界</b>：① 左右两块面积<b>不在同一段 X 上</b>，是两簇数据拼在一张图里，'
      + '别当成一条连续曲线的两端；② 默认两侧共用一根刻度才可直接比高低，'
      + '一旦打开「两侧各自取刻度」，左 242 和右 83 会被拉到同样高，<b>视觉高度不再可比</b>，'
      + '此时必须看轴上的数字；③ 阶梯是在两点之间<b>保持前一个值</b>（hv），不是线性插值，'
      + 'X 采样稀的地方那段平台只是"没有新观测"，不代表真的平稳。</p>'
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
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, j > 0 && typeof v === 'number')).join('') + '</tr>';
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

  /* ---------------- 逐分组取色器 ---------------- */
  function colorOf(i) {
    const pal = DLA.PALETTES[S.style.palette] || DLA.PALETTES.original;
    return (S.style.colors && S.style.colors[i]) || pal.colors[i % pal.colors.length];
  }
  function renderColorRows() {
    const box = view.querySelector('#gc-series');
    if (!box) return;
    if (!S.data || !S.data.series.length) { box.innerHTML = '<div class="tk-hint">载入数据后，这里按分组逐个给取色器。</div>'; return; }
    box.innerHTML = S.data.series.map((s, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:4px 0">'
      + '<label style="margin:0">' + TK.esc(s.name) + '：</label>'
      + '<input type="color" data-si="' + i + '" value="' + colorOf(i) + '" '
      + 'style="width:64px;height:26px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff">'
      + '</div>').join('');
    box.querySelectorAll('input[type=color]').forEach((el) => {
      el.addEventListener('input', () => {
        const i = +el.dataset.si;
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[i] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = DLA.parse(S.t1);
      paint();
      renderColorRows();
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
      ui.setPlot(DLA.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const left = d.series.filter((s) => s.side === 'L').map((s) => s.name);
    const right = d.series.filter((s) => s.side === 'R').map((s) => s.name);
    ui.setChips('<span class="chip ok">分组 <b>' + d.nGroups + '</b></span>'
      + '<span class="chip">点数 <b>' + d.nPts + '</b></span>'
      + '<span class="chip">中轴 <b>' + d.center + '</b></span>'
      + '<span class="chip">纵轴 0~<b>' + d.yMax + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus('左半：' + (left.join('、') || '空') + '；右半：' + (right.join('、') || '空') + '。'
      + '横轴 ' + d.xlo + '~' + d.xhi + '（步长 ' + d.xStep + '），中轴落 ' + d.center + '；'
      + '纵轴 0~' + d.yMax + '（步长 ' + d.yStep + '）' + (S.style.ySplit ? '，两侧各自取刻度' : '，两侧共用') + '。'
      + '用时 ' + ms + ' ms。' + (d.skipped ? ' 跳过 ' + d.skipped + ' 行非数值。' : ''));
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
      const d = await (await fetch('/static/tools/dualarea/demo_data.json')).json();
      setT1(d.rows, '示例数据（A / B 两组，各 20 点）');
      view.querySelector('#ds-msg').innerHTML = '示例数据与平台卡片同源：A 组 0.1435~0.1522、B 组 0.1524~0.1608，'
        + '各 20 个观测。换自己的数据点「选择文件」或直接拖进来。';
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
    Tools.download(DLA.toCsv(S.data), 'dual_area_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gc-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 170);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    S.style.colors = (S.data ? S.data.series : []).map(rnd);
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已随机换色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ds-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ds-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.dual_area.style', JSON.stringify(S.style));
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
    if (S.data) renderColorRows();
  });

  ui.onExport(() => 'dual_area_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.dual_area.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
