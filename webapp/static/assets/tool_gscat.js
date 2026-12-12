/* 分组散点图页面（科研作图 → 点图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片分组：图形颜色 / 图表设置 / 标题设置 / 坐标轴设置 / 图例设置 / 图形大小。
 * 数据：A=物质名、B=X、C=Y、D=分组；颜色代表分组，每组再画一个虚线矩形区域。
 */
Pages.tool_gscat = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, GSC.DEFAULT_STYLE) };
  const ui = TK.shell(view, {
    title: it.name || '分组散点图',
    sub: '4 列 name/x/y/group：颜色代表分组，每组再框出范围区域；常用于 PCA / PCoA 得分图',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="gc-name">文件名</label>'
    + '<input id="gc-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="gc-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="gc-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="gcd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">四列：A=物质名、B=X 坐标、C=Y 坐标、D=分组名。'
    + '分组名相同的点用同一颜色，并框进同一个区域。首行是列名。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="gc-dims" style="margin:0"></span></div>'
    + '<div id="gc-grid"></div>'
    + '<div class="tk-hint" id="gc-msg">四列数据：名称 + X + Y + 分组。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="gc-run">上传</button>'
    + '<button class="btn sm" id="gc-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图形颜色',
      '<div class="tk-hint" style="margin:0 0 6px">每个分组一个色块，改完立即重画；'
      + '区域填充色跟着组色走，只调透明度。</div>'
      + '<div id="gc-list"><div class="tk-hint" style="padding:6px">载入数据后这里列出各分组颜色。</div></div>'
      + '<div class="tk-row" style="margin:6px 0 10px">'
      + '<button class="btn sm" id="gc-reset" style="flex:1">恢复默认配色</button></div>'
      + TK.field({ key: 'style.regionAlpha', label: '区域填充透明度', type: 'range', min: 0.02, max: 0.6, step: 0.02 }, S.style.regionAlpha)
      + TK.field({ key: 'style.regionEdge', label: '区域边框色', type: 'color' }, S.style.regionEdge)
      + TK.field({ key: 'style.regionDash', label: '区域边框线型', type: 'select',
        options: [{ v: 'dashed', t: '虚线' }, { v: 'none', t: '实线' }] }, S.style.regionDash))
    + sec('图表设置',
      TK.field({ key: 'style.ptSize', label: '散点大小', type: 'range', min: 1, max: 12, step: 0.5 }, S.style.ptSize)
      + TK.field({ key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Times', t: 'Times New Roman' }, { v: 'Arial', t: 'Arial / Helvetica' },
          { v: 'Microsoft YaHei', t: '微软雅黑' }] }, S.style.font)
      + TK.field({ key: 'style.legendSize', label: '标签字号', type: 'range', min: 6, max: 16, step: 0.5,
        tip: '图例文字与区域组名的字号。' }, S.style.legendSize)
      + TK.field({ key: 'style.baseSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.baseSize)
      + TK.field({ key: 'style.alpha', label: '颜色透明度', type: 'range', min: 0.2, max: 1, step: 0.05 }, S.style.alpha)
      + TK.field({ key: 'style.regionOn', label: '显示区域', type: 'switch' }, S.style.regionOn)
      + TK.field({ key: 'style.regionLabelOn', label: '区域组名', type: 'switch' }, S.style.regionLabelOn)
      + TK.field({ key: 'style.regionPad', label: '区域', type: 'range', min: 0, max: 6, step: 0.5,
        tip: '组包围盒向外扩的留白，单位是坐标轴跨度的百分比；0 = 正好贴合最外层的点。' }, S.style.regionPad))
    + sec('标题设置',
      TK.field({ key: 'style.titleOn', label: '显示标题', type: 'switch' }, S.style.titleOn)
      + TK.field({ key: 'style.title', label: '标题文字', type: 'text', ph: '留空则不显示' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 24, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xTitle', label: 'X 轴标题', type: 'text', ph: '留空则不显示' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text', ph: '留空则不显示' }, S.style.yTitle)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.axisTitleSize)
      + TK.field({ key: 'style.tickOn', label: '显示刻度线', type: 'switch' }, S.style.tickOn)
      + TK.field({ key: 'style.arrowY', label: '左轴箭头', type: 'switch' }, S.style.arrowY)
      + TK.field({ key: 'style.tickN', label: '刻度数量', type: 'range', min: 2, max: 8, step: 1,
        tip: '默认 5（与原卡片一致）：把取整后的轴范围等分，所以会出现 1.75 这种非整数间隔。' }, S.style.tickN)
      + '<div class="tk-hint" style="margin:2px 0 6px">范围留空 = 按数据上下取整（原卡片做法）。</div>'
      + TK.field({ key: 'style.xMin', label: 'X 最小值', type: 'number', num: true, ph: '自动' }, S.style.xMin)
      + TK.field({ key: 'style.xMax', label: 'X 最大值', type: 'number', num: true, ph: '自动' }, S.style.xMax)
      + TK.field({ key: 'style.yMin', label: 'Y 最小值', type: 'number', num: true, ph: '自动' }, S.style.yMin)
      + TK.field({ key: 'style.yMax', label: 'Y 最大值', type: 'number', num: true, ph: '自动' }, S.style.yMax))
    + sec('图例设置',
      TK.field({ key: 'style.legendOn', label: '显示图例', type: 'switch' }, S.style.legendOn)
      + TK.field({ key: 'style.legendPos', label: '图例位置', type: 'select',
        options: [{ v: 'out', t: '图外右侧' }, { v: 'inside', t: '图内右侧' }] }, S.style.legendPos))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 300 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="gc-preset">参数复原</button>'
    + '<button class="btn sm primary" id="gc-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：二维得分散点（PCA1×PCA2、PCoA1×PCoA2 最常见），'
      + '点的颜色代表分组，同一组的点还框进同一个虚线矩形里，方便看每类样本落在哪一块、'
      + '彼此有没有重叠。</p>'
    + '<p><b>轴范围与刻度</b>：默认把数据的最小/最大值向下、向上取整作为轴范围，'
      + '再五等分打刻度，所以会出现 −1.25、0.5、2.25 这种间隔 1.75 的刻度——这是原卡片的做法，'
      + '好处是四角都用满。想换成整齐刻度，在「坐标轴设置」里直接填四个端点值，'
      + '或把刻度数量调大再看分布。</p>'
    + '<p><b>区域怎么定的</b>：每组取 X/Y 的最小最大值组成包围盒，再按「区域」留白百分比向外扩。'
      + '留白 0 就是贴着最外层的点；调大到 3–6% 区域之间会更松。留白按坐标轴跨度的百分比算，'
      + '所以换数据后视觉松紧一致。</p>'
    + '<p><b>配色</b>：默认前五色取自原卡片（Firmicutes 棕、Proteobacteria 紫红、Host unknown 蓝紫、'
      + 'Bacteroidetes 淡粉、Actinobacteria 灰绿），之后按出现顺序循环调色板。「图形颜色」里可逐组改色，'
      + '改完区域填充自动跟着变。</p>'
    + '<p><b>边界</b>：区域是轴对齐的包围盒，不是置信椭圆，也不是凸包——它只表示"这一组的点落在这个矩形里"，'
      + '重叠区的样本归属仍要看点的颜色，不能靠区域边界判断分类准确率。</p>'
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
    const el = view.querySelector('#gc-grid');
    const dims = view.querySelector('#gc-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* 逐组配色列表 */
  function renderColorList() {
    const host = view.querySelector('#gc-list');
    if (!host) return;
    if (!S.data) {
      host.innerHTML = '<div class="tk-hint" style="padding:6px">载入数据后这里列出各分组颜色。</div>';
      return;
    }
    host.innerHTML = S.data.groups.map((g, i) => {
      const c = GSC.colorOf(g.name, i, S.style);
      return '<div class="tk-field"><span><label>' + TK.esc(g.name) + '</label>'
        + '<i class="tk-tip" data-tip="' + g.n + ' 个点" title="' + g.n + ' 个点">?</i></span>'
        + '<input class="tk-color" type="color" data-g="' + TK.esc(g.name) + '" value="' + TK.esc(c) + '"></div>';
    }).join('');
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = GSC.parseRows(S.t1);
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
      ui.setPlot(GSC.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    const biggest = d.groups.slice().sort((a, b) => b.n - a.n)[0];
    ui.setChips('<span class="chip ok">点 <b>' + d.n + '</b></span>'
      + '<span class="chip">分组 ' + d.groups.length + '</span>'
      + '<span class="chip">最大组 ' + TK.esc(biggest.name) + ' ' + biggest.n + '</span>');
    ui.setStatus(d.groups.length + ' 个分组、' + d.n + ' 个点；'
      + '轴范围 X ' + (S.style.xMin == null ? Math.floor(d.xMin) : S.style.xMin) + '–'
      + (S.style.xMax == null ? Math.ceil(d.xMax) : S.style.xMax) + '，Y '
      + (S.style.yMin == null ? Math.floor(d.yMin) : S.style.yMin) + '–'
      + (S.style.yMax == null ? Math.ceil(d.yMax) : S.style.yMax)
      + '（刻度 ' + Math.round(S.style.tickN) + ' 等分）。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#gc-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#gc-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/gscat/demo_data.json')).json();
      setT1(d.rows, '示例数据（otu1~otu500）');
      view.querySelector('#gc-msg').innerHTML = '示例数据：500 个 OTU 的 PCA 得分，5 个门类分组。'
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
  view.querySelector('#gc-pick').addEventListener('click', () => view.querySelector('#gcd-drop').click());
  view.querySelector('#gc-demo').addEventListener('click', loadDemo);
  view.querySelector('#gc-run').addEventListener('click', run);
  view.querySelector('#gc-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(GSC.toCsv(S.data, S.style), 'group_scatter_' + Tools.stamp() + '.csv');
  });
  /* 逐组改色：容器是动态生成的，用事件委托 */
  view.addEventListener('input', (e) => {
    const el = e.target;
    if (!el || !el.dataset || !el.dataset.g) return;
    S.style.colors = S.style.colors || {};
    S.style.colors[el.dataset.g] = el.value;
    if (S.data) paint();
  });
  view.querySelector('#gc-reset').addEventListener('click', () => {
    S.style.colors = {};
    renderColorList();
    if (S.data) paint();
    Tools.toast('已恢复默认配色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#gc-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorList();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#gc-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.gscat.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#gcd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, paint);
  ui.onExport(() => 'group_scatter_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.gscat.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
