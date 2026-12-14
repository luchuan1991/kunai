/* GPU 节点：本地试跑、登记 SSH 实例、检查连接和指定计算任务。 */
'use strict';

Pages.gpu = function (view) {
  setTitle('GPU 节点', '<a href="#/">科研工作台</a> / GPU 节点', 'serving');
  view.onclick = null;
  const root = document.createElement('div');
  root.className = 'gn';
  view.replaceChildren(root);
  const find = (selector) => root.querySelector(selector);
  const base = '/api/gpu/nodes';
  const autoDLUrl = 'https://www.autodl.com/home';
  let nodes = [];
  let admin = false;
  let scope = 'mine';
  let ssh = false;
  let selected = null;
  let busy = false;
  let editing = null;

  root.innerHTML = `
    <section class="gn-local" aria-label="本地计算环境">
      <img src="assets/img/gpu-server.webp" alt="" width="720" height="480">
      <div class="gn-local-body">
        <div class="gn-line"><h2>本地计算环境</h2><span id="gn-mode" role="status">正在检测…</span></div>
        <div id="gn-specs"></div>
        <div class="gn-line">
          <a class="gn-btn primary" href="#/run/kunai_std.ml.split%3Asplit_cohort"
            title="在本地打开临床队列划分示例，确认参数后运行">${ic('ml', 16)} 打开 CPU 示例</a>
          <a class="gn-btn" href="#/compute" title="根据任务类型和数据规模估算资源需求">算力选型 ${ic('arrowUpRight', 15)}</a>
        </div>
      </div>
    </section>
    <div class="gn-layout">
      <section class="gn-panel gn-pool" aria-label="远程节点">
        <header class="gn-between"><div class="gn-line"><h2>远程节点</h2><span id="gn-count"></span></div>
          <button class="gn-btn primary" type="button" id="gn-add" hidden>＋ 接入节点</button></header>
        <div id="gn-filters" hidden>
          <div id="gn-scope" class="gn-segment" role="group" aria-label="查看范围" hidden>
            <button data-scope="mine" title="显示我的节点和平台共享节点">我可用的</button>
            <button data-scope="all" title="管理所有用户的节点">全部用户</button>
          </div>
          <input type="search" id="gn-search" aria-label="搜索节点" placeholder="搜索名称、主机或所有者" hidden>
        </div>
        <div id="gn-list" aria-live="polite">正在读取节点…</div>
        <div id="gn-ssh-state" hidden></div>
      </section>
      <section class="gn-panel gn-side" id="gn-side" aria-label="节点配置" tabindex="-1" hidden></section>
    </div>
    <section class="gn-panel gn-autodl" aria-labelledby="gn-autodl-title">
      <header class="gn-between">
        <h2 id="gn-autodl-title">AutoDL 云 GPU</h2>
        <a class="gn-btn" href="${autoDLUrl}" target="_blank" rel="noopener noreferrer">
          新窗口打开 ${ic('arrowUpRight', 15)}
        </a>
      </header>
      <iframe src="${autoDLUrl}" title="AutoDL 云 GPU 选型与租用" loading="lazy" referrerpolicy="no-referrer"></iframe>
    </section>`;

  function metric(icon, title, value) {
    return `<div><span>${ic(icon, 15)}${title}</span><strong>${esc(String(value))}</strong></div>`;
  }

  async function hardware() {
    try {
      const { hardware: hw } = await gnRequest('/api/compute/status?local_only=true');
      if (!root.isConnected) return;
      const gpu = hw.gpu && hw.gpu !== '无 NVIDIA 显卡';
      find('#gn-mode').textContent = gpu ? '已检测到 GPU' : 'CPU 模式';
      find('#gn-specs').innerHTML = metric('cpu', '逻辑处理器', hw.cpus ? hw.cpus + ' 核' : '未知')
        + metric('layers', '系统内存', hw.ram_gb ? Number(hw.ram_gb.toFixed(1)) + ' GB' : '未知')
        + metric('serving', 'NVIDIA GPU', gpu ? hw.gpu : '未检测到')
        + metric('dl', 'PyTorch', hw.torch || '未安装');
    } catch (error) {
      find('#gn-mode').textContent = '检测失败';
      find('#gn-specs').innerHTML = '<button class="gn-btn" id="gn-retry-hw">重新检测本机</button>';
      find('#gn-retry-hw').onclick = hardware;
    }
  }

  const status = (node) => node.status === 'ok' ? '连接成功' : node.status === 'fail' ? '连接失败' : '待测试';
  const address = (node) => node.username + '@' + node.host + ':' + node.port;
  const owner = (node) => node.shared ? '平台共享' : node.mine ? '个人' : node.owner_name;
  const preferred = () => nodes.find((n) => n.mine && n.is_default)
    || nodes.find((n) => n.shared && n.is_default) || nodes[0];

  function list() {
    find('#gn-count').textContent = nodes.length;
    find('#gn-add').hidden = !nodes.length;
    find('#gn-filters').hidden = !admin && nodes.length < 5;
    find('#gn-scope').hidden = !admin;
    root.querySelectorAll('[data-scope]').forEach((b) => {
      b.setAttribute('aria-pressed', String(b.dataset.scope === scope));
    });
    const search = find('#gn-search');
    search.hidden = nodes.length < 5;
    const q = search.hidden ? '' : search.value.trim().toLowerCase();
    const results = nodes.filter((n) => [n.name, address(n), owner(n)].join(' ').toLowerCase().includes(q));
    const host = find('#gn-list');
    if (!nodes.length) {
      host.innerHTML = `<div class="gn-guide">
        <h3>接入你的第一台 GPU</h3>
        <p>已有 AutoDL 实例或其他 SSH 服务器？按以下步骤连接。</p>
        <ol>
          <li><i>${ic('cloud', 20)}</i><div><b>获取连接信息</b><p>启动实例，在控制台复制 SSH 登录指令。</p></div></li>
          <li><i>${ic('privacy', 20)}</i><div><b>保存并测试</b><p>填入密码或私钥，检查能否连接远程主机。</p></div></li>
          <li><i>${ic('jobs', 20)}</i><div><b>创建计算任务</b><p>选择节点和任务模板，上传数据后提交运行。</p></div></li>
        </ol></div>`;
    } else {
      host.innerHTML = results.map((n) => `
        <button type="button" class="gn-node" data-node="${n.id}" aria-pressed="${n.id === selected}">
          <i>${ic('serving', 20)}</i>
          <span class="gn-node-copy"><span class="gn-line"><b>${esc(n.name)}</b>
            ${n.is_default ? '<small>默认</small>' : ''}</span>
            <span class="gn-address">${esc(address(n))}</span>
            <span class="gn-line">${esc(owner(n))}<span class="gn-state" data-state="${esc(n.status)}">${status(n)}</span></span>
          </span>${ic('chevron', 16)}
        </button>`).join('') || '<p class="gn-muted">没有匹配的节点，请更换关键词。</p>';
    }
    const client = find('#gn-ssh-state');
    client.hidden = false;
    client.dataset.state = ssh ? 'ok' : 'warn';
    client.innerHTML = ic('tune', 16) + (ssh ? 'SSH 客户端已就绪' : '未检测到 SSH 客户端。安装后刷新页面再测试。');
  }

  function showNode(n, message = '', failed = false) {
    const side = find('#gn-side');
    editing = null;
    selected = n.id;
    list();
    side.hidden = false;
    const writable = n.mine || admin;
    const runnable = n.mine || n.shared;
    const checked = n.last_check_at ? new Date(n.last_check_at * 1000).toLocaleString('zh-CN', { hour12: false }) : '尚未测试';
    const row = (label, value) => `<dt>${label}</dt><dd>${esc(value)}</dd>`;
    side.innerHTML = `
      <header class="gn-between"><h2>${esc(n.name)}</h2>
        <span class="gn-state" data-state="${esc(n.status)}">${status(n)}</span></header>
      <div class="gn-detail">
        <dl>
          ${row('所属范围', owner(n) + (n.is_default ? ' · 默认节点' : ''))}
          ${row('登录地址', address(n))}
          ${row('认证方式', (n.auth === 'key' ? 'SSH 私钥' : 'SSH 密码') + (n.mine && n.secret_hint ? ' · ' + n.secret_hint : ''))}
          ${row('工作目录', n.workdir || '自动分配')}
          ${row('上次测试', checked)}
        </dl>
        ${n.message ? `<div class="gn-response" data-state="${esc(n.status)}">${esc(n.message)}</div>` : ''}
        <div id="gn-message" role="status" data-state="${failed ? 'fail' : 'ok'}">${esc(message)}</div>
        <div class="gn-line">
          <button class="gn-btn ${n.status === 'ok' ? '' : 'primary'}" data-test="${n.id}"
            title="检查 SSH 连接和远程运行环境" ${ssh ? '' : 'disabled'}>${ic('scan', 16)} 测试连接</button>
          ${runnable && ssh ? `<a class="gn-btn ${n.status === 'ok' ? 'primary' : ''}" href="#/compute?node=${n.id}"
            title="选择模板并将数据发送到该节点">创建任务 ${ic('arrowRight', 15)}</a>` : ''}
        </div>
        ${writable ? `<div class="gn-line gn-manage">
          <button class="gn-btn" data-edit="${n.id}">${ic('tune', 15)} 编辑</button>
          ${n.is_default ? '' : `<button class="gn-btn" data-default="${n.id}" title="优先显示在同一所属范围的节点中">设为默认</button>`}
          <button class="gn-btn danger" data-del="${n.id}" title="移除登记和已保存的凭据">删除</button>
        </div>` : ''}
      </div>`;
  }

  function showForm(node) {
    selected = node?.id || null;
    editing = node || null;
    list();
    const side = find('#gn-side');
    side.hidden = false;
    side.innerHTML = gnForm(node, admin, ssh, nodes.length > 0);
    const form = find('#gn-form');
    const syncAuth = () => {
      const key = form.elements['gn-auth'].value === 'key';
      const keep = node && node.auth === (key ? 'key' : 'password') && node.shared === !!find('#gn-shared')?.checked;
      find('#gn-pass-row').hidden = !key;
      find('#gn-pass').disabled = !key;
      find('#gn-secret-l').textContent = (key ? 'SSH 私钥' : 'SSH 密码') + (keep ? '（留空保留原凭据）' : '');
      const attrs = 'id="gn-secret" autocomplete="new-password" spellcheck="false"' + (keep ? '' : ' required');
      find('#gn-secret-field').innerHTML = key
        ? `<textarea ${attrs} rows="4" placeholder="粘贴完整的多行私钥"></textarea>`
        : `<input type="password" ${attrs} placeholder="输入实例登录密码">`;
      find('#gn-pass').value = '';
    };
    form.onchange = (event) => {
      if (event.target.name === 'gn-auth' || event.target.id === 'gn-shared') syncAuth();
    };
    syncAuth();
    find('#gn-ssh').oninput = (event) => gnFillFromCommand(form, event.target);
    form.onsubmit = async (event) => {
      event.preventDefault();
      if (busy) return;
      const test = event.submitter?.id === 'gn-save-test';
      const auth = form.elements['gn-auth'].value;
      const body = {
        name: find('#gn-name').value.trim(), host: find('#gn-host').value.trim(),
        port: Number(find('#gn-port').value), username: find('#gn-user').value.trim(),
        auth, secret: find('#gn-secret').value, passphrase: auth === 'key' ? find('#gn-pass').value : '',
        workdir: find('#gn-workdir').value.trim(), shared: !!find('#gn-shared')?.checked,
        is_default: find('#gn-default').checked,
      };
      await change(async () => {
        const result = await gnRequest(node ? base + '/' + node.id : base, body, node ? 'PATCH' : 'POST');
        if (!root.isConnected) return;
        const saved = result.node;
        const value = { ...node, ...saved, mine: !saved.shared && (!node || node.mine || node.shared) };
        nodes = [value, ...nodes.filter((n) => n.id !== value.id)];
        if (value.is_default) markDefault(value);
        find('#gn-search').value = '';
        showNode(value, '节点已保存');
        if (test) await check(value);
      }, '正在保存…');
    };
  }

  function markDefault(node) {
    for (const n of nodes) {
      if (n.owner_id === node.owner_id) n.is_default = n.id === node.id;
    }
  }

  function message(text, failed = false) {
    const box = find('#gn-message');
    if (!box) return;
    box.dataset.state = failed ? 'fail' : 'ok';
    box.textContent = text;
  }

  async function check(node) {
    message('正在测试连接，最多约 45 秒…');
    const result = await gnRequest(base + '/' + node.id + '/test', {}, 'POST');
    Object.assign(node, result.node);
    showNode(node, node.message ? '' : result.ok ? '连接成功' : '连接失败，请检查实例状态和登录信息', !result.ok);
  }

  async function change(action, progress) {
    if (busy) return;
    busy = true;
    root.setAttribute('aria-busy', 'true');
    if (progress) message(progress);
    find('.gn-layout').inert = true;
    try {
      await action();
    } catch (error) {
      message(error.message, true);
    } finally {
      busy = false;
      find('.gn-layout').inert = false;
      root.removeAttribute('aria-busy');
    }
  }

  async function load(nextScope) {
    try {
      const d = await gnRequest(base + '?scope=' + nextScope);
      if (!root.isConnected) return;
      scope = d.scope;
      nodes = d.nodes;
      admin = d.is_admin;
      ssh = d.ssh_available;
      find('#gn-search').value = '';
      if (nodes.length) showNode(preferred());
      else showForm();
    } catch (error) {
      find('#gn-side').hidden = true;
      find('#gn-filters').hidden = find('#gn-add').hidden = find('#gn-ssh-state').hidden = true;
      find('#gn-count').textContent = '';
      find('#gn-list').innerHTML = `<div class="gn-guide" role="alert"><p>${esc(error.message)}</p>
        ${error.status === 401 ? '<a href="/portal.html" class="gn-btn primary">去登录</a>'
          : '<button type="button" class="gn-btn" id="gn-retry">重新加载</button>'}</div>`;
    }
  }

  find('#gn-search').oninput = list;
  root.onclick = (event) => {
    const b = event.target.closest('button');
    if (!b || busy) return;
    const current = nodes.find((n) => n.id === selected);
    if (b.id === 'gn-retry') return change(() => load(scope));
    if (b.dataset.scope) {
      if (scope !== b.dataset.scope) change(() => load(b.dataset.scope));
      return;
    }
    if (b.id === 'gn-add' || b.dataset.edit || b.dataset.node || b.id === 'gn-cancel') {
      if (b.dataset.node) showNode(nodes.find((n) => n.id === Number(b.dataset.node)));
      else if (b.id === 'gn-cancel') showNode(editing || preferred());
      else showForm(b.dataset.edit ? current : null);
      find('#gn-side').focus({ preventScroll: true });
      if (root.clientWidth < 800) find('#gn-side').scrollIntoView({ block: 'start' });
      return;
    }
    if (!current) return;
    if (b.dataset.test) change(() => check(current));
    if (b.dataset.default) change(async () => {
      await gnRequest(base + '/' + current.id + '/default', {}, 'POST');
      markDefault(current);
      showNode(current, '已设为默认节点');
    }, '正在设置…');
    if (b.dataset.del && confirm('删除节点「' + current.name + '」及保存的登录凭据？')) {
      change(async () => {
        await gnRequest(base + '/' + current.id, null, 'DELETE');
        await load(scope);
      }, '正在删除…');
    }
  };
  hardware();
  load(scope);
};

async function gnRequest(path, body, method = 'GET') {
  const options = { method };
  if (body) {
    options.headers = { 'Content-Type': 'application/json' };
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok || (data.ok === false && !data.node) || !Object.keys(data).length) {
    const reason = typeof data.detail === 'string' ? data.detail : data.detail?.message;
    const error = new Error(reason || data.message || data.error || '请求失败，请刷新后重试');
    error.status = response.status;
    throw error;
  }
  return data;
}

function gnForm(node, admin, ssh, canCancel) {
  const key = node?.auth === 'key';
  return `
    <header class="gn-between"><h2>${node ? '编辑节点' : '接入节点'}</h2>
      ${canCancel ? '<button class="gn-btn" id="gn-cancel" type="button">取消</button>'
        : '<span class="gn-muted">AutoDL / SSH</span>'}</header>
    <form id="gn-form">
      <label class="gn-field"><span>SSH 登录指令 <small>自动填入下方连接信息</small></span>
        <input id="gn-ssh" autocomplete="off" spellcheck="false" placeholder="ssh -p 41139 root@connect.example.com"></label>
      <div class="gn-connection">
        <label class="gn-field"><span>主机地址</span>
          <input id="gn-host" required spellcheck="false" value="${esc(node?.host || '')}" placeholder="域名或 IP"></label>
        <label class="gn-field"><span>端口</span>
          <input id="gn-port" type="number" min="1" max="65535" required value="${node?.port || 22}"></label>
        <label class="gn-field"><span>用户名</span>
          <input id="gn-user" required value="${esc(node?.username || 'root')}" autocomplete="off"></label>
      </div>
      <label class="gn-field"><span>节点名称 <small>可选</small></span>
        <input id="gn-name" maxlength="60" value="${esc(node?.name || '')}" placeholder="例如 影像训练 · 4090"></label>
      <fieldset class="gn-credentials">
        <legend>认证方式</legend>
        <div class="gn-segment">
          <label><input type="radio" name="gn-auth" value="password" ${key ? '' : 'checked'}>密码</label>
          <label><input type="radio" name="gn-auth" value="key" ${key ? 'checked' : ''}>私钥</label>
        </div>
        <label class="gn-field" for="gn-secret"><span id="gn-secret-l"></span><div id="gn-secret-field"></div></label>
        <label class="gn-field" id="gn-pass-row" hidden><span>私钥口令 <small>加密私钥选填</small></span>
          <input id="gn-pass" type="password" autocomplete="new-password" placeholder="${node?.has_passphrase ? '留空保留原口令' : '未设置口令可留空'}"></label>
      </fieldset>
      <div class="gn-options gn-line">
        <label title="优先显示此节点，创建任务时仍可选择运行位置">
          <input type="checkbox" id="gn-default" ${node?.is_default ? 'checked' : ''}>设为默认</label>
        ${admin ? `<label title="共享节点对所有用户开放">
          <input type="checkbox" id="gn-shared" ${node?.shared ? 'checked' : ''}>平台共享</label>` : ''}
        <details ${node?.workdir ? 'open' : ''}>
          <summary>${ic('tune', 14)} 工作目录</summary>
          <label class="gn-field"><input id="gn-workdir" aria-label="远端工作目录" placeholder="~/kunai/jobs"
            value="${esc(node?.workdir || '')}"></label>
        </details>
      </div>
      <div id="gn-message" role="status"></div>
      <footer class="gn-between">
        <span class="gn-muted" title="登录凭据加密保存，编辑时可以留空沿用">${ic('privacy', 14)} 凭据加密保存</span>
        <div class="gn-line">
          <button type="submit" class="gn-btn ${ssh ? '' : 'primary'}" id="gn-save">${ssh ? '仅保存' : '保存节点'}</button>
          ${ssh ? `<button type="submit" class="gn-btn primary" id="gn-save-test">${ic('scan', 16)} 保存并测试</button>` : ''}
        </div>
      </footer>
    </form>`;
}

/* 只识别连接参数；用户仍可直接填写下方三个字段。 */
function gnFillFromCommand(form, input) {
  const text = input.value.trim();
  const port = text.match(/(?:^|\s)-p\s*(\d+)(?=\s|$)/);
  const target = text.replace(/(?:^|\s)-p\s*\d+(?=\s|$)/, ' ')
    .replace(/^ssh\s+/, '').trim().replace(/^ssh:\/\//, '');
  const match = target.match(/^(?:([\w.-]+)@)?([\w.-]+)(?::(\d+))?$/);
  const valid = !text || (match && target !== 'ssh');
  input.setCustomValidity(valid ? '' : '请粘贴完整的 SSH 登录指令，或清空后手动填写下方字段');
  if (!valid || !text) return;
  form.querySelector('#gn-user').value = match[1] || 'root';
  form.querySelector('#gn-host').value = match[2];
  form.querySelector('#gn-port').value = port?.[1] || match[3] || 22;
}
