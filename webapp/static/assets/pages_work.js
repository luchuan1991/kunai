/* 影像工具 + 研究方案：面向临床医生的工作区。
 *
 * 与 pages.js 的分工：那边是「单条命令」，这里是「一批工具」与「一个课题」。
 * 工具是目录进目录出，方案是多阶段（data/train/eval）+ 参数队列 + 指标汇总。
 */

/* ============================ 科研工具（技能市场分区） ============================
 * 科研工具页已并入技能市场：本函数只负责在市场里渲染三个分区之一，不再是独立页面。
 *   analysis = 分析工具（平台内可运行）+ 能力线卡片墙
 *   batch    = 批处理工具（影像/数据，目录进目录出）
 *   online   = 在线平台（外链官网，可自定义添加）
 * 原来的「本地数据库」三张卡已挪到数据集页（#/datasets?sec=local）。 */
Pages.tools = function (view, sec) {
  sec = ['analysis', 'batch', 'online'].includes(sec) ? sec : 'analysis';
  const state = { cat: '__all__', kw: '', catalog: null, timer: null };
  const HEAD = {
    analysis: '选择分析方法',
    batch: '批量处理影像与数据',
    online: '在线平台与科研软件',
  };

  view.innerHTML = ''
    + '<div class="mk-toolbar"><div class="mk-controls">'
    + '  <h2>' + HEAD[sec] + '</h2>'
    + (sec === 'analysis' ? '<button class="mk-jump" id="go-cap">全部科研能力 ' + ic('layers', 15) + '</button>' : '')
    + '  <div class="mk-query">'
    + '    <input class="search" id="tool-search" placeholder="'
    + (sec === 'online' ? '搜平台或软件…' : '搜工具…') + '">'
    + (sec === 'online' ? '    <button class="btn sm" id="link-add">＋ 添加外链</button>' : '')
    + '  </div>'
    + '</div>'
    + (sec === 'online' ? '' : '<div class="mk-stages" id="tool-tabs"></div>')
    + '</div>'
    + '<div id="tool-run"></div>'
    + '<div id="tool-list"></div>'
    // 能力线卡片墙：放在分析工具下面。上面是「找具体工具」，卡片墙是「先看有什么」。
    + (sec === 'analysis' ? '<div id="cap-wall"></div>' : '');

  const paintTabs = () => {
    const host = $('#tool-tabs');
    if (!host) return;
    const cats = sec === 'analysis'
      ? analysisGroups.map(([cn, , ids]) => ({ key: cn, cn,
          tools: state.catalog.analyses.filter((t) => ids.includes(t.id)) }))
      : state.catalog.categories || [];
    const total = sec === 'analysis' ? state.catalog.analyses.length : state.catalog.total;
    host.innerHTML = [{ key: '__all__', cn: '全部', n: total }]
      .concat(cats.filter((c) => c.tools.length).map((c) => ({ key: c.key, cn: c.cn, n: c.tools.length })))
      .map((c) => '<button class="tab' + (c.key === state.cat ? ' on' : '')
        + '" data-c="' + esc(c.key) + '">' + esc(c.cn) + '<i>' + c.n + '</i></button>').join('');
  };

  // 图标按用途挑：同一排卡片全是同一个"文档"图标时，扫读几乎要靠读字
  const swIcon = (tags) => {
    const t = (tags || []).join(' ');
    if (/文献|引文|检索|全文|综述/.test(t)) return 'library';
    if (/绘图|排版|素材|机制图|图形/.test(t)) return 'figures';
    if (/统计|编程/.test(t)) return 'stats';
    return 'misc';
  };

  // 图标三选一：纯色块（自建默认）、本地图片、或按标签挑线框图标
  const swIconHtml = (t) => {
    const g = t.icon || {};
    if (g.mode === 'image' && g.img) {
      return '<span class="tc-ico tc-ico-img"><img src="' + esc(g.img) + '" alt=""></span>';
    }
    if (g.mode === 'color' || g.mode === 'auto') {
      const host = (t.official || '').replace(/^https?:\/\//i, '').split('/')[0];
      const fav = g.mode === 'auto' && host
        ? '<img src="https://' + esc(host) + '/favicon.ico" alt="" onerror="this.remove()">' : '';
      return '<span class="tc-ico tc-ico-color" style="background:' + esc(g.color || '#3B6FF5')
        + '">' + esc(g.text || '') + fav + '</span>';
    }
    return '<span class="tc-ico">' + ic(swIcon(t.tags), 16) + '</span>';
  };

  const analysisGroups = [
    ['研究设计与评估', 'stats', ['sample_size', 'causal_effect', 'mr', 'uncertainty', 'fairness']],
    ['组学与网络', 'omics', ['scrna', 'omics_fusion', 'enrich_go_kegg', 'virtual_ko', 'ppi', 'net_perturb']],
    ['影像与模拟', 'radiomics', ['rad_mech', 'cfd_num', 'md_bind']],
    ['药理与靶点', 'drug', ['admet', 'target_calc', 'docking', 'drug_target_mode', 'disease_target', 'blood_absorbed', 'pbpk']],
    ['中医与方剂', 'tcm', ['formula_roles', 'consilia']],
    ['投稿准备', 'figures', ['fig_spec']],
  ];
  const routes = {
    admet: 'admet', docking: 'docking', drug_target_mode: 'drug-target',
    enrich_go_kegg: 'enrich', blood_absorbed: 'absorbed', ppi: 'ppi',
    disease_target: 'disease-target', consilia: 'consilia', scrna: 'scrna',
    pbpk: 'pbpk', formula_roles: 'formula', target_calc: 'target-calc',
    virtual_ko: 'virtual-ko', net_perturb: 'net', omics_fusion: 'omics',
    causal_effect: 'causal', rad_mech: 'rad-mech', cfd_num: 'cfd', md_bind: 'md-bind',
    mr: 'mr', sample_size: 'sample-size', fig_spec: 'figspec',
    uncertainty: 'uncertainty', fairness: 'fairness',
  };

  const anSection = (kw) => {
    const all = state.catalog?.analyses || [];
    const cards = all.map((t) => {
      const [group, icon] = analysisGroups.find((g) => g[2].includes(t.id)) || ['其他', 'tools'];
      if (state.cat !== '__all__' && group !== state.cat) return '';
      const tags = t.tags || [];
      if (![group, t.name, t.en, t.desc, ...tags].join(' ').toLowerCase().includes(kw)) return '';
      const action = t.local && routes[t.id]
        ? `<a class="lnk-go" href="#/${routes[t.id]}" title="打开${esc(t.name)}">立即开始 ${ic('arrowRight', 15)}</a>`
        : `<button class="lnk-go" data-an="${esc(t.id)}">打开服务 ${ic('arrowUpRight', 15)}</button>`;
      return `<article class="tool-card an">
        <div class="tc-h"><span class="tc-ico" data-icon="${icon}">${ic(icon, 19)}</span>
          <b>${esc(t.name)}</b></div>
        <div class="tc-d" title="${esc(t.desc)}">${esc(t.desc)}</div>
        <div class="tc-dep">${tags.map((tag) => '<span class="badge">' + esc(tag) + '</span>').join('')}</div>
        <div class="tc-f"><span class="mk-domain">${group}</span>${action}</div>
      </article>`;
    }).filter(Boolean);
    if (!cards.length) return '';
    return `<section class="tool-sec"><div class="tool-sec-h"><b>分析工具</b>
      <span class="sub">${cards.length} 个</span></div><div class="tool-grid">${cards.join('')}</div></section>`;
  };

  // 科研软件：只有官网链接，没有参数表单。卡片结构与影像工具保持一致，
  // 但按钮换成外链 —— 谁也不希望在"工具"页点进去发现要装一个 exe。
  const swSection = (kw) => {
    const list = ((state.catalog && state.catalog.software) || []).filter((t) => !kw
      || (t.name + t.en + t.use + (t.tags || []).join(' ')).toLowerCase().includes(kw));
    if (!list.length) return '';
    return '<div class="tool-sec"><div class="tool-sec-h"><b>工具与平台</b>'
      + '<span class="sub">' + list.length + ' 个 · 官网直达</span></div>'
      + '<div class="tool-grid">' + list.map((t) => ''
        + '<div class="tool-card sw">'
        + '<div class="tc-h">' + swIconHtml(t)
        + '<b>' + esc(t.name) + '</b>'
        + (t.id !== t.name ? '<i class="mono">' + esc(t.id) + '</i>' : '') + '</div>'
        + '<div class="tc-d">' + esc(t.use) + '</div>'
        + ((t.tags || []).length ? '<div class="tc-dep">' + t.tags.map((n) =>
          '<span class="badge">' + esc(n) + '</span>').join(' ') + '</div>' : '')
        + '<div class="tc-f">'
        + (t.custom ? '<button class="btn sm ghost" data-edit="' + esc(t.id) + '">编辑</button>'
          + '<button class="btn sm ghost" data-del="' + esc(t.id) + '">删除</button>' : '')
        + '<a class="btn sm" href="' + esc(t.official) + '" target="_blank"'
        + ' rel="noopener noreferrer">官网 ↗</a></div>'
        + '</div>').join('') + '</div></div>';
  };

  const paintList = () => {
    const cats = (state.catalog && state.catalog.categories) || [];
    const kw = state.kw.toLowerCase();
    const pick = state.cat === '__all__' ? cats : cats.filter((c) => c.key === state.cat);
    const html = sec !== 'batch' ? '' : pick.map((c) => {
      const list = c.tools.filter((t) => !kw
        || (t.id + t.title + t.desc).toLowerCase().includes(kw));
      if (!list.length) return '';
      return '<div class="tool-sec"><div class="tool-sec-h"><b>' + esc(c.cn) + '</b>'
        + '<span class="sub">' + list.length + ' 个</span></div>'
        + '<div class="tool-grid">' + list.map((t) => ''
          + '<div class="tool-card' + (t.ready ? '' : ' dim') + '">'
          + '<div class="tc-h"><span class="tc-ico" data-icon="' + esc(t.category) + '">' + ic(t.category, 19) + '</span>'
          + '<b title="' + esc(t.id) + '">' + esc(t.title) + '</b></div>'
          + '<div class="tc-d" title="' + esc(t.desc) + '">' + esc(t.desc) + '</div>'
          + (t.missing && t.missing.length
            ? '<div class="tc-warn">缺依赖：' + t.missing.map(esc).join('、') + '</div>'
            : (t.needs && t.needs.length
              ? '<div class="tc-dep">' + t.needs.map((n) => '<span class="badge">'
                + esc(n) + '</span>').join(' ') + '</div>' : ''))
          + '<div class="tc-f">'
          + (t.ready ? '<button type="button" class="mk-example" data-demo="' + esc(t.id) + '" title="载入本地数据和参数，确认后运行">'
            + ic('data', 14) + ' 打开示例</button>' : '<span class="mk-domain">缺少依赖</span>')
          + '<button class="lnk-go" data-open="' + esc(t.id) + '"'
          + (t.ready ? '' : ' disabled') + '>配置运行 ' + ic('arrowRight', 15) + '</button></div>'
          + '</div>').join('') + '</div></div>';
    }).join('');
    const out = sec === 'analysis' ? anSection(kw)
      : sec === 'online' ? swSection(kw) : html;
    const host = $('#tool-list');
    if (!host) return;
    host.innerHTML = out || '<div class="empty">没有匹配的工具或软件</div>';
  };

  const findTool = (id) => {
    const cats = (state.catalog && state.catalog.categories) || [];
    for (const c of cats) {
      const t = c.tools.find((x) => x.id === id);
      if (t) return t;
    }
    return null;
  };

  const openTool = (id, withExample) => {
    const t = findTool(id);
    if (!t) return;
    const host = $('#tool-run');
    clearTimeout(state.timer);
    host.innerHTML = ''
      + '<div class="card" id="tool-panel"><div class="row spread">'
      + '  <div><h2 style="margin:0">' + esc(t.title) + '</h2>'
      + '  <div class="sub">' + esc(t.desc) + '</div></div>'
      + '  <div class="row"><button class="btn sm" id="tool-demo">载入本地示例</button>'
      + '  <button class="btn ghost sm" id="tool-close">收起</button></div></div>'
      + '<div class="grid2" style="margin-top:12px" id="tool-fields"></div>'
      + '<div class="row" style="margin-top:12px;gap:8px">'
      + '  <button class="btn" id="tool-start">开始运行</button>'
      + '  <span class="sub" id="tool-status"></span></div>'
      + '<div id="tool-result"></div></div>';

    const fields = (t.params || []).map((p) => {
      const idf = 'tp-' + p.key;
      let input = '';
      if (p.type === 'bool') {
        input = '<label class="chk"><input type="checkbox" id="' + idf + '"'
          + (p.default ? ' checked' : '') + '> ' + esc(p.label) + '</label>';
      } else if (p.type === 'select') {
        input = '<select id="' + idf + '">' + (p.choices || []).map((c) =>
          '<option value="' + esc(c) + '"' + (c === p.default ? ' selected' : '') + '>'
          + esc(c) + '</option>').join('') + '</select>';
      } else if (p.type === 'int' || p.type === 'float') {
        input = '<input id="' + idf + '" type="number" step="' + (p.type === 'int' ? '1' : 'any')
          + '" value="' + (p.default == null ? '' : p.default) + '">';
      } else {
        // 带 type：CSS 里 [type=text] 与默认宽度都依赖它，漏了会变成浏览器默认宽度的窄框
        input = '<input id="' + idf + '" type="text" value="' + (p.default == null ? '' : esc(p.default))
          + '" placeholder="' + (p.required ? '必填' : '可空') + '">';
      }
      const simple = p.type === 'bool' ? input
        : '<label class="fl">' + esc(p.label) + (p.required ? ' <b>*</b>' : '')
          + '</label>' + input;
      return '<div class="field' + (p.type === 'bool' ? ' one' : '') + '">' + simple
        + (p.help ? '<div class="hint">' + esc(p.help) + '</div>' : '') + '</div>';
    }).join('');
    $('#tool-fields').innerHTML = fields;

    const panel = $('#tool-panel');
    panel.scrollIntoView?.({ block: 'start' });
    const demo = $('#tool-demo');
    demo.onclick = async () => {
      const start = $('#tool-start', panel);
      start.disabled = demo.disabled = true;
      $('#tool-status', panel).textContent = '正在加载本地示例…';
      try {
        const { params } = await api('/api/tools/examples/' + encodeURIComponent(id));
        if (!panel.isConnected) return;
        for (const p of t.params) {
          const el = $('#tp-' + p.key, panel);
          const v = params[p.key] ?? p.default ?? '';
          if (p.type === 'bool') el.checked = !!v;
          else el.value = Array.isArray(v) ? v.join(',') : v;
        }
        $('#tool-status').textContent = '已载入本地示例，可调整参数后运行';
        $('#tool-result').innerHTML = '';
      } catch (e) {
        if (panel.isConnected) $('#tool-status', panel).textContent = '加载失败：' + e.message;
      } finally { start.disabled = demo.disabled = false; }
    };
    $('#tool-close').onclick = () => {
      clearTimeout(state.timer);
      host.innerHTML = '';
      const trigger = withExample ? 'data-demo' : 'data-open';
      view.querySelector('[' + trigger + '="' + id + '"]')?.focus();
    };
    $('#tool-start').onclick = async () => {
      const params = {};
      (t.params || []).forEach((p) => {
        const el = $('#tp-' + p.key);
        if (!el) return;
        let v = p.type === 'bool' ? el.checked : el.value;
        if (p.type !== 'bool' && (v === '' || v == null)) return;
        if (p.type === 'int') v = parseInt(v, 10);
        if (p.type === 'float') v = parseFloat(v);
        if (p.type === 'list') v = v.split(/[,，]/).map((x) => x.trim()).filter(Boolean);
        params[p.key] = v;
      });
      const missing = (t.params || []).filter((p) => p.required && !(p.key in params));
      if (missing.length) { toast('还缺：' + missing.map((p) => p.label).join('、'), true); return; }
      $('#tool-start').disabled = demo.disabled = true;
      $('#tool-status').textContent = '已提交，正在运行…';
      $('#tool-result').innerHTML = '';
      try {
        const d = await api('/api/tools/run', { method: 'POST', body: JSON.stringify({ tool: t.id, params }) });
        if (panel.isConnected) pollTool(d.job.id, panel);
      } catch (e) {
        if (!panel.isConnected) return;
        toast(e.message, true);
        $('#tool-status').textContent = '提交失败';
        $('#tool-start').disabled = demo.disabled = false;
      }
    };
    if (withExample) demo.click();
  };

  const pollTool = (jid, panel) => {
    const tick = async () => {
      if (!panel.isConnected) return;
      try {
        const { job } = await api('/api/tools/jobs/' + encodeURIComponent(jid));
        if (!panel.isConnected) return;
        if (job.status === 'running') {
          $('#tool-status').textContent = '运行中… ' + job.elapsed + 's';
          state.timer = setTimeout(tick, 1000);
          return;
        }
        $('#tool-status').textContent = ({ done: '已完成', skip: '缺依赖', fail: '失败' }[job.status] || job.status)
          + ' · ' + job.elapsed + 's';
        paintToolResult(job);
      } catch (e) {
        if (!panel.isConnected) return;
        $('#tool-status').textContent = '查询失败：' + e.message;
      }
      $('#tool-start').disabled = $('#tool-demo').disabled = false;
    };
    tick();
  };

  const paintToolResult = (j) => {
    const box = $('#tool-result');
    const m = j.metrics || {};
    const kv = Object.keys(m).slice(0, 12).map((k) =>
      '<div class="metric"><span>' + esc(k) + '</span><b>' + esc(String(m[k])) + '</b></div>').join('');
    let html = '<div class="card" style="margin-top:12px">';
    if (kv) html += '<div class="metrics">' + kv + '</div>';
    if (j.error) html += '<div class="err" style="margin-top:10px">' + esc(j.error) + '</div>';
    if ((j.warnings || []).length) {
      html += '<div class="warn" style="margin-top:8px">' + j.warnings.map(esc).join('<br>') + '</div>';
    }
    Object.keys(j.tables || {}).forEach((name) => {
      const t = j.tables[name];
      html += '<div class="tbl-h">' + esc(name) + ' <span class="sub">' + t.rows + ' 行</span></div>';
      html += '<div class="tbl-wrap"><table class="grid sm"><thead><tr>'
        + (t.columns || []).slice(0, 10).map((c) => '<th>' + esc(c) + '</th>').join('')
        + '</tr></thead><tbody>'
        + (t.preview || []).slice(0, 10).map((r) => '<tr>'
          + (t.columns || []).slice(0, 10).map((c) => '<td>' + esc(String(r[c] ?? '')) + '</td>').join('')
          + '</tr>').join('') + '</tbody></table></div>';
    });
    const output = j.params?.output_dir;
    if (output && j.status === 'done') {
      html += '<div class="mk-output"><span>输出目录</span><code>' + esc(output) + '</code>'
        + '<button type="button" class="btn sm ghost" data-copy-path>复制路径</button></div>';
    }
    if (j.figures?.length) {
      html += '<details class="lab-more"><summary>生成图件 · ' + j.figures.length + '</summary>'
        + j.figures.map((f) => '<div>' + esc(f) + '</div>').join('') + '</details>';
    }
    box.innerHTML = html + '</div>';
    const copy = box.querySelector('[data-copy-path]');
    if (copy) copy.onclick = async () => {
      try { await navigator.clipboard.writeText(output); copy.textContent = '已复制'; }
      catch (e) { toast('请选中输出目录手动复制', true); }
    };
  };

  // 分类页签只在批处理分区存在，其余分区没有这个节点
  if ($('#tool-tabs')) $('#tool-tabs').addEventListener('click', (e) => {
    const b = e.target.closest('button[data-c]');
    if (!b) return;
    state.cat = b.dataset.c;
    paintTabs(); paintList();
  });
  $('#tool-search').addEventListener('input', (e) => { state.kw = e.target.value; paintList(); });
  $('#tool-list').addEventListener('click', (e) => {
    const b = e.target.closest('button[data-open], button[data-demo]');
    if (b) openTool(b.dataset.open || b.dataset.demo, b.hasAttribute('data-demo'));
  });

  const reload = () => fetchToolsCatalog().then((d) => {
    if (!view.isConnected) return;
    state.catalog = d;
    paintTabs(); paintList();
  }).catch((e) => {
    const host = $('#tool-list');
    if (!host) return;                 // 页面已切走，错误就不必画了
    host.innerHTML = '<div class="empty">工具清单载入失败：' + esc(e.message) + '</div>';
  });

  /* ---------------- 自定义添加外链 ---------------- */
  // 三种图标模式对应平台「自定义添加」弹窗：在线取 favicon / 纯色块 + 1-2 字 / 本地上传。
  // 存到服务端 var/tools_links.json，和内置目录一起出现在卡片里。
  const COLORS = ['#F5A623', '#5BC236', '#2FD3B0', '#2F80ED', '#5B3DF5', '#8B2FD3',
    '#D32F9A', '#E5484D', '#F2708A', '#A0785A', '#6B4F3A', '#9AA3AF',
    '#4B5563', '#1F2937', '#111827', '#FF3B30'];

  const hostOf = (u) => (u || '').replace(/^https?:\/\//i, '').split('/')[0].toLowerCase();
  const hashColor = (sIn) => {
    let h = 0;
    for (let i = 0; i < (sIn || '').length; i += 1) h = (h * 31 + sIn.charCodeAt(i)) % 997;
    return COLORS[h % COLORS.length];
  };

  const mountLinkModal = () => {
    if ($('#link-modal')) return;
    const swatches = COLORS.map((c, i) =>
      '<button class="lnk-sw' + (i === 0 ? ' on' : '') + '" data-c="' + c
      + '" style="background:' + c + '"></button>').join('');
    const html = ''
      + '<div class="modal" id="link-modal"><div class="box lnk-box">'
      + '<div class="bar"><b id="lnk-title">自定义添加</b>'
      + '<button class="btn sm" id="lnk-ok">完成</button></div>'
      + '<div class="lnk-lb">链接</div>'
      + '<input class="lnk-in" id="lnk-url" placeholder="https://example.com" autocomplete="off">'
      + '<div class="lnk-lb">名称</div>'
      + '<input class="lnk-in" id="lnk-name" placeholder="站点名称" autocomplete="off">'
      + '<div class="lnk-lb">用途（可选）</div>'
      + '<input class="lnk-in" id="lnk-use" placeholder="一句话说明，出现在卡片描述里" autocomplete="off">'
      + '<div class="lnk-tabs">'
      + '<button data-m="auto" class="on">在线图标</button>'
      + '<button data-m="color">纯色图标</button>'
      + '<button data-m="image">本地上传</button></div>'
      + '<div class="lnk-panel" id="p-auto"><div class="lnk-prev"><img id="lnk-fav" alt=""></div>'
      + '<div class="lnk-tip">按网址自动获取 favicon，部分站点取不到时会退回纯色块</div></div>'
      + '<div class="lnk-panel hid" id="p-color"><div class="lnk-sws">' + swatches + '</div>'
      + '<input class="lnk-in sm" id="lnk-text" maxlength="2" placeholder="图标文字，建议 1-2 个字符">'
      + '<div class="lnk-tip">纯色块用 1-2 个字做标识，字体在卡片里会自动缩放</div></div>'
      + '<div class="lnk-panel hid" id="p-image"><label class="lnk-up">'
      + '<input type="file" id="lnk-file" accept="image/png,image/jpeg,image/svg+xml" hidden>'
      + '<span id="lnk-up-txt">＋ 上传本地图标</span></label>'
      + '<div class="lnk-prev"><img id="lnk-thumb" alt=""></div>'
      + '<div class="lnk-tip">PNG / JPG / SVG，建议正方形，200KB 以内</div></div>'
      + '<div class="lnk-foot"><button class="btn ghost" id="lnk-cancel">取消</button></div>'
      + '</div></div>';
    document.body.insertAdjacentHTML('beforeend', html);

    const st = { mode: 'auto', color: COLORS[0], text: '', img: '', editing: null };
    const setMode = (m) => {
      st.mode = m;
      ['auto', 'color', 'image'].forEach((k) => {
        $('#p-' + k).classList.toggle('hid', k !== m);
        const b = $('#link-modal .lnk-tabs button[data-m="' + k + '"]');
        if (b) b.classList.toggle('on', k === m);
      });
    };
    const refreshFav = () => {
      const h = hostOf($('#lnk-url').value);
      const im = $('#lnk-fav');
      if (!h) { im.removeAttribute('src'); return; }
      im.onerror = () => { im.removeAttribute('src'); };
      im.src = 'https://' + h + '/favicon.ico';
    };

    $('#lnk-url').addEventListener('blur', () => {
      const u = $('#lnk-url').value.trim();
      if (u && !$('#lnk-name').value.trim()) {
        const h = hostOf(u);
        $('#lnk-name').value = h.replace(/^www\./, '');
        if (!$('#lnk-text').value) $('#lnk-text').value = $('#lnk-name').value.slice(0, 1);
      }
      refreshFav();
    });
    $('#lnk-name').addEventListener('input', () => {
      if (!$('#lnk-text').value) $('#lnk-text').value = $('#lnk-name').value.slice(0, 1);
    });
    $('#link-modal').addEventListener('click', (e) => {
      const t = e.target.closest('button[data-m]');
      if (t) { setMode(t.dataset.m); return; }
      const sw = e.target.closest('.lnk-sw');
      if (sw) {
        st.color = sw.dataset.c;
        $('#link-modal').querySelectorAll('.lnk-sw').forEach((b) => b.classList.remove('on'));
        sw.classList.add('on');
      }
    });
    $('#lnk-file').addEventListener('change', (e) => {
      const f = e.target.files && e.target.files[0];
      if (!f) return;
      if (f.size > 200 * 1024) { toast('图标超过 200KB，请先压缩', true); return; }
      const r = new FileReader();
      r.onload = () => { st.img = String(r.result); $('#lnk-thumb').src = st.img; };
      r.readAsDataURL(f);
    });
    $('#lnk-cancel').onclick = () => { $('#link-modal').classList.remove('show'); };
    $('#link-modal').addEventListener('click', (e) => {
      if (e.target.id === 'link-modal') $('#link-modal').classList.remove('show');
    });
    $('#lnk-ok').onclick = async () => {
      const url = $('#lnk-url').value.trim();
      const name = $('#lnk-name').value.trim();
      const use = $('#lnk-use').value.trim();
      if (!/^https?:\/\//i.test(url)) { toast('链接要以 http:// 或 https:// 开头', true); return; }
      if (!name) { toast('请填写名称', true); return; }
      const icon = st.mode === 'image' && st.img
        ? { mode: 'image', img: st.img }
        : st.mode === 'color'
          ? { mode: 'color', color: st.color, text: $('#lnk-text').value.trim() || name.slice(0, 1) }
          : { mode: 'auto', color: hashColor(name), text: ($('#lnk-text').value.trim() || name.slice(0, 1)) };
      const btn = $('#lnk-ok');
      btn.disabled = true;
      const editing = st.editing;
      try {
        if (editing) {
          await api('/api/tools/links/' + encodeURIComponent(editing),
            { method: 'PUT', body: JSON.stringify({ name, url, use, icon }) });
        } else {
          await api('/api/tools/links', { method: 'POST', body: JSON.stringify({ name, url, use, icon }) });
        }
        $('#link-modal').classList.remove('show');
        st.editing = null;
        toast(editing ? '已保存：' + name : '已添加：' + name);
        await reload();
        if (!editing) document.querySelector('.tool-card')?.scrollIntoView({ block: 'nearest' });
      } catch (err) {
        toast(err.message, true);
      } finally {
        btn.disabled = false;
      }
    };
    $('#link-modal').__open = (link) => {
      st.editing = link ? link.id : null;
      st.img = '';
      $('#lnk-url').value = link ? (link.official || '') : '';
      $('#lnk-name').value = link ? (link.name || '') : '';
      $('#lnk-use').value = link ? (link.use || '') : '';
      $('#lnk-fav').removeAttribute('src');
      $('#lnk-thumb').removeAttribute('src');
      $('#lnk-title').textContent = link ? '编辑外链' : '自定义添加';
      $('#lnk-ok').textContent = link ? '保存' : '完成';

      const g = (link && link.icon) || {};
      st.color = g.color || COLORS[0];
      $('#lnk-text').value = g.text || (link ? (link.name || '').slice(0, 1) : '');
      // 图标模式回显：本地图优先，其次按有无 favicon 判断
      if (g.mode === 'image' && g.img) {
        st.img = g.img;
        $('#lnk-thumb').src = g.img;
        setMode('image');
      } else if (g.mode === 'color') {
        setMode('color');
      } else {
        setMode('auto');
        if (link) refreshFav();
      }
      $('#link-modal').querySelectorAll('.lnk-sw').forEach((b) => {
        b.classList.toggle('on', b.dataset.c === st.color);
      });
      $('#link-modal').classList.add('show');
      setTimeout(() => $('#lnk-url').focus(), 30);
    };
  };

  mountLinkModal();
  // 页面每次进入都会重建头部按钮，所以事件绑在外层，指向同一个弹窗
  // 「添加外链」只在在线平台分区有
  if ($('#link-add')) $('#link-add').onclick = () => $('#link-modal').__open();
  $('#tool-list').addEventListener('click', (e) => {
    const an = e.target.closest('[data-an]');
    if (!an) return;
    const ep = (state.catalog && state.catalog.analysis_endpoint) || '';
    const t = ((state.catalog && state.catalog.analyses) || []).find((x) => x.id === an.dataset.an);
    if (!ep) {
      toast('「' + (t ? t.name : '该工具') + '」需要云端分析服务；'
        + '配好 KUNAI_ANALYSIS_ENDPOINT 后此处即可直接发起', true);
      return;
    }
    window.open(ep + '?tool=' + encodeURIComponent(an.dataset.an), '_blank', 'noopener');
  });

  $('#tool-list').addEventListener('click', (e) => {
    const ed = e.target.closest('button[data-edit]');
    if (!ed) return;
    const link = ((state.catalog && state.catalog.software) || [])
      .find((x) => x.id === ed.dataset.edit);
    if (link) $('#link-modal').__open(link);
  });

  $('#tool-list').addEventListener('click', async (e) => {
    const d = e.target.closest('button[data-del]');
    if (!d) return;
    if (!confirm('删除这条外链？')) return;
    try {
      await api('/api/tools/links/' + encodeURIComponent(d.dataset.del), { method: 'DELETE' });
      toast('已删除');
      await reload();
    } catch (err) { toast(err.message, true); }
  });

  reload();
  if (sec === 'analysis') {
    const jump = $('#go-cap');
    const wall = $('#cap-wall');
    jump.onclick = () => wall.scrollIntoView({ block: 'start' });
    if (App.catalog || typeof ensureCatalog !== 'function') {
      paintCapWall();
    } else {
      jump.disabled = true;
      ensureCatalog().then(() => {
        if (!wall.isConnected) return;
        paintCapWall();
        jump.disabled = false;
      }).catch((e) => {
        wall.innerHTML = '<div class="empty">科研能力加载失败：' + esc(e.message) + '</div>';
      });
    }
  }
};

/* ============================ 研究方案 ============================ */
/* 研究方案模板：全部面向 SCI 论文产出，拆成「阶段 + 关键参数 + 该用哪件工具 + 目标文章/主图/报告规范」。
 * 模板只搭骨架，不给默认参数值 —— 参数在各自的方案里按数据改，避免「看着能跑、一跑全是默认值」。
 * 每个模板建方案时会把「方案说明.md」一起写进方案目录，阶段清单不会只活在这个页面上。 */
/* 分类按「研究类型」而不是按数据来源：
 * 旧分类里预测模型挂在「多组学与 AI」、TCMSP 挂在「口腔与中药转化」，按名字找不到。
 * 按数据类型选方法的入口在同页「按数据推荐方法」页签（原 #/planner）。 */
const PROJECT_CATS = [
  { key: 'all', cn: '全部' },
  { key: 'pred', cn: '预测与诊断模型' },
  { key: 'imaging', cn: '医学影像与组学' },
  { key: 'causal', cn: '因果推断' },
  { key: 'omics', cn: '组学与网络分析' },
  { key: 'eval', cn: 'AI 评估与治理' },
  { key: 'tcm', cn: '中医药' },
  { key: 'biomech', cn: '生物力学与仿真' },
];

const PROJECT_TPL = [
  {
    id: 'omics_cluster', cat: 'omics', title: '多组学整合分型',
    desc: '两路以上组学、同一批样本、想先看有没有稳定亚型 —— 不预设标签，用融合网络分型再回头找临床差异。',
    steps: ['数据整备（样本 ID 对齐）', '质控与标准化', 'SNF 融合 + NMF 对照', '聚类与稳定性', '与临床表型关联'],
    params: ['组学数 ≥ 2', '簇数 2–5', 'K 近邻 15–30', '重抽样 ARI ≥ 0.75'],
    tools: [{ t: '多组学智能融合', h: '#/omics' }],
    deliverable: '分型结果表 + 谱嵌入图 + 与临床变量的关联分析',
    source: '《智驭医学未来》第 13 章',
  },
  {
    id: 'omics_fusion', cat: 'omics', title: '多组学融合预测',
    desc: '已有二分类结局（缓解/进展、敏感/耐药），要比「早期拼接 / 中期降维 / 晚期投票」哪条更稳，并评估缺组学时的退化。',
    steps: ['队列与标签定义', '训练/验证切分', '三条融合路线交叉验证', '缺失组学稳健性', '外部中心验证', '报告与图'],
    params: ['事件数 ≥ 10×变量', '分层 5 折', '每路降维 8–20', 'L2 正则 0.1–10'],
    tools: [{ t: '多组学智能融合', h: '#/omics' }, { t: '临床统计', h: '#/stats' }],
    deliverable: '三条路线 AUC 对比 + 缺组学退化表 + 校准曲线',
    source: '《智驭医学未来》第 29—32 章',
  },
  {
    id: 'virtual_cell', cat: 'omics', title: '虚拟细胞：扰动响应预测',
    desc: '给一个没做过的扰动（基因敲除 / 药物），先预测细胞状态会怎么变，再用少量湿实验验证 —— 挑靶点、排实验顺序，而不是替代实验。',
    steps: [
      '数据整备：单细胞图谱 + 扰动谱，统一基因命名与细胞类型标注',
      '状态编码：单细胞基础模型（scGPT / Geneformer / scFoundation 类）取嵌入',
      '扰动预测：生成式或双分支模型（PRnet / XPert / CellFlow 思路），并留线性基线',
      '基准评测：按扰动划分训练/测试，算差异表达相关性与扰动判别',
      '候选筛选：挑效应量最大且表达可测的靶点',
      '湿实验验证：qPCR / WB / 流式，回填预测-实测对照',
    ],
    params: ['按扰动（而非按细胞）划分', '细胞类型分层', 'DE Spearman / ΔPearson', '批次校正（Harmony/scVI）', 'top-k 命中率'],
    tools: [{ t: '单细胞分析', h: '#/scrna' }, { t: '多组学智能融合', h: '#/omics' }, { t: 'GO+KEGG 富集', h: '#/enrich' }],
    deliverable: '扰动效应排序表 + 预测-实测一致性 + 验证实验清单',
    source: '《虚拟细胞全景解读》第 3—8 章',
  },
  {
    id: 'ai_clinical', cat: 'pred', title: 'AI 辅助临床科研闭环',
    desc: '从一个临床问题到一篇能投的稿：数据清洗 → 建模 → 统计与图 → 写作。LLM 只做语言与代码辅助，不参与造数、不替代统计判断。',
    steps: [
      '问题与数据：回顾性队列，先做去标识与 IRB 备案',
      '数据整备：Python 清洗、缺失处理、变量字典',
      '建模：表格/影像模型，固定随机种子与切分',
      '验证：内部交叉验证 + 外部或时间验证',
      '统计与图：效应量、置信区间、校准与决策曲线',
      '写作与投稿：LLM 辅助结构与语言，人工核对每条结论与文献',
    ],
    params: ['EPV ≥ 10', '缺失 < 20% 或做多重插补', '交叉验证 5–10 折', '报告 TRIPOD+AI', 'LLM 输出逐条人工核对'],
    tools: [{ t: '临床统计', h: '#/stats' }, { t: '数据作图', h: '#/figures' },
      { t: '插图排版', h: '#/figlab' }, { t: '论文复现', h: '#/papers' }],
    deliverable: '可复现分析脚本 + 图表 + 稿件与投稿材料',
    source: '《医学人工智能与 ChatGPT 临床科研应用》第 3—16 章',
  },
  {
    id: 'imaging_dx', cat: 'imaging', title: '医学影像智能诊断（分类 / 检测 / 分割）',
    desc: '从 DICOM 到能投稿的诊断模型：预处理与标注最吃时间，划分一旦按切片做就会数据泄漏 —— 这套流程把坑标在前面。',
    steps: [
      '影像收集与去标识（DICOM 头、面部重建风险）',
      '预处理：重采样到各向同性、窗宽窗位、强度归一化',
      '标注：分割用半自动预标注 + 双人复核，分歧由第三人裁定',
      '建模：分类 ResNet/ViT；检测 YOLO/Faster R-CNN；分割 nnU-Net 或 MedSAM 微调',
      '训练：按患者划分训练/验证/测试，Dice+CE 组合损失',
      '评估：AUC / 敏感度 / 特异度（分类）、Dice（分割）、mAP（检测）',
      '可解释性：Grad-CAM 或注意力图，逐例复核失败样本',
      '外部验证与报告：CLAIM / STARD 清单逐条对照',
    ],
    params: ['层厚重采样至 ≤1 mm 各向同性', '按患者（不是按切片）划分', '分割 Dice ≥ 0.85 才算可交付',
      'AUC 报 95% CI', '外部中心 ≥ 1 家', 'CLAIM 清单 40 项', '增强只用训练集统计量'],
    tools: [{ t: '影像批处理', h: '#/market?sec=batch' }, { t: '临床统计', h: '#/stats' },
      { t: '数据作图', h: '#/figures' }],
    deliverable: '数据划分表 + 模型卡（含 Dice/AUC 与 CI）+ 失败案例分析 + 可复现脚本',
    source: '《医学图像智能分析与 AI 智能问诊》第 3—8 章',
  },
  {
    id: 'llm_clinic', cat: 'eval', title: '医疗大模型问诊的临床评估研究',
    desc: '不写“我们搭了一个平台”，而是回答它在真实病例上到底准不准、安不安全：用前瞻或回顾队列，把准确性、完整性、幻觉率、转人工率做成可比较的终点。',
    steps: [
      '研究设计：前瞻或回顾队列，明确纳入病例与金标准',
      '干预定义：知识库版本、模型版本、提示模板、检索参数全部冻结',
      '对照：常规医生组 / 模型辅助组，或模型 vs 医生独立判读',
      '主要终点：诊断准确率；次要终点：完整性、幻觉率、转人工率、耗时',
      '评估集：至少 200 条真实病例，双人盲评，分歧第三人裁定',
      '安全分析：红旗症状漏检、错误建议分级、严重不良事件',
      '报告：研究流程图 + 混淆矩阵 + 一致性 + 失败案例',
    ],
    params: ['病例 ≥ 200、阳性 ≥ 50', '双人盲评 + 第三人裁定', '模型与知识库版本冻结',
      '主要终点预先注册', '幻觉逐条回原文核对', '报告 95%CI 与一致性 Kappa', '不替代诊断的边界写进方案'],
    tools: [{ t: '科研工作台', h: '#/assistant' }, { t: '本地病案库', h: '#/cases' },
      { t: '医案数据挖掘', h: '#/consilia' }],
    deliverable: '评估研究论文：流程图 + 准确率/幻觉率/转人工率表 + 失败案例 + 版本冻结说明',
    source: '《医学图像智能分析与 AI 智能问诊》第 9—12 章',
  },
  {
    id: 'causal_ate', cat: 'causal', title: '观察性数据的因果效应估计（目标试验模拟）',
    desc: '不是「把变量都塞进回归」：先把因果问题写成可模拟的目标试验，再谈用哪个估计量。审稿人问的「凭什么说因果」都在这套流程里。',
    steps: [
      '把问题写成目标试验：人群、处理策略、时间零点、结局、随访窗、estimand（ATE/ATT）',
      '画 DAG，列出混杂 / 中介 / 碰撞变量（中介别当混杂调，碰撞别调）',
      '纳入排除与时间零点对齐，避开不死时间偏倚与现患用户偏倚',
      '倾向得分建模，检查共同支撑（正性）与加权后平衡',
      '主分析 IPW 或 AIPW，其余估计量做敏感性分析',
      '敏感性：E-value、负对照结局、换模型设定、换估计量',
      '亚组与剂量-反应（别在整张表上刷 P 值）',
      '按 STROBE + 目标试验框架报告',
    ],
    params: ['加权后所有 |SMD| < 0.1', '正性：无大量贴边 PS', '至少两种估计量方向一致',
      'E-value 必须报告', '负对照结局效应应接近 0', '时间零点与 grace period 明确'],
    tools: [{ t: '因果效应估计', h: '#/causal' }, { t: '临床统计', h: '#/stats' }],
    deliverable: 'DAG 与变量清单 + 平衡表 + 多估计量对照表 + E-value + STROBE 核对表',
    source: '《因果推断与机器学习》第 4—7、11、17 章',
  },
  {
    id: 'quasiexp', cat: 'causal', title: '准实验设计（双重差分 / 断点回归）',
    desc: '有政策、指南更新或明确阈值可以利用时，设计本身比加协变量更硬：平行趋势和断点连续性检验做不做，决定结论能不能站住。',
    steps: [
      '确认外生冲击：政策实施、指南改版、评分阈值、地理边界',
      'DiD：定义处理组/对照组与前后期，先做平行趋势检验',
      'RDD：确定驱动变量与断点，选带宽与多项式阶（别用高阶多项式硬拟合）',
      '主分析：双向固定效应 DiD，或局部线性 RDD',
      '稳健性：安慰剂检验、带宽敏感性、密度检验（McCrary）、换聚类层级',
      '异质性与机制：谁受益更多，通过什么路径',
      '报告：识别假设、检验结果、稳健性一并给出',
    ],
    params: ['平行趋势事前趋势不显著', 'DiD 聚类稳健标准误（按个体或机构）', 'RDD 带宽用 IK/CCT 选择',
      '断点密度检验 p > 0.05', '安慰剂断点效应应接近 0', '样本量足够支撑带宽内估计'],
    tools: [{ t: '临床统计', h: '#/stats' }, { t: '因果效应估计', h: '#/causal' }],
    deliverable: '识别策略说明 + 平行趋势/断点图 + 稳健性表 + 政策含义',
    source: '《因果推断与机器学习》第 2、17 章',
  },
  {
    id: 'rad_mech_dx', cat: 'imaging', title: '影像组学 + 机制解释（疗效预测）',
    desc: '不止报一个 AUC：先把影像表型做稳，再用基因表达把「为什么这个特征能预测」讲清楚 —— 这正是审稿人现在最挑的一环。',
    steps: [
      '队列与终点：pCR / 缓解 / 生存，明确时间零点与评估时点',
      '影像标准化：层厚与扫描参数记录、重采样、ROI 勾画（双人 + ICC 一致性）',
      '特征提取与降维：ICC 筛选 → 去冗余 → 稳定性选择（LASSO / 随机生存森林）',
      '建模与验证：训练/内部验证/外部中心，报 AUC 与校准、决策曲线',
      '机制桥接：影像特征 × 基因表达关联 + 机制轴评分（本平台工具）',
      '机制验证：免疫浸润、通路富集、必要时空间转录组或 IHC',
      '报告：CLAIM + 影像组学质量评分 RQS',
    ],
    params: ['勾画 ICC ≥ 0.75', '特征数/样本数 < 1:10', '外部验证 ≥ 1 家', 'AUC 报 95% CI 与校准',
      '机制关联需 FDR 校正', '按 CLAIM 40 项逐条核对'],
    tools: [{ t: '影像-机制关联', h: '#/rad-mech' }, { t: '影像批处理', h: '#/market?sec=batch' },
      { t: '单细胞分析', h: '#/scrna' }],
    deliverable: '特征稳定性报告 + 模型与校准曲线 + 影像-机制关联图 + CLAIM 核对表',
    source: '《影像组学+生物机制深度研究指南》第一、二、四篇',
  },
  {
    id: 'rad_mech_validate', cat: 'imaging', title: '影像-分子机制验证专题',
    desc: '手上已经有一个「显著的影像特征」，要回答它到底代表什么生物学过程 —— 关联、通路、免疫微环境三条证据链怎么搭。',
    steps: [
      '确定待解释的影像特征（来自已有模型或文献）',
      '配对数据：同批病人的影像特征 + 转录组（或 IHC / 数字病理）',
      '关联扫描：Spearman + BH-FDR，控制肿瘤纯度与扫描参数',
      '机制轴：增殖 / EMT / 缺氧 / 干扰素 / 免疫抑制等通路的评分与相关',
      '独立验证：另一中心或公开队列（TCGA / GEO）复现同一关联',
      '证据分级：相关 → 通路一致 → 干预或空间证据，逐级写清',
    ],
    params: ['样本 ≥ 40 才谈相关强度', '肿瘤纯度必须作为协变量', '至少一个独立队列复现',
      '多重检验 FDR < 0.05', '机制结论按证据金字塔分级表述'],
    tools: [{ t: '影像-机制关联', h: '#/rad-mech' }, { t: 'GO+KEGG 富集', h: '#/enrich' },
      { t: '多组学智能融合', h: '#/omics' }],
    deliverable: '关联表与热图 + 通路证据 + 独立队列复现结果 + 证据分级说明',
    source: '《影像组学+生物机制深度研究指南》第二篇第 5 章、第三篇',
  },
  {
    id: 'mr_design', cat: 'causal', title: '两样本孟德尔随机化（暴露 → 结局）',
    desc: '用遗传变异当工具变量做因果推断：选对暴露与结局、把工具变量筛干净、再用一组敏感性分析说明「不是多效性在作祟」。',
    steps: [
      '确定暴露与结局，查清两者 GWAS 的样本重叠（重叠过大时结论会被削弱）',
      '工具变量筛选：全基因组显著、LD clump、剔除弱工具（F<10）',
      'harmonise：统一效应等位基因方向，处理回文 SNP',
      '主分析 IVW，随后 Egger / 加权中位数 / 众数并排',
      '敏感性：Cochran Q、Egger 截距、留一法、离群点、Steiger 方向',
      '反向 MR（结局→暴露）与共定位，排除反向因果与 LD 混杂',
      '按 STROBE-MR 报告，把每次筛选的 SNP 数写清',
    ],
    params: ['P < 5×10⁻⁸', 'clump r² < 0.001 / 10,000 kb', '每个 SNP 的 F > 10', 'I² 高时以随机效应为准',
      '至少三种估计方向一致', '反向 MR 必须做', 'STROBE-MR 20 条'],
    tools: [{ t: '孟德尔随机化', h: '#/mr' }, { t: '因果效应估计', h: '#/causal' }],
    deliverable: '工具变量清单 + 五种估计森林图 + 敏感性表 + 反向 MR 结果 + STROBE-MR 核对表',
    source: '《孟德尔随机化研究及其在临床医学应用》第三、五、六章',
  },
  {
    id: 'pred_model', cat: 'pred', title: '临床预测模型构建与验证（TRIPOD+AI）',
    desc: '从变量筛选到校准曲线：模型能不能用，取决于「外部验证 + 校准 + 决策曲线」，而不是训练集上的那个 AUC。',
    steps: [
      '明确预测时点、目标人群与结局定义（避免用未来信息）',
      '样本量与事件数核算（EPV ≥ 10），缺失处理与多重插补',
      '变量筛选：先临床先验，再 LASSO / 随机森林，避免全自动挑变量',
      '建模与内部验证：分层交叉验证或 bootstrap 校正',
      '外部验证：至少一个独立中心或时间窗',
      '评价：AUC + 校准曲线 + 决策曲线（DCA），必要时 NRI/IDI',
      '可解释性与公平性：SHAP、亚组表现、报告 TRIPOD+AI',
    ],
    params: ['EPV ≥ 10', '缺失 < 20% 或做多重插补', '5–10 折分层交叉验证', '外部验证 ≥ 1 家',
      '必须报校准斜率与截距', 'TRIPOD+AI 27 条', '避免在测试集上做特征选择'],
    tools: [{ t: '临床统计', h: '#/stats' }, { t: '数据作图', h: '#/figures' },
      { t: '因果效应估计', h: '#/causal' }],
    deliverable: '变量与流程说明 + 模型卡（AUC/校准/DCA）+ 外部验证结果 + TRIPOD+AI 核对表',
    source: '《2026_AI 赋能临床科研：机器学习深度学习实战指南》中篇',
  },
  {
    id: 'tcmsp_pharm', cat: 'tcm', title: '中医药系统药理学（TCMSP 9.01 路线）',
    desc: '从成分到通路的标准链路，重点在「筛得干净、说得克制」：OB/DL 只是初筛，靶点与通路要按证据强度分级表述。',
    steps: [
      '确定复方/单味药，检索成分并去重（TCMSP + 文献补充）',
      'ADME 初筛：OB ≥ 30%、DL ≥ 0.18，记录被剔除的成分与原因',
      '成分-靶点映射，统一基因 Symbol（别名与物种问题）',
      '构建 PPI，按度值/介数筛核心靶点（别只看度值）',
      'GO / KEGG 富集，FDR 校正后挑通路',
      '分子对接验证关键成分-靶点结合，必要时 MM-PBSA 复核',
      '细胞或动物实验验证，结论按「预测-验证」分级写',
    ],
    params: ['OB ≥ 30% / DL ≥ 0.18', '靶点置信度 ≥ 0.7', 'PPI 度值阈值需说明依据',
      '富集 FDR < 0.05', '对接结合能 ≤ −7 kcal/mol 仅作参考', '必须至少一条实验验证'],
    tools: [{ t: 'ADME/t 分析', h: '#/admet' }, { t: '靶点计算分析', h: '#/target-calc' },
      { t: 'PPI 蛋白互作', h: '#/ppi' }, { t: 'GO + KEGG 富集', h: '#/enrich' },
      { t: '结合自由能解读', h: '#/md-bind' }],
    deliverable: '成分-靶点-通路表 + PPI 网络图 + 富集气泡图 + 对接与实验验证证据链',
    source: '《TCMSP 9.01 中医药系统药理学大模型技术白皮书》第四、八章',
  },
  {
    id: 'auto_research', cat: 'eval', title: 'AI Agent 辅助科研的可复现性对照研究',
    desc: '不是演示“AI 能跑流程”，而是把人工流程与 Agent 流程放在同一批数据上对照：时间、错误率、可复现性、人工卡点次数各自差多少，写成可发表的方法学论文。',
    steps: [
      '研究问题：Agent 辅助能否在不降低正确率的前提下缩短分析周期',
      '同一批数据准备两条流程：人工脚本流程 / Agent 编排流程',
      '预先定义终点：总耗时、返工次数、数字错误率、结果可复现率',
      '每个任务固定 prompt、代码版本、随机种子与运行环境',
      '两人独立复核输出，分歧由第三人裁定',
      '统计比较：配对设计，报效应量与 95%CI，不只报 P 值',
      '可复现性：换机器重跑，比较输出哈希与图表差异',
      '报告：流程图 + 对照表 + 失败案例 + 可重跑仓库',
    ],
    params: ['同一批数据、同一分析目标', '至少 10 个可独立评分任务', '配对比较，报 95%CI',
      '数字错误逐项回原始数据核对', '换机器重跑验证可复现', '不得无人值守投稿', '人工终审每个结论'],
    tools: [{ t: '科研工作台', h: '#/assistant' }, { t: '插图排版', h: '#/figlab' },
      { t: '运行记录', h: '#/jobs' }],
    deliverable: '方法学论文：对照流程图 + 时间/错误率/复现率表 + 失败案例 + 可重跑仓库',
    source: '《AI 驱动全自动科研》第一至八章；《Claude Code 医学科研自动化工作流》',
  },
  {
    id: 'llm_uncertainty', cat: 'eval', title: 'LLM 输出可靠性评估与转人工策略',
    desc: '把「模型说得很肯定」拆成三个可测的量：答案稳不稳（一致性）、概率准不准（校准）、'
      + '能不能给覆盖保证（共形）。转人工的阈值要有依据，不能拍脑袋。',
    steps: [
      '任务与金标准：明确「答对」的判定规则，双人标注并对分歧裁定',
      '多次采样：同一问题采样 N 次，记录全部答案（温度固定并写明）',
      '一致性：语义聚类后算自一致性与语义熵，先看稳不稳',
      '校准：在独立校准集上算 ECE / Brier，画可靠性曲线',
      '共形预测：分割共形给出 1−α 的预测集与平均集合大小',
      '阈值与转人工：自一致性、冲突 K、集合大小三者共同决定何时转人工',
      '前瞻验证：在真实工作流中记录转人工率、漏诊率与医生接受度',
    ],
    params: ['采样 N ≥ 10', '自一致性 ≥ 0.8 才取多数', 'ECE < 0.05', '共形覆盖 90%±3%',
      '冲突 K ≥ 0.8 必须拒绝自动决策', '红旗症状硬编码兜底', '转人工率与漏诊率同时报'],
    tools: [{ t: '不确定性与证据融合', h: '#/uncertainty' }, { t: '科研工作台', h: '#/assistant' },
      { t: '模型公平性体检', h: '#/fairness' }],
    deliverable: '采样与判定协议 + 一致性与校准表 + 共形覆盖率 + 转人工规则 + 前瞻验证结果',
    source: '《基于证据理论的大模型不确定性估计》第 2.5、5.1—5.3 节',
  },
  {
    id: 'evidence_fusion', cat: 'eval', title: '多源证据融合的诊断决策（DS 框架）',
    desc: '当一个病人有症状、影像、快检三路信息且互相矛盾时，与其投票，不如把每路的「确定程度」'
      + '写成 mass，融合后看冲突有多大 —— 冲突高本身就是一条结论：此刻不该自动判。',
    steps: [
      '定义辨识框架：互斥且穷尽的诊断类别（含「其他/未定」）',
      '确认证据源互相独立：同一模型多次采样、同一专家换说法都不算独立',
      '为每个来源赋 mass：单元素 + 必要的并集 + Θ（表示「不知道」）',
      '融合并检查冲突 K，逐步记录是哪两条在打架',
      '读 Bel / Pl / BetP：Bel 是下界，BetP 用于决策，两者之差是不确定度',
      '与金标准比较：融合后的判别与单源比较，看增益是否真实',
      '写清冲突处置规则：K 高时转人工、补检查，而不是硬判',
    ],
    params: ['类别互斥且穷尽', '每个来源 mass 之和为 1', 'K ≥ 0.8 拒绝自动决策',
      'BetP 前两名差 < 0.1 时补证据', '单源与融合要并列报告', '金标准由独立裁定'],
    tools: [{ t: '不确定性与证据融合', h: '#/uncertainty' }, { t: '临床统计', h: '#/stats' }],
    deliverable: '辨识框架与 mass 定义表 + 融合前后对比 + 冲突分布 + 处置规则',
    source: '《基于证据理论的大模型不确定性估计》第 4 章',
  },
  {
    id: 'prospective_validation', cat: 'pred', title: '前瞻性验证设计（含序贯监测）',
    desc: '回顾性 AUC 再漂亮，也要在前瞻队列里验一次。样本量、序贯边界与报告清单必须在开题时定死，'
      + '而不是边做边改 —— 改一次就是一次新的研究。',
    steps: [
      '验证目标：判别 / 校准 / 临床效用，三者指标不同，先说到底验哪一个',
      '样本量：按预期 AUC 与 95%CI 半宽算，或按事件数算（别只写「预计 300 例」）',
      '序贯监测：O\'Brien-Fleming 边界，中期分析几次、什么条件下提前终止',
      '入排与流程：按 PROBAST / TRIPOD 写清，避免信息偏倚与选择偏倚',
      '冻结模型：版本、阈值、预处理全部锁定并留档，验证期间不得再调',
      '分析与报告：AUC + 校准 + 决策曲线，按 TRIPOD+AI 与 CONSORT 逐条核对',
    ],
    params: ['预期 AUC 与 CI 半宽', '中期分析 1–5 次', '模型版本与阈值冻结',
      'PROBAST 偏倚评估', '只做设计，不执行试验', '提前终止规则写进方案'],
    tools: [{ t: '前瞻验证设计器', h: '#/gap/g13' }, { t: '样本量与把握度', h: '#/sample-size' },
      { t: '临床统计', h: '#/stats' }],
    deliverable: '样本量估算表 + 序贯边界 + 冻结模型说明 + TRIPOD/PROBAST 核对表',
    source: '《最新 AI 技术全景图谱》第 10 节；平台前瞻验证设计器（kunai_std/stats/rct_plan.py）',
  },
  {
    id: 'fairness_audit', cat: 'eval', title: '临床 AI 公平性审计',
    desc: '整体 AUC 0.90 的模型，可能在某一组只有 0.78 且漏诊三分之一。审计要做的不是「加一句亚组分析」，'
      + '而是把四个口径分别算出来，并事前说清以哪个为准。',
    steps: [
      '确定受保护属性与理由（性别、年龄、地区、支付方式…）并说明为什么与临床相关',
      '各组样本量与事件数核算，样本太小的组只能描述、不能下结论',
      '四个口径分别计算：均等机会（TPR）、均等赔率（TPR+FPR）、预测一致性（PPV）、人口学均等（阳性率）',
      '校准差异：各组 ECE 与校准斜率',
      'bootstrap 区间：差异是否稳定，还是小样本噪声',
      '事前声明以哪个口径为准（患病率不同时四者不可能同时满足）',
      '去偏方案与代价：重加权 / 分组阈值 / 重采样后整体性能怎么变，独立队列复核',
    ],
    params: ['每组 ≥ 50 例且阳性 ≥ 10', '|ΔTPR| ≥ 0.10 必须解释', '报告 bootstrap 95%CI',
      '写明 Kleinberg 不可能性', '去偏后需独立队列复核', '分组变量可能是代理变量'],
    tools: [{ t: '模型公平性体检', h: '#/fairness' }, { t: '临床统计', h: '#/stats' },
      { t: '数据作图', h: '#/figures' }],
    deliverable: '分组指标表 + 差距森林图 + 提示清单 + 去偏方案与代价评估',
    source: '《最新 AI 技术全景图谱》第 12 节；Nature Medicine 2025（PMID 40195448）',
  },
  {
    id: 'symptom_network', cat: 'omics', title: '症状网络与虚拟扰动（干预优先级）',
    desc: '不预设因果，先把症状之间「互相维持」的关系估成网络，再用反事实扰动排出先干预哪一个 ——'
      + '中心性高不等于动了有用，这两件事必须分开说。',
    steps: [
      '量表与条目：同一测量工具、同一计分方式，记录缺失处理',
      '网络估计：EBICglasso 或高斯图模型，正则化强度按 EBIC 选',
      '稳定性检验：bootstrap 边权与中心性稳定性（CS 系数）',
      '中心性：强度与介数，写清「结构重要」不等于「干预有效」',
      '虚拟扰动：敲除 / 敲降 / 剂量-反应 / 边阻断，看总负荷怎么变',
      '序贯优化：贪心排序给出干预顺序，每步重算',
      '与临床结局关联：负荷下降是否对应真实改善',
    ],
    params: ['样本 ≥ 300 才谈稳定网络', '症状 8–20 个', 'bootstrap ≥ 1000 次、CS 系数 > 0.25',
      '扰动单位 = 该节点自主激活 |τ|+1', '结论限定在模型内，不外推为临床效应'],
    tools: [{ t: '症状网络虚拟扰动', h: '#/net' }, { t: '临床统计', h: '#/stats' },
      { t: '数据作图', h: '#/figures' }],
    deliverable: '网络图 + 中心性表 + 扰动排序 + 序贯干预顺序 + 稳定性检验',
    source: '《症状网络虚拟扰动的方法学框架与应用前景》；《最新 AI 技术全景图谱》第 8 节',
  },
  {
    id: 'fea_bio', cat: 'biomech', title: '影像三维重建 + 有限元生物力学',
    desc: '从 CT/CBCT 到应力云图：骨与植入物的力学响应该怎么算、哪些参数必须交代清楚，才经得起审稿人问「网格无关性做了吗」。',
    steps: [
      'DICOM 导入：记录层厚、分辨率、扫描参数',
      'Mimics：阈值分割、区域生长、三维重建',
      'Geomagic：去噪、曲面拟合、网格修复',
      'SolidWorks：装配、坐标系、工况定义',
      'ANSYS：材料赋值（灰度赋材）、网格、接触、载荷与约束',
      '网格无关性与收敛检查',
      '结果解读：应力/位移分布与临床意义',
    ],
    params: ['层厚 ≤ 1 mm', '骨 E≈20,700 MPa / ν=0.3', '软骨 E=10.5 MPa / ν=0.45',
      '灰度赋材 ρ=−13.4+1017·GV', '四面体单元 ≥ 30 万自由度', '至少 3 套网格做无关性'],
    tools: [{ t: '影像批处理', h: '#/market?sec=batch' }],
    deliverable: '三维模型 + 网格质量报告 + 应力云图 + 参数表（可复现）',
    source: '《医学三维图像重建与有限元仿真分析》第 4—9 章；《生物力学及医学三维建模应用》',
  },
  {
    id: 'cfd_hemo', cat: 'biomech', title: '血流动力学 CFD / FSI 仿真',
    desc: '血管里的剪切力与涡流：从影像重建管腔、给对边界条件、跑到收敛，再到 WSS 低剪切区的临床解读。',
    steps: [
      '影像采集：CTA / MRA / 4D Flow，记录心动周期',
      '管腔分割与中心线提取，出入口修剪',
      '网格：边界层加密 + 网格无关性（GCI）',
      '边界条件：入口流量/压力波形、出口分流比、刚性壁或 FSI',
      '求解：层流/湍流模型、Newton 或非 Newton 血液',
      '后处理：WSS、OSI、压力降、涡量',
      '验证与临床解读',
    ],
    params: ['入口波形按患者心率', '出口分流按面积/阻力', 'GCI < 5%', '周期 3–5 个取稳定段',
      '低 WSS 阈值 ≈ 0.4 Pa', '时间步 ≤ 1 ms'],
    tools: [{ t: 'CFD 数值校核', h: '#/cfd' }, { t: '影像批处理', h: '#/market?sec=batch' }],
    deliverable: '网格与边界条件清单 + WSS/OSI 云图 + 网格无关性证据',
    source: '《医学流体力学与血流动力学仿真模拟教程》第 1—6 章',
  },
  {
    id: 'ortho_fix', cat: 'biomech', title: '骨科植入物 / 内固定生物力学',
    desc: '钉位、材料、载荷差一点，结论就反了：用参数化对比把「哪种固定更稳」算清楚，并交代失效模式。',
    steps: [
      'CT 重建骨模型（分区赋材）',
      '植入物 CAD 与规格参数化',
      '装配与接触定义（摩擦、预紧）',
      '载荷工况：生理载荷 / 肌力 / 扭转载荷',
      '评估：应力屏蔽、界面微动、骨-钉相对位移',
      '疲劳与失效风险，参数化对比',
    ],
    params: ['骨分区 10 组以上', '接触摩擦 0.2–0.4', '预紧力按临床拧紧力矩', '至少 3 种工况 × 3 组设计',
      '疲劳用 S-N 曲线', '位移阈值 < 150 µm（微动）'],
    tools: [{ t: '影像批处理', h: '#/market?sec=batch' }],
    deliverable: '对比组应力/位移表 + 失效模式判定 + 推荐术式',
    source: '《医学三维图像重建与有限元仿真分析》第 8 章；《生物力学及医学三维建模应用》',
  },
  {
    id: 'dental_bio', cat: 'biomech', title: '数字化口腔：修复 / 种植生物力学',
    desc: '口扫与 CBCT 配准后的咬合力分布：冠桥、种植体的应力与疲劳该怎么建模，精度怎么验。',
    steps: [
      '数据采集：口内扫描 / CBCT / 模型扫描',
      '配准：刚性 + 非刚性（区分软硬组织）',
      'CAD 设计：冠、桥、导板、种植位点',
      '装配：粘接层、种植体-骨界面假设',
      'FEA：咬合载荷下的应力与疲劳',
      '精度验证：与口扫真值/术前计划比对',
    ],
    params: ['口扫精度 ≤ 50 µm', '配准误差记录到 µm', '咬合载荷 100–300 N',
      '氧化锆 E≈210 GPa', '粘接层 50–100 µm', '骨结合按完全/部分骨结合两套假设'],
    tools: [{ t: '数据作图', h: '#/figures' }],
    deliverable: '配准误差报告 + 应力云图 + 精度与力学双证据',
    source: '《数字化口腔临床科研——从三维建模到生物力学分析》第 2—9 章',
  },
  {
    id: 'tcm_perturb', cat: 'tcm', title: '中药扰动—组学连接图谱',
    desc: '有中药干预前后的转录组谱，想找「哪些成分/复方的扰动模式与逆转疾病状态最像」，再落到靶点与通路。',
    steps: ['扰动谱整理（处理 vs 对照）', '差异特征与签名', '相似性检索与排序', '靶点/通路富集', '关键成分实验验证'],
    params: ['每组 ≥ 3 生物学重复', '效应量门槛 |log2FC| ≥ 1', 'FDR < 0.05', '连通性打分负相关为逆转'],
    tools: [{ t: '入血成分预测', h: '#/absorbed' }, { t: '疾病-靶点', h: '#/disease-target' },
      { t: 'GO+KEGG 富集', h: '#/enrich' }, { t: '结合自由能解读', h: '#/md-bind' }],
    deliverable: '候选成分排序 + 靶点-通路网络 + 验证方案',
    source: '《智驭医学未来》第 8—12 章',
  },
];

/* 每个模板的 SCI 产出约束：文章类型 / 主图 / 报告规范。
 * 模板只搭研究骨架，但这三项必须在开题时定下来，否则做完发现凑不出一篇稿。 */
const PROJECT_SCI = {
  omics_cluster: { type: '亚型发现型原创', fig: '融合网络 + 亚型生存/表型', rep: 'STROBE' },
  omics_fusion: { type: '预测模型原创', fig: '三条融合路线 ROC + 校准 + 缺组学退化', rep: 'TRIPOD+AI' },
  virtual_cell: { type: '方法/验证型原创', fig: '扰动预测一致性 + top-k 命中', rep: 'TRIPOD+AI（适用部分）' },
  ai_clinical: { type: '临床 AI 原创', fig: '研究流程图 + ROC/校准/DCA', rep: 'TRIPOD+AI' },
  imaging_dx: { type: '影像诊断原创', fig: '病例流程图 + ROC + Dice/mAP', rep: 'CLAIM / STARD' },
  llm_clinic: { type: '临床评估型原创', fig: '研究流程图 + 准确率/幻觉率/转人工率', rep: 'TRIPOD+AI / CONSORT-AI' },
  causal_ate: { type: '因果推断原创', fig: 'DAG + 平衡表 + 多估计量森林图', rep: 'STROBE' },
  quasiexp: { type: '准实验原创', fig: '平行趋势/断点图 + 稳健性', rep: 'STROBE' },
  rad_mech_dx: { type: '影像组学 + 机制原创', fig: '特征稳定性 + 校准 + 机制关联', rep: 'CLAIM / RQS' },
  rad_mech_validate: { type: '机制验证型原创', fig: '关联热图 + 通路证据 + 独立队列', rep: 'STROBE' },
  mr_design: { type: '孟德尔随机化原创', fig: '五种估计森林图 + 敏感性', rep: 'STROBE-MR' },
  pred_model: { type: '预测模型原创', fig: '校准曲线 + DCA + 外部验证', rep: 'TRIPOD+AI' },
  tcmsp_pharm: { type: '网络药理学 + 实验验证', fig: '成分-靶点-通路 + 对接/实验', rep: '按目标期刊（无固定清单）' },
  auto_research: { type: '方法学对照研究', fig: '流程图 + 时间/错误率/复现率', rep: 'TRIPOD+AI（适用部分）' },
  llm_uncertainty: { type: '方法学原创', fig: '可靠性曲线 + 共形覆盖 + 转人工规则', rep: 'TRIPOD+AI（适用部分）' },
  evidence_fusion: { type: '方法学/诊断决策原创', fig: '融合前后 ROC + 冲突分布', rep: 'STARD' },
  prospective_validation: { type: '前瞻验证原创', fig: '流程图 + ROC/校准/DCA', rep: 'TRIPOD+AI / CONSORT' },
  fairness_audit: { type: '公平性审计原创', fig: '分组森林图 + 校准差异', rep: 'TRIPOD+AI' },
  symptom_network: { type: '网络分析原创', fig: '网络图 + 稳定性 + 扰动排序', rep: 'STROBE' },
  fea_bio: { type: '生物力学原创', fig: '三维模型 + 应力云图 + 网格无关性', rep: '按目标期刊（无固定清单）' },
  cfd_hemo: { type: '血流动力学原创', fig: 'WSS/OSI 云图 + 网格无关性', rep: '按目标期刊（无固定清单）' },
  ortho_fix: { type: '植入物生物力学原创', fig: '应力/位移对比 + 失效模式', rep: '按目标期刊（无固定清单）' },
  dental_bio: { type: '数字化口腔生物力学', fig: '配准误差 + 应力云图', rep: '按目标期刊（无固定清单）' },
  tcm_perturb: { type: '中药扰动组学原创', fig: '连通性排序 + 靶点-通路', rep: 'STROBE' },
};

/* 模板 → 方案说明.md：建方案时一起写进方案目录，阶段清单不只在页面上 */
function projectTplDoc(t) {
  const L = [];
  L.push('# ' + t.title, '');
  L.push('> 由平台「研究方案」模板生成：' + t.source, '');
  L.push('## 适用问题', '', t.desc, '');
  const sci = PROJECT_SCI[t.id];
  if (sci) {
    L.push('## SCI 产出', '');
    L.push('- 目标文章类型：' + sci.type);
    L.push('- 主图/主表：' + sci.fig);
    L.push('- 报告规范：' + sci.rep, '');
  }
  L.push('## 阶段', '');
  t.steps.forEach((x, i) => L.push((i + 1) + '. ' + x));
  L.push('', '## 关键参数与口径（按自己的数据改，不要照抄）', '');
  t.params.forEach((x) => L.push('- ' + x));
  L.push('', '## 交付物', '', '- ' + t.deliverable, '');
  L.push('## 用到的平台工具', '');
  t.tools.forEach((x) => L.push('- ' + x.t + '：' + x.h));
  L.push('', '## 记录', '', '- 数据版本：', '- 分析日期：', '- 操作者：', '');
  return L.join('\n');
}

/* 路径做中间省略：保留末两级（方案名最有信息量），前面用 … 替代。
 * 原样打印 D://kunai//BaiduSyncdisk//solutions//xxx 在最窄的列里会被截成
 * "D://kunai//BaiduSyncdisk//solutions//soll.radi…"，关键信息（方案名）反而丢了。 */
function shortPath(p) {
  const parts = String(p || '').split(/[\\/]/).filter(Boolean);
  if (parts.length <= 2) return p || '';
  return '…/' + parts.slice(-2).join('/');
}

/* ---------- 已建方案的中文名与「使用问题」 ----------
 * 为什么要这个映射
 * ----------------
 * 已建方案的 name 就是目录名（omics_cluster_11260101、sol10.radiomics-single_multi_center-…），
 * 直接显示是一串英文 ID，用户看不出这是"影像组学单中心临床研究"还是"深度学习多中心生存分析"。
 * 后端只在「从模板新建」时写 note，实测 44 个方案里 42 个 note 为空，
 * 所以只能按 ID 里的实验设计关键词反推。
 *
 * 规则：**按顺序匹配，先具体后笼统**。
 * 比如 "radiomics-2.5D_vs_2D_deep_learning" 同时含 radiomics 与 deep_learning，
 * 应该判成"影像组学 vs 深度学习对照"，而不是笼统的"影像组学"。
 * 数组顺序即优先级，新规则往前插。
 */
const SOL_RULES = [
  // 组合对照类（最具体，必须排在单关键词前面）
  [/3D_deep_transfer_learning|3D_deep_learning/, '3D 深度学习建模', '三维影像直接进网络，比逐层 2D 更能利用空间关系，但样本量要求更高。'],
  [/rad-?deep|deep-radiomics/, '深度特征与影像组学联合建模', '手工组学特征与深度特征拼接，增益是否真来自互补而非冗余。'],
  [/auto_segmentation/, '自动分割联合建模', '先自动勾画再提特征，分割误差会怎样传导到最终模型性能。'],
  [/2\.5D|2\.5d/, '影像组学 2.5D 与 2D 对照', '想知道 2.5D 多通道比单层 2D 到底强多少，值不值得多耗算力。'],
  [/multichannel|multi_channel/, '多通道影像输入建模', '同一病灶多层/多序列拼成多通道输入，比单通道能提升多少、是否稳定。', '同一病灶多层/多序列拼成多通道输入，比单通道能提升多少、是否稳定。'],
  [/modality_comparison/, '多模态对比研究', '影像加临床、加病理，多模态比单模态的提升是否配得上复杂度。', '影像加临床、加病理，多模态比单模态的提升是否配得上复杂度。'],
  [/universal_fusion|universal_image_fusion/, '通用融合策略比较', '几种融合方式（早期拼接/中期降维/晚期投票）在自建数据上哪条最稳。', '几种融合方式（早期拼接/中期降维/晚期投票）在自建数据上哪条最稳。'],
  [/split_binary_comparison/, '二分类与多分类切分对比', '把多分类压成二分类会不会失真，两种切法结论是否一致。', '把多分类压成二分类会不会失真，两种切法结论是否一致。'],
  [/intratumor_peritumor|peritumor/, '瘤内与瘤周联合建模', '加瘤周区域能不能提升性能，边界取多宽合适。', '加瘤周区域能不能提升性能，边界取多宽合适。'],
  [/habitat/, '肿瘤亚区（habitat）分析', '瘤内异质性怎么看：分几个亚区、亚区特征是否优于整体特征。', '瘤内异质性怎么看：分几个亚区、亚区特征是否优于整体特征。'],
  [/delta|pre_post/, '治疗前后变化（Delta）分析', '前后两次影像的差值特征，比单时点影像多带来多少预测信息。', '前后两次影像的差值特征，比单时点影像多带来多少预测信息。'],
  [/survival/, '生存分析建模', '结局是时间到事件而非二分类，该用 Cox 还是深度生存模型、C-index 怎么比。', '结局是时间到事件而非二分类，该用 Cox 还是深度生存模型、C-index 怎么比。'],
  [/multiclass/, '多分类建模', '三类以上的分类任务，类别不平衡怎么处理、宏平均还是微平均。', '三类以上的分类任务，类别不平衡怎么处理、宏平均还是微平均。'],
  [/segmentation/, '图像分割与自动勾画', '自动分割的精度能否替代人工勾画，Dice 到多少才敢用。', '自动分割的精度能否替代人工勾画，Dice 到多少才敢用。'],
  [/pathology/, '病理图像深度学习', '弱监督还是全监督、是否需要逐片标注，成本与精度怎么权衡。', '弱监督还是全监督、是否需要逐片标注，成本与精度怎么权衡。'],
  [/transfer_learning/, '迁移学习与预训练模型', '小样本下预训练权重能带来多少增益，要不要冻结主干。', '小样本下预训练权重能带来多少增益，要不要冻结主干。'],
  [/temporal/, '时序结构化数据建模', '随访多次的结构化指标，用时序模型还是把每次随访当独立样本。', '随访多次的结构化指标，用时序模型还是把每次随访当独立样本。'],
  [/text/, '文本与临床记录建模', '病历文本怎么向量化、命名实体识别能否抽出想要的结构化变量。', '病历文本怎么向量化、命名实体识别能否抽出想要的结构化变量。'],
  [/radiomics/, '影像组学建模', '从 ROI 提特征建模：特征稳定性怎么筛、样本量够不够支撑上百维特征。', '从 ROI 提特征建模：特征稳定性怎么筛、样本量够不够支撑上百维特征。'],
  [/deep|3D_deep|2D_deep/, '深度学习影像建模', '端到端训练还是特征工程，小样本下会不会过拟合到没意义。', '端到端训练还是特征工程，小样本下会不会过拟合到没意义。'],
  [/radiomic_features/, '影像组学特征提取与筛选', '上百维特征怎么降维，用 ICC 筛稳定性还是 LASSO 筛预测力。', '上百维特征怎么降维，用 ICC 筛稳定性还是 LASSO 筛预测力。'],
  [/structured/, '结构化表格数据建模', '列多行少的表格数据，选树模型还是线性模型，缺失怎么处理。', '列多行少的表格数据，选树模型还是线性模型，缺失怎么处理。'],
  [/multiomics|omics/, '多组学整合分析', '两路以上组学怎么融合，缺失某一路时结论还稳不稳。', '两路以上组学怎么融合，缺失某一路时结论还稳不稳。'],
  [/tcm/, '中药扰动组学分析', '中药干预前后的转录组差异，怎么落到成分—靶点—通路上。', '中药干预前后的转录组差异，怎么落到成分—靶点—通路上。'],
  [/fea|bio/, '影像三维重建与生物力学', '从 CT/CBCT 到应力云图：材料参数与边界条件怎么设定才站得住。', '从 CT/CBCT 到应力云图：材料参数与边界条件怎么设定才站得住。'],
  [/cfd/, '血流动力学仿真', '管腔重建与边界条件怎么定，仿真结果与临床症状能否对上。', '管腔重建与边界条件怎么定，仿真结果与临床症状能否对上。'],
  [/zkeynet|zkeyweb/, 'ZkeyNet 专用融合建模', '自有融合结构的复现与对比，和通用做法差在哪里。', '自有融合结构的复现与对比，和通用做法差在哪里。'],
];

/** 老方案没有模板映射时，按研究类型给出可能的 SCI 产出，不让这一列空着。
 * 这是**推断**不是事实，所以文案带"可投"，避免用户当成已确认的产出清单。 */
function solSciFallback(p) {
  const t = solTitle(p);
  if (/生存/.test(t)) return '预后型原创 · TRIPOD+AI';
  if (/多模态|融合|对照/.test(t)) return '方法比较型 · 按目标期刊';
  if (/分割/.test(t)) return '技术验证型 · 按目标期刊';
  if (/深度学习|迁移|预测/.test(t)) return '预测模型型 · TRIPOD+AI';
  if (/影像组学/.test(t)) return '影像组学原创 · 按目标期刊';
  if (/组学|扰动/.test(t)) return '机制探索型 · STROBE';
  return '按目标期刊（无固定清单）';
}

/** 把方案 ID 翻译成中文研究类型。找不到规则时退回去掉序号与日期的 ID。 */
function solTitle(p) {
  // 有 note 时优先用 note（"模板：多组学整合分型"），那是用户建方案时明确选的
  const note = String(p.note || '').replace(/^模板[:：]\s*/, '').trim();
  if (note) return note;
  const id = String(p.id || '');
  for (const [re, title] of SOL_RULES) {
    if (re.test(id)) return title;
  }
  return id.replace(/^sol\d+\./, '').replace(/[_\-]+/g, ' ').slice(0, 28);
}

/** 「使用问题」：取命中规则的说明；没命中就给一句通用描述，不留空。 */
function solQuestion(p) {
  const note = String(p.note || '').replace(/^模板[:：]\s*/, '').trim();
  if (note) {
    const tpl = PROJECT_TPL.find((t) => t.title === note);
    if (tpl) return tpl.desc;
    return note;
  }
  const id = String(p.id || '');
  for (const [re, , q] of SOL_RULES) {
    if (re.test(id)) return q || '由模板创建，未记录具体研究问题。';
  }
  return '由模板创建，未记录具体研究问题。';
}

/* 研究方案页有两个入口页签，对应两种起点：
 *  - 按研究类型：已经知道要做哪类研究，从模板建方案；
 *  - 按数据推荐方法：只知道手上是什么数据，规则推荐方法再一键运行（原 #/planner「方法推荐」）。
 * 两者产出都是「一条能执行的研究路线」，分成两个侧栏入口时用户得先猜该点哪个。 */
const RP_MODES = [
  { k: 'tpl', cn: '按研究类型', d: '知道要做哪类研究，挑一个模板建方案' },
  { k: 'method', cn: '按数据推荐方法', d: '只知道手上是什么数据，先让规则推荐方法' },
];

/* 页面顶部的流程。前两步在本页做，后四步是方案页（#/project/<id>）的四个页签，
 * 名字与页签一致：建完方案点进去，用户认得出是同一条路。
 * 后四步写在「建方案」按钮下面，不做成第二条阶段条（外壳顶部已有五阶段流程条）。 */
const RP_FLOW_NEXT = ['数据分发', '参数队列', '指标汇总', '论文生成'];
const RP_MINE_LIMIT = 8;  // 我的方案默认显示条数；本机有 40 多个方案，全铺开会把页面拉得很长

/* 版式：顶部流程 → 起点切换 → 模板库（类型栏 | 模板列表 | 详情）→ 我的方案。
 * 原来模板和已建方案混在一张四列表里：已建方案也显示「建方案」按钮，
 * SCI 产出挤在窄列里折成圆形，分不清哪一行是模板、哪一行是自己建过的。
 * 现在两者分区；模板用「列表 + 详情」，一次只展开一个。 */
Pages.projects = function (view, query) {
  setTitle('研究方案', '<a href="#/">概览</a> / 研究方案', 'projects');
  const mode0 = (query && query.get && query.get('mode')) === 'method' ? 'method' : 'tpl';
  let selId = PROJECT_TPL[0].id;
  view.innerHTML = ''
    + '<div class="rp-page">'
    /* 起点与导览同处一行：先把「你在哪一步」说清楚，再给两种起点。
     * 不另做一条流程条 —— 外壳顶部已经有五阶段流程条，
     * 页面里再摆一条并列的阶段条，两条都像"总进度"，用户不知道该信哪条。
     * 建完之后的四步放在详情区「建方案」按钮下方，说在真正要动手的地方。 */
    + '<div class="rp-start">'
    + '<div class="rp-mode" id="rp-modes" role="tablist" aria-label="从哪开始">'
    + RP_MODES.map((m) => '<button class="rp-mb' + (m.k === mode0 ? ' on' : '')
      + '" data-mode="' + m.k + '" role="tab" aria-selected="' + (m.k === mode0) + '">'
      + '<b>' + esc(m.cn) + '</b><small>' + esc(m.d) + '</small></button>').join('')
    + '</div>'
    + '<details class="rp-guide"><summary>怎么写一个研究问题</summary>'
    + '<div id="rp-slides"></div></details>'
    + '</div>'
    + '<section class="rp-pane" id="rp-method-sec"' + (mode0 === 'method' ? '' : ' hidden') + '>'
    + '  <div id="rp-method"></div></section>'

    + '<section class="rp-lib" id="rp-tpl-sec"' + (mode0 === 'tpl' ? '' : ' hidden') + '>'
    + '<aside class="rp-cats" id="pt-tabs" aria-label="研究类型">'
    + PROJECT_CATS.map((c) => '<button class="rp-cat' + (c.key === 'all' ? ' on' : '')
      + '" data-cat="' + c.key + '">' + esc(c.cn)
      + '<i>' + (c.key === 'all' ? PROJECT_TPL.length
        : PROJECT_TPL.filter((t) => t.cat === c.key).length) + '</i></button>').join('')
    + '</aside>'
    + '<div class="rp-tpls" id="pt-list"></div>'
    + '<div class="rp-detail" id="rp-detail"></div>'
    + '</section>'

    + '<section class="rp-mine">'
    + '<div class="rp-mine-h"><b>我的方案</b><span id="mine-n"></span>'
    + '<input class="rp-search" id="mine-q" type="search" placeholder="搜方案名或研究问题" aria-label="搜索我的方案">'
    + '<button class="btn sm ghost" id="mine-more" hidden>显示全部</button>'
    + '<button class="btn sm ghost" id="proj-new">新建空白方案</button></div>'
    + '<div class="rp-mine-wrap"><table class="rp-table"><thead><tr>'
    + '<th>方案</th><th>研究问题</th><th style="width:150px">进度</th>'
    + '<th style="width:110px">创建</th><th style="width:96px"></th>'
    + '</tr></thead><tbody id="proj-body"></tbody></table></div>'
    + '</section>'
    + '</div>';

  $('#proj-body').innerHTML = '<tr><td colspan="5" class="rp-empty">读取方案列表…</td></tr>';
  /* 四步引导默认收起（它占了首屏一半，而多数人是回来找方案的）。
   * 第一次展开时才渲染：slide 里有插图与键盘监听，不收着就不该先付这份开销。 */
  const guide = view.querySelector('.rp-guide');
  guide.ontoggle = () => {
    if (guide.open && !$('#rp-slides').childElementCount) paintRpSlides();
  };

  /* 模板卡：分类筛选后重绘；卡片里同时给出阶段、参数口径、工具与出处 */
  const catCn = (k) => (PROJECT_CATS.find((c) => c.key === k) || {}).cn || '';
  let ptCat = 'all';
  const createFromTpl = async (tpl) => {
    /* 不再用 prompt：部分浏览器/内嵌环境会拦截或直接返回 null，
     * 用户看起来就是「点了没反应」。自动生成可读名字，建完再改名。 */
    const stamp = new Date().toISOString().slice(5, 16).replace(/[-T:]/g, '');
    const name = tpl.id + '_' + stamp;
    try {
      await api('/api/research', {
        method: 'POST',
        body: JSON.stringify({
          name,
          note: '模板：' + tpl.title,
          files: { '方案说明.md': projectTplDoc(tpl) + '\n生成时间：' + new Date().toLocaleString() + '\n' },
        }),
      });
      const d = await api('/api/research');
      paintMine(d.projects || []);
      toast('已按「' + tpl.title + '」建方案：' + name);
      location.hash = '#/project/' + encodeURIComponent(name);
    } catch (e) { toast(e.message, true); }
  };

  /* 模板库：左边挑类型，中间选模板，右边看详情再建方案。
   * 一次只展开一个模板的阶段与参数 —— 24 个模板全铺开要滚三四屏，
   * 而且用户挑模板时看的是「这类研究要做什么」，不是全部 160 个步骤。 */
  const curTpl = () => PROJECT_TPL.find((t) => t.id === selId) || PROJECT_TPL[0];
  const tplList = () => PROJECT_TPL.filter((t) => ptCat === 'all' || t.cat === ptCat);

  const paintList = () => {
    $('#pt-list').innerHTML = tplList().map((t) => {
      const sci = PROJECT_SCI[t.id];
      return '<button class="rp-tpl' + (t.id === selId ? ' on' : '') + '" data-tpl="' + t.id + '">'
        + '<span class="rp-tpl-t">' + esc(t.title) + '</span>'
        + '<span class="rp-tpl-d">' + esc(catCn(t.cat)) + ' · ' + t.steps.length + ' 步'
        + (sci ? ' · ' + esc(sci.rep) : '') + '</span></button>';
    }).join('');
  };

  const paintDetail = () => {
    const t = curTpl();
    const sci = PROJECT_SCI[t.id] || {};
    $('#rp-detail').innerHTML = ''
      + '<div class="rp-d-cat">' + esc(catCn(t.cat)) + '</div>'
      + '<h2 class="rp-d-t">' + esc(t.title) + '</h2>'
      + '<p class="rp-d-d">' + esc(t.desc) + '</p>'
      + '<div class="rp-d-sci">'
      + '<div><span>目标文章</span><b>' + esc(sci.type || '按目标期刊') + '</b></div>'
      + '<div><span>主图 / 主表</span><b>' + esc(sci.fig || '—') + '</b></div>'
      + '<div><span>报告规范</span><b>' + esc(sci.rep || '—') + '</b></div>'
      + '</div>'
      + '<h3 class="rp-d-h">阶段</h3>'
      + '<ol class="rp-d-steps">' + t.steps.map((x) => '<li>' + esc(x) + '</li>').join('') + '</ol>'
      + '<h3 class="rp-d-h">关键参数与口径</h3>'
      + '<div class="rp-d-params">' + t.params.map((x) =>
        '<span>' + esc(x) + '</span>').join('') + '</div>'
      + '<h3 class="rp-d-h">用到的工具</h3>'
      + '<div class="rp-d-tools">' + t.tools.map((x) =>
        '<a href="' + x.h + '">' + esc(x.t) + '</a>').join('') + '</div>'
      + '<div class="rp-d-out"><span>交付物</span>' + esc(t.deliverable) + '</div>'
      + '<div class="rp-d-src">出处：' + esc(t.source) + '</div>'
      + '<div class="rp-d-f"><button class="btn primary" id="rp-create" type="button">'
      + '用这个模板建方案</button>'
      // 建完之后去哪：把四步写在按钮下面，用户点之前就知道下一步做什么
      + '<div class="rp-d-next">建好后在方案页依次做：'
      + RP_FLOW_NEXT.map((x) => '<span>' + esc(x) + '</span>').join('')
      + '</div></div>';
    $('#rp-create').onclick = () => createFromTpl(t);
  };

  $('#pt-tabs').onclick = (e) => {
    const b = e.target.closest('button[data-cat]');
    if (!b) return;
    ptCat = b.getAttribute('data-cat');
    $$('#pt-tabs button').forEach((x) => x.classList.toggle('on', x === b));
    // 换分类后原选中项可能不在列表里：选中落到新分类的第一个
    const list = tplList();
    if (list.length && !list.some((t) => t.id === selId)) selId = list[0].id;
    paintList();
    paintDetail();
  };
  $('#pt-list').onclick = (e) => {
    const b = e.target.closest('button[data-tpl]');
    if (!b) return;
    selId = b.getAttribute('data-tpl');
    paintList();
    paintDetail();
  };
  paintList();
  paintDetail();

  /* ---------- 我的方案 ----------
   * 和模板分开：这里是「做过的、正在做的」，主动作是打开继续，
   * 不再是「建方案」——同一个词在一屏里表示两件事，用户会点错。 */
  let mineAll = [];
  let mineQ = '';
  let mineLimit = RP_MINE_LIMIT;

  /* 老方案没有模板映射时，按研究类型推断 SCI 产出（solSciFallback 的注释说明过这是推断） */
  const sciOf = (p) => {
    const tpl = PROJECT_TPL.find((t) => solTitle(p) === t.title);
    if (tpl) return PROJECT_SCI[tpl.id] || { type: '按目标期刊', rep: '' };
    const f = solSciFallback(p).split(' · ');
    return { type: f[0], rep: f[1] || '' };
  };

  const mineRow = (p) => {
    const href = '#/project/' + encodeURIComponent(p.id);
    const sci = sciOf(p);
    const prog = p.n_runs
      ? (p.n_done + ' / ' + p.n_runs + ' 轮已完成')
      : '还没跑过';
    return '<tr>'
      + '<td><a class="rp-pj" href="' + href + '">' + esc(solTitle(p)) + '</a>'
      + '<div class="rp-pj-sci">' + esc(sci.type) + '</div></td>'
      + '<td class="rp-pj-q">' + esc(solQuestion(p)) + '</td>'
      + '<td><div class="rp-prog' + (p.n_runs ? ' has' : '') + '">' + esc(prog) + '</div>'
      + '<div class="rp-pj-sci mono" title="' + esc(p.path) + '">'
      + esc(shortPath(p.path)) + '</div></td>'
      + '<td class="rp-pj-d">' + esc(String(p.created || '').slice(0, 10)) + '</td>'
      + '<td class="rp-pj-go"><a href="' + href + '">打开 →</a></td></tr>';
  };

  const paintMine = (list) => {
    mineAll = list || [];
    const kw = mineQ.trim().toLowerCase();
    const hit = mineAll.filter((p) => !kw
      || solTitle(p).toLowerCase().includes(kw)
      || String(p.id).toLowerCase().includes(kw)
      || solQuestion(p).toLowerCase().includes(kw));
    // 搜的时候给全量：用户在找某一项，不该再让他点「显示全部」
    const shown = kw ? hit : hit.slice(0, mineLimit);
    const rest = hit.length - shown.length;
    $('#mine-n').textContent = kw
      ? hit.length + ' 条命中'
      : (mineAll.length ? '最近 ' + shown.length + ' / 共 ' + mineAll.length + ' 个' : '');
    $('#mine-more').hidden = !rest;
    $('#mine-more').textContent = '显示全部 ' + hit.length + ' 个';
    $('#proj-body').innerHTML = shown.length
      ? shown.map(mineRow).join('')
      : '<tr><td colspan="5" class="rp-empty">'
        + (kw ? '没有匹配「' + esc(mineQ.trim()) + '」的方案'
          : '还没有方案。在上面挑一个模板，建第一个。')
        + '</td></tr>';
  };

  $('#mine-q').oninput = (e) => {
    mineQ = e.target.value || '';
    paintMine(mineAll);
  };
  $('#mine-more').onclick = () => {
    mineLimit = mineAll.length;
    paintMine(mineAll);
  };

  $('#proj-new').onclick = async () => {
    const name = prompt('新方案名（字母/数字/点/下划线/短横线）');
    if (!name) return;
    const tpl = prompt('复制哪个方案的目录？（可空；填方案 ID）', '');
    try {
      await api('/api/research', { method: 'POST', body: JSON.stringify({ name, template: tpl || null }) });
      const d = await api('/api/research');
      paintMine(d.projects || []);
      toast('已创建 ' + name);
    } catch (e) { toast(e.message, true); }
  };

  /* 方法推荐表单只在第一次切到该页签时渲染：它会请求示例数据与画像，
   * 按模板建方案的人不该为此多等两个请求。 */
  let methodReady = false;
  const showMode = (m) => {
    $('#rp-tpl-sec').hidden = m !== 'tpl';
    $('#rp-method-sec').hidden = m !== 'method';
    $$('#rp-modes button').forEach((b) => b.classList.toggle('on', b.dataset.mode === m));
    if (m === 'method' && !methodReady) {
      methodReady = true;
      Pages.assistant($('#rp-method'), query, { embed: true });
    }
  };
  $('#rp-modes').onclick = (e) => {
    const b = e.target.closest('button[data-mode]');
    if (!b) return;
    showMode(b.dataset.mode);
    // 只改地址栏不重绘：刷新或分享链接时能回到同一个页签
    history.replaceState(null, '', '#/projects' + (b.dataset.mode === 'method' ? '?mode=method' : ''));
  };
  showMode(mode0);

  api('/api/research').then((d) => paintMine(d.projects || []))
    .catch((e) => { $('#proj-body').innerHTML = '<tr><td colspan="5" class="rp-empty">'
      + esc(e.message) + '</td></tr>'; });
};

Pages.project = function (view, pid, query) {
  const tab0 = (query && query.get && query.get('tab')) || 'data';
  const state = { pid, tab: tab0, proj: null, run: null, timer: null };
  setTitle('方案 · ' + pid, '<a href="#/">概览</a> / <a href="#/projects">研究方案</a> / ' + esc(pid), 'projects');

  const tabs = [
    { k: 'data', label: '① 数据分发' },
    { k: 'queue', label: '② 参数队列' },
    { k: 'metrics', label: '③ 指标汇总' },
    { k: 'paper', label: '④ 论文生成' },
  ];

  view.innerHTML = ''
    + '<div class="card tight"><div class="row spread" style="gap:12px">'
    + '  <div><div class="sub mono" id="pj-path"></div></div>'
    + '  <div class="row" style="gap:6px" id="pj-badges"></div></div>'
    + '<div class="tabs" style="margin-top:10px">' + tabs.map((t) =>
      '<button class="tab' + (t.k === state.tab ? ' on' : '') + '" data-t="' + t.k + '">'
      + t.label + '</button>').join('') + '</div></div>'
    + '<div id="pj-body"></div>';

  const body = () => $('#pj-body');
  const setTab = (k) => {
    state.tab = k;
    $$('.tab').forEach((b) => b.classList.toggle('on', b.dataset.t === k));
    render();
  };
  view.querySelectorAll('.tab').forEach((b) => { b.onclick = () => setTab(b.dataset.t); });

  const render = () => {
    if (!state.proj) { body().innerHTML = '<div class="empty">载入中…</div>'; return; }
    if (state.tab === 'data') return renderData();
    if (state.tab === 'queue') return renderQueue();
    if (state.tab === 'metrics') return renderMetrics();
    return renderPaper();
  };

  /* ---- ① 数据分发 ---- */
  const renderData = () => {
    body().innerHTML = ''
      + '<div class="card"><div class="grid2">'
      + '  <div class="field"><label class="fl">Label CSV 文件 <b>*</b></label>'
      + '    <input id="pd-csv" placeholder="D:/data/clinical/label.csv"></div>'
      + '  <div class="field"><label class="fl">输出目录 <b>*</b></label>'
      + '    <input id="pd-out" value="' + esc(state.proj.path + '/split_info') + '"></div>'
      + '</div><div class="grid3" style="margin-top:10px">'
      + '  <div class="field"><label class="fl">验证集比例</label>'
      + '    <input id="pd-val" type="number" step="0.05" value="0.2"></div>'
      + '  <div class="field"><label class="fl">测试集比例</label>'
      + '    <input id="pd-test" type="number" step="0.05" value="0"></div>'
      + '  <div class="field"><label class="fl">按中心分层（列名，可空）</label>'
      + '    <input id="pd-center" placeholder="center"></div>'
      + '</div>'
      + '<div class="row" style="margin-top:12px;gap:8px">'
      + '  <button class="btn" id="pd-run">运行数据集划分</button>'
      + '  <span class="sub" id="pd-status"></span></div>'
      + '<div id="pd-out-box"></div></div>';
    $('#pd-run').onclick = async () => {
      const label_csv = $('#pd-csv').value.trim();
      const out_dir = $('#pd-out').value.trim();
      if (!label_csv || !out_dir) { toast('Label CSV 与输出目录必填', true); return; }
      $('#pd-status').textContent = '划分中…';
      try {
        const d = await api('/api/research/' + encodeURIComponent(state.pid) + '/split', {
          method: 'POST',
          body: JSON.stringify({
            label_csv, out_dir,
            val_ratio: parseFloat($('#pd-val').value || '0.2'),
            test_ratio: parseFloat($('#pd-test').value || '0'),
            center_col: $('#pd-center').value.trim(),
          }),
        });
        $('#pd-status').textContent = '完成 · ' + d.n + ' 例';
        $('#pd-out-box').innerHTML = '<div class="card" style="margin-top:12px"><b>划分结果</b>'
          + '<div class="metrics">' + Object.keys(d.counts).map((k) =>
            '<div class="metric"><span>' + esc(k) + '</span><b>' + d.counts[k] + '</b></div>').join('')
          + '</div><div class="sub" style="margin-top:8px">写在 ' + esc(d.out) + '</div></div>';
      } catch (e) { $('#pd-status').textContent = ''; toast(e.message, true); }
    };
  };

  /* ---- ② 参数队列 ---- */
  const renderQueue = () => {
    const params = state.proj.tunable || [];
    body().innerHTML = ''
      + '<div class="card"><div class="sub">勾选要扫的参数，填多个值（逗号分隔）。'
      + '组合会排队串行执行 —— GPU 上并行只会互相抢显存。</div>'
      + '<div class="grid2" style="margin-top:12px" id="pq-fields">'
      + params.map((p) => '<div class="field">'
        + '<label class="chk"><input type="checkbox" data-k="' + esc(p.key) + '"> '
        + esc(p.label) + ' <i class="mono sub">' + esc(p.key) + '</i></label>'
        + '<input data-v="' + esc(p.key) + '" placeholder="' + esc(String(p.default ?? '多个值，逗号分隔'))
        + '"></div>').join('')
      + '</div><div class="row" style="margin-top:12px;gap:8px">'
      + '  <select id="pq-mode">' + (state.proj.modes || ['train']).map((m) =>
        '<option value="' + esc(m) + '">' + esc(m) + '</option>').join('') + '</select>'
      + '  <button class="btn ghost" id="pq-preview">预览组合</button>'
      + '  <button class="btn" id="pq-start">开始运行</button>'
      + '  <span class="sub" id="pq-status"></span></div>'
      + '<div id="pq-preview-box"></div></div>'
      + '<div id="pq-progress"></div><div id="pq-log"></div>';

    const collect = () => {
      const space = {};
      params.forEach((p) => {
        const cb = document.querySelector('[data-k="' + p.key + '"]');
        const inp = document.querySelector('[data-v="' + p.key + '"]');
        if (!cb || !cb.checked) return;
        const raw = (inp.value || '').trim();
        if (!raw) return;
        const vals = raw.split(/[,，]/).map((s) => s.trim()).filter(Boolean).map((s) => {
          if (p.type === 'int') return parseInt(s, 10);
          if (p.type === 'float') return parseFloat(s);
          if (p.type === 'bool') return s === 'true' || s === '1';
          return s;
        });
        space[p.key] = vals;
      });
      return space;
    };

    $('#pq-preview').onclick = async () => {
      const space = collect();
      if (!Object.keys(space).length) { toast('至少勾一个参数并填值', true); return; }
      try {
        const d = await api('/api/research/' + encodeURIComponent(state.pid) + '/grid', {
          method: 'POST', body: { space } });
        $('#pq-preview-box').innerHTML = '<div class="card" style="margin-top:12px">'
          + '<b>' + d.n_combos + ' 组参数</b><div class="tbl-wrap"><table class="grid sm">'
          + '<thead><tr><th>#</th>' + Object.keys(space).map((k) => '<th>' + esc(k) + '</th>').join('')
          + '</tr></thead><tbody>' + (d.combos || []).map((c, i) => '<tr><td>' + (i + 1) + '</td>'
            + Object.keys(space).map((k) => '<td>' + esc(String(c[k] ?? '')) + '</td>').join('')
            + '</tr>').join('') + '</tbody></table></div></div>';
      } catch (e) { toast(e.message, true); }
    };

    $('#pq-start').onclick = async () => {
      const space = collect();
      if (!Object.keys(space).length) { toast('至少勾一个参数并填值', true); return; }
      try {
        const d = await api('/api/research/' + encodeURIComponent(state.pid) + '/queue', {
          method: 'POST', body: { space, mode: $('#pq-mode').value } });
        state.run = d.run.id;
        $('#pq-status').textContent = '已启动 ' + d.run.n_total + ' 组';
        pollQueue();
      } catch (e) { toast(e.message, true); }
    };
  };

  const pollQueue = () => {
    if (state.timer) clearInterval(state.timer);
    state.timer = setInterval(async () => {
      try {
        const d = await api('/api/research/' + encodeURIComponent(state.pid)
          + '/queue/' + encodeURIComponent(state.run));
        const r = d.run;
        const done = r.n_done + r.n_fail;
        $('#pq-progress').innerHTML = '<div class="card" style="margin-top:12px">'
          + '<div class="row spread"><b>' + r.status + '</b>'
          + '<span class="sub">' + done + '/' + r.n_total + ' · 失败 ' + r.n_fail + '</span></div>'
          + '<div class="bar"><i style="width:' + d.progress + '%"></i></div>'
          + '<div class="tbl-wrap" style="margin-top:10px"><table class="grid sm">'
          + '<thead><tr><th>#</th><th>参数</th><th>状态</th><th>耗时</th><th>说明</th></tr></thead>'
          + '<tbody>' + (r.combos || []).map((c, i) => '<tr><td>' + (i + 1) + '</td>'
            + '<td class="mono">' + esc(JSON.stringify(c.params)) + '</td>'
            + '<td>' + esc(c.status) + '</td><td>' + c.sec + 's</td>'
            + '<td class="sub">' + esc(c.error || '') + '</td></tr>').join('')
          + '</tbody></table></div></div>';
        if (d.log_tail) {
          $('#pq-log').innerHTML = '<div class="card" style="margin-top:12px"><b>运行输出</b>'
            + '<pre class="console">' + esc(d.log_tail) + '</pre></div>';
        }
        if (r.status !== 'running') clearInterval(state.timer);
      } catch (e) { clearInterval(state.timer); }
    }, 1500);
  };

  /* ---- ③ 指标汇总 ---- */
  const renderMetrics = async () => {
    body().innerHTML = '<div class="empty">读取指标中…</div>';
    try {
      const d = await api('/api/research/' + encodeURIComponent(state.pid) + '/metrics');
      const cols = d.columns || [];
      let html = '<div class="card">';
      if (d.best && d.best['指标']) {
        html += '<div class="metrics"><div class="metric"><span>最优 ' + esc(d.best['指标'])
          + '</span><b>' + d.best['值'] + '</b></div>'
          + '<div class="metric"><span>来源</span><b class="mono">' + esc(d.best['来源'])
          + '</b></div></div>';
      }
      if (!d.n_rows) {
        html += '<div class="empty">这个方案还没有产出指标。先跑「参数队列」，'
          + '或直接运行方案自带的 eval 阶段。</div>';
      } else {
        html += '<div class="tbl-wrap"><table class="grid sm"><thead><tr>'
          + cols.slice(0, 10).map((c) => '<th>' + esc(c) + '</th>').join('')
          + '</tr></thead><tbody>'
          + (d.table || []).slice(0, 60).map((r) => '<tr>'
            + cols.slice(0, 10).map((c) => '<td>' + esc(String(r[c] ?? '')) + '</td>').join('')
            + '</tr>').join('') + '</tbody></table></div>';
      }
      html += '</div>';
      body().innerHTML = html;
    } catch (e) { body().innerHTML = '<div class="empty">' + esc(e.message) + '</div>'; }
  };

  /* ---- ④ 论文生成 ---- */
  const renderPaper = () => {
    body().innerHTML = ''
      + '<div class="card"><div class="grid2">'
      + '  <div class="field"><label class="fl">方案目录</label>'
      + '    <input value="' + esc(state.proj.path) + '" disabled></div>'
      + '  <div class="field"><label class="fl">标题（可空）</label>'
      + '    <input id="pp-title" placeholder="默认用方案 ID"></div>'
      + '</div><div class="grid2" style="margin-top:10px">'
      + '  <div class="field"><label class="fl">输出目录（可空）</label>'
      + '    <input id="pp-out" placeholder="默认 &lt;方案&gt;/paper"></div>'
      + '  <div class="field"><label class="fl">目标期刊（可空）</label>'
      + '    <input id="pp-tpl" placeholder="写进草稿抬头"></div></div>'
      + '<div class="row" style="margin-top:12px;gap:8px">'
      + '  <button class="btn" id="pp-run">生成论文初稿</button>'
      + '  <span class="sub" id="pp-status"></span></div>'
      + '<div class="sub" style="margin-top:10px">只拼装已有配置、表与图；'
      + '方法与结论留 TODO，必须人工撰写 —— 草稿不能直接投稿。</div>'
      + '<div id="pp-box"></div></div>';
    $('#pp-run').onclick = async () => {
      $('#pp-status').textContent = '生成中…';
      try {
        const d = await api('/api/research/' + encodeURIComponent(state.pid) + '/paper', {
          method: 'POST',
          body: { title: $('#pp-title').value.trim(), out_dir: $('#pp-out').value.trim() || null,
                  template: $('#pp-tpl').value.trim() },
        });
        $('#pp-status').textContent = d.exists ? '已生成' : '未生成';
        $('#pp-box').innerHTML = '<div class="card" style="margin-top:12px">'
          + '<div class="mono">' + esc(d.path) + '</div>'
          + '<div class="sub" style="margin-top:6px">在文件管理器里打开即可编辑。</div></div>';
      } catch (e) { $('#pp-status').textContent = ''; toast(e.message, true); }
    };
  };

  api('/api/research/' + encodeURIComponent(pid)).then((d) => {
    state.proj = d.project;
    $('#pj-path').textContent = d.project.path;
    $('#pj-badges').innerHTML = '<span class="chip">' + (d.project.modes || []).length
      + ' 个阶段</span><span class="chip">' + (d.project.n_runs || 0) + ' 次运行</span>';
    render();
  }).catch((e) => {
    body().innerHTML = '<div class="empty">' + esc(e.message) + '</div>';
  });
};


/* ============================ 能力线卡片墙 ============================
 * 数据源是 /api/caps/catalog 的 lines（17 条），按 TOOL_GROUPS 重新分组。
 * 每条卡片直接链到 #/line/<key>，与原来侧栏入口是同一批能力、同一个地址，
 * 所以不需要新建任何页面，只是换了个更耐看的入口。
 *
 * 为什么不再按「数据类型」分组
 * ----------------------------
 * 用户找工具时想的是任务（"我要做生存分析"），不是实现（"我要用机器学习"）。
 * 原来的 6 条数据类型入口里，「机器学习」和「深度学习」在用户眼里经常是同一个东西，
 * 而「因果推断」明明也是一种统计，却被单独拎出来。按任务分组能减少一次犹豫。
 */
function paintCapWall() {
  const host = $('#cap-wall');
  if (!host) return;
  const lines = (App.catalog && App.catalog.lines) || [];
  if (!lines.length) { host.innerHTML = ''; return; }

  const byKey = {};
  lines.forEach((l) => { byKey[l.key] = l; });
  const used = new Set();

  const lineCard = (line) => {
    const methods = (App.catalog.caps || []).filter((c) => c.line === line.key);
    const demo = methods.find((c) => c.example);
    const desc = LINE_META[line.key]?.desc || line.desc || line.tip || '';
    const keywords = methods.map((c) => [c.name, c.title, c.desc].join(' ')).join(' ');
    const demoTitle = demo && (demo.example.label || demo.title || demo.desc || demo.name);
    const url = '#/line/' + encodeURIComponent(line.key);
    return `<article class="tool-card cw-card" data-n="${esc([line.cn, line.key, desc, keywords].join(' '))}">
      <div class="tc-h">
        <span class="tc-ico" data-icon="${esc(line.key)}">${ic(line.key, 19)}</span>
        <b><a href="${url}">${esc(line.cn)}</a></b>
      </div>
      <div class="tc-d" title="${esc(desc)}">${esc(desc)}</div>
      <div class="tc-dep"><span class="badge">${line.count} 个方法</span></div>
      <div class="tc-f">
        ${demo ? `<a class="mk-example" title="${esc(demoTitle)}" href="#/run/${encodeURIComponent(demo.entry)}">
          ${ic('data', 14)} 打开示例</a>` : ''}
        <a class="lnk-go" href="${url}">查看方法 ${ic('arrowRight', 15)}</a>
      </div>
    </article>`;
  };

  const groups = TOOL_GROUPS.map((g) => {
    const items = g.lines.map((k) => byKey[k]).filter(Boolean);
    items.forEach((l) => used.add(l.key));
    return { ...g, items };
  }).filter((g) => g.items.length);

  // 兜底：分组表没覆盖到的新能力线也要显示，否则加了能力却看不到
  const rest = lines.filter((l) => !used.has(l.key));
  if (rest.length) {
    groups.push({ key: 'other', name: '其他能力', desc: '尚未归类的工具箱', items: rest });
  }

  const total = lines.reduce((a, l) => a + (l.count || 0), 0);

  host.innerHTML = `
    <div class="capwall">
      <div class="cw-head">
        <div>
          <h2>全部科研能力</h2>
          <p>${lines.length} 条能力线 · ${total} 个方法</p>
        </div>
        <div class="cw-search"><input id="cw-q" placeholder="搜能力，如 生存、孟德尔、舌象…"></div>
      </div>
      <div id="cw-groups">
        ${groups.map((g) => `
          <section class="cw-group" data-g="${esc(g.key)}">
            <div class="cw-g-head">
              <h3>${esc(g.name)}</h3><span>${esc(g.desc)}</span>
            </div>
            <div class="tool-grid">${g.items.map(lineCard).join('')}</div>
          </section>`).join('')}
      </div>
      <div class="cw-empty" id="cw-empty" hidden>没有匹配的能力，换个词试试。</div>
    </div>`;

  const q = $('#cw-q');
  q.oninput = () => {
    const kw = q.value.trim().toLowerCase();
    let shown = 0;
    $$('.cw-card', host).forEach((c) => {
      const txt = c.dataset.n.toLowerCase();
      const ok = !kw || txt.includes(kw);
      c.hidden = !ok;
      if (ok) shown++;
    });
    $$('.cw-group', host).forEach((g) => {
      const any = $$('.cw-card', g).some((c) => !c.hidden);
      g.hidden = !any;
    });
    $('#cw-empty').hidden = shown > 0;
  };
}


/* ================= 研究方案：四步分步引导（页内 slide） =================
 * 为什么是四步而不是"功能列表"
 * ----------------------------
 * 研究方案这个页面对新用户最难懂：它不像统计页那样"选个方法点运行"，
 * 而是一条从题目到成稿的路径。直接甩一张模板表，用户不知道从哪一行开始。
 * 四步引导把路径讲清楚：问题 → 数据 → 分析 → 成稿，每步给出"这一步产出什么"。
 *
 * 实现说明：纯 DOM + CSS transition，不引第三方库、不做全屏演示。
 * 键盘 ← → 与左右按钮都能翻，页码点可跳。
 */
const RP_SLIDES = [
  {
    tag: '第 1 步 · 定问题',
    art: 'compass',
    title: '先把问题写清楚',
    lead: '一个能通过审稿的研究问题，通常要同时说清四件事：人群、暴露或干预、对照、结局。',
    points: [
      ['P', '人群', '纳入谁、排除谁。血透患者？新诊断 CKD 3–4 期？'],
      ['E', '暴露 / 干预', '要评估的那个因素。SGLT2i？某个影像组学特征？'],
      ['C', '对照', '谁跟谁比。安慰剂？标准治疗？历史队列？'],
      ['O', '结局', '硬终点还是替代终点。全因死亡 vs eGFR 下降 ≥30%。'],
    ],
    foot: '产出：一句话的研究问题 + 纳入排除标准初稿',
  },
  {
    tag: '第 2 步 · 备数据',
    art: 'stats',
    title: '数据决定方法的上限',
    lead: '先看手上有多少例、几个时间点、缺多少，再决定能做什么分析。顺序反了，方案注定要重写。',
    points: [
      ['n', '样本量', '主要结局的事件数 ÷ 变量数 ≥ 10 是常用底线；不足就减变量或换终点。'],
      ['t', '时间维度', '单时点 → 横断面；多时点 → 纵向 / 动态预测模型。'],
      ['m', '缺失机制', '完全随机缺失可插补；非随机缺失要在讨论里明说局限。'],
      ['q', '数据质量', '单位是否统一、检验批次是否有系统差、有没有重复入组。'],
    ],
    foot: '产出：数据字典 + 样本量与缺失情况评估',
  },
  {
    tag: '第 3 步 · 跑分析',
    art: 'chart',
    title: '方法与数据匹配',
    lead: '选方法的依据是"结局类型 + 数据结构"，不是"哪个听起来高级"。',
    points: [
      ['▤', '连续 / 分类结局', 't 检验、方差分析、Logistic 回归；多重比较要校正。'],
      ['◷', '生存结局', 'Kaplan-Meier、Cox 比例风险；先验比例风险假设。'],
      ['◈', '高维特征', '影像组学 / 组学先降维与内部验证，避免 n≪p 下过拟合。'],
      ['⇄', '因果推断', '有混杂就上 IPW / PSM / AIPW，并报告平衡性与 E-value。'],
    ],
    foot: '产出：分析脚本 + 主表 + 敏感性分析',
  },
  {
    tag: '第 4 步 · 出成稿',
    art: 'paper',
    title: '结果要能直接放进论文',
    lead: '每一步都留下可复现的产物：图带代码、表带数据、结论带引用。返修时才不用从头跑。',
    points: [
      ['◨', '投稿图', '300 dpi、字号缩到 8pt 仍可读、配色对色盲友好。'],
      ['▦', '三线表', '基线表按组给出、统计量与 P 值并列，不写"显著"了事。'],
      ['✦', '初稿', 'IMRaD 骨架，数字全部回指分析结果，不手抄。'],
      ['◪', '可复现包', '代码、数据清单、环境版本、随机种子一起交付。'],
    ],
    foot: '产出：图 + 表 + 初稿 + 可复现归档',
  },
];

function paintRpSlides() {
  const host = $('#rp-slides');
  if (!host) return;
  let idx = 0;

  const render = () => {
    const s = RP_SLIDES[idx];
    host.innerHTML = `
      <div class="rps">
        <div class="rps-bar">
          <span class="rps-tag">${esc(s.tag)}</span>
          <div class="rps-dots">
            ${RP_SLIDES.map((_, i) => `<button class="rps-dot${i === idx ? ' on' : ''}"
              data-i="${i}" aria-label="第 ${i + 1} 屏"></button>`).join('')}
          </div>
          <div class="rps-nav">
            <button class="rps-arrow" id="rps-prev" ${idx === 0 ? 'disabled' : ''}>‹</button>
            <span class="rps-count">${idx + 1} / ${RP_SLIDES.length}</span>
            <button class="rps-arrow" id="rps-next"
              ${idx === RP_SLIDES.length - 1 ? 'disabled' : ''}>›</button>
          </div>
        </div>
        <div class="rps-body">
          <div class="rps-left">
            <h2>${esc(s.title)}</h2>
            <p class="rps-lead">${esc(s.lead)}</p>
            <div class="rps-foot">${esc(s.foot)}</div>
          </div>
          <div class="rps-points">
            ${typeof art === 'function' && s.art
              ? `<div class="rps-art">${art(s.art, 128)}</div>` : ''}
            ${s.points.map(([k, n, d]) => `
              <div class="rps-point">
                <span class="rps-k">${esc(k)}</span>
                <div><b>${esc(n)}</b><small>${esc(d)}</small></div>
              </div>`).join('')}
          </div>
        </div>
      </div>`;

    const go = (i) => {
      if (i < 0 || i >= RP_SLIDES.length) return;
      idx = i; render();
    };
    $('#rps-prev').onclick = () => go(idx - 1);
    $('#rps-next').onclick = () => go(idx + 1);
    $$('.rps-dot', host).forEach((b) => { b.onclick = () => go(Number(b.dataset.i)); });
    host._go = go;
  };

  render();

  // 键盘翻页：只在研究方案页生效，切走之后要解绑，否则会去操作别的页面
  const onKey = (e) => {
    if (!document.body.contains(host)) {
      document.removeEventListener('keydown', onKey); return;
    }
    if (e.target && /INPUT|TEXTAREA|SELECT/.test(e.target.tagName)) return;
    if (e.key === 'ArrowLeft') host._go(idx - 1);
    if (e.key === 'ArrowRight') host._go(idx + 1);
  };
  document.addEventListener('keydown', onKey);
}
