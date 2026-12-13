/* LLM 输出的可靠性：证据融合、自一致性与语义熵、校准与共形预测。
 *
 * 三个页签回答三个不同的问题：
 *   多个来源矛盾时该信谁（DS 融合）、
 *   同一个问题问十遍答案稳不稳（自一致性/语义熵）、
 *   模型说 0.8 的时候真的是 0.8 吗（校准）、以及能不能给出有覆盖率保证的预测集（共形）。
 */

Pages.uncertainty = function (view) {
  setTitle('LLM 不确定性与证据融合',
    '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / 不确定性与证据融合', 'llm');

  const S = { mode: 'fuse', busy: false };

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px;align-items:flex-start">'
    + '    <div style="min-width:0">'
    + '      <div class="row" style="gap:8px;align-items:center">'
    + '        <b style="font-size:17px">LLM 不确定性与证据融合</b>'
    + '        <span class="badge" style="background:#EAF1FF;color:#2F80ED">本地计算 · 融合 / 一致性 / 校准</span>'
    + '      </div>'
    + '      <div class="sub" style="margin-top:8px;line-height:1.8;max-width:920px">'
    + '        模型给的答案到底有多可信，不能只看它说得多肯定。这里做三件事：'
    + '        把多个来源的 <b>mass</b> 用 Dempster 规则融合并看冲突 K；把同一问题的多次采样聚成语义簇看稳定性；'
    + '        检验概率是否校准，并用共形预测给出有覆盖率保证的预测集。'
    + '      </div>'
    + '    </div>'
    + '    <button class="btn sm ghost" id="un-back">← 返回分析工具</button>'
    + '  </div>'
    + '</div>'
    + '<div class="tabs" id="un-tabs" style="margin-top:12px">'
    + [['fuse', '证据融合 DS'], ['consistency', '自一致性 / 语义熵'], ['calibrate', '校准 / 共形']]
      .map((x, i) => '<button class="tab' + (i === 0 ? ' on' : '') + '" data-m="' + x[0] + '">'
        + esc(x[1]) + '</button>').join('')
    + '</div>'
    + '<div id="un-form"></div>'
    + '<div id="un-out"></div>';

  const forms = {
    fuse: () => ''
      + '<div class="card tight" style="margin-top:10px">'
      + '  <div class="row spread"><b>① 辨识框架与证据</b><span class="sub">首列来源名，其余列焦元；mass 之和应为 1</span></div>'
      + '  <div class="row" style="gap:10px;margin-top:10px;flex-wrap:wrap;align-items:center">'
      + '    <span class="sub">类别（逗号分隔）</span>'
      + '    <input class="un-wide" id="un-classes" style="width:320px" placeholder="细菌性肺炎,病毒性肺炎,非感染性">'
      + '  </div>'
      + '  <textarea id="un-table" class="un-ta" rows="6" placeholder="来源,细菌性肺炎,病毒性肺炎,非感染性,细菌性肺炎|病毒性肺炎,Θ&#10;模型A,0.55,0.15,0.10,0.10,0.10"></textarea>'
      + '  <div class="sub" style="margin-top:6px">焦元写法：<code>A</code>、<code>A|B</code>（并集）、<code>Θ</code>（全集，表示「不知道」）</div>'
      + '  <div class="row" style="gap:10px;margin-top:12px;align-items:center">'
      + '    <button class="btn" id="un-run">融合</button>'
      + '    <button class="btn sm ghost" id="un-demo">载入示例</button>'
      + '    <span class="sub" id="un-st"></span>'
      + '  </div>'
      + '</div>',
    consistency: () => ''
      + '<div class="card tight" style="margin-top:10px">'
      + '  <div class="row spread"><b>① 同一问题的多次采样</b><span class="sub">一行一个答案</span></div>'
      + '  <textarea id="un-answers" class="un-ta" rows="8" placeholder="病毒性肺炎&#10;病毒性肺炎可能性大&#10;细菌性肺炎"></textarea>'
      + '  <div class="row" style="gap:12px;margin-top:10px;flex-wrap:wrap;align-items:center">'
      + '    <span class="sub">聚类阈值（字符 Jaccard）</span><input class="un-num" id="un-thr" value="0.6">'
      + '    <span class="sub">自一致性门槛</span><input class="un-num" id="un-agree" value="0.8">'
      + '    <button class="btn" id="un-run">分析</button>'
      + '    <button class="btn sm ghost" id="un-demo">载入示例</button>'
      + '    <span class="sub" id="un-st"></span>'
      + '  </div>'
      + '</div>',
    calibrate: () => ''
      + '<div class="card tight" style="margin-top:10px">'
      + '  <div class="row spread"><b>① 预测概率与结局</b><span class="sub">表头 prob,label</span></div>'
      + '  <textarea id="un-table" class="un-ta" rows="6" placeholder="prob,label&#10;0.82,1&#10;0.31,0"></textarea>'
      + '  <div class="row" style="gap:12px;margin-top:10px;flex-wrap:wrap;align-items:center">'
      + '    <span class="sub">分箱数</span><input class="un-num" id="un-bins" value="10">'
      + '    <span class="sub">共形 α</span><input class="un-num" id="un-alpha" value="0.1">'
      + '    <button class="btn" id="un-run">评估</button>'
      + '    <button class="btn sm ghost" id="un-demo">载入示例</button>'
      + '    <span class="sub" id="un-st"></span>'
      + '  </div>'
      + '</div>',
  };

  const kpi = (items) => '<div class="un-kpi">' + items.map((x) => '<div><span>' + esc(x[0])
    + '</span><b class="' + (x[2] || '') + '">' + x[1] + '</b></div>').join('') + '</div>';

  const notes = (arr) => '<ul class="un-notes">' + arr.map((x) => '<li>' + esc(x) + '</li>').join('') + '</ul>';

  const paintForm = () => {
    $('#un-form').innerHTML = forms[S.mode]();
    $('#un-out').innerHTML = '';
    $('#un-run').onclick = run;
    $('#un-demo').onclick = loadDemo;
  };

  /* ---- 可靠性曲线：预测概率 vs 实际发生率 ---- */
  const relChart = (curve) => {
    const W = 520, H = 230, L = 52, R = 18, T = 16, B = 40;
    const X = (v) => L + v * (W - L - R);
    const Y = (v) => T + (1 - v) * (H - T - B);
    let g = '<g font-size="10.5" fill="#7a8699">';
    [0, 0.25, 0.5, 0.75, 1].forEach((v) => {
      g += '<line x1="' + L + '" y1="' + Y(v) + '" x2="' + (W - R) + '" y2="' + Y(v) + '" stroke="#eef1f6"/>';
      g += '<text x="' + (L - 6) + '" y="' + (Y(v) + 3.5) + '" text-anchor="end">' + v.toFixed(2) + '</text>';
    });
    g += '<line x1="' + X(0) + '" y1="' + Y(0) + '" x2="' + X(1) + '" y2="' + Y(1)
      + '" stroke="#c3ccdb" stroke-dasharray="4 3"/>';
    g += '<text x="' + (X(0.82) + 4) + '" y="' + (Y(0.82) + 14) + '" fill="#9aa7bc">完美校准</text>';
    curve.forEach((b) => {
      const x = X(b.conf), y = Y(b.acc);
      g += '<line x1="' + x + '" y1="' + Y(b.conf) + '" x2="' + x + '" y2="' + y
        + '" stroke="#c3ccdb" stroke-width="1"/>';
      g += '<circle cx="' + x + '" cy="' + y + '" r="4.5" fill="#2F6BFF"/>';
    });
    g += '<text x="' + ((W + L) / 2) + '" y="' + (H - 8) + '" text-anchor="middle">预测概率（分箱均值）</text>';
    g += '<text x="14" y="' + (T + 40) + '" fill="#8b98ab">实际</text>'
      + '<text x="14" y="' + (T + 52) + '" fill="#8b98ab">发生率</text></g>';
    return '<svg class="un-svg" viewBox="0 0 ' + W + ' ' + H + '">' + g + '</svg>';
  };

  const paint = (r) => {
    let body = '';
    if (r.mode === 'fuse') {
      const srcRows = r.sources.map((s) => '<tr><td class="un-n">' + esc(s.name) + '</td><td>'
        + s.mass.map((x) => esc(x.set) + ' ' + x.m).join('；') + '</td></tr>').join('');
      const foc = r.combined.map((x) => '<tr><td>' + esc(x.set) + '</td><td class="un-n">' + x.m + '</td></tr>').join('');
      const bp = r.classes.map((c) => '<tr><td class="un-n">' + esc(c) + '</td><td>' + r.bel[c]
        + '</td><td>' + r.pl[c] + '</td><td class="' + (c === r.decision ? 'un-hl' : '') + '">'
        + r.betp[c] + '</td></tr>').join('');
      body = '<div class="card tight" data-task="unc" style="margin-top:12px">'
        + '  <div class="row spread"><b>② 融合结果</b><span class="sub">' + r.sources.length + ' 个来源</span></div>'
        + kpi([['决策（pignistic）', esc(r.decision), 'un-hl'],
          ['BetP', String(r.betp[r.decision])],
          ['冲突 K', String(r.conflict), r.conflict >= 0.3 ? 'un-bad' : 'un-ok'],
          ['与次优差距', String(r.margin)]])
        + '<div class="un-two"><div><div class="un-sec">各来源的 mass</div>'
        + '<table class="un-tbl"><thead><tr><th>来源</th><th>mass 分布</th></tr></thead><tbody>' + srcRows + '</tbody></table>'
        + '<div class="un-sec">融合后的焦元</div>'
        + '<table class="un-tbl"><thead><tr><th>焦元</th><th>mass</th></tr></thead><tbody>' + foc + '</tbody></table></div>'
        + '<div><div class="un-sec">Bel / Pl / BetP</div>'
        + '<table class="un-tbl"><thead><tr><th>类别</th><th>Bel</th><th>Pl</th><th>BetP</th></tr></thead><tbody>'
        + bp + '</tbody></table>'
        + '<div class="sub" style="margin-top:6px">Bel 是下界（至少有多少证据支持），Pl 是上界，'
        + '两者之差就是「这条判断还剩多少不确定」。BetP 是决策用的 pignistic 概率。</div></div></div>'
        + notes(r.notes)
        + '<div class="sub" style="margin-top:8px;line-height:1.8">' + esc(r.caveat) + '</div>'
        + '</div>';
    } else if (r.mode === 'consistency') {
      const cl = r.clusters.map((c, i) => '<tr><td class="un-n">' + (i + 1) + '</td><td>' + c.count
        + '（' + (c.share * 100).toFixed(1) + '%）</td><td>' + c.members.map(esc).join(' / ') + '</td></tr>').join('');
      body = '<div class="card tight" data-task="unc" style="margin-top:12px">'
        + '  <div class="row spread"><b>② 结果</b><span class="sub">' + r.n + ' 次采样</span></div>'
        + kpi([['语义簇', String(r.n_clusters)],
          ['语义熵', String(r.entropy_sem)],
          ['自一致性', (r.top_share * 100).toFixed(1) + '%', r.consistent ? 'un-ok' : 'un-bad'],
          ['建议答案', esc(String(r.answer).slice(0, 12))]])
        + '<div class="un-sec">分簇</div>'
        + '<table class="un-tbl"><thead><tr><th>#</th><th>次数</th><th>代表答案</th></tr></thead><tbody>' + cl + '</tbody></table>'
        + notes(r.notes)
        + '<div class="sub" style="margin-top:8px;line-height:1.8">' + esc(r.caveat) + '</div>'
        + '</div>';
    } else {
      const co = r.conformal;
      body = '<div class="card tight" data-task="unc" style="margin-top:12px">'
        + '  <div class="row spread"><b>② 结果</b><span class="sub">' + r.n + ' 例 · 阳性 ' + r.pos + '</span></div>'
        + kpi([['AUC', String(r.auc)],
          ['ECE', String(r.ece), r.ece > 0.05 ? 'un-bad' : 'un-ok'],
          ['Brier', String(r.brier)],
          ['共形覆盖', (co.coverage * 100).toFixed(1) + '%', co.coverage >= co.target - 0.03 ? 'un-ok' : 'un-bad']])
        + '<div class="un-two"><div><div class="un-sec">可靠性曲线</div>' + relChart(r.curve) + '</div>'
        + '<div><div class="un-sec">共形预测（α=' + co.alpha + '，目标覆盖 ' + (co.target * 100).toFixed(0) + '%）</div>'
        + '<table class="un-tbl"><tbody>'
        + [['分位数 q', co.q], ['校准集 / 测试集', co.n_cal + ' / ' + co.n_test],
          ['实测覆盖率', (co.coverage * 100).toFixed(1) + '%'],
          ['平均集合大小', co.avg_size], ['单点集比例', co.single_pct + '%']]
          .map((x) => '<tr><td>' + esc(String(x[0])) + '</td><td class="un-n">' + esc(String(x[1])) + '</td></tr>').join('')
        + '</tbody></table></div></div>'
        + '<div class="un-sec">分箱明细</div>'
        + '<table class="un-tbl"><thead><tr><th>概率区间</th><th>n</th><th>预测均值</th><th>实际发生率</th><th>偏差</th></tr></thead><tbody>'
        + r.curve.map((b) => '<tr><td>' + esc(b.bin) + '</td><td>' + b.n + '</td><td>' + b.conf
          + '</td><td>' + b.acc + '</td><td class="' + (b.gap > 0.08 ? 'un-bad' : '') + '">' + b.gap + '</td></tr>').join('')
        + '</tbody></table>'
        + notes(r.notes)
        + '<div class="sub" style="margin-top:8px;line-height:1.8">' + esc(r.caveat) + '</div>'
        + '</div>';
    }
    $('#un-out').innerHTML = body + methodCard(r.mode);
    const out = $('#un-out');
    if (out && typeof out.scrollIntoView === 'function') out.scrollIntoView({ block: 'start', behavior: 'smooth' });
  };

  const methodCard = (mode) => {
    const txt = {
      fuse: '<p><b>Dempster 规则</b>：m₁₂(A) = Σ_{B∩C=A} m₁(B)m₂(C) / (1−K)，K 是冲突质量'
        + '（两条证据指向互斥结论的那部分）。</p>'
        + '<p><b>Bel / Pl</b>：Bel(A) 是「至少支持 A」的下界，Pl(A) 是「不否定 A」的上界，'
        + '差值就是留给不确定的余地。<b>BetP</b> 把 mass 按焦元大小摊到各单元素上，用来做决策。</p>'
        + '<p><b>Zadeh 悖论</b>：两条高度冲突但各自「很确定」的证据，Dempster 会给出一个几乎确定的'
        + '错误结论。所以冲突 K 高时必须停下来，而不是继续读 BetP。</p>'
        + '<p><b>独立性前提</b>：同一个模型多次采样、或同一专家换个说法，都不是独立证据。'
        + '把它们当独立证据融合，等于把「重复」当「互相印证」。</p>'
        + '<p><b>出处</b>：《基于证据理论的大模型不确定性估计》第 4 章。</p>',
      consistency: '<p><b>自一致性</b>：同一问题采样 N 次，取多数答案。它衡量的是「稳定性」，'
        + '不是「正确性」—— 一个稳定地答错的模型，自一致性可以很高。</p>'
        + '<p><b>语义熵</b>：先按语义把答案聚成簇，再对簇的分布求熵；'
        + '直接用字符串算会把同义改写当成不同答案，从而高估不确定性。</p>'
        + '<p><b>本页的近似</b>：聚类用字符集合的 Jaccard 相似度，不是真正的语义等价判断。'
        + '它能把「病毒性肺炎」和「病毒性肺炎可能性大」并到一起，但「心梗」和「心肌梗死」会被判成两簇。</p>'
        + '<p><b>出处</b>：《基于证据理论的大模型不确定性估计》第 5.1、5.3 节。</p>',
      calibrate: '<p><b>ECE</b>：把预测概率分箱，比较每箱的「预测均值」与「实际发生率」，按样本量加权平均。</p>'
        + '<p><b>Brier</b>：概率预测的均方误差，比分类型指标更能反映「概率本身准不准」。</p>'
        + '<p><b>共形预测</b>：在校准集上算非一致性分数，取 ⌈(n+1)(1−α)⌉/n 分位数作为阈值，'
        + '测试时把分数不超过阈值的类别都放进预测集。它的覆盖率保证是<b>边际</b>的'
        + '（平均覆盖 1−α），不保证每个病人、每个亚组都覆盖。</p>'
        + '<p><b>为什么医疗场景要看这个</b>：把 0.8 当成「八成会得病」直接写进风险沟通，'
        + '在过度自信的模型上就是误导。校准不过关，概率只能当排序用。</p>'
        + '<p><b>出处</b>：《基于证据理论的大模型不确定性估计》第 2.5 节、第 5.2 节。</p>',
    }[mode];
    return '<div class="card tight" style="margin-top:12px"><details class="un-method">'
      + '<summary>方法依据与边界（点开）</summary><div class="un-mtd">' + txt + '</div></details></div>';
  };

  const loadDemo = async () => {
    try {
      const d = await api('/api/tools/uncertainty/demo?mode=' + S.mode);
      if (S.mode === 'fuse') {
        $('#un-classes').value = d.classes;
        $('#un-table').value = d.table;
      } else if (S.mode === 'consistency') {
        $('#un-answers').value = d.answers;
        $('#un-thr').value = d.threshold;
      } else {
        $('#un-table').value = d.table;
        $('#un-alpha').value = d.alpha;
        $('#un-bins').value = d.bins;
      }
      if (d.note) toast(d.note);
    } catch (e) { toast(e.message, true); }
  };

  const run = async () => {
    if (S.busy) return;
    S.busy = true;
    $('#un-st').textContent = '计算中…';
    try {
      const body = { mode: S.mode };
      if (S.mode === 'fuse') {
        body.classes = ($('#un-classes').value || '').trim();
        body.table = ($('#un-table').value || '').trim();
        if (!body.classes || !body.table) throw new Error('类别与证据表都要填');
      } else if (S.mode === 'consistency') {
        body.answers = ($('#un-answers').value || '').trim();
        if (!body.answers) throw new Error('先贴采样答案');
        body.threshold = parseFloat($('#un-thr').value) || 0.6;
        body.agree_threshold = parseFloat($('#un-agree').value) || 0.8;
      } else {
        body.table = ($('#un-table').value || '').trim();
        if (!body.table) throw new Error('先贴 prob,label 表');
        body.bins = parseInt($('#un-bins').value, 10) || 10;
        body.alpha = parseFloat($('#un-alpha').value) || 0.1;
      }
      const d = await api('/api/tools/uncertainty/run', { method: 'POST', body: JSON.stringify(body) });
      paint(d);
      $('#un-st').textContent = S.mode === 'fuse' ? ('完成 · K=' + d.conflict)
        : (S.mode === 'consistency' ? ('完成 · ' + d.n_clusters + ' 簇') : ('完成 · ECE=' + d.ece));
    } catch (e) {
      $('#un-st').textContent = '失败';
      toast(e.message, true);
    } finally {
      S.busy = false;
    }
  };

  $('#un-back').onclick = () => { location.hash = '#/market?sec=analysis'; };
  $('#un-tabs').onclick = (e) => {
    const b = e.target.closest('button[data-m]');
    if (!b) return;
    S.mode = b.getAttribute('data-m');
    $$('#un-tabs button').forEach((x) => x.classList.toggle('on', x === b));
    paintForm();
  };
  paintForm();
};
