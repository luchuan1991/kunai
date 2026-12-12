/* 风车柱状图页面（科研作图 → 基础分析 / 极坐标）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图分五组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 */
Pages.tool_pinwheel = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, PIN.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '风车柱状图（Circular bar plot）',
    sub: 'A 列每个分组一台风车，B 列每个亚组一片扇叶；叶长＝数值，叶尖写名字',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">三列：分组 / 亚组 / 数值。A 列每个分组画一台风车，'
    + 'B 列每个亚组一片扇叶。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">分组/亚组为空或数值非数值的行会跳过并报数。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ds-run">上传</button>'
    + '<button class="btn sm" id="ds-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置（五组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({ key: 'style.barTextSize', label: '叶尖文字字号', type: 'range', min: 4, max: 16, step: 0.5 }, S.style.barTextSize)
      + TK.field({ key: 'style.barTextColor', label: '叶尖文字颜色', type: 'color' }, S.style.barTextColor)
      + TK.field({ key: 'style.centerTextSize', label: '中心文字字号', type: 'range', min: 0, max: 24, step: 0.5,
        tip: '0 = 不写中心文字。' }, S.style.centerTextSize)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.legendSize))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 28, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('图形设置',
      TK.field({ key: 'style.startDeg', label: '起点角度（度）', type: 'range', min: 0, max: 355, step: 5 }, S.style.startDeg)
      + TK.field({ key: 'style.barWidth', label: '扇叶宽度比例', type: 'range', min: 0.4, max: 1, step: 0.02 }, S.style.barWidth)
      + TK.field({ key: 'style.holeR', label: '中心孔占比', type: 'range', min: 0.04, max: 0.4, step: 0.01 }, S.style.holeR)
      + TK.field({ key: 'style.strokeWidth', label: '扇叶描边宽', type: 'range', min: 0, max: 3, step: 0.25,
        tip: '0 = 扇叶之间只靠留白分隔。' }, S.style.strokeWidth)
      + TK.field({ key: 'style.barTextR', label: '叶尖文字半径', type: 'range', min: 0.9, max: 1.3, step: 0.01 }, S.style.barTextR)
      + TK.field({ key: 'style.showBarText', label: '显示叶尖文字', type: 'switch' }, S.style.showBarText)
      + TK.field({ key: 'style.colGap', label: '风车间距（相对直径）', type: 'range', min: 1.05, max: 1.8, step: 0.01 }, S.style.colGap)
      + TK.field({ key: 'style.panelTitle', label: '风车下方再标分组名', type: 'switch' }, S.style.panelTitle))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(PIN.PALETTE_NAMES).map((k) => ({ v: k, t: PIN.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="gc-series" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin-top:4px"><button class="btn sm" id="gc-random">随机变色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：A 列每个分组画成一台"风车"，B 列每个亚组是从中心伸出的一片扇叶，'
      + '叶长＝数值，叶尖写亚组名。分组一多就按行列排开（≤3 组一行排完，4 组以上两列）。</p>'
    + '<p><b>只在组内比</b>：每台风车都按<b>本组最大值</b>归一，所以同名亚组在不同组里的叶长可以直接比，'
      + '但两台风车之间的绝对长度<b>不可比</b>——要看绝对值请读自己那台的相对长度。</p>'
    + '<p><b>两种用法</b>：亚组名在各组里相同（比如都是 type 1…8）时，横着看就能比较同一变量在不同组的大小与趋势；'
      + '亚组名各不相同（本例 A 组 type 1~8、B 组 type 18~20）时，就当成多组数据并排展示，只比组内。</p>'
    + '<p><b>配色与图例</b>：颜色按亚组在组内的<b>序号</b>循环，所以每台风车的配色顺序一致；'
      + '图例列的是第一组的亚组名——若各组亚组名不同，图例只代表作色顺序，不代表别组的名字。</p>'
    + '<p><b>读图边界</b>：① 扇叶面积随半径平方增长，别用面积比数值；② 起点角度可调，但比较时同一张图内保持一致；'
      + '③ 标签默认排在同一半径上，扇叶特别短时标签会离叶尖较远。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:110px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 9);
    const nRow = Math.min(rows.length - 1, 10);
    let h = '<div style="max-height:200px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 10 行。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#ds-grid');
    const dims = view.querySelector('#ds-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 取色器（按亚组序号） ---------------- */
  function colorOf(i) {
    const pal = PIN.PALETTES[S.style.palette] || PIN.PALETTES.original;
    return (Array.isArray(S.style.colors) && S.style.colors[i]) || pal.colors[i % pal.colors.length];
  }
  function renderColorRows() {
    const box = view.querySelector('#gc-series');
    if (!box) return;
    if (!S.data || !S.data.groups.length) { box.innerHTML = '<div class="tk-hint">载入数据后，这里按亚组序号给取色器。</div>'; return; }
    const first = S.data.groups[0];
    box.innerHTML = first.items.map((it, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:3px 0">'
      + '<label style="margin:0;font-size:12px">' + TK.esc(it.type) + '：</label>'
      + '<input type="color" data-i="' + i + '" value="' + colorOf(i) + '" '
      + 'style="width:56px;height:24px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff">'
      + '</div>').join('');
    box.querySelectorAll('input[type=color]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[+el.dataset.i] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = PIN.parse(S.t1);
      paint();
      renderColorRows();
    } catch (err) {
      console.error(err);
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.data) return;
    const t0 = Date.now();
    try {
      ui.setPlot(PIN.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const total = d.groups.reduce((a, g) => a + g.items.length, 0);
    const bigG = d.groups.slice().sort((a, b) => b.items.length - a.items.length)[0];
    ui.setChips('<span class="chip ok">风车 <b>' + d.nGroup + '</b></span>'
      + '<span class="chip">扇叶 <b>' + total + '</b></span>'
      + '<span class="chip">最多叶片 <b>' + bigG.name + '·' + bigG.items.length + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nGroup + ' 个分组 → ' + d.nGroup + ' 台风车，共 ' + total + ' 片扇叶。'
      + '每台按本组最大值归一（跨风车不可比）。' + bigG.name + ' 的叶片最多（' + bigG.items.length + ' 片）。'
      + '用时 ' + ms + ' ms。' + (d.skipped ? ' 跳过 ' + d.skipped + ' 行。' : ''));
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#ds-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#ds-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, (rows[0] || []).length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/pinwheel/demo_data.json')).json();
      setT1(d.rows, '示例数据（4 组 31 片叶）');
      view.querySelector('#ds-msg').innerHTML = '示例即你这份表：A 组 8 片、B 组 3 片、C/D 各 10 片，'
        + '四台风机按两列排开。';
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
  view.querySelector('#ds-pick').addEventListener('click', () => view.querySelector('#dsd-drop').click());
  view.querySelector('#ds-demo').addEventListener('click', loadDemo);
  view.querySelector('#ds-run').addEventListener('click', run);
  view.querySelector('#ds-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(PIN.toCsv(S.data), 'pinwheel_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gc-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 170);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    S.style.colors = (S.data ? S.data.groups[0].items : []).map(rnd);
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已随机换色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ds-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ds-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.pinwheel.style', JSON.stringify(S.style));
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
  }

  Tools.dropzone(view.querySelector('#dsd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => {
    paint();
    if (S.data) renderColorRows();
  });

  ui.onExport(() => 'pinwheel_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.pinwheel.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
