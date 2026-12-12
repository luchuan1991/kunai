/* 云雨箱线列线图（页面版）：Cox 列线图 + 连续因子上的 half-violin 与箱线
 *
 * 四页签：参数设置 / 上传数据 / 图形设置 / 说明。
 */
Pages.tool_rainnomogram = function (view, it) {
  const S = {
    rows: null, data: null, fit: null, nomo: null,
    params: { predTime: 366, timeUnit: 'day', timeCol: 'Time', statusCol: 'Status', dropCols: 'Sample' },
    style: Object.assign({}, RN.DEFAULT_STYLE),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: 'Cox 列线图，连续因子的轴上叠半小提琴（云）与箱线（雨），把分布也画进打分卡',
  });

  /* ---------------- 页签 1：参数设置 ---------------- */
  ui.pane('参数设置',
    TK.field({
      key: 'params.predTime', label: '生存概率的时间', type: 'number', num: true, step: 30, min: 1,
      tip: '要预测的时点，与 Time 列同单位（常见 365/366 天、1/3/5 年）。概率轴会写成「366-day survival」。',
    }, S.params.predTime)
    + TK.field({
      key: 'params.timeUnit', label: 'Time 列的单位', type: 'select',
      tip: '只影响轴标题的写法（-day / -month / -year），不会换算数值——填的数必须与单位一致。',
      options: [{ v: 'day', t: '天' }, { v: 'month', t: '月' }, { v: 'year', t: '年' }],
    }, S.params.timeUnit)
    + TK.field({
      key: 'params.timeCol', label: '时间列名', type: 'text',
      tip: '默认 Time。换数据集时列名可能叫 time / OS.time / follow_up。',
    }, S.params.timeCol)
    + TK.field({
      key: 'params.statusCol', label: '状态列名', type: 'text',
      tip: '默认 Status（1 = 事件，0 = 删失）。',
    }, S.params.statusCol)
    + TK.field({
      key: 'params.dropCols', label: '排除的列（逗号分隔）', type: 'text',
      tip: 'ID 之类的列要排除，否则会被当成因子。默认排除 Sample。',
    }, S.params.dropCols)
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="rn-run">开始做图</button>'
    + '<button class="btn sm" id="rn-next">下一步</button></div>'
    + '<div class="tk-hint" id="rn-msg">分类变量（≤6 个水平或含文字）自动做哑变量，第一个水平为参照；'
    + '连续变量在轴上叠云雨图。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="rn-name">文件名</label>'
    + '<input id="rn-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="rn-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="rn-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-drop" id="rn-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">Time / Status / 若干预测因子</span></div>'
    + '<div id="rn-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="rn-dmsg">连续变量的缺失用中位数填补，分类变量按原值。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="rn-run2">上传并做图</button>'
    + '<button class="btn sm" id="rn-csv">导出得分表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 1) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('图形宽度',
      TK.field({ key: 'style.width', label: '画布宽', type: 'number', num: true, step: 20, min: 380 }, S.style.width)
      + TK.field({
        key: 'style.axisW', label: '轴的最大长度', type: 'range', min: 200, max: 1000, step: 10,
        tip: 'Points 轴 0–100 的长度；其他因子轴按得分比例缩。',
      }, S.style.axisW)
      + TK.field({ key: 'style.height', label: '画布高（0 = 自适应）', type: 'number', num: true, step: 20, min: 0 }, S.style.height))
    + sec('图形设置',
      TK.field({ key: 'style.showCloud', label: '显示云（半小提琴）', type: 'switch',
        tip: '密度曲线，用来看该变量在样本里的分布形状——双峰还是单峰，一眼能看出来。' }, S.style.showCloud)
      + TK.field({ key: 'style.showBox', label: '显示箱线（雨）', type: 'switch',
        tip: '中位数、四分位与 1.5 IQR 须。关掉只剩密度，图更轻但看不到离散程度。' }, S.style.showBox)
      + TK.field({ key: 'style.cloudH', label: '云的高度', type: 'range', min: 8, max: 48, step: 1 }, S.style.cloudH)
      + TK.field({ key: 'style.boxH', label: '箱线高度', type: 'range', min: 4, max: 20, step: 1 }, S.style.boxH)
      + TK.field({ key: 'style.rowH', label: '分类行行距', type: 'range', min: 20, max: 50, step: 1 }, S.style.rowH))
    + sec('图形边距',
      TK.field({ key: 'style.pad', label: '外边距', type: 'range', min: 4, max: 40, step: 1 }, S.style.pad)
      + TK.field({ key: 'style.labelW', label: '左侧标签宽', type: 'range', min: 60, max: 220, step: 4,
        tip: '因子名很长（MGMT_promoter_status）时会自动加宽，这里是最小值。' }, S.style.labelW))
    + sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({ key: 'style.labelSize', label: '因子名字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.catLabelSize', label: '分类标签字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.catLabelSize)
      + TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize))
    + sec('颜色设置',
      TK.field({ key: 'style.cloudFill', label: '云填充色', type: 'color' }, S.style.cloudFill)
      + TK.field({ key: 'style.cloudEdge', label: '云边线色', type: 'color' }, S.style.cloudEdge)
      + TK.field({ key: 'style.boxFill', label: '箱线填充色', type: 'color' }, S.style.boxFill)
      + TK.field({ key: 'style.boxEdge', label: '箱线边线色', type: 'color' }, S.style.boxEdge)
      + TK.field({ key: 'style.axisColor', label: '轴线与文字色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.background', label: '背景色', type: 'color' }, S.style.background))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="rn-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="rn-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这是什么</b>：列线图 + 云雨图。每个连续因子的轴上多画了两层东西——'
    + '上面那团淡蓝色的「云」是该变量在样本里的概率密度（半小提琴），'
    + '中间的「雨」是箱线（中位数、四分位、1.5 倍 IQR 须）。'
    + '这样读者不只知道「年龄越大得分越高」，还知道「样本里的年龄集中在 50–65 岁」——'
    + '一个落在 85 岁的分数其实是外推，这点在普通列线图上是看不出来的。</p>'
    + '<p><b>得分怎么来的</b>：Cox 偏似然（Breslow ties）拟合，分类变量做哑变量（第一水平为参照）。'
    + '因子 j 的效应范围 Δ_j 取该因子 LP 贡献的极差，最大者记 100 分，其余按比例缩放。'
    + '所以分类变量的几个水平之间不是等距的——距离由各自的回归系数决定。</p>'
    + '<p><b>为什么用 Cox 而不是 Logistic</b>：这张卡是生存分析场景（Time + Status），'
    + '要考虑删失。概率轴由 Breslow 基线累积风险换算：S(t|x) = exp(−H0(t)·exp(LP))，'
    + '轴标题按你填的时间点自动写成「366-day survival」这类。</p>'
    + '<p><b>类型判定规则</b>：一列若含任何非数字内容，或去重后 ≤6 个且全是整数，就按分类处理；'
    + '否则按连续处理。所以性别编码成 0/1 会被当分类（正确），'
    + '而「分期 1/2/3/4」也会被当分类（多数情况正确，但若你认为分期是等距的，需要自己改）。</p>'
    + '<p><b>缺失处理</b>：连续变量的缺失用该列中位数填补（并记录填补了多少行）；'
    + '分类变量按原值参与哑变量，空值归到参照水平。Time 或 Status 缺失的行直接剔除。</p>'
    + '<p><b>必须写进方法段的</b>：样本量与事件数、变量筛选过程、分类变量的参照水平、'
    + 'ties 的处理（Breslow）、以及有没有做内部验证。列线图是模型的可视化，'
    + '可信度取决于模型本身——只有图没有 C-index 与校准曲线，审稿人不会放过。</p>'
    + '<p><b>方法学出处</b>：Iasonos A, et al. How to build and interpret a nomogram for cancer prognosis. '
    + '<i>J Clin Oncol</i> 2008;26:1364–70；Allen M, et al. Raincloud plots. '
    + '<i>Wellcome Open Res</i> 2019;4:63（云雨图的原始出处）。</p>'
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
    const el = view.querySelector('#rn-grid');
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
      S.data = RN.parse(S.rows, S.params);
      S.fit = RN.coxFit(S.data.X, S.data.time, S.data.status);
      S.nomo = RN.buildNomogram(S.fit, S.data, S.params);
      paint();
      const el = view.querySelector('#rn-dmsg');
      if (el) {
        el.innerHTML = '<b>' + S.data.n + ' 例</b>，事件 ' + S.data.events + ' 例；因子 '
          + S.data.factors.length + ' 个（连续 ' + S.data.factors.filter((f) => f.kind === 'cont').length
          + '，分类 ' + S.data.factors.filter((f) => f.kind === 'cat').length + '）';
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
    S.style.axisW = Math.max(240, Math.min(900, S.style.width - 150));
    ['width', 'axisW'].forEach((k) => {
      const el = view.querySelector('#f_style_' + k);
      if (el) el.value = S.style[k];
    });
  }

  function paint() {
    if (!S.nomo) return;
    fitCanvas();
    ui.setPlot(RN.render(S.nomo, S.style));
    const nm = S.nomo;
    const top = nm.info.slice().sort((a, b) => b.score - a.score)[0];
    ui.setChips('<span class="chip ok">样本 <b>' + nm.n + '</b></span>'
      + '<span class="chip">事件 <b>' + nm.events + '</b></span>'
      + '<span class="chip">因子 <b>' + nm.info.length + '</b></span>'
      + '<span class="chip">总分上限 <b>' + nm.maxTotal.toFixed(0) + '</b></span>'
      + (top ? '<span class="chip">最强因子 <b>' + top.f.name + '</b></span>' : ''));
    const parts = nm.info.map((x) => {
      if (x.f.kind === 'cont') return x.f.name + ' β=' + nm.fit.beta[x.f.col].toFixed(3);
      return x.f.name + '(' + x.levels.map((lv, i) => lv + ' ' + (x.contribs[i] || 0).toFixed(2)).join(' / ') + ')';
    });
    ui.setStatus('Cox（Breslow）：' + parts.join('；')
      + '；概率轴按 ' + nm.predTime + ' 时点的基线累积风险换算');
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 21) throw new Error('至少要有 20 行样本');
    S.rows = rows;
    S.fit = null;
    const nameEl = view.querySelector('#rn-name');
    if (nameEl) nameEl.value = label;
    const el = view.querySelector('#rn-dmsg');
    if (el) el.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行，'
      + Math.max(0, (rows[0] || []).length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/rainnomogram/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（TCGA 胶质瘤 671 例，255 事件）');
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
  view.querySelector('#rn-pick').addEventListener('click', () => view.querySelector('#rn-drop').click());
  view.querySelector('#rn-demo').addEventListener('click', loadDemo);
  view.querySelector('#rn-run').addEventListener('click', run);
  view.querySelector('#rn-run2').addEventListener('click', run);
  view.querySelector('#rn-next').addEventListener('click', () => {
    const tabs = view.querySelectorAll('.tk-tab');
    if (tabs[1]) tabs[1].click();
  });
  view.querySelector('#rn-csv').addEventListener('click', () => {
    if (!S.nomo) { Tools.toast('先做图', true); return; }
    Tools.download(RN.toCsv(S.nomo), 'rain_nomogram_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#rn-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, RN.DEFAULT_STYLE);
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    fitted = false;
    if (S.nomo) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#rn-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.rainnomogram', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  Tools.dropzone(view.querySelector('#rn-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path.indexOf('params.') === 0) { if (S.rows) run(); return; }
    if (path === 'style.width' || path === 'style.axisW') fitted = true;
    paint();
  });

  ui.onExport(() => 'rain_nomogram_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.rainnomogram') || 'null');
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
