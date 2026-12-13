/* 复合柱状图页面
 *
 * 版式对齐平台卡片：四个页签「参数选择 / 上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图分五组：图形颜色 / 图表设置 / 标题设置 / 坐标轴设置 / 图形大小。
 */
Pages.tool_composite_bar = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, CMP.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '复合柱状图',
    sub: '外圈环状柱看「同一时间各器官」，中心直角柱看「各时间的总体水平与趋势」',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    '<div class="wsec-b" style="padding-top:4px">'
    + TK.field({
      key: 'style.errType', label: '误差棒计算', type: 'select',
      options: [{ v: 'sd', t: '标准差（sd）' }, { v: 'se', t: '标准误差（se = sd/√n）' }],
      tip: '截图里的误差棒半长实测 = ±sd（1W：sd=2278 → 67px；换成 se 只剩 21px）。',
    }, S.style.errType)
    + TK.field({ key: 'style.dotShow', label: '画出每个观测点', type: 'switch',
      tip: '关闭后只留柱与误差棒。' }, S.style.dotShow)
    + TK.field({ key: 'style.arrowShow', label: '画趋势箭头', type: 'switch',
      tip: '相邻两组之间一支粗箭头，指向数值更高的一组；升用绿、降用红。' }, S.style.arrowShow)
    + '<div class="tk-hint" style="margin-top:8px">中心图每个柱 = 该组<b>全部重复观测</b>的均值，'
      + '误差棒按上面选的 sd / se 算；外圈每片花瓣 = 该「分组 + 小分组」的均值。'
      + '两套均值口径不同：柱是整组合并，花瓣是逐格。</div>'
    + '</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">固定三列：第 1 列分组（1W/4W/8W…），'
    + '第 2 列小分组（器官名），第 3 列数值；同一「分组 + 小分组」多行＝重复观测。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">空分类或数值不是数字的行会被跳过并报数。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ds-run">上传</button>'
    + '<button class="btn sm" id="ds-csv">导出汇总表</button></div>');

  /* ---------------- 页签 3：图形设置（五组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(CMP.PALETTE_NAMES).map((k) => ({ v: k, t: CMP.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="gc-rows" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 2px"><button class="btn sm" id="gc-random">随机变色</button>'
      + '<button class="btn sm" id="gc-clear">恢复方案色</button></div>'
      + TK.field({ key: 'style.barAlpha', label: '柱填充透明度', type: 'range', min: 0.3, max: 1, step: 0.05,
        tip: '截图实测 0.8：底色 #A9BCF5 以 0.8 压白正好是 (186,201,247)。' }, S.style.barAlpha))

    + sec('图表设置',
      TK.field({ key: 'style.petalWidth', label: '花瓣宽度（占格子比例）', type: 'range', min: 0.4, max: 1, step: 0.01,
        tip: '每格 10°，截图花瓣约占 7.3°，即 0.73。' }, S.style.petalWidth)
      + TK.field({ key: 'style.blockGap', label: '分组之间的空隙（度）', type: 'range', min: 0, max: 60, step: 1,
        tip: '截图三块各 100°、块间各 20°，合计 360°。' }, S.style.blockGap)
      + TK.field({ key: 'style.startDeg', label: '起始角度（度）', type: 'range', min: 0, max: 360, step: 5,
        tip: '0 = 12 点方向；截图第一片（1W_brain）就从这里开始。' }, S.style.startDeg)
      + TK.field({ key: 'style.petalStrokeW', label: '花瓣白缝宽', type: 'range', min: 0, max: 3, step: 0.1 }, S.style.petalStrokeW)
      + TK.field({ key: 'style.centerShow', label: '画中心直角柱', type: 'switch' }, S.style.centerShow)
      + TK.field({ key: 'style.errW', label: '误差棒粗细', type: 'range', min: 0.5, max: 3, step: 0.1 }, S.style.errW)
      + TK.field({ key: 'style.errCapW', label: '误差棒端帽半宽', type: 'range', min: 0.05, max: 0.6, step: 0.01,
        tip: '相对柱宽；截图约 0.14。' }, S.style.errCapW)
      + TK.field({ key: 'style.dotR', label: '散点半径', type: 'range', min: 1.5, max: 6, step: 0.1 }, S.style.dotR)
      + TK.field({ key: 'style.arrowW', label: '箭头线宽', type: 'range', min: 1, max: 12, step: 0.5 }, S.style.arrowW)
      + TK.field({ key: 'style.arrowHead', label: '箭头大小', type: 'range', min: 4, max: 24, step: 1 }, S.style.arrowHead)
      + TK.field({
        key: 'style.arrowMode', label: '箭头画法', type: 'select',
        options: [{ v: 'line', t: '连成一条折线（原图样式）' }, { v: 'seg', t: '每段一支箭头' }],
      }, S.style.arrowMode)
      + TK.field({ key: 'style.riseColor', label: '上升箭头色', type: 'color' }, S.style.riseColor)
      + TK.field({ key: 'style.fallColor', label: '下降箭头色', type: 'color' }, S.style.fallColor))

    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))

    + sec('坐标轴设置',
      TK.field({ key: 'style.yTitle', label: '竖轴标题', type: 'text', ph: '如 Number' }, S.style.yTitle)
      + TK.field({ key: 'style.yTitleSize', label: '竖轴标题字号', type: 'range', min: 8, max: 20, step: 0.5 }, S.style.yTitleSize)
      + TK.field({ key: 'style.axisTextSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.axisTextSize)
      + TK.field({ key: 'style.axisTextAngle', label: '刻度文字角度', type: 'range', min: 0, max: 60, step: 5,
        tip: '截图里刻度是斜 45° 的；0 表示水平，读起来更清楚。' }, S.style.axisTextAngle)
      + TK.field({ key: 'style.gridShow', label: '横向网格线', type: 'switch' }, S.style.gridShow)
      + TK.field({ key: 'style.axisMax', label: '外圈轴顶（手填）', type: 'number', num: true, step: 100, min: 0,
        tip: '留空自动：最大均值向上取到 500 的整数倍（8585 → 9000）。' }, S.style.axisMax == null ? '' : S.style.axisMax)
      + TK.field({ key: 'style.centerAxisMax', label: '中心图轴顶（手填）', type: 'number', num: true, step: 500, min: 0,
        tip: '留空自动：最大观测值向上取到刻度整数倍（9863 → 10,000）。' }, S.style.centerAxisMax == null ? '' : S.style.centerAxisMax)
      + TK.field({ key: 'style.centerAxisStep', label: '中心图刻度步长', type: 'number', num: true, step: 500, min: 0,
        tip: '留空自动（本例 2,000，共 6 道）。' }, S.style.centerAxisStep == null ? '' : S.style.centerAxisStep))

    + sec('图形大小',
      TK.field({ key: 'style.width', label: '画布宽', type: 'range', min: 420, max: 1400, step: 10 }, S.style.width)
      + TK.field({ key: 'style.height', label: '画布高', type: 'range', min: 420, max: 1400, step: 10 }, S.style.height)
      + TK.field({ key: 'style.scale', label: '整体缩放', type: 'range', min: 0.5, max: 1.8, step: 0.05 }, S.style.scale)
      + TK.field({ key: 'style.offsetY', label: '上下位移', type: 'range', min: -80, max: 80, step: 2 }, S.style.offsetY)
      + '<div class="tk-row" style="margin-top:8px">'
      + '<button class="btn sm" id="ds-preset">参数复原</button>'
      + '<button class="btn sm primary" id="ds-save">参数保存</button></div>'));

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>一张图两套坐标系</b>：外圈是极坐标的<b>环状柱</b>（每片花瓣 = 一个「时间 + 器官」，'
      + '瓣长 = 该格均值）；中心是直角坐标的<b>普通柱</b>（每根柱 = 一个时间的总体均值），'
      + '柱上叠了所有重复观测的散点、均值 ± 误差棒，相邻两组之间用粗箭头标升 / 降。</p>'
    + '<p><b>为什么这么配</b>：外圈回答「同一时间点里，哪个器官高、哪个低」（30 片一起扫，'
      + '组内可比）；中心回答「随时间的总体水平是升还是降」。两块共用一套颜色，'
      + '所以外圈的蓝块和中心的第一根柱是同一个分组。</p>'
    + '<p><b>刻度是量出来的</b>：花瓣内圈 r=156.4px、最长瓣 293px，用 30 个 (均值, 瓣尖半径) '
      + '做线性拟合得 r = 156.4 + 0.01583×值（相关 0.9998）—— 说明极轴<b>从 0 起于内圈</b>，'
      + '轴顶约 9000（取整齐值）。中心图竖线位置与误差棒半长反解得 y = 510.5 − 0.01471×值，'
      + '且误差棒正是 ±sd（1W 的 sd=2278 → 67px，与实测一致；换 se 只有 21px）。</p>'
    + '<p><b>花瓣的排法</b>：三组各占 100°（10 片 × 10°），块与块之间留 20° 空隙，'
      + '第一片从 12 点方向开始 —— 这条是从截图里三块的位置反推的，不是按 360/30 均分。</p>'
    + '<p><b>花瓣上的字</b>：值在瓣内、名字在瓣外（截图如此），左边半圈会自动翻 180° 保持不倒字；'
      + '两者永远是「名字在外、数值在内」，只是读的方向相反。</p>'
    + '<p><b>两处与截图不同</b>：① 截图中心那张小图整体偏右（ggplot 的坐标轴留白），'
      + '本卡把「轴标题 + 刻度 + 面板」整块居中；② 截图 4W 处还有一支淡棕色向左的箭头，'
      + '是模板叠加的半透明装饰，本卡不画 —— 箭头只按「指向更高的一组」来标方向。</p>'
    + '<p><b>读图提醒</b>：① 花瓣长度是<b>径向跨度</b>，别看弧长（外圈同样的角度弧长更长）；'
      + '② 中心柱高是整组均值，不是花瓣均值之和；③ 箭头只表示两组之间谁高，'
      + '不代表做过多重比较检验，也不等于差异显著。</p>'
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
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, j === 2 && typeof v === 'number')).join('') + '</tr>';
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

  /* ---------------- 逐组取色 ---------------- */
  function pal() { return CMP.PALETTES[S.style.palette] || CMP.PALETTES.original; }
  function colorRows() {
    const box = view.querySelector('#gc-rows');
    if (!box) return;
    if (!S.data) { box.innerHTML = '<div class="tk-hint">载入数据后，这里按分组逐个给取色器。</div>'; return; }
    const p = pal();
    let h = '<div class="tk-hint" style="margin:2px 0">分组色（外圈花瓣与中心柱共用）</div>';
    S.data.groups.forEach((g, i) => {
      const val = (S.style.colors && S.style.colors[i]) || p[i % p.length];
      h += '<div class="tk-field" style="display:flex;align-items:center;justify-content:space-between;'
        + 'gap:8px;margin:3px 0"><label style="margin:0;font-size:12px">' + TK.esc(g.name) + '（n='
        + g.n + '，均值 ' + CMP.fmtVal(g.mean) + '）：</label>'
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
      S.data = CMP.parse(S.t1);
      if (S.data.empty) throw new Error('表格里没有可用的行（三列：分组 / 小分组 / 数值）');
      /* 配色没被手动改过时，跟着方案走 */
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
      ui.setPlot(CMP.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const ra = CMP.ringAxis(d, S.style);
    const ca = CMP.centerAxis(d, S.style);
    const top = d.groups.slice().sort((a, b) => b.mean - a.mean)[0];
    const hi = d.groups.reduce((a, b) => (b.mean > a.mean ? b : a), d.groups[0]);
    const lo = d.groups.reduce((a, b) => (b.mean < a.mean ? b : a), d.groups[0]);
    ui.setChips('<span class="chip ok">分组 <b>' + d.nGroup + '</b></span>'
      + '<span class="chip">花瓣 <b>' + d.nCell + '</b></span>'
      + '<span class="chip">观测 <b>' + d.nObs + '</b></span>'
      + '<span class="chip">外圈轴顶 <b>' + ra.axisMax + '</b></span>'
      + '<span class="chip">中心轴顶 <b>' + ca.axisMax + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nGroup + ' 组 × 共 ' + d.nCell + ' 片花瓣（每片 = 一组一器官的均值），中心 '
      + d.nGroup + ' 根柱（柱高 = 整组 ' + d.nObs / d.nGroup + ' 次观测的均值）。'
      + '均值最高的是 ' + hi.name + '（' + CMP.fmtVal(hi.mean) + '），最低 ' + lo.name
      + '（' + CMP.fmtVal(lo.mean) + '），差 ' + CMP.fmtVal(hi.mean - lo.mean) + '。'
      + '误差棒 = ±' + (S.style.errType === 'se' ? 'se' : 'sd') + '。用时 ' + ms + ' ms。');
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
      const d = await (await fetch('/static/tools/compositebar/demo_data.json')).json();
      setT1(d.rows, '示例数据（3 时间 × 10 器官 × 4 重复）');
      view.querySelector('#ds-msg').innerHTML = '示例照 data/charts/bar/复合柱状图.xlsx 原样抄录：'
        + '120 行、30 个「时间+器官」格，每格 4 次重复；拼出来与截图逐项一致。';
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
    Tools.download(CMP.toCsv(S.data), 'composite_bar_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gc-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 120 + Math.round(Math.random() * 120);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    if (S.data) {
      S.style.colors = S.data.groups.map(rnd);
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
      localStorage.setItem('kunai.composite_bar.style', JSON.stringify(S.style));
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

  ui.onExport(() => 'composite_bar_' + Tools.stamp());

  (async function init() {
    try {
      const saved = localStorage.getItem('kunai.composite_bar.style');
      if (saved) { S.style = Object.assign({}, CMP.DEFAULT_STYLE, JSON.parse(saved)); syncDom(); }
    } catch (e) { /* 忽略 */ }
    await loadDemo();
  })();
};

/* 目录里这张卡的 tool 名是「compositebar」，页面按文件名注册成了 tool_composite_bar，补一条别名免得回落到后端表单 */
Pages.tool_compositebar = Pages.tool_composite_bar;
