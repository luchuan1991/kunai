/* 时间序列分析相关图（数据作图卡片）
 *
 * 一张宽表进去，按所选口径算 ACF / PACF，出上下两张棒状图。
 * 改字体、字号、轴标题只重画；改建模方法或滞后阶数要重算。
 */
Pages.tool_tsacf = function (view, it) {
  const PRESET = {
    width: 700, height: 500,
    title: '', showTitle: true, titleSize: 13,
    xlab: 'Lag', ylab1: 'ACF', ylab2: 'PACF',
    font: 'Arial', axisSize: 11, tickSize: 9,
    ink: '#333333', ciColor: '#3b7fd4', zeroColor: '#8c8c8c', bg: '#ffffff',
    stemWidth: 1, capWidth: 3.6, showCap: true, showCi: true, showGrid: false,
  };

  const S = {
    rows: null, res: null, name: '',
    params: { method: 'GLM', maxLag: 36 },
    style: JSON.parse(JSON.stringify(PRESET)),
    running: false,
    statusText: '',
  };

  const ui = TK.shell(view, {
    title: it.name || '时间序列分析相关图',
    sub: 'ACF 与 PACF 上下两图，看滞后几阶显著、定 ARIMA 的 p 与 q',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.method', label: '建模方法', type: 'select',
      options: [
        { v: 'GLM', t: 'GLM（广义线性模型）' },
        { v: 'GAM', t: 'GAM（广义可加模型）' },
        { v: 'NONE', t: 'NONE（不建模）' },
      ],
      tip: 'GLM：Poisson 回归，time 取线性项，对残差求 ACF；GAM：time 换成限制性立方样条；'
        + 'NONE：直接对目标列求 ACF，不做任何调整。',
    }, S.params.method)
    + TK.field({
      key: 'params.maxLag', label: '滞后期最大值', type: 'number', num: true, step: 1, min: 1, max: 200,
      tip: '看季节性时一般取 36（周数据看 52、日数据看 365 需更长序列）。不能超过样本量的 1/3。',
    }, S.params.maxLag)
    + '<div class="tk-hint" id="ts-method-tip">—</div>'
    + '<div class="tk-row" style="margin-top:10px"><button class="btn sm primary ts-run" id="ts-next">下一步</button></div>'
    + '<div class="tk-hint" id="ts-param-hint" style="margin-top:6px"></div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="ts-name">文件名</label>'
    + '<input id="ts-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 10px">'
    + '<button class="btn sm primary" id="ts-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ts-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-drop" id="ts-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第一列放目标变量（如 death），time 列可选</span></div>'
    + '<textarea class="tk-input tk-area" id="ts-text" spellcheck="false" style="height:96px;margin-top:8px" '
    + 'placeholder="或直接粘贴：Tab 分隔，第一行是表头"></textarea>'
    + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="ts-parse">解析粘贴内容</button></div>'
    + '<div id="ts-grid" style="margin-top:8px"></div>'
    + '<div class="tk-hint" id="ts-msg">目标列默认取名为 death 的列；无此列则取第一个整列都是数值的列。</div>'
    + '<div class="tk-row" style="margin-top:10px;flex-wrap:wrap">'
    + '<button class="btn sm primary ts-run">开始做图</button>'
    + '<button class="btn sm" id="ts-csv">导出 ACF/PACF</button></div>'
    + '<div class="tk-hint" id="ts-dirty" style="margin-top:6px"></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN = [0];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('标题设置',
      TK.field({ key: 'style.showTitle', label: '显示图标题', type: 'switch' }, S.style.showTitle)
      + TK.field({ key: 'style.title', label: '图标题', type: 'text' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 24, step: 0.5 }, S.style.titleSize))
    + sec('坐标轴设置',
      '<div class="tk-hint" style="margin:0 0 4px">文本样式</div>'
      + TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: ['Arial', 'Times', 'Georgia', 'SimHei', 'Microsoft YaHei'],
      }, S.style.font)
      + TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text' }, S.style.xlab)
      + TK.field({ key: 'style.ylab1', label: 'Y 轴标题（ACF）', type: 'text' }, S.style.ylab1)
      + TK.field({ key: 'style.ylab2', label: 'Y 轴标题（PACF）', type: 'text' }, S.style.ylab2)
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.ink', label: '字体颜色', type: 'color' }, S.style.ink)
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg)
      + '</div>'
      + TK.field({ key: 'style.axisSize', label: '轴标题字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.axisSize)
      + '<div class="tk-hint" style="margin:6px 0 4px">标签样式</div>'
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 18, step: 0.5 }, S.style.tickSize)
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.ciColor', label: '置信带颜色', type: 'color' }, S.style.ciColor)
      + TK.field({ key: 'style.zeroColor', label: '零线颜色', type: 'color' }, S.style.zeroColor)
      + '</div>')
    + sec('棒与置信带',
      TK.field({ key: 'style.stemWidth', label: '棒线宽', type: 'range', min: 0.5, max: 4, step: 0.1 }, S.style.stemWidth)
      + TK.field({ key: 'style.capWidth', label: '棒端横线宽', type: 'range', min: 0, max: 10, step: 0.2 }, S.style.capWidth)
      + TK.field({ key: 'style.showCap', label: '显示棒端横线', type: 'switch' }, S.style.showCap)
      + TK.field({ key: 'style.showCi', label: '显示置信带（±1.96/√n）', type: 'switch' }, S.style.showCi)
      + TK.field({ key: 'style.showGrid', label: '显示横向网格', type: 'switch' }, S.style.showGrid))
    + sec('图形大小',
      '<div class="tk-hint" style="margin:0 0 6px">两图上下等高；宽度加大时棒子间距同步变宽。</div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.width', label: '宽度 px', type: 'number', num: true, step: 20, min: 360, max: 2400 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高度 px', type: 'number', num: true, step: 20, min: 300, max: 2000 }, S.style.height)
      + '</div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ts-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ts-save">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这两张图在做什么</b>：ACF 是序列与自身滞后 k 期的相关系数，PACF 是扣掉中间各期影响后'
    + '第 k 期的"净"相关。两根棒都在蓝色虚线内，说明该阶不显著。</p>'
    + '<p><b>怎么定阶</b>：ACF 拖尾 + PACF 在 p 阶截尾 → AR(p)；ACF 在 q 阶截尾 + PACF 拖尾 → MA(q)；'
    + '两者都拖尾 → ARMA。实际数据里"截尾"往往不干净，需结合 AIC/BIC 与残差白噪声检验一起看。</p>'
    + '<p><b>三种口径</b>：<b>NONE</b> 直接对目标列求自相关，最原始；<b>GLM</b> 先做 Poisson 回归'
    + '（time 线性 + 其余数值列），再对 Pearson 残差求 ACF，看的是"模型没解释掉的自相关"；'
    + '<b>GAM</b> 把 time 换成限制性立方样条（4 节点，df=3），更灵活地吸收长期趋势与季节波动。</p>'
    + '<p><b>置信带</b>：±1.96/√n 是白噪声的近似界，n 为参与计算的样本量。三个口径的 n 不同'
    + '（GLM/GAM 会按完整病例剔除缺失行），所以虚线位置也会变。</p>'
    + '<p><b>注意</b>：本工具算的是"原始序列或模型残差"的自相关，不做单位根检验、不做差分；'
    + '若序列有明显趋势或季节，NONE 口径的 ACF 会缓慢衰减，这是趋势造成的假象，不代表 AR 结构。</p>'
    + '<p><b>导出</b>：右上角 SVG / PNG / PDF / TIFF；「导出 ACF/PACF」给逐阶数值（含置信带上下限）。</p>'
    + '</div>');

  /* ---------------- 绘制 ---------------- */
  function paint() {
    if (!S.res) return;
    ui.setPlot(TSFIG.fig(S.res, S.style));
    const r = S.res;
    const sig = r.lags.slice(1).filter((k) => Math.abs(r.pacf[k]) > r.ci).length;
    ui.setChips('<span class="chip">方法 <b>' + r.method + '</b></span>'
      + '<span class="chip">n <b>' + r.n + '</b></span>'
      + '<span class="chip">滞后 <b>' + r.maxLag + '</b></span>'
      + '<span class="chip' + (sig ? ' ok' : '') + '">PACF 超界 <b>' + sig + '</b></span>');
    const el = document.getElementById('tk-status');
    if (el) el.textContent = S.statusText;
  }

  function updateMethodTip() {
    const m = S.params.method;
    const el = view.querySelector('#ts-method-tip');
    if (!el) return;
    const txt = m === 'NONE'
      ? '直接对目标列求 ACF / PACF，不做任何调整；适合刚拿到的原始序列。'
      : m === 'GAM'
        ? 'Poisson 回归 + time 的限制性立方样条（4 节点），对 Pearson 残差求 ACF；吸收长期趋势与季节。'
        : 'Poisson 回归，time 取线性项，其余数值列作协变量；对 Pearson 残差求 ACF。';
    el.textContent = txt;
  }

  /* ---------------- 运行 ---------------- */
  function run() {
    if (S.running) return;
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    S.running = true;
    const btns = view.querySelectorAll('.ts-run');
    btns.forEach((b) => {
      if (!b.dataset.label) b.dataset.label = b.textContent;
      b.disabled = true;
      b.textContent = '计算中…';
    });
    const t0 = performance.now();
    try {
      const res = TSACF.compute(S.rows, {
        method: S.params.method,
        maxLag: Number(S.params.maxLag) || 36,
      });
      S.res = res;
      const secs = ((performance.now() - t0) / 1000).toFixed(2);

      S.statusText = res.method + ' · n=' + res.n + ' / ' + res.totalN
        + ' · 滞后 0–' + res.maxLag + ' · 95% CI ±' + res.ci.toFixed(4)
        + ' · ACF(1) ' + res.acf[1].toFixed(2) + ' · PACF(1) ' + res.pacf[1].toFixed(2)
        + (res.warnings.length ? ' · ' + res.warnings.join(' · ') : '')
        + ' · ' + secs + 's';

      const hint = view.querySelector('#ts-param-hint');
      if (hint) {
        const sigA = res.lags.slice(1).filter((k) => Math.abs(res.acf[k]) > res.ci).length;
        const sigP = res.lags.slice(1).filter((k) => Math.abs(res.pacf[k]) > res.ci).length;
        hint.innerHTML = '参与计算 <b>' + res.n + '</b> 条；超置信带的阶数：ACF <b>' + sigA
          + '</b> 个、PACF <b>' + sigP + '</b> 个'
          + (res.terms.length ? '；纳入：' + TK.esc(res.terms.join(' + ')) : '');
      }
      const dirty = view.querySelector('#ts-dirty');
      if (dirty) dirty.textContent = '当前结果已生效。改字体 / 字号 / 颜色只重画。';

      paint();
      Tools.toast('完成：ACF 与 PACF 各 ' + (res.maxLag + 1) + ' 阶');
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
    const el = view.querySelector('#ts-name');
    if (el) el.value = label;
    const msg = view.querySelector('#ts-msg');
    if (msg) {
      let tab;
      try { tab = TSACF.loadTable(aoa); } catch (e) { msg.innerHTML = '<span style="color:#c0392b">' + TK.esc(e.message) + '</span>'; renderGrid(); return; }
      const cols = tab.cols.map((c) => c.name + (c.ok < tab.n ? '(' + c.ok + '/' + tab.n + ')' : '')).join('、');
      msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + tab.n + ' 行 × ' + tab.header.length + ' 列；'
        + '目标列 <b>' + TK.esc(tab.target.name) + '</b>'
        + (tab.timeCol ? '，time 列已就位' : '，<span style="color:#b4544a">没有 time 列</span>')
        + '；列：' + TK.esc(cols);
    }
    renderGrid();
  }

  function renderGrid() {
    const el = view.querySelector('#ts-grid');
    if (!el) return;
    if (!S.rows) { el.innerHTML = ''; return; }
    const rows = S.rows.slice(0, 8);
    const ncol = Math.min(6, rows[0] ? rows[0].length : 0);
    const h = ['<div class="tk-hint" style="margin:0 0 4px">前 ' + Math.max(0, rows.length - 1) + ' 行预览（共 '
      + (S.rows.length - 1) + ' 行 × ' + (rows[0] ? rows[0].length : 0) + ' 列）</div>',
      '<div style="border:1px solid #e6e9f0;border-radius:6px;overflow:auto;max-height:160px">',
      '<table style="width:100%;border-collapse:collapse;font:10.5px/1.6 Consolas,monospace">'];
    rows.forEach((r, i) => {
      const bg = i === 0 ? '#f6f7f9' : (i % 2 ? '#fff' : '#fafbfd');
      h.push('<tr style="background:' + bg + '">');
      for (let c = 0; c < ncol; c++) {
        const v = r[c] == null ? '' : String(r[c]);
        h.push('<td style="padding:2px 6px;border-bottom:1px solid #f0f2f7;white-space:nowrap;'
          + (c ? 'text-align:right' : '') + '">' + TK.esc(v.length > 12 ? v.slice(0, 11) + '…' : v) + '</td>');
      }
      h.push('</tr>');
    });
    h.push('</table></div>');
    el.innerHTML = h.join('');
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/tsacf/demo_data.json', { cache: 'no-store' })).json();
      setTable(d.rows, '示例 · 1987–2000 日死亡与大气污染');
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

  /* ---------------- 交互 ---------------- */
  view.querySelectorAll('.ts-run').forEach((b) => b.addEventListener('click', run));
  view.querySelector('#ts-next').addEventListener('click', () => {
    if (!S.rows) {
      const tab = [...view.querySelectorAll('.tk-tab')].find((x) => x.textContent.trim() === '上传数据');
      if (tab) tab.click();
      Tools.toast('先在「上传数据」里载入数据', true);
      return;
    }
    run();
  });

  view.querySelector('#ts-pick').addEventListener('click', () => view.querySelector('#ts-drop').click());
  view.querySelector('#ts-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#ts-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelector('#ts-parse').addEventListener('click', () => {
    const txt = view.querySelector('#ts-text').value.trim();
    if (!txt) { Tools.toast('先把数据粘进来', true); return; }
    try {
      setTable(Tools.parseCsv(txt), '粘贴数据');
      run();
    } catch (e) { Tools.toast(e.message, true); }
  });

  view.querySelector('#ts-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先做图，再导出', true); return; }
    Tools.download(TSACF.csvOf(S.res), 'ACF_PACF_' + Tools.stamp() + '.csv', 'text/csv');
  });

  view.querySelector('#ts-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    paint();
    Tools.toast('已复原默认参数');
  });

  view.querySelector('#ts-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.tsacf', JSON.stringify({ style: S.style, params: S.params }));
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
    if (/^params\.(method|maxLag)$/.test(path)) {
      updateMethodTip();
      if (S.res) run();
      return;
    }
    paint();
  });

  ui.onExport(() => 'ACF_PACF_' + Tools.stamp());

  (async function init() {
    updateMethodTip();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.tsacf') || 'null');
      if (saved && saved.style) {
        S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        syncDom();
        updateMethodTip();
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
