/* 管理后台：谁用了多少、钱交了没、给谁发什么、发通知。
 *
 * 设计口径
 * --------
 * 1. **一屏一个用户**。运营真正看的是"这个人交没交钱、用了多少、要不要给他加点额度"，
 *    所以主表是用户行，不是订单行也不是日志行。订单、发放、流水都是点开某个人之后的事。
 * 2. **写操作立刻回读**。发完额度不刷新页面，而是把该用户的用量块重新拉一遍——
 *    否则管理员会怀疑"到底发没发出去"，然后再点一次，变成发两次。
 * 3. **危险动作要确认**。退款、停用、降级都弹确认框，且标题写明后果
 *    （"会回收 12 万算力"），不是一句"确定吗"。
 * 4. 数字一律走 `fmtMoney` / `fmtNum`，不在模板里各自 toFixed，
 *    否则同一个金额在两张卡上显示成两种精度。
 */
'use strict';

const AdmState = {
  rows: [],
  overview: null,
  revenue: null,
  plans: [],
  keyword: '',
  detail: null,     // 当前展开的用户详情
  tab: 'users',     // users | orders | push | audit
  orders: [],
  audit: [],
  integrations: null,
  busy: false,
};

/* FastAPI 把错误放在 detail 里；全局 api() 只读 error，会退化成 "500 Internal Server Error"。
 * 管理台每个操作都要给人话报错（"订单已退款"、"不能停用自己"），所以单独包一层。 */
async function admApi(path, opts) {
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

function fmtMoney(v) {
  const n = Number(v || 0);
  return '¥' + n.toFixed(2);
}

function fmtBig(v) {
  const n = Number(v || 0);
  if (Math.abs(n) >= 10000) return (n / 10000).toFixed(1) + ' 万';
  return String(Math.round(n));
}

function fmtWhen(sec) {
  if (!sec) return '—';
  const d = new Date(sec * 1000);
  const p = (x) => String(x).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

function fmtAgo(sec) {
  if (!sec) return '从未';
  const diff = Math.max(0, Date.now() / 1000 - sec);
  if (diff < 3600) return Math.max(1, Math.round(diff / 60)) + ' 分钟前';
  if (diff < 86400) return Math.round(diff / 3600) + ' 小时前';
  if (diff < 86400 * 30) return Math.round(diff / 86400) + ' 天前';
  return fmtWhen(sec).slice(0, 10);
}

function planBadge(code) {
  const p = AdmState.plans.find((x) => x.code === code);
  const name = p ? p.name : (code === 'free' ? 'Free' : code);
  const cls = code === 'free' ? 'g' : 'b';
  return '<span class="adm-badge ' + cls + '">' + esc(name) + '</span>';
}

function payerBadge(r) {
  if (r.payer) return '<span class="adm-badge ok">已付费 ' + fmtMoney(r.paid_amount) + '</span>';
  if (r.pending_orders) return '<span class="adm-badge warn">待付款</span>';
  return '<span class="adm-badge g">未付费</span>';
}

/* ---------------- 顶部数字 ---------------- */
function paintOverview() {
  const o = AdmState.overview || {};
  const rev = AdmState.revenue || {};
  const cards = [
    { k: '用户总数', v: fmtBig(o.users), s: `7 日活跃 ${o.active_7d || 0} · 30 日 ${o.active_30d || 0}` },
    { k: '付费用户', v: fmtBig(o.payers), s: `付费率 ${o.paying_rate || 0}% · 退款 ${o.refunds || 0} 单` },
    { k: '净收入', v: fmtMoney(rev.net_amount), s: `毛收入 ${fmtMoney(rev.gross_amount)} · 已退 ${fmtMoney(rev.refund_amount)}（${rev.refund_orders || 0} 单）`, hot: true },
    { k: '待收款', v: fmtMoney(rev.pending_amount), s: `${rev.pending_orders || 0} 单待核销` },
    { k: '算力消耗', v: fmtBig(o.compute_spent), s: `任务 ${o.tasks || 0} 个 · GPU ${o.gpu_hours || 0} h` },
    { k: '额度告警', v: (o.low_compute || 0) + (o.zero_compute || 0), s: `算力见底 ${o.low_compute || 0} · 归零 ${o.zero_compute || 0}`, warn: true },
  ];
  const host = $('#adm-kpi');
  if (!host) return;
  host.innerHTML = cards.map((c) => ''
    + '<div class="adm-kpi' + (c.hot ? ' hot' : '') + (c.warn ? ' warn' : '') + '">'
    + '<div class="k">' + esc(c.k) + '</div>'
    + '<div class="v">' + esc(c.v) + '</div>'
    + '<div class="s">' + esc(c.s) + '</div></div>').join('');
}

/* ---------------- 用户主表 ---------------- */
function paintUsers() {
  const host = $('#adm-users');
  if (!host) return;
  const rows = AdmState.rows;
  if (!rows.length) {
    host.innerHTML = '<div class="adm-empty">没有匹配的用户。'
      + (AdmState.keyword ? '换个关键词试试。' : '等第一位用户注册后这里会出现。') + '</div>';
    return;
  }
  const head = '<div class="adm-tr adm-th">'
    + '<div>用户</div><div>套餐</div><div>付费</div><div class="num">算力</div>'
    + '<div class="num">已消耗</div><div class="num">任务</div>'
    + '<div class="num">GPU h</div><div>最近活跃</div><div></div></div>';
  const body = rows.map((r) => {
    const st = r.status === 'disabled' ? '<span class="adm-badge err">已停用</span>' : '';
    const low = r.compute < 500 ? ' low' : '';
    return '<div class="adm-tr" data-uid="' + r.id + '">'
      + '<div class="adm-user"><b>' + esc(r.nickname) + '</b>'
      // 昵称本身就是「管理员」时不再加角色徽标，避免「管理员 管理员」
      + (r.role === 'admin' && r.nickname !== '管理员' ? ' <span class="adm-badge b">管理员</span>' : '')
      + st
      + '<small>#' + r.id + (r.phone_tail ? ' · …' + esc(r.phone_tail) : '')
      + (r.email ? ' · ' + esc(r.email) : '') + '</small></div>'
      + '<div>' + planBadge(r.plan) + '</div>'
      + '<div>' + payerBadge(r) + '</div>'
      + '<div class="num' + low + '">' + fmtBig(r.compute) + '</div>'
      + '<div class="num">' + fmtBig(r.compute_spent) + '</div>'
      + '<div class="num">' + (r.tasks || 0)
      + (r.tasks_failed ? '<small class="err"> 失败 ' + r.tasks_failed + '</small>' : '') + '</div>'
      + '<div class="num">' + (r.gpu_hours || 0) + '</div>'
      + '<div class="adm-ago">' + fmtAgo(r.last_active) + '</div>'
      + '<div><button class="btn sm" data-open="' + r.id + '">管理</button></div>'
      + '</div>';
  }).join('');
  host.innerHTML = '<div class="adm-table">' + head + body + '</div>';

  $$('#adm-users [data-open]').forEach((b) => {
    b.onclick = () => openUser(Number(b.dataset.open));
  });
}

/* ---------------- 新建账号 ----------------
 * 管理员可直接建号，门户自助注册由「注册与邮件」控制。
 *
 * 三个字段的组合是刻意的：
 *   套餐(plan)    → 决定权限上限：并发数、上传大小、磁盘配额、套餐身份
 *   算力(compute) → 决定这次给多少余额，与套餐无关（Pro 也能只给 5000）
 *   有效期(days)  → 算力按月发放的业务习惯，30 天是默认；0 表示永久
 *
 * 提交成功后不刷新整页，只把用户列表拉一遍——管理员刚建完号，最想看的是
 * "这个人有没有出现在列表里、套餐对不对"。整页重绘会丢掉他刚输的筛选词。
 */
async function paintNewUserForm() {
  const host = $('#adm-newuser-form');
  if (!host) return;
  if (!host.hidden) { host.hidden = true; host.innerHTML = ''; return; }

  let cards;
  try {
    const response = await admApi('/api/membership/cards');
    cards = response.cards || [];
  } catch (e) {
    host.hidden = true;
    toast('读取会员卡目录失败：' + e.message, true);
    return;
  }
  const cardOptions = [['', '不开卡'], ...cards.map((c) => [c.code,
    `${c.name} · ¥${c.price} · ${c.days} 天`])];

  host.innerHTML = `
    <div class="adm-create">
      <div class="adm-create-head">
        <b>新建账号</b>
        <span class="adm-hint">仅管理员可用。创建后用户即可用此手机号/邮箱 + 密码登录。</span>
      </div>
      <div class="adm-create-grid">
        <label>手机号<input id="nu-phone" inputmode="tel" placeholder="11 位手机号"></label>
        <label>邮箱<input id="nu-email" type="email" placeholder="name@example.com"></label>
        <label>昵称<input id="nu-nick" placeholder="留空则自动生成"></label>
        <label>初始密码<input id="nu-pwd" type="password" placeholder="至少 6 位，请转告本人"></label>
        <label>会员卡
          <select id="nu-card">
            ${cardOptions.map(([k, n]) => `<option value="${k}">${esc(n)}</option>`).join('')}
          </select>
        </label>
        <label>赠送积分
          <input id="nu-compute" type="number" min="0" step="1000" value="0" placeholder="如 30000">
        </label>
        <label>GPU 额度
          <input id="nu-gpu" type="number" min="0" step="1" value="0">
        </label>
        <label>积分有效期（天）
          <input id="nu-days" type="number" min="0" step="1" value="30">
        </label>
      </div>
      <p class="adm-hint" id="nu-tip">开卡后会员额度按期发放：过期作废。积分永久有效。</p>
      <div class="adm-create-act">
        <button class="btn primary" id="nu-submit">创建账号</button>
        <button class="btn ghost" id="nu-cancel">取消</button>
      </div>
    </div>`;

  host.hidden = false;

  const cardSel = $('#nu-card');
  if (cardSel) {
    cardSel.onchange = () => {
      const tip = $('#nu-tip');
      if (!tip) return;
      tip.textContent = cardSel.value
        ? cardSel.selectedOptions[0].text
          + '：会员额度按期发放，用完再充值积分。'
        : '不开卡：只有手动赠送的积分可用。';
    };
  }

  $('#nu-cancel').onclick = () => paintNewUserForm();

  $('#nu-submit').onclick = async () => {
    const btn = $('#nu-submit');
    const phone = $('#nu-phone').value.trim();
    const email = $('#nu-email').value.trim();
    const pwd = $('#nu-pwd').value;
    if (!phone && !email) { toast('手机号与邮箱至少填一个', true); return; }
    if (pwd.length < 6) { toast('密码至少 6 位', true); return; }

    const card = cardSel ? cardSel.value : '';
    const compute = Number($('#nu-compute').value || 0);
    const gpu = Number($('#nu-gpu').value || 0);
    const days = Number($('#nu-days').value || 0);
    const cardName = (cardOptions.find(([k]) => k === card) || ['', '不开卡'])[1];

    if (!confirm(`确认创建账号？\n\n`
      + `身份：${phone || email}\n会员卡：${cardName}\n`
      + `赠送：${fmtBig(compute)} 积分 · ${gpu} GPU 额度（${days || '永久'}）\n\n`
      + `密码请转告本人，创建后不会再显示。`)) return;

    btn.disabled = true;
    try {
      const d = await admApi('/api/admin/console/users', {
        method: 'POST',
        body: JSON.stringify({
          phone, email, password: pwd, nickname: $('#nu-nick').value.trim(),
          plan: 'free', compute, gpu_hours: gpu, days,
        }),
      });
      const uid = (d.user || {}).id;
      let extra = '';
      if (uid && card) {
        try {
          const r = await admApi('/api/membership/users/' + uid + '/card', {
            method: 'POST', body: JSON.stringify({ card, note: '建号时开通' }) });
          extra = '，' + cardName + ' 至 '
            + new Date(r.result.until * 1000).toLocaleDateString('zh-CN');
        } catch (e) { toast('账号已建，但开卡失败：' + e.message, true); }
      }
      toast(`已创建 #${uid} ${(d.user || {}).nickname || ''}${extra}`);
      if (d.warnings && d.warnings.length) toast(d.warnings.join('；'), true);
      // 收起表单并刷新列表；筛选词保持不变
      const host2 = $('#adm-newuser-form');
      if (host2) { host2.hidden = true; host2.innerHTML = ''; }
      await reload();
      const c = $('#adm-count');
      if (c) c.textContent = `共 ${AdmState.rows.length} 位用户`;
    } catch (e) {
      toast('创建失败：' + e.message, true);
    } finally {
      btn.disabled = false;
    }
  };
}

/* ---------------- 用户详情抽屉 ---------------- */
async function openUser(uid) {
  try {
    const [d, cardResult] = await Promise.all([
      admApi('/api/admin/console/users/' + uid), admApi('/api/membership/cards'),
    ]);
    d.cards = cardResult.cards || [];
    AdmState.detail = d;
    paintDrawer(d);
  } catch (e) {
    toast('读取用户失败：' + e.message, true);
  }
}

function paintDrawer(d) {
  const u = d.user;
  const g = $('#adm-drawer');
  if (!g) return;
  const use = d.usage || {};
  const ent = d.entitlements || {};
  const stats = [
    ['套餐', planBadge(u.plan)],
    ['状态', u.status === 'disabled' ? '<span class="adm-badge err">已停用</span>'
      : '<span class="adm-badge ok">正常</span>'],
    ['算力余额', fmtBig(u.compute)],
    ['累计消耗', fmtBig(use.compute_spent || 0)],
    ['累计获得', fmtBig(use.compute_gained || 0)],
    ['任务数', (use.tasks || 0) + (use.tasks_failed ? `（失败 ${use.tasks_failed}）` : '')],
    ['步骤数', use.steps || 0],
    ['产出文件', use.artifacts || 0],
    ['GPU 额度', (ent.gpu_hours || 0) + ' h'],
    ['模型调用', fmtBig(ent.model_calls || 0)],
    ['已付金额', fmtMoney(use.paid_amount || (d.orders_summary || {}).paid_amount)],
    ['注册时间', fmtWhen(u.created_at)],
  ];
  const orders = (d.orders || []).map((o) => {
    const st = { paid: '已支付', pending: '待支付', cancelled: '已取消', refunded: '已退款' }[o.status] || o.status;
    const cls = { paid: 'ok', pending: 'warn', refunded: 'err' }[o.status] || 'g';
    const action = o.status === 'pending'
      ? `<button class="btn sm" data-pay="${o.id}">核销收款</button>`
      : (o.status === 'paid' ? `<button class="btn sm danger" data-refund="${o.id}">退款</button>` : '');
    return `<div class="adm-li">
      <div><b>${esc(o.plan_code)} · ${o.cycle === 'year' ? '年付' : '月付'}</b>
        <small>${esc(o.order_no)} · ${fmtWhen(o.paid_at || o.created_at)}</small></div>
      <div class="adm-li-r"><span class="adm-badge ${cls}">${st}</span>
        <b>${fmtMoney(o.amount)}</b>${action}</div></div>`;
  }).join('') || '<div class="adm-empty">还没有订单</div>';

  const grants = (d.grants || []).slice(0, 12).map((x) => {
    const unit = { compute: '算力', gpu: 'GPU h', model: '模型调用' }[x.kind] || x.kind;
    const exp = x.expires_at ? (x.expired ? '已过期' : `剩 ${x.days_left} 天`) : '永久';
    return `<div class="adm-li">
      <div><b>${unit} ${x.amount}</b><small>${esc(x.note || '—')} · ${fmtWhen(x.created_at)}</small></div>
      <div class="adm-li-r"><span class="adm-badge ${x.expired ? 'g' : 'ok'}">剩余 ${x.remaining}</span>
        <small>${exp}</small>
        ${x.expired ? '' : `<button class="btn sm ghost" data-revoke="${x.id}">作废</button>`}</div></div>`;
  }).join('') || '<div class="adm-empty">还没有发放记录</div>';

  const ledger = (d.ledger || []).slice(0, 15).map((l) => {
    const sign = l.delta > 0 ? '+' : '';
    const cls = l.delta > 0 ? 'ok' : (l.delta < 0 ? 'err' : 'g');
    return `<div class="adm-li slim">
      <div><span class="adm-badge ${cls}">${sign}${l.delta}</span>
        ${esc(l.note || l.kind)}<small>${fmtWhen(l.created_at)} · 余额 ${l.balance_after}</small></div></div>`;
  }).join('') || '<div class="adm-empty">还没有流水</div>';

  g.innerHTML = `
  <div class="adm-drawer-mask" id="adm-mask"></div>
  <div class="adm-drawer-card">
    <header>
      <div>
        <h3>${esc(u.nickname)}<small>#${u.id}${u.phone_tail ? ' · …' + esc(u.phone_tail) : ''}${u.email ? ' · ' + esc(u.email) : ''}</small></h3>
      </div>
      <button class="adm-x" id="adm-close" aria-label="关闭">×</button>
    </header>

    <div class="adm-grid">${stats.map(([k, v]) =>
      `<div><span>${esc(k)}</span><b>${v}</b></div>`).join('')}</div>

    <section class="adm-member">
      <h4>会员与积分 <small id="adm-mb-sum">读取中…</small></h4>
      <div class="adm-form">
        <select id="adm-card">
          ${(d.cards || []).map((card) => `<option value="${esc(card.code)}">${esc(card.name)} · ${fmtMoney(card.price)} · ${Number(card.days)} 天</option>`).join('')}
        </select>
        <input id="adm-card-paid" type="number" min="0" step="0.01" placeholder="实收金额（不填按标价）" />
        <input id="adm-card-note" placeholder="备注，如：微信收款" />
        <button class="btn primary" id="adm-card-go">开卡 / 续费</button>
      </div>
      <div class="adm-form">
        <input id="adm-pt" type="number" min="1" step="1" placeholder="充值积分（永久有效）" />
        <input id="adm-pt-paid" type="number" min="0" step="0.01" placeholder="实收金额" />
        <input id="adm-pt-note" placeholder="备注" />
        <button class="btn" id="adm-pt-go">充值积分</button>
      </div>
      <div class="adm-form">
        <input id="adm-adj" type="number" step="1" placeholder="调整积分（可为负）" />
        <input id="adm-adj-why" placeholder="原因（必填）" />
        <button class="btn ghost" id="adm-adj-go">调整</button>
      </div>
      <div class="adm-form">
        <select id="adm-inv-card">
          ${(d.cards || []).map((card) => `<option value="${esc(card.code)}">${esc(card.name)}邀请</option>`).join('')}
        </select>
        <button class="btn ghost" id="adm-inv-go">生成邀请链接</button>
        <input id="adm-inv-link" readonly placeholder="生成后在这里复制" />
      </div>
      <p class="adm-hint">只有平台智能体任务扣费：先扣会员额度（每 30 天一期，过期作废），再扣积分。
        续费接在当前卡到期日之后。用户用自己的大模型 Key 时不扣。</p>
    </section>

    <section>
      <h4>分配资源</h4>
      <div class="adm-form">
        <select id="adm-kind">
          <option value="compute">算力</option>
          <option value="gpu">GPU 额度</option>
          <option value="model">模型调用次数</option>
        </select>
        <input id="adm-amount" type="number" min="1" step="1" placeholder="数量" />
        <input id="adm-days" type="number" min="0" step="1" placeholder="有效天数（0=永久）" />
        <input id="adm-note" placeholder="说明（会写进流水与通知）" />
        <button class="btn primary" id="adm-grant">发放</button>
      </div>
      <p class="adm-hint">算力进余额、永久有效；GPU 与模型额度是限时授权，到期自动失效。
        发放会同时写流水、留发放记录、给对方发一条站内通知。</p>
    </section>

    <section>
      <h4>VIP 权限</h4>
      <div class="adm-form">
        <select id="adm-plan">
          <option value="free">Free（免费）</option>
          ${AdmState.plans.map((p) => `<option value="${p.code}">${esc(p.name)} · ¥${p.price_month}/月</option>`).join('')}
        </select>
        <input id="adm-plan-note" placeholder="变更说明（可留空）" />
        <button class="btn" id="adm-setplan">变更套餐</button>
        <button class="btn ${u.status === 'disabled' ? '' : 'danger'}" id="adm-status">
          ${u.status === 'disabled' ? '恢复账号' : '停用账号'}</button>
      </div>
      <p class="adm-hint">变更套餐只改身份，不动额度——要补额度请用上面的「分配资源」。
        停用会立即踢掉该用户所有已登录会话。</p>
    </section>

    <section>
      <h4>订单 <small>${(d.orders || []).length} 笔</small></h4>
      ${orders}
      <div class="adm-form dense">
        <select id="adm-newplan">
          ${AdmState.plans.map((p) => `<option value="${p.code}">${esc(p.name)}</option>`).join('')}
        </select>
        <select id="adm-newcycle"><option value="month">月付</option><option value="year">年付</option></select>
        <button class="btn ghost" id="adm-neworder">代下单</button>
      </div>
    </section>

    <section><h4>发放记录 <small>${(d.grants || []).length} 条</small></h4>${grants}</section>
    <section><h4>算力流水</h4>${ledger}</section>

    <section>
      <h4>操作记录 <small>${(d.activity || []).length} 条</small></h4>
      <div class="adm-hint" style="margin:0 0 8px">登录、任务、订单、算力变动、工单、开票，按时间倒序。</div>
      <div id="adm-act" class="adm-act-list">${paintActivity(d.activity || [])}</div>
    </section>

    <section>
      <h4>单独通知</h4>
      <div class="adm-form">
        <input id="adm-msg-title" placeholder="标题" />
        <input id="adm-msg-body" placeholder="正文" />
        <button class="btn" id="adm-msg-send">发送</button>
      </div>
    </section>
  </div>`;

  $('#adm-close').onclick = closeDrawer;
  $('#adm-mask').onclick = closeDrawer;

  // ---- 会员与积分 ----
  const mbPaint = (b) => {
    const s = $('#adm-mb-sum');
    if (!s || !b) return;
    const until = b.card_until ? new Date(b.card_until * 1000).toLocaleDateString('zh-CN') : '';
    s.textContent = '会员额度 ' + fmtBig(b.member) + ' · 积分 ' + fmtBig(b.points)
      + (until ? ' · 卡到期 ' + until + '（剩 ' + b.card_days_left + ' 天）' : ' · 未开卡');
  };
  admApi('/api/membership/users/' + u.id).then((r) => mbPaint(r.balance))
    .catch(() => { const s = $('#adm-mb-sum'); if (s) s.textContent = '读取失败'; });
  const num = (id) => { const v = $(id).value.trim(); return v === '' ? null : Number(v); };
  const after = async (r, msg) => { toast(msg); mbPaint(r.result && r.result.balance); await reload(); };

  $('#adm-card-go').onclick = async () => {
    const card = $('#adm-card').value;
    const label = $('#adm-card').selectedOptions[0].textContent;
    if (!confirm(`给 ${u.nickname} 开通 ${label}？\n已有卡时从当前到期日往后续。`)) return;
    try {
      const r = await admApi(`/api/membership/users/${u.id}/card`, { method: 'POST',
        body: JSON.stringify({ card, paid: num('#adm-card-paid'), note: $('#adm-card-note').value.trim() }) });
      await after(r, '已开通，有效期至 ' + new Date(r.result.until * 1000).toLocaleDateString('zh-CN'));
    } catch (e) { toast('开卡失败：' + e.message, true); }
  };
  $('#adm-pt-go').onclick = async () => {
    const points = num('#adm-pt');
    if (!points || points <= 0) { toast('请填写充值积分', true); return; }
    try {
      const r = await admApi(`/api/membership/users/${u.id}/recharge`, { method: 'POST',
        body: JSON.stringify({ points, paid: num('#adm-pt-paid') || 0, note: $('#adm-pt-note').value.trim() }) });
      await after(r, '已充值 ' + points + ' 积分');
    } catch (e) { toast('充值失败：' + e.message, true); }
  };
  $('#adm-adj-go').onclick = async () => {
    const delta = num('#adm-adj');
    const reason = $('#adm-adj-why').value.trim();
    if (!delta) { toast('请填写调整数额', true); return; }
    if (!reason) { toast('调整积分必须填写原因', true); return; }
    try {
      const r = await admApi(`/api/membership/users/${u.id}/adjust`, { method: 'POST',
        body: JSON.stringify({ delta, reason }) });
      await after(r, '积分已调整 ' + (delta > 0 ? '+' : '') + delta);
    } catch (e) { toast('调整失败：' + e.message, true); }
  };
  $('#adm-inv-go').onclick = async () => {
    try {
      const r = await admApi('/api/membership/invites', { method: 'POST',
        body: JSON.stringify({ card: $('#adm-inv-card').value, note: u.nickname }) });
      const link = location.origin + r.invite.link;
      const box = $('#adm-inv-link');
      box.value = link; box.select();
      try { await navigator.clipboard.writeText(link); toast('邀请链接已复制'); }
      catch (_) { toast('邀请链接已生成，请手动复制'); }
    } catch (e) { toast('生成失败：' + e.message, true); }
  };

  // ---- 发放 ----
  $('#adm-grant').onclick = async () => {
    const kind = $('#adm-kind').value;
    const amount = Number($('#adm-amount').value);
    const days = Number($('#adm-days').value || 0);
    const note = $('#adm-note').value.trim();
    if (!(amount > 0)) { toast('数量必须大于 0', true); return; }
    const unit = { compute: '算力', gpu: 'GPU 额度', model: '模型调用' }[kind];
    if (!confirm(`给 ${u.nickname} 发放 ${amount} ${unit}${days ? `（${days} 天有效）` : '（永久）'}？`)) return;
    try {
      await admApi(`/api/admin/console/users/${u.id}/grant`,
        { method: 'POST', body: JSON.stringify({ kind, amount, days, note }) });
      toast('已发放 ' + amount + ' ' + unit);
      await openUser(u.id);          // 回读：确认真的到账，也刷新流水
      await reload();                // 主表数字跟着变
    } catch (e) { toast('发放失败：' + e.message, true); }
  };

  // ---- 套餐 ----
  $('#adm-setplan').onclick = async () => {
    const plan = $('#adm-plan').value;
    const note = $('#adm-plan-note').value.trim();
    if (plan === u.plan) { toast('套餐没有变化', true); return; }
    const before = u.plan;
    const down = ['free', 'plus', 'pro', 'max', 'ultra'].indexOf(plan)
      < ['free', 'plus', 'pro', 'max', 'ultra'].indexOf(before);
    if (!confirm(`${down ? '降级' : '升级'} ${u.nickname}：${before} → ${plan}？\n\n`
      + '只改套餐身份，不自动增删额度。' + (down ? '\n注意：降级不会收回已发的额度。' : ''))) return;
    try {
      await admApi(`/api/admin/console/users/${u.id}/plan`,
        { method: 'POST', body: JSON.stringify({ plan, note }) });
      toast('套餐已改为 ' + plan);
      await openUser(u.id);
      await reload();
    } catch (e) { toast('变更失败：' + e.message, true); }
  };

  // ---- 停用 / 恢复 ----
  $('#adm-status').onclick = async () => {
    const to = u.status === 'disabled' ? 'active' : 'disabled';
    if (to === 'disabled' && !confirm(
      `停用 ${u.nickname}？\n\n会立即吊销该用户所有登录会话，他下次访问会被挡在登录页。`)) return;
    try {
      await admApi(`/api/admin/console/users/${u.id}/status?status=${to}`, { method: 'POST' });
      toast(to === 'disabled' ? '已停用' : '已恢复');
      await openUser(u.id);
      await reload();
    } catch (e) { toast('操作失败：' + e.message, true); }
  };

  // ---- 代下单 ----
  $('#adm-neworder').onclick = async () => {
    const plan_code = $('#adm-newplan').value;
    const cycle = $('#adm-newcycle').value;
    try {
      const r = await admApi('/api/billing/orders', {
        method: 'POST',
        body: JSON.stringify({ plan_code, cycle, user_id: u.id, for_user: true }),
      });
      toast('已生成订单 ' + (r.order && r.order.order_no || ''), false);
      await openUser(u.id);
      await reload();
    } catch (e) { toast('下单失败：' + e.message, true); }
  };

  // ---- 订单核销 / 退款 ----
  $$('[data-pay]', g).forEach((b) => {
    b.onclick = async () => {
      if (!confirm('确认已收到这笔款项？核销后会立即发放对应的算力与 GPU/模型额度。')) return;
      try {
        await admApi(`/api/admin/console/orders/${b.dataset.pay}/pay`,
          { method: 'POST', body: JSON.stringify({ channel: 'offline' }) });
        toast('已核销并发放权益');
        await openUser(u.id); await reload();
      } catch (e) { toast('核销失败：' + e.message, true); }
    };
  });
  $$('[data-refund]', g).forEach((b) => {
    b.onclick = async () => {
      const revoke = confirm('退款并【回收】对应的算力与 GPU/模型额度？\n\n'
        + '确定 = 退款并回收\n取消 = 再问一次是否只退款不回收');
      if (!revoke && !confirm('只退款、保留额度？这会让账面收入减少但用户资产不变，仅用于补偿场景。')) return;
      const reason = prompt('退款原因（会记入通知与审计，可留空）：', '') || '';
      try {
        const r = await admApi(`/api/admin/console/orders/${b.dataset.refund}/refund`, {
          method: 'POST', body: JSON.stringify({ reason, revoke }),
        });
        toast('已退款 ' + fmtMoney(r.result.refunded) + (revoke ? '，额度已回收' : '，额度保留'));
        await openUser(u.id); await reload();
      } catch (e) { toast('退款失败：' + e.message, true); }
    };
  });

  // ---- 作废额度 ----
  $$('[data-revoke]', g).forEach((b) => {
    b.onclick = async () => {
      if (!confirm('作废这笔额度？作废后剩余部分立即清零，不可撤销。')) return;
      try {
        await admApi('/api/rewards/grants/' + b.dataset.revoke + '/revoke', { method: 'POST' });
        toast('已作废');
        await openUser(u.id); await reload();
      } catch (e) { toast('作废失败：' + e.message, true); }
    };
  });

  // ---- 单发通知 ----
  $('#adm-msg-send').onclick = async () => {
    const title = $('#adm-msg-title').value.trim();
    const body = $('#adm-msg-body').value.trim();
    if (!title) { toast('标题不能为空', true); return; }
    try {
      await admApi(`/api/admin/console/users/${u.id}/notify`, {
        method: 'POST', body: JSON.stringify({ title, body, targets: ['all'] }),
      });
      toast('已发送');
      $('#adm-msg-title').value = ''; $('#adm-msg-body').value = '';
    } catch (e) { toast('发送失败：' + e.message, true); }
  };
}

function closeDrawer() {
  const g = $('#adm-drawer');
  if (g) g.innerHTML = '';
  AdmState.detail = null;
}

/* ---------------- 订单页 ---------------- */
function paintOrders() {
  const host = $('#adm-orders');
  if (!host) return;
  const rows = AdmState.orders;
  if (!rows.length) { host.innerHTML = '<div class="adm-empty">还没有订单</div>'; return; }
  host.innerHTML = '<div class="adm-table orders">'
    + '<div class="adm-tr adm-th"><div>订单号</div><div>用户</div><div>套餐</div>'
    + '<div class="num">金额</div><div>状态</div><div>时间</div><div></div></div>'
    + rows.map((o) => {
      const st = { paid: '已支付', pending: '待支付', cancelled: '已取消', refunded: '已退款' }[o.status] || o.status;
      const cls = { paid: 'ok', pending: 'warn', refunded: 'err' }[o.status] || 'g';
      const act = o.status === 'pending' ? `<button class="btn sm" data-o-pay="${o.id}">核销</button>`
        : (o.status === 'paid' ? `<button class="btn sm danger" data-o-refund="${o.id}">退款</button>` : '');
      return `<div class="adm-tr"><div class="mono">${esc(o.order_no)}</div>
        <div>${esc(o.nickname || '#' + o.user_id)}</div>
        <div>${esc(o.plan_code)} · ${o.cycle === 'year' ? '年付' : '月付'}</div>
        <div class="num">${fmtMoney(o.amount)}</div>
        <div><span class="adm-badge ${cls}">${st}</span></div>
        <div class="adm-ago">${fmtWhen(o.paid_at || o.created_at)}</div>
        <div>${act}</div></div>`;
    }).join('') + '</div>';

  $$('[data-o-pay]').forEach((b) => {
    b.onclick = async () => {
      if (!confirm('确认已收到这笔款项？核销后会立即发放对应权益。')) return;
      try {
        await admApi(`/api/admin/console/orders/${b.getAttribute('data-o-pay')}/pay`,
          { method: 'POST', body: JSON.stringify({ channel: 'offline' }) });
        toast('已核销并发放权益');
        await loadOrders(); await reload();
      } catch (e) { toast('核销失败：' + e.message, true); }
    };
  });
  $$('[data-o-refund]').forEach((b) => {
    b.onclick = async () => {
      const oid = b.getAttribute('data-o-refund');
      const revoke = confirm('退款并回收额度？\n\n确定 = 退款并回收\n取消 = 只退款不回收');
      const reason = prompt('退款原因（可留空）：', '') || '';
      try {
        const r = await admApi(`/api/admin/console/orders/${oid}/refund`, {
          method: 'POST', body: JSON.stringify({ reason, revoke }),
        });
        toast('已退款 ' + fmtMoney(r.result.refunded));
        await loadOrders(); await reload();
      } catch (e) { toast('退款失败：' + e.message, true); }
    };
  });
}

async function loadOrders() {
  try {
    const d = await admApi('/api/admin/console/orders?limit=200');
    AdmState.orders = d.orders || [];
    paintOrders();
  } catch (e) {
    const host = $('#adm-orders');
    if (host) host.innerHTML = '<div class="adm-empty err">读取订单失败：' + esc(e.message) + '</div>';
  }
}

/* ---------------- 群发页 ---------------- */
function paintPush() {
  const host = $('#adm-push');
  if (!host) return;
  const targets = [
    ['all', '全部用户'], ['payers', '付费用户'], ['free', '免费用户'],
    ['active7d', '7 日活跃'], ['low_compute', '算力不足 500'],
  ];
  host.innerHTML = `
    <div class="adm-card">
      <h3>按人群推送站内通知</h3>
      <p class="adm-hint">通知会出现在用户的消息列表里（未读带红点）。
        群发不可撤回，发之前先看一眼命中人数。</p>
      <div class="adm-form">
        <input id="push-title" placeholder="标题（必填，短句）" />
        <textarea id="push-body" rows="4" placeholder="正文。写清楚给什么、多久有效、怎么用。"></textarea>
      </div>
      <div class="adm-chips" id="push-targets">
        ${targets.map(([k, n]) => `<label class="adm-chip"><input type="checkbox" value="${k}" ${k === 'all' ? 'checked' : ''}>${n}</label>`).join('')}
      </div>
      <div class="adm-form">
        <button class="btn ghost" id="push-preview">看命中人数</button>
        <button class="btn primary" id="push-send">发送</button>
      </div>
      <div id="push-result" class="adm-hint"></div>
    </div>`;
  const pick = () => $$('#push-targets input:checked').map((x) => x.value);
  const hitCount = () => {
    const t = pick();
    if (t.includes('all')) return AdmState.rows.length;
    return AdmState.rows.filter((r) => (
      (t.includes('payers') && r.payer)
      || (t.includes('free') && r.plan === 'free')
      || (t.includes('active7d') && r.last_active > Date.now() / 1000 - 7 * 86400)
      || (t.includes('low_compute') && r.compute < 500)
    )).length;
  };
  $('#push-preview').onclick = () => {
    $('#push-result').textContent = `按当前勾选，将发给 ${hitCount()} 人（共 ${AdmState.rows.length} 位用户）。`;
  };
  $('#push-send').onclick = async () => {
    const title = $('#push-title').value.trim();
    if (!title) { toast('标题不能为空', true); return; }
    const n = hitCount();
    if (!n) { toast('当前勾选没有命中任何用户', true); return; }
    if (!confirm(`确认发给 ${n} 人？\n\n标题：${title}`)) return;
    try {
      const r = await admApi('/api/admin/console/push', {
        method: 'POST',
        body: JSON.stringify({ title, body: $('#push-body').value.trim(), targets: pick() }),
      });
      $('#push-result').textContent = `已发出：${r.sent} / ${r.targeted} 人。`;
      toast('已发送给 ' + r.sent + ' 人');
    } catch (e) { toast('发送失败：' + e.message, true); }
  };
}

/* ---------------- 审计页 ---------------- */
async function loadAudit() {
  const host = $('#adm-audit');
  if (!host) return;
  try {
    const d = await admApi('/api/admin/console/audit?limit=100');
    AdmState.audit = d.items || [];
    host.innerHTML = AdmState.audit.length ? AdmState.audit.map((x) => `
      <div class="adm-li">
        <div><span class="adm-badge ${x.kind === 'grant' ? 'b' : 'ok'}">${x.kind === 'grant' ? '发放' : '订单'}</span>
          <b>${esc(x.to)}</b> · ${esc(x.text)}
          <small>${fmtWhen(x.at)} · 操作人 ${esc(x.who)}${x.ref ? ' · ' + esc(x.ref) : ''}</small></div>
      </div>`).join('') : '<div class="adm-empty">还没有记录</div>';
  } catch (e) {
    host.innerHTML = '<div class="adm-empty err">读取失败：' + esc(e.message) + '</div>';
  }
}

/* ---------------- 装载 ---------------- */
async function reload() {
  try {
    const [ov, us, usage] = await Promise.all([
      admApi('/api/admin/console/overview'),
      admApi('/api/admin/console/users?limit=500&q=' + encodeURIComponent(AdmState.keyword)),
      admApi('/api/membership/model-usage').catch(() => null),
    ]);
    AdmState.modelUsage = usage;
    AdmState.overview = ov.overview;
    AdmState.revenue = ov.revenue;
    AdmState.plans = ov.plans || [];
    AdmState.rows = us.users || [];
    paintOverview();
    paintUsers();
  } catch (e) {
    const host = $('#adm-users');
    if (host) {
      host.innerHTML = '<div class="adm-empty err">读取失败：' + esc(e.message)
        + '<br><small>管理台需要管理员账号登录。如果还没登录，请先到门户登录。</small></div>';
    }
  }
}

function switchTab(tab) {
  AdmState.tab = tab;
  $$('.adm-tab').forEach((b) => b.classList.toggle('on', b.dataset.tab === tab));
  $$('.adm-panel').forEach((p) => { p.hidden = p.dataset.panel !== tab; });
  if (tab === 'orders') loadOrders();
  if (tab === 'push') paintPush();
  if (tab === 'audit') loadAudit();
  if (tab === 'signup') loadSignup();
  if (tab === 'invoices') loadInvoices();
  if (tab === 'integrations') loadIntegrations();
  if (tab === 'tickets' && Pages.ticketsAdminInto) Pages.ticketsAdminInto($('#adm-tickets'));
}

/* ---------------- 模型与算力：每个用户接入了什么 ----------------
 * 只读。Key/密码只显示末段——管理员要判断的是"谁配了、通向哪、通不通"，
 * 不是去拿明文。所以这里连复制按钮都不放。
 */
async function loadIntegrations() {
  const host = $('#adm-int');
  if (!host) return;
  host.innerHTML = '<div class="adm-empty">读取中…</div>';
  try {
    AdmState.integrations = await admApi('/api/admin/console/integrations');
    paintIntegrations();
  } catch (e) {
    host.innerHTML = '<div class="adm-empty err">读取失败：' + esc(e.message) + '</div>';
  }
}

function paintIntegrations() {
  const host = $('#adm-int');
  if (!host) return;
  const d = AdmState.integrations || {};
  const llm = d.llm || [];
  const gpu = d.gpu || [];
  const who = (r) => (r.nickname || ('用户 ' + r.user_id))
    + (r.phone_tail ? ' · 尾号 ' + r.phone_tail : '');
  const llmRows = llm.length ? llm.map((r) => '<tr>'
    + '<td>' + esc(who(r)) + '</td>'
    + '<td>' + esc(r.provider || '—') + '</td>'
    + '<td>' + esc(r.model || '—') + '</td>'
    + '<td class="mono">' + esc(r.base_url || '默认地址') + '</td>'
    + '<td>' + (r.active ? '<span class="chip ok">启用</span>' : '<span class="chip">停用</span>') + '</td>'
    + '<td class="mono"><span data-key="' + r.user_id + '|' + esc(r.provider) + '">'
    + (r.key_tail ? '****' + esc(r.key_tail) : '—') + '</span>'
    + (r.key_tail ? ' <button type="button" class="btn sm ghost" data-reveal-llm="'
      + r.user_id + '|' + esc(r.provider) + '">显示</button>' : '') + '</td>'
    + '<td>' + fmtWhen(r.updated_at) + '</td></tr>').join('')
    : '<tr><td colspan="7" style="color:var(--muted)">还没有用户接入自己的模型 Key。</td></tr>';
  const gpuRows = gpu.length ? gpu.map((n) => '<tr>'
    + '<td>' + esc(n.owner_name || '平台共享') + '</td>'
    + '<td>' + esc(n.name || ('#' + n.id))
    + (n.is_default ? ' <span class="chip run">默认</span>' : '') + '</td>'
    + '<td class="mono">' + esc(n.username + '@' + n.host + ':' + n.port) + '</td>'
    + '<td><span data-gpu="' + n.id + '">' + (n.auth === 'key' ? '私钥' : '密码') + ' '
    + esc(n.secret_hint || '—') + (n.has_passphrase ? '，口令 ' + esc(n.passphrase_hint) : '')
    + '</span> <button type="button" class="btn sm ghost" data-reveal-gpu="' + n.id + '">显示</button></td>'
    + '<td>' + (n.status === 'ok' ? '<span class="chip ok">可用</span>'
      : n.status === 'fail' ? '<span class="chip err">连接失败</span>'
        : '<span class="chip wait">未测试</span>') + '</td>'
    + '<td>' + fmtWhen(n.last_check_at) + '</td></tr>').join('')
    : '<tr><td colspan="6" style="color:var(--muted)">还没有登记 GPU 节点。</td></tr>';
  host.innerHTML = ''
    + '<div class="card"><h3 style="margin-top:0">用户接入的大模型 API</h3>'
    + '<p class="sub">Key 只显示末四位；这里看的是谁配了、用哪家、是否启用。</p>'
    + '<table class="grid"><thead><tr><th>用户</th><th>服务商</th><th>模型</th><th>地址</th>'
    + '<th>状态</th><th>Key</th><th>更新时间</th></tr></thead><tbody>' + llmRows + '</tbody></table></div>'
    + '<div class="card" style="margin-top:14px"><h3 style="margin-top:0">GPU SSH 节点</h3>'
    + '<p class="sub">密码/私钥只显示末段；连接状态来自该节点最近一次「测试连接」。</p>'
    + '<table class="grid"><thead><tr><th>用户</th><th>名称</th><th>地址</th><th>凭据</th>'
    + '<th>状态</th><th>最近测试</th></tr></thead><tbody>' + gpuRows + '</tbody></table></div>';
  // 「显示」是显式动作：默认脱敏，点了才去取明文，而且只替换这一格
  host.querySelectorAll('[data-reveal-llm]').forEach((b) => {
    b.onclick = async () => {
      const key = b.dataset.revealLlm;
      const [uid, provider] = key.split('|');
      try {
        const d = await admApi('/api/admin/console/reveal/llm?uid=' + encodeURIComponent(uid)
          + '&provider=' + encodeURIComponent(provider));
        const sp = host.querySelector('[data-key="' + key + '"]');
        if (sp) sp.textContent = d.key;
        b.remove();
      } catch (e) { b.textContent = e.message; }
    };
  });
  host.querySelectorAll('[data-reveal-gpu]').forEach((b) => {
    b.onclick = async () => {
      try {
        const d = await admApi('/api/admin/console/reveal/gpu/' + b.dataset.revealGpu);
        const sp = host.querySelector('[data-gpu="' + b.dataset.revealGpu + '"]');
        if (sp) {
          sp.textContent = (d.auth === 'key' ? '私钥 ' : '密码 ') + (d.secret || '—')
            + (d.passphrase ? '，口令 ' + d.passphrase : '');
        }
        b.remove();
      } catch (e) { b.textContent = e.message; }
    };
  });
}

Pages.admin = function (view) {
  view.innerHTML = `
  <div class="adm">
    <div class="adm-head">
      <div><p>开账号、开卡充值、处理工单都在这里。所有写操作都会留痕。</p></div>
      <button class="btn sm" id="adm-refresh">刷新</button>
    </div>

    <div class="adm-kpi-row" id="adm-kpi"></div>

    <div class="adm-tabs">
      <button class="adm-tab on" data-tab="users">用户与资源</button>
      <button class="adm-tab" data-tab="signup">注册与邮件</button>
      <button class="adm-tab" data-tab="integrations">模型与算力</button>
      <button class="adm-tab" data-tab="tickets">工单处理</button>
      <button class="adm-tab" data-tab="invoices">发票</button>
      <button class="adm-tab" data-tab="orders">收款与退款</button>
      <button class="adm-tab" data-tab="push">推送消息</button>
      <button class="adm-tab" data-tab="audit">操作审计</button>
    </div>

    <div class="adm-panel" data-panel="users">
      <div class="adm-toolbar">
        <input id="adm-q" placeholder="按昵称、手机尾号或邮箱查找" value="${esc(AdmState.keyword)}" />
        <button class="btn primary sm" id="adm-newuser">＋ 新建账号</button>
        <span class="adm-hint" id="adm-count"></span>
      </div>
      <div id="adm-newuser-form" hidden></div>
      <div id="adm-users" class="adm-body"><div class="adm-empty">读取中…</div></div>
    </div>

    <div class="adm-panel" data-panel="signup" id="adm-signup" hidden></div>
    <div class="adm-panel" data-panel="tickets" hidden><div id="adm-tickets"></div></div>
    <div class="adm-panel" data-panel="integrations" hidden><div id="adm-int" class="adm-body"></div></div>
    <div class="adm-panel" data-panel="orders" hidden><div id="adm-orders" class="adm-body"></div></div>
    <div class="adm-panel" data-panel="invoices" hidden><div id="adm-invoices" class="adm-body"></div></div>
    <div class="adm-panel" data-panel="push" hidden><div id="adm-push"></div></div>
    <div class="adm-panel" data-panel="audit" hidden><div id="adm-audit" class="adm-body"></div></div>
  </div>
  <div id="adm-drawer"></div>`;

  $$('.adm-tab').forEach((b) => { b.onclick = () => switchTab(b.dataset.tab); });
  $('#adm-refresh').onclick = () => { reload(); if (AdmState.tab !== 'users') switchTab(AdmState.tab); };
  const nuBtn = $('#adm-newuser');
  if (nuBtn) nuBtn.onclick = () => paintNewUserForm();
  let timer = null;
  $('#adm-q').oninput = (e) => {
    clearTimeout(timer);
    timer = setTimeout(() => { AdmState.keyword = e.target.value.trim(); reload(); }, 260);
  };
  reload().then(() => {
    const c = $('#adm-count');
    if (c) c.textContent = `共 ${AdmState.rows.length} 位用户`;
  });
  // 从旧地址 #/tickets-admin 跳过来时直接落在工单分区
  if (AdmState.tab && AdmState.tab !== 'users') switchTab(AdmState.tab);
};

/* ---------------- 发票（管理侧） ----------------
 * 管理员这里只做两件事：填发票号结案，或驳回让用户补资料。
 * 「开具」不生成任何票据文件——真实开票在线下税控系统里完成，
 * 伪造一张 PDF 会让用户报销时被财务退回，比不给更糟。
 */
async function loadInvoices() {
  const host = $('#adm-invoices');
  if (!host) return;
  host.innerHTML = '<div class="adm-empty">读取中…</div>';
  try {
    const d = await admApi('/api/admin/invoices');
    const rows = d.invoices || [];
    const st = d.stats || {};
    const head = `<div class="adm-chips" style="margin-bottom:12px">
      <span class="tkq-stat warn">待开票 <b>${(st.pending || {}).count || 0}</b></span>
      <span class="tkq-stat">已开票 <b>${(st.issued || {}).count || 0}</b></span>
      <span class="tkq-stat">已驳回 <b>${(st.rejected || {}).count || 0}</b></span>
      <span class="tkq-stat">待开票金额 <b>¥${((st.pending || {}).amount || 0).toFixed(2)}</b></span>
    </div>`;
    if (!rows.length) {
      host.innerHTML = head + '<div class="adm-empty">还没有开票申请</div>';
      return;
    }
    host.innerHTML = head + '<div class="adm-table invoices">'
      + '<div class="adm-tr adm-th"><div>抬头 / 订单</div><div>用户</div><div>类型</div>'
      + '<div class="num">金额</div><div>状态</div><div>发票号</div><div></div></div>'
      + rows.map((x) => {
        const cls = x.status === 'issued' ? 'ok' : (x.status === 'pending' ? 'warn' : 'err');
        const act = x.status === 'pending'
          ? `<button class="btn sm" data-issue="${x.id}">填发票号</button>
             <button class="btn sm ghost" data-reject="${x.id}">驳回</button>`
          : '';
        return `<div class="adm-tr">
          <div><b>${esc(x.title)}</b><small>${esc(x.order_no)}
            ${x.tax_no ? ' · ' + esc(x.tax_no) : ''}</small></div>
          <div>${esc(x.nickname || '#' + x.user_id)}</div>
          <div>${esc(x.kind_text)}</div>
          <div class="num">¥${Number(x.amount).toFixed(2)}</div>
          <div><span class="adm-badge ${cls}">${esc(x.status_text)}</span></div>
          <div class="mono">${esc(x.invoice_no || '—')}</div>
          <div style="display:flex;gap:5px">${act}</div></div>`;
      }).join('') + '</div>';

    $$('[data-issue]').forEach((b) => {
      b.onclick = async () => {
        const no = prompt('填入发票号（线下开票后从税控系统取得）：');
        if (!no || !no.trim()) return;
        try {
          await admApi(`/api/admin/invoices/${b.dataset.issue}/issue`, {
            method: 'POST', body: JSON.stringify({ invoice_no: no.trim() }),
          });
          toast('已标记为已开票');
          await loadInvoices();
        } catch (e) { toast('操作失败：' + e.message, true); }
      };
    });
    $$('[data-reject]').forEach((b) => {
      b.onclick = async () => {
        const r = prompt('驳回原因（用户会看到）：', '抬头信息不完整');
        if (r === null) return;
        try {
          await admApi(`/api/admin/invoices/${b.dataset.reject}/reject`, {
            method: 'POST', body: JSON.stringify({ reason: r }),
          });
          toast('已驳回');
          await loadInvoices();
        } catch (e) { toast('操作失败：' + e.message, true); }
      };
    });
  } catch (e) {
    host.innerHTML = `<div class="adm-empty err">读取失败：${esc(e.message)}</div>`;
  }
}

/* 操作记录时间线：七类事件统一渲染。
 * 图标靠 kind 区分，不靠颜色堆砌——一屏几十条时，颜色太多反而看不清哪条是异常。 */
const ACT_META = {
  login: ['登录', '○'], task: ['任务', '◈'], order: ['订单', '▤'],
  compute: ['算力', '✦'], grant: ['发放', '◧'], ticket: ['工单', '◐'],
  invoice: ['发票', '◨'],
};

function paintActivity(items) {
  if (!items.length) return '<div class="adm-empty">还没有操作记录</div>';
  return items.map((x) => {
    const [name, icon] = ACT_META[x.kind] || ['事件', '·'];
    const d = new Date(x.at * 1000);
    const p = (v) => String(v).padStart(2, '0');
    const t = `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} `
      + `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
    return `<div class="adm-act-item" data-k="${esc(x.kind)}">
      <span class="adm-act-ico">${icon}</span>
      <div class="adm-act-b">
        <div class="adm-act-t"><span class="adm-badge g">${name}</span>${esc(x.text)}</div>
        <div class="adm-act-m">${t}${x.ref ? ' · ' + esc(x.ref) : ''}</div>
      </div></div>`;
  }).join('');
}

async function loadSignup() {
  const host = $('#adm-signup');
  host.textContent = '正在读取注册设置…';
  let data;
  try {
    data = await admApi('/api/admin/signup');
  } catch (error) {
    host.textContent = error.message;
    return;
  }
  const cfg = data.config;
  const metrics = [
    ['今日注册', data.registrations + ' 人'],
    ['已发送 / 请求', data.sent + ' / ' + data.requests],
    ['邮件估算', '¥' + data.mail_cost.toFixed(4)],
    ['体验模型费用（含预留）', '¥' + data.trial_cost + ' / ' + cfg.daily_yuan],
    ['今日拦截', data.rejected + ' 次'],
  ];
  const number = (name, title, max, step = 1, min = 0) =>
    '<label>' + title + '<input type="number" required name="' + name + '" min="' + min
      + '" max="' + max + '" step="' + step + '" value="' + cfg[name] + '"></label>';
  const rows = data.events.map(r => '<tr><td>' + esc(fmtWhen(r.at)) + '</td><td>' + esc(r.kind)
    + '</td><td>' + esc(r.network || '本机') + '</td><td>' + esc(r.detail || '—') + '</td><td>'
    + (r.uid ? '<button class="btn ghost sm" data-uid="' + r.uid + '">管理 #' + r.uid + '</button>' : '—')
    + '</td></tr>').join('');
  host.innerHTML = `
    <div class="adm-kpi-row">${metrics.map(([title, value]) =>
      '<div class="adm2-kpi"><span>' + title + '</span><b>' + value + '</b></div>').join('')}</div>
    <form id="signup-config">
      <section><h3>注册与体验额度</h3>
        <label>注册方式<select name="mode">
          <option value="closed">关闭自助注册</option><option value="invite">仅邀请码</option>
          <option value="open">开放邮箱注册</option></select></label>
        ${number('credit', '注册体验积分（7 天）', 100000)}
        ${number('model_calls', '每人体验模型次数（7 天）', 100)}
        ${number('daily_yuan', '全站体验模型预算（元 / 天）', 100000, 0.01)}
        ${number('per_hour', '同一 IP 每小时注册上限', 1000, 1, 1)}
        ${number('per_day', '同一 IP 每 24 小时注册上限', 5000, 1, 1)}
        <label class="wide">拦截的邮箱域名（每行一个）<textarea name="blocked" rows="4">${esc(cfg.blocked.split(' ').join('\n'))}</textarea></label>
        <p class="wide">每日预算按北京时间重置。平台代付还需配置模型单价、单次和月度上限。体验账号的免费 GPU 额度为 0。</p>
      </section>
      <section><h3>邮件服务</h3>
        <label class="wide">发送方式<select name="transport"><option value="local">本机测试信箱</option>
          <option value="smtp">SMTP 加密发信 · 465</option></select></label>
        <p class="wide" id="local-hint">仅本机使用 @example.test 地址。验证码保存在 webapp/var/accounts/test-mail 目录。</p>
        <div class="wide" id="smtp-options">
          <label>SMTP 服务器<select name="host">${data.hosts.map(h => '<option>' + esc(h) + '</option>').join('')}</select></label>
          <label>发信账号<input type="email" name="sender" value="${esc(cfg.sender)}" autocomplete="off"></label>
          <label>SMTP 授权密码<input name="password" type="password" autocomplete="new-password" placeholder="${data.password_saved ? '已保存，留空沿用原密码' : '填写发信密码'}"></label>
        </div>
        ${number('daily_mail', '每日请求上限（0 暂停）', 100000)}
        ${number('unit_price', '每封估算成本（元）', 1, 0.0001)}
        <p class="wide">验证码 5 分钟内有效，同一邮箱每 60 秒可获取一次，每 24 小时最多 5 次。错误 5 次后需重新获取。</p>
        <button class="btn primary wide" type="submit">保存所有设置</button>
      </section>
    </form>
    <form id="signup-test"><label>测试收件邮箱<input type="email" required name="email" placeholder="${cfg.transport === 'local' ? 'demo@example.test' : '收件邮箱'}"></label>
      <button class="btn ghost" type="submit">按已保存配置测试发信</button></form>
    <p id="signup-result" role="status"></p>
    <h3>最近注册与异常记录</h3>
    <div class="signup-history"><table><thead><tr><th>时间</th><th>事件</th><th>来源</th><th>详情</th><th>账号</th></tr></thead>
    <tbody>${rows || '<tr><td colspan="5">暂无记录</td></tr>'}</tbody></table></div>`;
  const form = $('#signup-config');
  const fields = form.elements;
  for (const name of ['mode', 'transport', 'host']) fields[name].value = cfg[name];
  fields.transport.onchange = () => {
    const local = fields.transport.value === 'local';
    $('#local-hint').hidden = !local;
    $('#smtp-options').hidden = local;
    fields.sender.required = !local;
  };
  fields.transport.onchange();
  host.querySelectorAll('[data-uid]').forEach(btn => {
    btn.onclick = () => openUser(Number(btn.dataset.uid));
  });
  const post = async (event, url, payload, message) => {
    event.preventDefault();
    const button = event.currentTarget.querySelector('button[type=submit]');
    button.disabled = true;
    try {
      await admApi(url, {method: 'POST', body: JSON.stringify(payload)});
      await loadSignup();
      $('#signup-result').textContent = message;
    } catch (error) {
      $('#signup-result').textContent = error.message;
      button.disabled = false;
    }
  };
  form.onsubmit = event => {
    const config = {};
    Object.keys(cfg).forEach(key => {
      const input = fields[key];
      config[key] = input.type === 'number' ? input.valueAsNumber : input.value;
    });
    post(event, '/api/admin/signup', {config, password: fields.password.value}, '注册与邮件设置已生效。');
  };
  $('#signup-test').onsubmit = event => post(event, '/api/admin/signup/test',
    {email: event.currentTarget.elements.email.value}, '测试邮件已发出，请检查收件箱。');
}
