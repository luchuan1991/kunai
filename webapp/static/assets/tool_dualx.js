/* 双 X 轴折线图页面（数据作图 → 折线类）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片分组：图形颜色 / 图表设置 / 标题设置 / 坐标轴设置 / 图形大小。
 * 数据 4 列：x1,y1 走底部 X 轴；x2,y2 走顶部 X 轴；两组行数可不等，留空即可。
 */
Pages.tool_dualx = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, DUALX.DEFAULT_STYLE) };
  const ui = TK.shell(view, {
    title: it.name || '双X轴折线图',
    sub: '4 列 x1/y1/x2/y2：同一绘图区两条独立 X 轴，上下两组各自成线',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="dx-name">文件名</label>'
    + '<input id="dx-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="dx-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="dx-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dxd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">按列位读：A=x1、B=y1（底部 X 轴）；'
    + 'C=x2、D=y2（顶部 X 轴）。两组行数可不等，短的一组后面留空。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="dx-dims" style="margin:0"></span></div>'
    + '<div id="dx-grid"></div>'
    + '<div class="tk-hint" id="dx-msg">4 列数据，前两列与后两列可不等长。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="dx-run">上传</button>'
    + '<button class="btn sm" id="dx-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const colRow = (key, label, val) => '<div class="tk-field"><label>' + TK.esc(label) + '</label>'
    + '<input type="color" data-dx-col="' + key + '" value="' + String(val || '#cccccc')
    + '" style="width:56px;height:30px;border:1px solid #d7dce6;border-radius:5px;padding:2px;'
    + 'background:#fff;cursor:pointer"></div>';

  ui.pane('图形设置',
    sec('图形颜色',
      colRow('c2', '顶部曲线', S.style.c2) + colRow('f2', '顶部填充', S.style.f2)
      + colRow('p2', '顶部散点', S.style.p2)
      + colRow('c1', '底部曲线', S.style.c1) + colRow('f1', '底部填充', S.style.f1)
      + colRow('p1', '底部散点', S.style.p1)
      + TK.field({ key: 'style.fillOpacity', label: '填充透明度', type: 'range', min: 0.1, max: 1, step: 0.02 }, S.style.fillOpacity)
      + TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend))
    + sec('图表设置',
      TK.field({ key: 'style.pt', label: '散点大小', type: 'range', min: 1, max: 8, step: 0.2 }, S.style.pt)
      + TK.field({ key: 'style.lw', label: '线条粗细', type: 'range', min: 0.6, max: 4, step: 0.2 }, S.style.lw)
      + TK.field({ key: 'style.fill2', label: '顶部填充', type: 'switch', tip: '关闭只留折线与散点。' }, S.style.fill2)
      + TK.field({ key: 'style.fill1', label: '底部填充', type: 'switch' }, S.style.fill1)
      + TK.field({ key: 'style.grid', label: '水平网格', type: 'switch' }, S.style.grid), true)
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="dx-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('坐标轴设置',
      TK.field({ key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }] }, S.style.font)
      + TK.field({ key: 'style.xlab', label: '底部 X 轴标题', type: 'text', ph: '留空则不画' }, S.style.xlab)
      + TK.field({ key: 'style.x2lab', label: '顶部 X 轴标题', type: 'text', ph: '留空则不画' }, S.style.x2lab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: '留空则不画' }, S.style.ylab)
      + TK.field({ key: 'style.labelSize', label: '刻度字号', type: 'range', min: 8, max: 18, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 9, max: 20, step: 0.5 }, S.style.axisTitleSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="dx-preset">参数复原</button>'
    + '<button class="btn sm primary" id="dx-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：同一绘图区里挂两条独立的 X 轴——底部轴读 A/B 两列（x1/y1），'
      + '顶部轴读 C/D 两列（x2/y2）。两组数据量纲可以完全不同（比如一个是时间点数、一个是浓度），'
      + '各自按自己的 X 量程铺满绘图区宽度，才好在同一张图里比较趋势。</p>'
    + '<p><b>数据格式</b>：必须 4 列，顺序固定为 x1、y1、x2、y2。前两列与后两列的行数可以不同，'
      + '短的那组后面留空即可；有表头会自动跳过。</p>'
    + '<p><b>读图口径</b>：左侧 Y 轴是两组合并的取值范围（从 0 起），绿色填充表示顶部系列'
      + '（x2/y2）到绘图区顶部的距离，橙色填充表示底部系列（x1/y1）到零线的面积。'
      + '两条折线的横向位置由各自的 X 轴决定，不能直接按水平位置比对数值。</p>'
    + '<p><b>边界</b>：这是绘图结果，不替代统计结论；两轴量程不同，视觉陡峭程度不等于变化幅度大小。</p>'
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
    const nCol = Math.min(head.length, 6);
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
    const el = view.querySelector('#dx-grid');
    const dims = view.querySelector('#dx-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = DUALX.parseRows(S.t1);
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
      ui.setPlot(DUALX.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">底部 <b>' + d.n1 + '</b> 点</span>'
      + '<span class="chip">顶部 <b>' + d.n2 + '</b> 点</span>'
      + '<span class="chip">底轴 ' + d.ax.lo + '–' + d.ax.hi + '</span>'
      + '<span class="chip">顶轴 ' + d.bx.lo + '–' + d.bx.hi + '</span>'
      + '<span class="chip">Y <b>' + d.ymin + '–' + d.ymax + '</b></span>');
    ui.setStatus('底部 X 轴 ' + d.n1 + ' 点、顶部 X 轴 ' + d.n2 + ' 点，共用 Y 轴。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#dx-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#dx-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/dualx/demo_data.json')).json();
      setT1(d.rows, '示例数据（双 X 轴）');
      view.querySelector('#dx-msg').innerHTML = '示例数据：底部轴 29 点、顶部轴 10 点，共用 Y 轴 0–300。'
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
  view.querySelector('#dx-pick').addEventListener('click', () => view.querySelector('#dxd-drop').click());
  view.querySelector('#dx-demo').addEventListener('click', loadDemo);
  view.querySelector('#dx-run').addEventListener('click', run);
  view.querySelector('#dx-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(DUALX.toCsv(S.data), 'dualx_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#dx-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#dx-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  view.querySelectorAll('[data-dx-col]').forEach((el) => {
    el.addEventListener('input', () => {
      S.style[el.dataset.dxCol] = el.value;
      paint();
    });
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#dx-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom(); syncColors();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#dx-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.dualx.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#dx-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }
  function syncColors() {
    view.querySelectorAll('[data-dx-col]').forEach((el) => {
      const v = S.style[el.dataset.dxCol];
      if (v) el.value = v;
    });
  }

  Tools.dropzone(view.querySelector('#dxd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, paint);
  ui.onExport(() => 'dualx_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.dualx.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom(); syncColors();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
