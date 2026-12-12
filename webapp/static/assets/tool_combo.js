/* 折线柱状复合图页面（科研作图 → 点图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片七组：图形颜色 / 标题设置 / X轴设置 / Y轴设置 / 标签设置 / 图例设置 / 图形大小。
 * 左图：堆叠面积；右柱：最后一个类别的堆叠百分比构成。
 */
Pages.tool_combo = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, COMBO.DEFAULT_STYLE, { colors: null }),
  };
  const ui = TK.shell(view, {
    title: it.name || '折线柱状复合图',
    sub: '首列组名、其余类别列：左侧堆叠面积看趋势，右侧百分比柱看末期构成',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="cb-name">文件名</label>'
    + '<input id="cb-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="cb-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="cb-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="cbd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列 Name 是组名，其余列是类别（如 Jan~May）数值。'
    + '每行一个组、自下而上堆叠；右侧柱子显示最后一个类别的百分比构成。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="cb-dims" style="margin:0"></span></div>'
    + '<div id="cb-grid"></div>'
    + '<div class="tk-hint" id="cb-msg">首列组名 + 至少两列类别数值。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="cb-run">上传</button>'
    + '<button class="btn sm" id="cb-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  function colorRows() {
    if (!S.data) return '<div class="tk-hint">先载入数据。</div>';
    let h = '';
    S.data.groups.forEach((g, i) => {
      const raw = (S.style.colors && S.style.colors[i]) || COMBO.PALETTE[i % COMBO.PALETTE.length];
      h += '<div class="tk-field" style="gap:6px"><label style="width:56px;flex:0 0 56px">'
        + TK.esc(g.name) + '</label>'
        + '<input type="color" class="cb-color" data-cb-color="' + i + '" value="' + escColor(raw)
        + '" style="width:56px;flex:0 0 56px;height:30px;border:1px solid #d7dce6;'
        + 'border-radius:5px;padding:2px;background:#fff;cursor:pointer"></div>';
    });
    h += '<div class="tk-hint" style="margin-top:6px">每组一个颜色；堆叠面积与右侧百分比柱共用配色。</div>';
    return h;
  }
  function escColor(c) { return String(c || '#2196ff').replace(/"/g, ''); }

  ui.pane('图形设置',
    sec('图形颜色', '<div id="cb-colors">' + colorRows() + '</div>'
      + TK.field({ key: 'style.fillOpacity', label: '填充透明度', type: 'range', min: 0.2, max: 1, step: 0.05,
        tip: '堆叠面积的填充透明度；1 为实色（与原卡片一致）。' }, S.style.fillOpacity)
      + TK.field({ key: 'style.lw', label: '描边粗细', type: 'range', min: 0, max: 3, step: 0.2 }, S.style.lw))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="cb-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('X轴设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: '留空则不画' }, S.style.xlab)
      + TK.field({ key: 'style.xRotate', label: '标签旋转', type: 'range', min: 0, max: 90, step: 5 }, S.style.xRotate))
    + sec('Y轴设置',
      TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: '留空则不画' }, S.style.ylab)
      + TK.field({ key: 'style.labelSize', label: '刻度字号', type: 'range', min: 8, max: 18, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.grid', label: '水平网格', type: 'switch' }, S.style.grid))
    + sec('标签设置',
      TK.field({ key: 'style.showPercent', label: '显示百分比', type: 'switch',
        tip: '在右侧堆叠柱的每段中标出百分比。' }, S.style.showPercent)
      + TK.field({ key: 'style.percentSize', label: '百分比字号', type: 'range', min: 8, max: 16, step: 0.5 }, S.style.percentSize)
      + TK.field({
        key: 'style.barWidth', label: '柱宽', type: 'range', min: 40, max: 160, step: 4,
        tip: '右侧百分比柱的宽度。',
      }, S.style.barWidth))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 8, max: 16, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 500 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="cb-preset">参数复原</button>'
    + '<button class="btn sm primary" id="cb-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：左侧是堆叠面积图，每组一条色带自下而上累加，'
      + '展示各分组数值随类别（时间）的变化与总量走势；右侧是一根堆叠百分比柱，'
      + '显示<b>最后一个类别</b>的构成比例（柱内标注百分比）。两者共用配色。</p>'
    + '<p><b>数据格式</b>：首列 Name 是组名，其余列是类别（如 Jan~May）数值，每行一个组。'
      + '堆叠顺序按数据行顺序，第一行在最底。</p>'
    + '<p><b>读图口径</b>：左侧面积的高度是该组及下方各组在该类别的累计值，读单组大小要看色带的厚度；'
      + '右侧百分比只反映最后一个类别的构成，不代表全程平均。百分比按最后一个类别各组数值 / 该类别总和计算，'
      + '四舍五入显示，故各项相加可能不恰好为 100%。</p>'
    + '<p><b>参数建议</b>：组数多时用不同颜色并调低填充透明度以便看清层次；'
      + '类别名长时调大 X 标签旋转角。</p>'
    + '<p><b>边界</b>：这是计算结果的可视化，不替代湿实验结论。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, num) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:120px;overflow:hidden;text-overflow:ellipsis;'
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
      + '预览前 12 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#cb-grid');
    const dims = view.querySelector('#cb-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1, 8);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = COMBO.parseRows(S.t1);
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
    const host = view.querySelector('#cb-colors');
    if (!host) return;
    host.innerHTML = colorRows();
    host.querySelectorAll('[data-cb-color]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!S.style.colors) {
          S.style.colors = S.data ? S.data.groups.map((__, i) => COMBO.PALETTE[i % COMBO.PALETTE.length]) : COMBO.PALETTE.slice();
        }
        S.style.colors[+el.dataset.cbColor] = el.value;
        paint();
      });
    });
  }

  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(COMBO.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    const lastPcts = d.groups.map((g) => Math.round(g.v[d.nCat - 1] / (d.totals[d.nCat - 1] || 1) * 100));
    ui.setChips('<span class="chip ok">组 <b>' + d.groups.length + '</b></span>'
      + '<span class="chip">类别 <b>' + d.nCat + '</b></span>'
      + '<span class="chip">末期总量 <b>' + d.totals[d.nCat - 1] + '</b></span>'
      + '<span class="chip">占比 <b>' + lastPcts.join(' / ') + '</b></span>');
    ui.setStatus(d.groups.length + ' 组堆叠面积，' + d.nCat + ' 个类别；右侧柱显示末期构成。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#cb-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#cb-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/combo/demo_data.json')).json();
      setT1(d.rows, '示例数据（A~F 逐月变化）');
      view.querySelector('#cb-msg').innerHTML = '示例数据：6 组（A~F）× 5 个月份（Jan~May）。'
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
  view.querySelector('#cb-pick').addEventListener('click', () => view.querySelector('#cbd-drop').click());
  view.querySelector('#cb-demo').addEventListener('click', loadDemo);
  view.querySelector('#cb-run').addEventListener('click', run);
  view.querySelector('#cb-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(COMBO.toCsv(S.data), 'combo_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#cb-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#cb-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#cb-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom(); rebuildColors();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#cb-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.combo.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#cb-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#cbd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());

  ui.onExport(() => 'combo_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.combo.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
