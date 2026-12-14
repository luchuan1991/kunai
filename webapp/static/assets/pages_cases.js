/* 本地病案库：50,978 条医案（data/tcm/病案2026-2总.xlsx）的浏览与检索页。
 *
 * 之前这批数据只能从「医案数据挖掘」里当输入源载入，没有地方能直接翻看，
 * 所以在平台上「找不到」。这一页把它当正经数据表来用：按关键词 / 疾病 / 证候 / 药味筛，
 * 点一行看全文，可导出成医案挖掘要的 CSV。
 *
 * 口径说明：疾病取「诊断：」，证候取「辨证：」，取不到就留空——不拿标题兜底
 * （否则「续名医类案」这类书名会被算成病名，实测污染 2,800 多条）。
 */
Pages.caseslib = function (view) {
  setTitle('本地病案库', '<a href="#/">概览</a> / <a href="#/datasets?sec=local">数据集</a> / 本地病案库', 'tools');

  const S = {
    q: '', disease: '', syndrome: '', herb: '', min: 0,
    page: 1, size: 20, total: 0, rows: [], stat: null, busy: false,
  };

  view.innerHTML = ''
    + '<section class="cl-hero">'
    + '  <div class="cl-hero-main"><span class="cl-eyebrow">DATA · COHORT · EVIDENCE</span>'
    + '    <h2>本地病案库</h2><p>从检索与病例核查开始，形成可复核的研究队列，再进入医案数据挖掘。</p></div>'
    + '  <div class="cl-flow"><span class="on"><i>1</i>定义队列</span><b>→</b>'
    + '    <span><i>2</i>核查病例</span><b>→</b><span><i>3</i>选择分析方法</span><b>→</b>'
    + '    <span><i>4</i>导出结果</span></div>'
    + '</section>'
    + '<section class="cl-methods">'
    + '  <div class="cl-methods-title"><span class="cl-step">02 · ANALYSIS PLAN</span>'
    + '    <b>适合这类病例资料的分析</b><small>探索性处方模式研究 · 结果需结合临床与外部数据验证</small></div>'
    + '  <div class="cl-method-grid">'
    + '    <article><b>描述性统计</b><span>疾病、证候、药味频数与构成比</span></article>'
    + '    <article><b>关联规则</b><span>Support、Confidence、Lift；报告阈值与规则数</span></article>'
    + '    <article><b>共现网络</b><span>药物共现、网络中心性与模块结构</span></article>'
    + '    <article><b>处方聚类</b><span>Jaccard 距离与层次聚类，结合临床解释</span></article>'
    + '  </div><p>观察性研究报告可对照 STROBE；若使用常规诊疗数据，再核对 RECORD 扩展。频数和共现用于提出假设，不能单独证明疗效或因果。论文需交代来源、纳排、去重、缺失和敏感性分析。</p>'
    + '</section>'
    + '<div class="card tight cl-overview">'
    + '  <div class="row spread" style="gap:12px">'
    + '    <div class="row" style="gap:8px"><b style="font-size:17px">本地病案库</b>'
    + '      <span class="badge" id="cl-badge" style="background:#ECFDF5;color:#047857">读取中…</span></div>'
    + '    <button class="btn sm ghost" id="cl-back">← 返回数据集</button>'
    + '  </div>'
    + '  <div class="cl-provenance"><span>数据来源</span><b>data/tcm/病案2026-2总.xlsx · Sheet1</b>'
    + '    <i>疾病、证候按原始诊断字段提取，缺失项保留为空</i></div>'
    + '  <div class="cs-kpi" id="cl-kpi" style="grid-template-columns:repeat(4,1fr);margin-top:12px"></div>'
    + '</div>'
    + '<section class="cl-search card tight">'
    + '  <div class="cl-section-head"><div><span class="cl-step">01 · COHORT</span>'
    + '    <h3>定义检索队列</h3><p>组合全文、诊断、证候和药味条件，查看命中病例后再进入分析。</p></div>'
    + '    <button class="btn sm ghost" id="cl-reset">清空条件</button></div>'
    + '  <div class="cl-filters">'
    + '    <label class="cl-field wide"><span>全文关键词</span><input id="cl-q" class="dz-input" placeholder="症状、治法或原文关键词"></label>'
    + '    <label class="cl-field"><span>疾病 / 诊断</span><input id="cl-dis" class="dz-input" placeholder="如 眩晕"></label>'
    + '    <label class="cl-field"><span>证候 / 辨证</span><input id="cl-syn" class="dz-input" placeholder="如 气虚血瘀"></label>'
    + '    <label class="cl-field"><span>包含药味</span><input id="cl-herb" class="dz-input" placeholder="如 黄芪"></label>'
    + '    <label class="cl-field min"><span>最少药味数</span><input id="cl-min" class="cs-num" type="number" min="0" value="0"></label>'
    + '    <div class="cl-search-actions"><button class="btn primary" id="cl-go">检索病例</button>'
    + '      <button class="btn" id="cl-analysis">按当前筛选进入分析 →</button><span id="cl-xp"></span></div>'
    + '  </div>'
    + '  <div class="cl-popular"><span>常见疾病</span><div id="cl-chips"></div></div>'
    + '</section>'
    + '<div id="cl-detail"></div>'
    + '<div id="cl-list"></div>';

  $('#cl-back').onclick = () => { location.hash = '#/datasets?sec=local'; };

  const qs = () => {
    const p = new URLSearchParams({
      q: S.q, disease: S.disease, syndrome: S.syndrome, herb: S.herb,
      min_herbs: String(S.min), page: String(S.page), size: String(S.size),
    });
    return p.toString();
  };

  // 用请求序号而不是 busy 锁：首屏那次请求可能还在跑，用户这时点检索不该被丢弃
  // （之前用 busy 早退，实测「输黄芪点检索」直接返回了全库结果）。
  let seq = 0;

  const load = async () => {
    const my = ++seq;
    S.busy = true;
    const b = $('#cl-go');
    if (b) { b.disabled = true; b.textContent = '检索中…'; }
    try {
      const r = await api('/api/tools/local/cases/search?' + qs());
      if (my !== seq) return;          // 已有更新的请求，丢弃这次结果
      S.total = r.total; S.rows = r.rows;
      paintList(r);
      paintExport();
    } catch (e) { toast(e.message, true); }
    finally {
      if (my === seq) {
        S.busy = false;
        const bb = $('#cl-go');
        if (bb) { bb.disabled = false; bb.textContent = '检索'; }
      }
    }
  };

  const KPI = () => {
    const st = S.stat;
    if (!st) return;
    const cells = [
      ['病案', st.cases.toLocaleString()],
      ['方剂', st.formulas.toLocaleString()],
      ['疾病（去重）', st.n_disease.toLocaleString()],
      ['证候（去重）', st.n_syndrome.toLocaleString()],
    ];
    $('#cl-kpi').innerHTML = cells.map((x) => '<div class="cs-k"><b>' + x[1]
      + '</b><span>' + x[0] + '</span></div>').join('');
    $('#cl-badge').textContent = st.cases.toLocaleString() + ' 例';
  };

  const paintChips = () => {
    const st = S.stat;
    const box = $('#cl-chips');
    if (!st || !box) return;
    box.innerHTML = (st.disease || []).filter((x) => x.name.length <= 8).slice(0, 7).map((x) =>
      '<button class="cl-chip" data-k="disease" data-v="' + esc(x.name) + '">' + esc(x.name)
      + '<i>' + x.n + '</i></button>').join('');
    box.querySelectorAll('button[data-k]').forEach((el) => {
      el.onclick = () => {
        if (el.dataset.k === 'disease') $('#cl-dis').value = el.dataset.v;
        else $('#cl-syn').value = el.dataset.v;
        S.page = 1;
        read();
        load();
      };
    });
  };

  const paintList = (r) => {
    if (!$('#cl-list')) return;        // 页面已切走
    const pages = Math.max(1, Math.ceil(r.total / r.size));
    const head = '<tr><th style="width:30px"><input type="checkbox" id="cl-all"'
      + ' title="全选本页"></th><th><b>ID</b></th><th><b>标题</b></th><th><b>疾病</b></th>'
      + '<th><b>证候</b></th><th><b>主方</b></th><th><b>药味</b></th>'
      + '<th><b>摘要</b></th><th><b></b></th></tr>';
    const picked = new Set((S.picked || []).map(String));
    const body = r.rows.map((x) => '<tr data-id="' + x.id + '" style="cursor:pointer">'
      + '<td><input class="cl-pick" type="checkbox" data-id="' + x.id + '"'
      + (picked.has(String(x.id)) ? ' checked' : '') + '></td>'
      + '<td style="color:#94a3b8;font-variant-numeric:tabular-nums">' + x.id + '</td>'
      + '<td class="am-sticky" style="max-width:180px;white-space:normal"><b>' + esc(x.title || '—') + '</b></td>'
      + '<td style="max-width:110px;white-space:normal">' + esc(x.disease || '—') + '</td>'
      + '<td style="max-width:150px;white-space:normal">' + esc(x.syndrome || '—') + '</td>'
      + '<td style="max-width:120px;white-space:normal">' + esc(x.formula || '—') + '</td>'
      + '<td>' + (x.n_herbs || 0) + '</td>'
      + '<td style="max-width:320px;white-space:normal;color:#64748b;font-size:11.5px">'
      + esc((x.text || '').replace(/\s+/g, ' ').slice(0, 110)) + '…</td>'
      + '<td><button class="btn sm ghost cl-open" data-id="' + x.id + '">全文</button></td>'
      + '</tr>').join('');
    $('#cl-list').innerHTML = '<div class="card tight" style="margin-top:12px">'
      + '<div class="row spread"><b>命中 ' + r.total.toLocaleString() + ' 例 <span class="sub">第 '
      + r.page + ' / ' + pages + ' 页 · 每页 ' + r.size + '</span></b>'
      + '<span class="sub"><button class="btn sm ghost" id="cl-prev">上一页</button>'
      + '<button class="btn sm ghost" id="cl-next">下一页</button></span></div>'
      + '<div class="am-wrap" style="max-height:58vh;margin-top:8px">'
      + '<table class="am-tab-tbl"><thead>' + head + '</thead><tbody>' + body + '</tbody></table></div>'
      + '<div class="am-src">点任意一行看全文；检索条件可叠加，「含某味药」按别名归一（黄芪=黄耆）。</div></div>';
    $('#cl-prev').onclick = () => { if (S.page > 1) { S.page--; load(); } };
    $('#cl-next').onclick = () => { if (S.page < pages) { S.page++; load(); } };
    // 勾选 → 选中集（跨页保留）；"全文"才是看详情。
    // 之前点整行直接开详情，用户想勾选几条导出时总被弹窗打断。
    $('#cl-list').querySelectorAll('.cl-pick').forEach((cb) => {
      cb.onchange = () => {
        const id = String(cb.dataset.id);
        S.picked = (S.picked || []).filter((x) => String(x) !== id);
        if (cb.checked) S.picked.push(id);
        paintExport();
      };
    });
    const all = $('#cl-all');
    if (all) {
      all.onchange = () => {
        const ids = r.rows.map((x) => String(x.id));
        const cur = new Set((S.picked || []).map(String));
        if (all.checked) ids.forEach((i) => cur.add(i));
        else ids.forEach((i) => cur.delete(i));
        S.picked = Array.from(cur);
        $('#cl-list').querySelectorAll('.cl-pick').forEach((cb) => {
          cb.checked = all.checked;
        });
        paintExport();
      };
    }
    $('#cl-list').querySelectorAll('.cl-open').forEach((b) => {
      b.onclick = (e) => { e.stopPropagation(); openDetail(Number(b.dataset.id)); };
    });
  };

  const openDetail = async (id) => {
    try {
      const d = await api('/api/tools/local/cases/' + id);
      const kv = (k, v) => '<div style="margin-top:6px"><span class="sub">' + k
        + '</span><div style="font-size:12.5px;color:#334155;line-height:1.8">' + esc(v || '—') + '</div></div>';
      $('#cl-detail').innerHTML = '<div class="card tight" style="margin-top:12px">'
        + '<div class="row spread"><b>#' + d.id + ' ' + esc(d.title || '（无标题）') + '</b>'
        + '<button class="btn sm ghost" id="cl-close">收起</button></div>'
        + '<div class="cs-cols" style="grid-template-columns:1fr 1fr;gap:14px;margin-top:4px">'
        + '<div>' + kv('疾病', d.disease) + kv('证候', d.syndrome) + '</div>'
        + '<div>' + kv('治法', d.therapy) + kv('主方', d.formula) + '</div></div>'
        + kv('药物（' + (d.n_herbs || 0) + ' 味）', d.herbs)
        + '<div style="margin-top:10px"><span class="sub">全文</span>'
        + '<div style="white-space:pre-wrap;font-size:12.5px;line-height:1.9;color:#1e293b;'
        + 'background:#FCFDFF;border:1px solid #eef1f5;border-radius:8px;padding:10px 12px;'
        + 'max-height:42vh;overflow:auto;margin-top:4px">' + esc(d.text || '（无正文）') + '</div></div>'
        + '</div>';
      $('#cl-close').onclick = () => { $('#cl-detail').innerHTML = ''; };
      $('#cl-detail').scrollIntoView && $('#cl-detail').scrollIntoView({ block: 'nearest' });
    } catch (e) { toast(e.message, true); }
  };

  const read = () => {
    S.q = ($('#cl-q').value || '').trim();
    S.disease = ($('#cl-dis').value || '').trim();
    S.syndrome = ($('#cl-syn').value || '').trim();
    S.herb = ($('#cl-herb').value || '').trim();
    S.min = parseFloat($('#cl-min').value) || 0;
  };

  $('#cl-go').onclick = () => { S.page = 1; read(); load(); };
  $('#cl-analysis').onclick = () => {
    read();
    localStorage.setItem('kunai-case-cohort', JSON.stringify({
      q: S.q, disease: S.disease, syndrome: S.syndrome, herb: S.herb, min_herbs: S.min,
    }));
    location.hash = '#/consilia';
  };
  $('#cl-reset').onclick = () => {
    ['cl-q', 'cl-dis', 'cl-syn', 'cl-herb'].forEach((k) => { $('#' + k).value = ''; });
    $('#cl-min').value = '0';
    S.page = 1; read(); load();
  };
  ['cl-q', 'cl-dis', 'cl-syn', 'cl-herb', 'cl-min'].forEach((k) => {
    const el = $('#' + k);
    if (el) el.onkeydown = (e) => { if (e.key === 'Enter') { S.page = 1; read(); load(); } };
  });
  // 导出统一走 /api/export：它负责权限、上限、字段映射与空值口径。
  // 旧实现直接拼 CSV 且给 limit=20000，等于绕过后端所有约束——
  // 现在只保留一处导出通道，避免两套口径并存。
  const paintExport = () => {
    if (!window.Exporter || !$('#cl-xp')) return;
    read();
    Exporter.mount($('#cl-xp'), {
      resource: 'case',
      query: { q: S.q, disease: S.disease, syndrome: S.syndrome, herb: S.herb, min_herbs: S.min },
      selected: S.picked || [],
    });
  };
  window.__clPaintExport = paintExport;

  // 首屏：先出统计与筛选 chips，再自动拉第一页，别让用户对着空页面找数据
  api('/api/tools/local/cases').then((st) => {
    S.stat = st; KPI(); paintChips();
  }).catch(() => {});
  load();
};
