/* 效应值森林图（数据作图卡片）
 *
 * 一张两列长表（组别 + 数值）进去，自动算各组相对对照组的效应量与 95% CI，出单轴森林图。
 * 改配色 / 字号 / 尺寸只重画，不重新解析；改方法 / 对照组 / 置信水平需要重算。
 */
Pages.tool_effectsize = function (view, it) {
  const PAL = ['#5b8fd6', '#7bc8a4', '#e2705f', '#f0a35e', '#8f7ec2', '#59b3c4', '#d98cb3', '#a8b96b'];

  const PRESET = {
    width: 760, height: 0, rowH: 62,
    font: 'Arial',
    title: '效应值森林图', xlab: '', ylab: '',
    titleSize: 14, labelSize: 12, tickSize: 11, axisSize: 12,
    pointSize: 5, lineWidth: 1.6, capWidth: 6,
    showGrid: true, showNull: true, showValues: false, showLegend: false, showNote: true,
    single: false, singleColor: '#7c69b4',
    colors: PAL.slice(),
    bg: '#ffffff', frameColor: '#c9c5d4', gridColor: '#eeeeee', refColor: '#9a94a8',
  };

  const S = {
    rows: null, res: null, name: '',
    params: { method: 'MD', ctrl: '', conf: '0.95' },
    style: JSON.parse(JSON.stringify(PRESET)),
    running: false,
    statusText: '',
  };

  const ui = TK.shell(view, {
    title: it.name || '效应值森林图',
    sub: '两组以上的原始观测，自动算效应量与置信区间，按大小排成森林图',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.method', label: '效应值计算', type: 'select',
      options: Object.keys(ESIZE.METHODS).map((k) => ({ v: k, t: ESIZE.METHODS[k].name })),
      tip: '按数据类型选：同量纲用 MD；量纲不同用 SMD / SMDH / SMD1；要看相对变化用 ROM。',
    }, S.params.method)
    + '<div class="tk-field"><label for="es-ctrl" style="white-space:nowrap">对照组</label>'
    + '<select class="tk-input" id="es-ctrl" data-bind="params.ctrl"></select>'
    + '<div class="tk-hint">默认取第一组；其余各组分别与它比较。</div></div>'
    + TK.field({
      key: 'params.conf', label: '置信水平', type: 'select',
      options: [{ v: '0.9', t: '90%' }, { v: '0.95', t: '95%' }, { v: '0.99', t: '99%' }],
    }, S.params.conf)
    + '<div class="tk-hint" id="es-method-tip">—</div>'
    + '<div class="tk-row" style="margin-top:10px"><button class="btn sm primary es-run" id="es-next">下一步</button></div>'
    + '<div class="tk-hint" id="es-param-hint" style="margin-top:6px"></div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="es-name">文件名</label>'
    + '<input id="es-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 10px">'
    + '<button class="btn sm primary" id="es-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="es-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-drop" id="es-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">两列：第一列组别，第二列数值，每行一个观测</span></div>'
    + '<textarea class="tk-input tk-area" id="es-text" spellcheck="false" style="height:96px;margin-top:8px" '
    + 'placeholder="或直接粘贴：组别 Tab 数值，可带表头 TR / Value"></textarea>'
    + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="es-parse">解析粘贴内容</button></div>'
    + '<div id="es-grid" style="margin-top:8px"></div>'
    + '<div class="tk-hint" id="es-msg">同一组名重复出现即视为该组的多个重复样本；每组至少 2 个观测。</div>'
    + '<div class="tk-row" style="margin-top:10px;flex-wrap:wrap">'
    + '<button class="btn sm primary es-run">开始做图</button>'
    + '<button class="btn sm" id="es-csv">导出数值</button></div>'
    + '<div class="tk-hint" id="es-dirty" style="margin-top:6px"></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN = [0];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图形设置',
      TK.field({
        key: 'style.rowH', label: '每行高度', type: 'range', min: 22, max: 80, step: 1,
        tip: '组数多时调小一点，整张图才不至于过高。',
      }, S.style.rowH)
      + TK.field({ key: 'style.pointSize', label: '点大小', type: 'range', min: 2, max: 12, step: 0.5 }, S.style.pointSize)
      + TK.field({ key: 'style.lineWidth', label: '误差线粗细', type: 'range', min: 0.6, max: 4, step: 0.2 }, S.style.lineWidth)
      + TK.field({ key: 'style.capWidth', label: '误差线帽宽', type: 'range', min: 0, max: 14, step: 1 }, S.style.capWidth)
      + TK.field({ key: 'style.showGrid', label: '显示网格线', type: 'switch' }, S.style.showGrid)
      + TK.field({ key: 'style.showNull', label: '显示无效线（x=0）', type: 'switch' }, S.style.showNull)
      + TK.field({ key: 'style.showValues', label: '右侧标注效应值 [CI]', type: 'switch' }, S.style.showValues)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.showNote', label: '显示脚注', type: 'switch' }, S.style.showNote))
    + sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: ['Arial', 'Times', 'Georgia', 'SimHei', 'Microsoft YaHei'],
      }, S.style.font)
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 8, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.labelSize', label: '组名字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.labelSize)
      + '</div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 18, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.axisSize', label: '轴标题字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.axisSize)
      + '</div>')
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '图标题', type: 'text' }, S.style.title)
      + TK.field({ key: 'style.xlab', label: 'X 轴标题（空 = 按方法自动）', type: 'text' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题（可空）', type: 'text' }, S.style.ylab))
    + sec('图形颜色',
      '<div class="tk-hint" style="margin:0 0 6px">每个处理组一个颜色，按顺序循环取用。</div>'
      + '<div id="es-colors" class="tk-grid2"></div>'
      + '<div class="tk-grid2" style="margin-top:6px">'
      + TK.field({ key: 'style.single', label: '统一为单色', type: 'switch' }, S.style.single)
      + TK.field({ key: 'style.singleColor', label: '单色颜色', type: 'color' }, S.style.singleColor)
      + '</div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg)
      + TK.field({ key: 'style.frameColor', label: '外框颜色', type: 'color' }, S.style.frameColor)
      + '</div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.refColor', label: '无效线颜色', type: 'color' }, S.style.refColor)
      + '</div>')
    + sec('图形大小',
      '<div class="tk-hint" style="margin:0 0 6px">宽度固定，高度=0 时按组数自动算。</div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.width', label: '宽度 px', type: 'number', num: true, step: 20, min: 360, max: 2400 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高度 px（0=自动）', type: 'number', num: true, step: 20, min: 0, max: 2000 }, S.style.height)
      + '</div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="es-preset">参数复原</button>'
    + '<button class="btn sm primary" id="es-save">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图在做什么</b>：把若干组原始观测按组聚合，算出每一组相对对照组的效应量与'
    + '置信区间，再按效应值大小排成一列。既可以把多个独立研究的结果摆在一起看，'
    + '也可以只是单个实验里几个处理组跟对照组比。</p>'
    + '<p><b>怎么读</b>：点 = 效应值，横线 = 置信区间，两端小竖线是区间端点；竖向虚线是无效线（x=0）。'
    + '<b>横线跨过 0</b> 说明该组与对照的差异不显著——对应表格里 P 值大于 0.05。'
    + 'x 轴越往左表示效应值越小（处理组低于对照组）。</p>'
    + '<p><b>输入</b>：两列长表。第一列组别（A/B/C… 或 对照组/低剂量/高剂量），第二列数值，'
    + '每行一个观测；表头写 TR / Value 或 Group / Value 都行，会自动跳过。'
    + '支持粘贴、xlsx、csv、txt。</p>'
    + '<p><b>五种效应量</b>：MD 是原始均值差，量纲一致时最直观；SMD（Hedges g）用合并标准差标准化'
    + '并做小样本校正，跨研究比较量纲不同的指标时用；ROM 是均值比，图中取对数，看的是相对变化；'
    + 'SMDH 不假设方差齐；SMD1 只用对照组标准差做分母。</p>'
    + '<p><b>置信区间</b>：正态近似 CI = 效应值 ± z<sub>α/2</sub> × SE，P 值为双侧 z 检验。'
    + '每组 n 小于 10 时这个近似偏乐观，建议改用 t 分布或 bootstrap 复核。</p>'
    + '<p><b>注意</b>：本卡片算的是组间对比的效应量，不做异质性检验、也不做加权合并；'
    + '要合并多个研究的效应量请用「森林图」或「亚组森林图」。</p>'
    + '<p><b>导出</b>：右上角 SVG / PNG / PDF / TIFF，PNG 与 PDF 默认 2 倍分辨率。</p>'
    + '</div>');

  /* ---------------- 绘制 ---------------- */
  function paint() {
    if (!S.res) return;
    ui.setPlot(ESFIG.fig(S.res, S.style));
    const r = S.res;
    const sig = r.items.filter((x) => isFinite(x.lo) && (x.lo > 0 || x.hi < 0)).length;
    ui.setChips('<span class="chip">组别 <b>' + (r.items.length + 1) + '</b></span>'
      + '<span class="chip">观测 <b>' + r.n + '</b></span>'
      + '<span class="chip">对照 <b>' + TK.esc(r.ctrlName) + '</b></span>'
      + '<span class="chip' + (sig ? ' ok' : '') + '">显著 <b>' + sig + '</b></span>');
    const el = document.getElementById('tk-status');
    if (el) el.textContent = S.statusText;
  }

  function updateMethodTip() {
    const m = ESIZE.METHODS[S.params.method] || ESIZE.METHODS.MD;
    const el = view.querySelector('#es-method-tip');
    if (el) el.innerHTML = '<b>' + TK.esc(m.name) + '</b><br>' + TK.esc(m.desc);
  }

  /* 对照组下拉：数据变了才重建，避免打字时选中项被冲掉 */
  function syncCtrlOptions() {
    const sel = view.querySelector('#es-ctrl');
    if (!sel) return;
    const gs = S.res ? S.res.groups : [];
    const names = gs.map((g) => g.name);
    const sig = names.join('|');
    if (sel.dataset.sig === sig) { sel.value = S.params.ctrl || (names[0] || ''); return; }
    sel.dataset.sig = sig;
    sel.innerHTML = names.map((n) => '<option value="' + TK.esc(n) + '">' + TK.esc(n) + '</option>').join('');
    if (S.params.ctrl && names.indexOf(S.params.ctrl) >= 0) sel.value = S.params.ctrl;
    else if (names.length) { S.params.ctrl = names[0]; sel.value = names[0]; }
  }

  /* ---------------- 运行 ---------------- */
  function run() {
    if (S.running) return;
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    S.running = true;
    const btns = view.querySelectorAll('.es-run');
    btns.forEach((b) => {
      if (!b.dataset.label) b.dataset.label = b.textContent;
      b.disabled = true;
      b.textContent = '计算中…';
    });
    const t0 = performance.now();
    try {
      const res = ESIZE.compute(S.rows, {
        method: S.params.method,
        ctrl: S.params.ctrl,
        conf: Number(S.params.conf),
      });
      S.res = res;
      S.params.ctrl = res.ctrlName;
      syncCtrlOptions();
      const secs = ((performance.now() - t0) / 1000).toFixed(2);

      const lo = Math.min.apply(null, res.items.map((x) => x.lo).filter(isFinite));
      const hi = Math.max.apply(null, res.items.map((x) => x.hi).filter(isFinite));
      const dec = ESIZE.METHODS[res.method].dec;
      S.statusText = ESIZE.METHODS[res.method].name + '，' + (res.items.length + 1) + ' 组 / '
        + res.n + ' 个观测；效应值范围 ' + ESIZE.fmt(lo, dec) + ' ~ ' + ESIZE.fmt(hi, dec)
        + (res.warnings.length ? '；' + res.warnings.join('；') : '')
        + '；用时 ' + secs + 's';

      const hint = view.querySelector('#es-param-hint');
      if (hint) {
        const sig = res.items.filter((x) => isFinite(x.lo) && (x.lo > 0 || x.hi < 0)).length;
        hint.innerHTML = '相对对照组 <b>' + TK.esc(res.ctrlName) + '</b> 比较 '
          + res.items.length + ' 组，其中 <b>' + sig + '</b> 组差异显著。';
      }
      const dirty = view.querySelector('#es-dirty');
      if (dirty) dirty.textContent = '当前结果已生效。改配色 / 字号 / 尺寸只重画。';

      paint();
      Tools.toast('完成：' + (res.items.length + 1) + ' 组，效应值已算出');
    } catch (e) {
      console.error(e);
      S.res = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(e.message) + '</div>');
      Tools.toast(e.message, true);
    } finally {
      S.running = false;
      btns.forEach((b) => { b.disabled = false; b.textContent = b.dataset.label || '开始做图'; });
    }
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(aoa, label) {
    if (!aoa || aoa.length < 3) throw new Error('至少要有表头 + 2 行数据');
    S.rows = aoa;
    S.name = label;
    const el = view.querySelector('#es-name');
    if (el) el.value = label;
    const msg = view.querySelector('#es-msg');
    if (msg) {
      let n = 0;
      const names = {};
      aoa.forEach((r, i) => {
        if (!r) return;
        const v = ESIZE.toNum(r[1]);
        if (!isFinite(v)) return;
        n++;
        const k = String(r[0]).trim();
        names[k] = (names[k] || 0) + 1;
      });
      const list = Object.keys(names).map((k) => k + '(' + names[k] + ')').join('、');
      msg.innerHTML = '<b>' + TK.esc(label) + '</b>：读到 ' + n + ' 个数值，'
        + Object.keys(names).length + ' 组 —— ' + TK.esc(list);
    }
    renderGrid();
  }

  function renderGrid() {
    const el = view.querySelector('#es-grid');
    if (!el) return;
    if (!S.rows) { el.innerHTML = ''; return; }
    const rows = S.rows.slice(0, 10);
    const h = ['<div class="tk-hint" style="margin:0 0 4px">前 ' + rows.length + ' 行预览（共 '
      + S.rows.length + ' 行）</div>',
      '<div style="border:1px solid #e6e9f0;border-radius:6px;overflow:auto;max-height:150px">',
      '<table style="width:100%;border-collapse:collapse;font:11px/1.7 Consolas,monospace">'];
    rows.forEach((r, i) => {
      const bg = i === 0 ? '#f6f7f9' : (i % 2 ? '#fff' : '#fafbfd');
      h.push('<tr style="background:' + bg + '"><td style="padding:2px 8px;color:#8b94a5;border-bottom:1px solid #f0f2f7">'
        + (i + 1) + '</td><td style="padding:2px 8px;border-bottom:1px solid #f0f2f7">'
        + TK.esc(r[0] == null ? '' : r[0]) + '</td><td style="padding:2px 8px;border-bottom:1px solid #f0f2f7;text-align:right">'
        + TK.esc(r[1] == null ? '' : r[1]) + '</td></tr>');
    });
    h.push('</table></div>');
    el.innerHTML = h.join('');
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/effectsize/demo_data.json', { cache: 'no-store' })).json();
      setTable(d.rows, '示例 · 5 组 × 12 重复');
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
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

  /* ---------------- 颜色槽位 ---------------- */
  function renderColors() {
    const host = view.querySelector('#es-colors');
    if (!host) return;
    host.innerHTML = PAL.map((c, i) => TK.field({
      key: 'style.colors.' + i, label: '第 ' + (i + 1) + ' 组', type: 'color',
    }, S.style.colors[i] || c)).join('');
    TK.enhance(host);
  }

  /* ---------------- 交互 ---------------- */
  view.querySelectorAll('.es-run').forEach((b) => b.addEventListener('click', run));
  view.querySelector('#es-next').addEventListener('click', () => {
    if (!S.rows) {
      const tab = [...view.querySelectorAll('.tk-tab')].find((x) => x.textContent.trim() === '上传数据');
      if (tab) tab.click();
      Tools.toast('先在「上传数据」里载入两列数据', true);
      return;
    }
    run();
  });

  view.querySelector('#es-pick').addEventListener('click', () => view.querySelector('#es-drop').click());
  view.querySelector('#es-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#es-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelector('#es-parse').addEventListener('click', () => {
    const txt = view.querySelector('#es-text').value.trim();
    if (!txt) { Tools.toast('先把数据粘进来', true); return; }
    try {
      setTable(Tools.parseCsv(txt), '粘贴数据');
      run();
    } catch (e) { Tools.toast(e.message, true); }
  });

  view.querySelector('#es-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先做图，再导出', true); return; }
    Tools.download(ESIZE.csvOf(S.res), 'EffectSize_' + Tools.stamp() + '.csv', 'text/csv');
  });

  view.querySelector('#es-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    renderColors();
    syncDom();
    paint();
    Tools.toast('已复原默认参数');
  });

  view.querySelector('#es-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.effectsize', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    view.querySelectorAll('[data-for]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.for);
      el.textContent = v == null ? '' : v;
    });
  }

  ui.bind(S, (path) => {
    if (/^params\.method$/.test(path)) { updateMethodTip(); run(); return; }
    if (/^params\.(ctrl|conf)$/.test(path)) {
      const hint = view.querySelector('#es-param-hint');
      if (hint) hint.textContent = '参数已改，正在重算…';
      run();
      return;
    }
    paint();
  });

  ui.onExport(() => 'EffectSizeForest_' + Tools.stamp());

  /* ---------------- 初始化 ---------------- */
  (async function init() {
    renderColors();
    updateMethodTip();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.effectsize') || 'null');
      if (saved && saved.style) {
        S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        renderColors();
        syncDom();
        updateMethodTip();
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
