/* 账号与工单：左侧账户导航 + 右侧内容。
 *
 * 结构照参考产品（ClawsGO）：通用 / 个人资料 / 邀请 / 工单。
 * 路由：#/account（通用）、#/account/profile、#/account/invite、#/account/tickets
 *
 * 为什么工单弹窗不用 <dialog>
 * --------------------------
 * <dialog> 的 ::backdrop 在部分 WebView（桌面壳）里不显示，弹窗会像"漂在页面上"。
 * 这里用手写 mask + 绝对定位，样式可控，也和门户那边的 modal 保持一套做法。
 *
 * 正文模板：预填在 textarea 的**值**里而不是 placeholder。
 * 手机上 placeholder 一输入就消失，用户会忘该写什么，最后交上来一句"不能用"。
 */
'use strict';

const AccState = {
  me: null,
  tickets: [],
  meta: null,
  open: null,     // 当前打开的工单详情
  kindFilter: '',
};

async function accApi(path, opts) {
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

/* ---------------- 左侧账户导航（由页面自己画，不塞进 index.html 主侧栏） ---------------- */
function accShell(active, inner) {
  const me = AccState.me;
  const nav = [
    ['general', '#/my', '通用', 'home'],
    ['profile', '#/my/profile', '个人资料', 'misc'],
    ['invite', '#/my/invite', '邀请', 'tools'],
    ['tickets', '#/my/tickets', '工单', 'paper'],
    ['invoices', '#/my/invoices', '发票', 'misc'],
  ];
  return `<div class="acc">
    <aside class="acc-nav">
      <div class="acc-brand">账号中心</div>
      ${nav.map(([k, href, name, ico]) => `
        <a class="acc-link${k === active ? ' on' : ''}" href="${href}">
          <span class="acc-ico">${ico === 'home' ? '⌂' : ico === 'misc' ? '◎' : ico === 'tools' ? '⛭' : '⛭'}</span>${name}
        </a>`).join('')}
    </aside>
    <div class="acc-body">${inner}</div>
  </div>`;
}

/* ---------------- 工单列表 ---------------- */
function paintTickets() {
  const host = $('#tk-list');
  if (!host) return;
  const rows = AccState.tickets;
  if (!rows.length) {
    host.innerHTML = `<div class="tk-empty">还没有工单。<br>
      <small>使用中遇到问题、想提功能建议、或需要账单与退款处理，都可以在这里提交，3 天内回复。</small></div>`;
    return;
  }
  host.innerHTML = rows.map((t) => `
    <div class="tk-row" data-tk="${t.id}">
      <div class="tk-row-l">
        <span class="adm-badge ${TICKET_STATUS_CLS[t.status] || 'g'}">${esc(t.status_text)}</span>
        <b>${esc(t.title)}</b>
        <small>${esc(t.kind_text)} · #${t.id} · ${t.msg_count} 条消息 · 更新于 ${fmtT(t.updated_at)}</small>
      </div>
      <div class="tk-row-r">${t.unread_user ? '<i class="tk-dot"></i>' : ''}
        <span class="acc-arrow">›</span></div>
    </div>`).join('');
  $$('#tk-list [data-tk]').forEach((el) => {
    el.onclick = () => openTicket(Number(el.dataset.tk));
  });
}

async function loadTickets() {
  try {
    const d = await accApi('/api/tickets');
    AccState.tickets = d.tickets || [];
    paintTickets();
  } catch (e) {
    const host = $('#tk-list');
    if (host) host.innerHTML = `<div class="tk-empty err">读取工单失败：${esc(e.message)}
      <br><small>工单需要登录后使用。请先到门户登录。</small></div>`;
  }
}

/* ---------------- 工单详情（抽屉） ---------------- */
async function openTicket(id) {
  try {
    const d = await accApi('/api/tickets/' + id);
    AccState.open = d.ticket;
    paintTicketDrawer(d.ticket);
    loadTickets();          // 打开即已读，回列表刷新红点
  } catch (e) {
    toast('读取工单失败：' + e.message, true);
  }
}

function paintTicketDrawer(t) {
  const g = $('#tk-drawer');
  if (!g) return;
  const msgs = (t.messages || []).map((m) => {
    const isAdmin = m.author_role === 'admin';
    return `<div class="tk-msg${isAdmin ? ' admin' : ''}">
      <div class="tk-msg-h"><b>${isAdmin ? (esc(m.nickname || '客服')) : '我'}</b>
        <span>${fmtT(m.created_at)}</span></div>
      <div class="tk-msg-b">${esc(m.body).replace(/\n/g, '<br>')}</div>
    </div>`;
  }).join('') || '<div class="tk-empty">暂无消息</div>';

  const canReply = t.status !== 'resolved' && t.status !== 'closed';
  g.innerHTML = `
  <div class="tk-mask" id="tk-mask"></div>
  <div class="tk-card">
    <header>
      <div>
        <div class="tk-tag"><span class="adm-badge ${TICKET_STATUS_CLS[t.status] || 'g'}">${esc(t.status_text)}</span>
          <span class="adm-badge g">${esc(t.kind_text)}</span>
          <span class="tk-id">#${t.id}</span></div>
        <h3>${esc(t.title)}</h3>
        <small>提交于 ${fmtT(t.created_at)}</small>
      </div>
      <button class="adm-x" id="tk-close-x" aria-label="关闭">×</button>
    </header>
    <div class="tk-thread">${msgs}</div>
    <div class="tk-att" id="tk-att" hidden></div>
    <div class="tk-reply">
      <textarea id="tk-reply-body" rows="5" placeholder="补充说明，或直接粘贴截图链接…"></textarea>
      <div class="tk-reply-bar">
        ${t.status === 'closed'
          ? '<span class="adm-hint" style="margin:0">工单已关闭，回复会自动重新打开。</span>'
          : `<button class="btn ghost" id="tk-do-close">关闭工单</button>`}
        <button class="btn primary" id="tk-do-reply">发送</button>
      </div>
    </div>
  </div>`;
  // 附件：详情里只读展示（下载/查看），新增走「新建工单」时的选择
  accApi(`/api/tickets/${t.id}/attachments`).then((d) => {
    const files = d.files || [];
    const box = $('#tk-att');
    if (!box || !files.length) return;
    box.hidden = false;
    box.innerHTML = '<b>附件 ' + files.length + '</b>'
      + files.map((f) => `<a class="tk-att-i" href="/api/tickets/attachments/${f.id}"
          target="_blank" rel="noopener">📎 ${esc(f.name)}
          <i>${fmtSize(f.size)}</i></a>`).join('');
  }).catch(() => {});

  $('#tk-close-x').onclick = closeTicketDrawer;
  $('#tk-mask').onclick = closeTicketDrawer;
  $('#tk-do-reply').onclick = async () => {
    const body = $('#tk-reply-body').value.trim();
    if (!body) { toast('内容不能为空', true); return; }
    try {
      await accApi(`/api/tickets/${t.id}/reply`, { method: 'POST', body: JSON.stringify({ body }) });
      toast('已发送');
      await openTicket(t.id);
    } catch (e) { toast('发送失败：' + e.message, true); }
  };
  const cb = $('#tk-do-close');
  if (cb) cb.onclick = async () => {
    if (!confirm('关闭后客服不会再跟进这条工单。确认关闭？\n\n如果问题已解决，关掉它能让客服专注处理其他工单。')) return;
    try {
      await accApi(`/api/tickets/${t.id}/close`, { method: 'POST' });
      toast('已关闭');
      await openTicket(t.id);
    } catch (e) { toast('关闭失败：' + e.message, true); }
  };
}

function closeTicketDrawer() {
  const g = $('#tk-drawer');
  if (g) g.innerHTML = '';
  AccState.open = null;
}

/* ---------------- 新建工单弹窗 ---------------- */
function openNewTicket() {
  const meta = AccState.meta || { kinds: [], body_template: '' };
  const kinds = meta.kinds || [];
  const g = $('#tk-drawer');
  g.innerHTML = `
  <div class="tk-mask" id="nt-mask"></div>
  <div class="tk-card nt">
    <header>
      <div><h3>新建工单</h3><p class="tk-sub">3 天内处理。描述越具体，处理越快</p></div>
      <button class="adm-x" id="nt-x" aria-label="关闭">×</button>
    </header>
    <div class="nt-field"><label>类型</label>
      <div class="nt-select" id="nt-kinds">
        <button class="nt-select-btn" id="nt-kind-btn" type="button">
          <span id="nt-kind-label">${esc(kinds[0] ? kinds[0].name : '产品使用问题')}</span>
          <span class="nt-caret">⌄</span></button>
        <div class="nt-menu" id="nt-kind-menu" hidden>
          ${kinds.map((k, i) => `<button type="button" data-kind="${k.code}">
            ${esc(k.name)}${i === 0 ? '<span class="nt-check">✓</span>' : ''}</button>`).join('')}
        </div>
      </div>
    </div>
    <div class="nt-field"><label>标题</label>
      <input id="nt-title" placeholder="一句话概括" maxlength="120"></div>
    <div class="nt-field"><label>内容</label>
      <textarea id="nt-body" rows="9" placeholder="">${esc(meta.body_template || '')}</textarea></div>
    <div class="nt-field" id="nt-files-wrap" hidden>
      <label>附件</label>
      <div class="nt-files" id="nt-files"></div>
    </div>
    <div class="nt-bar">
      <input type="file" id="nt-file-input" multiple hidden
        accept=".png,.jpg,.jpeg,.gif,.webp,.bmp,.pdf,.txt,.log,.csv,.xlsx,.xls,.doc,.docx,.ppt,.pptx,.zip,.7z,.rar,.json,.yml,.yaml">
      <button class="btn ghost sm" id="nt-attach">📎 添加附件</button>
      <div class="nt-bar-r">
        <button class="btn ghost" id="nt-cancel">取消</button>
        <button class="btn primary" id="nt-submit">提交</button>
      </div>
    </div>
  </div>`;

  let kind = kinds[0] ? kinds[0].code : 'usage';
  const menu = $('#nt-kind-menu');
  $('#nt-kind-btn').onclick = () => { menu.hidden = !menu.hidden; };
  $$('#nt-kind-menu button').forEach((b) => {
    b.onclick = () => {
      kind = b.dataset.kind;
      $('#nt-kind-label').textContent = b.textContent.trim().replace('✓', '').trim();
      $$('#nt-kind-menu button').forEach((x) => {
        x.classList.toggle('on', x === b);
        const c = x.querySelector('.nt-check');
        if (c) c.remove();
        if (x === b) x.insertAdjacentHTML('beforeend', '<span class="nt-check">✓</span>');
      });
      menu.hidden = true;
    };
  });
  document.addEventListener('click', function hide(e) {
    if (!document.body.contains(menu)) { document.removeEventListener('click', hide); return; }
    if (!e.target.closest('#nt-kinds')) menu.hidden = true;
  });

  $('#nt-x').onclick = closeTicketDrawer;
  $('#nt-mask').onclick = closeTicketDrawer;
  $('#nt-cancel').onclick = closeTicketDrawer;
  /* 附件：先选文件，提交工单后再上传。
   * 为什么不是选完就传 —— 新建工单时还没有 ticket_id，接口没有挂载点。
   * 也不能等提交完再让用户重选一遍：他刚挑过的文件会丢。
   * 所以这里把 File 对象先攒在内存里，拿到 id 后按顺序上传，
   * 任何一个失败都明确告诉用户是哪张、为什么。 */
  Attach.clear();
  const fileInput = $('#nt-file-input');
  const filesBox = $('#nt-files');
  const filesWrap = $('#nt-files-wrap');

  const repaintFiles = () => {
    const list = Attach.list();
    filesWrap.hidden = !list.length;
    filesBox.innerHTML = list.map((f, i) => `
      <span class="nt-file${f.state === 'fail' ? ' bad' : ''}">
        ${esc(f.name.length > 26 ? f.name.slice(0, 24) + '…' : f.name)}
        <i>${f.state === 'ok' ? '已上传'
          : f.state === 'up' ? '上传中'
          : f.state === 'fail' ? '失败' : fmtSize(f.size)}</i>
        ${f.state === 'ok' ? '' : `<button data-rm="${i}" title="移除">×</button>`}
      </span>`).join('');
    $$('[data-rm]', filesBox).forEach((b) => {
      b.onclick = () => { Attach.remove(Number(b.dataset.rm)); repaintFiles(); };
    });
  };

  $('#nt-attach').onclick = () => fileInput.click();
  fileInput.onchange = () => {
    const picked = Array.from(fileInput.files || []);
    fileInput.value = '';            // 允许重复选同一个文件
    for (const f of picked) {
      const err = Attach.validate(f);
      if (err) { toast(err, true); continue; }
      Attach.add(f);
    }
    repaintFiles();
  };
  repaintFiles();
  $('#nt-submit').onclick = async () => {
    const title = $('#nt-title').value.trim();
    const body = $('#nt-body').value.trim();
    if (!title) { toast('请填写标题', true); return; }
    if (!body || body === (AccState.meta || {}).body_template) {
      toast('请把内容填完整（只留模板等于没说问题）', true); return;
    }
    const btn = $('#nt-submit');
    btn.disabled = true;
    try {
      const d = await accApi('/api/tickets', {
        method: 'POST', body: JSON.stringify({ kind, title, body }),
      });
      const tid = d.ticket.id;
      // 工单已经建好，附件属于"追加"动作：
      // 即使附件全部失败，工单本身不能回滚——用户写的内容已经存下了，
      // 这里只提示附件哪几个没传上，让他进详情页重试。
      const pend = Attach.list().filter((x) => x.state !== 'ok');
      if (pend.length) {
        btn.textContent = '上传附件…';
        const r = await uploadAttachments(tid);
        if (r.fail) {
          toast(`工单 #${tid} 已提交，但 ${r.fail} 个附件上传失败`, true);
        } else {
          toast(`已提交，工单 #${tid}（${r.ok} 个附件）`);
        }
      } else {
        toast('已提交，工单 #' + tid);
      }
      Attach.clear();
      closeTicketDrawer();
      await loadTickets();
    } catch (e) {
      toast('提交失败：' + e.message, true);
      btn.disabled = false;
      btn.textContent = '提交';
    }
  };
}

/* ---------------- 四个页面 ---------------- */
Pages.account = async function (view, sub) {
  try {
    const me = await accApi('/api/account/me');
    AccState.me = me.user || null;
    if (!me.logged_in) {
      view.innerHTML = accShell('general', `
        <div class="acc-card"><h2>还没有登录</h2>
        <p class="adm-hint">工单、邀请、额度都需要登录后才能使用。</p>
        <a class="btn primary" href="/portal.html#login">去登录</a></div>`);
      return;
    }
  } catch (e) { /* 下面按未登录处理 */ }

  if (sub === 'tickets') return renderTickets(view);
  if (sub === 'profile') return renderProfile(view);
  if (sub === 'invite') return renderInvite(view);
  if (sub === 'invoices') return renderInvoices(view);
  return renderGeneral(view);
};

function renderGeneral(view) {
  const u = AccState.me || {};
  view.innerHTML = accShell('general', `
    <div class="acc-card">
      <h2>通用</h2>
      <p class="adm-hint">账号与最近动态。</p>
      <div class="acc-grid">
        <div><span>昵称</span><b>${esc(u.nickname || '')}</b></div>
        <div><span>账号</span><b>#${u.id || 0}</b></div>
        <div><span>身份</span><b>${u.role === 'admin' ? '管理员' : '用户'}</b></div>
        <div><span>状态</span><b>${u.status === 'disabled' ? '已停用' : '正常'}</b></div>
      </div>
      <div class="acc-acts">
        <a class="btn" href="#/account/tickets">我的工单</a>
        <a class="btn ghost" href="#/account/invite">邀请好友</a>
        ${u.role === 'admin' ? '<a class="btn ghost" href="#/admin">管理后台</a>' : ''}
      </div>
    </div>`);
}

function renderProfile(view) {
  const u = AccState.me || {};
  view.innerHTML = accShell('profile', `
    <div class="acc-card">
      <h2>个人资料</h2>
      <p class="adm-hint">手机号与邮箱以脱敏形式展示。修改密码请到门户页的账号设置。</p>
      <div class="acc-grid">
        <div><span>昵称</span><b>${esc(u.nickname || '')}</b></div>
        <div><span>手机尾号</span><b>${u.phone_tail ? '…' + esc(u.phone_tail) : '未绑定'}</b></div>
        <div><span>邮箱</span><b>${esc(u.email || '未绑定')}</b></div>
        <div><span>注册时间</span><b>${fmtT(u.created_at)}</b></div>
      </div>
    </div>`);
}

async function renderInvite(view) {
  view.innerHTML = accShell('invite', '<div class="acc-card"><h2>邀请</h2>'
    + '<p class="adm-hint">读取中…</p></div>');
  let d = { invites: [], invited: 0, activated: 0 };
  try { d = await accApi('/api/my/invites'); }
  catch (e) {
    view.innerHTML = accShell('invite', `<div class="acc-card"><h2>邀请</h2>
      <p class="adm-hint err">读取失败：${esc(e.message)}</p></div>`);
    return;
  }
  const invites = d.invites || [];

  const cards = invites.map((x) => {
    const tag = (x.note || '').trim() || '默认';
    const n = x.used_by ? 1 : 0;
    return `<div class="inv-item">
      <div class="inv-item-l">
        <div class="inv-code-row"><b class="mono">${esc(x.code)}</b>
          <span class="inv-tag">${esc(tag)}</span></div>
        <div class="inv-sub">已邀请 ${n} 人${x.used_by ? '' : ' · 尚未使用'}</div>
      </div>
      <div class="inv-item-r">
        <button class="inv-ico" data-edit="${esc(x.code)}" title="改来源标签">✎</button>
        <button class="inv-ico" data-copy="${esc(x.code)}" title="复制邀请码">⧉</button>
        <button class="btn sm" data-link="${esc(x.code)}">↗ 复制链接</button>
      </div>
    </div>`;
  }).join('') || '<div class="tk-empty">还没有邀请码。填一个来源标签（比如"科室群"），便于以后看哪个渠道来的人多。</div>';

  view.innerHTML = accShell('invite', `
    <div class="acc-card">
      <h2>邀请</h2>
      <div class="inv-stats">
        <div><b>${d.invited || 0}</b><span>已邀请</span></div>
        <div class="inv-div"></div>
        <div><b>${d.activated || 0}</b><span>已激活</span></div>
      </div>

      <h3 class="inv-h">创建邀请码</h3>
      <p class="adm-hint" style="margin:0 0 10px">
        每位受邀者完成首次使用后，你和对方各获得
        ${((d.bonus || {}).inviter || 1500).toLocaleString('zh-CN')} 算力。
        可为不同来源创建邀请码，方便区分邀请记录。</p>
      <div class="inv-new">
        <input id="inv-src" placeholder="来源标签（选填，如渠道或活动名）" maxlength="40" />
        <button class="btn primary" id="inv-create">+ 创建</button>
      </div>

      <div class="inv-list">${cards}</div>
    </div>`);

  const origin = location.origin;
  const linkOf = (code) => `${origin}/portal.html?invite=${encodeURIComponent(code)}`;

  const copy = async (text, okMsg) => {
    try {
      await navigator.clipboard.writeText(text);
      toast(okMsg);
    } catch (e) {
      // 非 https 或旧 WebView 里 clipboard 不可用，退回到临时 textarea
      const ta = document.createElement('textarea');
      ta.value = text; document.body.appendChild(ta); ta.select();
      try { document.execCommand('copy'); toast(okMsg); }
      catch (e2) { prompt('复制失败，手动复制：', text); }
      ta.remove();
    }
  };

  $('#inv-create').onclick = async () => {
    const src = $('#inv-src').value.trim();
    try {
      const r = await accApi('/api/my/invites', {
        method: 'POST', body: JSON.stringify({ source_tag: src }),
      });
      const code = (r.invite || {}).code || '';
      toast('已创建 ' + code);
      await renderInvite(view);
      if (code) copy(linkOf(code), '链接已复制');
    } catch (e) { toast('创建失败：' + e.message, true); }
  };

  $$('[data-copy]', view).forEach((b) => {
    b.onclick = () => copy(b.dataset.copy, '邀请码已复制');
  });
  $$('[data-link]', view).forEach((b) => {
    b.onclick = () => copy(linkOf(b.dataset.link), '邀请链接已复制');
  });
  $$('[data-edit]', view).forEach((b) => {
    b.onclick = async () => {
      const v = prompt('来源标签（便于区分渠道，例如"科室群"、"学术会议"）：');
      if (v === null) return;
      try {
        await accApi('/api/my/invites/' + encodeURIComponent(b.dataset.edit), {
          method: 'PATCH', body: JSON.stringify({ source_tag: v.trim() }),
        });
        toast('已更新');
        await renderInvite(view);
      } catch (e) { toast('更新失败：' + e.message, true); }
    };
  });
}

async function renderTickets(view) {
  if (!AccState.meta) {
    try { AccState.meta = await accApi('/api/tickets/meta'); } catch (e) { /* 忽略 */ }
  }
  view.innerHTML = accShell('tickets', `
    <div class="acc-card wide">
      <div class="tk-head">
        <div><h2>工单</h2>
          <p class="adm-hint">3 天内处理。已解决但没回复的，可以点进去追问。</p></div>
        <button class="btn primary" id="tk-new">+ 新建工单</button>
      </div>
      <div id="tk-list"><div class="tk-empty">读取中…</div></div>
    </div>
    <div id="tk-drawer"></div>`);
  $('#tk-new').onclick = openNewTicket;
  await loadTickets();
  // 从账号中心「提交工单」快捷入口进来（#/my/tickets?new=1）时直接打开新建表单
  if (/[?&]new=1\b/.test(location.hash)) openNewTicket();
}

/* ---------------- 发票 ----------------
 * 用户能看到的是「哪张订单、开了没、发票号是多少」。
 * 申请入口挂在**已付款订单**上，而不是一个独立的空表单——
 * 让用户自己填订单号，输错一位就开不出票，是纯粹的麻烦。
 */
async function renderInvoices(view) {
  view.innerHTML = accShell('invoices', '<div class="acc-card"><h2>发票</h2>'
    + '<p class="adm-hint">读取中…</p></div>');
  let inv = [], orders = [];
  try {
    const [a, b] = await Promise.all([
      accApi('/api/invoices'),
      accApi('/api/billing/me/summary').catch(() => ({ orders: [] })),
    ]);
    inv = a.invoices || [];
    orders = (b.orders || []).filter((o) => o.status === 'paid');
  } catch (e) {
    view.innerHTML = accShell('invoices', `<div class="acc-card"><h2>发票</h2>
      <p class="adm-hint err">读取失败：${esc(e.message)}</p></div>`);
    return;
  }
  const applied = new Set(inv.map((x) => x.order_id));
  const openable = orders.filter((o) => !applied.has(o.id));

  const rows = inv.map((x) => `
    <div class="adm-li">
      <div><b>${esc(x.title)}</b>
        <small>${esc(x.order_no)} · ¥${Number(x.amount).toFixed(2)} · ${esc(x.kind_text)}
          · ${fmtT(x.created_at)}</small></div>
      <div class="adm-li-r">
        <span class="adm-badge ${x.status === 'issued' ? 'ok' : (x.status === 'pending' ? 'warn' : 'err')}">
          ${esc(x.status_text)}</span>
        ${x.invoice_no ? `<b class="mono">${esc(x.invoice_no)}</b>` : ''}
        ${x.reject_reason ? `<small class="err">${esc(x.reject_reason)}</small>` : ''}
      </div>
    </div>`).join('') || '<div class="tk-empty">还没有开票申请</div>';

  view.innerHTML = accShell('invoices', `
    <div class="acc-card">
      <h2>发票</h2>
      <p class="adm-hint">对已支付的订单申请开票。管理员线下开票后，这里会显示发票号。</p>

      ${openable.length ? `
      <h3 class="inv-h" style="margin-top:16px">可开票订单</h3>
      <div class="adm-form">
        <select id="iv-order">
          ${openable.map((o) => `<option value="${o.id}">${esc(o.order_no)} · ¥${Number(o.amount).toFixed(2)} · ${esc(o.plan_code)}</option>`).join('')}
        </select>
        <button class="btn primary" id="iv-open">申请开票</button>
      </div>` : '<p class="adm-hint" style="margin-top:14px">当前没有可开票的已付款订单。</p>'}

      <h3 class="inv-h" style="margin-top:22px">我的申请</h3>
      <div class="inv-list">${rows}</div>
    </div>
    <div id="iv-drawer"></div>`);

  const btn = $('#iv-open');
  if (btn) btn.onclick = () => openInvoiceForm(Number($('#iv-order').value), openable, view);
}

function openInvoiceForm(orderId, orders, view) {
  const o = orders.find((x) => x.id === orderId);
  if (!o) return;
  const g = $('#iv-drawer');
  g.innerHTML = `
    <div class="tk-mask" id="iv-mask"></div>
    <div class="tk-card nt">
      <header><div><h3>申请开票</h3>
        <p class="tk-sub">订单 ${esc(o.order_no)} · ¥${Number(o.amount).toFixed(2)}</p></div>
        <button class="adm-x" id="iv-x">×</button></header>
      <div class="nt-field"><label>发票类型</label>
        <select id="iv-kind">
          <option value="normal">增值税普通发票</option>
          <option value="special">增值税专用发票</option>
        </select></div>
      <div class="nt-field"><label>发票抬头</label>
        <input id="iv-title" placeholder="个人姓名或单位全称"></div>
      <div class="nt-field"><label>纳税人识别号</label>
        <input id="iv-tax" placeholder="单位开票必填；个人可留空"></div>
      <div class="nt-field"><label>接收邮箱</label>
        <input id="iv-email" placeholder="电子发票发送到此邮箱"></div>
      <div class="nt-field"><label>备注</label>
        <input id="iv-remark" placeholder="选填"></div>
      <div class="nt-bar"><span class="adm-hint" style="margin:0">提交后 3 个工作日内处理</span>
        <div class="nt-bar-r"><button class="btn ghost" id="iv-cancel">取消</button>
          <button class="btn primary" id="iv-submit">提交申请</button></div></div>
    </div>`;
  const close = () => { g.innerHTML = ''; };
  $('#iv-x').onclick = close; $('#iv-mask').onclick = close; $('#iv-cancel').onclick = close;
  $('#iv-kind').onchange = (e) => {
    $('#iv-tax').placeholder = e.target.value === 'special'
      ? '专票必填' : '单位开票必填；个人可留空';
  };
  $('#iv-submit').onclick = async () => {
    const title = $('#iv-title').value.trim();
    if (!title) { toast('请填写发票抬头', true); return; }
    try {
      await accApi('/api/invoices', {
        method: 'POST',
        body: JSON.stringify({
          order_id: orderId, title,
          tax_no: $('#iv-tax').value.trim(),
          email: $('#iv-email').value.trim(),
          kind: $('#iv-kind').value,
          remark: $('#iv-remark').value.trim(),
        }),
      });
      toast('已提交开票申请');
      close();
      await renderInvoices(view);
    } catch (e) { toast('提交失败：' + e.message, true); }
  };
}

/* ---------------- 工单附件 ----------------
 * 前端只做两件事：尺寸预检、展示状态。后缀与内容校验以服务端为准
 * （前端能改，按前端判断等于没判断）。
 */
const Attach = {
  _items: [],
  MAX: 20 * 1024 * 1024,
  MAXN: 10,
  clear() { this._items = []; },
  list() { return this._items; },
  remove(i) { this._items.splice(i, 1); },
  add(f) { this._items.push({ file: f, name: f.name, size: f.size, state: 'new' }); },
  validate(f) {
    if (f.size > this.MAX) return `「${f.name}」超过 20 MB`;
    if (!f.size) return `「${f.name}」是空文件`;
    if (this._items.length >= this.MAXN) return `最多 ${this.MAXN} 个附件`;
    if (this._items.some((x) => x.name === f.name && x.size === f.size)) {
      return `「${f.name}」已经加过了`;
    }
    return '';
  },
};

function fmtSize(n) {
  if (n < 1024) return n + ' B';
  if (n < 1024 * 1024) return (n / 1024).toFixed(0) + ' KB';
  return (n / 1024 / 1024).toFixed(1) + ' MB';
}

/** 用工单 id 逐个上传已选文件。返回 {ok, fail} 计数，供提交后给用户反馈。 */
async function uploadAttachments(ticketId) {
  const items = Attach.list().filter((x) => x.state !== 'ok');
  let ok = 0, fail = 0;
  for (const item of items) {
    item.state = 'up';
    const fd = new FormData();
    fd.append('file', item.file, item.name);
    try {
      const res = await fetch(`/api/tickets/${ticketId}/attachments`, {
        method: 'POST', body: fd, credentials: 'same-origin',
      });
      const d = await res.json().catch(() => ({}));
      if (!res.ok || d.ok === false) throw new Error(d.detail || '上传失败');
      item.state = 'ok'; ok++;
    } catch (e) {
      item.state = 'fail';
      item.err = e.message;
      fail++;
    }
  }
  return { ok, fail };
}
