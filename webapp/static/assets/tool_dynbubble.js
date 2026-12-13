/* 动态气泡图页面（数据作图 → 基础分析 → 气泡图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，图形设置五组：
 * 图形大小 / 文本样式 / 标题设置 / 图形设置 / 图形颜色。
 * 图下方自带播放条：播放、暂停、进度滑块、当前年份；动画靠 rAF 改属性，不重建 DOM。
 */
Pages.tool_dynbubble = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, DBC.DEFAULT_STYLE),
    pos: 0, playing: false, raf: null, last: 0,
  };
  const ui = TK.shell(view, {
    title: it.name || '动态气泡图',
    sub: '每个气泡是一个对象，随年份移动、变大；轴范围全程固定，才看得出谁在变',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>把表格粘进来</b></div>'
    + '<textarea class="tk-input tk-area" id="db-text" spellcheck="false" wrap="off" style="height:132px" '
    + 'placeholder="五列：Time / Name / X / Y / Value（可带表头）：&#10;Time&#9;Name&#9;X&#9;Y&#9;Value&#10;2008&#9;A&#9;20&#9;30&#9;6"></textarea>'
    + '<div class="tk-drop" id="db-drop" style="margin-top:6px">或拖入 / 点击选择文件（csv、txt、xlsx、xls）</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="db-run">开始做图</button>'
    + '<button class="btn sm" id="db-demo">示例数据</button>'
    + '<button class="btn sm" id="db-csv">导出数据表</button></div>'
    + '<div class="tk-hint" id="db-msg">第 1 列时间（帧）、第 2 列对象名、第 3/4 列 X/Y、第 5 列数值（气泡大小）。'
    + '同一对象在不同帧各一行，缺帧就会淡出。</div>'
    + '<div id="db-grid"></div>');

  /* ---------------- 页签 2：图形设置（五组） ---------------- */
  let secSeq = 0;
  function sec(title, body) {
    return '<details class="wsec"' + (secSeq++ === 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 460 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height)
      + TK.field({
        key: 'style.maxR', label: '最大气泡半径', type: 'range', min: 8, max: 46, step: 1,
        tip: '面积 ∝ 数值，这里调的是"最大值那个气泡"的半径。',
      }, S.style.maxR))
    + sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times New Roman' },
          { v: 'Microsoft YaHei', t: '微软雅黑' }],
      }, S.style.font)
      + TK.field({ key: 'style.labelSize', label: '刻度字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.labelColor', label: '刻度颜色', type: 'color' }, S.style.labelColor)
      + TK.field({ key: 'style.showYear', label: '显示年份水印', type: 'switch' }, S.style.showYear)
      + TK.field({ key: 'style.yearSize', label: '年份字号', type: 'range', min: 20, max: 120, step: 2 }, S.style.yearSize)
      + TK.field({ key: 'style.yearColor', label: '年份颜色', type: 'color' }, S.style.yearColor))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="db-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('图形设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: '如 人均收入' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: '如 预期寿命' }, S.style.ylab)
      + TK.field({
        key: 'style.logx', label: 'X 轴对数刻度', type: 'switch',
        tip: '收入、人口这类跨度大的变量用对数轴；X ≤ 0 的点会被跳过。',
      }, S.style.logx)
      + TK.field({ key: 'style.ticks', label: '刻度数量', type: 'range', min: 3, max: 10, step: 1 }, S.style.ticks)
      + TK.field({ key: 'style.grid', label: '显示横向网格', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.legend', label: '显示对象图例', type: 'switch' }, S.style.legend)
      + TK.field({
        key: 'style.speed', label: '播放速度（帧/秒）', type: 'range', min: 0.5, max: 6, step: 0.1,
      }, S.style.speed)
      + TK.field({ key: 'style.loop', label: '循环播放', type: 'switch' }, S.style.loop))
    + sec('图形颜色',
      TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        tip: '按对象（Name）着色，同一对象在整个动画里颜色不变。',
        options: Object.keys(DBC.PALETTE_NAMES).map((k) => ({ v: k, t: DBC.PALETTE_NAMES[k] })),
      }, S.style.palette)
      + TK.field({ key: 'style.opacity', label: '气泡透明度', type: 'range', min: 0.3, max: 1, step: 0.02 }, S.style.opacity)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 15, step: 0.5 }, S.style.legendSize))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="db-preset">参数复原</button>'
    + '<button class="btn sm primary" id="db-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：把"分组气泡图"沿时间轴摊开。每个对象在每个时间点都有 X、Y、大小三个数，'
      + '连起来就是它在二维平面上的迁移路径 —— 适合讲"谁追上了谁"这类变化过程。</p>'
    + '<p><b>三个要点</b>：① 轴范围全程固定，绝不随帧缩放，否则"变大变快"都是假象；'
      + '② 气泡面积 ∝ 数值，半径 ∝ √数值，所以看上去没大两倍，实际值可能已经是四倍；'
      + '③ 中间帧是缓动插值（smoothstep），只是视觉过渡，不代表真实测到了中间年份。</p>'
    + '<p><b>数据格式</b>：五列 Time / Name / X / Y / Value。同一 Name 在不同 Time 各占一行，'
      + '时间列必须是数值（年份、月份序号都行）。某帧缺这个对象时，气泡会淡到 35% 并停在原位，不做外推。</p>'
    + '<p><b>导出</b>：SVG / PNG / PDF / TIFF 导出的是<b>当前帧</b>的静态画面 —— 动画本身不能进 PDF。'
      + '要动图请在页面上录屏，或改用平台的动态条形图（出 GIF）。</p>'
    + '<p><b>边界</b>：X、Y、大小三列的口径必须全程一致（同一单位、同一算法），'
      + '否则跨帧比较没意义；对象多了图例和气泡都会挤，超过 15 个建议拆图或只保留重点对象。</p>'
    + '</div>');

  /* ---------------- 播放条 ---------------- */
  const stage = view.querySelector('.tk-stage');
  if (stage) {
    stage.insertAdjacentHTML('beforeend',
      '<div class="db-ctl">'
      + '<button class="btn sm primary" id="db-play">▶ 播放</button>'
      + '<input type="range" id="db-seek" min="0" max="0" step="0.01" value="0" style="flex:1;min-width:80px">'
      + '<span class="db-pos" id="db-pos">0 / 0</span>'
      + '</div>');
  }

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, numTxt) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:150px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (numTxt ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows, nColMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 5);
    const nRow = Math.min(rows.length - 1, 12);
    let h = '<div style="max-height:230px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cell(v, false, j > 0 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 12 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#db-grid');
    if (el) el.innerHTML = gridOf(S.t1, 5);
  }

  /* ---------------- 计算与出图 ---------------- */
  function parseText(text) {
    const lines = String(text || '').replace(/\r/g, '').split('\n').filter((l) => l.trim() !== '');
    if (!lines.length) throw new Error('文本框是空的');
    const sep = lines[0].indexOf('\t') >= 0 ? '\t' : (lines[0].indexOf(',') >= 0 ? ',' : /\s+/);
    return lines.map((l) => (typeof sep === 'string' ? l.split(sep) : l.trim().split(sep)))
      .map((r) => r.map((c) => c.trim()));
  }

  function stop() {
    S.playing = false;
    if (S.raf) { cancelAnimationFrame(S.raf); S.raf = null; }
    const b = view.querySelector('#db-play');
    if (b) { b.textContent = '▶ 播放'; b.classList.add('primary'); }
  }

  function tick(ts) {
    if (!S.playing) return;
    if (!S.last) S.last = ts;
    const dt = (ts - S.last) / 1000;
    S.last = ts;
    const last = Math.max(0.0001, (S.data.frames - 1));
    S.pos += dt * (+S.style.speed || 2.2);
    if (S.pos >= last) {
      if (S.style.loop) S.pos = 0;
      else { S.pos = last; paint(); stop(); return; }
    }
    paint(true);
    S.raf = requestAnimationFrame(tick);
  }

  function play() {
    if (!S.data || S.data.frames < 2) { Tools.toast('至少要有 2 个时间点才能播放', true); return; }
    if (S.playing) { stop(); return; }
    S.playing = true;
    S.last = 0;
    const b = view.querySelector('#db-play');
    if (b) { b.textContent = '⏸ 暂停'; b.classList.remove('primary'); }
    S.raf = requestAnimationFrame(tick);
  }

  /* light=true 时只改属性（动画帧），否则整张重画 */
  function paint(light) {
    if (!S.data) return;
    const svgEl = view.querySelector('#tk-plot svg');
    if (light && svgEl && svgEl.querySelector('g.db-b')) {
      DBC.applyFrame(svgEl, S.data, S.style, S.pos);
    } else {
      try {
        ui.setPlot(DBC.render(S.data, S.style, S.pos));
      } catch (err) {
        console.error(err);
        ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
        return;
      }
    }
    const seek = view.querySelector('#db-seek');
    if (seek) {
      seek.max = String(Math.max(0, S.data.frames - 1));
      seek.value = String(S.pos);
    }
    const pos = view.querySelector('#db-pos');
    if (pos) pos.textContent = (Math.round(S.pos * 10) / 10) + ' / ' + Math.max(0, S.data.frames - 1);
  }

  function run() {
    stop();
    const ta = view.querySelector('#db-text');
    try {
      S.t1 = parseText(ta ? ta.value : '');
      S.data = DBC.parseRows(S.t1);
      S.pos = 0;
      renderGrid();
      paint();
      chips();
    } catch (err) {
      console.error(err);
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function chips() {
    const d = S.data;
    if (!d) return;
    ui.setChips('<span class="chip ok">对象 <b>' + d.names.length + '</b></span>'
      + '<span class="chip">时间点 <b>' + d.frames + '</b></span>'
      + '<span class="chip">记录 <b>' + d.n + '</b></span>'
      + '<span class="chip">' + d.times[0] + ' – ' + d.times[d.times.length - 1] + '</span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.names.length + ' 个对象 × ' + d.frames + ' 个时间点（'
      + d.times[0] + '–' + d.times[d.times.length - 1] + '）；X ' + d.xmin + '–' + d.xmax
      + '，Y ' + d.ymin + '–' + d.ymax + '，Value 最大 ' + d.vmax + '。轴范围全程固定。');
  }

  /* ---------------- 数据入口 ---------------- */
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/dynbubble/demo_data.json')).json();
      const text = d.rows.map((r) => r.join('\t')).join('\n');
      const ta = view.querySelector('#db-text');
      if (ta) ta.value = text;
      const msg = view.querySelector('#db-msg');
      if (msg) msg.innerHTML = '示例数据：' + (d.rows.length - 1) + ' 行 = 10 个对象 × 8 个年份（2008–2015）。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      const ta = view.querySelector('#db-text');
      if (ta) ta.value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#db-run').addEventListener('click', run);
  view.querySelector('#db-demo').addEventListener('click', loadDemo);
  view.querySelector('#db-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(DBC.toCsv(S.data), 'dyn_bubble_' + Tools.stamp() + '.csv');
  });
  const playBtn = view.querySelector('#db-play');
  if (playBtn) playBtn.addEventListener('click', play);
  const seekEl = view.querySelector('#db-seek');
  if (seekEl) {
    seekEl.addEventListener('input', () => {
      stop();
      S.pos = +seekEl.value || 0;
      paint();
    });
  }
  view.querySelector('#db-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#db-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#db-preset').addEventListener('click', () => {
    stop();
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) { S.pos = 0; paint(); }
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#db-save').addEventListener('click', () => {
    try {
      const keep = { width: S.style.width, height: S.style.height };
      localStorage.setItem('kunai.dynbubble.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#db-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#db-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => { if (S.data) { stop(); paint(); } });

  ui.onExport(() => 'dyn_bubble_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.dynbubble.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
