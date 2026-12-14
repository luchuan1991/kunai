/* GO/KEGG 富集 与 入血成分预测：两页共用超几何/规则的结果表写法。 */

/* ────────────────────────── GO / KEGG 富集 ────────────────────────── */
Pages.enrich = function (view) {
  setTitle('GO / KEGG 富集分析', '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / 富集分析', 'tools');
  const S = { kind: 'kegg', ready: false, res: null, busy: false };

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px">'
    + '    <div class="row" style="gap:8px"><b style="font-size:17px">GO / KEGG 富集分析</b>'
    + '      <span class="badge" style="background:#EAF1FF;color:#2F80ED">本地计算</span></div>'
    + '    <button class="btn sm ghost" id="en-back">← 返回分析工具</button>'
    + '  </div>'
    + '  <div class="sub" style="margin-top:10px;line-height:1.8">'
    + '    输入基因符号（每行一个或用逗号分隔），做<b>超几何检验 + Benjamini-Hochberg 校正</b>。'
    + '    背景基因集取注释库中出现过的全部人类基因（KEGG 约 9300 个、GO 约 1.9 万个），'
    + '    不是全基因组——用全基因组会把 p 值系统性压低。'
    + '  </div>'
    + '  <div class="row" style="gap:10px;margin-top:10px" id="en-status"></div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>基因列表</b><span class="sub" id="en-count">0 个</span></div>'
    + '  <textarea id="en-genes" class="am-ta" spellcheck="false" style="min-height:88px"'
    + '    placeholder="EGFR, PIK3CA, AKT1, MTOR&#10;或每行一个"></textarea>'
    + '  <div class="row" style="gap:10px;margin-top:8px">'
    + '    <div class="am-tabs" style="margin:0;border:0">'
    + '      <button class="am-tab on" data-k="kegg">KEGG<small>通路</small></button>'
    + '      <button class="am-tab" data-k="go">GO<small>BP/CC/MF</small></button>'
    + '    </div>'
    + '    <div style="flex:1"></div>'
    + '    <button class="btn" id="en-go" disabled>开始分析</button>'
    + '  </div>'
    + '</div>'
    + '<div id="en-result"></div>';

  // 请求跑完时用户可能已切走，此时 #en-genes 等已不在文档里；
  // 不判空就是 null.value / null.textContent，整页脚本崩掉（与入血页同一类问题）。
  const parseGenes = () => {
    const el = $('#en-genes');
    if (!el) return [];
    return (el.value || '')
      .split(/[\s,;，；、\t]+/).map((x) => x.trim()).filter(Boolean)
      .filter((v, i, a) => a.indexOf(v) === i);
  };

  const sync = () => {
    const cnt = $('#en-count');
    const go = $('#en-go');
    if (!cnt || !go) return;
    const n = parseGenes().length;
    cnt.textContent = n + ' 个';
    go.disabled = n < 2 || n > 2000 || !S.ready || S.busy;
    cnt.style.color = n > 2000 ? '#E5484D' : '';
  };

  analysisExample('en', 'enrich', (data) => setAnalysisInput('en-genes', data.genes.join('\n')));
  let manifest = null;
  view.querySelectorAll('.am-tab').forEach((b) => {
    b.onclick = () => {
      if (S.busy) return;
      S.kind = b.dataset.k;
      $('#en-result').replaceChildren();
      if (manifest) paintStatus(manifest);
      view.querySelectorAll('.am-tab').forEach((x) => x.classList.toggle('on', x === b));
    };
  });
  $('#en-genes').addEventListener('input', sync);
  $('#en-back').onclick = () => { location.hash = '#/market?sec=analysis'; };

  const paintStatus = (m) => {
    if (!$('#en-status')) return;
    manifest = m;
    const st = m.status || {};
    S.ready = S.kind === 'kegg' ? st.kegg : (st.go && st.parsed);
    const ok = S.ready;
    $('#en-status').innerHTML = ok
      ? '<span class="sub">注释库已就绪' + (st.parsed ? '（已解析缓存）' : '') + '</span>'
      : '<span class="sub">注释库未就绪：需要下载 KEGG 三份注释 + GO 注释 11 MB + 本体 31 MB + HGNC 17 MB</span>'
        + '<button class="btn sm" id="en-init">初始化注释库</button>';
    const btn = $('#en-init');
    if (btn) btn.onclick = async () => {
      btn.disabled = true; btn.textContent = '下载中…（1–3 分钟）';
      try {
        const r = await api('/api/tools/enrich/init', { method: 'POST' });
        toast('注释库就绪');
        paintStatus(r); sync();
      } catch (e) { toast(e.message, true); btn.disabled = false; btn.textContent = '重试'; }
    };
    sync();
  };

  const fmt = (v) => (v === null || v === undefined ? '—'
    : (typeof v === 'number' ? (v < 0.001 ? v.toExponential(2) : v.toFixed(4)) : String(v)));

  const figsBlock = (r) => {
    const f = r.figures || {};
    const items = [
      ['bar', '图 A 富集条形图（颜色 = −log10 FDR）'],
      ['dot', '图 B 气泡图（x = GeneRatio，点大小 = 命中基因数，颜色 = −log10 FDR）'],
      ['net', '图 C 基因-条目网络（前 8 个条目的命中基因）'],
      ['emap', '图 D 通路-通路相似网络（共享基因 Jaccard ≥ 0.08）'],
    ].filter(([k]) => f[k]);
    if (!items.length) return '';
    return '<div class="en-figs">' + items.map(([k, t]) => '<div class="en-fig">'
      + '<div class="en-fig-h">' + t + '</div>'
      + '<img src="' + esc(f[k]) + '" alt="' + k + '"></div>').join('') + '</div>';
  };

  const paintResult = (r) => {
    if (!$('#en-result')) return;      // 页面已切走
    const rows = r.rows || [];
    const goMode = r.kind === 'go';
    const groups = goMode
      ? ['biological_process', 'cellular_component', 'molecular_function']
        .filter((ns) => (r.by_namespace || {})[ns])
      : [null];

    const table = (list, nsLabel) => ''
      + (nsLabel ? '<div class="en-ns">' + esc(nsLabel) + '</div>' : '')
      + '<div class="am-wrap" style="margin-bottom:10px"><table class="am-tab-tbl"><thead><tr>'
      + '<th><b>term</b><small>条目</small></th><th><b>overlap</b><small>命中/条目大小</small></th>'
      + '<th><b>GeneRatio</b></th><th><b>BgRatio</b></th>'
      + '<th><b>RichFactor</b></th><th><b>Fold</b><small>富集倍数</small></th>'
      + '<th><b>p</b><small>超几何</small></th><th><b>FDR</b><small>BH</small></th>'
      + '<th><b>genes</b><small>命中基因</small></th></tr></thead><tbody>'
      + list.slice(0, 40).map((x) => '<tr>'
        + '<td class="am-sticky" style="max-width:340px"><a href="'
        + (goMode ? 'https://www.ebi.ac.uk/QuickGO/term/' + esc(x.id)
          : 'https://www.kegg.jp/pathway/' + esc(x.id.replace('hsa', 'hsa')))
        + '" target="_blank" rel="noopener noreferrer">' + esc(x.term) + '</a>'
        + '<small style="display:block;color:#a9b2bf">' + esc(x.id) + '</small></td>'
        + '<td>' + x.overlap + ' / ' + x.term_size + '</td>'
        + '<td>' + esc(x.gene_ratio || '—') + '</td>'
        + '<td style="color:#94a3b8">' + esc(x.bg_ratio || '—') + '</td>'
        + '<td>' + (x.rich_factor === undefined ? '—' : x.rich_factor) + '</td>'
        + '<td><b>' + (x.fold_enrichment === undefined ? '—' : x.fold_enrichment) + '</b></td>'
        + '<td>' + fmt(x.p) + '</td>'
        + '<td>' + (x.fdr <= 0 ? '≈0'
          : (x.fdr < 0.001 ? x.fdr.toExponential(2) : x.fdr.toFixed(3))) + '</td>'
        + '<td style="max-width:300px;white-space:normal;color:#64748b;font-size:11.5px">'
        + esc((x.genes || []).slice(0, 10).join(', ')) + '</td></tr>').join('')
      + '</tbody></table></div>';

    $('#en-result').innerHTML = ''
      + '<div class="card tight" style="margin-top:4px">'
      + '  <div class="row spread" style="margin-bottom:8px">'
      + '    <b>富集结果 <span class="sub">输入 ' + r.n_input + ' 个 · 映射 ' + r.n_mapped
      + ' 个 · BH 校正条目 ' + (rows[0]?.n_tested ?? '—')
      + ' · 命中至少 2 个基因的条目 ' + r.n_terms + ' · 背景 ' + r.universe + '</span></b>'
      + '    <button class="btn sm ghost" id="en-csv">下载 CSV</button></div>'
      + (r.n_mapped < r.n_input * 0.5
        ? '<div class="am-warn">只有 ' + r.n_mapped + ' / ' + r.n_input
          + ' 个基因能映射到注释库，请确认符号写法（需为人类 HGNC symbol，如 EGFR 而非 egfr）</div>' : '')
      + figsBlock(r)
      + groups.map((ns) => table(ns ? (r.by_namespace[ns] || []) : rows, ns)).join('')
      + '  <div class="am-src">检验：超几何右尾 scipy.stats.hypergeom.sf(k-1, M, n, N)；'
      + '校正：Benjamini-Hochberg。GO 注释含 IEA（电子推断）证据，做机制结论时应只看实验证据条目。'
      + (r.built ? ' 注释库构建于 ' + esc(r.built) + '。' : '') + '</div>'
      + '</div>';

    $('#en-csv').onclick = () => {
      const base = ['id', 'term', 'overlap', 'term_size', 'gene_ratio', 'bg_ratio',
        'rich_factor', 'fold_enrichment', 'p', 'fdr', 'genes'];
      const cols = goMode ? ['namespace'].concat(base) : base;
      const all = goMode ? Object.values(r.by_namespace).flat() : (r.all_rows || rows);
      const lines = [cols.join(',')];
      all.forEach((x) => lines.push(cols.map((c) => {
        const v = (c === 'genes' ? (x.genes || []).join(';') : x[c]);
        const s = String(v === undefined || v === null ? '' : v).replace(/"/g, '""');
        return /[,"\n]/.test(s) ? '"' + s + '"' : s;
      }).join(',')));
      const blob = new Blob(['\uFEFF' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = (goMode ? 'GO' : 'KEGG') + '富集_' + new Date().toISOString().slice(0, 10) + '.csv';
      a.click(); URL.revokeObjectURL(a.href);
    };
  };

  $('#en-go').onclick = async () => {
    const genes = parseGenes();
    if (genes.length < 2) { toast('至少两个基因', true); return; }
    S.busy = true;
    const b = $('#en-go');
    if (b) { b.textContent = '计算中…'; b.disabled = true; }
    try {
      const r = await api('/api/tools/enrich', {
        method: 'POST', body: JSON.stringify({ genes, kind: S.kind, max_terms: 120 }),
      });
      S.res = r; paintResult(r);
      const box = $('#en-result');
      if (box && box.scrollIntoView) box.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (e) { toast(e.message, true); }
    finally {
      S.busy = false;
      if (b) b.textContent = '开始分析';
      sync();
    }
  };

  api('/api/tools/enrich/fields').then(paintStatus).catch((e) => toast(e.message, true));
};
