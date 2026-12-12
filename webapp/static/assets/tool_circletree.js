/* 圆形树图页面（科研作图 → 基础分析 → 气泡图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，图形设置五组：
 * 图表设置 / 标题设置 / 标签设置 / 图例设置 / 图形颜色。
 */
Pages.tool_circletree = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, CTC.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '圆形树图',
    sub: '一组一圈，圈里的小圆按数值定大小；看结构也看占比',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>把表格粘进来</b></div>'
    + '<textarea class="tk-input tk-area" id="ct-text" spellcheck="false" wrap="off" style="height:132px" '
    + 'placeholder="三列：分组 / 名称 / 数值（可带表头）：&#10;group&#9;name&#9;value&#10;A&#9;A1&#9;1223"></textarea>'
    + '<div class="tk-drop" id="ct-drop" style="margin-top:6px">或拖入 / 点击选择文件（csv、txt、xlsx、xls）</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="ct-run">开始做图</button>'
    + '<button class="btn sm" id="ct-demo">示例数据</button>'
    + '<button class="btn sm" id="ct-csv">导出数据表</button></div>'
    + '<div class="tk-hint" id="ct-msg">第 1 列分组（决定大圆与颜色）、第 2 列名称（写在叶圆里）、'
    + '第 3 列数值（决定叶圆大小）。只有一列分组时就是单圈。</div>'
    + '<div id="ct-grid"></div>');

  /* ---------------- 页签 2：图形设置（五组） ---------------- */
  let secSeq = 0;
  function sec(title, body) {
    return '<details class="wsec"' + (secSeq++ === 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 380 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 340 }, S.style.height)
      + TK.field({
        key: 'style.pad', label: '圈内留白', type: 'range', min: 0, max: 0.3, step: 0.01,
        tip: '大圆比里面小圆的包络多留多少空。',
      }, S.style.pad)
      + TK.field({
        key: 'style.groupGap', label: '组间距', type: 'range', min: 0, max: 0.3, step: 0.01,
      }, S.style.groupGap)
      + TK.field({ key: 'style.leafStroke', label: '叶圆描边', type: 'range', min: 0, max: 4, step: 0.2 }, S.style.leafStroke)
      + TK.field({
        key: 'style.showGroupName', label: '圈上标组名', type: 'switch',
        tip: '组名写在圈顶部内侧，圈小的时候会挤，默认关。',
      }, S.style.showGroupName))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="ct-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('标签设置',
      TK.field({
        key: 'style.labelMode', label: '标签内容', type: 'select',
        options: [{ v: 'name', t: '名称' }, { v: 'value', t: '数值' },
          { v: 'both', t: '名称 + 数值' }, { v: 'none', t: '不显示' }],
      }, S.style.labelMode)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 5, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.labelColor', label: '标签颜色', type: 'color' }, S.style.labelColor)
      + TK.field({ key: 'style.minLabelR', label: '最小标签半径', type: 'range', min: 4, max: 24, step: 1 }, S.style.minLabelR)
      + '<div class="tk-field"><label>标签加粗</label>'
      + '<button class="btn sm' + (S.style.labelBold ? ' primary' : '') + '" id="ct-lbold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendValue', label: '图例显示合计', type: 'switch' }, S.style.legendValue)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(CTC.PALETTE_NAMES).map((k) => ({ v: k, t: CTC.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + TK.field({
        key: 'style.tint', label: '大圆比叶圆浅多少', type: 'range', min: 0, max: 0.9, step: 0.02,
        tip: '0 表示大圆和小圆同色，只能靠描边分辨；0.6 左右比较清爽。',
      }, S.style.tint)
      + TK.field({ key: 'style.opacity', label: '整体透明度', type: 'range', min: 0.3, max: 1, step: 0.02 }, S.style.opacity)
      + TK.field({
        key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times New Roman' },
          { v: 'Microsoft YaHei', t: '微软雅黑' }],
      }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ct-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ct-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：两个层级。外层每个大圆是一组，分组用颜色区分；'
      + '里层每个小圆是一条明细，<b>面积按数值分配</b>，名称写在圆里。'
      + '一眼能看出"哪组东西多、组里哪几项占大头"。</p>'
    + '<p><b>面积怎么读</b>：小圆半径按 √值 映射，看着大两倍的圆，值大约是四倍。'
      + '大圆的面积里含着空隙，<b>不能拿大圆面积去反推合计值</b> —— 合计放在图例里（可关）。</p>'
    + '<p><b>数据格式</b>：三列 group / name / value。同组的多行会被塞进同一个大圆；'
      + '只有一组时就是单圈。数值缺失的行整行跳过。</p>'
    + '<p><b>排布说明</b>：小圆的位置是算法排的（黄金角起步 + 收缩消重叠 + 切向滑动），'
      + '保证互不压住，但不保证数学最优 —— 同一份数据每次结果一致，换个配色或尺寸会重新排。</p>'
    + '<p><b>边界</b>：圆面积只适合读"相对大小"，读不出精确倍数；'
      + '项目太多时小圆会小到放不下标签（默认自动省略），这时该换成树图或条形图。</p>'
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
    const el = view.querySelector('#ct-grid');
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
    const ta = view.querySelector('#ct-text');
    try {
      S.t1 = parseText(ta ? ta.value : '');
      S.data = CTC.parseRows(S.t1);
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
      ui.setPlot(CTC.render(S.data, S.style));
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">明细 <b>' + d.n + '</b></span>'
      + '<span class="chip">分组 <b>' + d.groups.length + '</b></span>'
      + '<span class="chip">最大 <b>' + d.vmax + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.n + ' 条明细，' + d.groups.length + ' 个分组（' + d.groups.join(' / ') + '）；'
      + '数值 ' + d.vmin + '–' + d.vmax + '，叶圆半径按 √数值 映射；'
      + '各组合计：' + d.groups.map((g) => g + '=' + Math.round(d.totals[g])).join('，') + '。');
  }

  /* ---------------- 数据入口 ---------------- */
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/circletree/demo_data.json')).json();
      const ta = view.querySelector('#ct-text');
      if (ta) ta.value = d.rows.map((r) => r.join('\t')).join('\n');
      const msg = view.querySelector('#ct-msg');
      if (msg) msg.innerHTML = '示例数据：' + (d.rows.length - 1) + ' 条明细，A / B / C / D 四组。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      const ta = view.querySelector('#ct-text');
      if (ta) ta.value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#ct-run').addEventListener('click', run);
  view.querySelector('#ct-demo').addEventListener('click', loadDemo);
  view.querySelector('#ct-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(CTC.toCsv(S.data), 'circle_tree_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#ct-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#ct-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  view.querySelector('#ct-lbold').addEventListener('click', () => {
    S.style.labelBold = !S.style.labelBold;
    view.querySelector('#ct-lbold').classList.toggle('primary', S.style.labelBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ct-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ct-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.circletree.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#ct-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
    const b2 = view.querySelector('#ct-lbold');
    if (b2) b2.classList.toggle('primary', !!S.style.labelBold);
  }

  Tools.dropzone(view.querySelector('#ct-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());

  ui.onExport(() => 'circle_tree_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.circletree.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
