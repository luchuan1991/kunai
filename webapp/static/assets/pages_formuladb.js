/* 方剂研究台。筛选条件和工作方留在本次页面中，结果与提交参数一起保存。 */
'use strict';

Pages.formuladb = function (view) {
  setTitle('方剂检索与挖掘', '<a href="#/datasets?sec=local">数据集</a> / 方剂检索与挖掘', 'tcm');
  const tabs = {
    search: ['方剂检索', 'search', '按方名、药味、证候、主治或出处检索', '检索'],
    ana: ['自拟方分析', 'stats', '统计性味归经、内部药对和相似方', '分析组成'],
    pred: ['自拟方预测', 'dynamic', '分别计算证候与治法的模型分值', '预测标签'],
    compat: ['配伍统计', 'kg', '按药味查标签，或按关键词查药味', '统计配伍'],
    sim: ['模拟生成', 'generate', '按主题匹配方剂并进行加权抽样', '生成模拟方'],
    pharma: ['药理解析', 'lab', '查看成分、关联靶点与 hERG 阻断评分', '解析药理'],
  };
  const examples = {
    ana: '黄芪、当归、川芎、赤芍、地龙、桃仁、红花',
    pred: '当归、川芎、白芍、熟地黄、党参、黄芪',
    pharma: '麻黄、陈皮、白术',
  };
  const hints = {
    ana: '至少 2 味。按药名统计性味归经，以归一化药味集合匹配相似方。',
    pred: '至少 2 味。使用 HERB 方剂标签训练，证候和治法分开评分。分值仅用于研究排序。',
    pharma: '至少 1 味。按 TCMSP 映射汇总成分和靶点，每味展示 OB 最高的 6 条成分。',
  };
  const endpoints = { ana: 'analyze', pred: 'predict', sim: 'simulate', compat: 'compat', pharma: 'pharma' };
  const base = '/api/tools/formula-db/';
  const root = document.createElement('div');
  root.className = 'fd';
  view.onclick = null;
  view.replaceChildren(root);
  const find = (sel) => root.querySelector(sel);
  const val = (id) => find('#fd-' + id).value.trim();
  const number = (n) => n.toLocaleString('zh-CN');
  const results = {};
  let tab = 'search';
  let draft = '';
  let origin = '';
  let selection = [];
  let meta;
  let facets;
  let request;
  let suggestTimer;
  let suggestion;
  let direction = 'drugs';
  let params = { drugs: '', target: '', min_support: 3 };
  let simulation = { theme: '', n_formula: 10, n_herb: 8, seed: 0 };
  let filters = { q: '', herb: '', syndrome: '', source: '', category: '', form: '', lib: '' };
  const facetLabel = { 'Chinese patent medicines': '中成药', 'Ancient TCM prescriptions': '古代方剂' };

  root.innerHTML = `
    <nav class="fd-nav" aria-label="方剂研究工具">
      ${Object.entries(tabs).map(([key, [name, icon, hint]]) => `
        <button type="button" class="cs-tab" data-t="${key}" title="${hint}">
          ${wfIcon(icon, 20)}${name}</button>`).join('')}
    </nav>
    <form id="fd-panel" class="fd-card" autocomplete="off"></form>
    <div id="fd-status" role="status"></div>
    <section id="fd-result" aria-label="结果"></section>
    <footer class="fd-line"><span id="fd-badge"></span>
      <a href="#/datasets?sec=local" id="fd-back">${wfIcon('datasets', 16)} 返回数据集</a></footer>`;
  const form = find('#fd-panel');
  const output = find('#fd-result');
  const status = find('#fd-status');

  function action(label, attr, icon = '') {
    return `<button type="button" class="fd-action" ${attr}>${icon ? wfIcon(icon, 16) : ''}${label}</button>`;
  }

  function mainAction() {
    return `<button type="submit" id="fd-go" class="fd-primary" title="Ctrl / ⌘ + Enter">
      ${wfIcon(tabs[tab][1], 17)}${tabs[tab][3]}</button>`;
  }

  function input(id, label, value, placeholder, attrs = '') {
    return `<label>${label}<input id="fd-${id}" value="${esc(value)}" placeholder="${esc(placeholder)}" ${attrs}></label>`;
  }

  function searchPanel() {
    const expanded = filters.herb || filters.syndrome || filters.source || filters.category || filters.form;
    return `<div class="fd-query">
      <div class="fd-suggest">${wfIcon('search', 20)}
        <input type="search" id="fd-q" aria-label="检索关键词" value="${esc(filters.q)}"
          placeholder="方名、药味、证候、主治或出处" aria-controls="fd-sug">
        <div id="fd-sug" hidden></div>
      </div>
      <select id="fd-lib" aria-label="来源库"></select>
      ${action('筛选', `id="fd-filter" aria-controls="fd-extra" aria-expanded="${!!expanded}"`, 'tune')}
      ${mainAction()}
    </div>
    <div class="fd-grid" id="fd-extra" ${expanded ? '' : 'hidden'}>
      ${input('herb', '包含药味', filters.herb, '单味药，含别名')}
      ${input('syn', '证候或主治', filters.syndrome, '关键词')}
      ${input('src', '出处', filters.source, '书名或来源', 'list="fd-sources"')}
      <datalist id="fd-sources"></datalist>
      <label>类别<select id="fd-cat"></select></label>
      <label>剂型<select id="fd-form"></select></label>
    </div>
    <div class="fd-line fd-samples"><span>示例</span>
      ${['四君子汤', '补阳还五汤', '当归', '气虚'].map(q => action(q, `data-query="${q}"`)).join('')}
      <button type="button" data-reset>重置条件</button></div>`;
  }

  function populate(facets) {
    function options(id, title, choices, value) {
      const select = find('#fd-' + id);
      select.replaceChildren(new Option(title, ''));
      for (const [key, name] of choices) select.add(new Option(name, key));
      select.value = value;
    }
    const list = (items = []) => items.map(name => [name, facetLabel[name] || name.split(' (')[0]]);
    options('lib', '全部来源库', facets?.lib?.map(x => [x.key, x.name]) ||
      [['herb', 'HERB'], ['local', '本地方剂库']], filters.lib);
    options('cat', '全部类别', list(facets?.category), filters.category);
    options('form', '全部剂型', list(facets?.form), filters.form);
    find('#fd-sources').innerHTML = (facets?.source || []).map(s => `<option value="${esc(s)}"></option>`).join('');
  }

  function editor() {
    return `<div class="fd-edit">
      <div><div class="fd-line"><label for="fd-herbs">工作方组成</label>
        <span class="fd-origin">${esc(origin || '手动录入')}</span>
        ${action('清空', 'data-clear')}</div>
        <textarea id="fd-herbs" spellcheck="false" placeholder="输入药味，以顿号、逗号、空格或换行分隔">${esc(draft)}</textarea>
        <div class="fd-line fd-options">${action('载入示例', 'data-example', 'feed')}
          ${action('从方剂库选取', 'data-t="search"', 'search')}
          ${mainAction()}</div>
      </div>
      <aside><h3>${wfIcon(tabs[tab][1], 19)}${tabs[tab][3]}</h3>
        <p>${hints[tab]}</p><span>示例药味</span><p>${examples[tab]}</p></aside></div>`;
  }

  function compatPanel() {
    const forward = direction === 'drugs';
    return `<div class="fd-line"><div class="fd-switch">
      ${action('药味查标签', `data-mode="drugs" aria-pressed="${forward}"`)}
      ${action('关键词查药味', `data-mode="target" aria-pressed="${!forward}"`)}</div>
      <span>按方剂计数，每项在同一首方中只计一次</span></div>
      <div class="fd-grid fd-compat">
        ${forward ? input('drugs', '药味（1–8 味）', params.drugs, '如 黄芪、当归') : ''}
        ${input('target', '关键词' + (forward ? '（可选）' : ''), params.target, '证候、主治、方名或出处')}
        ${input('support', '药对最少出现次数', params.min_support, '', 'type="number" min="1" required')}
      </div><div class="fd-line fd-options">
      ${action('载入示例', 'data-example', 'feed')}
      ${forward && draft ? action('使用工作方', 'data-import', 'tcm') : ''}
      ${mainAction()}</div>`;
  }

  function simulatePanel() {
    const s = simulation;
    return `<div class="fd-line"><h3>${wfIcon('generate', 19)}组方模拟</h3>
      <span>按药味频次加权抽样，固定种子可复现。仅供研究模拟。</span></div>
      <div class="fd-grid fd-sim">
        ${input('theme', '主题关键词', s.theme, '留空使用全库，如 补益')}
        ${input('n', '生成数量（首）', s.n_formula, '', 'type="number" min="1" max="50" required')}
        ${input('k', '每方药味（味）', s.n_herb, '', 'type="number" min="2" max="20" required')}
        ${input('seed', '随机种子', s.seed, '', 'type="number" min="0" max="2147483647" required')}
      </div><div class="fd-line fd-options">${action('载入示例', 'data-example', 'feed')}${mainAction()}</div>`;
  }

  function readPanel() {
    if (tab === 'search') {
      filters = { q: val('q'), herb: val('herb'), syndrome: val('syn'), lib: val('lib'),
        category: val('cat'), source: val('src'), form: val('form') };
      return { ...filters };
    }
    if (tab === 'compat') {
      if (direction === 'drugs') params.drugs = val('drugs');
      params.min_support = Number(val('support'));
      params.target = val('target');
      return { ...params, drugs: direction === 'drugs' ? params.drugs : '' };
    }
    if (tab === 'sim') {
      simulation = { theme: val('theme'), n_formula: Number(val('n')), n_herb: Number(val('k')), seed: Number(val('seed')) };
      return { ...simulation };
    }
    if (val('herbs') !== draft.trim()) updateDraft(val('herbs'));
    return { herbs: draft.trim() };
  }

  function updateDraft(text, name = '') {
    if (draft && params.drugs === draft) {
      params.drugs = text;
      if (direction === 'drugs') delete results.compat;
    }
    draft = text;
    origin = name;
    for (const key of Object.keys(examples)) delete results[key];
    if (find('.fd-origin')) find('.fd-origin').textContent = origin || '手动录入';
  }

  function renderPanel() {
    root.querySelectorAll('.fd-nav button').forEach(button => {
      const on = button.dataset.t === tab;
      button.classList.toggle('on', on);
      button.setAttribute('aria-pressed', String(on));
    });
    if (tab === 'search') {
      form.innerHTML = searchPanel();
      populate(facets);
    } else if (tab === 'compat') form.innerHTML = compatPanel();
    else if (tab === 'sim') form.innerHTML = simulatePanel();
    else form.innerHTML = editor();
    status.textContent = '';
    output.replaceChildren();
    if (results[tab]) showResult();
    else if (tab === 'search') run();
  }

  function bars(rows, unit = ' 首', percent = false) {
    if (!rows?.length) return '<p class="fd-muted">暂无符合条件的记录</p>';
    const max = percent ? 100 : Math.max(...rows.map(row => row.n), 1);
    return rows.map(row => `<div class="fd-bar" title="${esc(row.tip || row.name || row.pair)}">
      <span>${esc(row.name || row.pair)}</span><div><i style="width:${100 * row.n / max}%"></i></div>
      <strong>${number(row.n)}${unit}</strong></div>`).join('');
  }

  function group(title, content) {
    return `<section class="fd-block"><h3>${title}</h3>${content}</section>`;
  }

  function metrics(entries) {
    return `<div class="fd-metrics">${entries.map(([label, value]) =>
      `<div class="cs-k"><span>${label}</span><b>${number(value)}</b></div>`).join('')}</div>`;
  }

  function use(row) {
    const index = selection.push(row) - 1;
    return action('带入分析', `data-use="${index}" title="用${esc(row.name)}的组成替换工作方并打开分析"`, 'arrowRight');
  }

  function formulaList(items) {
    return items.map(row => `<article class="fd-item">
      <div><strong>${esc(row.name)}</strong>
        ${row.similarity != null ? `<b>${row.similarity}%</b> · 共有 ${row.shared} 味` : ''}
        <p>${esc(row.herbs.join('、'))}</p>
        <small>${esc([row.lib, row.source, row.syndrome].filter(Boolean).join(' · '))}</small>
      </div>${use(row)}</article>`).join('') || '<p>暂无匹配方剂</p>';
  }

  function table(headers, rows, cls = '') {
    return `<div class="fd-table ${cls}"><table><thead><tr>${headers.map(h => `<th scope="col">${h}</th>`).join('')}</tr></thead>
      <tbody>${rows.map(cells => `<tr>${cells.map((v, i) =>
        `<td data-label="${headers[i]}">${v}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  }

  function searchResult(r) {
    if (!r.total) return `<div class="fd-empty">${wfIcon('search', 30)}<h3>未找到匹配方剂</h3>
      <p>请检查关键词，或减少筛选条件。</p>${action('查看全部方剂', 'data-reset')}</div>`;
    const pages = Math.ceil(r.total / r.size);
    const rows = r.rows.map(row => [
      `<strong>${esc(row.name)}</strong><small>${esc(row.source || '出处未收录')}</small>`,
      `<span class="fd-lib ${row.lib === 'HERB' ? 'hb' : 'loc'}">${esc(row.lib)}</span>`,
      `<details><summary title="展开组成与方剂信息">${esc(row.herbs.slice(0, 5).join('、'))}${row.herbs.length > 5 ? '…' : ''}
        <b>${row.herbs.length} 味</b></summary>
        <p>${esc(row.herbs.join('、'))}</p>
        ${esc([facetLabel[row.category] || row.category, row.form].filter(Boolean).join(' · '))}</details>`,
      `<div>${row.syndrome ? `<strong>${esc(row.syndrome)}</strong>` : ''}${esc(row.indication || (row.syndrome ? '' : '—'))}</div>`,
      use(row),
    ]);
    return `<div class="fd-line fd-result-head"><h3>检索结果 <b>${number(r.total)}</b></h3>
      <span>HERB ${number(r.n_herb)} · 本地 ${number(r.n_local)}</span>
      <div id="fd-xp"></div></div>
      ${table(['方名 / 出处', '来源库', '组成', '标签 / 主治功效', '操作'], rows, 'fd-library')}
      <div class="fd-line fd-pager">
        ${action('上一页', 'id="fd-prev" ' + (r.page <= 1 ? 'disabled' : ''))}
        <span>第 ${r.page} / ${number(pages)} 页</span>
        ${action('下一页', 'id="fd-next" ' + (r.page >= pages ? 'disabled' : ''))}
      </div>`;
  }

  function analysis(r) {
    const labels = [['nature', '药性'], ['flavor', '药味'], ['meridian', '归经'], ['category', '功效类别']];
    const aliases = Object.entries(r.aliased).map(([a, b]) => a + ' → ' + b);
    return metrics([['药味数', r.n_herbs], ['含全方', r.n_contains], ['相似方', r.n_similar ?? r.similar.length],
      ['子方（含同方）', r.n_sub_formulas ?? r.sub_formulas.length]]) + `
      ${r.missing.length ? `<p class="fd-warn">性味归经未收录 · ${esc(r.missing.join('、'))}</p>` : ''}
      ${aliases.length ? `<p>药性查表别名 · ${esc(aliases.join('、'))}</p>` : ''}
      <div class="fd-cols">${labels.map(([key, name]) => group(name, bars(r[key], ' 味'))).join('')}</div>
      <details class="fd-fold"><summary>方内药对 · 展示 ${r.pairs.length} / ${r.n_pairs ?? r.pairs.length} 组</summary>
        <div class="fd-tags">${r.pairs.map(p => action(esc(p.pair), `data-pair="${esc(p.pair)}" title="查看本药对的配伍统计"`)).join('')}</div>
      </details>
      <details class="fd-fold"><summary>含全方的标签与主治功效</summary>
        <div class="fd-cols">${group('原始标签', bars(r.syndrome))}${group('主治与功效词', bars(r.indication))}</div>
      </details>
      ${group('相似方 · Jaccard ≥ 15%', formulaList(r.similar))}
      <details class="fd-fold"><summary>子方与同方 · 展示 ${r.sub_formulas.length} 首</summary>${formulaList(r.sub_formulas)}</details>`;
  }

  function prediction(r) {
    const blocks = Object.entries(r.channels).map(([name, c]) => {
      const rows = c.rows.map(x => ({ name: x.label, n: x.posterior,
        tip: `训练 ${x.n_train} 条 · 输入药味覆盖 ${(100 * x.coverage).toFixed(1)}%` }));
      return group(esc(name) + ' · 模型分值', `
        <p>${c.n_classes} 类 · ${number(c.n_train)} 条训练标签</p>
        ${bars(rows, '%', true)}
        ${c.n_holdout ? `<p>留出 ${c.n_holdout_groups} 组 / ${c.n_holdout} 条 · hit@1 ${c.hit1}% · hit@3 ${c.hit3}%</p>` : ''}
        ${c.unrecognized?.length ? `<p class="fd-warn">训练集未覆盖 · ${esc(c.unrecognized.join('、'))}</p>` : ''}
        ${c.note ? `<p>${esc(c.note)}</p>` : ''}`);
    });
    return `<div class="fd-cols">${blocks.join('')}</div>
      <details class="fd-fold"><summary>标签分组与验证方法</summary>
      <p>${esc(r.vocab.note)}。 ${esc(r.unavailable)}</p>
      <p>${Object.entries(r.label_breakdown).map(([k, v]) => `${esc(k)} ${v.labels} 类 / ${number(v.pairs)} 条`).join(' · ')}</p>
      <p>按归一化组成分组，固定种子划出最多 200 组。hit@1 和 hit@3 分别表示真实标签排在首位和前三位的比例。</p></details>`;
  }

  function compatibility(r) {
    if (!r.n_formulas) return '<p class="fd-empty">未匹配到方剂，请减少药味或调整关键词。</p>';
    return `<div class="fd-line"><h3>匹配 ${number(r.n_formulas)} 首方</h3>
      <span>${esc([r.drugs.join('、'), r.target].filter(Boolean).join(' · '))}</span></div>
      <div class="fd-cols"><div>${r.mode === 'drugs→targets'
        ? group('常见原始标签', bars(r.syndrome)) + group('主治与功效词', bars(r.indication))
        : group('常见药味', bars(r.herbs))}</div>
        ${group('共现药对', bars(r.pairs))}</div>`;
  }

  function simulated(r) {
    const rows = r.formulas.map((herbs, i) => ({ name: '模拟方 ' + (i + 1), herbs }));
    const density = r.density.map(x => ({ name: x.herb, n: x.p }));
    return `<div class="fd-line"><h3>${esc(r.subset)} · ${number(r.n_pool)} 首方</h3>
      <span>候选 ${number(r.n_herbs_available)} 味 · 种子 ${r.seed}</span></div>
      <div class="fd-cols">${group('模拟组合', formulaList(rows))}
      ${group('药味频次占比 · 前 15 位', bars(density, '%'))}</div>`;
  }

  function pharmacology(r) {
    const fixed = (v, digits) => Number.isFinite(v) ? v.toFixed(digits) : '—';
    const hergCell = c => {
      const note = esc(c.hERG_note || '未评分');
      if (!Number.isFinite(c.hERG)) return `<span class="fd-muted" title="${note}">—</span><small>${note}</small>`;
      const flag = c.hERG >= r.herg_model.threshold ? ' fd-flag' : '';
      return `<span class="fd-score${flag}" title="${esc(r.herg_model.version)} · ${note}">${fixed(c.hERG, 4)}</span><small>${note}</small>`;
    };
    const sections = r.rows.map((h, i) => {
      const rows = h.rows.map(c => [
        `<strong>${esc(c.name)}</strong><small>${esc(c.mol_id)}</small>`,
        fixed(c.ob, 1), fixed(c.dl, 3), fixed(c.mw, 2), fixed(c.logp, 2),
        c.n_targets ? `<details><summary>${c.n_targets} 个</summary>${esc(c.targets)}</details>` : '—',
        esc(c.ames || '—'), esc(c.cyp3a4 || '—'), hergCell(c),
      ]);
      return `<details class="fd-fold" ${i ? '' : 'open'}><summary>${esc(h.herb)}
        <span>${h.n_ingredients} 个成分 · OB ≥ 30% ${h.n_ob30} 个 · DL ≥ 0.18 ${h.n_dl018} 个 · ${h.n_targets} 个靶点</span></summary>
        ${table(['成分', 'OB (%)', 'DL', 'MW (Da)', 'logP', '靶点示例', 'Ames', 'CYP3A4', 'hERG 评分'], rows, 'fd-compounds')}
        </details>`;
    });
    return metrics([['映射药味', r.n_herbs], ['成分条目', r.n_ingredients], ['OB ≥ 30%', r.n_active],
      ['去重靶点', r.n_targets], ['展示条目 Ames 检出', r.n_toxic_hint], ['hERG 已评分条目', r.n_herg_scored ?? 0]]) + `
      ${r.missing.length ? `<p class="fd-warn">成分映射未覆盖 · ${esc(r.missing.join('、'))}</p>` : ''}
      <p>本地映射覆盖 ${number(r.coverage.n_herbs)} 味药、${number(r.coverage.n_links)} 条关系。— 表示缺少数据。</p>
      ${r.herg_model ? `<p>hERG 单成分初筛 · 分数越高越倾向阻断，≥ ${r.herg_model.threshold} 提示预测阳性。仅供研究。</p>` : ''}
      ${sections.join('')}`;
  }

  function showResult() {
    selection = [];
    const { data, payload } = results[tab];
    const render = { search: searchResult, ana: analysis, pred: prediction, compat: compatibility,
      sim: simulated, pharma: pharmacology };
    const header = tab === 'search' ? '' : `<div class="fd-line fd-result-head">
      <h3>${wfIcon(tabs[tab][1], 18)}${tabs[tab][0]}结果</h3>
      ${action('下载结果 JSON', 'data-save title="包含本次参数、数据来源和结果"', 'note')}</div>`;
    output.innerHTML = `<div class="fd-card">${header}${render[tab](data)}
      <p class="fd-note">${esc(data.note)}</p></div>`;
    if (tab === 'search' && data.total) {
      window.Exporter?.mount(find('#fd-xp'), { resource: 'formula', query: payload, selected: [] });
    }
  }

  function closeSuggestions() {
    clearTimeout(suggestTimer);
    suggestion?.abort();
    const box = find('#fd-sug');
    if (box) box.hidden = true;
  }

  function cancel() {
    closeSuggestions();
    request?.abort();
    request = null;
    output.removeAttribute('aria-busy');
    status.textContent = '';
    find('#fd-go').disabled = false;
  }

  function message(text, failed = false) {
    status.textContent = text;
    status.classList.toggle('fd-warn', failed);
  }

  async function run(page = 1) {
    cancel();
    const payload = readPanel();
    if (tab in examples && !payload.herbs) return message('请输入药味，或点击「载入示例」。', true);
    if (tab === 'compat' && !(direction === 'drugs' ? payload.drugs : payload.target)) {
      return message(direction === 'drugs' ? '请填写药味。' : '请填写检索关键词。', true);
    }
    const controller = new AbortController();
    request = controller;
    const search = tab === 'search';
    const path = search ? 'search?' + new URLSearchParams({ ...payload, page, size: 20 }) : endpoints[tab];
    const options = search ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload) };
    find('#fd-go').disabled = true;
    output.setAttribute('aria-busy', 'true');
    message(search ? '正在检索方剂…' : '正在计算，请稍候…');
    try {
      const response = await fetch(base + path, { ...options, signal: controller.signal });
      const data = await response.json();
      if (controller !== request || !root.isConnected) return;
      if (!response.ok || data.ok === false) {
        throw new Error(data.error || (typeof data.detail === 'string' && data.detail) || '请求失败，请检查输入后重试。');
      }
      results[tab] = { payload, data, created: new Date().toISOString() };
      if (tab in examples && origin) results[tab].origin = origin;
      if (search) {
        facets = data.facets;
        populate(facets);
      }
      showResult();
      message('');
    } catch (error) {
      if (controller !== request || !root.isConnected) return;
      delete results[tab];
      output.replaceChildren();
      message(error.message, true);
    } finally {
      if (controller === request) {
        request = null;
        find('#fd-go').disabled = false;
        output.removeAttribute('aria-busy');
      }
    }
  }

  async function suggest(q) {
    const controller = new AbortController();
    suggestion = controller;
    try {
      const data = await api(base + 'suggest?' + new URLSearchParams({ q }), { signal: controller.signal });
      if (!root.isConnected || controller.signal.aborted || tab !== 'search' || val('q') !== q) return;
      const box = find('#fd-sug');
      box.innerHTML = data.hits.map(row => action(
        `<strong>${esc(row.name)}</strong><span>${esc(row.lib)} · ${row.herbs.length} 味 · ${esc(row.where)}</span>`,
        `data-suggest="${esc(row.name)}"`)).join('');
      box.hidden = !data.hits.length;
    } catch { /* 联想不可用时仍可提交检索。 */ }
  }

  function switchTo(next) {
    cancel();
    tab = next;
    renderPanel();
  }

  function reveal(element) {
    element.scrollIntoView?.({ block: 'nearest' });
  }

  function download() {
    const record = { tool: tabs[tab][0], database: meta, ...results[tab] };
    const url = URL.createObjectURL(new Blob([JSON.stringify(record, null, 2)], { type: 'application/json' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = 'kunai_' + tabs[tab][0] + '_' + record.created.slice(0, 10) + '.json';
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
  }

  function resetSearch(q = '') {
    for (const key of Object.keys(filters)) filters[key] = '';
    filters.q = q;
    delete results.search;
    switchTo('search');
  }

  form.onsubmit = event => {
    event.preventDefault();
    run();
  };
  form.onkeydown = event => {
    if (event.key === 'Escape') closeSuggestions();
    if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      form.requestSubmit();
    }
  };
  form.onpointerdown = event => {
    if (event.target.closest('[data-suggest]')) event.preventDefault();
  };
  form.onfocusout = event => {
    if (!event.relatedTarget?.closest('.fd-suggest')) closeSuggestions();
  };
  form.oninput = event => {
    cancel();
    if (tab === 'search') {
      const q = val('q');
      if (event.target.id === 'fd-q' && q) suggestTimer = setTimeout(() => suggest(q), 240);
      delete results.search;
      output.replaceChildren();
      message('点击「检索」或按 Enter 查看匹配方剂。');
    } else {
      if (event.target.id === 'fd-herbs') updateDraft(event.target.value);
      delete results[tab];
      output.replaceChildren();
    }
  };
  form.onchange = event => {
    if (tab === 'search' && event.target.tagName === 'SELECT') run();
  };

  root.onclick = event => {
    const button = event.target.closest('button');
    if (!button || button.disabled || button.type === 'submit' || button.closest('#fd-xp')) return;
    const d = button.dataset;
    if (d.t) {
      if (d.t === tab) return;
      readPanel();
      if (d.t === 'compat' && draft && !params.drugs && !params.target && !results.compat) {
        params.drugs = draft;
      }
      switchTo(d.t);
    } else if (button.id === 'fd-filter') {
      const extra = find('#fd-extra');
      extra.hidden = !extra.hidden;
      button.setAttribute('aria-expanded', String(!extra.hidden));
    } else if ('reset' in d || d.query) {
      resetSearch(d.query);
    } else if (d.suggest) {
      find('#fd-q').value = d.suggest;
      run();
    } else if (button.id === 'fd-prev' || button.id === 'fd-next') {
      run(results.search.data.page + (button.id === 'fd-prev' ? -1 : 1));
      reveal(form);
    } else if ('use' in d) {
      const row = selection[Number(d.use)];
      updateDraft(row.herbs.join('、'), [row.name, row.lib, row.source].filter(Boolean).join(' · '));
      switchTo('ana');
      reveal(form);
      find('#fd-herbs').focus({ preventScroll: true });
    } else if (d.pair) {
      direction = 'drugs';
      params = { drugs: d.pair.replace(' + ', '、'), target: '', min_support: 3 };
      delete results.compat;
      switchTo('compat');
      reveal(form);
      run();
    } else if (d.mode) {
      if (direction === d.mode) return;
      readPanel();
      direction = d.mode;
      delete results.compat;
      switchTo('compat');
    } else if ('clear' in d || 'example' in d || 'import' in d) {
      if (tab === 'compat') {
        params = { drugs: 'import' in d ? draft : '黄芪、当归',
          target: direction === 'target' ? '气虚' : '', min_support: 3 };
      } else if (tab === 'sim') {
        simulation = { theme: '补益', n_formula: 6, n_herb: 8, seed: 42 };
      } else {
        if ('clear' in d) updateDraft('');
        else updateDraft(examples[tab], '示例药味');
      }
      delete results[tab];
      switchTo(tab);
    } else if ('save' in d) download();
  };

  renderPanel();
  api(base + 'fields').then(data => {
    if (!root.isConnected) return;
    meta = data;
    find('#fd-badge').textContent = `HERB ${number(data.n_herb)} 首 · 本地 ${number(data.n_local)} 首 · 建库 ${data.built}`;
  }).catch(() => {
    find('#fd-badge').textContent = '暂时无法获取库版本';
  });
};
