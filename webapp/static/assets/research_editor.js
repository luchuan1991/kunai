'use strict';

async function openResearchEditor(view, pid, run) {
  const project = ResearchPaths.link(pid);
  const endpoint = '/api/research/' + encodeURIComponent(pid) + '/manuscript/' + encodeURIComponent(run);
  setTitle('SCI 稿件', '<a href="#/projects?mode=mine">我的方案</a> / <a href="' + project + '">研究结果</a> / SCI 稿件', 'projects');
  view.innerHTML = '<section class="sci-work"><p class="sub">正在读取本次研究记录…</p></section>';
  const root = view.querySelector('.sci-work');
  let doc;
  try {
    doc = await api(endpoint);
  } catch (error) {
    root.innerHTML = '<a href="' + project + '">返回方案</a>　' + esc(error.message);
    return;
  }
  if (!root.isConnected) return;
  const get = selector => root.querySelector(selector);
  root.innerHTML = `<div class="sci-tools">
    <a href="${project}" class="sci-back">← 研究结果</a><strong>${esc(doc.title)}</strong>
    <select aria-label="选择研究运行版本" class="sci-version">${doc.versions.map(v =>
      '<option value="' + v.run + '"' + (v.run === run ? ' selected' : '') + '>' + esc(v.time)
      + (v.edited ? ' · 已编辑' : '') + '</option>').join('')}</select>
    <span class="sci-save" role="status">已载入</span>
    <button class="btn ghost sm" id="sci-tex">导出 .tex</button>
    <a class="btn ghost sm" id="sci-pdf" download>PDF</a>
    <a class="btn sm primary" id="sci-zip" download>下载投稿工程</a>
  </div>
  <div class="sci-review">
    <button class="btn sm" aria-expanded="false" id="sci-pending"></button>
    <span>${esc(doc.gap)}</span>
  </div>
  <div class="sci-tasks" hidden></div>
  <form class="sci-fill" hidden>
    <label for="sci-answer"></label>
    <textarea id="sci-answer" rows="2" placeholder="填写已核实的内容，插入时自动转义 LaTeX 特殊字符"></textarea>
    <button class="btn primary sm" type="submit">写入正文</button>
    <button class="btn ghost sm" type="button">取消</button>
  </form>
  <div class="sci-grid">
    <section class="sci-col">
      <div class="sci-bar"><b>main.tex</b>
        <select class="sci-sections" aria-label="跳转章节"></select>
        <button id="sci-zotero" class="btn ghost sm" type="button" title="插入 Zotero 引用">Zotero</button>
        <label><input id="sci-auto" type="checkbox" checked> 自动编译</label>
        <button id="sci-run" class="btn primary sm" title="Ctrl + S">编译</button>
      </div>
      <textarea id="sci-source" spellcheck="false" autocomplete="off" aria-label="LaTeX 源码"></textarea>
    </section>
    <section class="sci-col">
      <div class="sci-bar"><b>PDF 预览</b><span class="sci-state" role="status"></span>
        <button class="btn sm ghost" id="sci-minus" aria-label="缩小">−</button>
        <button class="btn sm ghost" id="sci-zoom" aria-label="重置缩放">100%</button>
        <button class="btn sm ghost" id="sci-plus" aria-label="放大">＋</button>
      </div>
      <div class="sci-error" role="alert" hidden></div>
      <div class="sci-pages"></div>
    </section>
  </div>`;
  const editor = get('#sci-source');
  const tasks = get('.sci-tasks');
  const sections = get('.sci-sections');
  const pending = get('#sci-pending');
  const pages = get('.sci-pages');
  const status = get('.sci-state');
  const saveState = get('.sci-save');
  const errorBox = get('.sci-error');
  const auto = get('#sci-auto');
  const downloads = [get('#sci-pdf'), get('#sci-zip')];
  const labels = ['作者与单位', '研究背景与文献', '研究人群与样本量', '终点与缺失数据', '文献对比', '独立验证与偏倚', '伦理与知情同意',
    '数据和代码可用性', '作者贡献', '经费来源', '利益冲突', '致谢与写作辅助'];
  const titles = new Map(doc.prompts.map((prompt,i) => [prompt, labels[i]]));
  const form = get('.sci-fill');
  const answer = get('#sci-answer');
  const answers = new Map();
  let selected;
  answer.oninput = () => answers.set(selected[0], answer.value);
  form.querySelector('[type=button]').onclick = () => { form.hidden = true; };
  form.onsubmit = event => {
    event.preventDefault();
    const text = answer.value.trim();
    if (!text || !selected) return;
    const start = editor.value.indexOf(selected[0]);
    if (start < 0) return;
    const special = {'\\':'\\textbackslash{}', '~':'\\textasciitilde{}', '^':'\\textasciicircum{}'};
    const replacement = text.replace(/[\\%$&#_{}~^]/g, ch => special[ch] || '\\' + ch);
    editor.setRangeText(replacement, start, start + selected[0].length, 'end');
    answers.delete(selected[0]);
    form.hidden = true;
    editor.dispatchEvent(new Event('input'));
    jump(start, replacement.length);
  };
  const key = 'sci-draft:' + pid + ':' + run + ':' + doc.user;
  let saved = doc.source;
  let revision = doc.revision;
  let zoom = 100;
  let timer, compileTimer, activeSave, compiling, requested;
  editor.value = saved;
  setupZotero(root, editor, endpoint, jump);
  function cache() {
    try {
      if (saved === editor.value) localStorage.removeItem(key);
      else localStorage.setItem(key, JSON.stringify({source: editor.value, revision}));
    } catch { /* Server save remains available when storage is disabled. */ }
  }
  function jump(offset, length = 0) {
    editor.focus();
    editor.setSelectionRange(offset, offset + length);
    const prefix = editor.value.slice(0, offset);
    const mirror = document.createElement('div');
    mirror.className = 'sci-mirror';
    mirror.style.width = editor.clientWidth + 'px';
    mirror.textContent = prefix + '|';
    root.appendChild(mirror);
    editor.scrollTop = Math.max(0, mirror.offsetHeight - 105);
    mirror.remove();
  }
  function outline() {
    const items = [...editor.value.matchAll(/\\pending\{([^{}]*)\}/g)];
    pending.textContent = '投稿待补 ' + items.length + ' 项 ' + (tasks.hidden ? '▾' : '▴');
    tasks.replaceChildren();
    for (const m of items) {
      const btn = document.createElement('button');
      btn.textContent = titles.get(m[1]) || m[1];
      btn.title = m[1];
      btn.onclick = () => {
        selected = m;
        form.hidden = false;
        form.querySelector('label').textContent = m[1];
        answer.value = answers.get(m[0]) || '';
        jump(m.index, m[0].length);
      };
      tasks.append(btn);
    }
    if (!items.length) tasks.textContent = '占位符已清空，请逐项核实原始证据和期刊要求。';
    const title = Math.max(0, editor.value.indexOf('{\\LARGE'));
    sections.replaceChildren(new Option('跳转章节', ''), new Option('导言区', '0'), new Option('Title', title));
    for (const m of editor.value.matchAll(/\\(?:section\*?|subsection)\{([^}]+)\}|\\begin\{thebibliography\}/g)) {
      sections.add(new Option(m[1] || 'References', m.index));
    }
  }
  function outdated() {
    downloads.forEach(a => a.removeAttribute('href'));
    status.textContent = pages.childElementCount ? '显示上次编译' : '待编译';
  }
  async function save() {
    if (activeSave) { await activeSave; return save(); }
    if (saved === editor.value) return;
    const source = editor.value;
    saveState.textContent = '保存中…';
    activeSave = api(endpoint, {method:'PUT', body:JSON.stringify({source, revision})}).then(res => {
      saved = source;
      revision = res.revision;
      cache();
      saveState.textContent = saved === editor.value ? '已保存' : '待保存';
    }).catch(error => {
      saveState.textContent = '保存失败';
      errorBox.hidden = false;
      errorBox.textContent = error.message;
      throw error;
    }).finally(() => { activeSave = null; });
    await activeSave;
    if (saved !== editor.value) await save();
  }
  async function compile() {
    if (compiling) { requested = true; return; }
    compiling = true;
    requested = false;
    try {
      await save();
      if (!root.isConnected) return;
      const version = revision;
      status.textContent = '正在编译…';
      errorBox.hidden = true;
      const info = await api(endpoint + '/compile?revision=' + version, {method:'POST'});
      if (revision !== version || saved !== editor.value || !root.isConnected) return;
      const url = endpoint + '/' + version + '/';
      const top = pages.scrollTop;
      if (info.pages.length) {
        const images = info.pages.map((file, i) => {
          const img = new Image();
          img.alt = 'PDF 第 ' + (i+1) + ' 页';
          img.src = url + file;
          return img;
        });
        await Promise.all(images.map(img => img.decode()));
        if (revision !== version || saved !== editor.value || !root.isConnected) return;
        pages.replaceChildren(...images);
        pages.scrollTop = top;
      } else {
        const frame = document.createElement('iframe');
        frame.title = 'PDF 预览';
        frame.src = url + 'main.pdf?inline=true';
        pages.replaceChildren(frame);
      }
      downloads[0].href = url + 'main.pdf';
      downloads[1].href = url + 'submission.zip';
      status.textContent = info.pages.length ? '已更新 · ' + info.pages.length + ' 页' : '已更新';
      if (info.warnings.length) {
        errorBox.hidden = false;
        errorBox.textContent = info.warnings.join('\n');
      }
    } catch (error) {
      outdated();
      errorBox.hidden = false;
      errorBox.textContent = error.message;
    } finally {
      compiling = false;
      if (requested && root.isConnected) compile();
    }
  }
  pending.onclick = () => {
    tasks.hidden = !tasks.hidden;
    if (tasks.hidden) form.hidden = true;
    pending.setAttribute('aria-expanded', String(!tasks.hidden));
    outline();
  };
  sections.onchange = () => {
    if (sections.value !== '') jump(Number(sections.value));
    sections.value = '';
  };
  get('.sci-version').onchange = async e => {
    try {
      await save();
      location.hash = project + '?manuscript=' + e.target.value;
    } catch { e.target.value = run; }
  };
  get('#sci-tex').onclick = () => {
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([editor.value], {type:'application/x-tex;charset=utf-8'}));
    link.download = 'main.tex';
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  };
  const resize = value => {
    zoom = Math.min(200, Math.max(60, value));
    get('#sci-zoom').textContent = zoom + '%';
    pages.style.setProperty('--zoom', zoom + '%');
  };
  get('#sci-minus').onclick = () => resize(zoom - 15);
  get('#sci-plus').onclick = () => resize(zoom + 15);
  get('#sci-zoom').onclick = () => resize(100);
  errorBox.onclick = () => {
    const line = errorBox.textContent.match(/(?:main\.tex:|第 )(\d+)/);
    if (line) jump(editor.value.split('\n').slice(0, Number(line[1])-1).join('\n').length + 1);
  };
  get('#sci-run').onclick = () => { clearTimeout(compileTimer); compile(); };
  auto.onchange = () => { clearTimeout(compileTimer); if (auto.checked) compile(); };
  editor.onkeydown = e => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
      e.preventDefault();
      get('#sci-run').click();
    }
  };
  editor.oninput = () => {
    if (selected && !editor.value.includes(selected[0])) form.hidden = true;
    cache();
    outline();
    outdated();
    saveState.textContent = '待保存';
    clearTimeout(timer);
    clearTimeout(compileTimer);
    timer = setTimeout(() => save().catch(() => {}), 400);
    if (auto.checked) compileTimer = setTimeout(compile, 1150);
  };
  try {
    const recovered = JSON.parse(localStorage.getItem(key));
    if (recovered && recovered.revision === revision) editor.value = recovered.source;
  } catch { /* Ignore unavailable browser storage. */ }
  outline();
  const title = editor.value.indexOf('{\\LARGE');
  if (title > 0 && window.innerWidth > 1030) jump(title);
  compile();
}

function setupZotero(root, editor, endpoint, jump) {
  const picker = document.createElement('dialog');
  picker.className = 'sci-zotero';
  picker.setAttribute('aria-labelledby', 'sci-zotero-title');
  picker.innerHTML = '<form class="sci-zotero-search"><header><h2 id="sci-zotero-title">插入 Zotero 引用</h2>'
    + '<button class="btn ghost sm" type="button" aria-label="关闭">×</button></header>'
    + '<div><input type="search" aria-label="搜索 Zotero 文献" placeholder="标题、作者或年份" maxlength="160">'
    + '<button class="btn primary sm" type="submit">搜索</button></div></form>'
    + '<p class="sci-zotero-status" role="status"></p><ul></ul>'
    + '<footer><button class="btn ghost sm" type="button" hidden>加载更多</button></footer>';
  root.append(picker);
  const form = picker.querySelector('form');
  const field = picker.querySelector('input');
  const results = picker.querySelector('ul');
  const more = picker.querySelector('footer button');
  const status = picker.querySelector('[role=status]');
  let position, snapshot, query, next, sequence = 0;

  function insert(item) {
    const source = editor.value;
    const begin = '\\begin{document}';
    const beginDocument = source.indexOf(begin);
    const endDocument = source.lastIndexOf('\\end{document}');
    if (source !== snapshot || beginDocument < 0 || position < beginDocument + begin.length || position > endDocument) {
      status.textContent = '请关闭文献选择器，将光标放到正文中，再插入引用。';
      return;
    }
    const end = '\\end{thebibliography}';
    const bibStart = source.indexOf('\\begin{thebibliography}');
    const bibEnd = source.indexOf(end);
    if (bibStart >= 0 && (bibEnd < bibStart || position >= bibStart && position < bibEnd + end.length)) {
      status.textContent = '请将光标放到参考文献表以外的正文中。';
      return;
    }
    const before = source.slice(source.lastIndexOf('\n', position - 1) + 1, position);
    if (/(^|[^\\])(?:\\\\)*%/.test(before)) {
      status.textContent = '当前光标位于 LaTeX 注释中，请换到正文。';
      return;
    }
    const cite = '\\cite{' + item.key + '}';
    let anchor = position;
    if (!source.includes('\\bibitem{' + item.key + '}')) {
      const at = bibStart < 0 ? endDocument : bibEnd;
      const entry = bibStart < 0 ? '\n\\begin{thebibliography}{99}\n' + item.bibitem + '\n' + end + '\n'
        : '\n' + item.bibitem + '\n';
      editor.setRangeText(entry, at, at);
      if (at < anchor) anchor += entry.length;
    }
    editor.setRangeText(cite, anchor, anchor, 'end');
    picker.close();
    editor.dispatchEvent(new Event('input'));
    jump(anchor + cite.length);
  }

  async function search(start = 0) {
    const version = ++sequence;
    if (!start) {
      query = field.value.trim();
      results.replaceChildren();
    }
    more.hidden = true;
    status.textContent = '正在读取 Zotero…';
    try {
      const params = new URLSearchParams({q: query, start});
      const response = await api(endpoint + '/zotero?' + params, {cache: 'no-store'});
      if (!picker.open || version !== sequence) return;
      next = response.next;
      more.hidden = next == null;
      status.textContent = response.total ? '共 ' + response.total + ' 条' : (query ? '没有匹配的文献。' : 'Zotero 个人文献库为空。');
      for (const item of response.items) {
        const row = document.createElement('li');
        const button = document.createElement('button');
        button.type = 'button';
        const title = document.createElement('strong');
        title.textContent = item.title;
        const details = document.createElement('span');
        details.textContent = [item.authors.join(', '), item.venue, item.year].filter(Boolean).join(' · ');
        button.append(title, details);
        button.onclick = () => insert(item);
        row.append(button);
        results.append(row);
      }
    } catch (error) {
      if (picker.open && version === sequence) status.textContent = error.message;
    }
  }
  root.querySelector('#sci-zotero').onclick = () => {
    position = editor.selectionEnd;
    snapshot = editor.value;
    picker.showModal();
    field.focus();
    search();
  };
  form.onsubmit = event => { event.preventDefault(); search(); };
  form.querySelector('[type=button]').onclick = () => picker.close();
  more.onclick = () => search(next);
}
