/* 靶点计算：SMILES → ChEMBL 相似化合物 → 已知活性 → 靶点聚合 + Z 标准化。
 *
 * 与面板的差别写在页面上：面板用 DrugCLIP（蛋白-配体对比学习），本机没有权重；
 * 这里走配体端证据，z-score 是「该靶点相对同一分子其它候选」的标准化值，
 * 阈值语义相同（≥4 高优先、3.5–4 推荐），但含义不同，不能当模型分引用。
 */
Pages.targetcalc = function (view) {
  setTitle('靶点计算', '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / 靶点计算', 'tools');

  const S = { res: null, busy: false, man: null };

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px">'
    + '    <div class="row" style="gap:8px"><b style="font-size:17px">靶点计算</b>'
    + '      <span class="badge" style="background:#EAF1FF;color:#2F80ED">ChEMBL 配体证据 · 本地聚合</span></div>'
    + '    <button class="btn sm ghost" id="tc-back">← 返回分析工具</button>'
    + '  </div>'
    + '  <div class="sub" style="margin-top:10px;line-height:1.8">'
    + '    输入活性成分 SMILES（≤50），用 ChEMBL 做相似性检索，取相似化合物的 pChEMBL 活性，'
    + '按靶点聚合最强证据并做 Z 标准化。Z ≥ 4 为高优先候选、3.5–4 为推荐候选。'
    + '  </div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>输入 SMILES</b><span class="sub" id="tc-count">已识别 0 / 50</span></div>'
    + '  <div class="sub">每行一个；也可用逗号、分号（含中文）分隔。先校验再运行。</div>'
    + '  <textarea id="tc-smi" class="am-ta" spellcheck="false" placeholder="CC(=O)Nc1ccc(O)cc1&#10;O=C(O)/C=C/c1ccc(O)c(O)c1"></textarea>'
    + '  <div class="row" style="gap:10px;margin-top:8px;flex-wrap:wrap">'
    + '    <button class="btn sm ghost" id="tc-val">校验 SMILES</button>'
    + '    <div style="flex:1"></div>'
    + '    <span class="sub">Top-K</span><input id="tc-topk" class="cs-num" value="100">'
    + '    <span class="sub">相似度 ≥</span><input id="tc-sim" class="cs-num" value="70">'
    + '    <span class="sub">%</span>'
    + '  </div>'
    + '  <div id="tc-valbox"></div>'
    + '</div>'

    + '<div class="row spread" style="margin:14px 2px">'
    + '  <span class="sub" id="tc-status"></span>'
    + '  <button class="btn" id="tc-go" disabled>立即开始</button></div>'
    + '<div id="tc-result"></div>';

  const parseSmi = () => (($('#tc-smi').value || '')
    .split(/[\n\r,;，；\t]+/).map((x) => x.trim()).filter(Boolean))
    .filter((v, i, a) => a.indexOf(v) === i);

  const sync = () => {
    const n = parseSmi().length;
    $('#tc-count').textContent = '已识别 ' + n + ' / 50';
    $('#tc-go').disabled = n === 0 || S.busy;
    $('#tc-status').textContent = n > 50 ? '超过 50 个，只取前 50 个'
      : (n ? '核对分子和检索参数后运行' : '');
  };
  $('#tc-smi').addEventListener('input', sync);
  $('#tc-back').onclick = () => { location.hash = '#/market?sec=analysis'; };

  $('#tc-val').onclick = async () => {
    const smis = parseSmi();
    if (!smis.length) { toast('请先填 SMILES', true); return; }
    const b = $('#tc-val'); b.disabled = true; b.textContent = '校验中…';
    try {
      const r = await api('/api/tools/target-calc/validate', {
        method: 'POST', body: JSON.stringify({ smiles: smis.join('\n') }),
      });
      const bad = r.rows.filter((x) => !x.ok);
      $('#tc-valbox').innerHTML = '<div class="bl-val ' + (bad.length ? 'bad' : 'ok') + '">'
        + '<b>' + r.ok + ' / ' + r.count + ' 个可解析</b>'
        + (r.trimmed ? '<span>超过 50 个，已截断</span>' : '')
        + (bad.length ? '<span>' + bad.length + ' 个有问题</span>' : '') + '</div>'
        + (bad.length ? '<div class="am-warn" style="margin-top:8px">'
          + bad.map((x) => '第 ' + x.id + ' 个：' + esc(x.smiles.slice(0, 40)) + ' — '
            + esc(x.error)).join('<br>') + '</div>' : '');
    } catch (e) { toast(e.message, true); }
    finally { b.disabled = false; b.textContent = '校验 SMILES'; }
  };

  const gradeColor = (g) => (g === '高优先' ? '#C0392B' : (g === '推荐' ? '#B4882F' : '#94a3b8'));

  const paint = (r) => {
    const all = [];
    r.results.forEach((m) => m.rows.forEach((x) => all.push(Object.assign({ mol: m.id, smi: m.smiles }, x))));
    const body = all.slice(0, 400).map((x) => '<tr>'
      + '<td>' + x.mol + '</td>'
      + '<td class="am-sticky" style="max-width:200px" title="' + esc(x.smi) + '">' + esc(x.smi) + '</td>'
      + '<td>' + x.rank + '</td>'
      + '<td class="mono" style="font-size:11px;color:#64748b">' + esc(x.uniprot || x.target_id || '—') + '</td>'
      + '<td><b>' + esc(x.gene || '—') + '</b></td>'
      + '<td style="max-width:260px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap"'
      + ' title="' + esc(x.protein) + '">' + esc(x.protein) + '</td>'
      + '<td><b style="color:' + gradeColor(x.grade) + '">' + x.z_score + '</b></td>'
      + '<td style="color:' + gradeColor(x.grade) + '">' + x.grade + '</td>'
      + '<td>' + x.n_evidence + '</td>'
      + '<td>' + (x.sim) + '%</td>'
      + '<td style="color:' + (x.known_drug ? '#C0392B' : '#c2c9d4') + '">'
      + (x.known_drug ? esc(x.known_drug + ' · ' + (x.action || '')) : '—') + '</td></tr>').join('');

    const errs = r.results.filter((m) => m.error);
    $('#tc-result').innerHTML = ''
      + '<div class="card tight" style="margin-top:4px">'
      + '  <div class="cs-kpi" style="grid-template-columns:repeat(5,1fr)">'
      + [['分子', r.n_mol], ['成功', r.n_ok], ['靶点记录', r.n_rows],
        ['高优先', r.high], ['耗时', r.seconds + 's']]
        .map((x) => '<div class="cs-k"><b>' + x[1] + '</b><span>' + x[0] + '</span></div>').join('')
      + '  </div>'
      + (errs.length ? '<div class="am-warn">' + errs.map((m) => esc(m.smiles.slice(0, 30))
        + '：' + esc(m.error)).join('<br>') + '</div>' : '')
      + '  <div class="row spread"><b>表 1 化合物潜在靶点预测结果 <span class="sub">显示前 '
      + Math.min(400, all.length) + ' 行</span></b>'
      + '    <button class="btn sm ghost" id="tc-csv">下载 CSV</button></div>'
      + '  <div class="am-wrap" style="max-height:52vh;margin-top:8px"><table class="am-tab-tbl"><thead><tr>'
      + '<th><b>#</b></th><th><b>SMILES</b></th><th><b>排名</b></th>'
      + '<th><b>UniProt / ChEMBL</b></th><th><b>基因</b></th><th><b>蛋白名</b></th>'
      + '<th><b>Z-score</b></th><th><b>等级</b></th><th><b>证据条数</b></th><th><b>相似度</b></th>'
      + '<th><b>已知药物机制</b><small>Open Targets</small></th>'
      + '</tr></thead><tbody>' + body + '</tbody></table></div>'
      + '  <div class="am-src">' + esc(r.note) + '</div>'
      + '</div>';

    $('#tc-csv').onclick = () => {
      const head = ['input_id', 'smiles', 'rank', 'uniprot_id', 'gene_symbol',
        'target_chembl_id', 'protein_name', 'z_score', 'grade', 'n_evidence', 'similarity_pct',
        'known_drug', 'action', 'errors'];
      const lines = [head.join(',')];
      r.results.forEach((m) => {
        if (!m.rows.length) {
          const failed = Array(head.length).fill('');
          failed[0] = m.id;
          failed[1] = m.smiles;
          failed[head.length - 1] = '"' + String(m.error).replace(/"/g, '""') + '"';
          lines.push(failed.join(','));
          return;
        }
        m.rows.forEach((x) => lines.push([m.id, m.smiles, x.rank, x.uniprot, x.gene, x.target_id,
          '"' + String(x.protein).replace(/"/g, '""') + '"', x.z_score, x.grade,
          x.n_evidence, x.sim, x.known_drug || '', x.action || '', ''].join(',')));
      });
      const blob = new Blob(['\uFEFF' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'target_prediction_' + new Date().toISOString().slice(0, 10) + '.csv';
      a.click(); URL.revokeObjectURL(a.href);
    };
  };

  const example = analysisExample('tc', 'target-calc', (data) => {
    $('#tc-sim').value = 70;
    $('#tc-topk').value = 100;
    $('#tc-valbox').replaceChildren();
    setAnalysisInput('tc-smi', data.smiles);
  }, true);
  $('#tc-smi').addEventListener('input', example.clear);
  $('#tc-sim').addEventListener('input', example.clear);
  $('#tc-go').onclick = async () => {
    const smis = parseSmi();
    if (!smis.length) { toast('请填 SMILES', true); return; }
    S.busy = true;
    const b = $('#tc-go'); b.textContent = '查询 ChEMBL…'; b.disabled = true;
    try {
      const r = await api('/api/tools/target-calc', {
        method: 'POST',
        body: JSON.stringify({
          smiles: smis.join('\n'), local_example: example.isLocal(),
          top_k: parseFloat($('#tc-topk').value) || 100,
          sim_thr: parseFloat($('#tc-sim').value) || 70,
        }),
      });
      S.res = r; paint(r);
      const el = $('#tc-result');
      el.scrollIntoView && el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (e) { toast(e.message, true); }
    finally { S.busy = false; b.textContent = '立即开始'; sync(); }
  };

  api('/api/tools/target-calc/fields').then((m) => { S.man = m; sync(); }).catch(() => sync());
};
