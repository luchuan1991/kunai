/* 正负柱状图（内嵌） 页面（数据作图 → 基础分析 → 正负柱状图（内嵌））
 *
 * 右侧三页签「上传数据 / 图形设置 / 说明」，「图形设置」按原卡片五组：
 * 文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 * 数据：A 列名称、B 收入（往上）、C 支出（往下）、D 利润（嵌在零线处的小灰块，带符号）。
 */
Pages.tool_posneg = function (view, it) {
  const S = { t1: null, parsed: null, data: null, style: null };
  S.style = JSON.parse(JSON.stringify(POSNEG.DEFAULT_STYLE));
  const ui = TK.shell(view, {
    title: it.name || '正负柱状图（内嵌）',
    sub: '零线以上是正属性、以下是负属性，第三列作为一小块嵌在零线处',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="pn-name">文件名</label>'
    + '<input id="pn-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px"></div>'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="pn-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="pn-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="pn-drop" style="margin-top:8px">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">A 列名称、B 列正属性（往上）、C 列负属性（往下）、'
    + 'D 列内嵌值（带符号，可正可负）。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="pn-dims" style="margin:0"></span></div>'
    + '<div id="pn-grid"></div>'
    + '<div class="tk-hint" id="pn-msg">B、C 两列的正负号不用管：收入按往上的方向画、支出按往下的方向画，'
    + '填 18 和填 -18 结果一样。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="pn-run">上传</button>'
    + '<button class="btn sm" id="pn-csv">导出数据</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({ key: 'style.valSize', label: '柱外数值字号', type: 'range', min: 6, max: 22, step: 0.5,
        tip: '柱顶上方与柱底下方那两组数字。原卡 13.5、加粗。' }, S.style.valSize)
      + TK.field({ key: 'style.valColor', label: '柱外数值颜色', type: 'color' }, S.style.valColor)
      + TK.field({ key: 'style.valBold', label: '柱外数值加粗', type: 'switch' }, S.style.valBold)
      + TK.field({ key: 'style.valGap', label: '数值与柱端间距', type: 'range', min: 0, max: 20, step: 0.5 }, S.style.valGap)
      + TK.field({ key: 'style.netSize', label: '灰块内字号', type: 'range', min: 5, max: 18, step: 0.5,
        tip: '灰块只有 19px 宽，字号超过 14 就容易被截断。' }, S.style.netSize)
      + TK.field({ key: 'style.netColor', label: '灰块内文字颜色', type: 'color' }, S.style.netColor)
      + TK.field({ key: 'style.ySize', label: '纵轴刻度字号', type: 'range', min: 6, max: 20, step: 0.2 }, S.style.ySize)
      + TK.field({ key: 'style.yColor', label: '纵轴刻度颜色', type: 'color' }, S.style.yColor)
      + TK.field({ key: 'style.xSize', label: '横轴标签字号', type: 'range', min: 6, max: 20, step: 0.2 }, S.style.xSize)
      + TK.field({ key: 'style.xColor', label: '横轴标签颜色', type: 'color' }, S.style.xColor))
    + sec('标题设置',
      TK.field({ key: 'style.titleOn', label: '显示图标题', type: 'switch',
        tip: '原卡没有图标题，只在网页顶部有卡片名。' }, S.style.titleOn)
      + TK.field({ key: 'style.title', label: '标题文字', type: 'text', ph: '留空则不显示' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 32, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold))
    + sec('图形设置',
      TK.field({ key: 'style.barRatio', label: '柱宽比例', type: 'range', min: 0.2, max: 0.95, step: 0.01,
        tip: '柱宽 ÷ 类目间距。原卡 48.5 / 91.57 = 0.53。' }, S.style.barRatio)
      + TK.field({ key: 'style.netRatio', label: '灰块宽比例', type: 'range', min: 0.2, max: 0.95, step: 0.01,
        tip: '灰块宽 ÷ 柱宽。原卡 19 / 48.5 = 0.39。' }, S.style.netRatio)
      + TK.field({ key: 'style.barShift', label: '柱位偏移', type: 'range', min: -20, max: 20, step: 0.1,
        tip: '原卡的柱体比 x 刻度的中心<b>整体偏左 7.3px</b>（刻度和年份都居中，只有柱子偏），'
          + '这里照原卡 -7.3。调成 0 就是标准居中，投稿前建议归零。' }, S.style.barShift)
      + TK.field({ key: 'style.yMin', label: '纵轴下限', type: 'number', num: true, ph: '自动' }, S.style.yMin)
      + TK.field({ key: 'style.yMax', label: '纵轴上限', type: 'number', num: true, ph: '自动' }, S.style.yMax)
      + TK.field({ key: 'style.yStep', label: '刻度步长', type: 'number', num: true, ph: '自动' }, S.style.yStep)
      + TK.field({ key: 'style.xAxisOn', label: '底部横轴', type: 'switch',
        tip: '原卡在 y 轴最底有一条横线（容易忽略，截图裁到底边时看不见）。' }, S.style.xAxisOn)
      + TK.field({ key: 'style.zeroOn', label: '零线', type: 'switch' }, S.style.zeroOn)
      + TK.field({ key: 'style.yTickOn', label: '纵轴刻度线', type: 'switch' }, S.style.yTickOn)
      + TK.field({ key: 'style.xTickOn', label: '横轴刻度线', type: 'switch' }, S.style.xTickOn)
      + TK.field({ key: 'style.netOn', label: '内嵌灰块', type: 'switch',
        tip: '关掉就只剩上下两段，变成普通正负柱。' }, S.style.netOn))
    + sec('图形颜色',
      TK.field({ key: 'style.up', label: '正属性（收入）', type: 'color' }, S.style.up)
      + TK.field({ key: 'style.down', label: '负属性（支出）', type: 'color' }, S.style.down)
      + TK.field({ key: 'style.net', label: '内嵌块（利润）', type: 'color' }, S.style.net)
      + '<div class="tk-row" style="gap:6px;flex-wrap:wrap;margin-top:6px">'
      + '<button class="btn sm" data-pal="orig">原卡片</button>'
      + '<button class="btn sm" data-pal="nature">自然</button>'
      + '<button class="btn sm" data-pal="cool">冷色</button>'
      + '<button class="btn sm" data-pal="warm">暖色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '画布宽', type: 'number', num: true, step: 20, min: 300 }, S.style.width)
      + TK.field({ key: 'style.height', label: '画布高', type: 'number', num: true, step: 20, min: 200 }, S.style.height)
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="pn-preset">参数复原</button>'
    + '<button class="btn sm primary" id="pn-save">参数保存</button></div>'
    + '<div class="tk-hint" style="margin-top:6px">柱宽固定按像素算，改画布宽度只挪右边界，不会把柱子拉胖。</div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图回答的是「同一件事，进多少、出多少、最后剩多少」</b>。'
      + '零线以上是正属性（收入/上调/扩增），以下是负属性（支出/下调/缺失），'
      + '第三列不是再叠一段，而是<b>一小块嵌在零线处的灰条</b>，从 0 画到它自己 —— '
      + '所以它压在上半段或下半段上，一眼就能看出这一格到底是「正得多」还是「负得多」。</p>'
    + '<p><b>灰块的方向就是符号的方向</b>：值 +13 就往上涨 13 个单位、值 -9 就往下沉 9 个单位，'
      + '数字也带符号（原卡 2021 的灰块里写的是 <b>-9</b>，并且压在下半段上）。'
      + '它的高度只由这一列的绝对值决定，跟上下两段多长没有关系。</p>'
    + '<p><b>第三列不会被折算</b>。原卡的 2021 是收入 42、支出 -35、利润 <b>-9</b>，'
      + '而 42-35=7 —— 两者并不相等。说明这一列是独立给定的（可能含其他成本），'
      + '本卡照原值画，不做「收入+支出」的推算，改数就改图。</p>'
    + '<p><b>正负号不用你操心</b>：B 列按正方向画、C 列按负方向画，都取绝对值。'
      + '所以「支出」填 18 或 -18，图是一样的；从别的表里抄来的正负混排也能直接用。</p>'
    + '<p><b>纵轴范围是自动取整的</b>：先按 step = nice((最大-最小) ÷ 4) 定步长，'
      + '再把上下界扩到步长的整数倍。原卡数据 48 / -35 → step 20 → 上界 60、下界 -40，与原图一致。'
      + '要精确控制就在「图形设置」里填上下限和步长。</p>'
    + '<p><b>一处照原卡保留的偏移</b>：原卡柱体比 x 刻度中心整体偏左 7.3px（刻度线和年份都居中，'
      + '只有柱子偏了）。默认按原样复现，<b>「柱位偏移」调成 0 就是标准居中</b> —— '
      + '自己用的时候建议归零，投稿图不该有这半个像素级的错位。</p>'
    + '<p><b>看不到图例是正常的</b>：原卡没有图例，靠位置说话（上＝正、下＝负、中间＝净额）。'
      + '要写进论文就在图注里交代一句，比在图里塞图例干净。</p>'
    + '<p>导出 PNG / TIFF / PDF / SVG 都是矢量或 300dpi 位图，PDF 里的数字可以直接选中改位置。</p>'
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
    const nCol = Math.min(head.length, 9);
    const nRow = Math.min(rows.length - 1, 14);
    let h = '<div style="max-height:240px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr>'
      + '<tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + head.slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + (rows[i] || []).slice(0, nCol).map((v) => cell(v, false, typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '预览前 ' + nRow + ' 行 × ' + nCol + ' 列' + (head.length > 9 ? '（列多，只显示前 9 列）' : '') + '。</div>';
  }
  function renderGrid() {
    const el = view.querySelector('#pn-grid');
    const dims = view.querySelector('#pn-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.parsed = POSNEG.parseRows(S.t1);
      if (!S.parsed.rows.length) throw new Error('一行数都没读出来 —— A 列名称、B 列正、C 列负、D 列内嵌');
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.parsed) return;
    let svg;
    try {
      S.data = POSNEG.build(S.parsed, S.style);
      svg = POSNEG.render(S.data, S.style);
      ui.setPlot(svg);
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    const upMax = Math.max.apply(null, d.rows.map((r) => r.up));
    const dnMin = Math.min.apply(null, d.rows.map((r) => r.down));
    const nets = d.rows.filter((r) => r.hasNet).map((r) => r.net);
    const pos = nets.filter((v) => v > 0).length;
    ui.setChips([
      '<span class="chip ok">类目 <b>' + d.rows.length + '</b></span>',
      '<span class="chip">正最大 <b>' + POSNEG.fmt(upMax, 0) + '</b></span>',
      '<span class="chip">负最低 <b>' + POSNEG.fmt(dnMin, 0) + '</b></span>',
      '<span class="chip">内嵌 ' + (nets.length ? pos + ' 正 / ' + (nets.length - pos) + ' 负' : '无') + '</span>',
      '<span class="chip">轴 <b>' + d.ax.min + ' ~ ' + d.ax.max + '</b>／步长 ' + d.ax.step + '</span>'
    ].join(''));
    ui.setStatus(d.rows.length + ' 个类目；零线以上为正属性、以下为负属性，灰块从 0 画到内嵌值（'
      + (nets.length ? nets.map((v) => POSNEG.fmt(v, 0)).join(' / ') : '无') + '）');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#pn-name');
    if (nameEl) nameEl.value = label;
    const m = view.querySelector('#pn-msg');
    if (m) m.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + Math.max(0, rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/posneg/demo_data.json')).json();
      setT1(d.rows, '示例数据（2017–2023 收入 / 支出 / 利润）');
      const m = view.querySelector('#pn-msg');
      if (m) m.innerHTML = '<b>7 个年份 × 收入 / 支出 / 利润</b> —— 与平台原卡片右侧表同一份。'
        + '2021 的利润是 -9（不是 42-35），原卡就是这么给的，照原值画。';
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
  view.querySelector('#pn-pick').addEventListener('click', () => view.querySelector('#pn-drop').click());
  view.querySelector('#pn-demo').addEventListener('click', loadDemo);
  view.querySelector('#pn-run').addEventListener('click', run);
  view.querySelector('#pn-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(POSNEG.toCsv(S.data), 'posneg_' + Tools.stamp() + '.csv');
  });

  const PALS = {
    orig: { up: '#576d84', down: '#b03633', net: '#bbbbbb' },
    nature: { up: '#3c5488', down: '#e64b35', net: '#b8b8b8' },
    cool: { up: '#2f6f9f', down: '#7b3f61', net: '#c7cbd1' },
    warm: { up: '#c98b3b', down: '#a83a2a', net: '#cfc7ba' },
  };
  view.querySelectorAll('[data-pal]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const p = PALS[btn.dataset.pal];
      if (!p) return;
      S.style.up = p.up; S.style.down = p.down; S.style.net = p.net;
      syncDom();
      if (S.parsed) paint();
    });
  });

  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#pn-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.parsed) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#pn-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.posneg.style', JSON.stringify(S.style));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (Array.isArray(v)) el.value = '';
      else if (v != null && v !== '') el.value = v;
      else if (v == null) el.value = '';
    });
    view.querySelectorAll('[data-for]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.for);
      el.textContent = v == null ? '' : v;
    });
  }

  Tools.dropzone(view.querySelector('#pn-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, () => { paint(); });
  ui.onExport(() => 'posneg_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.posneg.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
