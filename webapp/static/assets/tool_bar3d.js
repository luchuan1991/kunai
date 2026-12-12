/* 3D 柱状图页面（科研作图 → 基础分析 → 三维）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，图形设置六组：
 * 图表设置 / 标题设置 / 坐标轴设置 / 图例设置 / 图形颜色 / 图形大小。
 */
Pages.tool_bar3dtool = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, B3D.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '3D 柱状图',
    sub: '行 × 列立起一片柱子，高度看数值、颜色跟着高度走',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>把表格粘进来</b></div>'
    + '<textarea class="tk-input tk-area" id="b4-text" spellcheck="false" wrap="off" style="height:132px" '
    + 'placeholder="首列行名 + 若干数值列（可带表头）：&#10;ID&#9;A&#9;B&#9;C&#10;X1&#9;30&#9;31&#9;33"></textarea>'
    + '<div class="tk-drop" id="b4-drop" style="margin-top:6px">或拖入 / 点击选择文件（csv、txt、xlsx、xls）</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="b4-run">开始做图</button>'
    + '<button class="btn sm" id="b4-demo">示例数据</button>'
    + '<button class="btn sm" id="b4-csv">导出数据表</button></div>'
    + '<div class="tk-hint" id="b4-msg">首列行名（沿深轴排开），其余列是系列（沿横轴排开）；'
    + '每格立一根柱子，高度按数值、颜色按高度。</div>'
    + '<div id="b4-grid"></div>');

  /* ---------------- 页签 2：图形设置（六组） ---------------- */
  let secSeq = 0;
  function sec(title, body) {
    return '<details class="wsec"' + (secSeq++ === 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({
        key: 'style.azim', label: '水平视角', type: 'range', min: -180, max: 180, step: 1,
      }, S.style.azim)
      + TK.field({ key: 'style.elev', label: '俯仰视角', type: 'range', min: 5, max: 85, step: 1 }, S.style.elev)
      + TK.field({
        key: 'style.zScale', label: '柱高比例', type: 'range', min: 2, max: 16, step: 0.5,
        tip: '最高柱相当于几个格子高；调小可以让整片柱子更扁、更易读。',
      }, S.style.zScale)
      + TK.field({ key: 'style.gap', label: '柱间隙', type: 'range', min: 0, max: 0.6, step: 0.02 }, S.style.gap)
      + TK.field({ key: 'style.grid', label: '地面网格', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.walls', label: '背墙', type: 'switch' }, S.style.walls)
      + TK.field({
        key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times New Roman' },
          { v: 'Microsoft YaHei', t: '微软雅黑' }],
      }, S.style.font))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="b4-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('坐标轴设置',
      TK.field({ key: 'style.xlab', label: '系列轴标题', type: 'text', ph: '如 系列' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: '行轴标题', type: 'text', ph: '如 样本' }, S.style.ylab)
      + TK.field({ key: 'style.zlab', label: '数值轴标题', type: 'text', ph: '如 数值' }, S.style.zlab)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 6, max: 18, step: 0.5 }, S.style.axisTitleSize))
    + sec('图例设置',
      TK.field({
        key: 'style.legend', label: '显示色标', type: 'switch',
        tip: '色标说明"颜色 = 高度"，关掉后颜色只能靠猜。',
      }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '色标字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.legendTitle', label: '色标标题', type: 'text', ph: '留空则不画' }, S.style.legendTitle))
    + sec('图形颜色',
      TK.field({
        key: 'style.ramp', label: '色带', type: 'select',
        options: Object.keys(B3D.RAMP_NAMES).map((k) => ({ v: k, t: B3D.RAMP_NAMES[k] })),
      }, S.style.ramp)
      + TK.field({ key: 'style.opacity', label: '透明度', type: 'range', min: 0.3, max: 1, step: 0.02 }, S.style.opacity)
      + TK.field({ key: 'style.edge', label: '柱边颜色', type: 'color' }, S.style.edge)
      + TK.field({ key: 'style.edgeW', label: '柱边粗细', type: 'range', min: 0, max: 2, step: 0.1 }, S.style.edgeW))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 460 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 340 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="b4-preset">参数复原</button>'
    + '<button class="btn sm primary" id="b4-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：把一张"行 × 列"的表立起来。'
      + '每格一根柱子，<b>高度</b>是数值，<b>颜色</b>也是数值（色带），'
      + '于是高低和冷暖说的是同一件事 —— 颜色只是让高低更容易扫。</p>'
    + '<p><b>别当第二变量读</b>：颜色不是独立维度，红=高、蓝=低是必然的。'
      + '要同时表达两个变量，请用分组色（如 3D 气泡图）或分面。</p>'
    + '<p><b>数据格式</b>：首列行名，其余列为系列。数值 ≤ 0 或缺失的格子不画柱，但行列保留。'
      + '行数多时（>25 行）建议把「柱间隙」调大、或减少系列，否则后排会被前排挡住。</p>'
    + '<p><b>遮挡</b>：3D 柱是"体"，后排柱子会被前排挡住一部分，这是投影的必然结果。'
      + '要看准确数值请旋转视角（右侧「水平 / 俯仰视角」），或回到 2D 热图 / 分组柱状图。</p>'
    + '<p><b>边界</b>：3D 会带来视觉夸大 —— 同一高度在不同纵深位置看起来不一样长。'
      + '这张图适合看<b>整体形态与排序</b>，不适合精确比较相邻两格。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, head, numTxt) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:150px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numTxt ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows, nColMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 8);
    const nRow = Math.min(rows.length - 1, 12);
    let h = '<div style="max-height:230px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, false, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 12 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#b4-grid');
    if (el) el.innerHTML = gridOf(S.t1, 8);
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
    const ta = view.querySelector('#b4-text');
    try {
      S.t1 = parseText(ta ? ta.value : '');
      S.data = B3D.parseRows(S.t1);
      renderGrid();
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
      ui.setPlot(B3D.render(S.data, S.style));
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">柱 <b>' + d.nR * d.nC + '</b></span>'
      + '<span class="chip">行 <b>' + d.nR + '</b></span>'
      + '<span class="chip">列 <b>' + d.nC + '</b></span>'
      + '<span class="chip">数值 <b>' + d.vmin + '–' + d.vmax + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nR + ' 行 × ' + d.nC + ' 列，共 ' + (d.nR * d.nC) + ' 根柱子；'
      + '数值 ' + d.vmin + '–' + d.vmax + '；柱高按数值归一化，颜色按高度走色带。'
      + ' 视角 ' + Math.round(S.style.azim) + '° / ' + Math.round(S.style.elev) + '°。');
  }

  /* ---------------- 数据入口 ---------------- */
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/bar3d/demo_data.json')).json();
      const ta = view.querySelector('#b4-text');
      if (ta) ta.value = d.rows.map((r) => r.join('\t')).join('\n');
      const msg = view.querySelector('#b4-msg');
      if (msg) msg.innerHTML = '示例数据：' + (d.rows.length - 1) + ' 行 × '
        + (d.rows[0].length - 1) + ' 个系列（X1…X20 × A…G）。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      const ta = view.querySelector('#b4-text');
      if (ta) ta.value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#b4-run').addEventListener('click', run);
  view.querySelector('#b4-demo').addEventListener('click', loadDemo);
  view.querySelector('#b4-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(B3D.toCsv(S.data), 'bar3d_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#b4-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#b4-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#b4-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#b4-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.bar3d.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#b4-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#b4-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());

  ui.onExport(() => 'bar3d_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.bar3d.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
