/* 工作台、对话页与账户面板共用的模型连接弹窗。草稿仅保留在本次弹窗内。 */
(function connectModels() {
  'use strict';

  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const shortName = (p) => p.name.split(/[（(]/)[0].trim() || p.name;
  const cleanBase = (url) => (url || '').trim().replace(/\/+$/, '');

  // @lobehub/icons-static-png 2.13.0，随应用提供，内网也可用。
  const logos = {
    codex: 'codex-color', deepseek: 'deepseek-color', dashscope: 'qwen-color', zhipu: 'chatglm-color',
    moonshot: 'kimi-color', ark: 'doubao-color', hunyuan: 'hunyuan-color', qianfan: 'wenxin-color',
    minimax: 'minimax-color', siliconflow: 'siliconcloud-color', lingyi: 'yi-color', stepfun: 'stepfun-color',
    openai: 'openai', gemini: 'gemini-color', anthropic: 'claude-color', mistral: 'mistral-color',
    xai: 'grok', openrouter: 'openrouter-color',
  };
  function logo(p, size) {
    const file = logos[p.id];
    return file ? `<img src="assets/img/providers/${file}.png" alt="" width="${size}" height="${size}">`
      : ic('serving', size);
  }

  async function call(url, method = 'GET', body) {
    const response = await fetch(url, {
      method, credentials: 'same-origin',
      headers: body ? { 'Content-Type': 'application/json' } : {},
      body: body ? JSON.stringify(body) : undefined,
    });
    const data = await response.json().catch(() => null);
    if (!response.ok || !data) throw new Error(data?.detail || `请求失败（${response.status}）`);
    return data;
  }

  function status(state) {
    const current = state.configs.find(c => c.active);
    if (state.platform) {
      const config = state.platform;
      return config.ready ? `平台模型已连接 · ${config.models?.length || 0} 个可用模型` : '平台模型未连接';
    }
    if (current) {
      return `使用中 · ${esc(shortName(current))} · ${esc(current.model || '默认模型')}
        <button type="button" id="lc-off">改用平台模型</button>`;
    }
    if (state.vipUntil > Date.now()) {
      const end = new Date(state.vipUntil).toLocaleString('zh-CN', { hour12: false });
      return `VIP 平台模型 · 有效至 ${esc(end)}`;
    }
    return '平台模型 · 按会员额度和积分计费';
  }

  function renderPicker(pane, state, select) {
    const picker = pane.querySelector('.lc-picker');
    const search = picker.querySelector('input');
    const list = picker.querySelector('.lc-list');
    const custom = state.providers.find(p => p.id === 'custom');
    const filters = [['all', '全部'], ['cn', '国产'], ['intl', '国际']];
    if (!state.platform && state.configs.length) filters.push(['saved', '已保存']);
    let filter = 'all';
    picker.querySelector('.lc-filters').innerHTML = filters.map(([id, name]) =>
      `<button type="button" data-filter="${id}" aria-pressed="${id === filter}">${name}</button>`).join('');

    function item(p) {
      const saved = !state.platform && state.configs.find(c => c.provider === p.id);
      const active = state.platform ? state.platform.ready && state.platform.provider?.provider === p.id : saved?.active;
      const tag = active ? '使用中' : saved ? '已保存' : '';
      return `<button type="button" class="lc-p" data-p="${esc(p.id)}" aria-pressed="${p.id === state.pick}"
          title="${esc(p.name)}">${logo(p, 22)}<span>${p.id === 'custom' ? '自定义服务商' : esc(shortName(p))}</span>
          ${tag ? `<small class="${active ? 'active' : ''}">${tag}</small>` : ''}
          ${ic('check', 16)}</button>`;
    }
    function update() {
      const term = search.value.trim().toLowerCase();
      const pinCustom = custom && !term && filter !== 'saved';
      picker.querySelector('.lc-custom').innerHTML = pinCustom ? item(custom) : '';
      const rows = state.providers.filter(p => {
        if (p === custom && (pinCustom || filter === 'intl' || filter === 'cn')) return false;
        if (filter === 'saved' && !state.configs.some(c => c.provider === p.id)) return false;
        if (['cn', 'intl'].includes(filter) && (p.region || 'cn') !== filter) return false;
        return `${p.name} ${p.id} ${(p.models || []).join(' ')}`.toLowerCase().includes(term);
      });
      picker.querySelector('.lc-count').textContent = rows.length + ' 家';
      list.innerHTML = rows.map(item).join('') || '<div class="lc-empty">没有匹配的服务商</div>';
      list.scrollTop = 0;
    }
    search.oninput = update;
    update();
    picker.onclick = (e) => {
      const button = e.target.closest('button');
      if (!button) return;
      if (button.dataset.filter) {
        filter = button.dataset.filter;
        picker.querySelectorAll('[data-filter]').forEach(b => b.setAttribute('aria-pressed', b === button));
        update();
      }
      if (button.dataset.p) {
        picker.querySelectorAll('[data-p]').forEach(b => b.setAttribute('aria-pressed', b === button));
        select(button.dataset.p);
      }
    };
    list.querySelector('[aria-pressed="true"]')?.scrollIntoView({ block: 'nearest' });
  }

  function formMarkup(p, saved, platform) {
    const custom = p.id === 'custom';
    const prefix = platform ? 'lp' : 'lc';
    const endpoint = `<div class="lc-field">
        <div><label for="${prefix}-base">端点地址</label>
          ${p.base_url ? '<button type="button" class="lc-reset" hidden>恢复默认</button>' : ''}</div>
        <input name="base_url" id="${prefix}-base" placeholder="https://…/v1" spellcheck="false" autocomplete="off">
      </div>`;
    const note = p.note && p.id !== 'codex' ? p.note : '';
    return `<div class="lc-fields">
      <div class="lc-provider">
        ${logo(p, 38)}
        <div><h3>${esc(custom ? '自定义服务商' : shortName(p))}</h3>
          <p>${platform ? '平台默认配置对所有用户生效。' : '启用个人 API Key 后，智能体任务不扣会员额度和积分。'}</p></div>
        <button type="button" class="lc-switch" aria-expanded="false" aria-controls="lc-picker">切换${ic('chevron', 14)}</button>
      </div>
      ${custom ? endpoint : ''}
      <div class="lc-field">
        <div><label for="${prefix}-key">API Key</label>
          ${p.key_url ? `<a target="_blank" rel="noopener noreferrer" href="${esc(p.key_url)}">获取 API Key${ic('arrowUpRight', 14)}</a>` : ''}</div>
        <div class="lc-control">
          <input id="${prefix}-key" type="password" name="api_key" autocomplete="off" spellcheck="false" placeholder="粘贴 API Key">
          <button type="button" class="lc-eye" aria-label="显示输入的密钥">${ic('eye', 18)}</button>
        </div>
      </div>
      <div class="lc-field">
        <div><label for="${prefix}-model">模型</label></div>
        <div class="lc-control">
          <input id="${prefix}-model" name="model" spellcheck="false" autocomplete="off" placeholder="${platform ? '输入模型名称' : '输入模型名称，或测试连接获取列表'}">
          <div class="lc-options">${ic('chevron', 16)}<select aria-label="选择模型"></select></div>
        </div>
      </div>
      ${custom ? '' : endpoint}
      ${note ? `<details class="lc-note"${custom || p.id === 'ark' ? ' open' : ''}>
        <summary>${ic('chevron', 14)}接入说明</summary><p>${esc(note)}</p></details>` : ''}
      <div class="lc-safe">${ic('privacy', 19)}<div>${platform
        ? '仅管理员可修改。保存后立即更新平台默认配置，并测试连接。'
        : '个人密钥加密存储，管理员可经审计查看完整密钥。<br>使用公网服务时，对话将发送给服务商，请先对患者信息和影像脱敏。'}</div></div>
      </div>
      <div class="lc-footer">
        <div class="lc-result" id="lc-test-out" role="status"></div>
        <div class="lc-actions">
          ${saved && !platform ? `<button class="lc-delete" type="button" data-del="${esc(p.id)}">${ic('trash', 16)}删除连接</button>` : ''}
          ${platform ? '' : `<button class="btn" type="button" id="lc-test">${ic('plug', 17)}测试连接</button>`}
          <button type="submit" class="btn primary" id="${prefix}-save">${ic('check', 17)}<span>${platform ? '保存并测试' : '保存并启用'}</span></button>
        </div>
      </div>`;
  }

  function renderForm(pane, state, p, refresh) {
    const form = pane.querySelector('.lc-form');
    const config = state.platform?.provider;
    const saved = state.platform
      ? (config?.provider === p.id && config.has_key ? config : null)
      : state.configs.find(c => c.provider === p.id);
    const preset = state.platform && config?.provider === p.id ? config : saved;
    const draft = state.drafts.get(p.id);
    const originalBase = preset?.base_url || p.base_url || '';
    const originalModel = preset?.model ?? p.models?.[0] ?? '';
    form.innerHTML = formMarkup(p, saved, state.platform);
    const { api_key: key, model, base_url: base } = form.elements;
    const eye = form.querySelector('.lc-eye');
    const reset = form.querySelector('.lc-reset');
    const options = form.querySelector('select');
    const result = form.querySelector('.lc-result');
    const test = form.querySelector('#lc-test');
    const save = form.querySelector('[type="submit"]');
    const remove = form.querySelector('.lc-delete');
    const off = pane.closest('dialog').querySelector('#lc-off');
    base.value = draft?.base_url ?? originalBase;
    model.value = draft?.model ?? originalModel;
    key.value = draft?.api_key || '';

    function setModels(models) {
      options.parentElement.hidden = !models.length;
      options.innerHTML = '<option value="" disabled>选择模型</option>' +
        models.map(m => `<option value="${esc(m)}">${esc(m)}</option>`).join('');
      options.value = model.value;
    }
    setModels(preset && state.platform?.models?.length ? state.platform.models : p.models || []);
    options.onchange = () => {
      model.value = options.value;
      changed(model);
      model.focus();
    };
    eye.onclick = () => {
      const reveal = key.type === 'password';
      key.type = reveal ? 'text' : 'password';
      eye.innerHTML = ic(reveal ? 'eyeOff' : 'eye', 18);
      eye.setAttribute('aria-label', reveal ? '隐藏密钥' : '显示输入的密钥');
    };
    if (reset) reset.onclick = () => {
      base.value = p.base_url;
      changed(base);
      base.focus();
    };

    const baseChanged = () => cleanBase(base.value) !== cleanBase(originalBase);
    const unchanged = () => saved && !baseChanged() && !key.value.trim() && model.value.trim() === originalModel;
    function updateActions() {
      if (reset) reset.hidden = cleanBase(base.value) === cleanBase(p.base_url);
      if (saved) {
        const hint = state.platform ? '已设置' : saved.key_hint;
        key.placeholder = baseChanged() ? '请重新填写 API Key' : `${hint}，留空沿用原密钥`;
      }
      if (saved && !state.platform) {
        save.disabled = unchanged() && saved.active;
        save.querySelector('span').textContent = !unchanged() ? '保存并启用' : saved.active ? '已启用' : '启用连接';
      }
    }
    function feedback(message, kind = '') {
      result.className = 'lc-result ' + kind;
      result.textContent = message;
    }
    function changed(field) {
      state.drafts.set(p.id, { model: model.value, base_url: base.value, api_key: key.value });
      if (field === model) options.value = model.value;
      else setModels(p.models || []);
      feedback('');
      updateActions();
    }
    form.oninput = (e) => { if (e.target !== options) changed(e.target); };
    updateActions();

    function valid() {
      if (!base.value.trim()) {
        feedback('请填写端点地址', 'err');
        base.focus();
        return false;
      }
      if (!key.value.trim() && (saved ? baseChanged() : !state.platform)) {
        feedback(saved ? '更换端点后请重新填写 API Key' : '请先填写 API Key', 'err');
        key.focus();
        return false;
      }
      return true;
    }

    async function run(message, action) {
      const dialog = form.closest('dialog');
      if (dialog.getAttribute('aria-busy') === 'true') return;
      dialog.setAttribute('aria-busy', 'true');
      const controls = dialog.querySelectorAll('input:enabled, select:enabled, button:enabled:not(#lc-x)');
      controls.forEach(control => { control.disabled = true; });
      feedback(message);
      try {
        await action();
      } catch (err) {
        feedback(err.message, 'err');
      } finally {
        controls.forEach(control => { control.disabled = false; });
        dialog.removeAttribute('aria-busy');
      }
    }

    if (test) test.onclick = () => {
      if (!valid()) return;
      run('正在测试连接…', async () => {
        const data = key.value.trim()
          ? await call('/api/my/llm/probe', 'POST', { provider: p.id, api_key: key.value.trim(), base_url: base.value.trim() })
          : await call(`/api/my/llm/${encodeURIComponent(p.id)}/test`, 'POST');
        const { ok, models = [], error } = data.result;
        if (!ok) return feedback(error || '连接失败，请核对密钥和端点地址', 'err');
        if (models.length) setModels(models);
        feedback(models.length ? `连接成功，可选择 ${models.length} 个模型` : '连接成功，服务商未返回模型列表', 'ok');
      });
    };

    async function updateMine(url, method, body, message) {
      const data = await call(url, method, body);
      state.configs = data.configs;
      if (url !== '/api/my/llm/active') state.drafts.delete(p.id);
      refresh(message);
    }
    if (off) off.onclick = () => run('正在切换…', () =>
      updateMine('/api/my/llm/active', 'POST', { provider: null }, '已改用平台模型'));
    if (remove) remove.onclick = () => {
      if (!confirm(`删除 ${shortName(p)} 的连接和已保存的密钥？${saved.active ? '删除后将使用平台模型。' : ''}`)) return;
      run('正在删除…', () => updateMine(`/api/my/llm/${encodeURIComponent(p.id)}`, 'DELETE', undefined, '已删除连接'));
    };
    form.onsubmit = (event) => {
      event.preventDefault();
      if (!valid() || save.disabled) return;
      const body = { provider: p.id, base_url: base.value.trim(), model: model.value.trim() };
      if (key.value.trim()) body.api_key = key.value.trim();
      if (state.platform) {
        run('正在保存并测试…', async () => {
          const data = await call('/api/chat/settings', 'POST', body);
          state.platform = { ...data, provider: data.settings };
          state.drafts.delete(p.id);
          refresh(data.ready ? '平台模型已保存，连接成功' : `已保存，连接失败：${data.error || '未知原因'}`, !data.ready);
          window.chatLoadConfig?.();
        });
      } else if (unchanged()) {
        run('正在启用…', () => updateMine('/api/my/llm/active', 'POST', { provider: p.id }, '已启用连接'));
      } else {
        run('正在保存…', () => updateMine('/api/my/llm', 'POST', { ...body, activate: true }, '已保存并启用'));
      }
    };
  }

  function renderPage(dialog, state, message, error) {
    if (!dialog.open) return;
    const pane = dialog.querySelector('#lc-pane');
    pane.classList.remove('choosing');
    const current = dialog.querySelector('.lc-status');
    current.classList.toggle('offline', state.platform?.ready === false);
    current.innerHTML = status(state);
    pane.innerHTML = `<aside class="lc-picker" id="lc-picker" aria-label="选择服务商">
        <div class="lc-picker-head"><h3>选择服务商</h3><span class="lc-count" aria-live="polite"></span>
          <button type="button" class="lc-back">返回配置</button></div>
        <label class="lc-search">${ic('search', 17)}<input type="search" placeholder="搜索服务商或模型" aria-label="搜索服务商或模型"></label>
        <div class="lc-filters" role="group" aria-label="筛选服务商"></div>
        <div class="lc-list"></div>
        <div class="lc-custom"></div>
      </aside>
      <form class="lc-form" autocomplete="off"></form>`;
    function refresh(text, failed) {
      renderPage(dialog, state, text, failed);
      document.dispatchEvent(new Event('kunai-model-changed'));
    }
    function togglePicker(open) {
      pane.classList.toggle('choosing', open);
      pane.querySelector('.lc-switch').setAttribute('aria-expanded', open);
      if (open) {
        pane.querySelector('.lc-search input').focus();
        pane.querySelector('.lc-list [aria-pressed="true"]')?.scrollIntoView({ block: 'nearest' });
      } else {
        pane.querySelector('.lc-switch').focus();
      }
    }
    function select(id) {
      const selected = state.providers.find(p => p.id === id) || state.providers[0];
      if (state.pick !== selected.id || !pane.querySelector('.lc-fields')) {
        state.pick = selected.id;
        renderForm(pane, state, selected, refresh);
        pane.querySelector('.lc-switch').onclick = () => togglePicker(true);
      }
      if (pane.classList.contains('choosing')) togglePicker(false);
    }
    pane.querySelector('.lc-back').onclick = () => togglePicker(false);
    select(state.pick);
    renderPicker(pane, state, select);
    if (message) {
      const result = pane.querySelector('.lc-result');
      result.textContent = message;
      result.classList.add(error ? 'err' : 'ok');
    }
  }

  async function open(tab) {
    if (document.getElementById('lc-modal')?.open) return;
    const dialog = document.createElement('dialog');
    dialog.id = 'lc-modal';
    dialog.className = 'lc';
    dialog.setAttribute('aria-labelledby', 'lc-title');
    dialog.innerHTML = `<div class="lc-header">
        <div class="lc-symbol">${ic('layers', 25)}</div>
        <div class="lc-heading"><h2 id="lc-title">连接大模型</h2><div class="lc-status"></div></div>
        <div class="lc-tabs" role="group" aria-label="配置范围" hidden>
          <button type="button" data-tab="mine">我的模型</button>
          <button type="button" data-tab="platform">平台默认模型</button>
        </div>
        <button type="button" id="lc-x" aria-label="关闭" autofocus>${ic('close', 21)}</button>
      </div>
      <div id="lc-pane"><div class="lc-empty">正在读取连接…</div></div>`;
    document.body.appendChild(dialog);
    const pane = dialog.querySelector('#lc-pane');
    const tabs = dialog.querySelector('.lc-tabs');
    const close = () => dialog.close();
    dialog.querySelector('#lc-x').onclick = close;
    dialog.onclick = (event) => { if (event.target === dialog) close(); };
    dialog.oncancel = (event) => {
      if (pane.classList.contains('choosing')) {
        event.preventDefault();
        pane.querySelector('.lc-back').click();
      }
    };
    dialog.onclose = () => dialog.remove();
    dialog.showModal();

    function failed(err, retry) {
      pane.innerHTML = `<div class="lc-empty">${esc(err.message)}<button class="btn" type="button">重新加载</button></div>`;
      pane.querySelector('button').onclick = retry;
    }
    try {
      const me = await call('/api/account/me');
      if (!me.logged_in) {
        pane.innerHTML = `<div class="lc-empty">登录后即可连接个人模型。<a class="btn primary" href="/portal.html#login">去登录</a></div>`;
        return;
      }
      const mine = await call('/api/my/llm');
      if (!mine.providers?.length) throw new Error('暂时无法获取服务商列表');
      const personal = {
        providers: mine.providers, configs: mine.configs || [], drafts: new Map(),
        pick: mine.configs?.find(c => c.active)?.provider || mine.providers[0].id,
        vipUntil: mine.vip_ai ? Number(mine.card_until) * 1000 : 0,
      };
      const admin = me.user?.role === 'admin';
      tabs.hidden = !admin;
      let platform;
      let selectedTab;
      let platformRequest;
      async function switchTab(name) {
        selectedTab = name;
        tabs.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', b.dataset.tab === name));
        if (name === 'mine') return renderPage(dialog, personal);
        if (!platform) {
          dialog.querySelector('.lc-status').textContent = '';
          pane.innerHTML = '<div class="lc-empty lc-loading">正在读取平台模型…</div>';
          try {
            platformRequest ??= call('/api/chat/config');
            const config = await platformRequest;
            if (selectedTab !== name || platform) return;
            const base = config.provider?.base_url || config.base_url || '';
            const matched = mine.providers.find(p => cleanBase(p.base_url) === cleanBase(base));
            const id = config.provider?.provider || matched?.id || 'custom';
            config.provider = { ...config.provider, provider: id, base_url: base };
            platform = {
              providers: mine.providers, configs: [], drafts: new Map(),
              pick: id, platform: config,
            };
          } catch (err) {
            platformRequest = null;
            if (selectedTab === name) failed(err, () => switchTab(name));
            return;
          }
        }
        renderPage(dialog, platform);
      }
      tabs.onclick = (e) => {
        const name = e.target.dataset.tab;
        if (name && name !== selectedTab) switchTab(name);
      };
      await switchTab(admin && tab === 'platform' ? 'platform' : 'mine');
    } catch (err) {
      failed(err, () => { close(); open(tab); });
    }
  }

  window.chatShowConfig = open;
  window.KunaiLLM = { open, logo };
})();
