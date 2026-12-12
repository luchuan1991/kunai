/* 表格筛选（页面版）
 *
 * 第一张是主表（筛选对象），其余是条件表。
 * 对行筛选按第一列行名比对；对列筛选按表头列名比对。
 */
'use strict';

Pages.tool_tablefilter = function (view, it) {
  const S = {
    tables: [],
    res: null,
    params: { dir: 'row', how: 'all', ignoreCase: true, keepFirst: true },
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '用条件表裁决主表的行或列：差集、严格交集、并集',
  });

  const acts = document.getElementById('tk-actions');
  if (acts) acts.innerHTML = '<button class="btn sm" id="tf-csv">下载结果 CSV</button>'
    + '<button class="btn sm" id="tf-clear">清空</button>';

  ui.pane('数据',
    '<div class="tk-drop" id="tf-add">点击或拖入表格（第一张是主表，可继续添加条件表）</div>'
    + '<div class="tk-sec" id="tf-list"></div>'
    + '<div class="tk-note">对行筛选只比对<b>第一列</b>，条件表后面的列不参与判断；'
    + '对列筛选比对表头列名。</div>');

  ui.pane('参数',
    TK.field({
      key: 'params.dir', label: '筛选方向', type: 'select',
      options: [{ v: 'row', t: '对行筛选' }, { v: 'col', t: '对列筛选' }],
    }, S.params.dir)
    + TK.field({
      key: 'params.how', label: '筛选方式', type: 'select',
      options: [
        { v: 'all', t: '与其他所有文件共有（交集）' },
        { v: 'any', t: '与其他任一文件共有（并集）' },
        { v: 'diff', t: '筛选文件一独有（差集）' },
      ],
    }, S.params.how)
    + TK.field({ key: 'params.ignoreCase', label: '忽略大小写与首尾空格', type: 'switch' }, S.params.ignoreCase)
    + TK.field({ key: 'params.keepFirst', label: '列筛选时保留第一列', type: 'switch' }, S.params.keepFirst)
    + '<div class="tk-note">「独有」= 主表里没有被任何条件表命中的部分，用来剔掉已处理过的基因或样本。</div>');

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>典型场景</b>：主表是全部基因，条件表 A/B/C 是三批测序各自检出的基因——'
    + '取交集得到三批都测到的，取并集得到至少一批测到的，取差集得到三批都没测到的。</p>'
    + '<p><b>剔除样本</b>：主表是样本清单，条件表是已排除的样本，用「独有」一次剔干净。</p>'
    + '<p><b>注意</b>：主表里重复的行名不会被去重，会一并保留或剔除。'
    + '列筛选时第一列默认强制保留，否则结果会丢掉行名（可在参数里关掉）。</p>'
    + '</div>');

  if (!document.getElementById('tf-style')) {
    const st = document.createElement('style');
    st.id = 'tf-style';
    st.textContent = '#tk-plot .tk-table td{text-align:right;font-variant-numeric:tabular-nums}'
      + '#tk-plot .tk-table th{text-align:right}'
      + '#tk-plot .tk-table td:first-child,#tk-plot .tk-table th:first-child'
      + '{text-align:left;font-weight:600;position:sticky;left:0;background:#fff;z-index:1}'
      + '.tf-item{display:flex;align-items:center;gap:8px;font-size:12px;padding:6px 8px;'
      + 'border:1px solid #e4e9f3;border-radius:8px;margin-bottom:6px;background:#fbfcfe}'
      + '.tf-item.main{background:#f6f2fe;border-color:#ded3f7}'
      + '.tf-item b{color:#4a3a94}.tf-item .sp{flex:1}'
      + '.tf-item button{border:none;background:none;color:#9aa4b8;cursor:pointer}';
    document.head.appendChild(st);
  }

  function paintList() {
    const box = view.querySelector('#tf-list');
    if (!S.tables.length) { box.innerHTML = '<div class="tk-kv">还没有表格</div>'; return; }
    box.innerHTML = S.tables.map(function (t, i) {
      return '<div class="tf-item' + (i === 0 ? ' main' : '') + '"><b>'
        + (i === 0 ? '主表' : '条件' + i) + '</b>'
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
      ui.setPlot('<div class="empty" style="padding:40px 0">至少需要一张主表 + 一张条件表</div>');
      return;
    }
    const g = S.res.rows;
    const lim = Math.min(g.length, 200);
    const body = [];
    for (let r = 0; r < lim; r++) {
      body.push('<tr>' + g[r].map(function (v) {
        return r === 0 ? '<th>' + TK.esc(v) + '</th>' : '<td>' + TK.esc(v) + '</td>';
      }).join('') + '</tr>');
    }
    ui.setPlot('<div class="tk-table" style="max-height:100%;overflow:auto">'
      + '<table><thead>' + body[0] + '</thead><tbody>' + body.slice(1).join('') + '</tbody></table></div>');

    const m = S.res.meta;
    ui.setChips(
      '<span class="chip">主表 <b>' + (S.tables[0].grid.length - 1) + ' 行</b></span>'
      + '<span class="chip ok">保留 <b>' + m.kept + ' ' + m.unit + '</b></span>'
      + '<span class="chip">剔除 <b>' + (m.total - m.kept) + ' ' + m.unit + '</b></span>'
      + (g.length > lim ? '<span class="chip">预览前 ' + lim + ' 行</span>' : '')
    );
    ui.setStatus('条件表 ' + (S.tables.length - 1) + ' 张 · '
      + ({ all: '交集', any: '并集', diff: '差集' }[S.params.how]) + '：保留 '
      + m.kept + ' / ' + m.total + ' ' + m.unit);
  }

  function compute() {
    if (S.tables.length < 2) { S.res = null; paint(); return; }
    try {
      S.res = TT.filterTable(S.tables[0], S.tables.slice(1), S.params);
      paint();
    } catch (err) {
      console.error(err);
      Tools.toast(err.message, true);
    }
  }

  ui.bind(S, function () { compute(); });

  view.querySelector('#tf-csv').addEventListener('click', function () {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(TT.toCsv(S.res.rows), 'filter_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#tf-clear').addEventListener('click', function () {
    S.tables = []; S.res = null; paintList(); paint();
  });

  Tools.dropzone(view.querySelector('#tf-add'), '.csv,.tsv,.txt,.xlsx', async function (file) {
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

  Promise.all([
    fetch('/static/tools/tabletools/demo_main.csv', { cache: 'no-store' }).then(function (r) { return r.text(); }),
    fetch('/static/tools/tabletools/demo_cond1.csv', { cache: 'no-store' }).then(function (r) { return r.text(); }),
    fetch('/static/tools/tabletools/demo_cond2.csv', { cache: 'no-store' }).then(function (r) { return r.text(); }),
  ]).then(function (res) {
    S.tables.push({ name: '主表·地区汇总', grid: TT.trimGrid(Tools.parseCsv(res[0])) });
    S.tables.push({ name: '条件·销售额', grid: TT.trimGrid(Tools.parseCsv(res[1])) });
    S.tables.push({ name: '条件·产品A', grid: TT.trimGrid(Tools.parseCsv(res[2])) });
    paintList();
    compute();
  }).catch(function () { paintList(); });
};
