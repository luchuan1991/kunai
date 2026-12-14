/* 虚拟敲除：偏相关网络 + 删点重构 + 网络位移检验（scTenifoldKnk 思路，未做张量分解）。
 *
 * 六张图对应面板：气泡、调控网络、前 20 位移柱状、位移-表达、Z-p、火山。
 * 结论只说明「网络结构因该基因被移除而重排多少」，不等于实验敲除的表达变化。
 */
Pages.vko = function (view) {
  setTitle('虚拟敲除', '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / 虚拟敲除', 'tools');

  const S = { res: null, busy: false, man: null };

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px">'
    + '    <div class="row" style="gap:8px"><b style="font-size:17px">虚拟敲除</b>'
    + '      <span class="badge" style="background:#EAF1FF;color:#2F80ED">偏相关网络 · 本地计算</span></div>'
    + '    <button class="btn sm ghost" id="vk-back">← 返回分析工具</button>'
    + '  </div>'
    + '  <div class="sub" style="margin-top:10px;line-height:1.8">'
    + '    选一个样本与一个待敲除基因：先用高变基因建偏相关网络，把该基因从网络中删掉后重建，'
    + '比较每个基因的连接模式位移，给出距离、Z、FC、p 与 BH 校正后的 p-adj。'
    + '  </div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <b>选择组织或样本</b>'
    + '  <div class="sub">本机只有内置 10x 数据，按样本组织（不是按器官）。</div>'
    + '  <select class="dt-in" id="vk-sample" style="max-width:320px;height:36px;margin-top:8px"></select>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>待敲除基因</b><span class="sub" id="vk-hint">单基因，字母与数字</span></div>'
    + '  <input id="vk-gene" class="dz-input" maxlength="32" placeholder="例如：TP53 / STAT1 / CD79A"'
    + '    style="margin-top:8px">'
    + '  <div class="row" style="gap:10px;margin-top:10px;flex-wrap:wrap">'
    + '    <span class="sub">高变基因数</span><input id="vk-genes" class="cs-num" value="300">'
    + '    <span class="sub">细胞数</span><input id="vk-cells" class="cs-num" value="500">'
    + '    <div style="flex:1"></div>'
    + '    <button class="btn" id="vk-go" disabled>立即开始</button>'
    + '  </div>'
    + '</div>'
    + '<div id="vk-result"></div>';

  $('#vk-back').onclick = () => { location.hash = '#/market?sec=analysis'; };
  const sync = () => {
    const g = ($('#vk-gene').value || '').trim();
    $('#vk-go').disabled = !/^[A-Za-z0-9\-.]{2,20}$/.test(g) || S.busy;
  };
  $('#vk-gene').addEventListener('input', sync);

  const fmtP = (v) => (v <= 0 ? '≈0' : (v < 1e-3 ? Number(v).toExponential(2) : Number(v).toFixed(4)));

  const paint = (r) => {
    const f = r.figures || {};
    const fig = (k, t) => (f[k] ? '<div class="en-fig"><div class="en-fig-h">' + t + '</div>'
      + '<img src="' + esc(f[k]) + '" alt="' + k + '"></div>' : '');
    const rows = r.rows.slice(0, 60).map((x) => '<tr>'
      + '<td class="am-sticky"><b>' + esc(x.gene) + '</b></td>'
      + '<td>' + x.distance + '</td><td>' + x.z + '</td><td>' + x.fc + '</td>'
      + '<td>' + fmtP(x.p) + '</td><td>' + fmtP(x.padj) + '</td>'
      + '<td>' + (x.pathway_score === null || x.pathway_score === undefined ? '—'
        : x.pathway_score) + '</td></tr>').join('');

    $('#vk-result').innerHTML = ''
      + '<div class="card tight" style="margin-top:12px">'
      + '  <div class="cs-kpi" style="grid-template-columns:repeat(4,1fr)">'
      + [['敲除基因', r.gene], ['基因数', r.n_genes], ['细胞数', r.n_cells],
        ['显著（p-adj<0.05）', r.n_sig], ['覆盖通路', r.n_pathways || 0]]
        .map((x) => '<div class="cs-k"><b>' + x[1] + '</b><span>' + x[0] + '</span></div>').join('')
      + '  </div>'
      + '  <div class="sub">样本 ' + esc(r.sample) + ' · 数据 ' + esc(r.title)
      + ' · 用时 ' + r.seconds + 's</div>'
      + '<div class="en-figs">'
      + fig('bubble', '图 1 扰动基因气泡图（x=网络位移，y=−log10 p，大小=平均表达，颜色=FC）')
      + fig('net', '图 2 敲除后的调控网络（中心为敲除基因，外圈为位移最大的 6 个基因）')
      + fig('top20', '图 3 前 20 个位移最大的基因')
      + fig('expr', '图 4 位移与平均表达的关系')
      + fig('zvp', '图 5 Z-score 与 −log10(p)')
      + fig('volcano', '图 6 火山图（log2FC × −log10 p）')
      + '</div>'
      + '  <div class="am-wrap" style="max-height:40vh"><table class="am-tab-tbl"><thead><tr>'
      + '<th><b>gene</b></th><th><b>distance</b></th><th><b>Z</b></th><th><b>FC</b></th>'
      + '<th><b>p-value</b></th><th><b>p-adj</b></th>'
      + '<th><b>pathway_score</b><small>通路下游</small></th></tr></thead><tbody>' + rows + '</tbody>'
      + '</table></div>'
      + '  <div class="sub" style="margin-top:6px">只列前 60 行，完整结果请下载 CSV。</div>'
      + '  <div class="row" style="gap:10px;margin-top:8px">'
      + '    <button class="btn sm ghost" id="vk-csv">下载 CSV</button></div>'
      + '  <div class="am-src">' + esc(r.note) + '</div>'
      + '</div>';

    $('#vk-csv').onclick = () => {
      const lines = ['gene,distance,Z,FC,p_value,p_adj,mean_expression,pathway_score'];
      r.rows.forEach((x) => lines.push([x.gene, x.distance, x.z, x.fc, x.p, x.padj,
        x.mean_expression, x.pathway_score === null ? '' : x.pathway_score].join(',')));
      const blob = new Blob(['\uFEFF' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'virtual_ko_' + r.gene + '.csv';
      a.click(); URL.revokeObjectURL(a.href);
    };
  };

  $('#vk-go').onclick = async () => {
    if (S.busy) return;
    S.busy = true;
    const b = $('#vk-go'); b.disabled = true; b.textContent = '计算中…';
    try {
      const r = await api('/api/tools/virtual-ko/run', {
        method: 'POST',
        body: JSON.stringify({
          sample: $('#vk-sample').value || 'sample1',
          gene: $('#vk-gene').value.trim(),
          n_genes: parseFloat($('#vk-genes').value) || 300,
          n_cells: parseFloat($('#vk-cells').value) || 500,
        }),
      });
      S.res = r; paint(r);
      const el = $('#vk-result');
      el.scrollIntoView && el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (e) { toast(e.message, true); }
    finally { S.busy = false; b.textContent = '立即开始'; sync(); }
  };

  api('/api/tools/virtual-ko/fields').then((m) => {
    S.man = m;
    const ds = (m.datasets && m.datasets[0]);
    const samples = (ds && ds.samples) || ['sample1'];
    $('#vk-sample').innerHTML = samples.map((s) => '<option value="' + esc(s) + '">'
      + esc(s) + '（' + esc(ds.name) + '）</option>').join('');
    $('#vk-genes').value = m.default_genes || 300;
    $('#vk-cells').value = m.default_cells || 500;
    analysisExample('vk', 'virtual-ko', (data) => {
      $('#vk-sample').value = data.sample;
      if (!$('#vk-sample').value) throw new Error('本地示例样本不可用');
      $('#vk-genes').value = 200;
      $('#vk-cells').value = 400;
      setAnalysisInput('vk-gene', data.gene);
    });
    sync();
  }).catch(() => sync());
};
