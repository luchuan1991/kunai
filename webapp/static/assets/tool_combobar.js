/* 复合柱饼图页面（上传数据 / 图形设置 / 说明） */
Pages.tool_combobar = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, CBP.DEFAULT_STYLE) };
  const ui = TK.shell(view, {
    title: it.name || '复合柱饼图',
    sub: '柱给绝对数量、饼给占全体的比例，同一份数据两种读法',
  });

  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">两列：名称 / 数值。一行一个类别。</span></div>'
    + '<div class="tk-hint" id="ds-dims" style="margin:8px 0 4px"></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">名称空着或数值不是数字的行会跳过。</div>'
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
      TK.field({ key: 'style.barRatio', label: '柱宽占槽', type: 'range', min: 0.2, max: 0.9, step: 0.02 }, S.style.barRatio)
      + TK.field({ key: 'style.pieShow', label: '显示饼', type: 'switch' }, S.style.pieShow)
      + TK.field({ key: 'style.pieR', label: '饼半径（占画布宽）', type: 'range', min: 0.08, max: 0.28, step: 0.005 }, S.style.pieR)
      + TK.field({ key: 'style.piePos', label: '饼的位置', type: 'select',
        options: [{ v: 'tr', t: '右上' }, { v: 'br', t: '右下' }] }, S.style.piePos)
      + TK.field({ key: 'style.labelLeader', label: '饼的引线', type: 'switch' }, S.style.labelLeader)
      + TK.field({ key: 'style.labelSize', label: '引线标签字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.grid', label: '横向网格', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text', ph: '留空则不写' }, S.style.yTitle))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 28, step: 0.5 }, S.style.titleSize))
    + sec('标签设置',
      TK.field({ key: 'style.valueSize', label: '柱顶数值字号', type: 'range', min: 6, max: 20, step: 0.5 }, S.style.valueSize)
      + TK.field({ key: 'style.nameSize', label: '类别名字号', type: 'range', min: 6, max: 18, step: 0.5 }, S.style.nameSize)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.tickSize))
    + sec('图形颜色',
      TK.field({ key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(CBP.PALETTE_NAMES).map((k) => ({ v: k, t: CBP.PALETTE_NAMES[k] })) }, S.style.palette)
      + '<div class="tk-hint" style="margin:4px 0">柱和饼同色：第 i 个类别在两处用同一色。</div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 340 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 300 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：同一份「名称 / 数值」画两遍 —— 柱子按数值从大到小排、柱顶写绝对值；'
      + '饼按各项占全体的比例切，扇区与柱同色，引线上标「名称 (n=数值, 占比%)」。</p>'
    + '<p><b>为什么两个都要</b>：柱看"谁多谁少"，饼看"占多少份额"。只有柱会忽略总量，'
      + '只有饼看不出量级差别（200 和 550 在一张小饼上都能占一格）。</p>'
    + '<p><b>读图边界</b>：① 饼的百分比是相对<b>本表合计</b>算的，不是相对某个基准组；'
      + '② 类别太多（>12）时饼的引线会打架，建议只看柱或先合并小类；'
      + '③ 柱从 0 起算，别截断。</p>'
    + '</div>');

  const letter = (i) => String.fromCharCode(65 + i);
  const td = (t, n) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;max-width:120px;'
    + 'overflow:hidden;text-overflow:ellipsis;color:#4a5262;' + (n ? 'text-align:right;' : '') + '">' + TK.esc(t) + '</td>';
  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nRow = Math.min(rows.length - 1, 10);
    let h = '<div style="max-height:190px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">A</th>'
      + '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">B</th></tr></thead><tbody>';
    for (let i = 0; i <= nRow; i++) {
      if (!rows[i]) break;
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, 2).map((v) => td(v, typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 11 行。</div>';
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
    try { ui.setPlot(CBP.render(S.data, S.style)); }
    catch (e) { ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(e.message) + '</div>'); return; }
    const d = S.data;
    ui.setChips('<span class="chip ok">类别 <b>' + d.items.length + '</b></span>'
      + '<span class="chip">合计 <b>' + Math.round(d.total) + '</b></span>'
      + '<span class="chip">最大 <b>' + d.items[0].name + ' ' + Math.round(d.items[0].value) + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.items.length + ' 个类别，合计 ' + Math.round(d.total) + '；最大「' + d.items[0].name + '」'
      + Math.round(d.items[0].value) + '（' + (d.items[0].share * 100).toFixed(1) + '%），最小「'
      + d.items[d.items.length - 1].name + '」' + Math.round(d.items[d.items.length - 1].value)
      + '（' + (d.items[d.items.length - 1].share * 100).toFixed(1) + '%）。');
  }
  function setT1(rows, label) {
    S.t1 = rows;
    const el = view.querySelector('#ds-name');
    if (el) el.value = label;
    view.querySelector('#ds-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行。';
    renderGrid();
  }
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try { S.data = CBP.parse(S.t1); paint(); }
    catch (e) { console.error(e); ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(e.message) + '</div>'); }
  }
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/combobar/demo_data.json')).json();
      setT1(d.rows, '示例数据（10 个类别）');
      view.querySelector('#ds-msg').innerHTML = '示例数值照截图读：合计 5390，A5 2000=37.1%、A4 550=10.2%…与图上标注逐个对得上。';
      run();
    } catch (e) { Tools.toast('示例数据取不到：' + e.message, true); }
  }
  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      setT1(rows, file.name); run();
    } catch (e) { console.error(e); Tools.toast('读取失败：' + e.message, true); }
  }

  view.querySelector('#ds-pick').addEventListener('click', () => view.querySelector('#dsd-drop').click());
  view.querySelector('#ds-demo').addEventListener('click', loadDemo);
  view.querySelector('#ds-run').addEventListener('click', run);
  view.querySelector('#ds-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(CBP.toCsv(S.data), 'combo_bar_' + Tools.stamp() + '.csv');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ds-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET)); syncDom(); if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ds-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.combo_bar.style', JSON.stringify(S.style));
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
  ui.bind(S, () => paint());
  ui.onExport(() => 'combo_bar_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.combo_bar.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* 跳过 */ }
    await loadDemo();
  })();
};
