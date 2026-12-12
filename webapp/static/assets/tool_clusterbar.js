/* 簇状柱形图页面（科研作图 → 基础分析 → 柱状/条形）
 *
 * 版式对齐平台卡片：三页签「上传数据 / 图形设置 / 说明」，
 * 图形设置六组：图形颜色 / 标题设置 / 标签设置 / 坐标轴设置 / 图例设置 / 图形大小。
 */
Pages.tool_clusterbar = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, CBR.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '簇状柱形图',
    sub: '母柱装子柱：灰柱是合计，彩柱是明细',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>把表格粘进来</b></div>'
    + '<textarea class="tk-input tk-area" id="cz-text" spellcheck="false" wrap="off" style="height:140px" '
    + 'placeholder="三列：子柱 / 母柱 / 数值（可带表头）：&#10;Group1&#9;Group2&#9;value&#10;A&#9;Jan&#9;35.99"></textarea>'
    + '<div class="tk-drop" id="cz-drop" style="margin-top:6px">或拖入 / 点击选择文件（csv、txt、xlsx、xls）</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="cz-run">开始做图</button>'
    + '<button class="btn sm" id="cz-demo">示例数据</button>'
    + '<button class="btn sm" id="cz-csv">导出数据表</button></div>'
    + '<div class="tk-hint" id="cz-msg">第 1 列子柱、第 2 列母柱、第 3 列数值；母柱高度由子柱求和得到，不需要"合计"行。</div>'
    + '<div id="cz-grid"></div>');

  /* ---------------- 页签 2：图形设置（六组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    return '<details class="wsec"' + ((open || secSeq++ === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图形颜色',
      TK.field({
        key: 'style.scheme', label: '配色方案', type: 'select',
        tip: '子柱一类一色，母柱统一灰；换方案会重置下面每个子柱的颜色。',
        options: Object.keys(CBR.SCHEME_NAMES).map((k) => ({ v: k, t: CBR.SCHEME_NAMES[k] })),
      }, S.style.scheme)
      + TK.field({ key: 'style.motherColor', label: '母柱颜色', type: 'color' }, S.style.motherColor)
      + '<div id="cz-colors" style="margin-top:4px"></div>'
      + '<div class="tk-row"><button class="btn sm" id="cz-reset-color">按方案取色</button></div>')
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times New Roman' },
          { v: 'Microsoft YaHei', t: '微软雅黑' }],
      }, S.style.font)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="cz-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('标签设置',
      TK.field({
        key: 'style.showMother', label: '画母柱（合计）', type: 'switch',
        tip: '关掉就只剩并排的子柱，变成普通的分组柱状图。',
      }, S.style.showMother)
      + TK.field({ key: 'style.showTotal', label: '标合计数值', type: 'switch' }, S.style.showTotal)
      + TK.field({ key: 'style.totalSize', label: '合计算号字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.totalSize)
      + TK.field({ key: 'style.showChildVal', label: '标子柱数值', type: 'switch' }, S.style.showChildVal)
      + TK.field({ key: 'style.childValSize', label: '子柱数值字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.childValSize)
      + TK.field({
        key: 'style.valDigits', label: '数值小数位', type: 'range', min: 0, max: 4, step: 1,
        tip: '平台原图用的是 4 位；改成 1–2 位更清爽，但要与正文数字对齐。',
      }, S.style.valDigits)
      + TK.field({ key: 'style.labelSize', label: '横轴标签字号', type: 'range', min: 6, max: 18, step: 0.5 }, S.style.labelSize))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: '如 月份' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: '如 数值' }, S.style.ylab)
      + TK.field({ key: 'style.tickCount', label: '刻度数量', type: 'range', min: 3, max: 10, step: 1 }, S.style.tickCount)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.grid', label: '横向网格', type: 'switch' }, S.style.grid))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 520 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height)
      + TK.field({ key: 'style.motherRatio', label: '母柱宽比例', type: 'range', min: 0.2, max: 1, step: 0.02 }, S.style.motherRatio)
      + TK.field({ key: 'style.childSpan', label: '子柱占宽比例', type: 'range', min: 0.3, max: 1, step: 0.02 }, S.style.childSpan))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="cz-preset">参数复原</button>'
    + '<button class="btn sm primary" id="cz-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：横轴是母类，每个母类先立一根宽而浅的灰柱（高度 = 该母类下所有子柱之和），'
      + '再在它前面并排画几根细彩柱（子柱明细）。一眼能同时看到"这个月总量多少"和"总量由哪几块构成"。</p>'
    + '<p><b>母柱不是表里的一行</b>：它是子柱求和算出来的，表里不需要、也不应该再放一行"合计"，'
      + '否则同一份数据会被算两遍。</p>'
    + '<p><b>三列的顺序</b>：子柱 / 母柱 / 数值。若表头写了 <code>mother</code>、<code>parent</code>、'
      + '<code>Group2</code>，程序会认出来并自动换位；否则按题面的固定顺序读。</p>'
    + '<p><b>同一个（母, 子）出现多行会求和合并</b>，状态栏会报"合并 N 对"。'
      + '合并通常是数据里本该拆开的记录撞在一起了，看到提示先回去看一下原始表。</p>'
    + '<p><b>读图自检</b>：灰柱顶端一定不低于同组最高的彩柱。如果看到灰柱比彩柱还矮，'
      + '说明该母类下有子柱被漏掉或数值为负，别直接拿去用。</p>'
    + '<p><b>颜色</b>：子柱一类一色，母柱统一灰；颜色只区分身份，不编码数值。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, numTxt) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:150px;overflow:hidden;text-overflow:ellipsis;'
    + 'color:#4a5262;' + (numTxt ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows, nColMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 3);
    const nRow = Math.min(rows.length - 1, 14);
    let h = '<div style="max-height:240px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
      + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, j === nCol - 1 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 14 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#cz-grid');
    if (el) el.innerHTML = gridOf(S.t1, 3);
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
      S.t1 = parseText(view.querySelector('#cz-text').value);
      S.data = CBR.parseRows(S.t1);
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
    if (!S.data) return;
    try {
      ui.setPlot(CBR.render(S.data, S.style));
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">母类 <b>' + d.nM + '</b></span>'
      + '<span class="chip">子柱 <b>' + d.nC + '</b></span>'
      + '<span class="chip">合计 <b>' + CBR.fmtVal(d.vmax, 1) + '</b> 以内</span>'
      + (d.merged ? '<span class="chip">合并 <b>' + d.merged + '</b> 对</span>' : '')
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nM + ' 个母类（' + d.mothers.join(' / ') + '），每个含 '
      + d.children.length + ' 个子柱；母柱 = 子柱求和，最大合计 ' + CBR.fmtVal(d.vmax, 4)
      + (d.merged ? '；同一母-子组合有 ' + d.merged + ' 对已求和合并' : '')
      + (d.skipped ? '；跳过 ' + d.skipped + ' 行缺值或空名' : '') + '。');
  }

  /* ---------------- 颜色槽 ---------------- */
  function renderColorSlots() {
    const box = view.querySelector('#cz-colors');
    if (!box || !S.data) return;
    let h = '<div class="tk-hint" style="margin:2px 0 4px">子柱颜色</div>';
    S.data.children.forEach((name, k) => {
      h += '<div class="tk-field"><label title="' + TK.esc(name) + '">' + TK.esc(name) + '</label>'
        + '<input type="color" data-gcol="' + TK.esc(name) + '" value="' + CBR.colorOf(S.style, name, k) + '" '
        + 'style="width:44px;height:22px;padding:0;border:1px solid #d7dce6;border-radius:4px;background:#fff"></div>';
    });
    box.innerHTML = h;
    box.querySelectorAll('[data-gcol]').forEach((el) => {
      el.addEventListener('input', () => {
        S.style.childColors = Object.assign({}, S.style.childColors);
        S.style.childColors[el.dataset.gcol] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 数据入口 ---------------- */
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/clusterbar/demo_data.json')).json();
      view.querySelector('#cz-text').value = d.rows.map((r) => r.join('\t')).join('\n');
      const msg = view.querySelector('#cz-msg');
      if (msg) msg.innerHTML = '示例数据：' + (d.rows.length - 1) + ' 行；4 个母类（Jan–Apr）× 4 个子柱（A–D）。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      view.querySelector('#cz-text').value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#cz-run').addEventListener('click', run);
  view.querySelector('#cz-demo').addEventListener('click', loadDemo);
  view.querySelector('#cz-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(CBR.toCsv(S.data), 'cluster_bar_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#cz-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#cz-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  view.querySelector('#cz-reset-color').addEventListener('click', () => {
    S.style.childColors = {};
    renderColorSlots();
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#cz-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorSlots();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#cz-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.clusterbar.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#cz-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#cz-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'style.scheme') {
      S.style.childColors = {};
      renderColorSlots();
    }
    paint();
  });

  ui.onExport(() => 'cluster_bar_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.clusterbar.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
