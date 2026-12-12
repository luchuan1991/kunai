/* 多组截断柱状图内核（grouped bars with broken y-axis）
 *
 * 结构
 * ----
 * 行 = 分组（几个组分/时间点），列 = 变量。每个变量下并排若干柱子（分组着色）。
 * 当某个值远大于其余值时，可在 y 轴中间"抽掉一段"，让矮柱子也能看清 —— 这就是截断。
 *
 * 口径
 * ----
 * 1. 截断只改变**柱子的视觉高度**：断点上下各自按真实数值线性映射，刻度与标签都是真值。
 * 2. 断口用两条斜线标出，断掉的那段区间在图上不存在任何数据（否则就是误导）。
 * 3. 自动截断的规则：整体极值比 ≥ 8 且存在相邻跳跃 ≥ 3 倍才启用；否则不截断，
 *    因为"为了断而断"会把低值区压得更扁。
 * 4. 落在断口区间内的值会被夹到断口下沿，状态栏会提示有几根被夹住（正常数据不该出现）。
 * 5. render() 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    cns: ['#F0325A', '#5FD35F', '#1F4FD8', '#F57C2E', '#2AB7C9', '#8E5BE8', '#E8B23C', '#7A5C3E'],
    soft: ['#E4576B', '#6BCB77', '#4D7CD6', '#F0A04B', '#4FB7C4', '#9B7BD4', '#D9A93C', '#8C7B6B'],
    mono: ['#7f1d1d', '#b91c1c', '#dc2626', '#ef4444', '#f87171', '#fca5a5', '#fecaca', '#fee2e2'],
  };
  const PALETTE_NAMES = { cns: '复刻原图（红/绿/蓝/橙…）', soft: '柔和', mono: '红色梯度' };

  const DEFAULT_STYLE = {
    width: 900, height: 600,
    palette: 'cns', barGap: 0.12, groupGap: 0.06, edge: '#ffffff', edgeW: 0,
    /* 截断：auto / on / off */
    breakMode: 'auto',
    breakLo: 0, breakHi: 0,          /* 手动模式下的断口下/上沿 */
    autoRatio: 8,                    /* 极值比达到这个倍数才考虑 */
    autoJump: 3,                     /* 相邻跳跃达到这个倍数才考虑 */
    breakGap: 26,                    /* 断口在画面上的空白高度 */
    grid: true, gridColor: '#eceff4',
    tickCount: 6, tickSize: 9.5, tickColor: '#3a4252',
    xlab: '', ylab: '',
    legend: true, legendSize: 9.5,
    title: '', titleSize: 15, titleColor: '#1c2230', titleBold: true,
    font: 'Arial',
    showVal: false, valSize: 7.5, valColor: '#3a4252',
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
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    return mag * (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10);
  }
  function ticksIn(lo, hi, target) {
    if (!(hi > lo)) hi = lo + 1;
    const step = niceStep(hi - lo, target || 5);
    const out = [];
    for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
    return out.length ? out : [lo];
  }
  function fmtNum(v) {
    if (!isFinite(v)) return '';
    const s = String(Math.round(v * 100) / 100);
    const p = s.split('.');
    p[0] = p[0].replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
    return p.join('.');
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const colIdx = [];
    for (let j = 1; j < head.length; j++) {
      let ok = 0, tot = 0;
      for (let i = 1; i < t.length; i++) {
        const v = t[i][j];
        if (v == null || String(v).trim() === '') continue;
        tot++;
        if (isNum(v)) ok++;
      }
      if (tot && ok / tot >= 0.6) colIdx.push(j);
    }
    if (!colIdx.length) throw new Error('除首列外没找到数值列');

    const vars = colIdx.map((j) => head[j] || ('V' + j));
    const groups = [];
    const mat = [];
    let skipped = 0;
    for (let i = 1; i < t.length; i++) {
      const name = String(t[i][0] == null ? '' : t[i][0]).trim();
      const vals = colIdx.map((j) => (isNum(t[i][j]) ? parseFloat(t[i][j]) : NaN));
      if (!name || vals.every((v) => !isFinite(v))) { skipped++; continue; }
      groups.push(name);
      mat.push(vals);
    }
    if (!groups.length) throw new Error('没有可用的数据行');

    const flat = [].concat.apply([], mat).filter(isFinite);
    return {
      vars: vars, groups: groups, mat: mat, nV: vars.length, nG: groups.length,
      vmin: Math.min.apply(null, flat), vmax: Math.max.apply(null, flat),
      skipped: skipped, groupHeader: head[0] || 'group',
    };
  }

  /* ---------------- 截断区间 ---------------- */
  function pickBreak(data, st) {
    const mode = st.breakMode || 'auto';
    if (mode === 'off') return null;
    if (mode === 'on') {
      const lo = +st.breakLo, hi = +st.breakHi;
      if (isFinite(lo) && isFinite(hi) && hi > lo && hi > data.vmin && lo < data.vmax) {
        return { lo: lo, hi: hi };
      }
      return null;
    }
    /* auto：先看整体极值比，再看是否存在明显的相邻跳跃 */
    if (data.vmin <= 0) return null;
    const ratio = data.vmax / data.vmin;
    if (ratio < (+st.autoRatio || 8)) return null;
    const uniq = Array.from(new Set([].concat.apply([], data.mat).filter(isFinite))).sort((a, b) => a - b);
    let best = null;
    for (let i = 0; i < uniq.length - 1; i++) {
      const jump = uniq[i + 1] / uniq[i];
      if (jump >= (+st.autoJump || 3) && (!best || jump > best.jump)) {
        best = { jump: jump, lo: uniq[i], hi: uniq[i + 1] };
      }
    }
    if (!best) return null;
    /* 断口上下各留 2% 缓冲，避免刻度贴边 */
    const pad = (best.hi - best.lo) * 0.02;
    return { lo: best.lo + pad, hi: best.hi - pad };
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(460, +st.width || 900), H = Math.max(360, +st.height || 600);
    const font = st.font || 'Arial';
    const pal = PALETTES[st.palette] || PALETTES.cns;
    const br = pickBreak(data, st);

    const ml = 66, mr = 18, mb = 74, mt = st.title ? 46 : 22;
    const L = ml, R = W - mr;
    const plotTop = mt, plotBot = H - mb;
    const gapH = br ? Math.max(8, +st.breakGap || 20) : 0;
    const totalH = plotBot - plotTop - gapH;
    /* 上下两段的高度按数值跨度分配，但各占至少 28%，避免某段被压成一条线 */
    let hB = totalH, hT = 0;
    if (br) {
      const spanB = br.lo, spanT = Math.max(1e-9, data.vmax * 1.04 - br.hi);
      const f = Math.max(0.28, Math.min(0.72, spanB / (spanB + spanT)));
      hB = totalH * f;
      hT = totalH - hB;
    }
    const yTop = plotBot - hB - gapH;      /* 上面板的底边 */
    const yTopTop = plotTop;               /* 上面板的顶边 */

    /* 值 → 屏幕 y：断口上方用上面板、下方用下面板 */
    const yOf = (v) => {
      if (!br) return plotBot - (v / (data.vmax * 1.04)) * hB;
      if (v <= br.lo) return plotBot - (v / br.lo) * hB;
      const span = Math.max(1e-9, data.vmax * 1.04 - br.hi);
      const vv = Math.min(data.vmax * 1.04, Math.max(br.hi, v));
      return yTop - ((vv - br.hi) / span) * hT;
    };

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    const slot = (R - L) / data.nV;
    const inner = slot * (1 - Math.max(0, Math.min(0.6, +st.groupGap || 0.06)));
    const bw = inner / data.nG * (1 - Math.max(0, Math.min(0.6, +st.barGap || 0.12)));
    const bx = (i, g) => L + slot * i + (slot - inner) / 2 + (inner / data.nG) * g + ((inner / data.nG) - bw) / 2;

    const ts = +st.tickSize || 9.5;
    const gridCol = st.gridColor || '#eceff4';

    /* 网格与刻度：下面板 0..lo、上面板 hi..max */
    const drawPanelTicks = (lo, hi, yBottom, yTopPx, spanPx) => {
      const tk = ticksIn(lo, hi, +st.tickCount || 5);
      tk.forEach((v) => {
        const y = yBottom - ((v - lo) / ((hi - lo) || 1)) * spanPx;
        if (st.grid !== false) {
          out.push('<line x1="' + L + '" y1="' + r2(y) + '" x2="' + R + '" y2="' + r2(y)
            + '" stroke="' + esc(gridCol) + '" stroke-width="1"/>');
        }
        out.push(T(L - 8, y + ts * 0.33, fmtNum(v), {
          size: ts, font: font, fill: st.tickColor || '#3a4252', anchor: 'end',
        }));
      });
    };
    if (br) {
      drawPanelTicks(0, br.lo, plotBot, yTop, hB);
      drawPanelTicks(br.hi, data.vmax * 1.04, yTop, yTopTop, hT);
    } else {
      drawPanelTicks(0, data.vmax * 1.04, plotBot, plotTop, hB);
    }

    /* 柱子 */
    const op = 1;
    data.vars.forEach((vn, i) => {
      data.groups.forEach((gn, g) => {
        const v = data.mat[g][i];
        if (!isFinite(v) || v <= 0) return;
        const col = pal[g % pal.length];
        const x = bx(i, g);
        if (!br) {
          const y = yOf(v), h = plotBot - y;
          out.push('<rect x="' + r2(x) + '" y="' + r2(y) + '" width="' + r2(bw) + '" height="' + r2(Math.max(0, h))
            + '" fill="' + esc(col) + '" fill-opacity="' + op + '"'
            + ((+st.edgeW || 0) > 0 ? ' stroke="' + esc(st.edge || '#fff') + '" stroke-width="' + (+st.edgeW) + '"' : '')
            + '><title>' + esc(gn + ' · ' + vn + ' = ' + v) + '</title></rect>');
          if (st.showVal) {
            out.push(T(x + bw / 2, y - 4, fmtNum(v), { size: +st.valSize || 7.5, font: font, fill: st.valColor || '#3a4252', anchor: 'middle' }));
          }
          return;
        }
        /* 截断模式：下半段 0..lo；若值超过 lo，再在上半段补画 hi..v */
        const yBot = plotBot - (Math.min(v, br.lo) / br.lo) * hB;
        out.push('<rect x="' + r2(x) + '" y="' + r2(yBot) + '" width="' + r2(bw) + '" height="' + r2(Math.max(0, plotBot - yBot))
          + '" fill="' + esc(col) + '"' + ((+st.edgeW || 0) > 0 ? ' stroke="' + esc(st.edge || '#fff') + '" stroke-width="' + (+st.edgeW) + '"' : '')
          + '><title>' + esc(gn + ' · ' + vn + ' = ' + v) + '</title></rect>');
        if (v >= br.hi) {
          const span = Math.max(1e-9, data.vmax * 1.04 - br.hi);
          const yTopVal = yTop - ((Math.min(v, data.vmax * 1.04) - br.hi) / span) * hT;
          out.push('<rect x="' + r2(x) + '" y="' + r2(yTopVal) + '" width="' + r2(bw) + '" height="' + r2(Math.max(0, yTop - yTopVal))
            + '" fill="' + esc(col) + '"' + ((+st.edgeW || 0) > 0 ? ' stroke="' + esc(st.edge || '#fff') + '" stroke-width="' + (+st.edgeW) + '"' : '')
            + '/>');
          if (st.showVal) {
            out.push(T(x + bw / 2, yTopVal - 4, fmtNum(v), { size: +st.valSize || 7.5, font: font, fill: st.valColor || '#3a4252', anchor: 'middle' }));
          }
        } else if (st.showVal) {
          out.push(T(x + bw / 2, yBot - 4, fmtNum(v), { size: +st.valSize || 7.5, font: font, fill: st.valColor || '#3a4252', anchor: 'middle' }));
        }
      });
    });

    /* 断口标记：两条斜线，压在 y 轴与绘图区之间 */
    if (br) {
      const ym = (yTop + gapH / 2);
      /* 断口画在坐标轴外侧，避免被最左边那根柱子盖住 */
      /* 斜线放在断口中部，避免压到上方面板最低刻度（1000）的文字 */
      [yTop + gapH * 0.34, yTop + gapH * 0.76].forEach((yy) => {
        out.push('<path d="M' + (L - 11) + ' ' + r2(yy + 3) + ' L' + (L + 1) + ' ' + r2(yy - 3)
          + '" stroke="#c9ced8" stroke-width="1.4"/>');
        out.push('<path d="M' + (R - 1) + ' ' + r2(yy + 3) + ' L' + (R + 11) + ' ' + r2(yy - 3)
          + '" stroke="#c9ced8" stroke-width="1.4"/>');
      });
      out.push(T(L - 13, ym + 4, '⋮', { size: 11, font: font, fill: '#9aa3b2', anchor: 'end' }));
    }

    /* 坐标轴 */
    out.push('<line x1="' + L + '" y1="' + plotBot + '" x2="' + R + '" y2="' + plotBot + '" stroke="#c9ced8" stroke-width="1"/>');
    out.push('<line x1="' + L + '" y1="' + plotTop + '" x2="' + L + '" y2="' + plotBot + '" stroke="#c9ced8" stroke-width="1"'
      + (br ? ' stroke-dasharray="0"' : '') + '/>');

    /* x 标签与变量名 */
    data.vars.forEach((vn, i) => {
      out.push(T(L + slot * (i + 0.5), plotBot + ts * 1.9, vn, {
        size: ts, font: font, fill: '#3a4252', anchor: 'middle',
      }));
    });
    if (st.xlab) out.push(T((L + R) / 2, H - 30, st.xlab, { size: ts + 0.5, font: font, fill: '#4a5262', anchor: 'middle' }));
    if (st.ylab) {
      out.push('<text x="16" y="' + r2((plotTop + plotBot) / 2) + '" font-family="' + esc(fam(font))
        + '" font-size="' + (ts + 0.5) + '" fill="#4a5262" text-anchor="middle" transform="rotate(-90 16 '
        + r2((plotTop + plotBot) / 2) + ')">' + esc(st.ylab) + '</text>');
    }

    /* 图例：分组 */
    if (st.legend !== false) {
      const fs = +st.legendSize || 9.5;
      const items = data.groups.map((g) => ({ g: g, w: g.length * fs * 0.62 + 22 }));
      const totalW = items.reduce((s, o) => s + o.w + 8, 0);
      let lx = Math.max(L, (L + R) / 2 - totalW / 2);
      const ly = H - 12;
      items.forEach((o, i) => {
        out.push('<rect x="' + r2(lx) + '" y="' + r2(ly - 8) + '" width="10" height="10" fill="'
          + esc(pal[i % pal.length]) + '"/>');
        out.push(T(lx + 14, ly, o.g, { size: fs, font: font, fill: '#4a5262' }));
        lx += o.w + 8;
      });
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

  function toCsv(data) {
    const out = [[data.groupHeader].concat(data.vars).join(',')];
    data.groups.forEach((g, i) => out.push([g].concat(data.mat[i].map((v) => (isFinite(v) ? v : ''))).join(',')));
    return '\ufeff' + out.join('\n');
  }

  root.BKB = {
    DEFAULT_STYLE: DEFAULT_STYLE, PALETTES: PALETTES, PALETTE_NAMES: PALETTE_NAMES,
    parseRows: parseRows, pickBreak: pickBreak, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : this);
