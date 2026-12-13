/* 样本量与把握度：四类设计、两个方向（求 n / 求 power）。
 *
 * 存在的理由很具体：标书里「样本量依据」是必填项，而多数人只会贴 G*Power 截图；
 * 更常见的问题是手上只有 60 例，却没人先算过这个研究到底能检出多大效应。
 */

Pages.sampleSize = function (view) {
  setTitle('样本量与把握度',
    '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / 样本量与把握度', 'stats');

  const S = { design: 'means2', mode: 'n', res: null, busy: false };

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px;align-items:flex-start">'
    + '    <div style="min-width:0">'
    + '      <div class="row" style="gap:8px;align-items:center">'
    + '        <b style="font-size:17px">样本量与把握度</b>'
    + '        <span class="badge" style="background:#EAF1FF;color:#2F80ED">本地计算 · 四类设计</span>'
    + '      </div>'
    + '      <div class="sub" style="margin-top:8px;line-height:1.8;max-width:900px">'
    + '        两个方向都支持：给定效应求每组例数，或给定例数反算把握度 ——'
    + '        后者才是「我手上只有这么多病例，这个课题到底能不能做」的答案。'
    + '        公式一律按零假设下的方差写，避免把 n 低估 20%–40%。'
    + '      </div>'
    + '    </div>'
    + '    <button class="btn sm ghost" id="smp-back">← 返回分析工具</button>'
    + '  </div>'
    + '</div>'
    + '<div class="tabs" id="smp-tabs" style="margin-top:12px">'
    + [['means2', '两均数'], ['props2', '两率'], ['auc', '诊断 AUC'], ['cox', 'Cox 生存']]
      .map((x, i) => '<button class="tab' + (i === 0 ? ' on' : '') + '" data-d="' + x[0] + '">'
        + esc(x[1]) + '</button>').join('')
    + '</div>'
    + '<div id="smp-form"></div>'
    + '<div id="smp-out"></div>';

  const fields = {
    means2: [['delta', '组间均值差 Δ', '5'], ['sd', '共同标准差 σ', '12']],
    props2: [['p1', '对照组率 p₁', '0.40'], ['p2', '试验组率 p₂', '0.25']],
    auc: [['auc', '目标 AUC', '0.75']],
    cox: [['hr', '风险比 HR', '0.70'], ['event_rate', '随访期事件率', '0.35']],
  };

  const paintForm = () => {
    $('#smp-form').innerHTML = ''
      + '<div class="card tight" style="margin-top:10px">'
      + '  <div class="row spread"><b>① 参数</b><span class="sub" id="smp-note"></span></div>'
      + '  <div class="row" style="gap:12px;margin-top:10px;flex-wrap:wrap;align-items:center">'
      + fields[S.design].map((f) => '<span class="sub">' + esc(f[1]) + '</span>'
        + '<input class="smp-num" id="smp-' + f[0] + '" value="' + f[2] + '">').join('')
      + '  </div>'
      + '  <div class="row" style="gap:12px;margin-top:10px;flex-wrap:wrap;align-items:center">'
      + '    <span class="sub">α</span><input class="smp-num" id="smp-alpha" value="0.05">'
      + '    <span class="sub">单/双侧</span><select class="smp-sel" id="smp-sided">'
      + '      <option value="2">双侧</option><option value="1">单侧</option></select>'
      + '    <span class="sub">分配比 n₂/n₁</span><input class="smp-num" id="smp-ratio" value="1">'
      + '    <span class="sub">失访率</span><input class="smp-num" id="smp-loss" value="0.1">'
      + '  </div>'
      + '  <div class="row" style="gap:12px;margin-top:10px;flex-wrap:wrap;align-items:center">'
      + '    <span class="sub">目标把握度</span><input class="smp-num" id="smp-power" value="0.8">'
      + '    <span class="sub">或：每组已有例数</span><input class="smp-num" id="smp-n1" placeholder="反算时填">'
      + '  </div>'
      + '  <div class="row" style="gap:10px;margin-top:12px;align-items:center;flex-wrap:wrap">'
      + '    <button class="btn" id="smp-run">计算样本量</button>'
      + '    <button class="btn sm ghost" id="smp-rev">反算把握度</button>'
      + '    <button class="btn sm ghost" id="smp-demo">载入示例</button>'
      + '    <span class="sub" id="smp-st"></span>'
      + '  </div>'
      + '</div>';
    $('#smp-out').innerHTML = '';
    $('#smp-run').onclick = () => run('n');
    $('#smp-rev').onclick = () => run('power');
    $('#smp-demo').onclick = loadDemo;
  };

  const loadDemo = async () => {
    try {
      const d = await api('/api/tools/sample-size/demo?design=' + S.design);
      fields[S.design].forEach((f) => { if (d[f[0]] != null) $('#smp-' + f[0]).value = d[f[0]]; });
      $('#smp-note').textContent = d.note || '';
    } catch (e) { toast(e.message, true); }
  };

  const curve = (pts, target) => {
    const W = 540, H = 200, L = 46, R = 16, T = 16, B = 34;
    const nmax = Math.max.apply(null, pts.map((p) => p.n1));
    const X = (n) => L + (n / nmax) * (W - L - R);
    const Y = (p) => T + (1 - p) * (H - T - B);
    let d = '';
    pts.forEach((p, i) => { d += (i ? 'L' : 'M') + X(p.n1).toFixed(1) + ' ' + Y(p.power).toFixed(1) + ' '; });
    let g = '<g font-size="10.5" fill="#7a8699">';
    [0.8, 0.9, 0.5].forEach((lv) => {
      g += '<line x1="' + L + '" y1="' + Y(lv) + '" x2="' + (W - R) + '" y2="' + Y(lv)
        + '" stroke="' + (lv === target ? '#f0c2c2' : '#eef1f6') + '"' + (lv === target ? ' stroke-dasharray="4 3"' : '') + '/>';
      g += '<text x="' + (L - 6) + '" y="' + (Y(lv) + 3.5) + '" text-anchor="end">' + (lv * 100) + '%</text>';
    });
    g += '<path d="' + d + '" fill="none" stroke="#2F6BFF" stroke-width="2"/>';
    pts.forEach((p) => { g += '<circle cx="' + X(p.n1) + '" cy="' + Y(p.power) + '" r="2.6" fill="#2F6BFF"/>'; });
    g += '<text x="' + ((W + L) / 2) + '" y="' + (H - 8) + '" text-anchor="middle">每组例数</text></g>';
    return '<svg class="smp-svg" viewBox="0 0 ' + W + ' ' + H + '">' + g + '</svg>';
  };

  const paint = (r) => {
    const unit = r.unit_name;
    $('#smp-out').innerHTML = ''
      + '<div class="card tight" data-task="samplesize" style="margin-top:12px">'
      + '  <div class="row spread"><b>② 结果</b><span class="sub">' + esc(r.design_cn) + ' · α='
      + r.alpha + ' · ' + (r.sided === 2 ? '双侧' : '单侧') + ' · 分配比 ' + r.ratio + '</span></div>'
      + '<div class="smp-kpi">'
      + '  <div><span>' + esc(unit) + '</span><b>' + r.n1 + '</b></div>'
      + '  <div><span>合计（按分配比）</span><b>' + r.total + '</b></div>'
      + '  <div><span>把握度</span><b class="' + (r.power >= 0.8 ? 'smp-ok' : 'smp-bad') + '">'
      + (r.power * 100).toFixed(1) + '%</b></div>'
      + '  <div><span>含 ' + Math.round(r.loss * 100) + '% 失访</span><b>' + r.total_adj + '</b></div>'
      + '</div>'
      + (r.events ? '<div class="smp-warn">按事件率估算，随访期内需要约 <b>' + r.events
        + '</b> 个终点事件 —— 事件数不够时，加例数不如延长随访。</div>' : '')
      + '<div class="smp-two"><div><div class="smp-sec">把握度曲线</div>' + curve(r.curve, 0.8) + '</div>'
      + '<div><div class="smp-sec">说明</div><ul class="smp-notes">'
      + r.notes.map((x) => '<li>' + esc(x) + '</li>').join('') + '</ul></div></div>'
      + '<div class="sub" style="margin-top:10px;line-height:1.8">' + esc(r.caveat) + '</div>'
      + '</div>'
      + methodCard();

    const out = $('#smp-out');
    if (out && typeof out.scrollIntoView === 'function') out.scrollIntoView({ block: 'start', behavior: 'smooth' });
  };

  const methodCard = () => ''
    + '<div class="card tight" style="margin-top:12px"><details class="smp-method">'
    + '<summary>公式与口径（点开）</summary><div class="smp-mtd">'
    + '<p><b>两均数</b>：n₁ = (1+1/r)(z₁₋α/₂+z₁₋β)²σ²/Δ²。</p>'
    + '<p><b>两率</b>：两组方差分开算，零假设下用合并率 p̄（这就是「按零假设方差」的意思；'
    + '只用备择方差会把 n 算小）。</p>'
    + '<p><b>诊断 AUC</b>：Hanley–McNeil 的方差 Q₁=A/(2−A)、Q₂=2A²/(1+A)；'
    + '比较对象是 0.5，不是另一个指标的 AUC。若要比两个 AUC，公式不同。</p>'
    + '<p><b>Cox</b>：Schoenfeld 事件数 E=(z₁₋α/₂+z₁₋β)²/(lnHR)²/(p₁p₂)，'
    + '再除以事件率得到总例数。它算的是事件，不是人 —— 这是最容易写错的一处。</p>'
    + '<p><b>失访校正</b>：每组 n/(1−失访率)，是粗略做法；若失访与结局相关，应按竞争风险处理。</p>'
    + '<p><b>出处</b>：《2026_DeepSeek 临床医学 SCI 项目申请及标书撰写实战指南》'
    + '（样本量依据与把握度）、《2026_AI 赋能临床科研》研究方法篇。</p>'
    + '</div></details></div>';

  const run = async (mode) => {
    if (S.busy) return;
    S.busy = true;
    $('#smp-st').textContent = '计算中…';
    try {
      const body = {
        design: S.design, mode,
        alpha: parseFloat($('#smp-alpha').value) || 0.05,
        sided: parseInt($('#smp-sided').value, 10) || 2,
        ratio: parseFloat($('#smp-ratio').value) || 1,
        loss: parseFloat($('#smp-loss').value) || 0,
        power: parseFloat($('#smp-power').value) || 0.8,
      };
      fields[S.design].forEach((f) => {
        const v = parseFloat($('#smp-' + f[0]).value);
        if (!isNaN(v)) body[f[0]] = v;
      });
      if (mode === 'power') {
        const n1 = parseInt($('#smp-n1').value, 10);
        if (!n1 || n1 < 2) throw new Error('反算把握度需要填「每组已有例数」');
        body.n1 = n1;
      }
      const d = await api('/api/tools/sample-size/run', { method: 'POST', body: JSON.stringify(body) });
      S.res = d;
      paint(d);
      $('#smp-st').textContent = mode === 'power'
        ? '完成 · ' + d.n1 + ' 例/组时把握度 ' + (d.power * 100).toFixed(1) + '%'
        : '完成 · 每组 ' + d.n1 + ' 例，合计 ' + d.total;
    } catch (e) {
      $('#smp-st').textContent = '失败';
      toast(e.message, true);
    } finally {
      S.busy = false;
    }
  };

  $('#smp-back').onclick = () => { location.hash = '#/market?sec=analysis'; };
  $('#smp-tabs').onclick = (e) => {
    const b = e.target.closest('button[data-d]');
    if (!b) return;
    S.design = b.getAttribute('data-d');
    $$('#smp-tabs button').forEach((x) => x.classList.toggle('on', x === b));
    paintForm();
  };
  paintForm();
};
