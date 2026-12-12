/* Count / FPKM / TPM 转换（页面版）
 *
 * 输入两张表：表达矩阵（基因 × 样本）+ 基因长度表（gene_id, eff_length）。
 * 转换算法在 /static/tools/countconv/countconv_core.js，这里只负责交互与展示。
 */
'use strict';

Pages.tool_countconv = function (view, it) {
  const S = {
    matrix: null,           // { ids, samples, X }
    lens: {},               // { ensembl_id: eff_length }
    lengthCount: 0,
    res: null,
    params: { type: 'count2fpkm', log2: true, outLog2: false },
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '按基因有效长度归一化；TPM 每列严格合计 1,000,000',
  });

  /* 表格工具没有图，SVG/PNG/PDF/TIFF 四个按钮点了只会提示"还没有图"，
   * 直接换成结果下载，避免用户在顶栏找不到出口。 */
  const acts = document.getElementById('tk-actions');
  if (acts) acts.innerHTML = '<button class="btn sm" id="cc-csv">下载结果 CSV</button>';

  ui.pane('数据',
    '<div class="tk-drop" id="cc-m">数据一：表达矩阵（基因 × 样本，拖入 CSV/XLSX）</div>'
    + '<div class="tk-drop" id="cc-l">数据二：基因长度表（gene_id, eff_length）</div>'
    + '<div class="tk-sec" id="cc-info"></div>'
    + '<div class="tk-note">count 类转换必须有长度表；<b>FPKM 转 TPM 不看长度</b>。'
    + '这里用的是 <b>eff_length</b>（有效长度），与 RSEM / kallisto / salmon 输出口径一致，'
    + '比直接用基因跨度更准。</div>');

  ui.pane('参数',
    TK.field({
      key: 'params.type', label: '转换类型', type: 'select',
      options: [
        { v: 'count2fpkm', t: 'count 转 FPKM' },
        { v: 'count2tpm', t: 'count 转 TPM' },
        { v: 'fpkm2tpm', t: 'FPKM 转 TPM' },
      ],
    }, S.params.type)
    + TK.field({ key: 'params.log2', label: '数据是否经过 log2(x+1)', type: 'switch' }, S.params.log2)
    + TK.field({ key: 'params.outLog2', label: '结果再做 log2(x+1)', type: 'switch' }, S.params.outLog2)
    + '<div class="tk-note">打开 log2 开关时先按 2<sup>x</sup>−1 还原，再参与加权；'
    + '输出默认是原始尺度，下游做 PCA/热图时自己取对数更可控。</div>');

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>三种量的区别</b>：count 受基因长度与测序深度双重影响，基因间不可比；'
    + 'FPKM 先除长度再除总 reads，<b>样本间不能直接比</b>；'
    + 'TPM 先除长度得到 rate 再除以 rate 之和，<b>每列合计恒为 1e6</b>，样本间可比。</p>'
    + '<p><b>公式</b>：TPM = (count/L) / Σ(count/L) × 1e6；'
    + 'FPKM = count / (L/1000) / (Σcount/1e6)；FPKM → TPM 只需相对比例。</p>'
    + '<p><b>缺少长度的基因</b>会直接跳过，数量在状态栏提示；'
    + '如果跳过很多，多半是长度表与矩阵的 ID 版本号对不上（ENSG… 后面那截 .13）。</p>'
    + '<p><b>自检</b>：切到 TPM 时，顶部会显示首列合计，正常值应为 1,000,000，'
    + '偏离说明输入里有非数值或负值。</p>'
    + '</div>');

  /* 表格里的数字右对齐：平台默认 th/td 左对齐，这里只作用于本工具的舞台 */
  if (!document.getElementById('cc-style')) {
    const st = document.createElement('style');
    st.id = 'cc-style';
    st.textContent = '#tk-plot .tk-table td{text-align:right;font-variant-numeric:tabular-nums}'
      + '#tk-plot .tk-table th{text-align:right}'
      + '#tk-plot .tk-table td:first-child,#tk-plot .tk-table th:first-child'
      + '{text-align:left;font-weight:600;position:sticky;left:0;background:#fff;z-index:1}';
    document.head.appendChild(st);
  }

  function tableHtml(res) {
    const MAX = 200;
    const n = Math.min(res.ids.length, MAX);
    const head = '<tr><th>Gene</th>'
      + res.samples.map(function (s) { return '<th>' + TK.esc(s) + '</th>'; }).join('')
      + '</tr>';
    const body = [];
    for (let i = 0; i < n; i++) {
      body.push('<tr><td>' + TK.esc(res.ids[i]) + '</td>'
        + res.X[i].map(function (v) { return '<td>' + v + '</td>'; }).join('')
        + '</tr>');
    }
    return '<div class="tk-table" style="max-height:100%;overflow:auto">'
      + '<table><thead>' + head + '</thead><tbody>' + body.join('') + '</tbody></table></div>';
  }

  function paint() {
    if (!S.res) return;
    const r = S.res;
    ui.setPlot(tableHtml(r));

    const tpmLike = S.params.type !== 'count2fpkm';
    const ok = Math.abs(r.colSum - 1e6) < 1;
    ui.setChips(
      '<span class="chip">基因 <b>' + r.kept + '</b></span>'
      + '<span class="chip">样本 <b>' + r.samples.length + '</b></span>'
      + '<span class="chip">' + CC.LABEL[S.params.type] + '</span>'
      + (tpmLike
        ? '<span class="chip ' + (ok ? 'ok' : 'err') + '">首列合计 <b>'
          + Math.round(r.colSum).toLocaleString() + '</b>' + (ok ? ' ✓' : '') + '</span>'
        : '')
      + (r.kept > 200 ? '<span class="chip">预览前 200 行</span>' : '')
    );

    const bits = [r.kept + ' 个基因 × ' + r.samples.length + ' 个样本'];
    if (r.skipped) bits.push('跳过 ' + r.skipped + ' 个缺长度基因');
    if (S.params.type.indexOf('count') === 0 && r.maxRaw > 0 && r.maxRaw < 200) {
      bits.push('还原后最大值仅 ' + r.maxRaw.toFixed(1) + '，不像是原始 count，请确认转换类型');
    }
    ui.setStatus(bits.join('；'));

    const info = view.querySelector('#cc-info');
    if (info) {
      info.innerHTML = '<b>已载入</b>'
        + '<div class="tk-kv">矩阵：' + r.kept + ' 基因 × ' + r.samples.length + ' 样本</div>'
        + '<div class="tk-kv">长度表：' + (S.lengthCount ? S.lengthCount + ' 条' : '未载入') + '</div>';
    }
  }

  function compute() {
    if (!S.matrix) {
      ui.setStatus('先载入表达矩阵');
      return;
    }
    try {
      S.res = CC.convert(S.matrix, {
        log2: !!S.params.log2,
        type: S.params.type,
        outLog2: !!S.params.outLog2,
        lens: S.lens,
      });
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      Tools.toast(err.message, true);
    }
  }

  function toMatrix(rows) {
    const head = rows[0].slice(1).map(function (s) { return String(s).trim(); });
    const ids = [];
    const X = [];
    rows.slice(1).forEach(function (r) {
      if (!r[0] || !String(r[0]).trim()) return;
      ids.push(String(r[0]).trim());
      X.push(head.map(function (_, j) {
        const v = Number(String(r[j + 1] == null ? '' : r[j + 1]).replace(/,/g, ''));
        return isFinite(v) ? v : 0;
      }));
    });
    S.matrix = { ids: ids, samples: head, X: X };
  }

  function toLens(rows) {
    const start = /length|长度|len/i.test(String(rows[0][1] || '')) ? 1 : 0;
    const map = {};
    let n = 0;
    rows.slice(start).forEach(function (r) {
      const id = String(r[0] || '').trim();
      const v = Number(String(r[1] == null ? '' : r[1]).replace(/,/g, ''));
      if (!id || !isFinite(v) || v <= 0) return;
      if (map[id] === undefined) { map[id] = v; n++; }
    });
    S.lens = map;
    S.lengthCount = n;
  }

  ui.bind(S, function () { compute(); });

  view.querySelector('#cc-csv').addEventListener('click', function () {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(CC.toCsv(S.res), 'countconv_' + S.params.type + '_' + Tools.stamp() + '.csv');
  });

  [['#cc-m', function (rows) { toMatrix(rows); compute(); }],
   ['#cc-l', function (rows) { toLens(rows); compute(); }]].forEach(function (pair) {
    Tools.dropzone(view.querySelector(pair[0]), '.csv,.tsv,.txt,.xlsx', async function (file) {
      try {
        const rows = await XLSXRead(file);
        pair[1](rows.map(function (r) { return r.slice(); }));
        Tools.toast('已载入 ' + file.name);
      } catch (err) {
        Tools.toast('读取失败：' + err.message, true);
      }
    });
  });

  /* 示例数据：50 基因 × 6 样本（TCGA-ACC 真实数据前 50 行） */
  Promise.all([
    fetch('/static/tools/countconv/demo_expr.csv', { cache: 'no-store' }).then(function (r) { return r.text(); }),
    fetch('/static/tools/countconv/demo_length.csv', { cache: 'no-store' }).then(function (r) { return r.text(); }),
  ]).then(function (res) {
    toMatrix(Tools.parseCsv(res[0]));
    toLens(Tools.parseCsv(res[1]));
    compute();
  }).catch(function (err) {
    console.warn(err);
    ui.setStatus('示例数据没载入，请上传表达矩阵与长度表');
  });
};
