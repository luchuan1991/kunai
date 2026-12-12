/* β 多样性进化树页面
 *
 * 版式对齐平台卡片：右侧四页签「参数选择 / 上传数据 / 图形设置 / 说明」。
 * 两张表：数据一 = OTU × 样本丰度表，数据二 = 样本 × 分组；上传页带表格预览。
 *
 * 与微生物模块其它卡片共用一个数据入口习惯：先载入、再点「上传」出图。
 */
Pages.tool_betatree = function (view, it) {
  const S = {
    t1: null, t2: null, res: null,
    tab: '1',
    params: { metric: 'bray', linkage: 'average' },
    style: {
      width: 760, height: 700, title: '', titleSize: 16, titleColor: '#1c2230',
      font: 'Arial', labelSize: 9, labelAngle: 90, showLabels: true,
      branchW: 1.4, baseColor: '#3a4252', showLegend: true,
      legendSize: 10, legendColor: '#333333', colors: {},
    },
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '样本间 β 多样性距离 → 层次聚类 → 分组着色的进化树',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    '<div class="tk-sec"><b>参数选择</b></div>'
    + TK.field({
      key: 'params.metric', label: '距离计算方法', type: 'select',
      tip: '决定「两个样本有多不一样」。Bray-Curtis 最常用（看丰度差、对双零不惩罚）；'
        + 'Jaccard 只看有无；Aitchison 适合组成数据；Euclidean / Manhattan 用原始计数会被测序深度带偏。',
      options: BT.METRICS.map((m) => ({ v: m.id, t: m.id })),
    }, S.params.metric)
    + TK.field({
      key: 'params.linkage', label: '层次聚类方法', type: 'select',
      tip: '决定「两类之间怎么量距离」。average 最稳、是默认；single 容易链式拉长；'
        + 'complete 更紧凑；ward 系列在欧氏距离上才有方差含义，配 Bray-Curtis 时只是几何合并。',
      options: BT.LINKAGES.map((m) => ({ v: m.id, t: m.id })),
    }, S.params.linkage)
    + '<div class="tk-note" id="bt-metric-note"></div>'
    + '<div class="tk-hint">改完参数点「上传数据」页底部的「上传」重新出图。'
    + '距离与聚类只影响树的形状，不改变样本本身。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="bt-name">文件名</label>'
    + '<div class="tk-row" style="gap:6px;flex-wrap:nowrap">'
    + '<input id="bt-name" class="tk-input" readonly placeholder="请输入内容" style="flex:1;min-width:0">'
    + '<button class="btn sm primary" id="bt-pick" style="white-space:nowrap">选择文件</button>'
    + '<button class="btn sm" id="bt-demo" style="white-space:nowrap">示例数据</button>'
    + '</div></div>'
    + '<div class="tk-drop" id="bt-drop">把两张表拖进来（xlsx / csv / txt）<br>'
    + '<span style="font-size:11px;color:#8b94a5">两列的会自动认成「数据二」分组表</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:10px 0 6px">'
    + '<button class="btn sm on" id="bt-t1" data-t="1">数据一</button>'
    + '<button class="btn sm" id="bt-t2" data-t="2">数据二</button>'
    + '<button class="btn sm ghost" id="bt-clear" title="清空当前表">清空</button>'
    + '<span class="tk-hint" id="bt-dims" style="margin:0;align-self:center"></span></div>'
    + '<div class="bt-grid" id="bt-grid"></div>'
    + '<div class="tk-hint" id="bt-msg">数据一：OTU × 样本丰度表（首行样本名、首列 OTU 名）；'
    + '数据二：两列 id / group。分组表可以没有——那样整棵树是单色。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="bt-run">上传</button>'
    + '<button class="btn sm" id="bt-csv">导出距离矩阵</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0 || k === 3) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('图形颜色',
      '<div class="tk-sec" style="margin:2px 0 6px"><b>分组颜色</b></div>'
      + '<div id="bt-colors"><div class="tk-hint">载入分组表后按分组自动配色。</div></div>'
      + '<div class="tk-sec" style="margin:10px 0 6px"><b>其它</b></div>'
      + TK.field({
        key: 'style.baseColor', label: '分支颜色', type: 'color',
        tip: '混组枝与未分组样本的颜色。默认深灰，别用彩色——彩色留给分组。',
      }, S.style.baseColor)
      + '<div class="tk-row"><button class="btn sm" id="bt-rand">随机变色</button>'
      + '<button class="btn sm" id="bt-reset">复位</button></div>')
    + sec('标题设置',
      TK.field({
        key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题',
        tip: '画在画布顶部居中。平台默认不画，拼图时写「Figure 2A」这类图号更省事。',
      }, S.style.title)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize))
    + sec('标签设置',
      TK.field({
        key: 'style.labelSize', label: '标签字号', type: 'range', min: 5, max: 14, step: 0.5,
        tip: '叶标签字号。样本多（>40）时降到 7 以下，否则相邻标签会糊在一起。',
      }, S.style.labelSize)
      + TK.field({
        key: 'style.labelAngle', label: '标签角度', type: 'select',
        tip: '竖排省宽度、横排好读。样本名长（如 A_10_treated）时用竖排或 45°。',
        options: [{ v: 90, t: '竖排 90°' }, { v: 45, t: '斜排 45°' }, { v: 0, t: '横排' }],
      }, S.style.labelAngle)
      + TK.field({ key: 'style.showLabels', label: '显示标签', type: 'switch' }, S.style.showLabels)
      + TK.field({
        key: 'style.branchW', label: '分支线宽', type: 'range', min: 0.6, max: 3, step: 0.1,
        tip: '树枝线宽。导小图（单栏 85mm）时 1.2–1.6 最稳，太细印不出来。',
      }, S.style.branchW))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        tip: '整张图（标签、图例、标题）的字体。',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({
        key: 'style.legendColor', label: '字体颜色', type: 'color',
        tip: '图例文字颜色。分组名本身有颜色，图例文字用深灰更素净。',
      }, S.style.legendColor)
      + TK.field({ key: 'style.legendSize', label: '字号选择', type: 'range', min: 7, max: 14, step: 1 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height)));

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>算的是什么</b>：先按所选指标算样本两两之间的距离，再用所选连接方式做层次聚类，'
    + '最后把合并过程画成树。两个样本越像，越早合并、离得越近。</p>'
    + '<p><b>距离怎么选</b>：Bray-Curtis 是群落分析的默认（看丰度差异、对「两边都是 0」不惩罚）；'
    + 'Jaccard 只看检出与否，适合 presence/absence 问题；Aitchison 先把数据做中心对数比，'
    + '是组成数据的正规做法（零值用该样本最小正丰度的一半替换）；'
    + 'Euclidean / Manhattan 直接吃原始计数，测序深度不同的样本会被深度差异带偏，'
    + '要用请先抽平或转相对丰度。Hellinger / Chord / Chisq 都是先转相对丰度再算的。</p>'
    + '<p><b>聚类方法的影响</b>：average（UPGMA）最稳、也是默认；single 容易出现「链式」长枝；'
    + 'complete 更紧凑；ward.D / ward.D2 只有在欧氏距离上才有「最小方差」的含义，'
    + '配 Bray-Curtis 时它只是一个几何合并规则，别在方法里写「基于方差分析」。'
    + 'median / centroid 会产生「倒挂」（父节点比子节点还近），本页把这类高度拉平到子节点，'
    + '所以图上等高不代表等距——出现倒挂时分支长度不再严格反映距离。</p>'
    + '<p><b>这棵树没有支持度</b>：没做 bootstrap，也没做 AU/BP 检验。'
    + '拓扑是算法产物，换一种距离或连接方式就可能变。要报「分支可靠」，'
    + '得另外做 bootstrap（R 里 pvclust）或多方法一致性比较。'
    + '分支长度是距离本身，不是置信度。</p>'
    + '<p><b>着色规则</b>：一个枝下面的叶如果都属于同一组，枝和叶标签就用该组的颜色；'
    + '混组的枝用「分支颜色」；分组表里没有的样本画成黑色（未分组）。'
    + '颜色只反映分组标签，不代表统计差异。</p>'
    + '<p><b>输入要求</b>：数据一的行名（OTU）与列名（样本）都不能重复；'
    + '数据二两列（id / group），id 必须与数据一的列名完全一致（区分大小写）；'
    + '第二表可以只写表头 id、group——那就是「没有分组」，整棵树单色。</p>'
    + '<p><b>方法学出处</b>：Bray &amp; Curtis 1957（<i>Ecol Monogr</i> 27:325）；'
    + 'Legendre &amp; Legendre《Numerical Ecology》第 3 版（距离与聚类章节）；'
    + 'Aitchison 1986（组成数据分析）；Lance &amp; Williams 1967（递推公式）。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const cell = (txt, o) => {
    o = o || {};
    return '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
      + (o.head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
      + (o.num ? 'text-align:right;' : '')
      + '">' + TK.esc(txt) + '</td>';
  };
  const letter = (i) => {
    let s = '';
    i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };

  function gridHtml() {
    const isG = S.tab === '2';
    let head = [], rows = [];
    if (isG) {
      const t = S.t2;
      if (!t || !t.ids.length) return '<div class="tk-hint" style="padding:10px">数据二还没有内容。</div>';
      head = ['', 'id', 'group'];
      rows = t.ids.slice(0, 14).map((id) => [id, t.map[id] || '']);
    } else {
      const t = S.t1;
      if (!t) return '<div class="tk-hint" style="padding:10px">数据一还没有内容。</div>';
      const nCol = Math.min(t.samples.length, 7);
      head = [''].concat(t.samples.slice(0, nCol));
      rows = t.otus.slice(0, 14).map((o, i) => [o].concat(t.mat[i].slice(0, nCol).map((v) => String(v))));
    }
    let h = '<div style="max-height:246px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + head.slice(1).map((x, i) => '<th style="padding:2px 6px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr>'
      + '<tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + head.slice(1).map((x) => cell(x, { head: true })).join('') + '</tr></thead><tbody>';
    rows.forEach((r, i) => {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 2) + '</th>'
        + r.map((v, j) => cell(v, { num: j > 0 && !isNaN(parseFloat(v)) && !isG })).join('') + '</tr>';
    });
    h += '</tbody></table></div>';
    const dims = isG
      ? (S.t2 ? S.t2.ids.length + ' 行（样本）' : '')
      : (S.t1 ? S.t1.otus.length + ' OTU × ' + S.t1.samples.length + ' 样本' : '');
    h += '<div class="tk-hint" style="margin-top:4px">' + (dims ? '共 ' + dims + '，' : '')
      + '上面只预览前 14 行 × 7 列。</div>';
    return h;
  }

  function renderGrid() {
    const el = view.querySelector('#bt-grid');
    if (el) el.innerHTML = gridHtml();
    view.querySelectorAll('[data-t]').forEach((b) => b.classList.toggle('on', b.dataset.t === S.tab));
    const dims = view.querySelector('#bt-dims');
    if (dims) {
      dims.textContent = S.tab === '2'
        ? (S.t2 && S.t2.ids.length ? S.t2.ids.length + ' 个样本有分组' : '未载入')
        : (S.t1 ? S.t1.otus.length + ' × ' + S.t1.samples.length : '未载入');
    }
  }

  /* ---------------- 分组配色 ---------------- */
  function ensureColors() {
    if (!S.t2) return;
    const gs = [];
    S.t2.ids.forEach((id) => {
      const g = S.t2.map[id];
      if (g && gs.indexOf(g) < 0) gs.push(g);
    });
    gs.sort();
    gs.forEach((g, i) => {
      if (!S.style.colors[g]) S.style.colors[g] = BT.DEFAULT_COLORS[i % BT.DEFAULT_COLORS.length];
    });
    Object.keys(S.style.colors).forEach((g) => { if (gs.indexOf(g) < 0) delete S.style.colors[g]; });
    renderColors();
  }

  function renderColors() {
    const el = view.querySelector('#bt-colors');
    if (!el) return;
    const gs = Object.keys(S.style.colors).sort();
    if (!gs.length) {
      el.innerHTML = '<div class="tk-hint">载入分组表后按分组自动配色。</div>';
      return;
    }
    el.innerHTML = gs.map((g) => '<div class="tk-field"><span><label>' + TK.esc(g) + '</label></span>'
      + '<input class="tk-color" type="color" data-group="' + TK.esc(g) + '" value="'
      + TK.esc(S.style.colors[g]) + '"></div>').join('');
  }

  /* ---------------- 出图 ---------------- */
  function metricNote() {
    const el = view.querySelector('#bt-metric-note');
    if (!el) return;
    const m = BT.METRICS.find((x) => x.id === S.params.metric);
    el.innerHTML = m ? '<b>' + TK.esc(m.id) + '</b>：' + TK.esc(m.note) : '';
  }

  function compute() {
    if (!S.t1) throw new Error('先载入数据一（OTU × 样本丰度表），或点「示例数据」');
    const t = S.t1;
    const sm = BT.sampleMatrix(t);
    const D = BT.dist(sm.M, sm.n, sm.p, S.params.metric);
    const cl = BT.cluster(D, sm.n, S.params.linkage);
    const groups = t.samples.map((s) => ({ sample: s, group: (S.t2 && S.t2.map[s]) || '' }));
    return { cl: cl, groups: groups, D: D, samples: t.samples.slice(), dist: BT.stats(D, sm.n), n: sm.n };
  }

  function run() {
    try {
      S.res = compute();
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
    ui.setPlot(BT.fig(r, S.style));
    const ungrouped = r.groups.filter((g) => !g.group).length;
    const nGroup = Object.keys(S.style.colors).length;
    r.zero = BT.zeroPairs(r.D, r.n, r.samples);
    ui.setChips('<span class="chip ok">样本 <b>' + r.n + '</b></span>'
      + '<span class="chip">OTU <b>' + (S.t1 ? S.t1.otus.length : '?') + '</b></span>'
      + '<span class="chip">分组 <b>' + nGroup + '</b></span>'
      + '<span class="chip">距离 <b>' + r.dist.min.toFixed(3) + '–' + r.dist.max.toFixed(3) + '</b></span>'
      + (ungrouped ? '<span class="chip warn">未分组 <b>' + ungrouped + '</b></span>' : '')
      + (r.zero.length ? '<span class="chip warn">零距离 <b>' + r.zero.length + '</b> 对</span>' : ''));
    const inv = r.cl.merges.filter((m) => m.clamp).length;
    ui.setStatus('距离 ' + S.params.metric + ' + 聚类 ' + S.params.linkage
      + '；共 ' + r.cl.merges.length + ' 次合并'
      + (inv ? '；有 ' + inv + ' 处倒挂已把高度拉平，分支长度不再严格等于距离' : '')
      + (ungrouped ? '；' + ungrouped + ' 个样本没有分组，画成黑色' : '')
      + (r.zero.length ? '；' + r.zero.length + ' 对样本距离为 0（如 ' + r.zero[0][0] + ' 与 ' + r.zero[0][1]
        + '，丰度完全相同）——多半是同一份数据贴了两遍，建树前先核对原始表' : ''));
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(which, rows, label) {
    if (which === '1') {
      S.t1 = BT.parseAbundance(rows);
      S.tab = '1';
      view.querySelector('#bt-msg').innerHTML = '数据一：<b>' + TK.esc(label) + '</b>，'
        + S.t1.otus.length + ' OTU × ' + S.t1.samples.length + ' 样本。';
    } else {
      S.t2 = BT.parseGroups(rows);
      S.tab = '2';
      const gs = {};
      Object.keys(S.t2.map).forEach((k) => { gs[S.t2.map[k]] = 1; });
      view.querySelector('#bt-msg').innerHTML = '数据二：<b>' + TK.esc(label) + '</b>，'
        + S.t2.ids.length + ' 行、' + Object.keys(gs).length + ' 个分组。';
      ensureColors();
    }
    const nameEl = view.querySelector('#bt-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/betatree/demo_data.json')).json();
      const rows1 = [['OTU_id'].concat(d.samples)].concat(d.otus.map((o, i) => [o].concat(d.mat[i])));
      const rows2 = [['id', 'group']].concat(d.samples.map((s) => [s, d.groups[s] || '']));
      S.style.colors = {};
      setTable('1', rows1, '示例数据（60 OTU × 56 样本）');
      setTable('2', rows2, '示例数据（7 个分组）');
      S.tab = '1';
      renderGrid();
      const nameEl = view.querySelector('#bt-name');
      if (nameEl) nameEl.value = '示例数据（60 OTU × 56 样本 + 7 分组）';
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
      /* 两列 → 分组表；否则 → 丰度表。表头形状对不上时再按列数兜一次底 */
      const head = (rows[0] || []).map((c) => String(c == null ? '' : c).trim().toLowerCase());
      const isGroup = w <= 2 || (head.length >= 2 && /group|分组/.test(head.join(' ')));
      if (isGroup) {
        setTable('2', rows, file.name);
        Tools.toast('已认成数据二（分组表）');
      } else {
        setTable('1', rows, file.name);
        Tools.toast('已认成数据一（丰度表）');
      }
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#bt-pick').addEventListener('click', () => view.querySelector('#bt-drop').click());
  view.querySelector('#bt-demo').addEventListener('click', loadDemo);
  view.querySelector('#bt-run').addEventListener('click', run);
  view.querySelector('#bt-clear').addEventListener('click', () => {
    if (S.tab === '2') { S.t2 = null; S.style.colors = {}; renderColors(); }
    else S.t1 = null;
    renderGrid();
    Tools.toast('已清空' + (S.tab === '2' ? '数据二' : '数据一'));
  });
  view.querySelectorAll('[data-t]').forEach((b) => {
    b.addEventListener('click', () => { S.tab = b.dataset.t; renderGrid(); });
  });
  view.querySelector('#bt-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先出图', true); return; }
    Tools.download(BT.distCsv(S.res.D, S.res.samples), 'beta_distance_' + S.params.metric + '_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#bt-rand').addEventListener('click', () => {
    const gs = Object.keys(S.style.colors).sort();
    if (!gs.length) { Tools.toast('还没有分组可换色', true); return; }
    const pool = BT.DEFAULT_COLORS.slice();
    for (let i = pool.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      const t = pool[i]; pool[i] = pool[j]; pool[j] = t;
    }
    gs.forEach((g, i) => { S.style.colors[g] = pool[i % pool.length]; });
    renderColors();
    paint();
  });
  view.querySelector('#bt-reset').addEventListener('click', () => {
    S.style.colors = {};
    ensureColors();
    S.style.baseColor = '#3a4252';
    const el = view.querySelector('#f_style_baseColor');
    if (el) el.value = S.style.baseColor;
    paint();
  });
  /* 分组颜色是动态生成的控件，单独挂监听 */
  view.addEventListener('input', (e) => {
    const el = e.target;
    if (el && el.dataset && el.dataset.group) {
      S.style.colors[el.dataset.group] = el.value;
      paint();
    }
  });
  Tools.dropzone(view.querySelector('#bt-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'params.metric') { metricNote(); if (S.res) run(); return; }
    if (path === 'params.linkage') { if (S.res) run(); return; }
    paint();
  });

  ui.onExport(() => 'beta_tree_' + S.params.metric + '_' + S.params.linkage + '_' + Tools.stamp());

  (async function init() {
    metricNote();
    renderGrid();
    await loadDemo();
  })();
};
