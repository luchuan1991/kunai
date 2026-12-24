/* 侧栏头像和科研工作台共用的账户弹窗。 */
(function () {
  'use strict';

  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const num = (n) => Number(n || 0).toLocaleString('zh-CN');
  const day = (ts) => (ts ? new Date(ts * 1000).toLocaleDateString('zh-CN') : '');
  const icon = (n, s) => (window.KWF ? KWF.icon(n, s || 18) : '');
  const say = (m, bad) => (window.toast ? window.toast(m, bad) : alert(m));
  const get = async (url) => {
    const r = await fetch(url, { credentials: 'same-origin' });
    if (!r.ok) throw new Error('请求失败（' + r.status + '）');
    return r.json();
  };
  const post = async (url, body) => {
    const r = await fetch(url, {
      method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}),
    });
    let d = {};
    try { d = await r.json(); } catch (e) { /* 非 JSON */ }
    if (!r.ok) throw new Error((d && d.detail) || ('请求失败（' + r.status + '）'));
    return d;
  };

  const TABS = [['ledger', '积分流水'], ['quota', '额度明细'], ['invite', '邀请同事'], ['profile', '资料与安全']];
  const KIND = { member: '会员额度', compute: '积分', gpu: 'GPU 额度（¥2/小时折算）', model: '大模型调用' };

  async function fetchAll() {
    const [sum, mb, acc] = await Promise.all([
      get('/api/billing/me/summary').catch(() => null),
      get('/api/membership/me').catch(() => null),
      get('/api/account/me').catch(() => null),
    ]);
    return { sum, mb, acc };
  }

  function head(u, b) {
    const admin = u.role === 'admin';
    const name = u.nickname || '用户' + u.id;
    const member = b?.card_days_left > 0;
    return `<header class="ap-id">
      <button type="button" class="ap-av" id="ap-av" title="更换头像" aria-label="更换头像"
        aria-expanded="false" aria-controls="ap-pick">
        ${u.avatar ? `<img src="${esc(u.avatar)}" alt="">` : esc(Array.from(name)[0])}
        <span class="ap-av-edit" aria-hidden="true">更换</span>
      </button>
      <div class="ap-id-t">
        <div class="ap-name"><b>${esc(name)}</b>
          ${admin && name !== '管理员' ? '<span class="ap-chip role">管理员</span>' : ''}
          ${b ? `<span class="ap-chip ${member ? 'ok' : ''}">${member ? '会员剩 ' + num(b.card_days_left) + ' 天' : '未开通会员'}</span>` : ''}
        </div>
        <small>${[loginLabel(u), member && b.card_until && day(b.card_until) + ' 到期'].filter(Boolean).join(' · ')}</small>
      </div>
      <div class="ap-head-actions">
        <a class="ap-admin" href="/portal.html">返回门户</a>
        <button type="button" class="ap-admin" id="ap-head-logout">退出登录</button>
        ${admin ? `<button class="ap-admin" data-go="#/admin">管理后台 ${ic('arrowUpRight', 15)}</button>` : ''}
      </div>
    </header>`;
  }

  function balances(b, ent, ownKey) {
    const pointsInfo = b?.trial ? '含体验积分 ' + num(b.trial) + (b.trial_until ? '，至 ' + day(b.trial_until) : '') : '永久有效';
    const memberInfo = b?.member_period_end ? '本期至 ' + day(b.member_period_end) : '暂无生效额度';
    const gpuInfo = ent?.gpu_until ? '至 ' + day(ent.gpu_until) : ent?.gpu_hours ? '按 ¥2/小时折算' : '未分配';
    const stats = [
      ['points', 'layers', '可用积分', b ? num(b.points) : '—', b ? pointsInfo : '读取失败'],
      ['member', 'admin', '会员额度', b ? num(b.member) : '—', b ? memberInfo : '读取失败'],
      ['gpu', 'cpu', 'GPU 额度', ent ? num(ent.gpu_hours) : '—', ent ? gpuInfo : '读取失败'],
    ];
    return `<div class="ap-balances" role="group" aria-label="账户余额">
      ${stats.map(([key, symbol, label, value, detail]) => `
        <button type="button" data-balance="${key}" aria-controls="ap-${key === 'points' ? 'ledger' : 'quota'}">
          <span>${icon(symbol, 18)}${label}${ic('chevron', 15)}</span>
          <b>${value}</b><small>${detail}</small>
        </button>`).join('')}
    </div>${!ownKey && b?.total === 0 ? '<p class="ap-warn">会员额度和积分已用完。<button type="button" class="btn sm primary" data-purchase data-focus="points">单独购买积分</button> 也可以接入自己的模型继续使用智能体。</p>' : ''}`;
  }

  function shortcuts(b, ownKey) {
    const contact = b?.admin_wechat || 'tcmenglish';
    const items = [
      ['gear', '模型接入', 'model', ownKey ? '已使用自己的 Key' : '配置 API Key'],
      ['chat', '我的工单', '#/my/tickets', '提交和跟进问题'],
      ['papers', '发票管理', '#/my/invoices', '申请开票、查看进度'],
    ];
    return `<nav class="ap-services" aria-label="常用服务">
      ${items.map(([symbol, label, route, desc]) => `
        <button class="ap-service" data-go="${route}">
          <span class="ap-symbol">${icon(symbol, 20)}</span>
          <span><b>${label}</b><small>${desc}</small></span>
        </button>`).join('')}
      <button class="ap-service" data-purchase title="开通会员或充值积分（微信扫码支付）">
        <span class="ap-symbol">${icon('market', 20)}</span>
        <span><b>在线开通 / 充值</b><small>微信扫码支付，自动到账</small></span>
      </button>
      <button class="ap-service ap-contact" data-copy="${esc(contact)}" title="复制管理员微信号"
        aria-label="开卡与充值，复制管理员微信号 ${esc(contact)}">
        <span class="ap-symbol">${icon('market', 20)}</span>
        <span class="ap-contact-text"><b>开卡与充值</b><small>微信 ${esc(contact)}</small>
          <span class="ap-copy-label">复制</span></span>
      </button>
    </nav>`;
  }

  function paneQuota(sum, b, ownKey, kind = '') {
    const grants = (sum?.grants || []).filter(g => !g.expired && (!kind || g.kind === kind));
    const rule = ownKey ? '使用自己的模型 Key，智能体任务不扣平台额度。'
      : '智能体任务先扣会员额度，再扣积分。手工作图、做表免费。';
    const filter = kind ? `<div class="ap-filter"><b>${kind === 'member' ? '会员额度' : 'GPU 额度'}</b>
      <button class="btn sm" id="ap-all-grants">查看全部额度</button></div>` : '';
    return `${filter}${kind === 'gpu' ? '' : `<p class="ap-rule">${rule}</p>`}
      ${kind !== 'gpu' && b?.member_upcoming ? `<p class="ap-rule">待生效会员额度 ${num(b.member_upcoming)}</p>` : ''}
      ${grants.map(g => `<div class="ap-entry">
        <div><b>${esc(KIND[g.kind] || g.kind)}${g.pending ? ' · 待生效' : ''}</b>
          <small>${esc(g.note)}</small><small>${day(g.starts_at)} 至 ${day(g.expires_at) || '永久'}</small></div>
        <div><b>${num(g.remaining)} / ${num(g.amount)}</b><small>剩余 / 总量</small></div>
      </div>`).join('') || empty(sum ? '暂无生效或待生效的额度' : '额度明细读取失败')}`;
  }

  function empty(message) {
    return `<div class="ap-empty">${message}</div>`;
  }

  function paneLedger(ledger) {
    if (!ledger) return empty('积分流水读取失败');
    if (!ledger.length) return empty('暂无积分变动');
    return `<table class="ap-ledger" aria-label="积分流水">
      <thead><tr><th>变动说明</th><th>变动积分</th><th>变动后余额</th></tr></thead>
      <tbody>${ledger.slice(0, 20).map(item => `<tr>
        <td>${esc(item.note || item.kind || '积分变动')}
          <small>${new Date(item.created_at * 1000).toLocaleString('zh-CN')}</small></td>
        <td class="${item.delta > 0 ? 'up' : item.delta < 0 ? 'down' : ''}">${item.delta > 0 ? '+' : ''}${num(item.delta)}</td>
        <td>${num(item.balance_after)}</td>
      </tr>`).join('')}</tbody></table>`;
  }

  function paneInvite(sum) {
    const inv = (sum && sum.invites) || [];
    return '<p class="ap-rule">邀请同事注册，好友首次付费后双方各得 150 积分。</p>'
      + '<div class="ap-row"><input id="ap-inv-tag" maxlength="40" aria-label="来源备注" placeholder="来源备注（可选，如科室或微信群）">'
      + '<button class="btn sm primary" id="ap-inv-new">生成邀请码</button></div>'
      + (inv.length ? '<div class="ap-list">' + inv.map((i) => '<div class="ap-li"><code>' + esc(i.code) + '</code>'
        + '<span>' + (i.used_by ? '已使用' + (i.nickname ? '（' + esc(i.nickname) + '）' : '') : '未使用')
        + (i.note ? ' · ' + esc(i.note) : '') + '</span>'
        + '<button class="btn sm" data-copy="' + esc(location.origin + '/portal.html?invite=' + encodeURIComponent(i.code))
        + '">复制链接</button></div>').join('') + '</div>' : empty(sum ? '还没有邀请码' : '邀请码读取失败'));
  }

  function loginLabel(u) {
    if (u.phone_tail) return '手机尾号 ' + esc(u.phone_tail);
    return esc(u.email || (u.wechat_bound ? '微信扫码' : ''));
  }

  function paneProfile(u) {
    return '<div class="ap-kv"><span>昵称</span><b>' + esc(u.nickname) + '</b></div>'
      + '<div class="ap-kv"><span>登录账号</span><b>' + loginLabel(u) + '</b></div>'
      + (u.wechat_available && !u.wechat_bound
        ? '<form method="post" action="/api/account/wechat/start?bind=true" class="ap-kv"><span>微信登录</span>'
          + '<button class="btn sm ghost" type="submit">扫码绑定当前账号</button></form>'
        : u.wechat_bound ? '<div class="ap-kv"><span>微信</span><b>已绑定</b></div>' : '')
      + '<div class="ap-kv"><span>注册时间</span><b>' + day(u.created_at) + '</b></div>'
      + (u.phone_tail || u.email ? '<h4 class="ap-h">修改密码</h4>'
      + '<div class="ap-row"><input id="ap-pw-old" aria-label="当前密码" type="password" placeholder="当前密码" autocomplete="current-password">'
      + '<input id="ap-pw-new" aria-label="新密码" type="password" placeholder="新密码，至少 8 位" autocomplete="new-password">'
      + '<button class="btn sm primary" id="ap-pw-go">修改密码</button></div>' : '')
      + '<h4 class="ap-h">登录设备</h4>'
      + '<div class="ap-row"><button class="btn sm" id="ap-logout">退出登录</button>'
      + '<button class="btn sm danger" id="ap-logout-all">退出所有设备</button></div>'
      + '<div class="ap-sessions" id="ap-sessions"><p class="ap-rule">正在读取登录设备…</p></div>';
  }

  const when = (ts) => (ts ? new Date(ts * 1000).toLocaleString('zh-CN', { hour12: false }) : '—');

  /* 登录设备列表：IP、设备类型（系统 · 浏览器）、登录与最近活跃时间；可让某台设备下线。 */
  async function loadSessions(host) {
    const box = host.querySelector('#ap-sessions');
    if (!box) return;
    try {
      const d = await get('/api/account/sessions');
      if (!box.isConnected) return;
      const rows = d.sessions || [];
      box.innerHTML = '<p class="ap-rule">同一账号最多同时登录 ' + (d.max || 3)
        + ' 台设备；新设备登录后，最早登录的那台会自动退出。</p>'
        + (rows.length ? rows.map((s) => '<div class="ap-sess' + (s.current ? ' on' : '') + '">'
          + '<div class="ap-sess-t"><b>' + esc(s.label || '未知设备')
          + (s.current ? ' <span class="ap-chip ok">当前设备</span>' : '') + '</b>'
          + '<small>IP ' + esc(s.ip || '未知') + ' · 登录于 ' + esc(when(s.created_at))
          + ' · 最近活跃 ' + esc(when(s.last_seen)) + '</small></div>'
          + (s.current ? '' : '<button class="btn sm" data-kick="' + esc(s.id) + '">退出该设备</button>')
          + '</div>').join('') : '<p class="ap-rule">暂无登录设备记录。</p>');
      box.querySelectorAll('[data-kick]').forEach((b) => {
        b.onclick = async () => {
          if (!confirm('让这台设备退出登录？')) return;
          b.disabled = true;
          try {
            await post('/api/account/sessions/' + encodeURIComponent(b.dataset.kick) + '/revoke');
            say('已退出该设备');
            loadSessions(host);
          } catch (e) { say(e.message, true); b.disabled = false; }
        };
      });
    } catch (e) {
      if (box.isConnected) box.innerHTML = '<p class="ap-rule">登录设备读取失败：' + esc(e.message) + '</p>';
    }
  }
  /* ---------------- 头像选择 ----------------
   * 点顶部头像展开：12 个预设任选、随机换一个、上传自己的图片（≤ 2 MB，服务端裁成正方形）。 */
  async function openPicker(host, u) {
    const box = host.querySelector('#ap-pick');
    if (!box) return;
    const avatar = host.querySelector('#ap-av');
    if (!box.hidden) {
      box.hidden = true;
      avatar.setAttribute('aria-expanded', 'false');
      return;
    }
    let d;
    try { d = await get('/api/avatar/me'); } catch (e) { say('读取头像失败：' + e.message, true); return; }
    const cur = (d.avatar && d.avatar.id) || '';
    box.innerHTML = '<div class="ap-pick-h"><b>选择头像</b>'
      + '<span><button type="button" class="btn sm ghost" id="ap-av-rand">随机换一个</button>'
      + '<label class="btn sm primary ap-up">上传图片<input type="file" id="ap-av-file" '
      + 'accept="image/png,image/jpeg,image/webp,image/gif" hidden></label></span></div>'
      + '<div class="ap-pick-g">' + (d.presets || []).map((p) => '<button type="button" class="ap-pick-i'
        + (p.id === cur ? ' on' : '') + '" data-av="' + esc(p.id) + '" title="' + esc(p.name) + '"'
        + ' aria-pressed="' + (p.id === cur) + '"><img src="' + esc(p.url) + '" alt="' + esc(p.name) + '">'
        + '<small>' + esc(p.name) + '</small></button>').join('') + '</div>'
      + '<p class="ap-pick-tip">上传支持 PNG、JPG、WebP、GIF，不超过 2 MB，会自动裁成正方形。</p>';
    if (!box.isConnected) return;
    box.hidden = false;
    avatar.setAttribute('aria-expanded', 'true');
    host.querySelector('.ap-scroll').scrollTop = 0;
    const done = (a, msg) => {
      say(msg);
      u.avatar = a && a.url;
      const av = document.getElementById('nav-avatar');
      if (window.paintNavAvatar) window.paintNavAvatar(av, u.avatar, u.nickname);
      if (!box.isConnected) return;
      avatar.innerHTML = '<img src="' + esc(u.avatar) + '" alt=""><span class="ap-av-edit" aria-hidden="true">更换</span>';
      box.hidden = true;
      avatar.setAttribute('aria-expanded', 'false');
      avatar.focus();
    };
    box.querySelectorAll('[data-av]').forEach((b) => {
      b.onclick = async () => {
        try { const r = await post('/api/avatar/preset', { id: b.dataset.av }); done(r.avatar, '头像已更换'); }
        catch (e) { say(e.message, true); }
      };
    });
    box.querySelector('#ap-av-rand').onclick = async () => {
      try { const r = await post('/api/avatar/random'); done(r.avatar, '已随机换一个头像'); }
      catch (e) { say(e.message, true); }
    };
    box.querySelector('#ap-av-file').onchange = async (e) => {
      const f = e.target.files && e.target.files[0];
      if (!f) return;
      if (f.size > 2 * 1024 * 1024) { say('图片不能超过 2 MB', true); return; }
      const fd = new FormData();
      fd.append('file', f);
      try {
        const r = await fetch('/api/avatar/upload', { method: 'POST', body: fd, credentials: 'same-origin' });
        const j = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(j.detail || ('上传失败（' + r.status + '）'));
        done(j.avatar, '头像已上传');
      } catch (err) { say(err.message, true); }
    };
  }

  /* ---------------- 组装 ---------------- */
  let version = 0;
  let opener;
  function close() {
    version++;
    const dialog = document.getElementById('ap-modal');
    dialog.hidden = true;
    dialog.querySelector('#ap-body').replaceChildren();
    opener?.focus({ preventScroll: true });
  }

  function modal() {
    let d = document.getElementById('ap-modal');
    if (d) return d;
    d = document.createElement('div');
    d.id = 'ap-modal';
    d.className = 'st-modal';
    d.innerHTML = `<div class="st-modal-card ap" role="dialog" aria-modal="true" aria-label="账户与设置">
      <button class="st-modal-x" id="ap-x" aria-label="关闭">×</button>
      <div id="ap-body"></div></div>`;
    document.body.appendChild(d);
    d.querySelector('#ap-x').onclick = close;
    d.onclick = e => { if (e.target === d) close(); };
    d.onkeydown = e => {
      if (e.key === 'Escape') {
        const picker = d.querySelector('#ap-pick');
        if (picker && !picker.hidden) {
          d.querySelector('#ap-av').click();
          d.querySelector('#ap-av').focus();
        } else close();
      }
      if (e.key !== 'Tab') return;
      const controls = [...d.querySelectorAll('a[href],button,input')].filter(el =>
        el.tabIndex >= 0 && !el.disabled && el.getClientRects().length);
      const first = controls[0], last = controls.at(-1);
      if ((e.shiftKey && e.target === first) || (!e.shiftKey && e.target === last)) {
        e.preventDefault();
        (e.shiftKey ? last : first).focus();
      }
    };
    return d;
  }

  async function paint(tab) {
    const host = document.getElementById('ap-body');
    const request = ++version;
    const { sum, mb, acc } = await fetchAll();
    if (request !== version) return;
    const u = acc?.logged_in ? acc.user : !acc && sum?.logged_in ? sum.user : null;
    if (!u) {
      host.innerHTML = acc || sum ? '<div class="ap-guest">请先登录<a class="btn primary" href="/portal.html#login">去登录</a></div>'
        : '<div class="ap-guest">账户读取失败<button class="btn" id="ap-retry">重试</button></div>';
      const retry = host.querySelector('#ap-retry');
      if (retry) retry.onclick = () => paint(tab);
      return;
    }
    const balance = mb?.balance;
    const panes = {
      ledger: paneLedger(acc?.ledger),
      quota: paneQuota(sum, balance, mb?.own_key),
      invite: paneInvite(sum),
      profile: paneProfile(u),
    };
    host.innerHTML = head(u, balance) + `<div class="ap-scroll">
      <div class="ap-pick" id="ap-pick" hidden></div>
      ${balances(balance, sum?.entitlements, mb?.own_key)}
      ${shortcuts(balance, mb?.own_key)}
      <div class="ap-main">
        <div class="ap-tabs" role="tablist" aria-label="账户详情">
          ${TABS.map(([key, label]) => `<button type="button" role="tab" id="ap-tab-${key}"
            aria-controls="ap-${key}" data-k="${key}">${label}</button>`).join('')}
        </div>
        ${TABS.map(([key]) => `<div id="ap-${key}" role="tabpanel" aria-labelledby="ap-tab-${key}" hidden>${panes[key]}</div>`).join('')}
      </div></div>`;
    const buttons = [...host.querySelectorAll('[role=tab]')];
    const quota = host.querySelector('#ap-quota');
    function select(key, kind = '', initial = false) {
      if (key === 'quota') {
        quota.innerHTML = kind ? paneQuota(sum, balance, mb?.own_key, kind) : panes.quota;
        const clear = quota.querySelector('#ap-all-grants');
        if (clear) clear.onclick = () => {
          select('quota');
          host.querySelector('#ap-tab-quota').focus({ preventScroll: true });
        };
      }
      for (const button of buttons) {
        const selected = button.dataset.k === key;
        button.tabIndex = selected ? 0 : -1;
        button.setAttribute('aria-selected', selected);
        host.querySelector('#' + button.getAttribute('aria-controls')).hidden = !selected;
      }
      if (initial) return;
      // 仅当明细超出可视区域时定位到开头，短列表保留余额和服务入口。
      const main = host.querySelector('.ap-main');
      const bounds = main.getBoundingClientRect();
      const scroll = host.querySelector('.ap-scroll');
      const viewport = (host.scrollHeight > host.clientHeight ? host : scroll).getBoundingClientRect();
      if (bounds.top < viewport.top || bounds.bottom > viewport.bottom) {
        main.scrollIntoView({ block: 'start' });
      }
    }
    host.querySelectorAll('[data-balance]').forEach(button => {
      button.onclick = () => {
        const kind = button.dataset.balance;
        const key = kind === 'points' ? 'ledger' : 'quota';
        select(key, kind);
        host.querySelector('#ap-tab-' + key).focus({ preventScroll: true });
      };
    });
    buttons.forEach((button, index) => {
      button.onclick = () => select(button.dataset.k);
      button.onkeydown = event => {
        if (!['ArrowLeft', 'ArrowRight'].includes(event.key)) return;
        event.preventDefault();
        const next = buttons[(index + (event.key === 'ArrowLeft' ? -1 : 1) + buttons.length) % buttons.length];
        next.click();
        next.focus();
      };
    });
    select(Object.hasOwn(panes, tab) ? tab : 'ledger', '', true);
    host.querySelector('#ap-av').onclick = () => openPicker(host, u);
    bind(host);
    loadSessions(host);
  }

  function bind(host) {
    host.querySelectorAll('[data-go]').forEach((el) => {
      el.onclick = () => {
        const go = el.dataset.go;
        close();
        if (go === 'model') {
          if (window.KunaiLLM?.open) window.KunaiLLM.open();
          else if (typeof window.chatShowConfig === 'function') window.chatShowConfig();
          else location.hash = '#/studio';
          return;
        }
        location.hash = go;
      };
    });
    host.querySelectorAll('[data-copy]').forEach((el) => {
      el.onclick = async () => {
        const label = el.closest('.ap-contact') ? '微信号' : '链接';
        try { await navigator.clipboard.writeText(el.dataset.copy); say(label + '已复制'); }
        catch (e) { prompt('复制' + label, el.dataset.copy); }
      };
    });
    host.querySelectorAll('[data-purchase]').forEach((el) => {
      el.onclick = () => {
        if (typeof window.openPurchase !== 'function') { say('在线支付暂不可用', true); return; }
        close();
        window.openPurchase('', null, { focus: el.dataset.focus || '' });
      };
    });
    const $ = (id) => host.querySelector('#' + id);
    const createInvite = $('ap-inv-new');
    createInvite.onclick = async () => {
      createInvite.disabled = true;
      try {
        await post('/api/my/invites', { source_tag: $('ap-inv-tag').value.trim() });
        say('邀请码已生成');
        const summary = await get('/api/billing/me/summary');
        if (!createInvite.isConnected) return;
        $('ap-invite').innerHTML = paneInvite(summary);
        bind(host);
        $('ap-inv-tag').focus();
      } catch (e) { say(e.message, true); }
      finally { createInvite.disabled = false; }
    };
    if ($('ap-pw-go')) $('ap-pw-go').onclick = async event => {
      const submit = event.currentTarget;
      const oldp = $('ap-pw-old').value;
      const newp = $('ap-pw-new').value;
      if (newp.length < 8) { say('新密码至少 8 位', true); return; }
      submit.disabled = true;
      try {
        await post('/api/account/password', { old: oldp, new: newp });
        say('密码已修改');
        if (submit.isConnected) { $('ap-pw-old').value = ''; $('ap-pw-new').value = ''; }
      } catch (e) { say(e.message, true); }
      finally { submit.disabled = false; }
    };
    if ($('ap-logout')) $('ap-logout').onclick = async () => {
      await fetch('/api/account/logout', { method: 'POST', credentials: 'same-origin' });
      location.href = '/portal.html';
    };
    const headLogout = $('ap-head-logout');
    if (headLogout) headLogout.onclick = async () => {
      headLogout.disabled = true;
      try { await fetch('/api/account/logout', { method: 'POST', credentials: 'same-origin' }); } catch (e) { /* 网络失败也回门户 */ }
      location.href = '/portal.html';
    };
    if ($('ap-logout-all')) $('ap-logout-all').onclick = async () => {
      if (!confirm('退出所有设备上的登录？')) return;
      try { await post('/api/account/logout-all'); location.href = '/portal.html'; }
      catch (e) { say(e.message, true); }
    };
  }

  async function open(tab) {
    const d = modal();
    if (!d.contains(document.activeElement)) opener = document.activeElement;
    d.querySelector('#ap-body').innerHTML = empty('正在读取账户…');
    d.hidden = false;
    d.querySelector('#ap-x').focus({ preventScroll: true });
    await paint(tab);
  }

  // 替换旧的账户弹窗：侧栏头像（window.sOpenAccount）与工作台「账户」按钮都走这里
  window.sOpenAccount = open;
  window.KunaiAccount = { open };
})();
