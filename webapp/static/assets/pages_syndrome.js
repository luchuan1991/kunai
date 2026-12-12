/* 证候无金标测量：一致性 → 潜类别 → 错分校正 → 跨中心不变性。
 *
 * 这一页的存在理由只有一句：**证候没有金标准，标签是「带误差的观测」而不是「真值」**。
 * 所以整页按「先证明判定可用 → 再估误差有多大 → 再看误差会怎么污染结论」的顺序排，
 * 而不是把四个统计量平铺出来让人自己挑。
 *
 * 三条界面规则（与后端接口一一对应，不额外发明语义）：
 *   1. 不指定阳性类时**只报一致性**，不报「敏感度/特异度」——阴性阳性没定义，报了就是编。
 *   2. 类别名永远显示为「统计类」并附警告，绝不替用户把它叫成「气虚证」。
 *   3. 每个结果都带一句「能不能用」的判读，而不是只丢数字。
 */
'use strict';

const SydState = {
  fileId: '', dataName: '', rows: 0, cols: [],
  raters: [], positive: '', nClasses: '2', nBoot: 0,
  result: null, corrected: null, invar: null,
  busy: '', err: '',
};

const SYD_MAX_LEVELS = 8;   // 判读者列最多 8 个取值，再多基本不是判读标签

Pages.syndromeMeasure = function (body) {
  if (!body) return;
  body.innerHTML = sydIntroHtml()
    + (SydState.fileId ? sydSetupHtml() : sydUploadHtml())
    + (SydState.result ? sydResultHtml() : '')
    + (SydState.fileId ? sydToolsHtml() : '');
  sydBind();
};

/* ---------- 说明 ---------- */
function sydIntroHtml() {
  return '<div class="syd-card syd-lead">'
    + '<div class="syd-lead-h">证候没有金标准，怎么办？</div>'
    + '<ol class="syd-lead-l">'
    + '<li><b>先问「这套判定能不能用」</b>：一致率 + κ/AC1/PABAK/α 四个一起看。'
    + '只报 κ 会被 Kappa 悖论骗——优势类别一多，κ 就被压低。</li>'
    + '<li><b>再问「判错多少」</b>：≥3 位判读者时用潜类别模型，'
    + '在完全不知道谁对的情况下同时估出真实阳性率与每人的敏感度/特异度。</li>'
    + '<li><b>最后问「判错会差多少」</b>：观测效应 ≈ 真实效应 ×(Se+Sp−1)，'
    + '错分把效应往 0 压；要维持同样的检出能力，样本量得翻 1/λ² 倍。</li>'
    + '</ol>'
    + '<div class="syd-lead-note">组学那条线最常见的误判：把「按硬标签分组的差异」'
    + '当成生物学结论。标签有误差时那个差异是被压缩过的，'
    + '所以这里同时给「校正后效应」与「样本量代价」。</div>'
    + '</div>';
}

/* ---------- 上传 ---------- */
function sydUploadHtml() {
  return '<div class="syd-card">'
    + '<div class="syd-h">① 选择判读数据</div>'
    + '<div class="syd-sub">一张表，每行一个病例，每列一位判读者（或一套判定体系）的结论；'
    + '可选一列中心、一列连续指标（如 Shannon 指数、某菌属丰度）。</div>'
    + '<div class="syd-row"><input type="file" id="syd-file" accept=".csv,.xlsx,.xls">'
    + '<button class="btn sm" id="syd-up">上传并读取列</button>'
    + '<span class="hint" id="syd-up-hint">支持 csv / xlsx</span></div>'
    + (SydState.err ? '<div class="note err">' + esc(SydState.err) + '</div>' : '')
    + '</div>';
}

/* ---------- 配置 ---------- */
function sydSetupHtml() {
  const cand = SydState.cols.filter((c) => c.n_unique >= 2 && c.n_unique <= SYD_MAX_LEVELS);
  const others = SydState.cols.filter((c) => !(c.n_unique >= 2 && c.n_unique <= SYD_MAX_LEVELS));
  const row = (c) => '<label class="syd-f"><input type="checkbox" data-rater="' + esc(c.name) + '"'
    + (SydState.raters.includes(c.name) ? ' checked' : '') + '>'
    + '<span>' + esc(c.name) + '</span><i>' + c.n_unique + ' 取值</i></label>';
  return '<div class="syd-card">'
    + '<div class="syd-h">② 指定判读者列'
    + '<span class="syd-file">' + esc(SydState.dataName || SydState.fileId) + ' · '
    + SydState.rows + ' 行</span></div>'
    + '<div class="syd-sub">勾选 ≥2 列做一致性；<b>≥3 列才能估敏感度/特异度</b>'
    + '（2 列时模型不可识别，接口会明确拒绝，不会给一个好看的数）。</div>'
    + '<div class="syd-feats">' + (cand.map(row).join('') || '<span class="hint">没有取值数合适的列</span>') + '</div>'
    + (others.length ? '<div class="hint" style="margin-top:6px">未列出（取值过多，疑似 ID）：'
      + others.slice(0, 8).map((c) => esc(c.name)).join('、') + '</div>' : '')
    + '<div class="syd-row">'
    + '<label>类别数<select id="syd-ncls">'
    + ['2', '3', '4', 'auto'].map((v) => '<option value="' + v + '"'
      + (SydState.nClasses === v ? ' selected' : '') + '>' + v + '</option>').join('')
    + '</select></label>'
    + '<label>bootstrap<select id="syd-nboot">'
    + [[0, '不估区间'], [100, '100 次'], [200, '200 次']].map((o) => '<option value="' + o[0] + '"'
      + (SydState.nBoot === o[0] ? ' selected' : '') + '>' + o[1] + '</option>').join('')
    + '</select></label>'
    + '<button class="btn sm" id="syd-run">③ 开始测量</button>'
    + '<button class="btn sm ghost" id="syd-reset">换数据</button>'
    + '</div>'
    + (SydState.busy === 'run' ? '<div class="hint">正在拟合潜类别模型…</div>' : '')
    + (SydState.err ? '<div class="note err">' + esc(SydState.err) + '</div>' : '')
    + '</div>';
}

/* ---------- 结果 ---------- */
function sydResultHtml() {
  const R = SydState.result;
  if (!R) return '';
  if (!R.ok) return '<div class="syd-card"><div class="note err">' + esc(R.detail || '测量失败') + '</div></div>';
  const ag = R.agreement || {};
  const L = R.latent || {};
  const pct = (v) => (v == null ? '—' : (v * 100).toFixed(1) + '%');
  const f3 = (v) => (v == null ? '—' : Number(v).toFixed(3));

  const tone = ag.notes && ag.notes.length ? 'warn' : 'ok';

  const metrics = '<div class="syd-metrics">'
    + '<div class="syd-m"><b>' + pct(ag.observed_agreement) + '</b><span>一致率</span></div>'
    + '<div class="syd-m"><b>' + f3(ag.fleiss_kappa) + '</b><span>Fleiss κ</span></div>'
    + '<div class="syd-m"><b>' + f3(ag.gwet_ac1) + '</b><span>Gwet AC1</span></div>'
    + '<div class="syd-m"><b>' + f3(ag.pabak) + '</b><span>PABAK</span></div>'
    + '<div class="syd-m"><b>' + f3(ag.krippendorff_alpha) + '</b><span>Krippendorff α</span></div>'
    + '</div>'
    + (ag.interpretation ? '<div class="syd-read">' + esc(ag.interpretation) + '</div>' : '')
    + (ag.notes || []).map((n) => '<div class="syd-warn">' + esc(n) + '</div>').join('');

  // 阳性类：接口返回 categories；未指定时不能报 Se/Sp，改成可点的候选
  const cats = (R.categories || []).filter((c) => c !== 'nan');
  const posRow = '<div class="syd-row syd-pos">'
    + '<span>阳性类（算敏感度/特异度用）</span>'
    + (cats.map((c) => '<button class="syd-chip' + (R.positive_class === c ? ' on' : '')
      + '" data-pos="' + esc(c) + '">' + esc(c) + '</button>').join(''))
    + '<button class="syd-chip' + (R.positive_class ? '' : ' on')
    + '" data-pos="">不指定（只算一致性）</button>'
    + '</div>';

  let latent = '';
  if (L.ok === false) {
    latent = '<div class="syd-sec">潜类别模型</div>'
      + '<div class="syd-warn">这一步做不了：' + esc(L.reason || '') + '</div>';
  } else if (L.ok) {
    const shares = (L.class_share || []).map((s, i) => '<div class="syd-m"><b>' + pct(s) + '</b>'
      + '<span>' + esc((L.class_label || [])[i] || ('类 ' + i)) + '（统计类）</span></div>').join('');
    const raters = (L.raters || []).map((r) => {
      const conf = r.confusion || {};
      const detail = Object.keys(conf).map((k) => k + '：' + Object.keys(conf[k])
        .map((lv) => lv + ' ' + (conf[k][lv] * 100).toFixed(1) + '%').join(' / ')).join('；');
      return '<tr><td>' + esc(r.rater) + '</td>'
        + '<td>' + (r.sensitivity == null ? '—' : f3(r.sensitivity)) + '</td>'
        + '<td>' + (r.specificity == null ? '—' : f3(r.specificity)) + '</td>'
        + '<td class="syd-conf">' + esc(detail) + '</td></tr>';
    }).join('');
    latent = '<div class="syd-sec">潜类别模型' + (L.identified === false ? '（不可识别）' : '') + '</div>'
      + '<div class="syd-metrics">' + shares
      + (L.positive_share == null ? '' : '<div class="syd-m"><b>' + pct(L.positive_share)
        + '</b><span>真阳性率（估计）</span></div>')
      + '</div>'
      + (L.reading ? '<div class="syd-read">' + esc(L.reading) + '</div>' : '')
      + '<div class="syd-tbl"><table><thead><tr><th>判读者</th><th>敏感度</th><th>特异度</th>'
      + '<th>混淆矩阵（给定真实类下的判读分布）</th></tr></thead><tbody>' + raters + '</tbody></table></div>'
      + (L.warnings || []).map((w) => '<div class="syd-warn">' + esc(w) + '</div>').join('');
  }

  const strat = R.label_strategies && R.label_strategies.summary
    ? '<div class="syd-sec">后验概率怎么变成分组</div>'
      + '<div class="syd-read">' + esc(R.label_strategies.summary) + '</div>'
      + '<div class="syd-opts">'
      + '<div class="syd-o"><b>硬标签</b>取后验最大类。与既有文献可比，但错分会把效应往 0 压。</div>'
      + '<div class="syd-o"><b>仅高置信亚组</b>只用后验高的病例。效应偏大且<b>不可外推</b>。</div>'
      + '<div class="syd-o"><b>后验多重插补</b>按后验抽样 m 次分别分析再合并。'
      + '方差正确，推荐作主分析。</div></div>'
    : '';

  const decl = R.methods_sentence
    ? '<div class="syd-sec">方法学描述（可直接改写进 Methods）</div>'
      + '<div class="syd-decl">' + esc(R.methods_sentence) + '</div>'
      + '<div class="wg-actions"><button class="btn sm ghost" id="syd-copy-decl">复制这段</button></div>'
    : '';

  return '<div class="syd-card">'
    + '<div class="syd-h">测量结果'
    + '<span class="syd-file">' + (R.agreement ? R.agreement.n_items + ' 例 / ' + R.agreement.n_raters + ' 位判读者' : '') + '</span></div>'
    + '<div class="syd-sec">① 判定一致性</div>'
    + metrics
    + '<div class="syd-sec">② 阳性类定义</div>'
    + posRow
    + latent + strat + decl
    + (tone === 'warn' ? '' : '')
    + '</div>';
}

/* ---------- 校正与不变性 ---------- */
function sydToolsHtml() {
  const num = SydState.cols.filter((c) => c.dtype === 'numeric').map((c) => c.name);
  const grp = SydState.cols.filter((c) => c.n_unique >= 2 && c.n_unique <= 10).map((c) => c.name);
  const opt = (arr, sel) => arr.map((n) => '<option value="' + esc(n) + '"'
    + (sel === n ? ' selected' : '') + '>' + esc(n) + '</option>').join('');
  const C = SydState.corrected;
  const V = SydState.invar;

  const corrOut = !C ? '' : (!C.ok
    ? '<div class="note err">' + esc(C.detail || '校正失败') + '</div>'
    : '<div class="syd-res">'
      + '<div class="syd-eq"><span>观测差异 <b>' + Number(C.correction.naive_diff).toFixed(3)
      + '</b></span><span class="syd-arrow">→</span><span>校正后 <b>'
      + Number(C.correction.corrected_diff).toFixed(3) + '</b></span></div>'
      + '<div class="syd-read">' + esc(C.correction.reading || '') + '</div>'
      + (C.correction.attenuation != null ? '<div class="syd-read">衰减系数 λ = Se+Sp−1 = <b>'
        + Number(C.correction.attenuation).toFixed(3) + '</b>：错分把效应压到约 '
        + (Number(C.correction.attenuation) * 100).toFixed(0) + '%。</div>' : '')
      + (C.sample_size_note ? '<div class="syd-warn">' + esc(C.sample_size_note) + '</div>' : '')
      + (C.correction.caveat ? '<div class="syd-caveat">前提：' + esc(C.correction.caveat) + '</div>' : '')
      + (C.sensitivity ? '<div class="syd-sec">敏感性分析（不同 Se/Sp 下的校正效应）</div>'
        + '<div class="syd-tbl"><table><thead><tr><th>Se</th><th>Sp</th><th>校正后差异</th></tr></thead><tbody>'
        + (C.sensitivity.grid || []).map((g) => '<tr><td>' + g.se + '</td><td>' + g.sp
          + '</td><td>' + (g.corrected_diff == null ? '不可识别' : Number(g.corrected_diff).toFixed(3))
          + '</td></tr>').join('')
        + '</tbody></table></div>'
        + (C.sensitivity.note ? '<div class="hint">' + esc(C.sensitivity.note) + '</div>' : '') : '')
      + '</div>');

  const invarOut = !V ? '' : (!V.ok
    ? '<div class="note err">' + esc(V.detail || '检验失败') + '</div>'
    : '<div class="syd-res">'
      + '<div class="syd-verdict syd-v-' + (V.report_as === 'scalar' ? 'ok'
        : V.report_as === 'metric' ? 'warn' : 'err') + '">'
      + '<b>' + esc(V.verdict) + '</b><span>按 ' + esc(V.report_as) + ' 报告</span></div>'
      + '<div class="syd-tbl"><table><thead><tr><th>不变性层级</th><th>参数个数</th>'
      + '<th>BIC</th><th>ΔBIC</th></tr></thead><tbody>'
      + (V.table || []).map((r) => '<tr><td>' + esc(r.invariance) + '</td><td>' + r.n_params
        + '</td><td>' + Number(r.bic).toFixed(2) + '</td><td>'
        + Number(r.delta_bic_vs_configural).toFixed(2) + '</td></tr>').join('')
      + '</tbody></table></div>'
      + (V.advice || []).map((a) => '<div class="syd-warn">' + esc(a) + '</div>').join('')
      + ((V.rater_spread || []).length ? '<div class="syd-sec">跨中心差异最大的判读者</div>'
        + '<div class="syd-tbl"><table><thead><tr><th>判读者</th><th>Se 跨中心差</th>'
        + '<th>Sp 跨中心差</th></tr></thead><tbody>'
        + V.rater_spread.map((r) => '<tr><td>' + esc(r.rater) + '</td><td>'
          + Number(r.se_spread).toFixed(3) + '</td><td>' + Number(r.sp_spread).toFixed(3)
          + '</td></tr>').join('')
        + '</tbody></table></div>' : '')
      + '<div class="hint">ΔBIC 以 configural 为基准：负值表示更严格的模型更好（不变性成立）。</div>'
      + '</div>');

  return '<div class="syd-card">'
    + '<div class="syd-h">④ 错分校正：把「被压小的效应」还原</div>'
    + '<div class="syd-sub">选一列连续指标（α 多样性、代谢物丰度）与一列观测分组，'
    + '填入你估计的 Se/Sp。留空阳性类时按少数类算。</div>'
    + '<div class="syd-row">'
    + '<label>指标列<select id="syd-y">' + opt(num, '') + '</select></label>'
    + '<label>分组列<select id="syd-g">' + opt(grp, '') + '</select></label>'
    + '<label>Se<input type="number" id="syd-se" value="0.85" min="0.01" max="0.99" step="0.01"></label>'
    + '<label>Sp<input type="number" id="syd-sp" value="0.85" min="0.01" max="0.99" step="0.01"></label>'
    + '<button class="btn sm" id="syd-corr-run">计算校正</button>'
    + '</div>'
    + corrOut
    + '</div>'
    + '<div class="syd-card">'
    + '<div class="syd-h">⑤ 跨中心测量不变性：这两个中心能不能合</div>'
    + '<div class="syd-sub">合并前必须查。判读标准不一致时合并，会把<b>判读差异</b>'
    + '读成<b>人群差异</b>——这是多中心研究里最难在事后发现的错误。</div>'
    + '<div class="syd-row">'
    + '<label>中心列<select id="syd-grp">' + opt(grp, '') + '</select></label>'
    + '<button class="btn sm" id="syd-inv-run">检验不变性</button>'
    + '</div>'
    + invarOut
    + '</div>';
}

/* ---------- 事件 ---------- */
function sydBind() {
  const up = $('#syd-up');
  if (up) up.onclick = () => sydUpload();
  const rs = $('#syd-reset');
  if (rs) rs.onclick = () => {
    SydState.fileId = ''; SydState.cols = []; SydState.result = null;
    SydState.corrected = null; SydState.invar = null; SydState.err = '';
    Pages.syndromeMeasure($('#syd-host'));
  };
  const run = $('#syd-run');
  if (run) run.onclick = () => sydRun();
  $$('#syd-host [data-rater]').forEach((b) => {
    b.onchange = () => {
      SydState.raters = $$('#syd-host [data-rater]').filter((x) => x.checked)
        .map((x) => x.dataset.rater);
    };
  });
  $$('#syd-host [data-pos]').forEach((b) => {
    b.onclick = () => { SydState.positive = b.dataset.pos; sydRun(); };
  });
  const cp = $('#syd-copy-decl');
  if (cp) cp.onclick = async () => {
    try {
      await navigator.clipboard.writeText(SydState.result.methods_sentence);
      toast('已复制方法学描述');
    } catch (e) { prompt('复制下面这段：', SydState.result.methods_sentence); }
  };
  const cr = $('#syd-corr-run');
  if (cr) cr.onclick = () => sydRunCorrect();
  const ir = $('#syd-inv-run');
  if (ir) ir.onclick = () => sydRunInvar();
}

async function sydUpload() {
  const el = $('#syd-file');
  const hint = $('#syd-up-hint');
  if (!el || !el.files || !el.files[0]) { SydState.err = '先选一个文件'; sydRefresh(); return; }
  const fd = new FormData();
  fd.append('file', el.files[0]);
  if (hint) hint.textContent = '上传中…';
  try {
    const r = await fetch('/api/workbench/upload', { method: 'POST', body: fd });
    const d = await r.json();
    if (!r.ok || !d.file_id) throw new Error(d.detail || '上传失败');
    SydState.fileId = d.file_id;
    SydState.dataName = el.files[0].name;
    const cr2 = await fetch('/api/workbench/columns?file_id=' + encodeURIComponent(d.file_id));
    const cd = await cr2.json();
    if (!cr2.ok) throw new Error(cd.detail || '读列失败');
    SydState.cols = cd.columns || [];
    SydState.rows = cd.rows || 0;
    SydState.raters = [];
    SydState.result = null; SydState.corrected = null; SydState.invar = null;
    SydState.err = '';
  } catch (e) {
    SydState.err = e.message;
  }
  sydRefresh();
}

async function sydRun() {
  if (SydState.raters.length < 2) { SydState.err = '至少选 2 列做一致性'; sydRefresh(); return; }
  SydState.err = '';
  SydState.busy = 'run';
  sydRefresh();
  try {
    const body = {
      file_id: SydState.fileId, raters: SydState.raters,
      n_classes: SydState.nClasses === 'auto' ? 'auto' : Number(SydState.nClasses),
      n_boot: Number(SydState.nBoot) || 0,
    };
    if (SydState.positive) body.positive_class = SydState.positive;
    const r = await fetch('/api/syndrome/latent', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    const d = await r.json();
    SydState.result = r.ok ? d : { ok: false, detail: d.detail || '测量失败' };
    if (r.ok) {
      // 阳性类：若接口回的是「没指定」，把用户的选择清掉，避免界面与结果不一致
      SydState.positive = d.positive_class || '';
      SydState.corrected = null; SydState.invar = null;
    }
  } catch (e) {
    SydState.result = { ok: false, detail: e.message };
  }
  SydState.busy = '';
  sydRefresh();
}

async function sydRunCorrect() {
  const y = ($('#syd-y') || {}).value;
  const g = ($('#syd-g') || {}).value;
  const se = Number(($('#syd-se') || {}).value);
  const sp = Number(($('#syd-sp') || {}).value);
  if (!y || !g) { toast('请选指标列与分组列', true); return; }
  try {
    const r = await fetch('/api/syndrome/correct', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ file_id: SydState.fileId, y_col: y, group_col: g,
        se, sp, grid_steps: 3 }),
    });
    const d = await r.json();
    SydState.corrected = r.ok ? d : { ok: false, detail: d.detail || '校正失败' };
  } catch (e) {
    SydState.corrected = { ok: false, detail: e.message };
  }
  sydRefresh();
}

async function sydRunInvar() {
  const g = ($('#syd-grp') || {}).value;
  if (!g) { toast('请选中心列', true); return; }
  if (SydState.raters.length < 2) { toast('先在②里勾选判读者', true); return; }
  try {
    const body = { file_id: SydState.fileId, raters: SydState.raters, group_col: g, n_classes: 2 };
    if (SydState.positive) body.positive_class = SydState.positive;
    const r = await fetch('/api/syndrome/invariance', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    const d = await r.json();
    SydState.invar = r.ok ? d : { ok: false, detail: d.detail || '检验失败' };
  } catch (e) {
    SydState.invar = { ok: false, detail: e.message };
  }
  sydRefresh();
}

/* 重渲染但保住滚动位置：填一次表单要滚半天，跳回顶部很烦 */
function sydRefresh() {
  const body = $('#syd-host');
  if (!body) return;
  const y = window.scrollY;
  Pages.syndromeMeasure(body);
  window.scrollTo(0, y);
}
