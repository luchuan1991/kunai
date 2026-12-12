/* 论文推荐与推送（#/feed）。
 *
 * 三块内容：
 *   ① 我的研究方向（5 个关键词，可就地修改）
 *   ② 今日推荐 / 推送箱（点开进详情）
 *   ③ 一键复现任务列表（状态 + 失败原因 + 重试）
 *
 * 为什么把"改关键词"放在这一页而不是账户页：用户看到推荐不相关时，
 * 第一反应是"我要改方向"，这时候让他跳去账户页找半天，他就直接走了。
 */
'use strict';

const FeedStore = {
  keywords: [],
  settings: null,
  inbox: [],
  jobs: [],
  errorCatalog: {},
  tab: 'inbox',
  loaded: false,
};

function fEsc(s) {
  return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

Pages.feed = async function (view) {
  setTitle('论文推荐', '首页', 'paper');
  view.onclick = null;
  view.innerHTML = ''
    + '<div class="fd-wrap">'
    + '  <header class="fd-head">'
    + '    <div><h2>论文推荐与推送</h2>'
    + '      <p class="sub">按你的研究方向每天推荐最新论文；对话里提到相关主题也会即时推一篇。</p></div>'
    + '    <button class="btn sm ghost" id="fd-set">推送设置</button>'
    + '  </header>'
    + '  <section class="fd-kw" id="fd-kw"></section>'
    + '  <div class="fd-tabs" id="fd-tabs"></div>'
    + '  <div id="fd-body"></div>'
    + '</div>';
  document.getElementById('fd-set').onclick = fSettingsDialog;
  await fLoad();
};

async function fLoad() {
  try {
    const [p, inbox, jobs] = await Promise.all([
      api('/api/profile'),
      api('/api/feed/inbox?limit=40'),
      api('/api/repro1click'),
    ]);
    FeedStore.keywords = (p.profile && p.profile.keywords) || [];
    FeedStore.settings = p.settings;
    FeedStore.inbox = inbox.items || [];
    FeedStore.jobs = jobs.jobs || [];
    FeedStore.errorCatalog = jobs.error_catalog || {};
  } catch (e) {
    toast(e.message, true);
  }
  FeedStore.loaded = true;
  fPaintKeywords();
  fPaintTabs();
  fPaintBody();
}

function fPaintKeywords() {
  const host = document.getElementById('fd-kw');
  if (!host) return;
  const kws = FeedStore.keywords;
  host.innerHTML = '<div class="fd-kw-h"><b>我的研究方向</b>'
    + '<span>' + (kws.length === 5 ? '已设置 5 个' : '还需设置 ' + (5 - kws.length) + ' 个')
    + ' · 直接改完点保存</span></div>'
    + '<div class="fd-kw-row">'
    + Array.from({ length: 5 }, (_, i) => '<input class="fd-kw-i" data-i="' + i
      + '" value="' + fEsc(kws[i] || '') + '" placeholder="关键词 ' + (i + 1) + '">').join('')
    + '<button class="btn sm primary" id="fd-kw-save">保存</button></div>'
    + '<div class="hint" id="fd-kw-hint"></div>';
  document.getElementById('fd-kw-save').onclick = async () => {
    const vals = Array.from(document.querySelectorAll('.fd-kw-i')).map((i) => i.value.trim())
      .filter(Boolean);
    const hint = document.getElementById('fd-kw-hint');
    try {
      const d = await api('/api/profile', {
        method: 'PUT', body: JSON.stringify({ keywords: vals }),
      });
      FeedStore.keywords = d.keywords;
      if (hint) {
        hint.style.color = 'var(--ok)';
        hint.textContent = '已保存' + ((d.notes || []).length ? '：' + d.notes.join('；') : '');
      }
      fPaintKeywords();
    } catch (e) {
      if (hint) { hint.style.color = 'var(--err)'; hint.textContent = e.message; }
    }
  };
}

function fPaintTabs() {
  const host = document.getElementById('fd-tabs');
  const tabs = [['inbox', '推送箱 (' + FeedStore.inbox.length + ')'],
    ['jobs', '复现记录 (' + FeedStore.jobs.length + ')']];
  host.innerHTML = tabs.map(([k, cn]) => '<button class="fd-tab'
    + (FeedStore.tab === k ? ' on' : '') + '" data-k="' + k + '">' + cn + '</button>').join('');
  host.querySelectorAll('.fd-tab').forEach((b) => {
    b.onclick = () => { FeedStore.tab = b.dataset.k; fPaintTabs(); fPaintBody(); };
  });
}

function fPaintBody() {
  const host = document.getElementById('fd-body');
  if (!host) return;
  if (!FeedStore.loaded) { host.innerHTML = '<div class="empty">加载中…</div>'; return; }
  host.innerHTML = FeedStore.tab === 'inbox' ? fInbox() : fJobs();
  fBind();
}

function fInbox() {
  if (!FeedStore.keywords.length) {
    return '<div class="empty">还没设置研究方向。先在上面填 5 个关键词，'
      + '我们才知道该推什么。</div>';
  }
  const s = FeedStore.settings || {};
  if (!s.enabled) {
    return '<div class="empty">推送已关闭（可在右上角「推送设置」里打开）。'
      + '</div>' + (FeedStore.inbox.length ? fList() : '');
  }
  return (FeedStore.inbox.length ? fList()
    : '<div class="empty">今天还没有推荐。点下面按钮拉一批最新的。</div>')
    + '<div class="fd-actions"><button class="btn sm primary" id="fd-refresh">'
    + '拉取今日推荐</button></div>';
}

function fList() {
  return '<div class="fd-list">' + FeedStore.inbox.map((p) => '<div class="fd-item'
    + (p.status === 'unread' ? ' unread' : '') + '" data-paper="' + p.paper_id + '">'
    + '<div class="fd-item-h"><b>' + fEsc(p.title) + '</b>'
    + (p.status === 'unread' ? '<i class="fd-dot"></i>' : '') + '</div>'
    + '<div class="fd-item-m">' + fEsc(p.journal || '') + (p.year ? ' · ' + p.year : '')
    + (p.reason_tag ? ' · 命中：' + fEsc(p.reason_tag) : '') + '</div>'
    + '<div class="fd-item-a"><button class="btn sm ghost" data-repro="' + p.paper_id
    + '">一键复现</button>'
    + '<button class="btn sm ghost" data-dismiss="' + p.id + '">不感兴趣</button></div>'
    + '</div>').join('') + '</div>';
}

function fJobs() {
  if (!FeedStore.jobs.length) return '<div class="empty">还没有复现记录。</div>';
  return '<div class="fd-list">' + FeedStore.jobs.map((j) => {
    const cls = j.status === 'done' ? 'ok' : j.status === 'failed' ? 'err' : 'run';
    const cn = { queued: '排队中', running: '执行中', done: '已完成', failed: '失败' }[j.status]
      || j.status;
    return '<div class="fd-job"><div class="fd-job-h">'
      + '<span class="chip ' + cls + '">' + cn + '</span>'
      + '<b>' + fEsc(j.url).slice(0, 70) + '</b></div>'
      + (j.conclusion ? '<div class="fd-job-c">结论：'
        + fEsc(({ reproduced: '已复现（数值对齐）', rebuilt: '已按方法学重建（数值不对齐）',
          blocked: '未完成：缺少必要条件' })[j.conclusion] || j.conclusion) + '</div>' : '')
      + (j.err_code ? '<div class="fd-job-e">' + fEsc(j.err_cn || j.err_code)
        + (j.err_advice ? ' · ' + fEsc(j.err_advice) : '') + '</div>' : '')
      + '<div class="fd-job-a"><button class="btn sm ghost" data-jview="' + j.id
      + '">查看轨迹</button>'
      + (j.retryable ? '<button class="btn sm primary" data-jretry="' + j.id
        + '">重试</button>' : '')
      + '</div></div>';
  }).join('') + '</div>';
}

function fBind() {
  const $$ = (s) => Array.from(document.querySelectorAll(s));
  $$('[data-paper]').forEach((el) => {
    el.onclick = (e) => {
      if (e.target.closest('button')) return;
      fPaper(+el.dataset.paper);
    };
  });
  $$('[data-repro]').forEach((b) => {
    b.onclick = (e) => { e.stopPropagation(); fOneClick(+b.dataset.repro); };
  });
  $$('[data-dismiss]').forEach((b) => {
    b.onclick = async (e) => {
      e.stopPropagation();
      try {
        await api('/api/feed/' + b.dataset.dismiss + '/mark',
          { method: 'POST', body: JSON.stringify({ status: 'dismissed' }) });
        b.closest('.fd-item').style.opacity = '.45';
        toast('已标记不感兴趣');
      } catch (err) { toast(err.message, true); }
    };
  });
  $$('[data-jretry]').forEach((b) => {
    b.onclick = () => {
      const j = FeedStore.jobs.find((x) => x.id === +b.dataset.jretry);
      if (j) fOneClick(j.paper_id, j.id);
    };
  });
  $$('[data-jview]').forEach((b) => {
    b.onclick = () => fJob(+b.dataset.jview);
  });
  const rf = document.getElementById('fd-refresh');
  if (rf) {
    rf.onclick = async () => {
      rf.disabled = true;
      try {
        const d = await api('/api/feed/daily?force=1', { method: 'POST' });
        toast(d.pushed ? ('推了 ' + d.pushed + ' 篇') : (d.reason || '没有新论文'));
        await fLoad();
      } catch (e) { toast(e.message, true); rf.disabled = false; }
    };
  }
}

/* ---------------- 论文详情 + 一键复现 ---------------- */
async function fPaper(paperId) {
  try {
    const d = await api('/api/feed/paper/' + paperId);
    const p = d.paper;
    fModal('<h2>' + fEsc(p.title) + '</h2>'
      + '<p class="sub">' + fEsc(p.journal || '') + (p.year ? ' · ' + p.year : '')
      + (p.doi ? ' · DOI ' + fEsc(p.doi) : '') + '</p>'
      + '<div class="fd-abs">' + fEsc(p.abstract || '（无摘要）') + '</div>'
      + '<div class="row" style="margin-top:12px">'
      + '<button class="btn primary" id="fd-d-repro">一键复现</button>'
      + '<a class="btn ghost" href="' + fEsc(p.url || '#') + '" target="_blank"'
      + ' rel="noopener">打开原文</a></div>'
      + ((d.repro_jobs || []).length ? '<h4 style="margin:14px 0 6px">本论文的复现记录</h4>'
        + d.repro_jobs.map((j) => '<div class="fd-job-s">' + fEsc(j.status)
          + (j.err_cn ? ' · ' + fEsc(j.err_cn) : '') + '</div>').join('') : ''));
    document.getElementById('fd-d-repro').onclick = () => fOneClick(paperId);
  } catch (e) { toast(e.message, true); }
}

async function fOneClick(paperId, retryJobId) {
  const box = document.getElementById('fd-modal');
  if (box) box.hidden = true;
  toast('已提交复现，可在「复现记录」看进度');
  try {
    const d = await api('/api/repro1click/run', {
      method: 'POST',
      body: JSON.stringify({ paper_id: paperId, retry_job_id: retryJobId || 0 }),
    });
    if (d.job && d.job.status === 'failed') {
      toast(d.job.err_cn + '：' + (d.job.err_advice || ''), true);
    }
    FeedStore.tab = 'jobs';
    await fLoad();
    // 起轮询：用户不会手动刷新，任务完成后要自己冒出来
    fPoll(d.job.id);
  } catch (e) { toast(e.message, true); }
}

async function fPoll(jobId) {
  for (let i = 0; i < 90; i++) {
    await new Promise((r) => setTimeout(r, 1500));
    let d;
    try { d = await api('/api/repro1click/' + jobId); } catch (e) { return; }
    if (d.job.status === 'done' || d.job.status === 'failed') {
      toast(d.job.status === 'done' ? '复现完成' : ('复现失败：' + (d.job.err_cn || '')),
        d.job.status !== 'done');
      await fLoad();
      return;
    }
  }
}

async function fJob(jobId) {
  try {
    const d = await api('/api/repro1click/' + jobId);
    const j = d.job;
    fModal('<h2>复现轨迹</h2>'
      + '<div class="fd-kv"><span>状态</span><b>' + fEsc(j.status) + '</b></div>'
      + (j.conclusion ? '<div class="fd-kv"><span>结论</span><b>' + fEsc(j.conclusion) + '</b></div>' : '')
      + (j.err_code ? '<div class="fd-kv"><span>失败原因</span><b>' + fEsc(j.err_cn || j.err_code)
        + '</b></div><div class="hint">' + fEsc(j.err_advice || '') + '</div>' : '')
      + '<h4 style="margin:12px 0 6px">执行步骤</h4>'
      + (d.steps || []).map((s) => '<div class="fd-step ' + (s.status === 'ok' ? 'ok'
        : s.status === 'failed' ? 'err' : 'run') + '"><b>' + fEsc(s.name) + '</b>'
        + '<span>' + fEsc(s.status) + '</span></div>').join('')
      + ((d.artifacts || []).length ? '<h4 style="margin:12px 0 6px">产物</h4>'
        + d.artifacts.map((a) => '<a href="' + a.url + '?download=1" class="fd-art">'
          + fEsc(a.name) + '</a>').join('') : ''));
  } catch (e) { toast(e.message, true); }
}

/* ---------------- 推送设置 ---------------- */
function fSettingsDialog() {
  const s = FeedStore.settings || {};
  fModal('<h2>推送设置</h2>'
    + '<div class="fd-form">'
    + '<label class="fd-chk"><input type="checkbox" id="fd-s-en"'
    + (s.enabled ? ' checked' : '') + '> 开启每日论文推送</label>'
    + '<label>接收渠道</label>'
    + '<div class="fd-ch"><label><input type="checkbox" id="fd-s-inbox"'
    + ((s.channels || []).includes('inbox') ? ' checked' : '') + '> 站内推送</label>'
    + '<label><input type="checkbox" id="fd-s-wx"'
    + ((s.channels || []).includes('wechat') ? ' checked' : '') + '> 微信</label>'
    + '<label><input type="checkbox" id="fd-s-mail"'
    + ((s.channels || []).includes('email') ? ' checked' : '') + '> 邮件</label></div>'
    + '<label>每日最多推送 <input type="number" id="fd-s-cap" min="0" max="20" value="'
    + (s.daily_cap || 5) + '" style="width:80px"> 篇</label>'
    + '<label>免打扰时段 <input type="number" id="fd-s-from" min="0" max="23" value="'
    + (s.quiet_from ?? 22) + '" style="width:70px"> 点 至 <input type="number"'
    + ' id="fd-s-to" min="0" max="23" value="' + (s.quiet_to ?? 8)
    + '" style="width:70px"> 点</label>'
    + '<div class="hint" id="fd-s-hint"></div>'
    + '<div class="row"><button class="btn primary" id="fd-s-save">保存</button></div></div>');
  document.getElementById('fd-s-save').onclick = async () => {
    const g = (id) => document.getElementById(id);
    const channels = [];
    if (g('fd-s-inbox').checked) channels.push('inbox');
    if (g('fd-s-wx').checked) channels.push('wechat');
    if (g('fd-s-mail').checked) channels.push('email');
    try {
      await api('/api/profile/push', {
        method: 'PUT',
        body: JSON.stringify({
          enabled: g('fd-s-en').checked, channels: channels,
          daily_cap: +g('fd-s-cap').value,
          quiet_from: +g('fd-s-from').value, quiet_to: +g('fd-s-to').value,
        }),
      });
      g('fd-s-hint').textContent = '已保存';
      await fLoad();
    } catch (e) { g('fd-s-hint').textContent = e.message; }
  };
}

function fModal(html) {
  let m = document.getElementById('fd-modal');
  if (!m) {
    m = document.createElement('div');
    m.id = 'fd-modal';
    m.className = 'st-modal';
    document.body.appendChild(m);
    m.onclick = (e) => { if (e.target === m) m.hidden = true; };
  }
  m.innerHTML = '<div class="st-modal-card wide">'
    + '<button class="st-modal-x" id="fd-mx">×</button>' + html + '</div>';
  m.hidden = false;
  document.getElementById('fd-mx').onclick = () => { m.hidden = true; };
}
