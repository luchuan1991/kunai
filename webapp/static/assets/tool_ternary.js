/* 三元图页面（科研作图 → 基础分析）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」分组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 */
Pages.tool_ternary = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, TERN.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '三元图',
    sub: '三个成分按占比落在等边三角形内：XX 左下、YY 右下、ZZ 顶点',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="tn-name">文件名</label>'
    + '<input id="tn-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="tn-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="tn-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="tnd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">三列成分（XX / YY / ZZ），可选一列 size（点大小）、'
    + '一列 group（着色分组）。三分量按行自动归一到 100，不必先算成百分比。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="tn-dims" style="margin:0"></span></div>'
    + '<div id="tn-grid"></div>'
    + '<div class="tk-hint" id="tn-msg">三列成分 + 可选 size / group。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="tn-run">上传</button>'
    + '<button class="btn sm" id="tn-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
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
      + TK.field({ key: 'style.labelSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({
        key: 'style.apexSize', label: '顶点标签号', type: 'range', min: 9, max: 20, step: 0.5,
        tip: '三个顶点（XX / YY / ZZ）名称的字号。',
      }, S.style.apexSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="tn-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('图形设置',
      TK.field({
        key: 'style.opacity', label: '点的透明度', type: 'range', min: 0.2, max: 1, step: 0.05,
        tip: '点多、重叠重时调低一点，叠出来的密度更清楚。',
      }, S.style.opacity)
      + TK.field({
        key: 'style.minR', label: '最小点半径', type: 'range', min: 1, max: 8, step: 0.5,
        tip: 'size 最小的点画多大（px）。',
      }, S.style.minR)
      + TK.field({
        key: 'style.maxR', label: '最大点半径', type: 'range', min: 6, max: 24, step: 0.5,
        tip: 'size 最大的点画多大（px）。',
      }, S.style.maxR)
      + TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.showSizeLegend', label: '显示大小图例', type: 'switch' }, S.style.showSizeLegend))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        tip: '按 group 分组着色。组数超过 8 时循环取色。',
        options: Object.keys(TERN.PALETTE_NAMES).map((k) => ({ v: k, t: TERN.PALETTE_NAMES[k] })),
      }, S.style.palette))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="tn-preset">参数复原</button>'
    + '<button class="btn sm primary" id="tn-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：三个成分各占多少，用等边三角形里的一个点表示。'
      + '点在某个顶点方向越远，说明该成分占比越大；三个成分之和恒为 100%，'
      + '所以三角形内任意一点都对应唯一的一组比例。</p>'
    + '<p><b>数据格式</b>：三列成分（列名 XX / YY / ZZ，或 X / Y / Z、A / B / C）。'
      + '可选一列 size 控制点大小（如 VIP、丰度），一列 group 控制颜色（如分组、菌属）。'
      + '三分量<b>按行自动归一</b>：原始值加起来不是 100 也没关系，程序会各自除以行和。</p>'
    + '<p><b>坐标口径</b>：XX 在左下、YY 在右下、ZZ 在顶点，与平台后端卡一致。'
      + '三条边的刻度分别读三个成分的百分比（20% 一档）。</p>'
    + '<p><b>注意</b>：三分量里只要有一个 ≤ 0，该样本会被跳过（无法在三角形内定位），'
      + '状态栏会显示实际点数与跳过行数。size 只改点的大小，不改它的位置。</p>'
    + '<p><b>边界</b>：这是组成结构的可视化，不替代成分数据（compositional data）的统计检验；'
      + '点的相对位置不能直接当作显著差异解读。</p>'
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
    const nCol = Math.min(head.length, nColMax || 7);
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
    const el = view.querySelector('#tn-grid');
    const dims = view.querySelector('#tn-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1, 7);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = TERN.parseRows(S.t1);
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
      ui.setPlot(TERN.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">三角形内点数 <b>' + d.n + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行（成分≤0）</span>' : '')
      + (d.hasGroup ? '<span class="chip">分组 <b>' + d.groups.length + '</b></span>' : '')
      + (d.hasSize ? '<span class="chip">size <b>' + (Math.round(d.sizeMin * 100) / 100) + '~'
        + (Math.round(d.sizeMax * 100) / 100) + '</b></span>' : ''));
    ui.setStatus(d.n + ' 个点落在三角形内'
      + (d.skipped ? '，' + d.skipped + ' 行因成分≤0 被跳过' : '')
      + (d.hasGroup ? '，按 ' + d.groups.length + ' 组着色' : '')
      + (d.hasSize ? '，点大小按 size 映射' : '') + '。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#tn-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#tn-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/ternary/demo_data.json')).json();
      setT1(d.rows, '示例数据（代谢物三元组成，group 分组）');
      view.querySelector('#tn-msg').innerHTML = '示例数据：27 个代谢物的三分量 + size + group。'
        + '换自己的数据点「选择文件」或直接拖进来。';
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
  view.querySelector('#tn-pick').addEventListener('click', () => view.querySelector('#tnd-drop').click());
  view.querySelector('#tn-demo').addEventListener('click', loadDemo);
  view.querySelector('#tn-run').addEventListener('click', run);
  view.querySelector('#tn-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(TERN.toCsv(S.data), 'ternary_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#tn-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#tn-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#tn-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#tn-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.ternary.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#tn-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#tnd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());

  ui.onExport(() => 'ternary_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.ternary.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
