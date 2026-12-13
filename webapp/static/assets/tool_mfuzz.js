/* Mfuzz 软聚类（数据作图卡片）
 *
 * 改聚类数 / 模糊系数 / 标准化 → 重新做 FCM；改配色、字号、尺寸只重画。
 */
Pages.tool_mfuzz = function (view, it) {
  const PRESET = {
    width: 760, height: 620,
    title: '', showTitle: true, titleSize: 13,
    font: 'Arial', tickSize: 8, axisSize: 10,
    panelTitleSize: 9, showTitles: true, showY: true,
    lineWidth: 0.9, opacity: 0.85,
    showLegend: true, legendLabel: 'membership',
    colors: ['#EDE9C8', '#3E8E9C', '#8B1A6B'],
    bg: '#ffffff', ink: '#333333', axisColor: '#cccccc', panelBg: 'none',
  };

  const S = {
    rows: null, data: null, res: null, name: '',
    params: { c: 9, m: 2, minU: 0, standardize: true },
    style: JSON.parse(JSON.stringify(PRESET)),
    running: false, timer: null, elapsed: '',
  };

  const ui = TK.shell(view, {
    title: it.name || 'Mfuzz 聚类',
    sub: '每个基因对每个簇都有一个隶属度：颜色越深越像该簇的中心曲线，而不是非此即彼',
  });

  /* ---------------- 页签 1：参数设置 ---------------- */
  ui.pane('参数设置',
    TK.field({ key: 'params.c', label: '聚类数', type: 'number', num: true, step: 1, min: 2, max: 20,
      tip: '面板数 = 聚类数，9 个排成 3×3 最整齐。' }, S.params.c)
    + TK.field({ key: 'params.m', label: '模糊系数 m', type: 'number', num: true, step: 0.1, min: 1.1, max: 4,
      tip: '越接近 1 越接近硬聚类，越大隶属度越平均。Mfuzz 常用 1.5–2.5。' }, S.params.m)
    + TK.field({ key: 'params.standardize', label: '逐基因标准化', type: 'switch' }, S.params.standardize)
    + '<div class="tk-hint" style="margin:-4px 0 6px">打开后每个基因按时间点做 z-score，'
    + '只看变化形状、不看绝对丰度——这是 Mfuzz 的默认做法。时序上完全平的基因会被剔除。</div>'
    + TK.field({ key: 'params.minU', label: '隶属度下限', type: 'number', num: true, step: 0.05, min: 0, max: 0.99,
      tip: '只画隶属度不低于该值的曲线；0 表示全部画（弱归属的显示为浅色）。' }, S.params.minU)
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="mfz-preset">参数复原</button>'
    + '<button class="btn sm primary" id="mfz-save">参数保存</button></div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="mfz-name">文件名</label>'
    + '<input id="mfz-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 10px">'
    + '<button class="btn sm primary" id="mfz-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="mfz-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="mfz-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">行是基因、列是时间点</span></div>'
    + '<textarea class="tk-input tk-area" id="mfz-text" spellcheck="false" style="height:80px;margin-top:8px" '
    + 'placeholder="或直接粘贴：Tab 分隔，第一行是时间点（0h/4h…），第一列是基因名"></textarea>'
    + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="mfz-parse">解析粘贴内容</button></div>'
    + '<div id="mfz-grid" style="margin-top:8px"></div>'
    + '<div class="tk-hint" id="mfz-msg">时间点的列名会原样用作横轴标签，写成 0h/4h/8h/12h 最直观。</div>'
    + '<div class="tk-row" style="margin-top:10px;flex-wrap:wrap">'
    + '<button class="btn sm primary mfz-run">开始做图</button>'
    + '<button class="btn sm" id="mfz-csv1">导出隶属度</button>'
    + '<button class="btn sm" id="mfz-csv2">导出中心</button></div>'
    + '<div class="tk-hint" id="mfz-dirty" style="margin-top:6px"></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN = [0];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: ['Arial', 'Times', 'Georgia', 'SimHei', 'Microsoft YaHei'],
      }, S.style.font)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 5, max: 14, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.panelTitleSize', label: '面板标题字号', type: 'range', min: 6, max: 18, step: 0.5 }, S.style.panelTitleSize))
    + sec('图形设置',
      TK.field({ key: 'style.showTitles', label: '显示 Cluster 标题', type: 'switch' }, S.style.showTitles)
      + TK.field({ key: 'style.showY', label: '显示 y 轴刻度', type: 'switch' }, S.style.showY)
      + TK.field({ key: 'style.lineWidth', label: '曲线线宽', type: 'range', min: 0.3, max: 3, step: 0.1 }, S.style.lineWidth)
      + TK.field({ key: 'style.opacity', label: '曲线不透明度', type: 'range', min: 0.2, max: 1, step: 0.05 }, S.style.opacity)
      + TK.field({ key: 'style.showLegend', label: '显示隶属度色标', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendLabel', label: '色标标题', type: 'text' }, S.style.legendLabel)
      + TK.field({ key: 'style.title', label: '图标题', type: 'text' }, S.style.title))
    + sec('图形颜色',
      '<div class="tk-hint" style="margin:0 0 6px">低 → 中 → 高，对应隶属度 0 / 0.5 / 1。</div>'
      + '<div id="mfz-rampbar" style="height:16px;border-radius:4px;border:1px solid #dde3ee;margin-bottom:8px"></div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.colors.0', label: '低（浅）', type: 'color' }, S.style.colors[0])
      + TK.field({ key: 'style.colors.1', label: '中', type: 'color' }, S.style.colors[1])
      + '</div>'
      + TK.field({ key: 'style.colors.2', label: '高（深）', type: 'color' }, S.style.colors[2])
      + '<div class="tk-row" style="margin-top:8px">'
      + '<button class="btn sm" id="mfz-shuffle">随机变色</button>'
      + '<button class="btn sm" id="mfz-resetcolor">还原配色</button></div>')
    + sec('图形大小',
      '<div class="tk-hint" style="margin:0 0 6px">面板数是聚类数决定的，画布越方每个面板越大。</div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.width', label: '宽度 px', type: 'number', num: true, step: 20, min: 360, max: 2000 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高度 px', type: 'number', num: true, step: 20, min: 240, max: 2000 }, S.style.height)
      + '</div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="mfz-reset">参数复原</button>'
    + '<button class="btn sm primary" id="mfz-save2">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>和普通的聚类有什么不同</b>：硬聚类把每个基因只分给一个簇；Mfuzz 用模糊 c 均值，'
    + '每个基因对每个簇都有一个 0–1 的隶属度（一行加起来等于 1）。'
    + '一个基因可以同时「有点像」两个簇，只是归属深浅不同——时序数据里这更贴近实际，'
    + '因为很多基因的变化是渐变的。</p>'
    + '<p><b>怎么读</b>：每个面板是一个簇的中心形态，把归属该簇的基因曲线叠在一起。'
    + '颜色越深表示隶属度越高（越贴近中心）；浅色的是「勉强归到这里」的基因，'
    + '写文章时如果要严格，可以用隶属度下限把它们滤掉。</p>'
    + '<p><b>算法</b>：先对每个基因按时间点做 z-score（打开「逐基因标准化」时），'
    + '再迭代求解隶属度与簇中心，目标函数是 ΣΣ u<sup>m</sup>·d²。'
    + '模糊系数 m 控制「软」的程度：m→1 退化成硬聚类，m 越大隶属度越平均；常用 1.5–2.5。</p>'
    + '<p><b>簇的编号</b>：按簇中心在最后一个时间点的取值从高到低排。'
    + '不用「中心均值」是因为基因已经逐行标准化，每个中心的均值必然都是 0，按它排序等于随机编号。</p>'
    + '<p><b>注意</b>：Mfuzz 关心的是「形状」而不是绝对表达量，所以标准化后丰度差异被抹掉了；'
    + '如果你的问题是「哪些基因高表达」，这张图回答不了。聚类数需要试几个值比较，'
    + '没有内置的「最优簇数」判据；时间点少于 4 个时曲线形状的区分度有限。</p>'
    + '<p><b>导出</b>：右上角 SVG / PNG / PDF / TIFF；「导出隶属度」给每个基因对各簇的隶属度与所属簇，'
    + '「导出中心」给每个簇在各单位时间点的中心值。</p>'
    + '</div>');

  /* ---------------- 计算 ---------------- */
  function run() {
    if (S.running || !S.data) return;
    S.running = true;
    const btns = view.querySelectorAll('.mfz-run');
    btns.forEach((b) => { if (!b.dataset.label) b.dataset.label = b.textContent; b.disabled = true; b.textContent = '计算中…'; });
    const t0 = performance.now();
    try {
      const res = MFZ.fcm(S.data, {
        c: S.params.c, m: Number(S.params.m), seed: 20261124,
      });
      S.res = res;
      S.elapsed = ((performance.now() - t0) / 1000).toFixed(2);

      const msg = view.querySelector('#mfz-msg');
      if (msg) {
        msg.innerHTML = '读入 <b>' + S.data.n + '</b> 个基因 × <b>' + S.data.p + '</b> 个时间点（'
          + TK.esc(S.data.times.join(' / ')) + '）'
          + (S.data.constantRows ? '；<b>' + S.data.constantRows + '</b> 个时序完全平的基因已剔除' : '')
          + (S.data.droppedRows ? '；<b>' + S.data.droppedRows + '</b> 行含缺失值已剔除' : '');
      }
      const dirty = view.querySelector('#mfz-dirty');
      if (dirty) dirty.textContent = '计算完成。改配色、字号、画布大小只重画。';

      paint();
      Tools.toast('完成：' + S.data.n + ' 个基因 → ' + res.c + ' 个软簇');
    } catch (e) {
      console.error(e);
      S.res = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(e.message) + '</div>');
      Tools.toast(e.message, true);
    } finally {
      S.running = false;
      btns.forEach((b) => { b.disabled = false; b.textContent = b.dataset.label || '开始做图'; });
    }
  }

  function scheduleRun() {
    clearTimeout(S.timer);
    S.timer = setTimeout(() => { if (S.data) run(); }, 420);
  }

  function paint() {
    if (!S.res) return;
    ui.setPlot(MFZFIG.fig(S.data, S.res, Object.assign({}, S.style, { minU: Number(S.params.minU) || 0 })));

    ui.setChips('<span class="chip">基因 <b>' + S.data.n + '</b></span>'
      + '<span class="chip">时间点 <b>' + S.data.p + '</b></span>'
      + '<span class="chip">簇数 <b>' + S.res.c + '</b></span>'
      + '<span class="chip">迭代 <b>' + S.res.iters + '</b></span>');

    const el = document.getElementById('tk-status');
    if (el) {
      const sizes = Array.from(S.res.sizes).join(' + ');
      const medU = Array.prototype.slice.call(S.res.bestU).sort((a, b) => a - b)[Math.floor(S.data.n / 2)];
      el.textContent = '模糊 c 均值（m=' + S.res.m + '）｜' + S.data.n + ' 个基因 × ' + S.data.p
        + ' 个时间点；' + S.res.c + ' 个簇，规模 ' + sizes
        + '；隶属度中位数 ' + medU.toFixed(3)
        + '；目标函数 ' + S.res.hist[0].toFixed(2) + ' → ' + S.res.hist[S.res.hist.length - 1].toFixed(2)
        + (S.res.converged ? '（已收敛）' : '（达到迭代上限，可适当调大 m）')
        + (S.elapsed ? '；用时 ' + S.elapsed + 's' : '');
    }
  }

  /* ---------------- 数据入口 ---------------- */
  function setTable(aoa, label) {
    if (!aoa || aoa.length < 3) throw new Error('至少要有表头 + 2 行数据');
    S.rows = aoa;
    S.data = MFZ.parse(aoa, { standardize: !!S.params.standardize });
    S.name = label;
    const el = view.querySelector('#mfz-name');
    if (el) el.value = label;
    renderGrid();
  }

  function renderGrid() {
    const el = view.querySelector('#mfz-grid');
    if (!el) return;
    if (!S.rows) { el.innerHTML = ''; return; }
    const rows = S.rows.slice(0, 8);
    const ncol = Math.min(7, rows[0] ? rows[0].length : 0);
    const h = ['<div class="tk-hint" style="margin:0 0 4px">前 ' + Math.max(0, rows.length - 1) + ' 行（共 '
      + (S.rows.length - 1) + ' 行 × ' + (rows[0] ? rows[0].length : 0) + ' 列）</div>',
      '<div style="border:1px solid #e6e9f0;border-radius:6px;overflow:auto;max-height:190px">',
      '<table style="width:100%;border-collapse:collapse;font:10.5px/1.6 Consolas,monospace">'];
    rows.forEach((r, i) => {
      const bg = i === 0 ? '#f6f7f9' : (i % 2 ? '#fff' : '#fafbfd');
      h.push('<tr style="background:' + bg + '">');
      for (let c = 0; c < ncol; c++) {
        const v = r[c] == null ? '' : String(r[c]);
        h.push('<td style="padding:2px 6px;border-bottom:1px solid #f0f2f7;white-space:nowrap;'
          + (c >= 1 ? 'text-align:right' : '') + '">'
          + TK.esc(v.length > 14 ? v.slice(0, 13) + '…' : v) + '</td>');
      }
      h.push('</tr>');
    });
    h.push('</table></div>');
    el.innerHTML = h.join('');
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/mfuzz/demo_data.json', { cache: 'no-store' })).json();
      setTable(d.rows, '示例 · 562 个基因 × 4 个时间点');
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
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

  function refreshRampBar() {
    const el = view.querySelector('#mfz-rampbar');
    if (!el) return;
    el.style.background = 'linear-gradient(90deg,' + S.style.colors.join(',') + ')';
  }

  /* ---------------- 交互 ---------------- */
  view.querySelectorAll('.mfz-run').forEach((b) => b.addEventListener('click', () => {
    if (!S.data) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    run();
  }));

  view.querySelector('#mfz-pick').addEventListener('click', () => view.querySelector('#mfz-drop').click());
  view.querySelector('#mfz-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#mfz-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelector('#mfz-parse').addEventListener('click', () => {
    const txt = view.querySelector('#mfz-text').value.trim();
    if (!txt) { Tools.toast('先把数据粘进来', true); return; }
    try {
      setTable(Tools.parseCsv(txt), '粘贴数据');
      run();
    } catch (e) { Tools.toast(e.message, true); }
  });

  view.querySelector('#mfz-csv1').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先做图，再导出', true); return; }
    Tools.download(MFZ.csvMembership(S.data, S.res), 'Mfuzz_membership_' + Tools.stamp() + '.csv');
  });

  view.querySelector('#mfz-csv2').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先做图，再导出', true); return; }
    Tools.download(MFZ.csvCenters(S.data, S.res), 'Mfuzz_centers_' + Tools.stamp() + '.csv');
  });

  view.querySelector('#mfz-shuffle').addEventListener('click', () => {
    /* 随机但保证低/中/高有明暗差，否则曲线分不出深浅 */
    const hue = Math.floor(Math.random() * 360);
    const h2 = (hue + 150) % 360;
    const hsl = (h, s, l) => {
      const a = s * Math.min(l, 1 - l) / 100;
      const f = (n) => {
        const k = (n + h / 30) % 12;
        const c = l / 100 - a * Math.max(-1, Math.min(k - 3, Math.min(9 - k, 1)));
        return Math.round(255 * c).toString(16).padStart(2, '0');
      };
      return '#' + f(0) + f(8) + f(4);
    };
    S.style.colors = [hsl(hue, 45, 88), hsl(h2, 55, 48), hsl(h2, 80, 26)];
    syncDom();
    refreshRampBar();
    paint();
  });

  view.querySelector('#mfz-resetcolor').addEventListener('click', () => {
    S.style.colors = PRESET.colors.slice();
    syncDom();
    refreshRampBar();
    paint();
  });

  function resetAll() {
    S.params = { c: 9, m: 2, minU: 0, standardize: true };
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    refreshRampBar();
    if (S.rows) S.data = MFZ.parse(S.rows, { standardize: true });
    run();
    Tools.toast('已复原默认参数并重新计算');
  }
  view.querySelector('#mfz-preset').addEventListener('click', resetAll);
  view.querySelector('#mfz-reset').addEventListener('click', resetAll);

  function saveAll() {
    try {
      localStorage.setItem('kunai.mfuzz', JSON.stringify({ style: S.style, params: S.params }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  }
  view.querySelector('#mfz-save').addEventListener('click', saveAll);
  view.querySelector('#mfz-save2').addEventListener('click', saveAll);

  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
  }

  ui.bind(S, (path) => {
    if (/^style\.colors\./.test(path)) { refreshRampBar(); paint(); return; }
    if (/^params\.(c|m|standardize)$/.test(path)) {
      if (path === 'params.standardize' && S.rows) {
        S.data = MFZ.parse(S.rows, { standardize: !!S.params.standardize });
      }
      scheduleRun();
      return;
    }
    if (path === 'params.minU') { paint(); return; }
    paint();
  });

  ui.onExport(() => 'Mfuzz_' + Tools.stamp());

  (async function init() {
    refreshRampBar();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.mfuzz') || 'null');
      if (saved && saved.style) {
        S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        syncDom();
        refreshRampBar();
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
