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
    tab: 'dt', limit: 1000, picked: [],
    busy: false, res: null, resTab: null, sug: [],
  };

  const TABS = [
    ['dt', '疾病靶点', '疾病 → 靶点'],
    ['td', '靶点与疾病', '靶点 → 疾病'],
    ['ov', '交集检验', '成分靶点 ∩ 疾病靶点'],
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
    + '    支持中文和英文疾病名、基因符号及 Ensembl ID。关联评分表示数据库证据强度。'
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
      if (S.busy || S.tab === b.dataset.t) return;
      const keepSnapshot = example.isLocal() && S.tab !== 'td' && b.dataset.t !== 'td';
      if ((S.tab === 'td') !== (b.dataset.t === 'td')) S.picked = [];
      S.tab = b.dataset.t;
      if (S.tab === 'ov' || S.tab === 'ev') S.picked = S.picked.slice(0, 1);
      clearTimeout(sugTimer);
      S.sug = [];
      if (!keepSnapshot) example.clear();
      $('#dz-result').replaceChildren();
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
        + '  <b>成分靶点与疾病靶点的交集</b>'
        + '  <div class="sub">左边一个疾病，右边你自己的靶点表（一行一个，或逗号分隔）。'
        + '按基因符号去重后，用单侧超几何检验评估交集富集程度。</div>'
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
        + '  <details style="margin-top:12px"><summary style="cursor:pointer">背景基因集 · 默认使用 HGNC 蛋白编码基因，可自定义</summary>'
        + '    <label for="dz-background" class="sub">如果研究使用限定面板，请粘贴全部可测基因，每行一个或用逗号分隔。两组都将限定在此背景中。</label>'
        + '    <textarea id="dz-background" class="am-ta" style="min-height:88px" spellcheck="false" placeholder="留空使用默认背景"></textarea></details>'
        + '</div>'
        + '<div class="card tight" style="margin-top:12px"><b>疾病靶点范围</b>'
        + '  <div class="sub">按关联评分取前 N 条，再限定到所选背景。请根据研究设计预先确定范围。</div>'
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
        + '    <div><div class="dz-lb">指定靶点（最多 8 个，留空时按排名选取）</div>'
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
      + '示例可离线运行。查询其他疾病或靶点时，使用 Open Targets 在线接口。</span>'
      + '<button class="btn" id="dz-go">立即开始</button></div>';

    wirePanel();
  };

  const wirePanel = () => {
    // 模式卡片与页签联动
    view.querySelectorAll('.dz-mode').forEach((el) => {
      el.onclick = () => {
        view.querySelector('.dz-tab[data-t="' + el.dataset.m + '"]').click();
      };
    });
    view.querySelectorAll('.dz-limits button').forEach((b) => {
      b.onclick = () => {
        const host = b.parentElement;
        if (host.id !== 'dz-top') S.limit = Number(b.dataset.v);
        host.querySelectorAll('button').forEach((x) => x.classList.toggle('on', x === b));
        $('#dz-result').replaceChildren();
      };
    });
    view.querySelectorAll('#dz-targets, #dz-background').forEach((input) => {
      input.oninput = () => {
        $('#dz-result').replaceChildren();
        view.querySelectorAll('#dz-top button').forEach((b) => { b.disabled = !!input.value.trim(); });
      };
    });
    const inp = $('#dz-input');
    if (inp) {
      inp.oninput = () => {
        $('#dz-result').replaceChildren();
        sug(inp.value);
      };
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
    syncChips(false);
    $('#dz-go').onclick = run;
    api('/api/tools/disease-target/fields').then((m) => {
      const n = $('#dz-dictn');
      if (n) n.textContent = m.dict_size;
    }).catch(() => {});
  };

  /* ------------------------------------------------------------ 联想与选择 */

  let sugTimer = null;
  const hideSug = () => { const s = $('#dz-sug'); if (s) s.style.display = 'none'; };
  const sug = (q) => {
    clearTimeout(sugTimer);
    S.sug = [];
    hideSug();
    const input = $('#dz-input');
    if ((q || '').trim().length < 2) return;
    sugTimer = setTimeout(async () => {
      try {
        const kind = (S.tab === 'dt' || S.tab === 'ov' || S.tab === 'ev') ? 'disease' : 'target';
        const r = await api('/api/tools/disease-target/search?kind=' + kind
          + '&q=' + encodeURIComponent(q.trim()));
        if (!input.isConnected || input.value !== q) return;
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
    clearTimeout(sugTimer);
    if (S.tab === 'ov' || S.tab === 'ev') S.picked = [];
    if (S.picked.length >= 3) { toast('最多 3 个', true); return; }
    if (!S.picked.some((x) => x.toLowerCase() === name.toLowerCase())) S.picked.push(name);
    const inp = $('#dz-input');
    if (inp) inp.value = '';
    S.sug = []; hideSug(); syncChips();
  };

  const syncChips = (changed = true) => {
    if (changed) example.clear();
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
    if ($('#dz-input').value.trim()) {
      toast('请先按回车确认输入，或从联想列表中选择', true);
      return;
    }
    $('#dz-result').replaceChildren();
    const panel = $('#dz-panel');
    panel.inert = true;
    const snapshot = $('#dz-demo').parentElement.querySelector('input');
    snapshot.disabled = true;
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
            limit: S.limit, local_example: example.isLocal(),
          }),
        });
        if (!panel.isConnected) return;
        S.res = r; S.resTab = S.tab; paintResult();
      } else if (S.tab === 'ov') {
        const dis = S.picked[0];
        const txt = $('#dz-targets').value;
        if (!dis) { toast('请先选一个疾病', true); return; }
        if (!txt.trim()) { toast('请粘贴成分靶点', true); return; }
        S.busy = true; b.textContent = '计算交集…'; b.disabled = true;
        const r = await api('/api/tools/disease-target/overlap', {
          method: 'POST', body: JSON.stringify({ disease: dis, targets: txt, limit: S.limit,
            background: $('#dz-background').value, local_example: example.isLocal() }),
        });
        if (!panel.isConnected) return;
        S.res = r; S.resTab = 'ov'; paintResult();
      } else {
        const dis = S.picked[0];
        if (!dis) { toast('请先选一个疾病', true); return; }
        const raw = ($('#dz-targets') && $('#dz-targets').value) || '';
        const syms = [...new Set(raw.toUpperCase().split(/[\s,;，；]+/).filter(Boolean))];
        if (syms.length > 8) { toast('一次最多指定 8 个靶点', true); return; }
        const top = Number($('#dz-top').querySelector('button.on').dataset.v) || 10;
        S.busy = true; b.textContent = '取证据…'; b.disabled = true;
        const r = await api('/api/tools/disease-target/evidence', {
          method: 'POST', body: JSON.stringify({ disease: dis, symbols: syms, top, local_example: example.isLocal() }),
        });
        if (!panel.isConnected) return;
        S.res = r; S.resTab = 'ev'; paintResult();
      }
      $('#dz-result').scrollIntoView && $('#dz-result').scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (e) {
      if (!panel.isConnected) return;
      toast(e.message, true);
      const box = $('#dz-result');
      if (box) {
        const warn = document.createElement('div');
        warn.className = 'am-warn';
        warn.style.marginTop = '12px';
        warn.textContent = e.message;
        box.appendChild(warn);
      }
    } finally {
      panel.inert = false;
      snapshot.disabled = false;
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
        + '  <div class="row spread" style="margin-bottom:8px"><div><b>交集检验结果</b>'
        + '<div class="sub">' + esc(r.disease.name) + '（' + esc(r.disease.id) + '）</div></div>'
        + '  <button class="btn sm ghost" id="dz-csv">下载交集表</button></div>'
        + '  <div class="dz-stats">'
        + [['成分靶点', r.n_input, '背景内去重'],
          ['疾病靶点', r.n_disease, '背景内去重'],
          ['交集', r.n_shared, '共有基因'],
          ['期望交集', +r.expected.toPrecision(4), '随机抽取'],
          ['富集倍数', +r.fold.toPrecision(4) + '×', '观察值 / 期望值'],
          ['超几何 p', pTxt, '单侧 · 原始值']]
          .map((x) => '<div class="dz-stat"><b>' + esc(String(x[1])) + '</b>'
            + '<span>' + x[0] + '</span><small>' + x[2] + '</small></div>').join('')
        + '  </div>'
        + '<p class="sub">背景外排除成分靶点 ' + r.excluded_input.length + ' 个，疾病靶点 ' + r.excluded_disease + ' 个。'
        + (r.excluded_input.length ? '排除的输入为 ' + esc(r.excluded_input.slice(0, 30).join('、')) + (r.excluded_input.length > 30 ? ' 等' : '') : '') + '</p>'
        + (!r.n_shared ? '<p>当前范围内没有共同靶点。</p>' : '')
        + '  <div class="am-wrap" style="max-height:40vh"><table class="am-tab-tbl" style="width:100%"><thead><tr>'
        + '<th><b>#</b></th><th><b>基因符号</b></th><th><b>关联评分</b></th>'
        + '<th><b>靶点名称</b></th></tr></thead><tbody>'
        + r.rows.map((x, i) => '<tr><td>' + (i + 1) + '</td>'
          + '<td class="am-sticky"><b>' + esc(x.gene) + '</b></td>'
          + '<td>' + x.score.toFixed(4) + '</td><td style="white-space:normal;overflow-wrap:anywhere">' + esc(x.target_name) + '</td></tr>').join('')
        + '</tbody></table></div>'
        + '  <div class="am-src">' + esc(r.note) + '</div></div>';
      $('#dz-csv').onclick = () => dlCsv('疾病靶点交集',
        ['基因符号', '靶点ID', '靶点名称', '疾病关联评分', '疾病ID', '疾病名称', '数据来源', '条数上限',
          '背景', '背景数', '成分靶点数', '疾病靶点数', '交集数', '期望交集', '富集倍数', '单侧原始p', '排除成分数', '排除疾病靶点数'],
        (r.rows.length ? r.rows : [{}]).map((x) => [x.gene, x.target_id, x.target_name, x.score,
          r.disease.id, r.disease.name, r.source, r.limit || '全部', r.background, r.universe, r.n_input,
          r.n_disease, r.n_shared, r.expected, r.fold, r.p_value, r.excluded_input.length, r.excluded_disease]));
      return;
    }

    // 多源证据
    box.innerHTML = ''
      + '<div class="card tight" style="margin-top:4px">'
      + '  <div class="row spread" style="margin-bottom:8px"><div><b>多源证据拆分</b>'
      + '<div class="sub">' + esc(r.disease.name) + '（' + esc(r.disease.id) + '）· '
      + r.targets.length + ' 个靶点</div></div>'
      + '<button class="btn sm ghost" id="dz-csv">下载证据表</button></div>'
      + (!r.targets.length ? '<p>未检索到关联靶点。</p>' : '')
      + r.targets.map((t) => '<div class="dz-ev">'
        + '<div class="dz-ev-h"><b>' + esc(t.gene) + '</b>'
        + '<span class="sub">' + esc(t.target_name || '') + '</span>'
        + '<i>' + (t.score === null ? '未命中' : t.score.toFixed(4)) + '</i></div>'
        + (t.found
          ? '<div class="dz-bars">' + t.datasources.map((d) => ''
            + '<div class="dz-bar"><span>' + esc(d.label) + '</span>'
            + '<i style="width:' + (d.score * 100).toFixed(2) + '%"></i>'
            + '<small>' + d.score.toFixed(3) + '</small></div>').join('') + '</div>'
          : '<div class="sub">当前检索范围内未命中，无法据此排除关联。</div>')
        + '</div>').join('')
      + '  <div class="am-src">' + esc(r.note) + '</div></div>';
    $('#dz-csv').onclick = () => dlCsv('疾病靶点证据',
      ['疾病ID', '疾病名称', '靶点ID', '基因符号', '关联评分', '命中', '证据来源ID', '证据来源', '证据评分', '数据库'],
      r.targets.flatMap((t) => (t.datasources.length ? t.datasources : [{}]).map((d) =>
        [r.disease.id, r.disease.name, t.target_id, t.gene, t.score, t.found, d.id, d.label, d.score, r.source])));
  };

  const example = analysisExample('dz', 'disease-target', (data) => {
    clearTimeout(sugTimer);
    S.limit = 1000;
    S.sug = [];
    S.picked = S.tab === 'td' ? data.symbols : [data.name];
    paintPanel();
    if (S.tab === 'ov') $('#dz-targets').value = data.genes.join('\n');
  }, true);
  paintPanel();
};
