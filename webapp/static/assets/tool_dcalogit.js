/* DCA 曲线（logistic 建模版，数据作图卡片）
 *
 * 首列结局 0/1 + 若干特征 → 自动拟合 1~k 个 logistic 模型 → 各模型的净获益曲线 + All / None。
 */
Pages.tool_dcalogit = function (view, it) {
  const PAL = ['#4C72B0', '#DD8452', '#55A868', '#C44E52', '#8172B3', '#937860', '#64B5CD', '#D65FA0'];

  const PRESET = {
    width: 760, height: 470,
    title: '', showTitle: true, titleSize: 14,
    xlab: 'Risk Threshold', ylab: 'Net Benefit',
    font: 'Arial', axisSize: 11, tickSize: 9,
    lineWidth: 1.4, showGrid: true, showRef: true, showLegend: true,
    tMax: 0.9,
    colors: PAL.slice(),
    allColor: '#2f6f9f', noneColor: '#8f7ec2',
    bg: '#ffffff', gridColor: '#f0f0f0', axisColor: '#9a9a9a', ink: '#333333',
  };

  const S = {
    rows: null, res: null, name: '',
    params: { nModels: 0 },
    style: JSON.parse(JSON.stringify(PRESET)),
    running: false,
    statusText: '',
  };

  const ui = TK.shell(view, {
    title: it.name || 'DCA 曲线',
    sub: '首列结局 + 若干特征，自动拟合 logistic 模型，看不同阈值下「按模型筛人」值不值',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    TK.field({
      key: 'params.nModels', label: '构建的模型数目', type: 'number', num: true, step: 1, min: 1, max: 12,
      tip: '不能超过特征列数。模型1 用全部特征，模型2 少最后一列，依此类推。',
    }, S.params.nModels || '')
    + '<div class="tk-field"><label for="dl-name">文件名</label>'
    + '<input id="dl-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 10px">'
    + '<button class="btn sm primary" id="dl-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="dl-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="dl-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列 status（0/1），其余列是特征变量</span></div>'
    + '<textarea class="tk-input tk-area" id="dl-text" spellcheck="false" style="height:80px;margin-top:8px" '
    + 'placeholder="或直接粘贴：Tab 分隔，第一行是表头"></textarea>'
    + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="dl-parse">解析粘贴内容</button></div>'
    + '<div id="dl-grid" style="margin-top:8px"></div>'
    + '<div class="tk-hint" id="dl-msg">自动做 z-score 标准化后再拟合；缺测行按完整病例剔除。</div>'
    + '<div class="tk-row" style="margin-top:10px;flex-wrap:wrap">'
    + '<button class="btn sm primary dl-run">开始绘图</button>'
    + '<button class="btn sm" id="dl-csv">导出净获益</button></div>'
    + '<div class="tk-hint" id="dl-dirty" style="margin-top:6px"></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN = [0];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: ['Arial', 'Times', 'Georgia', 'SimHei', 'Microsoft YaHei'],
      }, S.style.font)
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 8, max: 24, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.axisSize', label: '轴标题字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.axisSize)
      + '</div>'
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.ink', label: '文字颜色', type: 'color' }, S.style.ink))
    + sec('标题设置',
      TK.field({ key: 'style.showTitle', label: '显示图标题', type: 'switch' }, S.style.showTitle)
      + TK.field({ key: 'style.title', label: '标题内容', type: 'text' }, S.style.title))
    + sec('图形设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text' }, S.style.ylab)
      + TK.field({
        key: 'style.tMax', label: '阈值终点', type: 'range', min: 0.5, max: 0.99, step: 0.01,
        tip: 'pt→1 时 All 线会掉到 -7 这种量级，线会被截断；0.9 以上临床上也很少用。',
      }, S.style.tMax)
      + TK.field({ key: 'style.lineWidth', label: '线宽', type: 'range', min: 0.6, max: 4, step: 0.1 }, S.style.lineWidth)
      + TK.field({ key: 'style.showGrid', label: '显示横向网格', type: 'switch' }, S.style.showGrid)
      + TK.field({ key: 'style.showRef', label: '显示 All / None 参考线', type: 'switch' }, S.style.showRef)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend))
    + sec('图形颜色',
      '<div id="dl-colors" class="tk-grid2"></div>'
      + '<div class="tk-grid2" style="margin-top:6px">'
      + TK.field({ key: 'style.allColor', label: 'All 线', type: 'color' }, S.style.allColor)
      + TK.field({ key: 'style.noneColor', label: 'None 线', type: 'color' }, S.style.noneColor)
      + '</div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg)
      + TK.field({ key: 'style.gridColor', label: '网格色', type: 'color' }, S.style.gridColor)
      + '</div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="dl-preset">参数复原</button>'
    + '<button class="btn sm primary" id="dl-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图在做什么</b>：把"模型给出的概率"换算成临床收益。'
    + '横轴是阈值概率 pt（超过它就干预），纵轴是净获益 = 真阳性比例 − 假阳性比例 × pt/(1−pt)。'
    + '净获益可以理解为"每 100 个人里，相当于多救回几个真阳性而不额外增加伤害"。</p>'
    + '<p><b>怎么读</b>：模型曲线在某个阈值区间内同时高于 All 与 None，说明按这个阈值筛人比'
    + '"全干预"和"全不干预"都划算。两条参考线交叉之前，全干预都优于不干预；交叉之后反过来。</p>'
    + '<p><b>模型怎么来的</b>：首列 status（0/1）+ 其余特征，用 logistic 回归（IRLS）拟合。'
    + '模型数 k：模型1 用全部特征，模型2 少最后一列，依此类推——所以变量越多的模型排得越前。'
    + '特征先做 z-score 标准化再拟合，系数不受量纲影响。</p>'
    + '<p><b>阈值终点默认 0.90</b>：pt 接近 1 时 pt/(1−pt) 会冲到几十，All 线掉到 -7 量级，'
    + '整张图会被压成一条直线。超出纵轴范围的热线是"断开"而不是"画到边界"，避免误读。</p>'
    + '<p><b>注意</b>：本工具在建模集上直接算净获益，没有做交叉验证或 bootstrap 校正，'
    + '模型曲线会偏乐观；正式发表建议报告校正后的曲线。另外 AUC 只作参考，DCA 关心的是阈值区间内的收益。</p>'
    + '<p><b>导出</b>：右上角 SVG / PNG / PDF / TIFF；「导出净获益」给每个阈值上各条曲线的数值。</p>'
    + '</div>');

  /* ---------------- 绘制 ---------------- */
  function paint() {
    if (!S.res) return;
    ui.setPlot(DCALFIG.fig(S.res, S.style));
    const best = S.res.curves[0];
    ui.setChips('<span class="chip">样本 <b>' + S.res.n + '</b></span>'
      + '<span class="chip">阳性 <b>' + S.res.nPos + '</b></span>'
      + '<span class="chip">模型 <b>' + S.res.nModels + '</b></span>'
      + (best && isFinite(best.auc) ? '<span class="chip ok">AUC <b>' + best.auc.toFixed(3) + '</b></span>' : ''));
    const el = document.getElementById('tk-status');
    if (el) el.textContent = S.statusText;
  }

  function run() {
    if (S.running) return;
    if (!S.rows) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    S.running = true;
    const btns = view.querySelectorAll('.dl-run');
    btns.forEach((b) => {
      if (!b.dataset.label) b.dataset.label = b.textContent;
      b.disabled = true;
      b.textContent = '拟合中…';
    });
    const t0 = performance.now();
    try {
      const res = DCAL.run(S.rows, {
        nModels: Number(S.params.nModels) || 0,
        tMax: Number(S.style.tMax) || 0.9,
      });
      S.res = res;
      if (!S.params.nModels) { S.params.nModels = res.nModels; syncDom(); }
      const secs = ((performance.now() - t0) / 1000).toFixed(2);

      const aucTxt = res.curves.map((c) => c.name + ' ' + (isFinite(c.auc) ? c.auc.toFixed(3) : '—')).join('、');
      S.statusText = res.n + ' 例（阳性 ' + res.nPos + '，患病率 ' + (res.prev * 100).toFixed(1) + '%）；'
        + res.nModels + ' 个模型，特征 ' + res.nFeatures + ' 列；AUC：' + aucTxt
        + '；阈值 ' + res.thresholds[0].toFixed(2) + '–'
        + res.thresholds[res.thresholds.length - 1].toFixed(2)
        + (res.warnings.length ? '；' + res.warnings.join('；') : '')
        + '；用时 ' + secs + 's';

      const hint = view.querySelector('#dl-msg');
      if (hint) {
        hint.innerHTML = '读入 <b>' + res.n + '</b> 例，特征 <b>' + TK.esc(res.names.join(' / ')) + '</b>；'
          + '各模型变量：' + res.curves.map((c) => c.name + '(' + c.terms.join('+') + ')').join('，');
      }
      const dirty = view.querySelector('#dl-dirty');
      if (dirty) dirty.textContent = '当前结果已生效。改配色 / 字号只重画；改模型数或阈值终点会重算。';

      paint();
      Tools.toast('完成：' + res.nModels + ' 个模型');
    } catch (e) {
      console.error(e);
      S.res = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(e.message) + '</div>');
      Tools.toast(e.message, true);
    } finally {
      S.running = false;
      btns.forEach((b) => { b.disabled = false; b.textContent = b.dataset.label || '开始绘图'; });
    }
  }

  function setTable(aoa, label) {
    if (!aoa || aoa.length < 3) throw new Error('至少要有表头 + 2 行数据');
    S.rows = aoa;
    S.name = label;
    const el = view.querySelector('#dl-name');
    if (el) el.value = label;
    /* 换了数据就把模型数重置为特征列数 */
    try {
      const info = DCAL.parse(aoa);
      S.params.nModels = info.names.length;
      const inp = view.querySelector('[data-bind="params.nModels"]');
      if (inp) inp.value = S.params.nModels;
    } catch (e) { /* 解析失败留给 run 报错 */ }
    renderGrid();
  }

  function renderGrid() {
    const el = view.querySelector('#dl-grid');
    if (!el) return;
    if (!S.rows) { el.innerHTML = ''; return; }
    const rows = S.rows.slice(0, 9);
    const ncol = Math.min(6, rows[0] ? rows[0].length : 0);
    const h = ['<div class="tk-hint" style="margin:0 0 4px">前 ' + Math.max(0, rows.length - 1) + ' 行（共 '
      + (S.rows.length - 1) + ' 行 × ' + (rows[0] ? rows[0].length : 0) + ' 列）</div>',
      '<div style="border:1px solid #e6e9f0;border-radius:6px;overflow:auto;max-height:180px">',
      '<table style="width:100%;border-collapse:collapse;font:10.5px/1.6 Consolas,monospace">'];
    rows.forEach((r, i) => {
      const bg = i === 0 ? '#f6f7f9' : (i % 2 ? '#fff' : '#fafbfd');
      h.push('<tr style="background:' + bg + '">');
      for (let c = 0; c < ncol; c++) {
        const v = r[c] == null ? '' : String(r[c]);
        h.push('<td style="padding:2px 6px;border-bottom:1px solid #f0f2f7;white-space:nowrap;'
          + (c >= 1 ? 'text-align:right' : '') + '">' + TK.esc(v.length > 12 ? v.slice(0, 11) + '…' : v) + '</td>');
      }
      h.push('</tr>');
    });
    h.push('</table></div>');
    el.innerHTML = h.join('');
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/dcalogit/demo_data.json', { cache: 'no-store' })).json();
      setTable(d.rows, '示例 · 232 例 / 4 个基因');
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

  function renderColors() {
    const host = view.querySelector('#dl-colors');
    if (!host) return;
    const n = S.res ? S.res.nModels : 4;
    let html = '';
    for (let i = 0; i < Math.max(1, Math.min(8, n)); i++) {
      html += TK.field({
        key: 'style.colors.' + i, label: 'model' + (i + 1), type: 'color',
      }, S.style.colors[i] || PAL[i % PAL.length]);
    }
    host.innerHTML = html;
    TK.enhance(host);
  }

  view.querySelectorAll('.dl-run').forEach((b) => b.addEventListener('click', run));

  view.querySelector('#dl-pick').addEventListener('click', () => view.querySelector('#dl-drop').click());
  view.querySelector('#dl-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#dl-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelector('#dl-parse').addEventListener('click', () => {
    const txt = view.querySelector('#dl-text').value.trim();
    if (!txt) { Tools.toast('先把数据粘进来', true); return; }
    try {
      setTable(Tools.parseCsv(txt), '粘贴数据');
      run();
    } catch (e) { Tools.toast(e.message, true); }
  });

  view.querySelector('#dl-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先做图，再导出', true); return; }
    Tools.download(DCAL.csvOf(S.res), 'DCA_' + Tools.stamp() + '.csv', 'text/csv');
  });

  view.querySelector('#dl-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    renderColors();
    syncDom();
    if (S.rows) run(); else paint();
    Tools.toast('已复原默认参数');
  });

  view.querySelector('#dl-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.dcalogit', JSON.stringify({ style: S.style, params: S.params }));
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
  }

  ui.bind(S, (path) => {
    if (path === 'params.nModels') { if (S.rows) run(); return; }
    if (path === 'style.tMax') { if (S.rows) run(); return; }
    paint();
  });

  ui.onExport(() => 'DCA_' + Tools.stamp());

  (async function init() {
    renderColors();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.dcalogit') || 'null');
      if (saved && saved.style) {
        S.style = Object.assign(S.style, saved.style);
        if (saved.params && saved.params.nModels) S.params.nModels = saved.params.nModels;
        syncDom();
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
