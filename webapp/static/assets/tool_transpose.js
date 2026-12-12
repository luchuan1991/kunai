/* 行列转置（页面版）
 *
 * 上表恒为原始数据、下表恒为它的转置；导出取的永远是下方结果。
 * 这样不会出现「点了一次转置，导出却拿到原表」的歧义。
 */
'use strict';

Pages.tool_transpose = function (view, it) {
  const S = { grid: null, res: null, params: { maxRows: 200 } };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '整块矩阵互换，表头行与行名列一起走',
  });

  const acts = document.getElementById('tk-actions');
  if (acts) acts.innerHTML = '<button class="btn sm" id="tp-csv">下载结果 CSV</button>';

  ui.pane('数据',
    '<div class="tk-drop" id="tp-file">拖入 CSV / XLSX：第一行表头，第一列行名</div>'
    + '<div class="tk-sec" id="tp-info"></div>'
    + '<div class="tk-note">转置只改排列不改数值。若第一列不是行名（而是数据），'
    + '它会被一起转成新表头 —— 先在 Excel 里补齐行名列更稳妥。</div>');

  ui.pane('参数',
    TK.field({ key: 'params.maxRows', label: '预览行数', type: 'number', num: true, min: 20, step: 20 }, S.params.maxRows)
    + '<div class="tk-note">只影响屏幕预览；下载 CSV 始终是完整数据。</div>');

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>什么时候要转置</b>：RNA-seq 交付的 count 矩阵常是「行=样本、列=基因」，'
    + '而 DESeq2 / edgeR / limma 要求「行=基因、列=样本」。</p>'
    + '<p><b>为什么不用 Excel 选择性粘贴</b>：一次只能处理一张表，上万行时容易卡死；'
    + '列数超过 16384（XFD 上限）根本放不下。</p>'
    + '<p><b>结果取哪张</b>：下方表格即输出，顶部「下载结果 CSV」导出的就是它。</p>'
    + '</div>');

  if (!document.getElementById('tt-style')) {
    const st = document.createElement('style');
    st.id = 'tt-style';
    st.textContent = '#tk-plot .tk-table td{text-align:right;font-variant-numeric:tabular-nums}'
      + '#tk-plot .tk-table th{text-align:right}'
      + '#tk-plot .tk-table td:first-child,#tk-plot .tk-table th:first-child'
      + '{text-align:left;font-weight:600;position:sticky;left:0;background:#fff;z-index:1}'
      + '#tk-plot .tk-table{border-radius:8px}';
    document.head.appendChild(st);
  }

  function tableHtml(g, lim) {
    const n = Math.min(g.length, lim);
    const body = [];
    for (let r = 0; r < n; r++) {
      const cells = g[r].map(function (v, c) {
        return (r === 0 ? '<th' + (c === 0 ? ' class="tg"' : '') + '>' + TK.esc(v) + '</th>'
          : '<td>' + TK.esc(v) + '</td>');
      }).join('');
      body.push('<tr>' + cells + '</tr>');
    }
    return '<div class="tk-table" style="max-height:none;overflow:auto">'
      + '<table><thead>' + body[0] + '</thead><tbody>' + body.slice(1).join('') + '</tbody></table></div>';
  }

  function paint() {
    if (!S.res) return;
    const lim = Math.max(20, Number(S.params.maxRows) || 200);
    const srcLim = Math.min(S.grid.length, lim);
    ui.setPlot(
      '<div style="display:flex;flex-direction:column;gap:8px;height:100%">'
      + '<div style="flex:1;min-height:0;display:flex;flex-direction:column">'
      + '<div style="font-size:11.5px;color:#6c7789;margin-bottom:4px">原始数据 '
      + (S.grid.length - 1) + ' 行 × ' + TT.nCols(S.grid) + ' 列</div>'
      + '<div style="flex:1;min-height:0;overflow:hidden">' + tableHtml(S.grid.slice(0, srcLim + 1), srcLim + 1) + '</div></div>'
      + '<div style="text-align:center;color:#8b95ab;font-size:12px">↓ 行列互换</div>'
      + '<div style="flex:1;min-height:0;display:flex;flex-direction:column">'
      + '<div style="font-size:11.5px;color:#6c7789;margin-bottom:4px">转置结果 '
      + (S.res.rows.length - 1) + ' 行 × ' + TT.nCols(S.res.rows) + ' 列（导出取这张）</div>'
      + '<div style="flex:1;min-height:0;overflow:hidden">' + tableHtml(S.res.rows, lim) + '</div></div>'
      + '</div>'
    );
    ui.setChips(
      '<span class="chip">原始 <b>' + (S.grid.length - 1) + ' × ' + TT.nCols(S.grid) + '</b></span>'
      + '<span class="chip">结果 <b>' + (S.res.rows.length - 1) + ' × ' + TT.nCols(S.res.rows) + '</b></span>'
    );
    ui.setStatus('转置完成：' + S.res.meta.from + ' → ' + S.res.meta.to);
  }

  function compute() {
    if (!S.grid) { ui.setStatus('先载入表格'); return; }
    S.res = TT.transpose(S.grid);
    paint();
    const info = view.querySelector('#tp-info');
    if (info) {
      info.innerHTML = '<b>已载入</b><div class="tk-kv">'
        + (S.grid.length - 1) + ' 行 × ' + TT.nCols(S.grid) + ' 列</div>';
    }
  }

  ui.bind(S, function () { paint(); });

  view.querySelector('#tp-csv').addEventListener('click', function () {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(TT.toCsv(S.res.rows), 'transpose_' + Tools.stamp() + '.csv');
  });

  Tools.dropzone(view.querySelector('#tp-file'), '.csv,.tsv,.txt,.xlsx', async function (file) {
    try {
      const rows = await XLSXRead(file);
      S.grid = TT.trimGrid(rows);
      if (!S.grid) { Tools.toast('表里没有数据', true); return; }
      compute();
      Tools.toast('已载入 ' + file.name);
    } catch (err) {
      Tools.toast('读取失败：' + err.message, true);
    }
  });

  fetch('/static/tools/tabletools/demo_matrix.csv', { cache: 'no-store' })
    .then(function (r) { return r.text(); })
    .then(function (txt) { S.grid = TT.trimGrid(Tools.parseCsv(txt)); compute(); })
    .catch(function () { ui.setStatus('示例没载入，请上传表格'); });
};
