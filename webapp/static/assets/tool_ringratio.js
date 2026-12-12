/* 环状+柱状比例图页面（科研作图 → 基础分析 / 极坐标）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图分五组：图表设置 / 标题设置 / 坐标轴设置 / 标签设置 / 图形大小。
 */
Pages.tool_ringratio = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, RING.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '环状+柱状比例图',
    sub: '外环按组内占比切段，内圈每项一根径向柱；一圈读三件事：分组、大小、占比',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">三列：名称 / 分组 / 值。'
    + '组名按首次出现排序，从 12 点起逆时针一圈排开。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">值必须 &gt; 0；非数值行跳过并报数。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ds-run">上传</button>'
    + '<button class="btn sm" id="ds-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置（五组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(RING.PALETTE_NAMES).map((k) => ({ v: k, t: RING.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="gc-series" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 10px"><button class="btn sm" id="gc-random">随机变色</button></div>'
      + TK.field({
        key: 'style.sortIn', label: '组内排列', type: 'select',
        options: [{ v: 'data', t: '按数据顺序' }, { v: 'asc', t: '由小到大' }, { v: 'desc', t: '由大到小' }],
      }, S.style.sortIn)
      + TK.field({ key: 'style.shadeTotal', label: '组内深浅跨度', type: 'range', min: 0, max: 0.8, step: 0.02,
        tip: '最深（值最大）到最浅的混白量，实测 0.5。' }, S.style.shadeTotal)
      + TK.field({ key: 'style.holeR', label: '中心孔占比', type: 'range', min: 0.05, max: 0.5, step: 0.01,
        tip: '孔半径 / 外径，实测 0.236。' }, S.style.holeR)
      + TK.field({ key: 'style.barOuter', label: '柱区外径', type: 'range', min: 0.4, max: 0.95, step: 0.005,
        tip: '柱子的最外圈 / 外径，实测 0.845。' }, S.style.barOuter)
      + TK.field({ key: 'style.ringInner', label: '环带内径', type: 'range', min: 0.6, max: 0.99, step: 0.005,
        tip: '环带从哪开始，实测 0.867。' }, S.style.ringInner)
      + TK.field({ key: 'style.barGapDeg', label: '柱间留白（度）', type: 'range', min: 0, max: 4, step: 0.1 }, S.style.barGapDeg)
      + TK.field({ key: 'style.ringGapDeg', label: '环段留白（度）', type: 'range', min: 0, max: 4, step: 0.1 }, S.style.ringGapDeg)
      + TK.field({ key: 'style.whiteEdge', label: '白色分隔线宽', type: 'range', min: 0, max: 3, step: 0.25 }, S.style.whiteEdge))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '图标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.holeText', label: '中心孔文字', type: 'text', ph: '留空则不写，如 合计 48' }, S.style.holeText || ''))
    + sec('坐标轴设置',
      TK.field({ key: 'style.showAxis', label: '显示径向坐标轴', type: 'switch' }, S.style.showAxis)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.tickLen', label: '刻度长度', type: 'range', min: 2, max: 12, step: 0.5 }, S.style.tickLen))
    + sec('标签设置',
      TK.field({ key: 'style.showPct', label: '显示环上百分比', type: 'switch' }, S.style.showPct)
      + TK.field({ key: 'style.pctSize', label: '百分比字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.pctSize)
      + TK.field({ key: 'style.pctColor', label: '百分比颜色', type: 'color' }, S.style.pctColor)
      + TK.field({ key: 'style.pctDecimals', label: '百分比小数位', type: 'range', min: 0, max: 3, step: 1 }, S.style.pctDecimals)
      + TK.field({ key: 'style.showGroupName', label: '显示组名', type: 'switch' }, S.style.showGroupName)
      + TK.field({ key: 'style.groupNameSize', label: '组名字号', type: 'range', min: 8, max: 22, step: 0.5 }, S.style.groupNameSize)
      + TK.field({ key: 'style.groupNameR', label: '组名半径', type: 'range', min: 0.45, max: 0.95, step: 0.01,
        tip: '组名落在哪个半径上（相对外径）。' }, S.style.groupNameR)
      + TK.field({ key: 'style.showBarName', label: '显示柱名', type: 'switch',
        tip: '原图不写柱名（只留悬浮提示），要用可以打开。' }, S.style.showBarName))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>一张图读三件事</b>：① <b>颜色</b>＝分组；② <b>柱长</b>＝数值（每组都按本组最大值归一，'
      + '所以每组最高的那根都顶到同一圈）；③ <b>外环段长</b>＝该项在<b>本组内</b>的占比，段内写百分比。</p>'
    + '<p><b>角度怎么分</b>：圆周按组数等分（3 组＝每组 120°），从 12 点起<b>逆时针</b>，顺序就是分组在表里首次出现的先后。'
      + '组内 k 项再等分成 k 个扇格，每格一根柱。</p>'
    + '<p><b>柱长为什么不能跨组比</b>：柱长是「本组最大值」的百分比。groupA 的 7 和 groupC 的 4 画出来一样高，'
      + '因为它们各自都是本组最高。要比绝对值请看外环百分比或直接读轴刻度。</p>'
    + '<p><b>深浅梯度</b>：同一组共用一个基色，值越大越深、越小越浅，混合量按 <code>i/(2(k−1))</code> 均分；'
      + '实测原图 k=4 每档混白 1/6、k=7 每档 1/12，两条都落在最浅 50% 处。'
      + '换配色方案或逐组取色后，梯度会自动跟着新基色重算。</p>'
    + '<p><b>与截图的一处差异</b>：原图第三组（底部）的组名是倒着写的，这里统一翻正，并给组名加了白色描边，'
      + '压在柱子上也能读；不喜欢可以关掉「显示组名」。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:110px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 9);
    const nRow = Math.min(rows.length - 1, 10);
    let h = '<div style="max-height:200px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 10 行。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#ds-grid');
    const dims = view.querySelector('#ds-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 逐组取色器 ---------------- */
  function colorOf(i) {
    const pal = RING.PALETTES[S.style.palette] || RING.PALETTES.original;
    return (S.style.colors && S.style.colors[i]) || pal.colors[i % pal.colors.length];
  }
  function renderColorRows() {
    const box = view.querySelector('#gc-series');
    if (!box) return;
    if (!S.data || !S.data.groups.length) { box.innerHTML = '<div class="tk-hint">载入数据后，这里按分组逐个给取色器。</div>'; return; }
    box.innerHTML = S.data.groups.map((g, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:4px 0">'
      + '<label style="margin:0">' + TK.esc(g.name) + '：</label>'
      + '<input type="color" data-si="' + i + '" value="' + colorOf(i) + '" '
      + 'style="width:64px;height:26px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff">'
      + '</div>').join('');
    box.querySelectorAll('input[type=color]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[+el.dataset.si] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = RING.parse(S.t1);
      paint();
      renderColorRows();
    } catch (err) {
      console.error(err);
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.data) return;
    const t0 = Date.now();
    try {
      ui.setPlot(RING.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const big = d.groups.slice().sort((a, b) => b.sum - a.sum)[0];
    ui.setChips('<span class="chip ok">分组 <b>' + d.nGroups + '</b></span>'
      + '<span class="chip">项 <b>' + d.nItems + '</b></span>'
      + '<span class="chip">合计 <b>' + d.total + '</b></span>'
      + '<span class="chip">扇区 <b>' + (360 / d.nGroups).toFixed(0) + '°</b>/组</span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nGroups + ' 组 ' + d.nItems + ' 项，合计 ' + d.total + '；每组 ' + (360 / d.nGroups).toFixed(0)
      + '°，从 12 点起逆时针。合计最大的是 ' + big.name + '（' + big.sum + '，占全部 '
      + (big.sum / d.total * 100).toFixed(1) + '%）；柱长按各组自己的最大值归一。用时 ' + ms + ' ms。'
      + (d.skipped ? ' 跳过 ' + d.skipped + ' 行（值需 > 0）。' : ''));
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#ds-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#ds-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, (rows[0] || []).length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/ringratio/demo_data.json')).json();
      setT1(d.rows, '示例数据（3 组 15 项）');
      view.querySelector('#ds-msg').innerHTML = '示例与卡片同源：groupA 1~7、groupB 1~4、groupC 1~4，'
        + '占比 3.57/7.14/…/25 与 10/20/30/40 跟原图逐段对得上。';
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
  view.querySelector('#ds-pick').addEventListener('click', () => view.querySelector('#dsd-drop').click());
  view.querySelector('#ds-demo').addEventListener('click', loadDemo);
  view.querySelector('#ds-run').addEventListener('click', run);
  view.querySelector('#ds-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(RING.toCsv(S.data), 'ring_ratio_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#gc-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 170);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    S.style.colors = (S.data ? S.data.groups : []).map(rnd);
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已随机换色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ds-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ds-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.ring_ratio.style', JSON.stringify(S.style));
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
  }

  Tools.dropzone(view.querySelector('#dsd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => {
    paint();
    if (S.data) renderColorRows();
  });

  ui.onExport(() => 'ring_ratio_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.ring_ratio.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
