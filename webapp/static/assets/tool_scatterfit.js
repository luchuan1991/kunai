/* 多组散点拟合曲线（页面版）：长表 group / x / y → 每组一套点 + 一条拟合曲线 + 相关系数标注
 *
 * 版式对齐平台卡片：右侧四页签「参数选择 / 上传数据 / 图形设置 / 说明」。
 * 统计与绘制在 webapp/static/tools/scatterfit/scatterfit_core.js。
 */
Pages.tool_scatterfit = function (view, it) {
  const S = {
    rows: null, data: null, res: null,
    params: { fit: 'yes', method: 'pearson', maxDeg: 5 },
    style: Object.assign({}, SFIT.DEFAULT_STYLE),
  };
  S.style.colors = SFIT.PAL.slice();

  const ui = TK.shell(view, {
    title: it.name,
    sub: '每组一份散点 + 一条拟合曲线：点看分布，线看趋势，左上角标注给相关系数与 p',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.fit', label: '是否曲线拟合', type: 'select',
      tip: '选「是」才画拟合线。只看点的分布、不想要趋势线时关掉，相关系数仍会算。',
      options: [{ v: 'yes', t: '是' }, { v: 'no', t: '否' }],
    }, S.params.fit)
    + TK.field({
      key: 'params.method', label: '相关性方法', type: 'select',
      tip: 'Pearson 量线性关系、要求近似正态；Spearman 量单调关系（用秩）、抗离群；'
        + 'Kendall 基于一致对，小样本更稳。三者的 p 都按 t 近似（Kendall 用正态近似）。',
      options: SFIT.METHODS.map((m) => ({ v: m.id, t: m.id })),
    }, S.params.method)
    + TK.field({
      key: 'params.maxDeg', label: '多项式最高次幂', type: 'number', num: true, step: 1, min: 1, max: 9,
      tip: '拟合曲线从 1 次到 N 次逐个试，用 BIC（越小越好）挑一个，不是固定画 N 次曲线。'
        + '数据本来是直的就会被判成 1 次，不会被硬弯成 5 次。',
    }, S.params.maxDeg)
    + '<div class="tk-hint">曲线阶数按 BIC 自动选：数据线性就选 1 次，明显弯曲才升阶。'
    + '各组实际用的阶数会写进状态栏与导出的 CSV。</div>'
    + '<div class="tk-note" id="sf-deg"></div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="sf-next">下一步</button></div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="sf-name">文件名</label>'
    + '<input id="sf-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="sf-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="sf-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-row" style="margin:0 0 8px">'
    + '<button class="btn sm" id="sf-demo2" style="flex:1">参考示例（5 组，r≈0.9）</button></div>'
    + '<div class="tk-field"><label for="sf-recent">最近上传</label>'
    + '<select id="sf-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="sf-drop">把数据表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">三列：组别 / X / Y，组别相同的行属同一组</span></div>'
    + '<div id="sf-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="sf-msg">输入的是<b>原始观测</b>（每行一个样本），不是汇总后的 r。'
    + '只有两列数值时按「单组」处理；缺行会被剔除并计数。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="sf-run">上传</button>'
    + '<button class="btn sm" id="sf-csv">导出 r / p / 阶数</button></div>');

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
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }],
      }, S.style.font)
      + TK.field({ key: 'style.axisSize', label: '坐标轴字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.labelSize', label: '轴标题字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.annSize', label: '标注字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.annSize)
      + TK.field({ key: 'style.labelColor', label: '轴标题颜色', type: 'color' }, S.style.labelColor)
      + TK.field({ key: 'style.axisColor', label: '刻度数字颜色', type: 'color' }, S.style.axisColor))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '字体颜色', type: 'color' }, S.style.titleColor))
    + sec('图形设置',
      TK.field({ key: 'style.xTitle', label: 'X 轴标题名', type: 'text', ph: '留空 = 用列名' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题名', type: 'text', ph: '留空 = 用列名' }, S.style.yTitle)
      + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.pointSize', label: '点大小', type: 'range', min: 1.5, max: 9, step: 0.2 }, S.style.pointSize)
      + TK.field({ key: 'style.pointAlpha', label: '点透明度', type: 'range', min: 0.1, max: 1, step: 0.05 }, S.style.pointAlpha)
      + TK.field({ key: 'style.showFit', label: '显示拟合曲线', type: 'switch' }, S.style.showFit)
      + TK.field({ key: 'style.lineWidth', label: '曲线粗细', type: 'range', min: 0.6, max: 8, step: 0.2 }, S.style.lineWidth))
    + sec('图形颜色',
      '<div class="tk-hint" style="margin:2px 0 4px">各组颜色（左侧为组名，右侧色块即该组颜色）</div>'
      + '<div id="sf-colors" class="tk-grid2" style="margin-bottom:8px"></div>'
      + TK.field({ key: 'style.panelBg', label: '绘图区底色', type: 'color' }, S.style.panelBg)
      + TK.field({ key: 'style.panelBorder', label: '边框颜色', type: 'color' }, S.style.panelBorder)
      + TK.field({ key: 'style.annHeaderBg', label: '标注表头底色', type: 'color' }, S.style.annHeaderBg)
      + TK.field({ key: 'style.annText', label: '标注表头字色', type: 'color' }, S.style.annText)
      + TK.field({ key: 'style.gridColor', label: '网格线颜色', type: 'color' }, S.style.gridColor))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.legendSize))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="sf-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="sf-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b><br>同一横纵坐标上有几组样本，每组一套散点、一条拟合曲线，'
    + '左上角按组列出相关系数与 p。看三件事：点的云团是否随 X 上升（方向）、'
    + '云团有多宽（离散）、线有多陡（效应大小）。</p>'
    + '<p><b>为什么把 r 和拟合线放在一起</b><br>r 只说明「一起变」的强度，不说明形状。'
    + '同一批数据里 r 可以一样而形状完全不同（一条直线、一个 U 形、两个离群点撑起来的斜线）。'
    + '线是形状，r 是强度，两者一起看才不会被单个数字误导。</p>'
    + '<p><b>拟合阶数怎么定</b><br>从 1 次到「多项式最高次幂」逐个拟合，用 BIC = n·ln(RSS/n) + k·ln(n) 挑最小的那个。'
    + 'BIC 对多一个参数要罚 ln(n)，所以数据本来是直的不会被弯成 5 次；'
    + '真的明显弯曲（比如剂量-反应曲线）才会升到 2–3 次。'
    + '各组独立选阶，所以同一张图里不同组可能用不同阶数，具体值见状态栏与导出表。</p>'
    + '<p><b>三种相关系数</b><br>Pearson 量线性关系，对离群值敏感；Spearman 对秩次求相关，量单调关系、'
    + '抗离群；Kendall 基于一致对，小样本更稳。三者差距大，本身就是「关系不线性或有离群点」的信号。'
    + 'p 值：Pearson / Spearman 用 t 分布双尾（df = n−2），与 R <code>cor.test</code> 一致；'
    + 'Kendall 用正态近似，R 在 n&lt;50 且无 ties 时用精确分布，强相关时本页 p 会偏小。</p>'
    + '<p><b>拟合曲线不等于因果关系，也不等于模型</b><br>它只是把点云的趋势描出来，'
    + '没有置信带、没有外推能力。x 超出数据范围的部分不要读。'
    + '要做预测请用回归模型并报交叉验证指标。</p>'
    + '<p><b>多重比较</b><br>一组一张图就是一次检验，组多时没有做校正；'
    + '如果要在同一批数据上比较很多组，建议 BH-FDR 校正后再读 p。</p>'
    + '<p><b>示例数据</b><br>Condition1/2/3 三组、210 个样本（<code>var1</code> 与 <code>var2</code>），'
    + 'r 分别为 0.12 / −0.011 / 0.039，p 都大于 0.29 —— 这批数据在两组变量之间没有可检出的相关，'
    + '图上会看到三条几乎水平的线，这是数据本身的样子，不是画错了。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = '';
    i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function renderGrid() {
    const el = view.querySelector('#sf-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。点「示例数据」或把表拖进来。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 4);
    let h = '<div style="max-height:236px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (_, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('')
      + '</tr><tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + (t[0] || []).slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 16).forEach((r, i) => {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 2) + '</th>'
        + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j > 0)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 ' + Math.min(15, t.length - 1) + ' 行 × 前 ' + nCol + ' 列。</div>';
  }

  /* ---------------- 颜色输入（组数变动时重建） ---------------- */
  function renderColors() {
    const host = view.querySelector('#sf-colors');
    if (!host) return;
    const names = (S.res && S.res.groups.map((g) => g.name)) || (S.data && S.data.groups.map((g) => g.name)) || [];
    const K = Math.max(1, names.length);
    while (S.style.colors.length < K) S.style.colors.push(SFIT.PAL[S.style.colors.length % SFIT.PAL.length]);
    let h = '';
    for (let k = 0; k < K; k++) {
      /* 标签只放组名：面板窄，再加「颜色」两个字会被折成两行（"Condition1 颜/色"） */
      h += TK.field({
        key: 'style.colors.' + k,
        label: names[k] || ('组 ' + (k + 1)),
        type: 'color',
      }, S.style.colors[k]);
    }
    host.innerHTML = h;
  }

  /* ---------------- 出图 ---------------- */
  function paint(secs) {
    if (!S.res) return;
    while (S.style.colors.length < S.res.groups.length) {
      S.style.colors.push(SFIT.PAL[S.style.colors.length % SFIT.PAL.length]);
    }
    const st = Object.assign({}, S.style, { colors: S.style.colors.slice() });
    ui.setPlot(SFIT.render(S.res, st));

    const res = S.res;
    const m = SFIT.METHODS.find((x) => x.id === res.method) || SFIT.METHODS[0];
    const best = res.groups.slice().sort((a, b) => Math.abs(b.r) - Math.abs(a.r))[0];
    const sig = res.groups.filter((g) => isFinite(g.p) && g.p < 0.05).length;
    const degs = res.fit ? res.groups.map((g) => g.deg).join('/') : '未拟合';

    ui.setChips('<span class="chip">分组 <b>' + res.nGroups + '</b></span>'
      + '<span class="chip">样本 <b>' + res.n + '</b></span>'
      + '<span class="chip">方法 <b>' + m.id + '</b></span>'
      + '<span class="chip">阶数 <b>' + degs + '</b></span>'
      + (sig ? '<span class="chip ok">显著 <b>' + sig + '/' + res.nGroups + '</b></span>'
        : '<span class="chip warn">无显著组</span>'));

    const f2 = (v) => (isFinite(v) ? (Math.abs(v) < 0.01 && v !== 0 ? v.toExponential(1) : v.toFixed(2)) : 'NA');
    ui.setStatus(res.nGroups + ' 组、' + res.n + ' 个样本；' + m.id + '；'
      + (res.fit ? '拟合阶数（BIC）' + res.groups.map((g) => g.name + ':' + g.deg).join('、') + '；' : '未画拟合线；')
      + '最强一组 ' + best.name + ' ' + m.sym + '=' + f2(best.r) + '（p=' + SFIT.fmtP(best.p) + '）'
      + (sig ? '；' + sig + ' 组 p<0.05' : '；没有一组达到 p<0.05')
      + (secs != null ? '；用时 ' + secs + 's' : ''));

    const degEl = view.querySelector('#sf-deg');
    if (degEl) {
      degEl.innerHTML = res.fit
        ? '各组 BIC 选阶：' + res.groups.map((g) => TK.esc(g.name) + ' → <b>' + g.deg + '</b> 次'
          + '（R²=' + (isFinite(g.r2) ? g.r2.toFixed(3) : 'NA') + '）').join('；')
        : '';
    }
    renderColors();
  }

  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    const t0 = (typeof performance !== 'undefined' ? performance.now() : Date.now());
    try {
      S.data = SFIT.parse(S.rows);
      S.res = SFIT.compute(S.data, {
        method: S.params.method,
        maxDeg: S.params.maxDeg,
        fit: S.params.fit !== 'no',
      });
      const secs = (((typeof performance !== 'undefined' ? performance.now() : Date.now()) - t0) / 1000).toFixed(2);
      paint(secs);
    } catch (err) {
      console.error(err);
      S.data = null; S.res = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 3) throw new Error('至少要有一行表头和两个样本');
    S.rows = rows;
    renderGrid();
    const nameEl = view.querySelector('#sf-name');
    if (nameEl) nameEl.value = label;
    const msg = view.querySelector('#sf-msg');
    if (msg) {
      const d = SFIT.parse(rows);
      msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + d.nGroups + ' 组 / ' + d.n + ' 个样本；'
        + 'X = <b>' + TK.esc(d.xName) + '</b>，Y = <b>' + TK.esc(d.yName) + '</b>'
        + (d.longFormat ? '' : '（检测为单组：前两列直接当 X、Y）')
        + (d.dropped ? '；' + d.dropped + ' 行缺值已剔除' : '') + '。';
    }
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/scatterfit/demo_data.json', { cache: 'no-store' })).text();
      const d = JSON.parse(txt);
      setTable(d.rows, 'demo_data.json');
      run();
    } catch (err) {
      Tools.toast('示例数据取不到：' + err.message, true);
    }
  }

  async function loadRef() {
    try {
      const txt = await (await fetch('/static/tools/scatterfit/demo_ref.json', { cache: 'no-store' })).text();
      const d = JSON.parse(txt);
      setTable(d.rows, 'demo_ref.json');
      run();
    } catch (err) {
      Tools.toast('参考示例取不到：' + err.message, true);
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
  view.querySelector('#sf-pick').addEventListener('click', () => view.querySelector('#sf-drop').click());
  view.querySelector('#sf-demo').addEventListener('click', loadDemo);
  view.querySelector('#sf-demo2').addEventListener('click', loadRef);
  view.querySelector('#sf-run').addEventListener('click', run);
  /* 「下一步」按卡片流程走：参数 → 上传 → 图形设置。参数一改已经重算过，
   * 这里只负责把用户带到下一块，不再重复跑一遍。 */
  view.querySelector('#sf-next').addEventListener('click', () => {
    const tab = Array.from(view.querySelectorAll('.tk-tab')).find((t) => /上传数据/.test(t.textContent));
    if (tab) tab.click();
  });
  view.querySelector('#sf-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先出图', true); return; }
    Tools.download(SFIT.toCsv(S.res), '多组散点拟合_' + Tools.stamp() + '.csv', 'text/csv');
  });

  view.querySelector('#sf-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, SFIT.DEFAULT_STYLE, { colors: SFIT.PAL.slice() });
    S.params = { fit: 'yes', method: 'pearson', maxDeg: 5 };
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    run();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#sf-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.scatterfit', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#sf-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#sf-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });

  ui.bind(S, (path) => {
    /* 参数变化直接重算：这张卡最贵的一步是多项式拟合，但 200 行 × 3 组只要几毫秒，
     * 没必要像决策树那样让用户再点一次按钮 */
    if (/^params\./.test(path)) { run(); return; }
    if (/^style\.colors\./.test(path)) { paint(); return; }
    if (S.res) paint();
  });

  ui.onExport(() => '多组散点拟合_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.scatterfit') || 'null');
      if (saved) {
        if (saved.style) S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        view.querySelectorAll('[data-bind]').forEach((el) => {
          const v = TK.getPath(S, el.dataset.bind);
          if (el.type === 'checkbox') el.checked = !!v;
          else if (v != null) el.value = v;
          else el.value = '';
        });
      }
    } catch (e) { /* localStorage 不可用时忽略 */ }
    await loadDemo();
  })();
};
