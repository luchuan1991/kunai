/* 关联九象限图（p 值）计算内核
 *
 * 输入三列：物质名 / NEU 值 / EOS 值，数值已经是「方向 × −log10(p)」
 * （p 取对数再取负，R 为负时额外加负号）。本卡不再做统计，只负责
 * 按阈值把平面切成 9 个象限、上色、标点与标签。
 *
 * 象限编号按原卡片口径：从左到右、从上到下 1–9。
 *   1 2 3
 *   4 5 6
 *   7 8 9
 * 关联类型：
 *   1/3/7/9 两轴都超阈值 → NEU+EOS（淡黄）
 *   4/6     只有 NEU 超阈值 → NEU-specific（淡蓝）
 *   2/8     只有 EOS 超阈值 → EOS-specific（粉）
 *   5       都不超 → None（白）
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    width: 720, height: 620,
    font: 'Arial',
    title: '', titleSize: 15, titleColor: '#232a35',
    xTitle: '', yTitle: '',
    axisSize: 10, labelSize: 11,
    threshold: 1,
    pointSize: 4.2, pointColor: '#2b2b2b',
    showLabel: true, labelSize2: 8, labelColor: '#3a3a3a', labelAvoid: true,
    showZero: true, zeroColor: '#9aa4b2',
    colors: { both: '#F5F7BA', eso: '#F99A9A', neu: '#BAE8F5', none: '#FFFFFF' },
    border: '#333333',
    showLegend: true, legendTitle: 'Association', legendSize: 9.5,
    showQn: false, qnColor: '#b8b8a0',
    xRange: null, yRange: null,
  };

  const CLASSES = [
    { id: 'neu', label: 'NEU-specific' },
    { id: 'eso', label: 'EOS-specific' },
    { id: 'both', label: 'NEU+EOS' },
  ];
  const CLASS_CN = { both: 'NEU+EOS 均关联', neu: '仅 NEU 关联', eso: '仅 EOS 关联', none: '均不关联' };

  function toNum(v) {
    if (v == null || v === '') return NaN;
    if (typeof v === 'number') return isFinite(v) ? v : NaN;
    const s = String(v).trim().replace(/,/g, '');
    if (!s || /^(na|nan|null|none|-|\/)$/i.test(s)) return NaN;
    const n = Number(s);
    return isFinite(n) ? n : NaN;
  }

  /* ------------------------------ 解析 ------------------------------ */
  function parse(rows) {
    if (!rows || rows.length < 3) throw new Error('至少需要一行表头和两个物质');
    const head = (rows[0] || []).map((v) => String(v == null ? '' : v).trim());
    const body = rows.slice(1).filter((r) => r && r.some((v) => v != null && v !== ''));
    const pts = [];
    let dropped = 0;
    body.forEach((r) => {
      const name = String(r[0] == null ? '' : r[0]).trim();
      const x = toNum(r[1]), y = toNum(r[2]);
      if (!name || !isFinite(x) || !isFinite(y)) { dropped++; return; }
      pts.push({ name, x, y });
    });
    if (!pts.length) throw new Error('没有可用的数值对：第 2、3 列需要是数值');
    /* 全是 0–1 时几乎可以肯定是原始 p 值没做变换：
     * 本卡要的是方向 × −log10(p)，直接喂 p 会让所有点挤在 |v|<1 的中央块里。 */
    const allP = pts.every((p) => p.x >= 0 && p.x <= 1 && p.y >= 0 && p.y <= 1);
    return {
      points: pts, n: pts.length, dropped, allP,
      xName: head[1] || 'NEU', yName: head[2] || 'EOS',
      nCol: head.length,
    };
  }

  function quadrantOf(x, y, t) {
    /* 边界归入「中间」：正好等于阈值时不算超阈值（与 R 里 > 判断一致） */
    const col = x < -t ? 0 : (x > t ? 2 : 1);
    const row = y > t ? 0 : (y < -t ? 2 : 1);
    return row * 3 + col + 1;
  }

  function assocOf(x, y, t) {
    const nx = Math.abs(x) > t, ny = Math.abs(y) > t;
    if (nx && ny) return 'both';
    if (nx) return 'neu';
    if (ny) return 'eso';
    return 'none';
  }

  function analyze(data, opt) {
    const o = opt || {};
    /* 不能写 `+o.threshold || 1`：阈值填 0 是合法输入（= 全部判为关联），
     * 但 0 是 falsy，会被静默换成 1，界面上看不出哪里错了。 */
    const rawT = o.threshold == null || o.threshold === '' ? 1 : Math.abs(+o.threshold);
    const t = isFinite(rawT) ? rawT : 1;
    const points = data.points.map((p) => ({
      name: p.name, x: p.x, y: p.y,
      q: quadrantOf(p.x, p.y, t),
      assoc: assocOf(p.x, p.y, t),
    }));
    const counts = { both: 0, neu: 0, eso: 0, none: 0 };
    const byQ = new Array(9).fill(0);
    points.forEach((p) => { counts[p.assoc]++; byQ[p.q - 1]++; });

    let xlo = -t, xhi = t, ylo = -t, yhi = t;
    points.forEach((p) => {
      xlo = Math.min(xlo, p.x); xhi = Math.max(xhi, p.x);
      ylo = Math.min(ylo, p.y); yhi = Math.max(yhi, p.y);
    });
    return {
      points, counts, byQ, threshold: t,
      xlo, xhi, ylo, yhi,
      xName: data.xName, yName: data.yName,
      n: points.length, allP: data.allP, dropped: data.dropped,
    };
  }

  /* ------------------------------ 绘制辅助 ------------------------------ */
  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) {
      if (/[\u4e00-\u9fa5]/.test(ch)) w += size;
      else if (/[iIl1.,:;'|!]/.test(ch)) w += size * 0.3;
      else if (/[mwMW]/.test(ch)) w += size * 0.85;
      else if (/[A-Z]/.test(ch)) w += size * 0.66;
      else w += size * 0.55;
    }
    return w;
  }

  function ticksIn(lo, hi, count) {
    const span = hi - lo;
    if (!(span > 0)) return [lo];
    const raw = span / Math.max(2, count);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const n = raw / mag;
    const step = (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * mag;
    const start = Math.ceil(lo / step - 1e-9) * step;
    const out = [];
    for (let v = start; v <= hi + step * 1e-6; v += step) out.push(+v.toFixed(10));
    return out.length ? out : [lo];
  }

  function tickDec(ticks) {
    const step = ticks.length > 1 ? Math.abs(ticks[1] - ticks[0]) : 1;
    return Math.max(0, Math.min(3, -Math.floor(Math.log10(step) + 1e-9)));
  }

  /* 标签避让：把面板切成 5px 的格子，先占住点的位置，再为每个标签
   * 依次试「右、左、上、下、右下、左下」，取第一个不撞的。 */
  function makeGrid(w, h, cell) {
    const cols = Math.ceil(w / cell), rows = Math.ceil(h / cell);
    const g = new Uint8Array(cols * rows);
    return {
      cols, rows, cell,
      mark(x0, y0, x1, y1) {
        const c0 = Math.max(0, Math.floor(x0 / cell)), c1 = Math.min(cols - 1, Math.ceil(x1 / cell));
        const r0 = Math.max(0, Math.floor(y0 / cell)), r1 = Math.min(rows - 1, Math.ceil(y1 / cell));
        for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) g[r * cols + c] = 1;
      },
      free(x0, y0, x1, y1) {
        const c0 = Math.max(0, Math.floor(x0 / cell)), c1 = Math.min(cols - 1, Math.ceil(x1 / cell));
        const r0 = Math.max(0, Math.floor(y0 / cell)), r1 = Math.min(rows - 1, Math.ceil(y1 / cell));
        for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) if (g[r * cols + c]) return false;
        return true;
      },
    };
  }

  /* ------------------------------ 渲染 ------------------------------ */
  function render(res, st0) {
    const st = Object.assign({}, DEFAULT_STYLE, st0 || {});
    const colors = Object.assign({}, DEFAULT_STYLE.colors, st.colors || {});
    const W = Math.max(420, Math.round(+st.width || 720));
    const H = Math.max(340, Math.round(+st.height || 620));
    const font = st.font === 'Times' ? 'Times New Roman, SimSun' : (st.font || 'Arial');
    const axisSize = +st.axisSize || 10;
    const labelSize = +st.labelSize || 11;
    const t = res.threshold;
    const out = [];

    const legendW = st.showLegend === false ? 14 : Math.min(170, W * 0.24);
    const mL = 74, mR = legendW, mT = (st.title ? +st.titleSize + 22 : 18), mB = 56;
    const x0 = mL, y0 = mT;
    const pw = Math.max(80, W - mL - mR);
    const ph = Math.max(80, H - mT - mB);

    /* 范围：数据 + 阈值 + 0 都装进去，再留 6% 边 */
    let xlo = res.xlo, xhi = res.xhi, ylo = res.ylo, yhi = res.yhi;
    if (st.xRange && isFinite(+st.xRange[0]) && isFinite(+st.xRange[1])) {
      xlo = +st.xRange[0]; xhi = +st.xRange[1];
    }
    if (st.yRange && isFinite(+st.yRange[0]) && isFinite(+st.yRange[1])) {
      ylo = +st.yRange[0]; yhi = +st.yRange[1];
    }
    const px = (xhi - xlo) * 0.06 || 0.5, py = (yhi - ylo) * 0.06 || 0.5;
    if (!(st.xRange && isFinite(+st.xRange[0]))) { xlo -= px; xhi += px; }
    if (!(st.yRange && isFinite(+st.yRange[0]))) { ylo -= py; yhi += py; }
    const sx = (v) => x0 + ((v - xlo) / (xhi - xlo)) * pw;
    const sy = (v) => y0 + ph - ((v - ylo) / (yhi - ylo)) * ph;

    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#ffffff"/>');
    if (st.title) {
      out.push('<text x="' + (W / 2) + '" y="' + (+st.titleSize + 6) + '" font-size="' + (+st.titleSize || 15)
        + '" text-anchor="middle" font-family="' + font + '" font-weight="600" fill="'
        + esc(st.titleColor || '#232a35') + '">' + esc(st.title) + '</text>');
    }

    /* 3×3 色块。边界固定夹在面板内：阈值超出数据范围时（比如 t=3 而点都在 0 附近），
     * 直接用 sx(±t) 会把色块画到面板外面去。 */
    const cx = [x0, Math.min(Math.max(sx(-t), x0), x0 + pw), Math.min(Math.max(sx(t), x0), x0 + pw), x0 + pw];
    const cy = [y0, Math.min(Math.max(sy(t), y0), y0 + ph), Math.min(Math.max(sy(-t), y0), y0 + ph), y0 + ph];
    const grid = [
      ['both', 'eso', 'both'],
      ['neu', 'none', 'neu'],
      ['both', 'eso', 'both'],
    ];
    for (let r = 0; r < 3; r++) {
      for (let c = 0; c < 3; c++) {
        const w = cx[c + 1] - cx[c], h = cy[r + 1] - cy[r];
        if (w <= 0 || h <= 0) continue;
        out.push('<rect x="' + cx[c].toFixed(1) + '" y="' + cy[r].toFixed(1) + '" width="' + w.toFixed(1)
          + '" height="' + h.toFixed(1) + '" fill="' + esc(colors[grid[r][c]] || '#FFFFFF') + '"/>');
      }
    }

    /* 零参考虚线：图上只有 0 这一组；阈值本身由色块边界表达 */
    if (st.showZero !== false) {
      const zx = sx(0), zy = sy(0);
      if (zx > x0 && zx < x0 + pw) {
        out.push('<line x1="' + zx.toFixed(1) + '" y1="' + y0 + '" x2="' + zx.toFixed(1) + '" y2="' + (y0 + ph)
          + '" stroke="' + esc(st.zeroColor || '#9aa4b2') + '" stroke-width="0.9" stroke-dasharray="3 3"/>');
      }
      if (zy > y0 && zy < y0 + ph) {
        out.push('<line x1="' + x0 + '" y1="' + zy.toFixed(1) + '" x2="' + (x0 + pw) + '" y2="' + zy.toFixed(1)
          + '" stroke="' + esc(st.zeroColor || '#9aa4b2') + '" stroke-width="0.9" stroke-dasharray="3 3"/>');
      }
    }

    /* 面板边框 */
    out.push('<rect x="' + x0 + '" y="' + y0 + '" width="' + pw + '" height="' + ph + '" fill="none" stroke="'
      + esc(st.border || '#333333') + '" stroke-width="1"/>');

    /* 刻度 */
    const xt = ticksIn(xlo, xhi, 6), yt = ticksIn(ylo, yhi, 6);
    const xd = tickDec(xt), yd = tickDec(yt);
    xt.forEach((v) => {
      const px2 = sx(v);
      out.push('<line x1="' + px2.toFixed(1) + '" y1="' + (y0 + ph) + '" x2="' + px2.toFixed(1) + '" y2="'
        + (y0 + ph + 4) + '" stroke="' + esc(st.border || '#333333') + '"/>');
      out.push('<text x="' + px2.toFixed(1) + '" y="' + (y0 + ph + 16) + '" font-size="' + axisSize
        + '" text-anchor="middle" font-family="' + font + '" fill="#333333">' + v.toFixed(xd) + '</text>');
    });
    yt.forEach((v) => {
      const py2 = sy(v);
      out.push('<line x1="' + (x0 - 4) + '" y1="' + py2.toFixed(1) + '" x2="' + x0 + '" y2="' + py2.toFixed(1)
        + '" stroke="' + esc(st.border || '#333333') + '"/>');
      out.push('<text x="' + (x0 - 7) + '" y="' + (py2 + axisSize * 0.35).toFixed(1) + '" font-size="' + axisSize
        + '" text-anchor="end" font-family="' + font + '" fill="#333333">' + v.toFixed(yd) + '</text>');
    });

    const xTitle = st.xTitle == null ? res.xName : st.xTitle;
    const yTitle = st.yTitle == null ? res.yName : st.yTitle;
    if (xTitle) {
      out.push('<text x="' + (x0 + pw / 2) + '" y="' + (y0 + ph + 40) + '" font-size="' + (labelSize + 0.5)
        + '" text-anchor="middle" font-family="' + font + '" font-weight="600" fill="#232a35">'
        + esc(xTitle) + '</text>');
    }
    if (yTitle) {
      out.push('<text transform="translate(' + (axisSize + 14) + ',' + (y0 + ph / 2).toFixed(1)
        + ') rotate(-90)" font-size="' + (labelSize + 0.5) + '" text-anchor="middle" font-family="' + font
        + '" font-weight="600" fill="#232a35">' + esc(yTitle) + '</text>');
    }

    /* 点 */
    const rP = Math.max(1.2, +st.pointSize || 4.2);
    const pos = res.points.map((p) => ({ p, px: sx(p.x), py: sy(p.y) }));

    if (st.showLabel !== false) {
      const fs = Math.max(5, +st.labelSize2 || 8);
      const g = makeGrid(pw, ph, 5);
      pos.forEach((o) => g.mark(o.px - x0 - rP - 1, o.py - y0 - rP - 1, o.px - x0 + rP + 1, o.py - y0 + rP + 1));
      pos.forEach((o) => {
        const w = textW(o.p.name, fs) + 3;
        const hh = fs + 1;
        const L = o.px - x0, T = o.py - y0;
        const cands = [
          [L + rP + 4, T - hh * 0.45],
          [L - rP - 4 - w, T - hh * 0.45],
          [L - w / 2, T - rP - hh - 1],
          [L - w / 2, T + rP + 1],
          [L + rP + 3, T + rP - 1],
          [L - rP - 3 - w, T + rP - 1],
        ];
        let put = null;
        if (st.labelAvoid === false) {
          put = cands[0];
        } else {
          for (const c of cands) {
            if (c[0] < 0 || c[1] < 0 || c[0] + w > pw || c[1] + hh > ph) continue;
            if (g.free(c[0], c[1], c[0] + w, c[1] + hh)) { put = c; break; }
          }
        }
        if (!put) put = cands[0];
        g.mark(put[0], put[1], put[0] + w, put[1] + hh);
        o.lab = put;
        o.fs = fs;
      });
    }

    pos.forEach((o) => {
      out.push('<circle cx="' + o.px.toFixed(1) + '" cy="' + o.py.toFixed(1) + '" r="' + rP + '" fill="'
        + esc(st.pointColor || '#2b2b2b') + '"><title>' + esc(o.p.name + '（' + o.p.x.toFixed(2) + ', '
        + o.p.y.toFixed(2) + '）；Q' + o.p.q + '，' + CLASS_CN[o.p.assoc]) + '</title></circle>');
    });

    if (st.showLabel !== false) {
      pos.forEach((o) => {
        if (!o.lab) return;
        out.push('<text x="' + (x0 + o.lab[0]).toFixed(1) + '" y="' + (y0 + o.lab[1] + o.fs).toFixed(1)
          + '" font-size="' + o.fs + '" font-family="' + font + '" fill="' + esc(st.labelColor || '#3a3a3a')
          + '">' + esc(o.p.name) + '</text>');
      });
    }

    /* 象限编号（可选）：放在最上层并加白色描边，
     * 否则中间块被点云压住、右侧块被标签压住，编号等于没画。 */
    if (st.showQn) {
      const qx = [(cx[0] + cx[1]) / 2, (cx[1] + cx[2]) / 2, (cx[2] + cx[3]) / 2];
      const qy = [(cy[0] + cy[1]) / 2, (cy[1] + cy[2]) / 2, (cy[2] + cy[3]) / 2];
      const fsQ = labelSize + 5;
      for (let r = 0; r < 3; r++) {
        for (let c = 0; c < 3; c++) {
          const n = r * 3 + c + 1;
          /* 中央块（5）原点附近点最密，编号挪到该块左上角 */
          const x = n === 5 ? cx[1] + 16 : qx[c];
          const y = n === 5 ? cy[1] + 22 : qy[r] + 5;
          out.push('<text x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" font-size="' + fsQ
            + '" text-anchor="middle" font-family="' + font + '" fill="' + esc(st.qnColor || '#9a9a80')
            + '" stroke="#ffffff" stroke-width="3" paint-order="stroke" opacity="0.95">' + n + '</text>');
        }
      }
    }

    /* 图例 */
    if (st.showLegend !== false) {
      const ls = +st.legendSize || 9.5;
      const lx = x0 + pw + 14;
      let ly = y0 + 14;
      if (st.legendTitle) {
        out.push('<text x="' + lx + '" y="' + ly + '" font-size="' + (ls + 0.5) + '" font-family="' + font
          + '" fill="#333333">' + esc(st.legendTitle) + '</text>');
        ly += ls + 10;
      }
      CLASSES.forEach((c) => {
        out.push('<rect x="' + lx + '" y="' + (ly - ls + 1) + '" width="' + (ls + 2) + '" height="' + (ls + 2)
          + '" fill="' + esc(colors[c.id]) + '" stroke="#8a8a8a" stroke-width="0.6"/>');
        out.push('<text x="' + (lx + ls + 9) + '" y="' + (ly + 1) + '" font-size="' + ls
          + '" font-family="' + font + '" fill="#333333">' + esc(c.label) + '</text>');
        ly += ls + 9;
      });
    }

    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + font + '">' + out.join('') + '</svg>';
  }

  function toCsv(res) {
    const lines = ['name,NEU,EOS,quadrant,association'];
    res.points.forEach((p) => {
      lines.push(['"' + String(p.name).replace(/"/g, '""') + '"',
        p.x.toFixed(6), p.y.toFixed(6), p.q, p.assoc].join(','));
    });
    return lines.join('\n') + '\n';
  }

  root.QUAD = {
    DEFAULT_STYLE, CLASSES, CLASS_CN,
    parse, analyze, render, toCsv, quadrantOf, assocOf, textW, ticksIn,
  };
}(typeof window !== 'undefined' ? window : globalThis));
