/* 分组分面条形图 页面（数据作图 → 基础分析 → 分组分面条形图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片六组：图表设置 / 标题设置 / X 轴设置 / Y 轴设置 / 图例设置 / 图形大小。
 * 数据：A 列 y 轴坐标、B 列组内分组、后面每列一个 facet（一个 facet 一个小面板）。
 */
Pages.tool_facetbar = function (view, it) {
  const S = { t1: null, parsed: null, data: null, style: null };
  S.style = JSON.parse(JSON.stringify(FACETBAR.DEFAULT_STYLE));
  const ui = TK.shell(view, {
    title: it.name || '分组分面条形图',
    sub: '一个 facet 一个小面板，x 轴各自缩放、y 轴共用；组别决定颜色',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="fb-name">文件名</label>'
    + '<input id="fb-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="fb-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="fb-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="fb-drop" style="margin-top:8px">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">A 列 y 轴坐标（别重复）、B 列组内分组（文字）、'
    + '后面每多一列就多一个分组面板。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="fb-dims" style="margin:0"></span></div>'
    + '<div id="fb-grid"></div>'
    + '<div class="tk-hint" id="fb-msg">数值读不出来的格子留空（不报错）——'
    + '原卡里第 10、11 行就是空的，不是漏画。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="fb-run">上传</button>'
    + '<button class="btn sm" id="fb-csv">导出长表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.rowH', label: '行高', type: 'range', min: 6, max: 30, step: 0.5,
        tip: '一行占多少像素。原卡 22 行共 329px，即 14.95/行；行多了图会跟着变高。' }, S.style.rowH)
      + TK.field({ key: 'style.barRatio', label: '条高比例', type: 'range', min: 0.2, max: 0.98, step: 0.01,
        tip: '条高 ÷ 行高。原卡 11 / 14.95 = 0.737。' }, S.style.barRatio)
      + TK.field({ key: 'style.barAlpha', label: '条透明度', type: 'range', min: 0.2, max: 1, step: 0.05,
        tip: '组多、条又短的时候调低一点，免得几根条糊成一块。' }, S.style.barAlpha)
      + TK.field({ key: 'style.gridOn', label: '网格线', type: 'switch',
        tip: '原卡横网格打在<b>每行中心</b>（不是行边界），竖网格打在 x 刻度上，都是 #e6eaf3。' }, S.style.gridOn)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.panelStrokeW', label: '面板边框粗细', type: 'range', min: 0, max: 3, step: 0.5 }, S.style.panelStrokeW)
      + TK.field({ key: 'style.panelStroke', label: '面板边框颜色', type: 'color' }, S.style.panelStroke)
      + TK.field({ key: 'style.facetTitleOn', label: '面板标题条', type: 'switch',
        tip: '原卡是一条灰底 #cdcdcd 的小横条，压在面板顶上。' }, S.style.facetTitleOn)
      + TK.field({ key: 'style.facetTitleFill', label: '标题条底色', type: 'color' }, S.style.facetTitleFill)
      + TK.field({ key: 'style.facetTitleSize', label: '标题字号', type: 'range', min: 6, max: 18, step: 0.5,
        tip: '面板只有 61px 宽，字号超过 12 就容易被压字距。' }, S.style.facetTitleSize)
      + TK.field({ key: 'style.facetTitleBold', label: '标题加粗', type: 'switch' }, S.style.facetTitleBold)
      + TK.field({ key: 'style.facetTitleColor', label: '标题颜色', type: 'color' }, S.style.facetTitleColor))
    + sec('标题设置',
      TK.field({ key: 'style.titleOn', label: '显示图标题', type: 'switch',
        tip: '原卡没有图标题（它靠面板标题条说话），需要投稿时再加。' }, S.style.titleOn)
      + TK.field({ key: 'style.title', label: '标题文字', type: 'text', ph: '留空则不显示' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 32, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold))
    + sec('X 轴设置',
      TK.field({ key: 'style.axisMode', label: '刻度范围', type: 'select',
        tip: '原卡每个面板各自算上限（300/200/90/120/900…），量级差十倍的指标也能并排。'
          + '切「所有面板统一」后共用一个上界，方便直接比长短。',
        options: [{ v: 'auto', t: '各面板自动（原卡片）' }, { v: 'single', t: '所有面板统一' },
          { v: 'fixed', t: '逐面板锁死' }] }, S.style.axisMode)
      + TK.field({ key: 'style.axisMax', label: '统一上界', type: 'number', num: true, ph: '自动',
        tip: '只在「所有面板统一」时生效。' }, Array.isArray(S.style.axisMax) ? '' : S.style.axisMax)
      + '<div class="tk-row" style="gap:6px;margin:2px 0 8px">'
      + '<button class="btn sm" id="fb-lockmax">按当前值锁死各面板上限</button></div>'
      + '<div id="fb-maxlist" class="tk-hint" style="margin-bottom:8px"></div>'
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 18, step: 0.2 }, S.style.tickSize)
      + TK.field({ key: 'style.tickColor', label: '刻度颜色', type: 'color' }, S.style.tickColor)
      + TK.field({ key: 'style.tickRot', label: '刻度方向', type: 'select',
        tip: '原卡竖排（顺时针 90°），面板这么窄只有竖排塞得下 4 个数。',
        options: [{ v: '90', t: '竖排（原卡片）' }, { v: '0', t: '横排' }, { v: '-90', t: '竖排（反向）' }] }, String(S.style.tickRot))
      + TK.field({ key: 'style.tickLen', label: '刻度线长', type: 'range', min: 0, max: 8, step: 1 }, S.style.tickLen)
      + TK.field({ key: 'style.gridXOn', label: '竖向网格', type: 'switch' }, S.style.gridXOn))
    + sec('Y 轴设置',
      TK.field({ key: 'style.yTickSize', label: '标签字号', type: 'range', min: 6, max: 20, step: 0.5,
        tip: '原卡只在第一个面板左侧标一次，其余面板靠横网格对齐看。' }, S.style.yTickSize)
      + TK.field({ key: 'style.yTickColor', label: '标签颜色', type: 'color' }, S.style.yTickColor)
      + TK.field({ key: 'style.yMarkOn', label: '短刻度线', type: 'switch' }, S.style.yMarkOn)
      + TK.field({ key: 'style.yMarkLen', label: '刻度线长', type: 'range', min: 0, max: 10, step: 0.5 }, S.style.yMarkLen)
      + TK.field({ key: 'style.yMarkColor', label: '刻度线颜色', type: 'color' }, S.style.yMarkColor)
      + TK.field({ key: 'style.yLabelGap', label: '标签离轴距离', type: 'range', min: 0, max: 20, step: 1 }, S.style.yLabelGap))
    + sec('图例设置',
      TK.field({ key: 'style.legendOn', label: '显示图例', type: 'switch' }, S.style.legendOn)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 20, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.legendBold', label: '图例加粗', type: 'switch' }, S.style.legendBold)
      + TK.field({ key: 'style.legendSw', label: '色块边长', type: 'range', min: 6, max: 24, step: 1 }, S.style.legendSw)
      + TK.field({ key: 'style.legendGapY', label: '行距', type: 'range', min: 10, max: 40, step: 1 }, S.style.legendGapY)
      + TK.field({ key: 'style.legendGapX', label: '色块与文字间距', type: 'range', min: 0, max: 20, step: 1 }, S.style.legendGapX)
      + TK.field({ key: 'style.legendSwAlpha', label: '色块透明度', type: 'range', min: 0.3, max: 1, step: 0.05,
        tip: '原卡的图例色块比柱子本身浅一档（实测 #ff876e 的柱子对应 #ff9f8c 的色块），就是靠这层透明叠出来的。' }, S.style.legendSwAlpha)
      + '<div class="tk-hint" style="margin:10px 0 4px">组别配色（按组出现顺序取，超过 8 组循环）：</div>'
      + '<div id="fb-colors"></div>'
      + '<div class="tk-row" style="gap:6px;flex-wrap:wrap;margin-top:6px">'
      + '<button class="btn sm" data-pal="orig">原卡片</button>'
      + '<button class="btn sm" data-pal="morandi">莫兰迪</button>'
      + '<button class="btn sm" data-pal="cool">冷色</button>'
      + '<button class="btn sm" data-pal="warm">暖色</button></div>')
    + sec('图形大小',
      '<div class="tk-hint" style="margin:2px 0 8px">画布宽由面板数自动撑开；高度＝面板高＋图例，'
      + '改这里只影响留白，不改版式比例。</div>'
      + TK.field({ key: 'style.width', label: '最小画布宽', type: 'number', num: true, step: 20, min: 400 }, S.style.width)
      + TK.field({ key: 'style.height', label: '最小画布高', type: 'number', num: true, step: 20, min: 240 }, S.style.height)
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="fb-preset">参数复原</button>'
    + '<button class="btn sm primary" id="fb-save">参数保存</button></div>'
    + '<div class="tk-hint" style="margin-top:6px">面板宽度是定值（61px）—— facet 多了总图会变宽，'
    + '不会把小面板压瘦。</div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图回答的是「同一个指标，不同组各自什么水平」</b>。'
      + '把一张大表按列切成若干小面板，每个面板只画一个 facet；<b>行（观测）在面板之间是对齐的</b>，'
      + '所以第 5 行在 IFN-α1 里是红的、在 IL-18 里也是红的 —— 颜色是行属性，不是面板属性。</p>'
    + '<p><b>x 轴各自缩放，这是它跟普通分组柱状图最本质的区别</b>。原卡 15 个面板的上限是 '
      + '300 / 200 / 90 / 120 / 200 / 120 / 900 / 200 / 400 / 400 / 150 / 400 / 400 / 300 / 90 —— '
      + '差 10 倍的指标并排放，谁也不会被压成一条线。代价是<b>跨面板比长度是没意义的</b>，'
      + '只能比「同一个面板里的相对长短」。要比绝对值就把「刻度范围」切成「所有面板统一」。</p>'
    + '<p><b>上限是算出来的，不是选的</b>：取 step = nice(最大值 ÷ 3)，再取 step 的最小整数倍把最大值包住。'
      + '拿原卡 15 个面板逐个验过，无一例外。这一条也解释了为什么有些面板明明最大才 236、轴却画到 300。</p>'
    + '<p><b>空白行是数据，不是画漏</b>：第 10、11 行整行没有条，因为这两个观测在所有 facet 里都没有值。'
      + '原卡照样给它们留了行高和横网格 —— 这才是分面图该有的样子（行必须对齐）。</p>'
    + '<p><b>行的组别只有一列</b>：A 列是观测名、B 列是组别、C 列往后才是各 facet 的数值。'
      + '所以同一个观测在所有面板里必定同色。若你手上是「每列各自带组别」的宽表，先折成长表再传。</p>'
    + '<p><b>图例色块比柱子浅一档是有意的</b>：实测柱色 #ff876e，对应图例块 #ff9f8c ≈ 同色叠 0.8 透明。'
      + '「色块透明度」这一个开关就能调回来。</p>'
    + '<p><b>平台示例表与预览图不是同一份数据</b>：原卡右侧表是 sample1–34 / A·B·C 三组 / facet1–6 六列，'
      + '而预览图是 22 行 × 15 个细胞因子面板、8 类免疫细胞。'
      + '本卡默认用预览图那份（数值由条长反解、误差 ±3），保证「打开看到的」和「示例文件」一致；'
      + '换成你的表后结构完全按你的来。</p>'
    + '<p><b>面板多到放不下时</b>：总宽会被撑开（15 个面板约 1130px），不会缩小面板。'
      + '真放不下就减 facet，或者调小「行高」把高度压下来。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, num2) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:110px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (num2 ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, 9);
    const nRow = Math.min(rows.length - 1, 14);
    let h = '<div style="max-height:240px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr>'
      + '<tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + head.slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + (rows[i] || []).slice(0, nCol).map((v) => cell(v, false, typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '预览前 ' + nRow + ' 行 × ' + nCol + ' 列' + (head.length > 9 ? '（列多，只显示前 9 列）' : '') + '。</div>';
  }
  function renderGrid() {
    const el = view.querySelector('#fb-grid');
    const dims = view.querySelector('#fb-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.parsed = FACETBAR.parseRows(S.t1);
      if (!S.parsed.facets.length) throw new Error('只认出了 2 列 —— 至少要有 A（y 轴）、B（组）和一个数值列');
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.parsed) return;
    let svg;
    try {
      S.data = FACETBAR.build(S.parsed, S.style);
      svg = FACETBAR.render(S.data, S.style);
      ui.setPlot(svg);
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    const cells = d.rows.reduce((n, r) => n + r.vals.filter((v) => v !== null).length, 0);
    const maxes = d.panels.map((p) => p.vmax);
    const uniq = maxes.filter((v, i, a) => a.indexOf(v) === i);
    ui.setChips([
      '<span class="chip ok">面板 <b>' + d.panels.length + '</b></span>',
      '<span class="chip">观测 <b>' + d.rows.length + '</b></span>',
      '<span class="chip">组 <b>' + d.groups.length + '</b></span>',
      '<span class="chip">有值格子 <b>' + cells + '</b></span>',
      '<span class="chip">轴上限 ' + (uniq.length === 1 ? '<b>' + uniq[0] + '</b>' : '<b>' + uniq.length + ' 档</b>') + '</span>'
    ].join(''));
    ui.setStatus(d.panels.length + ' 个面板 × ' + d.rows.length + ' 行；每组共用一行、颜色按组别；'
      + (uniq.length === 1 ? '所有面板共用上限 ' + uniq[0] : '各面板上限 ' + maxes.join(' / ')));
    renderMaxList();
  }

  /* 逐面板上限列表 */
  function renderMaxList() {
    const el = view.querySelector('#fb-maxlist');
    if (!el) return;
    if (!S.data) { el.innerHTML = ''; return; }
    if (S.style.axisMode !== 'fixed') {
      el.innerHTML = '当前：' + (S.style.axisMode === 'single'
        ? '所有面板统一，上限 ' + (S.data.panels[0] ? S.data.panels[0].vmax : '—')
        : '各面板按最大值自动算（' + S.data.panels.map((p) => p.vmax).join(' / ') + '）');
      return;
    }
    el.innerHTML = S.data.panels.map((p, i) =>
      '<label style="display:inline-flex;align-items:center;gap:4px;margin:0 8px 4px 0">'
      + '<span style="font-size:11px;color:#6b7280;max-width:86px;overflow:hidden;text-overflow:ellipsis;'
      + 'white-space:nowrap" title="' + TK.esc(p.name) + '">' + TK.esc(p.name) + '</span>'
      + '<input class="tk-input" data-max="' + i + '" value="' + p.vmax + '" '
      + 'style="width:64px;padding:2px 6px;font-size:11px"></label>').join('');
    el.querySelectorAll('[data-max]').forEach((inp) => {
      inp.addEventListener('change', () => {
        const i = +inp.dataset.max;
        const v = Number(inp.value);
        if (!isFinite(v) || v <= 0) { Tools.toast('上限要是正数', true); inp.value = S.data.panels[i].vmax; return; }
        if (!Array.isArray(S.style.axisMax)) S.style.axisMax = S.data.panels.map((p) => p.vmax);
        S.style.axisMax[i] = v;
        paint();
      });
    });
  }

  /* ---------------- 组配色编辑 ---------------- */
  function renderColors() {
    const el = view.querySelector('#fb-colors');
    if (!el) return;
    const n = Math.max(8, (S.data ? S.data.groups.length : 0));
    const names = S.data ? S.data.groups : [];
    let h = '';
    for (let i = 0; i < n; i++) {
      h += '<label style="display:inline-flex;align-items:center;gap:5px;margin:0 10px 6px 0">'
        + '<input type="color" value="' + S.style.colors[i % S.style.colors.length] + '" data-col="' + i + '" '
        + 'style="width:26px;height:20px;border:1px solid #d9dee8;border-radius:4px;padding:0;background:#fff">'
        + '<span style="font-size:11px;color:#6b7280">' + TK.esc(names[i] || ('第 ' + (i + 1) + ' 组')) + '</span></label>';
    }
    el.innerHTML = h;
    el.querySelectorAll('[data-col]').forEach((inp) => {
      inp.addEventListener('input', () => {
        const i = +inp.dataset.col;
        while (S.style.colors.length <= i) S.style.colors.push(S.style.colors[S.style.colors.length - 1]);
        S.style.colors[i] = inp.value;
        if (S.parsed) paint();
      });
    });
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#fb-name');
    if (nameEl) nameEl.value = label;
    const m = view.querySelector('#fb-msg');
    if (m) m.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + Math.max(0, rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/facetbar/demo_data.json')).json();
      setT1(d.rows, '示例数据（15 个细胞因子 × 22 行 × 8 类细胞）');
      const m = view.querySelector('#fb-msg');
      if (m) m.innerHTML = '<b>22 行 × 15 个面板 × 8 类免疫细胞</b> —— 与平台原卡片预览图同一份'
        + '（数值按条长反解，误差约 ±3）。第 10、11 行整行为空，原卡就是这样。<br>'
        + '换自己的数据点「选择文件」或直接拖进来。';
      run();
      renderColors();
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
      renderColors();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#fb-pick').addEventListener('click', () => view.querySelector('#fb-drop').click());
  view.querySelector('#fb-demo').addEventListener('click', loadDemo);
  view.querySelector('#fb-run').addEventListener('click', run);
  view.querySelector('#fb-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(FACETBAR.toCsv(S.data), 'facetbar_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#fb-lockmax').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先载入数据', true); return; }
    S.style.axisMax = S.data.panels.map((p) => p.vmax);
    S.style.axisMode = 'fixed';
    syncDom();
    paint();
    Tools.toast('已按当前各面板上限锁死，可逐个改');
  });

  const PALS = {
    orig: ['#ff876e', '#63d4a5', '#a87cff', '#ff95de', '#c94c4c', '#4ed9e0', '#ffdd7d', '#303030'],
    morandi: ['#b98b7d', '#8fa8a1', '#a9a0bd', '#c9a3b0', '#a3746f', '#8fb3bb', '#d3bd93', '#6f6f6f'],
    cool: ['#3f8fb8', '#57a8c9', '#79c1d6', '#9ad4de', '#2f6f9f', '#6fb0c0', '#bfe6ea', '#26445c'],
    warm: ['#e8833a', '#f2a541', '#d95f2b', '#f6c26b', '#c0392b', '#f9d89c', '#efb08a', '#5a2a17'],
  };
  view.querySelectorAll('[data-pal]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const p = PALS[btn.dataset.pal];
      if (!p) return;
      S.style.colors = p.slice();
      renderColors();
      if (S.parsed) paint();
    });
  });

  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#fb-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColors();
    if (S.parsed) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#fb-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.facetbar.style', JSON.stringify(S.style));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (Array.isArray(v)) el.value = '';
      else if (v != null && v !== '') el.value = v;
      else if (v == null) el.value = '';
    });
    view.querySelectorAll('[data-for]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.for);
      el.textContent = v == null ? '' : v;
    });
  }

  Tools.dropzone(view.querySelector('#fb-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, () => { paint(); renderColors(); });
  ui.onExport(() => 'facetbar_' + Tools.stamp());

  (async function init() {
    renderGrid();
    renderColors();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.facetbar.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        if (!Array.isArray(S.style.colors) || S.style.colors.length < 8) S.style.colors = PRESET.colors.slice();
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
