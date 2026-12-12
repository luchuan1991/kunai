/* 分组折线图页面（科研作图 → 点图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片分组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 * 图形颜色组里：每组一条折线，独立线型下拉 + 颜色选择，随机变色，图形透明度。
 */
Pages.tool_groupline = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, GL.DEFAULT_STYLE, {
      colors: ['#e03131', '#e03131', '#e03131'],
      linetypes: ['solid', 'dash', 'dot'],
    }),
  };
  const ui = TK.shell(view, {
    title: it.name || '分组折线图',
    sub: '每组一对 X / Y 列 → 多条独立折线；温度-深度剖面的常用画法',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="gl-name">文件名</label>'
    + '<input id="gl-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="gl-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="gl-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="gld-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首行组名（T1、T1、T2、T2…），第二行 X / Y / X / Y…，'
    + '之后每行是各组的 (X, Y) 点对。也支持首行 X / Y 两列 + 每组两列的常见格式。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="gl-dims" style="margin:0"></span></div>'
    + '<div id="gl-grid"></div>'
    + '<div class="tk-hint" id="gl-msg">两张表头行 + 数据：组名行、X/Y 行，然后是数据。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="gl-run">上传</button>'
    + '<button class="btn sm" id="gl-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0 || k === 3) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  /* 图形颜色：每组的线型与颜色，运行时按实际组数重建 */
  function colorRows() {
    if (!S.data) return '<div class="tk-hint">先载入数据。</div>';
    let h = '';
    S.data.groups.forEach((g, i) => {
      h += '<div class="tk-field" style="gap:6px"><label style="width:48px;flex:0 0 48px">'
        + TK.esc(g.name) + '</label>'
        + '<select class="tk-input gl-lt" data-gl-lt="' + i + '" style="width:92px;flex:0 0 92px">'
        + Object.keys(GL.LINE_LABEL).map((k) => '<option value="' + k + '"'
          + ((S.style.linetypes[i] || 'solid') === k ? ' selected' : '') + '>'
          + GL.LINE_LABEL[k] + '</option>').join('') + '</select>'
        + '<input type="color" class="gl-color" data-gl-color="' + i + '" value="'
        + escColor(S.style.colors[i] || '#e03131') + '" style="width:52px;flex:0 0 52px;height:30px;'
        + 'border:1px solid #d7dce6;border-radius:5px;padding:2px;background:#fff;cursor:pointer"></div>';
    });
    h += '<div class="tk-row" style="margin:10px 0 6px">'
      + '<button class="btn sm primary" id="gl-random">随机变色</button></div>'
      + '<div class="tk-field" style="display:block;margin-top:10px"><label>图形透明度</label>'
      + '<div class="tk-row" style="gap:8px;align-items:center">'
      + '<input type="range" id="gl-opacity" min="0.1" max="1" step="0.05" value="' + S.style.opacity
      + '" style="flex:1"><span class="tk-hint" data-for="style.opacity" style="width:40px;text-align:right">'
      + S.style.opacity + '</span></div></div>'
      + '<div class="tk-hint" style="margin-top:6px">配色方案：每条折线可单独选颜色与线型（实线 / 虚线 / 点线 / 点划线）。</div>';
    return h;
  }
  function escColor(c) { return String(c || '#e03131').replace(/"/g, ''); }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({ key: 'style.labelSize', label: '刻度字号', type: 'range', min: 8, max: 20, step: 0.5 }, S.style.labelSize)
      + TK.field({
        key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 9, max: 22, step: 0.5,
      }, S.style.axisTitleSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="gl-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('图形设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', tip: '默认 Temperature/C，显示在图上方。' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', tip: '默认 Depth/m，显示在图左侧。' }, S.style.ylab)
      + TK.field({
        key: 'style.xTop', label: 'X 轴位置', type: 'switch',
        tip: '默认在顶部（温度剖面习惯）。关掉则移到底部。',
      }, S.style.xTop)
      + TK.field({
        key: 'style.yDesc', label: '深度向下', type: 'switch',
        tip: '默认 Y 数值向下递增（深度习惯）。关掉则向上递增。',
      }, S.style.yDesc)
      + TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
      + TK.field({
        key: 'style.lw', label: '线条粗细', type: 'range', min: 0.8, max: 5, step: 0.2,
      }, S.style.lw))
    + sec('图形颜色', '<div id="gl-colors">' + colorRows() + '</div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="gl-preset">参数复原</button>'
    + '<button class="btn sm primary" id="gl-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：每个组有一对 (X, Y) 列，把组内点按数据行顺序连成折线。'
      + '多条折线画在同一坐标系里，用不同线型与颜色区分。常见用法是温度-深度剖面：'
      + 'X 是温度（图上方），Y 是深度（图左侧，向下递增），T1 / T2 / T3 是不同测点或时次。</p>'
    + '<p><b>数据格式</b>：首行组名（T1、T1、T2、T2…），第二行 X / Y / X / Y…，之后每行是各组的 (X, Y)。'
      + '也支持首行 X / Y 两列、其余列各为一组的宽表。组内缺值的行会跳过，不影响其他组。</p>'
    + '<p><b>连线口径</b>：按行顺序连，不按 X 排序、不插值。剖面的采样顺序本身有意义，'
      + '排序会改变曲线走向。X 轴默认在顶部、Y 数值默认向下递增，都可以在「图形设置」里切换。</p>'
    + '<p><b>配色建议</b>：截图里三条都是红色、靠线型区分；若组数多于三，建议用不同颜色 + 线型双重编码。'
      + '投稿请检查灰度打印下各线型是否仍可分辨。</p>'
    + '<p><b>边界</b>：这是计算结果的可视化，不替代湿实验结论；颜色与坐标不代表安全性或活性判断。</p>'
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
    const nCol = Math.min(head.length, nColMax || 8);
    const nRow = Math.min(rows.length - 1, 12);
    let h = '<div style="max-height:230px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr>';
    for (let r = 0; r <= nRow; r++) {
      h += '<tr><th style="background:' + (r < 2 ? '#f5f7fb' : '#fafbfc') + ';border:1px solid #e6e9f0;'
        + 'color:#8b94a5;font-weight:400">' + (r + 1) + '</th>'
        + rows[r].slice(0, nCol).map((v, j) => cell(v, r < 2, r >= 2 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</table></div><div class="tk-hint" style="margin-top:4px">'
      + '前两行是表头（组名 + X/Y），预览前 13 行。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#gl-grid');
    const dims = view.querySelector('#gl-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 2) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1, 8);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      const d = GL.parseRows(S.t1);
      S.data = d;
      /* 颜色 / 线型数组补齐到实际组数 */
      while (S.style.colors.length < d.nGroups) S.style.colors.push('#e03131');
      while (S.style.linetypes.length < d.nGroups) S.style.linetypes.push('solid');
      rebuildColors();
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function rebuildColors() {
    const host = view.querySelector('#gl-colors');
    if (!host) return;
    host.innerHTML = colorRows();
    host.querySelectorAll('[data-gl-lt]').forEach((el) => {
      el.addEventListener('change', () => {
        S.style.linetypes[+el.dataset.glLt] = el.value;
        paint();
      });
    });
    host.querySelectorAll('[data-gl-color]').forEach((el) => {
      el.addEventListener('input', () => {
        S.style.colors[+el.dataset.glColor] = el.value;
        paint();
      });
    });
    const rnd = host.querySelector('#gl-random');
    if (rnd) rnd.addEventListener('click', randomColors);
    const op = host.querySelector('#gl-opacity');
    if (op) op.addEventListener('input', () => {
      S.style.opacity = parseFloat(op.value);
      const lb = host.querySelector('[data-for="style.opacity"]');
      if (lb) lb.textContent = S.style.opacity;
      paint();
    });
  }

  function randomColors() {
    if (!S.data) return;
    const palette = ['#e03131', '#1971c2', '#2f9e44', '#e67700', '#9c36b5', '#0c8599', '#f0324b', '#495057'];
    S.style.colors = S.data.groups.map((__, i) => palette[i % palette.length]);
    rebuildColors();
    paint();
    Tools.toast('已随机配色');
  }

  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(GL.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">组 <b>' + d.nGroups + '</b></span>'
      + '<span class="chip">点 <b>' + d.nPoints + '</b></span>'
      + d.groups.map((g) => '<span class="chip">' + TK.esc(g.name) + ' <b>' + g.n + '</b></span>').join(''));
    ui.setStatus(d.nGroups + ' 组折线，共 ' + d.nPoints + ' 个点。各组独立 X / Y，按行顺序连线。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#gl-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#gl-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 2) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/groupline/demo_data.json')).json();
      setT1(d.rows, '示例数据（T1 / T2 / T3 温度剖面）');
      view.querySelector('#gl-msg').innerHTML = '示例数据：3 组温度剖面（T1/T2/T3，X=温度 Y=深度）。'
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
  view.querySelector('#gl-pick').addEventListener('click', () => view.querySelector('#gld-drop').click());
  view.querySelector('#gl-demo').addEventListener('click', loadDemo);
  view.querySelector('#gl-run').addEventListener('click', run);
  view.querySelector('#gl-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(GL.toCsv(S.data), 'groupline_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gl-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#gl-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#gl-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    rebuildColors();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#gl-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.groupline.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#gl-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#gld-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'style.title') { /* 标题即时生效 */ }
    paint();
  });

  ui.onExport(() => 'groupline_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.groupline.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
