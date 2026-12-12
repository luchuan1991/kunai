/* 分组棒棒糖图·阶梯 页面（科研作图 → 棒棒糖图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片五组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 * 数据：A=分组名、B=X、C=数值；同一 X 下各分组从 0 起逐级往上接成一把阶梯。
 */
Pages.tool_lolstack = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, LOLS.DEFAULT_STYLE) };
  const ui = TK.shell(view, {
    title: it.name || '分组棒棒糖图·阶梯',
    sub: '3 列 分组/X/数值：同一 X 下各组从 0 起一级一级往上接，点的高度就是该组的数值',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ls-name">文件名</label>'
    + '<input id="ls-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ls-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ls-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="lsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">三列：A=分组名（如 AA / BB）、B=X 类别（如 9 / 13）、'
    + 'C=数值。同一 X 下按分组出现的先后从 0 往上接。首行是列名。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ls-dims" style="margin:0"></span></div>'
    + '<div id="ls-grid"></div>'
    + '<div class="tk-hint" id="ls-msg">三列数据：分组 + X + 数值。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ls-run">上传</button>'
    + '<button class="btn sm" id="ls-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({ key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times New Roman' },
          { v: 'Microsoft YaHei', t: '微软雅黑' }] }, S.style.font)
      + TK.field({ key: 'style.baseSize', label: '字号', type: 'range', min: 8, max: 20, step: 0.5,
        tip: '刻度数字与 X 类别名共用这个字号；改大后左侧刻度留白会自动加宽。' }, S.style.baseSize)
      + TK.field({ key: 'style.labelBold', label: '刻度加粗', type: 'switch' }, S.style.labelBold)
      + TK.field({ key: 'style.textColor', label: '文字颜色', type: 'color' }, S.style.textColor))
    + sec('标题设置',
      TK.field({ key: 'style.titleOn', label: '显示标题', type: 'switch',
        tip: '原卡片没有标题，默认关闭。' }, S.style.titleOn)
      + TK.field({ key: 'style.title', label: '标题文字', type: 'text', ph: '留空则不显示' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 28, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold))
    + sec('图形设置',
      TK.field({ key: 'style.stemW', label: '棒棒粗细', type: 'range', min: 0.5, max: 10, step: 0.5 }, S.style.stemW)
      + TK.field({ key: 'style.dotR', label: '圆点大小', type: 'range', min: 2, max: 16, step: 0.5 }, S.style.dotR)
      + TK.field({ key: 'style.dotStrokeW', label: '圆点描边', type: 'range', min: 0, max: 3, step: 0.25,
        tip: '0 = 实心点（原卡片）。相邻两级贴得很近时可加白描边分开。' }, S.style.dotStrokeW)
      + TK.field({ key: 'style.dotStroke', label: '描边颜色', type: 'color' }, S.style.dotStroke)
      + TK.field({ key: 'style.gridOn', label: '显示网格', type: 'switch' }, S.style.gridOn)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.axisColor', label: '轴脊颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.axisW', label: '轴脊粗细', type: 'range', min: 0.5, max: 4, step: 0.2 }, S.style.axisW)
      + TK.field({ key: 'style.tickOn', label: '刻度线', type: 'switch' }, S.style.tickOn)
      + TK.field({ key: 'style.tickLen', label: '刻度线长度', type: 'range', min: 0, max: 12, step: 1 }, S.style.tickLen)
      + TK.field({ key: 'style.xTitle', label: 'X 轴标题', type: 'text', ph: '留空则不显示' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text', ph: '留空则不显示' }, S.style.yTitle)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 10, max: 26, step: 0.5 }, S.style.axisTitleSize)
      + '<div class="tk-hint" style="margin:2px 0 6px">Y 轴留空 = 自动：0 起，按 4–7 段挑整齐步长。</div>'
      + TK.field({ key: 'style.yMax', label: 'Y 最大值', type: 'number', num: true, ph: '自动' }, S.style.yMax)
      + TK.field({ key: 'style.yStep', label: 'Y 刻度间隔', type: 'number', num: true, ph: '自动' }, S.style.yStep)
      + TK.field({ key: 'style.legendOn', label: '显示图例', type: 'switch' }, S.style.legendOn)
      + TK.field({ key: 'style.legendPos', label: '图例位置', type: 'select',
        options: [{ v: 'out', t: '图外右侧' }, { v: 'in', t: '图内右上' }] }, S.style.legendPos)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 8, max: 20, step: 0.5 }, S.style.legendSize))
    + sec('图形颜色',
      '<div class="tk-hint" style="margin:0 0 6px">每个分组一个色块，改完立即重画；'
      + '同一分组的线段与圆点一起变。</div>'
      + '<div id="ls-list"><div class="tk-hint" style="padding:6px">载入数据后这里列出各分组颜色。</div></div>'
      + '<div class="tk-row" style="margin:6px 0 10px">'
      + '<button class="btn sm" id="ls-reset" style="flex:1">恢复默认配色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 340 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 260 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ls-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ls-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：同一个 X（时间点、剂量、分型都行）下有多个分组，'
      + '每个分组一个数值。画法是从 0 起，按分组顺序一级一级往上接线——'
      + '第一段从 0 到 AA 的值，第二段从 AA 的值接到 BB 的值，依此类推，'
      + '每级顶端一个同色圆点。<b>圆点的高度就是该组在该 X 的数值</b>，不是累计和。</p>'
    + '<p><b>为什么不是堆叠柱</b>：这里每段的位置取决于上一组的值，看起来像堆叠，'
      + '但读数看的是点本身的高度。要读「累计贡献」请用堆叠柱状图；'
      + '这张图适合看「各组数值沿 X 怎么一起下降」的走势。</p>'
    + '<p><b>阶梯的顺序</b>：按分组在表中<b>首次出现的先后</b>排（示例里 AA→BB→CC→DD），'
      + '所以想让某组画在上面，把它在表里的第一行提前即可。'
      + '如果某组的数值比上一组小，线段会往回折——那不是画错，说明该 X 下这两组的相对大小反过来了，'
      + '这种图本来就要求各组数值沿堆叠顺序单调。</p>'
    + '<p><b>X 轴为什么是等距的</b>：X 当离散类别处理（9/13/17/22/28 的间隔不等，但宽度一样），'
      + '这也是原卡片的做法；刻度线画在分带的边界上、类别名打在分带正中。</p>'
    + '<p><b>Y 轴</b>：默认从 0 起，自动挑整齐步长（示例最大 60 → 步长 10，0/10/…/60）。'
      + '想固定就填「Y 最大值」和「Y 刻度间隔」。</p>'
    + '<p><b>适用边界</b>：X 类别多、分组多时线条会挤在一起，这时更适合分组折线或分面；'
      + '数值差异极大时建议改用对数轴版本。图里是数值本身，不含显著性。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, num2) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:110px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (num2 ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, 5);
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
      + '预览前 ' + nRow + ' 行 × ' + nCol + ' 列。</div>';
  }
  function renderGrid() {
    const el = view.querySelector('#ls-grid');
    const dims = view.querySelector('#ls-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* 逐组配色 */
  function renderColorList() {
    const host = view.querySelector('#ls-list');
    if (!host) return;
    if (!S.data) {
      host.innerHTML = '<div class="tk-hint" style="padding:6px">载入数据后这里列出各分组颜色。</div>';
      return;
    }
    host.innerHTML = S.data.groups.map((g, i) => {
      const c = LOLS.colorOf(g, i, S.style);
      const cnt = S.data.cols.reduce((a, col) => a + col.pts.filter((p) => p.g === g).length, 0);
      return '<div class="tk-field"><span><label>' + TK.esc(g) + '</label>'
        + '<i class="tk-tip" data-tip="' + cnt + ' 个点" title="' + cnt + ' 个点">?</i></span>'
        + '<input class="tk-color" type="color" data-g="' + TK.esc(g) + '" value="' + TK.esc(c) + '"></div>';
    }).join('');
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = LOLS.parseRows(S.t1);
      renderColorList();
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
      ui.setPlot(LOLS.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">条目 <b>' + d.n + '</b></span>'
      + '<span class="chip">分组 ' + d.groups.length + '</span>'
      + '<span class="chip">X 类别 ' + d.cols.length + '</span>'
      + '<span class="chip">最大 ' + LOLS.fmtVal(d.vMax) + '</span>');
    const st = S.style;
    const yR = LOLS.yRange(d, st);
    ui.setStatus(d.groups.length + ' 个分组、' + d.cols.length + ' 个 X 类别、' + d.n + ' 个点；'
      + '阶梯自下而上按 ' + d.groups.join(' → ') + '；Y 轴 '
      + LOLS.fmt(yR.y0) + '–' + LOLS.fmt(yR.y1) + '（步长 ' + LOLS.fmt(yR.step) + '）。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#ls-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#ls-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/lolstack/demo_data.json')).json();
      setT1(d.rows, '示例数据（AA~DD × 5 个 X）');
      view.querySelector('#ls-msg').innerHTML = '示例数据：4 个分组 × 5 个 X 类别 = 20 个点（数值 3~60）。'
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
  view.querySelector('#ls-pick').addEventListener('click', () => view.querySelector('#lsd-drop').click());
  view.querySelector('#ls-demo').addEventListener('click', loadDemo);
  view.querySelector('#ls-run').addEventListener('click', run);
  view.querySelector('#ls-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(LOLS.toCsv(S.data, S.style), 'group_lollipop_ladder_' + Tools.stamp() + '.csv');
  });
  view.addEventListener('input', (e) => {
    const el = e.target;
    if (!el || !el.dataset || !el.dataset.g) return;
    S.style.colors = S.style.colors || {};
    S.style.colors[el.dataset.g] = el.value;
    if (S.data) paint();
  });
  view.querySelector('#ls-reset').addEventListener('click', () => {
    S.style.colors = {};
    renderColorList();
    if (S.data) paint();
    Tools.toast('已恢复默认配色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ls-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorList();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ls-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.lolstack.style', JSON.stringify(S.style));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null && v !== '') el.value = v;
      else if (v == null) el.value = '';
    });
    view.querySelectorAll('[data-for]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.for);
      el.textContent = v == null ? '' : v;
    });
  }

  Tools.dropzone(view.querySelector('#lsd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, paint);
  ui.onExport(() => 'group_lollipop_ladder_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.lolstack.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
