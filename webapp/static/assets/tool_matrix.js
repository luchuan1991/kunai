/* 矩阵折线图页面（科研作图 → 折线类）
 *
 * 版式对齐平台卡片：四页签「参数设置 / 上传数据 / 图形设置 / 说明」。
 *   参数设置：数据格式（宽数据 / 长数据）。
 *   图形设置：文本样式 / 图形设置 / XY轴设置 / 图形颜色 / 图例设置 / 图形大小。
 * 宽数据：A=变量、B=X 刻度、C 列起每个分组一列。
 * 长数据：A=变量、B=X、C=分组名、D=值。
 */
Pages.tool_matrix = function (view, it) {
  const S = {
    t1: null, data: null, mode: 'wide',
    style: Object.assign({}, MATRIX.DEFAULT_STYLE, { colors: null }),
  };
  const ui = TK.shell(view, {
    title: it.name || '矩阵折线图',
    sub: '每个分组一个小坐标系，同一坐标系里画所有变量的走势；小图自动换行',
  });

  /* ---------------- 页签 0：参数设置 ---------------- */
  ui.pane('参数设置',
    '<div class="tk-field"><label>数据格式</label>'
    + '<select class="tk-input" id="mx-mode" style="width:100%">'
    + '<option value="wide">宽数据</option><option value="long">长数据</option></select></div>'
    + '<div class="tk-hint" id="mx-modehint" style="margin-top:8px;line-height:1.7">'
    + '<b>宽数据</b>：A 列变量名、B 列 X 刻度、C 列起每个分组一列，格子里是该变量在该 X 上的值。</div>'
    + '<div class="tk-hint" style="margin-top:14px;line-height:1.7">'
    + '切换格式后请重新点「上传」，示例数据按<u>宽数据</u>组织。</div>');

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="mx-name">文件名</label>'
    + '<input id="mx-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="mx-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="mx-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="mxd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">宽数据：A=变量、B=X、C 列起每列一个分组。'
    + '长数据：A=变量、B=X、C=分组名、D=值。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="mx-dims" style="margin:0"></span></div>'
    + '<div id="mx-grid"></div>'
    + '<div class="tk-hint" id="mx-msg">按「参数设置」里的数据格式解析。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="mx-run">上传</button>'
    + '<button class="btn sm" id="mx-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  function colorRows() {
    if (!S.data) return '<div class="tk-hint">先载入数据。</div>';
    const pal = MATRIX.PALETTES[S.style.palette] || MATRIX.PALETTES.set1;
    let h = '';
    S.data.vars.forEach((vn, i) => {
      const raw = (S.style.colors && S.style.colors[i]) || pal[i % pal.length];
      h += '<div class="tk-field" style="gap:6px"><label style="width:76px;flex:0 0 76px;overflow:hidden;'
        + 'text-overflow:ellipsis;white-space:nowrap">' + TK.esc(vn) + '</label>'
        + '<input type="color" data-mx-color="' + i + '" value="' + escColor(raw)
        + '" style="width:56px;flex:0 0 56px;height:30px;border:1px solid #d7dce6;'
        + 'border-radius:5px;padding:2px;background:#fff;cursor:pointer"></div>';
    });
    return h + '<div class="tk-hint" style="margin-top:6px">每个变量单独改颜色，所有小图同步。</div>';
  }
  function escColor(c) { return String(c || '#4e79a7').replace(/"/g, ''); }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({ key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }] }, S.style.font)
      + TK.field({ key: 'style.labelSize', label: '刻度字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.titleSize', label: '总标题字号', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize))
    + sec('图形设置',
      TK.field({ key: 'style.title', label: '总标题', type: 'text', ph: '留空则不画' }, S.style.title)
      + TK.field({ key: 'style.perRow', label: '每行小图数', type: 'range', min: 1, max: 6, step: 1 }, S.style.perRow)
      + TK.field({ key: 'style.lineWidth', label: '线条粗细', type: 'range', min: 0.8, max: 4, step: 0.2 }, S.style.lineWidth)
      + TK.field({ key: 'style.pt', label: '数据点大小', type: 'range', min: 0, max: 5, step: 0.2,
        tip: '0 表示只画线不画点。' }, S.style.pt)
      + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="mx-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('XY轴设置',
      TK.field({ key: 'style.panelW', label: '小图宽', type: 'number', num: true, step: 10, min: 110 }, S.style.panelW)
      + TK.field({ key: 'style.panelH', label: '小图高', type: 'number', num: true, step: 10, min: 100 }, S.style.panelH)
      + TK.field({ key: 'style.gapX', label: '横向间距', type: 'number', num: true, step: 2, min: 4 }, S.style.gapX)
      + TK.field({ key: 'style.gapY', label: '纵向间距', type: 'number', num: true, step: 2, min: 10 }, S.style.gapY)
      + TK.field({ key: 'style.yLabel', label: 'Y 轴标题', type: 'text', ph: '留空则不画' }, S.style.yLabel), true)
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(MATRIX.PALETTE_NAMES).map((k) => ({ v: k, t: MATRIX.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="mx-colors">' + colorRows() + '</div>')
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 8, max: 18, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽（0=自动）', type: 'number', num: true, step: 20, min: 0 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高（0=自动）', type: 'number', num: true, step: 20, min: 0 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="mx-preset">参数复原</button>'
    + '<button class="btn sm primary" id="mx-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：一个变量在多个分组里的走势，如果画在同一个坐标系里会挤成一团，'
      + '所以把每个分组拆成一个小坐标系（分组数 = 小图数），每个小图里同时画所有变量的折线。'
      + '所有小图共用同一组 X 刻度，方便横向对比同一个变量在不同分组间的差异。</p>'
    + '<p><b>宽数据格式</b>：A 列变量名、B 列 X 刻度、C 列起每个分组一列。'
      + '同一个变量在 A 列出现多次（每个 X 一次），B 列给出对应 X。</p>'
    + '<p><b>长数据格式</b>：A 列变量、B 列 X、C 列分组名、D 列值。相同分组名归为同一个小图。'
      + '在「参数设置」里切换。</p>'
    + '<p><b>读图口径</b>：每个小图的 Y 轴范围<b>独立</b>计算，所以不同小图的纵轴刻度不可直接互比，'
      + '只能比同一小图内各变量之间的高低与走势。X 是字符刻度时按出现顺序等距排布。</p>'
    + '<p><b>边界</b>：这是可视化；"同组内某变量更高"不等于差异显著，需统计检验。</p>'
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

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, 7);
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
    const el = view.querySelector('#mx-grid');
    const dims = view.querySelector('#mx-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = S.mode === 'long' ? MATRIX.parseLong(S.t1) : MATRIX.parseRows(S.t1);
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
    const host = view.querySelector('#mx-colors');
    if (!host) return;
    host.innerHTML = colorRows();
    host.querySelectorAll('[data-mx-color]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!S.style.colors) {
          const pal = MATRIX.PALETTES[S.style.palette] || MATRIX.PALETTES.set1;
          S.style.colors = S.data ? S.data.vars.map((__, i) => pal[i % pal.length]) : pal.slice();
        }
        S.style.colors[+el.dataset.mxColor] = el.value;
        paint();
      });
    });
  }

  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(MATRIX.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">小图 <b>' + d.nPanels + '</b></span>'
      + '<span class="chip">变量 <b>' + d.nVars + '</b></span>'
      + '<span class="chip">X <b>' + d.nX + '</b> 档</span>'
      + '<span class="chip">' + d.xs[0] + ' → ' + d.xs[d.xs.length - 1] + '</span>');
    ui.setStatus(d.nPanels + ' 个分组 = ' + d.nPanels + ' 个坐标系，每图 ' + d.nVars + ' 条变量折线。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#mx-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#mx-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列（'
      + (S.mode === 'long' ? '长数据' : '宽数据') + '）。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/matrix/demo_data.json')).json();
      S.mode = 'wide';
      const sel = view.querySelector('#mx-mode');
      if (sel) sel.value = 'wide';
      setT1(d.rows, '示例数据（WD/Rev × 4 分组）');
      view.querySelector('#mx-msg').innerHTML = '示例数据：A=变量（WD/Rev）、B=X（3/4/6 mo.）、'
        + 'C-F=4 个分组（Apoc1 / Apoa2 / Apoc3 / Ldlr）→ 4 个小图 × 2 条线。'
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
  view.querySelector('#mx-mode').addEventListener('change', (e) => {
    S.mode = e.target.value;
    const hint = view.querySelector('#mx-modehint');
    if (hint) {
      hint.innerHTML = S.mode === 'long'
        ? '<b>长数据</b>：A 列变量、B 列 X、C 列分组名、D 列值。相同分组名归为同一个小图。'
        : '<b>宽数据</b>：A 列变量名、B 列 X 刻度、C 列起每个分组一列，格子里是该变量在该 X 上的值。';
    }
    if (S.t1) run();
  });
  view.querySelector('#mx-pick').addEventListener('click', () => view.querySelector('#mxd-drop').click());
  view.querySelector('#mx-demo').addEventListener('click', loadDemo);
  view.querySelector('#mx-run').addEventListener('click', run);
  view.querySelector('#mx-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(MATRIX.toCsv(S.data), 'matrix_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#mx-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#mx-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#mx-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom(); rebuildColors();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#mx-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.matrix.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#mx-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#mxd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, (path) => {
    if (path === 'style.palette') {
      S.style.colors = null;
      rebuildColors();
    }
    paint();
  });
  ui.onExport(() => 'matrix_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.matrix.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
