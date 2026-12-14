/* 基因ID转换页面（数据作图 → 数据预处理）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 参数 / 说明」。
 * 产出不是图而是一张注释表，所以顶部导出区换成「下载结果 CSV / 复制」，
 * 画布区直接放表格（setPlot 支持任意 HTML）。
 */
Pages.tool_geneid = function (view, it) {
  const S = {
    rows: null, parsed: null, res: null, busy: false,
    style: { type: 'ENSEMBL', species: 'homo_sapiens', online: false },
  };

  const ui = TK.shell(view, {
    title: it.name || '基因ID转换',
    sub: 'ENSEMBL / ENTREZID / SYMBOL 互转，回填坐标、生物类型与描述',
  });

  /* 这张卡片不出图，把四个矢量导出换成表格导出 */
  const acts = document.getElementById('tk-actions');
  if (acts) {
    acts.innerHTML = '<button class="btn sm primary" id="gi-save">存为数据集</button>'
      + '<button class="btn sm" id="gi-csv">下载结果 CSV</button>'
      + '<button class="btn sm" id="gi-copy">复制表格</button>';
  }

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="gi-name">文件名</label>'
    + '<input id="gi-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="gi-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="gi-demo" style="flex:0 0 auto">示例数据</button></div>'
    + '<div class="tk-field"><label for="gi-recent">最近上传</label>'
    + '<select id="gi-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="gi-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">只要一列 ID，第一行是列名</span></div>'
    + '<div id="gi-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="gi-dmsg">第一列必须是 ID，且包含列名。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="gi-run">上传并转换</button></div>');

  /* ---------------- 页签 2：参数 ---------------- */
  ui.pane('参数',
    TK.field({ key: 'style.species', label: '物种', type: 'select',
      options: GD.SPECIES.map((p) => ({ v: p[0], t: p[1] })),
      tip: '内置注释库只有人源。选其他物种时请保持「联网补全」开启，否则会整列未匹配。' },
      S.style.species)
    + TK.field({ key: 'style.type', label: 'ID 类型', type: 'select',
      options: GD.TYPES.map((p) => ({ v: p[0], t: p[1] })),
      tip: '输入列里装的是哪种 ID。选错类型会全部未匹配——先看列名叫 ENSG 还是数字还是基因名。' },
      S.style.type)
    + TK.field({ key: 'style.online', label: '联网补全注释', type: 'switch',
      tip: '本地库没有的 ID 会实时请求 Ensembl REST / MyGene。医院内网打不开外网时会自动降级为本地库，不报错。' },
      S.style.online)
    + '<div class="tk-sec"><b>内置库</b>'
    + '<div class="tk-hint" style="margin-top:4px">内置 ' + GD.GENES.length + ' 条人源注释。'
    + '示例包含 35 个 ID，其中 1 个用于演示未匹配情况。需要补全时可手动开启联网。</div></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>为什么需要它</b>：芯片、转录组、单细胞、富集分析给出的基因 ID 常常不是基因名。'
    + 'ENSEMBL（ENSG…）、ENTREZ（数字）、SYMBOL（A2M）三套体系在不同工具间来回换，'
    + '手工查表既慢又容易错行。</p>'
    + '<p><b>怎么用</b>：一列表，第一行是列名，第一列是 ID。选对「ID 类型」和「物种」，'
    + '点「上传并转换」。结果给出 Ensembl ID、Symbol、Entrez ID、染色体、起止坐标、'
    + '链方向、Biotype、Description 八列，可直接下载 CSV 接回矩阵。</p>'
    + '<p><b>未匹配怎么办</b>：三种常见原因——① ID 在当前 Ensembl 版本已退役（示例里 '
    + '<code>ENSG00000121411</code> 就是，全版本查不到）；② 物种选错；'
    + '③ ID 类型选错。逐条核对比反复重跑省时间。</p>'
    + '<p><b>一个必须知道的坑</b>：同一个 Symbol 可能对应多个 Ensembl ID（单倍型、'
    + 'patch contig 上的重复注释，示例里 ABCF1 就有 6 条）。用 SYMBOL 反查时本工具只取'
    + '主染色体那条；如果你在做表达矩阵取行名，请保持 ENSEMBL 正向转换，'
    + '否则会把重复注释带进矩阵。</p>'
    + '<p><b>数据来源</b>：内置注释抓自 Ensembl REST（GRCh38）与 MyGene 的 EntrezGene 映射；'
    + '在线部分直接由浏览器请求上述接口，不上传你的 ID 到本平台服务器。</p>'
    + '<p><b>方法学出处</b>：Yates AD et al. Ensembl 2020. <i>Nucleic Acids Res</i> 2020;48:D682–8；'
    + 'Wu C et al. BioGPS and MyGene.info. <i>Nucleic Acids Res</i> 2013;41:W225–31。</p>'
    + '</div>');

  /* ---------------- 预览网格（只显示第一列） ---------------- */
  function renderGrid() {
    const el = view.querySelector('#gi-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:8px">还没有数据。点「示例数据」或把表拖进来。</div>';
      return;
    }
    const n = Math.min(t.length, 14);
    let h = '<div style="max-height:220px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace;width:100%">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + '<th style="padding:2px 6px;background:#eef1f7;border:1px solid #e6e9f0;font-weight:600;'
      + 'color:#8b94a5">A</th></tr>'
      + '<tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + '<td style="padding:2px 6px;border:1px solid #e6e9f0;background:#f5f7fb;font-weight:600;'
      + 'color:#3a4252">' + TK.esc(t[0] && t[0][0]) + '</td></tr></thead><tbody>';
    for (let i = 1; i < n; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th><td style="padding:2px 6px;border:1px solid #e6e9f0;color:#4a5262">'
        + TK.esc(t[i] && t[i][0]) + '</td></tr>';
    }
    el.innerHTML = h + '</tbody></table></div>'
      + '<div class="tk-hint" style="margin-top:4px">只预览前 ' + (n - 1) + ' 行 × 第 1 列。</div>';
  }

  /* ---------------- 转换 ---------------- */
  const grid = view.querySelector('#gi-grid');
  let seq = 0;
  async function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    const my = ++seq;
    try {
      S.parsed = GD.parse(S.rows, S.style.type);
      ui.setStatus('转换中…');
      ui.setChips('<span class="chip">输入 <b>' + S.parsed.n + '</b></span>');
      const result = await GD.convert(S.parsed, S.style);
      if (my !== seq) return;                       /* 期间又换了参数，丢掉这次结果 */
      if (!view.contains(grid)) return;
      S.res = result;
      ui.setPlot(GD.tableHtml(S.res));
      const r = S.res;
      ui.setChips('<span class="chip ok">输入 <b>' + r.n + '</b></span>'
        + '<span class="chip ok">匹配 <b>' + r.matched + '</b></span>'
        + (r.failed ? '<span class="chip">未匹配 <b>' + r.failed + '</b></span>' : '')
        + (r.onlineHit ? '<span class="chip">在线补全 <b>' + r.onlineHit + '</b></span>' : ''));
      const extra = [];
      if (r.onlineErr) extra.push('联网补全失败（' + r.onlineErr + '），仅用本地库');
      if (!r.onlineHit && r.failed && r.type === 'ENSEMBL' && r.species !== 'homo_sapiens') {
        extra.push('当前物种没有内置注释，请开启联网补全');
      }
      ui.setStatus('匹配 ' + r.matched + ' / ' + r.n + (r.failed ? '，' + r.failed + ' 条未匹配' : '')
        + '；类型 ' + r.type + '，物种 ' + r.species
        + (extra.length ? '；' + extra.join('；') : ''));
      const el = view.querySelector('#gi-dmsg');
      if (el) el.innerHTML = '<b>' + r.n + '</b> 个 ID，匹配 <b>' + r.matched + '</b>，'
        + '未匹配 <b>' + r.failed + '</b>' + (r.onlineHit ? '，在线补全 ' + r.onlineHit : '') + '。';
    } catch (err) {
      if (my !== seq || !grid.isConnected) return;
      console.error(err);
      ui.setStatus('');
      ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">转换失败：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 2) throw new Error('至少要 2 行（表头 + 1 个 ID）');
    S.rows = rows;
    const nameEl = view.querySelector('#gi-name');
    if (nameEl) nameEl.value = label;
    renderGrid();
  }

  async function loadDemo() {
    try {
      const request = seq;
      const response = await fetch('/static/tools/geneid/demo1.csv', { cache: 'no-store' });
      if (!response.ok) throw new Error('示例加载失败');
      const txt = await response.text();
      if (request !== seq || !grid.isConnected) return;
      setTable(Tools.parseCsv(txt), '示例数据（35 个 ENSG）');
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
  view.querySelector('#gi-pick').addEventListener('click', () => view.querySelector('#gi-drop').click());
  view.querySelector('#gi-demo').addEventListener('click', loadDemo);
  view.querySelector('#gi-run').addEventListener('click', run);
  Tools.dropzone(view.querySelector('#gi-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  const saveBtn = document.getElementById('gi-save');
  if (saveBtn) {
    saveBtn.addEventListener('click', async () => {
      if (!S.res) { Tools.toast('先做一次转换', true); return; }
      saveBtn.disabled = true;
      try {
        const info = await Tools.saveDataset(GD.toCsv(S.res), 'gene_id_convert_' + Tools.stamp() + '.csv');
        Tools.toast('已存为数据集（' + info.rows + ' 行），可在其它卡片的「最近上传」里选到');
      } catch (e) {
        Tools.toast('保存失败：' + e.message, true);
      } finally { saveBtn.disabled = false; }
    });
  }

  const csvBtn = document.getElementById('gi-csv');
  if (csvBtn) {
    csvBtn.addEventListener('click', () => {
      if (!S.res) { Tools.toast('先做一次转换', true); return; }
      Tools.download(GD.toCsv(S.res), 'gene_id_convert_' + Tools.stamp() + '.csv');
    });
  }
  const copyBtn = document.getElementById('gi-copy');
  if (copyBtn) {
    copyBtn.addEventListener('click', async () => {
      if (!S.res) { Tools.toast('先做一次转换', true); return; }
      const tsv = GD.toCsv(S.res).replace(/^\ufeff/, '').split('\n')
        .map((l) => l.split(',').join('\t')).join('\n');
      try { await navigator.clipboard.writeText(tsv); Tools.toast('已复制，可直接粘进 Excel'); }
      catch (e) { Tools.toast('浏览器拒绝了剪贴板权限', true); }
    });
  }

  /* 换类型/物种要立刻重算：换 ID 类型后旧结果整片失效，留着只会误导 */
  ui.bind(S, (key) => {
    if (key && key.indexOf('style.') === 0) run();
  });

  (async function init() {
    Tools.bindRecent(view.querySelector('#gi-recent'), (rows, name) => { try { setTable(rows, name); run(); } catch (e) { Tools.toast(e.message, true); } });
    renderGrid();
    await loadDemo();
  }());
};
