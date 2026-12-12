/* 细胞周期比例图（每个亚群的 G1 / G2M / S 构成比 + 细胞数）页面
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「参数介绍：无」——这张卡没有分析参数，能调的都在图形设置里，
 * 所以「亚群排序」「显示细胞数」这类也放在图形设置，不塞进参数面板。
 */
Pages.tool_cyclebar = function (view, it) {
  const LSKEY = 'kunai.tool_cyclebar.style';
  const S = {
    model: null, phases: null, src: '', res: null,
    style: Object.assign({}, CB.DEFAULTS),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '每个亚群的周期构成比与细胞数',
  });

  /* ---------------- 上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>文件上传</b></div>'
    + '<div class="tk-field"><label for="cb-name">文件名</label>'
    + '<div class="tk-row" style="gap:6px;flex-wrap:nowrap">'
    + '<input id="cb-name" class="tk-input" readonly placeholder="选择 rds / csv / xlsx" style="flex:1;min-width:0">'
    + '<button class="btn sm primary" id="cb-pick" style="white-space:nowrap">选择文件</button>'
    + '</div></div>'
    + '<div class="tk-drop" id="cb-drop">拖入文件到这里，或点上面「选择文件」'
    + '<br><span style="font-size:11px;color:#8b94a5">细胞宽表：细胞 ID、亚群、phase（或 S / G2M 标记基因）</span></div>'
    + '<div class="tk-hint" id="cb-msg">还没载入数据。rds 只有在里面存的是 data.frame 时能直读；'
    + 'Seurat 的 S4 对象请在 R 里导成宽表再传。</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="cb-run">开始做图</button>'
    + '<button class="btn sm" id="cb-demo">示例数据</button>'
    + '<button class="btn sm" id="cb-cur">用已载入的单细胞数据</button></div>'
    + '<div class="tk-row"><button class="btn sm" id="cb-csv">导出比例表</button></div>'
    + '<div class="tk-hint">周期判定优先用表里的 <code>phase</code> 列；没有就用 S 期与 G2M 期标记基因现算。'
    + '亚群名取 <code>cluster</code> / <code>celltype</code> / <code>亚群</code> 列。</div>');

  /* ---------------- 图形设置 ---------------- */
  let secSeq = 0;
  /* 默认展开「文本样式 / 图形设置 / 图形颜色」——平台面板也是这样，
   * 这三组是真正要动的地方；标题与大小时刻用不到，收起省滚动。 */
  const OPEN_SEC = [0, 2, 3];
  function sec(title, body, open) {
    const k = secSeq++;
    const isOpen = open || OPEN_SEC.indexOf(k) >= 0;
    return '<details class="wsec"' + (isOpen ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体更改', type: 'select',
        tip: '整张图的字体。投英文期刊用 Arial / Times；中文图注多的用 Times 会落到宋体。',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font))
    + sec('标题设置',
      TK.field({
        key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题',
        tip: '画在画布顶部居中的一行标题。平台默认不画（图注已说明图表内容），'
          + '要拼图时写「Figure 3B」这类图号更省事。',
      }, S.style.title)
      + TK.field({ key: 'style.titleColor', label: '字体颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 8, max: 26, step: 1 }, S.style.titleSize))
    + sec('图形设置',
      TK.field({
        key: 'style.by', label: '行分组依据', type: 'select',
        tip: '每根条代表什么。平台这张卡的口径是「亚群」，所以默认按亚群；'
          + '想看处理组之间增殖比例的变化，切到「分组」——那就成了各组 G1/G2M/S 的构成比对比。',
        options: [{ v: 'cluster', t: '亚群（默认）' }, { v: 'group', t: '分组' }, { v: 'sample', t: '样本' }],
      }, S.style.by)
      + TK.field({
        key: 'style.barW', label: '柱子宽度', type: 'range', min: 0.2, max: 1, step: 0.02,
        tip: '一根条占一行的比例。行多时调小一点，否则上下相邻的条会贴在一起。',
      }, S.style.barW)
      + TK.field({ key: 'style.yLabelSize', label: 'Y轴标签大小', type: 'range', min: 6, max: 18, step: 1 }, S.style.yLabelSize)
      + TK.field({ key: 'style.xLabelSize', label: 'X轴标签大小', type: 'range', min: 6, max: 18, step: 1 }, S.style.xLabelSize)
      + TK.field({ key: 'style.xTitleSize', label: 'X轴标题大小', type: 'range', min: 6, max: 20, step: 1 }, S.style.xTitleSize)
      + TK.field({ key: 'style.xTitle1', label: '图1X轴标题', type: 'text', ph: 'proportion' }, S.style.xTitle1)
      + TK.field({ key: 'style.xTitle2', label: '图2X轴标题', type: 'text', ph: 'cell_num' }, S.style.xTitle2)
      + TK.field({
        key: 'style.order', label: '亚群排序', type: 'select',
        tip: '左栏与右栏共用同一顺序。想突出「细胞少但增殖比例高」的亚群，切到按细胞数排序最直观。',
        options: [
          { v: 'asc', t: '细胞数升序（少 → 多）' },
          { v: 'desc', t: '细胞数降序（多 → 少）' },
          { v: 'keep', t: '表内出现顺序' },
        ],
      }, S.style.order)
      + TK.field({
        key: 'style.showNum', label: '显示细胞数', type: 'switch',
        tip: '在右栏条的末端写出细胞数。亚群多、条短时会互相压住，届时关掉或用导出的比例表。',
      }, S.style.showNum)
      + TK.field({ key: 'style.showGrid', label: '显示网格', type: 'switch' }, S.style.showGrid))
    + sec('图形颜色',
      TK.field({
        key: 'style.cBar', label: '柱状图', type: 'color',
        tip: '右栏（细胞数）单色条的颜色。默认深灰，避免和左栏的周期配色抢眼。',
      }, S.style.cBar)
      + '<div class="tk-sec" style="margin:10px 0 4px"><b>堆叠柱状图颜色</b></div>'
      + TK.field({
        key: 'style.cG1', label: 'G1', type: 'color',
        tip: 'G1 期（生长期，未进入周期）的颜色。通常占多数，建议用低饱和色。',
      }, S.style.cG1)
      + TK.field({
        key: 'style.cG2M', label: 'G2M', type: 'color',
        tip: 'G2/M 期（分裂准备与有丝分裂）的颜色。',
      }, S.style.cG2M)
      + TK.field({
        key: 'style.cS', label: 'S', type: 'color',
        tip: 'S 期（DNA 合成）的颜色。和 G2M 一起看，就是「增殖中」的那部分。',
      }, S.style.cS)
      + '<div class="tk-row"><button class="btn sm" id="cb-rand">随机变色</button></div>'
      + '<div class="tk-hint">整张三色随机重排，仍保证三期互相可区分；要投稿请手工定色并保存参数。</div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 460 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 300 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="cb-reset">参数复原</button>'
    + '<button class="btn sm" id="cb-save">参数保存</button></div>');

  /* ---------------- 说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：左边每一根条是一个亚群，按 G1 / G2M / S 三期切成段，'
    + '段长就是该期的比例（每行加起来等于 1）；右边同一行是该亚群的细胞总数。'
    + '两栏共用行顺序，所以既能看「谁在增殖」，也能立刻判断「这团细胞够不够多、结论稳不稳」。</p>'
    + '<p><b>周期怎么来的</b>：表里有 <code>phase</code> 列（Seurat <code>CellCycleScoring</code> 的结果）就直接用，'
    + 'G2 / M 统一记 G2M；没有才用 S 期与 G2M 期标记基因现算——'
    + 'score = 标记基因均值 − 该细胞全体基因均值，两者都 ≤0 记 G1，否则取较高者。'
    + '状态栏会写明这次用的是哪一种，方法段照此写。</p>'
    + '<p><b>比例与细胞数是两件事</b>：左栏是构成比，一行加起来为 1，细胞少的亚群同样占满整行宽度；'
    + '右栏才是样本量。判断「增殖增强」不能只看左栏——80 个细胞里 30% 是 S 期，'
    + '和 8000 个细胞里 30% 是 S 期，可信度差一个数量级。这也是本图把细胞数并排放的原因。</p>'
    + '<p><b>行分组依据</b>：默认按亚群出图（平台这张卡的口径）。'
      + '要在处理组之间比增殖比例，把「行分组依据」切到「分组」，就成了各组 G1/G2M/S 的构成比对比；'
      + '按「样本」则能看出同一组内两个样本之间抖得有多大——组内差异比组间还大时，'
      + '这个组间差异不该当结论讲。</p>'
    + '<p><b>不做的检验</b>：这张图不报 p 值。要检验组间构成比差异，请导出比例表自己算；'
      + '注意同一批细胞的分期不是独立观测，把每个细胞当独立样本做卡方会严重高估显著性——'
      + '严格做法是以样本为单位（每组≥3 个样本）做比例或混合效应模型。</p>'
    + '<p><b>输入</b>：细胞宽表（一行一个细胞），需要亚群列与 <code>phase</code> 列或周期标记基因列。'
    + 'rds 只在里面存的是 data.frame 时能直读，Seurat 对象请在 R 里导出：</p>'
    + '<pre style="white-space:pre-wrap;font-size:12px;background:#f6f8fc;padding:8px;border-radius:6px">'
    + 'library(Seurat)\nobj &lt;- readRDS("seurat.rds")\n'
    + 'write.csv(FetchData(obj, c("seurat_clusters", "Phase",\n'
    + '  "PCNA","MKI67","TOP2A","CDK1")), "cells.csv")</pre>'
    + '</div>');

  /* ---------------- 数据 ---------------- */
  function setModel(model, label) {
    S.model = model;
    const el = view.querySelector('#cb-msg');
    const nameEl = view.querySelector('#cb-name');
    if (nameEl) nameEl.value = label || '';
    if (el) {
      el.innerHTML = '已载入 <b>' + TK.esc(label || '') + '</b>：' + model.n + ' 个细胞 / '
        + model.clusters.length + ' 个亚群'
        + (model.cells.some((c) => c.phase) ? '；含 phase 列' : '；无 phase 列，将用标记基因现算');
    }
  }

  function phasesOf(model) {
    if (model.cells.some((c) => c.phase && /^(G1|S|G2|M|G2M)$/i.test(String(c.phase).trim()))) {
      return {
        phases: model.cells.map((c) => {
          const v = String(c.phase || '').toUpperCase().replace(/[\/\s]/g, '');
          if (v === 'S') return 'S';
          if (v === 'G2M' || v === 'G2' || v === 'M') return 'G2M';
          return 'G1';
        }),
        src: '表里的 phase 列',
      };
    }
    const cc = SCEngine.cellCycle(model);
    return {
      phases: cc.phases,
      src: '由 S/G2M 标记基因现算（S ' + cc.sGenes.length + ' 个 / G2M ' + cc.g2mGenes.length + ' 个）',
    };
  }

  /* 数据里没有分组/样本列时退回按亚群，别画出一根 '(未命名)' 的条 */
  function byOf() {
    const b = S.style.by || 'cluster';
    if (!S.model) return 'cluster';
    if (b === 'group' && !S.model.cells.some((c) => c.group)) return 'cluster';
    if (b === 'sample' && !S.model.cells.some((c) => c.sample)) return 'cluster';
    return b;
  }

  function run() {
    if (!S.model) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      const p = phasesOf(S.model);
      S.phases = p.phases;
      S.src = p.src;
      const by = byOf();
      if (by !== S.style.by) {
        Tools.toast('数据里没有' + (S.style.by === 'group' ? '分组' : '样本') + '列，已按亚群出图', true);
      }
      S.res = CB.stats(S.model, S.phases, { order: S.style.order, by: by });
      paint();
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
    const by = byOf();
    S.res = CB.stats(S.model, S.phases, { order: S.style.order, by: by });
    ui.setPlot(CB.fig(S.res, S.style));
    const r = S.res;
    const pct = (v) => (r.total ? (r.byPhase[v] / r.total * 100).toFixed(1) : '0.0');
    ui.setChips(CB.PH.map((p) => '<span class="chip">' + p + ' <b>' + pct(p) + '%</b></span>').join('')
      + '<span class="chip ok">细胞 <b>' + r.total + '</b></span>'
      + '<span class="chip">' + r.byLabel + ' <b>' + r.rows.length + '</b></span>');
    /* 细胞太少的组比例不可信（5 个细胞里 1 个 S 期就是 20%），小结只挑 n≥30 的 */
    const big = r.rows.filter((x) => x.n >= 30);
    const hot = big.slice().sort((a, b) => (b.prop.S + b.prop.G2M) - (a.prop.S + a.prop.G2M))[0];
    ui.setStatus('周期来源：' + S.src + (hot
      ? '；细胞数≥30 的' + r.byLabel + '里增殖比例最高：' + hot.name + '（S+G2M '
        + ((hot.prop.S + hot.prop.G2M) * 100).toFixed(1) + '%，n=' + hot.n + '）'
      : ''));
  }

  /* ---------------- 数据入口 ---------------- */
  async function ingest(file) {
    const name = file.name || '';
    try {
      let text;
      if (/\.(rds|rda|rdata)$/i.test(name)) {
        const fd = new FormData();
        fd.append('file', file);
        const res = await fetch('/api/rds/read', { method: 'POST', body: fd });
        const data = await res.json();
        if (!res.ok) {
          const d = data.detail || {};
          const msg = typeof d === 'string' ? d : (d.message || 'rds 读取失败');
          view.querySelector('#cb-msg').innerHTML = '<b>' + TK.esc(msg) + '</b>';
          ui.setPlot('<div class="tk-note" style="margin:20px;line-height:1.9"><b>' + TK.esc(msg)
            + '</b><br>Seurat 对象本机解不了，在 R 里导出宽表再上传：'
            + '<pre style="white-space:pre-wrap;font-size:12px;background:#f6f8fc;padding:8px;border-radius:6px">'
            + TK.esc('library(Seurat)\nobj <- readRDS("seurat.rds")\n'
              + 'write.csv(FetchData(obj, c("seurat_clusters","Phase")), "cells.csv")')
            + '</pre></div>');
          Tools.toast(msg, true);
          return;
        }
        text = data.rows.map((r) => r.join('\t')).join('\n');
      } else {
        const rows = await XLSXRead(file);
        text = rows.map((r) => r.join('\t')).join('\n');
      }
      setModel(SCEngine.parseCells(text), name);
      run();
    } catch (err) {
      console.error(err);
      Tools.toast('读取失败：' + err.message, true);
    }
  }

  function loadDemo() {
    try {
      setModel(SCEngine.parseCells(SCEngine.demoCells()), '示例数据（构造的 8 个亚群，1200 细胞）');
      run();
    } catch (err) {
      Tools.toast('示例数据出错：' + err.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#cb-pick').addEventListener('click', () => {
    view.querySelector('#cb-drop').click();
  });
  view.querySelector('#cb-run').addEventListener('click', run);
  view.querySelector('#cb-demo').addEventListener('click', loadDemo);
  view.querySelector('#cb-cur').addEventListener('click', () => {
    if (typeof SC === 'undefined' || !SC.model) { Tools.toast('单细胞页还没有载入数据', true); return; }
    setModel(SC.model, '单细胞页已载入的数据');
    run();
  });
  view.querySelector('#cb-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(CB.tableCsv(S.res), 'cell_cycle_ratio_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#cb-rand').addEventListener('click', () => {
    /* 色相直接三等分：保证三期在灰度打印和色觉异常下也能分开 */
    const h = Math.floor(Math.random() * 360);
    const pick = (dh, l) => hslHex((h + dh) % 360, 0.62, l);
    S.style.cG1 = pick(0, 0.60);
    S.style.cG2M = pick(120, 0.42);
    S.style.cS = pick(240, 0.58);
    sync();
    paint();
  });
  view.querySelector('#cb-reset').addEventListener('click', () => {
    S.style = Object.assign({}, CB.DEFAULTS);
    S.style.title = '';
    try { localStorage.removeItem(LSKEY); } catch (e) { /* 忽略 */ }
    sync();
    if (S.model) run();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#cb-save').addEventListener('click', () => {
    try {
      localStorage.setItem(LSKEY, JSON.stringify(S.style));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  Tools.dropzone(view.querySelector('#cb-drop'), '.csv,.tsv,.txt,.xlsx,.xls,.rds,.rda', ingest);

  function hslHex(h, s, l) {
    const c = (1 - Math.abs(2 * l - 1)) * s;
    const x = c * (1 - Math.abs((h / 60) % 2 - 1));
    const m = l - c / 2;
    let r = 0, g = 0, b = 0;
    if (h < 60) { r = c; g = x; } else if (h < 120) { r = x; g = c; }
    else if (h < 180) { g = c; b = x; } else if (h < 240) { g = x; b = c; }
    else if (h < 300) { r = x; b = c; } else { r = c; b = x; }
    const to = (v) => ('0' + Math.round((v + m) * 255).toString(16)).slice(-2);
    return '#' + to(r) + to(g) + to(b);
  }

  function sync() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      const out = view.querySelector('[data-for="' + el.dataset.bind + '"]');
      if (out) out.textContent = v;
    });
  }

  ui.bind(S, () => paint());
  ui.onExport(() => 'cell_cycle_ratio_' + Tools.stamp());

  (async function init() {
    try {
      const saved = JSON.parse(localStorage.getItem(LSKEY) || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        sync();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    if (typeof SC !== 'undefined' && SC.model) {
      setModel(SC.model, '单细胞页已载入的数据');
      run();
    } else {
      loadDemo();
    }
  })();
};
