/* 中医术语库：中医传承辅助平台（TcmHeritage）解密库的检索页。
 *
 * 这一页解决的是「词对不对、药里有啥」两个问题：
 *  - 术语：证候 656 条 / 治法 848 条 / 穴位 362 条 / 西医病名 735 条，可搜可导出；
 *  - 成分：本草库 8,523 条化合物，按中英名、分子式、CAS 查，或按某味药反查其成分。
 * 数据来自本地解密库（app.heritage），全部离线，不出本机。
 */
Pages.heritage = function (view) {
  setTitle('中医术语库', '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / 中医术语库', 'tools');

  const S = {
    tab: 'term', kind: 'syndrome', q: '', page: 1, size: 50,
    termTotal: 0, termRows: [], comp: { total: 0, rows: [], page: 1, size: 30 },
    herb: '', sum: null, busy: false, report: null,
  };

  const KINDS = [
    ['syndrome', '证候'], ['therapy', '治法'], ['acupoint', '穴位'],
    ['western_disease', '西医病名'], ['herb', '药材'],
  ];

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px">'
    + '    <div class="row" style="gap:8px"><b style="font-size:17px">中医术语库</b>'
    + '      <span class="badge" style="background:#EAF7EF;color:#14804A">本地解密 · 离线</span>'
    + '      <span class="sub" id="hz-sum"></span></div>'
    + '    <button class="btn sm ghost" id="hz-back">← 返回分析工具</button>'
    + '  </div>'
    + '  <div class="db-tabs">'
    + '    <button class="db-tab on" data-t="term"><b>术语词表</b><small>证候 / 治法 / 穴位 / 西医病名</small></button>'
    + '    <button class="db-tab" data-t="compound"><b>化合物库</b><small>中英名 / 分子式 / CAS</small></button>'
    + '    <button class="db-tab" data-t="check"><b>词表校验</b><small>规则表证候名对照</small></button>'
    + '  </div>'
    + '</div>'
    + '<div id="hz-body"></div>';

  $('#hz-back').onclick = () => { location.hash = '#/market?sec=analysis'; };

  view.querySelectorAll('.db-tab').forEach((b) => {
    b.onclick = () => {
      S.tab = b.dataset.t;
      view.querySelectorAll('.db-tab').forEach((x) => x.classList.toggle('on', x === b));
      paint();
    };
  });

  /* ------------------------------------------------------------ 摘要 */

  const loadSummary = async () => {
    try {
      const s = await api('/api/heritage/summary');
      if (s && s.ok) {
        S.sum = s;
        $('#hz-sum').textContent = '证候 ' + s.base.syndromes + ' · 治法 ' + s.base.therapies
          + ' · 穴位 ' + s.base.acupoints + ' · 化合物 ' + s.herbal.compounds;
      } else {
        $('#hz-sum').textContent = '数据未就位';
      }
    } catch (e) {
      $('#hz-sum').textContent = '数据未就位';
    }
  };

  /* ------------------------------------------------------------ 术语 */

  const termShell = () => ''
    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread" style="gap:10px;flex-wrap:wrap">'
    + '    <div class="row" style="gap:6px;flex-wrap:wrap" id="hz-kinds">'
    + KINDS.map(([k, l]) => '<button class="btn sm' + (k === S.kind ? '' : ' ghost')
      + '" data-k="' + k + '">' + l + '</button>').join('')
    + '    </div>'
    + '    <div class="row" style="gap:8px">'
    + '      <input id="hz-q" class="dz-input" style="max-width:300px" placeholder="搜索术语，如 阴虚、清热、肺经" value="'
    + esc(S.q) + '">'
    + '      <span class="sub" id="hz-total">—</span>'
    + '    </div>'
    + '  </div>'
    + '</div>'
    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="am-wrap" style="max-height:60vh"><table class="am-tab-tbl"><thead><tr>'
    + '<th style="width:56px"><b>#</b></th><th><b>名称</b></th><th><b>附加</b></th>'
    + '</tr></thead><tbody id="hz-tbody"></tbody></table></div>'
    + '</div>';

  const loadTerms = async () => {
    if (S.busy) return;
    S.busy = true;
    try {
      const r = await api('/api/heritage/terms?' + new URLSearchParams({
        kind: S.kind, q: S.q, limit: 500,
      }));
      S.termTotal = r.total || 0;
      S.termRows = r.rows || [];
      paintTerms();
    } catch (e) {
      $('#hz-tbody').innerHTML = '<tr><td colspan="3" class="sub" style="padding:20px">'
        + esc(e.message || '读取失败') + '</td></tr>';
    } finally {
      S.busy = false;
    }
  };

  const paintTerms = () => {
    const rows = S.termRows;
    const tbody = $('#hz-tbody');
    if (!tbody) return;
    tbody.innerHTML = rows.map((r, i) => {
      const isObj = typeof r === 'object';
      const name = isObj ? r.name : r;
      const extra = isObj ? (r.icd || r.meridian || '') : '';
      return '<tr><td style="color:#94a3b8">' + (i + 1) + '</td>'
        + '<td class="am-sticky"><b>' + esc(name) + '</b></td>'
        + '<td style="color:#475569">' + esc(extra) + '</td></tr>';
    }).join('') || '<tr><td colspan="3" class="sub" style="padding:20px">没有匹配的术语</td></tr>';
    $('#hz-total').textContent = '共 ' + S.termTotal + ' 条';
  };

  /* ------------------------------------------------------------ 化合物 */

  const compShell = () => ''
    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread" style="gap:10px;flex-wrap:wrap">'
    + '    <input id="hz-cq" class="dz-input" style="max-width:380px" placeholder="化合物名 / 分子式 / CAS / ID，如 甘草次酸、C41H64O12" value="'
    + esc(S.q) + '">'
    + '    <div class="row" style="gap:8px">'
    + '      <input id="hz-herb" class="dz-input" style="max-width:180px" placeholder="按药材反查，如 甘草" value="'
    + esc(S.herb) + '">'
    + '      <span class="sub" id="hz-ctotal">—</span>'
    + '    </div>'
    + '  </div>'
    + '  <div class="sub" style="margin-top:8px;color:#94a3b8">'
    + '    分子式与 CAS 在原始库中无分隔符，已按元素下标严格切分；'
    + '    <b>CAS 为空</b>的同学科（原始记录写 null）——不做推测填充。</div>'
    + '</div>'
    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="am-wrap" style="max-height:58vh"><table class="am-tab-tbl"><thead><tr>'
    + '<th><b>ID</b></th><th><b>中文名</b></th><th><b>英/拉丁名</b></th>'
    + '<th><b>分子式</b></th><th><b>CAS</b></th><th><b>药材</b></th>'
    + '</tr></thead><tbody id="hz-ctbody"></tbody></table></div>'
    + '</div>';

  const loadCompounds = async () => {
    try {
      const r = await api('/api/heritage/compounds?' + new URLSearchParams({
        q: S.q, herb: S.herb, page: 1, size: 200,
      }));
      S.comp = { total: r.total || 0, rows: r.rows || [] };
      const tb = $('#hz-ctbody');
      if (!tb) return;
      tb.innerHTML = S.comp.rows.map((x) => '<tr>'
        + '<td style="color:#94a3b8">' + esc(x.id) + '</td>'
        + '<td class="am-sticky"><b>' + esc(x.name_cn) + '</b></td>'
        + '<td style="color:#475569">' + esc(x.name_en) + '</td>'
        + '<td><code>' + esc(x.formula) + '</code></td>'
        + '<td>' + (x.cas ? esc(x.cas) : '<span class="sub">—</span>') + '</td>'
        + '<td>' + esc(x.herb || '') + '</td></tr>').join('')
        || '<tr><td colspan="6" class="sub" style="padding:20px">没有匹配的化合物</td></tr>';
      $('#hz-ctotal').textContent = '共 ' + S.comp.total + ' 条';
    } catch (e) {
      const tb = $('#hz-ctbody');
      if (tb) tb.innerHTML = '<tr><td colspan="6" class="sub" style="padding:20px">'
        + esc(e.message || '读取失败') + '</td></tr>';
    }
  };

  /* ------------------------------------------------------------ 校验 */

  const checkShell = () => '<div id="hz-check" style="margin-top:12px"><div class="card tight">'
    + '<span class="sub">正在比对规则表证候名与权威词表……</span></div></div>';

  const loadCheck = async () => {
    try {
      const r = await api('/api/syndrome/vocab');
      S.report = r.report || null;
      paintCheck();
    } catch (e) {
      const h = $('#hz-check');
      if (h) h.innerHTML = '<div class="card tight sub">' + esc(e.message || '读取失败') + '</div>';
    }
  };

  const KIND_CN = { exact: '完全一致', contains: '包含', fuzzy: '近似', loose: '低置信候选', none: '未收录' };

  const paintCheck = () => {
    const h = $('#hz-check');
    if (!h) return;
    const r = S.report;
    if (!r || r.available === false) {
      h.innerHTML = '<div class="card tight"><b>词表校验暂不可用</b>'
        + '<div class="sub" style="margin-top:6px">' + esc((r && r.error) || '缺权威词表') + '</div></div>';
      return;
    }
    h.innerHTML = '<div class="card tight">'
      + '<div class="row spread"><b>规则表证候名 ↔ 权威词表</b>'
      + '<span class="sub">命中 ' + r.matched + ' / ' + r.total
      + '（' + Math.round(r.rate * 100) + '%）</span></div>'
      + '<div class="sub" style="margin-top:6px;color:#94a3b8">' + esc(r.advice) + '</div>'
      + '</div>'
      + '<div class="card tight" style="margin-top:12px">'
      + '<div class="am-wrap" style="max-height:56vh"><table class="am-tab-tbl"><thead><tr>'
      + '<th><b>规则表名称</b></th><th><b>匹配类型</b></th><th><b>置信度</b></th>'
      + '<th><b>建议正名</b></th><th><b>其他候选</b></th></tr></thead><tbody>'
      + r.rows.map((x) => '<tr>'
        + '<td class="am-sticky"><b>' + esc(x.rule_name) + '</b></td>'
        + '<td>' + esc(KIND_CN[x.kind] || x.kind) + '</td>'
        + '<td>' + (x.score || 0).toFixed(2) + '</td>'
        + '<td>' + (x.canonical ? '<b style="color:#14804A">' + esc(x.canonical) + '</b>'
          : '<span class="sub">—</span>') + '</td>'
        + '<td style="color:#475569">' + esc((x.candidates || []).slice(1, 4).join('、')) + '</td>'
        + '</tr>').join('')
      + '</tbody></table></div></div>'
      + '<div class="card tight sub" style="margin-top:12px;color:#94a3b8">'
      + '「完全一致 / 包含」可自动归口；「近似 / 低置信候选」必须人工确认后再改规则表——'
      + '自动改名会让历史统计口径悄悄变化。</div>';
  };

  /* ------------------------------------------------------------ 调度 */

  const paint = () => {
    const host = $('#hz-body');
    if (S.tab === 'term') {
      host.innerHTML = termShell();
      $('#hz-kinds').querySelectorAll('button').forEach((b) => {
        b.onclick = () => {
          S.kind = b.dataset.k;
          S.q = '';
          host.querySelectorAll('#hz-kinds button').forEach((x) => {
            x.classList.toggle('ghost', x !== b);
          });
          loadTerms();
        };
      });
      const q = $('#hz-q');
      q.oninput = debounce(() => { S.q = q.value.trim(); loadTerms(); }, 320);
      loadTerms();
    } else if (S.tab === 'compound') {
      host.innerHTML = compShell();
      const q = $('#hz-cq'); const hb = $('#hz-herb');
      q.oninput = debounce(() => { S.q = q.value.trim(); loadCompounds(); }, 320);
      hb.oninput = debounce(() => { S.herb = hb.value.trim(); loadCompounds(); }, 320);
      loadCompounds();
    } else {
      host.innerHTML = checkShell();
      loadCheck();
    }
  };

  const debounce = (fn, ms) => {
    let t = null;
    return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
  };

  loadSummary();
  paint();
};
