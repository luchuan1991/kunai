/* 模型公平性体检：同一模型在不同人群里的判别、漏诊与校准差异。
 *
 * 一句话立场：公平性不是「加个亚组分析」就完事，而是把 TPR/FPR/PPV/阳性率/校准
 * 分别摊开，看差异是否稳定存在。本页只审计，不做去偏。
 */

Pages.fairness = function (view) {
  setTitle('模型公平性体检',
    '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / 公平性体检', 'stats');

  const S = { res: null, busy: false };

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px;align-items:flex-start">'
    + '    <div style="min-width:0">'
    + '      <div class="row" style="gap:8px;align-items:center">'
    + '        <b style="font-size:17px">模型公平性体检</b>'
    + '        <span class="badge" style="background:#EAF1FF;color:#2F80ED">本地计算 · 亚组审计</span>'
    + '      </div>'
    + '      <div class="sub" style="margin-top:8px;line-height:1.8;max-width:920px">'
    + '        整体 AUC 0.90 的模型，可能在某一组只有 0.78、漏诊三分之一 —— 这是临床 AI 最常见的翻车方式。'
    + '        这里按亚组算判别、漏诊、误诊、预测一致性与校准，给出差距与 bootstrap 区间。'
    + '      </div>'
    + '    </div>'
    + '    <button class="btn sm ghost" id="fa-back">← 返回分析工具</button>'
    + '  </div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>① 数据</b><span class="sub" id="fa-hint">表头 group,prob,label</span></div>'
    + '  <div class="row" style="gap:8px;margin-top:10px;flex-wrap:wrap">'
    + '    <button class="btn sm" id="fa-demo">载入示例（3 组 825 例）</button>'
    + '    <input type="file" id="fa-file" accept=".csv,.tsv,.txt" hidden>'
    + '    <button class="btn sm ghost" id="fa-pick">选 CSV</button>'
    + '    <span class="sub">prob 是预测概率（0–1），label 是 0/1 结局</span>'
    + '  </div>'
    + '  <textarea id="fa-table" class="fa-ta" rows="6" placeholder="group,prob,label&#10;A,0.82,1&#10;B,0.31,0"></textarea>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>② 参数</b><span class="sub">参照组默认取样本量最大的一组</span></div>'
    + '  <div class="row" style="gap:12px;margin-top:10px;flex-wrap:wrap;align-items:center">'
    + '    <span class="sub">判定阈值</span><input class="fa-num" id="fa-thr" value="0.5">'
    + '    <span class="sub">参照组</span><input class="fa-num" id="fa-ref" placeholder="留空=最大组" style="width:110px">'
    + '    <span class="sub">bootstrap</span><input class="fa-num" id="fa-boot" value="400">'
    + '    <button class="btn" id="fa-run">开始审计</button>'
    + '    <span class="sub" id="fa-st"></span>'
    + '  </div>'
    + '</div>'

    + '<div id="fa-out"></div>';

  const kpi = (items) => '<div class="fa-kpi">' + items.map((x) => '<div><span>' + esc(x[0])
    + '</span><b class="' + (x[2] || '') + '">' + x[1] + '</b></div>').join('') + '</div>';

  /* 差距条形图：以 0 为中线，负值（该组更差）向左。
   * 同一口径下多个组的对比要错开一点，否则 B vs A 与 C vs A 会完全重叠成一条。 */
  const gapChart = (gaps) => {
    if (!gaps.length) return '';
    const keys = [['auc', 'AUC'], ['sens', '敏感度'], ['fpr', '假阳性率'], ['ppv', 'PPV']];
    const rowH = 30, T = 26, B = 36, L = 74, R = 46;
    const W = 520;
    const all = [];
    gaps.forEach((g) => keys.forEach((k) => { if (g[k[0]] != null) all.push(Math.abs(g[k[0]])); }));
    const mx = Math.max(0.05, Math.max.apply(null, all.length ? all : [0.1])) * 1.1;
    const X = (v) => L + ((v + mx) / (2 * mx)) * (W - L - R);
    const H = T + rowH * keys.length + B;
    const barH = Math.max(3, Math.min(7, (rowH - 8) / Math.max(1, gaps.length)));
    let g0 = '<g font-size="10.5" fill="#7a8699">';
    g0 += '<line x1="' + X(0) + '" y1="' + (T - 12) + '" x2="' + X(0) + '" y2="' + (H - B + 2)
      + '" stroke="#c3ccdb"/>';
    // 只标一次刻度，别每行都写一遍
    g0 += '<text x="' + X(0) + '" y="' + (T - 14) + '" text-anchor="middle" font-size="10">0</text>';
    g0 += '<text x="' + X(mx) + '" y="' + (T - 14) + '" text-anchor="middle" font-size="10">+'
      + mx.toFixed(2) + '</text>';
    g0 += '<text x="' + X(-mx) + '" y="' + (T - 14) + '" text-anchor="middle" font-size="10">−'
      + mx.toFixed(2) + '</text>';
    keys.forEach((k, i) => {
      const y = T + i * rowH + rowH / 2;
      g0 += '<text x="' + (L - 8) + '" y="' + (y + 4) + '" text-anchor="end" fill="#46506a">' + k[1] + '</text>';
      gaps.forEach((gp, j) => {
        const v = gp[k[0]];
        if (v == null) return;
        const oy = (j - (gaps.length - 1) / 2) * (barH + 2);
        const w = Math.max(1, Math.abs(X(v) - X(0)));
        const x = v >= 0 ? X(0) : X(v);
        const col = v >= 0 ? '#2F6BFF' : '#C0392B';
        g0 += '<rect x="' + x + '" y="' + (y - barH / 2 + oy) + '" width="' + w
          + '" height="' + barH + '" rx="2" fill="' + col + '" opacity="'
          + (0.45 + 0.55 * (1 - j / Math.max(1, gaps.length))).toFixed(2) + '"/>';
      });
    });
    g0 += '<text x="' + ((L + W - R) / 2) + '" y="' + (H - 12) + '" text-anchor="middle">与参照组的差（左 = 该组更差）</text></g>';
    return '<svg class="fa-svg" viewBox="0 0 ' + W + ' ' + H + '">' + g0 + '</svg>';
  };

  const paint = (r) => {
    const rows = r.groups.map((g) => '<tr><td class="fa-n">' + esc(g.name) + '</td><td>' + g.n
      + '</td><td>' + g.pos + '</td><td class="' + (g.auc < 0.8 ? 'fa-bad' : '') + '">' + g.auc
      + '</td><td class="' + (g.sens < 0.7 ? 'fa-bad' : '') + '">' + g.sens
      + '</td><td>' + g.fpr + '</td><td>' + g.ppv + '</td><td>' + g.ece + '</td></tr>').join('');
    const gapRows = r.gaps.map((g) => '<tr><td class="fa-n">' + esc(g.name) + ' vs ' + esc(r.reference) + '</td>'
      + '<td class="' + ((g.auc || 0) < -0.05 ? 'fa-bad' : '') + '">' + (g.auc == null ? '—' : g.auc)
      + (g.ci_auc ? ' <span class="sub">[' + g.ci_auc[0] + ', ' + g.ci_auc[1] + ']</span>' : '') + '</td>'
      + '<td class="' + ((g.sens || 0) < -0.1 ? 'fa-bad' : '') + '">' + (g.sens == null ? '—' : g.sens)
      + (g.ci_sens ? ' <span class="sub">[' + g.ci_sens[0] + ', ' + g.ci_sens[1] + ']</span>' : '') + '</td>'
      + '<td>' + (g.fpr == null ? '—' : g.fpr) + '</td><td>' + (g.ppv == null ? '—' : g.ppv)
      + '</td><td>' + (g.ece == null ? '—' : g.ece) + '</td></tr>').join('');
    const flags = r.flags.length
      ? '<ul class="fa-flags">' + r.flags.map((f) => '<li class="' + f.level + '"><b>'
        + esc(f.group) + '</b>：' + esc(f.msg) + '</li>').join('') + '</ul>'
      : '<div class="sub">未检出实质性差距</div>';

    $('#fa-out').innerHTML = ''
      + '<div class="card tight" data-task="fair" style="margin-top:12px">'
      + '  <div class="row spread"><b>③ 审计结果</b><span class="sub">' + r.n + ' 例 · ' + r.n_groups
      + ' 组 · 阈值 ' + r.threshold + ' · 参照组 ' + esc(r.reference) + '</span></div>'
      + kpi([['整体 AUC', String(r.overall.auc)],
        ['整体敏感度', String(r.overall.sens)],
        ['组间 AUC 最差', String(Math.min.apply(null, r.groups.map((g) => g.auc))),
          Math.min.apply(null, r.groups.map((g) => g.auc)) < 0.8 ? 'fa-bad' : ''],
        ['提示条数', String(r.flags.length), r.flags.some((f) => f.level === 'high') ? 'fa-bad' : '']])
      + '<div class="fa-sec">各组指标</div>'
      + '<table class="fa-tbl"><thead><tr><th>组</th><th>n</th><th>阳性</th><th>AUC</th>'
      + '<th>敏感度</th><th>假阳性率</th><th>PPV</th><th>ECE</th></tr></thead><tbody>' + rows + '</tbody></table>'
      + '<div class="fa-sec">与参照组的差距</div>'
      + '<table class="fa-tbl"><thead><tr><th>对比</th><th>AUC</th><th>敏感度</th><th>假阳性率</th>'
      + '<th>PPV</th><th>ECE</th></tr></thead><tbody>' + gapRows + '</tbody></table>'
      + '<div class="sub" style="margin-top:6px">[ ] 是 bootstrap 95% 区间；跨 0 说明这一组样本量还不足以支撑结论</div>'
      + '<div class="fa-sec">差距量级</div>' + gapChart(r.gaps)
      + '<div class="fa-sec">提示</div>' + flags
      + '<ul class="fa-notes">' + r.notes.map((x) => '<li>' + esc(x) + '</li>').join('') + '</ul>'
      + '<div class="sub" style="margin-top:8px;line-height:1.8">' + esc(r.caveat) + '</div>'
      + '</div>'
      + '<div class="card tight" style="margin-top:12px"><details class="fa-method">'
      + '<summary>口径与边界（点开）</summary><div class="fa-mtd">'
      + '<p><b>四个口径别混</b>：均等机会（TPR 差）看漏诊是否对等；均等赔率（TPR + FPR）更严；'
      + '预测一致性（PPV 差）看「同一句阳性预测」对不同组意味着什么；'
      + '人口学均等（阳性率差）只看判定结果、不看真值。</p>'
      + '<p><b>为什么四者不能同时满足</b>：当各组患病率不同时，数学上不可能同时满足均等赔率与预测一致性'
      + '（Kleinberg 等的不可能性结果）。所以要事先说清本研究以哪一个为准，而不是事后挑一个好看的。</p>'
      + '<p><b>样本量</b>：一组少于 50 例或阳性少于 10 个时，敏感度与 PPV 的区间会宽到没有信息量。'
      + '页面上会直接把这类组标出来。</p>'
      + '<p><b>只审计不去偏</b>：重加权、分组阈值、重新采样都会改变整体性能与收益，'
      + '必须在方案里写清代价，并在独立队列复核。</p>'
      + '<p><b>出处</b>：《最新 AI 技术全景图谱》第 12 节（公平性 / 偏差检测，Aequitas 口径）；'
      + 'Nature Medicine 2025 关于 LLM 医疗决策社会人口学偏见的报告（PMID 40195448）。</p>'
      + '</div></details></div>';

    const out = $('#fa-out');
    if (out && typeof out.scrollIntoView === 'function') out.scrollIntoView({ block: 'start', behavior: 'smooth' });
  };

  const run = async () => {
    if (S.busy) return;
    const table = ($('#fa-table').value || '').trim();
    if (!table) { toast('先贴数据或载入示例', true); return; }
    S.busy = true;
    $('#fa-st').textContent = '审计中…';
    try {
      const body = {
        table,
        threshold: parseFloat($('#fa-thr').value) || 0.5,
        boot: parseInt($('#fa-boot').value, 10) || 400,
      };
      const ref = ($('#fa-ref').value || '').trim();
      if (ref) body.reference = ref;
      const d = await api('/api/tools/fairness/run', { method: 'POST', body: JSON.stringify(body) });
      S.res = d;
      paint(d);
      $('#fa-st').textContent = '完成 · ' + d.n_groups + ' 组 · ' + d.flags.length + ' 条提示';
    } catch (e) {
      $('#fa-st').textContent = '失败';
      toast(e.message, true);
    } finally {
      S.busy = false;
    }
  };

  $('#fa-back').onclick = () => { location.hash = '#/market?sec=analysis'; };
  $('#fa-demo').onclick = async () => {
    try {
      const d = await api('/api/tools/fairness/demo');
      $('#fa-table').value = d.table;
      const n = d.table.split('\n').filter((x) => x.trim()).length - 1;
      $('#fa-hint').textContent = n + ' 行';
      if (d.note) toast(d.note);
    } catch (e) { toast(e.message, true); }
  };
  $('#fa-pick').onclick = () => $('#fa-file').click();
  $('#fa-file').onchange = () => {
    const f = $('#fa-file').files && $('#fa-file').files[0];
    if (!f) return;
    const rd = new FileReader();
    rd.onload = () => {
      $('#fa-table').value = String(rd.result || '');
      const n = ($('#fa-table').value || '').split('\n').filter((x) => x.trim()).length - 1;
      $('#fa-hint').textContent = n + ' 行';
      toast('已读入 ' + f.name);
    };
    rd.readAsText(f, 'utf-8');
  };
  $('#fa-run').onclick = run;
};
