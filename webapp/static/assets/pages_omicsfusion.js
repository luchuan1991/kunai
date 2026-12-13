/* 多组学智能融合：把《智驭医学未来》第 13 章（SNF / NMF 整合分型）与
 * 第 29—32 章（早期 / 中期 / 晚期融合、缺失组学稳健性）拆成两件能直接跑的事。
 *
 * 页面的三段跟现有工具保持一致：① 数据 → ② 任务与参数 → ③ 结果。
 * 所有计算在后端 app/omics_fusion.py，本页只负责取值、画图、给结论。
 */

Pages.omicsFusion = function (view) {
  setTitle('多组学智能融合',
    '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / 多组学智能融合', 'tools');

  const S = {
    task: 'cluster',
    blocks: [],          // [{name, text}]
    res: null,
    busy: false,
    truth: null,
  };

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px;align-items:flex-start">'
    + '    <div style="min-width:0">'
    + '      <div class="row" style="gap:8px;align-items:center">'
    + '        <b style="font-size:17px">多组学智能融合</b>'
    + '        <span class="badge" style="background:#EAF1FF;color:#2F80ED">本地计算 · SNF / NMF / 三种融合</span>'
    + '      </div>'
    + '      <div class="sub" style="margin-top:8px;line-height:1.8;max-width:880px">'
    + '        同一批样本、两路以上组学：<b>无监督</b>走 SNF 相似度融合 + 谱聚类做分子分型，'
    + '并用共享因子 NMF 交叉印证；<b>有监督</b>把早期 / 中期 / 晚期三条融合路线放在同一套分层交叉验证里比 AUC，'
    + '再逐个抠掉一种组学看模型有多依赖它。'
    + '      </div>'
    + '    </div>'
    + '    <button class="btn sm ghost" id="of-back">← 返回分析工具</button>'
    + '  </div>'
    + '</div>'

    /* ① 数据 */
    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>① 组学矩阵</b><span class="sub" id="of-datahint">还没有数据</span></div>'
    + '  <div class="row" style="gap:8px;margin-top:10px;flex-wrap:wrap">'
    + '    <button class="btn sm" id="of-demo">载入示例数据</button>'
    + '    <button class="btn sm ghost" id="of-dl">下载示例 CSV（看格式）</button>'
    + '    <button class="btn sm ghost" id="of-clear">清空</button>'
    + '  </div>'
    + '  <div class="sub" style="margin-top:8px">'
    + '    每个组学一张表：首行表头，第一列样本 ID（各组学必须用同一套写法），其余列是特征。'
    + '    至少两个组学、至少 8 个共有样本。'
    + '  </div>'
    + '  <div class="of-slots" id="of-slots"></div>'
    + '</div>'

    /* ② 任务 */
    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>② 任务与参数</b><span class="sub" id="of-taskhint"></span></div>'
    + '  <div class="tabs" id="of-tabs" style="margin-top:10px">'
    + '    <button class="tab on" data-t="cluster">整合分型（无监督）</button>'
    + '    <button class="tab" data-t="predict">融合预测（有监督）</button>'
    + '  </div>'
    + '  <div id="of-form" style="margin-top:12px"></div>'
    + '  <div class="row" style="gap:10px;margin-top:12px;align-items:center">'
    + '    <button class="btn" id="of-run">开始计算</button>'
    + '    <span class="sub" id="of-st"></span>'
    + '  </div>'
    + '</div>'

    + '<div id="of-out"></div>';

  const SAMPLE_SLOTS = 3;

  /* ---------------- ① 数据槽 ---------------- */
  const paintSlots = () => {
    const box = $('#of-slots');
    if (!box) return;
    const rows = [];
    for (let i = 0; i < SAMPLE_SLOTS; i += 1) {
      const b = S.blocks[i] || { name: '', text: '' };
      const filled = !!(b.text && b.text.trim());
      rows.push('<div class="of-slot' + (filled ? ' on' : '') + '">'
        + '<div class="of-slot-h">'
        + '  <input class="of-name" data-i="' + i + '" value="' + esc(b.name || '') + '" placeholder="组学名，如 转录组">'
        + '  <span class="sub">' + (filled ? (b.text.split('\n').length - 1) + ' 行' : '空') + '</span>'
        + '  <input type="file" accept=".csv,.tsv,.txt" data-file="' + i + '" id="of-f' + i + '" hidden>'
        + '  <button class="btn sm ghost" data-pick="' + i + '">选择 CSV</button>'
        + '  <button class="btn sm ghost" data-paste="' + i + '">粘贴</button>'
        + '</div>'
        + '<textarea class="of-ta" data-ta="' + i + '" rows="3" '
        + 'placeholder="ID,f1,f2,...&#10;S001,0.12,-0.4,...">' + esc(b.text || '') + '</textarea>'
        + '</div>');
    }
    box.innerHTML = rows.join('');
    const n = S.blocks.filter((b) => b && b.text && b.text.trim()).length;
    $('#of-datahint').textContent = n ? (n + ' 路组学已就绪') : '还没有数据';

    $$('#of-slots .of-ta').forEach((t) => {
      t.oninput = () => {
        const i = parseInt(t.getAttribute('data-ta'), 10);
        S.blocks[i] = Object.assign({}, S.blocks[i], { text: t.value });
        const hint = $('#of-datahint');
        const m = S.blocks.filter((b) => b && b.text && b.text.trim()).length;
        if (hint) hint.textContent = m ? (m + ' 路组学已就绪') : '还没有数据';
      };
    });
    $$('#of-slots .of-name').forEach((inp) => {
      inp.oninput = () => {
        const i = parseInt(inp.getAttribute('data-i'), 10);
        S.blocks[i] = Object.assign({ name: '组学' + (i + 1), text: '' }, S.blocks[i], { name: inp.value });
      };
    });
    $$('#of-slots [data-pick]').forEach((b) => {
      b.onclick = () => { const i = b.getAttribute('data-pick'); const f = $('#of-f' + i); if (f) f.click(); };
    });
    $$('#of-slots input[type=file]').forEach((f) => {
      f.onchange = () => {
        const file = f.files && f.files[0];
        if (!file) return;
        const i = parseInt(f.getAttribute('data-file'), 10);
        const rd = new FileReader();
        rd.onload = () => {
          S.blocks[i] = { name: (S.blocks[i] && S.blocks[i].name) || file.name.replace(/\.[^.]+$/, ''), text: String(rd.result || '') };
          paintSlots();
          toast('已读入 ' + file.name);
        };
        rd.readAsText(file, 'utf-8');
      };
    });
    $$('#of-slots [data-paste]').forEach((b) => {
      b.onclick = () => {
        const i = parseInt(b.getAttribute('data-paste'), 10);
        const ta = $('#of-slots .of-ta[data-ta="' + i + '"]');
        if (ta) { ta.focus(); toast('已聚焦第 ' + (i + 1) + ' 个框，Ctrl+V 粘贴'); }
      };
    });
  };

  /* ---------------- ② 参数表单 ---------------- */
  const paintForm = () => {
    const f = $('#of-form');
    if (!f) return;
    if (S.task === 'cluster') {
      $('#of-taskhint').textContent = '给样本分型：不预设标签，看数据本身有没有稳定的簇结构。';
      f.innerHTML = ''
        + '<div class="row" style="gap:12px;flex-wrap:wrap;align-items:center">'
        + '  <span class="sub">分几簇</span><input class="of-num" id="of-k-clu" value="3">'
        + '  <span class="sub">K 近邻</span><input class="of-num" id="of-k" value="20">'
        + '  <span class="sub">μ（核宽度）</span><input class="of-num" id="of-mu" value="0.5">'
        + '  <span class="sub">迭代 T</span><input class="of-num" id="of-t" value="20">'
        + '  <span class="sub">随机种子</span><input class="of-num" id="of-seed" value="42">'
        + '</div>';
    } else {
      $('#of-taskhint').textContent = '有标签（0/1）时比较三条融合路线，并看缺组学掉多少。';
      f.innerHTML = ''
        + '<div class="sub" style="margin-bottom:6px">标签（0/1，逗号或空格分隔，顺序与样本 ID 一致；用示例数据可留空自动取内置标签）：</div>'
        + '<textarea class="of-ta" id="of-labels" rows="2" placeholder="0,1,0,1,..."></textarea>'
        + '<div class="row" style="gap:12px;flex-wrap:wrap;align-items:center;margin-top:10px">'
        + '  <span class="sub">交叉验证折数</span><input class="of-num" id="of-cv" value="5">'
        + '  <span class="sub">每路保留维数</span><input class="of-num" id="of-ncomp" value="10">'
        + '  <span class="sub">L2 正则</span><input class="of-num" id="of-lam" value="1.0">'
        + '  <span class="sub">随机种子</span><input class="of-num" id="of-seed2" value="42">'
        + '</div>';
    }
  };

  /* ---------------- ③ 结果 ---------------- */
  const scatterSvg = (pts, labels, k) => {
    const W = 520, H = 330, pad = 26;
    const xs = pts.map((p) => p[0]);
    const ys = pts.map((p) => p[1]);
    const x0 = Math.min.apply(null, xs), x1 = Math.max.apply(null, xs);
    const y0 = Math.min.apply(null, ys), y1 = Math.max.apply(null, ys);
    const sx = (v) => pad + (v - x0) / Math.max(1e-9, x1 - x0) * (W - pad * 2);
    const sy = (v) => H - pad - (v - y0) / Math.max(1e-9, y1 - y0) * (H - pad * 2);
    const COLORS = ['#2F6BFF', '#E8672B', '#1E8E3E', '#8E44AD', '#C0392B'];
    const dots = pts.map((p, i) => '<circle cx="' + sx(p[0]).toFixed(1) + '" cy="' + sy(p[1]).toFixed(1)
      + '" r="3.4" fill="' + COLORS[labels[i] % COLORS.length] + '" fill-opacity="0.82"/>').join('');
    const legend = Array.from({ length: k }, (_, c) => '<g transform="translate(' + (pad + c * 86) + ',' + (H - 8) + ')">'
      + '<rect width="9" height="9" rx="2" fill="' + COLORS[c % COLORS.length] + '"/>'
      + '<text x="13" y="8.5" font-size="11" fill="#64748b">簇 ' + (c + 1) + '</text></g>').join('');
    return '<svg class="of-svg" viewBox="0 0 ' + W + ' ' + H + '">'
      + '<rect x="' + pad + '" y="' + pad + '" width="' + (W - pad * 2) + '" height="' + (H - pad * 2)
      + '" fill="#fbfcfe" stroke="#eef1f6" rx="8"/>' + dots + legend + '</svg>';
  };

  const barSvg = (rows) => {
    const W = 520, H = 200, pad = 34, gap = 26;
    const bw = (W - pad * 2 - gap * (rows.length - 1)) / rows.length;
    const bars = rows.map((r, i) => {
      const h = Math.max(2, (r.auc || 0) * (H - 60));
      const x = pad + i * (bw + gap);
      return '<rect x="' + x.toFixed(1) + '" y="' + (H - 26 - h).toFixed(1) + '" width="' + bw.toFixed(1)
        + '" height="' + h.toFixed(1) + '" rx="4" fill="#2F6BFF" fill-opacity="' + (0.55 + i * 0.15) + '"/>'
        + '<text x="' + (x + bw / 2).toFixed(1) + '" y="' + (H - 32 - h).toFixed(1)
        + '" font-size="11" text-anchor="middle" fill="#2F6BFF">' + (r.auc || 0).toFixed(3) + '</text>'
        + '<text x="' + (x + bw / 2).toFixed(1) + '" y="' + (H - 8) + '" font-size="10.5" text-anchor="middle"'
        + ' fill="#64748b">' + esc(r.short || r.key) + '</text>';
    }).join('');
    return '<svg class="of-svg" viewBox="0 0 ' + W + ' ' + H + '">'
      + '<line x1="' + pad + '" y1="' + (H - 26) + '" x2="' + (W - pad + 6) + '" y2="' + (H - 26) + '" stroke="#dfe5ef"/>'
      + bars + '</svg>';
  };

  const paintResult = (r) => {
    const box = $('#of-out');
    if (r.task === 'cluster') {
      const per = r.per_omics.map((x) => '<tr><td class="of-td-n">' + esc(x.name) + '</td><td>' + x.p
        + '</td><td>' + x.silhouette + '</td></tr>').join('');
      box.innerHTML = ''
        + '<div class="card tight" data-task="cluster" style="margin-top:12px">'
        + '  <div class="row spread"><b>③ 分型结果</b><span class="sub">' + r.n + ' 样本 · '
        + r.n_omics + ' 路组学 · ' + esc(r.params.n_clusters) + ' 簇</span></div>'
        + '  <div class="of-kpi">'
        + '    <div><span>融合轮廓系数</span><b>' + r.silhouette + '</b></div>'
        + '    <div><span>与真值 ARI</span><b>' + (r.ari_with_truth == null ? '—' : r.ari_with_truth) + '</b></div>'
        + '    <div><span>NMF 一致性 ARI</span><b>' + r.nmf.ari_with_snf + '</b></div>'
        + '    <div><span>簇大小</span><b>' + r.sizes.join(' / ') + '</b></div>'
        + '  </div>'
        + '  <div class="of-two">'
        + '    <div><div class="of-sec-h">谱嵌入（按簇着色）</div>' + scatterSvg(r.embed, r.clusters, r.params.n_clusters) + '</div>'
        + '    <div><div class="of-sec-h">单组学 vs 融合</div>'
        + '      <table class="of-tbl"><thead><tr><th>组学</th><th>特征数</th><th>单独轮廓</th></tr></thead>'
        + '      <tbody>' + per + '<tr class="of-hl"><td class="of-td-n">融合</td><td>—</td><td>'
        + r.silhouette + '</td></tr></tbody></table>'
        + '      <div class="sub" style="margin-top:8px">融合后应当高于最弱的一路；若还不如单组学，'
        + '说明这一路是噪声，先把它剔掉再分型。</div></div>'
        + '  </div>'
        + '  <div class="row" style="gap:8px;margin-top:12px">'
        + '    <button class="btn sm ghost" id="of-csv">导出样本分型 CSV</button>'
        + '    <span class="sub">NMF 与 SNF 两条线 ARI 越高，分型越不依赖算法选择。</span></div>'
        + '  <ul class="of-notes">' + (r.notes || []).map((x) => '<li>' + esc(x) + '</li>').join('') + '</ul>'
        + '</div>' + methodCard();
      const btn = $('#of-csv');
      if (btn) {
        btn.onclick = () => {
          const lines = ['ID,cluster'];
          r.samples.forEach((s, i) => lines.push(s + ',' + (r.clusters[i] + 1)));
          download('omics_clusters.csv', lines.join('\r\n'));
        };
      }
    } else {
      const strat = r.strategies.map((x) => '<tr><td class="of-td-n">' + esc(x.name) + '</td><td>'
        + x.auc.toFixed(3) + '</td><td>±' + x.sd.toFixed(3) + '</td><td class="sub">'
        + x.folds.map((v) => v.toFixed(2)).join(' / ') + '</td></tr>').join('');
      const rob = r.robust.map((x) => '<tr><td class="of-td-n">去掉 ' + esc(x.missing) + '</td><td>'
        + x.auc.toFixed(3) + '</td><td class="' + (x.drop > 0.03 ? 'of-bad' : 'of-ok') + '">'
        + (x.drop > 0 ? '−' : '+') + Math.abs(x.drop).toFixed(3) + '</td></tr>').join('');
      box.innerHTML = ''
        + '<div class="card tight" data-task="predict" style="margin-top:12px">'
        + '  <div class="row spread"><b>③ 融合预测</b><span class="sub">' + r.n + ' 样本 · '
        + r.cv + ' 折 · 阳性 ' + r.positives + ' · 最优 ' + esc(r.best) + '</span></div>'
        + '  <div class="of-two">'
        + '    <div><div class="of-sec-h">三条融合路线的 AUC</div>' + barSvg(r.strategies) + '</div>'
        + '    <div><div class="of-sec-h">缺失一种组学后</div>'
        + '      <table class="of-tbl"><thead><tr><th>情形</th><th>AUC</th><th>变化</th></tr></thead>'
        + '      <tbody>' + rob + '</tbody></table>'
        + '      <div class="sub" style="margin-top:8px">把该组学在测试折上整体置零（等于只用训练均值）——'
        + '掉得越少，模型越不依赖那一路数据。</div></div>'
        + '  </div>'
        + '  <div class="of-sec-h">逐折明细</div>'
        + '  <table class="of-tbl"><thead><tr><th>路线</th><th>平均 AUC</th><th>标准差</th><th>各折</th></tr></thead>'
        + '  <tbody>' + strat + '</tbody></table>'
        + '  <ul class="of-notes">' + (r.notes || []).map((x) => '<li>' + esc(x) + '</li>').join('') + '</ul>'
        + '</div>' + methodCard();
    }
  };

  const methodCard = () => ''
    + '<div class="card tight" style="margin-top:12px"><details class="of-method">'
    + '<summary>方法依据与边界（点开）</summary><div class="of-mtd">'
    + '<p><b>整合分型</b>：SNF 先把每路组学变成样本相似度（局部尺度自适应的指数核 + K 近邻稀疏核），'
    + '再迭代互相融合成一张共识网络，最后在共识网络上做归一化谱聚类；'
    + 'NMF 那条线用「共享样本因子 H + 各自载荷 W<sub>v</sub>」（X<sub>v</sub> ≈ H·W<sub>v</sub>）独立分一次，'
    + '两条线用 ARI 对账。</p>'
    + '<p><b>融合预测</b>：早期＝特征直接拼接；中期＝每路先 PCA 降到低维再拼；晚期＝每路各建一个模型，概率取平均。'
    + '三条路线共用同一套分层折，标准化参数与 PCA 主成分都只在训练折上拟合 —— 否则 AUC 会虚高。</p>'
    + '<p><b>不能说什么</b>：这里的 AUC 是内部交叉验证，样本量小的时候方差很大，别拿 0.03 的差距下结论；'
    + '分型的簇数要结合稳定性（重抽样后 ARI）与临床可解释性，不能只看轮廓系数挑最大。</p>'
    + '<p><b>出处</b>：《智驭医学未来——人工智能与多组学融合创新技术》第 13 章（表示学习与融合策略）、'
    + '第 29—32 章（智能融合模型 / 临床指标预测）。</p>'
    + '</div></details></div>';

  const download = (name, text) => {
    const blob = new Blob(['\ufeff' + text], { type: 'text/csv;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  };

  /* ---------------- 运行 ---------------- */
  const run = async () => {
    if (S.busy) return;
    const filled = S.blocks.filter((b) => b && b.text && b.text.trim());
    if (!S.demoMode && filled.length < 2) { toast('至少要有两路组学（或点「载入示例数据」）', true); return; }
    S.busy = true;
    $('#of-st').textContent = '计算中…';
    try {
      const body = { task: S.task, demo: !!S.demoMode };
      if (!S.demoMode) {
        body.blocks = filled.map((b, i) => ({ name: b.name || ('组学' + (i + 1)), text: b.text }));
      }
      if (S.task === 'cluster') {
        body.n_clusters = parseInt($('#of-k-clu').value, 10) || 3;
        body.k = parseInt($('#of-k').value, 10) || 20;
        body.mu = parseFloat($('#of-mu').value) || 0.5;
        body.t = parseInt($('#of-t').value, 10) || 20;
        body.seed = parseInt($('#of-seed').value, 10) || 42;
      } else {
        const lab = ($('#of-labels').value || '').trim();
        if (lab) body.labels = lab;
        body.cv = parseInt($('#of-cv').value, 10) || 5;
        body.n_comp = parseInt($('#of-ncomp').value, 10) || 10;
        body.lam = parseFloat($('#of-lam').value) || 1.0;
        body.seed = parseInt($('#of-seed2').value, 10) || 42;
      }
      const d = await api('/api/tools/omics/run', { method: 'POST', body: JSON.stringify(body) });
      S.res = d;
      paintResult(d);
      $('#of-st').textContent = (d.task === 'cluster' ? '分型完成' : '交叉验证完成')
        + ' · ' + d.n + ' 样本';
      const out = $('#of-out');
      if (out && typeof out.scrollIntoView === 'function') out.scrollIntoView({ block: 'start', behavior: 'smooth' });
    } catch (e) {
      $('#of-st').textContent = '失败';
      toast(e.message, true);
    } finally {
      S.busy = false;
    }
  };

  /* ---------------- 绑定 ---------------- */
  $('#of-back').onclick = () => { location.hash = '#/market?sec=analysis'; };
  $('#of-demo').onclick = () => {
    S.demoMode = true;
    S.blocks = [];
    paintSlots();
    $('#of-datahint').textContent = '使用内置示例数据（3 路组学 × 180 样本 × 3 簇）';
    toast('已切到示例数据');
  };
  $('#of-clear').onclick = () => {
    S.demoMode = false;
    S.blocks = [];
    paintSlots();
    toast('已清空');
  };
  $('#of-dl').onclick = async () => {
    try {
      const d = await api('/api/tools/omics/demo');
      d.blocks.forEach((b, i) => download('示例_' + (i + 1) + '_' + b.name + '.csv', b.csv));
      toast('已下载 ' + d.blocks.length + ' 个示例 CSV');
    } catch (e) { toast(e.message, true); }
  };
  $('#of-tabs').onclick = (e) => {
    const b = e.target.closest('button[data-t]');
    if (!b) return;
    S.task = b.getAttribute('data-t');
    $$('#of-tabs button').forEach((x) => x.classList.toggle('on', x === b));
    paintForm();
    /* 换任务就把上一次的结果清掉：分型结果留在「融合预测」下面会让人以为跑错了 */
    const out = $('#of-out');
    if (out) out.innerHTML = '';
    const st = $('#of-st');
    if (st) st.textContent = '';
  };
  $('#of-run').onclick = run;

  paintSlots();
  paintForm();
};
