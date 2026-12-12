/* 多组热图（批量矩阵多组热图）：一表多面板，共享行、各自列
 *
 * 与「多分组聚类热图」的分工：
 *   - 多分组聚类热图：一张大矩阵，列靠分组色条并成一块，行聚类。
 *   - 本图：表头是**两级**的——第一行是数据集/器官（Brain、Heart…），第二行是条件（WD 3m、Rev 1m…）。
 *     按第一行切成多个并排的小热图，每个热图内按第二行排列列，条件色条逐列着色。
 *     用途是「同一条通路在七个器官里怎么变」，所以要并排、要能横着扫，而不是堆成一张大图。
 *
 * 输入：首行数据集 ID，次行样本/条件 ID，首列物质 ID，中间数值（FPKM / 标准化 / logFC，NA 视为 0）。
 * 输出：纯 SVG，可导出 PNG / PDF / SVG / TIFF。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    /* 尺寸 */
    cellW: 15,
    cellH: 14,
    gap: 20,                 // 面板之间的横向间距
    pad: 10,
    /* 文字 */
    font: 'Arial',
    showPanelTitle: true,
    panelTitleSize: 12,
    panelTitleColor: '#111111',
    panelTitleGap: 6,
    showColLabel: true,
    colLabelSize: 7,
    colLabelColor: '#111111',
    showRowName: true,
    rowNameSize: 7.5,
    rowNameColor: '#111111',
    rowNameRainbow: false,   // 原平台行名是彩色的（很可能对应基因分类，但输入表里没有这一列）
    /* 色条 */
    showAnno: true,
    annoH: 6,
    annoColors: ['#FABA39', '#F18916', '#E9521A', '#68B65F', '#0A8637',
      '#7B68A6', '#2E86C1', '#C0392B'],
    /* 网格 */
    showBorder: true,
    borderColor: '#B8BCC4',
    borderWidth: 0.6,
    showValue: false,
    valueSize: 5,
    valueColor: '#333333',
    decimals: 2,
    splitLine: true,         // 条件变化处（WD → Rev）画竖虚线，文献里靠它分区
    splitColor: '#777777',
    /* 色标 */
    low: '#2F55A4',
    mid: '#FFFFFF',
    high: '#E4572E',
    zMax: null,
    zMin: null,
    showLegend: true,
    legendTitle: 'log(FC)',
    legendSize: 7,
    legendW: 9,
    legendH: 78,
    /* 总标题 */
    title: '',
    titleSize: 15,
    titleColor: '#1c2230',
    background: '#FFFFFF',
  };

  /* ------------------------------ 小工具 ------------------------------ */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", "PingFang SC", sans-serif'; }
  function r2(v) { return Math.round(v * 100) / 100; }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) w += /[\u4e00-\u9fa5\uff00-\uffef]/.test(ch) ? 1 : 0.55;
    return w * size;
  }
  function hex2rgb(h) {
    const m = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(String(h).trim());
    return m ? [parseInt(m[1], 16), parseInt(m[2], 16), parseInt(m[3], 16)] : [0, 0, 0];
  }
  function rgb2hex(rgb) {
    return '#' + rgb.map((v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, '0')).join('');
  }
  function rampColor(low, mid, high, t) {
    const a = hex2rgb(low), b = hex2rgb(mid), c = hex2rgb(high);
    const x = Math.max(0, Math.min(1, t));
    const seg = x <= 0.5 ? [a, b, x / 0.5] : [b, c, (x - 0.5) / 0.5];
    return rgb2hex([0, 1, 2].map((i) => seg[0][i] + (seg[1][i] - seg[0][i]) * seg[2]));
  }
  function lum(hex) {
    const [r, g, b] = hex2rgb(hex);
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  }
  function num(v) {
    const s = String(v == null ? '' : v).trim().replace(/,/g, '');
    if (s === '' || /^(na|nan|null|#n\/a|-)$/i.test(s)) return 0;   // NA 一律当 0
    const x = Number(s);
    return isFinite(x) ? x : 0;
  }
  function isText(v) {
    const s = String(v == null ? '' : v).trim();
    return s !== '' && !/^[-+]?\d*\.?\d+(e[-+]?\d+)?$/i.test(s) && !/^(na|nan)$/i.test(s);
  }
  /* 条件族：取第一个词（WD / Rev / Ctrl / KO…）。分界线只画在族变化处。 */
  function famOf(sub) {
    const m = /^[A-Za-z\u4e00-\u9fa5]+/.exec(String(sub || '').trim());
    return m ? m[0] : String(sub || '');
  }

  /* ------------------------------ 解析 ------------------------------ */
  /* 表头可能是两级（第一行数据集、第二行条件），也可能只有一级。
   * 判断依据：第二行是否「文字」——数值矩阵的第二行一定全是数字。 */
  function parse(rows) {
    if (!rows || rows.length < 3) throw new Error('至少要有两行表头和一行数据');
    const twoLevel = isText(rows[1][1]);
    const headTop = twoLevel ? rows[0] : null;
    const headSub = twoLevel ? rows[1] : rows[0];
    const start = twoLevel ? 2 : 1;

    const nCol = Math.max.apply(null, rows.map((r) => (r || []).length));
    const cols = [];
    for (let c = 1; c < nCol; c++) {
      const sub = String(headSub[c] == null ? '' : headSub[c]).trim();
      if (!sub) continue;
      cols.push({
        idx: c,
        sub,
        top: headTop ? String(headTop[c] == null ? '' : headTop[c]).trim() : '',
      });
    }
    if (!cols.length) throw new Error('表头里没有读到样本列');

    const genes = [];
    const mat = [];
    const seen = new Set();
    rows.slice(start).forEach((r) => {
      const nm = String(r[0] == null ? '' : r[0]).trim();
      if (!nm) return;
      if (seen.has(nm)) throw new Error('物质 ID 重复：' + nm);
      seen.add(nm);
      genes.push(nm);
      mat.push(cols.map((c) => num(r[c.idx])));
    });
    if (!genes.length) throw new Error('没有读到物质行');

    /* 按第一行表头切面板（连续同值即一块） */
    const panels = [];
    if (twoLevel) {
      cols.forEach((c, i) => {
        const last = panels[panels.length - 1];
        if (last && last.name === c.top) last.cols.push(i);
        else panels.push({ name: c.top || '数据' + (panels.length + 1), cols: [i] });
      });
    } else {
      panels.push({ name: '', cols: cols.map((_, i) => i) });
    }
    /* 每个面板内的条件块（画色条、分界线用） */
    panels.forEach((p) => {
      p.blocks = [];
      p.cols.forEach((ci) => {
        const sub = cols[ci].sub;
        const last = p.blocks[p.blocks.length - 1];
        if (last && last.sub === sub) last.n += 1;
        else p.blocks.push({ sub, n: 1 });
      });
    });

    const subNames = [];
    cols.forEach((c) => { if (subNames.indexOf(c.sub) < 0) subNames.push(c.sub); });

    let absMax = 0;
    mat.forEach((row) => row.forEach((v) => { if (Math.abs(v) > absMax) absMax = Math.abs(v); }));
    return {
      genes, mat, cols, panels, subNames,
      nRow: genes.length, nCol: cols.length,
      absMax: absMax || 1,
      twoLevel,
    };
  }

  /* 自动色标：max|v|，极值远超主体（>1.8 倍 90 分位）时按 90 分位截断 */
  function autoZMax(data) {
    const abs = [];
    data.mat.forEach((row) => row.forEach((v) => { const a = Math.abs(v); if (a > 0) abs.push(a); }));
    if (!abs.length) return 1;
    abs.sort((a, b) => a - b);
    const top = abs[abs.length - 1];
    const p90 = abs[Math.floor(0.9 * (abs.length - 1))];
    if (top > p90 * 1.8 && p90 > 0) return Math.ceil(p90 * 20) / 20;
    return top;
  }

  /* ------------------------------ 出图 ------------------------------ */
  function fmt(v, style) {
    const d = Math.max(0, Math.min(6, Number(style.decimals) || 0));
    const s = v.toFixed(d);
    return /^-0(\.0+)?$/.test(s) ? s.slice(1) : s;
  }

  function render(data, styleIn) {
    const style = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    if (!data || !data.nRow) {
      return '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="60"><text x="10" y="30" font-size="12">无数据</text></svg>';
    }
    const font = style.font;
    const pad = Math.max(2, Number(style.pad) || 10);
    const cellW = Math.max(4, Number(style.cellW) || 15);
    const cellH = Math.max(4, Number(style.cellH) || 14);
    const gap = Math.max(0, Number(style.gap) || 0);

    /* ---- 纵向分带：总标题 / 面板标题 / 列标签 / 条件色条 / 热图 ---- */
    const titleH = style.title ? style.titleSize + 14 : 0;
    const panelTitleH = style.showPanelTitle ? style.panelTitleSize + style.panelTitleGap + 4 : 0;
    const maxColLab = style.showColLabel
      ? Math.max.apply(null, data.cols.map((c) => textW(c.sub, style.colLabelSize))) : 0;
    const labelH = style.showColLabel ? maxColLab + 5 : 0;
    const annoH = style.showAnno ? Math.max(3, Number(style.annoH) || 6) : 0;
    const gridTop = pad + titleH + panelTitleH + labelH + annoH;
    const gridH = data.nRow * cellH;

    /* ---- 横向：面板 / 行名 / 色标 ---- */
    const panelWs = data.panels.map((p) => p.cols.length * cellW);
    const rowNameW = style.showRowName
      ? Math.max.apply(null, data.genes.map((g) => textW(g, style.rowNameSize))) + 6 : 0;
    const legendW = style.showLegend ? Math.max(36, style.legendW + 30) : 0;
    const contentW = panelWs.reduce((a, b) => a + b, 0) + gap * (data.panels.length - 1) + rowNameW + legendW;
    const W = Math.max(120, Math.ceil(contentW + pad * 2));
    const H = Math.max(80, Math.ceil(gridTop + gridH + pad + 4));

    /* ---- 色标范围 ---- */
    const blank = (x) => x == null || x === '' || x === 'null';
    let zMax = blank(style.zMax) ? autoZMax(data) : Number(style.zMax);
    let zMin = blank(style.zMin) ? -zMax : Number(style.zMin);
    if (!isFinite(zMax) || zMax <= 0) zMax = data.absMax;
    if (!isFinite(zMin) || zMin >= zMax) zMin = -zMax;
    const tOf = (v) => (v - zMin) / (zMax - zMin);

    /* 条件色板：按全局出现顺序取色，七个组织里同一个条件一定同色 */
    const subColor = {};
    data.subNames.forEach((s, i) => {
      subColor[s] = style.annoColors[i % style.annoColors.length];
    });
    const rainbow = ['#2F55A4', '#2E8B57', '#7B3FA0', '#B03060', '#2E86C1', '#B8860B', '#1F7A8C',
      '#C0392B', '#5D6D9A', '#3C6E71'];

    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(style.background) + '"/>');
    if (style.title) {
      p.push('<text x="' + r2(W / 2) + '" y="' + r2(pad + style.titleSize) + '" font-family="' + esc(family(font))
        + '" font-size="' + style.titleSize + '" font-weight="600" fill="' + esc(style.titleColor)
        + '" text-anchor="middle">' + esc(style.title) + '</text>');
    }

    let x0 = pad;
    data.panels.forEach((panel, pi) => {
      const pw = panelWs[pi];
      /* 面板标题：居中于本面板 */
      if (style.showPanelTitle && panel.name) {
        p.push('<text x="' + r2(x0 + pw / 2) + '" y="' + r2(pad + titleH + style.panelTitleSize)
          + '" font-family="' + esc(family(font)) + '" font-size="' + style.panelTitleSize
          + '" font-weight="700" fill="' + esc(style.panelTitleColor) + '" text-anchor="middle">'
          + esc(panel.name) + '</text>');
      }

      /* 列标签：竖排，从下往上读（rotate −90，起点贴色条上沿） */
      if (style.showColLabel) {
        const baseY = gridTop - annoH - 4;
        panel.cols.forEach((ci, k) => {
          const cx = x0 + k * cellW + cellW / 2;
          p.push('<text x="' + r2(cx) + '" y="' + r2(baseY) + '" font-family="' + esc(family(font))
            + '" font-size="' + style.colLabelSize + '" fill="' + esc(style.colLabelColor)
            + '" text-anchor="start" transform="rotate(-90 ' + r2(cx) + ' ' + r2(baseY) + ')">'
            + esc(data.cols[ci].sub) + '</text>');
        });
      }

      /* 条件色条：连续同条件合并成一块 */
      if (style.showAnno) {
        const y = gridTop - annoH;
        let k = 0;
        while (k < panel.cols.length) {
          const sub = data.cols[panel.cols[k]].sub;
          let k2 = k;
          while (k2 + 1 < panel.cols.length && data.cols[panel.cols[k2 + 1]].sub === sub) k2 += 1;
          p.push('<rect x="' + r2(x0 + k * cellW) + '" y="' + r2(y) + '" width="' + r2((k2 - k + 1) * cellW)
            + '" height="' + r2(annoH) + '" fill="' + esc(subColor[sub] || '#CCCCCC') + '"><title>'
            + esc(sub) + '</title></rect>');
          k = k2 + 1;
        }
      }

      /* 热图 */
      data.genes.forEach((g, ri) => {
        panel.cols.forEach((ci, k) => {
          const v = data.mat[ri][ci];
          const x = x0 + k * cellW;
          const y = gridTop + ri * cellH;
          const fill = rampColor(style.low, style.mid, style.high, tOf(v));
          const stroke = style.showBorder
            ? ' stroke="' + esc(style.borderColor) + '" stroke-width="' + style.borderWidth + '"' : '';
          p.push('<rect x="' + r2(x) + '" y="' + r2(y) + '" width="' + r2(cellW) + '" height="' + r2(cellH)
            + '" fill="' + esc(fill) + '"' + stroke + '><title>' + esc(g + ' · ' + panel.name + ' · '
              + data.cols[ci].sub + '：' + (Math.abs(v) < 1e-12 ? '0' : v.toPrecision(4))) + '</title></rect>');
        });
      });

      /* 格内数值（默认关：格子 15px 放不下两位小数） */
      if (style.showValue) {
        data.genes.forEach((g, ri) => {
          panel.cols.forEach((ci, k) => {
            const v = data.mat[ri][ci];
            const txt = fmt(v, style);
            let size = style.valueSize;
            const tw = textW(txt, size);
            if (tw > cellW - 2) size = Math.max(2.5, size * (cellW - 2) / tw);
            const fill = rampColor(style.low, style.mid, style.high, tOf(v));
            const col = lum(fill) < 0.45 ? '#FFFFFF' : style.valueColor;
            p.push('<text x="' + r2(x0 + k * cellW + cellW / 2) + '" y="' + r2(gridTop + ri * cellH + cellH / 2)
              + '" font-family="' + esc(family(font)) + '" font-size="' + r2(size) + '" fill="' + esc(col)
              + '" text-anchor="middle" dominant-baseline="middle">' + esc(txt) + '</text>');
          });
        });
      }

      /* 分界线：只在「条件族」变化处画（WD → Rev）。逐列画会变成一堆虚线，
       * 既不美观也失去分区意义——文献里这条线的作用就是隔开干预与回退。 */
      if (style.splitLine) {
        let acc = 0;
        panel.blocks.forEach((b, bi) => {
          acc += b.n;
          const next = panel.blocks[bi + 1];
          if (!next) return;
          if (famOf(b.sub) === famOf(next.sub)) return;
          const x = x0 + acc * cellW;
          p.push('<line x1="' + r2(x) + '" y1="' + r2(gridTop - annoH) + '" x2="' + r2(x)
            + '" y2="' + r2(gridTop + gridH) + '" stroke="' + esc(style.splitColor)
            + '" stroke-width="1" stroke-dasharray="3 2"/>');
        });
      }

      x0 += pw + gap;
    });

    /* 行名：只画在最右面板右侧（每块都画会挤掉横向空间） */
    if (style.showRowName) {
      const nx = x0 - gap + 4;
      data.genes.forEach((g, ri) => {
        p.push('<text x="' + r2(nx) + '" y="' + r2(gridTop + ri * cellH + cellH / 2)
          + '" font-family="' + esc(family(font)) + '" font-size="' + style.rowNameSize
          + '" fill="' + esc(style.rowNameRainbow ? rainbow[ri % rainbow.length] : style.rowNameColor)
          + '" dominant-baseline="middle">' + esc(g) + '</text>');
      });
    }

    /* 垂直色标：放在最后一块右侧、行名右边，红在上蓝在下（与 R pheatmap 一致） */
    if (style.showLegend) {
      const lx = x0 - gap + rowNameW + 12;
      const lh = Math.min(Number(style.legendH) || 78, Math.max(40, gridH * 0.45));
      const ly = gridTop;
      const lw = Math.max(6, Number(style.legendW) || 9);
      if (style.legendTitle) {
        p.push('<text x="' + r2(lx + lw / 2) + '" y="' + r2(ly - 6) + '" font-family="' + esc(family(font))
          + '" font-size="' + (style.legendSize + 0.5) + '" fill="#333333" text-anchor="middle">'
          + esc(style.legendTitle) + '</text>');
      }
      const stops = 40;
      for (let i = 0; i < stops; i++) {
        const t0 = i / stops, t1 = (i + 1) / stops;
        /* 竖向：上端 t=1（high），下端 t=0（low） */
        const yTop = ly + lh * (1 - t1);
        const hh = lh * (t1 - t0);
        p.push('<rect x="' + r2(lx) + '" y="' + r2(yTop) + '" width="' + r2(lw) + '" height="' + r2(hh + 0.4)
          + '" fill="' + rampColor(style.low, style.mid, style.high, (t0 + t1) / 2) + '"/>');
      }
      p.push('<rect x="' + r2(lx) + '" y="' + r2(ly) + '" width="' + r2(lw) + '" height="' + r2(lh)
        + '" fill="none" stroke="#888888" stroke-width="0.5"/>');
      [[1, zMax], [0.5, (zMax + zMin) / 2], [0, zMin]].forEach((t) => {
        p.push('<text x="' + r2(lx + lw + 3) + '" y="' + r2(ly + lh * (1 - t[0]) + style.legendSize * 0.36)
          + '" font-family="' + esc(family(font)) + '" font-size="' + style.legendSize
          + '" fill="#333333">' + esc(fmt(t[1], { decimals: 1, numType: 'decimal' })) + '</text>');
      });
    }

    p.push('</svg>');
    return p.join('');
  }

  /* 供核对/补充材料：把原矩阵按面板顺序摊平导出 */
  function toCsv(data) {
    if (!data) return '';
    const lines = [];
    lines.push(['gene'].concat(data.cols.map((c) => c.top)).join(','));
    lines.push(['gene'].concat(data.cols.map((c) => c.sub)).join(','));
    data.genes.forEach((g, i) => {
      lines.push([g].concat(data.mat[i].map((v) => (Math.abs(v) < 1e-12 ? '0' : String(v)))).join(','));
    });
    return lines.join('\n');
  }

  root.MH = {
    DEFAULT_STYLE, parse, render, toCsv, autoZMax, rampColor, textW,
  };
})(typeof window !== 'undefined' ? window : globalThis);
