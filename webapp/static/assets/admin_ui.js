/* 管理后台的三块界面：顶部概况、用户列表、用户详情抽屉。
 *
 * 按管理员的实际工作流排：
 *   概况   → 先看有没有要处理的人（额度用完、会员快到期）
 *   列表   → 每行一眼看出会员状态和剩余额度，点「管理」进详情
 *   详情   → 看状态 → 开卡 / 充值 / 调整 → 发邀请链接 → 查明细 → 账号操作
 * 数据接口、状态对象（AdmState）、admApi、fmt* 工具函数都在 pages_admin.js。
 * 旧的美元套餐、「代下单」「变更套餐」已去掉：开卡就会切换会员身份。
 */
'use strict';

function admAvatar(url, name, size) {
  const s = size || 32;
  const letter = esc((name || '?').slice(0, 1));
  return '<span class="adm2-av" style="width:' + s + 'px;height:' + s + 'px">'
    + (url ? '<img src="' + esc(url) + '" alt="" onerror="this.remove()">' : '')
    + '<i>' + letter + '</i></span>';
}

function admCardChip(r) {
  if (r.card_days_left > 0) {
    const soon = r.card_days_left <= 7;
    return '<span class="adm-badge ' + (soon ? 'warn' : 'ok') + '">会员 · 剩 ' + r.card_days_left + ' 天</span>';
  }
  return '<span class="adm-badge g">未开卡</span>';
}

const ADMIN_FILTERS = [
  { key: 'all', title: '全部用户', icon: 'team', test: () => true },
  { key: 'member', title: '有效会员', icon: 'approve', test: r => r.card_days_left > 0 },
  { key: 'soon', title: '7 天内到期', icon: 'jobs', test: r => r.card_days_left > 0 && r.card_days_left <= 7 },
  { key: 'empty', title: '额度用完', icon: 'layers', test: r => Number(r.member || 0) + Number(r.points ?? r.compute ?? 0) <= 0 },
];

function paintOverview() {
  const host = $('#adm-kpi');
  if (!host) return;
  host.innerHTML = ADMIN_FILTERS.map(({ key, title, icon, test }) => `
    <button class="adm-metric" data-filter="${key}" aria-pressed="${AdmState.filter === key}">
      <span class="desk-symbol">${ic(icon, 20)}</span>
      <span>${title}</span><b>${AdmState.rows.filter(test).length.toLocaleString('zh-CN')}</b>
    </button>`).join('');
  host.onclick = e => {
    const button = e.target.closest('[data-filter]');
    if (!button) return;
    AdmState.filter = button.dataset.filter;
    for (const item of host.children) item.setAttribute('aria-pressed', item === button);
    paintUsers();
  };
}

function paintUsers() {
  const host = $('#adm-users');
  if (!host) return;
  const filter = ADMIN_FILTERS.find(f => f.key === AdmState.filter);
  const keyword = AdmState.keyword.trim().toLowerCase();
  const rows = AdmState.rows.filter(r => filter.test(r) && (!keyword ||
    [r.nickname, r.phone_tail, r.email, r.plan, '#' + r.id].join(' ').toLowerCase().includes(keyword)));
  $('#adm-count').textContent = `${filter.key === 'all' ? '' : filter.title + ' · '}${rows.length} 人`;
  if (!rows.length) {
    host.innerHTML = '<div class="adm-empty">当前条件下没有用户</div>';
    return;
  }
  const head = '<div class="adm2-tr adm2-th"><div>用户</div><div>会员</div>'
    + '<div class="num">会员额度</div><div class="num">积分</div><div class="num">已消耗</div>'
    + '<div>最近活跃</div><div class="r">操作</div></div>';
  const body = rows.map((r) => {
    const out = Number(r.member || 0) + Number(r.points ?? r.compute ?? 0) <= 0;
    const role = r.role === 'admin' && r.nickname !== '管理员' ? '<span class="adm-badge b">管理员</span>' : '';
    const off = r.status === 'disabled' ? '<span class="adm-badge err">已停用</span>' : '';
    return '<div class="adm2-tr" data-uid="' + r.id + '">'
      + '<div class="adm2-user">' + admAvatar(r.avatar, r.nickname, 34)
      + '<span><b>' + esc(r.nickname) + role + off + '</b>'
      + '<small>#' + r.id + (r.phone_tail ? ' · 尾号 ' + esc(r.phone_tail) : '')
      + (r.email ? ' · ' + esc(r.email) : '') + '</small></span></div>'
      + '<div>' + admCardChip(r) + '</div>'
      + '<div class="num">' + fmtBig(r.member || 0) + '</div>'
      + '<div class="num' + (out ? ' low' : '') + '">' + fmtBig(r.points != null ? r.points : r.compute) + '</div>'
      + '<div class="num">' + fmtBig(r.compute_spent) + '</div>'
      + '<div class="adm-ago">' + fmtAgo(r.last_active) + '</div>'
      + '<div class="adm2-actions"><button class="btn sm" data-open="' + r.id + '" data-cloud'
      + ' aria-label="查看云空间" data-tip="查看和下载该用户的云空间文件">' + ic('cloud', 16) + '</button>'
      + '<button class="btn sm" data-open="' + r.id + '">管理</button></div></div>';
  }).join('');
  host.innerHTML = '<div class="adm2-table">' + head + body + '</div>';
  $$('#adm-users [data-open]').forEach((b) => {
    b.onclick = () => openUser(Number(b.dataset.open), b.hasAttribute('data-cloud'));
  });
}
/* 用户详情。通过云空间入口打开时，直接显示文件。 */
function paintDrawer(d, showCloud = false, previous = {}) {
  const u = d.user;
  const g = $('#adm-drawer');
  if (!g) return;
  const use = d.usage || {};
  const ent = d.entitlements || {};
  const row = (AdmState.rows || []).find((r) => r.id === u.id) || {};
  const KIND = { member: '会员额度', compute: '积分', gpu: 'GPU额度（¥2/小时）', model: '大模型调用' };

  const grants = (d.grants || []).filter((x) => !x.expired).slice(0, 14).map((x) => '<div class="adm-li">'
    + '<div><b>' + (KIND[x.kind] || x.kind) + ' ' + fmtBig(x.amount) + '</b>'
    + '<small>' + esc(x.note || '—') + '</small></div>'
    + '<div class="adm-li-r"><span class="adm-badge ' + (x.pending ? 'g' : 'ok') + '">'
    + (x.pending ? '待生效' : '剩 ' + fmtBig(x.remaining)) + '</span>'
    + '<small>' + (x.expires_at ? '至 ' + fmtWhen(x.expires_at).slice(0, 10) : '永久') + '</small>'
    + '<button class="btn sm ghost" data-revoke="' + x.id + '">作废</button></div></div>').join('')
    || '<div class="adm-empty">没有生效中的额度</div>';

  const ledger = (d.ledger || []).slice(0, 15).map((l) => {
    const cls = l.delta > 0 ? 'ok' : (l.delta < 0 ? 'err' : 'g');
    return '<div class="adm-li slim"><div><span class="adm-badge ' + cls + '">'
      + (l.delta > 0 ? '+' : '') + fmtBig(l.delta) + '</span> ' + esc(l.note || l.kind)
      + '<small>' + fmtWhen(l.created_at) + ' · 积分余额 ' + fmtBig(l.balance_after) + '</small></div></div>';
  }).join('') || '<div class="adm-empty">还没有流水</div>';

  const orders = (d.orders || []).map((o) => {
    const name = { card_month: '月卡', card_quarter: '季卡', card_year: '年卡', points: '积分充值' }[o.plan_code]
      || esc(o.plan_code);
    const st = { paid: '已收款', pending: '待收款', cancelled: '已取消', refunded: '已退款' }[o.status] || o.status;
    return '<div class="adm-li"><div><b>' + name + '</b><small>' + esc(o.order_no) + ' · '
      + fmtWhen(o.paid_at || o.created_at) + '</small></div><div class="adm-li-r">'
      + '<span class="adm-badge ' + (o.status === 'paid' ? 'ok' : o.status === 'refunded' ? 'err' : 'g') + '">'
      + st + '</span><b>' + fmtMoney(o.amount) + '</b>'
      + (o.status === 'paid' ? '<button class="btn sm ghost" data-refund="' + o.id + '">退款</button>' : '')
      + '</div></div>';
  }).join('') || '<div class="adm-empty">还没有收款记录</div>';

  const off = u.status === 'disabled';
  const cards = d.cards || [];
  const balance = d.balance || row;
  const count = value => Number(value || 0).toLocaleString('zh-CN');
  const points = balance.points ?? u.compute;
  const tabs = [
    ['member', '会员办理', 'approve'], ['points', '积分', 'layers'], ['cloud', '云空间', 'cloud'],
    ['records', '明细记录', 'note'], ['account', '账号', 'tune'],
  ];
  const stats = [
    ['会员额度', balance.member], ['可用积分', points], ['GPU 额度', ent.gpu_hours], ['累计消耗', use.compute_spent],
  ];
  const identity = ['#' + u.id, u.email, u.phone_tail && '尾号 ' + u.phone_tail,
    u.created_at && '注册于 ' + fmtWhen(u.created_at).slice(0, 10)].filter(Boolean);
  g.innerHTML = `
    <div class="adm-drawer-mask" id="adm-mask"></div>
    <aside class="adm-drawer-card adm2-drawer" role="dialog" aria-modal="true" aria-labelledby="adm-name">
      <header class="adm2-dh">
        ${admAvatar(row.avatar || u.avatar, u.nickname, 46)}
        <div>
          <div class="adm2-name"><h3 id="adm-name">${esc(u.nickname || '用户 #' + u.id)}</h3>
            ${admCardChip(balance)}${off ? '<span class="adm-badge err">已停用</span>' : ''}</div>
          <small>${identity.map(esc).join(' · ')}</small>
        </div>
        <button class="adm-x" id="adm-close" aria-label="关闭用户详情" title="关闭">×</button>
      </header>
      <div class="adm2-stats" id="adm-mb-stats">
        ${stats.map(([name, value]) => `<div><span>${name}</span><b>${count(value)}</b></div>`).join('')}
      </div>
      <nav class="adm2-nav" aria-label="用户管理">
        ${tabs.map(([key, name, icon]) => `<button data-area="${key}" aria-controls="adm-${key}">
          ${ic(icon, 16)}${name}</button>`).join('')}
      </nav>
      <div class="adm2-content">
        <div id="adm-member" class="adm2-pane" hidden>
          <div class="adm2-title"><h4>${balance.card_days_left > 0 ? '续费会员' : '开通会员'}</h4>
            ${balance.card_until ? `<small>当前到期日 ${fmtWhen(balance.card_until).slice(0, 10)}</small>` : ''}</div>
          <div class="adm2-cards" role="radiogroup" aria-label="会员卡种">
            ${cards.map((card, i) => `<label class="adm2-card">
              <input type="radio" name="adm-card" value="${esc(card.code)}" ${i === 0 ? 'checked' : ''}>
              <b>${esc(card.name)}</b><strong>${fmtMoney(card.price)}</strong>
              <span>${Number(card.days)} 天</span>
            </label>`).join('')}
          </div>
          <div id="adm-term" class="adm2-term" aria-live="polite"></div>
          <div class="adm2-invite">
            <button type="button" id="adm-inv-go">生成并复制邀请链接</button>
            <input id="adm-inv-link" readonly hidden aria-label="开卡邀请链接">
          </div>
          <form class="adm2-fields" id="adm-card-form">
            <label>实收金额（元）<input id="adm-card-paid" type="number" min="0" step="0.01" inputmode="decimal"></label>
            <label>收款备注 <small>选填</small><input id="adm-card-note" placeholder="如微信收款、转账单号"></label>
            <div class="adm2-submit"><div>本次实收 <b id="adm-total"></b></div>
              <button class="btn primary" id="adm-card-go">确认开通</button></div>
          </form>
        </div>
        <div class="adm2-pane" id="adm-points" hidden>
          <div class="adm2-switch" aria-label="积分业务">
            <button data-mode="yuan">按金额充值</button><button data-mode="recharge">按积分充值</button><button data-mode="adjust">调整积分</button><button data-mode="llmcap">模型上限</button>
          </div>
          <form class="adm2-fields" id="adm-yuan" hidden>
            <label>实收金额（元）<input id="adm-yuan-amt" type="number" min="0.01" step="0.01" required inputmode="decimal" placeholder="如 1000"></label>
            <label>收款备注 <small>选填</small><input id="adm-yuan-note" placeholder="如微信收款、转账单号"></label>
            <p class="wide adm2-quote" id="adm-yuan-quote" role="status">1 元 = 50 积分；满 1000 元送 5%，5000 元送 10%，1 万元送 15%，3 万元送 20%。</p>
            <div class="adm2-submit"><div>充值后积分 <b id="adm-yuan-after">${count(points)}</b></div>
              <button class="btn primary" id="adm-yuan-go">确认充值</button></div>
          </form>
          <form class="adm2-fields" id="adm-recharge" hidden>
            <label>充值积分 <small>永久有效</small><input id="adm-pt" type="number" min="1" required step="1" inputmode="numeric" placeholder="输入积分数"></label>
            <label>实收金额（元）<input id="adm-pt-paid" type="number" min="0" step="0.01" inputmode="decimal" placeholder="0.00"></label>
            <label class="wide">收款备注 <small>选填</small><input id="adm-pt-note" placeholder="如微信收款、转账单号"></label>
            <div class="adm2-submit"><div>充值后积分 <b id="adm-pt-after">${count(points)}</b></div>
              <button class="btn primary" id="adm-pt-go">确认充值</button></div>
          </form>
          <form class="adm2-fields" id="adm-adjust" hidden>
            <label>调整数量<input id="adm-adj" type="number" required step="1" placeholder="增加填正数，扣减填负数"></label>
            <label>调整原因<input id="adm-adj-why" required placeholder="如纠错、补偿"></label>
            <div class="adm2-submit"><div>当前积分 <b>${count(points)}</b></div>
              <button class="btn primary" id="adm-adj-go">确认调整</button></div>
          </form>
          <form class="adm2-fields" id="adm-llmcap" hidden>
            <p class="wide adm2-quote" id="adm-cap-now" role="status">读取本月模型用量…</p>
            <label>每月上限（元）<small>留空恢复按卡种默认</small><input id="adm-cap-yuan" type="number" min="0" max="100000" step="0.01" inputmode="decimal" placeholder="如 30"></label>
            <label>备注 <small>选填</small><input id="adm-cap-note" maxlength="200" placeholder="如课题组加量"></label>
            <div class="adm2-submit"><div>超出上限后按积分扣，积分不足时拒绝调用</div>
              <button class="btn primary" id="adm-cap-go">保存上限</button></div>
          </form>
        </div>
        <div class="adm2-pane" id="adm-cloud" hidden>
          <div class="adm2-cloud-tools">
            <label>${KWF.icon('search', 17)}<input type="search" placeholder="搜索文件名" aria-label="搜索文件名"></label>
            <button class="btn" type="button">刷新</button>
          </div>
          <div class="adm-hint" role="status"></div><div class="adm2-cloud-list"></div>
        </div>
        <div class="adm2-pane" id="adm-records" hidden>
          <div class="adm2-switch" aria-label="记录类别">
            <button data-mode="receipts">收款记录</button><button data-mode="grants">额度明细</button>
            <button data-mode="ledger">积分流水</button><button data-mode="activity">操作记录</button>
          </div>
          <div id="adm-receipts">${orders}</div>
          <div id="adm-grants" hidden>${grants}</div>
          <div id="adm-ledger" hidden>${ledger}</div>
          <div id="adm-activity" hidden>${paintActivity(d.activity || [])}</div>
        </div>
        <div class="adm2-pane" id="adm-account" hidden>
          <h4>站内通知</h4>
          <form class="adm2-fields" id="adm-notify">
            <label class="wide">标题<input id="adm-msg-title" required placeholder="输入通知标题"></label>
            <label class="wide">正文<textarea rows="4" id="adm-msg-body" placeholder="输入通知内容"></textarea></label>
            <div class="adm2-submit"><button class="btn primary" id="adm-msg-send">发送通知</button></div>
          </form>
          <div class="adm2-security"><h4>账号安全</h4>
            <button class="btn" id="adm-pwd">重置密码</button>
            <button class="btn ${off ? '' : 'danger'}" id="adm-status">${off ? '恢复账号' : '停用账号'}</button>
          </div>
        </div>
      </div>
    </aside>`;

  const loadCloud = bindAdminCloud($('#adm-cloud'), u.id);
  const content = g.querySelector('.adm2-content');
  function selectArea(area) {
    for (const button of g.querySelectorAll('[data-area]')) {
      const selected = button.dataset.area === area;
      button.setAttribute('aria-pressed', selected);
      document.getElementById(button.getAttribute('aria-controls')).hidden = !selected;
    }
    content.scrollTop = 0;
    if (area === 'cloud') loadCloud();
  }
  for (const button of g.querySelectorAll('[data-area]')) {
    button.onclick = () => selectArea(button.dataset.area);
  }
  for (const group of g.querySelectorAll('.adm2-switch')) {
    const select = mode => {
      for (const button of group.children) {
        const selected = button.dataset.mode === mode;
        button.setAttribute('aria-pressed', selected);
        g.querySelector('#adm-' + button.dataset.mode).hidden = !selected;
      }
    };
    for (const button of group.children) button.onclick = () => select(button.dataset.mode);
    select(group.querySelector(`[data-mode="${previous.mode}"]`)?.dataset.mode || group.firstElementChild.dataset.mode);
  }
  selectArea(previous.area || (showCloud ? 'cloud' : 'member'));
  bindDrawer(u, cards, balance);
  g.querySelector('[data-area][aria-pressed=true]').focus({ preventScroll: true });
}

function bindAdminCloud(panel, uid) {
  const url = '/api/admin/console/users/' + uid + '/cloud';
  const search = panel.querySelector('input');
  const refresh = panel.querySelector('button');
  const status = panel.querySelector('[role="status"]');
  const list = panel.querySelector('.adm2-cloud-list');
  let files = [];

  function render() {
    const query = search.value.trim().toLowerCase();
    const matches = files.filter(file => file.name.toLowerCase().includes(query));
    const bytes = matches.reduce((total, file) => total + file.size, 0);
    status.textContent = files.length ? `显示 ${matches.length} / ${files.length} 份文件 · ${fmtSize(bytes)}` : '';
    if (!matches.length) {
      list.innerHTML = `<div class="adm2-no-files">${ic('cloud', 36)}
        <b>${files.length ? '没有匹配的文件' : '该用户还没有上传文件'}</b></div>`;
      return;
    }
    list.innerHTML = matches.map(file => {
      const table = file.kind === 'table';
      const type = table ? `数据表 · ${Number(file.rows)} 行 × ${Number(file.columns)} 列` : '参考资料';
      return `<div class="adm2-cloud-file">
        ${ic(table ? 'chartGrid' : 'paper', 18)}
        <div><bdi>${esc(file.name)}</bdi>
          <small>${type} · ${fmtSize(file.size)} · ${fmtWhen(file.created_at)}</small></div>
        <a class="btn sm" href="${url}/${encodeURIComponent(file.file_id)}" download
           data-tip="下载云空间保存的版本" aria-label="下载 ${esc(file.name)}">下载</a>
      </div>`;
    }).join('');
    list.scrollTop = 0;
  }

  async function load() {
    if (refresh.disabled) return;
    refresh.disabled = search.disabled = true;
    list.replaceChildren();
    status.textContent = '正在读取云空间…';
    try {
      const data = await admApi(url);
      files = data.items;
      render();
      search.disabled = false;
    } catch (err) {
      status.textContent = '读取失败，请刷新重试。' + err.message;
    } finally {
      refresh.disabled = false;
    }
  }

  search.oninput = render;
  refresh.onclick = load;
  return load;
}

function bindDrawer(u, cards, balance) {
  const g = $('#adm-drawer');
  const drawer = g.querySelector('.adm2-drawer');
  $('#adm-close').onclick = closeDrawer;
  $('#adm-mask').onclick = closeDrawer;
  drawer.onkeydown = event => {
    if (event.key === 'Escape') closeDrawer();
    if (event.key !== 'Tab') return;
    const focusable = [...drawer.querySelectorAll('button, input, textarea, a[href]')]
      .filter(el => !el.disabled && el.getClientRects().length);
    const first = focusable[0], last = focusable.at(-1);
    if (event.shiftKey && event.target === first || !event.shiftKey && event.target === last) {
      event.preventDefault();
      (event.shiftKey ? last : first).focus();
    }
  };

  const num = id => $(id).value === '' ? null : $(id).valueAsNumber;
  const refresh = async msg => {
    toast(msg);
    await reload();
    if (!drawer.isConnected) return;
    const area = drawer.querySelector('[data-area][aria-pressed=true]').dataset.area;
    const mode = drawer.querySelector('.adm2-pane:not([hidden]) [data-mode][aria-pressed=true]')?.dataset.mode;
    await openUser(u.id, false, { area, mode });
  };
  const selectedCard = () => cards.find(card => card.code === g.querySelector('[name=adm-card]:checked')?.value);
  const paid = $('#adm-card-paid');
  const renewing = balance.card_until > Date.now() / 1000;
  const invite = $('#adm-inv-link');
  function updatePrice() {
    const card = selectedCard();
    $('#adm-total').textContent = card && paid.validity.valid ? fmtMoney(num('#adm-card-paid') ?? card.price) : '—';
  }
  function updateCard() {
    const card = selectedCard();
    const term = $('#adm-term');
    if (!card) {
      term.textContent = '会员卡暂不可用';
      $('#adm-card-go').disabled = $('#adm-inv-go').disabled = true;
      return;
    }
    const start = Math.max(Date.now() / 1000, balance.card_until || 0);
    const end = fmtWhen(start + card.days * 86400).slice(0, 10);
    term.innerHTML = `<span>${renewing ? '续费后到期' : '预计到期'} <b>${end}</b></span>`;
    if (card.member_per_month != null) {
      term.innerHTML += `<span>每月额度 <b>${Number(card.member_per_month).toLocaleString('zh-CN')}</b></span>`;
    }
    paid.placeholder = '默认 ' + fmtMoney(card.price);
    invite.hidden = true;
    invite.value = '';
    $('#adm-inv-go').textContent = '生成并复制' + card.name + '邀请链接';
    $('#adm-card-go').textContent = renewing ? '确认续费' : '确认开通';
    updatePrice();
  }
  g.querySelector('.adm2-cards').onchange = updateCard;
  paid.oninput = updatePrice;
  updateCard();
  $('#adm-pt').oninput = () => {
    const input = $('#adm-pt');
    $('#adm-pt-after').textContent = input.validity.valid
      ? (Number(balance.points ?? u.compute ?? 0) + input.valueAsNumber).toLocaleString('zh-CN') : '—';
  };

  // 按金额充值：页面只做预览，实际到账积分由服务端按同一价目表重算。
  let pricing = null;
  const quote = yuan => {
    if (!pricing || !(yuan > 0)) return null;
    const cents = Math.round(yuan * 100) / 100;
    const base = Math.floor(cents * pricing.points_per_yuan);
    const tier = [...pricing.tiers].sort((a, b) => b.yuan - a.yuan).find(t => cents >= t.yuan);
    const bonus = tier ? Math.floor(base * tier.rate) : 0;
    const advice = cents > pricing.cooperation_yuan ? '超过 10 万元，建议签订横向合作协议'
      : cents > pricing.contract_yuan ? '超过 3 万元，建议签订普通合同' : '';
    return { yuan: cents, base, bonus, points: base + bonus, tier, advice };
  };
  const showQuote = () => {
    const q = quote(num('#adm-yuan-amt'));
    const out = $('#adm-yuan-quote');
    const zh = n => Number(n).toLocaleString('zh-CN');
    $('#adm-yuan-after').textContent = q ? zh(Number(balance.points ?? u.compute ?? 0) + q.points) : count(points);
    if (!q) return;
    out.classList.toggle('warn', !!q.advice);
    out.textContent = '基础 ' + zh(q.base) + ' 积分' +
      (q.tier ? ' + ' + q.tier.name + '赠送 ' + Math.round(q.tier.rate * 100) + '%（' + zh(q.bonus) + '）' : '') +
      ' = ' + zh(q.points) + ' 积分' + (q.advice ? '。' + q.advice : '');
  };
  admApi('/api/membership/points-pricing').then(d => { pricing = d; showQuote(); }).catch(() => {});
  $('#adm-yuan-amt').oninput = showQuote;

  // 表单在提交期间锁定，避免同一笔收款被重复登记。
  function onSubmit(selector, action) {
    const form = $(selector);
    const button = form.querySelector('button');
    form.onsubmit = async event => {
      event.preventDefault();
      if (button.disabled) return;
      button.disabled = true;
      try { await action(); }
      finally {
        button.disabled = false;
        if (button.isConnected && document.activeElement === document.body) button.focus({ preventScroll: true });
      }
    };
  }
  onSubmit('#adm-card-form', async () => {
    const card = selectedCard();
    if (!card) return;
    const price = num('#adm-card-paid');
    if (!confirm(`为 ${u.nickname} ${renewing ? '续费' : '开通'}${card.name}，实收 ${fmtMoney(price ?? card.price)}？`)) return;
    try {
      const r = await admApi('/api/membership/users/' + u.id + '/card', { method: 'POST',
        body: JSON.stringify({ card: card.code, paid: price, note: $('#adm-card-note').value.trim() }) });
      await refresh(card.name + (renewing ? '已续费' : '已开通') + '，有效期至 ' + fmtWhen(r.result.until).slice(0, 10));
    } catch (e) { toast('开卡失败：' + e.message, true); }
  });
  onSubmit('#adm-yuan', async () => {
    const q = quote(num('#adm-yuan-amt'));
    if (!q) { toast(pricing ? '请填写实收金额' : '价目表还没读到，请稍后再试', true); return; }
    const zh = n => Number(n).toLocaleString('zh-CN');
    if (!confirm(`为 ${u.nickname} 充值 ${fmtMoney(q.yuan)}，到账 ${zh(q.points)} 积分` +
      (q.bonus ? `（含赠送 ${zh(q.bonus)}）` : '') + (q.advice ? `。\n${q.advice}。` : '') + '\n确认充值吗？')) return;
    try {
      const r = await admApi('/api/membership/users/' + u.id + '/recharge-yuan', { method: 'POST',
        body: JSON.stringify({ yuan: q.yuan, note: $('#adm-yuan-note').value.trim() }) });
      await refresh('已充值 ' + fmtMoney(r.quote.yuan) + '，到账 ' + zh(r.quote.points) + ' 积分');
    } catch (e) { toast('充值失败：' + e.message, true); }
  });
  onSubmit('#adm-recharge', async () => {
    const points = num('#adm-pt');
    if (!points || points <= 0) { toast('请填写充值积分', true); return; }
    try {
      await admApi('/api/membership/users/' + u.id + '/recharge', { method: 'POST',
        body: JSON.stringify({ points, paid: num('#adm-pt-paid') || 0, note: $('#adm-pt-note').value.trim() }) });
      await refresh('已充值 ' + points + ' 积分');
    } catch (e) { toast('充值失败：' + e.message, true); }
  });
  // 单人每月平台模型上限：卡种给默认值，管理员可以单独改
  const showCap = cap => {
    const out = $('#adm-cap-now');
    if (!out) return;
    const src = cap.override_yuan != null ? '管理员单独设置' : cap.card_yuan ? '按卡种默认' : '未持卡，无平台额度';
    out.textContent = '本月上限 ' + fmtMoney(cap.cap_yuan) + '（' + src + '），已用 ' + fmtMoney(cap.month_spent_yuan)
      + '，剩余 ' + fmtMoney(cap.left_yuan) + (cap.month_points ? '；超出部分已扣 ' + Number(cap.month_points).toLocaleString('zh-CN') + ' 积分' : '');
    out.classList.toggle('warn', cap.cap_yuan > 0 && cap.left_yuan <= 0);
    $('#adm-cap-yuan').placeholder = cap.card_yuan ? '卡种默认 ' + cap.card_yuan : '如 30';
    if (cap.override_yuan != null) $('#adm-cap-yuan').value = cap.override_yuan;
  };
  admApi('/api/membership/users/' + u.id + '/llm-cap').then(d => showCap(d.cap))
    .catch(e => { const out = $('#adm-cap-now'); if (out) out.textContent = '读取失败：' + e.message; });
  onSubmit('#adm-llmcap', async () => {
    const yuan = num('#adm-cap-yuan');
    const text = yuan == null ? '恢复按卡种默认上限' : '把每月平台模型上限设为 ' + fmtMoney(yuan);
    if (!confirm('为 ' + (u.nickname || '用户 #' + u.id) + ' ' + text + '？')) return;
    try {
      const d = await admApi('/api/membership/users/' + u.id + '/llm-cap', { method: 'POST',
        body: JSON.stringify({ yuan, note: $('#adm-cap-note').value.trim() }) });
      showCap(d.cap);
      toast(yuan == null ? '已恢复默认上限' : '已设置上限 ' + fmtMoney(yuan));
    } catch (e) { toast('设置失败：' + e.message, true); }
  });
  onSubmit('#adm-adjust', async () => {
    const delta = num('#adm-adj');
    const reason = $('#adm-adj-why').value.trim();
    if (!delta) { toast('请填写调整数额', true); return; }
    if (!reason) { toast('调整积分必须填写原因', true); return; }
    try {
      await admApi('/api/membership/users/' + u.id + '/adjust', { method: 'POST', body: JSON.stringify({ delta, reason }) });
      await refresh('积分已调整 ' + (delta > 0 ? '+' : '') + delta);
    } catch (e) { toast('调整失败：' + e.message, true); }
  });
  $('#adm-inv-go').onclick = async event => {
    const button = event.currentTarget;
    const card = selectedCard();
    if (!card) return;
    button.disabled = true;
    try {
      const r = await admApi('/api/membership/invites', { method: 'POST',
        body: JSON.stringify({ card: card.code, note: u.nickname }) });
      if (!drawer.isConnected || selectedCard() !== card) return;
      invite.value = location.origin + r.invite.link;
      invite.hidden = false;
      try { await navigator.clipboard.writeText(invite.value); toast('邀请链接已复制'); }
      catch (_) { invite.select(); toast('链接已生成，请手动复制'); }
    } catch (e) { toast('生成失败：' + e.message, true); }
    finally {
      button.disabled = false;
      if (button.isConnected && document.activeElement === document.body) button.focus({ preventScroll: true });
    }
  };
  $$('[data-revoke]', g).forEach((b) => {
    b.onclick = async () => {
      if (!confirm('作废这笔额度？剩余部分立即清零，不可撤销。')) return;
      try { await admApi('/api/rewards/grants/' + b.dataset.revoke + '/revoke', { method: 'POST' }); await refresh('已作废'); }
      catch (e) { toast('作废失败：' + e.message, true); }
    };
  });
  $$('[data-refund]', g).forEach((b) => {
    b.onclick = async () => {
      if (!confirm('退款并回收这笔订单对应的额度？微信支付的订单会原路退回微信零钱。')) return;
      const reason = prompt('退款原因（会写进通知与审计，可留空）：', '');
      if (reason === null) return;
      try {
        const r = await admApi('/api/admin/console/orders/' + b.dataset.refund + '/refund', { method: 'POST',
          body: JSON.stringify({ reason, revoke: true }) });
        await refresh(r && r.result && r.result.wechat_refund ? '已退款并原路退回微信' : '已退款');
      } catch (e) { toast('退款失败：' + e.message, true); }
    };
  });
  onSubmit('#adm-notify', async () => {
    const title = $('#adm-msg-title').value.trim();
    if (!title) { toast('标题不能为空', true); return; }
    try {
      await admApi('/api/admin/console/users/' + u.id + '/notify', { method: 'POST',
        body: JSON.stringify({ title, body: $('#adm-msg-body').value.trim(), targets: ['all'] }) });
      toast('已发送');
      if (drawer.isConnected) $('#adm-notify').reset();
    } catch (e) { toast('发送失败：' + e.message, true); }
  });
  $('#adm-pwd').onclick = () => {
    if (typeof sResetPwd === 'function') sResetPwd(u.id, u.nickname);
    else toast('重置密码组件未加载，请刷新页面', true);
  };
  $('#adm-status').onclick = async () => {
    const to = u.status === 'disabled' ? 'active' : 'disabled';
    if (to === 'disabled' && !confirm('停用 ' + u.nickname + '？会立即让他的所有登录失效。')) return;
    try {
      await admApi('/api/admin/console/users/' + u.id + '/status?status=' + to, { method: 'POST' });
      await refresh(to === 'disabled' ? '已停用' : '已恢复');
    } catch (e) { toast('操作失败：' + e.message, true); }
  };
}
