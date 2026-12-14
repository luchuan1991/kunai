/* 技能市场（#/market）：左侧分类、中间技能卡、右上「添加技能」。
 *
 * 与实验室页的分工：
 *   实验室 = 平台自带的科研工具箱（软件、数据库、模型、内置技能），只读；
 *   技能市场 = 可安装的第三方技能，可上传、可从 GitHub 拉、可让智能体代做。
 * 两者混在一页会让用户分不清"这个东西要不要装"。
 */
(function () {
  if (!window.Pages) window.Pages = {};

  const S = {
    rows: [], catsCn: [], cat: '', stage: '', q: '', tab: 'all', isAdmin: false,
    total: 0, tabCounts: {}, partial: false, error: '',
  };

  /* 卡片简介截断：优先在标点处断开，不要在词中间切。
   * 生硬 slice(0,90) 会把「…趋势线、热图、森林图」截成「…森林」——
   * fig4sci 那条 555 字描述就断在"森林图"的"森林"上，看起来像出错。
   * 退回顺序：句号 → 分号 → 逗号 → 空格 → 硬截。阈值 0.55，断点太靠前不如多留一点。
   */
  function brief(text, n) {
    // 先切掉「触发词：…」段落。它是给智能体做匹配用的关键词表，
    // 放在卡片简介里占掉大半行、对用户没有信息量。
    // 只影响展示，数据库里的原文不动，详情页仍能看到。
    const t = String(text || '')
      .replace(/\s+/g, ' ')
      .replace(/[。；;]?\s*触发词[：:].*$/, '')
      .replace(/\s*不适用[：:].*$/, '')
      .trim();
    if (!t) return '暂无描述';
    if (t.length <= n) return t;
    const head = t.slice(0, n);
    const marks = ['。', '；', '. ', '; ', '，', ', ', ' '];
    for (const mark of marks) {
      const i = head.lastIndexOf(mark);
      if (i >= n * 0.55) return head.slice(0, i + (mark.endsWith(' ') ? 1 : 0)) + '…';
    }
    return head + '…';
  }

  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  function toast(m, bad) {
    if (window.toast) return window.toast(m, bad);
    alert(m);
  }

  async function api(url, opt) {
    const r = await fetch(url, Object.assign({ credentials: 'same-origin' }, opt || {}));
    if (!r.ok) {
      let msg = '请求失败（' + r.status + '）';
      try {
        const d = await r.json();
        msg = (d.detail && (d.detail.message || d.detail)) || msg;
      } catch (e) { /* 非 JSON */ }
      throw Object.assign(new Error(msg), { status: r.status });
    }
    return r.json();
  }

  /* ---------------- 渲染 ---------------- */
  const clinical = '临床科研工作台';
  const categoryIcons = {
    '选题与设计': 'wizard', '文献与检索': 'library', '数据处理': 'data',
    '统计分析': 'stats', '绘图与展示': 'figures', '论文写作': 'paper',
    '审稿与核验': 'review', [clinical]: 'studio', '机器学习': 'ml',
    '大模型工具': 'llm', '生物与医学': 'cell', '化学与材料': 'drug',
    '物理与量子': 'spectra', '数据库与云': 'cloud', '编程与工程': 'tools',
  };
  const stages = ['全流程', '选题', '检索', '设计', '实施', '分析', '写作', '转化'];

  function stageFilters(matching) {
    if (S.cat !== clinical || S.partial) return '';
    const items = matching.filter((r) => r.cat_cn === clinical);
    return '<div class="mk-stages" aria-label="临床研究阶段">' + ['', ...stages].map((v) => {
      const count = v ? items.filter((r) => r.stage === v).length : items.length;
      if (v && !count && v !== S.stage) return '';
      return '<button type="button" data-stage="' + v + '" aria-pressed="' + (S.stage === v) + '">'
        + (v || '全部阶段') + ' <i>' + count + '</i></button>';
    }).join('') + '</div>';
  }

  function mount(view) {
    window.__mkView = view;
    view.innerHTML = '<div class="mk">'
      + '<div class="mk-head">'
      + '  <div><h2>技能市场</h2>'
      + '    <p class="sub">按研究任务查找技能，安装后在科研工作台调用。</p></div>'
      + (S.isAdmin ? '  <button class="btn sm ghost" id="mk-groups" title="合并功能相近的技能">'
        + '合并管理</button>' : '')
      + (S.isAdmin ? '  <button class="btn" id="mk-sync" title="把实验室里全部技能同步到市场">'
        + '⟳ 同步全部</button>' : '')
      + '  <button class="btn primary" id="mk-add">+ 添加技能</button>'
      + '</div>'
      + '<div class="mk-tabs" id="mk-tabs"></div>'
      + '<div class="mk-body"><aside class="mk-side"></aside>'
      + '<div class="mk-main">'
      + '<div class="mk-search"><input id="mk-q" type="search" aria-label="搜索技能"'
      + ' placeholder="搜索技能、用途或标签" value="' + esc(S.q) + '"><span role="status"></span></div>'
      + '<div class="mk-grid"></div>'
      + '<button type="button" class="btn ghost sm" id="mk-more" hidden>加载更多</button>'
      + '</div></div></div>';

    view.querySelector('#mk-add').onclick = openAdd;
    const gb = view.querySelector('#mk-groups');
    if (gb) gb.onclick = openGroups;
    // 管理员：一键把磁盘上的全部技能同步进市场。
    // 实验室扫磁盘、市场读表，两者口径不同会让数量对不上；
    // 这个按钮是那条链路的显式补入口，不用再去跑脚本。
    const sb = view.querySelector('#mk-sync');
    if (sb) {
      sb.onclick = async () => {
        sb.disabled = true;
        sb.textContent = '同步中…';
        try {
          const d = await api('/api/market/admin/sync-disk', { method: 'POST' });
          toast(`已同步：新增 ${d.added}，更新 ${d.updated}，共 ${d.scanned} 个`);
          location.reload();
        } catch (e) {
          toast('同步失败：' + e.message, true);
          sb.disabled = false;
          sb.textContent = '⟳ 同步全部';
        }
      };
    }
    const q = view.querySelector('#mk-q');
    let timer;
    q.oninput = () => {
      clearTimeout(timer);
      timer = setTimeout(() => { if (q.isConnected) paint(view); }, 120);
    };
    // 一次绑定，后续批次及筛选结果都可直接操作。
    view.querySelector('.mk').onclick = (event) => {
      const b = event.target.closest('button, a');
      if (b?.matches('[data-install]')) return install(b.dataset.install, view);
      if (b?.matches('[data-uninstall]')) return uninstall(b.dataset.uninstall, view);
      if (b?.matches('[data-review]')) return reviewOne(b.dataset.review, b.dataset.act, view);
      const item = event.target.closest('.mk-card[data-detail]');
      if (item && (!b || b.matches('.mk-c-t'))) return Pages.pkgDetail(item.dataset.detail);
      if (b?.id === 'mk-retry') return load(view);
      if (b?.matches('[data-cat]')) {
        S.cat = b.dataset.cat;
        S.stage = '';
      } else if (b?.matches('[data-stage]')) {
        S.stage = b.dataset.stage;
      } else if (b?.matches('.mk-tab, #mk-reset')) {
        Object.assign(S, { tab: b.dataset.tab || 'all', cat: '', stage: '' });
        q.value = '';
      } else return;
      clearTimeout(timer);
      paint(view);
    };
  }

  let moreObserver;
  function paint(view, keep = false, retainDepth = false) {
    moreObserver?.disconnect();
    moreObserver = null;
    S.q = view.querySelector('#mk-q').value;
    const matching = filterRows();
    const counts = new Map();
    matching.forEach((r) => counts.set(r.cat_cn, (counts.get(r.cat_cn) || 0) + 1));
    const rows = matching.filter((r) => (!S.cat || r.cat_cn === S.cat) && (!S.stage || r.stage === S.stage));
    if (S.cat === clinical) rows.sort((a, b) => stages.indexOf(a.stage) - stages.indexOf(b.stage));
    const completeCounts = S.partial && !S.q && S.tab === 'all';
    const count = n => S.partial && !completeCounts ? '…' : n;
    view.querySelector('#mk-tabs').innerHTML = tabBtn('all', '全部技能', S.total)
      + tabBtn('installed', '已安装', S.tabCounts.installed)
      + (S.isAdmin ? tabBtn('pending', '待审核', S.tabCounts.pending) : '')
      + (S.tabCounts.mine ? tabBtn('mine', '我的提交', S.tabCounts.mine) : '');
    view.querySelector('.mk-side').innerHTML = '<div class="mk-side-t">按用途分类</div>'
      + '<button class="mk-cat' + (S.cat === '' ? ' on' : '') + '" data-cat="">'
      + ic('layers', 15) + '全部分类 <i>' + count(completeCounts ? S.total : matching.length) + '</i></button>'
      + S.catsCn.map((c) => '<button class="mk-cat'
        + (S.cat === c.name ? ' on' : '') + '" data-cat="' + esc(c.name) + '"'
        + ' title="' + esc(c.desc || '') + '">'
        + ic(categoryIcons[c.name] || 'misc', 15) + esc(c.name)
        + ' <i>' + count(completeCounts ? c.n : counts.get(c.name) || 0) + '</i></button>').join('');
    const grid = view.querySelector('.mk-grid');
    const more = view.querySelector('#mk-more');
    const status = view.querySelector('.mk-search span');
    status.textContent = S.partial ? (S.error ? '列表未加载完' : '正在加载其余技能…') : rows.length + ' 项技能';
    grid.setAttribute('aria-busy', String(S.partial && !S.error));
    view.querySelector('.mk-stages')?.remove();
    grid.insertAdjacentHTML('beforebegin', stageFilters(matching));
    more.hidden = true;
    if (S.error) {
      status.innerHTML = '其余技能加载失败 <button type="button" class="btn ghost sm" id="mk-retry">重试</button>';
      status.title = S.error;
    } else status.removeAttribute('title');
    if (!rows.length) {
      grid.innerHTML = S.partial ? '' : '<div class="mk-empty">'
        + (S.q ? '没有匹配「' + esc(S.q) + '」的技能' : '当前筛选下没有技能')
        + '<button type="button" class="btn ghost sm" id="mk-reset">清除筛选</button></div>';
      return;
    }

    // 保留已显示的首批卡片和按钮焦点；下滑接近末尾时再追加下一屏。
    const previous = grid.querySelectorAll('.mk-card');
    let shown = keep && previous.length && previous.length <= rows.length
      && Array.from(previous).every((el, i) => el.dataset.detail === rows[i].name) ? previous.length : 0;
    if (!shown) grid.replaceChildren();
    const first = retainDepth ? Math.max(12, previous.length) : 12;
    const append = () => {
      const end = Math.min(rows.length, shown + (shown ? 24 : first));
      grid.insertAdjacentHTML('beforeend', rows.slice(shown, end).map(card).join(''));
      shown = end;
      more.hidden = shown === rows.length;
      if (more.hidden) moreObserver?.disconnect();
    };
    if (!shown || shown < rows.length) append();
    more.onclick = append;
    if (!more.hidden && window.IntersectionObserver) {
      const observer = new IntersectionObserver(entries => {
        if (observer === moreObserver && more.isConnected && entries.some(e => e.isIntersecting)) append();
      }, { rootMargin: '500px' });
      moreObserver = observer;
      observer.observe(more);
    }
  }

  function tabBtn(k, label, n) {
    return '<button class="mk-tab' + (S.tab === k ? ' on' : '') + '" data-tab="' + k + '">'
      + label + ' <i>' + (n || 0) + '</i></button>';
  }

  function isSubmission(r) {
    return r.mine && ['upload', 'github', 'agent'].includes(r.source);
  }

  function filterRows() {
    let rows = S.rows || [];
    if (S.tab === 'installed') rows = rows.filter((r) => r.installed);
    if (S.tab === 'pending') rows = rows.filter((r) => r.status === 'uploaded');
    if (S.tab === 'mine') rows = rows.filter(isSubmission);
    // 搜索必须在**本地**过滤，不能只靠服务端重新拉。
    // 之前漏了这一步：输入框有值、界面却还是全部 99 张，
    // 用户会以为搜索坏了（冒烟测出一条 99→99 才发现）。
    if (S.q) {
      const k = S.q.trim().toLowerCase();
      rows = rows.filter((r) => (r.name + ' ' + (r.title || '') + ' '
        + (r.description || r.summary || '') + ' ' + (r.cat_cn || '') + ' '
        + (r.display_name || '') + ' ' + (r.workflow_tags || []).join(' ') + ' '
        + (r.category || '')).toLowerCase().includes(k));
    }
    return rows;
  }

  function card(r) {
    const installed = r.installed;
    const pending = r.status === 'uploaded' || r.status === 'rejected';
    const src = { upload: '上传', github: 'GitHub', builtin: '内置', kunai: '内置', agent: '智能体' }[r.source]
      || r.source || '';
    let actions = '';
    if (pending && S.isAdmin) {
      actions = '<button class="btn sm primary" data-review="' + esc(r.name)
        + '" data-act="approved">通过</button>'
        + '<button class="btn sm ghost" data-review="' + esc(r.name)
        + '" data-act="rejected">驳回</button>';
    } else if (r.status === 'rejected') {
      actions = '<span class="chip err">已驳回</span>';
    } else if (pending) {
      actions = '<span class="chip wait">待审核</span>';
    } else if (r.present === false) {
      actions = '<span class="chip warn">缺少技能文件</span>'
        + (installed ? '<button class="btn sm ghost" data-uninstall="' + esc(r.name) + '">卸载</button>' : '');
    } else if (installed) {
      actions = '<button class="btn sm ghost" title="卸载此技能" data-uninstall="' + esc(r.name) + '">卸载</button>'
        + '<a class="btn sm primary" href="#/studio?skill=' + encodeURIComponent(r.name)
        + '" title="在科研工作台中引用这个技能">去使用 ' + ic('arrowRight', 13) + '</a>';
    } else if (r.status === 'approved' || r.status === 'installed') {
      actions = '<button class="btn sm primary" data-install="' + esc(r.name) + '">安装</button>';
    } else {
      actions = '<span class="chip wait">待审核</span>';
    }
    const name = r.display_name || r.title || r.name;
    const stageIcons = { 选题: 'wizard', 检索: 'library', 设计: 'projects', 实施: 'approve',
      分析: 'stats', 写作: 'paper', 转化: 'serving' };
    const icon = stageIcons[r.stage] || categoryIcons[r.cat_cn] || 'layers';
    const summary = r.description || r.summary || '查看技能说明与包内文件';
    const tags = r.workflow_tags || [r.cat_cn || '其他'];
    return '<article class="mk-card' + (installed ? ' on' : '') + '" data-detail="' + esc(r.name) + '">'
      + '<div class="mk-c-h"><span class="tc-ico" data-icon="' + icon + '">' + ic(icon, 19) + '</span>'
      + '<b><button class="mk-c-t" title="' + esc(name + ' · ' + r.name) + '">'
      + esc(name) + '</button></b><span class="mk-src">' + esc(src) + '</span></div>'
      + '<p class="mk-c-d" title="' + esc(summary) + '">' + esc(brief(summary, 110)) + '</p>'
      + '<div class="tc-dep">' + tags.map((tag) => '<span class="mk-cat-tag">' + esc(tag)
        + '</span>').join('') + '</div>'
      + (r.status === 'rejected' && r.review_note ? '<p class="mk-reason">驳回原因：' + esc(r.review_note) + '</p>' : '')
      + '<div class="mk-c-f">'
      + '<span class="mk-c-v">v' + esc(r.version || '1.0.0') + '</span>'
      // 合并组：卡面标出还有几个相近实现，点开详情能切换
      + (r.variants && r.variants.length
        ? '<span class="mk-c-n">含 ' + r.variants.length + ' 个相近实现</span>' : '')
      + (r.installs ? '<span class="mk-c-n">' + r.installs + ' 人安装</span>' : '')
      + '<span class="mk-c-act">' + actions + '</span></div>'
      + '</article>';
  }

  /* ---------------- 数据 ---------------- */
  let activeLoad;
  async function load(view) {
    if (!view?.isConnected) return;
    activeLoad?.abort();
    const request = new AbortController();
    activeLoad = request;
    const current = () => !request.signal.aborted && view.isConnected;
    const mounted = () => !!view.querySelector('.mk');
    const fresh = !mounted();
    // 已有筛选或安装、审核后刷新，直接取完整快照，不闪回默认页。
    let preview = fresh && !S.q && !S.cat && S.tab === 'all';
    if (!fresh && S.error) {
      S.error = '';
      paint(view, true);
    }
    try {
      do {
        const d = await api('/api/market/skills?status=all&cards=' + (preview ? 'preview' : 'all'),
          { signal: request.signal });
        if (!current()) return;
        const rows = d.rows || [];
        const remount = !mounted() || !!d.is_admin !== S.isAdmin;
        const keep = !remount && S.partial && S.rows.every((r, i) =>
          JSON.stringify(r) === JSON.stringify(rows[i]));
        S.rows = rows;
        S.total = d.total ?? rows.length;
        S.isAdmin = !!d.is_admin;
        S.catsCn = d.categories_cn || [];
        S.tabCounts = d.tab_counts || {
          installed: rows.filter(r => r.installed).length,
          pending: rows.filter(r => r.status === 'uploaded').length,
          mine: rows.filter(isSubmission).length,
        };
        S.partial = preview && rows.length < S.total;
        S.error = '';
        if ((S.tab === 'pending' && !S.isAdmin) || (S.tab === 'mine' && !S.tabCounts.mine)) S.tab = 'all';
        SEC_N.skill = S.total;
        const nav = document.getElementById('mk-secs');
        if (nav) paintSecs(nav, 'skill');
        if (remount) mount(view);
        paint(view, keep, !fresh);
        preview = false;
      } while (S.partial);
    } catch (e) {
      if (!current()) return;
      if (mounted() && S.partial && ![401, 403].includes(e.status)) {
        S.error = e.message;
        paint(view, true);
      } else {
        view.innerHTML = '<div class="mk-empty">加载失败：' + esc(e.message)
          + '<button type="button" class="btn ghost sm" id="mk-retry">重试</button></div>';
        view.querySelector('#mk-retry').onclick = () => load(view);
      }
    }
  }

  async function install(name, view) {
    try {
      await api('/api/market/install/' + encodeURIComponent(name), { method: 'POST' });
      toast('已安装 ' + name);
      await load(view);
    } catch (e) { toast(e.message, true); }
  }

  async function uninstall(name, view) {
    if (!confirm('卸载「' + name + '」？技能文件会保留在库里，随时可以再装。')) return;
    try {
      await api('/api/market/uninstall/' + encodeURIComponent(name), { method: 'POST' });
      toast('已卸载');
      await load(view);
    } catch (e) { toast(e.message, true); }
  }

  async function reviewOne(name, act, view) {
    let note = '';
    if (act === 'rejected') {
      note = prompt('驳回理由（会发给提交人）');
      if (note === null) return;
    }
    try {
      await api('/api/market/admin/' + encodeURIComponent(name) + '/review', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ decision: act, note: note || '' }),
      });
      toast(act === 'approved' ? '已通过并上架' : '已驳回');
      await load(view);
    } catch (e) { toast(e.message, true); }
  }

  /* ---------------- 详情 ---------------- */
  async function showDetail(name) {
    try {
      const d = await api('/api/market/detail/' + encodeURIComponent(name));
      const s = d.skill;
      const md = (s.readme || '').replace(/^---[\s\S]*?---/, '').trim();
      let examples = [];
      try { examples = JSON.parse(s.examples || '[]'); } catch (e) { examples = []; }

      // 元数据表：作者 / 协议 / 版本 / 唤起命令。
      // 少了这几项，用户看完详情也不知道"这东西是谁的、能不能公开用、怎么调"。
      // license 的 "Unknown" 是 OpenScience 那批技能写在 frontmatter 里的原值，
      // 直接显示一个英文 Unknown 比"未声明"更让人困惑，这里统一成中文口径。
      const licRaw = String(s.license || '').trim();
      const lic = (!licRaw || /^unknown$/i.test(licRaw)) ? '未声明' : licRaw;
      const rows = [
        ['作者', esc(s.author || '未填')],
        ['协议', esc(lic)],
        ['版本', esc(s.version || '1.0.0')],
        ['唤起', '<code>' + esc(s.invoke || ('/' + s.name)) + '</code>'],
      ];

      // SKILL.md 正文为空时，退一步用描述里的第一段当简介。
      // 否则整块显示「（无内容）」，用户会以为这个技能是坏的。
      const body = md || '';
      const fallbackMd = body
        ? body.slice(0, 4000)
        : ('# ' + (s.title || s.name) + '\n\n' + (s.description || '暂无正文说明。')
           + '\n\n> 该技能包只提供了 frontmatter 元数据，没有正文 Markdown。');

      // 包结构：左栏文件树（简介 / agents / references / scripts / LICENSE / SKILL.md…），
      // 右栏默认显示该技能的完整说明（元数据 + 示例任务 + SKILL.md），
      // 点左栏某个文件就把右栏换成那个文件的源码。这是用户要的展示形态：
      // 先看"这是什么、怎么用"，再往下钻到实现。
      const pkg = s.package || {};
      const files = (pkg.files || []).slice();
      const kb = (n) => (n >= 1024 ? (n / 1024).toFixed(n >= 10240 ? 0 : 1) + ' KB' : n + ' B');
      const fIcon = (f) => {
        const p = f.path || '';
        if (/^agents\//.test(p)) return '🤖';
        if (/^assets\//.test(p)) return '📁';
        if (/^references\//.test(p)) return '📚';
        if (/^scripts\//.test(p)) return '🧩';
        if (/^templates\//.test(p)) return '📐';
        if (/license/i.test(p)) return '🔑';
        if (/\.md$/i.test(p) && p.includes('/')) return '📄';
        if (/\.py$/i.test(p)) return '🐍';
        if (/\.js$|\.mjs$|\.ts$/i.test(p)) return '📜';
        if (/SKILL\.md$/i.test(p)) return '📌';
        if (/\.ya?ml$|\.json$/i.test(p)) return '⚙️';
        return '📄';
      };
      const topFiles = files.filter((f) => !f.path.includes('/'));
      const dirs = {};
      files.filter((f) => f.path.includes('/')).forEach((f) => {
        const d0 = f.path.split('/')[0];
        (dirs[d0] = dirs[d0] || []).push(f);
      });
      const totalKb = kb(pkg.bytes || 0);

      const tree = '<div class="pkg-tree">'
        + '<button class="pkg-ti on" data-i="-1">ⓘ 简介</button>'
        + Object.keys(dirs).sort().map((k) => '<div class="pkg-tg">'
          + '<div class="pkg-tgh">' + fIcon({ path: k + '/x' }) + ' ' + esc(k)
          + ' <em>' + dirs[k].length + '</em></div>'
          + dirs[k].map((f) => '<button class="pkg-tf" data-i="'
            + files.indexOf(f) + '" title="' + esc(f.path) + '">'
            + fIcon(f) + ' <span>' + esc(f.path.slice(k.length + 1)) + '</span></button>').join('')
          + '</div>').join('')
        + topFiles.map((f) => '<button class="pkg-tf lv0" data-i="'
          + files.indexOf(f) + '">' + fIcon(f) + ' <span>' + esc(f.path)
          + '</span><em>' + kb(f.size) + '</em></button>').join('')
        + '<div class="pkg-tf-note">' + (pkg.total || files.length) + ' 个文件 · '
        + totalKb + '</div></div>';

      const introPane = '<div class="pkg-pane" data-pane="intro">'
        + '<p class="pkg-p">' + esc(fallbackMd.length > 900
          ? fallbackMd.slice(0, 900) + '…' : fallbackMd) + '</p>'
        + '<table class="mk-d-meta">'
        + rows.map(([k, v]) => '<tr><th>' + k + '</th><td>' + v + '</td></tr>').join('')
        + '</table>'
        + (examples.length
            ? '<div class="mk-d-sec"><b>示例任务</b><div class="mk-d-ex">'
              + examples.map((t) => '<button class="mk-d-exi" data-ex="' + esc(t) + '">'
                + esc(t) + '</button>').join('')
              + '</div></div>'
            : '')
        + '</div>';

      const box = document.createElement('div');
      box.className = 'mk-modal';
      box.innerHTML = '<div class="mk-modal-c detail pkg">'
        + '<button class="mk-modal-x">×</button>'
        + '<h3>' + esc(s.title || s.name)
        + (s.source === 'builtin' || s.source === 'openscience' || s.source === 'kunai'
          ? ' <span class="chip ok">官方</span>' : '') + '</h3>'
        + (s.description ? '<p class="mk-d-desc">' + esc(s.description) + '</p>' : '')
        + '<div class="pkg-wrap">' + tree
        + '<div class="pkg-body">' + introPane
        + '<pre class="pkg-code" hidden></pre></div></div>'
        + '<div class="mk-d-act">'
        + (s.installed
            ? '<button class="btn ghost" data-un>已安装</button>'
            : s.status === 'approved'
              ? '<button class="btn primary" data-in>安装</button>'
              : '<span class="chip wait">待审核</span>')
        + '</div>'
        + '</div>';

      box.querySelector('.mk-modal-x').onclick = () => box.remove();
      box.onclick = (e) => { if (e.target === box) box.remove(); };

      // 左栏点击：简介 ↔ 文件源码切换。选中态只保留一个。
      const panes = box.querySelector('.pkg-body');
      box.querySelectorAll('.pkg-ti, .pkg-tf').forEach((b) => {
        b.onclick = () => {
          box.querySelectorAll('.pkg-ti, .pkg-tf').forEach((x) => x.classList.remove('on'));
          b.classList.add('on');
          const i = parseInt(b.dataset.i, 10);
          const pre = panes.querySelector('.pkg-code');
          const intro = panes.querySelector('[data-pane="intro"]');
          if (i < 0 || !files[i]) {
            intro.hidden = false; pre.hidden = true; pre.textContent = '';
            return;
          }
          intro.hidden = true;
          pre.hidden = false;
          pre.textContent = files[i].text
            || '（二进制或过大文件，不预览 · ' + kb(files[i].size) + '）';
          pre.scrollTop = 0;
        };
      });

      // 示例任务点击 → 复制到剪贴板。
      // 只复制、不自动发起任务：用户可能只想参考措辞，直接跳转会打断他。
      box.querySelectorAll('[data-ex]').forEach((b) => {
        b.onclick = async () => {
          const txt = b.dataset.ex;
          try {
            await navigator.clipboard.writeText(txt);
            toast('已复制示例任务');
          } catch (e) { toast('复制失败，请手动选中', true); }
        };
      });
      const inBtn = box.querySelector('[data-in]');
      if (inBtn) inBtn.onclick = async () => {
        try {
          await api('/api/market/install/' + encodeURIComponent(s.name), { method: 'POST' });
          box.remove(); toast('已安装'); await load(window.__mkView);
        } catch (e) { toast(e.message, true); }
      };
      const unBtn = box.querySelector('[data-un]');
      if (unBtn) unBtn.onclick = async () => {
        try {
          await api('/api/market/uninstall/' + encodeURIComponent(s.name), { method: 'POST' });
          box.remove(); toast('已卸载'); await load(window.__mkView);
        } catch (e) { toast(e.message, true); }
      };

      document.body.appendChild(box);
    } catch (e) { toast(e.message, true); }
  }

  /* ---------------- 合并管理（管理员） ----------------
   * 两段：A 档自动合并（只合并"同一件东西"）+ B 档提案（相似但需要人确认）。
   * 合并只写映射，不删技能、不动文件；拆开即恢复。
   */
  async function openGroups() {
    const box = document.createElement('div');
    box.className = 'mk-modal';
    box.innerHTML = '<div class="mk-modal-c">'
      + '<button class="mk-modal-x">×</button>'
      + '<h3>合并相近技能</h3>'
      + '<p class="sub">合并只做映射：市场里收成一张卡，详情保留全部实现，随时可拆。</p>'
      + '<div class="row" style="margin:10px 0">'
      + '<button class="btn sm primary" id="mg-auto">自动合并高置信重复</button>'
      + '<span class="sub" id="mg-msg"></span></div>'
      + '<div id="mg-body"><div class="sub">载入中…</div></div>'
      + '</div>';
    document.body.appendChild(box);
    box.querySelector('.mk-modal-x').onclick = () => box.remove();
    box.onclick = (e) => { if (e.target === box) box.remove(); };
    const body = box.querySelector('#mg-body');
    const msg = box.querySelector('#mg-msg');

    const load = async () => {
      body.innerHTML = '<div class="sub">载入中…</div>';
      let d;
      try { d = await api('/api/market/admin/groups'); }
      catch (e) { body.innerHTML = '<div class="sub">加载失败：' + esc(e.message) + '</div>'; return; }
      const groups = d.groups || [];
      const props = d.proposals || [];
      body.innerHTML = ''
        + '<h4>已合并 ' + groups.length + ' 组</h4>'
        + (groups.length ? groups.map((g) => '<div class="add-item"><div><b>'
          + esc(g.canonical_title || g.canonical) + '</b><span>'
          + esc(g.members.map((m) => m.title || m.name).join('、')) + '</span></div>'
          + '<button class="btn sm ghost" data-un="' + esc(g.canonical) + '">拆分</button></div>')
          .join('') : '<div class="add-tip">还没有合并组。</div>')
        + '<h4 style="margin-top:14px">待确认 ' + props.length + ' 组</h4>'
        + (props.length ? props.slice(0, 40).map((g, i) => '<div class="add-item"><div><b>'
          + esc(g.canonical_title) + '</b><span>' + esc(g.category) + ' · '
          + esc(g.members.map((m) => m.title || m.name).join('、')) + '</span></div>'
          + '<button class="btn sm primary" data-merge="' + i + '">合并</button></div>').join('')
          : '<div class="add-tip">没有需要确认的提案。</div>');
      body.querySelectorAll('[data-un]').forEach((b) => {
        b.onclick = async () => {
          try {
            await api('/api/market/admin/groups/unmerge?name='
              + encodeURIComponent(b.dataset.un), { method: 'POST' });
            load();
          } catch (e) { msg.textContent = e.message; }
        };
      });
      body.querySelectorAll('[data-merge]').forEach((b) => {
        b.onclick = async () => {
          const g = props[+b.dataset.merge];
          b.disabled = true;
          try {
            await api('/api/market/admin/groups/merge', {
              method: 'POST', headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ canonical: g.canonical,
                members: g.members.map((m) => m.name) }),
            });
            load();
          } catch (e) { msg.textContent = e.message; b.disabled = false; }
        };
      });
    };
    box.querySelector('#mg-auto').onclick = async () => {
      try {
        const r = await api('/api/market/admin/groups/auto', { method: 'POST' });
        msg.textContent = '已合并 ' + r.groups + ' 组 / ' + r.members + ' 个技能';
        load();
      } catch (e) { msg.textContent = e.message; }
    };
    load();
  }

  /* ---------------- 添加技能弹窗（三条路径） ---------------- */
  function openAdd() {
    const box = document.createElement('div');
    box.className = 'mk-modal';
    box.innerHTML = '<div class="mk-modal-c add">'
      + '<button class="mk-modal-x">×</button>'
      + '<h3>添加技能</h3>'
      + '<p class="sub">从技能市场、GitHub 或本地技能包添加技能，也可以提交工具，'
      + '或让智能体在任务里为你制作。</p>'
      + '<div class="add-body">'
      + '  <div class="add-left">'
      + '    <div class="add-srch"><input id="ad-q" placeholder="搜索市场里的技能"></div>'
      + '    <div class="add-hint" id="ad-hint">输入至少 2 个字符开始搜索</div>'
      + '<div class="add-list" id="ad-list"></div>'
      + '  </div>'
      + '  <div class="add-right">'
      + '    <div class="add-sec"><div class="add-sec-h">'
      + '      <b>从 GitHub 引入</b></div>'
      + '      <div class="row"><input id="ad-gh" placeholder="https://github.com/user/skill">'
      + '      <button class="btn sm" id="ad-gh-go">拉取</button></div>'
      + '      <div class="add-tip">填仓库地址（可带 /tree/main/子目录），拉取其技能清单</div>'
      + '      <div id="ad-gh-list" class="add-list"></div></div>'
      + '    <div class="add-sec"><div class="add-sec-h">'
      + '      <b>上传技能包</b><button class="btn sm ghost" id="ad-up">选择文件</button></div>'
      + '      <div class="add-tip">选择包含 SKILL.md 的 ZIP 文件，提交后可在「我的提交」查看审核进度。</div>'
      + '      <input type="file" id="ad-file" accept=".zip" hidden>'
      + '      <div id="ad-up-list" class="add-list"></div></div>'
      + '    <div class="add-sec"><div class="add-sec-h">'
      + '      <b>让智能体制作</b><button class="btn sm ghost" id="ad-agent">去创建</button></div>'
      + '      <div class="add-tip">在科研工作台描述输入和预期产物，生成可编辑的技能草稿。</div></div>'
      + '    <div class="add-sec"><div class="add-sec-h">'
      + '      <b>提交工具</b><button class="btn sm ghost" id="ad-tool">去提交</button></div>'
      + '      <div class="add-tip">分析脚本、批处理流程、绘图模板提交到「创作中心」，'
      + '审核通过后作为官方应用发布。</div></div>'
      + '  </div>'
      + '</div></div>';
    document.body.appendChild(box);
    box.querySelector('.mk-modal-x').onclick = () => box.remove();
    box.onclick = (e) => { if (e.target === box) box.remove(); };

    // —— 市场搜索 ——
    const q = box.querySelector('#ad-q');
    const list = box.querySelector('#ad-list');
    const hint = box.querySelector('#ad-hint');
    let t = null;
    q.oninput = () => {
      clearTimeout(t);
      t = setTimeout(async () => {
        const key = q.value.trim();
        if (key.length < 2) {
          hint.textContent = '输入至少 2 个字符开始搜索';
          list.innerHTML = '';
          return;
        }
        hint.textContent = '搜索中…';
        try {
          const d = await api('/api/market/skills?q=' + encodeURIComponent(key)
            + '&status=' + (S.isAdmin ? 'all' : 'approved'));
          if (q.value.trim() !== key) return;
          const rows = (d.rows || []).slice(0, 20);
          hint.textContent = rows.length ? '找到 ' + rows.length + ' 个' : '没有匹配的技能';
          list.innerHTML = rows.map((r) => '<div class="add-item">'
            + '<div><b>' + esc(r.display_name || r.title || r.name) + '</b>'
            + '<span>' + esc((r.description || '').slice(0, 50)) + '</span></div>'
            + (r.installed ? '<span class="chip ok">已安装</span>'
              : r.status === 'approved'
                ? '<button class="btn sm primary" data-i="' + esc(r.name) + '">安装</button>'
                : '<span class="chip wait">待审核</span>')
            + '</div>').join('');
          list.querySelectorAll('[data-i]').forEach((b) => {
            b.onclick = async () => {
              try {
                await api('/api/market/install/' + encodeURIComponent(b.dataset.i),
                  { method: 'POST' });
                b.outerHTML = '<span class="chip ok">已安装</span>';
                toast('已安装');
                await load(window.__mkView);
              } catch (e) { toast(e.message, true); }
            };
          });
        } catch (e) { hint.textContent = '搜索失败：' + e.message; }
      }, 260);
    };

    // —— GitHub ——
    const ghList = box.querySelector('#ad-gh-list');
    box.querySelector('#ad-gh-go').onclick = async () => {
      const url = box.querySelector('#ad-gh').value.trim();
      if (!url) { toast('请填仓库地址', true); return; }
      ghList.innerHTML = '<div class="add-tip">拉取中…</div>';
      try {
        const d = await api('/api/market/github/preview', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ url: url }),
        });
        if (!d.skills || !d.skills.length) {
          ghList.innerHTML = '<div class="add-tip">' + esc(d.note || '没找到技能') + '</div>';
          return;
        }
        ghList.innerHTML = d.skills.map((s) => '<div class="add-item">'
          + '<div><b>' + esc(s.name) + '</b><span>' + esc(s.dir) + '</span></div>'
          + '<button class="btn sm primary" data-g="' + esc(s.dir) + '">引入</button></div>')
          .join('');
        ghList.querySelectorAll('[data-g]').forEach((b) => {
          b.onclick = async () => {
            b.disabled = true;
            b.textContent = '引入中…';
            try {
              const r = await api('/api/market/github/install', {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ url: url, names: [b.dataset.g] }),
              });
              const ok = (r.ingested || []).length;
              const skip = (r.skipped || []);
              if (ok) await load(window.__mkView);
              b.outerHTML = '<span class="chip ' + (ok ? 'ok' : 'warn') + '">'
                + (ok ? '已入库待审' : esc(skip[0] ? skip[0].why : '未入库')) + '</span>';
            } catch (e) {
              b.disabled = false;
              b.textContent = '引入';
              toast(e.message, true);
            }
          };
        });
      } catch (e) { ghList.innerHTML = '<div class="add-tip">' + esc(e.message) + '</div>'; }
    };

    // —— 上传 ——
    const upList = box.querySelector('#ad-up-list');
    box.querySelector('#ad-up').onclick = () => box.querySelector('#ad-file').click();
    box.querySelector('#ad-file').onchange = async (e) => {
      const f = e.target.files && e.target.files[0];
      if (!f) return;
      e.target.value = '';
      box.querySelector('#ad-up').disabled = true;
      upList.innerHTML = '<div class="add-tip">上传中…</div>';
      const fd = new FormData();
      fd.append('file', f);
      try {
        const r = await fetch('/api/market/upload', {
          method: 'POST', credentials: 'same-origin', body: fd,
        });
        const d = await r.json();
        if (!r.ok) throw new Error((d.detail && (d.detail.message || d.detail)) || '上传失败');
        upList.innerHTML = '<div class="add-item"><div><b>'
          + esc(d.skill.title || d.skill.name) + '</b><span>'
          + esc(d.note || '已入库，等待审核') + '</span></div>'
          + '<span class="chip wait">待审核</span></div>';
        Object.assign(S, { tab: 'mine', cat: '', stage: '', q: '' });
        await load(window.__mkView);
      } catch (err) {
        upList.innerHTML = '<div class="add-tip">' + esc(err.message) + '</div>';
      } finally {
        box.querySelector('#ad-up').disabled = false;
      }
    };

    // —— 提交工具：技能与工具走两个审核队列，但入口放在一起 ——
    box.querySelector('#ad-tool').onclick = () => {
      box.remove();
      location.hash = '#/opentools?submit=1';
    };

    // —— 让智能体代做 ——
    box.querySelector('#ad-agent').onclick = () => {
      box.remove();
      location.hash = '#/studio?create=skill';
    };
  }

  /* ---------------- 分区：技能 + 科研工具 + 原实验室工具箱 ----------------
   * 技能市场 = 原技能市场 + 原科研工具页 + 原实验室。按「拿来做什么」排：
   *   技能（可安装）→ 分析工具 / 批处理工具 / 在线平台（原科研工具页，pages_work.js 渲染）
   *   → 软件环境 / 预训练模型（原实验室，pages_lab.js 渲染，只读）。
   * 内置数据库不在这里：所有数据类条目统一放到「数据集」页（#/datasets）。
   * 分区写在 URL 里（#/market?sec=analysis），刷新和分享都能回到同一处。 */
  const SECS = [
    ['skill', '技能', '可安装的工作方法，装好后智能体任务里可直接调用'],
    ['coverage', '研究路径', '按研究问题查找方案、分析方法和配套技能'],
    ['analysis', '分析工具', '平台内可运行的分析：对接、ADMET、富集、孟德尔随机化等'],
    ['batch', '批处理工具', '影像与数据批处理，目录进目录出'],
    ['online', '在线平台', '外部科研网站与软件，官网直达'],
    ['tool', '软件环境', '平台预装的运行时、Python/R 包与命令行程序'],
    ['model', '预训练模型', '基础模型与权重'],
  ];
  const sectionIcons = { skill: 'layers', coverage: 'wizard', analysis: 'chartGrid', batch: 'convert',
    online: 'cloud', tool: 'tools', model: 'cpu' };
  const TOOL_SECS = ['analysis', 'batch', 'online'];
  const SEC_N = {};

  function curSec() {
    const qs = (location.hash.split('?')[1] || '');
    const s = new URLSearchParams(qs).get('sec') || 'skill';
    // 旧书签：#/market?sec=database 指向已拆掉的「内置数据库」分区，
    // 现在那些条目分别在数据集页的公开数据集与本地数据库里。
    if (s === 'database') { location.replace('#/datasets'); return null; }
    return SECS.some((x) => x[0] === s) ? s : 'skill';
  }

  function paintSecs(host, sec) {
    host.innerHTML = SECS.map(([k, cn, tip]) => '<a class="mk-sec' + (k === sec ? ' on' : '')
      + '" href="#/market' + (k === 'skill' ? '' : '?sec=' + k) + '" title="' + esc(tip) + '"'
      + (k === sec ? ' aria-current="page"' : '') + '>' + ic(sectionIcons[k], 16) + esc(cn)
      + (SEC_N[k] != null ? ' <i>' + SEC_N[k] + '</i>' : '') + '</a>').join('');
  }

  function pathCard(row, symbol) {
    const href = row.pid ? ResearchPaths.link(row.pid) : '#/projects?tpl=' + encodeURIComponent(row.template);
    return `<article class="kr-card">
      <div class="kr-meta">${ic(symbol, 18)}${esc(row.group)}<span>${esc(row.task)}</span></div>
      <h3><a href="${href}">${esc(row.title)}</a></h3>
      <p>${esc(row.question)}</p>
      <div class="kr-inputs"><b>数据</b>${esc(row.inputs)}</div>
      <details><summary>研究步骤与验证要点 ${ic('chevron', 15)}</summary>
        <ol>${row.steps.map(step => '<li>' + esc(step) + '</li>').join('')}</ol>
        <div class="kr-check"><b>待验证</b> ${esc(row.gap)}</div>
      </details>
      <a class="kr-open" href="${href}">${row.pid ? '进入方案' : '使用模板'} ${ic('arrowRight', 16)}</a>
    </article>`;
  }

  function methodCard(row, symbol) {
    return `<article class="kr-card kr-method">
      <div class="kr-meta">${ic(symbol, 18)}${esc(row.group)}</div>
      <h3>${esc(row.title)}</h3>
      ${row.pid ? `<a class="kr-related" href="${ResearchPaths.link(row.pid)}">相关方案 · ${esc(row.target)} ${ic('arrowUpRight', 14)}</a>` : ''}
      ${row.skill ? `<button class="kr-open" data-skill="${esc(row.skill)}">${esc(row.skillName)} ${ic('arrowRight', 16)}</button>`
        : '<span class="kr-pending">暂无配套技能</span>'}
    </article>`;
  }

  async function showCoverage(host) {
    try {
      const [{items}, {projects}] = await Promise.all([api('/api/research/coverage'), api('/api/research')]);
      if (!host.isConnected) return;
      const {paths, methods, topics} = ResearchPaths.catalogue(items, projects);
      host.innerHTML = `<section class="kr-library">
        <header class="kr-head">
          <div><h2>Kunai 研究路径</h2>
            <p id="kr-intro"></p></div>
          <a href="#/projects?mode=mine">${ic('projects', 17)}我的方案 ${ic('arrowRight', 15)}</a>
        </header>
        <div class="kr-tools">
          <div class="kr-views" role="group" aria-label="浏览方式">
            <button data-view="paths">研究路径 <span>${paths.length}</span></button>
            <button data-view="methods">分析方法 <span>${methods.length}</span></button>
          </div>
          <select id="coverage-group" aria-label="研究方向"></select>
          <select id="coverage-status" aria-label="筛选可用内容"></select>
          <label class="kr-search">${KWF.icon('search', 18)}
            <input type="search" id="coverage-q" aria-label="搜索研究路径或分析方法">
          </label>
        </div>
        <div id="coverage-count" role="status"></div>
        <div class="kr-grid"></div></section>`;
      const group = host.querySelector('#coverage-group');
      const status = host.querySelector('#coverage-status');
      const search = host.querySelector('#coverage-q');
      const grid = host.querySelector('.kr-grid');
      const switches = host.querySelectorAll('[data-view]');
      let isPath = true;

      function paint() {
        const q = search.value.trim().toLowerCase();
        const visible = (isPath ? paths : methods).filter(row => {
          if (group.value && row.group !== group.value) return false;
          if (status.value === 'gap' && row.skill) return false;
          if (status.value === 'linked' && !row.skill) return false;
          if (status.value === 'template' && !row.template) return false;
          if (status.value === 'project' && !row.pid) return false;
          return [row.group, row.title, row.task, row.question, row.inputs, row.target,
            row.skill, row.skillName, row.gap, ...(row.steps || [])].join(' ').toLowerCase().includes(q);
        });
        host.querySelector('#coverage-count').textContent = visible.length + (isPath ? ' 条研究路径' : ' 种分析方法');
        const card = isPath ? pathCard : methodCard;
        grid.innerHTML = visible.map(row => card(row, topics[row.group])).join('')
          || '<div class="kr-empty">没有符合条件的内容<button class="btn" id="kr-reset">清除筛选</button></div>';
      }

      function switchView(mode) {
        isPath = mode === 'paths';
        switches.forEach(btn => btn.setAttribute('aria-pressed', btn.dataset.view === mode));
        host.querySelector('#kr-intro').textContent = isPath
          ? '从研究问题出发，核对数据、分析步骤和验证要求，再进入方案。'
          : '按分析任务查找相关技能。使用前请核对输入格式和方法适用范围。';
        search.placeholder = isPath ? '搜索研究问题、数据或方法' : '搜索分析方法或技能';
        const groups = new Set((isPath ? paths : methods).map(row => row.group));
        const previous = group.value;
        group.replaceChildren(new Option('全部研究方向', ''));
        for (const name of Object.keys(topics)) if (groups.has(name)) group.add(new Option(name, name));
        if (groups.has(previous)) group.value = previous;
        status.innerHTML = isPath
          ? '<option value="">全部类型</option><option value="project">可进入方案</option><option value="template">研究模板</option>'
          : '<option value="">全部技能状态</option><option value="linked">已关联技能</option><option value="gap">暂无技能</option>';
        paint();
      }

      switches.forEach(btn => { btn.onclick = () => switchView(btn.dataset.view); });
      group.onchange = status.onchange = search.oninput = paint;
      grid.onclick = e => {
        const btn = e.target.closest('[data-skill]');
        if (btn) Pages.pkgDetail(btn.dataset.skill);
        if (e.target.closest('#kr-reset')) {
          group.value = status.value = search.value = '';
          paint();
          search.focus();
        }
      };
      switchView('paths');
    } catch (e) {
      host.innerHTML = '<div class="mk-empty">' + esc(e.message) + ' <button class="btn">重试</button></div>';
      host.querySelector('button').onclick = () => showCoverage(host);
    }
  }

  /* ---------------- 页面入口 ---------------- */
  Pages.market = function (view) {
    const sec = curSec();
    if (!sec) return;
    view.innerHTML = '<nav class="mk-secs" id="mk-secs" aria-label="技能市场分区"></nav>'
      + '<div id="mk-sec-body"><div class="mk-empty">加载中…</div></div>';
    const bar = view.querySelector('#mk-secs');
    const body = view.querySelector('#mk-sec-body');
    paintSecs(bar, sec);
    activeLoad?.abort();
    moreObserver?.disconnect();
    if (sec === 'skill') {
      load(body).then(() => { if (bar.isConnected) loadCounts(bar, sec); });
      return;
    } else if (sec === 'coverage') {
      showCoverage(body);
    } else if (TOOL_SECS.includes(sec)) {
      // Pages.tools 内部用 $('#tool-list') 等全局 id 查节点，body 已在文档里，可以直接渲染
      if (Pages.tools) Pages.tools(body, sec);
      else body.innerHTML = '<div class="mk-empty">工具脚本没有加载，按 Ctrl+F5 刷新。</div>';
    } else if (Pages.labPanel) Pages.labPanel(body, sec);
    else body.innerHTML = '<div class="mk-empty">工具箱脚本没有加载，按 Ctrl+F5 刷新。</div>';
    loadCounts(bar, sec);
  };

  function loadCounts(bar, sec) {
    // 科研工具三个分区的角标：一次 /api/tools/catalog 就够
    fetchToolsCatalog().then((d) => {
      SEC_N.analysis = (d.analyses || []).length;
      SEC_N.batch = d.total || 0;
      SEC_N.online = (d.software || []).length;
      if (document.body.contains(bar)) paintSecs(bar, sec);
    }).catch(() => { /* 角标缺失不影响使用 */ });
    if (Pages.labCounts) {
      Pages.labCounts().then((n) => {
        if (!bar.isConnected) return;
        Object.assign(SEC_N, n);
        if (S.total || sec === 'skill') SEC_N.skill = S.total;
        paintSecs(bar, sec);
      });
    }
  }
  Pages.market._reload = load;

  /* 详情弹窗对外暴露：实验室页（#/lab）也用它。
   * 两处各写一遍的话，改一次样式要改两处，很快就会分叉。 */
  // 新版详情（pkg_detail.js）：文件树按类型筛选，.py / .md / 配置都能逐个打开看源码。
  // 旧的 showDetail 留作兜底，新脚本没加载时仍能用。
  Pages.pkgDetail = async function (name) {
    if (!window.KunaiPkg && window.EnsureRoute) {
      const route = location.hash;
      try { await EnsureRoute('pkg'); } catch (e) { /* 旧详情仍可用 */ }
      if (route !== location.hash) return;
    }
    if (window.KunaiPkg && KunaiPkg.open) {
      return KunaiPkg.open(name, { onChange: () => { if (window.__mkView) load(window.__mkView); } });
    }
    return showDetail(name);
  };
})();
