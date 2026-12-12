/* 包珠图页面（科研作图 → 基础分析 → 气泡图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，图形设置四组：
 * 文本样式 / 标题设置 / 图形设置 / 图形颜色。
 */
Pages.tool_packbubble = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, PBC.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '包珠图',
    sub: '圆套圆：外圈是总览，中间层是分组，里层珠子按数值定大小',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>把表格粘进来</b></div>'
    + '<textarea class="tk-input tk-area" id="pb-text" spellcheck="false" wrap="off" style="height:132px" '
    + 'placeholder="若干分组列 + 最后一列数值（可带表头）：&#10;name&#9;A&#9;B&#9;C&#9;Value&#10;a&#9;A1&#9;B1&#9;cns1&#9;49336"></textarea>'
    + '<div class="tk-drop" id="pb-drop" style="margin-top:6px">或拖入 / 点击选择文件（csv、txt、xlsx、xls）</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="pb-run">开始做图</button>'
    + '<button class="btn sm" id="pb-demo">示例数据</button>'
    + '<button class="btn sm" id="pb-csv">导出数据表</button></div>'
    + '<div class="tk-hint" id="pb-msg">最后一列是数值（决定珠子面积），前面各列是层级（A → B → C）。'
    + '首列若每行都一样（如全是 a），会被当成叶名占位、不参与分层。</div>'
    + '<div id="pb-grid"></div>');

  /* ---------------- 页签 2：图形设置（四组） ---------------- */
  let secSeq = 0;
  function sec(title, body) {
    return '<details class="wsec"' + (secSeq++ === 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times New Roman' },
          { v: 'Microsoft YaHei', t: '微软雅黑' }],
      }, S.style.font)
      + TK.field({
        key: 'style.labelMode', label: '珠子标签', type: 'select',
        tip: '珠子太小时会自动省略，改「最小标签半径」可放宽或收紧。',
        options: [{ v: 'name', t: '名称' }, { v: 'value', t: '数值' },
          { v: 'both', t: '名称 + 数值' }, { v: 'none', t: '不显示' }],
      }, S.style.labelMode)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.minLabelR', label: '最小标签半径', type: 'range', min: 4, max: 24, step: 1 }, S.style.minLabelR)
      + TK.field({ key: 'style.leafTextColor', label: '标签颜色', type: 'color' }, S.style.leafTextColor)
      + TK.field({ key: 'style.showLevelName', label: '显示层级名', type: 'switch' }, S.style.showLevelName)
      + TK.field({ key: 'style.levelNameSize', label: '层级名字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.levelNameSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="pb-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('图形设置',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height)
      + TK.field({
        key: 'style.pad', label: '层间余量', type: 'range', min: 0, max: 0.2, step: 0.01,
        tip: '父圆相对子圆包络多留多少空，0 表示刚好贴住。',
      }, S.style.pad)
      + TK.field({ key: 'style.strokeW', label: '描边粗细', type: 'range', min: 0, max: 4, step: 0.1 }, S.style.strokeW)
      + TK.field({ key: 'style.stroke', label: '描边颜色', type: 'color' }, S.style.stroke)
      + TK.field({ key: 'style.showRoot', label: '显示最外层圆', type: 'switch' }, S.style.showRoot)
      + TK.field({ key: 'style.legend', label: '显示层级图例', type: 'switch' }, S.style.legend))
    + sec('图形颜色',
      TK.field({
        key: 'style.ramp', label: '配色方案', type: 'select',
        tip: '由外到内逐层加深；叶子（最内层）默认白色。',
        options: Object.keys(PBC.RAMP_NAMES).map((k) => ({ v: k, t: PBC.RAMP_NAMES[k] })),
      }, S.style.ramp)
      + TK.field({ key: 'style.leafFill', label: '叶子颜色', type: 'color' }, S.style.leafFill)
      + TK.field({ key: 'style.opacity', label: '整体透明度', type: 'range', min: 0.3, max: 1, step: 0.02 }, S.style.opacity))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="pb-preset">参数复原</button>'
    + '<button class="btn sm primary" id="pb-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：一颗大衣明珠里套着几颗中珠，中珠里再套小珠。'
      + '最外圈是总体，中间层是分组（A），再往里是子组（B），最里面的白珠是叶子（C），'
      + '叶子的<b>面积按数值分配</b>，父圆的大小由里面的珠子撑出来。</p>'
    + '<p><b>为什么用面积</b>：圆看起来大一圈，面积是大的四倍。所以半径按 √值 映射，'
      + '否则一个极值就能把其余珠子压成芝麻。</p>'
    + '<p><b>数据格式</b>：前面若干列是层级（顺序即由外到内），最后一列必须是数值。'
      + '首列如果每行都相同（示例里是 name 全是 a），会被当成叶名占位、自动跳过；'
      + '数值缺失的行整行丢弃，状态栏报实际珠子数。</p>'
    + '<p><b>排布说明</b>：珠子位置是算法排的（螺旋起始 + 收缩消重叠），保证不互相压住，'
      + '但<b>不保证最优解</b> —— 同样的数据换个层级顺序，图会不一样。'
      + '层级顺序有业务含义（如 大类 → 亚类 → 具体条目），别为了"排得好看"随意调换。</p>'
    + '<p><b>边界</b>：面积只能读"相对大小"，读不出"是另一个的几倍"那么精确；'
      + '珠子数量多、数值差异大时，小珠会小到看不见，这时该换成条形图或树图，而不是硬塞进包珠图。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, numTxt) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:150px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numTxt ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows, nColMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 5);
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
    const el = view.querySelector('#pb-grid');
    if (el) el.innerHTML = gridOf(S.t1, 5);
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
    const ta = view.querySelector('#pb-text');
    try {
      S.t1 = parseText(ta ? ta.value : '');
      S.data = PBC.parseRows(S.t1);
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
      ui.setPlot(PBC.render(S.data, S.style));
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">珠子 <b>' + d.n + '</b></span>'
      + '<span class="chip">层级 <b>' + d.depth + '</b></span>'
      + '<span class="chip">分组 <b>' + d.root.children.length + '</b></span>'
      + '<span class="chip">最大 <b>' + d.vmax + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.n + ' 个珠子，' + d.depth + ' 层（' + d.levels.join(' → ') + '）；'
      + '最外层 ' + d.root.children.length + ' 组；数值 ' + d.vmin + '–' + d.vmax
      + '，面积按 √值 分配，父圆由子圆包络撑出。');
  }

  /* ---------------- 数据入口 ---------------- */
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/packbubble/demo_data.json')).json();
      const text = d.rows.map((r) => r.join('\t')).join('\n');
      const ta = view.querySelector('#pb-text');
      if (ta) ta.value = text;
      const msg = view.querySelector('#pb-msg');
      if (msg) msg.innerHTML = '示例数据：' + (d.rows.length - 1) + ' 个珠子，'
        + '层级 A（7 组）→ B（10 组）→ C（叶）。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      const ta = view.querySelector('#pb-text');
      if (ta) ta.value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#pb-run').addEventListener('click', run);
  view.querySelector('#pb-demo').addEventListener('click', loadDemo);
  view.querySelector('#pb-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(PBC.toCsv(S.data), 'pack_bubble_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#pb-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#pb-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#pb-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#pb-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.packbubble.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#pb-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#pb-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());

  ui.onExport(() => 'pack_bubble_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.packbubble.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
