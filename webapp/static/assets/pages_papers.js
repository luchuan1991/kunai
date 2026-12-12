/* 论文复现：经典论文清单 + 对应站内流水线。
 *
 * 与 #/gaps 的分工：#/gaps 列的是"平台还缺什么能力"（工程视角），这一页是
 * "这篇论文用站内哪条路复现"（读者视角）。卡片结构照参考站：左信息右缩略图，
 * 但每张卡片都挂着一条能跑的命令，而不是一句"敬请期待"。
 *
 * 诚实边界：期刊/分区/IF 若未核对原文，卡片打「待核」，详情里也说明来源。
 * 卷期页码与 DOI 缺失就留空——写错 DOI 比不写更害人。
 */
'use strict';

const PAPER_ST = { cat: null, series: 'all', sort: 'default' };

Pages.papers = function (view) {
  setTitle('论文复现', '<a href="#/">概览</a> / 论文复现', 'paper');
  view.onclick = null;
  view.innerHTML = '<div class="empty">载入论文清单…</div>';
  loadPapers().then(() => renderPapers(view))
    .catch((e) => {
      view.innerHTML = '<div class="card"><b>清单载入失败</b><div class="sub">' + esc(e.message) + '</div></div>';
    });
};

async function loadPapers() {
  PAPER_ST.cat = await api('/api/papers/catalog');
  return PAPER_ST.cat;
}

function renderPapers(view) {
  const c = PAPER_ST.cat;
  const list = filterPapers();
  const cur = (c.series || []).find((s) => s.id === PAPER_ST.series);

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px;align-items:flex-start">'
    + '    <div style="min-width:0">'
    + '      <b>经典论文复现</b>'
    + '      <div class="sub" style="margin-top:4px">每篇论文挂一条站内可执行的流水线：'
    + '从数据准备到出图出表，步骤与你复现时走的顺序一致。条目由作者维护，'
    + '期刊与分区未核对原文的标「待核」。</div>'
    + '    </div>'
    + '    <a class="btn sm ghost" href="#/gaps">技术缺口（G1–G13）→</a>'
    + '  </div>'
    + '  <div class="prow">'
    + '    <span class="prow-label">系列类型</span>'
    + '    <button class="pchip' + (PAPER_ST.series === 'all' ? ' on' : '') + '" data-series="all">'
    + '全部<i>' + c.n_total + '</i></button>'
    + (c.series || []).map((s) => '<button class="pchip' + (PAPER_ST.series === s.id ? ' on' : '')
      + '" data-series="' + esc(s.id) + '" title="' + esc(s.desc) + '">' + esc(s.cn)
      + '<i>' + (s.count || 0) + '</i></button>').join('')
    + '  </div>'
    + '</div>'
    + '<div class="phead"><b>' + (PAPER_ST.series === 'all' ? '全部论文复现' : esc(cur ? cur.cn : ''))
    + '</b><span class="sub">共 ' + list.length + ' 条' + (c.n_verified < c.n_total ? ' · 待核 '
    + (c.n_total - c.n_verified) + ' 条' : '') + '</span></div>'
    + '<div class="prow" style="margin:2px 0 12px">'
    + '  <span class="prow-label">排序</span>'
    + [['default', '综合'], ['newest', '最新'], ['impact', '影响因子']]
      .map(([k, cn]) => '<button class="pchip' + (PAPER_ST.sort === k ? ' on' : '')
        + '" data-sort="' + k + '">' + cn + '</button>').join('')
    + '</div>'
    + (list.length
      ? '<div class="paper-grid">' + list.map(paperCard).join('') + '</div>'
      : '<div class="empty">这个系列还没有条目。作者补上后会出现在这里。</div>')
    + '<div class="card tight" style="margin-top:10px"><div class="sub">'
    + '条目格式：中文简称、英文原题、期刊、年月、分区、影响因子、系列、标签、DOI（可空）。'
    + '维护位置 <span class="mono">webapp/app/papers_catalog.py</span>；'
    + '复现路径按系列统一配置，四类各有一条。</div></div>';

  bindPapers(view);
}

function filterPapers() {
  const c = PAPER_ST.cat;
  let list = (c.papers || []).slice();
  if (PAPER_ST.series !== 'all') list = list.filter((p) => p.series === PAPER_ST.series);
  if (PAPER_ST.sort === 'newest') list.sort((a, b) => String(b.date).localeCompare(String(a.date)));
  if (PAPER_ST.sort === 'impact') list.sort((a, b) => (b.impact || 0) - (a.impact || 0));
  return list;
}

/* 论文首页缩略图：双栏排版示意，不假装是真 PDF 预览 */
function paperThumb(p) {
  const seed = p.id.split('').reduce((s, ch) => s + ch.charCodeAt(0), 0);
  const rnd = _lcg(seed);
  let bars = '';
  for (let i = 0; i < 7; i++) {
    const w = 8 + rnd() * 14;
    bars += '<rect x="10" y="' + (12 + i * 4) + '" width="' + w + '" height="1.6" rx=".8"'
      + ' fill="#cfd8e6"></rect>';
    bars += '<rect x="46" y="' + (12 + i * 4) + '" width="' + (6 + rnd() * 14) + '" height="1.6"'
      + ' rx=".8" fill="#dfe5ef"></rect>';
  }
  return '<svg viewBox="0 0 88 112" class="pthumb-svg" aria-hidden="true">'
    + '<rect x="0.5" y="0.5" width="87" height="111" rx="4" fill="#fff" stroke="#e2e8f2"></rect>'
    + '<rect x="8" y="7" width="50" height="3" rx="1.5" fill="#9fb0c9"></rect>'
    + '<rect x="8" y="12" width="34" height="3" rx="1.5" fill="#c9d4e6"></rect>'
    + bars
    + '<rect x="8" y="44" width="72" height="1" fill="#eef1f7"></rect>'
    + '<rect x="8" y="50" width="34" height="26" rx="2" fill="#f4f7fb" stroke="#e6ecf5"></rect>'
    + '<rect x="46" y="50" width="34" height="26" rx="2" fill="#f4f7fb" stroke="#e6ecf5"></rect>'
    + '<rect x="8" y="82" width="72" height="3" rx="1.5" fill="#e2e8f2"></rect>'
    + '<rect x="8" y="88" width="58" height="3" rx="1.5" fill="#e8edf5"></rect>'
    + '<rect x="8" y="94" width="66" height="3" rx="1.5" fill="#e8edf5"></rect>'
    + '</svg>';
}

function paperCard(p) {
  const pipe = (PAPER_ST.cat.pipelines || {})[p.series] || {};
  const meta = [p.journal, p.date, p.quartile, p.impact ? 'IF ' + p.impact : '']
    .filter(Boolean).join(' · ');
  return '<div class="paper-card" data-paper="' + esc(p.id) + '">'
    + '<div class="pc-body">'
    + '<div class="pc-code">' + esc(p.code) + (p.verified ? '' : '<span class="pc-unver">待核</span>') + '</div>'
    + '<b class="pc-title">' + esc(p.title_en) + '</b>'
    + '<div class="pc-meta">' + esc(meta) + '</div>'
    + '<div class="pc-tags">' + (p.tags || []).map((t) => '<span class="pc-tag">' + esc(t) + '</span>').join('')
    + (pipe.label ? '<span class="pc-pipe">' + esc(pipe.label) + '</span>' : '') + '</div>'
    + '</div>'
    + '<div class="pc-thumb">' + paperThumb(p) + '</div>'
    + '</div>';
}

function bindPapers(view) {
  view.onclick = (e) => {
    const s = e.target.closest('[data-series]');
    if (s) {
      PAPER_ST.series = s.dataset.series;
      renderPapers(view);
      return;
    }
    const so = e.target.closest('[data-sort]');
    if (so) {
      PAPER_ST.sort = so.dataset.sort;
      renderPapers(view);
      return;
    }
    const card = e.target.closest('[data-paper]');
    if (card) paperDetail(card.dataset.paper);
  };
}

async function paperDetail(pid) {
  let d;
  try { d = await api('/api/papers/' + encodeURIComponent(pid)); }
  catch (e) { toast('打开失败：' + e.message, true); return; }
  const p = d.paper;
  const pipe = d.pipeline || {};
  const rows = [
    ['系列', (PAPER_ST.cat.series.find((s) => s.id === p.series) || {}).cn || p.series],
    ['期刊', p.journal || '待补'],
    ['年月', p.date || '待补'],
    ['分区 / IF', [p.quartile, p.impact ? 'IF ' + p.impact : ''].filter(Boolean).join(' · ') || '待补'],
    ['DOI', p.doi || '待补'],
  ];
  const html = ''
    + '<div style="padding-right:22px">'
    + '<div class="pc-code">' + esc(p.code) + (p.verified ? '' : '<span class="pc-unver">待核</span>') + '</div>'
    + '<b style="font-size:15px;line-height:1.5;display:block;margin-top:4px">' + esc(p.title_en) + '</b>'
    + (p.title_cn ? '<div class="sub" style="margin-top:4px">' + esc(p.title_cn) + '</div>' : '')
    + '</div>'
    + '<div class="kv" style="margin-top:14px">'
    + rows.map(([k, v]) => '<div class="k">' + esc(k) + '</div><div>' + esc(v) + '</div>').join('')
    + '</div>'
    + (p.note ? '<div class="note" style="margin-top:12px"><b>复现要点</b>'
      + '<div class="sub" style="margin-top:4px">' + esc(p.note) + '</div></div>' : '')
    + '<div class="card tight" style="margin-top:12px;box-shadow:none">'
    + '<div class="row spread"><b>复现路径：' + esc(pipe.label || '待配置') + '</b>'
    + (pipe.entry ? '<a class="btn sm" href="#/run/' + encodeURIComponent(pipe.entry) + '">打开流水线</a>' : '')
    + '</div>'
    + '<ol class="pipe-steps">' + (pipe.steps || []).map((s) => '<li>' + esc(s) + '</li>').join('') + '</ol>'
    + (pipe.note ? '<div class="hint" style="margin-top:8px">' + esc(pipe.note) + '</div>' : '')
    + '</div>'
    + (p.verified ? '' : '<div class="hint" style="margin-top:10px">期刊、分区与影响因子来自参考站截图，'
      + '尚未逐条核对原文；引用前请以 DOI 页为准。</div>')
    + '<div class="row" style="margin-top:14px;gap:8px;flex-wrap:wrap">'
    + (p.doi ? '<a class="btn sm" href="https://doi.org/' + esc(p.doi) + '" target="_blank" rel="noopener noreferrer">DOI ↗</a>' : '')
    + '</div>';

  let mask = $('#paper-modal');
  if (!mask) {
    mask = document.createElement('div');
    mask.id = 'paper-modal';
    mask.className = 'cmodal';
    document.body.appendChild(mask);
    mask.addEventListener('click', (e) => { if (e.target === mask) mask.remove(); });
  }
  mask.innerHTML = '<div class="cmodal-box"><button class="cmodal-x" id="paper-modal-x">×</button>'
    + html + '</div>';
  $('#paper-modal-x').onclick = () => mask.remove();
}
