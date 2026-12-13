/* 堆叠柱状图 / 截断堆积柱状图页面（数据作图 → 基础分析 / 柱状）
 *
 * 同一内核两套默认：stack_bar_tool 不断轴；stack_bar_break_tool 默认打开断轴。
 */
Pages.tool_bstk = function (view, it) {
  const isBrk = String(it.id || '').indexOf('break') >= 0;
  const S = {
    t1: null, data: null, label: '',
    style: Object.assign({}, BST.DEFAULT_STYLE, isBrk
      ? { cutFrom: 11000, cutTo: 90000, yMax: 100000, yTicks: 6, autoCut: false }
      : { cutFrom: null, cutTo: null, autoCut: false }),
  };
  const ui = TK.shell(view, {
    title: it.name || (isBrk ? '截断堆积柱状图' : '堆叠柱状图'),
    sub: isBrk
      ? '柱高＝各段之和；纵轴在指定区间截一刀，量级悬殊时小柱才不被压平'
      : '柱高＝各段之和，段内是构成；一列一个段，柱顶写合计',
  });

  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="bs-name" class="tk-input" readonly placeholder="请输入内容"'
    + ' style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0">'
    + '<button class="btn sm primary" id="bs-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="bs-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="bs-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第 1 列分组名，其余每列一个段；柱高就是这些段的和。</span></div>'
    + '<div class="tk-hint" id="bs-dims" style="margin:6px 0 4px">未载入</div>'
    + '<div id="bs-grid"></div>'
    + '<div class="tk-hint" id="bs-msg">数值 ≤ 0 的格子不进柱；整行为空或全非正数会跳过。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="bs-run">上传</button>'
    + '<button class="btn sm" id="bs-csv">导出数据表</button></div>');

  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('断轴（截断）',
      TK.field({ key: 'style.cutFrom', label: '截断下界', type: 'number', num: true, step: 500, min: 0,
        tip: '留空＝不断轴。填 11000 表示 11000 以上被压缩。' }, S.style.cutFrom)
      + TK.field({ key: 'style.cutTo', label: '截断上界', type: 'number', num: true, step: 500, min: 0,
        tip: '填 100000 表示从这里恢复正常比例。' }, S.style.cutTo)
      + TK.field({ key: 'style.cutGap', label: '断口高度', type: 'range', min: 8, max: 60, step: 2 }, S.style.cutGap)
      + TK.field({ key: 'style.cutMark', label: '画断口斜线', type: 'switch' }, S.style.cutMark)
      + TK.field({ key: 'style.autoCut', label: '自动挑断口', type: 'switch',
        tip: '按「最大空隙」自动定断口位置；只在下界/上界留空时生效。' }, S.style.autoCut))
    + sec('柱与标签',
      TK.field({ key: 'style.barWidth', label: '柱宽', type: 'range', min: 0.2, max: 0.95, step: 0.02 }, S.style.barWidth)
      + TK.field({ key: 'style.whiteEdge', label: '段间白边', type: 'range', min: 0, max: 3, step: 0.2 }, S.style.whiteEdge)
      + TK.field({ key: 'style.showTotal', label: '柱顶写合计', type: 'switch' }, S.style.showTotal)
      + TK.field({ key: 'style.totalSize', label: '合计字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.totalSize)
      + TK.field({ key: 'style.showSegLabel', label: '段内写数值', type: 'switch' }, S.style.showSegLabel)
      + TK.field({ key: 'style.segLabelSize', label: '段内字号', type: 'range', min: 6, max: 12, step: 0.5 }, S.style.segLabelSize)
      + TK.field({ key: 'style.thinCut', label: '细段不写字的阈值（px）', type: 'range', min: 6, max: 30, step: 1 }, S.style.thinCut))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(BST.PALETTES).map((k) => ({ v: k, t: BST.PALETTES[k].name })),
      }, S.style.palette)
      + '<div id="bs-colors" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 10px"><button class="btn sm" id="bs-random">随机变色</button></div>')
    + sec('坐标轴与文字',
      TK.field({ key: 'style.yMax', label: 'Y 轴上限', type: 'number', num: true, step: 500, min: 0,
        tip: '留空＝按最高柱自动取整档。' }, S.style.yMax)
      + TK.field({ key: 'style.yTicks', label: '纵轴格数', type: 'range', min: 2, max: 10, step: 1 }, S.style.yTicks)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text', ph: '如 expression' }, S.style.yTitle)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.xLabelSize', label: 'X 标签字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.xLabelSize)
      + TK.field({ key: 'style.xLabelRotate', label: 'X 标签角度', type: 'range', min: 0, max: 90, step: 15 }, S.style.xLabelRotate)
      + TK.field({ key: 'style.axisColor', label: '轴与文字颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.showGrid', label: '横向网格', type: 'switch' }, S.style.showGrid))
    + sec('标题与图例',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({
        key: 'style.legendPos', label: '图例位置', type: 'select',
        options: [{ v: 'bottom', t: '底部横排' }, { v: 'right', t: '右侧竖排' }, { v: 'none', t: '不显示' }],
      }, S.style.legendPos)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 460 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="bs-preset">参数复原</button>'
    + '<button class="btn sm primary" id="bs-save">参数保存</button></div>');

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>断轴是为了「让小的看得见」</b>：一根柱 10 万、其余 4 千时，不截断的话小的全被压成一条线。'
      + '把 [下界, 上界] 压成一条窄带，下界以下和上界以上各按自己的比例展开，跨过断口的段会<b>拆成上下两块</b>，'
      + '中间留白，轴上画两道斜线。</p>'
    + '<p><b>断口位置要按数据挑</b>：放在「没有段边界」的地方最干净；落在段中间就会出现半截色块。'
      + '打开「自动挑断口」会按最大空隙自动定位，但自动值只是起点，通常还要手调。</p>'
    + '<p><b>断轴图的读法</b>：断口两段的纵轴比例不同，<b>不能拿跨断口的两根柱直接比高低</b>；'
      + '柱顶数字是真实合计，要看量级请看数字，不要看高度。</p>'
    + '<p><b>不断轴时</b>它就是普通堆叠柱：柱高＝各段之和，段内写的是该段原值。</p>'
    + '</div>');

  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:90px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 8);
    const nRow = Math.min(rows.length - 1, 8);
    let h = '<div style="max-height:180px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v == null ? '' : v, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 8 行。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#bs-grid');
    const dims = view.querySelector('#bs-dims');
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    if (el) el.innerHTML = gridOf(S.t1);
  }

  function renderColorRows() {
    const box = view.querySelector('#bs-colors');
    if (!box) return;
    if (!S.data || !S.data.segs.length) {
      box.innerHTML = '<div class="tk-hint">载入数据后，这里按段逐个给取色器。</div>';
      return;
    }
    const pal = BST.PALETTES[S.style.palette] || BST.PALETTES.original;
    box.innerHTML = S.data.segs.map((s, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:2px 0">'
      + '<label style="margin:0;font-size:11px">' + TK.esc(s) + '</label>'
      + '<input type="color" data-si="' + i + '" value="'
      + ((S.style.colors && S.style.colors[i]) || pal.colors[i % pal.colors.length]) + '" '
      + 'style="width:52px;height:22px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff"></div>').join('');
    box.querySelectorAll('input[data-si]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[+el.dataset.si] = el.value;
        paint();
      });
    });
  }

  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = BST.parse(S.t1);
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
      ui.setPlot(BST.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const big = d.cells.slice().sort((a, b) => b.total - a.total)[0];
    const small = d.cells.slice().sort((a, b) => a.total - b.total)[0];
    ui.setChips('<span class="chip ok">柱 <b>' + d.nGroups + '</b></span>'
      + '<span class="chip">段 <b>' + d.nSegs + '</b></span>'
      + '<span class="chip">总合计 <b>' + Math.round(d.grand) + '</b></span>'
      + '<span class="chip">最高 <b>' + Math.round(big.total) + '</b></span>'
      + (d.geo.cutOn ? '<span class="chip">断轴 <b>' + Math.round(d.geo.cutFrom) + '–'
        + Math.round(d.geo.cutTo) + '</b></span>' : '<span class="chip">断轴 <b>关</b></span>')
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nGroups + ' 根柱 × ' + d.nSegs + ' 个段，总合计 ' + Math.round(d.grand)
      + '；最高 ' + big.name + '（' + Math.round(big.total) + '）、最低 ' + small.name
      + '（' + Math.round(small.total) + '），量级相差 ' + (big.total / Math.max(1, small.total)).toFixed(1) + ' 倍。'
      + (d.geo.cutOn
        ? ' 断轴已开：' + Math.round(d.geo.cutFrom) + '–' + Math.round(d.geo.cutTo)
          + ' 被压成窄带，跨断口的段拆成上下两块；跨断口的两根柱不能直接比高度。'
        : ' 未断轴：纵轴到 ' + d.geo.yMax + '。')
      + '用时 ' + ms + ' ms。');
  }

  function setTable(rows, label) {
    S.t1 = rows; S.label = label;
    const nameEl = view.querySelector('#bs-name');
    if (nameEl) nameEl.value = label;
    const msg = view.querySelector('#bs-msg');
    if (msg) {
      msg.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
        + Math.max(0, (rows[0] || []).length) + ' 列。';
    }
    renderGrid();
    run();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/bstk/demo_data.json')).json();
      if (isBrk) {
        setTable(d.brk, '示例数据（9 组 × 5 段，含一根 10 万离群柱）');
        const msg = view.querySelector('#bs-msg');
        if (msg) msg.innerHTML = '示例与卡片同源：A–D 是 4 千量级、E–H 是 1 万、I 是 10 万。'
          + '默认断口设在 11000–90000：1 万以下正常展开，9 万以上那截自下而上露出来。';
      } else {
        setTable(d.plain, '示例数据（6 组 × 6 段）');
        const msg = view.querySelector('#bs-msg');
        if (msg) msg.innerHTML = '示例与卡片同源：A–F 六组 × A01–C02 六个段，柱高就是这些段的和（最高 1999）。';
      }
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      setTable(rows, file.name);
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  view.querySelector('#bs-pick').addEventListener('click', () => view.querySelector('#bs-drop').click());
  view.querySelector('#bs-demo').addEventListener('click', loadDemo);
  view.querySelector('#bs-run').addEventListener('click', run);
  view.querySelector('#bs-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(BST.toCsv(S.data), (isBrk ? 'stack_break_' : 'stack_bar_') + Tools.stamp() + '.csv');
  });
  view.querySelector('#bs-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 170);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    S.style.colors = (S.data ? S.data.segs : []).map(rnd);
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已随机换色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#bs-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#bs-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.stack_bar.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#bs-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => {
    paint();
    if (S.data) renderColorRows();
  });

  ui.onExport(() => (isBrk ? 'stack_break_' : 'stack_bar_') + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.stack_bar.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};

/* 截断版共用同一套页面逻辑，只换默认参数 */
Pages.tool_bsbrk = Pages.tool_bstk;
