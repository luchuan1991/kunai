/* 免疫细胞丰度 × 基因表达量 相关性热图 页面
 *
 * 版式对齐平台卡片：右侧四页签「参数选择 / 上传数据 / 图形设置 / 说明」，
 * 左侧一张「细胞类型 × 基因」的相关性热图，格子里按 p 打星号。
 * 三张表既可以粘贴，也可以拖文件；计算全在浏览器里。
 */
Pages.tool_immcorr = function (view, it) {
  const S = {
    t1: null, t2: null, t3: null, res: null,
    params: { method: 'pearson' },
    style: Object.assign({}, IMM.DEFAULTS, { title: '' }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '细胞丰度 × 基因表达量，pearson / spearman / kendall，格子里按 p 打星号',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    '<div class="tk-sec"><b>参数选择</b></div>'
    + TK.field({
      key: 'params.method', label: '相关性计算方法', type: 'select',
      tip: 'pearson：线性相关，要求近似正态、且两列都没有明显离群值；'
        + 'spearman：用秩，抗离群值、只看单调关系，基因表达跨好几个数量级时更稳；'
        + 'kendall：一致性比例，样本少时更稳但更慢，p 值用正态近似（样本 <20 只能当参考）。',
      options: [{ v: 'pearson', t: 'pearson' }, { v: 'kendall', t: 'kendall' }, { v: 'spearman', t: 'spearman' }],
    }, S.params.method)
    + '<div class="tk-row" style="justify-content:flex-end">'
    + '<button class="btn sm" id="im-rerun">重新计算</button>'
    + '<button class="btn sm primary" id="im-next">下一步</button></div>'
    + '<div class="tk-hint">换算法后点「重新计算」；换数据用「下一步」到上传页。</div>'
    + '<div class="tk-note" style="margin-top:10px">三种算法给出的 r 不能直接互相比较：'
    + 'kendall 的数值天然比 pearson 小（同一份数据 0.6 的 pearson 大约对应 0.45 的 kendall）。'
    + '写方法段时把算法、样本数、是否多重校正一起写清。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>表一 · 基因 × 样本 表达量</b></div>'
    + '<textarea class="tk-input tk-area" id="im-t1" spellcheck="false" wrap="off" style="height:96px" '
    + 'placeholder="首行样品名，首列基因名&#10;&#9;GSM1&#9;GSM2&#10;TP53&#9;8.1&#9;7.4"></textarea>'
    + '<div class="tk-drop" id="im-drop1" style="margin-top:6px">或拖入 / 点击选择文件（csv、txt、xlsx）</div>'
    + '<div class="tk-sec"><b>表二 · 样本 × 免疫细胞 丰度</b></div>'
    + '<textarea class="tk-input tk-area" id="im-t2" spellcheck="false" wrap="off" style="height:96px" '
    + 'placeholder="首行细胞类型，首列样本名（与表一列名完全一致）&#10;Mixture&#9;B-cells&#9;NK-cells&#10;GSM1&#9;0.21&#9;0.27"></textarea>'
    + '<div class="tk-drop" id="im-drop2" style="margin-top:6px">或拖入 / 点击选择文件（csv、txt、xlsx）</div>'
    + '<div class="tk-sec"><b>表三 · 要展示的基因</b></div>'
    + '<textarea class="tk-input tk-area" id="im-t3" spellcheck="false" style="height:74px" '
    + 'placeholder="一列基因符号，可带表头 genes&#10;FAM213B&#10;SAMD11"></textarea>'
    + '<div class="tk-drop" id="im-drop3" style="margin-top:6px">或拖入 / 点击选择文件（csv、txt、xlsx）</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="im-run">开始分析</button>'
    + '<button class="btn sm" id="im-demo">示例数据</button>'
    + '<button class="btn sm" id="im-csv">导出 r/p 表</button></div>'
    + '<div class="tk-hint" id="im-msg">三张表都填好后点「开始分析」。表一的列名与表二的行名必须是同一套样本标识，'
    + '差一个字符就匹配不上；表三里对不上表一的基因会被丢掉（页面会告诉你丢了几个）。</div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body) {
    return '<details class="wsec"' + (secSeq++ === 2 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.showStar', label: '显著性星号', type: 'switch' }, S.style.showStar)
      + TK.field({ key: 'style.showValue', label: '格内显示 r 值', type: 'switch' }, S.style.showValue)
      + TK.field({ key: 'style.rotate', label: '列名角度', type: 'select',
        options: [{ v: 45, t: '45° 斜排' }, { v: 90, t: '90° 竖排' }, { v: 0, t: '0° 横排' }] }, S.style.rotate)
      + TK.field({ key: 'style.truncate', label: '列名截断（px）', type: 'range', min: 40, max: 220, step: 10 }, S.style.truncate))
    + sec('图形颜色',
      TK.field({ key: 'style.colorLow', label: '负相关（蓝）', type: 'color',
        tip: 'r 越接近 −1 越深。' }, S.style.colorLow)
      + TK.field({ key: 'style.colorMid', label: '0（白）', type: 'color',
        tip: 'r = 0 的底色。改成浅灰能让「无相关」的格子与纯白背景区分开。' }, S.style.colorMid)
      + TK.field({ key: 'style.colorHigh', label: '正相关（红）', type: 'color',
        tip: 'r 越接近 +1 越深。' }, S.style.colorHigh))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }] }, S.style.font)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 8, max: 24, step: 1 }, S.style.titleSize))
    + sec('坐标轴设置',
      TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 7, max: 16, step: 1 }, S.style.labelSize)
      + TK.field({ key: 'style.axisSize', label: '星号字号', type: 'range', min: 6, max: 16, step: 1 }, S.style.axisSize)
      + TK.field({ key: 'style.grid', label: '格子描边', type: 'switch',
        tip: '格与格之间画 1px 白线。格子很小时关掉更干净，但相邻色块会糊在一起。' }, S.style.grid))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示色标', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 14, step: 1 }, S.style.legendSize))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height)));

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>算的是什么</b>：把每个细胞类型的丰度序列与每个基因的表达序列，在**共有的样本**上求相关系数。'
    + '行是细胞类型、列是基因，红=正相关、白=0、蓝=负相关；格子里的星号是该相关系数的双侧 p。</p>'
    + '<p><b>三种算法</b>：pearson 用原始值，衡量线性关系；spearman 先换成秩再算 pearson，'
    + '只看单调关系、抗离群值；kendall 数「一致对 / 不一致对」的比例（tau-b，带并列校正）。'
    + '三者数值不可直接比较——同一份数据 kendall 通常比 pearson 小三分之一左右。</p>'
    + '<p><b>p 值</b>：pearson / spearman 用 t 分布精确式（df = n−2）；'
    + 'kendall 用正态近似（方差 2(2n+5)/(9n(n−1))），样本 <20 时只能说「大致」。'
    + '星号按原始 p 打：* &lt;0.05、** &lt;0.01、*** &lt;0.001。</p>'
    + '<p><b>没有做多重校正</b>——这是平台卡片的口径，但你要知道代价：6 个细胞类型 × 10 个基因 = 60 次检验，'
    + '即使全是噪声也会有约 3 个格子 p&lt;0.05。想把星号当证据，请用导出的 r/p 表自己算 BH，'
    + '或把样本量、效应量一起报出来（57 个样本时 |r|&gt;0.26 才够 p&lt;0.05）。</p>'
    + '<p><b>样本对齐</b>：两张表共有多少个样本，是这张图的地基。表一是列、表二是行，'
    + '名字必须逐字一致（大小写、前后空格都算）。对不上的样本会被丢掉，页面会告诉你丢了多少。</p>'
    + '<p><b>基因清单</b>：表三写了但表一里没有的基因不会出现在图上——这不是 bug，'
    + '平台也是这个行为。页面会显示「清单 N 个、用上 M 个」。</p>'
    + '<p><b>怎么读</b>：相关不等于因果，也不等于该细胞在调控该基因——'
    + '丰度与表达都由同一个微环境驱动时，两者会一起动。真正想说的是「这类细胞多的样本里这个基因也高」，'
    + '方向性要靠实验或单细胞共定位去补。</p>'
    + '</div>');

  /* ---------------- 解析 ---------------- */
  function tableFrom(text) {
    /* 不能对整段做 trim()：表一/表二的首行第一格本来就是空的（左上角），
     * trim 会把那个制表符一起削掉，表头整体左移一列 → 第一个样本被当成表头丢掉，
     * 后面所有数值与丰度错位。只判空，剩下的交给 parseCsv（它自己会丢掉空行）。 */
    const t = String(text == null ? '' : text);
    if (!t.trim()) return null;
    return Tools.parseCsv(t);
  }

  function parseAll() {
    const t1 = tableFrom(S.t1), t2 = tableFrom(S.t2), t3 = tableFrom(S.t3);
    if (!t1) throw new Error('表一（基因 × 样本表达量）是空的');
    if (!t2) throw new Error('表二（样本 × 细胞丰度）是空的');
    const h1 = (t1[0] || []).slice(1).map((s) => String(s).trim());
    const samples1 = h1.filter(Boolean);
    if (samples1.length < 5) throw new Error('表一只有 ' + samples1.length + ' 个样本，至少要 5 个');
    const exprGenes = [], exprMat = [];
    for (let i = 1; i < t1.length; i++) {
      const g = String(t1[i][0] || '').trim();
      if (!g) continue;
      const row = [];
      for (let c = 0; c < samples1.length; c++) {
        const v = parseFloat(String(t1[i][c + 1] == null ? '' : t1[i][c + 1]).replace(/,/g, ''));
        row.push(isFinite(v) ? v : NaN);
      }
      if (row.some((v) => !isFinite(v))) continue;      // 有缺失就丢掉这个基因
      exprGenes.push(g);
      exprMat.push(row);
    }
    if (!exprGenes.length) throw new Error('表一里没有一行是「基因名 + 全数值」');

    const cellTypes = (t2[0] || []).slice(1).map((s) => String(s).trim()).filter(Boolean);
    const abundSamples = [];
    const abundMat = cellTypes.map(() => []);
    for (let i = 1; i < t2.length; i++) {
      const s = String(t2[i][0] || '').trim();
      if (!s) continue;
      abundSamples.push(s);
      cellTypes.forEach((_, c) => {
        const v = parseFloat(String(t2[i][c + 1] == null ? '' : t2[i][c + 1]).replace(/,/g, ''));
        abundMat[c].push(isFinite(v) ? v : 0);
      });
    }
    if (!cellTypes.length) throw new Error('表二只有一列，找不到细胞类型名');

    let genes = [];
    if (t3 && t3.length) {
      t3.forEach((r) => {
        const g = String((r && r[0]) || '').trim();
        if (g && !/^(genes?|基因|symbol)$/i.test(g)) genes.push(g);
      });
    }
    return { exprGenes, exprSamples: samples1, exprMat, cellTypes, abundSamples, abundMat, genes };
  }

  async function run() {
    let inp;
    try {
      inp = parseAll();
    } catch (err) {
      Tools.toast(err.message, true);
      setMsg(err.message, true);
      return;
    }
    if (!inp.genes.length) {
      /* 表三空着就把表达表里的基因全用上（列多了图会挤，但比报错好） */
      inp.genes = inp.exprGenes.slice();
    }
    ui.setStatus('计算中…');
    await new Promise((r) => setTimeout(r, 20));
    try {
      S.res = IMM.compute(inp, { method: S.params.method });
      paint();
      const r = S.res;
      setMsg('表一 ' + inp.exprGenes.length + ' 基因 × ' + inp.exprSamples.length + ' 样本；表二 '
        + inp.cellTypes.length + ' 细胞类型；共有样本 <b>' + r.n + '</b>；清单 '
        + r.nGenesAsked + ' 个、用上 <b>' + r.cols.length + '</b> 个'
        + (r.dropped.length ? '（未匹配：' + TK.esc(r.dropped.slice(0, 4).join('、'))
          + (r.dropped.length > 4 ? ' 等 ' + r.dropped.length + ' 个' : '') + '）' : ''));
    } catch (err) {
      S.res = null;
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">算不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function setMsg(html, bad) {
    const el = view.querySelector('#im-msg');
    if (el) el.innerHTML = html;
    if (bad) el.style.color = '#c0392b'; else el.style.color = '';
  }

  function paint() {
    if (!S.res) return;
    ui.setPlot(IMM.figHeatmap(S.res, S.style));
    const r = S.res;
    let sig = 0;
    for (let i = 0; i < r.p.length; i++) if (r.p[i] < 0.05) sig++;
    ui.setChips('<span class="chip ok">样本 <b>' + r.n + '</b></span>'
      + '<span class="chip">细胞类型 <b>' + r.rows.length + '</b></span>'
      + '<span class="chip">基因 <b>' + r.cols.length + '</b></span>'
      + '<span class="chip">p&lt;0.05 <b>' + sig + '</b>/' + r.p.length + '</span>'
      + '<span class="chip"><b>' + TK.esc(r.method) + '</b></span>');
    ui.setStatus('行 = 免疫细胞类型，列 = 基因；红正蓝负，星号 '
      + '* p<0.05 / ** p<0.01 / *** p<0.001（未做多重校正）');
  }

  /* ---------------- 文件 ---------------- */
  const TARGET = { 1: 'im-t1', 2: 'im-t2', 3: 'im-t3' };
  async function ingest(idx, file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      const text = rows.map((r) => r.join('\t')).join('\n');
      const el = view.querySelector('#' + TARGET[idx]);
      if (el) el.value = text;
      if (idx === 1) S.t1 = text;
      if (idx === 2) S.t2 = text;
      if (idx === 3) S.t3 = text;
      Tools.toast('表' + '一二三'[idx - 1] + ' 已载入：' + rows.length + ' 行');
      if (S.t1 && S.t2) await run();
    } catch (err) {
      Tools.toast('读取失败：' + err.message, true);
    }
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/immcorr/demo_data.json')).json();
      const toText = (header, rows) => [header].concat(rows)
        .map((r) => r.map((c) => (c == null ? '' : c)).join('\t')).join('\n');
      const t1 = toText([''].concat(d.expr.samples),
        d.expr.genes.map((g, i) => [g].concat(d.expr.mat[i])));
      const t2 = toText(['Mixture'].concat(d.abund.cells),
        d.abund.samples.map((s, i) => [s].concat(d.abund.mat.map((row) => row[i]))));
      const t3 = toText(['genes'], d.genes.map((g) => [g]));
      S.t1 = t1; S.t2 = t2; S.t3 = t3;
      view.querySelector('#im-t1').value = t1;
      view.querySelector('#im-t2').value = t2;
      view.querySelector('#im-t3').value = t3;
      await run();
      Tools.toast('示例：' + d.source);
    } catch (err) {
      Tools.toast('示例数据取不到：' + err.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#im-next').addEventListener('click', () => {
    const tabs = view.querySelectorAll('.tk-tab');
    if (tabs[1]) tabs[1].click();
  });
  view.querySelector('#im-rerun').addEventListener('click', () => { if (S.t1) run(); else Tools.toast('先到「上传数据」载入三张表', true); });
  view.querySelector('#im-run').addEventListener('click', run);
  view.querySelector('#im-demo').addEventListener('click', loadDemo);
  view.querySelector('#im-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(IMM.tableCsv(S.res), 'imm_corr_' + S.res.method + '_' + Tools.stamp() + '.csv');
  });
  [1, 2, 3].forEach((i) => {
    Tools.dropzone(view.querySelector('#im-drop' + i), '.csv,.tsv,.txt,.xlsx', (f) => ingest(i, f));
  });

  ui.bind(S, (path) => {
    if (path === 'params.method') { if (S.res || S.t1) run(); return; }
    paint();
  });

  ui.onExport(() => 'imm_corr_' + Tools.stamp());

  (async function init() {
    try {
      await loadDemo();
    } catch (err) {
      console.warn(err);
      ui.setStatus('示例数据加载失败：' + err.message);
    }
  })();
};
