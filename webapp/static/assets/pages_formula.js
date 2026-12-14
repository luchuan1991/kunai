/* 复方君臣佐使：方名查 HERB 组成，或直接贴药味；逐味给角色与依据。
 *
 * 角色是规则推断（剂量 > 组成顺序 > 药性相反 > 调和引经），不是文献标注——页面上写清楚。
 * TCMSP 面板里的「活性成分数」本机算不出（HERB 没有药材-成分关联表），故不设该栏。
 */
Pages.formula = function (view) {
  setTitle('复方君臣佐使', '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / 君臣佐使', 'tools');

  const S = { res: null, busy: false, man: null };

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px">'
    + '    <div class="row" style="gap:8px"><b style="font-size:17px">复方君臣佐使</b>'
    + '      <span class="badge" style="background:#EAF1FF;color:#2F80ED">本地规则 + HERB 方剂库</span></div>'
    + '    <button class="btn sm ghost" id="fm-back">← 返回分析工具</button>'
    + '  </div>'
    + '  <div class="sub" style="margin-top:10px;line-height:1.8">'
    + '    输方名（HERB 收录 6743 首）取组成，或直接贴药味（一行一味，可带剂量）。'
    + '    每味药给出性味归经与功效，并按剂量／组成顺序／药性相反／调和引经四条规则定位君臣佐使。'
    + '  </div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>复方名称</b><span class="sub" id="fm-hint">每次仅支持一个复方</span></div>'
    + '  <div class="dz-sug-wrap" style="margin-top:8px">'
    + '    <input id="fm-name" class="dz-input" autocomplete="off" maxlength="80"'
    + '      placeholder="例如：小柴胡汤、四君子汤、补阳还五汤">'
    + '    <div class="dz-sug" id="fm-sug" style="display:none"></div>'
    + '  </div>'
    + '  <div class="sub" style="margin-top:8px">或直接粘贴药味（带剂量更准）：'
    + '黄芪15g、当归10g、川芎10g、赤芍10g、地龙6g</div>'
    + '  <textarea id="fm-herbs" class="am-ta" spellcheck="false" style="min-height:64px"'
    + '    placeholder="黄芪15g、当归10g、川芎10g"></textarea>'
    + '  <div class="row" style="gap:10px;margin-top:8px">'
    + '    <button class="btn sm ghost" id="fm-check">校验输入</button>'
    + '    <div style="flex:1"></div>'
    + '    <span class="sub" id="fm-msg">先校验，再运行</span>'
    + '    <button class="btn" id="fm-go" disabled>立即开始</button>'
    + '  </div>'
    + '</div>'
    + '<div id="fm-result"></div>';

  $('#fm-back').onclick = () => { location.hash = '#/market?sec=analysis'; };

  let timer = null;
  $('#fm-name').oninput = () => {
    clearTimeout(timer);
    const q = $('#fm-name').value.trim();
    if (q.length < 2) { $('#fm-sug').style.display = 'none'; return; }
    timer = setTimeout(async () => {
      try {
        const r = await api('/api/tools/formula/search?q=' + encodeURIComponent(q));
        const box = $('#fm-sug');
        if (!r.hits || !r.hits.length) { box.style.display = 'none'; return; }
        box.innerHTML = r.hits.map((h) => '<div class="dz-item" data-h="' + esc(h.herbs) + '"'
          + ' data-n="' + esc(h.name) + '"><b>' + esc(h.name) + '</b><i>'
          + esc((h.herbs || '').split(',').length + ' 味') + '</i></div>').join('');
        box.style.display = '';
        box.querySelectorAll('.dz-item').forEach((el) => {
          el.onmousedown = (e) => {
            e.preventDefault();
            $('#fm-name').value = el.dataset.n;
            $('#fm-herbs').value = el.dataset.h;
            box.style.display = 'none';
            $('#fm-msg').textContent = '已从 HERB 取到组成，可直接运行';
            $('#fm-go').disabled = false;
          };
        });
      } catch (e) { /* 联想失败不影响手输 */ }
    }, 260);
  };

  $('#fm-check').onclick = async () => {
    const name = $('#fm-name').value.trim();
    const herbs = $('#fm-herbs').value.trim();
    if (!name && !herbs) { toast('方名和药味至少填一个', true); return; }
    try {
      const r = await api('/api/tools/formula/search?q=' + encodeURIComponent(name || ''));
      if (name && r.hits && r.hits.length) {
        const h = r.hits[0];
        $('#fm-herbs').value = $('#fm-herbs').value || h.herbs;
        $('#fm-msg').textContent = 'HERB 命中《' + h.name + '》：' + h.herbs.split(',').length
          + ' 味' + (h.syndrome ? ' · ' + h.syndrome : '');
        $('#fm-go').disabled = false;
      } else if (herbs) {
        $('#fm-msg').textContent = '未命中方名，将按粘贴的药味分析';
        $('#fm-go').disabled = false;
      } else {
        $('#fm-msg').textContent = 'HERB 没有这个方名，请直接贴药味';
        $('#fm-go').disabled = true;
      }
    } catch (e) { toast(e.message, true); }
  };

  const roleColor = { 君: '#C0392B', 臣: '#2F80ED', 佐: '#27AE60', 使: '#8E44AD' };

  const paint = (r) => {
    const cards = r.herbs.map((h) => '<div class="fm-card">'
      + '<div class="fm-h"><b>' + esc(h.name) + '</b>'
      + '<span class="fm-role" style="background:' + (roleColor[h.role] || '#64748b') + '">'
      + h.role + '</span></div>'
      + '<div class="fm-attr"><span>性味</span>' + esc([h.nature, h.flavor].filter(Boolean).join(' · ') || '—')
      + '</div>'
      + '<div class="fm-attr"><span>归经</span>' + esc(h.meridian || '—') + '</div>'
      + '<div class="fm-attr"><span>类别</span>' + esc(h.category || '—') + '</div>'
      + '<div class="fm-attr"><span>成分</span>'
      + (h.n_ingredients === null || h.n_ingredients === undefined ? '—'
        : h.n_ingredients + ' 个') + '</div>'
      + '<div class="fm-fn">' + esc(h.function || '（本地库与 HERB 均无功效描述）') + '</div>'
      + '<div class="fm-why">依据：' + esc(h.why) + (h.dose ? '（' + h.dose + ' g）' : '')
      + (/别名/.test(h.source || '') ? ' · 属性按别名归并' : '') + '</div>'
      + '</div>').join('');

    $('#fm-result').innerHTML = ''
      + '<div class="card tight" style="margin-top:12px">'
      + '  <div class="row spread"><b>' + esc(r.name)
      + (r.formula && r.formula.syndrome ? ' <span class="sub">' + esc(r.formula.syndrome) + '</span>' : '')
      + '</b><span class="sub">' + r.herbs.length + ' 味 · ' + esc(r.basis_cn) + '</span></div>'
      + (r.formula && r.formula.indication
        ? '<div class="sub" style="margin-top:4px">主治：' + esc(r.formula.indication) + '</div>' : '')
      + '  <div class="fm-grid">' + cards + '</div>'
      + '</div>'
      + '<div class="card tight" style="margin-top:12px">'
      + '  <b>图 2 方剂配伍分析</b>'
      + '  <div class="am-wrap" style="margin-top:8px"><table class="am-tab-tbl"><thead><tr>'
      + '<th><b>药味</b></th><th><b>角色</b></th><th><b>依据</b></th>'
      + '<th><b>性味</b></th><th><b>归经</b></th><th><b>类别</b></th>'
      + '</tr></thead><tbody>'
      + r.herbs.map((h) => '<tr><td class="am-sticky"><b>' + esc(h.name) + '</b></td>'
        + '<td style="color:' + (roleColor[h.role] || '#64748b') + ';font-weight:600">' + h.role + '</td>'
        + '<td style="white-space:normal">' + esc(h.why) + '</td>'
        + '<td>' + esc([h.nature, h.flavor].filter(Boolean).join(' · ') || '—') + '</td>'
        + '<td style="max-width:220px;white-space:normal">' + esc(h.meridian || '—') + '</td>'
        + '<td>' + esc(h.category || '—') + '</td></tr>').join('')
      + '</tbody></table></div>'
      + '  <div class="am-note" style="margin-top:10px">' + esc(r.conclusion) + '</div>'
      + '  <div class="am-src">' + esc(r.note) + '</div>'
      + '</div>';
  };

  $('#fm-go').onclick = async () => {
    if (S.busy) return;
    S.busy = true;
    const b = $('#fm-go'); b.disabled = true; b.textContent = '分析中…';
    try {
      const r = await api('/api/tools/formula/analyze', {
        method: 'POST',
        body: JSON.stringify({ name: $('#fm-name').value.trim(), herbs: $('#fm-herbs').value.trim() }),
      });
      S.res = r; paint(r);
      const el = $('#fm-result');
      el.scrollIntoView && el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (e) { toast(e.message, true); }
    finally { S.busy = false; b.textContent = '立即开始'; b.disabled = false; }
  };

  api('/api/tools/formula/fields').then((m) => { S.man = m; }).catch(() => {});

  analysisExample('fm', 'formula', (data) => {
    clearTimeout(timer);
    $('#fm-name').value = '';
    $('#fm-sug').style.display = 'none';
    $('#fm-herbs').value = data.herbs;
    $('#fm-msg').textContent = '已载入示例药味，可核对后运行';
    $('#fm-go').disabled = false;
  });
};
