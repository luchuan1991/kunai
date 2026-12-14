/* 管理后台「模型与算力」：平台大模型 Key。可同时保存国产和国际多家，同一时间只启用一家。
 * 密钥只写不读：接口只回传「是否已设置」，页面不显示也不回填已保存的 Key。 */
'use strict';

const AdminLLM = (() => {
  const state = { rows: [], region: 'cn', touched: false, editing: '', busy: false, msg: null };
  const host = () => document.getElementById('adm-platform-llm');
  const logo = p => (window.KunaiLLM?.logo ? window.KunaiLLM.logo(p, 28) : '');
  const short = name => name.split(/[（(]/)[0].trim() || name;
  const keyUrl = (id, tail = '') => '/api/chat/platform/keys/' + encodeURIComponent(id) + tail;

  async function load() {
    const el = host();
    if (!el) return;
    if (!state.rows.length) el.innerHTML = '<div class="card"><div class="adm-empty">读取平台模型…</div></div>';
    try {
      apply(await admApi('/api/chat/platform/keys'));
    } catch (e) {
      el.innerHTML = '<div class="card"><div class="adm-empty err">平台模型读取失败：' + esc(e.message) + '</div></div>';
    }
  }

  function apply(data) {
    state.rows = data.providers || [];
    const active = state.rows.find(r => r.active);
    if (active && !state.touched) state.region = active.region === 'intl' ? 'intl' : 'cn';
    paint();
  }

  function status(r) {
    if (r.active) return '<span class="chip ok">使用中</span>';
    if (r.has_key) return '<span class="chip">已保存</span>';
    return '<span class="chip wait">未设置</span>';
  }

  function form(r) {
    const custom = r.id === 'custom';
    const models = (r.models || []).map(m => '<option value="' + esc(m) + '">').join('');
    const anyActive = state.rows.some(x => x.active);
    return '<form class="apl-form" data-form="' + esc(r.id) + '" autocomplete="off">' +
      '<label>端点地址<input name="base_url" required spellcheck="false" value="' + esc(r.base_url) +
        '" placeholder="' + (custom ? 'https://…/v1' : esc(r.default_base_url)) + '"></label>' +
      '<label>模型<input name="model" spellcheck="false" list="apl-m-' + esc(r.id) + '" value="' +
        esc(r.model || (r.models || [])[0] || '') + '" placeholder="输入模型名称"><datalist id="apl-m-' +
        esc(r.id) + '">' + models + '</datalist></label>' +
      '<label>API Key<input name="api_key" type="password" spellcheck="false"' + (r.has_key ? '' : ' required') +
        ' placeholder="' + (r.has_key ? '已设置，留空沿用原密钥' : '粘贴 API Key') + '"></label>' +
      (r.active ? '' : '<label class="apl-check"><input type="checkbox" name="activate"' +
        (anyActive ? '' : ' checked') + '>保存后启用（所有用户的平台模型改用这一家）</label>') +
      (r.note ? '<p class="apl-note">' + esc(r.note) + '</p>' : '') +
      '<footer>' + (r.key_url ? '<a href="' + esc(r.key_url) +
        '" target="_blank" rel="noopener noreferrer">获取 API Key</a>' : '<span></span>') +
      '<button type="button" class="btn sm ghost" data-act="cancel">取消</button>' +
      '<button class="btn sm primary">保存</button></footer></form>';
  }

  function row(r) {
    const saved = r.saved || r.has_key;
    const acts = (r.has_key && !r.active ? '<button type="button" class="btn sm" data-act="activate">启用</button>' : '') +
      (saved ? '<button type="button" class="btn sm ghost" data-act="test">测试连接</button>' : '') +
      '<button type="button" class="btn sm ghost" data-act="edit"' +
        (state.editing === r.id ? ' aria-expanded="true"' : ' aria-expanded="false"') + '>' +
        (saved ? '修改' : '设置 Key') + '</button>' +
      (saved && !r.active ? '<button type="button" class="btn sm ghost danger" data-act="delete">删除</button>' : '');
    return '<li class="apl-row' + (r.active ? ' on' : '') + '" data-id="' + esc(r.id) + '">' +
      '<span class="apl-logo">' + logo(r) + '</span>' +
      '<div class="apl-name"><b>' + esc(r.id === 'custom' ? '自定义（OpenAI 兼容）' : short(r.name)) + '</b>' +
        '<small>' + esc(saved ? (r.model || '未指定模型') + ' · ' + r.base_url : r.default_base_url || '需要填写端点地址') +
        '</small></div>' + status(r) + '<div class="apl-acts">' + acts + '</div>' +
      (state.editing === r.id ? form(r) : '') + '</li>';
  }

  function paint() {
    const el = host();
    if (!el) return;
    const active = state.rows.find(r => r.active);
    const count = reg => state.rows.filter(r => r.region === reg && r.has_key && r.id !== 'custom').length;
    const list = state.rows.filter(r => r.region === state.region || r.id === 'custom');
    const tab = (reg, label) => '<button type="button" data-region="' + reg + '" aria-pressed="' +
      (state.region === reg) + '">' + label + '<i>' + count(reg) + ' 家已保存</i></button>';
    el.innerHTML = '<div class="card apl">' +
      '<div class="apl-head"><div><h3>平台大模型 Key</h3>' +
      '<p class="sub">可以同时保存国产和国际多家服务商的 Key，同一时间只启用一家。VIP 用户和有模型额度的用户使用启用的这一家。' +
      'Key 加密保存在服务器上，保存后不再显示。</p></div>' +
      '<div class="apl-now">' + (active ? '正在使用 <b>' + esc(short(active.name)) + '</b> · ' +
        esc(active.model || '未指定模型') : '还没有启用平台模型') + '</div></div>' +
      '<div class="apl-tabs" role="group" aria-label="服务商地区">' + tab('cn', '国产') + tab('intl', '国际') + '</div>' +
      '<p class="apl-msg' + (state.msg?.[1] ? ' err' : '') + '" role="status">' + esc(state.msg?.[0] || '') + '</p>' +
      '<ul class="apl-list">' + list.map(row).join('') + '</ul></div>';
    if (state.editing && !state.busy) el.querySelector('.apl-form input')?.focus();
  }

  async function run(action, done) {
    if (state.busy) return;
    state.busy = true;
    const el = host();
    el.querySelectorAll('button, input').forEach(c => { c.disabled = true; });
    try {
      const data = await action();
      if (data?.providers) apply(data);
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
    const region = e.target.closest('[data-region]')?.dataset.region;
    if (region) {
      Object.assign(state, { region, touched: true, editing: '', msg: null });
      return paint();
    }
    const act = e.target.closest('[data-act]')?.dataset.act;
    const id = e.target.closest('[data-id]')?.dataset.id;
    const r = state.rows.find(x => x.id === id);
    if (!act || !r) return;
    const name = short(r.name);
    if (act === 'edit' || act === 'cancel') {
      state.editing = act === 'edit' && state.editing !== id ? id : '';
      state.msg = null;
      return paint();
    }
    if (act === 'activate') {
      if (!confirm('启用 ' + name + ' 后，所有用户的平台模型都改用这一家。确定启用吗？')) return;
      return run(() => admApi(keyUrl(id, '/activate'), { method: 'POST' }), () => '已启用 ' + name);
    }
    if (act === 'delete') {
      if (!confirm('删除 ' + name + ' 的平台 Key 吗？删除后无法恢复，需要重新填写。')) return;
      return run(() => admApi(keyUrl(id), { method: 'DELETE' }), () => '已删除 ' + name + ' 的 Key');
    }
    if (act === 'test') {
      return run(() => admApi(keyUrl(id, '/test'), { method: 'POST' }), (data) => {
        const res = data.result || {};
        if (!res.ok) throw new Error(name + ' 连接失败：' + (res.error || '请核对 Key 和端点地址'));
        return name + ' 连接成功' + (res.models?.length ? '，可用 ' + res.models.length + ' 个模型' : '');
      });
    }
  }

  function onSubmit(e) {
    const f = e.target.closest('.apl-form');
    if (!f) return;
    e.preventDefault();
    const id = f.dataset.form;
    const r = state.rows.find(x => x.id === id);
    const body = { base_url: f.elements.base_url.value.trim(), model: f.elements.model.value.trim(),
      activate: !!f.elements.activate?.checked || !!r?.active };
    const key = f.elements.api_key.value.trim();
    if (key) body.api_key = key;
    run(async () => {
      const data = await admApi(keyUrl(id), { method: 'POST', body: JSON.stringify(body) });
      state.editing = '';
      return data;
    }, () => (body.activate ? '已保存并启用 ' : '已保存 ') + short(r?.name || id));
  }

  // 测试失败时 done() 抛错，run 会把它当错误显示
  function bind() {
    const el = host();
    if (!el || el.dataset.bound) return;
    el.dataset.bound = '1';
    el.addEventListener('click', onClick);
    el.addEventListener('submit', onSubmit);
  }

  return { load: () => { bind(); return load(); } };
})();
window.AdminLLM = AdminLLM;
