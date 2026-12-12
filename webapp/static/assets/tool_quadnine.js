/* 关联九象限图（p 值）页面：三列长表 → 九宫格着色 + 点 + 标签 + 图例
 *
 * 右侧三页签（上传数据 / 图形设置 / 说明），与平台卡片一致。
 * 计算与绘制在 webapp/static/tools/quadnine/quadnine_core.js。
 */
Pages.tool_quadnine = function (view, it) {
  const S = {
    rows: null, data: null, res: null,
    style: Object.assign({}, QUAD.DEFAULT_STYLE, {
      colors: Object.assign({}, QUAD.DEFAULT_STYLE.colors),
      xMin: null, xMax: null, yMin: null, yMax: null,
    }),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '两个物质分别与同一组学求相关，取 −log10(p) 定方向：九块颜色说明是谁的关联',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="qn-name">文件名</label>'
    + '<input id="qn-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="qn-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="qn-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-field"><label for="qn-recent">最近上传</label>'
    + '<select id="qn-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="qn-drop">把数据表拖进来（xlsx / xls / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">三列：物质名 / NEU 值 / EOS 值</span></div>'
    + '<div id="qn-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="qn-msg">数值必须是<b>已变换</b>的 方向 × −log10(p)：'
    + 'p 取对数再取负，R 为负时整体加负号。直接贴原始 p 值（0–1）会被拦下提示。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="qn-run">上传</button>'
    + '<button class="btn sm" id="qn-csv">导出象限归属</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图形颜色',
      TK.field({ key: 'style.colors.both', label: 'NEU+EOS（四角）', type: 'color' }, S.style.colors.both)
      + TK.field({ key: 'style.colors.neu', label: 'NEU-specific（左右）', type: 'color' }, S.style.colors.neu)
      + TK.field({ key: 'style.colors.eso', label: 'EOS-specific（上下）', type: 'color' }, S.style.colors.eso)
      + TK.field({ key: 'style.colors.none', label: 'None（中央）', type: 'color' }, S.style.colors.none)
      + TK.field({ key: 'style.pointColor', label: '点颜色', type: 'color' }, S.style.pointColor)
      + TK.field({ key: 'style.border', label: '边框颜色', type: 'color' }, S.style.border)
      + TK.field({ key: 'style.zeroColor', label: '零线颜色', type: 'color' }, S.style.zeroColor))
    + sec('图表设置',
      TK.field({
        key: 'style.threshold', label: '象限阈值', type: 'number', num: true, step: 0.1, min: 0,
        tip: '两轴的 |方向 × −log10(p)| 都超过它才算「该组学有关联」。默认 1 对应 p<0.1；'
          + '想按 p<0.05 划，填 1.3。',
      }, S.style.threshold)
      + TK.field({ key: 'style.showZero', label: '显示零参考线', type: 'switch' }, S.style.showZero)
      + TK.field({ key: 'style.showQn', label: '显示象限编号', type: 'switch' }, S.style.showQn)
      + TK.field({ key: 'style.pointSize', label: '点大小', type: 'range', min: 1.5, max: 9, step: 0.2 }, S.style.pointSize)
      + TK.field({ key: 'style.showLabel', label: '显示物质名', type: 'switch' }, S.style.showLabel)
      + TK.field({ key: 'style.labelSize2', label: '标签字号', type: 'range', min: 5, max: 13, step: 0.5 }, S.style.labelSize2)
      + TK.field({
        key: 'style.labelAvoid', label: '标签避让', type: 'switch',
        tip: '打开后给每个标签找一个不压别人的位置（右/左/上/下依次试）；'
          + '关掉则一律放在点的右上方，点密时会糊在一起。',
      }, S.style.labelAvoid))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 24, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }] }, S.style.font))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xTitle', label: 'X 轴标题', type: 'text', ph: '留空 = 按列名生成' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text', ph: '留空 = 按列名生成' }, S.style.yTitle)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.labelSize', label: '轴标题字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.labelSize)
      + '<div class="tk-hint" style="margin:6px 0 2px">留空 = 自动范围（数据 + 阈值一起装进去）</div>'
      + TK.field({ key: 'style.xMin', label: 'X 轴最小值', type: 'number', num: true, ph: '自动' }, S.style.xMin)
      + TK.field({ key: 'style.xMax', label: 'X 轴最大值', type: 'number', num: true, ph: '自动' }, S.style.xMax)
      + TK.field({ key: 'style.yMin', label: 'Y 轴最小值', type: 'number', num: true, ph: '自动' }, S.style.yMin)
      + TK.field({ key: 'style.yMax', label: 'Y 轴最大值', type: 'number', num: true, ph: '自动' }, S.style.yMax))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendTitle', label: '图例标题', type: 'text', ph: '留空则不显示' }, S.style.legendTitle)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 340 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="qn-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="qn-psave">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b><br>同一批物质，分别与两种细胞（NEU、EOS）做过相关。'
    + '横轴是它与 NEU 的关联强度（带方向），纵轴是与 EOS 的关联强度，一个点就是一个物质。'
    + '读图就一句话：它落在哪一块，说明它和谁有关。</p>'
    + '<p><b>数值怎么来的</b><br>对每个物质，用它与组学物质做 Pearson 或 Spearman 相关，'
    + '得到 R 与 p；取 −log10(p)（p 越小、值越大），再乘 R 的符号——'
    + 'R 为负就整体取负号。所以 <b>正值 = 正相关，负值 = 负相关，绝对值 = 显著性</b>。'
    + '这一步必须在外部算好，本卡只负责画。</p>'
    + '<p><b>九块颜色</b><br>两轴的 ±阈值（默认 1）把平面切成 3×3：'
    + '四角（1/3/7/9）两轴都超阈值 → <b>NEU+EOS</b> 淡黄；'
    + '左右两块（4/6）只有横轴超 → <b>NEU-specific</b> 淡蓝；'
    + '上下两块（2/8）只有纵轴超 → <b>EOS-specific</b> 粉；'
    + '中央（5）都不超 → 白。象限编号按「从左到右、从上到下」排。</p>'
    + '<p><b>阈值的含义</b><br>默认阈值 1 相当于 p &lt; 0.1；按惯例用 p &lt; 0.05 就把阈值改成 1.3，'
    + '改成 2 相当于 p &lt; 0.01。阈值越大，能进彩色块的点越少，剩下的都落在中央白块里。</p>'
    + '<p><b>三条要注意的地方</b><br>'
    + '① 这里的 p 没有做多重比较校正，几十个物质逐个检验，白块之外总会有几个是偶然显著，'
    + '写正文时要么先做 BH 校正再取 −log10(q)，要么在方法里说明未校正；'
    + '② 显著性不是效应量：−log10(p) 很大也可能只是 R 很小但样本量大，'
    + '方向与强弱要回原表看 R；'
    + '③ 两轴的尺度不一定相同（本例 X −6~6、Y −4~4），不要用「离中心多远」直接比两块的大小，'
    + '要比就看数值。</p>'
    + '<p><b>示例数据</b><br>58 个物质、NEU 与 EOS 两列；阈值 1 时：'
    + 'NEU+EOS 10 个、仅 NEU 13 个、仅 EOS 18 个、都不显著 17 个。'
    + '其中 BMP-9（−1.01, −3.08）落在左下角，两个组学都有关联且都是负相关；'
    + 'TREM-1（−0.35, −1.99）只在 EOS 上显著。</p>'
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
    const el = view.querySelector('#qn-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。点「示例数据」或把表拖进来。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 3);
    let h = '<div style="max-height:236px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (_, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('')
      + '</tr><tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + (t[0] || []).slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 18).forEach((r, i) => {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 2) + '</th>'
        + Array.from({ length: nCol }, (_, j) => cell(r[j], false, j > 0)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 ' + Math.min(17, t.length - 1) + ' 行 × 前 ' + nCol + ' 列。</div>';
  }

  /* ---------------- 出图 ---------------- */
  function numOrNull(v) {
    if (v == null || v === '') return null;
    const n = Number(v);
    return isFinite(n) ? n : null;
  }

  function paint(secs) {
    if (!S.res) return;
    const st = Object.assign({}, S.style, { colors: Object.assign({}, S.style.colors) });
    /* 轴范围只在两端都填了数字时才生效；只填一端就交给自动，免得把点挤出画面 */
    const xa = numOrNull(S.style.xMin), xb = numOrNull(S.style.xMax);
    const ya = numOrNull(S.style.yMin), yb = numOrNull(S.style.yMax);
    st.xRange = xa != null && xb != null && xb > xa ? [xa, xb] : null;
    st.yRange = ya != null && yb != null && yb > ya ? [ya, yb] : null;
    if (st.xTitle == null || st.xTitle === '') {
      st.xTitle = 'Correlation ' + S.res.xName + ':Directionality x -log(P)';
    }
    if (st.yTitle == null || st.yTitle === '') {
      st.yTitle = 'Correlation ' + S.res.yName + ':Directionality x -log(P)';
    }
    ui.setPlot(QUAD.render(S.res, st));

    const c = S.res.counts;
    ui.setChips('<span class="chip">物质 <b>' + S.res.n + '</b></span>'
      + '<span class="chip">阈值 <b>' + S.res.threshold + '</b></span>'
      + '<span class="chip ok">NEU+EOS <b>' + c.both + '</b></span>'
      + '<span class="chip">仅 NEU <b>' + c.neu + '</b></span>'
      + '<span class="chip">仅 EOS <b>' + c.eso + '</b></span>'
      + '<span class="chip">无 <b>' + c.none + '</b></span>');

    /* p 阈值按有效位数显示：0.100 读起来像三位有效数字，其实是 10^-1 */
    const pCut = Math.pow(10, -S.res.threshold);
    const pTxt = pCut < 0.01 ? pCut.toExponential(1)
      : String(Number(pCut.toFixed(3)));
    ui.setStatus('共 ' + S.res.n + ' 个物质；阈值 ±' + S.res.threshold + ' 对应 p<'
      + pTxt
      + '；象限分布 ' + S.res.byQ.map((v, i) => 'Q' + (i + 1) + ':' + v).join(' ')
      + (S.res.allP ? '；两列都在 0–1 之间，看着像还没做 −log10 变换' : '')
      + (secs != null ? '；用时 ' + secs + 's' : ''));
  }

  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    const t0 = (typeof performance !== 'undefined' ? performance.now() : Date.now());
    try {
      S.data = QUAD.parse(S.rows);
      S.res = QUAD.analyze(S.data, { threshold: S.style.threshold });
      const secs = (((typeof performance !== 'undefined' ? performance.now() : Date.now()) - t0) / 1000).toFixed(2);
      paint(secs);
    } catch (err) {
      console.error(err);
      S.data = null; S.res = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 3) throw new Error('至少要有一行表头和两个物质');
    S.rows = rows;
    renderGrid();
    const nameEl = view.querySelector('#qn-name');
    if (nameEl) nameEl.value = label;
    const msg = view.querySelector('#qn-msg');
    if (msg) {
      let d;
      try { d = QUAD.parse(rows); } catch (e) { d = null; }
      msg.innerHTML = '<b>' + TK.esc(label) + '</b>：'
        + (d ? (d.n + ' 个物质；X = <b>' + TK.esc(d.xName) + '</b>，Y = <b>'
          + TK.esc(d.yName) + '</b>' + (d.dropped ? '；' + d.dropped + ' 行缺值已剔除' : '')
          + (d.allP ? '；<b style="color:#C0392B">两列都在 0–1，疑似原始 p 值</b>' : ''))
          : '解析失败')
        + '。';
    }
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/quadnine/demo_data.json', { cache: 'no-store' })).text();
      const d = JSON.parse(txt);
      setTable(d.rows, 'demo_data.json');
      run();
    } catch (err) {
      Tools.toast('示例数据取不到：' + err.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      setTable(rows, file.name);
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#qn-pick').addEventListener('click', () => view.querySelector('#qn-drop').click());
  view.querySelector('#qn-demo').addEventListener('click', loadDemo);
  view.querySelector('#qn-run').addEventListener('click', run);
  view.querySelector('#qn-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先出图', true); return; }
    Tools.download(QUAD.toCsv(S.res), '九象限归属_' + Tools.stamp() + '.csv', 'text/csv');
  });

  view.querySelector('#qn-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, QUAD.DEFAULT_STYLE, {
      colors: Object.assign({}, QUAD.DEFAULT_STYLE.colors),
      xMin: null, xMax: null, yMin: null, yMax: null,
    });
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    run();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#qn-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.quadnine', JSON.stringify(S.style));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  Tools.dropzone(view.querySelector('#qn-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  Tools.bindRecent(view.querySelector('#qn-recent'), (rows, name, text) => {
    try { ingest(new File([text], name, { type: 'text/csv' })); }
    catch (e) { Tools.toast(e.message, true); }
  });

  ui.bind(S, (path) => {
    if (path === 'style.threshold') { run(); return; }
    if (S.res) paint();
  });

  ui.onExport(() => '九象限图_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.quadnine') || 'null');
      if (saved) {
        S.style = Object.assign(S.style, saved);
        S.style.colors = Object.assign({}, QUAD.DEFAULT_STYLE.colors, saved.colors || {});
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
