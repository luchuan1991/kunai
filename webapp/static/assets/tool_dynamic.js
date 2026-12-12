/* 动态折线图页面（科研作图 → 点图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片分组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 * 每条折线末端标「组名: 终值」，浅灰水平网格（与原卡片一致）。
 */
Pages.tool_dynamic = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, DYN.DEFAULT_STYLE, { colors: null }),
  };
  const ui = TK.shell(view, {
    title: it.name || '动态折线图',
    sub: '首列组名、其余为时间列：多组折线共轴，末端标组名与终值',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="dy-name">文件名</label>'
    + '<input id="dy-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="dy-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="dy-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dyd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列 group 是组名，其余列是时间刻度（如年份）与对应数值。'
    + '每行一个组、一条折线，末端标「组名: 终值」。首行是列名。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="dy-dims" style="margin:0"></span></div>'
    + '<div id="dy-grid"></div>'
    + '<div class="tk-hint" id="dy-msg">首列组名 + 至少两列时间数值。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="dy-run">上传</button>'
    + '<button class="btn sm" id="dy-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0 || k === 3) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  /* 图形颜色：每组一个颜色选择，运行时按实际组数重建 */
  function colorRows() {
    if (!S.data) return '<div class="tk-hint">先载入数据。</div>';
    const pal = DYN.PALETTES[S.style.palette] || DYN.PALETTES.set1;
    let h = '';
    S.data.groups.forEach((g, i) => {
      const raw = (S.style.colors && S.style.colors[i]) || pal[i % pal.length];
      h += '<div class="tk-field" style="gap:6px"><label style="width:56px;flex:0 0 56px">'
        + TK.esc(g.name) + '</label>'
        + '<input type="color" class="dy-color" data-dy-color="' + i + '" value="' + escColor(raw)
        + '" style="width:56px;flex:0 0 56px;height:30px;border:1px solid #d7dce6;'
        + 'border-radius:5px;padding:2px;background:#fff;cursor:pointer"></div>';
    });
    h += '<div class="tk-hint" style="margin-top:6px">每条折线单独改颜色；末端标签与曲线同色。</div>';
    return h;
  }
  function escColor(c) { return String(c || '#4e79a7').replace(/"/g, ''); }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({ key: 'style.labelSize', label: '刻度字号', type: 'range', min: 8, max: 18, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 9, max: 20, step: 0.5 }, S.style.axisTitleSize)
      + TK.field({ key: 'style.xRotate', label: 'X 标签旋转', type: 'range', min: 0, max: 90, step: 5,
        tip: '年份标签密集时可旋转避免重叠。' }, S.style.xRotate))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="dy-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('图形设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: '留空则不画' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: '留空则不画' }, S.style.ylab)
      + TK.field({ key: 'style.lw', label: '线条粗细', type: 'range', min: 0.8, max: 4, step: 0.2 }, S.style.lw)
      + TK.field({ key: 'style.smooth', label: '平滑曲线', type: 'switch',
        tip: '默认直连（与原卡片一致）；开则用平滑样条。' }, S.style.smooth)
      + TK.field({ key: 'style.endLabel', label: '末端标值', type: 'switch',
        tip: '在每条线末端标「组名: 终值」。' }, S.style.endLabel)
      + TK.field({ key: 'style.grid', label: '水平网格', type: 'switch' }, S.style.grid))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        tip: '按组着色；选好方案后可在下方单独覆盖某组颜色。',
        options: Object.keys(DYN.PALETTE_NAMES).map((k) => ({ v: k, t: DYN.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="dy-colors">' + colorRows() + '</div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 400 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="dy-preset">参数复原</button>'
    + '<button class="btn sm primary" id="dy-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：首列是组名，其余列是时间刻度（如年份）与数值。'
      + '每组一条折线、共用同一条时间轴，直观展示各组随时间的动态变化。'
      + '每条线末端标「组名: 终值」，不用对照图例也能读出最新数值。</p>'
    + '<p><b>数据格式</b>：首列 group（字符或数值），其余列是时间刻度与对应数值。'
      + '每行一个组；某时间列缺值的组在该点断开跳过，不影响其他组。</p>'
    + '<p><b>读图口径</b>：Y 轴是原始数值，X 轴是时间；折线的起伏是数值变化本身。'
      + '末端标签取每组最后一个有效值，格式「组名: 终值」。颜色区分组别，末端标签与曲线同色。</p>'
    + '<p><b>参数建议</b>：时间标签太密时把「X 标签旋转」调大；组数多时用不同配色并单独覆盖颜色。'
      + '默认直连更忠实于采样点，平滑样条仅供视觉平滑，不新增数据。</p>'
    + '<p><b>边界</b>：这是计算结果的可视化，不替代湿实验结论；组间差异需统计检验确认。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, num) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:120px;overflow:hidden;text-overflow:ellipsis;'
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
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr>'
      + '<tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + head.slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '预览前 12 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#dy-grid');
    const dims = view.querySelector('#dy-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1, 8);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = DYN.parseRows(S.t1);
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
    const host = view.querySelector('#dy-colors');
    if (!host) return;
    host.innerHTML = colorRows();
    host.querySelectorAll('[data-dy-color]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!S.style.colors) {
          const pal = DYN.PALETTES[S.style.palette] || DYN.PALETTES.set1;
          S.style.colors = S.data ? S.data.groups.map((__, i) => pal[i % pal.length]) : pal.slice();
        }
        S.style.colors[+el.dataset.dyColor] = el.value;
        paint();
      });
    });
  }

  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(DYN.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">组 <b>' + d.nGroups + '</b></span>'
      + '<span class="chip">时点 <b>' + d.xs.length + '</b></span>'
      + '<span class="chip">' + d.xs[0] + '–' + d.xs[d.xs.length - 1] + '</span>'
      + '<span class="chip">Y <b>' + d.ymin + '–' + d.ymax + '</b></span>');
    ui.setStatus(d.nGroups + ' 组折线、' + d.xs.length + ' 个时间点。末端标「组名: 终值」。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#dy-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#dy-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/dynamic/demo_data.json')).json();
      setT1(d.rows, '示例数据（AA~EE 逐年变化）');
      view.querySelector('#dy-msg').innerHTML = '示例数据：5 组（AA~EE）× 14 个年份（2001~2014）。'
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
  view.querySelector('#dy-pick').addEventListener('click', () => view.querySelector('#dyd-drop').click());
  view.querySelector('#dy-demo').addEventListener('click', loadDemo);
  view.querySelector('#dy-run').addEventListener('click', run);
  view.querySelector('#dy-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(DYN.toCsv(S.data), 'dynamic_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#dy-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#dy-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#dy-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom(); rebuildColors();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#dy-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.dynamic.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#dy-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#dyd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'style.palette') {
      S.style.colors = null;
      rebuildColors();
    }
    paint();
  });

  ui.onExport(() => 'dynamic_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.dynamic.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
