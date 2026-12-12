/* 正负分组柱状图（收入/支出/盈利） */
Pages.tool_posnegbar2 = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, PNG2.DEFAULT_STYLE) };
  const ui = TK.shell(view, { title: it.name || '正负分组柱状图', sub: '同一年的收入、支出、盈利并排：支出往负方向长' });
  ui.pane('上传数据',
    '<div class="tk-row" style="gap:6px;margin:8px 0"><button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）：首列年份，其后 收入 / 支出 / 盈利</div>'
    + '<div class="tk-hint" id="ds-dims" style="margin:8px 0 4px"></div>'
    + '<div class="tk-hint" id="ds-msg">年份空着的行会跳过。</div>'
    + '<div class="tk-row" style="margin-top:10px"><button class="btn sm primary" id="ds-run">上传</button>'
    + '<button class="btn sm" id="ds-csv">导出数据</button></div>');
  let k = 0;
  function sec(t, b) { return '<details class="wsec"' + (k++ === 0 ? ' open' : '') + '><summary>' + TK.esc(t) + '</summary><div class="wsec-b">' + b + '</div></details>'; }
  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.barRatio', label: '柱组占槽宽', type: 'range', min: 0.3, max: 1, step: 0.02 }, S.style.barRatio)
      + TK.field({ key: 'style.groupGap', label: '组内柱缝', type: 'range', min: 0, max: 0.5, step: 0.02 }, S.style.groupGap)
      + TK.field({ key: 'style.negIndex', label: '哪一列朝下画', type: 'number', num: true, step: 1, min: 0, tip: '0=收入，1=支出（默认），2=盈利' }, S.style.negIndex)
      + TK.field({ key: 'style.grid', label: '横向网格', type: 'switch' }, S.style.grid))
    + sec('标题设置', TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 28, step: 0.5 }, S.style.titleSize))
    + sec('图形大小', TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 320 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 280 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px"><button class="btn sm" id="ds-preset">参数复原</button></div>');
  ui.pane('说明',
    '<div class="tk-doc"><p><b>这张图画的是什么</b>：同一年的三条并排 —— 收入、盈利向上，支出向下（负方向），'
    + '所以中间的 0 线是分水岭，支出条的长度读绝对值。</p>'
    + '<p><b>为什么支出朝下</b>：支出是"扣项"，朝下画才能一眼看出它和收入之间的缺口；'
    + '朝上堆在一起会被误读成"又一项收入"。</p>'
    + '<p><b>读图边界</b>：① 三条柱共用一个横坐标组，但量纲相同才能并列；'
    + '② 上下两个方向的刻度各自独立（上=收入量级，下=支出量级），别直接比上下条的长短；'
    + '③ 盈利≠收入−支出 时说明表里还有别的科目，别默认恒等。</p></div>');
  function paint() {
    if (!S.data) return;
    try { ui.setPlot(PNG2.render(S.data, S.style)); } catch (e) { ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(e.message) + '</div>'); return; }
    const d = S.data;
    ui.setChips('<span class="chip ok">年份 <b>' + d.cats.length + '</b></span>'
      + '<span class="chip">系列 <b>' + d.series.length + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.cats.length + ' 年 × ' + d.series.length + ' 条（' + d.series.join(' / ') + '）；'
      + '朝下画的是「' + d.series[S.style.negIndex || 0] + '」。');
  }
  function run() { if (!S.t1) { Tools.toast('先载入数据', true); return; } S.data = PNG2.parse(S.t1); paint(); }
  async function loadDemo() {
    const d = await (await fetch('/static/tools/posnegbar2/demo_data.json')).json();
    S.t1 = d.rows; view.querySelector('#ds-dims').textContent = (d.rows.length - 1) + ' 行';
    view.querySelector('#ds-msg').innerHTML = '示例是占位值（截图无数表）：换你的真表直接拖进来。';
    run();
  }
  async function ingest(f) { const rows = await XLSXRead(f); S.t1 = rows; run(); }
  view.querySelector('#ds-pick').addEventListener('click', () => view.querySelector('#dsd-drop').click());
  view.querySelector('#ds-demo').addEventListener('click', loadDemo);
  view.querySelector('#ds-run').addEventListener('click', run);
  view.querySelector('#ds-csv').addEventListener('click', () => { if (S.data) Tools.download(PNG2.toCsv(S.data), 'pos_neg_group_' + Tools.stamp() + '.csv'); });
  view.querySelector('#ds-preset').addEventListener('click', () => { S.style = Object.assign({}, PNG2.DEFAULT_STYLE); paint(); Tools.toast('已复原'); });
  Tools.dropzone(view.querySelector('#dsd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, () => paint());
  ui.onExport(() => 'pos_neg_group_' + Tools.stamp());
  loadDemo();
};
