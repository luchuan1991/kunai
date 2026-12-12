/* 关联九象限图（跨组学相关）页面
 *
 * 两张「物质 × 样本 + logFC」矩阵 → 交叉相关 → 过阈值的配对画进九象限。
 * 右侧四页签：参数选择 / 上传数据 / 图形设置 / 说明；舞台顶部可切图 / 表。
 */
Pages.tool_corquad = function (view, it) {
  const S = {
    t1: null, t2: null, name1: '', name2: '', res: null,
    active: 1, view: 'fig',
    params: { method: 'spearman', rCut: 0.8, pCut: 0.05, t1: 1, t2: 1 },
    style: Object.assign({}, CQ.DEFAULT_STYLE, { colors: Object.assign({}, CQ.COLORS) }),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '两张表达矩阵交叉求相关：过 |r| 与 p 门槛的物质对，按各自 logFC 落进九象限',
  });

  const stage = view.querySelector('.tk-stage');
  stage.insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="cq-views">'
    + '<button class="tk-figbtn on" data-cv="fig">九象限图</button>'
    + '<button class="tk-figbtn" data-cv="table">配对表</button></div>');

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.method', label: '关联算法', type: 'select',
      tip: 'Pearson 量线性相关（要求近似正态）；Spearman 用秩次、抗离群，是平台卡片默认。'
        + '样本数少（本例 12）时两者差别明显，建议都跑一遍看结论是否稳。',
      options: [{ v: 'spearman', t: 'spearman' }, { v: 'pearson', t: 'pearson' }],
    }, S.params.method)
    + TK.field({
      key: 'params.rCut', label: '相关性阈值', type: 'number', num: true, step: 0.05, min: 0, max: 1,
      tip: '只保留 |r| 不小于它的配对。默认 0.8；调低会成倍增加配对数量。',
    }, S.params.rCut)
    + TK.field({
      key: 'params.pCut', label: 'Pvalue', type: 'number', num: true, step: 0.01, min: 0, max: 1,
      tip: '相关系数的显著性门槛，按 t 分布双尾计算（df = 样本数 − 2）。',
    }, S.params.pCut)
    + TK.field({
      key: 'params.t1', label: 'logFC 阈值 1', type: 'number', num: true, step: 0.1, min: 0,
      tip: '横轴（组学 1）的差异倍数阈值，取正值。',
    }, S.params.t1)
    + TK.field({
      key: 'params.t2', label: 'logFC 阈值 2', type: 'number', num: true, step: 0.1, min: 0,
      tip: '纵轴（组学 2）的差异倍数阈值，取正值。可与阈值 1 不同。',
    }, S.params.t2)
    + '<div class="tk-note" id="cq-hint"></div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="cq-next">下一步</button></div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="cq-name">文件名</label>'
    + '<input id="cq-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="cq-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="cq-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-hint" style="margin-bottom:4px">当前编辑哪个文件（点一下切换）：</div>'
    + '<div class="tk-row" id="cq-slots" style="gap:6px;margin-bottom:8px">'
    + '<button class="btn sm primary" data-slot="1" style="flex:1">数据一（X）</button>'
    + '<button class="btn sm" data-slot="2" style="flex:1">数据二（Y）</button></div>'
    + '<div class="tk-drop" id="cq-drop">把当前槽位的表达矩阵拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">物质名 + 至少 5 个样本列 + 最后一列 logFC</span></div>'
    + '<div id="cq-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="cq-msg">两个文件的样本列必须同名同数；按物质名各自独立，无需同名。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="cq-run">上传</button>'
    + '<button class="btn sm" id="cq-csv">导出配对表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const colorFields = CQ.CLASSES.map((c) => TK.field({
    key: 'style.colors.' + c.id, label: c.label, type: 'color',
  }, S.style.colors[c.id])).join('');

  ui.pane('图形设置',
    sec('图形颜色', '<div style="margin-bottom:6px">' + colorFields + '</div>'
      + TK.field({ key: 'style.border', label: '边框颜色', type: 'color' }, S.style.border))
    + sec('图表设置',
      TK.field({ key: 'style.pointSize', label: '散点大小', type: 'range', min: 1, max: 8, step: 0.2 }, S.style.pointSize)
      + TK.field({ key: 'style.pointAlpha', label: '点透明度', type: 'range', min: 0.1, max: 1, step: 0.05 }, S.style.pointAlpha)
      + TK.field({
        key: 'style.maxPoints', label: '最多显示点数', type: 'number', num: true, step: 2000, min: 1000,
        tip: '配对过多时 SVG 会变得很大、拖动卡顿。超过上限按步长抽样显示，导出 CSV 仍是全量。',
      }, S.style.maxPoints)
      + TK.field({ key: 'style.rowCap', label: '配对表显示行数', type: 'number', num: true, step: 5, min: 5, max: 200 }, S.style.rowCap))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xTitle', label: 'X 轴标题', type: 'text', ph: '留空不显示' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text', ph: '留空不显示' }, S.style.yTitle)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.labelSize', label: '轴标题字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.labelSize))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendTitle', label: '图例标题', type: 'text', ph: '留空则不显示' }, S.style.legendTitle)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 340 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="cq-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="cq-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b><br>把组学 1 的每个物质与组学 2 的每个物质两两求相关（在共同样本上），'
    + '只留下 |r| 过阈值、p 也过门槛的配对；每个配对用两个物质的 logFC 定位：'
    + '横轴是组学 1 那个物质的 log2FC，纵轴是组学 2 那个物质的 log2FC。</p>'
    + '<p><b>所以图上一点 = 一对物质</b><br>同一个物质会与另一组学的很多物质配对，'
    + '它们的横坐标都一样（同一个 logFC），于是图上出现一条竖线；纵坐标一样的则出现横线。'
    + '这些「条纹」是笛卡尔积的必然结果，不是重复绘制。</p>'
    + '<p><b>五种类别</b><br>'
    + 'Opposite changes（Q1/Q9）：两边都差异且方向相反——常见于转录后调控、降解或翻译抑制；<br>'
    + 'Homodirectional changes（Q3/Q7）：两边都差异且同向——最可信的一类；<br>'
    + 'Substance 1 changes（Q4/Q6）：只有横轴（组学 1）超阈值；<br>'
    + 'Substance 2 changes（Q2/Q8）：只有纵轴（组学 2）超阈值；<br>'
    + 'None（Q5）：两边都不差异。</p>'
    + '<p><b>注意：原卡片的图例把 Substance 1 / 2 标反了</b><br>'
    + '它的蓝色点落在 Q2/Q8（横轴没超、纵轴超），这是「只有组学 2 变化」，但图例写的是 Substance 1。'
    + '本卡按语义纠正：蓝色 = Substance 2、绿色 = Substance 1，颜色位置与原来一致，只是标签改对。</p>'
    + '<p><b>相关是「跨样本」的</b><br>每组学各 6 个样本时，相关只在 12 个样本上算（两组样本合起来用）。'
    + '样本数少于 5 无法算，本卡会直接拦下。样本必须同名——列名不同名但顺序相同也不行，'
    + '请先统一表头。</p>'
    + '<p><b>三条限制</b><br>'
    + '① 相关不是因果，而且是「两个物质在样本间的同步变化」，不等于通路关系；'
    + '② 这里只按 r 和 p 筛，没有做多重比较校正——300 × 300 = 9 万次检验，'
    + '按 p<0.05 会有大量假阳性，真正严谨的做法是先算 p 再 BH 校正，或把 p 门槛压到 1e-4 量级；'
    + '③ 配对数量对阈值极敏感：本例 spearman 在 0.8 时 2775 对，0.9 时会掉一个量级。'
    + '正文应写明阈值，并说明未校正。</p>'
    + '<p><b>示例数据</b><br>RNA（Meta1–300）与蛋白（Prot1–300），12 个共同样本；'
    + 'spearman、|r|≥0.8、p<0.05 得 2775 对：反向 1099、同向 1156、仅组学 1 317、仅组学 2 132、'
    + '都不差异 71。换成 pearson 得 3662 对。</p>'
    + '</div>');

  /* ---------------- 预览 ---------------- */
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
    const el = view.querySelector('#cq-grid');
    if (!el) return;
    const t = S.active === 1 ? S.t1 : S.t2;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">数据' + (S.active === 1 ? '一' : '二')
        + ' 还没有内容。点「选择文件」，或点「示例数据」一次载入两张。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 6);
    let h = '<div style="max-height:200px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (_, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('')
      + '</tr><tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + (t[0] || []).slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 16).forEach((r, i) => {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 2) + '</th>'
        + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j > 0)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '数据' + (S.active === 1 ? '一' : '二') + '：' + (t.length - 1) + ' 行 × '
      + Math.max(0, (t[0] || []).length - 2) + ' 个样本；只预览前 6 列、前 15 行。</div>';
  }

  function setActive(slot) {
    S.active = slot;
    view.querySelectorAll('#cq-slots [data-slot]').forEach((b) => {
      b.classList.toggle('primary', +b.dataset.slot === slot);
    });
    const nameEl = view.querySelector('#cq-name');
    if (nameEl) nameEl.value = (slot === 1 ? S.name1 : S.name2) || '';
    renderGrid();
    const msg = view.querySelector('#cq-msg');
    if (msg && (slot === 1 ? S.t1 : S.t2)) {
      msg.innerHTML = '当前槽位：<b>数据' + (slot === 1 ? '一（X 轴）' : '二（Y 轴）') + '</b>。'
        + '两个文件的样本列必须同名同数；物质名不要求一致。';
    }
  }

  /* ---------------- 计算与出图 ---------------- */
  function paint(secs) {
    if (!S.res) return;
    const st = Object.assign({}, S.style, { colors: Object.assign({}, S.style.colors) });
    if (S.view === 'table') ui.setPlot(CQ.tableFig(S.res, st));
    else ui.setPlot(CQ.render(S.res, st));

    const c = S.res.counts;
    ui.setChips('<span class="chip">配对 <b>' + S.res.n + '</b></span>'
      + '<span class="chip">' + S.res.method + ' <b>|r|≥' + S.res.rCut + '</b></span>'
      + '<span class="chip ok">同向 <b>' + c.homo + '</b></span>'
      + '<span class="chip warn">反向 <b>' + c.opposite + '</b></span>'
      + '<span class="chip">仅组学1 <b>' + c.sub1 + '</b></span>'
      + '<span class="chip">仅组学2 <b>' + c.sub2 + '</b></span>'
      + '<span class="chip">无 <b>' + c.none + '</b></span>');

    ui.setStatus('共 ' + S.res.n + ' 对（' + S.res.method + '，|r| ≥ ' + S.res.rCut + '，p < ' + S.res.pCut
      + '）；象限 ' + S.res.byQ.map((v, i) => 'Q' + (i + 1) + ':' + v).join(' ')
      + '；样本 ' + (S.res.nSamples || '—') + ' 个'
      + (S.res.dropped1 || S.res.dropped2 ? '；丢弃行 ' + S.res.dropped1 + '/' + S.res.dropped2 : '')
      + (S.res.zero1 || S.res.zero2 ? '；全零行 ' + S.res.zero1 + '/' + S.res.zero2 + ' 已剔除' : '')
      + (S.res.n > (S.style.maxPoints || 20000) ? '；图中按步长抽样显示' : '')
      + (secs != null ? '；用时 ' + secs + 's' : ''));
  }

  let timer = null;
  function run(immediate) {
    if (timer) { clearTimeout(timer); timer = null; }
    const go = () => {
      if (!S.t1 || !S.t2) {
        Tools.toast('两张表都要载入：数据一（X）与数据二（Y）', true);
        return;
      }
      const t0 = (typeof performance !== 'undefined' ? performance.now() : Date.now());
      try {
        const a = CQ.parseWide(S.t1, '数据一');
        const b = CQ.parseWide(S.t2, '数据二');
        const bb = CQ.alignSamples(a, b);
        const pairs = CQ.scan(a, bb, S.params);
        S.res = CQ.analyze(pairs, Object.assign({}, S.params, {
          n1: a.n, n2: bb.n, nSamples: a.samples.length,
          dropped1: a.dropped, dropped2: bb.dropped, zero1: a.zeroRows, zero2: bb.zeroRows,
          totalPairs: a.n * bb.n,
        }));
        const secs = (((typeof performance !== 'undefined' ? performance.now() : Date.now()) - t0) / 1000).toFixed(2);
        paint(secs);
        const hint = view.querySelector('#cq-hint');
        if (hint) {
          hint.innerHTML = '共检视 <b>' + (a.n * bb.n).toLocaleString() + '</b> 个物质对（'
            + a.n + ' × ' + bb.n + '），其中 ' + S.res.n + ' 对过门槛；'
            + '阈值 ' + S.params.t1 + ' / ' + S.params.t2 + ' 用于分象限。';
        }
      } catch (err) {
        console.error(err);
        S.res = null;
        ui.setChips('');
        ui.setStatus('');
        ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
        Tools.toast(err.message, true);
      }
    };
    /* 阈值输入框每敲一下都会触发，扫描 9 万对虽快，也没必要连跑 */
    if (immediate === false) timer = setTimeout(go, 220);
    else go();
  }

  function setSlot(slot, rows, name) {
    if (slot === 1) { S.t1 = rows; S.name1 = name; } else { S.t2 = rows; S.name2 = name; }
    setActive(slot);
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/corquad/demo_data.json', { cache: 'no-store' })).text();
      const d = JSON.parse(txt);
      S.t1 = d.t1; S.name1 = 'demo_data.json#1';
      S.t2 = d.t2; S.name2 = 'demo_data.json#2';
      setActive(1);
      run(true);
    } catch (err) {
      Tools.toast('示例数据取不到：' + err.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || rows.length < 3) throw new Error('至少要有表头和两个物质');
      setSlot(S.active, rows, file.name);
      if (S.t1 && S.t2) run(true);
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#cq-slots').addEventListener('click', (e) => {
    const b = e.target.closest('[data-slot]');
    if (b) setActive(+b.dataset.slot);
  });
  view.querySelector('#cq-views').addEventListener('click', (e) => {
    const b = e.target.closest('[data-cv]');
    if (!b) return;
    S.view = b.dataset.cv;
    view.querySelectorAll('#cq-views [data-cv]').forEach((x) => x.classList.toggle('on', x === b));
    if (S.res) paint();
  });
  view.querySelector('#cq-pick').addEventListener('click', () => view.querySelector('#cq-drop').click());
  view.querySelector('#cq-demo').addEventListener('click', loadDemo);
  view.querySelector('#cq-run').addEventListener('click', () => run(true));
  view.querySelector('#cq-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先出图', true); return; }
    Tools.download(CQ.toCsv(S.res), '关联九象限配对_' + Tools.stamp() + '.csv', 'text/csv');
  });
  view.querySelector('#cq-next').addEventListener('click', () => {
    const tab = Array.from(view.querySelectorAll('.tk-tab')).find((t) => /上传数据/.test(t.textContent));
    if (tab) tab.click();
  });

  view.querySelector('#cq-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, CQ.DEFAULT_STYLE, { colors: Object.assign({}, CQ.COLORS) });
    S.params = { method: 'spearman', rCut: 0.8, pCut: 0.05, t1: 1, t2: 1 };
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    run(true);
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#cq-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.corquad', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#cq-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (/^params\./.test(path)) { if (S.res || (S.t1 && S.t2)) run(false); return; }
    if (S.res) paint();
  });

  ui.onExport(() => (S.view === 'table' ? '关联九象限配对表_' : '关联九象限图_') + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.corquad') || 'null');
      if (saved) {
        if (saved.style) S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        S.style.colors = Object.assign({}, CQ.COLORS, (saved.style && saved.style.colors) || {});
        view.querySelectorAll('[data-bind]').forEach((el) => {
          const v = TK.getPath(S, el.dataset.bind);
          if (el.type === 'checkbox') el.checked = !!v;
          else if (v != null) el.value = v;
          else el.value = '';
        });
      }
    } catch (e) { /* localStorage 不可用时忽略 */ }
    await loadDemo();
  })();
};
