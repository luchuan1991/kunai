/* 李克特图页面（科研作图 → 基础分析 / 条形）
 *
 * 输入是原始作答表（每行一个受访者、每列一个题目/年份、格子填选项），本卡做交叉表后画分离式堆叠条。
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，
 * 图形设置分四组：文本样式 / 标题设置 / 图形设置 / 图形颜色。
 */
Pages.tool_likert = function (view, it) {
  const S = {
    t1: null, data: null, label: '',
    style: Object.assign({}, LKR.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '李克特图',
    sub: '按列做频数交叉表，选项劈成两半：不同意在左、同意在右，两端标该侧合计',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label>文件名</label>'
    + '<input id="lk-name" class="tk-input" readonly placeholder="请输入内容"'
    + ' style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0">'
    + '<button class="btn sm primary" id="lk-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="lk-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="lk-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第一行是题目 / 年份，每行一个受访者，'
    + '格子里填选项（A/B/C/D 或 同意/不同意）。</span></div>'
    + '<div class="tk-hint" id="lk-dims" style="margin:6px 0 4px">未载入</div>'
    + '<div id="lk-grid"></div>'
    + '<div class="tk-hint" id="lk-msg">空格不计入该列分母；每根柱左右合计正好 100%。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="lk-run">上传</button>'
    + '<button class="btn sm" id="lk-csv">导出交叉表</button></div>');

  /* ---------------- 页签 2：图形设置（四组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({ key: 'style.rowLabelSize', label: '行标签字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.rowLabelSize)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.pctSize', label: '段内字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.pctSize)
      + TK.field({ key: 'style.sideTotalSize', label: '两端合计字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.sideTotalSize)
      + TK.field({ key: 'style.xTitle', label: '底部轴标题', type: 'text', ph: '留空则不画' }, S.style.xTitle))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 9, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('图形设置',
      TK.field({ key: 'style.leftCount', label: '左侧档数', type: 'range', min: 1, max: 4, step: 1,
        tip: '4 档选项取 2 → 左 2（不同意）右 2（同意）；取 1 → 只把最后一档放左侧。' }, S.style.leftCount)
      + TK.field({ key: 'style.barHeight', label: '条高', type: 'range', min: 0.2, max: 0.95, step: 0.02 }, S.style.barHeight)
      + TK.field({ key: 'style.whiteEdge', label: '段间分隔线宽', type: 'range', min: 0, max: 3, step: 0.1 }, S.style.whiteEdge)
      + TK.field({ key: 'style.showSideTotal', label: '两端写合计', type: 'switch' }, S.style.showSideTotal)
      + TK.field({ key: 'style.showPctInside', label: '段内写百分比', type: 'switch' }, S.style.showPctInside)
      + TK.field({ key: 'style.thinCut', label: '写字最小段宽', type: 'range', min: 8, max: 60, step: 1 }, S.style.thinCut)
      + TK.field({ key: 'style.showGrid', label: '竖向网格', type: 'switch' }, S.style.showGrid)
      + TK.field({ key: 'style.axisColor', label: '轴与文字颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(LKR.PALETTE_NAMES).map((k) => ({ v: k, t: LKR.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="lk-colors" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 10px"><button class="btn sm" id="lk-random">随机变色</button></div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="lk-preset">参数复原</button>'
    + '<button class="btn sm primary" id="lk-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>它读的是原始作答表</b>，不是频数表：每行一个受访者、每列一个题目 / 年份，格子里填选项。'
      + '本卡按列做交叉表，再换算成百分比。</p>'
    + '<p><b>左右怎么分</b>：选项按字母（或出现顺序）排好，末尾的 k 档放<b>左侧</b>（不同意方向），'
      + '前面的放<b>右侧</b>（同意方向）；两侧都从零线向外、由弱到强，所以最外面一段最强。'
      + 'k 由「左侧档数」控制，4 档默认 2 → 左 C/D、右 B/A。</p>'
    + '<p><b>两端数字是什么</b>：左侧是该行「不同意」合计百分比，右侧是「同意」合计，两者相加 100%。</p>'
    + '<p><b>口径</b>：分母是该列的作答人数，空值不计入（状态栏会报「空格 N 个」）。'
      + '所以不同列的分母可能不一样，横向比的是<b>构成</b>而不是人数。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:70px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;text-align:center">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 9);
    const nRow = Math.min(rows.length - 1, 10);
    let h = '<div style="max-height:180px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v) => cellTd(v == null ? '' : v)).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 10 行。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#lk-grid');
    const dims = view.querySelector('#lk-dims');
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    if (el) el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 逐档取色（按 D C B A 的顺序） ---------------- */
  function renderColorRows() {
    const box = view.querySelector('#lk-colors');
    if (!box) return;
    if (!S.data) { box.innerHTML = '<div class="tk-hint">载入数据后，这里按选项逐个给取色器。</div>'; return; }
    const sp = LKR.split(S.data.levels, S.style.leftCount);
    const order = sp.left.slice().reverse().concat(sp.rightDraw);
    const pal = LKR.PALETTES[S.style.palette] || LKR.PALETTES.likert4;
    box.innerHTML = order.map((lv, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:2px 0">'
      + '<label style="margin:0;font-size:11px">' + TK.esc(lv) + '</label>'
      + '<input type="color" data-li="' + i + '" value="'
      + ((S.style.colors && S.style.colors[i]) || pal.colors[i % pal.colors.length]) + '" '
      + 'style="width:52px;height:22px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff"></div>').join('');
    box.querySelectorAll('input[data-li]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[+el.dataset.li] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = LKR.parse(S.t1);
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
      ui.setPlot(LKR.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const sp = LKR.split(d.levels, S.style.leftCount);
    const nTotal = d.cols.reduce((a, c) => a + c.total, 0);
    ui.setChips('<span class="chip ok">列 <b>' + d.cols.length + '</b></span>'
      + '<span class="chip">选项 <b>' + d.levels.length + '</b></span>'
      + '<span class="chip">左 ' + sp.left.join('/') + '</span>'
      + '<span class="chip">右 ' + sp.rightDraw.slice().reverse().join('/') + '</span>'
      + '<span class="chip">作答 <b>' + nTotal + '</b></span>'
      + (d.skipped ? '<span class="chip">空格 <b>' + d.skipped + '</b></span>' : ''));
    const c0 = d.cols[0];
    const cN = d.cols[d.cols.length - 1];
    const lp = (c) => sp.left.reduce((a, lv) => a + (c.counts[lv] || 0) / c.total * 100, 0);
    ui.setStatus(d.cols.length + ' 个题目 / 年份 × ' + d.levels.length + ' 个选项（'
      + d.levels.join('、') + '）；左侧 = ' + sp.left.join('+') + '，右侧 = '
      + sp.rightDraw.slice().reverse().join('+') + '。' + c0.name + ' 不同意 ' + lp(c0).toFixed(2)
      + '%，' + cN.name + ' 不同意 ' + lp(cN).toFixed(2) + '%。用时 ' + ms + ' ms。'
      + (d.skipped ? ' 空格 ' + d.skipped + ' 个（不计入分母）。' : ''));
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    S.t1 = rows; S.label = label;
    const nameEl = view.querySelector('#lk-name');
    if (nameEl) nameEl.value = label;
    const msg = view.querySelector('#lk-msg');
    if (msg) msg.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × '
      + Math.max(0, (rows[0] || []).length) + ' 列。';
    renderGrid();
    run();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/likert/demo_data.json')).json();
      setTable(d.rows, '示例数据（258 位受访者 × 9 个年份）');
      const msg = view.querySelector('#lk-msg');
      if (msg) msg.innerHTML = '示例与卡片同源：258 行作答 × 2015–2023；选项 A/B/C/D，'
        + '按「左 2 右 2」分成不同意（C/D）与同意（B/A）。';
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      setTable(rows, file.name);
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#lk-pick').addEventListener('click', () => view.querySelector('#lk-drop').click());
  view.querySelector('#lk-demo').addEventListener('click', loadDemo);
  view.querySelector('#lk-run').addEventListener('click', run);
  view.querySelector('#lk-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(LKR.toCsv(S.data, S.style), 'likert_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#lk-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 40 + Math.round(Math.random() * 170);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    S.style.colors = (S.data ? S.data.levels : []).map(rnd);
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已随机换色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#lk-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#lk-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.likert.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#lk-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => {
    paint();
    if (S.data) renderColorRows();
  });

  ui.onExport(() => 'likert_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.likert.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); syncDom(); }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
  })();
};
