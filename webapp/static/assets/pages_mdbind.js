/* MM-PBSA / MM-GBSA 结合自由能解读：分项、不确定度、收敛、ΔG→Kd。
 *
 * 能量表由 Amber 的 MMPBSA.py 产出，这里不跑 MD。页面上最想纠正的一件事：
 * 逐帧 SEM 不是「结论的不确定度」—— 相邻帧高度相关，它只会随帧数无限变小。
 */

Pages.mdBind = function (view) {
  setTitle('结合自由能解读',
    '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / 结合自由能', 'molecule');

  const S = { res: null, busy: false };

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px;align-items:flex-start">'
    + '    <div style="min-width:0">'
    + '      <div class="row" style="gap:8px;align-items:center">'
    + '        <b style="font-size:17px">MM-PBSA / MM-GBSA 结合自由能</b>'
    + '        <span class="badge" style="background:#EAF1FF;color:#2F80ED">本地计算 · 分项 / 收敛 / Kd</span>'
    + '      </div>'
    + '      <div class="sub" style="margin-top:8px;line-height:1.8;max-width:900px">'
    + '        Amber 的 MMPBSA.py 已经算完了 ΔE、ΔG<sub>solv</sub> 与熵。真正容易写错的是后面三步：'
    + '        分项怎么读、<b>不确定度取哪一个</b>、以及 ΔG 换算成 Kd 时用的温标。'
    + '      </div>'
    + '    </div>'
    + '    <button class="btn sm ghost" id="mb-back">← 返回分析工具</button>'
    + '  </div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>① 能量分解表</b><span class="sub">每行一帧；frame / rep 列自动识别</span></div>'
    + '  <div class="row" style="gap:8px;margin-top:10px;flex-wrap:wrap">'
    + '    <button class="btn sm" id="mb-demo">载入示例（3 次重复 × 400 帧）</button>'
    + '    <input type="file" id="mb-file" accept=".csv,.tsv,.txt" hidden>'
    + '    <button class="btn sm ghost" id="mb-pick">选 CSV</button>'
    + '    <span class="sub">列名照 MMPBSA.py 原样保留即可：VDWAALS / EEL / EGB / ESURF / TdS</span>'
    + '  </div>'
    + '  <textarea id="mb-csv" class="mb-ta" rows="5" '
    + 'placeholder="frame,rep,VDWAALS,EEL,EGB,ESURF,TdS&#10;0,1,-34.18,-41.48,59.82,-4.08,9.00"></textarea>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>② 参数</b><span class="sub" id="mb-set"></span></div>'
    + '  <div class="row" style="gap:12px;margin-top:10px;flex-wrap:wrap;align-items:center">'
    + '    <span class="sub">温度 K</span><input class="mb-num" id="mb-temp" value="298.15">'
    + '    <span class="sub">配体重原子数</span><input class="mb-num" id="mb-hac" placeholder="可选">'
    + '    <span class="sub">分块数</span><input class="mb-num" id="mb-blk" value="5">'
    + '  </div>'
    + '  <div class="sub" style="margin-top:10px">可选：第二个配体的能量表（填了就顺便算 ΔΔG 与倍数）</div>'
    + '  <textarea id="mb-csvb" class="mb-ta" rows="3" placeholder="留空则只算单个体系"></textarea>'
    + '  <div class="row" style="gap:10px;margin-top:12px;align-items:center">'
    + '    <button class="btn" id="mb-run">开始解读</button><span class="sub" id="mb-st"></span>'
    + '  </div>'
    + '</div>'

    + '<div id="mb-out"></div>';

  const kpi = (items) => '<div class="mb-kpi">' + items.map((x) => '<div><span>' + x[0]
    + '</span><b>' + x[1] + '</b></div>').join('') + '</div>';

  /* 累计均值：走平了才算跑够 */
  const cumPlot = (cum) => {
    const W = 520, H = 150, L = 48, R = 14, T = 14, B = 26;
    const ymin = Math.min.apply(null, cum), ymax = Math.max.apply(null, cum);
    const pad = (ymax - ymin) * 0.25 || 0.5;
    const X = (i) => L + (i / Math.max(1, cum.length - 1)) * (W - L - R);
    const Y = (v) => T + (1 - (v - (ymin - pad)) / ((ymax + pad) - (ymin - pad))) * (H - T - B);
    let d = '';
    cum.forEach((v, i) => { d += (i ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(v).toFixed(1) + ' '; });
    let g = '<g font-size="10.5" fill="#7a8699">';
    g += '<line x1="' + L + '" y1="' + Y(cum[cum.length - 1]) + '" x2="' + (W - R) + '" y2="'
      + Y(cum[cum.length - 1]) + '" stroke="#eef1f6" stroke-dasharray="3 3"/>';
    g += '<path d="' + d + '" fill="none" stroke="#2F6BFF" stroke-width="1.8"/>';
    g += '<text x="' + (L - 6) + '" y="' + (Y(ymax) + 4) + '" text-anchor="end">' + ymax.toFixed(1) + '</text>';
    g += '<text x="' + (L - 6) + '" y="' + (Y(ymin) + 4) + '" text-anchor="end">' + ymin.toFixed(1) + '</text>';
    g += '<text x="' + ((W + L) / 2) + '" y="' + (H - 8) + '" text-anchor="middle">累计平均 ΔG（沿轨迹）</text></g>';
    return '<svg class="mb-svg" viewBox="0 0 ' + W + ' ' + H + '">' + g + '</svg>';
  };

  const paint = (r) => {
    const rows = r.rows.map((x) => '<tr><td class="mb-n">' + esc(x.name) + '</td><td>' + x.kind
      + '</td><td>' + x.mean + '</td><td>' + x.sd + '</td><td>' + x.sem + '</td></tr>').join('');
    const unc = r.uncertainty;
    const reps = unc.replica_means
      ? '<div class="mb-sec">各次重复的 ΔG（kcal/mol）</div><div class="row" style="gap:8px;flex-wrap:wrap">'
        + unc.replica_means.map((v, i) => '<span class="mb-chip">#' + (i + 1) + ' ' + v + '</span>').join('') + '</div>'
      : '';
    const cmp = r.compare ? '<div class="mb-cmp"><div class="mb-sec">两配体比较</div>'
      + '<table class="mb-tbl"><thead><tr><th></th><th>ΔG</th><th>Kd</th></tr></thead><tbody>'
      + '<tr><td>配体 A</td><td>' + r.compare.a + '</td><td>' + r.kd.kd_label + '</td></tr>'
      + '<tr><td>配体 B</td><td>' + r.compare.b + '</td><td>' + r.compare.kd_b + '</td></tr></tbody></table>'
      + '<div class="sub" style="margin-top:6px">ΔΔG = ' + r.compare.ddg + ' kcal/mol → '
      + (r.compare.fold ? '相差 ' + r.compare.fold + ' 倍' : '倍数超出显示范围')
      + '；' + (r.compare.better === '相同' ? '两者相当' : ('配体 ' + r.compare.better + ' 更紧')) + '</div></div>' : '';

    $('#mb-out').innerHTML = ''
      + '<div class="card tight" data-task="mdbind" style="margin-top:12px">'
      + '  <div class="row spread"><b>③ 结果</b><span class="sub">' + r.n_frames + ' 帧'
      + (r.n_reps ? ' · ' + r.n_reps + ' 次重复' : '') + ' · ' + r.temp + ' K</span></div>'
      + kpi([['ΔG kcal/mol', r.dg.toFixed(2)],
        ['95% CI', r.ci[0] + ' ~ ' + r.ci[1]],
        ['Kd', r.kd.kd_label],
        ['pKd', r.kd.pKd]])
      + '<div class="mb-warn">不确定度用 <b>' + esc(unc.label) + '</b> = ' + unc.sem
      + ' kcal/mol。<span class="sub">逐帧 SEM 只有 ' + r.sem_frame + ' 却常被当成误差棒写进文章 —— 那是把自相关当独立样本。</span></div>'
      + '<div class="mb-two">'
      + '  <div><div class="mb-sec">能量分解（kcal/mol）</div>'
      + '  <table class="mb-tbl"><thead><tr><th>项</th><th>类型</th><th>均值</th><th>SD</th><th>SEM</th></tr></thead>'
      + '  <tbody>' + rows + '</tbody></table>'
      + '  <div class="sub" style="margin-top:6px">ΔG = 能量项之和 + 熵罚；分项之间大量抵消（EEL 与 EGB 常互相抵消 40–60），'
      + '  所以只看单项很容易讲错故事。</div></div>'
      + '  <div><div class="mb-sec">收敛性</div>' + cumPlot(r.convergence.cum)
      + '  <div class="sub">前后半段均值差 ' + r.convergence.drift + ' kcal/mol · '
      + (r.convergence.plateau ? '已走平' : '<b style="color:#C0392B">仍在漂移，采样不足</b>')
      + '</div>' + reps + cmp + '</div>'
      + '</div>'
      + '<ul class="mb-notes">' + r.notes.map((x) => '<li>' + esc(x) + '</li>').join('') + '</ul>'
      + '<div class="sub" style="margin-top:8px;line-height:1.8">' + esc(r.caveat) + '</div>'
      + '</div>'
      + '<div class="card tight" style="margin-top:12px"><details class="mb-method">'
      + '<summary>方法依据与边界（点开）</summary><div class="mb-mtd">'
      + '<p><b>ΔG 的两条路径</b>：MM/PBSA 走「气相 MM 能 + 隐式溶剂化 − 熵」；'
      + 'MM/GBSA 把 PB 换成广义 Born，快但更粗。两者都假设单轨迹（single trajectory），'
      + '即复合物、受体、配体的构象取自同一条轨迹。</p>'
      + '<p><b>熵罚</b>：正规做法是 quasi-harmonic 或 normal mode 估 −TΔS，代价大；'
      + '若表里有 TdS 列就按熵罚相加，没有就说明「未计熵」，此时 ΔG 系统性偏负 5–15 kcal/mol。</p>'
      + '<p><b>不确定度</b>：帧间自相关使逐帧 SEM 失去意义。可用的三个层次，'
      + '可靠性从高到低是：多次独立重复之间 > 分块平均 > 逐帧（不要用）。</p>'
      + '<p><b>ΔG 与 Kd</b>：Kd = exp(ΔG/RT)，R=1.987×10⁻³ kcal·mol⁻¹·K⁻¹。'
      + 'ΔG 每降低 1 kcal/mol，亲和力约提高 5 倍（298 K）。</p>'
      + '<p><b>出处</b>：《计算机辅助药物设计与 Amber 分子动力学模拟》第三篇（MM/PBSA、能量分解、结合自由能与 Kd）。</p>'
      + '</div></details></div>';

    const out = $('#mb-out');
    if (out && typeof out.scrollIntoView === 'function') out.scrollIntoView({ block: 'start', behavior: 'smooth' });
  };

  const run = async () => {
    if (S.busy) return;
    const csv = ($('#mb-csv').value || '').trim();
    if (!csv) { toast('先贴能量分解表或载入示例', true); return; }
    S.busy = true;
    $('#mb-st').textContent = '计算中…';
    try {
      const body = {
        csv,
        csv_b: ($('#mb-csvb').value || '').trim(),
        temp: parseFloat($('#mb-temp').value) || 298.15,
        blocks: parseInt($('#mb-blk').value, 10) || 5,
      };
      const hac = parseInt($('#mb-hac').value, 10);
      if (!isNaN(hac) && hac > 0) body.heavy_atoms = hac;
      const d = await api('/api/tools/md-bind/run', { method: 'POST', body: JSON.stringify(body) });
      S.res = d;
      paint(d);
      $('#mb-st').textContent = '完成 · ΔG=' + d.dg.toFixed(2) + ' · Kd≈' + d.kd.kd_label;
    } catch (e) {
      $('#mb-st').textContent = '失败';
      toast(e.message, true);
    } finally {
      S.busy = false;
    }
  };

  $('#mb-back').onclick = () => { location.hash = '#/market?sec=analysis'; };
  $('#mb-demo').onclick = async () => {
    try {
      const d = await api('/api/tools/md-bind/demo');
      $('#mb-csv').value = d.csv;
      $('#mb-hac').value = 32;
      if (d.note) toast(d.note);
    } catch (e) { toast(e.message, true); }
  };
  $('#mb-pick').onclick = () => $('#mb-file').click();
  $('#mb-file').onchange = () => {
    const f = $('#mb-file').files && $('#mb-file').files[0];
    if (!f) return;
    const rd = new FileReader();
    rd.onload = () => { $('#mb-csv').value = String(rd.result || ''); toast('已读入 ' + f.name); };
    rd.readAsText(f, 'utf-8');
  };
  $('#mb-run').onclick = run;

  api('/api/tools/md-bind/manifest').then((d) => {
    if (d && d.note) $('#mb-set').textContent = 'ΔG = 能量项之和 + 熵罚';
  }).catch(() => { /* 提示性信息 */ });
};
