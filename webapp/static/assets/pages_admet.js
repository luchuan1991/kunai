/* 参数列表、默认选择与模型状态来自 ADME/t 字段清单。 */
Pages.admet = function (view) {
  setTitle('ADME/t 参数计算', '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / ADME/t', 'tools');

  const S = { tab: 'adme', sel: new Set(), man: null, res: null, running: false };

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px">'
    + '    <div class="row" style="gap:8px"><b style="font-size:17px">ADME/t 参数计算</b>'
    + '      <span class="badge" style="background:#EAF1FF;color:#2F80ED">本地计算</span></div>'
    + '    <button class="btn sm ghost" id="am-back">← 返回分析工具</button>'
    + '  </div>'
    + '  <div class="sub" style="margin-top:10px;line-height:1.8">'
    + '    <b>18 项本地出值</b>：分子描述符用 RDKit 计算（TPSA、可旋转键、LogS 与 TCMSP 示例输出逐值一致），'
    + '    血脑屏障、Caco-2、CYP 抑制提示、AMES / 致突变 / 致癌 / 肝毒性用公开规则判定；'
    + '    规则类给的是「检出 / 未检出」与命中的片段名，不是回归值。'
    + '    <b>13 项模型待训练</b>：口服生物利用度、半衰期、微粒体清除率、血浆蛋白结合、LogD、'
    + '    FASA- 与 5 项毒性终点需要标注数据训练——放入 ≥50 个带真值的分子即可本地训练，训完自动出值。'
    + '  </div>'
    + '  <div class="row" style="gap:16px;margin-top:10px;font-size:12.5px;color:#64748b">'
    + '    <span><i class="am-dot on"></i>本地出值</span>'
    + '    <span><i class="am-dot"></i>模型待训练</span>'
    + '    <span>单次最多 50 个分子</span>'
    + '  </div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <b>输入 SMILES</b>'
    + '  <div class="sub">每行一个；也可用英文「,」或「;」分隔（兼容中文「，」「；」）。'
    + '    粘贴后点「校验 SMILES」先确认格式。</div>'
    + '  <textarea id="am-ta" class="am-ta" spellcheck="false" '
    + '    placeholder="CCO&#10;CCN&#10;c1ccccc1"></textarea>'
    + '  <div class="row spread" style="margin-top:8px">'
    + '    <button class="btn sm" id="am-check">校验 SMILES</button>'
    + '    <span class="am-count" id="am-count">已识别 0 / 50</span>'
    + '  </div>'
    + '  <div id="am-check-out"></div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>选择计算字段</b>'
    + '    <span class="sub" id="am-sel">已选 0</span></div>'
    + '  <div class="am-tabs" id="am-tabs"></div>'
    + '  <div class="am-grid" id="am-fields"></div>'
    + '</div>'

    + '<div class="row spread" style="margin:14px 2px">'
    + '  <span class="sub" id="am-hint"></span>'
    + '  <button class="btn" id="am-go" disabled>立即开始</button>'
    + '</div>'
    + '<div id="am-result"></div>';

  const ta = $('#am-ta');
  const cnt = $('#am-count');

  /* ── 输入计数 ── */
  const parseInput = () => {
    const txt = ta.value || '';
    const parts = txt.split(/[\n\r,;，；、\t]+/).map((x) => x.trim()).filter(Boolean);
    return [...new Set(parts)];
  };
  const sync = () => {
    const n = parseInput().length;
    cnt.textContent = '已识别 ' + n + ' / 50';
    cnt.style.color = n > 50 ? '#E5484D' : '';
    $('#am-go').disabled = n === 0 || n > 50 || S.running;
    return n;
  };
  ta.addEventListener('input', () => { sync(); $('#am-check-out').innerHTML = ''; });

  /* ── 字段清单 ── */
  const paintTabs = () => {
    const gs = (S.man && S.man.groups) || [];
    $('#am-tabs').innerHTML = gs.map((g) => {
      const inGroup = (S.man.fields || []).filter((f) => f.group === g.key);
      const usable = inGroup.filter(f => ['rdkit', 'rule'].includes(f.src) || S.man.trained?.[f.key]).length;
      return '<button class="am-tab' + (S.tab === g.key ? ' on' : '') + '" data-g="' + g.key + '">'
        + esc(g.en) + '<small>' + esc(g.cn) + '</small>'
        + '<i>' + usable + '/' + inGroup.length + '</i></button>';
    }).join('');
    $$('#am-tabs .am-tab').forEach((b) => {
      b.onclick = () => { S.tab = b.dataset.g; paintTabs(); paintFields(); };
    });
  };

  const paintFields = () => {
    const list = ((S.man && S.man.fields) || []).filter((f) => f.group === S.tab);
    $('#am-fields').innerHTML = list.map((f) => {
      const on = S.sel.has(f.key);
      const pend = f.src === 'pending';
      const trained = (S.man && S.man.trained && S.man.trained[f.key]) ? S.man.trained[f.key] : null;
      let tag = f.src === 'rule' ? '本地规则' : '本地可算';
      if (pend) tag = '模型待训练';
      if (trained) tag = trained.n ? '已训练 n=' + trained.n : '本地模型';
      if (f.src === 'model' && !trained) tag = '模型不可用';
      return '<div class="am-field' + (on ? ' on' : '') + (pend ? ' pend' : '') + '"'
        + ' data-k="' + f.key + '"' + (pend ? ' data-pend="1"' : '') + '>'
        + '<input type="checkbox"' + (on ? ' checked' : '') + ' tabindex="-1">'
        + '<span class="am-f-en">' + esc(f.en) + '</span>'
        + '<span class="am-f-cn">' + esc(f.cn) + '</span>'
        + '<span class="am-f-src">' + esc(tag) + '</span>'
        + '</div>';
    }).join('');
    $$('#am-fields .am-field').forEach((el) => {
      el.onclick = (e) => {
        if (e.target.tagName === 'INPUT') return;   // 勾选框自身不重复处理
        const k = el.dataset.k;
        if (el.dataset.pend && !S.sel.has(k) && !S.pendWarned) {
          S.pendWarned = true;
          toast('该字段模型尚未训练，结果列会显示「待训练」；'
            + '放入 ≥50 个标注分子训练后自动出值');
        }
        if (S.sel.has(k)) S.sel.delete(k); else S.sel.add(k);
        paintFields();
        syncSel();
      };
    });
    syncSel();
  };

  const syncSel = () => {
    $('#am-sel').textContent = '已选 ' + S.sel.size + ' / ' + (S.man?.total ?? 0);
  };

  /* ── 校验 ── */
  $('#am-check').onclick = async () => {
    const smis = parseInput();
    if (!smis.length) { toast('请先填入 SMILES', true); return; }
    const out = $('#am-check-out');
    out.innerHTML = '<div class="sub" style="margin-top:10px">校验中…</div>';
    try {
      // 借后端解析一次：能解析的分子才有 InChIKey，比前端正则靠得住
      const r = await api('/api/tools/admet', { method: 'POST', body: JSON.stringify({ smiles: smis.join('\n'), fields: ['mw'] }) });
      const bad = r.rows.filter((x) => x.status !== 'ok');
      out.innerHTML = '<div class="am-chk">'
        + '<b>' + r.n_ok + ' / ' + r.n_total + '</b> 个可解析'
        + (bad.length ? '；<span style="color:#C0392B">' + bad.length + ' 个失败：</span>'
          + bad.map((x) => '<code>' + esc(x.input) + '</code>').join(' ') : '')
        + '</div>';
    } catch (err) {
      out.innerHTML = '<div class="am-chk" style="color:#C0392B">' + esc(err.message) + '</div>';
    }
  };

  /* ── 计算 ── */
  const fmt = (v) => {
    if (v === null || v === undefined) return '—';
    if (typeof v === 'number') return Number.isInteger(v) ? String(v) : String(+v.toFixed(4));
    return String(v);
  };

  const paintResult = (r) => {
    const cols = r.columns;
    const head = '<tr>' + cols.map((c) => '<th><b>' + esc(c.label) + '</b>'
      + (c.cn ? '<small>' + esc(c.cn) + '</small>' : '')
      + (c.src === 'pending' ? '<i class="am-th-mark">待训练</i>' : '')
      + (c.src === 'model' ? '<i class="am-th-mark">本地模型</i>' : '')
      + (c.src === 'rule' ? '<i class="am-th-mark">规则</i>' : '') + '</th>').join('') + '</tr>';
    const body = r.rows.map((row) => {
      const bad = row.status !== 'ok';
      return '<tr' + (bad ? ' class="am-bad"' : '') + '>'
        + cols.map((c, i) => {
          let v = row[c.key];
          let cls = '';
          if (bad && i > 0 && c.key !== 'canonical') v = i === 1 ? '解析失败' : '—';
          else if (c.src === 'pending' && (v === null || v === undefined)) {
            v = '待训练';
            cls = ' class="am-pend"';
          }
          return '<td' + (i === 0 ? ' class="am-sticky"' : '') + cls + '>'
            + esc(fmt(v)) + '</td>';
        }).join('') + '</tr>';
    }).join('');

    const warn = (r.warnings || []).map((w) => '<div class="am-warn">' + esc(w) + '</div>').join('');
    $('#am-result').innerHTML = ''
      + '<div class="card tight" style="margin-top:4px">'
      + '  <div class="row spread" style="margin-bottom:10px">'
      + '    <b>计算结果 <span class="sub">' + r.n_ok + ' 个分子 · ' + r.local_keys.length
      + ' 项本地值</span></b>'
      + '    <div class="row" style="gap:8px">'
      + '      <button class="btn sm ghost" id="am-csv">下载 CSV</button>'
      + '    </div>'
      + '  </div>'
      + warn
      + (r.notes?.herg ? '<div class="am-note">' + esc(r.notes.herg) + '</div>' : '')
      + (r.pending_keys.length ? '<div class="am-note">本次勾选中有 ' + r.pending_keys.length
        + ' 项模型待训练（表头标「待训练」），这些列显示为占位。'
        + '<button class="lnk-todo" id="am-more">怎么训练 →</button></div>' : '')
      + '  <div class="am-wrap"><table class="am-tab-tbl"><thead>' + head + '</thead><tbody>'
      + body + '</tbody></table></div>'
      + '  <div class="am-src">参考来源：RDKit 描述符（MW/TPSA/RBN/HBD/HBA/AlogP/QED）'
      + ' · ESOL 水溶性（Delaney 2004）· BRENK 毒性片段与 PAINS 干扰片段（RDKit FilterCatalog）'
      + ' · BBB 为经验规则（TPSA/LogP/MW/HBD），非 BOILED-Egg 模型</div>'
      + '</div>';

    $('#am-csv').onclick = () => {
      const lines = [cols.map((c) => c.label).join(',')];
      r.rows.forEach((row) => {
        lines.push(cols.map((c) => {
          const v = fmt(row[c.key]).replace(/"/g, '""');
          return /[,"\n]/.test(v) ? '"' + v + '"' : v;
        }).join(','));
      });
      const blob = new Blob(['\uFEFF' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'ADMEt_参数计算_' + new Date().toISOString().slice(0, 10) + '.csv';
      a.click();
      URL.revokeObjectURL(a.href);
    };
    const more = $('#am-more');
    if (more) more.onclick = () => {
      window.prompt('本地训练（把标注表准备好后执行，训练完刷新本页即可出值）：\n\n'
        + 'python -m app.admet_train train --csv 标注表.csv --target ob\n'
        + 'python -m app.admet_train status\n\n'
        + 'CSV 格式：第一列 SMILES，第二列真值（列名与字段同名更省事）。至少 50 行。', '');
    };
  };

  $('#am-go').onclick = async () => {
    const smis = parseInput();
    if (!smis.length) { toast('请先填入 SMILES', true); return; }
    if (!S.sel.size) { toast('至少勾选一个字段', true); return; }
    const btn = $('#am-go');
    S.running = true; btn.disabled = true; btn.textContent = '计算中…';
    try {
      const r = await api('/api/tools/admet', {
        method: 'POST', body: JSON.stringify({ smiles: smis.join('\n'), fields: [...S.sel] }),
      });
      S.res = r;
      paintResult(r);
      $('#am-result').scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (err) {
      toast(err.message, true);
    } finally {
      S.running = false; btn.textContent = '立即开始'; sync();
    }
  };

  $('#am-back').onclick = () => { location.hash = '#/market?sec=analysis'; };

  /* ── 初始化 ── */
  api('/api/tools/admet/fields').then((m) => {
    S.man = m;
    (m.default || []).forEach((k) => S.sel.add(k));
    paintTabs(); paintFields(); sync();
    $('#am-hint').textContent = '默认已勾选 ' + S.sel.size + ' 项本地可算字段';
  }).catch((e) => {
    view.insertAdjacentHTML('beforeend',
      '<div class="empty">字段清单载入失败：' + esc(e.message) + '</div>');
  });
};
