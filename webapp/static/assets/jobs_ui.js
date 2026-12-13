/* 运行记录（#/jobs）新版。
 *
 * 原来只列科研工具的运行（/api/caps/jobs），工作台里智能体跑的任务看不到，
 * 用户在这里找不到自己昨天交的任务。现在两类合在一条时间线里：
 *   智能体任务  /api/agent/tasks   → 打开回到工作台对应任务
 *   工具运行    /api/caps/jobs     → 打开结果页
 * 版式按工作流：先看有没有在跑的、失败的（概况）→ 按类型 / 状态筛 → 按天分组的列表 → 打开。
 */
'use strict';

const JobsUI = { rows: [], kind: 'all', status: 'all', q: '', timer: null };

const JOB_ST = {
  queued: ['排队中', 'wait', 'live'], running: ['运行中', 'run', 'live'], waiting: ['待确认', 'warn', 'live'],
  done: ['已完成', 'ok', 'ok'], succeeded: ['已完成', 'ok', 'ok'],
  failed: ['失败', 'err', 'err'], error: ['失败', 'err', 'err'],
  paused: ['已暂停', 'warn', 'stop'], cancelled: ['已取消', 'wait', 'stop'],
};

function jEsc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
function jIcon(n, s) { return window.KWF ? KWF.icon(n, s || 18) : ''; }
function jDur(sec) {
  if (sec == null || isNaN(sec)) return '—';
  const s = Math.max(0, Number(sec));
  if (s < 60) return s.toFixed(1) + ' 秒';
  if (s < 3600) return Math.floor(s / 60) + ' 分 ' + Math.round(s % 60) + ' 秒';
  return Math.floor(s / 3600) + ' 小时 ' + Math.round((s % 3600) / 60) + ' 分';
}
function jTime(ts) {
  if (!ts) return '';
  const d = new Date(ts * 1000);
  return String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0');
}
function jDay(ts) {
  const d = new Date((ts || 0) * 1000);
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const that = new Date(d); that.setHours(0, 0, 0, 0);
  const diff = Math.round((today - that) / 86400000);
  if (diff === 0) return '今天';
  if (diff === 1) return '昨天';
  return d.toLocaleDateString('zh-CN', { month: 'long', day: 'numeric', weekday: 'short' });
}

function jNormalize(tasks, jobs) {
  const a = (tasks || []).map((t) => ({
    kind: 'agent', id: t.id, title: t.title || (t.prompt || '').slice(0, 40) || '未命名任务',
    sub: (t.steps_done != null ? t.steps_done + ' / ' + (t.steps_total || t.steps_done) + ' 步' : '')
      + (t.compute_spent ? ' · 消耗 ' + t.compute_spent : '') + (t.model ? ' · ' + t.model : ''),
    status: t.status, at: t.created_at,
    dur: t.started_at ? ((t.ended_at || Date.now() / 1000) - t.started_at) : null,
    err: t.error || '', href: '#/studio?task=' + encodeURIComponent(t.id),
  }));
  const b = (jobs || []).map((j) => {
    const m = j.metrics || {};
    const keys = Object.keys(m).slice(0, 3).map((k) => k + ' ' + (typeof m[k] === 'number'
      ? (Math.abs(m[k]) < 1 && m[k] !== 0 ? m[k].toFixed(3) : m[k]) : m[k])).join(' · ');
    return {
      kind: 'tool', id: j.id, title: j.title || j.gap || j.target || '工具运行',
      sub: [j.code, keys].filter(Boolean).join(' · '), status: j.status, at: j.created, dur: j.elapsed,
      err: '', href: j.kind === 'gap' ? '#/gap/' + encodeURIComponent(j.gap) : '#/run/' + encodeURIComponent(j.target || ''),
    };
  });
  return a.concat(b).sort((x, y) => (y.at || 0) - (x.at || 0));
}

async function jLoad() {
  const [t, j] = await Promise.all([
    api('/api/agent/tasks?limit=200').catch(() => ({ tasks: [] })),
    api('/api/caps/jobs?kind=all').catch(() => ({ jobs: [] })),
  ]);
  JobsUI.rows = jNormalize(t.tasks || [], j.jobs || []);
  App.jobs = j.jobs || [];
}

function jFiltered() {
  const q = JobsUI.q.toLowerCase();
  return JobsUI.rows.filter((r) => (JobsUI.kind === 'all' || r.kind === JobsUI.kind)
    && (JobsUI.status === 'all' || (JOB_ST[r.status] || [])[2] === JobsUI.status)
    && (!q || (r.title + ' ' + r.sub).toLowerCase().includes(q)));
}

function jPaintKpi() {
  const host = document.getElementById('jb-kpi');
  if (!host) return;
  const rows = JobsUI.rows;
  const grp = (g) => rows.filter((r) => (JOB_ST[r.status] || [])[2] === g).length;
  const week = rows.filter((r) => r.at > Date.now() / 1000 - 7 * 86400).length;
  const cards = [
    ['live', '进行中', grp('live'), '排队、运行、待确认', 'run'],
    ['ok', '已完成', grp('ok'), '近 7 天共 ' + week + ' 次运行', 'ok'],
    ['err', '失败', grp('err'), grp('err') ? '点开看原因，可在工作台重跑' : '没有失败', 'err'],
    ['all', '全部记录', rows.length, '智能体 ' + rows.filter((r) => r.kind === 'agent').length
      + ' · 工具 ' + rows.filter((r) => r.kind === 'tool').length, ''],
  ];
  host.innerHTML = cards.map(([k, name, n, s, tone]) => '<button type="button" class="jb-kpi' + (tone ? ' t-' + tone : '')
    + (JobsUI.status === k ? ' on' : '') + '" data-st="' + k + '"><span>' + name + '</span><b>' + n + '</b><small>'
    + jEsc(s) + '</small></button>').join('');
  host.querySelectorAll('[data-st]').forEach((b) => {
    b.onclick = () => { JobsUI.status = b.dataset.st; jPaint(); };
  });
}

function jRow(r) {
  const st = JOB_ST[r.status] || [r.status || '未知', 'wait', 'stop'];
  return '<a class="jb-row s-' + st[2] + '" href="' + r.href + '">'
    + '<span class="jb-ic k-' + r.kind + '">' + jIcon(r.kind === 'agent' ? 'studio' : 'tools', 18) + '</span>'
    + '<span class="jb-t"><b>' + jEsc(r.title) + '</b><small>'
    + (r.kind === 'agent' ? '智能体任务' : '工具运行') + (r.sub ? ' · ' + jEsc(r.sub) : '') + '</small>'
    + (r.err ? '<em>' + jEsc(String(r.err).slice(0, 140)) + '</em>' : '') + '</span>'
    + '<span class="jb-st"><span class="chip ' + st[1] + '">' + st[0] + '</span></span>'
    + '<span class="jb-dur">' + jDur(r.dur) + '</span>'
    + '<span class="jb-at">' + jTime(r.at) + '</span>'
    + '<span class="jb-go" aria-hidden="true">打开</span></a>';
}

function jPaintList() {
  const host = document.getElementById('jb-list');
  if (!host) return;
  const rows = jFiltered();
  const cnt = document.getElementById('jb-count');
  if (cnt) cnt.textContent = rows.length + ' 条';
  if (!rows.length) {
    host.innerHTML = '<div class="jb-empty"><b>' + (JobsUI.rows.length ? '没有符合筛选条件的记录' : '还没有运行记录')
      + '</b><p>' + (JobsUI.rows.length ? '换个筛选或清空搜索。'
        : '在科研工作台交一个任务，或在技能市场的分析工具里运行一次，记录会出现在这里。') + '</p>'
      + (JobsUI.rows.length ? '' : '<a class="btn primary" href="#/studio">去科研工作台</a>') + '</div>';
    return;
  }
  const groups = [];
  rows.forEach((r) => {
    const d = jDay(r.at);
    const g = groups[groups.length - 1];
    if (g && g.day === d) g.rows.push(r); else groups.push({ day: d, rows: [r] });
  });
  host.innerHTML = groups.map((g) => '<section class="jb-day"><h4>' + jEsc(g.day) + '<i>' + g.rows.length + '</i></h4>'
    + '<div class="jb-card">' + g.rows.map(jRow).join('') + '</div></section>').join('');
}

function jPaint() {
  jPaintKpi();
  document.querySelectorAll('#jb-kinds [data-k]').forEach((b) => b.classList.toggle('on', b.dataset.k === JobsUI.kind));
  jPaintList();
}

Pages.jobs = async function (view) {
  setTitle('运行记录', '<a href="#/">科研工作台</a> / 5 · 产出与归档 / 运行记录', 'jobs');
  view.innerHTML = '<div class="jb">'
    + '<p class="jb-lead">智能体任务和工具的每一次运行都留在这里，带输入、产物和耗时。点任一条回到当时的结果。</p>'
    + '<div class="jb-kpis" id="jb-kpi"></div>'
    + '<div class="jb-bar"><div class="jb-kinds" id="jb-kinds" role="group" aria-label="记录类型">'
    + [['all', '全部'], ['agent', '智能体任务'], ['tool', '工具运行']].map(([k, n]) =>
      '<button type="button" data-k="' + k + '"' + (k === JobsUI.kind ? ' class="on"' : '') + '>' + n + '</button>').join('')
    + '</div><input id="jb-q" type="search" placeholder="搜索任务名称或指标" value="' + jEsc(JobsUI.q) + '">'
    + '<span class="jb-count" id="jb-count"></span>'
    + '<button type="button" class="btn sm" id="jb-refresh">刷新</button></div>'
    + '<div id="jb-list"><div class="jb-empty">读取中…</div></div>'
    + '<p class="jb-foot">工具运行的元数据在 <code>webapp/var/gap_jobs/</code>，产物在 <code>_data/_outputs/runs/</code>；'
    + '服务重启后记录仍在。</p></div>';
  view.querySelectorAll('#jb-kinds [data-k]').forEach((b) => {
    b.onclick = () => { JobsUI.kind = b.dataset.k; jPaint(); };
  });
  const q = view.querySelector('#jb-q');
  q.oninput = () => { clearTimeout(q._t); q._t = setTimeout(() => { JobsUI.q = q.value.trim(); jPaintList(); }, 200); };
  view.querySelector('#jb-refresh').onclick = async () => { await jLoad(); jPaint(); };
  await jLoad();
  jPaint();
  // 有在跑的任务时每 10 秒刷新一次；离开页面即停
  clearInterval(JobsUI.timer);
  JobsUI.timer = setInterval(async () => {
    if (!document.getElementById('jb-list')) { clearInterval(JobsUI.timer); return; }
    if (!JobsUI.rows.some((r) => (JOB_ST[r.status] || [])[2] === 'live')) return;
    await jLoad(); jPaint();
  }, 10000);
};
