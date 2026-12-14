/* 论文复现：按复现时的顺序排三块。
 *
 *   1. 发起复现：贴链接 / DOI → 先预判能拿到多少内容（/api/repro/preview）→ 再开始。
 *      知网、付费墙、公众号这类拿不到原文的链接不建任务，直接引导上传 PDF。
 *   2. 我的复现：列出复现类任务，页内展开报告与执行步骤，不必跳到工作台。
 *   3. 经典论文参考：作者维护的论文清单 + 对应站内流水线（列表 + 常驻详情）。
 *
 * 诚实边界：期刊/分区/IF 未核对原文的条目标「待核」；预判只说明能拿到的内容层级，
 * 不承诺能复现出原文数值。
 */
'use strict';

const PR = {
  cat: null, series: 'all', sort: 'default', sel: null,
  preview: null, notice: null, starting: false,
  tasks: [], reports: {}, open: null, timer: null,
};

/* 复现步骤，与 app/repro/runner.py 的 build_plan 一一对应 */
const PR_STEPS = {
  parse: '解析来源', structure: '抽取方法学', match: '匹配复现方案',
  outline: '列复现清单', data: '准备数据', pipeline: '跑流水线',
  compare: '核对指标', summary: '出报告',
};
const PR_PATH = {
  full_text: ['parse', 'structure', 'match', 'data', 'pipeline', 'compare', 'summary'],
  abstract: ['parse', 'structure', 'match', 'outline', 'summary'],
  metadata_only: ['parse', 'structure', 'match', 'summary'],
};
const PR_LEVEL = {
  full_text: ['全文', 'ok'], abstract: ['仅摘要', 'warn'],
  metadata_only: ['仅元数据', 'warn'], not_paper: ['无法识别', 'err'],
};
const PR_STATUS = {
  queued: ['排队中', 'wait'], running: ['运行中', 'run'], done: ['已完成', 'ok'],
  failed: ['未完成', 'err'], paused: ['已暂停', 'warn'], cancelled: ['已取消', 'wait'],
  waiting: ['待确认', 'warn'],
};
const PR_CONC = { reproduced: 'ok', rebuilt: 'warn', blocked: 'err' };
const PR_CARET = '<svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor"'
  + ' stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
  + '<path d="M6 3.5 10.5 8 6 12.5"/></svg>';

function prChip(pair) {
  return pair ? '<span class="chip ' + pair[1] + '">' + esc(pair[0]) + '</span>' : '';
}

/* api() 只读 data.error；FastAPI 的 HTTPException 放在 detail 里，这里两种都认 */
async function prSend(path, body, isForm) {
  const opts = { method: 'POST', credentials: 'same-origin', body: isForm ? body : JSON.stringify(body) };
  if (!isForm) opts.headers = { 'Content-Type': 'application/json' };
  const res = await fetch(path, opts);
  let d = {};
  try { d = await res.json(); } catch (e) { d = {}; }
  if (!res.ok || d.ok === false) {
    const det = d.detail;
    throw new Error((typeof det === 'string' ? det : det && det.message) || d.error
      || ('请求失败（' + res.status + '）'));
  }
  return d;
}

Pages.papers = function (view) {
  setTitle('论文复现', '<a href="#/">概览</a> / 论文复现', 'paper');
  view.onclick = null;
  view.onkeydown = null;
  prStopPoll();
  view.innerHTML = ''
    + '<div class="pr">'
    + '  <section class="pr-start" id="pr-start" aria-labelledby="pr-start-h"></section>'
    + '  <section class="pr-sec" aria-labelledby="pr-mine-h">'
    + '    <div class="pr-sec-h"><h2 id="pr-mine-h">我的复现</h2>'
    + '      <span class="sub" id="pr-mine-n"></span>'
    + '      <button class="btn sm ghost" id="pr-refresh" type="button">刷新</button></div>'
    + '    <div id="pr-mine"><div class="pr-empty">载入中…</div></div>'
    + '  </section>'
    + '  <section class="pr-sec" aria-labelledby="pr-ref-h">'
    + '    <div class="pr-sec-h"><h2 id="pr-ref-h">经典论文参考</h2>'
    + '      <span class="sub">看同类论文用站内哪条流水线复现</span></div>'
    + '    <div id="pr-ref"><div class="pr-empty">载入论文清单…</div></div>'
    + '  </section>'
    + '</div>';
  prPaintStart();
  prBind(view);
  prLoadTasks();
  api('/api/papers/catalog').then((c) => { PR.cat = c; prPaintRef(); })
    .catch((e) => {
      $('#pr-ref').innerHTML = '<div class="pr-empty">论文清单载入失败：' + esc(e.message)
        + '。刷新页面重试。</div>';
    });
};

/* 离开本页时停掉轮询：路由切走后 #pr-mine 不存在，继续请求只是浪费 */
function prStopPoll() {
  if (PR.timer) { clearTimeout(PR.timer); PR.timer = null; }
}

/* ============================ 1. 发起复现 ============================ */
function prPaintStart() {
  const host = $('#pr-start');
  if (!host) return;
  const pv = PR.preview;
  host.innerHTML = ''
    + '<h2 id="pr-start-h">复现一篇论文</h2>'
    + '<p class="sub">贴论文链接或 DOI，先检查能拿到全文、摘要还是只有元数据，再决定是否开始。'
    + '知网、万方等需要登录的库，直接上传 PDF。也可以先用本地合成示例熟悉完整流程。</p>'
    + '<div class="pr-demo-link"><span class="sub">本地示例包含推荐、复现步骤、指标报告与下载产物。</span>'
    + '<a class="btn sm" href="#/feed">打开论文推荐示例</a></div>'
    + '<form class="pr-input" id="pr-form" novalidate>'
    + '  <label class="pr-sr" for="pr-url">论文链接或 DOI</label>'
    + '  <input id="pr-url" type="text" autocomplete="off" spellcheck="false"'
    + '    placeholder="https://arxiv.org/abs/2301.12345　或　10.1002/imt2.70185"'
    + '    value="' + esc(pv ? pv.url : '') + '">'
    + '  <button class="btn" type="submit" id="pr-check">检查链接</button>'
    + '</form>'
    + '<div class="pr-or">'
    + '  <label class="pr-drop" id="pr-drop" tabindex="0">'
    + '    <input type="file" id="pr-file" accept="application/pdf,.pdf" hidden>'
    + '    <b>上传论文 PDF</b><span>点击选择或拖入，30MB 以内</span></label>'
    + '  <span class="sub">支持 arXiv、bioRxiv、PMC、PubMed、PDF 直链、DOI</span>'
    + '</div>'
    + prPreviewHtml()
    + prFlowHtml(pv && pv.level);
}

function prPreviewHtml() {
  if (PR.notice) {
    return '<div class="pr-result ' + PR.notice.cls + '" role="status">' + PR.notice.html + '</div>';
  }
  const pv = PR.preview;
  if (!pv) return '';
  if (pv.loading) return '<div class="pr-result" role="status">正在检查链接…</div>';
  const lv = PR_LEVEL[pv.level] || ['未知', 'wait'];
  const meta = [pv.journal, pv.year, pv.doi ? 'DOI ' + pv.doi : ''].filter(Boolean).join('，');
  const can = pv.can_reproduce;
  const blockedKind = pv.kind === 'paywall' || pv.kind === 'secondary';
  let action;
  if (can) {
    action = '<button class="btn primary" type="button" id="pr-go"'
      + (PR.starting ? ' disabled' : '') + '>' + (PR.starting ? '正在创建任务…' : '开始复现') + '</button>';
  } else if (blockedKind || pv.level === 'metadata_only') {
    action = '<button class="btn" type="button" data-pick-pdf>改为上传 PDF</button>';
  } else {
    action = '';
  }
  return '<div class="pr-result ' + (can ? 'ok' : 'warn') + '" role="status">'
    + '<div class="pr-result-main">'
    + '<div class="pr-result-h">' + prChip(lv) + '<b>' + esc(pv.title || '未取到论文标题') + '</b></div>'
    + (meta ? '<div class="sub">' + esc(meta) + '</div>' : '')
    + '<div class="pr-result-tip">' + esc(prLevelTip(pv)) + '</div>'
    + (pv.error ? '<div class="pr-result-err">' + esc(pv.error) + '</div>' : '')
    + '</div>'
    + (action ? '<div class="pr-result-act">' + action + '</div>' : '')
    + '</div>';
}
function prLevelTip(pv) {
  if (pv.kind === 'paywall' || pv.kind === 'secondary') return pv.hint;
  if (pv.level === 'full_text') return '能读到全文：会抽取方法、匹配方案，并用样例数据跑通流水线。';
  if (pv.level === 'abstract') return '只能拿到摘要：会给出可执行的复现清单，但不跑数值。有 PDF 的话上传 PDF 更完整。';
  if (pv.level === 'metadata_only') return '只能拿到标题等元数据，报告不会包含复现结论。建议上传 PDF。';
  return pv.hint || '无法识别为论文链接。';
}

/* 流程条：按预判的内容层级点亮会执行的步骤，没预判时展示全文路径 */
function prFlowHtml(level) {
  const path = PR_PATH[level] || PR_PATH.full_text;
  const all = ['parse', 'structure', 'match', 'data', 'pipeline', 'compare', 'summary'];
  const keys = level === 'abstract' ? path : all;
  const skip = level && PR_PATH[level] ? keys.filter((k) => path.indexOf(k) < 0) : [];
  return '<ol class="pr-flow" aria-label="复现会执行的步骤">'
    + keys.map((k, i) => '<li class="' + (skip.indexOf(k) >= 0 ? 'off' : '') + '">'
      + '<i>' + (i + 1) + '</i><span>' + esc(PR_STEPS[k]) + '</span></li>').join('')
    + '</ol>'
    + (skip.length ? '<div class="pr-flow-note">内容层级不够，灰色步骤不会执行。</div>' : '');
}

async function prCheck() {
  const url = ($('#pr-url').value || '').trim();
  PR.notice = null;
  if (!url) {
    PR.notice = { cls: 'warn', html: '先贴一条论文链接或 DOI。' };
    prPaintStart();
    $('#pr-url').focus();
    return;
  }
  PR.preview = { url, loading: true };
  prPaintStart();
  try {
    const d = await prSend('/api/repro/preview', { url });
    PR.preview = Object.assign({ url }, d);
  } catch (e) {
    PR.preview = null;
    PR.notice = { cls: 'err', html: '检查失败：' + esc(e.message) };
  }
  prPaintStart();
  const go = $('#pr-go');
  if (go) go.focus();
}

async function prStart() {
  const pv = PR.preview;
  if (!pv || PR.starting) return;
  PR.starting = true;
  prPaintStart();
  try {
    const d = await prSend('/api/repro/run', { url: pv.url });
    PR.preview = null;
    PR.notice = { cls: 'ok', html: '已开始复现，进度见下方「我的复现」。' };
    PR.open = d.task_id;
    await prLoadTasks();
  } catch (e) {
    PR.notice = prErrNotice(e);
  }
  PR.starting = false;
  prPaintStart();
}

async function prUpload(file) {
  PR.notice = null;
  if (!file) return;
  if (!/\.pdf$/i.test(file.name) && file.type !== 'application/pdf') {
    PR.notice = { cls: 'err', html: '只能上传 PDF 文件。' };
    prPaintStart();
    return;
  }
  if (file.size > 30 * 1024 * 1024) {
    PR.notice = { cls: 'err', html: 'PDF 超过 30MB，请压缩后再传。' };
    prPaintStart();
    return;
  }
  PR.preview = null;
  PR.notice = { cls: '', html: '正在上传 ' + esc(file.name) + '…' };
  prPaintStart();
  const fd = new FormData();
  fd.append('file', file);
  try {
    const d = await prSend('/api/repro/upload', fd, true);
    PR.notice = { cls: 'ok', html: '已上传 ' + esc(file.name) + '，开始复现，进度见下方「我的复现」。' };
    PR.open = d.task_id;
    await prLoadTasks();
  } catch (e) {
    PR.notice = prErrNotice(e);
  }
  prPaintStart();
}

function prErrNotice(e) {
  const msg = e.message || '';
  if (/登录|401/.test(msg)) {
    return { cls: 'warn', html: '发起复现需要登录，任务和报告会记在你的账号下。'
      + '<a href="/portal.html">去登录</a>' };
  }
  return { cls: 'err', html: '没能开始：' + esc(msg) };
}
/* ============================ 2. 我的复现 ============================ */
function prIsRepro(t) {
  return ((t.title || '') + ' ' + (t.prompt || '')).indexOf('复现') >= 0;
}

async function prLoadTasks() {
  prStopPoll();
  const host = $('#pr-mine');
  if (!host) return;
  try {
    const d = await api('/api/agent/tasks?limit=50');
    PR.tasks = (d.tasks || []).filter(prIsRepro);
  } catch (e) {
    host.innerHTML = '<div class="pr-empty">任务列表载入失败：' + esc(e.message) + '</div>';
    return;
  }
  if (PR.open && !PR.tasks.some((t) => t.id === PR.open)) PR.open = null;
  if (PR.open) await prLoadReport(PR.open);
  prPaintMine();
  const busy = PR.tasks.some((t) => ['queued', 'running', 'waiting'].indexOf(t.status) >= 0);
  if (busy) PR.timer = setTimeout(() => { if ($('#pr-mine')) prLoadTasks(); }, 3000);
}

async function prLoadReport(id) {
  try { PR.reports[id] = await api('/api/repro/' + encodeURIComponent(id)); }
  catch (e) { PR.reports[id] = { error: e.message }; }
}

function prPaintMine() {
  const host = $('#pr-mine');
  if (!host) return;
  const n = $('#pr-mine-n');
  if (n) n.textContent = PR.tasks.length ? '共 ' + PR.tasks.length + ' 条' : '';
  if (!PR.tasks.length) {
    host.innerHTML = '<div class="pr-empty">还没有复现任务。在上面贴一条论文链接，或上传 PDF 开始。</div>';
    return;
  }
  host.innerHTML = '<ul class="pr-tasks">' + PR.tasks.map(prTaskRow).join('') + '</ul>';
}
function prWhen(sec) {
  if (!sec) return '';
  const d = new Date(sec * 1000);
  const pad = (x) => String(x).padStart(2, '0');
  return (d.getMonth() + 1) + '-' + pad(d.getDate()) + ' ' + pad(d.getHours()) + ':' + pad(d.getMinutes());
}

function prTaskRow(t) {
  const open = PR.open === t.id;
  const d = PR.reports[t.id];
  const rep = (d && d.report) || {};
  const st = PR_STATUS[t.status] || [t.status, 'wait'];
  const total = t.steps_total || 0;
  const done = t.steps_done || 0;
  const pct = total ? Math.round(done / total * 100) : 0;
  const running = ['queued', 'running', 'waiting'].indexOf(t.status) >= 0;
  const title = rep.title && rep.title !== '（未提取到标题）' ? rep.title : (t.prompt || t.title || '').replace(/^复现论文：/, '');
  return '<li class="pr-task' + (open ? ' open' : '') + '">'
    + '<button class="pr-task-h" type="button" data-task="' + esc(t.id) + '" aria-expanded="' + open + '">'
    + '<span class="pr-caret">' + PR_CARET + '</span>'
    + '<span class="pr-task-t"><b>' + esc(title || '未命名任务') + '</b>'
    + '<span class="sub">' + esc(prWhen(t.created_at)) + (total ? '，步骤 ' + done + '/' + total : '') + '</span></span>'
    + '<span class="pr-task-s">'
    + (rep.content_level_cn ? '<span class="chip">' + esc(rep.content_level_cn) + '</span>' : '')
    + (rep.conclusion_cn ? '<span class="chip ' + (PR_CONC[rep.conclusion] || 'wait') + '">' + esc(rep.conclusion_cn) + '</span>'
      : prChip(st))
    + '</span>'
    + (running ? '<span class="pr-bar" aria-hidden="true"><i style="width:' + pct + '%"></i></span>' : '')
    + '</button>'
    + (open ? '<div class="pr-task-b">' + prReportHtml(t, d) + '</div>' : '')
    + '</li>';
}

function prReportHtml(t, d) {
  if (!d) return '<div class="pr-empty">载入报告…</div>';
  if (d.error) return '<div class="pr-empty">报告载入失败：' + esc(d.error) + '</div>';
  const rep = d.report || {};
  const steps = d.steps || [];
  const arts = (d.artifacts || []).filter((a) => a.name !== 'source.pdf');
  const m = rep.methods || {};
  const arr = (v) => (Array.isArray(v) ? v.join('、') : (v || ''));
  const kv = [
    ['研究设计', arr(m.design)], ['样本量', m.n_patients], ['数据模态', arr(m.modality)],
    ['建模方法', arr(m.models)], ['评价指标', arr(m.metrics)], ['期刊 / 年份', rep.venue],
    ['DOI', rep.doi], ['PMID', rep.pmid],
  ].filter((r) => r[1]);
  const stIco = { ok: 'ok', failed: 'err', running: 'run', waiting: 'warn', skipped: 'wait' };

  const stepsHtml = '<ol class="pr-steps">' + steps.map((s) => '<li class="' + (stIco[s.status] || 'wait') + '">'
    + '<b>' + esc(s.name) + '</b>'
    + (s.error ? '<span class="pr-step-err">' + esc(s.error) + '</span>' : '')
    + '</li>').join('') + '</ol>';

  if (!rep.conclusion) {
    return '<div class="pr-rep">'
      + '<div class="pr-rep-side"><h3>执行步骤</h3>' + (steps.length ? stepsHtml : '<div class="sub">等待开始…</div>') + '</div>'
      + '<div class="pr-rep-main"><div class="pr-empty">复现进行中，报告会在最后一步生成。</div></div>'
      + '</div>';
  }
  return '<div class="pr-rep">'
    + '<div class="pr-rep-main">'
    + (rep.blocking_reason ? '<div class="pr-block">' + esc(rep.blocking_reason) + '</div>' : '')
    + (rep.solution ? '<div class="pr-rep-row"><h3>复现方案</h3><p><b>方案 ' + esc(rep.solution.no) + '</b>：'
      + esc(rep.solution.design || '') + '</p>'
      + (rep.solution_reason ? '<p class="sub">' + esc(rep.solution_reason) + '</p>' : '') + '</div>' : '')
    + (kv.length ? '<div class="pr-rep-row"><h3>方法学要点</h3><dl class="pr-kv">'
      + kv.map((r) => '<dt>' + esc(r[0]) + '</dt><dd>' + esc(r[1]) + '</dd>').join('') + '</dl></div>' : '')
    + (rep.key_metrics && rep.key_metrics.auc != null ? '<div class="pr-metric"><b>' + esc(rep.key_metrics.auc) + '</b>'
      + '<span>样例数据上的 AUC（验证集 n=' + esc(rep.key_metrics.n_test) + '）。没有原文数据，不能与原文数值直接比较。</span></div>' : '')
    + ((rep.open_issues || []).length ? '<div class="pr-rep-row"><h3>未解决的问题</h3><ul class="pr-issues">'
      + rep.open_issues.map((x) => '<li>' + esc(x) + '</li>').join('') + '</ul></div>' : '')
    + ((rep.next_steps || []).length ? '<div class="pr-rep-row"><h3>下一步</h3><ul class="pr-next">'
      + rep.next_steps.map((x) => '<li>' + esc(x) + '</li>').join('') + '</ul></div>' : '')
    + '</div>'
    + '<div class="pr-rep-side">'
    + '<h3>执行步骤</h3>' + stepsHtml
    + (arts.length ? '<h3>产物</h3><ul class="pr-arts">' + arts.map((a) => '<li><a href="' + esc(a.url)
      + '" target="_blank" rel="noopener">' + esc(a.name) + '</a></li>').join('') + '</ul>' : '')
    + '<a class="btn sm" href="#/studio?task=' + encodeURIComponent(t.id) + '">在工作台打开</a>'
    + '</div>'
    + '</div>';
}
/* ============================ 3. 经典论文参考 ============================ */
function prRefList() {
  const c = PR.cat;
  let list = (c.papers || []).slice();
  if (PR.series !== 'all') list = list.filter((p) => p.series === PR.series);
  if (PR.sort === 'newest') list.sort((a, b) => String(b.date).localeCompare(String(a.date)));
  if (PR.sort === 'impact') list.sort((a, b) => (b.impact || 0) - (a.impact || 0));
  return list;
}

function prPaintRef() {
  const host = $('#pr-ref');
  if (!host || !PR.cat) return;
  const c = PR.cat;
  const list = prRefList();
  if (!list.some((p) => p.id === PR.sel)) PR.sel = list.length ? list[0].id : null;
  /* 0 条的系列不出现：空筛选项只会让人点进去扑空 */
  const series = (c.series || []).filter((s) => s.count > 0);
  const chip = (attr, val, on, label, n) => '<button type="button" class="pchip' + (on ? ' on' : '')
    + '" ' + attr + '="' + esc(val) + '" aria-pressed="' + on + '">' + esc(label)
    + (n != null ? '<i>' + n + '</i>' : '') + '</button>';
  host.innerHTML = ''
    + '<div class="pr-ref-bar">'
    + '  <div class="prow" role="group" aria-label="按系列筛选">'
    + chip('data-series', 'all', PR.series === 'all', '全部', c.n_total)
    + series.map((s) => chip('data-series', s.id, PR.series === s.id, s.cn, s.count)).join('')
    + '  </div>'
    + '  <div class="prow" role="group" aria-label="排序">'
    + [['default', '综合'], ['newest', '最新'], ['impact', '影响因子']]
      .map(([k, cn]) => chip('data-sort', k, PR.sort === k, cn)).join('')
    + '  </div>'
    + '</div>'
    + (list.length
      ? '<div class="pr-ref">'
        + '<ul class="pr-plist" role="listbox" aria-label="论文列表">' + list.map(prPaperRow).join('') + '</ul>'
        + '<div class="pr-pdetail" id="pr-pdetail" aria-live="polite">' + prPaperDetail(PR.sel) + '</div>'
        + '</div>'
      : '<div class="pr-empty">这个系列还没有条目。</div>');
}

function prPaperRow(p) {
  const on = PR.sel === p.id;
  const meta = [p.journal, p.date, p.quartile, p.impact ? 'IF ' + p.impact : ''].filter(Boolean).join('，');
  return '<li role="option" aria-selected="' + on + '">'
    + '<button type="button" class="pr-prow' + (on ? ' on' : '') + '" data-paper="' + esc(p.id) + '">'
    + '<span class="pr-prow-code">' + esc(p.code) + (p.verified ? '' : '<span class="pc-unver">待核</span>') + '</span>'
    + '<b>' + esc(p.title_en) + '</b>'
    + '<span class="sub">' + esc(meta) + '</span>'
    + '</button></li>';
}

function prPaperDetail(pid) {
  const c = PR.cat;
  const p = (c.papers || []).find((x) => x.id === pid);
  if (!p) return '<div class="pr-empty">从左边选一篇论文。</div>';
  const pipe = (c.pipelines || {})[p.series] || {};
  const ser = (c.series || []).find((s) => s.id === p.series);
  const rows = [
    ['系列', ser ? ser.cn : p.series], ['期刊', p.journal || '待补'], ['年月', p.date || '待补'],
    ['分区 / IF', [p.quartile, p.impact ? 'IF ' + p.impact : ''].filter(Boolean).join('，') || '待补'],
    ['DOI', p.doi || '待补'],
  ];
  return ''
    + '<div class="pr-pd-h">'
    + '<div class="pr-prow-code">' + esc(p.code) + (p.verified ? '' : '<span class="pc-unver">待核</span>') + '</div>'
    + '<h3>' + esc(p.title_en) + '</h3>'
    + (p.title_cn && p.title_cn !== p.code ? '<p class="sub">' + esc(p.title_cn) + '</p>' : '')
    + ((p.tags || []).length ? '<div class="pc-tags">' + p.tags.map((t) => '<span class="pc-tag">' + esc(t) + '</span>').join('') + '</div>' : '')
    + '</div>'
    + '<dl class="pr-kv">' + rows.map((r) => '<dt>' + esc(r[0]) + '</dt><dd>' + esc(r[1]) + '</dd>').join('') + '</dl>'
    + '<div class="pr-pipe">'
    + '<div class="pr-pipe-h"><b>复现路径：' + esc(pipe.label || '待配置') + '</b>'
    + (pipe.entry ? '<a class="btn sm primary" href="#/run/' + encodeURIComponent(pipe.entry) + '">打开流水线</a>' : '')
    + '</div>'
    + ((pipe.steps || []).length ? '<ol class="pr-pipe-steps">' + pipe.steps.map((s) => '<li>' + esc(s) + '</li>').join('') + '</ol>' : '')
    + (pipe.note ? '<p class="pr-pipe-note">' + esc(pipe.note) + '</p>' : '')
    + '</div>'
    + (p.note ? '<div class="pr-pd-note"><b>复现要点</b><p>' + esc(p.note) + '</p></div>' : '')
    + (p.verified ? '' : '<p class="hint">期刊、分区与影响因子尚未逐条核对原文，引用前请以 DOI 页为准。</p>')
    + (p.doi ? '<a class="btn sm" href="https://doi.org/' + encodeURIComponent(p.doi).replace(/%2F/g, '/')
      + '" target="_blank" rel="noopener noreferrer">打开 DOI 页</a>' : '');
}

/* ============================ 事件 ============================ */
/* 监听挂在 .pr 根节点上：#view 跨路由复用，往它身上 addEventListener 会每进一次页面多叠一份，
 * 结果是一次上传发两个任务。.pr 每次进页面都重建，旧监听随旧节点一起丢掉。 */
function prBind(view) {
  const root = $('.pr', view);
  root.addEventListener('submit', (e) => {
    if (e.target.id === 'pr-form') { e.preventDefault(); prCheck(); }
  });
  root.addEventListener('change', (e) => {
    if (e.target.id === 'pr-file') { prUpload(e.target.files[0]); e.target.value = ''; }
  });
  root.addEventListener('input', (e) => {
    /* 改了链接，旧的预判就不再对应它，清掉以免点到「开始复现」跑的是上一条。
     * 只删结果块、重画流程条，不重画输入框：重画会让正在打字的光标丢失。 */
    if (e.target.id !== 'pr-url' || !PR.preview || PR.preview.loading) return;
    if (e.target.value.trim() === PR.preview.url) return;
    PR.preview = null;
    PR.notice = null;
    ['.pr-result', '.pr-flow-note'].forEach((sel) => { const n = $('#pr-start ' + sel); if (n) n.remove(); });
    const f = $('#pr-start .pr-flow');
    if (f) f.outerHTML = prFlowHtml(null);
  });
  ['dragenter', 'dragover'].forEach((ev) => root.addEventListener(ev, (e) => {
    const d = e.target.closest && e.target.closest('#pr-drop');
    if (d) { e.preventDefault(); d.classList.add('hover'); }
  }));
  ['dragleave', 'drop'].forEach((ev) => root.addEventListener(ev, (e) => {
    const d = e.target.closest && e.target.closest('#pr-drop');
    if (!d) return;
    e.preventDefault();
    d.classList.remove('hover');
    if (ev === 'drop' && e.dataTransfer.files.length) prUpload(e.dataTransfer.files[0]);
  }));
  view.onkeydown = (e) => {
    if ((e.key === 'Enter' || e.key === ' ') && e.target.id === 'pr-drop') {
      e.preventDefault();
      $('#pr-file').click();
    }
  };
  view.onclick = async (e) => {
    if (e.target.closest('#pr-go')) { prStart(); return; }
    if (e.target.closest('[data-pick-pdf]')) { $('#pr-file').click(); return; }
    if (e.target.closest('#pr-refresh')) { prLoadTasks(); return; }
    const tk = e.target.closest('[data-task]');
    if (tk) {
      const id = tk.dataset.task;
      PR.open = PR.open === id ? null : id;
      prPaintMine();
      if (PR.open && !PR.reports[id]) { await prLoadReport(id); prPaintMine(); }
      return;
    }
    const s = e.target.closest('[data-series]');
    if (s) { PR.series = s.dataset.series; prPaintRef(); return; }
    const so = e.target.closest('[data-sort]');
    if (so) { PR.sort = so.dataset.sort; prPaintRef(); return; }
    const pp = e.target.closest('[data-paper]');
    if (pp) {
      PR.sel = pp.dataset.paper;
      prPaintRef();
      /* 窄屏下详情在列表下方，选中后滚过去，不然看起来像没反应 */
      if (window.matchMedia('(max-width: 900px)').matches) {
        const d = $('#pr-pdetail');
        if (d) d.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    }
  };
}
