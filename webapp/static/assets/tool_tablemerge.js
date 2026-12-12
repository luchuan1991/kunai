/* 表格合并（页面版）
 *
 * 横向连接：按第一列行名对齐，各表的列并排拼起来。
 * 纵向堆叠：按表头列名对齐，各表的行依次追加。
 * 连接方式：内连接（交集）/ 左连接（首表为准）/ 全连接（并集）。
 */
'use strict';

Pages.tool_tablemerge = function (view, it) {
  const S = {
    tables: [],
    res: null,
    params: { dir: 'h', how: 'inner', dup: 'seq', na: 'N/A' },
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '多表按行名横向拼接，或按列名纵向堆叠',
  });

  const acts = document.getElementById('tk-actions');
  if (acts) acts.innerHTML = '<button class="btn sm" id="tm-csv">下载结果 CSV</button>'
    + '<button class="btn sm" id="tm-clear">清空</button>';

  ui.pane('数据',
    '<div class="tk-drop" id="tm-add">点击或拖入表格，可连续添加多张（第一张为左表）</div>'
    + '<div class="tk-sec" id="tm-list"></div>'
    + '<div class="tk-note">横向连接要求各表行名能对上；纵向堆叠要求列名能对上。'
    + '第一列一律当行索引，若首列不是行名，先在 Excel 里补一列。</div>');

  ui.pane('参数',
    TK.field({
      key: 'params.dir', label: '连接方向', type: 'select',
      options: [{ v: 'h', t: '横向连接（按行名）' }, { v: 'v', t: '纵向堆叠（按列名）' }],
    }, S.params.dir)
    + TK.field({
      key: 'params.how', label: '连接方式', type: 'select',
      options: [
        { v: 'inner', t: '内连接 A ∩ B（只留共有）' },
        { v: 'left', t: '左连接（首表全保留）' },
        { v: 'full', t: '全连接 A ∪ B（取并集）' },
      ],
    }, S.params.how)
    + TK.field({
      key: 'params.dup', label: '重名列处理', type: 'select',
      options: [
        { v: 'seq', t: '自动加序号（单细胞_1_2）' },
        { v: 'table', t: '加表名前缀' },
        { v: 'none', t: '原样保留（会重名）' },
      ],
    }, S.params.dup)
    + TK.field({ key: 'params.na', label: '缺失填充', type: 'text' }, S.params.na)
    + '<div class="tk-note">三张表列名都叫「单细胞_1」时，不加序号就无法区分，默认自动加。</div>');

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>横向连接</b>适合「三批样本的表达矩阵，行名都是基因」，内连接取共同基因，'
    + '左连接以临床表为主不丢病人。</p>'
    + '<p><b>纵向堆叠</b>适合「多个受试者的观测记录，列名相同」，拼成总表再进建模。</p>'
    + '<p><b>缺失格</b>用你设置的符号填充（默认 N/A），导出的就是这些值。</p>'
    + '<p><b>重复行名</b>只取首次出现的那一行，重复数量会在状态栏提示。</p>'
    + '</div>');

  if (!document.getElementById('tm-style')) {
    const st = document.createElement('style');
    st.id = 'tm-style';
    st.textContent = '#tk-plot .tk-table td{text-align:right;font-variant-numeric:tabular-nums}'
      + '#tk-plot .tk-table th{text-align:right}'
      + '#tk-plot .tk-table td:first-child,#tk-plot .tk-table th:first-child'
      + '{text-align:left;font-weight:600;position:sticky;left:0;background:#fff;z-index:1}'
      + '.tm-item{display:flex;align-items:center;gap:8px;font-size:12px;padding:6px 8px;'
      + 'border:1px solid #e4e9f3;border-radius:8px;margin-bottom:6px;background:#fbfcfe}'
      + '.tm-item b{color:#4a3a94}.tm-item .sp{flex:1}'
      + '.tm-item button{border:none;background:none;color:#9aa4b8;cursor:pointer}';
    document.head.appendChild(st);
  }

  function paintList() {
    const box = view.querySelector('#tm-list');
    if (!S.tables.length) { box.innerHTML = '<div class="tk-kv">还没有表格</div>'; return; }
    box.innerHTML = S.tables.map(function (t, i) {
      return '<div class="tm-item"><b>' + (i === 0 ? '左表' : '表' + (i + 1)) + '</b>'
        + '<span>' + TK.esc(t.name) + '</span><span class="sp"></span>'
        + '<span class="tk-kv">' + (t.grid.length - 1) + '×' + TT.nCols(t.grid) + '</span>'
        + '<button data-del="' + i + '">✕</button></div>';
    }).join('');
    box.querySelectorAll('[data-del]').forEach(function (b) {
      b.addEventListener('click', function () {
        S.tables.splice(Number(b.dataset.del), 1);
        paintList();
        compute();
      });
    });
  }

  function paint() {
    if (!S.res) {
      ui.setPlot('<div class="empty" style="padding:40px 0">至少添加两张表</div>');
      return;
    }
    const g = S.res.rows;
    const lim = Math.min(g.length, 200);
    const body = [];
    for (let r = 0; r < lim; r++) {
      body.push('<tr>' + g[r].map(function (v, c) {
        return r === 0 ? '<th>' + TK.esc(v) + '</th>' : '<td>' + TK.esc(v) + '</td>';
      }).join('') + '</tr>');
    }
    ui.setPlot('<div class="tk-table" style="max-height:100%;overflow:auto">'
      + '<table><thead>' + body[0] + '</thead><tbody>' + body.slice(1).join('') + '</tbody></table></div>');
    ui.setChips(
      '<span class="chip">输入 <b>' + S.tables.length + '</b> 张</span>'
      + '<span class="chip">结果 <b>' + (g.length - 1) + ' × ' + TT.nCols(g) + '</b></span>'
      + (S.res.meta.dup ? '<span class="chip warn">' + S.res.meta.dup + ' 个重复行名只取首次</span>' : '')
      + (g.length > lim ? '<span class="chip">预览前 ' + lim + ' 行</span>' : '')
    );
    ui.setStatus((S.params.dir === 'h' ? '横向' : '纵向') + ' · '
      + ({ inner: '内连接', left: '左连接', full: '全连接' }[S.params.how])
      + '：' + (g.length - 1) + ' 行 × ' + TT.nCols(g) + ' 列');
  }

  function compute() {
    if (S.tables.length < 2) { S.res = null; paint(); return; }
    try {
      S.res = TT.mergeTables(S.tables, S.params);
      if (S.res && S.res.meta.dup) Tools.toast(S.res.meta.dup + ' 个重复行名，只取首次出现的行');
      paint();
    } catch (err) {
      console.error(err);
      Tools.toast(err.message, true);
    }
  }

  ui.bind(S, function () { compute(); });

  view.querySelector('#tm-csv').addEventListener('click', function () {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(TT.toCsv(S.res.rows), 'merge_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#tm-clear').addEventListener('click', function () {
    S.tables = []; S.res = null; paintList(); paint();
  });

  Tools.dropzone(view.querySelector('#tm-add'), '.csv,.tsv,.txt,.xlsx', async function (file) {
    try {
      const rows = await XLSXRead(file);
      const g = TT.trimGrid(rows);
      if (!g) { Tools.toast('表里没有数据', true); return; }
      S.tables.push({ name: file.name, grid: g });
      paintList();
      compute();
      Tools.toast('已添加 ' + file.name + '（共 ' + S.tables.length + ' 张）');
    } catch (err) {
      Tools.toast('读取失败：' + err.message, true);
    }
  });

  // 例如：两张表达矩阵，行名都是基因，列名不同
  Promise.all([
    fetch('/static/tools/tabletools/demo_group1.csv', { cache: 'no-store' }).then(function (r) { return r.text(); }),
    fetch('/static/tools/tabletools/demo_group2.csv', { cache: 'no-store' }).then(function (r) { return r.text(); }),
  ]).then(function (res) {
    S.tables.push({ name: '对照组', grid: TT.trimGrid(Tools.parseCsv(res[0])) });
    S.tables.push({ name: '实验组', grid: TT.trimGrid(Tools.parseCsv(res[1])) });
    paintList();
    compute();
  }).catch(function () { paintList(); });
};
