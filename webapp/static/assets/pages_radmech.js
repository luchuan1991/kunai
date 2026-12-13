/* 影像组学 ↔ 生物机制：把「影像表型」接到「生物学过程」上。
 *
 * 三件事：影像特征 × 基因 的关联扫描（FDR）、机制轴评分（基因集 z 均值）、
 * 可选结局的单因素 AUC 与机制轴组间差异。关联不是机制，这句话在页面上出现两次。
 */

Pages.radMech = function (view) {
  setTitle('影像组学 ↔ 生物机制',
    '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / 影像-机制关联', 'radiomics');

  const S = { rad: '', expr: '', res: null, busy: false };

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px;align-items:flex-start">'
    + '    <div style="min-width:0">'
    + '      <div class="row" style="gap:8px;align-items:center">'
    + '        <b style="font-size:17px">影像组学 ↔ 生物机制</b>'
    + '        <span class="badge" style="background:#EAF1FF;color:#2F80ED">本地计算 · 关联扫描 + 机制轴</span>'
    + '      </div>'
    + '      <div class="sub" style="margin-top:8px;line-height:1.8;max-width:880px">'
    + '        同一批病人的影像组学特征与基因表达：先扫「哪些影像特征和哪些基因一起动」并做 FDR 校正，'
    + '        再把基因压成几条<b>机制轴</b>（增殖 / EMT / 缺氧 / 干扰素…），'
    + '        最后给出「哪个影像特征最像哪条通路」—— 这就是能写进讨论的那一句，但它仍是相关。'
    + '      </div>'
    + '    </div>'
    + '    <button class="btn sm ghost" id="rm-back">← 返回分析工具</button>'
    + '  </div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>① 两份数据</b><span class="sub" id="rm-hint">还没有数据</span></div>'
    + '  <div class="row" style="gap:8px;margin-top:10px;flex-wrap:wrap">'
    + '    <button class="btn sm" id="rm-demo">载入示例数据</button>'
    + '    <input type="file" id="rm-frad" accept=".csv,.tsv,.txt" hidden>'
    + '    <button class="btn sm ghost" id="rm-pickrad">选影像 CSV</button>'
    + '    <input type="file" id="rm-fexp" accept=".csv,.tsv,.txt" hidden>'
    + '    <button class="btn sm ghost" id="rm-pickexp">选表达 CSV</button>'
    + '    <span class="sub">首行表头，第一列样本 ID；两份必须是同一套 ID</span>'
    + '  </div>'
    + '  <div class="rm-two">'
    + '    <label class="rm-fl">影像组学特征<textarea id="rm-rad" class="rm-ta" rows="4" '
      + 'placeholder="ID,shape_1,firstorder_1,...&#10;P001,0.31,-0.22,..."></textarea></label>'
    + '    <label class="rm-fl">基因表达（行=样本，列=基因 Symbol）<textarea id="rm-exp" class="rm-ta" rows="4" '
      + 'placeholder="ID,TP53,MKI67,...&#10;P001,8.12,6.40,..."></textarea></label>'
    + '  </div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>② 参数</b><span class="sub" id="rm-set"></span></div>'
    + '  <div class="row" style="gap:12px;margin-top:10px;flex-wrap:wrap;align-items:center">'
    + '    <span class="sub">影像特征取变异最大的</span><input class="rm-num" id="rm-toprad" value="40">'
    + '    <span class="sub">基因取</span><input class="rm-num" id="rm-topgene" value="2000">'
    + '    <span class="sub">FDR 阈值</span><input class="rm-num" id="rm-q" value="0.05">'
    + '  </div>'
    + '  <div class="sub" style="margin-top:8px">可选：二分类结局（0/1，逗号分隔，顺序与样本 ID 一致）——'
    + '填了就顺带算每个影像特征的单因素 AUC 与机制轴的组间差异。</div>'
    + '  <textarea id="rm-labels" class="rm-ta" rows="2" placeholder="0,1,0,1,..."></textarea>'
    + '  <div class="row" style="gap:10px;margin-top:12px;align-items:center">'
    + '    <button class="btn" id="rm-run">开始分析</button>'
    + '    <span class="sub" id="rm-st"></span>'
    + '  </div>'
    + '</div>'

    + '<div id="rm-out"></div>';

  const readPair = () => {
    const r = $('#rm-rad').value.trim();
    const e = $('#rm-exp').value.trim();
    S.rad = r; S.expr = e;
    const nrow = (t) => Math.max(0, t.split('\n').filter((x) => x.trim()).length - 1);
    $('#rm-hint').textContent = (r && e)
      ? ('影像 ' + nrow(r) + ' 行 · 表达 ' + nrow(e) + ' 行')
      : '还没有数据';
  };

  const heatSvg = (axes, mechs) => {
    /* 只画前 12 个影像特征 × 全部机制轴的 ρ 热图：字少、能看出成块的机制 */
    const feats = [];
    axes.forEach((a) => { if (!feats.includes(a.feature)) feats.push(a.feature); });
    const F = feats.slice(0, 12);
    const W = 560, cellW = Math.min(64, (W - 150) / Math.max(1, mechs.length)), cellH = 22;
    const H = 34 + F.length * cellH;
    const get = (f, m) => {
      const hit = axes.find((a) => a.feature === f && a.axis === m);
      return hit ? hit.rho : 0;
    };
    const color = (v) => {
      const a = Math.min(1, Math.abs(v) / 0.8);
      return v >= 0 ? 'rgba(47,107,255,' + a.toFixed(2) + ')' : 'rgba(232,103,43,' + a.toFixed(2) + ')';
    };
    let g = '<g font-size="10.5" fill="#64748b">';
    mechs.forEach((m, j) => {
      g += '<text x="' + (150 + j * cellW + cellW / 2) + '" y="20" text-anchor="middle">' + esc(m.slice(0, 5)) + '</text>';
    });
    F.forEach((f, i) => {
      g += '<text x="142" y="' + (34 + i * cellH + 15) + '" text-anchor="end">' + esc(f) + '</text>';
      mechs.forEach((m, j) => {
        const v = get(f, m);
        g += '<rect x="' + (150 + j * cellW) + '" y="' + (34 + i * cellH) + '" width="' + (cellW - 2)
          + '" height="' + (cellH - 2) + '" rx="3" fill="' + color(v) + '"/>';
        if (Math.abs(v) >= 0.35) {
          g += '<text x="' + (150 + j * cellW + cellW / 2) + '" y="' + (34 + i * cellH + 14)
            + '" text-anchor="middle" fill="#fff" font-size="9.5">' + v.toFixed(2) + '</text>';
        }
      });
    });
    return '<svg class="rm-svg" viewBox="0 0 ' + W + ' ' + Math.max(120, H) + '">' + g + '</g></svg>';
  };

  const paint = (r) => {
    const rows = r.top_pairs.map((x) => '<tr>'
      + '<td class="rm-n">' + esc(x.feature) + '</td><td>' + esc(x.gene) + '</td>'
      + '<td>' + x.rho + '</td><td>' + x.q + '</td>'
      + '<td class="' + (x.sig ? 'rm-ok' : 'sub') + '">' + (x.sig ? '✓' : '—') + '</td></tr>').join('');
    const axes = r.axes.map((x) => '<tr><td class="rm-n">' + esc(x.feature) + '</td>'
      + '<td>' + esc(x.axis) + '</td><td>' + x.rho + '</td><td>' + x.q + '</td></tr>').join('');
    const cov = r.coverage.map((c) => '<tr><td>' + esc(c.set) + '</td><td>' + c.hit + ' / ' + c.total
      + '</td><td class="' + (c.hit >= 5 ? 'rm-ok' : 'rm-warn') + '">'
      + (c.hit >= 5 ? '可用' : '覆盖太少') + '</td></tr>').join('');
    const top = r.axes[0];
    let outcome = '';
    if (r.outcome) {
      const auc = r.outcome.top_auc.map((x) => '<tr><td class="rm-n">' + esc(x.feature) + '</td><td>'
        + x.auc + '</td></tr>').join('');
      const dif = r.outcome.mechanism_diff.map((x) => '<tr><td>' + esc(x.axis) + '</td><td>'
        + x.mean_pos + '</td><td>' + x.mean_neg + '</td><td>' + x.smd + '</td></tr>').join('');
      outcome = '<div class="rm-two" style="margin-top:6px">'
        + '<div><div class="rm-sec">结局相关最强的影像特征（AUC）</div>'
        + '<table class="rm-tbl"><thead><tr><th>特征</th><th>AUC</th></tr></thead><tbody>' + auc + '</tbody></table>'
        + '<div class="sub">' + r.outcome.n_pos + ' 阳性 / ' + r.outcome.n_neg + ' 阴性</div></div>'
        + '<div><div class="rm-sec">机制轴的组间差异（SMD）</div>'
        + '<table class="rm-tbl"><thead><tr><th>机制轴</th><th>阳性均值</th><th>阴性均值</th><th>SMD</th></tr></thead>'
        + '<tbody>' + dif + '</tbody></table></div></div>';
    }

    $('#rm-out').innerHTML = ''
      + '<div class="card tight" data-task="radmech" style="margin-top:12px">'
      + '  <div class="row spread"><b>③ 结果</b><span class="sub">' + r.n + ' 例 · 影像 '
      + r.used_rad + ' / ' + r.n_rad + ' 个特征 · 基因 ' + r.used_gene + ' / ' + r.n_gene + '</span></div>'
      + '  <div class="rm-kpi">'
      + '    <div><span>检验对数</span><b>' + r.tested + '</b></div>'
      + '    <div><span>FDR 显著</span><b>' + r.significant + '</b></div>'
      + '    <div><span>显著占比</span><b>' + r.sig_pct + '%</b></div>'
      + '    <div><span>最强机制轴</span><b>' + (top ? esc(top.axis) : '—') + '</b></div>'
      + '  </div>'
      + '  <div class="rm-two">'
      + '    <div><div class="rm-sec">影像特征 × 基因（按 |ρ| 排序）</div>'
      + '      <table class="rm-tbl"><thead><tr><th>影像特征</th><th>基因</th><th>ρ</th><th>q</th><th>显著</th></tr></thead>'
      + '      <tbody>' + rows + '</tbody></table></div>'
      + '    <div><div class="rm-sec">影像特征 × 机制轴</div>'
      + '      <table class="rm-tbl"><thead><tr><th>影像特征</th><th>机制轴</th><th>ρ</th><th>q</th></tr></thead>'
      + '      <tbody>' + axes + '</tbody></table></div>'
      + '  </div>'
      + '  <div class="rm-sec">机制热图（ρ，蓝正橙负）</div>' + heatSvg(r.axes, r.mechanisms)
      + outcome
      + '  <div class="rm-sec">基因集覆盖度</div>'
      + '  <table class="rm-tbl"><thead><tr><th>机制轴</th><th>命中/基因数</th><th>状态</th></tr></thead>'
      + '  <tbody>' + cov + '</tbody></table>'
      + '  <ul class="rm-notes">' + r.notes.map((x) => '<li>' + esc(x) + '</li>').join('') + '</ul>'
      + '  <div class="sub" style="margin-top:8px">' + esc(r.caveat) + '</div>'
      + '</div>' + methodCard();

    const out = $('#rm-out');
    if (out && typeof out.scrollIntoView === 'function') out.scrollIntoView({ block: 'start', behavior: 'smooth' });
  };

  const methodCard = () => ''
    + '<div class="card tight" style="margin-top:12px"><details class="rm-method">'
    + '<summary>方法依据与边界（点开）</summary><div class="rm-mtd">'
    + '<p><b>关联扫描</b>：先按变异度取前 N 个影像特征与基因（避免上万次检验），'
    + '做 Spearman 相关（秩变换后 Pearson），Fisher z 求 p，Benjamini–Hochberg 控制 FDR。'
    + '影像组学特征通常偏态，用秩相关比 Pearson 稳。</p>'
    + '<p><b>机制轴</b>：把每条通路的基因表达 z 标准化后取均值（ssGSEA 的简化版），'
    + '得到一个「这条通路在该病人身上有多活跃」的分数，再与影像特征求相关。'
    + '这一步把「几百个基因」压成「几条生物学过程」，才好在讨论里写。</p>'
    + '<p><b>不能说什么</b>：ρ 显著只说明同时变化。要谈机制，需要干预实验、空间转录组、'
    + '或孟德尔随机化；影像特征与基因表达还可能同受肿瘤纯度、坏死、扫描参数驱动 —— '
    + '这些混杂不校正，结论很容易被审稿人一句「这是纯度效应」打掉。</p>'
    + '<p><b>基因集</b>：内置的是教科书级 marker 示例；正式分析请换成 MSigDB Hallmark、GO-BP 或 KEGG，'
    + '并在方法里写清版本与来源。</p>'
    + '<p><b>出处</b>：《影像组学+生物机制深度研究指南》第一、二篇（范式演进、放射基因组学、机制验证金字塔）。</p>'
    + '</div></details></div>';

  /* 绑定 */
  $('#rm-back').onclick = () => { location.hash = '#/market?sec=analysis'; };
  ['rm-rad', 'rm-exp'].forEach((id) => {
    $('#' + id).oninput = readPair;
  });
  $('#rm-pickrad').onclick = () => $('#rm-frad').click();
  $('#rm-pickexp').onclick = () => $('#rm-fexp').click();
  $('#rm-frad').onchange = () => {
    const f = $('#rm-frad').files && $('#rm-frad').files[0];
    if (!f) return;
    const rd = new FileReader();
    rd.onload = () => { $('#rm-rad').value = String(rd.result || ''); readPair(); toast('影像：' + f.name); };
    rd.readAsText(f, 'utf-8');
  };
  $('#rm-fexp').onchange = () => {
    const f = $('#rm-fexp').files && $('#rm-fexp').files[0];
    if (!f) return;
    const rd = new FileReader();
    rd.onload = () => { $('#rm-exp').value = String(rd.result || ''); readPair(); toast('表达：' + f.name); };
    rd.readAsText(f, 'utf-8');
  };
  $('#rm-demo').onclick = async () => {
    try {
      const d = await api('/api/tools/rad-mech/demo');
      $('#rm-rad').value = d.rad_csv;
      $('#rm-exp').value = d.expr_csv;
      readPair();
      toast('示例：shape_1–3 对应「细胞增殖」，shape_4–6 对应「缺氧」');
    } catch (e) { toast(e.message, true); }
  };
  $('#rm-run').onclick = async () => {
    if (S.busy) return;
    readPair();
    if (!S.rad || !S.expr) { toast('两份数据都要有：影像特征 + 表达谱', true); return; }
    S.busy = true;
    $('#rm-st').textContent = '分析中…';
    try {
      const body = {
        rad_csv: S.rad, expr_csv: S.expr,
        top_rad: parseInt($('#rm-toprad').value, 10) || 40,
        top_gene: parseInt($('#rm-topgene').value, 10) || 2000,
        q: parseFloat($('#rm-q').value) || 0.05,
      };
      const lab = ($('#rm-labels').value || '').trim();
      if (lab) body.labels = lab;
      const d = await api('/api/tools/rad-mech/run', { method: 'POST', body: JSON.stringify(body) });
      S.res = d;
      paint(d);
      $('#rm-st').textContent = '完成 · ' + d.n + ' 例 · 显著 ' + d.significant + ' 对';
    } catch (e) {
      $('#rm-st').textContent = '失败';
      toast(e.message, true);
    } finally {
      S.busy = false;
    }
  };

  api('/api/tools/rad-mech/manifest').then((d) => {
    if (d && d.mechanisms) $('#rm-set').textContent = d.mechanisms.length + ' 条内置机制轴';
  }).catch(() => { /* 提示性信息，拿不到不影响手填 */ });
};
