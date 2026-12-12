/* 复合连线柱状图内核（grouped bars + line on a second axis）
 *
 * 两张表：表一 = 柱（X + 若干列），表二 = 折线（X + 若干列，取值为比例或百分数）。
 * 左轴量柱高，右轴量百分比；两张表按 X 对齐。
 *
 * 口径
 * ----
 * 1. **左右轴是两把尺**：柱看左轴（数值），线看右轴（%）。同一屏幕高度在两侧
 *    代表的数量级完全不同，跨轴比长短没有意义。
 * 2. 折线只是把相邻 X 的点连起来，X 是离散取值（12/15/18/21/24），
 *    中间那段连线不代表测到了 13、14。
 * 3. 表二若写 0.18 自动按 18% 处理；若写 18 则直接当 18%。判定按整列最大值。
 */
(function (root) {
  'use strict';

  const BAR_SCHEMES = {
    platform: { name: '复刻原图（六色）', colors: ['#DF013A', '#FF00FF', '#02E136', '#1C1C1C', '#00FFBF', '#0404B4'] },
    muted: { name: '柔和', colors: ['#D46A6A', '#D27BC4', '#6FBF73', '#4A4A4A', '#6FC7C0', '#5A6FB5'] },
    cool: { name: '冷色', colors: ['#1F77B4', '#17BECF', '#2CA02C', '#4C4C4C', '#7F7F7F', '#003F5C'] },
  };
  const LINE_SCHEMES = {
    platform: { name: '复刻原图（红 / 深蓝 / 蓝）', colors: ['#E5342B', '#1D3590', '#2F87B8'] },
    warm: { name: '暖色', colors: ['#E4572E', '#F2A541', '#C44536'] },
    cool: { name: '冷色', colors: ['#1F4E79', '#2E86AB', '#4CB5AE'] },
  };
  const BAR_NAMES = {}; Object.keys(BAR_SCHEMES).forEach((k) => { BAR_NAMES[k] = BAR_SCHEMES[k].name; });
  const LINE_NAMES = {}; Object.keys(LINE_SCHEMES).forEach((k) => { LINE_NAMES[k] = LINE_SCHEMES[k].name; });

  const DEFAULT_STYLE = {
    width: 980, height: 560,
    barScheme: 'platform', lineScheme: 'platform',
    barColors: {}, lineColors: {},
    barRatio: 0.72, barGap: 0.06,     /* 组宽占槽位；组内柱间隙占柱宽 */
    lineW: 1.6, markR: 3.6,
    grid: true, gridColor: '#eceff4',
    tickSize: 9, tickColor: '#3a4252', tickCount: 6,
    xSize: 9.5, xColor: '#2f3542',
    legend: true, legendSize: 9,
    xlab: 'X Label', ylab: 'Bar Value', rlab: 'Line Value', axisTitleSize: 10,
    title: '', titleSize: 15, titleColor: '#1c2230', titleBold: true,
    font: 'Arial',
  };

  /* ---------------- 小工具 ---------------- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }
  function T(x, y, s, o) {
    o = o || {};
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 9) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + '>' + esc(s) + '</text>';
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function isNum(v) { return v != null && String(v).trim() !== '' && isFinite(parseFloat(v)); }
  function fmt(v) {
    if (!isFinite(v)) return '';
    const s = String(Math.round(v * 1000) / 1000);
    return s.replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
  }
  function textW(txt, fs) {
    let w = 0;
    String(txt).split('').forEach((ch) => {
      if (/[\u4e00-\u9fa5\uff00-\uffef]/.test(ch)) w += 1.0;
      else if (ch === ' ') w += 0.3;
      else if (/[A-Z0-9]/.test(ch)) w += 0.62;
      else w += 0.52;
    });
    return w * fs;
  }
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    const cand = [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10];
    /* 容忍 15% 的超出：186/6 的理想步长是 31，取 30 比跳到 40 更贴近常见画法 */
    for (let i = 0; i < cand.length; i++) if (f <= cand[i] * 1.15 + 1e-9) return +(mag * cand[i]).toFixed(10);
    return mag * 10;
  }

  /* ---------------- 解析 ---------------- */
  function parseBars(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 2) throw new Error('柱表至少要有表头 + 1 行');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const series = [];
    for (let j = 1; j < head.length; j++) if (head[j]) series.push({ name: head[j], col: j });
    if (!series.length) throw new Error('柱表除首列外没有数据列');
    const xs = [], mat = [];
    let skipped = 0;
    for (let i = 1; i < t.length; i++) {
      const x = String(t[i][0] == null ? '' : t[i][0]).trim();
      if (!x) { skipped++; continue; }
      const row = series.map((s) => (isNum(t[i][s.col]) ? parseFloat(t[i][s.col]) : 0));
      if (row.every((v) => !v)) { skipped++; continue; }
      xs.push(x);
      mat.push(row);
    }
    if (!xs.length) throw new Error('柱表没有可用的行');
    let vmax = 0;
    mat.forEach((r) => r.forEach((v) => { if (v > vmax) vmax = v; }));
    return {
      xs: xs, series: series.map((s) => s.name), mat: mat,
      n: xs.length, nS: series.length, vmax: vmax, xHeader: head[0] || 'X', skipped: skipped,
    };
  }

  function parseLines(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (!t.length) return null;
    let start = 0;
    /* 有表头就跳过（首行第二列不是数字） */
    if (!isNum(t[0][1])) start = 1;
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const cols = [];
    for (let j = 1; j < (t[0] || []).length; j++) {
      let n = 0;
      for (let i = start; i < t.length; i++) if (isNum(t[i][j])) n++;
      if (n) cols.push({ name: start === 1 ? (head[j] || ('L' + j)) : ('Line' + j), col: j });
    }
    /* 只有表头、没有数值列：当作"不画折线"，而不是报错 —— 柱状图本身仍然有效 */
    if (!cols.length) return null;
    const map = {};
    for (let i = start; i < t.length; i++) {
      const x = String(t[i][0] == null ? '' : t[i][0]).trim();
      if (!x) continue;
      map[x] = cols.map((c) => (isNum(t[i][c.col]) ? parseFloat(t[i][c.col]) : NaN));
    }
    /* 0–1 之间按比例处理（0.18 → 18%），否则视为已经是百分数 */
    let mx = 0;
    Object.keys(map).forEach((k) => map[k].forEach((v) => { if (isFinite(v) && v > mx) mx = v; }));
    const scale = mx > 0 && mx <= 1.5 ? 100 : 1;
    let pmax = 0;
    Object.keys(map).forEach((k) => map[k].forEach((v) => { if (isFinite(v)) { v *= scale; if (v > pmax) pmax = v; } }));
    return { map: map, series: cols.map((c) => c.name), nS: cols.length, pmax: pmax, scale: scale };
  }

  function build(barRows, lineRows) {
    const bars = parseBars(barRows);
    const lines = parseLines(lineRows);
    let warns = [];
    if (!lines) warns.push('折线表没有可用数据，只画柱');
    if (lines) {
      const miss = bars.xs.filter((x) => lines.map[x] === undefined);
      if (miss.length) warns.push('折线表缺 X：' + miss.join('、'));
    }
    return { bars: bars, lines: lines, warns: warns, xHeader: bars.xHeader };
  }

  function barColor(st, name, idx) {
    if (st.barColors && st.barColors[name]) return st.barColors[name];
    const pal = (BAR_SCHEMES[st.barScheme] || BAR_SCHEMES.platform).colors;
    return pal[idx % pal.length];
  }
  function lineColor(st, name, idx) {
    if (st.lineColors && st.lineColors[name]) return st.lineColors[name];
    const pal = (LINE_SCHEMES[st.lineScheme] || LINE_SCHEMES.platform).colors;
    return pal[idx % pal.length];
  }

  /* ---------------- 出图 ---------------- */
  function render(model, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(600, +st.width || 980), H = Math.max(340, +st.height || 560);
    const font = st.font || 'Arial';
    const ts = +st.tickSize || 9;
    const bars = model.bars, lines = model.lines;

    const rows = bars.series.length + (lines ? lines.series.length : 0);
    const legendW = st.legend === false ? 0 : 100;
    /* 右侧留白：刻度 44 + 右轴标题 24 + 图例 */
    const L = 58, R = W - (44 + 24 + legendW + 8);
    const Tp = (st.title ? 46 : 20) + 6;
    const Bt = H - 58;

    /* 刻度按整步长，轴顶只比数据高一点：最后一格刻度可能在顶端下方（与平台示例一致） */
    const vStep = niceStep(bars.vmax, Math.max(2, +st.tickCount || 6));
    const vTop = bars.vmax * 1.02;
    const pMax0 = lines ? lines.pmax : 0;
    const pStep = pMax0 > 0 ? niceStep(pMax0, Math.max(2, +st.tickCount || 6)) : 1;
    const pTop = pMax0 > 0 ? Math.ceil(pMax0 / pStep) * pStep : 1;

    const Y = (v) => Bt - (Math.max(0, v) / vTop) * (Bt - Tp);
    const Yp = (v) => Bt - (Math.max(0, v) / pTop) * (Bt - Tp);

    const n = bars.n;
    const slot = (R - L) / Math.max(1, n);
    const cluster = slot * Math.max(0.2, Math.min(0.95, +st.barRatio || 0.72));
    const gapK = Math.max(0, Math.min(0.5, +st.barGap || 0));
    const bw = cluster / bars.nS / (1 + gapK * (bars.nS - 1) / bars.nS);
    const g = bw * gapK;
    const xAt = (i) => L + slot * (i + 0.5);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    /* 网格 + 左刻度 */
    for (let v = 0; v <= vTop + 1e-9; v += vStep) {
      const y = Y(v);
      if (st.grid !== false && v > 0) {
        out.push('<line x1="' + r2(L) + '" y1="' + r2(y) + '" x2="' + r2(R) + '" y2="' + r2(y)
          + '" stroke="' + esc(st.gridColor || '#eceff4') + '" stroke-width="1"/>');
      }
      out.push(T(L - 9, y + ts * 0.33, fmt(v), {
        size: ts, font: font, fill: st.tickColor || '#3a4252', anchor: 'end',
      }));
    }
    /* 右刻度（%） */
    if (lines) {
      for (let p = 0; p <= pTop + 1e-9; p += pStep) {
        out.push(T(R + 8, Yp(p) + ts * 0.33, fmt(p) + '%', {
          size: ts, font: font, fill: st.tickColor || '#3a4252', anchor: 'start',
        }));
      }
    }

    /* 柱子 */
    bars.mat.forEach((row, i) => {
      const x0 = xAt(i) - cluster / 2;
      row.forEach((v, j) => {
        if (!(v > 0)) return;
        const x = x0 + j * (bw + g);
        out.push('<rect x="' + r2(x) + '" y="' + r2(Y(v)) + '" width="' + r2(bw) + '" height="' + r2(Bt - Y(v))
          + '" fill="' + esc(barColor(st, bars.series[j], j)) + '"><title>'
          + esc(bars.xs[i] + ' · ' + bars.series[j] + ' = ' + fmt(v)) + '</title></rect>');
      });
    });

    /* 折线（右轴） */
    if (lines) {
      lines.series.forEach((s, j) => {
        const col = lineColor(st, s, j);
        const pts = [];
        bars.xs.forEach((x, i) => {
          const arr = lines.map[x];
          if (!arr) return;
          const v = arr[j];
          if (!isFinite(v)) return;
          pts.push([xAt(i), Yp(v * lines.scale)]);
        });
        if (!pts.length) return;
        const d = pts.map((p, k) => (k ? 'L' : 'M') + r2(p[0]) + ' ' + r2(p[1])).join(' ');
        out.push('<path d="' + d + '" fill="none" stroke="' + esc(col) + '" stroke-width="' + (+st.lineW || 1.6)
          + '" stroke-linejoin="round"/>');
        pts.forEach((p, k) => {
          out.push('<circle cx="' + r2(p[0]) + '" cy="' + r2(p[1]) + '" r="' + (+st.markR || 3.6)
            + '" fill="#ffffff" stroke="' + esc(col) + '" stroke-width="' + Math.max(1.2, (+st.lineW || 1.6)) + '">'
            + '<title>' + esc(s + ' · ' + bars.xs[k] + ' = ' + fmt(pts.length ? lines.map[bars.xs[k]][j] * lines.scale : 0) + '%')
            + '</title></circle>');
        });
      });
    }

    /* 基线 + X 标签 */
    out.push('<line x1="' + r2(L) + '" y1="' + r2(Bt) + '" x2="' + r2(R) + '" y2="' + r2(Bt)
      + '" stroke="#c9ced8" stroke-width="1"/>');
    const xs = +st.xSize || 9.5;
    bars.xs.forEach((x, i) => {
      out.push(T(xAt(i), Bt + xs * 1.8, x, {
        size: xs, font: font, fill: st.xColor || '#2f3542', anchor: 'middle',
      }));
    });

    /* 轴标题 */
    const ats = +st.axisTitleSize || 10;
    if (st.xlab) out.push(T((L + R) / 2, Bt + xs * 1.8 + ats + 10, st.xlab, {
      size: ats, font: font, fill: '#4a5262', anchor: 'middle',
    }));
    if (st.ylab) {
      out.push('<text x="14" y="' + r2((Tp + Bt) / 2) + '" font-family="' + esc(fam(font))
        + '" font-size="' + ats + '" fill="#4a5262" text-anchor="middle" transform="rotate(-90 14 '
        + r2((Tp + Bt) / 2) + ')">' + esc(st.ylab) + '</text>');
    }
    if (st.rlab && lines) {
      const rx = R + 52;
      out.push('<text x="' + r2(rx) + '" y="' + r2((Tp + Bt) / 2) + '" font-family="' + esc(fam(font))
        + '" font-size="' + ats + '" fill="#4a5262" text-anchor="middle" transform="rotate(90 ' + r2(rx) + ' '
        + r2((Tp + Bt) / 2) + ')">' + esc(st.rlab) + '</text>');
    }

    /* 图例：柱用圆角色块、折线用"线段 + 空心点" */
    if (st.legend !== false) {
      const gs = +st.legendSize || 9;
      const lx = R + 76;
      const rh = gs * 1.9;
      const totalH = rows * rh;
      let ly = (Tp + Bt) / 2 - totalH / 2 + gs;
      bars.series.forEach((s, j) => {
        out.push('<rect x="' + r2(lx) + '" y="' + r2(ly - gs + 1) + '" width="' + r2(gs * 2) + '" height="' + r2(gs)
          + '" rx="' + r2(gs * 0.35) + '" fill="' + esc(barColor(st, s, j)) + '"/>');
        out.push(T(lx + gs * 2 + 6, ly, s, { size: gs, font: font, fill: '#3a4252', anchor: 'start' }));
        ly += rh;
      });
      if (lines) {
        lines.series.forEach((s, j) => {
          const col = lineColor(st, s, j);
          out.push('<line x1="' + r2(lx) + '" y1="' + r2(ly - gs * 0.35) + '" x2="' + r2(lx + gs * 2)
            + '" y2="' + r2(ly - gs * 0.35) + '" stroke="' + esc(col) + '" stroke-width="1.6"/>');
          out.push('<circle cx="' + r2(lx + gs) + '" cy="' + r2(ly - gs * 0.35) + '" r="' + r2(gs * 0.4)
            + '" fill="#ffffff" stroke="' + esc(col) + '" stroke-width="1.4"/>');
          out.push(T(lx + gs * 2 + 6, ly, s, { size: gs, font: font, fill: '#3a4252', anchor: 'start' }));
          ly += rh;
        });
      }
    }

    if (st.title) {
      out.push(T(W / 2, 26, st.title, {
        size: +st.titleSize || 15, font: font, fill: st.titleColor || '#1c2230',
        anchor: 'middle', weight: st.titleBold ? '700' : '400',
      }));
    }
    out.push('</svg>');
    return out.join('');
  }

  function toCsv(model) {
    const rows = [[model.xHeader].concat(model.bars.series)];
    model.bars.xs.forEach((x, i) => rows.push([x].concat(model.bars.mat[i])));
    if (model.lines) {
      const rows2 = [[model.xHeader].concat(model.lines.series)];
      model.bars.xs.forEach((x) => {
        const arr = model.lines.map[x] || [];
        rows2.push([x].concat(arr.map((v) => (isFinite(v) ? (v * model.lines.scale).toFixed(2) + '%' : ''))));
      });
      return rows.map((r) => r.join(',')).join('\n') + '\n\n' + rows2.map((r) => r.join(',')).join('\n');
    }
    return rows.map((r) => r.join(',')).join('\n');
  }

  root.CLB = {
    DEFAULT_STYLE: DEFAULT_STYLE,
    BAR_SCHEMES: BAR_SCHEMES, LINE_SCHEMES: LINE_SCHEMES,
    BAR_NAMES: BAR_NAMES, LINE_NAMES: LINE_NAMES,
    build: build, render: render, toCsv: toCsv, barColor: barColor, lineColor: lineColor, fmt: fmt,
  };
})(typeof window !== 'undefined' ? window : global);
