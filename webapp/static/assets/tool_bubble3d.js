/* 3D 气泡图页面（科研作图 → 基础分析 → 三维）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，图形设置四组：
 * 文本样式 / 标题设置 / 图形设置 / 图形颜色（分组配色 + 随机变色）。
 * 图上可拖拽旋转、滚轮缩放；导出的 SVG 是当前视角的静态图。
 */
Pages.tool_bubble3d = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, TBC.DEFAULT_STYLE, { groupColors: {} }),
  };
  const ui = TK.shell(view, {
    title: it.name || '3D 气泡图',
    sub: '拖拽旋转、滚轮缩放；球越大数值越大，颜色区分分组',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>把表格粘进来</b></div>'
    + '<textarea class="tk-input tk-area" id="b3-text" spellcheck="false" wrap="off" style="height:132px" '
    + 'placeholder="五列：name / x / y / z / value（可带表头）：&#10;name&#9;x&#9;y&#9;z&#9;value&#10;A&#9;130&#9;18&#9;3504&#9;8"></textarea>'
    + '<div class="tk-drop" id="b3-drop" style="margin-top:6px">或拖入 / 点击选择文件（csv、txt、xlsx、xls）</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="b3-run">开始做图</button>'
    + '<button class="btn sm" id="b3-demo">示例数据</button>'
    + '<button class="btn sm" id="b3-csv">导出数据表</button></div>'
    + '<div class="tk-hint" id="b3-msg">第 1 列分组（决定颜色）、第 2–4 列 x / y / z、第 5 列数值（决定球大小）。'
    + '坐标缺失的行整行跳过。</div>'
    + '<div id="b3-grid"></div>');

  /* ---------------- 页签 2：图形设置（四组） ---------------- */
  let secSeq = 0;
  function sec(title, body) {
    return '<details class="wsec"' + (secSeq++ === 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体更改', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times New Roman' },
          { v: 'Microsoft YaHei', t: '微软雅黑' }],
      }, S.style.font)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '请输入内容' }, S.style.title)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="b3-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('图形设置',
      '<div class="tk-sec" style="margin:2px 0 6px"><b>XY 轴设置</b></div>'
      + TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: 'X' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: 'Y' }, S.style.ylab)
      + TK.field({ key: 'style.zlab', label: 'Z 轴标题', type: 'text', ph: 'Z' }, S.style.zlab)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.axisTitleSize', label: '标题字号', type: 'range', min: 6, max: 20, step: 0.5 }, S.style.axisTitleSize)
      + '<div class="tk-sec" style="margin:10px 0 6px"><b>图形设置</b></div>'
      + TK.field({
        key: 'style.shape', label: '图形样式', type: 'select',
        tip: '球面＝带高光的立体球；平面圆＝纯色圆；方块＝方形标记。',
        options: [{ v: 'sphere', t: '球面（圆形 + 高光）' }, { v: 'circle', t: '平面圆形' }, { v: 'square', t: '方块' }],
      }, S.style.shape)
      + TK.field({
        key: 'style.azim', label: '水平视角', type: 'range', min: -180, max: 180, step: 1,
        tip: '也可以直接在图上按住拖动。',
      }, S.style.azim)
      + TK.field({ key: 'style.elev', label: '俯仰视角', type: 'range', min: 2, max: 88, step: 1 }, S.style.elev)
      + TK.field({ key: 'style.zoom', label: '缩放', type: 'range', min: 0.5, max: 2, step: 0.05 }, S.style.zoom)
      + TK.field({ key: 'style.rMin', label: '最小球半径', type: 'range', min: 2, max: 14, step: 0.5 }, S.style.rMin)
      + TK.field({ key: 'style.rMax', label: '最大球半径', type: 'range', min: 8, max: 46, step: 0.5 }, S.style.rMax)
      + TK.field({
        key: 'style.gloss', label: '球面高光', type: 'range', min: 0, max: 1, step: 0.05,
      }, S.style.gloss)
      + TK.field({ key: 'style.grid', label: '虚线网格', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.frame', label: '坐标盒边框', type: 'switch' }, S.style.frame)
      + TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 380 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 340 }, S.style.height))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        tip: '分组多于此处的自定义色槽时，按方案循环取色。',
        options: Object.keys(TBC.PALETTE_NAMES).map((k) => ({ v: k, t: TBC.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="b3-colors" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin:4px 0 8px">'
      + '<button class="btn sm" id="b3-random">随机变色</button>'
      + '<button class="btn sm" id="b3-reset-color">按方案取色</button></div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="b3-preset">参数复原</button>'
    + '<button class="btn sm" id="b3-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：每个点有三个空间坐标（x / y / z）和一个数值，'
      + '数值决定球的体积感、分组决定颜色。三维散点比二维多一个维度，代价是<b>没有唯一视角</b> —— '
      + '同一份数据换个角度，看起来的"远近关系"就变了。</p>'
    + '<p><b>操作</b>：在图上按住左键拖动旋转，滚轮缩放；也可以用右侧「水平视角 / 俯仰视角 / 缩放」精确调。'
      + '导出的 SVG / PNG / PDF / TIFF 是<b>当前视角</b>的静态图。</p>'
    + '<p><b>数据格式</b>：五列 name / x / y / z / value。分组列决定颜色，x、y、z 必须是数值，'
      + 'value 缺失按 1 处理；坐标缺失的行整行跳过，状态栏报实际点数。</p>'
    + '<p><b>球大小</b>：半径按 √value 映射（面积编码），所以球看着大两倍，值大约是四倍。'
      + '数值区间窄时球会显得一样大，可调「最小 / 最大球半径」拉开差异。</p>'
    + '<p><b>遮挡与边界</b>：球按深度排序绘制（近的压住远的），但<b>不做真正的遮挡裁剪</b> —— '
      + '密集处后排的球会被前排完全挡住，看着"少了几个点"其实是遮住了。'
      + '要精确读某个点，请旋转到它不被遮挡的角度，或回到二维图。</p>'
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
    const nCol = Math.min(head.length, nColMax || 5);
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
    const el = view.querySelector('#b3-grid');
    if (el) el.innerHTML = gridOf(S.t1, 5);
  }

  /* ---------------- 分组配色槽（随数据动态生成） ---------------- */
  function renderColorSlots() {
    const host = view.querySelector('#b3-colors');
    if (!host) return;
    if (!S.data) { host.innerHTML = '<div class="tk-hint">先载入数据</div>'; return; }
    const pal = TBC.PALETTES[S.style.palette] || TBC.PALETTES.ocean;
    host.innerHTML = S.data.groups.map((g, i) => {
      const v = S.style.groupColors[g] || pal[i % pal.length];
      return '<div class="tk-field" style="display:flex;align-items:center;gap:8px">'
        + '<label style="flex:0 0 64px">' + TK.esc(g) + '：</label>'
        + '<input type="color" data-gcol="' + TK.esc(g) + '" value="' + v + '" '
        + 'style="width:46px;height:24px;border:1px solid #d6dce8;border-radius:4px;background:#fff">'
        + '<span style="font-size:11px;color:#8b94a5">' + v.toUpperCase() + '</span></div>';
    }).join('');
    host.querySelectorAll('[data-gcol]').forEach((el) => {
      el.addEventListener('input', () => {
        S.style.groupColors[el.dataset.gcol] = el.value;
        const tag = el.parentNode.querySelector('span');
        if (tag) tag.textContent = el.value.toUpperCase();
        paint();
      });
    });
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
    const ta = view.querySelector('#b3-text');
    try {
      S.t1 = parseText(ta ? ta.value : '');
      S.data = TBC.parseRows(S.t1);
      S.style.groupColors = S.style.groupColors || {};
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
      ui.setPlot(TBC.render(S.data, S.style));
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">点 <b>' + d.n + '</b></span>'
      + '<span class="chip">分组 <b>' + d.groups.length + '</b></span>'
      + '<span class="chip">视角 <b>' + Math.round(S.style.azim) + '° / ' + Math.round(S.style.elev) + '°</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.n + ' 个点，' + d.groups.length + ' 个分组（' + d.groups.join(' / ') + '）；'
      + 'x ' + d.xmin + '–' + d.xmax + '，y ' + d.ymin + '–' + d.ymax + '，z ' + d.zmin + '–' + d.zmax
      + '，value ' + d.vmin + '–' + d.vmax + '（球半径按 √value 映射）。');
  }

  /* ---------------- 数据入口 ---------------- */
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/bubble3d/demo_data.json')).json();
      const ta = view.querySelector('#b3-text');
      if (ta) ta.value = d.rows.map((r) => r.join('\t')).join('\n');
      const msg = view.querySelector('#b3-msg');
      if (msg) msg.innerHTML = '示例数据：' + (d.rows.length - 1) + ' 个点，A / B / C 三组。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      const ta = view.querySelector('#b3-text');
      if (ta) ta.value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#b3-run').addEventListener('click', run);
  view.querySelector('#b3-demo').addEventListener('click', loadDemo);
  view.querySelector('#b3-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(TBC.toCsv(S.data), 'bubble3d_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#b3-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#b3-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  view.querySelector('#b3-random').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先载入数据', true); return; }
    S.data.groups.forEach((g) => {
      const h = Math.floor(Math.random() * 360);
      S.style.groupColors[g] = hslHex(h, 0.55, 0.5);
    });
    renderColorSlots();
    paint();
    Tools.toast('已随机换色');
  });
  view.querySelector('#b3-reset-color').addEventListener('click', () => {
    S.style.groupColors = {};
    renderColorSlots();
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#b3-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    S.style.groupColors = {};
    syncDom();
    renderColorSlots();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#b3-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.bubble3d.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#b3-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  function hslHex(h, s, l) {
    const c = (1 - Math.abs(2 * l - 1)) * s;
    const x = c * (1 - Math.abs((h / 60) % 2 - 1));
    const m = l - c / 2;
    const seg = [[c, x, 0], [x, c, 0], [0, c, x], [0, x, c], [x, 0, c], [c, 0, x]][Math.floor(h / 60) % 6];
    return '#' + seg.map((v) => Math.round((v + m) * 255).toString(16).padStart(2, '0')).join('');
  }

  /* 拖拽旋转 + 滚轮缩放 */
  (function interact() {
    const host = view.querySelector('#tk-plot');
    if (!host) return;
    let on = false, lx = 0, ly = 0, az0 = 0, el0 = 0, moved = false, raf = 0;
    host.style.cursor = 'grab';
    host.addEventListener('mousedown', (e) => {
      if (!S.data || e.button !== 0) return;
      on = true; moved = false;
      lx = e.clientX; ly = e.clientY;
      az0 = S.style.azim; el0 = S.style.elev;
      host.style.cursor = 'grabbing';
      e.preventDefault();
    });
    window.addEventListener('mousemove', (e) => {
      if (!on) return;
      const dx = e.clientX - lx, dy = e.clientY - ly;
      if (Math.abs(dx) + Math.abs(dy) > 3) moved = true;
      S.style.azim = Math.max(-180, Math.min(180, az0 + dx * 0.6));
      S.style.elev = Math.max(2, Math.min(88, el0 - dy * 0.4));
      if (!raf) {
        raf = requestAnimationFrame(() => {
          raf = 0;
          paint();
          ['azim', 'elev'].forEach((k) => {
            const a = view.querySelector('[data-bind="style.' + k + '"]');
            if (a) a.value = S.style[k];
          });
        });
      }
    });
    window.addEventListener('mouseup', () => {
      if (!on) return;
      on = false;
      host.style.cursor = 'grab';
      if (moved) Tools.toast('视角：' + Math.round(S.style.azim) + '° / ' + Math.round(S.style.elev) + '°');
    });
    host.addEventListener('wheel', (e) => {
      if (!S.data) return;
      e.preventDefault();
      const k = e.deltaY > 0 ? 0.94 : 1.06;
      S.style.zoom = Math.max(0.5, Math.min(2, (+S.style.zoom || 1) * k));
      const z = view.querySelector('[data-bind="style.zoom"]');
      if (z) z.value = S.style.zoom;
      if (!raf) {
        raf = requestAnimationFrame(() => { raf = 0; paint(); });
      }
    }, { passive: false });
  })();

  Tools.dropzone(view.querySelector('#b3-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());

  ui.onExport(() => 'bubble3d_' + Tools.stamp());

  (async function init() {
    renderGrid();
    renderColorSlots();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.bubble3d.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        S.style.groupColors = S.style.groupColors || {};
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
