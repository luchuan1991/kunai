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

let signedIn = false;
let selectedRoute = '';
let modalTrigger;

// 从门户工具卡或外部方案链接进入时，保留登录前的目标。
function enterWorkspace() {
  const route = selectedRoute || location.hash;
  location.href = /^#\/(?:projects|project\/[\w.-]+|market|figures|stats|my(?:\/[\w.-]+)?)(?:\?|$)/.test(route) ? '/' + route : '/';
}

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
      + '<span>登录后每天签到可得 2 积分</span></div>'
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
    signedIn = true;
    const u = me.user;
    if (who) {
      // 昵称本身就是「管理员」时不再追加角色，否则顶栏会出现「管理员 · 管理员」
      who.textContent = u.nickname + (u.role === 'admin' && u.nickname !== '管理员' ? ' · 管理员' : '');
    }
    $('#btn-register').hidden = true;
    $('#btn-logout').hidden = false;
    $('#btn-login').textContent = '进入工作台';
    $('#btn-login').onclick = enterWorkspace;
    const st = $('#btn-start');
    if (st) st.onclick = enterWorkspace;
  } else {
    if (who) who.textContent = '';
    $('#btn-logout').hidden = true;
    $('#btn-register').hidden = !(signupPolicy.allow_self_signup || signupPolicy.phone_signup);
    $('#btn-login').textContent = $('#wechat-login').hidden ? '登录' : '登录 / 注册';
    $('#btn-login').onclick = () => openModal('login');
  }
  paintCheckin();
}

/* 门户退出登录：清掉服务端会话与 cookie，回到未登录状态。 */
async function logout() {
  const btn = $('#btn-logout');
  if (btn) btn.disabled = true;
  try {
    await fetch('/api/account/logout', {
      method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' }, body: '{}',
    });
  } catch (e) { /* 网络异常也刷新状态：会话可能已在服务端失效 */ }
  if (btn) btn.disabled = false;
  signedIn = false;
  await syncWho();
}

/* ---------------- 遮罩 ---------------- */
function openModal(tab) {
  const m = $('#modal');
  if (!m) return;
  if (m.hidden) modalTrigger = document.activeElement;
  $('.page').inert = true;
  m.hidden = false;
  switchTab(tab || 'login');
  err('');
  m.querySelector('.auth-form:not([hidden]) input')?.focus();
}

function closeModal() {
  const m = $('#modal');
  if (!m || m.hidden) return;
  m.hidden = true;
  selectedRoute = '';
  $('.page').inert = false;
  modalTrigger?.focus();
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
    enterWorkspace();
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
      macMeta.innerHTML = 'v' + ver + ' · macOS 12+ · '
        + (any ? 'DMG · 打开后把 Kunai 拖到「应用程序」即可安装'
               : '<b>尚未发布</b>，可先使用网页版');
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
            ? 'exe 安装包 · 双击安装，自动创建桌面快捷方式（无需管理员权限）'
            : '<b>尚未发布</b>，可先使用网页版');
    }
  }

  // 本机平台高亮：用户少一次「我该下哪个」的犹豫
  const ua = navigator.userAgent || '';
  const plat = /Mac/i.test(ua) ? 'mac' : (/Windows/i.test(ua) ? 'win' : '');
  const hit = document.querySelector('#dl-' + plat + ' .dlbtn:not(.dis)');
  if (hit && plat === 'win') {
    hit.classList.add('primary');
    const first = $('.dl-group');
    first.before(hit.closest('.dl-group'));
  }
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
  const links = $$('.topnav a');
  const sections = links.map(link => $(link.hash));
  let queued = false;
  const sync = () => {
    queued = false;
    top.classList.toggle('scrolled', window.scrollY > 8);
    const active = sections.filter(section => section.getBoundingClientRect().top <= 100).length - 1;
    links.forEach((link, index) => {
      if (index === active) link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    });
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

let signupChannel = 'email';

/* 当前场景可用的验证方式：邮箱注册 / 手机号注册 / 邮箱找回 / 手机号找回。 */
function signupChannels(mode) {
  const list = [];
  if (mode === 'register') {
    if (signupPolicy.allow_self_signup) list.push('email');
    if (signupPolicy.phone_signup) list.push('phone');
  } else if (mode === 'reset') {
    if (signupPolicy.email_reset) list.push('email');
    if (signupPolicy.phone_reset) list.push('phone');
  }
  return list;
}

function applyChannel(mode, channel) {
  const form = $('#form-email');
  const signup = mode === 'register';
  const channels = signupChannels(mode);
  if (!channels.includes(channel)) channel = channels[0] || 'email';
  signupChannel = channel;
  const phone = channel === 'phone';
  form.dataset.channel = channel;
  $('#signup-channel').hidden = channels.length < 2;
  $$('#signup-channel [data-channel]').forEach(btn => {
    btn.hidden = !channels.includes(btn.dataset.channel);
    btn.setAttribute('aria-selected', String(btn.dataset.channel === channel));
  });
  $('#email-field').hidden = phone;
  $('#phone-field').hidden = !phone;
  form.elements.email.required = !phone;
  form.elements.phone.required = phone;
  $('#mail-status').hidden = true;
  $('#auth-title').textContent = signup ? (phone ? '手机号注册' : '邮箱注册')
    : (phone ? '手机号找回密码' : '找回密码');
  let subtitle;
  if (signup) {
    subtitle = signupPolicy.signup_credit
      ? '新账号获 ' + signupPolicy.signup_credit + ' 体验积分，7 天内有效。'
      : (phone ? '验证手机号后即可进入工作台。' : '验证邮箱后即可进入工作台。');
    if (phone ? signupPolicy.local_sms : signupPolicy.local_mail) {
      subtitle += phone ? ' 本机测试短信写入 webapp/var/accounts/test-sms 目录。'
        : ' 本机测试请使用 @example.test 邮箱，验证码写入本地测试信箱。';
    }
  } else {
    subtitle = phone ? '输入手机号和短信验证码重设密码。' : '仅绑定手机号的账号，请联系管理员重置密码。';
  }
  $('#auth-subtitle').textContent = subtitle;
  if (phone && signupPolicy.local_sms) form.elements.phone.placeholder = '11 位手机号';
  if (!phone && signup && signupPolicy.local_mail) form.elements.email.placeholder = 'name@example.test';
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
  applyChannel(mode, signupChannel);
}

async function requestMail() {
  const form = $('#form-email');
  const fields = form.elements;
  const phone = form.dataset.channel === 'phone';
  if (!fields[phone ? 'phone' : 'email'].reportValidity() || !fields.invite.reportValidity()) return;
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
    const common = {
      purpose: form.dataset.mode, invite: fields.invite.value.trim(),
      challenge: form.dataset.challenge, answer: fields.answer.value.trim(),
    };
    if (phone) {
      await call('/api/account/sms-code', { phone: fields.phone.value.trim(), ...common });
    } else {
      await call('/api/account/email-code', { email: fields.email.value.trim(), ...common });
    }
    status.textContent = phone
      ? (signupPolicy.local_sms
        ? '请查看 webapp/var/accounts/test-sms 中的最新短信，验证码 5 分钟内有效。'
        : '若手机号符合条件，验证码短信将在几分钟内送达。')
      : (signupPolicy.local_mail
        ? '请查看 webapp/var/accounts/test-mail 中的最新邮件，验证码 5 分钟内有效。'
        : '若邮箱符合条件，验证码将在几分钟内送达。请同时检查垃圾邮件。');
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
  const phone = form.dataset.channel === 'phone';
  $('#email-submit').disabled = true;
  err('');
  try {
    const ident = { [phone ? 'phone' : 'email']: phone ? fields.phone.value.trim() : fields.email.value.trim() };
    const payload = { ...ident, password: fields.password.value,
      code: fields.code.value.trim(), invite: fields.invite.value.trim(), accepted: fields.accepted.checked};
    await call(signup ? '/api/account/register' : '/api/account/reset-password', payload);
    form.reset();
    if (signup) {
      enterWorkspace();
    } else {
      $('#form-login').reset();
      $('#form-login').elements.phone.value = payload.email || payload.phone;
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
  const open = policy.allow_self_signup || policy.phone_signup;
  $('#btn-register').hidden = !open || $('#btn-login').textContent === '进入工作台';
  $('#btn-register').onclick = () => openModal('register');
  $('[data-auth="register"]').hidden = !open;
  $('[data-auth="reset"]').hidden = !(policy.email_reset || policy.phone_reset);
  $('#login-hint').hidden = open;
  $$('[data-auth]').forEach(button => {
    button.onclick = () => openModal(button.dataset.auth);
  });
  $$('#signup-channel [data-channel]').forEach(button => {
    button.onclick = () => {
      applyChannel($('#form-email').dataset.mode || 'register', button.dataset.channel);
      refreshCaptcha();
    };
  });
  $('#btn-logout').onclick = logout;
  $('#refresh-captcha').onclick = refreshCaptcha;
  $('#send-code').onclick = requestMail;
  $('#form-email').onsubmit = submitEmail;
  if (open) {
    const both = policy.allow_self_signup && policy.phone_signup;
    const how = both ? '邮箱或手机号' : (policy.phone_signup ? '手机号' : '邮箱');
    const link = $('#access-first a');
    link.href = '#register';
    link.textContent = both ? '验证邮箱或手机号' : (policy.phone_signup ? '验证手机号' : '验证邮箱');
    link.onclick = event => { event.preventDefault(); openModal('register'); };
    $('#intro-access').textContent = policy.invite_required
      ? `使用邀请码和${how}注册。` : `首次使用可通过${how}免费注册。`;
    $('#access-first p').textContent = policy.phone_signup
      ? (policy.allow_self_signup
        ? '选择邮箱或手机号，完成图形验证，获取 6 位验证码。'
        : '输入手机号并完成图形验证，获取 6 位短信验证码。')
      : '输入邮箱并完成图形验证，获取 6 位邮箱验证码。';
    $('#access-second h3').textContent = '设置密码';
    $('#access-second p').textContent = '注册后可使用邮箱或手机号和密码登录，原手机号账号仍可使用。';
    $('#access-faq').textContent = policy.invite_required
      ? `输入邀请码并完成${how}验证，即可注册。` : `点击免费注册并完成${how}验证，即可进入工作台。`;
  }
  if (location.hash === '#register') openModal(open ? 'register' : 'login');
  if (location.hash === '#reset' && (policy.email_reset || policy.phone_reset)) openModal('reset');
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

function bindNavigation() {
  const toggle = $('#menu-toggle');
  const nav = $('#topnav');
  function showMenu(open) {
    toggle.setAttribute('aria-expanded', String(open));
    nav.classList.toggle('open', open);
  }
  toggle.onclick = () => showMenu(!nav.classList.contains('open'));
  document.addEventListener('click', event => {
    if (!toggle.contains(event.target)) showMenu(false);
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && nav.classList.contains('open')) {
      showMenu(false);
      toggle.focus();
    }
  });
  $$('.tool, [data-start]').forEach(link => {
    link.onclick = event => {
      if (signedIn || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      selectedRoute = link.hash;
      openModal('login');
    };
  });

  const steps = $$('.timeline button');
  steps.forEach(step => {
    step.onclick = () => {
      steps.forEach(button => {
        const selected = button === step;
        button.setAttribute('aria-pressed', String(selected));
        document.getElementById(button.getAttribute('aria-controls')).hidden = !selected;
      });
    };
  });
}

/* ---------------- 绑定 ---------------- */
function bind() {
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
  bindNavigation();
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
  if (/^#\/my\/(?:tickets|profile)(?:\?|$)/.test(location.hash)) {
    selectedRoute = location.hash;
    history.replaceState(null, '', location.pathname + location.search + '#login');
  }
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
