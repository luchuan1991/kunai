/* 折纸河流图页面（科研作图 → 基础分析 / 面积）
 *
 * 数据：第 1 列时间点、其余每列一个分类。
 * 折纸＝段间直线相连（折角分明）；河流＝基线取合计中点、上下对称。
 */
Pages.tool_rvr = function (view, it) {
  const S = {
    t1: null, data: null, label: '',
    style: Object.assign({}, RVR.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '折纸河流图',
    sub: '时间点之间直线相连、折角分明；河流模式把基线放到合计中点，看此消彼长更清楚',
  });

  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="rv-name" class="tk-input" readonly placeholder="请输入内容"'
    + ' style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0">'
    + '<button class="btn sm primary" id="rv-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="rv-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="rv-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第 1 列时间点（day01…），其余每列一个分类（A1…A10）。</span></div>'
    + '<div class="tk-hint" id="rv-dims" style="margin:6px 0 4px">未载入</div>'
    + '<div id="rv-grid"></div>'
    + '<div class="tk-hint" id="rv-msg">负值与空白按 0 处理；同一时间点出现多行会相加。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="rv-run">上传</button>'
    + '<button class="btn sm" id="rv-csv">导出数据表</button></div>');

  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('形态',
      TK.field({
        key: 'style.mode', label: '叠法', type: 'select',
        options: [{ v: 'stream', t: '河流（基线在合计中点）' }, { v: 'stack', t: '堆叠面积（基线在 0）' }],
      }, S.style.mode)
      + TK.field({
        key: 'style.curve', label: '笔触', type: 'select',
        options: [{ v: 'fold', t: '折纸（段间直线、折角分明）' }, { v: 'smooth', t: '平滑（单调三次插值）' }],
      }, S.style.curve)
      + TK.field({ key: 'style.crease', label: '画折痕竖线', type: 'switch',
        tip: '只对折纸笔触有效；关掉就是纯色带。' }, S.style.crease)
      + TK.field({ key: 'style.creaseWidth', label: '折痕宽度', type: 'range', min: 0.2, max: 3, step: 0.1 }, S.style.creaseWidth)
      + TK.field({ key: 'style.edge', label: '色带描边', type: 'switch' }, S.style.edge)
      + TK.field({ key: 'style.edgeWidth', label: '描边宽度', type: 'range', min: 0, max: 2, step: 0.1 }, S.style.edgeWidth)
      + TK.field({ key: 'style.showValue', label: '带内写数值', type: 'switch' }, S.style.showValue)
      + TK.field({ key: 'style.valueSize', label: '带内字号', type: 'range', min: 6, max: 12, step: 0.5 }, S.style.valueSize))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(RVR.PALETTES).map((k) => ({ v: k, t: RVR.PALETTES[k].name })),
      }, S.style.palette)
      + '<div id="rv-colors" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 10px"><button class="btn sm" id="rv-random">随机变色</button></div>')
    + sec('坐标轴与文字',
      TK.field({ key: 'style.showX', label: '显示 X 轴标签', type: 'switch' }, S.style.showX)
      + TK.field({ key: 'style.showY', label: '显示 Y 轴', type: 'switch',
        tip: '河流模式下纵轴是累计偏移，本卡只画中线不标数字。' }, S.style.showY)
      + TK.field({ key: 'style.yTicks', label: '纵轴格数（堆叠模式）', type: 'range', min: 2, max: 10, step: 1 }, S.style.yTicks)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text', ph: '如 abundance' }, S.style.yTitle)
      + TK.field({ key: 'style.xTitle', label: 'X 轴标题', type: 'text', ph: '如 time' }, S.style.xTitle)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.xLabelSize', label: 'X 标签字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.xLabelSize)
      + TK.field({ key: 'style.axisColor', label: '轴与文字颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.showGrid', label: '横向网格', type: 'switch' }, S.style.showGrid))
    + sec('标题与图例',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({
        key: 'style.legendPos', label: '图例位置', type: 'select',
        options: [{ v: 'right', t: '右侧竖排' }, { v: 'bottom', t: '底部横排' }, { v: 'none', t: '不显示' }],
      }, S.style.legendPos)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 480 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="rv-preset">参数复原</button>'
    + '<button class="btn sm primary" id="rv-save">参数保存</button></div>');

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>为什么叫折纸</b>：时间点是离散的，两段之间<b>用直线连</b>（不是样条），转折处出现硬折角，'
      + '整张图像一张折过的纸。想要柔和曲线可切「平滑」，但那是插值出来的<b>假连续</b>——'
      + '只在数据点上有观测，别拿曲线上的中间值当结论。</p>'
    + '<p><b>河流与堆叠的区别</b>：堆叠面积基线在 0，色带高度可直接读数值；河流模式把基线移到「各时间点合计的中点」，'
      + '上下对称铺开，看的是<b>此消彼长</b>的相对形状，<b>纵轴数字不可直接读</b>（那是累计偏移）——'
      + '所以河流模式下本卡只画中线、不标刻度。要看具体数值请切「堆叠面积」或打开「带内写数值」。</p>'
    + '<p><b>数值口径</b>：负值与空白按 0 处理（河流图不接受负值，硬塞会把带子翻过来）；'
      + '同一时间点同名行会相加；每列合计与总合计都写在导出的 CSV 里。</p>'
    + '<p><b>读图边界</b>：① 河流图适合"谁在涨谁在跌"，不适合读绝对量；'
      + '② 色带顺序按列顺序，不是按大小，想看排序请先在表里排好列；'
      + '③ 分类太多（>12）时窄带会挤成发丝，建议合并小类或改用堆叠模式。</p>'
    + '</div>');

  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:60px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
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
    const el = view.querySelector('#rv-grid');
    const dims = view.querySelector('#rv-dims');
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    if (el) el.innerHTML = gridOf(S.t1);
  }

  function renderColorRows() {
    const box = view.querySelector('#rv-colors');
    if (!box) return;
    if (!S.data || !S.data.cats.length) {
      box.innerHTML = '<div class="tk-hint">载入数据后，这里按分类逐个给取色器。</div>';
      return;
    }
    const pal = RVR.PALETTES[S.style.palette] || RVR.PALETTES.original;
    box.innerHTML = S.data.cats.map((c, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:2px 0">'
      + '<label style="margin:0;font-size:11px">' + TK.esc(c) + '</label>'
      + '<input type="color" data-ci="' + i + '" value="'
      + ((S.style.colors && S.style.colors[i]) || pal.colors[i % pal.colors.length]) + '" '
      + 'style="width:52px;height:22px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff"></div>').join('');
    box.querySelectorAll('input[data-ci]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[+el.dataset.ci] = el.value;
        paint();
      });
    });
  }

  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = RVR.parse(S.t1);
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
      ui.setPlot(RVR.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const modeName = S.style.mode === 'stack' ? '堆叠面积' : '河流';
    const curveName = S.style.curve === 'smooth' ? '平滑' : '折纸直线';
    const peak = d.totals.indexOf(Math.max.apply(null, d.totals));
    const low = d.totals.indexOf(Math.min.apply(null, d.totals));
    ui.setChips('<span class="chip ok">时间点 <b>' + d.nX + '</b></span>'
      + '<span class="chip">分类 <b>' + d.nCats + '</b></span>'
      + '<span class="chip">总合计 <b>' + d.grand + '</b></span>'
      + '<span class="chip">单点最大 <b>' + d.maxTotal + '</b></span>'
      + '<span class="chip">形态 <b>' + modeName + '</b></span>'
      + '<span class="chip">笔触 <b>' + curveName + '</b></span>');
    ui.setStatus(d.nX + ' 个时间点 × ' + d.nCats + ' 个分类，总合计 ' + d.grand + '。'
      + '合计最高的是 ' + d.xs[peak] + '（' + d.totals[peak] + '）、最低 ' + d.xs[low] + '（' + d.totals[low] + '）。'
      + (S.style.mode === 'stack'
        ? '堆叠模式：基线在 0，色带高度可直接读数，纵轴到 ' + d.geo.yMax + '。'
        : '河流模式：基线在合计中点，上下对称，纵轴只画中线（累计偏移不可直接读）。')
      + '用时 ' + ms + ' ms。');
  }

  function setTable(rows, label) {
    S.t1 = rows; S.label = label;
    const nameEl = view.querySelector('#rv-name');
    if (nameEl) nameEl.value = label;
    const msg = view.querySelector('#rv-msg');
    if (msg) {
      msg.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
        + Math.max(0, (rows[0] || []).length) + ' 列。';
    }
    renderGrid();
    run();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/rvr/demo_data.json')).json();
      setTable(d.rows, '示例数据（5 个时间点 × 10 个分类）');
      const msg = view.querySelector('#rv-msg');
      if (msg) msg.innerHTML = '示例与卡片同源：day01–day05 × A1–A10。day04 合计只有 324（其余都在 515–2720），'
        + '所以河流在这一天收成一个细腰——这是数据本身的样子，不是画错。';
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

  view.querySelector('#rv-pick').addEventListener('click', () => view.querySelector('#rv-drop').click());
  view.querySelector('#rv-demo').addEventListener('click', loadDemo);
  view.querySelector('#rv-run').addEventListener('click', run);
  view.querySelector('#rv-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(RVR.toCsv(S.data), 'river_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#rv-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 170);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    S.style.colors = (S.data ? S.data.cats : []).map(rnd);
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已随机换色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#rv-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#rv-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.river.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#rv-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => {
    paint();
    if (S.data) renderColorRows();
  });

  ui.onExport(() => 'river_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.river.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
