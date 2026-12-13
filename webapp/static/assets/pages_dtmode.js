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
    + '    <b>激活 / 抑制标签为模型待训练</b>——这一项在 TCMSP 用 DrugAI 多视图深度模型，'
    + '    本地没有权重，需要 ≥<span id="dt-min">50</span> 对标注数据训练后才出标签。'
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
      + '  <div class="row spread"><span class="sub">支持多行粘贴，换行会自动合并为序列；'
      + 'FASTA 头与行号会被剥离</span>'
      + '    <span class="dt-nseq">' + seqLen(p.sequence) + ' 氨基酸</span></div>'
      + '</div>').join('');

    $$('#dt-pairs .dt-pair').forEach((el) => {
      const i = +el.dataset.i;
      el.querySelectorAll('[data-f]').forEach((inp) => {
        inp.oninput = () => {
          S.pairs[i][inp.dataset.f] = inp.value;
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

  const filled = () => S.pairs.filter((p) => p.smiles.trim() && cleanSeq(p.sequence).length >= 10);

  const syncGo = () => {
    const n = filled().length;
    $('#dt-go').disabled = n === 0 || S.busy;
    $('#dt-hint').textContent = n ? n + ' 组待预测' : '填入 SMILES 与 ≥10 个残基的序列后启用';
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
      ['label', 'predicted_label', '预测标签'],
      ['errors', 'errors', '问题'],
    ];
    const head = '<tr>' + cols.map((c) => '<th><b>' + esc(c[1]) + '</b>'
      + '<small>' + esc(c[2]) + '</small></th>').join('') + '</tr>';
    const body = r.rows.map((row) => '<tr' + (row.errors ? ' class="am-bad"' : '') + '>'
      + cols.map((c, i) => {
        let v = row[c[0]];
        let cls = '';
        if (c[0] === 'label') {
          if (v === null || v === undefined) { v = '待训练'; cls = ' class="am-pend"'; }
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
      const lines = [cols.map((c) => c[1]).join(',')];
      r.rows.forEach((row) => {
        lines.push(cols.map((c) => {
          const v = fmt(row[c[0]]).replace(/"/g, '""');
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
    const pairs = filled().map((p) => ({ smiles: p.smiles.trim(), sequence: p.sequence }));
    if (!pairs.length) { toast('请先填入有效的药物-靶点对', true); return; }
    const btn = $('#dt-go');
    S.busy = true; btn.textContent = '计算中…'; btn.disabled = true;
    try {
      const r = await api('/api/tools/drug-target', {
        method: 'POST', body: JSON.stringify({ pairs }),
      });
      S.res = r;
      paintResult(r);
      $('#dt-result').scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (err) {
      toast(err.message, true);
    } finally {
      S.busy = false; btn.textContent = '立即开始'; syncGo();
    }
  };

  api('/api/tools/drug-target/fields').then((m) => {
    S.man = m;
    $('#dt-min').textContent = m.min_train_pairs;
    paintPairs();
  }).catch((e) => {
    paintPairs();
    toast('字段配置载入失败：' + e.message, true);
  });
};
