/* RMSE 置换法（科研作图卡片）
 *
 * 版式对齐平台其它卡片：右侧四页签「上传数据 / 参数选择 / 图形设置 / 说明」，
 * 左侧画布，标题栏右侧四个导出按钮。颜色与分组来自第二张表，不靠变量名猜。
 *
 * 为什么参数与样式分开
 * ------------------
 * 改字号、改标题只影响 SVG，重画一次几十毫秒；改模型、改置换次数要重跑几百次
 * 训练，几秒到几十秒。混在一起会出现"拖一下字号等十秒"的错觉，所以参数页的
 * 改动只标记为"待重跑"，样式页的改动立即重绘。
 */
Pages.tool_rmseperm = function (view, it) {
  const PRESET = {
    width: 780, height: 520,
    title: '', subtitle: '', xLabel: '',
    mode: 'delta',            // delta = ΔRMSE；raw = 置换均值与基线对照
    font: 'Arial', fontSize: 11, titleSize: 15, subSize: 10.5,
    axisSize: 10, rowSize: 10.5, legSize: 10,
    titleColor: '#1c2230', subColor: '#6b7484', labelColor: '#26303f',
    legendColor: '#26303f', titleBold: true,
    barRatio: 0.62, showValue: false, showSig: true,
    showLegend: true, showNote: true,
    groupColors: {},
  };
  const DEFAULTS = {
    model: 'rf', K: 100, trees: 60, testFrac: 0.3, seed: 20261124,
    alpha: 0.05, auto: true,
  };

  const S = {
    t1: null, t2: null, res: null, tab: '1', name: '',
    params: Object.assign({}, DEFAULTS),
    style: JSON.parse(JSON.stringify(PRESET)),
    dirty: false, running: false, reduced: null, elapsed: 0,
  };
  const ui = TK.shell(view, {
    title: it.name || 'RMSE 置换法',
    sub: '把某个变量打散之后模型会差多少——差得多，说明它在撑着预测',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="rp-name">文件名</label>'
    + '<input id="rp-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="rp-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="rp-demo" style="flex:1">示例数据</button></div></div>'
    + '<div class="tk-row" style="gap:6px;margin:10px 0 6px">'
    + '<button class="btn sm" id="rp-t1">数据一</button>'
    + '<button class="btn sm" id="rp-t2">数据二</button>'
    + '<span class="tk-hint" id="rp-dims" style="margin:0;margin-left:auto"></span></div>'
    + '<div id="rp-pane1">'
    + '  <div class="tk-drop" id="rp-drop1">主表：首列因变量，其余列自变量'
    + '  <br><span style="font-size:11px;color:#8b94a5">xlsx / csv / txt；字母列按分类处理</span></div>'
    + '  <textarea class="tk-input tk-area" id="rp-text1" spellcheck="false" style="height:88px;margin-top:8px" '
    + 'placeholder="或直接粘贴：Tab / 逗号分隔，第一行是列名，第一列必须是结局"></textarea>'
    + '  <div class="tk-row" style="margin-top:6px"><button class="btn sm" id="rp-parse1">解析粘贴内容</button></div>'
    + '  <div id="rp-grid1"></div>'
    + '  <div class="tk-hint" id="rp-msg1">尚未载入数据。</div>'
    + '</div>'
    + '<div id="rp-pane2" style="display:none">'
    + '  <div class="tk-drop" id="rp-drop2">分组表：变量名 / 分组'
    + '  <br><span style="font-size:11px;color:#8b94a5">只决定颜色；缺行落到「未分组」，不挡出图</span></div>'
    + '  <textarea class="tk-input tk-area" id="rp-text2" spellcheck="false" style="height:78px;margin-top:8px" '
    + 'placeholder="或直接粘贴：两列，variable / group"></textarea>'
    + '  <div class="tk-row" style="margin-top:6px"><button class="btn sm" id="rp-parse2">解析粘贴内容</button></div>'
    + '  <div id="rp-grid2"></div>'
    + '  <div class="tk-hint" id="rp-msg2">两列：变量名 / 分组。</div>'
    + '</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary rp-run">开始绘图</button>'
    + '<button class="btn sm" id="rp-csv">导出明细表</button></div>'
    + '<div class="tk-hint" id="rp-dirty" style="margin-top:6px"></div>');

  /* ---------------- 页签 2：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.model', label: '评估模型', type: 'select',
      options: [{ v: 'rf', t: '随机森林' }, { v: 'logit', t: '逻辑回归' }],
      tip: '随机森林能吃连续、二分类结局和非线性关系；逻辑回归只看线性可加效应，'
        + '但系数可解释。两者都按 RMSE 评估，卡方/系数表不在本页输出。',
    }, S.params.model)
    + TK.field({
      key: 'params.K', label: '置换次数', type: 'number', num: true, min: 20, max: 500, step: 10,
      tip: '每个变量独立置换多少次。次数越多，p 值的分辨率越高（100 次最小可分辨 p≈0.01），'
        + '耗时线性增加。经验 p 的公式是 (1+#{置换≤基线})/(K+1)，所以 K=100 时 p 不可能小于 0.0099。',
    }, S.params.K)
    + TK.field({
      key: 'params.trees', label: '树的数量', type: 'number', num: true, min: 20, max: 400, step: 10,
      tip: '仅随机森林。50–100 棵足够看重要性排序；增加到 300 会让曲线更平滑，但置换要重训几百次，'
        + '耗时也翻几倍。逻辑回归忽略此项。',
    }, S.params.trees)
    + TK.field({
      key: 'params.testFrac', label: '测试集比例', type: 'select',
      options: [{ v: 0.2, t: '20%' }, { v: 0.25, t: '25%' }, { v: 0.3, t: '30%（默认）' }, { v: 0.4, t: '40%' }],
      tip: 'RMSE 在测试集上算，所以这个比例决定评估的稳定性。n<100 时 30% 只剩 30 个样本，'
        + 'RMSE 抖动会很大——先扩样本，别急着调这个。',
    }, S.params.testFrac)
    + TK.field({
      key: 'params.seed', label: '随机种子', type: 'number', num: true, step: 1,
      tip: '固定种子 = 同一份数据重跑得到同一张图。审稿人要复现时给他这个数。',
    }, S.params.seed)
    + TK.field({
      key: 'params.auto', label: '自动降配（控时长）', type: 'switch',
      tip: '打开后先测一次训练耗时，预计超过约 20 秒就自动下调树数/置换次数，并在图上标注'
        + '「自动降配」。关掉则按你填的原样跑，慢也认。',
    }, S.params.auto)
    + TK.field({
      key: 'params.alpha', label: '显著性阈值', type: 'select',
      options: [{ v: 0.05, t: '0.05（默认）' }, { v: 0.01, t: '0.01' }, { v: 0.10, t: '0.10' }],
      tip: '只影响顶部"显著 n 个"的计数口径；图上的星号固定按 0.05/0.01/0.001 三档。'
        + '未做多重比较校正，变量多时请自行按 BH 校正后再下结论。',
    }, S.params.alpha)
    + '<div class="tk-hint" id="rp-est" style="margin:8px 0 2px"></div>'
    + '<div class="tk-row" style="margin-top:8px"><button class="btn sm primary rp-run">开始绘图</button></div>'
    + '<div class="tk-note">改这里只标记为「待重跑」，不会立刻开跑——一次置换可能是几十秒，'
    + '不该因为调了个数字就重来。样式改动在下一页，立即生效。</div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN_SEC = [0];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN_SEC.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('图表设置',
      TK.field({
        key: 'style.mode', label: '展示方式', type: 'select',
        options: [{ v: 'delta', t: 'ΔRMSE（推荐）' }, { v: 'raw', t: 'RMSE 绝对值' }],
        tip: 'ΔRMSE 模式：条长 = 置换均值减基线，虚线在 0 处，一眼看出谁在 0 的右侧。'
          + 'RMSE 绝对值模式：浅色段 0→基线、深紫段 基线→置换均值，与常见平台的双色条一致。',
      }, S.style.mode)
      + TK.field({ key: 'style.barRatio', label: '条高占比', type: 'range', min: 0.3, max: 0.85, step: 0.02 }, S.style.barRatio)
      + TK.field({ key: 'style.showValue', label: '标注数值', type: 'switch' }, S.style.showValue)
      + TK.field({
        key: 'style.showSig', label: '标注显著性', type: 'switch',
        tip: '按单侧经验 p 打星：* p<0.05，** p<0.01，*** p<0.001，ns 为不显著。'
          + '未做多重比较校正——变量多时建议在正文说明，或自己按 BH 校正后再解读。',
      }, S.style.showSig))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画' }, S.style.title)
      + TK.field({ key: 'style.subtitle', label: '副标题', type: 'text', ph: '如：随访 1 年 eGFR 下降' }, S.style.subtitle)
      + TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: ['Arial', 'Times', 'Georgia', 'SimHei', 'Microsoft YaHei'],
      }, S.style.font)
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 22, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '</div>'
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xLabel', label: 'X 轴标题', type: 'text', ph: '留空用默认' }, S.style.xLabel)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.rowSize', label: '变量名字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.rowSize)
      + TK.field({ key: 'style.labelColor', label: '变量名颜色', type: 'color' }, S.style.labelColor)
      + TK.field({ key: 'style.showNote', label: '显示脚注', type: 'switch', tip: '脚注写 n、训练/测试划分、模型与置换次数——方法学信息，投稿时一般保留。' }, S.style.showNote))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legSize', label: '图例字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.legSize)
      + TK.field({ key: 'style.legendColor', label: '图例文字颜色', type: 'color' }, S.style.legendColor)
      + '<div id="rp-colors" class="tk-sec"></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 300 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="rp-preset">参数复原</button>'
    + '<button class="btn sm primary" id="rp-save">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>它在回答什么</b>：不是「这个变量的系数大不大」，而是<b>「把它变成噪声之后，'
      + '模型在没见过的样本上会差多少」</b>。差得多 → 它在撑着预测；几乎不变 → 它只是陪跑。</p>'
    + '<p><b>本工具的做法</b>：① 按结局分层，固定切出训练集/测试集；② 训练模型，在测试集上算 RMSE 作基线；'
      + '③ 对每个变量，只在<b>训练集内</b>打乱这一列，重训，仍用同一个测试集算 RMSE，重复 K 次；'
      + '④ ΔRMSE = 置换均值 − 基线；单侧经验 p = (1 + #{置换 RMSE ≤ 基线}) / (K + 1)，'
      + 'p 小 = 打散后几乎每次都变差 = 该变量有用。</p>'
    + '<p><b>和「打乱标签」的区别</b>：把结局整列打乱（permute y）得到的是一个<b>共用</b>的零分布，'
      + '用来判断「整个模型是否优于随机」，分不出哪个变量重要；本工具是<b>逐变量</b>置换特征，'
      + '每个变量有自己的分布，才能排序。两者常被混为一谈，看图时先确认轴上是哪一种。</p>'
    + '<p><b>为什么必须重训</b>：固定模型、只置换测试集特征（sklearn 的 permutation_importance 默认做法）'
      + '会把「模型仍然能从别的变量绕过」算成不重要；重训回答的是「没有这个变量重新建模会怎样」，'
      + '更贴近临床上的「这项检查不做行不行」。代价是慢，所以有自动降配。</p>'
    + '<p><b>三条必须写在正文里的限制</b>：① 相关变量之间会互相稀释——两个高度相关的指标，'
      + '打散任一个都可能被另一个顶上，Δ 都不大，<b>不代表没有临床意义</b>；② 单侧经验 p 未做多重比较校正，'
      + '变量多时假阳性会累积；③ 测试集样本量小（<30）时 RMSE 本身抖动大，排序不稳定，'
      + '换一个种子可能换一个名次，建议固定种子并报告。</p>'
    + '<p><b>数据要求</b>：表一首列因变量、其余列自变量；分类自变量（如 M/F）用字母写，本工具自动识别并'
      + '在逻辑回归里做 one-hot（不把 A/B/C 当 0/1/2 的连续数）。表二两列：变量名 / 分组，只决定颜色。'
      + '逻辑回归要求结局为二分类（0/1 或两个水平）；随机森林连续、二分类都可以。</p>'
    + '<p><b>方法学出处</b>：Breiman L. Random Forests. <i>Machine Learning</i> 2001, 45:5–32. '
      + 'DOI:10.1023/A:1010933404324；Fisher A, Rudin C, Dominici F. All Models are Wrong, but Many are Useful. '
      + '<i>JMLR</i> 2019, 20(177):1–81；Strobl C, et al. Bias in random forest variable importance measures. '
      + '<i>BMC Bioinformatics</i> 2007, 8:25. PMID:17286105。</p>'
    + '</div>');

  /* ---------------- 小工具 ---------------- */
  function letter(i) { return String.fromCharCode(65 + (i % 26)); }
  function cell(v, head, num) {
    const t = v == null ? '' : String(v);
    return '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;max-width:150px;'
      + 'overflow:hidden;text-overflow:ellipsis;' + (head ? 'font-weight:600;' : '')
      + (num ? 'text-align:right;font-variant-numeric:tabular-nums;' : '') + '" title="'
      + TK.esc(t) + '">' + TK.esc(t) + '</td>';
  }
  function grid(rows, nColMax, nRowMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(Math.max.apply(null, rows.map((r) => r.length)), nColMax);
    const nRow = Math.min(rows.length - 1, nRowMax || 8);
    let h = '<div style="max-height:190px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px;margin-top:8px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (_, i) => '<th style="padding:2px 6px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr>'
      + '<tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + head.slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>' + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j === 0)).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 '
      + nRow + ' 行。</div>';
  }
  function renderGrid() {
    const dims = view.querySelector('#rp-dims');
    if (S.tab === '1') {
      const el = view.querySelector('#rp-grid1');
      if (el) el.innerHTML = grid(S.t1, 6, 8);
      if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    } else {
      const el = view.querySelector('#rp-grid2');
      if (el) el.innerHTML = grid(S.t2, 2, 12);
      if (dims) dims.textContent = S.t2 ? (S.t2.length - 1) + ' 行 × ' + Math.max(0, S.t2[0].length) + ' 列' : '未载入';
    }
    view.querySelector('#rp-t1').classList.toggle('primary', S.tab === '1');
    view.querySelector('#rp-t2').classList.toggle('primary', S.tab === '2');
    view.querySelector('#rp-pane1').style.display = S.tab === '1' ? '' : 'none';
    view.querySelector('#rp-pane2').style.display = S.tab === '2' ? '' : 'none';
  }
  function setTab(k) { S.tab = k; renderGrid(); }

  function setT1(rows, label) {
    S.t1 = rows;
    if (label) {
      S.name = label;
      const el = view.querySelector('#rp-name');
      if (el) el.value = label;
    }
    const msg = view.querySelector('#rp-msg1');
    if (msg) {
      msg.innerHTML = '主表：<b>' + (rows.length - 1) + '</b> 行 × '
        + Math.max(0, rows[0].length) + ' 列，首列 <b>' + TK.esc(rows[0][0] || '') + '</b> 作因变量。';
    }
    renderGrid();
  }
  function setT2(rows, label) {
    S.t2 = rows;
    const msg = view.querySelector('#rp-msg2');
    if (msg) {
      msg.innerHTML = '分组表：<b>' + (rows.length - 1) + '</b> 行'
        + (label ? '（' + TK.esc(label) + '）' : '') + '，用于给变量上色。';
    }
    renderGrid();
  }

  /* ---------------- 分组配色控件 ---------------- */
  function renderColors(groups) {
    const host = view.querySelector('#rp-colors');
    if (!host) return;
    if (!groups || !groups.length) {
      host.innerHTML = '<div class="tk-hint">载入分组表后可逐组改色。</div>';
      return;
    }
    host.innerHTML = '<b>分组配色</b>' + groups.map((g, i) => {
      const c = S.style.groupColors[g] || RMSEP.GROUP_PAL[i % RMSEP.GROUP_PAL.length];
      return '<div class="tk-field"><span>' + TK.esc(g) + '</span>'
        + '<input class="tk-color" type="color" data-gcolor="' + TK.esc(g) + '" value="' + TK.esc(c) + '"></div>';
    }).join('');
    host.querySelectorAll('[data-gcolor]').forEach((el) => {
      el.addEventListener('input', () => {
        S.style.groupColors[el.dataset.gcolor] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 绘图 ---------------- */
  function buildRes(tab, grp, base, stats, extra) {
    const groupColor = {};
    const groups = grp.groups.length ? grp.groups.slice() : ['全部变量'];
    groups.forEach((g, i) => {
      groupColor[g] = S.style.groupColors[g] || RMSEP.GROUP_PAL[i % RMSEP.GROUP_PAL.length];
    });
    const vars = stats.map((s) => {
      const g = grp.map[s.name] || (grp.groups.length ? '未分组' : '全部变量');
      if (groups.indexOf(g) < 0) {
        groups.push(g);
        groupColor[g] = S.style.groupColors[g] || RMSEP.GROUP_PAL[(groups.length - 1) % RMSEP.GROUP_PAL.length];
      }
      return { name: s.name, group: g, color: groupColor[g], stat: s };
    }).sort((a, b) => b.stat.delta - a.stat.delta);
    return Object.assign({
      vars, base, groups, groupColor,
      mode: S.style.mode, n: tab.n, K: extra.K,
      nTrain: extra.nTrain, nTest: extra.nTest,
      modelLabel: extra.modelLabel, reduced: extra.reduced,
    }, extra);
  }

  function paint() {
    if (!S.res) return;
    S.res.mode = S.style.mode;
    /* 分组色可能在样式页被改过，重绘前同步一次 */
    S.res.vars.forEach((v) => {
      v.color = S.style.groupColors[v.group] || S.res.groupColor[v.group] || v.color;
      S.res.groupColor[v.group] = v.color;
    });
    ui.setPlot(RMSEP.fig(S.res, S.style));
  }

  function progress(html) {
    const el = document.getElementById('tk-plot');
    if (el) el.innerHTML = html;
  }
  function barHtml(done, total, note) {
    const pct = Math.max(2, Math.min(100, Math.round((done / Math.max(1, total)) * 100)));
    return '<div style="padding:34px 30px">'
      + '<div style="font-size:12.5px;color:#26303f;font-weight:600;margin-bottom:10px">' + TK.esc(note) + '</div>'
      + '<div style="height:8px;border-radius:5px;background:#eef1f7;overflow:hidden">'
      + '<i style="display:block;height:100%;width:' + pct + '%;background:#4C72B0;'
      + 'transition:width .18s ease"></i></div>'
      + '<div class="tk-hint" style="margin-top:8px" id="rp-progtext">' + pct + '%</div></div>';
  }
  function setProgText(t) {
    const el = document.getElementById('rp-progtext');
    if (el) el.textContent = t;
  }

  /* ---------------- 主流程 ---------------- */
  function nextFrame() {
    return new Promise((r) => {
      if (typeof requestAnimationFrame === 'function') requestAnimationFrame(() => r());
      else setTimeout(r, 0);
    });
  }

  function estimate(tab, S2, K, trees, par) {
    /* 先真训 20 棵，量出单棵树在这台机器+这份数据上的耗时，再外推。
     * 写死"n=100 用 100 次"在别人的电脑上经常差 5 倍。 */
    const probe = Math.min(20, Math.max(1, trees));
    const t0 = (typeof performance !== 'undefined' ? performance.now() : Date.now());
    const m = RMSEP.makeModel(tab, Object.assign({}, S2, { trees: probe }), null);
    void m;
    const t1 = (typeof performance !== 'undefined' ? performance.now() : Date.now());
    const perTree = Math.max(0.02, (t1 - t0) / probe);
    return perTree * trees * K * tab.p / Math.max(1, par || 1);
  }

  /* Worker 池：按变量分发，谁先空谁接下一个。失败就退回主线程。 */
  function runPermWorkers(tab, S2, K, onProgress) {
    return new Promise((resolve, reject) => {
      let nW;
      try {
        nW = Math.max(1, Math.min(6, (navigator.hardwareConcurrency || 4) - 1, tab.p));
        if (typeof Worker === 'undefined') throw new Error('no worker');
      } catch (e) { reject(e); return; }
      const queue = Array.from({ length: tab.p }, (_, i) => i);
      const out = new Array(tab.p);
      let doneCount = 0, alive = 0, failed = false;
      const ws = [];
      const guard = setTimeout(() => {
        if (doneCount >= tab.p) return;
        failed = true;
        ws.forEach((w) => { try { w.terminate(); } catch (e) { /* 已结束 */ } });
        reject(new Error('置换超时'));
      }, 10 * 60 * 1000);

      function finish() {
        clearTimeout(guard);
        ws.forEach((w) => { try { w.terminate(); } catch (e) { /* 已结束 */ } });
        if (failed) return;
        resolve(out);
      }
      function feed(w) {
        if (failed) return;
        if (!queue.length) {
          alive--;
          if (alive <= 0) finish();
          return;
        }
        const j = queue.shift();
        w.postMessage({ tab, S: S2, vars: [j], K, seed: S2.seed + j * 7919 });
      }
      for (let i = 0; i < nW; i++) {
        let w;
        try { w = new Worker('/static/tools/rmseperm/rmseperm_worker.js'); } catch (e) { failed = true; reject(e); return; }
        alive++;
        ws.push(w);
        w.onmessage = (ev) => {
          const d = ev.data || {};
          if (d.type === 'done') {
            out[d.j] = d.dist;
            doneCount++;
            onProgress(doneCount, tab.p);
          } else if (d.type === 'idle') {
            feed(w);
          } else if (d.type === 'error') {
            failed = true;
            clearTimeout(guard);
            ws.forEach((x) => { try { x.terminate(); } catch (e) { /* 已结束 */ } });
            reject(new Error(d.message || 'Worker 出错'));
          }
        };
        w.onerror = (err) => {
          failed = true;
          clearTimeout(guard);
          ws.forEach((x) => { try { x.terminate(); } catch (e) { /* 已结束 */ } });
          reject(new Error((err && err.message) || 'Worker 加载失败'));
        };
        feed(w);
      }
    });
  }

  async function runMainThread(tab, S2, K, onProgress) {
    const out = new Array(tab.p);
    for (let j = 0; j < tab.p; j++) {
      out[j] = Array.from(RMSEP.permVar(tab, S2, j, K, S2.seed + j * 7919));
      onProgress(j + 1, tab.p);
      await nextFrame();
    }
    return out;
  }

  async function run() {
    if (S.running) return;
    if (!S.t1) { Tools.toast('先载入主表（数据一）', true); return; }
    S.running = true;
    const btns = view.querySelectorAll('.rp-run');
    btns.forEach((b) => { b.disabled = true; b.textContent = '计算中…'; });
    const t0 = performance.now();
    try {
      const tab = RMSEP.parseTable(S.t1);
      const grp = RMSEP.parseGroups(S.t2, tab.names);

      if (S.params.model === 'logit' && tab.yKind !== 'bin') {
        throw new Error(tab.yKind === 'reg'
          ? '逻辑回归要求结局是二分类（0/1 或两个水平），当前是因变量是连续值。改选随机森林，或把结局改成 0/1。'
          : '逻辑回归只支持二分类结局，当前有 ' + (tab.yLevels ? tab.yLevels.length : '多') + ' 个类别。');
      }
      if (tab.n < 20) throw new Error('有效样本只有 ' + tab.n + ' 行，太少了，置换结果没有意义');

      let testFrac = +S.params.testFrac || 0.3;
      const sp = RMSEP.splitIdx(tab.y, testFrac, +S.params.seed || 1, tab.yKind);
      const S2 = {
        model: S.params.model, trees: Math.max(20, +S.params.trees || 60),
        trainIdx: sp.train, testIdx: sp.test, seed: Math.max(1, +S.params.seed || 1),
        n: tab.n,
      };
      let K = Math.max(20, Math.min(500, +S.params.K || 100));
      let trees = S2.trees;
      let reduced = null;

      /* 自动降配：先量一次训练耗时，估总时长。经验公式，测的是这台机器 + 这份数据，
       * 比写死"n<300 就用 100 次"靠谱。 */
      progress(barHtml(0, 1, '正在测一次训练耗时…'));
      await nextFrame();
      if (S.params.auto) {
        /* 估算要按实际并行度折算：6 个 Worker 时单核外推会把时长估高 6 倍，
         * 于是白白把 100 次降到 40 次，样本白白浪费。 */
        const par = Math.max(1, Math.min(6, (navigator.hardwareConcurrency || 4) - 1, tab.p));
        let est = estimate(tab, S2, K, trees, par);
        const LIMIT = 20000;
        if (est > LIMIT) {
          const k2 = Math.max(20, Math.floor(K * LIMIT / est));
          if (k2 < K) { reduced = '置换 ' + K + '→' + k2 + ' 次'; K = k2; }
          est = estimate(tab, S2, K, trees, par);
        }
        if (est > LIMIT) {
          const t2 = Math.max(20, Math.floor(trees * LIMIT / est / 10) * 10);
          if (t2 < trees) { reduced = (reduced ? reduced + '，' : '') + '树 ' + trees + '→' + t2 + ' 棵'; trees = t2; }
        }
      }
      S2.trees = trees;

      /* 基线 */
      progress(barHtml(0, tab.p, '训练基线模型…'));
      await nextFrame();
      const baseModel = RMSEP.makeModel(tab, S2, null);
      const base = RMSEP.rmseOf(baseModel.predict, tab.y, S2.testIdx);

      const dists = new Array(tab.p);
      const permStart = performance.now();
      const onProg = (done, total) => {
        progress(barHtml(done, total, '正在逐变量置换（' + total + ' 个变量 × ' + K + ' 次重训）'));
        setProgText('已完成 ' + done + '/' + total + ' 个变量 · '
          + ((performance.now() - permStart) / 1000).toFixed(1) + 's');
      };
      let usedWorker = true;
      try {
        const arr = await runPermWorkers(tab, S2, K, onProg);
        for (let j = 0; j < tab.p; j++) dists[j] = arr[j];
      } catch (e) {
        console.warn('[rmseperm] Worker 不可用，退回主线程：', e && e.message);
        usedWorker = false;
        const arr = await runMainThread(tab, S2, K, onProg);
        for (let j = 0; j < tab.p; j++) dists[j] = arr[j];
      }

      const stats = tab.names.map((name, j) => Object.assign({ name }, RMSEP.summarize(dists[j], base)));
      S.res = buildRes(tab, grp, base, stats, {
        K, nTrain: S2.trainIdx.length, nTest: S2.testIdx.length,
        modelLabel: S.params.model === 'logit' ? '逻辑回归' : '随机森林（' + trees + ' 棵）',
        reduced: !!reduced,
      });
      S.elapsed = (performance.now() - t0) / 1000;
      S.reduced = reduced;
      S.dirty = false;
      paint();

      const sig = stats.filter((s) => s.p < (+S.params.alpha || 0.05)).length;
      const nGrp = grp.groups.length;
      ui.setChips('<span class="chip">变量 <b>' + tab.p + '</b></span>'
        + '<span class="chip">n <b>' + tab.n + '</b></span>'
        + '<span class="chip ok">显著 <b>' + sig + '</b></span>'
        + '<span class="chip">置换 <b>' + K + '</b> 次</span>'
        + '<span class="chip">基线 RMSE <b>' + base.toFixed(3) + '</b></span>');
      const parts = ['训练 ' + S2.trainIdx.length + ' / 测试 ' + S2.testIdx.length,
        S.params.model === 'logit' ? '逻辑回归' : '随机森林 ' + trees + ' 棵',
        '用时 ' + S.elapsed.toFixed(1) + 's'];
      if (!usedWorker) parts.push('（单线程模式）');
      if (reduced) parts.push('自动降配：' + reduced);
      if (grp.missing.length) parts.push(grp.missing.length + ' 个变量没有分组，按「未分组」上色');
      if (tab.imputed.length) parts.push(tab.imputed.length + ' 列有缺失，已中位数填补');
      if (tab.catBad.length) parts.push('注意：' + tab.catBad.join('；'));
      if (tab.droppedY) parts.push(tab.droppedY + ' 行因变量为空，已剔除');
      if (tab.yKind === 'multi') parts.push('结局有 ' + (tab.yLevels ? tab.yLevels.length : '多') + ' 个水平，按编码距离算 RMSE，仅供探索');
      ui.setStatus(parts.join('；'));
      renderColors(S.res.groups);
      setDirtyHint();
      Tools.toast('完成：' + tab.p + ' 个变量，用时 ' + S.elapsed.toFixed(1) + 's');
    } catch (e) {
      console.error(e);
      S.res = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(e.message) + '</div>');
      Tools.toast(e.message, true);
    } finally {
      S.running = false;
      btns.forEach((b) => { b.disabled = false; b.textContent = '开始绘图'; });
    }
  }

  function setDirtyHint() {
    const el = view.querySelector('#rp-dirty');
    if (!el) return;
    el.innerHTML = S.dirty
      ? '<b style="color:#b26a00">参数已改，点「开始绘图」按新参数重跑</b>（样式改动不需要重跑）'
      : (S.res ? '当前图的参数已生效。样式改动会立即重绘。' : '');
  }

  /* ---------------- 事件 ---------------- */
  view.querySelector('#rp-t1').addEventListener('click', () => setTab('1'));
  view.querySelector('#rp-t2').addEventListener('click', () => setTab('2'));
  view.querySelectorAll('.rp-run').forEach((b) => b.addEventListener('click', run));

  view.querySelector('#rp-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先出图，再导出明细', true); return; }
    Tools.download(RMSEP.csvOf(S.res), 'RMSE置换法_' + Tools.stamp() + '.csv', 'text/csv');
  });

  view.querySelector('#rp-preset').addEventListener('click', () => {
    const keep = S.style.groupColors;
    S.style = JSON.parse(JSON.stringify(PRESET));
    S.style.groupColors = keep;
    syncDom();
    paint();
    Tools.toast('已复原样式默认值（分组配色保留）');
  });

  view.querySelector('#rp-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.rmseperm.style', JSON.stringify(S.style));
      Tools.toast('样式已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  view.querySelector('#rp-parse1').addEventListener('click', () => {
    const txt = view.querySelector('#rp-text1').value.trim();
    if (!txt) { Tools.toast('先把表粘进来', true); return; }
    setT1(Tools.parseCsv(txt), '粘贴数据');
    S.dirty = true;
    setDirtyHint();
    Tools.toast('已解析，点「开始绘图」');
  });
  view.querySelector('#rp-parse2').addEventListener('click', () => {
    const txt = view.querySelector('#rp-text2').value.trim();
    if (!txt) { Tools.toast('先把分组表粘进来', true); return; }
    setT2(Tools.parseCsv(txt), '粘贴数据');
  });

  /* 文件：一个 xlsx 里有第二张表就自动当分组表 */
  async function ingest(file) {
    try {
      const rows = await XLSXRead(file, 0);
      if (!rows || rows.length < 2) throw new Error('文件是空的');
      const wide = Math.max.apply(null, rows.map((r) => r.length));
      if (wide <= 2 && S.t1) {
        setT2(rows, file.name);
        S.dirty = true;
        setDirtyHint();
        Tools.toast('按分组表载入（两列）');
        return;
      }
      setT1(rows, file.name);
      let second = null;
      try {
        const r2 = await XLSXRead(file, 1);
        if (r2 && r2.length > 1 && Math.max.apply(null, r2.map((r) => r.length)) <= 2) second = r2;
      } catch (e) { /* 单表文件 */ }
      if (second) {
        setT2(second, file.name + '（第 2 张表）');
      } else {
        setTab('2');
      }
      S.dirty = true;
      setDirtyHint();
      await run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }
  Tools.dropzone(view.querySelector('#rp-drop1'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.dropzone(view.querySelector('#rp-drop2'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  view.querySelector('#rp-pick').addEventListener('click', () => {
    /* 直接点上传框：dropzone 自己会弹文件选择器，不必再找隐藏 input */
    const dz = view.querySelector('#rp-drop1');
    if (dz) dz.click();
  });

  /* 示例数据：一键回到可看的状态，方便先确认"这张图长什么样" */
  view.querySelector('#rp-demo').addEventListener('click', async () => {
    try {
      const r = await fetch('/static/tools/rmseperm/demo_data.json');
      const d = await r.json();
      setT1(d.rows, '示例 · 随访队列（合成数据）');
      setT2(d.groups, '示例 · 变量分组');
      S.dirty = false;
      await run();
    } catch (e) { Tools.toast('示例数据载入失败：' + e.message, true); }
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

  ui.bind(S, (path) => {
    if (/^params\./.test(path)) {
      S.dirty = true;
      setDirtyHint();
      /* 估算要把整张表重新解析一遍；大表（几千行）时每敲一个数字都解析会卡，
       * 所以等一下再算。 */
      clearTimeout(S._estTimer);
      S._estTimer = setTimeout(estHint, 180);
      return;
    }
    paint();   // 样式：只重画，不重跑
  });

  function estHint() {
    const el = view.querySelector('#rp-est');
    if (!el) return;
    if (!S.t1) { el.textContent = ''; return; }
    try {
      const tab = RMSEP.parseTable(S.t1);
      const sp = RMSEP.splitIdx(tab.y, +S.params.testFrac || 0.3, +S.params.seed || 1, tab.yKind);
      const S2 = {
        model: S.params.model, trees: Math.max(20, +S.params.trees || 60),
        seed: +S.params.seed || 1, trainIdx: sp.train, testIdx: sp.test,
      };
      const K = Math.max(20, +S.params.K || 100);
      const est = estimate(tab, S2, K, S2.trees);
      el.innerHTML = '当前配置粗估 <b>' + (est / 1000).toFixed(1) + 's</b>（'
        + tab.p + ' 个变量 × ' + K + ' 次 × ' + S2.trees + ' 棵，单核）'
        + (S.params.auto && est > 20000 ? '，超过 20s 会自动降配' : '');
    } catch (e) { el.textContent = ''; }
  }

  ui.onExport(() => 'RMSE置换法_' + Tools.stamp());

  /* ---------------- 初始化 ---------------- */
  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.rmseperm.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        S.style.groupColors = (saved.groupColors && typeof saved.groupColors === 'object') ? saved.groupColors : {};
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    try {
      const r = await fetch('/static/tools/rmseperm/demo_data.json');
      const d = await r.json();
      setT1(d.rows, '示例 · 随访队列（合成数据）');
      setT2(d.groups, '示例 · 变量分组');
      estHint();
      await run();
    } catch (e) {
      console.error(e);
      ui.setPlot('<div class="tk-note" style="margin:20px">载入示例失败：' + TK.esc(e.message)
        + '<br>可直接把 Excel 拖到左侧上传框。</div>');
    }
  })();
};
