/* 甘特图页面
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 图形设置按截图分：文本样式 / 标题设置 / 图形设置（XY 轴标题 + 柱宽 + 标签 + 网格）/ 图形颜色 / 图形大小。
 */
Pages.tool_gantt = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, GAN.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '甘特图',
    sub: '每行一个项目，横条从开始画到结束，条上数字是时长；开始/结束写日期也认',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">三列：项目名 / 开始 / 结束。开始结束可以写数字，'
    + '也可以写 2026-01-05 这样的日期（跨年也认）。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">项目名为空、或起止认不出来的行会跳过并报数。</div>'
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
      TK.field({ key: 'style.catSize', label: '项目名字号', type: 'range', min: 6, max: 20, step: 0.5 }, S.style.catSize)
      + TK.field({ key: 'style.catBold', label: '项目名加粗', type: 'switch' }, S.style.catBold)
      + TK.field({ key: 'style.catColor', label: '项目名颜色', type: 'color' }, S.style.catColor)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 18, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.tickColor', label: '刻度颜色', type: 'color' }, S.style.tickColor)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 6, max: 22, step: 0.5 }, S.style.axisTitleSize)
      + TK.field({ key: 'style.axisTitleBold', label: '轴标题加粗', type: 'switch' }, S.style.axisTitleBold))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 28, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('图形设置',
      TK.field({ key: 'style.xTitle', label: 'X 轴标题名', type: 'text', ph: '留空则不写' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题名', type: 'text', ph: '留空则不写' }, S.style.yTitle)
      + TK.field({ key: 'style.barRatio', label: '柱子宽度', type: 'range', min: 0.1, max: 1, step: 0.02,
        tip: '条高占行距的比例，原图 0.72。' }, S.style.barRatio)
      + TK.field({ key: 'style.barRadius', label: '圆角半径', type: 'range', min: 0, max: 10, step: 0.5 }, S.style.barRadius)
      + TK.field({ key: 'style.labelShow', label: '是否显示标签', type: 'switch' }, S.style.labelShow)
      + TK.field({
        key: 'style.labelMode', label: '标签内容', type: 'select',
        options: [
          { v: 'dur', t: '时长（结束−开始）' },
          { v: 'name', t: '项目名' },
          { v: 'span', t: '起止（开始–结束）' },
        ],
      }, S.style.labelMode)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 20, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.labelBold', label: '标签加粗', type: 'switch' }, S.style.labelBold)
      + TK.field({ key: 'style.labelHalo', label: '标签白描边', type: 'range', min: 0, max: 5, step: 0.2,
        tip: '压在任何底色上都读得清，原图 2.4。' }, S.style.labelHalo)
      + TK.field({ key: 'style.labelOutside', label: '条太窄时写到条外', type: 'switch' }, S.style.labelOutside)
      + TK.field({ key: 'style.gridY', label: 'Y 轴网格线', type: 'switch' }, S.style.gridY)
      + TK.field({ key: 'style.gridX', label: 'X 轴网格线', type: 'switch' }, S.style.gridX)
      + TK.field({ key: 'style.xStep', label: 'X 刻度步长', type: 'number', num: true, step: 1, min: 0,
        tip: '留空 = 自动（约 8~10 格，原图 0/10/…/80）。' }, S.style.xStep))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(GAN.PALETTE_NAMES).map((k) => ({ v: k, t: GAN.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div class="tk-hint" style="margin:2px 0 6px">逐行取色：第一个色是表格第一行。</div>'
      + '<div id="gc-series" style="margin:6px 0 2px;max-height:260px;overflow:auto"></div>'
      + '<div class="tk-row" style="margin-top:4px"><button class="btn sm" id="gc-random">随机变色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 340 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 300 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：横道图。每行一个项目，横条的左端是开始、右端是结束，条的<b>长度就是工期</b>；'
      + '条上写的数字是「结束−开始」的时长，和条长一一对应。</p>'
    + '<p><b>为什么不用普通柱状图</b>：柱状图只能表达"多少"，甘特图表达"什么时候、持续多久"。'
      + '同一张图里既看得出谁先开工，也看得出谁拖得最长，还能看出哪些任务在时间上重叠。</p>'
    + '<p><b>开始/结束写日期也认</b>：`2026-01-05`、`2026/1/5`、`20260105` 都会转成天数轴，'
      + '刻度自动换成「月-日」；跨年时会把年份带上。写数字就按数字画。</p>'
    + '<p><b>条上的字</b>：默认写时长，可切成项目名或「开始–结束」。字是深色 + 白色描边，'
      + '压在任何条色上都读得清；条短到放不下时会自动挪到条右侧。</p>'
    + '<p><b>读图边界</b>：① 同一行只有一个条，代表的是"计划/实际"中的一条，不能同时表达两种；'
      + '② 条的长度是差值，不是比率，跨类别比"长短"要小心起点不同；'
      + '③ 时间轴只到数据里的最晚结束，轴外的事它不知道。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => String.fromCharCode(65 + i);
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:110px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 5);
    const nRow = Math.min(rows.length - 1, 12);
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
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 5 列 / 13 行。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#ds-grid');
    const dims = view.querySelector('#ds-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 逐行取色 ---------------- */
  function colorOf(i) {
    const pal = GAN.PALETTES[S.style.palette] || GAN.PALETTES.original;
    return (Array.isArray(S.style.colors) && S.style.colors[i]) || pal.colors[i % pal.colors.length];
  }
  function renderColorRows() {
    const box = view.querySelector('#gc-series');
    if (!box) return;
    if (!S.data || !S.data.items.length) { box.innerHTML = '<div class="tk-hint">载入数据后，这里按行逐个给取色器。</div>'; return; }
    box.innerHTML = S.data.items.map((g, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:2px 0">'
      + '<label style="margin:0;font-size:12px">' + TK.esc(g.name) + '：</label>'
      + '<input type="color" data-i="' + i + '" value="' + colorOf(i) + '" '
      + 'style="width:52px;height:22px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff">'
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
      S.data = GAN.parse(S.t1);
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
      ui.setPlot(GAN.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const longest = d.items.slice().sort((a, b) => (b.end - b.start) - (a.end - a.start))[0];
    ui.setChips('<span class="chip ok">项目 <b>' + d.items.length + '</b></span>'
      + '<span class="chip">时间轴 <b>' + d.tMin + '–' + d.tMax + '</b></span>'
      + '<span class="chip">' + (d.axisType === 'date' ? '日期轴' : '数值轴') + '</span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.items.length + ' 个项目，时间轴 ' + d.tMin + '~' + d.tMax
      + '（步长 ' + d.stepUsed + '，' + (d.axisType === 'date' ? '按天' : '按数值') + '）；'
      + '最长的是「' + longest.name + '」，工期 ' + (longest.end - longest.start) + '。'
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
      const d = await (await fetch('/static/tools/gantt/demo_data.json')).json();
      setT1(d.rows, '示例数据（16 个项目）');
      view.querySelector('#ds-msg').innerHTML = '示例即平台面板那份：A~P 共 16 行，start/end 是数字；'
        + '条上的数字＝end−start。写日期也一样能画。';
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
    Tools.download(GAN.toCsv(S.data), 'gantt_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gc-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 160);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    S.style.colors = (S.data ? S.data.items : []).map(rnd);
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
      localStorage.setItem('kunai.gantt.style', JSON.stringify(S.style));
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

  ui.onExport(() => 'gantt_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.gantt.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
