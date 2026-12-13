/* 复合连线柱状图页面（数据作图 → 基础分析 → 柱状/条形）
 *
 * 两张表：数据一 = 柱（左轴），数据二 = 折线（右轴 %）。
 * 图形设置五组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 */
Pages.tool_comboline = function (view, it) {
  const S = {
    rowsB: null, rowsL: null, model: null,
    style: Object.assign({}, CLB.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '复合连线柱状图',
    sub: '柱看左轴、线看右轴，两条尺别混着读',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>数据一（柱状图，左轴）</b></div>'
    + '<textarea class="tk-input tk-area" id="cl-bars" spellcheck="false" wrap="off" style="height:120px" '
    + 'placeholder="首列 X，其余每列一组柱：&#10;X&#9;a&#9;b&#9;c&#10;12&#9;142&#9;110&#9;120"></textarea>'
    + '<div class="tk-drop" id="cl-drop-b" style="margin-top:4px">拖入 / 点击选择柱表（csv、txt、xlsx、xls）</div>'
    + '<div class="tk-sec" style="margin-top:14px"><b>数据二（折线，右轴 %）</b></div>'
    + '<textarea class="tk-input tk-area" id="cl-lines" spellcheck="false" wrap="off" style="height:104px" '
    + 'placeholder="首列 X（与数据一一致），其余每列一条折线：&#10;X&#9;Line1&#9;Line2&#9;Line3&#10;12&#9;0.18&#9;0.12&#9;0.11"></textarea>'
    + '<div class="tk-drop" id="cl-drop-l" style="margin-top:4px">拖入 / 点击选择折线表（csv、txt、xlsx、xls）</div>'
    + '<div class="tk-row" style="margin-top:10px"><button class="btn sm primary" id="cl-run">开始做图</button>'
    + '<button class="btn sm" id="cl-demo">示例数据</button>'
    + '<button class="btn sm" id="cl-csv">导出数据表</button></div>'
    + '<div class="tk-hint" id="cl-msg">两张表的首列要一致；折线表写 0.18 按 18% 处理，写 18 也按 18% 处理。</div>'
    + '<div id="cl-grid"></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body) {
    return '<details class="wsec"' + (secSeq++ === 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times New Roman' },
          { v: 'Microsoft YaHei', t: '微软雅黑' }],
      }, S.style.font)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.xSize', label: 'X 标签字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.xSize)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.axisTitleSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="cl-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('图形设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: 'X Label' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: '左轴标题（柱）', type: 'text', ph: 'Bar Value' }, S.style.ylab)
      + TK.field({ key: 'style.rlab', label: '右轴标题（线）', type: 'text', ph: 'Line Value' }, S.style.rlab)
      + TK.field({ key: 'style.barRatio', label: '组宽比例', type: 'range', min: 0.3, max: 0.95, step: 0.02 }, S.style.barRatio)
      + TK.field({ key: 'style.barGap', label: '组内柱间隙', type: 'range', min: 0, max: 0.4, step: 0.01 }, S.style.barGap)
      + TK.field({ key: 'style.lineW', label: '折线粗细', type: 'range', min: 0.8, max: 4, step: 0.1 }, S.style.lineW)
      + TK.field({ key: 'style.markR', label: '标记大小', type: 'range', min: 2, max: 8, step: 0.2 }, S.style.markR)
      + TK.field({ key: 'style.tickCount', label: '刻度数量', type: 'range', min: 3, max: 10, step: 1 }, S.style.tickCount)
      + TK.field({ key: 'style.grid', label: '横向网格', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend))
    + sec('图形颜色',
      TK.field({
        key: 'style.barScheme', label: '柱配色方案', type: 'select',
        options: Object.keys(CLB.BAR_NAMES).map((k) => ({ v: k, t: CLB.BAR_NAMES[k] })),
      }, S.style.barScheme)
      + TK.field({
        key: 'style.lineScheme', label: '折线配色方案', type: 'select',
        options: Object.keys(CLB.LINE_NAMES).map((k) => ({ v: k, t: CLB.LINE_NAMES[k] })),
      }, S.style.lineScheme)
      + '<div id="cl-colors" style="margin-top:4px"></div>'
      + '<div class="tk-row"><button class="btn sm" id="cl-reset-color">按方案取色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 600 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 340 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="cl-preset">参数复原</button>'
    + '<button class="btn sm primary" id="cl-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：同一批 X（12/15/18/21/24）上，左侧分组柱表示各列的数值，'
      + '右侧折线表示另一套指标（通常是百分比）的趋势 —— 两张表、两把尺、同一张图。</p>'
    + '<p><b>左右轴是两把尺</b>：柱看左轴（数值），线看右轴（%）。同一屏幕高度在两侧代表的数量级'
      + '完全不同，<b>不要跨轴比长短</b>。柱状图看"谁大"，折线看"怎么变"，两者不要互相解释。</p>'
    + '<p><b>折线是离散点的连线</b>：X 是 12、15、18……这些离散取值，中间那段直线不代表测到了 13、14。'
      + '要表达连续关系，得有连续的 X。</p>'
    + '<p><b>百分比口径</b>：折线表里写 <code>0.18</code> 会自动换算成 18%，写 <code>18</code> 也按 18% 处理 —— '
      + '判定依据是整列最大值是否 ≤ 1.5。若你的比例真的超过 150%，请写成百分数。</p>'
    + '<p><b>两表对齐</b>：按首列的 X 文本匹配，顺序以柱表为准；折线表缺的 X 会在状态栏列出来。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, numTxt) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:110px;overflow:hidden;text-overflow:ellipsis;'
    + 'color:#4a5262;' + (numTxt ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows, nColMax, nRowMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:8px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 4);
    const nRow = Math.min(rows.length - 1, nRowMax || 6);
    let h = '<div style="max-height:150px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
      + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div>';
  }

  function renderGrid() {
    const el = view.querySelector('#cl-grid');
    if (!el) return;
    el.innerHTML = '<div style="display:flex;gap:10px;margin-top:10px">'
      + '<div style="flex:3"><div class="tk-hint">数据一（柱）</div>' + gridOf(S.rowsB, 4, 5) + '</div>'
      + '<div style="flex:2"><div class="tk-hint">数据二（线）</div>' + gridOf(S.rowsL, 4, 5) + '</div>'
      + '</div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function parseText(text) {
    const lines = String(text || '').replace(/\r/g, '').split('\n').filter((l) => l.trim() !== '');
    if (!lines.length) throw new Error('文本框是空的');
    const sep = lines[0].indexOf('\t') >= 0 ? '\t' : (lines[0].indexOf(',') >= 0 ? ',' : /\s+/);
    return lines.map((l) => (typeof sep === 'string' ? l.split(sep) : l.trim().split(sep)))
      .map((r) => r.map((c) => c.trim()));
  }

  function run() {
    try {
      S.rowsB = parseText(view.querySelector('#cl-bars').value);
      S.rowsL = parseText(view.querySelector('#cl-lines').value);
      S.model = CLB.build(S.rowsB, S.rowsL);
      renderGrid();
      renderColorSlots();
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.model) return;
    try {
      ui.setPlot(CLB.render(S.model, S.style));
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const m = S.model;
    ui.setChips('<span class="chip ok">X <b>' + m.bars.n + '</b></span>'
      + '<span class="chip">柱 <b>' + m.bars.nS + '</b></span>'
      + '<span class="chip">线 <b>' + (m.lines ? m.lines.nS : 0) + '</b></span>'
      + '<span class="chip">左轴 <b>0–' + Math.round(m.bars.vmax) + '</b></span>'
      + (m.lines ? '<span class="chip">右轴 <b>0–' + Math.round(m.lines.pmax) + '%</b></span>' : '')
      + (m.warns.length ? '<span class="chip warn">X 不一致</span>' : ''));
    ui.setStatus(m.bars.n + ' 个 X（' + m.bars.xs.join(' / ') + '），柱 ' + m.bars.nS + ' 组、折线 '
      + (m.lines ? m.lines.nS : 0) + ' 条；左轴量柱、右轴量百分比（'
      + (m.lines ? '折线原始值 ' + (m.lines.scale === 100 ? '按比例 ×100' : '按百分数读') : '无折线') + '）'
      + (m.warns.length ? '；' + m.warns.join('；') : '') + '。');
  }

  /* ---------------- 颜色槽 ---------------- */
  function renderColorSlots() {
    const box = view.querySelector('#cl-colors');
    if (!box || !S.model) return;
    let h = '<div class="tk-hint" style="margin:2px 0 4px">柱</div>';
    S.model.bars.series.forEach((s, j) => {
      h += '<div class="tk-field"><label title="' + TK.esc(s) + '">' + TK.esc(s) + '</label>'
        + '<input type="color" data-bcol="' + TK.esc(s) + '" value="' + CLB.barColor(S.style, s, j) + '" '
        + 'style="width:44px;height:22px;padding:0;border:1px solid #d7dce6;border-radius:4px;background:#fff"></div>';
    });
    if (S.model.lines) {
      h += '<div class="tk-hint" style="margin:8px 0 4px">折线</div>';
      S.model.lines.series.forEach((s, j) => {
        h += '<div class="tk-field"><label title="' + TK.esc(s) + '">' + TK.esc(s) + '</label>'
          + '<input type="color" data-lcol="' + TK.esc(s) + '" value="' + CLB.lineColor(S.style, s, j) + '" '
          + 'style="width:44px;height:22px;padding:0;border:1px solid #d7dce6;border-radius:4px;background:#fff"></div>';
      });
    }
    box.innerHTML = h;
    box.querySelectorAll('[data-bcol]').forEach((el) => {
      el.addEventListener('input', () => {
        S.style.barColors = Object.assign({}, S.style.barColors);
        S.style.barColors[el.dataset.bcol] = el.value;
        paint();
      });
    });
    box.querySelectorAll('[data-lcol]').forEach((el) => {
      el.addEventListener('input', () => {
        S.style.lineColors = Object.assign({}, S.style.lineColors);
        S.style.lineColors[el.dataset.lcol] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 数据入口 ---------------- */
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/comboline/demo_data.json')).json();
      view.querySelector('#cl-bars').value = d.bars.map((r) => r.join('\t')).join('\n');
      view.querySelector('#cl-lines').value = d.lines.map((r) => r.join('\t')).join('\n');
      const msg = view.querySelector('#cl-msg');
      if (msg) msg.innerHTML = '示例数据：' + (d.bars.length - 1) + ' 个 X；柱 '
        + (d.bars[0].length - 1) + ' 组、折线 ' + (d.lines[0].length - 1) + ' 条。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file, which) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      view.querySelector(which === 'bars' ? '#cl-bars' : '#cl-lines').value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#cl-run').addEventListener('click', run);
  view.querySelector('#cl-demo').addEventListener('click', loadDemo);
  view.querySelector('#cl-csv').addEventListener('click', () => {
    if (!S.model) { Tools.toast('还没有结果', true); return; }
    Tools.download(CLB.toCsv(S.model), 'combo_line_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#cl-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#cl-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  view.querySelector('#cl-reset-color').addEventListener('click', () => {
    S.style.barColors = {};
    S.style.lineColors = {};
    renderColorSlots();
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#cl-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorSlots();
    if (S.model) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#cl-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.comboline.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#cl-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#cl-drop-b'), '.xlsx,.xls,.csv,.tsv,.txt', (f) => ingest(f, 'bars'));
  Tools.dropzone(view.querySelector('#cl-drop-l'), '.xlsx,.xls,.csv,.tsv,.txt', (f) => ingest(f, 'lines'));

  ui.bind(S, (path) => {
    if (path === 'style.barScheme') S.style.barColors = {};
    if (path === 'style.lineScheme') S.style.lineColors = {};
    if (path === 'style.barScheme' || path === 'style.lineScheme') renderColorSlots();
    paint();
  });

  ui.onExport(() => 'combo_line_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.comboline.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
