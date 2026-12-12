/* 多组华夫图页面（科研作图 → 基础分析 / 构成图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图卡片分三组：图表设置 / 坐标轴设置 / 图例设置。
 */
Pages.tool_waffle = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, WFM.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '多组华夫图',
    sub: '每个分组一块点阵，点的颜色按党派累计顺序分段——看总量也看构成',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">宽表：第一列是党派/条目名，'
    + '后面每一列是一个分组（如 POUR / RESERVES / ABSTENTION / CONTRE），格子里是数量。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">每行一个党派，列的顺序就是点阵里颜色的分段顺序。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ds-run">上传</button>'
    + '<button class="btn sm" id="ds-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置（三组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({
        key: 'style.cols', label: '每行点数', type: 'range', min: 4, max: 20, step: 1,
        tip: '一块点阵横着排几个点。点多了块显矮，点少了块会很高。',
      }, S.style.cols)
      + TK.field({
        key: 'style.dotR', label: '点半径', type: 'range', min: 2, max: 8, step: 0.1,
      }, S.style.dotR)
      + TK.field({
        key: 'style.colGap', label: '列间距', type: 'range', min: 0.9, max: 2, step: 0.02,
        tip: '以「点直径」为 1：1.06 表示点几乎相接（原图就是这样）。',
      }, S.style.colGap)
      + TK.field({
        key: 'style.rowGap', label: '行间距', type: 'range', min: 1, max: 3.2, step: 0.05,
        tip: '以「点直径」为 1：原图行与行之间是分开的。',
      }, S.style.rowGap)
      + TK.field({
        key: 'style.blockGap', label: '分组间距', type: 'range', min: 0.2, max: 4, step: 0.05,
        tip: '块与块之间空多宽（单位＝点间距）。',
      }, S.style.blockGap)
      + TK.field({
        key: 'style.unit', label: '每点代表数量', type: 'number', num: true, step: 1, min: 0,
        tip: '0＝自动。自动时按最高块挑一个整齐的档（1/2/5/10…），换数据不用手调。',
      }, S.style.unit)
      + TK.field({
        key: 'style.maxRows', label: '最高块行数', type: 'range', min: 6, max: 60, step: 1,
        tip: '只在「每点代表数量＝0」时起作用：最高那块最多排多少行。',
      }, S.style.maxRows)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 520 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 300 }, S.style.height))
    + sec('坐标轴设置',
      TK.field({
        key: 'style.showAxis', label: '显示坐标轴', type: 'switch',
        tip: '原图没有坐标轴（只看形状）。要读具体数量时再打开，左侧刻度是累计数量。',
      }, S.style.showAxis)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor)
      + TK.field({
        key: 'style.labelSize', label: '类别标签字号', type: 'range', min: 7, max: 18, step: 0.5,
      }, S.style.labelSize))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        tip: '按党派着色。原图配色是按平台卡片图例采的 11 色。',
        options: Object.keys(WFM.PALETTE_NAMES).map((k) => ({ v: k, t: WFM.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：每个分组（POUR / RESERVES / ABSTENTION / CONTRE）一块点阵，'
      + '点阵的<b>高矮表示该分组的总量</b>，点阵里<b>颜色分段的长度表示各党派的占比</b>。'
      + '一眼同时看两件事：总量对比、构成对比。</p>'
    + '<p><b>数据格式</b>：宽表。第一列党派/条目名，后面每列一个分组，格子里是数量。'
      + '第一列为空、或整行数值全为 0 的行会跳过；负数按 0 处理并计数。</p>'
    + '<p><b>一个点代表多少</b>：默认自动取整齐的档（1/2/5/10…），让最高的那块刚好排到设定行数。'
      + '也可以手动填 —— 手动填了以后，点数少的分组可能因为四舍五入掉一两个点。</p>'
    + '<p><b>取整方式</b>：同一组内按「最大余数法」把各党派的值分到整数个点，'
      + '保证组内点数之和＝<i>round(组合计 / 每点数量)</i>。所以小分组的个别党派可能多一个或少一个点，'
      + '这是华夫图本身的粒度限制，不是算错。</p>'
    + '<p><b>读图边界</b>：① 块高只反映总量，比较时请先看「每点代表数量」；'
      + '② 颜色分段是累计顺序切出来的，段长读的是占比，不读绝对人数；'
      + '③ 各分组总量差一个数量级时（比如 515 vs 16），短块只剩一行点，构成几乎读不出来 —— '
      + '这种情况建议单独画短的那几组，或改看百分比堆叠图。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, isnum) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:150px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows, nColMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 6);
    const nRow = Math.min(rows.length - 1, 12);
    let h = '<div style="max-height:230px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 12 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#ds-grid');
    const dims = view.querySelector('#ds-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1, 6);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = WFM.parseRows(S.t1);
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function fmtUnit(u) {
    if (u >= 1) return String(Math.round(u * 100) / 100);
    return String(u);
  }

  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(WFM.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    const big = d.groups.reduce((a, b) => (b.total > a.total ? b : a), d.groups[0]);
    const small = d.groups.reduce((a, b) => (b.total < a.total ? b : a), d.groups[0]);
    ui.setChips('<span class="chip ok">分组 <b>' + d.groups.length + '</b></span>'
      + '<span class="chip">党派 <b>' + d.nParty + '</b></span>'
      + '<span class="chip">每点 <b>' + fmtUnit(d.unit) + '</b></span>'
      + '<span class="chip">点数 <b>' + d.cells + '</b></span>'
      + '<span class="chip">最高块 <b>' + d.rowsMax + '</b> 行</span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus('共 ' + d.groups.length + ' 个分组、' + d.nParty + ' 个党派，合计 ' + d.grand
      + '；每点代表 ' + fmtUnit(d.unit) + '，最高块 ' + big.name + '（' + big.total + '，'
      + d.rowsMax + ' 行），最矮块 ' + small.name + '（' + small.total + '）。'
      + (d.negIgnored ? '有 ' + d.negIgnored + ' 个负数按 0 处理。' : '')
      + (d.skipped ? '跳过 ' + d.skipped + ' 行（首列为空或数值全 0）。' : ''));
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#ds-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#ds-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, (rows[0] || []).length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/waffle/demo_data.json')).json();
      setT1(d.rows, '示例数据（法国国民议会 11 个党派 × 4 种投票）');
      view.querySelector('#ds-msg').innerHTML = '示例数据：11 个党派、4 个投票分组。'
        + '换自己的数据点「选择文件」或直接拖进来。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      setT1(rows, file.name);
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#ds-pick').addEventListener('click', () => view.querySelector('#dsd-drop').click());
  view.querySelector('#ds-demo').addEventListener('click', loadDemo);
  view.querySelector('#ds-run').addEventListener('click', run);
  view.querySelector('#ds-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(WFM.toCsv(S.data), 'waffle_multi_' + Tools.stamp() + '.csv');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ds-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ds-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.waffle.style', JSON.stringify(S.style));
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
  }

  Tools.dropzone(view.querySelector('#dsd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());

  ui.onExport(() => 'waffle_multi_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.waffle.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
