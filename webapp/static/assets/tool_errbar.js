/* 误差折线图页面（科研作图 → 折线类）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片分组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 * 数据 3 列：value、Group1（折线）、Group2（X）；同组同 X 的多次重复用于算误差。
 * 出图同时在上传页给出聚合结果表（group / x / n / mean / sd / 误差）。
 */
Pages.tool_errbar = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, ERRBAR.DEFAULT_STYLE, { colors: null }) };
  const ui = TK.shell(view, {
    title: it.name || '误差折线图',
    sub: '3 列 value/Group1/Group2：同组同 X 的重复测量聚合成均值 ± 误差',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="eb-name">文件名</label>'
    + '<input id="eb-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="eb-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="eb-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="ebd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">三列：A=数值、B=分组、C=X 刻度。'
    + '同一分组同一 X 出现多行即为重复测量，用来算误差。首行是列名。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="eb-dims" style="margin:0"></span></div>'
    + '<div id="eb-grid"></div>'
    + '<div class="tk-hint" id="eb-msg">三列数据：数值 + 分组 + X。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="eb-run">上传</button>'
    + '<button class="btn sm" id="eb-csv">导出结果表</button></div>'
    + '<div style="margin-top:14px"><div style="font-size:12px;color:#5b6270;font-weight:600;'
    + 'margin-bottom:6px">聚合结果表</div><div id="eb-table"></div></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0 || k === 2) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  function colorRows() {
    if (!S.data) return '<div class="tk-hint">先载入数据。</div>';
    const pal = ERRBAR.PALETTES[S.style.palette] || ERRBAR.PALETTES.set1;
    let h = '';
    S.data.groups.forEach((g, i) => {
      const raw = (S.style.colors && S.style.colors[i]) || pal[i % pal.length];
      h += '<div class="tk-field" style="gap:6px"><label style="width:76px;flex:0 0 76px;overflow:hidden;'
        + 'text-overflow:ellipsis;white-space:nowrap">' + TK.esc(g.name) + '</label>'
        + '<input type="color" data-eb-color="' + i + '" value="' + escColor(raw)
        + '" style="width:56px;flex:0 0 56px;height:30px;border:1px solid #d7dce6;'
        + 'border-radius:5px;padding:2px;background:#fff;cursor:pointer"></div>';
    });
    return h + '<div class="tk-hint" style="margin-top:6px">每条折线单独改颜色，误差棒同色。</div>';
  }
  function escColor(c) { return String(c || '#4e79a7').replace(/"/g, ''); }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({ key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }] }, S.style.font)
      + TK.field({ key: 'style.labelSize', label: '刻度字号', type: 'range', min: 8, max: 18, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 9, max: 20, step: 0.5 }, S.style.axisTitleSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="eb-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('图形设置',
      TK.field({ key: 'style.errType', label: '误差棒', type: 'select',
        tip: '标准误 = SD/√n；95% CI 用 t 分布（小样本更准）。',
        options: [{ v: 'se', t: '标准误（SE）' }, { v: 'sd', t: '标准差（SD）' }, { v: 'ci', t: '95% 置信区间' }] }, S.style.errType)
      + TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: '留空则不画' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: '留空则不画' }, S.style.ylab)
      + TK.field({ key: 'style.lw', label: '线条粗细', type: 'range', min: 0.8, max: 4, step: 0.2 }, S.style.lw)
      + TK.field({ key: 'style.pt', label: '数据点大小', type: 'range', min: 2, max: 9, step: 0.2 }, S.style.pt)
      + TK.field({ key: 'style.errW', label: '误差棒粗细', type: 'range', min: 0.8, max: 4, step: 0.2 }, S.style.errW)
      + TK.field({ key: 'style.capW', label: '误差棒横杠宽', type: 'range', min: 2, max: 14, step: 0.5 }, S.style.capW)
      + TK.field({ key: 'style.hollow', label: '空心数据点', type: 'switch' }, S.style.hollow)
      + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.xRotate', label: 'X 标签旋转', type: 'range', min: 0, max: 90, step: 5 }, S.style.xRotate), true)
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(ERRBAR.PALETTE_NAMES).map((k) => ({ v: k, t: ERRBAR.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="eb-colors">' + colorRows() + '</div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height)
      + TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 8, max: 18, step: 0.5 }, S.style.legendSize))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="eb-preset">参数复原</button>'
    + '<button class="btn sm primary" id="eb-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：按分组把重复测量的均值连成折线，再给每个点配上误差棒，'
      + '同时表达"趋势"和"不确定性"。均值点本身不告诉你测量有多稳，误差棒才告诉你。</p>'
    + '<p><b>数据格式</b>：三列 —— A 数值、B 分组、C X 刻度。同一分组、同一 X 上出现多行，'
      + '就当作重复测量参与聚合；只有两列时 X 按行序自动生成。</p>'
    + '<p><b>误差口径</b>：<br>'
      + '· 标准误 SE = SD / √n（默认，反映均值的不确定度）<br>'
      + '· 标准差 SD（反映个体离散程度，比 SE 宽得多）<br>'
      + '· 95% 置信区间 = t(0.975, n−1) × SE（小样本用 t 而不是 1.96）</p>'
    + '<p><b>读图口径</b>：误差棒重叠≠差异不显著，不重叠也≠差异显著；'
      + '组间比较请用相应检验。Y 轴范围按当前误差口径重算，切换口径时纵轴会变。</p>'
    + '<p><b>边界</b>：聚合是描述统计，不作为推断结论；n 很小时 CI 会很宽，属正常。</p>'
    + '</div>');

  /* ---------------- 原始数据预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, num) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:120px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (num ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, 6);
    const nRow = Math.min(rows.length - 1, 12);
    let h = '<div style="max-height:210px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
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
      + '预览前 12 行 × ' + nCol + ' 列。</div>';
  }
  function renderGrid() {
    const el = view.querySelector('#eb-grid');
    const dims = view.querySelector('#eb-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  function renderTable() {
    const host = view.querySelector('#eb-table');
    if (!host) return;
    if (!S.data) { host.innerHTML = '<div class="tk-hint">出图后这里显示聚合结果。</div>'; return; }
    const rows = ERRBAR.table(S.data, S.style);
    const tag = S.style.errType === 'sd' ? 'SD' : S.style.errType === 'ci' ? 'CI95' : 'SE';
    let h = '<div style="max-height:200px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace;width:100%">'
      + '<thead><tr>' + ['group', 'x', 'n', 'mean', 'sd', tag].map((c) => '<th style="padding:3px 6px;'
        + 'background:#eef1f7;border:1px solid #e6e9f0;color:#5b6270;font-weight:600;text-align:left">'
        + c + '</th>').join('') + '</tr></thead><tbody>';
    rows.slice(1).forEach((r) => {
      h += '<tr>' + r.map((v, j) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;'
        + 'color:#4a5262;' + (j > 1 ? 'text-align:right' : '') + '">' + TK.esc(v) + '</td>').join('') + '</tr>';
    });
    host.innerHTML = h + '</tbody></table></div>' + '<div class="tk-hint" style="margin-top:4px">'
      + '共 ' + (rows.length - 1) + ' 行聚合结果；点「导出结果表」存 CSV。</div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = ERRBAR.parseRows(S.t1);
      rebuildColors();
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function rebuildColors() {
    const host = view.querySelector('#eb-colors');
    if (!host) return;
    host.innerHTML = colorRows();
    host.querySelectorAll('[data-eb-color]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!S.style.colors) {
          const pal = ERRBAR.PALETTES[S.style.palette] || ERRBAR.PALETTES.set1;
          S.style.colors = S.data ? S.data.groups.map((__, i) => pal[i % pal.length]) : pal.slice();
        }
        S.style.colors[+el.dataset.ebColor] = el.value;
        paint();
      });
    });
  }

  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(ERRBAR.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    renderTable();
    const d = S.data;
    const tag = S.style.errType === 'sd' ? '标准差' : S.style.errType === 'ci' ? '95% CI' : '标准误';
    ui.setChips('<span class="chip ok">组 <b>' + d.nGroups + '</b></span>'
      + '<span class="chip">X <b>' + d.nX + '</b> 档</span>'
      + '<span class="chip">点 <b>' + d.nPoints + '</b></span>'
      + '<span class="chip">误差棒 ' + tag + '</span>');
    ui.setStatus(d.nGroups + ' 组、' + d.nPoints + ' 个均值点；误差棒口径 = ' + tag + '。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#eb-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#eb-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/errbar/demo_data.json')).json();
      setT1(d.rows, '示例数据（treat1 / treat2）');
      view.querySelector('#eb-msg').innerHTML = '示例数据：treat1 / treat2 × 3 个 X（0.3 / 0.9 / 1.8），'
        + '每个组合 10 次重复。换自己的数据点「选择文件」或直接拖进来。';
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
  view.querySelector('#eb-pick').addEventListener('click', () => view.querySelector('#ebd-drop').click());
  view.querySelector('#eb-demo').addEventListener('click', loadDemo);
  view.querySelector('#eb-run').addEventListener('click', run);
  view.querySelector('#eb-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(ERRBAR.toCsv(S.data, S.style), 'errbar_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#eb-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#eb-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#eb-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom(); rebuildColors();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#eb-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.errbar.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#eb-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#ebd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, (path) => {
    if (path === 'style.palette') {
      S.style.colors = null;
      rebuildColors();
    }
    paint();
  });
  ui.onExport(() => 'errbar_' + Tools.stamp());

  (async function init() {
    renderGrid(); renderTable();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.errbar.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
