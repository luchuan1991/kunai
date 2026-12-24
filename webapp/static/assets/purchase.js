/* 在线购买弹窗：非会员调用平台大模型被 402 拦截时弹出，也可从账户面板手动打开。
 *
 * 流程：读取 /api/billing/purchase-options → 选会员卡或输入积分充值金额 →
 * POST /api/billing/purchase-orders →
 *   · 桌面浏览器：微信 Native 支付二维码 → 轮询订单状态；
 *   · 微信内浏览器（JSAPI）：首次先跳公众号 snsapi_base 静默授权拿 openid，
 *     回来后自动重新下单，用 WeixinJSBridge.invoke('getBrandWCPayRequest') 调起支付 → 轮询订单状态。
 * 支付成功后服务端已自动发放权益（会员额度 / 积分）并把结果写进本地库。
 * 未配置微信支付商户参数时只展示价目与管理员微信，不展示购买按钮。
 */
'use strict';

(function () {
  let options = null;
  let timer = null;
  let activeOrder = '';
  let activeItem = '';
  let activeAmount = null;
  let onPaid = null;

  const WX_UA = /MicroMessenger/i.test(navigator.userAgent || '');
  const PENDING_KEY = 'kunai_pay_pending';

  const yuan = (n) => '¥' + (Number(n) || 0).toLocaleString('zh-CN');
  const POINT_PRESETS = [50, 100, 200, 500, 1000, 2000];
  const canJsapi = () => WX_UA && !!(options && options.jsapi);

  /* 与后端 membership.points_quote 同口径：基础积分 = 金额 × 单价；
   * 达到档位金额时按 基础积分 × 档位比例 赠送（向下取整）。仅用于前端预览，实际以服务端为准。 */
  function pointsQuote(amount, pricing) {
    const rate = Number(pricing && pricing.points_per_yuan) || 50;
    const base = Math.floor(amount * rate);
    const tiers = ((pricing && pricing.tiers) || []).slice()
      .sort((a, b) => Number(b.yuan || 0) - Number(a.yuan || 0));
    const tier = tiers.find((t) => amount >= Number(t.yuan || 0));
    const bonus = tier ? Math.floor(base * Number(tier.rate || 0)) : 0;
    return { base, bonus, points: base + bonus, tier };
  }

  function modal() {
    let el = document.getElementById('purchase-modal');
    if (el) return el;
    el = document.createElement('div');
    el.id = 'purchase-modal';
    el.className = 'pur-mask';
    el.hidden = true;
    el.innerHTML = '<div class="pur-card" role="dialog" aria-modal="true" aria-labelledby="pur-title">'
      + '<div class="pur-head"><div><span class="pur-eyebrow">KUNAI 会员与积分</span>'
      + '<h3 id="pur-title">开通会员 / 单独购买积分</h3>'
      + '<p class="pur-sub">会员按月发放平台模型额度与 GPU 标准时；积分永久有效，按实际用量扣减。</p></div>'
      + '<button type="button" class="pur-x" id="pur-close" aria-label="关闭">×</button></div>'
      + '<div class="pur-body"><p class="pur-reason" id="pur-reason" hidden></p>'
      + '<div id="pur-body"><p class="pur-tip">正在读取价目…</p></div></div></div>';
    document.body.appendChild(el);
    el.addEventListener('click', (e) => { if (e.target === el) close(); });
    el.querySelector('#pur-close').onclick = close;
    return el;
  }

  function stopPoll() {
    if (timer) { clearInterval(timer); timer = null; }
  }

  function close() {
    stopPoll();
    activeOrder = '';
    activeItem = '';
    activeAmount = null;
    const el = document.getElementById('purchase-modal');
    if (el) el.hidden = true;
  }

  function fail(msg) {
    const box = document.querySelector('#pur-body .pur-err');
    if (box) { box.textContent = msg || ''; box.hidden = !msg; }
    else toast(msg, true);
  }

  async function loadOptions() {
    if (options) return options;
    const res = await fetch('/api/billing/purchase-options', { credentials: 'same-origin', cache: 'no-store' });
    const data = await res.json();
    if (!res.ok || !data.ok) throw new Error((data && data.detail) || '读取价目失败');
    options = data;
    return data;
  }

  function render() {
    const body = document.getElementById('pur-body');
    const o = options;
    const fmt = (n) => Number(n || 0).toLocaleString('zh-CN');
    const list = o.cards || [];
    const monthCard = list.find((c) => Number(c.days) > 0 && Number(c.days) <= 31) || null;
    const perDay = (c) => (Number(c.days) > 0 ? Number(c.price) / Number(c.days) : 0);
    const bestPerDay = list.length > 1 ? Math.min.apply(null, list.map(perDay)) : -1;
    const cards = list.map((c) => {
      const pd = perDay(c);
      const isBest = list.length > 1 && Math.abs(pd - bestPerDay) < 1e-9;
      const periods = monthCard ? Math.max(1, Math.round(Number(c.days) / Number(monthCard.days))) : 1;
      const save = monthCard && c !== monthCard ? Math.round(Number(monthCard.price) * periods - Number(c.price)) : 0;
      const badge = isBest
        ? '<span class="pur-plan-badge">最划算</span>'
        : (save > 0 ? '<span class="pur-plan-badge">省 ' + yuan(save) + '</span>' : '');
      const meta = '约 ¥' + pd.toFixed(2) + '/天' + (save > 0 ? ' · 立省 ' + yuan(save) : '');
      const buy = o.wechat_pay
        ? '<button type="button" class="pur-buy" data-buy="card:' + esc(c.code) + '">微信支付 ' + yuan(c.price) + '</button>'
        : '';
      return '<div class="pur-plan' + (isBest ? ' best' : '') + '">'
        + '<div class="pur-plan-head"><span class="pur-plan-name">' + esc(c.name) + '</span>' + badge + '</div>'
        + '<div class="pur-plan-price"><span class="cur">¥</span><b>' + fmt(c.price) + '</b>'
        + '<span class="unit">/ ' + fmt(c.days) + ' 天</span></div>'
        + '<div class="pur-plan-meta">' + meta + '</div>'
        + '<p class="pur-plan-tag">' + esc(c.tagline || '') + '</p>'
        + '<ul class="pur-plan-list">'
        + '<li>每 30 天 ' + fmt(c.member_per_month) + ' 会员额度</li>'
        + '<li>每月 ' + fmt(c.ai_yuan_per_month) + ' 元平台大模型额度</li>'
        + '<li>每 30 天 ' + fmt(c.gpu_per_month) + ' GPU 标准时（1 标准时按 ¥'
        + esc(o.gpu_unit_yuan || 2) + ' 抵扣）</li>'
        + (c.bonus_member ? '<li class="bonus">开卡赠送 ' + fmt(c.bonus_member) + ' 会员额度</li>' : '')
        + '</ul>' + buy + '</div>';
    }).join('');
    const gpuPerPeriod = (list[0] || {}).gpu_per_month || 0;
    const gpuAllowed = (o.gpu_cards || []).filter((g) => g.allowed);
    const gpuBlocked = (o.gpu_cards || []).filter((g) => !g.allowed);
    const gpuNote = gpuAllowed.length
      ? '<div class="pur-note"><span class="pur-note-k">GPU 按需代租</span><span>任务结束自动释放、过期作废。每 30 天 '
        + fmt(gpuPerPeriod) + ' 标准时 ≈ '
        + gpuAllowed.map((g) => esc(g.name) + '（¥' + g.price + '/时）约 '
          + (gpuPerPeriod * g.hours_per_unit).toFixed(1) + ' 小时').join('、')
        + '。' + (gpuBlocked.length
          ? '高于 ¥' + esc(o.gpu_unit_yuan || 2) + '/时的卡型（'
            + gpuBlocked.map((g) => esc(g.name)).join('、') + '）不支持会员额度，请自带 GPU 节点。'
          : '')
        + '</span></div>'
      : '';
    const rate = o.points ? o.points.points_per_yuan : 50;
    const presets = POINT_PRESETS.map((amt) => '<button type="button" class="pur-chip" data-amt="'
      + amt + '">' + yuan(amt) + '</button>').join('');
    const pointsBlock = '<div class="pur-points" id="pur-points">'
      + '<div class="pur-points-head"><div><div class="pur-points-title">单独购买积分</div>'
      + '<p class="pur-points-desc">会员额度、平台大模型额度用完后，按积分继续使用；积分永久有效，按平台模型实际费用扣减。</p></div>'
      + '<div class="pur-rate">1 元 = <b>' + fmt(rate) + '</b> 积分</div></div>'
      + (o.wechat_pay
        ? '<div class="pur-chips" role="group" aria-label="快捷金额">' + presets + '</div>'
          + '<div class="pur-buy-row"><label class="pur-amt"><span class="pur-amt-cur">¥</span>'
          + '<input id="pur-yuan" type="number" min="1" max="30000" step="1" value="50" inputmode="numeric" aria-label="购买积分金额（元）"></label>'
          + '<button type="button" class="btn primary pur-amt-btn" id="pur-points-buy">'
          + (canJsapi() ? '微信支付购买积分' : '微信扫码购买积分') + '</button></div>'
          + '<p class="pur-est" id="pur-points-tip"></p>'
        : '<p class="pur-tip">在线支付尚未开通，请联系管理员微信 <b>'
          + esc(o.admin_wechat || '') + '</b> 购买积分。</p>')
      + '</div>';
    const wxNote = (WX_UA && !canJsapi())
      ? '<p class="pur-wxnote">当前在微信内打开：微信内支付尚未开通，请复制本页链接到电脑浏览器打开后扫码支付，或联系管理员微信 <b>'
        + esc(o.admin_wechat || '') + '</b>。</p>'
      : '';
    body.innerHTML =
      (cards ? '<div class="pur-sec"><h4>开通会员</h4><span>微信支付成功后自动开通</span></div>'
        + '<div class="pur-grid">' + cards + '</div>' : '')
      + wxNote + gpuNote + pointsBlock
      + (o.wechat_pay ? '' : '<p class="pur-tip">在线支付尚未开通，请联系管理员微信 <b>'
        + esc(o.admin_wechat || '') + '</b> 开通会员或购买积分。</p>')
      + '<p class="pur-err" role="alert" hidden></p>'
      + '<div id="pur-pay" hidden></div>';
    body.querySelectorAll('[data-buy]').forEach((btn) => {
      btn.onclick = () => buy(btn.dataset.buy, null, btn);
    });
    const pointsBtn = body.querySelector('#pur-points-buy');
    if (pointsBtn) {
      const input = body.querySelector('#pur-yuan');
      const tip = body.querySelector('#pur-points-tip');
      const tiers = (o.points && o.points.tiers) || [];
      const updateTip = () => {
        const amt = Number(input.value) || 0;
        const q = pointsQuote(amt, o.points);
        if (!(amt > 0)) { tip.innerHTML = ''; return; }
        const next = tiers.filter((t) => Number(t.yuan) > amt)
          .sort((a, b) => Number(a.yuan) - Number(b.yuan))[0];
        tip.innerHTML = '预计到账 <b>' + q.points.toLocaleString('zh-CN') + '</b> 积分'
          + (q.bonus > 0
            ? ' <span class="pur-bonus-txt">含 ' + esc(q.tier ? q.tier.name : '') + '赠送 +'
              + q.bonus.toLocaleString('zh-CN') + '</span>'
            : '')
          + (next ? ' <span class="pur-next">· 再充 ' + yuan(next.yuan) + ' 可享 ' + esc(next.name) + '</span>' : '');
      };
      input.oninput = () => {
        body.querySelectorAll('[data-amt]').forEach((c) => c.classList.toggle('on', Number(c.dataset.amt) === Number(input.value)));
        updateTip();
      };
      body.querySelectorAll('[data-amt]').forEach((chip) => {
        chip.onclick = () => {
          input.value = chip.dataset.amt;
          input.oninput();
          input.focus();
        };
      });
      input.oninput();
      pointsBtn.onclick = () => {
        const amt = Number(input.value);
        if (!(amt >= 1 && amt <= 30000)) { fail('购买积分金额需在 1 到 30000 元之间'); input.focus(); return; }
        buy('points', amt, pointsBtn);
      };
    }
  }

  async function buy(item, amount, button) {
    fail('');
    if (button) button.disabled = true;
    try {
      const useJsapi = canJsapi();
      const payload = item === 'points' ? { item, yuan: amount } : { item };
      payload.channel = useJsapi ? 'jsapi' : 'native';
      payload.next = location.pathname || '/';
      const res = await fetch('/api/billing/purchase-orders', {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await res.json().catch(() => ({}));
      if (res.status === 401) throw new Error('请先登录后再购买');
      // 微信内首次支付：后端要求先走公众号静默授权拿 openid，授权回来自动继续下单
      if (res.status === 409 && data.detail && data.detail.code === 'wechat_oauth_required') {
        try {
          sessionStorage.setItem(PENDING_KEY, JSON.stringify({ item, yuan: item === 'points' ? amount : null }));
        } catch (e) { /* 隐私模式下存不了：回来需重新点购买 */ }
        location.href = data.detail.oauth_url;
        return;
      }
      if (!res.ok || !data.ok) throw new Error((data && data.detail) || '下单失败');
      activeItem = item;
      activeAmount = item === 'points' ? amount : null;
      showPay(data.order);
    } catch (e) {
      fail(e.message);
    } finally {
      if (button) button.disabled = false;
    }
  }

  function showPay(order) {
    activeOrder = order.order_no;
    activeItem = order.item || activeItem;
    const host = document.getElementById('pur-pay');
    host.hidden = false;
    if (order.mode === 'jsapi' && order.pay_params) {
      showWechatPay(order);
      return;
    }
    host.innerHTML = '<div class="pur-pay-box"><img src="' + esc(order.qr) + '" alt="微信支付二维码" width="208" height="208">'
      + '<div class="pur-pay-info"><div class="pur-pay-title">请使用微信扫一扫支付 ' + yuan(order.amount) + (activeItem === 'points' ? '（购买积分）' : '') + '</div>'
      + '<p class="pur-pay-status" id="pur-status"><span class="pur-dot"></span>等待支付…</p>'
      + '<p class="pur-pay-order">订单号 ' + esc(order.order_no) + '</p>'
      + '<button type="button" class="btn sm ghost" id="pur-refresh">我已完成支付，刷新状态</button></div></div>';
    host.scrollIntoView({ block: 'nearest' });
    const check = () => poll(order.order_no);
    host.querySelector('#pur-refresh').onclick = check;
    stopPoll();
    timer = setInterval(check, 2500);
  }

  /* ---------- 微信内 JSAPI 支付 ---------- */
  function wechatBridge(cb, onTimeout) {
    if (typeof window.WeixinJSBridge !== 'undefined' && window.WeixinJSBridge.invoke) { cb(); return; }
    let done = false;
    const run = () => {
      if (done) return;
      done = true;
      document.removeEventListener('WeixinJSBridgeReady', run);
      cb();
    };
    document.addEventListener('WeixinJSBridgeReady', run, false);
    setTimeout(() => {
      if (done) return;
      done = true;
      document.removeEventListener('WeixinJSBridgeReady', run);
      if (onTimeout) onTimeout();
    }, 6000);
  }

  function showWechatPay(order) {
    const host = document.getElementById('pur-pay');
    const label = activeItem === 'points' ? '（购买积分）' : '';
    host.innerHTML = '<div class="pur-pay-box"><div class="pur-pay-info"><div class="pur-pay-title">微信支付 ' + yuan(order.amount) + label + '</div>'
      + '<p class="pur-pay-status" id="pur-status"><span class="pur-dot"></span>正在调起微信支付…</p>'
      + '<p class="pur-pay-order">订单号 ' + esc(order.order_no) + '</p>'
      + '<button type="button" class="btn sm ghost" id="pur-wxpay-again" hidden>重新支付</button></div></div>';
    host.scrollIntoView({ block: 'nearest' });
    host.querySelector('#pur-wxpay-again').onclick = () => {
      buy(activeItem, activeItem === 'points' ? activeAmount : null);
    };
    const status = () => document.getElementById('pur-status');
    const again = () => document.getElementById('pur-wxpay-again');
    const failText = (msg) => {
      const s = status();
      if (s) s.textContent = msg;
      const a = again();
      if (a) a.hidden = false;
    };
    wechatBridge(() => {
      try {
        window.WeixinJSBridge.invoke('getBrandWCPayRequest', order.pay_params, (res) => {
          const msg = (res && res.err_msg) || '';
          if (msg === 'get_brand_wcpay_request:ok') {
            const s = status();
            if (s) s.textContent = '支付完成，正在确认权益…';
            const a = again();
            if (a) a.hidden = true;
            stopPoll();
            poll(order.order_no);
            timer = setInterval(() => poll(order.order_no), 1500);
          } else if (msg === 'get_brand_wcpay_request:cancel') {
            failText('已取消支付，可点击「重新支付」继续。');
          } else {
            failText('微信支付未完成，请点击「重新支付」重试。');
          }
        });
      } catch (e) {
        failText('调起微信支付失败，请点击「重新支付」重试。');
      }
    }, () => failText('微信支付组件未就绪，请刷新页面后重试。'));
  }

  /* 授权回调回到站内（?wxpay_oauth=1）后，接着完成跳转前的购买 */
  function resumePending() {
    let raw = null;
    try { raw = sessionStorage.getItem(PENDING_KEY); } catch (e) { raw = null; }
    const params = new URLSearchParams(location.search || '');
    const flag = params.get('wxpay_oauth');
    if (flag) {
      params.delete('wxpay_oauth');
      const q = params.toString();
      try {
        history.replaceState(null, '', location.pathname + (q ? '?' + q : '') + location.hash);
      } catch (e) { /* 忽略 */ }
    }
    if (!raw) return;
    try { sessionStorage.removeItem(PENDING_KEY); } catch (e) { /* 忽略 */ }
    let pending = null;
    try { pending = JSON.parse(raw); } catch (e) { pending = null; }
    if (!pending || !pending.item) return;
    if (flag !== '1') { toast('微信授权未完成，请重试购买', true); return; }
    if (!WX_UA) return;
    openPurchase('', null).then(() => {
      buy(pending.item, pending.item === 'points' ? pending.yuan : null);
    }).catch(() => {});
  }

  async function poll(orderNo) {
    if (orderNo !== activeOrder) return;
    try {
      const res = await fetch('/api/billing/purchase-orders/' + encodeURIComponent(orderNo),
        { credentials: 'same-origin', cache: 'no-store' });
      const data = await res.json();
      const order = (data && data.order) || {};
      const status = order.status;
      if (status === 'paid') {
        stopPoll();
        activeOrder = '';
        const box = document.querySelector('#pur-pay');
        const done = order.item === 'points'
          ? '支付成功' + (order.points ? '，已到账 ' + Number(order.points).toLocaleString('zh-CN') + ' 积分' : '，积分已到账')
          : '支付成功，会员权益已自动开通。';
        if (box) box.innerHTML = '<div class="pur-paid">' + esc(done) + '</div>';
        toast(done);
        options = null;
        const cb = onPaid;
        onPaid = null;
        if (typeof cb === 'function') cb();
      } else if (status === 'cancelled' || status === 'refunded') {
        stopPoll();
        activeOrder = '';
        const tip = document.getElementById('pur-status');
        if (tip) tip.textContent = '订单已关闭，请重新下单。';
      }
    } catch (e) { /* 网络抖动：下一轮继续 */ }
  }

  async function openPurchase(reason, afterPaid, opts) {
    const el = modal();
    onPaid = afterPaid || null;
    stopPoll();
    activeOrder = '';
    activeItem = '';
    const reasonEl = el.querySelector('#pur-reason');
    reasonEl.hidden = !reason;
    reasonEl.textContent = reason || '';
    el.hidden = false;
    try {
      options = null;
      await loadOptions();
      render();
      // 会员额度 / 积分不足时把「单独购买积分」高亮并滚到可见位置
      const focusPoints = (opts && opts.focus === 'points') || /积分|额度/.test(reason || '');
      const block = document.getElementById('pur-points');
      if (focusPoints && block) {
        block.classList.add('pur-focus');
        block.scrollIntoView({ block: 'nearest' });
        const input = block.querySelector('#pur-yuan');
        if (input) input.focus({ preventScroll: true });
      }
    } catch (e) {
      el.querySelector('#pur-body').innerHTML = '<p class="pur-err">' + esc(e.message || '读取价目失败') + '</p>';
    }
  }

  function paywall(res, detail) {
    if (!res || res.status !== 402 || res.headers.get('X-Kunai-Purchase') !== '1') return false;
    const msg = (detail && (detail.message || detail.detail || detail)) || '';
    if (typeof window.openPurchase === 'function') window.openPurchase(typeof msg === 'string' ? msg : '');
    return true;
  }

  window.openPurchase = openPurchase;
  window.kunaiPaywall = paywall;

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', resumePending);
  else resumePending();
})();
