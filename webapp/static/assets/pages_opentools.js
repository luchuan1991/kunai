/* 工具开放平台（#/opentools）。
 *
 * 权限边界（前端只做"看不见就不显示"，真正的判定在后端）：
 *   普通用户：浏览可见范围内的工具 + 提交新工具/维护申请 + 看我的提交
 *   管理员  ：额外有「待审核」「工具管理」「用户组」三个页签
 * 状态：
 *   draft 草稿 · pending 待审核 · published 已发布 · rejected 已驳回 · offline 已下架
 * 可见性：
 *   public 所有人 · group 指定用户组 · users 指定用户
 */
'use strict';

const OpenStore = {
  tab: 'all',
  items: [],
  mine: [],
  reqs: [],
  groups: [],
  pending: [],
  canManage: false,
  users: [],
  q: '',
  kind: '',
  loaded: false,
};

const OPEN_STATUS = {
  draft: ['草稿', 'wait'], pending: ['待审核', 'warn'], published: ['已发布', 'ok'],
  rejected: ['已驳回', 'err'], offline: ['已下架', 'wait'],
};

const OPEN_VIS = { public: '所有人', group: '指定用户组', users: '指定用户' };

function oEsc(s) {
  return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

Pages.opentools = async function (view) {
  setTitle('工具开放平台', '首页', 'opentools');
  view.onclick = null;
  // 不依赖 Studio.me：直接进 #/opentools 时工作台从没打开过，那份缓存是空的。
  // 自己拉一次身份，决定是否显示管理页签。
  let me = null;
  try { me = await api('/api/account/me'); } catch (e) { me = null; }
  OpenStore.me = me;
  OpenStore.canManage = !!(me && me.user && me.user.is_admin);
  // 流程条：把「提交 → 审核 → 发布」画出来。
  // 原来只有一句说明文字，用户提交完不知道卡在哪一步、要等多久、谁在处理。
  // 管理员视角要突出"有 N 条待审"，这是他在这个页面唯一必做的事。
  // 流程条先出骨架：OpenStore 此刻还没加载，直接读 pending 一定是 0。
  // 数字等 oLoad() 完成后由 oPaintFlow 回填。
  const roleHint = OpenStore.canManage
    ? '你是管理员：点「待审核」处理提交的工具，审核通过后才能发布。'
    : '提交后由管理员审核，通常 3 个工作日内处理。审核通过前只有你自己能看到。';

  view.innerHTML = ''
    + '<div class="ot-wrap">'
    + '  <header class="ot-head">'
    + '    <div><h2>工具开放平台</h2>'
    + '      <p class="sub">把用得顺手的分析脚本开放给同领域的人。提交 → 审核 → 发布，三步走完。</p></div>'
    + '    <button class="btn primary" id="ot-new">＋ 提交工具</button>'
    + '  </header>'
    + '  <div class="ot-flow" id="ot-flow"></div>'
    + '  <div class="ot-hint-bar">' + roleHint + '</div>'
    + '  <div class="ot-tabs" id="ot-tabs"></div>'
    + '  <div class="ot-body" id="ot-body"></div>'
    + '</div>';
  document.getElementById('ot-new').onclick = () => oSubmitDialog();
  oPaintTabs();
  oLoad();
};

/** 画流程条。数据到位后调用，数字才是真的。 */
function oPaintFlow() {
  const host = document.getElementById('ot-flow');
  if (!host) return;
  const pendingN = (OpenStore.pending || []).length;
  const mineN = (OpenStore.reqs || []).length;
  const steps = [
    ['1', '提交', '填写名称与说明', '社区成员', mineN ? mineN + ' 条' : ''],
    ['2', '审核', '管理员核对用途与安全', '管理员',
      OpenStore.canManage ? (pendingN ? pendingN + ' 条待审' : '无待审') : ''],
    ['3', '发布', '通过后对用户组可见', '自动', ''],
  ];
  host.innerHTML = steps.map(([n, name, desc, who, badge], i) => ''
    + (i ? '<span class="ot-flow-arw">→</span>' : '')
    + '<div class="ot-flow-s' + (badge && /待审/.test(badge) ? ' hot' : '') + '">'
    + '  <span class="ot-flow-n">' + n + '</span>'
    + '  <b>' + name + '</b>'
    + '  <small>' + desc + '</small>'
    + '  <em>' + who + (badge ? ' · ' + badge : '') + '</em>'
    + '</div>').join('');
}

function oPaintTabs() {
  const tabs = [['all', '全部工具'], ['mine', '我的提交']];
  if (OpenStore.canManage) {
    tabs.push(['review', '待审核'], ['manage', '工具管理'], ['groups', '用户组']);
  }
  const host = document.getElementById('ot-tabs');
  host.innerHTML = tabs.map(([k, cn]) => '<button class="ot-tab'
    + (OpenStore.tab === k ? ' on' : '') + '" data-k="' + k + '">' + cn + '</button>').join('');
  host.querySelectorAll('.ot-tab').forEach((b) => {
    b.onclick = () => { OpenStore.tab = b.dataset.k; oPaintTabs(); oPaintPane(); };
  });
}

async function oLoad() {
  const jobs = [
    api('/api/open/catalog' + (OpenStore.q ? '?q=' + encodeURIComponent(OpenStore.q) : '')),
    api('/api/open/requests/mine').catch(() => ({ requests: [] })),
  ];
  if (OpenStore.canManage) {
    jobs.push(api('/api/open/admin/requests').catch(() => ({ requests: [] })));
    jobs.push(api('/api/open/admin/groups').catch(() => ({ groups: [] })));
    jobs.push(api('/api/open/admin/users').catch(() => ({ users: [] })));
  }
  const [cat, mine, allReq, groups, users] = await Promise.all(jobs);
  OpenStore.items = (cat && cat.items) || [];
  OpenStore.mine = (cat && cat.mine) || [];
  OpenStore.reqs = (mine && mine.requests) || [];
  if (allReq) OpenStore.pending = (allReq.requests || []);
  if (groups) OpenStore.groups = groups.groups || [];
  if (users) OpenStore.users = users.users || [];
  OpenStore.loaded = true;
  oPaintFlow();
  oPaintPane();
}

function oPaintPane() {
  const host = document.getElementById('ot-body');
  if (!host) return;
  // 空状态里的"提交第一个工具"按钮：用委托，因为 pane 会重绘
  host.onclick = (e) => {
    if (e.target && e.target.id === 'ot-empty-new') oSubmitDialog();
  };
  if (!OpenStore.loaded) { host.innerHTML = '<div class="empty">加载中…</div>'; return; }
  const panes = {
    all: () => {
      const myId = (OpenStore.me && OpenStore.me.user && OpenStore.me.user.id) || 0;
      const rows = OpenStore.items.filter((t) => t.status === 'published'
        || (t.owner_id && myId === t.owner_id));
      return ''
        + '<div class="ot-tools"><input id="ot-q" placeholder="搜索工具名称、说明、标签" value="'
        + oEsc(OpenStore.q) + '"></div>'
        + (rows.length ? '<div class="ot-grid">' + rows.map(oCard).join('') + '</div>'
          // 空状态要给"下一步做什么"，而不是一句"还没有"。
          // 这个页面首个用户进来时必然是空的，空状态就是它的事实首屏。
          : '<div class="ot-empty">'
            + '<div class="ot-empty-ico">' + (typeof art === 'function' ? art('tools', 96) : '') + '</div>'
            + '<h3>还没有工具被发布</h3>'
            + '<p>工具开放平台靠社区共建：谁写了好用的脚本，谁就提交上来。<br>'
            + '首个提交经审核通过后，会出现在这里。</p>'
            + '<div class="ot-empty-acts">'
            + '<button class="btn primary" id="ot-empty-new">提交我的第一个工具</button>'
            + '<a class="btn ghost" href="#/market">看看技能市场 →</a>'
            + '</div>'
            + '<ul class="ot-empty-tip">'
            + '<li><b>能提交什么</b>分析脚本、批量处理流程、绘图模板、数据清洗规则</li>'
            + '<li><b>需要写什么</b>名称、一句话说明、用法；有 README 最好</li>'
            + '<li><b>审核看什么</b>用途是否明确、会不会执行危险操作、数据是否外传</li>'
            + '</ul>'
            + '</div>');
    },
    mine: () => (OpenStore.reqs.length ? '<div class="ot-list">'
      + OpenStore.reqs.map(oReqRow).join('') + '</div>'
      : '<div class="empty">还没有提交过。点右上角「提交工具」开始。</div>'),
    review: () => {
      const pend = OpenStore.pending.filter((r) => r.status === 'pending');
      return (pend.length ? '<div class="ot-list">' + pend.map(oReviewRow).join('') + '</div>'
        : '<div class="empty">没有待审核的申请。</div>');
    },
    manage: () => (OpenStore.items.length ? '<div class="ot-tbl-wrap"><table class="ot-tbl">'
      + '<thead><tr><th>工具</th><th>状态</th><th>可见性</th><th>版本</th><th>操作</th></tr></thead>'
      + '<tbody>' + OpenStore.items.map(oManageRow).join('') + '</tbody></table></div>'
      : '<div class="empty">暂无工具。</div>'),
    groups: () => oGroupsPane(),
  };
  host.innerHTML = (panes[OpenStore.tab] || panes.all)();
  const q = document.getElementById('ot-q');
  if (q) {
    q.oninput = (e) => {
      clearTimeout(q._t);
      q._t = setTimeout(() => { OpenStore.q = e.target.value.trim(); oLoad(); }, 320);
    };
  }
  bindPane();
}

function oCard(t) {
  const st = OPEN_STATUS[t.status] || ['—', 'wait'];
  return '<div class="ot-card" data-id="' + t.id + '">'
    + '<div class="ot-card-h"><b>' + oEsc(t.name) + '</b>'
    + '<span class="chip ' + st[1] + '">' + st[0] + '</span></div>'
    + '<p>' + oEsc(t.summary || '（暂无说明）') + '</p>'
    + '<div class="ot-card-m"><span>' + oEsc(t.discipline || '通用') + '</span>'
    + '<span>' + oEsc(OPEN_VIS[t.visibility] || '') + '</span>'
    + '<span>v' + oEsc(t.version || '') + '</span>'
    + '<a href="#" class="ot-more" data-detail="' + t.id + '">详情</a></div></div>';
}

function oReqRow(r) {
  const st = r.status === 'pending' ? ['待审核', 'warn']
    : r.status === 'approved' ? ['已通过', 'ok'] : ['已驳回', 'err'];
  return '<div class="ot-row">'
    + '<div class="ot-row-l"><b>' + oEsc((r.payload && (r.payload.name || r.tool_name)) || '—')
    + '</b><span>' + (r.kind === 'new' ? '新工具' : '维护申请')
    + ' · ' + new Date(r.created_at * 1000).toLocaleString('zh-CN') + '</span>'
    + (r.review_note ? '<span class="ot-note">审核意见：' + oEsc(r.review_note) + '</span>' : '')
    + '</div><span class="chip ' + st[1] + '">' + st[0] + '</span></div>';
}

function oReviewRow(r) {
  return '<div class="ot-row">'
    + '<div class="ot-row-l"><b>' + oEsc((r.payload && r.payload.name) || r.tool_name || '—')
    + '</b><span>' + (r.kind === 'new' ? '新工具' : '维护申请')
    + ' · 提交人 ' + oEsc(r.submitter || r.user_id) + '</span>'
    + '<span class="ot-note">' + oEsc((r.payload && (r.payload.summary || r.payload.readme)) || '')
    + '</span></div>'
    + '<div class="ot-row-a">'
    + '<button class="btn sm primary" data-ok="' + r.id + '">通过并发布</button>'
    + '<button class="btn sm ghost" data-no="' + r.id + '">驳回</button>'
    + '</div></div>';
}

function oManageRow(t) {
  const st = OPEN_STATUS[t.status] || ['—', 'wait'];
  return '<tr><td><b>' + oEsc(t.name) + '</b><div class="ot-sub">' + oEsc(t.slug) + '</div></td>'
    + '<td><span class="chip ' + st[1] + '">' + st[0] + '</span></td>'
    + '<td>' + oEsc(OPEN_VIS[t.visibility] || '') + '</td>'
    + '<td>v' + oEsc(t.version || '') + '</td>'
    + '<td class="ot-acts">'
    + (t.status === 'published'
      ? '<button class="btn sm ghost" data-unpub="' + t.id + '">下架</button>'
      : '<button class="btn sm primary" data-pub="' + t.id + '">发布</button>')
    + '<button class="btn sm ghost" data-vis="' + t.id + '">可见性</button>'
    + '<button class="btn sm ghost danger" data-del="' + t.id + '">删除</button>'
    + '</td></tr>';
}

function oGroupsPane() {
  return '<div class="ot-groups">'
    + '<div class="ot-newgrp"><input id="ot-g-name" placeholder="新组名，如：肾内科课题组">'
    + '<input id="ot-g-note" placeholder="备注（可选）">'
    + '<button class="btn sm primary" id="ot-g-add">建组</button></div>'
    + (OpenStore.groups.length ? OpenStore.groups.map((g) => '<div class="ot-group">'
      + '<div class="ot-group-h"><b>' + oEsc(g.name) + '</b>'
      + '<span class="ot-sub">' + oEsc(g.note || '') + ' · ' + (g.member_ids || []).length + ' 人</span>'
      + '<button class="btn sm ghost" data-gdel="' + g.id + '">删除组</button></div>'
      + '<div class="ot-members">' + (g.members || []).map((m) => '<span class="ot-mchip">'
        + oEsc(m.nickname || ('用户 ' + m.user_id)) + '</span>').join('')
      + '</div>'
      + '<div class="ot-row"><input id="ot-m-' + g.id + '" placeholder="按用户 ID 添加，逗号分隔，如 3,7,12">'
      + '<button class="btn sm" data-gmem="' + g.id + '">保存成员</button></div>'
      + '</div>').join('') : '<div class="empty">还没有用户组。</div>')
    + '</div>';
}

/* ---------------- 交互绑定 ---------------- */
function bindPane() {
  const $ = (s) => document.querySelector(s);
  const $$ = (s) => Array.from(document.querySelectorAll(s));

  $$('[data-detail]').forEach((a) => {
    a.onclick = (e) => { e.preventDefault(); oDetail(+a.dataset.detail); };
  });
  $$('[data-ok]').forEach((b) => {
    b.onclick = () => oReview(+b.dataset.ok, 'approved');
  });
  $$('[data-no]').forEach((b) => {
    b.onclick = () => {
      const note = prompt('驳回理由（会给提交人看）', '说明不够完整');
      if (note === null) return;
      oReview(+b.dataset.no, 'rejected', note);
    };
  });
  $$('[data-pub]').forEach((b) => {
    b.onclick = async () => {
      try { await api('/api/open/admin/' + b.dataset.pub + '/publish', { method: 'POST' }); toast('已发布'); oLoad(); }
      catch (e) { toast(e.message, true); }
    };
  });
  $$('[data-unpub]').forEach((b) => {
    b.onclick = async () => {
      if (!confirm('下架后普通用户立即看不到，确定？')) return;
      try { await api('/api/open/admin/' + b.dataset.unpub + '/unpublish', { method: 'POST' }); toast('已下架'); oLoad(); }
      catch (e) { toast(e.message, true); }
    };
  });
  $$('[data-del]').forEach((b) => {
    b.onclick = async () => {
      if (!confirm('删除不可恢复（含授权记录）。日常建议用「下架」。')) return;
      try { await api('/api/open/admin/' + b.dataset.del, { method: 'DELETE' }); toast('已删除'); oLoad(); }
      catch (e) { toast(e.message, true); }
    };
  });
  $$('[data-vis]').forEach((b) => { b.onclick = () => oVisDialog(+b.dataset.vis); });
  $$('[data-gdel]').forEach((b) => {
    b.onclick = async () => {
      if (!confirm('删除用户组？绑定的工具会失去这批可见性。')) return;
      try { await api('/api/open/admin/groups/' + b.dataset.gdel, { method: 'DELETE' }); oLoad(); }
      catch (e) { toast(e.message, true); }
    };
  });
  $$('[data-gmem]').forEach((b) => {
    b.onclick = async () => {
      const gid = b.dataset.gmem;
      const raw = (document.getElementById('ot-m-' + gid) || {}).value || '';
      const ids = raw.split(/[,\s]+/).map((x) => parseInt(x, 10)).filter((x) => x > 0);
      try {
        await api('/api/open/admin/groups/' + gid + '/members', {
          method: 'POST', body: JSON.stringify({ user_ids: ids }) });
        toast('成员已更新（' + ids.length + ' 人）');
        oLoad();
      } catch (e) { toast(e.message, true); }
    };
  });
  const add = document.getElementById('ot-g-add');
  if (add) {
    add.onclick = async () => {
      const name = (document.getElementById('ot-g-name') || {}).value || '';
      if (!name.trim()) { toast('组名不能为空', true); return; }
      try {
        await api('/api/open/admin/groups', {
          method: 'POST',
          body: JSON.stringify({ name: name, note: (document.getElementById('ot-g-note') || {}).value || '' }),
        });
        toast('已建组');
        oLoad();
      } catch (e) { toast(e.message, true); }
    };
  }
}

async function oReview(reqId, decision, note) {
  try {
    await api('/api/open/admin/requests/' + reqId + '/review', {
      method: 'POST', body: JSON.stringify({ decision: decision, note: note || '' }) });
    toast(decision === 'approved' ? '已通过，工具已发布' : '已驳回');
    oLoad();
  } catch (e) { toast(e.message, true); }
}

/* ---------------- 弹窗：详情 / 提交 / 可见性 ---------------- */
function oModal(html) {
  let m = document.getElementById('ot-modal');
  if (!m) {
    m = document.createElement('div');
    m.id = 'ot-modal';
    m.className = 'st-modal';
    document.body.appendChild(m);
    m.onclick = (e) => { if (e.target === m && !m.querySelector('form')) m.hidden = true; };
  }
  m.innerHTML = '<div class="st-modal-card wide" role="dialog" aria-modal="true" aria-label="工具开放平台">'
    + '<button class="st-modal-x" id="ot-mx" aria-label="关闭">×</button>' + html + '</div>';
  m.hidden = false;
  document.getElementById('ot-mx').onclick = () => { m.hidden = true; m.replaceChildren(); };
  return m;
}

async function oDetail(tid) {
  try {
    const d = await api('/api/open/detail/' + tid);
    const t = d.tool;
    const st = OPEN_STATUS[t.status] || ['—', 'wait'];
    oModal('<h2>' + oEsc(t.name) + ' <span class="chip ' + st[1] + '">' + st[0] + '</span></h2>'
      + '<p class="sub">' + oEsc(t.summary) + '</p>'
      + '<div class="ot-kv"><span>当前版本</span><b>v' + oEsc(t.version) + '</b></div>'
      + (t.entry ? '<div class="ot-kv"><span>入口</span><b class="mono">' + oEsc(t.entry) + '</b></div>' : '')
      + '<div class="ot-kv"><span>可见性</span><b>' + oEsc(OPEN_VIS[t.visibility] || '')
      + (t.visible_groups && t.visible_groups.length
        ? '（' + t.visible_groups.map((g) => oEsc(g.name)).join('、') + '）' : '')
      + (t.visible_users && t.visible_users.length
        ? '（' + t.visible_users.map((u) => oEsc(u.nickname || u.user_id)).join('、') + '）' : '')
      + '</b></div>'
      + (t.readme ? '<pre class="st-pre">' + oEsc(t.readme) + '</pre>' : '')
      + oFileLinks(t.files, '版本文件')
      + '<div class="row" style="margin-top:10px">'
      + (t.status === 'published' ? '<button class="btn sm ghost" id="ot-maint">提交更新</button>' : '') + '</div>');
    const mb = document.getElementById('ot-maint');
    if (mb) mb.onclick = () => oSubmitDialog(t);
  } catch (e) { toast(e.message, true); }
}

function oFileSize(bytes) {
  if (bytes < 1024) return bytes + ' B';
  if (bytes < 1048576) return (bytes / 1024).toFixed(1) + ' KB';
  return (bytes / 1048576).toFixed(1) + ' MB';
}

function oFileLinks(files, title) {
  if (!files?.length) return '';
  return '<section class="ot-files"><strong>' + title + ' · ' + files.length + '</strong>'
    + files.map((f) => '<a class="ot-file" href="/api/open/files/' + f.id + '" download="' + oEsc(f.name)
      + '" title="SHA-256 ' + oEsc(f.sha256) + '">' + ic('paper', 16)
      + '<span>' + oEsc(f.name) + '</span><small>' + oFileSize(f.size) + '</small><b>下载</b></a>').join('')
    + '</section>';
}

function oSubmitDialog(base) {
  const isMaint = !!base;
  const modal = oModal('<h2>' + (isMaint ? '提交更新 · ' + oEsc(base.name) : '提交新工具') + '</h2>'
    + '<p class="sub">' + (isMaint
      ? '当前版本 v' + oEsc(base.version) + '。仅改说明时可不传文件。上传新版请包含全部文件，通过后整套替换。'
      : '审核前仅你和管理员可下载。通过后默认向所有登录用户开放全部附件，请使用脱敏示例。') + '</p>'
    + '<form class="ot-form ot-submit"><fieldset>'
    + '<div class="ot-fields">'
    + (isMaint ? '' : '<label>工具名称<input name="name" id="ot-f-name" required maxlength="100" placeholder="如 生存曲线绘制"></label>'
      + '<label>类别<select name="category" id="ot-f-kind">'
      + Object.entries(OT_KIND).map(([key, name]) => '<option value="' + key + '">' + name + '</option>').join('')
      + '</select></label>')
    + '<label>版本号<input name="version" maxlength="32" required value="' + (isMaint ? '' : '1.0.0') + '" placeholder="如 1.1.0"></label></div>'
    + '<label>一句话说明<input name="summary" id="ot-f-summary" required maxlength="240" placeholder="说明工具用途与适用场景" value="'
    + oEsc(base?.summary) + '"></label>'
    + '<div class="ot-upload-head"><strong>工具文件' + (isMaint ? '（选填）' : '') + '</strong>'
    + '<small id="ot-count" aria-live="polite"></small></div>'
    + '<input type="file" id="ot-files" multiple hidden>'
    + '<button type="button" id="ot-drop" disabled>' + ic('upload', 24)
    + '<span><b>选择文件</b> 或将文件拖到这里</span>'
    + '<small>上传 ZIP 工具包或脚本，可附使用文档和示例数据</small></button>'
    + '<div id="ot-selected"></div>'
    + '<label>使用说明（选填）<textarea name="readme" id="ot-f-readme" rows="3" placeholder="运行环境、依赖、启动方式、输入和输出示例">'
    + oEsc(base?.readme) + '</textarea></label></fieldset>'
    + '<footer><span id="ot-f-hint" role="alert"></span>'
    + '<button class="btn ghost" type="button" id="ot-f-cancel">取消</button>'
    + '<button class="btn primary" id="ot-f-go" disabled>提交审核</button></footer></form>');
  const form = modal.querySelector('form');
  const picker = form.querySelector('#ot-files');
  const drop = form.querySelector('#ot-drop');
  const list = form.querySelector('#ot-selected');
  const hint = form.querySelector('#ot-f-hint');
  const go = form.querySelector('#ot-f-go');
  const cancel = form.querySelector('#ot-f-cancel');
  const close = modal.querySelector('#ot-mx');
  const files = [];
  let limits;
  const total = () => files.reduce((sum, f) => sum + f.size, 0);
  cancel.onclick = () => close.click();

  function renderFiles() {
    form.querySelector('#ot-count').textContent = files.length + ' / ' + limits.max_files
      + ' 个文件 · ' + oFileSize(total()) + ' / ' + limits.max_mb + ' MB';
    list.innerHTML = files.map((f, i) => '<div class="ot-file">' + ic('paper', 16)
      + '<span>' + oEsc(f.name) + '</span><small>' + oFileSize(f.size) + '</small>'
      + '<button type="button" data-remove="' + i + '" aria-label="移除 ' + oEsc(f.name) + '">移除</button></div>').join('');
    form.elements.version.required = !isMaint || files.length > 0;
  }

  function addFiles(incoming) {
    if (!limits || go.disabled) return;
    hint.textContent = '';
    const batch = Array.from(incoming);
    const names = new Set(files.map((f) => f.name.trim().toLowerCase()));
    let bytes = total();
    for (const f of batch) {
      const name = f.name.trim().toLowerCase();
      bytes += f.size;
      if (!f.size) hint.textContent = '文件为空，请重新选择 ' + f.name;
      else if (names.has(name)) hint.textContent = '文件重名，请先移除或重命名 ' + f.name;
      else if (names.size >= limits.max_files) hint.textContent = '最多上传 ' + limits.max_files + ' 个文件';
      else if (bytes > limits.max_mb * 1048576) hint.textContent = '文件总大小超过 ' + limits.max_mb + ' MB';
      if (hint.textContent) return;
      names.add(name);
    }
    files.push(...batch);
    renderFiles();
  }

  api('/api/open/upload-limits').then((data) => {
    limits = data;
    renderFiles();
    go.disabled = drop.disabled = false;
  }).catch((e) => { hint.textContent = '无法获取上传限制，请重新打开。' + e.message; });
  drop.onclick = () => picker.click();
  picker.onchange = () => { addFiles(picker.files); picker.value = ''; };
  drop.ondragover = (e) => { e.preventDefault(); drop.classList.add('drag'); };
  drop.ondragleave = () => drop.classList.remove('drag');
  drop.ondrop = (e) => {
    e.preventDefault();
    drop.classList.remove('drag');
    addFiles(e.dataTransfer.files);
  };
  list.onclick = (e) => {
    const button = e.target.closest('[data-remove]');
    if (!button) return;
    files.splice(Number(button.dataset.remove), 1);
    hint.textContent = '';
    renderFiles();
  };

  function setSubmitting(busy) {
    for (const control of [go, cancel, close, form.querySelector('fieldset')]) control.disabled = busy;
    go.textContent = busy ? '提交中…' : '提交审核';
  }

  form.onsubmit = async (e) => {
    e.preventDefault();
    if (go.disabled) return;
    const data = new FormData(form);
    for (const key of Array.from(data.keys())) data.set(key, data.get(key).trim());
    if (!isMaint && !data.get('name')) { hint.textContent = '请填写工具名称'; return; }
    if (!data.get('summary')) { hint.textContent = '请填写一句话说明'; return; }
    if (!isMaint && !files.length) { hint.textContent = '请上传工具包或脚本'; drop.focus(); return; }
    if (files.length && !data.get('version')) { hint.textContent = '请填写版本号'; return; }
    if (isMaint && files.length && data.get('version') === base.version) {
      hint.textContent = '请为更新的文件填写新版本号';
      return;
    }
    hint.textContent = '';
    setSubmitting(true);
    try {
      if (files.length) {
        data.set('kind', isMaint ? 'maintenance' : 'new');
        if (isMaint) data.set('tool_id', base.id);
        files.forEach((f) => data.append('files', f));
        const response = await fetch('/api/open/requests/upload', { method: 'POST', body: data });
        const result = await response.json().catch(() => ({}));
        if (!response.ok || !result.ok) throw new Error(result.error || result.detail || '上传失败，请重试');
      } else {
        if (!data.get('version')) data.delete('version');
        await api('/api/open/requests', { method: 'POST', body: JSON.stringify({
          kind: 'maintenance', tool_id: base.id, payload: Object.fromEntries(data),
        }) });
      }
    } catch (err) {
      hint.textContent = err.message;
      setSubmitting(false);
      return;
    }
    close.disabled = false;
    close.click();
    toast('已提交，等待管理员审核');
    OpenStore.tab = 'mine';
    oLoad().catch(() => toast('提交成功，请刷新查看审核进度', true));
  };
}

function oVisDialog(tid) {
  const gs = OpenStore.groups || [];
  oModal('<h2>设置可见性</h2>'
    + '<p class="sub">只对已发布的工具生效。按用户/按组时必须给出名单，否则工具会不可见。</p>'
    + '<div class="ot-form">'
    + '<label>可见范围<select id="ot-v-type">'
    + '<option value="public">所有人</option>'
    + '<option value="group">指定用户组</option>'
    + '<option value="users">指定用户 ID</option></select></label>'
    + '<label id="ot-v-gwrap" hidden>选择用户组（可多选）<select id="ot-v-groups" multiple size="4">'
    + gs.map((g) => '<option value="' + g.id + '">' + oEsc(g.name) + '（'
      + (g.member_ids || []).length + ' 人）</option>').join('')
    + '</select></label>'
    + '<label id="ot-v-uwrap" hidden>用户 ID（逗号分隔）'
    + '<input id="ot-v-users" placeholder="如 3,7,12"></label>'
    + '<div class="hint" id="ot-v-hint"></div>'
    + '<div class="row"><button class="btn primary" id="ot-v-go">保存</button>'
    + '<button class="btn ghost" id="ot-v-cancel">取消</button></div></div>');
  const sel = document.getElementById('ot-v-type');
  const gw = document.getElementById('ot-v-gwrap');
  const uw = document.getElementById('ot-v-uwrap');
  sel.onchange = () => {
    gw.hidden = sel.value !== 'group';
    uw.hidden = sel.value !== 'users';
  };
  document.getElementById('ot-v-cancel').onclick = () => { document.getElementById('ot-modal').hidden = true; };
  document.getElementById('ot-v-go').onclick = async () => {
    const hint = document.getElementById('ot-v-hint');
    const body = { visibility: sel.value, user_ids: [], group_ids: [] };
    if (sel.value === 'group') {
      body.group_ids = Array.from(document.getElementById('ot-v-groups').selectedOptions)
        .map((o) => +o.value);
      if (!body.group_ids.length) { hint.textContent = '至少选一个组'; return; }
    }
    if (sel.value === 'users') {
      body.user_ids = (document.getElementById('ot-v-users').value || '')
        .split(/[,\s]+/).map((x) => parseInt(x, 10)).filter((x) => x > 0);
      if (!body.user_ids.length) { hint.textContent = '至少填一个用户 ID'; return; }
    }
    try {
      await api('/api/open/admin/' + tid + '/visibility', {
        method: 'POST', body: JSON.stringify(body) });
      document.getElementById('ot-modal').hidden = true;
      toast('可见性已更新');
      oLoad();
    } catch (e) { hint.textContent = e.message; }
  };
}
