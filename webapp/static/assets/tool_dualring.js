/* 双环旭日图页面（科研作图 → 基础分析）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，
 * 「图形设置」下按原卡片分组：标题配置 / 图形设置 / 扇形颜色 / 图形大小。
 * 内环是分组、外环是亚群；颜色沿内环同色的明度梯度展开。
 */
Pages.tool_dualring = function (view, it) {
  const S = {
    t1: null, data: null, res: null, tab: '1', demo: null,
    style: {
      width: 760, height: 520,
      title: '', subtitle: '', titleSize: 14, titleColor: '#1c2230', titleBold: true,
      font: 'Arial', labelInner: 8, labelOuter: 6, outerMode: 'auto', centerText: '', innerFrac: 0.6,
      colors: {},
    },
  };
  const ui = TK.shell(view, {
    title: it.name || '双环旭日图',
    sub: '内环分组、外环亚群：一层的占比与两层的结构关系同时读出来',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="dr-name">文件名</label>'
    + '<input id="dr-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="dr-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="dr-demo" style="flex:1">示例数据</button></div></div>'
    + '<div class="tk-drop" id="dr-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">A 列分组（相同分组要连在一起）、B 列亚群、C 列数量；'
    + '若再加一列，就按它并排画多幅</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="dr-dims" style="margin:0"></span></div>'
    + '<div id="dr-grid"></div>'
    + '<div class="tk-hint" id="dr-msg">三列：分组 / 亚群 / 数量。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="dr-run">上传</button>'
    + '<button class="btn sm" id="dr-csv">导出明细表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN_SEC = [0, 2];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN_SEC.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  function groupNames() {
    if (!S.res || !S.res.panels.length) return [];
    return S.res.panels[0].groups.map((g) => g.name);
  }
  function paintColors() {
    const box = view.querySelector('#dr-colors');
    if (!box) return;
    const list = groupNames();
    if (!list.length) { box.innerHTML = '<div class="tk-hint">先载入数据，颜色按分组自动分配。</div>'; return; }
    box.innerHTML = list.map((g, i) => '<div class="tk-field">'
      + '<label title="' + TK.esc(g) + '" style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">'
      + TK.esc(g) + '</label>'
      + '<input type="color" data-gcol="' + TK.esc(g) + '" value="'
      + (S.style.colors[g] || SR.PAL[i % SR.PAL.length])
      + '" style="width:44px;height:22px;padding:1px;border:1px solid #dfe5f2;border-radius:4px;background:#fff">'
      + '</div>').join('');
  }

  ui.pane('图形设置',
    sec('标题配置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '请输入标题名' }, S.style.title)
      + TK.field({ key: 'style.subtitle', label: '副标题', type: 'text', ph: '请输入副标题名' }, S.style.subtitle)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({
        key: 'style.titleSize', label: '标题字号', type: 'range', min: 8, max: 26, step: 1,
        tip: '标题字号；副标题按它的 72% 画。',
      }, S.style.titleSize)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="dr-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('图形设置',
      TK.field({
        key: 'style.outerMode', label: '外环标签', type: 'select',
        tip: '自动：切片超过 100 个就隐藏外环标签（再多只会糊成一片）；'
          + '显示：按字号强行画（原图就是这样，会重叠）；隐藏：只留内环分组名。',
        options: [{ v: 'auto', t: '自动（多时隐藏）' }, { v: 'on', t: '显示' }, { v: 'off', t: '隐藏' }],
      }, S.style.outerMode)
      + TK.field({
        key: 'style.labelInner', label: '内环字号', type: 'range', min: 5, max: 18, step: 0.5,
        tip: '内环分组名的字号；写不下时会按扇形角度自动省略。',
      }, S.style.labelInner)
      + TK.field({
        key: 'style.labelOuter', label: '外环字号', type: 'range', min: 4, max: 14, step: 0.5,
        tip: '外环亚群名的字号；弧宽装不下字高时自动省略。',
      }, S.style.labelOuter)
      + TK.field({
        key: 'style.innerFrac', label: '内环宽度', type: 'range', min: 0.3, max: 0.8, step: 0.02,
        tip: '内环外缘占半径的比例：0.6 表示内环到 60% 处、外环占剩下 40%。'
          + '亚群名很长时把它调小，给外环更多径向空间。',
      }, S.style.innerFrac)
      + TK.field({
        key: 'style.centerText', label: '中心文字', type: 'text', ph: '留空则不写',
        tip: '圆心白孔里的字，一般写样本名或「总计」。',
      }, S.style.centerText))
    + sec('扇形颜色',
      '<div class="tk-hint" style="margin:2px 0 6px">图形颜色（内环分组色，外环取它的明度梯度）</div>'
      + '<div id="dr-colors"></div>'
      + '<div class="tk-row" style="margin-top:8px">'
      + '<button class="btn sm" id="dr-rand">随机变色</button>'
      + '<button class="btn sm" id="dr-reset">复位</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="dr-preset">参数复原</button>'
    + '<button class="btn sm primary" id="dr-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：内环每一段是一个分组，弧长等于该组占全体的比例；'
      + '外环把每个分组按亚群再切一刀，颜色是同一色系的深浅——所以「分组之间怎么分」和'
      + '「每个分组内部怎么构成」在一张图里都能读。这就是旭日图相对饼图的价值：饼图只有一层。</p>'
    + '<p><b>数据要求</b>（照着填不会出错）：A 列分组，同一个分组的行要连在一起；'
      + 'B 列亚群，同一分组内不要重名（重名会自动合并求和）；C 列数量必须是非负数字，'
      + '空值写 0，不要带 %、逗号、科学计数法或括号——这些都会被判成非数值而跳过。'
      + '再给一列（如样本类型），就会按它并排画多幅，对应原图的左右两个面板。</p>'
    + '<p><b>标签为什么会少</b>：外环切片一多（这张示例是 13 组 × 15 亚群 = 195 片），'
      + '每个名字只有一两度宽，硬画就糊成一片。默认「自动」在切片超过 100 个时隐藏外环标签，'
      + '只保留内环分组名；要看清亚群名，把「外环标签」改成「显示」并放大画布或调大字号。</p>'
    + '<p><b>颜色怎么读</b>：外环的深浅只表示「这一组里第几大的亚群」，不表示数值——'
      + '数值看弧长。跨分组比较同一个亚群时，请按名字找，不要按颜色深浅找。</p>'
    + '<p><b>方法学出处</b>：Shneiderman 1992（层级数据的空间填充布局）；'
      + 'Munzner 2014《Visualization Analysis and Design》第 8 章（径向布局与角度编码）；'
      + 'Ware 2012（角度与面积的比例判断误差）。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = '';
    i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, num) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:170px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (num ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows, nColMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 4);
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
      + '只预览前 12 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#dr-grid');
    const dims = view.querySelector('#dr-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1, 4);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      const d = SR.parseTable(S.t1);
      S.data = d;
      S.res = SR.compute(d, {});
      paintColors();
      paint();
      if (d.badRows) Tools.toast(d.badRows + ' 行第三列不是数字，已跳过');
      else if (d.groupBreaks) Tools.toast('有分组被拆开了（同一分组出现在多段），已按分组名合并');
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.res) return;
    try {
      ui.setPlot(SR.fig(S.res, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const r = S.res;
    const g0 = r.panels[0];
    const nSub = g0.groups.reduce((a, g) => a + g.subs.length, 0);
    ui.setChips('<span class="chip ok">记录 <b>' + r.data.recs.length + '</b></span>'
      + '<span class="chip">分组 <b>' + g0.groups.length + '</b></span>'
      + '<span class="chip">亚群 <b>' + nSub + '</b></span>'
      + (r.nPanels > 1 ? '<span class="chip">分面 <b>' + r.nPanels + '</b></span>' : '')
      + '<span class="chip">合计 <b>' + Math.round(r.data.total) + '</b></span>');
    const top = g0.groups.slice().sort((a, b) => b.value - a.value)[0];
    ui.setStatus('内环 ' + g0.groups.length + ' 个分组（最大 ' + top.name + ' '
      + (top.value / g0.total * 100).toFixed(1) + '%），外环 ' + nSub + ' 个亚群'
      + (r.nPanels > 1 ? '，' + r.nPanels + ' 个分面并排' : '')
      + '；合计 ' + Math.round(r.data.total) + '。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#dr-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#dr-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/dualring/demo_data.json')).json();
      S.demo = d.rows;
      setT1(d.rows, '示例数据（13 分组 × 15 亚群）');
      view.querySelector('#dr-msg').innerHTML = '示例数据：<b>13</b> 个分组 × <b>15</b> 个亚群，共 <b>195</b> 条。'
        + '外环切片较多，默认隐藏外环标签——可在「图形设置 → 外环标签」里强制显示。';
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
  view.querySelector('#dr-pick').addEventListener('click', () => view.querySelector('#dr-drop').click());
  view.querySelector('#dr-demo').addEventListener('click', loadDemo);
  view.querySelector('#dr-run').addEventListener('click', run);
  view.querySelector('#dr-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(SR.csvOf(S.res), 'dualring_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#dr-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#dr-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  view.addEventListener('input', (e) => {
    const t = e.target;
    if (t && t.dataset && t.dataset.gcol) {
      S.style.colors[t.dataset.gcol] = t.value;
      paint();
    }
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#dr-rand').addEventListener('click', () => {
    const list = groupNames();
    const off = 1 + Math.floor(Math.random() * (SR.PAL.length - 1));
    S.style.colors = {};
    list.forEach((g, i) => { S.style.colors[g] = SR.PAL[(i + off) % SR.PAL.length]; });
    paintColors();
    paint();
  });
  view.querySelector('#dr-reset').addEventListener('click', () => {
    S.style.colors = {};
    paintColors();
    paint();
    Tools.toast('已恢复默认配色');
  });
  view.querySelector('#dr-preset').addEventListener('click', () => {
    const keep = S.style.colors;
    S.style = JSON.parse(JSON.stringify(PRESET));
    S.style.colors = keep;
    syncDom();
    if (S.res) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#dr-save').addEventListener('click', () => {
    try {
      const keep = JSON.parse(JSON.stringify(S.style));
      keep.colors = {};
      localStorage.setItem('kunai.dualring.style', JSON.stringify(keep));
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
    const b = view.querySelector('#dr-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
    paintColors();
  }
  Tools.dropzone(view.querySelector('#dr-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => paint());
  ui.onExport(() => 'dualring_' + Tools.stamp());

  (async function init() {
    renderGrid();
    paintColors();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.dualring.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved, { colors: {} });
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
