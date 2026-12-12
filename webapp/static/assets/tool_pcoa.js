/* PCoA 分析页面（微生物生信 → 多样性分析）
 *
 * 版式对齐平台卡片：右侧四页签「参数选择 / 上传数据 / 图形设置 / 说明」。
 * 参数多一个「文件类型」：丰度表先算距离，距离矩阵直接用。
 */
Pages.tool_pcoa = function (view, it) {
  const S = {
    t1: null, t2: null, table: null, dist: null, grp: null, res: null, src: '',
    tab: '1', demo: null,
    params: { type: 'abundance', metric: 'bray', level: 0.95 },
    style: {
      width: 640, height: 540, title: 'PCoA', titleSize: 13, titleColor: '#1c2230', titleBold: true,
      font: 'Arial', axisSize: 7.5, pointR: 2.2,
      showEllipse: true, ellipseType: 'data', ellipseW: 1, ellipseOpacity: 0.9,
      grid: true, showSampleName: false, labelSize: 6.5, frameColor: '#9aa0a6',
      showLegend: true, legendTitle: '', legendSize: 8, colors: {},
    },
  };
  const ui = TK.shell(view, {
    title: it.name || 'PCoA 分析',
    sub: '样本在 PCoA1/PCoA2 上排开，按分组着色并画置信椭圆',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.type', label: '文件类型', type: 'select',
      tip: '丰度表格文件：首列 ASV/OTU 名、其余列样本，先按下面的算法算距离；'
        + '样本距离矩阵文件：首行首列都是样本名、方阵、对角线为 0，直接用，'
        + '此时「距离矩阵算法」不起作用（距离已经算好了）。',
      options: PCO.TYPES.map((t) => ({ v: t.id, t: t.label })),
    }, S.params.type)
    + TK.field({
      key: 'params.metric', label: '距离矩阵算法', type: 'select',
      tip: '决定「两个样本有多不一样」。bray 最常用（0–1，对总量不敏感）；'
        + 'manhattan / euclidean 吃原始丰度；canberra / clark 逐项相对差，稀疏数据里更敏感。'
        + '文件类型选「距离矩阵」时这一项不生效。',
      options: PCC.METRICS.map((m) => ({ v: m.id, t: m.label })),
    }, S.params.metric)
    + TK.field({
      key: 'params.level', label: '置信水平', type: 'number', num: true, step: 0.01, min: 0.5, max: 0.999,
      tip: '椭圆的置信水平，默认 0.95。选「1 SD」椭圆时这一项不起作用。',
    }, S.params.level)
    + '<div class="tk-note" id="pc-note"></div>'
    + '<div class="tk-row" style="justify-content:flex-end;margin-top:10px">'
    + '<button class="btn sm primary" id="pc-next">下一步</button></div>'
    + '<div class="tk-hint">改完参数会自动重算；换数据用「下一步」到上传页。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="pc-name" style="white-space:nowrap">文件名</label>'
    + '<div class="tk-row" style="gap:6px;flex-wrap:nowrap">'
    + '<input id="pc-name" class="tk-input" readonly placeholder="请输入内容" style="flex:1;min-width:0">'
    + '<button class="btn sm primary" id="pc-pick" style="white-space:nowrap">选择文件</button>'
    + '<button class="btn sm" id="pc-demo" style="white-space:nowrap">示例数据</button>'
    + '</div></div>'
    + '<div class="tk-row" style="gap:6px;margin:0 0 6px">'
    + '<span class="tk-hint" style="margin:0">数据</span>'
    + '<button class="btn sm" id="pc-t1" style="padding:2px 10px">一</button>'
    + '<button class="btn sm" id="pc-t2" style="padding:2px 10px">二</button>'
    + '<button class="btn sm" id="pc-clr" style="padding:2px 10px;margin-left:auto">清空</button></div>'
    + '<div class="tk-drop" id="pc-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">数据一随「文件类型」变：丰度表 或 距离矩阵；'
    + '数据二 = 样本 + 组名（两列）</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="pc-dims" style="margin:0"></span></div>'
    + '<div id="pc-grid"></div>'
    + '<div class="tk-hint" id="pc-msg">两张表都要：数据一给丰度或距离，数据二给分组。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="pc-run">上传</button>'
    + '<button class="btn sm" id="pc-csv">导出结果表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN_SEC = [0, 1, 2];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN_SEC.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  function refreshColors() {
    const box = view.querySelector('#pc-colors');
    if (!box) return;
    box.innerHTML = colorRows();
    box.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (v) el.value = v;
    });
  }
  function colorRows() {
    const list = (S.res && S.res.groups.length) ? S.res.groups : (S.grp ? S.grp.list : []);
    if (!list.length) return '<div class="tk-hint">先载入数据，颜色按分组自动生成。</div>';
    return list.map((g, i) => {
      const cur = S.style.colors[g] || PCO.PALETTE[i % PCO.PALETTE.length];
      return '<div class="tk-field"><label>' + TK.esc(g) + '</label>'
        + '<input type="color" class="tk-input" data-bind="style.colors.' + TK.esc(g) + '" value="' + cur
        + '" style="width:56px;height:24px;padding:2px"></div>';
    }).join('');
  }

  ui.pane('图形设置',
    sec('图形颜色', '<div id="pc-colors">' + colorRows() + '</div>'
      + '<div class="tk-row"><button class="btn sm" id="pc-rand">随机变色</button>'
      + '<button class="btn sm" id="pc-reset">复位</button></div>'
      + '<div class="tk-hint">颜色跟着分组走，图例与椭圆共用同一套。</div>')
    + sec('图表设置',
      TK.field({
        key: 'style.pointR', label: '点大小', type: 'range', min: 1, max: 6, step: 0.2,
        tip: '样本点的半径（像素）。点少时可调大，点密时会糊在一起。',
      }, S.style.pointR)
      + TK.field({
        key: 'style.showEllipse', label: '显示椭圆', type: 'switch',
        tip: '椭圆只作视觉参考。组内 <4 个样本时不画（画出来也不可信）；'
          + '样本少时 95% 数据椭圆会很大，可改「椭圆类型」或关掉。',
      }, S.style.showEllipse)
      + TK.field({
        key: 'style.ellipseType', label: '椭圆类型', type: 'select',
        tip: '数据椭圆 = Hotelling T²，约覆盖 95% 样本（n=9 时约 2.8 个标准差）；'
          + '均值置信区间 = 上式再除以 √n；1 SD = 纯标准差椭圆，与置信水平无关。',
        options: [
          { v: 'data', t: '数据椭圆（默认）' },
          { v: 'mean', t: '均值置信区间' },
          { v: 'sd', t: '1 SD' },
        ],
      }, S.style.ellipseType)
      + TK.field({
        key: 'style.ellipseW', label: '椭圆线宽', type: 'range', min: 0.4, max: 3, step: 0.1,
        tip: '椭圆是空心的细线，太粗会盖住里面的点。',
      }, S.style.ellipseW)
      + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
      + TK.field({
        key: 'style.showSampleName', label: '显示样本名', type: 'switch',
        tip: '在每个点旁写样本编号。点少时能对上号，多了会挤成一团。',
      }, S.style.showSampleName))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        tip: '整张图的字体。投英文刊用 Arial / Times。',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleSize', label: '标题字号选择', type: 'range', min: 9, max: 24, step: 1 }, S.style.titleSize)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="pc-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('坐标轴设置',
      TK.field({
        key: 'style.axisSize', label: '坐标字号', type: 'range', min: 6, max: 14, step: 0.5,
        tip: '刻度数字的字号；轴标题比它大 1.5 号，跟着一起变。',
      }, S.style.axisSize)
      + '<div class="tk-hint">轴标题默认写「PCoA1(33.26%)」这种带解释率的形式，换距离后自动更新。'
      + '要自定义请在导出后改，或把这里的字号调大再截图。</div>')
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({
        key: 'style.legendTitle', label: '图例标题', type: 'text', ph: '留空则不画标题',
        tip: '平台原图没有图例标题，只列分组名。要写「Group」或「Site」就填在这里。',
      }, S.style.legendTitle)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="pc-preset">参数复原</button>'
    + '<button class="btn sm primary" id="pc-save">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：每个点是一个样本，位置由它在群落组成上的相似性决定——'
      + '越像的样本在图上也越近。颜色是分组，椭圆是每组的分布范围。'
      + '轴标题里的百分比是这一轴能解释的距离变异比例。</p>'
    + '<p><b>两种文件类型</b>：<b>丰度表格文件</b>先按所选算法算样本×样本距离再排序；'
      + '<b>样本距离矩阵文件</b>直接用你算好的矩阵（首行首列都是样本名、方阵、对角线为 0、必须对称）。'
      + '两种方式的 PCoA 结果完全一致——同一份数据用 bray 矩阵走两条路，坐标差在 1e-6 量级（矩阵小数位决定），'
      + '这一点可以用导出表自检。</p>'
    + '<p><b>PCoA 怎么算的</b>：把 −0.5·d² 双中心化得到 B，对 B 做特征分解；'
      + '坐标 = 特征向量 × √特征值；解释率 = 该轴特征值 / 全部正特征值之和。'
      + '距离矩阵可能含负特征值，状态栏会报个数。轴的正负方向本来就任意，'
      + '本工具统一让「绝对值最大的样本取正」，输出才稳定可复现。</p>'
    + '<p><b>椭圆默认是「数据椭圆」</b>：半轴 = r·√λ，r = √(2(n−1)/(n−2)·F<sub>level</sub>(2, n−2))，'
      + 'n = 13 时 r ≈ 2.9，即约 ±3 个标准差——看起来比点云大得多是正常的。'
      + '组内只有 4–5 个样本时 r 会到 5 以上，椭圆没有信息量，建议改成「均值置信区间」或「1 SD」。'
      + '组内少于 4 个样本不画。</p>'
    + '<p><b>别过度解读</b>：两轴解释率低（比如合计 <40%）时，二维图可能掩盖真实分层，'
      + '别把「看起来分开」当成结论；椭圆重叠也不等于组间没有差异（反之亦然）。'
      + '要检验组间差异，用「质心PCoA+PERMANOVA分析」那张卡做 PERMANOVA。</p>'
    + '<p><b>方法学出处</b>：Gower 1966（PCoA）；Bray &amp; Curtis 1957；'
      + 'Legendre &amp; Legendre《Numerical Ecology》第 3 版（第 9 章）。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = '';
    i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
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
    const el = view.querySelector('#pc-grid');
    const dims = view.querySelector('#pc-dims');
    if (!el) return;
    const isT1 = S.tab === '1';
    const rows = isT1 ? S.t1 : S.t2;
    if (dims) {
      if (isT1) {
        const type = S.params.type === 'distance' ? '距离矩阵' : '丰度表';
        dims.textContent = S.t1
          ? type + ' · ' + (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length - 1) + ' 列'
          : '未载入';
      } else {
        dims.textContent = S.t2 ? (S.t2.length - 1) + ' 个样本分组' : '未载入';
      }
    }
    el.innerHTML = gridOf(rows, isT1 ? 8 : 3);
    view.querySelector('#pc-t1').classList.toggle('primary', isT1);
    view.querySelector('#pc-t2').classList.toggle('primary', !isT1);
  }

  /* ---------------- 计算与出图 ---------------- */
  function note() {
    const el = view.querySelector('#pc-note');
    if (!el) return;
    const isDist = S.params.type === 'distance';
    const m = PCC.METRICS.find((x) => x.id === S.params.metric) || PCC.METRICS[4];
    el.innerHTML = isDist
      ? '<b>样本距离矩阵文件</b>：距离已经算好，这一栏不再重算（算法选择会被忽略）。'
      : '<b>' + TK.esc(m.id) + '</b>：' + TK.esc(m.note) + '。';
    const sel = view.querySelector('#f_params_metric');
    if (sel) {
      sel.disabled = isDist;
      sel.style.opacity = isDist ? '0.45' : '1';
    }
  }

  function run() {
    if (!S.t1) { Tools.toast('先载入数据一，或点「示例数据」', true); return; }
    if (!S.t2) { Tools.toast('还要载入数据二（两列：样本 + 组名）', true); return; }
    try {
      const grp = PCC.parseGroups(S.t2);
      if (!grp.list.length) throw new Error('分组表里没读到「样本 + 组名」，第一列是样本名、第二列是组名');
      let input;
      if (S.params.type === 'distance') {
        const dm = PCO.parseDistance(S.t1);
        input = { type: 'distance', samples: dm.samples, D: dm.D };
      } else {
        input = { type: 'abundance', table: BT.parseAbundance(S.t1) };
      }
      S.grp = grp;
      S.res = PCO.compute(input, grp, {
        metric: S.params.metric,
        level: Number(S.params.level) || 0.95,
        ellipse: S.style.ellipseType,
      });
      note();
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
    ui.setPlot(PCO.fig(r, Object.assign({}, S.style, { colors: S.style.colors })));
    ui.setChips('<span class="chip ok">样本 <b>' + r.n + '</b></span>'
      + '<span class="chip">分组 <b>' + r.groups.filter((g) => g !== '未分组').length + '</b></span>'
      + (r.type === 'distance' ? '<span class="chip">距离矩阵</span>'
        : '<span class="chip">' + TK.esc(r.metric) + '</span><span class="chip">ASV <b>' + r.nOtus + '</b></span>')
      + '<span class="chip">PC1 <b>' + (r.explained[0] * 100).toFixed(1) + '%</b></span>'
      + '<span class="chip">PC2 <b>' + (r.explained[1] * 100).toFixed(1) + '%</b></span>'
      + (r.ungrouped ? '<span class="chip warn">未分组 <b>' + r.ungrouped + '</b></span>' : ''));
    const parts = [];
    parts.push((r.type === 'distance' ? '直接读距离矩阵' : '按 ' + r.metric + ' 算距离')
      + '，PCoA1 ' + (r.explained[0] * 100).toFixed(2) + '% / PCoA2 ' + (r.explained[1] * 100).toFixed(2) + '%');
    if (r.ellipses.length) {
      const e = r.ellipses[0];
      const kind = e.kind === 'mean' ? '均值置信区间' : e.kind === 'sd' ? '1 SD 椭圆' : '数据椭圆';
      parts.push(kind + '（r≈' + e.r.toFixed(2) + ' 个标准差，n≥4 的组才画）');
    }
    if (r.negEigen) parts.push('距离矩阵有 ' + r.negEigen + ' 个负特征值，解释率按正特征值之和算');
    if (r.ungrouped) parts.push(r.ungrouped + ' 个样本没有分组，画成灰点');
    ui.setStatus(parts.join('；'));
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#pc-name');
    if (nameEl) nameEl.value = label;
    const type = S.params.type === 'distance' ? '距离矩阵' : '丰度表';
    view.querySelector('#pc-msg').innerHTML = '已载入数据一（' + type + '）<b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length - 1) + ' 列。';
    renderGrid();
  }
  function setT2(rows, label) {
    S.t2 = rows;
    const nameEl = view.querySelector('#pc-name');
    if (nameEl) nameEl.value = label;
    const g = PCC.parseGroups(rows);
    view.querySelector('#pc-msg').innerHTML = '已载入数据二 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行，读到 ' + Object.keys(g.map).length + ' 个样本 / ' + g.list.length + ' 个分组'
      + '（' + TK.esc(g.list.join('、')) + '）。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/pcoa/demo_data.json')).json();
      const ab = [['sample'].concat(d.samples)].concat(d.otus.map((o, i) => [o].concat(d.mat[i])));
      const dist = [['sample'].concat(d.distSamples)]
        .concat(d.dist.map((row, i) => [d.distSamples[i]].concat(row.map((v) => +v.toFixed(6)))));
      const gp = [['sample', 'group']].concat(d.groups);
      S.demo = { ab: ab, dist: dist };
      setT1(S.params.type === 'distance' ? dist : ab,
        S.params.type === 'distance' ? '示例距离矩阵（10 × 10，bray）' : '示例丰度表（50 ASV × 10 样本）');
      setT2(gp, '示例分组（2 组 × 5）');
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
      if (nCol <= 2) { setT2(rows, file.name); S.tab = '2'; }
      else { setT1(rows, file.name); S.tab = '1'; }
      renderGrid();
      if (S.t1 && S.t2) run();
      else Tools.toast(nCol <= 2 ? '已载入分组表，再传数据一' : '已载入数据一，再传分组表');
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#pc-pick').addEventListener('click', () => view.querySelector('#pc-drop').click());
  view.querySelector('#pc-demo').addEventListener('click', loadDemo);
  view.querySelector('#pc-run').addEventListener('click', run);
  view.querySelector('#pc-t1').addEventListener('click', () => { S.tab = '1'; renderGrid(); });
  view.querySelector('#pc-t2').addEventListener('click', () => { S.tab = '2'; renderGrid(); });
  view.querySelector('#pc-clr').addEventListener('click', () => {
    if (S.tab === '1') S.t1 = null; else S.t2 = null;
    view.querySelector('#pc-msg').textContent = '已清空' + (S.tab === '1' ? '数据一' : '数据二') + '。';
    renderGrid();
  });
  view.querySelector('#pc-next').addEventListener('click', () => {
    const tabs = view.querySelectorAll('.tk-tab');
    if (tabs[1]) tabs[1].click();
  });
  view.querySelector('#pc-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(PCO.csvOf(S.res), 'pcoa_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#pc-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#pc-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  view.querySelector('#pc-rand').addEventListener('click', () => {
    if (!S.res) return;
    const off = 1 + Math.floor(Math.random() * (PCO.PALETTE.length - 1));
    S.style.colors = {};
    S.res.groups.forEach((g, i) => { S.style.colors[g] = PCO.PALETTE[(i + off) % PCO.PALETTE.length]; });
    refreshColors();
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#pc-reset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    if (S.res) {
      S.style.colors = {};
      S.res.groups.forEach((g, i) => { S.style.colors[g] = PCO.PALETTE[i % PCO.PALETTE.length]; });
    }
    syncDom();
    if (S.res) paint();
    Tools.toast('已恢复默认配色');
  });
  view.querySelector('#pc-preset').addEventListener('click', () => {
    const keepColors = S.style.colors;
    S.style = JSON.parse(JSON.stringify(PRESET));
    S.style.colors = keepColors;
    syncDom();
    if (S.res) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#pc-save').addEventListener('click', () => {
    try {
      const keep = JSON.parse(JSON.stringify(S.style));
      keep.colors = {};
      localStorage.setItem('kunai.pcoa.style', JSON.stringify(keep));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
    });
    const b = view.querySelector('#pc-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
    refreshColors();
  }
  Tools.dropzone(view.querySelector('#pc-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'params.type') {
      /* 换成距离矩阵时，示例数据可以就地换一张；用户自己传的表只能靠重新上传 */
      if (S.demo) {
        setT1(S.params.type === 'distance' ? S.demo.dist : S.demo.ab,
          S.params.type === 'distance' ? '示例距离矩阵（10 × 10，bray）' : '示例丰度表（50 ASV × 10 样本）');
      }
      note();
      if (S.t1 && S.t2) run();
      return;
    }
    if (path === 'params.metric' || path === 'params.level') { note(); if (S.t1 && S.t2) run(); return; }
    if (path === 'style.ellipseType') { if (S.t1 && S.t2) run(); return; }
    paint();
  });

  ui.onExport(() => 'pcoa_' + Tools.stamp());

  (async function init() {
    note();
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.pcoa.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved, { colors: {} });
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
