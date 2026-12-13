/* 渐变三元图页面（数据作图 → 点图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片分组：图表设置 / 坐标轴设置 / 图例设置。
 * 数据：A=物质ID、B=X、C=Y、D=Z、E=size；X/Y/Z 归一化后落进三角形。
 */
Pages.tool_tern = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, TERN.DEFAULT_STYLE) };
  const ui = TK.shell(view, {
    title: it.name || '渐变三元图',
    sub: '5 列 id/X/Y/Z/size：三分量归一化落三角形，点大小看 size、颜色看总和',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="tn-name">文件名</label>'
    + '<input id="tn-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="tn-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="tn-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="tnd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">五列：A=物质 ID、B=X、C=Y、D=Z、E=size。'
    + 'X/Y/Z 会自动归一化到 100%，不必自己凑满 100。首行是列名。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="tn-dims" style="margin:0"></span></div>'
    + '<div id="tn-grid"></div>'
    + '<div class="tk-hint" id="tn-msg">五列数据：ID + X + Y + Z + size。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="tn-run">上传</button>'
    + '<button class="btn sm" id="tn-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.ptMin', label: '最小点径', type: 'range', min: 1, max: 8, step: 0.2 }, S.style.ptMin)
      + TK.field({ key: 'style.ptMax', label: '最大点径', type: 'range', min: 4, max: 20, step: 0.5 }, S.style.ptMax)
      + TK.field({ key: 'style.ptScale', label: '整体缩放', type: 'range', min: 0.4, max: 2.2, step: 0.1 }, S.style.ptScale)
      + TK.field({ key: 'style.alpha', label: '散点透明度', type: 'range', min: 0.2, max: 1, step: 0.02 }, S.style.alpha)
      + TK.field({ key: 'style.cmap', label: '渐变色带', type: 'select',
        tip: '点颜色按 (X+Y+Z) 总和映射到该色带。',
        options: Object.keys(TERN.CMAP_NAMES).map((k) => ({ v: k, t: TERN.CMAP_NAMES[k] })) }, S.style.cmap)
      + TK.field({ key: 'style.gridOn', label: '三角网格', type: 'switch' }, S.style.gridOn)
      + TK.field({ key: 'style.gridStep', label: '网格间隔', type: 'range', min: 5, max: 25, step: 5 }, S.style.gridStep)
      + TK.field({ key: 'style.side', label: '三角边长', type: 'range', min: 200, max: 620, step: 10,
        tip: '0 表示按画布自动铺满。' }, S.style.side), true)
    + sec('坐标轴设置',
      TK.field({ key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }] }, S.style.font)
      + TK.field({ key: 'style.axNameX', label: '左下轴名', type: 'text' }, S.style.axNameX)
      + TK.field({ key: 'style.axNameY', label: '顶部轴名', type: 'text' }, S.style.axNameY)
      + TK.field({ key: 'style.axNameZ', label: '右下轴名', type: 'text' }, S.style.axNameZ)
      + TK.field({ key: 'style.labelSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.axisTitleSize', label: '轴名字号', type: 'range', min: 9, max: 20, step: 0.5 }, S.style.axisTitleSize)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.border', label: '边框颜色', type: 'color' }, S.style.border))
    + sec('图例设置',
      TK.field({ key: 'style.sizeLegend', label: 'size 图例', type: 'switch' }, S.style.sizeLegend)
      + TK.field({ key: 'style.cbar', label: '总和高低色标条', type: 'switch',
        tip: '点颜色按 X+Y+Z 总和渐变，打开后右侧显示色标条。' }, S.style.cbar)
      + TK.field({ key: 'style.cbarTitle', label: '色标标题', type: 'text', ph: '默认 sum' }, S.style.cbarTitle)
      + TK.field({ key: 'style.cbarLen', label: '色标长度', type: 'range', min: 60, max: 300, step: 5 }, S.style.cbarLen)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="tn-preset">参数复原</button>'
    + '<button class="btn sm primary" id="tn-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：三个分量按比例落进等边三角形，'
      + '点的位置就是三者的相对组成；点的大小再叠一层数量信息，点的颜色显示三者总和的高低。'
      + '适合看"组成结构 + 绝对量"两件事。</p>'
    + '<p><b>轴的方向</b>（与原卡片一致）：<br>'
      + '· 左下顶点 = X 100，沿左边缘向左下递增（顶为 0）<br>'
      + '· 顶部顶点 = Y 100，沿右边缘向顶递增（右下为 0）<br>'
      + '· 右下顶点 = Z 100，沿底边向右递增（左为 0）</p>'
    + '<p><b>归一化</b>：X/Y/Z 会各自除以三者之和再落点，所以三列不必自己凑成 100；'
      + '总和为 0 的行会被跳过。原始总和保留在导出的数据表里（sum 列）。</p>'
    + '<p><b>颜色与大小</b>：颜色按总和 min–max 线性映射（可开右侧色标条核对）；'
      + '大小按 size 列 min–max 映射到设定的点径区间。</p>'
    + '<p><b>边界</b>：三元图只表达"相对组成"，同一个位置可能对应不同绝对量；'
      + '判断绝对水平请同时看点和颜色。</p>'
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
    const el = view.querySelector('#tn-grid');
    const dims = view.querySelector('#tn-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = TERN.parseRows(S.t1);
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
      ui.setPlot(TERN.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">点 <b>' + d.n + '</b></span>'
      + '<span class="chip">总和 ' + d.sumMin.toFixed(1) + '–' + d.sumMax.toFixed(1) + '</span>'
      + '<span class="chip">size ' + d.sizeMin + '–' + d.sizeMax + '</span>');
    ui.setStatus(d.n + ' 个三元点：X/Y/Z 归一化到 100%，点大小按 size、颜色按总和。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#tn-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#tn-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/tern/demo_data.json')).json();
      setT1(d.rows, '示例数据（Genus1~27）');
      view.querySelector('#tn-msg').innerHTML = '示例数据：27 个 Genus，X/Y/Z 三分量 + size。'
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
  view.querySelector('#tn-pick').addEventListener('click', () => view.querySelector('#tnd-drop').click());
  view.querySelector('#tn-demo').addEventListener('click', loadDemo);
  view.querySelector('#tn-run').addEventListener('click', run);
  view.querySelector('#tn-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(TERN.toCsv(S.data), 'tern_' + Tools.stamp() + '.csv');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#tn-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#tn-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.tern.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#tnd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, paint);
  ui.onExport(() => 'tern_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.tern.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
