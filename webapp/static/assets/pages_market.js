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
    rows: [], cats: [], catsCn: [], cat: '', stage: '', q: '', tab: 'all', isAdmin: false,
    stats: null, loading: false,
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
      throw new Error(msg);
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
    if (S.cat !== clinical) return '';
    const items = matching.filter((r) => r.cat_cn === clinical);
    return '<div class="mk-stages" aria-label="临床研究阶段">' + ['', ...stages].map((v) => {
      const count = v ? items.filter((r) => r.stage === v).length : items.length;
      if (v && !count && v !== S.stage) return '';
      return '<button type="button" data-stage="' + v + '" aria-pressed="' + (S.stage === v) + '">'
        + (v || '全部阶段') + ' <i>' + count + '</i></button>';
    }).join('') + '</div>';
  }

  function paint(view) {
    window.__mkView = view;      // 详情页里的安装/卸载要靠它刷新列表
    const matching = filterRows();
    const counts = new Map();
    matching.forEach((r) => counts.set(r.cat_cn, (counts.get(r.cat_cn) || 0) + 1));
    const rows = matching.filter((r) => (!S.cat || r.cat_cn === S.cat) && (!S.stage || r.stage === S.stage));
    if (S.cat === clinical) rows.sort((a, b) => stages.indexOf(a.stage) - stages.indexOf(b.stage));
    const cards = rows.length ? rows.map(card).join('')
      : '<div class="mk-empty">' + (S.q ? '没有匹配「' + esc(S.q) + '」的技能'
        : '当前筛选下没有技能') + '<button type="button" class="btn ghost sm" id="mk-reset">清除筛选</button></div>';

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
      + '<div class="mk-tabs" id="mk-tabs">'
      + tabBtn('all', '全部技能', S.rows.length)
      + tabBtn('installed', '已安装', S.rows.filter((r) => r.installed).length)
      + (S.isAdmin ? tabBtn('pending', '待审核', S.rows.filter((r) => r.status === 'uploaded').length) : '')
      + (S.rows.some(isSubmission)
        ? tabBtn('mine', '我的提交', S.rows.filter(isSubmission).length) : '')
      + '</div>'
      + '<div class="mk-body">'
      + '  <aside class="mk-side">'
      // 分类用**中文**，按科研流程排序（后端 skill_categories.ORDER 决定顺序）。
      // 原来直接渲染上游的英文 category（research / writing / literature…），
      // 用户得先把英文翻译成"我该在哪一步用"，而且 research 那 24 个里
      // 混杂了选题、统计、检索三种用途，本身就不该是一个分类。
      + '    <div class="mk-side-t">按用途分类</div>'
      + '    <button class="mk-cat' + (S.cat === '' ? ' on' : '') + '" data-cat="">'
      + ic('layers', 15) + '全部分类 <i>' + matching.length + '</i></button>'
      + (S.catsCn || []).map((c) => '<button class="mk-cat'
        + (S.cat === c.name ? ' on' : '') + '" data-cat="' + esc(c.name) + '"'
        + ' title="' + esc(c.desc || '') + '">'
        + ic(categoryIcons[c.name] || 'misc', 15) + esc(c.name) + ' <i>' + (counts.get(c.name) || 0) + '</i></button>').join('')
      + '  </aside>'
      + '  <div class="mk-main">'
      + '    <div class="mk-search"><input id="mk-q" type="search" aria-label="搜索技能" placeholder="搜索技能、用途或标签"'
      + '      value="' + esc(S.q) + '"><span role="status">' + rows.length + ' 项技能</span></div>'
      + stageFilters(matching)
      + '    <div class="mk-grid">' + cards + '</div>'
      + '  </div>'
      + '</div></div>';

    view.querySelector('#mk-add').onclick = openAdd;
    const reset = view.querySelector('#mk-reset');
    if (reset) reset.onclick = () => {
      Object.assign(S, { cat: '', stage: '', q: '', tab: 'all' });
      paint(view);
    };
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
          S.loading = false;
          location.reload();
        } catch (e) {
          toast('同步失败：' + e.message, true);
          sb.disabled = false;
          sb.textContent = '⟳ 同步全部';
        }
      };
    }
    const q = view.querySelector('#mk-q');
    let t = null;
    q.oninput = () => {
      clearTimeout(t);
      t = setTimeout(() => {
        if (!q.isConnected) return;
        const cursor = q.selectionStart;
        S.q = q.value;
        paint(view);
        const input = view.querySelector('#mk-q');
        input.focus({ preventScroll: true });
        input.setSelectionRange(cursor, cursor);
      }, 160);
    };
    view.querySelectorAll('.mk-cat').forEach((b) => {
      b.onclick = () => { S.cat = b.dataset.cat; S.stage = ''; paint(view); };
    });
    view.querySelectorAll('[data-stage]').forEach((b) => {
      b.onclick = () => { S.stage = b.dataset.stage; paint(view); };
    });
    view.querySelectorAll('.mk-tab').forEach((b) => {
      b.onclick = () => {
        Object.assign(S, { tab: b.dataset.tab, cat: '', stage: '', q: '' });
        paint(view);
      };
    });
    view.querySelectorAll('[data-install]').forEach((b) => {
      b.onclick = () => install(b.dataset.install, view);
    });
    view.querySelectorAll('[data-uninstall]').forEach((b) => {
      b.onclick = () => uninstall(b.dataset.uninstall, view);
    });
    view.querySelectorAll('[data-review]').forEach((b) => {
      b.onclick = () => reviewOne(b.dataset.review, b.dataset.act, view);
    });
    view.querySelectorAll('.mk-card[data-detail]').forEach((b) => {
      /* 整张卡都能点开详情，但按钮（安装/审核/已安装）要留给自己的动作 */
      b.querySelector('.mk-c-t').onclick = () => Pages.pkgDetail(b.dataset.detail);
      b.onclick = (e) => {
        if (e.target.closest('button, a')) return;
        Pages.pkgDetail(b.dataset.detail);
      };
    });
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
  async function load(view) {
    S.loading = true;
    // 服务端按当前身份裁剪，首次进入也能加载待审核或自己提交的技能。
    try {
      const d = await api('/api/market/skills?status=all');
      if (!view.isConnected) return;
      S.rows = d.rows || [];
      S.stats = d.stats || {};
      S.isAdmin = !!d.is_admin;
      if ((S.tab === 'pending' && !S.isAdmin) || (S.tab === 'mine' && !S.rows.some(isSubmission))) {
        S.tab = 'all';
      }
      SEC_N.skill = S.rows.length;
      const nav = document.getElementById('mk-secs');
      if (nav && view.isConnected) paintSecs(nav, 'skill');
      S.cats = (d.categories || []).filter(([c]) => c);
      // 中文分类：后端已按科研流程排好序，前端只管渲染
      S.catsCn = d.categories_cn || [];
      paint(view);
    } catch (e) {
      view.innerHTML = '<div class="mk-empty">加载失败：' + esc(e.message) + '</div>';
    } finally {
      S.loading = false;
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
      + '      <div class="add-tip">分析脚本、批处理流程、绘图模板提交到「工具开放平台」，'
      + '审核通过后按可见范围开放下载。</div></div>'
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
    ['analysis', '分析工具', '平台内可运行的分析：对接、ADMET、富集、孟德尔随机化等'],
    ['batch', '批处理工具', '影像与数据批处理，目录进目录出'],
    ['online', '在线平台', '外部科研网站与软件，官网直达'],
    ['tool', '软件环境', '平台预装的运行时、Python/R 包与命令行程序'],
    ['model', '预训练模型', '基础模型与权重'],
  ];
  const sectionIcons = { skill: 'layers', analysis: 'chartGrid', batch: 'convert',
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

  /* ---------------- 页面入口 ---------------- */
  Pages.market = function (view) {
    const sec = curSec();
    if (!sec) return;
    view.innerHTML = '<nav class="mk-secs" id="mk-secs" aria-label="技能市场分区"></nav>'
      + '<div id="mk-sec-body"><div class="mk-empty">加载中…</div></div>';
    const bar = view.querySelector('#mk-secs');
    const body = view.querySelector('#mk-sec-body');
    paintSecs(bar, sec);
    if (sec === 'skill') load(body);
    else if (TOOL_SECS.includes(sec)) {
      // Pages.tools 内部用 $('#tool-list') 等全局 id 查节点，body 已在文档里，可以直接渲染
      if (Pages.tools) Pages.tools(body, sec);
      else body.innerHTML = '<div class="mk-empty">工具脚本没有加载，按 Ctrl+F5 刷新。</div>';
    } else if (Pages.labPanel) Pages.labPanel(body, sec);
    else body.innerHTML = '<div class="mk-empty">工具箱脚本没有加载，按 Ctrl+F5 刷新。</div>';
    // 科研工具三个分区的角标：一次 /api/tools/catalog 就够
    fetchToolsCatalog().then((d) => {
      SEC_N.analysis = (d.analyses || []).length;
      SEC_N.batch = d.total || 0;
      SEC_N.online = (d.software || []).length;
      if (document.body.contains(bar)) paintSecs(bar, sec);
    }).catch(() => { /* 角标缺失不影响使用 */ });
    if (Pages.labCounts) {
      Pages.labCounts().then((n) => {
        Object.assign(SEC_N, n);
        if (S.stats && S.stats.market_total != null) SEC_N.skill = S.rows.length;
        if (document.body.contains(bar)) paintSecs(bar, sec);
      });
    }
  };
  Pages.market._reload = load;

  /* 详情弹窗对外暴露：实验室页（#/lab）也用它。
   * 两处各写一遍的话，改一次样式要改两处，很快就会分叉。 */
  // 新版详情（pkg_detail.js）：文件树按类型筛选，.py / .md / 配置都能逐个打开看源码。
  // 旧的 showDetail 留作兜底，新脚本没加载时仍能用。
  Pages.pkgDetail = function (name) {
    if (window.KunaiPkg && KunaiPkg.open) {
      return KunaiPkg.open(name, { onChange: () => { if (window.__mkView) load(window.__mkView); } });
    }
    return showDetail(name);
  };
})();
