/* PBPK-lite 药代动力学：四房室灌注限速 + well-stirred 肝清除，本地跑。
 *
 * 与 TCMSP 面板的区别写在页面上：他们是 PK-Sim + OSPSuite-R 的器官级 PBPK，
 * 本机没有授权也没有 R，这里是四房室版本；PPB / HLM / Kp 三项是经验估算，
 * 结果用于同一批化合物横向比较，不当成人体实测预测。
 */
Pages.pbpk = function (view) {
  setTitle('PBPK 药代动力学', '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / PBPK', 'tools');

  const S = { res: null, busy: false, man: null, route: 'oral' };

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px">'
    + '    <div class="row" style="gap:8px"><b style="font-size:17px">PBPK 药代动力学模拟</b>'
    + '      <span class="badge" style="background:#EAF1FF;color:#2F80ED">四房室 · 本地求解</span></div>'
    + '    <button class="btn sm ghost" id="pk-back">← 返回分析工具</button>'
    + '  </div>'
    + '  <div class="sub" style="margin-top:10px;line-height:1.8">'
    + '    输入 SMILES（≤50 个），由分子量与 logP 推出 fu、Kp 与 HLM 内在清除率，'
    + '经 well-stirred 肝模型换算肝清除，再在四房室（血浆 / 肝 / 肾 / 其余）里积分 24 h，'
    + '给出 Cmax、Tmax、AUC、t½、CL、Vss 与浓度-时间曲线。'
    + '  </div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>输入 SMILES</b><span class="sub" id="pk-count">已识别 0 / 50</span></div>'
    + '  <div class="sub">每行一个；也可用逗号、分号（含中文）分隔。先点「校验 SMILES」确认格式。</div>'
    + '  <textarea id="pk-smi" class="am-ta" spellcheck="false" placeholder="CC(=O)Nc1ccc(O)cc1&#10;Cn1c(=O)c2c(ncn2C)n(C)c1=O"></textarea>'
    + '  <div class="row" style="gap:10px;margin-top:8px;flex-wrap:wrap">'
    + '    <button class="btn sm ghost" id="pk-val">校验 SMILES</button>'
    + '    <div style="flex:1"></div>'
    + '    <span class="sub">给药方式</span>'
    + '    <select class="dt-in" id="pk-route" style="width:120px;height:34px">'
    + '      <option value="oral">口服溶液</option><option value="bolus">静脉推注</option>'
    + '      <option value="infusion">静脉输注</option></select>'
    + '    <span class="sub">剂量 mg</span><input id="pk-dose" class="cs-num" value="10">'
    + '    <span class="sub">输注时长 h</span><input id="pk-tinf" class="cs-num" value="0.5">'
    + '  </div>'
    + '  <div id="pk-valbox"></div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <b>模型口径</b>'
    + '  <div class="am-note" id="pk-note" style="margin-top:8px"></div>'
    + '</div>'

    + '<div class="row spread" style="margin:14px 2px">'
    + '  <span class="sub" id="pk-status"></span>'
    + '  <button class="btn" id="pk-go" disabled>立即开始</button></div>'
    + '<div id="pk-result"></div>';

  const parseSmi = () => (($('#pk-smi').value || '')
    .split(/[\n\r,;，；\t]+/).map((x) => x.trim()).filter(Boolean))
    .filter((v, i, a) => a.indexOf(v) === i);

  const sync = () => {
    const n = parseSmi().length;
    $('#pk-count').textContent = '已识别 ' + n + ' / 50';
    $('#pk-go').disabled = n === 0 || S.busy;
    $('#pk-status').textContent = n > 50 ? '超过 50 个，只取前 50 个' : '';
  };

  $('#pk-smi').addEventListener('input', sync);
  $('#pk-back').onclick = () => { location.hash = '#/market?sec=analysis'; };
  $('#pk-route').onchange = (e) => {
    S.route = e.target.value;
    $('#pk-tinf').disabled = S.route !== 'infusion';
  };

  $('#pk-val').onclick = async () => {
    const smis = parseSmi();
    if (!smis.length) { toast('请先填 SMILES', true); return; }
    const b = $('#pk-val'); b.disabled = true; b.textContent = '校验中…';
    try {
      const r = await api('/api/tools/pbpk/validate', {
        method: 'POST', body: JSON.stringify({ smiles: smis.join('\n') }),
      });
      const bad = r.rows.filter((x) => !x.ok);
      $('#pk-valbox').innerHTML = '<div class="bl-val ' + (bad.length ? 'bad' : 'ok') + '">'
        + '<b>' + r.ok + ' / ' + r.count + ' 个可解析</b>'
        + (r.trimmed ? '<span>超过 50 个，已截断</span>' : '')
        + (bad.length ? '<span>' + bad.length + ' 个有问题</span>' : '') + '</div>'
        + (bad.length ? '<div class="am-warn" style="margin-top:8px">'
          + bad.map((x) => '第 ' + x.id + ' 个：' + esc(x.smiles.slice(0, 40)) + ' — '
            + esc(x.error)).join('<br>') + '</div>' : '');
    } catch (e) { toast(e.message, true); }
    finally { b.disabled = false; b.textContent = '校验 SMILES'; }
  };

  const paint = (r) => {
    const rows = r.rows;
    const body = rows.map((x) => '<tr' + (x.status !== 'succeeded' ? ' class="am-bad"' : '') + '>'
      + '<td>' + x.id + '</td>'
      + '<td class="am-sticky" style="max-width:230px" title="' + esc(x.smiles) + '">'
      + esc(x.smiles) + '</td>'
      + '<td>' + esc(x.formula || '—') + '</td>'
      + '<td>' + (x.status === 'succeeded' ? 'succeeded' : esc(x.error)) + '</td>'
      + '<td><b>' + (x.cmax === null ? '—' : x.cmax) + '</b></td>'
      + '<td>' + (x.tmax === null ? '—' : x.tmax) + '</td>'
      + '<td>' + (x.auc === null ? '—' : x.auc) + '</td>'
      + '<td>' + (x.half === null ? '—' : x.half) + '</td>'
      + '<td>' + (x.cl === null ? '—' : x.cl) + '</td>'
      + '<td>' + (x.vss === null ? '—' : x.vss) + '</td>'
      + '<td style="color:#94a3b8">' + (x.ppb === undefined ? '—' : x.ppb) + '</td>'
      + '<td style="color:#94a3b8">' + (x.clint === undefined ? '—' : x.clint) + '</td>'
      + '<td>' + (x.f_bio === null || x.f_bio === undefined ? '—' : x.f_bio + '%') + '</td></tr>').join('');

    const figs = rows.filter((x) => x.figure).map((x) => '<div class="scn-fig">'
      + '<div class="scn-fig-h">#' + x.id + ' ' + esc(x.formula) + ' 血浆浓度-时间（线性 / 半对数）</div>'
      + '<img src="/api/tools/pbpk/fig/' + encodeURIComponent(r.job) + '/'
      + encodeURIComponent(x.figure) + '" alt="pk"></div>').join('');

    $('#pk-result').innerHTML = ''
      + '<div class="card tight" style="margin-top:4px">'
      + '  <div class="row spread" style="margin-bottom:8px">'
      + '    <b>表 1 药代动力学参数 <span class="sub">' + r.route_cn + ' ' + r.dose_mg
      + ' mg · 0–' + r.t_end + ' h · ' + r.n_points + ' 点 · ' + r.n_ok + '/' + r.n_total
      + ' 个完成</span></b>'
      + '    <button class="btn sm ghost" id="pk-csv">下载 CSV</button></div>'
      + '  <div class="am-note">' + esc(r.note) + '</div>'
      + '  <div class="am-wrap" style="max-height:46vh"><table class="am-tab-tbl"><thead><tr>'
      + '<th><b>#</b></th><th><b>SMILES</b></th><th><b>分子式</b></th><th><b>状态</b></th>'
      + '<th><b>Cmax</b><small>µmol/L</small></th><th><b>Tmax</b><small>h</small></th>'
      + '<th><b>AUC</b><small>µmol·h/L</small></th><th><b>t½</b><small>h</small></th>'
      + '<th><b>CL</b><small>L/h</small></th><th><b>Vss</b><small>L</small></th>'
      + '<th><b>PPB</b><small>% 估算</small></th><th><b>CLint</b><small>µL/min/1e6</small></th>'
      + '<th><b>F</b><small>口服生物利用度</small></th>'
      + '</tr></thead><tbody>' + body + '</tbody></table></div>'
      + '<div class="am-src">Cmax / AUC 以血浆总浓度计（未乘游离分数）；CL 由剂量 ÷ AUC 反推，'
      + 'Vss 由 CL × t½ / ln2 估算。PPB 与 CLint 为 logP 经验估算值，列出来是为了让结果可追溯。</div>'
      + '</div>'
      + (r.all_figure ? '<div class="scn-fig"><div class="scn-fig-h">图 1 全部化合物浓度-时间（半对数）</div>'
        + '<img src="' + esc(r.all_figure) + '" alt="all"></div>' : '')
      + figs;

    $('#pk-csv').onclick = () => {
      const head = ['id', 'smiles', 'formula', 'status', 'Cmax_umol_L', 'Tmax_h',
        'AUC_umol_h_L', 't_half_h', 'CL_L_h', 'Vss_L', 'PPB_pct_est', 'CLint_uL_min_1e6',
        'F_pct'];
      const lines = [head.join(',')];
      rows.forEach((x) => lines.push([x.id, x.smiles, x.formula || '', x.status,
        x.cmax ?? '', x.tmax ?? '', x.auc ?? '', x.half ?? '', x.cl ?? '', x.vss ?? '',
        x.ppb ?? '', x.clint ?? '', x.f_bio ?? ''].map((v) => {
        const s = String(v).replace(/"/g, '""');
        return /[,"\n]/.test(s) ? '"' + s + '"' : s;
      }).join(',')));
      const blob = new Blob(['\uFEFF' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'pbpk_' + new Date().toISOString().slice(0, 10) + '.csv';
      a.click(); URL.revokeObjectURL(a.href);
    };
  };

  $('#pk-go').onclick = async () => {
    const smis = parseSmi();
    if (!smis.length) { toast('请填入 SMILES', true); return; }
    S.busy = true;
    const b = $('#pk-go'); b.textContent = '求解中…'; b.disabled = true;
    try {
      const r = await api('/api/tools/pbpk/run', {
        method: 'POST',
        body: JSON.stringify({
          smiles: smis.join('\n'),
          dose_mg: parseFloat($('#pk-dose').value) || 10,
          route: $('#pk-route').value,
          t_inf: parseFloat($('#pk-tinf').value) || 0.5,
        }),
      });
      S.res = r; paint(r);
      const el = $('#pk-result');
      el.scrollIntoView && el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (e) {
      toast(e.message, true);
      $('#pk-result').innerHTML = '<div class="card tight" style="margin-top:4px">'
        + '<div class="am-warn">' + esc(e.message) + '</div></div>';
    } finally { S.busy = false; b.textContent = '立即开始'; sync(); }
  };

  api('/api/tools/pbpk/fields').then((m) => {
    S.man = m;
    const p = m.physiology;
    $('#pk-note').innerHTML = '房室：血浆 ' + p.volumes_L.plasma + ' L、肝 ' + p.volumes_L.liver
      + ' L、肾 ' + p.volumes_L.kidney + ' L、其余 ' + p.volumes_L.rest.toFixed(1)
      + ' L；心输出量 ' + p.cardiac_output_L_h + ' L/h（ICRP 成年男性 70 kg）。<br>'
      + '<b>估算参数</b>：' + m.estimated.join('；') + '。<br>'
      + '<b>未接入</b>：' + esc(m.unavailable) + '。';
    $('#pk-tinf').disabled = true;
    sync();
  }).catch((e) => { toast(e.message, true); sync(); });

  analysisExample('pk', 'pbpk', (data) => setAnalysisInput('pk-smi', data.smiles));
};
