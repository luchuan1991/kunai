/* DeLong test 热图（数据作图卡片）
 *
 * 输入一张表（分组 + 若干指标），算出两两指标的 DeLong 配对检验 p 值，画成下三角热图。
 * 一次计算、多次重画：换配色、改字号都不重算。
 */
Pages.tool_delong = function (view, it) {
  const PRESET = {
    width: 720, height: 540,
    title: '', subtitle: '',
    font: 'Arial', labelSize: 11, valueSize: 10, aucSize: 11, titleSize: 15,
    titleColor: '#1c2230', titleBold: true,
    decimals: 4,
    showAuc: true, showColorbar: true, showNote: true,
    colorLow: '#4A86C8', colorMid: '#E8D3A0', colorHigh: '#C0392B',
    blank: '#ffffff', colorbarLabel: 'p', bg: '#ffffff',
  };

  const S = {
    rows: null, data: null, res: null, name: '',
    style: JSON.parse(JSON.stringify(PRESET)),
    running: false, statusText: '',
  };

  const ui = TK.shell(view, {
    title: it.name || 'DeLong test 热图',
    sub: '两两指标的 AUC 差异是否显著：下三角是配对 DeLong 检验的 p 值',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="dl-name">文件名</label>'
    + '<input id="dl-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 10px">'
    + '<button class="btn sm primary" id="dl-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="dl-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-drop" id="dl-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列分组（两组），其余列各指标得分</span></div>'
    + '<textarea class="tk-input tk-area" id="dl-text" spellcheck="false" style="height:86px;margin-top:8px" '
    + 'placeholder="或直接粘贴：Tab / 逗号分隔，第一行是列名"></textarea>'
    + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="dl-parse">解析粘贴内容</button></div>'
    + '<div id="dl-grid" style="margin-top:8px"></div>'
    + '<div class="tk-hint" id="dl-msg">首列是分组，其余每列一个指标。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary dl-run">开始绘图</button>'
    + '<button class="btn sm" id="dl-csv">导出 AUC 与 p 值</button></div>'
    + '<div class="tk-hint" id="dl-dirty" style="margin-top:6px"></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN = [3];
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
      + TK.field({ key: 'style.labelSize', label: '变量名字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.valueSize', label: '格内数值字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.valueSize)
      + TK.field({ key: 'style.aucSize', label: 'AUC 清单字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.aucSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画' }, S.style.title)
      + TK.field({ key: 'style.subtitle', label: '副标题', type: 'text', ph: '留空不画' }, S.style.subtitle)
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 22, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '</div>'
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold))
    + sec('图形设置',
      TK.field({
        key: 'style.decimals', label: 'p 值小数位', type: 'select',
        options: [{ v: 2, t: '2 位' }, { v: 3, t: '3 位' }, { v: 4, t: '4 位' }],
        tip: 'p 值 < 0.001 时建议改报 <0.001；这里保留原始小数，方便与统计软件逐格对照。',
      }, S.style.decimals)
      + TK.field({ key: 'style.showAuc', label: '显示 AUC 清单', type: 'switch' }, S.style.showAuc)
      + TK.field({ key: 'style.showColorbar', label: '显示色标', type: 'switch' }, S.style.showColorbar)
      + TK.field({ key: 'style.showNote', label: '显示脚注', type: 'switch' }, S.style.showNote)
      + '<div class="tk-hint">格内数字是该行指标与该列指标比较的 p 值；对角线是自身，固定为 1。</div>')
    + sec('图形颜色',
      '<div class="tk-hint" style="margin:0 0 6px">图形配色方案：p 大 → 高色，p 小 → 低色</div>'
      + '<div id="dl-ramp" style="height:14px;border:1px solid #e2e6ee;border-radius:7px;'
      + 'background:linear-gradient(90deg,' + S.style.colorLow + ',' + S.style.colorMid + ','
      + S.style.colorHigh + ');margin-bottom:8px"></div>'
      + TK.field({ key: 'style.colorHigh', label: '高（p=1）', type: 'color' }, S.style.colorHigh)
      + TK.field({ key: 'style.colorMid', label: '中（p=0.5）', type: 'color' }, S.style.colorMid)
      + TK.field({ key: 'style.colorLow', label: '低（p=0）', type: 'color' }, S.style.colorLow)
      + TK.field({ key: 'style.blank', label: '空白格颜色', type: 'color' }, S.style.blank)
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg)
      + '<div class="tk-row"><button class="btn sm" id="dl-random">随机变色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 340 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="dl-preset">参数复原</button>'
    + '<button class="btn sm primary" id="dl-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图在回答什么</b>：几个指标的 AUC 有高有低，但"AUC 更高"不等于"真的更好"——'
      + '同一批病人上估出来的 AUC 带着抽样误差，两个指标的误差还彼此相关。'
      + 'DeLong 检验就是在这个前提下比较两条 ROC 曲线的 AUC 差异。</p>'
    + '<p><b>p 值怎么读</b>：p 小说明两个指标的 AUC 差异不太可能是抽样波动造成的。'
      + '注意本图沿用了原卡片的配色——<b>p 小是蓝、p 大是红</b>，也就是越蓝越显著，'
      + '和常见的"越红越显著"相反，看图时别读反了（配色可以在「图形颜色」里换）。</p>'
    + '<p><b>为什么要配对</b>：两个指标在同一批样本上评估，比较时协方差项不能省。'
      + '把它当成两组独立数据去比（比如两样本 z 检验）会高估方差、p 值偏大，'
      + '该显著的变成不显著。</p>'
    + '<p><b>算法</b>：按 Sun &amp; Xu (2014) 的快速 DeLong——把每个样本的"AUC 贡献"'
      + '拆成放置值 V10（正类）与 V01（负类），AUC = mean(V10)，'
      + '协方差 S<sub>kl</sub> = cov(V10<sub>k</sub>,V10<sub>l</sub>)/n<sub>1</sub> + '
      + 'cov(V01<sub>k</sub>,V01<sub>l</sub>)/n<sub>0</sub>，'
      + 'z = ΔAUC / √(S<sub>kk</sub>+S<sub>ll</sub>−2S<sub>kl</sub>)，双侧 p = 2(1−Φ(|z|))。</p>'
    + '<p><b>正类取哪一组</b>：取分组列里<b>第二个出现的水平</b>为正类（本例是 B）。'
      + '取反会让所有 AUC 变成 1−AUC，p 值不变——所以 p 值可以放心用，AUC 绝对值要看正类是谁。</p>'
    + '<p><b>三个限制</b>：① 只做了两两比较，没做多重比较校正，9 个指标就有 36 对，'
      + '按 α=0.05 算会有一两个假阳性，正文里应说明或自行 BH 校正；'
      + '② DeLong 检验基于 AUC 的渐近正态性，每组少于 10 例时 p 值不稳，建议看 bootstrap 区间；'
      + '③ AUC 相同不代表临床价值相同，还要结合 DCA 与校准。</p>'
    + '<p><b>出处</b>：DeLong ER, DeLong DM, Clarke-Pearson DL. Comparing the areas under two or more '
      + 'correlated receiver operating characteristic curves: a nonparametric approach. '
      + '<i>Biometrics</i> 1988, 44(3):837–845. PMID:3203132；'
      + 'Sun X, Xu W. Fast implementation of DeLong\'s algorithm for comparing the areas under '
      + 'correlated receiver operating characteristic curves. <i>IEEE Signal Process Lett</i> 2014, '
      + '21(11):1389–1393. DOI:10.1109/LSP.2013.2338065。</p>'
    + '</div>');

  /* ---------------- 预览表 ---------------- */
  function letter(i) { return String.fromCharCode(65 + (i % 26)); }
  function cell(v, head, num) {
    const t = v == null ? '' : String(v);
    return '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;max-width:110px;'
      + 'overflow:hidden;text-overflow:ellipsis;' + (head ? 'font-weight:600;' : '')
      + (num ? 'text-align:right;font-variant-numeric:tabular-nums;' : '') + '" title="'
      + TK.esc(t) + '">' + TK.esc(t) + '</td>';
  }
  function renderGrid() {
    const host = view.querySelector('#dl-grid');
    if (!host) return;
    const rows = S.rows;
    if (!rows || !rows.length) { host.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。</div>'; return; }
    const head = rows[0];
    const nCol = Math.min(head.length, 6);
    const nRow = Math.min(rows.length - 1, 8);
    let h = '<div style="max-height:180px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (_, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr>'
      + '<tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + head.slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>' + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j > 0)).join('') + '</tr>';
    }
    host.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 '
      + nRow + ' 行 · ' + (rows.length - 1) + ' 行 × ' + head.length + ' 列</div>';
  }

  /* ---------------- 绘图 ---------------- */
  function paint() {
    if (!S.res) return;
    ui.setPlot(DELONGF.fig(S.res, S.data, S.style));
    const r = S.res;
    let best = 0;
    for (let i = 1; i < r.auc.length; i++) if (r.auc[i] > r.auc[best]) best = i;
    /* 最"显著"的一对：p 最小且不是对角 */
    let minP = 2, pair = '';
    for (let a = 0; a < r.names.length; a++) {
      for (let b = 0; b < a; b++) {
        if (r.p[a][b] < minP) { minP = r.p[a][b]; pair = r.names[b] + ' vs ' + r.names[a]; }
      }
    }
    ui.setChips('<span class="chip">样本 <b>' + r.n + '</b></span>'
      + '<span class="chip">指标 <b>' + r.names.length + '</b></span>'
      + '<span class="chip ok">最高 AUC <b>' + TK.esc(r.names[best]) + ' ' + r.auc[best].toFixed(4) + '</b></span>'
      + '<span class="chip">最小 p <b>' + minP.toFixed(4) + '</b></span>');
    const el = document.getElementById('tk-status');
    if (el) el.textContent = S.statusText + (pair ? '；差异最明显的一对：' + pair + '（p=' + minP.toFixed(4) + '）' : '');
  }

  function updateRamp() {
    const el = view.querySelector('#dl-ramp');
    if (el) {
      el.style.background = 'linear-gradient(90deg,' + S.style.colorLow + ',' + S.style.colorMid
        + ',' + S.style.colorHigh + ')';
    }
  }

  async function run() {
    if (S.running) return;
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    S.running = true;
    const btns = view.querySelectorAll('.dl-run');
    btns.forEach((b) => { if (!b.dataset.label) b.dataset.label = b.textContent; b.disabled = true; b.textContent = '计算中…'; });
    const t0 = performance.now();
    try {
      const data = DELONG.parse(S.rows);
      S.data = data;
      const res = DELONG.run(data);
      S.res = res;
      const secs = ((performance.now() - t0) / 1000).toFixed(2);
      const aucs = res.names.map((n, i) => n + '=' + res.auc[i].toFixed(3)).join('，');
      S.statusText = data.n + ' 例（' + data.posLabel + ' ' + data.nPos + ' / ' + data.negLabel + ' '
        + data.nNeg + '）；' + res.names.length + ' 个指标，' + (res.names.length * (res.names.length - 1) / 2)
        + ' 对比较；' + aucs + '；用时 ' + secs + 's'
        + (data.imputed.length ? '；' + data.imputed.join('、') : '');
      const dirty = view.querySelector('#dl-dirty');
      if (dirty) dirty.textContent = '当前结果已生效。改配色/字号不会重算。';
      paint();
      Tools.toast('完成：' + res.names.length + ' × ' + res.names.length + ' 矩阵');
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

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 12) throw new Error('至少要有表头和 11 行样本');
    S.rows = rows;
    S.name = label;
    const el = view.querySelector('#dl-name');
    if (el) el.value = label;
    const head = rows[0].map((v) => String(v == null ? '' : v).trim());
    const msg = view.querySelector('#dl-msg');
    if (msg) {
      msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × ' + head.length
        + ' 列；分组列 <b>' + TK.esc(head[0] || '—') + '</b>，指标 ' + Math.max(0, head.length - 1) + ' 个。';
    }
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/delong/demo_data.json', { cache: 'no-store' })).json();
      setTable(d.rows, '示例 · 100 例 / 4 个基因');
      await run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      setTable(rows, file.name);
      await run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelectorAll('.dl-run').forEach((b) => b.addEventListener('click', run));
  view.querySelector('#dl-pick').addEventListener('click', () => view.querySelector('#dl-drop').click());
  view.querySelector('#dl-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#dl-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelector('#dl-parse').addEventListener('click', async () => {
    const txt = view.querySelector('#dl-text').value.trim();
    if (!txt) { Tools.toast('先把表粘进来', true); return; }
    try {
      setTable(Tools.parseCsv(txt), '粘贴数据');
      await run();
    } catch (e) { Tools.toast(e.message, true); }
  });

  view.querySelector('#dl-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先绘图，再导出', true); return; }
    Tools.download(DELONG.csvOf(S.res, S.data), 'DeLong_' + Tools.stamp() + '.csv', 'text/csv');
  });

  view.querySelector('#dl-random').addEventListener('click', () => {
    /* 随机换一套配色：只动 hue，保证"低→中→高"的明度顺序不乱 */
    const h = Math.floor(Math.random() * 360);
    const hsl = (hh, s, l) => {
      const a = s * Math.min(l, 1 - l) / 100;
      const f = (n) => {
        const k = (n + hh / 30) % 12;
        const c = l / 100 - a * Math.max(-1, Math.min(k - 3, 9 - k, 1));
        return Math.round(255 * c).toString(16).padStart(2, '0');
      };
      return '#' + f(0) + f(8) + f(4);
    };
    S.style.colorLow = hsl((h + 20) % 360, 55, 52);
    S.style.colorMid = hsl((h + 40) % 360, 45, 82);
    S.style.colorHigh = hsl((h + 340) % 360, 60, 45);
    syncDom();
    updateRamp();
    paint();
  });

  view.querySelector('#dl-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    updateRamp();
    paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#dl-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.delong', JSON.stringify({ style: S.style }));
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
    if (/^style\.color/.test(path)) updateRamp();
    paint();
  });

  ui.onExport(() => 'DeLong_heatmap_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.delong') || 'null');
      if (saved && saved.style) {
        S.style = Object.assign(S.style, saved.style);
        syncDom();
        updateRamp();
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
