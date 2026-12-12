/* WGCNA（页面版）：软阈值 → 模块 → 模块-性状 → 核心基因 */
Pages.tool_wgcna = function (view, it) {
  const S = {
    res: null, fig: 'sft', mod: 0, busy: false,
    params: { sdCut: 0.5, signed: true, power: 0, mergeCut: 0.25, minModule: 30, sensitivity: 2 },
    style: Object.assign({}, WF.S, { topNode: 30, edgeCut: 0.1, width: 760, height: 520 }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '软阈值 → 共表达模块 → 模块-性状关联 → 核心基因',
  });

  const stage = view.querySelector('.tk-stage');
  stage.insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="wg-figs">'
    + '<button class="tk-figbtn on" data-fig="sft">软阈值 R²</button>'
    + '<button class="tk-figbtn" data-fig="meanK">平均连接度</button>'
    + '<button class="tk-figbtn" data-fig="hist">连接度分布</button>'
    + '<button class="tk-figbtn" data-fig="sftcheck">无尺度检验</button>'
    + '<button class="tk-figbtn" data-fig="dendro">聚类树</button>'
    + '<button class="tk-figbtn" data-fig="modcor">模块相关</button>'
    + '<button class="tk-figbtn" data-fig="trait">模块-性状</button>'
    + '<button class="tk-figbtn" data-fig="mmgs">MM-GS 散点</button>'
    + '<button class="tk-figbtn" data-fig="net">核心基因网络</button>'
    + '</div>');

  ui.pane('数据',
    '<div class="tk-drop" id="wg-drop1">数据一：基因 × 样本表达矩阵（已标准化，不得有空值/NA）</div>'
    + '<textarea class="tk-input tk-area" id="wg-1" spellcheck="false" style="height:100px" '
    + 'placeholder="id&#9;A1&#9;A2&#9;A3&#10;gene1&#9;6.61&#9;6.73&#9;6.06"></textarea>'
    + '<div class="tk-drop" id="wg-drop2">数据二：样本 × 表型（首列样本名，须与数据一一致）</div>'
    + '<textarea class="tk-input tk-area" id="wg-2" spellcheck="false" style="height:70px" '
    + 'placeholder="Sample&#9;A&#9;B&#10;A1&#9;1&#9;0"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="wg-run">跑 WGCNA</button>'
    + '<button class="btn sm" id="wg-demo">示例数据</button>'
    + '<button class="btn sm" id="wg-csv">导出模块基因</button></div>'
    + '<div class="tk-hint">不要用差异基因做 WGCNA——差异基因本身会聚成单个模块，软阈值失效。'
    + '样本数 &lt; 15 时模块边界不稳定，结论要谨慎。</div>');

  ui.pane('参数',
    TK.field({ key: 'params.sdCut', label: '标准差阈值', type: 'number', num: true, min: 0, step: 0.1 }, S.params.sdCut)
    + '<div class="tk-field"><label>network type</label><select class="tk-input" id="wg-type">'
    + '<option value="signed">signed（保留方向）</option>'
    + '<option value="unsigned">unsigned（忽略方向）</option></select></div>'
    + TK.field({ key: 'params.power', label: '权重参数 power（0=自适应）', type: 'number', num: true, min: 0, max: 30, step: 1 }, S.params.power)
    + TK.field({ key: 'params.mergeCut', label: '模块合并阈值', type: 'number', num: true, min: 0, max: 1, step: 0.05 }, S.params.mergeCut)
    + TK.field({ key: 'params.minModule', label: '模块最小基因数', type: 'number', num: true, min: 5, step: 5 }, S.params.minModule)
    + TK.field({ key: 'params.sensitivity', label: '切割灵敏度（2–4）', type: 'number', num: true, min: 1, max: 4, step: 1 }, S.params.sensitivity)
    + TK.field({ key: 'style.topNode', label: '节点阈值（网络图）', type: 'number', num: true, min: 5, max: 80, step: 5 }, S.style.topNode)
    + TK.field({ key: 'style.edgeCut', label: '连线阈值（网络图）', type: 'number', num: true, min: 0, max: 1, step: 0.02 }, S.style.edgeCut)
    + '<div class="tk-note">power 选 0 时按「signed R² 首次 ≥ 0.8」自动选；选不出会退回 R² 最高的那个。'
    + '灵敏度越大切得越细、模块越多。</div>');

  ui.pane('样式',
    '<div class="tk-field"><label>当前模块（散点/网络图）</label><select class="tk-input" id="wg-mod"></select></div>'
    + TK.field({ key: 'style.pointSize', label: '点大小', type: 'range', min: 1.5, max: 6, step: 0.1 }, S.style.pointSize)
    + TK.field({ key: 'style.axisSize', label: '坐标字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.axisSize)
    + TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.labelSize)
    + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 8, max: 20, step: 0.5 }, S.style.titleSize)
    + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 480 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 340 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>四步</b>：① 选软阈值 power（signed R² 逼近 0.8 且平均连接度下降）② 按 1−TOM 做平均连接聚类、'
    + '切出模块 ③ 模块特征基因与表型做相关（红正蓝负，括号里是 p 值）④ 模块内 MM 高、GS 高的基因是核心基因。</p>'
    + '<p><b>灰模块没有意义</b>：未归入任何模块的基因单独计灰，不参与相关分析。</p>'
    + '<p><b>样本量是硬约束</b>：n=14 时相关系数的置信区间很宽，模块-性状相关 |r| 到 0.9 也可能不稳。'
    + '换一批样本模块可能就变了，务必做留一法或自助法检验稳定性。</p>'
    + '<p><b>别用差异基因</b>：差异基因天然高度共表达，会聚成一个巨型模块，power 选不出来、无尺度前提不成立。</p>'
    + '</div>');

  /* ------------------------------ 计算与出图 ------------------------------ */
  function renderFig() {
    if (!S.res) return;
    const r = S.res, st = S.style;
    let svg = '';
    if (S.fig === 'sft') svg = WF.figSft(r, Object.assign({ metric: 'r2' }, st));
    else if (S.fig === 'meanK') svg = WF.figSft(r, Object.assign({ metric: 'meanK' }, st));
    else if (S.fig === 'hist') svg = WF.figHist(r, st);
    else if (S.fig === 'sftcheck') svg = WF.figSftCheck(r, st);
    else if (S.fig === 'dendro') svg = WF.figDendro(r, st);
    else if (S.fig === 'modcor') {
      svg = WF.figHeat(r.modCor, r.modules.map((_, i) => 'M' + (i + 1)), r.modules.map((_, i) => 'M' + (i + 1)),
        Object.assign({}, st, { title: 'Module-module relationships', legendTitle: 'cor', height: Math.max(360, st.height) }));
    } else if (S.fig === 'trait') {
      const mat = r.modules.map((_, i) => r.traits.map((_, j) => r.moduleTrait[i][j].r));
      const notes = r.modules.map((_, i) => r.traits.map((_, j) => {
        const pv = r.moduleTrait[i][j].p;
        return pv < 0.001 ? '<0.001' : pv.toFixed(2);
      }));
      svg = WF.figHeat(mat, r.modules.map((_, i) => 'M' + (i + 1)), r.traits.map((t) => t.name),
        Object.assign({}, st, { title: 'Module-trait relationships', legendTitle: 'cor',
          notes: notes, height: Math.max(240, 96 + mat.length * 52) }));
    } else if (S.fig === 'mmgs') svg = WF.figMmGs(r, Math.min(S.mod, r.modules.length - 1), st);
    else if (S.fig === 'net') svg = WF.figNetwork(r, Math.min(S.mod, r.modules.length - 1), st);
    ui.setPlot(svg);
  }

  function chips() {
    const r = S.res;
    if (!r) return;
    ui.setChips('<span class="chip">基因 <b>' + r.nGenes + '</b>/' + (r.nGenes + r.nFiltered) + '</span>'
      + '<span class="chip">样本 <b>' + r.nSamples + '</b></span>'
      + '<span class="chip">power <b>' + r.power + (r.powerAuto ? '（自适应）' : '') + '</b></span>'
      + '<span class="chip">R² <b>' + r.fit.r2.toFixed(2) + '</b></span>'
      + '<span class="chip">模块 <b>' + r.modules.length + '</b></span>');
    const sizes = r.modules.map((m, i) => 'M' + (i + 1) + ':' + m.size).join('、');
    ui.setStatus('模块大小 ' + (sizes || '无') + '；灰 ' + (r.nGenes - r.modules.reduce((a, m) => a + m.size, 0)) + ' 个'
      + (r.traits.length ? '；性状 ' + r.traits.map((t) => t.name).join('/') : '；未提供表型'));
    const sel = view.querySelector('#wg-mod');
    if (sel) {
      sel.innerHTML = r.modules.map((m, i) => '<option value="' + i + '"' + (i === S.mod ? ' selected' : '') + '>M'
        + (i + 1) + '（' + m.size + ' 个基因）</option>').join('');
    }
  }

  function run() {
    if (S.busy) return;
    const t1 = view.querySelector('#wg-1').value;
    const t2 = view.querySelector('#wg-2').value;
    if (!t1.trim()) { Tools.toast('先上传或粘贴表达矩阵', true); return; }
    const toRows = (txt) => String(txt).replace(/^\ufeff/, '').split(/\r?\n/).filter((l) => l.trim())
      .map((l) => l.split(/\t|,/).map((s) => s.trim()));
    const expr = toRows(t1);
    const pheno = t2.trim() ? toRows(t2) : null;
    if (expr.length < 3) { Tools.toast('表达矩阵太小', true); return; }
    S.busy = true;
    ui.setStatus('计算中…（TOM 为 O(n³)，几百个基因需要 1–3 秒）');
    setTimeout(() => {
      try {
        S.res = WG.analyze(expr, pheno, S.params);
        S.mod = 0;
        chips();
        renderFig();
      } catch (err) {
        console.error(err);
        ui.setStatus('');
        Tools.toast(err.message, true);
      } finally {
        S.busy = false;
      }
    }, 30);
  }

  ui.bind(S, (path) => { if (path.indexOf('params.') === 0) run(); else renderFig(); });
  view.querySelector('#wg-type').addEventListener('change', (e) => {
    S.params.signed = e.target.value === 'signed';
    run();
  });
  view.querySelector('#wg-mod').addEventListener('change', (e) => {
    S.mod = Number(e.target.value) || 0;
    renderFig();
  });
  view.querySelector('#wg-figs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-fig]');
    if (!b) return;
    S.fig = b.dataset.fig;
    view.querySelectorAll('#wg-figs .tk-figbtn').forEach((x) => x.classList.toggle('on', x === b));
    renderFig();
  });
  view.querySelector('#wg-run').addEventListener('click', run);
  view.querySelector('#wg-demo').addEventListener('click', loadDemo);
  view.querySelector('#wg-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    const lines = ['gene,module,MM,GS,k'];
    S.res.modules.forEach((m, i) => {
      (S.res.mmGs[i] || []).forEach((d) => lines.push([d.gene, 'M' + (i + 1), d.mm.toFixed(4), d.gs.toFixed(4), d.k.toFixed(2)].join(',')));
    });
    Tools.download(lines.join('\n'), 'wgcna_modules_' + Tools.stamp() + '.csv');
  });
  ['1', '2'].forEach((k) => {
    Tools.dropzone(view.querySelector('#wg-drop' + k), '.csv,.tsv,.txt,.xlsx', async (file) => {
      try {
        const text = /\.(xlsx|xls)$/i.test(file.name)
          ? (await XLSXRead(file)).map((r) => r.join('\t')).join('\n')
          : await file.text();
        view.querySelector('#wg-' + k).value = text.replace(/^\ufeff/, '').split(/\r?\n/)
          .filter((l) => l.trim()).map((l) => l.split(',').join('\t')).join('\n');
        Tools.toast('已载入 ' + file.name);
        run();
      } catch (err) { Tools.toast('读取失败：' + err.message, true); }
    });
  });

  ui.onExport(() => 'WGCNA_' + S.fig + '_' + Tools.stamp());

  async function loadDemo() {
    try {
      const [a, b] = await Promise.all(['demo_expr.csv', 'demo_trait.csv'].map(
        (f) => fetch('/static/tools/wgcna/' + f, { cache: 'no-store' }).then((r) => r.text())
      ));
      const toText = (txt) => txt.replace(/^\ufeff/, '').split(/\r?\n/).filter((l) => l.trim())
        .map((l) => l.split(',').join('\t')).join('\n');
      view.querySelector('#wg-1').value = toText(a);
      view.querySelector('#wg-2').value = toText(b);
      run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  loadDemo();
};
