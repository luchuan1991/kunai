/* 工具卡按需加载器
 *
 * 为什么改：index.html 原来一次性挂 635 个 <script>（11.5 MB JS），每次整页打开都要
 * 请求 + 解析全部工具卡，数据作图首屏 DOMContentLoaded 要 3.4 s。
 * 工具卡是「点哪张加载哪张」的，没必要在首页就把 272 张卡的脚本全解析一遍。
 *
 * 用法：EnsureTool('lqc').then(() => Pages['tool_lqc'](view, chart))
 *  - 清单在第一次调用时才拉（/assets/tool_manifest.js），首屏更轻；
 *  - 同一张卡重复调用只加载一次（Promise 缓存）；
 *  - 内核先于页面，多个内核按清单顺序串行，保证依赖顺序与原来一致。
 */
(function (root) {
  'use strict';
  const loaded = Object.create(null);
  let manP = null;

  function loadSrc(src) {
    if (loaded[src]) return loaded[src];
    loaded[src] = new Promise(function (ok, bad) {
      const s = document.createElement('script');
      s.src = src;
      s.async = false;
      s.onload = function () { ok(src); };
      s.onerror = function () {
        delete loaded[src];
        bad(new Error('脚本加载失败：' + src));
      };
      document.head.appendChild(s);
    });
    return loaded[src];
  }

  function loadManifest() {
    if (!manP) manP = loadSrc('/assets/tool_manifest.js').catch(function (error) {
      manP = null;
      throw error;
    });
    return manP;
  }

  /* Pages 是 const 声明，只存在于全局词法作用域，window.Pages 取不到 */
  function pagesOf() {
    try { return (typeof Pages !== 'undefined') ? Pages : (root.Pages || null); }
    catch (e) { return root.Pages || null; }
  }

  const sharedCores = {
    gplannt: ['geoannt'], de2: ['edger'], go: ['kegg'], doenrich: ['kegg'],
    kegggene: ['kegg', 'doenrich'], gogene: ['kegg', 'doenrich'], gsva: ['ssgsea'],
  };
  for (const id of ['betaheat', 'betabar', 'annotree', 'alphadiv', 'pcoa', 'pcoacen']) {
    sharedCores[id] = ['betatree'];
  }
  for (const id of [
    'abletter', 'cdfcomp', 'bezierbox', 'corbubble', 'corrhist', 'diffbox', 'diffbubble',
    'difflin', 'diffbar', 'linebar', 'matrixstar', 'matrixletter', 'multiline', 'pairedscatter',
    'plink', 'posthoc', 'rsopt', 'propensity', 'twocnt', 'twovanova', 'twoline', 'tseries', 'stackbox',
  ]) {
    sharedCores[id] = ['corrheat'];
  }

  function ensure(id) {
    return loadManifest().then(function () {
      const m = (root.TOOL_MANIFEST || {})[id];
      if (!m) throw new Error('没有这张卡的前端脚本：' + id);
      // 部分内核跨目录调用，初次直达时也必须先载入其依赖。
      const sources = [];
      for (const dependency of sharedCores[id] || []) {
        sources.push(...root.TOOL_MANIFEST[dependency].c);
      }
      sources.push(...(m.c || []));
      return Promise.all(sources.map(loadSrc)).then(function () { return loadSrc(m.p); });
    });
  }

  root.EnsureTool = ensure;
  /* 各处「有 tool 就走工具页」的通用接管：没有前端页就先拉脚本再重入，
     拉不到（清单里没有 / 网络失败）就把 __noFront 记在条目上，让调用方走原来的后备渲染。 */

  /* 路由级按需资源：插图排版的矢量素材有一兆多，只有 #/figlab 用得上，
     没必要让每个页面都先把它解析一遍。 */
  const ROUTE_ASSETS = {
    figlab: [
      '/assets/draw_assets.js?v=20261127q',
      '/assets/draw_assets_ext.js?v=20261213d',
      '/assets/draw_assets_ext2.js?v=20261127q',
      '/assets/draw_assets_medical.js?v=20261213d',
      '/assets/draw_assets_ai_grid.js?v=20261127q',
      '/assets/draw_vectors.js?v=20261214creator',
      '/assets/pages_draw.js?v=20261214creator'
    ]
  };
  // Inert template: the server versions each URL, and only the requested page downloads it.
  const routes = new Map();
  const template = document.getElementById('route-scripts');
  if (template) {
    for (const script of template.content.querySelectorAll('script[data-routes]')) {
      for (const name of script.dataset.routes.split(' ')) {
        if (!routes.has(name)) routes.set(name, []);
        routes.get(name).push(script.getAttribute('src'));
      }
    }
  }

  root.EnsureRoute = function (head) {
    // async=false preserves classic script execution order while downloads overlap.
    const list = routes.get(head) || [];
    const extra = Object.hasOwn(ROUTE_ASSETS, head) ? ROUTE_ASSETS[head] : [];
    return Promise.all(list.concat(extra).map(loadSrc));
  };

  root.OpenToolPage = function (view, item, retry) {
    if (!item || !item.tool) return false;
    const PG = pagesOf();
    if (PG && PG['tool_' + item.tool]) return false;
    if (!root.EnsureTool || item.__noFront) return false;
    /* 同一张卡最多试两轮：脚本 200 但没注册上（页面自身报错）时，
       不能再 Promise.then 里无限重入 —— 微任务死循环会把渲染进程直接拖崩 */
    item.__toolTries = (item.__toolTries || 0) + 1;
    if (item.__toolTries > 2) { item.__noFront = true; return false; }
    if (view) {
      view.innerHTML = '<div class="empty" style="padding:28px">正在载入「'
        + String(item.name || item.tool) + '」…</div>';
    }
    const route = location.hash;
    ensure(item.tool).then(function () {
      if (route !== location.hash) return;
      const P2 = pagesOf();
      if (P2 && P2['tool_' + item.tool]) { retry(); return; }
      item.__noFront = true;
      if (root.console) console.warn('[tool] 脚本已加载但没注册页面：' + item.tool);
      retry();
    }).catch(function (e) {
      if (route !== location.hash) return;
      item.__noFront = true;
      if (root.console) console.warn('[tool]', item.tool, e && e.message);
      retry();
    });
    return true;
  };

})(window);
