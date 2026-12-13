/* 疾病-靶点预测：本地跑 Open Targets Platform v4，四个页签对应四件事。
 *
 * 靶点与疾病 / 疾病靶点 = 两个方向的双向检索（面板上的两个 radio 就是这两种模式）；
 * 关联预测 = 自己的成分靶点与疾病靶点取交集 + 超几何检验（网络药理学的核心一步）；
 * 多源证据 = 把同一对疾病-靶点的分数按证据类型拆开（遗传、表达、文献、通路、已知药物…）。
 *
 * 三条诚实边界写进界面：CTD 全库 3.25 GB 未做离线初始化、TTD 需学术授权、score 是
 * Open Targets 的 overall association score 而不是「预测概率」。
 */
Pages.disease = function (view) {
  setTitle('疾病-靶点预测', '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / 疾病-靶点', 'tools');

  const S = {
    tab: 'dt', limit: 1000, picked: [], taPicked: [],
    status: null, busy: false, res: null, resTab: null, sug: [],
  };

  const TABS = [
    ['dt', '疾病靶点', '疾病 → 靶点'],
    ['td', '靶点与疾病', '靶点 → 疾病'],
    ['ov', '关联预测', '成分靶点 ∩ 疾病靶点'],
    ['ev', '多源证据', '一对多关系按证据拆分'],
  ];

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px">'
    + '    <div class="row" style="gap:8px"><b style="font-size:17px">疾病-靶点预测</b>'
    + '      <span class="badge" style="background:#EAF1FF;color:#2F80ED">Open Targets v4 本地分析</span></div>'
    + '    <button class="btn sm ghost" id="dz-back">← 返回分析工具</button>'
    + '  </div>'
    + '  <div class="sub" style="margin-top:10px;line-height:1.8">'
    + '    疾病名先做标准化：中文经内置词典转英文，再按同义词扩展命中 Open Targets 的标准实体'
    + '（MONDO / EFO），然后取该实体的全部关联靶点，汇总去重。'
    + '    靶点侧支持基因符号或 Ensembl ID，三个以内可作为一个集合一起查。'
    + '  </div>'
    + '  <div class="dz-tabs">' + TABS.map((t) => ''
      + '<button class="dz-tab' + (t[0] === 'dt' ? ' on' : '') + '" data-t="' + t[0] + '">'
      + '<b>' + t[1] + '</b><small>' + t[2] + '</small></button>').join('') + '</div>'
    + '</div>'

    + '<div id="dz-panel"></div>'
    + '<div id="dz-result"></div>';

  $('#dz-back').onclick = () => { location.hash = '#/market?sec=analysis'; };
  view.querySelectorAll('.dz-tab').forEach((b) => {
    b.onclick = () => {
      S.tab = b.dataset.t;
      view.querySelectorAll('.dz-tab').forEach((x) => x.classList.toggle('on', x === b));
      paintPanel();
    };
  });

  /* ------------------------------------------------------------ 输入面板 */

  const chipHtml = (arr, kind) => arr.map((v, i) => ''
    + '<span class="dz-chip">' + esc(v)
    + '<i data-kind="' + kind + '" data-i="' + i + '">×</i></span>').join('');

  const limitHtml = () => '<div class="dz-limits">'
    + [1000, 2000, 5000, 0].map((v) => '<button data-v="' + v + '"'
      + (v === S.limit ? ' class="on"' : '') + '>' + (v || '无限制') + '</button>').join('')
    + '</div>';

  const paintPanel = () => {
    const tab = S.tab;
    const modeCard = (id, title, hint, on) => ''
      + '<label class="dz-mode' + (on ? ' on' : '') + '" data-m="' + id + '">'
      + '<span class="dz-radio"></span><span><b>' + title + '</b><small>' + hint + '</small></span></label>';

    let body = '';
    if (tab === 'dt' || tab === 'td') {
      body = ''
        + '<div class="card tight" style="margin-top:12px">'
        + '  <b>预测模式</b>'
        + '  <div class="dz-modes">'
        + modeCard('dt', '疾病 → 靶点', '输入至多 3 个标准疾病名，分别预测关联靶点', tab === 'dt')
        + modeCard('td', '靶点 → 疾病', '输入至多 3 个靶点作为一个集合，共同预测关联疾病', tab === 'td')
        + '  </div>'
        + '</div>'
        + '<div class="card tight" style="margin-top:12px">'
        + '  <div class="row spread"><b>' + (tab === 'dt' ? '疾病名称' : '靶点符号') + '</b>'
        + '    <span class="sub" id="dz-count">已选 0 / 3</span></div>'
        + '  <div class="dz-sug-wrap">'
        + '    <input id="dz-input" class="dz-input" autocomplete="off" spellcheck="false"'
        + '      placeholder="' + (tab === 'dt'
          ? '搜索疾病，如 动脉粥样硬化 / atherosclerosis / diabetic nephropathy'
          : '搜索靶点，如 PPARG / TNF / ENSG00000132170') + '">'
        + '    <div class="dz-sug" id="dz-sug" style="display:none"></div>'
        + '  </div>'
        + '  <div class="dz-chips" id="dz-chips"></div>'
        + '  <div class="sub" style="margin-top:6px">'
        + (tab === 'dt'
          ? '中文名查内置词典（<b id="dz-dictn">—</b> 条），没收录的直接输英文；回车或点联想项加入。'
          : '基因符号按 HGNC 写法；Ensembl ID 直接以 ENSG 开头。')
        + '  </div>'
        + '</div>'
        + '<div class="card tight" style="margin-top:12px">'
        + '  <b>返回数量上限</b>'
        + '  <div class="sub" style="color:#C0392B">数量上限为单次输出限制，实际数量可能更低，以实际返回为准</div>'
        + limitHtml()
        + '</div>';
    } else if (tab === 'ov') {
      body = ''
        + '<div class="card tight" style="margin-top:12px">'
        + '  <b>关联预测：成分靶点 ∩ 疾病靶点</b>'
        + '  <div class="sub">左边一个疾病，右边你自己的靶点表（一行一个，或逗号分隔）。'
        + '输出交集、期望值、倍数与超几何 p 值——交集是不是「撞上的」，看这个 p。</div>'
        + '  <div class="dz-ov">'
        + '    <div><div class="dz-lb">疾病</div>'
        + '      <div class="dz-sug-wrap"><input id="dz-input" class="dz-input" autocomplete="off"'
        + '        placeholder="如 动脉粥样硬化 / atherosclerosis"><div class="dz-sug" id="dz-sug"'
        + '        style="display:none"></div></div>'
        + '      <div class="dz-chips" id="dz-chips"></div></div>'
        + '    <div><div class="dz-lb">成分靶点（可粘贴表格的一列）</div>'
        + '      <textarea id="dz-targets" class="am-ta" style="min-height:112px" spellcheck="false"'
        + '        placeholder="PPARG&#10;TNF&#10;IL6&#10;VEGFA"></textarea></div>'
        + '  </div>'
        + '</div>'
        + '<div class="card tight" style="margin-top:12px"><b>疾病靶点取多少</b>'
        + '  <div class="sub">取前 N 个关联靶点作为疾病侧集合，N 越大检验越保守</div>'
        + limitHtml() + '</div>';
    } else {
      body = ''
        + '<div class="card tight" style="margin-top:12px">'
        + '  <b>多源证据</b>'
        + '  <div class="sub">同一对疾病-靶点，Open Targets 会按证据类型分别给分'
        + '（遗传关联、表达、文献、通路、已知药物、动物模型…）。'
        + '留空靶点则自动取该疾病关联度最高的若干个。</div>'
        + '  <div class="dz-sug-wrap"><input id="dz-input" class="dz-input" autocomplete="off"'
        + '    placeholder="如 动脉粥样硬化 / atherosclerosis"><div class="dz-sug" id="dz-sug"'
        + '    style="display:none"></div></div>'
        + '  <div class="dz-chips" id="dz-chips"></div>'
        + '  <div class="dz-ov" style="margin-top:10px">'
        + '    <div><div class="dz-lb">指定靶点（可留空）</div>'
        + '      <input id="dz-targets" class="dz-input" placeholder="PPARG, PCSK9, TNF"></div>'
        + '    <div><div class="dz-lb">取前几个靶点</div>'
        + '      <div class="dz-limits" id="dz-top">'
        + [5, 10, 15, 20].map((v) => '<button data-v="' + v + '"'
          + (v === 10 ? ' class="on"' : '') + '>' + v + '</button>').join('')
        + '      </div></div>'
        + '  </div>'
        + '</div>';
    }

    $('#dz-panel').innerHTML = body
      + '<div class="row spread" style="margin:14px 2px">'
      + '<span class="sub" id="dz-status">'
      + (S.status === null ? '正在检测 Open Targets 接口…'
        : (S.status.ok ? '<span class="dz-ok">●</span> 预测服务可用'
          : '<span class="dz-bad">●</span> ' + esc(S.status.msg))) + '</span>'
      + '<button class="btn" id="dz-go">立即开始</button></div>';

    wirePanel();
  };

  const wirePanel = () => {
    // 模式卡片与页签联动
    view.querySelectorAll('.dz-mode').forEach((el) => {
      el.onclick = () => {
        S.tab = el.dataset.m;
        view.querySelectorAll('.dz-tab').forEach((x) => x.classList.toggle('on', x.dataset.t === S.tab));
        paintPanel();
      };
    });
    view.querySelectorAll('.dz-limits button').forEach((b) => {
      b.onclick = () => {
        const host = b.parentElement;
        if (host.id === 'dz-top') {
          host.querySelectorAll('button').forEach((x) => x.classList.toggle('on', x === b));
        } else {
          S.limit = Number(b.dataset.v);
          host.querySelectorAll('button').forEach((x) => x.classList.toggle('on', x === b));
        }
      };
    });
    const inp = $('#dz-input');
    if (inp) {
      inp.oninput = () => sug(inp.value);
      inp.onkeydown = (e) => {
        if (e.key === 'Enter') {
          e.preventDefault();
          if (S.sug.length) pick(S.sug[0].name);
          else pick(inp.value.trim());
        }
        if (e.key === 'Backspace' && !inp.value && S.picked.length) {
          S.picked.pop(); syncChips();
        }
      };
      inp.onblur = () => setTimeout(() => hideSug(), 160);
    }
    syncChips();
    $('#dz-go').onclick = run;
    api('/api/tools/disease-target/fields').then((m) => {
      const n = $('#dz-dictn');
      if (n) n.textContent = m.dict_size;
    }).catch(() => {});
    if (!S.status) {
      api('/api/tools/disease-target/status').then((s) => {
        S.status = s;
        const el = $('#dz-status');
        if (el) el.innerHTML = s.ok ? '<span class="dz-ok">●</span> 预测服务可用'
          : '<span class="dz-bad">●</span> ' + esc(s.msg);
      }).catch((e) => {
        S.status = { ok: false, msg: e.message };
      });
    }
  };

  /* ------------------------------------------------------------ 联想与选择 */

  let sugTimer = null;
  const hideSug = () => { const s = $('#dz-sug'); if (s) s.style.display = 'none'; };
  const sug = (q) => {
    clearTimeout(sugTimer);
    if ((q || '').trim().length < 2) { S.sug = []; hideSug(); return; }
    sugTimer = setTimeout(async () => {
      try {
        const kind = (S.tab === 'dt' || S.tab === 'ov' || S.tab === 'ev') ? 'disease' : 'target';
        const r = await api('/api/tools/disease-target/search?kind=' + kind
          + '&q=' + encodeURIComponent(q.trim()));
        S.sug = r.hits || [];
        const box = $('#dz-sug');
        if (!box) return;
        if (!S.sug.length) { box.style.display = 'none'; return; }
        box.innerHTML = S.sug.map((h) => '<div class="dz-item" data-n="' + esc(h.name) + '">'
          + '<b>' + esc(h.name) + '</b><i>' + esc(h.id) + '</i></div>').join('');
        box.style.display = '';
        box.querySelectorAll('.dz-item').forEach((el) => {
          el.onmousedown = (e) => { e.preventDefault(); pick(el.dataset.n); };
        });
      } catch (e) { /* 联想失败不影响手输 */ }
    }, 260);
  };

  const pick = (name) => {
    name = (name || '').trim();
    if (!name) return;
    if (S.picked.length >= 3) { toast('最多 3 个', true); return; }
    if (!S.picked.some((x) => x.toLowerCase() === name.toLowerCase())) S.picked.push(name);
    const inp = $('#dz-input');
    if (inp) inp.value = '';
    S.sug = []; hideSug(); syncChips();
  };

  const syncChips = () => {
    const host = $('#dz-chips');
    if (host) host.innerHTML = chipHtml(S.picked, 'picked');
    const c = $('#dz-count');
    if (c) c.textContent = '已选 ' + S.picked.length + ' / 3';
    if (host) host.querySelectorAll('i').forEach((x) => {
      x.onclick = () => { S.picked.splice(Number(x.dataset.i), 1); syncChips(); };
    });
  };

  /* ------------------------------------------------------------ 执行 */

  const run = async () => {
    if (S.busy) return;
    const b = $('#dz-go');
    try {
      if (S.tab === 'dt' || S.tab === 'td') {
        if (!S.picked.length) { toast('请先选择至少 1 个' + (S.tab === 'dt' ? '疾病' : '靶点'), true); return; }
        S.busy = true; b.textContent = '查询 Open Targets…'; b.disabled = true;
        const r = await api('/api/tools/disease-target', {
          method: 'POST',
          body: JSON.stringify({
            mode: S.tab === 'dt' ? 'disease_to_targets' : 'targets_to_diseases',
            names: S.tab === 'dt' ? S.picked : [],
            symbols: S.tab === 'td' ? S.picked : [],
            limit: S.limit,
          }),
        });
        S.res = r; S.resTab = S.tab; paintResult();
      } else if (S.tab === 'ov') {
        const dis = S.picked[0];
        const txt = $('#dz-targets').value;
        if (!dis) { toast('请先选一个疾病', true); return; }
        if (!txt.trim()) { toast('请粘贴成分靶点', true); return; }
        S.busy = true; b.textContent = '计算交集…'; b.disabled = true;
        const r = await api('/api/tools/disease-target/overlap', {
          method: 'POST', body: JSON.stringify({ disease: dis, targets: txt, limit: S.limit || 5000 }),
        });
        S.res = r; S.resTab = 'ov'; paintResult();
      } else {
        const dis = S.picked[0];
        if (!dis) { toast('请先选一个疾病', true); return; }
        const raw = ($('#dz-targets') && $('#dz-targets').value) || '';
        const syms = raw.split(/[\s,;]+/).filter(Boolean).slice(0, 8);
        const top = Number($('#dz-top').querySelector('button.on').dataset.v) || 10;
        S.busy = true; b.textContent = '取证据…'; b.disabled = true;
        const r = await api('/api/tools/disease-target/evidence', {
          method: 'POST', body: JSON.stringify({ disease: dis, symbols: syms, top }),
        });
        S.res = r; S.resTab = 'ev'; paintResult();
      }
      $('#dz-result').scrollIntoView && $('#dz-result').scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (e) {
      toast(e.message, true);
      const box = $('#dz-result');
      // 只追加提示，不覆盖已经画出来的结果（查询失败时旧表还能看）
      if (box) {
        const warn = document.createElement('div');
        warn.className = 'am-warn';
        warn.style.marginTop = '12px';
        warn.textContent = e.message;
        box.appendChild(warn);
      }
    } finally {
      S.busy = false;
      if (b) { b.textContent = '立即开始'; b.disabled = false; }
    }
  };

  /* ------------------------------------------------------------ 结果 */

  const dlCsv = (name, head, rows) => {
    const lines = [head.join(',')];
    rows.forEach((r) => lines.push(r.map((v) => {
      const s = String(v === undefined || v === null ? '' : v).replace(/"/g, '""');
      return /[,"\n]/.test(s) ? '"' + s + '"' : s;
    }).join(',')));
    const blob = new Blob(['\uFEFF' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = name + '_' + new Date().toISOString().slice(0, 10) + '.csv';
    a.click(); URL.revokeObjectURL(a.href);
  };

  const failStrip = (r) => (r.failed && r.failed.length
    ? '<div class="am-warn">' + r.failed.map((f) => esc(f.input + '：' + f.error)).join('<br>') + '</div>'
    : '');

  const paintResult = () => {
    const r = S.res;
    const box = $('#dz-result');
    if (!r) { box.innerHTML = ''; return; }

    if (S.resTab === 'dt') {
      const rows = r.rows;
      const shown = rows.slice(0, 500);
      box.innerHTML = ''
        + '<div class="card tight" style="margin-top:4px">'
        + '  <div class="row spread" style="margin-bottom:8px">'
        + '    <b>疾病相关靶点预测结果汇总 <span class="sub">'
        + r.resolved.length + ' 个疾病命中 · 库内共 ' + r.n_tables + ' 条 · 去重后 ' + r.n_rows + ' 个靶点'
        + '</span></b>'
        + '    <button class="btn sm ghost" id="dz-csv">下载表 1</button></div>'
        + failStrip(r)
        + '  <div class="dz-resolved">' + r.resolved.map((d) => ''
          + '<span class="dz-rs"><b>' + esc(d.name) + '</b><small>' + esc(d.id)
          + ' · 输入「' + esc(d.input) + '」· ' + esc(d.via) + '</small></span>').join('') + '</div>'
        + '  <div class="am-wrap" style="max-height:46vh"><table class="am-tab-tbl"><thead><tr>'
        + '<th><b>#</b></th><th><b>靶点 ID</b><small>Ensembl</small></th>'
        + '<th><b>基因符号</b></th><th><b>靶点名称</b></th>'
        + '<th><b>关联评分</b><small>overall association</small></th>'
        + '<th><b>命中疾病数</b></th></tr></thead><tbody>'
        + shown.map((x, i) => '<tr><td>' + (i + 1) + '</td>'
          + '<td class="mono" style="font-size:11px;color:#64748b">' + esc(x.target_id) + '</td>'
          + '<td class="am-sticky"><b>' + esc(x.gene) + '</b></td>'
          + '<td style="max-width:280px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap"'
          + ' title="' + esc(x.target_name) + '">' + esc(x.target_name) + '</td>'
          + '<td><b>' + x.score.toFixed(4) + '</b></td>'
          + '<td>' + (x.hits || []).length + '</td></tr>').join('')
        + '</tbody></table></div>'
        + (rows.length > shown.length
          ? '<div class="sub" style="margin-top:6px">表格只渲染前 ' + shown.length
            + ' 行，完整 ' + rows.length + ' 行请下载 CSV。</div>' : '')
        + '  <div class="am-src">' + esc(r.note) + '</div>'
        + '</div>'
        + '<div class="card tight" style="margin-top:12px"><b>按输入疾病拆开看</b>'
        + r.per_disease.map((p) => '<div class="dz-per"><div class="dz-per-h">'
          + '<b>' + esc(p.disease.name) + '</b><span class="sub">库内 ' + p.count
          + ' 个关联靶点，本次取前 ' + p.kept + '</span></div>'
          + '<div class="dz-mini">' + p.rows.slice(0, 12).map((x) => '<span>'
            + esc(x.gene) + '<i>' + x.score.toFixed(3) + '</i></span>').join('') + '</div></div>').join('')
        + '</div>';

      $('#dz-csv').onclick = () => dlCsv('疾病相关靶点汇总',
        ['靶点ID', '基因符号', '靶点名称', '关联评分', '命中疾病数', '命中疾病'],
        rows.map((x) => [x.target_id, x.gene, x.target_name, x.score,
          (x.hits || []).length, (x.hits || []).join('；')]));
      return;
    }

    if (S.resTab === 'td') {
      const rows = r.rows;
      const shown = rows.slice(0, 500);
      box.innerHTML = ''
        + '<div class="card tight" style="margin-top:4px">'
        + '  <div class="row spread" style="margin-bottom:8px">'
        + '    <b>靶点关联疾病结果汇总 <span class="sub">' + r.resolved.length
        + ' 个靶点命中 · 库内共 ' + r.n_tables + ' 条 · 去重后 ' + r.n_rows + ' 个疾病</span></b>'
        + '    <button class="btn sm ghost" id="dz-csv">下载表 2</button></div>'
        + failStrip(r)
        + '  <div class="dz-resolved">' + r.resolved.map((t) => ''
          + '<span class="dz-rs"><b>' + esc(t.approvedSymbol) + '</b><small>' + esc(t.id)
          + ' · ' + esc(t.approvedName || '') + '</small></span>').join('') + '</div>'
        + '  <div class="am-wrap" style="max-height:46vh"><table class="am-tab-tbl"><thead><tr>'
        + '<th><b>#</b></th><th><b>疾病 ID</b></th><th><b>疾病名称</b></th>'
        + '<th><b>关联评分</b></th><th><b>命中靶点数</b></th><th><b>命中靶点</b></th>'
        + '</tr></thead><tbody>'
        + shown.map((x, i) => '<tr><td>' + (i + 1) + '</td>'
          + '<td class="mono" style="font-size:11px;color:#64748b">' + esc(x.disease_id) + '</td>'
          + '<td class="am-sticky">' + esc(x.disease) + '</td>'
          + '<td><b>' + x.score.toFixed(4) + '</b></td>'
          + '<td>' + (x.hits || []).length + '</td>'
          + '<td style="color:#475569">' + esc((x.hits || []).join('、')) + '</td></tr>').join('')
        + '</tbody></table></div>'
        + (rows.length > shown.length ? '<div class="sub" style="margin-top:6px">只渲染前 '
          + shown.length + ' 行，完整 ' + rows.length + ' 行请下载 CSV。</div>' : '')
        + '  <div class="am-src">' + esc(r.note) + '</div></div>';
      $('#dz-csv').onclick = () => dlCsv('靶点关联疾病汇总',
        ['疾病ID', '疾病名称', '关联评分', '命中靶点数', '命中靶点'],
        rows.map((x) => [x.disease_id, x.disease, x.score, (x.hits || []).length,
          (x.hits || []).join('；')]));
      return;
    }

    if (S.resTab === 'ov') {
      const p = r.p_value;
      const pTxt = p < 1e-300 ? '<1e-300' : (p < 0.001 ? p.toExponential(2) : p.toFixed(4));
      box.innerHTML = ''
        + '<div class="card tight" style="margin-top:4px">'
        + '  <div class="row spread" style="margin-bottom:8px"><b>关联预测结果'
        + '<span class="sub">疾病 ' + esc(r.disease.name) + '（' + esc(r.disease.id) + '）</span></b>'
        + '  <button class="btn sm ghost" id="dz-csv">下载交集表</button></div>'
        + '  <div class="dz-stats">'
        + [['成分靶点', r.n_input, '你给的集合'],
          ['疾病靶点', r.n_disease, '库内取前 ' + r.n_disease],
          ['交集', r.n_shared, '两边都有的'],
          ['期望交集', r.expected, '随机情况下的期望'],
          ['倍数', r.fold + '×', '高于随机'],
          ['超几何 p', pTxt, p < 0.05 ? '显著' : '不显著']]
          .map((x) => '<div class="dz-stat"><b>' + esc(String(x[1])) + '</b>'
            + '<span>' + x[0] + '</span><small>' + x[2] + '</small></div>').join('')
        + '  </div>'
        + '  <div class="am-wrap" style="max-height:40vh"><table class="am-tab-tbl"><thead><tr>'
        + '<th><b>#</b></th><th><b>基因符号</b></th><th><b>靶点名称</b></th>'
        + '<th><b>疾病关联评分</b></th></tr></thead><tbody>'
        + r.rows.map((x, i) => '<tr><td>' + (i + 1) + '</td>'
          + '<td class="am-sticky"><b>' + esc(x.gene) + '</b></td>'
          + '<td>' + esc(x.target_name) + '</td><td>' + x.score.toFixed(4) + '</td></tr>').join('')
        + '</tbody></table></div>'
        + '  <div class="am-src">' + esc(r.note) + '</div></div>';
      $('#dz-csv').onclick = () => dlCsv('疾病靶点交集',
        ['基因符号', '靶点ID', '靶点名称', '疾病关联评分'],
        r.rows.map((x) => [x.gene, x.target_id, x.target_name, x.score]));
      return;
    }

    // 多源证据
    box.innerHTML = ''
      + '<div class="card tight" style="margin-top:4px">'
      + '  <div class="row spread" style="margin-bottom:8px"><b>多源证据拆分'
      + '<span class="sub">' + esc(r.disease.name) + '（' + esc(r.disease.id) + '）· '
      + r.targets.length + ' 个靶点</span></b></div>'
      + r.targets.map((t) => '<div class="dz-ev">'
        + '<div class="dz-ev-h"><b>' + esc(t.gene) + '</b>'
        + '<span class="sub">' + esc(t.target_name || '') + '</span>'
        + '<i>' + (t.score === null ? '未命中' : t.score.toFixed(4)) + '</i></div>'
        + (t.found
          ? '<div class="dz-bars">' + t.datasources.map((d) => ''
            + '<div class="dz-bar"><span>' + esc(d.label) + '</span>'
            + '<i style="width:' + Math.max(2, Math.round(d.score * 100)) + '%"></i>'
            + '<small>' + d.score.toFixed(3) + '</small></div>').join('') + '</div>'
          : '<div class="sub">该靶点的关联疾病前 500 名里没有此病，说明两者的关联很弱或不成立。</div>')
        + '</div>').join('')
      + '  <div class="am-src">' + esc(r.note) + '</div></div>';
  };

  paintPanel();
};
