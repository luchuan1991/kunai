/* β 多样性聚类热图页面
 *
 * 版式对齐平台卡片：右侧四页签「参数选择 / 上传数据 / 图形设置 / 说明」。
 * 三张表：数据一丰度（必填）、数据二样本分组（可选）、数据三 OTU 分组（可选）。
 */
Pages.tool_betaheat = function (view, it) {
  const S = {
    t1: null, t2: null, t3: null, res: null, tab: '1',
    params: { metric: 'bray', linkage: 'average' },
    style: {
      width: 940, height: 780, title: '', titleSize: 15, titleColor: '#1c2230',
      font: 'Arial', xFont: 'Arial', yFont: 'Arial', xSize: 9, ySize: 9,
      showRowLabels: true, showColLabels: true, showLegend: true, legendSize: 9,
      low: '#2c7bb6', mid: '#ffffbf', high: '#d7191c',
    },
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: 'OTU × 样本丰度热图，样本按 β 多样性距离聚类',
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
      key: 'params.linkage', label: '层次聚类方法', type: 'select',
      tip: '决定「两类之间怎么量距离」。average 最稳、是默认；single 容易链式拉长；'
        + 'ward 系列配非欧氏距离时只是几何合并规则。',
      options: BT.LINKAGES.map((m) => ({ v: m.id, t: m.id })),
    }, S.params.linkage)
    + '<div class="tk-note" id="bh-metric-note"></div>'
    + '<div class="tk-hint">距离用于<b>列（样本）</b>聚类，也就是这张图里的 β 多样性；'
    + '行（OTU）用同一套指标在「跨样本丰度向量」上聚类。改完点「上传数据」页底部的「上传」。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="bh-name">文件名</label>'
    + '<div class="tk-row" style="gap:6px;flex-wrap:nowrap">'
    + '<input id="bh-name" class="tk-input" readonly placeholder="请输入内容" style="flex:1;min-width:0">'
    + '<button class="btn sm primary" id="bh-pick" style="white-space:nowrap">选择文件</button>'
    + '<button class="btn sm" id="bh-demo" style="white-space:nowrap">示例数据</button>'
    + '</div></div>'
    + '<div class="tk-drop" id="bh-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">两列的自动按 id 认成样本分组或 OTU 分组</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:10px 0 6px">'
    + '<button class="btn sm on" data-t="1">数据一</button>'
    + '<button class="btn sm" data-t="2">数据二</button>'
    + '<button class="btn sm" data-t="3">数据三</button>'
    + '<button class="btn sm ghost" id="bh-clear">清空</button>'
    + '<span class="tk-hint" id="bh-dims" style="margin:0;align-self:center"></span></div>'
    + '<div id="bh-grid"></div>'
    + '<div class="tk-hint" id="bh-msg">数据一：OTU × 样丰度表（必填）。数据二：id / group，样本分组。'
    + '数据三：id / group，OTU 分组（如门/属）。后两张可以不传。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="bh-run">上传</button>'
    + '<button class="btn sm" id="bh-csv">导出相对丰度表</button></div>');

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
        key: 'style.low', label: '低', type: 'color',
        tip: '相对丰度最低（0）的颜色。默认深蓝，和「无检出」的观感一致。',
      }, S.style.low)
      + TK.field({
        key: 'style.mid', label: '中', type: 'color',
        tip: '色标中段（最大值的 50%）。默认浅黄，让中间过渡不发灰。',
      }, S.style.mid)
      + TK.field({
        key: 'style.high', label: '高', type: 'color',
        tip: '最高丰度（该样本内的最大值）的颜色。默认红，一眼能看出谁占优。',
      }, S.style.high)
      + '<div class="tk-row"><button class="btn sm" id="bh-rand">随机变色</button>'
      + '<button class="btn sm" id="bh-reset">复位</button></div>')
    + sec('标题设置',
      TK.field({
        key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题',
        tip: '画在画布顶部居中。平台默认不画，拼图时写「Figure 2B」更省事。',
      }, S.style.title)
      + TK.field({ key: 'style.titleColor', label: '字体颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize))
    + sec('坐标轴设置',
      '<div class="tk-sec" style="margin:2px 0 6px"><b>X轴样式</b></div>'
      + TK.field({
        key: 'style.xFont', label: '字体选择', type: 'select',
        tip: '底部样本名的字体。样本名长（A_10_treated）时用 Arial 更紧凑。',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.xFont)
      + TK.field({
        key: 'style.xSize', label: '字号选择', type: 'range', min: 5, max: 14, step: 0.5,
        tip: '底部样本名的字号。样本多（>40）时降到 7 以下，否则相邻名字会叠在一起。',
      }, S.style.xSize)
      + '<div class="tk-sec" style="margin:10px 0 6px"><b>Y轴样式</b></div>'
      + TK.field({
        key: 'style.yFont', label: '字体选择', type: 'select',
        tip: '右侧 OTU 名的字体。OTU 编号用 Consolas 更整齐。',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.yFont)
      + TK.field({
        key: 'style.ySize', label: '字号选择', type: 'range', min: 4, max: 12, step: 0.5,
        tip: '右侧 OTU 名的字号。OTU 多（>50）时降到 6 左右；也可以直接关掉标签。',
      }, S.style.ySize)
      + TK.field({ key: 'style.showRowLabels', label: '显示 OTU 名', type: 'switch' }, S.style.showRowLabels)
      + TK.field({ key: 'style.showColLabels', label: '显示样本名', type: 'switch' }, S.style.showColLabels))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({
        key: 'style.legendSize', label: '字号选择', type: 'range', min: 7, max: 14, step: 1,
        tip: '色标刻度与分组图例的字号。',
      }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 460 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="bh-psave">参数复原</button>'
    + '<button class="btn sm primary" id="bh-psave2">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：格子是「某个 OTU 在某个样本里的相对丰度」——'
    + '每个样本先除以自己的总读数，所以格子加起来每列都是 1。颜色只看相对丰度，'
    + '不看绝对读数；深度差异要看覆盖度（用「α 多样性指数计算」卡）。</p>'
    + '<p><b>哪一层是 β 多样性</b>：<b>列（样本）</b>的聚类用你选的距离矩阵'
    + '（Bray-Curtis 等）做，相似的样本排在一起，这就是 β 多样性的可视化。'
    + '<b>行（OTU）</b>则是把每个 OTU 看成「跨样本的丰度向量」，用同一个指标算 OTU 之间的距离再聚类，'
    + '所以同组样品里同起同落的 OTU 会挨在一起。</p>'
    + '<p><b>三张表的作用</b>：数据一丰度表必填；数据二给样本分组，画在热图上方的色条；'
    + '数据三给 OTU 分组（门、属、功能等），画在左侧色条。两张分组表都可以不传，'
    + '不传就不画对应色条，图本身不受影响。</p>'
    + '<p><b>颜色标尺</b>：0 → 该矩阵里的最大相对丰度（本例约 0.5）。'
    + '不同数据集的最大值不同，所以<b>跨图比颜色没有意义</b>，要报告就写清色标范围。'
    + '想突出低丰度 OTU，可以先用「OTU 筛选」把高丰度的少数几个去掉再画。</p>'
    + '<p><b>聚类是展示手段，不是统计结论</b>：没有 bootstrap 支持度，换距离或连接方式'
    + '分支就会变。要证明「分组间群落结构不同」，请看 PCoA + PERMANOVA / ANOSIM 那张卡。'
    + 'median / centroid / ward.D 会出现倒挂（父节点比子节点近），本页把高度拉平，'
    + '状态栏会报有几处。</p>'
    + '<p><b>输入要求</b>：丰度表首行样本名、首列 OTU 名，行列名都不能重复；'
    + '分组表两列 id / group，id 必须与丰度表里的名字完全一致（区分大小写）。'
    + '分组表没覆盖到的样本/OTU 不画色条，不会报错。</p>'
    + '<p><b>方法学出处</b>：Bray &amp; Curtis 1957；Legendre &amp; Legendre《Numerical Ecology》'
    + '第 3 版（距离与聚类）；Lance &amp; Williams 1967（递推公式）；'
    + '热图配色按 RdYlBu 类发散序列改（蓝→绿→黄→橙→红）。</p>'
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
    const el = view.querySelector('#bh-grid');
    view.querySelectorAll('[data-t]').forEach((b) => b.classList.toggle('on', b.dataset.t === S.tab));
    const dims = view.querySelector('#bh-dims');
    if (dims) {
      dims.textContent = S.tab === '1'
        ? (S.t1 ? S.t1.otus.length + ' × ' + S.t1.samples.length : '未载入')
        : (S.tab === '2' ? (S.t2 ? S.t2.ids.length + ' 个样本有分组' : '未载入')
          : (S.t3 ? S.t3.ids.length + ' 个 OTU 有分组' : '未载入'));
    }
    if (!el) return;
    const isAb = S.tab === '1';
    const t = isAb ? S.t1 : (S.tab === '2' ? S.t2 : S.t3);
    if (isAb && !t) { el.innerHTML = '<div class="tk-hint" style="padding:10px">数据一还没有内容。</div>'; return; }
    if (!isAb && (!t || !t.ids.length)) { el.innerHTML = '<div class="tk-hint" style="padding:10px">这张表还没有内容（可选）。</div>'; return; }

    let head, rows;
    if (isAb) {
      const nCol = Math.min(t.samples.length, 7);
      head = t.samples.slice(0, nCol);
      rows = t.otus.slice(0, 14).map((o, i) => [o].concat(t.mat[i].slice(0, nCol)));
    } else {
      head = ['id', 'group'];
      rows = t.ids.slice(0, 14).map((id) => [id, t.map[id] || '']);
    }
    let h = '<div style="max-height:246px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + head.map((x, i) => '<th style="padding:2px 6px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr>'
      + '<tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + head.map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    rows.forEach((r, i) => {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 2) + '</th>'
        + r.map((v, j) => cell(v, false, isAb && j > 0)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '上面只预览前 14 行。</div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function stopsOf() {
    return [{ t: 0, c: S.style.low }, { t: 0.5, c: S.style.mid }, { t: 1, c: S.style.high }];
  }

  function metricNote() {
    const el = view.querySelector('#bh-metric-note');
    if (!el) return;
    const m = BT.METRICS.find((x) => x.id === S.params.metric);
    el.innerHTML = m ? '<b>' + TK.esc(m.id) + '</b>：' + TK.esc(m.note) : '';
  }

  function run() {
    if (!S.t1) { Tools.toast('先载入数据一（丰度表），或点「示例数据」', true); return; }
    try {
      S.res = BH.compute(S.t1, S.t2, S.t3, { metric: S.params.metric, linkage: S.params.linkage });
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
    ui.setPlot(BH.fig(r, Object.assign({}, S.style, { stops: stopsOf() })));
    const nSG = BH.groupColors(r.sampleGroups).list.length;
    const nOG = BH.groupColors(r.otuGroups).list.length;
    ui.setChips('<span class="chip ok">样本 <b>' + r.nS + '</b></span>'
      + '<span class="chip">OTU <b>' + r.nO + '</b></span>'
      + (nSG ? '<span class="chip">样本分组 <b>' + nSG + '</b></span>' : '')
      + (nOG ? '<span class="chip">OTU 分组 <b>' + nOG + '</b></span>' : '')
      + '<span class="chip">距离 <b>' + r.distStat.min.toFixed(3) + '–' + r.distStat.max.toFixed(3) + '</b></span>'
      + '<span class="chip">最大相对丰度 <b>' + r.vmax.toFixed(3) + '</b></span>');
    ui.setStatus('列聚类：' + r.metric + ' + ' + r.linkage + '（β 多样性）；行聚类：同一指标跨样本；'
      + '色标 0–' + r.vmax.toFixed(2)
      + (r.clamped ? '；有 ' + r.clamped + ' 处倒挂已把高度拉平' : ''));
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(which, rows, label) {
    if (which === '1') {
      S.t1 = BT.parseAbundance(rows);
      S.tab = '1';
      view.querySelector('#bh-msg').innerHTML = '数据一：<b>' + TK.esc(label) + '</b>，'
        + S.t1.otus.length + ' OTU × ' + S.t1.samples.length + ' 样本。';
    } else {
      const g = BT.parseGroups(rows);
      if (g.empty) throw new Error('这张表没有读到任何 id');
      if (which === '2') S.t2 = g; else S.t3 = g;
      S.tab = which;
      view.querySelector('#bh-msg').innerHTML = '数据' + (which === '2' ? '二' : '三') + '：<b>'
        + TK.esc(label) + '</b>，' + g.ids.length + ' 行。';
    }
    const nameEl = view.querySelector('#bh-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/betatree/demo_data.json')).json();
      const rows1 = [['OTU_id'].concat(d.samples)].concat(d.otus.map((o, i) => [o].concat(d.mat[i])));
      const rows2 = [['id', 'group']].concat(d.samples.map((s) => [s, d.groups[s] || '']));
      setTable('1', rows1, '示例数据（60 OTU × 56 样本）');
      setTable('2', rows2, '示例数据（样本分组 A–G）');
      S.t3 = null;
      S.tab = '1';
      renderGrid();
      const nameEl = view.querySelector('#bh-name');
      if (nameEl) nameEl.value = '示例数据（60 OTU × 56 样本 + 样本分组）';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      const w = Math.max.apply(null, rows.slice(0, 5).map((r) => (r || []).length));
      if (w > 2) {
        setTable('1', rows, file.name);
        Tools.toast('已认成数据一（丰度表）');
      } else {
        /* 两列表：看 id 落在样本名里还是 OTU 名里 */
        const g = BT.parseGroups(rows);
        const ids = g.ids;
        let inS = 0, inO = 0;
        if (S.t1) {
          const sSet = new Set(S.t1.samples), oSet = new Set(S.t1.otus);
          ids.forEach((x) => { if (sSet.has(x)) inS += 1; if (oSet.has(x)) inO += 1; });
        }
        if (inO > inS) { setTable('3', rows, file.name); Tools.toast('已认成数据三（OTU 分组）'); }
        else { setTable('2', rows, file.name); Tools.toast('已认成数据二（样本分组）'); }
      }
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#bh-pick').addEventListener('click', () => view.querySelector('#bh-drop').click());
  view.querySelector('#bh-demo').addEventListener('click', loadDemo);
  view.querySelector('#bh-run').addEventListener('click', run);
  view.querySelector('#bh-clear').addEventListener('click', () => {
    if (S.tab === '1') S.t1 = null; else if (S.tab === '2') S.t2 = null; else S.t3 = null;
    renderGrid();
    Tools.toast('已清空数据' + (S.tab === '1' ? '一' : S.tab === '2' ? '二' : '三'));
  });
  view.querySelectorAll('[data-t]').forEach((b) => {
    b.addEventListener('click', () => { S.tab = b.dataset.t; renderGrid(); });
  });
  view.querySelector('#bh-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先出图', true); return; }
    Tools.download(BH.csvOf(S.res), 'beta_heat_' + Tools.stamp() + '.csv');
  });
  const PALETTES = [
    ['#2c7bb6', '#ffffbf', '#d7191c'],
    ['#2166ac', '#f7f7f7', '#b2182b'],
    ['#1a9850', '#ffffbf', '#d73027'],
    ['#313695', '#ffffbf', '#a50026'],
    ['#4575b4', '#e0f3f8', '#f46d43'],
  ];
  view.querySelector('#bh-rand').addEventListener('click', () => {
    let k = Math.floor(Math.random() * PALETTES.length);
    const cur = PALETTES.findIndex((p) => p[0] === S.style.low);
    if (k === cur) k = (k + 1) % PALETTES.length;
    const p = PALETTES[k];
    S.style.low = p[0]; S.style.mid = p[1]; S.style.high = p[2];
    ['low', 'mid', 'high'].forEach((key, i) => {
      const el = view.querySelector('#f_style_' + key);
      if (el) el.value = p[i];
    });
    paint();
  });
  view.querySelector('#bh-reset').addEventListener('click', () => {
    S.style.low = '#2c7bb6'; S.style.mid = '#ffffbf'; S.style.high = '#d7191c';
    ['low', 'mid', 'high'].forEach((key) => {
      const el = view.querySelector('#f_style_' + key);
      if (el) el.value = S.style[key];
    });
    paint();
  });
  view.querySelector('#bh-psave').addEventListener('click', () => {
    S.style = {
      width: 760, height: 720, title: '', titleSize: 15, titleColor: '#1c2230',
      font: 'Arial', xFont: 'Arial', yFont: 'Arial', xSize: 9, ySize: 9,
      showRowLabels: true, showColLabels: true, showLegend: true, legendSize: 9,
      low: '#2c7bb6', mid: '#ffffbf', high: '#d7191c',
    };
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
    });
    if (S.res) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#bh-psave2').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.betaheat.style', JSON.stringify(S.style));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  Tools.dropzone(view.querySelector('#bh-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'params.metric') { metricNote(); if (S.res) run(); return; }
    if (path === 'params.linkage') { if (S.res) run(); return; }
    paint();
  });

  ui.onExport(() => 'beta_heatmap_' + S.params.metric + '_' + Tools.stamp());

  (async function init() {
    metricNote();
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.betaheat.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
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
