/* 账户面板（侧栏头像 / 工作台「账户」按钮打开）。
 *
 * 版式按用户实际的顺序排：
 *   1. 我是谁：头像、昵称、身份（昵称已是「管理员」时不再重复写角色）
 *   2. 够不够用：会员额度 / 积分 / GPU / 会员到期，额度用完直接给出充值联系方式
 *   3. 常用去处：模型接入、工单、管理后台（仅管理员）
 *   4. 明细分区：额度与会员 / 邀请 / 资料与安全
 * 管理员的开卡、充值、建号统一在「管理后台」页做，这里不再放第二套管理表单。
 */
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

  const TABS = [['quota', '额度与会员'], ['invite', '邀请'], ['profile', '资料与安全']];
  let currentTab = 'quota';
  const KIND = { member: '会员额度', compute: '积分', gpu: 'GPU 额度（¥2/小时折算）', model: '大模型调用' };

  async function fetchAll() {
    const [sum, mb, acc] = await Promise.all([
      get('/api/billing/me/summary').catch(() => null),
      get('/api/membership/me').catch(() => null),
      get('/api/account/me').catch(() => null),
    ]);
    return { sum, mb, acc };
  }

  /* ---------------- 顶部：身份 + 余额 ---------------- */
  function head(u, b, ownKey) {
    const isAdmin = u.role === 'admin';
    // 昵称已经叫「管理员」时，角色徽标就是重复信息
    const roleChip = isAdmin && u.nickname !== '管理员' ? '<span class="ap-chip">管理员</span>' : '';
    const card = b && b.card_days_left > 0
      ? '<span class="ap-chip ok">会员 · 剩 ' + b.card_days_left + ' 天</span>'
      : '<span class="ap-chip g">未开通会员</span>';
    return '<header class="ap-id">'
      + '<button type="button" class="ap-av" id="ap-av" title="更换头像" aria-label="更换头像">'
      + (u.avatar ? '<img src="' + esc(u.avatar) + '" alt="">' : esc((u.nickname || '?').slice(0, 1)))
      + '<span class="ap-av-edit" aria-hidden="true">换</span></button>'
      + '<div class="ap-id-t"><b>' + esc(u.nickname) + '</b>'
      + '<small>' + loginLabel(u) + '</small></div>'
      + '<div class="ap-id-tags">' + roleChip + card
      + (ownKey ? '<span class="ap-chip ok">自有模型 Key · 不扣额度</span>' : '') + '</div>'
      + '</header>';
  }
  function tiles(b, ent) {
    const until = b && b.card_until ? day(b.card_until) : '';
    const t = [
      ['会员额度', num(b && b.member), b && b.member_period_end ? '本期至 ' + day(b.member_period_end) : '当期有效'],
      ['积分', num(b && b.points), b && b.trial ? '含体验积分 ' + b.trial + '，至 ' + day(b.trial_until) : '永久有效'],
      ['GPU 额度', ent.gpu_hours || 0, ent.gpu_until ? '按 ¥2/小时折算 · 至 ' + day(ent.gpu_until) : '按 ¥2/小时折算 · 未分配'],
      ['会员到期', until || '—', b && b.member_upcoming ? '后续期次 ' + num(b.member_upcoming) : '续费加微信 ' + esc((b && b.admin_wechat) || 'tcmenglish')],
    ];
    const empty = b && b.total <= 0;
    return '<div class="ap-tiles">' + t.map(([k, v, s], i) => '<div class="ap-tile' + (i === 0 ? ' lead' : '') + '">'
      + '<span>' + k + '</span><b>' + v + '</b><small>' + esc(s) + '</small></div>').join('') + '</div>'
      + (empty ? '<p class="ap-warn">额度和积分都已用完。智能体任务暂停，手工作图、做表不受影响。'
        + '请联系管理员充值，微信 <b>' + esc((b && b.admin_wechat) || 'tcmenglish') + '</b>。</p>' : '');
  }

  function shortcuts(isAdmin) {
    const items = [
      ['gear', '模型接入', 'model', '接自己的 API Key，智能体不扣额度'],
      ['chat', '工单与发票', '#/my/tickets', '提问题、开发票'],
    ];
    if (isAdmin) items.push(['admin', '管理后台', '#/admin', '建号、开卡、充值']);
    return '<nav class="ap-go" aria-label="常用">' + items.map(([ic, n, act, d]) =>
      '<button type="button" class="ap-go-i" data-go="' + act + '">'
      + '<span class="ap-go-ic">' + icon(ic, 18) + '</span>'
      + '<span><b>' + n + '</b><small>' + d + '</small></span></button>').join('') + '</nav>';
  }

  /* ---------------- 分区 ---------------- */
  function paneQuota(sum, led) {
    const grants = ((sum && sum.grants) || []).filter((g) => !g.expired);
    const rows = grants.length ? '<table class="st-table"><thead><tr><th>类型</th><th>说明</th>'
      + '<th class="r">剩余 / 总量</th><th class="r">生效</th><th class="r">到期</th></tr></thead><tbody>'
      + grants.map((g) => '<tr' + (g.pending ? ' class="ap-pend"' : '') + '><td>' + (KIND[g.kind] || g.kind)
        + '</td><td>' + esc(g.note) + '</td><td class="r">' + num(g.remaining) + ' / ' + num(g.amount)
        + '</td><td class="r">' + (g.pending ? '待生效 ' : '') + day(g.starts_at)
        + '</td><td class="r">' + (day(g.expires_at) || '永久') + '</td></tr>').join('')
      + '</tbody></table>' : '<div class="st-empty-sm">还没有会员额度。开卡或充值请加微信 tcmenglish。</div>';
    const ledger = led.length ? '<table class="st-table"><thead><tr><th>时间</th><th>说明</th>'
      + '<th class="r">变动</th><th class="r">积分余额</th></tr></thead><tbody>'
      + led.slice(0, 20).map((r) => '<tr><td>' + new Date(r.created_at * 1000).toLocaleString('zh-CN')
        + '</td><td>' + esc(r.note) + '</td><td class="r ' + (r.delta > 0 ? 'up' : r.delta < 0 ? 'down' : '')
        + '">' + (r.delta > 0 ? '+' : '') + num(r.delta) + '</td><td class="r">' + num(r.balance_after)
        + '</td></tr>').join('') + '</tbody></table>' : '<div class="st-empty-sm">暂无流水</div>';
    return '<p class="ap-rule">扣费顺序：先扣会员额度，再扣积分。只有智能体任务扣费；手工作图、做表不扣；'
      + '绑定自己的模型 Key 后智能体任务也不扣。</p>'
      + '<h4 class="ap-h">额度明细</h4>' + rows + '<h4 class="ap-h">流水</h4>' + ledger;
  }

  function paneInvite(sum) {
    const inv = (sum && sum.invites) || [];
    return '<p class="ap-rule">邀请同事注册，好友首次付费后双方各得 1,500 积分。</p>'
      + '<div class="ap-row"><input id="ap-inv-tag" placeholder="来源备注（可选，如 科室 / 微信群）">'
      + '<button class="btn sm primary" id="ap-inv-new">生成邀请码</button></div>'
      + (inv.length ? '<div class="ap-list">' + inv.map((i) => '<div class="ap-li"><code>' + esc(i.code) + '</code>'
        + '<span>' + (i.used_by ? '已使用' + (i.nickname ? '（' + esc(i.nickname) + '）' : '') : '未使用')
        + (i.note ? ' · ' + esc(i.note) : '') + '</span>'
        + '<button class="btn sm ghost" data-copy="' + esc(location.origin + '/portal.html?invite=' + i.code)
        + '">复制链接</button></div>').join('') + '</div>' : '<div class="st-empty-sm">还没有邀请码</div>');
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
      + '<div class="ap-row"><input id="ap-pw-old" type="password" placeholder="当前密码" autocomplete="current-password">'
      + '<input id="ap-pw-new" type="password" placeholder="新密码，至少 8 位" autocomplete="new-password">'
      + '<button class="btn sm primary" id="ap-pw-go">修改密码</button></div>' : '')
      + '<h4 class="ap-h">登录设备</h4>'
      + '<div class="ap-row"><button class="btn sm ghost" id="ap-logout">退出登录</button>'
      + '<button class="btn sm ghost" id="ap-logout-all">退出所有设备</button></div>';
  }
  /* ---------------- 头像选择 ----------------
   * 点顶部头像展开：12 个预设任选、随机换一个、上传自己的图片（≤ 2 MB，服务端裁成正方形）。 */
  async function openPicker(host, u) {
    const box = host.querySelector('#ap-pick');
    if (!box) return;
    if (!box.hidden) { box.hidden = true; return; }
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
    box.hidden = false;
    const done = (a, msg) => {
      say(msg);
      u.avatar = a && a.url;
      const av = document.getElementById('nav-avatar');
      if (window.paintNavAvatar) window.paintNavAvatar(av, u.avatar, u.nickname);
      paint(currentTab);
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
  function modal() {
    let d = document.getElementById('ap-modal');
    if (d) return d;
    d = document.createElement('div');
    d.id = 'ap-modal';
    d.className = 'st-modal';
    d.innerHTML = '<div class="st-modal-card wide ap" role="dialog" aria-modal="true" aria-labelledby="ap-title">'
      + '<button class="st-modal-x" id="ap-x" aria-label="关闭">×</button>'
      + '<h2 id="ap-title" class="ap-title">账户</h2><div id="ap-body"><div class="st-empty-sm">读取中…</div></div></div>';
    document.body.appendChild(d);
    const close = () => { d.hidden = true; };
    d.querySelector('#ap-x').onclick = close;
    d.onclick = (e) => { if (e.target === d) close(); };
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !d.hidden) close(); });
    return d;
  }

  async function paint(tab) {
    const host = document.getElementById('ap-body');
    if (!host) return;
    const { sum, mb, acc } = await fetchAll();
    const u = (acc && acc.logged_in && acc.user) || (sum && sum.user);
    if (!u || !(sum || acc).logged_in) {
      host.innerHTML = '<div class="ap-guest"><p>请先到门户登录。</p>'
        + '<a class="btn primary" href="/portal.html#login">去登录</a></div>';
      return;
    }
    const b = mb && mb.balance;
    const ent = (sum && sum.entitlements) || {};
    const led = (acc && acc.ledger) || [];
    const cur = tab || 'quota';
    currentTab = cur;
    const panes = { quota: () => paneQuota(sum, led), invite: () => paneInvite(sum), profile: () => paneProfile(u) };
    host.innerHTML = head(u, b, mb && mb.own_key) + '<div class="ap-pick" id="ap-pick" hidden></div>'
      + tiles(b, ent) + shortcuts(u.role === 'admin')
      + '<div class="st-tabs ap-tabs" role="tablist">' + TABS.map(([k, cn]) => '<button type="button" role="tab" class="st-tab'
        + (k === cur ? ' on' : '') + '" aria-selected="' + (k === cur) + '" data-k="' + k + '">' + cn + '</button>').join('')
      + '</div><div id="ap-pane" role="tabpanel">' + panes[cur]() + '</div>';
    host.querySelectorAll('.ap-tabs .st-tab').forEach((t) => { t.onclick = () => paint(t.dataset.k); });
    const avb = host.querySelector('#ap-av');
    if (avb) avb.onclick = () => openPicker(host, u);
    bind(host);
  }

  function bind(host) {
    const close = () => { const d = document.getElementById('ap-modal'); if (d) d.hidden = true; };
    host.querySelectorAll('[data-go]').forEach((el) => {
      el.onclick = () => {
        const go = el.dataset.go;
        close();
        if (go === 'model') {
          if (typeof window.chatShowConfig === 'function') window.chatShowConfig();
          else location.hash = '#/studio';
          return;
        }
        location.hash = go;
      };
    });
    host.querySelectorAll('[data-copy]').forEach((el) => {
      el.onclick = async () => {
        try { await navigator.clipboard.writeText(el.dataset.copy); say('链接已复制'); }
        catch (e) { prompt('复制这个链接：', el.dataset.copy); }
      };
    });
    const $ = (id) => host.querySelector('#' + id);
    if ($('ap-inv-new')) $('ap-inv-new').onclick = async () => {
      try {
        await post('/api/my/invites', { source_tag: ($('ap-inv-tag').value || '').trim() });
        say('邀请码已生成');
        paint('invite');
      } catch (e) { say(e.message, true); }
    };
    if ($('ap-pw-go')) $('ap-pw-go').onclick = async () => {
      const oldp = $('ap-pw-old').value;
      const newp = $('ap-pw-new').value;
      if (newp.length < 8) { say('新密码至少 8 位', true); return; }
      try {
        await post('/api/account/password', { old: oldp, new: newp });
        say('密码已修改');
        $('ap-pw-old').value = ''; $('ap-pw-new').value = '';
      } catch (e) { say(e.message, true); }
    };
    if ($('ap-logout')) $('ap-logout').onclick = async () => {
      await fetch('/api/account/logout', { method: 'POST', credentials: 'same-origin' });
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
    d.hidden = false;
    await paint(tab);
  }

  // 替换旧的账户弹窗：侧栏头像（window.sOpenAccount）与工作台「账户」按钮都走这里
  window.sOpenAccount = open;
  window.KunaiAccount = { open };
})();
