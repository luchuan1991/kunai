/* 堆叠柱泡图页面（科研作图 → 基础分析 / 柱状）
 *
 * 数据：第 1 列 type、第 2 列 Group、其余每列一个 X 类目。
 * 两种编码：
 *   bar    —— 柱高按数值线性堆叠，每段内嵌一个泡（面积∝数值）；
 *   bubble —— 纯泡堆叠，柱高 = Σ直径，视觉更"泡"，但柱高不能当总量读。
 */
Pages.tool_bubblestack = function (view, it) {
  const S = {
    t1: null, data: null, label: '',
    style: Object.assign({}, BSK.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '堆叠柱泡图',
    sub: '每个类目立一根柱、柱内一段一个泡：颜色分组、泡的大小是数值、柱顶给合计',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="bk-name" class="tk-input" readonly placeholder="请输入内容"'
    + ' style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0">'
    + '<button class="btn sm primary" id="bk-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="bk-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="bk-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第 1 列 type（一根柱一串泡）、第 2 列 Group（颜色与堆叠顺序）、'
    + '其余每列一个类目（如 2017…2024）。</span></div>'
    + '<div class="tk-hint" id="bk-dims" style="margin:6px 0 4px">未载入</div>'
    + '<div id="bk-grid"></div>'
    + '<div class="tk-hint" id="bk-msg">数值 ≤ 0 或空白的格子不出泡；同一 (type, 类目, Group) 出现多次会相加。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="bk-run">上传</button>'
    + '<button class="btn sm" id="bk-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '<summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('柱与泡',
      TK.field({
        key: 'style.stackMode', label: '编码方式', type: 'select',
        options: [{ v: 'bar', t: '线性堆叠 + 段内泡（可比总量）' },
          { v: 'bubble', t: '纯泡堆叠（柱高=Σ直径，只比构成）' }],
      }, S.style.stackMode)
      + TK.field({ key: 'style.sizeScale', label: '泡大小缩放', type: 'range', min: 0.3, max: 2, step: 0.05,
        tip: '1＝按画布自动铺满；纯泡模式下大于 1 会互相压住。' }, S.style.sizeScale)
      + TK.field({ key: 'style.bubbleGap', label: '泡间距', type: 'range', min: 0, max: 6, step: 0.2 }, S.style.bubbleGap)
      + TK.field({ key: 'style.bubbleAlpha', label: '泡不透明度', type: 'range', min: 0.3, max: 1, step: 0.02 }, S.style.bubbleAlpha)
      + TK.field({ key: 'style.colGap', label: '同组两串泡的缝', type: 'range', min: 0, max: 0.8, step: 0.02 }, S.style.colGap)
      + TK.field({ key: 'style.typeGap', label: '类目之间的缝', type: 'range', min: 0, max: 0.8, step: 0.02 }, S.style.typeGap)
      + TK.field({ key: 'style.showTotal', label: '柱顶写合计', type: 'switch' }, S.style.showTotal)
      + TK.field({ key: 'style.totalSize', label: '合计字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.totalSize)
      + TK.field({ key: 'style.strokeOn', label: '泡描白边', type: 'switch' }, S.style.strokeOn)
      + TK.field({ key: 'style.strokeW', label: '描边宽度', type: 'range', min: 0, max: 3, step: 0.2 }, S.style.strokeW))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(BSK.PALETTES).map((k) => ({ v: k, t: BSK.PALETTES[k].name })),
      }, S.style.palette)
      + '<div id="bk-colors" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 10px"><button class="btn sm" id="bk-random">随机变色</button></div>')
    + sec('标题与坐标轴',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text', ph: '如 abundance' }, S.style.yTitle)
      + TK.field({ key: 'style.xTitle', label: 'X 轴标题', type: 'text', ph: '如 year' }, S.style.xTitle)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.xLabelSize', label: 'X 标签字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.xLabelSize)
      + TK.field({ key: 'style.xLabelRotate', label: 'X 标签角度', type: 'range', min: 0, max: 90, step: 15 }, S.style.xLabelRotate)
      + TK.field({ key: 'style.axisColor', label: '轴与文字颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.showGrid', label: '横向网格', type: 'switch' }, S.style.showGrid))
    + sec('图例与大小',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({
        key: 'style.legendPos', label: '图例位置', type: 'select',
        options: [{ v: 'right', t: '右侧' }, { v: 'bottom', t: '底部' }, { v: 'none', t: '不显示' }],
      }, S.style.legendPos)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.showSizeLegend', label: '显示泡大小参照', type: 'switch',
        tip: '只在右侧图例下生效。' }, S.style.showSizeLegend)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="bk-preset">参数复原</button>'
    + '<button class="btn sm primary" id="bk-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>两种编码，默认线性</b>：<b>线性堆叠</b>时柱高按数值比例堆（和普通堆叠柱一样，柱与柱的总量可比），'
      + '每段中间嵌一个泡，泡面积∝该段数值；<b>纯泡堆叠</b>时柱高＝各泡直径之和，泡更醒目，'
      + '但柱高不再等于总量，<b>不能横比柱高</b>。</p>'
    + '<p><b>为什么用 √数值 定半径</b>：人眼读的是面积。半径直接∝数值会把差 2 倍画成差 4 倍面积；'
      + '取平方根后面积才与数值成正比。</p>'
    + '<p><b>type 与 Group 的分工</b>：Group 决定颜色和堆叠顺序（同色相邻，读起来是一段一段的）；'
      + 'type 决定一个类目下并排几串泡。示例里 type1 与 type2 数值完全相同，所以两串长得一样——'
      + '这不是画错，是源数据本来就镜像。</p>'
    + '<p><b>读图边界</b>：① 纯泡模式的柱高不是总量；② 泡面积是近似编码，差 10% 以内看不出来，'
      + '要精确值请看悬浮提示或导出的 CSV；③ 段内百分比以该柱合计为分母。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:96px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 10);
    const nRow = Math.min(rows.length - 1, 9);
    let h = '<div style="max-height:190px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v == null ? '' : v, j > 1 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 9 行。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#bk-grid');
    const dims = view.querySelector('#bk-dims');
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    if (el) el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 逐组取色 ---------------- */
  function renderColorRows() {
    const box = view.querySelector('#bk-colors');
    if (!box) return;
    if (!S.data || !S.data.groups.length) {
      box.innerHTML = '<div class="tk-hint">载入数据后，这里按 Group 逐个给取色器。</div>';
      return;
    }
    const pal = BSK.PALETTES[S.style.palette] || BSK.PALETTES.original;
    box.innerHTML = S.data.groups.map((g, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:3px 0">'
      + '<label style="margin:0;font-size:11px">' + TK.esc(g) + '</label>'
      + '<input type="color" data-gi="' + i + '" value="'
      + ((S.style.colors && S.style.colors[i]) || pal.colors[i % pal.colors.length]) + '" '
      + 'style="width:56px;height:24px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff"></div>').join('');
    box.querySelectorAll('input[data-gi]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[+el.dataset.gi] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = BSK.parse(S.t1);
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
      ui.setPlot(BSK.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const modeName = S.style.stackMode === 'bubble' ? '纯泡堆叠' : '线性堆叠';
    ui.setChips('<span class="chip ok">类目 <b>' + d.nCats + '</b></span>'
      + '<span class="chip">type <b>' + d.nTypes + '</b></span>'
      + '<span class="chip">Group <b>' + d.nGroups + '</b></span>'
      + '<span class="chip">泡 <b>' + d.nBubbles + '</b></span>'
      + '<span class="chip">最高柱 <b>' + d.maxTotal + '</b></span>'
      + '<span class="chip">编码 <b>' + modeName + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    const big = d.cols.slice().sort((a, b) => b.total - a.total)[0];
    ui.setStatus(d.nCats + ' 个类目 × ' + d.nTypes + ' 个 type × ' + d.nGroups + ' 个 Group，共 '
      + d.nBubbles + ' 个泡；最大柱是 ' + big.cat + '（' + big.type + '，合计 ' + big.total + '）。'
      + (S.style.stackMode === 'bubble'
        ? '纯泡模式下柱高=各泡直径之和，不代表总量，别横比柱高。'
        : '柱高按数值线性堆叠，柱顶数字是合计。')
      + '用时 ' + ms + ' ms。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    S.t1 = rows; S.label = label;
    const nameEl = view.querySelector('#bk-name');
    if (nameEl) nameEl.value = label;
    const msg = view.querySelector('#bk-msg');
    if (msg) {
      msg.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
        + Math.max(0, (rows[0] || []).length) + ' 列。';
    }
    renderGrid();
    run();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/bubblestack/demo_data.json')).json();
      setTable(d.rows, '示例数据（2 type × 4 Group × 8 年）');
      const msg = view.querySelector('#bk-msg');
      if (msg) msg.innerHTML = '示例与卡片同源：type1 / type2 × Group a–d × 2017–2024。'
        + '注意 type1 与 type2 数值完全相同（源数据就是镜像），所以两串泡长得一样。';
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

  /* ---------------- 交互 ---------------- */
  view.querySelector('#bk-pick').addEventListener('click', () => view.querySelector('#bk-drop').click());
  view.querySelector('#bk-demo').addEventListener('click', loadDemo);
  view.querySelector('#bk-run').addEventListener('click', run);
  view.querySelector('#bk-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(BSK.toCsv(S.data), 'bubble_stack_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#bk-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 170);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    S.style.colors = (S.data ? S.data.groups : []).map(rnd);
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已随机换色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#bk-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#bk-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.bubble_stack.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#bk-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => {
    paint();
    if (S.data) renderColorRows();
  });

  ui.onExport(() => 'bubble_stack_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.bubble_stack.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
