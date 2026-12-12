/* 顶栏通知铃铛：未读红点 + 下拉列表。
 *
 * 三件事：
 *   1. 只轮询 `/api/notify/count`（返回一个数字，不返回正文）。
 *      轮询完整列表的代价是每秒传几十 KB 正文，且每次都触发数据库读。；
 *   2. 打开面板时才拉列表，关掉后不拉；
 *   3. 点某条 → 跳到对应页面并标记已读。**不回传正文**，只发 id。
 *
 * 未登录时（count 返回 0 且 me 未登录）把铃铛藏起来——
 * 一个永远不亮的铃铛比没有铃铛更让人困惑。
 */
(function () {
  if (window.NotifyBell) return;

  const S = { unread: 0, timer: null, open: false, items: [], loggedIn: false };

  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  function ago(ts) {
    const d = Math.max(0, Date.now() / 1000 - (ts || 0));
    if (d < 60) return '刚刚';
    if (d < 3600) return Math.floor(d / 60) + ' 分钟前';
    if (d < 86400) return Math.floor(d / 3600) + ' 小时前';
    const dt = new Date((ts || 0) * 1000);
    return (dt.getMonth() + 1) + '月' + dt.getDate() + '日';
  }

  /* 通知 → 落地页。点进去要能直接看到那一条，而不是回首页再自己找。 */
  function target(n) {
    const p = n.payload || {};
    if (n.kind === 'tool_request') {
      return n.event === 'submitted' && !p.tool_id
        ? '#/opentools'
        : '#/opentools?focus=' + encodeURIComponent(n.ref_id);
    }
    if (n.kind === 'contribution') return '#/contribute?focus=' + encodeURIComponent(n.ref_id);
    return '#/';
  }

  const ICON = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"'
    + ' stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    + '<path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"></path>'
    + '<path d="M13.7 21a2 2 0 0 1-3.4 0"></path></svg>';

  function mount(host) {
    if (!host || host.dataset.mounted === '1') return;
    host.dataset.mounted = '1';
    host.innerHTML = '<div class="nb">'
      + '<button class="btn sm ghost nb-btn" id="nb-btn" title="通知">' + ICON
      + '<i class="nb-dot" id="nb-dot" hidden></i></button>'
      + '<div class="nb-panel" id="nb-panel" hidden>'
      + '<div class="nb-head"><b>通知</b>'
      + '<button class="nb-all" id="nb-all">全部已读</button></div>'
      + '<div class="nb-list" id="nb-list"><div class="nb-empty">暂无通知</div></div>'
      + '</div></div>';

    const btn = host.querySelector('#nb-btn');
    const panel = host.querySelector('#nb-panel');

    btn.onclick = async (e) => {
      e.stopPropagation();
      S.open = !S.open;
      panel.hidden = !S.open;
      if (S.open) await loadList();
    };
    // 点面板外关闭。用 capture 保证即使页面有别的点击处理也能关掉
    document.addEventListener('click', (e) => {
      if (!S.open) return;
      if (!host.contains(e.target)) { S.open = false; panel.hidden = true; }
    }, true);

    host.querySelector('#nb-all').onclick = async () => {
      try {
        await fetch('/api/notify/read', {
          method: 'POST', credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ ids: [] }),
        });
        await refresh();
        await loadList();
      } catch (e) { /* 忽略 */ }
    };

    refresh();
    // 60 秒一轮。再快没有意义——通知的真实来源是"有人审核了我的提交"，
    // 不是秒级事件，而且打太多请求会让服务端日志被淹没。
    if (S.timer) clearInterval(S.timer);
    S.timer = setInterval(refresh, 60000);
  }

  async function refresh() {
    try {
      const r = await fetch('/api/notify/count', { credentials: 'same-origin' });
      if (!r.ok) { S.loggedIn = false; paint(); return; }
      const d = await r.json();
      S.unread = d.unread || 0;
      S.loggedIn = true;
      paint();
    } catch (e) { /* 网络抖动不隐藏铃铛 */ }
  }

  function paint() {
    const dot = document.getElementById('nb-dot');
    const box = document.querySelector('.nb');
    if (!dot || !box) return;
    dot.hidden = S.unread <= 0;
    dot.textContent = S.unread > 99 ? '99+' : String(S.unread);
    // 未登录时把铃铛整体淡出（不是 display:none，避免布局跳动）
    box.style.opacity = S.loggedIn ? '1' : '.35';
    box.style.pointerEvents = S.loggedIn ? '' : 'none';
  }

  async function loadList() {
    const list = document.getElementById('nb-list');
    if (!list) return;
    list.innerHTML = '<div class="nb-empty">加载中…</div>';
    try {
      const r = await fetch('/api/notify?limit=20', { credentials: 'same-origin' });
      if (!r.ok) { list.innerHTML = '<div class="nb-empty">请先登录</div>'; return; }
      const d = await r.json();
      S.items = d.items || [];
      if (!S.items.length) { list.innerHTML = '<div class="nb-empty">暂无通知</div>'; return; }
      list.innerHTML = S.items.map((n) => '<div class="nb-item' + (n.unread ? ' new' : '')
        + '" data-id="' + n.id + '" data-go="' + esc(target(n)) + '">'
        + '<div class="nb-t">' + esc(n.title) + (n.unread ? '<i></i>' : '') + '</div>'
        + '<div class="nb-b">' + esc(n.body || '') + '</div>'
        + '<div class="nb-m">' + ago(n.created_at) + '</div></div>').join('');
      list.querySelectorAll('.nb-item').forEach((el) => {
        el.onclick = async () => {
          const id = +el.dataset.id;
          try {
            await fetch('/api/notify/read', {
              method: 'POST', credentials: 'same-origin',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ ids: [id] }),
            });
          } catch (e) { /* 已读失败不挡跳转 */ }
          await refresh();
          location.hash = el.dataset.go.replace(/^#/, '');
          S.open = false;
          document.getElementById('nb-panel').hidden = true;
        };
      });
    } catch (e) {
      list.innerHTML = '<div class="nb-empty">加载失败</div>';
    }
  }

  /* 顺带填侧栏「技能市场」的计数。
   * 写死在 HTML 里迟早和真实数量对不上（一开始我写了 858，那只是截图上别人的数字），
   * 用户点进去发现只有 99 个会觉得坏了。 */
  async function paintMarketCount() {
    const el = document.getElementById('nav-mk-cnt');
    if (!el) return;
    try {
      const r = await fetch('/api/market/stats', { credentials: 'same-origin' });
      if (!r.ok) return;
      const d = await r.json();
      const n = (d.by_status && d.by_status.approved) || 0;
      el.textContent = n ? String(n) : '';
    } catch (e) { /* 忽略 */ }
  }

  window.NotifyBell = { mount: mount, refresh: refresh, paintMarketCount: paintMarketCount };
})();
