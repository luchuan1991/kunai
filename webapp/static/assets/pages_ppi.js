/* 蛋白互作网络：上传基因表 → STRING 查互作 → degree 排序 → 环形图 + 力导向图。
 *
 * 与 TCMSP 面板的差别：那边只给两张图，这里把「哪些节点没连上」也列出来——
 * 孤立节点是真问题（基因符号写错、或该蛋白在 STRING 里没有人类互作记录），
 * 不显示就等于让人以为网络是完整的。
 */
Pages.ppi = function (view) {
  setTitle('蛋白互作网络', '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / PPI', 'tools');

  const S = { mode: 'ppi', level: 'medium', top: 100, csv: '', rows: [], res: null, busy: false };

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px">'
    + '    <div class="row" style="gap:8px"><b style="font-size:17px">蛋白互作网络（PPI）</b>'
    + '      <span class="badge" style="background:#EAF1FF;color:#2F80ED">STRING v12 本地分析</span></div>'
    + '    <button class="btn sm ghost" id="pp-back">← 返回分析工具</button>'
    + '  </div>'
    + '  <div class="sub" style="margin-top:10px;line-height:1.8">'
    + '    上传基因表（含 <b>gene</b> 列），按 STRING 的 combined score 筛互作边，'
    + '    计算每个节点的 <b>degree</b> 与中介中心性，取 degree 前 N 个核心靶点出图。'
    + '    若表里带 <b>log2FoldChange</b> 与 <b>change</b> 列，节点会按上调 / 下调着色。'
    + '  </div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <b>分析模式</b>'
    + '  <div class="pp-modes">'
    + '    <button class="pp-mode on" data-m="ppi"><b>PPI 网络分析</b>'
    + '      <small>仅需基因列，输出互作网络与 degree 排名</small></button>'
    + '    <button class="pp-mode" data-m="deg"><b>DEG 网络分析</b>'
    + '      <small>需 log2FoldChange 与 change 列，按调控方向着色</small></button>'
    + '  </div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>上传基因 CSV</b><span class="sub" id="pp-count">未选择文件</span></div>'
    + '  <div class="sub">列名需含 gene（也接受 Gene / symbol）。可直接粘贴 CSV 内容</div>'
    + '  <label class="dk-drop" id="pp-drop">'
    + '    <input type="file" id="pp-file" accept=".csv,.txt" hidden>'
    + '    <span id="pp-file-txt">点击选择 CSV 文件</span>'
    + '  </label>'
    + '  <textarea id="pp-text" class="am-ta" spellcheck="false" style="min-height:76px;display:none"'
    + '    placeholder="gene&#10;TP53&#10;EGFR"></textarea>'
    + '  <div class="row" style="gap:10px;margin-top:8px">'
    + '    <button class="btn sm ghost" id="pp-paste">改用手工粘贴</button>'
    + '    <div style="flex:1"></div>'
    + '    <span class="sub" id="pp-hint"></span>'
    + '  </div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <b>互作置信度</b>'
    + '  <div class="sub">STRING combined score 阈值，越高越严格、边越少</div>'
    + '  <div class="pp-levels">'
    + '    <button data-l="low"><b>低</b><small>150</small></button>'
    + '    <button data-l="medium" class="on"><b>中</b><small>400</small></button>'
    + '    <button data-l="high"><b>高</b><small>700</small></button>'
    + '    <button data-l="highest"><b>极高</b><small>900</small></button>'
    + '  </div>'
    + '</div>'

    + '<div class="row spread" style="margin:14px 2px">'
    + '  <span class="sub" id="pp-status"></span>'
    + '  <button class="btn" id="pp-go" disabled>立即开始</button>'
    + '</div>'
    + '<div id="pp-result"></div>';

  const sync = () => {
    $('#pp-go').disabled = !S.rows.length || S.busy;
    $('#pp-status').textContent = S.rows.length ? S.rows.length + ' 个基因待分析' : '';
    $('#pp-hint').textContent = S.mode === 'deg'
      ? '当前为 DEG 模式：表里没有 log2FoldChange / change 列时会降级为普通 PPI'
      : '';
  };

  view.querySelectorAll('.pp-mode').forEach((b) => {
    b.onclick = () => {
      S.mode = b.dataset.m;
      view.querySelectorAll('.pp-mode').forEach((x) => x.classList.toggle('on', x === b));
      sync();
    };
  });
  view.querySelectorAll('.pp-levels button').forEach((b) => {
    b.onclick = () => {
      S.level = b.dataset.l;
      view.querySelectorAll('.pp-levels button').forEach((x) => x.classList.toggle('on', x === b));
    };
  });

  const parseCsv = (txt) => {
    const lines = (txt || '').split(/\r?\n/).filter((l) => l.trim());
    if (!lines.length) return [];
    const head = lines[0].split(',').map((s) => s.trim().toLowerCase());
    const idx = head.findIndex((h) => /^(gene|genes|symbol|gene_name|genesymbol|target)$/.test(h));
    const col = idx >= 0 ? idx : 0;
    const out = [];
    for (const ln of lines.slice(idx >= 0 ? 1 : 0)) {
      const g = (ln.split(',')[col] || '').trim();
      if (g && /^[A-Za-z0-9\-\.]+$/.test(g) && !out.includes(g.toUpperCase())) out.push(g.toUpperCase());
    }
    return out;
  };

  const loadText = (txt, name) => {
    S.csv = txt.replace(/^\uFEFF/, '');
    S.rows = parseCsv(S.csv);
    if (S.rows.length && !/^(gene|genes|symbol|gene_name|genesymbol|target)$/i.test(S.csv.split(/\r?\n/)[0].trim())
        && !S.csv.includes(',')) {
      S.csv = 'gene\n' + S.csv;
    }
    if (name) $('#pp-text').value = S.csv;
    $('#pp-count').textContent = S.rows.length ? S.rows.length + ' 个基因' : '未识别到基因列';
    if (name) $('#pp-file-txt').textContent = name;
    $('#pp-drop').classList.add('has-file');
    sync();
  };

  $('#pp-file').onchange = (e) => {
    const f = e.target.files && e.target.files[0];
    if (!f) return;
    const r = new FileReader();
    r.onload = () => {
      example.clear();
      loadText(String(r.result), f.name);
    };
    r.readAsText(f);
  };
  $('#pp-paste').onclick = () => {
    const ta = $('#pp-text');
    const show = ta.style.display === 'none';
    ta.style.display = show ? '' : 'none';
    if (show) ta.focus();
  };
  $('#pp-text').oninput = (event) => {
    example.clear();
    const input = event.target;
    const caret = input.selectionStart;
    loadText(input.value, '');
    input.setSelectionRange(caret, caret);
  };
  $('#pp-back').onclick = () => { location.hash = '#/market?sec=analysis'; };

  const paintResult = (r) => {
    const figs = r.figures || {};
    const rows = r.rows || [];
    const topN = Math.min(100, rows.filter((x) => x.degree > 0).length);
    const body = rows.slice(0, topN).map((x, i) => '<tr>'
      + '<td>' + (i + 1) + '</td><td class="am-sticky">' + esc(x.gene) + '</td>'
      + '<td><b>' + x.degree + '</b></td><td>' + (x.betweenness ?? '—') + '</td>'
      + '<td>' + (x.log2fc === undefined ? '—' : (x.log2fc > 0 ? '+' : '') + x.log2fc) + '</td>'
      + '<td style="color:' + (x.change === 'up' ? '#C0392B' : (x.change === 'down' ? '#2E7D32' : '#94a3b8'))
      + '">' + esc(x.change || '—') + '</td></tr>').join('');

    $('#pp-result').innerHTML = ''
      + '<div class="card tight" style="margin-top:4px">'
      + '  <div class="row spread" style="margin-bottom:8px">'
      + '    <b>网络概况 <span class="sub">输入 ' + r.n_input + ' 个基因 · 网络 ' + r.n_nodes
      + ' 节点 / ' + r.n_edges + ' 条互作 · 阈值 ' + r.required_score + '</span></b>'
      + '    <button class="btn sm ghost" id="pp-csv">下载 degree 表</button></div>'
      + (r.n_isolated
        ? '<div class="am-warn">有 ' + r.n_isolated
          + ' 个基因在 STRING 中没有达到阈值的互作（孤立节点），可能是符号写法有误，'
          + '或该蛋白缺少人类互作记录。它们不会进入 Top N，也不出现在图里。</div>' : '')
      + (r.n_edges < 5
        ? '<div class="am-warn">互作边只有 ' + r.n_edges
          + ' 条，网络过稀。可把置信度调低到「低 150」，或确认基因符号是 HGNC 官方写法。</div>' : '')
      + (figs.circle ? '<div class="pp-fig"><div class="pp-fig-h">图 1 环形布局：节点沿圆周，弧线为互作</div>'
        + '<img src="' + esc(figs.circle) + '" alt="PPI circular"></div>' : '')
      + (figs.force ? '<div class="pp-fig"><div class="pp-fig-h">图 2 力导向布局：节点大小随 degree</div>'
        + '<img src="' + esc(figs.force) + '" alt="PPI force"></div>' : '')
      + '  <div class="pp-tbl-h">表 1 核心靶点 degree 排名（前 ' + topN + '）</div>'
      + '  <div class="am-wrap" style="max-height:44vh"><table class="am-tab-tbl"><thead><tr>'
      + '<th><b>#</b></th><th><b>gene</b></th><th><b>degree</b><small>直接互作数</small></th>'
      + '<th><b>betweenness</b><small>中介中心性</small></th>'
      + '<th><b>log2FC</b><small>差异倍数</small></th><th><b>change</b></th></tr></thead><tbody>'
      + body + '</tbody></table></div>'
      + '  <div class="am-src">互作来自 STRING v12（Homo sapiens，combined score ≥ '
      + r.required_score + '）。degree 为无向图中直接相连的邻居数；'
      + '中介中心性用无权最短路计算。' + esc(r.note || '') + '</div>'
      + '</div>';

    $('#pp-csv').onclick = () => {
      const cols = ['gene', 'degree', 'betweenness', 'log2fc', 'change'];
      const lines = ['Gene,Degree,Betweenness,log2FoldChange,change'];
      rows.forEach((x) => lines.push(cols.map((c) => {
        const v = x[c] === undefined ? '' : x[c];
        const s = String(v).replace(/"/g, '""');
        return /[,"\n]/.test(s) ? '"' + s + '"' : s;
      }).join(',')));
      const blob = new Blob(['\uFEFF' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'PPI_degree_' + new Date().toISOString().slice(0, 10) + '.csv';
      a.click(); URL.revokeObjectURL(a.href);
    };
  };

  const example = analysisExample('pp', 'ppi', (data) => {
    $('#pp-file').value = '';
    $('#pp-text').style.display = '';
    loadText('gene\n' + data.genes.join('\n'), '示例基因.csv');
  }, true);
  $('#pp-go').onclick = async () => {
    const csv = S.csv;
    if (!S.rows.length) { toast('请先上传或粘贴基因表', true); return; }
    S.busy = true; const b = $('#pp-go'); b.textContent = '查询 STRING…'; b.disabled = true;
    try {
      const r = await api('/api/tools/ppi', {
        method: 'POST', body: JSON.stringify({ csv, level: S.level, top: S.top, local_example: example.isLocal() }),
      });
      S.res = r; paintResult(r);
      $('#pp-result').scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (e) { toast(e.message, true); }
    finally { S.busy = false; b.textContent = '立即开始'; sync(); }
  };

  api('/api/tools/ppi/fields').then((m) => {
    S.top = m.default_top || 100;
  }).catch(() => {});
};
