/* 多组渐变散点图页面（数据作图 → 点图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片分组：图表设置 / 标题设置 / 坐标轴设置 / 图例设置 / 图形大小。
 * 数据：A 列形状分组、B 列颜色（连续）、C 列起每个 X 类别一列。
 */
Pages.tool_scatg = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, SCATG.DEFAULT_STYLE) };
  const ui = TK.shell(view, {
    title: it.name || '多组渐变散点图',
    sub: 'A 列形状分组、B 列连续配色、C 列起每个 X 类别一列；一图看组别与数值高低',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="sc-name">文件名</label>'
    + '<input id="sc-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="sc-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="sc-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="scd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">A 列是分类分组（决定点的形状），'
    + 'B 列是连续变量（决定点的颜色），C 列起每列一个 X 类别。首行是列名。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="sc-dims" style="margin:0"></span></div>'
    + '<div id="sc-grid"></div>'
    + '<div class="tk-hint" id="sc-msg">第一列分类、第二列连续、其余为 X 类别。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="sc-run">上传</button>'
    + '<button class="btn sm" id="sc-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.pt', label: '散点大小', type: 'range', min: 1.5, max: 12, step: 0.2 }, S.style.pt)
      + TK.field({ key: 'style.alpha', label: '散点透明度', type: 'range', min: 0.2, max: 1, step: 0.02 }, S.style.alpha)
      + TK.field({ key: 'style.cmap', label: '渐变色带', type: 'select',
        tip: '连续变量按 min–max 线性映射到该色带。',
        options: Object.keys(SCATG.CMAP_NAMES).map((k) => ({ v: k, t: SCATG.CMAP_NAMES[k] })) }, S.style.cmap)
      + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid), true)
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="sc-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('坐标轴设置',
      TK.field({ key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }] }, S.style.font)
      + TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: '留空则不画' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: '留空则不画' }, S.style.ylab)
      + TK.field({ key: 'style.labelSize', label: '刻度字号', type: 'range', min: 8, max: 18, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 9, max: 20, step: 0.5 }, S.style.axisTitleSize)
      + TK.field({ key: 'style.xRotate', label: 'X 标签旋转', type: 'range', min: 0, max: 90, step: 5 }, S.style.xRotate))
    + sec('图例设置',
      TK.field({ key: 'style.cbar', label: '色标条', type: 'switch' }, S.style.cbar)
      + TK.field({ key: 'style.cbarTitle', label: '色标标题', type: 'text', ph: '留空用列名' }, S.style.cbarTitle)
      + TK.field({ key: 'style.cbarLen', label: '色标长度', type: 'range', min: 60, max: 300, step: 5 }, S.style.cbarLen)
      + TK.field({ key: 'style.shapeLegend', label: '形状图例', type: 'switch' }, S.style.shapeLegend)
      + TK.field({ key: 'style.shapeLegendSize', label: '图例字号', type: 'range', min: 8, max: 18, step: 0.5 }, S.style.shapeLegendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="sc-preset">参数复原</button>'
    + '<button class="btn sm primary" id="sc-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：在散点图基础上加了两层编码——'
      + '点的<b>形状</b>区分类别（A 列），点的<b>颜色</b>表示一个连续变量的大小（B 列）。'
      + '同一 X 位置的多个点代表不同行在该类别上的观测值。</p>'
    + '<p><b>数据格式</b>：A 列分类变量（必填）、B 列连续变量（必填）、C 列起每列一个 X 类别。'
      + '首行是列名；缺格跳过不画。</p>'
    + '<p><b>读图口径</b>：颜色按 B 列的 min–max 线性映射到色带，'
      + '所以颜色只能比较同一张图内的相对大小；形状按 A 列首次出现顺序分配'
      + '（圆 → 倒三角 → 正三角 → 方形 → 菱形）。X 为等距类别轴。</p>'
    + '<p><b>边界</b>：点的堆叠与遮挡会掩盖密度，点多时建议调小点径、降低不透明度；'
      + '颜色差异不代表统计差异。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, num2) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:100px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (num2 ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, 8);
    const nRow = Math.min(rows.length - 1, 12);
    let h = '<div style="max-height:230px;overflow-x:auto;overflow-y:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr>'
      + '<tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + head.slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j > 1 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '预览前 12 行 × ' + nCol + ' 列（共 ' + head.length + ' 列）。</div>';
  }
  function renderGrid() {
    const el = view.querySelector('#sc-grid');
    const dims = view.querySelector('#sc-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = SCATG.parseRows(S.t1);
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
      ui.setPlot(SCATG.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">散点 <b>' + d.n + '</b></span>'
      + '<span class="chip">X <b>' + d.nX + '</b> 类</span>'
      + '<span class="chip">形状 <b>' + d.nShapes + '</b> 组</span>'
      + '<span class="chip">颜色 ' + d.cmin + '–' + d.cmax + '</span>'
      + '<span class="chip">Y <b>' + d.ymin + '–' + d.ymax + '</b></span>');
    ui.setStatus(d.n + ' 个散点：形状按「' + d.sName + '」分 ' + d.nShapes + ' 组，颜色按「'
      + d.cName + '」渐变。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#sc-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#sc-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/scatg/demo_data.json')).json();
      setT1(d.rows, '示例数据（position × group × 年龄段）');
      view.querySelector('#sc-msg').innerHTML = '示例数据：3 种 position（Both / Male / Female）× '
        + '30 个年份（1990~2019）× 14 个年龄段 → 1260 个散点。'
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
  view.querySelector('#sc-pick').addEventListener('click', () => view.querySelector('#scd-drop').click());
  view.querySelector('#sc-demo').addEventListener('click', loadDemo);
  view.querySelector('#sc-run').addEventListener('click', run);
  view.querySelector('#sc-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(SCATG.toCsv(S.data), 'scatg_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#sc-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#sc-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#sc-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#sc-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.scatg.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#sc-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#scd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, paint);
  ui.onExport(() => 'scatg_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.scatg.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
