/* 标准折线图页面（科研作图 → 折线类）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片分组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 * 数据：A 列 X 刻度或标签，B 列起每列一个系列；首行是系列名。
 */
Pages.tool_line = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, LINE.DEFAULT_STYLE, { colors: null }) };
  const ui = TK.shell(view, {
    title: it.name || '标准折线图',
    sub: 'A 列 X，B 列起每列一个系列：平滑曲线 + 方块点 + 点值标签',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ln-name">文件名</label>'
    + '<input id="ln-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ln-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ln-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="lnd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">A 列是 X 刻度或标签（数字/文字都行），'
    + 'B 列起每列一个系列；首行写系列名。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ln-dims" style="margin:0"></span></div>'
    + '<div id="ln-grid"></div>'
    + '<div class="tk-hint" id="ln-msg">行数列数都不限。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ln-run">上传</button>'
    + '<button class="btn sm" id="ln-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0 || k === 3) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  function colorRows() {
    if (!S.data) return '<div class="tk-hint">先载入数据。</div>';
    const pal = LINE.PALETTES[S.style.palette] || LINE.PALETTES.pastel;
    let h = '';
    S.data.names.forEach((nm, i) => {
      const line = (S.style.colors && S.style.colors[i]) || pal[i % pal.length];
      const mark = (S.style.marks && S.style.marks[i]) || line;
      h += '<div class="tk-field" style="gap:6px"><label style="width:70px;flex:0 0 70px;overflow:hidden;'
        + 'text-overflow:ellipsis;white-space:nowrap">' + TK.esc(nm) + '：</label>'
        + '<input type="color" data-ln-col="' + i + '" data-kind="line" value="' + escColor(line)
        + '" title="线条颜色" style="width:52px;flex:0 0 52px;height:28px;border:1px solid #d7dce6;'
        + 'border-radius:5px;padding:2px;background:#fff;cursor:pointer">'
        + '<input type="color" data-ln-col="' + i + '" data-kind="mark" value="' + escColor(mark)
        + '" title="标记颜色" style="width:52px;flex:0 0 52px;height:28px;border:1px solid #d7dce6;'
        + 'border-radius:5px;padding:2px;background:#fff;cursor:pointer"></div>';
    });
    return h + '<div class="tk-row" style="margin-top:8px">'
      + '<button class="btn sm" id="ln-rand">随机变色</button></div>'
      + '<div class="tk-hint" style="margin-top:6px">左侧色块是线条色，右侧是标记点颜色。</div>';
  }
  function escColor(c) { return String(c || '#4e79a7').replace(/"/g, ''); }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({ key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }] }, S.style.font)
      + TK.field({ key: 'style.labelSize', label: '刻度字号', type: 'range', min: 8, max: 18, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 9, max: 20, step: 0.5 }, S.style.axisTitleSize)
      + TK.field({ key: 'style.valueSize', label: '点值字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.valueSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="ln-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('图形设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: '留空则不画' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: '留空则不画' }, S.style.ylab)
      + TK.field({ key: 'style.lw', label: '线条粗细', type: 'range', min: 0.8, max: 4, step: 0.2 }, S.style.lw)
      + TK.field({ key: 'style.smooth', label: '平滑曲线', type: 'switch',
        tip: '关闭则直连各点。' }, S.style.smooth)
      + TK.field({ key: 'style.marker', label: '方块点大小', type: 'range', min: 0, max: 9, step: 0.2,
        tip: '0 表示不画方块。' }, S.style.marker)
      + TK.field({ key: 'style.valueLabel', label: '点值标签', type: 'switch' }, S.style.valueLabel)
      + TK.field({ key: 'style.xMode', label: 'X 轴类型', type: 'select',
        tip: '等距：刻度间距均匀（原卡片口径）；数值：按 X 实际数值映射。',
        options: [{ v: 'category', t: '等距类别轴' }, { v: 'numeric', t: '数值轴' }] }, S.style.xMode)
      + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.xRotate', label: 'X 标签旋转', type: 'range', min: 0, max: 90, step: 5 }, S.style.xRotate)
      + TK.field({ key: 'style.tension', label: '平滑强度', type: 'range', min: 0, max: 1.6, step: 0.1 }, S.style.tension))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(LINE.PALETTE_NAMES).map((k) => ({ v: k, t: LINE.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="ln-colors">' + colorRows() + '</div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height)
      + TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendPos', label: '图例位置', type: 'select',
        options: [{ v: 'right', t: '右侧竖排' }, { v: 'bottom', t: '底部横排' }] }, S.style.legendPos)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 8, max: 18, step: 0.5 }, S.style.legendSize))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ln-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ln-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：最标准的折线图——A 列是横轴刻度，B 列起每列一个系列，'
      + '每个系列连成一条折线。适合看多组指标随同一个 X（时间、剂量、编号）的变化趋势，'
      + '并直接比较不同系列的相对高低。</p>'
    + '<p><b>数据格式</b>：行数列数都不限。首行是系列名（A1 可写成 name / X）；'
      + 'A 列是 X 刻度，数字或文字都可以；B 列起每列是该系列对应 X 的数值，缺格留空即可断开。</p>'
    + '<p><b>X 轴两种口径</b>：<br>'
      + '· 等距类别轴（默认）：刻度间距均匀，适合 X 不连续或为文字的情况，也是原卡片的口径；<br>'
      + '· 数值轴：按 X 的实际数值线性映射，X 间距差异大时才用。</p>'
    + '<p><b>读图口径</b>：平滑曲线用 Catmull-Rom 转贝塞尔，曲线严格经过每个数据点，'
      + '只是为了好看，不新增数据。方块点上的数值是原始值。</p>'
    + '<p><b>边界</b>：折线的高低是数值本身，不代表统计显著性；跨系列比较请看误差或检验结果。</p>'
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

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, 8);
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
    const el = view.querySelector('#ln-grid');
    const dims = view.querySelector('#ln-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = LINE.parseRows(S.t1);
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
    const host = view.querySelector('#ln-colors');
    if (!host) return;
    host.innerHTML = colorRows();
    host.querySelectorAll('[data-ln-col]').forEach((el) => {
      el.addEventListener('input', () => {
        const i = +el.dataset.lnCol;
        const pal = LINE.PALETTES[S.style.palette] || LINE.PALETTES.pastel;
        if (!S.style.colors) {
          S.style.colors = S.data ? S.data.names.map((__, k) => pal[k % pal.length]) : pal.slice();
          S.style.marks = S.style.colors.slice();
        }
        if (el.dataset.kind === 'mark') {
          if (!S.style.marks) S.style.marks = S.style.colors.slice();
          S.style.marks[i] = el.value;
        } else {
          S.style.colors[i] = el.value;
        }
        paint();
      });
    });
    const rb = host.querySelector('#ln-rand');
    if (rb) {
      rb.addEventListener('click', () => {
        if (!S.data) return;
        const rnd = () => '#' + Array.from({ length: 3 }, () => {
          const v = 70 + Math.floor(Math.random() * 140);
          return Math.min(255, v).toString(16).padStart(2, '0');
        }).join('');
        S.style.colors = S.data.names.map(rnd);
        S.style.marks = S.style.colors.slice();
        rebuildColors();
        paint();
      });
    }
  }

  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(LINE.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">系列 <b>' + d.nSeries + '</b></span>'
      + '<span class="chip">X <b>' + d.nX + '</b> 点</span>'
      + '<span class="chip">' + d.xs[0] + ' → ' + d.xs[d.xs.length - 1] + '</span>'
      + '<span class="chip">Y <b>' + d.ymin + '–' + d.ymax + '</b></span>');
    ui.setStatus(d.nSeries + ' 个系列、' + d.nX + ' 个 X 点；' + (S.style.smooth ? '平滑曲线' : '直连折线') + '。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#ln-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#ln-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/line/demo_data.json')).json();
      setT1(d.rows, '示例数据（A~F 六系列）');
      view.querySelector('#ln-msg').innerHTML = '示例数据：6 个 X（12/15/18/20/21/22）× 6 个系列（A~F），'
        + 'Y 80~200。换自己的数据点「选择文件」或直接拖进来。';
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
  view.querySelector('#ln-pick').addEventListener('click', () => view.querySelector('#lnd-drop').click());
  view.querySelector('#ln-demo').addEventListener('click', loadDemo);
  view.querySelector('#ln-run').addEventListener('click', run);
  view.querySelector('#ln-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(LINE.toCsv(S.data), 'line_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#ln-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#ln-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ln-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom(); rebuildColors();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ln-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.line.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#ln-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#lnd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, (path) => {
    if (path === 'style.palette') {
      S.style.colors = null; S.style.marks = null;
      rebuildColors();
    }
    paint();
  });
  ui.onExport(() => 'line_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.line.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
