/* 管理后台「模型与算力」：多厂商模型配置。
 *
 * 与 admin_llm.js 的分工：
 *   admin_llm.js      管「平台默认那一家」——旧口径，同一时间只启用一家；
 *   本文件            管「多厂商 profile」——deepseek 与 codex 可以同时启用，
 *                     并按用途（推理/写作/看图/轻量）自动路由。
 * 密钥只写不读：接口只回传「是否已设置」，页面不显示也不回填已保存的 Key。
 */
'use strict';

const AdminProfiles = (() => {
  const state = { data: null, editing: '', adding: '', busy: false, msg: null, region: 'cn' };
  const host = () => document.getElementById('adm-llm-profiles');
  const base = '/api/platform/profiles';
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c =>
    ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const short = name => String(name || '').split(/[（(]/)[0].trim() || String(name || '');

  async function load() {
    const el = host();
    if (!el) return;
    if (!state.data) el.innerHTML = '<div class="card"><div class="adm-empty">读取多厂商配置…</div></div>';
    try {
      state.data = await admApi(base);
      paint();
    } catch (e) {
      el.innerHTML = '<div class="card"><div class="adm-empty err">多厂商配置读取失败：' +
        esc(e.message) + '</div></div>';
    }
  }

  function providerOptions(selected) {
    const list = (state.data?.providers || []).filter(p => p.id !== 'custom');
    return list.map(p => '<option value="' + esc(p.id) + '"' +
      (p.id === selected ? ' selected' : '') + '>' + esc(short(p.name)) + '</option>').join('');
  }

  function purposeBoxes(selected) {
    const purposes = state.data?.purposes || {};
    const on = new Set(selected || []);
    return Object.keys(purposes).map(k => '<label class="apl-check"><input type="checkbox" name="purpose" value="' +
      esc(k) + '"' + (on.has(k) ? ' checked' : '') + '>' + esc(purposes[k].label) + '</label>').join('');
  }

  function form(p) {
    const isNew = !p;
    const pid = isNew ? state.adding : p.id;
    const cur = isNew ? { provider: 'deepseek', base_url: '', model: '', purposes: [] } : p;
    const preset = (state.data?.providers || []).find(x => x.id === cur.provider);
    const models = (preset?.models || []).map(m => '<option value="' + esc(m) + '">').join('');
    return '<form class="apl-form apf-form" data-form="' + esc(pid) + '" data-new="' + (isNew ? '1' : '0') +
      '" autocomplete="off">' +
      '<label>厂商<select name="provider">' + providerOptions(cur.provider) + '</select></label>' +
      '<label>端点地址<input name="base_url" required spellcheck="false" value="' + esc(cur.base_url || '') +
        '" placeholder="' + esc(preset?.base_url || 'https://…/v1') + '"></label>' +
      '<label>模型<input name="model" spellcheck="false" list="apf-m-' + esc(pid) + '" value="' +
        esc(cur.model || '') + '" placeholder="留空则用厂商默认"><datalist id="apf-m-' + esc(pid) + '">' +
        models + '</datalist></label>' +
      '<label>API Key<input name="api_key" type="password" spellcheck="false"' +
        (isNew || !cur.has_key ? ' required' : '') + ' placeholder="' +
        (isNew || !cur.has_key ? '粘贴 API Key' : '已设置，留空沿用原密钥') + '"></label>' +
      '<div class="apf-purposes"><span>适用用途</span>' + purposeBoxes(cur.purposes) + '</div>' +
      '<footer><span></span><button type="button" class="btn sm ghost" data-act="cancel">取消</button>' +
      '<button class="btn sm primary">' + (isNew ? '添加' : '保存') + '</button></footer></form>';
  }

  function row(p) {
    const purposes = (p.purposes || []).map(k => state.data?.purposes?.[k]?.label || k).join('、');
    const status = p.enabled
      ? '<span class="chip ok">已启用</span>'
      : '<span class="chip wait">已停用</span>';
    return '<li class="apl-row' + (p.enabled ? ' on' : '') + '" data-id="' + esc(p.id) + '">' +
      '<span class="apl-logo">' + (window.KunaiLLM?.logo ? window.KunaiLLM.logo(p, 28) : '') + '</span>' +
      '<div class="apl-name"><b>' + esc(p.label) + ' <code>' + esc(p.id) + '</code></b>' +
      '<small>' + esc(short(p.provider_name) + ' · ' + (p.model || '未指定模型') + ' · ' + p.base_url) +
      (purposes ? ' · 用途：' + esc(purposes) : '') + '</small></div>' + status +
      '<div class="apl-acts">' +
      '<button type="button" class="btn sm ghost" data-act="test">测试连接</button>' +
      '<button type="button" class="btn sm" data-act="toggle">' + (p.enabled ? '停用' : '启用') + '</button>' +
      '<button type="button" class="btn sm ghost" data-act="edit"' +
        (state.editing === p.id ? ' aria-expanded="true"' : '') + '>修改</button>' +
      '<button type="button" class="btn sm ghost danger" data-act="delete">删除</button>' +
      '</div>' + (state.editing === p.id ? form(p) : '') + '</li>';
  }

  function routesBlock() {
    const purposes = state.data?.purposes || {};
    const profiles = state.data?.profiles || [];
    const routes = state.data?.routes || {};
    const rows = Object.keys(purposes).map(k => {
      const opts = '<option value="">自动（按厂商偏好）</option>' + profiles.map(p =>
        '<option value="' + esc(p.id) + '"' + (routes[k] === p.id ? ' selected' : '') + '>' +
        esc(p.label) + '</option>').join('');
      return '<label>' + esc(purposes[k].label) + '<select data-route="' + esc(k) + '">' + opts +
        '</select></label>';
    }).join('');
    return '<div class="apf-routes"><h4>按用途路由</h4>' +
      '<p class="sub">留空则按厂商偏好自动选；显式指定后该用途固定走这一家。' +
      '指定的 profile 被停用或删除时不会悄悄换一家，会回落到平台默认并标注。</p>' +
      '<div class="apf-route-grid">' + rows + '</div></div>';
  }

  function paint() {
    const el = host();
    if (!el || !state.data) return;
    const profiles = state.data.profiles || [];
    const enabled = profiles.filter(p => p.enabled).length;
    el.innerHTML = '<div class="card apl">' +
      '<div class="apl-head"><div><h3>多厂商模型配置</h3>' +
      '<p class="sub">可以同时启用多家不同厂商（例如 DeepSeek 推理、Codex 写作），' +
      '工作台下拉会列出全部已启用厂商的模型。Key 加密保存在服务器上，保存后不再显示。</p></div>' +
      '<div class="apl-now">' + (enabled ? '已启用 <b>' + enabled + '</b> 家' : '还没有启用任何厂商') +
      '</div></div>' +
      '<p class="apl-msg' + (state.msg?.[1] ? ' err' : '') + '" role="status">' +
      esc(state.msg?.[0] || '') + '</p>' +
      '<ul class="apl-list">' + (profiles.length ? profiles.map(row).join('')
        : '<li class="apl-row"><div class="apl-name"><b>还没有配置</b>' +
          '<small>点下方「添加厂商」把 DeepSeek、Codex 等加进来，可以加多家</small></div></li>') +
      '</ul>' +
      (state.adding ? '<div class="apf-add">' + form(null) + '</div>' : '') +
      '<div class="apl-acts apf-addbtn">' +
      (state.adding ? '' : '<button type="button" class="btn sm primary" data-act="add">添加厂商</button>') +
      '</div>' + routesBlock() + '</div>';
    if (state.editing && !state.busy) el.querySelector('.apl-form input')?.focus();
  }

  async function run(action, done) {
    if (state.busy) return;
    state.busy = true;
    const el = host();
    el.querySelectorAll('button, input, select').forEach(c => { c.disabled = true; });
    try {
      const data = await action();
      if (data?.profiles) state.data = data;
      state.msg = [done(data), false];
      document.dispatchEvent(new Event('kunai-model-changed'));
    } catch (e) {
      state.msg = [e.message, true];
    } finally {
      state.busy = false;
      paint();
    }
  }

  function onClick(e) {
    const act = e.target.closest('[data-act]')?.dataset.act;
    if (!act) return;
    if (act === 'add') { state.adding = 'p' + Date.now().toString(36); state.editing = ''; state.msg = null; return paint(); }
    if (act === 'cancel') { state.adding = ''; state.editing = ''; state.msg = null; return paint(); }
    const id = e.target.closest('[data-id]')?.dataset.id;
    const p = (state.data?.profiles || []).find(x => x.id === id);
    if (!p) return;
    if (act === 'edit') {
      state.editing = state.editing === id ? '' : id;
      state.adding = '';
      state.msg = null;
      return paint();
    }
    if (act === 'toggle') {
      return run(() => admApi(base + '/' + encodeURIComponent(id) + '/enabled', {
        method: 'POST', body: JSON.stringify({ enabled: !p.enabled }),
      }), () => (p.enabled ? '已停用 ' : '已启用 ') + p.label);
    }
    if (act === 'delete') {
      if (!confirm('删除「' + p.label + '」吗？指向它的用途路由会一并清除。')) return;
      return run(() => admApi(base + '/' + encodeURIComponent(id), { method: 'DELETE' }),
        () => '已删除 ' + p.label);
    }
    if (act === 'test') {
      return run(() => admApi(base + '/' + encodeURIComponent(id) + '/test', { method: 'POST' }), (data) => {
        const res = data.result || {};
        if (!res.ok) throw new Error(p.label + ' 连接失败：' + (res.error || '请核对 Key 和端点地址'));
        return p.label + ' 连接成功' + (res.models?.length ? '，可用 ' + res.models.length + ' 个模型' : '');
      });
    }
  }

  function onSubmit(e) {
    const f = e.target.closest('.apf-form');
    if (!f) return;
    e.preventDefault();
    const pid = f.dataset.form;
    const isNew = f.dataset.new === '1';
    const body = {
      provider: f.elements.provider.value,
      base_url: f.elements.base_url.value.trim(),
      model: f.elements.model.value.trim(),
      purposes: [...f.querySelectorAll('input[name=purpose]:checked')].map(c => c.value),
      enabled: true,
    };
    const key = f.elements.api_key.value.trim();
    if (key) body.api_key = key;
    run(async () => {
      const data = await admApi(base + '/' + encodeURIComponent(pid), {
        method: 'POST', body: JSON.stringify(body),
      });
      state.adding = '';
      state.editing = '';
      // 保存接口只回单个 profile，重新拉一次拿全量视图
      return await admApi(base);
    }, () => (isNew ? '已添加厂商' : '已保存'));
  }

  function onChange(e) {
    const purpose = e.target.closest('[data-route]')?.dataset.route;
    if (!purpose) return;
    const profileId = e.target.value || null;
    run(() => admApi(base + '/routes/' + encodeURIComponent(purpose), {
      method: 'POST', body: JSON.stringify({ profile_id: profileId }),
    }), () => profileId ? '已把该用途固定到指定厂商' : '已恢复自动选择');
  }

  function bind() {
    const el = host();
    if (!el || el.dataset.bound) return;
    el.dataset.bound = '1';
    el.addEventListener('click', onClick);
    el.addEventListener('submit', onSubmit);
    el.addEventListener('change', onChange);
  }

  return { load: () => { bind(); return load(); } };
})();
window.AdminProfiles = AdminProfiles;
