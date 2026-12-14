/* 医案数据挖掘：基本统计 / 剂量 / 关联规则 / 社团网络 / 聚类。
 *
 * 六个分析模块都在本机跑：统计 / 剂量 / 关联规则 / 社团网络 / 聚类 / 贝叶斯 / SVM / 方剂树。
 * 输入是一行一案的医案表（药物列用顿号或逗号分隔），也可从本地病案库直接载入。
 *
 * 八个页签共用一个数据源文本框：一行一个医案，药物列用顿号或逗号分隔，
 * 剂量可以直接写在药名后面（黄芪15g），也可以单列——但单列只在整行一味药时才认。
 */
Pages.consilia = function (view) {
  setTitle('医案数据挖掘', '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / 医案挖掘', 'tools');

  const S = { tab: 'stats', res: null, busy: false, man: null };

  const TABS = [
    ['stats', '基本统计', '频次 / 占比 / 性味归经'],
    ['dose', '剂量分析', '分布与常用量'],
    ['rules', '关联规则', 'Support / Confidence / Lift'],
    ['net', '社团与网络', '共现网络 / 模块度'],
    ['clu', '聚类分析', 'Jaccard 层次聚类'],
    ['bayes', '贝叶斯', '证候 → 中药条件概率'],
    ['svm', '多维分析', 'SVM 分类与特征权重'],
    ['tree', '方剂树', '基础方与加减方'],
  ];

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px">'
    + '    <div class="row" style="gap:8px"><b style="font-size:17px">医案数据挖掘</b>'
    + '      <span class="badge" style="background:#EAF1FF;color:#2F80ED">本地计算</span></div>'
    + '    <button class="btn sm ghost" id="cs-back">← 返回分析工具</button>'
    + '  </div>'
    + '  <div class="sub" style="margin-top:10px;line-height:1.8">'
    + '    一行一个医案，药物列用顿号 / 逗号分隔；剂量写在药名后面（黄芪15g）会自动识别。'
    + '列名里带「药物 / 中药 / 处方 / 方药」的列会被当药物列，'
    + '带「疾病 / 诊断」「证候 / 证型」的列会一起统计。'
    + '  </div>'
    + '  <div class="cs-tabs">' + TABS.map((t) => '<button class="cs-tab'
      + (t[0] === 'stats' ? ' on' : '') + '" data-t="' + t[0] + '"><b>' + t[1]
      + '</b><small>' + t[2] + '</small></button>').join('') + '</div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>从本地病案库载入</b><span class="sub" id="cs-lib">—</span></div>'
    + '  <div class="row" style="gap:8px;margin-top:8px;flex-wrap:wrap">'
    + '    <input id="cs-q-syn" class="dz-input" style="max-width:170px;height:34px" placeholder="证候，如 气虚血瘀">'
    + '    <input id="cs-q-herb" class="dz-input" style="max-width:150px;height:34px" placeholder="含某味药，如 黄芪">'
    + '    <input id="cs-q-min" class="cs-num" value="4" title="最少药味数">'
    + '    <button class="btn sm ghost" id="cs-load">载入并开始分析</button>'
    + '    <span class="sub" id="cs-load-msg"></span>'
    + '  </div>'
    + '</div>'
    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>医案表</b><span class="sub" id="cs-count">未读入</span></div>'
    + '  <textarea id="cs-csv" class="am-ta" spellcheck="false" style="min-height:140px"'
    + '    placeholder="疾病,证候,药物&#10;消渴,气阴两虚,黄芪15g、山药10g、生地黄12g&#10;胸痹,气虚血瘀,丹参15g、黄芪15g、川芎10g"></textarea>'
    + '  <div class="row" style="gap:10px;margin-top:8px;flex-wrap:wrap">'
    + '    <input id="cs-col" class="dz-input" style="max-width:200px;height:34px"'
    + '      placeholder="药物列名（可留空自动识别）">'
    + '    <div id="cs-params" class="row" style="gap:8px"></div>'
    + '    <div style="flex:1"></div>'
    + '    <button class="btn sm ghost" id="cs-report">生成报告</button>'
    + '    <button class="btn" id="cs-go">开始分析</button>'
    + '  </div>'
    + '</div>'
    + '<div id="cs-result"></div>';

  $('#cs-back').onclick = () => { location.hash = '#/market?sec=analysis'; };
  view.querySelectorAll('.cs-tab').forEach((b) => {
    b.onclick = () => {
      S.tab = b.dataset.t;
      view.querySelectorAll('.cs-tab').forEach((x) => x.classList.toggle('on', x === b));
      paintParams();
      $('#cs-result').innerHTML = '';
    };
  });

  const paintParams = () => {
    const host = $('#cs-params');
    const p = {
      stats: '',
      dose: '',
      rules: '<span class="sub">最小支持度</span><input id="cs-sup" class="cs-num" value="0.1">'
        + '<span class="sub">最小置信度</span><input id="cs-conf" class="cs-num" value="0.5">'
        + '<span class="sub">最小提升度</span><input id="cs-lift" class="cs-num" value="1.0">',
      net: '<span class="sub">共现阈值</span><input id="cs-edge" class="cs-num" value="2">',
      clu: '<span class="sub">分几类</span><input id="cs-k" class="cs-num" value="5">'
        + '<span class="sub">最低频次</span><input id="cs-min" class="cs-num" value="3">',
      bayes: '<span class="sub">每类前</span><input id="cs-top" class="cs-num" value="8">'
        + '<span class="sub">味药</span>',
      svm: '<span class="sub">每类最少</span><input id="cs-minclass" class="cs-num" value="4">'
        + '<span class="sub">例</span>',
      tree: '<span class="sub">药组最少出现</span><input id="cs-minedge" class="cs-num" value="2">'
        + '<span class="sub">次</span>',
    }[S.tab] || '';
    host.innerHTML = p;
  };

  const post = (path, extra) => api(path, {
    method: 'POST',
    body: JSON.stringify(Object.assign({
      csv: $('#cs-csv').value,
      drug_col: ($('#cs-col').value || '').trim(),
    }, extra || {})),
  });

  const num = (id, dflt) => {
    const el = $('#' + id);
    const v = el ? parseFloat(el.value) : NaN;
    return Number.isFinite(v) ? v : dflt;
  };

  const bar = (list, total, max) => list.map((x) => '<div class="cs-bar">'
    + '<span>' + esc(x.name) + '</span>'
    + '<i style="width:' + Math.max(2, Math.round((x.n / (max || x.n)) * 100)) + '%"></i>'
    + '<small>' + x.n + (x.pct !== undefined ? ' · ' + x.pct + '%' : '') + '</small></div>').join('');

  /* ---------------------------------------------------------- 渲染 */

  const paintStats = (r) => {
    const max = r.drugs.length ? r.drugs[0].n : 1;
    const facet = (title, list) => list.length
      ? '<div class="cs-facet"><b>' + title + '</b><div class="cs-chips">'
        + list.map((x) => '<span>' + esc(x.name) + '<i>' + x.pct + '%</i></span>').join('')
        + '</div></div>' : '';
    $('#cs-result').innerHTML = '<div class="card tight" style="margin-top:4px">'
      + '<div class="cs-kpi">'
      + [['医案数', r.n_cases], ['药味数', r.n_unique], ['平均每案', r.avg_per_case],
        ['中位数', r.median_per_case], ['中药库覆盖', r.covered]]
        .map((x) => '<div class="cs-k"><b>' + x[1] + '</b><span>' + x[0] + '</span></div>').join('')
      + '</div>'
      + '<div class="cs-cols"><div><div class="cs-h">药物频次（前 ' + r.drugs.length + '）</div>'
      + bar(r.drugs, r.n_cases, max) + '</div>'
      + '<div>' + facet('药性分布', r.nature) + facet('药味分布', r.flavor)
      + facet('归经分布', r.meridian) + '</div></div>'
      + (r.diseases.length ? '<div class="cs-h" style="margin-top:12px">疾病分布</div>'
        + bar(r.diseases, r.n_cases, r.diseases[0].n) : '')
      + (r.syndromes.length ? '<div class="cs-h" style="margin-top:12px">证候分布</div>'
        + bar(r.syndromes, r.n_cases, r.syndromes[0].n) : '')
      + '<div class="am-src">性味归经来自平台本地中药库（275 味）；库里没有的药不计入这三项。'
      + '占比的分母是医案数，同一医案里重复出现的药按一次计。</div></div>';
  };

  const paintDose = (r) => {
    if (!r.rows.length) {
      $('#cs-result').innerHTML = '<div class="card tight" style="margin-top:4px">'
        + '<div class="am-warn">没有识别到剂量。把「黄芪15g」这样写在药物列里，或整行只有一味药时单列剂量。</div></div>';
      return;
    }
    $('#cs-result').innerHTML = '<div class="card tight" style="margin-top:4px">'
      + '<div class="cs-h">剂量分布（' + r.n_drugs + ' 味有剂量记录）</div>'
      + '<div class="am-wrap" style="max-height:56vh"><table class="am-tab-tbl"><thead><tr>'
      + '<th><b>药物</b></th><th><b>例数</b></th><th><b>均值</b><small>g</small></th>'
      + '<th><b>中位数</b></th><th><b>最小</b></th><th><b>最大</b></th>'
      + '<th><b>常见剂量</b></th></tr></thead><tbody>'
      + r.rows.map((x) => '<tr><td class="am-sticky"><b>' + esc(x.name) + '</b></td>'
        + '<td>' + x.n + '</td><td><b>' + x.mean + '</b></td><td>' + x.median + '</td>'
        + '<td>' + x.min + '</td><td>' + x.max + '</td>'
        + '<td style="color:#475569">' + esc(x.common) + '</td></tr>').join('')
      + '</tbody></table></div>'
      + '<div class="am-src">剂量单位统一折算为克（mg 已 ÷1000）；「钱 / 两」按原数字记录，未做市制换算。</div></div>';
  };

  const paintRules = (r) => {
    $('#cs-result').innerHTML = '<div class="card tight" style="margin-top:4px">'
      + '<div class="row spread"><b>关联规则 <span class="sub">' + r.n_rules + ' 条 · '
      + r.n_cases + ' 例（阈值取左侧参数）</span></b></div>'
      + '<div class="am-wrap" style="max-height:56vh"><table class="am-tab-tbl"><thead><tr>'
      + '<th><b>前项</b></th><th><b>后项</b></th><th><b>支持度</b><small>%</small></th>'
      + '<th><b>置信度</b><small>%</small></th><th><b>提升度</b><small>lift</small></th>'
      + '<th><b>χ²</b></th><th><b>p</b></th><th><b>FDR</b></th><th><b>PMI</b></th>'
      + '</tr></thead><tbody>'
      + r.rows.map((x) => '<tr><td class="am-sticky">' + esc(x.a) + '</td>'
        + '<td style="color:#2F80ED">' + esc(x.b) + '</td>'
        + '<td>' + x.support + '</td><td><b>' + x.confidence + '</b></td>'
        + '<td style="color:' + (x.lift >= 1 ? '#2E7D32' : '#C0392B') + '"><b>' + x.lift + '</b></td>'
        + '<td>' + x.chi2 + '</td><td>' + x.p + '</td><td>' + x.fdr + '</td>'
        + '<td>' + (x.pmi === null ? '—' : x.pmi) + '</td></tr>').join('')
      + '</tbody></table></div>'
      + '<div class="am-src">Support = P(A∪B)；Confidence = P(A∪B)/P(A)；Lift = P(B|A)/P(B)，'
      + '大于 1 为正相关。χ² 为四格表独立性检验（df=1），FDR 用 BH 校正。'
      + 'PMI 以 2 为底，单位 bit。</div></div>';
  };

  const paintNet = (r) => {
    $('#cs-result').innerHTML = '<div class="card tight" style="margin-top:4px">'
      + '<div class="cs-kpi">'
      + [['节点', r.n_nodes], ['边', r.n_edges], ['社团', r.n_communities],
        ['密度', r.density], ['平均聚类系数', r.avg_clustering]]
        .map((x) => '<div class="cs-k"><b>' + x[1] + '</b><span>' + x[0] + '</span></div>').join('')
      + '</div>'
      + '<div class="pp-fig"><div class="pp-fig-h">共现网络：节点大小随 degree，颜色为社团</div>'
      + '<img src="' + esc(r.figure) + '" alt="consilia network"></div>'
      + '<div class="cs-h">社团（' + r.n_communities + ' 个）</div>'
      + '<div class="cs-comm">' + r.communities.map((c) => '<div class="cs-cm">'
        + '<b>群 ' + (c.id + 1) + ' · ' + c.size + ' 味</b>'
        + '<span>' + esc(c.members.join('、')) + (c.size > c.members.length ? ' …' : '') + '</span>'
        + '</div>').join('') + '</div>'
      + '<div class="cs-h" style="margin-top:12px">节点指标（按 degree 排序，前 ' + r.nodes.length + '）</div>'
      + '<div class="am-wrap" style="max-height:40vh"><table class="am-tab-tbl"><thead><tr>'
      + '<th><b>药物</b></th><th><b>degree</b></th><th><b>加权度</b></th>'
      + '<th><b>betweenness</b></th><th><b>聚类系数</b></th><th><b>社团</b></th>'
      + '</tr></thead><tbody>' + r.nodes.map((n) => '<tr>'
        + '<td class="am-sticky"><b>' + esc(n.id) + '</b></td><td>' + n.degree + '</td>'
        + '<td>' + n.weighted + '</td><td>' + n.betweenness + '</td>'
        + '<td>' + n.clustering + '</td><td>' + (n.community + 1) + '</td></tr>').join('')
      + '</tbody></table></div>'
      + '<div class="am-src">社团用贪心模块度划分（对应原平台的边介数分割，目标一致：把联系紧密的药分成群）。'
      + 'betweenness 为归一化介数中心性。</div></div>';
  };

  const paintCluster = (r) => {
    $('#cs-result').innerHTML = '<div class="card tight" style="margin-top:4px">'
      + '<div class="row spread"><b>药物聚类 <span class="sub">' + r.n_used
      + ' 味参与 · 分成 ' + r.k + ' 类</span></b></div>'
      + '<div class="cs-comm">' + r.rows.map((c) => '<div class="cs-cm">'
        + '<b>类 ' + c.id + ' · ' + c.size + ' 味 <i style="font-style:normal;color:#a9b2bf">'
        + '类内平均距离 ' + c.avg_distance + '</i></b>'
        + '<span>' + esc(c.members.join('、')) + '</span></div>').join('') + '</div>'
      + '<div class="am-src">' + esc(r.note) + '</div></div>';
  };

  const paintBayes = (r, top) => {
    $('#cs-result').innerHTML = '<div class="card tight" style="margin-top:4px">'
      + '<div class="row spread"><b>贝叶斯：P(药 | ' + esc(r.label) + ') <span class="sub">'
      + r.n_classes + ' 个类别 · ' + r.n_cases + ' 例</span></b></div>'
      + '<div class="cs-cols" style="grid-template-columns:repeat(auto-fill,minmax(280px,1fr))">'
      + r.rows.map((c) => '<div class="cs-cm" style="background:#fff">'
        + '<b>' + esc(c.cls) + ' · ' + c.n + ' 例（先验 ' + c.prior + '%）</b>'
        + c.items.slice(0, top).map((it) => '<div class="cs-bar" style="grid-template-columns:76px 1fr 96px">'
          + '<span>' + esc(it.herb) + '</span>'
          + '<i style="width:' + Math.max(3, Math.min(100, it.p)) + '%"></i>'
          + '<small>' + it.p + '% ×' + it.lift + '</small></div>').join('')
        + '</div>').join('')
      + '</div>'
      + '<div class="am-src">' + esc(r.note) + '</div></div>';
  };

  const paintSvm = (r) => {
    const head = '<tr><th><b>真实 \\ 预测</b></th>' + r.classes.map((c) => '<th>' + esc(c) + '</th>').join('')
      + '</tr>';
    const body = r.confusion.map((row, i) => '<tr><td class="am-sticky"><b>' + esc(r.classes[i])
      + '</b></td>' + row.map((v, j) => '<td style="' + (i === j
        ? 'color:#2E7D32;font-weight:600' : (v ? 'color:#C0392B' : 'color:#c2c9d4')) + '">'
        + v + '</td>').join('') + '</tr>').join('');
    $('#cs-result').innerHTML = '<div class="card tight" style="margin-top:4px">'
      + '<div class="cs-kpi" style="grid-template-columns:repeat(4,1fr)">'
      + [['准确率', r.accuracy + '%'], ['样本', r.n], ['特征（药味）', r.n_features],
        ['类别', r.classes.length]]
        .map((x) => '<div class="cs-k"><b>' + x[1] + '</b><span>' + x[0] + '</span></div>').join('')
      + '</div>'
      + '<div class="cs-h">混淆矩阵（训练 ' + r.n_train + ' / 测试 ' + r.n_test + '）</div>'
      + '<div class="am-wrap"><table class="am-tab-tbl"><thead>' + head + '</thead><tbody>'
      + body + '</tbody></table></div>'
      + '<div class="cs-h" style="margin-top:14px">特征权重（正值支持判为该类）</div>'
      + r.weights.map((w) => '<div class="cs-cm" style="background:#fff">'
        + '<b>' + esc(w.cls) + '</b><span>支持：'
        + w.positive.map((x) => esc(x.gene) + ' ' + x.w).join('、')
        + '<br>反对：' + w.negative.map((x) => esc(x.gene) + ' ' + x.w).join('、') + '</span></div>').join('')
      + '<div class="am-src">' + esc(r.note) + '</div></div>';
  };

  const paintTree = (r) => {
    $('#cs-result').innerHTML = '<div class="card tight" style="margin-top:4px">'
      + '<div class="row spread"><b>方剂树 <span class="sub">' + r.tree.length
      + ' 个基础方 · ' + r.n_cases + ' 例</span></b></div>'
      + r.tree.map((b) => '<div class="cs-cm" style="background:#fff;margin-top:8px">'
        + '<b>基础方（' + b.n_cases + ' 例，' + b.support + '%）：' + esc(b.base.join('、')) + '</b>'
        + '<div class="cs-tree">' + b.variants.map((v) => '<div class="cs-leaf">'
          + '<span>' + esc(v.herbs.join('、')) + '</span>'
          + '<i>' + (v.added.length ? '加 ' + esc(v.added.join('、')) : '原方')
          + (v.syndrome ? ' · ' + esc(v.syndrome) : '') + '</i></div>').join('') + '</div>'
        + (b.n_variants > b.variants.length
          ? '<div class="sub">只列前 ' + b.variants.length + ' 首，共 ' + b.n_variants + ' 首</div>' : '')
        + '</div>').join('')
      + '<div class="am-src">' + esc(r.note) + '</div></div>';
  };

  $('#cs-load').onclick = async () => {
    await loadLocalCases({
      syndrome: $('#cs-q-syn').value.trim(), herb: $('#cs-q-herb').value.trim(),
      min_herbs: parseFloat($('#cs-q-min').value) || 0,
    });
  };

  async function loadLocalCases(filters) {
    const b = $('#cs-load'); b.disabled = true; b.textContent = '载入中…';
    try {
      const qs = new URLSearchParams({
        q: filters.q || '', disease: filters.disease || '',
        syndrome: filters.syndrome || '', herb: filters.herb || '',
        min_herbs: String(filters.min_herbs || 0), limit: '20000',
      });
      const r = await api('/api/tools/local/cases/export?' + qs.toString());
      const rows = r.csv.trim().split(/\r?\n/).length - 1;
      if (rows < 5) { toast('当前队列仅 ' + rows + ' 例，至少需要 5 例才能进行探索性分析', true); return; }
      $('#cs-csv').value = r.csv;
      $('#cs-load-msg').textContent = '已载入 ' + rows.toLocaleString() + ' 例 · 上限 20,000';
      $('#cs-go').click();
    } catch (e) { toast(e.message, true); }
    finally { b.disabled = false; b.textContent = '载入并开始分析'; }
  }

  try {
    const cohort = JSON.parse(localStorage.getItem('kunai-case-cohort') || 'null');
    if (cohort) {
      localStorage.removeItem('kunai-case-cohort');
      $('#cs-q-syn').value = cohort.syndrome || '';
      $('#cs-q-herb').value = cohort.herb || '';
      $('#cs-q-min').value = String(cohort.min_herbs || 0);
      $('#cs-load-msg').textContent = '病案库筛选条件已带入';
      loadLocalCases(cohort);
    }
  } catch (e) { localStorage.removeItem('kunai-case-cohort'); }

  api('/api/tools/local/cases').then((s) => {
    const el = $('#cs-lib');
    if (el) el.textContent = '病案库 ' + s.cases + ' 例 · 方剂库 ' + s.formulas + ' 首';
  }).catch(() => {});

  $('#cs-report').onclick = async () => {
    if (!$('#cs-csv').value.trim()) { toast('请先粘贴医案表', true); return; }
    const b = $('#cs-report'); b.disabled = true; b.textContent = '生成中…';
    try {
      const r = await api('/api/tools/consilia/report', {
        method: 'POST',
        body: JSON.stringify({ csv: $('#cs-csv').value, drug_col: ($('#cs-col').value || '').trim() }),
      });
      const blob = new Blob([r.markdown], { type: 'text/markdown;charset=utf-8' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = r.filename || '医案数据挖掘报告.md';
      a.click(); URL.revokeObjectURL(a.href);
      toast('报告已生成：' + r.n_cases + ' 例 · ' + r.n_rules + ' 条规则');
    } catch (e) { toast(e.message, true); }
    finally { b.disabled = false; b.textContent = '生成报告'; }
  };

  $('#cs-go').onclick = async () => {
    if (S.busy) return;
    if (!$('#cs-csv').value.trim()) { toast('请先粘贴医案表', true); return; }
    const b = $('#cs-go');
    S.busy = true; b.disabled = true; b.textContent = '分析中…';
    try {
      let r;
      if (S.tab === 'stats') {
        r = await post('/api/tools/consilia/stats');
        $('#cs-count').textContent = r.parsed.n + ' 例 · 药物列「' + r.parsed.drug_col + '」';
        paintStats(r);
      } else if (S.tab === 'dose') {
        r = await post('/api/tools/consilia/doses');
        paintDose(r);
      } else if (S.tab === 'rules') {
        r = await post('/api/tools/consilia/rules', {
          min_sup: num('cs-sup', 0.1), min_conf: num('cs-conf', 0.5),
          min_lift: num('cs-lift', 1.0), max_len: 2,
        });
        paintRules(r);
      } else if (S.tab === 'net') {
        r = await post('/api/tools/consilia/network', { min_edge: num('cs-edge', 2) });
        paintNet(r);
      } else if (S.tab === 'clu') {
        r = await post('/api/tools/consilia/cluster', {
          k: num('cs-k', 5), min_count: num('cs-min', 3),
        });
        paintCluster(r);
      } else if (S.tab === 'bayes') {
        r = await post('/api/tools/consilia/bayes');
        paintBayes(r, num('cs-top', 8));
      } else if (S.tab === 'svm') {
        r = await post('/api/tools/consilia/svm', { k: num('cs-minclass', 4) });
        paintSvm(r);
      } else {
        r = await post('/api/tools/consilia/tree', { min_edge: num('cs-minedge', 2) });
        paintTree(r);
      }
    } catch (e) {
      toast(e.message, true);
      $('#cs-result').innerHTML = '<div class="card tight" style="margin-top:4px">'
        + '<div class="am-warn">' + esc(e.message) + '</div></div>';
    } finally { S.busy = false; b.disabled = false; b.textContent = '开始分析'; }
  };

  api('/api/tools/consilia/fields').then((m) => {
    S.man = m;
    paintParams();
    $('#cs-count').textContent = '支持 ' + m.max_cases + ' 例以内';
  }).catch(() => paintParams());

  analysisExample('cs', 'consilia', (data) => {
    $('#cs-col').value = '药物';
    setAnalysisInput('cs-csv', data.csv);
    $('#cs-count').textContent = '示例已载入';
  });
};
