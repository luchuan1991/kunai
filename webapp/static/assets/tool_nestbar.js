/* 嵌套误差柱状图页面（四页签） */
Pages.tool_nestbar = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, NEB.DEFAULT_STYLE) };
  const ui = TK.shell(view, {
    title: it.name || '嵌套误差柱状图',
    sub: '两个分组套着画：外层宽条、内层窄条，两根都带 ±误差',
  });

  ui.pane('参数选择',
    '<div class="tk-doc" style="margin-bottom:10px">误差棒口径，改完立刻重画。</div>'
    + '<div class="tk-field"><label>误差棒</label>'
    + '<select class="tk-input" data-bind="style.errType">'
    + '<option value="se">标准误</option><option value="sd">标准差</option><option value="ci">置信区间（95%）</option></select></div>'
    + '<div class="tk-hint" style="margin-top:6px;line-height:1.6">se = sd/√n（默认）；sd 说个体离散；<br>'
    + '95%CI 半宽 = t(n−1, 0.975)·se，n<31 用 t 表，n≥31 用 1.96。</div>'
    + '<div class="tk-row" style="margin-top:12px"><button class="btn sm primary" id="ds-run0">重新出图</button></div>');

  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列是分组（<b>只能两个水平</b>，多出来的忽略），'
    + '其余每列一个变量；同组同列多行 = 重复观测。</span></div>'
    + '<div class="tk-hint" id="ds-dims" style="margin:8px 0 4px"></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">分组空着或数值不是数字的行会跳过。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ds-run">上传</button>'
    + '<button class="btn sm" id="ds-csv">导出聚合表</button></div>');

  let secSeq = 0;
  function sec(t, b, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>' + TK.esc(t)
      + '</summary><div class="wsec-b">' + b + '</div></details>';
  }
  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.slotRatio', label: '柱组占槽宽', type: 'range', min: 0.2, max: 1, step: 0.02 }, S.style.slotRatio)
      + TK.field({ key: 'style.outerRatio', label: '外柱宽度', type: 'range', min: 0.2, max: 1, step: 0.02 }, S.style.outerRatio)
      + TK.field({ key: 'style.innerRatio', label: '内柱宽度', type: 'range', min: 0.1, max: 0.9, step: 0.01 }, S.style.innerRatio)
      + TK.field({ key: 'style.errWidth', label: '误差棒线宽', type: 'range', min: 0, max: 4, step: 0.1 }, S.style.errWidth)
      + TK.field({ key: 'style.capPx', label: '误差棒帽长', type: 'range', min: 0, max: 14, step: 0.5 }, S.style.capPx))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 28, step: 0.5 }, S.style.titleSize))
    + sec('坐标轴设置',
      TK.field({ key: 'style.step', label: 'Y 刻度步长', type: 'number', num: true, step: 1, min: 0, tip: '留空 = 自动' }, S.style.step)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 18, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.catSize', label: '变量名字号', type: 'range', min: 6, max: 20, step: 0.5 }, S.style.catSize)
      + TK.field({ key: 'style.grid', label: '横向网格线', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.xTitle', label: 'X 轴标题', type: 'text', ph: '留空则不画' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text', ph: '留空则不画' }, S.style.yTitle))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.legendSize))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(NEB.PALETTE_NAMES).map((k) => ({ v: k, t: NEB.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="gc-series" style="margin:6px 0 2px"></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 340 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 300 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：两个分组"套"在一起 —— 外层宽条是第一个分组，内层窄条是第二个分组，'
      + '两根都从 0 起画、各自带误差棒。适合把「总量 / 其中某部分」或者「处理 / 对照」放在同一根柱上对比。</p>'
    + '<p><b>内层不是堆叠</b>：内层条是独立的一根柱子，不是外层的一部分，'
      + '所以内层比外层高是允许的（说明第二组更大），读的时候看误差棒和纵轴刻度。</p>'
    + '<p><b>误差棒三种口径</b>：标准误 se = sd/√n（平台默认）；标准差 sd 说个体离散；'
      + '95%CI 用 t 分布，n 小时比 1.96·se 宽不少。</p>'
    + '<p><b>读图边界</b>：① 首列只取前两个水平，第三个及以后会被忽略（想比三组请分两张图）；'
      + '② 内外层重叠，颜色太接近时读数会糊，建议一深一浅；③ 误差棒不是显著性检验。</p>'
    + '</div>');

  const letter = (i) => String.fromCharCode(65 + i);
  const td = (t, n) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;max-width:100px;'
    + 'overflow:hidden;text-overflow:ellipsis;color:#4a5262;' + (n ? 'text-align:right;' : '') + '">' + TK.esc(t) + '</td>';
  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 8);
    const nRow = Math.min(rows.length - 1, 10);
    let h = '<div style="max-height:190px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">'
        + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 0; i <= nRow; i++) {
      if (!rows[i]) break;
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v) => td(v, typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 8 列 / 11 行。</div>';
  }
  function renderGrid() {
    const el = view.querySelector('#ds-grid');
    const dims = view.querySelector('#ds-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }
  function renderColorRows() {
    const box = view.querySelector('#gc-series');
    if (!box) return;
    const pal = NEB.PALETTES[S.style.palette] || NEB.PALETTES.original;
    const cur = (Array.isArray(S.style.colors) && S.style.colors) || pal.colors;
    const names = [(S.data && S.data.groups[0]) || '外层', (S.data && S.data.groups[1]) || '内层'];
    box.innerHTML = names.map((n, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:3px 0"><label style="margin:0;font-size:12px">'
      + TK.esc(n) + '：</label><input type="color" data-i="' + i + '" value="' + (cur[i] || pal.colors[i])
      + '" style="width:56px;height:24px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff"></div>').join('');
    box.querySelectorAll('input[type=color]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[+el.dataset.i] = el.value;
        paint();
      });
    });
  }

  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try { S.data = NEB.parse(S.t1); paint(); renderColorRows(); }
    catch (e) {
      console.error(e);
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(e.message) + '</div>');
    }
  }
  function paint() {
    if (!S.data) return;
    const t0 = Date.now();
    try { ui.setPlot(NEB.render(S.data, S.style)); }
    catch (e) { ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(e.message) + '</div>'); return; }
    const d = S.data;
    const ms = Date.now() - t0;
    ui.setChips('<span class="chip ok">变量 <b>' + d.vars.length + '</b></span>'
      + '<span class="chip">分组 <b>' + d.groups.join(' / ') + '</b></span>'
      + '<span class="chip">轴顶 <b>' + d.axisMax + '</b></span>'
      + '<span class="chip">误差=' + (S.style.errType === 'se' ? 'SE' : (S.style.errType === 'ci' ? '95%CI' : 'SD')) + '</span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.groups[0] + '（外层）× ' + d.groups[1] + '（内层），' + d.vars.length + ' 个变量；'
      + '纵轴 0~' + d.axisMax + '（步长 ' + d.stepUsed + '），误差棒用'
      + (S.style.errType === 'se' ? '标准误' : (S.style.errType === 'ci' ? '95% 置信区间' : '标准差')) + '。'
      + ((d.allGroups || []).length > 2 ? ' 首列有 ' + d.allGroups.length + ' 个分组，只画了前两个。' : '')
      + (d.skipped ? ' 跳过 ' + d.skipped + ' 行。' : '') + ' 用时 ' + ms + ' ms。');
  }
  function setT1(rows, label) {
    S.t1 = rows;
    const el = view.querySelector('#ds-name');
    if (el) el.value = label;
    view.querySelector('#ds-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
      + Math.max(0, (rows[0] || []).length) + ' 列。';
    renderGrid();
  }
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/nestbar/demo_data.json')).json();
      setT1(d.rows, '示例数据（T1 / T2 × 4 个变量）');
      view.querySelector('#ds-msg').innerHTML = '示例即平台面板那份：name 是 T1/T2（外层/内层），groupA~D 是 4 个变量，每格 5 个重复。';
      run();
    } catch (e) { Tools.toast('示例数据取不到：' + e.message, true); }
  }
  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      setT1(rows, file.name);
      run();
    } catch (e) { console.error(e); Tools.toast('读取失败：' + e.message, true); }
  }

  view.querySelector('#ds-pick').addEventListener('click', () => view.querySelector('#dsd-drop').click());
  view.querySelector('#ds-demo').addEventListener('click', loadDemo);
  view.querySelector('#ds-run').addEventListener('click', run);
  const r0 = view.querySelector('#ds-run0');
  if (r0) r0.addEventListener('click', run);
  view.querySelector('#ds-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(NEB.toCsv(S.data), 'nest_bar_' + Tools.stamp() + '.csv');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ds-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET)); syncDom(); renderColorRows(); if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ds-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.nest_bar.style', JSON.stringify(S.style));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
    });
  }
  Tools.dropzone(view.querySelector('#dsd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, () => { paint(); renderColorRows(); });
  ui.onExport(() => 'nest_bar_' + Tools.stamp());

  (async function init() {
    renderGrid(); renderColorRows();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.nest_bar.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* 跳过 */ }
    await loadDemo();
  })();
};
