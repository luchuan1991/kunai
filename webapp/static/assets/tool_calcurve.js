/* 校准曲线（页面版）
 *
 * 四页签：参数选择 / 上传数据 / 图形设置 / 说明（与原平台一致）。
 * Cox → 生存概率校准；Logistic → 事件概率校准。
 */
Pages.tool_calcurve = function (view, it) {
  const S = {
    rows: null, b: null,
    params: {
      model: 'cox', timeUnit: 'year', horizon: 1, bins: 20, boot: 0, groupCol: '',
    },
    style: Object.assign({}, CAL.DEFAULT_STYLE),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '预测概率 vs 实际观测：点贴对角线说明校准好，系统性偏离说明过/低估风险',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    '<div class="tk-sec" style="margin:2px 0 8px"><b>参数选择</b></div>'
    + TK.field({
      key: 'params.model', label: '构建的回归模型', type: 'select',
      tip: 'cox模型：预测「某时点的生存概率」，需要生存时间列；'
        + 'logistic模型：预测「事件发生概率」，不需要时间列，结局直接当 0/1。',
      options: [{ v: 'cox', t: 'cox模型' }, { v: 'logistic', t: 'logistic模型' }],
    }, 'cox')
    + TK.field({
      key: 'params.horizon', label: '评估生存概率的时间间隔', type: 'number', num: true, step: 0.5, min: 0.1,
      tip: '只看 Cox 模型。填 3 表示评估「3 年生存率」的校准情况；单位与下面的「生存时间单位」一致。'
        + '若填的时点超过随访上限，等于外推，预测概率会集体塌到 0，状态栏会提示。',
    }, 1)
    + TK.field({
      key: 'params.timeUnit', label: '生存时间单位', type: 'select',
      tip: '数据里时间列的实际单位。选 Year 则 365.25 天折 1 年，Month 按 30.44 天，Day 不换算。',
      options: [{ v: 'day', t: 'Day' }, { v: 'month', t: 'Month' }, { v: 'year', t: 'Year' }],
    }, 'year')
    + TK.field({
      key: 'params.bins', label: '每个区间的样本数', type: 'number', num: true, step: 5, min: 5,
      tip: '按预测值排序后每 N 例切一箱，箱数夹在 4–10 之间。'
        + 'N 大→点少、区间窄（更平滑）；N 小→点多、区间宽（更抖）。',
    }, 20)
    + TK.field({
      key: 'params.boot', label: '重采样次数的上限', type: 'number', num: true, step: 100, min: 0, max: 1000,
      tip: '0 = 不算 bootstrap，只画 apparent 曲线（与参考图一致）。'
        + '填 200 会在浏览器里重采样 200 次并平均，得到一条更接近「无偏」的曲线；'
        + '1000 次大约要 5–10 秒。',
    }, 0)
    + TK.field({
      key: 'params.groupCol', label: '分组变量（可选）', type: 'select',
      tip: '选一列分类变量后，每个水平各画一条曲线（如 trt 的 1/2）。'
        + '不选则全部样本一条。',
      options: [{ v: '', t: '不分曲线（全部样本）' }],
    }, '')
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="cl-run">开始做图</button>'
    + '<button class="btn sm" id="cl-next">下一步</button></div>'
    + '<div class="tk-hint" id="cl-msg">Cox 模型先确认时间单位与时点，再点「开始做图」。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="cl-name">文件名</label>'
    + '<input id="cl-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="cl-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="cl-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-drop" id="cl-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">样本 / 时间 / 结局 / 若干自变量（logistic 不要时间列）</span></div>'
    + '<div id="cl-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="cl-dmsg">含缺失的行整行剔除；文字型自变量自动做哑变量。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="cl-run2">上传并做图</button>'
    + '<button class="btn sm" id="cl-csv">导出曲线表</button>'
    + '<button class="btn sm" id="cl-csv2">导出系数表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('图形颜色',
      TK.field({ key: 'style.colors', label: '曲线配色（逗号分隔）', type: 'text',
        tip: '按曲线顺序取色。默认橙/紫，与原平台一致。' }, S.style.colors.join(', '))
      + TK.field({ key: 'style.refColor', label: '对角线颜色', type: 'color' }, S.style.refColor)
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg)
      + TK.field({ key: 'style.axisColor', label: '边框与刻度颜色', type: 'color' }, S.style.axisColor))
    + sec('图表设置',
      TK.field({ key: 'style.lineWidth', label: '连线粗细', type: 'range', min: 0.6, max: 4, step: 0.1 }, S.style.lineWidth)
      + TK.field({ key: 'style.pointR', label: '点大小', type: 'range', min: 1, max: 7, step: 0.2 }, S.style.pointR)
      + TK.field({ key: 'style.showErr', label: '误差棒', type: 'switch',
        tip: '每箱观测值的 95% 置信区间（Cox 用 KM 的 log-log 区间，Logistic 用 Wilson 区间）。' }, S.style.showErr)
      + TK.field({ key: 'style.errW', label: '误差棒粗细', type: 'range', min: 0.5, max: 3, step: 0.1 }, S.style.errW)
      + TK.field({ key: 'style.showLine', label: '点之间连线', type: 'switch' }, S.style.showLine)
      + TK.field({ key: 'style.showBoot', label: '显示 bootstrap 曲线（虚线）', type: 'switch',
        tip: '需要参数里「重采样次数」> 0 才有数据。' }, S.style.showBoot)
      + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 26, step: 1 }, S.style.titleSize)
      + TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font))
    + sec('坐标轴设置',
      TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.axisLabelSize', label: '轴标题字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.axisLabelSize)
      + TK.field({ key: 'style.xMax', label: '横轴上限（0=自动）', type: 'number', num: true, step: 0.1 }, S.style.xMax)
      + TK.field({ key: 'style.yMax', label: '纵轴上限（0=自动）', type: 'number', num: true, step: 0.1 }, S.style.yMax)
      + TK.field({ key: 'style.xLabel', label: '横轴标题', type: 'text' }, S.style.xLabel)
      + TK.field({ key: 'style.yLabel', label: '纵轴标题', type: 'text' }, S.style.yLabel))
    + sec('图例设置',
      TK.field({ key: 'style.legendPos', label: '显示图例', type: 'switch',
        tip: '只有一条曲线时不画图例。' }, true)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 320 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 240 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="cl-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="cl-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图在做什么</b>：把每个样本按模型的预测概率排序，切成若干箱，'
    + '每箱画一个点——横坐标是这箱的平均预测概率，纵坐标是这箱的<b>实际观测</b>概率'
    + '（Cox 用 KM 估计该时点的生存率，Logistic 用该箱的事件比例）。'
    + '点落在对角虚线上说明「说多少就是多少」，系统性偏在线上方 = 低估风险，偏在下方 = 高估风险。</p>'
    + '<p><b>校准 ≠ 区分度</b>：AUC / C-index 高只说明能把人排开，不代表概率说得准。'
    + '一个模型可以 AUC 0.85 但校准很差（把所有人都说成 90% 风险）。'
    + '两者要一起报，这也是 TRIPOD 声明要求同时给区分度与校准的原因。</p>'
    + '<p><b>这条曲线是 apparent 曲线</b>：模型在同一批数据上拟合又评估，'
    + '天然乐观（尤其变量多、样本少时）。「重采样次数」> 0 会额外画一条 bootstrap 曲线：'
    + '每次有放回抽样重拟合、给<b>原样本</b>打分、再按原样本算观测，重复 B 次取平均。'
    + '它与 rms::calibrate 的 optimism 校正不完全等价（后者是用 bootstrap 估计乐观度再扣减），'
    + '要严格复现请回 R 跑 <code>calibrate(fit, method="boot", B=1000)</code>。</p>'
    + '<p><b>为什么点会挤在左下角</b>：坐标范围是由数据决定的。'
    + '若这个时点的事件率很高（例如本例 1 年生存率仅 9%），所有预测值都落在 0–0.4，'
    + '曲线自然贴着左下角——这是病例构成，不是画错。想看展开的形状，把评估时点改小（如 0.5 年）。</p>'
    + '<p><b>时点不能超过随访上限</b>：本数据的随访最长 2.73 年，填 3 年等于外推，'
    + '基线风险只能用最后一次事件的值，预测概率会集体塌到 0，曲线失去意义。'
    + '状态栏会明确提示。原平台默认 3 年，是因为它自带示例数据的随访更长。</p>'
    + '<p><b>必须写进方法段的</b>：模型形式与纳入的变量、样本量与事件数、'
    + '评估时点与其单位、分箱方式（每箱样本数）、是否做了 bootstrap 校正及次数、'
    + '以及这是内部（表观）校准还是外部验证。外部验证要用独立队列，那才是真正的校准证据。</p>'
    + '<p><b>方法学出处</b>：Harrell FE. <i>Regression Modeling Strategies</i>, 2nd ed（rms::calibrate）；'
    + 'Van Calster B, et al. Calibration: the Achilles heel of predictive analytics. '
    + '<i>BMC Med</i> 2019;17:230；Collins GS, et al. TRIPOD+AI. <i>BMJ</i> 2024;385:e078378.</p>'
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
    const el = view.querySelector('#cl-grid');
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

  function fillGroupCol() {
    const head = (S.rows && S.rows[0] ? S.rows[0] : []).map((x) => String(x == null ? '' : x).trim());
    const sel = view.querySelector('#f_params_groupCol');
    if (!sel || !head.length) return;
    sel.innerHTML = ['<option value="">不分曲线（全部样本）</option>']
      .concat(head.filter(Boolean).map((h) => '<option value="' + TK.esc(h) + '">' + TK.esc(h) + '</option>'))
      .join('');
    sel.value = S.params.groupCol || '';
  }

  /* ---------------- 计算与出图 ---------------- */
  let busy = false;
  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    if (busy) return;
    busy = true;
    const msg = view.querySelector('#cl-msg');
    const t0 = Date.now();
    const opts = Object.assign({}, S.params, {
      onProgress: (done, total) => {
        if (msg) msg.innerHTML = '重采样中 ' + done + ' / ' + total + ' …';
      },
    });
    /* 让出主线程一帧，进度文字才画得出来 */
    setTimeout(() => {
      try {
        S.b = CAL.build(S.rows, opts);
        fitted = false;
        paint();
        if (msg) {
          msg.innerHTML = '完成：' + S.b.data.n + ' 例，' + S.b.curves.length + ' 条曲线'
            + (S.b.B ? '，bootstrap ' + S.b.B + ' 次' : '')
            + '，用时 ' + ((Date.now() - t0) / 1000).toFixed(1) + ' 秒。';
        }
      } catch (err) {
        console.error(err);
        ui.setStatus('');
        ui.setChips('');
        ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
        Tools.toast(err.message, true);
        if (msg) msg.innerHTML = '失败：' + TK.esc(err.message);
      } finally {
        busy = false;
      }
    }, 30);
  }

  let fitted = false;
  function fitCanvas() {
    if (fitted) return;
    const host = view.querySelector('#tk-plot');
    const w = Math.floor(host ? host.clientWidth : 0);
    const h = Math.floor(host ? host.clientHeight : 0);
    if (w < 300) return;
    fitted = true;
    S.style.width = Math.min(620, Math.max(340, w - 20));
    S.style.height = Math.round(Math.min(S.style.width * 0.78, h > 280 ? h - 26 : S.style.width * 0.78));
    ['width', 'height'].forEach((k) => {
      const el = view.querySelector('#f_style_' + k);
      if (el) el.value = S.style[k];
    });
  }

  function paint() {
    const b = S.b;
    if (!b) return;
    fitCanvas();
    const r = CAL.render(b, S.style);
    ui.setPlot(r.svg);
    const d = b.data;
    ui.setChips('<span class="chip ok">样本 <b>' + d.n + '</b></span>'
      + '<span class="chip">事件 <b>' + d.events + '</b></span>'
      + '<span class="chip">模型 <b>' + (d.model === 'cox' ? 'Cox' : 'Logistic') + '</b></span>'
      + (d.model === 'cox' ? '<span class="chip">时点 <b>' + b.horizon + ' ' + unitCn(d.timeUnit) + '</b></span>' : '')
      + '<span class="chip">曲线 <b>' + b.curves.length + '</b></span>'
      + '<span class="chip">平均预测 <b>' + b.meanPred.toFixed(2) + '</b></span>');
    const terms = d.designCols.map((c, j) => c.name + ' ' + (d.model === 'cox' ? 'HR ' : 'OR ')
      + Math.exp(b.fit.beta[j]).toFixed(2)).join('、');
    ui.setStatus((d.model === 'cox' ? 'Cox' : 'Logistic') + '（' + terms + '）'
      + (d.model === 'logistic' ? '；截距 ' + b.fit.intercept.toFixed(2) : '')
      + '；平均预测概率 ' + b.meanPred.toFixed(3)
      + (b.tOutOfRange ? '；⚠ 评估时点 ' + b.horizon + ' ' + unitCn(d.timeUnit) + ' 超出随访上限 '
        + d.tMax.toFixed(2) + '，属于外推，结果不可用' : '')
      + (b.meanPred < 0.15 && d.model === 'cox'
        ? '；该时点事件率很高，点会挤在左下角（正常现象，可把时点改小看中期校准）' : ''));
  }

  function unitCn(u) { return u === 'year' ? '年' : u === 'month' ? '月' : '天'; }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 9) throw new Error('至少要 9 行（含表头）');
    S.rows = rows;
    const nameEl = view.querySelector('#cl-name');
    if (nameEl) nameEl.value = label;
    const el = view.querySelector('#cl-dmsg');
    if (el) el.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行，'
      + Math.max(0, (rows[0] || []).length) + ' 列。';
    fillGroupCol();
    renderGrid();
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/calcurve/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（137 例 veteran 队列，事件 128 例）');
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
  view.querySelector('#cl-pick').addEventListener('click', () => view.querySelector('#cl-drop').click());
  view.querySelector('#cl-demo').addEventListener('click', loadDemo);
  view.querySelector('#cl-run').addEventListener('click', run);
  view.querySelector('#cl-run2').addEventListener('click', run);
  view.querySelector('#cl-next').addEventListener('click', () => {
    const tabs = view.querySelectorAll('.tk-tab');
    if (tabs[1]) tabs[1].click();
  });
  view.querySelector('#cl-csv').addEventListener('click', () => {
    if (!S.b) { Tools.toast('先做图', true); return; }
    Tools.download(CAL.toCsv(S.b), 'calibration_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#cl-csv2').addEventListener('click', () => {
    if (!S.b) { Tools.toast('先做图', true); return; }
    Tools.download(CAL.coefCsv(S.b), 'calibration_coef_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#cl-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, CAL.DEFAULT_STYLE, { colors: CAL.DEFAULT_STYLE.colors.slice() });
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    fitted = false;
    if (S.b) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#cl-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.calcurve', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  Tools.dropzone(view.querySelector('#cl-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'style.colors') {
      const raw = typeof S.style.colors === 'string' ? S.style.colors : (S.style.colors || []).join(',');
      const arr = raw.split(/[,，;\s]+/).map((x) => x.trim())
        .filter((x) => /^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$/.test(x) || /^rgba?\(/i.test(x));
      S.style.colors = arr.length ? arr : CAL.DEFAULT_STYLE.colors.slice();
      if (S.b) paint();
      return;
    }
    /* 模型/时点/单位/分箱/重采样/分组都要重算模型，改样式只重画 */
    if (path.indexOf('params.') === 0) {
      if (S.rows) run();
      return;
    }
    paint();
  });

  ui.onExport(() => 'calibration_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.calcurve') || 'null');
      if (saved) {
        if (saved.style) {
          S.style = Object.assign(S.style, saved.style);
          if (Array.isArray(saved.style.colors)) S.style.colors = saved.style.colors;
        }
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        view.querySelectorAll('[data-bind]').forEach((el) => {
          const v = TK.getPath(S, el.dataset.bind);
          if (el.type === 'checkbox') el.checked = !!v;
          else if (v != null) el.value = Array.isArray(v) ? v.join(', ') : v;
        });
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
