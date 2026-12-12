/* 分组比例柱状图页面（科研作图 → 基础分析 → 柱状/条形）
 *
 * 一张长表：Group / category / type / 若干处理列。
 * 图形设置五组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 */
Pages.tool_propstack = function (view, it) {
  const S = {
    t1: null, model: null,
    style: Object.assign({}, PRS.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '分组比例柱状图',
    sub: '每个分组一个面板，柱内按类型堆到 100%',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>把长表粘进来</b></div>'
    + '<textarea class="tk-input tk-area" id="ps-text" spellcheck="false" wrap="off" style="height:150px" '
    + 'placeholder="四列起：分组 / 门类 / 类型 / 处理1 / 处理2…：&#10;Group&#9;category&#9;type&#9;IgA+&#9;IgA-&#10;Duodenum&#9;Bacteroidetes&#9;A1&#9;30&#9;40"></textarea>'
    + '<div class="tk-drop" id="ps-drop" style="margin-top:6px">或拖入 / 点击选择文件（csv、txt、xlsx、xls）</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="ps-run">开始做图</button>'
    + '<button class="btn sm" id="ps-demo">示例数据</button>'
    + '<button class="btn sm" id="ps-csv">导出数据表</button></div>'
    + '<div class="tk-hint" id="ps-msg">前三列固定为 分组 / 门类 / 类型，后面每一列是一个处理；每组每处理会自动归一到 100%。</div>'
    + '<div id="ps-grid"></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body) {
    return '<details class="wsec"' + (secSeq++ === 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times New Roman' },
          { v: 'Microsoft YaHei', t: '微软雅黑' }],
      }, S.style.font)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.xSize', label: '处理名字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.xSize)
      + TK.field({ key: 'style.panelTitleSize', label: '面板标题字号', type: 'range', min: 8, max: 20, step: 0.5 }, S.style.panelTitleSize)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.legendSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="ps-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('图形设置',
      TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: 'Relative abundance' }, S.style.ylab)
      + TK.field({
        key: 'style.norm', label: '堆叠口径', type: 'select',
        tip: '按比例：每根柱归一到 100%（常见）；按原始值：直接用原始数，柱子高低就不等了。',
        options: [{ v: 'percent', t: '按比例（归一到 100%）' }, { v: 'raw', t: '按原始值' }],
      }, S.style.norm)
      + TK.field({ key: 'style.panelGap', label: '面板间距', type: 'range', min: 8, max: 120, step: 2 }, S.style.panelGap)
      + TK.field({ key: 'style.barRatio', label: '柱宽比例', type: 'range', min: 0.2, max: 0.9, step: 0.01 }, S.style.barRatio)
      + TK.field({ key: 'style.tickCount', label: '刻度数量', type: 'range', min: 2, max: 10, step: 1 }, S.style.tickCount)
      + TK.field({ key: 'style.grid', label: '横向网格', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend))
    + sec('图形颜色',
      TK.field({
        key: 'style.scheme', label: '配色方案', type: 'select',
        tip: '每个类型一色；同一类型在所有面板里必须同色，否则横向没法比。',
        options: Object.keys(PRS.SCHEME_NAMES).map((k) => ({ v: k, t: PRS.SCHEME_NAMES[k] })),
      }, S.style.scheme)
      + '<div id="ps-colors" style="margin-top:4px"></div>'
      + '<div class="tk-row"><button class="btn sm" id="ps-reset-color">按方案取色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 560 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height)
      + TK.field({ key: 'style.xRotate', label: '处理名角度', type: 'range', min: -90, max: 0, step: 5 }, S.style.xRotate))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ps-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ps-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：每个分组（如 Duodenum、Colon）一个面板，面板里每个处理一根 100% 堆叠柱；'
      + '每个色段是一个类型（如 A1/A2/A3），图例按门类（category）分组排列。</p>'
    + '<p><b>柱子高度不携带总量信息</b>：每根柱都归一到 1.0，所以"哪组总量大"看不出来。'
      + '要比较总量，请另做一张非归一化的柱状图。</p>'
    + '<p><b>堆叠顺序固定</b>：按数据里门类与类型首次出现的顺序，不按数值排序。'
      + '排序会让不同面板的同色段错位，横向就没法比了。</p>'
    + '<p><b>同色必须同类型</b>：颜色是类型标识，跨面板一致；改色时一次改的是所有面板，'
      + '不存在"这面板换个色"的说法。</p>'
    + '<p><b>数据格式</b>：前三列固定为 分组 / 门类 / 类型，其后每一列是一个处理（如 IgA+、IgA-）。'
      + '某组缺某类型就留空，不会画成 0 高度段。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, numTxt) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:120px;overflow:hidden;text-overflow:ellipsis;'
    + 'color:#4a5262;' + (numTxt ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows, nColMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 5);
    const nRow = Math.min(rows.length - 1, 16);
    let h = '<div style="max-height:250px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
      + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, j >= 3 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 16 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#ps-grid');
    if (el) el.innerHTML = gridOf(S.t1, 5);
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
    try {
      S.t1 = parseText(view.querySelector('#ps-text').value);
      S.model = PRS.parseRows(S.t1);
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
    if (!S.model) return;
    try {
      ui.setPlot(PRS.render(S.model, S.style));
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const m = S.model;
    ui.setChips('<span class="chip ok">分组 <b>' + m.nG + '</b></span>'
      + '<span class="chip">门类 <b>' + m.cats.length + '</b></span>'
      + '<span class="chip">类型 <b>' + m.nType + '</b></span>'
      + '<span class="chip">处理 <b>' + m.nT + '</b></span>'
      + (m.skipped ? '<span class="chip">跳过 <b>' + m.skipped + '</b> 行</span>' : ''));
    ui.setStatus(m.nG + ' 个分组（' + m.groups.join(' / ') + '）× ' + m.nT + ' 个处理（'
      + m.treats.join(' / ') + '），' + m.cats.length + ' 个门类 / ' + m.nType + ' 个类型；'
      + (S.style.norm === 'raw' ? '按原始值堆叠（柱高可直接比总量）' : '每组每处理归一到 100%（柱高只表示构成）') + '。');
  }

  /* ---------------- 颜色槽 ---------------- */
  function renderColorSlots() {
    const box = view.querySelector('#ps-colors');
    if (!box || !S.model) return;
    let h = '';
    S.model.cats.forEach((c) => {
      const list = S.model.types.filter((t) => t.cat === c);
      if (!list.length) return;
      h += '<div class="tk-hint" style="margin:6px 0 2px">' + TK.esc(c) + '</div>';
      list.forEach((t) => {
        const idx = S.model.types.findIndex((x) => x.name === t.name);
        h += '<div class="tk-field"><label title="' + TK.esc(t.name) + '">' + TK.esc(t.name) + '</label>'
          + '<input type="color" data-tcol="' + TK.esc(t.name) + '" value="' + PRS.colorOf(S.style, t.name, idx) + '" '
          + 'style="width:44px;height:22px;padding:0;border:1px solid #d7dce6;border-radius:4px;background:#fff"></div>';
      });
    });
    box.innerHTML = h;
    box.querySelectorAll('[data-tcol]').forEach((el) => {
      el.addEventListener('input', () => {
        S.style.typeColors = Object.assign({}, S.style.typeColors);
        S.style.typeColors[el.dataset.tcol] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 数据入口 ---------------- */
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/propstack/demo_data.json')).json();
      view.querySelector('#ps-text').value = d.rows.map((r) => r.join('\t')).join('\n');
      const msg = view.querySelector('#ps-msg');
      if (msg) msg.innerHTML = '示例数据：' + (d.rows.length - 1) + ' 行（2 分组 × 4 门类 × 3 类型 × 2 处理）。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      view.querySelector('#ps-text').value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#ps-run').addEventListener('click', run);
  view.querySelector('#ps-demo').addEventListener('click', loadDemo);
  view.querySelector('#ps-csv').addEventListener('click', () => {
    if (!S.model) { Tools.toast('还没有结果', true); return; }
    Tools.download(PRS.toCsv(S.model), 'prop_stack_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#ps-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#ps-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  view.querySelector('#ps-reset-color').addEventListener('click', () => {
    S.style.typeColors = {};
    renderColorSlots();
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ps-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorSlots();
    if (S.model) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ps-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.propstack.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#ps-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#ps-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'style.scheme') {
      S.style.typeColors = {};
      renderColorSlots();
    }
    paint();
  });

  ui.onExport(() => 'prop_stack_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.propstack.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
