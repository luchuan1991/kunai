/* C-index 曲线（页面版）
 *
 * 四页签：参数选择 / 上传数据 / 图形设置 / 说明。
 * 两个视图：C-index 曲线 / 模型验证结果表（与原平台的两个标签一致）。
 */
Pages.tool_cindex = function (view, it) {
  const S = {
    rows: null, b: null, rv: 'curve',
    params: { timeUnit: 'year', boot: 200, seed: 42 },
    style: Object.assign({}, CIDX.DEFAULT_STYLE),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '随时间变化的一致性指数：红线是表观值，蓝线是 bootstrap 校正后的值',
  });

  /* ---------------- 视图切换条 ---------------- */
  const stage = view.querySelector('.tk-stage');
  if (stage) {
    const bar = document.createElement('div');
    bar.className = 'tk-row';
    bar.style.cssText = 'gap:6px;padding:0 0 8px;flex:0 0 auto;align-items:center';
    bar.innerHTML = '<button class="btn sm on" data-rv="curve">C-index 曲线</button>'
      + '<button class="btn sm" data-rv="table">模型验证结果表</button>'
      + '<span class="tk-hint" id="ci-view-note" style="margin:0 0 0 6px"></span>';
    stage.insertBefore(bar, stage.querySelector('#tk-plot'));
  }

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    '<div class="tk-sec" style="margin:2px 0 8px"><b>参数选择</b></div>'
    + TK.field({
      key: 'params.timeUnit', label: '生存时间单位', type: 'select',
      tip: '数据里时间列的原始单位。year 会 ×12、day 会 ÷30 统一换算成月，横轴固定写 Time(month)。',
      options: [{ v: 'year', t: 'year' }, { v: 'month', t: 'month' }, { v: 'day', t: 'day' }],
    }, 'year')
    + TK.field({
      key: 'params.boot', label: '重采样次数（bootstrap）', type: 'number', num: true, step: 100, min: 0, max: 1000,
      tip: '0 = 不做校正，只画表观曲线（此时校正曲线与它重合，图例只显示一个值）。'
        + '200 次大约 0.5 秒、1000 次约 2–3 秒。校正值 = 表观值 − 乐观度。',
    }, 200)
    + TK.field({
      key: 'params.seed', label: '随机种子', type: 'number', num: true, step: 1,
      tip: '固定种子后每次的校正值完全一致，便于复现。换种子只影响第三位小数。',
    }, 42)
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ci-run">开始做图</button>'
    + '<button class="btn sm" id="ci-next">下一步</button></div>'
    + '<div class="tk-hint" id="ci-msg">自变量默认取「除样本/时间/状态之外的所有数值列」，与平台一致。</div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="ci-name">文件名</label>'
    + '<input id="ci-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="ci-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ci-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-drop" id="ci-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">样本 / 生存时间 / 生存状态 / 若干自变量</span></div>'
    + '<div id="ci-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="ci-dmsg">含缺失的行整行剔除。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ci-run2">上传并做图</button>'
    + '<button class="btn sm" id="ci-csv">导出曲线表</button>'
    + '<button class="btn sm" id="ci-csv2">导出验证表</button></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({ key: 'style.axisSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.legendSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 9, max: 26, step: 1 }, S.style.titleSize))
    + sec('图形设置',
      TK.field({ key: 'style.lineWidth', label: '曲线粗细', type: 'range', min: 0.6, max: 4, step: 0.1 }, S.style.lineWidth)
      + TK.field({ key: 'style.showRef', label: '0.5 参考线', type: 'switch' }, S.style.showRef)
      + TK.field({ key: 'style.showValues', label: '图例带数值', type: 'switch',
        tip: '打开后图例写成「C-index = 0.751125」，与原平台一致。' }, S.style.showValues)
      + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.xLabel', label: '横轴标题', type: 'text', ph: 'Time(month)' }, S.style.xLabel)
      + TK.field({ key: 'style.yLabel', label: '纵轴标题', type: 'text' }, S.style.yLabel)
      + TK.field({ key: 'style.yMin', label: '纵轴下限（0=自动）', type: 'number', num: true, step: 0.05 }, S.style.yMin)
      + TK.field({ key: 'style.yMax', label: '纵轴上限（0=自动）', type: 'number', num: true, step: 0.05 }, S.style.yMax))
    + sec('图形颜色',
      TK.field({ key: 'style.colors', label: '两条曲线的颜色（逗号分隔）', type: 'text',
        tip: '第一个是 C-index，第二个是 Adjusted C-index。' }, S.style.colors.join(', '))
      + '<div class="tk-row" style="margin:4px 0 0">'
      + '<button class="btn sm" id="ci-rand">随机变色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 320 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 240 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ci-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="ci-psave">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图在说什么</b>：横轴是随访时间，纵轴是「只用事件发生在该时点之前的那批可比对」'
    + '算出来的一致性指数。曲线从高位下来，最后稳定在全样本的 C-index——'
    + '前段之所以高，是因为早期发生事件的人本来就是最差的那几个，排序最容易对上；'
    + '随着时间推移，被纳入比对的人群里混进了更多难分的病人，C 就降下来。</p>'
    + '<p><b>红线与蓝线</b>：红线是表观（apparent）C-index，模型在同一批数据上拟合又评估；'
    + '蓝线是 bootstrap 校正后的值：每次有放回抽样重拟合，算「在抽样集上的 C」与'
    + '「同系数在原始集上的 C」，两者之差就是乐观度，从表观值里扣掉。'
    + '本例 <b>0.751 → 0.731</b>，差 0.02 说明 8 个变量在 272 例上有一点过拟合，但不算严重。</p>'
    + '<p><b>怎么读</b>：0.5 是随机猜测的基线（虚线）。0.7–0.8 在肿瘤预后模型里属常见水平；'
    + '<1.0 永远不要写成「预测准确率 75%」——C-index 衡量的是<b>排序</b>，不是概率准不准。'
    + '概率是否准确要看校准曲线（本平台的「校准曲线」卡片）。</p>'
    + '<p><b>曲线两端别过度解读</b>：最左边一两个点常常是 1.0，因为那时只有一两对可比，'
    + '一对全对就是 100%；最右边样本逐渐减少，曲线也会抖。报告时通常只给平台段的值'
    + '（也就是图例里的那个数）。</p>'
    + '<p><b>第二页的验证表</b>：按 rms::validate 的口径给出 Dxy、C-index、R2、Slope 四行，'
    + '每行有「原始 / 训练集均值 / 测试集均值 / 乐观度 / 校正后」五列。'
    + 'Dxy = 2×C−1（Somers 一致性），Slope 是收缩系数（<1 提示过拟合，本页 training 按定义等于 1）。'
    + '<b>U / Q / g</b> 属于预测误差曲线族的指标，需要 rms 的内部实现，本页不提供——'
    + '宁可缺，也不给看起来像样的错数；需要的话请回 R 跑 <code>validate(fit, B=1000)</code>。</p>'
    + '<p><b>必须写进方法段</b>：C-index 是 Harrell 定义还是 Uno 定义、自变量清单、'
    + '样本量与事件数、是否报告了 bootstrap 校正及次数、以及这是内部验证还是外部验证。'
    + 'EPV（事件数/变量数）小于 10 时，校正后的 C 会比表观值掉得更多，本例 124/8≈15 尚可。</p>'
    + '<p><b>方法学出处</b>：Harrell FE, et al. Evaluating the yield of medical tests. '
    + '<i>JAMA</i> 1982;247:2543–6；Harrell FE. <i>Regression Modeling Strategies</i>, 2nd ed（rms::validate）；'
    + 'Uno H, et al. Evaluating prediction rules for t-year survivors with censored regression models. '
    + '<i>J Am Stat Assoc</i> 2007;102:527–37（Uno 的 C 与 Harrell 的差别）。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = '';
    i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, head, numeric) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numeric ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function renderGrid() {
    const el = view.querySelector('#ci-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。点「示例数据」或把表拖进来。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 6);
    let h = '<div style="max-height:230px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (_, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('')
      + '</tr><tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + (t[0] || []).slice(0, nCol).map((x) => cellTd(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 15).forEach((r, i) => {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 2) + '</th>'
        + Array.from({ length: nCol }, (_, j) => cellTd(r[j], false, j > 0)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 ' + Math.min(14, t.length - 1) + ' 行 × 前 ' + nCol + ' 列。</div>';
  }

  /* ---------------- 计算 ---------------- */
  let busy = false;
  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    if (busy) return;
    busy = true;
    const msg = view.querySelector('#ci-msg');
    const t0 = Date.now();
    const opts = Object.assign({}, S.params, {
      onProgress: (done, total) => { if (msg) msg.innerHTML = 'bootstrap ' + done + ' / ' + total + ' …'; },
    });
    setTimeout(() => {
      try {
        S.b = CIDX.build(S.rows, opts);
        fitted = false;
        paint();
        if (msg) {
          msg.innerHTML = '完成：' + S.b.data.n + ' 例 / ' + S.b.data.events + ' 事件，'
            + 'C-index ' + S.b.cApp.toFixed(4) + '，校正后 ' + S.b.cAdj.toFixed(4)
            + '，用时 ' + ((Date.now() - t0) / 1000).toFixed(1) + ' 秒。';
        }
      } catch (err) {
        console.error(err);
        ui.setStatus('');
        ui.setChips('');
        ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
        Tools.toast(err.message, true);
        if (msg) msg.innerHTML = '失败：' + TK.esc(err.message);
      } finally {
        busy = false;
      }
    }, 30);
  }

  let fitted = false;
  function fitCanvas() {
    if (fitted) return;
    const host = view.querySelector('#tk-plot');
    const w = Math.floor(host ? host.clientWidth : 0);
    const h = Math.floor(host ? host.clientHeight : 0);
    if (w < 300) return;
    fitted = true;
    S.style.width = Math.min(720, Math.max(340, w - 20));
    S.style.height = Math.round(Math.min(S.style.width * 0.64, h > 260 ? h - 26 : S.style.width * 0.64));
    ['width', 'height'].forEach((k) => {
      const el = view.querySelector('#f_style_' + k);
      if (el) el.value = S.style[k];
    });
  }

  function paint() {
    const b = S.b;
    if (!b) return;
    if (S.rv === 'table') {
      const t = CIDX.renderTable(b, S.style);
      ui.setPlot(t.svg);
      const note = view.querySelector('#ci-view-note');
      if (note) note.textContent = 'bootstrap B=' + b.B + '，n=' + b.data.n;
    } else {
      fitCanvas();
      const r = CIDX.render(b, S.style);
      ui.setPlot(r.svg);
      const note = view.querySelector('#ci-view-note');
      if (note) note.textContent = '';
    }
    ui.setChips('<span class="chip ok">样本 <b>' + b.data.n + '</b></span>'
      + '<span class="chip">事件 <b>' + b.data.events + '</b></span>'
      + '<span class="chip">变量 <b>' + b.data.covs.length + '</b></span>'
      + '<span class="chip">C-index <b>' + b.cApp.toFixed(3) + '</b></span>'
      + (b.B ? '<span class="chip">校正后 <b>' + b.cAdj.toFixed(3) + '</b></span>'
        + '<span class="chip">乐观度 <b>' + b.optimism.toFixed(3) + '</b></span>'
        : '<span class="chip">未做校正 <b>B=0</b></span>'));
    ui.setStatus('Cox（' + b.data.covs.join('、') + '）：Dxy ' + b.dxyApp.toFixed(4)
      + '，C-index ' + b.cApp.toFixed(4) + '，R² ' + b.r2.toFixed(4)
      + (b.B ? '；bootstrap ' + b.B + ' 次 → 乐观度 ' + b.optimism.toFixed(4)
        + '，校正后 C-index ' + b.cAdj.toFixed(4) : '；未做 bootstrap，校正值不可用')
      + '；随访上限 ' + b.data.tMax.toFixed(1) + ' 月；'
      + (b.data.events / b.data.covs.length >= 10 ? 'EPV ' + (b.data.events / b.data.covs.length).toFixed(0) + ' 尚可'
        : '⚠ EPV 仅 ' + (b.data.events / b.data.covs.length).toFixed(0) + '，校正后可能明显下降'));
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 21) throw new Error('至少要 21 行（含表头）');
    S.rows = rows;
    const nameEl = view.querySelector('#ci-name');
    if (nameEl) nameEl.value = label;
    const el = view.querySelector('#ci-dmsg');
    if (el) el.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行，'
      + Math.max(0, (rows[0] || []).length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/cindex/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（272 例，事件 124 例，8 个自变量）');
      run();
    } catch (err) {
      Tools.toast('示例数据取不到：' + err.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      setTable(rows, file.name);
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#ci-pick').addEventListener('click', () => view.querySelector('#ci-drop').click());
  view.querySelector('#ci-demo').addEventListener('click', loadDemo);
  view.querySelector('#ci-run').addEventListener('click', run);
  view.querySelector('#ci-run2').addEventListener('click', run);
  view.querySelector('#ci-next').addEventListener('click', () => {
    const tabs = view.querySelectorAll('.tk-tab');
    if (tabs[1]) tabs[1].click();
  });
  view.querySelector('#ci-csv').addEventListener('click', () => {
    if (!S.b) { Tools.toast('先做图', true); return; }
    Tools.download(CIDX.toCsv(S.b), 'cindex_curve_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#ci-csv2').addEventListener('click', () => {
    if (!S.b) { Tools.toast('先做图', true); return; }
    Tools.download(CIDX.tableCsv(S.b), 'cindex_validate_' + Tools.stamp() + '.csv');
  });
  /* 随机变色：HSL 取两个相隔 150° 的色相，保证两条线永远能分辨 */
  function hslToHex(h, s, l) {
    const ss = s / 100, ll = l / 100;
    const c = (1 - Math.abs(2 * ll - 1)) * ss;
    const x = c * (1 - Math.abs(((h / 60) % 2) - 1));
    const m = ll - c / 2;
    let r, g, b;
    if (h < 60) { r = c; g = x; b = 0; }
    else if (h < 120) { r = x; g = c; b = 0; }
    else if (h < 180) { r = 0; g = c; b = x; }
    else if (h < 240) { r = 0; g = x; b = c; }
    else if (h < 300) { r = x; g = 0; b = c; }
    else { r = c; g = 0; b = x; }
    const to = (v) => Math.round((v + m) * 255).toString(16).padStart(2, '0');
    return '#' + to(r) + to(g) + to(b);
  }
  view.querySelector('#ci-rand').addEventListener('click', () => {
    const h0 = Math.floor(Math.random() * 360);
    S.style.colors = [hslToHex(h0, 62, 45), hslToHex((h0 + 150) % 360, 58, 48)];
    const el = view.querySelector('#f_style_colors');
    if (el) el.value = S.style.colors.join(', ');
    paint();
  });
  view.querySelector('#ci-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, CIDX.DEFAULT_STYLE, { colors: CIDX.DEFAULT_STYLE.colors.slice() });
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    fitted = false;
    if (S.b) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ci-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.cindex', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  Tools.dropzone(view.querySelector('#ci-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelectorAll('[data-rv]').forEach((b) => {
    b.addEventListener('click', () => {
      S.rv = b.dataset.rv;
      view.querySelectorAll('[data-rv]').forEach((x) => x.classList.toggle('on', x.dataset.rv === S.rv));
      paint();
    });
  });

  ui.bind(S, (path) => {
    if (path === 'style.colors') {
      const raw = typeof S.style.colors === 'string' ? S.style.colors : (S.style.colors || []).join(',');
      const arr = raw.split(/[,，;\s]+/).map((x) => x.trim())
        .filter((x) => /^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$/.test(x) || /^rgba?\(/i.test(x));
      S.style.colors = arr.length ? arr : CIDX.DEFAULT_STYLE.colors.slice();
      if (S.b) paint();
      return;
    }
    if (path.indexOf('params.') === 0) {
      if (S.rows) run();
      return;
    }
    paint();
  });

  ui.onExport(() => (S.rv === 'table' ? 'cindex_validate_' : 'cindex_curve_') + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.cindex') || 'null');
      if (saved) {
        if (saved.style) {
          S.style = Object.assign(S.style, saved.style);
          if (Array.isArray(saved.style.colors)) S.style.colors = saved.style.colors;
        }
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        view.querySelectorAll('[data-bind]').forEach((el) => {
          const v = TK.getPath(S, el.dataset.bind);
          if (el.type === 'checkbox') el.checked = !!v;
          else if (v != null) el.value = Array.isArray(v) ? v.join(', ') : v;
        });
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
