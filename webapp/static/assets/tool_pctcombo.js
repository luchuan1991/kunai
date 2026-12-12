/* 百分比堆积组合图页面（科研作图 → 基础分析 / 柱状）
 *
 * 三张表：数据一（长表，左面板）、数据二（细胞类型合计，定段序）、数据三（长表，右面板）。
 * 右侧三页签「上传数据 / 图形设置 / 说明」；图形设置分五组：
 * 面板与柱子 / 图形颜色 / 标题与标签 / 坐标轴与图例 / 图形大小。
 */
Pages.tool_pctcombo = function (view, it) {
  const S = {
    t1: null, t2: null, t3: null, data: null, tab: 1,
    l1: '', l2: '', l3: '',
    style: Object.assign({}, PCB.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '百分比堆积组合图',
    sub: '两个 100% 堆积面板共用一套配色与段序：左边按样本、右边按组织，每一段都能对着读',
  });

  /* ---------------- 页签 1：上传数据（三张表） ---------------- */
  const HINT = {
    1: '把数据一拖进来（xlsx / csv / txt）<br><span style="font-size:11px;color:#8b94a5">'
      + '长表三列：分组 / 细胞类型 / 数值。左面板每根柱＝一个分组。</span>',
    2: '把数据二拖进来（xlsx / csv / txt）<br><span style="font-size:11px;color:#8b94a5">'
      + '两列：细胞类型 / 合计。只用来定段顺序（合计大的贴底）。</span>',
    3: '把数据三拖进来（xlsx / csv / txt）<br><span style="font-size:11px;color:#8b94a5">'
      + '长表三列：样本 / 细胞类型 / 数值。右面板每根柱＝一个样本。</span>',
  };
  const NOTE = {
    1: '数值须 ≥ 0；同一「分组 + 段」出现多次会相加。',
    2: '合计列只影响段的顺序与配色次序；留空也能画，会自动按数据一/三汇总排序。',
    3: '与数据一同一套细胞类型名，才能落到同一个色块上。',
  };
  const block = (i) => ''
    + '<div class="pc-blk" data-blk="' + i + '"' + (i === 1 ? '' : ' hidden') + '>'
    + '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="pc-name' + i + '" class="tk-input" readonly placeholder="请输入内容"'
    + ' style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0">'
    + '<button class="btn sm primary" id="pc-pick' + i + '" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="pc-demo' + i + '" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="pc-drop' + i + '" style="padding:10px 8px">' + HINT[i] + '</div>'
    + '<div class="tk-hint" id="pc-dims' + i + '" style="margin:6px 0 4px">未载入</div>'
    + '<div id="pc-grid' + i + '"></div>'
    + '<div class="tk-hint" id="pc-msg' + i + '">' + NOTE[i] + '</div></div>';

  ui.pane('上传数据',
    '<div class="tk-row" style="gap:6px;margin:0 0 8px">'
    + '<button class="btn sm" data-t="1" id="pc-tab1">数据一</button>'
    + '<button class="btn sm" data-t="2" id="pc-tab2">数据二</button>'
    + '<button class="btn sm" data-t="3" id="pc-tab3">数据三</button></div>'
    + block(1) + block(2) + block(3)
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="pc-run">上传</button>'
    + '<button class="btn sm" id="pc-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('面板与柱子',
      TK.field({ key: 'style.titleA', label: '左面板标题', type: 'text', ph: '如 Samples' }, S.style.titleA)
      + TK.field({ key: 'style.titleB', label: '右面板标题', type: 'text', ph: '如 Tissues' }, S.style.titleB)
      + TK.field({ key: 'style.panelTitleSize', label: '面板标题字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.panelTitleSize)
      + TK.field({ key: 'style.panelGap', label: '面板间距', type: 'range', min: 10, max: 120, step: 2 }, S.style.panelGap)
      + TK.field({ key: 'style.barWidth', label: '柱宽', type: 'range', min: 0.2, max: 0.95, step: 0.02,
        tip: '两个面板用同一个宽度，免得一边胖一边瘦。' }, S.style.barWidth)
      + TK.field({ key: 'style.whiteEdge', label: '段间白边', type: 'range', min: 0, max: 3, step: 0.2 }, S.style.whiteEdge)
      + TK.field({ key: 'style.showTotal', label: '柱顶写合计数', type: 'switch',
        tip: '写的是原始计数（不是 100），方便看每根柱背后有多少个细胞。' }, S.style.showTotal)
      + TK.field({ key: 'style.totalSize', label: '合计数字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.totalSize))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(PCB.PALETTES).map((k) => ({ v: k, t: PCB.PALETTES[k].name })),
      }, S.style.palette)
      + '<div id="pc-colors" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 10px"><button class="btn sm" id="pc-random">随机变色</button></div>')
    + sec('标题与标签',
      TK.field({ key: 'style.titleText', label: '总标题', type: 'text', ph: '留空则不画' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '总标题字号', type: 'range', min: 9, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.showSegLabel', label: '段内写数字', type: 'switch' }, S.style.showSegLabel)
      + TK.field({
        key: 'style.segLabelMode', label: '段内写什么', type: 'select',
        options: [{ v: 'pct', t: '百分比' }, { v: 'value', t: '原始计数' }, { v: 'both', t: '计数 / 百分比' }],
      }, S.style.segLabelMode)
      + TK.field({ key: 'style.segLabelSize', label: '段内字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.segLabelSize)
      + TK.field({ key: 'style.thinCut', label: '细段不写字的阈值（px）', type: 'range', min: 6, max: 30, step: 1 }, S.style.thinCut)
      + TK.field({ key: 'style.xLabelSize', label: 'X 标签字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.xLabelSize)
      + TK.field({ key: 'style.xLabelRotate', label: 'X 标签角度', type: 'range', min: 0, max: 90, step: 15 }, S.style.xLabelRotate))
    + sec('坐标轴与图例',
      TK.field({ key: 'style.yTicks', label: '纵轴格数', type: 'range', min: 2, max: 10, step: 1,
        tip: '4 → 每格 25%。' }, S.style.yTicks)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.axisColor', label: '轴与文字颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({
        key: 'style.legendPos', label: '图例位置', type: 'select',
        options: [{ v: 'bottom', t: '图下方横排' }, { v: 'right', t: '右侧竖排' }, { v: 'none', t: '不显示' }],
      }, S.style.legendPos)
      + TK.field({ key: 'style.legendCols', label: '每行个数', type: 'range', min: 0, max: 9, step: 1,
        tip: '0＝自动摊匀。' }, S.style.legendCols)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 520 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="pc-preset">参数复原</button>'
    + '<button class="btn sm primary" id="pc-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>三张表各干什么</b>：数据一与数据三是<b>长表</b>（分组 / 类型 / 数值），分别画左、右两个面板；'
      + '数据二只有（类型 / 合计）两列，<b>不画</b>，只用来定段顺序——合计大的贴底，与平台“最大贴底”规则一致。</p>'
    + '<p><b>为什么两个面板要共用段序</b>：段的上下位置一致，左图第 3 段和右图第 3 段才能直接对着读。'
      + '如果各panel各自排序，同样是“第 3 段”，左边可能是 MSC、右边可能是 B，读者一横比就错。</p>'
    + '<p><b>每根柱各自归一到 100%</b>：柱内是构成，柱顶的灰字是这根柱的<b>原始合计</b>（细胞数），'
      + '所以“p1 里 T 占 30%”与“p1 共 10191 个细胞”是两件事，别混着念。</p>'
    + '<p><b>读图边界</b>：① 百分比只讲构成，不讲总量，总量看柱顶数字；'
      + '② 段内百分比四舍五入到整数，加总可能差 1%；'
      + '③ 两个面板的柱数不同时（如 5 个样本 vs 2 个组织），柱子宽度已统一，但横向密度不同，别拿柱宽当权重。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:78px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 8);
    const nRow = Math.min(rows.length - 1, 8);
    let h = '<div style="max-height:170px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v == null ? '' : v, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 8 行。</div>';
  }

  function rowsOf(i) { return i === 1 ? S.t1 : (i === 2 ? S.t2 : S.t3); }

  function renderGrids() {
    [1, 2, 3].forEach((i) => {
      const rows = rowsOf(i);
      const el = view.querySelector('#pc-grid' + i);
      const dims = view.querySelector('#pc-dims' + i);
      if (el) el.innerHTML = gridOf(rows);
      if (dims) dims.textContent = rows ? (rows.length - 1) + ' 行 × ' + Math.max(0, (rows[0] || []).length) + ' 列' : '未载入';
    });
  }

  function switchTab(i) {
    S.tab = i;
    [1, 2, 3].forEach((k) => {
      const b = view.querySelector('#pc-tab' + k);
      if (b) b.classList.toggle('primary', k === i);
    });
    view.querySelectorAll('.pc-blk').forEach((b) => { b.hidden = +b.dataset.blk !== i; });
  }

  /* ---------------- 逐段取色 ---------------- */
  function renderColorRows() {
    const box = view.querySelector('#pc-colors');
    if (!box) return;
    if (!S.data || !S.data.segs.length) {
      box.innerHTML = '<div class="tk-hint">载入数据后，这里按细胞类型逐个给取色器。</div>';
      return;
    }
    const pal = PCB.PALETTES[S.style.palette] || PCB.PALETTES.original;
    box.innerHTML = S.data.segs.map((s, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:2px 0">'
      + '<label style="margin:0;font-size:11px">' + TK.esc(s) + '</label>'
      + '<input type="color" data-si="' + i + '" value="'
      + ((S.style.colors && S.style.colors[i]) || pal.colors[i % pal.colors.length]) + '" '
      + 'style="width:52px;height:22px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff"></div>').join('');
    box.querySelectorAll('input[data-si]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[+el.dataset.si] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1 || !S.t3) {
      Tools.toast(!S.t1 ? '先载入数据一（左边的分组）' : '再载入数据三（右边的样本）', true);
      return;
    }
    try {
      S.data = PCB.build(S.t1, S.t3, S.t2);
      /* 段序变了就丢掉旧的手动取色，免得一个颜色跑到别的段上 */
      S.style.colors = null;
      paint();
      renderColorRows();
    } catch (err) {
      console.error(err);
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.data) return;
    const t0 = Date.now();
    try {
      ui.setPlot(PCB.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const A = d.panels[0], B = d.panels[1];
    const topSeg = d.segs[0];
    ui.setChips('<span class="chip ok">左panel <b>' + A.names.length + '</b> 根</span>'
      + '<span class="chip">右panel <b>' + B.names.length + '</b> 根</span>'
      + '<span class="chip">细胞类型 <b>' + d.nSegs + '</b></span>'
      + '<span class="chip">最大段 <b>' + topSeg + '</b></span>'
      + (d.hasTotals ? '<span class="chip">段序 <b>按合计</b></span>' : '<span class="chip">段序 <b>按汇总</b></span>')
      + (A.skipped + B.skipped ? '<span class="chip">跳过 <b>' + (A.skipped + B.skipped) + '</b> 行</span>' : ''));
    ui.setStatus('左panel：' + A.names.join('、') + '（合计 ' + Math.round(d.grandA) + '）；右panel：'
      + B.names.join('、') + '（合计 ' + Math.round(d.grandB) + '）。每根柱各自归一到 100%，柱顶灰字是原始合计；'
      + d.nSegs + ' 个细胞类型按数据二合计降序，' + topSeg + '（' + d.segTotals[0] + '）贴底。用时 ' + ms + ' ms。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(i, rows, label) {
    if (i === 1) { S.t1 = rows; S.l1 = label; }
    else if (i === 2) { S.t2 = rows; S.l2 = label; }
    else { S.t3 = rows; S.l3 = label; }
    const nameEl = view.querySelector('#pc-name' + i);
    if (nameEl) nameEl.value = label;
    const msg = view.querySelector('#pc-msg' + i);
    if (msg) {
      msg.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
        + Math.max(0, (rows[0] || []).length) + ' 列。';
    }
    renderGrids();
    if (S.t1 && S.t3) run();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/pctcombo/demo_data.json')).json();
      S.t1 = d.t1; S.t3 = d.t3; S.t2 = d.t2;
      S.l1 = '示例数据一（组织 × 细胞类型）';
      S.l2 = '示例数据二（细胞类型合计）';
      S.l3 = '示例数据三（样本 × 细胞类型）';
      [1, 2, 3].forEach((i) => {
        const el = view.querySelector('#pc-name' + i);
        if (el) el.value = i === 1 ? S.l1 : (i === 2 ? S.l2 : S.l3);
      });
      renderGrids();
      const m1 = view.querySelector('#pc-msg1');
      const m3 = view.querySelector('#pc-msg3');
      if (m1) m1.innerHTML = '示例与卡片同源：N（正常）/ T（肿瘤）两种组织 × 9 类细胞，合计 54103。';
      if (m3) m3.innerHTML = '示例与卡片同源：p1–p5 五个样本 × 9 类细胞，各列合计恰好等于数据二的合计。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(i, file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      setTable(i, rows, file.name);
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  [1, 2, 3].forEach((i) => {
    view.querySelector('#pc-tab' + i).addEventListener('click', () => switchTab(i));
    view.querySelector('#pc-pick' + i).addEventListener('click', () => view.querySelector('#pc-drop' + i).click());
    view.querySelector('#pc-demo' + i).addEventListener('click', loadDemo);
    Tools.dropzone(view.querySelector('#pc-drop' + i), '.xlsx,.xls,.csv,.tsv,.txt', (f) => ingest(i, f));
  });
  view.querySelector('#pc-run').addEventListener('click', run);
  view.querySelector('#pc-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(PCB.toCsv(S.data), 'pct_combo_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#pc-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 170);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    S.style.colors = (S.data ? S.data.segs : []).map(rnd);
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已随机换色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#pc-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#pc-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.pct_combo.style', JSON.stringify(S.style));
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

  ui.bind(S, () => {
    paint();
    if (S.data) renderColorRows();
  });

  ui.onExport(() => 'pct_combo_' + Tools.stamp());

  (async function init() {
    switchTab(1);
    renderGrids();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.pct_combo.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
