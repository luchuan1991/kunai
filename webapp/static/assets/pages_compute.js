/* 算力与选型：把「配 AutoDL → 估需求 → 买哪台」放在一页里。
 *
 * 页面的组织顺序就是用户的实际动作，不是功能清单：
 *   1. 现在什么状态（本机 + 云端凭证）—— 没配的时候也要能看，否则用户不知道缺什么
 *   2. 填 token（只有一条路，不让他选平台选到迷路）
 *   3. 这几类任务会走哪条路（本地 / 云端 / 跑不了，都写清原因）
 *   4. 这份数据该买什么机器（四段结论 + 备选）
 *
 * 两条界面纪律：
 *   - **不承诺做不到的事**：选型是估算，页面上写"估算"，不写"需要";
 *   - **失败要给下一步**：凭证校验不过时显示平台原文 + 一句"处理完点重新自检"。
 */
'use strict';

const CpState = {
  status: null,      // GET /api/compute/status
  advice: null,      // POST /api/compute/advice
  err: '',
  busy: '',
  form: {
    task: 'image_3d', n_cases: 220, n_slices: 180, slice_mb: 0.5,
    image_size: 128, epochs: 60, folds: 5, batch: 2, n_features: 86,
    params_b: 7, tokens: 2000000,
  },
};

const CP_TASKS = [
  ['image_3d', '3D 影像（分割 / 分类）'],
  ['image_2d', '2D 影像（分类）'],
  ['radiomics', '影像组学特征'],
  ['tabular', '表格 / 生存分析'],
  ['llm_lora', '大模型 LoRA 微调'],
];

Pages.compute = async function (view) {
  setTitle('算力与选型', '<a href="#/">科研工作台</a> / 算力与选型', null);
  view.onclick = null;
  view.innerHTML = '<div class="empty">正在读取本机与云端状态…</div>';
  await cpLoadTemplates();          // 模板列表要给「一键跑」用，先拿到再渲染
  cpLoad(view);
};

async function cpApi(path, body) {
  const opt = body ? {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  } : {};
  const r = await fetch(path, opt);
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.detail || ('HTTP ' + r.status));
  return d;
}

async function cpLoad(view) {
  try {
    CpState.status = await cpApi('/api/compute/status');
    CpState.err = '';
  } catch (e) {
    CpState.err = e.message;
  }
  cpRender(view);
}

function cpRender(view) {
  const s = CpState.status;
  if (!s) {
    view.innerHTML = '<div class="card"><h3 style="margin-top:0">算力层未就绪</h3>'
      + '<div class="sub">' + esc(CpState.err || '读取失败') + '</div>'
      + '<div class="hint" style="margin-top:8px">这一页依赖 <code>packages/medcompute</code>。'
      + '若刚移动过仓库目录，重启服务后再试。</div></div>';
    return;
  }
  const hw = s.hardware || {};
  const prov = s.providers || [];
  const okProv = prov.filter((p) => p.healthy);
  const provHtml = prov.length
    ? prov.map((p) => '<div class="row" style="gap:8px;align-items:center">'
      + '<span class="chip ' + (p.healthy ? 'ok' : 'err') + '">'
      + (p.healthy ? '可用' : '不可用') + '</span>'
      + '<b>' + esc(p.label || p.name) + '</b>'
      + '<span class="sub">' + esc(p.message || '') + '</span></div>').join('')
    : '<div class="note warn">还没有配置云平台。跑需要显卡的任务前，先填一个 AutoDL 开发者 Token。</div>';

  const routeRows = (s.route_preview || []).map((r) => {
    const where = r.where === 'local' ? '本地' : r.where === 'cloud' ? ('云端 · ' + r.provider) : '跑不了';
    const cls = r.where === 'local' ? '' : r.where === 'cloud' ? 'ok' : 'err';
    return '<tr><td>' + esc(r.task) + '</td>'
      + '<td><span class="chip ' + cls + '">' + esc(where) + '</span></td>'
      + '<td style="font-size:12.5px">' + esc(r.reason)
      + (r.est_cost_yuan ? '<div class="muted">约 ' + r.est_minutes + ' 分钟 / ¥' + r.est_cost_yuan + '</div>' : '')
      + ((r.warnings || []).filter(Boolean).length
        ? '<div class="muted">⚠ ' + esc(r.warnings.filter(Boolean).join('；')) + '</div>' : '')
      + '</td></tr>';
  }).join('');

  view.innerHTML = ''
    // ---- 1. 状态
    + '<div class="card"><div class="row spread"><h3 style="margin:0">当前算力</h3>'
    + '<button class="btn sm ghost" id="cp-refresh">重新自检</button></div>'
    + '<div class="hint" style="margin-top:6px">' + esc(hw.summary || '') + '</div>'
    + '<div class="sub" style="margin-top:4px">torch ' + esc(hw.torch || '未装')
    + ' · CUDA ' + esc(hw.cuda || '—') + '</div>'
    + '<div style="margin-top:10px">' + provHtml + '</div>'
    + '<div class="note info" style="margin-top:10px">下一步：' + esc(s.next || '') + '</div>'
    + '<div class="row spread" style="margin-top:10px;gap:10px">'
    + '<span class="sub">已经有自己的 AutoDL 实例？把它的 SSH 登记进来，任务可直接在它上面跑，'
    + '不占平台 GPU 额度。</span>'
    + '<a class="btn sm" href="#/gpu">GPU 节点</a></div>'
    + '</div>'

    // ---- 2. 配置
    + '<div class="card"><h3 style="margin-top:0">配置 AutoDL</h3>'
    + '<div class="sub">控制台 → 账号 → 设置 → 开发者 Token。'
    + '需要个人实名或企业认证；Token 直接放在请求头，不加 Bearer。</div>'
    + '<div class="row" style="gap:8px;margin-top:10px;align-items:flex-end">'
    + '<label class="field" style="flex:1;margin:0"><span>开发者 Token</span>'
    + '<input id="cp-token" type="password" placeholder="粘贴 Token（只写入本机 ~/.kunai/compute.json）"></label>'
    + '<button class="btn sm" id="cp-save">保存并自检</button></div>'
    + '<div id="cp-save-out" class="hint" style="margin-top:8px"></div>'
    + '<div class="hint" style="margin-top:6px">配置路径：<code>' + esc(s.config_path || '—') + '</code></div>'
    + '</div>'

    // ---- 3. 路由预演
    + '<div class="card"><h3 style="margin-top:0">这几类任务会走哪条路</h3>'
    + '<div class="sub">判据是显存、本机耗时、是否含 PHI，不是任务听起来重不重。</div>'
    + '<div class="tbl" style="margin-top:8px"><table><thead><tr><th>任务</th><th>走向</th>'
    + '<th>原因</th></tr></thead><tbody>' + routeRows + '</tbody></table></div></div>'

    // ---- 4. 选型
    + cpAdviceFormHtml()
    + '<div id="cp-advice"></div>'

    // ---- 5. 一键跑
    + cpJobHtml();

  {
    const rf = $('#cp-refresh');
    if (rf) rf.onclick = () => cpLoad(view);
    const save = $('#cp-save');
    if (save) save.onclick = () => cpSave();
    cpBindForm();
    if (CpState.advice) cpRenderAdvice();
    const jt = $('#cp-jtpl');
    if (jt) jt.onchange = () => { CpJobState.tpl = jt.value; cpRender($('#view')); };
    const jr = $('#cp-jrun');
    if (jr) jr.onclick = () => cpJobRun();
    if (CpJobState.job) cpRenderJob();
  }
}

function cpAdviceFormHtml() {
  const f = CpState.form;
  const tasks = CP_TASKS.map(([k, cn]) => '<option value="' + k + '"'
    + (f.task === k ? ' selected' : '') + '>' + esc(cn) + '</option>').join('');
  const isImg = f.task === 'image_2d' || f.task === 'image_3d';
  const isLlm = f.task === 'llm_lora';
  const num = (id, label, v, step) => '<label class="field"><span>' + label + '</span>'
    + '<input id="' + id + '" type="number" step="' + (step || 1) + '" value="' + v + '"></label>';
  return '<div class="card"><h3 style="margin-top:0">这份数据该买什么机器</h3>'
    + '<div class="sub">填数据摘要，系统给出显存/内存/存储估算与镜像依赖组合。'
    + '所有数字是估算，页面下方会列出假设。</div>'
    + '<div class="grid2" style="margin-top:10px">'
    + '<label class="field"><span>任务类型</span><select id="cp-task">' + tasks + '</select></label>'
    + num('cp-cases', '病例 / 样本数', f.n_cases)
    + (isImg ? num('cp-slices', '每例层数（3D）或张数（2D）', f.n_slices)
      + num('cp-size', isLlm ? '' : 'patch / 图像边长', isLlm ? 0 : f.image_size)
      + num('cp-slicemb', '单层大小（MB）', f.slice_mb, 0.1) : '')
    + (isLlm ? num('cp-params', '模型参数量（B）', f.params_b, 0.5)
      + num('cp-tokens', '微调语料 token 数', f.tokens, 100000) : '')
    + num('cp-epochs', '训练轮数', f.epochs)
    + num('cp-folds', '交叉验证折数', f.folds)
    + (isImg ? num('cp-batch', 'batch（0=按经验值）', f.batch) : '')
    + (!isImg && !isLlm ? num('cp-feats', '特征 / 列数', f.n_features) : '')
    + '</div>'
    + '<div class="row" style="gap:8px;margin-top:10px">'
    + '<button class="btn sm" id="cp-run-advice">估算并给建议</button>'
    + '<span class="hint" id="cp-advice-msg"></span></div></div>';
}

function cpBindForm() {
  const map = {
    'cp-cases': 'n_cases', 'cp-slices': 'n_slices', 'cp-size': 'image_size',
    'cp-slicemb': 'slice_mb', 'cp-epochs': 'epochs', 'cp-folds': 'folds',
    'cp-batch': 'batch', 'cp-feats': 'n_features', 'cp-params': 'params_b',
    'cp-tokens': 'tokens',
  };
  Object.keys(map).forEach((id) => {
    const el = $('#' + id);
    if (el) el.onchange = () => { CpState.form[map[id]] = Number(el.value) || 0; };
  });
  const t = $('#cp-task');
  if (t) {
    t.onchange = () => { CpState.form.task = t.value; cpRender($('#view')); };
  }
  const run = $('#cp-run-advice');
  if (run) run.onclick = () => cpRunAdvice();
}

async function cpSave() {
  const el = $('#cp-token');
  const out = $('#cp-save-out');
  if (!el || !el.value.trim()) { if (out) out.textContent = '先粘贴 Token'; return; }
  if (out) out.textContent = '保存并回连校验中…（会真的查一次余额）';
  try {
    const d = await cpApi('/api/compute/setup', {
      provider: 'autodl', creds: { token: el.value.trim() },
    });
    const h = d.health || {};
    if (out) {
      out.innerHTML = (h.healthy
        ? '<span style="color:var(--ok)">✓ ' + esc(h.message) + '</span>'
        : '<span style="color:var(--err)">✗ ' + esc(h.message) + '</span>')
        + '<div class="muted" style="margin-top:4px">' + esc(d.note) + '</div>';
    }
    el.value = '';
    // 配置变了就重取自检：否则页面上还是"未配置"，用户会以为没存上
    setTimeout(() => cpLoad($('#view')), 600);
  } catch (e) {
    if (out) out.textContent = '保存失败：' + e.message;
  }
}

async function cpRunAdvice() {
  const msg = $('#cp-advice-msg');
  if (msg) msg.textContent = '估算中…';
  const body = {};
  Object.keys(CpState.form).forEach((k) => {
    const v = CpState.form[k];
    if (v !== '' && v !== null && v !== undefined) body[k] = v;
  });
  try {
    CpState.advice = await cpApi('/api/compute/advice', body);
    if (msg) msg.textContent = '';
    cpRenderAdvice();
  } catch (e) {
    if (msg) msg.textContent = '估算失败：' + e.message;
  }
}

function cpRenderAdvice() {
  const host = $('#cp-advice');
  const d = CpState.advice;
  if (!host || !d) return;
  const dm = d.demand || {};
  const rec = d.recommendation;
  const env = d.environment || {};

  const sections = (d.sections || []).map((s) =>
    '<div class="cp-sec"><b>' + esc(s.title) + '</b>'
    + '<div class="sub" style="margin-top:4px">' + esc(s.body) + '</div></div>').join('');

  const alts = (d.alternatives || []).map((a) =>
    '<div class="cp-alt"><span class="chip">' + esc(a.verdict) + '</span> '
    + '<b>' + esc(a.name) + '</b>'
    + (a.price ? ' <span class="muted">¥' + a.price + '/时</span>' : '')
    + '<div class="hint">' + esc(a.tradeoff) + '</div></div>').join('');

  const assumes = (d.assumptions || []).map((a) => '<li>' + esc(a) + '</li>').join('');
  const deps = (env.deps || []).map((x) => '<code>' + esc(x) + '</code>').join(' ');
  const pip = 'pip install ' + (env.deps || []).join(' ');

  host.innerHTML = ''
    + '<div class="card"><div class="row spread"><h3 style="margin:0">建议</h3>'
    + '<span class="chip ' + (rec ? 'ok' : '') + '">' + esc(rec ? rec.name : '不开卡') + '</span></div>'
    + '<div class="grid3" style="margin-top:10px">'
    + cpMetric('显存需求', dm.vram_gb + ' G', '留余量后 ' + dm.vram_with_headroom_gb + ' G')
    + cpMetric('内存', dm.ram_gb + ' G', '解码 + 数据副本')
    + cpMetric('存储', dm.storage_gb + ' G', '原始约 ' + dm.raw_storage_gb + ' G')
    + cpMetric('预计机时', dm.est_hours + ' h', '含 1.5× 环境开销')
    + cpMetric('预计费用', '¥' + dm.est_cost_yuan, '目录价，未计折扣')
    + cpMetric('显存依据', '', dm.vram_basis || '')
    + '</div>'
    + sections
    + '<div style="margin-top:12px"><b style="font-size:12.5px">备选方案</b>' + alts + '</div>'
    + '<div style="margin-top:12px"><b style="font-size:12.5px">环境（照抄即可）</b>'
    + '<div class="hint" style="margin-top:4px">镜像：' + esc(env.image)
    + ' · Python ' + esc(env.python || '') + '</div>'
    + '<div class="codeblock" style="margin-top:6px">' + esc(pip) + '</div>'
    + '<div class="hint" style="margin-top:4px">' + esc(env.why || '') + '</div>'
    + '<div class="hint">' + esc(env.note || '') + '</div></div>'
    + '<div style="margin-top:12px"><b style="font-size:12.5px">估算假设</b>'
    + '<ul class="cp-as">' + assumes + '</ul></div>'
    + '<div class="note warn" style="margin-top:10px">' + esc(d.disclaimer || '') + '</div>'
    + '</div>';
}

function cpMetric(label, value, sub) {
  return '<div class="cp-metric"><span>' + esc(label) + '</span>'
    + (value ? '<b>' + esc(String(value)) + '</b>' : '')
    + (sub ? '<i>' + esc(sub) + '</i>' : '') + '</div>';
}

/* ---------------------------------------------------------------- 一键跑
 * 用户不该看到「脚本」这个词：选模板 → 选数据 → 点运行。
 * 三个模板的差别只暴露成一个「参数」区（目标列 / 采样维度 / 基座模型）。
 *
 * 两处刻意的设计：
 *   - 提交前先 `dry_run` 不另设按钮，而是**直接真跑**：dry_run 的用途是报预算，
 *     放在选型卡里已经覆盖；任务卡上再放一个"只算不算"会让人不敢点运行。
 *   - 余额不足这类前置失败由后端在提交时直接拒（400），前端照原样显示——
 *     让它变成"提交成功但立刻失败"，用户会以为是训练崩了。
 */
const CpJobState = { templates: [], tpl: 'tabular_ml', job: null, timer: 0, msg: '', fileId: '', fileName: '' };

async function cpLoadTemplates() {
  try {
    const d = await cpApi('/api/compute/templates');
    CpJobState.templates = d.templates || [];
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
  const verify = t.verified
    ? '<span class="chip ' + (cls[t.verified] || '') + '">'
      + (t.verified === 'local' ? '本机已跑通' : '仅语法校验') + '</span>' : '';
  const paramInputs = cpJobParams(t);
  return '<div class="card" id="cp-job-card"><div class="row spread"><h3 style="margin:0">一键跑</h3>'
    + verify + '</div>'
    + '<div class="sub">选模板和数据就能跑。模板自带脚本与依赖，不用写代码。</div>'
    + '<div class="grid2" style="margin-top:10px">'
    + '<label class="field"><span>任务模板</span><select id="cp-jtpl">' + tpls + '</select></label>'
    + '<label class="field"><span>数据文件（CSV / NPZ / JSONL）</span>'
    + '<input id="cp-jfile" type="file" accept=".csv,.npz,.jsonl,.json"></label>'
    + paramInputs + '</div>'
    + (t.needs ? '<div class="hint" style="margin-top:6px">需要：' + esc(t.needs.join('；')) + '</div>' : '')
    + '<div class="row" style="gap:8px;margin-top:10px">'
    + '<button class="btn sm" id="cp-jrun">运行</button>'
    + '<span class="hint" id="cp-jmsg">' + esc(CpJobState.msg) + '</span></div>'
    + '<div id="cp-jout"></div></div>';
}

function cpJobParams(t) {
  const k = CpJobState.tpl;
  if (k === 'tabular_ml') {
    return '<label class="field"><span>目标列（0/1）</span>'
      + '<input id="cp-jp-target" value="event" placeholder="event"></label>'
      + '<label class="field"><span>折数</span><input id="cp-jp-folds" type="number" value="5"></label>';
  }
  if (k === 'image_classification') {
    return '<label class="field"><span>维度</span><select id="cp-jp-mode">'
      + '<option value="2d">2D</option><option value="3d">3D</option></select></label>'
      + '<label class="field"><span>轮数</span><input id="cp-jp-epochs" type="number" value="2"></label>';
  }
  if (k === 'llm_lora') {
    return '<label class="field"><span>基座模型</span>'
      + '<input id="cp-jp-model" value="Qwen/Qwen2.5-0.5B"></label>'
      + '<label class="field"><span>轮数</span><input id="cp-jp-epochs" type="number" value="1"></label>';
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
  } else if (CpJobState.tpl === 'llm_lora') {
    v.model_name = g('cp-jp-model') || 'Qwen/Qwen2.5-0.5B';
    v.epochs = Number(g('cp-jp-epochs')) || 1;
  }
  return v;
}

async function cpJobRun() {
  const f = $('#cp-jfile');
  const setMsg = (t) => { CpJobState.msg = t; const m = $('#cp-jmsg'); if (m) m.textContent = t; };
  try {
    // 两条入口：选了新文件就先上传；已经有 file_id（工作台里传过、或上次提交留下的）直接用。
    // 后者不只是省一次上传——工作台的画像/统计都挂在同一个 file_id 上，
    // 换一条链路重传会让"这份数据算过什么"对不上。
    let fid = CpJobState.fileId;
    if (f && f.files && f.files[0]) {
      setMsg('上传数据…');
      const fd = new FormData();
      fd.append('file', f.files[0]);
      const up = await fetch('/api/workbench/upload', { method: 'POST', body: fd }).then((r) => r.json());
      if (!up.file_id) throw new Error(up.detail || '上传失败');
      fid = up.file_id;
      CpJobState.fileId = fid;
      CpJobState.fileName = (f.files[0] && f.files[0].name) || '';
    }
    if (!fid) { setMsg('先选一个数据文件'); return; }
    setMsg('提交任务…');
    const r = await fetch('/api/compute/jobs', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ template: CpJobState.tpl, file_id: fid,
        params: cpJobParamsValue() }),
    });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || ('HTTP ' + r.status));
    CpJobState.job = d.job;
    setMsg('已提交：' + d.job.template_label);
    cpPoll();
  } catch (e) {
    setMsg('提交失败：' + e.message);
  }
}

function cpPoll() {
  clearTimeout(CpJobState.timer);
  const id = CpJobState.job && CpJobState.job.id;
  if (!id) return;
  const tick = async () => {
    try {
      const d = await cpApi('/api/compute/jobs/' + encodeURIComponent(id));
      CpJobState.job = d.job;
      cpRenderJob();
      if (['queued', 'running'].includes(d.job.status)) {
        CpJobState.timer = setTimeout(tick, 2500);
      } else {
        const m = $('#cp-jmsg');
        if (m) m.textContent = d.job.status === 'done' ? '完成' : '失败';
      }
    } catch (e) {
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

  // 事件在整页渲染时会被清掉，这里补绑（切模板后也一样）
  const tsel = $('#cp-jtpl');
  if (tsel) tsel.onchange = () => { CpJobState.tpl = tsel.value; cpRender($('#view')); };
  const run = $('#cp-jrun');
  if (run) run.onclick = () => cpJobRun();
}
