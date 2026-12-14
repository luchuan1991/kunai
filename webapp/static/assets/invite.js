
'use strict';
const qs = (selector, root = document) => root.querySelector(selector);
const inviteCode = new URLSearchParams(location.search).get('invite') || '';

const esc = (value) => String(value == null ? '' : value).replace(/[&<>"']/g, char => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
}[char]));
const num = value => Number(value || 0).toLocaleString('zh-CN');
const planUses = {
  month: '短期试用或单次分析',
  quarter: '连续推进一个课题',
  year: '长期研究或多个项目并行',
};
const storage = (value) => Number(value || 0) >= 1024
  ? (Number(value) / 1024).toFixed(0) + ' GB'
  : num(value) + ' MB';

function renderPlans(offer) {
  const status = qs('#offer-status');
  const grid = qs('#plans-grid');
  if (!offer || !Array.isArray(offer.cards) || offer.cards.length !== 3) {
    status.className = 'status-card offer-expired';
    status.textContent = '这个邀请链接无效或已失效，请向管理员索取新的邀请链接。';
    return;
  }
  status.className = 'status-card';
  status.innerHTML = '<strong>邀请已验证</strong><span> 选择套餐后，扫码联系管理员完成开通。</span>'
    + (offer.used ? '<small>此邀请码已使用过，续费请继续联系管理员。</small>' : '');
  const monthlyPrice = offer.cards.find(card => card.code === 'month')?.price;
  grid.innerHTML = offer.cards.map(card => {
    const recommended = card.code === offer.card;
    const cycleCount = { month: 1, quarter: 3, year: 12 }[card.code];
    const saving = monthlyPrice * cycleCount - card.price;
    const priceDetail = card.code === 'month' ? '按月开通'
      : '约 ¥' + num(card.per_month) + ' / 月'
        + (saving > 0 ? ' · 比逐月开通省 ¥' + num(saving) : '');
    return '<article class="plan-card' + (recommended ? ' recommended' : '') + '" data-code="' + esc(card.code) + '">'
      + '<div class="plan-top"><h3 class="plan-name">' + esc(card.name) + '</h3>'
      + (recommended ? '<span class="plan-pick">邀请推荐</span>' : '')
      + '<span class="plan-icon" aria-hidden="true"></span></div>'
      + '<p class="plan-price"><strong>¥' + num(card.price) + '</strong><span>/ ' + num(card.days) + ' 天</span></p>'
      + '<p class="plan-per">' + priceDetail + '</p>'
      + '<p class="plan-tag">' + esc(planUses[card.code] || card.tagline) + '</p>'
      + '<ul class="plan-features">'
      + '<li>每期 ' + num(card.member_per_month) + ' 智能体额度</li>'
      + (card.ai_yuan_per_month ? '<li>每月平台大模型费用 ¥' + num(card.ai_yuan_per_month) + ' 以内免扣，超出后扣积分</li>'
        : '<li>每期 ' + num(card.model_per_month) + ' 次大模型调用</li>')
      + '<li>最多同时运行 ' + num(card.parallel) + ' 个任务</li>'
      + '<li>单文件 ' + storage(card.upload_mb) + '，个人存储 ' + num(card.disk_gb) + ' GB</li>'
      + (card.bonus_member ? '<li class="bonus">开卡赠送 ' + num(card.bonus_member) + ' 智能体额度</li>' : '')
      + '</ul>'
      + '<button type="button" class="plan-choice" data-plan="' + esc(card.name) + '">选择' + esc(card.name) + ' <span aria-hidden="true">→</span></button>'
      + '</article>';
  }).join('');
  grid.hidden = false;
  qs('#admin-wechat').textContent = offer.admin_wechat;
  qs('#admin-qr').src = offer.qr;
  const form = qs('#selection');
  const account = qs('#selection-account');
  const message = qs('#selection-message');
  const copyStatus = qs('#copy-status');
  let plan = '';
  function updateMessage() {
    message.value = ['开通' + plan, '邀请码 ' + offer.code,
      '账号 ' + (account.value.trim() || '待填写')].join('\n');
    copyStatus.textContent = '';
  }
  account.oninput = () => {
    account.setCustomValidity('');
    updateMessage();
  };
  grid.querySelectorAll('[data-plan]').forEach(button => {
    button.onclick = () => {
      plan = button.dataset.plan;
      updateMessage();
      form.hidden = false;
      document.getElementById('contact').scrollIntoView({ block: 'start' });
      qs('#contact-title').focus({ preventScroll: true });
    };
  });
  form.onsubmit = async event => {
    event.preventDefault();
    if (!account.value.trim()) {
      account.setCustomValidity('请填写账号 ID、注册手机号或邮箱。');
      account.reportValidity();
      return;
    }
    updateMessage();
    try {
      await navigator.clipboard.writeText(message.value);
      copyStatus.textContent = '已复制，可粘贴到微信发送。';
    } catch {
      message.select();
      copyStatus.textContent = '已选中开通信息，请手动复制。';
    }
  };
  fetch('/api/account/me', { credentials: 'same-origin', cache: 'no-store' })
    .then(response => response.ok ? response.json() : null)
    .then(data => {
      const id = data?.user?.id;
      if (!data?.logged_in || !Number.isSafeInteger(id) || id <= 0 || account.value) return;
      account.value = '#' + id;
      if (plan) updateMessage();
    })
    .catch(() => { /* 用户仍可手动填写账号。 */ });
}
async function loadOffer() {
  const status = qs('#offer-status');
  if (!inviteCode) {
    status.className = 'status-card offer-expired';
    status.textContent = '缺少邀请码，请使用管理员发来的完整邀请链接。';
    return;
  }
  try {
    const response = await fetch('/api/membership/offer?invite=' + encodeURIComponent(inviteCode), { cache: 'no-store' });
    if (!response.ok) throw new Error('request');
    const data = await response.json();
    renderPlans(data.offer);
  } catch {
    status.className = 'status-card offer-expired';
    status.textContent = '暂时无法读取邀请信息，请稍后刷新或联系管理员。';
  }
}
// 积分价目表是公开信息，邀请码失效时也照常展示。
async function loadPointsPricing() {
  try {
    const response = await fetch('/api/membership/points-pricing', { cache: 'no-store' });
    if (!response.ok) return;
    const data = await response.json();
    if (!Array.isArray(data.tiers) || !data.points_per_yuan) return;
    const wan = yuan => yuan >= 10000 ? num(yuan / 10000) + ' 万元' : num(yuan) + ' 元';
    qs('#points-rate').textContent = '会员额度用完后，按积分继续使用。1 元 = ' + num(data.points_per_yuan)
      + ' 积分，积分永久有效，由管理员确认收款后到账。';
    qs('#points-tiers').innerHTML = data.tiers.map(t => '<tr><th scope="row">' + wan(t.yuan) + ' 起</th>'
      + '<td>送 ' + Math.round(t.rate * 100) + '%</td>'
      + '<td>' + num(t.points) + '<small>含赠送 ' + num(t.bonus) + '</small></td></tr>').join('');
    qs('#points-note').textContent = '未满 ' + wan(data.tiers[0].yuan) + '按基础价充值，不赠送。单笔超过 '
      + wan(data.contract_yuan) + '建议签订普通合同，超过 ' + wan(data.cooperation_yuan) + '建议签订横向合作协议。';
    qs('#points').hidden = false;
  } catch { /* 价目表读取失败时不显示这一节。 */ }
}
loadOffer();
loadPointsPricing();
