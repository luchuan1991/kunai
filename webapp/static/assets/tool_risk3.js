/* 风险评估三联图（页面版）
 *
 * 四页签：参数选择 / 上传数据 / 图形设置 / 说明（与原平台一致）。
 * 数据 → 多因素 Cox 求系数 → 风险得分 → 按 median/roc/cutoff 切点分组
 *      → 风险得分、生存状态、分组色条、表达热图 四段对齐出图。
 */
Pages.tool_risk3 = function (view, it) {
  const S = {
    rows: null, built: null,
    params: { method: 'median', cutoff: 0, timeUnit: 'year', timeCol: '', statusCol: '', dropCols: 'sample' },
    style: Object.assign({}, RISK3.DEFAULT_STYLE),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '风险得分排序 → 生存结局 → 分组色条 → 表达热图，四段对齐在同一批样本上',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    '<div class="tk-sec" style="margin:2px 0 8px"><b>参数选择</b></div>'
    + TK.field({
      key: 'params.method', label: '切点计算方法', type: 'select',
      tip: 'median：风险得分中位数（最常用，两组人数相等）；'
        + 'roc：以生存状态为结局、在得分上扫阈值取 Youden 指数最大处（忽略删失时间，是近似做法）；'
        + 'cutoff：自己填一个得分阈值。',
      options: [{ v: 'median', t: 'median' }, { v: 'roc', t: 'roc' }, { v: 'cutoff', t: 'cutoff' }],
    }, 'median')
    + TK.field({
      key: 'params.cutoff', label: '自定义切点（cutoff）', type: 'number', num: true, step: 0.1,
      tip: '只有切点方法选 cutoff 时生效。按 Cox 线性预测值填，0 表示「平均风险水平」。',
    }, 0)
    + TK.field({
      key: 'params.timeUnit', label: '生存时间单位', type: 'select',
      tip: '只影响轴标题文字（Survival Time (year/month/day)），不做数值换算。',
      options: [{ v: 'year', t: 'year（年）' }, { v: 'month', t: 'month（月）' }, { v: 'day', t: 'day（天）' }],
    }, 'year')
    + TK.field({
      key: 'params.timeCol', label: '时间列名（可留空）', type: 'text', ph: '自动识别：time',
      tip: '留空则自动找 time / survival_time 之类的列名，找不到就用第 2 列。',
    }, '')
    + TK.field({
      key: 'params.statusCol', label: '状态列名（可留空）', type: 'text', ph: '自动识别：status',
      tip: '留空则自动识别 status / os / event 等；0/1、alive/dead 都能读。',
    }, '')
    + TK.field({
      key: 'params.dropCols', label: '不参与建模的列', type: 'text', ph: 'sample',
      tip: '用逗号分隔。样本 ID 列已自动排除，这里再补其它不该入模的列。',
    }, 'sample')
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="r3-run">开始做图</button>'
    + '<button class="btn sm" id="r3-next">下一步</button></div>'
    + '<div class="tk-hint" id="r3-msg">先确认列名与切点方法，再点「开始做图」。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="r3-name">文件名</label>'
    + '<input id="r3-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="r3-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="r3-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-drop" id="r3-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第 1 列样本名 / 时间 / 状态 / 其余为基因表达</span></div>'
    + '<div id="r3-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="r3-dmsg">缺失的基因值按 0 补，时间或状态缺失的行整行剔除。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="r3-run2">上传并做图</button>'
    + '<button class="btn sm" id="r3-csv">导出风险表</button>'
    + '<button class="btn sm" id="r3-csv2">导出系数表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('图形颜色',
      TK.field({ key: 'style.colorHigh', label: 'High 风险', type: 'color' }, S.style.colorHigh)
      + TK.field({ key: 'style.colorLow', label: 'Low 风险', type: 'color' }, S.style.colorLow)
      + TK.field({ key: 'style.colorAlive', label: 'Alive', type: 'color' }, S.style.colorAlive)
      + TK.field({ key: 'style.colorDead', label: 'Dead', type: 'color' }, S.style.colorDead)
      + TK.field({
        key: 'style.heatRamp', label: '表达色标', type: 'select',
        tip: '平台同款是「淡紫 → 白 → 红」。蓝白红在打印成黑白时层次更分明。',
        options: [{ v: 'plat', t: '平台同款（紫白红）' }, { v: 'bwr', t: '蓝白红' },
          { v: 'wr', t: '白红' }, { v: 'grey', t: '灰度' }],
      }, S.style.heatRamp)
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg))
    + sec('图表设置',
      TK.field({
        key: 'style.pointR', label: '点大小', type: 'range', min: 1, max: 5, step: 0.1,
        tip: '样本多时（>300）点会挤在一起，可以调小。',
      }, S.style.pointR)
      + TK.field({ key: 'style.rsH', label: '风险得分面板高', type: 'range', min: 50, max: 200, step: 4 }, S.style.rsH)
      + TK.field({ key: 'style.svH', label: '生存状态面板高', type: 'range', min: 50, max: 200, step: 4 }, S.style.svH)
      + TK.field({ key: 'style.barH', label: '分组色条高', type: 'range', min: 6, max: 30, step: 1 }, S.style.barH)
      + TK.field({ key: 'style.rowH', label: '热图行高', type: 'range', min: 12, max: 60, step: 2 }, S.style.rowH)
      + TK.field({
        key: 'style.showCutLine', label: '切点虚线', type: 'switch',
        tip: '贯穿风险得分与生存状态两块，标出分组分界。',
      }, S.style.showCutLine)
      + TK.field({ key: 'style.gridY', label: '生存面板网格线', type: 'switch' }, S.style.gridY))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 26, step: 1 }, S.style.titleSize)
      + TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font))
    + sec('坐标轴设置',
      TK.field({ key: 'style.labelSize', label: '轴标题字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.geneSize', label: '基因名字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.geneSize)
      + TK.field({
        key: 'style.timeLabel', label: '生存轴标题', type: 'text', ph: '留空 = Survival Time (year)',
        tip: '想写「Months after surgery」这类就填在这里。',
      }, S.style.timeLabel)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.heatMin', label: '热图下限（0=自动）', type: 'number', num: true, step: 0.5 }, S.style.heatMin)
      + TK.field({
        key: 'style.heatMax', label: '热图上限（0=6）', type: 'number', num: true, step: 0.5,
        tip: '平台用 0–6 截断表达值，超过上限的格子按上限取色（状态栏会报有多少格被截断）。',
      }, S.style.heatMax))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.legendTitleSize', label: '图例标题字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.legendTitleSize))
    + sec('图形大小',
      TK.field({
        key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 320,
        tip: '0 或留空 = 按左侧绘图区宽度自适应；高由内容决定，不用填。',
      }, S.style.width))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="r3-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="r3-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图在讲什么</b>：把每个样本的风险得分从小到大排好，紧接着往下画它的生存结局、'
    + '它属于哪一组、以及建模型那几个基因的表达。四段共用一条横轴，所以同一列就是一个病人。</p>'
    + '<p><b>风险得分不是现成的</b>：输入表只有表达量和结局，没有系数。本页用这些基因现场拟合'
    + '多因素 Cox，把线性预测值 Σβ·表达 作为风险得分（平台口径：直接用原始表达值，不做 log 变换）。'
    + '所以得分绝对值没有意义，只有相对顺序有意义；换一批基因得分范围会变。</p>'
    + '<p><b>怎么读</b>：第一段曲线单调上升是构造出来的（本来就按得分排序），'
    + '真正要看的是它有多陡——陡说明样本间风险差别大。'
    + '第二段如果红点（死亡）在右侧明显更多、更靠下，说明排序有效；'
    + '第三段色条只是把切点画出来；第四段热图用来核对方向：'
    + 'β>0 的基因应该在右侧（高风险）更红，β<0 的应该在左侧更红。'
    + '如果方向反了，说明这个基因在你的队列里是保护性的，不是画错。</p>'
    + '<p><b>三种切点的区别</b>：median 最稳、两组人数相等，是文献里最常见的做法，'
    + '但它跟结局无关，不保证分得好；roc 用生存状态做二分类、取 Youden 最大处，'
    + '分出来的两组差异往往更大，但<b>忽略了删失时间</b>（早期删失与晚期事件被同等对待），'
    + '属于近似做法；cutoff 适合你已经有一个临床认可的阈值时。'
    + '三种切点会给出不同的 HR，方法段必须写清用了哪一种——这也是这类图最常被审稿人挑的地方。</p>'
    + '<p><b>必须写进方法段的</b>：建模用了哪几个基因、Cox 是单因素还是多因素、'
    + '切点方法、样本量与事件数、随访时间单位。事件数少于变量数 ×10（EPV<10）时模型不稳，'
    + '这时得分排序本身就有较大随机性。</p>'
    + '<p><b>这张图不做的事</b>：不给你 C-index、不给校准曲线、不做外部验证。'
    + '它只是把「模型排序 + 结局 + 表达」摆在一起看，属于描述性展示。'
    + '要证明这个模型能用，还得配 KM 曲线（本平台的生存分析卡）、'
    + '时间依赖 ROC 与校准曲线，最好有独立验证集。</p>'
    + '<p><b>热图的截断</b>：默认 0–6（与平台一致）。表达值超过 6 的格子按 6 取色，'
    + '所以深红块之间的差别被压平了；需要看清高表达段的层次，把上限调到数据最大值即可。</p>'
    + '<p><b>方法学出处</b>：Mayakonda A, Lin DC, Assenov Y, Plass C, Koeffler HP. '
    + 'Maftools: efficient and comprehensive analysis of somatic variants in cancer. '
    + '<i>Genome Res</i> 2018;28:1747–56（这类三联图的常见实现）；'
    + 'Cox DR. Regression models and life-tables. <i>J R Stat Soc B</i> 1972;34:187–220.</p>'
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
    const el = view.querySelector('#r3-grid');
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

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.built = RISK3.build(S.rows, S.params);
      fitted = false;
      paint();
      const b = S.built;
      const el = view.querySelector('#r3-dmsg');
      if (el) {
        el.innerHTML = '<b>' + b.data.n + ' 例</b>，事件 ' + b.data.events + ' 例（'
          + (b.data.events / b.data.n * 100).toFixed(1) + '%），建模基因：'
          + TK.esc(b.data.genes.join(' + '))
          + (b.data.zeroFilled ? '；有 ' + b.data.zeroFilled + ' 个表达值缺失，已按 0 补' : '')
          + (b.data.dropped.length ? '；剔除 ' + b.data.dropped.length + ' 行（' + b.data.dropped[0].why + ' 等）' : '');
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
    if (w < 300) return;
    fitted = true;
    S.style.width = Math.min(760, w);
    const el = view.querySelector('#f_style_width');
    if (el) el.value = S.style.width;
  }

  /* 首屏量到的宽度可能还是「侧栏未收起」时的值，隔一帧再校一次，
   * 避免整图被 CSS 等比缩小、字号发虚。只校一次，不做 resize 监听。 */
  let refitPending = false;
  function refitLater() {
    if (refitPending) return;
    refitPending = true;
    requestAnimationFrame(() => {
      refitPending = false;
      const host = view.querySelector('#tk-plot');
      const w = Math.floor(host ? host.clientWidth : 0);
      if (w < 300 || Math.abs(w - S.style.width) < 12) return;
      S.style.width = Math.min(760, w);
      const el = view.querySelector('#f_style_width');
      if (el) el.value = S.style.width;
      if (S.built) paint();
    });
  }

  function paint() {
    const b = S.built;
    if (!b) return;
    fitCanvas();
    refitLater();
    const r = RISK3.render(b, S.style);
    ui.setPlot(r.svg);
    ui.setChips('<span class="chip ok">样本 <b>' + b.data.n + '</b></span>'
      + '<span class="chip">事件 <b>' + b.data.events + '</b></span>'
      + '<span class="chip">基因 <b>' + b.data.p + '</b></span>'
      + '<span class="chip">切点 <b>' + b.cut.toFixed(2) + '</b></span>'
      + '<span class="chip">High/Low <b>' + b.nHigh + '/' + (b.data.n - b.nHigh) + '</b></span>'
      + (b.hr ? '<span class="chip">HR <b>' + b.hr.est.toFixed(2) + '</b></span>' : '')
      + (b.lr ? '<span class="chip">log-rank p <b>' + fmtP(b.lr.p) + '</b></span>' : ''));
    ui.setStatus('切点方法 ' + b.cutInfo
      + '；多因素 Cox：' + b.data.genes.map((g, j) => g + ' β=' + b.fit.beta[j].toFixed(3)
        + '(HR ' + Math.exp(b.fit.beta[j]).toFixed(2) + ')').join('、')
      + (b.hr ? '；High vs Low HR ' + b.hr.est.toFixed(2) + '（' + b.hr.lo.toFixed(2) + '–' + b.hr.hi.toFixed(2) + '）' : '')
      + (r.over ? '；热图 ' + r.hMax + ' 以上有 ' + r.over + ' 格被截断' : ''));
  }

  function fmtP(p) {
    if (!isFinite(p)) return 'NA';
    if (p < 1e-3) return p.toExponential(1);
    return p.toFixed(3);
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 12) throw new Error('至少要 12 行（含表头）');
    S.rows = rows;
    const nameEl = view.querySelector('#r3-name');
    if (nameEl) nameEl.value = label;
    const el = view.querySelector('#r3-dmsg');
    if (el) el.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行，'
      + Math.max(0, (rows[0] || []).length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/risk3/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（232 例 × 4 基因，事件 43 例）');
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
  view.querySelector('#r3-pick').addEventListener('click', () => view.querySelector('#r3-drop').click());
  view.querySelector('#r3-demo').addEventListener('click', loadDemo);
  view.querySelector('#r3-run').addEventListener('click', run);
  view.querySelector('#r3-run2').addEventListener('click', run);
  view.querySelector('#r3-next').addEventListener('click', () => {
    const tabs = view.querySelectorAll('.tk-tab');
    if (tabs[1]) tabs[1].click();
  });
  view.querySelector('#r3-csv').addEventListener('click', () => {
    if (!S.built) { Tools.toast('先做图', true); return; }
    Tools.download(RISK3.toCsv(S.built), 'risk_score_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#r3-csv2').addEventListener('click', () => {
    if (!S.built) { Tools.toast('先做图', true); return; }
    Tools.download(RISK3.coefCsv(S.built), 'cox_coef_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#r3-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, RISK3.DEFAULT_STYLE);
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    fitted = false;
    if (S.built) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#r3-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.risk3', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  Tools.dropzone(view.querySelector('#r3-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    /* 这几项要重算 Cox，其余只重画 */
    if (path === 'params.method' || path === 'params.cutoff' || path === 'params.timeUnit'
      || path === 'params.timeCol' || path === 'params.statusCol' || path === 'params.dropCols') {
      if (!S.rows) return;
      if (path === 'params.cutoff' && S.params.method !== 'cutoff') return;
      run();
      return;
    }
    paint();
  });

  ui.onExport(() => 'risk_triple_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.risk3') || 'null');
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
