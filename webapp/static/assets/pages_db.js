/* 本地数据库：中药属性库（SQLite 真表）。
 *
 * 中药属性表可搜可查可导出——
 * 按药名 / 别名 / 拼音 / 归经 / 类别检索，点一行出完整属性，整表导出 CSV。
 */
Pages.database = function (view) {
  setTitle('本地数据库', '<a href="#/">概览</a> / <a href="#/datasets?sec=local">数据集</a> / 本地数据库', 'tools');

  const S = {
    tab: 'herb', q: '', cat: '', nat: '', mer: '', page: 1, size: 30,
    total: 0, rows: [], sel: null, facets: null, cat_: null, busy: false,
  };

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px">'
    + '    <div class="row" style="gap:8px"><b style="font-size:17px">本地数据库</b>'
    + '      <span class="badge" style="background:#EAF1FF;color:#2F80ED">SQLite · 离线可用</span></div>'
    + '    <button class="btn sm ghost" id="db-back">← 返回数据集</button>'
    + '  </div>'
    + '  <div class="db-tabs">'
    + '    <button class="db-tab on" data-t="herb"><b>中药属性库</b><small>药名 / 归经 / 类别</small></button>'
    + '  </div>'
    + '</div>'
    + '<div id="db-body"></div>';

  $('#db-back').onclick = () => { location.hash = '#/datasets?sec=local'; };
  view.querySelectorAll('.db-tab').forEach((b) => {
    b.onclick = () => {
      S.tab = b.dataset.t;
      view.querySelectorAll('.db-tab').forEach((x) => x.classList.toggle('on', x === b));
      paint();
    };
  });

  const kb = (n) => (n > 1048576 ? (n / 1048576).toFixed(1) + ' MB'
    : (n > 1024 ? Math.round(n / 1024) + ' KB' : n + ' B'));

  /* ---------------------------------------------------------- 中药库 */

  const herbShell = () => ''
    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread" style="gap:10px">'
    + '    <input id="db-q" class="dz-input" style="max-width:420px" placeholder="搜药名 / 别名 / 拼音 / 归经 / 功能，如 黄芩、清热、肝"'
    + '      value="' + esc(S.q) + '">'
    + '    <div class="row" style="gap:8px">'
    + '      <span class="sub" id="db-total">—</span>'
    + '      <a class="btn sm ghost" href="/api/db/herbs.csv" download>导出 CSV</a>'
    + '    </div>'
    + '  </div>'
    + '  <div id="db-facets" class="db-facets"></div>'
    + '</div>'
    + '<div id="db-detail"></div>'
    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="am-wrap" style="max-height:58vh"><table class="am-tab-tbl"><thead><tr>'
    + '<th><b>#</b></th><th><b>药名</b></th><th><b>拼音</b></th><th><b>药性</b></th>'
    + '<th><b>药味</b></th><th><b>归经</b></th><th><b>类别</b></th><th><b>功能</b></th>'
    + '</tr></thead><tbody id="db-tbody"><tr><td colspan="8" class="sub" style="padding:20px">'
    + '正在读取中药库第一页…</td></tr></tbody></table></div>'
    + '  <div class="row spread" style="margin-top:10px">'
    + '    <span class="sub" id="db-pageinfo"></span>'
    + '    <div class="row" style="gap:8px">'
    + '      <button class="btn sm ghost" id="db-prev">上一页</button>'
    + '      <button class="btn sm ghost" id="db-next">下一页</button>'
    + '    </div>'
    + '  </div>'
    + '</div>';

  const paintFacets = () => {
    const f = S.facets;
    if (!f) return;
    const grp = (label, key, items) => '<div class="db-fr"><span class="db-fr-l">' + label + '</span>'
      + '<div class="db-fr-items">' + items.map((x) => '<button data-k="' + key + '" data-v="'
        + esc(x.v) + '"' + (S[{ category: 'cat', nature: 'nat', meridian: 'mer' }[key]] === x.v
          ? ' class="on"' : '') + '>' + esc(x.v) + '<i>' + x.n + '</i></button>').join('')
      + '</div></div>';
    $('#db-facets').innerHTML = grp('功能类别', 'category', f.category.slice(0, 12))
      + grp('药性', 'nature', f.nature.slice(0, 10))
      + grp('归经', 'meridian', f.meridian.slice(0, 12));

    view.querySelectorAll('#db-facets button').forEach((b) => {
      b.onclick = () => {
        const k = { category: 'cat', nature: 'nat', meridian: 'mer' }[b.dataset.k];
        S[k] = S[k] === b.dataset.v ? '' : b.dataset.v;
        S.page = 1;
        loadHerbs();
      };
    });
  };

  const paintRows = () => {
    const body = $('#db-tbody');
    if (!body) return;
    body.innerHTML = S.rows.map((r) => ''
      + '<tr data-id="' + r.id + '" style="cursor:pointer"'
      + (S.sel && S.sel.id === r.id ? ' class="db-on"' : '') + '>'
      + '<td>' + r.id + '</td>'
      + '<td class="am-sticky"><b>' + esc(r.name) + '</b></td>'
      + '<td style="color:#94a3b8;font-size:11px">' + esc(r.abbr || r.pinyin) + '</td>'
      + '<td>' + esc(r.nature) + '</td><td>' + esc(r.flavor) + '</td>'
      + '<td style="max-width:210px;white-space:normal">' + esc(r.meridian) + '</td>'
      + '<td>' + esc(r.category) + '</td>'
      + '<td style="max-width:340px;white-space:normal;color:#475569">' + esc(r.function) + '</td>'
      + '</tr>').join('') || '<tr><td colspan="8" class="sub" style="padding:20px">没有匹配的中药</td></tr>';
    body.querySelectorAll('tr[data-id]').forEach((tr) => {
      tr.onclick = () => {
        S.sel = S.rows.find((x) => String(x.id) === tr.dataset.id) || null;
        paintRows(); paintDetail();
      };
    });
    const pages = Math.max(1, Math.ceil(S.total / S.size));
    $('#db-pageinfo').textContent = '第 ' + S.page + ' / ' + pages + ' 页 · 共 ' + S.total + ' 味';
    $('#db-total').textContent = S.total + ' 味';
    $('#db-prev').disabled = S.page <= 1;
    $('#db-next').disabled = S.page >= pages;
    $('#db-prev').onclick = () => { if (S.page > 1) { S.page--; loadHerbs(); } };
    $('#db-next').onclick = () => { if (S.page < pages) { S.page++; loadHerbs(); } };
  };

  const paintDetail = () => {
    const host = $('#db-detail');
    if (!host) return;
    const r = S.sel;
    if (!r) { host.innerHTML = ''; return; }
    host.innerHTML = '<div class="card tight db-detail" style="margin-top:12px">'
      + '<div class="row spread"><div><b style="font-size:16px">' + esc(r.name) + '</b>'
      + '<span class="sub" style="margin-left:8px">' + esc(r.pinyin) + ' · ' + esc(r.abbr) + '</span></div>'
      + '<button class="btn sm ghost" id="db-closesel">收起</button></div>'
      + '<div class="db-kv">'
      + [['别名', r.alias], ['来源', r.origin], ['来源 ID', r.source_id], ['药用部位', r.part],
        ['药性', r.nature], ['药味', r.flavor], ['归经', r.meridian],
        ['功能类别', r.category], ['功能', r.function], ['主治', r.indication], ['毒性', r.toxicity]]
        .map(([k, v]) => '<div><span>' + k + '</span><b>' + (esc(v) || '—') + '</b></div>').join('')
      + '</div></div>';
    $('#db-closesel').onclick = () => { S.sel = null; paintDetail(); paintRows(); };
  };

  let herbRequest = 0;
  const loadHerbs = async () => {
    const request = ++herbRequest;
    const resultBody = view.querySelector('#db-tbody');
    if (!resultBody) return;
    S.busy = true;
    try {
      const qs = new URLSearchParams({
        q: S.q, category: S.cat, nature: S.nat, meridian: S.mer,
        page: String(S.page), size: String(S.size),
      });
      const r = await api('/api/db/herbs?' + qs.toString());
      if (request !== herbRequest || !resultBody.isConnected) return;
      S.rows = r.rows; S.total = r.total;
      paintFacets(); paintRows(); paintDetail();
    } catch (e) {
      if (request === herbRequest && resultBody.isConnected) resultBody.innerHTML = '<tr><td colspan="8" style="padding:16px;color:#C0392B">'
        + esc(e.message) + '</td></tr>';
    } finally {
      if (request === herbRequest) S.busy = false;
    }
  };

  const paintHerb = async () => {
    const host = view.querySelector('#db-body');
    host.innerHTML = herbShell();
    const inp = $('#db-q');
    let t = null;
    inp.oninput = () => {
      clearTimeout(t);
      t = setTimeout(() => { S.q = inp.value.trim(); S.page = 1; loadHerbs(); }, 300);
    };
    // 先让第一页落到表格，再异步补筛选统计；筛选栏变慢不再挡住可读数据。
    await loadHerbs();
    if (!host.isConnected || S.facets) return;
    try {
      S.facets = await api('/api/db/herbs/facets');
      if (host.isConnected) paintFacets();
    } catch (e) { toast('中药库筛选项加载失败：' + e.message, true); }
  };

  /* ---------------------------------------------------------- 调度 */

  const paint = () => {
    paintHerb();
  };

  paint();
};
