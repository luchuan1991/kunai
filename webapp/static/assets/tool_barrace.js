/* 动态柱状图页面（上传数据 / 图形设置 / 说明），带逐帧播放 */
Pages.tool_barrace = function (view, it) {
  const S = { t1: null, data: null, timer: null, frame: -1, style: Object.assign({}, BAR.DEFAULT_STYLE) };
  const ui = TK.shell(view, {
    title: it.name || '动态柱状图',
    sub: '一帧一个年份，横向条按当年数值排序；点播放看名次怎么换',
  });

  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列名目（国家/项目），其余每列一帧；列名就是年份，会当水印打在图上。</span></div>'
    + '<div class="tk-hint" id="ds-dims" style="margin:8px 0 4px"></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">名目空着的行会跳过。</div>'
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
      TK.field({ key: 'style.sort', label: '排序', type: 'select', options: [
        { v: 'desc', t: '按数值从大到小' }, { v: 'asc', t: '从小到大' }, { v: 'none', t: '按表格原顺序' }] }, S.style.sort)
      + TK.field({ key: 'style.barRatio', label: '条高占行距', type: 'range', min: 0.2, max: 1, step: 0.02 }, S.style.barRatio)
      + TK.field({ key: 'style.barRadius', label: '圆角', type: 'range', min: 0, max: 8, step: 0.5 }, S.style.barRadius || 0)
      + TK.field({ key: 'style.watermark', label: '年份水印', type: 'switch' }, S.style.watermark)
      + TK.field({ key: 'style.watermarkSize', label: '水印大小（占高）', type: 'range', min: 0.06, max: 0.4, step: 0.01 }, S.style.watermarkSize)
      + TK.field({ key: 'style.grid', label: '竖直网格线', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.xTicks', label: '底部数值刻度', type: 'switch' }, S.style.xTicks))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 28, step: 0.5 }, S.style.titleSize))
    + sec('标签设置',
      TK.field({ key: 'style.nameSize', label: '名目字号', type: 'range', min: 6, max: 20, step: 0.5 }, S.style.nameSize)
      + TK.field({ key: 'style.nameColor', label: '名目颜色', type: 'color' }, S.style.nameColor)
      + TK.field({ key: 'style.valueSize', label: '数值字号', type: 'range', min: 6, max: 20, step: 0.5 }, S.style.valueSize))
    + sec('图形颜色',
      TK.field({ key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(BAR.PALETTE_NAMES).map((k) => ({ v: k, t: BAR.PALETTE_NAMES[k] })) }, S.style.palette)
      + '<div class="tk-hint" style="margin:4px 0">颜色跟着名目走：换名次不换色，播放时不会闪。</div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 340 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 280 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：一个年份一帧的横向条形图，每帧按当年数值从大到小重排。'
      + '播放起来就是"排名赛"：条的长短和名次一起变，右下角的大号年份告诉你现在播到哪一年。</p>'
    + '<p><b>颜色为什么跟着国家走</b>：如果颜色跟着名次走，每换一帧都重新上色，播放时会一片闪。'
      + '本卡按表格行序固定颜色，名次变了颜色不换，才能一眼追着同一个国家看。</p>'
    + '<p><b>纵轴（每帧的归一）</b>：条长按**当前帧**最大值归一，所以不同帧之间"条变长"'
      + '不一定代表数值变大——要看条尾的数字。需要跨年比较时请切到「底部数值刻度」并留意刻度。</p>'
    + '<p><b>读图边界</b>：① 帧是离散的年份，中间没有观测；② 导出的是**当前帧**的静态图，'
      + '动画本身进不了 PDF/SVG；③ 排序换位不代表差异显著。</p>'
    + '</div>');

  const letter = (i) => String.fromCharCode(65 + i);
  const td = (t, n) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;max-width:90px;'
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

  function paint() {
    if (!S.data) return;
    const st = Object.assign({}, S.style, { frame: S.frame });
    try { ui.setPlot(BAR.render(S.data, st)); }
    catch (e) { ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(e.message) + '</div>'); return; }
    const d = S.data;
    const slider = view.querySelector('#fr-range');
    if (slider) {
      slider.max = d.frames.length - 1;
      slider.value = d.frameUsed;
      view.querySelector('#fr-label').textContent = d.frameName;
    }
    ui.setChips('<span class="chip ok">帧 <b>' + d.frames.length + '</b></span>'
      + '<span class="chip">名目 <b>' + d.names.length + '</b></span>'
      + '<span class="chip">当前 <b>' + d.frameName + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.frames.length + ' 帧 × ' + d.names.length + ' 个名目，当前第 ' + (d.frameUsed + 1)
      + ' 帧（' + d.frameName + '），本帧最大值 ' + Math.round(d.vmax) + '。'
      + '条长按当前帧归一，跨年比大小请看条尾数值。');
  }

  /* 播放控制条 */
  function frameBar() {
    return '<div class="tk-row" style="gap:10px;align-items:center;margin:10px 0 8px">'
      + '<button class="btn sm primary" id="fr-play">▶ 播放</button>'
      + '<input id="fr-range" type="range" min="0" max="0" step="1" value="0" style="flex:1">'
      + '<b id="fr-label" style="min-width:56px;text-align:right;font-variant-numeric:tabular-nums">—</b></div>';
  }
  ui.pane('播放', frameBar()
    + '<div class="tk-doc" style="margin-top:6px">拖动滑杆逐帧看，或点播放自动走（0.45 秒一帧，播完停在最后一帧）。'
    + '导出按钮给的是<b>当前帧</b>的静态图。</div>');

  function setT1(rows, label) {
    S.t1 = rows;
    const el = view.querySelector('#ds-name');
    if (el) el.value = label;
    view.querySelector('#ds-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
      + Math.max(0, (rows[0] || []).length) + ' 列。';
    renderGrid();
  }
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try { S.data = BAR.parse(S.t1); S.frame = -1; paint(); }
    catch (e) { console.error(e); ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(e.message) + '</div>'); }
  }
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/barrace/demo_data.json')).json();
      setT1(d.rows, '示例数据（19 国 × 2000–2010）');
      view.querySelector('#ds-msg').innerHTML = '示例即你这份表：首列 Group，2000–2010 共 11 帧。'
        + '点「播放」看名次变化，最后一帧是 2010。';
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
    Tools.download(BAR.toCsv(S.data), 'bar_race_' + Tools.stamp() + '.csv');
  });
  view.addEventListener('input', (ev) => {
    if (ev.target && ev.target.id === 'fr-range' && S.data) { S.frame = +ev.target.value; paint(); }
  });
  view.addEventListener('click', (ev) => {
    if (!ev.target || ev.target.id !== 'fr-play' || !S.data) return;
    if (S.timer) { clearInterval(S.timer); S.timer = null; ev.target.textContent = '▶ 播放'; return; }
    S.frame = 0;
    paint();
    ev.target.textContent = '⏸ 暂停';
    S.timer = setInterval(() => {
      if (S.frame >= S.data.frames.length - 1) {
        clearInterval(S.timer); S.timer = null;
        const b = view.querySelector('#fr-play'); if (b) b.textContent = '▶ 播放';
        return;
      }
      S.frame += 1;
      paint();
    }, 450);
  });

  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ds-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET)); syncDom(); if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ds-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.bar_race.style', JSON.stringify(S.style));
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
  ui.bind(S, () => { paint(); });
  ui.onExport(() => 'bar_race_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.bar_race.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* 跳过 */ }
    await loadDemo();
  })();
};
