/* 基因突变棒棒糖图（页面版）：MAF → 选基因 → 结构条 + 棒棒糖
 *
 * MAF 的解析与绘图全在前端（数据不出本地）；只有结构域注释走后端
 * /api/lollipop/domains（UniProt，带缓存），拿不到就降级为全长条。
 */
Pages.tool_lollipop = function (view, it) {
  const S = {
    grouped: null, gene: '', domain: null, data: null, nRows: 0,
    params: { keepOther: false },
    style: Object.assign({}, LP.DEFAULT_STYLE, { title: '', width: 760, height: 560, classColors: Object.assign({}, LP.CLASS_COLORS) }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '一个基因一张图：棒高=突变数，点色=突变类型，底部是蛋白结构域',
  });

  ui.pane('数据',
    '<div class="tk-drop" id="lp-drop">拖入 MAF 文件（.maf / .txt / .csv，Tab 分隔）</div>'
    + '<textarea class="tk-input tk-area" id="lp-text" spellcheck="false" style="height:120px" '
    + 'placeholder="把 MAF 表头与数据粘贴到这里（Tab 分隔，至少含 Hugo_Symbol / Start_Position / '
    + 'Variant_Classification / HGVSp_Short）"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="lp-run">解析 MAF</button>'
    + '<button class="btn sm" id="lp-demo">示例数据</button>'
    + '<button class="btn sm" id="lp-csv">导出位点表</button></div>'
    + '<div class="tk-field"><label>选择基因</label><select class="tk-input" id="lp-gene"></select></div>'
    + '<div class="tk-table" id="lp-table"></div>');

  ui.pane('参数',
    TK.field({ key: 'style.dotSize', label: '圆点大小', type: 'range', min: 1.5, max: 6, step: 0.1 }, S.style.dotSize)
    + TK.field({ key: 'style.lineWidth', label: '竖线粗细', type: 'range', min: 0.4, max: 2.5, step: 0.1 }, S.style.lineWidth)
    + TK.field({ key: 'style.showDomain', label: '显示结构条', type: 'switch' }, S.style.showDomain)
    + TK.field({ key: 'style.domainH', label: '结构条高度', type: 'range', min: 8, max: 30, step: 1 }, S.style.domainH)
    + TK.field({ key: 'style.xLabel', label: 'X 轴标题', type: 'text' }, S.style.xLabel)
    + TK.field({ key: 'style.yLabel', label: 'Y 轴标题', type: 'text' }, S.style.yLabel)
    + '<div class="tk-note">默认丢掉 Silent / Intron / UTR 这些非编码效应突变——'
    + '它们不改变氨基酸，画上去只会把棒棒糖挤成一片。需要全量请在样式页打开"保留 Other 类"。</div>');

  ui.pane('样式',
    '<div class="tk-grid2">'
    + TK.field({ key: 'style.classColors.Missense', label: 'Missense', type: 'color' }, LP.CLASS_COLORS.Missense)
    + TK.field({ key: 'style.classColors.Truncating', label: 'Truncating', type: 'color' }, LP.CLASS_COLORS.Truncating)
    + '</div>'
    + TK.field({ key: 'style.classColors.Inframe', label: 'Inframe', type: 'color' }, LP.CLASS_COLORS.Inframe)
    + TK.field({ key: 'style.axisSize', label: '坐标字号', type: 'range', min: 7, max: 18, step: 1 }, S.style.axisSize)
    + TK.field({ key: 'style.domainFontSize', label: '结构域名号', type: 'range', min: 5, max: 12, step: 0.5 }, S.style.domainFontSize)
    + TK.field({ key: 'style.labelSize', label: '图例字号', type: 'range', min: 7, max: 14, step: 0.5 }, S.style.labelSize)
    + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
    + TK.field({ key: 'style.gridY', label: '横向网格', type: 'switch' }, S.style.gridY)
    + TK.field({ key: 'style.background', label: '背景色', type: 'color' }, S.style.background)
    + TK.field({ key: 'style.title', label: '标题', type: 'text' }, S.style.title)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 460 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>怎么读</b>：每根竖线是一个突变位点，高度=该位点的突变例数；线上的圆点按突变类型分层，'
    + '同一位点既有 Missense 又有 Truncating 时高度是两者之和（2+7=9）。底部灰色条是蛋白全长，'
    + '彩色块是结构域。</p>'
    + '<p><b>分类口径</b>：Missense_Mutation → Missense；Nonsense / Frame_Shift_* / Splice_Site → Truncating；'
    + 'In_Frame_Del/Ins → Inframe。Silent、Intron、UTR 默认丢弃。</p>'
    + '<p><b>结构域从哪来</b>：按基因名查 UniProt（reviewed 条目），取 DOMAIN；没有 DOMAIN 时退到 REGION，'
    + '并滤掉"相互作用/无序区"这类注释。与 g3viz 用的 Pfam 短名（Pkinase 等）位置基本一致、命名不同。</p>'
    + '<p><b>注意</b>：位置取自 HGVSp_Short（如 p.E11K → 11）；HGVSp_Short 为空的记录会被跳过，'
    + '面板会提示跳过了多少条。</p>'
    + '<p><b>引用</b>：结构域位置来自 UniProt；棒棒糖图的实现可参考 R 包 g3viz。</p>'
    + '</div>');

  function paint() {
    if (!S.data) return;
    ui.setPlot(LP.render(S.data, S.domain, S.style));
    const d = S.data;
    const dom = S.domain || {};
    ui.setChips('<span class="chip">' + TK.esc(d.gene) + '</span>'
      + '<span class="chip">突变 <b>' + d.nMut + '</b></span>'
      + '<span class="chip">位点 <b>' + d.sites.length + '</b></span>'
      + (dom.length ? '<span class="chip">蛋白 <b>' + dom.length + ' aa</b></span>' : '')
      + (dom.accession ? '<span class="chip">' + TK.esc(dom.accession) + (dom.fromCache ? ' · 缓存' : '') + '</span>' : ''));
    ui.setStatus((dom.name || d.gene) + '；结构域来源 UniProt'
      + ((dom.domains || []).length ? '（' + dom.domains.length + ' 段）' : '（无注释，降级为全长条）'));

    const tbl = view.querySelector('#lp-table');
    if (tbl) {
      tbl.innerHTML = '<table><thead><tr><th>位点</th><th>合计</th><th>Missense</th><th>Truncating</th><th>Inframe</th></tr></thead><tbody>'
        + d.sites.slice().sort((a, b) => b.total - a.total).slice(0, 25).map((s) =>
          '<tr><td>p.' + s.pos + '</td><td>' + s.total + '</td><td>' + s.counts.Missense
          + '</td><td>' + s.counts.Truncating + '</td><td>' + s.counts.Inframe + '</td></tr>').join('')
        + '</tbody></table>';
    }
  }

  async function loadGene(gene) {
    S.gene = gene;
    S.domain = null;
    S.data = LP.pickGene(S.grouped, gene);
    paint();
    try {
      const r = await fetch('/api/lollipop/domains?gene=' + encodeURIComponent(gene));
      const d = await r.json();
      if (!r.ok) throw new Error(d.detail || ('HTTP ' + r.status));
      S.domain = d;
      paint();
    } catch (err) {
      S.domain = null;
      paint();
      Tools.toast('结构域取不到：' + err.message, true);
    }
  }

  function parseAndDraw() {
    const text = view.querySelector('#lp-text').value;
    if (!text.trim()) { Tools.toast('先上传或粘贴 MAF', true); return; }
    let rows;
    try {
      rows = LP.parseMaf(text);
    } catch (err) {
      Tools.toast('MAF 解析失败：' + err.message, true);
      return;
    }
    S.nRows = rows.length;
    S.grouped = LP.groupByGene(rows, S.params);
    const genes = S.grouped.genes;
    if (!genes.length) {
      Tools.toast('没有可用突变：检查 HGVSp_Short 是否为空、Variant_Classification 是否全是 Silent', true);
      return;
    }
    const sel = view.querySelector('#lp-gene');
    sel.innerHTML = genes.map((g) => '<option value="' + TK.esc(g.gene) + '">'
      + TK.esc(g.gene) + '（' + g.n + ' 个突变 / ' + g.nSites + ' 个位点）</option>').join('');
    if (S.grouped.skipped) Tools.toast('跳过 ' + S.grouped.skipped + ' 条（Silent/无 HGVSp 位置）');
    loadGene(genes[0].gene);
  }

  ui.bind(S, () => paint());
  view.querySelector('#lp-gene').addEventListener('change', (e) => loadGene(e.target.value));
  view.querySelector('#lp-run').addEventListener('click', parseAndDraw);
  view.querySelector('#lp-demo').addEventListener('click', loadDemo);
  view.querySelector('#lp-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(LP.toCsv(S.data), 'lollipop_' + S.data.gene + '_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#lp-text').addEventListener('input', () => {
    clearTimeout(view._lpT);
    view._lpT = setTimeout(parseAndDraw, 900);
  });
  Tools.dropzone(view.querySelector('#lp-drop'), '.maf,.csv,.tsv,.txt,.xlsx', async (file) => {
    try {
      const text = /\.(xlsx|xls)$/i.test(file.name)
        ? (await XLSXRead(file)).map((r) => r.join('\t')).join('\n')
        : await file.text();
      view.querySelector('#lp-text').value = text;
      parseAndDraw();
      Tools.toast('已载入 ' + file.name);
    } catch (err) { Tools.toast('读取失败：' + err.message, true); }
  });

  ui.onExport(() => 'lollipop_' + (S.gene || 'gene') + '_' + Tools.stamp());

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/lollipop/demo.maf', { cache: 'no-store' })).text();
      view.querySelector('#lp-text').value = txt;
      parseAndDraw();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  loadDemo();
};
