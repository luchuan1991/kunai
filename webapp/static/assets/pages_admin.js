/* 管理后台的分区、数据读取和业务操作。用户视图在 admin_ui.js。 */
'use strict';

const AdmState = {
  rows: [],
  filter: 'all',
  request: 0,
  keyword: '',
  detail: null,     // 当前展开的用户详情
  tab: 'users',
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
        <span class="adm-hint">创建后可用手机号或邮箱和密码登录。</span>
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
    } catch (e) {
      toast('创建失败：' + e.message, true);
    } finally {
      btn.disabled = false;
    }
  };
}

/* ---------------- 用户详情抽屉 ---------------- */
let drawerVersion = 0;
let drawerOpener;
async function openUser(uid, showCloud = false, previous = {}) {
  const host = $('#adm-drawer');
  const version = ++drawerVersion;
  if (!host) return;
  if (!host.firstElementChild) drawerOpener = document.activeElement;
  try {
    const [d, cardResult, membership] = await Promise.all([
      admApi('/api/admin/console/users/' + uid),
      admApi('/api/membership/cards').catch(() => ({ cards: [] })),
      admApi('/api/membership/users/' + uid).catch(() => null),
    ]);
    if (!host.isConnected || version !== drawerVersion) return;
    d.cards = cardResult.cards || [];
    d.balance = membership?.balance;
    AdmState.detail = d;
    paintDrawer(d, showCloud, previous);
  } catch (e) {
    if (host.isConnected && version === drawerVersion) toast('读取用户失败：' + e.message, true);
  }
}

function closeDrawer() {
  ++drawerVersion;
  const g = $('#adm-drawer');
  if (g) g.innerHTML = '';
  AdmState.detail = null;
  drawerOpener?.focus({ preventScroll: true });
  drawerOpener = null;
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
        await loadOrders(); await loadAdminSummary('orders');
      } catch (e) { toast('核销失败：' + e.message, true); }
    };
  });
  $$('[data-o-refund]').forEach((b) => {
    b.onclick = async () => {
      const oid = b.getAttribute('data-o-refund');
      const revoke = confirm('退款并回收额度？\n\n确定 = 退款并回收\n取消 = 只退款不回收\n\n（微信支付的订单会原路退回微信零钱）');
      const reason = prompt('退款原因（可留空）：', '') || '';
      try {
        const r = await admApi(`/api/admin/console/orders/${oid}/refund`, {
          method: 'POST', body: JSON.stringify({ reason, revoke }),
        });
        toast((r.result.wechat_refund ? '已原路退回微信 ' : '已退款 ') + fmtMoney(r.result.refunded));
        await loadOrders(); await loadAdminSummary('orders');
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
    ['active7d', '近 7 天活跃'], ['low_compute', '算力不足 500'],
  ];
  host.innerHTML = `
    <form class="push-layout" id="push-form">
      <div class="push-editor">
        <fieldset id="push-targets" disabled>
          <legend>接收人群</legend>
          <div class="push-options">
            ${targets.map(([key, label]) => `<label>
              <input type="checkbox" value="${key}" ${key === 'all' ? 'checked' : ''}>
              <span>${label}</span><small data-size="${key}">…</small>
            </label>`).join('')}
          </div>
          <p id="push-audience" role="status">正在读取接收人群…</p>
        </fieldset>
        <div class="push-compose">
          <h2>通知内容</h2>
          <label for="push-title">标题 <span id="push-title-count"></span></label>
          <input id="push-title" required placeholder="输入通知标题" autocomplete="off">
          <label for="push-body">正文 <small>选填</small><span id="push-body-count"></span></label>
          <textarea id="push-body" rows="5" placeholder="输入通知详情"></textarea>
        </div>
      </div>
      <aside class="push-review" aria-label="发送预览">
        <h2>发送预览</h2>
        <div class="push-message">
          <div class="push-source">${KWF.icon('chat', 18)} 站内通知</div>
          <h3 id="push-preview-title"></h3>
          <p id="push-preview-body"></p>
        </div>
        <dl>
          <div><dt>接收范围</dt><dd id="push-range"></dd></div>
          <div><dt>预计接收</dt><dd aria-live="polite"><strong id="push-count">…</strong> 人</dd></div>
        </dl>
        <div id="push-result" role="status"></div>
        <button class="btn primary" type="submit" id="push-send" disabled>核对并发送 ${ic('arrowRight', 16)}</button>
        <p class="push-warning">发送后无法撤回</p>
      </aside>
    </form>`;

  const form = $('#push-form');
  const checks = [...form.querySelectorAll('input[type=checkbox]')];
  const [all, ...segments] = checks;
  const audience = $('#push-targets');
  const hint = $('#push-audience');
  const title = $('#push-title');
  const body = $('#push-body');
  const send = $('#push-send');
  const result = $('#push-result');
  const refresh = $('#adm-refresh');
  const range = $('#push-range');
  const count = $('#push-count');
  let groups;
  let recipients = 0;
  let sending = false;
  let completed = false;

  function updateAction() {
    send.disabled = sending || completed || !groups || !recipients || !title.value.trim() || !form.matches(':valid');
  }

  function updateAudience() {
    const selected = checks.filter(input => input.checked);
    range.textContent = selected.map(input => input.nextElementSibling.textContent).join('、') || '未选择';
    if (groups) {
      recipients = new Set(selected.flatMap(input => groups[input.value])).size;
      count.textContent = recipients.toLocaleString('zh-CN');
      if (!selected.length) hint.textContent = '请选择接收人群';
      else if (!recipients) hint.textContent = '当前人群暂无用户';
      else hint.textContent = '多选时满足任一条件即可，每人只接收一次。';
    }
    updateAction();
  }

  function preview(input, limit, empty) {
    const length = Array.from(input.value).length;
    const counter = form.querySelector('#' + input.id + '-count');
    const output = form.querySelector('#push-preview-' + input.id.slice(5));
    input.setCustomValidity(length > limit ? '内容超过 ' + limit + ' 字，请精简后发送' : '');
    counter.textContent = length + ' / ' + limit;
    counter.classList.toggle('over', length > limit);
    output.textContent = input.value.trim() || empty;
    output.classList.toggle('placeholder', !input.value.trim());
  }

  function updateContent() {
    preview(title, 200, '通知标题');
    preview(body, 2000, '通知正文将在这里显示');
    updateAction();
  }

  async function loadAudience() {
    refresh.disabled = audience.disabled = true;
    if (result.classList.contains('error') && !completed) result.textContent = '';
    groups = null;
    for (const size of form.querySelectorAll('[data-size]')) size.textContent = '…';
    hint.textContent = '正在读取接收人群…';
    count.textContent = '…';
    updateAction();
    try {
      const data = await admApi('/api/admin/console/push/audience');
      if (!host.isConnected) return;
      groups = data.groups;
      for (const size of form.querySelectorAll('[data-size]')) {
        size.textContent = groups[size.dataset.size].length.toLocaleString('zh-CN') + ' 人';
      }
      audience.disabled = false;
      updateAudience();
    } catch (e) {
      groups = null;
      count.textContent = '—';
      hint.textContent = '人群读取失败，请点击「更新数据」重试。' + e.message;
    } finally { refresh.disabled = false; }
  }

  refresh.onclick = loadAudience;
  audience.onchange = e => {
    if (e.target === all) segments.forEach(input => { input.checked = false; });
    else all.checked = false;
    updateAudience();
  };
  title.oninput = body.oninput = updateContent;
  form.oninput = () => {
    completed = false;
    result.textContent = '';
    updateAction();
  };
  form.onsubmit = async event => {
    event.preventDefault();
    if (send.disabled) return;
    const payload = {
      title: title.value.trim(), body: body.value.trim(),
      targets: checks.filter(input => input.checked).map(input => input.value),
      expected_count: recipients,
    };
    if (!confirm(`将「${payload.title}」发送给${range.textContent}，共 ${recipients} 人？\n\n发送后无法撤回。`)) return;
    sending = true;
    send.disabled = refresh.disabled = audience.disabled = title.disabled = body.disabled = true;
    result.classList.remove('error');
    result.textContent = '正在发送…';
    try {
      const data = await admApi('/api/admin/console/push', { method: 'POST', body: JSON.stringify(payload) });
      completed = true;
      const missed = data.targeted - data.sent;
      result.classList.toggle('error', missed > 0);
      result.textContent = `已发送给 ${data.sent} 人` + (missed ? `，${missed} 人发送失败` : '');
    } catch (e) {
      result.classList.add('error');
      result.textContent = '发送失败，' + e.message;
    } finally {
      sending = false;
      refresh.disabled = audience.disabled = title.disabled = body.disabled = false;
      updateAction();
    }
  };
  updateContent();
  updateAudience();
  loadAudience();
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
        <div><span class="adm-badge ${x.kind === 'grant' ? 'b' : 'ok'}">${({grant: '发放', order: '订单', cloud: '云空间'})[x.kind] || '操作'}</span>
          <b>${esc(x.to)}</b> · ${esc(x.text)}
          <small>${fmtWhen(x.at)} · 操作人 ${esc(x.who)}${x.ref ? ' · ' + esc(x.ref) : ''}</small></div>
      </div>`).join('') : '<div class="adm-empty">还没有记录</div>';
  } catch (e) {
    host.innerHTML = '<div class="adm-empty err">读取失败：' + esc(e.message) + '</div>';
  }
}

/* ---------------- 装载 ---------------- */
async function reload() {
  const host = $('#adm-users');
  if (!host) return;
  const request = ++AdmState.request;
  try {
    // 与概况统计使用相同的用户范围。搜索只影响列表。
    const [ov, us] = await Promise.all([
      admApi('/api/admin/console/overview'),
      admApi('/api/admin/console/users?limit=2000'),
    ]);
    if (!host.isConnected || request !== AdmState.request) return;
    $('#adm-active').textContent = '近 7 天活跃 ' + fmtBig(ov.overview.active_7d) + ' 人';
    AdmState.rows = us.users || [];
    paintOverview();
    paintUsers();
  } catch (e) {
    if (!host.isConnected || request !== AdmState.request) return;
    host.innerHTML = '<div class="adm-empty err">用户数据读取失败：' + esc(e.message) + '</div>';
  }
}

function cacheReport(usage) {
  const ratio = (hits, total) => total ? (100 * hits / total).toFixed(1) + '%' : '—';
  const yuan = value => '¥' + Number(value || 0).toFixed(5);
  const rows = (usage.models || []).map(row => `<tr>
    <th scope="row">${esc(row.model)}</th><td>${fmtBig(row.calls)}</td>
    <td>${fmtBig(row.input_tokens)}</td><td>${fmtBig(row.cached_tokens)}</td>
    <td>${ratio(row.cached_tokens, row.input_tokens)}</td><td>${fmtBig(row.cache_write_tokens)}</td>
    <td>${yuan(row.cache_saved_yuan)}</td><td>${yuan(row.charged_yuan)}</td>
    <td>${fmtBig(row.points)}</td></tr>`).join('');
  if (!rows) return '';
  return `<details class="adm-cache-report">
    <summary>本月输入命中率 <b>${ratio(usage.cached_tokens, usage.input_tokens)}</b>
      缓存净节省 <b>${yuan(usage.cache_saved_yuan)}</b> 估算调用 ${fmtBig(usage.estimated_calls)} 次</summary>
    <div><table><thead><tr><th>模型</th><th>调用</th><th>输入</th><th>命中</th><th>命中率</th>
      <th>写入</th><th>净节省</th><th>模型成本</th><th>用量积分</th></tr></thead>
      <tbody>${rows}</tbody></table></div>
    <p>命中率按已结算输入 token 加权。净节省按普通输入价减去实际读写费用计算，负值表示写入增加了成本。用量积分仅统计模型扣费。</p>
  </details>`;
}

async function loadAdminSummary(tab) {
  const host = $(tab === 'orders' ? '#adm-income' : '#adm-model-summary');
  try {
    const [data, usage] = await Promise.all([
      admApi('/api/admin/console/overview'),
      tab === 'integrations' ? admApi('/api/membership/model-usage').catch(() => null) : null,
    ]);
    if (tab === 'orders') {
      const rev = data.revenue || {};
      host.innerHTML = `<span>净收入 <b>${fmtMoney(rev.net_amount)}</b></span>
        <span>已退款 <b>${fmtMoney(rev.refund_amount)}</b></span>`;
      return;
    }
    const o = data.overview || {};
    host.innerHTML = `<span>智能体消耗 <b>${fmtBig(o.compute_spent)}</b></span>
      <span>任务数 <b>${fmtBig(o.tasks)}</b></span>`;
    if (usage) {
      const budget = usage.month_budget_yuan;
      const over = budget && Number(usage.month_spent_yuan) + Number(usage.month_reserved_yuan) >= budget;
      host.innerHTML += `<span>本月模型成本（含估算） <b>${fmtMoney(usage.month_spent_yuan)}</b></span>
        <span>已预留 <b>${fmtMoney(usage.month_reserved_yuan)}</b></span>
        <span>月预算 <b class="${over ? 'low' : ''}">${budget ? fmtMoney(budget) : '未配置'}</b></span>${cacheReport(usage)}`;
    }
  } catch (e) { host.textContent = '概况读取失败：' + e.message; }
}

function switchTab(tab) {
  AdmState.tab = tab;
  $$('.adm-panel').forEach((p) => { p.hidden = p.dataset.panel !== tab; });
  if (tab === 'users') reload();
  if (tab === 'push') paintPush();
  if (tab === 'orders' || tab === 'integrations') loadAdminSummary(tab);
  if (tab === 'orders') loadOrders();
  if (tab === 'audit') loadAudit();
  if (tab === 'signup') loadSignup();
  if (tab === 'invoices') loadInvoices();
  if (tab === 'teams' && window.AdminTeams) window.AdminTeams.load();
  if (tab === 'integrations') {
    if (window.AdminProfiles) AdminProfiles.load();
    loadIntegrations();
  }
  if (tab === 'tickets') Pages.ticketsAdminInto($('#adm-tickets'));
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
    + (r.key_tail ? '****' + esc(r.key_tail) : r.has_key ? '已设置' : '—') + '</span>'
    + (r.has_key ? ' <button type="button" class="btn sm ghost" data-reveal-llm="'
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
    + '<p class="sub">查看完整 Key 将记录审计日志，15 秒后自动隐藏。</p>'
    + '<table class="grid"><thead><tr><th>用户</th><th>服务商</th><th>模型</th><th>地址</th>'
    + '<th>状态</th><th>Key</th><th>更新时间</th></tr></thead><tbody>' + llmRows + '</tbody></table></div>'
    + '<div class="card" style="margin-top:14px"><h3 style="margin-top:0">GPU SSH 节点</h3>'
    + '<p class="sub">密码/私钥只显示末段；连接状态来自该节点最近一次「测试连接」。</p>'
    + '<table class="grid"><thead><tr><th>用户</th><th>名称</th><th>地址</th><th>凭据</th>'
    + '<th>状态</th><th>最近测试</th></tr></thead><tbody>' + gpuRows + '</tbody></table></div>';
  // 「显示」是显式动作：默认脱敏，点了才去取明文，而且只替换这一格
  host.querySelectorAll('[data-reveal-llm]').forEach((b) => {
    const sp = b.previousElementSibling;
    const masked = sp.textContent;
    let timer;
    function hide() {
      clearTimeout(timer);
      timer = null;
      sp.textContent = masked;
      b.textContent = '显示';
      document.removeEventListener('visibilitychange', hide);
      window.removeEventListener('pagehide', hide);
      window.removeEventListener('hashchange', hide);
    }
    b.onclick = async () => {
      if (timer) { hide(); return; }
      const [uid, provider] = b.dataset.revealLlm.split('|');
      b.disabled = true;
      try {
        const d = await admApi('/api/admin/console/reveal/llm?uid=' + encodeURIComponent(uid)
          + '&provider=' + encodeURIComponent(provider));
        if (!b.isConnected || document.hidden) return;
        sp.textContent = d.key;
        b.textContent = '隐藏';
        timer = setTimeout(hide, 15000);
        document.addEventListener('visibilitychange', hide);
        window.addEventListener('pagehide', hide);
        window.addEventListener('hashchange', hide);
      } catch (e) { b.textContent = '查看失败，重试'; }
      finally { b.disabled = false; }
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

const ADMIN_SECTIONS = [
  ['users', '用户与资源'], ['teams', '课题组'], ['tickets', '工单处理'], ['orders', '收款与退款'],
  ['invoices', '发票'], ['push', '推送消息'], ['integrations', '模型与算力'],
  ['signup', '注册与邮件'], ['audit', '操作审计'],
];

Pages.admin = function (view) {
  const section = parseHash().seg[1];
  const tab = ADMIN_SECTIONS.some(([key]) => key === section) ? section : 'users';
  view.innerHTML = `
  <div class="adm">
    <div class="desk-nav">
      <nav class="adm-tabs" aria-label="管理后台">
        ${ADMIN_SECTIONS.map(([key, label]) => `
          <a class="adm-tab${tab === key ? ' on' : ''}" href="#/admin${key === 'users' ? '' : '/' + key}"
            ${tab === key ? 'aria-current="page"' : ''}>${label}</a>`).join('')}
      </nav>
      <button class="btn sm ghost" id="adm-refresh">更新数据</button>
    </div>
    <div class="adm-panel" data-panel="users" hidden>
      <div class="adm-kpi-row" id="adm-kpi" aria-label="按用户状态筛选"></div>
      <div class="adm-toolbar">
        <h2>用户列表</h2><span id="adm-count" aria-live="polite"></span><span id="adm-active"></span>
        <label class="desk-search">${KWF.icon('search', 17)}
          <input id="adm-q" type="search" aria-label="搜索用户" placeholder="昵称、#ID、手机号或邮箱" value="${esc(AdmState.keyword)}">
        </label>
        <button type="button" class="btn ghost" id="adm-lookup">精确查找</button>
        <button class="btn primary" id="adm-newuser">＋ 新建账号</button>
      </div>
      <div id="adm-newuser-form" hidden></div>
      <div id="adm-users" class="adm-body"><div class="adm-empty">读取中…</div></div>
    </div>
    <div class="adm-panel" data-panel="signup" id="adm-signup" hidden></div>
    <div class="adm-panel" data-panel="teams" hidden><div id="adm-teams" class="adm-body"></div></div>
    <div class="adm-panel" data-panel="tickets" hidden><div id="adm-tickets"></div></div>
    <div class="adm-panel" data-panel="integrations" hidden><div id="adm-model-summary" class="admin-summary"></div><div id="adm-llm-profiles"></div><div id="adm-int" class="adm-body"></div></div>
    <div class="adm-panel" data-panel="orders" hidden><div id="adm-income" class="admin-summary"></div><div id="adm-orders" class="adm-body"></div></div>
    <div class="adm-panel" data-panel="invoices" hidden><div id="adm-invoices" class="adm-body"></div></div>
    <div class="adm-panel" data-panel="push" hidden><div id="adm-push"></div></div>
    <div class="adm-panel" data-panel="audit" hidden><div id="adm-audit" class="adm-body"></div></div>
  </div>
  <div id="adm-drawer"></div>`;

  const active = view.querySelector('.adm-tab.on');
  const nav = active.parentElement;
  if (active.offsetLeft + active.offsetWidth > nav.clientWidth) {
    nav.scrollLeft = active.offsetLeft + active.offsetWidth - nav.clientWidth + 8;
  }
  $('#adm-newuser').onclick = paintNewUserForm;
  const search = $('#adm-q');
  const lookup = $('#adm-lookup');
  lookup.onclick = async () => {
    const account = search.value.trim();
    if (!account) { search.focus(); return; }
    lookup.disabled = true;
    try {
      const { user_id } = await admApi('/api/admin/console/users/lookup', {
        method: 'POST', body: JSON.stringify({ account }),
      });
      if (lookup.isConnected && search.value.trim() === account) await openUser(user_id);
    } catch (e) {
      if (lookup.isConnected) toast(e.message, true);
    } finally {
      lookup.disabled = false;
    }
  };
  search.onkeydown = event => {
    if (event.key === 'Enter' && !event.isComposing) lookup.click();
  };
  search.oninput = (e) => {
    AdmState.keyword = e.target.value;
    paintUsers();
  };
  $('#adm-refresh').onclick = () => {
    if (tab === 'tickets') loadTkList();
    else switchTab(tab);
  };
  switchTab(tab);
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
    ['短信已发 / 请求', data.sms_sent + ' / ' + data.sms_requests],
    ['短信估算', '¥' + data.sms_cost.toFixed(4)],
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
      </section>
      <section><h3>短信服务（手机号注册）</h3>
        <label class="wide"><input type="checkbox" name="sms_signup"> 开放手机号注册（短信验证码）</label>
        <p class="wide" id="sms-off-hint">未勾选时门户只显示邮箱注册，手机号注册与短信找回归接口拒绝；短信服务配置可先保存备用。</p>
        <label class="wide">发送方式<select name="sms_transport"><option value="local">本机测试短信</option>
          <option value="aliyun">阿里云短信服务</option></select></label>
        <p class="wide" id="sms-local-hint">仅本机可用，验证码写入 webapp/var/accounts/test-sms 目录。</p>
        <div class="wide" id="sms-options">
          <label>短信签名<input name="sms_sign_name" maxlength="64" value="${esc(cfg.sms_sign_name)}" autocomplete="off"></label>
          <label>模板编号<input name="sms_template_code" maxlength="64" value="${esc(cfg.sms_template_code)}" placeholder="SMS_123456" autocomplete="off"></label>
          <label>AccessKey ID<input name="sms_access_key_id" maxlength="128" value="${esc(cfg.sms_access_key_id)}" autocomplete="off"></label>
          <label>AccessKey Secret<input name="sms_password" type="password" autocomplete="new-password" placeholder="${data.sms_password_saved ? '已保存，留空沿用原密钥' : '填写 AccessKey Secret'}"></label>
        </div>
        ${number('daily_sms', '每日短信请求上限（0 暂停）', 100000)}
        ${number('sms_unit_price', '每条短信估算成本（元）', 10, 0.001)}
        <p class="wide">短信模板须包含变量 <code>\${code}</code>。同一手机号每 60 秒可获取一次，每 24 小时最多 5 次，验证码 5 分钟内有效。仅支持中国大陆 11 位手机号。</p>
        <button class="btn primary wide" type="submit">保存所有设置</button>
      </section>
    </form>
    <form id="signup-test"><label>测试收件邮箱<input type="email" required name="email" placeholder="${cfg.transport === 'local' ? 'demo@example.test' : '收件邮箱'}"></label>
      <button class="btn ghost" type="submit">按已保存配置测试发信</button></form>
    <form id="signup-test-sms"><label>测试接收手机号<input type="tel" required name="phone" maxlength="11" placeholder="11 位手机号"></label>
      <button class="btn ghost" type="submit">按已保存配置测试短信</button></form>
    <p id="signup-result" role="status"></p>
    <h3>最近注册与异常记录</h3>
    <div class="signup-history"><table><thead><tr><th>时间</th><th>事件</th><th>来源</th><th>详情</th><th>账号</th></tr></thead>
    <tbody>${rows || '<tr><td colspan="5">暂无记录</td></tr>'}</tbody></table></div>`;
  const form = $('#signup-config');
  const fields = form.elements;
  for (const name of ['mode', 'transport', 'host', 'sms_transport']) fields[name].value = cfg[name];
  fields.sms_signup.checked = Boolean(cfg.sms_signup);
  fields.sms_signup.onchange = () => { $('#sms-off-hint').hidden = fields.sms_signup.checked; };
  fields.sms_signup.onchange();
  fields.transport.onchange = () => {
    const local = fields.transport.value === 'local';
    $('#local-hint').hidden = !local;
    $('#smtp-options').hidden = local;
    fields.sender.required = !local;
  };
  fields.transport.onchange();
  fields.sms_transport.onchange = () => {
    const local = fields.sms_transport.value === 'local';
    $('#sms-local-hint').hidden = !local;
    $('#sms-options').hidden = local;
    ['sms_sign_name', 'sms_template_code', 'sms_access_key_id'].forEach(name => {
      fields[name].required = !local;
    });
    fields.sms_password.required = !local && !data.sms_password_saved;
  };
  fields.sms_transport.onchange();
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
      config[key] = input.type === 'number' ? input.valueAsNumber
        : input.type === 'checkbox' ? input.checked : input.value;
    });
    post(event, '/api/admin/signup', {
      config, password: fields.password.value, sms_password: fields.sms_password.value,
    }, '注册、邮件与短信设置已生效。');
  };
  $('#signup-test').onsubmit = event => post(event, '/api/admin/signup/test',
    {email: event.currentTarget.elements.email.value}, '测试邮件已发出，请检查收件箱。');
  $('#signup-test-sms').onsubmit = event => post(event, '/api/admin/signup/test-sms',
    {phone: event.currentTarget.elements.phone.value}, '测试短信已发出，请检查手机。');
}
