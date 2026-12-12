/* 标准化随机率（NST / MST）页面（微生物生信 → 群落模型）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，
 * 「图形设置」下按原卡片分组：图形颜色 / 图表设置 / 标题设置 / 坐标轴设置 / 图形大小。
 * 图区左上角是 NST / MST / 并列 三个切换按钮（原卡片是前两个，并列是原图的默认形态）。
 */
Pages.tool_nst = function (view, it) {
  const S = {
    t1: null, t2: null, res: null, grp: null, tab: '1', panel: 'both', demo: null,
    params: { R: 1000 },
    style: {
      width: 760, height: 400, font: 'Arial', fontSize: 11,
      stars: 'star', boxW: 1.3, medW: 1.8, showOutliers: true,
      title: '', titleSize: 13, titleColor: '#1c2230', titleBold: false,
      ylab: 'Normalized stochasticity ratio', axisSize: 8, axisTitleSize: 8,
      frameColor: '#333b47', colors: {},
    },
  };
  const ui = TK.shell(view, {
    title: it.name || '标准化随机率模型（NST）',
    sub: '随机 vs 确定性：群落构建离随机零模型有多远',
  });

  /* 图区左上角的图切换 */
  const stage = view.querySelector('.tk-stage');
  stage.insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="ns-figs">'
    + '<button class="tk-figbtn on" data-panel="both">NST + MST</button>'
    + '<button class="tk-figbtn" data-panel="nst">NST</button>'
    + '<button class="tk-figbtn" data-panel="mst">MST</button></div>');

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ns-name">文件名</label>'
    + '<input id="ns-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ns-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ns-demo" style="flex:1">示例数据</button></div></div>'
    + '<div class="tk-row" style="gap:6px;margin:0 0 6px">'
    + '<span class="tk-hint" style="margin:0">数据</span>'
    + '<button class="btn sm" id="ns-t1" style="padding:2px 10px">一</button>'
    + '<button class="btn sm" id="ns-t2" style="padding:2px 10px">二</button>'
    + '<button class="btn sm" id="ns-clr" style="padding:2px 10px;margin-left:auto">清空</button></div>'
    + '<div class="tk-drop" id="nst-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">数据一 = OTU 丰度表（首列 OTU、首行样本）；'
    + '数据二 = 两列（样本名 + 分组）</span></div>'
    + TK.field({
      key: 'params.R', label: '零模型次数', type: 'select',
      tip: '打乱群落表重建零模型的次数（默认 1000，与 NST 包推荐一致）。'
        + '次数越多结果越稳，但 NST 的归一化里用到「各次零模型的最大值」，'
        + '所以不同次数、不同随机种子会给出几位小数的差异——这是方法本身的波动，不是算错。'
        + 'OTU 上千时可降到 200 先看趋势。',
      options: [{ v: 1000, t: '1000 次（默认）' }, { v: 500, t: '500 次' }, { v: 200, t: '200 次' }],
    }, S.params.R)
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ns-dims" style="margin:0"></span></div>'
    + '<div id="ns-grid"></div>'
    + '<div class="tk-hint" id="ns-msg">两张表都要：数据一给丰度，数据二给分组。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ns-run">上传</button>'
    + '<button class="btn sm" id="ns-csv">导出结果表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN_SEC = [0, 1];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN_SEC.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  function groupList() {
    return (S.res && S.res.levels.length) ? S.res.levels : (S.grp ? S.grp.list : []);
  }
  function colorOf(g) {
    const i = Math.max(0, groupList().indexOf(g));
    return S.style.colors[g] || NSTC.COLORS[i % NSTC.COLORS.length];
  }
  function paintGroups() {
    const box = view.querySelector('#ns-groups');
    if (!box) return;
    const list = groupList();
    if (!list.length) {
      box.innerHTML = '<div class="tk-hint">先载入数据，颜色按分组自动分配。</div>';
      return;
    }
    box.innerHTML = list.map((g) => '<div class="tk-field">'
      + '<label title="' + TK.esc(g) + '" style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">'
      + TK.esc(g) + '</label>'
      + '<input type="color" data-gcol="' + TK.esc(g) + '" value="' + colorOf(g)
      + '" style="width:44px;height:22px;padding:1px;border:1px solid #dfe5f2;border-radius:4px;background:#fff">'
      + '</div>').join('');
  }

  ui.pane('图形设置',
    sec('图形颜色', '<div id="ns-groups"></div>'
      + '<div class="tk-row" style="margin-top:8px">'
      + '<button class="btn sm" id="ns-rand">随机变色</button>'
      + '<button class="btn sm" id="ns-reset">复位</button></div>'
      + '<div class="tk-hint">箱体描边、中位线与须共用同一套颜色，两个面板一致。</div>')
    + sec('图表设置',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        tip: '整张图的字体。投英文刊用 Arial / Times；中文组名会自动回落到宋体或雅黑。',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({
        key: 'style.fontSize', label: '字号选择', type: 'range', min: 7, max: 18, step: 0.5,
        tip: '基准字号：面板标题、刻度、轴标题、组名都按它的比例缩放，'
          + '调大时整张图一起变（图尺寸不变时会挤，记得同时放大宽高）。',
      }, S.style.fontSize)
      + TK.field({
        key: 'style.stars', label: '差异值显示形式', type: 'select',
        tip: '括号上的标签：星号（NS / * / ** / ***）、具体 p 值，或者不标。'
          + '两两比较用 Wilcoxon 秩和检验，p 值再做 BH 校正。',
        options: [{ v: 'star', t: '星号' }, { v: 'p', t: '数值（p）' }, { v: 'none', t: '不显示' }],
      }, S.style.stars)
      + TK.field({
        key: 'style.boxW', label: '箱体线宽', type: 'range', min: 0.6, max: 3, step: 0.1,
        tip: '箱体描边与须的粗细；中位线默认比它粗 0.5。',
      }, S.style.boxW)
      + TK.field({
        key: 'style.showOutliers', label: '画离群点', type: 'switch',
        tip: '超过 1.5 倍四分位距的点画成空心圈。关掉后只看箱与须。',
      }, S.style.showOutliers))
    + sec('标题设置',
      TK.field({
        key: 'style.title', label: '标题', type: 'text', ph: '留空则不画（原图只有面板名 NST / MST）',
      }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="ns-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('坐标轴设置',
      TK.field({
        key: 'style.axisSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5,
        tip: '坐标刻度与组名的字号；轴标题比它大 1 号。',
      }, S.style.axisSize)
      + TK.field({
        key: 'style.ylab', label: 'Y 轴标题', type: 'text',
        tip: '默认「Normalized stochasticity ratio」（两个面板同一条纵轴含义）。'
          + '原模板这里的英文写成了 Relative protein density，是模板笔误，本工具用正确写法。',
      }, S.style.ylab)
      + TK.field({
        key: 'style.frameColor', label: '边框颜色', type: 'color',
        tip: '坐标轴与刻度的颜色；原图是深灰近黑。',
      }, S.style.frameColor))
    + sec('图形大小',
      TK.field({
        key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360,
        tip: '并列（NST + MST）时的总宽；切到单幅时按 0.6 倍宽出图，免得几个箱子被拉得太散。',
      }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 280 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ns-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ns-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：每个箱是一组样本内部「样本对」的随机率分布。'
      + '纵轴 NST 越接近 1，说明这对群落的差异越接近「随机零模型」给出的期望——'
      + '组内差异主要由随机过程（扩散、漂变）解释；越接近 0，说明观测到的相似或相异'
      + '明显偏离随机期望，属于确定性过程（环境选择、竞争）。'
      + 'MST 是 NST 的校正版本，对「强选择下相似度接近 0/1」的极端情形更稳，通常两者趋势一致。</p>'
    + '<p><b>怎么算的</b>：先把丰度表换成样本两两的 Bray-Curtis 相异度（d<sub>ij</sub>）；'
      + '再打乱群落表重建零模型（保留每个样本的丰富度、按 OTU 出现频次抽物种、'
      + '按区域丰度分配 reads，样本总 reads 不变），重复 1000 次得到 d<sub>ij</sub> 的期望 Ē。'
      + '组内：ST<sub>ij</sub> 在「观测比期望更相似」与「更相异」两种情形下取不同表达式，'
      + 'NST = (ST − ST<sub>min</sub>)/(ST<sub>max</sub> − ST<sub>min</sub>)；'
      + 'MST 逐对算 (E/C)·(Ds/Gs)，>1 时改用其倒数形式，再取组内均值。'
      + '公式与 NST 包 cNST 一致（Ning et al. 2019 PNAS）。</p>'
    + '<p><b>0.5 这条线</b>：文献里常以 0.5 为界，>0.5 偏随机、<0.5 偏确定性。'
      + '这只是个惯用阈值，不是检验结论——真要判断组间差异，看括号上的两两比较'
      + '（Wilcoxon 秩和 + BH 校正）。本页的箱线图画的是样本对，不是样本，'
      + '所以 n 很大（7 个样本就有 21 对），p 值容易显著，别把「对多」当成「样本多」。</p>'
    + '<p><b>会飘的数</b>：NST 的归一化用到「各次零模型组内均值的最大值」，'
      + '这是个极值统计量，因此换随机种子、换零模型次数，NST 会有百分之几的波动；'
      + 'NST 包自己也提醒要用 bootstrap 来报区间。本页固定随机种子（20261124），'
      + '同样的数据与次数可以复现；跨软件对比时允许这个量级的差异。</p>'
    + '<p><b>方法学出处</b>：Ning 等 2019 PNAS（NST 框架）；Liang 等 2019（MST）；'
      + 'Chase 等 2011、Stegen 等 2013（零模型与 βNTI 背景）；'
      + 'NST R 包（Ning）的 cNST / taxo.null 实现。</p>'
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
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">这一张还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 8);
    const nRow = Math.min(rows.length - 1, 12);
    let h = '<div style="max-height:220px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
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
      + '只预览前 12 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#ns-grid');
    const dims = view.querySelector('#ns-dims');
    if (!el) return;
    const isT1 = S.tab === '1';
    const rows = isT1 ? S.t1 : S.t2;
    if (dims) {
      dims.textContent = isT1
        ? (S.t1 ? 'OTU 丰度表 · ' + (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length - 1) + ' 列' : '未载入')
        : (S.t2 ? (S.t2.length - 1) + ' 个样本的分组' : '未载入');
    }
    el.innerHTML = gridOf(rows, isT1 ? 8 : 3);
    view.querySelector('#ns-t1').classList.toggle('primary', isT1);
    view.querySelector('#ns-t2').classList.toggle('primary', !isT1);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据一（OTU 丰度表），或点「示例数据」', true); return; }
    if (!S.t2) { Tools.toast('还要载入数据二（两列：样本名 + 分组）', true); return; }
    try {
      const grp = NSTC.parseGroups(S.t2);
      if (grp.list.length < 2) throw new Error('分组表里只读到 ' + grp.list.length + ' 组，至少要 2 组');
      const table = NSTC.parseAbundance(S.t1);
      if (table.dropped && table.dropped.length) {
        Tools.toast('已跳过 ' + table.dropped.length + ' 个非数值列：' + table.dropped.slice(0, 3).join('、'));
      }
      S.grp = grp;
      /* 零模型要跑一会儿：先让「计算中」提示画出来，再同步算 */
      Tools.toast('正在重建零模型（' + S.params.R + ' 次）…');
      ui.setStatus('正在重建零模型…');
      setTimeout(() => {
        try {
          S.res = NSTC.compute(table, grp, { R: Number(S.params.R), seed: 20261124 });
          paintGroups();
          paint();
        } catch (err) {
          console.error(err);
          ui.setStatus('');
          ui.setChips('');
          ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
          Tools.toast(err.message, true);
        }
      }, 40);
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
    try {
      /* 并列看两幅；只看一幅时按 0.6 倍宽出图，否则一个箱会被拉得太散 */
      const w = S.panel === 'both' ? S.style.width : Math.round(S.style.width * 0.6);
      ui.setPlot(NSTC.fig(r, Object.assign({}, S.style, {
        panel: S.panel, width: w, colors: S.style.colors, stars: S.style.stars,
      })));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const kwChip = r.kw.p < 0.001 ? '<0.001' : r.kw.p.toFixed(3);
    ui.setChips('<span class="chip ok">OTU <b>' + r.nF + '</b></span>'
      + '<span class="chip">样本 <b>' + r.nS + '</b></span>'
      + '<span class="chip">分组 <b>' + r.levels.length + '</b></span>'
      + '<span class="chip">样本对 <b>' + r.pairs + '</b></span>'
      + '<span class="chip">零模型 <b>' + r.R + '</b> 次</span>'
      + '<span class="chip ' + (r.kw.p < 0.05 ? 'ok' : 'warn') + '">KW p <b>' + kwChip + '</b></span>');
    const parts = [];
    parts.push(r.groups.map((g) => g.name + ' NST=' + g.nst.toFixed(3) + ' / MST=' + g.mst.toFixed(3)).join('；'));
    if (r.post.length) {
      parts.push('两两比较（Wilcoxon + BH）：' + r.post.map((p) => p.a + ' vs ' + p.b + ' ' + p.label
        + '(' + (p.q == null ? p.p : p.q).toFixed(3) + ')').join('，'));
    }
    if (r.reduced) parts.push('数据较大，零模型已从 ' + r.Rasked + ' 次降到 ' + r.R + ' 次');
    if (r.missing.length) parts.push(r.missing.length + ' 个样本在分组表里找不到，已剔除');
    ui.setStatus(parts.join('；'));
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#ns-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#ns-msg').innerHTML = '已载入数据一（OTU 表）<b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length - 1) + ' 列。';
    renderGrid();
  }
  function setT2(rows, label) {
    S.t2 = rows;
    const nameEl = view.querySelector('#ns-name');
    if (nameEl) nameEl.value = label;
    const g = NSTC.parseGroups(rows);
    view.querySelector('#ns-msg').innerHTML = '已载入数据二 <b>' + TK.esc(label) + '</b>：'
      + Object.keys(g.map).length + ' 个样本 / ' + g.list.length + ' 个分组（'
      + TK.esc(g.list.join('、')) + '）。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/nst/demo_data.json')).json();
      const ab = [['ID'].concat(d.samples)].concat(d.otus.map((o, i) => [o].concat(d.mat[i])));
      const gp = [['name', 'treatment']].concat(d.groups);
      S.demo = { ab: ab, gp: gp };
      setT1(ab, '示例丰度表（30 OTU × 20 样本）');
      setT2(gp, '示例分组（Control 7 / Treat 8 / Treat1 5）');
      S.tab = '1';
      renderGrid();
      view.querySelector('#ns-name').value = '示例数据（30 OTU × 20 样本，3 组）';
      view.querySelector('#ns-msg').innerHTML = '示例数据：<b>30</b> 个 OTU × <b>20</b> 个样本，'
        + 'Control 7 / Treat 8 / Treat1 5。换自己的数据可以点「选择文件」或直接拖进来。';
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
      if (nCol <= 3) { setT2(rows, file.name); S.tab = '2'; }
      else { setT1(rows, file.name); S.tab = '1'; }
      renderGrid();
      if (S.t1 && S.t2) run();
      else Tools.toast(nCol <= 3 ? '已载入分组表，再传丰度表' : '已载入丰度表，再传分组表');
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#ns-pick').addEventListener('click', () => view.querySelector('#nst-drop').click());
  view.querySelector('#ns-demo').addEventListener('click', loadDemo);
  view.querySelector('#ns-run').addEventListener('click', run);
  view.querySelector('#ns-t1').addEventListener('click', () => { S.tab = '1'; renderGrid(); });
  view.querySelector('#ns-t2').addEventListener('click', () => { S.tab = '2'; renderGrid(); });
  view.querySelector('#ns-clr').addEventListener('click', () => {
    if (S.tab === '1') S.t1 = null; else S.t2 = null;
    view.querySelector('#ns-msg').textContent = '已清空' + (S.tab === '1' ? '数据一' : '数据二') + '。';
    renderGrid();
  });
  view.querySelector('#ns-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(NSTC.csvOf(S.res), 'nst_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#ns-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#ns-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  view.querySelector('#ns-figs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-panel]');
    if (!b) return;
    S.panel = b.dataset.panel;
    view.querySelectorAll('#ns-figs .tk-figbtn').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  /* 分组颜色：组名可能带点号，不走 data-bind */
  view.addEventListener('input', (e) => {
    const t = e.target;
    if (t && t.dataset && t.dataset.gcol) {
      S.style.colors[t.dataset.gcol] = t.value;
      paint();
    }
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ns-rand').addEventListener('click', () => {
    const list = groupList();
    if (!list.length) return;
    const off = 1 + Math.floor(Math.random() * (NSTC.COLORS.length - 1));
    S.style.colors = {};
    list.forEach((g, i) => { S.style.colors[g] = NSTC.COLORS[(i + off) % NSTC.COLORS.length]; });
    paintGroups();
    paint();
  });
  view.querySelector('#ns-reset').addEventListener('click', () => {
    S.style.colors = {};
    paintGroups();
    paint();
    Tools.toast('已恢复默认配色');
  });
  view.querySelector('#ns-preset').addEventListener('click', () => {
    const keep = S.style.colors;
    S.style = JSON.parse(JSON.stringify(PRESET));
    S.style.colors = keep;
    syncDom();
    if (S.res) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ns-save').addEventListener('click', () => {
    try {
      const keep = JSON.parse(JSON.stringify(S.style));
      keep.colors = {};
      localStorage.setItem('kunai.nst.style', JSON.stringify(keep));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
    });
    view.querySelectorAll('[data-for]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.for);
      el.textContent = v == null ? '' : v;
    });
    const b = view.querySelector('#ns-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
    paintGroups();
  }
  Tools.dropzone(view.querySelector('#nst-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'params.R') { if (S.t1 && S.t2) run(); return; }
    paint();
  });

  ui.onExport(() => 'nst_' + Tools.stamp());

  (async function init() {
    paintGroups();
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.nst.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved, { colors: Object.assign({}, S.style.colors, saved.colors || {}) });
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
