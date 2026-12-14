/* 药物靶点作用模式：输入校验 + 序列理化特征本地计算，激活/抑制标签走训练入口。
 *
 * 与 TCMSP 那个面板的区别：那边直接给 activation / inhibition，
 * 这里在没有训练模型前一律显示「待训练」，但序列特征（长度 / pI / GRAVY / 净电荷）
 * 和配体描述符是真算的——这些先有价值，标签等数据到位再补。
 */
Pages.dtmode = function (view) {
  setTitle('药物靶点作用模式', '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / 药物靶点作用模式', 'tools');

  const S = { pairs: [{ smiles: '', sequence: '' }], man: null, res: null, busy: false };

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px">'
    + '    <div class="row" style="gap:8px"><b style="font-size:17px">药物靶点作用模式</b>'
    + '      <span class="badge" style="background:#EAF1FF;color:#2F80ED">本地校验 + 特征计算</span></div>'
    + '    <button class="btn sm ghost" id="dt-back">← 返回分析工具</button>'
    + '  </div>'
    + '  <div class="sub" style="margin-top:10px;line-height:1.8">'
    + '    输入若干「化合物 SMILES + 靶蛋白序列」对。'
    + '    <b>输入校验与序列特征是本地真算</b>：SMILES 解析、氨基酸合法性、FASTA 头与行号自动剥离，'
    + '    以及序列长度、分子量、理论等电点、GRAVY 疏水指数、pH 7.4 净电荷。'
    + '    <span id="dt-model">正在读取作用方向模型状态…</span>'
    + '  </div>'
    + '</div>'

    + '<div class="card tight" style="margin-top:12px">'
    + '  <div class="row spread"><b>药物-靶点对</b>'
    + '    <span class="sub" id="dt-count">1 组</span></div>'
    + '  <div id="dt-pairs" style="margin-top:10px"></div>'
    + '  <button class="btn sm ghost" id="dt-add" style="margin-top:10px">+ 添加一组</button>'
    + '</div>'

    + '<div class="row spread" style="margin:14px 2px">'
    + '  <span class="sub" id="dt-hint"></span>'
    + '  <button class="btn" id="dt-go" disabled>立即开始</button>'
    + '</div>'
    + '<div id="dt-result"></div>';

  const paintPairs = () => {
    $('#dt-result').replaceChildren();
    $('#dt-pairs').innerHTML = S.pairs.map((p, i) => ''
      + '<div class="dt-pair" data-i="' + i + '">'
      + '  <div class="row spread"><span class="dt-idx">第 ' + (i + 1) + ' 组</span>'
      + (S.pairs.length > 1 ? '<button class="btn sm ghost" data-del="' + i + '">删除</button>' : '')
      + '  </div>'
      + '  <div class="dt-lb">化合物 SMILES</div>'
      + '  <input class="dt-in" data-f="smiles" value="' + esc(p.smiles)
      + '" placeholder="例如 CCO" autocomplete="off">'
      + '  <div class="dt-lb">靶蛋白序列</div>'
      + '  <textarea class="dt-seq" data-f="sequence" spellcheck="false"'
      + '    placeholder="MKTIYALSTIFCLVFADY...">' + esc(p.sequence) + '</textarea>'
      + '  <div class="row spread"><span class="sub">每组仅填一条序列，支持多行粘贴。'
      + 'FASTA 头与行号会被剥离</span>'
      + '    <span class="dt-nseq">' + seqLen(p.sequence) + ' 氨基酸</span></div>'
      + '</div>').join('');

    $$('#dt-pairs .dt-pair').forEach((el) => {
      const i = +el.dataset.i;
      el.querySelectorAll('[data-f]').forEach((inp) => {
        inp.oninput = () => {
          S.pairs[i][inp.dataset.f] = inp.value;
          $('#dt-result').replaceChildren();
          if (inp.dataset.f === 'sequence') {
            el.querySelector('.dt-nseq').textContent = seqLen(inp.value) + ' 氨基酸';
          }
          syncGo();
        };
      });
      const del = el.querySelector('[data-del]');
      if (del) del.onclick = () => { S.pairs.splice(i, 1); paintPairs(); };
    });
    $('#dt-count').textContent = S.pairs.length + ' 组';
    syncGo();
  };

  // 与后端 clean_sequence 同口径：去空白、数字、FASTA 头，再取长度
  const cleanSeq = (t) => (t || '').split('\n').map((l) => l.trim())
    .filter((l) => l && !l.startsWith('>')).join('')
    .replace(/[\s\d\-*.]/g, '').toUpperCase();
  const seqLen = (t) => cleanSeq(t).length;

  const syncGo = () => {
    const hasInput = S.pairs.some((p) => p.smiles.trim() || p.sequence.trim());
    $('#dt-go').disabled = !hasInput || S.busy;
    $('#dt-hint').textContent = hasInput
      ? S.pairs.length + ' 组将逐项校验，缺失项会在结果中标注'
      : '请输入 SMILES 和至少 10 个残基的序列';
  };

  $('#dt-add').onclick = () => {
    if (S.pairs.length >= (S.man ? S.man.max_pairs : 30)) {
      toast('单次最多 ' + (S.man ? S.man.max_pairs : 30) + ' 组', true);
      return;
    }
    S.pairs.push({ smiles: '', sequence: '' });
    paintPairs();
  };
  $('#dt-back').onclick = () => { location.hash = '#/market?sec=analysis'; };

  const fmt = (v) => (v === null || v === undefined ? '—'
    : (typeof v === 'number' ? String(+v.toFixed(3)) : String(v)));

  const paintResult = (r) => {
    const cols = [
      ['pair', 'input_id', '编号'],
      ['smiles', 'smiles', 'SMILES'],
      ['sequence', 'sequence', '蛋白序列'],
      ['seq_length', 'aa', '残基'],
      ['seq_pI', 'pI', '理论等电点'],
      ['seq_gravy', 'GRAVY', '疏水指数'],
      ['seq_charge_ph74', 'charge@7.4', '净电荷'],
      ['lig_mw', 'ligand MW', '配体分子量'],
      ['lig_alogp', 'ligand LogP', '配体 LogP'],
      ['known_action', 'known_action', '数据库作用方向'],
      ['evidence', 'evidence', '证据来源'],
      ['prediction', 'predicted_label', '预测标签'],
      ['probability', 'predicted_probability', '所选类别概率'],
      ['errors', 'errors', '问题'],
    ];
    const head = '<tr>' + cols.map((c) => '<th><b>' + esc(c[1]) + '</b>'
      + '<small>' + esc(c[2]) + '</small></th>').join('') + '</tr>';
    const rows = r.rows.map((row) => ({
      ...row,
      prediction: typeof row.label === 'string' ? row.label : row.label?.label,
      probability: row.label?.probability,
    }));
    const body = rows.map((row) => '<tr' + (row.errors ? ' class="am-bad"' : '') + '>'
      + cols.map((c, i) => {
        let v = row[c[0]];
        let cls = '';
        if (c[0] === 'prediction' && !v && !row.errors && !r.has_model) {
          v = '待训练';
          cls = ' class="am-pend"';
        }
        if (c[0] === 'sequence' && typeof v === 'string' && v.length > 34) {
          v = v.slice(0, 34) + '…';
        }
        return '<td' + (i === 0 ? ' class="am-sticky"' : '') + (cls || '') + '>'
          + esc(fmt(v)) + '</td>';
      }).join('') + '</tr>').join('');

    $('#dt-result').innerHTML = ''
      + '<div class="card tight" style="margin-top:4px">'
      + '  <div class="row spread" style="margin-bottom:10px">'
      + '    <b>结果 <span class="sub">' + r.n_ok + ' / ' + r.n_total + ' 组输入有效</span></b>'
      + '    <button class="btn sm ghost" id="dt-csv">下载 CSV</button>'
      + '  </div>'
      + (r.rows.some((row) => row.known_action)
        ? '<div class="am-note">已匹配本地数据库记录。INHIBITOR 表示抑制，预测标签另列。</div>' : '')
      + (r.has_model ? ''
        : '<div class="am-note">激活 / 抑制标签尚未训练（表头 <b>predicted_label</b> 下的「待训练」）。'
          + '<button class="lnk-todo" id="dt-train">怎么训练 →</button></div>')
      + '  <div class="am-wrap"><table class="am-tab-tbl"><thead>' + head + '</thead><tbody>'
      + body + '</tbody></table></div>'
      + '  <div class="am-src">序列特征为确定性计算：长度、分子量、GRAVY（Kyte-Doolittle 1982）、'
      + '理论等电点（EMBOSS pKa + 二分求解）、pH 7.4 净电荷（Henderson-Hasselbalch）、'
      + '芳香族与带电残基比例。配体侧为 RDKit 描述符。</div>'
      + '</div>';

    $('#dt-csv').onclick = () => {
      const exportCols = cols.concat([
        ['note', 'model_status'], ['seq_mw_kda', 'protein_mw_kDa'],
        ['seq_aromatic_frac', 'aromatic_fraction'], ['seq_charged_frac', 'charged_fraction'],
        ['lig_tpsa', 'ligand_TPSA'], ['lig_rbn', 'rotatable_bonds'],
        ['lig_rings', 'rings'], ['lig_aromatic_rings', 'aromatic_rings'],
      ]);
      const lines = [exportCols.map((c) => c[1]).join(',')];
      rows.forEach((row) => {
        lines.push(exportCols.map((c) => {
          const v = String(row[c[0]] ?? '').replace(/"/g, '""');
          return /[,"\n]/.test(v) ? '"' + v + '"' : v;
        }).join(','));
      });
      const blob = new Blob(['\uFEFF' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = '药物靶点作用模式_' + new Date().toISOString().slice(0, 10) + '.csv';
      a.click();
      URL.revokeObjectURL(a.href);
    };
    const tr = $('#dt-train');
    if (tr) tr.onclick = () => window.prompt('本地训练（需要 (smiles, sequence, label) 三列，≥50 对）：\\n\\n'
      + 'python -m app.dt_mode_train train --csv pairs.csv\\n'
      + 'python -m app.dt_mode_train status\\n\\n'
      + 'label 取 activation 或 inhibition。训练完刷新本页即可出标签。', '');
  };

  $('#dt-go').onclick = async () => {
    const pairs = S.pairs.map((p) => ({ smiles: p.smiles.trim(), sequence: p.sequence }));
    if (!pairs.length) { toast('请先填入有效的药物-靶点对', true); return; }
    const btn = $('#dt-go');
    const inputs = $('#dt-pairs').parentElement;
    inputs.inert = true;
    $('#dt-result').replaceChildren();
    S.busy = true; btn.textContent = '计算中…'; btn.disabled = true;
    try {
      const r = await api('/api/tools/drug-target', {
        method: 'POST', body: JSON.stringify({ pairs }),
      });
      if (!btn.isConnected) return;
      S.res = r;
      paintResult(r);
      $('#dt-result').scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (err) {
      toast(err.message, true);
    } finally {
      inputs.inert = false;
      S.busy = false;
      btn.textContent = '立即开始';
      if (btn.isConnected) syncGo();
    }
  };

  api('/api/tools/drug-target/fields').then((m) => {
    S.man = m;
    if (!$('#dt-model')) return;
    $('#dt-model').textContent = m.trained?.label
      ? '本机已载入作用方向模型，预测标签用于探索。'
      : '本机缺少作用方向模型权重，本次仅计算特征，激活与抑制标签留空。';
    paintPairs();
  }).catch((e) => {
    if (!$('#dt-model')) return;
    $('#dt-model').textContent = '未能读取模型状态';
    paintPairs();
    toast('字段配置载入失败：' + e.message, true);
  });

  analysisExample('dt', 'drug-target', (data) => {
    S.pairs = [{ smiles: data.smiles, sequence: data.sequence }];
    paintPairs();
  });
};
