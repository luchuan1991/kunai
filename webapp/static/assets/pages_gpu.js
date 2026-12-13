/* GPU 节点：登记自己的 AutoDL 实例 SSH。
 *
 * 为什么单独一页：平台级 AutoDL Token 只有部署者能配；用户手里的实例
 * （`ssh -p 41139 root@connect.bjb1.seetacloud.com`）本来就是现成算力。
 * 这一页只做三件事：登记 → 探活 → 设默认。凭据只进不出，列表里只显示末四位。
 *
 * 权限在界面上也要看得见：共享节点带「平台」标记，普通用户拿到的操作按钮
 * 只有「测试」——按了才报 403 是更差的做法。
 */
'use strict';

const GN = {
  nodes: [], scope: 'mine', isAdmin: false, ssh: true,
  editing: 0, busy: '', msg: null, err: '', needLogin: false,
};

Pages.gpu = function (view) {
  setTitle('GPU 节点', '<a href="#/">科研工作台</a> / <a href="#/compute">算力与选型</a> / GPU 节点',
    'serving');
  view.onclick = null;
  view.innerHTML = '<div class="gn"><div class="empty">正在读取节点…</div></div>';
  gnLoad(view);
};

async function gnApi(path, body, method) {
  const opt = { method: method || (body ? 'POST' : 'GET'), credentials: 'same-origin' };
  if (body) {
    opt.headers = { 'Content-Type': 'application/json' };
    opt.body = JSON.stringify(body);
  }
  const r = await fetch(path, opt);
  let d = {};
  try { d = await r.json(); } catch (e) { d = {}; }
  if (!r.ok || d.ok === false) {
    const det = d.detail;
    const msg = (typeof det === 'string' ? det : (det && det.message)) || d.error
      || ('请求失败（' + r.status + '）');
    const err = new Error(msg);
    err.status = r.status;
    throw err;
  }
  return d;
}

async function gnLoad(view) {
  try {
    const d = await gnApi('/api/gpu/nodes?scope=' + encodeURIComponent(GN.scope));
    GN.nodes = d.nodes || [];
    GN.isAdmin = !!d.is_admin;
    GN.ssh = d.ssh_available !== false;
    GN.err = '';
    GN.needLogin = false;
  } catch (e) {
    GN.nodes = [];
    GN.err = e.message;
    GN.needLogin = e.status === 401;
    if (e.status === 401) GN.isAdmin = false;
  }
  gnRender(view);
}

function gnChip(txt, cls) {
  return '<span class="chip ' + (cls || '') + '">' + esc(txt) + '</span>';
}

function gnRender(view) {
  const n = GN.nodes;
  const shell = document.createElement('div');
  shell.className = 'gn';
  shell.innerHTML = ''
    + '<section class="gn-hero">'
    + '  <div><h2>GPU 节点</h2>'
    + '  <p class="sub">把 AutoDL 实例的 SSH 填进来，任务就可以直接在这台机器上跑：'
    + '不占平台 GPU 小时额度，也不受平台 AutoDL 余额限制。凭据加密保存，只显示末四位。</p></div>'
    + (GN.isAdmin ? '<div class="prow" role="group" aria-label="查看范围">'
      + '<button type="button" class="pchip' + (GN.scope === 'mine' ? ' on' : '')
      + '" data-scope="mine">我的</button>'
      + '<button type="button" class="pchip' + (GN.scope === 'all' ? ' on' : '')
      + '" data-scope="all">全部用户</button></div>' : '')
    + '</section>'
    + (!GN.ssh ? '<div class="note warn">本机找不到 SSH 客户端：Windows 装 PuTTY（plink/pscp）'
      + '或启用 OpenSSH，Linux/macOS 装 sshpass。装好后刷新本页。</div>' : '')
    + (GN.err ? '<div class="note err">' + esc(GN.err)
      + (GN.needLogin ? ' <a href="/portal.html">去登录</a>' : '') + '</div>' : '')
    + (GN.msg ? '<div class="note ' + GN.msg.cls + '">' + GN.msg.html + '</div>' : '')
    + '<section class="gn-main">'
    + '  <div class="gn-list-col">' + gnListHtml(n) + '</div>'
    + '  <div class="gn-form-col">' + gnFormHtml() + '</div>'
    + '</section>';
  view.innerHTML = '';
  view.appendChild(shell);
  gnBind(view);
}

function gnListHtml(nodes) {
  if (!nodes.length) {
    return '<div class="pr-empty">还没有登记节点。右边填一台 AutoDL 实例，'
      + '或让管理员加一台平台共享机器。</div>';
  }
  return '<ul class="gn-list">' + nodes.map((n) => {
    const canWrite = GN.isAdmin || !!n.mine;
    const st = n.status === 'ok' ? ['可用', 'ok'] : n.status === 'fail' ? ['连接失败', 'err'] : ['未测试', 'wait'];
    const authTxt = n.auth === 'key' ? '私钥' : '密码';
    return '<li class="gn-row' + (GN.editing === n.id ? ' editing' : '') + '">'
      + '<div class="gn-row-h"><b>' + esc(n.name) + '</b>'
      + gnChip(st[0], st[1])
      + (n.is_default ? gnChip('默认', 'run') : '')
      + (n.shared ? gnChip('平台共享', '') : '')
      + (GN.scope === 'all' && !n.shared ? '<span class="sub">' + esc(n.owner_name || '') + '</span>' : '')
      + '</div>'
      + '<div class="sub gn-addr mono">' + esc(n.username + '@' + n.host + ':' + n.port)
      + ' · ' + authTxt + ' ' + esc(n.secret_hint || '—')
      + (n.workdir ? ' · ' + esc(n.workdir) : '') + '</div>'
      + (n.message ? '<div class="gn-msg">' + esc(n.message) + '</div>' : '')
      + '<div class="gn-act">'
      + '<button class="btn sm" type="button" data-test="' + n.id + '"'
      + (GN.busy === 'test' + n.id ? ' disabled' : '') + '>'
      + (GN.busy === 'test' + n.id ? '连接中…' : '测试连接') + '</button>'
      + (canWrite ? '<button class="btn sm ghost" type="button" data-edit="' + n.id + '">编辑</button>' : '')
      + (canWrite && !n.is_default ? '<button class="btn sm ghost" type="button" data-default="'
        + n.id + '">设为默认</button>' : '')
      + (canWrite ? '<button class="btn sm danger" type="button" data-del="' + n.id + '">删除</button>' : '')
      + '</div></li>';
  }).join('') + '</ul>';
}

function gnFormHtml() {
  const e = GN.editing ? GN.nodes.find((x) => x.id === GN.editing) : null;
  const v = (k, d) => (e && e[k] != null && e[k] !== '' ? e[k] : (d || ''));
  return '<form class="gn-form" id="gn-form" novalidate>'
    + '<div class="gn-form-h"><h3>' + (e ? '编辑节点' : '登记新节点') + '</h3>'
    + (e ? '<button class="btn sm ghost" type="button" id="gn-cancel">取消</button>' : '')
    + '</div>'
    + '<label class="field"><span>粘贴 AutoDL 的 ssh 命令（自动识别主机与端口）</span>'
    + '<input id="gn-ssh" autocomplete="off" spellcheck="false"'
    + ' placeholder="ssh -p 41139 root@connect.bjb1.seetacloud.com"></label>'
    + '<div class="gn-grid">'
    + '<label class="field"><span>主机</span><input id="gn-host" value="' + esc(v('host')) + '"'
    + ' placeholder="connect.bjb1.seetacloud.com"></label>'
    + '<label class="field"><span>端口</span><input id="gn-port" inputmode="numeric"'
    + ' value="' + esc(v('port', '')) + '" placeholder="41139"></label>'
    + '<label class="field"><span>用户名</span><input id="gn-user" value="' + esc(v('username', 'root')) + '"></label>'
    + '<label class="field"><span>名称（可选）</span><input id="gn-name" maxlength="60"'
    + ' value="' + esc(v('name')) + '" placeholder="我的 4090"></label>'
    + '</div>'
    + '<div class="gn-auth" role="group" aria-label="认证方式">'
    + '<label><input type="radio" name="gn-auth" value="password"'
    + ((v('auth', 'password') === 'key') ? '' : ' checked') + '> 密码</label>'
    + '<label><input type="radio" name="gn-auth" value="key"'
    + ((v('auth') === 'key') ? ' checked' : '') + '> 私钥</label>'
    + '</div>'
    + '<label class="field"><span id="gn-secret-l">SSH 密码' + (e ? '（留空表示不改）' : '') + '</span>'
    + '<input id="gn-secret" type="password" autocomplete="new-password"'
    + ' placeholder="' + (e ? '不修改就留空' : 'AutoDL 实例详情里的 root 密码') + '"></label>'
    + '<label class="field"><span>远端工作目录（可选）</span><input id="gn-workdir"'
    + ' value="' + esc(v('workdir')) + '" placeholder="~/kunai/jobs"></label>'
    // 私钥口令：加密私钥的第二段凭据，密码登录用不到
    + '<label class="field" id="gn-pass-row"><span>私钥口令（加密私钥才需要，可留空）</span>'
    + '<input id="gn-pass" type="password" autocomplete="new-password"'
    + ' placeholder="' + (e && e.has_passphrase ? '已保存 ' + esc(e.passphrase_hint || '****') + '，留空不改' : '没有口令就留空') + '"></label>'
    + '<div class="gn-opts">'
    + (GN.isAdmin ? '<label><input type="checkbox" id="gn-shared"' + (e && e.shared ? ' checked' : '')
      + '> 平台共享（所有用户可用）</label>' : '')
    + '<label><input type="checkbox" id="gn-default"'
      + ((e ? e.is_default : GN.nodes.length === 0) ? ' checked' : '') + '> 设为默认节点</label>'
    + '</div>'
    + '<div class="gn-form-f">'
    + '<button class="btn primary" type="submit"' + (GN.busy === 'save' ? ' disabled' : '') + '>'
    + (GN.busy === 'save' ? '保存中…' : (e ? '保存修改' : '添加节点')) + '</button>'
    + '<span class="sub">保存后可点「测试连接」验证</span>'
    + '</div></form>';
}

function gnBind(view) {
  const shell = $('.gn', view);
  if (!shell) return;
  shell.addEventListener('submit', (ev) => {
    if (ev.target.id === 'gn-form') { ev.preventDefault(); gnSave(view); }
  });
  shell.addEventListener('input', (ev) => {
    if (ev.target.id === 'gn-ssh') gnFillFromCommand(ev.target.value);
    if (ev.target.name === 'gn-auth') gnSyncSecretField();
  });
  shell.addEventListener('change', (ev) => {
    if (ev.target.name === 'gn-auth') gnSyncSecretField();
  });
  view.onclick = (ev) => {
    const sc = ev.target.closest('[data-scope]');
    if (sc) { GN.scope = sc.dataset.scope; gnLoad(view); return; }
    const t = ev.target.closest('[data-test]');
    if (t) { gnTest(view, +t.dataset.test); return; }
    const ed = ev.target.closest('[data-edit]');
    if (ed) { GN.editing = +ed.dataset.edit; GN.msg = null; gnRender(view); return; }
    if (ev.target.closest('#gn-cancel')) { GN.editing = 0; gnRender(view); return; }
    const df = ev.target.closest('[data-default]');
    if (df) { gnDefault(view, +df.dataset.default); return; }
    const dl = ev.target.closest('[data-del]');
    if (dl) { gnDelete(view, +dl.dataset.del); }
  };
}

/* 粘贴整行 ssh 命令时把主机/端口/用户名带出来，省得用户自己拆 */
function gnFillFromCommand(text) {
  const s = String(text || '').trim();
  if (!s) return;
  let host = '';
  let port = 0;
  let user = '';
  const mp = s.match(/(?:^|\s)-p\s*(\d{1,5})(?:\s|$)/);
  if (mp) port = +mp[1];
  const mu = s.match(/([A-Za-z0-9._-]+)@([A-Za-z0-9._-]+)/);
  if (mu) { user = mu[1]; host = mu[2]; }
  if (!host) {
    const tok = s.split(/\s+/).pop();
    if (tok.indexOf('@') >= 0) { const p = tok.split('@'); user = p[0]; host = p[1]; }
    else host = tok;
    const hp = host.split(':');
    if (hp.length === 2 && /^\d+$/.test(hp[1])) { host = hp[0]; port = +hp[1]; }
  }
  if (host) $('#gn-host').value = host;
  if (port) $('#gn-port').value = port;
  if (user) $('#gn-user').value = user;
}

function gnSyncSecretField() {
  const key = document.querySelector('input[name="gn-auth"]:checked')?.value === 'key';
  const f = $('#gn-secret');
  const l = $('#gn-secret-l');
  const row = $('#gn-pass-row');
  if (!f) return;
  f.type = key ? 'text' : 'password';
  f.placeholder = key ? '粘贴私钥全文（-----BEGIN …）' : 'AutoDL 实例详情里的 root 密码';
  if (l) l.textContent = key ? 'SSH 私钥' + (GN.editing ? '（留空表示不改）' : '')
    : 'SSH 密码' + (GN.editing ? '（留空表示不改）' : '');
  // 口令只对私钥有意义：密码登录时藏起来，免得用户以为还要再填一个密码
  if (row) row.hidden = !key;
}

async function gnSave(view) {
  const authEl = document.querySelector('input[name="gn-auth"]:checked');
  const body = {
    name: ($('#gn-name') || {}).value || '',
    host: ($('#gn-host') || {}).value || '',
    port: parseInt(($('#gn-port') || {}).value || '0', 10) || 0,
    username: ($('#gn-user') || {}).value || '',
    auth: authEl ? authEl.value : 'password',
    secret: ($('#gn-secret') || {}).value || '',
    passphrase: ($('#gn-pass') || {}).value || '',
    workdir: ($('#gn-workdir') || {}).value || '',
    shared: !!($('#gn-shared') && $('#gn-shared').checked),
    is_default: !!($('#gn-default') && $('#gn-default').checked),
  };
  GN.busy = 'save';
  gnSetBusy(view);
  try {
    const d = GN.editing
      ? await gnApi('/api/gpu/nodes/' + GN.editing, body, 'PATCH')
      : await gnApi('/api/gpu/nodes', body);
    GN.msg = { cls: 'ok', html: '已保存：' + esc(d.node.name) + '。可点「测试连接」验证。' };
    GN.editing = 0;
  } catch (e) {
    GN.msg = { cls: 'err', html: esc(e.message) };
  }
  GN.busy = '';
  await gnLoad(view);
}

async function gnTest(view, id) {
  GN.busy = 'test' + id;
  GN.msg = null;
  gnSetBusy(view);
  try {
    const d = await gnApi('/api/gpu/nodes/' + id + '/test', {});
    GN.msg = d.ok
      ? { cls: 'ok', html: '连接成功：' + esc((d.message || '').slice(0, 160) || '已连通') }
      : { cls: 'err', html: '连接失败：' + esc((d.message || '未知错误').slice(0, 200)) };
  } catch (e) {
    GN.msg = { cls: 'err', html: '连接失败：' + esc(e.message) };
  }
  GN.busy = '';
  await gnLoad(view);
}

async function gnDefault(view, id) {
  try {
    await gnApi('/api/gpu/nodes/' + id + '/default', {});
    GN.msg = { cls: 'ok', html: '已设为默认节点。' };
  } catch (e) {
    GN.msg = { cls: 'err', html: esc(e.message) };
  }
  await gnLoad(view);
}

async function gnDelete(view, id) {
  const node = GN.nodes.find((x) => x.id === id);
  if (!window.confirm('删除节点「' + (node ? node.name : id) + '」？保存的凭据会一起删掉。')) return;
  try {
    await gnApi('/api/gpu/nodes/' + id, null, 'DELETE');
    GN.msg = { cls: 'ok', html: '已删除。' };
    if (GN.editing === id) GN.editing = 0;
  } catch (e) {
    GN.msg = { cls: 'err', html: esc(e.message) };
  }
  await gnLoad(view);
}

function gnSetBusy(view) {
  /* 只改按钮文案，不整页重绘：重绘会把用户正在填的表单清空 */
  const shell = $('.gn', view);
  if (!shell) return;
  shell.querySelectorAll('[data-test]').forEach((b) => {
    const on = GN.busy === 'test' + b.dataset.test;
    b.disabled = on;
    if (on) b.textContent = '连接中…';
  });
  const sub = shell.querySelector('.gn-form button[type="submit"]');
  if (sub) {
    sub.disabled = GN.busy === 'save';
    sub.textContent = GN.busy === 'save' ? '保存中…' : (GN.editing ? '保存修改' : '添加节点');
  }
}
