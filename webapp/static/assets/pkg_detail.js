/* 技能详情弹窗（技能市场与工具箱共用）。
 *
 * 左栏：概览 + 按目录分组的文件树，可按类型筛选（Python / Markdown / 配置 / 其他）
 * 右栏：概览页（说明、元数据、示例任务）或选中文件的源码（带语言标签、行号、复制按钮）
 * 数据来自 /api/market/detail/<name>，后端已返回每个文本文件的正文（单文件预览上限 16 KB）。
 */
(function () {
  'use strict';

  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const say = (m, bad) => (window.toast ? window.toast(m, bad) : alert(m));
  const kb = (n) => (n >= 1024 ? (n / 1024).toFixed(n >= 10240 ? 0 : 1) + ' KB' : (n || 0) + ' B');

  const LANG = {
    py: 'Python', md: 'Markdown', markdown: 'Markdown', js: 'JavaScript', mjs: 'JavaScript', ts: 'TypeScript',
    r: 'R', sh: 'Shell', ps1: 'PowerShell', bat: 'Batch', json: 'JSON', yaml: 'YAML', yml: 'YAML',
    toml: 'TOML', ini: 'INI', cfg: 'INI', txt: '文本', tex: 'LaTeX', bib: 'BibTeX', html: 'HTML', css: 'CSS',
    sql: 'SQL', csv: 'CSV', tsv: 'TSV', xml: 'XML', ipynb: 'Notebook', jl: 'Julia',
  };
  const TYPE = (f) => {
    const e = (f.lang || '').toLowerCase();
    if (e === 'py' || e === 'ipynb') return 'py';
    if (e === 'md' || e === 'markdown' || e === 'txt' || /license/i.test(f.path)) return 'md';
    if (['json', 'yaml', 'yml', 'toml', 'ini', 'cfg'].includes(e)) return 'cfg';
    return 'other';
  };
  const TYPES = [['all', '全部'], ['py', 'Python'], ['md', '文档'], ['cfg', '配置'], ['other', '其他']];
  const badge = (f) => {
    const t = TYPE(f);
    const txt = { py: 'PY', md: 'MD', cfg: (f.lang || 'CFG').toUpperCase().slice(0, 4) }[t]
      || (f.lang || 'FILE').toUpperCase().slice(0, 4);
    return '<span class="pd-fb t-' + t + '">' + esc(txt) + '</span>';
  };

  async function api(url, opt) {
    const r = await fetch(url, Object.assign({ credentials: 'same-origin' }, opt || {}));
    let d = {};
    try { d = await r.json(); } catch (e) { /* 非 JSON */ }
    if (!r.ok) throw new Error((d && (d.detail && (d.detail.message || d.detail))) || ('请求失败（' + r.status + '）'));
    return d;
  }

  function overview(s, examples) {
    const md = (s.readme || '').replace(/^---[\s\S]*?---/, '').trim();
    const lic = (!s.license || /^unknown$/i.test(s.license)) ? '未声明' : s.license;
    const meta = [['作者', s.author || '未填'], ['协议', lic], ['版本', s.version || '1.0.0'],
      ['唤起', '/' + (s.invoke || s.name).replace(/^\//, '')]];
    return '<div class="pd-ov">'
      + '<dl class="pd-meta">' + meta.map(([k, v]) => '<div><dt>' + k + '</dt><dd>'
        + (k === '唤起' ? '<code>' + esc(v) + '</code>' : esc(v)) + '</dd></div>').join('') + '</dl>'
      + (examples.length ? '<h4>示例任务 <small>点一下复制</small></h4><div class="pd-ex">'
        + examples.map((t) => '<button type="button" data-ex="' + esc(t) + '">' + esc(t) + '</button>').join('') + '</div>' : '')
      // 合并组：同组还有哪些实现。合并只收成一张卡，实现本身都还在——
      // 不列出来，用户会以为市场里只有一个版本，想换实现也找不到入口。
      + (s.variants && s.variants.length ? '<h4>同组的相近实现 <small>共 ' + s.variants.length
        + ' 个，点击切换</small></h4><div class="pd-ex">'
        + s.variants.map((v) => '<button type="button" data-var="' + esc(v.name) + '">'
          + esc(v.title || v.name) + '</button>').join('') + '</div>' : '')
      + (s.canonical ? '<p class="pd-note">这条属于合并组，代表项是 '
        + '<button type="button" class="pd-link" data-var="' + esc(s.canonical) + '">'
        + esc(s.canonical) + '</button>。</p>' : '')
      + '<h4>SKILL.md</h4>'
      + (md ? '<pre class="pd-md">' + esc(md.slice(0, 6000)) + (md.length > 6000 ? '\n…' : '') + '</pre>'
        : '<p class="pd-empty">这个技能包只有元数据，没有正文说明。</p>')
      + '</div>';
  }

  function code(f) {
    if (!f.text) {
      return '<div class="pd-empty">这是二进制文件或超过 1 MB，不预览（' + kb(f.size) + '）。</div>';
    }
    const lines = f.text.split('\n');
    // 后端按字符截到 16000；size 是字节数，中文一个字 3 字节，不能拿两者直接比
    const cut = f.size > 16000 && f.text.length >= 16000;
    return '<div class="pd-code-h"><b>' + esc(f.path) + '</b><span>' + esc(LANG[(f.lang || '').toLowerCase()] || (f.lang || '文本'))
      + ' · ' + lines.length + ' 行 · ' + kb(f.size) + '</span>'
      + '<button type="button" class="btn sm ghost" data-copy>复制</button></div>'
      + (cut ? '<p class="pd-cut">文件较大，只显示前 16 KB。</p>' : '')
      + '<pre class="pd-code"><code>' + lines.map((l, i) => '<span class="ln">' + (i + 1) + '</span>' + esc(l)).join('\n')
      + '</code></pre>';
  }

  async function open(name, opts) {
    const o = opts || {};
    let s;
    try { s = (await api('/api/market/detail/' + encodeURIComponent(name))).skill; }
    catch (e) { say(e.message, true); return; }
    let examples = [];
    try { examples = JSON.parse(s.examples || '[]'); } catch (e) { examples = []; }
    const pkg = s.package || {};
    const files = (pkg.files || []).slice();
    const counts = { all: files.length, py: 0, md: 0, cfg: 0, other: 0 };
    files.forEach((f) => { counts[TYPE(f)] += 1; });
    const st = { type: 'all', sel: -1 };
    const official = ['builtin', 'openscience', 'kunai'].includes(s.source);
    const published = ['approved', 'installed'].includes(s.status);
    const available = published && s.present !== false;
    const unavailable = published ? '缺少技能文件' : s.status === 'rejected' ? '已驳回' : '待审核';

    const box = document.createElement('div');
    box.className = 'mk-modal pd-mask';
    box.innerHTML = '<div class="pd" role="dialog" aria-modal="true" aria-label="' + esc(s.title || s.name) + '">'
      + '<header class="pd-h"><div><h3>' + esc(s.title || s.name)
      + (official ? '<span class="pd-chip ok">官方</span>' : '') + (s.installed ? '<span class="pd-chip">已安装</span>' : '')
      + '</h3>' + (s.description ? '<p>' + esc(s.description.replace(/[。；;]?\s*触发词[：:].*$/, '')) + '</p>' : '')
      + '<small>' + esc(s.name) + ' · ' + files.length + ' 个文件 · ' + kb(pkg.bytes || 0)
      + ' · Python ' + counts.py + ' · 文档 ' + counts.md + '</small></div>'
      + '<div class="pd-act">'
      + (!available ? '<span class="pd-chip wait">' + unavailable + '</span>'
        : s.installed ? '<a class="btn primary" href="#/studio?skill=' + encodeURIComponent(s.name)
          + '" data-use>去使用</a>' : '<button type="button" class="btn primary" data-in>安装</button>')
      + (s.installed ? '<button type="button" class="btn ghost" data-un>卸载</button>' : '')
      + '<button type="button" class="pd-x" aria-label="关闭">×</button></div></header>'
      + '<div class="pd-main"><aside class="pd-side">'
      + '<div class="pd-types" role="tablist">' + TYPES.filter(([k]) => k === 'all' || counts[k])
        .map(([k, n]) => '<button type="button" data-t="' + k + '"' + (k === 'all' ? ' class="on"' : '') + '>' + n
          + '<i>' + counts[k] + '</i></button>').join('') + '</div>'
      + '<div class="pd-tree"></div></aside>'
      + '<section class="pd-body"></section></div></div>';

    const tree = box.querySelector('.pd-tree');
    const body = box.querySelector('.pd-body');

    function paintTree() {
      const list = files.map((f, i) => [f, i]).filter(([f]) => st.type === 'all' || TYPE(f) === st.type);
      const groups = {};
      list.forEach(([f, i]) => {
        const d = f.path.includes('/') ? f.path.slice(0, f.path.lastIndexOf('/')) : '';
        (groups[d] = groups[d] || []).push([f, i]);
      });
      const order = Object.keys(groups).sort((a, b) => (a === '' ? -1 : b === '' ? 1 : a.localeCompare(b)));
      tree.innerHTML = '<button type="button" class="pd-f pd-ovb' + (st.sel < 0 ? ' on' : '') + '" data-i="-1">概览与说明</button>'
        + order.map((d) => (d ? '<div class="pd-dir">' + esc(d) + '/ <i>' + groups[d].length + '</i></div>' : '')
          + groups[d].map(([f, i]) => '<button type="button" class="pd-f' + (i === st.sel ? ' on' : '') + '" data-i="' + i
            + '" title="' + esc(f.path) + '">' + badge(f) + '<span>' + esc(d ? f.path.slice(d.length + 1) : f.path)
            + '</span><em>' + kb(f.size) + '</em></button>').join('')).join('')
        + (list.length ? '' : '<p class="pd-empty">没有这类文件。</p>')
        + (pkg.total > files.length ? '<p class="pd-note">共 ' + pkg.total + ' 个文件，这里列出前 ' + files.length + ' 个。</p>' : '');
      tree.querySelectorAll('[data-i]').forEach((b) => { b.onclick = () => select(parseInt(b.dataset.i, 10)); });
    }

    function select(i) {
      st.sel = i;
      tree.querySelectorAll('.pd-f').forEach((b) => b.classList.toggle('on', parseInt(b.dataset.i, 10) === i));
      if (i < 0 || !files[i]) {
        body.innerHTML = overview(s, examples);
        body.querySelectorAll('[data-ex]').forEach((b) => {
          b.onclick = async () => {
            try { await navigator.clipboard.writeText(b.dataset.ex); say('已复制示例任务'); }
            catch (e) { say('复制失败，请手动选中', true); }
          };
        });
        // 同组实现之间直接切换，不关弹窗重新找一遍
        body.querySelectorAll('[data-var]').forEach((b) => {
          b.onclick = () => { const n = b.dataset.var; close(); open(n, o); };
        });
      } else {
        body.innerHTML = code(files[i]);
        const cp = body.querySelector('[data-copy]');
        if (cp) cp.onclick = async () => {
          try { await navigator.clipboard.writeText(files[i].text); say('已复制 ' + files[i].path); }
          catch (e) { say('复制失败，请手动选中', true); }
        };
      }
      body.scrollTop = 0;
    }

    box.querySelectorAll('[data-t]').forEach((b) => {
      b.onclick = () => {
        st.type = b.dataset.t;
        box.querySelectorAll('[data-t]').forEach((x) => x.classList.toggle('on', x === b));
        paintTree();
      };
    });
    const close = () => { box.remove(); document.removeEventListener('keydown', onKey); };
    const onKey = (e) => { if (e.key === 'Escape') close(); };
    document.addEventListener('keydown', onKey);
    box.querySelector('.pd-x').onclick = close;
    const use = box.querySelector('[data-use]');
    if (use) use.onclick = close;
    box.onclick = (e) => { if (e.target === box) close(); };
    const act = async (url, msg) => {
      try { await api(url, { method: 'POST' }); close(); say(msg); if (o.onChange) o.onChange(); }
      catch (e) { say(e.message, true); }
    };
    const inB = box.querySelector('[data-in]');
    if (inB) inB.onclick = () => act('/api/market/install/' + encodeURIComponent(s.name), '已安装 ' + s.name);
    const unB = box.querySelector('[data-un]');
    if (unB) unB.onclick = () => act('/api/market/uninstall/' + encodeURIComponent(s.name), '已卸载 ' + s.name);

    paintTree();
    select(-1);
    document.body.appendChild(box);
    box.querySelector('.pd-x').focus();
  }

  window.KunaiPkg = { open };
})();
