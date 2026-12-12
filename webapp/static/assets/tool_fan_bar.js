/* 扇形柱状图页面
 *
 * 版式对齐平台卡片：三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按截图分四组：图形颜色 / 图表设置（含标签样式）/ 标题设置 / 图形大小。
 */
Pages.tool_fan_bar = function (view, it) {
  const S = {
    t1: null, data: null,
    style: Object.assign({}, FAN.DEFAULT_STYLE),
  };
  const ui = TK.shell(view, {
    title: it.name || '扇形柱状图',
    sub: '一圈切成两半，每格一根放射柱；柱长看绝对值，外圈浅色是满格底',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="ds-name">文件名</label>'
    + '<input id="ds-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="ds-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="ds-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="dsd-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">两列：第 1 列名称，第 2 列数值。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="ds-dims" style="margin:0"></span></div>'
    + '<div id="ds-grid"></div>'
    + '<div class="tk-hint" id="ds-msg">空名称或数值不是数字的行会被跳过并报数。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="ds-run">上传</button>'
    + '<button class="btn sm" id="ds-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }

  ui.pane('图形设置',
    sec('图形颜色',
      TK.field({ key: 'style.barColor', label: '柱子颜色', type: 'color' }, S.style.barColor)
      + TK.field({ key: 'style.trackColor', label: '外圈底色', type: 'color' }, S.style.trackColor)
      + TK.field({
        key: 'style.palette', label: '配色方案', type: 'select',
        options: Object.keys(FAN.PALETTE_NAMES).map((k) => ({ v: k, t: FAN.PALETTE_NAMES[k] })),
        tip: '选一套会同时改柱色与外圈底色。',
      }, S.style.palette))

    + sec('图表设置',
      TK.field({ key: 'style.outerRatio', label: '外圈大小', type: 'range', min: 0.4, max: 1, step: 0.01 }, S.style.outerRatio)
      + TK.field({ key: 'style.holeRatio', label: '内圈大小', type: 'range', min: 0, max: 0.5, step: 0.01,
        tip: '内孔 / 外径；截图约 0.2。' }, S.style.holeRatio)
      + TK.field({ key: 'style.barRatio', label: '最长柱占外径', type: 'range', min: 0.3, max: 0.99, step: 0.01,
        tip: '截图里最长的柱只到约 0.62，外圈留一大截浅色底。' }, S.style.barRatio)
      + TK.field({ key: 'style.gapDeg', label: '上下缝的角度', type: 'range', min: 0, max: 60, step: 1,
        tip: '截图两条缝各 18°。' }, S.style.gapDeg)
      + TK.field({ key: 'style.fillRatio', label: '扇格占格距的比例', type: 'range', min: 0.4, max: 1, step: 0.01 }, S.style.fillRatio)
      + TK.field({ key: 'style.barWidth', label: '柱宽占扇格的比例', type: 'range', min: 0.3, max: 1, step: 0.01,
        tip: '小于 1 时两侧留浅色边。' }, S.style.barWidth)
      + TK.field({ key: 'style.mirror', label: '后半圈再画一遍', type: 'switch',
        tip: '原图如此：后半是前半转 180°。关掉后一圈只排一遍、只占上半圈。' }, S.style.mirror)
      + TK.field({ key: 'style.startDeg', label: '起始角度（度）', type: 'range', min: -180, max: 180, step: 1 }, S.style.startDeg)
      + '<div style="margin:8px 0 2px;font-size:12px;color:#4a5262;font-weight:600">标签样式</div>'
      + TK.field({ key: 'style.labelShow', label: '是否显示', type: 'switch' }, S.style.labelShow)
      + TK.field({ key: 'style.showName', label: '显示名称', type: 'switch' }, S.style.showName)
      + TK.field({ key: 'style.showValue', label: '显示数值', type: 'switch' }, S.style.showValue)
      + TK.field({
        key: 'style.labelFont', label: '字体', type: 'select',
        options: [{ v: 'Arial, Helvetica, sans-serif', t: 'Arial' }, { v: '"Times New Roman", Times, serif', t: 'Times New Roman' },
          { v: '"Microsoft YaHei", sans-serif', t: '微软雅黑' }],
      }, S.style.labelFont)
      + TK.field({ key: 'style.labelColor', label: '文本颜色', type: 'color' }, S.style.labelColor)
      + TK.field({ key: 'style.labelSize', label: '字号', type: 'range', min: 5, max: 24, step: 0.5 }, S.style.labelSize)
      + TK.field({ key: 'style.namePos', label: '名称所在半径', type: 'range', min: 0.4, max: 0.99, step: 0.01,
        tip: '占外径的比例；截图约 0.8。' }, S.style.namePos)
      + '<div style="margin:8px 0 2px;font-size:12px;color:#4a5262;font-weight:600">中心文字</div>'
      + TK.field({ key: 'style.centerText', label: '中心主文字', type: 'text', ph: '留空则不画' }, S.style.centerText)
      + TK.field({ key: 'style.centerSize', label: '主文字字号', type: 'range', min: 8, max: 40, step: 1 }, S.style.centerSize)
      + TK.field({ key: 'style.leftText', label: '左半小字', type: 'text', ph: '留空则不画' }, S.style.leftText)
      + TK.field({ key: 'style.rightText', label: '右半小字', type: 'text', ph: '留空则不画' }, S.style.rightText)
      + TK.field({ key: 'style.sideSize', label: '小字字号', type: 'range', min: 6, max: 24, step: 1 }, S.style.sideSize))

    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 28, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor))

    + sec('图形大小',
      TK.field({ key: 'style.width', label: '画布宽', type: 'range', min: 360, max: 1200, step: 10 }, S.style.width)
      + TK.field({ key: 'style.height', label: '画布高', type: 'range', min: 360, max: 1200, step: 10 }, S.style.height)
      + TK.field({ key: 'style.scale', label: '整体缩放', type: 'range', min: 0.5, max: 1.5, step: 0.05 }, S.style.scale)
      + TK.field({ key: 'style.offsetX', label: '左右位移', type: 'range', min: -80, max: 80, step: 2 }, S.style.offsetX)
      + TK.field({ key: 'style.offsetY', label: '上下位移', type: 'range', min: -80, max: 80, step: 2 }, S.style.offsetY)
      + '<div class="tk-row" style="margin-top:8px">'
      + '<button class="btn sm" id="ds-preset">参数复原</button>'
      + '<button class="btn sm primary" id="ds-save">参数保存</button></div>'));

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>怎么读</b>：一圈被上下两条缝切成两半，每半是同一份数据的 16 个格。'
      + '每格里有一条<b>浅色底扇</b>（固定铺到外圈，代表满格）和一根<b>红色实心柱</b>（长度 = 数值）。'
      + '柱尖外侧写数值，外圈里侧写名称，两行都沿半径方向、随角度旋转并自动翻正。</p>'
    + '<p><b>两个容易误读的点</b>：① 柱是<b>从内孔起、到数值对应的半径</b>，读长度要看'
      + '「内孔到柱尖」这一段，不是整条半径；② 浅色底扇不是数据，它只是满格参考线，'
      + '所有格子的底扇一样长。</p>'
    + '<p><b>两半是同一份数据</b>：原图把后半圈画成前半圈转 180°，所以图形中心对称、'
      + 'A1 会同时出现在右上与左下。这样排是为了对称好看，不代表有两组数据 —— '
      + '不想重复就把「后半圈再画一遍」关掉。</p>'
    + '<p><b>几何（实测）</b>：外径 281；32 个格（两半各 16）、格距 10.125°、格宽占 0.8；'
      + '上下缝各 18°；内孔约 0.2R；最长柱尖约 0.62R —— 外圈那一大截浅色底是刻意的，'
      + '柱长只占半径的一半多一点。</p>'
    + '<p><b>配色</b>：柱 #D1433F（砖红）/ 底扇 #F8E4E4（浅粉），取样自大色块。</p>'
    + '<p><b>读图提醒</b>：放射图的柱长会被半径放大 —— 同样的数值在外圈看着更长，'
      + '所以这张图只适合比较<b>同一圈内</b>的柱子；跨图比较请直接看数字。</p>'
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
    const nCol = Math.min((rows[0] || []).length, 6);
    const nRow = Math.min(rows.length - 1, 10);
    let h = '<div style="max-height:200px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:24px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 5px;background:#eef1f7;border:1px solid #e6e9f0;'
        + 'color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">' + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cellTd(v, j === 1 && typeof v === 'number')).join('') + '</tr>';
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

  function pal() { return FAN.PALETTES[S.style.palette] || FAN.PALETTES.red; }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = FAN.parse(S.t1);
      if (S.data.empty) throw new Error('表格里没有可用的行（两列：名称 / 数值）');
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus(''); ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.data) return;
    const t0 = Date.now();
    try {
      ui.setPlot(FAN.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const ms = Date.now() - t0;
    const d = S.data;
    const top = d.items.reduce((a, b) => (b.value > a.value ? b : a), d.items[0]);
    const low = d.items.reduce((a, b) => (b.value < a.value ? b : a), d.items[0]);
    ui.setChips('<span class="chip ok">扇格 <b>' + (S.style.mirror ? d.n * 2 : d.n) + '</b></span>'
      + '<span class="chip">类别 <b>' + d.n + '</b></span>'
      + '<span class="chip">最大 <b>' + FAN.fmtVal(top.value) + '</b></span>'
      + '<span class="chip">最小 <b>' + FAN.fmtVal(low.value) + '</b></span>'
      + (d.skipped ? '<span class="chip">跳过 <b>' + d.skipped + '</b> 行</span>' : ''));
    ui.setStatus(d.n + ' 个类别' + (S.style.mirror ? '，前后两半各画一遍（后半是前半转 180°）' : '，只排一圈')
      + '。最大 ' + top.name + '（' + FAN.fmtVal(top.value) + '），最小 ' + low.name
      + '（' + FAN.fmtVal(low.value) + '），相差 ' + FAN.fmtVal(top.value - low.value) + '。'
      + '柱从内孔长到数值对应的半径，外圈浅色底是满格参考。用时 ' + ms + ' ms。');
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
      const d = await (await fetch('/static/tools/fanbar/demo_data.json')).json();
      setT1(d.rows, '示例数据（16 类）');
      view.querySelector('#ds-msg').innerHTML = '示例照截图数据面板抄录：A1~A16 = 29/31/32/32/33/33/34/35/35/35/36/36/38/38/38/39。';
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
    Tools.download(FAN.toCsv(S.data), 'fan_bar_' + Tools.stamp() + '.csv');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#ds-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#ds-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.fan_bar.style', JSON.stringify(S.style));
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
  }

  Tools.dropzone(view.querySelector('#dsd-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);

  ui.bind(S, () => { paint(); });

  ui.onExport(() => 'fan_bar_' + Tools.stamp());

  (async function init() {
    try {
      const saved = localStorage.getItem('kunai.fan_bar.style');
      if (saved) { S.style = Object.assign({}, FAN.DEFAULT_STYLE, JSON.parse(saved)); syncDom(); }
    } catch (e) { /* 忽略 */ }
    await loadDemo();
  })();
};

/* 目录里这张卡的 tool 名是「fanbar」，页面按文件名注册成了 tool_fan_bar，补一条别名免得回落到后端表单 */
Pages.tool_fanbar = Pages.tool_fan_bar;
