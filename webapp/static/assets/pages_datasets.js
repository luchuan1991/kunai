/* 数据集：数据准备阶段的总入口。
 *
 * 版式按「找数据 → 接入 → 分析」组织：
 *   - 顶部分区条：公开数据集 / 我的数据 / 本地数据库（分区写进 URL）
 *   - 公开数据集：状态总览 + 左侧筛选 + 右侧卡片，点击看接入步骤与详情。
 *     原「内置数据库」里的外部公开库（scikit-learn、MeSH、hg38 等）并到本分区，
 *     归在「平台预装库」一组，状态由后端的探测结果给出。
 *   - 我的数据：拖拽上传 + 上传记录 + 预览，任何分析卡片都能直接引用
 *   - 本地数据库：中药 / 病案 / 方剂三个检索页，外加本机自有资产（文献缓存、
 *     仓库 data/、本地导入的中药库），后者只读、不跳转。
 *
 * 状态判定仍由后端扫描 `_data/datasets/` 与 `_data/external/` 得出：
 * 文件放进去，刷新即成「已接入」，不需要改代码。
 */
'use strict';

const DS_SECS = [
  { k: 'public', cn: '公开数据集', ico: 'db',
    tip: '外部公开库与衍生变量，按磁盘落位判定是否已接入' },
  { k: 'mine', cn: '我的数据', ico: 'upload',
    tip: '自己上传的表，统计、作图与任意卡片都能直接选' },
  { k: 'local', cn: '本地数据库', ico: 'table',
    tip: '中药、病案、方剂等离线库与本机自有资产，可检索与导出' },
];

/* 本地数据库里带检索页的三张卡；本机自有资产另从目录接口取（见 renderLocal）。 */
const DS_LOCAL = [
  { href: '#/database', t: '中药属性库', b: '275 味 · SQLite', tone: 'g', ico: 'leaf',
    d: '中药的属性表：药性、药味、归经、功能类别与主治功能，可搜索与导出。' },
  { href: '#/cases', t: '本地病案库', b: '50,978 例 · SQLite', tone: 'b', ico: 'fileText',
    d: '医案全文：按疾病 / 证候 / 药味检索，点开看全文，可导出医案表。' },
  { href: '#/formula-db', t: '方剂检索与挖掘', b: '83,662 首方', tone: 'v', ico: 'flask',
    d: '方剂检索、自拟方分析、主治预测、配伍统计、组方模拟与药理解析。' },
];

const DS = {
  sec: 'public',
  cat: null,
  uploads: null,
  n: { public: null, mine: null, local: DS_LOCAL.length },
  f: { status: 'all', kind: 'all', source: 'all', q: '' },
  mount: 0,
};

/* ---------------- 小图标 ---------------- */
function dsIcon(k, size) {
  const p = {
    db: '<ellipse cx="12" cy="6" rx="7.2" ry="2.7"/><path d="M4.8 6v12c0 1.5 3.2 2.7 7.2 2.7s7.2-1.2 7.2-2.7V6"/><path d="M4.8 12c0 1.5 3.2 2.7 7.2 2.7s7.2-1.2 7.2-2.7"/>',
    upload: '<path d="M12 15.5V4.5"/><path d="M7.5 9L12 4.5 16.5 9"/><path d="M4.5 15v4.5h15V15"/>',
    layers: '<path d="M12 3.5l8 4.2-8 4.2-8-4.2z"/><path d="M4 12l8 4.2 8-4.2"/><path d="M4 16.2l8 4.2 8-4.2"/>',
    table: '<rect x="3.5" y="5" width="17" height="14" rx="1.8"/><path d="M3.5 9.5h17"/><path d="M9.5 9.5v9.5"/>',
    search: '<circle cx="10.8" cy="10.8" r="6.3"/><path d="M15.5 15.5l4.3 4.3"/>',
    refresh: '<path d="M20 11a8 8 0 1 0-2.5 6"/><path d="M20 5v6h-6"/>',
    close: '<path d="M6 6l12 12"/><path d="M18 6L6 18"/>',
    arrow: '<path d="M5 12h13"/><path d="M13 6.5l5.5 5.5-5.5 5.5"/>',
    ext: '<path d="M14 4.5h5.5V10"/><path d="M19.5 4.5l-8 8"/><path d="M15.5 13.5v5h-11v-11h5"/>',
    leaf: '<path d="M20 4.5c0 9-5 14-11.5 14A3.5 3.5 0 0 1 5 15C5 9.5 9.5 4.5 20 4.5z"/><path d="M4 20c2.5-4.5 6-7.5 10-9.5"/>',
    fileText: '<path d="M6 3.5h7l4 4v13H6z"/><path d="M13 3.5v4h4"/><path d="M9 12h6"/><path d="M9 15.5h6"/>',
    flask: '<path d="M9.5 3.5h5"/><path d="M10 3.5v6.6L5.4 18.7A1.6 1.6 0 0 0 6.8 21h10.4a1.6 1.6 0 0 0 1.4-2.3L14 10.1V3.5"/><path d="M7.5 15.5h9"/>',
  }[k] || '';
  const s = size || 16;
  return '<svg width="' + s + '" height="' + s + '" viewBox="0 0 24 24" fill="none"'
    + ' stroke="currentColor" stroke-width="1.7" stroke-linecap="round"'
    + ' stroke-linejoin="round" aria-hidden="true">' + p + '</svg>';
}

/* ---------------- 顶部条 ---------------- */
function paintDsTabs() {
  const nav = document.getElementById('ds-tabs-nav');
  if (!nav) return;
  nav.innerHTML = DS_SECS.map((s) => {
    const on = s.k === DS.sec;
    const href = '#/datasets' + (s.k === 'public' ? '' : '?sec=' + s.k);
    const n = DS.n[s.k];
    return '<a class="dsw-tab' + (on ? ' on' : '') + '" href="' + href + '"'
      + (on ? ' aria-current="page"' : '')
      + ' title="' + esc(s.tip) + '">' + dsIcon(s.ico, 16) + esc(s.cn)
      + (n != null ? '<b>' + n + '</b>' : '') + '</a>';
  }).join('');
}

Pages.datasets = function (view, sec) {
  sec = DS_SECS.some((x) => x.k === sec) ? sec : 'public';
  DS.sec = sec;
  const mount = ++DS.mount;
  // 抽屉挂在 body 上，路由切换不会自动清掉；重新进入本页时先收起来。
  const staleDrawer = document.getElementById('ds-drawer');
  if (staleDrawer) staleDrawer.remove();
  setTitle('数据集', '<a href="#/">概览</a> / 数据集', 'library');
  view.onclick = null;
  view.innerHTML = ''
    + '<div class="dsw">'
    + '  <div class="dsw-bar">'
    + '    <nav class="dsw-tabs" id="ds-tabs-nav" aria-label="数据集分区"></nav>'
    + '    <div class="dsw-bar-actions">'
    + '      <a class="btn sm ghost" href="#/stats">用数据做分析 →</a>'
    + '      <button class="btn sm" type="button" id="ds-refresh">'
    +        dsIcon('refresh', 13) + '刷新状态</button>'
    + '    </div>'
    + '  </div>'
    + '  <div id="ds-body"><div class="dsw-loading">载入中…</div></div>'
    + '</div>';
  paintDsTabs();

  const body = view.querySelector('#ds-body');
  const refresh = view.querySelector('#ds-refresh');

  // 角标：目录条目、上传数。都失败也不影响正文。
  loadDsCatalog().then((c) => {
    if (DS.mount !== mount) return;
    DS.n.public = c.n_total;
    DS.n.local = DS_LOCAL.length + ((c.local || []).length);
    paintDsTabs();
  }).catch(() => {});
  loadUploads().then((files) => {
    if (DS.mount !== mount) return;
    DS.n.mine = files.length;
    paintDsTabs();
  }).catch(() => {});

  refresh.onclick = async () => {
    refresh.disabled = true;
    try {
      if (sec === 'public') {
        await loadDsCatalog(true);
        toast(DS.cat.n_ready + ' 条已接入');
      } else if (sec === 'mine') {
        await loadUploads(true);
        toast('上传记录已刷新');
      }
      if (DS.mount === mount) await renderSection(body, sec, mount);
    } catch (e) {
      toast('刷新失败：' + e.message, true);
    }
    refresh.disabled = false;
  };

  renderSection(body, sec, mount);
};

function renderSection(body, sec, mount) {
  if (sec === 'mine') return renderMine(body, mount);
  if (sec === 'local') return renderLocal(body, mount);
  return renderPublic(body, mount);
}

/* ---------------- 数据源 ---------------- */
async function loadDsCatalog(force) {
  if (DS.cat && !force) return DS.cat;
  const c = await api('/api/datasets/catalog');
  DS.cat = c;
  return c;
}

async function loadUploads(force) {
  if (DS.uploads && !force) return DS.uploads;
  const r = await fetch('/api/caps/uploads?limit=100');
  const d = await r.json();
  if (!r.ok || d.ok === false) {
    throw new Error(d.detail || d.error || r.statusText);
  }
  DS.uploads = d.files || [];
  DS.n.mine = DS.uploads.length;
  paintDsTabs();
  return DS.uploads;
}

/* ---------------- 公开数据集 ---------------- */
async function renderPublic(body, mount) {
  body.innerHTML = '<div class="dsw-loading">正在核对数据落位状态…</div>';
  let c;
  try {
    c = await loadDsCatalog();
  } catch (e) {
    body.innerHTML = '<div class="dsw-fail"><b>目录载入失败</b>'
      + '<div style="margin-top:4px">' + esc(e.message) + '</div></div>';
    return;
  }
  if (DS.mount !== mount) return;

  const pct = c.n_total ? Math.round((c.n_ready * 100) / c.n_total) : 0;
  const pending = c.n_total - c.n_ready;
  body.innerHTML = ''
    + '<div class="dsw-sum">'
    + '  <div class="dsw-ring' + (pct ? '' : ' zero') + '" style="--p:' + pct
    + '" title="接入进度 ' + pct + '%"><span>' + pct + '%</span></div>'
    + '  <div class="dsw-nums">'
    + '    <div class="dsw-num"><b>' + c.n_total + '</b><span>目录条目</span></div>'
    + '    <div class="dsw-num ok"><b>' + c.n_ready + '</b><span>已接入</span></div>'
    + '    <div class="dsw-num warn"><b>' + pending + '</b><span>待补充</span></div>'
    + '  </div>'
    + '  <div class="dsw-sum-note">已接入的数据可直接进入统计与作图；未接入的按各条「获取方式」'
    + '申请或下载，放到 <code>_data/datasets/&lt;id&gt;.csv</code> 后回本页刷新即自动识别。</div>'
    + '</div>'
    + '<div class="dsw-layout">'
    + '  <aside class="dsw-rail" id="ds-rail">' + dsRailHTML(c) + '</aside>'
    + '  <div class="dsw-main">'
    + '    <div class="dsw-tools">'
    + '      <label class="dsw-search">' + dsIcon('search', 15)
    + '        <input id="ds-q" type="search" autocomplete="off"'
    + ' value="' + esc(DS.f.q) + '"'
    + ' placeholder="搜数据集、指标或来源，如 NHANES / 肌少症 / eGFR…">'
    + '        <button class="dsw-qx" id="ds-q-clear" type="button" title="清空"'
    + (DS.f.q ? '' : ' hidden') + '>×</button>'
    + '      </label>'
    + '      <span class="dsw-count" id="ds-count"></span>'
    + '    </div>'
    + '    <div id="ds-list"></div>'
    + '  </div>'
    + '</div>';

  paintDsList();
  bindDsPublic(body);
}

function dsRailHTML(c) {
  const ready = c.n_ready || 0;
  const pending = (c.n_total || 0) - ready;
  const srcs = {};
  (c.items || []).forEach((it) => {
    const s = it.source || '未标注';
    srcs[s] = (srcs[s] || 0) + 1;
  });
  const srcList = Object.entries(srcs)
    .sort((a, b) => (b[1] - a[1]) || a[0].localeCompare(b[0], 'zh'));
  const f = DS.f;
  const btn = (attr, val, label, count, dot) => '<button class="dsw-f'
    + (f[attr] === val ? ' on' : '') + '" type="button" data-' + attr + '="' + esc(val) + '">'
    + (dot ? '<span class="dsw-dotm ' + dot + '"></span>' : '')
    + '<span class="lbl" title="' + esc(label) + '">' + esc(label) + '</span>'
    + '<i>' + count + '</i></button>';

  return ''
    + '<div class="dsw-fgroup"><div class="dsw-fh">接入状态</div>'
    + btn('status', 'all', '全部', c.n_total)
    + btn('status', 'ready', '已接入', ready, 'ok')
    + btn('status', 'pending', '待补充', pending, 'warn')
    + '</div>'
    + '<div class="dsw-fgroup"><div class="dsw-fh">类型</div>'
    + btn('kind', 'all', '全部', c.n_total)
    + (c.kinds || []).map((k) => btn('kind', k.id, k.cn, k.count || 0)).join('')
    + '</div>'
    + '<div class="dsw-fgroup"><div class="dsw-fh">来源</div>'
    + btn('source', 'all', '全部', c.n_total)
    + srcList.map(([s, n]) => btn('source', s, s, n)).join('')
    + '</div>'
    + dsPortalsHTML(c);
}

function dsPortalsHTML(c) {
  const ps = c.portals || [];
  if (!ps.length) return '';
  return '<div class="dsw-portals"><div class="dsw-fh">站外目录</div>'
    + ps.map((p) => '<a class="dsw-portal" href="' + esc(p.url) + '" target="_blank"'
      + ' rel="noopener noreferrer" title="' + esc(p.note || p.desc) + '">'
      + '<span class="ico">' + dsIcon('ext', 13) + '</span>'
      + '<b>' + esc(p.name) + '</b><i>↗</i></a>').join('')
    + '</div>';
}

function dsFiltered(c) {
  const kw = DS.f.q.trim().toLowerCase();
  return (c.items || []).filter((it) => {
    if (DS.f.status !== 'all' && it.status !== DS.f.status) return false;
    if (DS.f.kind !== 'all' && it.kind !== DS.f.kind) return false;
    if (DS.f.source !== 'all' && it.source !== DS.f.source) return false;
    if (!kw) return true;
    return [it.name, it.en, it.desc, it.source, (it.tags || []).join(' '), it.note]
      .join(' ').toLowerCase().includes(kw);
  }).sort((a, b) => (a.status === 'ready' ? 0 : 1) - (b.status === 'ready' ? 0 : 1));
}

function paintDsList() {
  const host = document.getElementById('ds-list');
  if (!host || !DS.cat) return;
  const c = DS.cat;
  const list = dsFiltered(c);
  const count = document.getElementById('ds-count');
  if (count) {
    count.textContent = list.length === c.n_total
      ? '共 ' + c.n_total + ' 条'
      : list.length + ' / ' + c.n_total + ' 条';
  }

  if (!list.length) {
    host.innerHTML = '<div class="dsw-empty"><b>没有匹配的条目</b>'
      + '换个关键词，或放宽筛选条件。'
      + '<div><button class="btn sm" type="button" id="ds-reset">重置筛选</button></div></div>';
    const reset = document.getElementById('ds-reset');
    if (reset) {
      reset.onclick = () => {
        DS.f = { status: 'all', kind: 'all', source: 'all', q: '' };
        const q = document.getElementById('ds-q');
        if (q) q.value = '';
        const qx = document.getElementById('ds-q-clear');
        if (qx) qx.hidden = true;
        const rail = document.getElementById('ds-rail');
        if (rail) rail.innerHTML = dsRailHTML(c);
        paintDsList();
      };
    }
    return;
  }

  const kinds = c.kinds || [];
  const groups = kinds
    .map((k) => ({ k, items: list.filter((it) => it.kind === k.id) }))
    .filter((g) => g.items.length);
  const known = new Set(kinds.map((k) => k.id));
  const other = list.filter((it) => !known.has(it.kind));
  if (other.length) {
    groups.push({ k: { id: 'other', cn: '其他', desc: '' }, items: other });
  }

  host.innerHTML = groups.map((g) => ''
    + '<section class="dsw-group">'
    + '  <div class="dsw-gh"><b>' + esc(g.k.cn) + '</b>'
    + '  <span>' + esc(g.k.desc || '') + '</span><i>' + g.items.length + '</i></div>'
    + '  <div class="dsw-grid">' + g.items.map(dsCardHTML).join('') + '</div>'
    + '</section>').join('');
}

function dsCardHTML(it) {
  const ready = it.status === 'ready';
  const kind = (DS.cat.kinds.find((k) => k.id === it.kind) || {}).cn || it.kind;
  const tags = (it.tags || []).slice(0, 2)
    .map((t) => '<span>' + esc(t) + '</span>').join('')
    + ((it.tags || []).length > 2
      ? '<span>+' + (it.tags.length - 2) + '</span>' : '');
  const foot = it.preset
    ? '<span class="src">' + esc(it.source) + '</span>'
      + '<span class="shape">' + (ready ? '已就绪' : esc(it.access)) + '</span>'
    : ready
      ? '<span class="src">' + esc(it.source) + '</span>'
        + (it.data && it.data.rows != null
          ? '<span class="shape">' + dsFmtInt(it.data.rows) + ' 行 × ' + it.data.cols + ' 列</span>'
          : '<span class="shape">文件已就位</span>')
      : '<span class="src">' + esc(it.source) + '</span>'
        + '<span class="acc" title="' + esc(it.access) + '">' + esc(it.access) + '</span>';

  return '<article class="dsw-card" data-ds="' + esc(it.id) + '" role="button" tabindex="0"'
    + ' aria-label="' + esc(it.name) + '，' + (ready ? '已接入' : '待补充') + '">'
    + '<div class="dsw-ctop">'
    + '<span class="dsw-st' + (ready ? ' ok' : '') + '"><i></i>'
    + (ready ? '已接入' : '待补充') + '</span>'
    + '<span class="dsw-kind" title="' + esc(kind) + '">' + esc(kind) + '</span>'
    + '</div>'
    + '<h3>' + esc(it.name) + '</h3>'
    + '<div class="dsw-en">' + esc(it.en || '') + '</div>'
    + '<p class="dsw-desc">' + esc(it.desc) + '</p>'
    + (tags ? '<div class="dsw-tags">' + tags + '</div>' : '')
    + '<div class="dsw-cfoot">' + foot
    + '<span class="go">' + dsIcon('arrow', 13) + '</span></div>'
    + '</article>';
}

function bindDsPublic(body) {
  const rail = body.querySelector('#ds-rail');
  if (rail) {
    rail.onclick = (e) => {
      const b = e.target.closest('.dsw-f');
      if (!b || !DS.cat) return;
      if (b.dataset.status) DS.f.status = b.dataset.status;
      if (b.dataset.kind) DS.f.kind = b.dataset.kind;
      if (b.dataset.source) DS.f.source = b.dataset.source;
      rail.innerHTML = dsRailHTML(DS.cat);
      paintDsList();
    };
  }

  const q = body.querySelector('#ds-q');
  const qx = body.querySelector('#ds-q-clear');
  if (q) {
    q.oninput = () => {
      DS.f.q = q.value;
      if (qx) qx.hidden = !q.value;
      paintDsList();
    };
  }
  if (qx) {
    qx.onclick = () => {
      DS.f.q = '';
      if (q) { q.value = ''; q.focus(); }
      qx.hidden = true;
      paintDsList();
    };
  }

  const list = body.querySelector('#ds-list');
  if (list) {
    list.onclick = (e) => {
      const card = e.target.closest('[data-ds]');
      if (card) openDsDetail(card.dataset.ds);
    };
    list.onkeydown = (e) => {
      if (e.key !== 'Enter' && e.key !== ' ') return;
      const card = e.target.closest('[data-ds]');
      if (!card) return;
      e.preventDefault();
      openDsDetail(card.dataset.ds);
    };
  }
}

/* ---------------- 详情抽屉 ---------------- */
function openDsDetail(id) {
  const c = DS.cat;
  if (!c) return;
  const it = (c.items || []).find((x) => x.id === id);
  if (!it) return;

  const ready = it.status === 'ready';
  const kind = (c.kinds.find((k) => k.id === it.kind) || {}).cn || it.kind;
  const parent = it.parent
    ? ((c.items.find((x) => x.id === it.parent) || {}).name || '') : '';
  const dropDir = (c.data_dirs && c.data_dirs[0]) || '_data/datasets';
  const dropPath = dropDir + '/' + it.id + '.csv';

  const rows = [
    ['类型', kind],
    ['来源', it.source],
    ['获取方式', it.access],
    ['时间跨度', it.period],
    ['规模', it.scale],
  ];
  if (parent) rows.push(['所属母库', parent]);
  // 内置库没有"落位到 _data/datasets"这回事，位置就是 refdata 路径或 loader 名。
  // 已就绪时下面的 readyBox 会单独给位置，这里只补未就绪的情况，免得同一行出现两次。
  if (it.preset && it.loc && !ready) rows.push(['位置', it.loc]);

  const readyBox = ready ? ''
    + '<div class="dsw-ready"><div class="kv2">'
    + (it.preset
      ? '<div class="k">位置</div><div><code>' + esc(it.loc || '—') + '</code></div>'
      : '<div class="k">文件</div><div><code>' + esc((it.data && it.data.path) || '—') + '</code></div>')
    + (!it.preset && it.data && it.data.rows != null
      ? '<div class="k">形状</div><div>' + dsFmtInt(it.data.rows) + ' 行 × ' + it.data.cols + ' 列</div>'
      : '')
    + (!it.preset && it.data && it.data.n_files
      ? '<div class="k">文件数</div><div>' + it.data.n_files + '</div>' : '')
    + '</div></div>'
    : '';

  // 内置库不往 _data/datasets 落位，接入步骤对它没有意义：
  // 本机没有时只说明它装在哪，不去教用户下载 CSV。
  const guide = ready ? '' : it.preset
    ? '<div class="dsw-guide"><b>本机没有这份库</b><ol>'
      + '<li><span class="n">1</span><div>它随平台预装在云主机上：' + esc(it.access) + '</div></li>'
      + (it.loc ? '<li><span class="n">2</span><div>本机探测结果：<code>'
        + esc(it.loc) + '</code></div></li>' : '')
      + '</ol></div>'
    : '<div class="dsw-guide"><b>接入这份数据</b><ol>'
      + '<li><span class="n">1</span><div>按官方流程下载或申请：' + esc(it.access) + '</div></li>'
      + '<li><span class="n">2</span><div>重命名为 <code>' + esc(it.id) + '.csv</code>'
      + '（也支持 .xlsx / .dta / .sav / .parquet）</div></li>'
      + '<li><span class="n">3</span><div>放进 <code>' + esc(dropDir) + '/</code>，'
      + '回到本页点「刷新状态」</div></li>'
      + '</ol></div>';

  const html = ''
    + '<header class="dsw-dw-head' + (ready ? ' ok' : '') + '">'
    + '  <div class="dsw-dw-top">'
    + '    <span class="dsw-st' + (ready ? ' ok' : '') + '"><i></i>'
    + (ready ? '已接入' : '待补充') + '</span>'
    + '    <button class="dsw-x" type="button" id="ds-dw-x" aria-label="关闭">'
    + dsIcon('close', 13) + '</button>'
    + '  </div>'
    + '  <h2>' + esc(it.name) + '</h2>'
    + '  <div class="dsw-dw-en">' + esc(it.en || '') + '</div>'
    + '</header>'
    + '<div class="dsw-dw-body">'
    + '  <p class="dsw-dw-desc">' + esc(it.desc) + '</p>'
    + '  <div class="dsw-kv">'
    + rows.filter(([, v]) => v).map(([k, v]) => '<div class="k">' + esc(k)
      + '</div><div>' + esc(v) + '</div>').join('')
    + '  </div>'
    + ((it.tags && it.tags.length)
      ? '<div class="dsw-sect"><h4>标签</h4><div class="dsw-tagrow">'
        + it.tags.map((t) => '<span>' + esc(t) + '</span>').join('') + '</div></div>'
      : '')
    + (it.note
      ? '<div class="dsw-sect"><div class="dsw-note"><b>注意</b><span>'
        + esc(it.note) + '</span></div></div>'
      : '')
    + readyBox + guide
    + '</div>'
    + '<footer class="dsw-dw-foot">'
    + (it.official
      ? '<a class="btn sm" href="' + esc(it.official) + '" target="_blank"'
        + ' rel="noopener noreferrer">官方页面 ↗</a>'
      : '')
    + '<span class="grow"></span>'
    + (it.preset
      // 内置库不进统计/作图的上传选单，只给一句怎么用。
      ? '<span class="acc">在智能体任务里 @ ' + esc(it.name) + ' 直接调用</span>'
      : ready
        ? '<a class="btn sm primary" href="#/stats">去统计分析 →</a>'
          + '<a class="btn sm" href="#/figures">去作图</a>'
        : '<button class="btn sm" type="button" id="ds-dw-copy">复制落位路径</button>')
    + '</footer>';

  const mask = document.createElement('div');
  mask.className = 'dsw-mask';
  mask.id = 'ds-drawer';
  mask.innerHTML = '<aside class="dsw-drawer" role="dialog" aria-modal="true"'
    + ' aria-label="' + esc(it.name) + '">' + html + '</aside>';
  document.body.appendChild(mask);
  requestAnimationFrame(() => mask.classList.add('on'));

  const prevFocus = document.activeElement;
  const onKey = (e) => { if (e.key === 'Escape') close(); };
  function close() {
    mask.classList.remove('on');
    document.removeEventListener('keydown', onKey);
    setTimeout(() => {
      mask.remove();
      if (prevFocus && prevFocus.focus && document.body.contains(prevFocus)) {
        try { prevFocus.focus(); } catch (e) { /* 忽略 */ }
      }
    }, 200);
  }
  document.addEventListener('keydown', onKey);
  mask.onclick = (e) => { if (e.target === mask) close(); };
  mask.querySelector('#ds-dw-x').onclick = close;

  const copy = mask.querySelector('#ds-dw-copy');
  if (copy) copy.onclick = () => dsCopy(dropPath, '落位路径已复制');
  requestAnimationFrame(() => {
    const x = mask.querySelector('#ds-dw-x');
    if (x) x.focus();
  });
}

async function dsCopy(text, msg) {
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
    } else {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      ta.remove();
    }
    toast(msg || '已复制');
  } catch (e) {
    toast('复制失败，请手动选择：' + text, true);
  }
}

/* ---------------- 我的数据 ---------------- */
async function renderMine(body, mount) {
  body.innerHTML = '<div class="dsw-loading">读取上传记录…</div>';
  let files;
  try {
    files = await loadUploads();
  } catch (e) {
    body.innerHTML = '<div class="dsw-fail"><b>上传记录读取失败</b>'
      + '<div style="margin-top:4px">' + esc(e.message) + '</div></div>';
    return;
  }
  if (DS.mount !== mount) return;

  const total = files.reduce((a, f) => a + (f.size || 0), 0);
  body.innerHTML = ''
    + '<div class="dsw-sum">'
    + '  <div class="dsw-nums">'
    + '    <div class="dsw-num"><b>' + files.length + '</b><span>份文件</span></div>'
    + '    <div class="dsw-num"><b>' + dsFmtBytes(total) + '</b><span>合计大小</span></div>'
    + '  </div>'
    + '  <div class="dsw-sum-note">这里是自己传进来的表。统计、作图与任意卡片的「最近上传」'
    + '都能直接选到；删除只影响这份文件，已跑完的任务结果不受影响。</div>'
    + '</div>'
    + '<div class="dsw-drop" id="ds-drop" role="button" tabindex="0"'
    + ' aria-label="上传数据文件">'
    + '  <div class="ico">' + dsIcon('upload', 20) + '</div>'
    + '  <b>把表格拖到这里，或点击选择文件</b>'
    + '  <span>CSV / XLSX，单个文件 ≤ 80 MB；列名与编码会尽量原样保留</span>'
    + '  <div class="hint">上传后即可在任何分析卡片里选择</div>'
    + '</div>'
    + '<input type="file" id="ds-file" accept=".csv,.xlsx,.xls" hidden>'
    + '<div class="dsw-tcard">'
    + '  <div class="dsw-thead"><b>上传记录</b><span class="sub">'
    + (files.length ? '最近上传在前' : '还没有文件') + '</span></div>'
    + (files.length ? dsUploadsTable(files)
      : '<div class="dsw-tempty">还没有上传记录。上面的区域拖一个 CSV 进来试试。</div>')
    + '</div>'
    + '<div id="ds-peek"></div>';

  bindMine(body);
}

function dsUploadsTable(files) {
  return '<table class="dsw-table"><thead><tr>'
    + '<th>文件名</th><th>大小</th><th>上传时间</th><th class="acts">操作</th>'
    + '</tr></thead><tbody>'
    + files.map((f) => {
      const ext = (f.filename.split('.').pop() || '').toLowerCase();
      const cls = ext === 'csv' ? 'csv' : 'xls';
      const label = ext === 'csv' ? 'CSV' : ext.toUpperCase().slice(0, 3);
      // 落盘时会加 `-HHMMSS` 防重名；列表里显示回用户上传时的名字。
      const shown = f.filename.replace(/-\d{6}\.[A-Za-z0-9]+$/i, '');
      return '<tr>'
        + '<td><div class="dsw-fname"><span class="ext ' + cls + '">' + esc(label) + '</span>'
        + '<b title="' + esc(f.filename) + '">' + esc(shown) + '</b></div></td>'
        + '<td class="dim">' + dsFmtBytes(f.size) + '</td>'
        + '<td class="dim">' + dsFmtWhen(f.mtime) + '</td>'
        + '<td class="acts">'
        + '<button class="btn sm ghost" type="button" data-peek="'
        + esc(f.file_id) + '">预览</button>'
        + '<button class="btn sm ghost" type="button" data-del="'
        + esc(f.file_id) + '">删除</button></td></tr>';
    }).join('')
    + '</tbody></table>';
}

function bindMine(body) {
  const drop = body.querySelector('#ds-drop');
  const input = body.querySelector('#ds-file');
  if (drop && input) {
    drop.addEventListener('click', (e) => {
      if (e.target.closest('input')) return;
      input.click();
    });
    drop.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); input.click(); }
    });
    drop.addEventListener('dragover', (e) => {
      e.preventDefault();
      drop.classList.add('over');
    });
    drop.addEventListener('dragleave', () => drop.classList.remove('over'));
    drop.addEventListener('drop', (e) => {
      e.preventDefault();
      drop.classList.remove('over');
      const f = e.dataTransfer.files && e.dataTransfer.files[0];
      if (f) uploadOne(f, body);
    });
    input.addEventListener('change', () => {
      if (input.files && input.files[0]) uploadOne(input.files[0], body);
    });
  }

  const table = body.querySelector('.dsw-table');
  if (!table) return;
  table.addEventListener('click', (e) => {
    const pk = e.target.closest('[data-peek]');
    const dl = e.target.closest('[data-del]');
    if (pk) peekUpload(pk.dataset.peek, body.querySelector('#ds-peek'));
    if (dl) deleteUpload(dl.dataset.del, body);
  });
}

async function uploadOne(file, body) {
  if (!/\.(csv|xlsx|xls)$/i.test(file.name)) {
    toast('只支持 CSV / XLSX 文件', true);
    return;
  }
  const drop = body.querySelector('#ds-drop');
  const input = body.querySelector('#ds-file');
  const label = drop && drop.querySelector('b');
  if (drop) drop.classList.add('busy');
  if (label) label.textContent = '上传中：' + file.name;

  const fd = new FormData();
  fd.append('file', file);
  try {
    const r = await fetch('/api/caps/upload', { method: 'POST', body: fd });
    let d = {};
    try { d = await r.json(); } catch (e) { d = {}; }
    if (!r.ok || d.ok === false) {
      throw new Error(d.detail || d.error || r.statusText);
    }
    toast('已上传：' + d.filename + '（' + d.rows + ' 行 × ' + d.cols + ' 列）');
    await loadUploads(true);
    if (body.isConnected) renderMine(body, DS.mount);
  } catch (e) {
    toast('上传失败：' + e.message, true);
    if (drop) drop.classList.remove('busy');
    if (label) label.textContent = '把表格拖到这里，或点击选择文件';
  } finally {
    if (input) input.value = '';
  }
}

async function deleteUpload(ref, body) {
  const name = ref.split('cap:').pop();
  if (!confirm('删除这份上传数据？\n' + name
    + '\n\n已跑完的任务结果不受影响，但重新运行时找不到这份文件。')) return;
  try {
    const r = await fetch('/api/caps/uploads?ref=' + encodeURIComponent(ref),
      { method: 'DELETE' });
    let d = {};
    try { d = await r.json(); } catch (e) { d = {}; }
    if (!r.ok || d.ok === false) {
      throw new Error(d.detail || d.error || r.statusText);
    }
    toast('已删除：' + d.deleted);
    await loadUploads(true);
    if (body.isConnected) renderMine(body, DS.mount);
  } catch (e) {
    toast('删除失败：' + e.message, true);
  }
}

async function peekUpload(ref, host) {
  if (!host) return;
  host.innerHTML = '<div class="dsw-peek"><div class="sub">读取中…</div></div>';
  try {
    const r = await fetch('/api/caps/raw?ref=' + encodeURIComponent(ref));
    let d = {};
    try { d = await r.json(); } catch (e) { d = {}; }
    if (!r.ok || d.ok === false) {
      throw new Error(d.detail || d.error || r.statusText);
    }
    const rows = parseCsvRows(String(d.text || ''), 8);
    const head = rows.shift() || [];
    const body = rows.map((row) => '<tr>'
      + head.map((_, i) => '<td>' + esc(row[i] == null ? '' : row[i]) + '</td>').join('')
      + '</tr>').join('');
    host.innerHTML = '<div class="dsw-peek">'
      + '<div class="dsw-peek-h"><b>' + esc(d.filename) + '</b>'
      + '<span class="sub">' + dsFmtInt(d.rows) + ' 行 × ' + head.length
      + ' 列 · 预览前 ' + rows.length + ' 行</span></div>'
      + '<div class="scroll"><table><thead><tr>'
      + head.map((c) => '<th>' + esc(c) + '</th>').join('')
      + '</tr></thead><tbody>' + body + '</tbody></table></div></div>';
  } catch (e) {
    host.innerHTML = '<div class="dsw-peek"><div class="sub">预览失败：'
      + esc(e.message) + '</div></div>';
  }
}

/** 解析 pandas 生成的 CSV 文本（支持引号包裹与转义引号），最多取 max 行。 */
function parseCsvRows(text, max) {
  const rows = [];
  let row = [];
  let cell = '';
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (quoted) {
      if (ch === '"') {
        if (text[i + 1] === '"') { cell += '"'; i++; } else { quoted = false; }
      } else { cell += ch; }
    } else if (ch === '"') {
      quoted = true;
    } else if (ch === ',') {
      row.push(cell); cell = '';
    } else if (ch === '\n') {
      row.push(cell); rows.push(row); row = []; cell = '';
      if (rows.length >= max) return rows;
    } else if (ch !== '\r') {
      cell += ch;
    }
  }
  if (cell !== '' || row.length) { row.push(cell); rows.push(row); }
  return rows;
}

/* ---------------- 本地数据库 ---------------- */
async function renderLocal(body, mount) {
  body.innerHTML = '<div class="dsw-loading">读取本机资产状态…</div>';
  // 三张带检索页的卡是固定的；本机自有资产（文献缓存、仓库 data/、本地导入的
  // 中药库）由目录接口给出，取不到也不影响前三个入口。
  let extra = [];
  try {
    const c = await loadDsCatalog();
    extra = c.local || [];
  } catch (e) { extra = []; }
  if (DS.mount !== mount) return;
  DS.n.local = DS_LOCAL.length + extra.length;
  paintDsTabs();

  body.innerHTML = ''
    + '<div class="dsw-shead"><div><b>本地数据库</b>'
    + '<span class="sub">离线资产：带检索页的中药、病案、方剂库，以及本机自己的数据目录</span></div></div>'
    + '<div class="dsw-local">'
    + DS_LOCAL.map((x) => ''
      + '<a class="dsw-lcard" href="' + x.href + '">'
      + '  <span class="dsw-lico ' + x.tone + '">' + dsIcon(x.ico, 19) + '</span>'
      + '  <div class="lbody"><b>' + esc(x.t) + '</b>'
      + '    <span class="stat">' + esc(x.b) + '</span>'
      + '    <p>' + esc(x.d) + '</p></div>'
      + '  <span class="dsw-lgo">进入 →</span>'
      + '</a>').join('')
    + extra.map((it) => {
      const ok = it.status === 'ready';
      return '<div class="dsw-lcard">'
        + '  <span class="dsw-lico ' + (ok ? 'g' : 'b') + '">'
        + dsIcon(ok ? 'layers' : 'table', 19) + '</span>'
        + '  <div class="lbody"><b>' + esc(it.name) + '</b>'
        + '    <span class="stat">' + (ok ? '已就绪' : '本机没有') + '</span>'
        + '    <p>' + esc(it.desc) + '</p>'
        + '    <p class="dim">' + esc(it.access)
        + (it.loc && !ok ? ' · ' + esc(it.loc) : '') + '</p></div>'
        + '</div>';
    }).join('')
    + '</div>';
}

/* ---------------- 格式化 ---------------- */
function dsFmtBytes(n) {
  const v = Number(n) || 0;
  if (v >= 1073741824) return (v / 1073741824).toFixed(1) + ' GB';
  if (v >= 1048576) return (v / 1048576).toFixed(1) + ' MB';
  if (v >= 1024) return Math.max(1, Math.round(v / 1024)) + ' KB';
  return v + ' B';
}

function dsFmtInt(n) {
  const v = Number(n);
  return Number.isFinite(v) ? v.toLocaleString('zh-CN') : '—';
}

function dsFmtWhen(ts) {
  if (!ts) return '—';
  const d = new Date(ts * 1000);
  const now = new Date();
  const sameYear = d.getFullYear() === now.getFullYear();
  return d.toLocaleString('zh-CN', sameYear
    ? { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }
    : { year: 'numeric', month: '2-digit', day: '2-digit' });
}
