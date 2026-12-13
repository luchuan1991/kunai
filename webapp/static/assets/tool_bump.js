/* 凹凸图页面（数据作图 → 点图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片分组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 * 图形颜色组里每条曲线可单独改颜色（截图口径）。
 */
Pages.tool_bump = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, BUMP.DEFAULT_STYLE, { colors: BUMP.DEFAULT_STYLE.colors.slice() }),
  };
  const ui = TK.shell(view, {
    title: it.name || '凹凸图',
    sub: 'x 时间、y 数值、z 组名：看各组排名/数值随时间变化的相对轨迹',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="bp-name">文件名</label>'
    + '<input id="bp-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="bp-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="bp-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="bpd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">三列：x（时间进程）、y（数值）、z（组名）。'
    + '每组按 x 排序连成平滑折线，末端标组名。首行是列名（x / y / z）。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="bp-dims" style="margin:0"></span></div>'
    + '<div id="bp-grid"></div>'
    + '<div class="tk-hint" id="bp-msg">三列：x / y / z。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="bp-run">上传</button>'
    + '<button class="btn sm" id="bp-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  /* 图形颜色：每条曲线一个颜色选择，运行时按实际组数重建 */
  function colorRows() {
    if (!S.data) return '<div class="tk-hint">先载入数据。</div>';
    let h = '';
    S.data.groups.forEach((g, i) => {
      h += '<div class="tk-field" style="gap:6px"><label style="width:56px;flex:0 0 56px">'
        + TK.esc(g.name) + '</label>'
        + '<input type="color" class="bp-color" data-bp-color="' + i + '" value="'
        + escColor(S.style.colors[i] || '#4c72b0') + '" style="width:56px;flex:0 0 56px;height:30px;'
        + 'border:1px solid #d7dce6;border-radius:5px;padding:2px;background:#fff;cursor:pointer"></div>';
    });
    h += '<div class="tk-hint" style="margin-top:6px">每条曲线可单独改颜色；末端标签与曲线同色。</div>';
    return h;
  }
  function escColor(c) { return String(c || '#4c72b0').replace(/"/g, ''); }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({ key: 'style.labelSize', label: '刻度字号', type: 'range', min: 8, max: 18, step: 0.5 }, S.style.labelSize)
      + TK.field({
        key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 9, max: 20, step: 0.5,
      }, S.style.axisTitleSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="bp-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('图形设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', tip: '默认留空，一般写时间或进程。' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', tip: '默认留空，一般写数值或排名。' }, S.style.ylab)
      + TK.field({
        key: 'style.smooth', label: '平滑曲线', type: 'switch',
        tip: '默认用平滑样条（Catmull-Rom），符合凹凸图的常见画法；关掉则折线直连。',
      }, S.style.smooth)
      + TK.field({ key: 'style.lw', label: '线条粗细', type: 'range', min: 1, max: 5, step: 0.2 }, S.style.lw)
      + TK.field({ key: 'style.markerR', label: '数据点大小', type: 'range', min: 2, max: 10, step: 0.5 }, S.style.markerR)
      + TK.field({ key: 'style.endLabel', label: '末端标名', type: 'switch', tip: '在每条曲线末端标组名。' }, S.style.endLabel)
      + TK.field({ key: 'style.grid', label: '背景网格', type: 'switch' }, S.style.grid))
    + sec('图形颜色', '<div id="bp-colors">' + colorRows() + '</div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 400 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="bp-preset">参数复原</button>'
    + '<button class="btn sm primary" id="bp-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：凹凸图是折线图的变体，展示一组对象随时间产生的排名或数值变化，'
      + '而不是只看绝对值。它不受数值大小差异的干扰，能产生均匀的轨迹，便于看出谁上升、谁下降、谁交叉。</p>'
    + '<p><b>数据格式</b>：三列 x / y / z。x 是时间进程（如 1、2、3…），y 是样本或事件的数值，'
      + 'z 是样本或事件名称。总体表示 z 事件的 y 值随 x 的变化。每组按 x 排序后连成平滑折线。</p>'
    + '<p><b>读图口径</b>：折线交叉表示两组在该时点前后发生次序互换；线越陡表示变化越快。'
      + '曲线末端标组名，方便在多线密集时对应。这是相对变化的视图，Y 轴仍是原始数值，不代表统计显著性。</p>'
    + '<p><b>参数建议</b>：组数多时把线条调细、数据点调小；末端标名一直开着更利于读图。'
      + '平滑曲线是常见画法，若担心过度平滑可用「平滑曲线」开关关掉看直连版本。</p>'
    + '<p><b>边界</b>：这是计算结果的可视化，不替代湿实验结论；排名/数值变化的因果需另行验证。</p>'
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
    const el = view.querySelector('#bp-grid');
    const dims = view.querySelector('#bp-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1, 4);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      const d = BUMP.parseRows(S.t1);
      S.data = d;
      while (S.style.colors.length < d.nGroups) S.style.colors.push('#8172b3');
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
    const host = view.querySelector('#bp-colors');
    if (!host) return;
    host.innerHTML = colorRows();
    host.querySelectorAll('[data-bp-color]').forEach((el) => {
      el.addEventListener('input', () => {
        S.style.colors[+el.dataset.bpColor] = el.value;
        paint();
      });
    });
  }

  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(BUMP.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">组 <b>' + d.nGroups + '</b></span>'
      + '<span class="chip">时点 <b>' + d.nX + '</b></span>'
      + d.groups.map((g) => '<span class="chip">' + TK.esc(g.name) + ' <b>' + g.pts.length + '</b></span>').join(''));
    ui.setStatus(d.nGroups + ' 组折线，' + d.nX + ' 个时点。' + (S.style.smooth ? '平滑样条连线' : '折线直连') + '。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#bp-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#bp-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/bump/demo_data.json')).json();
      setT1(d.rows, '示例数据（g1~g4 随时间变化）');
      view.querySelector('#bp-msg').innerHTML = '示例数据：4 组（g1~g4）× 6 个时点，数值 10~16。'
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
  view.querySelector('#bp-pick').addEventListener('click', () => view.querySelector('#bpd-drop').click());
  view.querySelector('#bp-demo').addEventListener('click', loadDemo);
  view.querySelector('#bp-run').addEventListener('click', run);
  view.querySelector('#bp-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(BUMP.toCsv(S.data), 'bump_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#bp-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#bp-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#bp-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom(); rebuildColors();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#bp-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.bump.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#bp-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#bpd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());

  ui.onExport(() => 'bump_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.bump.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
