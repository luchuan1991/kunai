/* GO 富集工具（页面版）：BP/CC/MF 分类 + 四张图，出图复用 KEGG 的渲染器 */

Pages.tool_go = function (view, it) {
  const S = {
    ids: [], res: null, info: null,
    sp: 'hsa',
    fig: 'bar',
    params: { minSize: 5, aspect: 'ALL' },
    style: Object.assign({}, KG.DEFAULT_STYLE, { title: '', width: 760, height: 620, unitLabel: 'GO 术语' }),
  };
  const ui = TK.shell(view, { title: it.name, sub: '输入 UniProt accession，映射到 GO 术语后做超几何检验' });

  const stage = view.querySelector('.tk-stage');
  stage.insertAdjacentHTML('afterbegin',
    '<div class="tk-figs" id="go-figs">'
    + '<button class="tk-figbtn on" data-fig="bar">柱状图</button>'
    + '<button class="tk-figbtn" data-fig="bubble">气泡图</button>'
    + '<button class="tk-figbtn" data-fig="network">网络图</button>'
    + '<button class="tk-figbtn" data-fig="circle">圈图</button></div>');

  ui.pane('数据',
    '<div class="tk-drop" id="go-drop">拖入 CSV / XLSX（第一列 UniProt ID，第二列可放 log2FC）</div>'
    + '<textarea class="tk-input tk-area" id="go-ids" spellcheck="false" placeholder="P04406,1.25&#10;P00558,-0.83"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="go-run">跑富集</button>'
    + '<button class="btn sm" id="go-demo">示例数据</button>'
    + '<button class="btn sm" id="go-csv">导出结果</button></div>'
    + '<div class="tk-table" id="go-table"></div>'
    + '<div class="tk-hint">表格只显示前 30 条；完整结果在导出 CSV 里。'
    + '「示例数据」是糖酵解相关基因，只为演示流程；换成自己的 UniProt 列表即可。</div>');

  ui.pane('参数',
    '<div class="tk-field"><label>物种</label><select class="tk-input" id="go-sp"></select></div>'
    + TK.field({ key: 'params.aspect', label: 'GO 分类', type: 'select',
      options: [{ v: 'ALL', t: '全部 BP/CC/MF' }, { v: 'BP', t: '生物学过程 BP' },
        { v: 'CC', t: '细胞组分 CC' }, { v: 'MF', t: '分子功能 MF' }] }, S.params.aspect)
    + TK.field({ key: 'params.minSize', label: '最小术语大小', type: 'number', num: true, min: 2, max: 500 }, S.params.minSize)
    + TK.field({ key: 'style.maxItems', label: '展示条数', type: 'number', num: true, min: 3, max: 40 }, S.style.maxItems)
    + TK.field({ key: 'style.networkTop', label: '网络图术语数', type: 'number', num: true, min: 1, max: 12 }, S.style.networkTop)
    + TK.field({ key: 'style.xMetric', label: 'X 轴指标', type: 'select',
      options: [{ v: 'rich', t: 'RichFactor' }, { v: 'logp', t: '−log10(padj)' }] }, S.style.xMetric)
    + '<div class="tk-note">背景 = 该物种所有被 GO 注释过的基因（人约 2 万）。'
    + '带 NOT 的注释在构建快照时已剔除；GO 的层级继承已由注释文件自带，不再沿 DAG 二次传播。</div>'
    + '<div class="tk-note" id="go-spnote"></div>');

  ui.pane('样式',
    '<div class="tk-grid2">'
    + TK.field({ key: 'style.colorLow', label: '高显著', type: 'color' }, S.style.colorLow)
    + TK.field({ key: 'style.colorHigh', label: '低显著', type: 'color' }, S.style.colorHigh)
    + '</div>'
    + TK.field({ key: 'style.colorBy', label: '按 p 上色', type: 'select',
      options: [{ v: 'padj', t: '是' }, { v: 'none', t: '否（单色）' }] }, S.style.colorBy)
    + TK.field({ key: 'style.labelSize', label: '术语字号', type: 'range', min: 7, max: 18, step: 1 }, S.style.labelSize)
    + TK.field({ key: 'style.truncate', label: '名字截断', type: 'range', min: 12, max: 80, step: 2 }, S.style.truncate)
    + TK.field({ key: 'style.pointMin', label: '气泡最小半径', type: 'range', min: 2, max: 12, step: 0.5 }, S.style.pointMin)
    + TK.field({ key: 'style.pointMax', label: '气泡最大半径', type: 'range', min: 6, max: 26, step: 0.5 }, S.style.pointMax)
    + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
    + TK.field({ key: 'style.title', label: '标题', type: 'text' }, S.style.title)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 460 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>算的是什么</b>：把基因集映射到 GO 术语，检验某术语里的基因是否比随机更多。'
    + '超几何右尾给 p，BH 给 padj，RichFactor = 命中数 / 该术语注释基因数。</p>'
    + '<p><b>输入要求</b>：第一列必须是 <b>UniProt accession</b>（如 P04406）。'
    + '用基因名或 Ensembl ID 会大量对不上——工具不猜，直接报"映射不上"的条数。</p>'
    + '<p><b>结果怎么读</b>：BP/CC/MF 分开看，别混在一起排序；'
    + '术语越大（size 上千）越容易显著，优先看 size 在几十到几百、RichFactor 高的。'
    + 'GO 术语存在父子关系，显著项常成串出现，这是层级结构导致的，不是独立发现。</p>'
    + '<p><b>数据来源</b>：GO Consortium 注释文件 + go-basic.obo，本地快照，学术使用。</p>'
    + '</div>');

  /* 行结构与 KEGG 一致（compounds 里放基因），直接复用 KG 的四个渲染器 */
  function paint() {
    if (!S.res) return;
    const st = Object.assign({}, S.style);
    const svg = S.fig === 'bar' ? KG.figBar(S.res, st)
      : S.fig === 'bubble' ? KG.figBubble(S.res, st)
        : S.fig === 'network' ? KG.figNetwork(S.res, st) : KG.figCircle(S.res, st);
    ui.setPlot(svg);
    const r = S.res;
    ui.setChips('<span class="chip ' + (r.rows.length ? 'ok' : 'warn') + '">背景 <b>' + r.background.genes + '</b> 基因</span>'
      + '<span class="chip">输入 <b>' + r.input.mapped + '</b>/' + r.input.total + '</span>'
      + '<span class="chip">命中 <b>' + r.rows.length + '</b> 个术语</span>'
      + '<span class="chip">' + (r.aspect === 'ALL' ? 'BP+CC+MF' : r.aspect) + '</span>');
    ui.setStatus('padj < 0.05 的术语 ' + r.rows.filter((x) => x.padj < 0.05).length + ' 个；按 p 值排序');
    const tbl = view.querySelector('#go-table');
    if (tbl) {
      // 面板只有 360px，六列会挤成横向滚动；这里只留四列，分类与大小在导出 CSV 里
      tbl.innerHTML = '<table><thead><tr><th>GO</th><th>术语</th><th>命中</th><th>padj</th></tr></thead><tbody>'
        + r.rows.slice(0, 30).map((x) => '<tr><td>' + x.id.replace('GO:', '') + '</td>'
          + '<td style="white-space:normal;max-width:150px">' + TK.esc(x.name) + '</td>'
          + '<td>' + x.hits + '</td><td>'
          + (x.padj < 1e-4 ? x.padj.toExponential(1) : x.padj.toFixed(4)) + '</td></tr>').join('')
        + '</tbody></table>';
    }
  }

  async function run() {
    const ids = S.ids.length ? S.ids : view.querySelector('#go-ids').value.split(/\r?\n/)
      .map((l) => (l.split(/[,\t;]+/)[0] || '').trim()).filter(Boolean);
    if (!ids.length) { Tools.toast('先填 UniProt ID', true); return; }
    ui.setStatus('计算中…');
    try {
      const res = await fetch('/api/go/enrich', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ids, species: S.sp, minSize: S.params.minSize, aspect: S.params.aspect }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || ('HTTP ' + res.status));
      S.res = data;
      paint();
      if (data.input.unknownCount) {
        Tools.toast(data.input.unknownCount + ' 个 ID 映射不上（需 UniProt accession）', true);
      }
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      Tools.toast('富集失败：' + err.message, true);
    }
  }

  ui.bind(S, (path) => { if (path.indexOf('params.') === 0) run(); else paint(); });
  view.querySelector('#go-figs').addEventListener('click', (e) => {
    const b = e.target.closest('[data-fig]');
    if (!b) return;
    S.fig = b.dataset.fig;
    view.querySelectorAll('#go-figs .tk-figbtn').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.querySelector('#go-run').addEventListener('click', () => { S.ids = []; run(); });
  view.querySelector('#go-sp').addEventListener('change', (e) => { S.sp = e.target.value; run(); });
  view.querySelector('#go-csv').addEventListener('click', () => {
    if (!S.res) return;
    Tools.download(KG.tableCsv(S.res), 'go_enrich_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#go-demo').addEventListener('click', loadDemo);
  Tools.dropzone(view.querySelector('#go-drop'), '.csv,.tsv,.txt,.xlsx', async (f) => {
    try {
      const rows = await XLSXRead(f);
      const lines = rows.filter((r) => r.length && r[0]).map((r) => (r[1] ? r[0] + ',' + r[1] : String(r[0])));
      view.querySelector('#go-ids').value = lines.join('\n');
      S.ids = [];
      run();
      Tools.toast('已载入 ' + lines.length + ' 行');
    } catch (err) { Tools.toast('读取失败：' + err.message, true); }
  });

  ui.onExport(() => 'go_' + S.fig + '_' + Tools.stamp());

  async function loadDemo() {
    try {
      const d = await (await fetch('/api/go/demo?limit=35')).json();
      const lines = (d.rows || []).map((r) => (r.log2FC != null ? r.id + ',' + r.log2FC : r.id));
      view.querySelector('#go-ids').value = lines.join('\n');
      S.ids = [];
      run();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  (async function init() {
    try {
      S.info = await (await fetch('/api/go/info')).json();
      const sel = view.querySelector('#go-sp');
      const built = (S.info.built || []).map((x) => x.id);
      if (sel) {
        sel.innerHTML = (S.info.species || []).map((s) => '<option value="' + s.id + '"'
          + (built.indexOf(s.id) >= 0 ? '' : ' title="尚未构建"')
          + (s.id === S.sp && built.indexOf(s.id) >= 0 ? ' selected' : '') + '>'
          + TK.esc(s.cn) + (built.indexOf(s.id) >= 0 ? '' : '（未构建）') + '</option>').join('');
        if (built.length && built.indexOf(S.sp) < 0) { S.sp = built[0]; sel.value = S.sp; }
      }
      const note = view.querySelector('#go-spnote');
      if (note) {
        note.innerHTML = '已落地：' + (S.info.built || []).map((x) => x.cn).join('、')
          + '。其他物种需要运行 <code>python scripts/build_go_background.py --species &lt;代码&gt;</code> 后刷新。';
      }
      if (!S.info.ready) {
        ui.setPlot('<div class="tk-note" style="margin:24px">还没有任何物种的 GO 快照：运行 '
          + '<code>python scripts/build_go_background.py</code></div>');
        return;
      }
      await loadDemo();
    } catch (err) {
      console.error(err);
      ui.setStatus('后端未连接，取不到 /api/go/info');
    }
  })();
};
