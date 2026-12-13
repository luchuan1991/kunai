/* 管理台 · 工单：左侧列表 + 右侧对话，客服视角。
 *
 * 与用户端共用 /api/tickets 的数据结构，但走 /api/admin/tickets，
 * 差别只有三点：能看到内部备注、能改状态与优先级、能设处理人。
 *
 * 为什么内部备注要和公开回复放在同一个输入框、靠勾选框切换
 * ------------------------------------------------------
 * 分两个输入框时，客服写完发现写错框，要么全删重打、要么把内部话发给用户。
 * 同一个框 + 一个明确的「仅内部可见」勾选，误操作面最小；
 * 而且发送前按钮文案会变（"发送给用户" / "记为内部备注"），再提示一次。
 */
'use strict';

const TkState = {
  list: [],
  stats: null,
  current: null,
  filter: { status: '', kind: '', q: '' },
  internal: false,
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

const TK_CLS = { open: 'warn', in_progress: 'b', resolved: 'ok', closed: 'g' };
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
    <div class="tkq-item${TkState.current && TkState.current.id === t.id ? ' on' : ''}" data-tkq="${t.id}">
      <div class="tkq-top">
        <span class="adm-badge ${TK_CLS[t.status] || 'g'}">${esc(t.status_text)}</span>
        ${t.priority !== 'normal'
          ? `<span class="adm-badge ${TK_PRI_CLS[t.priority]}">${esc(t.priority_text)}</span>` : ''}
        ${t.unread_admin ? '<i class="tk-dot"></i>' : ''}
        <span class="tkq-time">${agoT(t.updated_at)}</span>
      </div>
      <b class="tkq-title">${esc(t.title)}</b>
      <small>${esc(t.nickname || '#' + t.user_id)} · ${esc(t.kind_text)} · #${t.id}</small>
    </div>`).join('');
  $$('#tkq-list [data-tkq]').forEach((el) => {
    el.onclick = () => openAdminTicket(Number(el.dataset.tkq));
  });
}

async function loadTkList() {
  const f = TkState.filter;
  const qs = new URLSearchParams();
  if (f.status) qs.set('status', f.status);
  if (f.kind) qs.set('kind', f.kind);
  if (f.q) qs.set('q', f.q);
  try {
    const d = await tkApi('/api/admin/tickets?' + qs.toString());
    TkState.list = d.tickets || [];
    TkState.stats = d.stats;
    paintTkList();
    paintTkStats();
  } catch (e) {
    const host = $('#tkq-list');
    if (host) host.innerHTML = `<div class="tk-empty err">读取失败：${esc(e.message)}</div>`;
  }
}

function paintTkStats() {
  const host = $('#tkq-stats');
  if (!host || !TkState.stats) return;
  const s = TkState.stats.by_status || {};
  const items = [
    ['待处理', s.open || 0, 'warn'], ['处理中', s.in_progress || 0, 'b'],
    ['已解决', s.resolved || 0, 'ok'], ['已关闭', s.closed || 0, 'g'],
  ];
  host.innerHTML = items.map(([k, v, c]) => `
    <span class="tkq-stat ${c}">${k} <b>${v}</b></span>`).join('')
    + (TkState.stats.unread_admin
      ? `<span class="tkq-stat err">未读 <b>${TkState.stats.unread_admin}</b></span>` : '');
}

async function openAdminTicket(id) {
  try {
    const d = await tkApi('/api/admin/tickets/' + id);
    TkState.current = d.ticket;
    paintTkDetail(d.ticket, d.user);
    loadTkList();      // 打开即清未读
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
    <header class="tkq-h">
      <div>
        <div class="tk-tag">
          <span class="adm-badge ${TK_CLS[t.status] || 'g'}">${esc(t.status_text)}</span>
          <span class="adm-badge g">${esc(t.kind_text)}</span>
          <span class="adm-badge ${TK_PRI_CLS[t.priority]}">${esc(t.priority_text)}</span>
          <span class="tk-id">#${t.id}</span>
        </div>
        <h3>${esc(t.title)}</h3>
        <small>${esc(user.nickname || '')}${user.phone_tail ? ' · …' + esc(user.phone_tail) : ''}
          · 提交于 ${fmtT(t.created_at)}</small>
      </div>
      <div class="tkq-h-acts">
        <select id="tkq-status">
          ${['open', 'in_progress', 'resolved', 'closed'].map((s) => `
            <option value="${s}"${s === t.status ? ' selected' : ''}>${
              { open: '待处理', in_progress: '处理中', resolved: '已解决', closed: '已关闭' }[s]}</option>`).join('')}
        </select>
        <select id="tkq-priority">
          ${['low', 'normal', 'high', 'urgent'].map((p) => `
            <option value="${p}"${p === t.priority ? ' selected' : ''}>${
              { low: '低', normal: '普通', high: '高', urgent: '紧急' }[p]}优先级</option>`).join('')}
        </select>
      </div>
    </header>
    <div class="tk-thread">${msgs}</div>
    <div class="tk-reply">
      <textarea id="tkq-body" rows="5" placeholder="回复内容。勾选「仅内部可见」则用户看不到这条。"></textarea>
      <div class="tk-reply-bar">
        <label class="tkq-chk"><input type="checkbox" id="tkq-internal"
          ${TkState.internal ? 'checked' : ''}> 仅内部可见</label>
        <button class="btn primary" id="tkq-send">发送给用户</button>
      </div>
    </div>`;

  const chk = $('#tkq-internal');
  const btn = $('#tkq-send');
  const sync = () => { btn.textContent = chk.checked ? '记为内部备注' : '发送给用户'; };
  chk.onchange = () => { TkState.internal = chk.checked; sync(); };
  sync();

  $('#tkq-status').onchange = async (e) => {
    try {
      await tkApi(`/api/admin/tickets/${t.id}/status`, {
        method: 'POST', body: JSON.stringify({ status: e.target.value }),
      });
      toast('状态已更新');
      await openAdminTicket(t.id); await loadTkList();
    } catch (ex) { toast('更新失败：' + ex.message, true); }
  };
  $('#tkq-priority').onchange = async (e) => {
    try {
      await tkApi(`/api/admin/tickets/${t.id}/assign`, {
        method: 'POST', body: JSON.stringify({ assignee: t.assignee || 0, priority: e.target.value }),
      });
      toast('优先级已更新');
      await openAdminTicket(t.id); await loadTkList();
    } catch (ex) { toast('更新失败：' + ex.message, true); }
  };
  btn.onclick = async () => {
    const body = $('#tkq-body').value.trim();
    if (!body) { toast('内容不能为空', true); return; }
    btn.disabled = true;
    try {
      await tkApi(`/api/admin/tickets/${t.id}/reply`, {
        method: 'POST',
        body: JSON.stringify({ body, internal: chk.checked }),
      });
      toast(chk.checked ? '已记为内部备注' : '已回复用户');
      $('#tkq-body').value = '';
      await openAdminTicket(t.id); await loadTkList();
    } catch (ex) { toast('发送失败：' + ex.message, true); btn.disabled = false; }
  };
}

/* 工单处理是管理后台的一个分区，和「用户与资源」共用页头、概况和分区条。
 * 原来它是独立页面（自带标题和刷新按钮），点过去页头、概况、分区条全没了，格式也对不上。
 * 现在只往管理后台的分区容器里画内容；旧地址 #/tickets-admin 打开管理后台并切到这一区。 */
Pages.ticketsAdminInto = function (host) {
  if (!host) return;
  host.innerHTML = `
  <div class="tkq in-admin">
    <div class="adm-toolbar">
      <input id="tkq-q" placeholder="搜标题或用户昵称" />
      <select id="tkq-fs" class="adm2-select">
        <option value="">全部状态</option>
        <option value="open">待处理</option>
        <option value="in_progress">处理中</option>
        <option value="resolved">已解决</option>
        <option value="closed">已关闭</option>
      </select>
      <div class="tkq-stats" id="tkq-stats"></div>
    </div>
    <div class="tkq-split">
      <div class="tkq-list" id="tkq-list"><div class="tk-empty">读取中…</div></div>
      <div class="tkq-detail" id="tkq-detail">
        <div class="tk-empty">从左侧选一条工单。回复后工单自动进入「处理中」。</div>
      </div>
    </div>
  </div>`;

  $('#tkq-fs').onchange = (e) => { TkState.filter.status = e.target.value; loadTkList(); };
  let timer = null;
  $('#tkq-q').oninput = (e) => {
    clearTimeout(timer);
    timer = setTimeout(() => { TkState.filter.q = e.target.value.trim(); loadTkList(); }, 260);
  };
  loadTkList();
};

/* 旧入口：#/tickets-admin → 管理后台的「工单处理」分区 */
Pages.ticketsAdmin = function () {
  AdmState.tab = 'tickets';
  location.replace('#/admin');
};
