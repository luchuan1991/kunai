/* 多列森林图（数据作图卡片）
 *
 * 一张表 + 一个「首行是否 overall」的开关，出一张多分组亚组森林图。
 * 改配色/列宽/字号只重画，不重新解析。
 */
Pages.tool_forestmulti = function (view, it) {
  const PAL = ['#2E9E8F', '#8E7CC3', '#5B8FF9', '#E49444', '#D65FA0', '#4FB3D9'];

  const PRESET = {
    width: 0, height: 0,
    font: 'Arial', labelSize: 10, valueSize: 9.4, tickSize: 8.2, groupSize: 10.5,
    rowH: 18, headH: 22, plotW: 108,
    showGroupName: true, showRef: true, showFrame: true, showNote: true,
    headerBg: '#e8eaed', stripeColor: '#f6f7f9', refColor: '#b9a7d6', frameColor: '#c9d0dd',
    bg: '#ffffff',
    colors: PAL.slice(), groupNames: [],
    note: '',
    refValue: 1,
  };

  const S = {
    rows: null, res: null, name: '',
    params: { overall: 'N' },
    style: JSON.parse(JSON.stringify(PRESET)),
    running: false, statusText: '',
  };

  const ui = TK.shell(view, {
    title: it.name || '多列森林图',
    sub: '一圈 Variables + 若干组「描述列 + 森林」，每组各自的对数刻度与参考线',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.overall', label: '首行是否为 overall', type: 'select',
      options: [{ v: 'N', t: '否（无总体行）' }, { v: 'Y', t: '是（放在图最底部）' }],
      tip: '表格里除表头外的第一行若为总体统计信息，选「是」：该行会从原位置抽出，'
        + '画在最后一行并用菱形标记。选「否」则按原顺序画。',
    }, S.params.overall)
    + '<div class="tk-hint" style="margin-top:6px">'
    + '表格要求：首列亚组名；每个分组必须以 <b>Estimate / Lower / Upper</b> 三列开头（列名要完全一致），'
    + '并在其后放一列名为 <b>ColumnForGraph</b> 的空列来指定森林图的位置。'
    + '三列之间不能插入别的列，也不能把别的列叫成 ColumnForGraph。</div>'
    + '<div class="tk-row" style="margin-top:10px"><button class="btn sm primary fm-run" id="fm-next">下一步</button></div>'
    + '<div class="tk-hint" id="fm-param-hint" style="margin-top:6px"></div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="fm-name">文件名</label>'
    + '<input id="fm-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 10px">'
    + '<button class="btn sm primary" id="fm-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="fm-demo" style="flex:1">示例数据</button></div>'
    + '<div class="tk-drop" id="fm-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首列亚组名，其余按 Estimate/Lower/Upper 分组</span></div>'
    + '<textarea class="tk-input tk-area" id="fm-text" spellcheck="false" style="height:80px;margin-top:8px" '
    + 'placeholder="或直接粘贴：Tab / 逗号分隔，第一行是表头"></textarea>'
    + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="fm-parse">解析粘贴内容</button></div>'
    + '<div id="fm-grid" style="margin-top:8px"></div>'
    + '<div class="tk-hint" id="fm-msg">首列是亚组名；只填了名字、没有数值的行会按「亚组标题」处理。</div>'
    + '<div class="tk-row" style="margin-top:10px;flex-wrap:wrap">'
    + '<button class="btn sm primary fm-run">开始做图</button>'
    + '<button class="btn sm" id="fm-csv">导出数值</button></div>'
    + '<div class="tk-hint" id="fm-dirty" style="margin-top:6px"></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN = [0];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('图形设置',
      TK.field({
        key: 'style.plotW', label: '每个森林图宽度', type: 'range', min: 70, max: 240, step: 2,
        tip: '一个分组的森林图占多宽。分组多时调小一点，整张图才不至于太宽。',
      }, S.style.plotW)
      + TK.field({ key: 'style.rowH', label: '数据行高', type: 'range', min: 14, max: 30, step: 1 }, S.style.rowH)
      + TK.field({ key: 'style.headH', label: '亚组标题行高', type: 'range', min: 16, max: 34, step: 1 }, S.style.headH)
      + TK.field({ key: 'style.showGroupName', label: '显示分组名', type: 'switch' }, S.style.showGroupName)
      + TK.field({ key: 'style.showRef', label: '显示无效线（x=1）', type: 'switch' }, S.style.showRef)
      + TK.field({ key: 'style.showFrame', label: '显示外框', type: 'switch' }, S.style.showFrame)
      + TK.field({ key: 'style.showNote', label: '显示脚注', type: 'switch' }, S.style.showNote))
    + sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: ['Arial', 'Times', 'Georgia', 'SimHei', 'Microsoft YaHei'],
      }, S.style.font)
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.labelSize', label: '亚组名字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.valueSize', label: '数值字号', type: 'range', min: 7, max: 14, step: 0.5 }, S.style.valueSize)
      + '</div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.groupSize', label: '分组名字号', type: 'range', min: 8, max: 16, step: 0.5 }, S.style.groupSize)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 12, step: 0.5 }, S.style.tickSize)
      + '</div>')
    + sec('位置自定义',
      '<div class="tk-hint" style="margin:0 0 4px">分组名称（默认 Group1、Group2…）</div>'
      + '<div id="fm-names"></div>'
      + TK.field({ key: 'style.width', label: '总宽度（0 = 按内容自适应）', type: 'number', num: true, step: 20, min: 0 }, S.style.width))
    + sec('图形颜色',
      '<div id="fm-colors" class="tk-grid2"></div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.headerBg', label: '标题行底色', type: 'color' }, S.style.headerBg)
      + TK.field({ key: 'style.stripeColor', label: '交替行底色', type: 'color' }, S.style.stripeColor)
      + '</div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.refColor', label: '无效线颜色', type: 'color' }, S.style.refColor)
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg)
      + '</div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="fm-preset">参数复原</button>'
    + '<button class="btn sm primary" id="fm-save">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图在做什么</b>：同一个亚组结构（年龄、ADL、疼痛…）在几个不同模型/队列里的效应值'
      + '并排放，看结论是否一致。每个分组都是独立的一套 Estimate / Lower / Upper。</p>'
    + '<p><b>怎么读</b>：点 = 效应值（OR、HR、RR 都行），横线 = 95% 置信区间；'
      + '竖虚线是无效线（OR=1）。<b>横线跨过无效线</b>说明该亚组的效应不显著——'
      + '本例里 `0.663 (0.441, 0.3796)` 这种下限比上限还大的数据要留意，可能是录入时把上下限写反了。</p>'
    + '<p><b>为什么每个分组各自的刻度</b>：不同模型的效应值量级可能差一个数量级'
      + '（本例第一组 0.02–4.3，第二组 0.01–21），共用一个轴会把点全挤在两端。'
      + '所以每组各自一条 log 轴，刻度也各自标在底部，看图时注意<b>不要横向比较位置</b>，'
      + '要比就比数值和是否跨过 1。</p>'
    + '<p><b>亚组标题怎么识别</b>：只填了名字、没有任何数值的行，且它上一行是有数据的行，'
      + '就当作亚组标题（灰底加粗）。像「60-70」「Fully Independent」这种没有数据的参照组'
      + '会按普通行显示——它们上一行也是空行，所以不会被误判成标题。</p>'
    + '<p><b>overall 行</b>：参数选「是」时，表格第一条数据行会被抽出来放到最底部，'
      + '并画成菱形（宽度 = 总体效应的置信区间）。</p>'
    + '<p><b>写文章时的提醒</b>：① 亚组分析属于多重比较，结论应说明是探索性的；'
      + '② 各组的参照水平要一致，否则 OR 的方向没法直接比；'
      + '③ 图里给的是模型调整后的效应值时，脚注要写清调整了哪些协变量。</p>'
    + '</div>');

  /* ---------------- 预览表 ---------------- */
  function letter(i) { return String.fromCharCode(65 + (i % 26)); }
  function cell(v, head, num) {
    const t = v == null ? '' : String(v);
    return '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;max-width:96px;'
      + 'overflow:hidden;text-overflow:ellipsis;' + (head ? 'font-weight:600;' : '')
      + (num ? 'text-align:right;font-variant-numeric:tabular-nums;' : '') + '" title="'
      + TK.esc(t) + '">' + TK.esc(t) + '</td>';
  }
  function renderGrid() {
    const host = view.querySelector('#fm-grid');
    if (!host) return;
    const rows = S.rows;
    if (!rows || !rows.length) { host.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。</div>'; return; }
    const head = rows[0];
    const nCol = Math.min(head.length, 7);
    const nRow = Math.min(rows.length - 1, 8);
    let h = '<div style="max-height:170px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (_, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr>'
      + '<tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + head.slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>' + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j > 0)).join('') + '</tr>';
    }
    host.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 '
      + nRow + ' 行 · ' + (rows.length - 1) + ' 行 × ' + head.length + ' 列</div>';
  }

  /* ---------------- 分组名与配色（分组数变化时重建） ---------------- */
  function renderBlocks(n) {
    const names = view.querySelector('#fm-names');
    if (names) {
      let h = '';
      for (let i = 0; i < n; i++) {
        h += TK.field({ key: 'style.groupNames.' + i, label: '第 ' + (i + 1) + ' 组名称', type: 'text',
          ph: 'Group' + (i + 1) }, (S.style.groupNames && S.style.groupNames[i]) || '');
      }
      names.innerHTML = h;
    }
    const cols = view.querySelector('#fm-colors');
    if (cols) {
      let h = '';
      for (let i = 0; i < Math.max(2, n); i++) {
        h += TK.field({ key: 'style.colors.' + i, label: '第 ' + (i + 1) + ' 组颜色', type: 'color' },
          S.style.colors[i] || PAL[i % PAL.length]);
      }
      cols.innerHTML = h;
    }
  }

  /* ---------------- 绘图 ---------------- */
  function paint() {
    if (!S.res) return;
    ui.setPlot(FMULTIF.fig(S.res, S.style));
    const r = S.res;
    ui.setChips('<span class="chip">分组 <b>' + r.nBlocks + '</b></span>'
      + '<span class="chip">行 <b>' + r.nRows + '</b></span>'
      + '<span class="chip">数据行 <b>' + r.nData + '</b></span>'
      + (r.overall ? '<span class="chip ok">含 overall</span>' : ''));
    const el = document.getElementById('tk-status');
    if (el) el.textContent = S.statusText;
  }

  /* ---------------- 运行 ---------------- */
  async function run() {
    if (S.running) return;
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    S.running = true;
    const btns = view.querySelectorAll('.fm-run');
    btns.forEach((b) => {
      if (!b.dataset.label) b.dataset.label = b.textContent;
      b.disabled = true;
      b.textContent = '解析中…';
    });
    const t0 = performance.now();
    try {
      const res = FMULTI.parse(S.rows, { overall: S.params.overall === 'Y' });
      S.res = res;
      renderBlocks(res.nBlocks);
      syncDom();
      const secs = ((performance.now() - t0) / 1000).toFixed(2);

      const notes = [];
      /* 上下限写反是小数字段最常见的录入错误，顺手体检一下 */
      let flipped = 0;
      const rowsAll = res.items.concat(res.overall ? [res.overall] : []);
      rowsAll.forEach((it) => {
        it.cells.forEach((c) => {
          if (isFinite(c.low) && isFinite(c.up) && c.low > c.up) flipped++;
        });
      });
      if (flipped) notes.push(flipped + ' 个置信区间下限 > 上限，检查是否录入时写反');
      if (!res.overall && S.params.overall === 'Y') notes.push('没找到可作为 overall 的数据行');

      const ranges = res.blocks.map((b) => b.range.lo.toFixed(2) + '–' + b.range.hi.toFixed(1)).join('；');
      /* 没有数据的行有两类：亚组标题（灰底）和空参照组（如「60-70」），要分开报 */
      const nHead = res.items.filter((x) => x.isHeader).length;
      const nBlank = res.nRows - res.nData - nHead;
      S.statusText = res.nBlocks + ' 个分组、' + res.nRows + ' 行（数据 ' + res.nData + ' 行，标题 '
        + nHead + ' 行' + (nBlank ? '，空参照行 ' + nBlank + ' 行' : '') + '）；各分组 log 轴范围 ' + ranges
        + (notes.length ? '；' + notes.join('；') : '')
        + '；用时 ' + secs + 's';

      const dirty = view.querySelector('#fm-dirty');
      if (dirty) dirty.textContent = '当前结果已生效。改配色/列宽/字号只重画。';
      const hint = view.querySelector('#fm-param-hint');
      if (hint) hint.innerHTML = '识别到 <b>' + res.nBlocks + '</b> 个分组，数据行 <b>' + res.nData + '</b>，'
        + '亚组标题 <b>' + nHead + '</b>';
      paint();
      Tools.toast('完成：' + res.nBlocks + ' 组 × ' + res.nData + ' 行');
    } catch (e) {
      console.error(e);
      S.res = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(e.message) + '</div>');
      Tools.toast(e.message, true);
    } finally {
      S.running = false;
      btns.forEach((b) => { b.disabled = false; b.textContent = b.dataset.label || '开始做图'; });
    }
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 2) throw new Error('至少要有表头 + 1 行数据');
    S.rows = rows;
    S.name = label;
    const el = view.querySelector('#fm-name');
    if (el) el.value = label;
    const head = rows[0].map((v) => String(v == null ? '' : v).trim());
    const msg = view.querySelector('#fm-msg');
    if (msg) {
      const nEst = head.filter((h) => /^estimate$/i.test(h.replace(/\s/g, ''))).length;
      msg.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行 × ' + head.length
        + ' 列；识别到 <b>' + nEst + '</b> 个 Estimate（即 ' + nEst + ' 个分组）。';
    }
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/forestmulti/demo_data.json', { cache: 'no-store' })).json();
      setTable(d.rows, '示例 · 4 组 × 亚组森林图');
      await run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      setTable(rows, file.name);
      await run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelectorAll('.fm-run').forEach((b) => b.addEventListener('click', run));
  view.querySelector('#fm-next').addEventListener('click', () => {
    if (!S.rows) {
      const tab = [...view.querySelectorAll('.tk-tab')].find((x) => x.textContent.trim() === '上传数据');
      if (tab) tab.click();
      Tools.toast('先在「上传数据」里载入表格', true);
      return;
    }
    run();
  });
  view.querySelector('#fm-pick').addEventListener('click', () => view.querySelector('#fm-drop').click());
  view.querySelector('#fm-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#fm-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelector('#fm-parse').addEventListener('click', async () => {
    const txt = view.querySelector('#fm-text').value.trim();
    if (!txt) { Tools.toast('先把表粘进来', true); return; }
    try {
      setTable(Tools.parseCsv(txt), '粘贴数据');
      await run();
    } catch (e) { Tools.toast(e.message, true); }
  });

  view.querySelector('#fm-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先做图，再导出', true); return; }
    Tools.download(FMULTI.csvOf(S.res), 'MultiForest_' + Tools.stamp() + '.csv', 'text/csv');
  });

  view.querySelector('#fm-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    if (S.res) renderBlocks(S.res.nBlocks);
    syncDom();
    paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#fm-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.forestmulti', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    view.querySelectorAll('[data-for]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.for);
      el.textContent = v == null ? '' : v;
    });
  }

  ui.bind(S, (path) => {
    if (/^params\./.test(path)) {
      const hint = view.querySelector('#fm-param-hint');
      if (hint && S.res) hint.textContent = '参数已改，点「下一步」重新解析。';
      return;
    }
    paint();
  });

  ui.onExport(() => 'MultiForest_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.forestmulti') || 'null');
      if (saved && saved.style) {
        S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
