/* (O)PLS-DA 工具（页面版）：PCA / 得分图 / 置换检验三张图，共用一套样式 */

Pages.tool_plsda = function (view, it) {
  const S = {
    matrix: null, groups: [],
    ana: null,
    fig: 'pca',
    params: Object.assign({}, PC.DEFAULT_PARAMS, { nPerm: 200 }),
    style: Object.assign({}, PCRender.DEFAULT_STYLE, { width: 760, height: 620, colors: {}, title: '' }),
    titles: { pca: '', score: '', perm: '' },
  };
  const ui = TK.shell(view, { title: it.name, sub: '有监督判别 + 置换检验：R2Y 高不代表能用，看 Q2 与 p' });

  const stage = view.querySelector('.tk-stage');
  stage.insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="pl-figs">'
    + '<button class="tk-figbtn on" data-fig="pca">PCA</button>'
    + '<button class="tk-figbtn" data-fig="score">(O)PLS-DA</button>'
    + '<button class="tk-figbtn" data-fig="perm">置换检验</button></div>');

  ui.pane('数据',
    '<div class="tk-drop" id="pl-m">数据一：变量 × 样本矩阵</div>'
    + '<div class="tk-drop" id="pl-g">数据二：样本 → 分组</div>'
    + '<div class="tk-notes" id="pl-info"></div>'
    + '<div class="tk-row"><button class="btn sm" id="pl-vip">下载变量 VIP 表</button>'
    + '<button class="btn sm" id="pl-perm">下载置换结果</button></div>'
    + '<div class="tk-hint">样本名要与分组表完全一致；对不上的样本会被剔除。</div>');

  ui.pane('参数',
    TK.field({ key: 'params.method', label: '算法', type: 'select',
      options: [{ v: 'OPLS-DA', t: 'OPLS-DA' }, { v: 'PLS-DA', t: 'PLS-DA' }] }, S.params.method)
    + TK.field({ key: 'params.conf', label: '置信水平', type: 'number', num: true, step: 0.01, min: 0.5, max: 0.999 }, S.params.conf)
    + TK.field({ key: 'params.nComp', label: '主成分数', type: 'number', num: true, min: 1, max: 5 }, S.params.nComp)
    + TK.field({ key: 'params.nOrtho', label: '正交成分数', type: 'number', num: true, min: 0, max: 3 }, S.params.nOrtho)
    + TK.field({ key: 'params.nPerm', label: '置换次数', type: 'number', num: true, step: 50, min: 20, max: 2000 }, S.params.nPerm)
    + TK.field({ key: 'params.transform', label: '数据变换', type: 'select',
      options: [{ v: 'log10', t: 'log10' }, { v: 'log2', t: 'log2' }, { v: 'none', t: '不变换' }] }, S.params.transform)
    + TK.field({ key: 'params.scale', label: '标度', type: 'select',
      options: [{ v: 'center', t: '中心化' }, { v: 'uv', t: 'UV' }, { v: 'pareto', t: 'Pareto' }] }, S.params.scale)
    + '<div class="tk-row"><button class="btn sm primary" id="pl-run">重算</button></div>'
    + '<div class="tk-note">OPLS 不会让 Q2 变高：它把 PLS 的成分旋转成正交 + 预测两部分，'
    + '预测结果与 A+1 个成分的 PLS 等价。它的价值在解释，不在判别力。</div>');

  ui.pane('样式',
    '<div class="tk-sec" id="pl-colors"></div>'
    + TK.field({ key: 'style.pointSize', label: '点大小', type: 'range', min: 3, max: 14, step: 1 }, S.style.pointSize)
    + TK.field({ key: 'style.showLabels', label: '样本标签', type: 'switch' }, S.style.showLabels)
    + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 18, step: 1 }, S.style.labelSize)
    + TK.field({ key: 'style.ellipse', label: '置信椭圆', type: 'switch' }, S.style.ellipse)
    + TK.field({ key: 'style.ellipseMode', label: '椭圆范围', type: 'select',
      options: [{ v: 'sd', t: '1 标准差' }, { v: 'chi2', t: '95% χ²' }, { v: 'hotelling', t: 'Hotelling T²' }] }, S.style.ellipseMode)
    + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
    + TK.field({ key: 'style.title', label: '当前图标题', type: 'text' }, S.titles[S.fig])
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>三张图</b>：PCA 看无监督分散；得分图看有监督分离（PLS 用 t1/t2，OPLS 用 Tp/To）；'
    + '置换检验看模型是不是碰巧拟合出来的。</p>'
    + '<p><b>指标</b>：R2Y 是训练集拟合（必高）；Q2 是留一交叉验证的预测力，&lt;0.4 基本不能用于预测；'
    + 'pR2Y/pQ2 &lt;0.05 表示优于随机。</p>'
    + '<p><b>小样本警告</b>：8 样本 × 50 变量能把 R2Y 做到 0.98，但 Q2 只有 0.5 上下。'
    + '这种模型只能筛变量，不能声称可判别。</p>'
    + '</div>');

  function paint() {
    if (!S.ana) return;
    const st = Object.assign({}, S.style, { title: S.titles[S.fig] || '' });
    const svg = S.fig === 'pca' ? PCRender.figPCA(S.ana, st)
      : S.fig === 'score' ? PCRender.figScore(S.ana, st) : PCRender.figPerm(S.ana, st);
    ui.setPlot(svg);
    const s = S.ana.stats;
    ui.setChips('<span class="chip">样本 <b>' + S.ana.n + '</b> · 变量 <b>' + S.ana.p + '</b></span>'
      + '<span class="chip">' + s.method + '</span>'
      + '<span class="chip">R2X <b>' + s.r2x.toFixed(3) + '</b></span>'
      + '<span class="chip">R2Y <b>' + s.r2y.toFixed(3) + '</b></span>'
      + '<span class="chip' + (s.q2 >= 0.5 ? ' ok' : ' warn') + '">Q2 <b>' + s.q2.toFixed(3) + '</b></span>'
      + '<span class="chip' + (s.pR2Y < 0.05 ? ' ok' : ' err') + '">pR2Y <b>' + s.pR2Y.toFixed(3) + '</b></span>'
      + '<span class="chip' + (s.pQ2 < 0.05 ? ' ok' : ' err') + '">pQ2 <b>' + s.pQ2.toFixed(3) + '</b></span>');
    ui.setStatus(S.ana.n + ' 样本 × ' + S.ana.p + ' 变量；' + s.method
      + (s.method === 'OPLS-DA' ? '（' + s.nOrtho + ' 正交 + 1 预测）' : '（' + s.nComp + ' 成分）')
      + '；置换 ' + S.params.nPerm + ' 次');
  }

  function compute() {
    try {
      const gmap = {};
      S.groups.forEach((g) => { gmap[g.sample] = g.group; });
      const m = S.matrix;
      const keep = m.samples.filter((s) => gmap[s]);
      if (keep.length < 4) throw new Error('与分组表对得上的样本不足 4 个');
      const Xs = keep.map((s) => {
        const j = m.samples.indexOf(s);
        return m.ids.map((_, i) => m.X[i][j]);
      });
      const groupOf = {};
      keep.forEach((s) => { groupOf[s] = gmap[s]; });
      S.ana = PC.analyze({ ids: m.ids, samples: keep, X: Xs, groupOf }, S.params);
      const info = view.querySelector('#pl-info');
      if (info) {
        const warn = (S.ana.warn || []).join('；');
        info.innerHTML = '<div class="tk-note">' + keep.length + ' 个样本参与建模，' + S.ana.groups.length + ' 组'
          + (keep.length < m.samples.length ? '（' + (m.samples.length - keep.length) + ' 个未匹配被剔除）' : '')
          + (warn ? '<br>' + TK.esc(warn) : '') + '</div>';
      }
      const colors = view.querySelector('#pl-colors');
      if (colors) {
        colors.innerHTML = '<b>分组颜色</b>' + S.ana.groups.map((g, i) =>
          '<div class="tk-field"><span>' + TK.esc(g) + '</span><input class="tk-color" type="color" data-group="' + TK.esc(g)
          + '" value="' + ((S.style.colors && S.style.colors[g]) || PC.PALETTE[i % PC.PALETTE.length]) + '"></div>').join('');
        colors.querySelectorAll('input[data-group]').forEach((el) => {
          el.addEventListener('input', () => { S.style.colors[el.dataset.group] = el.value; paint(); });
        });
      }
      paint();
    } catch (err) {
      console.error(err);
      Tools.toast(err.message, true);
    }
  }

  function fromMatrix(rows) {
    const head = rows[0].slice(1).map((s) => String(s).trim());
    const ids = [], X = [];
    rows.slice(1).forEach((r) => {
      if (!r[0]) return;
      ids.push(String(r[0]).trim());
      X.push(head.map((_, j) => Number(String(r[j + 1] == null ? '' : r[j + 1])) || 0));
    });
    S.matrix = { ids, samples: head, X };
  }
  function fromGroups(rows) {
    const start = /group|组|class|label/i.test(String(rows[0][1] || '')) ? 1 : 0;
    S.groups = rows.slice(start).filter((r) => r[0]).map((r) => ({ sample: String(r[0]).trim(), group: String(r[1] || '').trim() }));
  }

  ui.bind(S, () => paint());
  view.querySelector('#pl-figs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-fig]');
    if (!b) return;
    S.fig = b.dataset.fig;
    view.querySelectorAll('#pl-figs .tk-figbtn').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.querySelector('#pl-run').addEventListener('click', compute);
  view.querySelector('#pl-vip').addEventListener('click', () => {
    if (!S.ana) return;
    const rows = S.ana.ids.map((id, i) => ({ id, vip: S.ana.pls.vip[i] })).sort((a, b) => b.vip - a.vip);
    Tools.download('variable,VIP,rank\n' + rows.map((r, i) => [r.id, r.vip.toFixed(6), i + 1].join(',')).join('\n'),
      'plsda_VIP_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#pl-perm').addEventListener('click', () => {
    if (!S.ana) return;
    const p = S.ana.perm;
    Tools.download('corr,R2Y,Q2\n' + p.corr.map((c, i) => [c.toFixed(4), p.r2y[i].toFixed(6), p.q2[i].toFixed(6)].join(',')).join('\n'),
      'plsda_perm_' + Tools.stamp() + '.csv');
  });

  Tools.dropzone(view.querySelector('#pl-m'), '.csv,.tsv,.txt,.xlsx', async (f) => {
    try { fromMatrix((await XLSXRead(f)).map((r) => r.slice())); compute(); Tools.toast('矩阵已载入'); }
    catch (e) { Tools.toast('读取失败：' + e.message, true); }
  });
  Tools.dropzone(view.querySelector('#pl-g'), '.csv,.tsv,.txt,.xlsx', async (f) => {
    try { fromGroups((await XLSXRead(f)).map((r) => r.slice())); compute(); Tools.toast('分组已载入'); }
    catch (e) { Tools.toast('读取失败：' + e.message, true); }
  });

  ui.onExport(() => 'plsda_' + S.fig + '_' + Tools.stamp());

  Promise.all([
    fetch('/static/tools/plsda/demo_matrix.csv', { cache: 'no-store' }).then((r) => r.text()),
    fetch('/static/tools/plsda/demo_groups.csv', { cache: 'no-store' }).then((r) => r.text()),
  ]).then(([tm, tg]) => {
    fromMatrix(Tools.parseCsv(tm));
    fromGroups(Tools.parseCsv(tg));
    compute();
  }).catch((err) => { console.warn(err); ui.setStatus('示例数据没载入，请上传矩阵与分组'); });
};
