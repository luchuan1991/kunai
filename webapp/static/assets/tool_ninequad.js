/* 九象限图（转录-蛋白 / 转录-表观）：两张 logFC 表 → 九块散点 + 归属表
 *
 * 右侧四页签（参数选择 / 上传数据 / 图形设置 / 说明），与平台卡片一致；
 * 上传页用「数据一 / 数据二」两个槽位，点哪个就编辑哪个。
 */
Pages.tool_ninequad = function (view, it) {
  const S = {
    t1: null, t2: null, name1: '', name2: '', res: null,
    active: 1, view: 'fig',
    params: { t1: 1, t2: 1 },
    style: Object.assign({}, NQ.DEFAULT_STYLE, { colors: NQ.COLORS.slice() }),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '两张 logFC 表按物质名对齐，用两个阈值切九块：一眼看出同向、反向与只在一侧显著',
  });

  /* 舞台顶部：图 / 表 切换 */
  const stage = view.querySelector('.tk-stage');
  stage.insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="nq-views">'
    + '<button class="tk-figbtn on" data-nv="fig">九象限图</button>'
    + '<button class="tk-figbtn" data-nv="table">归属表</button></div>');

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.t1', label: 'logFC 阈值 1', type: 'number', num: true, step: 0.1, min: 0,
      tip: '数据一（横轴）的差异倍数阈值，取正值。默认 1 即 |log2FC| > 1（约 2 倍）。',
    }, S.params.t1)
    + TK.field({
      key: 'params.t2', label: 'logFC 阈值 2', type: 'number', num: true, step: 0.1, min: 0,
      tip: '数据二（纵轴）的差异倍数阈值，取正值。两轴可以不同，比如 RNA 用 1、蛋白用 0.58。',
    }, S.params.t2)
    + '<div class="tk-hint">阈值只影响「算不算差异」，不改动原始 logFC。'
    + '改完立即重算，不用重新上传。</div>'
    + '<div class="tk-note" id="nq-th-hint"></div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="nq-next">下一步</button></div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="nq-name">文件名</label>'
    + '<input id="nq-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="nq-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="nq-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-hint" style="margin-bottom:4px">当前编辑哪个文件（点一下切换）：</div>'
    + '<div class="tk-row" id="nq-slots" style="gap:6px;margin-bottom:8px">'
    + '<button class="btn sm primary" data-slot="1" style="flex:1">数据一（X）</button>'
    + '<button class="btn sm" data-slot="2" style="flex:1">数据二（Y）</button></div>'
    + '<div class="tk-drop" id="nq-drop">把当前槽位的数据表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">两列：物质名 / logFC</span></div>'
    + '<div id="nq-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="nq-msg">两张表按第一列物质名对齐，只画两边都有的物质。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="nq-run">上传</button>'
    + '<button class="btn sm" id="nq-csv">导出归属表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const qFields = NQ.QINFO.map((info, i) => TK.field({
    key: 'style.colors.' + i, label: info.label, type: 'color',
  }, S.style.colors[i])).join('');

  ui.pane('图形设置',
    /* 九个色块排单列：两列时左边那格的色块紧贴右边那格的文字，
     * 看起来像「色块属于下一行」的标签，容易点错。 */
    sec('图形颜色', '<div style="margin-bottom:6px">' + qFields + '</div>'
      + TK.field({ key: 'style.border', label: '边框颜色', type: 'color' }, S.style.border))
    + sec('图表设置',
      TK.field({ key: 'style.pointSize', label: '点大小', type: 'range', min: 1.5, max: 8, step: 0.1 }, S.style.pointSize)
      + TK.field({ key: 'style.pointAlpha', label: '点透明度', type: 'range', min: 0.1, max: 1, step: 0.05 }, S.style.pointAlpha)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.showZero', label: '显示零参考线', type: 'switch' }, S.style.showZero)
      + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.rowCap', label: '表格显示行数', type: 'number', num: true, step: 10, min: 5, max: 200 }, S.style.rowCap))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xTitle', label: 'X 轴标题', type: 'text', ph: '留空不显示' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text', ph: '留空不显示' }, S.style.yTitle)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.labelSize', label: '轴标题字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 340 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="nq-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="nq-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b><br>同一个物质，在转录组里有一个 log2FC（横轴），在蛋白组里也有一个（纵轴）。'
    + '一个点就是一个物质，它的位置同时说明「RNA 变了多少」和「蛋白变了多少」。'
    + '两条阈值虚线把平面切成九块，读图只需看它落在哪一块。</p>'
    + '<p><b>九块的含义</b><br>'
    + 'Q3 / Q7（右上 / 左下）：两边都差异且<b>同向</b>，转录和蛋白一起升或一起降，最可信；<br>'
    + 'Q1 / Q9（左上 / 右下）：两边都差异但<b>反向</b>，常见于转录后调控、降解或翻译抑制；<br>'
    + 'Q2 / Q8（中上 / 中下）：只有<b>数据二</b>（纵轴，如蛋白）差异；<br>'
    + 'Q4 / Q6（左中 / 右中）：只有<b>数据一</b>（横轴，如 RNA）差异，可能是蛋白未检出或翻译效率低；<br>'
    + 'Q5（中央）：两边都不差异。</p>'
    + '<p><b>阈值怎么定</b><br>默认 1（即 |log2FC| &gt; 1，约 2 倍）。'
    + '两个阈值可以不同：蛋白组噪声大、倍数普遍偏低时常用 0.58（1.5 倍）配 RNA 的 1。'
    + '阈值改大，彩色区变小、中央区变大，不要为了「让图上多几个点」而调小阈值。</p>'
    + '<p><b>为什么按物质名对齐</b><br>两张表顺序常常不同、条数也可能不等。'
    + '本卡只画两边都有的物质，单侧缺失的条数写进状态栏；同名重复只取第一条。'
    + '如果对齐后数量骤减，多半是命名不一致（大小写、后缀、基因 ID vs 基因名）。</p>'
    + '<p><b>三条限制</b><br>'
    + '① logFC 是倍数不是显著性：没有 p 值/校正后 q 值参与，严格做法应先用差异分析（如 DESeq2 / limma）'
    + '筛出显著集合，再用这张图看一致性；'
    + '② 点在阈值线附近时对阈值极敏感，别把「刚好过线」当成结论；'
    + '③ 转录与蛋白的倍数不可直接比大小（平台与定量方式不同），这张图看的是方向和有无，不是谁更强。</p>'
    + '<p><b>示例数据</b><br>RNA 与蛋白各 1090 个同名物质，阈值 1/1 时：'
    + '同向 195、反向 186、仅数据一 229、仅数据二 217、均非差异 263。'
    + '其中 Q3（同向上调）92 个、Q7（同向下调）103 个。</p>'
    + '</div>');

  /* ---------------- 预览 ---------------- */
  const letter = (i) => {
    let s = '';
    i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function renderGrid() {
    const el = view.querySelector('#nq-grid');
    if (!el) return;
    const t = S.active === 1 ? S.t1 : S.t2;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">数据' + (S.active === 1 ? '一' : '二')
        + ' 还没有内容。点「选择文件」，或点「示例数据」一次载入两张。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 3);
    let h = '<div style="max-height:200px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (_, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('')
      + '</tr><tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + (t[0] || []).slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 16).forEach((r, i) => {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 2) + '</th>'
        + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j > 0)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '数据' + (S.active === 1 ? '一' : '二') + '：' + (t.length - 1) + ' 行，只预览前 '
      + Math.min(15, t.length - 1) + ' 行。</div>';
  }

  function setActive(slot) {
    S.active = slot;
    view.querySelectorAll('#nq-slots [data-slot]').forEach((b) => {
      b.classList.toggle('primary', +b.dataset.slot === slot);
    });
    const t = slot === 1 ? S.t1 : S.t2;
    const nameEl = view.querySelector('#nq-name');
    if (nameEl) nameEl.value = (slot === 1 ? S.name1 : S.name2) || '';
    renderGrid();
    const msg = view.querySelector('#nq-msg');
    if (msg && t) {
      msg.innerHTML = '当前槽位：<b>数据' + (slot === 1 ? '一（X 轴）' : '二（Y 轴）') + '</b>，'
        + (t.length - 1) + ' 行。两表按第一列物质名对齐。';
    }
  }

  /* ---------------- 出图 ---------------- */
  function paint(secs) {
    if (!S.res) return;
    const st = Object.assign({}, S.style, { colors: S.style.colors.slice() });
    if (S.view === 'table') ui.setPlot(NQ.tableFig(S.res, st));
    else ui.setPlot(NQ.render(S.res, st));

    const c = S.res.counts;
    ui.setChips('<span class="chip">物质 <b>' + S.res.n + '</b></span>'
      + '<span class="chip">阈值 <b>' + S.res.t1 + ' / ' + S.res.t2 + '</b></span>'
      + '<span class="chip ok">同向 <b>' + c.same + '</b></span>'
      + '<span class="chip warn">反向 <b>' + c.opposite + '</b></span>'
      + '<span class="chip">仅一 <b>' + c.xOnly + '</b></span>'
      + '<span class="chip">仅二 <b>' + c.yOnly + '</b></span>'
      + '<span class="chip">无 <b>' + c.none + '</b></span>');

    const qList = S.res.byQ.map((v, i) => 'Q' + (i + 1) + ':' + v).join(' ');
    ui.setStatus('共 ' + S.res.n + ' 个物质；' + qList
      + (S.res.onlyA || S.res.onlyB
        ? '；仅在数据一 ' + S.res.onlyA + ' 个、仅在数据二 ' + S.res.onlyB + ' 个（未画）' : '')
      + (S.res.dupA ? '；重复名 ' + S.res.dupA + ' 个只取第一条' : '')
      + (secs != null ? '；用时 ' + secs + 's' : ''));
  }

  function run() {
    if (!S.t1 || !S.t2) {
      Tools.toast('两张表都要载入：数据一（X）与数据二（Y）', true);
      ui.setPlot('<div class="tk-note" style="margin:20px">还缺数据：请在「上传数据」里分别载入'
        + (S.t1 ? '数据二（Y 轴）' : '数据一（X 轴）') + '。</div>');
      return;
    }
    const t0 = (typeof performance !== 'undefined' ? performance.now() : Date.now());
    try {
      const a = NQ.parseOne(S.t1, '数据一');
      const b = NQ.parseOne(S.t2, '数据二');
      const j = NQ.join(a, b);
      S.res = NQ.analyze(j, { t1: S.params.t1, t2: S.params.t2 });
      const secs = (((typeof performance !== 'undefined' ? performance.now() : Date.now()) - t0) / 1000).toFixed(2);
      paint(secs);
      const hint = view.querySelector('#nq-th-hint');
      if (hint) {
        hint.innerHTML = '阈值 ' + S.res.t1 + ' / ' + S.res.t2
          + '：横轴 |log2FC| &gt; ' + S.res.t1 + '（约 ' + Math.pow(2, S.res.t1).toFixed(1)
          + ' 倍）、纵轴 &gt; ' + S.res.t2 + '（约 ' + Math.pow(2, S.res.t2).toFixed(1) + ' 倍）才算差异。';
      }
    } catch (err) {
      console.error(err);
      S.res = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function setSlot(slot, rows, name) {
    if (slot === 1) { S.t1 = rows; S.name1 = name; } else { S.t2 = rows; S.name2 = name; }
    setActive(slot);
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/ninequad/demo_data.json', { cache: 'no-store' })).text();
      const d = JSON.parse(txt);
      S.t1 = d.t1; S.name1 = 'demo_data.json#1';
      S.t2 = d.t2; S.name2 = 'demo_data.json#2';
      setActive(1);
      run();
    } catch (err) {
      Tools.toast('示例数据取不到：' + err.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || rows.length < 3) throw new Error('至少要有表头和两个物质');
      setSlot(S.active, rows, file.name);
      if (S.t1 && S.t2) run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#nq-slots').addEventListener('click', (e) => {
    const b = e.target.closest('[data-slot]');
    if (b) setActive(+b.dataset.slot);
  });
  view.querySelector('#nq-views').addEventListener('click', (e) => {
    const b = e.target.closest('[data-nv]');
    if (!b) return;
    S.view = b.dataset.nv;
    view.querySelectorAll('#nq-views [data-nv]').forEach((x) => x.classList.toggle('on', x === b));
    if (S.res) paint();
  });
  view.querySelector('#nq-pick').addEventListener('click', () => view.querySelector('#nq-drop').click());
  view.querySelector('#nq-demo').addEventListener('click', loadDemo);
  view.querySelector('#nq-run').addEventListener('click', run);
  view.querySelector('#nq-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先出图', true); return; }
    Tools.download(NQ.toCsv(S.res), '九象限归属_' + Tools.stamp() + '.csv', 'text/csv');
  });
  view.querySelector('#nq-next').addEventListener('click', () => {
    const tab = Array.from(view.querySelectorAll('.tk-tab')).find((t) => /上传数据/.test(t.textContent));
    if (tab) tab.click();
  });

  view.querySelector('#nq-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, NQ.DEFAULT_STYLE, { colors: NQ.COLORS.slice() });
    S.params = { t1: 1, t2: 1 };
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    run();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#nq-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.ninequad', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#nq-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (/^params\./.test(path)) { if (S.res) run(); return; }
    if (S.res) paint();
  });

  ui.onExport(() => (S.view === 'table' ? '九象限归属表_' : '九象限图_') + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.ninequad') || 'null');
      if (saved) {
        if (saved.style) S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        S.style.colors = (saved.style && saved.style.colors && saved.style.colors.length === 9)
          ? saved.style.colors.slice() : NQ.COLORS.slice();
        view.querySelectorAll('[data-bind]').forEach((el) => {
          const v = TK.getPath(S, el.dataset.bind);
          if (el.type === 'checkbox') el.checked = !!v;
          else if (v != null) el.value = v;
          else el.value = '';
        });
      }
    } catch (e) { /* localStorage 不可用时忽略 */ }
    await loadDemo();
  })();
};
