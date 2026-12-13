/* 缺失值插补页面（数据作图 → 数据预处理）
 *
 * 三页签：上传数据 / 参数 / 说明。画布区上方是「图一/图二/图三」切换条，
 * 下面放 SVG（散点 / 箱线 / 密度）。
 */
Pages.tool_impute = function (view, it) {
  const S = {
    rows: null, res: null, busy: false,
    style: {
      method: 'pmm', times: 5, view: 'scatter', varIdx: -1,
      title: '缺失值插补', showRaw: true, jitter: 0.34, width: 0,
    },
  };

  const ui = TK.shell(view, {
    title: it.name || '缺失值插补',
    sub: 'MICE 多重插补 + 插补前后分布诊断，看插补有没有把分布带偏',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="im-name">文件名</label>'
    + '<input id="im-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 8px">'
    + '<button class="btn sm primary" id="im-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="im-demo" style="flex:0 0 auto">示例数据</button></div>'
    + '<div class="tk-field"><label for="im-recent">最近上传</label>'
    + '<select id="im-recent" class="tk-input"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-drop" id="im-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第一行变量名，第一列样本 ID；缺失值留空</span></div>'
    + '<div id="im-grid" style="margin-top:10px"></div>'
    + '<div class="tk-hint" id="im-dmsg">空值才会被插补，NA / nan 也按空值处理。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="im-run">上传并插补</button></div>');

  /* ---------------- 页签 2：参数 ---------------- */
  ui.pane('参数',
    TK.field({ key: 'style.method', label: '插值方法', type: 'select',
      options: IM.METHODS.map((m) => ({ v: m[0], t: m[1] })),
      tip: '连续变量默认 pmm（插补值一定是真实观测值）；二分类变量用 logreg。' }, S.style.method)
    + TK.field({ key: 'style.times', label: '插补次数', type: 'select',
      options: [1, 2, 3, 4, 5, 6, 8, 10].map((n) => ({ v: n, t: String(n) + ' 次' })),
      tip: '多重插补的标准做法是 m=5 起；次数越多，插补之间的差异越容易被看出来。' }, S.style.times)
    + TK.field({ key: 'style.view', label: '图形类型', type: 'select',
      options: [{ v: 'scatter', t: '图一 散点' }, { v: 'box', t: '图二 箱式' }, { v: 'density', t: '图三 密度' }] },
      S.style.view)
    + '<div class="tk-sec"><b>展示变量</b>'
    + '<div class="tk-field"><label for="im-var">看哪一列</label>'
    + '<select id="im-var" class="tk-input"><option value="-1">载入数据后可选</option></select></div>'
    + '<div class="tk-hint">只影响图，不影响插补本身——八列都会插。</div></div>'
    + TK.field({ key: 'style.showRaw', label: '图上显示原始数据', type: 'switch' }, S.style.showRaw)
    + TK.field({ key: 'style.title', label: '主标题', type: 'text', ph: '留空则不画' }, S.style.title));

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>什么时候要插补</b>：信号过低检测不到、离子抑制或仪器漂移、'
    + '提峰算法限制、解卷积无法解析重叠峰——这些都会在矩阵里留下空值或 NA，'
    + '而多数分析软件不接受缺失值。</p>'
    + '<p><b>读图</b>：<b>图一散点</b>横轴 0 是原始观测、1 到 m 是各次插补值，'
    + '蓝点为原始、黄点为插补，看插补值落在原始分布的哪个区间；'
    + '<b>图二箱线</b>比较插补前后的箱体位置与宽度，箱体明显偏移就说明插补把分布带偏了；'
    + '<b>图三密度</b>看曲线是否重叠，重叠越好说明插补越没有扭曲原分布。</p>'
    + '<p><b>方法怎么选</b>：连续变量用 <code>pmm</code>（插补值一定是真实出现过的数，最稳）；'
    + '缺失比例高、关系非线性时用 <code>cart</code> 或 <code>rf</code>；'
    + '二分类用 <code>logreg</code>；<code>sample</code> 忽略协变量，只保留边际分布，'
    + '适合做「完全不利用相关信息」的对照。'
    + '<code>norm</code> 会生成观测值之外的数，<code>quadr</code> 适合与协变量呈弯曲关系的变量。</p>'
    + '<p><b>三个必须注意的地方</b>：①插补不能凭空造信息，'
    + '缺失比例超过 40% 时结果只能作为敏感性分析，正文必须报告缺失比例、m 和方法；'
    + '②分类变量必须用数字编码（1/2/3），二分类必须是 0/1，否则会被当成连续变量；'
    + '③插补后要做完整分析流程，不能只跑一次就当作真实数据——'
    + '多重插补的意义在于 m 次结果的稳定性。</p>'
    + '<p><b>实现说明</b>：本工具在浏览器里按链式方程实现（每列以其馀变量为预测变量迭代 5 轮），'
    + '随机数与 R 的 mice 包不同，因此数值不会逐位一致，但方法学行为一致。'
    + '连续变量的插补值会截断在观测区间内，避免小样本回归外推出现荒谬值。'
    + '要投稿的最终结果建议用 R mice / lmice 复核。</p>'
    + '<p><b>方法学出处</b>：van Buuren S, Groothuis-Oudshoorn K. mice: Multivariate Imputation '
    + 'by Chained Equations in R. <i>J Stat Softw</i> 2011;45:1–67；'
    + 'Little RJA, Rubin DB. <i>Statistical Analysis with Missing Data</i>. 3rd ed. Wiley; 2019。</p>'
    + '</div>');

  /* ---------------- 预览 ---------------- */
  function renderGrid() {
    const el = view.querySelector('#im-grid');
    if (!el) return;
    const t = S.rows;
    if (!t || !t.length) {
      el.innerHTML = '<div class="tk-hint" style="padding:8px">还没有数据。点「示例数据」或把表拖进来。</div>';
      return;
    }
    const nCol = Math.min((t[0] || []).length, 5);
    const nRow = Math.min(t.length, 14);
    let h = '<div style="max-height:220px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>';
    for (let i = 0; i < nCol; i++) {
      h += '<th style="padding:2px 6px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'font-weight:600;color:#8b94a5">' + String.fromCharCode(65 + i) + '</th>';
    }
    h += '</tr><tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>';
    for (let j = 0; j < nCol; j++) {
      h += '<td style="padding:2px 6px;border:1px solid #e6e9f0;background:#f5f7fb;'
        + 'font-weight:600;color:#3a4252">' + TK.esc(t[0][j]) + '</td>';
    }
    h += '</tr></thead><tbody>';
    for (let i = 1; i < nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>';
      for (let j = 0; j < nCol; j++) {
        const na = IM.isNA(t[i][j]);
        h += '<td style="padding:2px 6px;border:1px solid #e6e9f0;'
          + (na ? 'color:#cf8a8a;font-style:italic' : 'color:#4a5262') + '">'
          + TK.esc(na ? 'NA' : t[i][j]) + '</td>';
      }
      h += '</tr>';
    }
    el.innerHTML = h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 ' + (nRow - 1) + ' 行 × 前 ' + nCol + ' 列。</div>';
  }

  function fillVarSelect() {
    const sel = view.querySelector('#im-var');
    if (!sel) return;
    const r = S.res;
    if (!r) { sel.innerHTML = '<option value="-1">载入数据后可选</option>'; return; }
    const opts = r.prep.missCols.map((c) => '<option value="' + c + '">'
      + TK.esc(r.prep.head[c] || ('V' + c)) + '</option>').join('');
    sel.innerHTML = opts || '<option value="-1">没有缺失列</option>';
    if (S.style.varIdx < 0 || r.prep.missCols.indexOf(S.style.varIdx) < 0) {
      S.style.varIdx = r.prep.missCols[0];
    }
    sel.value = String(S.style.varIdx);
  }

  /* ---------------- 出图 ---------------- */
  function paint() {
    const r = S.res;
    const stage = view.querySelector('#tk-plot');
    if (!r) return;
    const host = view.querySelector('#tk-plot');
    const avail = Math.floor((host ? host.clientWidth : 0) - 8);
    const st = {
      width: avail > 420 ? avail : 720,
      height: 430,
      title: S.style.title,
      varIdx: S.style.varIdx,
      showRaw: S.style.showRaw,
      jitter: S.style.jitter,
      xlab: '插补次数（0 = 原始数据）',
      ylab: String(r.prep.head[S.style.varIdx] || ''),
      legend: true,
    };
    const svg = IM.fig(r, S.style.view, st);
    const tabs = [['scatter', '图一 散点'], ['box', '图二 箱式'], ['density', '图三 密度']]
      .map((t) => '<button data-view="' + t[0] + '" style="border:1px solid '
        + (S.style.view === t[0] ? '#4a90d9;background:#eaf3fd;color:#2f6fae' : '#e2e7f0;background:#fff;color:#5d6473')
        + ';border-radius:5px;padding:4px 12px;font-size:12px;cursor:pointer;margin-right:6px">'
        + t[1] + '</button>').join('');
    ui.setPlot('<div style="display:flex;align-items:center;padding:2px 4px 6px">' + tabs
      + '<span style="font-size:11.5px;color:#8b94a5;margin-left:auto">'
      + TK.esc(String(r.prep.head[S.style.varIdx] || '')) + '</span></div>'
      + '<div style="overflow:auto">' + svg + '</div>');
  }

  /* ---------------- 插补 ---------------- */
  function run() {
    if (!S.rows) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    if (S.busy) return;
    S.busy = true;
    ui.setStatus('插补中…');
    setTimeout(() => {
      try {
        S.res = IM.run(S.rows, { method: S.style.method, times: Number(S.style.times) || 5 });
        if (S.style.varIdx < 0 || S.res.prep.missCols.indexOf(S.style.varIdx) < 0) {
          S.style.varIdx = S.res.prep.missCols[0];
        }
        fillVarSelect();
        paint();
        const r = S.res;
        ui.setChips('<span class="chip ok">样本 <b>' + r.prep.n + '</b></span>'
          + '<span class="chip">变量 <b>' + (r.prep.head.length - (r.prep.idCol >= 0 ? 1 : 0)) + '</b></span>'
          + '<span class="chip">缺失 <b>' + r.nMiss + '</b></span>'
          + '<span class="chip">插补 <b>' + r.m + '</b> 次</span>'
          + '<span class="chip">' + r.method + '</span>');
        const ratio = (r.nMiss / (r.prep.n * Math.max(1, r.prep.head.length - (r.prep.idCol >= 0 ? 1 : 0))) * 100);
        ui.setStatus('方法 ' + r.method + '，插补 ' + r.m + ' 次，' + r.dt + ' ms；'
          + '整体缺失率 ' + ratio.toFixed(1) + '%'
          + (ratio > 25 ? '——缺失比例偏高，插补结果建议只作敏感性分析，正文需报告缺失比例与 m' : ''));
        const el = view.querySelector('#im-dmsg');
        if (el) {
          el.innerHTML = '<b>' + r.prep.n + '</b> 个样本、<b>' + r.prep.missCols.length + '</b> 列有缺失，'
            + '共 <b>' + r.nMiss + '</b> 个缺失值，生成 <b>' + r.m + '</b> 个插补集。';
        }
      } catch (err) {
        console.error(err);
        ui.setStatus('');
        ui.setChips('');
        ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
        Tools.toast(err.message, true);
      } finally {
        S.busy = false;
      }
    }, 20);
  }

  function setTable(rows, label) {
    if (!rows || rows.length < 3) throw new Error('至少要 3 行（表头 + 2 个样本）');
    S.rows = rows;
    S.res = null;
    S.style.varIdx = -1;
    const el = view.querySelector('#im-name');
    if (el) el.value = label;
    renderGrid();
  }

  async function loadDemo() {
    try {
      const txt = await (await fetch('/static/tools/impute/demo1.csv', { cache: 'no-store' })).text();
      setTable(Tools.parseCsv(txt), '示例数据（25 例 × 5 变量，27 个缺失）');
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      setTable(await XLSXRead(file), file.name);
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* 只导第 1 个插补集：热图/相关性卡片的列名不该带 _imp1 后缀 */
  function firstImpCsv() {
    const prep = S.res.prep, imp = S.res.imps[0];
    const cols = [];
    for (let c = 0; c < prep.head.length; c++) if (c !== prep.idCol) cols.push(c);
    const head = [prep.idCol >= 0 ? prep.head[prep.idCol] : 'ID'].concat(cols.map((c) => prep.head[c]));
    const lines = [head.join(',')];
    prep.data.forEach((r, i) => {
      const row = [prep.idCol >= 0 ? r[prep.idCol] : ('S' + (i + 1))];
      cols.forEach((c) => {
        const v = imp[i][c];
        row.push(typeof v === 'number' ? String(Math.round(v * 1e6) / 1e6) : String(v == null ? '' : v));
      });
      lines.push(row.map((x) => (/[",\n]/.test(String(x)) ? '"' + String(x).replace(/"/g, '""') + '"' : x)).join(','));
    });
    return '\ufeff' + lines.join('\n');
  }

  const actsEl = document.getElementById('tk-actions');
  if (actsEl) {
    /* 保留 shell 的四个矢量导出按钮，把「存为数据集」插在最前面 */
    actsEl.insertAdjacentHTML('afterbegin',
      '<button class="btn sm primary" id="im-save">存为数据集</button>');
    const sb = document.getElementById('im-save');
    if (sb) {
      sb.addEventListener('click', async () => {
        if (!S.res) { Tools.toast('先做一次插补', true); return; }
        sb.disabled = true;
        try {
          const info = await Tools.saveDataset(firstImpCsv(), 'imputed_' + Tools.stamp() + '.csv');
          Tools.toast('已存为第 1 个插补集（' + info.rows + ' 行 × ' + info.columns.length
            + ' 列），可在其它卡片的「最近上传」里选到');
        } catch (e) {
          Tools.toast('保存失败：' + e.message, true);
        } finally { sb.disabled = false; }
      });
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#im-pick').addEventListener('click', () => view.querySelector('#im-drop').click());
  view.querySelector('#im-demo').addEventListener('click', loadDemo);
  view.querySelector('#im-run').addEventListener('click', run);
  Tools.dropzone(view.querySelector('#im-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  const stage = view.querySelector('#tk-plot');
  stage.addEventListener('click', (e) => {
    const b = e.target.closest('[data-view]');
    if (!b || !S.res) return;
    S.style.view = b.dataset.view;
    const sel = view.querySelector('#f_style_view');
    if (sel) sel.value = S.style.view;
    paint();
  });

  ui.bind(S, (key) => {
    if (!key) return;
    if (key === 'style.method' || key === 'style.times') { run(); return; }
    if (S.res) paint();
  });

  (async function init() {
    Tools.bindRecent(view.querySelector('#im-recent'), (rows, name) => { try { setTable(rows, name); run(); } catch (e) { Tools.toast(e.message, true); } });
    renderGrid();
    const sel = view.querySelector('#im-var');
    if (sel) {
      sel.addEventListener('change', () => {
        S.style.varIdx = Number(sel.value);
        if (S.res) paint();
      });
    }
    await loadDemo();
  }());
};
