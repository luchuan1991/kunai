/* 表格转图（三线表，页面版）
 *
 * 用 canvas 按矢量几何重绘：三线表只有顶线、栏目线、底线，不加竖线。
 * 导出时按倍数重绘到离屏 canvas，3x 即可满足多数期刊 300 dpi 的要求。
 */
'use strict';

Pages.tool_tableimage = function (view, it) {
  const S = {
    grid: null,
    params: {
      width: 760, rowH: 34, fs: 15, lwTop: 2.2, lwMid: 1.1,
      padX: 18, padY: 12, zebra: true, bold: true, scale: 3,
      font: '"Times New Roman","SimSun",serif',
    },
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '标准三线表，调好行高字号直接导出图片',
  });

  const acts = document.getElementById('tk-actions');
  if (acts) acts.innerHTML = '<button class="btn sm" id="ti-png">下载 PNG</button>'
    + '<button class="btn sm" id="ti-csv">下载 CSV</button>';

  ui.pane('数据',
    '<div class="tk-drop" id="ti-file">拖入 CSV / XLSX：第一行为表头</div>'
    + '<div class="tk-sec" id="ti-info"></div>'
    + '<div class="tk-note">表头一行、数据若干行即可；列数多时会等比压缩字号，不会溢出画布。</div>');

  ui.pane('参数',
    TK.field({ key: 'params.width', label: '画布宽度', type: 'number', num: true, min: 400, step: 20 }, S.params.width)
    + TK.field({ key: 'params.rowH', label: '数据行行高', type: 'number', num: true, min: 18, step: 2 }, S.params.rowH)
    + TK.field({ key: 'params.fs', label: '字号', type: 'range', min: 9, max: 24, step: 1 }, S.params.fs)
    + TK.field({ key: 'params.lwTop', label: '顶/底线粗细', type: 'range', min: 0.5, max: 5, step: 0.1 }, S.params.lwTop)
    + TK.field({ key: 'params.lwMid', label: '栏目线粗细', type: 'range', min: 0.3, max: 3, step: 0.1 }, S.params.lwMid)
    + TK.field({ key: 'params.zebra', label: '斑马纹（隔行底色）', type: 'switch' }, S.params.zebra)
    + TK.field({ key: 'params.bold', label: '表头加粗', type: 'switch' }, S.params.bold)
    + TK.field({
      key: 'params.scale', label: '导出倍率', type: 'select',
      options: [{ v: '1', t: '1x（屏幕）' }, { v: '2', t: '2x' }, { v: '3', t: '3x（推荐）' }, { v: '4', t: '4x（印刷）' }],
    }, String(S.params.scale))
    + '<div class="tk-note">投稿用三线表不建议加斑马纹，汇报演示时加上更易读。</div>');

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>三线表规范</b>：顶线、栏目线（表头下）、底线三条，无竖线、无内框线。'
    + '这是绝大多数中文期刊与 SCI 期刊的表格排版要求。</p>'
    + '<p><b>字号换算</b>：900 px 宽配 15 px 字，缩到 8.5 cm 单栏宽度后约为 10 pt，'
    + '正好落在印刷可读区间。</p>'
    + '<p><b>倍率</b>：3x 时 900 px 宽输出 2700 px，按 300 dpi 折算约 22.9 cm，'
    + '双栏图或整页表都够用。</p>'
    + '</div>');

  function layout(ctx) {
    const g = S.grid;
    const ns = TT.nCols(g);
    const p = S.params;
    const avail = Math.max(200, p.width - 40);
    let fs = p.fs;
    let colW = [];

    for (let iter = 0; iter < 4; iter++) {
      ctx.font = (p.bold ? 'bold ' : '') + fs + 'px ' + p.font;
      colW = new Array(ns).fill(0);
      for (const row of g) {
        for (let c = 0; c < ns; c++) {
          const w = ctx.measureText(String(row[c] == null ? '' : row[c])).width;
          if (w > colW[c]) colW[c] = w;
        }
      }
      for (let c = 0; c < ns; c++) colW[c] += p.padX * 2;
      const sum = colW.reduce(function (a, b) { return a + b; }, 0);
      if (sum <= avail) {
        const extra = avail - sum;
        for (let c = 0; c < ns; c++) colW[c] += extra * (colW[c] / sum);
        break;
      }
      const ratio = avail / sum;
      const nf = Math.max(8, Math.floor(fs * ratio));
      if (nf >= fs) break;
      fs = nf;
    }

    const rowH = Math.max(p.rowH, fs * 1.5);
    const headH = Math.max(p.rowH + 6, fs * 1.85);
    const totalH = Math.round(p.padY * 2 + headH + rowH * (g.length - 1));
    return { colW: colW, fs: fs, rowH: rowH, headH: headH, totalH: totalH, ns: ns };
  }

  function paintCanvas(ctx, L, scale) {
    const g = S.grid;
    const p = S.params;
    const x0 = (p.width - L.colW.reduce(function (a, b) { return a + b; }, 0)) / 2;
    const y0 = p.padY;
    const tw = L.colW.reduce(function (a, b) { return a + b; }, 0);

    ctx.clearRect(0, 0, p.width, L.totalH);
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, p.width, L.totalH);

    if (p.zebra) {
      ctx.fillStyle = '#f4f5f8';
      for (let r = 1; r < g.length; r += 2) {
        ctx.fillRect(x0, y0 + L.headH + (r - 1) * L.rowH, tw, L.rowH);
      }
    }

    const xs = [];
    let acc = x0;
    for (let c = 0; c < L.ns; c++) { xs.push(acc); acc += L.colW[c]; }

    ctx.textBaseline = 'middle';
    ctx.fillStyle = '#111';
    ctx.font = (p.bold ? 'bold ' : '') + L.fs + 'px ' + p.font;
    for (let c = 0; c < L.ns; c++) {
      ctx.textAlign = c === 0 ? 'left' : 'center';
      const tx = c === 0 ? xs[c] + p.padX : xs[c] + L.colW[c] / 2;
      ctx.fillText(String(g[0][c] == null ? '' : g[0][c]), tx, y0 + L.headH / 2 + 1);
    }

    ctx.font = L.fs + 'px ' + p.font;
    for (let r = 1; r < g.length; r++) {
      const cy = y0 + L.headH + (r - 1) * L.rowH + L.rowH / 2 + 1;
      for (let c = 0; c < L.ns; c++) {
        const v = String(g[r][c] == null ? '' : g[r][c]);
        if (c === 0) { ctx.textAlign = 'left'; ctx.fillText(v, xs[c] + p.padX, cy); }
        else { ctx.textAlign = 'center'; ctx.fillText(v, xs[c] + L.colW[c] / 2, cy); }
      }
    }

    ctx.strokeStyle = '#111';
    const yTop = y0 + p.lwTop / 2;
    const yMid = y0 + L.headH;
    const yBot = y0 + L.headH + L.rowH * (g.length - 1);
    ctx.lineWidth = p.lwTop;
    ctx.beginPath(); ctx.moveTo(x0, yTop); ctx.lineTo(x0 + tw, yTop); ctx.stroke();
    ctx.lineWidth = p.lwMid;
    ctx.beginPath(); ctx.moveTo(x0, yMid); ctx.lineTo(x0 + tw, yMid); ctx.stroke();
    ctx.lineWidth = p.lwTop;
    ctx.beginPath(); ctx.moveTo(x0, yBot); ctx.lineTo(x0 + tw, yBot); ctx.stroke();
  }

  function redraw() {
    if (!S.grid) return;
    ui.setPlot('<div style="height:100%;overflow:auto;display:flex;justify-content:center;'
      + 'align-items:flex-start;padding:8px;background:#f7f8fc;border-radius:8px">'
      + '<canvas id="ti-cv" style="max-width:100%;box-shadow:0 2px 12px rgba(31,38,55,.10);background:#fff"></canvas>'
      + '</div>');
    const cv = view.querySelector('#ti-cv');
    if (!cv) return;
    const ctx = cv.getContext('2d');
    const L = layout(ctx);
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    cv.width = Math.round(S.params.width * dpr);
    cv.height = Math.round(L.totalH * dpr);
    cv.style.width = S.params.width + 'px';
    cv.style.height = L.totalH + 'px';
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    paintCanvas(ctx, L, dpr);
    ui.setChips(
      '<span class="chip">行 <b>' + (S.grid.length - 1) + '</b></span>'
      + '<span class="chip">列 <b>' + TT.nCols(S.grid) + '</b></span>'
      + '<span class="chip">画布 <b>' + S.params.width + '×' + L.totalH + '</b></span>'
      + '<span class="chip">导出 <b>' + S.params.scale + 'x</b></span>'
    );
    ui.setStatus('输出 ' + Math.round(S.params.width * S.params.scale) + ' × '
      + Math.round(L.totalH * S.params.scale) + ' px');
  }

  ui.bind(S, function () { redraw(); });

  view.querySelector('#ti-png').addEventListener('click', function () {
    if (!S.grid) { Tools.toast('先载入表格', true); return; }
    const cv0 = view.querySelector('#ti-cv');
    if (!cv0) return;
    const scale = Math.max(1, Number(S.params.scale) || 3);
    const off = document.createElement('canvas');
    const octx = off.getContext('2d');
    const L = layout(octx);
    off.width = Math.round(S.params.width * scale);
    off.height = Math.round(L.totalH * scale);
    octx.setTransform(scale, 0, 0, scale, 0, 0);
    paintCanvas(octx, L, scale);
    off.toBlob(function (blob) {
      if (!blob) { Tools.toast('导出失败', true); return; }
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'table_' + Tools.stamp() + '_' + scale + 'x.png';
      document.body.appendChild(a);
      a.click();
      setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1500);
      Tools.toast('已导出 ' + off.width + ' × ' + off.height + ' px');
    }, 'image/png');
  });

  view.querySelector('#ti-csv').addEventListener('click', function () {
    if (!S.grid) { Tools.toast('还没有数据', true); return; }
    Tools.download(TT.toCsv(S.grid), 'table_' + Tools.stamp() + '.csv');
  });

  Tools.dropzone(view.querySelector('#ti-file'), '.csv,.tsv,.txt,.xlsx', async function (file) {
    try {
      const rows = await XLSXRead(file);
      S.grid = TT.trimGrid(rows);
      if (!S.grid || S.grid.length < 2) { Tools.toast('至少要有表头 + 一行数据', true); return; }
      redraw();
      view.querySelector('#ti-info').innerHTML = '<b>已载入</b><div class="tk-kv">'
        + file.name + '：' + (S.grid.length - 1) + ' 行 × ' + TT.nCols(S.grid) + ' 列</div>';
      Tools.toast('已载入 ' + file.name);
    } catch (err) {
      Tools.toast('读取失败：' + err.message, true);
    }
  });

  fetch('/static/tools/tabletools/demo_table.csv', { cache: 'no-store' })
    .then(function (r) { return r.text(); })
    .then(function (txt) {
      S.grid = TT.trimGrid(Tools.parseCsv(txt));
      redraw();
    })
    .catch(function () { ui.setStatus('示例没载入，请上传表格'); });
};
