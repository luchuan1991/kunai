/* 3D 柱状图（单系列）页面（数据作图 → 基础分析 → 柱状/条形）
 *
 * 三页签「上传数据 / 图形设置 / 说明」，图形设置五组：
 * 文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 */
Pages.tool_bar3dsingle = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, B3S.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '3D 柱状图',
    sub: '一根柱一个类别，柱顶标数值；可拖动旋转',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>把表格粘进来</b></div>'
    + '<textarea class="tk-input tk-area" id="bs-text" spellcheck="false" wrap="off" style="height:150px" '
    + 'placeholder="两列：名称 / 数值（可带表头）：&#10;name&#9;value&#10;A&#9;1318"></textarea>'
    + '<div class="tk-drop" id="bs-drop" style="margin-top:6px">或拖入 / 点击选择文件（csv、txt、xlsx、xls）</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="bs-run">开始做图</button>'
    + '<button class="btn sm" id="bs-demo">示例数据</button>'
    + '<button class="btn sm" id="bs-csv">导出数据表</button></div>'
    + '<div class="tk-hint" id="bs-msg">第 1 列类别名、第 2 列数值；类别多于 12 个时柱子会变窄，标签建议改小。</div>'
    + '<div id="bs-grid"></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body) {
    return '<details class="wsec"' + (secSeq++ === 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times New Roman' },
          { v: 'Microsoft YaHei', t: '微软雅黑' }],
      }, S.style.font)
      + TK.field({ key: 'style.catSize', label: '类别名字号', type: 'range', min: 6, max: 18, step: 0.5 }, S.style.catSize)
      + TK.field({ key: 'style.valSize', label: '数值字号', type: 'range', min: 6, max: 18, step: 0.5 }, S.style.valSize)
      + TK.field({ key: 'style.valBold', label: '数值加粗', type: 'switch' }, S.style.valBold)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.axisTitleSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="bs-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('图形设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: 'X' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: 'Y' }, S.style.ylab)
      + TK.field({ key: 'style.azim', label: '水平视角', type: 'range', min: -180, max: 180, step: 1 }, S.style.azim)
      + TK.field({ key: 'style.elev', label: '俯仰视角', type: 'range', min: 2, max: 80, step: 1 }, S.style.elev)
      + TK.field({ key: 'style.zoom', label: '缩放', type: 'range', min: 0.6, max: 1.8, step: 0.05 }, S.style.zoom)
      + TK.field({ key: 'style.barW', label: '柱宽', type: 'range', min: 0.2, max: 0.9, step: 0.02 }, S.style.barW)
      + TK.field({ key: 'style.depth', label: '柱深', type: 'range', min: 0.2, max: 1.1, step: 0.02 }, S.style.depth)
      + TK.field({
        key: 'style.zScale', label: '柱高比例', type: 'range', min: 2, max: 12, step: 0.2,
        tip: '最高柱相当于多少倍格宽；调小会把柱子压矮，但不改变数值比例。',
      }, S.style.zScale)
      + TK.field({ key: 'style.showVal', label: '标数值', type: 'switch' }, S.style.showVal)
      + TK.field({ key: 'style.valDigits', label: '数值小数位', type: 'range', min: 0, max: 3, step: 1 }, S.style.valDigits)
      + TK.field({ key: 'style.grid', label: '背板网格', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.wall', label: '背板底色', type: 'switch' }, S.style.wall)
      + TK.field({ key: 'style.tickCount', label: '刻度数量', type: 'range', min: 3, max: 10, step: 1 }, S.style.tickCount))
    + sec('图形颜色',
      TK.field({
        key: 'style.scheme', label: '配色方案', type: 'select',
        tip: '一根柱一色，只作类别标识；换方案会重置下面每根柱的颜色。',
        options: Object.keys(B3S.SCHEME_NAMES).map((k) => ({ v: k, t: B3S.SCHEME_NAMES[k] })),
      }, S.style.scheme)
      + '<div id="bs-colors" style="margin-top:4px"></div>'
      + TK.field({ key: 'style.topLight', label: '顶面提亮', type: 'range', min: 0, max: 0.6, step: 0.02 }, S.style.topLight)
      + TK.field({ key: 'style.sideDark', label: '侧面压暗', type: 'range', min: 0, max: 0.6, step: 0.02 }, S.style.sideDark)
      + '<div class="tk-row"><button class="btn sm" id="bs-reset-color">按方案取色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 300 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="bs-preset">参数复原</button>'
    + '<button class="btn sm primary" id="bs-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：两列（名称 / 数值），一个类别一根带厚度的方柱，柱顶直接标数值。'
      + '本质是普通柱状图，只是用 3D 体块和透视让它更像"实物"。</p>'
    + '<p><b>3D 会夸大差异</b>：透视下前排看着更高、后排看着更矮，同一高度在不同纵深并不等长。'
      + '所以这张图<b>适合看排序和大致比例，不适合精确比较相邻两根</b>；要精确读数看柱顶数值。</p>'
    + '<p><b>顶面提亮 / 侧面压暗只做立体感</b>，不编码任何数据；颜色是类别标识，也不是数值高低。'
      + '要按数值上色，请用带色标的 3D 柱状图卡（矩阵版）。</p>'
    + '<p><b>视角</b>：水平 / 俯仰与平台其他 3D 图同一套公式，同一批数据在几张 3D 卡里旋转角度含义一致。</p>'
    + '<p><b>数据</b>：数值为 0 或负数不画柱（0 高度画不出体块），状态栏会报跳过了几行。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, numTxt) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:150px;overflow:hidden;text-overflow:ellipsis;'
    + 'color:#4a5262;' + (numTxt ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows, nColMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 3);
    const nRow = Math.min(rows.length - 1, 14);
    let h = '<div style="max-height:240px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
      + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, j === 1 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 14 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#bs-grid');
    if (el) el.innerHTML = gridOf(S.t1, 3);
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
      S.t1 = parseText(view.querySelector('#bs-text').value);
      S.data = B3S.parseRows(S.t1);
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
    if (!S.data) return;
    try {
      ui.setPlot(B3S.render(S.data, S.style));
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">类别 <b>' + d.n + '</b></span>'
      + '<span class="chip">极值 <b>' + B3S.fmtVal(d.vmin, 0) + '–' + B3S.fmtVal(d.vmax, 0) + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.n + ' 个类别，数值 ' + B3S.fmtVal(d.vmin, 0) + '–' + B3S.fmtVal(d.vmax, 0)
      + '；柱高按数值线性映射，顶面/侧面明暗只做立体感，颜色只作类别标识。');
  }

  /* ---------------- 颜色槽 ---------------- */
  function renderColorSlots() {
    const box = view.querySelector('#bs-colors');
    if (!box || !S.data) return;
    let h = '';
    S.data.items.forEach((o, k) => {
      h += '<div class="tk-field"><label title="' + TK.esc(o.name) + '">' + TK.esc(o.name) + '</label>'
        + '<input type="color" data-bcol="' + TK.esc(o.name) + '" value="' + B3S.colorOf(S.style, o.name, k) + '" '
        + 'style="width:44px;height:22px;padding:0;border:1px solid #d7dce6;border-radius:4px;background:#fff"></div>';
    });
    box.innerHTML = h;
    box.querySelectorAll('[data-bcol]').forEach((el) => {
      el.addEventListener('input', () => {
        S.style.barColors = Object.assign({}, S.style.barColors);
        S.style.barColors[el.dataset.bcol] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 数据入口 ---------------- */
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/bar3dsingle/demo_data.json')).json();
      view.querySelector('#bs-text').value = d.rows.map((r) => r.join('\t')).join('\n');
      const msg = view.querySelector('#bs-msg');
      if (msg) msg.innerHTML = '示例数据：' + (d.rows.length - 1) + ' 个类别（A–J），数值 395–1318。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      view.querySelector('#bs-text').value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#bs-run').addEventListener('click', run);
  view.querySelector('#bs-demo').addEventListener('click', loadDemo);
  view.querySelector('#bs-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(B3S.toCsv(S.data), 'bar3d_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#bs-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#bs-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  view.querySelector('#bs-reset-color').addEventListener('click', () => {
    S.style.barColors = {};
    renderColorSlots();
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#bs-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorSlots();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#bs-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.bar3dsingle.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#bs-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#bs-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'style.scheme') {
      S.style.barColors = {};
      renderColorSlots();
    }
    paint();
  });

  ui.onExport(() => 'bar3d_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.bar3dsingle.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await initDrag();
    await loadDemo();
  })();

  /* 图上直接拖动旋转、滚轮缩放：只改视角，不改数据 */
  async function initDrag() {
    const host = view.querySelector('#tk-plot');
    if (!host) return;
    let dragging = false, lx = 0, ly = 0, raf = 0;
    const schedule = () => {
      if (raf) return;
      raf = requestAnimationFrame(() => { raf = 0; paint(); });
    };
    host.addEventListener('mousedown', (e) => {
      dragging = true; lx = e.clientX; ly = e.clientY; e.preventDefault();
    });
    window.addEventListener('mousemove', (e) => {
      if (!dragging) return;
      const dx = e.clientX - lx, dy = e.clientY - ly;
      lx = e.clientX; ly = e.clientY;
      S.style.azim = Math.max(-180, Math.min(180, (+S.style.azim || 0) + dx * 0.6));
      S.style.elev = Math.max(2, Math.min(80, (+S.style.elev || 0) + dy * 0.4));
      syncDom();
      schedule();
    });
    window.addEventListener('mouseup', () => { dragging = false; });
    host.addEventListener('wheel', (e) => {
      if (!e.ctrlKey && !e.shiftKey) return;
      S.style.zoom = Math.max(0.6, Math.min(1.8, (+S.style.zoom || 1) * (e.deltaY > 0 ? 0.94 : 1.06)));
      syncDom();
      schedule();
      e.preventDefault();
    }, { passive: false });
  }
};
