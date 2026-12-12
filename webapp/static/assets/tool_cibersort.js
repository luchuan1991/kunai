/* CIBERSORT 免疫浸润：三个文件 → 服务端 nu-SVR 反卷积 → 堆积柱状图 / 箱线图 */
Pages.tool_cibersort = function (view, it) {
  const S = {
    sig: null, bulk: null, grp: null,
    res: null, fig: 'stacked',
    params: { nu: 0.25, C: 1.0, qn: true },
    style: Object.assign({}, CS.DEFAULTS, { title: '', xLabel: '', yLabel: 'Relative Abundance(%)' }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '单细胞签名矩阵 + bulk 表达谱 → 每个样本的细胞类型比例',
  });

  const stage = view.querySelector('.tk-stage');
  stage.insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="cb-figs">'
    + '<button class="tk-figbtn on" data-fig="stacked">堆积柱状图</button>'
    + '<button class="tk-figbtn" data-fig="box">箱线图</button>'
    + '<button class="tk-figbtn" data-fig="table">结果表</button></div>');

  const zones = [
    { id: 'cb-sig', key: 'sig', label: '参考数据', ph: '签名矩阵 CSV / Seurat 的 .rds / .h5ad' },
    { id: 'cb-bulk', key: 'bulk', label: '表达矩阵', ph: 'bulk RNA-seq：首列基因，其余列样本' },
    { id: 'cb-grp', key: 'grp', label: '样本分组', ph: '两列（样本、分组）或 样本×分组 的 0/1 宽表' },
  ];

  ui.pane('数据',
    zones.map((z) =>
      '<div style="margin-bottom:10px">'
      + '<div style="font-size:12px;color:#3a4252;font-weight:600;margin-bottom:4px">' + z.label + '</div>'
      + '<div class="tk-drop" id="' + z.id + '">' + z.ph
      + '<div class="tk-hint" id="' + z.id + '-name" style="margin-top:4px">未选择文件</div></div></div>').join('')
    + '<div class="tk-row"><button class="btn sm primary" id="cb-run">运行反卷积</button>'
    + '<button class="btn sm" id="cb-demo">示例数据</button>'
    + '<button class="btn sm" id="cb-csv">导出结果表</button></div>'
    + '<div class="tk-table" id="cb-table" style="max-height:180px"></div>'
    + '<div class="tk-hint">参考数据里 <b>.rds 需要能被本机 librdata 解析</b>；Seurat 对象通常解析不了，'
    + '此时按提示在 R 里导出签名矩阵即可（<code>AverageExpression</code> 一行）。'
    + '表达矩阵与分组表的样本名必须完全一致。</div>');

  ui.pane('参数',
    TK.field({ key: 'params.nu', label: 'nu（nu-SVR）', type: 'range', min: 0.1, max: 0.9, step: 0.05 }, S.params.nu)
    + TK.field({ key: 'params.C', label: '惩罚系数 C', type: 'number', num: true, min: 0.05, max: 100, step: 0.05 }, S.params.C)
    + TK.field({ key: 'params.qn', label: '分位数归一化', type: 'switch' }, S.params.qn)
    + '<div class="tk-note">nu 控制支持向量的比例（CIBERSORT 默认 0.25）；C 越大拟合越紧、越容易过拟合。'
    + '分位数归一化把每个 bulk 样本的分布对齐到签名矩阵，跨平台数据建议开着。</div>'
    + TK.field({ key: 'style.title', label: '标题', type: 'text' }, S.style.title)
    + TK.field({ key: 'style.xLabel', label: 'x轴标题', type: 'text', ph: '留空：柱状图 Sample type / 箱线图 Cell type' }, S.style.xLabel)
    + TK.field({ key: 'style.yLabel', label: 'y轴标题', type: 'text' }, S.style.yLabel));

  ui.pane('样式',
    TK.field({ key: 'style.barGap', label: '组内样本间距', type: 'range', min: 0, max: 0.6, step: 0.02 }, S.style.barGap)
    + TK.field({ key: 'style.groupGap', label: '组间距', type: 'range', min: 0, max: 2, step: 0.05 }, S.style.groupGap)
    + TK.field({ key: 'style.boxWidth', label: '箱体宽度', type: 'range', min: 0.3, max: 1, step: 0.02 }, S.style.boxWidth)
    + TK.field({ key: 'style.showPoints', label: '箱线图叠散点', type: 'switch' }, S.style.showPoints)
    + TK.field({ key: 'style.showP', label: '组间显著性标记', type: 'switch' }, S.style.showP)
    + '<div class="tk-sec">字号与画布</div>'
    + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.tickSize)
    + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.legendSize)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>它做什么</b>：用单细胞数据当"参考"，把 bulk RNA-seq 的混合表达谱拆成若干细胞类型的比例。'
    + '参考来自你上传的单细胞对象（或用它导出的签名矩阵），不是固定的 LM22——这一点和经典 CIBERSORT 不同，'
    + '所以能适配你自己的组织与细胞注释体系。</p>'
    + '<p><b>算法</b>：对每个样本解一个 nu-SVR（线性核，nu=0.25、C=1），'
    + '系数即各细胞类型比例；负值截零后归一化到 1。这与 Newman 等 2015 的 CIBERSORT 主干一致，'
    + '但有两点不同：<b>没有置换检验</b>（不输出 deconvolution P-value），'
    + '且用 scikit-learn 求解，数值上与 R 的 e1071 可能有 1e-3 级差异。</p>'
    + '<p><b>两张图</b>：堆积柱状图看每个样本的构成（顶部灰条是分组）；'
    + '箱线图看每种细胞类型在两组间的分布，星号是 Mann-Whitney U 检验的结果'
    + '（* p&lt;0.05，** p&lt;0.01，*** p&lt;0.001，ns 不显著）。</p>'
    + '<p><b>三个必须提醒的点</b>：① 反卷积给的是<b>相对比例</b>，不是绝对数量，'
    + '某类比例升高可能是它真变多、也可能是别的类型变少；'
    + '② 比例之和恒为 1，所以各类型之间<b>不独立</b>，别把 5 个类型的 p 值当 5 个独立结论；'
    + '③ 结果高度依赖签名矩阵的质量——注释粒度太细、marker 不自洽，反卷积就会给出看似合理但无意义的数字。</p>'
    + '</div>');

  function setFile(key, file, id) {
    S[key] = file;
    const el = view.querySelector('#' + id + '-name');
    if (el) el.textContent = file ? file.name + '（' + (file.size / 1024).toFixed(1) + ' KB）' : '未选择文件';
  }

  zones.forEach((z) => {
    Tools.dropzone(view.querySelector('#' + z.id), '.csv,.tsv,.txt,.rds,.h5ad', async (f) => {
      setFile(z.key, f, z.id);
      Tools.toast('已选择 ' + f.name);
    });
  });

  function figTable() {
    const r = S.res;
    const head = ['细胞类型'].concat(r.samples.map((s) => s + '(' + (r.groups[r.samples.indexOf(s)] || '') + ')'));
    return '<div class="tk-table" style="max-height:100%;overflow:auto"><table><thead><tr>'
      + head.map((h) => '<th>' + TK.esc(h) + '</th>').join('') + '</tr></thead><tbody>'
      + r.cellTypes.map((t, ti) => '<tr><td style="font-weight:600">' + TK.esc(t) + '</td>'
        + r.fractions[ti].map((v) => '<td>' + (v * 100).toFixed(1) + '</td>').join('') + '</tr>').join('')
      + '</tbody></table></div>';
  }

  function paint() {
    if (!S.res) return;
    const r = S.res;
    if (S.fig === 'table') ui.setPlot(figTable());
    else if (S.fig === 'box') ui.setPlot(CS.renderBox(r, S.style));
    else ui.setPlot(CS.renderStacked(r, S.style));

    const m = r.meta || {};
    ui.setChips('<span class="chip ok">细胞类型 <b>' + r.cellTypes.length + '</b></span>'
      + '<span class="chip">样本 <b>' + r.samples.length + '</b></span>'
      + '<span class="chip">分组 <b>' + new Set(r.groups).size + '</b></span>'
      + '<span class="chip">共同基因 <b>' + (m.nGenesCommon || 0) + '</b></span>'
      + '<span class="chip">来源 ' + TK.esc(m.source || '—') + '</span>');
    ui.setStatus('nu-SVR（nu=' + (m.nu != null ? m.nu : S.params.nu) + '，C=' + (m.C != null ? m.C : S.params.C)
      + (m.quantileNorm ? '，分位数归一化' : '') + '）；比例按样本归一化，不含置换检验 p 值');

    const tbl = view.querySelector('#cb-table');
    if (tbl) {
      /* 按分组汇总（不是按样本）——列数应等于分组数 */
      const gOrder = [];
      r.groups.forEach((g) => { if (gOrder.indexOf(g) < 0) gOrder.push(g); });
      tbl.innerHTML = '<table><thead><tr><th>细胞类型</th>'
        + gOrder.map((g) => '<th>' + TK.esc(g) + '</th>').join('') + '</tr></thead><tbody>'
        + r.cellTypes.map((t, ti) => {
          const byG = {};
          r.groups.forEach((g, si) => { (byG[g] = byG[g] || []).push(r.fractions[ti][si]); });
          return '<tr><td>' + TK.esc(t) + '</td>'
            + gOrder.map((g) => {
              const arr = byG[g] || [];
              const m = arr.length ? arr.reduce((a, b) => a + b, 0) / arr.length : 0;
              return '<td>' + (m * 100).toFixed(1) + '%</td>';
            }).join('')
            + '</tr>';
        }).join('') + '</tbody></table>';
    }
  }

  async function run() {
    if (!S.sig || !S.bulk || !S.grp) {
      Tools.toast('三个文件都要选：参考数据、表达矩阵、分组表', true);
      return;
    }
    const btn = view.querySelector('#cb-run');
    btn.disabled = true;
    ui.setStatus('正在反卷积…');
    try {
      const fd = new FormData();
      fd.append('sig', S.sig, S.sig.name);
      fd.append('bulk', S.bulk, S.bulk.name);
      fd.append('group', S.grp, S.grp.name);
      fd.append('nu', String(S.params.nu));
      fd.append('C', String(S.params.C));
      fd.append('qn', S.params.qn ? 'true' : 'false');
      const resp = await fetch('/api/cibersort/run', { method: 'POST', body: fd });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || ('HTTP ' + resp.status));
      S.res = data;
      paint();
      Tools.toast('反卷积完成：' + data.cellTypes.length + ' 类 × ' + data.samples.length + ' 样本');
    } catch (err) {
      console.error(err);
      ui.setStatus('反卷积失败：' + err.message);
      Tools.toast('失败：' + err.message, true);
    } finally {
      btn.disabled = false;
    }
  }

  ui.bind(S, () => paint());

  view.querySelector('#cb-figs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-fig]');
    if (!b) return;
    S.fig = b.dataset.fig;
    view.querySelectorAll('#cb-figs .tk-figbtn').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.querySelector('#cb-run').addEventListener('click', run);
  view.querySelector('#cb-csv').addEventListener('click', () => {
    if (!S.res) return;
    Tools.download(CS.tableCsv(S.res), 'cibersort_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#cb-demo').addEventListener('click', loadDemo);

  ui.onExport(() => 'cibersort_' + S.fig + '_' + Tools.stamp());

  async function grab(name) {
    const r = await fetch('/static/tools/cibersort/' + name);
    const b = await r.blob();
    return new File([b], name);
  }

  async function loadDemo() {
    try {
      S.sig = await grab('demo_signature.csv');
      S.bulk = await grab('demo_bulk.csv');
      S.grp = await grab('demo_group.csv');
      ['cb-sig', 'cb-bulk', 'cb-grp'].forEach((id, i) => {
        const f = [S.sig, S.bulk, S.grp][i];
        const el = view.querySelector('#' + id + '-name');
        if (el) el.textContent = f.name + '（示例）';
      });
      await run();
    } catch (err) {
      Tools.toast('示例数据取不到：' + err.message, true);
    }
  }

  (async function init() { loadDemo(); })();
};
