/* 相关性气泡图（页面版）：一张原始数据表 → 一组变量与固定列的相关气泡
 *
 * 版式对齐平台卡片：右侧四页签「参数选择 / 上传数据 / 图形设置 / 说明」。
 * 统计核心在 webapp/static/tools/corbubble/corbubble_core.js（复用 corrheat 的三种系数与 p 值）。
 */
Pages.tool_corbubble = function (view, it) {
  const S = {
    rows: null, data: null,
    params: { method: 'spearman', fixed: '', alpha: 0.05 },
    style: Object.assign({}, CB.DEFAULT_STYLE),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '多组变量分别与一列固定变量做相关：面积编码 |r|，颜色分正负，圆/方按 p 值分显著性',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.method', label: '相关性计算方法', type: 'select',
      tip: 'Pearson 量线性（要求近似正态、无强离群）；Spearman 对秩次求相关、量单调关系，'
        + '是平台卡片的默认方法；Kendall 基于一致对，小样本更稳但 p 用正态近似。',
      options: CB.METHODS.map((m) => ({ v: m.id, t: m.name })),
    }, S.params.method)
    + '<div class="tk-note" id="cb-method-note"></div>'
    + '<div class="tk-field"><label for="cb-fixed">选择一组固定列</label>'
    + '<select id="cb-fixed" class="tk-input" data-bind="params.fixed"></select></div>'
    + '<div class="tk-field"><label for="cb-alpha">显著性水平</label>'
    + '<input id="cb-alpha" class="tk-input" type="number" step="0.001" min="0" max="1"'
    + ' data-bind="params.alpha" data-num="1" value="0.05"></div>'
    + '<div class="tk-hint">固定列是自己，不参与作图；其余每列各出一个气泡。'
    + 'p 小于显著性水平画圆形（Significant），否则画方形（NoSignificant）。'
    + '换方法或换固定列都会重算。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="cb-name">文件名</label>'
    + '<input id="cb-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="cb-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="cb-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-field"><label for="cb-recent">最近上传</label>'
    + '<select id="cb-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="cb-drop">把原始数据表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">每行一个样本，每列一个变量，首行变量名</span></div>'
    + '<div id="cb-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="cb-msg">输入的是<b>原始观测</b>（每行一个样本），不是相关矩阵；'
    + 'r 与 p 由平台计算，缺失按成对完整处理。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="cb-run">上传</button>'
    + '<button class="btn sm" id="cb-csv">导出 r / p 表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({ key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' },
                  { v: 'Consolas', t: 'Consolas' }] }, S.style.font)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 5, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.numSize', label: '数值标注字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.numSize)
      + TK.field({ key: 'style.showValue', label: '显示 r 数值', type: 'switch' }, S.style.showValue)
      + TK.field({ key: 'style.labelColor', label: '标签颜色', type: 'color' }, S.style.labelColor)
      + TK.field({ key: 'style.numColor', label: '数值颜色', type: 'color' }, S.style.numColor))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '字体颜色', type: 'color' }, S.style.titleColor))
    + sec('图形设置',
      TK.field({ key: 'style.xTitle', label: 'X轴标题名', type: 'text', ph: '留空则不显示' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y轴标题名', type: 'text' }, S.style.yTitle)
      + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.angle', label: 'X轴标签角度', type: 'select',
        options: [{ v: 0, t: '0°' }, { v: 45, t: '45°' }, { v: 90, t: '90°' }] }, S.style.angle)
      + TK.field({ key: 'style.yMax', label: 'Y轴最大值', type: 'number', num: true }, S.style.yMax)
      + TK.field({ key: 'style.yMin', label: 'Y轴最小值', type: 'number', num: true }, S.style.yMin)
      + TK.field({ key: 'style.yStep', label: 'Y轴刻度间隔', type: 'number', num: true }, S.style.yStep))
    + sec('图形颜色',
      TK.field({ key: 'style.posColor', label: '正相关（+）', type: 'color' }, S.style.posColor)
      + TK.field({ key: 'style.negColor', label: '负相关（−）', type: 'color' }, S.style.negColor)
      + TK.field({ key: 'style.gridColor', label: '网格线颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.background', label: '背景颜色', type: 'color' }, S.style.background))
    + sec('图形大小',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.plotW', label: '绘图区宽度', type: 'range', min: 260, max: 720, step: 10 }, S.style.plotW)
      + TK.field({ key: 'style.plotH', label: '绘图区高度', type: 'range', min: 220, max: 560, step: 10 }, S.style.plotH)
      + TK.field({ key: 'style.bubbleScale', label: '气泡大小倍数', type: 'range', min: 0.4, max: 2.4, step: 0.1 }, S.style.bubbleScale))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="cb-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="cb-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：选一列作固定变量，把其余每一列与它的相关系数 r 各画成一个气泡。'
    + 'y 轴就是 r（−1 ~ +1）；气泡面积编码 |r|，越大表示相关越强；'
    + '红色为正相关、蓝色为负相关；圆形表示 p 小于显著性水平，方形表示不显著。</p>'
    + '<p><b>为什么不画整张相关矩阵</b>：当研究问题是「多个候选指标与一个临床终点'
    + '（如通路失功、eGFR 下降）的关系」时，矩阵里绝大多数格子都是无关信息。'
    + '这张图只保留那一列，变量多时仍能一眼比较强弱与方向，也不受变量顺序影响。</p>'
    + '<p><b>r 与 p 是两件事</b>：r 说明一起变的强度，p 说明这个 r 有多可信。'
    + 'n 小时 r 可以很高但 p 仍不显著；n 极大时 r=0.1 也能 p&lt;0.001。'
    + '本图用大小与形状分别编码这两件事，就是为了不让读者把「显著」误读成「强相关」。</p>'
    + '<p><b>三种方法怎么选</b>：Pearson 是线性相关、对离群值敏感；Spearman 对秩次求相关、量单调关系、抗离群，'
    + '是平台卡片的默认方法；Kendall 基于一致对，小样本更稳。'
    + '同一组数据三者可以差很多，这种差距本身就在提示「关系不是直线」或「有离群点」。</p>'
    + '<p><b>口径与已知近似</b>：Pearson / Spearman 的 p 用 t 分布双尾（df=n−2），与 R '
    + '<code>cor.test</code> 一致到小数点后 3 位（n&gt;10）；Kendall 的 p 用正态近似，'
    + 'R 在 n&lt;50 且无 ties 时用精确分布，强相关时本页 p 会偏小，正式报告请用 R 复核。'
    + '缺失值按「成对完整」处理，不同变量的有效 n 可能不同，悬停气泡可查看。</p>'
    + '<p><b>多重比较</b>：这张图一次做 k 个检验，默认 α=0.05 没有做校正。'
    + '如果 k 较大（比如几十个代谢物），请改用 BH-FDR 或 Bonferroni，'
    + '否则「显著」里会混进不少假阳性。</p>'
    + '<p><b>示例数据</b>：mtcars 的 32 辆车、6 个变量，固定列为第 3 列 disp，方法为 spearman，'
    + '结果与平台卡片逐值一致：mpg −0.9089、cyl 0.9277、hp 0.8510、drat −0.6836、wt 0.8977，'
    + '五个都显著。</p>'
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
    const el = view.querySelector('#cb-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。点「示例数据」或把表拖进来。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 6);
    let h = '<div style="max-height:236px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (_, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('')
      + '</tr><tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + (t[0] || []).slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 15).forEach((r, i) => {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 2) + '</th>'
        + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j > 0)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 ' + Math.min(14, t.length - 1) + ' 行 × 前 ' + nCol + ' 列。</div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function notes() {
    const el = view.querySelector('#cb-method-note');
    if (!el) return;
    const m = CB.METHODS.find((x) => x.id === S.params.method);
    el.innerHTML = m ? '<b>' + TK.esc(m.id) + '</b>：' + TK.esc(m.note) : '';
  }

  let fitted = false;
  function fitCanvas() {
    if (fitted) return;
    const host = view.querySelector('#tk-plot');
    if (!host) return;
    const w = Math.floor(host.clientWidth || host.getBoundingClientRect().width || 0);
    if (w < 420) return;
    fitted = true;
    const pw = Math.max(300, Math.min(620, w - 236));
    S.style.plotW = pw;
    S.style.plotH = Math.round(pw * 0.79);
    ['plotW', 'plotH'].forEach((k) => {
      const el = view.querySelector('#f_style_' + k);
      if (el) el.value = S.style[k];
    });
  }

  function paint() {
    if (!S.data) return;
    fitCanvas();
    /* 清空显著性输入框时数据绑定写入 null，按 0.05 处理，界面提示也跟着回退 */
    const alpha = S.params.alpha != null && S.params.alpha !== ''
      && isFinite(Number(S.params.alpha)) ? Number(S.params.alpha) : 0.05;
    S.data.alpha = alpha;
    ui.setPlot(CB.render(S.data, S.style));
    const sig = S.data.items.filter((x) => isFinite(x.p) && x.p < alpha).length;
    ui.setChips('<span class="chip ok">固定列 <b>' + TK.esc(S.data.fixed) + '</b></span>'
      + '<span class="chip">变量 <b>' + S.data.items.length + '</b></span>'
      + '<span class="chip">观测 <b>' + S.data.nObs + '</b></span>'
      + '<span class="chip">方法 <b>' + TK.esc(S.data.method) + '</b></span>'
      + '<span class="chip ok">显著 <b>' + sig + '/' + S.data.items.length + '</b></span>');
    ui.setStatus('p < ' + alpha + ' 记圆形（Significant），否则记方形（NoSignificant）；'
      + '缺失按成对完整处理，悬停气泡可看 r / p / n。');
  }

  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      if (!S.params.fixed) {
        const heads = (S.rows[0] || []).map((s) => String(s == null ? '' : s).trim()).filter(Boolean);
        S.params.fixed = heads[Math.min(2, heads.length - 1)] || '';
        const el = view.querySelector('#cb-fixed');
        if (el) el.value = S.params.fixed;
      }
      S.data = CB.compute(S.rows, S.params.method, S.params.fixed);
      paint();
    } catch (err) {
      console.error(err);
      S.data = null;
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
    const heads = (rows[0] || []).map((s) => String(s == null ? '' : s).trim()).filter(Boolean);
    const sel = view.querySelector('#cb-fixed');
    if (sel) {
      sel.innerHTML = heads.map((h) => '<option value="' + TK.esc(h) + '">' + TK.esc(h) + '</option>').join('');
      /* 平台卡片的「固定列 3」是 1-based，对应第 3 列 disp（0-based 索引 2） */
      S.params.fixed = heads.includes(S.params.fixed)
        ? S.params.fixed : heads[Math.min(2, heads.length - 1)];
      sel.value = S.params.fixed;
    }
    const msg = view.querySelector('#cb-msg');
    if (msg) msg.innerHTML = '<b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 个样本 × ' + heads.length + ' 个变量；固定列 = '
      + TK.esc(S.params.fixed) + '。';
    const nameEl = view.querySelector('#cb-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/corbubble/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（mtcars：32 辆车 × 6 个变量，固定列 disp）');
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
  view.querySelector('#cb-pick').addEventListener('click', () => view.querySelector('#cb-drop').click());
  view.querySelector('#cb-demo').addEventListener('click', loadDemo);
  view.querySelector('#cb-run').addEventListener('click', run);
  view.querySelector('#cb-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download(CB.toCsv(S.data), 'corr_bubble_' + S.params.method + '_' + Tools.stamp() + '.csv');
  });

  view.querySelector('#cb-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, CB.DEFAULT_STYLE);
    S.params = { method: 'spearman', fixed: S.params.fixed, alpha: 0.05 };
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    fitted = false;
    notes();
    run();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#cb-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.corbubble', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#cb-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#cb-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });

  ui.bind(S, (path) => {
    if (path === 'params.method' || path === 'params.fixed' || path === 'params.alpha') {
      notes();
      if (S.rows) run();
      return;
    }
    if (S.data) paint();
  });

  ui.onExport(() => 'corr_bubble_' + S.params.method + '_' + Tools.stamp());

  (async function init() {
    notes();
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.corbubble') || 'null');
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
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
