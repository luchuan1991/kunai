/* 气泡图（NC）页面（数据作图 → 基础分析 → 气泡图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，图形设置五组：
 * 文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 */
Pages.tool_bubblenc = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, NCB.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '气泡图（NC）',
    sub: '横纵都是分类：格子里的泡泡面积代表数值，颜色跟着数值走',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>把表格粘进来</b></div>'
    + '<textarea class="tk-input tk-area" id="nc-text" spellcheck="false" wrap="off" style="height:132px" '
    + 'placeholder="三列：x / y / value（可带表头）：&#10;x&#9;y&#9;value&#10;台风&#9;低等级&#9;20"></textarea>'
    + '<div class="tk-drop" id="nc-drop" style="margin-top:6px">或拖入 / 点击选择文件（csv、txt、xlsx、xls）</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="nc-run">开始做图</button>'
    + '<button class="btn sm" id="nc-demo">示例数据</button>'
    + '<button class="btn sm" id="nc-csv">导出数据表</button></div>'
    + '<div class="tk-hint" id="nc-msg">第 1 列横轴分类、第 2 列纵轴分类、第 3 列数值。'
    + '同 (x, y) 出现多行会求和合并；空格子留白，不省略行列。</div>'
    + '<div id="nc-grid"></div>');

  /* ---------------- 页签 2：图形设置（五组） ---------------- */
  let secSeq = 0;
  function sec(title, body) {
    return '<details class="wsec"' + (secSeq++ === 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times New Roman' },
          { v: 'Microsoft YaHei', t: '微软雅黑' }],
      }, S.style.font)
      + TK.field({ key: 'style.tickSize', label: '分类标签字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.tickColor', label: '分类标签颜色', type: 'color' }, S.style.tickColor))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="nc-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('图形设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: '如 X轴' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: '如 Y轴' }, S.style.ylab)
      + TK.field({
        key: 'style.order', label: '纵轴类别顺序', type: 'select',
        tip: '数据通常按「低 → 高」录入，默认让首次出现的类别落在最下面。',
        options: [{ v: 'bottom', t: '首次出现的在最下（低→高）' }, { v: 'top', t: '首次出现的在最上（高→低）' }],
      }, S.style.order)
      + TK.field({ key: 'style.grid', label: '显示格线', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.frame', label: '外框', type: 'switch' }, S.style.frame)
      + TK.field({ key: 'style.showVal', label: '泡泡上标数值', type: 'switch' }, S.style.showVal)
      + TK.field({ key: 'style.valSize', label: '数值字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.valSize))
    + sec('图形颜色',
      TK.field({
        key: 'style.ramp', label: '色带', type: 'select',
        tip: '按数值在色带上取色，不是按分类。',
        options: Object.keys(NCB.RAMP_NAMES).map((k) => ({ v: k, t: NCB.RAMP_NAMES[k] })),
      }, S.style.ramp)
      + TK.field({ key: 'style.opacity', label: '透明度', type: 'range', min: 0.3, max: 1, step: 0.02 }, S.style.opacity)
      + TK.field({ key: 'style.legend', label: '显示色带图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendTitle', label: '图例标题', type: 'text', ph: '留空则不画' }, S.style.legendTitle))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 400 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height)
      + TK.field({ key: 'style.rMin', label: '最小泡泡半径', type: 'range', min: 3, max: 18, step: 0.5 }, S.style.rMin)
      + TK.field({ key: 'style.rMax', label: '最大泡泡半径', type: 'range', min: 8, max: 46, step: 0.5 }, S.style.rMax))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="nc-preset">参数复原</button>'
    + '<button class="btn sm primary" id="nc-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：横纵两条轴都是分类，交叉处放一个泡泡。'
      + '泡泡的<b>面积</b>表示数值大小、<b>颜色</b>也按同一个数值走色带，'
      + '所以"大而红"就是"最大的那一类"。适合看两个维度交叉后的强弱分布。</p>'
    + '<p><b>和普通气泡图的区别</b>：普通气泡的 xy 是连续坐标（位置本身有意义）；'
      + '这张的格子是等距的，<b>位置只表示"属于哪一类"，不表示多少</b> —— 别去读"斜率"或"距离"。</p>'
    + '<p><b>数据格式</b>：三列 x / y / value，可带表头。同一个 (x, y) 出现多行会<b>求和</b>合并'
      + '（状态栏会报合并了几对）；数值缺失的行跳过。</p>'
    + '<p><b>空格子</b>：没有数据的格子留白，但行列照常保留 —— '
      + '"这一格没有发生"本身是信息，不该被悄悄删掉。</p>'
    + '<p><b>边界</b>：颜色和大小编码的是同一个变量，属于重复编码，读起来更直观但也更容易被"大 + 红"双重放大印象；'
      + '数值差异不大时（如都在 20–25）尽量看数字而不是看颜色深浅。</p>'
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
    const nCol = Math.min(head.length, nColMax || 5);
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
    const el = view.querySelector('#nc-grid');
    if (el) el.innerHTML = gridOf(S.t1, 5);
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
    const ta = view.querySelector('#nc-text');
    try {
      S.t1 = parseText(ta ? ta.value : '');
      S.data = NCB.parseRows(S.t1);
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
      ui.setPlot(NCB.render(S.data, S.style));
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">格子 <b>' + d.n + '</b></span>'
      + '<span class="chip">横轴 <b>' + d.xs.length + '</b></span>'
      + '<span class="chip">纵轴 <b>' + d.ys.length + '</b></span>'
      + '<span class="chip">数值 <b>' + d.vmin + '–' + d.vmax + '</b></span>'
      + (d.dup ? '<span class="chip">合并 <b>' + d.dup + '</b> 对</span>' : '')
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.n + ' 个格子（' + d.xs.length + ' 列 × ' + d.ys.length + ' 行）；'
      + '数值 ' + d.vmin + '–' + d.vmax + '；泡泡半径按 √数值、颜色按数值走色带。'
      + (d.dup ? ' 有 ' + d.dup + ' 对同格重复数据已求和合并。' : ''));
  }

  /* ---------------- 数据入口 ---------------- */
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/bubblenc/demo_data.json')).json();
      const ta = view.querySelector('#nc-text');
      if (ta) ta.value = d.rows.map((r) => r.join('\t')).join('\n');
      const msg = view.querySelector('#nc-msg');
      if (msg) msg.innerHTML = '示例数据：' + (d.rows.length - 1) + ' 个格子（9 类气象灾害 × 4 个等级）。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      const ta = view.querySelector('#nc-text');
      if (ta) ta.value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#nc-run').addEventListener('click', run);
  view.querySelector('#nc-demo').addEventListener('click', loadDemo);
  view.querySelector('#nc-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(NCB.toCsv(S.data), 'bubble_nc_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#nc-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#nc-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#nc-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#nc-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.bubblenc.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#nc-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#nc-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());

  ui.onExport(() => 'bubble_nc_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.bubblenc.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
