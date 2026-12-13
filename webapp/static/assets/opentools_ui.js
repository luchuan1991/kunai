/* 工具开放平台（#/opentools）新版界面。
 *
 * 替换 pages_opentools.js 里的页面外壳、流程条、分区条和行模板（同名顶层函数，后加载的生效）；
 * 数据加载 oLoad、交互绑定 bindPane、弹窗 oDetail / oSubmitDialog / oVisDialog 沿用原实现。
 *
 * 版式按工作流排：
 *   普通用户：浏览工具 → 提交我的工具 → 在「我的提交」里看进度
 *   管理员  ：先处理「待审核」（有待审时默认打开这一区）→ 工具管理 → 用户组
 * 流程条直接反映当前数字：我提交了几条、几条在等审核、发布了几个。
 */
'use strict';

const OT_KIND = { tool: '工具', skill: '技能', database: '数据库', model: '模型', pipeline: '流程' };

function otIcon(name, size) { return window.KWF ? KWF.icon(name, size || 18) : ''; }

Pages.opentools = async function (view) {
  setTitle('工具开放平台', '<a href="#/">科研工作台</a> / 工具开放平台', 'opentools');
  view.onclick = null;
  let me = null;
  try { me = await api('/api/account/me'); } catch (e) { me = null; }
  OpenStore.me = me;
  OpenStore.canManage = !!(me && me.user && me.user.is_admin);
  OpenStore.loaded = false;

  view.innerHTML = '<div class="ot2">'
    + '<header class="ot2-head"><p>把用得顺手的分析脚本开放给同领域的人。提交后由管理员审核，通过即发布。</p>'
    + '<button class="btn primary" id="ot-new">' + ic('upload', 16) + ' 提交工具</button></header>'
    + '<ol class="ot2-flow" id="ot-flow" aria-label="提交流程"></ol>'
    + '<nav class="ot2-tabs" id="ot-tabs" aria-label="工具开放平台分区"></nav>'
    + '<div class="ot2-body" id="ot-body"><div class="ot2-empty">读取中…</div></div>'
    + '</div>';
  document.getElementById('ot-new').onclick = () => oSubmitDialog();
  if (new URLSearchParams(location.hash.split('?')[1]).get('submit') === '1') {
    history.replaceState(null, '', '#/opentools');
    oSubmitDialog();
  }
  oPaintTabs();
  await oLoad();
  // 管理员进来时有待审核就直接落在待审核：这是他在这个页面最该先做的事
  const pend = (OpenStore.pending || []).filter((r) => r.status === 'pending').length;
  if (OpenStore.canManage && pend && OpenStore.tab === 'all' && !OpenStore._autoReview) {
    OpenStore._autoReview = true;
    OpenStore.tab = 'review';
    oPaintTabs();
    oPaintPane();
  }
};

function oPaintFlow() {
  const host = document.getElementById('ot-flow');
  if (!host) return;
  const mine = OpenStore.reqs || [];
  const pend = (OpenStore.pending || []).filter((r) => r.status === 'pending').length;
  const myPend = mine.filter((r) => r.status === 'pending').length;
  const published = (OpenStore.items || []).filter((t) => t.status === 'published').length;
  const steps = [
    ['projects', '提交', '上传工具文件，填写版本和用法', mine.length ? '我提交了 ' + mine.length + ' 条' : '还没有提交'],
    ['admin', '审核', '管理员下载原件，核对用途与安全',
      OpenStore.canManage ? (pend ? pend + ' 条等你审核' : '没有待审核') : (myPend ? myPend + ' 条审核中' : '通常 3 个工作日内')],
    ['opentools', '发布', '获授权的用户可在详情中下载', '已发布 ' + published + ' 个'],
  ];
  host.innerHTML = steps.map(([ic, name, desc, stat], i) => {
    const hot = i === 1 && (OpenStore.canManage ? pend : myPend);
    return '<li class="ot2-step' + (hot ? ' hot' : '') + '"><span class="ot2-step-ic">' + otIcon(ic, 20) + '</span>'
      + '<span class="ot2-step-t"><b><em>' + (i + 1) + '</em>' + name + '</b><small>' + desc + '</small></span>'
      + '<span class="ot2-step-s">' + oEsc(stat) + '</span></li>';
  }).join('');
}

function oPaintTabs() {
  const pend = (OpenStore.pending || []).filter((r) => r.status === 'pending').length;
  const tabs = [['all', '浏览工具', (OpenStore.items || []).filter((t) => t.status === 'published').length],
    ['mine', '我的提交', (OpenStore.reqs || []).length]];
  if (OpenStore.canManage) {
    tabs.push(['review', '待审核', pend], ['manage', '工具管理', (OpenStore.items || []).length],
      ['groups', '用户组', (OpenStore.groups || []).length]);
  }
  const host = document.getElementById('ot-tabs');
  if (!host) return;
  host.innerHTML = tabs.map(([k, cn, n]) => '<button type="button" class="ot2-tab' + (OpenStore.tab === k ? ' on' : '')
    + (k === 'review' && n ? ' hot' : '') + '" data-k="' + k + '"' + (OpenStore.tab === k ? ' aria-current="page"' : '') + '>'
    + cn + (OpenStore.loaded ? '<i>' + n + '</i>' : '') + '</button>').join('');
  host.querySelectorAll('.ot2-tab').forEach((b) => {
    b.onclick = () => { OpenStore.tab = b.dataset.k; oPaintTabs(); oPaintPane(); };
  });
}

/* 原 oLoad 最后只画流程条和内容区，分区角标要跟着数据刷新 */
const _otLoad = oLoad;
// eslint-disable-next-line no-func-assign
oLoad = async function () { await _otLoad(); oPaintTabs(); };

function oCard(t) {
  const st = OPEN_STATUS[t.status] || ['—', 'wait'];
  const tags = (t.tags || []).slice(0, 3).map((x) => '<span class="ot2-tag">' + oEsc(x) + '</span>').join('');
  return '<article class="ot2-card" data-id="' + t.id + '">'
    + '<header><span class="ot2-kind">' + oEsc(OT_KIND[t.kind] || '工具') + '</span>'
    + (t.status !== 'published' ? '<span class="chip ' + st[1] + '">' + st[0] + '</span>' : '') + '</header>'
    + '<h3>' + oEsc(t.name) + '</h3>'
    + '<p>' + oEsc(t.summary || '暂无说明') + '</p>'
    + (tags ? '<div class="ot2-tags">' + tags + '</div>' : '')
    + '<footer><span>' + oEsc(t.discipline || '通用') + ' · v' + oEsc(t.version || '0.1.0') + '</span>'
    + '<a href="#" class="btn sm ghost" data-detail="' + t.id + '">查看详情</a></footer></article>';
}

function otWhen(ts) { return ts ? new Date(ts * 1000).toLocaleString('zh-CN', { hour12: false }) : ''; }

function oReqRow(r) {
  const st = r.status === 'pending' ? ['审核中', 'warn'] : r.status === 'approved' ? ['已通过', 'ok'] : ['已驳回', 'err'];
  const name = (r.payload && r.payload.name) || r.tool_name || '—';
  return '<div class="ot2-row"><span class="ot2-row-ic">' + otIcon(r.kind === 'new' ? 'projects' : 'gear', 18) + '</span>'
    + '<div class="ot2-row-t"><b>' + oEsc(name) + '</b>'
    + '<small>' + (r.kind === 'new' ? '新工具' : '维护申请')
    + (r.payload?.version ? ' · v' + oEsc(r.payload.version) : '') + ' · 提交于 ' + otWhen(r.created_at) + '</small>'
    + oFileLinks(r.files, '提交原件')
    + (r.review_note ? '<p class="ot2-note">审核意见：' + oEsc(r.review_note) + '</p>' : '')
    + '</div><span class="chip ' + st[1] + '">' + st[0] + '</span></div>';
}

function oReviewRow(r) {
  const p = r.payload || {};
  return '<div class="ot2-row ot2-review"><span class="ot2-row-ic">' + otIcon(r.kind === 'new' ? 'projects' : 'gear', 18) + '</span>'
    + '<div class="ot2-row-t"><b>' + oEsc(p.name || r.tool_name || '—') + '</b>'
    + '<small>' + (r.kind === 'new' ? '新工具' : '维护申请') + (p.kind ? ' · ' + oEsc(OT_KIND[p.kind] || p.kind) : '')
    + (p.version ? ' · v' + oEsc(p.version) : '')
    + ' · ' + oEsc(r.submitter || ('用户 ' + r.user_id)) + ' · ' + otWhen(r.created_at) + '</small>'
    + (p.summary ? '<p class="ot2-note">' + oEsc(p.summary) + '</p>' : '')
    + (p.readme ? '<details class="ot2-more"><summary>看详细说明</summary><pre>' + oEsc(p.readme) + '</pre></details>' : '')
    + (r.files?.length ? oFileLinks(r.files, r.kind === 'new' ? '待审文件' : '整套替换文件')
      : '<small>仅文字说明，未附文件</small>')
    + (r.files?.length && r.kind === 'new' ? '<small>默认所有登录用户可下载。如需限定范围，请先在「工具管理」设置可见范围。</small>' : '')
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
  host.onclick = (e) => { if (e.target && e.target.id === 'ot-empty-new') oSubmitDialog(); };
  if (!OpenStore.loaded) { host.innerHTML = '<div class="ot2-empty">读取中…</div>'; return; }
  const myId = (OpenStore.me && OpenStore.me.user && OpenStore.me.user.id) || 0;
  const panes = {
    all: () => {
      const rows = OpenStore.items.filter((t) => t.status === 'published' || (t.owner_id && myId === t.owner_id));
      return '<div class="ot2-bar"><input id="ot-q" type="search" placeholder="搜索工具名称、说明或标签" value="'
        + oEsc(OpenStore.q) + '"><span>' + rows.length + ' 个工具</span></div>'
        + (rows.length ? '<div class="ot2-grid">' + rows.map(oCard).join('') + '</div>'
          : '<div class="ot2-empty big"><h3>' + (OpenStore.q ? '没有匹配「' + oEsc(OpenStore.q) + '」的工具' : '还没有发布的工具') + '</h3>'
            + '<p>谁写了好用的脚本，谁就提交上来。第一个提交审核通过后会出现在这里。</p>'
            + '<div class="ot2-empty-act"><button class="btn primary" id="ot-empty-new">提交我的第一个工具</button>'
            + '<a class="btn ghost" href="#/market">去技能市场看看</a></div>'
            + '<dl class="ot2-faq"><div><dt>能提交什么</dt><dd>分析脚本、批量处理流程、绘图模板、数据清洗规则</dd></div>'
            + '<div><dt>要提交什么</dt><dd>工具包或脚本、版本和说明，可附 README 与示例数据</dd></div>'
            + '<div><dt>审核看什么</dt><dd>用途是否明确、会不会执行危险操作、数据是否外传</dd></div></dl></div>');
    },
    mine: () => (OpenStore.reqs.length ? '<div class="ot2-list">' + OpenStore.reqs.map(oReqRow).join('') + '</div>'
      : '<div class="ot2-empty">还没有提交过。<button class="btn sm primary" id="ot-empty-new">提交工具</button></div>'),
    review: () => {
      const pend = OpenStore.pending.filter((r) => r.status === 'pending');
      const done = OpenStore.pending.filter((r) => r.status !== 'pending');
      return (pend.length ? '<div class="ot2-list">' + pend.map(oReviewRow).join('') + '</div>'
        : '<div class="ot2-empty">没有待审核的提交。</div>')
        + (done.length ? '<details><summary class="ot2-h">审核记录 · ' + done.length + '</summary>'
          + '<div class="ot2-list">' + done.map(oReqRow).join('') + '</div></details>' : '');
    },
    manage: () => (OpenStore.items.length ? '<div class="ot2-table"><div class="ot2-tr ot2-th"><div>工具</div><div>状态</div>'
      + '<div>可见范围</div><div>版本</div><div></div></div>' + OpenStore.items.map(oManageRow).join('') + '</div>'
      : '<div class="ot2-empty">还没有工具。审核通过的提交会出现在这里。</div>'),
    groups: () => oGroupsPane(),
  };
  host.innerHTML = (panes[OpenStore.tab] || panes.all)();
  host.querySelectorAll('[data-review-tab]').forEach((button) => {
    button.onclick = () => document.querySelector('#ot-tabs [data-k="review"]').click();
  });
  const q = document.getElementById('ot-q');
  if (q) {
    q.oninput = (e) => {
      clearTimeout(q._t);
      q._t = setTimeout(() => { OpenStore.q = e.target.value.trim(); oLoad(); }, 320);
    };
  }
  bindPane();
}
