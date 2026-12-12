/* KSEA 激酶底物富集（页面版）：磷酸化位点表 → 激酶活性推断 + 可编辑条形图
 *
 * 统计在后端（/api/ksea/scores，口径对齐 KSEAapp::KSEA.Scores），
 * 本文件负责：数据录入与解析、参数下发、SVG 排版、结果表与导出。
 */
Pages.tool_ksea = function (view, it) {
  const S = {
    raw: '', rows: [], res: null, info: null,
    params: { database: 'PSP+NK', networkinCutoff: 2, minSubstrates: 5, pCutoff: 0.05 },
    style: Object.assign({}, KS.DEFAULT_STYLE, { title: '', width: 760, height: 640 }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '激酶-底物集合打分，推断上游激酶活性（PhosphoSitePlus + NetworKIN）',
  });

  ui.pane('数据',
    '<div class="tk-drop" id="ks-drop">拖入 CSV / XLSX / TXT（6 列：Protein, Gene, Peptide, Residue.Both, p, FC）</div>'
    + '<textarea class="tk-input tk-area" id="ks-text" spellcheck="false" style="height:150px" '
    + 'placeholder="Protein\tGene\tPeptide\tResidue.Both\tp\tFC&#10;A1L390\tPLEKHG3\tIWEGMESSGGSPGK\tS827\t0.00166\t0.534"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="ks-run">跑 KSEA</button>'
    + '<button class="btn sm" id="ks-demo">示例数据</button>'
    + '<button class="btn sm" id="ks-scores">导出打分表</button>'
    + '<button class="btn sm" id="ks-links">导出连接表</button></div>'
    + '<div class="tk-table" id="ks-table"></div>'
    + '<div class="tk-hint">表格只显示前 30 个激酶；完整结果在导出 CSV 里。</div>');

  ui.pane('参数',
    '<div class="tk-field"><label>数据库</label><select class="tk-input" id="ks-db">'
    + '<option value="PSP+NK">PhosphoSitePlus + NetworKIN</option>'
    + '<option value="PSP">PhosphoSitePlus（仅实验证据）</option></select></div>'
    + TK.field({ key: 'params.networkinCutoff', label: 'NetworKIN 阈值', type: 'number', num: true, min: 0, step: 0.5 }, S.params.networkinCutoff)
    + TK.field({ key: 'params.pCutoff', label: 'p 值阈值', type: 'number', num: true, min: 0, max: 1, step: 0.01 }, S.params.pCutoff)
    + TK.field({ key: 'params.minSubstrates', label: '激酶最小底物数', type: 'number', num: true, min: 1, step: 1 }, S.params.minSubstrates)
    + TK.field({ key: 'style.topN', label: '显示 top 数量', type: 'number', num: true, min: 2, max: 80, step: 2 }, S.style.topN)
    + '<div class="tk-note">NetworKIN 阈值只作用于预测条目，实验证据（PSP）不受影响。'
    + '调高阈值会减少底物、使 m 变小、z 值收缩——结论方向通常不变，但名次会动，写文章时要把阈值一并报出来。</div>');

  ui.pane('样式',
    '<div class="tk-grid2">'
    + TK.field({ key: 'style.posColor', label: '正富集', type: 'color' }, S.style.posColor)
    + TK.field({ key: 'style.negColor', label: '负富集', type: 'color' }, S.style.negColor)
    + '</div>'
    + TK.field({ key: 'style.xMetric', label: 'X 轴指标', type: 'select',
      options: [{ v: 'z', t: 'z-score' }, { v: 'enrich', t: 'Enrichment' }, { v: 'ms', t: '底物集均值 mS' }] }, S.style.xMetric)
    + TK.field({ key: 'style.colorBy', label: '着色方式', type: 'select',
      options: [{ v: 'z', t: '按 z 值渐变' }, { v: 'p', t: '按显著性' }, { v: 'sign', t: '仅正负两色' }] }, S.style.colorBy)
    + TK.field({ key: 'style.balance', label: '正负各半', type: 'switch' }, S.style.balance)
    + TK.field({ key: 'style.barHeight', label: '条宽占比', type: 'range', min: 0.3, max: 1, step: 0.02 }, S.style.barHeight)
    + TK.field({ key: 'style.labelSize', label: '激酶名字号', type: 'range', min: 7, max: 18, step: 1 }, S.style.labelSize)
    + TK.field({ key: 'style.axisSize', label: '坐标字号', type: 'range', min: 7, max: 18, step: 1 }, S.style.axisSize)
    + TK.field({ key: 'style.showStar', label: '标记显著 *', type: 'switch' }, S.style.showStar)
    + TK.field({ key: 'style.showValue', label: '条末标数值', type: 'switch' }, S.style.showValue)
    + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
    + TK.field({ key: 'style.zeroLine', label: '零线', type: 'switch' }, S.style.zeroLine)
    + TK.field({ key: 'style.title', label: '标题', type: 'text' }, S.style.title)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 460 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>算的是什么</b>：把每个磷酸化位点的 log2 倍数变化按"哪些激酶可能磷酸化它"分组，'
    + '某激酶的底物整体偏高说明该激酶活性可能升高（z &gt; 0），整体偏低说明受抑制（z &lt; 0）。</p>'
    + '<p><b>公式</b>：mS = 底物位点 log2FC 均值；m = 底物位点数；'
    + 'z = (mS − μ)·√m / σ；p = Φ(−|z|)；FDR 用 BH。μ、σ 取自全部输入位点。</p>'
    + '<p><b>三条限制</b>：① 只说明"底物被磷酸化得多"，不等于激酶蛋白量或直接活性；'
    + '② 底物库是 2016 年快照，新位点会漏检；③ m 小的激酶 z 值不稳定，m &lt; 5 建议只看趋势。</p>'
    + '<p><b>引用</b>：KSEA 方法学见 Casado P, et al. Sci Signal 2013, 6(268): rs6（PMID 23532336）。</p>'
    + '</div>');

  /* ------------------------------ 解析输入 ------------------------------ */
  const HEAD = { protein: /^protein/i, gene: /^gene/i, peptide: /^peptide/i, site: /^(residue|site)/i, p: /^p$/i, fc: /^fc|fold/i };

  /* 按分隔符切一行，尊重双引号（肽段里偶尔带逗号），分号一律保留给后端拆位点 */
  function splitLine(line, delim) {
    const out = [];
    let cur = '', q = false;
    for (let i = 0; i < line.length; i++) {
      const ch = line[i];
      if (q) {
        if (ch === '"' && line[i + 1] === '"') { cur += '"'; i++; }
        else if (ch === '"') q = false;
        else cur += ch;
      } else if (ch === '"') q = true;
      else if (ch === delim) { out.push(cur); cur = ''; }
      else cur += ch;
    }
    out.push(cur);
    return out.map((s) => s.trim());
  }

  function parseText(text) {
    const lines = String(text || '').replace(/^\ufeff/, '').split(/\r?\n/).filter((l) => l.trim());
    if (!lines.length) return [];
    const delim = lines[0].indexOf('\t') >= 0 ? '\t' : ',';
    let start = 0;
    const first = splitLine(lines[0], delim);
    if (HEAD.gene.test(first[1] || '') || HEAD.fc.test(first[5] || '')) start = 1;
    const out = [];
    for (let i = start; i < lines.length; i++) {
      const c = splitLine(lines[i], delim);
      if (c.length < 5) continue;
      const pv = Number(c[4]);
      const fc = Number(c[5]);
      if (!c[1] || !c[3] || !isFinite(fc)) continue;
      out.push({ protein: c[0] || '', gene: c[1], peptide: c[2] || '', site: c[3], p: isFinite(pv) ? pv : null, fc });
    }
    return out;
  }

  /* ------------------------------ 出图 ------------------------------ */
  function paint() {
    if (!S.res) return;
    ui.setPlot(KS.render(S.res, S.style));
    const m = S.res.meta;
    const shown = KS.pick(S.res.scores || [], Object.assign({}, S.style, { minSubstrates: m.minSubstrates })).length;
    ui.setChips('<span class="chip ' + (S.info && S.info.ready ? 'ok' : 'warn') + '">底物库 <b>'
      + (S.info && S.info.ready ? S.info.kinases + ' 激酶 / ' + S.info.sites + ' 位点' : '未就绪') + '</b></span>'
      + '<span class="chip">匹配位点 <b>' + m.nMatchedSites + '</b>/' + m.nSites
      + '（' + (m.matchRate * 100).toFixed(0) + '%）</span>'
      + '<span class="chip">激酶 <b>' + m.nKinasesKept + '</b>/' + m.nKinases + '</span>'
      + '<span class="chip">画 <b>' + shown + '</b> 条</span>');
    const sig = (S.res.scores || []).filter((s) => s.significant && s.m >= m.minSubstrates).length;
    ui.setStatus('平均 log2FC ' + m.meanLog2FC.toFixed(2) + '，sd ' + m.sdLog2FC.toFixed(2)
      + '；p < ' + m.pCutoff + ' 且 m ≥ ' + m.minSubstrates + ' 的激酶 ' + sig + ' 个');

    const tbl = view.querySelector('#ks-table');
    if (tbl) {
      const rows = (S.res.scores || []).filter((s) => s.m >= m.minSubstrates).slice(0, 30);
      tbl.innerHTML = '<table><thead><tr><th>激酶</th><th>m</th><th>mS</th><th>z</th><th>p</th><th>FDR</th></tr></thead><tbody>'
        + rows.map((s) => '<tr><td>' + TK.esc(s.kinase) + '</td><td>' + s.m + '</td><td>' + s.mS.toFixed(2)
          + '</td><td>' + s.z.toFixed(2) + '</td><td>' + KS.fmtP(s.p) + '</td><td>' + KS.fmtP(s.fdr) + '</td></tr>').join('')
        + '</tbody></table>';
    }
  }

  async function run() {
    const rows = S.rows.length ? S.rows : parseText(view.querySelector('#ks-text').value);
    if (!rows.length) { Tools.toast('先粘贴或上传磷酸化位点表', true); return; }
    ui.setStatus('计算中…');
    try {
      const res = await fetch('/api/ksea/scores', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(Object.assign({ rows: rows.slice(0, 20000) }, S.params)),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || ('HTTP ' + res.status));
      S.res = data;
      paint();
      if (data.meta.matchRate < 0.3) {
        Tools.toast('只有 ' + (data.meta.matchRate * 100).toFixed(0) + '% 位点匹配到底物库，结论可靠性有限', true);
      }
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      Tools.toast('KSEA 失败：' + err.message, true);
    }
  }

  ui.bind(S, (path) => { if (path.indexOf('params.') === 0) run(); else paint(); });

  view.querySelector('#ks-db').addEventListener('change', (e) => {
    S.params.database = e.target.value;
    run();
  });
  view.querySelector('#ks-run').addEventListener('click', () => { S.rows = []; run(); });
  view.querySelector('#ks-demo').addEventListener('click', loadDemo);
  view.querySelector('#ks-scores').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(KS.scoresCsv(S.res), 'KSEA_kinase_scores_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#ks-links').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(KS.linksCsv(S.res), 'KSEA_kinase_substrate_links_' + Tools.stamp() + '.csv');
  });

  Tools.dropzone(view.querySelector('#ks-drop'), '.csv,.tsv,.txt,.xlsx', async (file) => {
    try {
      const rows = await XLSXRead(file);
      const lines = rows.filter((r) => r.length >= 5 && r[1]).map((r) => r.slice(0, 6).join('\t'));
      view.querySelector('#ks-text').value = lines.join('\n');
      S.rows = [];
      run();
      Tools.toast('已载入 ' + lines.length + ' 行');
    } catch (err) { Tools.toast('读取失败：' + err.message, true); }
  });

  ui.onExport(() => 'KSEA_enrichment_' + Tools.stamp());

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/ksea/demo.csv', { cache: 'no-store' })).text();
      const lines = txt.replace(/^\ufeff/, '').split(/\r?\n/).filter((l) => l.trim());
      view.querySelector('#ks-text').value = lines.join('\n');
      S.rows = [];
      run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  (async function init() {
    try {
      S.info = await (await fetch('/api/ksea/info')).json();
      if (!S.info.ready) {
        ui.setPlot('<div class="tk-note" style="margin:24px">底物库未就绪：'
          + '<code>webapp/app/data/ksea_ks_substrate.csv.gz</code> 缺失</div>');
        return;
      }
      await loadDemo();
    } catch (err) {
      console.error(err);
      ui.setStatus('后端未连接，取不到 /api/ksea/info');
    }
  })();
};
