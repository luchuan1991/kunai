/* 入血成分预测（blood_entry_default_v1）：TCMSP 9.01 的六项规则，本地真算。
 *
 * 与旧版的差别：判据从「Lipinski 五规则凑 6 条」换成官方那 6 项
 *（OB ≥ 7、DL 依所选口径、Caco-2 中或高、0 ≤ AlogP ≤ 6、Hdon ≥ 1、Hacc ≥ 1），
 * 批量上限 50，逐项列 pass / fail，并输出 2D 结构图、3D 结构图与 SDF。
 *
 * DL 单独给一个口径开关，原因写在界面上：TCMSP 的 DL 是它自己模型的尺度（0.01–0.4），
 * 本机唯一的 DL 模型训自 HERB 的 Drug_likeness（中位 0.446），两者相关只有 0.115，
 * 直接套 0.08 等于不判。默认不评估，宁可少一项，不给假通过。
 */
Pages.absorbed = function (view) {
  setTitle('入血成分预测', '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / 入血成分', 'tools');

  const S = { man: null, res: null, busy: false, dl: 'off', val: null };

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px">'
    + '    <div class="row" style="gap:8px"><b style="font-size:17px">入血成分预测</b>'
    + '      <span class="badge" style="background:#EAF1FF;color:#2F80ED">blood_entry_default_v1 · 本地</span></div>'
    + '    <button class="btn sm ghost" id="bl-back">← 返回分析工具</button>'
    + '  </div>'
    + '  <div class="sub" style="margin-top:10px;line-height:1.8">'
    + '    输入化合物 SMILES（单次最多 <b>50</b> 个），本地完成结构校验与标准化，'
    + '按下方六项条件初筛。Caco-2 使用经验分级，DL 默认未评估，可选 HERB 尺度。'
    + '六项均满足才通过，任一项不满足即未通过，其余缺项记录列为待评估。是否实际入血需实验验证。'
    + '  </div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>输入 SMILES</b><span class="sub" id="bl-count">已识别 0 / 50</span></div>'
    + '  <div class="sub">每行一个；也可用英文逗号、分号（含中文逗号、分号）分隔。'
    + '粘贴后先点「校验 SMILES」，格式问题会在开跑前标出来。</div>'
    + '  <textarea id="bl-smi" class="am-ta" spellcheck="false" placeholder="CCCCCCCCCC(=O)O&#10;COc1ccc2ccc(=O)oc2c1&#10;COC(=O)C=Cc1ccc(O)cc1"></textarea>'
    + '  <div class="row" style="gap:10px;margin-top:8px;flex-wrap:wrap">'
    + '    <button class="btn sm ghost" id="bl-val">校验 SMILES</button>'
    + '    <div style="flex:1"></div>'
    + '    <span class="sub">DL 口径</span>'
    + '    <select class="dt-in" id="bl-dl" style="width:300px;height:34px">'
    + '      <option value="off">不评估（无 TCMSP 尺度模型）</option>'
    + '      <option value="herb">本地模型 · HERB 尺度 ≥ 0.18（仅粗筛）</option>'
    + '    </select>'
    + '  </div>'
    + '  <div id="bl-valbox"></div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <b>判据与阈值</b>'
    + '  <div class="row spread" style="margin-top:6px"><span class="sub">规则集 blood_entry_default_v1</span>'
    + '    <span class="sub" id="bl-man"></span></div>'
    + '  <div class="bl-rules" id="bl-rules"></div>'
    + '</div>'

    + '<div class="row spread" style="margin:14px 2px">'
    + '  <span class="sub" id="bl-status"></span>'
    + '  <button class="btn" id="bl-go" disabled>立即开始</button></div>'
    + '<div id="bl-result"></div>';

  // 页面切走后，跑完的请求仍会走 finally 调 sync()，此时 #bl-smi 已不在文档里；
  // 不判空就会抛 "Cannot read properties of null"，把整页脚本带崩（实测踩过）。
  const parseSmi = () => {
    const el = $('#bl-smi');
    if (!el) return [];
    return (el.value || '')
      .split(/[\n\r,;，；\t]+/).map((x) => x.trim()).filter(Boolean)
      .filter((v, i, a) => a.indexOf(v) === i);
  };

  const sync = () => {
    const cnt = $('#bl-count');
    const go = $('#bl-go');
    if (!cnt || !go) return;          // 已经不在本页
    const n = parseSmi().length;
    cnt.textContent = '已识别 ' + n + ' / 50';
    go.disabled = n === 0 || S.busy;
    const st = $('#bl-status');
    if (st) st.textContent = n > 50 ? '超过 50 个，只取前 50 个' : '';
  };

  $('#bl-smi').addEventListener('input', () => {
    $('#bl-valbox').replaceChildren();
    $('#bl-result').replaceChildren();
    sync();
  });
  $('#bl-back').onclick = () => { location.hash = '#/market?sec=analysis'; };
  $('#bl-dl').onchange = (e) => {
    S.dl = e.target.value;
    $('#bl-result').replaceChildren();
    if (S.man) paintRules();
  };

  /* ---------------------------------------------------------- 校验 */

  const paintVal = (v) => {
    const bad = v.rows.filter((x) => !x.ok);
    $('#bl-valbox').innerHTML = '<div class="bl-val ' + (bad.length ? 'bad' : 'ok') + '">'
      + '<b>' + v.ok + ' / ' + v.count + ' 个可解析</b>'
      + (v.trimmed ? '<span>超过 50 个，已截断</span>' : '')
      + (bad.length ? '<span>' + bad.length + ' 个有问题</span>' : '')
      + '</div>'
      + (bad.length ? '<div class="am-warn" style="margin-top:8px">'
        + bad.map((x) => '第 ' + x.id + ' 个：' + esc(x.smiles.slice(0, 46))
          + ' — ' + esc(x.error)).join('<br>') + '</div>' : '');
  };

  $('#bl-val').onclick = async () => {
    const smis = parseSmi();
    if (!smis.length) { toast('请先填 SMILES', true); return; }
    const b = $('#bl-val'); b.disabled = true; b.textContent = '校验中…';
    try {
      const r = await api('/api/tools/blood-entry/validate', {
        method: 'POST', body: JSON.stringify({ smiles: smis.join('\n') }),
      });
      S.val = r; paintVal(r);
    } catch (e) { toast(e.message, true); }
    finally { b.disabled = false; b.textContent = '校验 SMILES'; }
  };

  /* ---------------------------------------------------------- 结果 */

  const fmt = (x) => (x === null || x === undefined ? '—' : x);

  const paintResult = (r) => {
    const rules = r.rules;
    const head = '<tr><th><b>#</b></th><th><b>SMILES</b></th><th><b>筛选结论</b><small>六项全过</small></th>'
      + '<th><b>通过项</b></th><th><b>未通过</b></th>'
      + rules.map((x) => '<th><b>' + esc(x.label) + '</b><small>' + esc(x.cn)
        + (x.skipped ? ' 未评估' : x.key === 'caco2' ? ' 中或高' : x.op === 'range' ? ' ' + x.lo + '–' + x.hi : ' ≥ ' + x.thr)
        + (x.note ? ' · ' + esc(x.note) : '') + '</small></th>').join('')
      + '<th><b>状态</b></th></tr>';

    const body = r.rows.map((x) => {
      const failed = x.status === 'failed';
      const okRules = new Set(x.passed || []);
      const badRules = new Set(x.failed || []);
      return '<tr' + (failed ? ' class="am-bad"' : '') + '>'
        + '<td>' + x.id + '</td>'
        + '<td class="am-sticky" style="max-width:260px" title="' + esc(x.smiles) + '">'
        + esc(x.smiles) + '</td>'
        + '<td>' + (failed ? '解析失败' : x.blood_entry === null ? '待评估'
          : x.blood_entry ? '通过' : '未通过') + '</td>'
        + '<td style="color:#2E7D32;font-size:11px">' + esc((x.passed || []).join('、') || '—') + '</td>'
        + '<td style="color:#C0392B;font-size:11px">' + esc((x.failed || []).join('、') || '—')
        + ((x.pending || []).length ? '<span style="color:#B4882F">（' + esc(x.pending.join('、'))
          + ' 未评估）</span>' : '') + '</td>'
        + rules.map((rule) => {
          const k = rule.key;
          let cell;
          if (k === 'caco2') cell = fmt(x.caco2);
          else if (k === 'ob') cell = fmt(x.ob);
          else if (k === 'dl') cell = fmt(x.dl);
          else cell = fmt(x[k]);
          const st = okRules.has(rule.label) ? 'ok' : (badRules.has(rule.label) ? 'bad' : 'na');
          return '<td class="bl-' + st + '">' + (st === 'ok' ? '✓ ' : (st === 'bad' ? '✗ ' : ''))
            + esc(String(cell)) + '</td>';
        }).join('')
        + '<td>' + (failed ? '<span style="color:#C0392B">' + esc(x.error || '解析失败') + '</span>'
          : 'succeeded') + '</td></tr>';
    }).join('');

    const figs = r.rows.filter((x) => x.fig2d || x.fig3d);
    const figHost = figs.length
      ? '<div class="card tight" style="margin-top:12px">'
        + '<div class="row spread"><b>图 2 / 图 3 化合物结构</b>'
        + (r.sdf ? '<a class="btn sm ghost" href="/api/tools/blood-entry/sdf/' + encodeURIComponent(r.job)
          + '">下载 3D 结构（SDF）</a>' : '') + '</div>'
        + '<div class="sub">左：2D 结构；右：3D 球棍（ETKDG 构象 + MMFF 优化后的坐标）。'
        + 'SDF 内含本次全部可解析分子的三维坐标。</div>'
        + '<div class="bl-figs">' + figs.map((x) => '<div class="bl-fig">'
          + '<div class="bl-fig-h">#' + x.id + ' ' + esc(x.formula || '') + '</div>'
          + '<div class="bl-fig-b">'
          + (x.fig2d ? '<img src="/api/tools/blood-entry/fig/' + encodeURIComponent(r.job) + '/'
            + encodeURIComponent(x.fig2d) + '" alt="2D">' : '')
          + (x.fig3d ? '<img src="/api/tools/blood-entry/fig/' + encodeURIComponent(r.job) + '/'
            + encodeURIComponent(x.fig3d) + '" alt="3D">' : '')
          + '</div></div>').join('') + '</div></div>'
      : '';

    $('#bl-result').innerHTML = ''
      + '<div class="card tight" style="margin-top:4px">'
      + '  <div class="row spread" style="margin-bottom:8px">'
      + '    <b>表 1 入血成分预测结果 <span class="sub">' + r.n_pass + ' / ' + r.n_total
      + ' 个通过 · 未通过 ' + r.n_fail + ' · 待评估 ' + r.n_pending
      + ' · 解析失败 ' + r.n_invalid + '</span></b>'
      + '    <button class="btn sm ghost" id="bl-csv">下载 CSV</button></div>'
      + '  <div class="am-note">' + esc(r.note) + '</div>'
      + '  <div class="am-wrap" style="max-height:52vh"><table class="am-tab-tbl"><thead>' + head
      + '</thead><tbody>' + body + '</tbody></table></div>'
      + '  <div class="am-src">AlogP 为 RDKit Crippen；Hdon 为 N/O 上氢原子数、Hacc 为 N+O 原子数'
      + '（与 TCMSP 同名参数口径一致）。OB 优先取 HERB 真值，缺值用本地模型（CV R²=0.30，误差 ±15），'
      + '表内数值即为该行判定所用值。Caco-2 为经验分级，不是回归值。</div>'
      + '</div>'
      + figHost;

    $('#bl-csv').onclick = () => {
      const lines = ['input_id,smiles,blood_entry_passed,passed_rules,failed_rules,OB,DL,Caco-2_grade,AlogP,Hdon,Hacc,status,pending_rules,dl_mode,source'];
      r.rows.forEach((x) => {
        const c = [
          x.id, x.smiles, x.blood_entry === null ? '' : x.blood_entry ? 'TRUE' : 'FALSE',
          (x.passed || []).join(';'), (x.failed || []).join(';'),
          fmt(x.ob), fmt(x.dl), fmt(x.caco2), fmt(x.alogp), fmt(x.hdon), fmt(x.hacc),
          x.status === 'failed' ? 'failed: ' + (x.error || '') : 'succeeded',
          (x.pending || []).join(';'), r.dl_mode, x.src,
        ];
        lines.push(c.map((v) => {
          const s = String(v === undefined || v === null ? '' : v).replace(/"/g, '""');
          return /[,"\n]/.test(s) ? '"' + s + '"' : s;
        }).join(','));
      });
      const blob = new Blob(['\uFEFF' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'blood_entry_' + new Date().toISOString().slice(0, 10) + '.csv';
      a.click(); URL.revokeObjectURL(a.href);
    };
  };

  $('#bl-go').onclick = async () => {
    const smis = parseSmi();
    if (!smis.length) { toast('请填入 SMILES', true); return; }
    if (smis.length > 50) toast('超过 50 个，只分析前 50 个', true);
    S.busy = true;
    const b = $('#bl-go'); b.textContent = '计算中…'; b.disabled = true;
    try {
      const r = await api('/api/tools/blood-entry', {
        method: 'POST',
        body: JSON.stringify({ smiles: smis.join('\n'), figures: true, dl_mode: S.dl }),
      });
      S.res = r; paintResult(r);
      const el = $('#bl-result');
      el.scrollIntoView && el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (e) { toast(e.message, true); }
    finally { S.busy = false; b.textContent = '立即开始'; sync(); }
  };

  const paintRules = () => {
    const m = S.man;
    $('#bl-man').textContent = '单次上限 ' + m.max_molecules + ' 个分子';
    $('#bl-rules').innerHTML = m.rules.map((r) => '<div class="bl-rule">'
      + '<b>' + esc(r.label) + '</b>'
      + '<span>' + esc(r.cn) + '</span>'
      + '<i>' + (r.key === 'dl' ? (S.dl === 'herb' ? 'HERB ≥ 0.18' : '未评估')
        : r.key === 'caco2' ? '中或高' : r.op === 'range' ? r.lo + ' ≤ AlogP ≤ ' + r.hi : '≥ ' + r.thr) + '</i>'
      + '</div>').join('');
  };
  api('/api/tools/blood-entry/fields').then((m) => {
    S.man = m;
    paintRules();
    sync();
  }).catch((e) => { toast(e.message, true); sync(); });

  analysisExample('bl', 'absorbed', (data) => setAnalysisInput('bl-smi', data.smiles));
};
