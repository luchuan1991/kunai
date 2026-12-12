/* 血液透析知识增强工作台。
 *
 * 四个页签对应四类问题，顺序就是使用顺序：
 *   知识图谱 —— 库里到底有什么（先看边界，再提问）
 *   证据问答 —— 这个结论凭什么（每条结论带出处编号）
 *   选题与初稿 —— 从证据缺口倒推选题，再给大纲与骨架
 *   入库与维护 —— 新的指南/文献怎么进来（有出处的才收）
 *
 * 一条贯穿全页的规矩：**凡是没出处的，界面上不出现**。
 * 所以每个三元组都显示〔S1〕这样的来源编号，每个来源都标「待核对 / 已核对」，
 * 让用户一眼看出哪些话能直接写进论文、哪些必须先回原文查。
 */
'use strict';

const HdState = {
  tab: 'graph',
  ov: null,
  graph: null,
  seed: '',          // 当前子图的中心实体
  hops: 1,
  q: '',
  ans: null,
  topics: null,
  topic: null,       // 选中的选题对象
  outline: null,
  draft: null,
  ev: null,
  busy: false,
};

const HD_TABS = [
  { k: 'graph', label: '知识图谱' },
  { k: 'ask', label: '证据问答' },
  { k: 'paper', label: '选题与初稿' },
  { k: 'ingest', label: '入库与维护' },
];

const HD_LEVEL_CN = {
  guideline: '指南', systematic: '系统评价', rct: 'RCT',
  cohort: '队列', mechanism: '机制', expert: '专家经验',
};

async function hdApi(path, opts) {
  const res = await fetch(path, opts);
  let data = null;
  try { data = await res.json(); } catch (e) { data = null; }
  if (!res.ok) {
    const msg = (data && (data.detail || data.error)) || res.statusText;
    const err = new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
    err.status = res.status;
    throw err;
  }
  return data;
}

Pages.hd = function (view) {
  setTitle('透析知识库', '<a href="#/">科研工作台</a> / 透析知识库', null);
  view.onclick = null;
  view.innerHTML = '<div class="empty">正在读取知识库…</div>';
  hdLoad(view);
};

async function hdLoad(view) {
  try {
    HdState.ov = await hdApi('/api/hd/overview');
  } catch (e) {
    view.innerHTML = '<div class="card"><b>知识库不可用</b>'
      + '<div class="sub" style="margin-top:6px">' + esc(e.message) + '</div>'
      + '<div class="hint">若刚改过 webapp/content/kg/ 下的 JSON，可在「入库与维护」里点重载。</div></div>';
    return;
  }
  hdRender(view);
}

function hdRender(view) {
  const tabs = HD_TABS.map((t) => '<button class="tcm-seg' + (t.k === HdState.tab ? ' on' : '')
    + '" data-tab="' + esc(t.k) + '">' + esc(t.label) + '</button>').join('');
  const s = (HdState.ov && HdState.ov.stats) || {};
  view.innerHTML = '<div class="tcm-hero">'
    + '<h1 style="margin:0;font-size:21px">血液透析知识库</h1>'
    + '<div class="sub" style="margin-top:6px">证据可溯源的领域知识 · 图谱 '
    + (s.nodes || 0) + ' 个实体 / ' + (s.edges || 0) + ' 条关系 / '
    + (s.sources || 0) + ' 个来源</div>'
    + '<div class="tcm-segs" id="hd-tabs" style="margin-top:14px">' + tabs + '</div>'
    + '</div><div id="hd-body"></div>';
  view.querySelectorAll('#hd-tabs [data-tab]').forEach((b) => {
    b.onclick = () => { HdState.tab = b.dataset.tab; hdRender(view); };
  });
  const body = view.querySelector('#hd-body');
  if (HdState.tab === 'graph') { hdGraphTab(body); return; }
  if (HdState.tab === 'ask') { hdAskTab(body); return; }
  if (HdState.tab === 'paper') { hdPaperTab(body); return; }
  hdIngestTab(body);
}

/* ---------------------------------------------------------------- 图谱 */
async function hdGraphTab(host) {
  host.innerHTML = '<div class="card"><div class="empty">正在取子图…</div></div>';
  try {
    const q = '/api/hd/graph?hops=' + HdState.hops
      + (HdState.seed ? '&seed=' + encodeURIComponent(HdState.seed) : '');
    HdState.graph = await hdApi(q);
  } catch (e) {
    host.innerHTML = '<div class="card"><b>子图读取失败</b><div class="sub">' + esc(e.message) + '</div></div>';
    return;
  }
  const g = HdState.graph;
  const tips = (HdState.ov.by_evidence || []).map((x) => '<span class="chip">'
    + esc(x.cn) + ' ' + x.count + '</span>').join(' ');
  host.innerHTML = '<div class="card tight">'
    + '<div class="row spread"><b>' + (HdState.seed ? '以「' + esc(HdState.seed) + '」为中心' : '全库概览（度数最高的实体）')
    + ' · ' + g.stats.nodes + ' 节点 / ' + g.stats.links + ' 关系</b>'
    + '<span class="sub">点节点看定义并继续展开</span></div>'
    + '<div class="hd-tools">'
    + '<input class="search" id="hd-seed" placeholder="输入实体名，如 内瘘狭窄 / PTA / 通路血流量" value="' + esc(HdState.seed) + '">'
    + '<select id="hd-hops"><option value="1"' + (HdState.hops === 1 ? ' selected' : '') + '>1 跳</option>'
    + '<option value="2"' + (HdState.hops === 2 ? ' selected' : '') + '>2 跳</option></select>'
    + '<button class="btn sm" id="hd-go">展开</button>'
    + '<button class="btn sm ghost" id="hd-reset">回到全库</button>'
    + '</div>'
    + '<div class="hint" style="margin-top:6px">红线＝指南级证据，灰线＝其他层级。'
    + '证据分布：' + tips + '</div>'
    + '<div class="hd-canvas" id="hd-canvas"></div>'
    + '<div id="hd-nodeinfo"></div>'
    + '</div>';
  hdDrawGraph(host.querySelector('#hd-canvas'), g);
  host.querySelector('#hd-go').onclick = () => {
    HdState.seed = (host.querySelector('#hd-seed').value || '').trim();
    HdState.hops = Number(host.querySelector('#hd-hops').value) || 1;
    hdGraphTab(host);
  };
  host.querySelector('#hd-reset').onclick = () => {
    HdState.seed = ''; HdState.hops = 1; hdGraphTab(host);
  };
  host.querySelector('#hd-seed').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') host.querySelector('#hd-go').click();
  });
}

/* 自写圆环分层布局：不引第三方图库。
 * 节点按 BFS 深度分环，同环节点均分角度；边上标关系名。
 * 200 个节点以内这个画法足够看清结构，且不会因为加载 js 库失败而白屏。 */
function hdDrawGraph(box, g) {
  if (!box) return;
  if (!g.nodes.length) { box.innerHTML = '<div class="empty">没有可展示的节点</div>'; return; }
  const W = 720, H = 420, CX = W / 2, CY = H / 2;
  const byDepth = {};
  g.nodes.forEach((n) => { (byDepth[n.depth] = byDepth[n.depth] || []).push(n); });
  const pos = {};
  Object.keys(byDepth).forEach((d) => {
    const list = byDepth[d];
    const radius = Number(d) === 0 ? 0 : 70 + (Number(d) - 1) * 110;
    list.forEach((n, i) => {
      const ang = (Math.PI * 2 * i) / Math.max(1, list.length) - Math.PI / 2;
      pos[n.id] = { x: CX + radius * Math.cos(ang), y: CY + radius * Math.sin(ang) };
    });
  });
  const links = g.links.filter((l) => pos[l.source] && pos[l.target]).map((l) => {
    const a = pos[l.source], b = pos[l.target];
    return '<line x1="' + a.x.toFixed(1) + '" y1="' + a.y.toFixed(1) + '" x2="' + b.x.toFixed(1)
      + '" y2="' + b.y.toFixed(1) + '" stroke="' + esc(l.color) + '" stroke-width="'
      + (l.level === 'guideline' ? 1.6 : 1) + '" opacity="0.55"><title>' + esc(l.rel_cn)
      + '（' + esc(HD_LEVEL_CN[l.level] || l.level) + ' · ' + esc(l.source_doc) + '）</title></line>';
  }).join('');
  const nodes = g.nodes.map((n) => {
    const p = pos[n.id];
    const r = Math.max(7, Math.min(18, n.size / 2));
    return '<g class="hd-node" data-id="' + esc(n.id) + '" style="cursor:pointer">'
      + '<circle cx="' + p.x.toFixed(1) + '" cy="' + p.y.toFixed(1) + '" r="' + r
      + '" fill="' + esc(n.color) + '" fill-opacity="0.9" stroke="#fff" stroke-width="1.5"></circle>'
      + '<text x="' + p.x.toFixed(1) + '" y="' + (p.y + r + 11).toFixed(1)
      + '" text-anchor="middle" font-size="10.5" fill="#334">' + esc(n.name) + '</text></g>';
  }).join('');
  box.innerHTML = '<svg viewBox="0 0 ' + W + ' ' + H + '" style="width:100%;height:auto">'
    + links + nodes + '</svg>';
  const info = box.parentElement.querySelector('#hd-nodeinfo');
  box.querySelectorAll('.hd-node').forEach((el) => {
    el.onclick = () => {
      const n = g.nodes.find((x) => x.id === el.dataset.id);
      if (!n) return;
      const rel = g.links.filter((l) => l.source === n.id || l.target === n.id);
      if (info) {
        info.innerHTML = '<div class="hd-info"><b>' + esc(n.name) + '</b>'
          + '<span class="chip">' + esc(n.type_cn) + '</span>'
          + '<div class="sub" style="margin-top:6px">' + esc(n.definition || '（无定义）') + '</div>'
          + (rel.length ? '<div class="hint" style="margin-top:8px">直接关系 ' + rel.length + ' 条：'
            + rel.slice(0, 10).map((l) => {
              const other = l.source === n.id ? l.target : l.source;
              const on = g.nodes.find((x) => x.id === other);
              const dir = l.source === n.id ? '→' : '←';
              return '<span class="chip">' + esc(dir + ' ' + l.rel_cn + ' ' + (on ? on.name : other)) + '</span>';
            }).join(' ') + '</div>' : '')
          + '<div class="row" style="margin-top:8px;gap:6px">'
          + '<button class="btn sm ghost" id="hd-expand">以它为中心展开</button></div></div>';
        const b = info.querySelector('#hd-expand');
        if (b) b.onclick = () => { HdState.seed = n.name; hdGraphTab(box.closest('#hd-body')); };
      }
    };
  });
}

/* ---------------------------------------------------------------- 问答 */
function hdAskTab(host) {
  const a = HdState.ans;
  host.innerHTML = '<div class="card">'
    + '<div class="row spread"><b>证据溯源问答</b><span class="sub">只答库里有出处的部分</span></div>'
    + '<div class="hd-ask"><textarea id="hd-q" rows="2" placeholder="例如：内瘘狭窄怎么治疗？通路血流量低于多少要干预？抗血小板能预防血栓吗？">'
    + esc(HdState.q) + '</textarea>'
    + '<div class="row" style="gap:8px;margin-top:8px">'
    + '<button class="btn sm" id="hd-ask-go">提问</button>'
    + '<label class="hint" style="display:flex;align-items:center;gap:5px">'
    + '<input type="checkbox" id="hd-use-llm"' + (HdState.useLlm === false ? '' : ' checked') + '> 用大模型组织语言（关掉则给原始证据句）</label>'
    + '</div>'
    + '<div class="hint" style="margin-top:6px">模型不可用时会自动降级为证据原文，不会编答案。</div>'
    + '<div id="hd-ans" style="margin-top:12px">' + hdAnsHtml(a) + '</div></div>';

  host.querySelector('#hd-ask-go').onclick = async () => {
    const q = (host.querySelector('#hd-q').value || '').trim();
    if (!q) { toast('先写一句问题', true); return; }
    HdState.q = q;
    HdState.useLlm = !!host.querySelector('#hd-use-llm').checked;
    const box = host.querySelector('#hd-ans');
    box.innerHTML = '<div class="empty">检索中…</div>';
    try {
      HdState.ans = await hdApi('/api/hd/ask', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: q, use_llm: HdState.useLlm, hops: 1 }),
      });
      box.innerHTML = hdAnsHtml(HdState.ans);
    } catch (e) {
      box.innerHTML = '<div class="note err">' + esc(e.message) + '</div>';
    }
  };
}

function hdAnsHtml(a) {
  if (!a) {
    return '<div class="hd-empty">还没有提问。先问一个库内能回答的问题，例如「内瘘狭窄怎么治疗」。</div>';
  }
  const modeChip = a.mode === 'llm' ? '<span class="chip ok">大模型 + 证据</span>'
    : a.mode === 'evidence_only' ? '<span class="chip">证据原文（未用模型）</span>'
    : '<span class="chip err">无证据</span>';
  const warn = (a.unverified_numbers || []).length
    ? '<div class="note warn" style="margin-top:8px"><b>答案里出现了证据中没有的数字：</b>'
      + esc(a.unverified_numbers.join('、')) + '。不要直接采用，请回原文核对或删除。 </div>'
    : '';
  const lowLlm = a.warning ? '<div class="hint" style="margin-top:6px">模型降级原因：' + esc(a.warning) + '</div>' : '';
  const ents = (a.entities || []).map((e) => '<span class="chip">' + esc(e.name)
    + '·' + esc(e.type_cn) + '</span>').join(' ');
  const cites = (a.citations || []).map((c) => '<li><b>[' + esc(c.id) + ']</b> ' + esc(c.title)
    + (c.org ? '，' + esc(c.org) : '') + (c.year ? ' ' + c.year : '')
    + (c.locator ? '，' + esc(c.locator) : '')
    + (c.verified ? ' <span class="chip ok">已核对</span>'
      : ' <span class="chip warn">条目待核对</span>')
    + (c.note ? '<div class="hint">' + esc(c.note) + '</div>' : '') + '</li>').join('');
  const triples = (a.triples || []).map((t) => '<tr><td>' + esc(t.sentence) + '</td><td>'
    + esc(HD_LEVEL_CN[t.evidence_level] || t.evidence_level) + '</td><td>[' + esc(t.source) + ']</td></tr>').join('');
  return '<div class="hd-ans">'
    + '<div class="row" style="gap:6px;align-items:center">' + modeChip
    + '<span class="hint">命中 ' + (a.stats ? a.stats.entities : 0) + ' 个实体 · '
    + (a.stats ? a.stats.edges : 0) + ' 条关系 · ' + (a.stats ? a.stats.sources : 0) + ' 个来源</span></div>'
    + (ents ? '<div style="margin-top:6px">' + ents + '</div>' : '')
    + '<div class="hd-answer">' + hdMd(a.answer) + '</div>' + warn + lowLlm
    + (cites ? '<div style="margin-top:10px"><b style="font-size:12.5px">来源</b><ul class="hd-cites">' + cites + '</ul></div>' : '')
    + (triples ? '<details style="margin-top:8px"><summary class="hint">查看证据三元组（'
      + a.triples.length + ' 条）</summary><div class="tbl"><table><thead><tr>'
      + '<th>结论</th><th>证据等级</th><th>出处</th></tr></thead><tbody>' + triples
      + '</tbody></table></div></details>' : '')
    + '<div class="hint" style="margin-top:8px">' + esc(a.disclaimer || '') + '</div></div>';
}

/* 极简 markdown：只处理加粗、行内代码与无序列表。
 * 引第三方 md 库会把 XSS 面打开，而这里的输入只来自我们自己的后端。 */
function hdMd(text) {
  const safe = esc(text || '');
  return safe
    .replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .split(/\n{2,}/).map((para) => {
      const lines = para.split('\n');
      if (lines.every((l) => /^\s*[-•]/.test(l) || !l.trim())) {
        return '<ul>' + lines.filter((l) => l.trim())
          .map((l) => '<li>' + l.replace(/^\s*[-•]\s*/, '') + '</li>').join('') + '</ul>';
      }
      return '<p>' + lines.join('<br>') + '</p>';
    }).join('');
}

/* ------------------------------------------------------------ 选题与初稿 */
async function hdPaperTab(host) {
  host.innerHTML = '<div class="card"><div class="empty">正在从证据缺口推选题…</div></div>';
  try {
    HdState.topics = await hdApi('/api/hd/topics?limit=8');
  } catch (e) {
    host.innerHTML = '<div class="card"><b>选题读取失败</b><div class="sub">' + esc(e.message) + '</div></div>';
    return;
  }
  const list = (HdState.topics.topics || []).map((t) => {
    const on = HdState.topic && HdState.topic.title === t.title ? ' on' : '';
    return '<button class="hd-topic' + on + '" data-title="' + esc(t.title) + '">'
      + '<div class="row spread"><b>' + esc(t.title) + '</b>'
      + '<span class="chip">' + esc(t.kind_cn) + '</span></div>'
      + '<div class="hd-scores"><span>可行性 <b>' + t.feasibility + '</b></span>'
      + '<span>新颖度 <b>' + t.novelty + '</b></span>'
      + '<span class="sub">' + esc(t.design) + '</span></div></button>';
  }).join('');

  host.innerHTML = '<div class="card tight">'
    + '<div class="row spread"><b>选题候选</b><span class="sub">'
    + (HdState.topics.stats ? HdState.topics.stats.candidates : 0)
    + ' 个候选，按「可行性＋新颖度」排序，同一模板最多两条</span></div>'
    + '<div class="hint" style="margin-top:4px">' + esc(HdState.topics.note || '') + '</div>'
    + '<div class="hd-topics">' + (list || '<div class="empty">库内证据太少，暂无可推选题</div>') + '</div>'
    + '</div><div id="hd-paper-body"></div>';

  host.querySelectorAll('[data-title]').forEach((b) => {
    b.onclick = () => {
      const t = (HdState.topics.topics || []).find((x) => x.title === b.dataset.title);
      HdState.topic = t || null;
      HdState.outline = null; HdState.draft = null;
      hdPaperTab(host);
    };
  });
  if (HdState.topic) hdRenderTopic(host.querySelector('#hd-paper-body'));
}

function hdRenderTopic(host) {
  const t = HdState.topic;
  if (!host || !t) return;
  const anchors = (t.anchors || []).map((a) => '<li>' + esc(a.sentence)
    + ' <span class="chip">[' + esc(a.source) + ']</span>'
    + (a.verified ? '' : ' <span class="chip warn">待核</span>') + '</li>').join('');
  const gaps = (t.gaps || []).map((g) => '<li>' + esc(g) + '</li>').join('');
  const data = (t.data_needed || []).map((d) => '<li>' + esc(d) + '</li>').join('');
  const secs = HdState.outline ? (HdState.outline.sections || []).map((s) => ''
    + '<div class="hd-sec"><div class="row spread"><b>' + esc(s.name) + '</b>'
    + '<span class="sub">' + esc(s.words) + '</span></div>'
    + '<ul>' + (s.asks || []).map((x) => '<li>' + esc(x) + '</li>').join('') + '</ul>'
    + ((s.evidence || []).length ? '<div class="hint">可用来源：' + s.evidence.map((e) => '[' + esc(e) + ']').join(' ') + '</div>' : '')
    + '</div>').join('') : '';

  host.innerHTML = '<div class="card">'
    + '<div class="row spread"><b>' + esc(t.title) + '</b>'
    + '<span class="chip">' + esc(t.kind_cn) + '</span></div>'
    + '<div class="sub" style="margin-top:6px">' + esc(t.why) + '</div>'
    + '<div class="hd-grid">'
    + '<div><b>设计</b><div class="sub">' + esc(t.design) + '</div>'
    + '<b style="display:block;margin-top:8px">目标期刊</b><div class="sub">'
    + (t.journals || []).map((j) => '<span class="chip">' + esc(j) + '</span>').join(' ') + '</div></div>'
    + '<div><b>需要的数据</b><ul class="hd-ul">' + data + '</ul></div>'
    + '<div><b>证据锚点</b><ul class="hd-ul">' + (anchors || '<li class="sub">库内暂无</li>') + '</ul></div>'
    + '<div><b>动笔前必须补</b><ul class="hd-ul">' + (gaps || '<li class="sub">—</li>') + '</ul></div>'
    + '</div>'
    + '<div class="row" style="gap:8px;margin-top:10px">'
    + '<button class="btn sm" id="hd-do-outline">生成结构大纲</button>'
    + '<button class="btn sm ghost" id="hd-do-draft">生成投稿初稿</button>'
    + '<button class="btn sm ghost" id="hd-do-ev">导出证据汇总</button>'
    + '</div>'
    + '<div id="hd-outline">' + secs + '</div>'
    + '<div id="hd-draft"></div></div>';

  host.querySelector('#hd-do-outline').onclick = async () => {
    try {
      HdState.outline = await hdApi('/api/hd/outline', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ topic_title: t.title }),
      });
      hdRenderTopic(host);
    } catch (e) { toast(e.message, true); }
  };
  host.querySelector('#hd-do-draft').onclick = async () => {
    const box = host.querySelector('#hd-draft');
    box.innerHTML = '<div class="empty">生成中…</div>';
    try {
      HdState.draft = await hdApi('/api/hd/draft', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ topic_title: t.title }),
      });
      box.innerHTML = '<div class="card tight" style="margin-top:10px">'
        + '<div class="row spread"><b>投稿初稿骨架</b>'
        + '<span class="sub">' + HdState.draft.stats.placeholders + ' 处待填 · '
        + HdState.draft.stats.citations + ' 个引用位</span></div>'
        + '<div class="row" style="gap:8px;margin:8px 0">'
        + '<button class="btn sm" id="hd-copy">复制 Markdown</button>'
        + '<button class="btn sm ghost" id="hd-dl">下载 .md</button></div>'
        + '<pre class="hd-pre">' + esc(HdState.draft.markdown) + '</pre>'
        + '<div class="hint">' + esc(HdState.draft.disclaimer) + '</div></div>';
      box.querySelector('#hd-copy').onclick = () => {
        if (navigator.clipboard) {
          navigator.clipboard.writeText(HdState.draft.markdown)
            .then(() => toast('已复制')).catch(() => toast('复制失败', true));
        } else { toast('当前浏览器不支持剪贴板', true); }
      };
      box.querySelector('#hd-dl').onclick = () => {
        const day = new Date().toISOString().slice(0, 10).replace(/-/g, '');
        const blob = new Blob([HdState.draft.markdown], { type: 'text/markdown;charset=utf-8' });
        const a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = '投稿初稿_' + t.kind_cn + '_' + day + '.md';
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 3000);
      };
    } catch (e) { box.innerHTML = '<div class="note err">' + esc(e.message) + '</div>'; }
  };
  host.querySelector('#hd-do-ev').onclick = async () => {
    const names = (t.anchors || []).map((a) => a.sentence);
    try {
      HdState.ev = await hdApi('/api/hd/evidence');
      const rows = (HdState.ev.rows || []).slice(0, 40).map((r) => '<tr>'
        + '<td>' + esc(r.sentence) + '</td>'
        + '<td>' + esc(HD_LEVEL_CN[r.evidence_level] || r.evidence_level) + '</td>'
        + '<td>[' + esc(r.source.id) + '] ' + esc(r.source.title) + '</td>'
        + '<td>' + (r.verified ? '已核对' : '待核对') + '</td>'
        + '<td>' + esc(r.usable_for) + '</td></tr>').join('');
      host.querySelector('#hd-outline').insertAdjacentHTML('beforeend',
        '<div class="card tight" style="margin-top:10px"><b>证据汇总（前 40 条，按证据等级排序）</b>'
        + '<div class="hint">共 ' + HdState.ev.stats.rows + ' 条；' + HdState.ev.stats.unverified
        + ' 条出处待核对。锚点句：' + names.length + ' 条</div>'
        + '<div class="tbl"><table><thead><tr><th>结论</th><th>等级</th><th>出处</th><th>核</th><th>可用于</th></tr></thead>'
        + '<tbody>' + rows + '</tbody></table></div></div>');
    } catch (e) { toast(e.message, true); }
  };
}

/* ------------------------------------------------------------ 入库与维护 */

/* 核对状态：三个数必须分开显示。
 *
 * 「来源已核 4 个」最容易被读成「证据都核实了」，而它连一条关系都没证明。
 * 所以关系数单独一行且给分母；下面给「先核这几条」的名单（按度数排，核一条覆盖最广），
 * 点一下就把三元组填进表单——只显示 0/69 而不给下手的地方，等于逼人去用 API。 */
function hdVerifyHtml(v) {
  const vt = v || {};
  const n = (a, b) => (a || 0) + '/' + (b || 0);
  const edgeLabel = (e) => esc(e.head_name) + ' <span class="chip">' + esc(e.rel_cn) + '</span> '
    + esc(e.tail_name);
  const rows = (vt.pending_edge_sample || []).map((e) => '<tr>'
    + '<td>' + edgeLabel(e) + '</td>'
    + '<td>[' + esc(e.source) + '] ' + esc(HD_LEVEL_CN[e.level] || e.level) + '</td>'
    + '<td><button class="btn sm ghost" data-ck="1" data-h="' + esc(e.head)
    + '" data-r="' + esc(e.rel) + '" data-t="' + esc(e.tail) + '">核这条</button></td>'
    + '</tr>').join('');
  /* 出处存疑单独成块：这类边核也核不出来——指南不写队列指标与机制实验，
     贴它的引文永远对不上。混进待核清单会让人白翻一遍 164 页 PDF。 */
  const mm = vt.level_mismatch || [];
  const dc = vt.level_mismatch_by_decision || {};
  const dcTxt = [
    dc.adopt_primary ? '补原始研究 ' + dc.adopt_primary : '',
    dc.degrade ? '降级 ' + dc.degrade : '',
    dc.drop ? '删除 ' + dc.drop : '',
    dc.unplanned ? '未定 ' + dc.unplanned : '',
  ].filter(Boolean).join(' · ');
  const mmRows = mm.slice(0, 8).map((m) => '<tr>'
    + '<td>' + edgeLabel(m) + '</td>'
    + '<td>' + esc(HD_LEVEL_CN[m.edge_level] || m.edge_level) + ' / 来源是'
    + esc(HD_LEVEL_CN[m.source_level] || m.source_level) + ' [' + esc(m.source) + ']</td>'
    + '<td><span class="chip">' + esc(m.decision_label || '待定') + '</span>'
    + ((m.candidates || []).length
      ? '<span class="chip ok">候选 ' + m.candidates.length + ' 篇</span>' : '')
    + (m.fix_why ? '<div class="hint">' + esc(m.fix_why) + '</div>' : '') + '</td>'
    + '</tr>').join('');
  const mmBlock = mm.length ? '<div class="note err" style="margin-top:10px">'
    + '<b>出处与等级不符 ' + mm.length + ' 条</b>——先改出处，别急着核。'
    + '指南不会报告「PLR 预测通路失功」这类队列指标，也不做剪切力实验；'
    + '拿指南原文去对，对不上不是因为它错，而是因为出处写错了。'
    + (dcTxt ? '<div class="hint" style="margin-top:4px">建议处置：' + esc(dcTxt)
      + '（需你确认，不是结论）</div>' : '')
    + '<div class="tbl" style="margin-top:8px"><table><thead><tr><th>关系</th>'
    + '<th>该边 / 来源</th><th>处置</th></tr></thead><tbody>' + mmRows + '</tbody></table></div>'
    + (mm.length > mmRows.length ? '<div class="hint">仅列前 ' + mmRows.length + ' 条</div>' : '')
    + '</div>' : '';
  return '<div class="card">'
    + '<div class="row spread"><b>核对状态</b><span class="sub">三个数不是一回事</span></div>'
    + '<div class="hint" style="margin-top:6px">'
    + '书目已核 <b>' + n(vt.bib_verified, vt.literature_sources) + '</b>（刊名/年/卷期/DOI 对得上）· '
    + '来源引文已核 <b>' + n(vt.content_checked, vt.literature_sources) + '</b>'
    + '（这篇文献里至少一句原文被贴进来对过）· '
    + '关系已核 <b>' + n(vt.checked_edges, vt.edges_total) + '</b>（逐条对过）</div>'
    + '<div class="note warn" style="margin-top:8px">来源引文已核<b>不能</b>推出该来源下任何一条'
    + '关系已核。一个来源常挂几十条关系，贴一句话就给全部盖章，等于宣布你没读过的条目也核实了。'
    + '投稿前要的是第三个数。</div>'
    + mmBlock
    + (rows ? '<div style="margin-top:10px"><b style="font-size:12.5px">先核这几条（按影响面排序）</b>'
      + '<div class="hint">已排除出处存疑的边</div>'
      + '<div class="tbl"><table><thead><tr><th>关系</th><th>来源</th><th></th></tr></thead>'
      + '<tbody>' + rows + '</tbody></table></div></div>' : '')
    + '<div class="hd-form" style="margin-top:10px">'
    + '<div class="hd-f"><label>头实体</label><input id="hd-v-head" placeholder="id 或库内名字"></div>'
    + '<div class="hd-f"><label>关系</label><input id="hd-v-rel" placeholder="如 TREATED_BY"></div>'
    + '<div class="hd-f"><label>尾实体</label><input id="hd-v-tail" placeholder="id 或库内名字"></div>'
    + '<div class="hd-f"><label>条目定位</label><input id="hd-v-loc" placeholder="如 Guideline 4.1"></div>'
    + '</div>'
    + '<div style="margin-top:8px"><label class="hint">原文引文（≥20 字，须能支撑这条关系）</label>'
    + '<textarea id="hd-v-quote" rows="2" placeholder="粘该条目的原句，不要转述"></textarea></div>'
    + '<div class="row" style="gap:8px;margin-top:8px">'
    + '<button class="btn sm" id="hd-v-do">登记这条核对</button>'
    + '<button class="btn sm ghost" id="hd-v-sheet">导出核对清单（共 '
    + (vt.edges_total || 0) + ' 条）</button></div>'
    + '<div id="hd-v-out" style="margin-top:8px"></div>'
    + '</div>';
}

function hdIngestTab(host) {
  const s = (HdState.ov && HdState.ov.stats) || {};
  const warns = ((HdState.ov && HdState.ov.warnings) || []);
  host.innerHTML = hdVerifyHtml(HdState.ov && HdState.ov.verification)
    + '<div class="card">'
    + '<div class="row spread"><b>导入指南 / 文献</b><span class="sub">写入用户层，不动种子库</span></div>'
    + '<div class="hint" style="margin-top:6px">'
    + '当前：实体 ' + (s.nodes || 0) + ' · 关系 ' + (s.edges || 0)
    + ' · 用户层新增 ' + (s.user_edges || 0) + ' 条关系。'
    + '写入落在 <code>var/kg/hd_user.json</code>，删掉即可复原。</div>'
    + '<div class="hd-form">'
    + '<div class="hd-f"><label>来源编号 *</label><input id="hd-s-id" placeholder="如 S6（不得与已有重复）"></div>'
    + '<div class="hd-f"><label>标题 *</label><input id="hd-s-title" placeholder="作者/机构. 标题. 期刊 年份;卷(期):页"></div>'
    + '<div class="hd-f"><label>机构</label><input id="hd-s-org" placeholder="如 KDIGO / 中华医学会"></div>'
    + '<div class="hd-f"><label>年份</label><input id="hd-s-year" type="number" placeholder="2024"></div>'
    + '<div class="hd-f"><label>证据等级</label><select id="hd-s-level">'
    + '<option value="guideline">指南/共识</option><option value="systematic">系统评价</option>'
    + '<option value="rct">随机对照</option><option value="cohort" selected>队列</option>'
    + '<option value="mechanism">机制</option><option value="expert">专家经验</option></select></div>'
    + '<div class="hd-f"><label>定位</label><input id="hd-s-loc" placeholder="卷(期):页 或 指南条目号"></div>'
    + '</div>'
    + '<label class="hint" style="display:flex;gap:6px;align-items:center;margin-top:8px">'
    + '<input type="checkbox" id="hd-s-verified"> 我已按原文核对出处条目（不勾则标「待核」）</label>'
    + '<div style="margin-top:10px"><label class="hint">三元组（JSON 数组，每项 [头实体, 关系, 尾实体]）</label>'
    + '<textarea id="hd-s-triples" rows="4" placeholder=\'[["内瘘狭窄","TREATED_BY","药物涂层球囊"]]\'></textarea></div>'
    + '<div style="margin-top:8px"><label class="hint">或粘贴原文（走规则抽取，需同句出现两个库内实体）</label>'
    + '<textarea id="hd-s-text" rows="3" placeholder="……原文段落……"></textarea></div>'
    + '<div class="row" style="gap:8px;margin-top:10px">'
    + '<button class="btn sm" id="hd-do-ingest">导入</button>'
    + '<button class="btn sm ghost" id="hd-do-reload">重载 JSON</button>'
    + '<button class="btn sm ghost" id="hd-do-cypher">导出 Cypher</button></div>'
    + '<div id="hd-ingest-out" style="margin-top:10px"></div>'
    + '</div>'
    + (warns.length ? '<div class="note warn" style="margin-top:10px"><b>载入告警（'
      + warns.length + '）</b><ul class="hd-ul">' + warns.map((w) => '<li>' + esc(w) + '</li>').join('') + '</ul></div>' : '')
    + '</div>';

  host.querySelectorAll('[data-ck]').forEach((b) => {
    b.onclick = () => {
      host.querySelector('#hd-v-head').value = b.dataset.h;
      host.querySelector('#hd-v-rel').value = b.dataset.r;
      host.querySelector('#hd-v-tail').value = b.dataset.t;
      host.querySelector('#hd-v-quote').focus();
    };
  });
  host.querySelector('#hd-v-do').onclick = async () => {
    const out = host.querySelector('#hd-v-out');
    const body = {
      head: (host.querySelector('#hd-v-head').value || '').trim(),
      rel: (host.querySelector('#hd-v-rel').value || '').trim(),
      tail: (host.querySelector('#hd-v-tail').value || '').trim(),
      locator: (host.querySelector('#hd-v-loc').value || '').trim(),
      quote: (host.querySelector('#hd-v-quote').value || '').trim(),
    };
    out.innerHTML = '<div class="empty">登记中…</div>';
    try {
      const r = await hdApi('/api/hd/edge-verify', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const vt = r.verification || {};
      HdState.ov = await hdApi('/api/hd/overview');
      hdIngestTab(host);          // 重画：名单里要去掉刚核过的那条
      host.querySelector('#hd-v-out').innerHTML = '<div class="note ok">已登记：'
        + esc(r.edge.head) + ' —' + esc(r.edge.rel) + '→ ' + esc(r.edge.tail)
        + '。关系已核 ' + (vt.checked_edges || 0) + '/' + (vt.edges_total || 0) + '。'
        + '（来源已核 <b>不能</b>推出关系已核，见上方说明）</div>';
    } catch (e) {
      out.innerHTML = '<div class="note err">' + esc(e.message) + '</div>';
    }
  };

  host.querySelector('#hd-v-sheet').onclick = async () => {
    const out = host.querySelector('#hd-v-out');
    try {
      const r = await hdApi('/api/hd/review-sheet');
      const blob = new Blob([r.markdown], { type: 'text/markdown;charset=utf-8' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = r.filename || '逐条核对清单.md';
      document.body.appendChild(a);
      a.click();
      setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 0);
      out.innerHTML = '<div class="note">已导出 ' + r.stats.edges + ' 条关系'
        + '（其中出处存疑 ' + r.stats.mismatch + ' 条）。表里引文列为空——那一列只能由'
        + '读原文的人填。</div>';
    } catch (e) {
      out.innerHTML = '<div class="note err">' + esc(e.message) + '</div>';
    }
  };
  host.querySelector('#hd-do-ingest').onclick = async () => {
    const out = host.querySelector('#hd-ingest-out');
    const source = {
      id: (host.querySelector('#hd-s-id').value || '').trim(),
      title: (host.querySelector('#hd-s-title').value || '').trim(),
      org: (host.querySelector('#hd-s-org').value || '').trim(),
      year: Number(host.querySelector('#hd-s-year').value) || undefined,
      locator: (host.querySelector('#hd-s-loc').value || '').trim(),
      type: host.querySelector('#hd-s-level').value,
      evidence_level: host.querySelector('#hd-s-level').value,
      verified: !!host.querySelector('#hd-s-verified').checked,
    };
    const rawTriples = (host.querySelector('#hd-s-triples').value || '').trim();
    const text = (host.querySelector('#hd-s-text').value || '').trim();
    let triples = null;
    if (rawTriples) {
      try { triples = JSON.parse(rawTriples); } catch (e) {
        out.innerHTML = '<div class="note err">三元组不是合法 JSON：' + esc(e.message) + '</div>';
        return;
      }
    }
    out.innerHTML = '<div class="empty">导入中…</div>';
    try {
      const r = await hdApi('/api/hd/ingest', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ source: source, triples: triples, text: text || null }),
      });
      out.innerHTML = '<div class="note ok">已导入：新增 ' + r.added_triples + ' 条关系'
        + (r.skipped_duplicates ? '（跳过重复 ' + r.skipped_duplicates + ' 条）' : '')
        + '，用户层累计 ' + r.total_user_triples + ' 条。</div>';
      HdState.ov = await hdApi('/api/hd/overview');
    } catch (e) {
      out.innerHTML = '<div class="note err">' + esc(e.message) + '</div>';
    }
  };
  host.querySelector('#hd-do-reload').onclick = async () => {
    const out = host.querySelector('#hd-ingest-out');
    try {
      const r = await hdApi('/api/hd/reload', { method: 'POST' });
      out.innerHTML = '<div class="note ok">已重载：' + r.nodes + ' 实体 / ' + r.edges + ' 关系。</div>';
      HdState.ov = await hdApi('/api/hd/overview');
    } catch (e) { out.innerHTML = '<div class="note err">' + esc(e.message) + '</div>'; }
  };
  host.querySelector('#hd-do-cypher').onclick = async () => {
    const out = host.querySelector('#hd-ingest-out');
    try {
      const r = await hdApi('/api/hd/cypher');
      out.innerHTML = '<div class="note">已生成 Cypher（' + r.cypher.split('\n').length
        + ' 行）。需要 Neo4j 时粘进 cypher-shell 即可。<pre class="hd-pre" style="max-height:220px">'
        + esc(r.cypher.slice(0, 4000)) + '</pre></div>';
    } catch (e) { out.innerHTML = '<div class="note err">' + esc(e.message) + '</div>'; }
  };
}
