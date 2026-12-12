/* 中医药能力总览。
 *
 * 它**不再是「工作台」**：侧栏已经没有这个入口，具体工具已拆成一条条科研工具
 * （见 /api/tcm/tools → 科研工作台的工具面板与资源抽屉）。这一页只承担三件
 * 面板类的事：能力地图（哪些方向能做）、模型与治理登记、成果与论文规范；
 * 外加一个「证候测量」的旧入口（它的正式入口是 #/syndrome）。
 */
'use strict';

const TcmState = {
  tab: 'hub',        // hub | models | governance | outputs
  data: null,        // hub
  models: null,      // models
  gov: null,         // governance
  out: null,         // outputs
  domain: 'drug',
  scene: null,
  kind: '',          // 模型类型过滤
};

const TCM_STATUS_CLS = { ready: 'ok', partial: 'warn', plan: 'err' };
const TCM_TABS = [
  { k: 'hub', label: '能力域' },
  { k: 'models', label: '模型调用' },
  { k: 'governance', label: '数据治理' },
  { k: 'outputs', label: '成果与论文' },
  // 第五个页签是「动手做」而不是「看登记表」：证候无金标测量的完整闭环
  { k: 'measure', label: '证候测量' },
];

Pages.tcm = function (view) {
  setTitle('中医药能力总览', '<a href="#/">科研工作台</a> / 中医药能力总览', null);
  view.onclick = null;
  view.innerHTML = '<div class="empty">正在读取…</div>';
  loadTcmAll(view);
};

/* 四个接口一次并发拉全，切页签不打卡、不闪。任一失败只降级该页签。 */
async function loadTcmAll(view) {
  const grab = (p) => fetch(p).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  const [hub, models, gov, out] = await Promise.all([
    grab('/api/tcm/hub'),
    grab('/api/tcm/models'),
    grab('/api/tcm/governance'),
    grab('/api/tcm/outputs'),
  ]);
  TcmState.data = hub;
  TcmState.models = models;
  TcmState.gov = gov;
  TcmState.out = out;
  if (!hub) {
    view.innerHTML = '<div class="empty">能力矩阵读取失败，请检查后端是否在线</div>';
    return;
  }
  renderTcm(view);
}

function renderTcm(view) {
  const tabs = TCM_TABS.map((t) => ''
    + '<button class="tcm-seg' + (t.k === TcmState.tab ? ' on' : '') + '" data-tab="'
    + esc(t.k) + '">' + esc(t.label) + '</button>').join('');

  view.innerHTML = ''
    + '<div class="tcm-hero">'
    + '  <h2>中医药能力总览</h2>'
    + '  <div class="sub">八个能力域 · 七类数据接入 · 治理与产出闭环</div>'
    + '  <div class="sub" style="font-size:12.5px">具体工具已拆到'
    + ' <a href="#/" id="tcm-to-wb">科研工作台 → 工具选择</a>；这一页只放地图与登记表。</div>'
    + '  <div class="tcm-segs">' + tabs + '</div>'
    + '</div>'
    + '<div id="tcm-body"></div>';

  $$('#view [data-tab]').forEach((b) => {
    b.onclick = () => { TcmState.tab = b.dataset.tab; renderTcm(view); };
  });

  const body = $('#tcm-body');
  if (TcmState.tab === 'hub') renderHub(body);
  else if (TcmState.tab === 'models') renderModels(body);
  else if (TcmState.tab === 'governance') renderGov(body);
  else if (TcmState.tab === 'measure') {
    // 实现在 pages_syndrome.js：这一页要上传与多次交互，不适合挤在本文件里。
    // 它同时有独立入口 #/syndrome（科研工作台的工具卡点进来就是这一页）。
    body.innerHTML = '<div id="syd-host"></div>';
    if (Pages.syndromeMeasure) Pages.syndromeMeasure($('#syd-host'));
    else body.innerHTML = '<div class="empty">测量模块未加载</div>';
  } else renderOutputs(body);
}

/* ---------------------------------------------------------------- 一、能力域 */
function renderHub(body) {
  const d = TcmState.data;
  const st = d.stats || {};
  const cur = d.domains.find((x) => x.key === TcmState.domain) || d.domains[0];

  const segs = d.domains.map((x) => ''
    + '<button class="tcm-seg' + (x.key === cur.key ? ' on' : '') + '" data-dom="'
    + esc(x.key) + '">' + esc(x.label) + '</button>').join('');

  const chips = cur.scenes.map((s) => ''
    + '<button class="tcm-chip st-' + esc(s.status) + '" data-scene="' + esc(s.id) + '">'
    + '<span class="dot"></span>' + esc(s.label) + '</button>').join('');

  const matrix = d.data_matrix.map((m) => ''
    + '<tr><td><b>' + esc(m.label) + '</b><div class="muted" style="font-size:12px">'
    + esc(m.formats) + '</div></td>'
    + '<td><span class="chip ' + (TCM_STATUS_CLS[m.state] || '') + '">'
    + esc(m.state) + '</span></td>'
    + '<td class="mono" style="font-size:12px">' + esc(m.path) + '</td>'
    + '<td style="font-size:12.5px">' + esc(m.note) + '<div class="muted" style="font-size:12px">缺：'
    + esc(m.needs) + '</div></td></tr>').join('');

  body.innerHTML = ''
    + '<div class="tcm-subsegs">' + segs + '</div>'
    + '<div class="tcm-chips">' + chips + '</div>'
    + '<div class="sub" style="text-align:center;margin:10px 0 4px">' + esc(cur.sub) + '</div>'
    + '<div class="sub" style="text-align:center;font-size:12.5px">'
    + '共 ' + st.scenes + ' 个场景 · 可用 ' + st.ready + ' / 部分可用 ' + st.partial
    + ' / 规划中 ' + st.plan + '</div>'
    + '<div id="tcm-scene"></div>'
    + '<div class="card" style="margin-top:16px"><h3 style="margin-top:0">七类数据接入</h3>'
    + '  <div class="tbl"><table><thead><tr><th>数据类型</th><th>状态</th><th>落在哪</th>'
    + '  <th>现状与缺口</th></tr></thead><tbody>' + matrix + '</tbody></table></div>'
    + '  <div class="sub" style="margin-top:8px">' + esc(d.disclaimer) + '</div>'
    + '</div>';

  $$('#view [data-dom]').forEach((b) => {
    b.onclick = () => { TcmState.domain = b.dataset.dom; TcmState.scene = null; renderHub(body); };
  });
  $$('#view [data-scene]').forEach((b) => {
    b.onclick = () => { TcmState.scene = b.dataset.scene; renderSceneBox(); };
  });
  if (TcmState.scene) renderSceneBox();
}

function renderSceneBox() {
  const box = $('#tcm-scene');
  const d = TcmState.data;
  if (!box || !d || !TcmState.scene) return;
  let s = null;
  d.domains.forEach((x) => x.scenes.forEach((y) => { if (y.id === TcmState.scene) s = y; }));
  if (!s) return;

  const st = s.status;
  const head = st === 'ready' ? '可用' : st === 'partial' ? '部分可用' : '规划中';
  const action = s.entry
    ? '<a class="btn sm" href="' + esc(s.entry) + '">进入 ' + esc(s.entry.replace('#/', '')) + '</a>'
    : '<span class="btn sm ghost" style="opacity:.5;cursor:default">暂无入口</span>';
  const needs = (s.needs || []).length
    ? '<div class="muted" style="margin-top:8px;font-size:12.5px">要做起来还缺：'
      + esc(s.needs.join('、')) + '</div>'
    : '';

  box.innerHTML = '<div class="card tcm-scene-card">'
    + '<div class="row" style="justify-content:space-between;align-items:flex-start">'
    + '  <div><h3 style="margin:0">' + esc(s.label)
    + ' <span class="chip ' + (TCM_STATUS_CLS[st] || '') + '">' + head + '</span></h3>'
    + '  <div class="sub" style="margin-top:6px">' + esc(s.note) + '</div>' + needs + '</div>'
    + '  <div>' + action + '</div>'
    + '</div></div>';
}

/* ---------------------------------------------------------------- 二、模型调用 */
function renderModels(body) {
  const m = TcmState.models;
  if (!m) { body.innerHTML = '<div class="empty">模型注册表读取失败</div>'; return; }
  const s = m.summary || {};
  const domLabel = {};
  (m.domains || []).forEach((d) => { domLabel[d.key] = d.label; });

  const kinds = [{ key: '', label: '全部' }].concat(s.kinds || []);
  const kindBtns = kinds.map((k) => ''
    + '<button class="tcm-chip kind' + (k.key === TcmState.kind ? ' on' : '')
    + '" data-kind="' + esc(k.key) + '">' + esc(k.label) + '</button>').join('');

  const rows = (m.slots || [])
    .filter((x) => !TcmState.kind || x.kind === TcmState.kind)
    .map((x) => ''
      + '<tr>'
      + '<td class="mono" style="font-size:12px">' + esc(x.id) + '</td>'
      + '<td><b>' + esc(x.name) + '</b>'
      + '<div class="muted" style="font-size:12px">' + esc(domLabel[x.domain] || x.domain)
      + ' · ' + esc(x.task) + '</div></td>'
      + '<td><span class="chip">' + esc(x.kind_label) + '</span></td>'
      + '<td><span class="chip ' + (TCM_STATUS_CLS[x.status] || '') + '">'
      + esc(x.status_label) + '</span></td>'
      + '<td class="mono" style="font-size:11.5px">' + esc(x.impl || '—') + '</td>'
      + '<td style="font-size:12px">' + esc(x.note || '')
      + ((x.needs || []).length
        ? '<div class="muted" style="font-size:11.5px">缺：' + esc(x.needs.join('、')) + '</div>'
        : '')
      + '</td></tr>').join('');

  const perDom = (s.by_domain || []).map((d) => ''
    + '<tr><td>' + esc(domLabel[d.domain] || d.domain) + '</td>'
    + '<td class="mono">' + d.slots + '</td>'
    + '<td><span class="chip ok">' + d.ready + '</span></td>'
    + '<td><span class="chip warn">' + d.partial + '</span></td>'
    + '<td><span class="chip err">' + d.plan + '</span></td></tr>').join('');

  body.innerHTML = ''
    + '<div class="tcm-stat-row">'
    + '  <div class="tcm-stat"><b>' + (s.total || 0) + '</b><span>模型槽位</span></div>'
    + '  <div class="tcm-stat ok"><b>' + (s.ready || 0) + '</b><span>可调</span></div>'
    + '  <div class="tcm-stat warn"><b>' + (s.partial || 0) + '</b><span>半可调</span></div>'
    + '  <div class="tcm-stat err"><b>' + (s.plan || 0) + '</b><span>未实现</span></div>'
    + '</div>'
    + '<div class="tcm-chips" style="margin:12px 0">' + kindBtns + '</div>'
    + '<div class="card"><h3 style="margin-top:0">槽位清单</h3>'
    + '  <div class="tbl"><table><thead><tr><th>ID</th><th>能力</th><th>类型</th>'
    + '  <th>状态</th><th>站内实现</th><th>说明</th></tr></thead><tbody>'
    + (rows || '<tr><td colspan="6" class="muted">无匹配</td></tr>')
    + '</tbody></table></div>'
    + '  <div class="sub" style="margin-top:8px">' + esc(s.disclaimer || '') + '</div>'
    + '</div>'
    + '<div class="card" style="margin-top:14px"><h3 style="margin-top:0">按域分布</h3>'
    + '  <div class="tbl"><table><thead><tr><th>能力域</th><th>槽位</th>'
    + '  <th>可调</th><th>半可调</th><th>未实现</th></tr></thead><tbody>' + perDom
    + '</tbody></table></div></div>';

  $$('#view [data-kind]').forEach((b) => {
    b.onclick = () => { TcmState.kind = b.dataset.kind; renderModels(body); };
  });
}

/* ---------------------------------------------------------------- 三、数据治理 */
function renderGov(body) {
  const g = TcmState.gov;
  if (!g) { body.innerHTML = '<div class="empty">治理策略读取失败</div>'; return; }
  const st = g.stats || {};

  const cards = (g.policies || []).map((p) => {
    const li = (arr) => (arr || []).map((x) => '<li>' + esc(x) + '</li>').join('');
    const riskCls = p.risk === 'high' ? 'err' : p.risk === 'medium' ? 'warn' : 'ok';
    return ''
      + '<div class="card tcm-gov-card">'
      + '<h3 style="margin:0 0 6px">' + esc(p.label)
      + ' <span class="chip ' + riskCls + '">' + esc(p.risk_label) + '</span></h3>'
      + '<div class="tcm-gov-grid">'
      + '  <div><h4>必须去掉的标识</h4><ul>' + li(p.phi) + '</ul></div>'
      + '  <div><h4>脱敏手段</h4><ul>' + li(p.deid) + '</ul></div>'
      + '  <div><h4>必填元数据</h4><ul>' + li(p.metadata_required) + '</ul></div>'
      + '  <div><h4>入库质控</h4><ul>' + li(p.qc_checks) + '</ul></div>'
      + '</div>'
      + '<div class="tcm-gov-meta">'
      + '<div><b>伦理</b> ' + esc(p.ethics) + '</div>'
      + '<div><b>存储</b> <code>' + esc(p.storage) + '</code></div>'
      + '<div><b>保留</b> ' + esc(p.retention) + '</div>'
      + (p.special ? '<div class="tcm-gov-warn"><b>注意</b> ' + esc(p.special) + '</div>' : '')
      + '</div></div>';
  }).join('');

  const lens = g.cross_checks || { items: [], title: '通用关卡' };
  const lensRows = (lens.items || []).map((x) => ''
    + '<tr><td><b>' + esc(x.k) + '</b></td><td>' + esc(x.q) + '</td>'
    + '<td class="muted" style="font-size:12px">' + esc(x.why) + '</td></tr>').join('');

  const principles = (g.principles || []).map((x) => '<li>' + esc(x) + '</li>').join('');

  body.innerHTML = ''
    + '<div class="tcm-stat-row">'
    + '  <div class="tcm-stat"><b>' + (st.total || 0) + '</b><span>数据类目</span></div>'
    + '  <div class="tcm-stat ok"><b>' + (st.governance_ready || 0) + '</b><span>规范齐备</span></div>'
    + '  <div class="tcm-stat err"><b>' + (st.high_risk || 0) + '</b><span>高敏感</span></div>'
    + '</div>'
    + '<div class="card" style="margin:14px 0"><h3 style="margin-top:0">四条治理原则</h3>'
    + '<ul class="tcm-plain">' + principles + '</ul></div>'
    + '<div class="card" style="margin-bottom:14px"><h3 style="margin-top:0">'
    + esc(lens.title) + '</h3>'
    + '<div class="tbl"><table><thead><tr><th>关卡</th><th>要回答的问题</th>'
    + '<th>为什么</th></tr></thead><tbody>' + lensRows + '</tbody></table></div></div>'
    + cards
    + '<div class="sub" style="margin-top:12px">' + esc(g.disclaimer || '') + '</div>';
}

/* ---------------------------------------------------------------- 四、成果与论文 */
function renderOutputs(body) {
  const o = TcmState.out;
  if (!o) { body.innerHTML = '<div class="empty">成果配置读取失败</div>'; return; }
  const st = o.stats || {};

  const assets = (o.asset_types || []).map((a) => ''
    + '<div class="card tcm-asset-card"><h3 style="margin:0 0 6px">' + esc(a.label) + '</h3>'
    + '<div class="sub" style="font-size:12.5px;margin-bottom:6px">' + esc(a.versioning) + '</div>'
    + '<h4>必填字段</h4><ul class="tcm-plain">'
    + (a.required || []).map((x) => '<li>' + esc(x) + '</li>').join('') + '</ul>'
    + '<div class="tcm-gov-warn"><b>为什么</b> ' + esc(a.why) + '</div></div>').join('');

  const tracks = (o.paper_tracks || []).map((t) => {
    const gs = t.guidelines.map((g) => ''
      + '<span class="chip" title="' + esc(g.note) + '">' + esc(g.name) + '</span>').join(' ');
    const js = t.journals.map((j) => '<span class="chip">' + esc(j) + '</span>').join(' ');
    return ''
      + '<div class="card tcm-track-card">'
      + '<h3 style="margin:0 0 4px">' + esc(t.label) + '</h3>'
      + '<div class="sub" style="font-size:12.5px;margin-bottom:8px">适用：'
      + esc(t.when) + '</div>'
      + '<h4>报告规范</h4><div class="tcm-chip-line">' + gs + '</div>'
      + '<h4>可选期刊（仅名称与范围，不含分区）</h4><div class="tcm-chip-line">' + js + '</div>'
      + '<h4>投稿前自查</h4><ul class="tcm-plain tcm-checklist">'
      + (t.checklist || []).map((x) => '<li>' + esc(x) + '</li>').join('') + '</ul>'
      + '<div class="tcm-gov-warn"><b>最容易踩的坑</b> ' + esc(t.pitfall) + '</div>'
      + '</div>';
  }).join('');

  body.innerHTML = ''
    + '<div class="tcm-stat-row">'
    + '  <div class="tcm-stat"><b>' + (st.asset_types || 0) + '</b><span>成果类型</span></div>'
    + '  <div class="tcm-stat"><b>' + (st.paper_tracks || 0) + '</b><span>论文路线</span></div>'
    + '  <div class="tcm-stat"><b>' + (st.journals || 0) + '</b><span>目标期刊</span></div>'
    + '  <div class="tcm-stat"><b>' + (st.guidelines || 0) + '</b><span>报告规范</span></div>'
    + '</div>'
    + '<h3 class="tcm-h3">成果登记</h3>'
    + '<div class="tcm-grid-3">' + assets + '</div>'
    + '<h3 class="tcm-h3">论文产出路线</h3>'
    + tracks
    + '<div class="card" style="margin-top:14px"><h3 style="margin-top:0">台账</h3>'
    + '<div class="sub" style="font-size:12.5px">存储：<code>' + esc(o.ledger.storage)
    + '</code> · ' + esc(o.ledger.why) + '</div>'
    + '<div class="tcm-gov-warn" style="margin-top:8px"><b>尚未实现</b> '
    + esc(o.ledger.not_implemented) + '</div></div>'
    + '<div class="sub" style="margin-top:12px">' + esc(o.disclaimer || '') + '</div>';
}
