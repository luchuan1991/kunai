/* 动态复合柱状图页面（数据作图 → 基础分析 → 柱状/条形）
 *
 * 四列长表（Time / 组 / 系列 / 数值）；底部时间轴可播放、可拖动，
 * 右上角饼图随当前帧给出三个系列的合计。
 * 图形设置五组：文本样式 / 标题设置 / 图形设置 / 图形颜色 / 图形大小。
 */
Pages.tool_dynbar = function (view, it) {
  const S = {
    t1: null, model: null, pos: 0, playing: false, raf: 0, last: 0,
    style: Object.assign({}, DCB2.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '动态复合柱状图',
    sub: '按年份播放的分组柱：柱子在变，轴不动',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>把长表粘进来（四列）</b></div>'
    + '<textarea class="tk-input tk-area" id="dy-text" spellcheck="false" wrap="off" style="height:150px" '
    + 'placeholder="Time	组	系列	数值：&#10;2008	A	series1	30&#10;2008	A	series2	35"></textarea>'
    + '<div class="tk-drop" id="dy-drop" style="margin-top:6px">或拖入 / 点击选择文件（csv、txt、xlsx、xls）</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="dy-run">开始做图</button>'
    + '<button class="btn sm" id="dy-demo">示例数据</button>'
    + '<button class="btn sm" id="dy-csv">导出数据表</button></div>'
    + '<div class="tk-hint" id="dy-msg">列名写 Time / Name / Group / Value 都可以；程序按取值判断哪列是系列。</div>'
    + '<div id="dy-grid"></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body) {
    return '<details class="wsec"' + (secSeq++ === 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times New Roman' },
          { v: 'Microsoft YaHei', t: '微软雅黑' }],
      }, S.style.font)
      + TK.field({ key: 'style.tickSize', label: '刻度字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.tickSize)
      + TK.field({ key: 'style.catSize', label: '组名字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.catSize)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.tlSize', label: '年份字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.tlSize)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 7, max: 20, step: 0.5 }, S.style.axisTitleSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + '<div class="tk-field"><label>标题加粗</label>'
      + '<button class="btn sm' + (S.style.titleBold ? ' primary' : '') + '" id="dy-bold" '
      + 'style="width:30px;font-weight:700;padding:2px 0">B</button></div>')
    + sec('图形设置',
      TK.field({ key: 'style.xlab', label: 'X 轴标题', type: 'text', ph: 'X轴' }, S.style.xlab)
      + TK.field({ key: 'style.ylab', label: 'Y 轴标题', type: 'text', ph: '一般留空' }, S.style.ylab)
      + TK.field({ key: 'style.barRatio', label: '组宽比例', type: 'range', min: 0.3, max: 0.95, step: 0.02 }, S.style.barRatio)
      + TK.field({ key: 'style.tickCount', label: '刻度数量', type: 'range', min: 3, max: 10, step: 1 }, S.style.tickCount)
      + TK.field({ key: 'style.grid', label: '横向网格', type: 'switch' }, S.style.grid)
      + TK.field({ key: 'style.legend', label: '显示图例', type: 'switch' }, S.style.legend)
      + TK.field({ key: 'style.timeline', label: '显示时间轴', type: 'switch' }, S.style.timeline)
      + TK.field({
        key: 'style.speed', label: '播放速度（帧/秒）', type: 'range', min: 0.5, max: 8, step: 0.5,
      }, S.style.speed)
      + TK.field({ key: 'style.loop', label: '循环播放', type: 'switch' }, S.style.loop)
      + TK.field({ key: 'style.pie', label: '右上角饼图', type: 'switch' }, S.style.pie)
      + TK.field({ key: 'style.pieR', label: '饼图半径', type: 'range', min: 20, max: 80, step: 2 }, S.style.pieR)
      + TK.field({
        key: 'style.showYear', label: '年份水印', type: 'switch',
        tip: '导出静态图时，没有时间轴看不出是哪一年，建议导出前打开。',
      }, S.style.showYear)
      + TK.field({ key: 'style.yearSize', label: '水印字号', type: 'range', min: 14, max: 48, step: 1 }, S.style.yearSize))
    + sec('图形颜色',
      TK.field({
        key: 'style.scheme', label: '配色方案', type: 'select',
        tip: '系列颜色同时用于柱子、饼图与图例，三处永远一致。',
        options: Object.keys(DCB2.SCHEME_NAMES).map((k) => ({ v: k, t: DCB2.SCHEME_NAMES[k] })),
      }, S.style.scheme)
      + '<div id="dy-colors" style="margin-top:4px"></div>'
      + '<div class="tk-row"><button class="btn sm" id="dy-reset-color">按方案取色</button></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 560 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="dy-preset">参数复原</button>'
    + '<button class="btn sm primary" id="dy-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：同一批组（A–J）在若干年份上的分组柱状图，按年份逐帧播放；'
      + '右上角饼图给出当前年份三个系列的合计，一眼看出"谁在这年占比最大"。</p>'
    + '<p><b>纵轴全程固定</b>（用所有年份的极值定刻度）。如果轴跟着每帧缩放，'
      + '"柱子变高"可能只是轴变矮了，趋势就成了假的。所以别奇怪某些年份的柱子看着偏矮 —— 那一年本来就低。</p>'
    + '<p><b>帧间过渡只是视觉插值</b>（smoothstep），不代表测到了中间年份；年份标签取最近的整年。</p>'
    + '<p><b>饼图与柱子同源</b>：饼的一块 = 该系列在 10 个组上的合计。'
      + '但饼是占比、柱是绝对高度，别跨着比大小。</p>'
    + '<p><b>导出</b>：PNG/PDF/SVG/TIFF 拿到的是<b>当前帧</b>静态图，动画本身进不了 PDF。'
      + '导出前建议打开「年份水印」，否则图上看不出是哪一年。</p>'
    + '<p><b>数据格式</b>：四列长表 Time / 组 / 系列 / 数值。列名写成 Name、Group 也能认 —— '
      + '程序按"取值像不像 series1/2/3"来判断哪列是系列。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cellTd = (txt, numTxt) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:110px;overflow:hidden;text-overflow:ellipsis;'
    + 'color:#4a5262;' + (numTxt ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows, nColMax) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, nColMax || 5);
    const nRow = Math.min(rows.length - 1, 14);
    let h = '<div style="max-height:240px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
      + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, j === 3 && typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '只预览前 14 行 × ' + nCol + ' 列。</div>';
  }

  function renderGrid() {
    const el = view.querySelector('#dy-grid');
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

  function run() {
    try {
      S.t1 = parseText(view.querySelector('#dy-text').value);
      S.model = DCB2.parseRows(S.t1);
      S.pos = 0;
      stop();
      renderGrid();
      renderColorSlots();
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.model) return;
    try {
      ui.setPlot(DCB2.render(S.model, S.style, S.pos, S.playing));
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const m = S.model;
    const fr = DCB2.frameAt(m, S.pos);
    const year = m.years[fr.yearIdx];
    ui.setChips('<span class="chip ok">年份 <b>' + year + '</b></span>'
      + '<span class="chip">组 <b>' + m.nG + '</b></span>'
      + '<span class="chip">系列 <b>' + m.nS + '</b></span>'
      + '<span class="chip">' + (S.playing ? '播放中' : '已暂停') + '</span>');
    ui.setStatus(m.nF + ' 个年份（' + m.years[0] + '–' + m.years[m.nF - 1] + '）× '
      + m.nG + ' 组 × ' + m.nS + ' 系列；当前 ' + year + ' 帧，三系列合计 '
      + fr.totals.map((v, j) => m.series[j] + ' ' + DCB2.fmt(v)).join(' / ')
      + '；纵轴固定 0–' + Math.ceil(m.vmax / 10) * 10 + '（不随帧缩放）。');
  }

  /* ---------------- 播放 ---------------- */
  function tick(ts) {
    if (!S.playing) return;
    if (!S.last) S.last = ts;
    const dt = Math.min(0.2, (ts - S.last) / 1000);
    S.last = ts;
    S.pos += (+S.style.speed || 3) * dt;
    if (S.pos >= S.model.nF - 1) {
      if (S.style.loop !== false) S.pos = 0;
      else { S.pos = S.model.nF - 1; S.playing = false; }
    }
    paint();
    if (S.playing) S.raf = requestAnimationFrame(tick);
  }
  function play() {
    if (!S.model) return;
    if (S.pos >= S.model.nF - 1) S.pos = 0;
    S.playing = true;
    S.last = 0;
    S.raf = requestAnimationFrame(tick);
    paint();
  }
  function stop() {
    S.playing = false;
    if (S.raf) cancelAnimationFrame(S.raf);
    S.raf = 0;
  }

  /* ---------------- 颜色槽 ---------------- */
  function renderColorSlots() {
    const box = view.querySelector('#dy-colors');
    if (!box || !S.model) return;
    let h = '';
    S.model.series.forEach((s, j) => {
      h += '<div class="tk-field"><label title="' + TK.esc(s) + '">' + TK.esc(s) + '</label>'
        + '<input type="color" data-scol="' + TK.esc(s) + '" value="' + DCB2.colorOf(S.style, s, j) + '" '
        + 'style="width:44px;height:22px;padding:0;border:1px solid #d7dce6;border-radius:4px;background:#fff"></div>';
    });
    box.innerHTML = h;
    box.querySelectorAll('[data-scol]').forEach((el) => {
      el.addEventListener('input', () => {
        S.style.seriesColors = Object.assign({}, S.style.seriesColors);
        S.style.seriesColors[el.dataset.scol] = el.value;
        paint();
      });
    });
  }

  /* ---------------- 数据入口 ---------------- */
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/dynbar/demo_data.json')).json();
      view.querySelector('#dy-text').value = d.rows.map((r) => r.join('\t')).join('\n');
      const msg = view.querySelector('#dy-msg');
      if (msg) msg.innerHTML = '示例数据：' + (d.rows.length - 1) + ' 行（7 个年份 × 10 组 × 3 系列）。';
      run();
    } catch (e) {
      Tools.toast('示例数据取不到：' + e.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      view.querySelector('#dy-text').value = rows.map((r) => r.join('\t')).join('\n');
      run();
    } catch (e) {
      console.error(e);
      Tools.toast('读取失败：' + e.message, true);
    }
  }

  /* ---------------- 时间轴交互 ---------------- */
  function frameFromEvent(e, track) {
    const box = track.getBoundingClientRect();
    const f = box.width > 0 ? (e.clientX - box.left) / box.width : 0;
    const nf = +track.dataset.nf || 2;
    return Math.max(0, Math.min(nf - 1, f * (nf - 1)));
  }

  let scrubbing = false;
  function bindTimeline() {
    const host = view.querySelector('#tk-plot');
    if (!host) return;
    host.addEventListener('mousedown', (e) => {
      const t = e.target;
      const track = t.closest ? t.closest('[data-tl="track"]') : null;
      if (track) {
        scrubbing = true;
        stop();
        S.pos = frameFromEvent(e, track);
        paint();
        e.preventDefault();
        return;
      }
      const idx = t.closest ? t.closest('[data-tl-idx]') : null;
      if (idx) {
        stop();
        S.pos = +idx.dataset.tlIdx;
        paint();
        e.preventDefault();
        return;
      }
      const btn = t.closest ? t.closest('[data-tl]') : null;
      if (!btn) return;
      const act = btn.dataset.tl;
      if (act === 'play') { if (S.playing) { stop(); paint(); } else play(); }
      else if (act === 'prev') { stop(); S.pos = Math.max(0, Math.round(S.pos) - 1); paint(); }
      else if (act === 'next') { stop(); S.pos = Math.min(S.model.nF - 1, Math.round(S.pos) + 1); paint(); }
      e.preventDefault();
    });
    window.addEventListener('mousemove', (e) => {
      if (!scrubbing) return;
      const track = view.querySelector('[data-tl="track"]');
      if (!track) return;
      S.pos = frameFromEvent(e, track);
      paint();
    });
    window.addEventListener('mouseup', () => { scrubbing = false; });
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#dy-run').addEventListener('click', run);
  view.querySelector('#dy-demo').addEventListener('click', loadDemo);
  view.querySelector('#dy-csv').addEventListener('click', () => {
    if (!S.model) { Tools.toast('还没有结果', true); return; }
    Tools.download(DCB2.toCsv(S.model), 'dyn_bar_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#dy-bold').addEventListener('click', () => {
    S.style.titleBold = !S.style.titleBold;
    view.querySelector('#dy-bold').classList.toggle('primary', S.style.titleBold);
    paint();
  });
  view.querySelector('#dy-reset-color').addEventListener('click', () => {
    S.style.seriesColors = {};
    renderColorSlots();
    paint();
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#dy-preset').addEventListener('click', () => {
    stop();
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    renderColorSlots();
    if (S.model) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#dy-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.dynbar.style', JSON.stringify(S.style));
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
    const b = view.querySelector('#dy-bold');
    if (b) b.classList.toggle('primary', !!S.style.titleBold);
  }

  Tools.dropzone(view.querySelector('#dy-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, (path) => {
    if (path === 'style.scheme') {
      S.style.seriesColors = {};
      renderColorSlots();
    }
    paint();
  });

  ui.onExport(() => 'dyn_bar_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.dynbar.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    bindTimeline();
    await loadDemo();
  })();
};
