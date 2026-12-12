/* 柱状箱线图页面（科研作图 → 基础分析 → 柱状/条形）
 *
 * 两张表：数据表（一列一组）+ 分组表（列名 → 分组）。
 * 图形设置五组对齐平台：图形颜色 / 标题设置 / 坐标轴设置 / 图例设置 / 图形大小，
 * 末尾补一组「图表设置」放排序、须线、标均值这些统计口径。
 */
Pages.tool_boxbar = function (view, it) {
  const S = {
    rowsD: null, rowsM: null, model: null,
    style: Object.assign({}, BBX.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '柱状箱线图',
    sub: '柱高是均值，柱身上的箱线图才是分布',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>数据一（每组一列，一行一个观测）</b></div>'
    + '<textarea class="tk-input tk-area" id="bx-data" spellcheck="false" wrap="off" style="height:120px" '
    + 'placeholder="第一行是列名，每列一组数据：&#10;var1&#9;var2&#9;var3&#10;15&#9;13&#9;64"></textarea>'
    + '<div class="tk-drop" id="bx-drop-d" style="margin-top:4px">拖入 / 点击选择数据表（csv、txt、xlsx、xls）</div>'
    + '<div class="tk-sec" style="margin-top:14px"><b>数据二（列名 → 分组）</b></div>'
    + '<textarea class="tk-input tk-area" id="bx-map" spellcheck="false" wrap="off" style="height:104px" '
    + 'placeholder="两列：列名 / 分组；没有分组就都填同一个标签：&#10;var&#9;groups&#10;var1&#9;A"></textarea>'
    + '<div class="tk-drop" id="bx-drop-m" style="margin-top:4px">拖入 / 点击选择分组表（csv、txt、xlsx、xls）</div>'
    + '<div class="tk-row" style="margin-top:10px"><button class="btn sm primary" id="bx-run">开始做图</button>'
    + '<button class="btn sm" id="bx-demo">示例数据</button>'
    + '<button class="btn sm" id="bx-csv">导出统计量</button></div>'
    + '<div class="tk-hint" id="bx-msg">数据表第一行的列名要与分组表第一列对得上；对不上的列按「未分组」着色。</div>'
    + '<div id="bx-grid"></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body) {
    return '<details class="wsec"' + (secSeq++ === 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图形颜色',
      TK.field({
        key: 'style.scheme', label: '配色方案', type: 'select',
        tip: '按分组着色；换方案会重置下面每个分组的颜色。',
        options: Object.keys(BBX.SCHEME_NAMES).map((k) => ({ v: k, t: BBX.SCHEME_NAMES[k] })),
      }, S.style.scheme)
      + '<div id="bx-colors" style="margin-top:4px"></div>'
      + TK.field({ key: 'style.boxColor', label: '箱体颜色', type: 'color' }, S.style.boxColor)
      + '<div class="tk-row"><button class="btn sm" id="bx-reset-color">按方案取色</button></div>')
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times New Roman' },
          { v: 'Microsoft YaHei', t: '微软雅黑' }],
      }, S.style.font)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="bx-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('坐标轴设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: 'Value' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: '一般留空' }, S.style.ylab)
      + TK.field({ key: 'style.tickCount', label: '刻度数量', type: 'range', min: 3, max: 10, step: 1 }, S.style.tickCount)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.labelSize', label: '类别名字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.grid', label: '竖向网格', type: 'switch' }, S.style.grid))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({
        key: 'style.legendPlace', label: '图例位置', type: 'select',
        options: [{ v: 'inside', t: '右侧（轴外留白）' }, { v: 'bottom', t: '底部' }],
      }, S.style.legendPlace)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 520 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 300 }, S.style.height)
      + TK.field({ key: 'style.barRatio', label: '柱高比例', type: 'range', min: 0.2, max: 0.9, step: 0.02 }, S.style.barRatio)
      + TK.field({ key: 'style.boxRatio', label: '箱体高比例', type: 'range', min: 0.1, max: 0.7, step: 0.02 }, S.style.boxRatio))
    + sec('图表设置',
      TK.field({
        key: 'style.order', label: '排序方式', type: 'select',
        tip: '默认按均值从大到小；均值和中位数排序结果常不一致，偏态数据尤其明显。',
        options: [{ v: 'mean', t: '按均值降序' }, { v: 'median', t: '按中位数降序' }, { v: 'data', t: '保持原表列序' }],
      }, S.style.order)
      + TK.field({
        key: 'style.whisker', label: '须线范围', type: 'select',
        tip: '1.5×IQR 是箱线图的标准口径，超出者画成圆点；选「极值」则须线直达 min/max。',
        options: [{ v: 'iqr', t: '1.5×IQR（含离群点）' }, { v: 'minmax', t: '极值 min–max' }],
      }, S.style.whisker)
      + TK.field({ key: 'style.showMean', label: '标注均值', type: 'switch' }, S.style.showMean)
      + TK.field({ key: 'style.meanSize', label: '均值字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.meanSize)
      + TK.field({ key: 'style.meanDigits', label: '均值小数位', type: 'range', min: 0, max: 3, step: 1 }, S.style.meanDigits))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="bx-preset">参数复原</button>'
    + '<button class="btn sm primary" id="bx-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：每组一根横柱，柱长是该组<b>均值</b>；柱身上叠一个横置箱线图 —— '
      + '箱体是 Q1–Q3、箱内白线是中位数、须线是 1.5×IQR 的上下界。'
      + '一张图同时给出"平均水平"和"离散程度"。</p>'
    + '<p><b>柱长 ≠ 中位数</b>：偏态数据里均值会被长尾拽走，箱体可能明显偏在柱子左侧或右侧，'
      + '这不是画错，正是"均值与分布不一致"的证据。要按中位数排就切「排序方式 → 按中位数降序」。</p>'
    + '<p><b>须线的两种口径</b>：默认 1.5×IQR（Tukey 标准），超出者画成深色圆点；'
      + '切成「极值」则须线直达 min–max，此时不会有离群点。两种口径的图不能混着比较。</p>'
    + '<p><b>Q1/Q3 用线性插值</b>，与 numpy/R 的默认分位数算法一致；n 很小时箱线图本身信息有限，'
      + 'n < 5 会在状态栏提示。</p>'
    + '<p><b>两张表怎么对</b>：数据表第一行的列名 = 分组表第一列；分组表第二列写组名。'
      + '没有分组就把第二列全填同一个标签，图里就只有一种颜色。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, numTxt) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:120px;overflow:hidden;text-overflow:ellipsis;'
    + 'color:#4a5262;' + (numTxt ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows, nColMax, nRowMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:8px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 5);
    const nRow = Math.min(rows.length - 1, nRowMax || 6);
    let h = '<div style="max-height:150px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
      + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div>';
  }

  function renderGrid() {
    const el = view.querySelector('#bx-grid');
    if (!el) return;
    el.innerHTML = '<div style="display:flex;gap:10px;margin-top:10px">'
      + '<div style="flex:2"><div class="tk-hint">数据表（前 6 行 × 5 列）</div>' + gridOf(S.rowsD, 5, 6) + '</div>'
      + '<div style="flex:1"><div class="tk-hint">分组表</div>' + gridOf(S.rowsM, 2, 8) + '</div>'
      + '</div>';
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
    try {
      S.rowsD = parseText(view.querySelector('#bx-data').value);
      S.rowsM = parseText(view.querySelector('#bx-map').value);
      const data = BBX.parseData(S.rowsD);
      const mapping = BBX.parseMap(S.rowsM, data.names);
      S.model = BBX.analyze(data, mapping, S.style.whisker);
      S.raw = { data: data, mapping: mapping };
      renderGrid();
      renderColorSlots();
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.model) return;
    try {
      ui.setPlot(BBX.render(S.model, S.style));
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const m = S.model;
    const small = m.items.filter((it) => it.st.n < 5).length;
    ui.setChips('<span class="chip ok">组数 <b>' + m.names + '</b></span>'
      + '<span class="chip">分组 <b>' + m.groups.length + '</b></span>'
      + '<span class="chip">最大值 <b>' + BBX.fmtVal(m.max, 1) + '</b></span>'
      + (small ? '<span class="chip warn">n &lt; 5 有 <b>' + small + '</b> 组</span>' : ''));
    const ws = S.style.whisker === 'minmax' ? '极值 min–max' : '1.5×IQR';
    ui.setStatus(m.names + ' 组数据、' + m.groups.length + ' 个分组（' + m.groups.join(' / ')
      + '）；柱长 = 均值，箱体 = Q1–Q3，须线 ' + ws
      + '；样本量 ' + Math.min.apply(null, m.items.map((x) => x.st.n)) + '–'
      + Math.max.apply(null, m.items.map((x) => x.st.n)) + '。'
      + (small ? ' 有 ' + small + ' 组 n<5，箱线图参考价值有限。' : ''));
  }

  /* ---------------- 颜色槽 ---------------- */
  function renderColorSlots() {
    const box = view.querySelector('#bx-colors');
    if (!box || !S.model) return;
    let h = '';
    S.model.groups.forEach((g, k) => {
      h += '<div class="tk-field"><label title="' + TK.esc(g) + '">' + TK.esc(g) + '</label>'
        + '<input type="color" data-gcol="' + TK.esc(g) + '" value="' + BBX.colorOf(S.style, g, k) + '" '
        + 'style="width:44px;height:22px;padding:0;border:1px solid #d7dce6;border-radius:4px;background:#fff"></div>';
    });
    box.innerHTML = h;
    box.querySelectorAll('[data-gcol]').forEach((el) => {
      el.addEventListener('input', () => {
        S.style.groupColors = Object.assign({}, S.style.groupColors);
        S.style.groupColors[el.dataset.gcol] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 数据入口 ---------------- */
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/boxbar/demo_data.json')).json();
      view.querySelector('#bx-data').value = d.data.map((r) => r.join('\t')).join('\n');
      view.querySelector('#bx-map').value = d.map.map((r) => r.join('\t')).join('\n');
      const msg = view.querySelector('#bx-msg');
      if (msg) msg.innerHTML = '示例数据：' + (d.data.length - 1) + ' 行 × '
        + (d.data[0].length) + ' 列；分组 A / B / C（A: var1/3/4，B: var5/7/8，C: var2/6）。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file, which) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      view.querySelector(which === 'data' ? '#bx-data' : '#bx-map').value =
        rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#bx-run').addEventListener('click', run);
  view.querySelector('#bx-demo').addEventListener('click', loadDemo);
  view.querySelector('#bx-csv').addEventListener('click', () => {
    if (!S.model) { Tools.toast('还没有结果', true); return; }
    Tools.download(BBX.toCsv(S.model), 'box_bar_stats_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#bx-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#bx-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  view.querySelector('#bx-reset-color').addEventListener('click', () => {
    S.style.groupColors = {};
    renderColorSlots();
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#bx-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorSlots();
    if (S.model) { S.model = BBX.analyze(S.raw.data, S.raw.mapping, S.style.whisker); paint(); }
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#bx-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.boxbar.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#bx-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#bx-drop-d'), '.xlsx,.xls,.csv,.tsv,.txt', (f) => ingest(f, 'data'));
  Tools.dropzone(view.querySelector('#bx-drop-m'), '.xlsx,.xls,.csv,.tsv,.txt', (f) => ingest(f, 'map'));

  ui.bind(S, (path) => {
    if (path === 'style.scheme') {
      S.style.groupColors = {};
      renderColorSlots();
    }
    /* 换须线口径要重算统计量，不只是重画 */
    if (path === 'style.whisker' && S.raw) {
      S.model = BBX.analyze(S.raw.data, S.raw.mapping, S.style.whisker);
    }
    paint();
  });

  ui.onExport(() => 'box_bar_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.boxbar.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
