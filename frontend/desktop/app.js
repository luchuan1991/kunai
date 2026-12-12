/* kunai 桌面壳的前端逻辑。
 *
 * 三条铁律
 * --------
 * 1. **不存长期密钥**：session_key 只在内存里，刷新页面即失效，前端资源被复制
 *    也拿不到可复用的凭据。
 * 2. **所有写操作签名**：HMAC 绑定 method+path+body，改了 payload 签名立刻失效，
 *    中间人即便拿到 access token 也调不动任务。
 * 3. **不含任何算法**：这里只有表单渲染和请求转发，方法实现全在后端。
 */
'use strict';

const PORT = window.__KUNAI_PORT__ ||
  new URLSearchParams(location.search).get('port') ||
  localStorage.getItem('kunai.port') || '8765';
const API = `http://127.0.0.1:${PORT}/api/v1`;

const state = {
  access: '', refresh: '', sessionKey: null, features: [],
  methods: [], current: null, timer: null,
  uploads: {},   // field -> 上传会话，同一个文件失败后可续传
};

/* ---------------------------------------------------------------- 工具 */
const $ = (id) => document.getElementById(id);
const enc = new TextEncoder();

function hex(buf) {
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, '0')).join('');
}

function randHex(n = 16) {
  const b = new Uint8Array(n);
  crypto.getRandomValues(b);
  return hex(b.buffer);
}

async function sha256Hex(bytes) {
  return hex(await crypto.subtle.digest('SHA-256', bytes));
}

async function hmacHex(keyBytes, text) {
  const key = await crypto.subtle.importKey(
    'raw', keyBytes, { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  return hex(await crypto.subtle.sign('HMAC', key, enc.encode(text)));
}

function log(msg, cls = '') {
  const box = $('log');
  const line = document.createElement('div');
  line.className = cls;
  line.textContent = `[${new Date().toLocaleTimeString()}] ${msg}`;
  box.prepend(line);
}

function say(el, msg, cls = '') {
  el.innerHTML = '';
  if (!msg) return;
  const p = document.createElement('div');
  p.className = cls;
  p.textContent = msg;
  el.appendChild(p);
}

/* ---------------------------------------------------------------- 请求 */
async function signedHeaders(method, path, bodyBytes) {
  const ts = Math.floor(Date.now() / 1000);
  const nonce = randHex(8);
  const digest = await sha256Hex(bodyBytes);
  // 服务端签名用的是 request.url.path，一定带 /api/v1 前缀；
  // 这里传进来的 path 是相对 API 根的，必须补齐，否则签名永远对不上。
  const full = path.startsWith('/api/v1') ? path : `/api/v1${path}`;
  const canonical = [method.toUpperCase(), full, ts, nonce, digest].join('\n');
  const sign = await hmacHex(state.sessionKey, canonical);
  return {
    'X-Kunai-Ts': String(ts),
    'X-Kunai-Nonce': nonce,
    'X-Kunai-Sign': sign,
  };
}

async function call(method, path, payload) {
  const init = { method, headers: { Authorization: `Bearer ${state.access}` } };
  if (payload !== undefined) {
    const bytes = enc.encode(JSON.stringify(payload));
    Object.assign(init.headers, {
      'Content-Type': 'application/json', ...(await signedHeaders(method, path, bytes)),
    });
    init.body = bytes;
  }
  const res = await fetch(API + path, init);
  const text = await res.text();
  let data = {};
  try { data = text ? JSON.parse(text) : {}; } catch { data = { detail: text }; }
  if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
  return data;
}

async function plain(method, path) {
  const res = await fetch(API + path, {
    method, headers: { Authorization: `Bearer ${state.access}` },
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
  return data;
}

/* ---------------------------------------------------------------- 激活 */
async function activate() {
  const key = $('licKey').value.trim();
  if (key.length < 8) return say($('loginMsg'), '授权码格式不正确', 'err');

  $('btnActivate').disabled = true;
  try {
    const res = await fetch(`${API}/auth/activate`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ license_key: key, machine_id: '' }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);

    state.access = data.access;
    state.refresh = data.refresh;
    state.features = data.features;
    state.sessionKey = new Uint8Array(
      data.session_key.match(/.{2}/g).map((h) => parseInt(h, 16)));

    $('who').textContent = `${data.features.length} 个模块已授权`;
    $('dot').classList.add('on');
    $('loginCard').classList.add('hidden');
    ['methodCard', 'jobCard', 'sysCard'].forEach((id) => $(id).classList.remove('hidden'));

    await loadMethods();
    await loadSystem();
    scheduleRefresh();
  } catch (e) {
    say($('loginMsg'), `激活失败：${e.message}`, 'err');
  } finally {
    $('btnActivate').disabled = false;
  }
}

function scheduleRefresh() {
  clearTimeout(state.timer);
  state.timer = setTimeout(refresh, 13 * 60 * 1000);
}

async function refresh() {
  try {
    const res = await fetch(`${API}/auth/refresh`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh: state.refresh }),
    });
    if (res.ok) {
      state.access = (await res.json()).access;
      scheduleRefresh();
    }
  } catch { /* 下次操作会自行报错 */ }
}

/* ---------------------------------------------------------------- 方法 */
async function loadMethods() {
  const data = await plain('GET', '/methods');
  state.methods = data.items;
  const box = $('methods');
  box.innerHTML = '';
  data.items.forEach((m) => {
    const card = document.createElement('div');
    card.className = 'm';
    card.innerHTML = `<b></b><span></span><div class="tags"></div>`;
    card.querySelector('b').textContent = m.title;
    card.querySelector('span').textContent = m.description || m.category;
    const tags = card.querySelector('.tags');
    const t1 = document.createElement('span');
    t1.className = 'tag';
    t1.textContent = m.category;
    tags.appendChild(t1);
    if (m.engine !== 'local') {
      const t2 = document.createElement('span');
      t2.className = 'tag cloud';
      t2.textContent = m.engine === 'cloud' ? `云端 · 需 ${m.min_gpu_gb}G 显存` : '大模型';
      tags.appendChild(t2);
    }
    card.onclick = () => selectMethod(m, card);
    box.appendChild(card);
  });
  $('ver').textContent = `${data.count} 个方法`;
}

function selectMethod(m, node) {
  document.querySelectorAll('.m').forEach((n) => n.classList.remove('active'));
  node.classList.add('active');
  state.current = m;
  $('paramCard').classList.remove('hidden');
  $('paramTitle').textContent = m.title;
  $('estCost').textContent = m.engine === 'local'
    ? '本地执行 · 数据不出机器'
    : `预估 ${m.est_minutes} 分钟`;

  const box = $('params');
  box.innerHTML = '';
  m.inputs.forEach((f) => {
    const label = document.createElement('label');
    label.textContent = f.label + (f.required ? ' *' : '');
    box.appendChild(label);

    let el;
    if (f.type === 'select') {
      el = document.createElement('select');
      f.options.forEach((o) => {
        const opt = document.createElement('option');
        opt.value = o; opt.textContent = o;
        if (o === f.default) opt.selected = true;
        el.appendChild(opt);
      });
    } else if (f.type === 'file') {
      el = document.createElement('input');
      el.type = 'file';
      el.multiple = true;
      el.dataset.kind = 'file';
    } else if (f.type === 'text' && (f.name === 'text' || f.name === 'vars')) {
      el = document.createElement('textarea');
      el.rows = 3;
      if (f.default) el.value = f.default;
    } else {
      el = document.createElement('input');
      el.type = f.type === 'number' ? 'number' : 'text';
      if (f.default !== null && f.default !== undefined) el.value = f.default;
    }
    el.id = `f_${f.name}`;
    el.dataset.field = f.name;
    el.dataset.type = f.type;
    box.appendChild(el);
    if (f.hint) {
      const hint = document.createElement('div');
      hint.className = 'muted';
      hint.style.fontSize = '12px';
      hint.textContent = f.hint;
      box.appendChild(hint);
    }
  });
  $('paramCard').scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

/* ---------------------------------------------------------------- 上传 */
const CHUNK = 8 * 1024 * 1024;   // 与后端 CHUNK_SIZE 保持一致

async function putBinary(path, bytes) {
  const headers = {
    Authorization: `Bearer ${state.access}`,
    ...(await signedHeaders('PUT', path, bytes)),
  };
  const res = await fetch(API + path, { method: 'PUT', headers, body: bytes });
  const text = await res.text();
  const data = text ? JSON.parse(text) : {};
  if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
  return data;
}

/* 分片上传。GB 级文件不能一次 arrayBuffer 读进内存，也不能一次 POST。
 * 断点续传靠后端会话：同一文件重新提交时会跳过已收的分片。
 * 不预计算全量 sha256——浏览器对 2 GB 文件算哈希要几分钟，得不偿失；
 * 完整性由每片长度约束 + 服务端合并后回传的 sha256 保证。 */
async function uploadFile(file, field, onProgress) {
  const total = Math.max(1, Math.ceil(file.size / CHUNK));
  let sess = state.uploads[field];

  if (!sess || sess.name !== file.name || sess.size !== file.size) {
    sess = await call('POST', '/uploads', {
      name: file.name, size: file.size, sha256: '', chunk_size: CHUNK,
    });
    sess.name = file.name;
    sess.size = file.size;
    state.uploads[field] = sess;
  }

  const done = new Set(sess.received || []);
  for (let i = 0; i < total; i += 1) {
    if (done.has(i)) continue;
    const piece = file.slice(i * CHUNK, Math.min((i + 1) * CHUNK, file.size));
    const bytes = new Uint8Array(await piece.arrayBuffer());
    await putBinary(`/uploads/${sess.upload_id}/chunks/${i}`, bytes);
    onProgress((i + 1) / total, i + 1, total);
  }

  const res = await call('POST', `/uploads/${sess.upload_id}/complete`, {});
  delete state.uploads[field];
  log(`上传完成 ${file.name}（${(res.size / 1e6).toFixed(1)} MB）`);
  return res.ref;   // upload://<id>，提交任务时当参数值
}

/* ---------------------------------------------------------------- 任务 */
async function submit() {
  if (!state.current) return;
  const params = {};
  const pending = [];

  state.current.inputs.forEach((f) => {
    const el = $(`f_${f.name}`);
    if (!el) return;
    if (f.type === 'file') {
      if (el.files && el.files.length) pending.push([f, el.files[0]]);
    } else if (f.type === 'number') {
      if (el.value !== '') params[f.name] = Number(el.value);
    } else if (el.value !== '') {
      params[f.name] = el.value;
    }
  });

  $('btnSubmit').disabled = true;
  say($('submitMsg'), '');
  try {
    // 先传数据再开卡：传 GB 文件时不该同时在付显卡钱
    for (const [f, file] of pending) {
      if (file.size > CHUNK) {
        say($('submitMsg'), `上传 ${file.name}（${(file.size / 1e6).toFixed(1)} MB）…`);
      }
      params[f.name] = await uploadFile(file, f.name, (ratio, idx, total) => {
        if (file.size > CHUNK) {
          say($('submitMsg'),
            `上传 ${file.name}：${idx}/${total} 片（${(ratio * 100).toFixed(0)}%）`);
        }
      });
    }
    say($('submitMsg'), '');

    const job = await call('POST', '/jobs', {
      method_id: state.current.id, params,
    });
    $('jobCard').classList.remove('hidden');
    $('jobId').textContent = job.id;
    $('artifacts').innerHTML = '';
    log(`已提交 ${state.current.title}（${job.id}）`);
    poll(job.id);
  } catch (e) {
    say($('submitMsg'), `提交失败：${e.message}`, 'err');
    log(`提交失败：${e.message}`);
  } finally {
    $('btnSubmit').disabled = false;
  }
}

async function poll(id) {
  const tick = async () => {
    try {
      const job = await plain('GET', `/jobs/${id}`);
      $('jobBar').style.width = `${job.progress}%`;
      $('jobStage').textContent = `${job.stage} · ${job.progress}%`
        + (job.cost_yuan ? ` · 已用 ¥${job.cost_yuan}` : '');
      if (job.status === 'done' || job.status === 'failed' || job.status === 'canceled') {
        if (job.status === 'done') {
          log(`任务完成，产物 ${job.artifacts.length} 个，脱敏 ${job.scrubbed} 处`, 'ok');
          renderArtifacts(id, job.artifacts);
        } else {
          log(`任务${job.status === 'failed' ? '失败' : '取消'}：${job.message || '无详情'}`, 'err');
        }
        return;
      }
      setTimeout(tick, 1200);
    } catch (e) {
      log(`轮询失败：${e.message}`, 'err');
      setTimeout(tick, 3000);
    }
  };
  tick();
}

async function renderArtifacts(jobId, names) {
  const box = $('artifacts');
  box.innerHTML = '';
  for (const name of names) {
    const link = document.createElement('a');
    link.textContent = `下载 ${name}`;
    link.style.display = 'block';
    link.style.fontSize = '13px';
    link.href = '#';
    link.onclick = async (ev) => {
      ev.preventDefault();
      try {
        const res = await plain('GET',
          `/artifacts/${jobId}/link?name=${encodeURIComponent(name)}`);
        window.open(`http://127.0.0.1:${PORT}${res.url}`, '_blank');
      } catch (e) { log(`获取下载链接失败：${e.message}`, 'err'); }
    };
    box.appendChild(link);
  }
}

/* ---------------------------------------------------------------- 系统 */
async function loadSystem() {
  try {
    const info = await plain('GET', '/system');
    const hw = info.hardware || {};
    $('sys').innerHTML = `
      <div class="mono">显卡：${hw.gpu || '未探测'}</div>
      <div class="mono">显存：${hw.vram_gb || 0} GB · CPU：${hw.cpu_cores || 0} 核 · 内存：${hw.ram_gb || 0} GB</div>
      <div class="mono muted">已授权：${(info.features || []).join('、')}</div>`;
    $('ver').textContent += ` · 后端 ${info.version}`;
  } catch (e) {
    $('sys').textContent = `读取失败：${e.message}`;
  }
}

/* ---------------------------------------------------------------- 绑定 */
$('btnActivate').onclick = activate;
$('btnSubmit').onclick = submit;
$('btnClear').onclick = () => {
  if (state.current) {
    state.current.inputs.forEach((f) => {
      const el = $(`f_${f.name}`);
      if (el) el.value = f.type === 'file' ? '' : (f.default ?? '');
    });
  }
};
$('licKey').addEventListener('keydown', (e) => { if (e.key === 'Enter') activate(); });

window.addEventListener('beforeunload', () => clearTimeout(state.timer));
