/* 高低错落三维阶梯饼图内核
 *
 * 几何：圆饼躺在水平面上，每个扇形按自身数值拉伸成一根「柱」（阶梯），
 *       所以面积（弧长）与高度同时编码数值。
 * 投影：正交 —— 圆投影成竖半轴 ky·R 的椭圆（ky = cos 俯视角），z 直接往上抬。
 * 消隐：每个扇形画 ①外弧正面的柱壁 ②与相邻扇形的高差台阶面 ③顶面；
 *       扇形之间按 mid 角的 sin 从后往前画（画家算法），面本身按法线做背面剔除。
 */
(function (root) {
  'use strict';

  const PAL = ['#8e24aa', '#d81b60', '#1fa463', '#f2a007', '#2a6fe0', '#4dd0e1',
    '#b39ddb', '#1c1c1c', '#ef9a9a', '#c8a165', '#e53935', '#00897b',
    '#6d4c41', '#9e9d24', '#5c6bc0', '#ff7043'];

  /* ---------------- 基础工具 ---------------- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function cjk(ch) { return /[\u3400-\u9FFF]/.test(ch); }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) {
      if (cjk(ch)) w += size;
      else if (/[A-Z]/.test(ch)) w += size * 0.68;
      else if (/[a-z]/.test(ch)) w += size * 0.52;
      else if (/[0-9]/.test(ch)) w += size * 0.56;
      else w += size * 0.32;
    }
    return w;
  }
  function fam(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    if (f === 'Georgia') return 'Georgia, "Songti SC", serif';
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }
  function T(x, y, s, o) {
    o = o || {};
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 10) + '"'
      + ' fill="' + esc(o.fill || '#26303f') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.opacity != null ? ' opacity="' + o.opacity + '"' : '')
      + (o.stroke ? ' stroke="' + esc(o.stroke) + '" stroke-width="' + (o.strokeW || 2.4)
        + '" paint-order="stroke" stroke-linejoin="round"' : '')
      + '>' + esc(s) + '</text>';
  }
  function hex2rgb(h) {
    const s = String(h).replace('#', '');
    if (s.length === 3) return [parseInt(s[0] + s[0], 16), parseInt(s[1] + s[1], 16), parseInt(s[2] + s[2], 16)];
    return [parseInt(s.slice(0, 2), 16), parseInt(s.slice(2, 4), 16), parseInt(s.slice(4, 6), 16)];
  }
  function rgbStr(c) { return 'rgb(' + Math.round(c[0]) + ',' + Math.round(c[1]) + ',' + Math.round(c[2]) + ')'; }
  function mix(hex, target, f) {
    const a = hex2rgb(hex), b = hex2rgb(target);
    return rgbStr([a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f]);
  }
  function lum(hex) {
    const c = hex2rgb(hex);
    return (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]) / 255;
  }
  function darken(h, f) { return mix(h, '#000000', f); }
  function lighten(h, f) { return mix(h, '#ffffff', f); }
  function isNum(v) { return v !== '' && v != null && isFinite(Number(v)); }
  function fmtNum(v) {
    if (!isFinite(v)) return '0';
    return Math.abs(v - Math.round(v)) < 1e-9 ? String(Math.round(v)) : v.toFixed(2);
  }

  /* ---------------- 解析 ---------------- */
  function parseTable(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 2) throw new Error('至少要有两行（表头 + 1 条记录）');
    const cell = (r, j) => String((r && r[j]) == null ? '' : r[j]).trim();
    const nCol = Math.max.apply(null, t.map((r) => r.length));
    if (nCol < 2) throw new Error('至少两列：名称 / 数值');

    /* 表头：第一行在「数值列」不是数字、第二行是数字 → 第一行当表头 */
    let body = t, head = null;
    const firstNumeric = (row) => {
      for (let j = 1; j < nCol; j++) if (isNum(cell(row, j))) return j;
      return -1;
    };
    if (t.length >= 2) {
      const j1 = firstNumeric(t[0]);
      if (j1 < 0 && firstNumeric(t[1]) > 0) { head = t[0].map((c) => String(c == null ? '' : c).trim()); body = t.slice(1); }
    }
    if (!body.length) throw new Error('表里没有数据行');

    /* 数值列：取值大部分是数字的最后一列（末列往往是 value，前面可能是 id/名称） */
    const numericCols = [];
    for (let j = 0; j < nCol; j++) {
      let ok = 0, all = 0;
      for (const r of body) {
        const v = cell(r, j);
        if (v === '') continue;
        all++;
        if (isNum(v)) ok++;
      }
      if (all && ok / all >= 0.6) numericCols.push({ j: j, rate: ok / all, ok: ok, all: all });
    }
    if (!numericCols.length) {
      throw new Error('找不到数值列：数值那列超过四成的单元格不是数字（可能有 %、逗号或单位），'
        + '先清洗成纯数字再传');
    }
    const vCol = numericCols[numericCols.length - 1].j;
    let nColIdx = -1;
    for (let j = 0; j < nCol; j++) {
      if (j === vCol) continue;
      let ok = 0;
      for (const r of body) if (cell(r, j) !== '' && !isNum(cell(r, j))) ok++;
      if (ok) { nColIdx = j; break; }
    }
    if (nColIdx < 0) nColIdx = vCol === 0 ? 1 : 0;

    const items = [];
    let bad = 0, neg = 0;
    for (const r of body) {
      const name = cell(r, nColIdx);
      const raw = cell(r, vCol);
      if (!name && raw === '') continue;
      const v = raw === '' ? 0 : Number(raw);
      if (!isFinite(v)) { bad++; continue; }
      if (v < 0) { neg++; continue; }
      items.push({ name: name || ('项目' + (items.length + 1)), value: v });
    }
    if (!items.length) throw new Error('没有有效记录：数值列必须是非负数字');
    if (!items.some((i) => i.value > 0)) throw new Error('数值全是 0，画不出扇形');
    return { items: items, head: head, badRows: bad, negRows: neg, valueName: vCol };
  }

  /* ---------------- 角度与高度 ---------------- */
  function compute(t, opt) {
    opt = opt || {};
    const gap = Math.max(0, Math.min(6, opt.gap == null ? 0.5 : +opt.gap));
    const start = opt.startAngle == null ? 90 : +opt.startAngle;
    let items = t.items.filter((i) => i.value > 0);
    if (opt.sort === 'desc') items = items.slice().sort((a, b) => b.value - a.value);
    else if (opt.sort === 'asc') items = items.slice().sort((a, b) => a.value - b.value);
    const total = items.reduce((a, b) => a + b.value, 0);
    const maxV = items.reduce((a, b) => Math.max(a, b.value), 0);
    const n = items.length;
    let cum = 0;
    const secs = items.map((it, i) => {
      const frac = it.value / total;
      const a0 = start - cum * 360;
      const a1 = start - (cum + frac) * 360;
      cum += frac;
      const g = n > 1 ? gap / 2 : 0;
      return {
        name: it.name, value: it.value, frac: frac, idx: i,
        a0: a0, a1: a1, ga0: a0 - g, ga1: a1 + g,
        hRatio: maxV > 0 ? it.value / maxV : 0,
        color: (opt.colors && opt.colors[it.name]) || PAL[i % PAL.length],
        elided: t.items.length - n,
      };
    });
    return { secs: secs, total: total, n: n, maxV: maxV, gap: gap, start: start, dropped: t.items.length - n };
  }

  /* ---------------- 出图 ---------------- */
  function fig(res, st) {
    st = st || {};
    const W = Math.max(360, Math.round(+st.width || 760));
    const H = Math.max(300, Math.round(+st.height || 560));
    const font = st.font || 'Arial';
    const rad = (a) => a * Math.PI / 180;

    const titleSize = +st.titleSize || 15;
    const subSize = +st.subSize || 10.5;
    const labelSize = +st.labelSize || 9.5;
    const legendSize = +st.legendSize || 9;
    const tilt = Math.max(10, Math.min(80, st.tilt == null ? 60 : +st.tilt));
    const ky = Math.cos(rad(tilt));
    const hMax = Math.max(0.05, Math.min(0.9, st.hMax == null ? 0.46 : +st.hMax));
    const hMin = Math.max(0, Math.min(0.4, st.hMin == null ? 0.04 : +st.hMin));
    const shadeF = st.shade == null ? 0.34 : +st.shade;
    const showLabel = st.showLabel !== false;
    const showPct = st.labelPct !== false;
    const showVal = st.labelValue !== false;
    const showName = st.labelName !== false;

    const defs = [];
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(st.bg || '#ffffff') + '"/>');

    /* 标题 */
    let topY = 14;
    if (st.title) {
      out.push(T(W / 2, topY + titleSize * 0.92, st.title, {
        size: titleSize, font: font, fill: st.titleColor || '#1c2230',
        anchor: 'middle', weight: st.titleBold === false ? '' : '700',
      }));
      topY += titleSize + 10;
    }
    if (st.subtitle) {
      out.push(T(W / 2, topY + subSize * 0.9, st.subtitle, {
        size: subSize, font: font, fill: st.subColor || '#6b7484', anchor: 'middle',
      }));
      topY += subSize + 8;
    }
    topY += 8;

    /* 标签文字 */
    const labelOf = (s) => {
      const bits = [];
      if (showVal) bits.push('n=' + fmtNum(s.value));
      if (showPct) bits.push((s.frac * 100).toFixed(2) + '%');
      const tail = bits.length ? '(' + bits.join(', ') + ')' : '';
      if (!showName) return tail || '';
      return tail ? s.name + ':' + tail : s.name;
    };
    let maxLabW = 0;
    res.secs.forEach((s) => { maxLabW = Math.max(maxLabW, textW(labelOf(s), labelSize)); });
    maxLabW = Math.min(maxLabW, W * 0.34);

    /* 图例占位 */
    const showLegend = !!st.legend;
    let legendW = 0;
    if (showLegend) {
      let tw = 0;
      res.secs.forEach((s) => { tw = Math.max(tw, textW(s.name, legendSize)); });
      legendW = Math.min(W * 0.22, 26 + tw + 8);
    }

    /* 画布切分：两侧留给引线标签，右侧再让图例 */
    const sideL = showLabel ? Math.min(W * 0.26, maxLabW + 26) : 20;
    const sideR = (showLabel ? Math.min(W * 0.26, maxLabW + 26) : 20) + legendW;
    const availW = Math.max(120, W - sideL - sideR);
    const availH = Math.max(120, H - topY - 26);
    let R = Math.min(availW / 2, availH / (hMax + 2 * ky)) * 0.94;
    R = Math.max(40, R);

    const cx = sideL + availW / 2;
    const cyBase = topY + hMax * R + ky * R;

    const proj = (a, r, z) => ({
      x: cx + r * Math.cos(rad(a)),
      y: cyBase - (z || 0) - ky * r * Math.sin(rad(a)),
    });
    const hOf = (s) => R * (hMin + (hMax - hMin) * s.hRatio);

    const sampleArc = (aFrom, aTo, r, z) => {
      const step = 2;
      const nSeg = Math.max(2, Math.ceil(Math.abs(aTo - aFrom) / step));
      const pts = [];
      for (let k = 0; k <= nSeg; k++) {
        const a = aFrom + (aTo - aFrom) * k / nSeg;
        pts.push(proj(a, r, z));
      }
      return pts;
    };
    let bucket = out;
    const poly = (pts, fill, stroke, sw) => {
      if (pts.length < 2) return;
      let d = 'M' + pts[0].x.toFixed(2) + ',' + pts[0].y.toFixed(2);
      for (let i = 1; i < pts.length; i++) d += 'L' + pts[i].x.toFixed(2) + ',' + pts[i].y.toFixed(2);
      d += 'Z';
      bucket.push('<path d="' + d + '" fill="' + esc(fill) + '"'
        + (stroke ? ' stroke="' + esc(stroke) + '" stroke-width="' + (sw || 0.7) + '"' : ' stroke="none"')
        + '/>');
    };
    /* 正面弧段（sin<0 的那一段）：切成若干连续区间 */
    const frontRuns = (aFrom, aTo) => {
      // aFrom < aTo（升序），返回 sin<0 的连续区间
      const runs = [];
      const step = 2;
      const nSeg = Math.max(2, Math.ceil((aTo - aFrom) / step));
      let cur = null;
      for (let k = 0; k <= nSeg; k++) {
        const a = aFrom + (aTo - aFrom) * k / nSeg;
        const front = Math.sin(rad(a)) < -1e-6;
        if (front) {
          if (!cur) cur = { a: a, b: a };
          else cur.b = a;
        } else if (cur) { runs.push(cur); cur = null; }
      }
      if (cur) runs.push(cur);
      return runs;
    };

    /* 画序：mid 角 sin 大的（远）先画 */
    const order = res.secs.slice().sort((p, q) => {
      const mp = (p.ga0 + p.ga1) / 2, mq = (q.ga0 + q.ga1) / 2;
      return Math.sin(rad(mq)) - Math.sin(rad(mp));
    });

    const tipOf = (s) => s.name + '：' + fmtNum(s.value) + '（' + (s.frac * 100).toFixed(2) + '%）';

    res.secs.forEach((s, i) => {
      defs.push('<linearGradient id="spw' + i + '" x1="0" y1="0" x2="0" y2="1">'
        + '<stop offset="0" stop-color="' + darken(s.color, shadeF * 0.55) + '"/>'
        + '<stop offset="1" stop-color="' + darken(s.color, Math.min(0.85, shadeF * 1.45)) + '"/>'
        + '</linearGradient>');
    });
    out.push('<defs>' + defs.join('') + '</defs>');

    order.forEach((s) => {
      const h = hOf(s);
      const g = [];
      bucket = g;
      /* ① 外弧柱壁：只画正面；竖直方向用渐变（上亮下暗），柱面才有弧度感 */
      frontRuns(Math.min(s.ga1, s.ga0), Math.max(s.ga1, s.ga0)).forEach((run) => {
        const top = sampleArc(run.a, run.b, R, h);
        const bot = sampleArc(run.b, run.a, R, 0);
        poly(top.concat(bot), 'url(#spw' + s.idx + ')', null);
      });
      /* ② 台阶面：只有比邻扇高时才有暴露出来的竖直面 */
      const i = s.idx;
      const nbrs = [
        { h: hOf(res.secs[(i + 1) % res.n]), a: s.ga1, dir: -1 },
        { h: hOf(res.secs[(i - 1 + res.n) % res.n]), a: s.ga0, dir: 1 },
      ];
      if (res.n > 1) {
        nbrs.forEach((nb) => {
          if (!(h > nb.h + 0.3)) return;
          const c = Math.cos(rad(nb.a));
          /* 高的那侧朝短的那侧张开的立面，只有法线朝向观察者时才可见 */
          if (nb.dir < 0 && c <= 0) return;
          if (nb.dir > 0 && c >= 0) return;
          poly([
            proj(nb.a, 0, h), proj(nb.a, R, h),
            proj(nb.a, R, nb.h), proj(nb.a, 0, nb.h),
          ], darken(s.color, shadeF + 0.12), null);
        });
      }
      /* ③ 顶面（只有一个扇区时就是整圆，用椭圆路径免掉半径上的接缝） */
      if (res.n === 1) {
        const c0 = proj(0, 0, h);
        bucket.push('<ellipse cx="' + c0.x.toFixed(2) + '" cy="' + c0.y.toFixed(2)
          + '" rx="' + R.toFixed(2) + '" ry="' + (ky * R).toFixed(2) + '" fill="' + esc(s.color)
          + '" stroke="' + esc(lighten(s.color, 0.52)) + '" stroke-width="1.1"/>');
      }
      const pts = [proj((s.ga0 + s.ga1) / 2, 0, h)];
      sampleArc(Math.min(s.ga1, s.ga0), Math.max(s.ga1, s.ga0), R, h).forEach((p) => pts.push(p));
      if (res.n > 1) poly(pts, s.color, lighten(s.color, 0.52), 1.1);
      out.push('<g><title>' + esc(tipOf(s)) + '</title>' + g.join('') + '</g>');
    });
    bucket = out;

    /* ④ 引线标签 */
    if (showLabel) {
      const items = res.secs.map((s) => {
        const mid = (s.ga0 + s.ga1) / 2;
        const p = proj(mid, R, hOf(s) * 0.96);
        return { s: s, ax: p.x, ay: p.y, side: Math.cos(rad(mid)) >= 0 ? 1 : -1, by: p.y };
      });
      [1, -1].forEach((side) => {
        const list = items.filter((it) => it.side === side).sort((a, b) => a.ay - b.ay);
        const loY = topY + labelSize * 0.85;
        const hiY = H - 10;
        const span = Math.max(0, hiY - loY);
        /* 一列放不下时压缩行距（最低压到 1.15 倍字高），而不是让首尾互相压 */
        const step0 = labelSize * 1.85;
        const step = list.length > 1
          ? Math.min(step0, Math.max(labelSize * 1.15, span / (list.length - 1)))
          : step0;
        let prev = -Infinity;
        list.forEach((it) => {
          let y = Math.max(it.ay, prev + step);
          it.by = y;
          prev = y;
        });
        if (list.length) {
          const over = list[list.length - 1].by - hiY;
          if (over > 0) list.forEach((it) => { it.by -= over; });
          if (list[0].by < loY) list.forEach((it) => { it.by += loY - list[0].by; });
        }
        list.forEach((it) => {
          const s = it.s;
          const txt = labelOf(s);
          const tw = textW(txt, labelSize);
          /* 右侧标签不能压到图例上：可用的右边界要扣掉图例宽 */
          const rightLimit = W - (showLegend ? legendW + 6 : 8);
          const colX = side > 0
            ? Math.min(cx + R + 14, rightLimit - tw)
            : Math.max(cx - R - 14, 8 + tw);
          const kneeX = it.ax + side * 9;
          const col = st.labelColor ? (st.labelColor === 'auto' ? s.color : st.labelColor) : s.color;
          out.push('<path d="M' + it.ax.toFixed(1) + ',' + it.ay.toFixed(1)
            + 'L' + kneeX.toFixed(1) + ',' + it.ay.toFixed(1)
            + 'L' + (colX - side * 5).toFixed(1) + ',' + it.by.toFixed(1) + '"'
            + ' fill="none" stroke="' + esc(s.color) + '" stroke-width="0.8" opacity="0.85"/>');
          out.push('<circle cx="' + it.ax.toFixed(1) + '" cy="' + it.ay.toFixed(1)
            + '" r="1.5" fill="' + esc(s.color) + '"/>');
          out.push(T(colX, it.by + labelSize * 0.35, txt, {
            size: labelSize, font: font, fill: col,
            anchor: side > 0 ? 'start' : 'end',
            stroke: st.labelHalo === false ? null : '#ffffff', strokeW: 2.6,
          }));
        });
      });
    }

    /* ⑤ 图例（右侧竖排） */
    if (showLegend) {
      const lh = legendSize * 1.75;
      const totalH = lh * res.secs.length;
      let ly = Math.max(topY + 4, cyBase - ky * R + (2 * ky * R - totalH) / 2);
      const lx = W - legendW + 8;
      res.secs.forEach((s) => {
        out.push('<rect x="' + lx.toFixed(1) + '" y="' + (ly - legendSize * 0.78).toFixed(1)
          + '" width="' + (legendSize * 0.9).toFixed(1) + '" height="' + (legendSize * 0.9).toFixed(1)
          + '" rx="1.5" fill="' + esc(s.color) + '"/>');
        out.push(T(lx + legendSize * 0.9 + 5, ly, s.name, {
          size: legendSize, font: font, fill: st.legendColor || '#26303f',
        }));
        ly += lh;
      });
    }

    out.push('</svg>');
    return out.join('');
  }

  /* ---------------- 导出 ---------------- */
  function csvOf(res) {
    const rows = [['名称', '数值', '百分比', '起始角(°)', '张角(°)', '相对高度']];
    res.secs.forEach((s) => {
      rows.push([s.name, fmtNum(s.value), (s.frac * 100).toFixed(4) + '%',
        s.a0.toFixed(2), (s.a0 - s.a1).toFixed(2), s.hRatio.toFixed(4)]);
    });
    rows.push(['合计', fmtNum(res.total), '100%', '', '', '']);
    return '\ufeff' + rows.map((r) => r.map((c) => {
      const v = String(c);
      return /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v;
    }).join(',')).join('\n');
  }

  const api = {
    PAL: PAL, parseTable: parseTable, compute: compute, fig: fig, csvOf: csvOf,
    textW: textW, fmtNum: fmtNum,
  };
  if (typeof module !== 'undefined' && module.exports) module.exports.SP = api;
  root.SP = api;
})(typeof window !== 'undefined' ? window : this);
