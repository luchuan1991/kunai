'use strict';
/* 邀请页：只校验邀请码并给出登录/联系入口。
 * 价格与套餐不在门户展示——用户真正使用平台资源（被 402 拦截）时由 purchase.js 按需弹出。 */
const qs = (selector, root = document) => root.querySelector(selector);
const inviteCode = new URLSearchParams(location.search).get('invite') || '';

async function loadOffer() {
  const status = qs('#offer-status');
  if (!inviteCode) {
    status.className = 'status-card offer-expired';
    status.textContent = '缺少邀请码，请使用管理员发来的完整邀请链接。';
    return;
  }
  try {
    const response = await fetch('/api/membership/offer?invite=' + encodeURIComponent(inviteCode),
      { cache: 'no-store' });
    if (!response.ok) throw new Error('request');
    const data = await response.json();
    const offer = data.offer;
    if (!offer) {
      status.className = 'status-card offer-expired';
      status.textContent = '这个邀请链接无效或已失效，请向管理员索取新的邀请链接。';
      return;
    }
    status.className = 'status-card';
    status.innerHTML = '<strong>邀请已验证</strong><span> 登录或注册后即可使用平台；'
      + (offer.used ? '此邀请码已使用过，续费或开通请联系管理员。' : '如需开通会员或充值积分，请联系管理员。')
      + '</span>';
    qs('#admin-wechat').textContent = offer.admin_wechat || 'tcmenglish';
    qs('#admin-qr').src = offer.qr || '/assets/img/admin_wechat_qr.png';
  } catch {
    status.className = 'status-card offer-expired';
    status.textContent = '暂时无法读取邀请信息，请稍后刷新或联系管理员。';
  }
}

loadOffer();
