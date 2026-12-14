/* 症状网络虚拟扰动：把《症状网络虚拟扰动的方法学框架与应用前景》里的六类扰动，
 * 做成「网络给定 → 扰动 → 平衡重算 → 表格 / 曲线 / 顺序」的可算工具。
 *
 * 三件事刻意讲清楚，免得被当成临床证据：
 * 1) 输入是已经估好的网络（边表或示例网络），本页不负责估网络；
 * 2) 输出是模型内的反事实推演，不是试验效应；
 * 3) 每个模式的载荷口径写在下面的「方法依据」里，能对上原文第 5、6 章。
 */

Pages.netPerturb = function (view) {
  setTitle('症状网络虚拟扰动', '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / 症状网络虚拟扰动', 'tools');

  const S = {
    man: null,
    nodes: [],
    W: null,
    model: 'linear',
    mode: 'ko',
    sel: [],          // 选中的目标节点名
    k: -1,            // 扰动强度（负=敲降）
    kmin: -3, kmax: 3, step: 0.25,
    edgeSel: [],      // [[a,b,frac], ...]
    res: null,
    busy: false,
  };

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px;align-items:flex-start">'
    + '    <div style="min-width:0">'
    + '      <div class="row" style="gap:8px;align-items:center">'
    + '        <b style="font-size:17px">症状网络虚拟扰动</b>'
    + '        <span class="badge" style="background:#EAF1FF;color:#2F80ED">本地计算 · 六类扰动</span>'
    + '      </div>'
    + '      <div class="sub" style="margin-top:8px;line-height:1.8;max-width:860px">'
    + '        网络给定之后，动它一下会怎样：敲除 / 敲降敲升 / 剂量-反应 / 边阻断 / 组合 / 序贯优化，'
    + '        统一按「阈值扰动 → 重新求平衡 → 比较总负荷」推演。用于在真实干预之前先做假设筛选。'
    + '      </div>'
    + '    </div>'
    + '    <button class="btn sm ghost" id="np-back">← 返回分析工具</button>'
    + '  </div>'
    + '</div>'

    /* 1. 网络 */
    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>① 症状网络</b>'
    + '    <span class="sub" id="np-netinfo">读取中…</span></div>'
    + '  <div class="row" style="gap:8px;margin-top:10px;flex-wrap:wrap">'
    + '    <button class="btn sm" id="np-demo">用示例网络</button>'
    + '    <button class="btn sm ghost" id="np-toggle">导入自己的边表</button>'
    + '    <span style="flex:1"></span>'
    + '    <span class="sub">模型</span>'
    + '    <select id="np-model" class="np-sel">'
    + '      <option value="linear">线性阈值网络</option>'
    + '      <option value="ising">Ising 逻辑斯蒂网络</option>'
    + '    </select>'
    + '  </div>'
    + '  <div id="np-import" hidden style="margin-top:10px">'
    + '    <textarea id="np-edges" class="np-ta" rows="5" '
    + 'placeholder="每行一条边：症状A,症状B,权重&#10;例如：疲乏,睡眠障碍,0.42&#10;权重可为负（抑制）。表头 from,to,weight 会自动跳过。"></textarea>'
    + '    <div class="row" style="gap:8px;margin-top:8px">'
    + '      <button class="btn sm" id="np-parse">解析边表</button>'
    + '      <span class="sub">也可以直接粘贴 qgraph / bootnet 导出的边表</span>'
    + '    </div>'
    + '  </div>'
    + '  <div class="np-nodes" id="np-nodes"></div>'
    + '</div>'

    /* 2. 扰动 */
    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>② 扰动设置</b><span class="sub" id="np-modehint"></span></div>'
    + '  <div class="tabs" id="np-modes" style="margin-top:10px"></div>'
    + '  <div id="np-form" style="margin-top:12px"></div>'
    + '  <div class="row" style="gap:10px;margin-top:12px;align-items:center">'
    + '    <button class="btn" id="np-run">开始推演</button>'
    + '    <span class="sub" id="np-st"></span>'
    + '  </div>'
    + '</div>'

    + '<div id="np-out"></div>';

  const modeCn = { ko: '虚拟敲除', kd: '敲降 / 敲升', dose: '剂量-反应', edge: '边扰动', combo: '组合扰动', seq: '序贯优化' };
  const modeHint = {
    ko: '把目标症状的自主激活压到 0，看整网负荷降多少 —— 最直接的那个问题：动它有用吗？',
    kd: '只下调或上调 k 个单位，用于「不可能完全消除、只能减轻」的真实场景。',
    dose: '扫描扰动强度，画出剂量-反应曲线，找平台期与转折点。',
    edge: '切断或削弱指定连边：这是「通讯阻断」，针对的是关系而不是症状本身。',
    combo: '多个症状同时动，用「联合效应 / 各单独效应之和」判断协同还是重叠。',
    seq: '贪心排序：每步挑当前网络下降得最多的那个，施加后重算再挑下一个。',
  };

  /* ---------------- 网络 ---------------- */
  const netInfo = () => {
    const n = S.nodes.length;
    const m = S.W ? S.W.reduce((s, row, i) => s + row.reduce((t, w, j) => t + (j > i && Math.abs(w) > 1e-9 ? 1 : 0), 0), 0) : 0;
    $('#np-netinfo').textContent = n ? (n + ' 个症状 · ' + m + ' 条边 · ' + (S.model === 'ising' ? 'Ising' : '线性'))
      : '还没有网络';
  };

  const paintNodes = () => {
    const box = $('#np-nodes');
    if (!box) return;
    box.innerHTML = S.nodes.length
      ? '<div class="sub" style="margin:10px 0 6px">点节点选中为扰动目标：</div>'
        + S.nodes.map((x) => '<button class="np-chip' + (S.sel.includes(x) ? ' on' : '')
          + '" data-node="' + esc(x) + '">' + esc(x) + '</button>').join('')
      : '';
  };

  const setNet = (net, quiet) => {
    S.nodes = net.nodes || [];
    S.W = net.weights || null;
    S.sel = S.sel.filter((x) => S.nodes.includes(x));
    S.edgeSel = [];
    netInfo();
    paintNodes();
    paintForm();
    if (!quiet) toast('网络已载入：' + S.nodes.length + ' 个症状');
  };

  /* ---------------- 表单 ---------------- */
  const topEdges = (limit) => {
    if (!S.W) return [];
    const out = [];
    S.W.forEach((row, i) => row.forEach((w, j) => {
      if (j > i && Math.abs(w) > 1e-9) out.push({ a: S.nodes[i], b: S.nodes[j], w: Math.abs(w) });
    }));
    return out.sort((x, y) => y.w - x.w).slice(0, limit || 10);
  };

  const paintForm = () => {
    const f = $('#np-form');
    if (!f) return;
    if (!S.nodes.length) { f.innerHTML = '<div class="sub">先载入一个网络。</div>'; return; }
    $('#np-modehint').textContent = modeHint[S.mode] || '';
    const pick = (multi) => '<div class="sub" style="margin-bottom:6px">' + (multi ? '可多选' : '选一个') + '：</div>'
      + '<div class="np-pick">' + S.nodes.map((x) => '<button class="np-chip' + (S.sel.includes(x) ? ' on' : '')
        + '" data-node="' + esc(x) + '">' + esc(x) + '</button>').join('') + '</div>';

    if (S.mode === 'ko') {
      f.innerHTML = pick(true) + '<div class="sub" style="margin-top:8px">'
        + '敲除 = 阈值下调 |τ|+1，即把该症状的自主激活拿掉，连边保持不变。</div>';
    } else if (S.mode === 'kd') {
      f.innerHTML = pick(true)
        + '<div class="row" style="gap:10px;margin-top:12px;flex-wrap:wrap;align-items:center">'
        + '  <span class="sub">力度 k</span>'
        + '  <input type="range" id="np-k" min="0.2" max="3" step="0.2" value="' + Math.abs(S.k) + '" style="width:180px">'
        + '  <b id="np-kv" class="mono">' + Math.abs(S.k).toFixed(1) + '</b>'
        + '  <select id="np-dir" class="np-sel">'
        + '    <option value="-1"' + (S.k < 0 ? ' selected' : '') + '>下调（敲降）</option>'
        + '    <option value="1"' + (S.k > 0 ? ' selected' : '') + '>上调（敲升）</option>'
        + '  </select>'
        + '  <span class="sub">1 个单位 = 该症状自主激活 |τ|+1</span>'
        + '</div>';
    } else if (S.mode === 'dose') {
      f.innerHTML = pick(false)
        + '<div class="row" style="gap:10px;margin-top:12px;flex-wrap:wrap;align-items:center">'
        + '  <span class="sub">k 从</span><input class="np-num" id="np-kmin" value="' + S.kmin + '">'
        + '  <span class="sub">到</span><input class="np-num" id="np-kmax" value="' + S.kmax + '">'
        + '  <span class="sub">步长</span><input class="np-num" id="np-step" value="' + S.step + '">'
        + '  <span class="sub">k&lt;0 下调、k&gt;0 上调</span>'
        + '</div>';
    } else if (S.mode === 'edge') {
      const cands = topEdges(12);
      f.innerHTML = '<div class="sub" style="margin-bottom:6px">勾选要干预的连边（按 |权重| 排前 12）：</div>'
        + '<div class="np-pick">' + cands.map((e, i) => '<button class="np-chip" data-edge="' + i + '">'
          + esc(e.a) + ' — ' + esc(e.b) + ' <i class="mono">' + e.w.toFixed(2) + '</i></button>').join('') + '</div>'
        + '<div class="row" style="gap:10px;margin-top:10px;align-items:center">'
        + '  <span class="sub">削弱比例</span>'
        + '  <input type="range" id="np-frac" min="0.2" max="1" step="0.1" value="1" style="width:180px">'
        + '  <b id="np-fracv" class="mono">100%</b><span class="sub">100% = 完全切断</span>'
        + '</div>';
      f._cands = cands;
    } else if (S.mode === 'combo') {
      f.innerHTML = pick(true)
        + '<div class="row" style="gap:10px;margin-top:12px;flex-wrap:wrap;align-items:center">'
        + '  <span class="sub">统一力度 k</span>'
        + '  <input type="range" id="np-k" min="0.2" max="2" step="0.2" value="' + Math.abs(S.k) + '" style="width:180px">'
        + '  <b id="np-kv" class="mono">' + Math.abs(S.k).toFixed(1) + '</b>'
        + '  <span class="sub">各目标按同一力度下调，用「联合 / 单独之和」判断协同</span>'
        + '</div>';
    } else {
      f.innerHTML = '<div class="sub" style="margin-bottom:6px">候选池（不选则全用）：</div>'
        + '<div class="np-pick">' + S.nodes.map((x) => '<button class="np-chip' + (S.sel.includes(x) ? ' on' : '')
          + '" data-node="' + esc(x) + '">' + esc(x) + '</button>').join('') + '</div>'
        + '<div class="row" style="gap:10px;margin-top:12px;flex-wrap:wrap;align-items:center">'
        + '  <span class="sub">每步力度 k</span>'
        + '  <input type="range" id="np-k" min="0.2" max="2" step="0.2" value="' + Math.abs(S.k) + '" style="width:180px">'
        + '  <b id="np-kv" class="mono">' + Math.abs(S.k).toFixed(1) + '</b>'
        + '  <span class="sub">最多步数</span><input class="np-num" id="np-steps" value="6">'
        + '</div>';
    }
    bindForm();
  };

  const bindForm = () => {
    $$('#np-form .np-chip[data-node], #np-nodes .np-chip[data-node]').forEach((b) => {
      b.onclick = () => {
        const name = b.getAttribute('data-node');
        /* 剂量-反应只针对一个症状，点已选中的那个不该被取消 —— 否则一按就空，
         * 用户以为按钮没反应（run 会直接 return）。 */
        if (S.mode === 'dose') {
          S.sel = [name];
        } else {
          const at = S.sel.indexOf(name);
          if (at >= 0) S.sel.splice(at, 1); else S.sel.push(name);
        }
        paintNodes();
        paintForm();
      };
    });
    $$('#np-form .np-chip[data-edge]').forEach((b) => {
      b.onclick = () => {
        const i = parseInt(b.getAttribute('data-edge'), 10);
        const e = ($('#np-form')._cands || [])[i];
        if (!e) return;
        const at = S.edgeSel.findIndex((x) => x[0] === e.a && x[1] === e.b);
        if (at >= 0) { S.edgeSel.splice(at, 1); b.classList.remove('on'); }
        else { S.edgeSel.push([e.a, e.b, parseFloat($('#np-frac') ? $('#np-frac').value : 1)]); b.classList.add('on'); }
      };
    });
    const k = $('#np-k');
    if (k) k.oninput = () => { $('#np-kv').textContent = parseFloat(k.value).toFixed(1); };
    const fr = $('#np-frac');
    if (fr) fr.oninput = () => { $('#np-fracv').textContent = Math.round(fr.value * 100) + '%'; };
  };

  /* ---------------- 运行 ---------------- */
  const payload = () => {
    const dirEl = $('#np-dir');
    const dir = dirEl ? parseInt(dirEl.value, 10) : -1;
    const kEl = $('#np-k');
    const kAbs = kEl ? parseFloat(kEl.value) : 1;
    const body = {
      model: S.model,
      mode: S.mode,
      nodes: S.nodes,
      weights: S.W,
      targets: S.sel,
    };
    if (S.mode === 'kd') { body.k = kAbs; body.direction = dir; }
    else if (S.mode === 'dose') {
      body.kmin = parseFloat($('#np-kmin').value) || -3;
      body.kmax = parseFloat($('#np-kmax').value) || 3;
      body.step = parseFloat($('#np-step').value) || 0.25;
    } else if (S.mode === 'edge') {
      body.edges = S.edgeSel.map((x) => [x[0], x[1], parseFloat($('#np-frac') ? $('#np-frac').value : 1)]);
    } else if (S.mode === 'combo') {
      body.groups = S.sel.map((n) => ({ node: n, k: -kAbs }));
    } else if (S.mode === 'seq') {
      body.k = -kAbs;
      body.pool = S.sel.length ? S.sel : null;
      body.steps_max = parseInt($('#np-steps').value, 10) || 6;
    }
    return body;
  };

  const run = async () => {
    if (S.busy) return;
    if (!S.nodes.length) { toast('先载入网络', true); return; }
    if (S.mode !== 'seq' && !S.sel.length && S.mode !== 'edge') { toast('先选扰动目标节点', true); return; }
    if (S.mode === 'edge' && !S.edgeSel.length) { toast('先勾选要干预的连边', true); return; }
    S.busy = true;
    $('#np-st').textContent = '推演中…';
    try {
      const d = await api('/api/tools/net/run', { method: 'POST', body: JSON.stringify(payload()) });
      S.res = d;
      paintResult(d);
      $('#np-st').textContent = d.mode_cn + ' 完成 · ' + Math.round(d.delta_pct * 100) / 100 + '%';
      const box = $('#np-out');
      if (box && typeof box.scrollIntoView === 'function') box.scrollIntoView({ block: 'start', behavior: 'smooth' });
    } catch (e) {
      $('#np-st').textContent = '失败';
      toast(e.message, true);
    } finally {
      S.busy = false;
    }
  };

  /* ---------------- 结果 ---------------- */
  const curveSvg = (curve) => {
    if (!curve || curve.length < 2) return '';
    const W = 560, H = 210, padL = 52, padB = 34, padT = 16, padR = 14;
    const ks = curve.map((c) => c.k);
    const vs = curve.map((c) => c.burden);
    const x0 = Math.min.apply(null, ks), x1 = Math.max.apply(null, ks);
    const y0 = Math.min.apply(null, vs.concat([0])), y1 = Math.max.apply(null, vs);
    const sx = (v) => padL + (v - x0) / Math.max(1e-9, x1 - x0) * (W - padL - padR);
    const sy = (v) => H - padB - (v - y0) / Math.max(1e-9, y1 - y0) * (H - padT - padB);
    const pts = curve.map((c) => sx(c.k).toFixed(1) + ',' + sy(c.burden).toFixed(1)).join(' ');
    const zeroY = sy(0).toFixed(1);
    const best = curve.reduce((a, b) => (b.burden < a.burden ? b : a), curve[0]);
    return '<svg class="np-svg" viewBox="0 0 ' + W + ' ' + H + '" role="img">'
      + '<line x1="' + padL + '" y1="' + padT + '" x2="' + padL + '" y2="' + (H - padB) + '" stroke="#dfe5ef"/>'
      + '<line x1="' + padL + '" y1="' + (H - padB) + '" x2="' + (W - padR) + '" y2="' + (H - padB) + '" stroke="#dfe5ef"/>'
      + (y0 < 0 && y1 > 0 ? '<line x1="' + padL + '" y1="' + zeroY + '" x2="' + (W - padR) + '" y2="' + zeroY
        + '" stroke="#cfd8e6" stroke-dasharray="4 3"/>' : '')
      + '<polyline points="' + pts + '" fill="none" stroke="#2F6BFF" stroke-width="2"/>'
      + '<circle cx="' + sx(best.k).toFixed(1) + '" cy="' + sy(best.burden).toFixed(1) + '" r="4" fill="#2F6BFF"/>'
      + '<text x="' + (sx(best.k) + 8).toFixed(1) + '" y="' + (sy(best.burden) - 8).toFixed(1)
      + '" font-size="11" fill="#2F6BFF">最低 ' + best.burden.toFixed(2) + '（k=' + best.k + '）</text>'
      + '<text x="' + padL + '" y="' + (H - 8) + '" font-size="11" fill="#94a3b8">k（&lt;0 下调 / &gt;0 上调）</text>'
      + '<text x="6" y="' + (padT + 10) + '" font-size="11" fill="#94a3b8">总负荷</text>'
      + '</svg>';
  };

  const paintResult = (r) => {
    const box = $('#np-out');
    const up = r.delta <= 0;
    const rows = (r.table || []).map((t) => '<tr>'
      + '<td class="np-td-n">' + esc(t.node) + '</td>'
      + '<td>' + t.x0 + '</td><td>' + t.x1 + '</td>'
      + '<td class="' + (t.delta < 0 ? 'np-down' : 'np-up') + '">' + (t.delta > 0 ? '+' : '') + t.delta + '</td>'
      + '<td class="' + (t.delta < 0 ? 'np-down' : 'np-up') + '">' + (t.pct > 0 ? '+' : '') + t.pct + '%</td></tr>').join('');

    const seq = (r.seq || []).map((s) => '<tr><td>' + s.step + '</td><td class="np-td-n">' + esc(s.node)
      + '</td><td>' + s.burden + '</td><td class="np-down">-' + s.gain + '</td><td>' + s.pct + '%</td></tr>').join('');

    const add = r.additivity ? '<div class="np-add">联合效应 <b>' + r.additivity.joint
      + '</b> ／ 各单独效应之和 <b>' + r.additivity.sum_single + '</b> → 比值 <b>'
      + (r.additivity.ratio == null ? '—' : r.additivity.ratio) + '</b>'
      + '<div class="sub">' + (r.additivity.ratio > 1.1 ? '＞1：协同，值得联合干预'
        : r.additivity.ratio < 0.9 ? '＜1：重叠，做一件就够' : '≈1：基本可加') + '</div></div>' : '';

    const improved = (r.table || []).filter((t) => t.delta < 0).length;
    const worse = (r.table || []).filter((t) => t.delta > 0).length;

    box.innerHTML = ''
      + '<div class="card tight" style="margin-top:12px">'
      + '  <div class="row spread"><b>③ 推演结果</b><span class="sub">' + esc(r.mode_cn) + ' · '
      + (r.model === 'ising' ? 'Ising' : '线性阈值') + ' · ' + r.n_edges + ' 条边</span></div>'
      + '  <div class="np-kpi">'
      + '    <div><span>基线总负荷</span><b>' + r.base.burden + '</b></div>'
      + '    <div><span>扰动后</span><b>' + r.pert.burden + '</b></div>'
      + '    <div><span>变化</span><b class="' + (up ? 'np-down' : 'np-up') + '">'
      + (r.delta > 0 ? '+' : '') + r.delta + '（' + (r.delta_pct > 0 ? '+' : '') + r.delta_pct + '%）</b></div>'
      + '    <div><span>改善 / 恶化节点</span><b>' + improved + ' / ' + worse + '</b></div>'
      + '  </div>'
      + (r.curve ? '<div class="np-sec-h">剂量-反应曲线</div>' + curveSvg(r.curve)
        + '<div class="sub">曲线走平的地方，就是「再加大力度也没用」；出现陡降段的前后，是干预力度该落在的区间。</div>' : '')
      + add
      + (r.seq && r.seq.length ? '<div class="np-sec-h">干预顺序（贪心）</div>'
        + '<table class="np-tbl"><thead><tr><th>#</th><th>症状</th><th>累计负荷</th><th>本步下降</th><th>占基线</th></tr></thead>'
        + '<tbody>' + seq + '</tbody></table>' : '')
      + '<div class="np-sec-h">各节点变化（按 |Δ| 排序）</div>'
      + '<table class="np-tbl"><thead><tr><th>症状</th><th>基线</th><th>扰动后</th><th>Δ</th><th>相对变化</th></tr></thead>'
      + '<tbody>' + rows + '</tbody></table>'
      + '<div class="row" style="gap:8px;margin-top:12px">'
      + '  <button class="btn sm ghost" id="np-csv">导出 CSV</button>'
      + '  <span class="sub">' + esc(r.caveat) + '</span>'
      + '</div>'
      + (r.notes && r.notes.length ? '<ul class="np-notes">' + r.notes.map((x) => '<li>' + esc(x) + '</li>').join('') + '</ul>' : '')
      + '</div>'
      + methodCard(r);

    const csvBtn = $('#np-csv');
    if (csvBtn) {
      csvBtn.onclick = () => {
        const lines = ['node,x_base,x_pert,delta,pct'];
        (r.table || []).forEach((t) => lines.push([t.node, t.x0, t.x1, t.delta, t.pct].join(',')));
        const blob = new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' });
        const a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = 'net_perturb_' + r.mode + '.csv';
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 2000);
      };
    }
  };

  /* 方法依据：只摘方法本身，不搬整篇文章；原文留在 assets/docs 里可下载 */
  const methodCard = (r) => ''
    + '<div class="card tight" style="margin-top:12px">'
    + '  <details class="np-method"><summary>方法依据与边界（点开）</summary>'
    + '  <div class="np-mtd">'
    + '    <p><b>模型</b>：线性阈值网络 x = W·x + τ，闭式解 x* = (I−W)⁻¹τ；'
    + 'Ising 网络用平均场迭代 p<sub>i</sub> = σ(τ<sub>i</sub> + Σw<sub>ij</sub>p<sub>j</sub>)。'
    + '扰动只改阈值 τ 或连边 W，不动其余结构，再比较总负荷 Σx。</p>'
    + '    <p><b>六类扰动</b>：虚拟敲除（阈值极端下调）／敲降敲升（k 个单位）／剂量-反应（扫 k）／'
    + '边扰动=通讯阻断（削弱 w<sub>ij</sub>）／组合扰动（多节点同动，看协同比值）／序贯优化（贪心排序，NIRA 思路）。</p>'
    + '    <p><b>不能说什么</b>：这是模型内的反事实推演，不是临床试验效应；结论的可靠性取决于上游网络'
    + '（样本量、稳定性系数 CS、是否控制混杂）。中心性高不等于干预优先级高 —— 正好相反，'
    + '本工具的价值就在于把「结构重要」和「动它有用」分开。</p>'
    + '    <p><b>原文</b>：《症状网络虚拟扰动的方法学框架与应用前景》（13 章，2026-07 版）'
    + '　<a href="assets/docs/symptom-network.md" download>下载 .md</a></p>'
    + '  </div></details></div>';

  /* ---------------- 绑定 ---------------- */
  $('#np-back').onclick = () => { location.hash = '#/market?sec=analysis'; };
  $('#np-demo').onclick = () => {
    if (!S.man) return;
    S.sel = [S.man.example.nodes[0]];
    setNet({ nodes: S.man.example.nodes, weights: S.man.example.weights });
    $('#np-out').replaceChildren();
    $('#np-st').textContent = '已选示例目标「' + S.sel[0] + '」，可更换目标后运行';
  };
  $('#np-toggle').onclick = () => {
    const box = $('#np-import');
    box.hidden = !box.hidden;
  };
  $('#np-parse').onclick = async () => {
    const text = $('#np-edges').value;
    if (!text.trim()) { toast('先把边表粘进来', true); return; }
    try {
      const d = await api('/api/tools/net/parse', { method: 'POST', body: JSON.stringify({ text }) });
      setNet(d);
      $('#np-import').hidden = true;
    } catch (e) { toast(e.message, true); }
  };
  $('#np-model').onchange = (e) => { S.model = e.target.value; netInfo(); };
  $('#np-modes').onclick = (e) => {
    const b = e.target.closest('button[data-m]');
    if (!b) return;
    S.mode = b.getAttribute('data-m');
    S.sel = S.mode === 'dose' ? S.sel.slice(0, 1) : S.sel;
    $$('#np-modes button').forEach((x) => x.classList.toggle('on', x === b));
    paintForm();
    paintNodes();
  };
  $('#np-run').onclick = run;

  const paintModes = () => {
    const modes = (S.man && S.man.modes) || [
      { key: 'ko', cn: '虚拟敲除' }, { key: 'kd', cn: '敲降 / 敲升' }, { key: 'dose', cn: '剂量-反应' },
      { key: 'edge', cn: '边扰动' }, { key: 'combo', cn: '组合扰动' }, { key: 'seq', cn: '序贯优化' }];
    $('#np-modes').innerHTML = modes.map((m) => '<button class="tab' + (m.key === S.mode ? ' on' : '')
      + '" data-m="' + m.key + '">' + (modeCn[m.key] || m.cn) + '</button>').join('');
  };

  /* 初始：拿 manifest（示例网络 + 模式表），失败就用内置兜底 */
  api('/api/tools/net/manifest').then((d) => {
    S.man = d;
    paintModes();
    setNet({ nodes: d.example.nodes, weights: d.example.weights }, true);
  }).catch(() => {
    paintModes();
    $('#np-netinfo').textContent = '示例网络加载失败，可手动导入边表';
    paintForm();
  });
};
