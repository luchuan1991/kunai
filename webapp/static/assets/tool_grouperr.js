/* 分组误差图（页面版）：物质 × 分组 × 效应量/CI → 带自定义分区的 SVG 误差图
 *
 * 版式对齐平台卡片：三页签「上传数据 / 图形设置 / 说明」，
 * 图形设置分七区：图表设置 / 区域设置 / 标题设置 / X轴设置 / Y轴设置 / 图例设置 / 图形大小。
 * 核心在 static/tools/grouperr/grouperr_core.js（纯 SVG，无依赖）。
 */
Pages.tool_grouperr = function (view, it) {
  const S = {
    rows: null, data: null,
    style: Object.assign({}, GE.DEFAULT_STYLE, {
      colors: GE.DEFAULT_STYLE.colors.slice(),
      zones: GE.DEFAULT_STYLE.zones.map((z) => Object.assign({}, z)),
    }),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '按效应量升序排列、Y 轴向下增大：分组着点的误差图，可自定义三个水平分区',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="ge-name">文件名</label>'
    + '<input id="ge-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="ge-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ge-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-field"><label for="ge-recent">最近上传</label>'
    + '<select id="ge-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="ge-drop">把数据表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">物质ID / 分组ID / 效应量 / 置信下限 / 置信上限</span></div>'
    + '<div id="ge-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="ge-msg">列顺序固定为五列；列名文字不限。'
    + '数据按效应量升序排列，Y 轴数值向下增大，与卡片一致。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ge-run">上传</button>'
    + '<button class="btn sm" id="ge-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const colorFields = S.style.colors.slice(0, 4).map((c, i) =>
    TK.field({ key: 'style.colors.' + i, label: '分组' + (i + 1) + '颜色', type: 'color' }, c)).join('');
  const zoneFields = S.style.zones.map((z, i) => (
    '<div class="tk-sec" style="margin:10px 0 4px"><b>' + TK.esc(z.label || ('区域' + (i + 1))) + '</b></div>'
    + TK.field({ key: 'style.zones.' + i + '.label', label: '区域名称', type: 'text' }, z.label)
    + TK.field({ key: 'style.zones.' + i + '.lo', label: '下限', type: 'number', num: true }, z.lo)
    + TK.field({ key: 'style.zones.' + i + '.hi', label: '上限', type: 'number', num: true }, z.hi)
    + TK.field({ key: 'style.zones.' + i + '.color', label: '填充颜色', type: 'color' }, z.color)
    + TK.field({ key: 'style.zones.' + i + '.side', label: '标签位置', type: 'select',
      options: [{ v: 'left', t: '左侧' }, { v: 'right', t: '右侧' }] }, z.side)
  )).join('');

  ui.pane('图形设置',
    sec('图表设置',
      colorFields
      + TK.field({ key: 'style.pointSize', label: '点大小', type: 'range', min: 2, max: 9, step: 0.2 }, S.style.pointSize)
      + TK.field({ key: 'style.lineWidth', label: '误差线粗细', type: 'range', min: 0.4, max: 3, step: 0.1 }, S.style.lineWidth)
      + TK.field({ key: 'style.capSize', label: '误差线端点', type: 'range', min: 1, max: 7, step: 0.5 }, S.style.capSize)
      + TK.field({ key: 'style.showZones', label: '显示分区', type: 'switch' }, S.style.showZones))
    + sec('区域设置',
      zoneFields
      + '<div class="tk-hint">区域按 y 轴数值界定，虚线为边界；区域名可改，上下限留空则该区不画。</div>')
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '字体颜色', type: 'color' }, S.style.titleColor))
    + sec('X轴设置',
      TK.field({ key: 'style.xMin', label: 'X轴最小值', type: 'number', num: true, ph: '留空自动' }, S.style.xMin)
      + TK.field({ key: 'style.xMax', label: 'X轴最大值', type: 'number', num: true, ph: '留空自动' }, S.style.xMax)
      + TK.field({ key: 'style.xAngle', label: '标签角度', type: 'select',
        options: [{ v: 0, t: '0°' }, { v: -45, t: '−45°' }, { v: -90, t: '−90°（竖排）' }] }, S.style.xAngle)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.labelSize))
    + sec('Y轴设置',
      TK.field({ key: 'style.yMin', label: 'Y轴最小值', type: 'number', num: true, ph: '留空自动' }, S.style.yMin)
      + TK.field({ key: 'style.yMax', label: 'Y轴最大值', type: 'number', num: true, ph: '留空自动' }, S.style.yMax)
      + TK.field({ key: 'style.yStep', label: 'Y轴刻度间隔', type: 'number', num: true }, S.style.yStep)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '图宽', type: 'range', min: 480, max: 1200, step: 20 }, S.style.width)
      + TK.field({ key: 'style.height', label: '图高', type: 'range', min: 360, max: 900, step: 20 }, S.style.height)
      + TK.field({ key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ge-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="ge-psave">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画什么</b>：每个点是一个物质在某个分组下的效应量，'
    + '竖线是它的置信区间上下限（也可以是均值±SE/SD）。'
    + '按效应量升序排列、Y 轴数值向下增大，便于从左到右看数值从低到高的变化。</p>'
    + '<p><b>自定义分区</b>：可在「图形设置 → 区域设置」里改三个水平区域的下限、上限、'
    + '名称、颜色和标签位置；虚线标出边界。示例里：区域3 为 70~115、区域2 为 115~150、'
    + '区域1 为 150~340。分区只是视觉参考线，不参与统计判定。</p>'
    + '<p><b>输入</b>：五列，首列物质 ID、第二列分组 ID、第三列效应量、'
    + '第四列下限、第五列上限。平台直接用给定的上下限画误差线，不重新计算 CI。'
    + '支持 xlsx/xls/csv/txt，可拖拽或贴到文本框。</p>'
    + '<p><b>示例数据</b>：40 条记录，A/B/C 三组，效应量 8.31~444.75。'
    + 'A23 最低（8.31）、A13 最高（444.75），多数点落在 100~230 之间。</p>'
    + '<p><b>读图边界</b>：区间宽度反映精度，受样本量与模型影响；'
    + '多个物质同时比较要考虑多重比较；不同分组若来自不同调整模型，'
    + '并列显示不等于组间差异的统计检验。</p>'
    + '<p><b>导出</b>：SVG / PNG / PDF / TIFF 四格式，矢量可编辑；'
    + '「导出数据表」给出按效应量升序排好的五列记录。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function renderGrid() {
    const el = view.querySelector('#ge-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。点「示例数据」或把表拖进来。</div>';
      return;
    }
    let h = '<div style="max-height:236px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr>' + (t[0] || []).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 16).forEach((r) => {
      h += '<tr>' + (r || []).map((v, j) => cell(v, false, j >= 2)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 15 行（图上按效应量升序重排）。</div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(GE.render(S.data, S.style));
    } catch (err) {
      ui.setStatus('出图失败：' + err.message);
      return;
    }
    ui.setChips('<span class="chip">记录 <b>' + S.data.items.length + '</b></span>'
      + '<span class="chip">分组 <b>' + S.data.groups.length + '</b></span>'
      + '<span class="chip ok">效应量 <b>' + S.data.valMin.toFixed(2) + '~' + S.data.valMax.toFixed(2) + '</b></span>'
      + '<span class="chip">分区 <b>' + (S.style.zones || []).filter((z) => isFinite(Number(z.lo)) && isFinite(Number(z.hi))).length + '</b></span>');
    ui.setStatus('按效应量升序排列，Y 轴向下增大；误差线区间 '
      + S.data.rawMin.toFixed(2) + ' ~ ' + S.data.rawMax.toFixed(2)
      + (S.data.dropped.length ? '；跳过异常行 ' + S.data.dropped.join(', ') : '')
      + '。悬停圆点可看效应量与 CI。');
  }

  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.data = GE.compute(S.rows);
      paint();
    } catch (err) {
      console.error(err);
      S.data = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 3) throw new Error('至少要有表头和两行数据');
    S.rows = rows;
    const msg = view.querySelector('#ge-msg');
    if (msg) msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 条记录 × '
      + Math.max.apply(null, rows.map((r) => (r || []).length)) + ' 列。列顺序：'
      + '物质 ID / 分组 ID / 效应量 / 下限 / 上限。';
    const nameEl = view.querySelector('#ge-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/grouperr/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（40 条 × A/B/C 三组）');
      run();
    } catch (err) {
      Tools.toast('示例数据取不到：' + err.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      setTable(rows, file.name);
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#ge-pick').addEventListener('click', () => view.querySelector('#ge-drop').click());
  view.querySelector('#ge-demo').addEventListener('click', loadDemo);
  view.querySelector('#ge-run').addEventListener('click', run);
  view.querySelector('#ge-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download('\ufeff' + GE.toCsv(S.data), 'grouped_errorbar_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#ge-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, GE.DEFAULT_STYLE, {
      colors: GE.DEFAULT_STYLE.colors.slice(),
      zones: GE.DEFAULT_STYLE.zones.map((z) => Object.assign({}, z)),
    });
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ge-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.grouperr', JSON.stringify({ style: S.style }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#ge-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#ge-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });

  ui.bind(S, () => { if (S.data) paint(); });
  ui.onExport(() => 'grouped_errorbar_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.grouperr') || 'null');
      if (saved && saved.style) {
        S.style = Object.assign(S.style, saved.style);
        S.style.colors = (saved.style.colors || S.style.colors).slice();
        S.style.zones = (saved.style.zones || S.style.zones).map((z) => Object.assign({}, z));
        view.querySelectorAll('[data-bind]').forEach((el) => {
          const v = TK.getPath(S, el.dataset.bind);
          if (el.type === 'checkbox') el.checked = !!v;
          else if (v != null) el.value = v;
          else el.value = '';
        });
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
