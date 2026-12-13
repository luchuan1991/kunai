/* 机器学习：数据准备 → 参数配置 → 模型训练 → 结果输出 + 进阶分析。
 *
 * 为什么做成向导而不是一张大表单
 * ----------------------------
 * 建模有顺序依赖：结局列决定事件数，事件数决定最多能放几个特征（EPV），
 * 特征个数决定模型是否可行。全平铺成一张表单，医生会先填模型再发现数据不匹配。
 * 这里把四步拆开，每步只问当前必须先定的事，并在第 2 步直接给 EPV 提示。
 *
 * 与数据作图页的关系：共用上传接口与任务轮询，但状态独立 —— 作图是"一张图出图"，
 * 建模是"一个队列多产物"，混在一个状态对象里会互相覆盖。
 */
'use strict';

const MLState = {
  inited: false,
  ref: null, name: '', cols: [], rows: 0,
  outcome: '', features: [], categorical: [],
  model: 'logit_np', testSize: 0.3, cv: 5, missing: 'median', seed: 1234,
  positive: '', maxFeatures: 10,
  step: 1,
  jobId: null, result: null, polling: null,
  advJob: null, advPolling: null,
};

const ML_MODELS = [
  ['logit_np', 'Logistic（零依赖基线）', '不需 sklearn，最稳'],
  ['logistic', 'Logistic（sklearn）', '带正则，样本少时更稳'],
  ['rf', '随机森林', '非线性 + 交互，需 sklearn'],
  ['gbdt', '梯度提升', '表格数据通常最强，需 sklearn'],
  ['et', '极端随机树', '方差小，需 sklearn'],
  ['svm', 'SVM（RBF）', '中小样本，需标准化（已内置）'],
  ['knn', 'K 近邻', '仅作对照，可解释性差'],
];

function mlEscape(v) { return esc(v); }

/* 对比用的模型清单：主力模型排第一（混淆矩阵、校准、SHAP 用它展示），其余作对照。 */
function mlModelList() {
  const base = [MLState.model, 'logistic', 'rf', 'et', 'svm', 'gbdt'];
  const seen = {};
  return base.filter((m) => (seen[m] ? false : (seen[m] = true)));
}


Pages.ml = function (view, step) {
  setTitle('机器学习', '<a href="#/">概览</a> / <a href="#/figures">数据作图</a> / 机器学习', 'wizard');
  view.onclick = null;
  if (step) MLState.step = Math.min(4, Math.max(1, parseInt(step, 10) || 1));
  // 直接访问 #/ml/3 且还没有数据时退回第一步：否则会显示"结局：；特征 0 个"，
  // 看着像坏了，其实只是没有前置状态。
  if (!MLState.ref && MLState.step > 1) MLState.step = 1;

  view.innerHTML = ''
    + '<div class="mlwrap">'
    + '  <aside class="mlsteps" id="ml-steps"></aside>'
    + '  <div class="mlmain" id="ml-main"></div>'
    + '  <aside class="mlside" id="ml-side"></aside>'
    + '</div>';

  renderSteps();
  renderMain();
  renderSide();

  if (!MLState.inited) {
    MLState.inited = true;
    loadDemoIntoMl();
  }
};

function renderSteps() {
  const steps = [
    ['数据准备', '选结局与特征，先看事件数'],
    ['参数配置', '模型、划分、缺失处理'],
    ['模型训练', '一次跑完筛选 + 训练'],
    ['结果输出', '指标、ROC 与进阶分析'],
  ];
  $('#ml-steps').innerHTML = '<div class="mlsteps-t">机器学习</div>'
    + steps.map((s, i) => {
      const n = i + 1;
      const done = n < MLState.step;
      return '<button class="mlstep' + (n === MLState.step ? ' on' : '') + (done ? ' done' : '')
        + '" data-step="' + n + '">'
        + '<i>' + (done ? '✓' : n) + '</i><b>' + s[0] + '</b><span>' + s[1] + '</span></button>';
    }).join('')
    + (MLState.result ? '<a class="btn sm" style="margin-top:10px" href="#/jobs">运行记录</a>' : '');
  $$('#ml-steps [data-step]').forEach((b) => {
    b.onclick = () => { MLState.step = parseInt(b.dataset.step, 10); renderSteps(); renderMain(); };
  });
}

function mlDataInfo() {
  return MLState.ref
    ? MLState.name + ' · ' + MLState.rows + ' 行 × ' + MLState.cols.length + ' 列'
    : '尚未选择数据';
}

function renderMain() {
  const host = $('#ml-main');
  if (!host) return;
  if (MLState.step === 1) { host.innerHTML = mlStepData(); bindMlData(); return; }
  if (MLState.step === 2) { host.innerHTML = mlStepConfig(); bindMlConfig(); return; }
  if (MLState.step === 3) { host.innerHTML = mlStepTrain(); bindMlTrain(); return; }
  host.innerHTML = mlStepResult();
  bindMlResult();
}

function renderSide() {
  const side = $('#ml-side');
  if (!side) return;
  const events = mlEventCount();
  const nf = MLState.features.length;
  const epv = nf ? (events / nf) : null;
  side.innerHTML = ''
    + '<div class="card tight"><b>这一步在做什么</b>'
    + '<div class="sub" id="ml-tip" style="margin-top:6px">' + esc(mlTipText()) + '</div></div>'
    + '<div class="card tight"><b>样本量够不够</b>'
    + '<div class="kv" style="margin-top:8px">'
    + '<div class="k">事件数</div><div class="mono">' + (events == null ? '—' : events) + '</div>'
    + '<div class="k">已选特征</div><div class="mono">' + nf + '</div>'
    + '<div class="k">EPV</div><div class="mono">' + (epv == null ? '—' : epv.toFixed(1)) + '</div>'
    + '</div>'
    + (epv != null && epv < 10
      ? '<div class="note warn" style="margin-top:8px">EPV < 10（每个特征只有不到 10 个事件）。'
        + '此时模型极易过拟合，建议减特征、用 Lasso 筛选，或改用 <b>logit_np</b> 基线。</div>'
      : '<div class="hint" style="margin-top:8px">EPV ≥ 10 是经验下限；预测模型 TRIPOD 报告里应写明。</div>')
    + '</div>'
    + '<div class="card tight"><b>不做的事</b>'
    + '<div class="hint" style="margin-top:6px">平台不替你决定纳入排除标准、不自动补外部验证集、'
    + '不会把训练集 AUC 当结果报。这几件事必须由研究者写进方法学。</div></div>';
}

function mlTipText() {
  if (MLState.step === 1) return '先选结局（必须是二分类 0/1 或 是/否），再选候选特征。连续变量和分类变量可以混选，分类变量会自动做编码。';
  if (MLState.step === 2) return '参数只影响训练过程。测试集比例 0.3 是常见默认；样本量小于 200 时建议 0.25 并配合交叉验证。';
  if (MLState.step === 3) return '点开始后先做特征筛选（可选），再训练并评价。整个过程在子进程里跑，页面可以离开再回来。';
  return '结果分两层：主模型指标（AUC/Brier/校准）与进阶分析（模型对比、单变量 ROC、变量重要性）。';
}

function mlEventCount() {
  if (!MLState.outcome || !MLState.rows) return null;
  const v = MLState._outcomeCounts;
  return v && typeof v.pos === 'number' ? v.pos : null;
}

/* ---------------- 第 1 步：数据 ---------------- */
function mlStepData() {
  const opts = MLState.cols.map((c) => '<option value="' + esc(c) + '"'
    + (c === MLState.outcome ? ' selected' : '') + '>' + esc(c) + '</option>').join('');
  const featBoxes = MLState.cols.filter((c) => c !== MLState.outcome).map((c) =>
    '<label><input type="checkbox" value="' + esc(c) + '"'
    + (MLState.features.includes(c) ? ' checked' : '') + '> ' + esc(c) + '</label>').join('');
  return ''
    + '<div class="card"><div class="row spread"><h2 style="margin:0">① 数据准备</h2>'
    + '<span class="chip">' + esc(mlDataInfo()) + '</span></div>'
    + '<div class="row" style="gap:8px;margin-top:12px">'
    + '<label class="btn sm primary" style="margin:0">上传 CSV / Excel'
    + '<input type="file" id="ml-file" accept=".csv,.xlsx,.xls" hidden></label>'
    + '<select id="ml-demo" class="grow"><option value="">用示例数据（clinic.csv）…</option></select>'
    + '</div>'
    + '<div class="hint" id="ml-datainfo">' + esc(mlDataInfo()) + '</div>'
    + '</div>'
    + '<div class="card"><h2>结局与特征</h2>'
    + '<div class="grid2">'
    + '<div class="wfield"><label>结局列（二分类）<em>必填</em></label>'
    + '<select id="ml-outcome"><option value="">（选择）</option>' + opts + '</select>'
    + '<div class="hint">0/1、是/否、阳性/阴性都可自动识别</div></div>'
    + '<div class="wfield"><label>随机种子</label>'
    + '<input type="number" id="ml-seed" value="' + MLState.seed + '">'
    + '<div class="hint">同一种子可复现同一划分</div></div>'
    + '</div>'
    + '<div class="wfield"><label>候选特征（可多选）</label>'
    + '<div class="columns-picker" id="ml-features">' + (featBoxes || '<div class="sub">先选择数据</div>') + '</div>'
    + '<div class="hint">不要选 ID、随访时间、以及任何由结局推导出来的变量（泄漏）</div></div>'
    + '<div class="row" style="margin-top:12px">'
    + '<button class="btn primary" id="ml-to2">下一步：参数 →</button>'
    + '<span class="sub" id="ml-outcome-hint"></span></div>'
    + '</div>';
}

function bindMlData() {
  const file = $('#ml-file');
  if (file) {
    file.onchange = async () => {
      const f = file.files && file.files[0];
      if (!f) return;
      const info = $('#ml-datainfo');
      info.textContent = '上传中…';
      try {
        const r = await mlUpload(f);
        setMlData(r.file_id, r.filename, r.columns, r.rows);
        renderMain(); renderSide();
        toast('已上传：' + r.filename);
      } catch (e) {
        info.textContent = '上传失败：' + e.message;
      }
    };
  }
  const demo = $('#ml-demo');
  if (demo) {
    demo.onchange = () => {
      if (!demo.value) return;
      const parts = demo.value.split('|');
      setMlData(parts[0], parts[1], JSON.parse(parts[2] || '[]'), parseInt(parts[3] || '0', 10));
      renderMain(); renderSide();
    };
  }
  const oc = $('#ml-outcome');
  if (oc) {
    oc.onchange = () => {
      MLState.outcome = oc.value;
      MLState.features = MLState.features.filter((f) => f !== oc.value);
      updateOutcomeHint();
    };
  }
  const feats = $('#ml-features');
  if (feats) {
    feats.onchange = () => {
      MLState.features = $$('input:checked', feats).map((x) => x.value);
      renderSide();
    };
  }
  const seed = $('#ml-seed');
  if (seed) seed.onchange = () => { MLState.seed = parseInt(seed.value, 10) || 42; };
  const next = $('#ml-to2');
  if (next) {
    next.onclick = () => {
      if (!MLState.ref) { toast('先选择数据', true); return; }
      if (!MLState.outcome) { toast('先选结局列', true); return; }
      if (!MLState.features.length) { toast('至少选一个特征', true); return; }
      MLState.step = 2;
      renderSteps(); renderMain(); renderSide();
    };
  }
  updateOutcomeHint();
}

function updateOutcomeHint() {
  const el = $('#ml-outcome-hint');
  if (!el) return;
  if (!MLState.outcome) { el.textContent = ''; return; }
  const c = MLState._outcomeCounts;
  if (!c) { el.textContent = ''; return; }
  el.textContent = '事件 ' + c.pos + ' 例 / 非事件 ' + c.neg + ' 例；'
    + (c.pos < 30 ? '阳性事件偏少，模型结果需谨慎解读。' : '比例可用于建模。');
}

function setMlData(ref, name, cols, rows) {
  MLState.ref = ref;
  MLState.name = name || '';
  MLState.cols = cols || [];
  MLState.rows = rows || 0;
  MLState.outcome = '';
  MLState.features = [];
  MLState.categorical = [];
  MLState._outcomeCounts = null;
  MLState.result = null;
  mlLoadOutcomeCounts();
}

async function mlUpload(file) {
  const fd = new FormData();
  fd.append('file', file);
  const res = await fetch('/api/caps/upload', { method: 'POST', body: fd });
  const data = await res.json().catch(() => ({ ok: false, error: '返回不是 JSON' }));
  if (!res.ok || data.ok === false) throw new Error(data.error || res.statusText);
  return data;
}

/* 事件数：上传接口只回前 5 行预览，数不了结局分布，所以单独读一次列值。
 * 用一个轻量的「按列取值」端点比把整表塞进前端更省内存。 */
async function mlLoadOutcomeCounts() {
  // 这里不额外加端点：结局分布等用户选完结局列、真跑训练时由后端给出。
  // 前端只用行数做粗估，避免为一个提示引入一次全表扫描。
  MLState._outcomeCounts = null;
}

function loadDemoIntoMl() {
  const sel = $('#ml-demo');
  if (!sel) return;
  api('/api/caps/demo-files').then((d) => {
    const files = (d.files || []).filter((f) => f.name === 'clinic.csv');
    if (!files.length) return;
    const f = files[0];
    sel.innerHTML = '<option value="">用示例数据（clinic.csv）…</option>'
      + '<option value="' + esc(f.ref) + '|' + esc(f.name) + '|'
      + esc(JSON.stringify(f.columns || [])) + '|' + f.rows + '">clinic.csv（'
      + f.rows + ' 行，含 outcome 结局）</option>';
  }).catch(() => { /* 忽略 */ });
}

/* ---------------- 第 2 步：参数 ---------------- */
function mlStepConfig() {
  const modelOpts = ML_MODELS.map(([v, label, note]) =>
    '<option value="' + v + '"' + (v === MLState.model ? ' selected' : '') + '>'
    + esc(label) + ' — ' + esc(note) + '</option>').join('');
  const feats = MLState.features;
  return ''
    + '<div class="card"><div class="row spread"><h2 style="margin:0">② 参数配置</h2>'
    + '<span class="chip">' + feats.length + ' 个特征 · 结局 ' + esc(MLState.outcome || '未选') + '</span></div>'
    + '<div class="grid2" style="margin-top:12px">'
    + '<div class="wfield"><label>模型</label><select id="ml-model">' + modelOpts + '</select>'
    + '<div class="hint">先用 logit_np 跑通流程，再换树模型看增益</div></div>'
    + '<div class="wfield"><label>测试集比例</label>'
    + '<input type="number" id="ml-testsize" step="0.05" min="0.1" max="0.5" value="' + MLState.testSize + '">'
    + '<div class="hint">0.2–0.3；外部验证优先于随机划分</div></div>'
    + '<div class="wfield"><label>交叉验证折数</label>'
    + '<input type="number" id="ml-cv" min="3" max="10" value="' + MLState.cv + '">'
    + '<div class="hint">仅在训练集上做，不污染测试集</div></div>'
    + '<div class="wfield"><label>缺失值处理</label>'
    + '<select id="ml-missing">'
    + [['median', '中位数填充'], ['mean', '均值填充'], ['mode', '众数填充'], ['drop', '删除缺失行']]
      .map(([v, l]) => '<option value="' + v + '"' + (v === MLState.missing ? ' selected' : '') + '>'
        + l + '</option>').join('')
    + '</select><div class="hint">填充参数只在训练集估计</div></div>'
    + '</div>'
    + '<div class="wfield"><label>阳性取值（结局里代表"事件"的那一类）</label>'
    + '<input type="text" id="ml-positive" placeholder="如 TB / 阳性 / 1；留空取少数类" value="'
    + esc(MLState.positive || '') + '">'
    + '<div class="hint">TB 与 Cured TB 这类写法必须指定，否则方向可能反过来</div></div>'
    + '<div class="wfield"><label>三法各自保留特征数</label>'
    + '<input type="number" id="ml-maxfeat" min="3" max="50" value="' + MLState.maxFeatures + '">'
    + '<div class="hint">LASSO / 随机森林 / SVM-RFE 各取前 N，≥2 法入选才进模</div></div>'
    + '<div class="row" style="margin-top:14px">'
    + '<button class="btn" id="ml-back1">← 上一步</button>'
    + '<button class="btn primary" id="ml-to3">下一步：训练 →</button></div>'
    + '</div>'
    + '<div class="card tight"><b>参数怎么影响结果</b>'
    + '<div class="sub" style="line-height:1.85;margin-top:6px">'
    + '<b>测试集比例</b>：越小训练越充分，但测试集估计越不稳；样本 &lt; 200 时不要低于 0.2。<br>'
    + '<b>交叉验证</b>：只在训练集内部做，用来选超参和估方差；测试集只碰一次。<br>'
    + '<b>缺失处理</b>：中位数最稳；删除行会让样本量骤减，还会引入选择偏倚。<br>'
    + '<b>特征筛选</b>：必须在训练集内做，否则测试 AUC 会虚高。</div></div>';
}

function bindMlConfig() {
  const g = (id) => $('#' + id);
  if (g('ml-model')) g('ml-model').onchange = (e) => { MLState.model = e.target.value; };
  if (g('ml-testsize')) g('ml-testsize').onchange = (e) => { MLState.testSize = parseFloat(e.target.value) || 0.3; };
  if (g('ml-cv')) g('ml-cv').onchange = (e) => { MLState.cv = parseInt(e.target.value, 10) || 5; };
  if (g('ml-missing')) g('ml-missing').onchange = (e) => { MLState.missing = e.target.value; };
  if (g('ml-positive')) g('ml-positive').oninput = (e) => { MLState.positive = e.target.value.trim(); };
  if (g('ml-maxfeat')) g('ml-maxfeat').onchange = (e) => { MLState.maxFeatures = parseInt(e.target.value, 10) || 10; };
  if (g('ml-back1')) g('ml-back1').onclick = () => { MLState.step = 1; renderSteps(); renderMain(); renderSide(); };
  if (g('ml-to3')) {
    g('ml-to3').onclick = () => { MLState.step = 3; renderSteps(); renderMain(); renderSide(); };
  }
}

/* ---------------- 第 3 步：训练 ---------------- */
function mlStepTrain() {
  return ''
    + '<div class="card"><div class="row spread"><h2 style="margin:0">③ 模型训练</h2>'
    + '<span class="chip">' + esc(MLState.model) + '</span></div>'
    + '<div class="hint" style="margin-top:8px">结局：<b>' + esc(MLState.outcome) + '</b>；特征 '
    + MLState.features.length + ' 个；测试集 ' + Math.round(MLState.testSize * 100) + '%；'
    + MLState.cv + ' 折交叉验证；缺失处理 ' + esc(MLState.missing)
    + '；三法各取前 ' + MLState.maxFeatures + ' 个，≥2 法入选才进模。</div>'
    + '<div class="row" style="margin-top:14px">'
    + '<button class="btn primary" id="ml-run">开始训练</button>'
    + '<button class="btn" id="ml-back2">← 改参数</button></div>'
    + '<div id="ml-train-out" style="margin-top:14px"></div></div>'
    + '<div class="card tight"><b>训练期间可以离开</b>'
    + '<div class="hint" style="margin-top:6px">任务在独立子进程里跑，关掉这个页面不影响；'
    + '回来在「运行记录」里仍能看到产物与日志。</div></div>';
}

function bindMlTrain() {
  const back = $('#ml-back2');
  if (back) back.onclick = () => { MLState.step = 2; renderSteps(); renderMain(); renderSide(); };
  const run = $('#ml-run');
  if (!run) return;
  run.onclick = () => startMl();
}

async function startMl() {
  const out = $('#ml-train-out');
  out.innerHTML = '<div class="row spread"><b>运行中…</b><span class="chip run">子进程</span></div>'
    + '<div class="hint" style="margin-top:8px">首次训练要先导入 sklearn 或 numpy 模块，10 秒左右。</div>'
    + '<div class="progress"><i></i></div>';
  try {
    // 一次调用跑完整条链：三法筛选 → 多模型训练 → 进阶分析，产物是 10 张图。
    // 拆成"先筛选再训练"两次调用会把筛选信息丢掉（Venn、三法排名无处安放）。
    const r2 = await mlRunCap('kunai_std.ml.workflow:run_ml_workflow', {
      outcome: MLState.outcome, features: MLState.features,
      positive: MLState.positive || null,
      test_size: MLState.testSize, cv: MLState.cv,
      top_k: MLState.maxFeatures || 10, models: mlModelList(),
      seed: MLState.seed,
    });
    const job = await mlWait(r2.job.id);
    if (job.status !== 'succeeded') {
      out.innerHTML = '<div class="note err"><b>训练失败</b><div style="margin-top:6px">'
        + esc(job.error || '未知错误') + '</div></div>'
        + '<div class="hint mono" style="margin-top:8px">'
        + esc((job.lines || []).slice(-3).map((l) => l.text).join(' · ')) + '</div>'
        + '<div class="row" style="margin-top:10px"><a class="btn sm" href="#/jobs">看完整日志</a></div>';
      return;
    }
    MLState.jobId = job.id;
    MLState.result = job.result || {};
    MLState.features = feats;
    MLState.step = 4;
    renderSteps();
    renderMain();
    renderSide();
  } catch (e) {
    out.innerHTML = '<div class="note err">启动失败：' + esc(e.message) + '</div>';
  }
}

function mlPickedFeatures(job) {
  const m = (job.result && job.result.metrics) || {};
  // 筛选命令把最终特征列表直接放在 metrics.selected 里，优先用它；
  // 表里的列名是中文（「特征 / 入选」），按英文正则去找会漏。
  if (Array.isArray(m.selected) && m.selected.length) return m.selected;
  const t = (job.result && job.result.tables) || {};
  const key = Object.keys(t).find((k) => /feature|筛选/i.test(k));
  if (!key) return null;
  const rows = (t[key].preview || []);
  const col = (t[key].columns || []).find((c) => /特征|feature|变量|name/i.test(c));
  if (!col) return null;
  const out = rows.map((r) => r[col]).filter((v) => v != null);
  return out.length ? out : null;
}

function mlRunCap(entry, params) {
  return api('/api/caps/run', {
    method: 'POST',
    body: JSON.stringify({ entry, params, data: MLState.ref }),
  });
}

function mlWait(jobId) {
  return new Promise((resolve, reject) => {
    let tries = 0;
    const tick = async () => {
      try {
        const d = await api('/api/caps/jobs/' + encodeURIComponent(jobId));
        const j = d.job;
        if (j.status === 'running' || j.status === 'finishing') {
          if (++tries > 300) { reject(new Error('等待超时（5 分钟）')); return; }
          setTimeout(tick, 1000);
          return;
        }
        resolve(j);
      } catch (e) { setTimeout(tick, 1500); }
    };
    tick();
  });
}

/* ---------------- 第 4 步：结果 ---------------- */
function mlStepResult() {
  const m = MLState.result || {};
  const metrics = m.metrics || {};
  const figs = m.figures || [];
  const tables = m.tables || {};
  const mt = tables.test_metrics;
  const jobId = MLState.jobId;

  const card = (k, v, hint) => '<div class="metric"><span>' + esc(k) + '</span><b>' + esc(v)
    + '</b>' + (hint ? '<em class="sub">' + esc(hint) + '</em>' : '') + '</div>';

  return ''
    + '<div class="card"><div class="row spread"><h2 style="margin:0">④ 结果输出</h2>'
    + '<div class="row"><span class="chip ok">' + esc(MLState.model) + '</span>'
    + '<a class="btn sm" href="#/jobs">运行记录</a></div></div>'
    + '<div class="metrics" style="margin-top:12px">'
    + card('测试 AUC', metrics.test_auc != null ? metrics.test_auc : '—',
      metrics.test_auc_ci ? '95%CI ' + metrics.test_auc_ci : '')
    + card('交叉验证 AUC', metrics.cv_auc_mean != null ? metrics.cv_auc_mean : '—',
      metrics.cv_auc_sd != null ? 'SD ' + metrics.cv_auc_sd : '')
    + card('Brier', metrics.test_brier != null ? metrics.test_brier : '—', '越小越好')
    + card('样本', (metrics.n_train || '—') + ' / ' + (metrics.n_test || '—'), '训练 / 测试')
    + card('入选变量', metrics.n_features_selected != null ? metrics.n_features_selected : '—',
      '候选 ' + (metrics.n_features_in != null ? metrics.n_features_in : '—') + ' 个')
    + '</div>'
    + (figs.length ? '<div class="figs" style="margin-top:14px">' + figs.map((f) => {
      const url = '/api/caps/jobs/' + encodeURIComponent(jobId) + '/file?rel=' + encodeURIComponent(f.rel);
      return '<div class="fig"><img src="' + url + '" data-zoom="' + url + '" data-name="'
        + esc(f.name) + '" alt="' + esc(f.name) + '"><div class="cap"><span class="ellip">'
        + esc(f.name) + '</span><a class="btn sm" href="' + url + '&download=1" download>下载</a></div></div>';
    }).join('') + '</div>' : '')
    + (mt ? '<div style="margin-top:14px"><b>指标表</b><div class="tbl"><table><thead><tr>'
      + (mt.columns || []).map((c) => '<th>' + esc(c) + '</th>').join('') + '</tr></thead><tbody>'
      + (mt.preview || []).map((r) => '<tr>' + (mt.columns || []).map((c) =>
        '<td>' + esc(r[c]) + '</td>').join('') + '</tr>').join('')
      + '</tbody></table></div></div>' : '')
    + '</div>'
    + '<div class="card"><h2>进阶分析</h2>'
    + '<div class="sub">四个角度的追问，全部在同一份数据与同一划分上完成。</div>'
    + '<div class="advgrid" style="margin-top:12px">'
    + advCard('compare', '模型性能对比', '同一测试集上换模型值不值', 'Precision / Recall / F1 / AUC + ROC 叠加')
    + advCard('uni', '单变量 ROC', '哪个指标单独就有判别力', '逐特征 AUC 小多图，高 AUC 优先排查泄漏')
    + advCard('imp', '变量重要性', '模型靠哪些变量做判断', '置换重要性 + Logistic 系数')
    + advCard('shap', 'SHAP 解释', '单个病例为什么被预测为高风险', '结果图 10 已含 SHAP；这里按需重跑')
    + '</div>'
    + '<div id="ml-adv-out" style="margin-top:14px"></div></div>';
}

function advCard(id, title, sub, note) {
  return '<button class="advcard" data-adv="' + id + '">'
    + '<b>' + esc(title) + '</b><span>' + esc(sub) + '</span><i>' + esc(note) + '</i></button>';
}

function bindMlResult() {
  const host = $('#ml-main');
  if (!host) return;
  host.onclick = (e) => {
    const b = e.target.closest('[data-adv]');
    if (!b) return;
    runAdv(b.dataset.adv);
  };
}

async function runAdv(kind) {
  const out = $('#ml-adv-out');
  if (!out) return;
  if (kind === 'shap') {
    out.innerHTML = '<div class="note"><b>本次结果图 10 已包含 SHAP</b>'
      + '<div class="sub" style="margin-top:6px">全流程会把最优模型的特征归因画成'
      + '「条形 + 蜂群」双面板。若想换模型或换样本重跑，走下面的命令；'
      + '未装 shap 的环境会自动退回置换重要性，不会中断。</div></div>';
    return;
  }
  const cfg = {
    compare: {
      entry: 'kunai_std.ml.insight:compare_models',
      params: { outcome: MLState.outcome, features: MLState.features,
                models: ['logit_np', 'rf', 'gbdt'], test_size: MLState.testSize,
                missing: MLState.missing, seed: MLState.seed },
    },
    uni: {
      entry: 'kunai_std.ml.insight:uni_roc',
      params: { outcome: MLState.outcome, features: MLState.features, max_panels: 6 },
    },
    imp: {
      entry: 'kunai_std.ml.explain:explain_model',
      params: { outcome: MLState.outcome, features: MLState.features,
                model: MLState.model, n_repeats: 10, seed: MLState.seed, plot: true },
    },
  }[kind];
  if (!cfg) return;
  out.innerHTML = '<div class="row spread"><b>运行中…</b><span class="chip run">进阶分析</span></div>'
    + '<div class="progress"><i></i></div>';
  try {
    const r = await mlRunCap(cfg.entry, cfg.params);
    const job = await mlWait(r.job.id);
    if (job.status !== 'succeeded') {
      out.innerHTML = '<div class="note err"><b>分析失败</b><div style="margin-top:6px">'
        + esc(job.error || '未知错误') + '</div></div>';
      return;
    }
    const m = job.result || {};
    const figs = m.figures || [];
    const tables = m.tables || {};
    const tkey = Object.keys(tables)[0];
    const t = tkey ? tables[tkey] : null;
    out.innerHTML = ''
      + (figs.length ? '<div class="figs">' + figs.map((f) => {
        const url = '/api/caps/jobs/' + encodeURIComponent(job.id) + '/file?rel=' + encodeURIComponent(f.rel);
        return '<div class="fig"><img src="' + url + '" data-zoom="' + url + '" data-name="'
          + esc(f.name) + '"><div class="cap"><span class="ellip">' + esc(f.name) + '</span>'
          + '<a class="btn sm" href="' + url + '&download=1" download>下载</a></div></div>';
      }).join('') + '</div>' : '')
      + (t ? '<div style="margin-top:12px"><b>' + esc(tkey) + '</b><div class="tbl"><table><thead><tr>'
        + (t.columns || []).map((c) => '<th>' + esc(c) + '</th>').join('') + '</tr></thead><tbody>'
        + (t.preview || []).map((r) => '<tr>' + (t.columns || []).map((c) =>
          '<td>' + esc(typeof r[c] === 'number' ? fmtNum(r[c]) : r[c]) + '</td>').join('') + '</tr>').join('')
        + '</tbody></table></div></div>' : '')
      + '<div class="hint" style="margin-top:8px">' + esc((m.text || []).join(' ')) + '</div>';
  } catch (e) {
    out.innerHTML = '<div class="note err">启动失败：' + esc(e.message) + '</div>';
  }
}
