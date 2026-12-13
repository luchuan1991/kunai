/* 因果效应估计：把《因果推断与机器学习》第 6—7、11、17 章的五种估计量做成一个页面。
 *
 * 一件必须摆在最前面的事：这页只解决「给定协变量、可忽略性成立」之后的估计问题。
 * DAG 画错、时依混杂、选择偏倚，换多少估计量都救不回来 —— 所以「方法依据」里把假设写死。
 */

Pages.causalEff = function (view) {
  setTitle('因果效应估计',
    '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / 因果效应估计', 'stats');

  const S = { csv: '', cols: [], treat: '', outcome: '', covars: [], res: null, busy: false };

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px;align-items:flex-start">'
    + '    <div style="min-width:0">'
    + '      <div class="row" style="gap:8px;align-items:center">'
    + '        <b style="font-size:17px">因果效应估计</b>'
    + '        <span class="badge" style="background:#EAF1FF;color:#2F80ED">本地计算 · IPW / PSM / AIPW</span>'
    + '      </div>'
    + '      <div class="sub" style="margin-top:8px;line-height:1.8;max-width:880px">'
    + '        同一份数据，五个估计量并排算：未调整差异、回归调整、IPW、AIPW、PSM。'
    + '        顺带给出加权前后的标准化均差、倾向得分重叠与 E-value —— '
    + '        <b>「换个方法结论变不变」比单个 P 值有用得多</b>。'
    + '      </div>'
    + '    </div>'
    + '    <button class="btn sm ghost" id="ce-back">← 返回分析工具</button>'
    + '  </div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>① 数据</b><span class="sub" id="ce-hint">还没有数据</span></div>'
    + '  <div class="row" style="gap:8px;margin-top:10px;flex-wrap:wrap">'
    + '    <button class="btn sm" id="ce-demo">载入示例数据</button>'
    + '    <input type="file" id="ce-file" accept=".csv,.tsv,.txt" hidden>'
    + '    <button class="btn sm ghost" id="ce-pick">选择 CSV</button>'
    + '    <button class="btn sm ghost" id="ce-clear">清空</button>'
    + '    <span class="sub">首行表头；处理变量 0/1，结局可连续或 0/1，其余列当候选协变量</span>'
    + '  </div>'
    + '  <textarea id="ce-csv" class="ce-ta" rows="5" placeholder="ID,age,egfr,bmi,treat,y&#10;S001,62.1,55.3,24.0,1,7.42"></textarea>'
    + '  <div id="ce-map" style="margin-top:10px"></div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>② 估计设置</b><span class="sub" id="ce-set"></span></div>'
    + '  <div class="row" style="gap:12px;margin-top:10px;flex-wrap:wrap;align-items:center">'
    + '    <span class="sub">Bootstrap 次数</span><input class="ce-num" id="ce-boot" value="200">'
    + '    <span class="sub">随机种子</span><input class="ce-num" id="ce-seed" value="42">'
    + '    <span class="sub">协变量：在上面的候选里点选</span>'
    + '  </div>'
    + '  <div class="row" style="gap:10px;margin-top:12px;align-items:center">'
    + '    <button class="btn" id="ce-run">开始估计</button>'
    + '    <span class="sub" id="ce-st"></span>'
    + '  </div>'
    + '</div>'

    + '<div id="ce-out"></div>';

  /* ---------------- ① 列映射 ---------------- */
  const paintMap = () => {
    const box = $('#ce-map');
    if (!box) return;
    if (!S.cols.length) { box.innerHTML = ''; return; }
    const opts = (sel) => S.cols.map((c) => '<option value="' + esc(c) + '"'
      + (c === sel ? ' selected' : '') + '>' + esc(c) + '</option>').join('');
    box.innerHTML = ''
      + '<div class="ce-map">'
      + '  <label class="ce-fl">处理变量<select id="ce-treat">' + opts(S.treat || S.cols[0]) + '</select></label>'
      + '  <label class="ce-fl">结局变量<select id="ce-outc">' + opts(S.outcome || S.cols[1] || S.cols[0]) + '</select></label>'
      + '</div>'
      + '<div class="sub" style="margin:10px 0 6px">协变量（点选；不选就只算未调整差异）：</div>'
      + '<div class="ce-chips">' + S.cols.filter((c) => c !== S.treat && c !== S.outcome)
        .map((c) => '<button class="ce-chip' + (S.covars.includes(c) ? ' on' : '') + '" data-cov="'
          + esc(c) + '">' + esc(c) + '</button>').join('') + '</div>';
    /* 选完处理/结局后，同名的那一列不该还留在协变量里 */
    S.covars = S.covars.filter((c) => c !== S.treat && c !== S.outcome);
    $('#ce-treat').onchange = (e) => { S.treat = e.target.value; paintMap(); };
    $('#ce-outc').onchange = (e) => { S.outcome = e.target.value; paintMap(); };
    $$('#ce-map .ce-chip').forEach((b) => {
      b.onclick = () => {
        const c = b.getAttribute('data-cov');
        const at = S.covars.indexOf(c);
        if (at >= 0) S.covars.splice(at, 1); else S.covars.push(c);
        b.classList.toggle('on', S.covars.includes(c));
        $('#ce-set').textContent = S.covars.length ? (S.covars.length + ' 个协变量') : '无协变量';
      };
    });
    $('#ce-set').textContent = S.covars.length ? (S.covars.length + ' 个协变量') : '无协变量';
  };

  const readCsv = (text) => {
    S.csv = text;
    const delim = text.indexOf('\t') >= 0 ? '\t' : ',';
    const lines = text.split('\n').filter((l) => l.trim());
    const head = (lines[0] || '').split(delim).map((x) => x.trim()).filter(Boolean);
    /* 只把「看起来是数值」的列放进候选：样本 ID（S0001 这种）当协变量没有意义，
     * 后端也会直接报「列不存在」——这里先挡掉，别让人点了才报错。 */
    const sample = lines.slice(1, 6);
    S.cols = head.filter((h, i) => sample.length === 0
      || sample.some((ln) => {
        const v = (ln.split(delim)[i] || '').trim();
        return v !== '' && !Number.isNaN(parseFloat(v));
      }));
    if (!S.treat || !head.includes(S.treat)) S.treat = head[0] || '';
    if (!S.outcome || !head.includes(S.outcome)) S.outcome = head[1] || head[0] || '';
    const n = Math.max(0, text.split('\n').filter((l) => l.trim()).length - 1);
    $('#ce-hint').textContent = n ? (n + ' 行 · ' + head.length + ' 列') : '还没有数据';
    paintMap();
  };

  /* ---------------- ③ 结果 ---------------- */
  const loveSvg = (bal) => {
    const W = 460, rowH = 22, padL = 96, padR = 18, padT = 22;
    const H = padT + bal.length * rowH + 22;
    const maxAbs = Math.max(0.2, Math.min(1.2, Math.max.apply(null,
      bal.map((b) => Math.max(Math.abs(b.smd_before), Math.abs(b.smd_after)))) * 1.15));
    const x = (v) => padL + (v + maxAbs) / (2 * maxAbs) * (W - padL - padR);
    const rows = bal.map((b, i) => {
      const y0 = padT + i * rowH + rowH / 2;
      return '<text x="' + (padL - 8) + '" y="' + (y0 + 4) + '" font-size="11" text-anchor="end" fill="#64748b">'
        + esc(b.var) + '</text>'
        + '<circle cx="' + x(b.smd_before).toFixed(1) + '" cy="' + (y0 - 3) + '" r="3.2" fill="#C0392B" fill-opacity="0.75"/>'
        + '<circle cx="' + x(b.smd_after).toFixed(1) + '" cy="' + (y0 + 3) + '" r="3.2" fill="#1E8E3E" fill-opacity="0.85"/>';
    }).join('');
    const band = '<rect x="' + x(-0.1) + '" y="' + (padT - 6) + '" width="' + (x(0.1) - x(-0.1))
      + '" height="' + (bal.length * rowH + 6) + '" fill="#EEF3FF"/>'
      + '<line x1="' + x(0) + '" y1="' + (padT - 6) + '" x2="' + x(0) + '" y2="'
      + (padT + bal.length * rowH) + '" stroke="#cfd8e6" stroke-dasharray="3 3"/>';
    return '<svg class="ce-svg" viewBox="0 0 ' + W + ' ' + H + '">' + band + rows
      + '<circle cx="' + (padL + 4) + '" cy="' + (H - 8) + '" r="3.2" fill="#C0392B" fill-opacity="0.75"/>'
      + '<text x="' + (padL + 12) + '" y="' + (H - 4) + '" font-size="10.5" fill="#64748b">加权前</text>'
      + '<circle cx="' + (padL + 58) + '" cy="' + (H - 8) + '" r="3.2" fill="#1E8E3E" fill-opacity="0.85"/>'
      + '<text x="' + (padL + 66) + '" y="' + (H - 4) + '" font-size="10.5" fill="#64748b">加权后</text>'
      + '<text x="' + (W - padR) + '" y="' + (H - 4) + '" font-size="10.5" text-anchor="end" fill="#94a3b8">'
      + '灰带 = |SMD| &lt; 0.1</text></svg>';
  };

  const psSvg = (ov) => {
    const bins = 14, W = 460, H = 150, pad = 26;
    const all = ov.ps_treat.concat(ov.ps_ctrl);
    const lo = 0, hi = 1;
    const hist = (arr) => {
      const h = new Array(bins).fill(0);
      arr.forEach((v) => { const i = Math.min(bins - 1, Math.max(0, Math.floor(v * bins))); h[i] += 1; });
      return h;
    };
    const h1 = hist(ov.ps_treat), h0 = hist(ov.ps_ctrl);
    const mx = Math.max.apply(null, h1.concat(h0)) || 1;
    const bw = (W - pad * 2) / bins;
    const bars = (h, color, off) => h.map((v, i) => {
      const bh = (v / mx) * (H - pad * 2);
      return '<rect x="' + (pad + i * bw).toFixed(1) + '" y="' + (H - pad - bh + off).toFixed(1)
        + '" width="' + (bw - 1.5).toFixed(1) + '" height="' + Math.max(0.6, bh).toFixed(1)
        + '" fill="' + color + '" fill-opacity="0.55"/>';
    }).join('');
    return '<svg class="ce-svg" viewBox="0 0 ' + W + ' ' + H + '">'
      + '<line x1="' + pad + '" y1="' + (H - pad) + '" x2="' + (W - pad) + '" y2="' + (H - pad) + '" stroke="#dfe5ef"/>'
      + bars(h1, '#2F6BFF', 0) + bars(h0, '#E8672B', 0)
      + '<text x="' + pad + '" y="' + (H - 6) + '" font-size="10.5" fill="#64748b">倾向得分 0</text>'
      + '<text x="' + (W - pad) + '" y="' + (H - 6) + '" font-size="10.5" text-anchor="end" fill="#64748b">1</text>'
      + '<text x="' + pad + '" y="14" font-size="10.5" fill="#2F6BFF">■ 处理组</text>'
      + '<text x="' + (pad + 62) + '" y="14" font-size="10.5" fill="#E8672B">■ 对照组</text>'
      + '<text x="' + (W - pad) + '" y="14" font-size="10.5" text-anchor="end" fill="#94a3b8">'
      + (all.length > 0 ? (ov.out_of_range + ' 例贴边') : '') + '</text></svg>';
  };

  const paintResult = (r) => {
    const rows = r.rows.map((x) => '<tr class="' + (x.key === 'aipw' ? 'ce-hl' : '') + '">'
      + '<td class="ce-td-n">' + esc(x.name) + '</td>'
      + '<td>' + (x.est == null ? '—' : x.est) + '</td>'
      + '<td>' + (x.lo == null ? '—' : '[' + x.lo + ', ' + x.hi + ']') + '</td>'
      + '<td>' + (x.se == null ? '—' : x.se) + '</td>'
      + '<td class="sub">' + (x.err ? esc(x.err) : (x.n_boot || '')) + '</td></tr>').join('');
    const bal = r.balance.map((b) => '<tr><td class="ce-td-n">' + esc(b.var) + '</td><td>'
      + b.smd_before + '</td><td class="' + (b.balanced ? 'ce-ok' : 'ce-bad') + '">' + b.smd_after
      + '</td></tr>').join('');
    const main = r.rows.find((x) => x.key === 'aipw') || {};
    $('#ce-out').innerHTML = ''
      + '<div class="card tight" data-task="causal" style="margin-top:12px">'
      + '  <div class="row spread"><b>③ 估计结果</b><span class="sub">' + r.n + ' 例（处理 '
      + r.n_treat + ' / 对照 ' + r.n_ctrl + '）· 结局' + (r.outcome_binary ? '二分类' : '连续')
      + ' · bootstrap ' + r.boot + ' 次</span></div>'
      + '  <div class="ce-kpi">'
      + '    <div><span>AIPW 效应</span><b>' + (main.est == null ? '—' : main.est) + '</b></div>'
      + '    <div><span>95% CI</span><b>' + (main.lo == null ? '—' : main.lo + ' ~ ' + main.hi) + '</b></div>'
      + '    <div><span>最大 |SMD|（加权后）</span><b>' + Math.max.apply(null,
        r.balance.map((b) => Math.abs(b.smd_after))).toFixed(3) + '</b></div>'
      + '    <div><span>E-value</span><b>' + r.evalue.evalue + '</b></div>'
      + '  </div>'
      + '  <div class="ce-sec-h">五种估计量</div>'
      + '  <table class="ce-tbl"><thead><tr><th>方法</th><th>估计值</th><th>95% CI</th><th>SE</th><th>有效重复</th></tr></thead>'
      + '  <tbody>' + rows + '</tbody></table>'
      + '  <div class="sub" style="margin-top:6px">AIPW 行高亮：它只要倾向得分模型或结局模型有一个对，就一致；'
      + '所以通常把它当主分析，其余当敏感性分析。</div>'
      + '  <div class="ce-two">'
      + '    <div><div class="ce-sec-h">协变量平衡（Love plot）</div>' + loveSvg(r.balance)
      + '      <table class="ce-tbl"><thead><tr><th>协变量</th><th>SMD 前</th><th>SMD 后</th></tr></thead>'
      + '      <tbody>' + bal + '</tbody></table></div>'
      + '    <div><div class="ce-sec-h">倾向得分重叠</div>' + psSvg(r.overlap)
      + '      <div class="sub" style="margin-top:8px">两组分布要重叠；若处理组集中在高分端、对照组集中在低分端，'
      + '说明共同支撑差，效应估计只能靠模型外推。</div>'
      + '      <div class="ce-sec-h">未测混杂敏感性</div>'
      + '      <div class="ce-note">E-value = <b>' + r.evalue.evalue + '</b>：'
      + '未测混杂与处理、结局的关联强度都要达到 RR≈' + r.evalue.rr + '（标准化 d=' + r.evalue.d
      + '）才能把这点效应完全解释掉。<br>换句话说，需要一个相当强的未测混杂才能推翻结论。</div>'
      + '    </div>'
      + '  </div>'
      + '  <ul class="ce-notes">' + r.notes.map((x) => '<li>' + esc(x) + '</li>').join('') + '</ul>'
      + '  <div class="sub" style="margin-top:8px">' + esc(r.caveat) + '</div>'
      + '</div>' + methodCard();

    const out = $('#ce-out');
    if (out && typeof out.scrollIntoView === 'function') out.scrollIntoView({ block: 'start', behavior: 'smooth' });
  };

  const methodCard = () => ''
    + '<div class="card tight" style="margin-top:12px"><details class="ce-method">'
    + '<summary>方法依据与前提（点开）</summary><div class="ce-mtd">'
    + '<p><b>五个估计量</b>：未调整差异（反面参照）／回归调整（结局模型）／IPW（倾向得分加权）／'
    + 'AIPW（双重稳健：结局模型 + 倾向得分的残差修正）／PSM（1:1 最近邻匹配，估计的是 ATT）。'
    + '估计量之间不一致，本身就是信息 —— 说明模型设定或重叠有问题。</p>'
    + '<p><b>三条假设</b>：可交换性（没有未测混杂）、正性（每个协变量组合都有非零概率接受处理）、'
    + '一致性（观察到的结局就是该处理下的潜在结局）。这三条都靠设计来保证，不靠软件。</p>'
    + '<p><b>本工具不做的</b>：TMLE / DML / 因果森林需要稳定的复杂模型拟合，纯 numpy 硬做容易'
    + '「看起来高级、收敛不了」；时依混杂要用 g 公式或边际结构模型，也需要纵向数据。'
    + '这些属于「换工具」而不是「换参数」，页面上不给你一个假的实现。</p>'
    + '<p><b>更合适的设计</b>：政策或阈值外生冲击 → 双重差分 / 断点回归；'
    + '有强工具变量 → 两阶段最小二乘。它们靠设计识别，比在观察数据上加协变量稳。</p>'
    + '<p><b>出处</b>：《因果推断与机器学习：从基础到前沿》第 4—7、11、17 章。</p>'
    + '</div></details></div>';

  /* ---------------- 绑定 ---------------- */
  $('#ce-back').onclick = () => { location.hash = '#/market?sec=analysis'; };
  $('#ce-csv').oninput = (e) => { if (e.target.value.trim()) readCsv(e.target.value); };
  $('#ce-pick').onclick = () => $('#ce-file').click();
  $('#ce-file').onchange = () => {
    const f = $('#ce-file').files && $('#ce-file').files[0];
    if (!f) return;
    const rd = new FileReader();
    rd.onload = () => { $('#ce-csv').value = String(rd.result || ''); readCsv(String(rd.result || '')); toast('已读入 ' + f.name); };
    rd.readAsText(f, 'utf-8');
  };
  $('#ce-clear').onclick = () => {
    S.csv = ''; S.cols = []; S.covars = []; S.treat = ''; S.outcome = '';
    $('#ce-csv').value = ''; $('#ce-out').innerHTML = ''; $('#ce-hint').textContent = '还没有数据';
    paintMap();
  };
  $('#ce-demo').onclick = async () => {
    try {
      const d = await api('/api/tools/causal/demo');
      $('#ce-csv').value = d.csv;
      readCsv(d.csv);
      S.treat = 'treat'; S.outcome = 'y'; S.covars = ['age', 'egfr', 'bmi'];
      paintMap();
      toast('示例：真实 ATE = 2.0，处理分配依赖 age / egfr');
    } catch (e) { toast(e.message, true); }
  };
  $('#ce-run').onclick = async () => {
    if (S.busy) return;
    if (!S.csv.trim()) { toast('先贴数据或载入示例', true); return; }
    S.busy = true;
    $('#ce-st').textContent = '估计中…';
    try {
      const d = await api('/api/tools/causal/run', {
        method: 'POST',
        body: JSON.stringify({
          csv: S.csv, treat: S.treat, outcome: S.outcome, covars: S.covars,
          boot: parseInt($('#ce-boot').value, 10) || 200,
          seed: parseInt($('#ce-seed').value, 10) || 42,
        }),
      });
      S.res = d;
      paintResult(d);
      $('#ce-st').textContent = '完成 · ' + d.n + ' 例';
    } catch (e) {
      $('#ce-st').textContent = '失败';
      toast(e.message, true);
    } finally {
      S.busy = false;
    }
  };

  api('/api/tools/causal/manifest').then((d) => {
    if (d && d.demo_columns) { S.treat = d.demo_columns.treat; S.outcome = d.demo_columns.outcome; }
  }).catch(() => { /* manifest 拿不到不影响手填 */ });
};
