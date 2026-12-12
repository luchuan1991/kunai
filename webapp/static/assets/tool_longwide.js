/* 长宽数据互转（页面版）
 *
 * 宽表：每个变量独占一列；长表：主键 + 键列 + 值列。
 * 主键列支持多选，其余列熔成键值两列（宽→长）或把键列展开成表头（长→宽）。
 */
'use strict';

Pages.tool_longwide = function (view, it) {
  const S = {
    grid: null,
    res: null,
    params: {
      dir: 'w2l', idCols: [0],
      labelName: 'labels', valueName: 'value', dropNA: false,
      keyCol: 1, valCol: 2, dup: 'mean',
    },
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '宽表 ⇄ 长表；主键列可多选，键值列名可自定义',
  });

  const acts = document.getElementById('tk-actions');
  if (acts) acts.innerHTML = '<button class="btn sm" id="lw-csv">下载结果 CSV</button>';

  ui.pane('数据',
    '<div class="tk-drop" id="lw-file">拖入 CSV / XLSX（宽表或长表都行）</div>'
    + '<div class="tk-sec" id="lw-info"></div>'
    + '<div class="tk-note">宽表要求第一行是表头；长表要求第一列是主键、并且有一列是键、一列是值。</div>');

  ui.pane('参数',
    TK.field({
      key: 'params.dir', label: '转换形式', type: 'select',
      options: [{ v: 'w2l', t: '宽数据 → 长数据' }, { v: 'l2w', t: '长数据 → 宽数据' }],
    }, S.params.dir)
    + '<div class="tk-field" style="align-items:flex-start"><span><label>主键列</label></span>'
    + '<div id="lw-ids" style="flex:1;display:flex;flex-wrap:wrap;gap:6px;font-size:12px"></div></div>'
    + '<div id="lw-w2l">'
    + TK.field({ key: 'params.labelName', label: '新增列列名', type: 'text' }, S.params.labelName)
    + TK.field({ key: 'params.valueName', label: '含值列列名', type: 'text' }, S.params.valueName)
    + TK.field({ key: 'params.dropNA', label: '删除含 NA 的行', type: 'switch' }, S.params.dropNA)
    + '</div>'
    + '<div id="lw-l2w" style="display:none">'
    + '<div class="tk-field"><span><label>新增列源列</label></span><select class="tk-input" id="lw-key"></select></div>'
    + '<div class="tk-field"><span><label>含值列源列</label></span><select class="tk-input" id="lw-val"></select></div>'
    + TK.field({
      key: 'params.dup', label: '重复值处理', type: 'select',
      options: [
        { v: 'mean', t: '计算平均值' },
        { v: 'sum', t: '计算总计值' },
        { v: 'concat', t: '不做计算，空格拼接' },
      ],
    }, S.params.dup)
    + '<div class="tk-note">同一「主键 + 键」出现多次时才生效；选「拼接」会让整列变文本，慎用。</div>'
    + '</div>');

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>什么时候要长表</b>：ggplot2 / seaborn 的分组柱状、箱线、折线，'
    + '以及重复测量 ANOVA、混合效应模型、配对检验，输入都要求「一列分组、一列数值」。</p>'
    + '<p><b>什么时候要宽表</b>：DESeq2 / limma 的表达矩阵、SPSS 数据录入，'
    + '通常要求每列一个样本或变量。</p>'
    + '<p><b>主键列</b>可以多选：比如「编号 + 组别」两列都固定，转换后它们按原顺序排在最前。</p>'
    + '<p><b>长转宽的新列顺序</b>按源数据里首次出现的顺序排列，不会自动按字母排。</p>'
    + '</div>');

  if (!document.getElementById('tl-style')) {
    const st = document.createElement('style');
    st.id = 'tl-style';
    st.textContent = '#tk-plot .tk-table td{text-align:right;font-variant-numeric:tabular-nums}'
      + '#tk-plot .tk-table th{text-align:right}'
      + '#tk-plot .tk-table td:first-child,#tk-plot .tk-table th:first-child'
      + '{text-align:left;font-weight:600;position:sticky;left:0;background:#fff;z-index:1}'
      + '#lw-ids label{display:inline-flex;align-items:center;gap:4px;cursor:pointer;color:#3c465c}';
    document.head.appendChild(st);
  }

  function head() { return S.grid ? S.grid[0] : []; }

  function rebuildControls() {
    const h = head();
    const box = view.querySelector('#lw-ids');
    box.innerHTML = h.map(function (nm, i) {
      return '<label><input type="checkbox" value="' + i + '"'
        + (S.params.idCols.indexOf(i) >= 0 ? ' checked' : '') + '>' + TK.esc(nm) + '</label>';
    }).join('');
    box.querySelectorAll('input').forEach(function (cb) {
      cb.addEventListener('change', function () {
        const i = Number(cb.value);
        if (cb.checked) {
          if (S.params.idCols.indexOf(i) < 0) S.params.idCols.push(i);
        } else {
          S.params.idCols = S.params.idCols.filter(function (x) { return x !== i; });
        }
        if (!S.params.idCols.length) S.params.idCols = [0];
        compute();
      });
    });

    const opts = h.map(function (nm, i) { return '<option value="' + i + '">' + TK.esc(nm) + '</option>'; }).join('');
    view.querySelector('#lw-key').innerHTML = opts;
    view.querySelector('#lw-val').innerHTML = opts;
    view.querySelector('#lw-key').value = String(S.params.keyCol);
    view.querySelector('#lw-val').value = String(S.params.valCol);
  }

  function syncDir() {
    view.querySelector('#lw-w2l').style.display = S.params.dir === 'w2l' ? '' : 'none';
    view.querySelector('#lw-l2w').style.display = S.params.dir === 'l2w' ? '' : 'none';
  }

  function tableHtml(g, lim, title) {
    const n = Math.min(g.length, lim);
    const body = [];
    for (let r = 0; r < n; r++) {
      body.push('<tr>' + g[r].map(function (v, c) {
        return r === 0 ? '<th>' + TK.esc(v) + '</th>' : '<td>' + TK.esc(v) + '</td>';
      }).join('') + '</tr>');
    }
    return '<div style="flex:1;min-height:0;display:flex;flex-direction:column">'
      + '<div style="font-size:11.5px;color:#6c7789;margin-bottom:4px">' + title + '</div>'
      + '<div class="tk-table" style="max-height:none;overflow:auto;flex:1">'
      + '<table><thead>' + body[0] + '</thead><tbody>' + body.slice(1).join('') + '</tbody></table></div></div>';
  }

  function paint() {
    if (!S.res) return;
    ui.setPlot(
      '<div style="display:flex;flex-direction:column;gap:8px;height:100%">'
      + tableHtml(S.grid, 80, '原始数据 ' + (S.grid.length - 1) + ' 行 × ' + TT.nCols(S.grid) + ' 列')
      + '<div style="text-align:center;color:#8b95ab;font-size:12px">↓ '
      + (S.params.dir === 'w2l' ? '熔化成长表' : '展开成宽表') + '</div>'
      + tableHtml(S.res.rows, 120, '结果 ' + (S.res.rows.length - 1) + ' 行 × ' + TT.nCols(S.res.rows) + ' 列（导出取这张）')
      + '</div>'
    );
    let chip = '';
    if (S.params.dir === 'w2l' && S.res.meta.dropped) {
      chip = '<span class="chip warn">丢弃 ' + S.res.meta.dropped + ' 行缺失</span>';
    }
    if (S.params.dir === 'l2w' && S.res.meta.dupCells) {
      chip = '<span class="chip warn">' + S.res.meta.dupCells + ' 个重复格已合并</span>';
    }
    ui.setChips(
      '<span class="chip">原始 <b>' + (S.grid.length - 1) + ' × ' + TT.nCols(S.grid) + '</b></span>'
      + '<span class="chip">结果 <b>' + (S.res.rows.length - 1) + ' × ' + TT.nCols(S.res.rows) + '</b></span>'
      + chip
    );
    ui.setStatus((S.params.dir === 'w2l' ? '宽 → 长' : '长 → 宽') + '：'
      + (S.grid.length - 1) + ' 行变成 ' + (S.res.rows.length - 1) + ' 行');
  }

  function compute() {
    if (!S.grid) { ui.setStatus('先载入表格'); return; }
    try {
      S.res = S.params.dir === 'w2l'
        ? TT.wideToLong(S.grid, S.params)
        : TT.longToWide(S.grid, S.params);
      paint();
    } catch (err) {
      console.error(err);
      Tools.toast(err.message, true);
    }
  }

  ui.bind(S, function (path) {
    if (path === 'params.dir') syncDir();
    compute();
  });

  view.querySelector('#lw-key').addEventListener('change', function (e) {
    S.params.keyCol = Number(e.target.value);
    compute();
  });
  view.querySelector('#lw-val').addEventListener('change', function (e) {
    S.params.valCol = Number(e.target.value);
    compute();
  });

  view.querySelector('#lw-csv').addEventListener('click', function () {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(TT.toCsv(S.res.rows), 'longwide_' + S.params.dir + '_' + Tools.stamp() + '.csv');
  });

  Tools.dropzone(view.querySelector('#lw-file'), '.csv,.tsv,.txt,.xlsx', async function (file) {
    try {
      const rows = await XLSXRead(file);
      S.grid = TT.trimGrid(rows);
      if (!S.grid) { Tools.toast('表里没有数据', true); return; }
      S.params.idCols = [0];
      S.params.keyCol = Math.min(1, head().length - 1);
      S.params.valCol = Math.min(2, head().length - 1);
      rebuildControls();
      syncDir();
      compute();
      view.querySelector('#lw-info').innerHTML = '<b>已载入</b><div class="tk-kv">'
        + file.name + '：' + (S.grid.length - 1) + ' 行 × ' + TT.nCols(S.grid) + ' 列</div>';
      Tools.toast('已载入 ' + file.name);
    } catch (err) {
      Tools.toast('读取失败：' + err.message, true);
    }
  });

  fetch('/static/tools/tabletools/demo_wide.csv', { cache: 'no-store' })
    .then(function (r) { return r.text(); })
    .then(function (txt) {
      S.grid = TT.trimGrid(Tools.parseCsv(txt));
      rebuildControls();
      syncDir();
      compute();
    })
    .catch(function () { ui.setStatus('示例没载入，请上传表格'); });
};
