/* 质心 PCoA + PERMANOVA（微生物生信 → 多样性分析）
 *
 * 版式对齐平台卡片：右侧四页签「参数选择 / 上传数据 / 图形设置 / 说明」。
 * 两张表（丰度 + 分组），画布 = 样本散点 + 质心连线 + 置信椭圆 + PERMANOVA 标注。
 */
Pages.tool_pcoacen = function (view, it) {
  const S = {
    ab: null, grpRows: null, table: null, grp: null, res: null, src: '',
    tab: '1',
    params: { metric: 'bray', level: 0.95, perms: 999 },
    style: {
      width: 720, height: 600, title: '', titleSize: 14, titleColor: '#1c2230',
      font: 'Arial', axisSize: 9, pointR: 2.8, centR: 4.6, lineW: 0.7,
      showLines: true, showEllipse: true, ellipseType: 'data', ellipseW: 1.1, ellipseOpacity: 0.85,
      grid: true, showSampleName: false, labelSize: 7,
      showLegend: true, legendTitle: '', legendSize: 10,
      showPerm: true, permSize: 9.5, colors: {},
    },
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '样本在 PCoA 上排开，组内用质心连线，组间用 PERMANOVA 检验',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.metric', label: '距离矩阵算法', type: 'select',
      tip: '决定「两个样本有多不一样」。bray 最常用（0–1，对总量不敏感）；'
        + 'manhattan / euclidean 吃原始丰度，会被测序深度带偏；'
        + 'canberra / clark 逐项相对差，稀疏数据里对小差异更敏感。',
      options: PCC.METRICS.map((m) => ({ v: m.id, t: m.label })),
    }, S.params.metric)
    + TK.field({
      key: 'params.level', label: '置信水平', type: 'number', num: true, step: 0.01, min: 0.5, max: 0.999,
      tip: '椭圆与检验的置信水平，默认 0.95。只有「椭圆类型 = 1 SD」时这一项不起作用'
        + '（1 SD 与置信水平无关）。',
    }, S.params.level)
    + TK.field({
      key: 'params.perms', label: '置换次数', type: 'number', num: true, step: 100, min: 99, max: 99999,
      tip: 'PERMANOVA 的置换次数，默认 999。999 次能给出的最小 p 是 0.001；'
        + '要报 p<0.001 必须提到 9999（运行会慢一些）。',
    }, S.params.perms)
    + '<div class="tk-note" id="pcc-metric-note"></div>'
    + '<div class="tk-row" style="justify-content:flex-end;margin-top:10px">'
    + '<button class="btn sm primary" id="pcc-next">下一步</button></div>'
    + '<div class="tk-hint">距离、置信水平、置换次数改完会自动重算；换数据用「下一步」到上传页。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="pcc-name" style="white-space:nowrap">文件名</label>'
    + '<div class="tk-row" style="gap:6px;flex-wrap:nowrap">'
    + '<input id="pcc-name" class="tk-input" readonly placeholder="请输入内容" style="flex:1;min-width:0">'
    + '<button class="btn sm primary" id="pcc-pick" style="white-space:nowrap">选择文件</button>'
    + '<button class="btn sm" id="pcc-demo" style="white-space:nowrap">示例数据</button>'
    + '</div></div>'
    + '<div class="tk-row" style="gap:6px;margin:0 0 6px">'
    + '<span class="tk-hint" style="margin:0">数据</span>'
    + '<button class="btn sm" id="pcc-t1" style="padding:2px 10px">一</button>'
    + '<button class="btn sm" id="pcc-t2" style="padding:2px 10px">二</button>'
    + '<button class="btn sm" id="pcc-clr" style="padding:2px 10px;margin-left:auto">清空</button></div>'
    + '<div class="tk-drop" id="pcc-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">数据一：ASV × 样本；数据二：样本 + 组名（两列）</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="pcc-dims" style="margin:0"></span></div>'
    + '<div id="pcc-grid"></div>'
    + '<div class="tk-hint" id="pcc-msg">两张表都要：数据一给丰度，数据二给分组。'
    + '两列的表会被自动认成数据二。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="pcc-run">上传</button>'
    + '<button class="btn sm" id="pcc-csv">导出结果表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN_SEC = [0, 1];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN_SEC.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  function refreshColors() {
    const box = view.querySelector('#pcc-colors');
    if (!box) return;
    box.innerHTML = colorRows();
    box.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (v) el.value = v;
    });
  }

  function colorRows() {
    const list = (S.res && S.res.groups.length) ? S.res.groups
      : (S.grp ? S.grp.list : []);
    if (!list.length) return '<div class="tk-hint">先载入数据，颜色按分组自动生成。</div>';
    return list.map((g, i) => {
      const cur = S.style.colors[g] || PCC.PALETTE[i % PCC.PALETTE.length];
      return '<div class="tk-field"><label>' + TK.esc(g) + '</label>'
        + '<input type="color" class="tk-input" data-bind="style.colors.' + TK.esc(g) + '" value="' + cur
        + '" style="width:56px;height:24px;padding:2px"></div>';
    }).join('');
  }

  ui.pane('图形设置',
    sec('图形颜色', '<div id="pcc-colors">' + colorRows() + '</div>'
      + '<div class="tk-row"><button class="btn sm" id="pcc-rand">随机变色</button>'
      + '<button class="btn sm" id="pcc-reset">复位</button></div>'
      + '<div class="tk-hint">颜色跟着分组走，图例与连线共用同一套。</div>')
    + sec('图表设置',
      TK.field({
        key: 'style.pointR', label: '点大小', type: 'range', min: 1, max: 6, step: 0.2,
        tip: '样本点的半径（像素）。点少时调大更清楚，点密时会糊在一起。',
      }, S.style.pointR)
      + TK.field({
        key: 'style.centR', label: '质心大小', type: 'range', min: 2, max: 10, step: 0.2,
        tip: '每组质心的半径。质心比样本点大一圈，才看得出连线是从哪里发出来的。',
      }, S.style.centR)
      + TK.field({
        key: 'style.showLines', label: '质心连线', type: 'switch',
        tip: '从质心连到组内每个样本，看组内离散程度。点很多时会糊，可以关掉。',
      }, S.style.showLines)
      + TK.field({
        key: 'style.lineW', label: '连线粗细', type: 'range', min: 0.2, max: 2, step: 0.1,
        tip: '质心连线的线宽。导出单栏图（85 mm）时 0.6–0.8 最稳。',
      }, S.style.lineW)
      + TK.field({
        key: 'style.showEllipse', label: '显示椭圆', type: 'switch',
        tip: '椭圆只作视觉参考。组内样本少（4–5 个）时 95% 数据椭圆会大得离谱，'
          + '把点云压成一小团，可以改「椭圆类型」或直接关掉。',
      }, S.style.showEllipse)
      + TK.field({
        key: 'style.ellipseType', label: '椭圆类型', type: 'select',
        tip: '数据椭圆 = Hotelling T²，约覆盖 95% 的样本（n=9 时约 2.8 个标准差）；'
          + '均值置信区间 = 上式再除以 √n，小得多，回答的是「组均值在哪」；'
          + '1 SD = 纯标准差椭圆，与置信水平无关。',
        options: [
          { v: 'data', t: '数据椭圆（默认）' },
          { v: 'mean', t: '均值置信区间' },
          { v: 'sd', t: '1 SD' },
        ],
      }, S.style.ellipseType)
      + TK.field({
        key: 'style.ellipseW', label: '椭圆线宽', type: 'range', min: 0.4, max: 3, step: 0.1,
        tip: '椭圆描边宽度。椭圆是空心的，太粗会盖住里面的点。',
      }, S.style.ellipseW)
      + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
      + TK.field({
        key: 'style.showSampleName', label: '显示样本名', type: 'switch',
        tip: '在每个点旁边写样本编号。点少时能对上号，点多了会挤成一团。',
      }, S.style.showSampleName)
      + TK.field({
        key: 'style.showPerm', label: 'PERMANOVA 标注', type: 'switch',
        tip: '把 R² 与置换 p 写在图内左上角。R² 是分组能解释的变异比例（0–1），'
          + 'p 是置换检验的显著性——两个都要报，只报 p 看不出效应大小。',
      }, S.style.showPerm))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        tip: '整张图的字体。投英文刊用 Arial / Times。',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 9, max: 24, step: 1 }, S.style.titleSize))
    + sec('坐标轴设置',
      TK.field({
        key: 'style.axisSize', label: '坐标字号', type: 'range', min: 6, max: 14, step: 0.5,
        tip: '刻度数字的字号。轴标题比它大 1.5 号，跟着一起变。',
      }, S.style.axisSize)
      + '<div class="tk-hint">轴标题默认写「PCoA1: 33.26%」这种带解释率的形式——'
      + '换距离后解释率会变，标题跟着自动更新，不用手改。</div>')
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({
        key: 'style.legendTitle', label: '图例标题', type: 'text', ph: '留空则不画标题',
        tip: '写清颜色代表什么（分组、处理、部位）。留空只剩分组名。',
      }, S.style.legendTitle)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="pcc-preset">参数复原</button>'
    + '<button class="btn sm primary" id="pcc-save">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：每个点是一个样本，位置由它在群落组成上的相似性决定——'
      + '越像的样本在图上也越近。每组的大点是该组的<b>质心</b>，细线从质心连到组内每个样本，'
      + '线的长短就是组内离散程度；椭圆是该组的分布范围；左上角是 PERMANOVA 的结果。</p>'
    + '<p><b>PCoA 怎么算的</b>：先按所选距离算出样本×样本矩阵，把 −0.5·d² 双中心化，'
      + '再对得到的矩阵做特征分解。前两个特征向量就是 PCoA1、PCoA2 的坐标，'
      + '轴上的百分比 = 该轴特征值 / 全部正特征值之和。'
      + '<b>轴的解释率不能相加当成「解释了多少变异」的全部</b>——两轴 60% 只说明平面能表达六成距离结构，'
      + '剩下四成被压掉了；解释率低于 40% 时二维图可能掩盖真实分层。</p>'
    + '<p><b>PERMANOVA 看两个数</b>：R² 是分组能解释的变异比例（0–1），p 是置换检验的显著性。'
      + 'R² 小但 p 显著 = 差异确实存在但很弱；R² 大而 p 不显著 = 样本太少，别急着下结论。'
      + '本卡用 Anderson (2001) 的 adonis 口径：SS<sub>总</sub> = Σd²/N，'
      + 'SS<sub>组内</sub> = Σ<sub>组</sub>Σ<sub>i&lt;j</sub>d²/n<sub>g</sub>，F = (SS<sub>组间</sub>/(a−1))/(SS<sub>组内</sub>/(N−a))。</p>'
    + '<p><b>p 的分辨率由置换次数决定</b>：999 次置换最小只能给出 0.001，'
      + '所以看到 p = 0.001 时它其实是「≤0.001」，要更小的数得把置换次数提到 9999。'
      + '每次重跑的 p 会有 ±0.01 的抖动，这是置换检验的本性。</p>'
    + '<p><b>椭圆是「数据椭圆」，不是均值的置信区间</b>：半轴 = r·√λ，'
      + 'r = √(2(n−1)/(n−2)·F<sub>level</sub>(2, n−2))，n = 9 时 r ≈ 2.8，'
      + '即约 ±3 个标准差——所以它看起来比点云大得多是正常的。'
      + '组内只有 4–5 个样本时 r 会到 5 以上，椭圆大得没有信息量，'
      + '此时建议改成「均值置信区间」或「1 SD」，或者直接关掉。</p>'
    + '<p><b>两条硬约束</b>：整列全零的样本会被拦下来（Bray-Curtis 的分母为 0，距离会是 NaN 而不是报错）；'
      + '组内少于 4 个样本时不画椭圆（画出来也不可信）。</p>'
    + '<p><b>方法学出处</b>：Gower 1966（PCoA）；Anderson 2001（PERMANOVA）；'
      + 'Bray &amp; Curtis 1957；Legendre &amp; Legendre《Numerical Ecology》第 3 版。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = '';
    i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  /* ASV 名常常是 k__Viruses.f__Phycodnaviridae.g__… 这种 60 多字符，
   * 不截断的话第一列就把面板撑满，后面的样本列全看不见（实测踩过）。 */
  const cell = (txt, head, num) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:170px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (num ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows, nColMax) {
    if (!rows || !rows.length) {
      return '<div class="tk-hint" style="padding:10px">这一张还没有数据。</div>';
    }
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 8);
    const nRow = Math.min(rows.length - 1, 12);
    let h = '<div style="max-height:250px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr>'
      + '<tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + head.slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '上面只预览前 12 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#pcc-grid');
    const dims = view.querySelector('#pcc-dims');
    if (!el) return;
    const isAb = S.tab === '1';
    const rows = isAb ? S.ab : S.grpRows;
    if (dims) {
      if (isAb) {
        dims.textContent = S.ab ? (S.ab.length - 1) + ' ASV × ' + Math.max(0, S.ab[0].length - 1) + ' 样本' : '未载入';
      } else {
        dims.textContent = S.grpRows ? (S.grpRows.length - 1) + ' 个样本分组' : '未载入';
      }
    }
    el.innerHTML = gridOf(rows, isAb ? 8 : 3);
    view.querySelector('#pcc-t1').classList.toggle('primary', isAb);
    view.querySelector('#pcc-t2').classList.toggle('primary', !isAb);
  }

  /* ---------------- 计算与出图 ---------------- */
  function metricNote() {
    const el = view.querySelector('#pcc-metric-note');
    if (!el) return;
    const m = PCC.METRICS.find((x) => x.id === S.params.metric) || PCC.METRICS[4];
    el.innerHTML = '<b>' + TK.esc(m.id) + '</b>：' + TK.esc(m.note) + '。';
  }

  function run() {
    if (!S.ab) { Tools.toast('先载入数据一（丰度表），或点「示例数据」', true); return; }
    if (!S.grpRows) { Tools.toast('还要载入数据二（两列：样本 + 组名）', true); return; }
    try {
      const table = BT.parseAbundance(S.ab);
      const grp = PCC.parseGroups(S.grpRows);
      if (!grp.list.length) throw new Error('分组表里没有读到任何「样本 + 组名」，第一列是样本名、第二列是组名');
      S.table = table;
      S.grp = grp;
      S.res = PCC.compute(table, grp, {
        metric: S.params.metric,
        level: Number(S.params.level) || 0.95,
        perms: Math.round(Number(S.params.perms) || 999),
        ellipse: S.style.ellipseType,
      });
      metricNote();
      refreshColors();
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
    ui.setPlot(PCC.fig(r, Object.assign({}, S.style, { colors: S.style.colors })));
    const pm = r.permanova;
    ui.setChips('<span class="chip ok">样本 <b>' + r.n + '</b></span>'
      + '<span class="chip">分组 <b>' + r.grouped.length + '</b></span>'
      + '<span class="chip">ASV <b>' + r.nOtus + '</b></span>'
      + '<span class="chip">' + TK.esc(r.metric) + '</span>'
      + (pm ? '<span class="chip">R² <b>' + pm.r2.toFixed(2) + '</b></span>'
        + '<span class="chip">P <b>' + PCC.fmtP(pm.p) + '</b></span>' : '<span class="chip warn">PERMANOVA 未算</span>')
      + (r.ungrouped ? '<span class="chip warn">未分组 <b>' + r.ungrouped + '</b></span>' : ''));
    const parts = [];
    parts.push('PCoA1 ' + (r.explained[0] * 100).toFixed(2) + '% / PCoA2 ' + (r.explained[1] * 100).toFixed(2) + '%');
    if (pm) {
      parts.push('PERMANOVA R²=' + pm.r2.toFixed(3) + '，F=' + pm.F.toFixed(2)
        + '，p=' + PCC.fmtP(pm.p) + '（' + pm.perms + ' 次置换）');
      if (pm.p <= pm.minP + 1e-12) parts.push('p 已到置换下限，要更小的 p 请把置换次数提到 9999');
    }
    const el = r.ellipses[0];
    if (el) {
      const kind = el.kind === 'mean' ? '均值置信区间' : el.kind === 'sd' ? '1 SD 椭圆' : '数据椭圆';
      parts.push(kind + '：各组 r≈' + el.r.toFixed(2) + ' 个标准差');
    }
    if (r.negEigen) parts.push('距离矩阵有 ' + r.negEigen + ' 个负特征值，解释率按正特征值之和算');
    if (r.ungrouped) parts.push(r.ungrouped + ' 个样本在分组表里没有记录，按未分组画灰点、不进检验');
    ui.setStatus(parts.join('；'));
  }

  /* ---------------- 数据入口 ---------------- */
  function setAb(rows, label) {
    S.ab = rows;
    const nameEl = view.querySelector('#pcc-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#pcc-msg').innerHTML = '已载入数据一 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length - 1) + ' 个样本。';
    renderGrid();
  }

  function setGrp(rows, label) {
    S.grpRows = rows;
    const nameEl = view.querySelector('#pcc-name');
    if (nameEl) nameEl.value = label;
    const g = PCC.parseGroups(rows);
    view.querySelector('#pcc-msg').innerHTML = '已载入数据二 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行，读到 ' + Object.keys(g.map).length + ' 个样本 / ' + g.list.length + ' 个分组'
      + '（' + TK.esc(g.list.join('、')) + '）。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/pcoacen/demo_data.json')).json();
      const ab = [['name'].concat(d.samples)].concat(d.otus.map((o, i) => [o].concat(d.mat[i])));
      const gp = [['sample', 'group']].concat(d.groups);
      setAb(ab, '示例数据（50 ASV × 10 样本）');
      setGrp(gp, '示例分组（2 组 × 5）');
      S.tab = '1';
      renderGrid();
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      const nCol = rows[0].length;
      if (nCol <= 2) { setGrp(rows, file.name); S.tab = '2'; }
      else { setAb(rows, file.name); S.tab = '1'; }
      renderGrid();
      if (S.ab && S.grpRows) run();
      else Tools.toast(nCol <= 2 ? '已载入分组表，再传丰度表' : '已载入丰度表，再传分组表');
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#pcc-pick').addEventListener('click', () => view.querySelector('#pcc-drop').click());
  view.querySelector('#pcc-demo').addEventListener('click', loadDemo);
  view.querySelector('#pcc-run').addEventListener('click', run);
  view.querySelector('#pcc-t1').addEventListener('click', () => { S.tab = '1'; renderGrid(); });
  view.querySelector('#pcc-t2').addEventListener('click', () => { S.tab = '2'; renderGrid(); });
  view.querySelector('#pcc-clr').addEventListener('click', () => {
    if (S.tab === '1') S.ab = null; else S.grpRows = null;
    view.querySelector('#pcc-msg').textContent = '已清空' + (S.tab === '1' ? '数据一' : '数据二') + '。';
    renderGrid();
  });
  view.querySelector('#pcc-next').addEventListener('click', () => {
    const tabs = view.querySelectorAll('.tk-tab');
    if (tabs[1]) tabs[1].click();
  });
  view.querySelector('#pcc-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(PCC.csvOf(S.res), 'pcoa_permanova_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#pcc-rand').addEventListener('click', () => {
    if (!S.res) return;
    const off = 1 + Math.floor(Math.random() * (PCC.PALETTE.length - 1));
    S.style.colors = {};
    S.res.groups.forEach((g, i) => {
      S.style.colors[g] = PCC.PALETTE[(i + off) % PCC.PALETTE.length];
    });
    const box = view.querySelector('#pcc-colors');
    if (box) {
      box.innerHTML = colorRows();
      box.querySelectorAll('[data-bind]').forEach((el) => {
        const v = TK.getPath(S, el.dataset.bind);
        if (v) el.value = v;
      });
    }
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#pcc-reset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    if (S.res) {
      S.style.colors = {};
      S.res.groups.forEach((g, i) => { S.style.colors[g] = PCC.PALETTE[i % PCC.PALETTE.length]; });
    }
    syncDom();
    if (S.res) paint();
    Tools.toast('已恢复默认配色');
  });
  view.querySelector('#pcc-preset').addEventListener('click', () => {
    const keepColors = S.style.colors;
    S.style = JSON.parse(JSON.stringify(PRESET));
    S.style.colors = keepColors;
    syncDom();
    if (S.res) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#pcc-save').addEventListener('click', () => {
    try {
      const keep = JSON.parse(JSON.stringify(S.style));
      keep.colors = {};
      localStorage.setItem('kunai.pcoacen.style', JSON.stringify(keep));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
    });
    const box = view.querySelector('#pcc-colors');
    if (box) box.innerHTML = colorRows();
  }
  Tools.dropzone(view.querySelector('#pcc-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'params.metric') { metricNote(); if (S.ab && S.grpRows) run(); return; }
    if (path === 'params.level' || path === 'params.perms') { if (S.ab && S.grpRows) run(); return; }
    if (path === 'style.ellipseType') { if (S.ab && S.grpRows) run(); return; }
    paint();
  });

  ui.onExport(() => 'pcoa_permanova_' + Tools.stamp());

  (async function init() {
    metricNote();
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.pcoacen.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved, { colors: {} });
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
