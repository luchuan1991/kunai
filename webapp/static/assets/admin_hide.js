/* 管理员删除内置卡片：在列表页点「管理内容」，点选卡片后确认删除。
 * 删除只是对所有用户隐藏（记录在 /api/admin/hidden），可在「已删除」里恢复。
 * 各页卡片结构不同，这里按选择器识别卡片，不改各页的渲染函数。 */
'use strict';

const HideAdmin = (() => {
  const text = (el, sel) => ((sel ? el.querySelector(sel) : el)?.textContent || '')
    .trim().replace(/\s+/g, ' ').slice(0, 120);
  const drawTpl = id => typeof DrawCore !== 'undefined' ? DrawCore.TEMPLATES.find(t => t.id === id) : null;
  const drawAsset = id => typeof DrawAssets !== 'undefined' ? DrawAssets.byId(id) : null;
  const SCOPES = {
    projects: {sel: '#pt-list .rp-tpl[data-tpl]', id: el => el.dataset.tpl, title: el => text(el, '.rp-tpl-t')},
    papers: {sel: '.pr-plist .pr-prow[data-paper]', id: el => el.dataset.paper, title: el => text(el, 'b'),
      box: el => el.closest('li') || el},
    datasets: {sel: '.dsw-card[data-ds]', id: el => el.dataset.ds, title: el => text(el, 'h3')},
    stats: {sel: '#sx-ms .sx-m[data-entry]', id: el => el.dataset.entry,
      title: el => (el.childNodes[0]?.textContent || '').trim()},
    figures: {sel: '.figcard[data-open]', id: el => el.dataset.open, title: el => text(el, '.figmeta b')},
    templates: {sel: '.fl-template, .d-tplcell[data-tpl]',
      id: el => el.dataset.tpl || el.querySelector('[data-fltpl]')?.dataset.fltpl ||
        el.querySelector('[data-layout]')?.dataset.layout,
      title: (el, id) => drawTpl(id)?.zh || text(el)},
    assets: {sel: '.d-asset-card',
      id: el => { const b = el.querySelector('[data-asset],[data-icon]'); return b && (b.dataset.asset || b.dataset.icon); },
      title: (el, id) => drawAsset(id)?.zh || text(el)},
    skills: {sel: '.mk-card[data-detail]', id: el => el.dataset.detail, title: el => text(el, '.mk-c-t')},
    tools: {sel: '#tool-list .tool-card:not(.an):not(.sw)',
      id: el => el.querySelector('[data-open]')?.dataset.open || el.querySelector('b[title]')?.title,
      title: el => text(el, 'b')},
  };
  const ROUTES = new Set(['projects', 'papers', 'datasets', 'stats', 'figures', 'figlab', 'market']);
  let names = {projects: '研究方案', papers: '经典论文参考', datasets: '数据集', stats: '临床统计',
    figures: '数据作图', templates: '科研模板', assets: '科研素材库', skills: '技能市场', tools: '批处理工具'};
  let hidden = {};
  let admin = false;
  let on = false;
  let queued = false;
  let bar = null;
  const picked = new Map();

  const gone = (scope, id) => !!hidden[scope]?.has(String(id));
  const seg = () => location.hash.replace(/^#\/?/, '').split('?')[0].split('/');
  const onPage = () => ROUTES.has(seg()[0]) && !(seg()[0] === 'figlab' && seg()[1] === 'e');

  const ready = (async () => {
    try {
      const d = await api('/api/hidden');
      hidden = Object.fromEntries(Object.entries(d.hidden || {}).map(([k, v]) => [k, new Set(v)]));
      if (d.scopes) names = {...names, ...d.scopes};
    } catch { hidden = {}; }
  })();

  // 只在前端定义的列表（方案模板、科研模板、素材）在渲染前剔除，分类计数才准。
  // 素材只过滤检索，不动 byId，已保存的画布照常显示。
  function pruneList(list, scope) {
    if (!Array.isArray(list) || !hidden[scope]?.size) return;
    const keep = list.filter(t => !gone(scope, t.id));
    if (keep.length && keep.length !== list.length) list.splice(0, list.length, ...keep);
  }
  function prune() {
    if (typeof PROJECT_TPL !== 'undefined') pruneList(PROJECT_TPL, 'projects');
    if (typeof DrawCore !== 'undefined') pruneList(DrawCore.TEMPLATES, 'templates');
    if (typeof DrawAssets !== 'undefined' && !DrawAssets._ahSearch) {
      const search = DrawAssets.search;
      DrawAssets._ahSearch = search;
      DrawAssets.search = function (...args) {
        return search.apply(this, args).filter(a => !gone('assets', a.id));
      };
    }
  }

  function cardAt(target) {
    if (!target?.closest) return null;
    for (const [scope, s] of Object.entries(SCOPES)) {
      const el = target.closest(s.sel);
      const id = el && s.id(el);
      if (id) return {scope, el, id};
    }
    return null;
  }

  function schedule() {
    if (queued) return;
    queued = true;
    // 不用 requestAnimationFrame：后台标签页和部分内嵌浏览器里它不触发，栏目会一直不出现
    setTimeout(paint, 0);
  }

  function paint() {
    queued = false;
    for (const [scope, s] of Object.entries(SCOPES)) {
      for (const el of document.querySelectorAll(s.sel)) {
        const id = s.id(el);
        if (!id) continue;
        (s.box ? s.box(el) : el).classList.toggle('ah-gone', gone(scope, id));
        el.classList.toggle('ah-card', on);
        el.classList.toggle('ah-pick', on && picked.has(scope + '|' + id));
      }
    }
    paintBar();
  }

  function paintBar() {
    if (!bar) return;
    bar.hidden = !admin || !onPage();
    if (bar.hidden) return;
    const n = picked.size;
    // 卡片区的 DOM 变化会触发重画，栏目内容没变时不改写，避免观察器反复触发
    const html = on
      ? '<span class="ah-n" role="status">' + (n ? '已选 ' + n + ' 项' : '点选要删除的卡片') + '</span>' +
        '<button type="button" class="btn sm" data-ah="all">全选可见</button>' +
        (n ? '<button type="button" class="btn sm" data-ah="clear">清空</button>' : '') +
        '<button type="button" class="btn sm ah-del" data-ah="del"' + (n ? '' : ' disabled') + '>删除所选</button>' +
        '<button type="button" class="btn sm ghost" data-ah="trash">已删除</button>' +
        '<button type="button" class="btn sm ghost" data-ah="done">完成</button>'
      : '<button type="button" class="btn sm" data-ah="start">管理内容</button>' +
        '<button type="button" class="btn sm ghost" data-ah="trash">已删除</button>';
    if (bar.innerHTML !== html) bar.innerHTML = html;
  }

  function toggle(hit) {
    const key = hit.scope + '|' + hit.id;
    if (picked.has(key)) picked.delete(key);
    else picked.set(key, {scope: hit.scope, id: hit.id, title: SCOPES[hit.scope].title(hit.el, hit.id)});
    schedule();
  }

  function selectVisible() {
    for (const [scope, s] of Object.entries(SCOPES)) {
      for (const el of document.querySelectorAll(s.sel)) {
        const id = s.id(el);
        if (!id || gone(scope, id) || !el.getClientRects().length) continue;
        picked.set(scope + '|' + id, {scope, id, title: s.title(el, id)});
      }
    }
    schedule();
  }

  function setMode(next) {
    on = next;
    picked.clear();
    schedule();
  }

  function groups(list) {
    const out = new Map();
    for (const item of list) {
      if (!out.has(item.scope)) out.set(item.scope, []);
      out.get(item.scope).push(item);
    }
    return out;
  }

  function dialog(html, onClose) {
    const d = document.createElement('dialog');
    d.className = 'ah-dialog';
    d.innerHTML = html;
    d.addEventListener('close', () => { onClose(d.returnValue, d); d.remove(); });
    document.body.append(d);
    d.showModal();
    return d;
  }

  function confirmRemove(list) {
    const rows = list.slice(0, 8).map(x => '<li><span>' + esc(x.title || x.id) + '</span><small>' +
      esc(names[x.scope] || x.scope) + '</small></li>').join('') +
      (list.length > 8 ? '<li class="ah-more">另外 ' + (list.length - 8) + ' 项</li>' : '');
    return new Promise(resolve => dialog(
      '<form method="dialog"><h2>删除 ' + list.length + ' 项内容？</h2>' +
      '<p>删除后所有用户都看不到这些卡片。用户已保存的画布、方案和已安装的技能不受影响，可在「已删除」中恢复。</p>' +
      '<ul>' + rows + '</ul><footer><button class="btn ghost" value="cancel" autofocus>取消</button>' +
      '<button class="btn ah-del" value="ok">删除 ' + list.length + ' 项</button></footer></form>',
      value => resolve(value === 'ok')));
  }

  async function post(path, scope, items) {
    for (let i = 0; i < items.length; i += 500) {
      const part = items.slice(i, i + 500);
      await api(path, {method: 'POST', body: JSON.stringify({
        scope, ids: part.map(x => x.id),
        titles: Object.fromEntries(part.map(x => [x.id, String(x.title || '').slice(0, 200)])),
      })});
    }
  }

  async function remove() {
    const list = [...picked.values()];
    if (!list.length || !await confirmRemove(list)) return;
    let done = 0;
    try {
      for (const [scope, items] of groups(list)) {
        await post('/api/admin/hidden', scope, items);
        if (!hidden[scope]) hidden[scope] = new Set();
        items.forEach(x => hidden[scope].add(String(x.id)));
        done += items.length;
      }
    } catch (e) {
      toast('删除失败：' + e.message, true);
    }
    if (!done) return;
    toast('已删除 ' + done + ' 项，可在「已删除」中恢复');
    picked.clear();
    schedule();
    await refresh(list);
  }

  // 缓存的目录要重新取，计数才会跟着变
  async function refresh(list) {
    if (typeof DS !== 'undefined') DS.cat = null;
    if (typeof FigState !== 'undefined') FigState.catalog = null;
    if (list.some(x => x.scope === 'stats')) {
      try { App.catalog = await api('/api/caps/catalog'); } catch { /* 下次进入时再取 */ }
    }
    prune();
    if (typeof route === 'function') route();
  }

  async function trash() {
    let data;
    try { data = await api('/api/admin/hidden'); }
    catch (e) { toast('读取已删除内容失败：' + e.message, true); return; }
    const items = data.items || [];
    const rows = items.map((x, i) => '<li><label><input type="checkbox" name="r" value="' + i + '"><span>' +
      esc(x.title || x.id) + '</span></label><small>' + esc(x.scope_name || x.scope) + ' · ' +
      esc(x.hidden_by) + ' · ' + fmtTime(x.hidden_at) + '</small></li>').join('');
    dialog('<form method="dialog"><h2>已删除的内容</h2>' +
      (items.length ? '<p>勾选后恢复，所有用户会重新看到这些卡片。</p><ul>' + rows + '</ul>'
        : '<p>还没有删除过内容。</p>') +
      '<footer><button class="btn ghost" value="cancel">关闭</button>' +
      (items.length ? '<button class="btn primary" value="ok" disabled>恢复所选</button>' : '') +
      '</footer></form>', async (value, d) => {
      if (value !== 'ok') return;
      const chosen = [...d.querySelectorAll('input[name=r]:checked')].map(c => items[+c.value]);
      try {
        for (const [scope, list] of groups(chosen)) await post('/api/admin/hidden/restore', scope, list);
        toast('已恢复 ' + chosen.length + ' 项');
        location.reload();
      } catch (e) { toast('恢复失败：' + e.message, true); }
    }).addEventListener('change', e => {
      const ok = e.currentTarget.querySelector('button[value=ok]');
      if (ok) ok.disabled = !e.currentTarget.querySelector('input[name=r]:checked');
    });
  }

  function init() {
    bar = document.createElement('div');
    bar.id = 'ah-bar';
    bar.hidden = true;
    bar.setAttribute('role', 'region');
    bar.setAttribute('aria-label', '内容管理');
    document.body.append(bar);
    bar.onclick = e => {
      const act = e.target.closest('[data-ah]')?.dataset.ah;
      if (act === 'start') setMode(true);
      else if (act === 'done') setMode(false);
      else if (act === 'all') selectVisible();
      else if (act === 'clear') { picked.clear(); schedule(); }
      else if (act === 'del') remove();
      else if (act === 'trash') trash();
    };
    // 管理模式下点卡片只切换选中，不打开详情或运行
    document.addEventListener('click', e => {
      if (!on || e.target.closest('#ah-bar, .ah-dialog')) return;
      const hit = cardAt(e.target);
      if (!hit) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      toggle(hit);
    }, true);
    document.addEventListener('keydown', e => {
      if (!on) return;
      if (e.key === 'Escape' && !document.querySelector('.ah-dialog')) { setMode(false); return; }
      if (e.key !== 'Enter' && e.key !== ' ') return;
      const hit = cardAt(e.target);
      if (!hit) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      toggle(hit);
    }, true);
    document.addEventListener('dragstart', e => { if (on && cardAt(e.target)) e.preventDefault(); }, true);
    window.addEventListener('hashchange', () => setMode(false));
    new MutationObserver(schedule).observe(document.body, {childList: true, subtree: true});
    fetchCurrentAccount().then(me => {
      admin = !!me?.user?.is_admin;
      schedule();
    }).catch(() => {});
    ready.then(schedule);
  }

  // 页面脚本按路由懒加载：载入完成、渲染之前先剔除被隐藏的模板和素材。
  // 本文件须在 app.js 之前加载，首个路由才会经过这里。
  if (typeof window.EnsureRoute === 'function') {
    const ensure = window.EnsureRoute;
    window.EnsureRoute = head => Promise.all([ensure(head), ready]).then(([loaded]) => {
      prune();
      return loaded;
    });
  }
  document.addEventListener('DOMContentLoaded', init);

  return {ready, prune, init};
})();
