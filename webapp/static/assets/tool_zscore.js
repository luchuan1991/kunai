/* Z-score 工具（页面版） */

Pages.tool_zscore = function (view, it) {
  const S = {
    matrixRows: [], groupRows: [], compareRows: [],
    matrix: null, groups: [], compare: [],
    res: null, name: 'zscore',
    params: { controlGroup: '', transform: 'none', sortBy: 'input', clipZ: 0 },
    style: Object.assign({}, ZS.DEFAULT_STYLE, { width: 760, height: 700, colors: {} }),
  };
  const ui = TK.shell(view, { title: it.name, sub: '每个代谢物一行，横轴是相对对照组的 z 值' });

  ui.pane('数据',
    '<div class="tk-drop" id="zs-m">数据一：变量 × 样本矩阵（拖入 CSV/XLSX）</div>'
    + '<div class="tk-drop" id="zs-g">数据二：样本 → 分组（两列）</div>'
    + '<div class="tk-drop" id="zs-c">数据三：比较组（一行两列，第二列是对照）</div>'
    + '<div class="tk-sec" id="zs-cmp"></div>'
    + '<div class="tk-note">比较组文件写 <code>B, A</code> 时：<b>A 是对照</b>，B 的点整体偏移。'
    + '下面可改对照组来核对方向。</div>');

  ui.pane('参数',
    '<div class="tk-field"><label>对照组</label><select class="tk-input" id="zs-ctrl"></select></div>'
    + TK.field({ key: 'params.transform', label: '数据变换', type: 'select',
      options: [{ v: 'none', t: '不变换' }, { v: 'log10', t: 'log10' }, { v: 'log2', t: 'log2' }] }, S.params.transform)
    + TK.field({ key: 'params.sortBy', label: '行排序', type: 'select',
      options: [{ v: 'input', t: '按输入顺序' }, { v: 'effect', t: '按组间差异' }] }, S.params.sortBy)
    + TK.field({ key: 'params.clipZ', label: 'Z 截断', type: 'number', num: true, min: 0, ph: '0=不截断' }, S.params.clipZ)
    + '<div class="tk-note">不取对数时，若对照组组内变异极小，z 会被放大到十几——这是"相对自己的对照"，'
    + '不代表生物学差异更大。</div>'
    + '<div class="tk-row"><button class="btn sm" id="zs-zcsv">下载 Z 值表</button></div>');

  ui.pane('样式',
    '<div class="tk-sec" id="zs-colors"></div>'
    + TK.field({ key: 'style.pointSize', label: '点大小', type: 'range', min: 2, max: 14, step: 0.5 }, S.style.pointSize)
    + TK.field({ key: 'style.jitter', label: '行内抖动', type: 'range', min: 0, max: 1.4, step: 0.05 }, S.style.jitter)
    + TK.field({ key: 'style.showMean', label: '显示组均值', type: 'switch' }, S.style.showMean)
    + TK.field({ key: 'style.zeroLine', label: '零线', type: 'switch' }, S.style.zeroLine)
    + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
    + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 18, step: 1 }, S.style.labelSize)
    + TK.field({ key: 'style.title', label: '标题', type: 'text' }, S.style.title)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>算法</b>：z = (x − 对照组均值) / 对照组标准差；对照组取比较组文件第二列。</p>'
    + '<p><b>别用它判显著</b>：z 是相对自己对照组的偏离，跨代谢物不可比；「z&gt;2 算差异」不是统计结论。</p>'
    + '<p><b>样本要求</b>：对照组至少 2 个重复，少于 3 个时标准差极不稳定，面板会给警告。</p>'
    + '</div>');

  function paint() {
    if (!S.res) return;
    ui.setPlot(ZS.render(S.res, S.style));
    const r = S.res;
    const uniq = Array.from(new Set(r.groups));
    ui.setChips(uniq.map((g) => '<span class="chip">' + TK.esc(g) + ' <b>n=' + r.groups.filter((x) => x === g).length + '</b></span>').join('')
      + '<span class="chip">对照 <b>' + TK.esc(r.control) + '</b></span>'
      + '<span class="chip">z <b>' + r.zMin.toFixed(2) + ' ~ ' + r.zMax.toFixed(2) + '</b></span>');
    ui.setStatus(r.ids.length + ' 个特征 × ' + r.samples.length + ' 个样本；比较 ' + r.caseG + ' / ' + r.control);
  }

  function compute() {
    try {
      const gmap = {};
      S.groups.forEach((g) => { gmap[g.sample] = g.group; });
      S.res = ZS.analyze({
        ids: S.matrix.ids, samples: S.matrix.samples, X: S.matrix.X,
        groupOf: gmap, compare: S.compare,
      }, S.params);
      const sel = view.querySelector('#zs-ctrl');
      const uniq = Array.from(new Set(S.res.groups));
      sel.innerHTML = uniq.map((g) => '<option value="' + TK.esc(g) + '"' + (g === S.res.control ? ' selected' : '') + '>' + TK.esc(g) + '</option>').join('');
      const cmp = view.querySelector('#zs-cmp');
      if (cmp) cmp.innerHTML = '<b>比较方向</b><div class="tk-kv">' + TK.esc(S.res.caseG) + ' 相对 ' + TK.esc(S.res.control) + '（对照）</div>';
      const colors = view.querySelector('#zs-colors');
      if (colors) {
        colors.innerHTML = '<b>分组颜色</b>' + uniq.map((g, i) =>
          '<div class="tk-field"><span>' + TK.esc(g) + '</span><input class="tk-color" type="color" data-group="' + TK.esc(g)
          + '" value="' + ((S.style.colors && S.style.colors[g]) || ZS.PALETTE[i % ZS.PALETTE.length]) + '"></div>').join('');
        colors.querySelectorAll('input[data-group]').forEach((el) => {
          el.addEventListener('input', () => { S.style.colors[el.dataset.group] = el.value; paint(); });
        });
      }
      paint();
      if (S.res.warn.length) Tools.toast(S.res.warn[0], true);
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      Tools.toast(err.message, true);
    }
  }

  function fromMatrix(rows) {
    S.matrixRows = rows;
    const head = rows[0].slice(1).map((s) => String(s).trim());
    const ids = [], X = [];
    rows.slice(1).forEach((r) => {
      if (!r[0]) return;
      ids.push(String(r[0]).trim());
      X.push(head.map((_, j) => {
        const v = Number(String(r[j + 1] == null ? '' : r[j + 1]).replace(/,/g, ''));
        return isFinite(v) ? v : 0;
      }));
    });
    S.matrix = { ids, samples: head, X };
  }
  function fromGroups(rows) {
    const start = /group|组|class|label/i.test(String(rows[0][1] || '')) ? 1 : 0;
    S.groups = rows.slice(start).filter((r) => r[0]).map((r) => ({ sample: String(r[0]).trim(), group: String(r[1] || '').trim() }));
  }
  function fromCompare(rows) {
    const idx = /group|组|class|compare/i.test(String(rows[0][0] || '')) ? 1 : 0;
    const r = rows[idx] || ['', ''];
    S.compare = [String(r[0] || '').trim(), String(r[1] || '').trim()];
  }

  ui.bind(S, () => paint());
  view.querySelector('#zs-ctrl').addEventListener('change', (e) => {
    S.params.controlGroup = e.target.value;
    compute();
  });
  view.querySelector('#zs-zcsv').addEventListener('click', () => {
    if (!S.res) return;
    Tools.download(ZS.toCsv(S.res), 'zscore_' + Tools.stamp() + '.csv');
  });

  [['#zs-m', (rows) => { fromMatrix(rows); compute(); }],
   ['#zs-g', (rows) => { fromGroups(rows); compute(); }],
   ['#zs-c', (rows) => { fromCompare(rows); compute(); }]].forEach(([sel, apply]) => {
    Tools.dropzone(view.querySelector(sel), '.csv,.tsv,.txt,.xlsx', async (file) => {
      try {
        const rows = await XLSXRead(file);
        apply(rows.map((r) => r.slice()));
        Tools.toast('已载入 ' + file.name);
      } catch (err) { Tools.toast('读取失败：' + err.message, true); }
    });
  });

  ui.onExport(() => 'zscore_' + Tools.stamp());

  Promise.all([
    fetch('/static/tools/zscore/demo_matrix.csv', { cache: 'no-store' }).then((r) => r.text()),
    fetch('/static/tools/zscore/demo_groups.csv', { cache: 'no-store' }).then((r) => r.text()),
    fetch('/static/tools/zscore/demo_compare.csv', { cache: 'no-store' }).then((r) => r.text()),
  ]).then(([tm, tg, tc]) => {
    fromMatrix(Tools.parseCsv(tm));
    fromGroups(Tools.parseCsv(tg));
    fromCompare(Tools.parseCsv(tc));
    compute();
  }).catch((err) => {
    console.warn(err);
    ui.setStatus('示例数据没载入，请上传三张表');
  });
};
