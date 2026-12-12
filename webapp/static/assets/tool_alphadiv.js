/* α 多样性指数计算页面
 *
 * 版式对齐平台卡片：右侧三页签「参数选择 / 上传数据 / 说明」，画布是一张矢量表。
 * 参数只有一个真正影响结果的：Shannon 的对数底数；另加两个表格显示项（字号、小数位）。
 */
Pages.tool_alphadiv = function (view, it) {
  const S = {
    table: null, rows: null, src: '', dups: [],
    params: { base: 'e' },
    style: { size: 11, dec: 2, font: 'Arial', title: '' },
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '逐样本算 9 个 α 多样性指数，结果以表格导出',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.base', label: '对数底数', type: 'select',
      tip: '只影响 Shannon 指数：底数 e 的单位是 nats、2 是 bits、10 是 dits，'
        + '三者只差一个常数倍数，样本之间的相对高低完全不变。Pielou = H/ln S 与底数无关，改它不会变。',
      options: AD.BASES.map((b) => ({ v: b.id, t: b.label })),
    }, S.params.base)
    + '<div class="tk-note" id="ad-note"></div>'
    + '<div class="tk-sec" style="margin-top:12px"><b>表格显示</b></div>'
    + TK.field({
      key: 'style.size', label: '字号', type: 'range', min: 9, max: 15, step: 0.5,
      tip: '表内文字字号。样本多、要贴进附录时调小；导出 PDF 是矢量的，放大不会糊。',
    }, S.style.size)
    + TK.field({
      key: 'style.dec', label: '小数位', type: 'number', num: true, min: 1, max: 5, step: 1,
      tip: '指数保留几位小数（S.obs 与深度始终是整数）。'
        + 'Good’s coverage 固定 4 位——它贴近 1，两位小数会把 0.9903 和 0.9949 都写成 0.99。',
    }, S.style.dec)
    + '<div class="tk-hint">改参数立即重算，不用重新上传。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="ad-name">文件名</label>'
    + '<div class="tk-row" style="gap:6px;flex-wrap:nowrap">'
    + '<input id="ad-name" class="tk-input" readonly placeholder="请输入内容" style="flex:1;min-width:0">'
    + '<button class="btn sm primary" id="ad-pick" style="white-space:nowrap">选择文件</button>'
    + '<button class="btn sm" id="ad-demo" style="white-space:nowrap">示例数据</button>'
    + '</div></div>'
    + '<div class="tk-drop" id="ad-drop">把丰度表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首行样本名、首列 OTU 名，计数需为非负整数</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:10px 0 6px">'
    + '<span class="tk-hint" id="ad-dims" style="margin:0"></span></div>'
    + '<div id="ad-grid"></div>'
    + '<div class="tk-hint" id="ad-msg">数据要求：计数矩阵（非负整数）。空白或零计数 OTU 会被当成 0，'
    + '不影响其它样本的计算，但 S.obs 会把该 OTU 排除。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ad-run">上传</button>'
    + '<button class="btn sm" id="ad-csv">导出结果表</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>算的是什么</b>：对每个样本单独统计，不跨样本。9 个指数分三类——'
    + '丰富度（S.obs、Chao1、ACE）、多样性（Shannon、Gini-Simpson）、均匀度与测序深度'
    + '（Pielou、Good’s coverage），外加两个估计值的标准误。</p>'
    + '<p><b>公式</b>：S.obs = 检出 OTU 数；'
    + 'Chao1 = S + f1²/(2f2)（f2=0 时用 S + f1(f1−1)/2 的偏差校正）；'
    + 'se.chao1 = √[f2(0.5a² + a³ + 0.25a⁴)]，a = f1/f2；'
    + 'ACE = S<sub>abund</sub> + S<sub>rare</sub>/C + f1·γ²/C，稀有 OTU 取计数 ≤10，C = 1 − f1/N<sub>rare</sub>；'
    + 'Shannon H = −Σp·ln p（再按所选底数换算）；'
    + 'Gini-Simpson = 1 − Σp²；Pielou J = H/ln S；Good’s coverage = 1 − f1/N。</p>'
    + '<p><b>为什么是 Gini-Simpson</b>：经典 Simpson 是「随机取两个个体同种的概率」Σp²，'
    + '越丰富反而越小，与其它指标方向相反。这里用 1 − Σp²，趋势与丰富度一致，'
    + '所以「指数越大＝多样性越高」这句话对所有列都成立。</p>'
    + '<p><b>对数底数怎么选</b>：e 的单位是 nats、2 是 bits、10 是 dits。'
    + '三者只差 ln2 ≈ 0.693、ln10 ≈ 2.303 倍，样本的排序与显著性都不会变。'
    + '投稿时写清用的哪一个即可；同一篇文章里不要混用。'
    + '注意 Pielou 是 H/ln S，上下同倍缩放，<b>与底数无关</b>——改底数它不会动，这是正常的。</p>'
    + '<p><b>Chao1 / ACE 是估计值，不是实测</b>：它们靠单例（f1）与双例（f2）外推未被测到的 OTU，'
    + '样本深度低、单例多时估计值会明显高于 S.obs，方差也大（看 se.chao1 / se.ACE）。'
    + '不同深度样本之间的 Chao1 不能直接比；要比请先抽平到相同深度。</p>'
    + '<p><b>Good’s coverage</b>：1 − f1/N，衡量「再测一条序列有多大概率是已知 OTU」。'
    + '通常要求 &gt; 0.95（有的期刊要 0.99）。低于 0.95 说明深度不足，'
    + '此时 Shannon 与 Chao1 都还不稳定，建议加测。</p>'
    + '<p><b>组间比较怎么做</b>：这些指数是逐样本的标量，组间比较请用秩和检验'
    + '（Mann-Whitney / Kruskal-Wallis），不要把指数当正态变量直接做 t 检验；'
    + '本页只给数值，不做检验。</p>'
    + '<p><b>方法学出处</b>：Chao 1984（<i>Scand J Stat</i> 11:265，Chao1 及其方差）；'
    + 'Chao &amp; Lee 1992（<i>J Am Stat Assoc</i> 87:210，ACE）；'
    + 'Shannon 1948；Simpson 1949；Pielou 1966；Good 1953（coverage）。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = '';
    i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, num) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (num ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function renderGrid() {
    const el = view.querySelector('#ad-grid');
    const dims = view.querySelector('#ad-dims');
    if (dims) dims.textContent = S.table ? S.table.otus.length + ' OTU × ' + S.table.samples.length + ' 样本' : '未载入';
    if (!el) return;
    if (!S.table) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据，点「示例数据」或拖入文件。</div>';
      return;
    }
    const t = S.table;
    const nCol = Math.min(t.samples.length, 7);
    let h = '<div style="max-height:250px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + t.samples.slice(0, nCol).map((x, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr>'
      + '<tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + t.samples.slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    t.otus.slice(0, 14).forEach((o, i) => {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 2) + '</th>'
        + t.mat[i].slice(0, nCol).map((v) => cell(v, false, true)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div>'
      + '<div class="tk-hint" style="margin-top:4px">上面只预览前 14 行 × 7 列。</div>';
  }

  /* ---------------- 计算与出表 ---------------- */
  function baseOf() {
    const b = AD.BASES.find((x) => x.id === S.params.base);
    return b ? b.v : Math.E;
  }

  function baseLabel() {
    const b = AD.BASES.find((x) => x.id === S.params.base);
    return b ? b.id : 'e';
  }

  function note() {
    const el = view.querySelector('#ad-note');
    if (!el) return;
    const b = baseLabel();
    el.innerHTML = b === 'e'
      ? '当前用自然对数：Shannon 单位是 <b>nats</b>，Pielou 不受底数影响。'
      : b === '2'
        ? '当前用底数 2：Shannon 单位是 <b>bits</b>。与自然对数的结果只差 ln2 倍，排序不变。'
        : '当前用底数 10：Shannon 单位是 <b>dits</b>。与自然对数的结果只差 ln10 倍，排序不变。';
  }

  function run() {
    if (!S.table) { Tools.toast('先载入丰度表，或点「示例数据」', true); return; }
    try {
      S.rows = AD.compute(S.table, baseOf());
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">算不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.rows) return;
    ui.setPlot(AD.fig(S.rows, {
      width: 760, height: 620, font: S.style.font, size: S.style.size, dec: S.style.dec,
      title: S.style.title, baseLabel: baseLabel(),
    }));
    const sm = AD.summary(S.rows, S.style.dec);
    ui.setChips('<span class="chip ok">样本 <b>' + sm.n + '</b></span>'
      + '<span class="chip">OTU <b>' + S.table.otus.length + '</b></span>'
      + '<span class="chip">平均深度 <b>' + Math.round(sm.meanDepth) + '</b></span>'
      + '<span class="chip">平均 S.obs <b>' + sm.meanObs.toFixed(1) + '</b></span>'
      + '<span class="chip">平均 Shannon <b>' + sm.meanShannon.toFixed(2) + '</b></span>'
      + (sm.lowCov
        ? '<span class="chip warn">coverage&lt;0.95 的样本 <b>' + sm.lowCov + '</b></span>'
        : '<span class="chip ok">coverage 全部 ≥0.95</span>'));
    ui.setStatus('对数底数 ' + baseLabel() + '；共 ' + sm.n + ' 个样本、'
      + S.table.otus.length + ' 个 OTU；覆盖度最低的是 ' + sm.worst.sample
      + '（' + (sm.worst.goods * 100).toFixed(2) + '%，深度 ' + sm.worst.depth + '）'
      + (sm.lowCov ? '；coverage<0.95 的样本建议加测后再比 Chao1' : '')
      + (S.dups && S.dups.length
        ? '；另有 ' + S.dups.length + ' 对样本丰度完全相同（如 ' + S.dups[0][0] + ' 与 ' + S.dups[0][1]
          + '），它们的指数也逐字相同——多半是同一份数据贴了两遍' : ''));
  }

  /* ---------------- 数据入口 ---------------- */
  /* 完全相同的列：丰度逐行一致。不影响指数的算法，但说明样本表里可能有重复列 */
  function dupColumns(t) {
    const seen = new Map();
    const out = [];
    for (let j = 0; j < t.samples.length; j++) {
      const key = t.otus.map((__, i) => t.mat[i][j]).join(',');
      if (seen.has(key)) out.push([seen.get(key), t.samples[j]]);
      else seen.set(key, t.samples[j]);
    }
    return out;
  }

  function setTable(rows, label) {
    S.table = BT.parseAbundance(rows);
    S.dups = dupColumns(S.table);
    S.src = label;
    const nameEl = view.querySelector('#ad-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#ad-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + S.table.otus.length + ' OTU × ' + S.table.samples.length + ' 样本。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/betatree/demo_data.json')).json();
      const rows = [['OTU_id'].concat(d.samples)].concat(d.otus.map((o, i) => [o].concat(d.mat[i])));
      setTable(rows, '示例数据');
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      setTable(rows, file.name);
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#ad-pick').addEventListener('click', () => view.querySelector('#ad-drop').click());
  view.querySelector('#ad-demo').addEventListener('click', loadDemo);
  view.querySelector('#ad-run').addEventListener('click', run);
  view.querySelector('#ad-csv').addEventListener('click', () => {
    if (!S.rows) { Tools.toast('还没有结果', true); return; }
    Tools.download(AD.tableCsv(S.rows, S.style.dec),
      'alpha_diversity_' + baseLabel() + '_' + Tools.stamp() + '.csv');
  });
  Tools.dropzone(view.querySelector('#ad-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'params.base') { note(); if (S.rows) run(); return; }
    if (path === 'style.dec' || path === 'style.size') { if (S.rows) paint(); return; }
    paint();
  });

  ui.onExport(() => 'alpha_diversity_' + baseLabel() + '_' + Tools.stamp());

  (async function init() {
    note();
    renderGrid();
    await loadDemo();
  })();
};
