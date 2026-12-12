/* 多分组聚类热图（页面版）
 *
 * 版式对齐平台卡片：右侧四页签「参数选择 / 上传数据 / 图形设置 / 说明」。
 * 数据一矩阵（必填）+ 数据二分组表（可选），列顺序由分组表决定，行按层次聚类重排。
 */
Pages.tool_groupheat = function (view, it) {
  const S = {
    t1: null, t2: null, data: null, tab: '1',
    params: { cluster: 'yes', linkage: 'complete', distance: 'euclidean', minkowskiP: 3, groupPalette: 'cns' },
    style: Object.assign({}, GH.DEFAULT_STYLE),
  };

  const PAL_GROUPS = {
    cns: {
      big: ['#DC0C1B', '#48AC95', '#4968A9', '#ED716B', '#C89D0D', '#16B4E9', '#5AAF33',
        '#8E44AD', '#E67E22', '#34495E'],
      sub: ['#37B18E', '#9F8DC2', '#D86AA5', '#4A90D9', '#D4A017', '#7FB800', '#C0392B', '#16A085'],
    },
    cool: {
      big: ['#1F4E79', '#2E86C1', '#48AC95', '#16A4B4', '#5D6D9A', '#3C6E71', '#6C8EAD',
        '#274C77', '#6096BA', '#A3CEF1'],
      sub: ['#94B7D6', '#B7CDE3', '#6E9ECF', '#CFE0EE'],
    },
    warm: {
      big: ['#B2182B', '#D6604D', '#F4A582', '#E08214', '#BF812D', '#8C2D04', '#E34A33',
        '#FC8D59', '#D7301F', '#A63603'],
      sub: ['#FDDBC7', '#F4A582', '#D6604D', '#B2182B'],
    },
    gray: {
      big: ['#2F2F2F', '#5A5A5A', '#7D7D7D', '#9E9E9E', '#BDBDBD', '#4A4A4A', '#6E6E6E',
        '#8A8A8A', '#A8A8A8', '#C8C8C8'],
      sub: ['#D9D9D9', '#B0B0B0', '#808080', '#525252'],
    },
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '基因 × 样本的 log(FC) 热图，上方两级分组色条，行按层次聚类重排',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.cluster', label: '是否聚类', type: 'select',
      tip: '选「是」才对行（基因）做层次聚类重排。列永远按分组表排，不聚类——'
        + '分组色条要能合并成大块，列一聚散就失去意义了。',
      options: [{ v: 'yes', t: '是' }, { v: 'no', t: '否' }],
    }, S.params.cluster)
    + TK.field({
      key: 'params.linkage', label: '层次聚类方法', type: 'select',
      tip: '决定「两类之间怎么量距离」。complete 是平台默认、簇较紧；average 更稳健；'
        + 'single 容易链式拉长；ward 系列倾向切出大小相近的簇。',
      options: GH.LINKAGES.map((m) => ({ v: m.id, t: m.name })),
    }, S.params.linkage)
    + TK.field({
      key: 'params.distance', label: '距离计算', type: 'select',
      tip: '决定「两个基因有多不一样」。euclidean 最常用；矩阵里有大量 0 时 canberra 更稳；'
        + '想只看「有没有表达」用 binary。',
      options: GH.DISTANCES.map((m) => ({ v: m.id, t: m.name })),
    }, S.params.distance)
    + TK.field({
      key: 'params.minkowskiP', label: 'minkowski 的 p', type: 'range', min: 1, max: 6, step: 0.5,
      tip: '只在距离选 minkowski 时生效。p=1 曼哈顿、p=2 欧氏、p>3 接近切比雪夫。',
    }, S.params.minkowskiP)
    + '<div class="tk-note" id="gh-dist-note"></div>'
    + '<div class="tk-note" id="gh-link-note"></div>'
    + '<div class="tk-hint">这两项只改变<b>行的排列</b>，不动数值、不动颜色。'
    + '换一种方法分支就会变，投稿时要写明用的是哪一种。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="gh-name">文件名</label>'
    + '<input id="gh-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="gh-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="gh-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-field"><label for="gh-recent">最近上传</label>'
    + '<select id="gh-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="gh-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">多于 3 列的当数据一，两/三列的当数据二</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:10px 0 6px">'
    + '<button class="btn sm on" data-t="1">数据一</button>'
    + '<button class="btn sm" data-t="2">数据二</button>'
    + '<button class="btn sm ghost" id="gh-clear">清空</button>'
    + '<span class="tk-hint" id="gh-dims" style="margin:0;align-self:center"></span></div>'
    + '<div id="gh-grid"></div>'
    + '<div class="tk-hint" id="gh-msg">数据一：首行样本名、首列物质 ID（数值为 FPKM / 标准化值 / log(FC)，NA 填 0）。'
    + '数据二：首列样本名，其余每列一级分组。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="gh-run">上传</button>'
    + '<button class="btn sm" id="gh-csv">导出整理表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 1) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('图形颜色',
      TK.field({
        key: 'style.low', label: '低（负值端）', type: 'color',
        tip: 'log(FC) 最小值的颜色。默认深蓝，与「下调」对应。',
      }, S.style.low)
      + TK.field({
        key: 'style.mid', label: '中（0）', type: 'color',
        tip: 'log(FC)=0 的颜色，一般是白色。改成浅灰会让「没变化」的格子不至于和底色混在一起。',
      }, S.style.mid)
      + TK.field({
        key: 'style.high', label: '高（正值端）', type: 'color',
        tip: 'log(FC) 最大值的颜色。默认深红，符合国内期刊「红上调蓝下调」的习惯。',
      }, S.style.high)
      + TK.field({
        key: 'params.groupPalette', label: '分组配色', type: 'select',
        tip: '上方两条分组色条用的色板。CNS 是原平台那套（大组红/青/蓝、亚组绿/紫/粉）；'
          + '灰度版用于黑白印刷或色弱读者。',
        options: [{ v: 'cns', t: 'CNS（原平台）' }, { v: 'cool', t: '冷调' },
          { v: 'warm', t: '暖调' }, { v: 'gray', t: '灰度（黑白印刷）' }],
      }, S.params.groupPalette)
      + '<div class="tk-row"><button class="btn sm" id="gh-rand">随机配色</button>'
      + '<button class="btn sm" id="gh-reset">复位</button></div>')
    + sec('图表设置',
      TK.field({ key: 'style.showBorder', label: '边框', type: 'switch' }, S.style.showBorder)
      + TK.field({ key: 'style.borderColor', label: '边框颜色', type: 'color' }, S.style.borderColor)
      + TK.field({ key: 'style.showValue', label: '填充表达数值', type: 'switch' }, S.style.showValue)
      + TK.field({
        key: 'style.rotateValue', label: '是否旋转', type: 'switch',
        tip: '把格内数值转 90°。列很密（>40 列）时竖排能塞下更多位小数。',
      }, S.style.rotateValue)
      + TK.field({ key: 'style.valueColor', label: '数值颜色', type: 'color' }, S.style.valueColor)
      + TK.field({
        key: 'style.autoWhiteOnDark', label: '深底自动反白', type: 'switch',
        tip: '格子底色很深（|logFC| 接近色标上限）时把数字转成白色，否则黑字压在深红上几乎看不见。',
      }, S.style.autoWhiteOnDark)
      + TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' },
          { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({
        key: 'style.valueSize', label: '字号选择', type: 'range', min: 5, max: 12, step: 0.5,
        tip: '格内数值的字号；格子窄时会再按格宽自动缩小。',
      }, S.style.valueSize)
      + TK.field({
        key: 'style.numType', label: '表达数值类型', type: 'select',
        options: [{ v: 'decimal', t: '小数' }, { v: 'scientific', t: '科学计数法' }],
      }, S.style.numType)
      + TK.field({
        key: 'style.decimals', label: '保留小数位', type: 'range', min: 0, max: 4, step: 1,
        tip: '两位最通用。写 0 位会让 ±0.4 这类差异看起来一样，别为了版面把信息抹掉。',
      }, S.style.decimals))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '字体颜色', type: 'color' }, S.style.titleColor))
    + sec('标签设置',
      TK.field({ key: 'style.showRowNames', label: '显示物质名', type: 'switch' }, S.style.showRowNames)
      + TK.field({ key: 'style.rowNameSize', label: '物质名字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.rowNameSize)
      + TK.field({ key: 'style.showAnno', label: '显示分组标签', type: 'switch' }, S.style.showAnno)
      + TK.field({
        key: 'style.annoSize', label: '分组标签字号', type: 'range', min: 6, max: 14, step: 0.5,
        tip: '色条里文字的字号。块太窄时会自动缩到放得下，最小 5 号。',
      }, S.style.annoSize)
      + TK.field({
        key: 'style.annoReverse', label: '分组行顺序', type: 'select',
        tip: '分组表里第 2 列起是各级分组。「反转」把最后一列放最上面（原平台就是这样：'
          + '组织名在上、a/c/v 在下）；「按列顺序」则与表格从上到下一致。',
        options: [{ v: 'true', t: '反转（大组在上）' }, { v: 'false', t: '按表列顺序' }],
      }, 'true'))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({
        key: 'style.legendTitle', label: '图例标题', type: 'text',
        tip: '色标上方的标题。写清这个颜色代表什么：log(FC)、z-score 还是标准化表达量。',
      }, S.style.legendTitle)
      + TK.field({ key: 'style.legendSize', label: '字号选择', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.legendSize)
      + TK.field({
        key: 'style.zMax', label: '色标上限（空=自动）', type: 'number', num: true, step: 0.1, ph: '自动',
        tip: '留空：取 max|logFC|，但当极值超过 90 分位的 1.8 倍时自动按 90 分位截断'
          + '（状态栏会报几格超出），免得个别强信号把色阶拉平、其余格子发白。'
          + '手填：多张图统一到同一色标时用，跨图比颜色才有意义。',
      }, '')
      + TK.field({
        key: 'style.zMin', label: '色标下限（空=自动）', type: 'number', num: true, step: 0.1, ph: '自动',
      }, ''))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 220 }, S.style.height)
      + TK.field({
        key: 'style.cellW', label: '格子宽（0=自动）', type: 'number', num: true, step: 2, min: 0,
        tip: '0 表示按画布宽度均分。样本特别多（>60）时可手动收到 8–12。',
      }, S.style.cellW)
      + TK.field({
        key: 'style.cellH', label: '格子高（0=自动）', type: 'number', num: true, step: 2, min: 0,
        tip: '0 表示按画布高度均分。行数多时手动给 10–16，否则行被压成一条线。',
      }, S.style.cellH))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="gh-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="gh-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：格子是「某个物质（基因）在某个样本里的 log(FC) 或标准化表达量」，'
    + '颜色按色标线性映射，正红负蓝、0 是白色中点。上方两条色条是分组：上排是组织（大组），'
    + '下排是血管段（a/c/v，亚组），同一组织的三列连成一块，可以直接看图比「哪一组整体偏红」。</p>'
    + '<p><b>为什么列不聚类</b>：列的意义就是「按分组摆好」。列一聚类，同一组织的样本散到不同位置，'
    + '分组色条就碎成一格一格、没法合并成标签块，也就看不出组间差异。'
    + '行（基因）聚类是为了把同起同落的基因排在一起，让色块成片，这是展示手段，不是分型证据。</p>'
    + '<p><b>NA 的处理</b>：矩阵里的 NA / 空值一律按 0 处理（与平台口径一致）。'
    + '代价是「没有检出」和「没有差异」在图上变成同一个颜色——'
    + '本例 Fabp1 整行全 0、Lpl 在脑组织三个样本全 0，多半是补 0 的结果，'
    + '不能读成「该基因在这些组织完全不表达」。写图注时必须说明这一点。</p>'
    + '<p><b>色标怎么定</b>：默认取 max|logFC|，0 落在白色中点、正负对称。'
    + '本例里 vis AT 那三格到了 1.1 左右，是其余格子的三倍多，直接按最大值设色标会让 '
    + '90% 的格子发白——所以默认加了一条规则：<b>极值超过 90 分位 1.8 倍时按 90 分位截断</b>，'
    + '状态栏会写明「几格超出、最大值多少」。手填上下限即关闭自动，'
    + '多张图要横向比较时务必填同一个值，否则色标范围不同、颜色不可比。</p>'
    + '<p><b>聚类参数的影响</b>：本例 6 行，complete + euclidean 给出的行序是 '
    + 'Fabp5 → Fabp4 → Cd36 → Fabp1 → Dbi → Lpl；换成 single 或 canberra 分支会变，色块格局不变。'
    + '方法段要写清「距离 + 连接法」两件事，只写「做了层次聚类」无法复现。</p>'
    + '<p><b>常见错法</b>：①把已经做过行 z-score 的矩阵再画成 log(FC)，图注与实际数值不符；'
    + '②分组表样本名与矩阵列名差一个空格或大小写，那几列在图上没有色条，也不报错；'
    + '③样本数很少（每组 2–3 个）就下「组间显著」的结论——这张图不做任何统计检验，'
    + '组间差异要用差异分析卡片给 p 值。</p>'
    + '<p><b>方法学出处</b>：Murtagh &amp; Legendre 2014（Ward 法与 Lance–Williams 递推）；'
    + 'R stats::hclust / dist 的距离与连接定义；配色沿用 pheatmap 常见的 navy–white–firebrick 发散序列。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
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
    const el = view.querySelector('#gh-grid');
    view.querySelectorAll('[data-t]').forEach((b) => b.classList.toggle('on', b.dataset.t === S.tab));
    const dims = view.querySelector('#gh-dims');
    const t = S.tab === '1' ? S.t1 : S.t2;
    if (dims) {
      dims.textContent = !t ? '未载入'
        : (S.tab === '1' ? (t.length - 1) + ' × ' + ((t[0] || []).length - 1) : (t.length - 1) + ' 个样本有分组');
    }
    if (!el) return;
    if (!t) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">'
        + (S.tab === '1' ? '数据一还没有内容（必填）。' : '数据二还没有内容（可选，不传就不画分组色条）。')
        + '</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 8);
    let h = '<div style="max-height:246px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (_, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('')
      + '</tr><tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + (t[0] || []).slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 15).forEach((r, i) => {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 2) + '</th>'
        + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j > 0)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 ' + Math.min(14, t.length - 1) + ' 行 × 前 ' + nCol + ' 列。</div>';
  }

  /* ---------------- 计算与出图 ---------------- */
  function notes() {
    const d = GH.DISTANCES.find((x) => x.id === S.params.distance);
    const l = GH.LINKAGES.find((x) => x.id === S.params.linkage);
    const dEl = view.querySelector('#gh-dist-note');
    const lEl = view.querySelector('#gh-link-note');
    if (dEl) dEl.innerHTML = d ? '<b>' + TK.esc(d.name.split(' ')[0]) + '</b>：' + TK.esc(d.note) : '';
    if (lEl) lEl.innerHTML = l ? '<b>' + TK.esc(l.id) + '</b>：' + TK.esc(l.note) : '';
  }

  function styleAll() {
    const gp = PAL_GROUPS[S.params.groupPalette] || PAL_GROUPS.cns;
    return Object.assign({}, S.style, {
      cluster: S.params.cluster === 'yes',
      linkage: S.params.linkage,
      distance: S.params.distance,
      minkowskiP: S.params.minkowskiP,
      anno2Colors: gp.big,
      anno1Colors: gp.sub,
    });
  }

  function run() {
    if (!S.t1) { Tools.toast('先载入数据一，或点「示例数据」', true); return; }
    try {
      S.data = GH.build(S.t1, S.t2);
      fitCanvas();
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  /* 首次出图按绘图区实际宽度定画布：SVG 被容器等比缩小会把格内数字压到看不清，
   * 不如一开始就按 1:1 出图。用户手动改过宽高之后就不再自动调。 */
  let fitted = false;
  function fitCanvas() {
    if (fitted || !S.data) return;
    const host = view.querySelector('#tk-plot');
    if (!host) return;
    const w = Math.floor(host.clientWidth || host.getBoundingClientRect().width || 0);
    if (w < 420) return;
    fitted = true;
    const treeW = S.params.cluster === 'yes' ? 64 : 0;
    const cw = (w - 16 - treeW - 52) / Math.max(1, S.data.nCol);
    const ch = Math.max(20, Math.min(48, cw * 1.4));
    S.style.width = w;
    S.style.height = Math.round(16 + 34 + ch * S.data.nRow + 44 + 10);
    ['width', 'height'].forEach((k) => {
      const el = view.querySelector('#f_style_' + k);
      if (el) el.value = S.style[k];
    });
  }

  function paint() {
    if (!S.data) return;
    const d = S.data;
    const st = styleAll();
    ui.setPlot(GH.render(d, st));
    const groups = d.groupCols.map((c) => c.values.filter(Boolean).filter((v, i, a) => a.indexOf(v) === i).length);
    const blank = (x) => x == null || x === '' || x === 'null';
    const auto = blank(S.style.zMax);
    const zMax = auto ? GH.autoZMax(d) : Number(S.style.zMax);
    let over = 0;
    if (auto && zMax < d.absMax - 1e-9) {
      d.items.forEach((it) => it.vals.forEach((v) => { if (Math.abs(v) > zMax + 1e-9) over += 1; }));
    }
    ui.setChips('<span class="chip ok">物质 <b>' + d.nRow + '</b></span>'
      + '<span class="chip">样本 <b>' + d.nCol + '</b></span>'
      + (groups.length ? '<span class="chip">分组 <b>' + groups.join(' × ') + '</b></span>' : '')
      + '<span class="chip">色标 <b>±' + zMax.toFixed(2) + '</b></span>');
    ui.setStatus((st.cluster ? '行聚类：' + st.distance + ' + ' + st.linkage : '行按输入顺序（未聚类）')
      + '；列按分组表排列'
      + (over ? '；色标按 90% 分位截断，' + over + ' 格超出（最大 |logFC| = ' + d.absMax.toFixed(2) + '）' : '')
      + (d.missingGroup ? '；' + d.missingGroup + ' 个样本在分组表里没有记录，色条留空' : '')
      + (d.extraGroup.length ? '；分组表里 ' + d.extraGroup.length + ' 个样本不在矩阵中，已忽略' : ''));
  }

  /* ---------------- 数据入口 ---------------- */
  const dropDims = () => Math.max.apply(null, [0].concat((S.t1 || []).slice(0, 5).map((r) => (r || []).length)));

  function setTable(which, rows, label) {
    const w = Math.max.apply(null, rows.slice(0, 6).map((r) => (r || []).length));
    if (which === '1') {
      if (w < 2) throw new Error('数据一至少要有一列样本');
      S.t1 = rows;
      view.querySelector('#gh-msg').innerHTML = '数据一：<b>' + TK.esc(label) + '</b>，'
        + (rows.length - 1) + ' 个物质 × ' + (w - 1) + ' 个样本。';
    } else {
      S.t2 = rows;
      view.querySelector('#gh-msg').innerHTML = '数据二：<b>' + TK.esc(label) + '</b>，'
        + (rows.length - 1) + ' 行分组记录。';
    }
    S.tab = which;
    const nameEl = view.querySelector('#gh-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }

  async function loadDemo() {
    try {
      const [a, b] = await Promise.all(['demo1.csv', 'demo2.csv'].map(
        (f) => fetch('/static/tools/groupheat/' + f, { cache: 'no-store' }).then((r) => r.text())
      ));
      setTable('1', Tools.parseCsv(a), '示例数据（6 物质 × 21 样本）');
      setTable('2', Tools.parseCsv(b), '示例数据（分组表：组织 + a/c/v）');
      S.tab = '1';
      renderGrid();
      view.querySelector('#gh-name').value = '示例数据（7 组织 × 3 血管段，log(FC)）';
      run();
    } catch (err) {
      Tools.toast('示例数据取不到：' + err.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      const w = Math.max.apply(null, rows.slice(0, 6).map((r) => (r || []).length));
      if (w > 3 || !S.t1) {
        setTable('1', rows, file.name);
        Tools.toast('已认成数据一（矩阵）');
      } else {
        setTable('2', rows, file.name);
        Tools.toast('已认成数据二（分组表）');
      }
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#gh-pick').addEventListener('click', () => view.querySelector('#gh-drop').click());
  view.querySelector('#gh-demo').addEventListener('click', loadDemo);
  view.querySelector('#gh-run').addEventListener('click', run);
  view.querySelector('#gh-clear').addEventListener('click', () => {
    if (S.tab === '1') S.t1 = null; else S.t2 = null;
    renderGrid();
    Tools.toast('已清空数据' + (S.tab === '1' ? '一' : '二'));
  });
  view.querySelectorAll('[data-t]').forEach((b) => {
    b.addEventListener('click', () => { S.tab = b.dataset.t; renderGrid(); });
  });
  view.querySelector('#gh-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('先出图', true); return; }
    Tools.download(GH.toCsv(S.data, styleAll()), 'group_heat_' + Tools.stamp() + '.csv');
  });

  const PALETTES = [
    ['#2166AC', '#FFFFFF', '#B2182B'],
    ['#313695', '#FFFFBF', '#A50026'],
    ['#4575B4', '#F7F7F7', '#D73027'],
    ['#0571B0', '#F7F7F7', '#CA0020'],
    ['#1A9850', '#FFFFBF', '#D73027'],
  ];
  function syncColorInputs() {
    ['low', 'mid', 'high'].forEach((key) => {
      const el = view.querySelector('#f_style_' + key);
      if (el) el.value = S.style[key];
    });
  }
  view.querySelector('#gh-rand').addEventListener('click', () => {
    let k = Math.floor(Math.random() * PALETTES.length);
    const cur = PALETTES.findIndex((p) => p[0] === S.style.low);
    if (k === cur) k = (k + 1) % PALETTES.length;
    const p = PALETTES[k];
    S.style.low = p[0]; S.style.mid = p[1]; S.style.high = p[2];
    syncColorInputs();
    paint();
  });
  view.querySelector('#gh-reset').addEventListener('click', () => {
    S.style.low = GH.DEFAULT_STYLE.low;
    S.style.mid = GH.DEFAULT_STYLE.mid;
    S.style.high = GH.DEFAULT_STYLE.high;
    syncColorInputs();
    paint();
  });
  view.querySelector('#gh-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, GH.DEFAULT_STYLE);
    S.params = { cluster: 'yes', linkage: 'complete', distance: 'euclidean', minkowskiP: 3, groupPalette: 'cns' };
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    notes();
    fitted = false;
    if (S.data) { fitCanvas(); paint(); }
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#gh-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.groupheat', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  Tools.dropzone(view.querySelector('#gh-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#gh-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });

  ui.bind(S, (path) => {
    /* annoReverse 是布尔值但用 select 存，字符串要转回来 */
    if (path === 'style.annoReverse') {
      S.style.annoReverse = String(S.style.annoReverse) !== 'false';
      paint();
      return;
    }
    if (path.indexOf('params.') === 0) {
      notes();
      if (path === 'params.minkowskiP' && S.params.distance !== 'minkowski') return;
      if (path === 'params.groupPalette') { paint(); return; }
      if (S.data) paint();
      return;
    }
    paint();
  });

  ui.onExport(() => 'group_heatmap_' + Tools.stamp());

  (async function init() {
    notes();
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.groupheat') || 'null');
      if (saved) {
        if (saved.style) S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        view.querySelectorAll('[data-bind]').forEach((el) => {
          const v = TK.getPath(S, el.dataset.bind);
          if (el.type === 'checkbox') el.checked = !!v;
          else if (v != null) el.value = v;
        });
        notes();
      }
    } catch (e) { /* localStorage 不可用时忽略 */ }
    await loadDemo();
  })();
};
