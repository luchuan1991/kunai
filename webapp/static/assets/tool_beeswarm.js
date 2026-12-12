/* 蜂巢小提琴图 页面
 *
 * 右侧四页签「参数选择 / 上传数据 / 图形设置 / 说明」；
 * 画布是一张「基因 × 分组」的点阵：每格里把观测值按数值展开，重叠的点上下错开。
 */
Pages.tool_beeswarm = function (view, it) {
  const LSKEY = 'kunai.beeswarm.params';
  const S = {
    data: null, res: null, text: '',
    params: { format: 'long', layout: 'swarm', gap: 1, logBase: 'none', logOffset: 0 },
    style: Object.assign({}, BS.DEFAULTS, { title: '', width: 760, height: 600 }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '基因 × 分组，每格把观测值按数值展开成蜂群；红不红看表达，靠不靠右也看表达',
  });

  /* ---------------- 参数选择 ---------------- */
  ui.pane('参数选择',
    '<div class="tk-sec"><b>参数选择</b></div>'
    + TK.field({
      key: 'params.format', label: '数据格式', type: 'select',
      tip: '长数据：一行一个观测，三列「基因 / 分组 / 数值」。宽数据：一行一个观测，首列分组、'
        + '其余每列一个基因。两种都能画，长数据是这类图的通常写法。',
      options: [{ v: 'long', t: '长数据' }, { v: 'wide', t: '宽数据' }],
    }, S.params.format)
    + TK.field({
      key: 'params.layout', label: '蜂群排布', type: 'select',
      tip: 'swarm：标准蜂群，就近找空位、上下交替；compactswarm：允许轻微重叠，堆得更矮；'
        + 'center：不排布，全压在中线，只看横向密度；hex：蜂窝错位，最省空间；'
        + 'square：每个横向位置从中间往外一列列排。格子很挤时先换 compactswarm 或 hex。',
      options: [{ v: 'swarm', t: 'swarm' }, { v: 'compactswarm', t: 'compactswarm' },
        { v: 'center', t: 'center' }, { v: 'hex', t: 'hex' }, { v: 'square', t: 'square' }],
    }, S.params.layout)
    + TK.field({
      key: 'params.gap', label: '散点间距', type: 'number', num: true, step: 0.2, min: 0.2, max: 4,
      tip: '点与点之间的最小间距系数。调大更疏（可能要抽掉更多点），调小更密。',
    }, S.params.gap)
    + TK.field({
      key: 'params.logBase', label: '数据缩放（log值处理）', type: 'select',
      tip: '对数值做 log2 / log10 后再画。表达量跨好几个数量级时打开；'
        + '数据已经取过对数就别再取一次。',
      options: [{ v: 'none', t: '不处理' }, { v: 'log2', t: 'log2' }, { v: 'log10', t: 'log10' }],
    }, S.params.logBase)
    + TK.field({
      key: 'params.logOffset', label: 'log 预处理', type: 'number', num: true, step: 1, min: 0, max: 100,
      tip: '取对数前先给每个值加上这个数，避免 log(0)。数据里有 0 或负值时必须填正数，'
        + '否则会直接报错并告诉你有多少个值取不了对数。',
    }, S.params.logOffset)
    + '<div class="tk-row" style="justify-content:flex-end">'
    + '<button class="btn sm" id="bw-rerun">重新做图</button>'
    + '<button class="btn sm primary" id="bw-next">下一步</button></div>'
    + '<div class="tk-note" style="margin-top:10px">每组的点都是一行；横向位置是数值，'
    + '所以同一格里点越靠右表达越高，颜色也一样。</div>');

  /* ---------------- 上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>把表格粘进来</b></div>'
    + '<textarea class="tk-input tk-area" id="bw-text" spellcheck="false" wrap="off" style="height:130px" '
    + 'placeholder="长数据三列（可带表头）：&#10;feature&#9;ident&#9;expression&#10;ACTA2&#9;Fibroblast&#9;-3.64&#10;ACTA2&#9;CD8T&#9;2.11"></textarea>'
    + '<div class="tk-drop" id="bw-drop" style="margin-top:6px">或拖入 / 点击选择文件（csv、txt、xlsx）</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="bw-run">开始做图</button>'
    + '<button class="btn sm" id="bw-demo">示例数据</button>'
    + '<button class="btn sm" id="bw-csv">导出统计表</button></div>'
    + '<div class="tk-hint" id="bw-msg">数据允许缺失值（留空即可），但每组至少要 2 个数值。'
    + '长表认不出列名时按前三列「基因 / 分组 / 数值」处理。</div>');

  /* ---------------- 图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body) {
    return '<details class="wsec"' + (secSeq++ === 1 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('图形颜色',
      TK.field({ key: 'style.colorLow', label: '低（≤0）', type: 'color',
        tip: '数值 ≤0 的点的颜色。z 分数小于 0 就是低于平均，一般用浅灰，别抢眼。' }, S.style.colorLow)
      + TK.field({ key: 'style.colorMid', label: '中', type: 'color',
        tip: '中段颜色，数值约在最大值一半时出现。' }, S.style.colorMid)
      + TK.field({ key: 'style.colorHigh', label: '高', type: 'color',
        tip: '数值最大处的颜色。' }, S.style.colorHigh))
    + sec('图表设置',
      TK.field({ key: 'style.width', label: '图表宽度', type: 'range', min: 600, max: 1600, step: 20,
        tip: '画布宽度。基因多时加宽，否则每个格子只剩几像素。' }, S.style.width)
      + TK.field({ key: 'style.height', label: '图表高度', type: 'range', min: 380, max: 1200, step: 20,
        tip: '画布高度。分组多、每格点多时加高。' }, S.style.height)
      + TK.field({ key: 'style.opacity', label: '透明度', type: 'range', min: 0.2, max: 1, step: 0.05 }, S.style.opacity)
      + TK.field({ key: 'style.pointR', label: '散点大小', type: 'range', min: 0.8, max: 5, step: 0.2 }, S.style.pointR)
      + TK.field({ key: 'style.maxPerCell', label: '每格最多点数', type: 'number', num: true, step: 10, min: 10, max: 600,
        tip: '一格里最多画多少个点，超出的按等距抽稀。格子小而点又多时，全画上去只会糊成一坨。' }, S.style.maxPerCell)
      + TK.field({ key: 'style.reverse', label: '反转轴', type: 'switch',
        tip: '把分组从上到下翻转过来，方便把要对比的两组排在一起。' }, S.style.reverse))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }] }, S.style.font)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 8, max: 26, step: 1 }, S.style.titleSize))
    + sec('坐标轴设置',
      TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 7, max: 16, step: 1 }, S.style.labelSize)
      + TK.field({ key: 'style.axisSize', label: '坐标字号', type: 'range', min: 7, max: 16, step: 1 }, S.style.axisSize))
    + sec('图形大小',
      TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 14, step: 1 }, S.style.legendSize)
      + TK.field({ key: 'style.showLegend', label: '显示色标', type: 'switch' }, S.style.showLegend))
    + '<div class="tk-row" style="justify-content:flex-end">'
    + '<button class="btn sm" id="bw-reset">参数复原</button>'
    + '<button class="btn sm primary" id="bw-save">参数保存</button></div>'
    + '<div class="tk-hint">参数保存会记住样式与排布，下次打开这张卡自动套用。</div>');

  /* ---------------- 说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图在说什么</b>：一行一个分组、一列一个基因；每格里是这一组在这个基因上的所有观测值。'
    + '横向位置就是数值，所以点越靠右表达越高；颜色也是同一个数值（≤0 一律灰，因为 z 分数小于 0 表示低于平均）。</p>'
    + '<p><b>为什么叫「蜂巢小提琴」</b>：小提琴图用核密度估一条轮廓，这里用一个个真实点堆出同样的形状——'
    + '不丢原始数据、也不引入平滑带宽这种参数。代价是点多了会挤，所以有「蜂群排布」和「每格最多点数」两个开关。</p>'
    + '<p><b>五种排布</b>：swarm 就近找空位；compactswarm 允许轻微重叠，更省纵向空间；center 不排布，'
    + '适合看横向密度；hex 蜂窝错位；square 按横向位置分列堆。排布只影响点的位置，不影响数值或颜色。</p>'
    + '<p><b>抽稀</b>：一格里超过「每格最多点数」时按等距抽取（保留首尾，不改变分布形状），'
    + '状态栏会告诉你一共抽掉了多少点。要一个不落地看，把该值调大并加高画布。</p>'
    + '<p><b>log 处理</b>：勾了 log2/log10 会先给每个值加「log 预处理」再取对数。'
    + '数据里有 0 或负值时，预处理必须填正数，否则会直接报错——“看着像图但其实是错的”比报错更糟。</p>'
    + '<p><b>缺失值</b>：留空即可，解析时会被跳过；但每组至少要 2 个数值，否则这一格不画。</p>'
    + '</div>');

  /* ---------------- 运行 ---------------- */
  function toRows(text) {
    const t = String(text == null ? '' : text);
    if (!t.trim()) return null;
    return Tools.parseCsv(t);
  }

  function run() {
    const rows = toRows(S.text);
    if (!rows) { Tools.toast('先把表格粘进来，或点「示例数据」', true); return; }
    ui.setStatus('解析中…');
    try {
      let data = S.params.format === 'wide' ? BS.parseWide(rows) : BS.parseLong(rows);
      data = BS.applyLog(data, S.params.logBase, S.params.logOffset);
      S.data = data;
      const st = Object.assign({}, S.style, { layout: S.params.layout, gap: S.params.gap });
      S.res = BS.figBeeswarm(data, st);
      ui.setPlot(S.res.svg);
      const nCell = data.cells.length;
      ui.setChips('<span class="chip ok">基因 <b>' + data.genes.length + '</b></span>'
        + '<span class="chip">分组 <b>' + data.groups.length + '</b></span>'
        + '<span class="chip">观测 <b>' + data.n + '</b></span>'
        + '<span class="chip">格子 <b>' + nCell + '</b></span>'
        + (data.thin ? '<span class="chip warn">' + data.thin + ' 格只有 1 个值</span>' : '')
        + (data.logged ? '<span class="chip">' + data.logged + '(+' + data.logOffset + ')</span>' : ''));
      ui.setStatus('画了 ' + S.res.drawn + ' 个点'
        + (S.res.skipped ? '；按「每格最多 ' + S.style.maxPerCell + ' 点」抽掉 ' + S.res.skipped + ' 个' : '；没有抽稀')
        + '；排布 ' + S.params.layout + '；数值范围 ' + data.vmin.toFixed(2) + ' – ' + data.vmax.toFixed(2));
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function repaint() {
    if (!S.data) return;
    try {
      const st = Object.assign({}, S.style, { layout: S.params.layout, gap: S.params.gap });
      S.res = BS.figBeeswarm(S.data, st);
      ui.setPlot(S.res.svg);
    } catch (err) { Tools.toast(err.message, true); }
  }

  /* ---------------- 数据 ---------------- */
  const DEMO_TEXT = () => {
    /* 示例用真实长表（5620 行）压成的 JSON，这里展开成制表符文本塞进文本框 */
    return fetch('/static/tools/beeswarm/demo_data.json').then((r) => r.json()).then((d) => {
      const lines = ['feature\tident\texpression'];
      d.genes.forEach((g) => d.groups.forEach((t) => {
        (d.mat[g + '|' + t] || []).forEach((v) => lines.push(g + '\t' + t + '\t' + v));
      }));
      return { text: lines.join('\n'), genes: d.genes.length, groups: d.groups.length, n: d.n };
    });
  };

  async function loadDemo() {
    try {
      const d = await DEMO_TEXT();
      S.text = d.text;
      const ta = view.querySelector('#bw-text');
      if (ta) ta.value = d.text;
      S.params.format = 'long';
      const sel = view.querySelector('#f_params_format');
      if (sel) sel.value = 'long';
      run();
      Tools.toast('示例：' + d.genes + ' 基因 × ' + d.groups + ' 分组，' + d.n + ' 个观测值（来自长表原文件）');
    } catch (err) {
      Tools.toast('示例数据取不到：' + err.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      const text = rows.map((r) => r.join('\t')).join('\n');
      S.text = text;
      const ta = view.querySelector('#bw-text');
      if (ta) ta.value = text;
      run();
    } catch (err) {
      Tools.toast('读取失败：' + err.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#bw-next').addEventListener('click', () => {
    const tabs = view.querySelectorAll('.tk-tab');
    if (tabs[1]) tabs[1].click();
  });
  view.querySelector('#bw-rerun').addEventListener('click', () => { if (S.text) run(); else Tools.toast('先载入数据', true); });
  view.querySelector('#bw-run').addEventListener('click', () => {
    S.text = view.querySelector('#bw-text').value;
    run();
  });
  view.querySelector('#bw-demo').addEventListener('click', loadDemo);
  view.querySelector('#bw-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(BS.tableCsv(S.data), 'beeswarm_stats_' + Tools.stamp() + '.csv');
  });
  Tools.dropzone(view.querySelector('#bw-drop'), '.csv,.tsv,.txt,.xlsx', ingest);

  /* 参数复原 / 保存 */
  function saveParams() {
    try {
      localStorage.setItem(LSKEY, JSON.stringify({ params: S.params, style: S.style }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  }
  view.querySelector('#bw-save').addEventListener('click', saveParams);
  view.querySelector('#bw-reset').addEventListener('click', () => {
    S.params = { format: 'long', layout: 'swarm', gap: 1, logBase: 'none', logOffset: 0 };
    S.style = Object.assign({}, BS.DEFAULTS, { title: '' });
    try { localStorage.removeItem(LSKEY); } catch (e) { /* 忽略 */ }
    /* 把控件值同步回去：重建页签最省事 */
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const path = el.dataset.bind;
      const v = TK.getPath(S, path);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
    });
    if (S.text) run();
    Tools.toast('已复原默认参数');
  });

  ui.bind(S, (path) => {
    if (path.indexOf('params.') === 0) {
      S.text = view.querySelector('#bw-text').value || S.text;
      run();
      return;
    }
    repaint();
  });

  ui.onExport(() => 'beeswarm_' + Tools.stamp());

  (async function init() {
    try {
      const saved = JSON.parse(localStorage.getItem(LSKEY) || 'null');
      if (saved && saved.style) {
        S.style = Object.assign(S.style, saved.style);
        S.params = Object.assign(S.params, saved.params || {});
        view.querySelectorAll('[data-bind]').forEach((el) => {
          const v = TK.getPath(S, el.dataset.bind);
          if (el.type === 'checkbox') el.checked = !!v;
          else if (v != null) el.value = v;
        });
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
