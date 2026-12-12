/* COX 比例风险回归（页面版）：单因素 / 多因素 / 合并三线表 / PH 检验 / VIF
 *
 * 五页签：上传数据 / 参数选择 / 筛选变量 / 图形设置 / 说明。
 * 五个视图：单因素表、多因素表、合并表、PH 检验、共线性（VIF）。
 */
Pages.tool_coxreg = function (view, it) {
  const S = {
    rows: null, data: null, tab: null, ph: null, vf: null,
    view: 'uni',
    params: {
      timeCol: '', statusCol: '', expose: '', covariates: [],
      groupCont: '', pFilter: '', stepwise: '', criterion: 'AIC', digits: 2,
    },
    style: Object.assign({}, CX.DEFAULT_STYLE),
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '单因素与多因素 Cox：β / S.E / Z / P / HR(95%CI)，三线表 + 森林图 + PH 检验 + VIF',
  });

  /* 视图切换条 */
  const stage = view.querySelector('.tk-stage');
  if (stage) {
    const bar = document.createElement('div');
    bar.className = 'tk-row';
    bar.style.cssText = 'gap:6px;padding:0 0 8px;flex:0 0 auto;align-items:center;flex-wrap:wrap';
    bar.innerHTML = [
      ['uni', '单因素'], ['multi', '多因素'], ['both', '单因素+多因素'],
      ['ph', 'PH 检验'], ['vif', '共线性（VIF）'],
    ].map((v, i) => '<button class="btn sm' + (i === 0 ? ' on' : '') + '" data-cv="' + v[0] + '">' + v[1] + '</button>').join('');
    stage.insertBefore(bar, stage.querySelector('#tk-plot'));
  }

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="cx-name">文件名</label>'
    + '<input id="cx-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="cx-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="cx-demo" style="flex:1">示例数据</button>'
    + '</div>'
    + '<div class="tk-drop" id="cx-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">含生存时间列、结局列（0/1）、若干因子</span></div>'
    + '<div id="cx-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="cx-dmsg">列名不要含空格与其他符号（除 _）。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="cx-run">开始做图</button>'
    + '<button class="btn sm" id="cx-csv">下载表格</button></div>');

  /* ---------------- 页签 2：参数选择 ---------------- */
  ui.pane('参数选择',
    '<div class="tk-sec" style="margin:2px 0 8px"><b>变量选择</b></div>'
    + TK.field({
      key: 'params.statusCol', label: '生存结局变量', type: 'select',
      tip: '必选。二分类 0/1，1 表示发生事件。',
      options: [{ v: '', t: '请选择' }],
    }, '')
    + TK.field({
      key: 'params.timeCol', label: '生存时间变量', type: 'select',
      tip: '必选。随访时间（年/月/日均可，只要全表统一）。',
      options: [{ v: '', t: '请选择' }],
    }, '')
    + TK.field({
      key: 'params.expose', label: '暴露因素变量', type: 'select',
      tip: '必选。主暴露，会排在表格最前面。',
      options: [{ v: '', t: '请选择' }],
    }, '')
    + '<div class="tk-field"><label>请选择协变量</label><div id="cx-covs" class="tk-hint" '
    + 'style="max-height:150px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px;padding:6px;margin-top:4px">'
    + '（载入数据后自动列出）</div>'
    + '<div class="tk-hint" style="margin-top:4px">勾选即纳入多因素模型；暴露因素始终纳入。</div></div>'
    + '<div class="tk-sec" style="margin:12px 0 6px"><b>连续变量转分类变量</b></div>'
    + TK.field({
      key: 'params.groupCont', label: '自定义数值 / 方法', type: 'text',
      ph: '例：Age:38,50；Weight:median；Tall:quartile',
      tip: '写「变量:切点1,切点2」按自定义切点分组；写 median / quartile 按中位数、四分位数分组。'
        + '留空则连续变量保持连续。',
    }, '')
    + TK.field({ key: 'params.digits', label: '保留有效小数位', type: 'range', min: 1, max: 4, step: 1 }, 2)
    + '<div class="tk-row" style="margin-top:10px"><button class="btn sm primary" id="cx-run2">开始做图</button></div>');

  /* ---------------- 页签 3：筛选变量 ---------------- */
  ui.pane('筛选变量',
    '<div class="tk-sec" style="margin:2px 0 8px"><b>自行筛选协变量</b></div>'
    + '<div class="tk-hint">在上面的「请选择协变量」里取消勾选，即可把变量从多因素模型中剔除——'
    + '通常按 VIF 结果决定（VIF>10 建议删）。</div>'
    + '<div class="tk-sec" style="margin:12px 0 6px"><b>变量选择</b></div>'
    + TK.field({
      key: 'params.pFilter', label: '按照 P 值筛选自变量列', type: 'text', ph: 'NULL',
      tip: '填 0.05 则只保留多因素 P<0.05 的变量；留空（NULL）不筛。',
    }, '')
    + '<div class="tk-sec" style="margin:12px 0 6px"><b>逐步回归筛选协变量</b></div>'
    + TK.field({
      key: 'params.stepwise', label: '回归方法', type: 'select',
      tip: '不选则不筛。逐步回归按 AIC/BIC 贪心搜索，结果与 R step() 基本一致。',
      options: [{ v: '', t: '不筛选' }, { v: 'both', t: '双向（both）' },
        { v: 'forward', t: '向前（forward）' }, { v: 'backward', t: '向后（backward）' }],
    }, '')
    + TK.field({
      key: 'params.criterion', label: '回归方向 / 准则', type: 'select',
      tip: 'AIC 偏向预测，BIC 惩罚更重、选的变量更少。',
      options: [{ v: 'AIC', t: 'AIC' }, { v: 'BIC', t: 'BIC' }],
    }, 'AIC')
    + '<div class="tk-row" style="margin-top:10px"><button class="btn sm primary" id="cx-run3">应用并重算</button></div>');

  /* ---------------- 页签 4：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('图形宽度',
      TK.field({ key: 'style.width', label: '表格宽', type: 'number', num: true, step: 20, min: 380 }, S.style.width)
      + TK.field({ key: 'style.labelW', label: '变量名列宽', type: 'range', min: 80, max: 260, step: 5 }, S.style.labelW)
      + TK.field({ key: 'style.forestW', label: '森林图列宽', type: 'range', min: 90, max: 320, step: 5 }, S.style.forestW))
    + sec('图形设置',
      TK.field({ key: 'style.rowH', label: '行高', type: 'range', min: 14, max: 40, step: 1 }, S.style.rowH)
      + TK.field({ key: 'style.showForest', label: '显示森林图', type: 'switch',
        tip: '单因素/多因素表右侧的点和 CI 线。合并表本身列多，不再叠加森林图。' }, S.style.showForest)
      + TK.field({ key: 'style.refText', label: '参照行文字', type: 'text' }, S.style.refText))
    + sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }],
      }, S.style.font)
      + TK.field({ key: 'style.fontSize', label: '字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.fontSize)
      + TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize))
    + sec('颜色设置',
      TK.field({ key: 'style.groupBg', label: '变量分组行底色', type: 'color' }, S.style.groupBg)
      + TK.field({ key: 'style.forestColor', label: '森林图点线色', type: 'color' }, S.style.forestColor)
      + TK.field({ key: 'style.refLine', label: 'HR=1 参考线颜色', type: 'color' }, S.style.refLine)
      + TK.field({ key: 'style.background', label: '背景色', type: 'color' }, S.style.bg))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="cx-pdef">参数复原</button>'
    + '<button class="btn sm primary" id="cx-psave">参数保存</button></div>');

  /* ---------------- 页签 5：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张卡片算什么</b>：Cox 比例风险回归。先对每个候选变量单独建模（单因素），'
    + '再把它们一起放进模型（多因素）。单因素用来初筛，多因素用来判断「校正其他变量之后，这个因素还独立不独立」。</p>'
    + '<p><b>三线表怎么读</b>：β 是对数风险比（正号=风险升高）；S.E 是估计精度；'
    + 'Z = β/S.E，|Z|>1.96 对应 P<0.05；HR = exp(β)，HR(95%CI) 不含 1 就是显著。'
    + '分类变量的参照行写 1.00(Reference)，其余水平各自与它比较。</p>'
    + '<p><b>参照水平怎么定</b>：取数据里<b>首次出现</b>的那个水平（与原平台一致）。'
    + '所以 Gender 的参照是 FeMale、Stage 的参照是 S3——不是「第一个字母」也不是「样本最多」，'
    + '方法段要写明，否则系数方向会被读者搞反。</p>'
    + '<p><b>森林图</b>：横轴是对数刻度，虚线在 HR=1。点落在右侧且线段不跨 1 → 风险显著升高；'
    + '落在左侧且不跨 1 → 显著降低；线段跨过 1 → 不显著。CI 越窄说明估计越稳。</p>'
    + '<p><b>PH 假设</b>：Cox 的前提是「HR 不随时间变化」。本页用 Schoenfeld 残差与事件时间的相关做检验，'
    + 'p<0.05 提示该变量可能违反 PH——这时 HR 只能理解成「随访期内的平均效应」，'
    + '或者改用时依系数 / 分层 Cox / 限制平均生存时间。严格做法请用 R 的 <code>cox.zph()</code> 复核。</p>'
    + '<p><b>共线性</b>：VIF>10 严重、5–10 中度、<5 可接受。本页 VIF 用「其余协变量线性回归」的 R² 近似，'
    + '与 car::vif 在连续变量上一致，分类哑变量上略有出入。</p>'
    + '<p><b>变量筛选</b>：按 P 值筛（简单粗暴，注意多重比较）、逐步回归（AIC/BIC 贪心搜索，'
    + '与 R step() 基本一致）。筛选后的模型必须重新报告 C-index 与校准，不能拿筛选前的指标充数。</p>'
    + '<p><b>方法学出处</b>：Cox DR. Regression models and life-tables. '
    + '<i>J R Stat Soc B</i> 1972;34:187–220；Grambsch PM, Therneau TM. '
    + 'Proportional hazards tests and diagnostics based on weighted residuals. <i>Biometrika</i> 1994;81:515–26.</p>'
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
    const el = view.querySelector('#cx-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:10px">还没有数据。点「示例数据」或把表拖进来。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 6);
    let h = '<div style="max-height:220px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (_, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('')
      + '</tr><tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + (t[0] || []).slice(0, nCol).map((x) => cellTd(x, true)).join('') + '</tr></thead><tbody>';
    t.slice(1, 14).forEach((r, i) => {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 2) + '</th>'
        + Array.from({ length: nCol }, (_, j) => cellTd(r[j], false, j > 0)).join('') + '</tr>';
    });
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 ' + Math.min(13, t.length - 1) + ' 行 × 前 ' + nCol + ' 列。</div>';
  }

  /* ---------------- 下拉与协变量复选框 ---------------- */
  function fillSelects() {
    const head = (S.rows && S.rows[0] ? S.rows[0] : []).map((x) => String(x == null ? '' : x).trim());
    const cols = head.filter((h) => h);
    if (!cols.length) return;
    const opts = cols.map((c) => '<option value="' + TK.esc(c) + '">' + TK.esc(c) + '</option>').join('');
    const setSel = (id, val, guess) => {
      const el = view.querySelector('#f_params_' + id);
      if (!el) return;
      el.innerHTML = opts;
      if (!val || cols.indexOf(val) < 0) {
        const g = cols.find((c) => guess.test(c));
        val = g || cols[0];
      }
      el.value = val;
      S.params[id] = val;
    };
    setSel('statusCol', S.params.statusCol, /status|event|outcome|censor/i);
    setSel('timeCol', S.params.timeCol, /time|follow|surv/i);
    setSel('expose', S.params.expose, /gender|sex|group|expose/i);

    /* 协变量复选框：排除时间/结局列 */
    const box = view.querySelector('#cx-covs');
    if (box) {
      const skip = [S.params.timeCol, S.params.statusCol];
      const list = cols.filter((c) => skip.indexOf(c) < 0);
      if (!S.params.covariates.length) {
        S.params.covariates = list.filter((c) => c !== S.params.expose);
      }
      box.innerHTML = list.map((c) => '<label style="display:flex;align-items:center;gap:6px;padding:2px 0;'
        + 'font-size:12px;color:#3a4252;cursor:pointer">'
        + '<input type="checkbox" data-cov="' + TK.esc(c) + '"'
        + (S.params.covariates.indexOf(c) >= 0 ? ' checked' : '') + '>'
        + '<span>' + TK.esc(c) + '</span></label>').join('');
      box.querySelectorAll('[data-cov]').forEach((cb) => {
        cb.addEventListener('change', () => {
          const n = cb.dataset.cov;
          const i = S.params.covariates.indexOf(n);
          if (cb.checked && i < 0) S.params.covariates.push(n);
          if (!cb.checked && i >= 0) S.params.covariates.splice(i, 1);
        });
      });
    }
  }

  /* ---------------- 计算 ---------------- */
  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    if (!S.params.timeCol || !S.params.statusCol || !S.params.expose) {
      Tools.toast('先选生存结局、生存时间与暴露因素', true); return;
    }
    try {
      S.data = CX.parse(S.rows, S.params);
      /* 逐步回归：先选变量，再用筛选结果重算 */
      let names = S.data.vars.map((v) => v.name);
      if (S.params.stepwise) {
        names = CX.stepwise(S.data, names, S.params.stepwise, S.params.criterion);
      }
      const useIds = names.map((n) => S.data.vars.findIndex((v) => v.name === n)).filter((i) => i >= 0);
      if (useIds.length && useIds.length < S.data.vars.length) {
        S.data = Object.assign({}, S.data, { vars: useIds.map((i) => S.data.vars[i]) });
      }
      S.tab = CX.buildTable(S.data, S.params);
      S.ph = CX.phTest(S.data, S.tab.keep);
      S.vf = CX.vif(S.data, S.tab.keep);
      paint();
      const el = view.querySelector('#cx-dmsg');
      if (el) {
        el.innerHTML = '<b>' + S.data.n + ' 例</b>，事件 ' + S.data.events + ' 例（'
          + (S.data.events / S.data.n * 100).toFixed(1) + '%）；变量：'
          + S.data.vars.map((v) => v.name + '(' + (v.kind === 'cont' ? '连续' : v.levels.length + '水平') + ')').join('、')
          + (S.params.stepwise ? '；逐步回归保留了 ' + S.tab.keep.length + ' 个' : '');
      }
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function setView(v) {
    S.view = v;
    view.querySelectorAll('[data-cv]').forEach((b) => b.classList.toggle('on', b.dataset.cv === v));
    if (S.tab) paint();
  }

  function paint() {
    if (!S.tab) return;
    let svg = '';
    let note = '';
    if (S.view === 'ph') {
      const rows = S.ph.map((r) => [r.name, r.rho.toFixed(3), r.chi.toFixed(2),
        isFinite(r.p) ? (r.p < 0.001 ? '<0.001' : r.p.toFixed(3)) : 'NA']);
      svg = CX.renderSimpleTable(['变量', 'rho', 'chi', 'P'], rows, Object.assign({}, S.style, { fontSize: 10.5, rowH: 26 }), { colWs: [200, 110, 110, 110], zebra: true });
      note = 'Schoenfeld 残差与事件时间的相关；P<0.05 提示该变量可能违反比例风险假定';
    } else if (S.view === 'vif') {
      const rows = S.vf.map((r) => [r.name, isFinite(r.vif) ? r.vif.toFixed(2) : '∞',
        r.vif > 10 ? '严重' : r.vif > 5 ? '中度' : '可接受']);
      svg = CX.renderSimpleTable(['变量', 'VIF', '判断'], rows, Object.assign({}, S.style, { fontSize: 10.5, rowH: 26 }), { colWs: [200, 110, 110], zebra: true });
      note = 'VIF>10 严重共线、5–10 中度、<5 可接受；严重时删变量或合并';
    } else {
      svg = CX.renderTable(S.tab, Object.assign({}, S.style, { digits: S.params.digits }), S.view);
      note = S.view === 'uni' ? '每个变量单独建模（未校正其他变量）'
        : S.view === 'multi' ? '全部变量同时入模（校正了彼此）' : '左单因素、右多因素并排，便于对照';
    }
    ui.setPlot(svg);
    const t = S.tab;
    let sig = 0, tot = 0;
    t.rows.forEach((r) => {
      if (r.type !== 'row' || !r.multi) return;
      tot += 1;
      if (r.multi.p < 0.05) sig += 1;
    });
    ui.setChips('<span class="chip ok">样本 <b>' + S.data.n + '</b></span>'
      + '<span class="chip">事件 <b>' + S.data.events + '</b></span>'
      + '<span class="chip">变量 <b>' + t.keep.length + '</b></span>'
      + '<span class="chip">多因素显著 <b>' + sig + '/' + tot + '</b></span>');
    ui.setStatus(note + '；参照水平 = 数据中首次出现的水平；'
      + 'PH 检验最小 P = ' + (S.ph.length ? Math.min.apply(null, S.ph.map((r) => r.p)).toFixed(3) : 'NA')
      + '；VIF 最大 ' + (S.vf.length ? Math.max.apply(null, S.vf.map((r) => (isFinite(r.vif) ? r.vif : 999))).toFixed(2) : 'NA'));
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(rows, label) {
    if (!rows || rows.length < 21) throw new Error('至少要有 20 行样本');
    S.rows = rows;
    const nameEl = view.querySelector('#cx-name');
    if (nameEl) nameEl.value = label;
    fillSelects();
    renderGrid();
    const el = view.querySelector('#cx-dmsg');
    if (el) el.innerHTML = '<b>' + TK.esc(label) + '</b>：' + (rows.length - 1) + ' 行，'
      + Math.max(0, (rows[0] || []).length) + ' 列。';
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/coxreg/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（315 例，133 事件）');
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
  view.querySelector('#cx-pick').addEventListener('click', () => view.querySelector('#cx-drop').click());
  view.querySelector('#cx-demo').addEventListener('click', loadDemo);
  view.querySelector('#cx-run').addEventListener('click', run);
  view.querySelector('#cx-run2').addEventListener('click', run);
  view.querySelector('#cx-run3').addEventListener('click', run);
  view.querySelector('#cx-csv').addEventListener('click', () => {
    if (!S.tab) { Tools.toast('先计算', true); return; }
    Tools.download(CX.toCsv(S.tab, S.params.digits), 'cox_table_' + Tools.stamp() + '.csv');
  });
  view.querySelectorAll('[data-cv]').forEach((b) => b.addEventListener('click', () => setView(b.dataset.cv)));
  view.querySelector('#cx-pdef').addEventListener('click', () => {
    S.style = Object.assign({}, CX.DEFAULT_STYLE);
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
    if (S.tab) paint();
    Tools.toast('已复原默认样式');
  });
  view.querySelector('#cx-psave').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.coxreg', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  Tools.dropzone(view.querySelector('#cx-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'params.timeCol' || path === 'params.statusCol' || path === 'params.expose') {
      fillSelects();
      return;
    }
    if (path.indexOf('params.') === 0) return;   // 参数改了要点按钮重算
    if (S.tab) paint();
  });

  ui.onExport(() => 'cox_' + S.view + '_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.coxreg') || 'null');
      if (saved) {
        if (saved.style) S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        view.querySelectorAll('[data-bind]').forEach((el) => {
          const v = TK.getPath(S, el.dataset.bind);
          if (el.type === 'checkbox') el.checked = !!v;
          else if (v != null) el.value = v;
        });
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
