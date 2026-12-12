/* CIC 曲线（页面版）：临床影响曲线
 *
 * 四页签：参数设置 / 上传数据 / 图形设置 / 说明（与原平台一致）。
 * 先拟合风险模型（Logistic），再沿阈概率扫描，画「判为高风险的人数」与「其中真事件数」。
 */
Pages.tool_cic = function (view, it) {
  const S = {
    rows: null, data: null, res: null,
    params: { outcome: '', pred: 'ALL', scale: 0, step: 0.01 },
    style: Object.assign({}, CIC.DEFAULT_STYLE),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '沿阈概率扫描：判为高风险的人数，以及其中真正发生事件的人数',
  });

  /* ---------------- 页签 1：参数设置 ---------------- */
  ui.pane('参数设置',
    '<div class="tk-sec" style="margin:2px 0 8px"><b>参数选择</b></div>'
    + TK.field({
      key: 'params.outcome', label: '结局变量', type: 'select',
      tip: '二分类结局（1 = 发生事件，0 = 未发生）。选完后「预测变量」列表会自动排除这一列。',
      options: [{ v: '', t: '请选择' }],
    }, '')
    + TK.field({
      key: 'params.pred', label: '预测变量', type: 'select',
      tip: 'ALL = 用除结局外的全部列拟合一个多变量 Logistic；选单列则是单变量模型。'
        + '区分度差的变量会让曲线在很低的阈值处就归零，这本身就是有用的信息。',
      options: [{ v: 'ALL', t: 'ALL（全部预测变量）' }],
    }, 'ALL')
    + TK.field({
      key: 'params.scale', label: '换算人数', type: 'number', num: true, step: 100, min: 0,
      tip: '0 = 用实际样本量；填 1000 则换算成「每 1000 人」——Vickers 原文的口径，便于跨研究比较。',
    }, 0)
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ci-run">开始做图</button>'
    + '<button class="btn sm" id="ci-next">下一步</button></div>'
    + '<div class="tk-hint" id="ci-msg">先选结局变量与预测变量，再点「开始做图」。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="ci-name">文件名</label>'
    + '<input id="ci-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="ci-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ci-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-drop" id="ci-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">一行一个样本，含结局列（0/1）</span></div>'
    + '<div id="ci-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="ci-dmsg">含缺失的行会被整行剔除。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ci-run2">上传并做图</button>'
    + '<button class="btn sm" id="ci-csv">导出曲线表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({ key: 'style.axisSize', label: '坐标字号', type: 'range', min: 5, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.legendSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.xTitle', label: 'X 轴标题', type: 'text' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text' }, S.style.yTitle))
    + sec('图形设置',
      TK.field({ key: 'style.lineWidth', label: '曲线粗细', type: 'range', min: 0.6, max: 4, step: 0.1 }, S.style.lineWidth)
      + TK.field({
        key: 'style.showCI', label: '显示置信区间', type: 'switch',
        tip: '二项比例的 95% Wilson 区间。它是「这一点的计数有多不确定」，不是模型本身的置信带。',
      }, S.style.showCI)
      + TK.field({ key: 'style.ciOpacity', label: '置信带透明度', type: 'range', min: 0.1, max: 1, step: 0.05 }, S.style.ciOpacity)
      + TK.field({ key: 'style.showGrid', label: '网格线', type: 'switch' }, S.style.showGrid)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({
        key: 'style.legendPos', label: '图例位置', type: 'select',
        options: [{ v: 'tl', t: '左上' }, { v: 'tr', t: '右上' }, { v: 'bl', t: '左下' }, { v: 'br', t: '右下' }],
      }, S.style.legendPos))
    + sec('图形颜色',
      TK.field({ key: 'style.highColor', label: '高风险人数', type: 'color' }, S.style.highColor)
      + TK.field({ key: 'style.eventColor', label: '其中事件人数', type: 'color' }, S.style.eventColor)
      + TK.field({
        key: 'style.eventDash', label: '事件曲线线型', type: 'select',
        tip: '默认虚线，与实线区分开；打印成黑白也能分辨。',
        options: [{ v: '5 3', t: '虚线' }, { v: '', t: '实线' }, { v: '2 2', t: '点线' }],
      }, S.style.eventDash)
      + TK.field({ key: 'style.background', label: '背景色', type: 'color' }, S.style.background))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 240 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ci-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="ci-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：横轴是「你愿意把多高的预测风险当成高危」（阈概率 t），'
    + '纵轴是人数。红线是「按这个阈值会被判为高风险的人数」，黄线是「这些人里真正发生事件的例数」。'
    + '阈值放得越低（越谨慎），拦下的人越多、但误伤也越多；放高则相反。</p>'
    + '<p><b>怎么读</b>：理想情况下两条线应该离得越远越好——红线高说明覆盖的人多，'
    + '黄线低说明其中真事件占比小（即多数被拦下的人其实没事，过度干预）。'
    + '如果黄线一直贴着红线走，说明这个模型几乎没有区分度，拦下的基本都是真事件，'
    + '那更像是「全部随访」而不是「筛查」。临床上常把 0.2 左右的阈值拿出来讨论，'
    + '但阈值该定多少取决于干预的代价，不是统计问题。</p>'
    + '<p><b>与 DCA 的分工</b>：DCA 的纵轴是净收益（一个权衡后的单一数字），'
    + 'CIC 的纵轴是人数（更直观，适合给临床医生看）。两者常一起出现：DCA 说明「值不值得用」，'
    + 'CIC 说明「用了会拦下多少人」。</p>'
    + '<p><b>模型从哪来</b>：本页用你选的预测变量现场拟合一个 Logistic（ALL = 除结局列外的全部变量），'
    + '拿到每人的预测概率后再扫描阈值。单变量模型的概率范围往往很窄，'
    + '曲线会在很低的阈值处就归零——这不是画错了，而是模型本身分不开人。</p>'
    + '<p><b>置信带</b>：细线是二项比例 95% Wilson 区间，表示「这一点的计数有多不确定」，'
    + '不是模型参数的置信带，也不该用来比较两条曲线是否「显著不同」。</p>'
    + '<p><b>必须写进方法段的</b>：结局定义、样本量与事件数、模型里放了哪些变量、'
    + '有没有做过内部验证（bootstrap 校正）、以及换算人数（实际 n 还是 per 1000）。'
    + 'CIC 不能替代区分度（AUC/C-index）与校准（校准曲线）——三者一起才构成完整的模型评价。</p>'
    + '<p><b>方法学出处</b>：Vickers AJ, Elkin EB. Decision curve analysis: a novel method for '
    + 'evaluating prediction models. <i>Med Decis Making</i> 2006;26:565–74；'
    + 'Vickers AJ, van Calster B, Steyerberg EW. Net benefit approaches to the evaluation of '
    + 'prediction models, molecular markers, and diagnostic tests. <i>BMJ</i> 2016;352:i6.</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = '';
    i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function renderGrid() {
    const el = view.querySelector('#ci-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。点「示例数据」或把表拖进来。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 6);
    let h = '<div style="max-height:230px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (_, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('')
      + '</tr><tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + (t[0] || []).slice(0, nCol).map((x) => cellTd(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 15).forEach((r, i) => {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 2) + '</th>'
        + Array.from({ length: nCol }, (_, j) => cellTd(r[j], false, j > 0)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 ' + Math.min(14, t.length - 1) + ' 行 × 前 ' + nCol + ' 列。</div>';
  }

  /* ---------------- 参数下拉：随数据动态生成 ---------------- */
  function fillSelects() {
    const head = (S.rows && S.rows[0] ? S.rows[0] : []).map((x) => String(x == null ? '' : x).trim());
    const cols = head.filter((h) => h);
    if (!cols.length) return;
    const oSel = view.querySelector('#f_params_outcome');
    const pSel = view.querySelector('#f_params_pred');
    if (oSel) {
      /* 结局列猜一个：名字里带 cancer / status / event / outcome 的优先 */
      if (!S.params.outcome || cols.indexOf(S.params.outcome) < 0) {
        const guess = cols.find((c) => /cancer|status|event|outcome|group|class/i.test(c));
        S.params.outcome = guess || cols[cols.length - 1];
      }
      oSel.innerHTML = cols.map((c) => '<option value="' + TK.esc(c) + '">' + TK.esc(c) + '</option>').join('');
      oSel.value = S.params.outcome;
    }
    if (pSel) {
      const opts = ['<option value="ALL">ALL（全部预测变量）</option>']
        .concat(cols.filter((c) => c !== S.params.outcome)
          .map((c) => '<option value="' + TK.esc(c) + '">' + TK.esc(c) + '</option>'));
      pSel.innerHTML = opts.join('');
      if (S.params.pred !== 'ALL' && (S.params.pred === S.params.outcome || cols.indexOf(S.params.pred) < 0)) {
        S.params.pred = 'ALL';
      }
      pSel.value = S.params.pred;
    }
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    if (!S.params.outcome) { Tools.toast('先选结局变量', true); return; }
    try {
      S.data = CIC.parse(S.rows, S.params);
      S.res = CIC.compute(S.data, S.params);
      paint();
      const el = view.querySelector('#ci-dmsg');
      if (el) {
        el.innerHTML = '<b>' + S.data.n + ' 例</b>，事件 ' + S.data.events + ' 例（'
          + (S.data.events / S.data.n * 100).toFixed(1) + '%），预测变量：'
          + TK.esc(S.data.predNames.join(' + '));
      }
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  let fitted = false;
  function fitCanvas() {
    if (fitted) return;
    const host = view.querySelector('#tk-plot');
    const w = Math.floor(host ? host.clientWidth : 0);
    if (w < 360) return;
    fitted = true;
    S.style.width = Math.min(1000, w);
    S.style.height = Math.max(300, Math.round(S.style.width * 0.62));
    ['width', 'height'].forEach((k) => {
      const el = view.querySelector('#f_style_' + k);
      if (el) el.value = S.style[k];
    });
  }

  function paint() {
    if (!S.res) return;
    fitCanvas();
    ui.setPlot(CIC.render(S.res, S.style));
    const r = S.res;
    ui.setChips('<span class="chip ok">样本 <b>' + r.n + '</b></span>'
      + '<span class="chip">事件 <b>' + r.events + '</b></span>'
      + '<span class="chip">预测变量 <b>' + r.data.p + '</b></span>'
      + '<span class="chip">最大预测概率 <b>' + r.maxProb.toFixed(2) + '</b></span>'
      + '<span class="chip">换算 <b>' + (r.scale === r.n ? '实际人数' : 'per ' + r.scale) + '</b></span>');
    ui.setStatus('Logistic（' + r.data.predNames.join(' + ') + '）：'
      + r.data.predNames.map((nm, i) => nm + ' β=' + r.fit.betaRaw[i].toFixed(3)).join('；')
      + '；截距 ' + r.fit.interceptRaw.toFixed(3)
      + '；预测概率 ' + r.minProb.toFixed(3) + '–' + r.maxProb.toFixed(3)
      + (r.maxProb < 0.5 ? '（范围窄，曲线会在低阈值处归零，属模型区分度问题）' : ''));
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 21) throw new Error('至少要有 20 行样本');
    S.rows = rows;
    const nameEl = view.querySelector('#ci-name');
    if (nameEl) nameEl.value = label;
    const el = view.querySelector('#ci-dmsg');
    if (el) el.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行，'
      + Math.max(0, (rows[0] || []).length) + ' 列。';
    fillSelects();
    renderGrid();
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/cic/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（500 例 × 5 列，Cancer 60 例）');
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
  view.querySelector('#ci-pick').addEventListener('click', () => view.querySelector('#ci-drop').click());
  view.querySelector('#ci-demo').addEventListener('click', loadDemo);
  view.querySelector('#ci-run').addEventListener('click', run);
  view.querySelector('#ci-run2').addEventListener('click', run);
  view.querySelector('#ci-next').addEventListener('click', () => {
    const tabs = view.querySelectorAll('.tk-tab');
    if (tabs[1]) tabs[1].click();
  });
  view.querySelector('#ci-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先做图', true); return; }
    Tools.download(CIC.toCsv(S.res), 'cic_curve_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#ci-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, CIC.DEFAULT_STYLE);
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    fitted = false;
    if (S.res) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ci-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.cic', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  Tools.dropzone(view.querySelector('#ci-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'params.outcome') { fillSelects(); if (S.res) run(); return; }
    if (path === 'params.pred' || path === 'params.scale' || path === 'params.step') { if (S.rows) run(); return; }
    paint();
  });

  ui.onExport(() => 'cic_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.cic') || 'null');
      if (saved) {
        if (saved.style) S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        view.querySelectorAll('[data-bind]').forEach((el) => {
          const v = TK.getPath(S, el.dataset.bind);
          if (el.type === 'checkbox') el.checked = !!v;
          else if (v != null) el.value = v;
        });
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
