/* 子母环饼图页面（科研作图 → 基础分析 / 饼环）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，
 * 上传数据里再分「数据一 / 数据二」两张表（截图里就是这两个子页签）。
 * 图形设置按截图分三组：图形颜色 / 图表设置 / 标题设置。
 */
Pages.tool_pieofpie = function (view, it) {
  const S = {
    t1: null, t2: null, data: null, tab: 1,
    l1: '', l2: '',
    style: Object.assign({}, POF.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '子母环饼图',
    sub: '左边饼图，首行那一组被拽到右边用环状图放大；两块共用一条连接带',
  });

  /* ---------------- 页签 1：上传数据（两张表） ---------------- */
  const block = (i) => ''
    + '<div class="pf-blk" data-blk="' + i + '"' + (i === 1 ? '' : ' hidden') + '>'
    + '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="pf-name' + i + '" class="tk-input" readonly placeholder="请输入内容"'
    + ' style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0">'
    + '<button class="btn sm primary" id="pf-pick' + i + '" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="pf-demo' + i + '" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="pf-drop' + i + '" style="padding:10px 8px">'
    + (i === 1
      ? '把饼图表拖进来（xlsx / csv / txt）<br><span style="font-size:11px;color:#8b94a5">'
        + '两列：组名 / 数值。<b>首行是要再分组的那一组</b>，会被拽到右边放大。</span>'
      : '把亚组表拖进来（xlsx / csv / txt）<br><span style="font-size:11px;color:#8b94a5">'
        + '两列：亚组名 / 数值。就是数据一里首行那一组的内部构成。</span>')
    + '</div>'
    + '<div class="tk-hint" id="pf-dims' + i + '" style="margin:6px 0 4px">未载入</div>'
    + '<div id="pf-grid' + i + '"></div>'
    + '<div class="tk-hint" id="pf-msg' + i + '">' + (i === 1
      ? '数值须 &gt; 0；非数值行跳过并报数。'
      : '数值须 &gt; 0；按各自合计归一成占比（0.15 与 15 两种写法都行）。') + '</div>'
    + '</div>';

  ui.pane('上传数据',
    '<div class="tk-row" style="gap:6px;margin:0 0 8px">'
    + '<button class="btn sm" data-t="1" id="pf-tab1">数据一</button>'
    + '<button class="btn sm" data-t="2" id="pf-tab2">数据二</button>'
    + '<span class="tk-hint" style="margin:0 0 0 auto">数据二 ⊂ 数据一首行</span></div>'
    + block(1) + block(2)
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="pf-run">上传</button>'
    + '<button class="btn sm" id="pf-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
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
        options: Object.keys(POF.PALETTE_NAMES).map((k) => ({ v: k, t: POF.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="pf-colors" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 10px"><button class="btn sm" id="pf-random">随机变色</button></div>'
      + TK.field({ key: 'style.bandColor', label: '连接带颜色', type: 'color' }, S.style.bandColor)
      + TK.field({ key: 'style.bandAlpha', label: '连接带不透明度', type: 'range', min: 0.2, max: 1, step: 0.05 }, S.style.bandAlpha))
    + sec('图表设置',
      TK.field({
        key: 'style.labelMode', label: '标签', type: 'select',
        options: [{ v: 'all', t: '全部' }, { v: 'pie', t: '仅饼图' }, { v: 'ring', t: '仅环状图' }, { v: 'none', t: '不显示' }],
      }, S.style.labelMode)
      + TK.field({ key: 'style.pieFont', label: '饼图标签字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.pieFont)
      + TK.field({ key: 'style.ringFont', label: '环图标签字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.ringFont)
      + TK.field({ key: 'style.pieLabelR', label: '饼标签半径', type: 'range', min: 0.3, max: 0.85, step: 0.01,
        tip: '饼图标签落在哪个半径上（相对饼半径）。' }, S.style.pieLabelR)
      + TK.field({ key: 'style.rotate', label: '饼图旋转角', type: 'range', min: -180, max: 180, step: 1,
        tip: '0 = 首行扇区正对右边环状图；想让扇区错开就调这里。' }, S.style.rotate)
      + TK.field({ key: 'style.span', label: '环状图张开角', type: 'range', min: 60, max: 170, step: 1,
        tip: '单侧张角，整段 = 2 × 该值。实测原图约 106°。' }, S.style.span)
      + TK.field({ key: 'style.ringDist', label: '环心距', type: 'range', min: 1.4, max: 2.6, step: 0.02,
        tip: '环心离饼心的距离 / 饼半径。越大连接带越长。' }, S.style.ringDist)
      + TK.field({ key: 'style.ringInner', label: '环内径', type: 'range', min: 0.2, max: 0.75, step: 0.01 }, S.style.ringInner)
      + TK.field({ key: 'style.ringOuter', label: '环外径', type: 'range', min: 0.55, max: 1.1, step: 0.01 }, S.style.ringOuter)
      + TK.field({ key: 'style.whiteEdge', label: '白色分隔线宽', type: 'range', min: 0, max: 3, step: 0.25 }, S.style.whiteEdge))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '图标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 260 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="pf-preset">参数复原</button>'
    + '<button class="btn sm primary" id="pf-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>为什么要有这张图</b>：饼图里最大那一组往往还想知道「它自己是怎么构成的」，'
      + '直接塞进饼图会把小扇区切成看不清的碎片。子母环饼图把它拽出来，右边单独用一段环状图放大，'
      + '两块之间用连接带指过去，一屏同时读到<b>大组占比</b>和<b>组内构成</b>。</p>'
    + '<p><b>两张表怎么给</b>：数据一＝饼图（组名 / 数值），<b>首行必须是需要再分组的那一组</b>，'
      + '可视化时它自动落到右边并与环状图连线；数据二＝该组的内部构成（亚组名 / 数值）。</p>'
    + '<p><b>占比怎么算</b>：饼图各块 = 数值 / 数据一合计；环上各段 = 数值 / 数据二合计。'
      + '<b>两张表各自归一</b>，所以数据二既可以写构成比例（0.15、0.25…合计 1），也可以写原始计数'
      + '（15、25…合计 100）。</p>'
    + '<p><b>与平台截图的一处差异</b>：原卡片环上五段全写 0%，是把 0.15 直接按整数百分比格式化'
      + '（0.15 → 0%）。本卡片按「该段 / 数据二合计」算，其余口径不变：15%、25%、30%、10%、20%。</p>'
    + '<p><b>量纲核对</b>：若数据二合计与首行数值不等（如 1 与 40），说明两套数不同量纲，'
      + '卡片照画但在状态栏标出来，导出表里也留着原始值与占比两列，便于正文核对。</p>'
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
    const nCol = Math.min((rows[0] || []).length, 6);
    const nRow = Math.min(rows.length - 1, 8);
    let h = '<div style="max-height:170px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 8 行。</div>';
  }

  function renderGrids() {
    [1, 2].forEach((i) => {
      const rows = i === 1 ? S.t1 : S.t2;
      const el = view.querySelector('#pf-grid' + i);
      const dims = view.querySelector('#pf-dims' + i);
      if (el) el.innerHTML = gridOf(rows);
      if (dims) dims.textContent = rows ? (rows.length - 1) + ' 行 × ' + Math.max(0, (rows[0] || []).length) + ' 列' : '未载入';
    });
  }

  function switchTab(i) {
    S.tab = i;
    view.querySelector('#pf-tab1').classList.toggle('primary', i === 1);
    view.querySelector('#pf-tab2').classList.toggle('primary', i === 2);
    view.querySelectorAll('.pf-blk').forEach((b) => { b.hidden = +b.dataset.blk !== i; });
  }

  /* ---------------- 逐块取色器 ---------------- */
  function renderColorRows() {
    const box = view.querySelector('#pf-colors');
    if (!box) return;
    const d = S.data;
    if (!d) { box.innerHTML = '<div class="tk-hint">载入数据后，这里按主扇区与亚组逐个给取色器。</div>'; return; }
    const pal = POF.PALETTES[S.style.palette] || POF.PALETTES.original;
    const row = (label, val, attr, idx) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:3px 0">'
      + '<label style="margin:0;font-size:11px">' + TK.esc(label) + '</label>'
      + '<input type="color" data-' + attr + '="' + idx + '" value="' + val + '" '
      + 'style="width:56px;height:24px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff"></div>';
    let h = '<div class="tk-hint" style="margin:4px 0">饼图扇区</div>';
    d.pie.forEach((it, i) => {
      h += row(it.name, (S.style.colors[i]) || pal.colors[i % pal.colors.length], 'ci', i);
    });
    h += '<div class="tk-hint" style="margin:8px 0 4px">环状图亚组</div>';
    d.subs.forEach((it, i) => {
      h += row(it.name, (S.style.subColors[i]) || pal.subs[i % pal.subs.length], 'sj', i);
    });
    box.innerHTML = h;
    box.querySelectorAll('input[data-ci]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[+el.dataset.ci] = el.value;
        paint();
      });
    });
    box.querySelectorAll('input[data-sj]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.subColors)) S.style.subColors = [];
        S.style.subColors[+el.dataset.sj] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1 || !S.t2) {
      Tools.toast(!S.t1 ? '先载入数据一（饼图）' : '再载入数据二（首行的亚组）', true);
      return;
    }
    try {
      S.data = POF.parse(S.t1, S.t2);
      paint();
      renderColorRows();
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.data) return;
    const t0 = Date.now();
    try {
      ui.setPlot(POF.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    ui.setChips('<span class="chip ok">主扇区 <b>' + d.nPie + '</b></span>'
      + '<span class="chip">亚组 <b>' + d.nSub + '</b></span>'
      + '<span class="chip">饼图合计 <b>' + d.pieTotal + '</b></span>'
      + '<span class="chip">' + (d.consistent ? '亚组合计 <b>' + d.subTotal + '</b>'
        : '亚组合计 <b>' + d.subTotal + '</b>（≠ ' + d.main.value + '）') + '</span>'
      + (d.skippedPie ? '<span class="chip">数据一跳过 <b>' + d.skippedPie + '</b> 行</span>' : '')
      + (d.skippedBar ? '<span class="chip">数据二跳过 <b>' + d.skippedBar + '</b> 行</span>' : ''));
    ui.setStatus(d.nPie + ' 块饼 + ' + d.nSub + ' 段环：' + d.main.name + ' 占 ' + d.main.pct.toFixed(1)
      + '%（' + d.main.value + '/' + d.pieTotal + '），它的内部构成按数据二合计 ' + d.subTotal
      + ' 归一；' + (d.consistent ? '两表量纲一致。' : '两表量纲不同（比值 ' + d.ratio.toFixed(2) + '），各自归一。')
      + ' 用时 ' + ms + ' ms。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(i, rows, label) {
    if (i === 1) { S.t1 = rows; S.l1 = label; } else { S.t2 = rows; S.l2 = label; }
    const nameEl = view.querySelector('#pf-name' + i);
    if (nameEl) nameEl.value = label;
    const msg = view.querySelector('#pf-msg' + i);
    if (msg) {
      msg.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
        + Math.max(0, (rows[0] || []).length) + ' 列。';
    }
    renderGrids();
    if (S.t1 && S.t2) run();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/pieofpie/demo_data.json')).json();
      S.t1 = d.pie; S.t2 = d.bar; S.l1 = '示例数据一（4 组）'; S.l2 = '示例数据二（5 亚组）';
      renderGrids();
      const m1 = view.querySelector('#pf-msg1');
      const m2 = view.querySelector('#pf-msg2');
      if (m1) m1.innerHTML = '示例与卡片同源：A=40、B=15、C=20、D=25（合计 100）。首行 A 被拽到右边。';
      if (m2) m2.innerHTML = 'A 的内部构成 0.15 / 0.25 / 0.30 / 0.10 / 0.20（合计 1.00 = 100%）。';
      const n1 = view.querySelector('#pf-name1');
      const n2 = view.querySelector('#pf-name2');
      if (n1) n1.value = S.l1;
      if (n2) n2.value = S.l2;
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file, i) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      setTable(i, rows, file.name);
      switchTab(i);
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#pf-tab1').addEventListener('click', () => switchTab(1));
  view.querySelector('#pf-tab2').addEventListener('click', () => switchTab(2));
  view.querySelector('#pf-pick1').addEventListener('click', () => view.querySelector('#pf-drop1').click());
  view.querySelector('#pf-pick2').addEventListener('click', () => view.querySelector('#pf-drop2').click());
  view.querySelector('#pf-demo1').addEventListener('click', loadDemo);
  view.querySelector('#pf-demo2').addEventListener('click', loadDemo);
  view.querySelector('#pf-run').addEventListener('click', run);
  view.querySelector('#pf-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(POF.toCsv(S.data), 'pie_of_pie_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#pf-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 170);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    S.style.colors = (S.data ? S.data.pie : []).map(rnd);
    S.style.subColors = (S.data ? S.data.subs : []).map(rnd);
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已随机换色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#pf-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#pf-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.pie_of_pie.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#pf-drop1'), '.xlsx,.xls,.csv,.tsv,.txt', (f) => ingest(f, 1));
  Tools.dropzone(view.querySelector('#pf-drop2'), '.xlsx,.xls,.csv,.tsv,.txt', (f) => ingest(f, 2));

  ui.bind(S, () => {
    paint();
    if (S.data) renderColorRows();
  });

  ui.onExport(() => 'pie_of_pie_' + Tools.stamp());

  (async function init() {
    switchTab(1);
    renderGrids();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.pie_of_pie.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
