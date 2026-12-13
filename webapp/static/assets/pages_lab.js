/* 实验室（#/lab）：平台自带的科研工具箱，只读。
 *
 * 为什么要有独立页面
 * ------------------
 * 之前实验室只是科研工作台里的一层抽屉（点「实验室」按钮弹出）。用户不知道
 * 点进去还有一整套软件/数据库/模型，反馈是"我没有看到实验室"。侧栏给入口、
 * 变成正规页面之后，"有哪些工具、缺什么、怎么装"一眼可见。
 *
 * 数据源与工作台抽屉完全一致（/api/agent/catalog），不另建一套；
 * 详情弹窗复用技能市场的文件树组件（sOpenPkg），避免两处各写一遍。
 */
(function () {
  'use strict';

  const S = {
    kind: 'skill',
    discipline: '全部',
    q: '',
    items: [],
    disc: [],
    counts: {},
    installed: {},     // name -> true，来自 /api/market/installed
    loaded: false,
  };

  const TABS = [
    ['skill', '技能', '装到平台里的工作方法，能看 SKILL.md 与脚本'],
    ['tool', '软件与工具', '本机已装或可装的运行时、算法库'],
    ['database', '内置数据库', '参考数据集与知识库'],
    ['model', '预训练模型', '基础模型与权重'],
  ];

  /* 学科图标走 icons.js 的 SVG：emoji 在 Windows 字体里会变成彩色或方框，和侧栏线稿图标混在一起很乱 */
  const ICON_NAME = {
    '通用': 'misc', '统计与机器学习': 'stats', '数学': 'misc', '物理': 'spectra',
    '化学与材料': 'drug', '地球与环境': 'layers', '生命科学': 'omics',
    '工程': 'tools', '医学与临床研究': 'tcm', '社会科学与经济': 'viz', '人文学科': 'library',
  };
  const ICON = new Proxy({}, {
    get: (_, k) => (typeof ic === 'function' ? ic(ICON_NAME[k] || 'dot', 14) : ''),
  });

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');

  function kb(n) {
    n = Number(n) || 0;
    if (n >= 1048576) return (n / 1048576).toFixed(1) + ' MB';
    if (n >= 1024) return (n / 1024).toFixed(n >= 10240 ? 0 : 1) + ' KB';
    return n + ' B';
  }

  async function load() {
    const qs = new URLSearchParams({ kind: S.kind, q: S.q || '' });
    const d = await api('/api/agent/catalog?' + qs.toString());
    if (S.kind !== qs.get('kind') || (S.q || '') !== qs.get('q')) return;
    S.items = d.items || [];
    S.disc = d.disciplines || [];
    S.counts = d.counts || {};
    S.loaded = true;
    // 已安装状态只对技能有意义（软件/数据库/模型本身就是仓里的东西).
    // 单独一次请求，失败不影响列表——安装按钮默认显示「安装」。
    if (S.kind === 'skill' && (!S.installedAt || Date.now() - S.installedAt > 30000)) {
      try {
        const ins = await api('/api/market/installed');
        S.installed = {};
        (ins.rows || []).forEach((r) => { S.installed[r.name] = true; });
        S.installedAt = Date.now();
      } catch (e) { /* 未登录或接口不可用时忽略 */ }
    }
  }

  function shell() {
    return '<div class="lab-page">'
      + '<div class="lab-head">'
      + '<div><p class="lab-sub">平台自带的科研工具箱：'
      + '技能、软件与工具、内置数据库、预训练模型。均为只读，点卡片名称可看包内容。</p></div>'
      + '<div class="lab-search"><input id="lab-q" type="search" placeholder="搜索名称或简介…" '
      + 'value="' + esc(S.q) + '"></div></div>'
      + '<div class="lab-tabs" id="lab-tabs"></div>'
      + '<div class="lab-main">'
      + '  <aside class="lab-facets" id="lab-facets"></aside>'
      + '  <section class="lab-body"><div class="lab-count" id="lab-count"></div>'
      + '  <div id="lab-items"></div></section>'
      + '</div></div>';
  }

  function paintTabs() {
    const host = document.getElementById('lab-tabs');
    if (!host) return;
    host.innerHTML = TABS.map(([k, cn, tip]) => '<button class="lab-tab'
      + (S.kind === k ? ' on' : '') + '" data-k="' + k + '" title="' + esc(tip) + '">'
      + esc(cn) + '<em>' + (S.counts[k] || 0) + '</em></button>').join('');
    host.querySelectorAll('.lab-tab').forEach((b) => {
      b.onclick = async () => {
        S.kind = b.dataset.k;
        S.discipline = '全部';
        S.q = '';
        const q = document.getElementById('lab-q');
        if (q) q.value = '';
        paintTabs();
        await refresh();
      };
    });
  }

  /* 软件与工具分两大类：本机要装的软件（有安装探测）和平台内置的分析工具。
   * 原来 792 条只按学科分组，Python 包、R 包、命令行程序和平台作图工具混在一起，找不到。 */
  const SOFT_CATS = ['Python 包', 'R 包', '命令行工具', '桌面应用', '运行时'];
  function bigType(i) {
    return SOFT_CATS.includes(i.category) || (i.manifest && i.manifest.available != null)
      ? '软件环境' : '平台分析工具';
  }
  function typeOf(i) { return i.category || '其他'; }

  function facetBtn(key, val, label, n, on) {
    return '<button class="lab-facet' + (on ? ' on' : '') + '" data-' + key + '="' + esc(val) + '">'
      + '<span>' + label + '</span><em>' + n + '</em></button>';
  }

  function paintToolFacets(host) {
    const all = S.items;
    const types = {};
    all.forEach((i) => {
      const b = bigType(i);
      const t = typeOf(i);
      types[b] = types[b] || {};
      types[b][t] = (types[b][t] || 0) + 1;
    });
    const ready = all.filter((i) => i.manifest && i.manifest.available === true).length;
    const missing = all.filter((i) => i.manifest && i.manifest.available === false).length;
    host.innerHTML = '<div class="lab-facet-t">分类</div>'
      + facetBtn('c', '全部', '全部', all.length, S.cat === '全部')
      + ['软件环境', '平台分析工具'].filter((b) => types[b]).map((b) => {
        const n = Object.values(types[b]).reduce((a, x) => a + x, 0);
        return '<div class="lab-facet-g">' + facetBtn('c', 'big:' + b, '<b>' + b + '</b>', n, S.cat === 'big:' + b)
          + Object.entries(types[b]).sort((a, c) => c[1] - a[1]).map(([t, k]) =>
            facetBtn('c', t, '<i class="lab-dot"></i>' + esc(t), k, S.cat === t)).join('') + '</div>';
      }).join('')
      + (ready || missing ? '<div class="lab-facet-t">安装状态</div>'
        + facetBtn('a', '全部', '全部', all.length, S.avail === '全部')
        + facetBtn('a', 'ok', '已就绪', ready, S.avail === 'ok')
        + facetBtn('a', 'no', '未安装', missing, S.avail === 'no') : '');
    host.querySelectorAll('[data-c]').forEach((b) => {
      b.onclick = () => { S.cat = b.dataset.c; paintFacets(); paintItems(); };
    });
    host.querySelectorAll('[data-a]').forEach((b) => {
      b.onclick = () => { S.avail = b.dataset.a; paintFacets(); paintItems(); };
    });
  }

  function paintFacets() {
    const host = document.getElementById('lab-facets');
    if (!host) return;
    if (S.kind === 'tool') { paintToolFacets(host); return; }
    // 数据库、模型按学科分；软件与工具按类型分（见 paintToolFacets）
    const total = S.items.length;
    host.innerHTML = '<div class="lab-facet-t">学科</div>'
      + '<button class="lab-facet' + (S.discipline === '全部' ? ' on' : '')
      + '" data-d="全部"><span>全部</span><em>' + total + '</em></button>'
      + S.disc.map((d) => '<button class="lab-facet'
        + (S.discipline === d.name ? ' on' : '') + '" data-d="' + esc(d.name) + '">'
        + '<span>' + (ICON[d.name] || '•') + ' ' + esc(d.name) + '</span>'
        + '<em>' + d.count + '</em></button>').join('');
    host.querySelectorAll('.lab-facet').forEach((b) => {
      b.onclick = () => { S.discipline = b.dataset.d; paintFacets(); paintItems(); };
    });
  }

  function card(i) {
    const mf = i.manifest || {};
    const avail = mf.available === false
      ? '<span class="lab-chip err" title="' + esc(mf.hint || '') + '">未安装</span>'
      : (mf.available === true ? '<span class="lab-chip ok">已就绪</span>' : '');
    const openable = S.kind === 'skill';
    const icon = S.kind === 'model' ? (ICON_NAME[i.discipline] || 'dl') : 'cpu';
    return '<div class="lab-card' + (mf.available === false ? ' off' : '') + '">'
      + '<div class="lab-card-h"><span class="tc-ico" data-icon="' + icon + '">' + ic(icon, 19) + '</span>'
      + '<b class="' + (openable ? 'lab-open' : '') + '"'
      + (openable ? ' data-open="' + esc(i.slug) + '" title="点开看包内容"' : ' title="' + esc(i.name) + '"')
      + '>' + esc(i.name) + '</b>'
      + avail + '</div>'
      + (i.version ? '<div class="lab-ver" title="' + esc(i.version) + '">' + esc(i.version) + '</div>' : '')
      + '<p title="' + esc(i.summary || '') + '">' + esc(i.summary || '') + '</p>'
      + (mf.available === false && mf.hint
        ? '<div class="lab-hint">' + esc(mf.hint) + '</div>' : '')
      + '<div class="lab-card-f"><span>' + esc(i.discipline || '通用')
      + (i.category ? ' · ' + esc(i.category) : '') + '</span>'
      + '<span class="lab-card-act">'
      + (openable
        ? '<button class="btn sm ghost" data-open="' + esc(i.slug) + '">详情</button>'
        : '')
      + (openable
        ? (S.installed[i.slug]
          ? '<button class="btn sm ghost" data-uninst="' + esc(i.slug) + '">已安装</button>'
          : '<button class="btn sm primary" data-inst="' + esc(i.slug) + '">安装</button>')
        : '')
      + '</span></div></div>';
  }

  function paintItems() {
    const host = document.getElementById('lab-items');
    const cnt = document.getElementById('lab-count');
    if (!host) return;
    let items = S.items;
    const isTool = S.kind === 'tool';
    if (isTool) {
      const c = S.cat || '全部';
      if (c.startsWith('big:')) items = items.filter((i) => bigType(i) === c.slice(4));
      else if (c !== '全部') items = items.filter((i) => typeOf(i) === c);
      if (S.avail === 'ok') items = items.filter((i) => i.manifest && i.manifest.available === true);
      if (S.avail === 'no') items = items.filter((i) => i.manifest && i.manifest.available === false);
    } else if (S.discipline !== '全部') {
      items = items.filter((i) => (i.discipline || '通用') === S.discipline);
    }
    if (cnt) cnt.textContent = items.length + ' 项';
    if (!items.length) {
      host.innerHTML = '<div class="lab-empty">没有匹配的条目。换个关键词，或切到其他分类。</div>';
      return;
    }
    if (S.kind === 'model') {
      host.innerHTML = '<div class="lab-grid">' + items.map(card).join('') + '</div>';
      return;
    }
    const groups = {};
    items.forEach((i) => {
      const k = isTool ? typeOf(i) : (i.discipline || '通用');
      (groups[k] = groups[k] || []).push(i);
    });
    host.innerHTML = Object.keys(groups).map((k) => ''
      + '<div class="lab-group"><h4>' + (ICON[k] || '•') + ' ' + esc(k)
      + '<em>' + groups[k].length + '</em></h4>'
      + '<div class="lab-grid">' + groups[k].map(card).join('') + '</div></div>').join('');
    host.querySelectorAll('[data-open]').forEach((el) => {
      el.onclick = () => {
        if (window.Pages && Pages.pkgDetail) Pages.pkgDetail(el.dataset.open);
      };
    });
    // 卡片外直接安装：不必先点开详情再找按钮（用户反馈过这个多余步骤）
    host.querySelectorAll('[data-inst]').forEach((b) => {
      b.onclick = () => toggleInstall(b.dataset.inst, true, b);
    });
    host.querySelectorAll('[data-uninst]').forEach((b) => {
      b.onclick = () => toggleInstall(b.dataset.uninst, false, b);
    });
  }

  /** 安装 / 卸载。按钮就地改文案，不整页重绘（重绘会让滚动位置跳掉）。 */
  async function toggleInstall(name, install, btn) {
    const old = btn.textContent;
    btn.disabled = true;
    btn.textContent = install ? '安装中…' : '卸载中…';
    try {
      await api('/api/market/' + (install ? 'install/' : 'uninstall/')
        + encodeURIComponent(name), { method: 'POST' });
      S.installed[name] = install;
      btn.textContent = install ? '已安装' : '安装';
      btn.className = 'btn sm ' + (install ? 'ghost' : 'primary');
      // 换掉绑定的动作：同一个按钮上装完立刻变卸载
      btn.onclick = () => toggleInstall(name, !install, btn);
      toast(install ? '已安装 ' + name : '已卸载 ' + name);
    } catch (e) {
      btn.textContent = old;
      toast(e.message, true);
    } finally {
      btn.disabled = false;
    }
  }

  async function refresh() {
    try {
      await load();
    } catch (e) {
      const host = document.getElementById('lab-items');
      if (host) host.innerHTML = '<div class="lab-empty">加载失败：' + esc(e.message) + '</div>';
      return;
    }
    // counts 只反映**当前 tab** 的条目数，另外三个 tab 的角标得另外取。
    // 不取的话「软件与工具 0 / 内置数据库 0」会一直挂在上面，
    // 用户以为这几类什么也没有，而实际有 792 个工具、24 个库。
    paintTabs();
    paintFacets();
    paintItems();
    if (document.getElementById('lab-tabs')) fillCounts();
  }

  /** 并行补齐四个 tab 的总数。只取计数，不落 DOM 列表。 */
  async function fillCounts() {
    const kinds = TABS.map((t) => t[0]);
    await Promise.all(kinds.map(async (k) => {
      if (S.counts[k]) return;              // 当前 tab 已有
      try {
        const d = await api('/api/agent/catalog?kind=' + k + '&q=');
        S.counts[k] = (d.items || []).length;
      } catch (e) { S.counts[k] = -1; }
    }));
    // 只更新数字，不重绘整个 tab 条（重绘会打断点击态）
    const host = document.getElementById('lab-tabs');
    if (!host) return;
    host.querySelectorAll('.lab-tab').forEach((b) => {
      const n = S.counts[b.dataset.k];
      const em = b.querySelector('em');
      if (em) em.textContent = (n == null || n < 0) ? '—' : n;
    });
  }

  function bindSearch() {
    const q = document.getElementById('lab-q');
    if (!q) return;
    let timer;
    q.oninput = () => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        if (!q.isConnected) return;
        S.q = q.value.trim();
        refresh();
      }, 200);
    };
  }

  // pages.js 用顶层 `const Pages = {}` 声明，它与 window.Pages 是两个对象。
  // 技能市场（pages_market.js）读的是前者，所以这里挂到同一个对象上；
  // 两边都挂一份，旧代码里读 window.Pages 的地方也不受影响。
  // eslint-disable-next-line no-undef
  const P = (typeof Pages !== 'undefined') ? Pages : (window.Pages = window.Pages || {});
  window.Pages = window.Pages || P;
  // 注册一个就绪标记：app.js 的路由据此判断"脚本到底跑没跑完"。
  window.__labReady = true;

  /* 实验室已并入技能市场：#/lab 只做跳转，旧书签不 404。
   * 技能市场里「软件与工具 / 内置数据库 / 预训练模型」三个分区由下面的 labPanel 渲染。 */
  const lab = function () {
    location.replace('#/market?sec=tool');
  };

  /** 在技能市场里渲染一个工具箱分区（kind = tool | database | model）。没有自己的 tab 条。 */
  const labPanel = function (host, kind) {
    if (!host) return;
    S.kind = kind;
    S.discipline = '全部';
    S.cat = '全部';
    S.avail = '全部';
    S.q = '';
    host.innerHTML = '<div class="lab-page in-market">'
      + '<div class="lab-head"><h2>' + (kind === 'model' ? '预训练模型' : '软件环境') + '</h2>'
      + '<div class="lab-search"><input id="lab-q" type="search" placeholder="搜索名称或简介…"></div></div>'
      + '<div class="lab-main">'
      + '  <aside class="lab-facets" id="lab-facets"></aside>'
      + '  <section class="lab-body"><div class="lab-count" id="lab-count"></div>'
      + '  <div id="lab-items"></div></section>'
      + '</div></div>';
    bindSearch();
    refresh();
  };

  /** 工具箱分区的条目数，给技能市场（软件环境 / 预训练模型）与数据集页（内置数据库）的角标用。 */
  const labCounts = async function (kinds) {
    const out = {};
    await Promise.all((kinds || ['tool', 'model']).map(async (k) => {
      try {
        const d = await api('/api/agent/catalog?kind=' + k + '&q=');
        out[k] = (d.items || []).length;
      } catch (e) { out[k] = null; }
    }));
    return out;
  };

  // 两个对象都挂：技能市场读顶层 Pages，旧代码可能读 window.Pages
  for (const o of new Set([P, window.Pages])) Object.assign(o, { lab, labPanel, labCounts });
})();
