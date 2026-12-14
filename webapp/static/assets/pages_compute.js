/* 算力与选型。自检、估算和任务提交各自更新，避免刷新时丢失表单和文件。 */
'use strict';

const CP_TASKS = [
  ['image_3d', '3D 影像（分割 / 分类）'],
  ['image_2d', '2D 影像（分类）'],
  ['radiomics', '影像组学特征'],
  ['tabular', '表格 / 生存分析'],
  ['llm_lora', '大模型 LoRA 微调'],
];

Pages.compute = async function (view) {
  markNav('gpu');
  const route = location.hash;
  const target = new URLSearchParams(route.split('?')[1]).get('node');
  clearTimeout(CpJobState.timer);
  Object.assign(CpJobState, { node: null, fileId: '', fileName: '', msg: '', job: null });
  if (target !== null) {
    setTitle('创建计算任务', '<a href="#/gpu">GPU 节点</a> / 创建计算任务', 'serving');
    view.onclick = null;
    view.innerHTML = '<div class="empty">正在读取节点和模板…</div>';
    try {
      const [pool] = await Promise.all([cpApi('/api/gpu/nodes'), cpLoadTemplates()]);
      if (route !== location.hash) return;
      const node = pool.nodes.find((n) => String(n.id) === target);
      if (!node) throw new Error('所选节点已移除或不可用，请重新选择。');
      if (!pool.ssh_available) throw new Error('当前缺少 SSH 客户端，请在安装后重新连接。');
      if (!CpJobState.templates.length) throw new Error('暂时无法读取任务模板，请稍后重试。');
      CpJobState.node = node;
      view.innerHTML = '<div class="gn gn-task"><div class="gn-panel gn-target">'
        + ic('serving', 22) + '<div><b>' + esc(node.name) + '</b><p>'
        + esc(node.username + '@' + node.host + ':' + node.port) + '</p></div>'
        + '<a class="gn-btn" href="#/gpu">切换节点</a></div>' + cpJobHtml() + '</div>';
      cpBindJob();
    } catch (error) {
      if (route === location.hash) view.innerHTML = '<div class="card">' + esc(error.message)
        + ' <a href="#/gpu">返回 GPU 节点</a></div>';
    }
    return;
  }
  setTitle('算力与选型', '<a href="#/gpu">GPU 节点</a> / 算力与选型', 'serving');
  view.onclick = null;
  cpWorkspace(view);
};

async function cpApi(path, body) {
  const opt = body ? {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  } : {};
  const r = await fetch(path, opt);
  const d = await r.json().catch(() => ({}));
  if (!r.ok || d.ok === false || !Object.keys(d).length) {
    const reason = Array.isArray(d.detail) ? d.detail.map((item) => item.msg).join('，') : d.detail;
    throw new Error(reason || d.message || ('请求失败（HTTP ' + r.status + '）'));
  }
  return d;
}

function cpWorkspace(view) {
  const root = document.createElement('div');
  root.className = 'gn cp-workspace';
  view.replaceChildren(root);
  const find = (selector) => $(selector, root);
  const modes = [['plan', 'tune', '算力估算'], ['run', 'jobs', '运行任务'], ['cloud', 'cloud', '云端配置']];
  root.innerHTML = `
    <section class="cp-overview" aria-label="计算环境">
      <header class="gn-between">
        <div class="gn-line"><h2>当前算力</h2><span id="cp-mode"></span></div>
        <div class="gn-line">
          <button type="button" id="cp-refresh" class="gn-btn">重新自检</button>
          <a href="#/gpu" class="gn-btn">GPU 节点 ${ic('arrowUpRight', 14)}</a>
        </div>
      </header>
      <div id="cp-resources" role="status">正在检测本机与云端资源…</div>
    </section>
    <nav class="cp-tabs" aria-label="算力工作区">
      ${modes.map(([key, icon, label]) => `<button type="button" data-show="${key}" aria-controls="cp-${key}"
        aria-pressed="${key === 'plan'}">${ic(icon, 16)}${label}</button>`).join('')}
    </nav>
    <section id="cp-plan" class="cp-split">
      <form class="cp-inputs" id="cp-form">
        <h2>任务参数</h2>
        <label>任务类型<select id="cp-task" name="task">${CP_TASKS.map(([key, label]) =>
          `<option value="${key}">${label}</option>`).join('')}</select></label>
        <div id="cp-fields"></div>
        <div class="gn-between cp-actions">
          <button type="reset" class="gn-btn">重置参数</button>
          <button id="cp-run-advice" class="gn-btn primary">${ic('stats',16)} 估算算力</button>
        </div>
      </form>
      <div id="cp-advice" aria-live="polite"></div>
    </section>
    <section id="cp-run" class="gn-task" hidden>正在加载模板…</section>
    <section id="cp-cloud" class="cp-split" hidden>
      <form id="cp-setup" class="cp-inputs">
        <h2>配置 AutoDL</h2>
        <div id="cp-providers"></div>
        <label>开发者 Token<input id="cp-token" type="password" autocomplete="off" required
          placeholder="粘贴 AutoDL 开发者 Token"></label>
        <p>在 AutoDL 控制台的「账号 → 设置」获取开发者 Token，需完成个人或企业认证。</p>
        <div class="gn-between cp-actions">
          <a href="https://www.autodl.com/home" target="_blank" rel="noopener noreferrer" class="gn-btn">打开 AutoDL ${ic('arrowUpRight',14)}</a>
          <button id="cp-save" class="gn-btn primary">保存并自检</button>
        </div>
        <output id="cp-save-out" role="status"></output>
        <details><summary>配置文件位置</summary><code id="cp-path">~/.kunai/compute.json</code></details>
      </form>
      <div class="cp-ssh">
        <h2>已有云端实例</h2>
        <p>使用实例的 SSH 登录指令接入个人节点，直接在指定机器上运行任务。</p>
        <a href="#/gpu" class="gn-btn">${ic('serving',16)} 接入 GPU 节点</a>
      </div>
    </section>
    <section class="card cp-routes">
      <h2>常见任务运行位置</h2>
      <div id="cp-preview">正在检查可用资源…</div>
    </section>`;

  const refresh = find('#cp-refresh');
  const save = find('#cp-save');
  const token = find('#cp-token');
  const output = find('#cp-save-out');
  const task = find('#cp-task');
  const form = find('#cp-form');
  const advice = find('#cp-advice');
  const fields = find('#cp-fields');
  const drafts = {};
  let jobEdited = false;
  find('#cp-run').oninput = () => { jobEdited = true; };
  let revision = 0;
  let timer;

  function show(mode) {
    for (const button of $$('.cp-tabs button', root)) {
      const active = button.dataset.show === mode;
      button.setAttribute('aria-pressed', String(active));
      find('#' + button.getAttribute('aria-controls')).hidden = !active;
    }
  }

  root.addEventListener('click', (event) => {
    const button = event.target.closest('[data-show]');
    if (!button) return;
    if (button.closest('#cp-advice') && button.dataset.show === 'run') {
      const template = find('#cp-jtpl');
      const key = { tabular: 'tabular_ml', llm_lora: 'llm_lora' }[task.value] || 'image_classification';
      if (!jobEdited && template && !template.disabled && !find('#cp-jfile').files.length && !CpJobState.job) {
        if (template.value !== key && CpJobState.templates.some((item) => item.key === key)) {
          template.value = key;
          template.onchange();
        }
        const mode = find('#cp-jp-mode');
        if (mode) mode.value = task.value === 'image_3d' ? '3d' : '2d';
        for (const key of ['folds', 'epochs', 'batch']) {
          const target = find('#cp-jp-' + key);
          const source = find('#cp-' + key);
          if (target && source) {
            target.value = source.valueAsNumber >= Number(target.min) ? source.value : target.defaultValue;
          }
        }
      }
    }
    show(button.dataset.show);
    if (!button.closest('.cp-tabs')) {
      const tab = find('.cp-tabs [data-show="' + button.dataset.show + '"]');
      tab.focus({ preventScroll: true });
      tab.scrollIntoView?.({ block: 'nearest' });
    }
  });

  async function checkStatus() {
    refresh.disabled = save.disabled = true;
    refresh.textContent = '自检中…';
    try {
      const status = await cpApi('/api/compute/status');
      if (root.isConnected) cpStatus(root, status);
    } catch (error) {
      find('#cp-mode').textContent = '';
      find('#cp-resources').textContent = '自检失败，请重试。' + error.message;
      find('#cp-providers').textContent = find('#cp-preview').textContent = '状态未知，请重新自检。';
    } finally {
      refresh.textContent = '重新自检';
      refresh.disabled = save.disabled = false;
    }
  }

  refresh.onclick = () => {
    output.textContent = '';
    checkStatus();
  };
  find('#cp-setup').onsubmit = async (event) => {
    event.preventDefault();
    if (save.disabled) return;
    if (!token.value.trim()) {
      token.focus();
      output.textContent = '请填写开发者 Token';
      return;
    }
    refresh.disabled = save.disabled = token.disabled = true;
    output.textContent = '正在保存并校验凭证…';
    try {
      const result = await cpApi('/api/compute/setup', {
        provider: 'autodl', creds: { token: token.value.trim() },
      });
      if (!root.isConnected) return;
      token.value = '';
      output.textContent = result.health?.healthy ? '已保存，校验通过。'
        : '已保存，校验未通过。' + (result.health?.message || '请检查凭证后重新自检。');
      await checkStatus();
    } catch (error) {
      output.textContent = '保存失败，' + error.message;
    } finally {
      refresh.disabled = save.disabled = token.disabled = false;
    }
  };

  function estimate(explicit = false, scroll = false) {
    clearTimeout(timer);
    const request = ++revision;
    if (!form.checkValidity()) {
      advice.textContent = '请检查参数范围后重新估算。';
      return;
    }
    const body = { task: task.value };
    for (const input of fields.querySelectorAll('input')) body[input.name] = input.valueAsNumber;
    const previous = find('.cp-result');
    if (previous) {
      previous.setAttribute('aria-busy', 'true');
      previous.inert = true;
    } else {
      advice.textContent = '正在估算资源需求…';
    }
    timer = setTimeout(async () => {
      if (!root.isConnected) return;
      try {
        const data = await cpApi('/api/compute/advice', body);
        if (!root.isConnected || request !== revision) return;
        advice.innerHTML = cpAdvice(data);
        if (scroll && !find('#cp-plan').hidden && advice.getBoundingClientRect().top > form.getBoundingClientRect().bottom - 5) {
          advice.scrollIntoView?.({ block: 'start' });
        }
      } catch (error) {
        if (request === revision) advice.textContent = '估算失败，' + error.message;
      }
    }, explicit ? 0 : 350);
  }

  function renderFields() {
    fields.innerHTML = cpFields(task.value, drafts[task.value] || {});
    estimate(true);
  }
  fields.oninput = (event) => {
    const input = event.target;
    drafts[task.value] ||= {};
    drafts[task.value][input.name] = input.value;
    estimate();
  };
  task.onchange = renderFields;
  form.onreset = (event) => {
    event.preventDefault();
    delete drafts[task.value];
    renderFields();
  };
  form.onsubmit = (event) => {
    event.preventDefault();
    estimate(true, true);
  };
  async function loadJobs() {
    const host = find('#cp-run');
    host.textContent = '正在加载模板…';
    await cpLoadTemplates();
    if (!root.isConnected) return;
    if (!CpJobState.templates.length) {
      host.innerHTML = '任务模板暂时不可用。 <button class="gn-btn">重新加载</button>';
      $('button', host).onclick = loadJobs;
      return;
    }
    host.innerHTML = cpJobHtml();
    cpBindJob();
  }
  renderFields();
  checkStatus();
  loadJobs();
}

function cpStatus(root, status) {
  const hw = status.hardware || {};
  const gpu = hw.gpu && hw.gpu !== '无 NVIDIA 显卡';
  const providers = status.providers || [];
  const active = providers.filter((p) => p.healthy);
  const cloud = active.map((p) => p.label || p.name).join('、');
  const runtime = [hw.platform, hw.torch && 'PyTorch ' + hw.torch];
  if (/^\d+(\.\d+)*$/.test(hw.cuda) && !hw.torch?.includes('+cpu')) runtime.push('CUDA ' + hw.cuda);
  $('#cp-mode', root).textContent = gpu ? 'GPU 模式' : 'CPU 模式';
  const metrics = [
    ['cpu', '处理器', hw.cpus && hw.cpus + ' 核'],
    ['layers', '系统内存', hw.ram_gb && +hw.ram_gb.toFixed(1) + ' GB'],
    ['data', '可用磁盘', hw.disk_free_gb != null && Math.floor(hw.disk_free_gb) + ' GB'],
    ['serving', 'NVIDIA GPU', gpu ? hw.gpu : '未检测到'],
    ['cloud', '云端算力', cloud || (providers.length ? '校验失败' : '未配置')],
  ];
  $('#cp-resources', root).innerHTML = `
    <dl>${metrics.map(([icon, title, value]) => `<div><dt>${ic(icon,15)}${title}</dt>
      <dd>${esc(value || '未知')}</dd></div>`).join('')}</dl>
    <p>${esc(runtime.filter(Boolean).join('  ·  '))}</p>`;
  $('#cp-path', root).textContent = status.config_path || '~/.kunai/compute.json';
  $('#cp-providers', root).innerHTML = providers.map((p) =>
    `<p><b>${esc(p.label || p.name)} · ${p.healthy ? '校验通过' : '校验失败'}</b> ${esc(p.message)}</p>`).join('');
  const rows = (status.route_preview || []).map((r) => {
    const location = r.where === 'local' ? '本地' : r.where === 'cloud' ? '云端 · ' + r.provider : '资源不足';
    const warnings = (r.warnings || []).filter(Boolean);
    return `<tr><td>${esc(r.task)}</td>
      <td><span class="cp-place" data-route="${esc(r.where)}">${esc(location)}</span></td>
      <td>${esc(r.reason)}
        ${r.est_cost_yuan ? `<p>约 ${esc(r.est_minutes)} 分钟 / ¥${esc(r.est_cost_yuan)}</p>` : ''}
        ${warnings.length ? `<details><summary>${r.where === 'unroutable' ? '为什么跑不了' : '运行提示'}</summary>
          ${esc(warnings.join('；'))}</details>` : ''}</td></tr>`;
  }).join('');
  $('#cp-preview', root).innerHTML = rows ? `<table><thead><tr><th>示例任务</th><th>运行位置</th><th>判断依据</th></tr></thead>
    <tbody>${rows}</tbody></table>` : '暂无运行位置预览';
}

function cpFields(task, values) {
  const image = task === 'image_2d' || task === 'image_3d';
  const volume = task === 'image_3d';
  const fields = [['cases', 'n_cases', '样本数', 220]];
  if (image || task === 'radiomics') {
    fields.push(['slices', 'n_slices', task === 'image_2d' ? '每例张数' : '每例层数', 180],
      ['slicemb', 'slice_mb', '单张大小 (MB)', 0.5, 0.001, 'any']);
  }
  if (image) {
    fields.push(['size', 'image_size', volume ? 'Patch 边长' : '图像边长', volume ? 128 : 512],
      ['batch', 'batch', '批大小 (Batch)', volume ? 2 : 32]);
  }
  if (task === 'llm_lora') {
    fields.push(['params', 'params_b', '模型参数量 (B)', 7, 0.001, 'any'],
      ['tokens', 'tokens', '语料 Token 数', 2000000]);
  }
  if (task === 'tabular') fields.push(['feats', 'n_features', '特征列数', 86]);
  if (image || task === 'llm_lora') fields.push(['epochs', 'epochs', '训练轮数', image ? 60 : 3]);
  if (image || task === 'tabular') fields.push(['folds', 'folds', '交叉验证折数', 5]);
  return fields.map(([id, name, label, value, min = 1, step = 1]) =>
    `<label>${label}<input id="cp-${id}" name="${name}" type="number" min="${min}" step="${step}"
      required value="${esc(values[name] ?? value)}"></label>`).join('');
}

function cpAdvice(data) {
  const dm = data.demand;
  const rec = data.recommendation;
  const env = data.environment;
  const exceeds = rec && rec.vram < dm.vram_with_headroom_gb;
  const title = exceeds ? '超出单卡显存范围' : rec?.name || 'CPU 计算';
  const subtitle = exceeds ? '建议减小批大小或输入尺寸后重新估算。'
    : rec ? `${rec.vram} GB 显存 · 目录价 ¥${rec.price} / 小时` : '优先使用本机，按内存需求选择实例。';
  const metrics = [
    ['建议显存', rec ? dm.vram_with_headroom_gb + ' GB' : '无需 GPU'],
    ['内存', dm.ram_gb + ' GB'], ['存储', dm.storage_gb + ' GB'],
    ['预计机时', dm.est_hours + ' h'], ['预计 GPU 费用', exceeds ? '待调整' : '¥' + dm.est_cost_yuan],
  ];
  const alts = data.alternatives.map((a) =>
    `<div class="cp-alt"><b>${esc(a.verdict)} · ${esc(a.name)}</b>
      ${a.price ? '¥' + esc(a.price) + '/时' : ''}<p>${esc(a.tradeoff)}</p></div>`).join('');
  return `<div class="card cp-result">
    <h2>选型建议</h2>
    <div class="cp-pick">${ic(rec ? 'serving' : 'cpu', 23)}
      <div><strong>${esc(title)}</strong><p>${esc(subtitle)}</p></div>
    </div>
    <dl>${metrics.map(([name, value]) => `<div><dt>${name}</dt><dd>${esc(value)}</dd></div>`).join('')}</dl>
    <p>${rec ? '显存已计入余量，费用以实际用量和平台价格为准。' : '机时按 CPU 计算估算，云端 CPU 实例另行计费。'}</p>
    <div class="gn-line cp-actions" role="group" aria-label="下一步">
      ${data.task !== 'radiomics' ? `<button type="button" data-show="run" class="gn-btn primary">下一步 · 配置任务 ${ic('arrowRight',15)}</button>` : ''}
      ${rec ? '<button type="button" data-show="cloud" class="gn-btn">配置云端</button>' : ''}
    </div>
    ${exceeds ? '' : `<details><summary>选型依据${alts ? '与备选方案' : ''}</summary>
      ${data.sections.map((item) => `<h3>${esc(item.title)}</h3><p>${esc(item.body)}</p>`).join('')}${alts}</details>`}
    <details><summary>镜像与依赖</summary>
      <p>${esc(env.image)} · Python ${esc(env.python)}</p>
      <div class="codeblock">pip install ${esc(env.deps.join(' '))}</div>
      <p>${esc(env.why)} ${esc(env.note)}</p>
    </details>
    <details><summary>估算假设</summary>
      <p>估算显存 ${esc(dm.vram_gb)} GB · 原始数据 ${esc(dm.raw_storage_gb)} GB</p>
      <p>${esc(dm.vram_basis)}</p>
      <ul class="cp-as">${data.assumptions.map((s) => `<li>${esc(s)}</li>`).join('')}</ul>
      <p>${esc(data.disclaimer)}</p>
    </details>
  </div>`;
}

const CpJobState = { templates: [], tpl: 'tabular_ml', node: null, job: null, timer: 0, msg: '', fileId: '', fileName: '' };

function cpBindJob() {
  const card = $('#cp-job-card');
  const select = $('#cp-jtpl', card);
  select.onchange = () => {
    Object.assign(CpJobState, { tpl: select.value, fileId: '', fileName: '', msg: '' });
    card.outerHTML = cpJobHtml();
    cpBindJob();
    if (CpJobState.job) cpRenderJob();
  };
  $('#cp-jrun', card).onclick = cpJobRun;
  $('#cp-jfile', card).onchange = () => {
    CpJobState.fileId = '';
    CpJobState.fileName = '';
  };
}

async function cpLoadTemplates() {
  try {
    const d = await cpApi('/api/compute/templates');
    CpJobState.templates = d.templates || [];
    if (!CpJobState.templates.some((t) => t.key === CpJobState.tpl)) {
      CpJobState.tpl = CpJobState.templates[0]?.key || 'tabular_ml';
    }
  } catch (e) {
    CpJobState.templates = [];
  }
}

function cpJobHtml() {
  const tpls = CpJobState.templates.map((t) => '<option value="' + esc(t.key) + '"'
    + (CpJobState.tpl === t.key ? ' selected' : '') + '>' + esc(t.label)
    + (t.need_gpu ? ' · 需显卡' : ' · CPU 即可') + '</option>').join('');
  const t = CpJobState.templates.find((x) => x.key === CpJobState.tpl) || {};
  const cls = { local: 'ok', 'syntax-only': 'warn' };
  const verify = t.verified && !CpJobState.node
    ? '<span class="chip ' + (cls[t.verified] || '') + '">'
      + (t.verified === 'local' ? '本机已跑通' : '仅语法校验') + '</span>' : '';
  const paramInputs = cpJobParams(t);
  const node = CpJobState.node;
  const ext = { tabular_ml: '.csv', image_classification: '.npz', llm_lora: '.jsonl' }[t.key];
  return '<div class="card" id="cp-job-card"><div class="row spread"><h3 style="margin:0">'
    + (node ? '任务配置' : '创建计算任务') + '</h3>'
    + verify + '</div>'
    + (node ? '<div class="sub">提交后将数据和任务脚本发送到「' + esc(node.name) + '」。'
      + (node.status !== 'ok' ? '该节点尚未通过连接测试。' : '') + '</div>'
      : '<div class="sub">系统根据模板和可用资源选择运行位置。使用自己的实例可前往 <a href="#/gpu">GPU 节点</a> 指定机器。</div>')
    + '<div class="grid2" style="margin-top:10px">'
    + '<label class="field"><span>任务模板</span><select id="cp-jtpl">' + tpls + '</select></label>'
    + '<label class="field"><span>数据文件（' + esc(ext || '') + '）</span>'
    + '<input id="cp-jfile" type="file" accept="' + esc(ext || '') + '"></label>'
    + paramInputs + '</div>'
    + (t.needs ? '<div class="hint" style="margin-top:6px">需要：' + esc(t.needs.join('；')) + '</div>' : '')
    + '<div class="row" style="gap:8px;margin-top:10px">'
    + '<button class="gn-btn primary" id="cp-jrun">' + (node ? '提交到此节点' : '提交任务') + '</button>'
    + '<span class="hint" role="status" id="cp-jmsg">' + esc(CpJobState.msg) + '</span></div>'
    + '<div id="cp-jout"></div></div>';
}

function cpJobParams(t) {
  const k = CpJobState.tpl;
  if (k === 'tabular_ml') {
    return '<label class="field"><span>目标列（0/1）</span>'
      + '<input id="cp-jp-target" value="event" placeholder="event"></label>'
      + '<label class="field"><span>折数</span><input id="cp-jp-folds" type="number" min="2" required value="5"></label>';
  }
  if (k === 'image_classification') {
    return '<label class="field"><span>维度</span><select id="cp-jp-mode">'
      + '<option value="2d">2D</option><option value="3d">3D</option></select></label>'
      + '<label class="field"><span>轮数</span><input id="cp-jp-epochs" type="number" min="1" required value="2"></label>'
      + '<label class="field"><span>批大小 (Batch)</span><input id="cp-jp-batch" type="number" min="1" required value="8"></label>';
  }
  if (k === 'llm_lora') {
    return '<label class="field"><span>基座模型</span>'
      + '<input id="cp-jp-model" value="Qwen/Qwen2.5-0.5B"></label>'
      + '<label class="field"><span>轮数</span><input id="cp-jp-epochs" type="number" min="1" required value="1"></label>';
  }
  return '';
}

function cpJobParamsValue() {
  const v = {};
  const g = (id) => { const el = $('#' + id); return el ? el.value.trim() : ''; };
  if (CpJobState.tpl === 'tabular_ml') {
    v.target = g('cp-jp-target') || 'event';
    v.folds = Number(g('cp-jp-folds')) || 5;
  } else if (CpJobState.tpl === 'image_classification') {
    v.mode = g('cp-jp-mode') || '2d';
    v.epochs = Number(g('cp-jp-epochs')) || 2;
    v.batch = Number(g('cp-jp-batch')) || 8;
  } else if (CpJobState.tpl === 'llm_lora') {
    v.model_name = g('cp-jp-model') || 'Qwen/Qwen2.5-0.5B';
    v.epochs = Number(g('cp-jp-epochs')) || 1;
  }
  return v;
}

async function cpJobRun() {
  const f = $('#cp-jfile');
  const run = $('#cp-jrun');
  if (!run || run.disabled) return;
  const controls = $$('#cp-job-card input, #cp-job-card select, #cp-jrun');
  if (controls.some((el) => !el.reportValidity())) return;
  const setMsg = (t) => {
    if (!run.isConnected) return;
    CpJobState.msg = t;
    $('#cp-jmsg').textContent = t;
  };
  const template = CpJobState.tpl;
  const nodeId = CpJobState.node?.id || 0;
  const params = cpJobParamsValue();
  controls.forEach((el) => { el.disabled = true; });
  try {
    // 两条入口：选了新文件就先上传；已经有 file_id（工作台里传过、或上次提交留下的）直接用。
    // 后者不只是省一次上传——工作台的画像/统计都挂在同一个 file_id 上，
    // 换一条链路重传会让"这份数据算过什么"对不上。
    let fid = CpJobState.fileId;
    if (!fid && f?.files[0]) {
      if (!f.files[0].name.toLowerCase().endsWith(f.accept)) {
        throw new Error('当前模板需要 ' + f.accept + ' 文件');
      }
      setMsg('上传数据…');
      const fd = new FormData();
      fd.append('file', f.files[0]);
      const upload = template === 'tabular_ml' ? '/api/workbench/upload' : '/api/compute/upload';
      const up = await fetch(upload, { method: 'POST', body: fd }).then((r) => r.json());
      if (!run.isConnected) return;
      if (!up.file_id) throw new Error(up.detail || '上传失败');
      fid = up.file_id;
      CpJobState.fileId = fid;
      CpJobState.fileName = (f.files[0] && f.files[0].name) || '';
    }
    if (!fid) { setMsg('先选一个数据文件'); return; }
    setMsg('提交任务…');
    const r = await fetch('/api/compute/jobs', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ template, file_id: fid, params, node_id: nodeId }),
    });
    const d = await r.json();
    if (!run.isConnected) return;
    if (!r.ok) throw new Error(d.detail || ('HTTP ' + r.status));
    CpJobState.job = d.job;
    setMsg('已提交：' + d.job.template_label);
    cpRenderJob();
    cpPoll();
  } catch (e) {
    setMsg('提交失败：' + e.message);
  } finally {
    controls.forEach((el) => { el.disabled = false; });
  }
}

function cpPoll() {
  clearTimeout(CpJobState.timer);
  const id = CpJobState.job && CpJobState.job.id;
  if (!id) return;
  const tick = async () => {
    if (!$('#cp-jout') || CpJobState.job?.id !== id) return;
    try {
      const d = await cpApi('/api/compute/jobs/' + encodeURIComponent(id));
      if (CpJobState.job?.id !== id) return;
      CpJobState.job = d.job;
      cpRenderJob();
      if (['queued', 'running'].includes(d.job.status)) {
        CpJobState.timer = setTimeout(tick, 2500);
      } else {
        const m = $('#cp-jmsg');
        if (m) m.textContent = d.job.status === 'done' ? '完成' : '失败';
      }
    } catch (e) {
      if (CpJobState.job?.id !== id || !$('#cp-jmsg')) return;
      $('#cp-jmsg').textContent = '暂时无法读取进度，正在重试…';
      CpJobState.timer = setTimeout(tick, 5000);
    }
  };
  tick();
}

function cpRenderJob() {
  const host = $('#cp-jout');
  const j = CpJobState.job;
  if (!host || !j) return;
  const badge = { queued: '', running: 'warn', done: 'ok', failed: 'err',
    planned: '' }[j.status] || '';
  const m = j.metrics || {};
  const metricRows = Object.keys(m).length
    ? Object.keys(m).map((k) => '<div class="cp-metric"><span>' + esc(k)
      + '</span><b>' + esc(String(m[k])) + '</b></div>').join('')
    : '';
  host.innerHTML = '<div style="margin-top:12px">'
    + '<div class="row" style="gap:8px;align-items:center">'
    + '<span class="chip ' + badge + '">' + esc(j.status) + '</span>'
    + '<b>' + esc(j.template_label) + '</b>'
    + '<span class="muted">' + esc(j.where || '') + (j.provider ? '/' + esc(j.provider) : '')
    + (j.elapsed_s ? ' · ' + j.elapsed_s + ' s' : '')
    + (j.cost_yuan ? ' · ¥' + j.cost_yuan : '') + '</span></div>'
    + (j.reason ? '<div class="hint" style="margin-top:4px">' + esc(j.reason) + '</div>' : '')
    + (metricRows ? '<div class="grid3" style="margin-top:8px">' + metricRows + '</div>' : '')
    + (j.error ? '<div class="note err" style="margin-top:8px">' + esc(j.error) + '</div>' : '')
    + (j.log_tail ? '<details style="margin-top:8px"><summary class="hint">运行日志</summary>'
      + '<div class="codeblock" style="max-height:220px;overflow:auto">'
      + esc(j.log_tail.split('\n').slice(-40).join('\n')) + '</div></details>' : '')
    + '</div>';

}
