/* 泡泡池图页面（科研作图 → 基础分析 → 气泡图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，图形设置五组：
 * 图表设置 / 标题设置 / 标签设置 / 图例设置 / 图形颜色。
 */
Pages.tool_bubblepool = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, BPO.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '泡泡池图',
    sub: '没有坐标轴的柱状图：柱子换成泡泡，面积代表数值',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>把表格粘进来</b></div>'
    + '<textarea class="tk-input tk-area" id="bp-text" spellcheck="false" wrap="off" style="height:132px" '
    + 'placeholder="三列：分组 / 名称 / 数值（可带表头）：&#10;group&#9;name&#9;value&#10;A&#9;A1&#9;1223"></textarea>'
    + '<div class="tk-drop" id="bp-drop" style="margin-top:6px">或拖入 / 点击选择文件（csv、txt、xlsx、xls）</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="bp-run">开始做图</button>'
    + '<button class="btn sm" id="bp-demo">示例数据</button>'
    + '<button class="btn sm" id="bp-csv">导出数据表</button></div>'
    + '<div class="tk-hint" id="bp-msg">第 1 列分组（决定颜色，可省）、第 2 列名称（写在泡泡里）、'
    + '第 3 列数值（决定泡泡面积）。</div>'
    + '<div id="bp-grid"></div>');

  /* ---------------- 页签 2：图形设置（五组） ---------------- */
  let secSeq = 0;
  function sec(title, body) {
    return '<details class="wsec"' + (secSeq++ === 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height)
      + TK.field({
        key: 'style.gap', label: '泡泡间隙', type: 'range', min: 0, max: 0.3, step: 0.01,
        tip: '排布时按放大后的半径算位置，绘制仍按原半径，于是留出白缝。',
      }, S.style.gap)
      + TK.field({ key: 'style.strokeW', label: '白色描边', type: 'range', min: 0, max: 4, step: 0.2 }, S.style.strokeW)
      + TK.field({ key: 'style.pool', label: '铺一层池底', type: 'switch' }, S.style.pool)
      + TK.field({ key: 'style.poolColor', label: '池底颜色', type: 'color' }, S.style.poolColor)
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
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="bp-bold" '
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
      + '<button class="btn sm' + (S.style.labelBold ? ' primary' : '') + '" id="bp-lbold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendValue', label: '图例显示合计', type: 'switch' }, S.style.legendValue)
      + TK.field({ key: 'style.legendTitle', label: '图例标题', type: 'text', ph: '留空则不画' }, S.style.legendTitle)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(BPO.PALETTE_NAMES).map((k) => ({ v: k, t: BPO.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + TK.field({ key: 'style.opacity', label: '整体透明度', type: 'range', min: 0.3, max: 1, step: 0.02 }, S.style.opacity))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="bp-preset">参数复原</button>'
    + '<button class="btn sm primary" id="bp-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：把柱状图竖过来的另一种做法 —— 没有轴，每根柱子变成一个泡泡，'
      + '<b>面积</b>代表数值，颜色代表分组，名字写在泡泡里。适合"一屏看完一堆类别的大小对比"，'
      + '不适合读数。</p>'
    + '<p><b>面积怎么读</b>：半径按 √值 映射，看着大两倍的泡泡，值大约是四倍。'
      + '人对面积的目测误差很大，要精确比较请看标签、悬停提示，或者换回条形图。</p>'
    + '<p><b>数据格式</b>：三列 group / name / value。分组列可以不要（全同色）；'
      + '数值缺失的行整行跳过。类别太多（>60）泡泡会小到放不下字。</p>'
    + '<p><b>排布</b>：位置由算法排（共享库 Pack2D：黄金角起步 + 收缩消重叠 + 切向滑动），'
      + '保证互不压住，但不保证形状最优 —— 同一份数据每次结果一致，换个尺寸会重新排。</p>'
    + '<p><b>边界</b>：泡泡池没有排序轴，<b>位置不编码任何信息</b>，别按位置读出"趋势"；'
      + '它只回答"谁大谁小、各占多少"，不回答"随什么变化"。</p>'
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
    const el = view.querySelector('#bp-grid');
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
    const ta = view.querySelector('#bp-text');
    try {
      S.t1 = parseText(ta ? ta.value : '');
      S.data = BPO.parseRows(S.t1);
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
      ui.setPlot(BPO.render(S.data, S.style));
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">泡泡 <b>' + d.n + '</b></span>'
      + '<span class="chip">分组 <b>' + (d.groups.length || '无') + '</b></span>'
      + '<span class="chip">最大 <b>' + d.vmax + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.n + ' 个泡泡' + (d.groups.length ? '，' + d.groups.length + ' 个分组（'
      + d.groups.join(' / ') + '）' : '，未分组') + '；数值 ' + d.vmin + '–' + d.vmax
      + '，合计 ' + Math.round(d.total) + '；泡泡面积按数值等比例分配。');
  }

  /* ---------------- 数据入口 ---------------- */
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/bubblepool/demo_data.json')).json();
      const ta = view.querySelector('#bp-text');
      if (ta) ta.value = d.rows.map((r) => r.join('\t')).join('\n');
      const msg = view.querySelector('#bp-msg');
      if (msg) msg.innerHTML = '示例数据：' + (d.rows.length - 1) + ' 个泡泡，A / B / C / D 四组。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      const ta = view.querySelector('#bp-text');
      if (ta) ta.value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#bp-run').addEventListener('click', run);
  view.querySelector('#bp-demo').addEventListener('click', loadDemo);
  view.querySelector('#bp-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(BPO.toCsv(S.data), 'bubble_pool_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#bp-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#bp-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  view.querySelector('#bp-lbold').addEventListener('click', () => {
    S.style.labelBold = !S.style.labelBold;
    view.querySelector('#bp-lbold').classList.toggle('primary', S.style.labelBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#bp-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#bp-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.bubblepool.style', JSON.stringify(S.style));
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
    const b2 = view.querySelector('#bp-lbold');
    if (b2) b2.classList.toggle('primary', !!S.style.labelBold);
  }

  Tools.dropzone(view.querySelector('#bp-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());

  ui.onExport(() => 'bubble_pool_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.bubblepool.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
