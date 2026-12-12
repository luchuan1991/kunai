/* 3D 金字塔图（锥形漏斗）页面
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 图形设置按截图分三组（图表设置 / 标题设置 / 标签设置），另补图形颜色与图形大小。
 */
Pages.tool_pyramid3d = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, PYR.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '3D 金字塔图',
    sub: '一个正圆锥，按数值分带：值最大的铺在最底下，锥尖是最小那一档',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">两列：名称 / 数值。第一行可当表头；'
    + '一行一个台阶，顺序会被自动改成「大值在底」。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">名称空着或数值不是数字的行会跳过并报数。</div>'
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
    sec('图表设置',
      TK.field({ key: 'style.autoSort', label: '大值排在底下', type: 'switch',
        tip: '关掉就按表格原顺序铺；原顺序不是从大到小时，锥体会出现「下窄上宽」的折角。' }, S.style.autoSort)
      + TK.field({
        key: 'style.heightMode', label: '每带高度按', type: 'select',
        options: [
          { v: 'value', t: '数值占比（推荐）' },
          { v: 'sqrt', t: '数值开方（小档不至于被压没）' },
          { v: 'equal', t: '等分（只管宽窄不管高低）' },
        ],
      }, S.style.heightMode)
      + TK.field({ key: 'style.aspect', label: '锥高 / 底面半径', type: 'range', min: 0.6, max: 3, step: 0.05,
        tip: '原图 1.65。调大就更瘦高，调小就更扁。' }, S.style.aspect)
      + TK.field({ key: 'style.flat', label: '底面椭圆扁度', type: 'range', min: 0.02, max: 0.5, step: 0.005,
        tip: '原图 0.238：椭圆短半轴 / 长半轴。0 = 纯平面三角形，0.3 以上俯视角更明显。' }, S.style.flat)
      + TK.field({ key: 'style.shade', label: '两侧暗化', type: 'range', min: 0, max: 0.4, step: 0.005,
        tip: '原图每通道减 40（≈0.157）：中间亮、两条侧边暗，看出圆柱感。0 = 纯色平涂。' }, S.style.shade)
      + TK.field({ key: 'style.gap', label: '带间白缝（px）', type: 'range', min: 0, max: 6, step: 0.5 }, S.style.gap)
      + TK.field({ key: 'style.strokeWidth', label: '描边宽', type: 'range', min: 0, max: 3, step: 0.25,
        tip: '0 = 不描边（原图）。' }, S.style.strokeWidth))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 28, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('标签设置',
      TK.field({ key: 'style.labelShow', label: '显示台阶标签', type: 'switch' }, S.style.labelShow)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 20, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.labelBold', label: '标签加粗', type: 'switch' }, S.style.labelBold)
      + TK.field({ key: 'style.labelColor', label: '标签颜色', type: 'color' }, S.style.labelColor)
      + TK.field({ key: 'style.labelOffset', label: '离锥体距离', type: 'range', min: 0, max: 40, step: 1 }, S.style.labelOffset)
      + TK.field({ key: 'style.labelGap', label: '标签最小间距', type: 'range', min: 0, max: 24, step: 1,
        tip: '窄带挤在一起时自动往下让位，避免上下两行叠字。' }, S.style.labelGap)
      + TK.field({ key: 'style.labelLeader', label: '引导线', type: 'switch' }, S.style.labelLeader)
      + TK.field({
        key: 'style.labelFmt', label: '数值格式', type: 'select',
        options: [
          { v: 'space', t: '空格分千位（5 654）' },
          { v: 'comma', t: '逗号分千位（5,654）' },
          { v: 'plain', t: '不分割（5654）' },
          { v: 'pct', t: '百分比（41.8%）' },
        ],
      }, S.style.labelFmt))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(PYR.PALETTE_NAMES).map((k) => ({ v: k, t: PYR.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div class="tk-hint" style="margin:2px 0 6px">顺序按「从下往上」给：第一个色是底面那一带。</div>'
      + '<div id="gc-series" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin-top:4px"><button class="btn sm" id="gc-random">随机变色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 320 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 300 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：一个正圆锥被横切成若干带，<b>一带一个台阶</b>。'
      + '最下面一带最宽也最高，越往上越窄，锥尖是最后一行。常用于漏斗/流程类数据：'
      + '访问 → 下载 → 询价 → 下单 → 成交，每往下一档人就少一批。</p>'
    + '<p><b>宽度和高度分别怎么来的</b>：半径由锥面线性决定（锥尖 0、底面最大），'
      + '每带的竖向高度按<b>数值占比</b>分；因此带越往上越窄，同时高度也按比例变薄。'
      + '「每带高度」切到<b>开方</b>能把小档撑开一点，切到<b>等分</b>就只靠宽窄表达差异。</p>'
    + '<p><b>3D 是怎么做出来的</b>：底面是个椭圆（只露前半弧），每条带的上、下边界都画成椭圆弧，'
      + '横向再叠一层「中间亮、两边暗」的渐变（原图是每通道减 40），就有圆柱感了。'
      + '这两件事都由「底面椭圆扁度」「两侧暗化」两个参数控制，调到 0 就退化成平面三角形。</p>'
    + '<p><b>标签为什么不是一条竖线</b>：每带的标签写在这一带的<b>上边界</b>右侧，'
      + '所以越往上越靠里，形成阶梯状；相邻太近时自动往下让位，不会叠字。</p>'
    + '<p><b>读图边界</b>：① 锥面半径随高度线性收缩，<b>不要拿扇形面积比数值</b>，'
      + '要看高度或标签上的数字；② 顺序被自动改成大值在底，原始表格顺序不影响图形，'
      + '所以别用「谁在上面」表达时间先后；③ 台阶之间是同一总体的切片，'
      + '不是互斥分组，也不是显著性比较。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => String.fromCharCode(65 + i);
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:150px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 4);
    const nRow = Math.min(rows.length - 1, 10);
    let h = '<div style="max-height:200px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 0; i <= nRow; i++) {
      if (!rows[i]) break;
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v) => cellTd(v, typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 4 列 / 11 行。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#ds-grid');
    const dims = view.querySelector('#ds-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 逐带取色（按从下往上的顺序） ---------------- */
  function orderItems() {
    if (!S.data) return [];
    const items = S.data.items.slice();
    if (S.style.autoSort !== false) items.sort((a, b) => b.value - a.value);
    return items;
  }
  function colorOf(i) {
    const pal = PYR.PALETTES[S.style.palette] || PYR.PALETTES.original;
    return (Array.isArray(S.style.colors) && S.style.colors[i]) || pal.colors[i % pal.colors.length];
  }
  function renderColorRows() {
    const box = view.querySelector('#gc-series');
    if (!box) return;
    const items = orderItems();
    if (!items.length) { box.innerHTML = '<div class="tk-hint">载入数据后，这里按台阶逐个给取色器。</div>'; return; }
    box.innerHTML = items.map((it, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:3px 0">'
      + '<label style="margin:0;font-size:12px">' + (i + 1) + '. ' + TK.esc(it.name) + '：</label>'
      + '<input type="color" data-i="' + i + '" value="' + colorOf(i) + '" '
      + 'style="width:56px;height:24px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff">'
      + '</div>').join('');
    box.querySelectorAll('input[type=color]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[+el.dataset.i] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = PYR.parse(S.t1);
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
      ui.setPlot(PYR.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const items = orderItems();
    const top = items[items.length - 1];
    const base = items[0];
    ui.setChips('<span class="chip ok">台阶 <b>' + d.items.length + '</b></span>'
      + '<span class="chip">合计 <b>' + PYR.fmtVal(d.total, 'space') + '</b></span>'
      + '<span class="chip">最大 <b>' + PYR.fmtVal(d.max, 'space') + '</b></span>'
      + '<span class="chip">锥尖 <b>' + TK.esc(top.name) + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.items.length + ' 个台阶，合计 ' + PYR.fmtVal(d.total, 'space') + '；'
      + '底面是「' + base.name + '」（' + PYR.fmtVal(base.value, 'space') + '，'
      + (base.share * 100).toFixed(1) + '%），锥尖是「' + top.name + '」（'
      + PYR.fmtVal(top.value, 'space') + '，' + (top.share * 100).toFixed(1) + '%）。'
      + '每带高度按' + (S.style.heightMode === 'equal' ? '等分' : (S.style.heightMode === 'sqrt' ? '数值开方' : '数值占比'))
      + '，底面椭圆扁度 ' + S.style.flat + '、两侧暗化 ' + S.style.shade + '。'
      + (d.skipped ? ' 跳过 ' + d.skipped + ' 行。' : '') + ' 用时 ' + ms + ' ms。');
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
      const d = await (await fetch('/static/tools/pyramid3d/demo_data.json')).json();
      setT1(d.rows, '示例数据（5 个台阶）');
      view.querySelector('#ds-msg').innerHTML = '示例即平台那张漏斗：访问 5 654 → 下载 4 064 → 询价 1 987 '
        + '→ 下单 976 → 成交 846。值最大的铺在最底下。';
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
    Tools.download(PYR.toCsv(S.data), 'pyramid_3d_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gc-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 160);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    S.style.colors = orderItems().map(rnd);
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
      localStorage.setItem('kunai.pyramid_3d.style', JSON.stringify(S.style));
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

  ui.onExport(() => 'pyramid_3d_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.pyramid_3d.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
