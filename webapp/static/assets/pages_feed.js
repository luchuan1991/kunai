/* 论文推荐与推送（#/feed）。
 *
 * 版面按使用顺序排：
 *   顶部摘要条（今天推了几篇、几个复现在跑、拉取 / 设置）
 *   左：研究方向（决定推什么，兼作筛选）→ 按天分组的推荐列表（读、忽略、一键复现）
 *   右：复现进度 + 每日推送设置摘要
 *
 * 为什么把"改关键词"放在这一页而不是账户页：用户看到推荐不相关时，
 * 第一反应是"我要改方向"，这时候让他跳去账户页找半天，他就直接走了。
 * 为什么复现进度常驻右栏而不是页签：一键复现从论文发起，结果要和论文放在一起看；
 * 藏在另一个页签里，用户提交后以为没反应。
 *
 * 整页包在 IIFE 里：脚本全局加载，f 开头的小函数名容易和别的页面撞车。
 */
'use strict';

(function () {
  const KW_N = 5;
  const KW_MAX_LEN = 24; // 与 feed.py 的 KEYWORD_MAX_LEN 一致
  const KW_EXAMPLES = ['放射组学', '肝细胞癌', '免疫治疗', '生存分析', '单细胞测序'];
  const JOB_CN = { queued: '排队中', running: '复现中', done: '已完成', failed: '失败' };
  const CONCL_CN = { reproduced: '已复现，数值与原文对齐', rebuilt: '已按方法重建，数值未对齐',
    blocked: '未完成：缺少必要条件' };
  const STEP_CN = { ok: '完成', failed: '失败', running: '进行中', skipped: '跳过', waiting: '等待输入' };
  const OTHER = '__other';   // 对话里识别到、不在 5 个方向里的标签

  const S = {
    keywords: [], settings: null, inbox: [], jobs: [], loaded: false, error: '',
    editing: false, filter: 'all', kw: '', open: new Set(), keep: new Set(),
    busy: new Set(), polling: new Set(), gone: new Set(), pulling: false,
  };

  const h = (s) => String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const byId = (id) => document.getElementById(id);
  const safeUrl = (u) => (/^https?:\/\//i.test(String(u || '')) ? String(u) : '');
  const live = () => S.inbox.filter((p) => p.status !== 'dismissed');
  const unreadN = () => S.inbox.filter((p) => p.status === 'unread').length;
  const isRunning = (j) => !!j && (j.status === 'queued' || j.status === 'running');
  const jobCls = (j) => (j.status === 'done' ? 'ok'
    : j.status === 'failed' ? (j.err_code === 'abstract_only' ? 'warn' : 'err') : 'run');

  /* 推送的 day 字段是北京时间日期，这里也按北京时间算"今天" */
  function dayStr(offset) {
    return new Date(Date.now() - (offset || 0) * 864e5)
      .toLocaleDateString('en-CA', { timeZone: 'Asia/Shanghai' });
  }
  Pages.feed = async function (view) {
    setTitle('论文推荐', '首页', 'paper');
    view.onclick = null;
    S.loaded = false; S.editing = false; S.error = ''; S.open.clear(); S.gone.clear();
    try { S.keep = new Set(JSON.parse(localStorage.getItem('fd-keep') || '[]')); } catch (e) { S.keep = new Set(); }
    view.innerHTML = ''
      + '<div class="paper-feed" id="fd-root" data-tone="hema">'
      + '  <header class="fd-top">'
      + '    <div class="fd-top-t"><p id="fd-summary">正在读取你的推荐…</p>'
      + '      <p class="fd-top-sub">根据研究方向检索 PubMed 近 30 天发表的论文。</p></div>'
      + '    <div class="fd-top-a" hidden>'
      + '      <button class="btn primary" id="fd-pull">获取今日推荐</button>'
      + '      <button class="btn" id="fd-set">推送设置</button></div>'
      + '  </header>'
      + '  <div class="feed-layout">'
      + '    <div class="fd-main">'
      + '      <section class="fd-kw" id="fd-kw" aria-label="研究方向"></section>'
      + '      <div class="feed-filters" id="fd-bar"></div>'
      + '      <div id="fd-list" aria-live="polite"></div>'
      + '    </div>'
      + '    <aside class="fd-side">'
      + '      <section class="fd-panel" id="fd-jobs" aria-label="复现进度"></section>'
      + '      <section class="fd-panel" id="fd-push" aria-label="每日推送"></section>'
      + '    </aside>'
      + '  </div>'
      + '</div>';
    byId('fd-pull').onclick = pull;
    byId('fd-set').onclick = settingsDialog;
    await load();
  };

  async function load() {
    try {
      const [p, inbox, jobs] = await Promise.all([
        api('/api/profile'), api('/api/feed/inbox?limit=60'), api('/api/repro1click')]);
      S.keywords = (p.profile && p.profile.keywords) || [];
      S.settings = p.settings || inbox.settings || null;
      S.inbox = inbox.items || [];
      S.jobs = (jobs.jobs || []).filter(Boolean);
      S.error = '';
      if (!S.keywords.length) S.editing = true;
      if (S.kw && S.kw !== OTHER && !S.keywords.includes(S.kw)) S.kw = '';
    } catch (e) {
      S.error = e.message || '读取失败';
    }
    S.loaded = true;
    paint();
    S.jobs.filter(isRunning).forEach((j) => poll(j.id));
  }

  function paint() {
    if (!byId('fd-root')) return;
    paintSummary(); paintKeywords(); paintBar(); paintList(); paintJobs(); paintPush();
  }
  /* ---------------- 顶部摘要 ---------------- */
  function paintSummary() {
    const el = byId('fd-summary');
    if (!el) return;
    const header = el.closest('.fd-top');
    header.hidden = !!S.error || !S.keywords.length;
    if (header.hidden) return;
    const pullButton = byId('fd-pull');
    pullButton.parentElement.hidden = false;
    pullButton.disabled = S.pulling;
    pullButton.textContent = S.pulling ? '正在检索…' : '获取今日推荐';
    const today = live().filter((p) => p.day === dayStr(0)).length;
    const run = S.jobs.filter(isRunning).length;
    const parts = [today ? '今天推荐了 ' + today + ' 篇' : '今天还没有新推荐'];
    if (unreadN()) parts.push(unreadN() + ' 篇未读');
    if (run) parts.push(run + ' 个复现任务进行中');
    el.textContent = parts.join('，') + '。';
  }

  /* ---------------- 研究方向：查看时是筛选，修改时是 5 个输入框 ---------------- */
  function kwCount(i) {
    const k = S.keywords[i];
    return live().filter((p) => p.reason_tag === k).length;
  }

  function paintKeywords() {
    const host = byId('fd-kw');
    if (!host) return;
    host.hidden = !!S.error;
    if (S.error) return;
    if (S.editing) {
      // 复现任务结束或列表刷新时，保留正在输入的内容和光标。
      if (host.querySelector('input')) return;
      host.className = 'fd-kw editing';
      host.innerHTML = '<div class="fd-kw-h"><h2>' + ic('paper', 19) + '研究方向</h2>'
        + '<span id="fd-kw-count" role="status"></span></div>'
        + '<p class="fd-kw-help">每行填写一个研究方向，共 5 个，支持中文或英文。'
        + (S.keywords.length ? '' : '系统将据此检索 PubMed 近 30 天发表的论文。') + '</p>'
        + '<div class="fd-kw-in">' + Array.from({ length: KW_N }, (_, i) => '<label class="fd-kw-f">'
          + '<span>' + (i + 1) + '</span><input data-i="' + i + '" maxlength="' + KW_MAX_LEN + '" value="'
          + h(S.keywords[i] || '') + '" placeholder="例如：' + h(KW_EXAMPLES[i]) + '"'
          + ' aria-label="研究方向 ' + (i + 1) + '"></label>').join('') + '</div>'
        + '<div class="fd-kw-foot"><span class="fd-hint" id="fd-kw-hint" role="alert"></span>'
        + (S.keywords.length ? '<button class="btn" id="fd-kw-cancel">取消</button>' : '')
        + '<button class="btn primary" id="fd-kw-save">保存方向</button></div>';
      byId('fd-kw-save').onclick = saveKeywords;
      const c = byId('fd-kw-cancel');
      if (c) c.onclick = () => { S.editing = false; paintKeywords(); };
      const inputs = Array.from(host.querySelectorAll('input'));
      function updateCount() {
        const filled = inputs.filter((input) => input.value.trim()).length;
        byId('fd-kw-count').textContent = '已填 ' + filled + ' / ' + KW_N;
        const hint = byId('fd-kw-hint');
        hint.classList.remove('bad');
        hint.textContent = '关键词不能重复，每个最多 ' + KW_MAX_LEN + ' 个字符';
      }
      updateCount();
      inputs.forEach((input, index) => {
        input.oninput = updateCount;
        input.onkeydown = (e) => {
          if (e.key !== 'Enter' || e.isComposing) return;
          e.preventDefault();
          if (index + 1 < inputs.length) inputs[index + 1].focus();
          else saveKeywords();
        };
      });
      return;
    }
    const others = live().filter((p) => !S.keywords.includes(p.reason_tag)).length;
    const chip = (k, label, n) => '<button class="fd-chip' + (S.kw === k ? ' on' : '')
      + '" data-kw="' + h(k) + '" aria-pressed="' + (S.kw === k) + '">' + h(label)
      + '<em>' + n + '</em></button>';
    host.className = 'fd-kw';
    host.innerHTML = '<div class="fd-kw-h"><h2>' + ic('paper', 19) + '研究方向</h2>'
      + '<button class="btn sm ghost" id="fd-kw-edit">修改方向</button></div>'
      + '<div class="fd-chips">' + chip('', '全部', live().length)
      + S.keywords.map((k, i) => chip(k, k, kwCount(i))).join('')
      + (others ? chip(OTHER, '对话中识别', others) : '') + '</div>';
    host.querySelectorAll('[data-kw]').forEach((b) => {
      b.onclick = () => { S.kw = S.kw === b.dataset.kw ? '' : b.dataset.kw; paintKeywords(); paintList(); };
    });
    byId('fd-kw-edit').onclick = () => {
      S.editing = true; paintKeywords();
      const first = document.querySelector('.fd-kw-f input');
      if (first) first.focus();
    };
  }

  async function saveKeywords() {
    const btn = byId('fd-kw-save');
    if (!btn || btn.disabled) return;
    const inputs = Array.from(document.querySelectorAll('.fd-kw-f input'));
    const vals = inputs.map((input) => input.value.trim()).filter(Boolean);
    const hint = byId('fd-kw-hint');
    const say = (msg, bad) => { if (hint) { hint.textContent = msg; hint.classList.toggle('bad', !!bad); } };
    if (vals.length !== KW_N) {
      say('还差 ' + (KW_N - vals.length) + ' 个方向', true);
      inputs.find((input) => !input.value.trim()).focus();
      return;
    }
    const controls = byId('fd-kw').querySelectorAll('input, button');
    controls.forEach((control) => { control.disabled = true; });
    try {
      const d = await api('/api/profile', { method: 'PUT', body: JSON.stringify({ keywords: vals }) });
      S.keywords = d.keywords || vals;
      S.editing = false; S.kw = '';
      toast('研究方向已保存' + ((d.notes || []).length ? '：' + d.notes.join('；') : ''));
      paint();
    } catch (e) {
      say(e.message, true);
      controls.forEach((control) => { control.disabled = false; });
    }
  }

  /* ---------------- 列表上方：状态筛选 ---------------- */
  function paintBar() {
    const host = byId('fd-bar');
    if (!host) return;
    if (!S.loaded || !S.keywords.length || !S.inbox.length) { host.innerHTML = ''; return; }
    const keepN = S.inbox.filter((p) => S.keep.has(p.id)).length;
    const opts = [['all', '全部'], ['unread', '未读 ' + unreadN()], ['keep', '稍后读 ' + keepN]];
    host.innerHTML = '<div class="fd-seg" role="group" aria-label="按状态筛选">'
      + opts.map(([k, cn]) => '<button data-f="' + k + '" aria-pressed="' + (S.filter === k) + '"'
        + (S.filter === k ? ' class="on"' : '') + '>' + h(cn) + '</button>').join('') + '</div>'
      + (unreadN() ? '<button class="btn sm ghost" id="fd-readall">全部标为已读</button>' : '');
    host.querySelectorAll('[data-f]').forEach((b) => {
      b.onclick = () => { S.filter = b.dataset.f; paintBar(); paintList(); };
    });
    const ra = byId('fd-readall');
    if (ra) ra.onclick = readAll;
  }

  async function readAll() {
    const ids = S.inbox.filter((p) => p.status === 'unread');
    ids.forEach((p) => { p.status = 'read'; });
    paintSummary(); paintBar(); paintList();
    const res = await Promise.allSettled(ids.map((p) => api('/api/feed/' + p.id + '/mark',
      { method: 'POST', body: JSON.stringify({ status: 'read' }) })));
    if (res.some((r) => r.status === 'rejected')) toast('部分条目没标上，刷新后重试', true);
  }
  /* ---------------- 推荐列表：按天分组 ---------------- */
  function dayLabel(d) {
    if (d === dayStr(0)) return '今天';
    if (d === dayStr(1)) return '昨天';
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(d || '');
    return m ? (+m[2]) + ' 月 ' + (+m[3]) + ' 日' : (d || '更早');
  }

  function visible() {
    return S.inbox.filter((p) => {
      if (p.status === 'dismissed' && !S.gone.has(p.id)) return false;
      if (S.kw === OTHER && S.keywords.includes(p.reason_tag)) return false;
      if (S.kw && S.kw !== OTHER && p.reason_tag !== S.kw) return false;
      if (S.filter === 'unread' && p.status !== 'unread') return false;
      if (S.filter === 'keep' && !S.keep.has(p.id)) return false;
      return true;
    });
  }

  function paintList() {
    const host = byId('fd-list');
    if (!host) return;
    if (!S.loaded) { host.innerHTML = '<div class="feed-empty">正在读取…</div>'; return; }
    if (S.error) {
      host.innerHTML = '<div class="feed-empty"><b>暂时无法读取推荐</b><p>' + h(S.error)
        + '</p><button class="btn" id="fd-retry-load">重新读取</button></div>';
      byId('fd-retry-load').onclick = load;
      return;
    }
    if (!S.keywords.length) {
      host.innerHTML = '';
      return;
    }
    if (!S.inbox.length) {
      host.innerHTML = '<div class="feed-empty"><b>研究方向已保存</b>'
        + '点击「获取今日推荐」，按这 5 个方向查找论文。</div>';
      return;
    }
    const rows = visible();
    if (!rows.length) {
      host.innerHTML = '<div class="feed-empty"><b>这个筛选下没有论文</b>'
        + '<button class="btn" id="fd-clear-f">看全部推荐</button></div>';
      byId('fd-clear-f').onclick = () => { S.filter = 'all'; S.kw = ''; paint(); };
      return;
    }
    const groups = [];
    rows.forEach((p) => {
      const g = groups[groups.length - 1];
      if (g && g.day === p.day) g.items.push(p); else groups.push({ day: p.day, items: [p] });
    });
    host.innerHTML = groups.map((g) => '<section class="fd-day"><h3>' + h(dayLabel(g.day))
      + '<span>' + g.items.length + ' 篇</span></h3>'
      + g.items.map(itemHtml).join('') + '</section>').join('');
    bindList(host);
  }

  const latestJob = (pid) => S.jobs.find((j) => j.paper_id === pid);   // jobs 按 id 倒序
  const clip = (s, n) => (String(s || '').length > n ? String(s).slice(0, n) + '…' : String(s || ''));
  function paperUrl(p) {
    return safeUrl(p.url) || (p.doi ? 'https://doi.org/' + encodeURI(p.doi) : '')
      || (p.pmid ? 'https://pubmed.ncbi.nlm.nih.gov/' + encodeURIComponent(p.pmid) + '/' : '');
  }

  function reproBtn(p) {
    const j = latestJob(p.paper_id);
    if (S.busy.has(p.paper_id)) return '<button class="btn sm" disabled>正在提交…</button>';
    if (isRunning(j)) return '<button class="btn sm fd-b-run" data-act="job">复现中，看进度</button>';
    if (j && j.status === 'done') return '<button class="btn sm fd-b-ok" data-act="job">查看复现结果</button>';
    if (j && j.status === 'failed') return j.err_code === 'abstract_only'
      ? '<button class="btn sm fd-b-warn" data-act="job">仅摘要，看说明</button>'
      : '<button class="btn sm fd-b-err" data-act="job">复现失败，看原因</button>';
    if (p.url && p.url.indexOf('local-demo://') === 0) return '';
    return '<button class="btn sm primary" data-act="repro">一键复现</button>';
  }

  function itemHtml(p) {
    if (S.gone.has(p.id)) {
      return '<article class="feed-paper gone" data-id="' + p.id + '"><span>已移出推荐：' + h(clip(p.title, 48))
        + '</span><button class="btn sm ghost" data-act="undo">撤销</button></article>';
    }
    const open = S.open.has(p.id);
    const url = paperUrl(p);
    const kept = S.keep.has(p.id);
    const meta = [p.journal, p.year].filter(Boolean).map((x) => '<span>' + h(x) + '</span>').join('');
    return '<article class="feed-paper' + (p.status === 'unread' ? ' unread' : '') + (open ? ' open' : '')
      + '" data-id="' + p.id + '">'
      + '<button class="fd-ti" data-act="toggle" aria-expanded="' + open + '" id="fd-ti-' + p.id + '">'
      + (p.status === 'unread' ? '<i class="fd-dot" aria-label="未读"></i>' : '')
      + '<span>' + h(p.title) + '</span></button>'
      + '<div class="fd-meta">' + (p.reason_tag ? '<span class="fd-tag">' + h(p.reason_tag) + '</span>' : '')
      + meta + (p.pmid ? '<span>PMID ' + h(p.pmid) + '</span>' : '') + '</div>'
      + (open ? '<div class="fd-abs" id="fd-abs-' + p.id + '">' + (p.abstract ? h(p.abstract)
        : '<em>这篇没有抓到摘要，请打开原文查看。</em>') + '</div>' : '')
      + '<div class="fd-acts">' + reproBtn(p)
      + (url ? '<a class="btn sm" href="' + h(url) + '" target="_blank" rel="noopener">打开原文</a>' : '')
      + '<span class="fd-sp"></span>'
      + '<button class="btn sm ghost' + (kept ? ' on' : '') + '" data-act="keep" aria-pressed="' + kept + '">'
      + (kept ? '已加入稍后读' : '稍后读') + '</button>'
      + '<button class="btn sm ghost" data-act="dismiss">不感兴趣</button></div>'
      + '</article>';
  }

  function bindList(host) {
    host.onclick = (e) => {
      const b = e.target.closest('[data-act]');
      const art = e.target.closest('.feed-paper');
      if (!b || !art) return;
      const p = S.inbox.find((x) => x.id === +art.dataset.id);
      if (!p) return;
      const act = b.dataset.act;
      if (act === 'toggle') toggle(p);
      else if (act === 'repro') repro(p.paper_id);
      else if (act === 'job') { const j = latestJob(p.paper_id); if (j) jobDialog(j.id); }
      else if (act === 'keep') keep(p);
      else if (act === 'dismiss') dismiss(p);
      else if (act === 'undo') undo(p);
    };
  }

  function mark(p, status) {
    return api('/api/feed/' + p.id + '/mark', { method: 'POST', body: JSON.stringify({ status }) });
  }

  function toggle(p) {
    if (S.open.has(p.id)) S.open.delete(p.id); else S.open.add(p.id);
    if (p.status === 'unread') {
      p.status = 'read';
      mark(p, 'read').catch(() => {});
      paintSummary(); paintBar();
    }
    paintList();
    const t = byId('fd-ti-' + p.id);
    if (t) t.focus();
  }

  function keep(p) {
    if (S.keep.has(p.id)) S.keep.delete(p.id); else S.keep.add(p.id);
    try { localStorage.setItem('fd-keep', JSON.stringify(Array.from(S.keep))); } catch (e) { /* 隐身模式 */ }
    paintBar(); paintList();
  }

  async function dismiss(p) {
    const prev = p.status;
    p.status = 'dismissed'; S.gone.add(p.id);
    paint();
    try { await mark(p, 'dismissed'); } catch (e) {
      p.status = prev; S.gone.delete(p.id); paint(); toast(e.message, true);
    }
  }

  async function undo(p) {
    S.gone.delete(p.id); p.status = 'read';
    paint();
    try { await mark(p, 'read'); } catch (e) { toast(e.message, true); }
  }

  /* ---------------- 拉取与一键复现 ---------------- */
  async function pull() {
    if (S.pulling || !S.keywords.length) return;
    S.pulling = true; paintSummary();
    try {
      const d = await api('/api/feed/daily?force=1', { method: 'POST' });
      toast(d.pushed ? '新推荐 ' + d.pushed + ' 篇' : (d.reason || '没有新论文'));
      S.pulling = false;
      S.filter = 'all';
      await load();
    } catch (e) {
      S.pulling = false; paintSummary(); toast(e.message, true);
    }
  }

  async function repro(paperId, retryJobId, url) {
    if (S.busy.has(paperId)) return;
    S.busy.add(paperId); paintList();
    closeModal();
    try {
      const d = await api('/api/repro1click/run', {
        method: 'POST',
        body: JSON.stringify({ paper_id: paperId, retry_job_id: retryJobId || 0, url: url || '' }) });
      const j = d.job;
      S.busy.delete(paperId);
      if (j) {
        S.jobs = [j].concat(S.jobs.filter((x) => x.id !== j.id));
        if (j.status === 'failed') toast('没能开始复现：' + (j.err_cn || '') + (j.err_advice ? '，' + j.err_advice : ''), true);
        else { toast('已开始复现，可在「复现进度」查看'); poll(j.id); }
      }
      paint();
    } catch (e) {
      S.busy.delete(paperId); paintList(); toast(e.message, true);
    }
  }

  async function poll(jobId) {
    if (S.polling.has(jobId)) return;
    S.polling.add(jobId);
    try {
      for (let i = 0; i < 240; i++) {
        await new Promise((r) => setTimeout(r, 2500));
        if (!byId('fd-root')) return;          // 离开页面就停
        let d;
        try { d = await api('/api/repro1click/' + jobId); } catch (e) { return; }
        const j = d.job;
        const k = S.jobs.findIndex((x) => x.id === jobId);
        if (k >= 0) S.jobs[k] = j; else S.jobs.unshift(j);
        if (!isRunning(j)) {
          const soft = j.err_code === 'abstract_only';
          toast(j.status === 'done' ? '复现完成'
            : (soft ? (j.err_cn || '仅获取到摘要') : '复现失败：' + (j.err_cn || '')),
            j.status !== 'done' && !soft);
          paint();
          return;
        }
        paintJobs();
      }
    } finally { S.polling.delete(jobId); }
  }

  /* ---------------- 右栏：复现进度 ---------------- */
  const LINK_ERRS = ['link_unreachable', 'paywall', 'not_paper', 'no_text_layer',
    'insufficient_info', 'abstract_only'];
  function jobTitle(j) {
    const p = S.inbox.find((x) => x.paper_id === j.paper_id);
    return p ? p.title : (j.url || '论文 #' + j.paper_id);
  }

  function paintJobs() {
    const host = byId('fd-jobs');
    if (!host) return;
    const jobs = S.jobs.slice(0, 6);
    const run = S.jobs.filter(isRunning).length;
    host.innerHTML = '<div class="fd-panel-h"><h2>' + ic('jobs', 18) + '复现进度</h2>'
      + (run ? '<span class="chip run">' + run + ' 个进行中</span>' : '') + '</div>'
      + (!jobs.length ? '<p class="fd-panel-e">选择论文并点击「一键复现」后，可在这里查看进度和结果。</p>'
        : '<ul class="fd-jobs">' + jobs.map((j) => '<li class="fd-job ' + jobCls(j) + '">'
          + '<button class="fd-job-t" data-job="' + j.id + '"><i class="fd-st" aria-hidden="true"></i>'
          + '<span><b>' + h(clip(jobTitle(j), 60)) + '</b>'
          + '<small>' + (j.err_code === 'abstract_only' ? h(j.err_cn || '仅获取到摘要')
            : h(JOB_CN[j.status] || j.status) + (j.status === 'failed' && j.err_cn ? '：' + h(j.err_cn) : ''))
          + (j.status === 'done' && j.conclusion ? '：' + h(CONCL_CN[j.conclusion] || j.conclusion) : '')
          + '</small></span></button>'
          + (j.status === 'failed' && j.retryable
            ? '<button class="btn sm" data-retry="' + j.id + '">重试</button>' : '')
          + '</li>').join('') + '</ul>')
      + (S.jobs.length > 6 ? '<a class="fd-more" href="#/jobs">全部运行记录</a>' : '');
    host.querySelectorAll('[data-job]').forEach((b) => { b.onclick = () => jobDialog(+b.dataset.job); });
    host.querySelectorAll('[data-retry]').forEach((b) => {
      b.onclick = () => {
        const j = S.jobs.find((x) => x.id === +b.dataset.retry);
        if (j) repro(j.paper_id, j.id);
      };
    });
  }

  /* ---------------- 右栏：每日推送摘要 ---------------- */
  const CH_CN = { inbox: '站内', wechat: '微信', email: '邮件' };
  const pad = (n) => String(n).padStart(2, '0') + ':00';
  function paintPush() {
    const host = byId('fd-push');
    if (!host) return;
    const s = S.settings || {};
    const on = !!s.enabled;
    host.innerHTML = '<div class="fd-panel-h"><h2>' + ic('tune', 18) + '每日推送</h2>'
      + '<span class="chip ' + (on ? 'ok' : '') + '">' + (on ? '已开启' : '已关闭') + '</span></div>'
      + '<dl class="fd-dl">'
      + '<div><dt>接收渠道</dt><dd>' + h((s.channels || ['inbox']).map((c) => CH_CN[c] || c).join('、')) + '</dd></div>'
      + '<div><dt>每天最多</dt><dd>' + h(s.daily_cap == null ? 5 : s.daily_cap) + ' 篇</dd></div>'
      + '<div><dt>免打扰</dt><dd>' + pad(s.quiet_from == null ? 22 : s.quiet_from) + ' 至 '
      + pad(s.quiet_to == null ? 8 : s.quiet_to) + '</dd></div></dl>'
      + '<button class="btn" id="fd-set-2">修改推送设置</button>';
    byId('fd-set-2').onclick = settingsDialog;
  }

  /* ---------------- 复现详情弹窗 ---------------- */
  async function jobDialog(jobId) {
    let d;
    try { d = await api('/api/repro1click/' + jobId); } catch (e) { toast(e.message, true); return; }
    const j = d.job;
    const steps = d.steps || [];
    const arts = d.artifacts || [];
    const needLink = j.status === 'failed' && LINK_ERRS.includes(j.err_code);
    modal('<h2>复现详情</h2>'
      + '<p class="fd-m-sub">' + h(jobTitle(j)) + '</p>'
      + '<div class="fd-m-state ' + jobCls(j) + '"><b>'
      + h(j.err_code === 'abstract_only' ? '仅摘要' : (JOB_CN[j.status] || j.status)) + '</b>'
      + (j.conclusion ? '<span>' + h(CONCL_CN[j.conclusion] || j.conclusion) + '</span>' : '')
      + (j.err_code ? '<span>' + h(j.err_cn || j.err_code) + (j.err_advice ? '。' + h(j.err_advice) : '')
        + '</span>' : '') + '</div>'
      + (j.err_msg && j.err_msg !== j.err_cn ? '<p class="fd-m-msg">' + h(j.err_msg) + '</p>' : '')
      + (steps.length ? '<h4>执行步骤</h4><ol class="fd-steps">' + steps.map((s) => '<li class="'
        + (s.status === 'ok' ? 'ok' : s.status === 'failed' ? 'err' : 'run') + '"><b>' + h(s.name)
        + '</b><span>' + h(STEP_CN[s.status] || s.status) + '</span></li>').join('') + '</ol>' : '')
      + (arts.length ? '<h4>产物</h4><div class="fd-arts">' + arts.map((a) => '<a class="btn sm" href="'
        + h(a.url) + '?download=1">' + h(a.name) + '</a>').join('') + '</div>' : '')
      + (needLink ? '<h4>换一个链接或 PDF 地址再试</h4><div class="fd-relink">'
        + '<input id="fd-relink" type="url" placeholder="https://…" aria-label="新的论文链接">'
        + '<button class="btn primary" id="fd-relink-go">用这个链接复现</button></div>' : '')
      + '<div class="fd-m-foot">'
      + (j.task_id ? '<a class="btn" href="#/studio?task=' + encodeURIComponent(j.task_id) + '">在工作台打开</a>' : '')
      + (j.status === 'failed' && j.retryable ? '<button class="btn primary" id="fd-m-retry">重试</button>' : '')
      + '</div>');
    const r = byId('fd-m-retry');
    if (r) r.onclick = () => repro(j.paper_id, j.id);
    const go = byId('fd-relink-go');
    if (go) {
      go.onclick = async () => {
        const url = safeUrl(byId('fd-relink').value.trim());
        if (!url) { toast('请填 http 或 https 开头的链接', true); return; }
        closeModal();
        S.busy.add(j.paper_id); paintList();
        try {
          const res = await api('/api/repro1click/run', {
            method: 'POST', body: JSON.stringify({ paper_id: j.paper_id, url, retry_job_id: j.id }) });
          S.busy.delete(j.paper_id);
          if (res.job) {
            S.jobs = [res.job].concat(S.jobs.filter((x) => x.id !== res.job.id));
            if (isRunning(res.job)) { toast('已开始复现，进度在右侧'); poll(res.job.id); }
            else toast('没能开始复现：' + (res.job.err_cn || ''), true);
          }
          paint();
        } catch (e) { S.busy.delete(j.paper_id); paintList(); toast(e.message, true); }
      };
    }
  }

  /* ---------------- 推送设置弹窗 ---------------- */
  function settingsDialog() {
    const s = S.settings || {};
    const ch = s.channels || ['inbox'];
    const box = (id, k, cn) => '<label class="fd-ck"><input type="checkbox" id="' + id + '"'
      + (ch.includes(k) ? ' checked' : '') + '> ' + cn + '</label>';
    const hours = (id, v) => '<select id="' + id + '">' + Array.from({ length: 24 }, (_, i) =>
      '<option value="' + i + '"' + (i === v ? ' selected' : '') + '>' + pad(i) + '</option>').join('') + '</select>';
    modal('<h2>推送设置</h2>'
      + '<form class="fd-form" id="fd-s-form">'
      + '<label class="feed-switch"><input type="checkbox" id="fd-s-en"' + (s.enabled ? ' checked' : '') + '>'
      + '<span><b>每天推送新论文</b><small>关掉后不再自动推送，仍可手动拉取。</small></span></label>'
      + '<fieldset><legend>接收渠道</legend><div class="fd-row">'
      + box('fd-s-inbox', 'inbox', '站内') + box('fd-s-wx', 'wechat', '微信') + box('fd-s-mail', 'email', '邮件')
      + '</div><small>都不勾时按站内推送。</small></fieldset>'
      + '<fieldset><legend>每天最多推送</legend><div class="fd-row">'
      + '<input type="number" id="fd-s-cap" min="1" max="20" value="' + h(s.daily_cap || 5) + '"> 篇</div></fieldset>'
      + '<fieldset><legend>免打扰时段</legend><div class="fd-row">'
      + hours('fd-s-from', s.quiet_from == null ? 22 : s.quiet_from) + ' 至 '
      + hours('fd-s-to', s.quiet_to == null ? 8 : s.quiet_to) + '</div>'
      + '<small>这段时间不自动推送，第二天补上。</small></fieldset>'
      + '<div class="fd-m-foot"><span class="fd-hint" id="fd-s-hint"></span>'
      + '<button type="button" class="btn" id="fd-s-cancel">取消</button>'
      + '<button type="submit" class="btn primary">保存设置</button></div></form>');
    byId('fd-s-cancel').onclick = closeModal;
    byId('fd-s-form').onsubmit = async (e) => {
      e.preventDefault();
      const g = (id) => byId(id);
      const channels = [['fd-s-inbox', 'inbox'], ['fd-s-wx', 'wechat'], ['fd-s-mail', 'email']]
        .filter(([id]) => g(id).checked).map(([, k]) => k);
      const cap = Math.max(1, Math.min(20, +g('fd-s-cap').value || 5));
      try {
        const d = await api('/api/profile/push', { method: 'PUT', body: JSON.stringify({
          enabled: g('fd-s-en').checked, channels, daily_cap: cap,
          quiet_from: +g('fd-s-from').value, quiet_to: +g('fd-s-to').value }) });
        S.settings = d.settings || S.settings;
        closeModal(); toast('推送设置已保存'); paintPush();
      } catch (err) {
        const hint = g('fd-s-hint');
        if (hint) { hint.textContent = err.message; hint.classList.add('bad'); }
      }
    };
  }

  /* ---------------- 弹窗 ---------------- */
  let lastFocus = null;
  function modal(html) {
    let m = byId('fd-modal');
    if (!m) {
      m = document.createElement('div');
      m.id = 'fd-modal';
      m.className = 'st-modal fd-modal';
      document.body.appendChild(m);
      m.onclick = (e) => { if (e.target === m) closeModal(); };
      m.onkeydown = (e) => { if (e.key === 'Escape') closeModal(); };
    }
    lastFocus = document.activeElement;
    m.innerHTML = '<div class="st-modal-card fd-m" role="dialog" aria-modal="true" tabindex="-1">'
      + '<button class="st-modal-x" id="fd-mx" aria-label="关闭">×</button>' + html + '</div>';
    m.hidden = false;
    byId('fd-mx').onclick = closeModal;
    m.querySelector('.fd-m').focus();
  }

  function closeModal() {
    const m = byId('fd-modal');
    if (!m || m.hidden) return;
    m.hidden = true;
    if (lastFocus && document.contains(lastFocus)) lastFocus.focus();
  }
  // 弹窗挂在 body 上，路由切换不会替它收场：点「在工作台打开」跳走时，
  // 遮罩会一直盖在新页面上，所以跟着 hashchange 一起关。
  window.addEventListener('hashchange', closeModal);
})();
