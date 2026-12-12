/* 富集差异和弦图（Enrichment chord, differential）
 * 左半圆 = 基因，外环颜色由 log2FC 决定（褐=上调、青=下调，越深越极端）；
 * 右半圆 = 通路，每条通路一个颜色；中间和弦线表示「该基因属于该通路」。
 * 输入是 0/1 矩阵：首行通路名，首列基因 ID，末列 logFC。
 * 纯 SVG，无依赖。
 */
(function (root) {
  'use strict';

  const PALETTE = ['#E4002B', '#F07C00', '#2E9E4F', '#1553B8', '#00A5B5',
    '#7B1FA2', '#C2185B', '#5D8C28', '#EF6C00', '#3F51B5'];

  const DEFAULTS = {
    width: 760,
    height: 720,
    title: '',
    titleSize: 14,
    labelSize: 9,
    ring: 13,
    linkOpacity: 0.5,
    linkWidth: 1.1,
    gap: 0.006,
    /* 平台同款：褐（高）—近黑（中间）—青（低）。改成褐-米-青就是 BrBG 学术配色 */
    colorHigh: '#8C510A',
    colorMid: '#2B2B2B',
    colorLow: '#01665E',
    legendSize: 9.5,
    legendBarH: 128,
    truncate: 42,
    showLegend: true,
    font: 'Arial',
    palette: PALETTE,
  };

  /* ------------------------------ 基础工具 ------------------------------ */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", "PingFang SC", sans-serif'; }
  function r1(v) { return Math.round(v * 10) / 10; }
  function cjk(ch) { return /[\u3400-\u9FFF]/.test(ch); }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) w += cjk(ch) ? size : size * 0.55;
    return w;
  }
  function cut(s, n) {
    s = String(s || '');
    let w = 0, out = '';
    for (const ch of s) {
      w += cjk(ch) ? 2 : 1;
      if (w > n * 2) return out + '…';
      out += ch;
    }
    return out;
  }
  function pt(cx, cy, r, a) { return [cx + Math.cos(a) * r, cy + Math.sin(a) * r]; }
  function arcPath(cx, cy, r, a0, a1) {
    const [x0, y0] = pt(cx, cy, r, a0), [x1, y1] = pt(cx, cy, r, a1);
    const large = Math.abs(a1 - a0) > Math.PI ? 1 : 0;
    const sweep = a1 > a0 ? 1 : 0;
    return 'M' + r1(x0) + ' ' + r1(y0) + ' A' + r1(r) + ' ' + r1(r) + ' 0 ' + large + ' ' + sweep
      + ' ' + r1(x1) + ' ' + r1(y1);
  }
  function T(x, y, text, o) {
    o = o || {};
    /* 旋转必须绕自身锚点（rotate(a x y)），只给角度会把文字甩到画布外 */
    const tr = o.rotate ? ' transform="rotate(' + r1(o.rotate) + ' ' + r1(x) + ' ' + r1(y) + ')"' : '';
    return '<text x="' + r1(x) + '" y="' + r1(y) + '" font-family="' + esc(fam(o.font))
      + '" font-size="' + o.size + '"' + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + esc(o.fill || '#333') + '"' + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + tr + '>' + esc(text) + '</text>';
  }

  /* ------------------------------ 颜色 ------------------------------ */
  function hex2rgb(h) {
    let s = String(h || '').replace('#', '');
    if (s.length === 3) s = s[0] + s[0] + s[1] + s[1] + s[2] + s[2];
    const n = parseInt(s, 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  function mix(a, b, t) {
    const A = hex2rgb(a), B = hex2rgb(b);
    const k = Math.max(0, Math.min(1, t));
    const c = A.map((v, i) => Math.round(v + (B[i] - v) * k));
    return 'rgb(' + c.join(',') + ')';
  }
  /* logFC → 颜色：0 为中间色，±vmax 为两端 */
  function fcColor(v, vmax, st) {
    const m = Math.max(1e-6, vmax);
    const t = Math.max(-1, Math.min(1, v / m));
    return t >= 0 ? mix(st.colorMid, st.colorHigh, t) : mix(st.colorMid, st.colorLow, -t);
  }

  /* ------------------------------ 解析 ------------------------------ */
  function parse(rows) {
    const clean = (rows || []).filter((r) => r && r.length && String(r[0] == null ? '' : r[0]).trim() !== '');
    if (!clean.length) throw new Error('没有读到数据行');

    const head = clean[0].map((v) => String(v == null ? '' : v).trim());
    const allNum = (arr) => arr.length > 0 && arr.every((v) => v !== '' && isFinite(Number(v)));
    /* 首行若是「数字 + 数字 … 数字」说明没有表头，此时无法得知通路名，按 P1..Pk 编号 */
    const hasHeader = !(head.length > 3 && allNum(head.slice(1)));

    const pathNames = hasHeader
      ? head.slice(1, head.length - 1)
      : head.slice(1, head.length - 1).map((_, i) => 'Pathway ' + (i + 1));
    const body = hasHeader ? clean.slice(1) : clean;
    if (!pathNames.length) throw new Error('没有读到通路列：首行除首列和末列之外应该是通路名');

    const genes = [];
    const paths = pathNames.map((n, i) => ({ name: n || ('Pathway ' + (i + 1)), genes: [], idx: i }));

    body.forEach((r) => {
      const name = String(r[0] == null ? '' : r[0]).trim();
      if (!name) return;
      const rawLf = String(r[r.length - 1] == null ? '' : r[r.length - 1]).replace(/,/g, '');
      const lf = Number(rawLf);
      const gi = genes.length;
      const g = { name, logfc: isFinite(lf) ? lf : 0, paths: [] };
      for (let j = 0; j < pathNames.length; j++) {
        const cell = String(r[j + 1] == null ? '' : r[j + 1]).replace(/,/g, '').trim();
        const v = Number(cell);
        if (cell !== '' && isFinite(v) && v > 0) {
          g.paths.push(j);
          paths[j].genes.push(gi);
        }
      }
      genes.push(g);
    });

    /* 压缩：去掉没有任何通路的基因、以及没有基因的通路（否则会留下空扇区） */
    const keepGenes = genes.filter((g) => g.paths.length > 0);
    const dropGenes = genes.length - keepGenes.length;
    const remap = new Map(keepGenes.map((g, i) => [genes.indexOf(g), i]));
    const keepPaths = paths.filter((p) => p.genes.length > 0);
    const dropPaths = paths.length - keepPaths.length;
    const pIndex = new Map(keepPaths.map((p, i) => [p.idx, i]));

    const outGenes = keepGenes.map((g) => ({ name: g.name, logfc: g.logfc, paths: [] }));
    const outPaths = keepPaths.map((p, i) => ({ name: p.name, genes: [], color: null }));
    keepGenes.forEach((g, gi) => {
      g.paths.forEach((pj) => {
        const np = pIndex.get(pj);
        if (np == null) return;
        outGenes[gi].paths.push(np);
        outPaths[np].genes.push(gi);
      });
    });
    if (!outGenes.length || !outPaths.length) {
      throw new Error('矩阵里没有 1：首行是通路名、首列是基因、中间只能填 0/1、末列是 logFC');
    }

    /* 防错：末列表头不像 log2FC、且全部取值只有 0/1 时，说明用户漏了 logFC 列，
     * 这时最后一列其实是通路列，被当成 logFC 吃掉了——提示比静默算错好。 */
    const lastHead = String(head[head.length - 1] == null ? '' : head[head.length - 1]).toLowerCase();
    const headLooksFC = /log|fc|fold/.test(lastHead);
    const valsAll01 = outGenes.every((g) => g.logfc === 0 || g.logfc === 1);
    const suspectLogFC = !headLooksFC && valsAll01 && outGenes.length > 1;

    return {
      genes: outGenes, paths: outPaths,
      dropped: { genes: dropGenes, paths: dropPaths },
      suspectLogFC,
    };
  }

  function stats(data) {
    const fc = data.genes.map((g) => g.logfc);
    return {
      nGenes: data.genes.length,
      nPaths: data.paths.length,
      nPairs: data.genes.reduce((a, g) => a + g.paths.length, 0),
      nShared: data.genes.filter((g) => g.paths.length > 1).length,
      fcMin: Math.min.apply(null, fc),
      fcMax: Math.max.apply(null, fc),
      dropped: data.dropped,
    };
  }

  /* ------------------------------ 出图 ------------------------------ */
  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULTS, styleIn || {});
    const W = Math.round(st.width), H = Math.round(st.height);
    const genes = data.genes || [], paths = data.paths || [];
    if (!genes.length || !paths.length) return empty(W, H, '没有可画的数据');

    const titleH = st.title ? 34 : 10;
    const fs = st.labelSize;
    const fsP = fs + 0.5;
    const legendW = st.showLegend ? Math.min(210, Math.max(150, W * 0.19)) : 0;
    const vmax = Math.max(1e-6, Math.max.apply(null, genes.map((g) => Math.abs(g.logfc)).concat([0])));

    /* 扇区角度只依赖权重，跟画布半径无关，所以先算角度、再按标签的实际外伸量定半径。
     * 基因按 sqrt(通路数) 加权（既体现枢纽基因，又不至于把只属一条的基因压成一个点），
     * 通路按基因数加权。左半圆 90°→270°（底→左→顶），右半圆 -90°→90°（顶→右→底）。 */
    const gw = genes.map((g) => Math.sqrt(Math.max(1, g.paths.length)));
    const sumG = gw.reduce((a, b) => a + b, 0);
    const sumP = paths.reduce((a, p) => a + p.genes.length, 0);
    const gapG = st.gap * genes.length > Math.PI * 0.35 ? (Math.PI * 0.35) / genes.length : st.gap;
    const gapP = st.gap * paths.length > Math.PI * 0.25 ? (Math.PI * 0.25) / paths.length : st.gap;
    const spanL = Math.PI - gapG * genes.length;
    const spanR = Math.PI - gapP * paths.length;

    let acc = Math.PI / 2;
    const gsec = genes.map((g, i) => {
      const w = spanL * (gw[i] / sumG);
      const a0 = acc + gapG / 2;
      acc += w + gapG;
      return { g, i, a0, a1: a0 + w, mid: a0 + w / 2, k: g.paths.length, color: fcColor(g.logfc, vmax, st) };
    });
    acc = -Math.PI / 2;
    const psec = paths.map((p, i) => {
      const w = spanR * (p.genes.length / sumP);
      const a0 = acc + gapP / 2;
      acc += w + gapP;
      const color = st.palette[i % st.palette.length];
      p.color = color;
      return { p, i, a0, a1: a0 + w, mid: a0 + w / 2, color };
    });

    /* 半径：三条约束取最小——左标签水平外伸、右标签水平外伸、上下标签垂直外伸。
     * 顶部/底部的通路名是竖排的（径向），它的「高度」就是这个名字的长度，
     * 不预留就会顶到标题、或直接掉出画布。 */
    const ring = st.ring;
    const gLen = genes.map((g) => textW(g.name, fs));
    const pLen = paths.map((p) => textW(cut(p.name, st.truncate), fsP));
    const labPad = ring / 2 + 6;
    let maxVert = 0, maxHorizL = 0, maxHorizR = 0;
    gsec.forEach((s, i) => {
      maxVert = Math.max(maxVert, Math.abs(Math.sin(s.mid)) * gLen[i]);
      maxHorizL = Math.max(maxHorizL, Math.abs(Math.cos(s.mid)) * gLen[i]);
    });
    psec.forEach((s, i) => {
      maxVert = Math.max(maxVert, Math.abs(Math.sin(s.mid)) * pLen[i]);
      maxHorizR = Math.max(maxHorizR, Math.abs(Math.cos(s.mid)) * pLen[i]);
    });

    const cx = W * (st.showLegend ? 0.36 : 0.5);
    const cy = titleH + (H - titleH) / 2;
    const availL = cx - 12 - maxHorizL - labPad;
    const availR = W - legendW - 10 - cx - maxHorizR - labPad;
    const availV = (H - titleH) / 2 - 6 - maxVert - labPad;
    const R = Math.max(60, Math.min(availL, availR, availV));

    const out = [];
    out.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>');
    if (st.title) {
      out.push(T(W / 2, 24, st.title, { size: st.titleSize, weight: '600', anchor: 'middle', fill: '#1C2230', font: st.font }));
    }

    /* 和弦线：基因 → 通路，颜色取通路色。先画完线再画环，环压在线上更干净。 */
    const rChord = R - ring / 2 - 1;
    psec.forEach((s) => {
      const [x2, y2] = pt(cx, cy, rChord, s.mid);
      s.p.genes.forEach((gi) => {
        const gs = gsec[gi];
        if (!gs) return;
        const [x1, y1] = pt(cx, cy, rChord, gs.mid);
        /* 控制点向圆心收一点，弧线更舒展、不会糊成一团 */
        const mx = cx + (x1 + x2 - 2 * cx) * 0.12;
        const my = cy + (y1 + y2 - 2 * cy) * 0.12;
        out.push('<path d="M' + r1(x1) + ' ' + r1(y1) + ' Q' + r1(mx) + ' ' + r1(my)
          + ' ' + r1(x2) + ' ' + r1(y2) + '" fill="none" stroke="' + s.color
          + '" stroke-opacity="' + st.linkOpacity + '" stroke-width="' + st.linkWidth
          + '" stroke-linecap="round"><title>' + esc(genes[gi].name + ' → ' + s.p.name
          + '（log2FC ' + (genes[gi].logfc >= 0 ? '+' : '') + genes[gi].logfc.toFixed(2) + '）')
          + '</title></path>');
      });
    });

    /* 外环：基因（logFC 渐变色）、通路（固定色） */
    gsec.forEach((s) => {
      out.push('<path d="' + arcPath(cx, cy, R, s.a0, s.a1) + '" fill="none" stroke="' + s.color
        + '" stroke-width="' + ring + '"><title>'
        + esc(s.g.name + '：log2FC ' + (s.g.logfc >= 0 ? '+' : '') + s.g.logfc.toFixed(3)
          + '，属于 ' + s.k + ' 条通路') + '</title></path>');
    });
    psec.forEach((s) => {
      out.push('<path d="' + arcPath(cx, cy, R, s.a0, s.a1) + '" fill="none" stroke="' + s.color
        + '" stroke-width="' + ring + '"><title>'
        + esc(s.p.name + '：' + s.p.genes.length + ' 个基因') + '</title></path>');
    });

    /* 标签：径向朝外。左半圈文字会倒着读，所以旋转 180° 并右对齐（字尾贴环），
     * 保证「读的方向」始终落在 (-90°, 90°)。半径已按标签长度收过，不会顶到标题或出界。 */
    const rLab = R + labPad;
    function label(text, mid, size, fill) {
      const [x, y] = pt(cx, cy, rLab, mid);
      let deg = mid * 180 / Math.PI;
      let anchor = 'start';
      if (deg > 90 && deg < 270) { deg -= 180; anchor = 'end'; }
      /* 细刻度线，让名字和扇区对得上 */
      const [t0x, t0y] = pt(cx, cy, R + 1, mid);
      const [t1x, t1y] = pt(cx, cy, rLab - 1, mid);
      out.push('<line x1="' + r1(t0x) + '" y1="' + r1(t0y) + '" x2="' + r1(t1x) + '" y2="' + r1(t1y)
        + '" stroke="' + fill + '" stroke-width="0.8"></line>');
      out.push(T(x, y, text, { size, anchor, fill: '#3A4252', font: st.font, weight: '600', rotate: deg }));
    }
    gsec.forEach((s, i) => label(genes[i].name, s.mid, fs, s.color));
    psec.forEach((s, i) => label(cut(paths[i].name, st.truncate), s.mid, fsP, s.color));

    /* 图例：Log2FC 连续色带 + Group 通路配色 */
    if (st.showLegend) {
      const lx = Math.min(W - legendW - 10, cx + R + labPad + maxHorizR + 10);
      let ly = cy - (st.legendBarH + 34) / 2 - 6;
      const barW = 14;
      out.push(T(lx, ly, 'Log2FC', { size: st.legendSize + 0.5, fill: '#2B2B2B', font: st.font, weight: '600' }));
      ly += 12;
      const gid = 'fcgrad_' + Math.random().toString(36).slice(2, 8);
      out.push('<defs><linearGradient id="' + gid + '" x1="0" y1="0" x2="0" y2="1">'
        + '<stop offset="0" stop-color="' + st.colorHigh + '"/>'
        + '<stop offset="0.5" stop-color="' + st.colorMid + '"/>'
        + '<stop offset="1" stop-color="' + st.colorLow + '"/></linearGradient></defs>');
      out.push('<rect x="' + r1(lx) + '" y="' + r1(ly) + '" width="' + barW + '" height="' + st.legendBarH
        + '" fill="url(#' + gid + ')" stroke="#D8DEE8" stroke-width="0.6"></rect>');
      const tick = (t, v) => {
        const y = ly + st.legendBarH * t;
        out.push('<line x1="' + r1(lx - 3) + '" y1="' + r1(y) + '" x2="' + r1(lx) + '" y2="' + r1(y)
          + '" stroke="#9AA3B2" stroke-width="0.8"></line>');
        out.push(T(lx + barW + 5, y + 3, v, { size: Math.max(7, st.legendSize - 1), fill: '#5B6472', font: st.font }));
      };
      const allPos = genes.every((g) => g.logfc >= 0);
      const allNeg = genes.every((g) => g.logfc <= 0);
      tick(0, '+' + vmax.toFixed(1));
      if (!allPos && !allNeg) tick(0.5, '0');
      tick(1, '-' + vmax.toFixed(1));

      /* Group：每条通路一行 */
      let gy = ly + st.legendBarH + 18;
      out.push(T(lx, gy, 'Group', { size: st.legendSize + 0.5, fill: '#2B2B2B', font: st.font, weight: '600' }));
      gy += 13;
      const rowH = Math.max(11, st.legendSize + 4);
      paths.forEach((p, i) => {
        const y = gy + i * rowH;
        if (y > H - 12) return;
        out.push('<rect x="' + r1(lx) + '" y="' + r1(y - 8) + '" width="11" height="11" rx="2" fill="'
          + st.palette[i % st.palette.length] + '"></rect>');
        out.push(T(lx + 16, y + 1, cut(p.name, 30), {
          size: st.legendSize, fill: '#3A4252', font: st.font,
        }));
      });
    }

    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(st.font)) + '">'
      + out.join('') + '</svg>';
  }

  function empty(W, H, msg) {
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '">'
      + '<rect width="' + W + '" height="' + H + '" fill="#fff"/>'
      + '<text x="' + W / 2 + '" y="' + H / 2 + '" text-anchor="middle" font-size="13" fill="#8b94a5">'
      + esc(msg || '没有数据') + '</text></svg>';
  }

  /* 长表导出：基因、log2FC、所属通路数、通路（一行一对，最方便下游筛选） */
  function tableCsv(data) {
    const head = ['gene', 'log2FC', 'n_pathways', 'pathway'];
    const body = [];
    data.genes.forEach((g) => {
      g.paths.forEach((pi) => {
        body.push(['"' + String(g.name).replace(/"/g, '""') + '"', g.logfc.toFixed(4),
          g.paths.length, '"' + String((data.paths[pi] || {}).name || '').replace(/"/g, '""') + '"'].join(','));
      });
    });
    return '\ufeff' + [head.join(',')].concat(body).join('\n');
  }

  /* 矩阵原样导出（含 log2FC 列），便于回填或换图 */
  function matrixCsv(data) {
    const head = ['name'].concat(data.paths.map((p) => '"' + String(p.name).replace(/"/g, '""') + '"'), ['logFC']);
    const body = data.genes.map((g) => {
      const cells = data.paths.map((_, pi) => (g.paths.indexOf(pi) >= 0 ? '1' : '0'));
      return ['"' + String(g.name).replace(/"/g, '""') + '"'].concat(cells, [g.logfc.toFixed(4)]).join(',');
    });
    return '\ufeff' + [head.join(',')].concat(body).join('\n');
  }

  root.CD = { parse, render, stats, tableCsv, matrixCsv, DEFAULTS, fcColor };
})(typeof window !== 'undefined' ? window : globalThis);
