/* 账号与工单（#/my）新版外壳：左侧身份卡 + 分区导航，右侧内容。
 *
 * 替换 pages_account.js 里的 accShell / renderGeneral / renderProfile（同名顶层函数，后加载的生效）。
 * 工单、邀请、发票三个分区的内容沿用原实现，只是放进新外壳。
 *
 * 分区顺序按用户的实际动线：概览（额度够不够、有没有待回复工单）→ 工单 → 邀请 → 发票 → 资料与安全。
 * 原「通用」页的按钮指向 #/account/tickets，那个地址会打开工作台的账户弹窗而不是工单页，这里改正为 #/my/*。
 */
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
  const logged = !!u.id;
  const role = u.role === 'admin' && u.nickname !== '管理员' ? '<span class="acx-chip">管理员</span>' : '';
  return '<div class="acx">'
    + '<aside class="acx-side">'
    + (logged ? '<div class="acx-me">' + accAvatar(u, 44)
      + '<div><b>' + esc(u.nickname || '') + '</b>' + role
      + '<small>' + (u.phone_tail ? '手机尾号 ' + esc(u.phone_tail) : esc(u.email || (u.wechat_bound ? '微信扫码' : ''))) + '</small></div></div>' : '')
    + '<nav class="acx-nav" aria-label="账号与工单">'
    + ACC_NAV.map(([k, href, name, ico]) => '<a class="acx-link' + (k === active ? ' on' : '') + '" href="' + href + '"'
      + (k === active ? ' aria-current="page"' : '') + '>'
      + '<span class="acx-ico">' + accIcon(ico, 18) + '</span>' + name + '</a>').join('')
    + (u.role === 'admin' ? '<a class="acx-link acx-admin" href="#/admin"><span class="acx-ico">'
      + accIcon('admin', 18) + '</span>管理后台</a>' : '')
    + '</nav>'
    + '<p class="acx-help">遇到问题先提工单；急事加微信 <b>tcmenglish</b>。</p>'
    + '</aside>'
    + '<div class="acc-body acx-body">' + inner + '</div></div>';
}

async function renderGeneral(view) {
  const u = AccState.me || {};
  view.innerHTML = accShell('general', '<div class="acc-card"><p class="adm-hint">读取中…</p></div>');
  const [mb, tk] = await Promise.all([
    accApi('/api/membership/me').catch(() => null),
    accApi('/api/tickets').catch(() => null),
  ]);
  const b = (mb && mb.balance) || {};
  const tickets = (tk && tk.tickets) || [];
  const waiting = tickets.filter((t) => t.status === 'open' || t.status === 'in_progress');
  const unread = tickets.filter((t) => t.unread_user).length;
  const day = (ts) => (ts ? new Date(ts * 1000).toLocaleDateString('zh-CN') : '');
  const n = (x) => Number(x || 0).toLocaleString('zh-CN');
  const tiles = [
    ['会员额度', n(b.member), b.member_period_end ? '本期至 ' + day(b.member_period_end) : '未开通会员'],
    ['积分', n(b.points), b.trial ? '含体验积分 ' + b.trial + '，至 ' + day(b.trial_until) : '永久有效'],
    ['会员到期', b.card_until ? day(b.card_until) : '—', b.card_days_left ? '剩 ' + b.card_days_left + ' 天' : '续费加微信 tcmenglish'],
    ['进行中的工单', waiting.length, unread ? unread + ' 条有新回复' : '没有新回复'],
  ];
  const steps = [
    ['chat', '提交工单', '#/my/tickets?new=1', '使用问题、功能建议、账单申诉'],
    ['gear', '连接大模型', 'llm', '用自己的 Key，智能体任务不扣额度'],
    ['account', '邀请同事', '#/my/invite', '好友首次付费后双方各得 1,500 积分'],
    ['papers', '申请发票', '#/my/invoices', '付款后可申请开票'],
  ];
  const recent = tickets.slice(0, 4).map((t) => '<a class="acx-tk" href="#/my/tickets" data-tk="' + t.id + '">'
    + '<span class="adm-badge ' + (TICKET_STATUS_CLS[t.status] || 'g') + '">' + esc(t.status_text) + '</span>'
    + '<b>' + esc(t.title) + '</b>' + (t.unread_user ? '<i class="tk-dot"></i>' : '')
    + '<small>' + agoT(t.updated_at) + '</small></a>').join('')
    || '<div class="tk-empty">还没有工单。遇到问题点上面的「提交工单」，3 天内回复。</div>';

  view.innerHTML = accShell('general', ''
    + '<section class="acx-hero">' + accAvatar(u, 56)
    + '<div><h2>' + esc(u.nickname || '') + '</h2><p>'
    + (b.card_days_left > 0 ? '会员 · 剩 ' + b.card_days_left + ' 天' : '未开通会员')
    + (mb && mb.own_key ? ' · 已用自己的模型 Key，智能体任务不扣额度' : '') + '</p></div></section>'
    + '<div class="acx-tiles">' + tiles.map(([k, v, s]) => '<div class="acx-tile"><span>' + k + '</span><b>' + v
      + '</b><small>' + esc(s) + '</small></div>').join('') + '</div>'
    + ((b.total != null && b.total <= 0) ? '<p class="acx-warn">额度和积分都已用完，智能体任务暂停；手工作图、做表不受影响。'
      + '充值请加微信 <b>tcmenglish</b>。</p>' : '')
    + '<h3 class="acx-h">常用操作</h3>'
    + '<div class="acx-steps">' + steps.map(([ic, name, go, d]) => '<button type="button" class="acx-step" data-go="'
      + go + '"><span class="acx-step-ic">' + accIcon(ic, 20) + '</span><span><b>' + name + '</b><small>' + d
      + '</small></span></button>').join('') + '</div>'
    + '<h3 class="acx-h">最近工单 <a href="#/my/tickets">全部</a></h3>'
    + '<div class="acx-tks">' + recent + '</div>');

  view.querySelectorAll('[data-go]').forEach((el) => {
    el.onclick = () => {
      const go = el.dataset.go;
      if (go === 'llm') {
        if (window.KunaiLLM && KunaiLLM.open) KunaiLLM.open();
        else if (typeof window.chatShowConfig === 'function') window.chatShowConfig();
        return;
      }
      location.hash = go;
    };
  });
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
    + '<div class="acx-kv"><span>昵称</span><b>' + esc(u.nickname || '') + '</b></div>'
    + '<div class="acx-kv"><span>手机</span><b>' + (u.phone_tail ? '尾号 ' + esc(u.phone_tail) : '未绑定') + '</b></div>'
    + '<div class="acx-kv"><span>邮箱</span><b>' + esc(u.email || '未绑定') + '</b></div>'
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
