/* 动态玉块图页面（数据作图 → 基础分析 / 环形）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图分四组：文本样式 / 标题设置 / 图形设置 / 图形颜色。
 * 动画：逐帧切换（每列一帧），播放速度可调；导出的 SVG 是当前这一帧。
 */
Pages.tool_jadebar = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, JADE.DEFAULT_STYLE),
    frame: 0, speed: 1500, playing: false, timer: null, cache: {},
  };
  const ui = TK.shell(view, {
    title: it.name || '动态玉块图',
    sub: '一组一圈，弧长＝该组在本帧的相对大小；按播放键逐帧动起来',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">宽表：第一列分组，其余每列一帧（如 2001…2006），'
    + '首行可以是年份当表头。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">整行没有数值的会跳过并报数。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ds-run">上传</button>'
    + '<button class="btn sm" id="ds-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置（四组） ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({ key: 'style.labelSize', label: '标签字号', type: 'range', min: 7, max: 24, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.groupLetterSize', label: '组名字号', type: 'range', min: 7, max: 24, step: 0.5 }, S.style.groupLetterSize)
      + TK.field({
        key: 'style.labelMode', label: '标签显示形式', type: 'select',
        options: [{ v: 'value', t: '数值' }, { v: 'pct', t: '百分比' }, { v: 'both', t: '全显示' }],
        tip: '原图是「百分比」。',
      }, S.style.labelMode))
    + sec('标题设置',
      TK.field({ key: 'style.titleText', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.titleText)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 30, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))
    + sec('图形设置',
      TK.field({ key: 'style.scale', label: '图形大小', type: 'range', min: 0.6, max: 1.15, step: 0.01 }, S.style.scale)
      + TK.field({ key: 'style.ringW', label: '条带宽度', type: 'range', min: 0.02, max: 0.1, step: 0.002,
        tip: '圈厚 / 外径，原图 0.052。' }, S.style.ringW)
      + TK.field({ key: 'style.ringGap', label: '圈间隙', type: 'range', min: 0, max: 0.03, step: 0.002 }, S.style.ringGap)
      + TK.field({ key: 'style.startDeg', label: '起点角度（度）', type: 'range', min: 0, max: 355, step: 5 }, S.style.startDeg)
      + TK.field({
        key: 'style.fracMode', label: '弧长按什么归一', type: 'select',
        options: [{ v: 'global', t: '全表最大值（跨帧可比）' }, { v: 'frame', t: '本帧最大值（每帧都有一圈满）' }],
      }, S.style.fracMode)
      + TK.field({ key: 'style.labelGap', label: '中心条目间距', type: 'range', min: 24, max: 80, step: 2 }, S.style.labelGap)
      + TK.field({ key: 'style.pillH', label: '胶囊高度', type: 'range', min: 16, max: 44, step: 1 }, S.style.pillH)
      + TK.field({ key: 'style.showFrame', label: '显示当前帧名', type: 'switch' }, S.style.showFrame)
      + '<div style="margin:10px 0 4px;font-size:12px;color:#5b6474">播放控制</div>'
      + '<div class="tk-row" style="gap:6px;margin-bottom:6px">'
      + '<button class="btn sm primary" id="pg-play" style="flex:1">播放</button>'
      + '<button class="btn sm" id="pg-step" style="flex:1">下一帧</button></div>'
      + '<div class="tk-field" style="display:block"><label>当前帧 <b id="pg-fname">-</b></label>'
      + '<input id="pg-slider" type="range" min="0" max="0" step="1" value="0" style="width:100%;margin-top:4px"></div>'
      + TK.field({ key: 'speed', label: '播放速度（ms）', type: 'number', num: true, step: 100, min: 100 }, S.speed))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(JADE.PALETTE_NAMES).map((k) => ({ v: k, t: JADE.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + '<div id="gc-series" style="margin:6px 0 2px"></div>'
      + '<div class="tk-row" style="margin-top:4px"><button class="btn sm" id="gc-random">随机变色</button></div>')
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="ds-preset">参数复原</button>'
    + '<button class="btn sm primary" id="ds-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：一组一圈，从 12 点起顺时针扫；弧长 = 该组在这一帧的数值 ÷ 归一基准。'
      + '淡灰蓝的底轨是"满格"刻度，颜色弧是当前值，所以一眼能看出离满还差多少。</p>'
    + '<p><b>动画是怎么来的</b>：表里每一列就是一张"帧"（本例 2001…2006），播放时逐帧切换，'
      + '弧长和中心数字一起变。导出的 SVG 是<b>当前这一帧</b>的静态图——要 GIF/视频请逐帧导出后合成。</p>'
    + '<p><b>两种归一基准</b>：<b>全表最大值</b>（默认）跨帧可比，但某一帧可能没有一圈是满的；'
      + '<b>本帧最大值</b>每帧都有一圈满格，适合看"谁在这帧领先"，但帧与帧之间不能直接比长度。</p>'
    + '<p><b>读图边界</b>：① 中心百分比是"相对基准的比例"，不是占比，别读成百分比构成；'
      + '② 圈与圈之间只是并排，不代表同一总量下的拆分；③ 帧与帧之间只有在"全表最大值"口径下才可比长度。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, isnum) => '<td style="padding:2px 6px;border:1px solid #e6e9f0;white-space:nowrap;'
    + 'max-width:110px;overflow:hidden;text-overflow:ellipsis;color:#4a5262;'
    + (isnum ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const nCol = Math.min((rows[0] || []).length, 9);
    const nRow = Math.min(rows.length - 1, 10);
    let h = '<div style="max-height:200px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">只预览前 10 行。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#ds-grid');
    const dims = view.querySelector('#ds-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, (S.t1[0] || []).length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 逐组取色 ---------------- */
  function colorOf(i) {
    const pal = JADE.PALETTES[S.style.palette] || JADE.PALETTES.original;
    return (Array.isArray(S.style.colors) && S.style.colors[i]) || pal.colors[i % pal.colors.length];
  }
  function renderColorRows() {
    const box = view.querySelector('#gc-series');
    if (!box) return;
    if (!S.data || !S.data.groups.length) { box.innerHTML = '<div class="tk-hint">载入数据后，这里按分组逐个给取色器。</div>'; return; }
    box.innerHTML = S.data.groups.map((g, i) => '<div class="tk-field" style="display:flex;align-items:center;'
      + 'justify-content:space-between;gap:8px;margin:3px 0">'
      + '<label style="margin:0;font-size:12px">' + TK.esc(g) + '：</label>'
      + '<input type="color" data-i="' + i + '" value="' + colorOf(i) + '" '
      + 'style="width:56px;height:24px;padding:0;border:1px solid #d6dbe6;border-radius:4px;background:#fff">'
      + '</div>').join('');
    box.querySelectorAll('input[type=color]').forEach((el) => {
      el.addEventListener('input', () => {
        if (!Array.isArray(S.style.colors)) S.style.colors = [];
        S.style.colors[+el.dataset.i] = el.value;
        S.cache = {};
        paint();
      });
    });
  }

  /* ---------------- 播放器 ---------------- */
  function syncPlayer() {
    const sl = view.querySelector('#pg-slider');
    const nm = view.querySelector('#pg-fname');
    const n = S.data ? S.data.nFrame : 0;
    if (sl) { sl.max = String(Math.max(0, n - 1)); sl.value = String(S.frame); }
    if (nm) nm.textContent = (S.data && S.data.frames[S.frame]) || '-';
    const b = view.querySelector('#pg-play');
    if (b) b.textContent = S.playing ? '暂停' : '播放';
  }
  function stopPlay() {
    if (S.timer) { clearInterval(S.timer); S.timer = null; }
    S.playing = false;
    syncPlayer();
  }
  function startPlay() {
    if (!S.data || S.data.nFrame < 2) { Tools.toast('至少要两帧才能播放', true); return; }
    stopPlay();
    S.playing = true;
    syncPlayer();
    S.timer = setInterval(() => {
      S.frame = (S.frame + 1) % S.data.nFrame;
      paint();
    }, Math.max(100, +S.speed || 1500));
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.cache = {};
      S.data = JADE.parse(S.t1);
      S.frame = Math.min(S.frame, Math.max(0, S.data.nFrame - 1));
      paint();
      renderColorRows();
      syncPlayer();
    } catch (err) {
      console.error(err);
      stopPlay();
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.data) return;
    const t0 = Date.now();
    try {
      /* 每帧缓存一份，播放时只做 DOM 替换 */
      const key = S.frame + '|' + JSON.stringify(S.style);
      if (!S.cache[key]) {
        if (Object.keys(S.cache).length > 60) S.cache = {};
        S.cache[key] = JADE.render(S.data, S.style, S.frame);
      }
      ui.setPlot(S.cache[key]);
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    syncPlayer();
    const ms = Date.now() - t0;
    const d = S.data;
    const fi = S.frame;
    const vals = d.values.map((row, i) => ({ g: d.groups[i], v: row[fi] || 0 }));
    const top1 = vals.slice().sort((a, b) => b.v - a.v)[0];
    const base = S.style.fracMode === 'frame' ? Math.max.apply(null, vals.map((o) => o.v)) : d.vmax;
    ui.setChips('<span class="chip ok">分组 <b>' + d.groups.length + '</b></span>'
      + '<span class="chip">帧 <b>' + d.nFrame + '</b></span>'
      + '<span class="chip">当前 <b>' + TK.esc(d.frames[fi] || '-') + '</b></span>'
      + '<span class="chip">基准 <b>' + base + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.groups.length + ' 组 × ' + d.nFrame + ' 帧；当前第 ' + (fi + 1) + ' 帧（'
      + (d.frames[fi] || '-') + '），归一基准 ' + base + '（'
      + (S.style.fracMode === 'frame' ? '本帧最大值' : '全表最大值') + '）。'
      + '这一帧最高是 ' + top1.g + '（' + top1.v + '，' + (top1.v / (base || 1) * 100).toFixed(2) + '%）。'
      + '用时 ' + ms + ' ms。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#ds-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#ds-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, (rows[0] || []).length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/jadebar/demo_data.json')).json();
      setT1(d.rows, '示例数据（5 组 × 6 帧）');
      view.querySelector('#ds-msg').innerHTML = '示例即你这份表：A~E 五组，2001~2006 六帧。'
        + '点「播放」看逐帧变化，速度可调。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      setT1(rows, file.name);
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#ds-pick').addEventListener('click', () => view.querySelector('#dsd-drop').click());
  view.querySelector('#ds-demo').addEventListener('click', loadDemo);
  view.querySelector('#ds-run').addEventListener('click', run);
  view.querySelector('#ds-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(JADE.toCsv(S.data), 'jade_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#pg-play').addEventListener('click', () => {
    if (S.playing) stopPlay(); else startPlay();
  });
  view.querySelector('#pg-step').addEventListener('click', () => {
    if (!S.data) return;
    stopPlay();
    S.frame = (S.frame + 1) % S.data.nFrame;
    paint();
  });
  view.querySelector('#pg-slider').addEventListener('input', (e) => {
    stopPlay();
    S.frame = +e.target.value || 0;
    paint();
  });
  view.querySelector('#gc-random').addEventListener('click', () => {
    const rnd = () => '#' + [0, 0, 0].map(() => {
      const v = 50 + Math.round(Math.random() * 170);
      return ('0' + v.toString(16)).slice(-2);
    }).join('');
    S.style.colors = (S.data ? S.data.groups : []).map(rnd);
    S.cache = {};
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已随机换色');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ds-preset').addEventListener('click', () => {
    stopPlay();
    S.style = JSON.parse(JSON.stringify(PRESET));
    S.cache = {};
    syncDom();
    renderColorRows();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ds-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.jade.style', JSON.stringify(S.style));
      localStorage.setItem('kunai.jade.speed', String(S.speed));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
    });
    view.querySelectorAll('[data-for]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.for);
      el.textContent = v == null ? '' : v;
    });
    const sp = view.querySelector('#f_speed');
    if (sp) sp.value = S.speed;
  }

  Tools.dropzone(view.querySelector('#dsd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'speed') {
      S.speed = Math.max(100, +S.speed || 1500);
      if (S.playing) startPlay();
      return;
    }
    S.cache = {};
    paint();
    if (S.data) renderColorRows();
  });

  ui.onExport(() => 'jade_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.jade.style') || 'null');
      if (saved && typeof saved === 'object') { S.style = Object.assign(S.style, saved); }
      const sp = localStorage.getItem('kunai.jade.speed');
      if (sp) S.speed = +sp || 1500;
      syncDom();
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
    renderColorRows();
    syncPlayer();
  })();

  /* 离开页面时把定时器停掉，别在后台空转 */
  view.addEventListener('DOMNodeRemoved', () => stopPlay());
};
