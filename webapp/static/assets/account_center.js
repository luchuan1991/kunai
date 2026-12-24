/* 账号概览、分区导航与资料设置。 */
'use strict';

const ACC_NAV = [
  ['general', '#/my', '概览', 'overview'],
  ['tickets', '#/my/tickets', '我的工单', 'chat'],
  ['invite', '#/my/invite', '邀请同事', 'account'],
  ['invoices', '#/my/invoices', '发票', 'papers'],
  ['profile', '#/my/profile', '资料与安全', 'admin'],
];

function accIcon(name, size) {
  return window.KWF ? KWF.icon(name, size || 18) : '';
}

function accAvatar(u, size) {
  const s = size || 44;
  const letter = esc((u.nickname || '?').slice(0, 1));
  return '<span class="acx-av" style="width:' + s + 'px;height:' + s + 'px">'
    + (u.avatar ? '<img src="' + esc(u.avatar) + '" alt="" onerror="this.remove()">' : '')
    + '<i>' + letter + '</i></span>';
}

function accShell(active, inner) {
  const u = AccState.me || {};
  return `<div class="acx">
    <div class="desk-nav">
      <nav class="acx-nav" aria-label="账号与工单">
        ${ACC_NAV.map(([key, href, name, icon]) => `
          <a class="acx-link${key === active ? ' on' : ''}" href="${href}"
            ${key === active ? 'aria-current="page"' : ''}>${accIcon(icon, 17)}${name}</a>`).join('')}
      </nav>
      ${u.role === 'admin' ? `<a class="desk-more" href="#/admin">管理后台 ${ic('arrowUpRight', 15)}</a>` : ''}
    </div>
    <div class="acc-body acx-body">${inner}</div>
  </div>`;
}

async function renderGeneral(view) {
  const u = AccState.me;
  view.innerHTML = accShell('general', '<div class="tk-empty">读取中…</div>');
  const host = view.querySelector('.acx-body');
  const [mb, result] = await Promise.all([
    accApi('/api/membership/me').catch(() => null),
    accApi('/api/tickets').catch(() => null),
  ]);
  if (!host.isConnected) return;
  const b = mb?.balance;
  const tickets = result?.tickets || [];
  const waiting = tickets.filter(t => ['open', 'in_progress'].includes(t.status)).length;
  const unread = tickets.filter(t => t.unread_user).length;
  const day = ts => new Date(ts * 1000).toLocaleDateString('zh-CN');
  const n = x => Number(x || 0).toLocaleString('zh-CN');
  const recent = tickets.slice().sort((a, b) => Number(!!b.unread_user) - Number(!!a.unread_user)
    || b.updated_at - a.updated_at).slice(0, 5);
  const member = b?.card_days_left > 0;
  const identity = u.phone_tail ? '手机尾号 ' + u.phone_tail : u.email || (u.wechat_bound ? '微信登录' : '');
  const services = [
    ['gear', '连接大模型', mb?.own_key ? '已使用自己的模型 Key' : '配置模型和 Key', ''],
    ['papers', '申请发票', '已付款订单与开票进度', '#/my/invoices'],
    ['account', '邀请同事', '邀请码与奖励记录', '#/my/invite'],
  ];
  host.innerHTML = `
    <div class="acx-identity">
      ${accAvatar(u, 50)}
      <div><h2>${esc(u.nickname || '用户')}${u.role === 'admin' && u.nickname !== '管理员' ? '<small>管理员</small>' : ''}</h2>
        <a href="#/my/profile">${esc(identity || '资料与安全')} ${ic('chevron', 13)}</a></div>
      <a class="btn primary" href="#/my/tickets?new=1">＋ 新建工单</a>
    </div>
    <div class="acx-balance">
      ${b ? `<div><span>会员额度</span><b>${n(b.member)}</b>
          <small>${b.member_period_end ? '本期至 ' + day(b.member_period_end) : '暂无生效额度'}</small></div>
        <div><span>可用积分</span><b>${n(b.points)}</b>
          <small>${b.trial ? '含体验积分 ' + n(b.trial) + (b.trial_until ? '，至 ' + day(b.trial_until) : '') : '永久有效'}</small></div>
        <div><span>会员状态</span><b>${member ? '剩 ' + n(b.card_days_left) + ' 天' : '未开通'}</b>
          <small>${member && b.card_until ? day(b.card_until) + ' 到期' : '开通或续费请联系支持'}</small></div>`
        : '<div class="acx-error">暂时无法读取会员余额</div>'}
      <a href="#/my/tickets?filter=active"><span>进行中工单 ${ic('arrowUpRight', 14)}</span>
        <b>${result ? waiting : '—'}</b><small>${result ? '待处理和处理中' : '读取失败'}</small></a>
    </div>
    ${b?.total != null && b.total <= 0 && !mb.own_key
      ? '<p class="acx-warn">额度和积分已用完。<button type="button" class="btn sm primary" id="acx-buy-points">单独购买积分</button> 或连接自己的模型继续使用智能体。</p>' : ''}
    <div class="acx-columns">
      <section>
        <div class="desk-heading"><h2>最近工单</h2>
          ${unread ? `<a class="acx-unread" href="#/my/tickets?filter=unread">${unread} 条新回复</a>` : ''}
          <a class="desk-more" href="#/my/tickets">查看全部 ${ic('chevron', 14)}</a>
        </div>
        ${recent.map(ticketRow).join('') || `<div class="desk-empty">${accIcon('chat', 30)}
          <b>${result ? '暂无工单' : '工单读取失败'}</b>
          ${result ? '有使用问题或账单疑问？提交工单后将在 3 天内收到回复。' : '<a href="#/my/tickets">重新读取</a>'}</div>`}
      </section>
      <section class="acx-services">
        <div class="desk-heading"><h2>常用服务</h2></div>
        ${services.map(([icon, name, desc, href]) => `
          <${href ? 'a href="' + href + '"' : 'button id="acx-model"'} class="acx-service">
            <span class="desk-symbol">${accIcon(icon, 19)}</span><span><b>${name}</b><small>${desc}</small></span>
            ${ic('chevron', 15)}</${href ? 'a' : 'button'}>`).join('')}
        <p class="acx-help">支持微信 <b>tcmenglish</b></p>
      </section>
    </div>`;
  $('#acx-model').onclick = () => {
    if (window.KunaiLLM?.open) KunaiLLM.open();
    else if (window.chatShowConfig) window.chatShowConfig();
    else toast('模型设置暂时无法打开', true);
  };
  const buyPoints = $('#acx-buy-points');
  if (buyPoints) buyPoints.onclick = () => {
    if (typeof window.openPurchase === 'function') window.openPurchase('', null, { focus: 'points' });
    else toast('在线支付暂不可用，请联系管理员', true);
  };
}

function renderProfile(view) {
  const u = AccState.me || {};
  const result = parseHash().query.get('wechat');
  if (result) {
    const messages = {
      bound: '已绑定微信，下次可直接扫码登录。',
      conflict: '该微信或账号已有绑定。请使用原登录方式，或联系管理员。',
      cancelled: '已取消微信绑定。',
      expired: '绑定已过期，请重新发起。',
    };
    toast(Object.hasOwn(messages, result) ? messages[result] : '微信绑定失败，请重新扫码。', result !== 'bound');
    history.replaceState(null, '', '/#/my/profile');
  }
  const wechat = u.wechat_bound
    ? '<div class="acx-kv"><span>微信</span><b>已绑定</b></div>'
    : '<form class="acx-kv" method="post" action="/api/account/wechat/start?bind=true">'
      + '<span>微信登录</span><button class="btn sm ghost" type="submit">扫码绑定当前账号</button></form>';
  view.innerHTML = accShell('profile', ''
    + '<div class="acc-card acx-card"><h2>资料</h2>'
    + '<div class="acx-kv"><span>头像</span><b>' + accAvatar(u, 36)
    + '<button type="button" class="btn sm ghost" id="acx-av">更换头像</button></b></div>'
    + '<div class="acx-kv"><span>昵称</span><b>' + esc(u.nickname || '')
    + ' <button type="button" class="btn sm ghost" id="acx-nick-edit">修改</button></b></div>'
    + '<div class="acx-form" id="acx-nick-form" hidden>'
    + '<input id="acx-nick-in" maxlength="40" placeholder="新昵称" value="' + esc(u.nickname || '') + '">'
    + '<button class="btn sm primary" id="acx-nick-save">保存昵称</button>'
    + '<button class="btn sm ghost" id="acx-nick-cancel">取消</button></div>'
    + '<div class="acx-kv"><span>手机</span><b>' + (u.phone_tail ? '尾号 ' + esc(u.phone_tail) : '未绑定')
    + ' <button type="button" class="btn sm ghost" id="acx-phone-edit">' + (u.phone_tail ? '更换手机号' : '绑定手机号') + '</button></b></div>'
    + '<div class="acx-form" id="acx-phone-form" hidden>'
    + '<input id="acx-phone-in" type="tel" inputmode="tel" placeholder="新手机号">'
    + '<input id="acx-phone-pw" type="password" placeholder="当前密码（验证身份）" autocomplete="current-password">'
    + '<button class="btn sm primary" id="acx-phone-save">确认更换</button>'
    + '<button class="btn sm ghost" id="acx-phone-cancel">取消</button></div>'
    + '<p class="adm-hint" id="acx-phone-tip" hidden>更换手机号只更新登录手机号，原账号的积分、会员、课题组成员身份和任务记录全部延续。</p>'
    + '<div class="acx-kv"><span>邮箱</span><b>' + esc(u.email || '未绑定')
    + ' <button type="button" class="btn sm ghost" id="acx-email-edit">' + (u.email ? '更换邮箱' : '绑定邮箱') + '</button></b></div>'
    + '<div class="acx-form" id="acx-email-form" hidden>'
    + '<input id="acx-email-in" type="email" placeholder="邮箱地址">'
    + '<input id="acx-email-pw" type="password" placeholder="当前密码（验证身份）" autocomplete="current-password">'
    + '<button class="btn sm primary" id="acx-email-save">确认绑定</button>'
    + '<button class="btn sm ghost" id="acx-email-cancel">取消</button></div>'
    + (u.wechat_available || u.wechat_bound ? wechat : '')
    + '<div class="acx-kv"><span>注册时间</span><b>' + fmtT(u.created_at) + '</b></div></div>'
    + (u.phone_tail || u.email ? '<div class="acc-card acx-card"><h2>修改密码</h2>'
    + '<div class="acx-form"><input id="acx-pw-old" type="password" placeholder="当前密码" autocomplete="current-password">'
    + '<input id="acx-pw-new" type="password" placeholder="新密码，至少 8 位" autocomplete="new-password">'
    + '<button class="btn primary" id="acx-pw-go">修改密码</button></div>'
    + '<p class="adm-hint">可在门户通过邮箱找回密码。仅有手机号时请联系管理员微信 tcmenglish。</p></div>' : '')
    + '<div class="acc-card acx-card"><h2>登录设备</h2>'
    + '<div class="acx-form"><button class="btn ghost" id="acx-out">退出登录</button>'
    + '<button class="btn ghost" id="acx-out-all">退出所有设备</button></div></div>');

  const $q = (id) => view.querySelector('#' + id);
  $q('acx-av').onclick = () => { if (window.sOpenAccount) window.sOpenAccount(); };
  const refreshMe = async () => {
    try {
      const me = await accApi('/api/account/me');
      if (me && me.user) AccState.me = me.user;
    } catch (e) { /* 保持原显示 */ }
  };
  $q('acx-nick-edit').onclick = () => { $q('acx-nick-form').hidden = false; $q('acx-nick-in').focus(); };
  $q('acx-nick-cancel').onclick = () => { $q('acx-nick-form').hidden = true; };
  $q('acx-nick-save').onclick = async () => {
    const nickname = $q('acx-nick-in').value.trim();
    if (!nickname) { toast('昵称不能为空', true); return; }
    try {
      await accApi('/api/account/profile/nickname', { method: 'POST', body: JSON.stringify({ nickname }) });
      await refreshMe();
      toast('昵称已修改');
      renderProfile(view);
    } catch (e) { toast(e.message, true); }
  };
  $q('acx-phone-edit').onclick = () => {
    $q('acx-phone-form').hidden = false; $q('acx-phone-tip').hidden = false; $q('acx-phone-in').focus();
  };
  $q('acx-phone-cancel').onclick = () => { $q('acx-phone-form').hidden = true; $q('acx-phone-tip').hidden = true; };
  $q('acx-phone-save').onclick = async () => {
    const phone = $q('acx-phone-in').value.trim();
    const password = $q('acx-phone-pw').value;
    if (!phone) { toast('请填写新手机号', true); return; }
    if (!password) { toast('请输入当前密码以验证身份', true); return; }
    try {
      await accApi('/api/account/profile/phone', { method: 'POST', body: JSON.stringify({ phone, password }) });
      await refreshMe();
      toast('手机号已更换，账号权益不变');
      renderProfile(view);
    } catch (e) { toast(e.message, true); }
  };
  $q('acx-email-edit').onclick = () => { $q('acx-email-form').hidden = false; $q('acx-email-in').focus(); };
  $q('acx-email-cancel').onclick = () => { $q('acx-email-form').hidden = true; };
  $q('acx-email-save').onclick = async () => {
    const email = $q('acx-email-in').value.trim();
    const password = $q('acx-email-pw').value;
    if (!email) { toast('请填写邮箱', true); return; }
    if (!password) { toast('请输入当前密码以验证身份', true); return; }
    try {
      await accApi('/api/account/profile/email', { method: 'POST', body: JSON.stringify({ email, password }) });
      await refreshMe();
      toast('邮箱已绑定');
      renderProfile(view);
    } catch (e) { toast(e.message, true); }
  };
  if ($q('acx-pw-go')) $q('acx-pw-go').onclick = async () => {
    const oldp = $q('acx-pw-old').value;
    const newp = $q('acx-pw-new').value;
    if (newp.length < 8) { toast('新密码至少 8 位', true); return; }
    try {
      await accApi('/api/account/password', { method: 'POST', body: JSON.stringify({ old: oldp, new: newp }) });
      toast('密码已修改');
      $q('acx-pw-old').value = ''; $q('acx-pw-new').value = '';
    } catch (e) { toast(e.message, true); }
  };
  $q('acx-out').onclick = async () => {
    await fetch('/api/account/logout', { method: 'POST', credentials: 'same-origin' });
    location.href = '/portal.html';
  };
  $q('acx-out-all').onclick = async () => {
    if (!confirm('退出所有设备上的登录？')) return;
    try { await accApi('/api/account/logout-all', { method: 'POST' }); location.href = '/portal.html'; }
    catch (e) { toast(e.message, true); }
  };
}
