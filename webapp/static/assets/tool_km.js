/* Kaplan-Meier 生存曲线（页面版）
 *
 * 四页签：参数选择 / 上传数据 / 图形设置 / 说明（与原平台一致）。
 * 数据 → 分组（maxstat / 中位数 / 手动，或直接用药已有的分类列）
 *      → 每组 KM 估计 + Greenwood 置信区间 + log-rank 检验 → 出图。
 */
Pages.tool_km = function (view, it) {
  const S = {
    rows: null, data: null, grp: null,
    params: { timeUnit: 'day', groupMethod: 'maxstat', manualCut: '', groupCol: '', showCI: false },
    style: Object.assign({}, KM.DEFAULT_STYLE, { showCI: false }),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: 'Kaplan-Meier 估计：阶梯曲线 + 删失标记 + log-rank 检验，两组或多组',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    '<div class="tk-sec" style="margin:2px 0 8px"><b>参数选择</b></div>'
    + TK.field({
      key: 'params.timeUnit', label: '生存时间单位', type: 'select',
      tip: 'day：时间列按天记，出图前统一 ÷30 换成月，横轴写 Months；'
        + 'month：不做换算；year：不做换算，横轴写 Years。',
      options: [{ v: 'day', t: 'day' }, { v: 'month', t: 'month' }, { v: 'year', t: 'year' }],
    }, 'day')
    + TK.field({
      key: 'params.groupMethod', label: '分组方法', type: 'select',
      tip: 'maxstat.test：在所有切点上取 log-rank χ² 最大处（约等于 R maxstat.test）；'
        + '中位数：按分组变量的中位数二分；手动：自己填一个切点。'
        + '若分组列本身是文字（如 High/Low），无论选哪个都直接用它的水平。',
      options: [
        { v: 'maxstat', t: 'maxstat.test' },
        { v: 'median', t: '中位数' },
        { v: 'manual', t: '手动输入数值' },
      ],
    }, 'maxstat')
    + TK.field({
      key: 'params.manualCut', label: '切点数值（手动时生效）', type: 'number', num: true, step: 0.1,
      tip: '分组变量大于该值记为 High。留空则退回中位数。',
    }, '')
    + TK.field({
      key: 'params.groupCol', label: '分组变量列', type: 'select',
      tip: '默认第 4 列。列本身是文字（High/Low、Male/Female）就直接按水平分组。',
      options: [{ v: '', t: '第 4 列（默认）' }],
    }, '')
    + TK.field({
      key: 'params.showCI', label: '是否展示置信区间', type: 'switch',
      tip: 'Greenwood 方差 + log-log 变换的 95% 区间。两组曲线交叉时色带会叠在一起，'
        + '正式发表建议关掉，把 CI 写进表格。',
    }, false)
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="km-run">开始做图</button>'
    + '<button class="btn sm" id="km-next">下一步</button></div>'
    + '<div class="tk-hint" id="km-msg">先确认时间单位与分组方法，再点「开始做图」。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="km-name">文件名</label>'
    + '<input id="km-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="km-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="km-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-drop" id="km-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">样本名 / 生存状态 / 生存时间 / 分组变量</span></div>'
    + '<div id="km-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="km-dmsg">时间或状态缺失的行整行剔除。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="km-run2">上传并做图</button>'
    + '<button class="btn sm" id="km-csv">导出曲线表</button>'
    + '<button class="btn sm" id="km-csv2">导出汇总表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('图形颜色',
      TK.field({ key: 'style.colors', label: '分组配色（逗号分隔）', type: 'text',
        tip: '按分组顺序取色，最多 6 组。默认蓝/红，与原平台一致。' }, S.style.colors.join(', '))
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg)
      + TK.field({ key: 'style.axisColor', label: '轴线与文字颜色', type: 'color' }, S.style.axisColor))
    + sec('图表设置',
      TK.field({ key: 'style.lineWidth', label: '曲线粗细', type: 'range', min: 0.6, max: 4, step: 0.1 }, S.style.lineWidth)
      + TK.field({ key: 'style.showCensor', label: '删失标记（+）', type: 'switch' }, S.style.showCensor)
      + TK.field({ key: 'style.censorSize', label: '删失标记大小', type: 'range', min: 3, max: 10, step: 0.5 }, S.style.censorSize)
      + TK.field({ key: 'style.showP', label: '显示 p 值', type: 'switch' }, S.style.showP)
      + TK.field({
        key: 'style.pPos', label: 'p 值位置', type: 'select',
        options: [{ v: 'bl', t: '左下' }, { v: 'tl', t: '左上' }, { v: 'br', t: '右下' }, { v: 'tr', t: '右上' }],
      }, S.style.pPos)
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
      + TK.field({ key: 'style.xMax', label: '横轴上限（0=自动）', type: 'number', num: true, step: 10 }, S.style.xMax)
      + TK.field({ key: 'style.xTicks', label: '横轴刻度段数', type: 'range', min: 3, max: 10, step: 1 }, S.style.xTicks)
      + TK.field({ key: 'style.yMax', label: '纵轴上限', type: 'number', num: true, step: 0.05 }, S.style.yMax))
    + sec('标签设置',
      TK.field({ key: 'style.yLabel', label: '纵轴标题', type: 'text' }, S.style.yLabel)
      + TK.field({ key: 'style.xLabel', label: '横轴标题', type: 'text', ph: '留空 = Months / Years' }, S.style.xLabel))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendTitle', label: '图例标题', type: 'text' }, S.style.legendTitle)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.legendTitleSize', label: '图例标题字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.legendTitleSize)
      + TK.field({
        key: 'style.legendPos', label: '图例位置', type: 'select',
        options: [{ v: 'tr', t: '右上' }, { v: 'tl', t: '左上' }, { v: 'br', t: '右下' }, { v: 'bl', t: '左下' }],
      }, S.style.legendPos)
      + TK.field({ key: 'style.highFirst', label: 'High 排在图例上方', type: 'switch' }, S.style.highFirst)
      + TK.field({ key: 'style.highLabel', label: '高组名称', type: 'text' }, S.style.highLabel)
      + TK.field({ key: 'style.lowLabel', label: '低组名称', type: 'text' }, S.style.lowLabel))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 300 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 240 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="km-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="km-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：每个阶梯下落处代表「这个时间点有事件发生」，'
    + '下落幅度 = 当时事件数 / 当时仍在随访的人数。阶梯之间的水平段说明这段时间没人发生事件；'
    + '曲线尾端的小十字（+）是删失——到那时仍存活、之后失访或研究结束。</p>'
    + '<p><b>中位生存时间</b>：曲线第一次掉到 0.5 以下的时间。如果曲线始终在 0.5 以上'
    + '（本例的 Low 组就是这样），中位生存时间记为 NR（not reached），'
    + '不是「算不出来」，而是随访期内没掉到一半，报告时要写 NR 并给出随访时间。</p>'
    + '<p><b>三种分组方法的区别</b>：maxstat.test 在所有可能切点上取 log-rank χ² 最大处，'
    + '所以它天然会让 p 值最小——<b>这个 p 值没有对切点搜索做多重比较校正</b>，'
    + 'R 的 maxstat.test 会给出基于 Lausen–Schumacher 近似的校正 p，通常明显更大。'
    + '本页给的是未校正值（与原平台的图一致），写文章时要么注明「切点为数据驱动」，'
    + '要么改用预先设定的切点（中位数 / 临床阈值）。中位数分组最稳、可复现，'
    + '但和结局无关，p 可能不显著；手动切点适合已有临床公认阈值时。</p>'
    + '<p><b>时间单位</b>：day 会先把时间 ÷30 换成月再计算（平台口径），'
    + '所以中位生存时间也是「月」。month / year 不做换算。'
    + '换算只影响刻度，不影响分组与 p 值——log-rank 对时间做单调变换是不变的。</p>'
    + '<p><b>置信区间</b>：Greenwood 方差 + log-log 变换，保证不越出 [0,1]。'
    + '曲线尾端样本少时区间会非常宽（本例红色 High 组在 100 月后只剩个位数在随访），'
    + '那段曲线的位置本身就不稳，读图时不要对尾部做过度解读。</p>'
    + '<p><b>必须写进方法段的</b>：时间单位与起算点（从手术/确诊算起）、事件定义、'
    + '删失规则、分组方法与切点值、样本量与事件数、随访时间的中位数。'
    + 'KM 是单因素分析，两组间差异只说「与预后相关」，要说「独立预后因素」得做多因素 Cox。</p>'
    + '<p><b>这张图不做的事</b>：不做多因素校正、不做时依效应检验、不给 C-index。'
    + '要校正混杂请用本平台的 COX 比例风险回归卡片；要检验比例风险假设用 cox.zph。</p>'
    + '<p><b>方法学出处</b>：Kaplan EL, Meier P. Nonparametric estimation from incomplete '
    + 'observations. <i>J Am Stat Assoc</i> 1958;53:457–81；'
    + 'Mantel N. Evaluation of survival data and two new rank order statistics. '
    + '<i>Cancer Chemother Rep</i> 1966;50:163–70（log-rank）；'
    + 'Lausen B, Schumacher M. Maximally selected rank statistics. <i>Biometrics</i> '
    + '1992;48:73–85（maxstat）。</p>'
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
    const el = view.querySelector('#km-grid');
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
    const opts = ['<option value="">第 4 列（默认）</option>'].concat(
      head.map((h, i) => h ? '<option value="' + TK.esc(h) + '">' + TK.esc(h) + '</option>' : '')
    );
    sel.innerHTML = opts.join('');
    sel.value = S.params.groupCol || '';
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.data = KM.parse(S.rows, S.params);
      S.grp = KM.groupify(S.data, S.params);
      paint();
      const el = view.querySelector('#km-dmsg');
      if (el) {
        el.innerHTML = '<b>' + S.data.n + ' 例</b>，事件 ' + S.data.events + ' 例（'
          + (S.data.events / S.data.n * 100).toFixed(1) + '%），分组变量：'
          + TK.esc(S.data.groupName)
          + (S.data.dropped ? '；剔除 ' + S.data.dropped + ' 行（时间或状态缺失）' : '');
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
    /* 画幅略高于宽（原文图接近 1:1），但高度必须留在容器内，
     * 否则 x 轴标题会被卡片下沿切掉。 */
    const h = Math.floor(host.clientHeight || 0);
    S.style.width = Math.min(620, Math.max(340, w - 20));
    S.style.height = Math.round(Math.min(S.style.width * 0.85,
      h > 300 ? h - 26 : S.style.width * 0.85));
    ['width', 'height'].forEach((k) => {
      const el = view.querySelector('#f_style_' + k);
      if (el) el.value = S.style[k];
    });
  }

  function paint() {
    const g = S.grp;
    if (!g) return;
    fitCanvas();
    S.style.showCI = !!S.params.showCI;
    const r = KM.render(g, S.style);
    ui.setPlot(r.svg);
    const meds = g.groups.map((x) => x.name + ' ' + (x.fit.median == null ? 'NR'
      : KM.fmtNum(x.fit.median) + (S.data.timeUnit === 'day' || S.data.timeUnit === 'month' ? ' 月' : ' 年')));
    ui.setChips('<span class="chip ok">样本 <b>' + S.data.n + '</b></span>'
      + '<span class="chip">事件 <b>' + S.data.events + '</b></span>'
      + g.groups.map((x) => '<span class="chip">' + TK.esc(x.name) + ' <b>' + x.n + '</b></span>').join('')
      + (g.lr ? '<span class="chip">log-rank p <b>' + KM.fmtP(g.lr.p) + '</b></span>' : '')
      + (g.hr ? '<span class="chip">HR <b>' + g.hr.est.toFixed(2) + '</b></span>' : ''));
    ui.setStatus(g.cutText + '；中位生存 ' + meds.join('，')
      + (g.hr ? '；High vs Low HR ' + g.hr.est.toFixed(2) + '（' + g.hr.lo.toFixed(2) + '–'
        + g.hr.hi.toFixed(2) + '）' : '')
      + (g.lr ? '；log-rank χ²=' + g.lr.chi2.toFixed(2) + '，p=' + KM.fmtP(g.lr.p) : '')
      + (g.method === 'maxstat' ? '；注意 p 未对切点搜索做多重比较校正' : ''));
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 6) throw new Error('至少要 6 行（含表头）');
    S.rows = rows;
    const nameEl = view.querySelector('#km-name');
    if (nameEl) nameEl.value = label;
    const el = view.querySelector('#km-dmsg');
    if (el) el.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行，'
      + Math.max(0, (rows[0] || []).length) + ' 列。';
    fillGroupCol();
    renderGrid();
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/km/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（632 例 TCGA 结肠癌，事件 128 例）');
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
  view.querySelector('#km-pick').addEventListener('click', () => view.querySelector('#km-drop').click());
  view.querySelector('#km-demo').addEventListener('click', loadDemo);
  view.querySelector('#km-run').addEventListener('click', run);
  view.querySelector('#km-run2').addEventListener('click', run);
  view.querySelector('#km-next').addEventListener('click', () => {
    const tabs = view.querySelectorAll('.tk-tab');
    if (tabs[1]) tabs[1].click();
  });
  view.querySelector('#km-csv').addEventListener('click', () => {
    if (!S.grp) { Tools.toast('先做图', true); return; }
    Tools.download(KM.toCsv(S.grp), 'km_curve_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#km-csv2').addEventListener('click', () => {
    if (!S.grp) { Tools.toast('先做图', true); return; }
    Tools.download(KM.summaryCsv(S.grp), 'km_summary_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#km-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, KM.DEFAULT_STYLE, { showCI: S.params.showCI, colors: KM.DEFAULT_STYLE.colors.slice() });
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    fitted = false;
    if (S.grp) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#km-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.km', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  Tools.dropzone(view.querySelector('#km-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'params.timeUnit' || path === 'params.groupMethod'
      || path === 'params.manualCut' || path === 'params.groupCol') {
      if (S.rows) run();
      return;
    }
    if (path === 'style.colors') {
      /* 逗号分隔的色值：只留形如 #RRGGBB / rgb() 的项，避免写坏后整图变黑 */
      const raw = typeof S.style.colors === 'string' ? S.style.colors : (S.style.colors || []).join(',');
      const arr = raw.split(/[,，;\s]+/).map((x) => x.trim())
        .filter((x) => /^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$/.test(x) || /^rgba?\(/i.test(x));
      S.style.colors = arr.length ? arr : KM.DEFAULT_STYLE.colors.slice();
    }
    paint();
  });

  ui.onExport(() => 'km_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.km') || 'null');
      if (saved) {
        if (saved.style) {
          S.style = Object.assign(S.style, saved.style);
          if (Array.isArray(saved.style.colors)) S.style.colors = saved.style.colors;
        }
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        view.querySelectorAll('[data-bind]').forEach((el) => {
          const v = TK.getPath(S, el.dataset.bind);
          if (el.type === 'checkbox') el.checked = !!v;
          else if (v != null) el.value = Array.isArray(v) ? v.join(',') : v;
        });
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
