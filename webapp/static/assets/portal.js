/* 门户交互：登录 / 注册 / 计划申请。无构建、无依赖。
 *
 * 登录态由后端 httpOnly cookie 承载，本文件**不读写 token**
 * （写 localStorage 等于给 XSS 递钥匙）。它只负责：查 /api/account/me 决定显示
 * 「登录」还是「我的工作台」，以及把表单提交到对应接口。
 */
'use strict';

/* 对外联络邮箱：只在这里定义一次。
 * 之前邮箱散落在 portal.html 页脚、privacy.html、以及本文件的「机构咨询」按钮里，
 * 换一次邮箱要改四处，漏一处就是用户发到废弃地址。
 * HTML 里的 mailto 无法共用这个常量（静态文件不经过构建），那几处仍需手改，
 * 但至少 JS 这里收成一个来源。 */
const CONTACT_MAIL = 'zoukun@stu.gzucm.edu.cn';

const $ = (s, r) => (r || document).querySelector(s);
/* $$ 必须有：initSlides() 里用 $$('#sl-dots .sl-dot') 取圆点。
 * 之前只定义了 $，$$ 未定义 → 抛 ReferenceError →
 * initSlides 在这一行整个中断，后面的翻页绑定、自动播放全都没执行。
 * 表现就是「slide 点不动」，而且控制台一报错，谁都看不出是少了一行。 */
const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));

async function call(path, body) {
  const res = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'same-origin',
    body: JSON.stringify(body || {}),
  });
  let data = {};
  try { data = await res.json(); } catch (e) { data = { ok: false, detail: '返回不是 JSON' }; }
  if (!res.ok || data.ok === false) {
    throw new Error(Array.isArray(data.detail) ? '请检查输入格式' : data.detail || data.error || '请求失败');
  }
  return data;
}

function err(msg) {
  const el = $('#form-err');
  if (el) el.textContent = msg || '';
}

/* ---------------- 签到 ---------------- */
async function paintCheckin() {
  const host = $('#checkin-card');
  if (!host) return;
  let d = null;
  try { d = await fetch('/api/rewards/checkin', { credentials: 'same-origin' }).then((r) => r.json()); }
  catch (e) { d = null; }
  if (!d || !d.logged_in) {
    host.innerHTML = '<div class="ci-l"><b>每日签到</b>'
      + '<span>登录后每天签到可得 10 积分</span></div>'
      + '<button class="btn primary" id="ci-login">登录后签到</button>';
    const b = $('#ci-login');
    if (b) b.onclick = () => openModal('login');
    return;
  }
  const st = d.status || {};
  const days = st.streak_cap || 7;
  host.innerHTML = '<div class="ci-l"><b>每日签到</b>'
    + '<span>' + (st.done ? '今天已签 · 连续 ' + st.streak + ' 天 · 已得 '
      + st.reward_today + ' 算力' : '今天还没签 · 签到可得 ' + st.next_reward + ' 算力')
    + '</span></div>'
    + '<div class="ci-days">' + Array.from({ length: days }, (_, i) => {
      const on = i < Math.min(st.streak || 0, days);
      return '<i class="' + (on ? 'on' : '') + '" title="第 ' + (i + 1) + ' 天：'
        + (st.base + st.bonus_per_day * i) + ' 算力"></i>';
    }).join('') + '</div>'
    + '<button class="btn ' + (st.done ? 'ghost' : 'primary') + '" id="ci-go"'
    + (st.done ? ' disabled' : '') + '>' + (st.done ? '今天已签' : '签到 +'
      + st.next_reward) + '</button>';
  const go = $('#ci-go');
  if (go && !st.done) {
    go.onclick = async () => {
      go.disabled = true;
      try {
        const r = await call('/api/rewards/checkin', {});
        toast('签到成功，+' + r.result.reward + ' 算力（连续 ' + r.result.streak + ' 天）');
        paintCheckin();
        syncWho();
      } catch (e) { toast(e.message, true); go.disabled = false; }
    };
  }
}

/* ---------------- 登录态 ---------------- */
async function syncWho() {
  let me = null;
  try {
    const res = await fetch('/api/account/me', { credentials: 'same-origin' });
    me = await res.json();
  } catch (e) { me = null; }
  const who = $('#who');
  if (me && me.logged_in && me.user) {
    const u = me.user;
    if (who) {
      // 昵称本身就是「管理员」时不再追加角色，否则顶栏会出现「管理员 · 管理员」
      who.textContent = u.nickname + (u.role === 'admin' && u.nickname !== '管理员' ? ' · 管理员' : '');
    }
    $('#btn-register').hidden = true;
    $('#btn-login').textContent = '进入工作台';
    $('#btn-login').onclick = () => { location.href = '/'; };
    const st = $('#btn-start');
    if (st) { st.textContent = '进入科研工作台 →'; st.onclick = () => { location.href = '/'; }; }
  } else {
    if (who) who.textContent = '';
    $('#btn-register').hidden = !signupPolicy.allow_self_signup;
    $('#btn-login').textContent = $('#wechat-login').hidden ? '登录' : '登录 / 注册';
    $('#btn-login').onclick = () => openModal('login');
  }
  paintCheckin();
}

/* ---------------- 遮罩 ---------------- */
function openModal(tab) {
  const m = $('#modal');
  if (!m) return;
  m.hidden = false;
  switchTab(tab || 'login');
  err('');
  const first = m.querySelector('.f:not([hidden]) input');
  if (first) setTimeout(() => first.focus(), 30);
}

function closeModal() {
  const m = $('#modal');
  if (m) m.hidden = true;
  err('');
  if (['#login', '#register', '#reset'].includes(location.hash)) {
    history.replaceState(null, '', location.pathname + location.search);
  }
}

function switchTab(name) {
  document.querySelectorAll('.tab').forEach((t) => t.classList.toggle('on', t.dataset.tab === name));
  const login = $('#form-login');
  if (login) login.hidden = name !== 'login';
  showEmailForm(name);
  err('');
}

/* ---------------- 提交 ---------------- */
async function onLogin(e) {
  e.preventDefault();
  const f = e.target;
  const btn = f.querySelector('button[type=submit]');
  btn.disabled = true;
  err('');
  try {
    await call('/api/account/login', {
      phone: f.querySelector('input[name=phone]').value.trim(),
      password: f.querySelector('input[name=password]').value,
      device: (navigator.userAgentData && navigator.userAgentData.platform) || navigator.platform || 'web',
    });
    // 登录成功才跳转；跳转由服务端 cookie 授权，前端不做鉴权判断
    location.href = '/';
  } catch (ex) {
    err(ex.message);
    btn.disabled = false;
  }
}

/* ---------------- 桌面端下载 ----------------
 * 清单完全由后端 /api/desktop/releases 给出：哪个平台有产物、文件多大、什么版本。
 * 前端**不写死**任何文件名与版本号——写死了改了版本就会下到 404，
 * 而 404 的下载按钮比没有按钮更让人怀疑平台坏了。
 *
 * 没有产物的平台也照样渲染按钮，但置灰 + 注明原因（见 pending_reason），
 * 这样用户知道是「还没发布」，而不是「页面坏了」。
 */
function fmtSize(bytes) {
  if (!bytes && bytes !== 0) return '';
  const n = Number(bytes);
  if (!n) return '';
  if (n >= 1024 ** 3) return (n / 1024 ** 3).toFixed(2) + ' GB';
  if (n >= 1024 ** 2) return (n / 1024 ** 2).toFixed(1) + ' MB';
  return Math.max(1, Math.round(n / 1024)) + ' KB';
}

function dlIcon(tag) {
  return tag === 'zip' ? '<span class="sz">zip</span>' : '<span class="sz">' + tag + '</span>';
}

function dlButton(row, isPrimary) {
  const label = row.label || row.file || '下载';
  if (!row.available) {
    return '<button class="dlbtn dis" type="button" disabled title="' +
      (row.pending_reason || '尚未发布') + '">' +
      '<span class="ic"></span>' + label + dlIcon(row.ext || '—') + '</button>';
  }
  const sz = fmtSize(row.size);
  return '<a class="dlbtn' + (isPrimary ? ' primary' : '') + '" href="' + row.url +
    '" rel="noopener"><span class="ic"></span>' + label +
    (sz ? '<span class="sz">' + sz + '</span>' : '') + '</a>';
}

function paintDesktop(data) {
  if (!data) return;
  const ver = data.version || '';
  const groups = data.groups || {};

  // macOS：按产物 key 排，Apple 芯片在前（绝大多数用户）
  const macHost = $('#dl-mac');
  const macMeta = $('#dl-mac-meta');
  if (macHost) {
    const mac = groups.mac || [];
    macHost.innerHTML = mac.map((r, i) => dlButton(r, i === 0)).join('');
    const any = mac.some((r) => r.available);
    if (macMeta) {
      macMeta.innerHTML = 'v' + ver + ' · macOS 11+ · '
        + (any ? 'DMG · <b>首次打开需在「隐私与安全性」里放行</b>'
               : '<b>尚未发布</b>——需在 macOS 构建机上执行 release/mac/build.sh 产出');
    }
  }

  const winHost = $('#dl-win');
  const winMeta = $('#dl-win-meta');
  if (winHost) {
    const win = groups.win || [];
    winHost.innerHTML = win.map((r, i) => dlButton(r, i === 0)).join('');
    const any = win.some((r) => r.available);
    if (winMeta) {
      winMeta.innerHTML = 'v' + ver + ' · Windows 10/11 x64 · '
        + (any
            ? '免安装 zip · 解压到有写权限的目录后双击 <b>kunai.exe</b>'
            : '<b>尚未发布</b>——需在 Windows 构建机上执行 release/win/build.ps1 产出');
    }
  }

  // 本机平台高亮：用户少一次「我该下哪个」的犹豫
  const ua = navigator.userAgent || '';
  const plat = /Mac/i.test(ua) ? 'mac' : (/Windows/i.test(ua) ? 'win' : '');
  const hit = document.querySelector('#dl-' + plat + ' .dlbtn:not(.dis)');
  if (hit && plat === 'win') hit.classList.add('primary');
}

async function loadDesktop() {
  try {
    const res = await fetch('/api/desktop/releases', { credentials: 'same-origin' });
    if (!res.ok) throw new Error(res.status);
    paintDesktop(await res.json());
  } catch (e) {
    const meta = $('#dl-mac-meta');
    if (meta) meta.textContent = '读取发布清单失败：' + e.message + '（桌面端下载暂不可用）';
    const wm = $('#dl-win-meta');
    if (wm) wm.textContent = '';
  }
}


/* ---------------- 平台板块数字 ----------------
 * 数字读后端，不在 HTML 里写死。读不到就保留占位符，
 * 而不是显示成 0 或 NaN——「358 张」和「0 张」给用户的判断完全不同。
 */
async function loadPlatformStats() {
  try {
    const r = await fetch('/api/desktop/platform-stats', { credentials: 'same-origin' });
    if (!r.ok) return;
    const d = await r.json();
    const set = (sel, v) => {
      const el = $(sel);
      if (el && Number.isInteger(v) && v >= 0) el.textContent = String(v);
    };
    set('#pc-fig-n', d.figures);
    set('#pc-tool-n', d.tools);
    set('#pc-stat-n', d.stats);
    set('#pc-mk-n', d.skills);
    // 指标条（首页大数字）。mn-* 是旧版选择器，保留兼容；m-* 是当前指标条。
    ['#mn-fig', '#m-fig'].forEach((s) => set(s, d.figures));
    ['#mn-stat', '#m-stat'].forEach((s) => set(s, d.stats));
    ['#mn-tool', '#m-tool'].forEach((s) => set(s, d.tools));
    ['#mn-skill', '#m-skill'].forEach((s) => set(s, d.skills));
    // Slide 里的数字
    ['#sl-fig-n'].forEach((s) => set(s, d.figures));
    ['#sl-stat-n'].forEach((s) => set(s, d.stats));
    ['#sl-tool-n'].forEach((s) => set(s, d.tools));
  } catch (e) { /* 静默：数字是装饰，失败不该打断门户 */ }
}


/* ---------------- 显示/隐藏密码 ----------------
 * 只切 type 与一个 data 属性，不做"复制一份明文到另一个框"的花招：
 * 后者会让浏览器密码管理器认不出这是同一个字段，自动填充就失效了。
 * 注意浏览器不允许程序把 type 从 password 改回 text 后再读 value 以外的行为差异，
 * 这里只关心可见性，所以足够。
 */
function bindPwdEye() {
  const eye = $('#pwd-eye');
  const input = document.querySelector('#form-login input[name=password]');
  if (!eye || !input) return;
  eye.onclick = () => {
    const show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    eye.dataset.on = show ? '1' : '0';
    eye.setAttribute('aria-label', show ? '隐藏密码' : '显示密码');
    // 光标回到末尾，避免切换后跳到开头
    const n = input.value.length;
    try { input.setSelectionRange(n, n); } catch (e) { /* 某些类型不支持，忽略 */ }
    input.focus();
  };
}

/* ---------------- 顶栏吸顶状态 ----------------
 * 只有滚过首屏才加 .scrolled（加一条底线 + 极淡阴影）。
 * 用 passive 监听 + requestAnimationFrame 合并，避免滚动时每帧重排。
 */
function initTopScroll() {
  const top = document.querySelector('.top');
  if (!top) return;
  let queued = false;
  const sync = () => {
    queued = false;
    top.classList.toggle('scrolled', window.scrollY > 8);
  };
  window.addEventListener('scroll', () => {
    if (queued) return;
    queued = true;
    requestAnimationFrame(sync);
  }, { passive: true });
  sync();
}

/* ---------------- 滚动渐显 ----------------
 * IntersectionObserver 比监听 scroll 省：滚动回调每帧都触发，
 * 移动端会在滚动时掉帧。这里只在元素首次进入视口时加一次 class 就断开。
 */
function initReveal() {
  const els = document.querySelectorAll('.reveal');
  if (!els.length) return;
  // 不支持 IntersectionObserver 的旧环境：直接显示，不留空白
  if (!('IntersectionObserver' in window)) {
    els.forEach((el) => el.classList.add('in'));
    return;
  }
  const io = new IntersectionObserver((entries) => {
    entries.forEach((e) => {
      if (e.isIntersecting) {
        e.target.classList.add('in');
        io.unobserve(e.target);
      }
    });
  }, { rootMargin: '0px 0px -8% 0px', threshold: 0.08 });
  els.forEach((el) => io.observe(el));
}

/* ---------------- 会员卡邀请 ----------------
 * 只有管理员发出的卡种邀请链接（/portal.html?invite=<码>）才显示卡种与价格。
 * 码无效、没有码、接口失败时 #offer 保持 hidden，门户不出现任何商业内容。
 * 页面上没有支付按钮：用户联系管理员线下付款，由管理员在后台开卡。 */
function offerEsc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
function offerNum(n) { return Number(n || 0).toLocaleString('zh-CN'); }

async function loadOffer() {
  const host = document.getElementById('offer');
  const code = new URLSearchParams(location.search).get('invite');
  if (!host || !code) return;
  let d;
  try {
    d = await (await fetch('/api/membership/offer?invite=' + encodeURIComponent(code))).json();
  } catch (e) { return; }
  const o = d && d.offer;
  if (!o || !Array.isArray(o.cards) || !o.cards.length) return;
  const card = (c) => {
    const bonus = [];
    if (c.bonus_member) bonus.push('另送 ' + offerNum(c.bonus_member) + ' 额度');
    if (c.bonus_gpu) bonus.push('另送 ' + c.bonus_gpu + ' GPU 额度');
    return '<article class="offer-card' + (c.code === o.card ? ' is-pick' : '') + '">'
      + (c.code === o.card ? '<span class="offer-pick">为你推荐</span>' : '')
      + '<h3>' + offerEsc(c.name) + '</h3>'
      + '<p class="offer-price"><b>¥' + offerNum(c.price) + '</b><span>' + c.days + ' 天</span></p>'
      + (c.code !== 'month' ? '<p class="offer-per">约 ¥' + c.per_month + ' / 月</p>' : '<p class="offer-per">&nbsp;</p>')
      + '<p class="offer-tag">' + offerEsc(c.tagline) + '</p>'
      + '<ul>'
      + '<li>每月 ' + offerNum(c.member_per_month) + ' 智能体额度</li>'
      + '<li>每月 ' + c.gpu_per_month + ' GPU 额度（按 ¥2/小时折算）</li>'
      + '<li>每月 ' + offerNum(c.model_per_month) + ' 次大模型调用</li>'
      + '<li>同时运行 ' + c.parallel + ' 个任务</li>'
      + '<li>单文件 ' + (c.upload_mb >= 1024 ? (c.upload_mb / 1024) + ' GB' : c.upload_mb + ' MB')
      + '，个人存储 ' + c.disk_gb + ' GB</li>'
      + bonus.map((b) => '<li class="offer-bonus">' + offerEsc(b) + '</li>').join('')
      + '</ul></article>';
  };
  host.innerHTML = ''
    + '<div class="wrap">'
    + '<div class="sec-head"><h2 id="offer-title">开通会员</h2>'
    + '<p class="sec-lead">每月额度当月有效。额度用完后可以充值积分，积分永久有效。'
    + '手工作图、做表不消耗额度；绑定自己的大模型 Key 后，智能体任务也不消耗。</p></div>'
    + '<div class="offer-grid">' + o.cards.map(card).join('') + '</div>'
    + '<div class="offer-contact">'
    + '<img src="' + offerEsc(o.qr) + '" width="112" height="112" alt="管理员微信二维码，微信号 '
    + offerEsc(o.admin_wechat) + '">'
    + '<div><b>扫码联系管理员开通</b>'
    + '<p>付款后由管理员为你开通账号和会员，本页不在线收款。</p>'
    + '<p>微信号 <b class="offer-wx">' + offerEsc(o.admin_wechat) + '</b></p>'
    + (o.used ? '<p class="offer-used">这个邀请码已使用过，续费同样联系管理员。</p>' : '')
    + '</div></div></div>';
  host.hidden = false;
  if (!location.hash) host.scrollIntoView({ block: 'start' });
}

let signupPolicy = {};
let captchaVersion = 0;
let cooldown;

async function refreshCaptcha() {
  const version = ++captchaVersion;
  const form = $('#form-email');
  form.elements.answer.value = '';
  form.dataset.challenge = '';
  try {
    const response = await fetch('/api/account/captcha', {cache: 'no-store'});
    const data = await response.json();
    if (version !== captchaVersion) return;
    if (!response.ok) throw new Error(data.detail);
    $('#captcha-img').src = data.image;
    form.dataset.challenge = data.challenge;
  } catch (error) {
    err(error.message);
  }
}

function showEmailForm(mode) {
  const form = $('#form-email');
  const signup = mode === 'register';
  form.hidden = mode === 'login';
  form.dataset.mode = mode;
  $('#wechat-login').hidden = !form.hidden || !signupPolicy.wechat_signup;
  $('#mail-status').hidden = true;
  $('#auth-title').textContent = form.hidden ? '登录' : signup ? '邮箱注册' : '找回密码';
  $('#auth-subtitle').textContent = '使用手机号或邮箱登录';
  if (form.hidden) return;
  form.reset();
  $('#auth-subtitle').textContent = signup
    ? (signupPolicy.signup_credit ? '新账号获 ' + signupPolicy.signup_credit + ' 体验积分，7 天内有效。' : '验证邮箱后即可进入工作台。')
    : '仅绑定手机号的账号，请联系管理员重置密码。';
  if (signupPolicy.local_mail) {
    form.elements.email.placeholder = 'name@example.test';
    $('#auth-subtitle').textContent += ' 本机测试请使用 @example.test 邮箱，验证码写入本地测试信箱。';
  }
  const loginId = $('#form-login').elements.phone.value.trim();
  if (!signup && loginId.includes('@')) form.elements.email.value = loginId;
  $('#invite-field').hidden = !signup;
  form.elements.invite.required = signup && signupPolicy.invite_required;
  $('#invite-label').textContent = signupPolicy.invite_required ? '邀请码（必填）' : '邀请码（选填）';
  form.elements.invite.value = signup ? new URLSearchParams(location.search).get('invite') || '' : '';
  $('#terms-label').hidden = !signup;
  form.elements.accepted.required = signup;
  $('#email-submit').textContent = signup ? '免费注册' : '重设密码';
  $('#password-label').textContent = signup ? '设置密码' : '设置新密码';
  $('.modal-card').scrollTop = 0;
  refreshCaptcha();
}

async function requestMail() {
  const form = $('#form-email');
  const fields = form.elements;
  if (!fields.email.reportValidity() || !fields.invite.reportValidity()) return;
  if (!fields.answer.value.trim() || !form.dataset.challenge) {
    err('请先输入图形验证码，点击图片可以换一张');
    fields.answer.focus();
    return;
  }
  const send = $('#send-code');
  send.disabled = true;
  const status = $('#mail-status');
  status.hidden = true;
  err('');
  try {
    await call('/api/account/email-code', {
      email: fields.email.value.trim(), purpose: form.dataset.mode, invite: fields.invite.value.trim(),
      challenge: form.dataset.challenge, answer: fields.answer.value.trim(),
    });
    status.textContent = signupPolicy.local_mail
      ? '请查看 webapp/var/accounts/test-mail 中的最新邮件，验证码 5 分钟内有效。'
      : '若邮箱符合条件，验证码将在几分钟内送达。请同时检查垃圾邮件。';
    status.hidden = false;
    fields.code.focus();
    const end = Date.now() + 60000;
    send.textContent = '60 秒后重发';
    clearInterval(cooldown);
    cooldown = setInterval(() => {
      const left = Math.ceil((end - Date.now()) / 1000);
      if (left > 0) {
        send.textContent = left + ' 秒后重发';
      } else {
        clearInterval(cooldown);
        send.textContent = '重新发送';
        send.disabled = false;
      }
    }, 1000);
  } catch (error) {
    err(error.message);
    send.disabled = false;
  } finally {
    refreshCaptcha();
  }
}

async function submitEmail(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const fields = form.elements;
  if (fields.password.value !== fields.repeat.value) {
    err('两次输入的密码不一致');
    return;
  }
  const signup = form.dataset.mode === 'register';
  $('#email-submit').disabled = true;
  err('');
  try {
    const payload = {email: fields.email.value.trim(), password: fields.password.value,
      code: fields.code.value.trim(), invite: fields.invite.value.trim(), accepted: fields.accepted.checked};
    await call(signup ? '/api/account/register' : '/api/account/reset-password', payload);
    form.reset();
    if (signup) {
      location.href = '/';
    } else {
      $('#form-login').reset();
      $('#form-login').elements.phone.value = payload.email;
      openModal('login');
      $('#auth-subtitle').textContent = '密码已更新，请使用新密码登录。';
    }
  } catch (error) {
    err(error.message);
  } finally {
    $('#email-submit').disabled = false;
  }
}

function setupEmail(policy) {
  signupPolicy = policy;
  const open = policy.allow_self_signup;
  $('#btn-register').hidden = !open || $('#btn-login').textContent === '进入工作台';
  $('#btn-register').onclick = () => openModal('register');
  $('[data-auth="register"]').hidden = !open;
  $('[data-auth="reset"]').hidden = !policy.email_reset;
  $('#login-hint').hidden = open;
  $$('[data-auth]').forEach(button => {
    button.onclick = () => openModal(button.dataset.auth);
  });
  $('#refresh-captcha').onclick = refreshCaptcha;
  $('#send-code').onclick = requestMail;
  $('#form-email').onsubmit = submitEmail;
  if (open) {
    const link = $('#access-first a');
    link.href = '#register';
    link.textContent = '验证邮箱';
    link.onclick = event => { event.preventDefault(); openModal('register'); };
    $('#intro-access').textContent = policy.invite_required ? '使用邀请码和邮箱注册。' : '首次使用可通过邮箱免费注册。';
    $('#access-first p').textContent = '输入邮箱并完成图形验证，获取 6 位邮箱验证码。';
    $('#access-second h3').textContent = '设置密码';
    $('#access-second p').textContent = '注册后可使用邮箱和密码登录，原手机号账号仍可使用。';
    $('#access-faq').textContent = policy.invite_required ? '输入邀请码并完成邮箱验证，即可注册。' : '点击免费注册并验证邮箱，即可进入工作台。';
  }
  if (location.hash === '#register') openModal(open ? 'register' : 'login');
  if (location.hash === '#reset' && policy.email_reset) openModal('reset');
}

async function setupWechat() {
  const messages = {
    unavailable: '微信登录尚未启用，请使用账号密码登录。',
    cancelled: '已取消微信授权，可以重新扫码。',
    expired: '二维码已过期或已使用，请在原浏览器重新扫码。',
    limited: '当前网络注册次数已达上限，请稍后再试。',
    disabled: '该账号已停用，请联系管理员。',
    failed: '微信授权失败，请重新扫码或使用密码登录。',
  };
  const url = new URL(location.href);
  const error = url.searchParams.get('wechat_error');
  if (error) {
    url.searchParams.delete('wechat_error');
    history.replaceState(null, '', url);
    err(Object.hasOwn(messages, error) ? messages[error] : messages.failed);
  }
  const policy = await fetch('/api/account/signup-policy', { cache: 'no-store' })
    .then((r) => r.json()).catch(() => null);
  if (!policy) return;
  setupEmail(policy);
  if (!policy.wechat_signup) return;
  $('#wechat-login').hidden = false;
  $('.ab-contact img').hidden = true;
  $('.ab-contact figcaption').textContent = '账号帮助请联系管理员微信 ' + $('#enterprise-wx').textContent;
  if ($('#btn-login').textContent === '登录') $('#btn-login').textContent = '登录 / 注册';
  $('#auth-title').textContent = '登录 / 注册';
  $('#auth-subtitle').textContent = '点击下方按钮，在微信授权页扫码确认。';
  $('#login-hint').hidden = true;
  $('#intro-access').textContent = '微信扫码即可注册，已有账号可用手机号或邮箱登录。';
  const link = $('#access-first a');
  link.href = '#login';
  link.textContent = '微信扫码注册';
  link.onclick = (event) => { event.preventDefault(); openModal('login'); };
  $('#access-first p').textContent = '点击「微信扫码登录 / 注册」，用微信扫描授权页上的二维码。';
  $('#access-second h3').textContent = '确认登录';
  $('#access-second p').textContent = '在手机上确认授权后，网页会自动进入工作台。';
  $('#access-faq').textContent = '首次微信扫码自动创建普通账号。已有账号请先用密码登录，在「资料与安全」绑定微信，继续使用原有项目和额度。';
}

/* ---------------- 绑定 ---------------- */
function bind() {
  loadOffer();
  const dialog = $('#enterprise-dialog');
  $('#enterprise-zoom').onclick = () => dialog.showModal();
  dialog.onclick = (event) => {
    if (event.target === dialog) dialog.close();
  };
  $('#enterprise-copy').onclick = async (event) => {
    const button = event.currentTarget;
    const id = $('#enterprise-wx');
    try {
      await navigator.clipboard.writeText(id.textContent);
      button.textContent = '已复制';
    } catch {
      window.getSelection().selectAllChildren(id);
      button.textContent = '请手动复制';
    }
    setTimeout(() => { button.textContent = '复制'; }, 2500);
  };
  $('#btn-login').onclick = () => openModal('login');
  // 首屏「进入工作台」：已登录直接进应用（syncWho 会覆盖这里的默认行为），
  const start = $('#btn-start');
  if (start) start.onclick = () => openModal('login');
  // 平台总览区的「进入工作台」与首屏同一个逻辑
  const pstart = $('#plat-start');
  if (pstart) pstart.onclick = () => openModal('login');
  // 场景切换区里每张卡片自带的「进入工作台」按钮
  document.querySelectorAll('[data-start]').forEach((b) => {
    b.onclick = () => openModal('login');
  });
  $('#modal-x').onclick = closeModal;
  bindPwdEye();
  $('#modal').onclick = (e) => { if (e.target.id === 'modal') closeModal(); };
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape') return;
    closeModal();
  });
  loadDesktop();
  loadPlatformStats();
  paintArt();
  initSlides();
  initReveal();
  initTopScroll();
  document.querySelectorAll('.tab').forEach((t) => {
    t.onclick = () => switchTab(t.dataset.tab);
  });
  $('#form-login').onsubmit = onLogin;
  if (location.hash === '#login') {
    openModal('login');
  }
  setupWechat();
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', () => { bind(); syncWho(); });
} else {
  bind();
  syncWho();
}

/* ---------------- 插画注入 ----------------
 * HTML 里只写 data-art="名字"，插画由这里统一注入。
 * 好处是改插画只需动 portal_art.js 一处，页面结构与图彻底解耦；
 * 坏处是禁用 JS 时看不到图——但门户本身依赖 JS 渲染方案卡与数字，
 * 这个前提本来就成立，不算新增风险。
 */
function paintArt() {
  if (typeof art !== 'function') return;
  document.querySelectorAll('[data-art]').forEach((el) => {
    const name = el.dataset.art;
    const size = Number(el.dataset.size || 0);
    const side = el.dataset.artPos === 'side';
    const svg = art(name, size || (side ? 68 : 0) || undefined);
    // 关键区分：data-art 既可能挂在**空容器**上（插画就是它的全部内容，
    // 比如 `.fc-art`、`.sl-art`），也可能挂在**整张卡片**上（插画只是角落装饰，
    // 卡片里还有标题和说明）。
    // 一律 innerHTML 覆盖会把整张卡的文案冲掉——实测平台区四张小卡就变成了空白框。
    // 所以：带 data-art-pos 的视为"装饰"，只追加一个子元素；其余视为"容器"，整体替换。
    if (side) {
      el.insertAdjacentHTML('beforeend', '<span class="art-side">' + svg + '</span>');
    } else {
      el.innerHTML = svg;
      if (size) el.classList.add('art-sm');
    }
  });
}

/* ---------------- 关键能力 Slide ----------------
 * 三条设计约束，都是从"用户正在读"这个状态出发：
 * 1. 自动播放 7 秒一屏，但**鼠标移进就暂停**——正读着被翻走是最差体验。
 * 2. 用户手动翻页后**永久停止**自动播放，不再自作聪明地恢复。
 * 3. 浏览器标签页切换到后台时暂停（visibilitychange），
 *    否则回来时已经翻了好几屏，用户得重新翻回去。
 */
const Slides = {
  i: 0,
  n: 0,
  timer: null,
  paused: false,
  manual: false,
  DUR: 7000,
};

function initSlides() {
  const track = $('#sl-track');
  if (!track) return;
  const slides = Array.from(track.children);
  Slides.n = slides.length;
  if (!Slides.n) return;

  const dots = $$('#sl-dots .sl-dot');
  const prog = $('#sl-prog');

  const go = (i, byUser) => {
    Slides.i = (i + Slides.n) % Slides.n;
    track.style.transform = `translateX(-${Slides.i * 100}%)`;
    dots.forEach((d, k) => d.classList.toggle('on', k === Slides.i));
    if (byUser) { Slides.manual = true; stopAuto(); }
    restartProgress();
  };

  const restartProgress = () => {
    if (!prog) return;
    prog.style.animation = 'none';
    // 强制回流，否则同一个动画名不会重新跑
    void prog.offsetWidth;
    if (!Slides.manual && !Slides.paused) {
      prog.style.animation = `slProg ${Slides.DUR}ms linear forwards`;
    } else {
      prog.style.width = '0%';
    }
  };

  const startAuto = () => {
    stopAuto();
    if (Slides.manual) return;
    Slides.timer = setInterval(() => {
      if (Slides.paused) return;
      go(Slides.i + 1, false);
    }, Slides.DUR);
    restartProgress();
  };
  const stopAuto = () => {
    if (Slides.timer) { clearInterval(Slides.timer); Slides.timer = null; }
  };

  $('#sl-prev').onclick = () => go(Slides.i - 1, true);
  $('#sl-next').onclick = () => go(Slides.i + 1, true);
  dots.forEach((d) => { d.onclick = () => go(Number(d.dataset.i), true); });

  const stage = $('#sl-stage');
  stage.addEventListener('mouseenter', () => { Slides.paused = true; restartProgress(); });
  stage.addEventListener('mouseleave', () => { Slides.paused = false; restartProgress(); });
  // 触屏没有 hover：手指按下时也别翻
  stage.addEventListener('touchstart', () => { Slides.paused = true; restartProgress(); },
    { passive: true });
  stage.addEventListener('touchend', () => {
    setTimeout(() => { Slides.paused = false; restartProgress(); }, 3000);
  }, { passive: true });

  document.addEventListener('visibilitychange', () => {
    Slides.paused = document.hidden;
    restartProgress();
  });

  // 键盘左右键：仅在 slide 区域可见时生效，避免和页面其他区域抢键
  document.addEventListener('keydown', (e) => {
    if (!document.body.contains(track)) return;
    const r = stage.getBoundingClientRect();
    if (r.bottom < 0 || r.top > window.innerHeight) return;
    if (e.target && /INPUT|TEXTAREA|SELECT/.test(e.target.tagName)) return;
    if (e.key === 'ArrowLeft') go(Slides.i - 1, true);
    if (e.key === 'ArrowRight') go(Slides.i + 1, true);
  });

  // 屏幕外不自动播：用户还没滚到这里，翻了也白翻
  if ('IntersectionObserver' in window) {
    new IntersectionObserver((es) => {
      es.forEach((en) => {
        if (en.isIntersecting) startAuto();
        else stopAuto();
      });
    }, { threshold: 0.35 }).observe(stage);
  } else {
    startAuto();
  }

  go(0, false);
}
