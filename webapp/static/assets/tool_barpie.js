/* 复合柱饼图页面（科研作图 → 基础分析 / 柱状）
 *
 * 一根柱回答两件事：柱高＝该类合计（可比），柱顶饼＝该类构成（不可比绝对量）。
 */
Pages.tool_barpie = function (view, it) {
  const S = {
    t1: null, data: null, label: '',
    style: Object.assign({}, BPI.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '复合柱饼图',
    sub: '柱看总量、饼看构成：饼一律等大，别拿饼的面积去比两类的大小',
  });

  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="bp-name" class="tk-input" readonly placeholder="请输入内容"'
    + ' style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0">'
    + '<button class="btn sm primary" id="bp-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="bp-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="bp-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第 1 列类别（年龄段），其余每列一个成分（病原）。</span></div>'
    + '<div class="tk-hint" id="bp-dims" style="margin:6px 0 4px">未载入</div>'
    + '<div id="bp-grid"></div>'
    + '<div class="tk-hint" id="bp-msg">数值 ≤ 0 的成分不进饼；整行为空或全非正数会跳过。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="bp-run">上传</button>'
    + '<button class="btn sm" id="bp-csv">导出数据表</button></div>');

  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('柱与饼',
      TK.field({ key: 'style.barWidth', label: '柱宽', type: 'range', min: 0.2, max: 0.9, step: 0.02 }, S.style.barWidth)
      + TK.field({
        key: 'style.pieSize', label: '饼大小', type: 'select',
        options: [{ v: 'fixed', t: '等大（推荐）' }, { v: 'total', t: '按合计放大' }],
      }, S.style.pieSize)
      + TK.field({ key: 'style.pieR', label: '饼半径（等大模式）', type: 'range', min: 8, max: 46, step: 1 }, S.style.pieR)
      + TK.field({ key: 'style.pieRatio', label: '最大饼半径（按合计）', type: 'range', min: 0.1, max: 0.5, step: 0.02 }, S.style.pieRatio)
      + TK.field({ key: 'style.pieGap', label: '饼与柱顶距离', type: 'range', min: 4, max: 60, step: 2 }, S.style.pieGap)
      + TK.field({ key: 'style.pieEdgeW', label: '饼块白边', type: 'range', min: 0, max: 3, step: 0.2 }, S.style.pieEdgeW)
      + TK.field({ key: 'style.showPiePct', label: '饼内写百分比', type: 'switch' }, S.style.showPiePct)
      + TK.field({ key: 'style.showTotal', label: '柱顶写合计', type: 'switch' }, S.style.showTotal)
      + TK.field({ key: 'style.totalSize', label: '合计字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.totalSize))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(BPI.PALETTES).map((k) => ({ v: k, t: BPI.PALETTES[k].name })),
      }, S.style.palette)
      + '<div id="bp-colors" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 10px"><button class="btn sm" id="bp-random">随机变色</button></div>')
    + sec('坐标轴与文字',
      TK.field({ key: 'style.yMax', label: 'Y 轴上限', type: 'number', num: true, step: 20, min: 0,
        tip: '留空＝按最高柱自动取整档。' }, S.style.yMax)
      + TK.field({ key: 'style.yTicks', label: '纵轴格数', type: 'range', min: 2, max: 10, step: 1 }, S.style.yTicks)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text', ph: '如 cases' }, S.style.yTitle)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.xLabelSize', label: 'X 标签字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.xLabelSize)
      + TK.field({ key: 'style.xLabelRotate', label: 'X 标签角度', type: 'range', min: 0, max: 90, step: 15 }, S.style.xLabelRotate)
      + TK.field({ key: 'style.axisColor', label: '轴与文字颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.showGrid', label: '横向网格', type: 'switch' }, S.style.showGrid))
    + sec('标题与图例',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 480 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 340 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="bp-preset">参数复原</button>'
    + '<button class="btn sm primary" id="bp-save">参数保存</button></div>');

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>一张图两个问题</b>：柱高＝该类合计（可比大小），柱顶饼＝该类构成（看比例）。'
      + '所以「哪个年龄段病例最多」看柱，「这个年龄段里哪种病原占大头」看饼。</p>'
    + '<p><b>饼默认等大</b>：等大饼的扇形角度才是纯粹的百分比，面积不掺total信息。'
      + '切到「按合计放大」后饼半径 ∝ √合计，能看出总量差异，但此时<b>角度与面积都带了两层信息</b>，'
      + '读者容易把面积当比例，慎用。</p>'
    + '<p><b>读图边界</b>：① 不要用饼的面积比两类的大小，要比就看柱；'
      + '② 饼内百分比只在扇形足够大时才写（≥22%），小扇形靠悬浮提示与导出 CSV；'
      + '③ 成分太多（>6）时饼会碎成发丝，建议先合并小类。</p>'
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
    const el = view.querySelector('#bp-grid');
    const dims = view.querySelector('#bp-dims');
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    if (el) el.innerHTML = gridOf(S.t1);
  }

  function renderColorRows() {
    const box = view.querySelector('#bp-colors');
    if (!box) return;
    if (!S.data || !S.data.segs.length) {
      box.innerHTML = '<div class="tk-hint">载入数据后，这里按成分逐个给取色器。</div>';
      return;
    }
    const pal = BPI.PALETTES[S.style.palette] || BPI.PALETTES.original;
    box.innerHTML = S.data.segs.map((s, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:3px 0">'
      + '<label style="margin:0;font-size:11px">' + TK.esc(s) + '</label>'
      + '<input type="color" data-si="' + i + '" value="'
      + ((S.style.colors && S.style.colors[i]) || pal.colors[i % pal.colors.length]) + '" '
      + 'style="width:56px;height:24px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff"></div>').join('');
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
      S.data = BPI.parse(S.t1);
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
      ui.setPlot(BPI.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const big = d.cells.slice().sort((a, b) => b.total - a.total)[0];
    const segSum = {};
    d.segs.forEach((s) => { segSum[s] = 0; });
    d.cells.forEach((c) => c.items.forEach((it) => { segSum[it.name] += it.v; }));
    const topSeg = Object.keys(segSum).sort((a, b) => segSum[b] - segSum[a])[0];
    ui.setChips('<span class="chip ok">类别 <b>' + d.nGroups + '</b></span>'
      + '<span class="chip">成分 <b>' + d.nSegs + '</b></span>'
      + '<span class="chip">总合计 <b>' + d.grand + '</b></span>'
      + '<span class="chip">最高柱 <b>' + big.total + '</b></span>'
      + '<span class="chip">饼 <b>' + (S.style.pieSize === 'total' ? '按合计' : '等大') + '</b></span>');
    ui.setStatus(d.nGroups + ' 个类别 × ' + d.nSegs + ' 个成分，总合计 ' + d.grand + '；最高的是 '
      + big.name + '（' + big.total + '）。全表占比最高的是 ' + topSeg + '（'
      + (segSum[topSeg] / d.grand * 100).toFixed(1) + '%）。柱高可比、饼只比构成，'
      + (S.style.pieSize === 'total' ? '当前饼按合计放大，注意面积里混了总量信息。' : '饼等大，角度就是百分比。')
      + '用时 ' + ms + ' ms。');
  }

  function setTable(rows, label) {
    S.t1 = rows; S.label = label;
    const nameEl = view.querySelector('#bp-name');
    if (nameEl) nameEl.value = label;
    const msg = view.querySelector('#bp-msg');
    if (msg) {
      msg.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
        + Math.max(0, (rows[0] || []).length) + ' 列。';
    }
    renderGrid();
    run();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/barpie/demo_data.json')).json();
      setTable(d.rows, '示例数据（5 个年龄段 × 5 种病原）');
      const msg = view.querySelector('#bp-msg');
      if (msg) msg.innerHTML = '示例与卡片同源：五个年龄段 × 甲流 / 乙流 / 鼻病毒 / 副流感 / 肺炎支原体。'
        + '60~80 那根柱最高（213），但它饼里占比最大的不是同一个病原 —— 这正是要用柱饼组合的原因。';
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

  view.querySelector('#bp-pick').addEventListener('click', () => view.querySelector('#bp-drop').click());
  view.querySelector('#bp-demo').addEventListener('click', loadDemo);
  view.querySelector('#bp-run').addEventListener('click', run);
  view.querySelector('#bp-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(BPI.toCsv(S.data), 'bar_pie_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#bp-random').addEventListener('click', () => {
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
  view.querySelector('#bp-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#bp-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.bar_pie.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#bp-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => {
    paint();
    if (S.data) renderColorRows();
  });

  ui.onExport(() => 'bar_pie_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.bar_pie.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
