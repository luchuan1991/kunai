/* 饼状分组柱状图页面（数据作图 → 基础分析 / 极坐标）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图分五组：图形颜色 / 图表设置 / 标题设置 / 图例设置 / 图形大小。
 */
Pages.tool_piegroupbar = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, PGB.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '饼状分组柱状图',
    sub: '一圈环套到底：每层写下自己的类别，最外一圈柱子读数——多重分组的层次一次看完',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">前几列是层级（层数不限），最后一列是数值；'
    + '一层一个环，最后一列画成最外圈的柱。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">最后一列非数值的行会跳过并报数。</div>'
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
    sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(PGB.PALETTE_NAMES).map((k) => ({ v: k, t: PGB.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="gc-levels" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="gc-reset">按方案复位层色</button></div>')
    + sec('图表设置',
      TK.field({ key: 'style.startDeg', label: '起点角度（度）', type: 'range', min: 0, max: 355, step: 5,
        tip: '0 = 从 12 点起顺时针（原图如此）。' }, S.style.startDeg)
      + TK.field({ key: 'style.barMax', label: '柱最长（倍环区外径）', type: 'range', min: 0.1, max: 1, step: 0.02,
        tip: '原图 61/169 ≈ 0.36。' }, S.style.barMax)
      + TK.field({ key: 'style.barWidth', label: '柱宽占格子比例', type: 'range', min: 0.4, max: 1, step: 0.02 }, S.style.barWidth)
      + TK.field({ key: 'style.innerR', label: '中心孔占比', type: 'range', min: 0, max: 0.5, step: 0.01,
        tip: '0 = 最内层是整圆（原图如此）。' }, S.style.innerR)
      + TK.field({ key: 'style.gapDeg', label: '扇形缝隙（度）', type: 'range', min: 0, max: 2, step: 0.1 }, S.style.gapDeg)
      + TK.field({ key: 'style.strokeWidth', label: '分隔线宽', type: 'range', min: 0, max: 2, step: 0.25 }, S.style.strokeWidth)
      + TK.field({ key: 'style.showRingText', label: '显示层内文字', type: 'switch' }, S.style.showRingText)
      + TK.field({ key: 'style.ringTextSize', label: '层内文字字号', type: 'range', min: 4, max: 14, step: 0.5 }, S.style.ringTextSize)
      + TK.field({ key: 'style.ringTextRotate', label: '层内文字随角度转', type: 'switch',
        tip: '关（默认）全部水平，窄扇格里更读得清；原图是转着写的。' }, S.style.ringTextRotate)
      + TK.field({ key: 'style.showBarText', label: '显示柱顶数值', type: 'switch' }, S.style.showBarText)
      + TK.field({ key: 'style.barTextSize', label: '柱顶数值字号', type: 'range', min: 4, max: 14, step: 0.5 }, S.style.barTextSize)
      + TK.field({ key: 'style.barTextDec', label: '柱顶数值小数位', type: 'range', min: 0, max: 4, step: 1 }, S.style.barTextDec))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 28, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.legendTitleSize', label: '图例标题字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.legendTitleSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 400 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：把「多重分组」摊成一圈圈环——最内圈是第一层，每往外一层多一个维度，'
      + '最后一层再往外接一圈<b>柱</b>，柱长就是数值。环的每一格写着它自己的类别值，所以不用回头查表。</p>'
    + '<p><b>角度不是按占比分的</b>：每一条记录（叶子）等分 360°，所以这图看的是<b>结构归属</b>，'
      + '不是占比。要看占比请用「环状+柱状比例图」那张卡。示例 64 条 → 每格 5.625°。</p>'
    + '<p><b>颜色两套各管各的</b>：环的颜色按<b>层级</b>给（第一层一种、第二层一种……原图是 红→浅红→橙→浅橙→浅绿），'
      + '柱的颜色按<b>数值</b>给（深墨绿 → 黄）。所以同一层里颜色一样不代表数值一样。</p>'
    + '<p><b>与截图的两处差异</b>：① 原图图例上写的标题是 "Rt"，但逐格采样核对后柱色跟着最后一列（Death）走'
      + '——本卡按真正的数值列名标注；② 层内文字默认<b>水平</b>（原图是随角度旋转的），'
      + '窄扇格里水平更读得清，想要原样就打开「层内文字随角度转」。</p>'
    + '<p><b>读图边界</b>：① 环的格数 = 叶子数，格越密越难读，层级超过 5 层建议换旭日图或分面；'
      + '② 柱长只在本图内部可比，换一批数据轴会重新归一；③ 空白格代表该组合没有记录，不代表数值为 0。</p>'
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
    const nCol = Math.min((rows[0] || []).length, 9);
    const nRow = Math.min(rows.length - 1, 10);
    let h = '<div style="max-height:200px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, typeof v === 'number')).join('') + '</tr>';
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

  /* ---------------- 逐层取色 ---------------- */
  function levelColor(i) {
    const pal = PGB.PALETTES[S.style.palette] || PGB.PALETTES.original;
    return (Array.isArray(S.style.levelColors) && S.style.levelColors[i]) || pal.levels[i % pal.levels.length];
  }
  function renderColorRows() {
    const box = view.querySelector('#gc-levels');
    if (!box) return;
    if (!S.data || !S.data.levels.length) { box.innerHTML = '<div class="tk-hint">载入数据后，这里按层级逐个给取色器。</div>'; return; }
    box.innerHTML = '<div class="tk-hint" style="margin:2px 0 4px">层级色（内 → 外）</div>'
      + S.data.levels.map((lv, i) => '<div class="tk-field" style="display:flex;align-items:center;'
        + 'justify-content:space-between;gap:8px;margin:3px 0">'
        + '<label style="margin:0;font-size:12px">' + TK.esc(lv.name) + '：</label>'
        + '<input type="color" data-i="' + i + '" value="' + levelColor(i) + '" '
        + 'style="width:56px;height:24px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff">'
        + '</div>').join('');
    box.querySelectorAll('input[type=color]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.levelColors)) S.style.levelColors = [];
        S.style.levelColors[+el.dataset.i] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = PGB.parse(S.t1);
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
      ui.setPlot(PGB.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const big = d.leaves.slice().sort((a, b) => b.value - a.value)[0];
    ui.setChips('<span class="chip ok">层级 <b>' + d.levels.length + '</b></span>'
      + '<span class="chip">叶子 <b>' + d.nLeaf + '</b></span>'
      + '<span class="chip">每格 <b>' + (360 / d.nLeaf).toFixed(2) + '°</b></span>'
      + '<span class="chip">' + TK.esc(d.valueName) + ' <b>' + d.vmin.toFixed(1) + '~' + d.vmax.toFixed(1) + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.levels.length + ' 层（' + d.levels.map((l) => l.name + '×' + l.values.length).join('、')
      + '），共 ' + d.nLeaf + ' 条记录，每格 ' + (360 / d.nLeaf).toFixed(2) + '°。'
      + '最后一列 ' + d.valueName + ' 范围 ' + d.vmin.toFixed(2) + '~' + d.vmax.toFixed(2)
      + '，最大一条 ' + big.path.join(' / ') + '（' + big.value + '）。用时 ' + ms + ' ms。'
      + (d.skipped ? ' 跳过 ' + d.skipped + ' 行。' : ''));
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
      const d = await (await fetch('/static/tools/piegroupbar/demo_data.json')).json();
      setT1(d.rows, '示例数据（5 层 64 格）');
      view.querySelector('#ds-msg').innerHTML = '示例即你这份表：2×2×2×2×4 = 64 条，最后一列 Death；'
        + '图例上的色标按 Death 命名（原图标的 Rt 与实测不符）。';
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
    Tools.download(PGB.toCsv(S.data), 'pie_group_bar_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gc-reset').addEventListener('click', () => {
    S.style.levelColors = [];
    renderColorRows();
    if (S.data) paint();
    Tools.toast('层色已按配色方案复位');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ds-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ds-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.pie_group_bar.style', JSON.stringify(S.style));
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
    if (S.data) renderColorRows();
  });

  ui.onExport(() => 'pie_group_bar_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.pie_group_bar.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
