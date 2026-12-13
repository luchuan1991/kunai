/* 包珠饼图页面（数据作图 → 基础分析 / 圆圈图）
 *
 * 三页签：上传数据 / 图形设置 / 说明。
 * 需要两张表：数据1 = 构成（珠名 + 若干分类列），数据2 = 分组与大小（分组 / 珠名 / count）。
 */
Pages.tool_beadpie = function (view, it) {
  const S = {
    a: null, b: null, data: null,
    style: Object.assign({}, BBP.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '包珠饼图',
    sub: '每个珠是一个饼：大小看 count，扇形看构成；按分组嵌套进灰圆',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="bp-name">文件名</label>'
    + '<input id="bp-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="bp-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="bp-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-row" style="gap:6px;margin:10px 0 6px">'
    + '<button class="btn sm primary" id="bp-t1" style="flex:1">数据1（构成）</button>'
    + '<button class="btn sm" id="bp-t2" style="flex:1">数据2（分组）</button>'
    + '<span class="tk-hint" id="bp-dims" style="margin:0"></span></div>'
    + '<div id="bp-pane1">'
    + '<div class="tk-drop" id="bp-drop1">数据1 拖这里（xlsx / csv）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列珠名，其余列为各分类的数值（决定饼的比例）。</span></div>'
    + '<div id="bp-grid1" style="margin-top:8px"></div>'
    + '<div class="tk-row" style="margin-top:8px"><button class="btn sm" id="bp-pick1">选择数据1</button></div>'
    + '<div class="tk-hint" id="bp-msg1">数据1：一行一个珠，列出各分类的计数。</div></div>'
    + '<div id="bp-pane2" style="display:none">'
    + '<div class="tk-drop" id="bp-drop2">数据2 拖这里（xlsx / csv）'
    + '<br><span style="font-size:11px;color:#8b94a5">分组 / 二级分组 / 珠名 / count（决定珠的分组与大小）。</span></div>'
    + '<div id="bp-grid2" style="margin-top:8px"></div>'
    + '<div class="tk-row" style="margin-top:8px"><button class="btn sm" id="bp-pick2">选择数据2</button></div>'
    + '<div class="tk-hint" id="bp-msg2">数据2：珠名与数据1 对应，count 决定珠半径。</div></div>'
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm primary" id="bp-run">上传并做图</button>'
    + '<button class="btn sm" id="bp-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置（三组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图表设置',
      TK.field({
        key: 'style.minR', label: '最小珠半径', type: 'range', min: 2, max: 14, step: 0.5,
        tip: 'count 最小的珠画多大（px，未缩放前）。',
      }, S.style.minR)
      + TK.field({
        key: 'style.maxR', label: '最大珠半径', type: 'range', min: 20, max: 110, step: 1,
        tip: 'count 最大的珠画多大（px）。',
      }, S.style.maxR)
      + TK.field({
        key: 'style.gap', label: '珠间距', type: 'range', min: 0, max: 8, step: 0.2,
      }, S.style.gap)
      + TK.field({
        key: 'style.groupGap', label: '组间距', type: 'range', min: 1, max: 20, step: 0.5,
      }, S.style.groupGap)
      + TK.field({
        key: 'style.beadStrokeW', label: '扇形边线粗', type: 'range', min: 0, max: 2, step: 0.1,
      }, S.style.beadStrokeW)
      + TK.field({ key: 'style.showGroupCircle', label: '显示分组底圆', type: 'switch' }, S.style.showGroupCircle))
    + sec('标签设置',
      TK.field({
        key: 'style.showLabel', label: '显示珠标签', type: 'switch',
        tip: '只在半径较大的珠上标名字，小珠子略过以免糊成一片。',
      }, S.style.showLabel)
      + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 4, max: 12, step: 0.5 }, S.style.labelSize))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 400 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="bp-preset">参数复原</button>'
    + '<button class="btn sm primary" id="bp-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：每个圆珠表示一个样本/基因组（珠名），'
      + '珠子的大小看它的 <b>count</b>（面积与 count 成正比），'
      + '珠子内部的扇形看它由哪几类组成、各占多少。'
      + '珠先按分组聚成若干灰圆，灰圆再装进最外的大圆里。</p>'
    + '<p><b>两张表怎么配合</b>：数据1 给「每个珠的各分类计数」（决定饼的比例），'
      + '数据2 给「珠属于哪个分组、count 多大」（决定位置与大小），两张表按珠名关联。'
      + '只有数据1 时也能画，此时所有珠平铺、半径按各行合计。</p>'
    + '<p><b>读图口径</b>：珠内的饼是<b>组内构成比</b>，跨珠比的是「构成像不像」；'
      + '跨珠比大小看的是 count，不是饼的面积。灰圆只表示分组归属，不表示任何数值。</p>'
    + '<p><b>布局算法</b>：组内与组间都用螺旋搜索做不重叠放置（确定性算法，'
      + '同样的数据每次出图位置一致，便于复现与对照）。</p>'
    + '<p><b>边界</b>：珠太多（数百以上）时小珠会很小、饼图读不出比例，'
      + '此时应调大画布或先合并低频珠；构成比的差异仍需成分数据方法检验。</p>'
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

  function gridOf(rows, nColMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:8px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 4);
    const nRow = Math.min(rows.length - 1, 8);
    let h = '<div style="max-height:170px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '预览前 ' + nRow + ' 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrids() {
    const g1 = view.querySelector('#bp-grid1');
    const g2 = view.querySelector('#bp-grid2');
    const dims = view.querySelector('#bp-dims');
    if (g1) g1.innerHTML = gridOf(S.a, 4);
    if (g2) g2.innerHTML = gridOf(S.b, 4);
    if (dims) {
      dims.textContent = (S.a ? '数据1 ' + (S.a.length - 1) + ' 行' : '数据1 未载入')
        + (S.b ? ' · 数据2 ' + (S.b.length - 1) + ' 行' : '');
    }
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.a) { Tools.toast('先载入数据1（构成）', true); return; }
    try {
      S.data = BBP.parseRows(S.a, S.b);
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
      ui.setPlot(BBP.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">珠 <b>' + d.nBeads + '</b></span>'
      + '<span class="chip">分组 <b>' + d.groups.length + '</b></span>'
      + '<span class="chip">分类 <b>' + d.cats.length + '</b></span>'
      + '<span class="chip">count <b>' + d.cMin + '~' + d.cMax + '</b></span>');
    ui.setStatus(d.nBeads + ' 个珠、' + d.groups.length + ' 个分组、' + d.cats.length
      + ' 个分类；珠半径按 count（面积正比），扇区按各自构成比。');
  }

  /* ---------------- 数据入口 ---------------- */
  async function ingestA(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      S.a = rows;
      const el = view.querySelector('#bp-name');
      if (el) el.value = file.name;
      view.querySelector('#bp-msg1').innerHTML = '数据1 已载入 <b>' + TK.esc(file.name) + '</b>：'
        + (rows.length - 1) + ' 行。';
      renderGrids();
      if (S.b) run();
    } catch (e) {
      Tools.toast('数据1 读取失败：' + e.message, true);
    }
  }

  async function ingestB(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      S.b = rows;
      view.querySelector('#bp-msg2').innerHTML = '数据2 已载入 <b>' + TK.esc(file.name) + '</b>：'
        + (rows.length - 1) + ' 行。';
      renderGrids();
      if (S.a) run();
    } catch (e) {
      Tools.toast('数据2 读取失败：' + e.message, true);
    }
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/beadpie/demo_data.json')).json();
      S.a = d.a; S.b = d.b;
      const el = view.querySelector('#bp-name');
      if (el) el.value = '示例数据（61 个珠 / 47 个分组 / 7 个分类）';
      view.querySelector('#bp-msg1').innerHTML = '示例数据1：61 个珠 × 7 个分类的构成计数。';
      view.querySelector('#bp-msg2').innerHTML = '示例数据2：61 个珠的分组与 count（96~72825）。';
      renderGrids();
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#bp-t1').addEventListener('click', () => {
    view.querySelector('#bp-pane1').style.display = '';
    view.querySelector('#bp-pane2').style.display = 'none';
    view.querySelector('#bp-t1').classList.add('primary');
    view.querySelector('#bp-t2').classList.remove('primary');
  });
  view.querySelector('#bp-t2').addEventListener('click', () => {
    view.querySelector('#bp-pane1').style.display = 'none';
    view.querySelector('#bp-pane2').style.display = '';
    view.querySelector('#bp-t2').classList.add('primary');
    view.querySelector('#bp-t1').classList.remove('primary');
  });
  view.querySelector('#bp-demo').addEventListener('click', loadDemo);
  view.querySelector('#bp-run').addEventListener('click', run);
  view.querySelector('#bp-pick').addEventListener('click', () => view.querySelector('#bp-drop1').click());
  view.querySelector('#bp-pick1').addEventListener('click', () => view.querySelector('#bp-drop1').click());
  view.querySelector('#bp-pick2').addEventListener('click', () => view.querySelector('#bp-drop2').click());
  view.querySelector('#bp-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(BBP.toCsv(S.data), 'bead_pie_' + Tools.stamp() + '.csv');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#bp-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#bp-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.beadpie.style', JSON.stringify(S.style));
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

  Tools.dropzone(view.querySelector('#bp-drop1'), '.xlsx,.xls,.csv,.tsv,.txt', ingestA);
  Tools.dropzone(view.querySelector('#bp-drop2'), '.xlsx,.xls,.csv,.tsv,.txt', ingestB);

  ui.bind(S, () => paint());

  ui.onExport(() => 'bead_pie_' + Tools.stamp());

  (async function init() {
    renderGrids();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.beadpie.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
