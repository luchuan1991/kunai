/* KEGG 富集工具（页面版）：柱状 / 气泡 / 网络 / 圈图 + 结果表 */

Pages.tool_kegg = function (view, it) {
  const S = {
    ids: [], res: null, info: null,
    org: 'hsa',
    fig: 'bar',
    params: { minSize: 5 },
    style: Object.assign({}, KG.DEFAULT_STYLE, { title: '', width: 760, height: 620 }),
    fc: {},
  };
  const ui = TK.shell(view, { title: it.name, sub: '超几何检验 + BH，背景为 KEGG 参考通路的化合物并集' });

  const stage = view.querySelector('.tk-stage');
  stage.insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="kg-figs">'
    + '<button class="tk-figbtn on" data-fig="bar">柱状图</button>'
    + '<button class="tk-figbtn" data-fig="bubble">气泡图</button>'
    + '<button class="tk-figbtn" data-fig="network">网络图</button>'
    + '<button class="tk-figbtn" data-fig="circle">圈图</button></div>');

  ui.pane('数据',
    '<div class="tk-drop" id="kg-drop">拖入 CSV / XLSX（每行一个化合物 ID，第二列可放 log2FC）</div>'
    + '<textarea class="tk-input tk-area" id="kg-ids" spellcheck="false" placeholder="C00031,1.25&#10;C00022,-0.83"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="kg-run">跑富集</button>'
    + '<button class="btn sm" id="kg-demo">示例数据</button>'
    + '<button class="btn sm" id="kg-csv">导出结果</button></div>'
    + '<div class="tk-table" id="kg-table"></div>'
    + '<div class="tk-hint">表格只显示前 30 条；完整结果在导出 CSV 里。</div>');

  ui.pane('参数',
    '<div class="tk-field"><label>物种</label><select class="tk-input" id="kg-org"></select></div>'
    + TK.field({ key: 'params.minSize', label: '最小通路大小', type: 'number', num: true, min: 2, max: 200 }, S.params.minSize)
    + TK.field({ key: 'style.maxItems', label: '展示条数', type: 'number', num: true, min: 3, max: 40 }, S.style.maxItems)
    + TK.field({ key: 'style.networkTop', label: '网络图通路数', type: 'number', num: true, min: 1, max: 12 }, S.style.networkTop)
    + TK.field({ key: 'style.xMetric', label: 'X 轴指标', type: 'select',
      options: [{ v: 'rich', t: 'RichFactor' }, { v: 'logp', t: '−log10(padj)' }] }, S.style.xMetric)
    + '<div class="tk-note">富集用 KEGG 参考图（map）计算，与物种无关；物种只筛"这条通路在该物种里是否存在"。'
    + '三大总览图 map01100/01110/01120 已排除，否则所有通路的显著性会被稀释成同一水平。</div>');

  ui.pane('样式',
    '<div class="tk-grid2">'
    + TK.field({ key: 'style.colorLow', label: '高显著', type: 'color' }, S.style.colorLow)
    + TK.field({ key: 'style.colorHigh', label: '低显著', type: 'color' }, S.style.colorHigh)
    + '</div>'
    + TK.field({ key: 'style.colorBy', label: '按 p 上色', type: 'select',
      options: [{ v: 'padj', t: '是' }, { v: 'none', t: '否（单色）' }] }, S.style.colorBy)
    + TK.field({ key: 'style.labelSize', label: '通路名字号', type: 'range', min: 7, max: 18, step: 1 }, S.style.labelSize)
    + TK.field({ key: 'style.truncate', label: '名字截断', type: 'range', min: 12, max: 80, step: 2 }, S.style.truncate)
    + TK.field({ key: 'style.pointMin', label: '气泡最小半径', type: 'range', min: 2, max: 12, step: 0.5 }, S.style.pointMin)
    + TK.field({ key: 'style.pointMax', label: '气泡最大半径', type: 'range', min: 6, max: 26, step: 0.5 }, S.style.pointMax)
    + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
    + TK.field({ key: 'style.title', label: '标题', type: 'text' }, S.style.title)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 460 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>算的是什么</b>：输入一组 KEGG 化合物 ID，检验它们在某条通路上是否比随机更多。'
    + '超几何右尾给 p，BH 校正给 padj，RichFactor = 命中数 / 该通路化合物数。</p>'
    + '<p><b>为什么没有 KEGG map 图</b>：通路示意图需要 R 的 pathview + KEGG 的 KGML 与底图，'
    + '浏览器离线重绘不现实。需要时把通路 ID 粘到 pathview 或 KEGG 官网看。</p>'
    + '<p><b>数据来源</b>：KEGG REST 本地快照，版权归 Kanehisa Laboratories，仅限学术使用。</p>'
    + '</div>');

  function paint() {
    if (!S.res) return;
    const st = Object.assign({}, S.style);
    const svg = S.fig === 'bar' ? KG.figBar(S.res, st)
      : S.fig === 'bubble' ? KG.figBubble(S.res, st)
        : S.fig === 'network' ? KG.figNetwork(S.res, st) : KG.figCircle(S.res, st);
    ui.setPlot(svg);
    const r = S.res;
    ui.setChips('<span class="chip ' + (S.info && S.info.ready ? 'ok' : 'warn') + '">背景库 <b>'
      + (S.info && S.info.ready ? S.info.maps + ' 通路 / ' + S.info.compounds + ' 化合物' : '未就绪') + '</b></span>'
      + '<span class="chip">输入 <b>' + r.input.mapped + '</b>/' + r.input.total + '</span>'
      + '<span class="chip">命中 <b>' + r.rows.length + '</b> 条</span>');
    ui.setStatus('padj < 0.05 的通路 ' + r.rows.filter((x) => x.padj < 0.05).length + ' 条；按 p 值排序');
    const tbl = view.querySelector('#kg-table');
    if (tbl) {
      tbl.innerHTML = '<table><thead><tr><th>通路</th><th>命中</th><th>大小</th><th>RF</th><th>padj</th></tr></thead><tbody>'
        + r.rows.slice(0, 30).map((x) => '<tr><td>' + TK.esc(x.name) + '</td><td>' + x.hits + '</td><td>' + x.size
          + '</td><td>' + x.richFactor.toFixed(3) + '</td><td>'
          + (x.padj < 1e-4 ? x.padj.toExponential(1) : x.padj.toFixed(4)) + '</td></tr>').join('')
        + '</tbody></table>';
    }
  }

  async function run() {
    const ids = S.ids.length ? S.ids : view.querySelector('#kg-ids').value.split(/\r?\n/)
      .map((l) => (l.split(/[,\t;]+/)[0] || '').trim()).filter(Boolean);
    if (!ids.length) { Tools.toast('先填化合物 ID', true); return; }
    ui.setStatus('计算中…');
    try {
      const res = await fetch('/api/kegg/enrich', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ids, organism: S.org, minSize: S.params.minSize }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || ('HTTP ' + res.status));
      S.res = data;
      paint();
      if (data.input.unknownCount) Tools.toast(data.input.unknownCount + ' 个 ID 不在背景里，已忽略', true);
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      Tools.toast('富集失败：' + err.message, true);
    }
  }

  ui.bind(S, (path) => { if (path.indexOf('params.') === 0) run(); else paint(); });
  view.querySelector('#kg-figs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-fig]');
    if (!b) return;
    S.fig = b.dataset.fig;
    view.querySelectorAll('#kg-figs .tk-figbtn').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.querySelector('#kg-run').addEventListener('click', () => {
    S.ids = [];
    run();
  });
  view.querySelector('#kg-org').addEventListener('change', (e) => { S.org = e.target.value; run(); });
  view.querySelector('#kg-csv').addEventListener('click', () => {
    if (!S.res) return;
    Tools.download(KG.tableCsv(S.res), 'kegg_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#kg-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#kg-drop'), '.csv,.tsv,.txt,.xlsx', async (f) => {
    try {
      const rows = await XLSXRead(f);
      const lines = rows.filter((r) => r.length && r[0]).map((r) => (r[1] ? r[0] + ',' + r[1] : String(r[0])));
      view.querySelector('#kg-ids').value = lines.join('\n');
      S.ids = [];
      run();
      Tools.toast('已载入 ' + lines.length + ' 行');
    } catch (err) { Tools.toast('读取失败：' + err.message, true); }
  });

  ui.onExport(() => 'kegg_' + S.fig + '_' + Tools.stamp());

  async function loadDemo() {
    try {
      const d = await (await fetch('/api/kegg/demo?limit=40')).json();
      const lines = (d.rows || []).map((r) => (r.log2FC != null ? r.id + ',' + r.log2FC : r.id));
      view.querySelector('#kg-ids').value = lines.join('\n');
      S.ids = [];
      run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  (async function init() {
    try {
      S.info = await (await fetch('/api/kegg/info')).json();
      const sel = view.querySelector('#kg-org');
      if (sel && S.info.organisms) {
        sel.innerHTML = S.info.organisms.map((o) => '<option value="' + o + '"'
          + (o === S.org ? ' selected' : '') + '>' + o + '</option>').join('');
      }
      if (!S.info.ready) {
        ui.setPlot('<div class="tk-note" style="margin:24px">背景库未就绪：先运行 '
          + '<code>python scripts/build_kegg_background.py</code></div>');
        return;
      }
      await loadDemo();
    } catch (err) {
      console.error(err);
      ui.setStatus('后端未连接，取不到 /api/kegg/info');
    }
  })();
};
