/* 基础层：请求、格式化、提示、路由工具。不依赖任何第三方库。 */
'use strict';

const App = {
  env: null,
  catalog: null,      // {lines:[], caps:[]}
  gaps: null,         // gap catalog
  jobs: [],
  route: null,
};

const $ = (sel, root) => (root || document).querySelector(sel);
const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));

function esc(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

async function api(path, opts) {
  const res = await fetch(path, Object.assign({ headers: { 'Content-Type': 'application/json' } }, opts));
  let data = null;
  try { data = await res.json(); } catch (e) { data = { ok: false, error: '返回不是 JSON' }; }
  if (!res.ok || data.ok === false) {
    // 402 + X-Kunai-Purchase：非会员/积分不足调用平台大模型，直接弹购买页
    if (typeof window.kunaiPaywall === 'function') window.kunaiPaywall(res, data && data.detail);
    const showDetail = /^\/api\/(research|tools)\//.test(String(path))
      || path === '/api/agent/tasks/roi-check' || path === '/api/agent/tasks';
    const detail = showDetail && typeof data?.detail === 'string' && res.status !== 401
      ? data.detail : '';
    throw new Error(data?.error || detail || res.status + ' ' + res.statusText);
  }
  return data;
}

// 示例只填表，分析仍由页面原有的校验和提交逻辑执行。
function analysisExample(prefix, tool, fill, snapshot = false) {
  const back = document.getElementById(prefix + '-back');
  const bar = document.createElement('div');
  bar.className = 'row';
  bar.style.cssText = 'gap:10px;flex-wrap:wrap;margin-top:12px';
  bar.innerHTML = '<button type="button" class="btn sm ghost" id="' + prefix + '-demo">载入本地示例</button>'
    + '<span class="sub" role="status"></span>'
    + (snapshot ? '<label class="sub" hidden><input type="checkbox"> 使用本地快照</label>' : '');
  back.closest('.card').appendChild(bar);
  const button = bar.querySelector('button');
  const status = bar.querySelector('span');
  const local = bar.querySelector('input');
  const clear = () => {
    if (local?.checked) status.textContent = '输入已更改，运行时将在线查询';
    document.getElementById(prefix + '-result')?.replaceChildren();
    if (local) {
      local.checked = false;
      local.parentElement.hidden = true;
    }
  };
  button.onclick = async () => {
    const run = document.getElementById(prefix + '-go');
    if (run?.disabled && run.textContent.includes('…')) return;
    button.disabled = true;
    try {
      const data = await api('/api/tools/analysis-example/' + tool);
      if (!bar.isConnected) return;
      await fill(data);
      document.getElementById(prefix + '-result')?.replaceChildren();
      status.textContent = data.source;
      if (local) {
        local.checked = true;
        local.parentElement.hidden = false;
        local.onchange = () => {
          status.textContent = local.checked ? data.source : '运行时将在线查询';
          document.getElementById(prefix + '-result')?.replaceChildren();
        };
      }
    } catch (e) {
      status.textContent = e.message;
    } finally {
      button.disabled = false;
    }
  };
  return { clear, isLocal: () => !!local?.checked };
}

function setAnalysisInput(id, value) {
  const input = document.getElementById(id);
  input.value = value;
  input.dispatchEvent(new Event('input', { bubbles: true }));
}

// Share only concurrent reads, never retain account-specific data after a response.
let toolsCatalogRequest;
function fetchToolsCatalog() {
  if (!toolsCatalogRequest) {
    toolsCatalogRequest = api('/api/tools/catalog').finally(() => { toolsCatalogRequest = null; });
  }
  return toolsCatalogRequest;
}

function toast(msg, isErr) {
  const el = $('#toast');
  el.textContent = msg;
  el.className = 'toast show' + (isErr ? ' err' : '');
  clearTimeout(toast._t);
  toast._t = setTimeout(() => { el.className = 'toast'; }, 3200);
}

function fmtNum(v) {
  if (typeof v === 'number' && Number.isFinite(v)) {
    if (Number.isInteger(v)) return String(v);
    if (Math.abs(v) >= 100) return v.toFixed(1);
    if (Math.abs(v) >= 1) return v.toFixed(3);
    return v.toFixed(4);
  }
  return String(v == null ? '—' : v);
}

function fmtDur(sec) {
  if (sec == null) return '';
  if (sec < 60) return sec.toFixed(1) + 's';
  const m = Math.floor(sec / 60), s = Math.round(sec % 60);
  return m + 'm ' + String(s).padStart(2, '0') + 's';
}

function fmtTime(ts) {
  if (!ts) return '—';
  return new Date(ts * 1000).toLocaleString('zh-CN');
}

function statusBadge(st) {
  const map = {
    running: ['run', '运行中'], succeeded: ['ok', '已完成'], failed: ['err', '失败'],
    stopped: ['', '已停止'], finishing: ['run', '收尾中'], unknown: ['warn', '状态未知'],
  };
  const [cls, text] = map[st] || ['', '未运行'];
  return '<span class="badge ' + cls + '">' + text + '</span>';
}

function showModal(src, name) {
  $('#modal-img').src = src;
  $('#modal-title').textContent = name || '图表';
  $('#modal-dl').href = src + '&download=1';
  $('#modal-dl').setAttribute('download', name || 'figure.png');
  $('#modal').classList.add('show');
}

function wireModal() {
  $('#modal-close').addEventListener('click', () => $('#modal').classList.remove('show'));
  $('#modal').addEventListener('click', (e) => {
    if (e.target.id === 'modal') $('#modal').classList.remove('show');
  });
  document.addEventListener('click', (e) => {
    const z = e.target.closest('[data-zoom]');
    if (z) { e.preventDefault(); showModal(z.dataset.zoom, z.dataset.name); }
  });
}

/* 参数表单：schema 统一后，caps 与 gaps 共用同一套渲染 */
function renderField(p, dataCols) {
  const id = 'f-' + p.name;
  // 提示改成"标签后的问号 + 悬停"，而不是字段下方一行灰字：
  // 参数一多，每行都挂一段说明会把表单拉得很长，反而找不到要填的那一项
  const help = p.help ? String(p.help) : '';
  const mark = help
    ? '<span class="qh" title="' + esc(help) + '" aria-label="' + esc(help) + '">?</span>'
    : '';
  const hint = '';
  const label = '<label for="' + id + '">' + esc(p.label || p.name) + mark + '</label>';
  const cls = 'field' + (p.required ? ' req' : '');

  if (p.type === 'bool') {
    return '<div class="' + cls + ' switch"><input type="checkbox" id="' + id + '"'
      + (p.default ? ' checked' : '') + '><label for="' + id + '" style="margin:0">'
      + esc(p.label || p.name) + mark + '</label>' + hint + '</div>';
  }
  if (p.type === 'select') {
    // choice_labels 给英文 key 配中文说明（如 profile → 变量概览）：值仍是 key，
    // 只是让人看得懂该选哪一项
    const labs = p.choice_labels || {};
    const opts = (p.choices || []).map((c) =>
      '<option value="' + esc(c) + '"' + (String(c) === String(p.default) ? ' selected' : '') + '>'
      + esc(labs[c] || c) + '</option>').join('');
    return '<div class="' + cls + '">' + label + '<select id="' + id + '">' + opts + '</select>'
      + hint + '</div>';
  }
  if (p.type === 'column') {
    const cols = dataCols || [];
    const opts = ['<option value="">（选择列）</option>'].concat(
      cols.map((c) => '<option value="' + esc(c) + '"'
        + (String(c) === String(p.default) ? ' selected' : '') + '>' + esc(c) + '</option>')).join('');
    return '<div class="' + cls + '">' + label + '<select id="' + id + '">' + opts + '</select>'
      + hint + '</div>';
  }
  if (p.type === 'columns') {
    const cols = dataCols || [];
    const boxes = cols.map((c) => '<label><input type="checkbox" value="' + esc(c) + '"> '
      + esc(c) + '</label>').join('') || '<div class="sub">先选择数据文件</div>';
    return '<div class="' + cls + '" style="grid-column:span 2">' + label
      + '<div class="columns-picker" id="' + id + '">' + boxes + '</div>' + hint + '</div>';
  }
  if (p.type === 'data') {
    // 后端给了示例路径就用它：写死"服务器路径或选择示例数据"时，
    // 用户根本不知道该填什么格式（train.csv 还是绝对路径？）
    const dph = p.placeholder || '服务器路径或选择示例数据';
    return '<div class="' + cls + '">' + label
      + '<input type="text" id="' + id + '" placeholder="' + esc(dph) + '" value="'
      + esc(p.default || '') + '">' + hint + '</div>';
  }
  if (p.type === 'text' && (p.name === 'param_grid' || /json/i.test(p.name))) {
    return '<div class="' + cls + '" style="grid-column:span 2">' + label
      + '<textarea id="' + id + '" placeholder="JSON，例如 {&quot;model&quot;:[&quot;logit_np&quot;,&quot;logistic&quot;]}">'
      + esc(typeof p.default === 'string' ? p.default : JSON.stringify(p.default || {})) + '</textarea>'
      + hint + '</div>';
  }
  const step = p.step || (p.type === 'float' ? 'any' : '1');
  const type = (p.type === 'int' || p.type === 'float') ? 'number' : 'text';
  const ph = p.placeholder ? ' placeholder="' + esc(p.placeholder) + '"' : '';
  return '<div class="' + cls + '">' + label + '<input type="' + type + '" id="' + id + '" step="'
    + step + '"' + ph + ' value="' + esc(p.default == null ? '' : p.default) + '">' + hint + '</div>';
}

function collectFields(params, root) {
  const out = {};
  params.forEach((p) => {
    const el = document.getElementById('f-' + p.name);
    if (!el) return;
    if (p.type === 'bool') out[p.name] = el.checked;
    else if (p.type === 'columns') {
      out[p.name] = $$('input:checked', el).map((x) => x.value);
    } else if (p.type === 'int') out[p.name] = el.value === '' ? null : parseInt(el.value, 10);
    else if (p.type === 'float') out[p.name] = el.value === '' ? null : parseFloat(el.value);
    else out[p.name] = el.value;
    if (out[p.name] === null || out[p.name] === '' ||
        (Array.isArray(out[p.name]) && out[p.name].length === 0)) delete out[p.name];
  });
  return out;
}


/* 全局兜底：页面切走后，旧请求的回调可能仍在访问已被移除的 DOM 节点。
 * 这类异常只影响那一条回调，不该让整站脚本停摆——记一条警告，其余照常。
 * （根因在各页面的判空，这里只是最后一道保险，不当遮羞布用。）
 */
window.addEventListener('unhandledrejection', (e) => {
  const msg = (e.reason && e.reason.message) || '';
  if (/null|undefined/.test(msg)) {
    console.warn('[kunai] 忽略一次页面切换后的迟到回调：', msg);
    e.preventDefault();
  }
});
