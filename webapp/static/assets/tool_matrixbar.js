/* 矩阵柱状图 */
Pages.tool_matrixbar = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, MXB.DEFAULT_STYLE) };
  const ui = TK.shell(view, { title: it.name || '矩阵柱状图', sub: '一个 GP 一格小柱状图，按组织上色，铺成矩阵' });
  ui.pane('上传数据',
    '<div class="tk-row" style="gap:6px;margin:8px 0"><button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="dsd-drop">拖入 xlsx / csv / txt：GP / Gene / Weight（可选第 4 列 Tissue）</div>'
    + '<div class="tk-hint" id="ds-dims" style="margin:8px 0"></div>'
    + '<div class="tk-hint" id="ds-msg">缺 Tissue 列时全部归到一个组。</div>'
    + '<div class="tk-row" style="margin-top:8px"><button class="btn sm primary" id="ds-run">上传</button>'
    + '<button class="btn sm" id="ds-csv">导出数据</button></div>');
  let k = 0;
  function sec(t, b) { return '<details class="wsec"' + (k++ === 0 ? ' open' : '') + '><summary>' + TK.esc(t) + '</summary><div class="wsec-b">' + b + '</div></details>'; }
  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.cols', label: '宫格列数', type: 'range', min: 1, max: 6, step: 1 }, S.style.cols)
      + TK.field({ key: 'style.maxBars', label: '每格最多几根柱', type: 'range', min: 3, max: 40, step: 1 }, S.style.maxBars)
      + TK.field({ key: 'style.barRatio', label: '柱宽比例', type: 'range', min: 0.2, max: 1, step: 0.02 }, S.style.barRatio)
      + TK.field({ key: 'style.stripH', label: '底部色带高', type: 'range', min: 0, max: 16, step: 1 }, S.style.stripH)
      + TK.field({ key: 'style.titleSize', label: '格标题字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.titleSize))
    + sec('标题设置', TK.field({ key: 'style.titleText', label: '总标题', type: 'text', ph: '留空则不画' }, S.style.titleText))
    + sec('图形颜色', TK.field({ key: 'style.palette', label: '配色', type: 'select',
        options: Object.keys(MXB.PALETTE_NAMES).map((x) => ({ v: x, t: MXB.PALETTE_NAMES[x] })) }, S.style.palette))
    + sec('图形大小', TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 320 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 300 }, S.style.height)));
  ui.pane('说明',
    '<div class="tk-doc"><p><b>为什么用矩阵</b>：变量多、分组也多时，挤在一张分组柱状图里会糊成一团。'
    + '拆成小图（一格一个 GP），每格只比自己内部的大小，跨格看格局。</p>'
    + '<p><b>色带是什么</b>：格底那条彩色窄带标出每根柱属于哪个组织，和柱同色，看色块就能追归属。</p>'
    + '<p><b>读图边界</b>：① 每格的纵轴<b>各自归一</b>，格与格之间的柱高不能直接比；'
    + '② 格内按 Weight 降序，名次本身有信息；③ 组织颜色是分类色，不代表数值大小。</p></div>');
  function paint() {
    if (!S.data) return;
    try { ui.setPlot(MXB.render(S.data, S.style)); } catch (e) { ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(e.message) + '</div>'); return; }
    const d = S.data;
    ui.setChips('<span class="chip ok">宫格 <b>' + d.panels.length + '</b></span>'
      + '<span class="chip">组织 <b>' + d.tissues.length + '</b></span>'
      + '<span class="chip">柱 <b>' + d.panels.reduce((a, p) => a + p.bars.length, 0) + '</b></span>');
    ui.setStatus(d.panels.length + ' 个 GP 宫格 × ' + d.tissues.length + ' 个组织，共 '
      + d.panels.reduce((a, p) => a + p.bars.length, 0) + ' 根柱；宫格 ' + S.style.cols + ' 列。');
  }
  function run() { if (!S.t1) { Tools.toast('先载入数据', true); return; } S.data = MXB.parse(S.t1); paint(); }
  async function loadDemo() {
    const d = await (await fetch('/static/tools/matrixbar/demo_data.json')).json();
    S.t1 = d.rows; view.querySelector('#ds-dims').textContent = (d.rows.length - 1) + ' 行';
    view.querySelector('#ds-msg').innerHTML = 'GP/Gene/Weight 是真表；Tissue 列是示例补充（按行序循环 5 个组织）。';
    run();
  }
  async function ingest(f) { const rows = await XLSXRead(f); S.t1 = rows; run(); }
  view.querySelector('#ds-pick').addEventListener('click', () => view.querySelector('#dsd-drop').click());
  view.querySelector('#ds-demo').addEventListener('click', loadDemo);
  view.querySelector('#ds-run').addEventListener('click', run);
  view.querySelector('#ds-csv').addEventListener('click', () => { if (S.data) Tools.download(MXB.toCsv(S.data), 'matrix_bar_' + Tools.stamp() + '.csv'); });
  Tools.dropzone(view.querySelector('#dsd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, () => paint());
  ui.onExport(() => 'matrix_bar_' + Tools.stamp());
  loadDemo();
};
