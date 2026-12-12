/* β 多样性聚类条形图页面
 *
 * 版式对齐平台卡片：右侧四页签「参数选择 / 上传数据 / 图形设置 / 说明」。
 * 一张丰度表；画布 = 样本树 + 每个样本一条 OTU 组成堆叠条 + 右侧 OTU 配色表。
 */
Pages.tool_betabar = function (view, it) {
  const S = {
    t1: null, res: null, src: '',
    params: { metric: 'bray', cluster: true, linkage: 'average' },
    style: {
      width: 980, height: 680, title: '', titleSize: 14, titleColor: '#1c2230',
      font: 'Arial', labelFont: 'Arial', labelSize: 8, headerSize: 11,
      barRatio: 0.82, legendSize: 6.5, legendCols: 0, labelAngle: 90,
      showLabels: true, showLegend: true, palette: 'wheel', shift: 0, colors: null,
    },
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '样本按 β 多样性聚类排序，每条堆叠条是一个样本的 OTU 组成',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.metric', label: '距离计算方法', type: 'select',
      tip: '决定「两个样本有多不一样」。Bray-Curtis 最常用；Jaccard 只看有无；'
        + 'Euclidean / Manhattan 用原始计数会被测序深度带偏。',
      options: BT.METRICS.map((m) => ({ v: m.id, t: m.id })),
    }, S.params.metric)
    + TK.field({
      key: 'params.cluster', label: '是否聚类', type: 'select',
      tip: '「是」按距离做层次聚类，样本按树的顺序排列并画出左侧 Similarity 树；'
        + '「否」保持表里的原始样本顺序，只画堆叠条。',
      options: [{ v: 'true', t: '是' }, { v: 'false', t: '否' }],
    }, String(S.params.cluster))
    + TK.field({
      key: 'params.linkage', label: '层次聚类方法', type: 'select',
      tip: '决定「两类之间怎么量距离」。average 最稳、是默认；single 容易链式拉长；'
        + 'ward 系列配非欧氏距离时只是几何合并规则。选「不聚类」时这一项不起作用。',
      options: BT.LINKAGES.map((m) => ({ v: m.id, t: m.id })),
    }, S.params.linkage)
    + '<div class="tk-note" id="bb-metric-note"></div>'
    + '<div class="tk-row" style="justify-content:flex-end;margin-top:10px">'
    + '<button class="btn sm primary" id="bb-next">下一步</button></div>'
    + '<div class="tk-hint">聚类只决定样本的排列顺序，不改变每根条里的组成比例。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="bb-name">文件名</label>'
    + '<div class="tk-row" style="gap:6px;flex-wrap:nowrap">'
    + '<input id="bb-name" class="tk-input" readonly placeholder="请输入内容" style="flex:1;min-width:0">'
    + '<button class="btn sm primary" id="bb-pick" style="white-space:nowrap">选择文件</button>'
    + '<button class="btn sm" id="bb-demo" style="white-space:nowrap">示例数据</button>'
    + '</div></div>'
    + '<div class="tk-drop" id="bb-drop">把丰度表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首行样本名、首列 OTU 名</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:10px 0 6px">'
    + '<span class="tk-hint" id="bb-dims" style="margin:0"></span></div>'
    + '<div id="bb-grid"></div>'
    + '<div class="tk-hint" id="bb-msg">只要一张 OTU × 样本丰度表。行列名不能重复；'
    + '零丰度会被跳过，不影响其它 OTU 的比例。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="bb-run">上传</button>'
    + '<button class="btn sm" id="bb-csv">导出组成表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 2) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        tip: '每个 OTU 一个颜色。黄金角彩虹在 60 个 OTU 时相邻色差最大；'
          + 'Tableau 只有 10 色，超过 10 个 OTU 会循环重复，相邻段可能同色。',
        options: BB.PALETTES.map((p) => ({ v: p.id, t: p.label })),
      }, S.style.palette)
      + '<div class="tk-row"><button class="btn sm" id="bb-rand">随机变色</button>'
      + '<button class="btn sm" id="bb-reset">复位</button></div>'
      + '<div class="tk-hint">OTU 太多时颜色必然相近；要突出某几类，建议先在「OTU 筛选」里合并低丰度 OTU。</div>')
    + sec('图表设置',
      TK.field({
        key: 'style.barRatio', label: '柱子宽度', type: 'range', min: 0.4, max: 1, step: 0.02,
        tip: '一根条占一行的高度比例。样本多（>50）时调大更饱满，调小能留出分隔。',
      }, S.style.barRatio)
      + TK.field({ key: 'style.showLabels', label: '显示样本名', type: 'switch' }, S.style.showLabels)
      + TK.field({ key: 'style.showLegend', label: '显示 OTU 配色表', type: 'switch' }, S.style.showLegend))
    + sec('标题设置',
      TK.field({
        key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题',
        tip: '画在整张图最上方。三段表头（Similarity / Taxonomic composition / Bacterial taxa）'
          + '是固定标注，不受这一项影响。',
      }, S.style.title)
      + TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        tip: '标题与表头的字体。',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 9, max: 24, step: 1 }, S.style.titleSize)
      + '<div class="tk-sec" style="margin:10px 0 6px"><b>标签样式</b></div>'
      + TK.field({
        key: 'style.labelFont', label: '字体选择', type: 'select',
        tip: '样本名的字体。样本名是竖排的，Consolas 更窄、能塞下更多字。',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.labelFont)
      + TK.field({
        key: 'style.labelSize', label: '标签字号选择', type: 'range', min: 5, max: 12, step: 0.5,
        tip: '样本名字号。行距不够时会自动按行高封顶，调大也不会互相压住。',
      }, S.style.labelSize))
    + sec('标签设置',
      TK.field({
        key: 'style.headerSize', label: '表头字号', type: 'range', min: 8, max: 16, step: 1,
        tip: 'Similarity / Taxonomic composition / Bacterial taxa 三段表头的字号。',
      }, S.style.headerSize)
      + TK.field({
        key: 'style.labelAngle', label: '样本名方向', type: 'select',
        tip: '竖排是平台原始样式，省横向空间但样本多时容易挨在一起；'
          + '横排要占 40–80px 宽，56 个样本时明显更好读。',
        options: [{ v: 90, t: '竖排（默认）' }, { v: 0, t: '横排（更好读）' }],
      }, S.style.labelAngle))
    + sec('图例设置',
      TK.field({
        key: 'style.legendSize', label: '图例字号', type: 'range', min: 4, max: 10, step: 0.5,
        tip: '右侧 OTU 编号的字号。OTU 多时只能很小，需要看清就导出 SVG 放大。',
      }, S.style.legendSize)
      + TK.field({
        key: 'style.legendCols', label: '图例列数', type: 'number', num: true, min: 0, max: 6, step: 1,
        tip: '0 = 自动（OTU > 45 时两列）。列数越多，右侧占位越宽，堆叠条就越短。',
      }, S.style.legendCols))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 520 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 380 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="bb-preset">参数复原</button>'
    + '<button class="btn sm primary" id="bb-save">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：一行一个样本。左边的树把相似的样本排在一起；'
    + '中间的每一根条是该样本的 OTU 组成（相对丰度，一根条加起来 = 100%）；'
    + '右边的配色表列出每个 OTU 对应的颜色，条里的颜色要对照它读。</p>'
    + '<p><b>聚类只改顺序</b>：距离与连接方式决定样本怎么排、树长什么样，'
    + '不会改变任何一根条里的比例。选「不聚类」时保持表里的原始顺序，树也不画。</p>'
    + '<p><b>颜色是按 OTU 分的，不是按分组</b>：60 个 OTU 就有 60 种颜色，'
    + '彼此必然相近——这是这类图的固有限制，不是配色没调好。'
    + '想让图能读，常见做法是先合并低丰度 OTU（归到 Other）或按门/属汇总，'
    + '只保留 10–15 个主要类群。Tableau 方案只有 10 色，超过 10 个 OTU 会循环重复，'
    + '相邻段可能同色，此时请改用黄金角彩虹。</p>'
    + '<p><b>三张表在这张图里只用一张</b>：平台这张卡只要丰度表。'
    + '样本分组、OTU 分组色条请用「β多样性聚类热图」那张卡。</p>'
    + '<p><b>别过度解读</b>：没有 bootstrap 支持度，换距离或连接方式顺序就会变；'
    + '堆叠条高低受测序深度归一影响，是相对值。要证明组间群落结构差异，'
    + '请用 PCoA + PERMANOVA / ANOSIM。</p>'
    + '<p><b>方法学出处</b>：Bray &amp; Curtis 1957；Legendre &amp; Legendre《Numerical Ecology》'
    + '第 3 版；Lance &amp; Williams 1967（递推公式）。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = '';
    i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, num) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (num ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function renderGrid() {
    const el = view.querySelector('#bb-grid');
    const dims = view.querySelector('#bb-dims');
    if (dims) dims.textContent = S.t1 ? S.t1.otus.length + ' OTU × ' + S.t1.samples.length + ' 样本' : '未载入';
    if (!el) return;
    if (!S.t1) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据，点「示例数据」或拖入文件。</div>';
      return;
    }
    const t = S.t1;
    const nCol = Math.min(t.samples.length, 7);
    let h = '<div style="max-height:250px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + t.samples.slice(0, nCol).map((x, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr>'
      + '<tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + t.samples.slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.otus.slice(0, 14).forEach((o, i) => {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 2) + '</th>'
        + t.mat[i].slice(0, nCol).map((v) => cell(v, false, true)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '上面只预览前 14 行 × 7 列。</div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function metricNote() {
    const el = view.querySelector('#bb-metric-note');
    if (!el) return;
    const m = BT.METRICS.find((x) => x.id === S.params.metric);
    el.innerHTML = (m ? '<b>' + TK.esc(m.id) + '</b>：' + TK.esc(m.note) : '')
      + (S.params.cluster ? '' : '；已选「不聚类」，距离与连接方式都不生效。');
  }

  function run() {
    if (!S.t1) { Tools.toast('先载入丰度表，或点「示例数据」', true); return; }
    try {
      S.res = BB.compute(S.t1, {
        metric: S.params.metric,
        linkage: S.params.linkage,
        cluster: S.params.cluster === true || String(S.params.cluster) === 'true',
      });
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.res) return;
    const r = S.res;
    ui.setPlot(BB.fig(r, Object.assign({}, S.style, {
      showDendro: r.clustered,
      colors: S.style.colors && S.style.colors.length === r.nO ? S.style.colors : null,
    })));
    ui.setChips('<span class="chip ok">样本 <b>' + r.nS + '</b></span>'
      + '<span class="chip">OTU <b>' + r.nO + '</b></span>'
      + '<span class="chip">' + (r.clustered ? '已聚类' : '未聚类') + '</span>'
      + (r.distStat ? '<span class="chip">距离 <b>' + r.distStat.min.toFixed(3) + '–'
        + r.distStat.max.toFixed(3) + '</b></span>' : ''));
    ui.setStatus(r.clustered
      ? '样本按 ' + r.metric + ' + ' + r.linkage + ' 的树排序；每根条是该样本的 OTU 相对组成'
        + (r.clamped ? '；有 ' + r.clamped + ' 处倒挂已把高度拉平' : '')
      : '未聚类：按表内原始样本顺序；每根条是该样本的 OTU 相对组成');
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    S.t1 = BT.parseAbundance(rows);
    S.style.colors = null;
    S.src = label;
    const nameEl = view.querySelector('#bb-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#bb-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + S.t1.otus.length + ' OTU × ' + S.t1.samples.length + ' 样本。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/betatree/demo_data.json')).json();
      const rows = [['OTU_id'].concat(d.samples)].concat(d.otus.map((o, i) => [o].concat(d.mat[i])));
      setTable(rows, '示例数据（60 OTU × 56 样本）');
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      setTable(rows, file.name);
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#bb-pick').addEventListener('click', () => view.querySelector('#bb-drop').click());
  view.querySelector('#bb-demo').addEventListener('click', loadDemo);
  view.querySelector('#bb-run').addEventListener('click', run);
  view.querySelector('#bb-next').addEventListener('click', () => {
    const tabs = view.querySelectorAll('.tk-tab');
    if (tabs[1]) tabs[1].click();
  });
  view.querySelector('#bb-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(BB.csvOf(S.res), 'beta_bar_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#bb-rand').addEventListener('click', () => {
    S.style.shift = Math.floor(Math.random() * 360);
    S.style.colors = null;
    paint();
    Tools.toast('配色已换一版（同一批 OTU 的相对色序不变）');
  });
  view.querySelector('#bb-reset').addEventListener('click', () => {
    S.style.shift = 0;
    S.style.colors = null;
    S.style.palette = 'wheel';
    const el = view.querySelector('#f_style_palette');
    if (el) el.value = 'wheel';
    paint();
  });
  const PRESET = {
    width: 980, height: 680, title: '', titleSize: 14, titleColor: '#1c2230',
    font: 'Arial', labelFont: 'Arial', labelSize: 8, headerSize: 11,
    barRatio: 0.82, legendSize: 6.5, legendCols: 0, labelAngle: 90,
    showLabels: true, showLegend: true, palette: 'wheel', shift: 0, colors: null,
  };
  view.querySelector('#bb-preset').addEventListener('click', () => {
    S.style = Object.assign({}, PRESET);
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
    });
    if (S.res) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#bb-save').addEventListener('click', () => {
    try {
      const keep = Object.assign({}, S.style);
      keep.colors = null;                 // 配色由 OTU 数决定，不跨数据集复用
      localStorage.setItem('kunai.betabar.style', JSON.stringify(keep));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  Tools.dropzone(view.querySelector('#bb-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'params.metric') { metricNote(); if (S.res) run(); return; }
    if (path === 'params.cluster') { metricNote(); if (S.res) run(); return; }
    if (path === 'params.linkage') { if (S.res) run(); return; }
    if (path === 'style.palette') { S.style.colors = null; paint(); return; }
    paint();
  });

  ui.onExport(() => 'beta_bar_' + S.params.metric + '_' + Tools.stamp());

  (async function init() {
    metricNote();
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.betabar.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved, { colors: null });
        view.querySelectorAll('[data-bind]').forEach((el) => {
          const v = TK.getPath(S, el.dataset.bind);
          if (el.type === 'checkbox') el.checked = !!v;
          else if (v != null) el.value = v;
        });
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
