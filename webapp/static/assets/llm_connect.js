/* 连接大模型（替换 pages_chat.js 里的 chatShowConfig）。
 *
 * 按用户的实际顺序排：
 *   顶部   现在用的是谁的模型（自己的 Key 不扣额度 / 平台模型按额度计费）
 *   第 1 步 选服务商（国产 / 国际 / 自定义，卡片点选）
 *   第 2 步 填 API Key（端点、模型在「高级」里，默认按服务商带出）
 *   第 3 步 测试连接 → 保存并启用
 *   下方   已保存的连接：启用、测试、删除；可随时切回平台模型
 * 管理员另有「平台默认模型」分区，改的是所有人共用的那一份（/api/chat/settings）。
 * Key 按用户加密保存在服务端，接口只回末四位。
 */
(function () {
  'use strict';

  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const say = (m, bad) => (window.toast ? window.toast(m, bad) : alert(m));
  async function call(url, method, body) {
    const r = await fetch(url, {
      method: method || 'GET', credentials: 'same-origin',
      headers: body ? { 'Content-Type': 'application/json' } : {},
      body: body ? JSON.stringify(body) : undefined,
    });
    let d = {};
    try { d = await r.json(); } catch (e) { /* 非 JSON */ }
    if (!r.ok) throw new Error((d && d.detail) || ('请求失败（' + r.status + '）'));
    return d;
  }

  const S = { tab: 'mine', pick: '', providers: [], configs: [], own: false, admin: false, me: null };
  const GROUPS = [['cn', '国产'], ['intl', '国际'], ['custom', '自定义']];
  const region = (p) => (p.id === 'custom' ? 'custom' : (p.region || 'cn'));

  async function load() {
    const [mine, me] = await Promise.all([
      call('/api/my/llm').catch(() => null),
      call('/api/account/me').catch(() => null),
    ]);
    S.me = me && me.logged_in ? me.user : null;
    S.admin = !!(S.me && S.me.role === 'admin');
    if (mine) {
      S.providers = mine.providers || [];
      S.configs = mine.configs || [];
      S.own = !!mine.own_key;
    } else {
      const p = await call('/api/chat/providers').catch(() => ({ providers: [] }));
      S.providers = p.providers || [];
      S.configs = [];
      S.own = false;
    }
    if (!S.pick) {
      const act = S.configs.find((c) => c.active);
      S.pick = (act && act.provider) || (S.providers[0] && S.providers[0].id) || '';
    }
  }

  /* ---------------- 渲染 ---------------- */
  function status() {
    const act = S.configs.find((c) => c.active);
    if (act) {
      return '<div class="lc-now ok"><span class="lc-dot"></span><div><b>正在使用你自己的 ' + esc(act.name) + '</b>'
        + '<small>模型 ' + esc(act.model || '默认') + ' · Key ' + esc(act.key_hint)
        + ' · 智能体任务不扣会员额度和积分</small></div>'
        + '<button class="btn sm ghost" id="lc-off">改用平台模型</button></div>';
    }
    return '<div class="lc-now"><span class="lc-dot"></span><div><b>正在使用平台模型</b>'
      + '<small>智能体任务按会员额度和积分计费。接入自己的 Key 后不再扣费。</small></div></div>';
  }

  function providerGrid() {
    return GROUPS.map(([g, cn]) => {
      const items = S.providers.filter((p) => region(p) === g);
      if (!items.length) return '';
      return '<div class="lc-grp"><span class="lc-grp-t">' + cn + '</span><div class="lc-prov">'
        + items.map((p) => {
          const saved = S.configs.find((c) => c.provider === p.id);
          return '<button type="button" class="lc-p' + (p.id === S.pick ? ' on' : '') + '" data-p="' + esc(p.id) + '"'
            + ' aria-pressed="' + (p.id === S.pick) + '" title="' + esc(p.name) + '">'
            // 按钮上只放括号前的短名（「DeepSeek」「通义千问」），全称放悬停提示，避免截断
            + '<b>' + esc(String(p.name).split(/[（(]/)[0].trim() || p.name) + '</b>'
            + (saved ? '<i class="' + (saved.active ? 'on' : '') + '">' + (saved.active ? '使用中' : '已保存') + '</i>' : '')
            + '</button>';
        }).join('') + '</div></div>';
    }).join('');
  }

  function form() {
    const p = S.providers.find((x) => x.id === S.pick) || {};
    const saved = S.configs.find((c) => c.provider === p.id);
    const models = p.models || [];
    const base = (saved && saved.base_url) || p.base_url || '';
    const model = (saved && saved.model) || models[0] || '';
    const custom = p.id === 'custom';
    return '<div class="lc-form">'
      + '<label class="lc-f"><span>API Key</span><input id="lc-key" type="password" autocomplete="off" placeholder="'
      + esc(saved ? '已保存 ' + saved.key_hint + '，留空表示不修改' : '粘贴 ' + (p.name || '') + ' 的 API Key') + '"></label>'
      + '<label class="lc-f"><span>模型</span><input id="lc-model" list="lc-models" value="' + esc(model)
      + '" placeholder="可选，也可手填"><datalist id="lc-models">'
      + models.map((m) => '<option value="' + esc(m) + '">').join('') + '</datalist></label>'
      + '<details class="lc-adv"' + (custom ? ' open' : '') + '><summary>端点地址</summary>'
      + '<input id="lc-base" value="' + esc(base) + '" placeholder="https://…/v1"></details>'
      + (p.note ? '<p class="lc-note">' + esc(p.note) + '</p>' : '')
      + '<div class="lc-act">'
      + (p.key_url ? '<a class="btn sm ghost" target="_blank" rel="noopener" href="' + esc(p.key_url) + '">去申请 Key</a>' : '')
      + '<span class="lc-test" id="lc-test-out" role="status"></span>'
      + '<button class="btn sm" id="lc-test">测试连接</button>'
      + '<button class="btn sm primary" id="lc-save">保存并启用</button></div></div>';
  }

  function savedList() {
    if (!S.configs.length) return '';
    return '<h4 class="lc-h">已保存的连接</h4><div class="lc-list">' + S.configs.map((c) => '<div class="lc-li">'
      + '<div><b>' + esc(c.name) + '</b><small>' + esc(c.model || '默认模型') + ' · Key ' + esc(c.key_hint) + '</small></div>'
      + (c.active ? '<span class="lc-tag">使用中</span>'
        : '<button class="btn sm ghost" data-use="' + esc(c.provider) + '">启用</button>')
      + '<button class="btn sm ghost" data-t="' + esc(c.provider) + '">测试</button>'
      + '<button class="btn sm ghost danger-t" data-del="' + esc(c.provider) + '">删除</button></div>').join('') + '</div>';
  }

  function paneMine() {
    if (!S.me) {
      return '<div class="lc-empty">登录后可以接入自己的大模型 Key。<a class="btn sm primary" href="/portal.html#login">去登录</a></div>';
    }
    return status()
      + '<h4 class="lc-h"><em>1</em>选服务商</h4>' + providerGrid()
      + '<h4 class="lc-h"><em>2</em>填写 Key 并测试</h4>' + form()
      + savedList()
      + '<p class="lc-safe">Key 加密保存在服务端，只有你的任务会用到，页面上只显示末四位。'
      + '选公网服务商时，对话内容会发给该服务商：含患者身份、住院号、影像原图的内容请先脱敏。</p>';
  }

  async function panePlatform(host) {
    host.innerHTML = '<div class="lc-empty">读取中…</div>';
    let c = {};
    try { c = await call('/api/chat/config'); } catch (e) { host.innerHTML = '<div class="lc-empty">读取失败：' + esc(e.message) + '</div>'; return; }
    const pv = c.provider || {};
    const list = S.providers;
    const cur = pv.provider || 'deepseek';
    host.innerHTML = '<div class="lc-now' + (c.ready ? ' ok' : '') + '"><span class="lc-dot"></span><div><b>'
      + (c.ready ? '平台模型已连接 · ' + (c.models || []).length + ' 个模型' : '平台模型未连接') + '</b>'
      + '<small>没接入自己 Key 的用户都用这一份，按会员额度和积分计费。端点 ' + esc(c.base_url || '—') + '</small></div></div>'
      + '<div class="lc-form">'
      + '<label class="lc-f"><span>服务商</span><select id="lp-prov">' + list.map((x) => '<option value="' + esc(x.id) + '"'
        + (x.id === cur ? ' selected' : '') + '>' + esc(x.name) + '</option>').join('') + '</select></label>'
      + '<label class="lc-f"><span>API Key</span><input id="lp-key" type="password" autocomplete="off" placeholder="'
      + esc(pv.has_key ? '已保存 ' + pv.key_hint + '，留空表示不修改' : '粘贴平台使用的 API Key') + '"></label>'
      + '<label class="lc-f"><span>模型</span><input id="lp-model" value="' + esc(pv.model || '') + '"></label>'
      + '<label class="lc-f"><span>端点</span><input id="lp-base" value="' + esc(pv.base_url || c.base_url || '') + '"></label>'
      + '<div class="lc-act"><button class="btn sm primary" id="lp-save">保存并测试</button></div></div>'
      + '<p class="lc-safe">只有管理员能改这一项，改动对所有用户立即生效。</p>';
    const sel = host.querySelector('#lp-prov');
    sel.onchange = () => {
      const x = list.find((v) => v.id === sel.value) || {};
      host.querySelector('#lp-base').value = x.base_url || '';
      host.querySelector('#lp-model').value = (x.models || [])[0] || '';
    };
    host.querySelector('#lp-save').onclick = async (e) => {
      const btn = e.currentTarget;
      const body = { provider: sel.value, base_url: host.querySelector('#lp-base').value.trim(),
        model: host.querySelector('#lp-model').value.trim() };
      const k = host.querySelector('#lp-key').value.trim();
      if (k) body.api_key = k;
      btn.disabled = true;
      try {
        const d = await call('/api/chat/settings', 'POST', body);
        say(d.ready ? '平台模型已连接，可用 ' + (d.models || []).length + ' 个模型' : '已保存，但连不上：' + (d.error || '未知原因'), !d.ready);
        if (typeof window.chatLoadConfig === 'function') window.chatLoadConfig();
        panePlatform(host);
      } catch (err) { say(err.message, true); btn.disabled = false; }
    };
  }

  function paint() {
    const box = document.getElementById('lc-body');
    if (!box) return;
    const tabs = S.admin
      ? '<div class="lc-tabs" role="tablist">'
        + [['mine', '我的模型'], ['platform', '平台默认模型']].map(([k, n]) => '<button type="button" role="tab" class="lc-tab'
          + (S.tab === k ? ' on' : '') + '" aria-selected="' + (S.tab === k) + '" data-tab="' + k + '">' + n + '</button>').join('')
        + '</div>' : '';
    box.innerHTML = tabs + '<div id="lc-pane"></div>';
    box.querySelectorAll('[data-tab]').forEach((b) => { b.onclick = () => { S.tab = b.dataset.tab; paint(); }; });
    const pane = box.querySelector('#lc-pane');
    if (S.tab === 'platform' && S.admin) { panePlatform(pane); return; }
    pane.innerHTML = paneMine();
    bindMine(pane);
  }

  function bindMine(pane) {
    pane.querySelectorAll('[data-p]').forEach((b) => { b.onclick = () => { S.pick = b.dataset.p; paint(); }; });
    const val = (id) => ((pane.querySelector('#' + id) || {}).value || '').trim();
    const out = pane.querySelector('#lc-test-out');
    const show = (r) => {
      if (!out) return;
      out.className = 'lc-test ' + (r.ok ? 'ok' : 'err');
      out.textContent = r.ok ? '连通 · ' + (r.models || []).length + ' 个模型' : r.error;
    };
    const t = pane.querySelector('#lc-test');
    if (t) t.onclick = async () => {
      const key = val('lc-key');
      const saved = S.configs.find((c) => c.provider === S.pick);
      if (!key && !saved) { say('请先填写 API Key', true); return; }
      t.disabled = true;
      if (out) { out.className = 'lc-test'; out.textContent = '测试中…'; }
      try {
        const d = key ? await call('/api/my/llm/probe', 'POST', { provider: S.pick, api_key: key, base_url: val('lc-base') })
          : await call('/api/my/llm/' + encodeURIComponent(S.pick) + '/test', 'POST');
        show(d.result || {});
        const dl = pane.querySelector('#lc-models');
        if (dl && d.result && d.result.models && d.result.models.length) {
          dl.innerHTML = d.result.models.map((m) => '<option value="' + esc(m) + '">').join('');
        }
      } catch (e) { show({ ok: false, error: e.message }); } finally { t.disabled = false; }
    };
    const s = pane.querySelector('#lc-save');
    if (s) s.onclick = async () => {
      s.disabled = true;
      try {
        await call('/api/my/llm', 'POST', { provider: S.pick, api_key: val('lc-key'), base_url: val('lc-base'),
          model: val('lc-model'), activate: true });
        say('已保存并启用，智能体任务不再扣额度');
        await load(); paint();
      } catch (e) { say(e.message, true); s.disabled = false; }
    };
    const off = pane.querySelector('#lc-off');
    if (off) off.onclick = async () => {
      try { await call('/api/my/llm/active', 'POST', { provider: null }); say('已改用平台模型'); await load(); paint(); }
      catch (e) { say(e.message, true); }
    };
    pane.querySelectorAll('[data-use]').forEach((b) => {
      b.onclick = async () => {
        try { await call('/api/my/llm/active', 'POST', { provider: b.dataset.use }); say('已启用'); await load(); paint(); }
        catch (e) { say(e.message, true); }
      };
    });
    pane.querySelectorAll('[data-t]').forEach((b) => {
      b.onclick = async () => {
        b.disabled = true;
        try {
          const d = await call('/api/my/llm/' + encodeURIComponent(b.dataset.t) + '/test', 'POST');
          const r = d.result || {};
          say(r.ok ? '连通，可用 ' + (r.models || []).length + ' 个模型' : '连不上：' + r.error, !r.ok);
        } catch (e) { say(e.message, true); } finally { b.disabled = false; }
      };
    });
    pane.querySelectorAll('[data-del]').forEach((b) => {
      b.onclick = async () => {
        if (!confirm('删除这个连接？保存的 Key 会一起删掉。')) return;
        try { await call('/api/my/llm/' + encodeURIComponent(b.dataset.del), 'DELETE'); await load(); paint(); }
        catch (e) { say(e.message, true); }
      };
    });
  }

  function modal() {
    let d = document.getElementById('lc-modal');
    if (d) return d;
    d = document.createElement('div');
    d.id = 'lc-modal';
    d.className = 'st-modal';
    d.innerHTML = '<div class="st-modal-card wide lc" role="dialog" aria-modal="true" aria-labelledby="lc-title">'
      + '<button class="st-modal-x" id="lc-x" aria-label="关闭">×</button>'
      + '<h2 id="lc-title">连接大模型</h2>'
      + '<p class="lc-sub">接入自己的 API Key 后，智能体任务用你的 Key 调模型，不再扣会员额度和积分。</p>'
      + '<div id="lc-body"><div class="lc-empty">读取中…</div></div></div>';
    document.body.appendChild(d);
    const close = () => { d.hidden = true; };
    d.querySelector('#lc-x').onclick = close;
    d.onclick = (e) => { if (e.target === d) close(); };
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !d.hidden) close(); });
    return d;
  }

  async function open(tab) {
    const d = modal();
    d.hidden = false;
    if (tab) S.tab = tab;
    await load();
    paint();
  }

  // 对话页「看配置」、账户面板「模型接入」都调 chatShowConfig：统一换成这个弹窗
  window.chatShowConfig = open;
  window.KunaiLLM = { open };
})();
