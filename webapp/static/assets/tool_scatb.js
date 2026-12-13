/* 基础散点图页面（数据作图 → 点图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片分组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 * 数据：A=名称、B=X、C=Y；点落在 (X, Y) 上，用分布走向判断两变量相关性。
 */
Pages.tool_scatb = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, SCB.DEFAULT_STYLE) };
  /* 默认与平台原卡片一致：空标题、X 0–15 步 3、Y 2–10 步 1 */
  S.style.axMode = 'fixed';
  S.style.xMin = 0; S.style.xMax = 15; S.style.xStep = 3;
  S.style.yMin = 2; S.style.yMax = 10; S.style.yStep = 1;

  const ui = TK.shell(view, {
    title: it.name || '基础散点图',
    sub: '3 列 name/X/Y：点的走向与密集程度就是相关性，可加拟合线与 r 值',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="sb-name">文件名</label>'
    + '<input id="sb-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="sb-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="sb-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="sbd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">三列：A=名称、B=X、C=Y；只有两列数值时按 X、Y 处理。'
    + '每行一个观测，首行是列名。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="sb-dims" style="margin:0"></span></div>'
    + '<div id="sb-grid"></div>'
    + '<div class="tk-hint" id="sb-msg">三列数据：名称 + X + Y。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="sb-run">上传</button>'
    + '<button class="btn sm" id="sb-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({ key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' },
          { v: 'Consolas', t: 'Consolas' }, { v: 'Microsoft YaHei', t: '微软雅黑' }] }, S.style.font)
      + TK.field({ key: 'style.baseSize', label: '基础字号', type: 'range', min: 8, max: 18, step: 0.5,
        tip: '刻度数字的字号；轴标题、图标题另有单独设置。' }, S.style.baseSize)
      + TK.field({ key: 'style.labelBold', label: '刻度加粗', type: 'switch' }, S.style.labelBold))
    + sec('标题设置',
      TK.field({ key: 'style.titleOn', label: '显示标题', type: 'switch' }, S.style.titleOn)
      + TK.field({ key: 'style.title', label: '标题文字', type: 'text', ph: '留空则不显示' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold))
    + sec('图形设置',
      TK.field({ key: 'style.ptSize', label: '散点大小', type: 'range', min: 2, max: 18, step: 0.5 }, S.style.ptSize)
      + TK.field({ key: 'style.shape', label: '散点形状', type: 'select',
        options: Object.keys(SCB.SHAPES).map((k) => ({ v: k, t: SCB.SHAPES[k] })) }, S.style.shape)
      + TK.field({ key: 'style.strokeW', label: '描边宽度', type: 'range', min: 0, max: 3, step: 0.1,
        tip: '0 = 无描边；加 0.5~1 的白描边能让重叠点分层。' }, S.style.strokeW)
      + TK.field({ key: 'style.strokeColor', label: '描边颜色', type: 'color' }, S.style.strokeColor)
      + TK.field({ key: 'style.alpha', label: '散点透明度', type: 'range', min: 0.15, max: 1, step: 0.05 }, S.style.alpha)
      + TK.field({ key: 'style.xTitle', label: 'X 轴标题', type: 'text', ph: '留空则不显示' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text', ph: '留空则不显示' }, S.style.yTitle)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 9, max: 20, step: 0.5 }, S.style.axisTitleSize)
      + TK.field({ key: 'style.gridY', label: '横向网格线', type: 'switch' }, S.style.gridY)
      + TK.field({ key: 'style.gridX', label: '纵向网格线', type: 'switch' }, S.style.gridX)
      + TK.field({ key: 'style.tickOn', label: '显示刻度线', type: 'switch' }, S.style.tickOn)
      + TK.field({ key: 'style.arrowY', label: '左轴箭头', type: 'switch' }, S.style.arrowY)
      + TK.field({ key: 'style.fitOn', label: '叠加拟合线', type: 'switch',
        tip: '最小二乘直线，虚线画出；关掉就是原卡片的纯散点图。' }, S.style.fitOn)
      + TK.field({ key: 'style.rLabel', label: '显示 r 值', type: 'switch' }, S.style.rLabel))
    + sec('坐标轴范围',
      TK.field({ key: 'style.axMode', label: '范围模式', type: 'select',
        tip: '自动：按数据留 5% 边距并取整刻度；手动：下面六项生效，适合与原图逐格对齐。',
        options: [{ v: 'auto', t: '自动' }, { v: 'fixed', t: '手动' }] }, S.style.axMode)
      + '<div class="tk-hint" style="margin:2px 0 6px">手动模式下填的六个值才生效；留空回到自动。</div>'
      + TK.field({ key: 'style.xMin', label: 'X 最小值', type: 'number', num: true, step: 1 }, S.style.xMin)
      + TK.field({ key: 'style.xMax', label: 'X 最大值', type: 'number', num: true, step: 1 }, S.style.xMax)
      + TK.field({ key: 'style.xStep', label: 'X 刻度间隔', type: 'number', num: true, step: 1 }, S.style.xStep)
      + TK.field({ key: 'style.yMin', label: 'Y 最小值', type: 'number', num: true, step: 1 }, S.style.yMin)
      + TK.field({ key: 'style.yMax', label: 'Y 最大值', type: 'number', num: true, step: 1 }, S.style.yMax)
      + TK.field({ key: 'style.yStep', label: 'Y 刻度间隔', type: 'number', num: true, step: 1 }, S.style.yStep))
    + sec('图形颜色',
      TK.field({ key: 'style.color', label: '散点颜色', type: 'color' }, S.style.color)
      + '<div class="tk-row" style="margin:2px 0 8px"><button class="btn sm" id="sb-rand" style="flex:1">随机变色</button></div>'
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.axisColor', label: '坐标轴颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.textColor', label: '文字颜色', type: 'color' }, S.style.textColor)
      + TK.field({ key: 'style.fitColor', label: '拟合线颜色', type: 'color' }, S.style.fitColor))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 320 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 260 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="sb-preset">参数复原</button>'
    + '<button class="btn sm primary" id="sb-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：每个观测是图上一点，横坐标 X、纵坐标 Y。'
      + '点从左下往右上走说明正相关，从左上往右下走说明负相关，散成一团则基本无关——'
      + '这就是"用点的分布走向判断两变量关系"。</p>'
    + '<p><b>怎么看密集程度</b>：点多的地方代表这一区间观测多。点重叠严重时把「描边宽度」调到 0.5–1'
      + '（白描边）或降低「散点透明度」，能看出叠了几层。</p>'
    + '<p><b>要报数字时</b>：打开「叠加拟合线」看趋势，打开「显示 r 值」把 Pearson r 标在右上角；'
      + '状态栏同时给出 r² 与 t 检验 p 值。只描趋势、不报统计量时这两项保持关闭，'
      + '就是原卡片的素图。</p>'
    + '<p><b>轴范围</b>：默认「手动 0–15 / 2–10、步长 3 / 1」，与平台原卡片逐格一致。'
      + '换自己的数据后如果点超出这个框，会自动切回「自动」并在状态栏提示；'
      + '也可以自己选「自动」，按数据留 5% 边距、取 1/2/2.5/5×10ⁿ 的整刻度。</p>'
    + '<p><b>边界</b>：散点图只说明两变量"同变"，不证明因果；样本少时 r 波动大，'
      + '看 p 值也看点的分布是否被个别离群点带动。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, num2) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:110px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (num2 ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, 4);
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
      + '预览前 ' + nRow + ' 行 × ' + nCol + ' 列。</div>';
  }
  function renderGrid() {
    const el = view.querySelector('#sb-grid');
    const dims = view.querySelector('#sb-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 计算与出图 ---------------- */
  let clippedWarned = false;
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = SCB.parseRows(S.t1);
      /* 手动轴范围装不下新数据时，自动切回自动，避免点被裁掉 */
      if (S.style.axMode === 'fixed') {
        const d = S.data;
        const out = (S.style.xMin != null && d.xMin < S.style.xMin) || (S.style.xMax != null && d.xMax > S.style.xMax)
          || (S.style.yMin != null && d.yMin < S.style.yMin) || (S.style.yMax != null && d.yMax > S.style.yMax);
        if (out) {
          S.style.axMode = 'auto';
          syncDom();
          if (!clippedWarned) {
            clippedWarned = true;
            Tools.toast('新数据的范围超出了原轴范围，已自动切到「自动」');
          }
        }
      }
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
      ui.setPlot(SCB.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    const p = SCB.pOfR(d.r, d.n);
    const pTxt = !isFinite(p) ? '—' : (p < 0.001 ? '<0.001' : p.toFixed(3));
    ui.setChips('<span class="chip ok">点 <b>' + d.n + '</b></span>'
      + '<span class="chip">r = ' + d.r.toFixed(3) + '</span>'
      + '<span class="chip">r² = ' + d.r2.toFixed(3) + '</span>'
      + '<span class="chip">p ' + pTxt + '</span>');
    ui.setStatus('n = ' + d.n + '，Pearson r = ' + d.r.toFixed(3) + '（' + (d.r > 0 ? '正' : '负') + '相关），'
      + '拟合 y = ' + d.slope.toFixed(3) + 'x ' + (d.intercept >= 0 ? '+ ' : '− ')
      + Math.abs(d.intercept).toFixed(3) + '；轴范围：'
      + (S.style.axMode === 'fixed' ? '手动 X ' + S.style.xMin + '–' + S.style.xMax + ' / Y ' + S.style.yMin + '–' + S.style.yMax : '自动')
      + '。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#sb-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#sb-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/scatb/demo_data.json')).json();
      setT1(d.rows, '示例数据（a~v，22 点）');
      view.querySelector('#sb-msg').innerHTML = '示例数据：22 个观测的 X/Y（舒张压 × 收缩压那类成对测量）。'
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
  view.querySelector('#sb-pick').addEventListener('click', () => view.querySelector('#sbd-drop').click());
  view.querySelector('#sb-demo').addEventListener('click', loadDemo);
  view.querySelector('#sb-run').addEventListener('click', run);
  view.querySelector('#sb-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(SCB.toCsv(S.data), 'scatter_' + Tools.stamp() + '.csv');
  });
  /* 随机变色：换一个明度足够的饱和色，避开近白近黑 */
  view.querySelector('#sb-rand').addEventListener('click', () => {
    const h = Math.floor(Math.random() * 360);
    const sBand = 62 + Math.floor(Math.random() * 30);
    const lBand = 42 + Math.floor(Math.random() * 14);
    const c = hsl2hex(h, sBand, lBand);
    S.style.color = c;
    syncDom();
    if (S.data) paint();
    Tools.toast('散点颜色改为 ' + c);
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#sb-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#sb-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.scatb.style', JSON.stringify(S.style));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  function hsl2hex(h, s, l) {
    s /= 100; l /= 100;
    const k = (n) => (n + h / 30) % 12;
    const a = s * Math.min(l, 1 - l);
    const f = (n) => l - a * Math.max(-1, Math.min(k(n) - 3, Math.min(9 - k(n), 1)));
    const to = (v) => Math.round(v * 255).toString(16).padStart(2, '0');
    return '#' + to(f(0)) + to(f(8)) + to(f(4));
  }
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

  Tools.dropzone(view.querySelector('#sbd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, paint);
  ui.onExport(() => 'scatter_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.scatb.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
