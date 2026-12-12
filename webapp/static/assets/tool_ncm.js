/* Sloan 中性群落模型（NCM）页面（微生物生信 → 群落模型）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，
 * 「图形设置」下按原卡片分组：图表设置 / 标题设置 / 坐标轴设置 / 标签设置 / 图形大小。
 * 这张卡没有统计参数（只有一张丰度表），预处理口径固定在方法学说明里。
 */
Pages.tool_ncm = function (view, it) {
  const S = {
    t1: null, res: null, tab: '1', demo: null,
    params: { B: 1000 },
    style: {
      width: 640, height: 470, title: '', titleSize: 13, titleColor: '#1c2230', titleBold: false,
      font: 'Arial', axisSize: 9, axisTitleSize: 9, pointR: 2.2, lineW: 1.6,
      showBand: true, showStats: true, statSize: 8.5, grid: false, frameColor: '#333b47',
      legend: false, legendSize: 8,
      xlab: 'Mean Relative Abundance (log10)', ylab: 'Frequency of Occurrence',
      colors: { neutral: '#000000', above: '#29a6a6', below: '#b75555', line: '#0000ff', band: '#0000ff' },
    },
  };
  const ui = TK.shell(view, {
    title: it.name || 'Sloan 中性群落模型（NCM）',
    sub: '发生频率-相对丰度关系：随机过程解释了多少群落结构',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="nm-name">文件名</label>'
    + '<input id="nm-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="nm-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="nm-demo" style="flex:1">示例数据</button></div></div>'
    + '<div class="tk-drop" id="ncm-drop">把丰度表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">一张表就够：首列 OTU、首行样本名，'
    + '单元格是整数 read count</span></div>'
    + TK.field({
      key: 'params.B', label: 'Bootstrap 次数', type: 'select',
      tip: '重采样 OTU 拟合 m 的次数，用来给迁移率一个置信区间（默认 1000）。'
        + '只影响状态栏与结果表里的 m 区间，不影响图上的虚线——那两条是二项精确区间。'
        + 'OTU 上万时计算会慢，可以降到 200。',
      options: [{ v: 1000, t: '1000 次（默认）' }, { v: 500, t: '500 次' }, { v: 200, t: '200 次' }, { v: 0, t: '不做' }],
    }, S.params.B)
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="nm-dims" style="margin:0"></span></div>'
    + '<div id="nm-grid"></div>'
    + '<div class="tk-hint" id="nm-msg">一张丰度表即可：NCM 只用到每个 OTU 的平均相对丰度与检出频率。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="nm-run">上传</button>'
    + '<button class="btn sm" id="nm-csv">导出结果表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN_SEC = [0, 2];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN_SEC.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  function colorRow(key, label, tip) {
    return '<div class="tk-field"><label title="' + TK.esc(tip || '') + '">' + TK.esc(label) + '</label>'
      + '<input type="color" data-colo="' + key + '" value="' + (S.style.colors[key] || '#000000')
      + '" style="width:48px;height:22px;padding:1px;border:1px solid #dfe5f2;border-radius:4px;background:#fff"></div>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({
        key: 'style.pointR', label: '点大小', type: 'range', min: 1, max: 6, step: 0.2,
        tip: '每个点是一个 OTU。OTU 上千时点会叠成横排，可调小到 1.5 左右。',
      }, S.style.pointR)
      + TK.field({
        key: 'style.lineW', label: '曲线线宽', type: 'range', min: 0.8, max: 3, step: 0.1,
        tip: '中性模型拟合线的粗细；虚线（95% 区间）按它的 0.85 倍画。',
      }, S.style.lineW)
      + TK.field({
        key: 'style.showBand', label: '显示 95% 区间', type: 'switch',
        tip: '上下两条蓝色虚线：给定一个中性预测的检出率，抽 n 个样本时观测频率有 95% 落在这个范围内。'
          + '点在带外才判为显著偏离（绿 / 棕）。',
      }, S.style.showBand)
      + TK.field({
        key: 'style.grid', label: '网格线', type: 'switch',
        tip: '浅灰网格，只在需要读数时打开；投稿图一般不加。',
      }, S.style.grid)
      + '<div style="display:grid;grid-template-columns:1fr 1fr;gap:2px 10px;margin-top:2px">'
      + colorRow('neutral', '中性点', '落在 95% 区间内的 OTU（黑色）：与中性预测一致')
      + colorRow('above', '高于预测', '检出频率高于中性预测上界（绿色）：扩散/选择让它更常见')
      + colorRow('below', '低于预测', '检出频率低于中性预测下界（棕色）：受环境筛选或竞争限制')
      + colorRow('line', '拟合曲线', '中性模型的最适拟合线')
      + colorRow('band', '区间虚线', '95% 置信区间的两条虚线')
      + '</div>')
    + sec('标题设置',
      TK.field({
        key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题（与平台原图一致）',
      }, S.style.title)
      + TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        tip: '整张图的字体。投英文刊用 Arial / Times。',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="nm-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('坐标轴设置',
      TK.field({
        key: 'style.axisSize', label: '刻度字号', type: 'range', min: 6, max: 14, step: 0.5,
        tip: '坐标轴刻度数字的字号。',
      }, S.style.axisSize)
      + TK.field({
        key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 6, max: 16, step: 0.5,
        tip: '两条轴标题的字号；与刻度保持 1 号差比较协调。',
      }, S.style.axisTitleSize)
      + TK.field({
        key: 'style.xlab', label: 'X 轴标题', type: 'text',
        tip: '默认「Mean Relative Abundance (log10)」：横轴是平均相对丰度取 log10。'
          + '写成相对丰度原值时横轴含义会变，刻度数也要跟着改，不推荐。',
      }, S.style.xlab)
      + TK.field({
        key: 'style.ylab', label: 'Y 轴标题', type: 'text',
        tip: '默认「Frequency of Occurrence」：纵轴是该 OTU 被检出的样本比例（0–1）。',
      }, S.style.ylab)
      + TK.field({
        key: 'style.frameColor', label: '边框颜色', type: 'color',
        tip: '图框与刻度线的颜色；原图是深灰近黑。',
      }, S.style.frameColor))
    + sec('标签设置',
      TK.field({
        key: 'style.showStats', label: '显示 Rsqr/Nm', type: 'switch',
        tip: '左上角的拟合优度与 Nm 标注，平台原图就在这里。关掉可以换成自己的注释。',
      }, S.style.showStats)
      + TK.field({
        key: 'style.statSize', label: '标注字号', type: 'range', min: 6, max: 14, step: 0.5,
        tip: 'Rsqr / Nm 两行的字号。',
      }, S.style.statSize)
      + TK.field({
        key: 'style.legend', label: '显示图例', type: 'switch',
        tip: '原图没有图例（靠正文说明颜色）。要单独出图、或给非专业读者看时建议打开，放在右下角。',
      }, S.style.legend)
      + TK.field({
        key: 'style.legendSize', label: '图例字号', type: 'range', min: 5, max: 14, step: 0.5,
      }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="nm-preset">参数复原</button>'
    + '<button class="btn sm primary" id="nm-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：每个点是一个 OTU。横轴是它在全部样本中的平均相对丰度（取 log10），'
      + '纵轴是检出频率（出现该 OTU 的样本占比）。中性理论认为，群落组成若只受随机出生、死亡、'
      + '迁移和物种形成支配，那么「多常见」就该决定「多常被检出」——这条 S 形蓝线就是这个预测。</p>'
    + '<p><b>怎么算的</b>：设局部群落规模 N = 每样本总 reads 的均值，迁移率 m，'
      + '某 OTU 在源群落的相对丰度为 p，则它在局部群落中的丰度服从 Beta(Nmp, Nm(1−p))，'
      + '被检出（丰度超过 1/N）的概率为 f̂ = 1 − I<sub>1/N</sub>(Nmp, Nm(1−p))。'
      + 'm 用一维搜索最小化 Σ(f − f̂)²，R² = 1 − SSE/SST。'
      + '本数据（1188 个 OTU × 16 样本）算得 N ≈ 36426、m ≈ 0.547、Nm ≈ 19939、R² ≈ 0.725，'
      + '与平台原图的 Rsqr=0.725 / Nm=19938 一致。</p>'
    + '<p><b>两条虚线是什么</b>：95% 二项精确区间（Clopper–Pearson，n = 样本数）。'
      + '意思是：如果某 OTU 的真实检出概率就是 f̂，那么抽 n 个样本时观测到的频率有 95% 落在这两条线之间。'
      + '所以点落在虚线<b>外</b>，才说明它偏离中性预测（绿色高于、棕色低于）；落在带内是「样本量不足，'
      + '分不清」——不是「符合中性」。样本数越少，这条带越宽，能检出的偏离越少。</p>'
    + '<p><b>Nm 怎么读</b>：Nm = N × m，是元群落规模与迁移率的乘积，衡量迁移的整体强度。'
      + 'Nm 大 → 各局部群落的物种频率更接近源群落，中性程度高；Nm 小 → 局部过程（选择、竞争）'
      + '更能塑造组成。注意 Nm 与测序深度口径绑定：本工具用每样本总 reads 的均值，'
      + '若换用抽平后的深度，Nm 会按比例变化，结论要看趋势而不是绝对值。</p>'
    + '<p><b>R² 怎么读</b>：R² 高说明「频率-丰度」这条关系被中性模型解释得多，随机过程占比大；'
      + 'R² 低说明群落里有较多确定性过程（环境筛选、竞争）。但 R² 只描述这条曲线的拟合，'
      + '不等于「中性过程占 R² 比例」——近年有专门的方法（如 NST、βNTI）来拆分，本页不做。</p>'
    + '<p><b>m 的 bootstrap 区间</b>：状态栏与结果表里的 m 95% CI，是把 OTU 有放回重采样后重拟合 m 得到的，'
      + '反映迁移率估计本身的抽样波动；它与图上的虚线（二项区间）不是同一件事，别混用。</p>'
    + '<p><b>方法学出处</b>：Sloan 等 2006（中性模型与 Nm）；Burns 等 2016（该拟合与作图口径）；'
      + 'Clopper &amp; Pearson 1934（二项精确区间）。</p>'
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
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 8);
    const nRow = Math.min(rows.length - 1, 12);
    let h = '<div style="max-height:230px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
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
    const el = view.querySelector('#nm-grid');
    const dims = view.querySelector('#nm-dims');
    if (!el) return;
    if (dims) {
      dims.textContent = S.t1
        ? 'OTU 丰度表 · ' + (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length - 1) + ' 列'
        : '未载入';
    }
    el.innerHTML = gridOf(S.t1, 8);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入丰度表，或点「示例数据」', true); return; }
    try {
      const table = NCM.parseAbundance(S.t1);
      if (table.dropped && table.dropped.length) {
        Tools.toast('已跳过 ' + table.dropped.length + ' 个非数值列：' + table.dropped.slice(0, 3).join('、'));
      }
      S.res = NCM.compute(table, { B: Number(S.params.B) });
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
    try {
      ui.setPlot(NCM.fig(r, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    ui.setChips('<span class="chip ok">OTU <b>' + r.nOTU + '</b></span>'
      + '<span class="chip">样本 <b>' + r.n + '</b></span>'
      + '<span class="chip">N <b>' + Math.round(r.N) + '</b></span>'
      + '<span class="chip">m <b>' + r.m.toFixed(3) + '</b></span>'
      + '<span class="chip">Nm <b>' + Math.round(r.Nm) + '</b></span>'
      + '<span class="chip ' + (r.r2 >= 0.5 ? 'ok' : 'warn') + '">R² <b>' + r.r2.toFixed(3) + '</b></span>'
      + '<span class="chip">高于 <b>' + r.nAbove + '</b> / 低于 <b>' + r.nBelow + '</b></span>');
    const parts = [];
    parts.push(r.bootNote ? r.bootNote
      : r.B > 0
        ? 'm 的 95% CI = ' + r.mLo.toFixed(3) + '–' + r.mHi.toFixed(3) + '（OTU 重采样 ' + r.B + ' 次）'
        : '未做 bootstrap，m 无区间');
    parts.push('虚线 = 二项精确区间（n = ' + r.n + '），带外 ' + (r.nAbove + r.nBelow) + ' 个 OTU 偏离中性');
    if (r.zero) parts.push(r.zero + ' 个全零 OTU 已剔除');
    if (r.droppedSamples.length) parts.push(r.droppedSamples.length + ' 个总 reads 为 0 的样本已剔除');
    ui.setStatus(parts.join('；'));
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#nm-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#nm-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length - 1) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/ncm/demo_data.json')).json();
      const rows = [['ID'].concat(d.samples)].concat(d.otus.map((o, i) => [o].concat(d.mat[i])));
      S.demo = rows;
      setT1(rows, '示例丰度表（1188 OTU × 16 样本）');
      view.querySelector('#nm-msg').innerHTML = '示例数据：<b>1188</b> 个 OTU × <b>16</b> 个样本，'
        + '与平台原图同一份表（Rsqr=0.725 / Nm=19938 可对上）。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      if (rows[0].length < 3) throw new Error('这看起来是两列的分组表；NCM 只要一张 OTU 丰度表（首行样本名、首列 OTU）');
      setT1(rows, file.name);
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#nm-pick').addEventListener('click', () => view.querySelector('#ncm-drop').click());
  view.querySelector('#nm-demo').addEventListener('click', loadDemo);
  view.querySelector('#nm-run').addEventListener('click', run);
  view.querySelector('#nm-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(NCM.csvOf(S.res), 'ncm_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#nm-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#nm-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  view.addEventListener('input', (e) => {
    const t = e.target;
    if (t && t.dataset && t.dataset.colo) {
      S.style.colors[t.dataset.colo] = t.value;
      paint();
    }
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#nm-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.res) paint();
    Tools.toast('已复原默认参数（含配色）');
  });
  view.querySelector('#nm-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.ncm.style', JSON.stringify(S.style));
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
    view.querySelectorAll('[data-colo]').forEach((el) => {
      const v = S.style.colors[el.dataset.colo];
      if (v) el.value = v;
    });
    const b = view.querySelector('#nm-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }
  Tools.dropzone(view.querySelector('#ncm-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'params.B') { if (S.t1) run(); return; }
    paint();
  });

  ui.onExport(() => 'ncm_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.ncm.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved, { colors: Object.assign({}, S.style.colors, saved.colors || {}) });
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
