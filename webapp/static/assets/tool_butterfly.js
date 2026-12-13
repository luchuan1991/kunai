/* 蝶形并列柱状图页面（数据作图 → 基础分析 → 条形/柱状）
 *
 * 两张表共用 Group 列：左表画在左边、右表画在右边，各自一把刻度。
 * 图形设置五组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 */
Pages.tool_butterfly = function (view, it) {
  const S = {
    rowsL: null, rowsR: null, data: null,
    style: Object.assign({}, BFB.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '蝶形并列柱状图',
    sub: '同一列分组、左右两套指标：左边一把尺、右边一把尺',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>数据一（画在左侧）</b></div>'
    + '<textarea class="tk-input tk-area" id="bf-l" spellcheck="false" wrap="off" style="height:104px" '
    + 'placeholder="首列分组，其余列指标（可带表头）：&#10;Group&#9;C&#9;N&#10;Wheat straw&#9;7.58&#9;36.69"></textarea>'
    + '<div class="tk-drop" id="bf-drop-l" style="margin-top:4px">拖入 / 点击选择左表文件（csv、txt、xlsx、xls）</div>'
    + '<div class="tk-sec" style="margin-top:14px"><b>数据二（画在右侧）</b></div>'
    + '<textarea class="tk-input tk-area" id="bf-r" spellcheck="false" wrap="off" style="height:104px" '
    + 'placeholder="首列分组，其余列指标；首列要与数据一完全一致：&#10;Group&#9;H&#9;K&#10;Wheat straw&#9;20.68&#9;79.55"></textarea>'
    + '<div class="tk-drop" id="bf-drop-r" style="margin-top:4px">拖入 / 点击选择右表文件（csv、txt、xlsx、xls）</div>'
    + '<div class="tk-row" style="margin-top:10px"><button class="btn sm primary" id="bf-run">开始做图</button>'
    + '<button class="btn sm" id="bf-demo">示例数据</button>'
    + '<button class="btn sm" id="bf-csv">导出数据表</button></div>'
    + '<div class="tk-hint" id="bf-msg">两表首列必须一致；组名对不上时以左表为准，并在状态栏提示缺组。</div>'
    + '<div id="bf-grid"></div>');

  /* ---------------- 页签 2：图形设置（五组） ---------------- */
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
      + TK.field({ key: 'style.groupLabelSize', label: '分组名字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.groupLabelSize)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.axisTitleSize)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.valSize', label: '数值字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.valSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="bf-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('图形设置',
      TK.field({ key: 'style.xlabL', label: '左轴标题', type: 'text', ph: 'type1' }, S.style.xlabL)
      + TK.field({ key: 'style.xlabR', label: '右轴标题', type: 'text', ph: 'type2' }, S.style.xlabR)
      + TK.field({
        key: 'style.sideLayout', label: '两侧条高', type: 'select',
        tip: '统一条高：少指标的一侧居中，两侧厚度一致；各侧铺满：平台原样，指标少的一侧条更粗。',
        options: [{ v: 'fill', t: '各侧铺满（平台原样）' }, { v: 'even', t: '统一条高（居中）' }],
      }, S.style.sideLayout)
      + TK.field({ key: 'style.barRatio', label: '柱高比例', type: 'range', min: 0.2, max: 0.95, step: 0.02 }, S.style.barRatio)
      + TK.field({ key: 'style.bandPad', label: '带内边距', type: 'range', min: 0, max: 0.4, step: 0.02 }, S.style.bandPad)
      + TK.field({
        key: 'style.groupOrder', label: '组顺序', type: 'select',
        tip: '平台默认把表里第一行画在最下面（倒序）；想按表里从上到下排就切「原表顺序」。',
        options: [{ v: 'reverse', t: '倒序（首行在最下）' }, { v: 'data', t: '原表顺序' }],
      }, S.style.groupOrder)
      + TK.field({ key: 'style.tickIntervals', label: '刻度分段', type: 'range', min: 2, max: 8, step: 1 }, S.style.tickIntervals)
      + TK.field({ key: 'style.bandSep', label: '组间虚线', type: 'switch' }, S.style.bandSep)
      + TK.field({ key: 'style.frame', label: '外框', type: 'switch' }, S.style.frame)
      + TK.field({ key: 'style.showValues', label: '标数值', type: 'switch' }, S.style.showValues)
      + TK.field({ key: 'style.valDigits', label: '数值小数位', type: 'range', min: 0, max: 3, step: 1 }, S.style.valDigits)
      + TK.field({
        key: 'style.legendPlace', label: '图例位置', type: 'select',
        tip: '内侧靠中线：与平台原样一致，但会压住靠零线的一段柱子。',
        options: [{ v: 'bottom', t: '底部（左右各一组）' }, { v: 'inner', t: '内侧靠中线' }, { v: 'none', t: '不显示' }],
      }, S.style.legendPlace))
    + sec('图形颜色',
      TK.field({
        key: 'style.scheme', label: '配色方案', type: 'select',
        tip: '换方案会重置下面每个指标的颜色；也可逐个改。',
        options: Object.keys(BFB.SCHEME_NAMES).map((k) => ({ v: k, t: BFB.SCHEME_NAMES[k] })),
      }, S.style.scheme)
      + '<div id="bf-colors" style="margin-top:6px"></div>'
      + '<div class="tk-row"><button class="btn sm" id="bf-reset-color">按方案取色</button></div>'
      + '<div class="tk-hint">左表指标与右表指标各自一组；同一颜色出现在两侧不代表同一指标。</div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 560 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="bf-preset">参数复原</button>'
    + '<button class="btn sm primary" id="bf-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：两份「Group + 若干指标」的表，共用同一列分组。左表画在零线左侧、'
      + '右表画在右侧，每组一条横带，组间虚线分隔 —— 一张图里同时看两套指标，不用来回翻两张图。</p>'
    + '<p><b>最要紧的一条：左右两把尺不一样</b>。左半按左表最大值定刻度、右半按右表最大值定刻度，'
      + '所以左边 40 和右边 80 可能画得一样长。<b>不要跨中线比像素长短</b>，要跨侧比较就自己换算，'
      + '或把两侧刻度调成同一上限（手动改 max 不在本卡范围内，建议直接看数值）。</p>'
    + '<p><b>两侧指标不同，不做逐行对齐</b>：左侧 5 个指标、右侧 2 个指标时，右侧两根在带内居中、'
      + '厚度与左侧一致。若切成「各侧铺满」，右侧会变粗 —— 那是平台原样的画法，但条粗不编码任何含义。</p>'
    + '<p><b>组顺序</b>：默认倒序（表里第一行画在最下面），与平台示例一致；想按表内顺序就切「原表顺序」。</p>'
    + '<p><b>组名对不上</b>：以左表分组为准，右表缺的组按 0 处理，状态栏会列出缺了哪些组 —— '
      + '出现这种提示说明两表没对齐，先回去查数据，不要直接拿去投稿。</p>'
    + '<p><b>颜色</b>：只标识指标。左右各一套配色，同一颜色在两侧出现不代表同一指标。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, numTxt) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:130px;overflow:hidden;text-overflow:ellipsis;'
    + 'color:#4a5262;' + (numTxt ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows, nColMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:8px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 3);
    const nRow = Math.min(rows.length - 1, 6);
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
    const el = view.querySelector('#bf-grid');
    if (!el) return;
    el.innerHTML = '<div style="display:flex;gap:10px;margin-top:10px">'
      + '<div style="flex:1"><div class="tk-hint">数据一（左）</div>' + gridOf(S.rowsL, 3) + '</div>'
      + '<div style="flex:1"><div class="tk-hint">数据二（右）</div>' + gridOf(S.rowsR, 3) + '</div>'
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
      S.rowsL = parseText(view.querySelector('#bf-l').value);
      S.rowsR = parseText(view.querySelector('#bf-r').value);
      const L = BFB.parseTable(S.rowsL);
      const R = BFB.parseTable(S.rowsR);
      S.data = BFB.combine(L, R);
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
      ui.setPlot(BFB.render(S.data, S.style));
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">分组 <b>' + d.n + '</b></span>'
      + '<span class="chip">左 <b>' + d.left.series.length + '</b> 指标 / 轴 0–' + d.lAxis + '</span>'
      + '<span class="chip">右 <b>' + d.right.series.length + '</b> 指标 / 轴 0–' + d.rAxis + '</span>'
      + (d.warnings.length ? '<span class="chip warn">组不一致</span>' : ''));
    ui.setStatus('左右各 ' + d.left.series.length + ' / ' + d.right.series.length + ' 个指标，'
      + d.n + ' 个分组；左侧刻度 0–' + d.lAxis + '、右侧 0–' + d.rAxis
      + '（两把尺不同，别跨中线比长度）'
      + (d.warnings.length ? '；' + d.warnings.join('；') : '') + '。');
  }

  /* ---------------- 颜色槽 ---------------- */
  function renderColorSlots() {
    const box = view.querySelector('#bf-colors');
    if (!box || !S.data) return;
    const sides = [['left', '左表指标', S.data.left.series], ['right', '右表指标', S.data.right.series]];
    let h = '';
    sides.forEach((cfg) => {
      h += '<div class="tk-hint" style="margin:6px 0 2px">' + cfg[1] + '</div>';
      cfg[2].forEach((name, k) => {
        const col = BFB.colorOf(S.style, cfg[0], name, k);
        h += '<div class="tk-field"><label title="' + TK.esc(name) + '">' + TK.esc(name) + '</label>'
          + '<input type="color" data-gcol="' + cfg[0] + '|' + TK.esc(name) + '" value="' + col + '" '
          + 'style="width:44px;height:22px;padding:0;border:1px solid #d7dce6;border-radius:4px;background:#fff"></div>';
      });
    });
    box.innerHTML = h;
    box.querySelectorAll('[data-gcol]').forEach((el) => {
      el.addEventListener('input', () => {
        const parts = el.dataset.gcol.split('|');
        const map = parts[0] === 'left' ? 'leftColors' : 'rightColors';
        S.style[map] = Object.assign({}, S.style[map]);
        S.style[map][parts[1]] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 数据入口 ---------------- */
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/butterfly/demo_data.json')).json();
      view.querySelector('#bf-l').value = d.left.map((r) => r.join('\t')).join('\n');
      view.querySelector('#bf-r').value = d.right.map((r) => r.join('\t')).join('\n');
      const msg = view.querySelector('#bf-msg');
      if (msg) msg.innerHTML = '示例数据：' + (d.left.length - 1) + ' 个分组；左表 5 个指标（C / N / Hemicelluloses / Cellulose / Lignin）、'
        + '右表 2 个（H / K）。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file, side) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      view.querySelector(side === 'left' ? '#bf-l' : '#bf-r').value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#bf-run').addEventListener('click', run);
  view.querySelector('#bf-demo').addEventListener('click', loadDemo);
  view.querySelector('#bf-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(BFB.toCsv(S.data), 'butterfly_bar_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#bf-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#bf-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  view.querySelector('#bf-reset-color').addEventListener('click', () => {
    S.style.leftColors = {};
    S.style.rightColors = {};
    renderColorSlots();
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#bf-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorSlots();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#bf-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.butterfly.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#bf-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#bf-drop-l'), '.xlsx,.xls,.csv,.tsv,.txt', (f) => ingest(f, 'left'));
  Tools.dropzone(view.querySelector('#bf-drop-r'), '.xlsx,.xls,.csv,.tsv,.txt', (f) => ingest(f, 'right'));

  ui.bind(S, (path) => {
    if (path === 'style.scheme') {
      S.style.leftColors = {};
      S.style.rightColors = {};
      renderColorSlots();
    }
    paint();
  });

  ui.onExport(() => 'butterfly_bar_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.butterfly.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
