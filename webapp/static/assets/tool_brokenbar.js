/* 多组截断柱状图页面（科研作图 → 基础分析 → 柱状/条形）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，图形设置六组：
 * 图表设置 / 标题设置 / 坐标轴设置 / 图例设置 / 图形颜色 / 图形大小。
 */
Pages.tool_brokenbar = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, BKB.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '多组截断柱状图',
    sub: '变量并排成组，纵轴可抽掉一段，让矮柱子也看得清',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>把表格粘进来</b></div>'
    + '<textarea class="tk-input tk-area" id="bk-text" spellcheck="false" wrap="off" style="height:132px" '
    + 'placeholder="首列分组 + 若干变量列（可带表头）：&#10;group&#9;Beclin-1&#9;mTOR&#9;p-mTOR&#10;Tg-B1&#9;1320&#9;1232&#9;601"></textarea>'
    + '<div class="tk-drop" id="bk-drop" style="margin-top:6px">或拖入 / 点击选择文件（csv、txt、xlsx、xls）</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="bk-run">开始做图</button>'
    + '<button class="btn sm" id="bk-demo">示例数据</button>'
    + '<button class="btn sm" id="bk-csv">导出数据表</button></div>'
    + '<div class="tk-hint" id="bk-msg">首列是分组（2–5 行最合适），其余每列是一个变量；'
    + '同一列下的几根柱子就是各分组的值。</div>'
    + '<div id="bk-grid"></div>');

  /* ---------------- 页签 2：图形设置（六组） ---------------- */
  let secSeq = 0;
  function sec(title, body) {
    return '<details class="wsec"' + (secSeq++ === 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({
        key: 'style.breakMode', label: '纵轴截断', type: 'select',
        tip: '自动：极值比 ≥ 8 且存在 ≥3 倍的相邻跳跃才断；强制：按下面的上下界断；关闭：不截断。',
        options: [{ v: 'auto', t: '自动判断' }, { v: 'on', t: '强制截断（用下面的上下界）' },
          { v: 'off', t: '关闭截断' }],
      }, S.style.breakMode)
      + TK.field({ key: 'style.breakLo', label: '断口下界', type: 'number', num: true, step: 50, min: 0 }, S.style.breakLo)
      + TK.field({ key: 'style.breakHi', label: '断口上界', type: 'number', num: true, step: 50, min: 0 }, S.style.breakHi)
      + TK.field({ key: 'style.breakGap', label: '断口高度', type: 'range', min: 8, max: 60, step: 2 }, S.style.breakGap)
      + TK.field({ key: 'style.barGap', label: '同组柱间隙', type: 'range', min: 0, max: 0.5, step: 0.02 }, S.style.barGap)
      + TK.field({ key: 'style.groupGap', label: '组与组间隙', type: 'range', min: 0, max: 0.5, step: 0.02 }, S.style.groupGap)
      + TK.field({ key: 'style.grid', label: '横向网格', type: 'switch' }, S.style.grid)
      + TK.field({
        key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times New Roman' },
          { v: 'Microsoft YaHei', t: '微软雅黑' }],
      }, S.style.font))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="bk-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('坐标轴设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: '如 变量' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: '如 相对表达量' }, S.style.ylab)
      + TK.field({ key: 'style.tickCount', label: '刻度数量', type: 'range', min: 3, max: 10, step: 1 }, S.style.tickCount)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.showVal', label: '柱顶标数值', type: 'switch' }, S.style.showVal)
      + TK.field({ key: 'style.valSize', label: '数值字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.valSize))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(BKB.PALETTE_NAMES).map((k) => ({ v: k, t: BKB.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + TK.field({ key: 'style.edgeW', label: '白描边粗细', type: 'range', min: 0, max: 3, step: 0.1 }, S.style.edgeW))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 460 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="bk-preset">参数复原</button>'
    + '<button class="btn sm primary" id="bk-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：变量在横轴上并排成组，每组里几根柱子对应几个分组。'
      + '当某个值远大于其余值时，纵轴可以"抽掉一段"，让矮柱子重新长出来 —— 这就是截断（broken axis）。</p>'
    + '<p><b>截断只改视觉，不改数值</b>：断口上下各自按真实数值线性映射，'
      + '坐标刻度、柱顶标签全都是真值。断掉的那一段区间里不含任何数据（含了就是误导）。</p>'
    + '<p><b>自动判断的条件</b>：整体极值比 ≥ 8 倍，<b>且</b>存在一处 ≥ 3 倍的相邻跳跃，才会自动断。'
      + '只有比值大、但值分布是渐变的时候，强行断轴只会把低值区压得更扁，得不偿失。</p>'
    + '<p><b>手动断</b>：把「纵轴截断」切成"强制截断"，再填断口下界 / 上界（例如 900 / 1000），'
      + '程序会把这两者之间的区间在图中抽掉。上下界之间不应有数据点。</p>'
    + '<p><b>数据格式</b>：首列分组名，其余列是变量；行数 2–5 最合适，太多根柱子会挤成一片。</p>'
    + '<p><b>边界</b>：截断会放大矮柱子之间的差异，读者容易高估低值段的差别；'
      + '图注里务必写清楚断轴的区间（例如 "y axis broken between 900 and 1000"）。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, head, numTxt) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:150px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numTxt ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows, nColMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 6);
    const nRow = Math.min(rows.length - 1, 12);
    let h = '<div style="max-height:230px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, false, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 12 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#bk-grid');
    if (el) el.innerHTML = gridOf(S.t1, 6);
  }

  /* ---------------- 计算与出图 ---------------- */
  function parseText(text) {
    const lines = String(text || '').replace(/\r/g, '').split('\n').filter((l) => l.trim() !== '');
    if (!lines.length) throw new Error('文本框是空的');
    const sep = lines[0].indexOf('\t') >= 0 ? '\t' : (lines[0].indexOf(',') >= 0 ? ',' : /\s+/);
    return lines.map((l) => (typeof sep === 'string' ? l.split(sep) : l.trim().split(sep)))
      .map((r) => r.map((c) => c.trim()));
  }

  function run() {
    const ta = view.querySelector('#bk-text');
    try {
      S.t1 = parseText(ta ? ta.value : '');
      S.data = BKB.parseRows(S.t1);
      renderGrid();
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(BKB.render(S.data, S.style));
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    const br = BKB.pickBreak(d, S.style);
    ui.setChips('<span class="chip ok">变量 <b>' + d.nV + '</b></span>'
      + '<span class="chip">分组 <b>' + d.nG + '</b></span>'
      + '<span class="chip">数值 <b>' + d.vmin + '–' + d.vmax + '</b></span>'
      + (br ? '<span class="chip">断口 <b>' + Math.round(br.lo) + '–' + Math.round(br.hi) + '</b></span>'
        : '<span class="chip">未截断</span>')
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nG + ' 个分组 × ' + d.nV + ' 个变量；数值 ' + d.vmin + '–' + d.vmax
      + '（极值比 ' + (d.vmax / Math.max(1e-9, d.vmin)).toFixed(1) + ' 倍）；'
      + (br ? '纵轴在 ' + Math.round(br.lo) + '–' + Math.round(br.hi) + ' 之间截断，刻度与标签仍为真值。'
        : '当前未截断 —— 自动规则要求极值比 ≥ ' + (S.style.autoRatio || 8) + ' 且相邻跳跃 ≥ '
          + (S.style.autoJump || 3) + ' 倍，如需强制断轴请切成「强制截断」。'));
  }

  /* ---------------- 数据入口 ---------------- */
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/brokenbar/demo_data.json')).json();
      const ta = view.querySelector('#bk-text');
      if (ta) ta.value = d.rows.map((r) => r.join('\t')).join('\n');
      /* 示例数据没有极端离群值，默认给一个能看出效果的断口位置建议，但保持 auto */
      S.style.breakLo = 900;
      S.style.breakHi = 1000;
      syncDom();
      const msg = view.querySelector('#bk-msg');
      if (msg) msg.innerHTML = '示例数据：' + (d.rows.length - 1) + ' 个分组 × '
        + (d.rows[0].length - 1) + ' 个变量（Beclin-1 / mTOR / p-mTOR / ULK1 / p-ULK1）。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      const ta = view.querySelector('#bk-text');
      if (ta) ta.value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#bk-run').addEventListener('click', run);
  view.querySelector('#bk-demo').addEventListener('click', loadDemo);
  view.querySelector('#bk-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(BKB.toCsv(S.data), 'broken_bar_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#bk-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#bk-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#bk-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#bk-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.brokenbar.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#bk-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#bk-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());

  ui.onExport(() => 'broken_bar_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.brokenbar.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
