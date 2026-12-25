/* 科研工作台（#/studio）：任务 / 对话两种模式 + 步骤轨迹 + 产物 + 实验室目录。
 *
 * 2026-12-07 合并：原「科研智能体」(#/studio) 与「科研工作台」(#/ 的对话助手)
 * 合成一个页面，名字统一叫「科研工作台」。对话保留为第二种模式，
 * 因为「直接问一句」仍是高频需求，但不能因此让任务记录消失。
 *
 * 设计口径（与 docs/arch/云端科研智能体_前后端方案.md 一致）
 * ------------------------------------------------
 * 1. 进度只从 /api/agent/tasks/{id}/stream 的 step 事件累加，刷新页面则整份重建
 *    （GET /tasks/{id}），不靠前端记住状态——页面关掉再开必须还能看到进度。
 * 2. 实验室目录 = 现有科研工具箱（后端 cap_catalog + static/tools），前端只渲染，
 *    不做第二份清单。
 * 3. 技能上传与审核：普通用户看自己上传的（含待审核），管理员在「审核」页签处理。
 * 4. 首页和窄屏使用任务抽屉。宽屏查看任务详情时常驻任务列表。
 */
'use strict';

const Studio = {
  tasks: [],
  task: null,
  steps: [],
  artifacts: [],
  materials: [],
  request: 0,
  collab: null,      // 多角色协作摘要（角色、交接、路径修订）
  es: null,          // EventSource
  catalogTab: 'skill',
  catalogKind: 'tool',
  catalogItems: [],
  discipline: '全部',
  q: '',
  env: null,
  me: null,
  init: false,
  flowReady: false,
};

const S_DISC_ICON = {
  '通用': 'misc', '统计与机器学习': 'stats', '数学': 'misc', '物理': 'misc',
  '化学与材料': 'drug', '地球与环境': 'misc', '生命科学': 'rna', '工程': 'tools',
  '医学与临床研究': 'tcm', '社会科学与经济': 'misc', '人文学科': 'misc',
};

function sEsc(s) {
  return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

/* 多行输入框随内容自动增高，超过上限后改为内部滚动。
 * 面板隐藏（display:none）时 scrollHeight 为 0，切回可见后要再调一次返回的 grow()。 */
function stAutoGrow(ta, cap) {
  if (!ta) return () => {};
  const grow = () => {
    if (!ta.isConnected) return;
    const limit = typeof cap === 'function' ? cap() : cap;
    ta.style.height = 'auto';
    const want = ta.scrollHeight;
    if (!want) return;
    ta.style.height = Math.min(want, limit) + 'px';
    ta.style.overflowY = want > limit + 1 ? 'auto' : 'hidden';
  };
  ta.addEventListener('input', grow);
  grow();
  return grow;
}

function sAgo(ts) {
  if (!ts) return '—';
  const d = Math.max(0, Date.now() / 1000 - ts);
  if (d < 60) return '刚刚';
  if (d < 3600) return Math.floor(d / 60) + ' 分钟前';
  if (d < 86400) return Math.floor(d / 3600) + ' 小时前';
  return Math.floor(d / 86400) + ' 天前';
}

function sDur(a, b) {
  if (!a) return '';
  const s = Math.max(0, (b || Date.now() / 1000) - a);
  if (s < 60) return s.toFixed(1) + 's';
  return Math.floor(s / 60) + 'm ' + String(Math.round(s % 60)).padStart(2, '0') + 's';
}

const S_STATUS = {
  queued: ['排队中', 'wait'], running: ['运行中', 'run'], done: ['已完成', 'ok'],
  failed: ['失败', 'err'], paused: ['已暂停', 'warn'], cancelled: ['已取消', 'wait'],
  waiting: ['待确认', 'warn'],
};

/* ============================ 页面 ============================ */
Pages.studio = function (view) {
  setTitle('科研工作台', '首页', 'studio');
  view.onclick = null;
  sCloseStream();
  sPaintShell(view);
  // 运行记录页的「打开」会带 ?task=<id> 进来：直接打开那条任务
  const want = new URLSearchParams((location.hash.split('?')[1] || '')).get('task');
  Studio.task = want ? { id: want } : null;
  if (want) sOpenTask(want, true);
  else sResetCompose();
  sLoadAll(view.querySelector('.studio'));
};

function sPaintShell(view) {
  view.innerHTML = ''
    + '<div class="studio">'
    + '  <aside class="st-side" id="st-side">'
    // 任务列表可折叠：全局侧栏 238px + 任务栏 250px 时主区只剩一半，撰写区被挤窄
    + '    <div class="st-side-hd">'
    + '      <span class="st-side-hd-t">任务</span>'
    + '      <button class="st-side-tg" id="st-side-tg" type="button" aria-label="折叠任务列表"'
    + ' aria-expanded="true" title="折叠 / 展开任务列表">'
    + '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"'
    + ' stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 6l-6 6 6 6"/></svg></button>'
    + '    </div>'
    + '    <div class="st-flow-bar">'
    + '<b class="st-flow-title" id="st-flow-title">新对话</b>'
    + '<button class="st-flow-btn" id="st-flow-hist" type="button" aria-expanded="false" title="查看历史对话">历史对话 <span id="st-flow-n"></span></button>'
    + '<button class="st-flow-btn primary" id="st-flow-new" type="button" title="开始新对话，当前对话自动保存在历史对话里">＋ 新对话</button>'
    + '</div>'
    + '<div class="st-flow-list" id="st-flow-list" hidden></div>'
    + '    <button class="st-new" id="st-new" type="button">'
    + '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"'
    + ' stroke-linecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>新任务</button>'
    + '    <div class="st-search">'
    + '<svg class="st-search-i" width="15" height="15" viewBox="0 0 24 24" fill="none"'
    + ' stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true">'
    + '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4 4"/></svg>'
    + '<input id="st-q-task" placeholder="搜索任务" aria-label="搜索任务"></div>'
    + '    <div class="st-side-sec"><span id="st-task-sec">最近任务</span><i id="st-task-count"></i>'
    + '<button class="st-arch-tg" id="st-arch-tg" type="button" aria-pressed="false"'
    + ' title="查看已归档的任务">已归档</button></div>'
    + '    <div class="st-tasks" id="st-tasks"></div>'
    // 当前任务的产物清单：像文件树一样按类型分组，点一下在右侧预览
    + '    <div class="st-files" id="st-files" hidden></div>'
    + '    <div class="st-side-foot" id="st-me"></div>'
    + '  </aside>'
    + '  <main class="st-main">'
    + '    <header class="st-top">'
    + '      <button class="st-top-btn" id="st-drawer" type="button" aria-label="任务历史"'
    + ' aria-controls="st-side" aria-expanded="false" data-tip="搜索历史任务、查看进度或创建新任务">'
    + KWF.icon('jobs', 18) + '<span>任务历史</span></button>'
    + '      <div class="st-top-l">'
    + '        <span class="st-top-ico">' + (window.KWF ? KWF.icon('studio', 16) : '') + '</span>'
    + '        <b id="st-title">科研工作台</b>'
    + '        <span class="chip" id="st-state">—</span>'
    + '      </div>'
    + '      <div class="st-top-r">'
    + '        <button class="st-top-btn" id="st-lab" type="button"'
    + ' data-tip="浏览技能、分析工具和预训练模型" aria-label="技能市场">'
    + (window.KWF ? KWF.icon('market', 15) : '') + '<span class="st-top-btn-t">技能市场</span></button>'
    + '        <button class="st-top-btn" id="st-acct" type="button" aria-label="账户" data-tip="查看账户、会员与剩余额度">'
    + (window.KWF ? KWF.icon('account', 15) : '') + '<span class="st-top-btn-t">账户</span></button>'
    + '      </div>'
    + '    </header>'
    + '    <div class="st-body" id="st-body"></div>'
    + '  </main>'
    // 右栏产物预览：图片、PDF 直接看，代码与表格读文本后渲染
    + '  <aside class="st-prev" id="st-prev" hidden aria-label="产物预览"></aside>'
    + '</div>'
    + '<div class="st-drawer-mask" id="st-mask" hidden></div>';

  $('#st-new').onclick = () => {
    sResetCompose();
    $('#st-prompt').focus();
  };
  $('#st-flow-new').onclick = () => sFlowNew();
  $('#st-flow-hist').onclick = () => {
    const list = $('#st-flow-list');
    if (!list) return;
    list.hidden = !list.hidden;
    $('#st-flow-hist').setAttribute('aria-expanded', String(!list.hidden));
    if (!list.hidden) sFlowPaintBar();
  };
  $('#st-flow-list').onclick = (e) => {
    const b = e.target.closest('[data-flow]');
    if (!b) return;
    const list = $('#st-flow-list');
    list.hidden = true;
    $('#st-flow-hist').setAttribute('aria-expanded', 'false');
    sFlowOpen(b.dataset.flow);
  };
  view.querySelector('.studio').addEventListener('keydown', event => {
    if (event.key === 'Escape' && $('#st-side').classList.contains('open')) sDrawer(false);
  });
  $('#st-drawer').onclick = () => sDrawer(true);
  $('#st-mask').onclick = () => sDrawer(false);
  $('#st-lab').onclick = () => { location.hash = '#/market'; };
  $('#st-acct').onclick = () => sOpenAccount();
  $('#st-q-task').oninput = (e) => sPaintTaskList(e.target.value.trim());
  $('#st-arch-tg').onclick = () => {
    Studio.showArchived = !Studio.showArchived;
    const b = $('#st-arch-tg');
    b.classList.toggle('on', Studio.showArchived);
    b.setAttribute('aria-pressed', String(Studio.showArchived));
    b.textContent = Studio.showArchived ? '返回最近' : '已归档';
    b.title = Studio.showArchived ? '返回未归档的任务' : '查看已归档的任务';
    $('#st-task-sec').textContent = Studio.showArchived ? '已归档任务' : '最近任务';
    sLoadTasks();
  };
  const tg = $('#st-side-tg');
  const applySide = (c) => {
    const side = $('#st-side');
    if (!side || !tg) return;
    side.classList.toggle('collapsed', c);
    tg.setAttribute('aria-expanded', String(!c));
    tg.setAttribute('aria-label', c ? '展开任务列表' : '折叠任务列表');
    tg.style.transform = c ? 'rotate(180deg)' : '';
    try { localStorage.setItem('kunai.st.side', c ? '1' : '0'); } catch (e) { /* 隐私模式 */ }
  };
  let c0 = false;
  try { c0 = localStorage.getItem('kunai.st.side') === '1'; } catch (e) { /* 忽略 */ }
  applySide(c0);
  if (tg) tg.onclick = () => {
    const side = $('#st-side');
    if (side.classList.contains('open')) sDrawer(false);
    else applySide(!side.classList.contains('collapsed'));
  };
  sDrawer(false);
}

function sDrawer(open) {
  const side = $('#st-side');
  const mask = $('#st-mask');
  if (!side) return;
  const wasOpen = side.classList.contains('open');
  side.classList.toggle('open', !!open);
  const drawer = $('#st-drawer');
  drawer.setAttribute('aria-expanded', String(open));
  const tg = $('#st-side-tg');
  if (open) {
    tg.setAttribute('aria-label', '关闭任务历史');
    tg.title = '关闭任务历史';
    tg.setAttribute('aria-expanded', 'true');
    $('#st-q-task').focus({ preventScroll: true });
  } else if (wasOpen) {
    const collapsed = side.classList.contains('collapsed');
    tg.setAttribute('aria-label', collapsed ? '展开任务列表' : '折叠任务列表');
    tg.title = '折叠 / 展开任务列表';
    tg.setAttribute('aria-expanded', String(!collapsed));
    drawer.focus({ preventScroll: true });
  }
  if (mask) mask.hidden = !open;
}

/* ============================ 数据加载 ============================ */
function sLoadAll(shell) {
  // Only replace small status elements. The user may already be typing or uploading.
  fetchCurrentAccount().catch(() => null).then(me => {
    if (!shell.isConnected) return;
    Studio.me = me;
    const logged = !!me?.logged_in;
    const space = logged ? '我的云空间' : '本机资料空间';
    const label = shell.querySelector('#st-space-name');
    if (label) label.textContent = space;
    const cloud = shell.querySelector('#st-cloud');
    if (cloud) cloud.dataset.tip = '从' + space + '选择已上传的文件';
    const upload = shell.querySelector('#st-add-files');
    if (upload) upload.dataset.tip = '检查并上传表格、影像、标注或参考文档到' + space;
    const note = shell.querySelector('#st-login-note');
    if (note) note.hidden = logged;
    Studio.flowReady = true;
    sLoadTasks(shell);
  });
  sLoadEnvironment(shell);
  sLoadTasks(shell);
  if (!App.catalog) ensureCatalog().then(() => {
    const links = shell.querySelector('.st-quick-grid');
    if (shell.isConnected && links) links.innerHTML = stQuickLinks();
  }).catch(() => { /* links work without counts */ });
}

let environmentVersion = 0;
async function sLoadEnvironment(shell) {
  const version = ++environmentVersion;
  const env = await api('/api/agent/env').catch(() => null);
  if (!shell.isConnected || version !== environmentVersion) return;
  Studio.env = env;
  sPaintMe();
  if (shell.querySelector('#st-model-hint')) sPaintModelHint();
}

document.addEventListener('kunai-model-changed', () => {
  const shell = document.querySelector('.studio');
  if (shell) sLoadEnvironment(shell);
});

// archived 不传时按侧栏当前视图加载；两个列表各自计版本，互不覆盖
const taskListVersions = { false: 0, true: 0 };
async function sLoadTasks(shell = document.querySelector('.studio'), archived = !!Studio.showArchived) {
  const version = ++taskListVersions[archived];
  const data = await api('/api/agent/tasks?limit=40' + (archived ? '&archived=1' : '')).catch(() => null);
  if (!shell?.isConnected || version !== taskListVersions[archived]) return;
  if (archived) Studio.archivedTasks = data?.tasks || [];
  else {
    // 合并保留已加载的任务：切换对话流时会按 flow 里的 id 补取旧任务，
    // 不能被下一次 40 条的新列表覆盖丢掉。
    const byId = new Map((Studio.tasks || []).map((t) => [t.id, t]));
    (data?.tasks || []).forEach((t) => byId.set(t.id, t));
    Studio.tasks = [...byId.values()].sort((a, b) => (b.created_at || 0) - (a.created_at || 0));
  }
  if (archived === !!Studio.showArchived) {
    if (archived || Studio.flowReady) {
      sFlowPaintBar();
      sPaintTaskList(($('#st-q-task')?.value || '').trim());
    }
  }
  if (!archived && shell.querySelector('#st-prompt')) sPaintRecent();
}

/* ---------------- 研究任务：对话流（本地分组） ----------------
 * 研究任务按「对话流」组织：用户在同一个对话里连续发起多个任务，
 * 点「新对话」开始空白对话，之前对话里的任务自动保留在「历史对话」中。
 * 分组只存浏览器 localStorage（按账号分 key），任务与产物仍由后端保存。 */
function sFlowKey() {
  const uid = Studio.me && Studio.me.user && Studio.me.user.id;
  return 'kunai.studio.flows.' + (uid || 'anon');
}

function sFlowLoad() {
  try {
    const v = JSON.parse(localStorage.getItem(sFlowKey()) || 'null');
    if (v && Array.isArray(v.flows)) {
      v.flows.sort((a, b) => (b.ts || 0) - (a.ts || 0));
      return v;
    }
  } catch (e) { /* 损坏按空处理 */ }
  return { cur: '', flows: [] };
}

function sFlowSave(store, skipCloud) {
  store.flows = store.flows
    .filter((f) => f.taskIds && f.taskIds.length)
    .map((f) => ({ ...f, taskIds: [...new Set(f.taskIds)] }))
    .sort((a, b) => (b.ts || 0) - (a.ts || 0))
    .slice(0, 100);
  if (store.cur && !store.flows.some((f) => f.id === store.cur)) store.cur = '';
  try { localStorage.setItem(sFlowKey(), JSON.stringify(store)); } catch (e) { /* 满了或隐私模式 */ }
  if (!skipCloud) sFlowCloudPush(store);
}

/* ---------- 研究任务对话流：云端同步（登录后按账号存服务器，换设备也能看到历史对话） ---------- */
let sFlowCloudState = 'idle';   // idle → pulling → ready；拉取完成前不向云端写，避免覆盖服务器上的历史
let sFlowCloudUid = '';
function sFlowCloudOn() {
  return !!(Studio.me && Studio.me.user && Studio.me.user.id);
}
function sFlowCloudSend(store) {
  if (!sFlowCloudOn()) return;
  const payload = {
    cur: store.cur || '',
    flows: (store.flows || []).map((f) => ({ id: f.id, title: f.title || '', ts: f.ts || 0, taskIds: f.taskIds || [] })),
  };
  fetch('/api/studio/cloud/flows', {
    method: 'PUT', credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
  }).catch(() => { /* 离线时本地仍有记录，下次打开再补 */ });
}
function sFlowCloudPush(store) {
  if (sFlowCloudState !== 'ready') return;
  sFlowCloudSend(store);
}
async function sFlowCloudPull() {
  if (!sFlowCloudOn()) return null;
  let remote = null;
  try {
    const r = await fetch('/api/studio/cloud/flows', { credentials: 'same-origin', cache: 'no-store' });
    if (!r.ok) return null;
    remote = await r.json();
  } catch (e) { return null; }
  const store = sFlowLoad();
  const remoteFlows = (remote && remote.flows) || [];
  if (!remoteFlows.length) {
    // 云端还没有：把本机已有的分组传上去（升级前留下的历史对话）
    if (store.flows.length) sFlowCloudSend(store);
    return store;
  }
  const byId = new Map(store.flows.map((f) => [f.id, f]));
  for (const rf of remoteFlows) {
    const lf = byId.get(rf.id);
    if (!lf) { byId.set(rf.id, rf); continue; }
    const ids = [...new Set([...(lf.taskIds || []), ...(rf.taskIds || [])])];
    byId.set(rf.id, { ...rf, ts: Math.max(lf.ts || 0, rf.ts || 0), taskIds: ids });
  }
  const merged = { cur: (remote && remote.cur) || store.cur || '', flows: [...byId.values()] };
  if (merged.cur && !merged.flows.some((f) => f.id === merged.cur)) merged.cur = '';
  sFlowSave(merged, true);
  // 本机有、云端没有的分组（离线期间新增的）补传
  const remoteIds = new Set(remoteFlows.map((f) => f.id));
  if (merged.flows.some((f) => !remoteIds.has(f.id))) sFlowCloudSend(merged);
  return merged;
}

function sFlowTitle(q) {
  const t = String(q || '').replace(/\s+/g, ' ').trim();
  return (t.length > 24 ? t.slice(0, 24) + '…' : t) || '新对话';
}

function sFlowWhen(ts) {
  const d = new Date(ts || Date.now());
  const now = new Date();
  const hm = String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0');
  return d.toDateString() === now.toDateString() ? '今天 ' + hm : (d.getMonth() + 1) + '月' + d.getDate() + '日 ' + hm;
}

function sFlowCurrent(store) {
  return (store.flows || []).find((f) => f.id === store.cur) || null;
}

/* 首次打开：把服务器上已有任务迁成一条历史对话；
 * 之后出现未归属任何对话的任务（例如别处新建）放进当前对话，保证都能看到。 */
function sFlowSync() {
  // 登录用户：首次进入先拉一次云端对话流，合并后再重绘（拉到之前不向云端写）
  const uid = sFlowCloudOn() ? String(Studio.me.user.id) : '';
  if (uid !== sFlowCloudUid) { sFlowCloudUid = uid; sFlowCloudState = 'idle'; }
  if (uid && sFlowCloudState === 'idle') {
    sFlowCloudState = 'pulling';
    sFlowCloudPull().then((merged) => {
      sFlowCloudState = 'ready';
      if (merged && $('#st-flow-title')) {
        sFlowPaintBar();
        sPaintTaskList(($('#st-q-task')?.value || '').trim());
      }
    });
  }
  const key = sFlowKey();
  const store = sFlowLoad();
  const all = Studio.tasks || [];
  let raw = null;
  try { raw = localStorage.getItem(key); } catch (e) { raw = null; }
  if (raw === null && all.length) {
    const ids = all.map((t) => t.id);
    const oldest = all[all.length - 1] || all[0];
    const id = 'f' + (oldest.created_at || Date.now()).toString(36);
    store.flows.push({ id, title: sFlowTitle(oldest.title || oldest.prompt || '历史任务'),
      ts: (all[0].created_at || Date.now() / 1000) * 1000, taskIds: ids });
    store.cur = id;
    sFlowSave(store);
    return store;
  }
  const known = new Set(store.flows.flatMap((f) => f.taskIds || []));
  const orphans = all.filter((t) => !known.has(t.id));
  if (orphans.length) {
    let f = sFlowCurrent(store);
    if (!f) {
      const oldest = orphans[orphans.length - 1] || orphans[0];
      f = { id: 'f' + (oldest.created_at || Date.now()).toString(36),
            title: sFlowTitle(oldest.title || oldest.prompt || '新对话'), ts: Date.now(), taskIds: [] };
      store.flows.unshift(f);
      store.cur = f.id;
    }
    orphans.forEach((t) => { if (!f.taskIds.includes(t.id)) f.taskIds.push(t.id); });
    f.ts = Math.max(f.ts || 0, ...orphans.map((t) => (t.created_at || 0) * 1000));
    sFlowSave(store);
  }
  return store;
}

function sFlowPaintBar() {
  const el = $('#st-flow-title');
  if (!el) return;
  const store = sFlowLoad();
  const cur = sFlowCurrent(store);
  el.textContent = cur ? cur.title : '新对话';
  el.title = cur ? cur.title : '新对话';
  const n = store.flows.length;
  const hn = $('#st-flow-n');
  if (hn) hn.textContent = n ? '(' + n + ')' : '';
  const list = $('#st-flow-list');
  if (list && !list.hidden) {
    const flows = [...store.flows].sort((a, b) => (b.ts || 0) - (a.ts || 0));
    list.innerHTML = n
      ? flows.map((f) => '<button type="button" class="st-flow-item' + (f.id === store.cur ? ' on' : '')
        + '" data-flow="' + sEsc(f.id) + '"><b>' + sEsc(f.title) + '</b><small>'
        + sFlowWhen(f.ts) + ' · ' + f.taskIds.length + ' 个任务</small></button>').join('')
      : '<div class="st-flow-empty">还没有历史对话</div>';
  }
}

function sFlowAddTask(task) {
  if (!task || !task.id) return;
  const store = sFlowLoad();
  let f = sFlowCurrent(store);
  if (!f) {
    f = { id: 'f' + Date.now().toString(36), title: sFlowTitle(task.title || task.prompt || ''), ts: Date.now(), taskIds: [] };
    store.flows.unshift(f);
    store.cur = f.id;
  }
  if (!f.taskIds.includes(task.id)) f.taskIds.push(task.id);
  f.ts = Date.now();
  sFlowSave(store);
  sFlowPaintBar();
}

function sFlowForgetTask(id) {
  const store = sFlowLoad();
  store.flows.forEach((f) => { f.taskIds = (f.taskIds || []).filter((x) => x !== id); });
  sFlowSave(store);
  sFlowPaintBar();
}

function sFlowFocusTask(id) {
  const store = sFlowLoad();
  const hit = store.flows.find((f) => (f.taskIds || []).includes(id));
  if (hit && hit.id !== store.cur) {
    store.cur = hit.id;
    sFlowSave(store);
    sFlowPaintBar();
  }
}

async function sFlowOpen(id) {
  const store = sFlowLoad();
  const f = store.flows.find((x) => x.id === id);
  if (!f) return;
  store.cur = id;
  sFlowSave(store);
  const have = new Map((Studio.tasks || []).map((t) => [t.id, t]));
  const missing = (f.taskIds || []).filter((tid) => !have.has(tid));
  for (const tid of missing.slice(0, 60)) {
    try {
      const d = await api('/api/agent/tasks/' + encodeURIComponent(tid));
      if (d && d.task) have.set(tid, d.task);
    } catch (e) { /* 任务可能已删除 */ }
  }
  Studio.tasks = [...have.values()].sort((a, b) => (b.created_at || 0) - (a.created_at || 0));
  sFlowPaintBar();
  sPaintTaskList(($('#st-q-task')?.value || '').trim());
  if (Studio.task && !(f.taskIds || []).includes(Studio.task.id)) sResetCompose();
}

function sFlowNew() {
  const store = sFlowLoad();
  store.cur = '';
  sFlowSave(store);
  const list = $('#st-flow-list');
  if (list) list.hidden = true;
  $('#st-flow-hist')?.setAttribute('aria-expanded', 'false');
  sResetCompose();
  sFlowPaintBar();
  sPaintTaskList(($('#st-q-task')?.value || '').trim());
  toast('已开始新对话，之前的任务保存在「历史对话」里');
}

async function sArchiveTask(id, archived) {
  try {
    await api('/api/agent/tasks/' + encodeURIComponent(id) + '/archive',
      { method: 'POST', body: JSON.stringify({ archived }) });
  } catch (e) { toast(e.message, true); return; }
  toast(archived ? '已归档，可在「已归档」里找回' : '已取消归档');
  if (archived && Studio.task && Studio.task.id === id) sResetCompose();
  // sLoadTasks 会合并保留旧任务，归档后要显式从当前列表移除，否则会残留
  if (archived) Studio.tasks = (Studio.tasks || []).filter((t) => t.id !== id);
  // 两个列表都会变；未归档列表还驱动首屏「最近任务」
  const shell = document.querySelector('.studio');
  sLoadTasks(shell, false);
  sLoadTasks(shell, true);
}

async function sDeleteTask(id, title) {
  if (!confirm('删除任务「' + (title || id) + '」？\n\n步骤记录和所有产物文件会一起删除，无法恢复。'
    + '\n只想从列表里收起来的话，用「归档」。')) return;
  try {
    await api('/api/agent/tasks/' + encodeURIComponent(id), { method: 'DELETE' });
  } catch (e) { toast(e.message, true); return; }
  toast('任务已删除');
  if (Studio.task && Studio.task.id === id) sResetCompose();
  Studio.tasks = (Studio.tasks || []).filter((t) => t.id !== id);
  Studio.archivedTasks = (Studio.archivedTasks || []).filter((t) => t.id !== id);
  sFlowForgetTask(id);
  sPaintTaskList(($('#st-q-task')?.value || '').trim());
  if ($('#st-prompt')) sPaintRecent();
}

/* 工作台侧栏底部的环境信息。
 *
 * 原来这里把「昵称 · 管理员 / 算力 1,600 · Plus」又写了一遍，
 * 而侧栏最底部的用户头像区已经显示同样的内容 —— 同一屏里同一组数据出现两次，
 * 用户第一反应是"是不是没加载对"，而不是"这里也有一份"。
 *
 * 现在只保留侧栏用户区**没有**的信息：沙箱类型、GPU 状态。
 * 而且压成一行：「本地 · CPU」，点开才看详情。
 * 登录态也不在这里重复：没登录时用户区自己会写「点此登录」。
 */
function sPaintMe() {
  const el = $('#st-me');
  if (!el) return;
  const env = Studio.env || {};
  const sb = env.sandbox || {};
  const cp = env.compute || {};
  const sbOk = !!sb.available;
  const gpuOk = !!cp.ready;
  // 一行摘要：两个状态点 + 极短文案。信息密度够，又不跟侧栏抢位置。
  const bits = [
    '<span class="st-env-i"><span class="dot ' + (sbOk ? 'ok' : 'warn') + '"></span>'
      + sEsc(sb.kind || 'local') + '</span>',
    '<span class="st-env-i"><span class="dot ' + (gpuOk ? 'ok' : 'warn') + '"></span>'
      + (gpuOk ? 'GPU ¥' + (cp.balance || 0).toFixed(0) : 'CPU') + '</span>',
  ];
  const detail = gpuOk
    ? 'GPU 已接入 AutoDL，余额 ¥' + (cp.balance || 0).toFixed(2)
    : 'GPU 未接入，重计算任务将用本机 CPU 运行（会慢很多）';
  el.innerHTML = '<div class="st-env-line" title="' + sEsc(detail) + '">'
    + bits.join('<span class="st-env-sep">·</span>')
    + '<button class="st-env-more" id="st-env-more" title="环境详情">?</button>'
    + '</div>';
  const b = document.getElementById('st-env-more');
  if (b) b.onclick = () => toast(detail);
}

function sPaintTaskList(q) {
  const host = $('#st-tasks');
  if (!host) return;
  const kw = (q || '').toLowerCase();
  const archivedView = !!Studio.showArchived;
  const store = archivedView ? null : sFlowSync();
  const curFlow = store ? sFlowCurrent(store) : null;
  const flowIds = new Set(curFlow ? curFlow.taskIds : []);
  if (!archivedView) sFlowPaintBar();
  const src = (archivedView ? Studio.archivedTasks : Studio.tasks) || [];
  // 正常视图只看当前对话流里的任务；搜索时跨全部未归档任务查
  const rows = src.filter((t) => !kw || (t.title || '').toLowerCase().includes(kw) || (t.prompt || '').toLowerCase().includes(kw))
    .filter((t) => archivedView || kw || flowIds.has(t.id));
  const cnt = $('#st-task-count');
  if (cnt) cnt.textContent = rows.length ? String(rows.length) : '';
  if (!rows.length) {
    host.innerHTML = '<div class="st-empty-sm">'
      + (kw ? '没有匹配的任务。' : archivedView ? '没有已归档的任务。'
        : (!curFlow ? '新对话，还没有任务。写一句研究目标开始。'
          : '这个对话中还没有任务，写一句研究目标开始。'))
      + '</div>';
    return;
  }
  const busy = (t) => t.status === 'queued' || t.status === 'running';
  // 行本身不能是 <button>：按钮里不能再嵌按钮，所以外层用 div，打开/归档/删除各是一个按钮
  host.innerHTML = rows.map((t) => {
    const st = S_STATUS[t.status] || ['—', 'wait'];
    const active = Studio.task && Studio.task.id === t.id ? ' active' : '';
    const prog = t.steps_total ? Math.round(100 * t.steps_done / t.steps_total) : 0;
    return '<div class="st-task' + active + '" data-id="' + sEsc(t.id) + '">'
      + '<button class="st-task-open" type="button" title="' + sEsc(t.title) + '">'
      + '<span class="st-task-h"><span class="st-task-dot ' + st[1] + '"></span>'
      + '<span class="st-task-t">' + sEsc(t.title) + '</span></span>'
      + '<span class="st-task-m"><span class="st-task-st ' + st[1] + '">' + st[0] + '</span>'
      + '<span>' + sAgo(t.created_at) + '</span>'
      + (t.steps_total ? '<span class="st-task-p">' + prog + '%</span>' : '') + '</span>'
      + '</button>'
      + '<span class="st-task-acts">'
      + '<button class="st-task-act" type="button" data-act="archive"'
      + ' title="' + (archivedView ? '取消归档' : '归档') + '" aria-label="'
      + (archivedView ? '取消归档 ' : '归档 ') + sEsc(t.title) + '">'
      + (archivedView ? '还原' : '归档') + '</button>'
      + '<button class="st-task-act del" type="button" data-act="delete"'
      + (busy(t) ? ' disabled title="运行中的任务不能删除，先暂停"' : ' title="删除"')
      + ' aria-label="删除 ' + sEsc(t.title) + '">删除</button>'
      + '</span></div>';
  }).join('');
  host.querySelectorAll('.st-task').forEach((row) => {
    const id = row.dataset.id;
    const t = rows.find((x) => x.id === id) || {};
    row.querySelector('.st-task-open').onclick = () => { sOpenTask(id); sDrawer(false); };
    row.querySelector('[data-act="archive"]').onclick = (e) => {
      e.stopPropagation();
      sArchiveTask(id, !archivedView);
    };
    row.querySelector('[data-act="delete"]').onclick = (e) => {
      e.stopPropagation();
      sDeleteTask(id, t.title);
    };
  });
}

/* ============================ 撰写区 ============================ */
// 静态双螺旋插画。以深度决定两条链的遮挡与亮度，避免缩放后出现锯齿。
function stPaintHelix(canvas) {
  if (!window.CanvasRenderingContext2D) return;
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  ctx.scale(2, 2);
  const gradient = ctx.createLinearGradient(0, 0, 446, 0);
  gradient.addColorStop(0, '#adaaff');
  gradient.addColorStop(0.3, '#865bff');
  gradient.addColorStop(0.61, '#3672ff');
  gradient.addColorStop(1, '#1bc9cf');
  ctx.fillStyle = ctx.strokeStyle = gradient;
  ctx.lineCap = 'round';

  function bead(x, y, radius, alpha) {
    ctx.globalAlpha = alpha;
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, 2 * Math.PI);
    ctx.fill();
  }
  function line(a, b, width, alpha) {
    ctx.globalAlpha = alpha;
    ctx.lineWidth = width;
    ctx.beginPath();
    ctx.moveTo(a.x, a.y);
    ctx.lineTo(b.x, b.y);
    ctx.stroke();
  }
  // 稀疏的分子网格位于双链后方。
  const nodes = [];
  for (let i = 1; i <= 86; i++) {
    const point = { x: (i * 163) % 448, y: 72 + 65 * Math.sin(i * 8.13) };
    for (const node of nodes) {
      if (Math.hypot(point.x - node.x, point.y - node.y) < 48) line(point, node, 0.75, 0.16);
    }
    bead(point.x, point.y, i % 7 === 0 ? 3 : 1.6, i % 7 === 0 ? 0.54 : 0.28);
    nodes.push(point);
  }
  function strand(x, phase, offset = 0) {
    const angle = x / 34 + phase + offset;
    const z = Math.cos(angle);
    return { x: x + 13 * z, y: 80 - 0.09 * (x - 224) + 39 * Math.sin(angle), z };
  }
  for (let x = 0; x <= 460; x += 7) {
    const a = strand(x, 0);
    const b = strand(x, Math.PI);
    line(a, b, 2, 0.36);
    bead(a.x, a.y, 2.6, 0.7);
    bead(b.x, b.y, 2.6, 0.7);
  }
  for (const phase of [0, Math.PI]) {
    for (let x = 0; x < 456; x += 2) {
      const point = strand(x, phase);
      line(point, strand(x + 2, phase), 3 + point.z, 0.72 + point.z * 0.26);
      for (let j = -4; j <= 4; j++) {
        const p = strand(x, phase, j * 0.074);
        bead(p.x + j * 0.4, p.y, 1.05 + p.z * 0.28, 0.64 - Math.abs(j) * 0.1);
      }
    }
  }
}

function stWorkflow() {
  return KWF.STAGES.filter(stage => stage.flow).map(stage => {
    const item = stage.items[0];
    return `<a data-tone="${stage.tone}" href="${item.href}" data-tip="${sEsc(item.desc)}">
      <span>${KWF.icon(item.ico, 19)}</span>${sEsc(stage.cn)}
    </a>`;
  }).join(ic('chevron', 15));
}

function stQuickLinks() {
  const catalog = App.catalog || {};
  const tools = [
    ['临床统计', 'stats', 'stats', 'meth', '生成基线表，进行回归、生存分析和统计检验'],
    ['影像组学', 'radiomics', 'scan', 'prus', '处理医学影像，提取和筛选影像组学特征'],
    ['机器学习', 'ml', 'ml', 'hema', '选择模型、训练并评估预测性能'],
    ['因果推断', 'causal', 'wizard', 'eosin', '选择混杂因素，估计干预效应'],
  ];
  return tools.map(([title, key, icon, tone, tip]) => {
    const line = (catalog.lines || []).find(item => item.key === key);
    const count = key === 'stats'
      ? (catalog.caps || []).filter(cap => cap.line === key).length
      : line?.count;
    const label = count ? count + (key === 'stats' ? ' 种方法' : ' 项工具') : '打开工作台';
    return `<a class="st-chip-link" href="#/line/${key}" data-tone="${tone}" data-tip="${tip}">
      <span class="st-chip-ico">${ic(icon, 24)}</span>
      <span class="st-chip-t"><b>${title}</b><small>${label}</small></span>
      ${ic('arrowUpRight', 15)}
    </a>`;
  }).join('');
}

const ST_PROMPTS = [
  ['chartGrid', '基线表', '按组比较患者的基线特征，汇总连续变量和分类变量，生成基线三线表。'],
  ['survival', '生存分析', '根据随访时间、结局事件和分组绘制 Kaplan–Meier 生存曲线，并比较各组生存情况。'],
  ['figures', '相关性热图', '选取表格中的数值变量，计算相关系数，绘制带变量标签和色标的相关性热图。'],
];

function sResetCompose() {
  sDrawer(false);
  sCloseStream();
  Studio.request++;
  Studio.materials = [];
  Studio.task = null;
  Studio.steps = [];
  Studio.artifacts = [];
  sPaintFiles();
  sClosePreview();
  if (location.hash.includes('?task=')) history.replaceState(null, '', '#/studio');
  const t = $('#st-title');
  if (t) t.textContent = '新任务';
  const st = $('#st-state');
  if (st) { st.textContent = '待开始'; st.className = 'chip'; }
  const body = $('#st-body');
  if (!body) return;
  const logged = Studio.me && Studio.me.logged_in;
  body.closest('.studio').classList.add('is-composing');
  const space = logged ? '我的云空间' : '本机资料空间';
  const prompts = ST_PROMPTS.map(([icon, name, prompt]) => `
    <button type="button" data-prompt data-tip="${sEsc(prompt)}">${ic(icon, 16)}${name}</button>`).join('');
  body.innerHTML = `
    <div class="st-hub">
      <header class="st-hero">
        <canvas width="896" height="300" aria-hidden="true"></canvas>
        <h2>从一个研究问题开始</h2>
        <p>添加数据与文献，Kunai 会匹配分析方法，生成图表与报告。</p>
      </header>
      <section class="st-brief" aria-label="新建研究">
        <div class="st-modes">
          <div id="st-mode" role="tablist" aria-label="使用方式">
            <button class="st-mode-b on" id="st-task-tab" data-m="task" type="button" role="tab"
              aria-selected="true" aria-controls="st-task-pane" data-tip="拆解研究目标，分步执行分析并保存产物">
              ${KWF.icon('studio', 20)}研究任务
            </button>
            <button class="st-mode-b" id="st-chat-tab" data-m="chat" type="button" role="tab" tabindex="-1"
              aria-selected="false" aria-controls="st-chat-pane" data-tip="结合资料回答问题，不创建计算任务">
              ${KWF.icon('chat', 20)}科研问答
            </button>
          </div>
          <button id="st-mention-btn" type="button" data-tip="选择技能或批处理工具">
            ${ic('mention', 17)}技能与工具
          </button>
        </div>
        <div id="st-chat-pane" role="tabpanel" aria-labelledby="st-chat-tab" hidden></div>
        <div id="st-task-pane" class="st-composer" role="tabpanel" aria-labelledby="st-task-tab">
          <div class="st-writing">
            <textarea id="st-prompt" rows="3" aria-label="研究目标" placeholder="描述你的研究目标，或将数据表、参考文献拖到这里…"></textarea>
            <div class="st-examples" aria-label="示例提示词"><span>试试</span>${prompts}</div>
          </div>
          <div class="st-inputs" id="st-inputs">
            <div class="st-input-tools">
              <button type="button" id="st-add-files" data-tip="检查并上传表格、影像、标注或参考文档到${space}">
                ${ic('upload', 17)}上传文件</button>
              <input type="file" id="st-file" multiple accept=".csv,.xlsx,.docx,.pdf,.pptx,.txt,.md,.markdown,.json,.jsonl,.tsv,.xml,.r,.py,.log,.dcm,.nii,.nii.gz,.nrrd,.jpg,.jpeg,.png,.bmp,.tiff,.tif,.svs" hidden>
              <button type="button" id="st-cloud" aria-expanded="false" aria-controls="st-cloud-panel"
                data-tip="从${space}选择已上传的文件">${ic('cloud', 18)}<span id="st-space-name">${space}</span></button>
              <button type="button" id="st-paste-ref" aria-expanded="false" aria-controls="st-ref-panel"
                data-tip="粘贴研究背景、文献摘录或审稿意见">${ic('note', 17)}参考文本</button>
              <label class="st-opt" id="st-sample-opt" data-tip="用模拟表格演示分析流程。添加自己的数据表后自动关闭">
                <input type="checkbox" id="st-sample"><span>模拟数据</span>
              </label>
            </div>
            <div id="st-materials" aria-live="polite"></div>
            <section id="st-pairs" aria-label="影像与掩膜配对" hidden></section>
            <div id="st-upload-state" role="status"></div>
            <div class="st-file-panel" id="st-cloud-panel" hidden></div>
            <div class="st-file-panel" id="st-ref-panel" hidden>
              <textarea rows="3" id="st-ref-text" maxlength="30000" aria-label="参考文本" placeholder="粘贴参考段落、审稿意见或研究背景"></textarea>
              <button type="button" class="btn sm primary" id="st-ref-add">加入本次任务</button>
            </div>
          </div>
          <div class="st-composer-bar">
            <div id="st-model-hint"></div>
            <div class="st-opts">
              <label class="st-opt" data-tip="由不同角色协作规划、分析和复核。关闭后按顺序执行">
                <input type="checkbox" id="st-collab" checked>${ic('team', 17)}多角色协作
              </label>
              <label class="st-opt" data-tip="先检查分析方案，确认后继续执行。需开启多角色协作">
                <input type="checkbox" id="st-confirm">${ic('approve', 17)}先确认方案
              </label>
            </div>
            <button id="st-go" class="st-go" type="button" aria-keyshortcuts="Control+Enter Meta+Enter"
              data-tip="开始执行研究任务 · Ctrl / ⌘ + Enter">开始任务${ic('arrowRight', 18)}</button>
          </div>
        </div>
      </section>
      <div class="st-note warn" id="st-login-note" ${logged || !Studio.me ? 'hidden' : ''}>当前使用本机匿名空间。<a href="/portal.html">登录</a>后可使用个人资料和任务记录。</div>
      <section class="st-flow">
        <h3>研究流程</h3>
        <nav aria-label="研究流程">${stWorkflow()}</nav>
      </section>
      <section class="st-quick">
        <div class="st-quick-hd"><h3>常用工作台</h3>
          <a href="#/market?sec=analysis" data-tip="查看技能市场中的分析工具">全部工具${ic('chevron', 14)}</a>
        </div>
        <div class="st-quick-grid">${stQuickLinks()}</div>
      </section>
      <section class="st-recent" id="st-recent"></section>
    </div>`;
  stPaintHelix(body.querySelector('.st-hero canvas'));
  const prompt = $('#st-prompt');
  // 输入框默认给足高度（约 6 行），并随内容自动长高，最多到视口 55%
  const promptGrow = stAutoGrow(prompt, () => Math.round(Math.max(220, Math.min(window.innerHeight * 0.55, 560))));
  const mention = $('#st-mention-btn');
  mention.onclick = () => {
    prompt.focus();
    prompt.setRangeText('@', prompt.selectionStart, prompt.selectionEnd, 'end');
    prompt.dispatchEvent(new Event('input'));
  };
  body.querySelectorAll('[data-prompt]').forEach(button => {
    button.onclick = () => {
      const example = button.dataset.tip;
      if (ST_PROMPTS.some(([, , text]) => text === prompt.value)) prompt.value = '';
      prompt.value += (prompt.value.trim() ? '\n' : '') + example;
      prompt.focus();
      prompt.setSelectionRange(prompt.value.length, prompt.value.length);
      prompt.dispatchEvent(new Event('input'));
    };
  });
  $('#st-mode').onkeydown = event => {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
    event.preventDefault();
    const next = event.key === 'Home' ? $('#st-task-tab') : event.key === 'End'
      ? $('#st-chat-tab') : body.querySelector('.st-mode-b:not(.on)');
    next.click();
    next.focus();
  };

  body.querySelectorAll('.st-mode-b').forEach((b) => {
    b.onclick = () => {
      body.querySelectorAll('.st-mode-b').forEach((x) => {
        const on = x === b;
        x.classList.toggle('on', on);
        x.setAttribute('aria-selected', on ? 'true' : 'false');
        x.tabIndex = on ? 0 : -1;
      });
      const chat = b.dataset.m === 'chat';
      mention.hidden = chat;
      const ta = $('#st-prompt');
      const pane = $('#st-chat-pane');
      const comp = body.querySelector('.st-composer');
      const inputs = $('#st-inputs');
      const modelHint = $('#st-model-hint');
      if (chat) {
        // 对话模式：隐藏任务输入，显示聊天面板（复用 pages_chat 的能力）
        if (comp) comp.hidden = true;
        if (pane) { pane.hidden = false; stMountChat(pane); }
        pane.querySelector('.stc-in').before(inputs);
        // 面板刚从 hidden 恢复可见，重新量一次高度（隐藏时 scrollHeight 为 0）
        const chatIn = pane.querySelector('#stc-input');
        if (chatIn && chatIn._stGrow) chatIn._stGrow();
        // 科研问答与「研究任务」共用同一个模型偏好：把模型下拉移进问答面板，
        // 两处显示与切换的是同一个模型（/api/my/model），问答请求也按它计费。
        const slot = pane.querySelector('#stc-model-slot');
        if (slot && modelHint) slot.appendChild(modelHint);
      } else {
        comp.querySelector('.st-composer-bar').before(inputs);
        if (comp) comp.hidden = false;
        if (pane) pane.hidden = true;
        promptGrow();
        if (ta) ta.focus();
        const bar = comp.querySelector('.st-composer-bar');
        if (bar && modelHint) bar.insertBefore(modelHint, bar.firstChild);
      }
      inputs.classList.toggle('chat', chat);
      inputs.querySelector('#st-ref-add').textContent = chat ? '加入参考' : '加入本次任务';
      inputs.querySelector('#st-sample-opt').hidden = chat || Studio.materials.some(stMainTable);
      inputs.querySelectorAll('[data-pick]').forEach((btn) => {
        if (!btn.disabled) btn.textContent = chat ? '加入参考' : '加入任务';
      });
    };
  });
  $('#st-go').onclick = () => sStartTask();
  stBindMaterials();
  $('#st-collab').onchange = () => {
    $('#st-confirm').disabled = !$('#st-collab').checked;
    if ($('#st-confirm').disabled) $('#st-confirm').checked = false;
  };
  $('#st-prompt').addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') sStartTask();
  });
  stBindMention();
  // 模型行同时是**入口**：点一下打开模型配置弹窗。
  // 这功能一直存在（pages_chat.js 的 chatShowConfig），只是工作台这行是纯文本，
  // 用户看到「模型 deepseek-flash」却点不动，以为不支持接入自有模型。
  sPaintModelHint();
  sPaintRecent();
  const params = new URLSearchParams(location.hash.split('?')[1]);
  const skill = params.get('skill');
  if (params.get('create') === 'prompt' && App.creatorPrompt) {
    history.replaceState(null, '', '#/studio');
    prompt.value = App.creatorPrompt;
    delete App.creatorPrompt;
    prompt.dispatchEvent(new Event('input'));
    prompt.focus();
  } else if (params.get('create') === 'skill') {
    history.replaceState(null, '', '#/studio');
    const editor = $('#st-prompt');
    editor.value = '请帮我制作一个可复用的技能包，包含 SKILL.md、使用说明与示例。\n用途：\n输入：\n预期输出：';
    editor.focus();
    const start = editor.value.indexOf('用途：') + 3;
    editor.setSelectionRange(start, start);
  } else if (params.has('batch')) {
    const batch = params.get('batch');
    history.replaceState(null, '', '#/studio');
    const editor = $('#st-prompt');
    stBatchTools().then(tools => {
      if (!editor.isConnected || editor.value) return;
      const selected = tools.find(t => t.name === batch);
      if (!selected) return toast('这个批处理工具暂时无法使用', true);
      editor.value = '@' + selected.name + ' ';
      editor.focus();
      editor.dispatchEvent(new Event('input'));
    }).catch(() => toast('批处理目录读取失败，请重试', true));
  } else if (skill) {
    history.replaceState(null, '', '#/studio');
    const editor = $('#st-prompt');
    api('/api/market/installed').then(({ rows }) => {
      if (!editor.isConnected || editor.value) return;
      if (!rows.some((r) => r.name === skill && r.present)) {
        toast('该技能尚未安装或文件缺失，请回技能市场检查', true);
        return;
      }
      editor.value = '@' + skill + ' ';
      editor.focus();
      editor.setSelectionRange(editor.value.length, editor.value.length);
      editor.dispatchEvent(new Event('input'));
    }).catch(() => toast('读取已安装技能失败，请稍后重试', true));
  }
}

/* 模型下拉：点名字展开可选版本，选中即保存（/api/my/model），下一次任务按新版本计费。 */
async function sBindModelPick() {
  const btn = $('#st-model-pick');
  const menu = $('#st-model-menu');
  if (!btn || !menu) return;
  let data = null;
  const close = () => {
    menu.hidden = true;
    btn.setAttribute('aria-expanded', 'false');
    document.removeEventListener('pointerdown', outside);
    document.removeEventListener('keydown', escape);
  };
  const outside = event => {
    if (!menu.contains(event.target) && !btn.contains(event.target)) close();
  };
  const escape = event => {
    if (event.key === 'Escape') {
      close();
      btn.focus();
    }
  };
  const paintName = (d) => {
    const n = $('#st-model-name');
    if (!n) return;
    const cur = d.model || d.effective || '';
    const curProfile = d.profile_id || '';
    const hit = (d.choices || []).find((c) => c.id === cur && (c.profile_id || '') === curProfile)
      || (d.choices || []).find((c) => c.id === cur);
    n.textContent = hit ? hit.name : (cur || '未配模型');
  };
  const load = async () => {
    if (data) return data;
    try { data = await api('/api/my/model'); } catch (e) { data = { choices: [] }; }
    if (!btn.isConnected) return data;
    Studio.model = (data.model || '');
    paintName(data);
    return data;
  };
  load();
  btn.onclick = async (e) => {
    e.stopPropagation();
    if (!menu.hidden) { close(); return; }
    const d = await load();
    const cur = d.model || (d.effective || '');
    const curProfile = d.profile_id || '';
    const list = d.choices || [];
    const plat = list.filter((c) => (c.source || 'platform') !== 'own');
    const own = list.filter((c) => c.source === 'own');
    const itemHtml = (c) => {
      const pid = c.profile_id || '';
      const on = c.id === cur && pid === curProfile;
      const isOwn = c.source === 'own';
      const meta = isOwn
        ? (sEsc(c.tag || '自定义') + ' · 自己的 Key')
        : (sEsc(c.tag || '') + (c.factor ? ' · ' + c.factor + '× 任务积分' : ''));
      return '<button type="button" class="st-m-item' + (on ? ' on' : '') + '" role="option"'
        + ' data-m="' + sEsc(c.id) + '" data-p="' + sEsc(pid) + '">'
        + '<span>' + sEsc(c.name) + '</span><small>' + meta + '</small></button>';
    };
    let menuHtml = '';
    if (plat.length) {
      menuHtml += '<div class="st-m-head">平台模型 · 每个计费步骤至少 1 积分</div>'
        + plat.map(itemHtml).join('')
        + '<div class="st-m-head">模型额度用完后另计用量费，按配置倍率与实际成本折算积分取高。</div>';
    }
    if (own.length) {
      menuHtml += '<div class="st-m-head">自定义模型 · 使用自己的 Key，不消耗积分</div>'
        + own.map(itemHtml).join('');
    }
    menu.innerHTML = menuHtml || '<div class="st-m-item">没有可选模型</div>';
    if (!btn.isConnected) return;
    menu.hidden = false;
    btn.setAttribute('aria-expanded', 'true');
    document.addEventListener('pointerdown', outside);
    document.addEventListener('keydown', escape);
    menu.querySelectorAll('[data-m]').forEach((b) => {
      b.onclick = async (ev) => {
        ev.stopPropagation();
        try {
          const r = await api('/api/my/model', { method: 'POST', body: JSON.stringify({
            model: b.dataset.m, profile_id: b.dataset.p || '',
          }) });
          data = r;
          Studio.model = r.model;
          paintName(r);
          toast('已切换到 ' + (($('#st-model-name') || {}).textContent || r.effective));
        } catch (err) { toast(err.message, true); }
        close();
      };
    });
  };
}

function sPaintModelHint() {
  const hint = $('#st-model-hint');
  if (!hint) return;
  const env = Studio.env || {};
  const ready = !!env.llm?.ready;
  const model = sEsc(Studio.model || env.llm?.model || (Studio.env ? '未配置模型' : '读取模型…'));
  const source = env.llm?.own ? '个人模型' : env.llm?.vip_ai ? 'VIP · 平台 AI' : '';
  hint.innerHTML = `
    <button type="button" class="st-m-pick" id="st-model-pick" aria-haspopup="listbox"
      aria-controls="st-model-menu" aria-expanded="false" data-tip="选择任务模型，查看积分倍率" ${ready ? '' : 'disabled'}>
      ${ic('cpu', 17)}${source ? '<span>' + source + '</span>' : ''}<b id="st-model-name">${model}</b>${ic('chevron', 13)}
    </button>
    <div class="st-m-menu" id="st-model-menu" role="listbox" aria-label="选择模型" hidden></div>
    <button type="button" id="st-model-cfg" aria-label="模型配置" data-tip="配置模型与 API Key · 沙箱 ${sEsc(env.sandbox?.kind || 'local')}">
      ${ic('tune', 17)}
    </button>`;
  if (ready) sBindModelPick();
  $('#st-model-cfg').onclick = () => {
    if (typeof chatShowConfig === 'function') chatShowConfig();
    else toast('配置面板未加载，请刷新页面', true);
  };
}

function sPaintRecent() {
  const host = $('#st-recent');
  if (!host) return;
  const rows = (Studio.tasks || []).slice(0, 3);
  if (!rows.length) { host.innerHTML = ''; return; }
  // 首屏的「继续上次」是回到未完成任务的主入口：给进度条与「打开」，
  // 不用侧栏那种压缩排版——这里空间够，值得把状态说清楚。
  host.innerHTML = '<div class="st-recent-hd"><h3>最近任务</h3>'
    + '<a href="#/jobs">全部运行记录 →</a></div>'
    + '<div class="st-recent-list">' + rows.map((t) => {
      const st = S_STATUS[t.status] || ['—', 'wait'];
      const prog = t.steps_total ? Math.round(100 * t.steps_done / t.steps_total) : 0;
      return '<button class="st-recent-row" data-id="' + t.id + '" type="button">'
        + '<span class="chip ' + st[1] + '">' + st[0] + '</span>'
        + '<span class="st-recent-t"><b>' + sEsc(t.title) + '</b><small>'
        + sAgo(t.created_at)
        + (t.steps_total ? ' · ' + t.steps_done + '/' + t.steps_total + ' 步' : '')
        + '</small></span>'
        + '<span class="st-recent-bar" aria-hidden="true"><i style="width:' + prog + '%"></i></span>'
        + '<span class="st-recent-n">' + (t.steps_total ? prog + '%' : '—') + '</span>'
        + '<span class="st-recent-go" aria-hidden="true">→</span>'
        + '</button>';
    }).join('') + '</div>';
  host.querySelectorAll('.st-recent-row').forEach((b) => {
    b.onclick = () => sOpenTask(b.dataset.id);
  });
}

async function stBatchTools() {
  const catalog = await api('/api/tools/catalog');
  return catalog.categories.flatMap(group => group.tools)
    .filter(tool => tool.agent && tool.ready)
    .map(tool => ({
      name: tool.id, title: tool.title,
      formats: (tool.agent_formats || []).join(' / ') || '表格、文档、影像与标注',
    })).sort((a, b) => Number(b.name === 'structure_data') - Number(a.name === 'structure_data'));
}

function stBindMention() {
  const ta = $('#st-prompt');
  if (!ta || ta.dataset.mention === '1') return;
  ta.dataset.mention = '1';
  const box = document.createElement('div');
  box.className = 'st-mention';
  box.hidden = true;
  ta.after(box);
  let items = null;
  const close = () => { box.hidden = true; };
  ta.addEventListener('keydown', event => {
    if (event.key === 'Escape') close();
  });
  const load = async () => {
    if (items) return items;
    const [skills, tools] = await Promise.all([
      api('/api/market/installed').then(d => d.rows.filter(s => s.present)).catch(() => []),
      stBatchTools().catch(() => []),
    ]);
    items = [...tools.slice(0, 1), ...skills, ...tools.slice(1)];
    return items;
  };
  ta.addEventListener('input', async () => {
    const caret = ta.selectionStart;
    const m = ta.value.slice(0, caret).match(/@([A-Za-z0-9._\-一-龥]*)$/);
    if (!m) { close(); return; }
    const k = m[1].toLowerCase();
    const all = await load();
    if (document.activeElement !== ta || ta.selectionStart !== caret
        || !ta.value.slice(0, caret).endsWith(m[0])) return;
    const list = all.filter(s => !k || [s.name, s.title, s.formats, s.formats ? '批处理' : '技能']
      .join(' ').toLowerCase().includes(k));
    if (!list.length) {
      box.innerHTML = '<div class="st-mention-empty">没有匹配的技能或工具。'
        + '<a href="#/market">查看技能市场</a></div>';
      box.hidden = false;
      return;
    }
    box.innerHTML = list.map((s, i) => '<button type="button" data-mi="' + i + '">'
      + '<b>' + sEsc(s.title || s.name) + '</b><span>@' + sEsc(s.name)
      + (s.formats ? ' · 批处理 · ' + sEsc(s.formats) : '')
      + (s.version ? ' · v' + sEsc(s.version) : '') + '</span></button>').join('');
    box.scrollTop = 0;
    box.hidden = false;
    box.querySelectorAll('[data-mi]').forEach((b) => {
      b.onmousedown = event => event.preventDefault();
      b.onclick = () => {
        const s = list[+b.dataset.mi];
        const at = ta.value.slice(0, caret).replace(/@[^\s@]*$/, '@' + s.name + ' ');
        ta.value = at + ta.value.slice(caret);
        ta.focus();
        ta.selectionStart = ta.selectionEnd = at.length;
        close();
        ta.dispatchEvent(new Event('input'));
      };
    });
  });
  const dismiss = event => {
    if (event.relatedTarget !== ta && !box.contains(event.relatedTarget)) close();
  };
  ta.addEventListener('blur', dismiss);
  box.addEventListener('focusout', dismiss);
}


function stMainTable(m) {
  return m.kind === 'table' && m.analysis_table !== false;
}

function sFileMeta(m) {
  if (m.kind === 'original') return '原始文件 · ' + (m.size / 1024).toFixed(1) + ' KB';
  if (m.structure) return (m.structure.schema === 'COCO' ? 'COCO 标注' : stMainTable(m) ? '结构化表格' : '参考索引')
    + ' · ' + m.structure.rows + ' 条 · 已保留原件'
    + (m.redacted?.length ? ' · 已脱敏 ' + m.redacted.join('、') : '');
  if (m.kind === 'table') return m.rows + ' 行 × ' + m.columns + ' 列'
    + (m.redacted && m.redacted.length ? ' · 已脱敏 ' + m.redacted.join('、') : '');
  return (m.chars || 0) + ' 字' + (m.used_chars < m.chars ? ' · 引用前 ' + m.used_chars + ' 字' : '');
}

function stNeedsPairs(prompt) {
  return !/不要|无需|禁止|取消|仅上传|只上传|不执行/.test(prompt)
    && /(?:^|[^A-Za-z0-9])@(?:crop_max_roi|gen_roi_rad_features(?:_mt)?)(?![A-Za-z0-9_-]|\.[A-Za-z0-9_-])/.test(prompt);
}

function stBindPairs(items) {
  const panel = $('#st-pairs');
  const prompt = $('#st-prompt');
  const pairs = [{}];
  let mainId = '';
  let columns = [];
  let column = '';
  let enabled = false;
  let loadError = '';
  let checked = null;
  let checking = false;
  function clearCheck() {
    checked = null;
    panel.querySelectorAll('.st-pair-result').forEach(el => el.remove());
    panel.querySelectorAll('[aria-invalid]').forEach(el => el.removeAttribute('aria-invalid'));
    const check = panel.querySelector('[data-check-pairs]');
    if (check) check.querySelector('span').textContent = '检查配对';
  }
  function resultLine(i) {
    const row = checked?.rows[i];
    if (!row) return '';
    if (row.error) return '<div class="st-pair-result error" role="alert">' + sEsc(row.error) + '</div>';
    const parts = ['检查通过', row.size.join(' × '), '间距 ' + row.spacing.map(x => +x.toFixed(4)).join(' × ') + ' mm',
      '前景 ' + row.voxels.toLocaleString('zh-CN') + ' 体素'];
    if (row.clinical_row) parts.push('主表数据行 ' + row.clinical_row);
    return '<div class="st-pair-result">' + sEsc(parts.join(' · ')) + '</div>';
  }
  function resetCodes() {
    for (const pair of pairs) delete pair.code;
  }
  async function loadColumns() {
    const id = mainId;
    loadError = '';
    try {
      const data = await api('/api/agent/files/' + encodeURIComponent(id) + '/columns');
      if (mainId === id) columns = data.columns;
    } catch (error) {
      if (mainId === id) loadError = error.message;
    }
    if (mainId === id && panel.isConnected) render();
  }
  function render() {
    panel.hidden = !stNeedsPairs(prompt.value);
    const main = items.find(stMainTable);
    const canLink = !panel.hidden && main
      && /(?:^|[^A-Za-z0-9])@gen_roi_rad_features(?:_mt)?(?![A-Za-z0-9_-]|\.[A-Za-z0-9_-])/.test(prompt.value);
    const id = canLink ? main.file_id : '';
    if (id !== mainId) {
      clearCheck();
      mainId = id;
      enabled = false;
      columns = [];
      column = '';
      loadError = '';
      resetCodes();
    }
    if (panel.hidden) return;
    const files = items.filter(m => m.file_id && /\.nii(?:\.gz)?$/i.test(m.original_name || m.name));
    const valid = new Set(files.map(m => m.file_id));
    const used = new Set();
    for (const pair of pairs) {
      for (const role of ['image_id', 'mask_id']) {
        if (!valid.has(pair[role])) {
          if (pair[role]) {
            clearCheck();
            delete pair.code;
          }
          delete pair[role];
        }
        else used.add(pair[role]);
      }
    }
    const select = (i, role, label) => {
      const current = pairs[i][role];
      return '<label>' + label + '<select aria-label="病例 ' + (i + 1) + ' ' + label
        + '" data-pair="' + i + '" data-role="' + role + '"><option value="">请选择</option>'
        + files.map(m => '<option value="' + sEsc(m.file_id) + '"'
          + (current === m.file_id ? ' selected' : used.has(m.file_id) ? ' disabled' : '')
          + '>' + sEsc(m.original_name || m.name) + ' · ' + m.file_id.slice(-5) + '</option>').join('')
        + '</select></label>';
    };
    const completed = pairs.filter(p => p.image_id && p.mask_id).length;
    panel.classList.toggle('st-linked', enabled);
    const controls = canLink ? '<div class="st-clinical-link"><label><input type="checkbox" id="st-link-main"'
      + (enabled ? ' checked' : '') + '>关联临床主表</label><span>' + sEsc(main.name) + ' · ' + main.rows + ' 行</span>'
      + (enabled ? '<label>编号列<select id="st-link-column"><option value="">'
        + (columns.length ? '请选择' : loadError ? '读取失败' : '正在读取…') + '</option>'
        + columns.map(c => '<option value="' + sEsc(c) + '"' + (column === c ? ' selected' : '') + '>'
          + sEsc(c) + '</option>').join('') + '</select></label>'
        + (loadError ? '<button type="button" data-retry-columns>重新读取</button>' : '') : '')
      + '</div>' : '';
    panel.innerHTML = '<header><strong>影像与掩膜配对</strong><span>'
      + (files.length < 2 ? '需添加 .nii 或 .nii.gz 影像和掩膜' : '已配对 ' + completed
        + ' 组 · ' + (files.length - used.size) + ' 份未选')
      + '</span><button type="button" data-check-pairs' + (checking ? ' disabled' : '') + '>'
      + ic('scan', 15) + '<span>' + (checking ? '检查中…' : checked ? '重新检查' : '检查配对')
      + '</span></button></header>' + controls
      + pairs.map((pair, i) => '<div class="st-pair"><b>病例 ' + String(i + 1).padStart(2, '0') + '</b>'
        + select(i, 'image_id', '影像') + select(i, 'mask_id', '掩膜')
        + (enabled ? '<label>编号<input type="text" autocomplete="off" data-code="' + i
          + '" aria-label="病例 ' + (i + 1) + ' 主表编号" placeholder="主表编号" value="'
          + sEsc(pair.code || '') + '"></label>' : '')
        + '<button type="button" data-drop-pair="' + i + '" aria-label="移除病例 ' + (i + 1)
        + '" title="移除配对">×</button></div>' + resultLine(i)).join('')
      + (pairs.length < 6 && files.length >= 2 * (pairs.length + 1)
        ? '<button type="button" data-add-pair>＋ 添加病例</button>' : '');
  }
  panel.oninput = event => {
    clearCheck();
    if (event.target.hasAttribute('data-code')) pairs[+event.target.dataset.code].code = event.target.value;
  };
  panel.onchange = event => {
    if (event.target.id === 'st-link-main') {
      enabled = event.target.checked;
      if (enabled && !columns.length) loadColumns();
      render();
      return;
    }
    if (event.target.id === 'st-link-column') {
      column = event.target.value;
      resetCodes();
      render();
      return;
    }
    const { pair, role } = event.target.dataset;
    if (pair == null) return;
    if (pairs[+pair][role]) delete pairs[+pair].code;
    pairs[+pair][role] = event.target.value;
    render();
    panel.querySelector('[data-pair="' + pair + '"][data-role="' + role + '"]').focus();
  };
  panel.onclick = event => {
    const button = event.target.closest('button');
    if (!button) return;
    if (button.hasAttribute('data-check-pairs')) {
      sStartTask(true);
      return;
    }
    if (button.hasAttribute('data-retry-columns')) {
      loadColumns();
      return;
    }
    clearCheck();
    if (button.hasAttribute('data-add-pair')) pairs.push({});
    else pairs.splice(+button.dataset.dropPair, 1);
    if (!pairs.length) pairs.push({});
    render();
  };
  prompt.addEventListener('input', () => { clearCheck(); render(); });
  Studio.pairError = (message, field) => {
    clearCheck();
    const error = document.createElement('div');
    error.className = 'st-pair-result error';
    error.setAttribute('role', 'alert');
    error.textContent = message;
    const row = field?.closest('.st-pair, .st-clinical-link');
    if (row) row.after(error);
    else panel.append(error);
    field?.setAttribute('aria-invalid', 'true');
    field?.focus();
    error.scrollIntoView({ block: 'nearest' });
  };
  Studio.checkPairs = async (body, force) => {
    if (!force && checked?.valid && checked.body === body) return true;
    checking = true;
    checked = null;
    render();
    try {
      const result = await api('/api/agent/tasks/roi-check', { method: 'POST', body });
      if (!panel.isConnected) return false;
      checked = { ...result, body };
      return result.valid;
    } finally {
      checking = false;
      render();
      panel.querySelector('.st-pair-result.error')?.scrollIntoView({ block: 'nearest' });
    }
  };
  Studio.roiPairs = pairs;
  Studio.clinicalLink = () => enabled ? {
    file_id: mainId, column, codes: pairs.map(pair => (pair.code || '').trim()),
  } : null;
  return render;
}

function stBindMaterials() {
  const items = Studio.materials;
  const renderPairs = stBindPairs(items);
  const input = $('#st-file');
  const zone = $('#st-inputs');
  const list = $('#st-materials');
  const cloud = $('#st-cloud-panel');
  const status = $('#st-upload-state');
  const start = $('#st-go');
  const toggle = $('#st-cloud');
  const sample = $('#st-sample');
  let refreshCloud = null;
  const closeCloud = () => {
    cloud.hidden = true;
    toggle.setAttribute('aria-expanded', 'false');
    refreshCloud = null;
  };
  function render() {
    renderPairs();
    const primary = items.find(stMainTable);
    if (primary) sample.checked = false;
    $('#st-sample-opt').hidden = !!primary || zone.classList.contains('chat');
    list.innerHTML = items.map((m, i) => '<div class="st-file-row">'
      + '<span class="st-file-purpose">' + (m === primary ? '主分析表' : m.kind === 'table' ? '参考表' : m.kind === 'original' ? '原件' : '参考资料') + '</span>'
      + '<span class="st-file-title">' + sEsc(m.name) + '<small>' + sEsc(sFileMeta(m)) + '</small></span>'
      + (stMainTable(m) && m !== primary ? '<button type="button" data-main="' + i + '">设为主表</button>' : '')
      + '<button type="button" data-remove="' + i + '" title="从本次任务移除" aria-label="移除 ' + sEsc(m.name) + '">移除</button></div>').join('');
  }
  function add(item) {
    if (items.length >= 12) { toast('单次任务最多添加 12 份资料', true); return false; }
    if (item.file_id && items.some((m) => m.file_id === item.file_id)) {
      toast('这份资料已加入任务'); return false;
    }
    items.push(item);
    render();
    return true;
  }
  list.onclick = (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.dataset.main != null) items.unshift(items.splice(+b.dataset.main, 1)[0]);
    if (b.dataset.remove != null) items.splice(+b.dataset.remove, 1);
    render();
    if (refreshCloud) refreshCloud();
  };
  async function sendFile(file, choice) {
    const body = new FormData();
    body.append('file', file);
    if (choice) body.append('choice', choice);
    const path = '/api/agent/files' + (choice ? '' : '/inspect');
    const res = await fetch(path, { method: 'POST', body });
    const data = await res.json();
    if (!res.ok || (choice && !data.item)) {
      throw new Error(data.detail?.message || data.detail || '无法处理文件');
    }
    return data;
  }

  function confirmBatch(batch) {
    const dialog = document.createElement('dialog');
    dialog.className = 'st-check';
    dialog.setAttribute('aria-labelledby', 'st-check-title');
    const ready = batch.filter(({ report }) => !report.standard && report.tool).length;
    dialog.innerHTML = '<form method="dialog"><h2 id="st-check-title">上传前检查</h2>'
      + '<p>共 ' + batch.length + ' 份文件，' + ready + ' 份可结构化。处理后保留原件和分析副本。</p>'
      + '<ul>' + batch.map(({ file, report }) => '<li><strong>' + sEsc(file.name) + '</strong>'
        + '<span>' + (report.standard ? (report.schema === 'COCO' ? 'COCO 标注' : '表格结构正常') : sEsc(report.title)) + '</span>'
        + '<small>' + sEsc(report.issues.join(' · ')) + '</small></li>').join('') + '</ul>'
      + '<footer><button type="submit" value="cancel">取消</button>'
      + '<button type="submit" value="raw">仅上传原始文件</button>'
      + (ready ? '<button type="submit" value="structure">同意批量结构化</button>' : '')
      + '</footer></form>';
    zone.append(dialog);
    return new Promise(resolve => {
      dialog.onclose = () => {
        dialog.remove();
        resolve(dialog.returnValue || 'cancel');
      };
      dialog.showModal();
    });
  }

  async function upload(files, retryModes = new Map()) {
    if (!files.length || start.disabled) return;
    if (files.length + items.length > 12) { toast('单次任务最多添加 12 份资料', true); return; }
    closeCloud();
    const controls = [start, toggle, $('#st-add-files'), $('#st-paste-ref')];
    controls.forEach(button => { button.disabled = true; });
    const failed = [];
    const batch = [];
    let saved = 0;
    try {
      for (const file of files) {
        if (!zone.isConnected) return;
        if (retryModes.has(file)) {
          batch.push({ file, mode: retryModes.get(file) });
          continue;
        }
        status.textContent = '正在检查 ' + file.name;
        try {
          const report = await sendFile(file);
          batch.push({ file, report });
        } catch (err) { failed.push({ file, message: err.message }); }
      }
      if (!zone.isConnected || !batch.length) return;
      const pending = batch.filter(entry => entry.report);
      const choice = pending.some(entry => !entry.report.standard) ? await confirmBatch(pending) : 'default';
      if (choice === 'cancel') {
        failed.push(...batch.filter(entry => entry.mode).map(entry => ({ ...entry, message: '等待重试' })));
        return;
      }
      for (const entry of batch) {
        if (!zone.isConnected) return;
        const { file, report } = entry;
        let mode = entry.mode;
        if (report) {
          const keepOriginal = choice === 'raw' || !report.tool || (report.standard && report.schema === 'COCO');
          mode = keepOriginal ? 'raw' : report.standard ? 'default' : choice;
        }
        status.textContent = (mode === 'structure' ? '正在结构化 ' : '正在上传 ') + file.name;
        try {
          const data = await sendFile(file, mode);
          if (zone.isConnected) add(data.item);
          saved++;
        } catch (err) { failed.push({ file, mode, message: err.message }); }
      }
    } finally {
      status.textContent = saved ? '已保存 ' + saved + ' 份文件' : '';
      if (failed.length) {
        const retry = document.createElement('button');
        retry.type = 'button';
        retry.textContent = '重试失败文件（' + failed.length + '）';
        retry.onclick = () => upload(failed.map(item => item.file),
          new Map(failed.filter(item => item.mode).map(item => [item.file, item.mode])));
        status.append(retry);
        for (const item of failed) {
          const row = document.createElement('div');
          row.textContent = item.file.name + ' · ' + item.message;
          status.append(row);
        }
      }
      controls.forEach(button => { button.disabled = false; });
    }
  }
  $('#st-add-files').onclick = () => input.click();
  input.onchange = () => { upload(Array.from(input.files)); input.value = ''; };
  const composer = zone.closest('.st-brief');
  composer.ondragover = (e) => { e.preventDefault(); zone.classList.add('drag'); };
  composer.ondragleave = () => zone.classList.remove('drag');
  composer.ondrop = (e) => {
    e.preventDefault();
    zone.classList.remove('drag');
    upload(Array.from(e.dataTransfer.files));
  };
  const paste = $('#st-paste-ref');
  const setReference = open => {
    $('#st-ref-panel').hidden = !open;
    paste.setAttribute('aria-expanded', String(open));
  };
  paste.onclick = () => {
    closeCloud();
    const pane = $('#st-ref-panel');
    setReference(pane.hidden);
    if (!pane.hidden) $('#st-ref-text').focus();
  };
  $('#st-ref-add').onclick = () => {
    const box = $('#st-ref-text');
    const text = box.value.trim();
    if (!text) { box.focus(); return; }
    if (add({ name: '参考文本 · ' + text.slice(0, 18), text, chars: text.length, kind: 'reference' })) {
      box.value = '';
      setReference(false);
    }
  };
  toggle.onclick = async () => {
    if (!cloud.hidden) { closeCloud(); return; }
    setReference(false);
    cloud.hidden = false;
    toggle.setAttribute('aria-expanded', 'true');
    cloud.textContent = '正在读取资料…';
    try {
      const d = await api('/api/agent/files');
      cloud.innerHTML = '<div class="st-cloud-info"><input type="search" placeholder="搜索文件名" aria-label="搜索文件名">'
        + '<small>已用 ' + (d.used / 1048576).toFixed(1) + ' MB / ' + (d.quota / 1073741824).toFixed(1)
        + ' GB</small></div><div class="st-cloud-list"></div>';
      const search = cloud.querySelector('input');
      const rows = cloud.querySelector('.st-cloud-list');
      const paint = () => {
        rows.innerHTML = d.items.map((m, i) => {
          if (!m.name.toLowerCase().includes(search.value.toLowerCase())) return '';
          const on = items.some((a) => a.file_id === m.file_id);
          return '<div class="st-file-row"><span class="st-file-title">' + sEsc(m.name)
            + '<small>' + sEsc(sFileMeta(m)) + ' · ' + sAgo(m.created_at) + '</small></span>'
            + '<a href="/api/agent/files/' + encodeURIComponent(m.file_id) + '" download>下载</a>'
            + (m.original_name ? '<a href="/api/agent/files/' + encodeURIComponent(m.file_id) + '?original=true" download>原件</a>' : '')
            + '<button type="button" data-pick="' + i + '"' + (on ? ' disabled>已加入'
              : zone.classList.contains('chat') ? '>加入参考' : '>加入任务') + '</button></div>';
        }).join('') || '<small>' + (d.items.length ? '没有匹配的资料' : '上传后，文件会保存在这里。') + '</small>';
      };
      rows.onclick = (e) => {
        const b = e.target.closest('[data-pick]');
        if (b && add(d.items[+b.dataset.pick])) paint();
      };
      search.oninput = paint;
      refreshCloud = paint;
      paint();
    } catch (err) { cloud.textContent = '读取失败 · ' + err.message; }
  };
}

function stCommitReference() {
  const box = $('#st-ref-text');
  if (box.value.trim()) $('#st-ref-add').click();
  return !box.value.trim();
}

async function sStartTask(checkOnly = false) {
  const ta = $('#st-prompt');
  if (!ta) return;
  const prompt = (ta.value || '').trim();
  if (!prompt) { toast('先写一句任务描述', true); return; }
  const btn = $('#st-go');
  if (!btn || btn.disabled) return;
  if (!stCommitReference()) return;
  const pairs = stNeedsPairs(prompt) ? Studio.roiPairs : [];
  if (pairs.some(pair => !pair.image_id || !pair.mask_id)) {
    Studio.pairError('请为每个病例选择影像和掩膜',
      Array.from($('#st-pairs').querySelectorAll('[data-pair]')).find(el => !el.value));
    return;
  }
  const link = pairs.length ? Studio.clinicalLink() : null;
  if (link && !link.column) {
    Studio.pairError('请选择临床主表的病例编号列', $('#st-link-column'));
    return;
  }
  if (link) {
    const invalid = link.codes.findIndex((code, i) => !code || link.codes.indexOf(code) !== i);
    if (invalid >= 0) {
      Studio.pairError('请为每个病例填写唯一的主表编号', $('#st-pairs [data-code="' + invalid + '"]'));
      return;
    }
  }
  const collab = $('#st-collab') ? $('#st-collab').checked : true;
  const confirmFirst = $('#st-confirm') ? $('#st-confirm').checked : false;
  const body = JSON.stringify({
    prompt,
    materials: Studio.materials.map(({ name, file_id, text }) => ({ name, file_id, text })),
    roi_pairs: pairs.map(({ image_id, mask_id }) => ({ image_id, mask_id })),
    clinical_link: link,
    use_sample: $('#st-sample').checked,
    mode: collab ? 'collab' : 'loop',
    interactive: confirmFirst,
    model: Studio.model || '',
  });
  btn.disabled = true;
  const zone = $('#st-inputs');
  try {
    if (pairs.length) {
      zone.inert = true;
      ta.readOnly = true;
      const valid = await Studio.checkPairs(body, checkOnly);
      if (!valid || !ta.isConnected || ta.value.trim() !== prompt) return;
    }
    if (checkOnly) return;
    const d = await api('/api/agent/tasks', { method: 'POST', body });
    sFlowAddTask(d.task);
    await sLoadTasks();
    sOpenTask(d.task.id);
  } catch (e) {
    if (pairs.length && ta.isConnected) {
      zone.inert = false;
      const caseNumber = e.message.match(/病例\s*(\d+)/)?.[1];
      const field = caseNumber ? $('#st-pairs [data-code="' + (Number(caseNumber) - 1) + '"]') : null;
      Studio.pairError(e.message, field);
    } else toast(e.message, true);
  } finally {
    zone.inert = false;
    ta.readOnly = false;
    btn.disabled = false;
  }
}

/* ============================ 任务详情 ============================ */
async function sOpenTask(id, quiet) {
  sFlowFocusTask(id);
  sCloseStream();
  const request = ++Studio.request;
  let d;
  try {
    d = await api('/api/agent/tasks/' + encodeURIComponent(id));
  } catch (e) {
    if (request !== Studio.request || !$('#st-body')) return;
    if (quiet && !Studio.task?.status) sResetCompose();
    toast(e.message, true);
    return;
  }
  if (request !== Studio.request || !$('#st-body')) return;
  if (!Studio.task || Studio.task.id !== id) sClosePreview();
  Studio.task = d.task;
  history.replaceState(null, '', '#/studio?task=' + encodeURIComponent(id));
  Studio.steps = d.steps || [];
  Studio.artifacts = d.artifacts || [];
  Studio.collab = d.collaboration || null;
  sPaintTaskList();
  sPaintTask();
  sMaybePurchase(d.task);
  if (['queued', 'running'].includes(d.task.status) || d.running) sOpenStream(id);
}

/* 任务因会员额度 / 积分用完而暂停时，弹出购买页并高亮「单独购买积分」。每个任务只弹一次。 */
function sMaybePurchase(t) {
  if (!t || t.status !== 'paused' || typeof window.openPurchase !== 'function') return;
  const err = String(t.error || '');
  if (!(/积分/.test(err) && /(用完|不足)/.test(err))) return;
  const key = String(t.id) + '|' + err;
  Studio.purchaseShown = Studio.purchaseShown || {};
  if (Studio.purchaseShown[key]) return;
  Studio.purchaseShown[key] = true;
  window.openPurchase(err, null, { focus: 'points' });
}

function sOpenStream(id) {
  sCloseStream();
  // 环境没有 EventSource（jsdom、部分内嵌 WebView、旧内核）时退回轮询：
  // 进度是产品的核心卖点，不能因为浏览器缺一个 API 就整页不可用。
  if (typeof EventSource !== 'function') {
    sPollStream(id);
    return;
  }
  const es = new EventSource('/api/agent/tasks/' + encodeURIComponent(id) + '/stream');
  Studio.es = es;
  es.addEventListener('step', (ev) => {
    if (Studio.es !== es) return;
    let s;
    try { s = JSON.parse(ev.data); } catch (e) { return; }
    const i = Studio.steps.findIndex((x) => x.id === s.id);
    if (i >= 0) Studio.steps[i] = s; else Studio.steps.push(s);
    Studio.steps.sort((a, b) => a.seq - b.seq);
    sPaintStepsOnly();
  });
  es.addEventListener('state', (ev) => {
    if (Studio.es !== es) return;
    let s = {};
    try { s = JSON.parse(ev.data); } catch (e) { /* 忽略 */ }
    if (Studio.task) {
      Studio.task.status = s.status || Studio.task.status;
      Studio.task.compute_spent = s.compute_spent;
      Studio.task.error = s.error || '';
      if (s.plan) Studio.task.plan = s.plan;
      if (s.artifacts) Studio.artifacts = s.artifacts;
    }
    sPaintStateChip();
    sPaintStepsOnly();
    sPaintArts();
    sPaintFiles();
    if (['done', 'failed', 'cancelled', 'paused', 'waiting'].includes(s.status)) {
      sCloseStream();
      sOpenTask(id, true);
      sLoadTasks();
    }
  });
  es.addEventListener('end', () => { if (Studio.es === es) sCloseStream(); });
  es.onerror = () => {
    if (Studio.es !== es) return;
    sCloseStream();
    sPollStream(id);
  };
}

function sCloseStream() {
  if (Studio.es) {
    try { Studio.es.close(); } catch (e) { /* 忽略 */ }
    Studio.es = null;
  }
  if (Studio.poll) {
    clearTimeout(Studio.poll);
    Studio.poll = null;
  }
}

/* 轮询兜底：与 SSE 拉同一份数据，只是频率低。终态到达后自动停。 */
function sPollStream(id) {
  const request = Studio.request;
  const tick = async () => {
    let d;
    try {
      d = await api('/api/agent/tasks/' + encodeURIComponent(id));
    } catch (e) {
      if (request === Studio.request) Studio.poll = setTimeout(tick, 3000);
      return;
    }
    if (request !== Studio.request || !$('#st-body')) return;
    Studio.task = d.task;
    Studio.steps = d.steps || [];
    Studio.artifacts = d.artifacts || [];
    Studio.collab = d.collaboration || null;
    sPaintRoles();
    sPaintStepsOnly();
    sPaintArts();
    sPaintFiles();
    sPaintStateChip();
    sPaintTaskList();
    if (['done', 'failed', 'cancelled', 'paused', 'waiting'].includes(d.task.status)) {
      Studio.poll = null;
      sPaintTask();
      sLoadTasks();
      sMaybePurchase(d.task);
      return;
    }
    Studio.poll = setTimeout(tick, 1500);
  };
  Studio.poll = setTimeout(tick, 800);
}

function sPaintStateChip() {
  const el = $('#st-state');
  if (!el) return;
  const t = Studio.task || {};
  const skipped = t.status === 'done' && Studio.steps.some((s) => s.status === 'skipped');
  const st = skipped ? ['部分完成', 'warn'] : S_STATUS[t.status] || ['—', 'wait'];
  el.textContent = st[0] + (t.compute_spent ? ' · ' + t.compute_spent + ' 算力' : '');
  el.className = 'chip ' + st[1];
}

function sPaintTask() {
  const t = Studio.task;
  const body = $('#st-body');
  if (!t || !body) return;
  body.closest('.studio').classList.remove('is-composing');
  $('#st-title').textContent = t.title || '任务';
  sPaintStateChip();
  body.innerHTML = ''
    + '<div class="st-taskwrap">'
    + '  <div class="st-ask"><b>任务</b><p>' + sEsc(t.prompt) + '</p>'
    + '    <div class="st-ask-meta">' + sAgo(t.created_at)
    + ' · ' + (t.mode === 'graph' ? 'Graph 并行'
      : t.mode === 'collab' ? '多角色协作' : 'Loop 顺序')
    + (t.interactive ? ' · 人工确认' : '')
    + (t.compute_spent ? ' · 消耗 ' + t.compute_spent + ' 算力' : '') + '</div></div>'
    + sTaskMaterials(t)
    + '  <div class="st-actions">'
    + sTaskActions(t)
    + '  </div>'
    + (t.mode === 'collab' && ['running', 'waiting', 'paused'].includes(t.status) ? sFeedbackBox(t) : '')
    + '  <div class="st-sec st-plan" id="st-plan" aria-live="polite"></div>'
    + (t.mode === 'collab' ? '  <details class="st-sec"><summary>协作角色与交接</summary><div id="st-roles"></div></details>' : '')
    + '  <details class="st-sec"><summary>执行轨迹与审计</summary><div id="st-steps"></div></details>'
    + '  <div class="st-sec" id="st-repro-wrap"><h3>复现报告</h3><div id="st-repro"></div></div>'
    + '  <div class="st-sec"><h3>产物</h3><div id="st-arts"></div></div>'
    + '  <div class="st-sec" id="st-audit-wrap"></div>'
    + '</div>';
  bindTaskActions(t);
  sPaintRoles();
  sPaintStepsOnly();
  sPaintArts();
  sPaintFiles();
  sPaintRepro();
}

function sPaintRoles() {
  const host = $('#st-roles');
  if (!host) return;
  const c = Studio.collab || {};
  const roles = c.roles || [];
  if (!roles.length) {
    host.innerHTML = '<div class="st-empty-sm">角色信息准备中…</div>';
    return;
  }
  const recent = (c.handoffs || []).slice(-4).reverse();
  const mems = c.memory_notes || [];
  host.innerHTML = ''
    + '<div class="st-roles">' + roles.map((r) => (
      '<div class="st-role"><b>' + sEsc(r.name) + '</b>'
      + '<span>' + sEsc(r.duty) + '</span>'
      + '<em>输出：' + sEsc((r.outputs || []).join(' / ')) + '</em></div>'
    )).join('') + '</div>'
    + (mems.length
      ? '<div class="st-mem"><b>规划时参考的成功经验</b>'
        + mems.map((m) => '<span>#' + m.id + ' ' + sEsc(m.step_name || m.goal || '')
          + ' · ' + sEsc(m.summary || '') + '</span>').join('') + '</div>'
      : '')
    + (recent.length
      ? '<div class="st-handoffs">' + recent.map((h) => (
        '<div class="st-handoff"><span>#' + h.seq + ' ' + sEsc(h.step || '') + '</span>'
        + '<b>' + sEsc(h.from) + ' → ' + sEsc(h.to) + '</b>'
        + '<i>' + sEsc(h.reason || '') + '</i></div>'
      )).join('') + '</div>'
      : '<div class="st-empty-sm">执行后在这里显示角色交接。</div>');
}

function sTaskActions(t) {
  const live = ['queued', 'running', 'waiting'].includes(t.status);
  return ''
    + (live ? '<button class="btn sm ghost" data-act="pause">暂停</button>'
      : '<button class="btn sm primary" data-act="resume">'
        + (t.status === 'done' ? '重新运行' : '断点续跑') + '</button>')
    + (t.status === 'waiting'
      ? '<button class="btn sm primary" data-act="fb-continue">按当前计划继续</button>' : '')
    + '<a class="btn sm primary" href="/api/agent/tasks/' + encodeURIComponent(t.id)
    + '/report?format=docx" download data-tip="下载 Word 版研究报告，含步骤、研究初稿、图表与产物清单">下载报告</a>'
    + '<a class="btn sm ghost" href="/api/agent/tasks/' + encodeURIComponent(t.id)
    + '/report?format=html" download data-tip="下载可离线打开、可打印为 PDF 的 HTML 报告">HTML</a>'
    + '<button class="btn sm ghost" data-act="zip">下载可复现包</button>';
}

function sFeedbackBox(t) {
  const closed = ['done', 'failed', 'cancelled'].includes(t.status);
  return ''
    + '<div class="st-feedback">'
    + '<div class="st-feedback-h"><b>调整研究路径</b><span>'
    + (t.status === 'waiting' ? '计划已暂停，等你确认或修改'
      : closed ? '任务已结束，反馈仅作记录' : '在下一步开始前生效')
    + '</span></div>'
    + '<textarea id="st-fb-msg" rows="2" placeholder="例如：先只做统计，不要论文；或：补一张生存曲线"'
    + (closed ? ' disabled' : '') + '></textarea>'
    + '<div class="row">'
    + '<button class="btn sm primary" data-act="fb-replan"' + (closed ? ' disabled' : '')
    + '>按反馈调整并继续</button>'
    + '<button class="btn sm ghost" data-act="fb-continue"' + (closed ? ' disabled' : '')
    + '>不修改，继续</button>'
    + '</div></div>';
}

function bindTaskActions(t) {
  document.querySelectorAll('.st-actions [data-act], .st-feedback [data-act]').forEach((b) => {
    b.onclick = async () => {
      const act = b.dataset.act;
      try {
        if (act === 'pause') {
          await api('/api/agent/tasks/' + t.id + '/pause', { method: 'POST' });
          toast('已请求暂停');
          sOpenTask(t.id);
        } else if (act === 'resume') {
          await api('/api/agent/tasks/' + t.id + '/resume', { method: 'POST' });
          toast('已继续，从上次完成处接着跑');
          sOpenTask(t.id);
        } else if (act === 'fb-replan' || act === 'fb-continue') {
          const box = $('#st-fb-msg');
          const msg = act === 'fb-continue' ? '' : ((box && box.value) || '').trim();
          if (act === 'fb-replan' && !msg) { toast('先写一句要改什么', true); return; }
          await api('/api/agent/tasks/' + t.id + '/feedback', {
            method: 'POST',
            body: JSON.stringify({
              message: msg,
              action: act === 'fb-continue' ? 'continue' : 'replan',
              auto_resume: true,
            }),
          });
          toast(act === 'fb-continue' ? '已确认，继续执行' : '已提交，下一步开始前生效');
          sOpenTask(t.id);
        } else if (act === 'zip') {
          const zip = (Studio.artifacts || []).find((a) => a.name === 'deliverable.zip');
          if (zip) location.href = zip.url + '?download=1';
          else toast('本任务还没有可复现包', true);
        }
      } catch (e) { toast(e.message, true); }
    };
  });
}

const STEP_ICON = { plan: 'misc', code: 'misc', tool: 'tools', artifact: 'figures', llm: 'llm',
  shell: 'tools', browser: 'llm', checkpoint: 'jobs', need_input: 'assistant' };

const ROLE_LABEL = { planner: '规划者', coder: '编码者', executor: '执行者' };

function sClosePreview() {
  const pane = $('#st-prev');
  if (pane) { pane.hidden = true; pane.innerHTML = ''; }
  const studio = $('.studio');
  if (studio) studio.classList.remove('has-prev');
}

function sTaskMaterials(t) {
  const input = t.inputs || {};
  const labels = { data: '主分析表', table: '参考表', reference: '参考资料', original: '原件' };
  const pairs = new Map();
  (input.roi_pairs || []).forEach((pair, index) => {
    const prefix = '病例 ' + String(index + 1).padStart(2, '0');
    pairs.set(pair.image_id, prefix + ' · 影像');
    pairs.set(pair.mask_id, prefix + ' · 掩膜');
  });
  const rows = (input.materials || []).map((m) => {
    const name = m.file_id ? '<a href="/api/agent/files/' + encodeURIComponent(m.file_id)
      + '" download>' + sEsc(m.name) + '</a>' : sEsc(m.name);
    return '<div class="st-file-row"><span class="st-file-purpose">' + (pairs.get(m.file_id) || labels[m.role]) + '</span>'
      + '<span class="st-file-title">' + name + '</span><small>'
      + (m.role === 'original' ? '原始文件' : m.role === 'reference' ? m.chars + ' 字' : m.rows + ' 行 × ' + m.columns + ' 列') + '</small></div>';
  });
  if (input.use_sample && ((t.plan || {}).steps || []).some((s) => s.tool === 'make_dataset')) {
    rows.push('<div class="st-note warn">模拟数据 · 本次分析仅供演示</div>');
  }
  if (input.clinical_link) {
    const link = input.clinical_link;
    rows.push('<div class="st-file-row">临床主表 · ' + sEsc(link.column) + ' · '
      + link.rows.map((row, i) => '病例 ' + (i + 1) + ' 对应数据行 ' + (row + 1)).join('，') + '</div>');
  }
  return rows.length ? '<div class="st-task-inputs">' + rows.join('') + '</div>' : '';
}

function sPaintPlan() {
  const host = $('#st-plan');
  if (!host || !Studio.task) return;
  const specs = (Studio.task.plan || {}).steps || [];
  if (!specs.length) {
    host.textContent = Studio.task.error || (Studio.task.status === 'queued' ? '任务排队中' : '正在规划研究步骤…');
    return;
  }
  const labels = { pending: '待执行', running: '执行中', ok: '已完成', done: '已完成',
    failed: '失败', skipped: '已跳过' };
  const executed = Studio.steps.filter((s) => s.kind === 'tool' || s.kind === 'artifact');
  const used = new Set();
  let complete = 0;
  const rows = specs.map((p) => {
    const step = executed.find((s) => !used.has(s.seq) && (p.seq != null ? p.seq === s.seq : s.name === p.name));
    if (step) used.add(step.seq);
    const status = (step && step.status) || p.status || 'pending';
    if (['done', 'ok', 'failed', 'skipped'].includes(status)) complete++;
    let detail = p.skip_reason || p.detail || '';
    if (step && step.status === 'ok') {
      try {
        const result = JSON.parse(step.payload);
        detail = result.summary || result.note || detail;
      } catch (e) { /* 兼容旧任务的文本结果 */ }
    } else if (step) detail = step.error || step.payload || detail;
    const files = step ? Studio.artifacts.filter((a) => a.seq === step.seq) : [];
    return '<div class="st-plan-row" data-state="' + sEsc(status) + '"><span>' + sEsc(labels[status] || status)
      + '</span><div><b>' + sEsc(p.name) + '</b><small>' + sEsc(detail) + '</small>'
      + (files.length ? '<div class="st-plan-arts">' + files.map((a) => '<button type="button" data-aid="' + a.id + '">'
        + sEsc(a.name) + '</button>').join('') + '</div>' : '') + '</div></div>';
  });
  host.innerHTML = '<h3>执行计划 · ' + complete + ' / ' + specs.length + '</h3>'
    + '<progress max="' + specs.length + '" value="' + complete + '"></progress>' + rows.join('');
  host.onclick = (e) => {
    const button = e.target.closest('[data-aid]');
    if (button) sPreviewArtifact(+button.dataset.aid);
  };
}

function sPaintStepsOnly() {
  sPaintPlan();
  const host = $('#st-steps');
  if (!host) return;
  if (!Studio.steps.length) {
    host.innerHTML = '<div class="st-empty-sm">正在拆解任务…</div>';
    return;
  }
  host.innerHTML = Studio.steps.map((s) => {
    const cls = s.status === 'ok' ? 'ok' : s.status === 'failed' ? 'err'
      : s.status === 'skipped' ? 'skip' : 'run';
    const dur = s.started_at ? sDur(s.started_at, s.ended_at) : '';
    return '<div class="st-step ' + cls + '" data-seq="' + s.seq + '">'
      + '<span class="st-step-dot"></span>'
      + '<div class="st-step-main">'
      + '<div class="st-step-h"><b>' + sEsc(s.name) + '</b>'
      + (s.role ? '<span class="st-step-r st-role-' + sEsc(s.role) + '">'
        + sEsc(ROLE_LABEL[s.role] || s.role) + '</span>' : '')
      + '<span class="st-step-k">' + sEsc(s.kind) + '</span>'
      + '<span class="st-step-t">' + dur + '</span></div>'
      + (s.detail ? '<div class="st-step-d">' + sEsc(s.detail) + '</div>' : '')
      + (s.error ? '<div class="st-step-e">' + sEsc(s.error) + '</div>' : '')
      + '</div></div>';
  }).join('');
  host.querySelectorAll('.st-step').forEach((el) => {
    el.onclick = () => sShowStep(+el.dataset.seq);
  });
}

async function sShowStep(seq) {
  const st = Studio.steps.find((s) => s.seq === seq);
  if (!st) return;
  const wrap = $('#st-audit-wrap');
  if (!wrap) return;
  let text = st.payload || '';
  if (st.kind === 'artifact' && st.payload && st.payload.length > 400) text = st.payload.slice(-4000);
  wrap.innerHTML = ''
    + '<h3>步骤审计 · #' + seq + ' ' + sEsc(st.name) + '</h3>'
    + '<div class="st-audit">'
    + '<div class="st-kv"><span>状态</span><b>' + sEsc(st.status) + '</b></div>'
    + (st.role ? '<div class="st-kv"><span>角色</span><b>'
      + sEsc(ROLE_LABEL[st.role] || st.role) + '</b></div>' : '')
    + '<div class="st-kv"><span>输入哈希</span><b class="mono">' + sEsc(st.input_sha || '—') + '</b></div>'
    + '<div class="st-kv"><span>耗时</span><b>' + sDur(st.started_at, st.ended_at) + '</b></div>'
    + '<div class="st-kv"><span>消耗</span><b>' + (st.compute || 0) + ' 算力</b></div>'
    + (st.handoff && st.handoff.from
      ? '<div class="st-kv"><span>交接</span><b>' + sEsc(st.handoff.from) + ' → '
        + sEsc(st.handoff.to) + ' · ' + sEsc(st.handoff.reason || '') + '</b></div>'
        + '<pre class="st-pre">' + sEsc(JSON.stringify(st.handoff, null, 2)) + '</pre>' : '')
    + (st.memory_refs && st.memory_refs.length
      ? '<div class="st-kv"><span>复用经验</span><b>'
        + sEsc(st.memory_refs.join('、')) + '</b></div>' : '')
    + (window.KMd && text && /(^|\n)(#{1,6} |[-*] |\d+\. |```|\|.+\|)/.test(text)
      ? '<div class="kmd st-prev-md">' + KMd.render(text) + '</div>'
      : '<pre class="st-pre">' + sEsc(text || '（该步骤无附加输出）') + '</pre>')
    + '<div class="row"><button class="btn sm ghost" id="st-audit-x">收起</button></div>'
    + '</div>';
  const x = $('#st-audit-x');
  if (x) x.onclick = () => { wrap.innerHTML = ''; };
  wrap.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
}

const ART_ICON = { figure: 'figures', code: 'misc', data: 'data', tex: 'paper', pdf: 'paper',
  report: 'review', log: 'jobs', search: 'library' };

/* 产物的「下一步」：把产物接到流程里的下一个阶段，而不是停在下载按钮。
 * 只给有明确去处的类型：数据 → 临床统计，图 → 数据作图 / 投稿体检，文稿 → 研究方案。 */
const ART_NEXT = {
  data: [['stats', '拿去做统计', '#/stats', 'meth'], ['figures', '拿去作图', '#/figures', 'eosin']],
  figure: [['figures', '换模板重画', '#/figures', 'eosin'], ['figlab', '投稿前体检', '#/figspec', 'eosin']],
  tex: [['projects', '归入研究方案', '#/projects', 'hema']],
  pdf: [['projects', '归入研究方案', '#/projects', 'hema']],
  report: [['jobs', '查看运行记录', '#/jobs', 'curc']],
};

function sArtHandoff(a) {
  const nx = ART_NEXT[a.kind];
  if (!nx || !window.KWF) return '';
  return '<div class="wf-handoff">' + nx.map(([ico, label, href, tone]) =>
    '<a href="' + href + '" data-tone="' + tone + '">' + KWF.icon(ico, 14) + sEsc(label) + '</a>').join('')
    + '</div>';
}

function sPaintArts() {
  const host = $('#st-arts');
  if (!host) return;
  const arts = Studio.artifacts || [];
  if (!arts.length) {
    host.innerHTML = '<div class="st-empty-sm">产物会在步骤完成后出现在这里。</div>';
    return;
  }
  host.innerHTML = '<div class="st-arts">' + arts.map((a) => {
    const img = /^image\//.test(a.mime || '') && a.name !== 'figure1.svg';
    const head = img
      ? '<img class="st-art-img" loading="lazy" src="' + a.url + '" alt="' + sEsc(a.name) + '">'
      : '<div class="st-art-ico">' + ic(ART_ICON[a.kind] || 'misc', 22) + '</div>';
    return '<div class="st-art" data-id="' + a.id + '">' + head
      + '<div class="st-art-b"><div class="st-art-n">' + sEsc(a.name)
      + (a.version > 1 ? ' <em>v' + a.version + '</em>' : '') + '</div>'
      + '<div class="st-art-m">' + (a.kind || '') + ' · ' + Math.max(1, Math.round((a.size || 0) / 1024)) + ' KB</div>'
      + '<div class="st-art-a"><a href="' + a.url + '?download=1">下载</a>'
      + '<a href="' + a.url + '" target="_blank" rel="noopener">打开</a></div>'
      + sArtHandoff(a)
      + '</div></div>';
  }).join('') + '</div>';
  host.querySelectorAll('.st-art').forEach((el) => {
    el.onclick = (e) => {
      // 链接里有 SVG 图标，点中图标时 target 是 <path>，要用 closest 判断
      if (e.target.closest && e.target.closest('a')) return;
      sPreviewArtifact(+el.dataset.id);
    };
  });
}

/* ============================ 左栏产物文件树 + 右栏预览 ============================ */
const FILE_GROUP = [
  [/^image\//, '图'],
  [/csv|excel|sheet/, '数据'],
  [/pdf|word|markdown|text\/plain/, '报告'],
  [/python|javascript|json|xml|tex|x-r/, '代码'],
];
function fileGroup(a) {
  const m = (a.mime || '') + ' ' + (a.name || '');
  for (const [re, name] of FILE_GROUP) if (re.test(m)) return name;
  return '其他';
}

function sPaintFiles() {
  const host = $('#st-files');
  if (!host) return;
  const arts = Studio.artifacts || [];
  if (!arts.length) { host.hidden = true; host.innerHTML = ''; return; }
  const groups = {};
  arts.forEach((a) => { const g = fileGroup(a); (groups[g] = groups[g] || []).push(a); });
  host.hidden = false;
  host.innerHTML = '<div class="st-title">本任务产物 <i>' + arts.length + '</i></div>'
    + ['图', '数据', '报告', '代码', '其他'].filter((g) => groups[g]).map((g) => '<div class="st-fl-g">'
      + '<div class="st-fl-gh">' + g + '<i>' + groups[g].length + '</i></div>'
      + groups[g].map((a) => '<button type="button" class="st-fl" data-aid="' + a.id + '" title="' + sEsc(a.name) + '">'
        + '<span class="st-fl-i">' + ic(ART_ICON[a.kind] || 'misc', 14) + '</span>'
        + '<span class="st-fl-n">' + sEsc(a.name) + '</span></button>').join('')
      + '</div>').join('');
  host.querySelectorAll('[data-aid]').forEach((b) => {
    b.onclick = () => sPreviewArtifact(+b.dataset.aid);
  });
}

async function sPreviewArtifact(id) {
  const a = (Studio.artifacts || []).find((x) => x.id === id);
  const pane = $('#st-prev');
  if (!a || !pane) return;
  const mime = a.mime || '';
  const studio = document.querySelector('.studio');
  if (studio) studio.classList.add('has-prev');
  pane.hidden = false;
  const head = '<header class="st-prev-h"><div><b>' + sEsc(a.name) + '</b><small>'
    + (a.kind || fileGroup(a)) + ' · ' + Math.max(1, Math.round((a.size || 0) / 1024)) + ' KB'
    + (a.version > 1 ? ' · v' + a.version : '') + '</small></div>'
    + '<div class="st-prev-a"><a class="btn sm ghost" href="' + a.url + '?download=1">下载</a>'
    + '<button type="button" class="st-prev-x" id="st-prev-x" aria-label="关闭预览">×</button></div></header>';
  pane.innerHTML = head + '<div class="st-prev-b"><div class="st-empty-sm">读取中…</div></div>';
  $('#st-prev-x').onclick = sClosePreview;
  const box = pane.querySelector('.st-prev-b');
  if (/^image\//.test(mime)) {
    box.innerHTML = '<img class="st-prev-img" src="' + a.url + '" alt="' + sEsc(a.name) + '">';
    // 产物文件可能已被清理（接口回 410）：图裂了要说明原因，而不是留一个破图
    const img = box.querySelector('img');
    if (img) {
      img.onerror = () => {
        box.innerHTML = '<div class="st-empty-sm">这张图读不到了：产物文件可能已被清理。'
          + '完整文件请下载查看，或重新跑一次这个任务。</div>';
      };
    }
    return;
  }
  if (/pdf/.test(mime) || /\.pdf$/i.test(a.name)) {
    box.innerHTML = '<iframe class="st-prev-pdf" src="' + a.url + '" title="' + sEsc(a.name) + '"></iframe>';
    return;
  }
  const isText = /text\/|json|xml|javascript|csv|x-python|tex/.test(mime) || /\.(md|py|r|tex|json|csv|tsv|txt|log)$/i.test(a.name);
  if (!isText) {
    box.innerHTML = '<div class="st-empty-sm">该类型不支持内联预览，请下载查看。</div>';
    return;
  }
  try {
    const d = await api('/api/agent/artifacts/' + id + '/text');
    const text = d.text || '';
    if (/csv|tsv/.test(mime) || /\.(csv|tsv)$/i.test(a.name)) {
      const sep = /\.tsv$/i.test(a.name) ? '\t' : ',';
      const rows = text.split(/\r?\n/).filter(Boolean).slice(0, 60).map((r) => r.split(sep));
      box.innerHTML = '<div class="st-tbl-wrap"><table class="st-tbl"><tbody>'
        + rows.map((r, i) => '<tr>' + r.map((c) => (i ? '<td>' : '<th>') + sEsc(c) + (i ? '</td>' : '</th>')).join('')
          + '</tr>').join('') + '</tbody></table></div>'
        + (text.split(/\r?\n/).length > 60 ? '<p class="st-empty-sm">只显示前 60 行，完整内容请下载。</p>' : '');
      return;
    }
    // Markdown 产物（报告、SKILL.md、README）按排版显示，代码保留行号
    if (window.KMd && /\.(md|markdown)$/i.test(a.name)) {
      box.innerHTML = '<div class="kmd st-prev-md">' + KMd.render(text) + '</div>';
      return;
    }
    const lines = text.split('\n');
    const lang = (a.name.match(/\.(py|r|tex|json|js|sh|log|txt)$/i) || [, ''])[1].toLowerCase();
    box.innerHTML = '<div class="kmd-code-h st-prev-codeh"><span>' + sEsc(lang || 'text') + ' · ' + lines.length + ' 行</span>'
      + '<button type="button" class="kmd-copy-raw">复制全部</button></div>'
      + '<pre class="st-pre st-pre-num"><code>'
      + lines.map((l, i) => '<span class="ln">' + (i + 1) + '</span>' + sEsc(l)).join('\n') + '</code></pre>';
    const cp = box.querySelector('.kmd-copy-raw');
    if (cp) cp.onclick = () => {
      if (!navigator.clipboard) return;
      navigator.clipboard.writeText(text).then(() => { cp.textContent = '已复制'; })
        .catch(() => { cp.textContent = '复制失败'; });
    };
  } catch (e) {
    const gone = /410/.test(e.message || '');
    box.innerHTML = '<div class="st-empty-sm">' + (gone
      ? '这个文件读不到了：产物可能已被清理。重新跑一次任务会重新生成。'
      : '读取失败：' + sEsc(e.message)) + '</div>';
  }
}

/* ============================ 实验室抽屉 ============================ */
function sDrawerEl() {
  let d = document.getElementById('st-lab-drawer');
  if (d) return d;
  d = document.createElement('div');
  d.id = 'st-lab-drawer';
  d.className = 'st-modal';
  d.hidden = true;
  d.innerHTML = ''
    + '<div class="st-modal-card wide">'
    + '  <button class="st-modal-x" id="st-lab-x">×</button>'
    + '  <h2>实验室</h2>'
    + '  <p class="sub">kunai 预装的软件、数据库与模型，开箱即用。点「使用」会把 @ 提示带进任务。</p>'
    + '  <div class="st-tabs" id="st-lab-tabs"></div>'
    + '  <div class="st-lab-body">'
    + '    <div class="st-facets" id="st-facets"></div>'
    + '    <div class="st-lab-list">'
    + '      <div class="st-lab-tools">'
    + '        <input id="st-lab-q" placeholder="搜索">'
    + '        <span class="hint" id="st-lab-count"></span>'
    + '      </div>'
    + '      <div id="st-lab-items"></div>'
    + '    </div>'
    + '  </div>'
    + '</div>';
  document.body.appendChild(d);
  d.querySelector('#st-lab-x').onclick = () => { d.hidden = true; };
  d.onclick = (e) => { if (e.target === d) d.hidden = true; };
  const q = d.querySelector('#st-lab-q');
  q.oninput = (e) => { Studio.q = e.target.value.trim(); sLoadCatalog(); };
  return d;
}

const TABS = [['skill', '技能'], ['tool', '软件与工具'], ['database', '内置数据库'],
  ['model', '预训练模型']];

async function sOpenLab() {
  const d = sDrawerEl();
  d.hidden = false;
  sPaintLabTabs();
  await sLoadCatalog();
}

function sPaintLabTabs() {
  const host = document.getElementById('st-lab-tabs');
  if (!host) return;
  host.innerHTML = TABS.map(([k, cn]) => '<button class="st-tab'
    + (Studio.catalogTab === k ? ' on' : '') + '" data-k="' + k + '">' + cn + '</button>').join('');
  host.querySelectorAll('.st-tab').forEach((b) => {
    b.onclick = () => {
      Studio.catalogTab = b.dataset.k;
      Studio.catalogKind = b.dataset.k;
      Studio.discipline = '全部';
      sPaintLabTabs();
      sLoadCatalog();
    };
  });
}

async function sLoadCatalog() {
  const kind = Studio.catalogKind;
  try {
    const qs = new URLSearchParams({ kind: kind, q: Studio.q || '' });
    const d = await api('/api/agent/catalog?' + qs.toString());
    Studio.catalogItems = d.items || [];
    Studio.catalogDisc = d.disciplines || [];
    Studio.catalogCounts = d.counts || {};
  } catch (e) {
    Studio.catalogItems = [];
    Studio.catalogDisc = [];
  }
  sPaintFacets();
  sPaintCatalog();
}

function sPaintFacets() {
  const host = document.getElementById('st-facets');
  if (!host) return;
  const items = Studio.catalogDisc || [];
  const all = Studio.catalogItems.length;
  host.innerHTML = '<button class="st-facet' + (Studio.discipline === '全部' ? ' on' : '')
    + '" data-d="全部">全部 <span>' + all + '</span></button>'
    + items.map((d) => '<button class="st-facet'
      + (Studio.discipline === d.name ? ' on' : '') + '" data-d="' + sEsc(d.name) + '">'
      + ic(S_DISC_ICON[d.name] || 'misc', 14) + ' ' + sEsc(d.name)
      + ' <span>' + d.count + '</span></button>').join('');
  host.querySelectorAll('.st-facet').forEach((b) => {
    b.onclick = () => {
      Studio.discipline = b.dataset.d;
      sPaintCatalog();
      sPaintFacets();
    };
  });
}

function sPaintCatalog() {
  const host = document.getElementById('st-lab-items');
  const cnt = document.getElementById('st-lab-count');
  if (!host) return;
  let items = Studio.catalogItems || [];
  if (Studio.discipline !== '全部') {
    items = items.filter((i) => (i.discipline || '通用') === Studio.discipline);
  }
  if (cnt) cnt.textContent = items.length + ' 项';
  if (!items.length) {
    host.innerHTML = '<div class="st-empty-sm">没有匹配的条目。'
      + (Studio.catalogTab === 'skill' ? '可以在下面上传自己的技能。' : '') + '</div>';
    if (Studio.catalogTab === 'skill') host.innerHTML += sUploadSkillHTML();
    bindUploadSkill();
    return;
  }
  const groups = {};
  items.forEach((i) => {
    const k = i.discipline || '通用';
    (groups[k] = groups[k] || []).push(i);
  });
  host.innerHTML = Object.keys(groups).map((k) => ''
    + '<div class="st-group"><h4>' + sEsc(k) + ' <span>' + groups[k].length + '</span></h4>'
    + '<div class="st-grid">' + groups[k].map(cardHTML).join('') + '</div></div>').join('')
    + (Studio.catalogTab === 'skill' ? sUploadSkillHTML() : '');
  host.querySelectorAll('.st-card-use').forEach((b) => {
    b.onclick = () => {
      const slug = b.dataset.slug;
      const ui = b.dataset.ui;
      sDrawerEl().hidden = true;
      if (ui) { location.hash = ui; return; }
      if (!Studio.task) sResetCompose();
      const ta = document.getElementById('st-prompt');
      if (ta) {
        ta.value = (ta.value ? ta.value + ' ' : '') + '@' + slug + ' ';
        ta.focus();
      }
      toast('已把 @' + slug + ' 带进输入框');
    };
  });
  host.querySelectorAll('[data-pend]').forEach((el) => {
    el.onclick = () => sReviewSkill(+el.dataset.pend);
  });
  // 卡片标题可点开详情（技能包能看 SKILL.md 与代码）。
  // 之前卡片是纯展示，用户点「使用」前完全不知道包里写了什么。
  host.querySelectorAll('.st-card-h b[data-open]').forEach((el) => {
    el.onclick = () => sOpenPkg(el.dataset.open, el.dataset.kind || 'skill');
  });
  // 「详情」按钮跟点标题效果一样：标题在卡片顶部、字号小，不是所有人都想到去点它
  host.querySelectorAll('[data-det]').forEach((b) => {
    b.onclick = (e) => {
      e.stopPropagation();
      sOpenPkg(b.dataset.det, b.dataset.kind || 'skill');
    };
  });
  bindUploadSkill();
}

/* ---------------- 条目详情 ----------------
 * 技能一律走 Pages.pkgDetail —— 就是技能市场和侧栏实验室用的那个弹窗，
 * 左侧文件树（简介 / agents / references / scripts / LICENSE / SKILL.md），
 * 右侧简介 + 元数据 + 示例任务，点文件换源码。
 *
 * 之前这里另写了一套简化版（只列平铺文件名），结果同一个技能在三个入口
 * 长得不一样，用户以为是三个不同的库。统一到一处，样式只维护一份。
 */
async function sOpenPkg(slug, kind) {
  if ((kind || 'skill') === 'skill') {
    try {
      if (!Pages.pkgDetail) await EnsureRoute('pkg');
      Pages.pkgDetail(slug);
    } catch (e) { toast(e.message, true); }
    return;
  }
  // 非技能条目（软件 / 数据库 / 模型）没有包文件，只有登记信息，
  // 用轻量弹窗把关键字段摊开即可。
  let d;
  try {
    d = await api('/api/agent/catalog/item?slug=' + encodeURIComponent(slug)
      + '&kind=' + encodeURIComponent(kind || 'skill'));
  } catch (e) { toast(e.message, true); return; }
  const it = d.item || {};
  const mf = it.manifest || {};
  const rows = [
    ['分类', sEsc(it.category || '—')],
    ['学科', sEsc(it.discipline || '通用')],
    ['版本', sEsc(it.version || '—')],
    ['状态', mf.available === true ? '<span class="chip ok">已就绪</span>'
      : (mf.available === false ? '<span class="chip err">未安装</span>' : '未探测')],
  ];
  if (mf.path) rows.push(['路径', '<code>' + sEsc(mf.path) + '</code>']);
  if (mf.hint) rows.push(['说明', sEsc(mf.hint)]);
  const box = document.createElement('div');
  box.className = 'mk-modal';
  box.innerHTML = '<div class="mk-modal-c detail">'
    + '<button class="mk-modal-x">×</button>'
    + '<h3>' + sEsc(it.name || slug) + '</h3>'
    + (it.summary ? '<p class="mk-d-desc">' + sEsc(it.summary) + '</p>' : '')
    + '<table class="mk-d-meta">'
    + rows.map(([k, v]) => '<tr><th>' + k + '</th><td>' + v + '</td></tr>').join('')
    + '</table>'
    + '<div class="mk-d-act"><button class="btn ghost" data-cls>关闭</button></div>'
    + '</div>';
  document.body.appendChild(box);
  const close = () => box.remove();
  box.querySelector('.mk-modal-x').onclick = close;
  box.querySelector('[data-cls]').onclick = close;
  box.onclick = (e) => { if (e.target === box) close(); };
}

function cardHTML(i) {
  const st = i.status === 'approved' ? '' : (i.status === 'pending'
    ? '<span class="chip warn">待审核</span>'
    : '<span class="chip err">已驳回</span>');
  const mf = i.manifest || {};
  const ui = mf.ui_only ? mf.entry : '';
  /* 运行时是否真的装了：后端 seed 时探测，结果在 manifest.available。
   * 不显示"未安装"的话，用户点「使用」后编译失败会以为平台坏了。 */
  const avail = (mf.available === false)
    ? '<span class="chip err" title="' + sEsc(mf.hint || '') + '">未安装</span>'
    : (mf.available === true ? '<span class="chip ok">已就绪</span>' : '');
  return '<div class="st-card' + (mf.available === false ? ' off' : '') + '">'
    + '<div class="st-card-h">' + ic(S_DISC_ICON[i.discipline] || 'misc', 16)
    + '<b data-open="' + sEsc(i.slug) + '" data-kind="' + sEsc(i.kind || 'skill')
    + '" title="点开看包内容">' + sEsc(i.name) + '</b>'
    + (i.version ? '<span class="st-card-v">' + sEsc(i.version) + '</span>' : '')
    + avail + '</div>'
    + '<p>' + sEsc(i.summary || '') + '</p>'
    + (mf.available === false && mf.hint
      ? '<div class="st-card-hint">' + sEsc(mf.hint) + '</div>' : '')
    + '<div class="st-card-f"><span>' + sEsc(i.discipline || '通用') + ' · '
    + sEsc(i.category || '') + '</span>' + st
    + '<button class="st-card-det" data-det="' + sEsc(i.slug)
    + '" data-kind="' + sEsc(i.kind || 'skill') + '">详情</button>'
    + '<button class="st-card-use" data-slug="' + sEsc(i.slug) + '" data-ui="' + sEsc(ui) + '">使用</button></div>'
    + ((Studio.me && Studio.me.user && Studio.me.user.is_admin && i.status === 'pending')
      ? '<button class="st-card-review" data-pend="' + i.id + '">审核</button>' : '')
    + '</div>';
}

function sUploadSkillHTML() {
  const logged = Studio.me && Studio.me.logged_in;
  if (!logged) return '';
  return '<div class="st-upload">'
    + '<h4>上传技能</h4>'
    + '<p class="sub">zip 内含 SKILL.md 与脚本。上传后进入待审核，通过后才会出现在列表里。</p>'
    + '<div class="row"><input type="file" id="st-skill-file" accept=".zip">'
    + '<button class="btn sm primary" id="st-skill-up">上传</button></div>'
    + '<div class="hint" id="st-skill-hint"></div></div>';
}

function bindUploadSkill() {
  const btn = document.getElementById('st-skill-up');
  if (!btn) return;
  btn.onclick = async () => {
    const f = document.getElementById('st-skill-file');
    const hint = document.getElementById('st-skill-hint');
    if (!f || !f.files || !f.files[0]) { if (hint) hint.textContent = '先选一个 zip'; return; }
    const fd = new FormData();
    fd.append('file', f.files[0]);
    fd.append('name', f.files[0].name.replace(/\.zip$/i, ''));
    btn.disabled = true;
    try {
      const res = await fetch('/api/agent/catalog/skills', { method: 'POST', body: fd });
      const d = await res.json();
      if (!res.ok) throw new Error(d.detail || '上传失败');
      if (hint) hint.textContent = d.notice || '已提交审核';
      sLoadCatalog();
    } catch (e) {
      if (hint) hint.textContent = e.message;
    } finally {
      btn.disabled = false;
    }
  };
}

async function sReviewSkill(itemId) {
  const d = sDrawerEl();
  let list;
  try {
    list = await api('/api/agent/catalog/skills/pending');
  } catch (e) {
    toast(e.message, true);
    return;
  }
  const it = (list.items || []).find((x) => x.id === itemId);
  const box = document.getElementById('st-review-box');
  if (box) box.remove();
  const el = document.createElement('div');
  el.id = 'st-review-box';
  el.className = 'st-review';
  el.innerHTML = '<h4>审核技能 · ' + sEsc(it ? it.name : itemId) + '</h4>'
    + (window.KMd && it && it.skill_md
      ? '<div class="kmd st-prev-md">' + KMd.render(it.skill_md) + '</div>'
      : '<pre class="st-pre">' + sEsc((it && it.skill_md) || '（未读到 SKILL.md）') + '</pre>')
    + '<input id="st-review-note" placeholder="审核意见（可选）">'
    + '<div class="row"><button class="btn sm primary" id="st-approve">通过</button>'
    + '<button class="btn sm ghost" id="st-reject">驳回</button></div>';
  d.querySelector('.st-modal-card').appendChild(el);
  const doReview = async (decision) => {
    try {
      await api('/api/agent/catalog/skills/' + itemId + '/review', {
        method: 'POST',
        body: JSON.stringify({ decision: decision,
          comment: (document.getElementById('st-review-note') || {}).value || '' }),
      });
      toast(decision === 'approved' ? '已通过' : '已驳回');
      el.remove();
      sLoadCatalog();
    } catch (e) { toast(e.message, true); }
  };
  document.getElementById('st-approve').onclick = () => doReview('approved');
  document.getElementById('st-reject').onclick = () => doReview('rejected');
}

/* ============================ 账户抽屉 ============================ */
/* 账户面板的分区按用户实际的使用顺序排：先看额度够不够用，再看明细，最后才是资料与安全。
 * 「计划申请」已下线（后端 /apply 返回 410）；管理员操作统一去「管理后台」页，这里不再重复一套。 */
const ACCT_TABS = [['plan', '额度与会员'], ['invite', '邀请'], ['profile', '资料与安全']];

async function sOpenAccount() {
  let d = document.getElementById('st-acct-drawer');
  if (!d) {
    d = document.createElement('div');
    d.id = 'st-acct-drawer';
    d.className = 'st-modal';
    d.innerHTML = '<div class="st-modal-card wide">'
      + '<button class="st-modal-x" id="st-acct-x">×</button>'
      + '<h2>账户</h2><div class="st-acct-body" id="st-acct-body"></div></div>';
    document.body.appendChild(d);
    d.querySelector('#st-acct-x').onclick = () => { d.hidden = true; };
    d.onclick = (e) => { if (e.target === d) d.hidden = true; };
  }
  d.hidden = false;
  await sPaintAccount();
}

async function sPaintAccount() {
  const host = document.getElementById('st-acct-body');
  if (!host) return;
  let me;
  // 账户页用 billing 的汇总接口：它一次带回套餐/算力/GPU/模型额度/签到/订单/邀请，
  // 省掉五六个请求，也保证同一个页面里的数字来自同一快照。
  try { me = await api('/api/billing/me/summary'); } catch (e) {
    try { me = await api('/api/account/me'); } catch (e2) { me = null; }
  }
  Studio.me = me;
  if (!me || !me.logged_in) {
    host.innerHTML = '<p class="sub">尚未登录。<a href="/portal.html">去门户登录</a></p>';
    return;
  }
  const u = me.user;
  const plan = me.plan || {};
  const led = me.ledger || [];
  // 顶部快捷入口：头像点开不只是"看资料"，高频的是改模型和提工单。
  // 这几项原来散在侧栏各处，从头像进来的人找不到。
  const quick = [
    ['gear', '模型接入', 'acct-model', '接自有 / 本地模型'],
    ['chat', '账号与工单', '#/my/tickets', '提交问题、开发票'],
    ['account', '账户中心', '#/my', '个人资料、邀请、发票'],
  ];
  host.innerHTML = ''
    + '<div class="st-acct-quick">'
    + quick.map(([ico, name, act, desc]) => ''
      + '<button class="st-acct-q" data-act="' + act + '" data-tone="ink">'
      + '  <span class="st-acct-q-ico">' + (window.KWF ? KWF.icon(ico, 18) : '') + '</span>'
      + '  <b>' + name + '</b><small>' + desc + '</small>'
      + '</button>').join('')
    + '</div>'
    + '<div class="st-tabs">' + ACCT_TABS.map(([k, cn], i) => '<button class="st-tab'
      + (i === 0 ? ' on' : '') + '" data-k="' + k + '">' + cn + '</button>').join('') + '</div>'
    + '<div id="st-acct-pane"></div>';

  host.querySelectorAll('.st-acct-q').forEach((b) => {
    b.onclick = () => {
      const act = b.dataset.act;
      if (act === 'acct-model') {
        // 先关账户弹窗再开模型配置，否则两层遮罩叠在一起，返回时也乱
        const dr = document.getElementById('st-acct-drawer');
        if (dr) dr.hidden = true;
        if (typeof chatShowConfig === 'function') chatShowConfig();
        else toast('配置面板未加载，请刷新页面', true);
        return;
      }
      const dr = document.getElementById('st-acct-drawer');
      if (dr) dr.hidden = true;
      location.hash = act;
    };
  });
  const panes = {
    profile: () => ''
      + '<div class="st-kv"><span>昵称</span><b>' + sEsc(u.nickname) + '</b></div>'
      + '<div class="st-kv"><span>手机号</span><b>尾号 ' + sEsc(u.phone_tail || '****') + '</b></div>'
      + '<div class="st-kv"><span>角色</span><b>' + (u.is_admin ? '管理员' : '用户') + '</b></div>'
      + '<div class="st-kv"><span>方案</span><b>' + sEsc(plan.name || 'Free') + '</b></div>'
      + '<div class="row" style="margin-top:12px">'
      + '<button class="btn sm ghost" id="st-logout">退出登录</button>'
      + '<button class="btn sm ghost" id="st-logout-all">退出所有设备</button></div>',
    plan: () => {
      /* 三块额度必须分开显示：算力是永久余额，GPU 与模型额度是**限时**授权。
       * 合成一个"总余额"会让用户以为 GPU 小时也能攒着用。 */
      const ent = me.entitlements || {};
      const ci = me.checkin || {};
      const orders = me.orders || [];
      const d = (ts) => (ts ? new Date(ts * 1000).toLocaleDateString('zh-CN') : '永久');
      const cap = ci.streak_cap || 7;
      return ''
        + '<div class="st-quota">'
        + '<div class="q"><b>' + (u.compute || 0).toLocaleString('zh-CN')
        + '</b><span>算力余额 · 永久</span></div>'
        + '<div class="q"><b>' + (ent.gpu_hours || 0) + '</b><span>GPU 小时 · 至 '
        + d(ent.gpu_until) + '</span></div>'
        + '<div class="q"><b>' + (ent.model_calls || 0).toLocaleString('zh-CN')
        + '</b><span>模型调用 · 至 ' + d(ent.model_until) + '</span></div>'
        + '</div>'
        + '<div class="st-src">'
        + '<span class="dot ' + ((Studio.env && Studio.env.compute && Studio.env.compute.ready)
          ? 'ok' : 'warn') + '"></span>'
        + '<span class="hint">算力来源：AutoDL 租用'
        + ((Studio.env && Studio.env.compute && Studio.env.compute.ready)
          ? ' · 余额 ¥' + Number(Studio.env.compute.balance || 0).toFixed(2)
          : ' · 未接入（GPU 任务暂用本机 CPU）') + '</span>'
        + ((Studio.me && Studio.me.user && Studio.me.user.is_admin)
          ? '<button class="btn sm ghost" id="st-adl" style="margin-left:auto">'
            + '查看 AutoDL 状态</button>' : '')
        + '</div>'
        + '<div class="row" style="margin:12px 0 6px">'
        + '<span class="chip">' + sEsc(plan.name || 'Free') + '</span>'
        + '<span class="hint">' + sEsc(plan.host_spec || '')
        + ' · 并行 ' + (plan.parallel || 2) + ' 个任务</span>'
        + '<button class="btn sm primary" id="st-upgrade" style="margin-left:auto">升级 / 续订</button>'
        + '</div>'
        + '<div class="st-checkin-bar">'
        + '<div class="ci-days">' + Array.from({ length: cap }, (_, i) => {
          const on = i < Math.min(ci.streak || 0, cap);
          return '<i class="' + (on ? 'on' : '') + '" title="第 ' + (i + 1) + ' 天">' + '</i>';
        }).join('') + '</div>'
        + '<span class="hint">' + (ci.done
          ? '今天已签 · 连续 ' + ci.streak + ' 天 · +' + ci.reward_today + ' 算力'
          : '签到可得 ' + (ci.next_reward || 10) + ' 算力') + '</span>'
        + '<button class="btn sm ' + (ci.done ? 'ghost' : 'primary') + '" id="st-ci"'
        + (ci.done ? ' disabled' : '') + '>' + (ci.done ? '已签到' : '签到') + '</button>'
        + '</div>'
        + '<h4 style="margin:16px 0 6px">额度明细</h4>'
        + ((me.grants || []).length ? '<table class="st-table"><thead><tr><th>类型</th>'
          + '<th>发放说明</th><th class="r">剩余 / 总量</th><th class="r">到期</th></tr></thead>'
          + '<tbody>' + me.grants.map((g) => '<tr><td>'
            + ({ compute: '算力', gpu: 'GPU', model: '模型' }[g.kind] || g.kind)
            + '</td><td>' + sEsc(g.note) + '</td><td class="r">' + g.remaining + ' / '
            + g.amount + '</td><td class="r">'
            + (g.expires_at ? new Date(g.expires_at * 1000).toLocaleDateString('zh-CN') : '永久')
            + '</td></tr>').join('') + '</tbody></table>'
          : '<div class="st-empty-sm">暂无额度</div>')
        + '<h4 style="margin:16px 0 6px">订单</h4>'
        + (orders.length ? '<table class="st-table"><thead><tr><th>订单号</th><th>方案</th>'
          + '<th class="r">金额</th><th>状态</th></tr></thead><tbody>'
          + orders.map((o) => '<tr><td class="mono">' + sEsc(o.order_no) + '</td><td>'
            + sEsc(o.plan_code) + ' · ' + (o.cycle === 'year' ? '年付' : '月付')
            + '</td><td class="r">$' + Number(o.amount).toFixed(2) + '</td><td>'
            + sEsc(o.status) + '</td></tr>').join('') + '</tbody></table>'
          : '<div class="st-empty-sm">还没有订单</div>')
        + '<h4 style="margin:16px 0 6px">算力流水</h4>'
        + (led.length ? '<table class="st-table"><thead><tr><th>时间</th><th>说明</th>'
          + '<th class="r">变动</th><th class="r">余额</th></tr></thead><tbody>'
          + led.map((r) => '<tr><td>' + new Date(r.created_at * 1000).toLocaleString('zh-CN')
            + '</td><td>' + sEsc(r.note) + '</td><td class="r '
            + (r.delta > 0 ? 'up' : 'down') + '">' + (r.delta > 0 ? '+' : '') + r.delta
            + '</td><td class="r">' + r.balance_after + '</td></tr>').join('')
          + '</tbody></table>' : '<div class="st-empty-sm">暂无流水</div>');
    },
    invite: () => ''

      + '<p class="sub">受邀好友首次付费后，双方各得 1,500 算力。'
      + (u.is_admin ? '管理员可随码附带 GPU 时长与大模型额度（带有效期）。' : '') + '</p>'
      + '<div class="row"><input id="st-inv-tag" placeholder="来源标签（可选，如：科室 / 微信群）">'
      + '<button class="btn sm primary" id="st-inv-new">创建邀请码</button></div>'
      + (u.is_admin ? ''
        + '<div class="st-inv-form">'
        + '<label>角色<select id="st-inv-role"><option value="user">普通用户</option>'
        + '<option value="admin">管理员</option></select></label>'
        + '<label>附赠算力<input id="st-inv-compute" type="number" value="20000"></label>'
        + '<label>GPU 小时<input id="st-inv-gpu" type="number" value="30"></label>'
        + '<label>有效天数<input id="st-inv-days" type="number" value="30"></label>'
        + '<label>模型调用<input id="st-inv-model" type="number" value="5000"></label>'
        + '</div>' : '')
      + '<div id="st-inv-list" style="margin-top:10px">'
      + ((me.invites || []).length ? me.invites.map((i) => {
        const bundles = [];
        if (i.compute) bundles.push('算力 ' + i.compute);
        if (i.gpu_hours) bundles.push('GPU ' + i.gpu_hours + 'h/' + i.gpu_days + 'd');
        if (i.model_quota) bundles.push('模型 ' + i.model_quota);
        if (i.role === 'admin') bundles.push('管理员');
        return '<div class="st-kv"><span class="mono">' + sEsc(i.code) + '</span>'
          + '<b>' + (i.used_by ? '已使用' + (i.nickname ? '（' + sEsc(i.nickname) + '）' : '')
            : '未使用')
          + (bundles.length ? ' · ' + sEsc(bundles.join(' · ')) : '')
          + ' · <a href="/portal.html?invite=' + sEsc(i.code) + '" target="_blank">链接</a></b></div>';
      }).join('') : '<div class="st-empty-sm">还没有邀请码</div>')
      + '</div>',
    apply: () => ''
      + '<p class="sub">领航者计划（团队 / 课题组）与学术计划（研究生 / 青年 PI）走人工审核。</p>'
      + '<div class="row"><select id="st-apply-kind"><option value="academic">学术计划</option>'
      + '<option value="pilot">领航者计划</option></select>'
      + '<input id="st-apply-topic" placeholder="研究题目一句话" style="flex:1">'
      + '<button class="btn sm primary" id="st-apply-go">提交</button></div>'
      + '<div class="hint" id="st-apply-hint"></div>',
    admin: () => (u.is_admin ? ''
      + '<div class="st-kpi" id="st-admin-kpi"></div>'
      + '<h4 style="margin:14px 0 6px">发放额度（算力 / GPU / 模型）</h4>'
      + '<div class="st-grant-form">'
      + '<input id="st-g-user" placeholder="用户 ID" style="width:90px">'
      + '<select id="st-g-kind"><option value="compute">算力</option>'
      + '<option value="gpu">GPU 小时</option><option value="model">模型调用</option></select>'
      + '<input id="st-g-amount" type="number" placeholder="数量" style="width:100px">'
      + '<input id="st-g-days" type="number" placeholder="有效天数" value="30" style="width:100px">'
      + '<input id="st-g-note" placeholder="说明（可选）" style="flex:1">'
      + '<button class="btn sm primary" id="st-g-go">发放</button></div>'
      + '<h4 style="margin:14px 0 6px">待核销订单</h4><div id="st-admin-orders"></div>'
      + '<h4 style="margin:14px 0 6px">最近发放</h4><div id="st-admin-grants"></div>'
      + '<h4 style="margin-top:14px">计划申请</h4><div id="st-admin-apps"></div>'
      + '<h4 style="margin-top:14px">用户</h4><div id="st-admin-users"></div>'
      : '<p class="sub">仅管理员可见。</p>'),
  };
  const paint = (k) => {
    const pane = document.getElementById('st-acct-pane');
    if (pane) pane.innerHTML = panes[k]();
    document.querySelectorAll('#st-acct-body .st-tab').forEach((b) => {
      b.classList.toggle('on', b.dataset.k === k);
    });
    bindAcct(k, u);
  };
  document.querySelectorAll('#st-acct-body .st-tab').forEach((b) => {
    b.onclick = () => paint(b.dataset.k);
  });
  paint('profile');
  if (u.is_admin) sLoadAdmin();
}

function bindAcct(k, u) {
  const $id = (x) => document.getElementById(x);
  if (k === 'plan') {
    const ci = $id('st-ci');
    if (ci && !ci.disabled) {
      ci.onclick = async () => {
        ci.disabled = true;
        try {
          const d = await api('/api/rewards/checkin', { method: 'POST' });
          toast('签到成功 +' + d.result.reward + ' 算力（连续 ' + d.result.streak + ' 天）');
          sPaintAccount();
        } catch (e) { toast(e.message, true); ci.disabled = false; }
      };
    }
    const adl = $id('st-adl');
    if (adl) {
      adl.onclick = async () => {
        try {
          const d = await api('/api/agent/env');
          const c = d.compute || {};
          toast(c.ready ? ('AutoDL 就绪 · 余额 ¥' + Number(c.balance || 0).toFixed(2)
            + ' · 单任务上限 ' + c.max_gpu_hours + ' 小时')
            : ('AutoDL 未接入：' + (c.detail || '')), !c.ready);
        } catch (e) { toast(e.message, true); }
      };
    }
    const up = $id('st-upgrade');
    if (up) {
      // 价格与二维码只在购买弹窗里维护：直接打开「开通会员 / 单独购买积分」
      up.onclick = () => {
        if (typeof window.openPurchase === 'function') window.openPurchase('');
        else toast('在线支付暂不可用，请联系管理员', true);
      };
    }
  }
  if (k === 'admin') bindAdmin();
  if (k === 'profile') {
    const lo = $id('st-logout');
    if (lo) lo.onclick = async () => {
      await fetch('/api/account/logout', { method: 'POST', credentials: 'same-origin' });
      location.href = '/portal.html';
    };
    const la = $id('st-logout-all');
    if (la) la.onclick = async () => {
      try {
        await api('/api/account/logout-all', { method: 'POST' });
        location.href = '/portal.html';
      } catch (e) { toast(e.message, true); }
    };
  }
  if (k === 'invite') {
    const btn = $id('st-inv-new');
    if (btn) btn.onclick = async () => {
      const isAdmin = !!(u && u.is_admin);
      const body = isAdmin ? {
        role: ($id('st-inv-role') || {}).value || 'user',
        compute: +((($id('st-inv-compute') || {}).value) || 0),
        gpu_hours: +((($id('st-inv-gpu') || {}).value) || 0),
        gpu_days: +((($id('st-inv-days') || {}).value) || 30),
        model_quota: +((($id('st-inv-model') || {}).value) || 0),
        note: ($id('st-inv-tag') || {}).value || '',
      } : { note: ($id('st-inv-tag') || {}).value || '' };
      try {
        const url = isAdmin ? '/api/rewards/invites' : '/api/account/invite';
        const d = await api(url, { method: 'POST', body: JSON.stringify(body) });
        toast('已创建邀请码 ' + (d.invite || {}).code);
        sPaintAccount();
      } catch (e) { toast(e.message, true); }
    };
  }
  if (k === 'apply') {
    const btn = $id('st-apply-go');
    if (btn) btn.onclick = async () => {
      try {
        await api('/api/account/apply', {
          method: 'POST',
          body: JSON.stringify({
            kind: $id('st-apply-kind').value,
            form: { topic: ($id('st-apply-topic') || {}).value || '' },
          }),
        });
        $id('st-apply-hint').textContent = '已提交，等待审核。';
      } catch (e) { $id('st-apply-hint').textContent = e.message; }
    };
  }
}

async function sLoadAdmin() {
  const hosts = [document.getElementById('st-admin-apps'), document.getElementById('st-admin-users')];
  if (!hosts[0] && !hosts[1]) return;
  try {
    const a = await api('/api/admin/applications');
    const apps = a.applications || [];
    if (hosts[0]) {
      hosts[0].innerHTML = apps.length ? apps.map((x) => '<div class="st-kv">'
        + '<span>' + sEsc(x.nickname) + ' · ' + (x.kind === 'pilot' ? '领航者' : '学术')
        + '</span><b>' + (x.status === 'pending'
          ? '<button class="btn sm primary" data-app="' + x.id + '">通过（发 30,000 算力）</button>'
          : sEsc(x.status)) + '</b></div>').join('') : '<div class="st-empty-sm">暂无申请</div>';
      hosts[0].querySelectorAll('[data-app]').forEach((b) => {
        b.onclick = async () => {
          try {
            await api('/api/admin/applications/' + b.dataset.app + '/review', {
              method: 'POST',
              body: JSON.stringify({ decision: 'approved', grant: 30000 }),
            });
            toast('已通过并发放算力');
            sLoadAdmin();
          } catch (e) { toast(e.message, true); }
        };
      });
    }
    const u = await api('/api/admin/users');
    if (hosts[1]) {
      hosts[1].innerHTML = '<table class="st-table"><thead><tr><th>ID</th><th>昵称</th>'
        + '<th>角色</th><th>方案</th><th class="r">算力</th><th>操作</th></tr></thead><tbody>'
        + (u.users || []).map((x) => '<tr><td>' + x.id + '</td><td>' + sEsc(x.nickname)
          + '</td><td>' + sEsc(x.role) + '</td><td>' + sEsc(x.plan) + '</td>'
          + '<td class="r">' + (x.compute || 0).toLocaleString('zh-CN') + '</td>'
          + '<td><button class="btn sm ghost" data-pwd="' + x.id
          + '" data-name="' + sEsc(x.nickname) + '">重置密码</button></td></tr>').join('')
        + '</tbody></table>';
      hosts[1].querySelectorAll('[data-pwd]').forEach((b) => {
        b.onclick = () => sResetPwd(+b.dataset.pwd, b.dataset.name);
      });
    }
  } catch (e) { /* 非管理员访问会被 403，这里静默 */ }
}

/* 管理员重置某个用户的密码。
 * 默认由服务端生成 12 位随机口令并一次性回传，管理员复制给对方即可——
 * 给别人开账号时最常做的是"设个临时密码让他自己改"，让他自己想密码反而更慢。
 * 也允许手填：有些机构要求统一初始密码。
 */
async function sResetPwd(uid, name) {
  const box = document.createElement('div');
  box.className = 'mk-modal';
  box.innerHTML = '<div class="mk-modal-c reset-pwd">'
    + '<button class="mk-modal-x">×</button>'
    + '<h3>重置密码 · ' + sEsc(name || ('#' + uid)) + '</h3>'
    + '<p class="sub">重置后该账号的所有登录会话立即失效，需要用新密码重新登录。</p>'
    + '<label class="rp-row"><span>方式</span><select id="rp-mode">'
    + '<option value="gen">随机生成（推荐）</option>'
    + '<option value="self">手动指定</option></select></label>'
    + '<label class="rp-row" id="rp-self" hidden><span>新密码</span>'
    + '<input id="rp-pwd" type="text" placeholder="至少 8 位" autocomplete="new-password"></label>'
    + '<div class="rp-out" id="rp-out" hidden></div>'
    + '<div class="mk-d-act">'
    + '<button class="btn ghost" data-cls>取消</button>'
    + '<button class="btn primary" data-ok>确认重置</button>'
    + '</div></div>';
  document.body.appendChild(box);
  const close = () => box.remove();
  box.querySelector('.mk-modal-x').onclick = close;
  box.querySelector('[data-cls]').onclick = close;
  box.onclick = (e) => { if (e.target === box) close(); };

  const mode = box.querySelector('#rp-mode');
  const self = box.querySelector('#rp-self');
  const pwdIn = box.querySelector('#rp-pwd');
  mode.onchange = () => { self.hidden = mode.value !== 'self'; };

  box.querySelector('[data-ok]').onclick = async () => {
    const btn = box.querySelector('[data-ok]');
    const payload = mode.value === 'self'
      ? { password: pwdIn.value.trim() } : { generate: true };
    if (mode.value === 'self' && (payload.password || '').length < 8) {
      toast('手动密码至少 8 位', true); return;
    }
    btn.disabled = true;
    try {
      const d = await api('/api/admin/users/' + uid + '/password', {
        method: 'POST', body: JSON.stringify(payload),
      });
      const out = box.querySelector('#rp-out');
      out.hidden = false;
      out.innerHTML = '<b>新密码（只显示这一次，请立即复制给用户）</b>'
        + '<code id="rp-val">' + sEsc(d.password || '') + '</code>'
        + '<button class="btn sm" id="rp-copy">复制</button>'
        + '<div class="rp-note">上次登录：' + sEsc(d.last_login || '未知') + '</div>';
      const cp = out.querySelector('#rp-copy');
      if (cp) cp.onclick = async () => {
        try { await navigator.clipboard.writeText(d.password || ''); toast('已复制'); }
        catch (err) { toast('复制失败，请手动选中', true); }
      };
      btn.disabled = false;
      btn.textContent = '再重置一次';
      toast('密码已重置');
      sLoadAdmin();
    } catch (e) { btn.disabled = false; toast(e.message, true); }
  };
}

/* ============================ 管理台 ============================ */
async function bindAdmin() {
  const $id = (x) => document.getElementById(x);
  const go = $id('st-g-go');
  if (go) {
    go.onclick = async () => {
      const uid = +($id('st-g-user').value || 0);
      const amount = +($id('st-g-amount').value || 0);
      if (!uid || amount <= 0) { toast('填用户 ID 与数量', true); return; }
      const kind = $id('st-g-kind').value;
      const days = +($id('st-g-days').value || 30);
      go.disabled = true;
      try {
        const d = await api('/api/rewards/grants', {
          method: 'POST',
          body: JSON.stringify({
            user_id: uid, kind: kind, amount: amount,
            days: kind === 'compute' ? 0 : days,
            note: $id('st-g-note').value || '',
          }),
        });
        const ent = d.entitlements || {};
        toast('已发放 · 该用户 GPU ' + ent.gpu_hours + 'h / 模型 ' + ent.model_calls + ' 次');
        sLoadAdmin();
      } catch (e) { toast(e.message, true); } finally { go.disabled = false; }
    };
  }
  await sLoadAdmin();
}


/* ============================ 论文复现报告 ============================
 * 只在任务是"论文复现"时才显示这一块。
 * 为什么放在工作台而不是单独页面：微信里点进来的就是 #/studio，
 * 用户不该为了看结果再跳一次；而且轨迹与报告放在一起才讲得通。
 */
async function sPaintRepro() {
  const wrap = document.getElementById('st-repro-wrap');
  const host = document.getElementById('st-repro');
  if (!wrap || !host || !Studio.task) return;
  const t = Studio.task;
  const isRepro = (t.prompt || '').indexOf('复现') >= 0 || (t.title || '').indexOf('复现') >= 0;
  if (!isRepro) { wrap.style.display = 'none'; return; }
  wrap.style.display = '';

  let d = null;
  try { d = await api('/api/repro/' + encodeURIComponent(t.id)); }
  catch (e) { d = null; }
  const rep = (d && d.report) || null;
  if (!rep || !rep.conclusion) {
    host.innerHTML = '<div class="st-empty-sm">复现进行中，报告会在最后一步生成。</div>';
    return;
  }

  const levelCls = { '全文': 'ok', '摘要': 'warn', '仅元数据': 'warn', '非论文内容': 'err' };
  const concCls = { '已复现（数值对齐）': 'ok', '已按方法学重建（数值不对齐）': 'warn',
    '未完成：缺少必要条件': 'err' };
  const m = rep.methods || {};
  const rows = (k, v) => (v ? '<div class="rp-kv"><span>' + k + '</span><b>' + oEsc2(v) + '</b></div>' : '');
  const arr = (v) => Array.isArray(v) ? v.join('、') : (v || '');

  host.innerHTML = ''
    + '<div class="rp">'
    + '<div class="rp-h">'
    + '<div class="rp-title">' + oEsc2(rep.title || '（未提取到标题）') + '</div>'
    + '<div class="rp-chips">'
    + '<span class="chip ' + (levelCls[rep.content_level_cn] || 'wait') + '">'
    + oEsc2(rep.content_level_cn || '—') + '</span>'
    + '<span class="chip ' + (concCls[rep.conclusion_cn] || 'wait') + '">'
    + oEsc2(rep.conclusion_cn || '—') + '</span>'
    + (rep.solution?.design ? '<span class="chip">'
      + oEsc2(rep.solution.design.replace(/^sol\s*\d+[ .·-]*/i, '').slice(0, 34)) + '</span>' : '')
    + '</div></div>'
    + (rep.blocking_reason ? '<div class="rp-block">🚧 ' + oEsc2(rep.blocking_reason) + '</div>' : '')
    + (rep.solution_reason ? '<div class="rp-reason"><b>方案选择理由</b><p>'
      + oEsc2(rep.solution_reason) + '</p></div>' : '')
    + '<div class="rp-grid">'
    + rows('研究设计', arr(m.design)) + rows('样本量', m.n_patients)
    + rows('数据模态', arr(m.modality)) + rows('建模方法', arr(m.models))
    + rows('评价指标', arr(m.metrics)) + rows('期刊/年份', rep.venue)
    + rows('DOI', rep.doi) + rows('PMID', rep.pmid)
    + '</div>'
    + (rep.key_metrics && rep.key_metrics.auc
      ? '<div class="rp-metric"><b>' + rep.key_metrics.auc + '</b>'
        + '<span>样例数据 AUC（n_test=' + rep.key_metrics.n_test + '，不可与原文直接比较）</span></div>'
      : '')
    + ((rep.open_issues || []).length ? '<div class="rp-issues"><b>未解决 / 阻塞点</b><ul>'
      + rep.open_issues.map((x) => '<li>' + oEsc2(x) + '</li>').join('') + '</ul></div>' : '')
    + ((rep.next_steps || []).length ? '<div class="rp-next"><b>下一步</b><ul>'
      + rep.next_steps.map((x) => '<li>' + oEsc2(x) + '</li>').join('') + '</ul></div>' : '')
    + '</div>';
}

function oEsc2(s) {
  return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

/* ============================ 对话模式（合并自科研工作台） ============================
 * 只搬"能直接问一句"的最小能力：输入 → 流式回答 → 附带研究标签推送。
 * 不搬 chatside 那一整套（会话列表/附件/提示词），因为工作台已经有"最近任务"侧栏，
 * 再来一套会话列表会让左栏同时出现两种历史，用户分不清该点哪个。
 *
 * 问答记录：登录用户的对话自动同步到云端（/api/studio/cloud/qa），换一台电脑登录同一账号也能看到；
 * 同时保留一份在浏览器 localStorage（按账号分 key），离线或未登录时照常可用。
 */
const STC_MAX = 60;        // 每个对话最多保留的问答轮数
const STC_MAX_CONVS = 50;  // 最多保留的对话数
const STC_CTX_TURNS = 6;   // 发送时带上的历史轮数（让追问能接上文）

function stQaUid() {
  return (Studio.me && Studio.me.user && Studio.me.user.id) || 'anon';
}

/* 旧版只有一条记录（kunai.studio.qa.<uid>）；新版按对话存（kunai.studio.qa2.<uid>）。
 * 第一次读到新版为空时，把旧记录迁成一条历史对话，用户之前问过的不会丢。 */
function stQaLoadStore() {
  const key = 'kunai.studio.qa2.' + stQaUid();
  let store = null;
  try { store = JSON.parse(localStorage.getItem(key) || 'null'); } catch (e) { store = null; }
  if (!store || !Array.isArray(store.convs)) {
    store = { cur: '', convs: [] };
    try {
      const old = JSON.parse(localStorage.getItem('kunai.studio.qa.' + stQaUid()) || '[]');
      if (Array.isArray(old) && old.length) {
        const id = 'c' + (old[0].ts || Date.now()).toString(36);
        store.convs.push({ id, title: stQaTitle(old[0].q), ts: old[old.length - 1].ts || Date.now(), rows: old });
        store.cur = id;
      }
    } catch (e) { /* 旧记录损坏就不迁 */ }
  }
  return store;
}

function stQaSaveStore(store) {
  store.convs = store.convs
    .filter((c) => c.rows && c.rows.length)
    .map((c) => ({ ...c, rows: c.rows.slice(-STC_MAX) }))
    .sort((a, b) => (b.ts || 0) - (a.ts || 0))
    .slice(0, STC_MAX_CONVS);
  try {
    localStorage.setItem('kunai.studio.qa2.' + stQaUid(), JSON.stringify(store));
    localStorage.removeItem('kunai.studio.qa.' + stQaUid());
  } catch (e) { /* 满了或隐私模式 */ }
}

/* ---------- 科研问答历史云端同步（登录后按账号存服务器，换电脑登录同一账号也能看到） ---------- */
function stQaCloudOn() {
  return !!(Studio.me && Studio.me.user && Studio.me.user.id);
}
function stQaCloudPushConv(c) {
  if (!stQaCloudOn() || !c || !c.id) return;
  fetch('/api/studio/cloud/qa/' + encodeURIComponent(c.id), {
    method: 'PUT', credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title: c.title || '', ts: c.ts || 0, rows: c.rows || [] }),
  }).catch(() => { /* 离线时本地仍有记录，下次打开再补传 */ });
}
function stQaCloudPushCur(cur) {
  if (!stQaCloudOn()) return;
  fetch('/api/studio/cloud/qa-cur', {
    method: 'PUT', credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ cur: cur || '' }),
  }).catch(() => {});
}
function stQaCloudDelete(id) {
  if (!stQaCloudOn()) return;
  fetch('/api/studio/cloud/qa/' + encodeURIComponent(id), {
    method: 'DELETE', credentials: 'same-origin',
  }).catch(() => {});
}
/* 拉取云端对话并与本机合并：同一 id 取较新的一份；本机独有的（升级前留下的）补传云端。 */
async function stQaCloudPull() {
  if (!stQaCloudOn()) return null;
  let remote = null;
  try {
    const r = await fetch('/api/studio/cloud/qa', { credentials: 'same-origin', cache: 'no-store' });
    if (!r.ok) return null;
    remote = await r.json();
  } catch (e) { return null; }
  const store = stQaLoadStore();
  const remoteConvs = (remote && remote.convs) || [];
  const remoteById = new Map(remoteConvs.map((c) => [c.id, c]));
  const byId = new Map(store.convs.map((c) => [c.id, c]));
  for (const rc of remoteConvs) {
    const lc = byId.get(rc.id);
    if (!lc || (rc.ts || 0) >= (lc.ts || 0)) byId.set(rc.id, rc);
  }
  for (const lc of store.convs) {
    const rc = remoteById.get(lc.id);
    if (!rc || (lc.ts || 0) > (rc.ts || 0)) stQaCloudPushConv(lc);
  }
  const merged = { cur: (remote && remote.cur) || store.cur || '', convs: [...byId.values()] };
  if (merged.cur && !merged.convs.some((c) => c.id === merged.cur)) merged.cur = '';
  const missing = merged.convs.filter((c) => !remoteById.has(c.id));
  if (missing.length) {
    fetch('/api/studio/cloud/qa/import', {
      method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ cur: merged.cur || '', convs: missing }),
    }).catch(() => {});
  }
  stQaSaveStore(merged);
  return merged;
}

function stQaTitle(q) {
  const t = String(q || '').replace(/\s+/g, ' ').trim();
  return (t.length > 28 ? t.slice(0, 28) + '…' : t) || '未命名对话';
}

function stQaWhen(ts) {
  const d = new Date(ts || Date.now());
  const now = new Date();
  const hm = String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0');
  return d.toDateString() === now.toDateString() ? '今天 ' + hm : (d.getMonth() + 1) + '月' + d.getDate() + '日 ' + hm;
}

/* 回答按 Markdown 渲染（标题、列表、加粗、表格、代码块）。原文另存在 dataset 里，
 * 存历史、带上下文时用原文，不用渲染后的 HTML。kmd.js 没加载时退回纯文本。 */
function stQaPaint(el, raw) {
  el.dataset.raw = raw || '';
  if (window.KMd) { el.classList.add('kmd'); el.innerHTML = KMd.render(raw || ''); }
  else el.textContent = raw || '';
}

function stQaRow(log, q, files) {
  const qd = document.createElement('div');
  qd.className = 'stc-q';
  qd.innerHTML = sEsc(q) + (files && files.length ? '<br><small>' + sEsc(files.join('、')) + '</small>' : '');
  log.appendChild(qd);
  const ans = document.createElement('div');
  ans.className = 'stc-a';
  log.appendChild(ans);
  return ans;
}

function stMountChat(host) {
  if (host.dataset.mounted === '1') return;
  host.dataset.mounted = '1';
  host.innerHTML = ''
    + '<div class="stc">'
    + '  <div class="stc-bar">'
    + '    <b class="stc-title" id="stc-title">新对话</b>'
    + '    <button type="button" class="stc-btn" id="stc-hist" aria-expanded="false" title="查看历史对话">' + ic('jobs', 14) + '历史记录 <span id="stc-hist-n"></span></button>'
    + '    <button type="button" class="stc-btn primary" id="stc-new" title="开始新对话，当前对话自动保存到历史记录">＋ 新对话</button>'
    + '  </div>'
    + '  <div class="stc-hlist" id="stc-hlist" hidden></div>'
    + '  <div class="stc-log" id="stc-log"></div>'
    + '  <div class="stc-model" id="stc-model-slot"></div>'
    + '  <div class="stc-in">'
    + '    <textarea id="stc-input" rows="2" placeholder="直接问，例如：'
    + 'LASSO 和 Elastic Net 在我这种 n=180、p=1200 的数据上该怎么选？"></textarea>'
    + '    <button class="btn primary" id="stc-go" data-tip="发送问题，结合本次资料回答">发送 ' + ic('arrowRight', 16) + '</button>'
    + '  </div>'
    + '  <div class="stc-foot"><span class="hint" id="stc-hint">科研问答与「研究任务」共用同一个模型（在上方切换，两处同步）。问答会参考文档摘录和表格字段；需要计算或出图时，请切换到「研究任务」。</span>'
    + '<button class="stc-clear" id="stc-clear" type="button" hidden title="记录只存在这个浏览器里">删除本对话</button></div>'
    + '</div>';
  const input = host.querySelector('#stc-input');
  input._stGrow = stAutoGrow(input, () => Math.round(Math.max(160, Math.min(window.innerHeight * 0.4, 320))));
  const go = host.querySelector('#stc-go');
  const log = host.querySelector('#stc-log');
  const clear = host.querySelector('#stc-clear');
  const titleEl = host.querySelector('#stc-title');
  const histBtn = host.querySelector('#stc-hist');
  const histN = host.querySelector('#stc-hist-n');
  const hlist = host.querySelector('#stc-hlist');
  const newBtn = host.querySelector('#stc-new');
  let store = { cur: '', convs: [] };
  let curId = '';      // 空串 = 还没发第一句的新对话
  const current = () => store.convs.find((c) => c.id === curId) || null;

  const paintList = () => {
    const n = store.convs.length;
    histN.textContent = n ? '(' + n + ')' : '';
    if (hlist.hidden) return;
    hlist.innerHTML = n
      ? store.convs.map((c) => '<div class="stc-hi' + (c.id === curId ? ' on' : '') + '" data-c="' + sEsc(c.id) + '">'
        + '<button type="button" class="stc-hi-open" data-open="' + sEsc(c.id) + '"><b>' + sEsc(c.title) + '</b>'
        + '<small>' + stQaWhen(c.ts) + ' · ' + c.rows.length + ' 轮</small></button>'
        + '<button type="button" class="stc-hi-del" data-del="' + sEsc(c.id) + '" title="删除这条对话">删除</button></div>').join('')
      : '<div class="stc-hi-empty">还没有历史对话</div>';
  };
  const paintConv = () => {
    const c = current();
    log.innerHTML = '';
    (c ? c.rows : []).forEach((r) => { stQaPaint(stQaRow(log, r.q, r.files), r.a || ''); });
    titleEl.textContent = c ? c.title : '新对话';
    clear.hidden = !c;
    log.scrollTop = log.scrollHeight;
    paintList();
  };
  const reload = () => {
    store = stQaLoadStore(); curId = store.cur || ''; paintConv();
    // 登录用户：再拉一次云端历史，换设备登录同一账号也能看到之前的对话
    stQaCloudPull().then((merged) => {
      if (!merged || !host.isConnected || go.disabled) return;
      store = merged;
      if (!curId || !store.convs.some((c) => c.id === curId)) {
        curId = store.cur || (store.convs[0] ? store.convs[0].id : '');
      }
      paintConv();
    });
  };
  // 账号信息可能还没回来；等它回来再定 key，否则登录用户的记录会读成匿名那份
  fetchCurrentAccount().catch(() => null).then((me) => {
    if (me) Studio.me = me;
    if (host.isConnected) reload();
  });
  const openConv = (id) => {
    if (go.disabled) { toast('请等当前回答完成'); return; }
    curId = id;
    store.cur = id;
    stQaSaveStore(store);
    stQaCloudPushCur(id);
    paintConv();
  };
  newBtn.onclick = () => {
    if (go.disabled) { toast('请等当前回答完成'); return; }
    // 当前对话已在每轮回答后存盘，这里只切到空白对话
    curId = '';
    store.cur = '';
    stQaSaveStore(store);
    stQaCloudPushCur('');
    hlist.hidden = true;
    histBtn.setAttribute('aria-expanded', 'false');
    paintConv();
    input.focus();
    toast('已开始新对话，之前的对话在「历史记录」里');
  };
  histBtn.onclick = () => {
    hlist.hidden = !hlist.hidden;
    histBtn.setAttribute('aria-expanded', String(!hlist.hidden));
    paintList();
  };
  hlist.onclick = (e) => {
    const del = e.target.closest('[data-del]');
    if (del) {
      if (!confirm('删除这条对话？删除后无法恢复（已同步到云端的也会一起删除）。')) return;
      store.convs = store.convs.filter((c) => c.id !== del.dataset.del);
      if (curId === del.dataset.del) { curId = ''; store.cur = ''; }
      stQaSaveStore(store);
      stQaCloudDelete(del.dataset.del);
      if (!store.cur) stQaCloudPushCur('');
      paintConv();
      return;
    }
    const open = e.target.closest('[data-open]');
    if (open) openConv(open.dataset.open);
  };
  clear.onclick = () => {
    const c = current();
    if (!c || !confirm('删除当前对话？删除后无法恢复（已同步到云端的也会一起删除）。')) return;
    store.convs = store.convs.filter((x) => x.id !== c.id);
    curId = '';
    store.cur = '';
    stQaSaveStore(store);
    stQaCloudDelete(c.id);
    stQaCloudPushCur('');
    paintConv();
  };
  const send = async () => {
    const text = (input.value || '').trim();
    if (!text || go.disabled) return;
    if ($('#st-go').disabled) { toast('请等待文件上传完成'); return; }
    if (!stCommitReference()) return;
    const items = Studio.materials;
    input.value = '';
    if (input._stGrow) input._stGrow();
    go.disabled = true;
    const files = items.map((m) => m.name);
    // 本对话最近几轮作为上下文，追问能接上前文；新对话不带任何旧内容
    const prev = current();
    const ctx = [];
    (prev ? prev.rows.slice(-STC_CTX_TURNS) : []).forEach((r) => {
      if (!r.q || !r.a || /^对话失败/.test(r.a)) return;
      ctx.push({ role: 'user', content: r.q }, { role: 'assistant', content: r.a });
    });
    const convId = curId || ('c' + Date.now().toString(36));
    const ans = stQaRow(log, text, files);
    ans.textContent = '…';
    let raw = '';   // 模型原文（Markdown）；存盘与上下文都用它，显示时再渲染
    log.scrollTop = log.scrollHeight;
    try {
      const res = await fetch('/api/chat/stream', {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          messages: [...ctx, { role: 'user', content: text }],
          file_ids: items.filter((m) => m.file_id).map((m) => m.file_id),
          attachment: items.filter((m) => m.text).map((m) => m.text).join('\n\n'),
        }),
      });
      if (!res.ok || !res.body) {
        // 402 是平台计费闸门，400/413 是参数问题，后端 detail 里写了具体原因
        let why = '';
        try {
          const j = await res.json();
          const d = j && j.detail;
          why = (d && (d.message || d)) || '';
          if (typeof why !== 'string') why = JSON.stringify(why);
        } catch (e) { /* 非 JSON 响应，退回状态码 */ }
        if (typeof window.kunaiPaywall === 'function') window.kunaiPaywall(res, why);
        throw new Error('对话失败：' + (why || ('接口不可用（' + res.status + '）')));
      }
      const reader = res.body.getReader();
      const dec = new TextDecoder();
      let buf = '';
      raw = '';
      ans.textContent = '';
      // 流式时每帧最多重绘一次，长回答不会卡
      let pending = false;
      const paint = () => {
        if (pending) return;
        pending = true;
        requestAnimationFrame(() => { pending = false; stQaPaint(ans, raw); log.scrollTop = log.scrollHeight; });
      };
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        // OpenAI 兼容的 SSE：只取 data: 行里的 delta.content
        const lines = buf.split('\n');
        buf = lines.pop() || '';
        for (const ln of lines) {
          const s = ln.trim();
          if (!s.startsWith('data:')) continue;
          const payload = s.slice(5).trim();
          if (payload === '[DONE]') continue;
          try {
            const j = JSON.parse(payload);
            if (j.error) { raw = String(j.error); paint(); continue; }
            const d = (j.choices && j.choices[0] && j.choices[0].delta
              && j.choices[0].delta.content) || j.delta || j.text || '';
            if (d) { raw += d; paint(); }
          } catch (e) { /* 非 JSON 行忽略 */ }
        }
      }
      if (!raw) raw = '（模型未返回内容，请检查模型设置）';
    } catch (e) {
      raw = '对话失败：' + e.message;
    } finally {
      stQaPaint(ans, raw);
      log.scrollTop = log.scrollHeight;
      go.disabled = false;
      // 成功和失败都记下来：刷新后用户能看到自己问过什么、为什么没答上。
      // 先重读一次存储，别的标签页可能也写过。
      store = stQaLoadStore();
      let conv = store.convs.find((c) => c.id === convId);
      if (!conv) {
        conv = { id: convId, title: stQaTitle(text), ts: Date.now(), rows: [] };
        store.convs.unshift(conv);
      }
      conv.rows.push({ q: text, a: raw, files, ts: Date.now() });
      conv.ts = Date.now();
      curId = convId;
      store.cur = convId;
      stQaSaveStore(store);
      stQaCloudPushConv(conv);
      stQaCloudPushCur(convId);
      titleEl.textContent = conv.title;
      clear.hidden = false;
      paintList();
      // 对话里提到的主题也触发一次论文推送（与合并前的 chat 行为保持一致）
      stChatPushHint(text, log);
    }
  };
  go.onclick = send;
  input.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') send();
  });
}

async function stChatPushHint(text, log) {
  try {
    const res = await fetch('/api/feed/detect?text=' + encodeURIComponent(text.slice(0, 800)),
      { method: 'POST', credentials: 'same-origin' });
    if (!res.ok) return;
    const d = await res.json();
    if (!d || !d.pushed || !d.pushed.length) return;
    const p = d.pushed[0];
    const bar = document.createElement('div');
    bar.className = 'chat-push';
    bar.innerHTML = '<span class="cp-ico">📄</span><span class="cp-t">按「'
      + sEsc(p.tag || '') + '」推了一篇：<b>' + sEsc(String(p.title || '').slice(0, 46))
      + '</b></span><a class="cp-a" href="#/feed">去看看</a>';
    log.appendChild(bar);
  } catch (e) { /* 静默 */ }
}
