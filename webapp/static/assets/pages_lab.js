/* 技能市场的软件环境和预训练模型。原实验室书签继续跳转到软件环境。 */
(function () {
  'use strict';

  const S = {};
  const ICON_NAME = {
    '通用': 'misc', '统计与机器学习': 'stats', '数学': 'misc', '物理': 'spectra',
    '化学与材料': 'drug', '地球与环境': 'layers', '生命科学': 'omics',
    '工程': 'tools', '医学与临床研究': 'tcm', '社会科学与经济': 'viz', '人文学科': 'library',
  };
  const ICON = new Proxy({}, {
    get: (_, k) => ic(ICON_NAME[k] || (k ? 'dot' : 'layers'), 14),
  });

  // 页面内切换状态、类别和搜索词都使用同一份清单。
  function family(i) {
    const m = i.manifest || {};
    if (S.kind === 'model') {
      if (m.provider) return '模型服务';
      return m.refdata ? '本地权重' : '推理组件';
    }
    if (m.ui_only) return '作图工具';
    return m.entry ? '分析方法' : '软件环境';
  }

  function typeOf(i) {
    return S.kind === 'model' ? i.discipline || '通用' : i.category || '其他';
  }

  function stateLabel(i) {
    const m = i.manifest || {};
    if (m.provider) return m.available ? '已选用' : '未选用';
    if (m.apply_url) return '需注册申请';
    if (m.refdata) return m.available ? '已检测到' : '缺少权重';
    if (m.available != null) return m.available ? '已就绪' : '缺少依赖';
    return '';
  }

  function filterButton(key, value, label, count, current) {
    return '<button type="button" data-' + key + '="' + esc(value) + '" aria-pressed="'
      + (value === current) + '">' + esc(label) + ' <i>' + count + '</i></button>';
  }

  function paintFacets() {
    const host = document.getElementById('lab-facets');
    if (!host) return;
    const keyword = S.q.toLowerCase();
    const matches = S.items.filter((i) => {
      const m = i.manifest || {};
      return [i.name, i.slug, i.version, i.discipline, i.category, i.summary, i.code, m.modules, m.r_packages,
        m.refdata, m.provider, m.entry].join(' ').toLowerCase().includes(keyword);
    });
    const groups = (S.kind === 'model' ? ['本地权重', '推理组件', '模型服务'] : ['软件环境', '分析方法', '作图工具'])
      .filter((key) => matches.some((i) => family(i) === key));
    if (S.family && !groups.includes(S.family)) S.family = '';
    const tabs = document.getElementById('lab-groups');
    tabs.innerHTML = [filterButton('family', '', '全部', matches.length, S.family)]
      .concat(groups.map((key) => filterButton('family', key, key,
        matches.filter((i) => family(i) === key).length, S.family))).join('');
    tabs.onclick = (e) => {
      const b = e.target.closest('[data-family]');
      if (b) {
        Object.assign(S, { family: b.dataset.family, cat: '', avail: '' });
        paintFacets();
      }
    };

    const items = matches.filter((i) => !S.family || family(i) === S.family);
    const facets = new Map();
    items.forEach((i) => facets.set(typeOf(i), (facets.get(typeOf(i)) || 0) + 1));
    if (S.cat && !facets.has(S.cat)) facets.set(S.cat, 0);
    const categories = [['', items.length], ...Array.from(facets).sort((a, b) => b[1] - a[1])];
    host.innerHTML = '<div class="lab-facet-t">' + (S.kind === 'model' ? '按学科' : '按类别') + '</div>'
      + categories.map(([key, n]) => '<button class="lab-facet' + (S.cat === key ? ' on' : '')
        + '" data-c="' + esc(key) + '" aria-pressed="' + (S.cat === key) + '"><span>'
        + (ICON[key] || '') + esc(key || '全部') + '</span><em>' + n + '</em></button>').join('');
    host.onclick = (e) => {
      const b = e.target.closest('[data-c]');
      if (b) {
        S.cat = b.dataset.c;
        S.avail = '';
        paintFacets();
      }
    };
    const selected = items.filter((i) => !S.cat || typeOf(i) === S.cat);
    const states = new Map();
    selected.forEach((i) => {
      const label = stateLabel(i);
      if (label) states.set(label, (states.get(label) || 0) + 1);
    });
    if (S.avail && !states.has(S.avail)) states.set(S.avail, 0);
    const filters = document.getElementById('lab-status');
    filters.innerHTML = states.size ? filterButton('state', '', '全部状态', selected.length, S.avail)
      + Array.from(states).map(([key, n]) => filterButton('state', key, key, n, S.avail)).join('') : '';
    filters.onclick = (e) => {
      const b = e.target.closest('[data-state]');
      if (b) { S.avail = b.dataset.state; paintFacets(); }
    };
    paintItems(selected.filter((i) => !S.avail || stateLabel(i) === S.avail));
  }

  // 工具目录按内核命名，前端页面按工具命名。直接复用图库与专项目录的路由。
  function toolResources(items, charts) {
    const pages = new Map();
    for (const chart of charts) {
      if (!chart.tool) continue;
      pages.set(chart.tool, { name: chart.name, summary: chart.desc, code: chart.en,
        href: '#/figure/' + encodeURIComponent(chart.id), action: '打开作图' });
    }
    const groups = typeof OMICS_MODULES === 'undefined' ? [] : OMICS_MODULES;
    for (const group of groups) {
      if (group.href === '#/table') {
        pages.set('tabletools', { name: group.cn, summary: group.desc, href: group.href, action: '选择工具' });
      }
      for (const item of omList(group.items)) {
        if (!item.tool || item.status !== 'ready' || pages.has(item.tool)) continue;
        pages.set(item.tool, { name: item.name, summary: item.desc, code: item.en,
          href: group.href + '/' + encodeURIComponent(item.id), action: '打开工具' });
      }
    }
    const aliases = { bar3d: 'bar3dtool', areaoverlap: 'area_overlap', heatmatrix: 'heatmap_basic' };
    const entries = new Map((App.catalog?.caps || []).filter((c) => !c.error).map((c) => [c.entry, c]));
    return items.map((i) => {
      const m = i.manifest || {};
      if (m.ui_only) {
        const key = i.slug.replace(/^tk-/, '');
        if (key === 'genetools') {
          return { ...i, name: '基因表处理', summary: '按基因符号合并重复行，或转换基因 ID。',
            links: [['symbolmerge', '符号合并'], ['geneid', 'ID 转换']]
              .filter(([tool]) => pages.has(tool))
              .map(([tool, label]) => ({ href: pages.get(tool).href, label })) };
        }
        const page = pages.get(aliases[key] || key);
        return page ? { ...i, ...page } : i;
      }
      const cap = entries.get(m.entry);
      if (!cap) return i;
      return { ...i, name: cap.title || i.name, summary: cap.desc || i.summary, icon: cap.line,
        href: '#/run/' + encodeURIComponent(m.entry), action: '打开方法' };
    });
  }

  function resourceAction(i) {
    const m = i.manifest || {};
    if (i.links) return i.links.map((link) =>
      '<a class="lnk-go" href="' + esc(link.href) + '">' + esc(link.label) + '</a>').join('');
    if (i.href) return '<a class="lnk-go" href="' + esc(i.href) + '">' + esc(i.action) + '</a>';
    // 需申请的公开数据库：跳对方官网申请，数据不预置在本平台。
    if (m.apply_url) {
      return '<a class="lnk-go" href="' + esc(m.apply_url) + '" target="_blank" rel="noopener noreferrer">'
        + '前往申请</a>';
    }
    if (m.provider && typeof chatShowConfig === 'function') {
      return '<button class="lnk-go" type="button" data-config>模型设置</button>';
    }
    return '';
  }

  function card(i) {
    const m = i.manifest || {};
    const state = stateLabel(i);
    const kind = family(i);
    const name = i.name;
    const summary = i.summary || '';
    const icons = { 本地权重: 'dl', 模型服务: 'cloud', 推理组件: 'cpu', 作图工具: 'figures',
      分析方法: i.icon || 'stats', 'Python 包': 'layers', 'R 包': 'stats',
      '桌面应用': 'projects', '命令行工具': 'tools' };
    const icon = icons[i.category] || icons[kind] || 'cpu';
    const info = m.refdata && !m.available
      ? '本机未检测到权重目录 ' + m.refdata + '，可通过 KUNAI_REFDATA 指定资源根目录。'
      : m.apply_url
        ? '获取方式：' + (m.access || '需在对方官网注册申请') + '。本平台不预置该库数据。'
        : [m.detail, m.hint].filter(Boolean).join(' · ');
    const detail = [i.version, info, summary].filter(Boolean).map((t) => '<div>' + esc(t) + '</div>').join('');
    return '<article class="lab-card">'
      + '<div class="lab-card-h"><span class="tc-ico" data-icon="' + esc(icon) + '">' + ic(icon, 19) + '</span>'
      + '<b title="' + esc(name) + '">' + esc(name) + '</b>'
      + (state ? '<span class="lab-chip ' + (m.available ? 'ok' : 'muted') + '" title="'
        + esc(info) + '">' + esc(state) + '</span>' : '') + '</div>'
      + '<p title="' + esc(summary) + '">' + esc(summary) + '</p>'
      + '<div class="tc-dep"><span class="mk-cat-tag">' + esc(i.category || kind) + '</span>'
      + (i.version ? '<span class="lab-ver" title="' + esc(i.version) + '">' + esc(i.version) + '</span>' : '') + '</div>'
      + '<footer class="lab-card-f"><span>' + esc(i.discipline || '通用') + '</span>'
      + resourceAction(i) + '<button class="lab-expand" aria-expanded="false" type="button">详情 '
      + ic('chevron', 14) + '</button></footer><div class="lab-more" hidden>' + detail + '</div></article>';
  }

  function paintItems(items) {
    const host = document.getElementById('lab-items');
    if (!host) return;
    document.getElementById('lab-count').textContent = items.length + ' 项';
    if (!items.length) {
      host.innerHTML = '<div class="lab-empty">没有匹配的条目。<button type="button" class="btn ghost sm" data-reset>清除筛选</button></div>';
      return;
    }
    const sorted = items.slice().sort((a, b) => Number(b.manifest?.available === true)
      - Number(a.manifest?.available === true));
    host.innerHTML = '<div class="lab-grid">' + sorted.map(card).join('') + '</div>';
  }

  async function refresh(host) {
    const kind = S.kind;
    try {
      const [d, charts] = await Promise.all([
        catalog(kind),
        kind === 'tool' && typeof loadFigCatalog === 'function' ? loadFigCatalog().catch(() => null) : null,
        kind === 'tool' && window.EnsureRoute?.('figures'),
      ]);
      if (!host.isConnected || S.kind !== kind) return;
      S.items = kind === 'tool' ? toolResources(d.items || [], charts?.charts || []) : d.items || [];
      paintFacets();
    } catch (e) {
      if (host.isConnected) host.querySelector('#lab-items').innerHTML = '<div class="lab-empty">加载失败：' + esc(e.message) + '</div>';
    }
  }

  // 导航角标和当前列表同时请求同一清单时复用请求，刷新页面时重新读取实际状态。
  const pending = new Map();
  function catalog(kind) {
    if (!pending.has(kind)) {
      pending.set(kind, api('/api/agent/catalog?kind=' + kind + '&q=').finally(() => pending.delete(kind)));
    }
    return pending.get(kind);
  }

  // pages.js 用顶层 `const Pages = {}` 声明，它与 window.Pages 是两个对象。
  // 技能市场（pages_market.js）读的是前者，所以这里挂到同一个对象上；
  // 两边都挂一份，旧代码里读 window.Pages 的地方也不受影响。
  // eslint-disable-next-line no-undef
  const P = (typeof Pages !== 'undefined') ? Pages : (window.Pages = window.Pages || {});
  window.Pages = window.Pages || P;
  // 注册一个就绪标记：app.js 的路由据此判断"脚本到底跑没跑完"。
  window.__labReady = true;

  const lab = function () {
    location.replace('#/market?sec=tool');
  };

  const labPanel = function (host, kind) {
    if (!host) return;
    Object.assign(S, { kind, cat: '', family: kind === 'tool' ? '软件环境' : '', q: '', avail: '', items: [] });
    host.innerHTML = '<div class="lab-page in-market">'
      + '<div class="mk-toolbar"><div class="mk-controls"><h2>' + (kind === 'model' ? '预训练模型' : '软件环境') + '</h2>'
      + '<div class="mk-query"><input id="lab-q" type="search" aria-label="搜索资源" placeholder="搜索名称、版本、包名…"></div></div>'
      + '<div class="mk-stages" id="lab-groups"></div></div>'
      + '<div class="lab-main">'
      + '  <aside class="lab-facets" id="lab-facets"></aside>'
      + '  <section class="lab-body"><div class="lab-results"><div class="mk-stages" id="lab-status"></div>'
      + '  <span id="lab-count" role="status"></span></div>'
      + '  <div id="lab-items">加载中…</div></section>'
      + '</div></div>';
    const search = host.querySelector('#lab-q');
    let timer;
    search.oninput = () => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        if (!host.isConnected) return;
        S.q = search.value.trim();
        paintFacets();
      }, 140);
    };
    host.querySelector('#lab-items').onclick = (event) => {
      if (event.target.closest('[data-reset]')) {
        search.value = '';
        Object.assign(S, { cat: '', family: '', q: '', avail: '' });
        paintFacets();
      }
      if (event.target.closest('[data-config]')) chatShowConfig();
      const button = event.target.closest('.lab-expand');
      if (!button) return;
      const detail = button.closest('.lab-card').querySelector('.lab-more');
      detail.hidden = !detail.hidden;
      button.setAttribute('aria-expanded', String(!detail.hidden));
    };
    refresh(host);
  };

  /** 工具箱分区的条目数，给技能市场（软件环境 / 预训练模型）与数据集页（内置数据库）的角标用。 */
  const labCounts = async function (kinds) {
    if (!kinds) {
      try { return (await api('/api/agent/catalog/counts')).counts; }
      catch (e) { return {}; }
    }
    const out = {};
    await Promise.all(kinds.map(async (k) => {
      try {
        const d = await catalog(k);
        out[k] = (d.items || []).length;
      } catch (e) { out[k] = null; }
    }));
    return out;
  };

  // 两个对象都挂：技能市场读顶层 Pages，旧代码可能读 window.Pages
  for (const o of new Set([P, window.Pages])) Object.assign(o, { lab, labPanel, labCounts });
})();
