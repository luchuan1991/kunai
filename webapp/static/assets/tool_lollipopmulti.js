/* 分组棒棒糖图页面（数据作图 → 基础分析 / 点线图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图卡片分五组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 */
Pages.tool_lollipopmulti = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, LPM.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '分组棒棒糖图',
    sub: '每个类别一根竖线，线顶是一个小饼图：扇区按各组数值占比分',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="lp-name">文件名</label>'
    + '<input id="lp-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="lp-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="lp-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="lpd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">四列：X / Y / Type / Value。同一 X 下的多个 Type 共用一个 Y，'
    + '线顶的小饼图按各自 Value 占比分扇区。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="lp-dims" style="margin:0"></span></div>'
    + '<div id="lp-grid"></div>'
    + '<div class="tk-hint" id="lp-msg">X 按 Y 升序排；每个 X 一个饼，扇区=该 X 下各 Type 的 Value 占比。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="lp-run">上传</button>'
    + '<button class="btn sm" id="lp-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置（五组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({ key: 'style.labelSize', label: '刻度/标签字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({
        key: 'style.xlabRotate', label: 'X 标签角度', type: 'range', min: -90, max: 0, step: 15,
        tip: '0 = 水平；-45 = 斜排（默认，类别多时不挤）；-90 = 竖排。',
      }, S.style.xlabRotate))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="lp-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('图形设置',
      TK.field({
        key: 'style.stickWidth', label: '竖线粗细', type: 'range', min: 0.4, max: 4, step: 0.1,
      }, S.style.stickWidth)
      + TK.field({
        key: 'style.pieR', label: '饼的半径', type: 'range', min: 4, max: 20, step: 0.5,
        tip: '线顶小饼图的半径（px）。类别多时调小一点。',
      }, S.style.pieR)
      + TK.field({
        key: 'style.axisTicks', label: 'Y 刻度数量', type: 'range', min: 3, max: 8, step: 1,
      }, S.style.axisTicks)
      + TK.field({ key: 'style.grid', label: '显示网格', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: '如 X' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: '如 y' }, S.style.ylab))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        tip: '按 Type 着色，组数超过 6 时循环取色。',
        options: Object.keys(LPM.PALETTE_NAMES).map((k) => ({ v: k, t: LPM.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + TK.field({
        key: 'style.stickColor', label: '竖线颜色', type: 'color',
      }, S.style.stickColor))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 340 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="lp-preset">参数复原</button>'
    + '<button class="btn sm primary" id="lp-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：每个类别（X）画一根竖线，从 0 连到它自己的高度（Y）；'
      + '线顶不是一个点，而是一个<b>小饼图</b>——饼被分成几块，每块对应一个 Type，'
      + '块的大小按该 Type 的 Value 在这个类别里的占比分。'
      + '所以一张图同时看了两层信息：高度看 Y，饼看各组的构成比。</p>'
    + '<p><b>与普通棒棒糖图的分工</b>：普通棒棒糖一个类别一个点、一个数值；'
      + '这张一个类别一个饼，适合「每个样本有多个组成成分」的数据（如每个样本里几类细胞的占比、'
      + '每个品类下几个渠道的销量）。</p>'
    + '<p><b>数据格式</b>：四列 X / Y / Type / Value。同一 X 下可有多个 Type 行，'
      + '这些行共用同一个 Y；Value 决定饼里扇区的大小。X 或 Y 缺失的行整行跳过。</p>'
    + '<p><b>排序</b>：X 轴按 Y 从小到大从左到右排（与源表行序无关），'
      + '所以图形呈现的是「随 Y 递增的构成变化」。</p>'
    + '<p><b>注意</b>：饼只表示<b>组内占比</b>，不同 X 之间饼的大小相同、不可跨类别比较绝对总量；'
      + '要比较总量得看 Y 或另画柱图。某个 X 的 Value 全为 0 时画空心灰点（无法分扇区）。</p>'
    + '<p><b>边界</b>：这是构成与高度的可视化，不替代统计检验；'
      + '扇区比例的差异需按成分数据（compositional data）方法检验。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, num) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:150px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (num ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows, nColMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 4);
    const nRow = Math.min(rows.length - 1, 12);
    let h = '<div style="max-height:230px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 12 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#lp-grid');
    const dims = view.querySelector('#lp-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1, 4);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = LPM.parseRows(S.t1);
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
      ui.setPlot(LPM.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">类别 <b>' + d.cats.length + '</b></span>'
      + '<span class="chip">Type <b>' + d.types.length + '</b></span>'
      + '<span class="chip">带饼 <b>' + d.nPie + '</b></span>'
      + (d.nEmpty ? '<span class="chip">空点 <b>' + d.nEmpty + '</b></span>' : '')
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.cats.length + ' 个类别、' + d.types.length + ' 个 Type，X 按 Y 升序排；'
      + d.nPie + ' 个类别有 Value 可画饼'
      + (d.nEmpty ? '，' + d.nEmpty + ' 个为空心点' : '')
      + (d.yConflict ? '；注意 ' + d.yConflict + ' 行同类别 Y 不一致，已取首值' : '') + '。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#lp-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#lp-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/lollipopmulti/demo_data.json')).json();
      setT1(d.rows, '示例数据（20 个类别 × 3 个 Type）');
      view.querySelector('#lp-msg').innerHTML = '示例数据：20 个类别、每类 3 个 Type，'
        + '线顶饼图按 Value 占比分。换自己的数据点「选择文件」或直接拖进来。';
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
  view.querySelector('#lp-pick').addEventListener('click', () => view.querySelector('#lpd-drop').click());
  view.querySelector('#lp-demo').addEventListener('click', loadDemo);
  view.querySelector('#lp-run').addEventListener('click', run);
  view.querySelector('#lp-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(LPM.toCsv(S.data), 'lollipop_group_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#lp-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#lp-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#lp-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#lp-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.lollipopmulti.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#lp-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#lpd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());

  ui.onExport(() => 'lollipop_group_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.lollipopmulti.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
