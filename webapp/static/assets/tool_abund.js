/* 丰度排序散点图页面（数据作图 → 点图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片分组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 * 数据：A=基因或物种名、B=丰度值（intensity）；按丰度降序排名，排名即 X。
 */
Pages.tool_abund = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, ABUND.DEFAULT_STYLE) };
  S.style.hi = 'Gene30, Gene65, Gene102';
  const ui = TK.shell(view, {
    title: it.name || '丰度排序散点图',
    sub: '2 列 name/value：按丰度降序排名，Y 轴对数刻度，可高亮指定基因或物种',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ab-name">文件名</label>'
    + '<input id="ab-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ab-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ab-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="abd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">两列：A=基因/物种名（不重复）、B=丰度值/强度值。'
    + '名字不必事先排序，程序会自动按丰度降序排名。首行是列名。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ab-dims" style="margin:0"></span></div>'
    + '<div id="ab-grid"></div>'
    + '<div class="tk-hint" id="ab-msg">两列数据：名称 + 丰度值。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ab-run">上传</button>'
    + '<button class="btn sm" id="ab-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({ key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' },
          { v: 'Consolas', t: 'Consolas' }, { v: 'Microsoft YaHei', t: '微软雅黑' }] }, S.style.font)
      + TK.field({ key: 'style.baseSize', label: '基础字号', type: 'range', min: 8, max: 16, step: 0.5,
        tip: '刻度文字与高亮标签的字号；标题、轴标题另有单独设置。' }, S.style.baseSize))
    + sec('标题设置',
      TK.field({ key: 'style.titleOn', label: '显示标题', type: 'switch' }, S.style.titleOn)
      + TK.field({ key: 'style.title', label: '标题文字', type: 'text', ph: '丰度排序散点图' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 24, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold))
    + sec('图形设置',
      TK.field({ key: 'style.hi', label: '显著性', type: 'text', ph: 'Gene30, Gene65, Gene102',
        tip: '填基因名/物种名，多个用逗号、空格或换行分隔；命中的点在图上高亮并标出名字。' }, S.style.hi)
      + TK.field({ key: 'style.hiLabel', label: '高亮名字标签', type: 'switch' }, S.style.hiLabel)
      + TK.field({ key: 'style.ptSize', label: '散点大小', type: 'range', min: 1, max: 6, step: 0.2 }, S.style.ptSize)
      + TK.field({ key: 'style.alpha', label: '散点透明度', type: 'range', min: 0.2, max: 1, step: 0.02 }, S.style.alpha)
      + TK.field({ key: 'style.xTitle', label: 'X 轴标题', type: 'text', ph: '留空则不显示' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text', ph: '留空则不显示' }, S.style.yTitle)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 9, max: 20, step: 0.5 }, S.style.axisTitleSize)
      + TK.field({ key: 'style.tickOn', label: '显示刻度线', type: 'switch' }, S.style.tickOn)
      + TK.field({ key: 'style.logY', label: 'Y 轴对数刻度', type: 'switch',
        tip: '丰度跨好几个数量级时保持打开；关掉就按线性刻度画。' }, S.style.logY)
      + TK.field({ key: 'style.gridOn', label: '横向网格线', type: 'switch' }, S.style.gridOn))
    + sec('图形颜色',
      TK.field({ key: 'style.theme', label: '配色方案', type: 'select',
        tip: '一键套用散点色 + 高亮色；套完仍可单独微调下面两项。',
        options: Object.keys(ABUND.THEMES).map((k) => ({ v: k, t: ABUND.THEMES[k].t })) }, 'cyan')
      + TK.field({ key: 'style.color', label: '散点颜色', type: 'color' }, S.style.color)
      + TK.field({ key: 'style.hiColor', label: '高亮颜色', type: 'color' }, S.style.hiColor))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ab-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ab-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：把每个基因（或物种）的丰度值按从大到小排好，'
      + '第 1 名放最左、最后一名放最右，纵轴是丰度。头部几个点陡降、中段拖一条长尾，'
      + '就是典型的"少数高丰度 + 大量低丰度"分布。</p>'
    + '<p><b>为什么纵轴用对数</b>：丰度常跨 10¹~10¹⁰ 好几个数量级，线性刻度会把中低丰度全压成一条贴底的线。'
      + '对数刻度下每个数量级等距，头尾都看得清；需要线性时在「图形设置」里关掉对数开关即可。</p>'
    + '<p><b>显著性高亮</b>：在「显著性」里填名字（逗号/空格/换行分隔，大小写不敏感），'
      + '命中点改成高亮色并标出名字；左侧放不下时标签自动翻到点的右侧，底下垫白底保证可读。</p>'
    + '<p><b>输入要求</b>：两列，A=名称（建议不重复，重复名会被一起高亮）、B=丰度值。'
      + '值为 0 或负数的行会被跳过（对数轴取不了），跳过的行数在状态栏里报出来。</p>'
    + '<p><b>边界</b>：排名图只表达"相对高低 + 分布形状"，比较两组样本时要各自出图，'
      + '或先把丰度换算成相对丰度（%）再比。</p>'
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
    const nCol = Math.min(head.length, 4);
    const nRow = Math.min(rows.length - 1, 12);
    let h = '<div style="max-height:230px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr>'
      + '<tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + head.slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '预览前 ' + nRow + ' 行 × ' + nCol + ' 列。</div>';
  }
  function renderGrid() {
    const el = view.querySelector('#ab-grid');
    const dims = view.querySelector('#ab-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = ABUND.parseRows(S.t1);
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
      ui.setPlot(ABUND.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    const hi = ABUND.parseHi(S.style.hi).filter((x) => d.items.some((it) => it.name.toLowerCase() === x.toLowerCase()));
    const miss = ABUND.parseHi(S.style.hi).length - hi.length;
    ui.setChips('<span class="chip ok">项目 <b>' + d.n + '</b></span>'
      + '<span class="chip">丰度 ' + d.vMin.toExponential(1) + '–' + d.vMax.toExponential(1) + '</span>'
      + '<span class="chip">高亮 ' + hi.length + (miss > 0 ? '（' + miss + ' 个没找到）' : '') + '</span>');
    ui.setStatus(d.n + ' 个项目按丰度降序排名'
      + (d.skipped ? '，跳过 ' + d.skipped + ' 行无效值' : '')
      + (d.dupNames ? '，名称重复 ' + d.dupNames + ' 个' : '')
      + '；Y 轴' + (S.style.logY ? '对数' : '线性') + '刻度。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#ab-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#ab-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/abund/demo_data.json')).json();
      setT1(d.rows, '示例数据（Gene1~Gene2319）');
      view.querySelector('#ab-msg').innerHTML = '示例数据：2319 个 Gene 的强度值，'
        + '开头三个 Gene30 / Gene65 / Gene102 已设为高亮示例。换自己的数据点「选择文件」或直接拖进来。';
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
  view.querySelector('#ab-pick').addEventListener('click', () => view.querySelector('#abd-drop').click());
  view.querySelector('#ab-demo').addEventListener('click', loadDemo);
  view.querySelector('#ab-run').addEventListener('click', run);
  view.querySelector('#ab-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(ABUND.toCsv(S.data), 'abund_rank_' + Tools.stamp() + '.csv');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ab-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ab-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.abund.style', JSON.stringify(S.style));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  /* 配色方案：选中即套用该方案的散点色 + 高亮色 */
  view.addEventListener('change', (e) => {
    const el = e.target;
    if (!el || el.dataset.bind !== 'style.theme') return;
    const th = ABUND.THEMES[el.value];
    if (!th) return;
    S.style.color = th.c;
    S.style.hiColor = th.h;
    syncDom();
    if (S.data) paint();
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

  Tools.dropzone(view.querySelector('#abd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, paint);
  ui.onExport(() => 'abund_rank_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.abund.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
