/* 日历饼图页面（上传数据 / 图形设置 / 说明） */
Pages.tool_calpie = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, CLP.DEFAULT_STYLE) };
  const ui = TK.shell(view, {
    title: it.name || '日历饼图',
    sub: '按日历排：一格一天、格内一个饼，看整月每天各项的构成',
  });

  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列日期（2024-01-01 这类），其余每列一项；'
    + '一天一行，格内饼按当天各项占比画。</span></div>'
    + '<div class="tk-hint" id="ds-dims" style="margin:8px 0 4px"></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">日期认不出来的行会跳过。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ds-run">上传</button>'
    + '<button class="btn sm" id="ds-csv">导出数据</button></div>');

  let secSeq = 0;
  function sec(t, b, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>' + TK.esc(t)
      + '</summary><div class="wsec-b">' + b + '</div></details>';
  }
  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.pieR', label: '饼半径（格宽比例）', type: 'range', min: 0.15, max: 0.48, step: 0.01 }, S.style.pieR)
      + TK.field({ key: 'style.gapDeg', label: '扇间白缝（度）', type: 'range', min: 0, max: 6, step: 0.2 }, S.style.gapDeg)
      + TK.field({ key: 'style.startDeg', label: '起始角（度）', type: 'range', min: 0, max: 355, step: 5 }, S.style.startDeg)
      + TK.field({ key: 'style.monthText', label: '月份文字', type: 'text', ph: '留空 = 用数据里的年月' }, S.style.monthText)
      + TK.field({ key: 'style.monthSize', label: '月份字号', type: 'range', min: 8, max: 30, step: 0.5 }, S.style.monthSize)
      + TK.field({ key: 'style.daySize', label: '日号字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.daySize))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 28, step: 0.5 }, S.style.titleSize))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.legendSize))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(CLP.PALETTE_NAMES).map((k) => ({ v: k, t: CLP.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="gc-series" style="margin:6px 0 2px"></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 400 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：把一个月摊成日历，一格一天，格子里一个小饼表示当天各项的构成比。'
      + '适合看"整月节奏"——哪几天睡觉多、哪几天娱乐占了大头，一眼看出规律和异常日。</p>'
    + '<p><b>为什么用饼而不是柱</b>：一天之内的各项是<b>构成关系</b>（加起来是全部），饼天然表达占比；'
      + '如果要比天数之间的总量，请看饼的半径（本图半径固定，只比构成）。</p>'
    + '<p><b>读图边界</b>：① 每格饼是独立归一化的，<b>不同天的扇面积不能直接比大小</b>，'
      + '除非当天总量相同；② 月份取数据里第一个日期所在月，跨月数据只画一个月；'
      + '③ 某天全是 0 时该格只留日号不画饼。</p>'
    + '</div>');

  const letter = (i) => String.fromCharCode(65 + i);
  const td = (t, n) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;max-width:110px;'
    + 'overflow:hidden;text-overflow:ellipsis;color:#4a5262;' + (n ? 'text-align:right;' : '') + '">' + TK.esc(t) + '</td>';
  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 6);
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
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 6 列 / 11 行。</div>';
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
    const pal = CLP.PALETTES[S.style.palette] || CLP.PALETTES.original;
    const cur = (Array.isArray(S.style.colors) && S.style.colors) || pal.colors;
    const names = (S.data && S.data.parts) || [];
    if (!names.length) { box.innerHTML = '<div class="tk-hint">载入数据后，这里按项目逐个给取色器。</div>'; return; }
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
    try { S.data = CLP.parse(S.t1); paint(); renderColorRows(); }
    catch (e) {
      console.error(e);
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(e.message) + '</div>');
    }
  }
  function paint() {
    if (!S.data) return;
    const t0 = Date.now();
    try { ui.setPlot(CLP.render(S.data, S.style)); }
    catch (e) { ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(e.message) + '</div>'); return; }
    const d = S.data;
    const ms = Date.now() - t0;
    const tot = d.days.reduce((a, x) => a + x.sum, 0);
    ui.setChips('<span class="chip ok">天数 <b>' + d.days.length + '</b></span>'
      + '<span class="chip">项目 <b>' + d.parts.length + '</b></span>'
      + '<span class="chip">月份 <b>' + d.month + '</b></span>'
      + '<span class="chip">合计 <b>' + (Math.round(tot * 10) / 10) + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.month + '：' + d.days.length + ' 天 × ' + d.parts.length + ' 项，合计 ' + (Math.round(tot * 10) / 10)
      + '。饼半径 ' + (S.style.pieR * 100).toFixed(0) + '% 格宽，扇间留白 ' + S.style.gapDeg + '°。'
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
      const d = await (await fetch('/static/tools/calpie/demo_data.json')).json();
      setT1(d.rows, '示例数据（2024-01 整月）');
      view.querySelector('#ds-msg').innerHTML = '示例即你这份表：2024 年 1 月 31 天 × Work / Entertainment / Sleep。';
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
  view.querySelector('#ds-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(CLP.toCsv(S.data), 'calendar_pie_' + Tools.stamp() + '.csv');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ds-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET)); syncDom(); renderColorRows(); if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ds-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.calendar_pie.style', JSON.stringify(S.style));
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
  ui.onExport(() => 'calendar_pie_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.calendar_pie.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* 跳过 */ }
    await loadDemo();
  })();
};
