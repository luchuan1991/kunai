/* 样本分布甜甜圈（页面版）
 *
 * 三页签：上传数据 / 图形设置 / 说明（与原平台一致）。
 * 图形设置分五区：图形颜色 / 图表设置 / 标题设置 / 图例设置 / 图形大小。
 */
Pages.tool_sampledonut = function (view, it) {
  const S = {
    rows: null, model: null,
    style: Object.assign({}, SD.DEFAULT_STYLE, { catColors: {}, palette: SD.PALETTE.slice() }),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '外环是本组构成，内环是总体构成；最下一行是各特征×分组的卡方 P 值',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="sd-name">文件名</label>'
    + '<input id="sd-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="sd-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="sd-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-drop" id="sd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第一列分组，其余列表型特征，每行一个样本</span></div>'
    + '<div id="sd-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="sd-dmsg">空值与 NA 不计入构成。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="sd-run">上传并做图</button>'
    + '<button class="btn sm" id="sd-csv">导出统计表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('图形颜色',
      '<div class="tk-hint" style="margin:0 0 6px">同名类别在所有列中共用一种颜色；下面可以逐个改。</div>'
      + '<div id="sd-cats" style="max-height:260px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px;padding:6px"></div>'
      + '<div class="tk-row" style="margin:8px 0 0">'
      + '<button class="btn sm" id="sd-rand">随机配色</button>'
      + '<button class="btn sm" id="sd-creset">恢复默认配色</button></div>')
    + sec('图表设置',
      TK.field({ key: 'style.inner', label: '内环显示总体分布', type: 'switch',
        tip: '关掉只画外环，环会变粗、更容易看清细节。' }, S.style.inner)
      + TK.field({ key: 'style.ring', label: '环宽', type: 'range', min: 3, max: 16, step: 0.5 }, S.style.ring)
      + TK.field({ key: 'style.showP', label: '显示卡方 P 值', type: 'switch',
        tip: '每列做「该特征 × 分组」的列联表卡方检验；期望频数<5 的格子超过 20% 时标 †，'
          + '此时卡方近似不可靠，建议合并稀疏类别或改用 Fisher 精确检验。' }, S.style.showP)
      + TK.field({ key: 'style.colW', label: '单元格宽（0=自动）', type: 'number', num: true, step: 4, min: 0 }, S.style.colW)
      + TK.field({ key: 'style.rowH', label: '单元格高', type: 'range', min: 48, max: 160, step: 2 }, S.style.rowH))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '主标题', type: 'text', ph: '留空则不画' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 26, step: 1 }, S.style.titleSize))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽（0=跟随容器）', type: 'number', num: true, step: 20, min: 0 }, S.style.width))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="sd-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="sd-psave">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图在做什么</b>：把临床样本的表型特征汇总成甜甜圈矩阵。'
    + '行是分组（如分子亚型 Cluster），列是特征（性别、分级、分期…），'
    + '每个格子的<b>外环</b>是该组内的类别构成，<b>内环</b>是全体样本的总体构成（半透明）。</p>'
    + '<p><b>怎么读</b>：两环形状越接近，说明这一组的构成越接近总体；'
    + '某一色块在一组里明显变宽，就是该组在这个特征上偏离总体。'
    + '最下一行 <code>chisq.test</code> 是「该特征 × 分组」列联表的卡方检验 P 值，'
    + 'P 越小说明这个特征在组间分布差异越大。</p>'
    + '<p><b>三个必须注意的统计问题</b>：①卡方要求期望频数 ≥5，'
    + '期望频数<5 的格子超过 20% 时近似不可靠，图中标 †，此时应合并稀疏类别或改用 Fisher 精确检验；'
    + '②多列同时检验没有做多重比较校正，8 个特征里出现一个 P=0.03 并不稀奇；'
    + '③卡方只告诉你「分布不同」，不告诉你「哪一类更多」——要看具体色块的比例。'
    + '本例 M.Stage 的 P=0.699 且 80% 的格子是 unknow，这个 P 值几乎没有信息量。</p>'
    + '<p><b>颜色</b>：同名类别（如 unknow）在所有列中共用一种颜色，'
    + '所以横向扫一眼就能看出「这组 unknow 特别多」。'
    + '颜色可在「图形设置 → 图形颜色」里逐个改，参数保存后下次打开仍生效。</p>'
    + '<p><b>输入要求</b>：第一列分组变量，其余列为表型特征；每行一个样本，单元格填类别标签；'
    + '支持 xlsx / xls / csv / txt，可拖拽或点击上传。空值与 NA 不计入构成，'
    + '但会影响该列的分母——所以同一列各组的 n 可能不同。</p>'
    + '<p><b>什么时候别用这张图</b>：特征是连续变量（年龄、指标值）时应该先离散化，'
    + '否则每个取值都成一个类别、环会碎成一片；类别数超过 8 个时颜色也分不清，'
    + '建议先把稀有类别合并成 Other。</p>'
    + '<p><b>方法学出处</b>：Pearson K. On the criterion that a given system of deviations… '
    + '<i>Philosophical Magazine</i> 1900;50:157–75（卡方检验）；'
    + 'Cochran WG. The χ² test of goodness of fit. <i>Ann Math Stat</i> 1952;23:315–45'
    + '（期望频数 ≥5 的经验准则）。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = '';
    i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function renderGrid() {
    const el = view.querySelector('#sd-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。点「示例数据」或把表拖进来。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 6);
    let h = '<div style="max-height:230px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (_, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('')
      + '</tr><tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + (t[0] || []).slice(0, nCol).map((x) => cellTd(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 15).forEach((r, i) => {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 2) + '</th>'
        + Array.from({ length: nCol }, (_, j) => cellTd(r[j], false, false)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 ' + Math.min(14, t.length - 1) + ' 行 × 前 ' + nCol + ' 列。</div>';
  }

  /* ---------------- 每个类别一个色块 ---------------- */
  function renderCatList() {
    const box = view.querySelector('#sd-cats');
    if (!box) return;
    const m = S.model;
    if (!m) { box.innerHTML = '<div class="tk-hint">载入数据后这里会列出所有类别。</div>'; return; }
    box.innerHTML = m.global.map((c) => {
      const col = SD.colorOf(c, m, S.style);
      return '<div style="display:flex;align-items:center;gap:8px;padding:3px 2px">'
        + '<input type="color" data-cat="' + TK.esc(c) + '" value="' + col
        + '" style="width:26px;height:20px;border:none;background:none;padding:0;cursor:pointer">'
        + '<span style="font-size:12px;color:#4a5262">' + TK.esc(c) + '</span></div>';
    }).join('');
    box.querySelectorAll('input[data-cat]').forEach((inp) => {
      inp.addEventListener('input', () => {
        S.style.catColors[inp.dataset.cat] = inp.value;
        paint();
      });
    });
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.model = SD.parse(S.rows);
      paint();
      renderCatList();
      const el = view.querySelector('#sd-dmsg');
      if (el) {
        el.innerHTML = '<b>' + S.model.n + ' 例</b>，' + S.model.groups.length + ' 组 × '
          + S.model.feats.length + ' 个特征，' + S.model.global.length + ' 个类别。';
      }
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  /* 首屏量到的宽度可能还是侧栏未收起时的值，隔一帧再校一次，避免整图被缩小 */
  let refitPending = false;
  function refitLater() {
    if (refitPending) return;
    refitPending = true;
    requestAnimationFrame(() => {
      refitPending = false;
      const host = view.querySelector('#tk-plot');
      const w = Math.floor(host ? host.clientWidth : 0);
      if (w < 320 || Number(S.style.width) <= 0) return;
      if (Math.abs(w - S.style.width) < 12) return;
      S.style.width = w;
      if (S.model) paint();
    });
  }

  function paint() {
    const m = S.model;
    if (!m) return;
    const host = view.querySelector('#tk-plot');
    const w = Math.floor(host ? host.clientWidth : 0);
    if (Number(S.style.width) <= 0 && w > 320) S.style.width = w;
    refitLater();
    const r = SD.render(m, S.style);
    ui.setPlot(r.svg);
    const weak = m.feats.filter((j, k) => m.tests[k].smallRatio > 0.2);
    ui.setChips('<span class="chip ok">样本 <b>' + m.n + '</b></span>'
      + '<span class="chip">分组 <b>' + m.groups.length + '</b></span>'
      + '<span class="chip">特征 <b>' + m.feats.length + '</b></span>'
      + '<span class="chip">类别 <b>' + m.global.length + '</b></span>'
      + (weak.length ? '<span class="chip">稀疏列 <b>' + weak.length + '</b></span>' : ''));
    const sig = m.feats.map((j, k) => m.head[j] + ' ' + SD.fmtP(m.tests[k].p)).join('、');
    ui.setStatus('卡方检验：' + sig
      + (weak.length ? '；' + weak.map((j) => m.head[j]).join('、')
        + ' 的期望频数<5 超过 20%（†），P 值仅供参考' : '')
      + '；未做多重比较校正');
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 3) throw new Error('至少要 3 行（含表头）');
    S.rows = rows;
    const nameEl = view.querySelector('#sd-name');
    if (nameEl) nameEl.value = label;
    const el = view.querySelector('#sd-dmsg');
    if (el) el.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行，'
      + Math.max(0, (rows[0] || []).length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/sampledonut/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（365 例 × 3 组 × 8 个特征）');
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
  view.querySelector('#sd-pick').addEventListener('click', () => view.querySelector('#sd-drop').click());
  view.querySelector('#sd-demo').addEventListener('click', loadDemo);
  view.querySelector('#sd-run').addEventListener('click', run);
  view.querySelector('#sd-csv').addEventListener('click', () => {
    if (!S.model) { Tools.toast('先做图', true); return; }
    Tools.download(SD.toCsv(S.model), 'sample_composition_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#sd-rand').addEventListener('click', () => {
    /* 打乱调色板并清掉逐类覆盖，保证不会有相邻类别同色 */
    const pal = SD.PALETTE.slice();
    for (let i = pal.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      const t = pal[i]; pal[i] = pal[j]; pal[j] = t;
    }
    S.style.palette = pal;
    S.style.catColors = {};
    paint();
    renderCatList();
  });
  view.querySelector('#sd-creset').addEventListener('click', () => {
    S.style.palette = SD.PALETTE.slice();
    S.style.catColors = {};
    paint();
    renderCatList();
    Tools.toast('已恢复默认配色');
  });
  view.querySelector('#sd-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, SD.DEFAULT_STYLE, { catColors: {}, palette: SD.PALETTE.slice() });
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    paint();
    renderCatList();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#sd-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.sampledonut', JSON.stringify({ style: S.style }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  Tools.dropzone(view.querySelector('#sd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => { paint(); });

  ui.onExport(() => 'sample_donut_' + Tools.stamp());

  (async function init() {
    renderGrid();
    renderCatList();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.sampledonut') || 'null');
      if (saved && saved.style) {
        S.style = Object.assign(S.style, saved.style);
        if (!S.style.catColors) S.style.catColors = {};
        if (Array.isArray(saved.style.palette)) S.style.palette = saved.style.palette;
        view.querySelectorAll('[data-bind]').forEach((el) => {
          const v = TK.getPath(S, el.dataset.bind);
          if (el.type === 'checkbox') el.checked = !!v;
          else if (v != null) el.value = v;
        });
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
