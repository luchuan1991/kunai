/* 孟德尔随机化：五种估计量并排 + 六项敏感性分析。
 *
 * 设计取向：不选一个「最好的方法」给结论，而是把五种估计和四项诊断摊开 ——
 * MR 的结论强度取决于「这一组估计是不是方向一致」，而不是某一个 P 值。
 */

Pages.mr = function (view) {
  setTitle('孟德尔随机化',
    '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / 孟德尔随机化', 'causal');

  const S = { res: null, busy: false };

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px;align-items:flex-start">'
    + '    <div style="min-width:0">'
    + '      <div class="row" style="gap:8px;align-items:center">'
    + '        <b style="font-size:17px">孟德尔随机化（两样本 MR）</b>'
    + '        <span class="badge" style="background:#EAF1FF;color:#2F80ED">本地计算 · 五种估计 + 敏感性</span>'
    + '      </div>'
    + '      <div class="sub" style="margin-top:8px;line-height:1.8;max-width:900px">'
    + '        输入 harmonized 的 GWAS 汇总统计（每个工具变量一行），一次给出 IVW、MR-Egger、'
    + '        加权/简单中位数、加权众数，以及 Q 检验、Egger 截距、留一法、离群点、F 统计量与 Steiger 方向。'
    + '        目的是让「换一个估计量结论变不变」这件事一眼看见。'
    + '      </div>'
    + '    </div>'
    + '    <button class="btn sm ghost" id="mr-back">← 返回分析工具</button>'
    + '  </div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>① 工具变量表</b><span class="sub" id="mr-hint">还没数据</span></div>'
    + '  <div class="row" style="gap:8px;margin-top:10px;flex-wrap:wrap">'
    + '    <button class="btn sm" id="mr-demo">载入示例（12 个 SNP）</button>'
    + '    <input type="file" id="mr-file" accept=".csv,.tsv,.txt" hidden>'
    + '    <button class="btn sm ghost" id="mr-pick">选 CSV</button>'
    + '    <span class="sub">列名：SNP / beta_exp / se_exp / beta_out / se_out（也认 bx,sx,by,sy）</span>'
    + '  </div>'
    + '  <textarea id="mr-csv" class="mr-ta" rows="6" '
    + 'placeholder="SNP,beta_exp,se_exp,beta_out,se_out&#10;rs100000,0.0512,0.0061,0.0243,0.0079"></textarea>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>② 参数</b><span class="sub">Steiger 需要两个样本量，其余可不填</span></div>'
    + '  <div class="row" style="gap:12px;margin-top:10px;flex-wrap:wrap;align-items:center">'
    + '    <span class="sub">bootstrap 次数</span><input class="mr-num" id="mr-boot" value="800">'
    + '    <span class="sub">暴露样本量 N</span><input class="mr-num" id="mr-ne" placeholder="可选">'
    + '    <span class="sub">结局样本量 N</span><input class="mr-num" id="mr-no" placeholder="可选">'
    + '  </div>'
    + '  <div class="row" style="gap:10px;margin-top:12px;align-items:center">'
    + '    <button class="btn" id="mr-run">开始分析</button><span class="sub" id="mr-st"></span>'
    + '  </div>'
    + '</div>'

    + '<div id="mr-out"></div>';

  const kpi = (items) => '<div class="mr-kpi">' + items.map((x) => '<div><span>' + esc(x[0])
    + '</span><b class="' + (x[2] || '') + '">' + x[1] + '</b></div>').join('') + '</div>';

  /* 森林图：五种估计的 β 与 95%CI，零线之外一眼看出是否方向一致 */
  const forest = (rows) => {
    /* 截距不是因果估计（它的量纲是「多效性效应」，CI 又宽），
     * 放进同一张森林图会把五个斜率全压成一个点，图就废了。 */
    const ok = rows.filter((r) => r.ok && r.key !== 'egger_int');
    const W = 560, rowH = 26, T = 26, B = 26, L = 130, R = 60;
    const lo = Math.min(0, Math.min.apply(null, ok.map((r) => r.lo)));
    const hi = Math.max(0, Math.max.apply(null, ok.map((r) => r.hi)));
    const pad = (hi - lo) * 0.05 || 0.1;
    const X = (v) => L + ((v - (lo - pad)) / ((hi + pad) - (lo - pad))) * (W - L - R);
    const H = T + ok.length * rowH + B;
    let g = '<g font-size="11">';
    g += '<line x1="' + X(0) + '" y1="' + (T - 10) + '" x2="' + X(0) + '" y2="' + (H - B + 4)
      + '" stroke="#c3ccdb" stroke-dasharray="3 3"/>';
    g += '<text x="' + X(0) + '" y="' + (T - 14) + '" text-anchor="middle" font-size="10" fill="#8b98ab">0</text>';
    ok.forEach((r, i) => {
      const y = T + i * rowH + rowH / 2;
      const strong = r.key === 'ivw_re' || (ok.length === 1);
      g += '<text x="' + (L - 10) + '" y="' + (y + 4) + '" text-anchor="end" fill="#46506a">' + esc(r.name) + '</text>';
      g += '<line x1="' + X(r.lo) + '" y1="' + y + '" x2="' + X(r.hi) + '" y2="' + y
        + '" stroke="' + (strong ? '#2F6BFF' : '#9AA7BC') + '" stroke-width="' + (strong ? 2.2 : 1.6) + '"/>';
      g += '<circle cx="' + X(r.beta) + '" cy="' + y + '" r="' + (strong ? 4.5 : 3.5)
        + '" fill="' + (strong ? '#2F6BFF' : '#6b7a92') + '"/>';
      g += '<text x="' + (W - R + 6) + '" y="' + (y + 4) + '" fill="#7a8699" font-size="10">'
        + r.beta.toFixed(3) + '</text>';
    });
    g += '<text x="' + ((L + W - R) / 2) + '" y="' + (H - 6) + '" text-anchor="middle" fill="#8b98ab" font-size="10">'
      + 'β（每单位暴露的结局 log-OR / SD 变化）</text></g>';
    return '<svg class="mr-svg" viewBox="0 0 ' + W + ' ' + H + '">' + g + '</svg>';
  };

  const paint = (r) => {
    const m = r.main;
    const rows = r.rows.map((x) => '<tr><td class="mr-n">' + esc(x.name) + '</td>'
      + '<td>' + (x.beta >= 0 ? '+' : '') + x.beta + '</td>'
      + '<td>' + x.se + '</td>'
      + '<td>[' + x.lo + ', ' + x.hi + ']</td>'
      + '<td>' + (x.p < 0.001 ? x.p.toExponential(1) : x.p) + '</td>'
      + '<td>' + (x.or == null ? '—' : x.or) + '</td></tr>').join('');
    const d = r.diag;
    const diagRows = [
      ['Cochran Q', d.q == null ? '—' : d.q + '（df ' + d.q_df + '）', d.q_p == null ? '—' : d.q_p + ''],
      ['I²', d.i2_pct == null ? '—' : d.i2_pct + '%', d.i2_pct != null && d.i2_pct > 50 ? '异质性偏高' : '可接受'],
      ['F 统计量', '均值 ' + d.f_mean + ' / 最小 ' + d.f_min, d.weak ? d.weak + ' 个 <10' : '均 >10'],
      ['离群 SNP', d.outliers.length ? d.outliers.join('、') : '未检出',
        r.corrected ? '剔除后 β=' + r.corrected.beta : ''],
      ['留一法最大位移', d.loo_max_shift == null ? '—' : d.loo_max_shift, '越小越稳'],
      ['Steiger 方向', r.steiger ? r.steiger.correct + '/' + r.steiger.total + '（' + r.steiger.pct + '%）' : '未给样本量',
        r.steiger ? (r.steiger.pass ? '方向正确' : '方向可疑') : '填 N 后可算'],
    ].map((x) => '<tr><td>' + esc(x[0]) + '</td><td class="mr-n">' + esc(String(x[1]))
      + '</td><td class="sub">' + esc(String(x[2])) + '</td></tr>').join('');

    const loo = r.loo.length ? '<table class="mr-tbl"><thead><tr><th>去掉该 SNP</th><th>β</th><th>SE</th>'
      + '<th>相对全量位移</th><th></th></tr></thead><tbody>'
      + r.loo.map((x) => '<tr class="' + (x.influential ? 'mr-hl' : '') + '"><td>' + esc(x.snp) + '</td>'
        + '<td>' + x.beta + '</td><td>' + x.se + '</td><td>' + (x.shift >= 0 ? '+' : '') + x.shift + '</td>'
        + '<td>' + (x.influential ? '影响大' : '') + '</td></tr>').join('') + '</tbody></table>' : '';

    $('#mr-out').innerHTML = ''
      + '<div class="card tight" data-task="mr" style="margin-top:12px">'
      + '  <div class="row spread"><b>③ 结果</b><span class="sub">' + r.k + ' 个工具变量 · 主分析 '
      + esc(m.name) + '</span></div>'
      + kpi([['因果估计 β', (m.beta >= 0 ? '+' : '') + m.beta, 'mr-hl'],
        ['OR（95%CI）', (m.or == null ? '—' : m.or + '（' + Math.exp(m.lo).toFixed(2) + '–'
          + Math.exp(m.hi).toFixed(2) + '）')],
        ['P', m.p < 0.001 ? m.p.toExponential(1) : String(m.p)],
        ['异质性 I²', d.i2_pct == null ? '—' : d.i2_pct + '%',
          d.i2_pct != null && d.i2_pct > 50 ? 'mr-bad' : 'mr-ok']])
      + '<div class="mr-two"><div><div class="mr-sec">五种估计并排（森林图）</div>' + forest(r.rows) + '</div>'
      + '<div><div class="mr-sec">诊断</div>'
      + '<table class="mr-tbl"><thead><tr><th>指标</th><th>数值</th><th>判读</th></tr></thead><tbody>'
      + diagRows + '</tbody></table></div></div>'
      + '<div class="mr-sec">估计量表</div>'
      + '<table class="mr-tbl"><thead><tr><th>方法</th><th>β</th><th>SE</th><th>95%CI</th><th>P</th><th>OR</th></tr></thead>'
      + '<tbody>' + rows + '</tbody></table>'
      + (loo ? '<div class="mr-sec">留一法</div>' + loo : '')
      + '<ul class="mr-notes">' + r.notes.map((x) => '<li>' + esc(x) + '</li>').join('') + '</ul>'
      + '<div class="sub" style="margin-top:8px;line-height:1.8">' + esc(r.caveat) + '</div>'
      + '</div>'
      + '<div class="card tight" style="margin-top:12px"><details class="mr-method">'
      + '<summary>方法依据与边界（点开）</summary><div class="mr-mtd">'
      + '<p><b>三个假设</b>：工具变量与暴露相关（可用 F 统计量看）、与混杂无关、只通过暴露影响结局（排他性）。'
      + '第三个不可直接检验，只能靠敏感性分析间接支持。</p>'
      + '<p><b>IVW</b>：固定效应假设所有 SNP 都有效；Q 检验显著时用随机效应（只放宽方差，不修正偏倚）。</p>'
      + '<p><b>MR-Egger</b>：允许定向多效性，代价是效率低、对测量误差敏感；截距显著提示多效性，'
      + '但截距不显著并不等于没有多效性（功效低）。</p>'
      + '<p><b>中位数/众数</b>：要求「多数 SNP 有效」或「最大的一簇有效」，比 Egger 稳健但 CI 宽。</p>'
      + '<p><b>离群点</b>：这里按 Q 贡献逐个剔除再重估，思路同 MR-PRESSO，但它正式的全局检验依赖模拟零分布，'
      + '本页不做；也不做 MVMR（多暴露）与非线性 MR —— 那需要个体数据或额外假设。</p>'
      + '<p><b>出处</b>：《孟德尔随机化研究及其在临床医学应用》第五章（统计分析方法）与第六章（分析类型）。</p>'
      + '</div></details></div>';

    const out = $('#mr-out');
    if (out && typeof out.scrollIntoView === 'function') out.scrollIntoView({ block: 'start', behavior: 'smooth' });
  };

  const run = async () => {
    if (S.busy) return;
    const csv = ($('#mr-csv').value || '').trim();
    if (!csv) { toast('先贴工具变量表或载入示例', true); return; }
    S.busy = true;
    $('#mr-st').textContent = '计算中…';
    try {
      const body = { csv, boot: parseInt($('#mr-boot').value, 10) || 800 };
      const ne = parseFloat($('#mr-ne').value);
      const no = parseFloat($('#mr-no').value);
      if (!isNaN(ne)) body.n_exp = ne;
      if (!isNaN(no)) body.n_out = no;
      const d = await api('/api/tools/mr/run', { method: 'POST', body: JSON.stringify(body) });
      S.res = d;
      paint(d);
      $('#mr-st').textContent = '完成 · ' + d.k + ' 个 SNP · β=' + d.main.beta.toFixed(3);
    } catch (e) {
      $('#mr-st').textContent = '失败';
      toast(e.message, true);
    } finally {
      S.busy = false;
    }
  };

  $('#mr-back').onclick = () => { location.hash = '#/market?sec=analysis'; };
  $('#mr-demo').onclick = async () => {
    try {
      const d = await api('/api/tools/mr/demo');
      $('#mr-csv').value = d.csv;
      $('#mr-ne').value = 120000;
      $('#mr-no').value = 45000;
      const n = d.csv.split('\n').filter((x) => x.trim()).length - 1;
      $('#mr-hint').textContent = n + ' 个工具变量';
      if (d.note) toast(d.note);
    } catch (e) { toast(e.message, true); }
  };
  $('#mr-pick').onclick = () => $('#mr-file').click();
  $('#mr-file').onchange = () => {
    const f = $('#mr-file').files && $('#mr-file').files[0];
    if (!f) return;
    const rd = new FileReader();
    rd.onload = () => {
      $('#mr-csv').value = String(rd.result || '');
      const n = ($('#mr-csv').value || '').split('\n').filter((x) => x.trim()).length - 1;
      $('#mr-hint').textContent = n + ' 个工具变量';
      toast('已读入 ' + f.name);
    };
    rd.readAsText(f, 'utf-8');
  };
  $('#mr-run').onclick = run;
};
