/* 三维散点图·色阶与尺寸 页面（科研作图 → 三维散点图）
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」。
 * 「图形设置」按原卡片六组：图形颜色 / 阴影设置 / 标题设置 / 坐标轴设置 / 图例设置 / 图形大小。
 * 数据：5 列 X / Y / Z / Color / Size，后两列可省（省了就单色、同大小）。
 */
Pages.tool_scat3dc = function (view, it) {
  const S = { t1: null, data: null, style: Object.assign({}, SCAT3DC.DEFAULT_STYLE) };
  const ui = TK.shell(view, {
    title: it.name || '三维散点图',
    sub: 'X/Y/Z 定位置、第 4 列定颜色档、第 5 列定气泡大小；三面墙上带同批点的投影',
  });

  /* ---------------- 页签 1：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-field" style="display:block"><label for="sc-name">文件名</label>'
    + '<input id="sc-name" class="tk-input" readonly placeholder="请输入内容" style="width:100%;margin-top:4px">'
    + '<div class="tk-row" style="gap:6px;margin-top:6px">'
    + '<button class="btn sm primary" id="sc-pick" style="flex:1">选择文件</button>'
    + '<button class="btn sm" id="sc-demo" style="flex:1">示例文件</button></div></div>'
    + '<div class="tk-drop" id="sc-drop">把表拖进来（xlsx / csv / txt）'
    + '<br><span style="font-size:11px;color:#8b94a5">首行是列名。至少 3 列 X / Y / Z；'
    + '再加第 4 列按数值分 5 档上色，第 5 列按数值定气泡大小。</span></div>'
    + '<div class="tk-row" style="gap:6px;margin:8px 0 4px">'
    + '<span class="tk-hint" id="sc-dims" style="margin:0"></span></div>'
    + '<div id="sc-grid"></div>'
    + '<div class="tk-hint" id="sc-msg">X 是水平轴、Y 是纵深轴、Z 是竖轴，一行一个点。</div>'
    + '<div class="tk-row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="sc-run">上传</button>'
    + '<button class="btn sm" id="sc-csv">导出数据表</button></div>');

  /* ---------------- 页签 2：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 0) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  const colorFields = [0, 1, 2, 3, 4].map((i) => TK.field({
    key: 'style.colors.' + i, label: '第 ' + (i + 1) + ' 档',
    type: 'color',
  }, (S.style.colors || [])[i])).join('');

  ui.pane('图形设置',
    sec('图形颜色',
      '<div class="tk-hint" style="margin:2px 0 8px">颜色列按等宽切成 5 档，'
      + '第 1 档最低、第 5 档最高。默认五色取自原卡片图例色块实测像素。</div>'
      + colorFields
      + TK.field({ key: 'style.bubbleStroke', label: '气泡描边', type: 'color',
        tip: '原卡片每颗气泡都有 1px 浅灰描边，重叠时看得出前后。' }, S.style.bubbleStroke)
      + TK.field({ key: 'style.bubbleStrokeW', label: '描边粗细', type: 'range', min: 0, max: 3, step: 0.1 }, S.style.bubbleStrokeW)
      + TK.field({ key: 'style.dotAlpha', label: '气泡透明度', type: 'range', min: 0.2, max: 1, step: 0.05,
        tip: '原卡片是不透明（1）。调到 0.6 左右能看出被压在后面的点。' }, S.style.dotAlpha)
      + TK.field({ key: 'style.sortMode', label: '遮挡顺序', type: 'select',
        options: [
          { v: 'row', t: '按数据行序（原卡片）' },
          { v: 'depth', t: '按远近（近的压上面）' },
        ] }, S.style.sortMode)
      + '<div class="tk-row" style="margin-top:6px"><button class="btn sm" id="sc-recolor">恢复默认配色</button></div>')
    + sec('阴影设置',
      '<div class="tk-hint" style="margin:2px 0 8px">同一批点压到三个坐标面上，'
      + '原卡片地板红、左墙绿、右墙蓝，一眼看清三个方向各自怎么分布。</div>'
      + TK.field({ key: 'style.shadowOn', label: '显示投影', type: 'switch' }, S.style.shadowOn)
      + TK.field({ key: 'style.shadowFloor', label: '地板投影（Z 压到 0）', type: 'switch' }, S.style.shadowFloor)
      + TK.field({ key: 'style.shadowFloorColor', label: '地板投影颜色', type: 'color' }, S.style.shadowFloorColor)
      + TK.field({ key: 'style.shadowWallV', label: '左墙投影（Y 压到 0）', type: 'switch' }, S.style.shadowWallV)
      + TK.field({ key: 'style.shadowWallVColor', label: '左墙投影颜色', type: 'color' }, S.style.shadowWallVColor)
      + TK.field({ key: 'style.shadowWallU', label: '右墙投影（X 压到 0）', type: 'switch' }, S.style.shadowWallU)
      + TK.field({ key: 'style.shadowWallUColor', label: '右墙投影颜色', type: 'color' }, S.style.shadowWallUColor)
      + TK.field({ key: 'style.shadowR', label: '投影点大小', type: 'range', min: 0.6, max: 6, step: 0.1 }, S.style.shadowR))
    + sec('标题设置',
      TK.field({ key: 'style.titleOn', label: '显示标题', type: 'switch',
        tip: '原卡片标题在页面顶部，图上没有标题，所以默认关闭。' }, S.style.titleOn)
      + TK.field({ key: 'style.title', label: '标题文字', type: 'text', ph: '留空则不显示' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 30, step: 0.5 }, S.style.titleSize)
      + TK.field({ key: 'style.titleColor', label: '标题颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleBold', label: '标题加粗', type: 'switch' }, S.style.titleBold))
    + sec('坐标轴设置',
      TK.field({ key: 'style.xTitle', label: 'X 轴标题', type: 'text', ph: '留空则不显示' }, S.style.xTitle)
      + TK.field({ key: 'style.yTitle', label: 'Y 轴标题', type: 'text', ph: '留空则不显示' }, S.style.yTitle)
      + TK.field({ key: 'style.zTitle', label: 'Z 轴标题', type: 'text', ph: '留空则不显示' }, S.style.zTitle)
      + TK.field({ key: 'style.axisTitleSize', label: '轴标题字号', type: 'range', min: 8, max: 22, step: 0.5 }, S.style.axisTitleSize)
      + TK.field({ key: 'style.baseSize', label: '刻度字号', type: 'range', min: 7, max: 18, step: 0.5 }, S.style.baseSize)
      + TK.field({ key: 'style.tickColor', label: '数字颜色', type: 'color' }, S.style.tickColor)
      + TK.field({ key: 'style.axisColor', label: '轴线颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.axisW', label: '轴线粗细', type: 'range', min: 0.4, max: 4, step: 0.1 }, S.style.axisW)
      + TK.field({ key: 'style.tickOn', label: '刻度短线', type: 'switch' }, S.style.tickOn)
      + TK.field({ key: 'style.tickLen', label: '刻度长度', type: 'range', min: 0, max: 14, step: 0.5 }, S.style.tickLen)
      + '<div class="tk-hint" style="margin:8px 0 6px">三根轴默认按数据取整齐档'
      + '（如 46~230 → 0~250 步长 50）；每轴三项留空即全自动。</div>'
      + TK.field({ key: 'style.xMin', label: 'X 最小值', type: 'number', num: true, ph: '自动' }, S.style.xMin)
      + TK.field({ key: 'style.xMax', label: 'X 最大值', type: 'number', num: true, ph: '自动' }, S.style.xMax)
      + TK.field({ key: 'style.xStep', label: 'X 刻度间隔', type: 'number', num: true, ph: '自动' }, S.style.xStep)
      + TK.field({ key: 'style.yMin', label: 'Y 最小值', type: 'number', num: true, ph: '自动' }, S.style.yMin)
      + TK.field({ key: 'style.yMax', label: 'Y 最大值', type: 'number', num: true, ph: '自动' }, S.style.yMax)
      + TK.field({ key: 'style.yStep', label: 'Y 刻度间隔', type: 'number', num: true, ph: '自动' }, S.style.yStep)
      + TK.field({ key: 'style.zMin', label: 'Z 最小值', type: 'number', num: true, ph: '自动' }, S.style.zMin)
      + TK.field({ key: 'style.zMax', label: 'Z 最大值', type: 'number', num: true, ph: '自动' }, S.style.zMax)
      + TK.field({ key: 'style.zStep', label: 'Z 刻度间隔', type: 'number', num: true, ph: '自动' }, S.style.zStep)
      + TK.field({ key: 'style.gridOn', label: '显示网格', type: 'switch' }, S.style.gridOn)
      + TK.field({ key: 'style.gridColor', label: '网格颜色', type: 'color' }, S.style.gridColor)
      + TK.field({ key: 'style.gridAlpha', label: '网格透明度', type: 'range', min: 0.05, max: 1, step: 0.05 }, S.style.gridAlpha)
      + TK.field({ key: 'style.gridW', label: '网格粗细', type: 'range', min: 0.3, max: 3, step: 0.1 }, S.style.gridW))
    + sec('图例设置',
      TK.field({ key: 'style.legendOn', label: '显示图例', type: 'switch' }, S.style.legendOn)
      + TK.field({ key: 'style.legendPos', label: '图例位置', type: 'select',
        options: [{ v: 'br', t: '右下（原卡片）' }, { v: 'mr', t: '右侧居中' }, { v: 'tr', t: '右上' }] }, S.style.legendPos)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 6, max: 16, step: 0.5 }, S.style.legendSize)
      + TK.field({ key: 'style.legendDec', label: '区间小数位', type: 'range', min: 0, max: 6, step: 1,
        tip: '原卡片写 5 位：8.00000 - 11.36000。' }, S.style.legendDec))
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 360 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 360 }, S.style.height)
      + TK.field({ key: 'style.sizeByRange', label: '尺寸按范围归一', type: 'switch',
        tip: '开：第 5 列的最小值→半径下限、最大值→半径上限（原卡片 3~8 → 3.8~11.5px）。'
          + '关：半径 = 尺寸系数 × 原值，适合列本身就是像素半径的情况。' }, S.style.sizeByRange)
      + TK.field({ key: 'style.sizeMin', label: '半径下限', type: 'range', min: 1, max: 20, step: 0.1 }, S.style.sizeMin)
      + TK.field({ key: 'style.sizeMax', label: '半径上限', type: 'range', min: 2, max: 30, step: 0.1 }, S.style.sizeMax)
      + TK.field({ key: 'style.sizeK', label: '尺寸系数', type: 'range', min: 0.2, max: 4, step: 0.05,
        tip: '只在「尺寸按范围归一」关闭时生效。' }, S.style.sizeK))
    + '<div class="tk-row" style="margin-top:12px">'
    + '<button class="btn sm" id="sc-preset">参数复原</button>'
    + '<button class="btn sm primary" id="sc-save">参数保存</button></div>');

  /* ---------------- 页签 3：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：一行一个点，X/Y/Z 三列决定它在盒子里的位置。'
      + '再给第 4 列，就按这一列的数值把点分成 5 档上色（右下角图例是每档的数值区间）；'
      + '再给第 5 列，就按这一列定气泡大小。两个维度叠在三维位置上，'
      + '一张图能同时读「在哪、多大、属于哪一档」。</p>'
    + '<p><b>三面墙上的小点是什么</b>：那不是另一批数据，是同一批点在三个坐标面上的投影。'
      + '地板（红）是压掉 Z 之后的 X-Y 分布，左墙（绿）是压掉 Y 之后的 X-Z 分布，'
      + '右墙（蓝）是压掉 X 之后的 Y-Z 分布。散点在空间里挤成一团时，'
      + '看投影比看三维更清楚某个方向上到底聚在哪。原卡片三个投影都在，'
      + '这里是三个独立开关，关掉任意两个就退化成普通三维散点图。</p>'
    + '<p><b>为什么气泡是半透明的？</b>：原卡片其实是不透明的（透明度 1），'
      + '靠 1px 浅灰描边区分前后重叠。想要更直观地看出重叠密度，'
      + '把透明度拉到 0.6 左右，被压在后面的点会透出来。</p>'
    + '<p><b>遮挡顺序</b>：默认「按数据行序」，和原卡片一致——后面的行盖住前面的行。'
      + '换成「按远近」才是物理正确的画法（近的盖住远的）。两者只有个别点在重叠处不同，'
      + '但如果你要严格的三维遮挡关系，选「按远近」。</p>'
    + '<p><b>视角是固定的</b>：原卡片用透视投影（近大远小），不能转动。这里的相机参数'
      + '是从原图可见棱的像素坐标反解出来的，所以盒子的倾角、三面墙的宽窄、'
      + '刻度在屏幕上的间距都跟原卡片对得上。画布改尺寸时整体等比缩放，不会把盒子拉变形。</p>'
    + '<p><b>Z 轴数字带千分位</b>：原卡片写「6,000」而不是「6000」，照抄了。'
      + 'X / Y 轴不分组，因为量级小、分组反而碍眼。</p>'
    + '<p><b>轴范围对不上的话</b>：默认按数据取整齐档，并且「下界离 0 不远就从 0 起」——'
      + '本例 Z 数据是 1613~5140，画成 0~6000，和原卡片一致。要贴紧数据就在坐标轴设置里'
      + '手填最小值。</p>'
    + '<p><b>适用边界</b>：几百到几千个点最好用。上万点会糊成一片（改用六边形分箱或密度图）；'
      + '颜色分类超过 5 档图例就读不动了，多了请改用连续色阶的卡。'
      + '气泡大小适合表达「量」，不适合表达「显著性」。</p>'
    + '</div>');

  /* ---------------- 表格预览 ---------------- */
  const letter = (i) => {
    let s = ''; i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  };
  const cell = (txt, head, num2) => '<td title="' + TK.esc(txt) + '" style="padding:2px 6px;'
    + 'border:1px solid #e6e9f0;white-space:nowrap;max-width:120px;overflow:hidden;text-overflow:ellipsis;'
    + (head ? 'background:#f5f7fb;font-weight:600;color:#3a4252;' : 'color:#4a5262;')
    + (num2 ? 'text-align:right;' : '') + '">' + TK.esc(txt) + '</td>';

  function gridOf(rows) {
    if (!rows || !rows.length) return '<div class="tk-hint" style="padding:10px">还没有数据。</div>';
    const head = rows[0];
    const nCol = Math.min(head.length, 6);
    const nRow = Math.min(rows.length - 1, 12);
    let h = '<div style="max-height:230px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
      + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
      + '<thead><tr><th style="width:26px;background:#eef1f7;border:1px solid #e6e9f0"></th>'
      + Array.from({ length: nCol }, (__, i) => '<th style="padding:2px 6px;background:#eef1f7;'
        + 'border:1px solid #e6e9f0;font-weight:600;color:#8b94a5">' + letter(i) + '</th>').join('') + '</tr>'
      + '<tr><th style="background:#eef1f7;border:1px solid #e6e9f0;color:#8b94a5">1</th>'
      + head.slice(0, nCol).map((x) => cell(x, true)).join('') + '</tr></thead><tbody>';
    for (let i = 1; i <= nRow; i++) {
      h += '<tr><th style="background:#f5f7fb;border:1px solid #e6e9f0;color:#8b94a5;font-weight:400">'
        + (i + 1) + '</th>'
        + rows[i].slice(0, nCol).map((v, j) => cell(v, false, typeof v === 'number')).join('') + '</tr>';
    }
    return h + '</tbody></table></div><div class="tk-hint" style="margin-top:4px">'
      + '预览前 ' + nRow + ' 行 × ' + nCol + ' 列。</div>';
  }
  function renderGrid() {
    const el = view.querySelector('#sc-grid');
    const dims = view.querySelector('#sc-dims');
    if (!el) return;
    if (dims) dims.textContent = S.t1 ? (S.t1.length - 1) + ' 行 × ' + Math.max(0, S.t1[0].length) + ' 列' : '未载入';
    el.innerHTML = gridOf(S.t1);
  }

  /* ---------------- 计算与出图 ---------------- */
  function run() {
    if (!S.t1) { Tools.toast('先载入数据，或点「示例文件」', true); return; }
    try {
      S.data = SCAT3DC.parseRows(S.t1);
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
    try {
      ui.setPlot(SCAT3DC.render(S.data, S.style));
    } catch (err) {
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      return;
    }
    const d = S.data;
    const r = SCAT3DC.ranges(d, S.style);
    const chips = ['<span class="chip ok">点 <b>' + d.n + '</b></span>'];
    if (d.skipped) chips.push('<span class="chip">跳过 ' + d.skipped + ' 行</span>');
    chips.push(d.hasColor ? '<span class="chip">颜色 5 档</span>' : '<span class="chip">单色</span>');
    if (d.hasSize) chips.push('<span class="chip">气泡 ' + SCAT3DC.fmt(d.sMin)
      + '~' + SCAT3DC.fmt(d.sMax) + '</span>');
    ui.setChips(chips.join(''));
    const cx = (s) => SCAT3DC.fmt(s);
    ui.setStatus(d.n + ' 个点' + (d.skipped ? '（跳过 ' + d.skipped + ' 行）' : '')
      + '；X ' + cx(r.x.min) + '–' + cx(r.x.max) + '（步长 ' + cx(r.x.step) + '）'
      + '，Y ' + cx(r.y.min) + '–' + cx(r.y.max) + '，Z ' + cx(r.z.min) + '–' + cx(r.z.max)
      + (d.hasColor ? '；颜色列 ' + cx(d.cMin) + '–' + cx(d.cMax) + ' 分 5 档' : '')
      + (d.hasSize ? '；尺寸列 ' + cx(d.sMin) + '–' + cx(d.sMax) : '') + '。');
  }

  /* ---------------- 数据入口 ---------------- */
  function setT1(rows, label) {
    S.t1 = rows;
    const nameEl = view.querySelector('#sc-name');
    if (nameEl) nameEl.value = label;
    view.querySelector('#sc-msg').innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：'
      + (rows.length - 1) + ' 行 × ' + Math.max(0, rows[0].length) + ' 列。';
    renderGrid();
  }

  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/scat3dc/demo_data.json')).json();
      setT1(d.rows, '示例数据（406 点 × 5 列）');
      view.querySelector('#sc-msg').innerHTML = '示例数据：406 个点，X 46~230、Y 9~46.6、Z 1613~5140，'
        + '颜色列 8~24.8、尺寸列 3~8。换自己的数据点「选择文件」或直接拖进来。';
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
  view.querySelector('#sc-pick').addEventListener('click', () => view.querySelector('#sc-drop').click());
  view.querySelector('#sc-demo').addEventListener('click', loadDemo);
  view.querySelector('#sc-run').addEventListener('click', run);
  view.querySelector('#sc-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    Tools.download(SCAT3DC.toCsv(S.data, S.style), 'scat3dc_' + Tools.stamp() + '.csv');
  });
  view.querySelector('#sc-recolor').addEventListener('click', () => {
    S.style.colors = SCAT3DC.PALETTE.slice();
    syncDom();
    if (S.data) paint();
    Tools.toast('配色已恢复');
  });
  const PRESET = JSON.parse(JSON.stringify(S.style));
  view.querySelector('#sc-preset').addEventListener('click', () => {
    S.style = JSON.parse(JSON.stringify(PRESET));
    syncDom();
    if (S.data) paint();
    Tools.toast('已复原默认参数');
  });
  view.querySelector('#sc-save').addEventListener('click', () => {
    try {
      localStorage.setItem('kunai.scat3dc.style', JSON.stringify(S.style));
      Tools.toast('参数已保存（下次打开自动套用）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  });
  function syncDom() {
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null && v !== '') el.value = v;
      else if (v == null) el.value = '';
    });
    view.querySelectorAll('[data-for]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.for);
      el.textContent = v == null ? '' : v;
    });
  }

  Tools.dropzone(view.querySelector('#sc-drop'), '.xlsx,.xls,.csv,.tsv,.txt', ingest);
  ui.bind(S, () => paint());
  ui.onExport(() => 'scat3dc_' + Tools.stamp());

  (async function init() {
    renderGrid();
    try {
      const saved = JSON.parse(localStorage.getItem('kunai.scat3dc.style') || 'null');
      if (saved && typeof saved === 'object') {
        S.style = Object.assign(S.style, saved);
        syncDom();
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
