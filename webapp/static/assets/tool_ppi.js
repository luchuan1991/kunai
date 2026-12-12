/* PPI 蛋白互作网络（页面版）：ID 列表 → STRING 取边 → 可编辑网络图
 *
 * 取边与连接度在后端（/api/ppi/network，带缓存），本页负责录入、参数下发、SVG 排版与导出。
 */
Pages.tool_ppi = function (view, it) {
  const S = {
    rows: [], res: null, info: null,
    params: { includeFc: false, species: 'human', idType: 'uniprot', minScore: 400, useCache: true },
    style: Object.assign({}, PP.DEFAULT_STYLE, { title: '', width: 760, height: 720 }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '调 STRING 取互作边，节点大小=连接度，颜色=log2FC',
  });

  ui.pane('数据',
    '<div class="tk-drop" id="pp-drop">拖入 CSV / XLSX / TXT（第一列蛋白 ID，含 log2FC 时第二列放数值）</div>'
    + '<textarea class="tk-input tk-area" id="pp-text" spellcheck="false" style="height:170px" '
    + 'placeholder="Q86X27&#10;Q9C0D6&#10;P36543  0.85"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="pp-run">跑网络</button>'
    + '<button class="btn sm" id="pp-demo">示例数据</button>'
    + '<button class="btn sm" id="pp-ecsv">导出边表</button>'
    + '<button class="btn sm" id="pp-ncsv">导出节点表</button></div>'
    + '<div class="tk-table" id="pp-table"></div>'
    + '<div class="tk-hint">表格按连接度排序只显示前 30 个；完整结果在导出 CSV 里。</div>');

  ui.pane('参数',
    '<div class="tk-field"><span><label>是否包含 log2FC 列</label></span>'
    + '<span class="tk-switch"><input id="pp-fc" type="checkbox"' + (S.params.includeFc ? ' checked' : '') + '><i></i></span></div>'
    + '<div class="tk-field"><label>物种</label><select class="tk-input" id="pp-species"></select></div>'
    + '<div class="tk-field"><label>ID 类型</label><select class="tk-input" id="pp-idtype">'
    + '<option value="uniprot">uniprot</option><option value="symbol">SYMBOL</option></select></div>'
    + TK.field({ key: 'params.minScore', label: '互作置信度阈值', type: 'number', num: true, min: 150, max: 1000, step: 50 }, S.params.minScore)
    + '<div class="tk-note">阈值是 STRING 的千分制：400=中置信度（默认），700=高，900=最高。'
    + '调高会掉边，孤立蛋白变多；写文章时要把阈值和 STRING 版本一起报出来。</div>'
    + TK.field({ key: 'style.layout', label: '布局', type: 'select',
      options: [{ v: 'circle', t: '圆形' }, { v: 'force', t: '力导向' }] }, S.style.layout)
    + TK.field({ key: 'style.hideIsolated', label: '隐藏孤立蛋白', type: 'switch' }, S.style.hideIsolated));

  ui.pane('样式',
    '<div class="tk-grid2">'
    + TK.field({ key: 'style.posColor', label: '上调', type: 'color' }, S.style.posColor)
    + TK.field({ key: 'style.negColor', label: '下调', type: 'color' }, S.style.negColor)
    + '</div>'
    + TK.field({ key: 'style.noFcColor', label: '无 log2FC 时', type: 'color' }, S.style.noFcColor)
    + TK.field({ key: 'style.nodeMin', label: '最小节点', type: 'range', min: 2, max: 12, step: 0.5 }, S.style.nodeMin)
    + TK.field({ key: 'style.nodeMax', label: '最大节点', type: 'range', min: 8, max: 34, step: 1 }, S.style.nodeMax)
    + TK.field({ key: 'style.edgeOpacity', label: '边透明度', type: 'range', min: 0.05, max: 1, step: 0.05 }, S.style.edgeOpacity)
    + TK.field({ key: 'style.edgeWidth', label: '边粗细', type: 'range', min: 0.2, max: 2.5, step: 0.1 }, S.style.edgeWidth)
    + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 18, step: 1 }, S.style.labelSize)
    + TK.field({ key: 'style.showLabel', label: '显示标签', type: 'switch' }, S.style.showLabel)
    + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
    + TK.field({ key: 'style.title', label: '标题', type: 'text' }, S.style.title)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>边从哪来</b>：STRING v12（https://string-db.org）REST 接口，取"输入集内部"的互作，'
    + '分数为 0–1000 的置信度（证据来自实验、数据库、共表达、文本挖掘等）。</p>'
    + '<p><b>节点</b>：大小按连接度（degree）平方根映射，避免枢纽把其他节点压成小点；'
    + '颜色按 log2FC 红上蓝下，未提供时单色。</p>'
    + '<p><b>别过度解读</b>：PPI 网络不是统计检验，边的多少取决于阈值和 STRING 的证据覆盖；'
    + '"某个蛋白连接度高"只说明它在库里被研究得多，不等于它在你的疾病里更重要。'
    + '枢纽蛋白要结合差异显著性与文献再下结论。</p>'
    + '<p><b>引用</b>：互作数据来自 STRING v12，请引 Szklarczyk D, et al. '
    + 'Nucleic Acids Res 2023, 51:D638–D646（PMID 36370105）。</p>'
    + '</div>');

  function parseText(text, includeFc) {
    const lines = String(text || '').replace(/^\ufeff/, '').split(/\r?\n/).filter((l) => l.trim());
    const out = [];
    let start = 0;
    if (lines.length && /^(id|protein|uniprot|gene|symbol|蛋白)/i.test(lines[0].split(/[\t,;]/)[0].trim())) start = 1;
    for (let i = start; i < lines.length; i++) {
      const c = lines[i].split(/[\t,;]/).map((s) => s.trim());
      const id = c[0];
      if (!id) continue;
      let fc = null;
      if (includeFc && c[1] !== '' && c[1] != null) {
        const v = Number(c[1]);
        if (isFinite(v)) fc = v;
      }
      out.push({ id, log2FC: fc });
    }
    return out;
  }

  function paint() {
    if (!S.res) return;
    ui.setPlot(PP.render(S.res, S.style));
    const m = S.res.meta;
    ui.setChips('<span class="chip ' + (m.fromCache ? '' : 'ok') + '">STRING ' + esc(m.taxon)
      + (m.fromCache ? ' · 缓存' : ' · 实时') + '</span>'
      + '<span class="chip">节点 <b>' + m.nNodes + '</b></span>'
      + '<span class="chip">边 <b>' + m.nEdges + '</b></span>'
      + '<span class="chip">孤立蛋白 <b>' + m.nIsolated + '</b></span>'
      + (m.hasLog2FC ? '<span class="chip">log2FC <b>' + m.log2FCRange[0] + ' ~ ' + m.log2FCRange[1] + '</b></span>' : ''));
    ui.setStatus('输入 ' + m.nUnique + ' 个 ID，映射成功 ' + m.nMapped + ' 个；'
      + '阈值 ' + m.minScore + '；' + (m.hasLog2FC ? '按 log2FC 着色' : '未提供 log2FC，单色'));

    const tbl = view.querySelector('#pp-table');
    if (tbl) {
      const rows = (S.res.nodes || []).slice(0, 30);
      tbl.innerHTML = '<table><thead><tr><th>基因</th><th>连接度</th><th>log2FC</th></tr></thead><tbody>'
        + rows.map((n) => '<tr><td>' + TK.esc(n.id) + '</td><td>' + n.degree + '</td><td>'
          + (n.log2FC == null ? '—' : n.log2FC.toFixed(2)) + '</td></tr>').join('')
        + '</tbody></table>';
    }
  }

  async function run() {
    const rows = S.rows.length ? S.rows : parseText(view.querySelector('#pp-text').value, S.params.includeFc);
    if (!rows.length) { Tools.toast('先粘贴或上传蛋白 ID 列表', true); return; }
    if (S.params.includeFc && !rows.some((r) => r.log2FC != null)) {
      Tools.toast('参数选了"包含 log2FC"，但第二列没有数值', true);
      return;
    }
    ui.setStatus('请求 STRING 中…（首次会比较慢，之后走缓存）');
    try {
      const res = await fetch('/api/ppi/network', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(Object.assign({ rows }, S.params)),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || ('HTTP ' + res.status));
      S.res = data;
      paint();
      if (data.meta.nIsolated) Tools.toast(data.meta.nIsolated + ' 个蛋白在阈值内没有互作（孤立节点）');
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      Tools.toast('取网络失败：' + err.message, true);
    }
  }

  ui.bind(S, (path) => { if (path.indexOf('params.') === 0 || path === 'style.layout' || path === 'style.hideIsolated') run(); else paint(); });

  view.querySelector('#pp-fc').addEventListener('change', (e) => { S.params.includeFc = e.target.checked; run(); });
  view.querySelector('#pp-species').addEventListener('change', (e) => { S.params.species = e.target.value; run(); });
  view.querySelector('#pp-idtype').addEventListener('change', (e) => { S.params.idType = e.target.value; run(); });
  view.querySelector('#pp-run').addEventListener('click', () => { S.rows = []; run(); });
  view.querySelector('#pp-demo').addEventListener('click', loadDemo);
  view.querySelector('#pp-ecsv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(PP.edgesCsv(S.res), 'PPI_edges_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#pp-ncsv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(PP.nodesCsv(S.res), 'PPI_nodes_' + Tools.stamp() + '.csv');
  });

  Tools.dropzone(view.querySelector('#pp-drop'), '.csv,.tsv,.txt,.xlsx', async (file) => {
    try {
      const rows = await XLSXRead(file);
      const lines = rows.filter((r) => r.length && r[0])
        .map((r) => (r[1] != null && r[1] !== '' ? r[0] + '\t' + r[1] : String(r[0])));
      view.querySelector('#pp-text').value = lines.join('\n');
      S.rows = [];
      run();
      Tools.toast('已载入 ' + lines.length + ' 个 ID');
    } catch (err) { Tools.toast('读取失败：' + err.message, true); }
  });

  ui.onExport(() => 'PPI_network_' + Tools.stamp());

  async function loadDemo() {
    try {
      const d = await (await fetch('/api/ppi/demo')).json();
      view.querySelector('#pp-text').value = (d.rows || []).map((r) => r.id).join('\n');
      S.rows = [];
      run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  (async function init() {
    try {
      S.info = await (await fetch('/api/ppi/info')).json();
      const sel = view.querySelector('#pp-species');
      if (sel && S.info.species) {
        sel.innerHTML = S.info.species.map((s) => '<option value="' + s.key + '"'
          + (s.key === S.params.species ? ' selected' : '') + '>' + TK.esc(s.label) + '</option>').join('');
      }
      await loadDemo();
    } catch (err) {
      console.error(err);
      ui.setStatus('后端未连接，取不到 /api/ppi/info');
    }
  })();
};
