/* 玫瑰气泡图页面（科研作图 → 基础分析）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」五组：图形颜色 / 图表设置 / 标题设置 / 坐标轴设置 / 图形大小；
 * 「图表设置」里两组列表 + 箭头，决定哪几列画成气泡、哪几列画成花瓣。
 */
Pages.tool_rosebubble = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, RBC.DEFAULT_STYLE, { scatterCols: null }),
    sel: null,
  };
  const ui = TK.shell(view, {
    title: it.name || '玫瑰气泡图',
    sub: '每一圈是一列数据，每个扇区是一行；气泡看大小，花瓣看长短',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>把表格粘进来</b></div>'
    + '<textarea class="tk-input tk-area" id="rb-text" spellcheck="false" wrap="off" style="height:132px" '
    + 'placeholder="首列组别 + 若干数值列（可带表头）：&#10;name&#9;ordinary&#9;normal&#9;good&#10;日本&#9;29&#9;3&#9;36"></textarea>'
    + '<div class="tk-drop" id="rb-drop" style="margin-top:6px">或拖入 / 点击选择文件（csv、txt、xlsx、xls）</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="rb-run">开始做图</button>'
    + '<button class="btn sm" id="rb-demo">示例数据</button>'
    + '<button class="btn sm" id="rb-csv">导出数据表</button></div>'
    + '<div class="tk-hint" id="rb-msg">首列必须是组别（决定扇区数），其余列每列一圈；'
    + '建议 4–7 列，数值量级接近，否则小的那圈会被压扁。</div>'
    + '<div id="rb-grid"></div>');

  /* ---------------- 页签 2：图形设置（五组） ---------------- */
  let secSeq = 0;
  function sec(title, body) {
    return '<details class="wsec"' + (secSeq++ === 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const LIST_LABEL = '<div class="tk-sec" style="margin:2px 0 6px"><b>请选择图形展示形式</b></div>';

  ui.pane('图形设置',
    sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        tip: '按列（圈）着色，由内到外依次取色。',
        options: Object.keys(RBC.PALETTE_NAMES).map((k) => ({ v: k, t: RBC.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + TK.field({
        key: 'style.opacity', label: '气泡/花瓣透明度', type: 'range', min: 0.4, max: 1, step: 0.02,
      }, S.style.opacity))
    + sec('图表设置',
      LIST_LABEL
      + '<div style="display:flex;gap:6px;align-items:stretch">'
      + '<div style="flex:1;min-width:0">'
      + '<div class="tk-hint" style="margin:0 0 4px">散点图 <span id="rb-nb">0</span></div>'
      + '<div id="rb-list-bubble" class="rb-list"></div></div>'
      + '<div style="display:flex;flex-direction:column;justify-content:center;gap:6px">'
      + '<button class="btn sm" id="rb-to-bar" title="移到柱状图" style="width:34px">→</button>'
      + '<button class="btn sm" id="rb-to-bubble" title="移到散点图" style="width:34px">←</button></div>'
      + '<div style="flex:1;min-width:0">'
      + '<div class="tk-hint" style="margin:0 0 4px">柱状图 <span id="rb-nr">0</span></div>'
      + '<div id="rb-list-bar" class="rb-list"></div></div></div>'
      + '<div class="tk-hint" style="margin-top:6px">点一行选中（可多选），再点箭头移动；双击行直接搬过去。</div>'
      + '<div class="tk-sec" style="margin-top:12px"><b>轴样式</b></div>'
      + TK.field({ key: 'style.axisShow', label: '是否显示组别标签', type: 'switch' }, S.style.axisShow)
      + TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times New Roman' },
          { v: 'Microsoft YaHei', t: '微软雅黑' }],
      }, S.style.font)
      + TK.field({ key: 'style.axisLabelColor', label: '标签颜色', type: 'color' }, S.style.axisLabelColor)
      + TK.field({ key: 'style.labelSize', label: '字号选择', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({
        key: 'style.track', label: '花瓣圈铺底带', type: 'switch',
        tip: '给柱状圈的整圈垫一层淡色，能看出圈的范围，但圈多时会显得糊。',
      }, S.style.track))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="rb-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('坐标轴设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: '如 类别' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: '如 数值' }, S.style.ylab)
      + TK.field({ key: 'style.ringGrid', label: '显示圈网格', type: 'switch' }, S.style.ringGrid)
      + TK.field({ key: 'style.ringGridColor', label: '网格颜色', type: 'color' }, S.style.ringGridColor)
      + TK.field({
        key: 'style.showRingName', label: '圈内标列名', type: 'switch',
        tip: '12 点方向把每圈列名写在圈里，适合不做图例直接看图。',
      }, S.style.showRingName)
      + TK.field({ key: 'style.gap', label: '扇区间隙', type: 'range', min: 0.5, max: 0.98, step: 0.02 }, S.style.gap))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 15, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.showVal', label: '标数值', type: 'switch' }, S.style.showVal)
      + TK.field({ key: 'style.valSize', label: '数值字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.valSize)
      + TK.field({
        key: 'style.hideTinyVal', label: '小气泡隐藏数值', type: 'switch',
        tip: '气泡小到装不下数字时不再外挂数字，避免一圈都是碎数字；关掉则全部外挂。',
      }, S.style.hideTinyVal))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 460 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 420 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="rb-preset">参数复原</button>'
    + '<button class="btn sm primary" id="rb-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：把圆等分成 N 个扇区（每个扇区 = 数据里的一行，比如一个国家），'
      + '再沿半径分 K 圈（每一圈 = 数据里的一列，比如一个评价等级）。'
      + '每个格子既可以画成<b>气泡</b>（大小 ∝ 数值），也可以画成<b>花瓣</b>（从内缘沿半径长出来，长度 ∝ 数值）。</p>'
    + '<p><b>怎么读</b>：同一圈里横着比 = 不同组别在该指标上的差异；同一扇区里竖着看 = '
      + '同一个组别在各指标间的构成。气泡和花瓣混排时，两者共用一把尺（全局最大值），所以直接比大小是成立的。</p>'
    + '<p><b>数据格式</b>：首列必须是组别（决定扇区数，建议 8–30 行），'
      + '其余列每列一圈；列数建议 4–7，<b>各列数值量级要接近</b> —— 共享比例尺下，'
      + '量级差一个数量级的列会整圈被压成一点点。</p>'
    + '<p><b>格式怎么定</b>：默认前两列和最后一列画气泡、中间列画花瓣（6 列时正好 3+3）。'
      + '在「图形设置 → 图表设置」里点中列名再按箭头即可互换 —— 通常让<b>要突出对比的列用气泡</b>，'
      + '<b>要看构成比例的列用花瓣</b>。</p>'
    + '<p><b>边界</b>：圆环角度只表示分类、不表示数值，扇区永远等宽；'
      + '环形排列会让相邻扇区看起来"更像"，这会诱导视觉上的聚类印象，'
      + '所以组别顺序建议按业务含义排（如地理顺序、数值排序），不要随机。'
      + '图形本身不含统计检验，不能据此宣称组间差异显著。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, numTxt) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:150px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numTxt ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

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
    const el = view.querySelector('#rb-grid');
    const dims = view.querySelector('#rb-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1, 6);
  }

  /* ---------------- 列表（散点 / 柱状 互转） ---------------- */
  function scatterList() {
    if (!S.style.scatterCols || !S.style.scatterCols.length) {
      S.style.scatterCols = S.data ? RBC.defaultScatter(S.data.cols) : [];
    }
    /* 只保留仍存在的列 */
    if (S.data) S.style.scatterCols = S.style.scatterCols.filter((c) => S.data.cols.indexOf(c) >= 0);
    return S.style.scatterCols;
  }

  function renderLists() {
    const eb = view.querySelector('#rb-list-bubble');
    const er = view.querySelector('#rb-list-bar');
    if (!eb || !er || !S.data) {
      if (eb) eb.innerHTML = '<div class="rb-empty">先载入数据</div>';
      if (er) er.innerHTML = '<div class="rb-empty">先载入数据</div>';
      return;
    }
    const sc = scatterList();
    const bubbles = S.data.cols.filter((c) => sc.indexOf(c) >= 0);
    const bars = S.data.cols.filter((c) => sc.indexOf(c) < 0);
    const row = (name, side, i) => '<div class="rb-item'
      + (S.sel && S.sel.side === side && S.sel.i === i ? ' on' : '')
      + '" data-side="' + side + '" data-i="' + i + '">'
      + '<i class="rb-dot" style="background:' + RBC.PALETTES[S.style.palette][S.data.cols.indexOf(name)
        % RBC.PALETTES[S.style.palette].length] + '"></i>' + TK.esc(name) + '</div>';
    eb.innerHTML = bubbles.map((n, i) => row(n, 'bubble', i)).join('') || '<div class="rb-empty">空</div>';
    er.innerHTML = bars.map((n, i) => row(n, 'bar', i)).join('') || '<div class="rb-empty">空</div>';
    const nb = view.querySelector('#rb-nb'), nr = view.querySelector('#rb-nr');
    if (nb) nb.textContent = bubbles.length;
    if (nr) nr.textContent = bars.length;
    view.querySelectorAll('.rb-item').forEach((el) => {
      el.addEventListener('click', () => {
        const side = el.dataset.side, i = +el.dataset.i;
        S.sel = (S.sel && S.sel.side === side && S.sel.i === i) ? null : { side: side, i: i };
        renderLists();
      });
      el.addEventListener('dblclick', () => { move(side === 'bubble' ? 'toBar' : 'toBubble', el.dataset.side, +el.dataset.i); });
    });
  }

  function move(dir, side, idx) {
    if (!S.data) { Tools.toast('先载入数据', true); return; }
    const sc = scatterList().slice();
    const bubbles = S.data.cols.filter((c) => sc.indexOf(c) >= 0);
    const bars = S.data.cols.filter((c) => sc.indexOf(c) < 0);
    if (dir === 'toBar') {
      const name = bubbles[idx != null ? idx : (S.sel && S.sel.side === 'bubble' ? S.sel.i : -1)];
      if (!name) { Tools.toast('先在「散点图」里点中一列', true); return; }
      S.style.scatterCols = sc.filter((c) => c !== name);
    } else {
      const name = bars[idx != null ? idx : (S.sel && S.sel.side === 'bar' ? S.sel.i : -1)];
      if (!name) { Tools.toast('先在「柱状图」里点中一列', true); return; }
      S.style.scatterCols = S.data.cols.filter((c) => sc.indexOf(c) >= 0 || c === name);
    }
    S.sel = null;
    renderLists();
    paint();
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
    const ta = view.querySelector('#rb-text');
    const text = ta ? ta.value : '';
    try {
      S.t1 = parseText(text);
      S.data = RBC.parseRows(S.t1);
      if (!S.style.scatterCols || !S.style.scatterCols.length) {
        S.style.scatterCols = RBC.defaultScatter(S.data.cols);
      }
      renderLists();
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
      ui.setPlot(RBC.render(S.data, S.style));
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    const sc = scatterList();
    const nb = d.cols.filter((c) => sc.indexOf(c) >= 0).length;
    ui.setChips('<span class="chip ok">扇区 <b>' + d.n + '</b></span>'
      + '<span class="chip">圈层 <b>' + d.k + '</b></span>'
      + '<span class="chip">气泡 <b>' + nb + '</b> · 花瓣 <b>' + (d.k - nb) + '</b></span>'
      + '<span class="chip">最大 <b>' + d.vmax + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.n + ' 个扇区 × ' + d.k + ' 圈（' + d.cols.join(' / ') + '）；'
      + '所有圈共用比例尺，全局最大值 ' + d.vmax + '。'
      + (d.k - nb) + ' 圈画成花瓣、' + nb + ' 圈画成气泡。');
  }

  /* ---------------- 数据入口 ---------------- */
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/rosebubble/demo_data.json')).json();
      const text = d.rows.map((r) => r.join('\t')).join('\n');
      const ta = view.querySelector('#rb-text');
      if (ta) ta.value = text;
      S.style.scatterCols = null;
      renderGrid();
      run();
      const msg = view.querySelector('#rb-msg');
      if (msg) msg.innerHTML = '示例数据：' + (d.rows.length - 1) + ' 个国家 × '
        + (d.rows[0].length - 1) + ' 个等级（ordinary / normal / good / fine / tiptop / special）。';
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      const text = rows.map((r) => r.join('\t')).join('\n');
      const ta = view.querySelector('#rb-text');
      if (ta) ta.value = text;
      S.style.scatterCols = null;
      renderGrid();
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#rb-run').addEventListener('click', run);
  view.querySelector('#rb-demo').addEventListener('click', loadDemo);
  view.querySelector('#rb-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(RBC.toCsv(S.data), 'rose_bubble_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#rb-to-bar').addEventListener('click', () => move('toBar'));
  view.querySelector('#rb-to-bubble').addEventListener('click', () => move('toBubble'));
  view.querySelector('#rb-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#rb-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#rb-preset').addEventListener('click', () => {
    const keep = S.style.scatterCols ? S.style.scatterCols.slice() : null;
    S.style = JSON.parse(JSON.stringify(PRESET));
    S.style.scatterCols = keep;
    syncDom();
    renderLists();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#rb-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.rosebubble.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#rb-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#rb-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => { renderLists(); paint(); });

  ui.onExport(() => 'rose_bubble_' + Tools.stamp());

  (async function init() {
    renderGrid();
    renderLists();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.rosebubble.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
