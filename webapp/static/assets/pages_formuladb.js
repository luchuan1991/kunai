/* 方剂检索与挖掘：检索 / 自拟方分析 / 证候预测 / 配伍统计 / 组方模拟 / 药理解析。
 *
 * 检索源是两库合一：HERB 6,262 首（有证候字段）+ 本地古籍方书 77,400 首（有出处与功效）。
 * 本地那批没有证候字段，所以只参与检索、相似方、配伍与模拟，不参与贝叶斯训练——
 * 这一点在「自拟方预测」的 note 里写明了。
 */
Pages.formuladb = function (view) {
  setTitle('方剂检索与挖掘', '<a href="#/">概览</a> / <a href="#/datasets?sec=local">数据集</a> / 方剂检索与挖掘', 'tools');

  const S = { tab: 'search', res: null, busy: false, man: null, page: 1 };

  const TABS = [
    ['search', '方剂检索', '方名 / 药味 / 证候 / 主治'],
    ['ana', '自拟方分析', '药性统计 / 药对 / 子方 / 相似方'],
    ['pred', '自拟方预测', '证候与主治概率'],
    ['compat', '配伍统计', '药 → 病 / 病 → 药'],
    ['sim', '模拟生成', '蒙特卡洛组方'],
    ['pharma', '药理解析', '成分 / 属性 / ADMET 提示'],
  ];

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px">'
    + '    <div class="row" style="gap:8px"><b style="font-size:17px">方剂检索与挖掘</b>'
    + '      <span class="badge" id="fd-badge" style="background:#EAF1FF;color:#2F80ED">两库合并检索</span></div>'
    + '    <button class="btn sm ghost" id="fd-back">← 返回数据集</button>'
    + '  </div>'
    + '  <div class="sub" style="margin-top:10px;line-height:1.8">'
    + '    检索源两库合一：HERB 方剂库（带证候）+ 本地古籍方书（带出处与功效）。'
    + '先检索（方名 / 药味 / 证候 / 主治 / 出处），再对选中的方做自拟方统计、证候预测、'
    + '药—病配伍统计、组方模拟与成分-靶点药理解析。'
    + '  </div>'
    + '  <div class="cs-tabs">' + TABS.map((t) => '<button class="cs-tab'
      + (t[0] === 'search' ? ' on' : '') + '" data-t="' + t[0] + '">'
      + '<b>' + t[1] + '</b><small>' + t[2] + '</small></button>').join('') + '</div>'
    + '</div>'
    + '<div id="fd-panel"></div>'
    + '<div id="fd-result"></div>';

  $('#fd-back').onclick = () => { location.hash = '#/datasets?sec=local'; };
  view.querySelectorAll('.cs-tab').forEach((b) => {
    b.onclick = () => {
      S.tab = b.dataset.t;
      view.querySelectorAll('.cs-tab').forEach((x) => x.classList.toggle('on', x === b));
      $('#fd-result').innerHTML = '';
      paintPanel();
    };
  });

  const paintPanel = () => {
    const p = {
      search: '<div class="row spread"><b>方剂检索</b><span class="sub">输入即联想，可叠加筛选项</span></div>'
        + '<div class="dz-sug-wrap" style="margin-top:8px">'
        + '<input id="fd-q" class="dz-input" autocomplete="off" placeholder="方名 / 药味 / 证候 / 主治，例如 四君子">'
        + '<div class="dz-sug" id="fd-sug" style="display:none"></div></div>'
        + '<div class="row" style="gap:8px;margin-top:10px;flex-wrap:wrap">'
        + '<input id="fd-herb" class="dz-input" style="max-width:150px;height:34px" placeholder="含某味药">'
        + '<input id="fd-syn" class="dz-input" style="max-width:180px;height:34px" placeholder="证候/主治关键词">'
        + '<select id="fd-lib" class="dt-in" style="max-width:170px;height:34px"></select>'
        + '<select id="fd-cat" class="dt-in" style="max-width:190px;height:34px"></select>'
        + '<select id="fd-src" class="dt-in" style="max-width:190px;height:34px"></select>'
        + '</div>',
      ana: '<div class="row spread"><b>自拟方组成</b><span class="sub">顿号/逗号/换行分隔，可带剂量</span></div>'
        + '<textarea id="fd-herbs" class="am-ta" spellcheck="false" style="min-height:80px"'
        + ' placeholder="黄芪、当归、川芎、赤芍、地龙、桃仁、红花"></textarea>',
      pred: '<div class="row spread"><b>待预测的自拟方</b><span class="sub">用「是否含某味药」预测证候</span></div>'
        + '<textarea id="fd-herbs" class="am-ta" spellcheck="false" style="min-height:80px"'
        + ' placeholder="黄芪、当归、川芎、赤芍、地龙、桃仁、红花"></textarea>',
      compat: '<div class="row spread"><b>配伍统计</b><span class="sub">两边填一边：给药看主治，给病看药</span></div>'
        + '<div class="dz-ov" style="margin-top:8px">'
        + '<div><div class="dz-lb">药味（2–8 味，可留空）</div>'
        + '<input id="fd-drugs" class="dz-input" placeholder="黄芪、当归"></div>'
        + '<div><div class="dz-lb">疾病 / 证候 / 方名关键词（可留空）</div>'
        + '<input id="fd-target" class="dz-input" placeholder="气虚血瘀"></div></div>',
      pharma: '<div class="row spread"><b>药理解析</b><span class="sub">依赖药材-成分映射（目前覆盖有限）</span></div>'
        + '<textarea id="fd-herbs" class="am-ta" spellcheck="false" style="min-height:70px"'
        + ' placeholder="麻黄、陈皮、白术"></textarea>',
      sim: '<div class="row spread"><b>模拟生成</b><span class="sub">按子集用药概率密度抽样</span></div>'
        + '<div class="row" style="gap:10px;margin-top:8px;flex-wrap:wrap">'
        + '<input id="fd-theme" class="dz-input" style="max-width:260px;height:34px"'
        + ' placeholder="主题关键词：补益 / 活血 / 气虚（可空）">'
        + '<span class="sub">生成数量</span><input id="fd-n" class="cs-num" value="10">'
        + '<span class="sub">每方药味</span><input id="fd-k" class="cs-num" value="8">'
        + '<span class="sub">随机种子</span><input id="fd-seed" class="cs-num" value="0"></div>',
    }[S.tab];
    $('#fd-panel').innerHTML = '<div class="card tight" style="margin-top:12px">' + p + '</div>'
      + '<div class="row spread" style="margin:14px 2px">'
      + '<span class="sub" id="fd-status"></span>'
      + '<button class="btn" id="fd-go">立即开始</button></div>';
    $('#fd-go').onclick = run;
    const q = $('#fd-q');
    if (q) {
      let t = null;
      q.oninput = () => {
        clearTimeout(t);
        const v = q.value.trim();
        if (!v) { $('#fd-sug').style.display = 'none'; return; }
        t = setTimeout(async () => {
          try {
            const r = await api('/api/tools/formula-db/suggest?q=' + encodeURIComponent(v));
            const box = $('#fd-sug');
            if (!r.hits.length) { box.style.display = 'none'; return; }
            box.innerHTML = r.hits.map((h) => '<div class="dz-item" data-n="' + esc(h.name) + '">'
              + '<b>' + esc(h.name) + '</b><i>' + esc(h.where) + ' · ' + h.herbs.length + ' 味 · '
              + esc(h.lib === '本地方剂库' ? '本地' : (h.lib || '')) + '</i></div>').join('');
            box.style.display = '';
            box.querySelectorAll('.dz-item').forEach((el) => {
              el.onmousedown = (e) => {
                e.preventDefault();
                q.value = el.dataset.n;
                box.style.display = 'none';
                S.page = 1;
                $('#fd-go').click();
              };
            });
          } catch (e) { /* 联想失败不影响检索 */ }
        }, 240);
      };
    }
    if (S.man) {
      $('#fd-status').textContent = '库内 ' + S.man.n_formula.toLocaleString() + ' 首 · 建库 '
        + S.man.built;
      const b = $('#fd-badge');
      if (b) b.textContent = 'HERB ' + (S.man.n_herb || 0).toLocaleString()
        + ' + 本地 ' + (S.man.n_local || 0).toLocaleString() + ' 首';
    }
  };

  const num = (id, d) => {
    const el = $('#' + id);
    const v = el ? parseFloat(el.value) : NaN;
    return Number.isFinite(v) ? v : d;
  };

  const bars = (list, unit) => list.map((x) => '<div class="cs-bar" style="grid-template-columns:96px 1fr 76px">'
    + '<span>' + esc(x.name || x.pair) + '</span>'
    + '<i style="width:' + Math.max(4, Math.min(100, (x.n / (list[0].n || 1)) * 100)) + '%"></i>'
    + '<small>' + x.n + (unit || '') + '</small></div>').join('');

  const paintAna = (r) => {
    $('#fd-result').innerHTML = '<div class="card tight" style="margin-top:4px">'
      + '<div class="cs-kpi" style="grid-template-columns:repeat(4,1fr)">'
      + [['药味', r.n_herbs], ['含全方的方剂', r.n_contains], ['相似方（≥15%）', r.similar.length],
        ['子方剂', r.sub_formulas.length]]
        .map((x) => '<div class="cs-k"><b>' + x[1] + '</b><span>' + x[0] + '</span></div>').join('')
      + '</div>'
      + '<div class="cs-cols"><div>'
      + '<div class="cs-h">药性</div>' + bars(r.nature, ' 味')
      + '<div class="cs-h" style="margin-top:10px">归经</div>' + bars(r.meridian, ' 味')
      + '<div class="cs-h" style="margin-top:10px">功效类别</div>' + bars(r.category, ' 味')
      + '</div><div>'
      + '<div class="cs-h">相似方（Jaccard）</div>'
      + r.similar.map((x) => '<div class="cs-cm" style="background:#fff">'
        + '<b>' + esc(x.name) + ' · ' + x.similarity + '%</b>'
        + '<span>' + esc(x.herbs.join('、')) + (x.syndrome ? ' ｜ ' + esc(x.syndrome) : '')
        + (x.lib ? ' ｜' + esc(x.lib === '本地方剂库' ? '本地' : x.lib) : '')
        + ' ｜共享 ' + x.shared + ' 味</span></div>').join('')
      + '<div class="cs-h" style="margin-top:10px">本方包含的成方（子方剂）</div>'
      + (r.sub_formulas.length
        ? r.sub_formulas.map((x) => '<div class="cs-cm" style="background:#fff">'
          + '<b>' + esc(x.name) + '</b><span>' + esc(x.herbs.join('、'))
          + (x.lib ? ' ｜' + esc(x.lib === '本地方剂库' ? '本地' : x.lib) : '') + '</span></div>').join('')
        : '<div class="sub">库里没有只由这些药组成的方</div>')
      + '</div></div>'
      + (Object.keys(r.aliased || {}).length
        ? '<div class="sub" style="margin-top:8px">别名归并：'
          + Object.entries(r.aliased).map(([k, v]) => esc(k + '→' + v)).join('、') + '</div>' : '')
      + (r.missing.length ? '<div class="am-warn" style="margin-top:10px">本地中药库未收录：'
        + esc(r.missing.join('、')) + '（这些药的性味归经无法统计）</div>' : '')
      + '<div class="am-src">' + esc(r.note) + '</div></div>';
  };

  /* 预测结果：证候与治法两个通道分开画。
   *
   * 为什么必须分开：库里的「证候」字段混着证候（气血两虚证）与治法（补气养血），
   * 后端已按权威词表分桶。画在同一组柱子里，用户会以为「补气养血」也是一个证候。
   */
  const predBars = (rows, color) => rows.map((x) => '<div class="cs-bar" style="grid-template-columns:220px 1fr 60px">'
    + '<span title="训练 ' + x.n_train + ' 例 · 覆盖率 ' + x.coverage + '">' + esc(x.label) + '</span>'
    + '<i style="width:' + Math.max(3, x.posterior) + '%' + (color ? ';background:' + color : '') + '"></i>'
    + '<small>' + x.posterior + '%</small></div>').join('')
    || '<div class="sub">该通道无可用类别</div>';

  const paintPred = (r) => {
    const ch = r.channels || {};
    const syn = ch['证候'] || { rows: [], n_classes: 0, hit1: 0, hit3: 0 };
    const ther = ch['治法'] || { rows: [], n_classes: 0, hit1: 0, hit3: 0 };
    const bd = r.label_breakdown || {};
    const bdLine = Object.keys(bd).map((k) =>
      k + ' ' + bd[k].labels + ' 类 / ' + bd[k].pairs + ' 条').join(' · ');

    $('#fd-result').innerHTML = '<div class="card tight" style="margin-top:4px">'
      + '<div class="cs-h"><b>证候</b> <span class="sub">' + syn.n_classes + ' 个类别 · 留一法 hit@1 '
      + syn.hit1 + '% / hit@3 ' + syn.hit3 + '%</span></div>'
      + predBars(syn.rows)
      + '<div class="cs-h" style="margin-top:14px"><b>治法</b> <span class="sub">'
      + ther.n_classes + ' 个治法单元 · hit@1 ' + ther.hit1 + '% / hit@3 ' + ther.hit3
      + '%（普通 NB ' + (ther.hit1_plain || 0) + '% / ' + (ther.hit3_plain || 0) + '%）</span></div>'
      + predBars(ther.rows, '#F2994A')
      + '<div class="am-note" style="margin-top:12px">'
      + '<b>标签分桶</b>：' + esc(bdLine) + '<br>' + esc((r.vocab || {}).note || '') + '</div>'
      + '<div class="am-note" style="margin-top:8px">' + esc(r.note) + '</div>'
      + '<div class="am-src">' + esc(r.unavailable) + '</div></div>';
  };

  const paintCompat = (r) => {
    const left = r.mode === 'drugs→targets'
      ? '<div class="cs-h">这些药常用于（' + r.n_formulas + ' 首方）</div>'
        + bars(r.syndrome, ' 首') + '<div class="cs-h" style="margin-top:10px">常见配伍药对</div>'
        + bars(r.pairs, ' 次')
      : '<div class="cs-h">与「' + esc(r.target) + '」相关的方（' + r.n_formulas + ' 首）常用药</div>'
        + bars(r.herbs, ' 首') + '<div class="cs-h" style="margin-top:10px">常见药对</div>'
        + bars(r.pairs, ' 次');
    $('#fd-result').innerHTML = '<div class="card tight" style="margin-top:4px">'
      + left + '<div class="am-src">' + esc(r.note) + '</div></div>';
  };

  const paintSim = (r) => {
    $('#fd-result').innerHTML = '<div class="card tight" style="margin-top:4px">'
      + '<div class="row spread"><b>模拟生成 <span class="sub">' + esc(r.subset)
      + ' · 候选药 ' + r.n_herbs_available + ' 味</span></b></div>'
      + '<div class="cs-h" style="margin-top:8px">用药概率密度（前 15）</div>'
      + bars(r.density.map((x) => ({ name: x.herb, n: x.p })), '%')
      + '<div class="cs-h" style="margin-top:12px">生成的方剂</div>'
      + r.formulas.map((f, i) => '<div class="cs-cm" style="background:#fff">'
        + '<b>模拟方 ' + (i + 1) + ' · ' + f.length + ' 味</b><span>'
        + esc(f.join('、')) + '</span></div>').join('')
      + '<div class="am-src">' + esc(r.note) + '</div></div>';
  };

  const paintSearch = (r) => {
    const fill = (id, list) => {
      const el = $('#' + id);
      if (!el || el.dataset.filled) return;
      el.innerHTML = '<option value="">全部</option>'
        + (list || []).map((x) => '<option value="' + esc(x) + '">' + esc(x) + '</option>').join('');
      el.dataset.filled = '1';
    };
    fill('fd-cat', (r.facets || {}).category);
    fill('fd-src', (r.facets || {}).source);
    const libEl = $('#fd-lib');
    if (libEl && !libEl.dataset.filled) {
      libEl.innerHTML = '<option value="">全部来源</option>'
        + ((r.facets || {}).lib || []).map((x) => '<option value="' + x.key + '">'
          + esc(x.name) + '（' + x.n.toLocaleString() + ' 首）</option>').join('');
      libEl.dataset.filled = '1';
    }
    const pages = Math.max(1, Math.ceil(r.total / r.size));
    $('#fd-result').innerHTML = '<div class="card tight" style="margin-top:4px">'
      + '<div class="row spread"><b>命中 ' + r.total.toLocaleString() + ' 首方 <span class="sub">'
      + 'HERB ' + (r.n_herb || 0).toLocaleString() + ' · 本地 '
      + (r.n_local || 0).toLocaleString() + ' ｜第 ' + r.page + ' / ' + pages + ' 页</span></b>'
      + '<span class="sub"><button class="btn sm ghost" id="fd-prev">上一页</button>'
      + '<button class="btn sm ghost" id="fd-next">下一页</button></span></div>'
      + '<div class="am-wrap" style="max-height:56vh;margin-top:8px">'
      + '<table class="am-tab-tbl"><thead><tr><th><b>方名</b></th><th><b>库</b></th><th><b>组成</b></th>'
      + '<th><b>证候</b></th><th><b>主治/功效</b></th><th><b>出处</b></th></tr></thead><tbody>'
      + r.rows.map((x) => '<tr><td class="am-sticky"><b>' + esc(x.name) + '</b></td>'
        + '<td><span class="fd-lib ' + (x.lib === '本地方剂库' ? 'loc' : 'hb') + '">'
        + esc(x.lib || '—') + '</span></td>'
        + '<td style="max-width:300px;white-space:normal">' + esc(x.herbs.join('、')) + '</td>'
        + '<td style="max-width:200px;white-space:normal">' + esc(x.syndrome || '—') + '</td>'
        + '<td style="max-width:240px;white-space:normal;color:#64748b">' + esc(x.indication || '—') + '</td>'
        + '<td style="color:#94a3b8;font-size:11px">' + esc(x.source || '—') + '</td></tr>').join('')
      + '</tbody></table></div>'
      + '<div class="am-src">' + esc(r.note) + '</div></div>';
    $('#fd-prev').onclick = () => { if (S.page > 1) { S.page--; $('#fd-go').click(); } };
    $('#fd-next').onclick = () => { if (S.page < pages) { S.page++; $('#fd-go').click(); } };

    // 导出当前这批筛选结果。方剂没有稳定数字主键，选中导出按方名走，
    // 所以这里只提供"按筛选导出"——给一个"选中"按钮却按名字匹配同名方，
    // 反而会导出用户没勾的那一首。
    if (window.Exporter && $('#fd-xp')) {
      Exporter.mount($('#fd-xp'), {
        resource: 'formula',
        query: {
          q: $('#fd-q').value.trim(), herb: $('#fd-herb').value.trim(),
          syndrome: $('#fd-syn').value.trim(), category: $('#fd-cat').value,
          source: $('#fd-src').value, lib: ($('#fd-lib') || {}).value || '',
        },
        selected: [],
      });
    }
  };

  const paintPharma = (r) => {
    $('#fd-result').innerHTML = '<div class="card tight" style="margin-top:4px">'
      + '<div class="cs-kpi" style="grid-template-columns:repeat(5,1fr)">'
      + [['药材', r.n_herbs], ['成分条目', r.n_ingredients], ['OB≥30 成分', r.n_active],
        ['去重靶点', r.n_targets || 0], ['毒性提示', r.n_toxic_hint]]
        .map((x) => '<div class="cs-k"><b>' + x[1] + '</b><span>' + x[0] + '</span></div>').join('')
      + '</div>'
      + r.rows.map((h) => '<div class="cs-cm" style="background:#fff">'
        + '<b>' + esc(h.herb) + ' · ' + h.n_ingredients + ' 个成分（OB≥30: ' + h.n_ob30
        + '，DL≥0.18: ' + h.n_dl018 + '，靶点: ' + h.n_targets + '）</b>'
        + '<div class="am-wrap" style="margin-top:6px"><table class="am-tab-tbl"><thead><tr>'
        + '<th><b>成分</b></th><th><b>OB%</b></th><th><b>DL</b></th><th><b>MW</b></th>'
        + '<th><b>logP</b></th><th><b>靶点</b><small>个 / 示例</small></th>'
        + '<th><b>Ames</b></th><th><b>CYP3A4</b></th><th><b>hERG</b></th>'
        + '</tr></thead><tbody>'
        + h.rows.map((x) => '<tr><td class="am-sticky" style="max-width:220px">' + esc(x.name) + '</td>'
          + '<td>' + (x.ob === null ? '—' : x.ob.toFixed(1)) + '</td>'
          + '<td>' + (x.dl === null ? '—' : x.dl) + '</td>'
          + '<td>' + (x.mw === null ? '—' : x.mw) + '</td>'
          + '<td>' + (x.logp === null ? '—' : x.logp) + '</td>'
          + '<td style="max-width:230px;white-space:normal;color:#64748b;font-size:11px">'
          + (x.n_targets || 0) + ' · ' + esc((x.targets || '').slice(0, 42)) + '</td>'
          + '<td style="color:' + (/检出/.test(x.ames || '') && !/未检出/.test(x.ames || '')
            ? '#C0392B' : '#64748b') + '">' + esc(x.ames || '—') + '</td>'
          + '<td style="color:#64748b">' + esc(x.cyp3a4 || '—') + '</td>'
          + '<td style="color:#64748b">' + esc(x.hERG || '—') + '</td></tr>').join('')
        + '</tbody></table></div></div>').join('')
      + (r.missing.length ? '<div class="am-warn" style="margin-top:10px">映射未覆盖：'
        + esc(r.missing.join('、')) + '</div>' : '')
      + '<div class="am-note" style="margin-top:10px">映射覆盖：' + esc(r.coverage.n_herbs)
      + ' 味药材 / ' + esc(r.coverage.n_links) + ' 条成分关系（'
      + esc((r.coverage.sources || []).map((x) => x.file).join('、')) + '）。'
      + '要做全品种，把 TCMSP 单味药导出放进 data/herb/mapping/ 即可。</div>'
      + '<div class="am-src">' + esc(r.note) + '</div></div>';
  };

  // 请求序号代替 busy 锁：首屏那次「全库」请求可能还没回来，
  // 用户输入条件再点检索时不能被 busy 早退挡掉（否则界面上一直是全库结果）。
  let seq = 0;

  const run = async () => {
    const my = ++seq;
    S.busy = true;
    const b = $('#fd-go'); b.disabled = true; b.textContent = '计算中…';
    try {
      let r;
      if (S.tab === 'search') {
        r = await api('/api/tools/formula-db/search?' + new URLSearchParams({
          q: $('#fd-q').value.trim(), herb: $('#fd-herb').value.trim(),
          syndrome: $('#fd-syn').value.trim(), category: $('#fd-cat').value,
          source: $('#fd-src').value, lib: ($('#fd-lib') || {}).value || '',
          page: String(S.page), size: '20',
        }).toString());
        if (my !== seq) return;
        paintSearch(r);
      } else if (S.tab === 'pharma') {
        const herbs = ($('#fd-herbs').value || '').trim();
        if (!herbs) { toast('请填药味', true); return; }
        r = await api('/api/tools/formula-db/pharma', {
          method: 'POST', body: JSON.stringify({ herbs }),
        });
        paintPharma(r);
      } else if (S.tab === 'ana' || S.tab === 'pred') {
        const herbs = ($('#fd-herbs').value || '').trim();
        if (!herbs) { toast('请填药味', true); return; }
        r = await api(S.tab === 'ana' ? '/api/tools/formula-db/analyze'
          : '/api/tools/formula-db/predict', {
          method: 'POST', body: JSON.stringify({ herbs }),
        });
        (S.tab === 'ana' ? paintAna : paintPred)(r);
      } else if (S.tab === 'compat') {
        r = await api('/api/tools/formula-db/compat', {
          method: 'POST',
          body: JSON.stringify({ drugs: $('#fd-drugs').value.trim(),
            target: $('#fd-target').value.trim(), min_support: 3 }),
        });
        paintCompat(r);
      } else {
        r = await api('/api/tools/formula-db/simulate', {
          method: 'POST',
          body: JSON.stringify({
            theme: $('#fd-theme').value.trim(), n_formula: num('fd-n', 10),
            n_herb: num('fd-k', 8), seed: num('fd-seed', 0),
          }),
        });
        paintSim(r);
      }
      S.res = r;
    } catch (e) { toast(e.message, true); }
    finally {
      if (my === seq) {
        S.busy = false;
        const btn = $('#fd-go');
        if (btn) { btn.disabled = false; btn.textContent = '立即开始'; }
      }
    }
  };

  api('/api/tools/formula-db/fields').then((m) => {
    S.man = m;
    const b = $('#fd-badge');
    if (b) {
      b.textContent = 'HERB ' + (m.n_herb || 0).toLocaleString()
        + ' + 本地 ' + (m.n_local || 0).toLocaleString() + ' 首';
    }
    paintPanel();
    // 进页面就把全库摊开（空条件 = 全部），否则用户看到的是空面板，
    // 会以为「83,662 首」不存在。延到下一拍，等面板画完再点。
    if (S.tab === 'search') {
      setTimeout(() => { const b = $('#fd-go'); if (b) b.click(); }, 60);
    }
  }).catch(() => paintPanel());
};
