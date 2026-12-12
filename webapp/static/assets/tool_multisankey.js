/* 多组关联桑基图页面
 *
 * 数据一 = 配对相关表（name1 / name2 / rvalue）；数据二 = 节点分组表（name / group）。
 * 节点按有向关系自动分层（3 列或多列），层内按分组聚堆，带宽 ∝ |r|，红正蓝负。
 */
Pages.tool_multisankey = function (view, it) {
  const S = {
    t1: null, t2: null, name1: '', name2: '', res: null, active: 1,
    edgeMeta: null, groupMeta: null,
    params: { minAbs: 0, dir: 'all' },
    style: Object.assign({}, MSK.DEFAULT_STYLE),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '一对一对的相关值 + 分组表：节点自动分层、按分组成色，带宽 ∝ |r|，红正蓝负',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.minAbs', label: '最小 |r| 显示阈值', type: 'number', num: true, step: 0.02, min: 0, max: 1,
      tip: '只画 |r| 不小于它的连线。默认 0（全画）；调到 0.2 以上图会立刻变干净，但也会漏掉真实存在的弱相关。',
    }, S.params.minAbs)
    + TK.field({
      key: 'params.dir', label: '连线方向', type: 'select',
      tip: '只看正相关或只看负相关，方便单独讲某一类机制。',
      options: [{ v: 'all', t: '正负都画（默认）' }, { v: 'pos', t: '仅正相关' }, { v: 'neg', t: '仅负相关' }],
    }, S.params.dir)
    + TK.field({
      key: 'style.order', label: '层内节点排序', type: 'select',
      tip: 'group：先按分组聚堆、组内按连线强度降序（默认，最像原图）；'
        + 'weight：全列按强度降序；name：按名称自然序；origin：按数据二里的原始行序。',
      options: [{ v: 'group', t: '按分组（默认）' }, { v: 'weight', t: '按连线强度' },
        { v: 'name', t: '按名称' }, { v: 'origin', t: '按原始行序' }],
    }, S.style.order)
    + '<div class="tk-note" id="msk-hint"></div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="msk-next">下一步</button></div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="msk-name">文件名</label>'
    + '<input id="msk-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="msk-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="msk-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-hint" style="margin-bottom:4px">当前编辑哪个文件（点一下切换）：</div>'
    + '<div class="tk-row" id="msk-slots" style="gap:6px;margin-bottom:8px">'
    + '<button class="btn sm primary" data-slot="1" style="flex:1">数据一（相关值）</button>'
    + '<button class="btn sm" data-slot="2" style="flex:1">数据二（分组）</button></div>'
    + '<div class="tk-drop" id="msk-drop">把当前槽位的文件拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">数据一：节点1 / 节点2 / R 值　·　数据二：节点名 / 分组名</span></div>'
    + '<div id="msk-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="msk-msg">两个文件的分组表必须覆盖数据一里出现的所有节点名，否则那些节点会被涂成灰色「未分组」。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="msk-run">上传</button>'
    + '<button class="btn sm" id="msk-csv">导出边表</button>'
    + '<button class="btn sm" id="msk-ncsv">导出节点表</button></div>');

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
      + TK.field({
        key: 'style.palette', label: '分组配色', type: 'select',
        tip: '每个分组一个颜色，按数据二里分组首次出现的顺序取色。节点色即分组色。',
        options: [{ v: 'mixed', t: '柔和多色（默认）' }, { v: 'cool', t: '冷调' }, { v: 'warm', t: '暖调' },
          { v: 'nature', t: '自然' }, { v: 'gray', t: '单色灰' }],
      }, S.style.palette)
      + TK.field({ key: 'style.border', label: '节点描边色', type: 'color' }, S.style.border))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + sec('标签设置',
      TK.field({ key: 'style.showLabel', label: '显示节点名', type: 'switch' }, S.style.showLabel)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 4, max: 12, step: 0.2 }, S.style.labelSize)
      + TK.field({ key: 'style.showLegend', label: '显示分组图例', type: 'switch',
        tip: '在画布底部列出「分组名（节点数）」及对应颜色。' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.nodeW', label: '节点宽度', type: 'range', min: 14, max: 110, step: 2 }, S.style.nodeW)
      + TK.field({ key: 'style.nodeGap', label: '节点间距', type: 'range', min: 0, max: 20, step: 1 }, S.style.nodeGap)
      + TK.field({ key: 'style.minNodeH', label: '节点最小高度', type: 'range', min: 8, max: 48, step: 1 }, S.style.minNodeH))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 260 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="msk-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="msk-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b><br>桑基图（Sankey / 能量分流图）用边的宽度表示流量。'
    + '这里没有人流也没有能量，而是把「一对一对的相关性」当成流量：每个节点是一个物质或指标，'
    + '一条连线是一对达到条件的关系，带宽 ∝ |r|，红色正相关、蓝色负相关。'
    + '节点颜色不是随机的，来自数据二的分组（比如 Control-enriched CAG / CAD-enriched CAG / 脂质类别 / 表型）。</p>'
    + '<p><b>列是怎么排出来的</b><br>不需要告诉工具谁是第一列。程序按「有向最长路径」自动分层：'
    + '没有任何上游的点落在第 1 列，其余各点取上游最大层 + 1。'
    + '所以物质 → 类别 → 表型这种链条会自然摊成三列；链条更长时自动变成四列、五列。'
    + '每列内部按分组聚堆，同一组同色挨在一起，一眼能看出「哪一组物质连向了哪儿」。</p>'
    + '<p><b>rvalue 填 0 的连线</b><br>按卡片说明，组别 B 里的物质若只与组别 C 相关，'
    + '仍需补一行它与组别 A 的相关性、R 填 0。这类 0 值参与分层判断（保证节点落在正确的列），'
    + '但不会画出可见的带子——因为它本身表示「不相干」。全部连线都是 0 的节点会被隐藏。</p>'
    + '<p><b>节点高度</b><br>先给一个最小高度保证名字放得下，剩余高度按「该点所有 |r| 之和」分配。'
    + '连得多、连得强的节点更高，所以图中那几个高块就是关联最密集的物质。</p>'
    + '<p><b>怎么读图</b><br>顺着一条带子往右看，就知道这个物质和哪一类指标相关、方向如何；'
    + '红色带子多说明该物质随病情指标升高，蓝色带子多说明反向。'
    + '悬停任一带子可看具体 r 值；「导出边表 / 节点表」可把分层、分组、强度导出来核对。</p>'
    + '<p><b>三条限制</b><br>'
    + '① 图里没有 p 值：这张卡吃的是别人算好的 r，显著性请在正文另附（或改用「关联桑基图」自己算 r 与 p）；'
    + '② 相关不等于因果，连线方向只表示层级先后，不是作用方向；'
    + '③ 列间距与带宽都是相对量，两张不同的图之间不能直接比宽度。</p>'
    + '<p><b>示例数据</b><br>9 个 CAG（分 Control-enriched / CAD-enriched 两组）、'
    + '14 个脂质 / 代谢类别（分 L、P 两组）、3 个 CAD 表型（Gensini、No. of SV、cTnI）；'
    + '72 对相关值（24 正 / 48 负），自动排成 3 列 26 个节点。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = '';
    i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (t, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(t) + '</td>';

  function renderGrid() {
    const el = view.querySelector('#msk-grid');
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
        + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j === 2)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '数据' + (S.active === 1 ? '一' : '二') + '：' + (t.length - 1) + ' 行 × '
      + Math.max(0, (t[0] || []).length) + ' 列；只预览前 5 列、前 13 行。</div>';
  }

  function setActive(slot) {
    S.active = slot;
    view.querySelectorAll('#msk-slots [data-slot]').forEach((b) => {
      b.classList.toggle('primary', +b.dataset.slot === slot);
    });
    const nameEl = view.querySelector('#msk-name');
    if (nameEl) nameEl.value = (slot === 1 ? S.name1 : S.name2) || '';
    renderGrid();
    const msg = view.querySelector('#msk-msg');
    if (msg && S.edgeMeta && S.groupMeta) {
      const miss = S.edgeMeta.nodes.filter((n) => !S.groupMeta.map.has(n));
      msg.innerHTML = miss.length
        ? '有 <b>' + miss.length + '</b> 个节点在数据二里找不到分组（会涂成灰色）：'
          + TK.esc(miss.slice(0, 4).join('、')) + (miss.length > 4 ? ' 等' : '')
        : '两个文件都对上了：数据一 ' + S.edgeMeta.n + ' 对、数据二 ' + S.groupMeta.n + ' 个节点分组。';
    }
  }

  /* ---------------- 计算与出图 ---------------- */
  function paint(secs) {
    if (!S.res) return;
    ui.setPlot(MSK.render(S.res, Object.assign({}, S.style)));

    ui.setChips('<span class="chip">' + S.res.nLayer + ' 列</span>'
      + '<span class="chip">节点 <b>' + S.res.nNode + '</b></span>'
      + '<span class="chip">连线 <b>' + S.res.nLink + '</b></span>'
      + '<span class="chip ok">正 <b>' + S.res.nPos + '</b></span>'
      + '<span class="chip">负 <b>' + S.res.nNeg + '</b></span>'
      + '<span class="chip">分组 <b>' + S.res.groups.length + '</b></span>');

    const colTxt = S.res.cols.map((c, i) => '第' + (i + 1) + '列 ' + c.length + ' 个').join('｜');
    ui.setStatus(S.res.nLayer + ' 列：' + colTxt + '；连线 ' + S.res.nLink + ' 条（正 ' + S.res.nPos
      + ' / 负 ' + S.res.nNeg + '）；分组 ' + S.res.groups.length + ' 个'
      + (S.res.nPruned ? '；隐藏空节点 ' + S.res.nPruned + ' 个' : '')
      + (S.res.nBack ? '；跳过逆向连线 ' + S.res.nBack + ' 条' : '')
      + (secs != null ? '；用时 ' + secs + 's' : ''));
  }

  let timer = null;
  function run(immediate) {
    if (timer) { clearTimeout(timer); timer = null; }
    const go = () => {
      if (!S.t1 || !S.t2) { Tools.toast('两张表都要载入：数据一（相关值）与数据二（分组）', true); return; }
      const t0 = (typeof performance !== 'undefined' ? performance.now() : Date.now());
      try {
        const E = MSK.parseEdges(S.t1, '数据一');
        const G = MSK.parseGroups(S.t2, '数据二');
        /* 数据一里出现的全部节点，用来比对分组表覆盖情况 */
        const names = [];
        const seen = new Set();
        E.edges.forEach((e) => {
          [e.a, e.b].forEach((nm) => { if (!seen.has(nm)) { seen.add(nm); names.push(nm); } });
        });
        S.edgeMeta = { n: E.n, nodes: names, zero: E.zero, dropped: E.dropped };
        S.groupMeta = G;
        S.res = MSK.build(E.edges, G, Object.assign({}, S.params, { order: S.style.order }));
        const secs = (((typeof performance !== 'undefined' ? performance.now() : Date.now()) - t0) / 1000).toFixed(2);
        paint(secs);
        setActive(S.active);
        const hint = view.querySelector('#msk-hint');
        if (hint) {
          hint.innerHTML = '自动分成 <b>' + S.res.nLayer + '</b> 列、<b>' + S.res.nNode
            + '</b> 个节点；共 <b>' + S.res.nLink + '</b> 条连线（正 ' + S.res.nPos + ' / 负 '
            + S.res.nNeg + '）。带宽 ∝ |r|，节点色 = 分组色。';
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
      const txt = await (await fetch('/static/tools/multisankey/demo_data.json', { cache: 'no-store' })).text();
      const d = JSON.parse(txt);
      S.t1 = d.t1; S.name1 = 'demo_data.json#1（相关值）';
      S.t2 = d.t2; S.name2 = 'demo_data.json#2（分组）';
      setActive(1);
      run(true);
    } catch (err) {
      Tools.toast('示例数据取不到：' + err.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || rows.length < 2) throw new Error('至少要有表头和一行数据');
      setSlot(S.active, rows, file.name);
      if (S.t1 && S.t2) run(true);
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#msk-slots').addEventListener('click', (e) => {
    const b = e.target.closest('[data-slot]');
    if (b) setActive(+b.dataset.slot);
  });
  view.querySelector('#msk-pick').addEventListener('click', () => view.querySelector('#msk-drop').click());
  view.querySelector('#msk-demo').addEventListener('click', loadDemo);
  view.querySelector('#msk-run').addEventListener('click', () => run(true));
  view.querySelector('#msk-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先出图', true); return; }
    Tools.download(MSK.toCsv(S.res), '多组桑基边表_' + Tools.stamp() + '.csv', 'text/csv');
  });
  view.querySelector('#msk-ncsv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先出图', true); return; }
    Tools.download(MSK.toNodeCsv(S.res), '多组桑基节点表_' + Tools.stamp() + '.csv', 'text/csv');
  });
  view.querySelector('#msk-next').addEventListener('click', () => {
    const tab = Array.from(view.querySelectorAll('.tk-tab')).find((t) => /上传数据/.test(t.textContent));
    if (tab) tab.click();
  });

  view.querySelector('#msk-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, MSK.DEFAULT_STYLE);
    S.params = { minAbs: 0, dir: 'all' };
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    run(true);
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#msk-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.multisankey', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#msk-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (/^params\./.test(path)) { if (S.t1 && S.t2) run(false); return; }
    if (path === 'style.order') { if (S.t1 && S.t2) run(true); return; }
    if (S.res) paint();
  });

  ui.onExport(() => '多组关联桑基图_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.multisankey') || 'null');
      if (saved) {
        if (saved.style) S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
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
