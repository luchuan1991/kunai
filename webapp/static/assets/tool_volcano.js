/* 火山图工具（页面版）：外壳用 TK，算法用 volcano_core.js 的 VC，导出用 VExport */

Pages.tool_volcano = function (view, it) {
  const S = {
    rows: [],
    name: 'volcano',
    params: Object.assign({}, VC.DEFAULT_PARAMS),
    style: Object.assign({}, VC.DEFAULT_STYLE, { title: '', width: 760, height: 560 }),
    res: null,
  };
  const ui = TK.shell(view, { title: it.name, sub: '差异结果表：名称、log2FC、p/q、VIP、标签开关' });

  /* ---------- 页签 ---------- */
  ui.pane('数据',
    '<div class="tk-drop" id="tk-drop">拖 CSV / TSV / XLSX 到这里，或点击选择<div class="tk-hint">列顺序：name, log2FC, pvalue, VIP, label</div></div>'
    + '<textarea class="tk-input tk-area" id="tk-text" spellcheck="false" placeholder="name,log2FC,pvalue,VIP,label&#10;meta1,-1.44,0.00000116,2.00,0"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="tk-apply">应用文本</button>'
    + '<button class="btn sm" id="tk-demo">示例数据</button>'
    + '<button class="btn sm" id="tk-tpl">下载模板</button>'
    + '<button class="btn sm" id="tk-csv">导出当前数据</button></div>'
    + '<div class="tk-table" id="tk-preview"></div>'
    + '<div class="tk-hint">表格只预览前 30 行；全部数据参与绘图。第 5 列填 1 表示显示该点标签。</div>');

  ui.pane('参数',
    TK.field({ key: 'params.p', label: '检验阈值', type: 'number', num: true, step: '0.001', min: 0, max: 1 }, S.params.p)
    + TK.field({ key: 'params.lfc', label: 'log2FC 阈值', type: 'number', num: true, step: '0.1' }, S.params.lfc)
    + TK.field({ key: 'params.vip', label: 'VIP 阈值', type: 'number', num: true, step: '0.1' }, S.params.vip)
    + '<div class="tk-note">三条阈值<b>同时</b>满足才算显著。第 3 列若是原始 p 值，2000 个代谢物按 p&lt;0.05 会有约 100 个假阳性，'
    + '投稿前建议换成 BH 校正后的 q。</div>'
    + '<div class="tk-sec" id="tk-sum"></div>');

  ui.pane('样式',
    '<div class="tk-grid2">'
    + TK.field({ key: 'style.colorDown', label: '下调', type: 'color' }, S.style.colorDown)
    + TK.field({ key: 'style.colorNs', label: '不显著', type: 'color' }, S.style.colorNs)
    + TK.field({ key: 'style.colorUp', label: '上调', type: 'color' }, S.style.colorUp)
    + '</div>'
    + TK.field({ key: 'style.showLabels', label: '显示标签', type: 'switch' }, S.style.showLabels)
    + TK.field({
      key: 'style.labelMode', label: '标签方式', type: 'select',
      options: [{ v: 'specified', t: '按第 5 列' }, { v: 'top', t: '每侧 top N' }],
    }, S.style.labelMode)
    + TK.field({ key: 'style.topN', label: '每侧 top N', type: 'number', num: true, min: 1, max: 30 }, S.style.topN)
    + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 7, max: 20, step: 1 }, S.style.labelSize)
    + TK.field({ key: 'style.pointAlpha', label: '点透明度', type: 'range', min: 0.2, max: 1, step: 0.05 }, S.style.pointAlpha)
    + TK.field({ key: 'style.showBg', label: '左右背景分区', type: 'switch' }, S.style.showBg)
    + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
    + TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空不显示' }, S.style.title)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>怎么读</b>：横轴 log2FC（越靠两侧效应越大），纵轴 −log10(p)（越高越显著），点大小按 VIP。'
    + '阈值虚线之外、且 VIP 达标的点才算差异特征。</p>'
    + '<p><b>输入</b>：首行表头，列顺序 name / log2FC / pvalue / VIP / label。第 3 列必须是数值，'
    + '出现 <code>-</code>、<code>NA</code> 的行会被跳过并在摘要里计数；p ≤ 0 的行按无效处理。</p>'
    + '<p><b>VIP 的边界</b>：VIP &gt; 1 只是 OPLS-DA 里的经验界值，不是统计检验。只有 VIP 高、p 不显著的变量，'
    + '不要写成差异代谢物。</p>'
    + '<p><b>导出</b>：SVG 是矢量；PNG/PDF/TIFF 按 2× 栅格化（画布 900×560 → 1800×1120）。</p>'
    + '</div>');

  /* ---------- 行为 ---------- */
  function paint() {
    const res = VC.render(S.rows, S.style, S.params);
    S.res = res;
    ui.setPlot(res.svg);
    const st = res.stats;
    ui.setChips('<span class="chip">特征 <b>' + st.n + '</b></span>'
      + '<span class="chip err">上调 <b>' + st.up + '</b></span>'
      + '<span class="chip ok">下调 <b>' + st.down + '</b></span>'
      + '<span class="chip">不显著 <b>' + st.ns + '</b></span>'
      + (st.labeled ? '<span class="chip">标签 <b>' + (st.labeledPlaced || st.labeled) + '/' + st.labeled + '</b></span>' : '')
      + (st.skipped ? '<span class="chip warn">跳过 <b>' + st.skipped + '</b></span>' : ''));
    ui.setStatus('阈值 p ≤ ' + S.params.p + '，|log2FC| ≥ ' + S.params.lfc + '，VIP ≥ ' + S.params.vip);
    const sum = view.querySelector('#tk-sum');
    if (sum) {
      sum.innerHTML = '<b>当前结果</b><div class="tk-kv">显著上调 ' + st.up + ' 个，下调 ' + st.down
        + ' 个，不显著 ' + st.ns + ' 个' + (st.skipped ? '；' + st.skipped + ' 行因 p≤0 或非数值被跳过' : '') + '。</div>';
    }
    preview();
  }

  function preview() {
    const host = view.querySelector('#tk-preview');
    if (!host || !S.rows.length) return;
    const rows = S.rows.slice(0, 30);
    host.innerHTML = '<table><thead><tr><th>名称</th><th>log2FC</th><th>p</th><th>VIP</th><th>标签</th></tr></thead><tbody>'
      + rows.map((r) => '<tr><td>' + TK.esc(r.name) + '</td><td>' + r.lfc + '</td><td>' + r.p + '</td><td>'
        + r.vip + '</td><td>' + (r.label === 1 || r.label === '1' ? '1' : '0') + '</td></tr>').join('')
      + '</tbody></table>';
  }

  function loadText(text, name) {
    const t = VC.parseTable(text);
    if (!t.rows.length) { Tools.toast('没有解析到数据', true); return; }
    S.rows = t.rows;
    S.name = (name || 'volcano').replace(/\.[^.]+$/, '');
    paint();
    Tools.toast('已载入 ' + S.rows.length + ' 行');
  }

  ui.bind(S, () => paint());

  view.querySelector('#tk-apply').addEventListener('click', () => loadText(view.querySelector('#tk-text').value, 'pasted'));
  view.querySelector('#tk-demo').addEventListener('click', () => {
    S.rows = VC.demo(300); S.name = 'demo'; paint();
    view.querySelector('#tk-text').value = S.rows.slice(0, 12)
      .map((r) => [r.name, r.lfc, r.p, r.vip, r.label].join(',')).join('\n');
    Tools.toast('已载入 300 条模拟数据');
  });
  view.querySelector('#tk-tpl').addEventListener('click', () => {
    Tools.download('\ufeffname,log2FC,pvalue,VIP,label\nmeta1,-1.4435,0.00000116,2.0029,0\nmeta2,2.3016,0.00000235,0.2027,1\n',
      'volcano_template.csv');
  });
  view.querySelector('#tk-csv').addEventListener('click', () => {
    if (!S.rows.length) { Tools.toast('没有数据', true); return; }
    Tools.download(VC.toCsv(S.rows), 'volcano_' + Tools.stamp() + '.csv');
  });
  Tools.dropzone(view.querySelector('#tk-drop'), '.csv,.tsv,.txt,.xlsx', async (file) => {
    try {
      if (/\.xlsx$/i.test(file.name)) {
        const rows = await XLSXRead(file);
        loadText(rows.map((r) => r.join(',')).join('\n'), file.name);
      } else {
        loadText(await file.text(), file.name);
      }
    } catch (err) { Tools.toast('读取失败：' + err.message, true); }
  });

  ui.onExport(() => 'volcano_' + Tools.stamp());

  /* 默认数据：优先用工具目录里的 huoshan.csv，取不到就退回模拟数据 */
  fetch('/static/tools/volcano/huoshan.csv', { cache: 'no-store' })
    .then((r) => (r.ok ? r.text() : Promise.reject(new Error('HTTP ' + r.status))))
    .then((t) => {
      const parsed = VC.parseTable(t);
      if (parsed.rows.length) { S.rows = parsed.rows; S.name = 'huoshan'; }
      paint();
    })
    .catch(() => { S.rows = VC.demo(300); paint(); });

  /* 最近上传：工具页存下的数据集直接灌进「数据一」，走同一条解析与出图路径 */
  (function mountRecent() {
    const host = view.querySelector('#tk-drop');
    if (!host) return;
    host.insertAdjacentHTML('beforebegin',
      '<div class="tk-field"><label for="tk-recent">最近上传</label>'
      + '<select id="tk-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>');
    Tools.bindRecent(view.querySelector('#tk-recent'), (rows, name, text) => {
      Tools.injectFile(host, new File([text], name, { type: 'text/csv' }));
    });
  })();
};