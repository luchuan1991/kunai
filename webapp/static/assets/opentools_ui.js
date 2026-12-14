/* 创作中心。复用开放平台的文件、审核和可见范围管理。 */
'use strict';

const OT_KIND = {
  ...Object.fromEntries(Object.entries(Creator.kinds).map(([key, item]) => [key, item[0]])),
  tool: '通用工具', database: '数据库', model: '模型', pipeline: '流程',
};

function otIcon(name, size) { return window.KWF ? KWF.icon(name, size || 18) : ''; }

Pages.opentools = async function (view) {
  setTitle('创作中心', '<a href="#/">科研工作台</a> / 创作中心', 'layers');
  view.onclick = null;
  view.onkeydown = null;
  const route = location.hash;
  const params = new URLSearchParams(route.split('?')[1]);
  const me = await api('/api/account/me').catch(() => null);
  if (location.hash !== route) return;
  const admin = !!me?.user?.is_admin;
  const kind = params.get('kind');
  Object.assign(OpenStore, {
    me, canManage: admin, loaded: false, q: '', author: null, pending: [], groups: [], users: [],
    kind: Object.hasOwn(OT_KIND, kind) ? kind : '',
    tab: ['mine', 'authors', ...(admin ? ['review', 'manage', 'groups'] : [])].includes(params.get('tab'))
      ? params.get('tab') : 'all',
  });
  view.innerHTML = '<div class="ot2"><header class="ot2-head">' +
    '<nav class="ot2-tabs" id="ot-tabs" aria-label="创作中心分区"></nav>' +
    '<button class="btn primary" id="ot-new">' + ic('upload', 16) + ' 提交作品</button></header>' +
    '<div class="ot2-body" id="ot-body" aria-live="polite"></div></div>';
  $('#ot-new').onclick = () => oSubmitDialog();
  if (params.get('submit') === '1') {
    params.delete('submit');
    const doc = params.get('doc');
    params.delete('doc');
    history.replaceState(null, '', '#/opentools' + (params.size ? '?' + params : ''));
    oSubmitDialog(null, OpenStore.kind, doc);
  }
  oPaintTabs();
  try { await oLoad(); }
  catch (e) {
    if ($('#ot-body')) $('#ot-body').textContent = '应用加载失败，请刷新重试。' + e.message;
  }
};

function oPaintTabs() {
  const pend = (OpenStore.pending || []).filter((r) => r.status === 'pending').length;
  const tabs = [['all', '官方应用', (OpenStore.items || []).filter((t) => t.status === 'published').length],
    ['authors', '创作者', new Set(OpenStore.items.filter(t => t.status === 'published' && t.owner_id).map(t => t.owner_id)).size],
    ['mine', '我的提交', (OpenStore.reqs || []).length]];
  if (OpenStore.canManage) {
    tabs.push(['review', '待审核', pend], ['manage', '应用管理', (OpenStore.items || []).length],
      ['groups', '用户组', (OpenStore.groups || []).length]);
  }
  const host = document.getElementById('ot-tabs');
  if (!host) return;
  host.innerHTML = tabs.map(([k, cn, n]) => '<button type="button" class="ot2-tab' + (OpenStore.tab === k ? ' on' : '')
    + (k === 'review' && n ? ' hot' : '') + '" data-k="' + k + '"' + (OpenStore.tab === k ? ' aria-current="page"' : '') + '>'
    + cn + (OpenStore.loaded ? '<i>' + n + '</i>' : '') + '</button>').join('');
  host.querySelectorAll('.ot2-tab').forEach(button => {
    button.onclick = () => {
      OpenStore.tab = button.dataset.k;
      OpenStore.author = null;
      oSyncLocation();
      oPaintTabs();
      oPaintPane();
    };
  });
}

function oSyncLocation() {
  const params = new URLSearchParams();
  if (OpenStore.kind) params.set('kind', OpenStore.kind);
  if (OpenStore.tab !== 'all') params.set('tab', OpenStore.tab);
  history.replaceState(null, '', '#/opentools' + (params.size ? '?' + params : ''));
}

function oCard(t) {
  const module = Creator.kinds[t.kind];
  const art = t.kind === 'figlab' && t.scene_file ?
    '<button class="ot-art" data-scene="' + t.scene_file + '" data-detail="' + t.id + '">预览画布</button>' :
    '<button class="ot-cover" data-type="' + oEsc(t.kind) + '" data-detail="' + t.id + '">' +
    otIcon(module?.[3] || 'opentools', 42) + '<b>' + oEsc(module?.[1] || OT_KIND[t.kind] || '通用工具') + '</b></button>';
  return '<article class="ot2-card" data-id="' + t.id + '">' + art +
    '<header><span class="ot2-kind">' + oEsc(OT_KIND[t.kind] || '通用工具') + '</span><small>v' +
    oEsc(t.version) + '</small></header><h3>' + oEsc(t.name) + '</h3><p>' + oEsc(t.summary) +
    '</p><footer><span>' + oEsc(t.creator || (t.owner_id ? '用户 ' + t.owner_id : 'Kunai')) +
    '</span><button class="btn sm ghost" data-detail="' + t.id + '">查看应用 ↗</button></footer></article>';
}

// 还没有作品时直接按类别开始创作，点选后打开已选好类别的提交表单。
function oStarter(title, intro) {
  const items = [...Object.entries(Creator.kinds).map(([k, v]) => [k, v[0], v[1], v[3]]),
    ['tool', OT_KIND.tool, '脚本、工具包与批处理流程', 'opentools']];
  return '<section class="ot-start" aria-labelledby="ot-start-h"><h2 id="ot-start-h">' + title + '</h2>' +
    '<p>' + intro + '</p><div class="ot-start-grid">' + items.map(([k, name, what, icon]) =>
      '<button type="button" class="ot-start-item" data-start="' + k + '" data-type="' + k + '">' +
      '<span class="ot-start-ic">' + otIcon(icon, 24) + '</span><b>' + oEsc(name) + '</b><small>' +
      oEsc(what) + '</small></button>').join('') + '</div>' +
    '<p class="ot-start-foot">提交后由管理员审核，通过后署名发布在「官方应用」。</p></section>';
}

function oExplore(authors) {
  if (!authors && !OpenStore.kind && !OpenStore.q && !OpenStore.author &&
      !OpenStore.items.some(t => t.status === 'published')) {
    return oStarter('选择类别，开始创作', '选好类别后填写名称和说明即可提交。插图、统计方法和图表可直接关联你已有的内容。');
  }
  const rows = OpenStore.items.filter(t => t.status === 'published' && (!OpenStore.kind || t.kind === OpenStore.kind));
  const matches = rows.filter(t => (!OpenStore.author || t.owner_id === OpenStore.author) &&
    [t.name, t.creator, t.summary, t.tags, t.slug].join(' ').toLowerCase().includes(OpenStore.q.toLowerCase()));
  const active = Creator.kinds[OpenStore.kind];
  const byAuthor = new Map();
  for (const t of matches) {
    if (!t.owner_id) continue;
    if (!byAuthor.has(t.owner_id)) byAuthor.set(t.owner_id, []);
    byAuthor.get(t.owner_id).push(t);
  }
  const group = ([id, list]) => '<article class="ot-author"><b>' + oEsc(list[0].creator || '用户 ' + id) +
    '</b><span>' + list.length + ' 个应用</span><div>' + list.slice(0, 4).map(t =>
      '<button data-detail="' + t.id + '">' + oEsc(t.name) + '</button>').join('') +
    '</div><button data-author="' + id + '">全部作品 →</button></article>';
  const empty = '<div class="ot2-empty big"><h3>' + (OpenStore.q ? '没有匹配结果' :
    (active ? active[0] : '') + (authors ? '暂无创作者' : '暂无已发布应用')) + '</h3>' +
    (OpenStore.q ? '<button class="btn" id="ot-clear">清空搜索</button>' :
    '<p>' + (active ? active[2] : '选择分类，提交你的研究工具、设计方案或插图。管理员审核通过后将在这里展示。') +
    '</p><div class="ot2-empty-act">' + (active ? '<a class="btn" href="#/' + active[3] + '">进入' + active[0] + '</a>' : '') +
    '<button class="btn primary" id="ot-empty-new">提交作品</button></div>') + '</div>';
  const categories = [['', '全部分类'], ...Object.entries(OT_KIND).filter(([k]) =>
    Creator.kinds[k] || OpenStore.kind === k || OpenStore.items.some(t => t.kind === k && t.status === 'published'))];
  const rail = categories.map(([k, label]) =>
    '<button data-kind="' + k + '" aria-pressed="' + (OpenStore.kind === k) + '">' +
    otIcon(Creator.kinds[k]?.[3] || 'opentools', 18) + label + '<small>' +
    OpenStore.items.filter(t => t.status === 'published' && (!k || t.kind === k)).length + '</small></button>').join('');
  return '<div class="ot-browser"><aside>' + rail + '</aside><section><div class="ot2-bar">' +
    '<input id="ot-q" type="search" aria-label="搜索应用或作者" placeholder="搜索应用、作者、标签" value="' +
    oEsc(OpenStore.q) + '">' + (OpenStore.author ? '<button class="btn sm" id="ot-author-clear">全部作者 ×</button>' : '') +
    '<span>' + (authors ? byAuthor.size + ' 位作者' : matches.length + ' 个应用') + '</span></div>' +
    (authors ? [...byAuthor].map(group).join('') || empty : matches.length ?
      '<div class="ot2-grid">' + matches.map(oCard).join('') + '</div>' : empty) + '</section></div>';
}

function otWhen(ts) { return ts ? new Date(ts * 1000).toLocaleString('zh-CN', { hour12: false }) : ''; }

function oReqRow(r) {
  const st = r.status === 'pending' ? ['审核中', 'warn'] : r.status === 'approved' ? ['已通过', 'ok'] : ['已驳回', 'err'];
  const name = (r.payload && r.payload.name) || r.tool_name || '—';
  return '<div class="ot2-row"><span class="ot2-row-ic">' + otIcon(r.kind === 'new' ? 'projects' : 'gear', 18) + '</span>'
    + '<div class="ot2-row-t"><b>' + oEsc(name) + '</b>'
    + '<small>' + (r.kind === 'new' ? '提交作品' : '提交更新')
    + (r.payload?.version ? ' · v' + oEsc(r.payload.version) : '') + ' · 提交于 ' + otWhen(r.created_at) + '</small>'
    + (r.payload?.readme ? '<details class="ot2-more"><summary>查看提交内容</summary><pre>' + oEsc(r.payload.readme) + '</pre></details>' : '')
    + oFileLinks(r.files, '提交原件')
    + (r.review_note ? '<p class="ot2-note">审核意见：' + oEsc(r.review_note) + '</p>' : '')
    + '</div><span class="chip ' + st[1] + '">' + st[0] + '</span></div>';
}

function oReviewRow(r) {
  const p = r.payload || {};
  const figure = r.files?.find(f => f.name === Creator.sceneFile);
  return '<div class="ot2-row ot2-review"><span class="ot2-row-ic">' + otIcon(r.kind === 'new' ? 'projects' : 'gear', 18) + '</span>'
    + '<div class="ot2-row-t"><b>' + oEsc(p.name || r.tool_name || '—') + '</b>'
    + '<small>' + (r.kind === 'new' ? '提交作品' : '提交更新') + (p.kind ? ' · ' + oEsc(OT_KIND[p.kind] || p.kind) : '')
    + (p.version ? ' · v' + oEsc(p.version) : '')
    + ' · ' + oEsc(r.submitter || ('用户 ' + r.user_id)) + ' · ' + otWhen(r.created_at) + '</small>'
    + (figure ? '<div class="ot-art" data-scene="' + figure.id + '">预览画布</div>' : '')
    + (p.entry ? '<p class="ot2-note">关联入口 · ' + oEsc(p.entry) + '</p>' : '')
    + (p.summary ? '<p class="ot2-note">' + oEsc(p.summary) + '</p>' : '')
    + (p.readme ? '<details class="ot2-more"><summary>看详细说明</summary><pre>' + oEsc(p.readme) + '</pre></details>' : '')
    + (r.files?.length ? oFileLinks(r.files, r.kind === 'new' ? '待审文件' : '整套替换文件')
      : '<small>仅文字说明，未附文件</small>')
    + (r.files?.length && r.kind === 'new' ? '<small>默认所有登录用户可下载。如需限定范围，请先在「应用管理」设置可见范围。</small>' : '')
    + '</div><div class="ot2-row-a">'
    + '<button class="btn sm primary" data-ok="' + r.id + '">通过并发布</button>'
    + '<button class="btn sm ghost" data-no="' + r.id + '">驳回</button></div></div>';
}

function oManageRow(t) {
  const st = OPEN_STATUS[t.status] || ['—', 'wait'];
  return '<div class="ot2-tr"><div><b>' + oEsc(t.name) + '</b><small>' + oEsc(OT_KIND[t.kind] || '工具') + ' · '
    + oEsc(t.slug) + '</small></div>'
    + '<div><span class="chip ' + st[1] + '">' + st[0] + '</span></div>'
    + '<div>' + oEsc(OPEN_VIS[t.visibility] || '') + '</div>'
    + '<div>v' + oEsc(t.version || '') + '</div>'
    + '<div class="ot2-acts">'
    + (t.status === 'published' ? '<button class="btn sm ghost" data-unpub="' + t.id + '">下架</button>'
      : t.status === 'pending' ? '<button class="btn sm ghost" data-review-tab>去审核</button>'
      : t.status === 'rejected' ? ''
      : '<button class="btn sm primary" data-pub="' + t.id + '">发布</button>')
    + '<button class="btn sm ghost" data-vis="' + t.id + '">可见范围</button>'
    + '<button class="btn sm ghost danger" data-del="' + t.id + '">删除</button></div></div>';
}

function oGroupsPane() {
  const groups = OpenStore.groups || [];
  return '<div class="ot2-sec"><h4>新建用户组</h4><div class="ot2-form">'
    + '<input id="ot-g-name" placeholder="组名，如 肾内科课题组"><input id="ot-g-note" placeholder="备注（可选）">'
    + '<button class="btn primary" id="ot-g-add">建组</button></div>'
    + '<p class="ot2-hint">用户组用来控制工具的可见范围：工具设为「指定用户组」后，只有组内成员能看到。</p></div>'
    + (groups.length ? groups.map((g) => '<div class="ot2-sec"><h4>' + oEsc(g.name)
      + '<small>' + (g.member_ids || []).length + ' 人' + (g.note ? ' · ' + oEsc(g.note) : '') + '</small>'
      + '<button class="btn sm ghost danger" data-gdel="' + g.id + '">删除组</button></h4>'
      + '<div class="ot2-members">' + ((g.members || []).map((m) => '<span>' + oEsc(m.nickname || ('用户 ' + m.user_id))
        + ' <i>#' + m.user_id + '</i></span>').join('') || '<em>还没有成员</em>') + '</div>'
      + '<div class="ot2-form"><input id="ot-m-' + g.id + '" value="' + oEsc((g.member_ids || []).join(','))
      + '" placeholder="成员用户 ID，逗号分隔，如 3,7,12"><button class="btn" data-gmem="' + g.id + '">保存成员</button></div>'
      + '</div>').join('') : '<div class="ot2-empty">还没有用户组。</div>');
}

function oPaintPane() {
  const host = document.getElementById('ot-body');
  if (!host) return;
  host.onclick = (e) => {
    const start = e.target.closest?.('[data-start]');
    if (start) oSubmitDialog(null, start.dataset.start);
    else if (e.target.closest?.('#ot-empty-new')) oSubmitDialog();
  };
  if (!OpenStore.loaded) { host.innerHTML = '<div class="ot2-empty">读取中…</div>'; return; }
  const panes = {
    all: () => oExplore(false),
    authors: () => oExplore(true),
    mine: () => (OpenStore.reqs.length ? '<div class="ot2-list">' + OpenStore.reqs.map(oReqRow).join('') + '</div>'
      : oStarter('你还没有提交过作品', '选择一个类别开始，审核进度会显示在这里。')),
    review: () => {
      const pend = OpenStore.pending.filter((r) => r.status === 'pending');
      const done = OpenStore.pending.filter((r) => r.status !== 'pending');
      return (pend.length ? '<div class="ot2-list">' + pend.map(oReviewRow).join('') + '</div>'
        : '<div class="ot2-empty">没有待审核的提交。</div>')
        + (done.length ? '<details><summary class="ot2-h">审核记录 · ' + done.length + '</summary>'
          + '<div class="ot2-list">' + done.map(oReqRow).join('') + '</div></details>' : '');
    },
    manage: () => (OpenStore.items.length ? '<div class="ot2-table"><div class="ot2-tr ot2-th"><div>应用</div><div>状态</div>'
      + '<div>可见范围</div><div>版本</div><div></div></div>' + OpenStore.items.map(oManageRow).join('') + '</div>'
      : '<div class="ot2-empty">还没有应用。审核通过的提交会出现在这里。</div>'),
    groups: () => oGroupsPane(),
  };
  host.innerHTML = (panes[OpenStore.tab] || panes.all)();
  host.querySelectorAll('[data-review-tab]').forEach((button) => {
    button.onclick = () => document.querySelector('#ot-tabs [data-k="review"]').click();
  });
  Creator.preview(host);
  host.querySelectorAll('[data-kind]').forEach(button => {
    button.onclick = () => {
      OpenStore.kind = button.dataset.kind;
      OpenStore.author = null;
      oSyncLocation();
      oPaintPane();
    };
  });
  host.querySelectorAll('[data-author]').forEach(button => {
    button.onclick = () => {
      OpenStore.author = Number(button.dataset.author);
      OpenStore.tab = 'all';
      OpenStore.q = '';
      oSyncLocation();
      oPaintTabs();
      oPaintPane();
    };
  });
  if ($('#ot-author-clear')) $('#ot-author-clear').onclick = () => { OpenStore.author = null; oPaintPane(); };
  if ($('#ot-clear')) $('#ot-clear').onclick = () => { OpenStore.q = ''; oPaintPane(); };
  const q = document.getElementById('ot-q');
  if (q) q.oninput = e => {
    if (e.isComposing) return;
    OpenStore.q = q.value;
    const caret = q.selectionStart;
    oPaintPane();
    $('#ot-q').focus();
    $('#ot-q').setSelectionRange(caret, caret);
  };
  bindPane();
}
