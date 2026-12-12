/* 数据去重页面（科研作图 → 数据预处理）
 *
 * 三页签：上传数据 / 参数 / 说明。产出是去重后的矩阵，画布区直接放表格。
 */
Pages.tool_symbolmerge = function (view, it) {
  const S = { rows: null, model: null, res: null, style: { method: 'max' } };

  const ui = TK.shell(view, {
    title: it.name || '数据去重',
    sub: '把重复的 gene symbol 合并成一行，行名才能继续做差异分析与聚类',
  });

  const acts = document.getElementById('tk-actions');
  if (acts) {
    acts.innerHTML = '<button class="btn sm primary" id="sm-save">存为数据集</button>'
      + '<button class="btn sm" id="sm-csv">下载结果 CSV</button>'
      + '<button class="btn sm" id="sm-copy">复制表格</button>';
  }

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="sm-name">文件名</label>'
    + '<input id="sm-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="sm-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="sm-demo" style="flex:0 0 auto">示例数据</button></div>'
    + '<div class="tk-field"><label for="sm-recent">最近上传</label>'
    + '<select id="sm-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="sm-drop">把矩阵拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第一列 gene symbol，第一行样本名</span></div>'
    + '<div id="sm-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="sm-dmsg">第一列是行名，其余列是数值。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="sm-run">上传并去重</button></div>');

  /* ---------------- 页签 2：参数 ---------------- */
  ui.pane('参数',
    TK.field({ key: 'style.method', label: '去重方法', type: 'select',
      options: SM.METHODS.map((m) => ({ v: m[0], t: m[1] })),
      tip: '最大值会系统性抬高表达量，做组间比较前要确认；不确定就先用平均值。' }, S.style.method)
    + '<div class="tk-sec"><b>三种口径的差别</b>'
    + '<div class="tk-hint" style="margin-top:6px;line-height:1.8">'
    + '<b>. 符号生成唯一值</b>：行数不变，重复名依次加 <code>.1</code> <code>.2</code>，'
    + '等价 R 的 <code>make.unique</code>。适合想保留原始行、后面自己合并的场景。<br>'
    + '<b>平均值</b>：同名多行按样本求均值，合并成一行。保守，不放大信号。<br>'
    + '<b>最大值</b>：同名多行取最大值。会放大表达量，差异分析里容易出假阳性，'
    + '只在探针合并这类明确场景用。'
    + '</div></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>为什么会重复</b>：RNA-seq 上游定量以 ensembl_id 为行名，'
    + '换成 gene symbol 后，多个 ensembl 会落到同一个 symbol 上'
    + '（可变剪接、假基因、单倍型重复注释）。行名重复的矩阵进不了 limma、DESeq2、WGCNA。</p>'
    + '<p><b>怎么用</b>：上传或拖入矩阵，第一列是行名、第一行是样本名；'
    + '选去重方法，点「上传并去重」。结果表可直接下载 CSV。</p>'
    + '<p><b>该选哪种</b>：保守分析用<b>平均值</b>；'
    + '想让下游自己处理重复就用<b>. 符号唯一值</b>（行数不变，A1BG / A1BG.1 / A1BG.2）；'
    + '<b>最大值</b>会系统性抬高表达量，只在探针合并等明确场景用，'
    + '且必须在方法学里写明，否则审稿人会问「为什么同一基因的表达量比原始值高」。</p>'
    + '<p><b>合并顺序</b>：按行名首次出现的顺序输出，不打乱你的基因排序；'
    + '所以去重前后的行序可直接对照。</p>'
    + '<p><b>非数值列</b>：均值与最大值只作用于数值列；'
    + '同一 symbol 的注释列（如染色体）按首次出现保留，不会拼接。</p>'
    + '<p><b>方法学出处</b>：Ritchie ME et al. limma powers differential expression analyses. '
    + '<i>Nucleic Acids Res</i> 2015;43:e47（avereps 的均值合并口径）；'
    + 'Love MI et al. Moderated estimation of fold change and dispersion. '
    + '<i>Genome Biol</i> 2014;15:550（行名唯一性要求）。</p>'
    + '</div>');

  /* ---------------- 预览 ---------------- */
  const letter = (i) => {
    let s = '';
    i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  function renderGrid() {
    const el = view.querySelector('#sm-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:8px">还没有数据。点「示例数据」或把矩阵拖进来。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 5);
    const nRow = Math.min(t.length, 14);
    let h = '<div style="max-height:220px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>';
    for (let i = 0; i < nCol; i++) {
      h += '<th style="padding:2px 6px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'font-weight:600;color:#8b94a5">' + letter(i) + '</th>';
    }
    h += '</tr><tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>';
    for (let j = 0; j < nCol; j++) {
      h += '<td style="padding:2px 6px;border:1px solid #e6e9f0;background:#f5f7fb;'
        + 'font-weight:600;color:#3a4252">' + TK.esc(t[0][j]) + '</td>';
    }
    h += '</tr></thead><tbody>';
    for (let i = 1; i < nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>';
      for (let j = 0; j < nCol; j++) {
        h += '<td style="padding:2px 6px;border:1px solid #e6e9f0;color:#4a5262">'
          + TK.esc(t[i][j]) + '</td>';
      }
      h += '</tr>';
    }
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 ' + (nRow - 1) + ' 行 × 前 ' + nCol + ' 列。</div>';
  }

  /* ---------------- 去重 ---------------- */
  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    try {
      S.model = SM.parse(S.rows);
      S.res = SM.dedup(S.model, S.style.method);
      ui.setPlot(SM.tableHtml(S.res));
      const m = S.model, r = S.res;
      ui.setChips('<span class="chip">原始 <b>' + r.srcRows + '</b> 行</span>'
        + '<span class="chip ok">去重后 <b>' + r.rows.length + '</b> 行</span>'
        + '<span class="chip">合并组 <b>' + r.merged + '</b></span>'
        + '<span class="chip">样本 <b>' + (m.colsN - 1) + '</b></span>');
      const label = { max: '最大值', mean: '平均值', unique: '. 符号唯一值' }[r.method];
      ui.setStatus('去重方式：' + label + '；' + r.srcRows + ' 行 → ' + r.rows.length + ' 行'
        + (r.merged ? '，合并 ' + r.merged + ' 组同名行' : '，没有重复行名'));
      const el = view.querySelector('#sm-dmsg');
      if (el) {
        el.innerHTML = '<b>' + m.rowsN + '</b> 行 × <b>' + (m.colsN - 1) + '</b> 个样本，'
          + '其中 <b>' + m.dupRows + '</b> 行属于重复组（' + m.uniq + ' 个唯一行名）。';
      }
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function setTable(rows, label) {
    if (!rows || rows.length < 2) throw new Error('至少要 2 行（表头 + 数据）');
    S.rows = rows;
    const el = view.querySelector('#sm-name');
    if (el) el.value = label;
    renderGrid();
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/symbolmerge/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（102 行 × 9 样本）');
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      setTable(await XLSXRead(file), file.name);
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  view.querySelector('#sm-pick').addEventListener('click', () => view.querySelector('#sm-drop').click());
  view.querySelector('#sm-demo').addEventListener('click', loadDemo);
  view.querySelector('#sm-run').addEventListener('click', run);
  Tools.dropzone(view.querySelector('#sm-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  /* 结果存成平台数据集：任何工具页的「最近上传」都能直接挑，省掉下载再上传 */
  const saveBtn = document.getElementById('sm-save');
  if (saveBtn) {
    saveBtn.addEventListener('click', async () => {
      if (!S.res) { Tools.toast('先做一次去重', true); return; }
      saveBtn.disabled = true;
      try {
        const info = await Tools.saveDataset(SM.toCsv(S.res),
          'gene_symbol_dedup_' + Tools.stamp() + '.csv');
        Tools.toast('已存为数据集（' + info.rows + ' 行 × ' + info.columns.length + ' 列），可在其它卡片的「最近上传」里选到');
      } catch (e) {
        Tools.toast('保存失败：' + e.message, true);
      } finally { saveBtn.disabled = false; }
    });
  }

  const csvBtn = document.getElementById('sm-csv');
  if (csvBtn) {
    csvBtn.addEventListener('click', () => {
      if (!S.res) { Tools.toast('先做一次去重', true); return; }
      Tools.download(SM.toCsv(S.res), 'gene_symbol_dedup_' + Tools.stamp() + '.csv');
    });
  }
  const copyBtn = document.getElementById('sm-copy');
  if (copyBtn) {
    copyBtn.addEventListener('click', async () => {
      if (!S.res) { Tools.toast('先做一次去重', true); return; }
      const tsv = SM.toCsv(S.res).replace(/^\ufeff/, '').split('\n')
        .map((l) => l.split(',').join('\t')).join('\n');
      try { await navigator.clipboard.writeText(tsv); Tools.toast('已复制，可直接粘进 Excel'); }
      catch (e) { Tools.toast('浏览器拒绝了剪贴板权限', true); }
    });
  }

  ui.bind(S, (key) => { if (key && key.indexOf('style.') === 0) run(); });

  (async function init() {
    Tools.bindRecent(view.querySelector('#sm-recent'), (rows, name) => { try { setTable(rows, name); run(); } catch (e) { Tools.toast(e.message, true); } });
    renderGrid();
    await loadDemo();
  }());
};
