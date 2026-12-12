/* 玉块图页面
 *
 * 版式对齐平台卡片：三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图分五组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 */
Pages.tool_jade_arc = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, JAR.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '玉块图',
    sub: '一行一个环：从 12 点方向起顺时针各扫一段，弧长按数值线性铺开',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">两列：第 1 列类别名，第 2 列数值；'
    + '第一条数据画最外圈。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">空类别或数值不是数字的行会被跳过并报数。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ds-run">上传</button>'
    + '<button class="btn sm" id="ds-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置（五组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({ key: 'style.labelShow', label: '显示标签', type: 'switch' }, S.style.labelShow)
      + TK.field({ key: 'style.labelRatio', label: '字号（相对环厚）', type: 'range', min: 0.4, max: 2, step: 0.02,
        tip: '字号 = 环厚 × 该倍数；截图量得 21/25 ≈ 0.85，默认 0.86。' }, S.style.labelRatio)
      + TK.field({ key: 'style.showName', label: '显示类别名', type: 'switch' }, S.style.showName)
      + TK.field({ key: 'style.showN', label: '显示 n=数值', type: 'switch' }, S.style.showN)
      + TK.field({ key: 'style.showPct', label: '显示百分比', type: 'switch' }, S.style.showPct)
      + TK.field({ key: 'style.pctDigits', label: '百分比小数位', type: 'range', min: 0, max: 3, step: 1 }, S.style.pctDigits)
      + TK.field({ key: 'style.labelGap', label: '标签与弧端的距离', type: 'range', min: 0, max: 0.4, step: 0.01,
        tip: '相对最外环半径；截图约 0.10。' }, S.style.labelGap)
      + TK.field({ key: 'style.labelColorFromRing', label: '标签用环色', type: 'switch',
        tip: '关掉后用固定的文字色（下一个参数）。' }, S.style.labelColorFromRing)
      + TK.field({ key: 'style.labelColor', label: '标签颜色', type: 'color' }, S.style.labelColor))

    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 28, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))

    + sec('图形设置',
      TK.field({ key: 'style.startDeg', label: '起始角度（度）', type: 'range', min: -180, max: 180, step: 1,
        tip: '0 = 12 点方向；截图第一条弧就从这里起。' }, S.style.startDeg)
      + TK.field({ key: 'style.clockwise', label: '顺时针', type: 'switch' }, S.style.clockwise)
      + TK.field({
        key: 'style.sweepMode', label: '弧长口径', type: 'select',
        options: [{ v: 'value', t: '按数值线性（原图）' }, { v: 'share', t: '按占合计的比例' }],
        tip: '原图是「数值 × 固定比例」；切成「占比」后六条弧合计 360°，读法与饼图一致但与原图不符。',
      }, S.style.sweepMode)
      + TK.field({ key: 'style.maxSweep', label: '最大值扫过的角度', type: 'range', min: 30, max: 360, step: 1,
        tip: '只在「按数值线性」下生效；截图 76 → 256°（3.4°/单位）。' }, S.style.maxSweep)
      + TK.field({ key: 'style.ringThick', label: '环厚（相对半径）', type: 'range', min: 0.03, max: 0.25, step: 0.002,
        tip: '截图 25/265.5 = 0.094。' }, S.style.ringThick)
      + TK.field({ key: 'style.ringGap', label: '环间白缝（相对半径）', type: 'range', min: 0, max: 0.15, step: 0.002,
        tip: '截图 13.7/265.5 = 0.052。' }, S.style.ringGap)
      + TK.field({
        key: 'style.arcCap', label: '弧端形状', type: 'select',
        options: [{ v: 'round', t: '圆头（原图）' }, { v: 'butt', t: '平头' }],
      }, S.style.arcCap)
      + TK.field({ key: 'style.opacity', label: '不透明度', type: 'range', min: 0.3, max: 1, step: 0.05 }, S.style.opacity))

    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(JAR.PALETTE_NAMES).map((k) => ({ v: k, t: JAR.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="gc-rows" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 2px"><button class="btn sm" id="gc-random">随机变色</button>'
      + '<button class="btn sm" id="gc-clear">恢复方案色</button></div>')

    + sec('图形大小',
      TK.field({ key: 'style.width', label: '画布宽', type: 'range', min: 320, max: 1200, step: 10 }, S.style.width)
      + TK.field({ key: 'style.height', label: '画布高', type: 'range', min: 320, max: 1200, step: 10 }, S.style.height)
      + TK.field({ key: 'style.scale', label: '整体缩放', type: 'range', min: 0.5, max: 1.8, step: 0.05 }, S.style.scale)
      + TK.field({ key: 'style.offsetX', label: '左右位移', type: 'range', min: -80, max: 80, step: 2 }, S.style.offsetX)
      + TK.field({ key: 'style.offsetY', label: '上下位移', type: 'range', min: -80, max: 80, step: 2 }, S.style.offsetY)
      + '<div class="tk-row" style="margin-top:8px">'
      + '<button class="btn sm" id="ds-preset">参数复原</button>'
      + '<button class="btn sm primary" id="ds-save">参数保存</button></div>'));

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这是什么图</b>：一行数据一个环，最外圈是第一条。所有环从 12 点方向起同时出发、'
      + '顺时针各扫一段，<b>弧长与数值成正比</b>；越靠里环的半径越小，所以同样的角度看上去更短 —— '
      + '这是这张图最容易被误读的地方，比长短要读<b>角度</b>。</p>'
    + '<p><b>弧长不是占比</b>：截图里 A 占 27.2%，但它的弧扫了 256°，而不是 27.2%×360=98°。'
      + '六条弧实测跨度 256 / 198.6 / 178.4 / 134.3 / 93 / 76 度，与数值 76/59/53/40/28/23 '
      + '拟合得「跨度 = 3.40×值 − 2.1」（逐条误差 &lt;1°），是一条 3.4°/单位 的线性标尺。'
      + '所以标签里的百分比只说明「占合计的份额」，弧长说明「绝对值的大小」，两者别混着读。'
      + '想改成真正的占比读法，把「弧长口径」切到「按占合计的比例」。</p>'
    + '<p><b>端帽补偿</b>：圆头端帽会各多出半个环厚的切向长度（换算成角度就是 环厚/半径 弧度）。'
      + '截图里「看得见的跨度」才是与数值成正比的那段，所以画路径时先扣掉两个端帽 —— '
      + '内圈半径小，这一扣能差二十几度，不扣的话最内圈会明显偏长。</p>'
    + '<p><b>几何（实测）</b>：最外环外径 265.5、环厚 25（0.094R）、环间白缝 13.7（0.052R）、'
      + '节距 38.7；六环中径 253.5 / 214.5 / 175.5 / 137 / 99 / 60。标签字号 ≈ 环厚 × 0.85。</p>'
    + '<p><b>标签</b>：右对齐写在每个环的起点左侧、垂直居中于本环，颜色跟随环色；'
      + '格式「类别 (n=数值,百分比%)」，三段可分别开关。</p>'
    + '<p><b>配色</b>：Tableau 10 实测值 #E25659 / #77B8B4 / #58A24D / #F28F27 / #EFCA46 / #4E7AA9。</p>'
    + '<p><b>读图提醒</b>：① 环多时越靠里的环越短，别拿内圈去跟外圈比弧长；'
      + '② 百分比是份额、弧长是绝对值，两者在这张图里不是一回事；'
      + '③ 类别多于 6~8 个时环会挤在一起，建议先合并或改画跑道图。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:110px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 6);
    const nRow = Math.min(rows.length - 1, 10);
    let h = '<div style="max-height:200px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, j === 1 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 10 行。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#ds-grid');
    const dims = view.querySelector('#ds-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 逐条取色 ---------------- */
  function pal() { return JAR.PALETTES[S.style.palette] || JAR.PALETTES.original; }
  function colorRows() {
    const box = view.querySelector('#gc-rows');
    if (!box) return;
    if (!S.data) { box.innerHTML = '<div class="tk-hint">载入数据后，这里按类别逐个给取色器。</div>'; return; }
    const p = pal();
    let h = '<div class="tk-hint" style="margin:2px 0">每条弧的颜色（由外到内）</div>';
    S.data.items.forEach((it, i) => {
      const val = (S.style.colors && S.style.colors[i]) || p[i % p.length];
      h += '<div class="tk-field" style="display:flex;align-items:center;justify-content:space-between;'
        + 'gap:8px;margin:3px 0"><label style="margin:0;font-size:12px">' + TK.esc(it.name) + '（'
        + JAR.fmtVal(it.value) + '，' + it.pct.toFixed(1) + '%）：</label>'
        + '<input type="color" data-i="' + i + '" value="' + val + '" '
        + 'style="width:56px;height:24px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff">'
        + '</div>';
    });
    box.innerHTML = h;
    box.querySelectorAll('input[type=color]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[+el.dataset.i] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = JAR.parse(S.t1);
      if (S.data.empty) throw new Error('表格里没有可用的行（两列：类别 / 数值）');
      S.style.colors = S.style.colors && S.style.colors.length ? S.style.colors : pal().slice();
      paint();
      colorRows();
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
      ui.setPlot(JAR.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const lay = JAR.layout(d, S.style);
    const top = d.items.reduce((a, b) => (b.value > a.value ? b : a), d.items[0]);
    ui.setChips('<span class="chip ok">类别 <b>' + d.n + '</b></span>'
      + '<span class="chip">合计 <b>' + JAR.fmtVal(d.total) + '</b></span>'
      + '<span class="chip">最大值 <b>' + JAR.fmtVal(top.value) + '</b></span>'
      + '<span class="chip">扫角 <b>' + lay[0].sweep.toFixed(0) + '°</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.n + ' 条弧，由外到内按数据顺序排；合计 ' + JAR.fmtVal(d.total)
      + '，最大的是 ' + top.name + '（' + JAR.fmtVal(top.value) + '，占 ' + top.pct.toFixed(1) + '%）。'
      + '弧长按' + (S.style.sweepMode === 'share' ? '占合计的比例' : '数值 × 固定比例（最大值扫 '
        + S.style.maxSweep + '°）') + '铺开，所以弧长看绝对值、标签里的百分比看份额，两者不是一回事。'
      + '用时 ' + ms + ' ms。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#ds-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#ds-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, (rows[0] || []).length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/jadearc/demo_data.json')).json();
      setT1(d.rows, '示例数据（6 类）');
      view.querySelector('#ds-msg').innerHTML = '示例照截图数据面板抄录：A 76 / B 59 / C 53 / D 40 / E 28 / F 23，'
        + '合计 279，百分比 27.2/21.1/19.0/14.3/10.0/8.2 与图上标签逐项一致。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      setT1(rows, file.name);
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#ds-pick').addEventListener('click', () => view.querySelector('#dsd-drop').click());
  view.querySelector('#ds-demo').addEventListener('click', loadDemo);
  view.querySelector('#ds-run').addEventListener('click', run);
  view.querySelector('#ds-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(JAR.toCsv(S.data), 'jade_arc_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gc-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 60 + Math.round(Math.random() * 170);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    if (S.data) {
      S.style.colors = S.data.items.map(rnd);
      colorRows();
      paint();
      Tools.toast('已随机换色');
    }
  });
  view.querySelector('#gc-clear').addEventListener('click', () => {
    S.style.colors = pal().slice();
    colorRows();
    if (S.data) paint();
    Tools.toast('已回到方案色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ds-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    colorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ds-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.jade_arc.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#dsd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => {
    paint();
    if (S.data) colorRows();
  });

  ui.onExport(() => 'jade_arc_' + Tools.stamp());

  (async function init() {
    try {
      const saved = localStorage.getItem('kunai.jade_arc.style');
      if (saved) { S.style = Object.assign({}, JAR.DEFAULT_STYLE, JSON.parse(saved)); syncDom(); }
    } catch (e) { /* 忽略 */ }
    await loadDemo();
  })();
};

/* 目录里这张卡的 tool 名是「jadearc」，页面按文件名注册成了 tool_jade_arc，补一条别名免得回落到后端表单 */
Pages.tool_jadearc = Pages.tool_jade_arc;
