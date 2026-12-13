/* CFD 数值校核与降阶：网格无关性（GCI）、边界层 y+、POD/DMD。
 *
 * 三个页签对应三件「算完必须做、审稿人必问」的事。求解器不在本机跑，
 * 所以页面上不出现任何「一键求解」的按钮 —— 该给的数给足，不该承诺的不承诺。
 */

Pages.cfdNum = function (view) {
  setTitle('CFD 数值校核',
    '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / CFD 数值校核', 'fluids');

  const S = { mode: 'gci', res: null, busy: false, grids: [] };

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px;align-items:flex-start">'
    + '    <div style="min-width:0">'
    + '      <div class="row" style="gap:8px;align-items:center">'
    + '        <b style="font-size:17px">CFD 数值校核与降阶</b>'
    + '        <span class="badge" style="background:#EAF1FF;color:#2F80ED">本地计算 · 网格 / 边界层 / 模态</span>'
    + '      </div>'
    + '      <div class="sub" style="margin-top:8px;line-height:1.8;max-width:900px">'
    + '        OpenFOAM 与 Fluent 本身不在这里跑。但算完之后<strong>必须做</strong>的三件事都是纯数值计算：'
    + '        网格无关性（GCI + Richardson 外推）、边界层首层高度（y+）、以及流场降阶（POD 能量谱 / DMD 频率与增长率）。'
    + '      </div>'
    + '    </div>'
    + '    <button class="btn sm ghost" id="cf-back">← 返回分析工具</button>'
    + '  </div>'
    + '</div>'
    + '<div class="tabs" id="cf-tabs" style="margin-top:12px">'
    + [['gci', '网格无关性 GCI'], ['yplus', '边界层 y+'], ['modal', 'POD / DMD 降阶']]
      .map((x, i) => '<button class="tab' + (i === 0 ? ' on' : '') + '" data-m="' + x[0] + '">'
        + esc(x[1]) + '</button>').join('')
    + '</div>'
    + '<div id="cf-form"></div>'
    + '<div id="cf-out"></div>';

  /* ---------------- 表单：三个模式各一套 ---------------- */
  const forms = {
    gci: () => ''
      + '<div class="card tight" style="margin-top:10px">'
      + '  <div class="row spread"><b>① 网格与监测量</b><span class="sub">至少三套，从细到粗；cells 与 h 填一个即可</span></div>'
      + '  <table class="cf-tbl" id="cf-grids"><thead><tr>'
      + '    <th>标签</th><th>单元数 cells</th><th>代表尺寸 h</th><th>监测量 φ</th><th></th></tr></thead><tbody></tbody></table>'
      + '  <div class="row" style="gap:8px;margin-top:8px;flex-wrap:wrap">'
      + '    <button class="btn sm ghost" id="cf-addrow">+ 加一套</button>'
      + '    <button class="btn sm" id="cf-demo">载入示例（圆柱绕流 Cd）</button>'
      + '    <span class="sub">监测量举例：阻力系数、压降、最大壁面剪应力、出口流量</span>'
      + '  </div>'
      + '  <div class="row" style="gap:12px;margin-top:12px;flex-wrap:wrap;align-items:center">'
      + '    <span class="sub">维度</span><select class="cf-sel" id="cf-dim"><option value="3">3D（h∝N⁻¹ᐟ³）</option><option value="2">2D（h∝N⁻¹ᐟ²）</option></select>'
      + '    <span class="sub">安全系数 Fs</span><input class="cf-num" id="cf-fs" value="1.25">'
      + '    <span class="sub">GCI 阈值 %</span><input class="cf-num" id="cf-lim" value="5">'
      + '  </div>'
      + '  <div class="row" style="gap:10px;margin-top:12px;align-items:center">'
      + '    <button class="btn" id="cf-run">计算 GCI</button><span class="sub" id="cf-st"></span>'
      + '  </div>'
      + '</div>',
    yplus: () => ''
      + '<div class="card tight" style="margin-top:10px">'
      + '  <div class="row spread"><b>① 工况</b><span class="sub">平板用板长 L，圆管用管径 D</span></div>'
      + '  <div class="row" style="gap:12px;margin-top:10px;flex-wrap:wrap;align-items:center">'
      + '    <span class="sub">几何</span><select class="cf-sel" id="cf-geom">'
      + '      <option value="pipe">圆管（内流）</option><option value="plate">平板（外流）</option></select>'
      + '    <span class="sub">ρ kg/m³</span><input class="cf-num" id="cf-rho" value="1050">'
      + '    <span class="sub">μ Pa·s</span><input class="cf-num" id="cf-mu" value="0.0035">'
      + '    <span class="sub">U m/s</span><input class="cf-num" id="cf-u" value="0.35">'
      + '    <span class="sub">L m</span><input class="cf-num" id="cf-L" value="0.006">'
      + '  </div>'
      + '  <div class="row" style="gap:12px;margin-top:10px;flex-wrap:wrap;align-items:center">'
      + '    <span class="sub">目标 y+</span><input class="cf-num" id="cf-yp" value="1">'
      + '    <span class="sub">增长率</span><input class="cf-num" id="cf-gr" value="1.2">'
      + '    <span class="sub">层数</span><input class="cf-num" id="cf-ly" value="10">'
      + '    <span class="sub">已有首层高度 mm</span><input class="cf-num" id="cf-fl" placeholder="可选">'
      + '  </div>'
      + '  <div class="row" style="gap:10px;margin-top:12px;align-items:center">'
      + '    <button class="btn" id="cf-run">估算首层高度</button>'
      + '    <button class="btn sm ghost" id="cf-demo">载入示例（颈内动脉）</button>'
      + '    <span class="sub" id="cf-st"></span>'
      + '  </div>'
      + '</div>',
    modal: () => ''
      + '<div class="card tight" style="margin-top:10px">'
      + '  <div class="row spread"><b>① 快照矩阵</b><span class="sub" id="cf-hint">行 = 测点，列 = 时刻</span></div>'
      + '  <div class="row" style="gap:8px;margin-top:10px;flex-wrap:wrap">'
      + '    <button class="btn sm" id="cf-demo">载入示例（尾流行波）</button>'
      + '    <input type="file" id="cf-file" accept=".csv,.tsv,.txt" hidden>'
      + '    <button class="btn sm ghost" id="cf-pick">选 CSV</button>'
      + '    <label class="sub" style="display:flex;align-items:center;gap:5px">'
      + '      <input type="checkbox" id="cf-trans"> 转置（行 = 时刻）</label>'
      + '  </div>'
      + '  <textarea id="cf-csv" class="cf-ta" rows="5" placeholder="probe,t1,t2,t3,...&#10;x=0.00,1.02,0.98,0.91,..."></textarea>'
      + '  <div class="row" style="gap:12px;margin-top:12px;flex-wrap:wrap;align-items:center">'
      + '    <span class="sub">时间步 Δt s</span><input class="cf-num" id="cf-dt" value="0.05">'
      + '    <span class="sub">POD 截断阶数</span><input class="cf-num" id="cf-modes" value="4">'
      + '    <span class="sub">DMD 秩</span><input class="cf-num" id="cf-rank" value="6">'
      + '    <button class="btn" id="cf-run">分解</button><span class="sub" id="cf-st"></span>'
      + '  </div>'
      + '</div>',
  };

  const rowHtml = (g, i) => ''
    + '<tr data-i="' + i + '">'
    + '<td><input class="cf-in" data-k="label" value="' + esc(g.label || '') + '" placeholder="细 / 中 / 粗"></td>'
    + '<td><input class="cf-in" data-k="cells" value="' + esc(g.cells || '') + '" placeholder="1280000"></td>'
    + '<td><input class="cf-in" data-k="h" value="' + esc(g.h || '') + '" placeholder=""></td>'
    + '<td><input class="cf-in" data-k="value" value="' + esc(g.value || '') + '" placeholder="1.3282"></td>'
    + '<td><button class="cf-del" title="删除这一行">✕</button></td>'
    + '</tr>';

  const paintGrids = () => {
    const tb = $('#cf-grids tbody');
    if (!tb) return;
    tb.innerHTML = S.grids.map(rowHtml).join('');
    tb.querySelectorAll('.cf-in').forEach((el) => {
      el.oninput = () => {
        const tr = el.closest('tr');
        const i = parseInt(tr.getAttribute('data-i'), 10);
        S.grids[i][el.getAttribute('data-k')] = el.value.trim();
      };
    });
    tb.querySelectorAll('.cf-del').forEach((b) => {
      b.onclick = () => {
        const i = parseInt(b.closest('tr').getAttribute('data-i'), 10);
        if (S.grids.length <= 3) { toast('至少保留三套网格', true); return; }
        S.grids.splice(i, 1);
        paintGrids();
      };
    });
  };

  const paintForm = () => {
    $('#cf-form').innerHTML = forms[S.mode]();
    $('#cf-out').innerHTML = '';
    if (S.mode === 'gci') {
      if (!S.grids.length) S.grids = [{}, {}, {}];
      paintGrids();
      $('#cf-addrow').onclick = () => {
        if (S.grids.length >= 6) { toast('最多六套，再多就没必要了', true); return; }
        S.grids.push({});
        paintGrids();
      };
    }
    const demo = $('#cf-demo');
    if (demo) demo.onclick = loadDemo;
    const pick = $('#cf-pick');
    if (pick) {
      pick.onclick = () => $('#cf-file').click();
      $('#cf-file').onchange = () => {
        const f = $('#cf-file').files && $('#cf-file').files[0];
        if (!f) return;
        const rd = new FileReader();
        rd.onload = () => {
          $('#cf-csv').value = String(rd.result || '');
          const n = ($('#cf-csv').value || '').split('\n').filter((x) => x.trim()).length - 1;
          $('#cf-hint').textContent = n > 0 ? (n + ' 行快照') : '文件是空的';
        };
        rd.readAsText(f, 'utf-8');
      };
    }
    $('#cf-run').onclick = run;
  };

  const loadDemo = async () => {
    try {
      const d = await api('/api/tools/cfd/demo?mode=' + S.mode);
      if (S.mode === 'gci') {
        S.grids = (d.grids || []).map((g) => ({ label: g.label, cells: String(g.cells || ''), h: '', value: String(g.value) }));
        paintGrids();
        if (d.dim) $('#cf-dim').value = String(d.dim);
      } else if (S.mode === 'yplus') {
        $('#cf-rho').value = d.rho; $('#cf-mu').value = d.mu; $('#cf-u').value = d.u;
        $('#cf-L').value = d.L; $('#cf-geom').value = d.geom;
        $('#cf-yp').value = d.yplus; $('#cf-gr').value = d.growth; $('#cf-ly').value = d.layers;
      } else {
        $('#cf-csv').value = d.csv; $('#cf-dt').value = d.dt;
        $('#cf-modes').value = d.modes; $('#cf-rank').value = d.rank;
        const n = d.csv.split('\n').length - 1;
        $('#cf-hint').textContent = n + ' 个测点 × ' + (d.csv.split('\n')[0].split(',').length - 1) + ' 个时刻';
      }
      if (d.note) toast(d.note);
    } catch (e) { toast(e.message, true); }
  };

  /* ---------------- 结果渲染 ---------------- */
  const kpi = (items) => '<div class="cf-kpi">' + items.map((x) => '<div><span>' + esc(x[0])
    + '</span><b class="' + (x[2] || '') + '">' + x[1] + '</b></div>').join('') + '</div>';

  const gciPlot = (r) => {
    const pts = r.grids.map((g) => ({ h: g.h, v: g.value, label: g.label }));
    const hExt = r.grids[0].h / 3;
    // 外推点画在 h/3 处（只作视觉锚点），所以横轴范围要把它包进来，
    // 否则那个空心圆和标签会被裁到画布外面 —— 第一次截图就是这样丢的。
    const hs = pts.map((p) => Math.log10(p.h)).concat([Math.log10(hExt)]);
    const vs = pts.map((p) => p.v).concat([r.extrapolated]);
    const x0 = Math.min.apply(null, hs) - 0.12, x1 = Math.max.apply(null, hs) + 0.05;
    const ymin = Math.min.apply(null, vs), ymax = Math.max.apply(null, vs);
    const pad = (ymax - ymin) * 0.25 || 0.01;
    const W = 520, H = 220, L = 56, R = 16, T = 18, B = 34;
    const X = (h) => L + (Math.log10(h) - x0) / (x1 - x0) * (W - L - R);
    const Y = (v) => T + (1 - (v - (ymin - pad)) / ((ymax + pad) - (ymin - pad))) * (H - T - B);
    let g = '<g font-size="10.5" fill="#7a8699">';
    for (let i = 0; i <= 4; i++) {
      const v = (ymin - pad) + i * ((ymax + pad) - (ymin - pad)) / 4;
      g += '<line x1="' + L + '" y1="' + Y(v) + '" x2="' + (W - R) + '" y2="' + Y(v) + '" stroke="#eef1f6"/>';
      g += '<text x="' + (L - 6) + '" y="' + (Y(v) + 3.5) + '" text-anchor="end">' + v.toFixed(3) + '</text>';
    }
    pts.forEach((p) => {
      g += '<circle cx="' + X(p.h) + '" cy="' + Y(p.v) + '" r="4" fill="#2F6BFF"/>';
      g += '<text x="' + (X(p.h) + 6) + '" y="' + (Y(p.v) - 5) + '">' + esc(p.label) + '</text>';
    });
    const xe = X(hExt);
    g += '<line x1="' + xe + '" y1="' + Y(r.extrapolated) + '" x2="' + X(r.grids[0].h) + '" y2="' + Y(r.extrapolated)
      + '" stroke="#E8873B" stroke-dasharray="4 3"/>';
    g += '<circle cx="' + xe + '" cy="' + Y(r.extrapolated) + '" r="4" fill="none" stroke="#E8873B" stroke-width="1.6"/>';
    g += '<text x="' + (xe + 6) + '" y="' + (Y(r.extrapolated) + 14) + '" fill="#B4661F">外推 h→0：'
      + r.extrapolated + '</text>';
    g += '<text x="' + ((W + L) / 2) + '" y="' + (H - 8) + '" text-anchor="middle">log₁₀ h（右 = 更粗）</text>';
    g += '</g>';
    return '<svg class="cf-svg" viewBox="0 0 ' + W + ' ' + H + '">' + g + '</svg>';
  };

  const podBars = (e) => {
    const W = 520, H = 186, L = 44, B = 26, T = 20, R = 12;
    const n = e.length, bw = (W - L - R) / Math.max(1, n);
    const maxv = Math.max.apply(null, e) || 1;
    let g = '<g font-size="10.5" fill="#7a8699">';
    e.forEach((v, i) => {
      const h = (v / maxv) * (H - T - B);
      g += '<rect x="' + (L + i * bw + 3) + '" y="' + (H - B - h) + '" width="' + (bw - 6)
        + '" height="' + h + '" rx="3" fill="#2F6BFF" opacity="' + (0.35 + 0.65 * (v / maxv)).toFixed(2) + '"/>';
      if (v >= 1) {
        g += '<text x="' + (L + i * bw + bw / 2) + '" y="' + (H - B - h - 4) + '" text-anchor="middle" fill="#46506a">'
          + v.toFixed(1) + '</text>';
      }
      g += '<text x="' + (L + i * bw + bw / 2) + '" y="' + (H - 10) + '" text-anchor="middle">' + (i + 1) + '</text>';
    });
    g += '<text x="' + (L - 8) + '" y="' + (T + 8) + '" text-anchor="end">%</text></g>';
    return '<svg class="cf-svg" viewBox="0 0 ' + W + ' ' + H + '">' + g + '</svg>';
  };

  const dmdPlot = (modes) => {
    const fs = modes.map((m) => m.freq).concat([0.1]);
    const gs = modes.map((m) => m.growth).concat([0]);
    const fmax = Math.max.apply(null, fs) * 1.15 || 1;
    const gmax = Math.max.apply(null, gs) * 1.2 || 1, gmin = Math.min.apply(null, gs) * 1.2;
    const W = 520, H = 210, L = 52, R = 18, T = 16, B = 32;
    const X = (f) => L + (f / fmax) * (W - L - R);
    const Y = (g) => T + (1 - (g - gmin) / (gmax - gmin)) * (H - T - B);
    const amax = Math.max.apply(null, modes.map((m) => Math.abs(m.amp))) || 1;
    let g = '<g font-size="10.5" fill="#7a8699">';
    g += '<line x1="' + L + '" y1="' + Y(0) + '" x2="' + (W - R) + '" y2="' + Y(0) + '" stroke="#cfd8e6" stroke-dasharray="3 3"/>';
    g += '<text x="' + (L - 6) + '" y="' + (Y(0) + 3) + '" text-anchor="end">0</text>';
    g += '<text x="' + (L - 6) + '" y="' + (T + 8) + '" text-anchor="end">增长</text>';
    g += '<text x="' + (L - 6) + '" y="' + (H - B) + '" text-anchor="end">衰减</text>';
    modes.forEach((m) => {
      const rr = 3 + 7 * Math.min(1, Math.abs(m.amp) / amax);
      g += '<circle cx="' + X(m.freq) + '" cy="' + Y(m.growth) + '" r="' + rr.toFixed(1)
        + '" fill="' + (m.growth > 0 ? '#C0392B' : '#2F6BFF') + '" opacity=".65"/>';
      if (m.freq > 0) {
        g += '<text x="' + (X(m.freq) + rr + 3) + '" y="' + (Y(m.growth) + 3.5) + '" fill="#46506a">'
          + m.freq.toFixed(2) + ' Hz</text>';
      }
    });
    g += '<text x="' + ((W + L) / 2) + '" y="' + (H - 8) + '" text-anchor="middle">频率 f (Hz)</text></g>';
    return '<svg class="cf-svg" viewBox="0 0 ' + W + ' ' + H + '">' + g + '</svg>';
  };

  const head = (title, right) => '<div class="card tight" data-task="cfd" style="margin-top:12px">'
    + '<div class="row spread"><b>' + esc(title) + '</b><span class="sub">' + right + '</span></div>';

  const paint = (r) => {
    const notes = '<ul class="cf-notes">' + r.notes.map((x) => '<li>' + esc(x) + '</li>').join('') + '</ul>';
    let body = '';
    if (r.mode === 'gci') {
      body = head('② 结果', r.grids.length + ' 套网格 · Fs=' + r.fs)
        + kpi([['表观阶数 p', r.order_used.toFixed(2), ''],
          ['最细网格 GCI', r.gci_fine_pct.toFixed(2) + '%', r.passed ? 'cf-ok' : 'cf-bad'],
          ['渐近比', r.asymptotic_ratio == null ? '—' : r.asymptotic_ratio.toFixed(2),
            r.asymptotic_ratio != null && Math.abs(r.asymptotic_ratio - 1) > 0.15 ? 'cf-bad' : 'cf-ok'],
          ['外推值 h→0', Number(r.extrapolated).toPrecision(5), '']])
        + '<div class="cf-verdict ' + (r.passed ? 'ok' : 'bad') + '">' + esc(r.verdict) + '</div>'
        + '<div class="cf-two"><div><div class="cf-sec">φ 随网格尺寸的变化</div>' + gciPlot(r) + '</div>'
        + '<div><div class="cf-sec">逐对加密的误差</div><table class="cf-tbl2"><thead><tr>'
        + '<th>较细</th><th>较粗</th><th>r</th><th>相对差</th><th>GCI</th></tr></thead><tbody>'
        + r.pairs.map((p) => '<tr><td>' + esc(p.fine) + '</td><td>' + esc(p.coarse) + '</td><td>' + p.r
          + '</td><td>' + (p.rel_diff * 100).toFixed(2) + '%</td><td>' + (p.gci * 100).toFixed(2) + '%</td></tr>').join('')
        + '</tbody></table></div></div>' + notes;
    } else if (r.mode === 'yplus') {
      body = head('② 结果', r.regime)
        + kpi([['Re', String(r.Re), ''], ['摩阻系数 Cf', String(r.cf), ''],
          ['摩擦速度 uτ', r.u_tau + ' m/s', ''],
          ['首层高度', r.first_layer_um.toFixed(1) + ' µm', 'cf-hl']])
        + '<div class="cf-verdict ' + (r.target_ok ? 'ok' : 'bad') + '">' + esc(r.treatment) + '</div>'
        + '<div class="cf-two"><div><div class="cf-sec">尺度对比</div>'
        + '<table class="cf-tbl2"><thead><tr><th>量</th><th>数值</th></tr></thead><tbody>'
        + [['目标 y+', r.target_yplus], ['实际 y+（若给首层高度）', r.actual_yplus == null ? '—' : r.actual_yplus],
          ['特征尺度（' + r.scale_name + '）', r.scale_mm + ' mm'],
          ['棱柱层总高', r.total_prism_mm + ' mm'],
          ['占总尺度', r.cover_delta_pct + '%'],
          ['该首层高度最多可堆层数', r.layer_budget]].map((x) =>
          '<tr><td>' + esc(String(x[0])) + '</td><td>' + esc(String(x[1])) + '</td></tr>').join('')
        + '</tbody></table></div><div><div class="cf-sec">说明</div>' + notes + '</div></div>';
    } else {
      const pod = r.pod, dmd = r.dmd;
      body = head('② 结果', r.n_space + ' 测点 × ' + r.n_time + ' 时刻 · Δt=' + r.dt + ' s')
        + kpi([['POD 99% 能量需', pod.k99 + ' 阶', ''],
          ['POD 截断误差', pod.recon_err_pct.toFixed(2) + '%', ''],
          ['DMD 主导频率', dmd.dominant_freq == null ? '—' : dmd.dominant_freq + ' Hz', 'cf-hl'],
          ['DMD 重构误差', dmd.recon_err_pct == null ? '—' : dmd.recon_err_pct.toFixed(2) + '%', '']])
        + '<div class="cf-two"><div><div class="cf-sec">POD 能量谱（前 12 阶，%）</div>' + podBars(pod.energy_pct) + '</div>'
        + '<div><div class="cf-sec">DMD 模态：频率 × 增长率</div>' + dmdPlot(dmd.modes) + '</div></div>'
        + '<div class="cf-sec">DMD 模态表（按幅值排序）</div>'
        + '<table class="cf-tbl2"><thead><tr><th>频率 Hz</th><th>周期 s</th><th>增长率 1/s</th>'
        + '<th>幅值</th><th>形态</th></tr></thead><tbody>'
        + dmd.modes.map((m) => '<tr><td>' + m.freq + '</td><td>' + (m.period == null ? '—' : m.period)
          + '</td><td class="' + (m.growth > 0 ? 'cf-bad' : 'cf-ok') + '">' + m.growth
          + '</td><td>' + m.amp + '</td><td>' + (m.growth > 0 ? '增长（不稳定）' : '衰减 / 中性') + '</td></tr>').join('')
        + '</tbody></table>' + notes;
    }

    $('#cf-out').innerHTML = body + methodCard(r.mode);
    const out = $('#cf-out');
    if (out && typeof out.scrollIntoView === 'function') out.scrollIntoView({ block: 'start', behavior: 'smooth' });
  };

  const methodCard = (mode) => {
    const txt = {
      gci: '<p><b>流程（Roache / Celik）</b>：先用三套网格的相邻差值反推<b>表观精度阶 p</b>'
        + '（不预设阶数，因为在粗网格上格式的实际阶数常常达不到理论值），'
        + '再做 Richardson 外推得到 h→0 的值，最后 GCI = Fs·|相对差| / (rᵖ−1)。</p>'
        + '<p><b>两个必须看的数</b>：① 最细网格的 GCI 是否小于阈值（工程上 5%）；'
        + '② 渐近比 GCI₃₂/(rᵖ·GCI₂₁) 是否接近 1 —— 偏离就说明还没进入渐近区，'
        + '此时最细网格的误差估计本身也不可信。</p>'
        + '<p><b>常见错误</b>：加密时同时改了时间步或湍流模型（这样算出来的阶数没有意义）；'
        + '加密比不齐（不是等比）；只报「网格无关」不给 GCI 数值。</p>'
        + '<p><b>出处</b>：《基于 Fluent 和深度学习算法驱动的流体力学计算与应用》第 4.3 节。</p>',
      yplus: '<p><b>链路</b>：Re → 摩阻系数 Cf（经验式）→ 壁面摩擦速度 u<sub>τ</sub>=U√(Cf/2) → '
        + '首层高度 Δy = y⁺·μ/(ρ·u<sub>τ</sub>)。圆管层流用 Cf=16/Re（Darcy 的 f=64/Re 是它的 4 倍，'
        + '混用会把首层高度算小 4 倍）。</p>'
        + '<p><b>y+ 目标由壁面处理方式决定</b>：解析到壁面要 y+≈1；壁面函数要 30&lt;y+&lt;300；'
        + '<b>5–30 这一段两边都不满足，是最常见的错误来源</b>。</p>'
        + '<p><b>别忘了层数</b>：y+ 达标只是首层，棱柱层总高还要覆盖边界层（平板看 δ，'
        + '内流看管半径）。首层压得太薄、层数又不够，会出现「y+ 很漂亮但壁面附近根本没网格」。</p>'
        + '<p><b>出处</b>：《基于 Fluent 和深度学习算法驱动的流体力学计算与应用》第 4.2 节。</p>',
      modal: '<p><b>POD</b>：对去均值后的快照矩阵做 SVD，奇异值平方即模态能量。'
        + '它按能量排序，所以「前 k 阶占 99%」只说明能量集中，不代表动力学简单。</p>'
        + '<p><b>DMD</b>：假设 X₂≈A·X₁，把 A 投影到 X₁ 的主子空间上求特征值 λ，'
        + '再经 ω=ln(λ)/Δt 得到增长率 Re(ω) 与频率 Im(ω)/2π。每条模态是一个'
        + '「单一频率 + 固定增长率」的相干结构，正好用来读涡脱落频率与稳定性。</p>'
        + '<p><b>边界</b>：两者都是线性分解。强非线性、间歇性现象（转捩、分离泡破裂）会被拍平；'
        + 'DMD 的频率分辨率约 1/T（采样时长），短序列读不出靠得很近的两个频率。</p>'
        + '<p><b>出处</b>：《基于 OpenFOAM 与深度学习驱动的流体力学计算与应用》第 2.3 节（时空超分辨率与 ROM）。</p>',
    }[mode];
    return '<div class="card tight" style="margin-top:12px"><details class="cf-method">'
      + '<summary>方法依据与边界（点开）</summary><div class="cf-mtd">' + txt + '</div></details></div>';
  };

  /* ---------------- 运行 ---------------- */
  const run = async () => {
    if (S.busy) return;
    S.busy = true;
    $('#cf-st').textContent = '计算中…';
    const body = { mode: S.mode };
    try {
      if (S.mode === 'gci') {
        const grids = S.grids.map((g, i) => ({
          label: g.label || ('网格' + (i + 1)),
          cells: g.cells ? parseFloat(g.cells) : null,
          h: g.h ? parseFloat(g.h) : null,
          value: g.value === '' || g.value == null ? null : parseFloat(g.value),
        })).filter((g) => g.value != null && (g.cells || g.h));
        if (grids.length < 3) throw new Error('至少要填三套网格（cells 或 h 二选一，并给监测量 φ）');
        body.grids = grids;
        body.dim = parseInt($('#cf-dim').value, 10) || 3;
        body.fs = parseFloat($('#cf-fs').value) || 1.25;
        body.gci_limit = (parseFloat($('#cf-lim').value) || 5) / 100;
      } else if (S.mode === 'yplus') {
        body.geom = $('#cf-geom').value;
        body.rho = parseFloat($('#cf-rho').value);
        body.mu = parseFloat($('#cf-mu').value);
        body.u = parseFloat($('#cf-u').value);
        body.L = parseFloat($('#cf-L').value);
        body.yplus = parseFloat($('#cf-yp').value) || 1;
        body.growth = parseFloat($('#cf-gr').value) || 1.2;
        body.layers = parseInt($('#cf-ly').value, 10) || 15;
        const fl = parseFloat($('#cf-fl').value);
        if (!isNaN(fl)) body.first_layer = fl / 1000;
      } else {
        const csv = ($('#cf-csv').value || '').trim();
        if (!csv) throw new Error('先贴快照矩阵或载入示例');
        body.csv = csv;
        body.dt = parseFloat($('#cf-dt').value);
        body.modes = parseInt($('#cf-modes').value, 10) || 0;
        body.rank = parseInt($('#cf-rank').value, 10) || 0;
        body.transpose = !!($('#cf-trans') && $('#cf-trans').checked);
      }
      const d = await api('/api/tools/cfd/run', { method: 'POST', body: JSON.stringify(body) });
      S.res = d;
      paint(d);
      $('#cf-st').textContent = S.mode === 'gci'
        ? '完成 · p=' + d.order_used.toFixed(2) + ' · GCI=' + d.gci_fine_pct.toFixed(2) + '%'
        : (S.mode === 'yplus' ? '完成 · 首层 ' + d.first_layer_um.toFixed(1) + ' µm' : '完成 · 主导 ' + (d.dmd.dominant_freq || '—') + ' Hz');
    } catch (e) {
      $('#cf-st').textContent = '失败';
      toast(e.message, true);
    } finally {
      S.busy = false;
    }
  };

  $('#cf-back').onclick = () => { location.hash = '#/market?sec=analysis'; };
  $('#cf-tabs').onclick = (e) => {
    const b = e.target.closest('button[data-m]');
    if (!b) return;
    S.mode = b.getAttribute('data-m');
    $$('#cf-tabs button').forEach((x) => x.classList.toggle('on', x === b));
    paintForm();
  };
  paintForm();
};
