/* 列线图（页面版）：Cox / Logistic → 得分轴 + 总分轴 + 生存概率轴
 *
 * 四页签：参数选择 / 上传数据 / 刻度设置 / 说明（与原平台一致）。
 * 拟合只在切换模型时重跑；改刻度或时间点只重建列线图（不重新拟合）。
 */
Pages.tool_nomogram = function (view, it) {
  const S = {
    rows: null, data: null, fit: null, nomo: null,
    params: {
      model: 'cox', timeUnit: 'year', predName: 'Risk',
      probs: '0.9,0.8,0.7,0.5,0.3,0.1,0.01',
      times: '1,3,5',
    },
    style: Object.assign({}, NM.DEFAULT_STYLE),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '拟合 Cox / Logistic，把每个预测因子换算成 0–100 分，函数刻度标出总分对应的生存概率',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.model', label: '构建的回归模型类型', type: 'select',
      tip: 'cox = 生存分析（需要 time 与 status 两列），轴上是 x-year survival；'
        + 'logist = 二分类（status 当 0/1），轴上是事件概率。',
      options: [{ v: 'cox', t: 'cox' }, { v: 'logist', t: 'logist' }],
    }, S.params.model)
    + TK.field({
      key: 'params.timeUnit', label: 'time 列的时间单位', type: 'select',
      tip: '仅 Cox 用。单位必须统一换算成年，否则 1/3/5 年生存的概率轴会整体错位。',
      options: [{ v: 'year', t: '年' }, { v: 'month', t: '月（自动 ÷12）' }, { v: 'day', t: '天（自动 ÷365.25）' }],
    }, S.params.timeUnit)
    + TK.field({
      key: 'params.predName', label: '预测变量的变量名', type: 'text',
      tip: '仅 logistic 用（Cox 会按时间点自动命名成「1-year survival」）。写「Risk of relapse」这类。',
    }, S.params.predName)
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="nm-run">开始做图</button>'
    + '<button class="btn sm" id="nm-next">下一步</button></div>'
    + '<div class="tk-hint" id="nm-msg">数据要求：第一列 time（年）、第二列 status（1 死亡 / 0 存活），'
    + '其余列预测因子。列名里的空格与 - 会在读入时统一成 . 。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="nm-name">文件名</label>'
    + '<input id="nm-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="nm-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="nm-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-drop" id="nm-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">time / status / 若干预测因子</span></div>'
    + '<div id="nm-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="nm-dmsg">含缺失的行会被整行剔除。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="nm-run2">上传并做图</button>'
    + '<button class="btn sm" id="nm-csv">导出得分表</button></div>');

  /* ---------------- 页签 3：刻度设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('刻度设置',
    '<div class="tk-note" style="color:#C0392B">注：刻度线标签用「,」分割，例：0,0.5,1</div>'
    + sec('概率轴',
      TK.field({
        key: 'params.probs', label: '概率刻度', type: 'text',
        tip: '默认 0.9,0.8,0.7,0.5,0.3,0.1,0.01。只保留你关心的档位，否则右端会挤成一片。',
      }, S.params.probs)
      + TK.field({
        key: 'params.times', label: '生存时间点（年）', type: 'text',
        tip: '仅 Cox 用。写成 1,3,5 就生成三条轴；写 1 就只出一条「1-year survival」。',
      }, S.params.times))
    + sec('图表设置',
      TK.field({ key: 'style.rowH', label: '行距', type: 'range', min: 14, max: 44, step: 1 }, S.style.rowH)
      + TK.field({ key: 'style.labelSize', label: '左侧标签字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.lineWidth', label: '线宽', type: 'range', min: 0.4, max: 2.5, step: 0.1 }, S.style.lineWidth)
      + TK.field({ key: 'style.showPoints', label: '显示 Points 轴', type: 'switch',
        tip: '顶部的 0–100 参照轴。关掉后各变量轴仍然按同一比例画，只是少了参照。' }, S.style.showPoints))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '字体颜色', type: 'color' }, S.style.titleColor))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 380 }, S.style.width)
      + TK.field({
        key: 'style.height', label: '高（0 = 按内容自适应）', type: 'number', num: true, step: 20, min: 0,
        tip: '0 表示按「行数 × 行距 + 边距」自动算，变量多少个都不会留大片空白。',
      }, S.style.height)
      + TK.field({ key: 'style.labelW', label: '左侧标签宽', type: 'range', min: 70, max: 220, step: 5 }, S.style.labelW)
      + TK.field({ key: 'style.axisW', label: '轴的最大长度', type: 'range', min: 200, max: 900, step: 10 }, S.style.axisW))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="nm-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="nm-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>列线图怎么读</b>：每个预测因子一条轴，轴上刻着取值；取到某个值就向上读 Points 轴的读数，'
    + '所有因子的分数加起来得到 Total Points，再在下方三条生存概率轴上读对应的 1/3/5 年生存率。'
    + '分数越高、生存率越低。三个人一起算，就是一张「个体化预测」的现场演示——这也是它在临床文章里长盛不衰的原因。</p>'
    + '<p><b>分数是怎么来的</b>：先拟合 Cox（或 Logistic）得到各变量的回归系数 β，'
    + '变量 j 的效应范围 Δ_j = |β_j| ×（样本内极差）；把最大的 Δ 定为 100 分，其余按比例缩放。'
    + '所以「轴越长 = 这个变量对结局的影响越大」，一眼能看出主次。'
    + 'β 为负的变量，刻度方向会自动翻转（低风险取值在左侧、得分低），这是刻意的，不是画反了。</p>'
    + '<p><b>Cox 与 Logistic 的区别</b>：Cox 用偏似然（Breslow 处理 ties）、基线累积风险按 Breslow 估计，'
    + '输出的是「x 年生存概率」；Logistic 用 IRLS，输出的是「事件概率」。'
    + '同一份数据换成 Logistic，等于忽略随访时间，只当二分类——只有在随访时长几乎一致时才等价。</p>'
    + '<p><b>概率轴为什么疏密不均</b>：生存概率与线性预测值是指数关系，0.7/0.8/0.9 挤在一端、'
    + '0.01/0.1 拉得很开，这是模型本身的形状，不是排版问题。刻度太挤时把「概率刻度」里的小档位删掉几个。</p>'
    + '<p><b>必须写进方法段的</b>：样本量、事件数、变量筛选过程、Cox 还是 Logistic、'
    + 'ties 的处理（Breslow）、以及有没有做内部验证（bootstrap 校正 C-index / 校准曲线）。'
    + '列线图本身只是「模型的可视化」，它的可信度取决于模型，不取决于图好不好看。</p>'
    + '<p><b>常见错法</b>：①变量比事件多（EPV &lt; 10）就硬上，系数极不稳定，列线图看着漂亮但换个数据集就翻；'
    + '②把分类变量当连续编码（本页就是按数值处理的，Grade 1–4 当作等距），'
    + '若等级之间不是等距关系，应先做哑变量再拟合；③直接用训练集画图、不报 C-index 与校准曲线，'
    + '审稿人一定会问。</p>'
    + '<p><b>方法学出处</b>：Iasonos A, et al. How to build and interpret a nomogram for cancer prognosis. '
    + '<i>J Clin Oncol</i> 2008;26:1364–70；Harrell F. <i>Regression Modeling Strategies</i>（rms::nomogram 的得分口径）。</p>'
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
    const el = view.querySelector('#nm-grid');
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

  /* ---------------- 拟合与出图 ---------------- */
  function parseList(text, fallback) {
    const arr = String(text || '').split(/[,，\s]+/).map((x) => Number(x)).filter((x) => isFinite(x));
    return arr.length ? arr : fallback;
  }

  function opts() {
    return {
      model: S.params.model,
      timeUnit: S.params.timeUnit,
      predName: S.params.predName || 'Risk',
      probs: parseList(S.params.probs, [0.9, 0.8, 0.7, 0.5, 0.3, 0.1, 0.01]),
      times: parseList(S.params.times, [1, 3, 5]),
    };
  }

  /* 画布宽度跟绘图区走；高度默认交给内容算 */
  let fitted = false;
  function fitCanvas() {
    if (fitted) return;
    const host = view.querySelector('#tk-plot');
    const w = Math.floor(host ? host.clientWidth : 0);
    if (w < 360) return;
    fitted = true;
    S.style.width = Math.min(1000, w);
    /* 轴尽量吃满剩余宽度：轴短了概率刻度会挤成一坨 */
    S.style.axisW = Math.max(280, Math.min(900, S.style.width - S.style.labelW - 40));
    const el = view.querySelector('#f_style_width');
    if (el) el.value = S.style.width;
  }

  function paint() {
    if (!S.nomo) return;
    fitCanvas();
    ui.setPlot(NM.render(S.nomo, S.style));
    const nm = S.nomo;
    const top = nm.factors.slice().sort((a, b) => b.score - a.score)[0];
    ui.setChips('<span class="chip ok">样本 <b>' + nm.n + '</b></span>'
      + (nm.model === 'cox' ? '<span class="chip">事件 <b>' + nm.events + '</b></span>' : '')
      + '<span class="chip">因子 <b>' + nm.factors.length + '</b></span>'
      + '<span class="chip">总分上限 <b>' + nm.maxTotal.toFixed(0) + '</b></span>'
      + (top ? '<span class="chip">最强因子 <b>' + top.name + '</b></span>' : ''));
    ui.setStatus((nm.model === 'cox' ? 'Cox（Breslow）' : 'Logistic') + '：'
      + nm.factors.map((f) => f.name + ' β=' + f.beta.toFixed(3)).join('；')
      + (nm.model === 'cox' ? '；基线累积风险按 Breslow 估计，时间单位已换算成年' : ''));
  }

  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.data = NM.parse(S.rows, opts());
      S.fit = S.params.model === 'cox'
        ? NM.coxFit(S.data.X, S.data.time, S.data.status)
        : NM.logistFit(S.data.X, S.data.status);
      S.nomo = NM.buildNomogram(S.fit, S.data, opts());
      paint();
      const el = view.querySelector('#nm-dmsg');
      if (el) {
        el.innerHTML = '<b>' + S.data.n + ' 个样本</b> × ' + S.data.p + ' 个预测因子'
          + (S.data.model === 'cox' || S.params.model === 'cox' ? '，事件 ' + S.data.events : '')
          + (S.data.dropped ? '；剔除 ' + S.data.dropped + ' 行（缺失/非数值）' : '');
      }
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  /* 只改刻度/时间点：不用重新拟合 */
  function refresh() {
    if (!S.data || !S.fit) return;
    try {
      S.nomo = NM.buildNomogram(S.fit, S.data, opts());
      paint();
    } catch (err) { Tools.toast(err.message, true); }
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 12) throw new Error('至少要有 12 行样本');
    S.rows = rows;
    S.fit = null;
    const nameEl = view.querySelector('#nm-name');
    if (nameEl) nameEl.value = label;
    const el = view.querySelector('#nm-dmsg');
    if (el) el.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行，'
      + Math.max(0, (rows[0] || []).length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/nomogram/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（315 例 × 8 因子，time/status）');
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
  view.querySelector('#nm-pick').addEventListener('click', () => view.querySelector('#nm-drop').click());
  view.querySelector('#nm-demo').addEventListener('click', loadDemo);
  view.querySelector('#nm-run').addEventListener('click', run);
  view.querySelector('#nm-run2').addEventListener('click', run);
  view.querySelector('#nm-next').addEventListener('click', () => {
    const tabs = view.querySelectorAll('.tk-tab');
    if (tabs[1]) tabs[1].click();
  });
  view.querySelector('#nm-csv').addEventListener('click', () => {
    if (!S.nomo) { Tools.toast('先做图', true); return; }
    Tools.download(NM.toCsv(S.nomo), 'nomogram_scores_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#nm-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, NM.DEFAULT_STYLE);
    S.params = {
      model: 'cox', timeUnit: 'year', predName: 'Risk',
      probs: '0.9,0.8,0.7,0.5,0.3,0.1,0.01', times: '1,3,5',
    };
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    fitted = false;
    if (S.rows) run();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#nm-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.nomogram', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  Tools.dropzone(view.querySelector('#nm-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'params.model' || path === 'params.timeUnit') { if (S.rows) run(); return; }
    if (path === 'params.probs' || path === 'params.times' || path === 'params.predName') { refresh(); return; }
    if (path === 'style.width' || path === 'style.axisW') fitted = true;
    paint();
  });

  ui.onExport(() => 'nomogram_' + S.params.model + '_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.nomogram') || 'null');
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
