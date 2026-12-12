/* 维诺树状图（单圆）页面（科研作图 → 基础分析 / 层级构成）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图卡片分四组：图表设置 / 标题设置 / 标签设置 / 图例设置。
 * 几何内核与「九宫格」版共用 voronoi_core.js（VTM.renderSingle）。
 */
Pages.tool_voronoi1 = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, VTM.DEFAULT_STYLE, { label: true, labelMin: 0.8, labelSize: 8 }),
  };
  const ui = TK.shell(view, {
    title: it.name || '维诺树状图',
    sub: '一个圆里两层切分：先按分组、再按子集；面积是数值占比，格子内标名称与数值',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">三列：Group / Name / Value，Value 必须是正数。'
    + '一行一个「分组-子集」组合；第一行是表头就自动跳过。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">分组的出现顺序就是图例顺序。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ds-run">上传</button>'
    + '<button class="btn sm" id="ds-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置（四组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({
        key: 'style.pad', label: '圆留白', type: 'range', min: 0, max: 0.2, step: 0.005,
        tip: '圆与画布边之间留多少白。',
      }, S.style.pad)
      + TK.field({
        key: 'style.sep', label: '格子分隔线宽', type: 'range', min: 0, max: 3, step: 0.1,
        tip: '同一分组内部（第二级）的白色分隔线。',
      }, S.style.sep)
      + TK.field({
        key: 'style.sepGroup', label: '分组分隔线宽', type: 'range', min: 0, max: 4, step: 0.1,
        tip: '分组之间（第一级）的分隔线，原图明显更粗。',
      }, S.style.sepGroup)
      + TK.field({ key: 'style.ring', label: '圆的描边', type: 'switch' }, S.style.ring)
      + TK.field({ key: 'style.ringColor', label: '描边颜色', type: 'color' }, S.style.ringColor)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + sec('标题设置',
      TK.field({
        key: 'style.titleText', label: '图标题', type: 'text', ph: '留空则不画标题',
        tip: '画在图上方的标题（卡片页头的名字不算）。',
      }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 8, max: 22, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('标签设置',
      TK.field({
        key: 'style.label', label: '显示格子标签', type: 'switch',
        tip: '在每个叶子里写「名称 + 数值」两行。原图默认就是开的。',
      }, S.style.label)
      + TK.field({
        key: 'style.labelSize', label: '标签字号', type: 'range', min: 5, max: 14, step: 0.5,
        tip: '字号会按格子大小自动缩小，缩到 5.4 还放不下就不写这条。',
      }, S.style.labelSize)
      + TK.field({
        key: 'style.labelMin', label: '最小显示面积', type: 'range', min: 0.2, max: 10, step: 0.1,
        tip: '面积占整圆的百分比达到这个值才写标签，太小的碎块不写。',
      }, S.style.labelMin)
      + TK.field({ key: 'style.labelColor', label: '标签颜色', type: 'color' }, S.style.labelColor)
      + TK.field({
        key: 'style.labelFloor', label: '最小字号', type: 'range', min: 4.5, max: 10, step: 0.5,
        tip: '缩到这个字号还放不下就不写这条。调小能多标几块，但字会挤。',
      }, S.style.labelFloor))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        tip: '按 Group 上色，与九宫格版共用一套色板。',
        options: Object.keys(VTM.PALETTE_NAMES).map((k) => ({ v: k, t: VTM.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：一个圆按层级切分——<b>先按 Group 切成大块</b>，'
      + '每个大块再<b>按 Name 切成小块</b>。面积正比于 Value，颜色代表 Group，'
      + '格子里写「名称 + 数值」，所以既能看构成，也能直接读数。</p>'
    + '<p><b>数据格式</b>：三列 Group / Name / Value。Value 必须为正数；'
      + '分组名或子集名为空、Value ≤ 0 的行整行跳过（状态栏报跳过几行）。'
      + '第一行第三列不是数字时，按表头处理。</p>'
    + '<p><b>形状是怎么来的</b>：算的是<b>加权 Voronoi（幂图）</b>——'
      + '每格由若干半平面裁剪得到，所以边界是直线、外缘是弧。'
      + '权重迭代到「格子面积 ≈ 目标面积」，并每 5 轮做一次 Lloyd 松弛（站点挪到质心），'
      + '否则小块会被挤成 0 面积。本图一级面积误差约 0.2%。</p>'
    + '<p><b>标签为什么会被省略</b>：格子太小时写不下——字号先按面积缩，缩到 5.4 仍放不下就整条不写，'
      + '避免文字压到相邻格子上（平台原图里小格子会出现文字溢出格子边界，这里做了收敛）。</p>'
    + '<p><b>读图边界</b>：① 面积是相对占比，只有一个圆内部能比较；'
      + '② 第二级格子只表示「这个 Name 在这个 Group 里的份额」，跨分组的同名子集没有对应关系；'
      + '③ <b>形状本身没有含义</b>——多边形的位置、邻接、边长都由算法决定，不要解读成相似性或距离。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, isnum) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:150px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows, nColMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 4);
    const nRow = Math.min(rows.length - 1, 14);
    let h = '<div style="max-height:230px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j === 2 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 14 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#ds-grid');
    const dims = view.querySelector('#ds-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1, 3);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = VTM.parseRows3(S.t1);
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
    const t0 = Date.now();
    try {
      ui.setPlot(VTM.renderSingle(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    ui.setChips('<span class="chip ok">分组 <b>' + d.nGroup + '</b></span>'
      + '<span class="chip">子集 <b>' + d.nName + '</b></span>'
      + '<span class="chip">合计 <b>' + d.grand + '</b></span>'
      + '<span class="chip">面积误差 <b>' + (d.err * 100).toFixed(2) + '%</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.nGroup + ' 个分组、' + d.nName + ' 个子集，合计 ' + d.grand
      + '；一级面积误差 ' + (d.err * 100).toFixed(2) + '%，用时 ' + ms + ' ms。'
      + (d.skipped ? '跳过 ' + d.skipped + ' 行（有空列或 Value ≤ 0）。' : ''));
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#ds-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#ds-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, (rows[0] || []).length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/voronoi/demo_single.json')).json();
      setT1(d.rows, '示例数据（8 个分组 × 6 个城市，合计 99）');
      view.querySelector('#ds-msg').innerHTML = '示例数据：8 个分组（A~H）、6 个城市、合计 99。'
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
  view.querySelector('#ds-pick').addEventListener('click', () => view.querySelector('#dsd-drop').click());
  view.querySelector('#ds-demo').addEventListener('click', loadDemo);
  view.querySelector('#ds-run').addEventListener('click', run);
  view.querySelector('#ds-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    const lines = ['Group,Name,Value'];
    S.data.samples[0].groups.forEach((g) => g.parts.forEach((p) => lines.push([g.name, p.name, p.value].join(','))));
    Tools.download(lines.join('\n'), 'voronoi_' + Tools.stamp() + '.csv');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ds-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ds-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.voronoi1.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#dsd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());

  ui.onExport(() => 'voronoi_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.voronoi1.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
