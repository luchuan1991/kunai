/* 时间序列趋势图（数据作图卡片）
 *
 * 行 = 年份、列 = 月份缩写；Holt-Winters 拟合后向前预测 h 个月，画两层置信带。
 */
Pages.tool_tstrend = function (view, it) {
  const PRESET = {
    width: 760, height: 480,
    title: '', showTitle: true, titleSize: 14,
    xlab: 'year', ylab: 'value',
    font: 'Arial', axisSize: 11, tickSize: 9,
    lineWidth: 1.5, showGrid: true, showSplit: true,
    histColor: '#5f5f5f', predColor: '#5f5f5f',
    band95Color: '#f4a259', band80Color: '#f7d154',
    bg: '#ffffff', gridColor: '#f2f2f2', axisColor: '#9a9a9a', ink: '#333333',
  };

  const S = {
    rows: null, res: null, name: '',
    params: { ci1: 80, ci2: 95, h: 24 },
    style: JSON.parse(JSON.stringify(PRESET)),
    running: false,
    statusText: '',
  };

  const ui = TK.shell(view, {
    title: it.name || '时间序列趋势图',
    sub: '历史折线 + 未来预测 + 两层置信带，看模型对趋势的估计有多稳',
  });

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    TK.field({
      key: 'params.ci1', label: '置信区间 1（%）', type: 'number', num: true, step: 5, min: 50, max: 99,
      tip: '内层深色带，默认 80%。',
    }, S.params.ci1)
    + TK.field({
      key: 'params.ci2', label: '置信区间 2（%）', type: 'number', num: true, step: 5, min: 50, max: 99.9,
      tip: '外层浅色带，默认 95%，应大于置信区间 1。',
    }, S.params.ci2)
    + TK.field({
      key: 'params.h', label: '预测的月份数量', type: 'number', num: true, step: 1, min: 1, max: 120,
      tip: '24 表示向后预测两年。',
    }, S.params.h)
    + '<div class="tk-hint" id="ts-fit-hint">—</div>'
    + '<div class="tk-row" style="margin-top:10px"><button class="btn sm primary tr-run" id="tr-next">下一步</button></div>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field"><label for="tr-name">文件名</label>'
    + '<input id="tr-name" class="tk-input" readonly placeholder="请输入内容"></div>'
    + '<div class="tk-row" style="gap:6px;margin:6px 0 10px">'
    + '<button class="btn sm primary" id="tr-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="tr-demo" style="flex:1">示例文件</button></div>'
    + '<div class="tk-drop" id="tr-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">第一列年份，后面每列一个月份（Jan…Dec）</span></div>'
    + '<textarea class="tk-input tk-area" id="tr-text" spellcheck="false" style="height:80px;margin-top:8px" '
    + 'placeholder="或直接粘贴：Tab 分隔，第一行是表头（year / Jan / Feb …）"></textarea>'
    + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="tr-parse">解析粘贴内容</button></div>'
    + '<div id="tr-grid" style="margin-top:8px"></div>'
    + '<div class="tk-hint" id="tr-msg">列名必须是月份英文缩写；某月没数据就留空，图上会断开。</div>'
    + '<div class="tk-row" style="margin-top:10px;flex-wrap:wrap">'
    + '<button class="btn sm primary tr-run">开始绘图</button>'
    + '<button class="btn sm" id="tr-csv">导出预测值</button></div>'
    + '<div class="tk-hint" id="tr-dirty" style="margin-top:6px"></div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  const OPEN = [0];
  function sec(title, body) {
    const k = secSeq++;
    return '<details class="wsec"' + (OPEN.indexOf(k) >= 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('标题设置',
      TK.field({ key: 'style.showTitle', label: '显示图标题', type: 'switch' }, S.style.showTitle)
      + TK.field({ key: 'style.title', label: '标题内容', type: 'text' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 8, max: 24, step: 0.5 }, S.style.titleSize))
    + sec('坐标轴设置',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: ['Arial', 'Times', 'Georgia', 'SimHei', 'Microsoft YaHei'],
      }, S.style.font)
      + TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text' }, S.style.ylab)
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.axisSize', label: '轴标题字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.axisSize)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.tickSize)
      + '</div>'
      + TK.field({ key: 'style.ink', label: '文字颜色', type: 'color' }, S.style.ink))
    + sec('图形颜色',
      TK.field({ key: 'style.lineWidth', label: '线宽', type: 'range', min: 0.6, max: 4, step: 0.1 }, S.style.lineWidth)
      + TK.field({ key: 'style.showGrid', label: '显示横向网格', type: 'switch' }, S.style.showGrid)
      + TK.field({ key: 'style.showSplit', label: '显示预测起点竖线', type: 'switch' }, S.style.showSplit)
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.histColor', label: '历史线', type: 'color' }, S.style.histColor)
      + TK.field({ key: 'style.predColor', label: '预测线', type: 'color' }, S.style.predColor)
      + '</div>'
      + '<div class="tk-grid2">'
      + TK.field({ key: 'style.band95Color', label: '外层区间', type: 'color' }, S.style.band95Color)
      + TK.field({ key: 'style.band80Color', label: '内层区间', type: 'color' }, S.style.band80Color)
      + '</div>'
      + TK.field({ key: 'style.bg', label: '背景色', type: 'color' }, S.style.bg))
    + sec('图形大小',
      '<div class="tk-grid2">'
      + TK.field({ key: 'style.width', label: '宽度 px', type: 'number', num: true, step: 20, min: 360, max: 2400 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高度 px', type: 'number', num: true, step: 20, min: 260, max: 1600 }, S.style.height)
      + '</div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="tr-preset">参数复原</button>'
    + '<button class="btn sm primary" id="tr-save">参数保存</button></div>');

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图在做什么</b>：把月度序列拟合成「水平 + 趋势 + 季节」三部分（Holt-Winters 加性模型），'
    + '再向后外推 h 个月，用两层置信带表示不确定性。灰色折线是历史观测，带子中间的线是预测值。</p>'
    + '<p><b>怎么读</b>：带子越窄说明模型越有把握；带子随预测步长张开是正常的——'
    + '预测一年后本来就比预测下个月不确定。内层 80%、外层 95%，'
    + '若两条带的边界几乎重合，说明残差很小、模型很稳。</p>'
    + '<p><b>输入</b>：第一列年份，后面每列一个月份，列名必须是 Jan / Feb / … / Dec'
    + '（写成 January 也认）。某月留空 → 图上该点断开，模型内按线性插值补齐。</p>'
    + '<p><b>参数</b>：水平、趋势、季节三个平滑参数（α/β/γ）由网格搜索按一步预测误差最小自动选；'
    + '置信区间用<strong>残差 bootstrap</strong>：从最终状态出发反复模拟 h 步（700 次），取分位数，'
    + '所以区间会随步长自然张开，而不是套一个固定宽度的矩形。</p>'
    + '<p><b>注意</b>：本模型是加性 Holt-Winters，没有做差分、没有单位根检验、也没有季节性强度检验；'
    + '数据波动幅度随水平明显放大时应改用乘性模型。样本至少要 2 个完整周期（24 个月）。</p>'
    + '<p><b>导出</b>：右上角 SVG / PNG / PDF / TIFF；「导出预测值」给每个预测月的点值与上下界。</p>'
    + '</div>');

  /* ---------------- 绘制 ---------------- */
  function paint() {
    if (!S.res) return;
    ui.setPlot(TSDFIG.fig(S.res, S.style));
    ui.setChips('<span class="chip">观测 <b>' + S.res.data.n + '</b></span>'
      + '<span class="chip">周期 <b>' + S.res.data.period + '</b></span>'
      + '<span class="chip">预测 <b>' + S.res.h + ' 月</b></span>'
      + '<span class="chip ok">MAPE <b>' + (isFinite(S.res.mape) ? S.res.mape.toFixed(1) + '%' : '—') + '</b></span>');
    const el = document.getElementById('tk-status');
    if (el) el.textContent = S.statusText;
  }

  function run() {
    if (S.running) return;
    if (!S.rows) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    S.running = true;
    const btns = view.querySelectorAll('.tr-run');
    btns.forEach((b) => {
      if (!b.dataset.label) b.dataset.label = b.textContent;
      b.disabled = true;
      b.textContent = '拟合中…';
    });
    const t0 = performance.now();
    try {
      const res = TSD.run(S.rows, {
        h: Number(S.params.h) || 24,
        ci1: Number(S.params.ci1) || 80,
        ci2: Number(S.params.ci2) || 95,
      });
      S.res = res;
      const secs = ((performance.now() - t0) / 1000).toFixed(2);

      S.statusText = res.data.n + ' 个观测（' + res.data.startYear + '–' + res.data.endYear
        + '，周期 ' + res.data.period + '）；预测 ' + res.h + ' 个月；'
        + 'α=' + res.params.alpha.toFixed(1) + ' β=' + res.params.beta.toFixed(1)
        + ' γ=' + res.params.gamma.toFixed(1) + '；RMSE ' + res.rmse.toFixed(1)
        + '，MAPE ' + res.mape.toFixed(1) + '%'
        + (res.warnings.length ? '；' + res.warnings.join('；') : '')
        + '；用时 ' + secs + 's';

      const hint = view.querySelector('#ts-fit-hint');
      if (hint) {
        hint.innerHTML = '样本 <b>' + res.data.n + '</b> 个月（' + res.data.nYears + ' 年）；'
          + '预测 <b>' + res.h + '</b> 个月；<br>平滑参数 α=' + res.params.alpha.toFixed(1)
          + '，β=' + res.params.beta.toFixed(1) + '，γ=' + res.params.gamma.toFixed(1)
          + '；一步预测 MAPE <b>' + res.mape.toFixed(1) + '%</b>';
      }
      const dirty = view.querySelector('#tr-dirty');
      if (dirty) dirty.textContent = '当前结果已生效。改配色 / 字号只重画；改区间或预测月数会重算。';

      paint();
      Tools.toast('完成：预测 ' + res.h + ' 个月');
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
    const el = view.querySelector('#tr-name');
    if (el) el.value = label;
    renderGrid();
  }

  function renderGrid() {
    const el = view.querySelector('#tr-grid');
    if (!el) return;
    if (!S.rows) { el.innerHTML = ''; return; }
    const rows = S.rows.slice(0, 7);
    const ncol = Math.min(7, rows[0] ? rows[0].length : 0);
    const h = ['<div class="tk-hint" style="margin:0 0 4px">前 ' + Math.max(0, rows.length - 1) + ' 年（共 '
      + (S.rows.length - 1) + ' 行 × ' + (rows[0] ? rows[0].length : 0) + ' 列）</div>',
      '<div style="border:1px solid #e6e9f0;border-radius:6px;overflow:auto;max-height:200px">',
      '<table style="width:100%;border-collapse:collapse;font:10.5px/1.6 Consolas,monospace">'];
    rows.forEach((r, i) => {
      const bg = i === 0 ? '#f6f7f9' : (i % 2 ? '#fff' : '#fafbfd');
      h.push('<tr style="background:' + bg + '">');
      for (let c = 0; c < ncol; c++) {
        const v = r[c] == null ? '' : String(r[c]);
        h.push('<td style="padding:2px 6px;border-bottom:1px solid #f0f2f7;white-space:nowrap;'
          + (c >= 1 ? 'text-align:right' : '') + '">' + TK.esc(v.length > 10 ? v.slice(0, 9) + '…' : v) + '</td>');
      }
      h.push('</tr>');
    });
    h.push('</table></div>');
    el.innerHTML = h.join('');
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/tstrend/demo_data.json', { cache: 'no-store' })).json();
      setTable(d.rows, '示例 · 1974–1979 月度序列');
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

  view.querySelectorAll('.tr-run').forEach((b) => b.addEventListener('click', run));
  view.querySelector('#tr-next').addEventListener('click', () => {
    if (!S.rows) {
      const tab = [...view.querySelectorAll('.tk-tab')].find((x) => x.textContent.trim() === '上传数据');
      if (tab) tab.click();
      Tools.toast('先在「上传数据」里载入宽表', true);
      return;
    }
    run();
  });

  view.querySelector('#tr-pick').addEventListener('click', () => view.querySelector('#tr-drop').click());
  view.querySelector('#tr-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#tr-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  view.querySelector('#tr-parse').addEventListener('click', () => {
    const txt = view.querySelector('#tr-text').value.trim();
    if (!txt) { Tools.toast('先把数据粘进来', true); return; }
    try {
      setTable(Tools.parseCsv(txt), '粘贴数据');
      run();
    } catch (e) { Tools.toast(e.message, true); }
  });

  view.querySelector('#tr-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('先做图，再导出', true); return; }
    const lines = ['month,pred,lo' + S.res.ci1 + ',hi' + S.res.ci1 + ',lo' + S.res.ci2 + ',hi' + S.res.ci2];
    S.res.futT.forEach((t, k) => {
      /* 直接由小数年还原年月，别用 Date 反推（跨时区会差一个月） */
      const yr = Math.floor(t + 1e-9);
      const mo = Math.round((t - yr) * 12) + 1;
      const label = yr + '-' + String(mo).padStart(2, '0');
      lines.push([label, S.res.pred[k].toFixed(3), S.res.b1.lo[k].toFixed(3),
        S.res.b1.hi[k].toFixed(3), S.res.b2.lo[k].toFixed(3), S.res.b2.hi[k].toFixed(3)].join(','));
    });
    Tools.download(lines.join('\n'), 'TSforecast_' + Tools.stamp() + '.csv', 'text/csv');
  });

  view.querySelector('#tr-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    paint();
    Tools.toast('已复原默认参数');
  });

  view.querySelector('#tr-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.tstrend', JSON.stringify({ style: S.style, params: S.params }));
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

  ui.bind(S, (path) => {
    if (/^params\.(ci1|ci2|h)$/.test(path)) { if (S.rows) run(); return; }
    paint();
  });

  ui.onExport(() => 'TSforecast_' + Tools.stamp());

  (async function init() {
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.tstrend') || 'null');
      if (saved && saved.style) {
        S.style = Object.assign(S.style, saved.style);
        if (saved.params) S.params = Object.assign(S.params, saved.params);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用则忽略 */ }
    await loadDemo();
  })();
};
