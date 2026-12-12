/* 关联桑基图（跨组学相关）页面
 *
 * 两张表达矩阵 → 交叉相关 → 过 |r| / p 门槛的配对画成两列通量图。
 * 右侧四页签：参数选择 / 上传数据 / 图形设置 / 说明。
 */
Pages.tool_corsankey = function (view, it) {
  const S = {
    t1: null, t2: null, name1: '', name2: '', res: null, active: 1,
    params: { method: 'pearson', rCut: 0.8, pCut: 0.05 },
    style: Object.assign({}, SK.DEFAULT_STYLE),
  };
  S.style.nodeColors = SK.DEFAULT_STYLE.nodeColors.slice();

  const ui = TK.shell(view, {
    title: it.name,
    sub: '两张表达矩阵交叉求相关：过阈值的配对画成两列通量带，带越宽相关越强',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.method', label: '关联算法', type: 'select',
      tip: 'Pearson 量线性相关；Spearman 用秩次、抗离群。样本少时两者结果可能差很多，建议都跑一遍。',
      options: [{ v: 'pearson', t: 'pearson' }, { v: 'spearman', t: 'spearman' }],
    }, S.params.method)
    + TK.field({
      key: 'params.rCut', label: '相关性 R 值阈值', type: 'number', num: true, step: 0.05, min: 0, max: 1,
      tip: '只画 |r| 不小于它的配对。默认 0.8；调低会让连线成倍增加、图变糊。',
    }, S.params.rCut)
    + TK.field({
      key: 'params.pCut', label: 'P 值阈值', type: 'number', num: true, step: 0.01, min: 0, max: 1,
      tip: '相关系数的显著性门槛，t 分布双尾（df = 样本数 − 2）。',
    }, S.params.pCut)
    + '<div class="tk-note" id="sk-hint"></div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="sk-next">下一步</button></div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="sk-name">文件名</label>'
    + '<input id="sk-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="sk-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="sk-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-hint" style="margin-bottom:4px">当前编辑哪个文件（点一下切换）：</div>'
    + '<div class="tk-row" id="sk-slots" style="gap:6px;margin-bottom:8px">'
    + '<button class="btn sm primary" data-slot="1" style="flex:1">数据一（左）</button>'
    + '<button class="btn sm" data-slot="2" style="flex:1">数据二（右）</button></div>'
    + '<div class="tk-drop" id="sk-drop">把当前槽位的表达矩阵拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">物质名 + 至少 5 个样本列</span></div>'
    + '<div id="sk-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="sk-msg">两个文件的样本列必须同名同数；物质名各自独立即可。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="sk-run">上传</button>'
    + '<button class="btn sm" id="sk-csv">导出配对表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图形颜色',
      TK.field({ key: 'style.posColor', label: '正相关（红）', type: 'color' }, S.style.posColor)
      + TK.field({ key: 'style.negColor', label: '负相关（蓝）', type: 'color' }, S.style.negColor)
      + TK.field({ key: 'style.linkAlpha', label: '连线透明度', type: 'range', min: 0.1, max: 1, step: 0.02 }, S.style.linkAlpha)
      + TK.field({ key: 'style.border', label: '节点描边色', type: 'color' }, S.style.border))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + sec('标签设置',
      TK.field({ key: 'style.showLabel', label: '显示节点名', type: 'switch' }, S.style.showLabel)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 4, max: 14, step: 0.2 }, S.style.labelSize)
      + TK.field({
        key: 'style.order', label: '节点排序', type: 'select',
        tip: 'weight：按连线强度之和从大到小，交叉最少；name：按名称自然序，便于对照表格；'
          + 'origin：按原始行序。',
        options: [{ v: 'weight', t: '按权重（默认）' }, { v: 'name', t: '按名称' }, { v: 'origin', t: '按原始顺序' }],
      }, S.style.order)
      + TK.field({ key: 'style.nodeW', label: '节点宽度', type: 'range', min: 8, max: 80, step: 2 }, S.style.nodeW)
      + TK.field({ key: 'style.nodeGap', label: '节点间距', type: 'range', min: 0, max: 20, step: 1 }, S.style.nodeGap))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 300 }, S.style.height)
      + TK.field({ key: 'style.minNodeH', label: '节点最小高度', type: 'range', min: 8, max: 40, step: 1 }, S.style.minNodeH))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="sk-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="sk-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b><br>左侧是组学 1 的若干物质，右侧是组学 2 的若干物质；'
    + '中间每条带子代表一对「相关达标」的物质。带子越宽，|r| 越大；红色为正相关、蓝色为负相关。'
    + '没出现在图上的物质，说明它没有任何一条关联达到阈值。</p>'
    + '<p><b>节点高度怎么来的</b><br>每个节点先给一个最小高度（保证名字放得下），'
    + '剩下的高度按「该节点所有 |r| 之和」分配。所以连得多、连得强的节点更高——'
    + '截图里左侧那个特别高的块，就是与 13 个蛋白都强相关的那个代谢物。</p>'
    + '<p><b>怎么读</b><br>顺着一条带子往两边看，就知道是哪个代谢物和哪个蛋白相关、方向如何。'
    + '同一节点上多条带子的堆叠顺序按对面节点的位置排，交叉越少说明结构越清晰。'
    + '悬停任一带子可看 r 与 p。</p>'
    + '<p><b>为什么默认用 Pearson 而教程常写 Spearman</b><br>'
    + 'Pearson 量线性关系、对离群敏感；Spearman 对秩次求相关、抗离群。'
    + '两种都算一遍再比较是稳妥做法：结论只在一种方法下成立时，正文要说明。'
    + '本例 Pearson 有 20 条、Spearman 只有 9 条，说明部分关联靠少数样本的极端值撑着。</p>'
    + '<p><b>三条限制</b><br>'
    + '① 没有做多重比较校正：50 × 50 = 2500 次检验，按 p<0.05 期望就有 ~125 个假阳性，'
    + '默认 R≥0.8 会挡掉大部分，但正文仍应说明；'
    + '② 12 个样本上 |r|≥0.8 才 p<0.05，样本越少门槛越高，别把「没画出来」当成「不相关」；'
    + '③ 相关不是因果，也不是通路关系，图中位置不代表任何通路顺序。</p>'
    + '<p><b>示例数据</b><br>Meta1–50 与 Prot1–50、12 个共同样本；pearson、R≥0.8、p<0.05 得 20 条'
    + '（11 正 / 9 负），涉及左侧 8 个、右侧 17 个物质。</p>'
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
    const el = view.querySelector('#sk-grid');
    if (!el) return;
    const t = S.active === 1 ? S.t1 : S.t2;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">数据' + (S.active === 1 ? '一' : '二')
        + ' 还没有内容。点「选择文件」，或点「示例数据」一次载入两张。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 5);
    let h = '<div style="max-height:196px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (_, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('')
      + '</tr><tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + (t[0] || []).slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 14).forEach((r, i) => {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 2) + '</th>'
        + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j > 0)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '数据' + (S.active === 1 ? '一' : '二') + '：' + (t.length - 1) + ' 行 × '
      + Math.max(0, (t[0] || []).length - 1) + ' 个样本；只预览前 5 列、前 13 行。</div>';
  }

  function setActive(slot) {
    S.active = slot;
    view.querySelectorAll('#sk-slots [data-slot]').forEach((b) => {
      b.classList.toggle('primary', +b.dataset.slot === slot);
    });
    const nameEl = view.querySelector('#sk-name');
    if (nameEl) nameEl.value = (slot === 1 ? S.name1 : S.name2) || '';
    renderGrid();
    const msg = view.querySelector('#sk-msg');
    if (msg && (slot === 1 ? S.t1 : S.t2)) {
      msg.innerHTML = '当前槽位：<b>数据' + (slot === 1 ? '一（左）' : '二（右）') + '</b>。'
        + '两个文件的样本列必须同名同数；物质名不要求一致。';
    }
  }

  /* ---------------- 计算与出图 ---------------- */
  function paint(secs) {
    if (!S.res) return;
    ui.setPlot(SK.render(S.res, Object.assign({}, S.style)));

    ui.setChips('<span class="chip">关联 <b>' + S.res.n + '</b></span>'
      + '<span class="chip">' + S.res.method + ' <b>|r|≥' + S.res.rCut + '</b></span>'
      + '<span class="chip ok">正 <b>' + S.res.nPos + '</b></span>'
      + '<span class="chip">负 <b>' + S.res.nNeg + '</b></span>'
      + '<span class="chip">左 <b>' + S.res.nLeft + '</b></span>'
      + '<span class="chip">右 <b>' + S.res.nRight + '</b></span>');

    ui.setStatus('共 ' + S.res.n + ' 条关联（' + S.res.method + '，|r| ≥ ' + S.res.rCut
      + '，p < ' + S.res.pCut + '）；左 ' + S.res.nLeft + ' 个、右 ' + S.res.nRight + ' 个物质；'
      + '正相关 ' + S.res.nPos + ' 条、负相关 ' + S.res.nNeg + ' 条'
      + (S.res.totalPairs ? '；共检视 ' + S.res.totalPairs.toLocaleString() + ' 对' : '')
      + (secs != null ? '；用时 ' + secs + 's' : ''));
  }

  let timer = null;
  function run(immediate) {
    if (timer) { clearTimeout(timer); timer = null; }
    const go = () => {
      if (!S.t1 || !S.t2) {
        Tools.toast('两张表都要载入：数据一（左）与数据二（右）', true);
        return;
      }
      const t0 = (typeof performance !== 'undefined' ? performance.now() : Date.now());
      try {
        const a = SK.parseWide(S.t1, '数据一');
        const b = SK.parseWide(S.t2, '数据二');
        const bb = SK.alignSamples(a, b);
        const links = SK.scan(a, bb, S.params);
        S.res = SK.build(links, Object.assign({}, S.params, { order: S.style.order }));
        S.res.totalPairs = a.n * bb.n;
        S.res.nSamples = a.samples.length;
        const secs = (((typeof performance !== 'undefined' ? performance.now() : Date.now()) - t0) / 1000).toFixed(2);
        paint(secs);
        const hint = view.querySelector('#sk-hint');
        if (hint) {
          hint.innerHTML = '共检视 <b>' + (a.n * bb.n).toLocaleString() + '</b> 对（'
            + a.n + ' × ' + bb.n + '），过门槛 <b>' + links.length + '</b> 条；'
            + '带子越宽 |r| 越大，红色正相关、蓝色负相关。';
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
    if (immediate === false) timer = setTimeout(go, 220);
    else go();
  }

  function setSlot(slot, rows, name) {
    if (slot === 1) { S.t1 = rows; S.name1 = name; } else { S.t2 = rows; S.name2 = name; }
    setActive(slot);
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/corsankey/demo_data.json', { cache: 'no-store' })).text();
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
  view.querySelector('#sk-slots').addEventListener('click', (e) => {
    const b = e.target.closest('[data-slot]');
    if (b) setActive(+b.dataset.slot);
  });
  view.querySelector('#sk-pick').addEventListener('click', () => view.querySelector('#sk-drop').click());
  view.querySelector('#sk-demo').addEventListener('click', loadDemo);
  view.querySelector('#sk-run').addEventListener('click', () => run(true));
  view.querySelector('#sk-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先出图', true); return; }
    Tools.download(SK.toCsv(S.res), '关联桑基配对_' + Tools.stamp() + '.csv', 'text/csv');
  });
  view.querySelector('#sk-next').addEventListener('click', () => {
    const tab = Array.from(view.querySelectorAll('.tk-tab')).find((t) => /上传数据/.test(t.textContent));
    if (tab) tab.click();
  });

  view.querySelector('#sk-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, SK.DEFAULT_STYLE, { nodeColors: SK.DEFAULT_STYLE.nodeColors.slice() });
    S.params = { method: 'pearson', rCut: 0.8, pCut: 0.05 };
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    run(true);
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#sk-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.corsankey', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#sk-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (/^params\./.test(path)) { if (S.res || (S.t1 && S.t2)) run(false); return; }
    /* 排序方式变了要重排节点，得重建而不是重画 */
    if (path === 'style.order') { if (S.t1 && S.t2) run(true); return; }
    if (S.res) paint();
  });

  ui.onExport(() => '关联桑基图_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.corsankey') || 'null');
      if (saved) {
        if (saved.style) S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        if (!Array.isArray(S.style.nodeColors) || !S.style.nodeColors.length) {
          S.style.nodeColors = SK.DEFAULT_STYLE.nodeColors.slice();
        }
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
