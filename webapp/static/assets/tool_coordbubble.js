/* 坐标气泡图页面（数据作图 → 基础分析 → 气泡图）
 *
 * 版式对齐平台卡片：右侧四页签「参数选择 / 上传数据 / 图形设置 / 说明」。
 * 「参数选择」把表格的列指给角色（X / Y / 标签 / 大小 / 分组），换列不用改数据。
 */
Pages.tool_coordbubble = function (view, it) {
  const S = {
    t1: null, data: null,
    map: { x: 0, y: 1, label: 2, size: 3, group: 4 },
    style: Object.assign({}, CBC.DEFAULT_STYLE),
    labTouched: false,
  };
  const ui = TK.shell(view, {
    title: it.name || '坐标气泡图',
    sub: '位置看两个数值列，大小看第三个，颜色看分组；标签写在气泡上方',
  });

  const ROLE_LABEL = { x: 'X 轴数据', y: 'Y 轴数据', label: '气泡标签', size: '气泡大小', group: '分组' };

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    '<div class="tk-hint" style="margin-bottom:8px">把表格的列指给角色。'
    + '标签 / 大小 / 分组都可以选「无」，不选分组时全部同色。</div>'
    + '<div id="cb-roles">'
    + Object.keys(ROLE_LABEL).map((k) => '<div class="tk-field" style="display:block">'
      + '<label for="cb-role-' + k + '">' + ROLE_LABEL[k] + '</label>'
      + '<select class="tk-input" id="cb-role-' + k + '" data-role="' + k + '" style="width:100%;margin-top:3px">'
      + '</select></div>').join('')
    + '</div>'
    + '<div class="tk-hint" style="margin-top:6px">认不出列名时按「第 N 列 · 列名」显示；'
    + 'X / Y 必须是数值列。</div>'
    + '<div id="cb-mapinfo" class="tk-hint" style="margin-top:8px"></div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>把表格粘进来</b></div>'
    + '<textarea class="tk-input tk-area" id="cb-text" spellcheck="false" wrap="off" style="height:132px" '
    + 'placeholder="五列：X / Y / 名称 / 大小 / 分组（可带表头，分组列可省）：&#10;X&#9;Y&#9;Name&#9;Size&#9;Group&#10;48890&#9;48112&#9;United States&#9;152&#9;America"></textarea>'
    + '<div class="tk-drop" id="cb-drop" style="margin-top:6px">或拖入 / 点击选择文件（csv、txt、xlsx、xls）</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="cb-run">开始做图</button>'
    + '<button class="btn sm" id="cb-demo">示例数据</button>'
    + '<button class="btn sm" id="cb-csv">导出数据表</button></div>'
    + '<div class="tk-hint" id="cb-msg">默认第 1 列当 X、第 2 列当 Y、第 3 列当标签、第 4 列当大小、第 5 列当分组；'
    + '列不够时年龄小的角色自动留空，可在「参数选择」里改。</div>'
    + '<div id="cb-grid"></div>');

  /* ---------------- 页签 3：图形设置（六组） ---------------- */
  let secSeq = 0;
  function sec(title, body) {
    return '<details class="wsec"' + (secSeq++ === 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="cb-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('坐标轴设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: '默认取列名' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: '默认取列名' }, S.style.ylab)
      + TK.field({ key: 'style.tickCount', label: '刻度数量', type: 'range', min: 3, max: 10, step: 1 }, S.style.tickCount)
      + TK.field({ key: 'style.labelSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({
        key: 'style.cleanZero', label: '坐标从 0 起', type: 'switch',
        tip: '数据最小值远小于最大值时把轴拉到 0，避免气泡贴边、量级看不出来。',
      }, S.style.cleanZero)
      + TK.field({ key: 'style.grid', label: '显示横向网格', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor))
    + sec('标签设置',
      TK.field({
        key: 'style.labelMode', label: '标签内容', type: 'select',
        options: [{ v: 'name_value', t: '名称(大小)' }, { v: 'name', t: '仅名称' },
          { v: 'value', t: '仅大小' }, { v: 'none', t: '不显示' }],
      }, S.style.labelMode)
      + TK.field({ key: 'style.labelSize2', label: '标签字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.labelSize2)
      + TK.field({ key: 'style.labelColor', label: '标签颜色', type: 'color' }, S.style.labelColor)
      + TK.field({ key: 'style.labelGap', label: '与气泡的间距', type: 'range', min: 0, max: 18, step: 1 }, S.style.labelGap))
    + sec('图例设置',
      TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.legendTitle', label: '图例标题', type: 'text', ph: '留空则不画' }, S.style.legendTitle))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(CBC.PALETTE_NAMES).map((k) => ({ v: k, t: CBC.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + TK.field({ key: 'style.single', label: '不分组时的颜色', type: 'color' }, S.style.single)
      + TK.field({ key: 'style.opacity', label: '气泡透明度', type: 'range', min: 0.3, max: 1, step: 0.02 }, S.style.opacity))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height)
      + TK.field({ key: 'style.rMin', label: '最小气泡半径', type: 'range', min: 2, max: 16, step: 0.5 }, S.style.rMin)
      + TK.field({ key: 'style.rMax', label: '最大气泡半径', type: 'range', min: 8, max: 50, step: 0.5 }, S.style.rMax))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="cb-preset">参数复原</button>'
    + '<button class="btn sm primary" id="cb-save">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：散点图的升级版。两个数值列决定气泡位置，'
      + '第三列决定气泡大小，第四列（分组）决定颜色，标签直接写在气泡上方 —— '
      + '图上同时装了"在哪、多大、属于谁"三层信息。</p>'
    + '<p><b>列怎么摆</b>：先在「参数选择」里把列指给角色，默认是 1→X、2→Y、3→标签、4→大小、5→分组。'
      + '分组列可以不要，选「无」就全部同色。</p>'
    + '<p><b>大小是面积不是半径</b>：半径按 √值 映射，看着大两倍的球，值大约是四倍。'
      + '所以别用"看球估数"的方式读图，数值已经写在标签里了（括号内）。</p>'
    + '<p><b>标签会自己找位置</b>：默认放气泡上方，挤了会依次换到下方、右侧、左侧；'
      + '四个方向都占满时才会回到上方硬放 —— 那种情况下标签可能压住邻居。</p>'
    + '<p><b>边界</b>：气泡重叠时不做避让（挪位置会伪造坐标），密集处请把「最小/最大气泡半径」'
      + '调小，或者减少标签内容。图里只有相关性与分布形态，<b>不构成因果或显著性证据</b>。</p>'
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
    const el = view.querySelector('#cb-grid');
    if (el) el.innerHTML = gridOf(S.t1, 5);
  }

  /* ---------------- 列 → 角色 ---------------- */
  function renderRoles() {
    const head = (S.t1 && S.t1[0]) || [];
    Object.keys(ROLE_LABEL).forEach((k) => {
      const sel = view.querySelector('#cb-role-' + k);
      if (!sel) return;
      const allowNone = (k === 'label' || k === 'size' || k === 'group');
      let html = allowNone ? '<option value="-1">无</option>' : '';
      head.forEach((h, i) => {
        html += '<option value="' + i + '">第 ' + (i + 1) + ' 列 · ' + TK.esc(String(h == null ? '' : h)) + '</option>';
      });
      sel.innerHTML = html;
      const v = S.map[k] == null ? -1 : S.map[k];
      sel.value = String(v < 0 || v >= head.length ? -1 : v);
      if (!allowNone && (v < 0 || v >= head.length)) sel.value = '0';
    });
    const info = view.querySelector('#cb-mapinfo');
    if (info && S.data) {
      info.innerHTML = '已按当前映射读出 <b>' + S.data.n + '</b> 个点，'
        + '<b>' + S.data.groups.length + '</b> 个分组'
        + (S.data.hasSize ? '，大小列取值 ' + S.data.smin + '–' + S.data.smax : '，未指定大小列');
    }
  }

  function applyMap() {
    const read = (k) => {
      const el = view.querySelector('#cb-role-' + k);
      return el ? parseInt(el.value, 10) : -1;
    };
    S.map = { x: read('x'), y: read('y'), label: read('label'), size: read('size'), group: read('group') };
    if (S.map.x < 0) S.map.x = 0;
    if (S.map.y < 0) S.map.y = 1;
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
    const ta = view.querySelector('#cb-text');
    try {
      S.t1 = parseText(ta ? ta.value : '');
      /* 列数与默认映射不符时，自动收缩到"有的列" */
      const nCol = S.t1[0].length;
      S.map = {
        x: 0, y: nCol > 1 ? 1 : 0,
        label: nCol > 2 ? 2 : -1, size: nCol > 3 ? 3 : -1, group: nCol > 4 ? 4 : -1,
      };
      renderGrid();
      renderRoles();
      applyMap();
      rebuild(true);
    } catch (err) {
      console.error(err);
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function rebuild(resetLabs) {
    if (!S.t1) return;
    try {
      S.data = CBC.parseTable(S.t1, S.map);
      if (resetLabs || !S.labTouched) {
        S.style.xlab = S.data.labs[0];
        S.style.ylab = S.data.labs[1];
        syncDom();
      }
      renderRoles();
      paint();
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.data) return;
    try {
      ui.setPlot(CBC.render(S.data, S.style));
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    ui.setChips('<span class="chip ok">气泡 <b>' + d.n + '</b></span>'
      + '<span class="chip">分组 <b>' + (d.groups.length || '无') + '</b></span>'
      + (d.hasSize ? '<span class="chip">大小 <b>' + d.smin + '–' + d.smax + '</b></span>' : '')
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.n + ' 个气泡；X = ' + d.labs[0] + '（' + d.xmin + '–' + d.xmax + '），Y = '
      + d.labs[1] + '（' + d.ymin + '–' + d.ymax + '）；'
      + (d.groups.length ? d.groups.length + ' 个分组：' + d.groups.join(' / ') : '未分组（单色）')
      + '；气泡半径按 √大小 映射。');
  }

  /* ---------------- 数据入口 ---------------- */
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/coordbubble/demo_data.json')).json();
      const ta = view.querySelector('#cb-text');
      if (ta) ta.value = d.rows.map((r) => r.join('\t')).join('\n');
      S.labTouched = false;
      const msg = view.querySelector('#cb-msg');
      if (msg) msg.innerHTML = '示例数据：' + (d.rows.length - 1) + ' 个点，5 列（X / Y / 国家 / 店铺数 / 区域）。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      const ta = view.querySelector('#cb-text');
      if (ta) ta.value = rows.map((r) => r.join('\t')).join('\n');
      S.labTouched = false;
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#cb-run').addEventListener('click', run);
  view.querySelector('#cb-demo').addEventListener('click', loadDemo);
  view.querySelector('#cb-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(CBC.toCsv(S.data), 'coord_bubble_' + Tools.stamp() + '.csv');
  });
  view.querySelectorAll('[data-role]').forEach((sel) => {
    sel.addEventListener('change', () => { applyMap(); S.labTouched = false; rebuild(true); });
  });
  view.querySelector('#cb-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#cb-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#cb-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    S.labTouched = false;
    if (S.data) { S.style.xlab = S.data.labs[0]; S.style.ylab = S.data.labs[1]; }
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#cb-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.coordbubble.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#cb-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#cb-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'style.xlab' || path === 'style.ylab') S.labTouched = true;
    paint();
  });

  ui.onExport(() => 'coord_bubble_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.coordbubble.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
