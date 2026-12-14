/* 工单共用格式和附件展示，以及管理员会话。 */
'use strict';

const TICKET_STATUS_CLS = { open: 'warn', in_progress: 'b', resolved: 'ok', closed: 'g' };

function fmtT(sec) {
  if (!sec) return '—';
  const d = new Date(sec * 1000), p = (x) => String(x).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

function agoT(sec) {
  if (!sec) return '';
  const diff = Math.max(0, Date.now() / 1000 - sec);
  if (diff < 3600) return Math.max(1, Math.round(diff / 60)) + ' 分钟前';
  if (diff < 86400) return Math.round(diff / 3600) + ' 小时前';
  if (diff < 86400 * 30) return Math.round(diff / 86400) + ' 天前';
  return fmtT(sec).slice(0, 10);
}

function fmtSize(n) {
  if (n < 1024) return n + ' B';
  if (n < 1024 * 1024) return (n / 1024).toFixed(0) + ' KB';
  return (n / 1024 / 1024).toFixed(1) + ' MB';
}

async function showTicketFiles(box, id) {
  try {
    const { files = [] } = await tkApi(`/api/tickets/${id}/attachments`);
    if (!box.isConnected || !files.length) return;
    box.hidden = false;
    box.innerHTML = '<b>附件 ' + files.length + '</b>' + files.map(f => `
      <a class="tk-att-i" href="/api/tickets/attachments/${f.id}" target="_blank" rel="noopener">
        ${esc(f.name)} <i>${fmtSize(f.size)}</i></a>`).join('');
  } catch (e) {
    box.hidden = false;
    box.textContent = '附件读取失败：' + e.message;
  }
}

const TkState = {
  list: [],
  stats: null,
  current: null,
  filter: { status: '', q: '' },
  drafts: new Map(),
  listVersion: 0,
  detailVersion: 0,
};

async function tkApi(path, opts) {
  const res = await fetch(path, Object.assign({
    headers: { 'Content-Type': 'application/json' }, credentials: 'same-origin',
  }, opts));
  let data = {};
  try { data = await res.json(); } catch (e) { data = {}; }
  if (!res.ok || data.ok === false) {
    throw new Error(data.detail || data.error || (res.status + ' ' + res.statusText));
  }
  return data;
}

const TK_PRI_CLS = { urgent: 'err', high: 'warn', normal: 'g', low: 'g' };

function paintTkList() {
  const host = $('#tkq-list');
  if (!host) return;
  const rows = TkState.list;
  if (!rows.length) {
    host.innerHTML = '<div class="tk-empty">当前筛选下没有工单</div>';
    return;
  }
  host.innerHTML = rows.map((t) => `
    <button type="button" class="tkq-item${TkState.current && TkState.current.id === t.id ? ' on' : ''}" data-tkq="${t.id}">
      <div class="tkq-top">
        <span class="adm-badge ${TICKET_STATUS_CLS[t.status] || 'g'}">${esc(t.status_text)}</span>
        ${t.priority !== 'normal'
          ? `<span class="adm-badge ${TK_PRI_CLS[t.priority]}">${esc(t.priority_text)}</span>` : ''}
        ${t.unread_admin ? '<i class="tk-dot"></i>' : ''}
        <span class="tkq-time">${agoT(t.updated_at)}</span>
      </div>
      <b class="tkq-title">${esc(t.title)}</b>
      <small>${esc(t.nickname || '#' + t.user_id)} · ${esc(t.kind_text)} · #${t.id}</small>
    </button>`).join('');
  $$('#tkq-list [data-tkq]').forEach((el) => {
    el.onclick = () => openAdminTicket(Number(el.dataset.tkq));
  });
}

async function loadTkList() {
  const host = $('#tkq-list');
  if (!host) return;
  const version = ++TkState.listVersion;
  const f = TkState.filter;
  const qs = new URLSearchParams();
  if (f.status) qs.set('status', f.status);
  if (f.q) qs.set('q', f.q);
  try {
    const d = await tkApi('/api/admin/tickets?' + qs.toString());
    if (!host.isConnected || version !== TkState.listVersion) return;
    TkState.list = d.tickets || [];
    TkState.stats = d.stats;
    paintTkList();
    paintTkStats();
  } catch (e) {
    if (host.isConnected && version === TkState.listVersion) host.innerHTML = `<div class="tk-empty err">读取失败：${esc(e.message)}</div>`;
  }
}

const TK_STATUS = { open: '待处理', in_progress: '处理中', resolved: '已解决', closed: '已关闭' };

function paintTkStats() {
  const host = $('#tkq-stats');
  if (!host || !TkState.stats) return;
  const stats = TkState.stats;
  const items = [['', '全部'], ...Object.entries(TK_STATUS)];
  host.innerHTML = items.map(([key, label]) => `
    <button data-status="${key}" aria-pressed="${TkState.filter.status === key}">
      ${label} <b>${key ? stats.by_status[key] || 0 : stats.total}</b>
    </button>`).join('') + (stats.unread_admin ? `<span class="acx-unread">${stats.unread_admin} 条未读</span>` : '');
}

async function openAdminTicket(id) {
  const host = $('#tkq-detail');
  if (!host) return;
  const version = ++TkState.detailVersion;
  try {
    const d = await tkApi('/api/admin/tickets/' + id);
    if (!host.isConnected || version !== TkState.detailVersion) return;
    TkState.current = d.ticket;
    paintTkDetail(d.ticket, d.user || {});
    loadTkList();
  } catch (e) { toast('读取失败：' + e.message, true); }
}

function paintTkDetail(t, user) {
  const host = $('#tkq-detail');
  if (!host) return;
  const msgs = (t.messages || []).map((m) => {
    const isAdmin = m.author_role === 'admin';
    const internal = m.visibility === 'internal';
    return `<div class="tk-msg${isAdmin ? ' admin' : ''}${internal ? ' internal' : ''}">
      <div class="tk-msg-h"><b>${isAdmin ? (esc(m.nickname || '客服')) : esc(m.nickname || '用户')}</b>
        ${internal ? '<span class="adm-badge warn">内部备注</span>' : ''}
        <span>${fmtT(m.created_at)}</span></div>
      <div class="tk-msg-b">${esc(m.body).replace(/\n/g, '<br>')}</div>
    </div>`;
  }).join('') || '<div class="tk-empty">暂无消息</div>';

  host.innerHTML = `
    <button class="btn ghost sm" id="tkq-back">返回工单列表</button>
    <header class="tkq-h">
      <div>
        <div class="tk-tag">
          <span class="adm-badge ${TICKET_STATUS_CLS[t.status] || 'g'}">${esc(t.status_text)}</span>
          <span class="adm-badge g">${esc(t.kind_text)}</span>
          <span class="adm-badge ${TK_PRI_CLS[t.priority]}">${esc(t.priority_text)}</span>
          <span class="tk-id">#${t.id}</span>
        </div>
        <h3>${esc(t.title)}</h3>
        <small>${esc(user.nickname || '')}${user.phone_tail ? ' · …' + esc(user.phone_tail) : ''}
          · 提交于 ${fmtT(t.created_at)}</small>
      </div>
      <div class="tkq-h-acts">
        <select id="tkq-status" aria-label="工单状态">
          ${Object.entries(TK_STATUS).map(([key, label]) => `
            <option value="${key}"${key === t.status ? ' selected' : ''}>${label}</option>`).join('')}
        </select>
        <select id="tkq-priority" aria-label="优先级">
          ${['low', 'normal', 'high', 'urgent'].map((p) => `
            <option value="${p}"${p === t.priority ? ' selected' : ''}>${
              { low: '低', normal: '普通', high: '高', urgent: '紧急' }[p]}优先级</option>`).join('')}
        </select>
      </div>
    </header>
    <div class="tk-thread">${msgs}</div>
    <div class="tk-att" id="tkq-files" hidden></div>
    <div class="tk-reply">
      <div class="desk-filters" id="tkq-mode">
        <button data-mode="public">回复用户</button><button data-mode="internal">内部备注</button>
      </div>
      <textarea id="tkq-body" rows="3" aria-label="消息内容"></textarea>
      <div class="tk-reply-bar">
        <span id="tkq-visibility"></span>
        <button class="btn primary" id="tkq-send">发送给用户</button>
      </div>
    </div>`;

  showTicketFiles($('#tkq-files'), t.id);
  const thread = host.querySelector('.tk-thread');
  thread.scrollTop = thread.scrollHeight;
  const split = host.parentElement;
  const entering = !split.classList.contains('reading');
  split.classList.add('reading');
  const back = $('#tkq-back');
  if (entering && back.offsetWidth) host.scrollIntoView({ block: 'start' });
  back.onclick = () => {
    split.classList.remove('reading');
    const row = $('#tkq-list .tkq-item.on') || $('#tkq-list');
    row.scrollIntoView({ block: 'center' });
  };

  const btn = $('#tkq-send');
  const body = $('#tkq-body');
  const modes = $('#tkq-mode');
  const draft = TkState.drafts.get(t.id) || { public: '', internal: '', mode: 'public' };
  function setMode(mode) {
    draft.mode = mode;
    const internal = mode === 'internal';
    for (const item of modes.children) item.setAttribute('aria-pressed', item.dataset.mode === mode);
    body.closest('.tk-reply').classList.toggle('internal', internal);
    body.value = draft[mode];
    body.placeholder = internal ? '记录处理过程或交接信息' : '输入回复内容';
    $('#tkq-visibility').textContent = internal ? '仅管理员可见' : '用户可见';
    btn.textContent = internal ? '保存内部备注' : '发送给用户';
  }
  setMode(draft.mode);
  modes.onclick = e => {
    if (!e.target.dataset.mode) return;
    setMode(e.target.dataset.mode);
    body.focus();
  };
  body.oninput = () => {
    draft[draft.mode] = body.value;
    if (draft.public || draft.internal) TkState.drafts.set(t.id, draft);
    else TkState.drafts.delete(t.id);
  };

  async function update(action, payload, message) {
    const controls = host.querySelectorAll('select, textarea, button');
    controls.forEach(el => { el.disabled = true; });
    try {
      await tkApi(`/api/admin/tickets/${t.id}/${action}`, { method: 'POST', body: JSON.stringify(payload) });
      if (action === 'reply') {
        draft[draft.mode] = '';
        if (!draft.public && !draft.internal) TkState.drafts.delete(t.id);
        body.value = '';
      }
      toast(message);
      if (btn.isConnected && split.classList.contains('reading')) await openAdminTicket(t.id);
      else if ($('#tkq-list')) loadTkList();
    } catch (e) {
      if (!btn.isConnected) return;
      host.querySelector('#tkq-status').value = t.status;
      host.querySelector('#tkq-priority').value = t.priority;
      toast('操作失败：' + e.message, true);
    } finally { controls.forEach(el => { el.disabled = false; }); }
  }
  $('#tkq-status').onchange = e => update('status', { status: e.target.value }, '状态已更新');
  $('#tkq-priority').onchange = e => update('assign',
    { assignee: t.assignee || 0, priority: e.target.value }, '优先级已更新');
  btn.onclick = () => {
    if (!body.value.trim()) { body.focus(); toast('内容不能为空', true); return; }
    const internal = draft.mode === 'internal';
    update('reply', { body: body.value.trim(), internal }, internal ? '已保存内部备注' : '已回复用户');
  };
}

Pages.ticketsAdminInto = function (host) {
  TkState.current = null;
  TkState.drafts.clear();
  host.innerHTML = `
    <div class="tkq in-admin">
      <div class="desk-tools">
        <div class="desk-filters" id="tkq-stats"></div>
        <label class="desk-search">${KWF.icon('search', 17)}
          <input type="search" id="tkq-q" aria-label="搜索工单" placeholder="搜索标题或用户昵称" value="${esc(TkState.filter.q)}">
        </label>
      </div>
      <div class="tkq-split">
        <div class="tkq-list" id="tkq-list"><div class="tk-empty">读取中…</div></div>
        <section class="tkq-detail" id="tkq-detail">
          <div class="desk-empty">${KWF.icon('chat', 34)}<b>选择工单查看对话</b></div>
        </section>
      </div>
    </div>`;
  $('#tkq-stats').onclick = e => {
    const button = e.target.closest('button');
    if (!button) return;
    TkState.filter.status = button.dataset.status;
    paintTkStats();
    loadTkList();
  };
  let timer;
  $('#tkq-q').oninput = e => {
    clearTimeout(timer);
    TkState.filter.q = e.target.value.trim();
    timer = setTimeout(() => { if (host.isConnected) loadTkList(); }, 240);
  };
  loadTkList();
};

/* 旧入口：#/tickets-admin → 管理后台的「工单处理」分区 */
Pages.ticketsAdmin = function () {
  location.replace('#/admin/tickets');
};
