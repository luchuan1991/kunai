/* 四象限图页面（科研作图 → 点图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片分组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 * 数据 3 列：group、X、Y；十字分割默认取中位数，可手工指定。
 */
Pages.tool_quad = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, QUAD.DEFAULT_STYLE, { colors: null }) };
  const ui = TK.shell(view, {
    title: it.name || '四象限图',
    sub: '3 列 group/X/Y：以十字线分四象限，每组一条彩色折线，组名标在曲线外侧',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="qd-name">文件名</label>'
    + '<input id="qd-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="qd-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="qd-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="qdd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">三列：A=组名、B=X、C=Y。'
    + '同一组的行按行序连成一条折线。首行是列名。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="qd-dims" style="margin:0"></span></div>'
    + '<div id="qd-grid"></div>'
    + '<div class="tk-hint" id="qd-msg">三列数据：组名 + X + Y。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="qd-run">上传</button>'
    + '<button class="btn sm" id="qd-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  function colorRows() {
    if (!S.data) return '<div class="tk-hint">先载入数据。</div>';
    const pal = QUAD.PALETTES[S.style.palette] || QUAD.PALETTES.quad;
    let h = '';
    S.data.groups.forEach((g, i) => {
      const raw = (S.style.colors && S.style.colors[i]) || pal[i % pal.length];
      h += '<div class="tk-field" style="gap:6px"><label style="width:76px;flex:0 0 76px;overflow:hidden;'
        + 'text-overflow:ellipsis;white-space:nowrap">' + TK.esc(g.name) + '</label>'
        + '<input type="color" class="qd-color" data-qd-color="' + i + '" value="' + escColor(raw)
        + '" style="width:56px;flex:0 0 56px;height:30px;border:1px solid #d7dce6;'
        + 'border-radius:5px;padding:2px;background:#fff;cursor:pointer"></div>';
    });
    return h + '<div class="tk-hint" style="margin-top:6px">每组单独改颜色；组名与曲线同色。</div>';
  }
  function escColor(c) { return String(c || '#4e79a7').replace(/"/g, ''); }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({ key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }] }, S.style.font)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 8, max: 18, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 9, max: 20, step: 0.5 }, S.style.axisTitleSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="qd-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('图形设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: '留空则不画' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: '留空则不画' }, S.style.ylab)
      + TK.field({ key: 'style.splitX', label: '竖直分割线 X', type: 'number', num: true, step: 1,
        ph: '留空取中位数' }, S.style.splitX)
      + TK.field({ key: 'style.splitY', label: '水平分割线 Y', type: 'number', num: true, step: 1,
        ph: '留空取中位数' }, S.style.splitY)
      + TK.field({ key: 'style.line', label: '连接折线', type: 'switch', tip: '关闭只留散点。' }, S.style.line)
      + TK.field({ key: 'style.pt', label: '散点大小', type: 'range', min: 1, max: 7, step: 0.2 }, S.style.pt)
      + TK.field({ key: 'style.lw', label: '线条粗细', type: 'range', min: 0.6, max: 4, step: 0.2 }, S.style.lw)
      + TK.field({ key: 'style.bg', label: '象限底色', type: 'switch' }, S.style.bg)
      + TK.field({ key: 'style.bgAlpha', label: '底色深浅', type: 'range', min: 0.2, max: 1, step: 0.02 }, S.style.bgAlpha)
      + TK.field({ key: 'style.corner', label: '四角文字', type: 'switch' }, S.style.corner)
      + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid), true)
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(QUAD.PALETTE_NAMES).map((k) => ({ v: k, t: QUAD.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="qd-colors">' + colorRows() + '</div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height))
    + sec('象限文字',
      TK.field({ key: 'style.cLT', label: '左上', type: 'text' }, S.style.cLT)
      + TK.field({ key: 'style.cRT', label: '右上', type: 'text' }, S.style.cRT)
      + TK.field({ key: 'style.cLB', label: '左下', type: 'text' }, S.style.cLB)
      + TK.field({ key: 'style.cRB', label: '右下', type: 'text' }, S.style.cRB)
      + TK.field({ key: 'style.cornerSize', label: '字号', type: 'range', min: 8, max: 20, step: 0.5 }, S.style.cornerSize))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="qd-preset">参数复原</button>'
    + '<button class="btn sm primary" id="qd-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：以一条竖线和一条横线把平面切成四个象限，'
      + '每个象限给一层极浅的底色和一句角标（默认"紧急的 / 重要的 / 不重要 / 不紧急"，可改）。'
      + '每组数据连成一条彩色折线，组名直接标在该组离中心最远的那一点外侧。</p>'
    + '<p><b>数据格式</b>：三列，顺序固定为 group（组名）、X、Y。同一组的行按行序连成折线；'
      + '组名可以是字符也可以是数值；缺 X 或 Y 的行跳过。</p>'
    + '<p><b>分割线怎么定</b>：默认取全样本 X / Y 的中位数（抗异常值），'
      + '也可以在「图形设置」里填具体数值改成业务阈值（比如 X=100）。</p>'
    + '<p><b>读图口径</b>：点的位置是两个变量的取值，折线的走向是组内观测顺序，'
      + '不代表时间先后，除非你的行序本身就是时间序。象限归属只是相对分割线而言，'
      + '换个阈值结论可能变，报告里要写清阈值。</p>'
    + '<p><b>边界</b>：这是可视化，不是聚类或显著性结论；象限计数差异需另行检验。</p>'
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
    const nCol = Math.min(head.length, 6);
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
    const el = view.querySelector('#qd-grid');
    const dims = view.querySelector('#qd-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = QUAD.parseRows(S.t1);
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
    const host = view.querySelector('#qd-colors');
    if (!host) return;
    host.innerHTML = colorRows();
    host.querySelectorAll('[data-qd-color]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!S.style.colors) {
          const pal = QUAD.PALETTES[S.style.palette] || QUAD.PALETTES.quad;
          S.style.colors = S.data ? S.data.groups.map((__, i) => pal[i % pal.length]) : pal.slice();
        }
        S.style.colors[+el.dataset.qdColor] = el.value;
        paint();
      });
    });
  }

  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(QUAD.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    const sx = S.style.splitX == null || S.style.splitX === '' ? d.medX : +S.style.splitX;
    const sy = S.style.splitY == null || S.style.splitY === '' ? d.medY : +S.style.splitY;
    ui.setChips('<span class="chip ok">组 <b>' + d.nGroups + '</b></span>'
      + '<span class="chip">点 <b>' + d.n + '</b></span>'
      + '<span class="chip">分割 X = <b>' + sx + '</b></span>'
      + '<span class="chip">分割 Y = <b>' + sy + '</b></span>');
    ui.setStatus(d.nGroups + ' 组、' + d.n + ' 个观测点；十字线在 X=' + sx + '、Y=' + sy + '。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#qd-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#qd-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/quad/demo_data.json')).json();
      setT1(d.rows, '示例数据（task 1~4）');
      view.querySelector('#qd-msg').innerHTML = '示例数据：4 组、42 个观测点，X / Y 均在 96~104。'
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
  view.querySelector('#qd-pick').addEventListener('click', () => view.querySelector('#qdd-drop').click());
  view.querySelector('#qd-demo').addEventListener('click', loadDemo);
  view.querySelector('#qd-run').addEventListener('click', run);
  view.querySelector('#qd-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(QUAD.toCsv(S.data), 'quad_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#qd-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#qd-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#qd-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom(); rebuildColors();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#qd-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.quad.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#qd-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#qdd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, (path) => {
    if (path === 'style.palette') {
      S.style.colors = null;
      rebuildColors();
    }
    paint();
  });
  ui.onExport(() => 'quad_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.quad.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
