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

/* ---------------- 顶部概况 ---------------- */
function paintOverview() {
  const o = AdmState.overview || {};
  const rev = AdmState.revenue || {};
  const rows = AdmState.rows || [];
  const members = rows.filter((r) => r.card_days_left > 0).length;
  const soon = rows.filter((r) => r.card_days_left > 0 && r.card_days_left <= 7).length;
  const empty = rows.filter((r) => (Number(r.member) || 0) + (Number(r.points) || 0) <= 0).length;
  const cards = [
    { k: '用户', v: fmtBig(o.users), s: '7 日活跃 ' + (o.active_7d || 0) + ' 人' },
    { k: '会员中', v: members, s: soon ? soon + ' 人 7 天内到期' : '暂无即将到期', warn: soon > 0 },
    { k: '额度用完', v: empty, s: empty ? '智能体任务已暂停，可充值' : '所有人都有余额', warn: empty > 0 },
    { k: '净收入', v: fmtMoney(rev.net_amount), s: '已退 ' + fmtMoney(rev.refund_amount) },
    { k: '智能体消耗', v: fmtBig(o.compute_spent), s: '任务 ' + (o.tasks || 0) + ' 个' },
  ];
  const usage = AdmState.modelUsage;
  if (usage) {
    const budget = usage.month_budget_yuan;
    cards.push({
      k: '本月模型成本（含估算）',
      v: fmtMoney(usage.month_spent_yuan),
      s: budget ? '已预留 ' + fmtMoney(usage.month_reserved_yuan) + ' · 预算 ' + fmtMoney(budget) : '月预算未配置',
      warn: !budget || usage.month_spent_yuan + usage.month_reserved_yuan >= budget,
    });
  }
  const host = $('#adm-kpi');
  if (!host) return;
  host.innerHTML = cards.map((c) => '<div class="adm2-kpi' + (c.warn ? ' warn' : '') + '">'
    + '<span>' + esc(c.k) + '</span><b>' + esc(c.v) + '</b><small>' + esc(c.s) + '</small></div>').join('');
}
/* ---------------- 用户列表 ---------------- */
function paintUsers() {
  const host = $('#adm-users');
  if (!host) return;
  const rows = AdmState.rows || [];
  if (!rows.length) {
    host.innerHTML = '<div class="adm-empty">没有匹配的用户。'
      + (AdmState.keyword ? '换个关键词试试。' : '点「新建账号」开通第一位用户。') + '</div>';
    return;
  }
  const head = '<div class="adm2-tr adm2-th"><div>用户</div><div>会员</div>'
    + '<div class="num">会员额度</div><div class="num">积分</div><div class="num">已消耗</div>'
    + '<div>最近活跃</div><div></div></div>';
  const body = rows.map((r) => {
    const out = (Number(r.member) || 0) + (Number(r.points) || 0) <= 0;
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
      + '<div class="r"><button class="btn sm" data-open="' + r.id + '">管理</button></div></div>';
  }).join('');
  host.innerHTML = '<div class="adm2-table">' + head + body + '</div>';
  $$('#adm-users [data-open]').forEach((b) => { b.onclick = () => openUser(Number(b.dataset.open)); });
  const c = $('#adm-count');
  if (c) c.textContent = '共 ' + rows.length + ' 位用户';
}
/* ---------------- 用户详情抽屉 ----------------
 * 顺序：看状态 → 开卡 / 充值 / 调整 → 发邀请 → 查明细 → 账号操作。 */
function paintDrawer(d) {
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
  g.innerHTML = '<div class="adm-drawer-mask" id="adm-mask"></div>'
    + '<aside class="adm-drawer-card adm2-drawer" role="dialog" aria-modal="true" aria-label="用户详情">'
    + '<header class="adm2-dh">' + admAvatar(row.avatar || u.avatar, u.nickname, 48)
    + '<div><h3>' + esc(u.nickname) + '</h3><small>#' + u.id
    + (u.phone_tail ? ' · 手机尾号 ' + esc(u.phone_tail) : '') + (u.email ? ' · ' + esc(u.email) : '')
    + ' · 注册于 ' + fmtWhen(u.created_at).slice(0, 10) + '</small>'
    + '<p>' + admCardChip(row) + (off ? ' <span class="adm-badge err">已停用</span>' : '') + '</p></div>'
    + '<button class="adm-x" id="adm-close" aria-label="关闭">×</button></header>'

    + '<div class="adm2-stats" id="adm-mb-stats">'
    + '<div><span>会员额度</span><b>' + fmtBig(row.member || 0) + '</b></div>'
    + '<div><span>积分</span><b>' + fmtBig(row.points != null ? row.points : u.compute) + '</b></div>'
    + '<div><span>GPU 额度</span><b>' + (ent.gpu_hours || 0) + '</b></div>'
    + '<div><span>累计消耗</span><b>' + fmtBig(use.compute_spent || 0) + '</b></div></div>'

    + '<section class="adm2-sec"><h4><em>1</em>开卡 / 续费</h4>'
    + '<div class="adm2-cards">' + cards
      .map((card, i) => '<label class="adm2-card"><input type="radio" name="adm-card" value="' + esc(card.code) + '"'
        + (i === 0 ? ' checked' : '') + '><b>' + esc(card.name) + '</b><span>' + fmtMoney(card.price)
        + ' · ' + Number(card.days) + ' 天</span></label>').join('')
    + '</div><div class="adm-form"><input id="adm-card-paid" type="number" min="0" step="0.01" placeholder="实收金额（不填按标价）">'
    + '<input id="adm-card-note" placeholder="备注，如 微信收款"><button class="btn primary" id="adm-card-go">开通</button></div>'
    + '<p class="adm-hint">已有卡时从当前到期日往后接，不覆盖剩余天数。</p></section>'

    + '<section class="adm2-sec"><h4><em>2</em>充值积分</h4><div class="adm-form">'
    + '<input id="adm-pt" type="number" min="1" step="1" placeholder="积分数，永久有效">'
    + '<input id="adm-pt-paid" type="number" min="0" step="0.01" placeholder="实收金额">'
    + '<input id="adm-pt-note" placeholder="备注"><button class="btn primary" id="adm-pt-go">充值</button></div>'
    + '<details class="adm2-more"><summary>调整积分（纠错、补偿）</summary><div class="adm-form">'
    + '<input id="adm-adj" type="number" step="1" placeholder="可为负数"><input id="adm-adj-why" placeholder="原因（必填）">'
    + '<button class="btn" id="adm-adj-go">调整</button></div></details></section>'

    + '<section class="adm2-sec"><h4><em>3</em>发卡种邀请链接</h4><div class="adm-form">'
    + '<select id="adm-inv-card">' + cards.map((card) => '<option value="' + esc(card.code) + '">'
      + esc(card.name) + '</option>').join('') + '</select><button class="btn" id="adm-inv-go">生成并复制</button>'
    + '<input id="adm-inv-link" readonly placeholder="链接会显示在这里"></div>'
    + '<p class="adm-hint">对方打开链接能看到三种卡的价格和你的微信，付款后回来这里开卡。</p></section>'

    + '<section class="adm2-sec"><h4>额度明细</h4>' + grants + '</section>'
    + '<section class="adm2-sec"><h4>收款记录</h4>' + orders + '</section>'
    + '<section class="adm2-sec"><h4>流水</h4>' + ledger + '</section>'
    + '<section class="adm2-sec"><h4>操作记录</h4><div class="adm-act-list">' + paintActivity(d.activity || []) + '</div></section>'

    + '<section class="adm2-sec adm2-acct"><h4>账号</h4><div class="adm-form">'
    + '<input id="adm-msg-title" placeholder="通知标题"><input id="adm-msg-body" placeholder="正文">'
    + '<button class="btn" id="adm-msg-send">发站内通知</button></div>'
    + '<div class="adm-form"><button class="btn ghost" id="adm-pwd">重置密码</button>'
    + '<button class="btn ' + (off ? '' : 'danger') + '" id="adm-status">' + (off ? '恢复账号' : '停用账号') + '</button></div>'
    + '</section></aside>';

  bindDrawer(u);
}

function bindDrawer(u) {
  const g = $('#adm-drawer');
  $('#adm-close').onclick = closeDrawer;
  $('#adm-mask').onclick = closeDrawer;
  const num = (id) => { const v = $(id).value.trim(); return v === '' ? null : Number(v); };
  const refresh = async (msg) => { toast(msg); await reload(); await openUser(u.id); };

  $('#adm-card-go').onclick = async () => {
    const card = (g.querySelector('input[name="adm-card"]:checked') || {}).value || 'month';
    const label = { month: '月卡', quarter: '季卡', year: '年卡' }[card];
    if (!confirm('给 ' + u.nickname + ' 开通' + label + '？')) return;
    try {
      const r = await admApi('/api/membership/users/' + u.id + '/card', { method: 'POST',
        body: JSON.stringify({ card, paid: num('#adm-card-paid'), note: $('#adm-card-note').value.trim() }) });
      await refresh(label + '已开通，有效期至 ' + new Date(r.result.until * 1000).toLocaleDateString('zh-CN'));
    } catch (e) { toast('开卡失败：' + e.message, true); }
  };
  $('#adm-pt-go').onclick = async () => {
    const points = num('#adm-pt');
    if (!points || points <= 0) { toast('请填写充值积分', true); return; }
    try {
      await admApi('/api/membership/users/' + u.id + '/recharge', { method: 'POST',
        body: JSON.stringify({ points, paid: num('#adm-pt-paid') || 0, note: $('#adm-pt-note').value.trim() }) });
      await refresh('已充值 ' + points + ' 积分');
    } catch (e) { toast('充值失败：' + e.message, true); }
  };
  $('#adm-adj-go').onclick = async () => {
    const delta = num('#adm-adj');
    const reason = $('#adm-adj-why').value.trim();
    if (!delta) { toast('请填写调整数额', true); return; }
    if (!reason) { toast('调整积分必须填写原因', true); return; }
    try {
      await admApi('/api/membership/users/' + u.id + '/adjust', { method: 'POST', body: JSON.stringify({ delta, reason }) });
      await refresh('积分已调整 ' + (delta > 0 ? '+' : '') + delta);
    } catch (e) { toast('调整失败：' + e.message, true); }
  };
  $('#adm-inv-go').onclick = async () => {
    try {
      const r = await admApi('/api/membership/invites', { method: 'POST',
        body: JSON.stringify({ card: $('#adm-inv-card').value, note: u.nickname }) });
      const link = location.origin + r.invite.link;
      $('#adm-inv-link').value = link;
      try { await navigator.clipboard.writeText(link); toast('邀请链接已复制'); }
      catch (_) { $('#adm-inv-link').select(); toast('链接已生成，请手动复制'); }
    } catch (e) { toast('生成失败：' + e.message, true); }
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
      if (!confirm('退款并回收这笔订单对应的额度？')) return;
      const reason = prompt('退款原因（会写进通知与审计，可留空）：', '') || '';
      try {
        await admApi('/api/admin/console/orders/' + b.dataset.refund + '/refund', { method: 'POST',
          body: JSON.stringify({ reason, revoke: true }) });
        await refresh('已退款');
      } catch (e) { toast('退款失败：' + e.message, true); }
    };
  });
  $('#adm-msg-send').onclick = async () => {
    const title = $('#adm-msg-title').value.trim();
    if (!title) { toast('标题不能为空', true); return; }
    try {
      await admApi('/api/admin/console/users/' + u.id + '/notify', { method: 'POST',
        body: JSON.stringify({ title, body: $('#adm-msg-body').value.trim(), targets: ['all'] }) });
      toast('已发送');
      $('#adm-msg-title').value = ''; $('#adm-msg-body').value = '';
    } catch (e) { toast('发送失败：' + e.message, true); }
  };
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
