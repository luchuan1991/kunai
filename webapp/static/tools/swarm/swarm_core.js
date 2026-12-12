/* 蜂群图内核（Swarm plot）
 *
 * 输入：N 列 —— 每一列是一个蜂群（一组数据），首行是列名，显示在 X 轴上。
 *   行数不限，列数不限；空单元格跳过。
 *
 * 版式（对齐平台原卡片）
 * ----------------------
 *   白底、无网格；左侧一条浅灰竖脊 + 下方一条浅灰横轴，刻度短线朝外；
 *   X 轴上每组占一个等宽分带（两侧各留半个分带），组名居中在分带下方；
 *   点是小实心圆、带 0.8 透明度（重叠处颜色加深，正好当密度看）；
 *   图例在绘图区右侧，方形色块 + 组名，无标题。
 *
 * 排布方式（style.mode）
 * ----------------------
 *   swarm        交替向两侧铺开：新点先试中心列，撞了就往右一列、再往左一列……
 *                与截图里那张默认图完全一致，点尽量贴近中线、不重叠。
 *   compactswarm 同上，但横向步距与纵向判定都收紧，整簇更窄更密。
 *   center       从该组中位数那一点出发向两侧铺开，形成以中位数为中心的对称扇。
 *   hex          六边形网格：纵向量化到行，隔行横移半个点径。
 *   square       正方形网格：纵向量化到行，行内按等距列从中心向两侧填。
 *
 * 返回纯 SVG 字符串。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    width: 660, height: 480,
    /* 字 */
    font: 'Arial', baseSize: 11, textColor: '#3a3a3a',
    title: '', titleOn: false, titleSize: 15, titleColor: '#1c2230', titleBold: true,
    /* 蜂群 */
    mode: 'swarm',            /* swarm | compactswarm | center | hex | square */
    spacing: 1,               /* 散点间距：0 挤在一起 · 1 刚好相切（默认）· 2 拉开一格 */
    dotR: 4.7, alpha: 0.8, dotStrokeW: 0, dotStroke: '#ffffff',
    colors: ['#d6a376', '#9d2cb1', '#7a83d8', '#efc1c6', '#91bcb7'],
    /* 轴 */
    axisOn: true, axisColor: '#a3a5ab', axisW: 1,
    tickOn: true, tickColor: '#a3a5ab', tickLen: 6, tickW: 1,
    gridOn: false, gridColor: '#ededed', gridW: 1,
    yMin: null, yMax: null, yStep: null,
    xTitle: 'X', yTitle: 'Y', axisTitleSize: 12, axisTitleBold: true,
    /* 图例 */
    legendOn: true, legendSize: 11, legendPos: 'right',
    bg: '#ffffff',
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Liberation Sans", "Microsoft YaHei", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Nimbus Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", sans-serif';
  }
  function T(x, y, s, o) {
    o = o || {};
    const ang = o.rotate
      ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '';
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 10) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + ang + '>' + esc(s) + '</text>';
  }
  function num(v) {
    if (v == null || v === '') return null;
    if (typeof v === 'number') return isFinite(v) ? v : null;
    const s = String(v).trim().replace(/,/g, '');
    if (!/^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/.test(s)) return null;
    const n = parseFloat(s);
    return isFinite(n) ? n : null;
  }
  function fmt(v) {
    const a = Math.abs(v);
    let s;
    if (a >= 1000) s = v.toFixed(0);
    else if (a >= 100) s = v.toFixed(0);
    else if (a >= 10) s = v.toFixed(1);
    else if (a >= 1) s = v.toFixed(2);
    else if (a > 0) s = v.toFixed(3);
    else s = '0';
    if (s.indexOf('.') >= 0) s = s.replace(/0+$/, '').replace(/\.$/, '');
    return s === '-0' ? '0' : s;
  }
  function textW(str, fs, bold) {
    const wide = 'mwMW@%&#';
    const narrow = 'iljtfrI.,:;\'|!';
    let w = 0;
    for (const ch of String(str)) {
      let k;
      if (ch === ' ') k = 0.28;
      else if (wide.indexOf(ch) >= 0) k = 0.92;
      else if (narrow.indexOf(ch) >= 0) k = 0.30;
      else if (/[0-9]/.test(ch)) k = 0.58;
      else if (/[A-Z]/.test(ch)) k = 0.68;
      else if (/[\u4e00-\u9fa5]/.test(ch)) k = 1.0;
      else k = 0.53;
      w += k;
    }
    return w * fs * (bold ? 1.04 : 1);
  }
  /* 整齐档距：2 / 2.5 / 5 / 10 这类 */
  function niceStep(span) {
    const c = [1, 2, 2.5, 5, 10];
    for (let k = -4; k <= 9; k++) {
      for (let i = 0; i < c.length; i++) {
        const step = c[i] * Math.pow(10, k);
        const n = span / step;
        if (n >= 3.2 && n <= 7.5) return step;
      }
    }
    return Math.max(1e-6, Math.round(span / 5 * 1e6) / 1e6);
  }
  const LETTERS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';

  /* ---------------- 解析 ---------------- */
  /* 每一列一组；首行是列名（当且仅当首行含非数字文本） */
  function parseRows(rows) {
    if (!rows || !rows.length) throw new Error('没有数据');
    const body = rows.slice().filter((r) => r && r.length && r.some((c) => c != null && String(c).trim() !== ''));
    if (!body.length) throw new Error('没有数据');

    const first = body[0] || [];
    const hasHead = first.some((c) => c != null && String(c).trim() !== '' && num(c) == null);
    const head = hasHead ? body.shift() : null;

    let nCol = 0;
    body.forEach((r) => { nCol = Math.max(nCol, r ? r.length : 0); });
    if (!nCol) throw new Error('没有数据');

    let skipped = 0;
    const groups = [];
    for (let j = 0; j < nCol; j++) {
      const nm = head && head[j] != null && String(head[j]).trim() !== ''
        ? String(head[j]).trim() : (nCol > 1 ? 'Group ' + (LETTERS[j] || (j + 1)) : 'Value');
      const vals = [];
      body.forEach((r) => {
        const v = num(r ? r[j] : null);
        if (v == null) { if (r && r[j] != null && String(r[j]).trim() !== '') skipped++; return; }
        vals.push(v);
      });
      if (vals.length) groups.push({ name: nm, vals: vals });
    }
    if (!groups.length) throw new Error('一列数值都没读到（每个列头下面要有一列数字）');

    let vMin = Infinity, vMax = -Infinity, n = 0;
    groups.forEach((g) => {
      g.min = Math.min.apply(null, g.vals);
      g.max = Math.max.apply(null, g.vals);
      g.mean = g.vals.reduce((a, b) => a + b, 0) / g.vals.length;
      vMin = Math.min(vMin, g.min); vMax = Math.max(vMax, g.max);
      n += g.vals.length;
    });
    return {
      groups: groups, nG: groups.length, n: n, head: head, skipped: skipped,
      vMin: vMin, vMax: vMax,
    };
  }

  /* Y 轴范围：默认按数据的整数上下界（原卡片 4.1~9.4 → 4~10） */
  function yRange(d, style) {
    const s = style || {};
    const fMin = num(s.yMin), fMax = num(s.yMax), fStep = num(s.yStep);
    let y0 = fMin != null ? fMin : Math.floor(d.vMin);
    let y1 = fMax != null ? fMax : Math.ceil(d.vMax);
    if (!(y1 > y0)) y1 = y0 + 1;
    const step = fStep != null && fStep > 0 ? fStep : niceStep(y1 - y0);
    return { y0: y0, y1: y1, step: step };
  }

  /* 候选列序：0, +1, -1, +2, -2 … */
  function seqOf(n) {
    const a = [0];
    for (let i = 1; a.length < n; i++) {
      a.push(i);
      if (a.length < n) a.push(-i);
    }
    return a.slice(0, Math.max(1, n));
  }
  function median(arr) {
    const a = arr.slice().sort((x, y) => x - y);
    const m = a.length >> 1;
    return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
  }

  /* 一次装填：按 order 逐点找最近的空列位置（列序 0,+1,-1,+2,-2…）
   * 返回每个点的列号与用到的左右极值，供上层判断簇宽 */
  function pack(order, dx, dy) {
    const cell = Object.create(null);
    const keyOf = (py) => Math.round(py / dy);
    const near = (py, x) => {
      const k = keyOf(py);
      for (let db = -1; db <= 1; db++) {
        const arr = cell[k + db];
        if (!arr) continue;
        for (let t = 0; t < arr.length; t++) {
          const q = arr[t];
          if (Math.abs(q.py - py) < dy && Math.abs(q.x - x) < dx * 0.995) return true;
        }
      }
      return false;
    };
    const offs = [];
    let min = 0, max = 0;
    order.forEach((p) => {
      let col = 0;
      for (let m = 0; m < 240; m++) {
        const cand = m === 0 ? 0 : (m % 2 ? (m + 1) / 2 : -m / 2);
        const x = cand * dx;
        if (!near(p.py, x)) {
          col = cand;
          const k = keyOf(p.py);
          (cell[k] = cell[k] || []).push({ py: p.py, x: x });
          break;
        }
      }
      offs.push(col * dx);
      if (col < min) min = col;
      if (col > max) max = col;
    });
    return { offs: offs, min: min, max: max };
  }

  /* 排布：返回每个点的横向偏移（px，相对组中心）
   * py 一律是数值映射后的 y（hex/square 会被吸附到行上） */
  function layout(vals, Y, style, maxHalf) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const mode = s.mode || 'swarm';
    const dotR = Math.max(0.6, +s.dotR || 4.7);
    const sp = Math.max(0, Math.min(2, +s.spacing));
    const d0 = dotR * 2;
    /* sp=1 时列距 = 一个点径（点刚好相切）；sp=0 挤到半个点径，sp=2 拉开半个点径的空隙 */
    let dx = d0 * (0.5 + 0.5 * sp);
    /* 纵向判定：0.78 倍点径（点几乎相切）。数值排得比这还密时，
     * 这一档会让每个点都被挤到新列、簇宽爆掉 —— 所以下面按分带宽度自动收紧。 */
    let dy = d0 * 0.78;
    const pts = vals.map((v, i) => ({ v: v, py: Y(v), i: i, off: 0 }));
    if (mode === 'compactswarm') { dx *= 0.72; dy *= 0.7; }

    /* —— 网格法（hex / square）：纵向量化到行，行内从中心向两侧填 —— */
    if (mode === 'hex' || mode === 'square') {
      const rowH = d0 * 0.9;
      const bins = new Map();
      pts.forEach((p) => {
        const b = Math.round(p.py / rowH);
        if (!bins.has(b)) bins.set(b, []);
        bins.get(b).push(p);
      });
      Array.from(bins.keys()).sort((a, b) => a - b).forEach((b) => {
        /* 组里某一横行点太多时列宽按分带收紧，绝不让簇越界 */
        const arr = bins.get(b).sort((x, y) => x.v - y.v || x.i - y.i);
        const need = Math.max(1, Math.ceil(arr.length / 2));
        let step = dx;
        if (maxHalf != null && (need - 0.5) * step > maxHalf) step = Math.max(1.2, maxHalf / (need - 0.5));
        const seq = seqOf(arr.length);
        const half = (mode === 'hex' && (((b % 2) + 2) % 2 === 1)) ? step / 2 : 0;
        arr.forEach((p, j) => {
          p.off = seq[j] * step + half;
          p.py = b * rowH;
          p.snap = true;
        });
      });
      return pts;
    }

    /* —— 碰撞式（swarm / compactswarm / center）：先中心、后左右交替 —— */
    let order;
    if (mode === 'center') {
      const mid = median(vals);
      order = pts.slice().sort((a, b) => Math.abs(a.v - mid) - Math.abs(b.v - mid) || a.v - b.v);
    } else {
      order = pts.slice().sort((a, b) => a.v - b.v || a.i - b.i);
    }
    /* 一档档收紧纵向判定，直到簇宽落在分带内（宁可点重叠，也不让两组黏一起） */
    const factors = [1, 0.96, 0.92, 0.88, 0.84, 0.80, 0.76, 0.72, 0.68, 0.64, 0.60, 0.56];
    let best = null;
    for (let f = 0; f < factors.length; f++) {
      const res = pack(order, dx, dy * factors[f]);
      const half = Math.max(Math.abs(res.min), Math.abs(res.max)) * dx;
      best = res;
      if (maxHalf == null || half <= maxHalf) break;
    }
    best.offs.forEach((o, i) => { order[i].off = o; });
    return pts;
  }

  /* ---------------- 出图 ---------------- */
  function render(d, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(320, +s.width || 660);
    const H = Math.max(220, +s.height || 480);
    const fs = +s.baseSize || 11;
    const ts = +s.axisTitleSize || 12;
    const showTitle = !!s.titleOn && !!String(s.title || '').trim();
    const r = yRange(d, s);
    const dy = r.y1 - r.y0;

    /* 每组的配色（不够就循环） */
    const pal = (s.colors && s.colors.length) ? s.colors : DEFAULT_STYLE.colors;
    const colorOf = (i) => pal[i % pal.length];

    /* 轴标题与刻度占位 */
    const yt = String(s.yTitle || '').trim();
    const xt = String(s.xTitle || '').trim();
    let lw = 0;
    for (let v = r.y0; v <= r.y1 + 1e-9; v += r.step) lw = Math.max(lw, textW(fmt(v), fs, false));
    const ml = Math.round(8 + (yt ? ts * 1.1 + 6 : 0) + lw + (s.tickOn ? 8 : 4));
    const mt = showTitle ? 12 + (+s.titleSize || 15) : 18;
    const mb = 12 + fs + (s.tickOn ? 5 : 0) + (xt ? ts + 12 : 0);
    /* 图例：方形色块 + 最长组名 */
    let legW = 0;
    if (s.legendOn) {
      let tw = 0;
      d.groups.forEach((g) => { tw = Math.max(tw, textW(g.name, +s.legendSize || 11, false)); });
      legW = Math.round((+s.legendSize || 11) * 0.95 + 6 + tw + 16);
    }
    const pw = W - ml - legW - 12;
    const ph = H - mt - mb;
    if (ph < 50) throw new Error('画布太矮：调大高度或调小字号');
    if (pw < 80) throw new Error('画布太窄：组名或图例太长，调大宽度或调小字号');

    const unit = pw / d.nG;
    const cx = (i) => ml + unit * (i + 0.5);
    const Y = (v) => mt + ph - (v - r.y0) / dy * ph;
    const yBot = mt + ph;
    const axisC = esc(s.axisColor), tickC = esc(s.tickColor);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(s.font)) + '">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + esc(s.bg || '#fff') + '"/>');

    if (showTitle) {
      out.push(T(ml + pw / 2, 14 + (+s.titleSize || 15) * 0.5, s.title, {
        size: +s.titleSize || 15, fill: s.titleColor, anchor: 'middle',
        weight: s.titleBold ? '700' : '', font: s.font,
      }));
    }

    /* 1) 网格（默认关） */
    if (s.gridOn) {
      const gC = esc(s.gridColor), gW = +s.gridW || 1;
      for (let v = r.y0; v <= r.y1 + 1e-9; v += r.step) {
        out.push('<line x1="' + ml.toFixed(1) + '" y1="' + Y(v).toFixed(1) + '" x2="' + (ml + pw).toFixed(1)
          + '" y2="' + Y(v).toFixed(1) + '" stroke="' + gC + '" stroke-width="' + gW + '"/>');
      }
    }

    /* 2) 点：按组铺开 */
    const dotR = Math.max(0.6, +s.dotR || 4.7);
    const alpha = Math.max(0.05, Math.min(1, s.alpha == null ? 0.8 : +s.alpha));
    d.groups.forEach((g, gi) => {
      const base = cx(gi);
      const pts = layout(g.vals, Y, Object.assign({}, s, { dotR: dotR }), unit * 0.42);
      const fill = esc(colorOf(gi));
      pts.forEach((p) => {
        const px = base + p.off;
        out.push('<circle cx="' + px.toFixed(1) + '" cy="' + p.py.toFixed(1) + '" r="' + dotR.toFixed(2)
          + '" fill="' + fill + '" fill-opacity="' + alpha + '"'
          + (+s.dotStrokeW > 0 ? ' stroke="' + esc(s.dotStroke) + '" stroke-width="' + (+s.dotStrokeW) + '"' : '')
          + '><title>' + esc(g.name) + '：' + esc(fmt(p.v)) + '</title></circle>');
      });
    });

    /* 3) 轴：左竖脊 + 下横轴 + 朝外短刻度 */
    if (s.axisOn) {
      const aW = Math.max(0.3, +s.axisW || 1), tl = +(s.tickLen || 6), tw = +(s.tickW || 1);
      out.push('<line x1="' + ml.toFixed(1) + '" y1="' + mt.toFixed(1) + '" x2="' + ml.toFixed(1)
        + '" y2="' + yBot.toFixed(1) + '" stroke="' + axisC + '" stroke-width="' + aW + '"/>');
      out.push('<line x1="' + ml.toFixed(1) + '" y1="' + yBot.toFixed(1) + '" x2="' + (ml + pw).toFixed(1)
        + '" y2="' + yBot.toFixed(1) + '" stroke="' + axisC + '" stroke-width="' + aW + '"/>');
      if (s.tickOn) {
        for (let v = r.y0; v <= r.y1 + 1e-9; v += r.step) {
          out.push('<line x1="' + (ml - tl).toFixed(1) + '" y1="' + Y(v).toFixed(1) + '" x2="' + ml.toFixed(1)
            + '" y2="' + Y(v).toFixed(1) + '" stroke="' + tickC + '" stroke-width="' + tw + '"/>');
        }
        for (let i = 0; i < d.nG; i++) {
          out.push('<line x1="' + cx(i).toFixed(1) + '" y1="' + yBot.toFixed(1) + '" x2="' + cx(i).toFixed(1)
            + '" y2="' + (yBot + tl * 0.8).toFixed(1) + '" stroke="' + tickC + '" stroke-width="' + tw + '"/>');
        }
      }
    }

    /* 4) 刻度数字与组名 */
    for (let v = r.y0; v <= r.y1 + 1e-9; v += r.step) {
      out.push(T(ml - (s.tickOn ? 3 : 1) - (+s.tickLen || 6) * 0, Y(v) + fs * 0.34, fmt(v), {
        size: fs, fill: s.textColor, anchor: 'end', font: s.font,
      }));
    }
    d.groups.forEach((g, i) => {
      out.push(T(cx(i), yBot + fs + (s.tickOn ? 6 : 4), g.name, {
        size: fs, fill: s.textColor, anchor: 'middle', font: s.font,
      }));
    });

    /* 5) 轴标题 */
    if (xt) {
      out.push(T(ml + pw / 2, H - 6, xt, {
        size: ts, fill: s.textColor, anchor: 'middle', font: s.font,
        weight: s.axisTitleBold ? '700' : '',
      }));
    }
    if (yt) {
      const tx = Math.max(8, ts * 0.62 + 6);
      out.push(T(tx, mt + ph / 2, yt, {
        size: ts, fill: s.textColor, anchor: 'middle', font: s.font,
        weight: s.axisTitleBold ? '700' : '', rotate: -90,
      }));
    }

    /* 6) 图例：方色块 + 组名，右侧上下居中 */
    if (s.legendOn) {
      const ls = +s.legendSize || 11;
      const sq = Math.max(6, ls * 0.95);
      const rowH = sq + 4;
      const totH = rowH * d.groups.length - 4;
      let ly = mt + Math.max(0, (ph - totH) / 2);
      const lx = ml + pw + 14;
      d.groups.forEach((g, i) => {
        out.push('<rect x="' + lx.toFixed(1) + '" y="' + (ly + (rowH - sq) / 2).toFixed(1) + '" width="' + sq.toFixed(1)
          + '" height="' + sq.toFixed(1) + '" fill="' + esc(colorOf(i)) + '"/>');
        out.push(T(lx + sq + 5, ly + rowH * 0.5 + ls * 0.32, g.name, {
          size: ls, fill: s.textColor, anchor: 'start', font: s.font,
        }));
        ly += rowH;
      });
    }

    out.push('</svg>');
    return out.join('');
  }

  function toCsv(d) {
    const rows = [d.groups.map((g) => g.name)];
    const maxN = Math.max.apply(null, d.groups.map((g) => g.vals.length));
    for (let i = 0; i < maxN; i++) rows.push(d.groups.map((g) => (g.vals[i] == null ? '' : g.vals[i])));
    return rows.map((r) => r.map((c) => {
      const t = String(c == null ? '' : c);
      return /[",\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t;
    }).join(',')).join('\n');
  }

  root.SWARM = {
    DEFAULT_STYLE: DEFAULT_STYLE,
    parseRows: parseRows,
    yRange: yRange,
    layout: layout,
    render: render,
    toCsv: toCsv,
    fmt: fmt,
    textW: textW,
    niceStep: niceStep,
  };
})(typeof window !== 'undefined' ? window : globalThis);
