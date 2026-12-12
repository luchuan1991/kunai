/* 基因关联分析 Q-Q 图（科研作图卡片）
 *
 * SNP / Chromosome / Position + 若干列 P 值：图一叠加所有 trait，图二分面。
 */
Pages.tool_qqplot = function (view, it) {
  const PRESET = {
    width: 700, height: 636,
    title: '', showTitle: true, titleSize: 12,
    title1: 'QQplot',
    font: 'Arial', axisSize: 10, tickSize: 8.5,
    pointSize: 1.6, opacity: 0.85,
    showBand: true, showPanelLabel: true,
    colors: ['#4C72B0', '#55A868', '#E8B33A', '#C44E52', '#8172B3', '#DD8452'],
    bandColor: '#f2b8c6',
    bg: '#ffffff', ink: '#333333', axisColor: '#9a9a9a', refColor: '#8a8a8a',
  };

  const S = {
    rows: null, res: null, name: '',
    params: {},
    style: JSON.parse(JSON.stringify(PRESET)),
    running: false,
    statusText: '',
  };

  const ui = TK.shell(view, {
    title: it.name || '基因关联分析 Q-Q 图',
    sub: '观测 P 值与理论分布比一比：点贴着对角线说明没有系统性偏差，抬头的尾巴就是信号',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="qq-name">文件名</label>'
    + '<input id="qq-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 10px">'
    + '<button class="btn sm primary" id="qq-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="qq-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="qq-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">前三列 SNP / Chromosome / Position，其后为 P 值</span></div>'
    + '<textarea class="tk-input tk-area" id="qq-text" spellcheck="false" style="height:80px;margin-top:8px" '
    + 'placeholder="或直接粘贴：Tab 分隔，第一行是表头"></textarea>'
    + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="qq-parse">解析粘贴内容</button></div>'
    + '<div id="qq-grid" style="margin-top:8px"></div>'
    + '<div class="tk-hint" id="qq-msg">每列 P 值一组点；P=0（下溢）按该列最小正 P 的 1/10 兜底。</div>'
    + '<div class="tk-row" style="margin-top:10px;flex-wrap:wrap">'
    + '<button class="btn sm primary qq-run">开始绘图</button>'
    + '<button class="btn sm" id="qq-csv">导出分位表</button></div>'
    + '<div class="tk-hint" id="qq-dirty" style="margin-top:6px"></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN = [0];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图形颜色',
      '<div class="tk-hint" style="margin:0 0 6px">每个 trait 一种颜色，按列顺序取用。</div>'
      + '<div id="qq-colors" class="tk-grid2"></div>'
      + '<div class="tk-hint" style="margin:10px 0 2px">带与背景</div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.bandColor', label: '置信带颜色', type: 'color' }, S.style.bandColor)
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg)
      + '</div>')
    + sec('散点与参考线',
      TK.field({ key: 'style.pointSize', label: '点大小', type: 'range', min: 0.6, max: 6, step: 0.1 }, S.style.pointSize)
      + TK.field({ key: 'style.opacity', label: '不透明度', type: 'range', min: 0.15, max: 1, step: 0.05 }, S.style.opacity)
      + TK.field({ key: 'style.showBand', label: '显示 95% 置信带', type: 'switch' }, S.style.showBand)
      + TK.field({ key: 'style.showPanelLabel', label: '显示「图一 / 图二」标注', type: 'switch' }, S.style.showPanelLabel)
      + TK.field({ key: 'style.refColor', label: '对角线颜色', type: 'color' }, S.style.refColor))
    + sec('标题设置',
      TK.field({ key: 'style.showTitle', label: '显示总标题', type: 'switch' }, S.style.showTitle)
      + TK.field({ key: 'style.title', label: '总标题', type: 'text' }, S.style.title)
      + TK.field({ key: 'style.title1', label: '图一标题', type: 'text' }, S.style.title1)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 8, max: 20, step: 0.5 }, S.style.titleSize))
    + sec('坐标轴设置',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: ['Arial', 'Times', 'Georgia', 'SimHei', 'Microsoft YaHei'],
      }, S.style.font)
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.axisSize', label: '轴标题字号', type: 'range', min: 7, max: 16, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 14, step: 0.5 }, S.style.tickSize)
      + '</div>'
      + TK.field({ key: 'style.ink', label: '文字颜色', type: 'color' }, S.style.ink))
    + sec('图形大小',
      '<div class="tk-grid2">'
      + TK.field({ key: 'style.width', label: '宽度 px', type: 'number', num: true, step: 20, min: 360, max: 1600 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高度 px', type: 'number', num: true, step: 20, min: 320, max: 1600 }, S.style.height)
      + '</div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="qq-preset">参数复原</button>'
    + '<button class="btn sm primary" id="qq-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图在做什么</b>：把观测到的 P 值和"完全无关联"时的理论分布比。理论分位数按 '
    + '−log10((i−0.5)/n) 取，纵轴是实际 −log10(P)。点落在对角线上 = 没有系统性偏差；'
    + '尾部翘起 = 有真信号（或群体分层、技术偏差）。</p>'
    + '<p><b>图一 vs 图二</b>：图一把所有 trait 叠在一张图里，方便看谁偏离得更厉害；'
    + '图二是分面，每个 trait 单独一张，坐标范围统一，便于并排比较形状。</p>'
    + '<p><b>粉色带</b>：理论 95% 区间，用对数尺度 delta 法算（Var(log p) ≈ ψ′(i) − ψ′(n+1)，'
    + 'ψ′ 为 trigamma）。小样本时带子很宽是正常的——样本少本来就分不清"真信号"和"随机波动"。</p>'
    + '<p><b>λGC</b>：基因组膨胀因子 = 中位 χ² / 0.4549。接近 1 说明没有系统性膨胀；'
    + '明显大于 1 要排查群体分层、亲缘关系或基因型质控。本工具按每列单独算，显示在状态栏。</p>'
    + '<p><b>注意</b>：Q-Q 图的尾部偏离不等于"有因果位点"，也可能是分层、批次效应或 '
    + 'P 值计算本身的问题；要结合曼哈顿图和 λGC 一起判断。样本量小于 100 时尾部基本看不清。</p>'
    + '<p><b>导出</b>：右上角 SVG / PNG / PDF / TIFF；「导出分位表」给每个点的理论/观测分位数。</p>'
    + '</div>');

  /* ---------------- 绘制 ---------------- */
  function paint() {
    if (!S.res) return;
    ui.setPlot(QQFIG.fig(S.res, S.style));
    const t0 = S.res.traits[0];
    ui.setChips('<span class="chip">SNP <b>' + S.res.nSnp + '</b></span>'
      + '<span class="chip">trait <b>' + S.res.traits.length + '</b></span>'
      + (t0 && isFinite(t0.lambda) ? '<span class="chip' + (t0.lambda > 1.1 ? ' ok' : '') + '">λ1 <b>'
        + t0.lambda.toFixed(2) + '</b></span>' : ''));
    const el = document.getElementById('tk-status');
    if (el) el.textContent = S.statusText;
  }

  function run() {
    if (S.running) return;
    if (!S.rows) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    S.running = true;
    const btns = view.querySelectorAll('.qq-run');
    btns.forEach((b) => {
      if (!b.dataset.label) b.dataset.label = b.textContent;
      b.disabled = true;
      b.textContent = '计算中…';
    });
    const t0 = performance.now();
    try {
      const res = QQ.compute(S.rows, {});
      S.res = res;
      const secs = ((performance.now() - t0) / 1000).toFixed(2);

      const lam = res.traits.map((t) => t.name + ' ' + (isFinite(t.lambda) ? t.lambda.toFixed(2) : '—')).join('、');
      S.statusText = res.nSnp + ' 个 SNP，' + res.traits.length + ' 个 trait；'
        + '最大 −log10(P) = ' + res.maxOb.toFixed(2) + '；λGC：' + lam
        + '；理论分位数上限 ' + res.maxEx.toFixed(2)
        + '；用时 ' + secs + 's';

      const hint = view.querySelector('#qq-msg');
      if (hint) {
        hint.innerHTML = '读入 <b>' + res.nSnp + '</b> 个 SNP；trait 列 <b>'
          + TK.esc(res.traits.map((t) => t.name + '(' + t.n + ')').join(' / ')) + '</b>'
          + (res.traits.length > 1 ? '；图一中多个 trait 的点会重叠' : '');
      }
      const dirty = view.querySelector('#qq-dirty');
      if (dirty) dirty.textContent = '当前结果已生效。改配色 / 点大小只重画。';

      renderColors();
      paint();
      Tools.toast('完成：' + res.traits.length + ' 组，' + res.nSnp + ' 个 SNP');
    } catch (e) {
      console.error(e);
      S.res = null;
      ui.setChips('');
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(e.message) + '</div>');
      Tools.toast(e.message, true);
    } finally {
      S.running = false;
      btns.forEach((b) => { b.disabled = false; b.textContent = b.dataset.label || '开始绘图'; });
    }
  }

  function setTable(aoa, label) {
    if (!aoa || aoa.length < 2) throw new Error('至少要有表头 + 1 行数据');
    S.rows = aoa;
    S.name = label;
    const el = view.querySelector('#qq-name');
    if (el) el.value = label;
    renderGrid();
  }

  function renderGrid() {
    const el = view.querySelector('#qq-grid');
    if (!el) return;
    if (!S.rows) { el.innerHTML = ''; return; }
    const rows = S.rows.slice(0, 9);
    const ncol = Math.min(6, rows[0] ? rows[0].length : 0);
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
          + (c >= 2 ? 'text-align:right' : '') + '">' + TK.esc(v.length > 12 ? v.slice(0, 11) + '…' : v) + '</td>');
      }
      h.push('</tr>');
    });
    h.push('</table></div>');
    el.innerHTML = h.join('');
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/qqplot/demo_data.json', { cache: 'no-store' })).json();
      setTable(d.rows, '示例 · 51 个 SNP × 3 trait');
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

  function renderColors() {
    const host = view.querySelector('#qq-colors');
    if (!host) return;
    const names = S.res ? S.res.traits.map((t) => t.name) : ['trait1', 'trait2', 'trait3'];
    let html = '';
    for (let i = 0; i < Math.min(6, Math.max(3, names.length)); i++) {
      html += TK.field({
        key: 'style.colors.' + i, label: names[i] || ('第 ' + (i + 1) + ' 组'), type: 'color',
      }, S.style.colors[i] || PRESET.colors[i]);
    }
    host.innerHTML = html;
    TK.enhance(host);
  }

  view.querySelectorAll('.qq-run').forEach((b) => b.addEventListener('click', run));
  view.querySelector('#qq-pick').addEventListener('click', () => view.querySelector('#qq-drop').click());
  view.querySelector('#qq-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#qq-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelector('#qq-parse').addEventListener('click', () => {
    const txt = view.querySelector('#qq-text').value.trim();
    if (!txt) { Tools.toast('先把数据粘进来', true); return; }
    try {
      setTable(Tools.parseCsv(txt), '粘贴数据');
      run();
    } catch (e) { Tools.toast(e.message, true); }
  });

  view.querySelector('#qq-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先做图，再导出', true); return; }
    const lines = ['trait,expected,observed'];
    S.res.traits.forEach((t) => {
      t.points.forEach((p) => lines.push([t.name, p.ex.toFixed(5), p.ob.toFixed(5)].join(',')));
    });
    Tools.download(lines.join('\n'), 'QQ_' + Tools.stamp() + '.csv', 'text/csv');
  });

  view.querySelector('#qq-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    renderColors();
    syncDom();
    paint();
    Tools.toast('已复原默认参数');
  });

  view.querySelector('#qq-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.qqplot', JSON.stringify({ style: S.style }));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });

  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
      else el.value = '';
    });
  }

  ui.bind(S, () => paint());
  ui.onExport(() => 'QQ_' + Tools.stamp());

  (async function init() {
    renderColors();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.qqplot') || 'null');
      if (saved && saved.style) {
        S.style = Object.assign(S.style, saved.style);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
